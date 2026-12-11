"""The scene plan: strict JSON that describes ONE continuous 3D world and what happens in every scene.

{
  "title": "How cow poop becomes electricity",
  "areas":   [{"id": "barn", "x": 0, "z": 0}, …]                 (places along the world; x/z optional)
  "objects": [{"id": "cows", "asset": "cow", "area": "barn", "pos": [0, -2.4], "y": 0, "rot": -90, "scale": 1,
               "count": 5, "layout": "row", "spacing": 2.6, "color": "", "params": {}, "hidden": false}, …]
  "scenes":  [{"id": "s01", "camera": {"move": "orbit", "target": "barn1", "angle": 30, "height": 25},
               "actions":  [{"do": "appear", "target": "piles", "at": "manure"}, …],
               "labels":   [{"target": "tank1", "text": "Storage tank", "kind": "part", "at": "tank"}],
               "keywords": [{"text": "2,000 cows", "kind": "number", "at": "2,000"}]}, …]
}

`validate()` repairs anything the AI got wrong (unknown assets → closest asset, missing targets → a
sensible one, numbers clamped, scene count = script scene count) and lists every fix it made.
"""

from __future__ import annotations

import copy
import functools
import re

from .. import beats
from . import assets, quality
from . import settings as settings_mod

CAMERA_MOVES = {
    "orbit": "circle slowly around the target",
    "push_in": "move closer to the target",
    "pull_out": "move back to reveal more",
    "fly_over": "glide over the target from one side to the other",
    "top_down": "look down from above",
    "close_up": "very close on the target",
    "low_angle": "low, looking up (big and dramatic)",
    "follow": "follow a moving target",
    "zoom_into": "dive into the target (then the next scene is inside it)",
    "cutaway": "orbit while it is cut open",
    "static": "almost still",
    "reveal": "start close and pull far back",
    "hero": "HERO PART CUTAWAY: target 'obj.part' (one piston, one valve): that ONE part alone, big, cut in half "
    "(cut faces in deep red), inside its machine (shown as a faint ghost) on its floor",
    "macro": "extreme close-up on a dark background with glow and shallow depth of field (the most dramatic "
    "moment: add glow / sparks / flow)",
}
ACTIONS = {
    "appear": "pop in",
    "disappear": "shrink away",
    "grow": "grow (from → to size)",
    "move": "move to a place",
    "spin": "run the machine: engines, motors, compressors, pumps, fans and wheels move (speed 0.3-2)",
    "fill": "liquid level rises (from → to)",
    "drain": "liquid level falls",
    "flow": "particles flow from the target to 'to' (REQUIRED: the object id it goes into, or a pipe id); "
    "style: waves (rippling wave fronts), arc (electricity), heat (shimmer), air (streaks), water (streaks)",
    "bubbles": "bubbles rise from it",
    "smoke": "smoke puffs rise",
    "sparks": "electric sparks travel from the target to 'to' (an object id); with no 'to': a shower flies out of the part and falls (lava bombs, a grinder)",
    "light_on": "lights/windows/screens turn on",
    "light_off": "lights turn off",
    "glow": "pulse with light",
    "tint": "a part slowly changes colour to 'color' (#rrggbb) over the shot and keeps it: toast browns, steel heats "
    "red, a leaf turns red, litmus turns pink",
    "alarm": "pulse red (danger)",
    "shake": "shake",
    "cutaway": "cut it open to show the inside",
    "xray": "make the outside see-through",
    "float": "gently bob and turn (micro world, space)",
    "show_part": "make a hidden part appear (e.g. 'crust')",
    "hide_part": "hide a part",
    "count_up": "a number counts up",
    "drop": "fall from above and land with a plop (a poop, a box, a coin…); 'from' = height in m",
    "open": "open the machine's doors / lid / valve / flapper (whole object, or one part: 'fridge1.door')",
    "close": "close them again",
    "snap": "a rope/cable SNAPS (target 'lift1.ropes'): it breaks, the loose ends whip back, the car drops a little "
    "and the safety brakes clamp onto the rails with sparks",
    "clamp": "brakes clamp shut with a shower of sparks (target 'lift1.safety_brakes')",
    "lift": "move the machine's lifting part to a level: 'to': 1 = top, 0 = bottom (an elevator car rises, its "
    "counterweight goes down, the ropes and pulley follow)",
}
WIDE_MOVES = {"fly_over", "pull_out", "top_down", "reveal"}
KINDS = {"problem": "red", "part": "orange", "number": "white", "info": "teal", "wow": "yellow"}
LAYOUTS = {"grid", "row", "circle", "scatter", "column"}
ALIASES = {
    "rotate": "spin",
    "turn": "spin",
    "run": "spin",
    "start": "spin",
    "turn_on": "light_on",
    "light": "light_on",
    "lights_on": "light_on",
    "fill_up": "fill",
    "pour": "flow",
    "particles": "flow",
    "travel": "move",
    "drive": "move",
    "slide": "move",
    "pop_in": "appear",
    "show": "appear",
    "fade_in": "appear",
    "hide": "disappear",
    "fade_out": "disappear",
    "explode": "shake",
    "highlight": "glow",
    "pulse": "glow",
    "cut": "cutaway",
    "section": "cutaway",
    "cross_section": "cutaway",
    "see_through": "xray",
    "x_ray": "xray",
    "electricity": "sparks",
    "bob": "float",
    "wobble": "float",
    "warn": "alarm",
    "danger": "alarm",
    "empty": "drain",
    "steam": "smoke",
    "raise": "lift",
    "go_up": "lift",
    "rise": "lift",
    "lower": "lift",
    "go_down": "lift",
    "ascend": "lift",
    "descend": "lift",
    "unlock": "open",
    "shut": "close",
    "operate": "spin",
    "work": "spin",
    "break": "snap",
    "snaps": "snap",
    "cut_rope": "snap",
    "rope_break": "snap",
    "grip": "clamp",
    "brake": "clamp",
    "clamps": "clamp",
}
CAM_ALIASES = {
    "zoom_in": "push_in",
    "zoom": "push_in",
    "dolly_in": "push_in",
    "zoom_out": "pull_out",
    "aerial": "fly_over",
    "flyover": "fly_over",
    "fly_through": "fly_over",
    "track": "follow",
    "overhead": "top_down",
    "birds_eye": "top_down",
    "closeup": "close_up",
    "close": "close_up",
    "dive": "zoom_into",
    "into": "zoom_into",
    "x_ray": "cutaway",
    "cross_section": "cutaway",
    "still": "static",
    "circle": "orbit",
    "rotate": "orbit",
    "hero_cutaway": "hero",
    "hero_part": "hero",
    "extreme_close_up": "macro",
    "macro_shot": "macro",
    "detail": "macro",
}
NUM = (int, float)


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9_]+", "_", str(text or "").lower()).strip("_")
    return s or "obj"


def _num(v, default, lo, hi):
    try:
        x = float(v)
        if x != x:  # NaN
            raise ValueError
        return float(max(lo, min(hi, x)))
    except (TypeError, ValueError):
        return float(default)  # always a float: 0 and 0.0 must give the same fingerprint


def _xy(v, default=(0.0, 0.0)):
    if isinstance(v, dict):
        v = [v.get("x", 0), v.get("z", v.get("y", 0))]
    if isinstance(v, (list, tuple)) and len(v) >= 2:
        if len(v) == 3:  # [x, y, z] given: use x and z
            v = [v[0], v[2]]
        return [_num(v[0], default[0], -80, 80), _num(v[1], default[1], -80, 80)]
    return list(default)


def _clean(text) -> str:
    """Screen text with single spaces. Never cut: a long label or keyword is drawn smaller (validate_plan warns)."""
    return " ".join(str(text or "").split())


