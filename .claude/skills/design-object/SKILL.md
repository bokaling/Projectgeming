---
name: design-object
description: Design a NEW 3D object (machine, appliance, part) for StoryForge as a JSON recipe when the catalog has no good match. Use when a video needs a thing that docs/CATALOG.md does not list, or when a key part looks like a plain box.
---

# Design a new object

1. **Blueprint first** (put it in the recipe as `"blueprint"`): how the REAL thing is built. Size in metres
   `size_m [x, y, z]`, `sits_on` (floor, counter, table, wall, ceiling), what the front shows, the casing, then every
   part: real shape, size, centre `pos`, what it is inside, what it is fixed to, how it moves and about which axis,
   which parts share an axis, material, colour, `importance: key|minor`. Axes: y up, stands on y = 0, front +z.
2. **Recipe** `storyforge/world/recipes/<name>.json`: `{name, about, tags, aliases, key_part, blueprint, parts,
   ports, paths, tour, label}`. 12-45 parts, real names (the camera aims at them), real proportions, believable
   colours and materials (metal, paint, plastic, glass, rubber, ceramic, water). Shapes, CAD shapes and kit pieces:
   `docs/PLAN_CHEATSHEET.md` (end) and `docs/CATALOG.md`.
   * Tags: natural things (weather, planets, moons, rocks, plants) include `nature`: no struts, bolts or casing.
   * Moving mechanisms: kit pieces `{"kit": "turbine", "name": "compressor", "pos", "size", "axis"}` (they move right).
   * Joints (robot arms, cranes, hinges): a list of motions, each with its own `"pivot"` (the joint centre),
     child joint first: `[{"type":"swing","pivot":[elbow]}, {"type":"swing","pivot":[shoulder]}]`.
   * Speeds are turns per machine turn and keep real ratios (a gear half the size turns twice as fast). Pedals and
     seats that circle an axle but stay level: `{"type":"spin", ..., "upright": true}`.
   * `sits_on: "water"` = it floats (ice, boats): placed on the water it is in. Fish (tags animal + water) swim mid-water.
     A boat also gives `"waterline": y` in its blueprint (the height where the water comes to): keel under, mast up.
   * Organs and pumps that beat: `{"type": "beat", "amp": 0.07, "phase": 0, "pivot": [chamber centre]}`;
     one-way valve leaflets: `{"type": "swing", "drive": "beat", "deg": 55, "phase": 180}`.
   * Casings: `"shell": true` (a cutaway cuts only shells), rounded edges (`"fillet"`), hollow things `"hollow"`.
   * Round things are revolve/cylinder/lathe, never boxes. Every part touches what holds it.
   * Clouds, smoke, foam: `"shape": "puffs"` (soft bulges; a cut shows cloud all through), never jittered discs.
     No ground disc or lawn under the object: the world gives the ground.
   * Land on a planet, seas and craters on a moon, spots on a ball: a second `"sphere"` 0.5% bigger with
     `"patches": {"cover": 0.3, "count": 9, "spot": 0.3}` (flat patches on the curve), never stuck-on lumps.
   * Key parts are never one primitive: build the features people know (a magnetron = round anode body + cooling
     fins + antenna dome + magnets; a transformer = laminated core + copper coils; a valve = stem + head). Use
     kit pieces `magnetron`, `transformer`, `poppet_valve` where they fit.
   * `paths` for every flow (water in, air through, waves, heat, current), `ports` (inlet, outlet, power),
     `tour`: key parts in working order, one plain true sentence each.
   * Write big recipes with a small Python script (loops for fins, blades, bolts), not by hand.
3. **Check**: `python -m storyforge.validate_plan plans/<slug>/plan.json` lists objects the library can't build and
   every quality problem (a typo in a shape or a part that did not build is reported, never drawn as a crate).
   `python tools/asset_qa.py --only <name>,<name>.<key_part> --out work/qa` → look at
   `work/qa/sheet_01.jpg` (4 views of the object, then each key part alone) and the report (quality + physical
   sense checks). Fix and repeat (max 2 rounds). Sheets stay local (never committed).
   It must clearly look like the thing, with believable proportions and visible working parts.
4. Run the tests, then regenerate the catalog: `python tools/dump_catalog.py`.
