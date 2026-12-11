"""🔍 Automatic quality check of every shot, before the video is rendered.

1. Local checks (instant, no internet): is the camera's subject in the picture and big enough, is the camera
   inside a wall or under the floor, do labels overlap or fall off the screen, is the still frame empty?
   Problems are fixed in the plan right away (camera closer / further / higher, fewer labels).
2. Claude looks at the contact sheet of the finished video (skill make-video) and fixes the plan.
"""

from __future__ import annotations

import copy

import numpy as np

from .gl import project_points
from .scene import min_eye, safe_band

MIN_FILL = 0.30  # the main object must fill at least 30 % of the frame (width or height)
MIN_PART = 0.10  # the part a shot films fills at least a tenth of the frame (under it: unreadable on a phone)
MIN_COVERAGE = 0.30  # at least 30 % of the picture shows things (not just floor and sky)


def coverage(world, i: int, T: float, eye, tgt, fov, grid=(18, 32)) -> float:
    """How much of the picture is covered by objects (projected boxes on a coarse grid; pads don't count)."""
    from .decor import inst_box  # noqa: PLC0415

    W, H = world.size
    gx, gy = grid if W < H else grid[::-1]
    cover = np.zeros((gy, gx), bool)
    for inst in world.insts:
        if inst.asset in ("pad", "ground", "terrain", "ground_plate"):
            continue
        st = world.state(inst, T)
        if st["vis"] < 0.5:
            continue
        lo, hi = inst_box(inst, st["pos"], st["yaw"], st["scale"])
        c = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        p = project_points(eye, tgt, fov, (W, H), c)
        if np.all(np.asarray(eye) >= lo) and np.all(np.asarray(eye) <= hi):
            return 1.0  # the lens is inside it (a close-up on a dam's gate): it is all around the picture
        if (p[:, 2] <= 0.05).any():
            continue
        x0, x1 = int(np.clip(p[:, 0].min() / W * gx, 0, gx)), int(np.clip(np.ceil(p[:, 0].max() / W * gx), 0, gx))
        y0, y1 = int(np.clip(p[:, 1].min() / H * gy, 0, gy)), int(np.clip(np.ceil(p[:, 1].max() / H * gy), 0, gy))
        cover[y0:y1, x0:x1] = True
    return float(cover.mean())