@functools.lru_cache(maxsize=256)
def _has_path(asset: str) -> bool:
    """Things that carry a flow along themselves (pipes, wires, a blood vessel, the intestine)."""
    if assets.REGISTRY[asset].name in ("pipe", "wire"):
        return True
    try:
        return bool(assets.build(asset).paths.get("flow"))
    except Exception:  # noqa: BLE001
        return False


def auto_cutaway(i: int, camera: dict, actions: list, objects: list, done: set) -> dict | None:
    """A machine made to be cut open ("cutaway" tag) shown working or aimed at one of its inner parts: open it up
    once (it stays open), so the viewer sees the works. Not on the hook (shot 1 shows the outside first)."""
    tgt = camera["target"]
    if tgt in done or any(a["do"] in ("cutaway", "xray") and a["target"].split(".")[0] == tgt for a in actions):
        return None
    o = next((x for x in objects if x["id"] == tgt), None)
    if o is None or "cutaway" not in assets.REGISTRY[o["asset"]].tags:
        return None
    if i == 0:  # the hook shows the outside, unless it is about a part hidden inside (a spark in a cylinder)
        if not camera.get("part") or not _inner_part(o, camera["part"]):
            return None
    working = any(
        a["target"].split(".")[0] == tgt and a["do"] in ("spin", "lift", "open", "flow", "fill", "drain")
        for a in actions
    )
    if not working and not camera.get("part"):
        return None
    inside = any(a["target"].split(".")[0] == tgt and a["do"] in ("flow", "fill", "drain") for a in actions)
    if camera.get("part") and not inside and not _inner_part(o, camera["part"]):
        return None  # it films an outside part (a dam's lake, a door): the casing opens when the works are filmed
    return {"do": "cutaway", "target": tgt, "at": 0.0, "keep": True}


def _inner_part(o: dict, name: str) -> bool:
    """Is this part of the machine inside its shell (not one of the outer walls)?"""
    return quality.inner_part(assets.build(o["asset"], **o["params"]), name)


def _paths_of(o: dict) -> set:
    try:
        return set(assets.build(o["asset"], **o["params"]).paths)
    except Exception:  # noqa: BLE001
        return set()


def _flow_target(src: str, objects: list, scene: dict, target) -> str:
    """Where a flow without a 'to' goes: along a pipe/cable that starts at it, else to another thing the same shot
    names, else to the nearest object in its area that has an inlet. '' = nothing sensible (the flow is removed)."""
    by_id = {o["id"]: o for o in objects}
    me = by_id.get(src)
    if me is None:
        return ""
    for o in objects:  # a pipe from this object: the flow follows it
        if str(o.get("from", "")).split(".")[0] == src and o["id"] != src:
            return o["id"]
    names = [(scene.get("camera") or {}).get("target")] if isinstance(scene.get("camera"), dict) else []
    names += [a.get("target") for a in (scene.get("actions") or []) if isinstance(a, dict)]
    names += [lb.get("target") for lb in (scene.get("labels") or []) if isinstance(lb, dict)]
    for n in names:
        t = target(n, "").split(".")[0] if n else ""
        if t and t != src and t in by_id:
            return t

    def has_inlet(o):
        try:
            return "inlet" in assets.build(o["asset"], **o["params"]).anchors
        except Exception:  # noqa: BLE001
            return False

    near = [o for o in objects if o["id"] != src and o["area"] == me["area"] and has_inlet(o)]
    if near:
        return min(near, key=lambda o: (o["pos"][0] - me["pos"][0]) ** 2 + (o["pos"][1] - me["pos"][1]) ** 2)["id"]
    return ""


CITY_WORDS = re.compile(
    r"\b(big city|the city|a city|cities|downtown|metropolis|skyline|city streets?|"
    r"new york|manhattan|tokyo|london|dubai)\b"
)
NIGHT_WORDS = re.compile(r"\b(at night|night time|nighttime|midnight|after dark|in the dark city|by night)\b")
SUNSET_WORDS = re.compile(r"\b(sunset|dusk|evening|golden hour|sundown)\b")


def guess_setting(aid: str, objects: list, raw_scenes: list, texts: list | None) -> str:
    """farm / town / site (the old pads with props) for farms, towns and industrial sites; else from the words."""
    from .decor import FARM, TOWN  # noqa: PLC0415

    mine = [o for o in objects if o["area"] == aid]
    names = {o["asset"] for o in mine}
    if names & FARM:
        return "farm"
    if names & TOWN and not names & {"elevator"}:
        return "town"
    words: list = []
    names = [o["asset"].replace("_", " ") for o in mine]
    ids = {o["id"] for o in mine}
    for k, sc in enumerate(raw_scenes):
        tgt = str(((sc.get("camera") or {}) if isinstance(sc, dict) else {}).get("target") or "").split(".")[0]
        if tgt in ids and texts and k < len(texts):
            words.append(str(texts[k]))
    found = settings_mod.guess(words, names)
    if found == "studio" and any(
        {"industry", "energy"} & set(assets.REGISTRY[o["asset"]].tags)
        and "machine" not in assets.REGISTRY[o["asset"]].tags
        for o in mine
    ):
        return "site"
    return found


PART_WORDS = {
    "cable": "rope",
    "cables": "ropes",
    "wire_rope": "ropes",
    "hoist_cable": "ropes",
    "button": "panel",
    "buttons": "car_panel",
    "button_panel": "car_panel",
    "lamp": "light",
    "elevator_car": "car",
    "cabin": "car",
    "brakes": "safety_brakes",
    "pulley": "sheave",
    "spark_plug": "plug",
    "valves": "intake_valves",
    "cylinder": "liner",
    "crank": "crankshaft",
}


FLOW_STYLES = ("waves", "arc", "heat", "air", "water", "light")


def flow_style(params: dict) -> str:
    """How a flow looks: its own "style", else guessed from the path it runs along ('' = glowing dots)."""
    if params.get("style") in FLOW_STYLES:
        return params["style"]
    name = str(params.get("path") or "")
    for style, words in (
        ("waves", ("wave", "micro", "radio", "signal")),
        ("arc", ("power", "wire", "current", "electric", "spark")),
        ("heat", ("heat", "hot")),
        ("air", ("air", "wind", "intake", "exhaust", "bypass", "draft")),
        ("water", ("water", "drain", "rinse")),
        ("light", ("light", "ray", "beam", "laser", "photon")),  # thin bright rays (an eye, a lens, a fibre)
    ):
        if any(w in name for w in words):
            return style
    return ""


NO_THEN = ("hero", "macro", "zoom_into")  # moves that film ONE thing (a follow shot glides along with it)


def named_at(text: str, name: str, loose: bool = True) -> tuple[int, str] | None:
    """(word index, word) where the narration names a part ('safety_brakes' → “brakes”), None if never said.
    Plurals count ('rope' = “ropes”); a long last word alone counts too ('speed governor' = “governor”) when loose."""
    from .scene import word_norm  # noqa: PLC0415

    toks = [word_norm(w) for w in str(text).split()]
    phrase = [word_norm(x) for x in str(name).replace("_", " ").split() if word_norm(x)]

    def same(a, b):
        return a == b or a in (b + "s", b + "es") or b in (a + "s", a + "es")

    if not phrase:
        return None
    for k in range(len(toks) - len(phrase) + 1):
        if all(same(toks[k + j], phrase[j]) for j in range(len(phrase))):
            return k, toks[k]
    if loose and len(phrase) > 1 and len(phrase[-1]) >= 5:
        return next(((k, t) for k, t in enumerate(toks) if same(t, phrase[-1])), None)
    return None


