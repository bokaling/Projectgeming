"""Set dressing: every area becomes a real place (ground pad, fences, lamps, props, people), automatically.

The plan only names the important objects. Here we add the small things around them, like a set designer:
a concrete, dirt or grass pad under the area, props along its edges (never on top of the main objects),
a person or two, lamp posts with warm light, and stands under pipes. Everything is placed from the plan
alone (seeded with zlib.crc32), so a frame still depends only on the plan and the time.
"""

from __future__ import annotations

import math
import zlib

import numpy as np

from . import presets, settings

FARM = {"cow", "pig", "sheep", "chicken", "horse", "barn", "manure", "tractor", "scraper", "hay_bale", "crops", "silo"}
TOWN = {"house", "skyscraper", "tree", "car", "bus"}
NO_PAD = {
    "pad",
    "ground",
    "terrain",
    "water",
    "platform",
    "wire",
    "power_line",
    "cloud",
    "sun",
    "planet",
    "pipe",
    "cable",
    "chain",
    "belt",
    "sea_surface",
}
FLOATERS = {"fish", "blood_cell", "cell", "glucose", "insulin", "smoke_cloud"}  # props that hang in the water/air
PROPS = {
    "farm": [("hay_bale", {}), ("bucket", {}), ("hay_bale", {}), ("bucket", {"color": "#d9534f"}), ("crate", {})],
    "industry": [("barrel", {}), ("crate", {}), ("barrel", {"color": "#f28c28"}), ("bucket", {"color": "#f4c430"})],
    "town": [("car", {}), ("bucket", {"color": "#4aa564"}), ("car", {"color": "#3d8fd6"})],
}
PEOPLE = {
    "farm": [{"shirt": "#c0443e", "pants": "#2f5fa8", "hat": "#d9bb62", "overalls": True, "stripes": True}],
    "industry": [{"shirt": "#f28c28", "pants": "#3a4450", "hat": "#f4c430"}],
    "town": [{"shirt": "#4aa564", "pants": "#3a4450", "hair": "#2a2a2e"}, {"shirt": "#9a6ad6", "pants": "#2f5fa8"}],
}


def _rng(*parts) -> np.random.Generator:
    return np.random.default_rng(zlib.crc32("/".join(map(str, parts)).encode()))


def inst_box(inst, pos=None, yaw=None, scale=1.0) -> tuple[np.ndarray, np.ndarray]:
    """World box of one placed object, rotation included."""
    pos = inst.pos if pos is None else pos
    yaw = inst.rot if yaw is None else yaw
    s = inst.scale * scale
    lo, hi = inst.lo * s, inst.hi * s
    a = math.radians(yaw)
    ca, sa = math.cos(a), math.sin(a)
    xs, zs = [], []
    for x in (lo[0], hi[0]):
        for z in (lo[2], hi[2]):
            xs.append(x * ca + z * sa)
            zs.append(-x * sa + z * ca)
    return (
        np.array([pos[0] + min(xs), pos[1] + lo[1], pos[2] + min(zs)]),
        np.array([pos[0] + max(xs), pos[1] + hi[1], pos[2] + max(zs)]),
    )


GROUNDS = {  # set pieces that are MEANT to touch the objects (what they stand on or hang from, walls, floors)
    "pad", "slab", "ground_plate", "floor_tiles", "planks", "wall", "turntable", "worktop", "kitchen_counter",
    "desk_table", "pipe_stand", "ground", "terrain", "street_road", "city_block", "sea_surface", "grass_patch",
    "bath_mat", "rug",
}  # fmt: skip


