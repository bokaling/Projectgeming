"""Check a plan.json against the real library names and the script's spoken words, before any rendering.

    python -m storyforge.validate_plan plans/<slug>/plan.json [--script plans/<slug>/script.txt] [--length long]
    python -m storyforge.validate_plan plans/<slug>/plan.json --fix   # also writes the repaired plan back

Problems (wrong names, a word that is never said, the wrong number of scenes) fail with exit code 1.
Notes (the camera was improved, a part was cut open) only inform: `plan.validate` makes those itself.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import beats, paste
from .world.scene import word_norm

# a repair that means the plan named something that does not exist (or broke a rule): the writer must fix it
PROBLEM_WORDS = (
    "→ '",
    "not a part",
    "unknown",
    "is not an object",
    "scenes, the script has",
    "removed",
    "could not fix",
    "no such part",
    "added missing area",
    "without a known target",
    "no 'to'",
)


def scene_texts(script_text: str, length: str = "short") -> list[str]:
    """The narration of every scene, split exactly as the pipeline splits it."""
    scenes = paste.to_scenes(paste.parse_lines(script_text), length)
    return [" ".join(ln["text"] for ln in sc["lines"]) for sc in scenes]


def said(word: str, text: str) -> bool:
    """Is `word` (one or more words) spoken in `text`? Same matching as `World.at_time`."""
    target = [word_norm(w) for w in word.split() if word_norm(w)]
    norm = [word_norm(w) for w in text.split()]
    if not target:
        return False
    if any(norm[k : k + len(target)] == target for k in range(len(norm))):
        return True
    return any(n and len(n) > 2 and (n.startswith(target[0]) or target[0].startswith(n)) for n in norm)


def check(plan: dict, texts: list[str]) -> tuple[dict, list[str], list[str]]:
    """(repaired plan, problems, notes). Every message names its scene when it belongs to one."""
    from .world import plan as P  # noqa: PLC0415

    problems = []
    if len(plan.get("scenes") or []) != len(texts):
        problems.append(f"the plan has {len(plan.get('scenes') or [])} scenes, the script has {len(texts)}")
    for i, (sc, text) in enumerate(zip(plan.get("scenes") or [], texts, strict=False)):
        for kind in ("actions", "labels", "keywords"):
            for item in sc.get(kind) or []:
                at = item.get("at") if isinstance(item, dict) else None
                if isinstance(at, str) and at.strip() and not said(at, text):
                    problems.append(f"scene {i + 1}: {kind[:-1]} 'at': “{at}” is never said in “{text[:60]}”")
        for kind, most in (("labels", 4), ("keywords", 4)):
            for item in sc.get(kind) or []:
                n = len(str(item.get("text", "") if isinstance(item, dict) else item).split())
                if n > most:  # drawn smaller to fit, never cut: shorter reads better on a phone
                    problems.append(f"scene {i + 1}: {kind[:-1]} “{item['text']}” has {n} words: use 2-{most}")
    fixed, fixes = P.validate(plan, texts)
    problems += [f for f in fixes if any(w in f for w in PROBLEM_WORDS) and f not in problems]
    problems += world_problems(fixed, texts)
    notes = [f for f in fixes if f not in problems]
    return fixed, problems, notes


# ---------------------------------------------------------------------------------------------------------------
# The words and the world must agree (director pass): what the narration describes is what the shot shows
# ---------------------------------------------------------------------------------------------------------------

NUMBER_WORDS = {w: k for k, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}  # fmt: skip
NUMBER_WORDS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
                     "hundred": 100, "single": 1, "a": 1, "an": 1})  # fmt: skip
SCALES = {"hundred": 100, "thousand": 1000, "million": 10**6, "billion": 10**9}
FRACTIONS = {"half": 0.5, "quarter": 0.25}


def spoken_numbers(text: str) -> set[str]:
    """Every number the narrator says in words: "ninety" 90, "a thousand" 1000, "two and a half million" 2500000,
    "half a second" 0.5, "twenty five" 25."""
    out, total, cur, on = set(), 0.0, 0.0, False
    toks = re.findall(r"[a-z]+", text.lower()) + ["."]
    for k, w in enumerate(toks):
        nxt = toks[k + 1] if k + 1 < len(toks) else ""
        if w in ("a", "an") and nxt in SCALES:
            cur, on = max(cur, 1.0), True
        elif w in SCALES:
            unit = max(cur, 1.0) * SCALES[w]
            total, cur = (total, unit) if w == "hundred" else (total + unit, 0.0)
            on = True
        elif w in NUMBER_WORDS and w not in ("a", "an", "single"):
            cur, on = cur + NUMBER_WORDS[w], True
        elif on and w == "and" and nxt == "a" and k + 2 < len(toks) and toks[k + 2] in FRACTIONS:
            cur += FRACTIONS[toks[k + 2]]
        elif on and w in ("and", "a") or (on and w in FRACTIONS and toks[k - 1] == "a"):
            continue  # "two hundred and five", "two and a half"
        else:
            if on:
                out.add(f"{total + cur:g}")
            total, cur, on = 0.0, 0.0, False
            if w in FRACTIONS:
                out.add(f"{FRACTIONS[w]:g}")  # "half a second"
    return out


assert spoken_numbers("about ninety times, over a thousand degrees, half a second") == {"90", "1000", "0.5"}
assert spoken_numbers("two and a half million people and twenty five cars") == {"2.5e+06", "25"}
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
            "ninth": 9, "tenth": 10, "twelfth": 12, "twentieth": 20, "thirtieth": 30, "fortieth": 40}  # fmt: skip
PEOPLE = {"person", "people", "passenger", "passengers", "worker", "workers", "man", "men", "woman", "women",
          "rider", "riders", "engineer", "engineers", "inventor", "kid", "kids", "child", "children", "driver",
          "drivers", "fireman", "firemen", "pilot", "pilots", "crew", "astronaut", "astronauts"}  # fmt: skip
FLOOR_WORDS = {"floor", "floors", "story", "stories", "storey", "storeys"}
STARTERS = {"The", "A", "An", "In", "On", "At", "Why", "How", "What", "When", "But", "So", "And", "Your", "This", "That",
            "It", "Its", "Then", "Now", "Inside", "Here", "There", "Every", "One", "Our"}  # fmt: skip


def _rgb(part) -> tuple[float, float, float]:
    h = str(part.color).lstrip("#")
    return tuple(int(h[k : k + 2], 16) / 255 for k in (0, 2, 4)) if len(h) >= 6 else (0.8, 0.8, 0.8)


def _lum(c) -> float:
    return 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]


LOOKS = {  # a word that describes a part → (does the part look like that?, what it should look like)
    "copper": (lambda p, c: c[0] > 0.4 and c[0] > c[1] + 0.08 and c[1] > c[2] - 0.05, "copper (orange-brown)"),
    "brass": (lambda p, c: c[0] > 0.55 and c[1] > 0.4 and c[2] < c[1] - 0.1, "brass (yellow metal)"),
    "golden": (lambda p, c: c[0] > 0.55 and c[1] > 0.4 and c[2] < c[1] - 0.1, "gold"),
    "steel": (lambda p, c: p.material == "metal" or max(c) - min(c) < 0.15, "steel (grey metal)"),
    "metal": (lambda p, c: p.material == "metal" or max(c) - min(c) < 0.15, "metal"),
    "glass": (lambda p, c: p.material == "glass" or p.opacity < 0.9, "glass (see-through)"),
    "rubber": (lambda p, c: p.material == "rubber" or _lum(c) < 0.3, "rubber (dark, matte)"),
    "black": (lambda p, c: _lum(c) < 0.25, "black"),
    "dark": (lambda p, c: _lum(c) < 0.3, "dark"),
    "white": (lambda p, c: _lum(c) > 0.7 and max(c) - min(c) < 0.2, "white"),
    "red": (lambda p, c: c[0] > 0.45 and c[0] > 1.4 * c[1] and c[0] > 1.4 * c[2], "red"),
    "blue": (lambda p, c: c[2] > c[0] + 0.08 and c[2] >= c[1], "blue"),
    "green": (lambda p, c: c[1] > c[0] + 0.08 and c[1] > c[2], "green"),
    "glowing": (lambda p, c: p.emissive > 0.2 or p.kind in ("light", "heater"), "glowing"),
}
LONG = {"tube", "tubes", "pipe", "pipes", "hose", "hoses", "rope", "ropes", "cable", "cables", "wire", "wires",
        "rod", "rods", "shaft", "rail", "rails"}  # fmt: skip
ROUND_FLAT = {"wheel", "wheels", "disc", "disk", "ring", "pulley", "sheave", "plate", "turntable"}


def _members(model, part_names) -> list:
    """The pieces a part name means, each as (part, its box): 4 ropes merged in one mesh are 4 pieces."""
    import numpy as np  # noqa: PLC0415

    from .world.quality import components  # noqa: PLC0415

    if len(part_names) > 1:
        pieces = [(model.parts[k], model.parts[k].geo.pos) for k in part_names]
    else:
        p = model.parts[part_names[0]]
        if p.boxes:  # merged pieces keep their world boxes (to count them); measure the points in each one
            pos = p.geo.pos
            inside = [np.all((pos >= np.asarray(a) - 1e-4) & (pos <= np.asarray(b) + 1e-4), axis=1) for a, b in p.boxes]
            pieces = [(p, pos[k] if k.sum() >= 3 else np.array([a, b], np.float64)) for k, (a, b) in zip(inside, p.boxes)]
        else:
            cs = components(p.geo) or [p.geo.pos]
            if p.kind == "blade" and len(cs) > 2:  # the hub in the middle of a rotor is not one of its blades
                piv = np.asarray(p.pivot, np.float64)
                cs = [c for c in cs if not np.all((c.min(0) <= piv + 1e-6) & (piv <= c.max(0) + 1e-6))] or cs
            pieces = [(p, c) for c in cs]
    return [(p, _own_box(c)) for p, c in _whole(pieces)]


def _whole(pieces):
    """Drop the small pieces that sit on a bigger one: a wheel's tread cleats and hub cap are that one wheel."""
    import numpy as np  # noqa: PLC0415

    box = [(np.min(c, 0), np.max(c, 0)) for _, c in pieces]
    vol = [float(np.prod(np.maximum(b - a, 1e-6))) for a, b in box]
    pad = [0.15 * float(np.max(b - a)) for a, b in box]
    return [pc for i, pc in enumerate(pieces) if not any(
        vol[j] >= 2 * vol[i] and np.all(box[i][0] >= box[j][0] - pad[j]) and np.all(box[i][1] <= box[j][1] + pad[j])
        for j in range(len(box)))] or pieces


