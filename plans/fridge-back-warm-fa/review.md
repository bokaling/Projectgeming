# Self review: چرا پشت یخچال داغ است؟

Every shot scored 0-10 by `storyforge.review` (3D world + real frames); under 7 is fixed, 2 rounds at most. The 1 fps sheets Claude looked at stay local (`review_*.jpg` next to the video).

| Shot | Line | Words | Subject | Text | Interest | Clean | Changed |
|---|---|---|---|---|---|---|---|
| 1 | چرا پشت یخچال داغ است، وقتی داخلش سرد است؟ | 10 | 10 | 10 | 10 | 10 |  |
| 2 | جوابش در یک لوله‌ی باریک است. این لوله دور تا دور یخچال م… | 10 | 10 | 10 | 10 | 10 |  |
| 3 | پایین یخچال، یک کمپرسور کوچک گاز را محکم فشار می‌دهد. | 10 | 10 | 10 | 10 | 10 |  |
| 4 | گاز فشرده داغ می‌شود، تا ۴۵ درجه. بعد به کویل‌های پشت یخچ… | 10 | 10 | 10 | 10 | 10 |  |
| 5 | اما نکته‌ی عجیب اینجاست. یخچال اصلاً سرما نمی‌سازد. | 10 | 10 | 10 | 10 | 10 |  |
| 6 | داخل یخچال، گاز ناگهان باز می‌شود و یخ می‌کند. | 10 | 10 | 10 | 10 | 10 |  |
| 7 | درست مثل اسپری، که وقتی می‌پاشی دستت سرد می‌شود. | 10 | 10 | 10 | 10 | 10 |  |
| 8 | این گاز سرد، گرمای شیر و میوه را می‌گیرد. غذا تا ۴ درجه خ… | 10 | 10 | 10 | 10 | 10 |  |
| 9 | بعد کمپرسور همان گرما را به پشت یخچال می‌برد. برای همین پ… | 10 | 10 | 10 | 10 | 10 |  |
| 10 | به نظر تو، اگر در یخچال باز بماند، آشپزخانه خنک‌تر می‌شود… | 10 | 10 | 10 | 10 | 10 |  |

## Rounds

* Round 1: every shot 7+

## Claude's look

Read the 1 fps sheets (the 480p preview and the final). What the engine scores missed, and what was fixed
(system first):

* Hook: the validator did not see that "پشت" (back) promises the back of the fridge, and the doctor did not see a
  Farsi promise. System: Farsi back and promise words in `validate_plan` and `doctor`.
* Preview: one x-ray for the whole video hid the open door in shots 5 and 10 (the food and the light). Plan: each
  shot x-rays on its own, shots 5 and 10 stay solid with the door open toward the camera.
* Final: the thumbnail picked a shot that did not show what the title asks. System: the thumbnail is the shot
  whose line matches the title words (`pipeline.thumb_shot`), so it shows the glowing hot coils.
* Still weak: shot 7 (the spray analogy) has no spray can, only the cold gas; the loop flow in shot 2 is thin at
  9:16.