def shared_tail(model, name: str) -> bool:
    """Another part ends in the same word: “charge” alone names neither ground_charges nor positive_charges."""
    tail = name.rsplit("_", 1)[-1]
    return "_" in name and any(p.name != name and p.name.rsplit("_", 1)[-1] == tail for p in model.parts)


def sync_words(scene: dict, model, i: int) -> list[str]:
    """The picture follows the words: a label, action or keyword without an 'at' starts on the word that names
    it, and a camera on one part glides to a second part of the machine on the word that names it."""
    from .scene import World  # noqa: PLC0415

    text, notes = scene.get("text", ""), []
    for kind in ("labels", "actions", "keywords"):
        for it in scene[kind]:
            if "at" in it:
                continue
            tg = str(it.get("target", ""))
            names = [it.get("text", "")] + [it.get("part") or (tg.split(".", 1)[1] if "." in tg else "")]
            hit = next((h for h in (named_at(text, n) for n in names if n) if h), None)
            if hit:
                it["at"] = hit[1]
                notes.append(f"scene {i + 1}: {kind[:-1]} '{names[0] or names[1]}' starts on the word “{hit[1]}”")
    cam = scene["camera"]
    p0 = cam.get("part")
    if not p0 or cam["move"] in NO_THEN or "then" in cam:
        return notes
    own = set(World.part_names(model, p0))
    first = named_at(text, p0)
    cands = quality.key_parts(model) + [lb["part"] for lb in scene["labels"] if lb.get("part")]
    later = sorted(
        (h[0], q, h[1])
        for q in dict.fromkeys(cands)
        if (h := named_at(text, q, not shared_tail(model, q)))
        and (first is None or h[0] > first[0])
        and not own & set(World.part_names(model, q))
    )
    if later:
        cam["then"] = {"part": later[0][1], "at": later[0][2]}
        notes.append(f"scene {i + 1}: the camera moves on to {later[0][1]} on the word “{later[0][2]}”")
    return notes


HUD_KINDS = {  # kind: (label, unit)
    "speed": ("SPEED", "km/h"),
    "pressure": ("PRESSURE", "bar"),
    "temperature": ("TEMP", "°C"),
    "volts": ("VOLTAGE", "V"),
    "money": ("COST", "$"),
    "time": ("TIME", "s"),
}


def _viral(p: dict, out: dict, n: int, fixes: list) -> None:
    """Live counters (`hud`: kind + one value per shot, null = hidden), a countdown timer (`countdown`:
    seconds, from scene) and an A or B question at the end (`choice`: question, a, b)."""
    huds = p.get("hud") if isinstance(p.get("hud"), list) else [p["hud"]] if isinstance(p.get("hud"), dict) else []
    keep = []
    for h in huds[:2]:  # two counters at most: more is clutter
        kind = h.get("kind") if isinstance(h, dict) else None
        if kind not in HUD_KINDS:
            fixes.append(f"hud: unknown kind '{kind}' removed (use {', '.join(HUD_KINDS)})")
            continue
        vals_in = h.get("values") if isinstance(h.get("values"), list) else []
        vals = [float(v) if isinstance(v, NUM) else None for v in vals_in][:n]
        if not any(v is not None for v in vals):
            fixes.append(f"hud '{kind}' has no values (one number per scene): removed")
            continue
        label, unit = HUD_KINDS[kind]
        keep.append(
            {
                "kind": kind,
                "label": _clean(str(h.get("label") or label)),
                "unit": str(h.get("unit") or unit)[:6],
                "values": vals + [None] * (n - len(vals)),
            }
        )
    if keep:
        out["hud"] = keep
    cd = p.get("countdown")
    if isinstance(cd, NUM):
        cd = {"seconds": cd}
    secs = _num(cd.get("seconds"), 0, 0, 3600) if isinstance(cd, dict) else 0  # "30" counts too
    if secs > 0:
        out["countdown"] = {
            "seconds": max(1.0, secs),
            "scene": int(_num(cd.get("scene", 1), 1, 1, max(1, n))),  # 1-based, like the script
        }
    elif cd:
        fixes.append("countdown needs seconds (a number above 0): removed")
    ch = p.get("choice")
    if isinstance(ch, dict) and all(str(ch.get(k) or "").strip() for k in ("question", "a", "b")):
        out["choice"] = {
            "question": _clean(str(ch["question"])),
            "a": _clean(str(ch["a"])),
            "b": _clean(str(ch["b"])),
        }
    elif ch:
        fixes.append("choice needs a question, a and b: removed")


FAMILY = {"orbit": "orbit", "cutaway": "orbit", "static": "still", "low_angle": "low", "push_in": "push",
          "zoom_into": "push", "close_up": "close", "hero": "close", "macro": "close", "follow": "follow",
          "fly_over": "high", "top_down": "high", "pull_out": "wide", "reveal": "wide"}  # fmt: skip
FIXED_MOVES = {"hero", "macro", "follow", "zoom_into"}  # chosen for what they show: never swapped for variety
VARY_PART = ("close_up", "push_in", "low_angle", "orbit", "top_down", "static")
VARY_WHOLE = ("orbit", "push_in", "low_angle", "fly_over", "close_up", "pull_out", "top_down", "reveal", "static")


def vary_framing(scenes: list, fixes: list) -> None:
    """Shot variety: at most 2 similar framings in a row, no framing more than 3 times in a video. A repeat gets
    the first move that breaks the run and is still under its limit (shot 1, the hook, is never changed)."""
    fam = [FAMILY.get(s["camera"]["move"], s["camera"]["move"]) for s in scenes]
    for i, s in enumerate(scenes):
        cam = s["camera"]
        run = i >= 2 and fam[i] == fam[i - 1] == fam[i - 2]
        if cam["move"] in FIXED_MOVES or not (run or fam[:i].count(fam[i]) >= 3):
            continue
        nxt = fam[i + 1] if i + 1 < len(fam) else None
        for mv in VARY_PART if cam.get("part") else VARY_WHOLE:
            f = FAMILY[mv]
            if f in (fam[i - 1], nxt) or fam.count(f) >= 3 or (mv == "static" and i == len(scenes) - 1):
                continue
            fixes.append(f"scene {i + 1}: {cam['move']} → {mv} (no framing more than twice in a row or 3 times)")
            cam["move"], fam[i] = mv, f
            break


