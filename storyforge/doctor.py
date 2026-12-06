"""🩺 Script doctor: scores your script for retention and can rewrite it (you choose which one to use).

Scores (0-10 each, never changes your script by itself):
  🪝 hook in the first 2 seconds · ⚠️ stakes · ⚡ something new every 5 seconds ·
  ❓ curiosity gaps · 🎁 payoff (a twist every ~15 s) · 🧗 cliffhanger.
Weak lines are listed with the reason and what to do.

✨ Improve: the free AI chain rewrites the wording for retention and keeps your format
([TITLE], [CHARACTER], [STYLE], [SCENE] lines and speaker names). Without any AI it does a
light polish (slow intro moved, long sentences split, filler words removed).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import beats, paste

CATEGORIES = [
    ("hook", "🪝 Hook in the first 2 s"),
    ("stakes", "⚠️ Stakes"),
    ("novelty", "⚡ Something new every 5 s"),
    ("curiosity", "❓ Curiosity gaps"),
    ("payoff", "🎁 Payoff and twists"),
    ("cliffhanger", "🧗 Cliffhanger"),
]
KEEP_TAGS = ("TITLE", "CHARACTER", "STYLE")


@dataclass
class Line:
    no: int  # line number in your script (1 = first line)
    speaker: str
    text: str
    raw: str


@dataclass
class Report:
    scores: dict = field(default_factory=dict)
    total: int = 0
    weak: list = field(default_factory=list)  # {"no", "text", "why"}
    tips: list = field(default_factory=list)
    words: int = 0
    seconds: float = 0.0
    style_line: str = ""  # the mood lock that will be used ([STYLE] or made from the script)
    has_style: bool = False
    lines: int = 0  # spoken lines
    speakers: list = field(default_factory=list)


def spoken_lines(text: str) -> list[Line]:
    """The lines that are spoken (not [TAG] lines), with their line numbers."""
    known: set[str] = set(paste.frequent_labels(text))
    out = []
    title_seen = False
    for no, raw in enumerate((text or "").replace("\r\n", "\n").split("\n"), 1):
        line = raw.strip()
        if not line or re.fullmatch(r"={5,}", line):
            continue
        if line.startswith("#") and not title_seen:
            title_seen = True
            continue
        line = re.sub(r"^[-•>]\s+", "", line)
        m = paste.TAG.match(line)
        if m:
            kind = m.group(1).upper()
            if kind == "TITLE":
                title_seen = True
            if kind == "CHARACTER":
                name = m.group(2).partition(":")[0].strip()
                if name:
                    known.add(name.upper() if paste.LATIN.search(name) else name)
            if kind != "SCENE":
                continue
            inline = re.search(
                r"\s((?:NARRATOR|Narrator|[A-Z][A-Z.'\-]{1,20}(?: [A-Z][A-Z.'\-]{1,20})?)\s*:\s*\S.*)$", m.group(2)
            )
            if not (inline and paste._speaker(inline.group(1).split(":")[0], known)):
                continue
            line = inline.group(1).strip()
        speaker, content = paste.split_label(line, known)
        if any(ch.isalnum() for ch in content):
            out.append(Line(no, speaker, content, raw))
    return out


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?؟…])\s+", text.strip()) if s.strip()]


UNIT_SOUP = re.compile(
    r"\b\d[\d,.]*\s*(kN|MPa|kPa|GPa|psi|µs|μs|microseconds?|nanoseconds?|ms|°C|°F|degrees?|rpm|kW|"
    r"Nm|mm|newtons?|pascals?|joules?|kelvin)\b",
    re.I,
)
MYTH = re.compile(
    r"\b(not|doesn'?t|isn'?t|aren'?t|don'?t|never|actually|myth|wrong|instead|most people|you think|"
    r"you'd think|turns out|really)\b",
    re.I,
)
COMPARE = re.compile(
    r"\b(as (heavy|big|small|tall|long|hot|fast|thin|wide) as|thinner than|bigger than|smaller than|"
    r"the size of|like a|times)\b",
    re.I,
)


def _explainer_checks(lines: list, parsed: dict, rep: Report, flag) -> None:
    """Part 5 rules for 3D formats: a myth buster early, no unit soup, [PAUSE] after reveals, 1-3 sentences a shot."""
    early, said = [], 0
    for ln in lines:
        if said > 25:
            break
        early.append(ln.text)
        said += len(ln.text.split())
    if not MYTH.search(" ".join(early)):
        rep.tips.append(
            "🧠 Add a myth buster in the first 10 seconds: what people believe vs what really happens "
            '("The gas pedal doesn\'t give it more gas. It lets in more air.").'
        )
    for ln in lines:
        m = UNIT_SOUP.search(ln.text)
        if m and not COMPARE.search(ln.text):
            flag(
                ln,
                f"'{m.group(0)}' is hard to picture. Explain it simply or compare it to something everyday "
                '("as heavy as 9 cars").',
            )
    all_text = " ".join(ln.text for ln in lines)
    if not paste.PAUSE.search(all_text) and len(lines) > 4:
        rep.tips.append("⏸️ Put [PAUSE] right after a reveal or an important result (the voice stops for a moment).")
    if not COMPARE.search(all_text):
        rep.tips.append("⚖️ Add 1-2 everyday comparisons for big or tiny numbers (shown on a plain table).")
    for b in parsed["blocks"]:
        n = sum(len(_sentences(x["text"])) for x in b["lines"])
        if b["from_tag"] and n > 3:
            first = next((ln for ln in lines if ln.text == b["lines"][0]["text"]), None)
            if first is not None:
                flag(first, f"{n} sentences in one shot. Keep 1-3 sentences per [SCENE] (4-8 seconds).")


def score(text: str, length: str = "short", video_format: str = "how_it_works") -> Report:
    """Score a script. Instant and offline. 3D formats (not stories) also get the explainer checks."""
    first = (paste.split_scripts(text) or [""])[0]
    lines = spoken_lines(first)
    rep = Report()
    parsed = paste.parse_lines(first)
    all_text = " ".join(ln.text for ln in lines)
    rep.words = paste.count_words(all_text)
    rep.lines = len(lines)
    rep.speakers = sorted({ln.speaker for ln in lines}, key=lambda x: (x != paste.NARRATOR, x))
    rep.seconds = round(rep.words / (paste.WORDS_PER_MINUTE / 60 * paste.narrator_speed(video_format)), 1)
    rep.has_style = bool(parsed.get("style"))
    from .beats import guess_mood  # noqa: PLC0415

    rep.style_line = parsed.get("style") or beats.auto_mood_lock(
        all_text + " " + " ".join(b["visual"] for b in parsed["blocks"]), guess_mood(all_text)
    )
    if not lines:
        rep.scores = {k: 0 for k, _ in CATEGORIES}
        rep.tips.append("Paste a script to get a score.")
        return rep
    weak: dict[int, list[str]] = {}

    def flag(ln: Line, why: str) -> None:
        weak.setdefault(ln.no, [])
        if why not in weak[ln.no]:
            weak[ln.no].append(why)

    # 🪝 hook: the first sentence (about 2 seconds)
    hook_line = lines[0]
    hook = _sentences(hook_line.text)[0] if _sentences(hook_line.text) else hook_line.text
    n = len(hook.split())
    h = 10.0
    if beats.SLOW_INTRO.match(hook):
        h -= 5
        flag(hook_line, "Slow intro. Start with the shocking part (a statement or question, max 10 words).")
    if n > 10:
        h -= 3 if n <= 15 else 4
        flag(hook_line, f"The first sentence has {n} words. Keep it under 10 so it lands in 2 seconds.")
    punchy = beats.has_any(hook, beats.SHOCK + beats.STAKES + ["?"]) or re.search(r"\d", hook)
    if not punchy:
        h -= 3
        flag(hook_line, "The hook has no shock: add danger, a mystery, a number or a question.")
    rep.scores["hook"] = int(max(0, min(10, round(h))))

    # ⚠️ stakes
    per100 = 100 / max(rep.words, 1)
    stakes = beats.count_any(all_text, beats.STAKES)
    early = beats.count_any(" ".join(ln.text for ln in lines[: max(1, len(lines) // 3)]), beats.STAKES)
    rep.scores["stakes"] = int(min(10, round(stakes * per100 * 2.2 + (2 if early else 0))))
    if not stakes:
        rep.tips.append("⚠️ No stakes yet: say early what the hero can lose (a life, a family member, freedom, time).")

    # ⚡ something new every ~5 seconds (≈14 words)
    window = round(5 * paste.WORDS_PER_SECOND)
    seen: set[str] = set()
    good = total = 0
    words_by_line = [(ln, [beats.norm(w) for w in paste.WORD_SPLIT.split(ln.text) if beats.norm(w)]) for ln in lines]
    flat = [(ln, w) for ln, ws in words_by_line for w in ws]
    for k in range(0, len(flat), window):
        chunk = flat[k : k + window]
        if len(chunk) < window * 0.5 and total:
            break
        new = {w for _, w in chunk if len(w) >= 4 and w not in beats.STOP and w not in seen}
        seen |= {w for _, w in chunk}
        total += 1
        if len(new) >= 3:
            good += 1
        else:
            flag(chunk[0][0], "Nothing new for about 5 seconds: add a new detail, action or question.")
    nov = 10.0 * good / max(total, 1)
    for ln in lines:
        for s in _sentences(ln.text):
            if len(s.split()) > 20:
                nov -= 1
                flag(ln, f"A {len(s.split())}-word sentence. Split it into short, punchy sentences.")
        vague = beats.has_any(ln.text, beats.VAGUE)
        if vague:
            nov -= 0.5
            flag(ln, f"Vague word(s): {', '.join(vague[:3])}. Use a specific detail instead.")
    rep.scores["novelty"] = int(max(0, min(10, round(nov))))

    # ❓ curiosity gaps
    cur = beats.count_any(all_text, beats.CURIOSITY)
    rep.scores["curiosity"] = int(min(10, round(cur * per100 * 1.6)))
    if cur == 0:
        rep.tips.append("❓ Open a question early (who? why? what is behind the door?) and answer it late.")

    # 🎁 payoff: a twist or reveal about every 15 seconds, and a real reveal in the second half
    twists = beats.count_any(all_text, beats.TWIST) + beats.count_any(all_text, beats.REVEAL) // 2
    expected = max(1.0, rep.seconds / 15)
    pay = 10 * min(1.0, twists / expected)
    second_half = " ".join(ln.text for ln in lines[len(lines) // 2 :])
    if not beats.has_any(second_half, beats.REVEAL):
        pay -= 3
        rep.tips.append('🎁 Add a reveal in the second half ("that\'s when she realized…", "it was never…").')
    rep.scores["payoff"] = int(max(0, min(10, round(pay))))

    # 🧗 cliffhanger: the last line
    last = lines[-1]
    if beats.RESOLVED_END.search(last.text):
        c = 2
        flag(last, "The ending is closed. End on a question, a threat or a reveal for the next episode.")
    elif last.text.rstrip().endswith(("?", "؟", "…", "...")) or beats.has_any(
        last.text, beats.SHOCK + beats.SCARY + beats.REVEAL
    ):
        c = 10 if len(last.text.split()) <= 14 else 8
    else:
        c = 5
        flag(last, "The last line doesn't pull into the next episode. End on an open question or a new threat.")
    rep.scores["cliffhanger"] = c

    if video_format != "story":
        _explainer_checks(lines, parsed, rep, flag)
    rep.total = int(round(sum(rep.scores.values()) / (10 * len(CATEGORIES)) * 100))
    by_no = {ln.no: ln for ln in lines}
    rep.weak = [{"no": no, "text": by_no[no].text, "why": why} for no, why in sorted(weak.items())]
    target = paste.TARGET_WORDS.get(length, 150)
    if rep.words < target * 0.8:
        rep.tips.append(f"📏 {rep.words} words (~{rep.seconds:.0f} s). Aim for about {target} words.")
    elif rep.words > target * 1.3:
        rep.tips.append(f"📏 {rep.words} words (~{rep.seconds:.0f} s). Aim for about {target}: cut slow parts.")
    return rep
