"""Text to speech with word timings. Offline after `bash tools/setup_env.sh`, CPU only, no keys.

English: Kokoro 82M (ONNX, Apache 2.0): exact word times from the model's own phoneme durations.
Farsi:   Piper fa_IR amir (ONNX through onnxruntime): word times spread over each clause by length.
Every line is spoken clause by clause (`clauses`): natural pauses after commas, full stops and questions, a beat
before a big fact, numbers a little slower; every clause at the same loudness, soft edges, a light room tone.
espeak-ng: robotic, only when asked for by name (tests use it).
A voice that can't load stops the video with the reason (a blocked download names its URL). There is no silent
switch to another voice, and never a silent video.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
import wave
import zlib
from pathlib import Path

import numpy as np

from .. import media
from ..messages import FriendlyError
from . import align

SR = 44100

KOKORO_VOICES = {
    "am_fenrir": "Fenrir (US man, deep)",
    "am_michael": "Michael (US man)",
    "am_puck": "Puck (US man, lively)",
    "bm_george": "George (UK man)",
    "bm_fable": "Fable (UK man, storyteller)",
    "bm_lewis": "Lewis (UK man, low)",
    "af_heart": "Heart (US woman, warm)",
    "af_bella": "Bella (US woman)",
    "af_nicole": "Nicole (US woman, soft)",
    "bf_emma": "Emma (UK woman)",
}
PIPER_VOICES = {"fa_IR-amir-medium": "Amir (Farsi man)"}
# Voices for characters who speak (the narrator's voice is not reused for them when possible)
CHARACTER_POOL = {
    ("en", "male"): ["kokoro:am_michael", "kokoro:bm_george", "kokoro:am_puck", "kokoro:bm_fable", "kokoro:am_fenrir"],
    ("en", "female"): ["kokoro:af_heart", "kokoro:af_bella", "kokoro:bf_emma", "kokoro:af_nicole"],
    ("fa", "male"): ["piper:fa_IR-amir-medium"],
    ("fa", "female"): ["piper:fa_IR-amir-medium"],  # shortcut: no free female Farsi voice yet, add one when there is
}
DEFAULT_VOICE = {
    "en": {"engine": "kokoro", "voice": "bm_fable", "speed": 1.0},  # the calmest natural voice (docs/VOICES.md)
    "fa": {"engine": "piper", "voice": "fa_IR-amir-medium", "speed": 1.0},
}
ENGINES = {"en": ("kokoro", "espeak"), "fa": ("piper", "espeak")}
PACE = (150, 170)  # words per minute while speaking (pauses not counted): calm and clear
PACE_FAIL = 185  # the render check stops a video faster than this
WPM_AT_1X = {  # measured pace at speed 1.0 (docs/VOICES.md): each voice starts at the speed that gives ~160 wpm
    "am_fenrir": 258, "bm_fable": 176, "af_heart": 251, "am_michael": 230, "bm_george": 194, "af_bella": 255,
    "bm_lewis": 215, "am_puck": 242, "fa_IR-amir-medium": 187,
}  # fmt: skip


def base_speed(choice: dict) -> float:
    """The speed setting that makes this voice speak at about 160 words a minute (measured: ~6 % under the table)."""
    return round(166.0 / WPM_AT_1X.get(choice.get("voice") or "", 166), 2)


def pace(words: list[dict]) -> float:
    """Words per minute while speaking: the words' own time plus gaps under 0.3 s (longer pauses don't count)."""
    if len(words) < 2:
        return 0.0
    talk = sum(w["e"] - w["s"] for w in words)
    talk += sum(min(b["s"] - a["e"], 0.3) for a, b in zip(words, words[1:], strict=False) if 0 < b["s"] - a["e"] < 0.3)
    return len(words) / max(talk, 1e-6) * 60.0


ENGINE_NAMES = {"kokoro": "Kokoro", "piper": "Piper", "espeak": "espeak-ng (robotic)"}


def parse_voice(value: str | dict | None, lang: str) -> dict:
    if isinstance(value, dict):
        return {**DEFAULT_VOICE[lang], **value}
    if value and ":" in value:
        engine, voice = value.split(":", 1)
        return {"engine": engine, "voice": voice, "speed": 1.0}
    return dict(DEFAULT_VOICE[lang])


def voice_gender(engine: str, voice: str) -> str:
    if engine == "kokoro":
        return "female" if voice[:2] in ("af", "bf") else "male"
    return "female" if voice.endswith("f3") else "male"


# ---------------------------------------------------------------------------
# Speech text: what the voice should SAY for a word (captions keep the written word)
# ---------------------------------------------------------------------------

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
       "seventeen eighteen nineteen".split()  # fmt: skip
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
UNITS = {  # written unit → spoken (after a number)
    "°c": "degrees Celsius", "°f": "degrees Fahrenheit", "°": "degrees", "%": "percent", "km/h": "kilometers per hour",
    "mph": "miles per hour", "m/s": "meters per second", "kg": "kilograms", "km": "kilometers", "cm": "centimeters",
    "mm": "millimeters", "m": "meters", "w": "watts", "kw": "kilowatts", "ghz": "gigahertz", "mhz": "megahertz",
    "hz": "hertz", "kpa": "kilopascals", "mpa": "megapascals", "x": "times", "ms": "milliseconds",
}  # fmt: skip
SAY = {"h2o": "H two O", "co2": "C O two", "led": "L E D", "leds": "L E Ds", "wi-fi": "wifi", "tv": "T V"}
UNIT_RE = re.compile(
    r"^(-?\d[\d,]*(?:\.\d+)?)\s*(°[cf]|°|%|km/h|mph|m/s|kg|km|cm|mm|kw|ghz|mhz|hz|kpa|mpa|ms|x|w|m)?$", re.I
)
YEAR_WORDS = {"in", "since", "by", "from", "until", "year", "around", "before", "after", "till"}
COUNTED = {"watts", "degrees", "meters", "metres", "kilometers", "miles", "people", "floors", "times", "rpm", "volts",
           "kilograms", "tons", "feet", "pounds", "years", "dollars", "liters", "litres", "seconds", "minutes", "hours",
           "percent", "cars", "homes"}  # fmt: skip


def _two(n: int) -> str:
    return ONES[n] if n < 20 else TENS[n // 10] + ("" if n % 10 == 0 else "-" + ONES[n % 10])


def year_words(y: int) -> str:
    """1947 → nineteen forty-seven, 2005 → two thousand five, 2024 → twenty twenty-four, 1900 → nineteen hundred."""
    hi, lo = divmod(y, 100)
    if 2000 <= y < 2010:
        return "two thousand" + ("" if y == 2000 else " " + ONES[y - 2000])
    if lo == 0:
        return _two(hi) + " hundred"
    return _two(hi) + " " + ("oh-" + ONES[lo] if lo < 10 else _two(lo))


def speech_words(text: str, lang: str = "en") -> list[tuple[str, str]]:
    """[(written word, what to say)] for one line: "A or B" gets a breath ("A, or B"), years are said like years,
    units are spelled out (4 °C → 4 degrees Celsius), a few names and formulas are spelled (H2O → H two O)."""
    toks = text.split()
    out = []
    for k, w in enumerate(toks):
        say = w
        if lang != "fa":
            core = w.strip(".,!?;:…\"'()").lower()
            tail = w[len(w.rstrip(".,!?;:…\"')")) :]
            nxt = toks[k + 1].strip(".,!?;:…").lower() if k + 1 < len(toks) else ""
            prev = toks[k - 1].strip(".,!?;:…").lower() if k else ""
            if core in SAY:
                say = SAY[core] + tail
            elif re.fullmatch(r"1[1-9]\d\d|20\d\d", core) and prev in YEAR_WORDS and nxt not in COUNTED | set(UNITS):
                say = year_words(int(core)) + tail  # a year (not "1500 watts")
            elif (m := UNIT_RE.match(core)) and m.group(2):
                say = m.group(1) + " " + UNITS[m.group(2).lower()] + tail
            elif core in UNITS and core not in ("m", "x", "w") and re.fullmatch(r"-?\d[\d,]*(\.\d+)?", prev):
                say = UNITS[core] + tail  # "4 °C" (the unit is its own word)
            if re.fullmatch(r"[A-Z]", w) and nxt == "or" and k + 2 < len(toks):
                say += ","  # "A or B": a breath after the A
        out.append((w, say))
    return out


def regroup(pairs: list[tuple[str, str]], spoken: list[dict]) -> list[dict]:
    """Word times of what was SAID → times of the WRITTEN words (one written word can be several said ones)."""
    out, j = [], 0
    for written, say in pairs:
        n = max(1, len(align.split_words(say)))
        part = spoken[j : j + n] or spoken[-1:]
        if part:
            out.append({"w": written, "s": part[0]["s"], "e": part[-1]["e"]})
        j += n
    return out


# ---------------------------------------------------------------------------
# WAV helpers
# ---------------------------------------------------------------------------


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        sr, n, ch, sw = wf.getframerate(), wf.getnframes(), wf.getnchannels(), wf.getsampwidth()
        raw = wf.readframes(n)
    if sw != 2:
        raise ValueError("expected 16-bit wav")
    data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    return data, sr


def write_wav(path: Path, samples: np.ndarray, sr: int = SR) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    tmp = path.with_name(path.stem + ".part.wav")
    with wave.open(str(tmp), "wb") as wf:
        wf.setnchannels(1 if pcm.ndim == 1 else pcm.shape[1])
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    tmp.replace(path)


def to_wav(src: Path, dst: Path, sr: int = SR) -> None:
    """Any audio file → mono 16-bit WAV at `sr`."""
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    media.run_ffmpeg(["-i", src, "-vn", "-ac", 1, "-ar", sr, "-sample_fmt", "s16", dst], "read the audio file")


def _resample(x: np.ndarray, sr: int) -> np.ndarray:
    if sr == SR:
        return x.astype(np.float32)
    from scipy.signal import resample_poly  # noqa: PLC0415

    g = np.gcd(SR, sr)
    return resample_poly(x, SR // g, sr // g).astype(np.float32)


def trim_silence(x: np.ndarray, sr: int, keep: float = 0.05) -> tuple[np.ndarray, float]:
    """Cut silence at both ends. Returns (audio, seconds removed at the start)."""
    s, e = align.speech_bounds(x, sr, -45)
    a = max(0, int((s - keep) * sr))
    b = min(len(x), int((e + keep) * sr))
    if b <= a:
        return x, 0.0
    return x[a:b], a / sr


# ---------------------------------------------------------------------------
# Engines: each returns (samples at SR, words [{"w", "s", "e"}] for the text, or None to spread them by length)
# ---------------------------------------------------------------------------

_loaded: dict = {}
STRESS = re.compile(r"[ˈˌː]")


def _kokoro_model():
    if "kokoro" not in _loaded:
        from kokoro_onnx import Kokoro  # noqa: PLC0415

        from ..models import kokoro_files  # noqa: PLC0415

        model, voices = kokoro_files()
        _loaded["kokoro"] = Kokoro(str(model), str(voices))
    return _loaded["kokoro"]


def spoken_words(spans) -> list[tuple[float, float, str]]:
    """Kokoro's phoneme timings → [(start, end, phonemes)] per spoken word (spaces split words)."""
    out, cur = [], None
    for t in spans:
        if t.phoneme == " ":
            cur = None
            continue
        if cur is None:
            cur = [t.start, t.end, t.phoneme]
            out.append(cur)
        else:
            cur[1], cur[2] = t.end, cur[2] + t.phoneme
    return [tuple(w) for w in out if STRESS.sub("", w[2]).strip(".,!?;:…—\"' ")]


