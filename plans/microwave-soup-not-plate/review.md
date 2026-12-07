# Self review: Why the soup boils but the plate stays cold

Every shot scored 0-10 by `storyforge.review` (3D world + real frames); under 7 is fixed, 2 rounds at most. The 1 fps sheets Claude looked at stay local (`review_*.jpg` next to the video).

| Shot | Line | Words | Subject | Text | Interest | Clean | Changed |
|---|---|---|---|---|---|---|---|
| 1 | Why is your soup boiling, but the plate's still cold? | 10 | 10 | 10 | 10 | 10 |  |
| 2 | The answer's hiding behind this wall. It's called the mag… | 10 | 10 | 10 | 10 | 10 |  |
| 3 | In 1945, Percy Spencer's candy bar melted next to one. | 10 | 10 | 10 | 10 | 10 |  |
| 4 | It fires invisible waves. They bounce off the metal walls… | 10 | 10 | 10 | 10 | 10 |  |
| 5 | But here's the weird part. The waves don't heat the soup.… | 10 | 7 | 10 | 10 | 10 |  |
| 6 | Each water molecule flips back and forth, two and a half… | 10 | 10 | 10 | 10 | 10 |  |
| 7 | Think of rubbing your hands together on a cold day. All t… | 10 | 7 | 10 | 10 | 10 |  |
| 8 | In two minutes, your soup hits 74 degrees. | 10 | 10 | 10 | 10 | 10 |  |
| 9 | The plate has almost no water. That's why the waves fly r… | 10 | 10 | 10 | 10 | 10 |  |
| 10 | Which one would heat faster, an ice cube or water? | 10 | 10 | 10 | 10 | 10 |  |

## Rounds

* Round 1: every shot 7+

## Claude's look

Read the 1 fps sheets (2 preview rounds). What the engine scores missed, and what was fixed (system first):

* Round 1, shot 3: the magnetron and the candy bar were not in the picture (props on the floor, too small). System:
  `prop_problems` (a named prop must be seen). Plan: a bench, the tube and the bar on it, an orbit on Percy.
* Round 1, shots 5-7: the three water molecules overlapped. System: copies are spaced at least one copy apart.
* Round 1, ending: the overview flew through the 1945 stage and odd counters. System: the overview skips past-only
  places.
* Round 2, shot 6: the macro shot went black between two blue water shots. System: micro worlds keep their backdrop.
* Round 2, ending: the A or B question vanished 2 s before the end, and a caption showed under the buttons fading in.
  System: the question stays to the last frame; a caption hides when a card comes in.
* Still weak: shot 7 shows the rubbing-hands analogy only as glowing molecules (no hands); the molecules are small in
  the tall frame (subject 7/10).
