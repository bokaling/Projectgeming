# Self review: The Tower 9 Elevator File

Every shot scored 0-10 by `storyforge.review` (3D world + real frames); under 7 is fixed, 2 rounds at most. The 1 fps sheets Claude looked at stay local (`review_*.jpg` next to the video).

| Shot | Line | Words | Subject | Text | Interest | Clean | Changed |
|---|---|---|---|---|---|---|---|
| 1 | What happens when an elevator rope snaps at floor thirty? | 10 | 10 | 10 | 10 | 10 |  |
| 2 | The answer's hiding in this shaft. Tower 9 is made up, bu… | 10 | 10 | 10 | 8 | 10 |  |
| 3 | It's midnight. One passenger rides up at 2.5 meters a sec… | 10 | 7 | 10 | 10 | 10 |  |
| 4 | On the roof, a motor turns a grooved wheel called the she… | 10 | 10 | 10 | 10 | 10 |  |
| 5 | Four steel ropes run over it, and the car hangs from them. | 10 | 10 | 10 | 10 | 10 |  |
| 6 | A heavy counterweight hangs on the other side, so the mot… | 10 | 4 → 7 | 10 | 10 | 10 | round 1: whole object in the safe area |
| 7 | Then, at floor thirty, one rope snaps. | 10 | 10 | 10 | 10 | 10 |  |
| 8 | But here's the weird part. Each rope could hold the whole… | 10 | 10 | 10 | 10 | 10 |  |
| 9 | And if all four broke, the speed governor is watching. | 10 | 10 | 10 | 10 | 10 |  |
| 10 | Too fast, and it trips the safety brakes. They squeeze th… | 10 | 10 | 10 | 10 | 10 |  |
| 11 | In 1854, Elisha Otis cut his own rope, on stage. | 10 | 7 | 10 | 10 | 10 |  |
| 12 | So the car stops with a hard jolt. That's why a snapped r… | 10 | 10 | 10 | 10 | 10 |  |
| 13 | Would you ride Tower 9's elevator tonight? | 10 | 10 | 10 | 10 | 10 |  |

## Rounds

* Round 1: shot 6: cut_off, mostly_empty
* Round 2: every shot 7+

## Claude's look

Read the 1 fps sheets (2 previews at 480p, 2 finals). What the engine scores missed, and what was fixed (system
first):

* Preview 1: lit tower windows right by the lens were giant glowing slabs. System: a facade within 10 m of the
  camera keeps its windows dark (fades in to 20 m).
* Preview 1, shot 11 (Otis, 1854): the camera glided up to the cut rope and lost the car; "aim again" changed
  nothing in 3 review rounds. System: a part counts as seen when a piece of it fills 3 % of the frame (a long rope's
  middle can be off screen); "aim again" drops the glide; the checks judge the part the camera glided to.
* Preview 1, shot 8: a wide city orbit for "each rope could hold the whole car" (the car a few pixels big). System:
  the same 3 % rule sends the camera to the ropes and the car.
* Preview 1, shot 3: "one passenger" was never seen (inside the closed car). System: a rider counts only when the
  camera goes to them; the car walls in front of them turn to glass; a follow shot keeps following while it glides.
* Preview 2, shot 3: the glide aimed at where the car had been (2 s of black). System: the glide box is where the
  part is now (`World.then_box`), moving parts are tested where they are.
* Final 1, shots 3 and 11: "camera back" (cut off) and "camera closer" (mostly empty) cancelled out every round.
  System: never closer and back in one fix.
* Still weak: close shots in the shaft are dark; in shot 3 the passenger reads as a glowing car roof from above;
  Otis is small on the stage; the ending shows the city more than the tower.
