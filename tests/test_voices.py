"""One narrator voice, no silent switches, a blocked download names its URL, character voices."""

import numpy as np
import pytest

from storyforge import characters, project
from storyforge.audio import tts
from storyforge.messages import FriendlyError


def test_default_voices():
    assert tts.DEFAULT_VOICE["en"] == {"engine": "kokoro", "voice": "am_fenrir", "speed": 1.0}  # ONE male narrator
    assert tts.DEFAULT_VOICE["fa"]["engine"] == "piper" and tts.voice_gender("kokoro", "af_heart") == "female"


def fake_engine(monkeypatch, behaviour):
    """behaviour(engine, voice, text) -> samples or raises."""
    calls = []

    def synth(eng, voice, text, lang, speed):
        calls.append((eng, voice, text))
        return behaviour(eng, voice, text), None

    monkeypatch.setattr(tts, "_synth", synth)
    return calls


def tone(sec=0.6):
    return (0.3 * np.sin(np.arange(int(tts.SR * sec)) / tts.SR * 2 * np.pi * 180)).astype(np.float32)


def test_blocked_voice_download_stops_with_the_url(sf_root, monkeypatch):
    import requests

    def blocked(*a, **k):
        raise requests.ConnectionError("403 Forbidden by proxy")

    monkeypatch.setattr(requests, "get", blocked)
    with pytest.raises(FriendlyError) as err:
        tts.resolve("en", tts.DEFAULT_VOICE["en"])
    assert "github.com/thewh1teagle/kokoro-onnx" in err.value.what and "setup_env.sh" in err.value.todo


def test_a_voice_for_the_wrong_language_is_refused(sf_root):
    with pytest.raises(FriendlyError, match="can't speak fa"):
        tts.resolve("fa", {"engine": "kokoro", "voice": "am_fenrir"})


def test_voice_failing_in_the_middle_stops_instead_of_switching(sf_root, tmp_path, monkeypatch):
    count = {"n": 0}

    def behaviour(eng, voice, text):
        count["n"] += 1
        if count["n"] > 2:
            raise RuntimeError("network down")
        return tone()

    calls = fake_engine(monkeypatch, behaviour)
    tts.speak("One.", "en", tts.DEFAULT_VOICE["en"], tmp_path / "a.wav")
    with pytest.raises(FriendlyError) as err:  # never a silent switch to another voice
        tts.speak("Two.", "en", tts.DEFAULT_VOICE["en"], tmp_path / "b.wav")
    assert "network down" in err.value.what and {c[0] for c in calls} == {"kokoro"}


def test_two_speakers_in_one_scene(sf_root, tmp_path, monkeypatch):
    fake_engine(monkeypatch, lambda e, v, t: tone(0.5))
    narr = tts.DEFAULT_VOICE["en"]
    mira = tts.parse_voice("kokoro:af_heart", "en")
    used, words = tts.speak_lines([("The radio spoke.", narr), ("Who is there?", mira)], "en", tmp_path / "s.wav")
    assert used == ["Kokoro (am_fenrir)", "Kokoro (af_heart)"]
    assert words[-1]["s"] >= 0.5  # the second speaker starts after the first + a short pause
    x, sr = tts.read_wav(tmp_path / "s.wav")
    assert abs(len(x) / sr - 1.2) < 0.05  # 0.5 + 0.2 pause + 0.5


def test_character_voices_are_different_and_remembered(sf_root):
    s = project.Series.create("Voices")
    characters.add_character(s, "Mira", "", "female")
    characters.add_character(s, "Leo", "", "male")
    characters.add_character(s, "Sam", "", "")
    narr = "kokoro:am_fenrir"
    v_mira = characters.voice_for(s, "MIRA", "en", narr)
    v_leo = characters.voice_for(s, "Leo", "en", narr)
    v_sam = characters.voice_for(s, "Sam", "en", narr)
    assert v_mira["voice"] == "af_heart" and v_leo["voice"] == "am_michael" and v_sam["voice"] == "bm_george"
    assert project.Series(s.slug).character("Leo")["voice_en"] == "kokoro:am_michael"  # saved for the series
    assert characters.voice_for(s, "Stranger", "en", narr)["voice"] == "am_fenrir"  # unknown speaker = narrator