def validate(plan: dict, scenes_text: list[str] | None = None) -> tuple[dict, list[str]]:
    """Clean and repair a plan. Returns (plan, fixes). Never raises for bad content."""
    fixes: list[str] = []
    p = copy.deepcopy(plan) if isinstance(plan, dict) else {}
    out = {
        "title": str(p.get("title") or "").strip(),
        "style": p.get("style") if isinstance(p.get("style"), dict) else {},
    }
    if isinstance(p.get("format"), str) and p["format"]:
        out["format"] = p["format"]  # how_it_works, documentary, story…: how the world moves the camera
    from . import presets  # noqa: PLC0415

    out["preset"] = presets.resolve(p.get("preset")) or presets.guess(
        [out["title"]]
        + list(scenes_text or [])
        + [str(s.get("text", "")) for s in (p.get("scenes") or []) if isinstance(s, dict)]
    )
    # areas
    areas, seen = [], set()
    for a in p.get("areas") or []:
        if not isinstance(a, dict):
            continue
        aid = slug(a.get("id") or a.get("name") or f"area{len(areas) + 1}")
        while aid in seen:
            aid += "_2"
        seen.add(aid)
        area = {"id": aid}
        if isinstance(a.get("x"), NUM) or isinstance(a.get("z"), NUM):
            area["x"], area["z"] = _num(a.get("x"), 0, -400, 400), _num(a.get("z"), 0, -400, 400)
        if a.get("micro"):
            area["micro"] = True
        st = settings_mod.resolve(a.get("setting"))
        if st:
            area["setting"] = st
        from . import presets as _pr  # noqa: PLC0415

        if _pr.look(a.get("look")):
            area["look"] = _pr.look(a.get("look"))
        if a.get("time") or p.get("time"):  # a place by day, at sunset or at night (indoors too)
            from . import city as _city  # noqa: PLC0415

            area["time"] = _city.options({"time": a.get("time") or p.get("time")}, {})["time"]
        if area.get("setting") == "city":
            if isinstance(a.get("blocks"), NUM):
                area["blocks"] = int(_num(a.get("blocks"), 7, 5, 11))
            if isinstance(a.get("seed"), NUM):
                area["seed"] = int(_num(a.get("seed"), 1, 1, 9999))
        areas.append(area)
    # objects
    objects, ids = [], set()
    for o in p.get("objects") or []:
        if not isinstance(o, dict):
            continue
        raw = o.get("asset") or o.get("type") or o.get("kind") or "crate"
        name = assets.resolve(raw)
        if (
            name != str(raw).lower().replace(" ", "_")
            and assets.ALIASES.get(str(raw).lower().replace(" ", "_")) != name
        ):
            fixes.append(f"object {o.get('id', raw)}: asset '{raw}' → '{name}'")
        oid = slug(o.get("id") or name)
        while oid in ids:
            oid += "_2"
        ids.add(oid)
        area = slug(o.get("area")) if o.get("area") else ""
        if area and area not in seen:
            areas.append({"id": area})
            seen.add(area)
            fixes.append(f"added missing area '{area}'")
        info = assets.REGISTRY[name]
        params = (
            {k: v for k, v in (o.get("params") or {}).items() if k in info.params}
            if isinstance(o.get("params"), dict)
            else {}
        )
        obj = {
            "id": oid,
            "asset": name,
            "area": area,
            "pos": _xy(o.get("pos")),
            "y": _num(o.get("y"), 0, 0, 40),
            "rot": _num(o.get("rot"), 0, -360, 360),
            "scale": _num(o.get("scale"), 1, 0.05, 25),
            "count": int(_num(o.get("count"), 1, 1, 60)),
            "spacing": _num(o.get("spacing"), 0, 0, 30),
            "layout": o.get("layout") if o.get("layout") in LAYOUTS else "row",
            "params": params,
            "color": str(o.get("color") or "").strip(),
            "hidden": bool(o.get("hidden", False)),
        }
        if obj["color"] and "color" in info.params:
            obj["params"].setdefault("color", obj["color"])
        for k in ("from", "to"):  # pipes, cables, chains: routed between two ports ("tank1.outlet")
            if o.get(k):
                obj[k] = str(o[k]).strip()
        if o.get("mount"):  # sits on / inside another object ("car1.engine_bay")
            obj["mount"] = str(o["mount"]).strip()
        obj["_raw_asset"] = str(raw)
        if o.get("about") or o.get("description"):
            obj["about"] = str(o.get("about") or o.get("description"))[:160]
        objects.append(obj)
    if not areas:
        areas.append({"id": "main"})
        seen.add("main")
    for obj in objects:
        if not obj["area"]:
            obj["area"] = areas[0]["id"]
    for a in areas:  # one thing alone on the bare comparison table read as a grey void: a wood desk top
        if a.get("setting") == "table" and sum(o["area"] == a["id"] for o in objects) == 1:
            a["setting"] = "desk"
            fixes.append(f"area {a['id']}: one thing alone sits on a desk top (the table is for comparisons)")
    micro_areas = {a["id"] for a in areas if a.get("micro")}
    tables = {a["id"] for a in areas if a.get("setting") == "table"}
    raw_scale = {slug(o.get("id") or ""): o.get("scale") for o in (p.get("objects") or []) if isinstance(o, dict)}
    for obj in objects:  # real size: a bottle is never bigger than the person holding it
        info = assets.REGISTRY[obj["asset"]]
        if (
            obj["area"] in micro_areas
            or ("symbol" in info.tags and obj["asset"] not in assets.REAL_SIZE)
            or out["preset"] in ("body", "space")
        ):
            continue  # tiny worlds, the inside of the body and space are drawn zoomed
        if obj["area"] in tables and isinstance(raw_scale.get(obj["id"]), NUM):
            continue  # a comparison: your sizes (a droplet as thin as a hair), side by side on the table
        real = assets.real_scale(obj["asset"], obj["params"])
        if real is None:  # built at its real size (world/real_sizes.json): a plan may stretch it, within reason,
            # so a bottle never towers over the truck beside it
            size = quality.real_size(obj["asset"])
            if size is not None and not 0.5 - 1e-6 <= obj["scale"] <= 2.0 + 1e-6 and "symbol" not in info.tags:
                obj["scale"] = round(min(2.0, max(0.5, obj["scale"])), 4)
                fixes.append(f"object {obj['id']}: size kept close to real ({size:g} m)")
            continue
        if abs(obj["scale"] - 1.0) < 1e-9:
            obj["scale"] = round(real, 4)
            fixes.append(f"object {obj['id']}: real size ({assets.REAL_SIZE[obj['asset']]} m)")
        elif not real * 0.6 - 1e-6 <= obj["scale"] <= real * 1.6 + 1e-6:
            obj["scale"] = round(min(real * 1.6, max(real * 0.6, obj["scale"])), 4)
            fixes.append(f"object {obj['id']}: size kept close to real ({assets.REAL_SIZE[obj['asset']]} m)")
    if not objects:
        objects.append(
            {
                "id": "crate",
                "asset": "crate",
                "area": areas[0]["id"],
                "pos": [0, 0],
                "y": 0,
                "rot": 0,
                "scale": 1,
                "count": 1,
                "spacing": 0,
                "layout": "row",
                "params": {},
                "color": "",
                "hidden": False,
            }
        )
        fixes.append("the plan had no objects: added a crate")
    out["areas"], out["objects"] = areas, objects
    all_words = " ".join(
        [out["title"]]
        + [str(t) for t in scenes_text or []]
        + [str(s.get("text", "")) for s in (p.get("scenes") or []) if isinstance(s, dict)]
    ).lower()
    for a in areas:  # the place around each area's machine (kitchen, bathroom, garage, street…), guessed if missing
        if not a.get("micro") and "setting" not in a:
            a["setting"] = guess_setting(a["id"], objects, p.get("scenes") or [], scenes_text)
            if (
                a["setting"] in ("street", "studio")
                and CITY_WORDS.search(all_words)
                and any(o["area"] == a["id"] for o in objects)
            ):
                a["setting"] = "city"  # "in a big city", "downtown": the whole district, not one street
        if not a.get("micro") and "time" not in a:  # the time of day the words name (else day)
            if NIGHT_WORDS.search(all_words):
                a["time"] = "night"
            elif SUNSET_WORDS.search(all_words):
                a["time"] = "sunset"
    ids = {o["id"] for o in objects}
    for o in objects:
        for k in ("from", "to"):
            if k in o and slug(o[k].split(".")[0]) not in ids:
                fixes.append(f"{o['id']}: '{k}' {o[k]} is not an object: the link was removed")
                o.pop("from", None)
                o.pop("to", None)
            elif k in o:
                base, dot, port = o[k].partition(".")
                o[k] = slug(base) + (dot + port if dot else "")
    built = {o["id"]: assets.build(o["asset"], **o["params"]) for o in objects}
    parts_of = {k: {pt.name for pt in m.parts} for k, m in built.items()}
    merged: dict[str, str] = {}  # an object that only stands in for a machine's own part → that part

    def o_asset(oid):
        return next((x["asset"] for x in objects if x["id"] == oid), "")

    for o in objects:  # a mount names another object and one of its anchor points or REAL parts (snapped)
        if "mount" in o:
            base, _, anchor = o["mount"].partition(".")
            base = slug(base)
            if base == o["id"] or base not in built:
                fixes.append(f"{o['id']}: mount '{o['mount']}' is not an object: it stands on the ground")
                o.pop("mount")
                continue
            if anchor and anchor not in built[base].anchors:
                snapped = assets.snap_part(built[base], PART_WORDS.get(anchor, anchor))
                fixes.append(
                    f"{o['id']}: mount '{o['mount']}' → "
                    + (f"{base}.{snapped} (the closest real part)" if snapped else f"{base} (its top)")
                )
                anchor = snapped or ""
            raw_known = (
                slug(o.get("_raw_asset", "")) in assets.REGISTRY or slug(o.get("_raw_asset", "")) in assets.ALIASES
            )
            stems = set(assets.part_list(o_asset(base))[0]) if o_asset(base) else set()
            own = [
                x
                for x in (
                    assets.snap_part(built[base], PART_WORDS.get(w, w))
                    for w in (slug(o["id"]).rstrip("0123456789_"), o.get("_raw_asset", ""))
                )
                if x in stems
            ]
            if not raw_known and (anchor in own or own):  # "doors" on "lift1.doors": the elevator HAS its doors
                part = anchor if anchor in own else own[0]
                merged[o["id"]] = f"{base}.{part}"
                fixes.append(f"{o['id']}: is {base}'s own part '{part}': uses that part")
                continue
            o["mount"] = base + ("." + anchor if anchor else "")
            o["area"] = next(x["area"] for x in objects if x["id"] == base)
    if merged:
        objects[:] = [o for o in objects if o["id"] not in merged]
        ids -= set(merged)
        for k in merged:
            built.pop(k, None)
    for o in objects:
        o.pop("_raw_asset", None)

    def focus_ok(oid: str, name: str) -> bool:
        m = built.get(oid)
        if m is None:
            return False
        from .scene import World  # noqa: PLC0415

        return bool(World.part_names(m, name)) or name in m.anchors

    def target(t, fallback):
        t = str(t or "").strip()
        base = slug(t.split(".")[0]) if t else ""
        if base in merged:
            return merged[base]
        if base in ids and "." in t:  # 'lift1.doors' → the real part 'lift1.car_door'
            part = t.split(".", 1)[1]
            m = built.get(base)
            if m is not None and not focus_ok(base, part):
                snapped = assets.snap_part(m, PART_WORDS.get(slug(part), part))
                if snapped and snapped != part:
                    fixes.append(f"'{t}' → '{base}.{snapped}' (the real part name)")
                    return base + "." + snapped
            return base + "." + part
        if base in ids:
            return base + ("." + t.split(".", 1)[1] if "." in t else "")
        if t:  # 'the cows' / 'cow' → the object made of that asset
            name = assets.resolve(t)
            for o in objects:
                if o["asset"] == name:
                    return o["id"]
        return fallback

    # scenes
    raw_scenes = [s for s in (p.get("scenes") or []) if isinstance(s, dict)]
    n = len(scenes_text) if scenes_text is not None else len(raw_scenes)
    if scenes_text is not None and len(raw_scenes) != n:
        fixes.append(f"the plan had {len(raw_scenes)} scenes, the script has {n}: adjusted")
    scenes = []
    cut_done: set = set()
    reveal_at: dict = {}  # the shot where the plan itself cuts a machine open: never opened before it (it spoils it)
    for j, rs in enumerate(raw_scenes):
        for a in rs.get("actions") if isinstance(rs.get("actions"), list) else []:
            if isinstance(a, dict) and a.get("do") in ("cutaway", "xray"):
                reveal_at.setdefault(str(a.get("target", "")).split(".")[0], j)
    last_target = objects[0]["id"]
    for i in range(max(1, n)):
        s = raw_scenes[i] if i < len(raw_scenes) else {"camera": {"move": "orbit", "target": last_target}}
        cam = s.get("camera") if isinstance(s.get("camera"), dict) else {"move": str(s.get("camera") or "orbit")}
        move = slug(cam.get("move") or "orbit")
        move = CAM_ALIASES.get(move, move)
        if move not in CAMERA_MOVES:
            fixes.append(f"scene {i + 1}: camera '{cam.get('move')}' → orbit")
            move = "orbit"
        full = target(cam.get("target"), last_target)
        tgt = full.split(".")[0]
        part = full.split(".", 1)[1] if "." in full else str(cam.get("part") or "").strip()
        last_target = tgt
        if i == 0 and move in WIDE_MOVES:  # the hook is close and direct, never a far-away wide shot
            fixes.append(f"scene 1: camera '{move}' → close_up (the first shot is the hook)")
            move = "close_up"
        camera = {"move": move, "target": tgt}
        if part:
            if focus_ok(tgt, part):
                camera["part"] = part  # aim at one part of the machine (lift1.car, eng1.piston)
                if move == "hero" and (quality.plain_part(built[tgt], part) or quality.rod_part(built[tgt], part)):
                    fixes.append(  # its cut would show one flat face: a confusing ghost, not a reveal
                        f"scene {i + 1}: hero on {tgt}.{part}: a plain shape, cut open it shows nothing → close_up"
                    )
                    camera["move"] = move = "close_up"
            else:
                fixes.append(f"scene {i + 1}: camera part '{part}' is not a part of {tgt}: the whole object")
        th = cam.get("then") if isinstance(cam.get("then"), dict) else {}
        if camera.get("part") and move not in NO_THEN and th and focus_ok(tgt, str(th.get("part") or "")):
            at = th.get("at")  # a second part of the same machine, from the word that names it
            camera["then"] = {"part": str(th["part"]), "at": at if isinstance(at, NUM) else str(at or "")}
        for k, lo, hi in (
            ("angle", -720, 720),
            ("to_angle", -720, 720),
            ("height", -5, 89),
            ("distance", 0.5, 300),
            ("zoom", 0.2, 5),
            ("fov", 15, 80),
        ):
            if isinstance(cam.get(k), NUM):
                camera[k] = _num(cam[k], 0, lo, hi)
        actions = []
        for a in s.get("actions") or []:
            if not isinstance(a, dict):
                continue
            do = slug(a.get("do") or a.get("type") or a.get("action") or "")
            do = ALIASES.get(do, do)
            if do not in ACTIONS:
                fixes.append(f"scene {i + 1}: unknown action '{a.get('do')}' removed")
                continue
            tg = target(a.get("target"), "")
            if not tg:
                fixes.append(f"scene {i + 1}: action '{do}' without a known target removed")
                continue
            act = {"do": do, "target": tg}
            if a.get("at") is not None:
                act["at"] = a["at"] if isinstance(a["at"], NUM) else str(a["at"])
            for k in ("dur", "from", "to_value", "speed", "stagger", "y"):
                if isinstance(a.get(k), NUM):
                    act[k] = float(a[k])
            if do in ("flow", "sparks", "move"):
                to = a.get("to")
                if isinstance(to, (list, tuple)):
                    act["to"] = _xy(to)
                    if do == "move" and len(to) == 3 and isinstance(to[1], NUM) and "y" not in act:
                        act["y"] = float(to[1])  # [x, y, z]: the height counts too (a sub dives, a lift rises)
                elif to is not None:
                    tt = target(to, "")
                    if tt and tt.split(".")[0] != tg.split(".")[0]:  # a flow into itself goes nowhere
                        act["to"] = tt
                if (
                    do in ("flow", "sparks")
                    and "to" not in act
                    and not (
                        isinstance(a.get("path"), str)
                        and a["path"] in _paths_of(next(o for o in objects if o["id"] == tg.split(".")[0]))
                    )
                    and not _has_path(next(o["asset"] for o in objects if o["id"] == tg.split(".")[0]))
                ):
                    to = _flow_target(tg.split(".")[0], objects, s, target)
                    if not to and do == "flow":
                        fixes.append(f"scene {i + 1}: '{do}' from {tg} has no 'to' (where does it go?): removed")
                        continue
                    if to:  # (sparks with nowhere to go: a shower flies out of the part, like lava bombs)
                        act["to"] = to
                        fixes.append(f"scene {i + 1}: '{do}' from {tg} had no 'to': it now goes to {to}")
            elif isinstance(a.get("to"), NUM):
                act["to_value"] = float(a["to"])
            if do in ("flow", "sparks"):
                own = _paths_of(next(o for o in objects if o["id"] == tg.split(".")[0]))
                if isinstance(a.get("path"), str) and a["path"] in own:
                    act["path"] = a[
                        "path"
                    ]  # along one of the machine's own paths (an engine's intake, a fridge's loop)
                for k in ("color2",):
                    if isinstance(a.get(k), str) and a[k].strip():
                        act[k] = a[k].strip()
                if a.get("style") in FLOW_STYLES:  # how it looks: waves, arc, heat, air, water, light (else from the path)
                    act["style"] = a["style"]
            if do == "lift" and "to_value" not in act and isinstance(a.get("level"), NUM):
                act["to_value"] = float(a["level"])
            if do == "lift" and "to_value" in act:
                act["to_value"] = _num(act["to_value"], 1.0, 0.0, 1.0)
            if do == "tint" and not re.fullmatch(r"#?[0-9a-fA-F]{6}", str(a.get("color") or "")):
                fixes.append(f"scene {i + 1}: 'tint' needs a 'color' like '#8a4b1f': removed")
                continue
            if do in ("fill", "drain", "open", "close", "lift", "spin", "glow", "tint") and "." in tg:
                obj_id, part = tg.split(".", 1)
                if not focus_ok(obj_id, part):  # 'spark' = spark1..spark4 (the same names the camera uses)
                    fixes.append(f"scene {i + 1}: '{do}' on part '{part}' of {obj_id}: no such part, the whole object")
                    act["target"] = obj_id
            if do in ("appear", "disappear") and "." in tg and focus_ok(*tg.split(".", 1)):
                do = act["do"] = "show_part" if do == "appear" else "hide_part"  # one part pops in or out, never the
                fixes.append(f"scene {i + 1}: '{a['do']}' on one part ({tg}): {do}")  # whole object (it was gone till then)
            if do in ("show_part", "hide_part") and "." not in tg:
                part = str(a.get("part") or "")
                if part in parts_of.get(tg, set()):
                    act["target"] = f"{tg}.{part}"
                else:
                    fixes.append(f"scene {i + 1}: {do} needs a part like 'tank1.crust': removed")
                    continue
            for k in ("color", "keep", "count"):
                if a.get(k) is not None:
                    act[k] = a[k]
            actions.append(act)
        labels = []
        for lb in (s.get("labels") or [])[:4]:
            if not isinstance(lb, dict) or not str(lb.get("text", "")).strip():
                continue
            tg = target(lb.get("target"), tgt)
            kind = lb.get("kind") if lb.get("kind") in KINDS else "part"
            item = {"target": tg.split(".")[0], "text": _clean(lb["text"]), "kind": kind}
            lpart = tg.split(".", 1)[1] if "." in tg else str(lb.get("part") or "")
            if lpart and focus_ok(item["target"], lpart):
                item["part"] = lpart  # points at that part of the machine
            if lb.get("at") is not None:
                item["at"] = lb["at"] if isinstance(lb["at"], NUM) else str(lb["at"])
            if isinstance(lb.get("from"), NUM) and isinstance(lb.get("to"), NUM):
                item["count"] = [float(lb["from"]), float(lb["to"])]  # "{n} homes" counts up
            elif (
                isinstance(lb.get("count"), (list, tuple))
                and len(lb["count"]) == 2
                and all(isinstance(v, NUM) for v in lb["count"])
            ):  # a plan that was checked before
                item["count"] = [float(lb["count"][0]), float(lb["count"][1])]
            labels.append(item)
        keywords = []
        for kw in (s.get("keywords") or [])[:3]:
            if isinstance(kw, str):
                kw = {"text": kw}
            if not isinstance(kw, dict) or not str(kw.get("text", "")).strip():
                continue
            item = {
                "text": _clean(kw["text"]),
                "kind": kw.get("kind") if kw.get("kind") in KINDS else "info",
            }
            if kw.get("at") is not None:
                item["at"] = kw["at"] if isinstance(kw["at"], NUM) else str(kw["at"])
            keywords.append(item)
        said = (scenes_text[i] if scenes_text is not None and i < len(scenes_text) else "").lower()
        word = re.search(r"\b(opens?|opened)\b", said)
        m = built.get(camera["target"])
        if word and camera.get("part") and m and not re.search(r"\bcuts?\b[^.]{0,30}\bopen", said):
            from .scene import World, _opens  # noqa: PLC0415

            if any(_opens(m.parts[k]) for k in World.part_names(m, camera["part"])) and not any(
                a["do"] == "open" for a in actions
            ):  # "the dispenser pops open" and it stayed shut
                actions.append({"do": "open", "target": f"{camera['target']}.{camera['part']}", "at": word.group(1)})
                fixes.append(f"scene {i + 1}: {camera['target']}.{camera['part']} opens on '{word.group(1)}'")
        if i == n - 1:  # the ending is a moving payoff: the last shot never stands still, and its machine works
            if camera["move"] == "static":
                camera["move"] = "orbit"
                fixes.append(f"scene {n}: the last shot moves (orbit), the video ends on a moving payoff")
            m = built.get(camera["target"])
            works = m is not None and any(q.motion or q.kind in ("blade", "wheel") for q in m.parts)
            if works and not any(a["target"].split(".")[0] == camera["target"] for a in actions):
                actions.append({"do": "spin", "target": camera["target"], "at": 0.0})
                fixes.append(f"scene {n}: {camera['target']} runs in the last shot (the payoff)")
        cut = None if i < reveal_at.get(camera["target"], -1) else auto_cutaway(i, camera, actions, objects, cut_done)
        if cut:
            actions.insert(0, cut)
            fixes.append(f"scene {i + 1}: {camera['target']} is cut open to show its working parts")
        for a in actions:
            if a["do"] in ("cutaway", "xray"):
                cut_done.add(a["target"].split(".")[0])
        if len(keywords) > 1:  # one big keyword at a time, for the wow fact (numbers and myth busters first)
            order = {"wow": 0, "number": 1, "problem": 2, "info": 3, "part": 4}
            keywords = sorted(keywords, key=lambda k: order.get(k["kind"], 5))[:1]
        scene = {"id": f"s{i + 1:02d}", "camera": camera, "actions": actions, "labels": labels, "keywords": keywords}
        from . import presets as _pr  # noqa: PLC0415

        if _pr.look(s.get("look")):
            scene["look"] = _pr.look(s.get("look"))
        if s.get("cut") is True:
            scene["cut"] = True  # a hard cut (big change of place or time), no camera flight
        st = s.get("stat")
        if isinstance(st, str) and st.strip():
            st = {"big": st}
        if isinstance(st, dict) and str(st.get("big") or "").strip():  # documentary stat card: "700 M" / "UNDERGROUND"
            scene["stat"] = {"big": _clean(str(st["big"])), "small": _clean(str(st.get("small") or ""))}
        mp = s.get("map")
        if isinstance(mp, dict) and isinstance(mp.get("lat"), NUM) and isinstance(mp.get("lon"), NUM):
            scene["map"] = {
                "lat": _num(mp["lat"], 0, -90, 90),
                "lon": _num(mp["lon"], 0, -180, 180),
                "place": _clean(str(mp.get("place") or "")),
                "region": str(mp.get("region") or "")[:20],
            }
        if scenes_text is not None and i < len(scenes_text):
            scene["text"] = scenes_text[i]
        elif s.get("text"):
            scene["text"] = str(s["text"])
        if scene.get("text") and built.get(tgt) is not None:
            fixes += sync_words(scene, built[tgt], i)
        year = beats.history_year(scene.get("text"))
        if year:  # a history beat: a short illustrated scene in the past (archive look = a hard cut) + a date card
            if not scene.get("stat"):
                scene["stat"] = {"big": year, "small": ""}
                fixes.append(f"scene {i + 1}: a history beat ({year}) gets a date card")
            if scene.pop("map", None):
                fixes.append(f"scene {i + 1}: a history beat shows a date card, not a map")
            scene.setdefault("look", "archive")
        scenes.append(scene)
    vary_framing(scenes, fixes)
    by_id = {o["id"]: o for o in out["objects"]}
    for i, sc in enumerate(scenes):  # "let's cut it open", then shots of its insides: it stays open for them
        for a in sc["actions"]:
            tg = a["target"].split(".")[0]
            if a["do"] == "cutaway" and not a.get("keep") and tg in by_id and any(
                s2["camera"]["target"] == tg and s2["camera"].get("part") and _inner_part(by_id[tg], s2["camera"]["part"])
                for s2 in scenes[i + 1 :]
            ):
                a["keep"] = True
                fixes.append(f"scene {i + 1}: {tg} stays cut open (later shots film its insides)")
    for o in out["objects"]:  # filmed before it 'appears': it is there from the start (never an empty shot)
        first = next((k for k, sc in enumerate(scenes) if any(a["do"] == "appear" and a["target"] == o["id"]
                                                               for a in sc["actions"])), None)  # fmt: skip
        if first and any(sc["camera"]["target"].split(".")[0] == o["id"] for sc in scenes[:first]):
            for sc in scenes:
                sc["actions"] = [a for a in sc["actions"] if not (a["do"] == "appear" and a["target"] == o["id"])]
            fixes.append(f"{o['id']} is filmed before it appears (scene {first + 1}): it is there from the start")
    for o in out["objects"]:  # moves down from where it starts (-3 = 3 m deeper): it starts that much higher
        ys = [
            a["y"] for sc in scenes for a in sc["actions"] if a["do"] == "move" and a["target"] == o["id"] and "y" in a
        ]
        if ys and min(ys) < 0:
            lift = -min(ys)
            o["y"] = round(float(o.get("y") or 0.0) + lift, 3)
            for sc in scenes:
                for a in sc["actions"]:
                    if a["do"] == "move" and a["target"] == o["id"] and "y" in a:
                        a["y"] = round(a["y"] + lift, 3)
            fixes.append(f"{o['id']} moves {lift:g} m down: it starts {lift:g} m higher (never into the ground)")
    out["scenes"] = scenes
    _viral(p, out, len(scenes), fixes)
    if isinstance(p.get("ideas"), list):  # step 1 of the AI planner: what every shot must show (kept for the checks)
        out["ideas"] = [
            {
                k: (
                    str(d.get(k) or "")[:200]
                    if k != "objects"
                    else [str(x)[:40] for x in (d.get(k) or [])][:6]
                    if isinstance(d.get(k), list)
                    else []
                )
                for k in ("see", "subject", "part", "number_visual", "setting", "objects")
            }
            for d in p["ideas"]
            if isinstance(d, dict)
        ]
    return out, fixes


