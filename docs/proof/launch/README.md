# Launch proof videos (Dec 2026)

Three videos made with the `/make-video` steps: script (scored), plan (validated), 480p preview, look at the
contact sheet, fix, 1080p final, meta.json, upload. Plans and meta: `plans/<slug>/`. The MP4s are on the
`videos` branch (GitHub Releases are refused for cloud sessions).

| Video | Format | Length | Preview (480p) | Final (1080p) | Download |
|---|---|---|---|---|---|
| Why your microwave heats the soup but not the plate | how it works, 9:16, en | 43 s | 3:34 | 5:39 | [MP4](https://github.com/bokaling/Projectgeming/raw/videos/microwave-soup-not-plate/microwave-soup-not-plate.mp4) |
| The Tower 9 Elevator File | documentary, 16:9, city at night, speed counter, A/B ending | 89 s | 6:30 + 3:45 (round 2) | 9:21 | [MP4](https://github.com/bokaling/Projectgeming/raw/videos/tower-9-elevator-file/tower-9-elevator-file.mp4) |
| چرا پشت یخچال گرم است؟ (why is the back of a fridge warm?) | how it works, 9:16, fa | 41 s | 2:14 | 3:43 | [MP4](https://github.com/bokaling/Projectgeming/raw/videos/fridge-back-warm-fa/fridge-back-warm-fa.mp4) |

Computer: 4 CPU cores, no GPU (Mesa llvmpipe). Times are minutes:seconds for the whole run (voice, checks,
render, sound, join). Claude tokens per video, roughly: about 30k (5-8k written: script, plan, fixes, meta; the rest
reading the guides, the catalog lines and 2-4 contact sheets).

## Script scores (`python -m storyforge.doctor`)

All three score 10/10 on every rule. Rewrites: Tower 9 once (the second sentence didn't keep the promise), the
Farsi script once (the answer moved right before the question).

## Voice timing (word times vs the real audio)

| Video | Words with speech under them | Pace while speaking | Pauses over 0.3 s |
|---|---|---|---|
| Microwave (kokoro am_fenrir) | 117/118 | 275 wpm | 12 |
| Tower 9 (kokoro bm_fable) | 182/183 | 181 wpm | 23 |
| Farsi (piper amir) | 87/88 | 187 wpm | 10 |

## What the contact sheets showed, and the fixes (all in the system)

1. Wide shots hid the microwave waves: the rings were 3 mm thick (under a pixel). Effect lines now stay about 2 px
   thick, and a wide shot with a flow is filmed from the side where the flow shows.
2. Steam over a soup bowl was one giant glassy ball: steam is now sized to the part it rises from.
3. The magnetron hero shot was framed around its long bracket: a kit's bracket or frame (> 2.2 × the part) stays a
   ghost.
4. Counters showed "28.0 °C": whole plan values count in whole numbers.
5. The thumbnail's EP badge sat on the speed counter: thumbnails carry no live counters.
6. Farsi: "4 °C" came out as "C° 4" (every string was laid out right to left): Latin text stays left to right.
   The script doctor learned Farsi words. A Farsi title never matched its own episode, so a re-render made a new
   episode: titles now match in any language.

Plan fixes (the look-and-fix step): microwave shot 3 films the cavity, the last shot x-rays the casing; Tower 9
shot 1 is the lit car, the snap is filmed at the sheave, shot 8 is a wide orbit, line 9 no longer names the car
(the glide went behind a wall); the Farsi compressor is a close-up (its hero cut was a black blob).

## Still weak

* Camera flights between elevator shots pass through walls and slabs for about a second.
* The micro world (water molecules) has a brown "inside the food" floor with floating bits: fine for soup, odd
  for other liquids.
* The fridge compressor's hero cut reads as a black blob; close-ups work.
* Steam puffs are faceted low-poly balls (they read as steam only while moving).
* am_fenrir is fast (275 wpm while speaking); bm_fable is calmer.
