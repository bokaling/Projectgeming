# Visual loop log

Harsh visual scores (0-10) per area: Anim = animation, Phys = physics and mechanics, FX = effects, Obj = objects,
Mat = materials and light, Scene, Cam = camera and editing, Sync = picture follows the words, Text = on-screen text.
Judged on 1 fps sheets plus short motion strips. Audio is never changed in this work.

## Baseline (before the visuals round, RENDER_VERSION 3d-32)

Videos: vending machine, hydraulic jack, pin tumbler lock, hot air balloon, human lungs (blind test), ceiling fan,
power plant, bicycle gears, submarine dive, robot arm, ice floats, toilet siphon, electric motor (remakes).
Render times on 2 cores: 6.3 to 21.8 min a video (1080p, 2 review rounds).

| Anim | Phys | FX | Obj | Mat | Scene | Cam | Sync | Text |
|---|---|---|---|---|---|---|---|---|
| 5 | 5 | 4 | 7 | 6 | 6 | 6 | 7 | 7 |

What hurt most:
1. Motion starts and stops dead; spins added up (a bike crank at 3 turns a second); people and animals slide.
2. Effects are sticks, dots and wavy lines (heat, lung air, steam ribbons in the power plant).
3. The camera loses moving things: the robot arm's gripper swings out and the camera films the floor under the
   conveyor; a walking person leaves the frame; endings drift.

## Phase 1: visuals round (RENDER_VERSION 3d-33-alive)

Done (see CHANGELOG "Visuals round"): eased spin-up/down with a readable speed cap, wheels roll by their radius,
springy starts and stops (body lean on a damped spring), drops with stretch/squash/hop, door slams, anticipation;
walking people (feet on the ground), trotting animals, living tails and wings, level pedals; liquid slosh and swirl;
comet streaks for air, water, pipe flows and sparks, shiny bubbles, warm heat haze, soft rising smoke; camera follows
moving subjects, frames drops at the landing spot and moving parts by their sweep; the framing check sees a part
that leaves the frame; the ending never hides the glass of what it shows; far-apart shots cut; cars
on the road; labels 15 % bigger.

Choices made without asking: tracking only follows whole objects (a camera chasing a fast part shakes); the
ending still flies back to shot 1 (the video loops); effects cost is measured below and stays on.

## Phase 1: visuals round 2 (RENDER_VERSION 3d-34-pop)

A beating 4-chamber heart (`beat` motion, one-way valves), subjects that pop from a set of their own colour, a real
hill, 1 mm vessels, and a shot check that looks at the start, middle and end of every shot. Before/after of bicycle
gears and the toilet siphon sent in chat.

## Loop 1 (RENDER_VERSION 3d-35-loop1): heart, volcano, toaster, wind turbine (16:9)

New objects first: a cut-open volcano, a real 61 m wind turbine (old ones were blobs), sparks without a target
became a falling shower (lava bombs). Render times on 2 cores: heart 7.2 min (71 s video), volcano 8.2 min, toaster
10.2 min, wind turbine 17.4 min (90 s, 16:9).

| Video | Anim | Phys | FX | Obj | Mat | Scene | Cam | Sync | Text |
|---|---|---|---|---|---|---|---|---|---|
| heart | 6 | 7 | 4 | 7 | 6 | 6 | 6 | 7 | 8 |
| volcano | 5 | 5 | 3 | 6 | 4 | 5 | 4 | 6 | 8 |
| toaster | 5 | 6 | 3 | 6 | 6 | 6 | 5 | 5 | 8 |
| turbine (16:9) | 7 | 7 | 5 | 8 | 7 | 6 | 5 | 6 | 8 |

What hurt most (each traced to the system):
1. Glow blew out: lava, conduit and coils turned into white-yellow bars (tonemap lost the hue) → hue-keeping
   tonemap. Flows on a 17 cm heart were white sticks with big white arrows (flow size had a 10 cm floor) → size
   follows the object, thin arrows, streaks only inside wide pipes.
2. Cutaways: trees and lava flows floated in front of the cut (only shells were cut) → outside parts are cut too;
   x-ray ghosts piled up into pink mush (back faces drawn) → ghosts cull back faces. Key parts the colour of their
   casing vanished → new gate `quality.lost_inside` (5 library objects fixed).