# ---------------------------------------------------------------------------------------------------------------
# Does every shot literally show its line?
# ---------------------------------------------------------------------------------------------------------------

STOP = {
    "the",
    "and",
    "its",
    "his",
    "her",
    "this",
    "that",
    "with",
    "into",
    "from",
    "for",
    "are",
    "was",
    "has",
    "have",
    "inside",
    "close",
    "view",
    "shot",
    "big",
    "small",
    "huge",
    "giant",
    "tiny",
    "part",
    "parts",
    "one",
    "two",
    "real",
    "whole",
    "every",
    "all",
    "our",
    "your",
    "their",
    "out",
    "off",
    "over",
    "under",
    "then",
    "when",
    "how",
    "what",
    "why",
    "who",
    "which",
    "very",
    "more",
    "most",
    "it's",
    "thing",
    "things",
    "way",
    "like",
    "just",
}
SYNONYMS = {
    "human": "person",
    "people": "person",
    "man": "person",
    "woman": "person",
    "worker": "person",
    "passenger": "person",
    "driver": "person",
    "kid": "child",
    "children": "child",
    "cabin": "car",
    "cable": "rope",
    "cables": "rope",
    "refrigerator": "fridge",
    "lavatory": "toilet",
    "wc": "toilet",
    "automobile": "car",
    "motor": "motor",
    "germ": "bacteria",
    "microbe": "bacteria",
    "lift": "elevator",
}


