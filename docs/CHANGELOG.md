# StoryForge changelog

## Improvement loops 3 to 7 (Dec 2026)

* 20 new objects (3D printer, honeybee, dam, thundercloud, helicopter, eye, locomotive, tornado, eclipse, zipper,
  sailboat, watch, ear, geyser, hovercraft, flower, vacuum cleaner, kidney, oak tree, Mars rover) and their plans.
* System fixes per loop, with scores and what is still open: `docs/LOOP_LOG.md` (loops 3 to 7).

## Improvement loop 2 (Dec 2026)

* **Objects.** A real multi-stage rocket (5 booster engines, tanks of fuel and liquid oxygen, pumps, grid fins,
  legs, an upper stage with a vacuum bell, a fairing in two halves around a satellite with solar panels) that
  stands on its engines, drops its booster and opens its fairing; a car disc brake from pedal to wheel (booster,
  master cylinder and reservoir, brake line, red caliper, pads, a vented disc, an alloy wheel with spokes).
  Lathe shapes may be a part of a turn (`"arc": 180`, a fairing half). A rocket's flame never lifts it off the pad.
* **Space.** The space look has stars; a flame flickers from its wide end (the nozzle), so it never drifts off.
* **Cutaways.** Only small pieces ON a casing are cut with it (trees on a volcano); a wheel beside a caliper or a
  booster bolted to a master cylinder stays whole (they fell apart into black chunks). A shot that asks for a
  cutaway keeps its casing open (a kept cut closed for "the outside of the master cylinder"). An inner case (a
  gearbox in a nacelle) keeps the outer casing open; rotor blades in the way of the lens turn see-through.
* **Camera.** A macro also finds the clear side (a hot brake disc was filmed through the wheel spokes, which now
  count as the whole disc they sweep); a close camera may go round to any side in a room (it never reaches the
  walls). A flat disc is no longer taken for a rope (its macro framed a 1.3 m strip). A part the shot glides to or
  labels stays solid for the whole shot (a booster was glass). Labels hand over with no overlap.
* **Light.** On a dark backdrop (macro, space, night) the edge light is stronger: a black tyre keeps its outline.
* **Body.** A real J-shaped stomach (fundus, body, antrum, folds inside, a slime lining, acid with churning food,
  both ring muscles, the duodenum, vessels on the outer curve). Recipe tubes may change radius along the path
  (`"radii"`, one per point: a bag that bulges and narrows, a horn, a branch). A liquid in a bag or a flask fills
  under a flat level (squashed, it poked out of the bag). A cutaway of a small thing cuts just past the centre
  (a fixed 2 cm took off a whole food pipe); the pipe or gut attached to the filmed part stays whole (a loop fell
  apart in chunks); the side search ignores the pieces the cut removes.
* **Gates.** Casings get no collars or bolts; one word that names the filmed part too is not a sync error.

## Improvement loop 1 (Dec 2026)

* **Objects.** A volcano is a cut-open block of ground (rock layers, a glowing magma chamber, the vent, a crater,
  lava flows, trees); a wind turbine is a real 61 m machine (tapered hollow tower, nacelle with main shaft,
  gearbox gears, brake, generator coils, wind sensors, a cable down the tower to a transformer). Recipes may say
  `"jitter"` (rugged rock, no cracks) and blades may `"taper"` (turbine and propeller blades narrow to the tip).
* **Effects.** Sparks with nowhere to go are a shower that flies out of the part and falls back under gravity, in
  the colour of a glowing part (lava bombs from a crater); they were dropped from the plan.
* **Gates (no false alarms).** The plan check hears numbers said in words ("ninety", "a thousand", "half a second"
  match the cards 90, 1000, 0.5), a word that names several parts ("blood": blue and red) is right if one of them
  fits, and a rotor's hub is not counted as a blade.
* **Fixes after judging loop 1 (heart, volcano, toaster).** Glow keeps its hue (the tonemap no longer turns hot
  lava and red coils into white bars). Flows on small things are thin (a heart's blood was white sticks) and air or
  water streaks are only drawn inside wide pipes; arrows are less white. See-through ghosts cull their back faces
  (no pink mush of stacked walls). A cutaway also cuts what sits on the outside of the casing (trees on a volcano
  floated in front of the cut), except the part the shot films. Smoke and lava showers scale with big objects.
  New action `tint`: a part slowly changes colour and keeps it (toast browns). A heater told to `glow` turns
  red-orange. The toaster has zigzag wires on mica cards; the heart beats harder (it was too subtle to see).
* **Gate.** `quality.lost_inside`: a key part the same colour as its casing (or pale and see-through) vanishes in a
  cutaway; fixed in the toilet, dishwasher, microwave, elevator and car engine.

## Visuals round: alive motion (Dec 2026)

* **Animation.** Spins never add up: each `spin` eases the machine to its new speed (`scene.spin_angle`), 0 spins it
  down, and the fastest part stays readable (under ~1 turn a second, `READABLE`). Wheels roll by their own radius.
  Drops stretch while falling, land with a squash, hop once and settle; a closing door slams with a tiny rebound;
  things that leave anticipate (`back_in`). Objects that start or stop rock on a damped spring (`_push`: the
  acceleration convolved with a spring, so a frame is still a pure function of T) and liquids slosh and swirl in
  their container (`_wave`, the `u_wave` tilt in the vertex shader).
* **Characters.** People walk with swinging legs and arms (motion drive `walk`: phase from the distance walked, so
  feet never slide) and their lowest foot stays on the ground (`_foot_drop`); animals trot on diagonal pairs
  (`assets._trot`); a fish tail and bird wings move all the time (drive `life`). Bike pedals stay level on the crank
  (spin motion `"upright": true`).
* **Effects.** Air, water, flows in pipes and sparks are tapered comets along their path (`World.fx`, `__streak`),
  never dots or sticks; bubbles are shiny see-through balls that wobble up and grow; heat is a soft warm haze; an
  arc has a glow around its jagged core; braking sparks fly and fall. Smoke and steam are soft round puffs that
  rise, curl and thin out (`soft` draws fade at their edges).
* **Camera.** A subject that walks, drives or falls is followed (`_track`: a smooth average of the last 0.3 s);
  a drop is framed at its landing spot; a moving part (a gripper on a swinging arm) is framed with its whole sweep
  and the framing check measures where the part really is (it filmed the floor under the conveyor). The ending
  never hides part of the system it shows (a beaker's glass vanished in the last seconds). Shots of things far apart
  (a battery 3 m from a small motor) cut instead of flying over empty floor.
* **Scenes and text.** In a street, the road runs under the vehicles (a car stood on the grass beside it). Part
  labels are 15 % bigger (readable on a phone).
* **Objects and pop.** A beating 4-chamber heart (recipe: chambers squeeze with the `beat` motion, one-way valves
  with swing `drive: beat`, vessels, coronary arteries); the old love-heart symbol is `heart_symbol`. A hill is a
  smooth slope with trees and rocks (it was a jagged green lump). A set in the subject's own hue (a red heart in the
  red body world) goes greyer, so the subject pops (`scene.clash`/`apart`). Organic recipes get no metal struts; a
  recipe tube may say `path`; a part the builder must skip is reported, never silently missing; parts may be 1 mm
  thin (a coronary artery was a 1 cm band).
* **Gates.** The shot check looks early and late in each shot too, not only at 60 % (a subject that swings or walks
  out of the picture is caught); a part framed with its whole sweep is judged by that sweep.

## Factory round (Dec 2026)

* **Reliability.** A clip counts only after ffprobe checks it (`.part` file, then rename): a cut-short clip is drawn
  again, never joined into a black video. Helpers die with their parent (`media.popen`, PDEATHSIG); one run per
  episode (`pipeline.lock_folder`). A noexec /tmp moves temp files into the work folder. requirements use ranges that
  install on Python 3.11-3.13. review.md is written after every review round.
* **One command batch** (`python -m storyforge.batch topics.txt --budget <min>`): plans/<slug>/script.txt (+ plan.json,
  + voice.wav|mp3), progress after every step, resume after a stop, the budget picks size and review rounds from a
  learned cost (speed.json). Plans that name an object the library can't build are blocked, never a stand-in crate.
  Own voice (`--own-voice`, or voice.* in the topic folder): no TTS, no pace block. AGENTS.md for other agents.
* **New objects designed, not faked.** Recipes for electric motor, battery, robot arm (joint chains with a pivot per
  motion), ice, submarine (teardrop hull, ballast tanks), power generator, hydraulic jack, vending machine (helix
  spirals), pin tumbler lock, hot air balloon, human lungs. A recipe part that can't be built (unknown shape or CAD
  kind, too many parts, CAD error) is reported by `quality.check` (`builder.DROPPED`), never silently a box. Long
  swept paths keep 240 points (a 6-turn spiral). Body, nature, animal, plant and food objects get no bolts or collars.
* **Scenes.** Objects that cut into each other are pushed apart (`logic.separate`); floaters ride on the water and
  fish swim in it (`logic.on_water`, a lake with a sloped bank and a pool); small things stand ON a floor slab, not in
  it (`logic.on_floor`); a person or prop that would hog the foreground of a shot it isn't needed in is left out; the
  camera stays under a ceiling, and a thing hung from it (a ceiling fan) is filmed from below, looking up; a moving `to` with 3 numbers is x, y, z (a sub dives) and starts high enough.
  Small things (a key, a lock) are filmed close: the camera floor, the part box and the eye height scale with the
  subject (`scene.min_eye`), and the ending frames them even on a table.
