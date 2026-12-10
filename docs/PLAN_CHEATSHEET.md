# Scene plan cheatsheet

How to write `plans/<slug>/plan.json`. Every name you may use is in docs/CATALOG.md. Every plan is checked
and repaired (closest names, real sizes, missing targets); `storyforge.validate_plan` lists what is wrong.
Regenerate: `python tools/dump_catalog.py`.

## Plan shape

```
Areas: {id, setting, micro?}. Objects: {id, asset, area, pos [x, z], y?, rot?, count?, layout?, spacing?, params?, color?, hidden?, from?/to? (pipes: 'tank1.outlet'), mount? ('car1.engine_bay'), about? (new assets: what it is + its working parts)}. Scenes: {camera {move, target ('obj' or 'obj.part'), angle?, height?, then? {part, at}}, actions [{do, target ('obj' or 'obj.part'), at, to?, path?, color?, color2?, keep?, speed?}], labels [{target, text, kind, at, from?, to?}], keywords [{text, kind, at}], look?, cut?, stat? {big, small} (documentary card: '700 M' / 'UNDERGROUND'), map? {lat, lon, place} (a small map with a marker)}.
Overlays (top level, optional): hud [{kind: speed|pressure|temperature|volts|money|time, values: one number per scene or null, unit?, label?}] (≤ 2 live counters, count smoothly shot to shot); countdown {seconds, scene} (a TIME LEFT timer from that scene); choice {question, a, b} (an A or B question on the last shot: 'comment A or B').
Looks (per area or shot): studio_light (clean light studio), outdoor_day (sunny sky, grass), macro_dark (dark, glowing), documentary (dark cinematic). cut: true = hard cut (big change of place or time).
Camera moves: orbit = circle slowly around the target; push_in = move closer to the target; pull_out = move back to reveal more; fly_over = glide over the target from one side to the other; top_down = look down from above; close_up = very close on the target; low_angle = low, looking up (big and dramatic); follow = follow a moving target; zoom_into = dive into the target (then the next scene is inside it); cutaway = orbit while it is cut open; static = almost still; reveal = start close and pull far back; hero = HERO PART CUTAWAY: target 'obj.part' (one piston, one valve): that ONE part alone, big, cut in half (cut faces in deep red), inside its machine (shown as a faint ghost) on its floor; macro = extreme close-up on a dark background with glow and shallow depth of field (the most dramatic moment: add glow / sparks / flow).
Actions: appear = pop in; disappear = shrink away; grow = grow (from → to size); move = move to a place; spin = run the machine: engines, motors, compressors, pumps, fans and wheels move (speed 0.3-2); fill = liquid level rises (from → to); drain = liquid level falls; flow = particles flow from the target to 'to' (REQUIRED: the object id it goes into, or a pipe id); style: waves (rippling wave fronts), arc (electricity), heat (shimmer), air (streaks), water (streaks); bubbles = bubbles rise from it; smoke = smoke puffs rise; sparks = electric sparks travel from the target to 'to' (an object id); with no 'to': a shower flies out of the part and falls (lava bombs, a grinder); light_on = lights/windows/screens turn on; light_off = lights turn off; glow = pulse with light; tint = a part slowly changes colour to 'color' (#rrggbb) over the shot and keeps it: toast browns, steel heats red, a leaf turns red, litmus turns pink; alarm = pulse red (danger); shake = shake; cutaway = cut it open to show the inside; xray = make the outside see-through; float = gently bob and turn (micro world, space); show_part = make a hidden part appear (e.g. 'crust'); hide_part = hide a part; count_up = a number counts up; drop = fall from above and land with a plop (a poop, a box, a coin…); 'from' = height in m; open = open the machine's doors / lid / valve / flapper (whole object, or one part: 'fridge1.door'); close = close them again; snap = a rope/cable SNAPS (target 'lift1.ropes'): it breaks, the loose ends whip back, the car drops a little and the safety brakes clamp onto the rails with sparks; clamp = brakes clamp shut with a shower of sparks (target 'lift1.safety_brakes'); lift = move the machine's lifting part to a level: 'to': 1 = top, 0 = bottom (an elevator car rises, its counterweight goes down, the ropes and pulley follow).
Label/keyword kinds: problem (red), part (names of parts: small white labels), number (white), info (teal), wow (yellow: the big wow fact).
Layouts for count > 1: row, column, grid, circle, scatter.
```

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
* The words and the world agree (validate_plan checks): a description word fits the part ("copper tubes" are
  copper and long, "four ropes" are four), "floor 30" needs `params.floors` 30, a mentioned person is in the
  world, cards use the script's names and numbers. Shot 1 films what the hook asks about ("the back": angle 180).
  The first shot of a machine shows it whole (not hero/macro); a cutaway on it waits 1.5 s. HUD peaks are said.
* History beat (a line with a year, "In 1854, …"): a short illustrated scene, at most 4 s: an area with setting
  `stage`, a low poly `person` and the key prop, the camera on the person, one action (the key action). It gets a
  date card and the warm `archive` look by itself (a hard cut into the past and back); no map.
* Check: `python -m storyforge.validate_plan plans/<slug>/plan.json --script plans/<slug>/script.txt`.

## Camera moves

