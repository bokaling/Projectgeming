# How the 3D engine works (storyforge/world/)

Reference for working on the engine. Read the part you need; CLAUDE.md has the code map.


* **Renderer: moderngl** (OpenGL 3.3 core, headless EGL). Benchmarked at 1080×1920 on a 4-core CPU:
  moderngl 7.3 fps (MSAA4 + PCF shadows), Three.js in headless Chrome 2.0 fps (frame capture ~0.5 s),
  Blender rejected (~350 MB per session). CPU is the normal case (`STORYFORGE_FORCE_CPU=1`): Mesa llvmpipe; draws
  at 2/3 size with MSAA4 and FFmpeg lanczos upscales to 1080p.
* **Cost of each look feature** (one CPU core, Mesa llvmpipe, 720×1280 = a 1080p video on a CPU, electric motor
  plan, Dec 2026; scene logic is ~8 ms of each frame). On by default: MSAA 4 (+58 % vs none; MSAA 2 costs the same
  on llvmpipe), 2048 shadow map, 3 PCF taps, SSAO + depth of field (+8 %), bloom (+4 %): 637 ms a frame. Off on a
  CPU because too dear: 4096 shadow map (+44 %), 4 PCF taps (+25 %), drawing at full 1080×1920 (+85 %). A 56 s
  1080p Short takes ~6-7 min on 2 cores with no review round; each review round adds ~12 % (batch.py `REVIEW`).
* **Look** (`gl.py`): flat-shaded low poly, sun + hemisphere light, two stable shadow maps with PCF (Part 14), fog into a dark teal
  gradient, procedural glowing grid floor, HDR + bloom, vignette, fade (no flash). Cutaway = clip plane (back faces
  get the darker inner color). X-ray = translucent shell parts with a rim. Particles = small octahedra;
  smoke = translucent puff spheres. Labels = screen-space textured pills made with Pillow (`labels.py`).
* **Shapes** (`mesh.py`): box, cylinder, cone, lathe, icosphere, torus, capsule, tube, extrude, roof, gear,
  plane, arrow, bolt; `Part(name, geo, color, emissive, opacity, shell, pivot, axis, kind)`, `Model(parts,
  anchors, paths)`.
* **Asset library** (`assets.py` + `assets_more.py` + `machines.py` + `kit.py`, ~200 objects + 19 recipes): `@asset(name, about, tags, aliases)` functions
  with parameters (size, color, level…). `resolve()` maps any name the AI uses (aliases, plurals, last word,
  difflib) and falls back to `crate`. `catalog()` is what the planner AI sees. Part kinds the world animates:
  `liquid` (fill/drain), `crust`, `blade` (spin), `wheel` (rolls when moving), `piston` and `rocker` (while
  spinning), `flame` (always flickers), `light` (light_on). Aliases must be concrete nouns (the offline planner
  turns every alias it finds in the text into an object: no "time", "data", "no").
* **World** (`scene.py`): ONE continuous world per video. Areas laid out along +x, the micro world at z=−90.
  Everything is a pure function of time T (so resume and single-shot renders work). Events: persistent
  (appear, disappear, grow, move, spin, fill, drain, light_on/off, float, show_part, hide_part) and shot-only
  (flow, bubbles, smoke, sparks, glow, alarm, shake, cutaway, xray); groups stagger; `at` = a spoken word,
  a fraction 0-1, or seconds. Cameras: orbit, push_in, pull_out, reveal, fly_over, top_down, close_up,
  low_angle, follow, cutaway, zoom_into, static; distance fits the object; eased flights with a lift between
  shots; a fade instead of a flight into/out of the micro world or after zoom_into; shell objects that block
  the view turn x-ray automatically.
* **World presets (phase 5 B, `world/presets.py`):** 19 places (studio, farm, city, house_interior, factory, lab,
  hospital, space, planet_surface, ocean, body, desert, forest, snow, ancient, battlefield, highway, school, office).
  Each sets the renderer colours (`style_of`: background, horizon, floor, grid or none = black lines, sky, sun), the
  ground (`base`, None = space), pad colour, props, people (`[]` = none), fence, lamps, `air` particles (stars, snow,
  bubbles, dust, cells; never within 45 % of the camera distance of the lens) and `fog`. `natural=True` = open ground
  (sea floor, sand, flesh): no pads, ground plate, roads or pipe stands, the floor colour IS the ground. The plan has
  `"preset"`; without it `presets.guess` counts keyword hits (plurals too) in the title + lines (most hits wins).
* **Object builder (phase 5 B, `world/builder.py`):** objects as JSON recipes of basic shapes (box, cylinder, cone,
  sphere, capsule, torus, wedge, tube, extrude; kinds, pivots, shell, opacity, ports, paths). `model_from_recipe`
  checks and builds (clamps sizes, refuses > 120 m, stands it on the ground), `register` adds it to the library.
  Built-in recipes: `world/recipes/*.json` (loaded when `assets` is imported). `planner.make_plan` calls
  `builder.ensure_objects`: unknown assets are built from the mechanism kit when it knows the kind of machine,
  else the closest asset is used (Claude designs new ones with the `design-object` skill). Objects with a `flow` path (blood vessel,
  intestine) carry flows without a `to`. A see-through surface is a `shell` part, so it is left out when it blocks.