* **Motion.** A machine spins up over 0.6 s (`scene.spun`), a door swings a touch past open and settles
  (`scene.settle`); a part that travels (a key sliding in) needs no strut. Air and water streaks scale with the path
  (a windpipe gets small streaks). Pale glowing parts glow warm, not white.
* **Checks.** "jack" in a hook names the hydraulic_jack; "kid/children" mean child (a smaller person); a hero shot on a
  plain part or a shaft becomes a close-up; the shot checker's floor rule follows the subject's size.

## Director pass (Dec 2026)

* **Part 0, videos stay out of git.** Videos and thumbnails are sent in the chat (`SendUserFile`), never committed,
  pushed or uploaded as a release. The commit hook blocks MP4s, thumbnails, contact sheets, a push to `videos` and
  release uploads. `tools/upload_video.py` is gone. Work from `main`, one feature branch per task.
* **Part 1, captions people can read.** 2-4 words per caption, the spoken word turns yellow (a colour, never a box),
  letters 6.5 % of the frame height (libass draws smaller than the font size: `captions.ass_size`), thick outline,
  lower middle inside the safe zone. Layout zones (`captions.ZONES`) for keyword, HUD, subtitle and app buttons.
  Farsi: Vazirmatn bold, RTL, numbers and Latin stay left to right. Keywords and labels are never cut (drawn smaller).
* **Part 2, a calm pace and a clean voice.** Pace is measured from word times (150-170 wpm); a fast voice is slowed
  down, above 185 wpm the render stops. bm_fable is the English default. Speech text is normalized (numbers, years,
  units, "A or B"); captions keep the written words. Every clip is trimmed after the last word with a short fade.
  A Short is 45-60 s.
* **Part 3, every shot shows what is said.** `validate_plan.world_problems`: description words match the part's look
  (copper, black, glass, long tubes, round wheels, "four ropes" counts merged pieces), "floor 30" needs 30 floors,
  counted people and objects exist, a mentioned person is in the world, cards use the script's names and numbers,
  shot 1 films what the hook asks about (a hook about "the back" films it from behind), the first shot of a machine
  is not a hero or macro. In the render, a cutaway or x-ray on a machine's first shot waits 1.5 s (`ESTABLISH`), and
  a macro shot keeps the rest of the machine as a faint outline behind the filmed part (`World._macro_ghosts`, once
  per shot). Elevators go up to 40 floors.
* **Part 4, variety, endings and big moments.** `plan.vary_framing`: at most 2 similar framings in a row and no
  framing more than 3 times (orbit/cutaway, push/zoom, close/hero/macro… are families); the hook shot is never
  changed. The last shot never stands still and its machine runs. Every shot turns at least 1° a second
  (`MIN_TURN`): no still picture longer than 3 s. Big moments (`BIG_HIT`: snap, clamp, shake) play in slow motion
  (`slowmo`), jolt the camera, and flash the HUD red. A cut still open when the next shot cuts the same machine stays
  open, and a cut closes softly (0.6 s) instead of vanishing: it never closes and reopens inside a shot.
* **Part 5, objects look real.** Fridge: a freezer door and a fridge door with handles, the black dome compressor
  (base plate, rubber feet, terminal box) in a notch at the lower back so the fridge stands flat to the wall, copper
  pipes, food with real shapes (apples with stems, a gable-top milk carton, a bottle with a neck, a carrot) resting on
  its shelves (`quality.resting_problems`). Elevator: the governor is a grooved wheel with flyweights on a mount, the
  safety brakes clamp each rail with two jaws. Skyscrapers have windows on all four sides. A plate (a door, a panel)
  is never "plain" (no collars on doors). A dark part filmed alone gets a light studio and a strong work light (never
  a black silhouette). Water is 104.5°, H2S 92°. A spin on a thing with no moving parts turns the whole thing (a
  molecule flips back and forth). Micro worlds take their look from their substance (`presets.micro_look`: water,
  air, blood, crystals, food); only food gets the muddy floor and floating bits; a micro shot leaves out the groups
  its line does not name. A person the line mentions must be on screen (`checker.people_problems`). Models stand on
  their floor with zero gap. Doors open only as far as they are free (`World._door_room`). Lit windows do not glow
  within 3-9 m of the lens. `tools/asset_qa.py --only elevator.governor` renders one key part alone (local only).
* **Part 6, effects and layout tell the truth.** Flow dots never bulge out of the tube they run in: their size is
  capped by the tube's radius (`World._pipe_radius`: rays from the path out to the machine's surface). A recipe lifted
  onto the floor lifts its kit paths and ports too (the turbine's flow ran along the bottom of its case). Counters
  count while the shot's machine works (from its first working action, not from the cut), and their peak number must
  be said in the script (`validate_plan`). Every overlay has its own band (`captions.ZONES`): counters top left of
  the HUD band, the timer top right with the map under it, stat cards and the A/B answers in the caption band (the
  captions hide under them, never over the app buttons), the A/B question at the top of the HUD band (counters, timer
  and map fade out for it). A stat card in the last shot comes before the question. Tests check no overlay overlaps
  another in tall and wide frames, labels stay 12 % from every edge and hand over as each part is said.
* **Part 7, history beats.** A line with a year ("In 1854, …", "در سال ۱۸۵۴", `beats.history_year`; "1000 watts" is
  no year) is a history beat: `plan.validate` gives it a date card (the captions hide under it), the warm faded
  `archive` look (a hard cut into the past and back) and drops its map. `validate_plan` asks for a low poly person
  doing the key action on a simple stage (`setting: "stage"`) and at most 11 words (about 4 s); the doctor flags a
  longer history line while the script is written.
* **Part 8, self review.** `review.py` scores every shot 0-10 on five things (matches the words, subject clear and
  big, readable text, interesting, no artifacts) from the existing checks and the real frame; shots under 7 are fixed
  and rendered again, 2 rounds at most (a shot that stands still gets a push in). `review.md` (scores first → final,
  what each round changed) is saved next to the plan; Claude's own notes in it are kept. 1 fps sheets with the words
  said under each frame (`review_*.jpg`) stay local. The review judges the video's real shape (it judged 16:9
  videos in a 9:16 frame before).
