# Director pass proof videos (Dec 2026)

Three videos remade with the `/make-video` steps and NEW scripts: script (doctor 10/10), plan (validated), 480p
preview, the self review at 1 fps (`review.md`, sheets stay local), fixes (system first), 1080p final. The MP4s and
thumbnails were sent in the chat and are not stored in git. Here: the scripts and the review tables (text only).
Plans and meta: `plans/<slug>/`.

| Video | Format | Length | Pace (while speaking) | Preview (480p) | Final (1080p) | Claude tokens (rough) |
|---|---|---|---|---|---|---|
| Why the soup boils but the plate stays cold | how it works, 9:16, en (bm_fable) | 65 s | 154 wpm | 3:36 + 3:30 | 6:33 | ~60k |
| چرا پشت یخچال داغ است؟ (why is the back of a fridge hot?) | how it works, 9:16, fa (piper amir) | 58 s | 152 wpm | 5:06 | 6:25 | ~45k |
| The Tower 9 Elevator File | documentary, 16:9, city at night, speed counter, A/B ending | 78 s | 155 wpm | 15:53* + 6:02 | 16:36* | ~120k |

Computer: 4 CPU cores, no GPU (Mesa llvmpipe). Times are wall-clock minutes:seconds for the whole run (voice,
checks, self review, render, sound, join). *Shared the CPU with the full test suite (alone, a Tower preview took
6:02). The Tower took 2 previews and 2 finals: its sheets found the most system problems. Tokens: what Claude read
and wrote for that video (script, plan, the review sheets, fixes, meta), counted roughly; the system fixes are
counted under the video that showed them.

Files: `*_script.txt` (the narration), `*_review.md` (the self-review table and Claude's notes per video).

## What the review sheets showed, and the fixes (all in the system)

1. A prop the line names (the magnetron, the candy bar) was too small or out of the picture: named props must be
   seen at their word (`checker.prop_problems`) and join the shot's framing. A far prop no longer flips the camera
   between "closer" and "back" forever.
2. Copies of a part (three water molecules) overlapped: copies are spaced at least one copy apart.
3. The ending overview flew through the 1945 history stage: the overview skips past-only places.
4. A macro shot inside the micro world went black: micro worlds keep their own backdrop.
5. The A or B question vanished 2 s before the end, and a caption showed under the buttons: the question stays to
   the last frame; a caption hides when a card comes in.
6. Farsi: "پشت" (back) and the Farsi promise words were not understood by the validator and the doctor.
7. Lit tower windows were giant glowing slabs right by the lens: a facade within 10 m of the camera has dark
   windows, fading in to 20 m.
8. The thumbnail picked a shot that did not show what the title asks: the thumbnail is the shot whose line shares
   the most words with the title.
9. "and a half" in numbers was not counted as said by the plan validator.

10. Tower shot 11 (Otis, 1854): a long rope's middle was off screen, so the camera glided up to it and lost the car;
    "aim again" changed nothing for 3 rounds. A part now counts as seen when a piece of it fills 3 % of the frame
    (`checker.piece_seen`), "aim again" drops the glide, and the checks judge the part the camera glided to.
11. Tower shot 8: a wide city orbit for "each rope could hold the whole car" (the car a few pixels big): the 3 % rule
    sends the camera to the ropes and the car.
12. Tower shot 3: "one passenger" was inside the closed car. A rider counts only when the camera goes to them, the
    car walls in front turn to glass, and a follow shot keeps following while it glides (the box is where the part
    is now: `World.then_box`).
13. "Camera back" (cut off) and "camera closer" (mostly empty) cancelled out every round: never both in one fix.

## Still weak

* Microwave: shot 7 (rubbing your hands) shows only glowing molecules, no hands; the molecules are small in 9:16.
* Fridge: shot 7 (the spray analogy) has no spray can; the gas loop in shot 2 is thin in 9:16.
* Tower: close shots in the shaft are dark; in shot 3 the passenger reads as a glowing car roof from above; Otis is
  small on the 1854 stage; the ending shows the city more than the tower.