def _stem(w: str) -> str:
    w = re.sub(r"[^a-z0-9]", "", w.lower())
    w = SYNONYMS.get(w, w)
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith(("ches", "shes", "sses", "xes", "zes")):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return SYNONYMS.get(w[:-1], w[:-1])
    return w


def words_of(text: str) -> set:
    return {_stem(w) for w in re.split(r"[^A-Za-z0-9']+", str(text or "")) if len(w) > 2 and w.lower() not in STOP} - {
        ""
    }


@functools.lru_cache(maxsize=512)
def _asset_words(name: str) -> frozenset:
    info = assets.REGISTRY.get(name)
    ws = words_of(name.replace("_", " "))
    ws |= words_of(" ".join(a.replace("_", " ") for a, n in assets.ALIASES.items() if n == name))
    if info is not None:
        ws |= words_of(re.split(r"[(:;.]", info.about)[0])  # the first clause: what it IS (not every detail)
    return frozenset(ws)


def object_words(o: dict) -> set:
    return set(_asset_words(o["asset"])) | words_of(o["id"].replace("_", " ")) | words_of(o.get("about", ""))


def part_words(o: dict, part: str) -> set:
    return words_of(part.replace("_", " ")) if part else set()


def subject_of(plan: dict, i: int, texts: list | None = None) -> set:
    """The words that name what shot i is about: the visual idea's subject/part (or, without ideas, nothing)."""
    ideas = plan.get("ideas") or []
    if i < len(ideas):
        return words_of(ideas[i].get("subject", "")) | words_of(ideas[i].get("part", ""))
    return set()


