"""🧐 Self review (Director pass, Part 8): every shot gets five scores 0-10 from the 3D world and the real pixels,
a shot under 7 on any of them is fixed (2 rounds at most), review.md says why shots changed, and 1 fps sheets with
the words said under each frame let Claude look for itself (local only, never committed)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

CRITERIA = {
    "words": "matches the words",
    "subject": "subject clear and big",
    "text": "readable text",
    "interest": "interesting (motion, variety)",
    "clean": "no artifacts (floating, clipping, ghosting, overlap)",
}
PASS = 7
COST = {  # problem (before the first ':') → (criterion, points off); anything else counts against "clean"
    "unsynced": ("words", 4),
    "person_unseen": ("words", 4),
    "prop_unseen": ("words", 4),
    "target_too_small": ("subject", 4),
    "part_too_small": ("subject", 4),
    "cut_off": ("subject", 3),
    "target_off_screen": ("subject", 6),
    "target_behind": ("subject", 6),
    "target_too_big": ("subject", 3),
    "mostly_empty": ("subject", 3),
    "empty_picture": ("subject", 8),
    "subject_blocked": ("subject", 4),
    "dark_frame": ("subject", 4),
    "black_background": ("subject", 3),
    "dark_after_big": ("subject", 3),
    "glare": ("clean", 4),
    "labels_overlap": ("text", 4),
    "label_off_screen": ("text", 4),
    "still_shot": ("interest", 4),
    "nothing_happens": ("interest", 2),
}


def problems(world, i: int, frame=None, label_tex=None) -> list[str]:
    """Everything the checks find in shot i: framing and labels, logic (floating, clipping), words vs picture,
    the real frame (empty), and nothing moving."""
    from .world import checker  # noqa: PLC0415
    from .world.scene import STAGING  # noqa: PLC0415

    out = checker.local_problems(world, i, label_tex=label_tex) + checker.logic_problems(world, i)
    out += checker.sync_problems(world, i)
    if frame is not None and checker.empty_picture(frame):
        out.append("empty_picture")
    elif frame is not None and checker.content_fraction(frame) < 0.3:
        out.append("mostly_empty")
    if frame is not None and checker.glare(frame) > checker.GLARE:
        out.append("glare")  # a glowing part fills the lens
    sc = world.scenes[i]
    works = any(e.scene == i and e.do not in STAGING for e in world.events)
    if sc["plan"]["camera"]["move"] == "static" and not works:
        out.append("still_shot")
    elif not works and sc["dur"] > 6:
        out.append("nothing_happens")
    return list(dict.fromkeys(out))


def scores(probs: list[str]) -> dict[str, int]:
    s = dict.fromkeys(CRITERIA, 10)
    for p in probs:
        crit, off = COST.get(p.split(":")[0], ("clean", 4))
        s[crit] = max(0, s[crit] - off)
    return s


def table(title: str, texts: list[str], rounds: list[dict]) -> str:
    """review.md: the final scores (first → final when a fix changed them) and what each round changed."""
    first, last = rounds[0], rounds[-1]
    lines = [
        f"# Self review: {title}",
        "",
        f"Every shot scored 0-10 by `storyforge.review` (3D world + real frames); under {PASS} is fixed, 2 rounds at "
        "most. The 1 fps sheets Claude looked at stay local (`review_*.jpg` next to the video).",
        "",
        "| Shot | Line | " + " | ".join(c.capitalize() for c in CRITERIA) + " | Changed |",
        "|---|---|" + "---|" * len(CRITERIA) + "---|",
    ]
    for i, text in enumerate(texts):
        cells = []
        for c in CRITERIA:
            a, b = first["scores"][i][c], last["scores"][i][c]
            cells.append(f"{a} → {b}" if a != b else str(b))
        changed = "; ".join(f"round {r['round']}: {', '.join(r['fixes'][i])}" for r in rounds if r["fixes"].get(i))
        short = text if len(text) <= 60 else text[:57].rstrip() + "…"
        lines.append(f"| {i + 1} | {short.replace('|', '/')} | " + " | ".join(cells) + f" | {changed} |")
    lines += ["", "## Rounds", ""]
    for r in rounds:
        low = [i for i, s in enumerate(r["scores"]) if min(s.values()) < PASS]
        why = "; ".join(f"shot {i + 1}: {', '.join(r['problems'][i])}" for i in low) or f"every shot {PASS}+"
        lines.append(f"* Round {r['round']}: {why}")
    return "\n".join(lines) + "\n"


def sheets(video: Path, tl: dict, size: tuple[int, int], out_dir: Path, lang: str = "en") -> list[Path]:
    """1 frame per second of the video with the words said around it under each frame → out_dir/review_01.jpg…
    (24 frames a page). For Claude's own look: local only, never committed."""
    import subprocess  # noqa: PLC0415

    from PIL import Image, ImageDraw  # noqa: PLC0415

    from . import captions, config  # noqa: PLC0415
    from .publish import shape_text  # noqa: PLC0415

    tall = size[1] >= size[0]
    cw = 240 if tall else 320
    ch = int(round(cw * size[1] / size[0] / 2)) * 2
    run = [config.ffmpeg_path(), "-v", "error", "-i", str(video), "-vf", f"fps=1,scale={cw}:{ch}"]
    raw = subprocess.run([*run, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    frames = np.frombuffer(raw[: len(raw) // (cw * ch * 3) * cw * ch * 3], np.uint8).reshape(-1, ch, cw, 3)
    cols, band, per = (6 if tall else 4), 50, 24
    font_px = 14
    out = []
    for p0 in range(0, len(frames), per):
        chunk = frames[p0 : p0 + per]
        rows = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cw, rows * (ch + band)), (12, 14, 18))
        d = ImageDraw.Draw(sheet)
        for k, f in enumerate(chunk):
            t = p0 + k
            x, y = (k % cols) * cw, (k // cols) * (ch + band)
            sheet.paste(Image.fromarray(f), (x, y))
            shot = next((j for j, s in enumerate(tl["scenes"]) if s["start"] <= t < s["start"] + s["dur"]), None)
            head = f"{t}s · shot {shot + 1}" if shot is not None else f"{t}s · end"
            d.text((x + 4, y + ch + 2), head, font=captions._font("en", 12), fill=(255, 214, 10))
            said = [w["w"] for w in tl["words"] if t - 1.0 <= w["s"] < t + 1.0]  # the narration at this second
            lines = captions.fit_lines(said, lang, font_px, cw - 8, 2)[0] if said else []  # a pause: no words
            for n, line in enumerate(lines[:2]):
                txt, kw = shape_text(line, lang)
                d.text((x + 4, y + ch + 17 + n * 16), txt, font=captions._font(lang, font_px), fill="white", **kw)
        path = out_dir / f"review_{len(out) + 1:02d}.jpg"
        sheet.save(path, quality=85)
        out.append(path)
    return out