def keepout_box(inst, margin: float = 0.3) -> tuple[np.ndarray, np.ndarray]:
    """The space an object needs: its box plus everything its moving parts sweep (a seesaw plank tilting, a fan's
    blades, a robot arm reaching), plus a margin. No set dressing may go there."""
    lo, hi = inst.lo.astype(float).copy(), inst.hi.astype(float).copy()
    for p in inst.model.parts:  # only turning parts reach out of the box (pistons and valves stay inside)
        ms = p.motion if isinstance(p.motion, list) else [p.motion or {}]
        turns = any(m.get("type") in ("spin", "swing", "open") for m in ms) or p.kind in ("blade", "wheel", "rocker")
        if not turns or not len(p.geo.pos):
            continue
        piv = np.asarray(p.pivot, float)
        r = float(np.linalg.norm(p.geo.pos - piv, axis=1).max())
        lo, hi = np.minimum(lo, piv - r), np.maximum(hi, piv + r)
    lo[1] = max(lo[1], inst.lo[1])  # nothing sweeps below the floor it stands on
    s = inst.scale
    box_lo, box_hi = inst_box(inst)
    a = math.radians(inst.rot)
    ca, sa = math.cos(a), math.sin(a)
    xs = [x * ca + z * sa for x in (lo[0] * s, hi[0] * s) for z in (lo[2] * s, hi[2] * s)]
    zs = [-x * sa + z * ca for x in (lo[0] * s, hi[0] * s) for z in (lo[2] * s, hi[2] * s)]
    out_lo = np.array([inst.pos[0] + min(xs), inst.pos[1] + lo[1] * s, inst.pos[2] + min(zs)])
    out_hi = np.array([inst.pos[0] + max(xs), inst.pos[1] + hi[1] * s, inst.pos[2] + max(zs)])
    return np.minimum(out_lo, box_lo) - margin, np.maximum(out_hi, box_hi) + margin


def clear_of(items: list[dict], boxes: list[tuple], make_box) -> list[dict]:
    """Drop set pieces that would sit in or on an object of the plan (a rock on a seesaw plank, a crate in a
    machine): `make_box(item)` gives an item's world box, `boxes` the keep-out boxes of the plan's objects."""
    out = []
    for it in items:
        if it["asset"] in GROUNDS or not boxes:
            out.append(it)
            continue
        lo, hi = make_box(it)
        if any(np.all(lo < b[1]) and np.all(hi > b[0]) for b in boxes):
            continue
        out.append(it)
    return out


