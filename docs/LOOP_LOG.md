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

## Where the next session continues

Loop 2 is rendering (batch in /home/user/pg-visual, work/out-loop2). Next: judge the 4 videos (1 fps sheets +
motion strips), score them, fix the system, log the table here, send the best. Then loop 3 with NEW topics (ideas:
lightning, a bee's flight, a hydroelectric dam, a camera lens, a 3D printer).