def literal_problems(plan: dict, texts: list | None = None) -> dict:
    """{shot index: why} for shots whose camera subject is not the thing the visual idea (or the line) names."""
    objs = {o["id"]: o for o in plan["objects"]}
    out = {}
    for i, sc in enumerate(plan["scenes"]):
        want = subject_of(plan, i, texts)
        if not want:
            continue
        cam = sc["camera"]
        o = objs.get(cam["target"])
        if o is None:
            continue
        have = object_words(o) | part_words(o, cam.get("part", ""))
        if want & have:
            continue
        idea = (plan.get("ideas") or [{}] * (i + 1))[i]
        match = best_match(plan, want)
        if match:
            out[i] = (
                f"the camera looks at {o['id']} ({o['asset']}), but the shot is about "
                f"'{idea.get('subject', '')}': aim at {match[0]}" + (f".{match[1]}" if match[1] else "")
            )
        else:
            out[i] = (
                f"the shot is about '{idea.get('subject', '')}' ({idea.get('see', '')[:80]}) but no object shows "
                f"it: add one (a catalog asset, or a new asset with 'about' and its working parts)"
            )
    return out


def best_match(plan: dict, want: set) -> tuple[str, str] | None:
    """(object id, part or '') that shows these words best: a part of a machine first, then an object."""
    from .scene import World  # noqa: PLC0415

    best, score = None, 0
    for o in plan["objects"]:
        ow = object_words(o)
        try:
            model = assets.build(o["asset"], **o["params"])
        except Exception:  # noqa: BLE001
            continue
        stems = {re.sub(r"\d+$", "", p.name) for p in model.parts} | set(model.anchors)
        for stem in stems:
            pw = words_of(stem.replace("_", " "))
            n = len(want & pw)
            if (
                n
                and n * 2 + (1 if want & ow else 0) > score
                and World.part_names(model, stem)
                or (n and stem in model.anchors and n * 2 > score)
            ):
                best, score = (o["id"], stem), n * 2 + (1 if want & ow else 0)
        n = len(want & ow)
        if n and n * 2 + 1 > score:  # a thing that IS what the line names beats a machine part with that name
            best, score = (o["id"], ""), n * 2 + 1
    return best


