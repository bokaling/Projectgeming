"""Round 5: punctuation-only voice pieces, word count, quiet log."""

import warnings

import numpy as np

from storyforge import config, doctor, paste
from storyforge.audio import tts

REPO_FILES = [
    "model_index.json",
    "transformer/diffusion_pytorch_model.safetensors",
    "vae/diffusion_pytorch_model.safetensors",
    "text_encoder/model.safetensors",
]


# ---------------------------------------------------------------- voices


def test_punctuation_only_pieces_are_skipped(sf_root, monkeypatch, tmp_path):
    said = []
    monkeypatch.setattr(
        tts, "kokoro", lambda text, voice, speed=1.0: said.append(text) or (np.ones(tts.SR // 2, np.float32), [])
    )
    choice = {"engine": "kokoro", "voice": "am_fenrir"}
    tts.speak_lines([("Hello there.", choice), ("…", choice, 0.4), ("—", choice)], "en", tmp_path / "x.wav")
    assert said[-1] == "Hello there." and "…" not in said


# ---------------------------------------------------------------- word count
SCRIPT = """[TITLE] Count me
[CHARACTER] MIRA: woman
NARRATOR: "Don't open it," she whispered—then stopped.
MIRA (whispering): Who's there?
**NARRATOR:** It was 3:15 a.m. when the radio... spoke.
"I know your name," said the voice.
Dr. Shaw: Run!
Dr. Shaw: Now, Mira!
NARRATOR: Wait...what?
"""


def test_word_count_counts_every_spoken_line():
    assert paste.count_words("whispered—then Wait...what don't 3:15 …") == 6
    parsed = paste.parse_lines(SCRIPT)
    lines = [ln for b in parsed["blocks"] for ln in b["lines"]]
    assert [ln["speaker"] for ln in lines] == [
        "NARRATOR",
        "MIRA",
        "NARRATOR",
        "NARRATOR",
        "DR. SHAW",
        "DR. SHAW",
        "NARRATOR",
    ]
    assert lines[1]["text"] == "Who's there?" and lines[2]["text"].startswith("It was 3:15")  # labels not read aloud
    spoken = (
        "Don't open it she whispered then stopped Who's there It was 3:15 a.m. when the radio spoke "
        "I know your name said the voice Run Now Mira Wait what"
    )
    r = doctor.score(SCRIPT)
    assert r.words == len(spoken.split()) == 29 and r.lines == 7
    assert "29 words" in paste.length_warning(SCRIPT, "short")


# ---------------------------------------------------------------- quiet log
def test_harmless_warnings_are_hidden(sf_root):
    config.quiet_warnings()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("default")
        config.quiet_warnings()
        warnings.warn("old thing", FutureWarning)
        warnings.warn("words count mismatch on 2 lines", UserWarning)
        warnings.warn("a real problem", RuntimeWarning)
    assert [str(w.message) for w in caught] == ["a real problem"]
