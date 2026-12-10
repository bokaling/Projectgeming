"""Make a whole video from the command line (CPU or GPU), with your own plan if you have one.

    python -m storyforge.make --script script.txt --plan plan.json --res 720p --out video.mp4 [--sfx subtle]

--plan is optional: without it the built-in planner makes the plan (Claude writes real ones: skill make-video).
The plan is checked and repaired (docs/PLAN_CHEATSHEET.md); `python -m storyforge.validate_plan` lists problems.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m storyforge.make", description="Script (+ plan) → finished video")
    ap.add_argument("--script", required=True, help="the script text file ([TITLE], [SCENE], NARRATOR: …)")
    ap.add_argument("--plan", help="a scene plan JSON (optional)")
    ap.add_argument("--res", default="1080p", choices=["480p", "720p", "1080p"], help="output size (default 1080p)")
    ap.add_argument("--out", help="copy the finished video here")
    ap.add_argument(
        "--format",
        default="auto",
        help="how_it_works, documentary, what_if, how_made, history, top_list, story or auto",
    )
    ap.add_argument("--seconds", type=int, default=0, help="target length (0 = the format's default)")
    ap.add_argument("--long", action="store_true", help="a long 16:9 video (default: vertical 9:16)")
    ap.add_argument("--root", help="work folder (default: work/ in the repo)")
    ap.add_argument("--series", default="", help="series name (default: from the format)")
    ap.add_argument("--no-check", action="store_true", help="skip the quality check before the render")
    ap.add_argument("--review-rounds", type=int, default=2, help="self-review fix rounds after the render (0-2)")
    ap.add_argument("--lang", default="en", choices=["en", "fa"], help="narration language (default en)")
    ap.add_argument("--end-card", action="store_true", help="a series part: end on a 'PART N+1' card")
    ap.add_argument("--final", action="store_true", help="the last part of a series: end on a 'THE END' card")
    ap.add_argument("--voice", default="", help="e.g. kokoro:bm_fable (docs/VOICES.md); default: the language's own")
    ap.add_argument("--own-voice", default="", help="your recording of the exact script (WAV, MP3, M4A): no TTS")
    ap.add_argument(
        "--sfx",
        default="subtle",
        choices=["off", "subtle", "full"],
        help="sound effects: off, subtle (default: soft music, whooshes, a few soft hits) or full",
    )
    args = ap.parse_args(argv)
    stop_cleanly_on_term()

    from . import config, pipeline
    from .audio import tts
    from .messages import FriendlyError, Reporter
    from .project import EpisodeOptions, Series

    config.init(args.root) if args.root else config.init()
    text = Path(args.script).read_text(encoding="utf-8")
    opts = EpisodeOptions(
        script_text=text,
        length="long" if args.long else "short",
        resolution=args.res,
        video_format=args.format,
        seconds=args.seconds,
        quality_check=not args.no_check,
        review_rounds=max(0, min(2, args.review_rounds)),
        sfx=args.sfx,
        languages=[args.lang],
        end_card=args.end_card or args.final,
        final_episode=args.final,
    )
    rep = Reporter(echo=True)
    try:
        if args.voice:  # check it before the series remembers it: a typo would stick for every later video
            if ":" not in args.voice:
                raise FriendlyError(f"The voice '{args.voice}' needs its engine.", "Write it like kokoro:bm_fable.")
            choice = tts.parse_voice(args.voice, args.lang)
            if choice["engine"] != "own":
                tts.resolve(args.lang, choice)
        series = Series.create(args.series) if args.series else pipeline.auto_series(opts, text)
        if args.voice:  # the narrator's voice for this series
            series.data.setdefault("voices", {})[args.lang] = args.voice
            series.save()
        if args.own_voice:
            check_recording(args.own_voice)
            opts.own_voice = True
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8")) if args.plan else None
        result = pipeline.make(series, opts, text, rep, plan, own_voice=args.own_voice)
    except FriendlyError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 1
    video = Path(result["videos"][0])
    if args.plan and (video.parent / "review.md").exists():  # plans/<slug>/review.md: why shots changed
        keep_review_notes(video.parent / "review.md", Path(args.plan).parent / "review.md")
    if args.out:  # the video, its thumbnail (.jpg) and its title + hashtags (.md), each copied whole or not at all
        out = Path(args.out)
        pairs = [(video, out)]
        thumbs = [Path(t) for t in result.get("thumbnails", []) if Path(t).is_file()]
        pairs += [(thumbs[0], out.with_suffix(".jpg"))] if thumbs else []
        meta = Path(result.get("metadata") or "-")
        pairs += [(meta, out.with_suffix(".md"))] if meta.is_file() else []
        for src, dst in pairs:
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(f".{dst.name}.{os.getpid()}.part")
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
        print(f"🎬 {args.out}")
    else:
        print(f"🎬 {video}")
    return 0


def check_recording(recording: str) -> None:
    """Your own recording must be there (a missing or empty file stops with what to do)."""
    from .messages import FriendlyError  # noqa: PLC0415

    rec = Path(recording)
    if not rec.is_file() or rec.stat().st_size < 1000:
        raise FriendlyError(f"Your recording {rec} is missing or empty.", "Give the path of a WAV, MP3 or M4A file.")


def stop_cleanly_on_term() -> None:
    """kill / a timeout sends SIGTERM: stop like Ctrl+C, so helpers are stopped and half-written clips deleted."""
    import signal  # noqa: PLC0415

    def _stop(*_):
        raise SystemExit(143)

    try:
        signal.signal(signal.SIGTERM, _stop)
    except ValueError:  # not the main thread (tests): nothing to do
        pass


EYE = "## Claude's look"


def keep_review_notes(src: Path, dst: Path) -> None:
    """Copy the engine's review table next to the plan, keeping the notes Claude wrote by eye under EYE."""
    old = dst.read_text(encoding="utf-8") if dst.exists() else ""
    notes = old[old.find(EYE) :] if EYE in old else ""
    dst.write_text(src.read_text(encoding="utf-8") + ("\n" + notes if notes else ""), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
