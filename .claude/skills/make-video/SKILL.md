---
name: make-video
description: Make one finished StoryForge video from a topic (script, plan, render, title, hashtags, upload). Use for "/make-video <topic>", "make a video about…", "explain how X works".
argument-hint: "<topic> [format=howitworks|documentary|story] [lang=en|fa] [length=short|long] [aspect=9:16|16:9] [time=day|sunset|night] [series=yes|no]"
---

# /make-video <topic>

Defaults: format howitworks, lang en, length short, aspect 9:16, time day, series no. `<slug>` = the topic in
kebab-case. Tell the user each step in one short line (`🎬 3/10 Plan ✅`).

| Option | Engine |
|---|---|
| format | `--format how_it_works` / `documentary` / `story` |
| lang | `--lang en` / `fa` (Farsi voice: piper amir) |
| length / aspect | short 9:16 = nothing. 16:9 = `--long` (add `--seconds 60` for a short 16:9) |
| time | plan `"time": "day\|sunset\|night"` (the script must say night/sunset) |
| series | `doctor --series`, render `--end-card` (last part: `--final`) |

1. **Setup** (once a session): `bash tools/setup_env.sh`.
2. **Read** `docs/SCRIPT_GUIDE.md`, `docs/PLAN_CHEATSHEET.md`, and in `docs/CATALOG.md` the assets for the topic.
3. **Script** `plans/<slug>/script.txt` (`[TITLE]`, `[SCENE]`, `NARRATOR:`): 3 hooks, pick one, write it.
   `python -m storyforge.doctor plans/<slug>/script.txt [--format documentary] [--series]`. Rewrite every rule under
   7 (2 rewrites at most).
4. **Plan** `plans/<slug>/plan.json`: one scene per `[SCENE]`, only names from CATALOG.md (missing object: skill
   `design-object`). Viral extras only when the script says the numbers: `hud`, `countdown`, `choice` (A/B ending).
5. **Validate**: `python -m storyforge.validate_plan plans/<slug>/plan.json --script plans/<slug>/script.txt`. Fix
   every line it prints. Quick stills (a few minutes, the same shot checks as the render):
   `python tools/preview.py plans/<slug>/plan.json plans/<slug>/script.txt --out work/preview/<slug>.jpg`; look.
6. **Preview**: `python -m storyforge.make --script plans/<slug>/script.txt --plan plans/<slug>/plan.json --res 480p
   <options>`. It prints the video path. The engine scores every shot 0-10 (words, subject, text, interest, clean),
   fixes shots under 7 itself (2 rounds) and writes `plans/<slug>/review.md`; the 1 fps sheets `review_01.jpg…`
   (the words said under each frame) are next to the video (local only, never committed).
7. **Look** at every review sheet (Read them) with review.md. Score each shot by eye on the same 5 things. Under 7
   (the picture doesn't show the words, subject small or cut off, text hard to read, nothing moves, floating,
   clipping, ghosts, overlaps): fix that scene in plan.json, preview again (only changed shots re-render). 2 rounds
   at most. Write each change and why under `## Claude's look` at the end of review.md (kept on the next run).
8. **Final**: the same command with `--res 1080p --out work/out/<slug>.mp4`.
9. **Meta** `plans/<slug>/meta.json`: `{"title", "description" (2-3 lines + the comment question), "hashtags":
   {"youtube", "tiktok", "instagram", "facebook", "snapchat"} (5-8 each, topic first), "thumbnail": the
   thumbnail_*.jpg next to the video}`. Title ≤ 60 chars, a question or a surprise; Farsi video = Farsi meta.
10. **Save + deliver**: commit `plans/<slug>/` (text only: script, plan, meta, review.md). Send the MP4 and the
    thumbnail to the user in the chat with the file-sending tool (`SendUserFile`, `display: attach`). No such
    tool: upload them to a temporary host outside the repo (check it answers with `curl -I` first), give the link,
    and delete the upload once the user says it is downloaded. NEVER commit, push or attach a video or thumbnail
    anywhere in the repo (no branch, no release): the repo is public. The commit hook blocks it.

Reply: the video in the chat (or the temporary link), title, description, hashtags per platform, pace (wpm),
length, render time. Then one line: what still looks weak.
