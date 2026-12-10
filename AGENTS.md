# StoryForge for any agent (Gemini, Jules, Codex, Claude)

StoryForge turns a script into a finished low poly 3D explainer video (MP4) on a CPU, with free software only.

## Setup and tests

```
bash tools/setup_env.sh            # packages, OpenGL, voices and models (fast when already done)
python -m pytest -q -n auto        # all tests; check pytest's own exit code
```

## Make videos: ONE command

1. For each topic make `plans/<slug>/` (slug = the topic in kebab-case, e.g. `hydraulic-jack`):
   * `script.txt` (needed): `[TITLE] ...`, then per shot `[SCENE] what we see` + `NARRATOR: one or two sentences`.
     Rules: `docs/SCRIPT_GUIDE.md`. Score it: `python -m storyforge.doctor plans/<slug>/script.txt` (aim 8+).
   * `plan.json` (optional, much better): objects and one camera shot per scene. Format and part names:
     `docs/PLAN_CHEATSHEET.md`, objects: `docs/CATALOG.md`. Check: `python -m storyforge.validate_plan plans/<slug>/plan.json`.
     Look before the long render: `python tools/preview.py plans/<slug>/plan.json plans/<slug>/script.txt --out work/preview/<slug>.jpg`
     (one still per shot, after the same shot checks the render uses).
   * `voice.wav` / `voice.mp3` (optional): your own recording of the exact script. No TTS, no pace limit.
2. Write the slugs, one per line, to a topics file (`#` = comment; extra options after `|`, e.g. `bridge | --long`).
3. `python -m storyforge.batch topics.txt --check` lists what to fix (missing objects, script problems).
4. `python -m storyforge.batch topics.txt --budget 90` makes them one after another. `--budget` (minutes) picks the
   size (1080p → 720p → 480p) and review rounds that fit on this CPU. Run it in the background.
5. A crash, timeout or shutdown loses nothing: run the same command again, it goes on where it stopped.

Out: `work/out/<slug>.mp4` + `.jpg` (thumbnail) + `.md` (title, description, hashtags), `work/out/batch.md`
(table), `work/out/logs/<slug>.log`. Only whole, checked files ever appear there.

## A missing object

`--check` says "the library has no 'X'". Design it as a JSON recipe in `storyforge/world/recipes/` following
`.claude/skills/design-object/SKILL.md` (blueprint first, real shapes, 12-100 parts), then check it with
`python tools/asset_qa.py --only X --out work/qa` and look at the sheet. Never ship a plain box stand-in.

## Rules

* Deliver videos in the chat or upload them. NEVER commit videos, images, audio, models, `work/` or `cache/`.
* Work on a branch, run the tests before every commit (a hook runs them too), small commits.
* Changing the look (shaders, camera, effects, objects): bump `RENDER_VERSION` in `storyforge/world/video.py`.
* Fix problems in the system (a checker, a builder rule, a camera rule), never for one video.
* Free licenses only (MIT, BSD, Apache 2.0, OFL, CC0). No API keys.
* Heavy imports (moderngl, onnxruntime, build123d) inside functions. Seeds from `zlib.crc32`, never `hash()`.
* More: `CLAUDE.md` (code map), `docs/ENGINE.md` (how the 3D engine works).
