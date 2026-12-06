# Voices

All voices are free, run on the CPU and need no key. They download once from GitHub (`bash tools/setup_env.sh`).

## How a line is spoken (`storyforge/audio/tts.py`)

Every line is spoken **clause by clause** (`tts.clauses`), like a person reading it:

| After | Pause |
|---|---|
| a comma, `;`, `:`, a dash | 0.16 s |
| a full stop or `!` | 0.36 s |
| a question (`?`, `…`) | 0.5 s (a beat to think) |
| before a big fact (a number) or a reveal ("But…", "Here's…", "Turns out…") | + 0.22 s |

* **Pace: 150-170 words a minute while speaking** (`tts.pace`, pauses over 0.3 s not counted). Every voice starts at
  the speed that gives about 160 (`tts.base_speed`, from the table below); a line outside 150-170 is said again at
  the right speed (the engine's own speed setting: no pitch change). The render stops above 185 (`tts.PACE_FAIL`).
* What is said is normalized, the captions keep the written words (`tts.speech_words`): "A or B" → "A, or B",
  years ("in 1947" → nineteen forty-seven), units (4 °C → degrees Celsius, 100% → percent, 2.45GHz → gigahertz),
  formulas (H2O → H two O).
* Every clip is cut 80 ms after its last timed word and faded out (`tts.clean_tail`): no garbled tails.
* Clauses with numbers are said 8 % slower, so key facts land.
* "So," and "Then," stay with what follows (no choppy one-word clauses).
* Every clause gets the same loudness, soft 6 ms edges (no clicks) and a very quiet room tone under the pauses.
* Word times stay exact: Kokoro gives its own per-word times, other voices are timed inside each clause, your own
  recording is split at its real pauses.
* The final mix still ducks the music, compresses, limits and hits -14 LUFS (`audio/music.py`).

## Which voice

Measured on the same 3 lines (a hook question, a fact with a big number, a reveal). I can't listen, so the
"liveliness" is measured: the range of the voice's pitch (90th minus 10th percentile, in semitones). A monotone,
robotic read has a small range. Pace = words per minute while speaking at speed 1.0 (pauses not counted).

| Voice | Pitch range | Pace | Use it for |
|---|---|---|---|
| `kokoro:bm_fable` (UK man, storyteller) | 11.6 st | 176 wpm | **Default (English).** The calmest, most expressive |
| `kokoro:am_fenrir` (US man, deep) | 9.9 st | 258 wpm | Lively, punchy (slowed to ~160 wpm like every voice) |
| `kokoro:af_heart` (US woman, warm) | 8.6 st | 251 wpm | A female narrator |
| `kokoro:am_michael` (US man) | 7.7 st | 230 wpm | Calm, even explainers |
| `kokoro:bm_george` (UK man) | 7.4 st | 194 wpm | Calm, slower |
| `kokoro:af_bella` (US woman) | 6.8 st | 255 wpm | Second female voice |
| `kokoro:bm_lewis` (UK man, low) | 6.8 st | 215 wpm | Low and flat: serious topics |
| `kokoro:am_puck` (US man, lively) | 6.1 st | 242 wpm | Characters (flattest of the set as narrator) |
| `piper:fa_IR-amir-medium` | | | **Default (Farsi).** The only free Farsi voice |

Pick one: `python -m storyforge.make --script … --voice kokoro:bm_fable` (it is remembered for the series).

## Checked and not used

* **Pocket TTS** (Kyutai) and **Chatterbox** (Resemble AI): the code installs from PyPI, but the voice weights
  download only from Hugging Face, which this environment can't reach, and both need PyTorch (big). Try them again
  when their weights are on GitHub releases (and check the weights' license allows commercial use).
* **espeak-ng**: robotic. Only used when asked for by name (the tests use it).

Licenses: Kokoro 82M Apache 2.0 (via kokoro-onnx, MIT). Piper code MIT; check `LICENSES.md` for the Farsi voice.