def local_problems(world, i: int, at: float = 0.6, label_tex=None) -> list[str]:
    """What's wrong with shot i, judged from the 3D world alone (no picture needed)."""
    sc = world.scenes[i]
    t = sc["dur"] * at
    T = sc["start"] + t
    eye, tgt, fov, fade = world.camera(i, t)
    if fade > 0.5:  # fading into / out of the tiny world: nothing to judge
        return []
    W, H = world.size
    out = []
    spec = world._cams[i]
    if eye[1] < 0.85 * min_eye(spec["lo"], spec["hi"]):
        out.append("under_floor")
    iso = world.isolated(i) if hasattr(world, "isolated") else ""
    if iso in ("hero", "macro"):  # ONE part alone (one piston of four): judge the box this shot really frames
        lo, hi = spec["lo"], spec["hi"]
        if spec.get("track"):  # (a macro following a sliding part: its box goes with it)
            off = world._track(i, t)
            lo, hi = lo + off, hi + off
    else:
        lo, hi = world.focus_box(i, T)  # what the line talks about (the same box the camera frames)
        if spec.get("then") and T >= spec["then"][0] + 0.5:  # after a glide: judge the part the camera went to
            lo, hi = world.then_box(i, T)
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    pts = project_points(eye, tgt, fov, (W, H), corners)
    front = pts[pts[:, 2] > 0.05]
    if len(front) < 8:
        out.append("target_behind")
    else:
        x0, x1 = front[:, 0].min(), front[:, 0].max()
        y0, y1 = front[:, 1].min(), front[:, 1].max()
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if not (0.0 < cx < W and 0.0 < cy < H):
            out.append("target_off_screen")
        size = max((x1 - x0) / W, (y1 - y0) / H)  # how much of the frame the subject fills
        if size < MIN_FILL and world._cam_part(i) and not iso:  # a part that sweeps (a gripper): its whole sweep is
            sp = project_points(eye, tgt, fov, (W, H), np.array(  # framed on purpose, the motion is the subject
                [[x, y, z] for x in (spec["lo"][0], spec["hi"][0]) for y in (spec["lo"][1], spec["hi"][1])
                 for z in (spec["lo"][2], spec["hi"][2])]))  # fmt: skip
            sp = sp[sp[:, 2] > 0.05]
            if len(sp):
                size = max(size, float(np.ptp(sp[:, 0])) / W, float(np.ptp(sp[:, 1])) / H)
        if size < MIN_FILL:
            out.append("target_too_small")
        elif spec["move"] not in ("zoom_into", "close_up", "macro") and (
            x0 < -0.02 * W
            or x1 > 1.02 * W
            or y0 < (safe_band((W, H), x1 - x0, y1 - y0)[0] - 0.03) * H
            or y1 > (1 - safe_band((W, H), x1 - x0, y1 - y0)[1] + 0.03) * H
        ):
            out.append("cut_off")  # not fully visible, or under the captions / the app buttons
        if (x1 - x0) > W * 2.6 and (y1 - y0) > H * 2.6 and spec["move"] not in ("zoom_into", "close_up"):
            out.append("target_too_big")
        glided = spec.get("then") and T >= spec["then"][0] + 0.5  # (after a glide the camera is on the next part)
        close = spec["move"] in ("close_up", "push_in", "orbit", "static") and not glided  # (wide by design: no)
        own = world.part_box(world._target(i), world._cam_part(i), T, margin=False) if close and world._cam_part(i) else None
        least = MIN_PART
        if own is not None:  # a part framed with its whole sweep (a swinging gripper: the motion is the subject) may
            bs = [world.part_box(world._target(i), world._cam_part(i), sc["start"] + sc["dur"] * f, margin=False)
                  for f in (0.15, 0.45, 0.75, 1.0)]  # be half as big, never a speck (a nozzle over its whole bed)
            sw = np.max([b[1] for b in bs if b is not None] + [own[1]], 0) - np.min([b[0] for b in bs if b is not None] + [own[0]], 0)
            least *= 0.5 if float(np.max(sw)) > 1.5 * float(np.max(own[1] - own[0])) else 1.0
            inst = world.groups[world._target(i)][0]  # a group spread out (three leaves round a crown): its box is
            st = world.state(inst, T)  # mostly air, judge its biggest member (merged pieces keep their own boxes)
            m0, mem = world.inst_matrix(inst, {**st, "vis": 1.0}), []
            for k in world.part_names(inst.model, world._cam_part(i)):
                p = inst.model.parts[k]
                mk = (m0 @ world.part_local(p, k, st, T)[0]).astype(np.float64)
                for a, b in p.boxes or [p.geo.bounds()]:
                    c = np.array([[x, y, z, 1.0] for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])]) @ mk.T
                    mem.append((c[:, :3].min(0), c[:, :3].max(0)))
            big = max(mem, key=lambda bx: float(np.max(bx[1] - bx[0])), default=None)
            if big is not None and 3 * float(np.max(big[1] - big[0])) < float(np.max(own[1] - own[0])):
                own = big
        if own is not None and not iso and size >= MIN_FILL:  # the part itself, not the room framed round it (an
            op = project_points(eye, tgt, fov, (W, H), np.array(  # ear's cochlea in a box 4 times its size scored 10)
                [[x, y, z] for x in (own[0][0], own[1][0]) for y in (own[0][1], own[1][1]) for z in (own[0][2], own[1][2])]))  # fmt: skip
            op = op[op[:, 2] > 0.05]
            if len(op) == 8 and max(float(np.ptp(op[:, 0])) / W, float(np.ptp(op[:, 1])) / H) < least:
                out.append("part_too_small")
        # (a hero part is alone on purpose; a tall thin subject filling the height is framed as well as it can be)
        if not iso and size < 0.75 and coverage(world, i, T, eye, tgt, fov) < MIN_COVERAGE:
            out.append("mostly_empty")
    if world._cam_part(i) and not iso and world._own_in_front(i, T, eye, lo, hi):
        out.append("part_in_front")  # the Earth between the camera and the Moon: a see-through ball over the shot
    for inst in world.insts:  # the camera inside something solid
        if iso in ("hero", "macro", "subject"):
            break  # only the subject is drawn in these shots: nothing else can be in the way
        st = world.state(inst, T)
        if st["vis"] < 0.5 or st["cut"] > 0 or st["xray"]:
            continue
        solid = [p for p in inst.model.parts if p.opacity > 0.9 and p.geo.tris]
        if not solid or float(np.linalg.norm(np.asarray(eye) - st["pos"])) > inst.radius * 1.5 + 1:
            continue
        m = world.inst_matrix(inst, {**st, "vis": 1.0})  # the eye in the object's own space, then part by part
        local = np.linalg.solve(m, np.append(np.asarray(eye, np.float64), 1.0))[:3]
        inside = False
        for p in solid:  # an open barn is fine to stand in; its floor, posts and rails are not
            for a, b in p.boxes or [p.geo.bounds()]:
                if np.all(local > a + 0.05) and np.all(local < b - 0.05):
                    inside = True
                    break
            if inside:
                break
        if inside and spec["move"] != "zoom_into":
            out.append(f"camera_inside:{inst.oid}")
            break
    if label_tex is not None and sc["plan"]["labels"]:
        e2, t2, f2, _ = world.camera(i, sc["dur"] - 0.25)
        labels = world.labels(i, sc["start"] + sc["dur"] - 0.25, e2, t2, f2, label_tex)
        for lb in labels:
            h = lb.image.shape[0]
            if lb.y > H - 0.04 * H or lb.y - h < 0:
                out.append("label_off_screen")
                break
        for a_ in range(len(labels)):
            for b_ in range(a_):
                la, lb2 = labels[a_], labels[b_]
                if (
                    abs(la.x - lb2.x) < (la.image.shape[1] + lb2.image.shape[1]) / 2 - 2
                    and abs(la.y - lb2.y) < la.image.shape[0] * 0.9
                ):
                    out.append("labels_overlap")
                    break
            if "labels_overlap" in out:
                break
    if at == 0.6 and fade <= 0.5:  # the subject stays in the picture for the WHOLE shot (a gripper swinging out,
        for a2 in (max(0.3, world.flight(i) / max(sc["dur"], 1e-6) + 0.05), 0.95):  # a walker leaving the frame)
            out += [p for p in local_problems(world, i, a2) if p in ("target_off_screen", "target_behind")]
    return list(dict.fromkeys(out))


