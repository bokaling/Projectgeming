---
paths:
  - "tests/**"
---
# Rules for tests

* CPU only, no network (mock it). 3D tests draw with Mesa and skip without OpenGL.
* Run `python -m pytest -q -n auto` and check ITS exit code (not a piped `tail`).
* Every new check gets a test. Tests that register objects restore `assets.REGISTRY`/`ALIASES`.