def fix_literal(plan: dict, texts: list | None = None) -> tuple[dict, list[str]]:
    """Aim every shot that doesn't show its line at the object (or machine part) that does."""
    fixes = []
    for i, why in literal_problems(plan, texts).items():
        m = best_match(plan, subject_of(plan, i, texts))
        if not m:
            fixes.append(f"scene {i + 1}: {why} (could not fix it automatically)")
            continue
        cam = plan["scenes"][i]["camera"]
        cam["target"] = m[0]
        if m[1]:
            cam["part"] = m[1]
        else:
            cam.pop("part", None)
        fixes.append(
            f"scene {i + 1}: the camera now shows {m[0]}" + (f".{m[1]}" if m[1] else "") + " (what the line is about)"
        )
    ideas = plan.get("ideas") or []
    for i, sc in enumerate(plan["scenes"]):  # the idea names a part of the machine the camera looks at: aim at it
        cam = sc["camera"]
        if cam.get("part") or i >= len(ideas) or not (ideas[i].get("part") or ideas[i].get("subject")):
            continue
        o = next((x for x in plan["objects"] if x["id"] == cam["target"]), None)
        if o is None:
            continue
        model = assets.build(o["asset"], **o["params"])
        from .scene import World  # noqa: PLC0415

        for want in (ideas[i].get("part", ""), ideas[i].get("subject", "")):
            ws = words_of(want)
            hit = next(
                (
                    n
                    for n in sorted({re.sub(r"\d+$", "", p.name) for p in model.parts} | set(model.anchors))
                    if ws & words_of(n.replace("_", " "))
                    and (World.part_names(model, n) or n in model.anchors)
                    and n not in ("label", "top", "center")
                ),
                None,
            )
            if hit:
                cam["part"] = hit
                fixes.append(f"scene {i + 1}: the camera aims at {o['id']}.{hit} (the part the shot is about)")
                break
    return plan, fixes


def summary(plan: dict, timeline: dict | None = None) -> str:
    """The plan in plain words (plan.md in the episode folder)."""
    objs = {o["id"]: o for o in plan.get("objects", [])}
    lines = [
        f"### {plan.get('title') or 'Scene plan'}",
        f"**World:** {len(plan.get('areas', []))} areas ({', '.join(a['id'] for a in plan.get('areas', []))}), "
        f"{sum(o['count'] for o in plan.get('objects', []))} objects.",
    ]
    for i, s in enumerate(plan.get("scenes", [])):
        dur = ""
        if timeline and i < len(timeline.get("scenes", [])):
            dur = f" · {timeline['scenes'][i]['dur']:.1f} s"
        cam = s["camera"]
        tgt = objs.get(cam["target"], {})
        acts = (
            ", ".join(
                f"{a['do'].replace('_', ' ')} {a['target']}"
                + (f" (on “{a['at']}”)" if isinstance(a.get("at"), str) else "")
                for a in s["actions"]
            )
            or "—"
        )
        labels = ", ".join(f"“{lb['text']}”" for lb in s["labels"]) or "—"
        keys = ", ".join(f"{k['text']} ({k['kind']})" for k in s["keywords"]) or "—"
        lines.append(
            f"\n**Scene {i + 1}**{dur} — *{s.get('text', '')}*\n"
            f"- 🎥 {cam['move'].replace('_', ' ')} → {cam['target']} ({tgt.get('asset', '?')})\n"
            f"- ⚙️ {acts}\n- 🏷️ {labels}\n- 🔑 {keys}"
        )
    return "\n".join(lines)


def schema_text() -> str:
    """What the AI must follow (shown in the prompt)."""
    return (
        "Areas: {id, setting, micro?}. Objects: {id, asset, area, pos [x, z], y?, rot?, count?, layout?, spacing?, "
        "params?, color?, hidden?, from?/to? (pipes: 'tank1.outlet'), mount? ('car1.engine_bay'), about? (new assets: "
        "what it is + its working parts)}. Scenes: {camera {move, target ('obj' or 'obj.part'), angle?, height?, then? {part, at}}, "
        "actions [{do, target ('obj' or 'obj.part'), at, to?, path?, color?, color2?, keep?, speed?}], labels "
        "[{target, text, kind, at, from?, to?}], keywords [{text, kind, at}], look?, cut?, stat? {big, small} "
        "(documentary card: '700 M' / 'UNDERGROUND'), map? {lat, lon, place} (a small map with a marker)}.\n"
        "Overlays (top level, optional): hud [{kind: speed|pressure|temperature|volts|money|time, values: one number "
        "per scene or null, unit?, label?}] (≤ 2 live counters, count smoothly shot to shot); countdown {seconds, "
        "scene} (a TIME LEFT timer from that scene); choice {question, a, b} (an A or B question on the last shot: "
        "'comment A or B').\n"
        "Looks (per area or shot): studio_light (clean light studio), outdoor_day (sunny sky, grass), macro_dark "
        "(dark, glowing), documentary (dark cinematic). cut: true = hard cut (big change of place or time).\n"
        "Camera moves: " + "; ".join(f"{k} = {v}" for k, v in CAMERA_MOVES.items()) + ".\n"
        "Actions: " + "; ".join(f"{k} = {v}" for k, v in ACTIONS.items()) + ".\n"
        "Label/keyword kinds: problem (red), part (names of parts: small white labels), number (white), info (teal), "
        "wow (yellow: the big wow fact).\n"
        "Layouts for count > 1: row, column, grid, circle, scatter."
    )


def relevant_objects(plan: dict, i: int) -> set:
    """The objects shot i can show: everything in the areas its camera (and the camera it flies in from) looks at,
    plus everything its actions and labels name. A change elsewhere doesn't re-render this shot."""
    obj = {o["id"]: o for o in plan["objects"]}
    sc = plan["scenes"]
    areas = set()
    for k in (i - 1, i):
        if 0 <= k < len(sc):
            t = sc[k]["camera"].get("target")
            if t in obj:
                areas.add(obj[t]["area"])
    ids = {o["id"] for o in plan["objects"] if o["area"] in areas}
    for a in sc[i]["actions"]:
        ids.add(a["target"].split(".")[0])
        if isinstance(a.get("to"), str):
            ids.add(a["to"].split(".")[0])
    ids |= {lb["target"] for lb in sc[i]["labels"]}
    return {x for x in ids if x in obj}
