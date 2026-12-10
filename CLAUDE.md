# StoryForge

Makes low poly 3D "how it works" explainer videos (machines, science, inventions, documentaries) for YouTube Shorts,
TikTok, Instagram and long YouTube. Claude writes the script and the scene plan; the Python engine renders the 3D world
(moderngl), speaks the narration (Kokoro), adds captions, music and sound, and exports a finished MP4. Free software
only, no API keys, runs on a CPU. The owner is a beginner coder: explain things simply, in short sentences.

## Start of every session

Work from `main`: one feature branch per task, merge it back into `main`. Videos are delivered in the chat,
never stored in git (no branch, no release, no thumbnails or contact sheets).

```
bash tools/setup_env.sh          # packages, OpenGL, voices and models into cache/ (fast when already done)
python -m pytest -q -n auto      # all tests (CPU only, no network)
```

Make a video: `/make-video <topic>` (skill). Many: `/make-batch <n> <theme>`, which runs ONE command:
`python -m storyforge.batch topics.txt --budget <min>` (resumes after a stop). Other agents: `AGENTS.md`.

## Ponytail rules (always on; skill: `.claude/skills/ponytail`, audit: `/ponytail-audit`)

You are a lazy senior developer. The best code is the code never written. Solve the whole problem with the least new
code. End your reply with one or two lines: what you skipped or did not check, and any risk the user must know.

* Before you write: read the task and the code it touches. List every place the change must reach (callers, tests,
  fixtures, config, exports) and what it could break for users. That is scope. Extra features are not.
* Take the first option that fully works: 1. does it need to exist? 2. already in this codebase? 3. standard library
  or platform? 4. an installed dependency? 5. one clear line? 6. otherwise the minimum code that works.
* Be lazy about the solution, never about the change: finish callers, tests and fixtures. No abstraction, wrapper,
  option, config or "for later" code nobody asked for. Deletion beats addition. Keep the existing structure.
* Comment only the why, in one line. Bug fix: grep every caller, fix the root cause once in the shared code.
* Moved or merged code keeps its error handling and validation. Equal size: take the one correct on edge cases.
* New non-trivial logic leaves one small test or assert-based self-check. A known limit gets
  `# shortcut: <the limit>, <when to upgrade>`.
* Never cut: validation at trust boundaries, error handling that prevents data loss, security, anything asked for.

## Code map (open only the files you need)

| Task | Files |
|---|---|
| Batch (many videos, budget, resume) | `storyforge/batch.py`, `media.py` (whole clips only, helpers die with their parent) |
| Whole pipeline, resume | `storyforge/pipeline.py` (`Pipeline`: plan → voice → timeline → render → sound → export), `make.py` (CLI), `project.py` (episodes, `state.json`, `EpisodeOptions`) |
| Script text | `docs/SCRIPT_GUIDE.md` (the 7 rules), `paste.py` (read `[TITLE]/[SCENE]/NARRATOR:`), `script.py`, `doctor.py` (offline score, `python -m storyforge.doctor`), `beats.py`, `formats.py` (6 formats) |
| Plan | `world/plan.py` (`validate` auto-fixes + lists fixes), `world/planner.py` (offline planner), `world/examples.py`, `docs/PLAN_CHEATSHEET.md` |
| Look, shadows, flicker | `world/gl.py` (shaders, shadows, SSAO, bloom, grade, instancing), `world/scene.py` (`World.frame`, cameras, framing, visibility), `world/video.py` (frames → FFmpeg, `RENDER_VERSION`) |
| Objects, machines | `world/mesh.py` (shapes), `world/assets.py` + `assets_more.py` (library), `world/machines.py`, `world/kit.py`, `world/builder.py` (JSON recipes), `world/recipes/`, `world/cad.py` (build123d), `world/imported.py` + `world/packs.py` (CC0 models) |
| Object checks | `world/quality.py` (every object), `world/sense.py` (physics sense), `tools/asset_qa.py` (contact sheets) |
| Places | `world/settings.py` (rooms), `world/city.py` (city district), `world/presets.py`, `world/decor.py`, `world/logic.py` (pipes, grounding) |
| Shot checks | `world/checker.py` (framing, logic, brightness jumps), `validate_plan.py` (plan vs real names and words) |
| Voice, sound | `audio/tts.py` (clause by clause, pauses), `audio/align.py` (word times), `audio/music.py` (beds, SFX, mix, loudness), `docs/VOICES.md` |
| Captions, export | `captions.py` (ASS, Farsi RTL), `world/labels.py`, `publish.py` (thumbnail, metadata), `render.py` (join) |
| Share a video | skills `make-video`, `make-batch`: the MP4 + thumbnail are sent in the chat (`SendUserFile`), never stored in git |
| Tests | `tests/` (CPU only; 3D tests draw with Mesa) |

More: `docs/ENGINE.md` (how the 3D engine works), `docs/CHANGELOG.md` (every round's notes),
`docs/PLAN_CHEATSHEET.md` (plan format and exact part names). Folder rules load from `.claude/rules/`.

## Folders

`storyforge/` engine · `tools/` scripts · `docs/` guides · `tests/` · `plans/<slug>/` (script.txt, plan.json of each
video) · `.claude/skills/` · `cache/` (downloads, gitignored) · `work/` (episodes and renders, gitignored).

## Rules Claude breaks most often

1. Fix problems in the SYSTEM (a checker, a builder helper, a camera rule), never for one object or topic.
2. Run the tests and check their exit code before every commit (a hook does it too). Small commits, clear messages.
3. Changing the look: bump `storyforge/world/video.py` `RENDER_VERSION` (the commit hook checks).
4. Never commit or push videos, thumbnails, contact sheets, audio, models or `work/`/`cache/` (the hook checks).
5. Free and permissive only: Apache 2.0, MIT, BSD, OFL, CC0. Never non-commercial licenses.
6. Never dead-end: every external step has a fallback or a clear error (what went wrong, what to do).
   A missing voice stops with the blocked URL; never a silent video.
7. Heavy imports (moderngl, onnxruntime, build123d) go inside functions, so `import storyforge` stays fast.
8. Resume: every step writes to the episode folder and marks `state.json`; writes are atomic (temp file + rename).
9. Determinism: `zlib.crc32` seeds, never `hash()`; a frame depends only on its time T.
10. Never use `str.replace` with a slice that can be empty. Never a spawn/forkserver pool: run helpers as
    `python -m ...` subprocesses.
11. Messages: simple English, step numbers and emoji (`🎬 Scene 4/12 ✅`). Errors: what went wrong + what to do.
