"""Voices and models: downloaded ONCE from GitHub releases into cache/models, checked by size.

    python -m storyforge.models     # downloads everything (tools/setup_env.sh runs it)

A blocked or broken download stops with the URL that failed and what to do. Never a silent video.
"""

from __future__ import annotations

import tarfile
from pathlib import Path

from . import config
from .messages import FriendlyError

RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO = {"model": RELEASE + "kokoro-v1.0.onnx", "voices": RELEASE + "voices-v1.0.bin"}  # Kokoro 82M, Apache 2.0
# Piper voices packed by sherpa-onnx (one .tar.bz2 with .onnx + .onnx.json); the voice's license is in MODEL_CARD
PIPER = {
    "fa_IR-amir-medium": "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
    "vits-piper-fa_IR-amir-medium.tar.bz2",
}
DURATIONS = "/encoder/Clip_output_0"  # Kokoro's length of every phoneme (frames of 600 samples at 24 kHz)


def model_dir(name: str) -> Path:
    return config.get().model_dir / name


def download_url(url: str, dest: Path, rep=None) -> Path:
    """Download a file once into `dest` as a real file. Checked by size; a cut-off download is done again."""
    import requests  # noqa: PLC0415

    dest = Path(dest)
    marker = dest.with_name(dest.name + ".size")
    if dest.is_file() and marker.is_file() and marker.read_text().strip() == str(dest.stat().st_size):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    if rep is not None:
        rep.info(f"📥 Downloading {dest.name} (once, into {dest.parent})…")
    try:
        with requests.get(url, stream=True, timeout=60, allow_redirects=True) as r:
            r.raise_for_status()
            expected = int(r.headers.get("content-length") or 0)
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        raise FriendlyError(
            f"Couldn't download {dest.name} from {url} ({type(exc).__name__}: {str(exc)[:120]}).",
            "The network blocked it or it is down: allow github.com (and objects.githubusercontent.com), "
            "then run `bash tools/setup_env.sh` again.",
        ) from exc
    size = tmp.stat().st_size
    if expected and size != expected:
        tmp.unlink(missing_ok=True)
        raise FriendlyError(f"The download of {dest.name} from {url} was cut off.", "Run again: it starts over.")
    tmp.replace(dest)
    marker.write_text(str(size))
    return dest


def kokoro_files(rep=None) -> tuple[Path, Path]:
    """(Kokoro model that also returns phoneme durations, voices file). The timed copy is made once, offline."""
    folder = model_dir("kokoro")
    model = download_url(KOKORO["model"], folder / "kokoro-v1.0.onnx", rep)
    voices = download_url(KOKORO["voices"], folder / "voices-v1.0.bin", rep)
    timed = folder / "kokoro-v1.0-timed2.onnx"
    if not timed.is_file():
        import onnx  # noqa: PLC0415

        m = onnx.load(str(model))
        # kokoro-onnx returns word timings only when the model has an output named "duration"
        m.graph.node.append(onnx.helper.make_node("Identity", [DURATIONS], ["duration"]))
        m.graph.output.append(onnx.helper.make_tensor_value_info("duration", onnx.TensorProto.FLOAT, None))
        tmp = timed.with_name(timed.name + ".part")
        onnx.save(m, str(tmp))
        tmp.replace(timed)
    return timed, voices


def piper_voice(name: str, rep=None) -> Path:
    """The folder with `<name>.onnx` and `<name>.onnx.json`."""
    if name not in PIPER:
        raise FriendlyError(f"Unknown Piper voice '{name}'.", f"Use one of: {', '.join(PIPER)}.")
    root = model_dir("piper")
    folder = root / f"vits-piper-{name}"
    if not (folder / f"{name}.onnx.json").is_file():
        tar = download_url(PIPER[name], root / f"{name}.tar.bz2", rep)
        with tarfile.open(tar) as t:
            t.extractall(root, filter="data")
        tar.unlink()
        tar.with_name(tar.name + ".size").unlink(missing_ok=True)
    return folder


def main() -> int:
    from .messages import Reporter  # noqa: PLC0415

    rep = Reporter()
    try:
        kokoro_files(rep)
        for name in PIPER:
            piper_voice(name, rep)
    except FriendlyError as exc:
        print(f"❌ {exc}")
        return 1
    print(f"   ✅ voices ready in {config.get().model_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