- `orbit`: circle slowly around the target
- `push_in`: move closer to the target
- `pull_out`: move back to reveal more
- `fly_over`: glide over the target from one side to the other
- `top_down`: look down from above
- `close_up`: very close on the target
- `low_angle`: low, looking up (big and dramatic)
- `follow`: follow a moving target
- `zoom_into`: dive into the target (then the next scene is inside it)
- `cutaway`: orbit while it is cut open
- `static`: almost still
- `reveal`: start close and pull far back
- `hero`: HERO PART CUTAWAY: target 'obj.part' (one piston, one valve): that ONE part alone, big, cut in half (cut faces in deep red), inside its machine (shown as a faint ghost) on its floor
- `macro`: extreme close-up on a dark background with glow and shallow depth of field (the most dramatic moment: add glow / sparks / flow)

## Actions (`at`: a spoken word, 0-1 of the shot, or seconds)

- `appear`: pop in
- `disappear`: shrink away
- `grow`: grow (from → to size)
- `move`: move to a place
- `spin`: run the machine: engines, motors, compressors, pumps, fans and wheels move (speed 0.3-2)
- `fill`: liquid level rises (from → to)
- `drain`: liquid level falls
- `flow`: particles flow from the target to 'to' (REQUIRED: the object id it goes into, or a pipe id); style: waves (rippling wave fronts), arc (electricity), heat (shimmer), air (streaks), water (streaks)
- `bubbles`: bubbles rise from it
- `smoke`: smoke puffs rise
- `sparks`: electric sparks travel from the target to 'to' (an object id); with no 'to': a shower flies out of the part and falls (lava bombs, a grinder)
- `light_on`: lights/windows/screens turn on
- `light_off`: lights turn off
- `glow`: pulse with light
- `tint`: a part slowly changes colour to 'color' (#rrggbb) over the shot and keeps it: toast browns, steel heats red, a leaf turns red, litmus turns pink
- `alarm`: pulse red (danger)
- `shake`: shake
- `cutaway`: cut it open to show the inside
- `xray`: make the outside see-through
- `float`: gently bob and turn (micro world, space)
- `show_part`: make a hidden part appear (e.g. 'crust')
- `hide_part`: hide a part
- `count_up`: a number counts up
- `drop`: fall from above and land with a plop (a poop, a box, a coin…); 'from' = height in m
- `open`: open the machine's doors / lid / valve / flapper (whole object, or one part: 'fridge1.door')
- `close`: close them again
- `snap`: a rope/cable SNAPS (target 'lift1.ropes'): it breaks, the loose ends whip back, the car drops a little and the safety brakes clamp onto the rails with sparks
- `clamp`: brakes clamp shut with a shower of sparks (target 'lift1.safety_brakes')
- `lift`: move the machine's lifting part to a level: 'to': 1 = top, 0 = bottom (an elevator car rises, its counterweight goes down, the ropes and pulley follow)

## CAD shapes for new objects' recipes (a part with "cad": shape)

- `box`: size [x, y, z]; fillet r (round edges) or chamfer c
- `cylinder`: size [r, h] along axis x/y/z (default y); fillet/chamfer on the rims; bore r = a thick tube
- `revolve`: profile [[radius, height], …] spun around y: drums, bowls, nozzles, domes, bottles, cones; ring: true = the profile is a closed loop away from the axis (a hollow cowling, a nacelle, a tyre)
- `loft`: sections [{y, size [w, d]} or {y, r}, …] joined smoothly: cowlings, hoods, casings
- `sweep`: path [[x, y, z], …] with r: hoses, bent pipes, handles, cables; bore r = hollow
- `extrude`: poly [[x, y], …] (front view) pushed back by size [depth] along z: brackets, plates, levers; fillet
- `gear`: module m, teeth n, thickness t, bore r: a real involute spur gear (spins about z)
- `sprocket`: teeth n, pitch p, thickness t, bore r: a chain sprocket (spins about z)
- `bearing`: od, width: a real ball bearing (rings + balls), axis z
- `bolt`: d, length: a hex head bolt (along y, head on top)
- `nut`: d: a hex nut
- `washer`: d: a flat washer
- `flange`: nps ('2', '4'…), kind slip_on / weld_neck / blind: a pipe flange (real size)
- `pipe`: nps, path [[x, y, z], …]: a steel pipe along the path (real size)
- modifiers: holes [{at, r, axis, depth?, grid [nx, ny, spacing]?}], windows [{at, size}], hollow t (walls t thick), open top/front/… (the side a hollow shell leaves open)

## Small example

```json
{"title": "How a toilet flushes", "preset": "studio", "areas": [{"id": "bath", "setting": "bathroom"}, {"id": "compare", "setting": "table"}], "objects": [{"id": "wc1", "asset": "toilet", "area": "bath", "pos": [0, 0]}, {"id": "bottle1", "asset": "bottle", "area": "compare", "pos": [-0.1, 0]}, {"id": "glass1", "asset": "shot_glass", "area": "compare", "pos": [0.1, 0]}], "scenes": [{"camera": {"move": "close_up", "target": "wc1.handle"}, "actions": [{"do": "open", "target": "wc1.flapper", "at": "press"}], "labels": [], "keywords": []}, {"camera": {"move": "hero", "target": "wc1.flapper"}, "actions": [{"do": "drain", "target": "wc1.tank_water", "at": "rushes"}], "labels": [{"target": "wc1.flapper", "text": "flapper", "kind": "part", "at": "flapper"}], "keywords": [{"text": "6 LITERS", "kind": "number", "at": "six"}]}, {"camera": {"move": "push_in", "target": "bottle1"}, "cut": true, "actions": [], "labels": [], "keywords": [{"text": "4 BOTTLES", "kind": "wow", "at": "bottles"}]}]}
```
