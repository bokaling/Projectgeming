"""Settings and folders. Nothing heavy is imported here, so `import storyforge` stays fast.

Episodes and videos go to work/ (or STORYFORGE_HOME), downloads to cache/ (or STORYFORGE_CACHE). Drawing runs on
the CPU through Mesa (STORYFORGE_FORCE_CPU=1 is normal); a GPU is used only when there is one.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_DIR = PACKAGE_DIR.parent
ASSETS_DIR = REPO_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"


@dataclass
class GPUInfo:
    available: bool = False
    name: str = ""
    vram_gb: float = 0.0

    @property
    def label(self) -> str:
        return f"{self.name} ({self.vram_gb:.0f} GB)" if self.available else "CPU (Mesa)"


def cpu_count() -> int:
    """Cores this process may really use: the CPU affinity and a container's CPU quota (cgroup), not the host's
    core count (4 helpers on a 2-core quota ran 2x slower)."""
    try:
        n = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        n = os.cpu_count() or 1
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()[:2]
        if quota != "max":
            n = min(n, max(1, round(int(quota) / int(period))))
    except (OSError, ValueError):
        pass
    return max(1, n)


def workers() -> int:
    """Render processes: one per core (each draws its own shots), at least 1. STORYFORGE_WORKERS overrides."""
    return max(1, int(os.environ.get("STORYFORGE_WORKERS") or cpu_count()))


@dataclass
class Settings:
    root: Path
    cache: Path
    gpu: GPUInfo = field(default_factory=GPUInfo)

    @property
    def series_dir(self) -> Path:
        return self.root / "series"

    @property
    def library_dir(self) -> Path:
        return self.root / "library"

    @property
    def music_dir(self) -> Path:
        return self.library_dir / "music"

    @property
    def sfx_dir(self) -> Path:
        return self.library_dir / "sfx"

    @property
    def model_dir(self) -> Path:
        return self.cache / "models"

    @property
    def temp_dir(self) -> Path:
        return self.cache / "tmp"

    def ensure_dirs(self) -> None:
        for d in (self.series_dir, self.music_dir, self.sfx_dir, self.model_dir, self.temp_dir):
            d.mkdir(parents=True, exist_ok=True)


def detect_gpu() -> GPUInfo:
    if os.environ.get("STORYFORGE_FORCE_CPU") == "1":
        return GPUInfo(False)
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            out = subprocess.run(
                [smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=15,
            ).stdout.strip()
            if out:
                name, mem = [p.strip() for p in out.splitlines()[0].split(",")[:2]]
                return GPUInfo(True, name, float(mem) / 1024.0)
        except Exception:
            pass
    return GPUInfo(False)


# ---------------------------------------------------------------------------
# FFmpeg capabilities
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def ffmpeg_path() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise FileNotFoundError("ffmpeg")
    return path


@lru_cache(maxsize=1)
def video_encoder() -> str:
    """'h264_nvenc' if it really works on this machine, else 'libx264'."""
    try:
        cmd = [
            ffmpeg_path(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=256x256:d=0.2",
            "-c:v",
            "h264_nvenc",
            "-f",
            "null",
            "-",
        ]
        if subprocess.run(cmd, capture_output=True, timeout=30).returncode == 0:
            return "h264_nvenc"
    except Exception:
        pass
    return "libx264"


def encoder_args(quality: str = "final") -> list[str]:
    """FFmpeg video encoder arguments. 'final' = upload quality, 'work' = fast intermediate.

    Every scene clip is encoded ONCE at final quality with the same settings, so the clips can be
    joined without re-encoding (GPU encoder h264_nvenc when it works, else libx264).
    """
    enc = video_encoder()
    gop = ["-g", "60", "-bf", "2"]
    if enc == "h264_nvenc":
        cq = "20" if quality == "final" else "21"
        return [
            "-c:v",
            "h264_nvenc",
            "-preset",
            "p4",
            "-rc",
            "vbr",
            "-cq",
            cq,
            "-b:v",
            "0",
            *gop,
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
        ]
    if quality == "final":
        return [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "19",
            *gop,
            "-profile:v",
            "high",
            "-x264-params",
            "stitchable=1",
            "-pix_fmt",
            "yuv420p",
        ]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p"]


# ---------------------------------------------------------------------------
# Global settings object
# ---------------------------------------------------------------------------

_SETTINGS: Settings | None = None


def quiet_warnings() -> None:
    """Hide harmless library chatter (phonemizer's word count notes, deprecation notes). Real errors still show."""
    import logging  # noqa: PLC0415
    import warnings  # noqa: PLC0415

    warnings.filterwarnings("ignore", category=FutureWarning)
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    warnings.filterwarnings("ignore", message=r"(?s).*words count mismatch.*")
    logging.getLogger("phonemizer").disabled = True  # phonemizer resets its own level; "disabled" stays


def init(root: str | os.PathLike | None = None) -> Settings:
    """Create (or replace) the global settings. Safe to call more than once."""
    global _SETTINGS
    quiet_warnings()
    s = Settings(
        root=Path(root or os.environ.get("STORYFORGE_HOME") or REPO_DIR / "work"),
        cache=Path(os.environ.get("STORYFORGE_CACHE") or REPO_DIR / "cache"),
        gpu=detect_gpu(),
    )
    s.ensure_dirs()
    use_exec_temp(s.temp_dir)
    _SETTINGS = s
    return s


def use_exec_temp(folder: Path) -> None:
    """A /tmp mounted noexec breaks the voice (phonemizer copies the espeak library there and loads it): use our own
    temp folder instead, for this process and every helper it starts."""
    import tempfile  # noqa: PLC0415

    try:
        noexec = bool(os.statvfs(tempfile.gettempdir()).f_flag & getattr(os, "ST_NOEXEC", 0))
    except OSError:
        noexec = False
    if noexec and not os.statvfs(folder).f_flag & getattr(os, "ST_NOEXEC", 0):
        os.environ["TMPDIR"] = str(folder)
        tempfile.tempdir = str(folder)


def get() -> Settings:
    return _SETTINGS if _SETTINGS is not None else init()