* **Formats (phase 5 B, `storyforge/formats.py`):** how_it_works, what_if, how_made, history, top_list, story
  (`EpisodeOptions.video_format`, "auto" = `formats.detect(title)`). Each has script rules (sent to the writer),
  captions (`keywords` or `words` = one big word, red accents), ending (`overview` or `card` = "Part X") and a music
  mood. People have `mood` (neutral, happy, sad, angry, surprised, scared).
* **Machines (round 6, `world/machines.py`, `world/motion.py`):** real working parts at real size. A part's
  `motion` (dict or list): spin, slide (pistons, exact crank+rod motion with `len`), rod (connecting rods), valve
  (cam timing), swing, pulse (sparks), chamber (the gas above a piston: squeezed, coloured by stroke), open (doors,
  lids, flappers; `drive: open` for levers; `drive: walk` for legs and arms, `drive: life` for a tail or wings
  that always move; `drive: beat` for a one-way valve; spin `"upright": true` for a pedal that orbits and stays
  level), beat (a heart chamber squeezes and refills), lift (elevator car, negative = counterweight), stretch (ropes: the
  pivot end stays), level (a float on a named liquid). States: `spin` runs, `lift` (to 0-1), `open`/`close`,
  fill/drain/glow/alarm on one part (`toilet1.tank_water`). `car_engine` (inline 4, 0.6 m), `car` (4.5 m, engine
  bay anchor), `elevator` (4-floor building, shaft, car, counterweight, ropes, sheave, motor, governor), `counter`,
  `balance_scale`; built-in recipes `piston_pump` (the design example), `fridge`, `toilet`. Part `material`
  (metal, paint, glass, plastic, rubber, ceramic, water) = specular highlight + sky reflection (`u_shine`).
  A cutaway (and `xray`) cuts only the SHELL; the works inside stay whole. Objects with `"mount": "car1.engine_bay"`
  sit at another object's anchor (and ride along); never grounded. Flows can follow a model `path` ("intake",
  "loop") with `color2` (hot → cold) and draw glowing arrows along the way; particle size follows the machine size.
* **Camera on a part:** `camera.target = "lift1.car"` frames that part where it is NOW (a follow shot rides the
  rising car); exact part names win over prefixes (`governor` ≠ `governor_rope`), long thin parts (ropes) are
  cropped to the load end, the machine's own walls/panels between the camera and the part are left out, labels
  point at their part (`World.label_point`), alarms on a huge machine only colour the part in the picture.
* **Settings (round 6, `world/settings.py`):** per area: studio (dark grid + a turntable under one machine),
  kitchen, bathroom, garage, street, living_room, office, lab, factory, outdoors, desk; farm/site/town = the old
  pads with props. Rooms are open dollhouse corners (floor, back + left wall, furniture) sized and placed from the
  machine's box, walls don't cast shadows; guessed from object names (×3) + the shot words.
* **Real size:** `assets.REAL_SIZE` (objects drawn far from life size: bottle, phone, coin…) → `plan.validate` sets
  the scale (kept within 0.6-1.6× real); not in micro areas, symbols, the body or space worlds.
* **Framing:** a normal shot puts the subject's box at 68 % of the width (`W_DIV`), at most 92 % of the safe
  height (`H_DIV`).
* **Moves:** `move` takes `"y"` (dive, climb a ramp, rise); a group keeps its formation (offsets from its first
  member). Liquid parts fill/drain from their own bottom (a ballast tank high in a hull drains in place).
* **Keyword captions** (`captions.keyword_header/keyword_events`): top of the screen, one at a time, colored
  by kind: problem red, part orange, number white, info teal.
