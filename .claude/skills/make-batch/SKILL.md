---
name: make-batch
description: Make several StoryForge videos on one theme, one after another. Use for "/make-batch <n> <theme>", "make 5 videos about kitchen machines".
argument-hint: "<n> <theme> [same options as /make-video]"
---

# /make-batch <n> <theme>

1. Pick `n` topics in the theme. Skip topics already in `plans/` (`ls plans`). Show the list in one message, then
   start (don't wait).
2. For each topic write `plans/<slug>/script.txt` (and `plan.json`) with the `/make-video` steps 1-4; a missing
   object gets a recipe (skill `design-object`). Own voice: put `voice.wav` (or .mp3) in the same folder.
3. One command for all of them: write the topics (one per line) to `work/topics.txt`, check, then run:
   `python -m storyforge.batch work/topics.txt --check` → fix what it lists, then
   `python -m storyforge.batch work/topics.txt --budget <minutes>` (run it in the background; it resumes after a
   stop: run the same command again). Videos land in `work/out/` with a thumbnail and metadata next to each.
4. Commit `plans/<slug>/` (never the videos). Vary them: different hooks, openings and music moods.

Deliver each video in the chat as soon as it is done (make-video step 10; never in git).

Reply: a table (topic, delivered, title, length, wpm, render minutes), then the hashtags of each, then what still looks weak.
