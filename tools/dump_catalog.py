"""Write docs/CATALOG.md (every name a plan may use, nothing else) and docs/PLAN_CHEATSHEET.md (how to write a plan)
from the real library, so neither goes stale.

    python tools/dump_catalog.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXAMPLE = {
    "title": "How a toilet flushes",
    "preset": "studio",
    "areas": [{"id": "bath", "setting": "bathroom"}, {"id": "compare", "setting": "table"}],
    "objects": [
        {"id": "wc1", "asset": "toilet", "area": "bath", "pos": [0, 0]},
        {"id": "bottle1", "asset": "bottle", "area": "compare", "pos": [-0.1, 0]},
        {"id": "glass1", "asset": "shot_glass", "area": "compare", "pos": [0.1, 0]},
    ],
    "scenes": [
        {
            "camera": {"move": "close_up", "target": "wc1.handle"},
            "actions": [{"do": "open", "target": "wc1.flapper", "at": "press"}],
            "labels": [],
            "keywords": [],
        },
        {
            "camera": {"move": "hero", "target": "wc1.flapper"},
            "actions": [{"do": "drain", "target": "wc1.tank_water", "at": "rushes"}],
            "labels": [{"target": "wc1.flapper", "text": "flapper", "kind": "part", "at": "flapper"}],
            "keywords": [{"text": "6 LITERS", "kind": "number", "at": "six"}],
        },
        {
            "camera": {"move": "push_in", "target": "bottle1"},
            "cut": True,
            "actions": [],
            "labels": [],
            "keywords": [{"text": "4 BOTTLES", "kind": "wow", "at": "bottles"}],
        },
    ],
}

RULES = """\
## Rules for a good plan

* One plan scene per script scene, same order. The camera target is the LITERAL thing the line talks about: the
  machine, or the exact part as `"obj.part"` (`eng1.piston`, `lift1.car`). A line about a person shows a person.
* Part names: only the exact names in docs/CATALOG.md. Never add a separate object for a part the machine already
  has (target `lift1.car_door`, not a new door). Missing thing: design it (skill `design-object`).
* Real scale (scale 1 = real size). Tiny things (molecules, bacteria) go in a micro area (`"micro": true`).
* Every area gets a `setting` that fits (kitchen for a fridge, garage for an engine, city for an elevator tower,
  hangar for a jet engine, table for comparisons). Appliances stand where they belong (microwave on the counter):
  give them no `"y"`, the setting places them.
* Machines are cut open: a `cutaway` (keep: true) on the first shot that shows the inside, then `spin` to run,
  `lift` (0-1) for an elevator, `open`/`close` for doors, lids, valves, `fill`/`drain` for liquids.
* `hero` (target `obj.part`): one key part alone, big, cut in half. 1-3 per video. `macro`: the most dramatic
  moment, dark, with glow/sparks/flow. Once per video. A part with nothing interesting inside: `close_up`.
* Numbers become pictures: a comparison area (`setting: table`, cut to it with `"cut": true` and back) with 2-3
  everyday things at real size (bottle, coin, phone, plate, person, car); a stat card, a scale.
* Viral overlays (top level): `hud` counters for a number that changes (speed, pressure, temperature, volts, money,
  time; one value per scene, null hides it), `countdown` for a race against time, `choice` (A or B) to end a
  documentary with a comment question. Use them only when the script says the numbers.
