---
name: make-batch
description: Make several StoryForge videos on one theme, one after another. Use for "/make-batch <n> <theme>", "make 5 videos about kitchen machines".
argument-hint: "<n> <theme> [same options as /make-video]"
---

# /make-batch <n> <theme>

1. Pick `n` topics in the theme. Skip topics already in `plans/` (`ls plans`) and pick ones whose machines are in
   `docs/CATALOG.md` (or worth one `design-object`). Show the list in one message, then start (don't wait).
2. Make each one with the `/make-video` steps (skill `make-video`), the same options for all. One render at a time
   (the CPU is shared). Commit `plans/<slug>/` after each video, so a stop loses nothing.
3. A video that fails twice: note the error, go on with the next one.
4. Vary them: different hooks, camera openings and music moods (the metadata warns about repeats).

Deliver each video in the chat as soon as it is done (make-video step 10; never in git).

Reply: a table (topic, delivered, title, length, wpm, render minutes), then the hashtags of each, then what still looks weak.
