"""Preview a plan in seconds: one still per shot (+ the ending) as a contact sheet, with no voice and no video.

    python tools/preview.py plans/<slug>/plan.json plans/<slug>/script.txt --out work/preview/<slug>.jpg
    python tools/preview.py ... --at 0.3,0.7          # two moments per shot
    python tools/preview.py ... --raw                 # the plan as written (without the pre-render shot check)

Word times are estimated (2.6 words a second), so a shot looks like the real render within a word or two. Use it
while writing a plan or designing an object: it is ~50x faster than a 480p render. Sheets stay local.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def fake_timeline(texts: list[str], wps: float = 2.6) -> dict:
    """Shot times from the word counts (what the voice would take), the same shape as a real timeline."""
    from storyforge import pipeline, render
    from storyforge.world.scene import END_OVERVIEW

    scenes, words, t = [], [], 0.0
    for k, text in enumerate(texts):
        ws = text.split()
        voice = max(1.0, len(ws) / wps)
        dur = render.snap(max(pipeline.MIN_SCENE_3D, pipeline.LEAD + voice + pipeline.TAIL_3D))
        for j, w in enumerate(ws):
            s = t + pipeline.LEAD + j / wps
            words.append({"w": w, "s": round(s, 3), "e": round(s + 0.9 / wps, 3)})
        scenes.append({"id": f"s{k + 1}", "start": round(t, 3), "dur": dur, "voice": round(voice, 3)})
        t += dur
    end = render.snap(END_OVERVIEW)
    return {"scenes": scenes, "words": words, "total": round(t + end, 3),
            "end": {"start": round(t, 3), "dur": end, "kind": "overview"}, "beats": {}}  # fmt: skip


def stills(plan: dict, texts: list[str], size=(270, 480), at=(0.6,), lang="en", check=True):
    """[(label, image)] for every shot at the given fractions, then the ending overview. check: the same
    pre-render shot check as the pipeline (framing, blocked views, labels), so the sheet shows the real render."""
    from storyforge.world import builder, checker, video
    from storyforge.world import plan as P
    from storyforge.world.labels import LabelMaker
    from storyforge.world.scene import World, freeze_layout

    builder.ensure_objects(plan)
    plan, _ = P.validate(plan, texts)
    freeze_layout(plan)
    tl = fake_timeline(texts)
    renderer, rsize, _ = video.make_renderer(size)
    out = []
    try:
        labels = LabelMaker((renderer.W, renderer.H), lang)

        def make_world(p):
            w = World(p, tl, (renderer.W, renderer.H), lang)
            w.upload(renderer)
            w.label_tex = labels
            return w

        if check:
            plan, report, _ = checker.check(
                plan,
                make_world,
                lambda w, i: renderer.render(w.frame(w.scenes[i]["start"] + w.scenes[i]["dur"] * 0.6, labels)),
                texts,
            )
            for line in report:
                print("🔧 " + line)
        world = make_world(plan)
        for i, sc in enumerate(world.scenes):
            for f in at:
                out.append((f"{i + 1}", renderer.render(world.frame(sc["start"] + sc["dur"] * f, labels))))
        e = tl["end"]
        out.append(("end", renderer.render(world.frame(e["start"] + e["dur"] * 0.55, labels))))
    finally:
        renderer.release()
    return plan, tl, out


def sheet(items, cols: int = 6):
    from PIL import Image, ImageDraw

    h, w = items[0][1].shape[:2]
    rows = (len(items) + cols - 1) // cols
    img = Image.new("RGB", (cols * w, rows * h), (10, 12, 16))
    d = ImageDraw.Draw(img)
    for k, (label, fr) in enumerate(items):
        x, y = (k % cols) * w, (k // cols) * h
        img.paste(Image.fromarray(fr), (x, y))
        d.rectangle((x, y, x + 34, y + 16), fill=(0, 0, 0))
        d.text((x + 4, y + 2), label, fill=(255, 214, 10))
    return img


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("plan")
    ap.add_argument("script")
    ap.add_argument("--out", default="work/preview/sheet.jpg")
    ap.add_argument("--at", default="0.6", help="moments in each shot, 0-1, comma separated")
    ap.add_argument("--size", default="270x480")
    ap.add_argument("--raw", action="store_true", help="skip the pre-render shot check")
    args = ap.parse_args(argv)

    import json
    import os

    os.environ.setdefault("STORYFORGE_FORCE_CPU", "1")
    from storyforge import config, paste

    config.init()
    parsed = paste.parse_lines(Path(args.script).read_text(encoding="utf-8"))
    texts = [" ".join(ln["text"] for ln in sc["lines"]) for sc in paste.to_scenes(parsed, "short")]
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    w, h = (int(x) for x in args.size.split("x"))
    at = tuple(float(x) for x in args.at.split(","))
    plan, tl, items = stills(plan, texts, (w, h), at, check=not args.raw)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet(items, cols=min(8, max(4, len(at) * 4))).save(out, quality=88)
    print(f"🖼️ {out} ({len(items)} stills)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