def _own_box(pts):
    """A piece's box along its own axes (a slanted pipe is long, though its world box is a block)."""
    import numpy as np  # noqa: PLC0415

    if len(pts) < 3:
        return np.zeros(3), np.zeros(3)
    c = pts - pts.mean(0)
    q = c @ np.linalg.svd(c, full_matrices=False)[2].T
    return q.min(0), q.max(0)


def look_problems(model, part: str, words: list[str]) -> list[str]:
    """What the narration says about a part (copper, black, tubes, four) that the part does not show."""
    from .world.scene import World  # noqa: PLC0415

    ks = World.part_names(model, part)
    if not ks:
        return []
    out = []
    members = _members(model, ks)
    for w in words:
        if w in LOOKS:
            ok, want = LOOKS[w]
            if not any(ok(p, _rgb(p)) for p, _ in members):
                out.append(f"says “{w}” but '{part}' does not look {want} (its colour is {members[0][0].color})")
        elif w in NUMBER_WORDS or w.isdigit():
            n = NUMBER_WORDS.get(w, int(w) if w.isdigit() else 0)
            if 1 < n < 100 and len(members) != n:
                out.append(f"says “{w}” but '{part}' has {len(members)}")
    name = part.split("_")[-1]
    ext = [sorted(float(x) for x in (hi - lo)) for _, (lo, hi) in members]
    if name in LONG and not any(e[2] >= 2.5 * max(e[1], 1e-6) for e in ext):
        e = max(ext, key=lambda e: e[2])
        out.append(f"'{part}' should read as a long {name} but is a block ({e[2]:.2f} × {e[1]:.2f} m)")
    if name in ROUND_FLAT and not any(e[2] <= 1.6 * max(e[1], 1e-6) for e in ext):
        e = max(ext, key=lambda e: e[2])
        out.append(f"'{part}' should read as a round {name} but is long ({e[2]:.2f} × {e[1]:.2f} m)")
    return out