3. Things that change did not change: toast never browned, "glow red hot" wires stayed brown plates, the heart beat
   too little to see → new `tint` action, heaters glow red-orange, zigzag wires on mica cards, a stronger beat.

Checked and dropped: a "camera flies through the subject" fix. The heart's 34 s swing goes around it, never
through; the check would never fire, so it was not added.
Turbine: the gearbox shot closed the nacelle, a blade swept across the lens → an inner case keeps the casing
open, rotor blades in the way turn see-through (fixed in loop 2 prep). Best of loop 1: the wind turbine (sent).
Self-review gap: the batch self-review said every video was fine. The judge's issues above came from 1 fps sheets
and motion strips; the review's glow and fly-through checks are the next gate to add (LOOP 2).

## Loop 2 (RENDER_VERSION 3d-37-loop2): rocket, car brakes, stomach, washing machine (16:9)

New objects first: a multi-stage rocket, a car disc brake from pedal to spoked wheel, a real J-shaped stomach (the
old ones were a python rocket, nothing, and two pink balls). Problems the previews found, each fixed in the system:
the cutaway sliced a wheel and a booster into black chunks (only small pieces ON a casing are cut now, attached
pipes stay whole); a kept cut closed in a shot that asked for it; a flat brake disc was framed as a "rope" (1.3 m
strip); macros were filmed through turning spokes; a labelled booster turned to glass; a black tyre vanished on the
dark macro backdrop (stronger edge light); acid filling a curved bag poked out of it (flat clipped level); a fixed
2 cm cut offset took off a 1 cm food pipe; a flame with no pivot drifted off its nozzle.

Render times on 2 cores: rocket 9.3 min (61 s), brakes 10.8 min, stomach 9.1 min, washing machine 17.1 min (84 s,
16:9).

| Video | Anim | Phys | FX | Obj | Mat | Scene | Cam | Sync | Text |
|---|---|---|---|---|---|---|---|---|---|
| rocket | 6 | 5 | 6 | 7 | 6 | 5 | 5 | 7 | 8 |
| car brakes | 6 | 7 | 6 | 6 | 6 | 6 | 6 | 7 | 7 |
| stomach | 6 | 5 | 5 | 7 | 6 | 5 | 5 | 6 | 8 |
| washing machine (16:9) | 6 | 6 | 5 | 7 | 7 | 7 | 5 | 6 | 8 |

Scores vs loop 1: FX and objects up (real rocket, brake, stomach; glow keeps its colour), the rest flat. Harsh, but
nothing reached 9. What hurt most (each traced to the system, fixed in RENDER_VERSION 3d-38-loop2fix):
1. Motion that lies: the spent booster slid 22 m and hung there (the `open` motion settles) → `"fall": true`, it
   drops like a stone, tips and fades out. The ending flew back to shot 1's camera: an empty launch pad, a black
   frame with a green box → the ending loops back only when shot 1's subject is still where it was.
2. Flicker and junk on screen: the stomach shut for a second while the camera left a close-up (a casing cut swept
   out over the open cutaway) → it eases into the open cut. Acid bubbles flew up out of the organ → bubbles in one
   liquid part rise inside it to its level. Falling food looked like flames (glowing cones) → soft round blobs, and
   no flow arrows in the ending. Huge dark clouds behind the stomach were shadows of 3 m blood cells hanging out of
   shot → floating props cast no shadow. Space had no stars (they sat past the fog) → stars around the lens.
3. Camera: flights between two close-ups skimmed the washer's top panel (a white slab filled the frame) → a flight
   round one machine backs off while it turns. Long static shots (12 s on the satellite) and small subjects in
   orbits remain: next.
Objects: the washing machine had no clothes ("paddles lift them up") → tumbling laundry (`swing` drive `tumble`).
Car brakes: no fixes beyond loop 2 prep; its weak points (a box caliper, the pedal hard to read) are noted.
Best of loop 2: the car brakes (the hot disc macro and the clear story).

