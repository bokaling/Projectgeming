"""A render helper: `python -m storyforge.world.render_worker job.json` draws its share of a video's clips.

`Pipeline.render_clips` starts one per core. Each draws whole clips (a frame depends only on its time), so the
video is the same as from one process, about 1.7x faster on a 4-core CPU.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(job_path: str) -> int:
    from .. import config  # noqa: PLC0415
    from . import builder, video  # noqa: PLC0415
    from .labels import LabelMaker  # noqa: PLC0415
    from .scene import World  # noqa: PLC0415

    config.init()
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    plan, size, lang = job["plan"], tuple(job["size"]), job["lang"]
    builder.ensure_objects(plan)  # machines the main process built from the kit exist only in its memory
    renderer, rsize, _ = video.make_renderer(size)
    try:
        world = World(plan, job["tl"], rsize, lang)
        world.upload(renderer)
        labels = LabelMaker((renderer.W, renderer.H), lang)
        for s in job["spans"]:
            card = {"text": s["card"], "lang": lang} if s["card"] else None
            video.render_span(world, renderer, labels, s["t0"], s["t1"], Path(s["out"]), size, s["vf"], card=card)
    finally:
        renderer.release()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