* Flows show cause and effect: `flow` ALWAYS has `to` (object id) or `path` (one of the object's paths); `sparks` with neither is a shower out of the part.
* Every action, label, keyword and camera target starts `at` the exact spoken word that names it (left out,
  `validate` sets it to the naming word). A scene that names two parts gets two shots: `camera {target:
  'mw.magnetron', then: {part: 'turntable', at: 'turntable'}}` glides on to the second part on its word (added
  automatically). A named part must be on screen 0.5 s after its word (checked before the render, fixed).
  Visible changes (open, lift, fill) on an early word.
* Calm pacing: shots 4-8 s, eased moves (orbit, push_in, close_up, follow, static, reveal). `"cut": true` only for a
  big change of place or time. Shot 1 is close and shows the hook happening; never start wide. The last shot shows
  the whole machine working (it moves and the machine runs: `validate` adds a spin). No framing more than twice in
  a row or 3 times a video (`validate` swaps the repeat). Big moments (`snap`, `clamp`, `shake`) play in slow
  motion with a camera jolt, a sound and a red HUD flash.
* 0-2 labels per shot (the part's real name, kind `part`). Keywords 0-1, only a wow fact (≤ 3 words, a number or a
  myth buster). Labels use only words from the narration.
* City: `{"setting": "city", "time": "day|sunset|night", "blocks": 5-11}`; night or sunset only when the script says.
* The words and the world agree (validate_plan checks): a description word fits the part (\"copper tubes\" are
  copper and long, \"four ropes\" are four), \"floor 30\" needs `params.floors` 30, a mentioned person is in the
  world, cards use the script's names and numbers. Shot 1 films what the hook asks about (\"the back\": angle 180).
  The first shot of a machine shows it whole (not hero/macro); a cutaway on it waits 1.5 s. HUD peaks are said.
* History beat (a line with a year, \"In 1854, …\"): a short illustrated scene, at most 4 s: an area with setting
  `stage`, a low poly `person` and the key prop, the camera on the person, one action (the key action). It gets a
  date card and the warm `archive` look by itself (a hard cut into the past and back); no map.
* Check: `python -m storyforge.validate_plan plans/<slug>/plan.json --script plans/<slug>/script.txt`.
"""


def _names(items) -> str:
    return ", ".join(items)


def catalog() -> str:
    from storyforge.world import assets, imported, kit, presets, settings
    from storyforge.world import plan as P

    lines = [
        "# Catalog (names only)",
        "",
        "Every name a plan may use. Generated by `python tools/dump_catalog.py`; how to use them: PLAN_CHEATSHEET.md.",
        "",
        "Settings: " + _names(settings.SETTINGS),
        "Presets: " + _names(presets.PRESETS),
        "Looks: " + _names(presets.LOOKS),
        "Camera moves: " + _names(P.CAMERA_MOVES),
        "Actions: " + _names(P.ACTIONS),
        "Label/keyword kinds: " + _names(P.KINDS),
        "Kit pieces (recipes, or objects kit_<piece>): " + _names(kit.KIT),
        "",
        "## Machines: parts | mounts and ports | flow paths",
        "",
    ]
    simple = []
    for info in sorted(assets.REGISTRY.values(), key=lambda i: i.name):
        if {"set", "kit", "imported"} & set(info.tags):
            continue
        names, anchors, paths = assets.part_list(info.name) if {"machine", "cutaway"} & set(info.tags) else ([], [], [])
        if names:
            lines.append(f"- {info.name}: {_names(names)} | {_names(anchors)} | {_names(paths)}")
        else:
            simple.append(info.name)
    lines += ["", "## Other objects", "", _names(simple), "", "## CC0 models (ready-made everyday things)", ""]
    lines.append(_names(it.name for it in imported.CATALOG))
    return "\n".join(lines) + "\n"


def cheatsheet() -> str:
    from storyforge.world import cad
    from storyforge.world import plan as P

    lines = [
        "# Scene plan cheatsheet",
        "",
        "How to write `plans/<slug>/plan.json`. Every name you may use is in docs/CATALOG.md. Every plan is checked",
        "and repaired (closest names, real sizes, missing targets); `storyforge.validate_plan` lists what is wrong.",
        "Regenerate: `python tools/dump_catalog.py`.",
        "",
        "## Plan shape",
        "",
        "```",
        P.schema_text(),
        "```",
        "",
        RULES,
        "## Camera moves",
        "",
    ]
    lines += [f"- `{k}`: {v}" for k, v in P.CAMERA_MOVES.items()]
    lines += ["", "## Actions (`at`: a spoken word, 0-1 of the shot, or seconds)", ""]
    lines += [f"- `{k}`: {v}" for k, v in P.ACTIONS.items()]
    lines += ["", '## CAD shapes for new objects\' recipes (a part with "cad": shape)', ""]
    lines += [f"- `{k}`: {v}" for k, v in cad.SHAPES.items()]
    lines += ["- modifiers: " + cad.MODIFIERS, "", "## Small example", "", "```json", json.dumps(EXAMPLE), "```", ""]
    return "\n".join(lines)


def main() -> int:
    docs = ROOT / "docs"
    (docs / "CATALOG.md").write_text(catalog(), encoding="utf-8")
    (docs / "PLAN_CHEATSHEET.md").write_text(cheatsheet(), encoding="utf-8")
    print(f"wrote {docs / 'CATALOG.md'} and {docs / 'PLAN_CHEATSHEET.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
