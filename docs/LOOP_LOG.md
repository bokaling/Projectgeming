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

## Where the next session continues

Phase 1 is in progress. Next: the before/after of bicycle gears and toilet siphon with the new engine, then the
remaining areas (materials and subject pop, self-review gates), then
Phase 2 loop 1.
