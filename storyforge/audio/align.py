"""Word timings for captions.

Best to worst:
1. Word timings from the voice engine (Kokoro: the model's own phoneme durations, matched onto the words).
2. Proportional timing by word length inside the speech part of the audio (Piper, your own recording).

Captions always show *your script's words* (with punctuation); engine timings are matched onto them, so Farsi
captions are exactly what you wrote.
"""

from __future__ import annotations

import re
import unicodedata

import numpy as np

AR_TO_FA = str.maketrans({"ي": "ی", "ك": "ک", "ى": "ی", "ە": "ه", "ۀ": "ه"})
_PUNCT_PAUSE = {",": 0.6, "،": 0.6, ";": 0.8, "؛": 0.8, ":": 0.7, ".": 1.2, "!": 1.2, "?": 1.2, "؟": 1.2, "…": 1.4}


def normalize_fa(text: str) -> str:
    return (text or "").translate(AR_TO_FA)


def split_words(text: str) -> list[str]:
    """Words as shown in captions (punctuation stays attached)."""
    return [w for w in re.split(r"\s+", normalize_fa(text).strip()) if w]


def core(word: str) -> str:
    """Lowercase letters/digits only, for matching (works for Persian too)."""
    w = unicodedata.normalize("NFKC", normalize_fa(word)).lower()
    w = w.replace("‌", "")
    return "".join(ch for ch in w if ch.isalnum())


# ---------------------------------------------------------------------------
# Proportional timing
# ---------------------------------------------------------------------------


def speech_bounds(samples: np.ndarray, sr: int, thresh_db: float = -40.0) -> tuple[float, float]:
    """Start and end (seconds) of the part that isn't silence."""
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    if len(samples) == 0:
        return 0.0, 0.0
    hop = max(1, int(sr * 0.01))
    n = len(samples) // hop
    if n == 0:
        return 0.0, len(samples) / sr
    frames = samples[: n * hop].reshape(n, hop).astype(np.float64)
    rms = np.sqrt((frames**2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(rms / (rms.max() + 1e-12) + 1e-12)
    voiced = np.where(db > thresh_db)[0]
    if len(voiced) == 0:
        return 0.0, len(samples) / sr
    return voiced[0] * hop / sr, min(len(samples), (voiced[-1] + 1) * hop) / sr


def proportional(words: list[str], start: float, end: float) -> list[dict]:
    """Spread words over [start, end] by their length, with small pauses after punctuation."""
    if not words:
        return []
    weights = []
    for w in words:
        base = 0.35 + len(core(w) or w) * 0.08
        weights.append(base)
    pauses = [_PUNCT_PAUSE.get(w[-1], 0.0) * 0.25 for w in words]
    total = sum(weights) + sum(pauses[:-1])
    scale = max(end - start, 0.05) / max(total, 1e-6)
    out, t = [], start
    for w, wt, pz in zip(words, weights, pauses):
        dur = wt * scale
        out.append({"w": w, "s": round(t, 3), "e": round(t + dur, 3)})
        t += dur + pz * scale
    out[-1]["e"] = round(end, 3)
    return out


def _fill_gaps(words: list[str], times: list, total: float) -> list[dict]:
    n = len(words)
    i = 0
    while i < n:
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < n and times[j] is None:
            j += 1
        start = times[i - 1][1] if i > 0 else 0.0
        end = times[j][0] if j < n else max(start + 0.3 * (j - i), total)
        for k, item in enumerate(proportional(words[i:j], start, max(end, start + 0.1))):
            times[i + k] = (item["s"], item["e"])
        i = j
    out = []
    for w, (s, e) in zip(words, times):
        out.append({"w": w, "s": round(float(s), 3), "e": round(float(max(e, s + 0.05)), 3)})
    for k in range(1, n):  # keep order
        if out[k]["s"] < out[k - 1]["s"]:
            out[k]["s"] = out[k - 1]["s"]
            out[k]["e"] = max(out[k]["e"], out[k]["s"] + 0.05)
    return out


def pauses(samples: np.ndarray, sr: int, min_gap: float = 0.18, thresh_db: float = -38.0) -> list[tuple]:
    """(start, end) of every silence of at least min_gap seconds inside the speech."""
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    hop = max(1, int(sr * 0.01))
    n = len(samples) // hop
    if n < 3:
        return []
    rms = np.sqrt((samples[: n * hop].reshape(n, hop).astype(np.float64) ** 2).mean(axis=1) + 1e-12)
    quiet = 20 * np.log10(rms / (rms.max() + 1e-12) + 1e-12) < thresh_db
    out, k = [], 0
    while k < n:
        if quiet[k]:
            j = k
            while j < n and quiet[j]:
                j += 1
            if k > 0 and j < n and (j - k) * hop / sr >= min_gap:
                out.append((k * hop / sr, j * hop / sr))
            k = j
        else:
            k += 1
    return out


def align_audio(samples: np.ndarray, sr: int, text: str, lang: str) -> tuple[list[dict], str]:
    """Timings for `text` spoken in `samples` (your own recording). Returns (words, method).

    The real pauses split the speech into clauses (after , . ! ? : ;), then each clause is spread by word length.
    shortcut: inside a clause the timing is estimated (no aligner model is reachable from GitHub); a CTC aligner
    would be exact, add one when a free model is downloadable."""
    words = split_words(text)
    s, e = speech_bounds(samples, sr)
    ends = [k for k, w in enumerate(words[:-1]) if w[-1] in _PUNCT_PAUSE]  # a clause ends after these words
    gaps = [g for g in pauses(samples, sr) if s < g[0] and g[1] < e]
    if not ends or not gaps:
        return proportional(words, s, e), "estimated timing"
    guess = proportional(words, s, e)
    cuts, used = [], set()
    for k in ends:  # each clause end → the nearest real pause (in order, each pause once)
        t = guess[k]["e"]
        free = [(abs((g[0] + g[1]) / 2 - t), j) for j, g in enumerate(gaps) if j > max(used, default=-1)]
        if free and min(free)[0] < 1.2:
            j = min(free)[1]
            used.add(j)
            cuts.append((k, gaps[j]))
    out, start, w0 = [], s, 0
    for k, (g0, g1) in cuts + [(len(words) - 1, (e, e))]:
        out += proportional(words[w0 : k + 1], start, g0)
        start, w0 = g1, k + 1
    return out, "timed by the pauses"


def snap_to_silence(samples: np.ndarray, sr: int, t: float, window: float = 0.8) -> float:
    """Move a cut point to the quietest moment nearby (so we never cut a word in half)."""
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    hop = int(sr * 0.01)
    a, b = max(0, int((t - window) * sr)), min(len(samples), int((t + window) * sr))
    seg = samples[a:b]
    if len(seg) < hop * 3:
        return t
    n = len(seg) // hop
    rms = np.sqrt((seg[: n * hop].reshape(n, hop).astype(np.float64) ** 2).mean(axis=1))
    rms = np.convolve(rms, np.ones(5) / 5, mode="same")
    dist = np.abs(np.arange(n) * hop + a - t * sr) / (window * sr)
    best = int(np.argmin(rms / (rms.max() + 1e-9) + 0.15 * dist))
    return (a + best * hop) / sr