* **Part 9, what the proof videos showed.** A thing the line names (the candy bar, the manure) is framed with the
  subject when it is near (`World.named_props` in `focus_ids`); if it is still not seen, `checker.prop_problems`
  moves the camera back, and never closer in the same fix (the two cancelled out, so a shot was fixed and drawn again
  on every run). A Farsi hook about the back (پشت) is filmed from behind or through an x-ray of the machine; the
  doctor reads Farsi words with a suffix (جوابش). Copies of a molecule
  never overlap (layout spacing at least one copy wide). The ending overview skips places seen only in the past
  (archive-look shots). A macro shot in a micro world keeps the micro world's own backdrop (never black). The A or B
  question stays to the last frame of the ending, and a caption hides when a card comes in while it is still up.
  The plate-vs-soup video found "two and a half billion" said but "2.5" on the card: number words with "and a half"
  now count as said. A building wall near the lens keeps its windows dark (lit windows fade in from 10 to 20 m): the
  Tower 9 close-ups showed giant glowing slabs. The thumbnail is the shot whose line shares the most words with the
  title. A named part counts as seen when a real piece of it fills 3 % of the frame (`checker.piece_seen`): a long
  rope whose middle was off screen pulled the camera off the Otis car, and a car a few pixels big in a city shot
  passed. "Aimed at the subject again" also drops the glide that lost it (3 review rounds changed nothing). A rider
  inside a car is seen only when the camera goes to them (the car's walls hid "one passenger"). A follow shot keeps
  following when it glides to a second part, framed where that part is now (`World.then_box`: the passenger rides
  up, the motor stays; the shot was turned into a still close-up that lost the car, 2 s of black). After a glide,
  the filmed machine's walls in front of the second part are glass, moving parts (a car riding up) are tested where
  they are, not at rest, and the checks judge the part the camera went to (they judged the first part, so the review
  "fixed" good shots 3 rounds in a row). A cut-off subject is never moved closer in the same fix. RENDER_VERSION
  3d-29.

## Launch upgrade (Dec 2026)

* **Phase 2, no Gemini, no Colab.** Every Gemini call, key, setting, package, retry and "add a free GEMINI_API_KEY"
  hint is deleted (`llm.py`, the vision checks, `fixer.py`, the AI object designer). The Colab and Kaggle notebooks,
  Drive saving, the Gradio app (`ui/`), `forms.py`, `install.py`, `gpu.py` and `videos.py` are gone too. Claude
  writes the script, plan, review, titles, descriptions and hashtags in the session (`plans/<slug>/`); the engine
  reads them (`python -m storyforge.make --script … --plan …`). Downloads come only from GitHub releases
  (`storyforge/models.py`: Kokoro ONNX, Piper fa_IR amir via sherpa-onnx; `tools/fetch_assets.py`: CC0 packs) into
  `cache/`. Kokoro gives exact word times from its own phoneme durations. Shots render in parallel helper processes,
  one per core (`world/render_worker.py`). New: `tools/setup_env.sh`, `tools/dump_catalog.py` (docs/CATALOG.md),
  `storyforge/validate_plan.py`.

* **Phase 3, parts and pictures look real.** `quality.plain_part` finds key parts that are one plain lump (a box,
  a can) and `quality.detail_plain` gives them collars and bolts; the kit has a real `magnetron` (copper anode,
  cooling fins, magnets, antenna dome), `transformer` (laminated core, copper coils), `poppet_valve`, `motor` and
  `light`. A hero shot on a plain part becomes a close_up (its cut would show nothing). Cut faces of overlapping
  pieces get a polygon-offset layer by size (`scene._cap_layer`: no moiré); pieces the hero plane barely touches are
  shown whole or left out (no slivers); only parts no bigger than the hero part are ghosted (no haze). Flows with a
  `style` (waves, arc, heat, air, water; guessed from the path name) are drawn as real effects (`World.effects`).
  Dense blade rows (≥24) are short blades on a big drum; a hero on a multi-stage rotor films all stages. Places
  follow the time of day (`presets.at_time`): rooms at night are dim, lamps and small lights glow, and a warm work
  light sits on the subject. New `facade` material: building walls get shader windows (lit at night); the elevator's
  building has real walls that the cutaway opens. Room walls get flat detail (trim, socket, a picture).
  `checker.dark_problems` finds dark frames, black holes and drops into darkness after a bright shot, and the
  self-review fixes them. Tall thin subjects use nearly the full height of a 16:9 frame (`scene.safe_band`).
  Labels are a little bigger in 16:9. RENDER_VERSION 3d-16-launch.

* **Phase 4, the picture matches the words.** Kokoro gives exact word times; other voices are timed clause by
  clause (Phase 5) and your own recording is split at its real pauses (`align.pauses`). `plan.sync_words` starts
  every label, action and keyword without an `at` on the word that names it, and a camera on one part glides to a
  second named part on its word (`camera.then`, `World._cam_path`). `checker.sync_problems` checks on the real
  timing that every named key part is on screen 0.5 s after its word; the quality check fixes it (a glide, or a
  hero shot that becomes a close_up).

* **Phase 5, a human voice.** Lines are spoken clause by clause (`tts.clauses`): short pauses after commas,
  longer after full stops, a beat after questions and before big facts or reveals, numbers 8 % slower; every
  clause at the same loudness with soft edges and a quiet room tone (`tts._level`, `tts.room_tone`). Voices
  compared on the same 3 lines (docs/VOICES.md): am_fenrir stays the default, bm_fable for documentaries.
  Pocket TTS and Chatterbox need Hugging Face weights (blocked) and PyTorch: not used. `make.py --lang --voice`.

* **Phase 6, scripts people finish.** docs/SCRIPT_GUIDE.md: 7 rules (a question hook in 2 s, the second
  sentence keeps the promise, a story not a list, one analogy, a "wait, what?" moment halfway, short spoken
  sentences, payoff + one comment question), the 3-hooks process and a bad vs good example of the same topic.
  `doctor.guide_score` scores each rule 0-10; `python -m storyforge.doctor script.txt` fails under 7.

* **Phase 7, viral overlays.** Top-level plan fields (`plan._viral`): `hud` (≤ 2 live counters: speed, pressure,
  temperature, volts, money, time; one value per scene, counting smoothly from the last shot's value), `countdown`
  (a TIME LEFT timer from a scene, red in the last 10 s) and `choice` (an A or B question on the last shot, "comment
  A or B"). Drawn by `World.hud_labels` with `LabelMaker.panel` cards (Farsi words for the fixed text); counters fade
  out when the question comes in; part labels are pushed out from under any card. Series parts: `make --end-card`
  ("PART N+1", any format) and `--final` ("THE END"); `doctor --series` asks for a cliffhanger as the last line.
  RENDER_VERSION 3d-18-viral.

* **Phase 8, skills.** `/make-video <topic>` (`.claude/skills/make-video`): setup, script + doctor score, plan +
  validate, a 480p preview, look at the contact sheet and fix (2 rounds), the 1080p final, meta.json (title,
  description, hashtags for YouTube, TikTok, Instagram, Facebook, Snapchat, thumbnail), commit `plans/<slug>/`,
  upload. `/make-batch <n> <theme>`. `tools/upload_video.py`: a GitHub Release `video-<slug>` with the MP4 and
  thumbnail, else the orphan branch `videos` (never a code branch).

* **Phase 9, proof videos** (docs/proof/launch/). Fixes found by watching them, all in the system: a wide shot of
  a whole machine with a flow is filmed from the side where the flow shows (`World._flow_part`, like a labelled
  part); effect lines (waves, arcs, heat, streaks) stay about 2 pixels thick in wide shots (they vanished); steam
  from a part is sized to that part (no giant puffs over a bowl); a hero shot leaves out its kit's long bracket or
  frame (> 2.2 × the part); counters count in whole numbers when the plan's values are whole; thumbnails carry no
  live counters (the EP badge sat on them); Latin text in a Farsi video (4 °C, 2.5 BILLION) stays left to right
  (`publish.shape_text`); the script doctor knows Farsi words. Releases are refused for cloud sessions (HTTP 403):
  `upload_video.py` falls back to the `videos` branch. RENDER_VERSION 3d-20-proof.

* **Phase 10, audit.** A plan with `"hud": {"values": 5}` crashed `plan.validate` (it never may): bad values now
  drop the counter with a fix note; a countdown given as `"30"` counts, a bad one is reported, not dropped
  silently. Uploading the same file again no longer fails ("nothing to commit"). `make --voice` checks the voice
  before the series remembers it (a typo used to stick for every later video; a name without `engine:` was
  ignored silently). README: clone with `--single-branch` (the `videos` branch holds every MP4).

## Before the launch upgrade

Round notes moved here from CLAUDE.md (launch upgrade, Dec 2026). They describe how things were built and
what was tested at the time; some names (Gemini, Colab, Drive, the Gradio app) are gone since the launch upgrade.

## Main flow: topic or script → one click → finished video

1. **Topic → script** (`script.write_from_topic`): the free Gemini key writes a script with the retention rules
   (shocking first line ≤10 words, something new every 5 s, specific numbers, satisfying payoff, cliffhanger).
   Or the owner pastes a script: `[TITLE]`, `[STYLE]` (optional), `[SCENE] what we see`, `NARRATOR: line`,
   `[CHAPTER] name` (optional). Several scripts (or topics) separated by `=====` = batch mode.
2. **Scene plan** (`world/planner.py`), in TWO steps: (a) `visual_ideas`: Gemini says per line what the viewer
   must SEE (subject, machine part, setting, number visual, inside or not), (b) `ai_plan` turns lines + ideas into
   a strict JSON plan (areas with a `setting`, objects with asset + params, per shot: camera (target can be
   `obj.part`), actions, labels, keywords). `builder.ensure_objects` designs missing machines with their working
   parts. `plan.literal_problems` rejects shots whose camera subject is not the idea's subject: one AI retry
   with the reasons (`_second_try`), then `fix_literal` aims the camera at the matching object/part locally.
   `world/plan.py` validates it and auto-fixes everything (closest asset name, missing targets, number clamps,
   real size, flows without a target, auto cutaway of machines, one shot per script scene, keywords ≤4 words,
   ≤4 labels) and lists the fixes. `plan.md` shows it in plain words. No AI → `offline_plan` (finds known objects
   and machine parts in the words, runs/lifts/opens machines by their motions). The cow demo script → the
   hand-made example plan. The planner sees `examples.MACHINE_EXAMPLE_PLAN` as its example.
3. **Voice** (made in a thread at the same time as the plan): Kokoro am_fenrir at 1.0x (stories 1.1x); word timings;
   `[PAUSE]` = 0.75 s of silence.
4. **Timeline** (`Pipeline.timeline`): every shot lasts exactly its voice line + a breath (3D formats 0.5 s, min 3 s;
   stories 0.22 s), whole frames.
5. **3D render** (`world/video.py`): one clip per shot, encoded ONCE at final quality with the keyword
   captions burned in (NVENC or x264 `stitchable=1`), saved to Drive with a fingerprint (resume).
6. Music + sound design → clips joined with `-c copy` + audio → thumbnail (a still of the best shot),
   title, description, hashtags, chapters (long) → ⏱ timing report.

* **Short** = vertical 9:16, 1080×1920, 30 s - 3 min (How it works 80 s, documentary ~150 s by default), 150 words a
  minute. **Long** = 8-10 min (~1300-1500 words), 16:9, 1920×1080, YouTube chapters in the description.
* **Script doctor** (`doctor.py`, `beats.py`): instant offline score + weak lines; "✨ Improve" via the LLM chain
  keeps [TITLE]/[STYLE]/[SCENE] and speaker names; old vs new side by side, the user picks.
* **Speed target:** a 60 s Short in under 5 min on a T4. Every video ends with a ⏱ timing report and logs
  minutes and units in `StoryForge/usage_videos.json`.


## Architecture

| Step | Main | Fallbacks (automatic) |
|---|---|---|
| Script, scene plan, Farsi, titles | Gemini Flash (free key; `strong=True`: 3 retries, waits 5/15/30 s, "Gemini busy, retrying…") | Gemini Flash-Lite → Groq → OpenRouter `:free` (optional keys) → built-in planner (plans) / "Gemini is busy, try again" (scripts with a key) / template (no key). No Pollinations, no local LLM for scripts or plans |
| 3D render | moderngl on the GPU (EGL) | moderngl on the CPU (Mesa llvmpipe, 2/3 size + upscale) |
| English voice | Kokoro (GPU/CPU) | Kokoro ONNX (same voices, CPU, from GitHub) → Edge TTS → Piper → espeak-ng |
| Farsi voice | Own recording or Edge TTS fa-IR (warn: no commercial grant) | Piper fa_IR |
| Word timing | Kokoro / Edge word timestamps; own voice: CTC forced alignment | Proportional timing by word length |
| Captions | ASS keyword captions, libass `shaping=complex`, Vazirmatn for Farsi | n/a |
| Music + SFX | Generated beds ("explainer" by default) + short soft one-shot SFX (whoosh, snap, clamp, thud; `full` adds hum, pour, zap…), never looped, ≤ 2 s, lowpassed | User library on Drive with `licenses.csv`; Freesound CC0 (optional key) |
| Render | FFmpeg (NVENC if available, else libx264), 30 fps, −14 LUFS, true peak ≤ −1.5 dB | n/a |

### Colab specifics
* Drive mounted at `/content/drive`. Everything lives in `MyDrive/StoryForge/`.
* No big model downloads. Small models (Kokoro, Kokoro ONNX ~350 MB, aligners, Piper voices, fonts) are kept
  on Drive as real files.
* Colab RAM is ~12 GB: one model at a time on the GPU.
* The web app is served through Colab's own port link (no outside tunnel). Optional public Gradio link.
* Kaggle backup: storage in `/kaggle/working/StoryForge`, keys from Kaggle Secrets, public Gradio link.

## Folder layout on Drive

```
MyDrive/StoryForge/
  models/                     small model cache (real files, no symlinks)
  library/music/<mood>/       user's own music, with licenses.csv
  library/sfx/
  series/<series_slug>/
    series.json               voices, episodes (shared by all episodes)
    episodes/ep01/
      state.json              finished steps + fingerprints, so a reconnect resumes
      script.json, script.md
      plan.json, plan.md      the 3D scene plan
      audio/en/s01.wav, s01.json (word times), timeline.json
      stills/s01_9x16.jpg     one still per shot
      render/s01_9x16_en.mp4  the shot clips (final quality, captions burned in)
      export/<slug>_ep01_en_9x16.mp4, thumbnail, metadata.md, metadata.json
```


## Status

- [x] Kept from the picture version: config, project/state, messages, net, LLM chain, script doctor,
      Kokoro + backups, word timing, sound design, captions (Farsi), export/publish, batch, resume, timing report
- [x] Pivot phase 1: 3D engine (moderngl), asset library v1 (28 objects), plan schema + validator, AI/offline
      planner, World (events, cameras, labels, cutaway, x-ray, micro world), keyword captions, mechanical SFX,
      Kokoro ONNX backup, new 4-step UI, notebooks, docs; cow poop Short rendered end to end on CPU
- [x] Phase 2: asset library 126 objects (piston/rocker/flame kinds), long videos planned in parts with one
      shared world, frozen area layout + per-shot fingerprints, 🔧 fix one shot (AI + rules, app + backup form),
      🔍 quality check (local + Gemini vision), see-through liquids drawn correctly
- [x] Round 6 (How it works first): T4 crash (`in_nrm`) fixed (only bind inputs a shader has), flows need a target,
      auto series per format + files named by title, vision QC with real errors; two-step planner (visual ideas →
      plan) + literal check + one AI retry; machines with real working parts (engine, elevator, car, fridge, toilet,
      piston pump), motion system, settings per area, real size, camera on a part, numbers as visuals, fact-safe
      scripts, machine tours for the no-AI script; How it works is the default format. Test loop: 4 topics × 3 loops
      (elevator, car engine, fridge, toilet), all rendered end to end on CPU with the Kokoro ONNX voice
- [x] Phase 5 C (UI): job buttons go purple "Working…" (spinner, disabled) → green ✅ Done / red ❌ Failed (ticker,
      `JOB_BUTTONS`, `job.button`); quick buttons use `sync_click`. Always-visible panel: friendly step ("Rendering
      shot 4 of 13"), bar + %, time passed + left, live checklist ⏳🔄✅❌⏭️, last 10 clean log lines, red error box
      with what to do; full log in an accordion; badges (GPU, Gemini, HF, Drive, units); toasts from log lines;
      Export shows the video big + download button + Drive path + contact sheet + timing report
- [x] Phase 5 A: ports + routed pipes/cables, assemblies, pushing into pits, grounding, flows switch things on,
      clean composition (no ghosts, no props in front), ground + roads, side views of animals, opaque captions,
      logic check in QC + self-review
- [x] Phase 5 B: 19 world presets (ground, props, people, light, air), object builder (Gemini recipes, saved to
      Drive, 16 built-in recipes), 6 formats (story: blocky characters with moods, one-word captions, Part X card),
      3 new demos (submarine/ocean, sugar/body, pyramids/ancient) rendered end to end on CPU
- [x] Phase 4 visual quality: bounding-box framing in the safe area (+ check: ≥ 30 % of the frame, not cut off, not
      mostly empty), set dressing, better cow/person/barn/tractor/tank/digester/generator/house, point lights,
      crisper shadows, fainter grid, close hook with a "drop", overview ending that loops, bigger captions,
      post-render self-review with a contact sheet
- [x] Phase 3 polish: seamless horizon (fog melts into the exact background colour per pixel), contact shading,
      stronger rim light, gentle colour grade, slow camera drift (global clock), bigger keyword captions with a
      soft outline, "explainer" music bed as the default, more action sounds (rumble for vehicles and shaking,
      steam hiss for smoke, pour for fill/drain, whoosh on cutaways), one loop of each kind per shot

- [x] Round 2 (mega prompt, see "Round 2" below): busy-Gemini chain (no Pollinations, no local LLM for plans), real
      part names + snapping, target length (150 words/min), light studio + sunny outdoor look, hero part cutaways (pink
      cut faces), macro shots, comparison tables, two-layer captions, calm pacing (4-8 s shots, flights, hard cuts only
      for big changes), filmic lighting (ACES, SSAO, soft shadows, DOF, grades, grain), elevator/engine/fridge/toilet
      fixes, StoryForge Videos folder, CLI + cheatsheet + paste plan, 3D Documentary format (miners test)
- [x] Part 14 (see "Part 14" below): no z-fighting or shadow shimmer (coplanar faces resolved, fixed per-shot sun,
      two texel-snapped shadow maps, fixed PCF/SSAO), no flashes or pops (per-shot visibility, slow pulses, brightness
      jump detector), quiet sound (SFX off/subtle/full, nothing loops), build123d skill + CAD parts + bd_warehouse +
      manifold3d cuts, 60 CC0 models, blueprint-first designer with a physical sense check, bevels and smooth round
      parts on every object, things on counters/desks/ceilings, 9 new designs (washer, microwave, jet engine,
      dishwasher, bicycle, toaster, ceiling fan, cordless drill, desk lamp); research: Hunyuan3D (not allowed), TripoSR
- [x] Part 15 (see "Part 15" below): steady frames (shadow boxes fitted to the view, stable SSAO, crossfades, cut faces
      in the part's own darker colour, casings cut open, flights never pass through walls), sound chain (loop crossfades,
      fades, duck → compressor → limiter), quality check of EVERY object + contact sheets, CC0 pack importer (license
      check, trimesh, manifest, LICENSES.md), big city district (day/sunset/night, instanced), fuller rooms, camera
      framing auto-fix, 4 proof videos (docs/proof)

### Round 2 (what changed, how it works)
* **AI chain** (`llm.py`): `providers(strong=True)` = Gemini's newest Flash with 3 retries (waits 5/15/30 s, log
  "⏳ Gemini busy…", `net.request(waits=, on_wait=)`), then 2 Flash-Lite models, then Groq/OpenRouter (only with keys).
  `BUSY["main"]` remembers a busy Gemini: `gemini_busy()` skips vision checks; `all_busy(exc)` makes the planner go
  straight to the built-in planner (no second long wait). Scripts with a key that all fail → `FriendlyError(BUSY_TEXT)`.
  `allow_local` defaults to False everywhere. Pollinations is gone.
* **Length** (`paste.target_seconds/target_words`): `EpisodeOptions.seconds` (0 = format default: How it works 80 s,
  documentary 150 s, long 540 s); 150 words/min at 1.0x; narrator 1.0x (story 1.1x, `paste.narrator_speed`). The
  writer gets a word rule and a too-short reply goes back once with its word count; ≥60 % of the target is kept with a
  warning. `[PAUSE]` = `paste.PAUSE_SECONDS` of silence (`scene_speech`), a trailing one holds the picture. A `[SCENE]`
  under 6 words joins the next (`MIN_SHOT_WORDS`); 3D formats: `TAIL_3D` 0.5 s, `MIN_SCENE_3D` 3 s.
* **Part names** (`assets.part_list/snap_part/part_center`): the catalog shows `[parts: …] [mount/ports: …] [paths: …]`
  with the EXACT names. `plan.validate` snaps unknown mounts/targets (`PART_WORDS` synonyms, singular, shared words,
  difflib), mounts may name a real part (top middle of it), and an object that only stands in for a machine's own part
  ("doors" mounted on "lift1.doors") is folded into that part. Never on the ground.
* **Looks** (`presets.LOOKS`, `World.look_of`): studio_light (default, no teal void, no grid), outdoor_day (blue sky
  by view direction + fbm clouds in the background shader, grass, `sky_mode=1`), macro_dark, documentary, underwater,
  space. Order: shot `look` → hero/macro → area `look` → table → documentary format → outdoor settings → preset.
  `Frame.style` overrides the renderer style per frame. A look change, an isolated shot or `"cut": true` = hard cut.
* **Hero shot** (camera `hero`, target `obj.part`): `World.hero_parts` = the FIRST member of the part group by index
  (`_part_k_box`; four parts all called "liner" are not one box) over its whole travel + what touches it (≤2.2× size),
  framed alone on the light studio. Cut plane through its middle turned 55° (outside AND cut face visible). Closed,
  non-shell solids get a flat cut face built on the CPU (`mesh.section`: slice + convex hull, `Frame.dyn`) in
  `HERO_COLOR` (Part 14: deep red #9e2a35, exact manifold3d cuts); open/shell parts get a rim (`FRAG_CAP`, `Draw.cap=2`).
* **Macro** (camera `macro`): one member of the part group, ropes cropped to the load end, only parts near it
  (`near_box`), dark look, bloom 0.9, DOF. **Comparison**: area `setting: "table"` (plain light table, look
  studio_light, only that area drawn, the camera frames everything on the table); real-size clamp is skipped when the
  plan gives an explicit scale there. New assets: shot_glass, human_hair, seesaw, ruler.
* **Camera pacing**: calm formats (not story) fly `CALM_FLIGHT` 1.8 s with quintic easing (`smoother`), gentler
  key-word punch-ins, fly_over ±20°, shakes 1/4 (documentary keeps them). Discs that spin about x/z are filmed
  face-on. Room sets: azimuth clamped to the open front/right (−5…95°). Wide cull distance scales with the shot.
* **Lighting** (`gl.py`, Part 6): 12-tap rotated Poisson PCF (CPU 6 taps, `shadow_taps`), wrap diffuse + floor bounce,
  contact shadow, height fog (`u_hfog` per grade), SSAO from the resolved depth (half size, plane-aware, blurred),
  DOF (half-size blur mixed by CoC; macro 0.45, close_up 0.25), ACES filmic + exposure, `GRADES` (bright, dark,
  documentary, underwater, space: saturation, contrast, lift/gain tint, vignette, grain), glass fresnel, additive
  `beam` parts (headlamps). Benchmark 720×1280 CPU (llvmpipe, 4 cores): old 152 ms/frame → new 177 ms/frame (6 taps;
  12 taps: 282). GPU cost of the extra passes is small (not measured on a T4 yet).
* **Captions**: 3D explainers = two layers (`captions.two_layer_header`, `subtitle_events`: 2-3 white words at the
  bottom above the app buttons + ONE big keyword at the top; `plan.validate` keeps 1 keyword/shot, wow > number >
  problem). Part labels are small white pills with a pink dot (`labels.py`). Documentary = karaoke
  (`karaoke_events`: the line stays, the current word bold white, numbers/keywords in a yellow box).
* **Elevator**: passenger + buttons in the car, `snap` (rope whips back, glow, car sags 0.55 m, `st["sag"]` in
  `motion.lift`), `clamp`/snap → brake sparks. **Car + engine**: the car is never a ghost; close on the engine its near
  panels are left out (cutaway car), the hood opens when an engine is mounted; throttle_plate opens (air!).
  **Toilet/fridge**: lathe bowl/pedestal, compressor dome; builder shapes `lathe` and `dome`. Working parts in front of
  a filmed part become see-through instead of missing; flow particles ≤1.2 % of the camera distance; doors stay (not
  cut) in a shot that opens/closes them. Labels are clamped inside the frame (shrunk if too wide).
* **Documentary** (`formats.documentary`, `assets_more`: miner with helmet/headlamp/beam, rescue_capsule, mine
  cross-section): scene `stat {big, small}` cards and `map {lat, lon, place}` insets (`World.overlays`,
  `LabelMaker.stat_card/map_inset`, coarse continents), dark `documentary` look everywhere, no set dressing around a
  `cross_section` asset, mounted groups centred on the anchor, `move` with only `"y"` goes straight up/down.
* **Videos folder** (`videos.py`): `MyDrive/StoryForge Videos/<date> <title> (Short 9x16).mp4` + `.txt` (YouTube,
  TikTok, Instagram, Facebook) + `.jpg`; same name the same day = replaced; "Posted ✅" moves it to `Posted/`;
  `drive_link()` reads the Drive folder id (xattr `user.drive.id`) for a clickable link. Same topic → same episode
  (`pipeline.same_topic_episode`), no "title very close" warning.
* **Cheaper planning**: `python -m storyforge.make --script --plan --res --out` (whole pipeline), `docs/PLAN_CHEATSHEET.md`
  generated by `python -m storyforge.world.cheatsheet` (real part names), app step 2 "📋 Paste plan (JSON)"
  (`pipeline.use_plan`).
* **Doctor**: `score(..., video_format)` adds explainer checks (myth buster early, unit soup, [PAUSE], comparisons,
  1-3 sentences a shot); `improve` uses `IMPROVE_SYSTEM_3D` for every non-story format.

### Part 13: new topics work like library machines
* **Mechanism kit** (`world/kit.py`): 20 animated building blocks as recipe parts (gear_train, piston_crank, valve,
  pump, fan, turbine, belt_drive, chain_drive, pulley_cable, hydraulic_cylinder, spring, lever, wheel_axle, motor,
  battery_wire, heating_coil, tank_pipe, drum, light, emitter). In a recipe `{"kit": "turbine", "name": "compressor",
  "pos", "size", "axis": x/y/z/-x/-y/-z, "stages"…}` → parts "compressor", "compressor_shaft"… (`kit.expand`: positions,
  pivots and motion axes turned with the piece, paths "<name>_<path>", ports both "<name>_inlet" and plain "inlet").
  Every piece is also a library object `kit_<piece>` (`builder.register_kit`, standing on the floor).
* **Builder** (`builder.py`): new shapes gear (+teeth), spring (+turns), blades (+count, twisted), taper, lathe with
  `"caps": false`, dome; kind `heater` (glows orange on `light_on`); motions `pump` (= slide) and `squash` (springs);
  `key_part` → `anchors["key"]`: a cutaway of the whole object cuts through it (`scene.frame`); a moving part without
  a pivot turns about its own pos. Machines merge static parts only within the same name (`_merge_static(by_name)`), so
  every named part stays targetable ("nozzle" ≠ "fuel_nozzles"). The design prompt lists the kit, asks for real
  proportions/materials, key_part, ports, paths, tour.
* **Self check** (`builder.self_check`, `preview_stills`): 3 views (front 3/4, side, cut open through the key part with
  the works moving) → Gemini vision (`CHECK_SYSTEM`) → if not ok, the designer gets the problems + fix and tries again
  (`design(tries=3)` = up to 2 redesigns). Saved to `StoryForge/library/objects/<name>.json` (+ `<name>_check.jpg`)
  with `"checked": "checked"|"unchecked"`; a design that still fails is used for this video but NOT saved. No AI →
  `builder.compose` (kit templates: washing machine, jet engine, microwave, hair dryer, blender), not saved.
* **Places**: settings `laundry` (tiled room, shelf, basket) and `hangar` (light concrete, yellow lines, tall wall,
  crates, a person for scale), guessed from the words/object names.
* **No-AI planner**: `make_plan` composes the title's machine from the kit first; `offline_plan` starts from the
  machine named in the title, so "the drum" is the washer's drum (not a barrel).

### Part 13 test loop (3 topics with NO library object, CPU 720p, designs + plans written as the prompts ask Gemini)
* "How a washing machine works" (1:08, laundry room), "How a jet engine works" (1:02, hangar), "How a microwave heats
  food" (0:59, kitchen). Designs checked from 3 views (as `self_check` shows them to Gemini vision): the washer's
  drain hose ran outside the cabinet → redesigned once. Found and fixed in the ENGINE: a pasted/CLI plan was checked
  without loading the shared library (the washer became a crate) → `Pipeline` loads it and designs missing objects;
  "nozzle" merged into "fuel_nozzles" (same look) → machines merge by name; parts without a pivot orbited the origin
  → pivot = own pos; a hero of a kit assembly showed one blade disc → the whole assembly; a horizontal shaft was
  cropped like a rope → only hanging ropes are cropped; heaters glowed whenever the machine ran → only on `light_on`;
  hero shots pulled in nearby water; the ending overview included the comparison table.
* Not fixed: hero shots of thin bladed stages read as pink "combs"; a design can put parts on top of each other (the
  washer's spring next to its inlet valve crowds that close-up); an object the plan raises (`"y": 0.9`, a microwave on
  a counter) is grounded to the floor; kit templates exist for 5 machine kinds only (others fall back to the closest
  object without AI).

### Research (round 2, not built)
* **HyperFrames** (github.com/heygen-com/hyperframes, Apache 2.0): HTML + CSS + JS/GSAP compositions rendered to MP4
  by seeking every frame in headless Chrome (Puppeteer); needs Node.js 22+ and FFmpeg (`npx hyperframes init`,
  `npx hyperframes render`). Its README documents NO transparent output (no ProRes 4444 / VP9 alpha / PNG sequence
  flags) and no speed numbers. Our own benchmark of headless-Chrome frame capture was ~0.5 s per 1080×1920 frame
  (Three.js test, phase 1): a 60 s overlay layer would be ~15 min of capture on a CPU, far over the "under 1 min extra"
  rule. Not adopted: the overlay layer (captions via libass, stat cards and map insets via Pillow labels drawn by our
  own renderer) costs ~0 s extra. Revisit only if HyperFrames gains a documented alpha output and a fast path.
* **Blender "🎬 Cinematic"** (desk research, NOT run here: no T4 in this session): the official Linux LTS tarball
  (~300 MB download per Colab session, or ~1 GB unpacked kept on Drive) runs headless (`blender -b -P script.py`)
  with its own Python, so no bpy pip package is needed. A converter would write our plan as a .blend (meshes from
  `mesh.py`, keyframes from `World.state`). Eevee needs a GL/EGL context (NVIDIA EGL works on Colab GPUs); Cycles
  works headless on CUDA/OptiX with the OptiX denoiser. Rough expectation for a T4 at 1080×1920: Eevee ~0.3-1 s/frame,
  Cycles 64 samples + denoise ~3-8 s/frame → a 60 s Short (1,800 frames) ≈ 10-30 min (Eevee) or 1.5-4 h (Cycles),
  i.e. about 0.4-1.2 or 3-8 compute units at ~1.8 units/hour. Measure before building: one 10 s test shot.

### Verified only on CPU (needs a real Colab run)
Round 2 additions: the new lighting passes on NVIDIA (SSAO depth resolve, `FRAG_CAP` variant, 12 shadow taps),
the Gemini retry/Flash-Lite chain and the new prompts with real replies, `videos.drive_link()` (Drive folder id via
xattr), the app's 📋 Paste plan box, 📂 Open my videos and Posted ✅ on a phone.
NVIDIA EGL rendering on a T4/L4 (the `in_nrm` fix is tested with a Mesa program that drops the input, not on
NVIDIA), NVENC, Kokoro (torch), Edge TTS, Gemini/Groq calls (script, visual ideas, plan, object designs, vision QC:
the round-6 test loop used replies written by Claude from the exact prompts, not real Gemini), wav2vec2 alignment,
the Colab port link (`serve_kernel_port_as_window`). Every one of these has a tested fallback.

### Round 6 test loop: problems not fixed (after 3 loops)
* Toilet hook: the plan's first shot is a literal close-up of the flush handle: correct, but not striking. The
  prompt now asks that what the first line says HAPPENS on screen; the engine can't make a dull action exciting.
* After a cutaway, doors and lids on the cut side vanish with the shell; "the door closes" is only visible when that
  shot aims the camera at the door (then the cut runs through the door itself).
* Close-ups of an inner part hide the machine's own parts in the way; around the toilet's S-pipe this can make the
  toilet look taken apart (tank pieces hanging in the air).
* Whole-engine shots frame its full box (manifolds, flywheel, plenum): the visible engine is ~50 % of the width,
  not 60-75 %.
* Flow particles right next to a small part (fridge capillary tube) can still look like big diamonds.
* Recipe shapes are basic: the AI-designed toilet bowl is a cylinder, not a curved bowl.
* Room settings are open on two sides (dollhouse): shots from behind a machine look past the room into the studio.
* The engine runs slowed down (0.5 turns/s) so strokes can be followed; each cylinder's flash is short, so a still
  frame can miss it (the hook adds a glow on the spark).
* Not tested against the real Gemini: its replies may be weaker than the recorded ones; the validator, literal
  check, retry, library machines and the no-AI tours are the safety net.

### Round 2 test loop (CPU, 720p, Kokoro ONNX voice, plans written the way the planner prompt asks)
* "How an elevator works" (1:17) and "How a car engine works" (~1:20) rendered end to end with
  `python -m storyforge.make`; "The 33 miners trapped in Chile" (~2 min, 3D Documentary) the same way. Loop 1 found
  (fixed in the engine/checker, not in single videos): the quality check turned hero/macro shots into orbits (it
  measured all four pistons) → it now judges the box the shot frames and leaves isolated shots alone; a 1.8 s shot
  from a trailing `[PAUSE]` → trailing pauses hold the picture, 3 s minimum; the passenger close-up cut his head off
  (only "passenger" matched) → all pieces are "passenger_…"; "CAR + HALF A LOAD" cut at "+" → symbols don't count as
  words; documentary shots were not dark (outdoor rule first) and headlamp beams blew out close shots; grass in front
  of the underground cut; a 300 m camera culled everything (fixed 260 m cut); mounted groups stood beside the
  shelter. CPU render ≈ 7-9 s of render per second of video at 720p (≈ 9-12 min for an 80 s Short).

### Round 2: known problems (not fixed)
* Hero cut faces are the convex outline of each part: a part made of merged pieces (the counterweight's plate stack,
  the crankshaft) gets one big pink face. Real capping would need a stencil pass (moderngl has no stencil API).
* Macro shots in big machines still show the neighbouring parts lit by the sun; the dark look darkens the background
  only. Engine close-ups show the red panels of the cut-open car around the engine (busy picture).
* Comparisons work at everyday sizes (bottle vs shot glass, seesaw); microscopic ones (a droplet next to a hair) break
  the depth buffer (near/far ratio) and are not usable yet.
* Documentary: the mine is a diagram (a 70 m slab for 700 m; the stat card says the real number), the map inset uses
  coarse hand-made continents, karaoke key-word "boxes" are thick libass outlines (rounded), not rectangles.
* Not run against the real Gemini (scripts, ideas, plans with the new prompts), not on a T4 (GPU time of the new
  lighting passes, NVENC with the new look), the long 8-10 min path was not rendered this round.
* HyperFrames was not prototyped and Blender was not run (research notes above).
* The hero cut of a hollow casing (the rescue capsule) still shows a lot of pink inside; the elevator counterweight
  (a merged plate stack) shows one big pink face.


### Part 14: clean pictures, quiet sound, real objects (this round)
**Part 1, shadows and shimmer (`world/gl.py`, `world/mesh.py`, `world/scene.py`).** The "dotted dark triangles" on the
red car body were **z-fighting**: the tyre's end cap lay exactly in the plane of the body side (both at z = 0.89 m).
* `mesh.resolve_coplanar(model)` (run by `assets.build` for every object): faces of two parts in the same plane facing
  the same way → the smaller part moves out 0.8-12 mm along that normal (whole part, so it stays closed; up to 3
  passes, never undoing an earlier move). The whole library (203 objects) has no coplanar pairs left (test).
* Shadows: the sun and the shadow box are FIXED per shot (`World._shot_light`, blended only during flights and the
  ending, `light_at`); two maps (`Frame.focus_radius` sharp map around the subject, `far_radius` wide map), texel
  snapped and sized in 2^(1/8) steps (`gl.shadow_box`, `quantize_radius`): no swimming. GPU 4096 + 2048 texels,
  CPU 2048 + 1024. Slope-scaled polygon offset on casters (`ctx.polygon_offset = (2, 4)`), normal offset on the
  receiver (≈ one kernel width, more at grazing angles), faces turned away from the sun count as shadowed
  (`facing`): no acne. PCF = a FIXED grid of hardware-filtered taps (`u_taps` 4×4 GPU, 3×3 CPU), no random rotation.
* SSAO: fixed 4×4 interleaved start angles + a depth-aware 4×4 average (`AO_BLUR_FRAG`) + a soft blur. Film grain
  is off in every grade (it changed every frame). MSAA 4 on the CPU too (measured: not slower on llvmpipe).
* The shadow pass applies the same cut plane as the colour pass (a cutaway no longer drops the shadows of the whole
  object in one frame). `Draw.visible=False` = shadow only: objects just outside the picture still cast into it.
* Proof (`docs/part14/`): the same "piston pushes" frame before/after + 200 % crop; 3 s of that shot: worst frame
  85.7 % → 3.8 % of the area changing, mean frame-to-frame noise 2.5 → 0.48; fine noise on flat surfaces 3-5x lower
  in close-ups of the elevator, farm and submarine.

**Part 2, no flashes or pops (`world/scene.py`, `world/motion.py`, `world/checker.py`).**
* What a shot leaves out (walls in the way, panels of a car around its engine, props in front, posts near the lens:
  `_near_lens_parts`) is decided ONCE per shot from camera samples every ~0.4 s (`_shot_vis`), for every flight from
  samples every ~0.15 s (`_flight_vis`) and for the ending overview (`_ending_vis`). Parts fade between the two shots'
  choices while the camera flies; they never pop in the middle of a shot. Parts any shot leaves out never cast
  shadows (`_no_cast`), so no shadow pops either.
* No white flash anywhere (`Frame.flash` removed). Glows/alarms: `slow_pulse` (≤ 2 per second, cosine, starts at 0)
  × `soft_ramp` (0.4 s fade in, fades out after the shot). Spark plugs: a smooth bell; the gas colour blends into the
  next stroke; rope snap: a slow sway; brake sparks build up; x-ray, DOF, beams, air particles, bubbles, smoke and
  flow particles fade instead of switching; shakes in explainers/documentaries are a slow rock (stories keep a jolt);
  cutaways sweep in over 1.4 s.
* Brightness check: `checker.scan_video` draws every frame twice (moving camera, and the same moment from the previous
  frame's camera) → `brightness_jumps`: jump (whole picture > 15 %), pop (content change > 15 % in a ninth of the
  picture with the camera held still), strobe (4+ blinks a second). Hard cuts (±1 frame) are allowed. Results with the
  test scripts in `docs/test_loop/` (old code → new): car engine 9 → 0 problems (the old flashes at 0:20-0:25 are the
  spark/bang colour snaps), elevator 5 → 0, farm 5 → 0, submarine 2 → 0. The ending overview of the car video showed
  blank frames (camera behind the garage wall) → the overview now frames shot 1's machine and leaves walls out.
* `test_part14.py::test_brightness_has_no_jumps_except_hard_cuts` runs a small world (engine sparks, glow, alarm,
  cutaway, rope snap, flights) through the detector at 54×96.

**Part 3, quiet sound (`pipeline.sound_events`, `audio/music.py`).** The noise under the voice was the machine loops
(a hum looped for every shot where a machine spins, plus pour/steam/alarm loops) and the explainer music's soft kick
on every other beat. Now `EpisodeOptions.sfx` = "off" | "subtle" (default) | "full" (old True → subtle, False → off;
app: radio "Sound effects", Colab/Kaggle forms: `SOUNDS`). subtle = soft music + a gentle low whoosh on camera flights
(none on hard cuts) + ONE short soft sound per big moment (`BIG_MOMENTS`: snap, clamp, thud for drop/shake); full adds
short machine sounds when something starts (`FULL_SOUNDS`), reveal booms and the riser. `music.mix` never loops a
sound and cuts every effect at `MAX_SFX_SECONDS` = 2 s with soft fades; effects are lowpassed at 3.2 kHz (subtle) /
5 kHz (full) and duck 80 % / 60 % under the voice. Music presets explainer/tense/dark have no "pulse" layer.

**Part 4, new object tools.**
* **build123d skill**: `.claude/skills/build123d` (rawwerks/VibeCAD, MIT). `npx skills add rawwerks/VibeCAD` refused
  every skill of that repo (YAML: an unquoted colon in the description), so the files were copied by hand
  (`SOURCE.md` says how). Read it before writing CAD code.
* **build123d on Colab's Python**: build123d 0.13 + OCP 8.0 (`cadquery-ocp-novtk`, no VTK) + bd_warehouse 0.4 +
  manifold3d 3.5 install from wheels and run on **Python 3.13 and 3.12** (tested here in clean venvs: fillets, gears,
  sweeps, shells). ~250 MB download, ~400 MB installed, `import build123d` ≈ 7 s. `install.setup_cad()` installs
  them in the Setup cell (`requirements-cad.txt`); if that fails, new objects use our own mesh shapes. License note:
  OCP/OpenCascade is LGPL 2.1 with an exception (commercial use fine, used unchanged as a library); everything else
  is Apache 2.0 / MIT.
* **CC0 models** (`world/imported.py`): 60 curated models (KayKit Furniture/Restaurant/City Builder Bits, Kenney
  starter kits) downloaded once from GitHub (raw.githubusercontent.com, 8 at a time, ~2 MB) to Drive
  `library/models/<pack>/` with a LICENSE.txt; our own glTF/GLB/OBJ reader (no new dependency): node transforms,
  palette texture sampled once per triangle → flat colours, shades merged into ≤10 parts, pulled 20 % toward our
  palette, metal greys → metal, real size (+ `dims` pulls toy proportions toward the real ones, `fit` ±30-55 %),
  standing on y = 0, front +z; lamps get a `lamp` bulb part (warm light). Registered as assets (`register`); an old
  procedural object of the same name (`replaces`: sofa, lamp_post) or a stand-in is the fallback offline/in tests.
  Settings use them when they're on Drive (`settings._cc0`): kitchen = sink + stove + worktop units, wall cabinets,
  hood, things on the counter; living room = sofa, coffee table, floor lamp, bookshelf; office = chair, lamp, books;
  street = KayKit buildings, a parked taxi, hydrant, bench. `Pipeline._cc0_models` downloads them while the voice is
  made. Poly Haven (`fetch_polyhaven`, API), Kenney zips and Quaternius packs (`fetch_url`, or copied by hand) work
  through `scan_folders` (CC0 LICENSE required). Here api.polyhaven.com, kenney.nl and quaternius.com were blocked
  by this sandbox's network policy (403); they are open on Colab. People: none of the reachable CC0 packs has ordinary
  people (KayKit's are fantasy heroes), so our blocky people stay.
* **CAD parts** (`world/cad.py`): recipe parts with `"cad"`: box/cylinder (fillet, chamfer, bore), revolve, loft,
  sweep (hoses), extrude, + bd_warehouse gear, sprocket, bearing, bolt, nut, washer, flange, pipe; modifiers holes
  (with grids), windows, hollow (+ open side). Built in mm, tessellated per CAD face with smooth normals (`Geo.nrm`:
  fillets and round parts look smooth), ≤ ~8000 triangles (dense parts re-meshed coarser after `BRepTools.Clean`),
  cached by spec hash (repo `world/cad_meshes/` for built-in recipes, Drive `library/cad/` for new ones, in memory).
  Without build123d `cad.fallback` approximates every shape with our mesh pieces (+ manifold3d holes).
* **Library machines use bd_warehouse** (`machines._cad`, `_bolt_x`, meshes in the repo cache): the car engine's
  flywheel is a real 118-tooth starter ring gear with its 6 crank bolts, the crank and cam pulleys have their centre
  bolts; the piston pump (the designer's example) got NPS 2 pipe flanges, a bolted foot and a crank shaft in a ball
  bearing on a frame arm (the sense check found its crank wheel hanging in the air); the washing machine has its 6206
  drum bearing and bracket bolts. Bearings and flanges are centred on `pos` like every other part. Before/after:
  `docs/part14/p4_bd_warehouse_before_after.jpg`; all CAD meshes: `p4_cad_parts.jpg`; CC0 models: `p4_cc0_models.jpg`.
* **manifold3d** (`cad.cut`): hero cuts are exact booleans, piece by piece (`components`): 12 blades get 12 small
  faces (no "comb"), `Part.hollow` (wall thickness) gives a thin rim instead of a slab (the rescue capsule). Cut
  plane fixed per shot (`_hero_normal`), cut colour deep red `#9e2a35` (teal looked good too but blended with the
  turntable glow), the rest of the machine is a faint ghost and its floor stays (`HERO_FLOORS`), so the hero part is
  clearly inside its machine instead of floating in white. Not closed parts still use the clip plane + rim.

**Part 5, objects built like the real thing (`world/builder.py`, `world/sense.py`, `world/mesh.py`, `world/logic.py`).**
* **Blueprint first** (`builder.describe_real_thing`, `DESCRIBE_SYSTEM`): before any shape, the designer writes how the
  REAL thing is built: size in metres, where it sits (floor, counter, table, wall, ceiling), what its front shows, the
  casing, every part with its real shape/size/position, what it is fixed to, how it moves (axis), which parts share an
  axis, materials, details people recognise. Stored in the recipe (`"blueprint"`) and sent to the recipe step
  (`DESIGN_SYSTEM`: "BUILD THE BLUEPRINT") and to the vision check.
* **Physical sense check** (`sense.check(model, blueprint)`): stands on y = 0 (not under, not floating), no floating
  part groups (box test, then a precise surface-to-surface test with `cKDTree`; touching the floor counts as held),
  overall size vs the blueprint, every key part present and about its real size, parts on the side they face, parts
  that belong inside the casing stay inside, moving parts have a motion about the right axis, parts that share an axis
  (fan + shaft + turbine, drum + pulley) are on one line. Problems go back to the designer (one redesign for physics),
  then the 3-view vision check (`self_check`, up to 2 redesigns in all). A design that still fails is used once, not
  saved. `sense.add_supports` adds a plain bracket/leg under a part group that still floats (never at floor level).
* **Better shapes for everything** (`assets.build`): `mesh.bevel_boxes` gives box-like parts small chamfers (14 % of the
  smallest side, ≤ 2.5 cm) so edges catch the light, `mesh.smooth_round` gives round parts smooth normals (crease
  40°), then `resolve_coplanar`. Not for animals, people, nature, terrain, micro, body or imported models. Top 20 used
  objects before/after: `docs/part14/p5_top20_before.jpg` / `p5_top20_after.jpg`.
* **9 new built-in designs** (`world/recipes/`, generator `docs/test_loop/designs_part14.py`, each with its blueprint,
  `sense: []`, checked from 3 views): washing_machine, microwave, jet_engine, dishwasher, and the 5 tricky test objects
  bicycle, toaster, ceiling_fan, cordless_drill, desk_lamp (old system: phone, chicken, fan, drill → oil rig, lightbulb;
  `docs/part14/p5_new_objects_before_after.jpg`). The checks caught real mistakes while designing: a washer cabinet
  with a gap and the door glass facing in, a floating lamp shade (`p5_lamp_draft_vs_fixed.jpg`), a floating combustor,
  a jet intake closed by a solid revolve (`"ring": true` now), a toaster cord 2 m long, a dishwasher door not a shell.
* **Placement** (`assets.PLACE`/`placement`, `logic.place_on_surfaces`): a recipe's `blueprint.sits_on` (or `PLACE`)
  says where a thing belongs; in a room setting (kitchen, office, living room, laundry…) the object goes ON the
  counter (0.92 m) or table (0.75 m) or hangs from the ceiling (2.7 m), and the setting builds that worktop, desk or
  ceiling slab under/over it. Only when the plan gives no `"y"`. Planner rule `PLACES` says the same.
* **Clear side** (`World._clear_side`): a shot aimed at a part (`obj.part`, not hero/macro) tries angles around the
  planned one (inside the room's open front/right) and counts how many of 9 points on the part are hidden by the
  machine's own solid parts (real triangles, `_seg_hits`; boxes lie for bent hoses); it moves only when that shows
  ≥ 25 % more of the part (the washer's motor under the tub: from the side, not through the drum). **Labels** stay
  above the bottom subtitle line (`label_floor`), not only above the app buttons.
* **Flow dots near the lens** (`World.frame`): each dot's size limit uses its OWN distance to the camera (a dot near
  the lens is no bigger on screen than one at the subject) and it shrinks smoothly to nothing before the cut-off
  distance; streams glow up over 1 s; in `macro_dark` dots are finer and glow less. The jet's combustor macro had
  big glowing diamonds (pops of 19-22 %) → one soft 11 % flicker flag.
* **Hero cutaways**: the cut part stays inside a faint ghost of its machine, on the machine's own floor (Part 4),
  deep red cut faces. **Comparisons**: planner rule asks for 2-3 CLEAR everyday objects at real size on a table.

**Part 6, research only (not added; no GPU in that session, nothing was run).**
* **Hunyuan3D 2 mini / mini-Turbo** (Tencent, image or text → 3D): with `--low_vram_mode` (+ `--enable_flashvdm`) the
  shape model needs ~5-6 GB VRAM (one report saw ~3 GB for mesh only), shape + texture ~12-16 GB, so a T4 (16 GB)
  fits shape-only and is borderline with texture. Speed: one community report says ~1-5 s per mesh with Turbo and
  30-100 s with texture, on an unnamed GPU; nothing measured on a T4 (expect several times slower). Look: dense,
  smooth scan-like meshes with baked textures; next to our style they need `imported.to_model` (decimate to ≤ 6000
  triangles, flat palette colours). **License: Tencent Hunyuan 3D 2.0 Community License**: the licensed territory
  excludes the EU, the UK and South Korea, and commercial use has limits (reported: under 1 M monthly users). That is
  not one of the allowed licenses (rule 2), so it must not be used as it stands. Sources: github.com/Tencent-Hunyuan/
  Hunyuan3D-2, huggingface.co/tencent/Hunyuan3D-2/blob/main/LICENSE, docs.comfy.org/tutorials/3d/hunyuan3D-2.
* **TripoSR** (Stability AI + Tripo, image → 3D): **MIT license** for the code and the weights (allowed). ~6 GB VRAM
  for one image (widely quoted, not in the official docs), so it fits a T4; < 0.5 s per object on an A100 (paper),
  ~5-10 s reported on consumer GPUs; a T4 should be a few seconds plus marching cubes (not measured). Output: one
  vertex-coloured mesh, soft and blobby with no sharp edges or separate parts, so it suits round props (food,
  animals, rocks, toys) far better than tools or machines, and it needs an input picture (a text-to-image step would
  need its own permissively licensed model). If added later: run it as a `python -m` subprocess on the GPU, keep the
  results on Drive like the CC0 packs (`library/models/triposr/`), recolour with `to_model`, never for working parts.
  Sources: github.com/VAST-AI-Research/TripoSR, the TripoSR report (Tochilkin et al. 2024), cgchannel.com.

### Part 15: mega upgrade (general fixes, never one-off)
**Rule of this round:** every problem is fixed in the SYSTEM (a checker, a builder helper, a camera rule), so the same
kind of problem can't come back with another object or topic. A fix for one object only is not allowed.

**Part 1, steady pictures (`gl.py`, `scene.py`).** The wide shadow map is fitted once per shot around everything that
shot's camera sees (`_view_cover`, `Frame.far_center`): walls near the lens get real shadows, nothing swims. A change
into/out of the micro world (or after a dive into a tank) is a 0.45 s CROSSFADE of two rendered frames (`Frame.cross`,
`XFADE`), never a dip to a colour. Cut faces use `cap_color(part colour)` (a darker, richer version of the part's
own colour; never pink/red). The filmed machine's casing in front of the filmed part is CUT OPEN through the part
(`_own_cut`, the plane sweeps in during the flight), never removed (the jet's nacelle stays around its fan). While the
camera flies between shots, `_flight_vis` also hides every part whose box the camera PATH passes through
(`_path_through`, 40 samples + a slab test): a thin wall crossed between two samples filled the frame for 3 frames.
Test: 30 frames with a still camera change < 1 %; the brightness detector (`checker.brightness_jumps`) runs on a small
world with sparks, glows, alarms, cutaways, a rope snap and flights.

**Part 2, sound (`audio/music.py`).** `loop_to` crossfades every loop point (1 s, equal power), `fade_edges` on every
effect, the mix chain is duck → `compress` (-16 dB, 2:1) → `limit` (-1 dBFS look-ahead): no clipping, no jumps between
scenes. `repeated_noise` measures a repeating hiss/hum (auto-correlation of the high band); tests check the final mix.

**Part 3, objects (`world/quality.py`, `tools/asset_qa.py`).** `quality.check(name)` for every library object:
orientation (spinning discs turn about their face normal, blades face the airflow path, wheels touch the ground, legs
low and lids high), housings, mesh quality (enough sides for the radius `round_seg`, no empty or inward faces, no
parts buried in each other), open containers stay open (`CONTAINER_WORDS`), nothing loose (`sense.floating_parts`),
placement (`rests_on`) and real size (`REAL_SIZE` → `real_sizes.json` → blueprint → a pack's `real_m`). New helpers:
`mesh.sweep` (one continuous tube, parallel transport: springs, hoses, cables, no staircase joints), `smooth_path`,
`vessel`/`tray` (open containers), `scale_model`. `python tools/asset_qa.py` draws 4 views of every object into
`docs/asset_qa/sheet_*.jpg` + `report.md` (all objects pass). Without build123d, CAD parts fall back to mesh shapes.

**Part 4, free model packs (`world/packs.py`, `tools/fetch_assets.py`).** Only CC0: the license file (or the repo's
LICENSE + README) must say CC0 and nothing may say NC/BY/ND/"personal use"/"all rights reserved"; no license = not
used; a non-CC0 download is deleted. Packs: KayKit City/Furniture/Restaurant/Space Base (GitHub), Kenney starter kits
(GitHub) + Kenney City Roads/Commercial/Suburban/Industrial, Car, Furniture, Building kits (kenney.nl zips), Poly Haven
(`--polyhaven N`), Quaternius or any CC0 zip (`--zip URL --pack name`). Every model: our reader (glTF/GLB/OBJ) or
trimesh (PLY, STL, DAE, 3MF; z-up turned), sized from its name (`packs.guess`: "toaster" → 0.45 m on the counter),
stood on the floor, recoloured toward our palette, checked (inward faces, floating) and listed in `manifest.json` (id,
tags, real size, rests_on, pack, license). `register_all` adds them as `<pack>_<name>`. `LICENSES.md` lists every pack
(`--licenses`). Stand-ins (no packs, offline, tests) are scaled to the real size, open containers stay open. Here
(sandbox) GitHub worked (6 packs, 68 curated models incl. 8 KayKit Space Base models: lander, base modules, landing
pad, drill rig, truck, cargo pod, rocks); kenney.nl, polyhaven.com and quaternius.com were blocked (403): run
`python tools/fetch_assets.py` on Colab.

**Part 5, a big city (`world/city.py`).** `{"setting": "city", "time": "day|sunset|night", "blocks": 5-11, "seed"}`
(the planner and `plan.validate` guess city + time from "big city", "downtown", "at night", "sunset"). An odd grid of
blocks (default 7×7) around a paved plaza with the subject in the middle: 14 m streets, curbs, sidewalks, yellow lane
marks, zebra crossings at every junction, traffic lights, street signs, lamp posts, trees, hydrants, benches, bins,
dumpsters; 1-4 buildings per block (tower/office/apartment/shop facades, taller toward the middle, setback crowns,
roof boxes), windows on every side (a shader grid, `Draw.windows`), two skyline rings melting into the fog, parked and
moving cars, walking people, all seeded (`zlib.crc32`). Everything is drawn INSTANCED (one buffer per class/part:
~120 draws for thousands of pieces) with distance LOD. The subject is never blocked: per shot (`hide_set`) the
buildings/props that sight lines to the subject pass through sink into the ground smoothly during the flight in.
Night: dark sky, dim moonlight, darker paving, lit windows (fixed hash per window), the 4 nearest street lamps as warm
point lights, car head/tail lights. Rooms got props (garage: tool chest, extinguisher, jerry can; hangar: ladder,
pallets, cones, tool chest; factory: pallet racks, control cabinet; laundry: ironing board, basket, detergent;
bathroom: bath mat, basket; kitchen: bin), never a second copy of the subject (`put` skips the main assets).

**Part 6, framing (`scene.framing_problems`, `_auto_frame`).** Every shot's camera path is measured at 15/55/95 %
(subject behind the camera, outside the safe area, under 30 % of the frame, camera under the floor, another solid
object in the way) and fixed by small checked steps (further out / closer via `kfix`, higher, round to a clear side);
`World.notes` says what changed. Tests: a badly framed shot is fixed; camera acceleration stays small except at cuts.

**Part 7, proof videos (`docs/proof/`, CPU 480p, Kokoro ONNX voice, plans written as the planner prompt asks).**
(a) elevator in a big city at night, (b) jet engine in a hangar, (c) car engine in a garage, (d) a kitchen with a
fridge and a microwave; each `<name>.jpg` is the self-review contact sheet, `<name>.txt` + `_plan.json` remake it with
`python -m storyforge.make` (~5 min each on 4 CPU cores). 3 rounds. Found and fixed in the SYSTEM:
* night: the subject sank into the blue city → `World._night_key`, a soft warm work light near the subject on the
  camera's side in every night-city shot (it stays night);
* hero shots: the faint ghost of the machine in front of the hero part was a white haze at the lens → ghosts are cut
  by the hero's own plane (`Draw.clip = hero_clip`);
* a label on a part at the far side of a whole-machine shot (the jet's exhaust, filmed from the front) →
  `World._label_part` + `_clear_side`: the camera turns to the side where the labelled part shows;
* the ending overview left the kitchen counter out ("a wall in the way") and the microwave floated →
  `World._holders`: the counter/desk/table/ceiling piece under (over) a placed object is never left out;
* city objects are merged by look before instancing (`city.by_look`): without downloaded models the stand-in cars
  (33 parts each) cost 165 draws, now ~12 per car type, and the paint goes on every body panel;
* a renderer reused for a second world forgets the first city's instance buffers (`Renderer.drop_instances`);
* `assets.resolve`: a fuzzy match of a name with several words must share its main noun ("space laser 3000" was a
  "space base"); the KayKit lander is `moon_lander`.
Not fixed (see `docs/proof/README.md`): the rope "snap" macro is mostly dark after the ropes whip away, the ghost
BEHIND a hero part in a dense machine still stacks into a light haze, a long thin shaft filmed from the side is small
in a tall frame, close shots in the elevator tower show big plain wall planes around thin ropes.

