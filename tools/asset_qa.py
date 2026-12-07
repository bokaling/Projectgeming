"""Asset QA: a 4-angle turntable picture of EVERY library object + the quality checks, as small contact sheets.

    python tools/asset_qa.py                 # all objects → work/asset_qa/sheet_01.jpg … + report.md (local)
    python tools/asset_qa.py --only jet_engine,car --out /tmp/qa
    python tools/asset_qa.py --only elevator.governor,fridge.compressor --out work/qa   # key parts alone

Each row: the name (red when a check failed), then front 3/4, side, back 3/4 and from above, with the working parts
moving a little (so wrong axes show). The checks are storyforge.world.quality.check (orientation, housing, mesh,
placement, real size). Look at the sheets: a misaligned, blocky or floating object is easy to spot.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

VIEWS = ((35.0, 18.0), (100.0, 8.0), (215.0, 24.0), (35.0, 62.0))  # azimuth, elevation (degrees)


def turntable(renderer, model, size: int, lift: float = 0.5) -> list[np.ndarray]:
    """Four pictures of one model on the light studio look (the parts moving at a fixed moment)."""
    from storyforge.world import gl, motion, presets
    from storyforge.world.scene import SHINE

    lo, hi = model.bounds()
    c = (lo + hi) / 2
    rad = float(np.linalg.norm(hi - lo)) / 2 + 1e-3
    st = {
        "spin_on": True,
        "spin": 0.7 * 2 * math.pi,
        "lift": lift,  # a key part alone: at rest (its box is where it is drawn)
        "open": 0.0,
        "opens": {},
        "fills": {},
        "fill": 1.0,
        "light": 1.0,
    }
    keys = []
    for i, p in enumerate(model.parts):
        k = f"qa{id(model)}_{i}"
        renderer.upload(k, p.geo)
        keys.append(k)
    draws = []
    for i, p in enumerate(model.parts):
        mat = np.eye(4, dtype=np.float32)
        for mo in p.motion if isinstance(p.motion, list) else [p.motion] if p.motion else []:
            mm, _, _ = motion.evaluate(p, st, 0.7, mo)
            if mm is not None:
                mat = mm @ mat
        draws.append(
            gl.Draw(
                keys[i],
                mat,
                gl.hex_rgb(p.color),
                p.emissive,
                p.opacity,
                None,
                tuple(max(0.05, x * 0.45) for x in gl.hex_rgb(p.color)),
                False,
                shine=SHINE.get(p.material, 0.0),
                additive=p.kind == "beam",
            )
        )
    out = []
    for az, el in VIEWS:
        ra, re_ = math.radians(az), math.radians(el)
        v = np.array([math.sin(ra) * math.cos(re_), math.sin(re_), math.cos(ra) * math.cos(re_)])
        eye = c + v * (rad / math.sin(math.radians(17)))
        out.append(
            renderer.render(
                gl.Frame(
                    eye=tuple(eye),
                    target=tuple(c),
                    fov=36.0,
                    draws=draws,
                    focus=tuple(c),
                    focus_radius=rad * 1.6,
                    grid_center=(c[0], c[2]),
                    style=dict(presets.LOOKS["studio_light"]),
                )
            )
        )
    return out


def main(argv: list[str] | None = None) -> int:
    from PIL import Image, ImageDraw, ImageFont

    from storyforge.world import assets, gl, quality

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "work" / "asset_qa"))  # local only, never in git
    ap.add_argument("--only", default="", help="comma separated object names")
    ap.add_argument("--size", type=int, default=112, help="pixels per view")
    ap.add_argument("--rows", type=int, default=12, help="objects per sheet")
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    names = [n.strip() for n in args.only.split(",") if n.strip()] or sorted(assets.REGISTRY)
    r = gl.Renderer((args.size, args.size), msaa=4, shadow_size=512, shadow_taps=3)
    font = ImageFont.load_default()
    label_w = 150
    rows, report, sheets = [], ["# Asset QA", "", "Every library object, 4 views + quality.check. Problems:", ""], 0

    def flush():
        nonlocal rows, sheets
        if not rows:
            return
        sheets += 1
        sheet = Image.new("RGB", (label_w + 4 * args.size, len(rows) * (args.size + 4)), (24, 26, 30))
        for k, (name, probs, ims) in enumerate(rows):
            y = k * (args.size + 4)
            d = ImageDraw.Draw(sheet)
            d.text((6, y + 6), name[:22], fill=(255, 120, 120) if probs else (230, 235, 240), font=font)
            for j, line in enumerate(probs[:5]):
                d.text((6, y + 22 + j * 12), line.split(":", 1)[-1].strip()[:24], fill=(255, 170, 150), font=font)
            for j, im in enumerate(ims):
                sheet.paste(Image.fromarray(im), (label_w + j * args.size, y))
        sheet.save(out / f"sheet_{sheets:02d}.jpg", quality=78)
        rows = []

    bad = 0
    for n in names:
        try:
            base, _, part = n.partition(".")  # "elevator.governor": that key part alone, up close
            m = assets.build(base)
            probs = quality.check(base, m)
            if part:
                from storyforge.world.scene import World

                keep = set(World.part_names(m, part))
                m.parts = [q for k, q in enumerate(m.parts) if k in keep]
                probs = [f"plain: '{part}' is one plain shape"] if quality.plain_part(assets.build(base), part) else []
            ims = turntable(r, m, args.size, 0.0 if part else 0.5)
        except Exception as exc:  # noqa: BLE001
            probs, ims = [f"error: {type(exc).__name__}: {exc}"], [np.zeros((args.size, args.size, 3), np.uint8)] * 4
        if probs:
            bad += 1
            report.append(f"* **{n}**: " + "; ".join(probs))
        rows.append((n, probs, ims))
        if len(rows) >= args.rows:
            flush()
        r.meshes.clear()  # (small memory: a new set of meshes per object)
    flush()
    r.release()
    report += ["", f"{len(names)} objects, {bad} with problems, {sheets} sheets."]
    (out / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"{len(names)} objects, {bad} with problems → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