def _models(plan: dict) -> dict:
    from .world import assets  # noqa: PLC0415

    out = {}
    for o in plan.get("objects") or []:
        try:
            out[o["id"]] = assets.build(o["asset"], **(o.get("params") or {}))
        except Exception:  # noqa: BLE001 - a broken object is reported by plan.validate
            continue
    return out


# parts named after where they are: "sinking to the bottom" is not about a beaker's bottom
WHERE_WORDS = {"bottom", "top", "side", "front", "back", "base", "inside", "outside", "middle", "end", "left", "right"}


def _stems(model) -> list[str]:
    return list(dict.fromkeys(p.name.rstrip("0123456789").rstrip("_") for p in model.parts if p.name))


def _num(tok: str) -> int | None:
    t = tok.strip(".,!?;:…").lower()
    if t.isdigit():
        return int(t)
    m = re.fullmatch(r"(\d+)(st|nd|rd|th)", t)
    return int(m.group(1)) if m else NUMBER_WORDS.get(t, ORDINALS.get(t))


UNITS = set(
    "liter litre gallon ml milliliter kg kilo kilogram gram ton tonne pound ounce meter metre km kilometer cm mm "
    "centimeter millimeter inch foot feet mile yard degree percent % second minute hour day week month year time "
    "volt watt kilowatt amp bar psi rpm calorie cup mph kmh".split()
)


