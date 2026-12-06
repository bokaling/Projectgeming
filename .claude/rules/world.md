---
paths:
  - "storyforge/world/**"
  - "tools/asset_qa.py"
---
# Rules for the 3D engine (storyforge/world/)

How the engine works: `docs/ENGINE.md`. History of every fix: `docs/CHANGELOG.md`.

* Fix problems in the SYSTEM (a checker, a builder helper, a camera rule), never for one object or topic.
* Changing the look (shaders, camera, captions, labels, effects): bump `video.RENDER_VERSION`, or old clips are reused.
* Determinism: seeds from `zlib.crc32`, never `hash()`; a frame depends only on T.
* GPU drivers drop unused shader inputs/uniforms: bind through `Renderer.vertex_array`, set with `set_uniform`.
  GLSL locals may not shadow each other.
* moderngl `depth_mask` is a framebuffer setting (`fbo.depth_mask`); `ctx.depth_mask` silently does nothing.
* Back faces are drawn (cutaways show the inside). Shells in the way go x-ray, never the object the camera leaves.
* Frame by what you SEE: `World.solid_bounds`, not the model box (chains, cables). A hero/macro shot frames ONE
  member of a part group; checks must judge what the shot really draws.
* Ropes are cropped to the load end only if the part fills its length (measure with triangle spans).
* Holders (counter, desk, table, ceiling panel) are never left out of a shot: a floating object is worse.
* A see-through ghost near the lens is a white haze: cut it with the hero plane, never fade it.
* Night needs a warm light ON the subject (`World._night_key`), not only a darker grade.
* Visibility (what a shot leaves out) is decided once per shot (`_shot_vis`), never per frame: no pops.
* Culling distance scales with the camera distance. Beams and air particles never near the lens.
* `plan.validate` must be idempotent (drift changes every fingerprint = full re-render).
* A debug still needs `world.upload(renderer)` first, or the frame is black.
* A renderer reused for a new world drops old city buffers (`Renderer.drop_instances("city:")`).
* Tests that register objects restore `assets.REGISTRY`/`ALIASES`.
* No-AI planner word matching: the longest name wins; verb-like aliases are skipped; preset keywords are counted,
  never first-match.