def dress(world) -> list[dict]:
    """Extra objects (plan format, world coordinates in 'at') for every normal area of the world."""
    out = []
    rects = []  # (cx, cz, w, d, kind) of every area pad: for the ground under everything and the roads between
    micro = {a["id"] for a in world.plan["areas"] if a.get("micro")}
    for area in world.plan["areas"]:
        aid = area["id"]
        if aid in micro:  # inside food (soup, a stomach): a muddy floor and floating bits of food all around
            insts = [i for i in world.insts if i.area == aid]
            if not insts or presets.micro_look(world._area_words(aid)) != "micro_warm":
                continue  # water, air, blood, crystals: only their own colour around them, no stray bits
            c = np.mean([i.pos for i in insts], 0)
            out.append(
                {
                    "asset": "pad",
                    "area": aid,
                    "at": (float(c[0]), 0.0, float(c[2])),
                    "params": {"w": 26.0, "d": 26.0, "color": "#3b2a1c"},
                }
            )
            rng = _rng(aid, "micro")
            for k in range(34):
                a, r = rng.uniform(0, 2 * math.pi), rng.uniform(2.0, 9.0)
                out.append(
                    {
                        "asset": "ball",
                        "area": aid,
                        "rot": float(rng.uniform(0, 360)),
                        "at": (
                            float(c[0] + r * math.cos(a)),
                            float(rng.uniform(0.3, 4.5)),
                            float(c[2] + r * math.sin(a)),
                        ),
                        "params": {
                            "r": round(float(rng.uniform(0.12, 0.45)), 2),
                            "color": ["#6b4a2c", "#8a6a3c", "#4f3a22", "#a08050"][k % 4],
                        },
                    }
                )
            continue
        insts = [i for i in world.insts if i.area == aid and i.asset not in NO_PAD]
        if not insts:
            continue
        setting = area.get("setting")
        look0 = getattr(world, "look", {}) or {}
        if (
            setting
            and setting not in settings.OLD_STYLE
            and not look0.get("natural")
            and look0.get("base", "x") is not None
        ):
            # a real place around the machine (kitchen, garage…); open nature (sea floor, sand, flesh) stays as it is
            out += settings.dress(world, area, setting, insts)
            continue
        boxes = [inst_box(i) for i in insts]
        lo = np.min([b[0] for b in boxes], 0)
        hi = np.max([b[1] for b in boxes], 0)
        names = {i.asset for i in insts}
        kind = "farm" if names & FARM else ("town" if names & TOWN else "industry")
        kind = {"farm": "farm", "town": "town", "site": "industry"}.get(setting, kind)
        margin = 2.6
        cx, cz = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2
        w, d = hi[0] - lo[0] + 2 * margin, hi[2] - lo[2] + 2 * margin
        look = getattr(world, "look", {}) or {}
        if look.get("base", "x") is None:
            continue  # space: no ground, things float in the void
        pad_color = {"farm": "dirt", "town": "grass", "industry": "concrete"}[kind]
        if getattr(world, "preset", "studio") not in ("studio", "farm") and look.get("pad"):
            pad_color = look["pad"]
        if not look.get("natural"):  # open ground (sand, sea floor…) needs no pad, plate or roads
            out.append(
                {
                    "asset": "pad",
                    "area": aid,
                    "at": (cx, 0.0, cz),
                    "params": {"w": round(w, 2), "d": round(d, 2), "color": pad_color},
                }
            )
            rects.append((cx, cz, w, d, kind))
        rng = _rng(aid, kind)

        def free(x, z, r=0.7):
            return all(not (b[0][0] - r < x < b[1][0] + r and b[0][2] - r < z < b[1][2] + r) for b in boxes)

        # spots along the edges of the pad, inside it
        spots = []
        for k in range(18):
            side = k % 4
            u = rng.uniform(-0.45, 0.45)
            if side == 0:
                x, z = cx + u * w, cz - d / 2 + 1.0
            elif side == 1:
                x, z = cx + u * w, cz + d / 2 - 1.0
            elif side == 2:
                x, z = cx - w / 2 + 1.0, cz + u * d
            else:
                x, z = cx + w / 2 - 1.0, cz + u * d
            if free(x, z) and all(math.hypot(x - a, z - b) > 1.6 for a, b in spots):
                spots.append((x, z))
        props = PROPS[kind]
        if getattr(world, "preset", "studio") not in ("studio", "farm") and look.get("props"):
            props = [(a, {}) if isinstance(a, str) else a for a in look["props"]]  # (a name, or (name, params))
        for k, (x, z) in enumerate(spots[:5]):
            asset, params = props[k % len(props)]
            y = float(rng.uniform(1.2, 4.5)) if asset in FLOATERS else 0.0
            out.append(
                {"asset": asset, "area": aid, "at": (x, y, z), "rot": float(rng.uniform(0, 360)), "params": params}
            )
        themed = getattr(world, "preset", "studio") not in ("studio", "farm")
        people = look["people"] if themed and "people" in look else PEOPLE[kind]
        if float(np.max(hi - lo)) < 0.8:  # beside a bee on a flower, a person is a pair of giant legs in every close-up
            people = []
        for k, (x, z) in enumerate(spots[5 : 5 + len(people)]):
            yaw = math.degrees(math.atan2(-(cz - z), cx - x))  # look toward the middle of the area
            out.append(
                {"asset": "person", "area": aid, "at": (x, 0.0, z), "rot": yaw, "params": {**people[k], "seed": k + 1}}
            )
        wild = look.get("natural") and max(w, d) > 30  # a dam, a bridge in open nature: a wood around it, to scale
        for k in range(int(min(36, max(w, d) / 4)) * 3 if wild else 0):
            a, gap = rng.uniform(0, 2 * math.pi), rng.uniform(2.0, 0.4 * max(w, d))
            x, z = cx + math.cos(a) * (w / 2 + gap), cz + math.sin(a) * (d / 2 + gap)
            if free(x, z, 3.0) and all(math.hypot(x - p[0], z - p[2]) > 5.0 for p in (o["at"] for o in out[-40:])):
                h = round(float(np.clip(max(w, d) * rng.uniform(0.05, 0.1), 4.0, 14.0)), 1)
                out.append({"asset": "tree", "area": aid, "at": (x, 0.0, z), "rot": float(rng.uniform(0, 360)),
                            "params": {"h": h, "kind": "pine" if k % 3 else "round", "seed": k + 1}})  # fmt: skip
        fence = "fence" if kind == "farm" else "railing"
        if themed and "fence" in look:
            fence = look["fence"]
        if look.get("natural") and not (themed and "fence" in look):
            fence = ""  # open nature: no railing across a valley or behind a bee
        if kind != "town" and fence:  # a fence or railing along the back, lamps at the back corners
            n = max(1, int(w // 6))
            for k in range(n):
                x = cx - w / 2 + 3 + k * 6
                if free(x, cz - d / 2 + 0.3, 0.2):
                    out.append(
                        {"asset": fence, "area": aid, "at": (x, 0.0, cz - d / 2 + 0.3), "params": {"length": 6.0}}
                    )
        for x in (cx - w / 2 + 0.6, cx + w / 2 - 0.6) if not (themed and look.get("lamps") is False) else ():
            if free(x, cz - d / 2 + 0.6, 0.3):
                out.append(
                    {"asset": "lamp_post", "area": aid, "at": (x, 0.0, cz - d / 2 + 0.6), "rot": -90.0, "params": {}}
                )
    if rects:  # one ground under the whole site (no islands in the void) + gravel roads between the places
        x0 = min(r[0] - r[2] / 2 for r in rects) - 10
        x1 = max(r[0] + r[2] / 2 for r in rects) + 10
        z0 = min(r[1] - r[3] / 2 for r in rects) - 10
        z1 = max(r[1] + r[3] / 2 for r in rects) + 10
        kinds = [r[4] for r in rects]
        base = "#5f7a4c" if ("farm" in kinds or "town" in kinds) else "#6d7377"
        if getattr(world, "preset", "studio") not in ("studio", "farm") and (getattr(world, "look", {}) or {}).get(
            "base"
        ):
            base = world.look["base"]
        out.append(
            {
                "asset": "ground_plate",
                "area": world.plan["areas"][0]["id"],
                "at": ((x0 + x1) / 2, 0.0, (z0 + z1) / 2),
                "params": {"w": round(x1 - x0, 1), "d": round(z1 - z0, 1), "color": base},
            }
        )
        order = sorted(rects, key=lambda r: r[0])
        for a, b in zip(order[:-1], order[1:]):
            xa, xb = a[0] + a[2] / 2, b[0] - b[2] / 2
            if xb - xa > 0.2:
                out.append(
                    {
                        "asset": "pad",
                        "area": world.plan["areas"][0]["id"],
                        "at": ((xa + xb) / 2, 0.0, (a[1] + b[1]) / 2),
                        "params": {"w": round(xb - xa + 0.4, 2), "d": 3.2, "color": "gravel"},
                    }
                )
    for inst in world.insts:  # stands under pipes that run low over the ground
        if (getattr(world, "look", {}) or {}).get("natural"):
            break
        path = (
            inst.model.paths.get("flow")
            if inst.asset == "pipe" and inst.model.parts and inst.model.parts[0].name == "pipe"
            else None
        )
        if not path:
            continue
        m = world.inst_matrix(
            inst, {"pos": inst.pos, "yaw": inst.rot, "scale": 1.0, "vis": 1.0, "shake": np.zeros(3), "bob": 0.0}
        )
        pts = [(m @ np.append(np.asarray(p, np.float32), 1.0))[:3] for p in path]
        for a, b in zip(pts[:-1], pts[1:]):
            seg = float(np.linalg.norm(b - a))
            for k in range(1, int(seg // 2.5) + 1):
                p = a + (b - a) * (k * 2.5 / seg)
                if 0.4 < p[1] < 3.0 and abs(b[1] - a[1]) < 0.3:
                    out.append(
                        {
                            "asset": "pipe_stand",
                            "area": inst.area,
                            "at": (float(p[0]), 0.0, float(p[2])),
                            "params": {"h": round(float(p[1]) - 0.2, 2)},
                        }
                    )
    return out
