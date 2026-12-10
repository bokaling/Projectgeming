"""Small FFmpeg / FFprobe helpers shared by motion, audio and render."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import config
from .messages import FriendlyError


def run_ffmpeg(args: list[str], what: str = "process the video", timeout: float | None = None) -> None:
    cmd = [config.ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error", *map(str, args)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-3:]
        raise FriendlyError(f"FFmpeg couldn't {what}.", "Details: " + " | ".join(tail)[:400])


def _die_with_parent() -> None:  # runs in the child between fork and exec (Linux only)
    import ctypes  # noqa: PLC0415

    ctypes.CDLL(None, use_errno=True).prctl(1, 9)  # PR_SET_PDEATHSIG = SIGKILL: no orphan when the parent dies


def popen(cmd: list, **kw) -> subprocess.Popen:
    """Start a helper (FFmpeg, a render worker) that is killed when THIS thread's process dies, even by kill -9,
    so a timeout or a crash never leaves CPU hogs behind. Call it from the main thread: Linux ties it to the
    thread that started it."""
    if sys.platform.startswith("linux"):
        kw.setdefault("preexec_fn", _die_with_parent)
    return subprocess.Popen(cmd, **kw)


def video_frames(path: str | Path) -> int:
    """Video frames FFprobe can really read: 0 = missing, empty or broken (no moov atom, cut short, bad header).
    Reads only the packets (no decoding): a few milliseconds for a clip."""
    p = Path(path)
    if not p.exists() or p.stat().st_size < 1024:
        return 0
    cmd = [shutil.which("ffprobe") or "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets"]
    cmd += ["-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(p)]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return 0
    if out.returncode != 0 or "invalid" in out.stderr.lower() or "moov" in out.stderr.lower():
        return 0
    try:
        return int((out.stdout.strip().splitlines() or ["0"])[0].split(",")[0])
    except ValueError:
        return 0


_GOOD: dict = {}  # path → (size, mtime) of files already checked, so resume checks each clip once


def good_video(path: str | Path, frames: int = 1) -> bool:
    """A finished, playable video with at least `frames` frames (one missing at the end is fine)."""
    p = Path(path)
    try:
        sig = (p.stat().st_size, p.stat().st_mtime_ns, frames)
    except OSError:
        return False
    if _GOOD.get(str(p)) == sig:
        return True
    ok = video_frames(p) >= max(1, frames - 1)
    if ok:
        _GOOD[str(p)] = sig
    return ok


def flush(path: str | Path) -> None:
    """Make sure a finished file is really on the disk before it is marked done (a power cut keeps it)."""
    try:
        fd = os.open(str(path), os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def probe(path: str | Path) -> dict:
    ffprobe = shutil.which("ffprobe") or "ffprobe"
    out = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,width,height,duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    try:
        return json.loads(out.stdout or "{}")
    except json.JSONDecodeError:
        return {}


def duration(path: str | Path) -> float:
    info = probe(path)
    try:
        return float(info.get("format", {}).get("duration") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def has_audio(path: str | Path) -> bool:
    return any(s.get("codec_type") == "audio" for s in probe(path).get("streams", []))


def video_size(path: str | Path) -> tuple[int, int]:
    for s in probe(path).get("streams", []):
        if s.get("codec_type") == "video":
            return int(s.get("width") or 0), int(s.get("height") or 0)
    return 0, 0