def match_words(script: list[str], per_word: list[list[str]], spoken: list[tuple[float, float, str]], total: float):
    """Give every script word the time of the spoken words it became ("2,450" → four words)."""
    flat = [(STRESS.sub("", p), i) for i, ps in enumerate(per_word) for p in ps]
    heard = [STRESS.sub("", w[2]).strip(".,!?;:…—") for w in spoken]
    times: list = [None] * len(script)
    import difflib  # noqa: PLC0415

    sm = difflib.SequenceMatcher(a=[p.strip(".,!?;:…—") for p, _ in flat], b=heard, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag not in ("equal", "replace"):
            continue
        owners = [flat[k][1] for k in range(i1, i2)]
        for k, j in enumerate(range(j1, j2)):
            o = owners[min(len(owners) - 1, k * len(owners) // max(1, j2 - j1))]
            s, e = spoken[j][0], spoken[j][1]
            times[o] = (s, e) if times[o] is None else (min(times[o][0], s), max(times[o][1], e))
    return align._fill_gaps(script, times, total)


def kokoro(text: str, voice: str, speed: float = 1.0):
    k = _kokoro_model()
    lang = "en-gb" if voice.startswith("b") else "en-us"
    samples, sr, spans = k.create_timed(text, voice=voice, speed=float(speed), lang=lang)
    x = np.asarray(samples, np.float32)
    script = align.split_words(text)
    if not spans or not script:
        return _resample(x, sr), None
    per_word = [k.tokenizer.phonemize(w, lang).split() or [w] for w in script]
    return _resample(x, sr), match_words(script, per_word, spoken_words(spans), len(x) / sr)


def _piper_model(voice: str):
    if voice not in _loaded:
        import espeakng_loader  # noqa: PLC0415
        import onnxruntime as ort  # noqa: PLC0415
        from phonemizer.backend import EspeakBackend  # noqa: PLC0415
        from phonemizer.backend.espeak.wrapper import EspeakWrapper  # noqa: PLC0415

        from ..models import piper_voice  # noqa: PLC0415

        folder = piper_voice(voice)
        cfg = json.loads((folder / f"{voice}.onnx.json").read_text(encoding="utf-8"))
        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        sess = ort.InferenceSession(str(folder / f"{voice}.onnx"), providers=["CPUExecutionProvider"])
        backend = EspeakBackend(cfg["espeak"]["voice"], preserve_punctuation=True, with_stress=True)
        _loaded[voice] = (sess, cfg, backend)
    return _loaded[voice]


def piper(text: str, voice: str, lang: str, speed: float = 1.0):
    """Piper's own recipe: espeak phonemes → ids with a pad after each → VITS. 22.05 kHz."""
    sess, cfg, backend = _piper_model(voice)
    ids_map, inf = cfg["phoneme_id_map"], cfg["inference"]
    phonemes = backend.phonemize([text], strip=True)[0]
    ids = ids_map["^"] + ids_map["_"]
    for ch in phonemes:
        if ch in ids_map:
            ids += ids_map[ch] + ids_map["_"]
    ids += ids_map["$"]
    scales = np.array([inf["noise_scale"], inf["length_scale"] / max(speed, 0.5), inf["noise_w"]], np.float32)
    audio = sess.run(
        None, {"input": np.array([ids], np.int64), "input_lengths": np.array([len(ids)], np.int64), "scales": scales}
    )[0]
    return _resample(np.asarray(audio, np.float32).ravel(), cfg["audio"]["sample_rate"]), None


def espeak(text: str, lang: str, speed: float = 1.0, variant: str = "m3"):
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if not exe:
        raise FriendlyError("espeak-ng is not installed.", "Run `bash tools/setup_env.sh`.")
    from .. import config  # noqa: PLC0415

    out = config.get().temp_dir / f"espeak_{time.time_ns()}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    v = ("fa" if lang == "fa" else "en-us") + ("+f3" if variant == "f3" else "+m3")
    subprocess.run(
        [exe, "-v", v, "-s", str(int(150 * speed)), "-w", str(out), text], check=True, capture_output=True, timeout=120
    )
    tmp = out.with_name(out.stem + "_16.wav")
    to_wav(out, tmp)
    x, sr = read_wav(tmp)
    out.unlink(missing_ok=True)
    tmp.unlink(missing_ok=True)
    return _resample(x, sr), None


def _synth(eng: str, voice: str, text: str, lang: str, speed: float):
    if eng == "kokoro":
        return kokoro(text, voice, speed)
    if eng == "piper":
        return piper(text, voice, lang, speed)
    return espeak(text, lang, speed, variant=voice)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def error_text(exc: BaseException) -> str:
    """The real error in one line, e.g. 'UnpicklingError: invalid load key'."""
    msg = " ".join(str(exc).split())
    return f"{type(exc).__name__}: {msg[:220]}" if msg else type(exc).__name__


def resolve(lang: str, choice: dict, rep=None) -> tuple[str, str]:
    """Check that the chosen voice speaks (loads/downloads it once). A voice that can't: FriendlyError with why."""
    eng, voice = choice.get("engine") or DEFAULT_VOICE[lang]["engine"], choice.get("voice") or ""
    if eng not in ENGINES[lang]:
        raise FriendlyError(f"The voice engine '{eng}' can't speak {lang}.", f"Use one of: {', '.join(ENGINES[lang])}.")
    try:
        _synth(eng, voice, "آماده." if lang == "fa" else "Ready.", lang, float(choice.get("speed") or 1.0))
    except FriendlyError:
        raise  # a blocked download already says which URL and what to do
    except Exception as exc:  # noqa: BLE001
        raise FriendlyError(
            f"The voice {ENGINE_NAMES[eng]} ({voice}) didn't start: {error_text(exc)}.",
            "Run `bash tools/setup_env.sh`, then make the video again (finished steps are kept).",
        ) from exc
    return eng, voice


CLAUSE_END = re.compile(r"[,;:،؛—–]$")
FACT = re.compile(r"\d|\b(hundred|thousand|million|billion|percent|degrees?|times)\b", re.I)
REVEAL = re.compile(r"(but|turns out|here's|here is|the answer|the secret|that's why|and that's|it's actually)\b", re.I)
PAUSE = {"clause": 0.16, "stop": 0.36, "question": 0.5, "beat": 0.22}  # seconds of silence after each


def clauses(text: str) -> list[tuple[str, float, float]]:
    """A line → [(clause, pause after it, speed factor)]: a short pause after a comma, a longer one after a full
    stop, a beat after a question and before a big fact or a reveal; clauses with numbers are said a bit slower."""
    words, out, cur = text.split(), [], []
    for k, w in enumerate(words):
        cur.append(w)
        end = w.rstrip("\"'”’)»")
        stop = end[-1:] in (".", "!", "?", "؟", "…")
        if k < len(words) - 1 and not stop and not CLAUSE_END.search(end):
            continue
        if not stop and len(cur) <= 2 and k < len(words) - 1:  # "So," "Then," stay with what follows
            continue
        kind = "question" if end[-1:] in ("?", "؟", "…") else "stop" if stop else "clause"
        out.append([" ".join(cur), PAUSE[kind] if k < len(words) - 1 else 0.0])
        cur = []
    for k in range(len(out) - 1):  # an extra beat before a big fact or a reveal (after a full stop)
        nxt = out[k + 1][0]
        if out[k][1] >= PAUSE["stop"] and (REVEAL.match(nxt) or FACT.search(nxt)):
            out[k][1] += PAUSE["beat"]
    return [(c, round(pz, 2), 0.92 if FACT.search(c) else 1.0) for c, pz in out]


def _level(x: np.ndarray, target: float = 0.1) -> np.ndarray:
    """One clause at the same loudness as the others (RMS of its voiced part), with 6 ms soft edges (no clicks)."""
    hop = int(SR * 0.02)
    n = len(x) // hop
    if n:
        rms = np.sqrt((x[: n * hop].reshape(n, hop).astype(np.float64) ** 2).mean(axis=1) + 1e-12)
        voiced = rms[rms > rms.max() * 0.1]
        x = x * float(np.clip(target / max(float(np.sqrt((voiced**2).mean())), 1e-6), 0.5, 2.0))
    f = min(int(SR * 0.006), len(x) // 2)
    if f:
        ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, f))
        x = x.copy()
        x[:f] *= ramp
        x[-f:] *= ramp[::-1]
    return x.astype(np.float32)


def room_tone(n: int, seed: int) -> np.ndarray:
    """A very quiet, soft noise (about -62 dB): the pauses sound like a room, not dead digital silence."""
    w = np.random.default_rng(seed).normal(0.0, 1.0, n)
    soft = np.convolve(w, np.ones(24) / 24, mode="same")  # low-passed: a hush, no hiss
    return (soft / max(float(np.std(soft)), 1e-9) * 0.0008).astype(np.float32)


def _speak_samples(text: str, lang: str, eng: str, voice: str, speed: float, rep=None):
    """Speak with exactly this voice, clause by clause, at a calm pace: a line said faster or slower than PACE is
    said again at the speed that lands it at 160 words a minute (the engine's own speed: no pitch change)."""
    x, words = _speak_at(text, lang, eng, voice, speed)
    p = pace(words)
    if eng != "espeak" and len(words) >= 6 and not PACE[0] <= p <= PACE[1]:
        x, words = _speak_at(text, lang, eng, voice, min(1.3, max(0.5, speed * 160.0 / p)))
    return x, words


def _speak_at(text: str, lang: str, eng: str, voice: str, speed: float):
    parts, words, t = [], [], 0.0
    for clause, pause, pace in clauses(text):
        x, w = _clause_samples(clause, lang, eng, voice, speed * pace)
        x = _level(x)
        words += [{**d, "s": round(d["s"] + t, 3), "e": round(d["e"] + t, 3)} for d in w]
        parts += [x, np.zeros(int(SR * pause), np.float32)]
        t += (len(x) + int(SR * pause)) / SR
    x = np.concatenate(parts) if parts else np.zeros(int(SR * 0.3), np.float32)
    return x + room_tone(len(x), zlib.crc32(text.encode("utf-8"))), words


def clean_tail(x: np.ndarray, words: list[dict] | None) -> np.ndarray:
    """No garbled tail: cut 80 ms after the last word the engine timed (or where speech ends) and fade out."""
    end = (words[-1]["e"] + 0.08) if words else align.speech_bounds(x, SR, -38)[1] + 0.04
    x = x[: max(int(SR * 0.05), min(len(x), int(end * SR)))].copy()
    f = min(int(SR * 0.04), len(x) // 3)
    if f:
        x[-f:] *= np.linspace(1.0, 0.0, f) ** 2
    return x


def tail_noise(x: np.ndarray, words: list[dict], sr: int = SR) -> float:
    """How loud (dB, against the speech) the last 0.5 s is after the last word ends: noise there = a garbled tail."""
    if not words:
        return -120.0
    a = max(int((words[-1]["e"] + 0.12) * sr), len(x) - int(0.5 * sr))
    rest = x[a:]
    if len(rest) < sr * 0.02:
        return -120.0
    speech = x[: int(words[-1]["e"] * sr)]
    ref = float(np.sqrt(np.mean(speech.astype(np.float64) ** 2))) or 1e-9
    return 20 * np.log10(float(np.sqrt(np.mean(rest.astype(np.float64) ** 2))) / ref + 1e-12)


def _clause_samples(text: str, lang: str, eng: str, voice: str, speed: float):
    """Speak one clause with exactly this voice (2 tries). Returns (samples, words of the written text)."""
    pairs = speech_words(text, lang)
    said = " ".join(say for _, say in pairs)
    for attempt in range(2):
        try:
            x, words = _synth(eng, voice, said, lang, speed)
            if len(x) < SR * 0.05:
                raise RuntimeError("no audio came back")
            break
        except Exception as exc:  # noqa: BLE001
            if attempt:
                raise FriendlyError(
                    f"The voice {ENGINE_NAMES[eng]} stopped working ({error_text(exc)}).",
                    "Make the video again: finished scenes are kept.",
                ) from exc
    x = clean_tail(x, words)
    x, cut = trim_silence(x, SR)
    total = len(x) / SR
    if words:
        words = [{**w, "s": round(max(0.0, w["s"] - cut), 3), "e": round(min(total, w["e"] - cut), 3)} for w in words]
    else:
        s, e = align.speech_bounds(x, SR)
        words = align.proportional(align.split_words(said), s, e)
    return x, regroup(pairs, words)


def label(eng: str, voice: str) -> str:
    return ENGINE_NAMES[eng] + ("" if eng == "espeak" else f" ({voice})")


def speak(text: str, lang: str, choice: dict, out_wav: Path, rep=None) -> tuple[str, list[dict]]:
    """Make speech for one piece of text with one voice. Returns (engine label, word timings)."""
    text = align.normalize_fa(text).strip()
    if not text:
        write_wav(out_wav, np.zeros(int(SR * 0.5), np.float32))
        return "silence", []
    eng, voice = resolve(lang, choice, rep)
    x, words = _speak_samples(text, lang, eng, voice, float(choice.get("speed") or 1.0), rep=rep)
    write_wav(out_wav, x)
    return label(eng, voice), words


def speak_lines(
    lines: list[tuple], lang: str, out_wav: Path, rep=None, gap: float = 0.2
) -> tuple[list[str], list[dict]]:
    """A scene with several parts: [(text, voice_choice) or (text, voice_choice, pause_before), ...] → one WAV.

    pause_before: a short dramatic pause (e.g. before a reveal). Word times include every pause, so the
    captions stay in sync. Returns (engine labels, words).
    """
    parts, words, engines, t = [], [], [], 0.0
    for item in lines:
        text, choice = item[0], item[1]
        pause = float(item[2]) if len(item) > 2 and item[2] is not None else gap
        text = align.normalize_fa(text).strip()
        if not any(ch.isalnum() for ch in text):  # only punctuation ("…", "—"): nothing to say
            continue
        eng = choice.get("engine") or DEFAULT_VOICE[lang]["engine"]
        voice = choice.get("voice") or ""
        x, w = _speak_samples(text, lang, eng, voice, float(choice.get("speed") or 1.0), rep=rep)
        if parts:
            parts.append(np.zeros(int(SR * pause), np.float32))
            t += int(SR * pause) / SR
        words += [{"w": d["w"], "s": round(d["s"] + t, 3), "e": round(d["e"] + t, 3)} for d in w]
        parts.append(x)
        t += len(x) / SR
        if label(eng, voice) not in engines:
            engines.append(label(eng, voice))
    write_wav(out_wav, np.concatenate(parts) if parts else np.zeros(int(SR * 0.5), np.float32))
    return engines, words


def split_own_recording(
    recording: Path, texts: list[str], lang: str, out_dir: Path
) -> tuple[str, list[tuple[Path, list[dict]]]]:
    """Cut one recording of the whole episode into scenes using forced alignment.

    Returns (method, [(scene_wav, words_relative_to_scene), ...]).
    """
    full = out_dir / "own_voice_full.wav"
    to_wav(recording, full)
    x, sr = read_wav(full)
    all_text = " ".join(texts)
    words, method = align.align_audio(x, sr, all_text, lang)
    counts = [len(align.split_words(t)) for t in texts]
    results, idx = [], 0
    bounds = []
    for c in counts:
        seg = words[idx : idx + c]
        bounds.append((seg[0]["s"] if seg else (bounds[-1][1] if bounds else 0.0), seg[-1]["e"] if seg else 0.0))
        idx += c
    cuts = [0.0]
    for k in range(1, len(bounds)):
        mid = (bounds[k - 1][1] + bounds[k][0]) / 2
        cuts.append(align.snap_to_silence(x, sr, mid, window=max(0.2, (bounds[k][0] - bounds[k - 1][1]) / 2 + 0.15)))
    cuts.append(len(x) / sr)
    idx = 0
    for k, c in enumerate(counts):
        a, b = int(cuts[k] * sr), int(cuts[k + 1] * sr)
        seg_audio, trimmed = trim_silence(x[a:b], sr)
        offset = a / sr + trimmed
        seg_words = [
            {"w": w["w"], "s": round(max(0.0, w["s"] - offset), 3), "e": round(max(0.05, w["e"] - offset), 3)}
            for w in words[idx : idx + c]
        ]
        idx += c
        wav = out_dir / f"own_{k:02d}.wav"
        write_wav(wav, _resample(seg_audio, sr))
        results.append((wav, seg_words))
    return method, results
