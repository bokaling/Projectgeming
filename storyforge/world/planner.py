"""Script → scene plan (JSON) without any AI service.

Claude writes the real plans in the session (plans/<slug>/plan.json, rendered with `--plan`). Without a plan file
this built-in planner still makes a working one: it finds known objects in each scene's words (cows, tank, pipe,
house…), lays them out in areas, picks varied camera moves, and adds actions, labels and keywords from the text.
"""

from __future__ import annotations

import re

from .. import beats
from . import assets, examples
from . import plan as P


def _scene_texts(script: dict) -> list[str]:
    from .. import paste  # noqa: PLC0415

    return [
        " ".join(
            paste.PAUSE.sub(" ", " ".join(ln["text"] for ln in sc.get("lines", [])) or sc.get("narration", "")).split()
        )
        for sc in script["scenes"]
    ]


def _fingerprint(texts: list[str]) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t.lower()).strip() for t in texts)


def example_for(script: dict) -> dict | None:
    """A built-in demo plan when the script is one of the built-in demo scripts (or its first scenes)."""
    from .. import paste  # noqa: PLC0415

    mine = _scene_texts(script)
    if not mine:
        return None
    for demo_script, demo_plan in examples.EXAMPLES:
        parsed = paste.parse_lines(demo_script)
        demo = [" ".join(ln["text"] for ln in s["lines"]) for s in paste.to_scenes(parsed, "short")]
        if [_fingerprint([t]) for t in demo[: len(mine)]] == [_fingerprint([t]) for t in mine]:
            return demo_plan
    return None


def make_plan(script: dict, length: str = "short", rep=None) -> tuple[dict, str, list[str]]:
    """→ (validated plan, who made it, fixes): a built-in example plan, else the built-in planner."""
    from . import builder  # noqa: PLC0415

    builder.load_all()  # objects designed before (recipes)
    texts = _scene_texts(script)
    raw, provider = example_for(script), "Built-in example plan"
    if raw is None:
        made = builder.compose(str(script.get("title") or ""), " ".join(texts[:3]), rep)  # a new machine: kit
        raw, provider = offline_plan(script), "Built-in planner" + (f" + kit {made}" if made else "")
    plan, fixes = P.validate(raw, texts)
    plan, more = P.fix_literal(plan, texts)  # a shot that still doesn't show its line: aim at the thing it names
    fixes += more
    plan["title"] = plan.get("title") or script.get("title", "")
    return plan, provider, fixes


# ---------------------------------------------------------------------------
# The built-in planner: from the words
# ---------------------------------------------------------------------------

MOVES = ["orbit", "push_in", "close_up", "orbit", "pull_out", "low_angle", "static", "push_in"]  # calm, eased moves
PART_MOVES = ["close_up", "orbit", "push_in", "orbit", "low_angle", "push_in"]
DRAMA = ("spark", "flame", "fire", "explod", "burn", "snap", "break", "bang", "boom", "lightning", "volts")
GROUPS = {
    "house",
    "tree",
    "person",
    "bacteria",
    "methane",
    "manure",
    "car",
    "coin",
    "molecule",
    "blood_cell",
    "virus",
    "cell",
    "solar_panel",
    "wind_turbine",
    "barrel",
    "rock",
    "cloud",
    "skyscraper",
    "atom",
}


VERBISH = {"lift", "scale", "display", "float", "sink", "drill", "tap", "run", "drive", "fan", "light"}  # usually
# verbs in a sentence ("the handle lifts a chain"): never turned into objects by the built-in planner


def find_assets(text: str) -> list[str]:
    """Known objects named in a text, in order ('the tank fills' → ['tank'])."""
    found = []
    low = re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())
    words = low.split()
    names = (set(assets.REGISTRY) | set(assets.ALIASES)) - VERBISH
    k = 0
    while k < len(words):
        step = 1
        for n in (3, 2, 1):  # the longest name wins: "car engine" is the engine, not also a car
            phrase = "_".join(words[k : k + n])
            hit = next(
                (
                    c
                    for c in (phrase, phrase.rstrip("s"), phrase[:-2] if phrase.endswith("es") else "")
                    if c and c in names
                ),
                None,
            )
            if hit:
                name = assets.ALIASES.get(hit, hit)
                tags = set(assets.REGISTRY[name].tags) if name in assets.REGISTRY else set()
                if (
                    name not in found
                    and name not in ("ground", "platform", "crate")
                    and not tags & {"helper", "terrain", "set"}
                ):
                    found.append(name)
                step = n
                break
        k += step
    return found