## Loop 3 (RENDER_VERSION 3d-39-loop3): lightning, bee flight, 3D printer, hydro dam (16:9)

New objects first: a thundercloud (puffs, ice crystals, graupel, charges, bolt, rod, house), a honeybee and a
flower, a 3D printer, and a hydro dam valley (lake, intake, penstock, turbine, generator, transformer, pylon,
spillway; the old one was a sheep alias). Problems the previews found, each fixed in the system: "flower" matched
a skyscraper (loose spelling match 0.6 → 0.8); a cut lake vanished (too big to count as outside, then see-through
from the shot's first frame before the cut opened, then a hollow box) → a cut liquid is a solid face of water; a
lake between taller hills is filmed from above (from the side only the hills showed); a slanted cut → the cut
snaps to the model's own sides; a close-up with the lens inside a big object was "mostly empty" and raised to 52°;
a cut storm cloud shut in shots that labelled its charges (labels keep their part apart after the plan check);
the printer's fan duct hid the nozzle → the clear-side search also tries a lower and a higher camera; the ending
left out the flower the bee visits; living things need no casing; "roof at the top" is judged within its own
house; natural worlds get wild trees around big subjects and no fences; a storm world (slate sky, dark grade).

Render times on 2 cores: bee 9.9 min (64 s), lightning 8.4 min (65 s); the printer (60 s) and the dam (85 s,
16:9) were cut by a container restart and resumed (5.2 and 3.2 min after the resume). Lesson: never copy new code
into the render folder while a batch runs (the dam's self-review crashed on a half-old module).

| Video | Anim | Phys | FX | Obj | Mat | Scene | Cam | Sync | Text |
|---|---|---|---|---|---|---|---|---|---|
| lightning | 6 | 6 | 6 | 5 | 5 | 4 | 4 | 7 | 8 |
| bee flight | 6 | 6 | 5 | 7 | 6 | 5 | 5 | 7 | 8 |
| 3D printer | 7 | 7 | 4 | 7 | 7 | 6 | 5 | 7 | 8 |
| hydro dam (16:9) | 6 | 6 | 5 | 6 | 6 | 5 | 5 | 7 | 8 |

Objects up (four new real models), scene and camera still weak. What hurt most (fixed in RENDER_VERSION 3d-41-loop4):
1. Scene: the storm rendered under a sunny sky (an outdoor place forced the sunny look over the storm preset) →
   a preset's own weather look wins; clouds turn grey under a dark sky. Grass was one flat green (a "green wall"
   behind the bee, the dam on a green sheet) → soft lighter and darker patches on coloured ground (grey studio
   floors stay plain). Dark slabs filled the bee's pollen close-up: a passer-by's legs → no people beside a
   subject under 0.8 m.
2. Camera: the printer's hot-end macro lost its subject (the print head slid out of the frame) → a macro follows a
   part that moves slowly (fast parts like pistons keep a still frame), and the shot check follows it too.
3. FX: the nozzle's heat was a smear as big as the printer (haze sized by the whole machine) → sized by its path.
Still open: the bee's body goes see-through in the hind-wing shot, the dam's fly-over is too high (small lake),
the storm cloud reads as stacked rocks, the dam's intake-gate shot is mostly flat wall.
Best of loop 3: the 3D printer (clear story, the vase grows layer by layer).

## Loop 4 prep (RENDER_VERSION 3d-41-loop4): helicopter, human eye, dishwasher, steam locomotive (16:9)

New objects: a helicopter (turbine, transmission, swashplate, rotors, tail shaft), a human eye (cornea, iris,
lens, ciliary muscle, retina, optic nerve) and a 2-6-0 steam locomotive with working rods and pistons. Problems the
previews found, each fixed in the system: a long body cut across lost its whole cabin → long casings are cut
lengthwise and filmed from the 3/4 side; light in the eye drew as brown blobs → a `light` flow style (thin glowing
rays, no arrows); "charge" glided to "ground_charges" → a shared last word needs the whole name; a slanted pipe
counted as "a block" (world-axis box) → pieces are measured along their own axes; wheels on rails were "above the
ground" (the check looked between the rails) → each tyre is tested against what is right under it; "fireman",
"pilot", "crew" now count as people the picture must show. More from the previews: arrows were brown (an old
default) → they take their flow style's colour; a close-up inside a cut-open machine went half black → it keeps
the area's light; fire was one hard cone → flames have soft edges (locomotive: 3 tongues); hot gas in tubes made
yellow puffs out of the roof → heat along a tube draws warm streaks, haze only rises off a hot spot; a grey band
at the horizon → the floor blends into the sky at grazing angles; a smooth drive shaft at speed 6 slowed the whole
helicopter to 1 rotor turn in 7 s → a plain shaft turning on its own axis sets no speed limit, and parts moved by
the build keep their spin pivots (they wobbled); helicopter tail rotor ratio 5.5 → 2.2.

Render times on 2 cores: helicopter 8.9 min, eye 9.5 min, dishwasher 11.1 min, locomotive 14.8 min (86 s, 16:9).

| Video | Anim | Phys | FX | Obj | Mat | Scene | Cam | Sync | Text |
|---|---|---|---|---|---|---|---|---|---|
| helicopter | 6 | 5 | 5 | 7 | 7 | 5 | 5 | 6 | 8 |
| human eye | 5 | 6 | 6 | 6 | 6 | 4 | 5 | 5 | 8 |
| dishwasher | 5 | 6 | 4 | 7 | 5 | 6 | 6 | 6 | 8 |
| locomotive (16:9) | 6 | 6 | 6 | 7 | 7 | 6 | 5 | 6 | 8 |

Objects and materials up again; animation, camera and scene are what hold it back. What hurt most (fixed in
RENDER_VERSION 3d-42-loop5):
1. Camera: the coupling rods (one on each side) always counted their far half as hidden, so the camera fled to a
   top-down line and then sat behind the tender → a pair of parts is seen when ONE side is seen whole. The pistons
   were filmed head-on → a sliding part is filmed from the side of its travel.
2. Animation/sync: "the train moves" and the train stood still → the plan check (validate_plan) flags a line that
   says travel words (move, race, chug, fly, drive...) when nothing moves in that shot.
3. Scene: the eye's body shots float in a void; the helicopter's downwash reads as rain; a person stands in front
   of the helicopter. Still open (no system fix yet): the dishwasher's detergent door never opens, the locomotive's
   firebox stays shut while the line talks about the fire.
Best of loop 4: the steam locomotive (rods and pistons drive the wheels).

## Loop 5 prep (RENDER_VERSION 3d-42-loop5): tornado, solar eclipse, zipper, sailboat (16:9)

New objects: a tornado (supercell, wall cloud, funnel, spiral bands, debris, farm), a solar eclipse (sun with a
halo, Earth with land and clouds, Moon, umbra and penumbra cones), a zipper (34 teeth that lock behind the slider)
and a sailboat (hull, keel with lead bulb, rudder, sails; rocks on the water). Problems the previews found, each
fixed in the system: a wide cloud's smooth rim read as a flying saucer → puffs get touching bulges round the rim;
planets were faceted balls → smooth globes with land and cloud patches that turn with them (recipes: `patches`);
Sun, Moon and Earth got struts and bolts → natural things carry the `nature` tag (no casing); sails and a thin
orbit ring were inside-out → extrusions are wound by their signed volume, a torus by its own tube centre; "appear"
on one part hid the whole eclipse → it becomes show_part; a lit Moon in an eclipse → in space the light comes from
the sun object; a flat zipper filmed edge-on → flat objects are filmed from 40° up; zipper teeth close behind the
slider (`zip` motion); a boat rocking as one counted as "works without a casing" → not when all parts move
together; the boat sank 70 % (to the mast) → a `waterline` anchor puts it at the surface, and the float used the
box without the keel (1.6 m too low) → it uses the anchor itself; its lead bulb was buried under a 3 m sea → the
water is made deeper than the keel; the keel shots filmed from a dark camera under the surface with trees seen
through it → the sea a boat floats on stays in its shots and is cut in section (a closed, solid face of water)
through the filmed part; bubbles flew in the sunny sky over the sea → bubbles only under water.

Render times on 2 cores: tornado 9.8 min, eclipse 14.6 min, zipper 11.3 min, sailboat 18.5 min (74 s, 16:9).

| Video | Anim | Phys | FX | Obj | Mat | Scene | Cam | Sync | Text |
|---|---|---|---|---|---|---|---|---|---|
| tornado | 6 | 6 | 5 | 6 | 6 | 6 | 5 | 6 | 8 |
| solar eclipse | 6 | 7 | 6 | 7 | 7 | 7 | 4 | 7 | 8 |
| zipper | 6 | 6 | 4 | 6 | 6 | 4 | 6 | 6 | 8 |
| sailboat (16:9) | 5 | 6 | 5 | 7 | 7 | 5 | 6 | 6 | 8 |

Physics and objects hold; camera and scene still hurt most. What hurt most (fixed in RENDER_VERSION 3d-43-loop6):
1. Camera: the eclipse opened on an empty navy frame: the lens sat inside the Earth, filming the Moon through it
   (zoom could not bring it closer: it only nudges the framing) → the engine's framing finds a big part of the
   same object in front of the filmed part (`own_front`) and comes in front of it, or goes round it; the shot
   check turns round (`part_in_front`) instead of backing off deeper behind it.
2. Scene: the zipper sat alone in a grey void (the bare comparison table) → one thing alone on a "table" gets a
   wood desk top; pulled out, the sea read as a raised pond → the water a boat floats on is 25 boat lengths wide and
   the ending frames the boat, not the sea; a fish hung in the sunny sky → no floating props above a sunny sea.
3. Animation: the sailing boat looked parked (the camera followed it over a calm sea) → a moving boat leaves a wake
   (a foam V at the real 19.5 degree angle and a trail).
Still open: the tornado's storm tower reads as a mushroom and its wide shots are small; the zipper's slider is
never cut open for its "Y-shaped channel"; the boat never heels; helicopter downwash reads as rain; the eye's
body void; the locomotive's firebox stays shut during the fire lines.
Best of loop 5: the sailboat (the keel shots cut the sea open).

## Loop 6 prep (RENDER_VERSION 3d-43-loop6): mechanical watch, human ear, geyser, hovercraft (16:9)

New objects: a mechanical watch (63 parts at 3x size: mainspring, wheel train, escape wheel, pallet fork, balance
wheel and hairspring under a dial and glass), a human ear in section (pinna, canal, eardrum, hammer, anvil,
stirrup, cochlea with hair cells, balance loops, nerve), a geyser (a cut-open block: groundwater, hot rock, water
chamber, a vent with a tight neck, an eruption column shown with `show_part`) and a hovercraft (lift fan, skirt,
air cushion, ducted thrust fans, rudders). Problems the previews found, each fixed in the system: a watch's escape
wheel turned smoothly like a fan → `step` spins jump a tooth and rest, `snap` swings flick between two stops; a
flat thing cut open lost half its dial → a flat object's cutaway lifts its lid (the shells above the filmed part)
and hero, macro, low-angle and cutaway shots never film it edge-on; hooked escape-wheel teeth drew spikes →
star-shaped outlines fan from their middle (outlines up to 64 points, rounder torus rings); "cut it open" came
after an auto-cut had already opened it → a machine is never opened before the plan's own cutaway, and that
cutaway stays open while later shots film its insides; "the door swings open" did not open it → a line that says
the filmed part opens opens it; a pale see-through air cushion was lost in its cutaway → caught by the contrast
check (it is now blue).

## Loop 6 results (3d-43-loop6): mechanical watch, human ear, geyser, hovercraft (16:9)

Render times on 2 cores: watch 11.4 min, ear 7.3 min, geyser 8.3 min, hovercraft 30.6 min (16:9, with the test suite sharing the CPU).

| Video | Anim | Phys | FX | Obj | Mat | Scene | Cam | Sync | Text |
|---|---|---|---|---|---|---|---|---|---|
| mechanical watch | 6 | 7 | 4 | 6 | 6 | 7 | 5 | 6 | 8 |
| human ear | 5 | 6 | 6 | 4 | 5 | 5 | 4 | 4 | 8 |
| geyser | 4 | 6 | 3 | 6 | 6 | 7 | 5 | 6 | 8 |
| hovercraft (16:9) | 6 | 6 | 5 | 7 | 7 | 6 | 6 | 6 | 8 |

Best: the hovercraft (sent in chat).

No better than loop 5: new small things (an ear, a watch) found new weak spots. What hurt most (fixed in 3d-44-loop7):
1. Camera + gate: the ear's cochlea and hair cells were tiny and the self review gave them 10/10 → a filmed part
   was padded to half its object (a 5 cm floor in macros): now a fifth of a small object; the shot check judges
   the filmed part itself (`MIN_PART`: a tenth of the frame), not the room framed around it.
2. Effects: the geyser's eruption was a white statue that popped in → plume parts (`puffs`) billow all the time
   and blast up out of their base when shown.
3. Objects: the watch's wheels were cheese discs and the ear's head block a sharp box → gears with 30+ teeth get
   an open rim, hub and spokes; `fillet`/`chamfer` on a plain box or cylinder makes it a CAD part (it was ignored).
   Also: the second hand's close-up cut the dial in half → a flat thing filmed on its top is not cut at all.
   Also: a still flat part (a cochlea's spiral, a dial) is filmed face-on, never edge-on.
4. Materials: the contrast check now measures colour difference as people see it (CIELAB, ΔE < 18 is "lost"),
   and 11 parts in 9 objects that melted into their casing got new colours (cochlea lilac, car engine block blue).
Still open: the geyser's vent close-up hides the top ground layer and leaves a tree floating; the hovercraft never
visibly lifts; its thrust streaks from behind look like laser beams.

## Loop 7 (3d-44-loop7): vacuum cleaner, kidneys, tree drinks water, Mars rover (16:9)

Four new objects built for it (vacuum cleaner, kidney with nephrons, oak tree in section, Mars rover with a
rocker-bogie). Render times on 4 cores: vacuum 6.2 min, kidneys 4.2 min, tree 4.5 min, Mars rover 5.0 min.

| Video | Anim | Phys | FX | Obj | Mat | Scene | Cam | Sync | Text |
|---|---|---|---|---|---|---|---|---|---|
| vacuum cleaner | 6 | 6 | 5 | 7 | 7 | 7 | 5 | 6 | 8 |
| kidneys | 5 | 6 | 6 | 6 | 7 | 6 | 4 | 5 | 8 |
| tree drinks water | 6 | 7 | 5 | 7 | 6 | 6 | 5 | 7 | 8 |
| Mars rover (16:9) | 5 | 6 | 5 | 7 | 5 | 5 | 6 | 6 | 8 |

Best: the tree (blue beads climb the xylem exactly on "like a chain of beads"). What hurt most (fixed in
3d-45-loop7fix):
1. A running flow turned its pipe fully see-through: the vacuum's filmed wand vanished and its hose became floating
   rings → a pipe that carries a flow is at most 65 % see-through (a glassy tube with the flow inside).
2. "Close-up on the leaves" was filmed from 21 m: three leaves spread round the crown made one big box, the tiny
   leaves were lost behind see-through crown puffs, and the self review passed it → the part check judges a
   spread-out group by its biggest piece (`part_too_small` → macro), and a macro on pieces merged in one part
   frames one piece (now 1.2 m from one leaf).
3. Mars had glassy blue crystals (they read as ice) → the planet surface gets red rocks; a look's props may carry
   their own params.
Also fixed while committing loops 3-6: a part framed with its whole swing may be half as big (never a speck); a flat
thing is never filmed edge-on, even when hidden from every side; a wheel's cleats and hub count as one wheel.
Still open: a small part on top of a big organ (the kidney's adrenal gland) gives 6 s of organ; the rover is one
cream colour; overview and ending shots are small in every loop; plain shapes for organic parts (an octagon leaf, a
pyramid gland); the vacuum's fan macro is a blurry haze; the tree's vapour is faint; the hovercraft never lifts.

## Where the next session continues

Stopped after loop 7 at the owner's request (no loop 8 started). Next session: loop 8 with NEW topics (none of the
28 above), starting with the "Still open" list of loop 7. Every loop plan is in plans/<slug>/.