* **Framing (phase 4):** every shot is framed from the box of what the line talks about (`World.focus_ids`: the
  camera target + nearby action/label targets, only if the subject stays big; groups use their 3 members closest to
  the middle; boxes use `solid_bounds`, so thin chains/cables don't count). `World.fit` solves the distance so the box
  fills `FILL` (0.78) of the SAFE AREA (top 15 % captions, bottom 20 % app buttons) and shifts the camera so it sits
  in its middle. Moves only change angle/elevation and a distance factor k around that fit: every shot moves.
  Wide, low subjects in a tall frame get el ≥ 36. The first shot is never a wide move (`plan.WIDE_MOVES` → close_up).
* **Set dressing** (`world/decor.py`): every area gets a pad (dirt/concrete/grass), props on its edges (hay, buckets,
  barrels, crates, cars), people, a fence or railing, lamp posts (warm point lights, max 4 per frame), stands under
  low pipes; the micro world gets a muddy floor and floating food bits. Env instances are `_env*` ids, not in the plan.
* **Models:** blocky cows (patches, ears, pink muzzle and udder, tail), original blocky people (face, hair/hat),
  steel-frame barn (trusses, stalls, feed rail, lamps, x-ray when it blocks), tractor with glass cab, banded white
  tank with walkway, banded digester, blue genset, bigger houses. `assets._merge_static` merges plain parts of the
  same look into one mesh (cow 40 → 6 draws); `frame()` skips objects outside the view.
* **Ending:** explainers end on `END_OVERVIEW` (3.6 s): fly up to an overview of the whole system working (flows and
  sparks keep running), then back down to shot 1's camera so the video loops. "Part X" end cards are opt-in (story).
  The overview skips places seen only in the past (archive look), and the A or B question stays to the last frame.
* **🧐 Self-review** (`Pipeline.self_review` + `review.py`, after the render): every shot is scored 0-10 on words
  (sync, a prop the line names is seen: `checker.prop_problems`), subject (framing, empty, dark), text (labels),
  interest (moves, something works) and clean (logic, clipping) from the 3D world and its real frame; a shot under
  7 is fixed by `checker.fix_local` and only fixed clips are rendered again (2 rounds). `export/review.md` (copied
  to `plans/<slug>/review.md` by `make.py`, Claude's notes under "## Claude's look" kept) and `export/review_*.jpg` (1 fps, the words under each frame; local only).
* **Things work (phase 5 A, `world/logic.py`):** ports are model anchors (inlet, outlet, gas_out, wire, power…).
  Objects with `"from": "tank1.outlet", "to": "dig1.inlet"` are routed (pipes: out of the port, down to stand height,
  right-angle bends, into the other port, on `pipe_stand`s; cables hang between ends); flows follow the route.
  Loose pipes are auto-connected to the nearest ports; floating objects are grounded (only gas, sky, micro and
  space things float); `arrival_clamps` start lights/machines when the flow arrives. Assemblies: a moving scraper
  gets a rail + chain + motor; the tractor has a front bucket with a `load` part. Blades (`blade` anchor) push
  `PUSHABLE` piles (`push_links`/`pushed_state`) and piles drop into pits/tanks they reach. Composition: props in
  front of the subject and shell parts in the way are LEFT OUT (no x-ray ghosts); thin posts/beams over the subject
  too. One ground plate under the whole site + gravel roads between areas. Animals/people are filmed from the side
  (el ≤ 20). `checker.logic_problems` (open pipe, tool not touching, subject blocked) runs in the QC and the review.
* **Frozen layout:** after planning, each area's x/z is written into the plan (`scene.freeze_layout`), so a fix
  (bigger tank) never moves other areas. `Pipeline.scene_fp` covers only `plan.relevant_objects(plan, i)` (the
  areas shot i and the shot before look at + what its actions/labels name), so a fix re-renders only the shots
  that show it.
* **🔍 Quality check** (`world/checker.py`, `Pipeline.quality_check`, before the render): small stills, local
  checks (subject in frame and ≥22% of it, camera not inside a solid object or under the floor, labels on screen
  and apart, frame not empty) fixed by camera/label changes (`checker.py`). Saved as state "qc", so resume skips it.
* **Real-looking parts (launch phase 3):** `quality.plain_part` (one lump, hidden pieces ignored) → `detail_plain`
  (collars + bolts on plain key parts, in `assets.build`); `plan.validate` turns a hero on a plain part into a
  close_up. Hero cuts: pieces the plane barely cuts are drawn whole (kept > 80 %) or left out (< 20 %); overlapping
  cut faces are layered by volume (`_cap_layer`). Effects for styled flows: waves (growing ring fronts), arc
  (flickering jagged bolt), heat (wavy rising shimmer), air and water streaks (`World.effects`, `EFFECT_COLORS`).
* **Time of day everywhere:** `area.time` (or the plan's `time`, or night/sunset words) → `presets.at_time` dims a
  light look, tints it, sets `night` (lit windows, brighter small lights) and `World.frame` adds a warm work light on
  the subject. Studio looks never change. `material: "facade"` = shader windows on a wall (`Draw.windows`).
* **Brightness check:** `checker.dark_problems` (dark frame, black background, dark after a bright shot) in the
  self-review; dark looks (`checker.dark_style`: near-black sky or night) are left alone. Fix: camera out and up, the
  place's own look.
* **Picture follows the words (launch phase 4):** `plan.named_at` finds the word naming a part (plurals, the last
  word of a long name); `plan.sync_words` sets missing `at`s and `camera.then` (a second part of the same machine);
  `_cam_spec` stores (time, box) and `_cam_path` blends the framing box over 0.6 s from 0.1 s before the word (in a
  follow shot the second box is where that part is now, `World.then_box`). After the glide, the machine's walls in
  front of the second part are glass (`_shot_vis`) and the checks judge the second part. `checker.sync_problems`
  (SYNC_LAG 0.5 s) runs in `checker.check` (the pre-render quality check); a part counts as seen when a piece of it
  fills 3 % of the frame (`checker.piece_seen`).