def _strip_part_words(text: str, machines: list) -> str:
    """Remove the words that name parts of these machines ("the elevator's motor" is not a separate motor)."""
    words = set()
    for m in machines:  # every part of the machine (its pipes, coils, tubes too), not only the moving ones
        model = assets.build(m)
        names = list(assets.focus_points(m)) + [re.sub(r"\d+$", "", p.name) for p in model.parts]
        for f in names:
            words |= {w for w in f.split("_") if len(w) > 2}
        words |= (
            {"tube", "pipe", "coil", "wire", "cable"}
            if any("pipe" in n or "capillary" in n or "coil" in n for n in names)
            else set()
        )
    words -= {"power", "light", "oil", "wall", "side", "top", "base", "floor"}
    return " ".join(
        w for w in re.split(r"(\W+)", text or "") if w.lower().rstrip("s") not in words and w.lower() not in words
    )


def offline_plan(script: dict) -> dict:
    texts = _scene_texts(script)
    areas, objects, scenes = [], [], []
    by_asset: dict[str, str] = {}
    shot_kinds: dict = {}  # how many hero / macro shots so far
    last = None
    title_m = [
        a
        for a in find_assets(str(script.get("title") or ""))
        if {"machine", "cutaway"} & set(assets.REGISTRY[a].tags) and not a.startswith("kit_")
    ][:1]
    if title_m:  # "How a washing machine works": the machine is there from the start ("the drum" = its drum)
        areas.append({"id": "area1"})
        objects.append(
            {
                "id": f"{title_m[0]}1",
                "asset": title_m[0],
                "area": "area1",
                "pos": [0.0, 0],
                "count": 1,
                "layout": "row",
                "y": 0,
                "params": {},
            }
        )
        by_asset[title_m[0]] = f"{title_m[0]}1"
        last = f"{title_m[0]}1"
    for i, (sc, text) in enumerate(zip(script["scenes"], texts)):
        line = sc.get("visual", "") + " " + text
        present = [a for a in by_asset if {"machine", "cutaway"} & set(assets.REGISTRY[a].tags)]
        first = find_assets(_strip_part_words(line, present))  # "the motor" of the elevator is not a new motor
        new_m = [a for a in first if {"machine", "cutaway"} & set(assets.REGISTRY[a].tags)]
        about = [m for m in present if _named_part(m, line)]  # a part of a machine we already have
        rest = [] if about else [a for a in find_assets(_strip_part_words(line, present + new_m)) if a not in new_m]
        found = list(dict.fromkeys(about + new_m + rest))[:3]  # "the elevator car" is the elevator's car
        if not found and last is None:
            found = ["sign_number"]
        new = [a for a in found if a not in by_asset]
        if new:
            area = f"area{len(areas) + 1}"
            micro = any("micro" in assets.REGISTRY[a].tags for a in new)
            areas.append({"id": area, **({"micro": True} if micro else {})})
            for k, a in enumerate(new):
                oid = f"{a}{len(objects) + 1}"
                info = assets.REGISTRY[a]
                group = a in GROUPS or "animal" in info.tags
                objects.append(
                    {
                        "id": oid,
                        "asset": a,
                        "area": area,
                        "pos": [(k - (len(new) - 1) / 2) * 7.0, 0],
                        "count": 4 if group else 1,
                        "layout": "scatter" if micro else "row",
                        "y": 1.0 if micro else 0,
                        "params": {},
                    }
                )
                by_asset[a] = oid
        ids = [by_asset[a] for a in found] or ([last] if last else [objects[0]["id"]])
        target = ids[0]
        last = target
        actions = []
        for oid in ids:
            obj = next(o for o in objects if o["id"] == oid)
            model = assets.build(obj["asset"])
            kinds = {p.kind for p in model.parts}
            drives = _drives(model)
            word = _first_word(text)
            if oid in [by_asset.get(a) for a in new]:
                actions.append({"do": "appear", "target": oid, "at": 0.08})
            if "lift" in drives and re.search(r"\b(up|rise|rises|lift|top|climb|down|floor)", text.lower()):
                actions.append({"do": "lift", "target": oid, "at": word})
            elif "open" in drives and re.search(r"\b(open|opens|door|lid|flush|pull)", text.lower()):
                actions.append({"do": "open", "target": oid, "at": word})
            elif "run" in drives:
                actions.append({"do": "spin", "target": oid, "at": 0.0, "speed": 0.6})
            elif kinds & {"blade", "piston", "rocker"}:
                actions.append({"do": "spin", "target": oid, "at": word})
            elif "light" in kinds:
                actions.append({"do": "light_on", "target": oid, "at": word})
            elif "liquid" in kinds:
                actions.append({"do": "fill", "target": oid, "at": word})
            elif "wheel" in kinds:
                actions.append({"do": "move", "target": oid, "to": [obj["pos"][0] + 6, obj["pos"][1] + 2]})
            elif "flow" in model.paths:
                electric = obj["asset"] in ("wire", "power_line", "neuron")
                actions.append({"do": "sparks" if electric else "flow", "target": oid, "at": 0.1})
            elif "micro" in assets.REGISTRY[obj["asset"]].tags or obj["asset"] in ("cloud", "fish", "bird"):
                actions.append({"do": "float", "target": oid})
            elif "exhaust" in model.anchors:
                actions.append({"do": "smoke", "target": oid, "at": word})
            elif obj["asset"] == "manure":
                actions.append({"do": "grow", "target": oid, "at": word})
        cam = {"move": MOVES[i % len(MOVES)], "target": target}
        part = _named_part(next(o for o in objects if o["id"] == target)["asset"], sc.get("visual", "") + ". " + text)
        label = next(o for o in objects if o["id"] == target)["asset"].replace("_", " ")
        if part:  # the line names a part of the machine ("the sheave", "the pistons"): look at it
            cam["target"] = f"{target}.{part}"
            cam["move"] = PART_MOVES[i % len(PART_MOVES)]  # close moves on a part (no top-down on a piston)
            label = part.replace("_", " ")
            drama = any(w in (text or "").lower() for w in DRAMA)
            if drama and not shot_kinds.get("macro") and i > 0:  # the most dramatic moment: a dark macro shot
                cam["move"] = "macro"
                shot_kinds["macro"] = 1
                actions.append({"do": "glow", "target": cam["target"], "at": _first_word(text)})
            elif (
                i > 0
                and shot_kinds.get("hero", 0) < 3
                and part not in shot_kinds.get("hero_parts", [])
                and shot_kinds.get("since", 9) >= 2
            ):  # a key part alone, big, cut in half
                cam["move"] = "hero"
                shot_kinds["hero"] = shot_kinds.get("hero", 0) + 1
                shot_kinds.setdefault("hero_parts", []).append(part)
                shot_kinds["since"] = 0
            shot_kinds["since"] = shot_kinds.get("since", 9) + 1
        labels = [{"target": target, "text": label, "kind": "part", "at": 0.2}]
        scenes.append({"camera": cam, "actions": actions[:3], "labels": labels, "keywords": _keywords(text)})
    return {"title": script.get("title", ""), "areas": areas, "objects": objects, "scenes": scenes}