def content_fraction(img: np.ndarray) -> float:
    """How much of a finished frame shows things, not just the dark teal background and the faint grid."""
    a = img[::4, ::4].astype(np.float32)
    teal = np.array([16.0, 55.0, 62.0])
    dark_teal = np.linalg.norm(a - teal, axis=2) < 38
    grid = (a[..., 1] > a[..., 0] + 40) & (a[..., 2] > a[..., 0] + 30) & (a[..., 0] < 90)  # cyan lines
    return float(1.0 - (dark_teal | grid).mean())


def dark_style(style: dict) -> bool:
    """A look meant to be dark (macro on black, night, documentary, space, deep sea): its sky is near black."""
    c = str(style.get("background", "#ffffff")).lstrip("#")
    r, g, b = (int(c[k : k + 2], 16) / 255 for k in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.2 or float(style.get("night", 0)) > 0.5


def dark_problems(frames: list, dark_looks: list[bool]) -> dict[int, list[str]]:
    """Shots that go dark by accident (shot i = frames[i]; dark_looks[i]: its look is meant to be dark):
    * dark_frame: a light look, but the picture is mostly dark (the camera inside something, a black wall);
    * black_background: a light look with a big area of pure black (nothing drawn there, a hole in the world);
    * dark_after_big: a shot less than half as bright as the shot before, both light looks
      (a big moment must not drop into darkness). Dark looks may be dark."""
    out: dict[int, list[str]] = {}
    lum = []
    for img in frames:
        a = np.asarray(img, np.float32)[::4, ::4]
        y = (a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722) / 255.0
        lum.append((float(y.mean()), float((y < 0.04).mean())))
    for i, ((mean, black), dark) in enumerate(zip(lum, dark_looks, strict=False)):
        if dark:
            continue
        if mean < 0.18:
            out.setdefault(i, []).append("dark_frame")
        elif black > 0.25:
            out.setdefault(i, []).append("black_background")
        elif i and not dark_looks[i - 1] and mean < 0.5 * lum[i - 1][0]:
            out.setdefault(i, []).append("dark_after_big")
    return out


GLARE = 0.2  # share of the picture: calm shots stay under 0.16, lava filling the lens was 0.25-0.42


def glare(img: np.ndarray) -> float:
    """Share of the picture that is bright coloured glow: lava, a flame or a hot coil right at the lens is a blurry
    bright bar nobody can read (yellow caption words are ~2 %)."""
    a = img[::2, ::2].astype(np.float32)
    mx, mn = a.max(2), a.min(2)
    return float(((mx > 225) & (mx - mn > 0.22 * mx)).mean())


def empty_picture(img: np.ndarray) -> bool:
    """A still with (almost) nothing in it: only the background and grid."""
    small = img[::8, ::8].astype(np.float32)
    return float(small.std()) < 9.0


def fix_local(plan: dict, i: int, problems: list[str]) -> list[str]:
    """Repair a shot's plan for the problems found. Returns what changed (in plain words)."""
    sc = plan["scenes"][i]
    cam = sc["camera"]
    done = []
    back = "cut_off" in problems or any(p.startswith(("person_unseen:", "prop_unseen:")) for p in problems)
    for p in problems:
        if p in ("target_too_small", "empty_picture", "mostly_empty") and not back:  # (never closer AND back)
            cam["zoom"] = round(min(2.5, max(1.0, float(cam.get("zoom", 1.0))) * 1.4), 2)
            cam.pop("distance", None)
            if cam.get("move") in ("fly_over", "pull_out", "top_down", "reveal"):
                cam["move"] = "push_in"
            if p == "mostly_empty":  # a wide subject in a tall frame: look down more, so the place fills the picture
                cam["height"] = min(60.0, float(cam.get("height", 24.0)) + 14)
            done.append("camera closer")
        elif p == "cut_off":
            cam["zoom"] = round(max(0.5, min(1.0, float(cam.get("zoom", 1.0))) * 0.8), 2)
            cam.pop("distance", None)
            done.append("whole object in the safe area")
        elif p == "glare":  # glowing parts fill the lens: step back, sharp (a macro blurs them into bright bars)
            cam["zoom"] = round(max(0.3, float(cam.get("zoom", 1.0)) / 1.6), 2)
            cam.pop("distance", None)
            if cam.get("move") in ("macro", "hero", "zoom_into"):
                cam["move"] = "close_up"
            done.append("camera back from the glow")
        elif p == "target_too_big":
            cam["zoom"] = round(max(0.2, float(cam.get("zoom", 1.0)) / 1.5), 2)
            done.append("camera further away")
        elif p == "part_too_small":  # framed with its machine (or its whole sweep), the part is a speck: go right in
            cam["move"] = "macro"  # on it (a macro frames that part alone and follows it as it slides)
            cam.pop("zoom", None)
            done.append("camera right in on the part")
        elif p == "part_in_front":  # the engine could not come in front of it: go round it (back went deeper behind)
            cam["angle"] = float(cam.get("angle", 25.0)) + 55.0
            done.append("camera moved round the part in the way")
        elif (p.startswith("camera_inside") and "part_in_front" not in problems) or p == "under_floor":
            cam["zoom"] = round(max(0.2, float(cam.get("zoom", 1.0)) / 1.6), 2)
            cam["height"] = min(70.0, float(cam.get("height", 24.0)) + 12)
            cam.pop("distance", None)
            done.append("camera moved out and up")
        elif p in ("target_off_screen", "target_behind"):
            cam["move"] = "orbit"
            for k in ("distance", "fov", "then"):  # (a glide to a second part took it off its subject)
                cam.pop(k, None)
            done.append("camera aimed at the subject again")
        elif p == "labels_overlap":
            sc["labels"] = sc["labels"][:2]
            if len(sc["labels"]) == 2:
                sc["labels"][1]["at"] = 0.55  # the second one comes later
            done.append("fewer labels")
        elif p.startswith("subject_blocked"):
            cam["angle"] = float(cam.get("angle", 25.0)) + 55.0
            done.append("camera moved round so nothing hides the subject")
        elif p == "still_shot":  # nothing moves: the camera does
            cam["move"] = "push_in"
            done.append("the camera moves in (the shot stood still)")
        elif p == "label_off_screen":
            sc["labels"] = sc["labels"][:1]
            done.append("label kept on screen")
        elif p.startswith("unsynced:"):  # the named part must be seen: the camera goes to it on its word
            q, word = p.split(":")[1:3]
            if cam.get("then") or q == cam.get("part"):
                continue
            if cam.get("move") in ("hero", "macro", "zoom_into"):  # (a follow shot keeps following: it glides along)
                cam["move"] = "close_up"
            if not cam.get("part"):
                cam["part"] = q
            else:
                cam["then"] = {"part": q, "at": word}
            done.append(f"camera on {q} when “{word}” is said")
        elif p.startswith(
            ("person_unseen:", "prop_unseen:")
        ):  # the person the line mentions: step back so they are in the picture
            cam["zoom"] = round(max(0.3, float(cam.get("zoom", 1.0)) / 1.5), 2)
            cam.pop("distance", None)
            cam.pop("part", None)
            done.append("camera back: what the line names is in the picture")
        elif p in ("dark_frame", "black_background", "dark_after_big"):  # out of the dark thing, lit like the rest
            cam["zoom"] = round(max(0.3, float(cam.get("zoom", 1.0)) / 1.4), 2)
            cam["height"] = min(60.0, float(cam.get("height", 24.0)) + 10)
            cam.pop("distance", None)
            sc.pop("look", None)
            done.append("brighter: camera out of the dark, the place's own light")
    return list(dict.fromkeys(done))


def check(
    plan: dict, make_world, render_still, texts: list[str], rep=None, rounds: int = 2
) -> tuple[dict, list[str], list]:
    """Check every shot, fix what's broken. make_world(plan) → World; render_still(world, i) → image (HxWx3).

    Returns (plan, report lines, stills of the final plan)."""
    plan = copy.deepcopy(plan)
    report: list[str] = []
    world = make_world(plan)
    stills = [render_still(world, i) for i in range(len(world.scenes))]
    for _ in range(rounds):
        changed = set()
        for i in range(len(world.scenes)):
            probs = local_problems(world, i, label_tex=getattr(world, "label_tex", None)) + logic_problems(world, i)
            probs += sync_problems(world, i)
            if empty_picture(stills[i]):
                probs.append("empty_picture")
            elif glare(stills[i]) > GLARE:
                probs.append("glare")
            fixes = fix_local(plan, i, probs)
            if fixes:
                changed.add(i)
                report.append(f"Shot {i + 1}: " + ", ".join(fixes))
        if not changed:
            break
        world = make_world(plan)
        for i in changed:
            stills[i] = render_still(world, i)
    return plan, report, stills


SYNC_LAG = 0.5  # a part the narrator names must be on screen this soon after its word (seconds)


def sync_problems(world, i: int) -> list[str]:
    """'unsynced:<part>:<word>' for every key part of the filmed machine the narrator names in shot i that is not
    in the picture SYNC_LAG s after its word (off screen, or left out of a shot that films one part alone)."""
    from . import plan as P  # noqa: PLC0415
    from . import quality  # noqa: PLC0415

    sc = world.scenes[i]
    tgt = world._target(i)
    model = world.groups[tgt][0].model
    text = " ".join(w["w"] for w in sc["words"])
    own = world._cam_part(i)
    mine = P.named_at(text, own) if own else None
    out = []
    for q in quality.key_parts(model):
        hit = P.named_at(text, q, not P.shared_tail(model, q))
        if hit is None or hit[0] >= len(sc["words"]) or (mine and mine[0] == hit[0]):
            continue  # (one word, "engine", names the filmed upper engine too: the shot is in sync)
        t = min(sc["words"][hit[0]]["s"] - sc["start"] + SYNC_LAG, sc["dur"] * 0.98)
        if world.isolated(i) in ("hero", "macro"):  # only the filmed part is drawn
            shown = bool(set(world.part_names(model, q)) & set(world.part_names(model, own)))
        else:
            box = world.part_box(tgt, q, sc["start"] + t)
            eye, look, fov, _ = world.camera(i, t)
            shown = box is not None and piece_seen(eye, look, fov, world.size, box)
        if not shown:
            out.append(f"unsynced:{q}:{hit[1]}")
    return out + people_problems(world, i) + prop_problems(world, i)


def piece_seen(eye, look, fov, size, box, min_size: float = 0.03) -> bool:
    """A real piece of the box is in the picture: its on-screen part fills min_size of the frame (a long rope whose
    middle is off screen still counts; a part a few pixels big in a wide city shot does not)."""
    W, H = size
    corners = np.array([[x, y, z] for x in (box[0][0], box[1][0]) for y in (box[0][1], box[1][1])
                        for z in (box[0][2], box[1][2])])  # fmt: skip
    pts = project_points(eye, look, fov, (W, H), corners)
    if pts[:, 2].min() <= 0.05:  # partly behind the lens: its middle must be in the picture
        c = project_points(eye, look, fov, (W, H), ((np.asarray(box[0]) + np.asarray(box[1])) / 2)[None])[0]
        return bool(c[2] > 0.05 and 0 <= c[0] <= W and 0 <= c[1] <= H)
    w = min(pts[:, 0].max(), W) - max(pts[:, 0].min(), 0.0)
    h = min(pts[:, 1].max(), H) - max(pts[:, 1].min(), 0.0)
    return bool(w > 0 and h > 0 and max(w / W, h / H) >= min_size)


def prop_problems(world, i: int) -> list[str]:
    """'prop_unseen:<id>:<word>' for an object the line names that the shot frames with its subject
    (`World.named_props` in `focus_ids`) but that is not in the picture, or too small to see (under 3 % of the frame),
    SYNC_LAG s after its word. One too far to frame with the subject is left out (the camera keeps its subject)."""
    sc = world.scenes[i]
    W, H = world.size
    out = []
    for oid, hit in world.named_props(i):
        if oid not in world._focus[i]:
            continue
        t = min(sc["words"][hit[0]]["s"] - sc["start"] + SYNC_LAG, sc["dur"] * 0.98)
        lo, hi = world.group_box(oid, sc["start"] + t)
        eye, look, fov, _ = world.camera(i, t)
        corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        pts = project_points(eye, look, fov, (W, H), corners)
        c = pts.mean(0)
        size = max(np.ptp(pts[:, 0]) / W, np.ptp(pts[:, 1]) / H)
        if not (pts[:, 2].min() > 0.05 and 0 <= c[0] <= W and 0 <= c[1] <= H and size >= 0.03):
            out.append(f"prop_unseen:{oid}:{hit[1]}")
    return out


def people_problems(world, i: int) -> list[str]:
    """A person the line mentions ("two passengers", "the worker") must be in the picture SYNC_LAG s later: the
    machine's own riders ('unsynced:passenger:…', the camera glides to them) or a person standing in the area."""
    from ..validate_plan import PEOPLE  # noqa: PLC0415
    from .scene import word_norm  # noqa: PLC0415

    sc = world.scenes[i]
    k = next((n for n, w in enumerate(sc["words"]) if word_norm(w["w"]) in PEOPLE), None)
    if k is None:
        return []
    t = min(sc["words"][k]["s"] - sc["start"] + SYNC_LAG, sc["dur"] * 0.98)
    tgt = world._target(i)
    boxes = []
    T = sc["start"] + t
    rider = world.part_names(world.groups[tgt][0].model, "passenger")
    cam = sc["plan"]["camera"]
    if rider and "passenger" in (cam.get("part"), (cam.get("then") or {}).get("part")):
        return []  # the camera goes to the rider: the car is cut open in front of them
    area = world.groups[tgt][0].area
    for o in world.plan["objects"]:
        g = world.groups.get(o["id"])
        if o["asset"] in ("person", "people", "worker", "child") and g and g[0].area == area:
            boxes.append((f"person_unseen:{o['id']}", world.group_box(o["id"], T)))
    eye, look, fov, _ = world.camera(i, t)
    W, H = world.size
    for _, box in boxes:
        if box is None:
            continue
        pt = project_points(eye, look, fov, (W, H), ((box[0] + box[1]) / 2)[None])
        if pt[0, 2] > 0.05 and 0 <= pt[0, 0] <= W and 0 <= pt[0, 1] <= H:
            return []  # someone is in the picture
    if rider:  # riders sit inside the car's walls: the camera glides to them on the word
        return [f"unsynced:passenger:{sc['words'][k]['w'].strip('.,!?')}"]
    return [boxes[0][0]] if boxes else []


def logic_problems(world, i: int) -> list[str]:
    """Does shot i make sense? Pipes connected at both ends, moving tools touch what they move, nothing solid
    blocks the subject. (Floating things are grounded and loose pipes connected when the world is built.)"""
    from .logic import PUSHABLE, ROUTED  # noqa: PLC0415

    out = []
    sc = world.scenes[i]
    names = {a["target"].split(".")[0] for a in sc["plan"]["actions"]} | {sc["plan"]["camera"]["target"]}
    objs = {o["id"]: o for o in world.plan["objects"]}
    for oid in names:
        o = objs.get(oid)
        if o and o["asset"] in ROUTED and not (o.get("from") and o.get("to")):  # a conveyor or belt is no pipe
            out.append(f"open_pipe:{oid}")
    for a in sc["plan"]["actions"]:
        oid = a["target"].split(".")[0]
        if a["do"] != "move" or oid not in world.groups:
            continue
        inst = world.groups[oid][0]
        if "blade" in inst.model.anchors:  # a pile right next to the blade's path that it misses = a logic mistake
            ev = next((e for e in world.events_of.get(oid, []) if e.do == "move" and e.scene == i), None)
            if ev is None:
                continue
            S = world.state(inst, ev.start)["pos"].astype(float)
            D = world._dest(inst, ev).astype(float)
            d = D - S
            d[1] = 0
            L = float(np.linalg.norm(d)) or 1.0
            u = d / L
            linked = {k for k, links in world.push.items() if any(x[0] is ev for x in links)}
            for p in world.insts:
                if p.asset not in PUSHABLE or p.oid.startswith("_env") or (p.oid, p.index) in linked:
                    continue
                rel = p.pos - S
                along, lateral = float(np.dot(rel, u)), abs(float(rel[0] * -u[2] + rel[2] * u[0]))
                if 0 < along < L and lateral < 1.6:
                    out.append(f"tool_not_touching:{oid}")
                    break
    T = sc["start"] + sc["dur"] * 0.6
    eye, tgt, fov, fade = world.camera(i, sc["dur"] * 0.6)
    iso = world.isolated(i) if hasattr(world, "isolated") else ""
    parents = {world.mounts[f][0].oid for f in world._focus[i] if f in getattr(world, "mounts", {})}
    if fade < 0.5 and iso not in ("hero", "macro", "subject"):  # isolated shots draw only the subject
        world._aim_i = i
        for inst in world.insts:
            if inst.oid.startswith("_env") or inst.oid in world._focus[i] or inst.asset in ROUTED:
                continue
            if inst.oid in parents:
                continue  # the thing it sits in (a car around its engine, a mine around its shelter): its parts in
                # the way are left out when the picture is drawn
            if any(p.shell for p in inst.model.parts):
                continue  # walls and roofs in the way are left out automatically
            st = world.state(inst, T)
            if st["vis"] > 0.5 and world._blocks(inst, st, eye, tgt):
                out.append(f"subject_blocked:{inst.oid}")
                break
    return out


# ---------------------------------------------------------------------------------------------------------------
# Brightness jumps (Part 14): no flash, pop or flicker between two frames, except at a hard cut
# ---------------------------------------------------------------------------------------------------------------
JUMP_LIMIT = 0.15  # a change of more than 15 % between two frames (whole picture or one ninth of it) is a jump


def luma_grid(img: np.ndarray, grid: int = 3) -> np.ndarray:
    """Mean brightness (0..1) of the whole frame and of a grid x grid split: (1 + grid*grid,)."""
    a = np.asarray(img, np.float32)
    lum = (a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722) / 255.0
    H, W = lum.shape
    cells = [
        lum[H * y // grid : H * (y + 1) // grid, W * x // grid : W * (x + 1) // grid].mean()
        for y in range(grid)
        for x in range(grid)
    ]
    return np.array([lum.mean(), *cells], np.float32)


def cut_times(world) -> list[float]:
    """Where the picture is ALLOWED to change at once: hard cuts and jumps into/out of the micro world."""
    out = []
    for i in range(1, len(world.scenes)):
        prev, cur = world._cams[i - 1], world._cams[i]
        if cur["cut"] or prev["move"] == "zoom_into" or prev["micro"] != cur["micro"]:
            out.append(float(world.scenes[i]["start"]))
    return out


def brightness_jumps(
    lumas: np.ndarray, fps: float, cuts: list[float], limit: float = JUMP_LIMIT, held: np.ndarray | None = None
) -> list[dict]:
    """Problems between frames (a hard cut, ±1 frame, may change everything):
    * jump: the whole picture gets brighter/darker by more than `limit` from one frame to the next;
    * pop: with the camera held still (`held[k]` = frame k filmed from frame k-1's camera), one ninth of the picture
      changes by more than `limit`: a flash, a part popping in/out, a colour snapping. Camera moves don't count;
    * strobe: one ninth of the picture flickers up and down 4+ times within a second (steps over 6 %), measured
      with the camera held still when `held` is given (a fence sliding past is motion, not flicker).
    Returns [{t, kind, change}]."""
    L = np.asarray(lumas, np.float32)
    n = len(L)
    if n < 3:
        return []
    near_cut = np.zeros(n, bool)
    for c in cuts:
        k = int(round(c * fps))
        near_cut[max(0, k - 1) : min(n, k + 2)] = True
    d = L[1:] - L[:-1]  # change into frame k+1
    rel = np.abs(d) / np.maximum(np.maximum(L[1:], L[:-1]), 0.08)
    out = []
    for k in range(1, n):
        if near_cut[k] or near_cut[k - 1]:
            continue
        t = round(k / fps, 3)
        if rel[k - 1, 0] > limit:
            out.append({"t": t, "kind": "jump", "change": round(float(rel[k - 1, 0]), 3)})
            continue
        if held is not None:
            h = np.abs(held[k] - L[k - 1]) / np.maximum(np.maximum(held[k], L[k - 1]), 0.08)
            if float(h.max()) > limit:
                out.append({"t": t, "kind": "pop", "change": round(float(h.max()), 3)})
    win = int(round(fps))
    if held is not None:  # strobing is the world blinking (lights, glows), not the camera passing a fence
        d = np.asarray(held, np.float32)[1:] - L[:-1]
        rel = np.abs(d) / np.maximum(np.maximum(np.asarray(held, np.float32)[1:], L[:-1]), 0.08)
    for c in range(L.shape[1]):  # strobing: many quick up/down steps in one second
        steps = np.where(rel[:, c] > 0.06, np.sign(d[:, c]), 0.0)
        for k0 in range(0, n - 1 - win, win // 2):
            seg = steps[k0 : k0 + win]
            seg = seg[seg != 0]
            if len(seg) >= 5 and int(np.sum(seg[1:] != seg[:-1])) >= 4 and not near_cut[k0 : k0 + win + 1].any():
                out.append(
                    {"t": round(k0 / fps, 3), "kind": "strobe", "change": round(float(rel[k0 : k0 + win, c].max()), 3)}
                )
                break
    out.sort(key=lambda x: x["t"])
    return out


def scan_video(world, renderer, fps: float = 30.0, t0: float = 0.0, t1: float | None = None) -> tuple:
    """Every frame of [t0, t1) drawn (small is fine), plus the same moment filmed from the previous frame's camera.
    Returns (luma grids, held luma grids) for brightness_jumps. Labels are left out (they are overlays)."""
    t1 = world.total if t1 is None else t1
    n = int(round((t1 - t0) * fps))
    L, held, prev = [], [], None
    for k in range(n):
        T = t0 + k / fps
        cam = world.camera_at(T)
        L.append(luma_grid(renderer.render(world.frame(T, cam=cam))))
        held.append(luma_grid(renderer.render(world.frame(T, cam=prev))) if prev is not None else L[-1])
        prev = cam
    return np.stack(L), np.stack(held)
