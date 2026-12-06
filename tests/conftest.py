import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["STORYFORGE_FORCE_CPU"] = "1"
os.environ.setdefault("STORYFORGE_WORKERS", "2")  # the helper-process render path, light on a test machine


@pytest.fixture()
def sf_root(tmp_path, monkeypatch):
    """A fresh StoryForge folder for each test."""
    from storyforge import config

    monkeypatch.setenv("STORYFORGE_CACHE", str(tmp_path / "cache"))
    config.init(root=tmp_path / "StoryForge")
    return tmp_path / "StoryForge"


@pytest.fixture(autouse=True)
def fresh_services(monkeypatch):
    """No downloads in tests: the CC0 models use their procedural stand-ins, real voices are never loaded."""
    from storyforge.audio import tts

    tts._loaded.clear()
    from storyforge.world import imported

    def no_download(*a, **k):
        raise RuntimeError("no downloads in tests")

    monkeypatch.setattr(imported, "_fetch", no_download)
    imported._CACHE.clear()
    yield


@pytest.fixture()
def offline(sf_root, monkeypatch):
    """No internet, and every voice is espeak-ng (offline, fast): Kokoro and Piper models are never loaded."""
    from storyforge import net
    from storyforge.audio import tts

    def no_net(*a, **k):
        raise net.ServiceError("network problem", None, True)

    monkeypatch.setattr(net, "request", no_net)
    monkeypatch.setattr(tts, "kokoro", lambda text, voice, speed=1.0: tts.espeak(text, "en", speed))
    monkeypatch.setattr(tts, "piper", lambda text, voice, lang, speed=1.0: tts.espeak(text, "fa", speed))
    return sf_root


_GL = {}


def gl_available() -> bool:
    """Can this machine draw 3D without a screen (EGL / Mesa)? Rendering tests skip if not."""
    if "ok" not in _GL:
        try:
            from storyforge.world import gl

            gl.create_context().release()
            _GL["ok"] = True
        except Exception:
            _GL["ok"] = False
    return _GL["ok"]


@pytest.fixture()
def needs_gl():
    if not gl_available():
        pytest.skip("no OpenGL on this machine (install libegl1 libgl1-mesa-dri)")