def _drives(model) -> set:
    """How a machine is worked: run (spin), lift (elevator) or open (doors, flappers)."""
    out = set()
    for p in model.parts:
        for m in p.motion if isinstance(p.motion, list) else [p.motion] if p.motion else []:
            t = m.get("type")
            if t in ("lift", "stretch") or m.get("drive") == "lift":
                out.add("lift")
            elif t == "open" or m.get("drive") == "open":
                out.add("open")
            elif t in ("spin", "slide", "rod", "valve", "pulse", "chamber", "swing"):
                out.add("run")
    return out


def _named_part(asset: str, text: str) -> str:
    """A focus part of this machine that the line names (plural or not)."""
    seq = [P._stem(w) for w in re.split(r"[^A-Za-z0-9']+", text or "") if w]
    best, at = "", len(seq) + 1
    for name in assets.focus_points(asset):  # the part named FIRST in the line is what it's about
        if name in ("power", "inlet", "outlet"):
            continue
        ws = P.words_of(name.replace("_", " "))
        pos = next((k for k, w in enumerate(seq) if w in ws), None)
        if pos is not None and pos < at:
            best, at = name, pos
    return best


def _first_word(text: str) -> float | str:
    words = [w for w in re.findall(r"[A-Za-z']+", text or "") if len(w) > 4]
    return words[0] if words else 0.2


def _keywords(text: str) -> list[dict]:
    out = []
    m = re.search(r"(\d[\d,.]*\s*(?:%|[A-Za-z]+)?)", text or "")
    if m:
        out.append({"text": m.group(1).strip(), "kind": "number", "at": m.group(1).split()[0]})
    bad = beats.has_any(text, beats.SHOCK)
    if bad and len(out) < 2:
        out.append({"text": bad[0], "kind": "problem", "at": bad[0]})
    return out