def _measure(toks: list[str], x: int) -> bool:
    """A number that measures ("six liters of water", "two seconds") is not a count of the thing that follows."""
    if _num(toks[x]) is None or x + 1 >= len(toks):
        return False
    nxt = toks[x + 1].strip(".,!?;:").lower()
    return nxt in UNITS or nxt.rstrip("s") in UNITS or nxt.removesuffix("es") in UNITS


TRAVEL = {"fly", "flies", "flying", "lift", "lifts", "rise", "rises", "climb", "climbs", "drive", "drives", "roll",
          "rolls", "sail", "sails", "dive", "dives", "launch", "launches", "float", "floats", "takeoff", "move", "moves",
          "travel", "travels", "race", "races", "chug", "chugs"}


def shown_ids(scenes: list) -> set:
    return {str((s.get("camera") or {}).get("target", "")).split(".")[0] for s in scenes}


def world_problems(plan: dict, texts: list[str]) -> list[str]:
    """The script and the world must agree: description words (copper, four, tubes) match the part they describe,
    numbers match the world (floors, ropes, people, objects), people who are mentioned are there, names on cards
    are the script's names, shot 1 films what the hook asks about, a machine is seen whole before it is cut, a
    history beat (a year) is a short illustrated scene: a person doing the key action."""
    from .world import plan as P  # noqa: PLC0415
    from .world.scene import word_norm  # noqa: PLC0415

    models = _models(plan)
    objects = {o["id"]: o for o in plan.get("objects") or []}
    scenes = plan.get("scenes") or []
    out = []
    people = sum(
        int(o.get("count") or 1) for o in objects.values() if o.get("asset") in ("person", "people", "worker", "child")
    )
    people += sum(1 for m in models.values() if any(p.name.startswith("passenger") for p in m.parts))
    floors = [m.floors for m in models.values() if getattr(m, "floors", None)]
    for i, (sc, text) in enumerate(zip(scenes, texts, strict=False)):
        toks = [word_norm(w) for w in text.split()]
        cam = (sc.get("camera") or {}).get("target", "")
        shown = {cam.split(".")[0]} | {str(a.get("target", "")).split(".")[0] for a in sc.get("actions") or []}
        for oid in shown & set(models):  # 1. description words → the part's look
            hits: dict[int, list] = {}
            for stem in _stems(models[oid]):
                hit = P.named_at(text, stem)
                if hit is not None:
                    hits.setdefault(hit[0], []).append(stem)
            for k, stems in hits.items():
                raw = text.split()
                j = k  # the words right before the name, in the same clause ("four steel ropes", not "thirty, the")
                while j > max(0, k - 3) and not re.search(r"[,.;:!?…]$", raw[j - 1]):
                    j -= 1
                before = [
                    t
                    for x, t in enumerate(toks[j:k], j)
                    if t not in ("the", "its", "of", "and", "this", "that") and not _measure(toks, x)
                ]
                if re.search(r",$", raw[k]):  # "the pupil, the dark hole": the words after the comma describe it too
                    clause = re.split(r"(?<=[,.;:!?…])\s", " ".join(raw[k + 1 : k + 6]))[0].split()
                    before += [w for w in (word_norm(t) for t in clause) if w in LOOKS]
                # one word can name several parts ("blood": the blue and the red): fine if one of them fits it
                for msg in min((look_problems(models[oid], st, before + [toks[k]]) for st in stems), key=len):
                    out.append(f"scene {i + 1}: {msg}")
        for k, t in enumerate(toks):  # 2. numbers → the world
            nxt = toks[k + 1] if k + 1 < len(toks) else ""
            prev = toks[k - 1] if k else ""
            n = _num(t)
            if n and nxt in FLOOR_WORDS and floors and nxt.endswith(("s", "ies")) and max(floors) != n:
                out.append(f"scene {i + 1}: says {n} {nxt} but the building has {max(floors)}: set params.floors")
            ordinal = prev in ORDINALS or re.fullmatch(r"\d+(st|nd|rd|th)", prev)
            if t in FLOOR_WORDS and floors and (m := _num(nxt) or (_num(prev) if ordinal else None)):
                if m > max(floors):
                    out.append(f"scene {i + 1}: says floor {m} but the building has {max(floors)} floors")
            if n and n > 1 and nxt in PEOPLE and people < n:
                out.append(f"scene {i + 1}: says {n} {nxt} but only {people} people are in the world")
            if n and n > 1:
                for oid, o in objects.items():
                    if word_norm(o.get("asset", "")) in (nxt, nxt.rstrip("s")) and int(o.get("count") or 1) != n:
                        out.append(f"scene {i + 1}: says {n} {nxt} but '{oid}' has count {o.get('count') or 1}")
        if set(toks) & PEOPLE and not people:  # 3. a person who is mentioned is in the world
            out.append(f"scene {i + 1}: mentions a person but nobody is in the world: add a 'person' object")
    if scenes and texts:  # 4. the hook shot films what the hook asks about
        hook = re.split(r"[?؟.]", texts[0])[0]
        cam = (scenes[0].get("camera") or {}).get("target", "")
        named = []
        for oid, m in models.items():
            o = objects[oid]
            short = o.get("asset", "").split("_")[-1]  # "this little jack" names the hydraulic_jack
            if P.named_at(hook, o.get("asset", "")) or P.named_at(hook, oid) or P.named_at(hook, short):
                named.append(oid)
            named += [f"{oid}.{s}" for s in _stems(m) if s not in WHERE_WORDS and P.named_at(hook, s)]
        if named and not any(cam == n or cam == n.split(".")[0] or n == cam.split(".")[0] for n in named):
            out.append(f"scene 1: the hook asks about {', '.join(named[:3])} but shot 1 films '{cam}'")
        if any(w in hook.lower().split() for w in ("back", "behind", "rear", "پشت")) and not (
            "." in cam  # a part at the back, or the machine x-rayed: its back is seen through the shell
            or (scenes[0].get("camera") or {}).get("part")
            or any(a.get("do") in ("xray", "cutaway") for a in scenes[0].get("actions") or [])
        ):
            ang = (scenes[0].get("camera") or {}).get("angle")
            if not isinstance(ang, (int, float)) or not 110 <= ang % 360 <= 250:
                out.append("scene 1: the hook is about the back: film it from behind (camera angle 180)")
    if scenes and texts:  # 8. a hook that asks how a vehicle flies, rises or drives: some shot really moves it
        from .world import assets  # noqa: PLC0415

        said_go = [w for w in (word_norm(t) for t in texts[0].split()) if w in TRAVEL]
        for oid, o in objects.items():
            info = assets.REGISTRY.get(assets.resolve(o.get("asset", "")) or "")
            moved = any(
                a.get("do") in ("move", "lift", "drop", "float") and str(a.get("target", "")).split(".")[0] == oid
                for s in scenes
                for a in s.get("actions") or []
            )
            if said_go and info and "vehicle" in info.tags and oid in shown_ids(scenes) and not moved:
                out.append(
                    f"scene 1 says '{said_go[0]}' but '{oid}' never moves: add a 'move' action on it in a late "
                    "scene ('to': [x, height m, z] for a climb), so the picture shows it"
                )
    for i, (sc, text) in enumerate(zip(scenes, texts, strict=False)):  # 7. a history beat: a short illustrated scene
        year = beats.history_year(text)
        if not year:
            continue
        area = (objects.get(str((sc.get("camera") or {}).get("target", "")).split(".")[0]) or {}).get("area")
        if not any(
            o.get("asset") in ("person", "people", "worker", "child") and o.get("area") == area
            for o in objects.values()
        ):
            out.append(
                f"scene {i + 1}: a history beat ({year}): film a low poly person doing the key action on a simple "
                "stage (an area with setting 'stage', a person, the key prop), not an unrelated shot"
            )
        elif not sc.get("actions"):
            out.append(f"scene {i + 1}: a history beat ({year}): show the key action (an action on the person or prop)")
        if paste.count_words(text) > beats.HISTORY_WORDS:
            out.append(
                f"scene {i + 1}: a history beat lasts at most 4 s: say it in {beats.HISTORY_WORDS} words or fewer"
            )
    first = set()  # 5. establishing: a machine is first seen whole, as people know it
    for i, sc in enumerate(scenes):
        cam = sc.get("camera") or {}
        oid = str(cam.get("target", "")).split(".")[0]
        if oid in first or oid not in models:
            continue
        first.add(oid)
        if cam.get("move") in ("hero", "macro") and len(models[oid].parts) > 3:
            out.append(f"scene {i + 1}: the first shot of '{oid}' is a {cam['move']}: show it whole first")
    script = " ".join(texts).lower().translate(beats.FA_DIGITS)  # 6. one name per thing: cards use the script's words
    said_nums = {str(v) for w, v in {**NUMBER_WORDS, **ORDINALS}.items() if re.search(rf"\b{w}\b", script)}
    said_nums |= {f"{v + 0.5:g}" for w, v in NUMBER_WORDS.items() if re.search(rf"\b{w} and a half\b", script)}
    said_nums |= {f"{float(n):f}".rstrip("0").rstrip(".") for n in spoken_numbers(script)}
    names = set()
    for nm in re.findall(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+)*(?: \d+)?)", " ".join(texts)):
        words = nm.split()
        while words and words[0] in STARTERS:
            words = words[1:]
        if len(words) > 1:
            names.add(" ".join(words))
    cards = [k["text"] for s in scenes for k in (s.get("keywords") or []) + (s.get("labels") or [])]
    cards += [s["stat"].get(x, "") for s in scenes if isinstance(s.get("stat"), dict) for x in ("big", "small")]
    ch = plan.get("choice") or {}
    cards += [str(ch.get(x, "")) for x in ("question", "a", "b") if ch.get(x)]
    for h in plan.get("hud") or []:  # a counter ends on a number the narrator says (74 °C), never a made-up one
        vals = [v for v in h.get("values") or [] if isinstance(v, (int, float))]
        cards += [f"{h.get('label', '')} {max(vals, key=abs):g}"] if vals else []
    for card in cards:
        low = str(card).lower()
        for nm in names:
            head = nm.split()[0].lower()
            if " " in nm and re.search(rf"\b{head}\b", low) and nm.lower() not in low:
                out.append(f"card “{card}”: use the script's name “{nm}”")
        for num in re.findall(r"\d[\d,.]*", low):
            bare = num.strip(".,").replace(",", "")
            if bare not in script.replace(",", "") and bare not in said_nums:
                out.append(f"card “{card}”: the number {num} is never said in the script")
    return list(dict.fromkeys(out))


def object_problems(plan: dict) -> tuple[list[str], list[str]]:
    """(missing, weak): objects the library can't build (they would be drawn as the closest thing or a plain box)
    and objects that fail the object quality rules (world/quality.py). Mechanism kit machines count as built."""
    from .world import assets, builder, kit, quality  # noqa: PLC0415

    builder.load_all()
    missing, weak, seen = [], [], set()
    for o in plan.get("objects") or []:
        raw = str(o.get("asset") or o.get("type") or "").strip() if isinstance(o, dict) else ""
        name = builder.known(raw) if raw else None
        broken = builder.FAILED.get(re.sub(r"[^a-z0-9_]+", "_", raw.lower()).strip("_"))
        if raw and not name and broken:
            missing.append(f"object {o.get('id', raw)}: its recipe does not load ({broken}). Fix the recipe")
        elif raw and not name and not kit.compose(f"{raw.replace('_', ' ')} {o.get('about') or ''}"):
            missing.append(
                f"object {o.get('id', raw)}: the library has no '{raw}' (it would be drawn as '{assets.resolve(raw)}')."
                " Design it (skill design-object) or use a name from docs/CATALOG.md"
            )
        elif name and name not in seen:
            seen.add(name)
            weak += [f"object {name}: {p}" for p in quality.check(name)]
    return missing, weak


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("plan", type=Path)
    ap.add_argument("--script", type=Path, help="default: script.txt next to the plan")
    ap.add_argument("--length", default="short", choices=["short", "long"])
    ap.add_argument("--fix", action="store_true", help="write the repaired plan back")
    args = ap.parse_args(argv)
    script_path = args.script or args.plan.with_name("script.txt")
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        texts = scene_texts(script_path.read_text(encoding="utf-8"), args.length)
    except (OSError, json.JSONDecodeError) as e:
        print(f"❌ Couldn't read the plan or the script ({e}). Check the paths and that plan.json is valid JSON.")
        return 2
    fixed, problems, notes = check(plan, texts)
    missing, weak = object_problems(plan)
    problems += missing + weak
    for n in notes:
        print(f"ℹ️ {n}")
    for p in problems:
        print(f"❌ {p}")
    if args.fix:
        args.plan.write_text(json.dumps(fixed, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"🔧 Wrote the repaired plan to {args.plan}")
    if problems:
        print(f"❌ {len(problems)} problems. Use the exact names in docs/CATALOG.md and words the narrator says.")
        return 1
    print(f"✅ Plan OK: {len(texts)} scenes, every name and word checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
