"""🩺 Script doctor: scores a script offline (never changes it).

* `score`: retention for stories (0-10 each): 🪝 hook · ⚠️ stakes · ⚡ something new every 5 s · ❓ curiosity ·
  🎁 payoff · 🧗 cliffhanger, plus explainer checks; weak lines with the reason and what to do.
* `guide_score`: the 7 rules of docs/SCRIPT_GUIDE.md (0-10 each) for explainers and documentaries.

    python -m storyforge.doctor plans/<slug>/script.txt [--format documentary]   # exit 1 if a rule is under 7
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
        year = beats.history_year(ln.text)
        if year and paste.count_words(ln.text) > beats.HISTORY_WORDS:
            flag(
                ln,
                f"A history beat ({year}) is one short line (≤ {beats.HISTORY_WORDS} words, about 4 s): when, who, the key action.",
            )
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


# ------------------------------------------------------------------ the 7 rules of docs/SCRIPT_GUIDE.md
GUIDE = [
    ("hook", "🪝 Hook: a question in the first 2 s"),
    ("promise", "🤝 The second sentence keeps the promise"),
    ("story", "📖 A story, not a list"),
    ("analogy", "🍳 One everyday analogy"),
    ("wait_what", "😮 A “wait, what?” moment in the middle"),
    ("spoken", "🗣️ Short spoken sentences, contractions"),
    ("payoff", "🎁 Payoff, then one comment question"),
]
PASS = 7  # a rule under this gets rewritten
PROMISE = re.compile(
    r"\b(here's|here is|let's|watch|inside|the answer|the secret|the reason|it's not|it isn't|actually|turns out|"
    r"you're about to|what happens|hiding|hidden)\b|(جواب|راز|پنهان|مخفی|داخل|درون|ببینیم|دلیل)\w*",  # Farsi: +ش, +ش‌
    re.I,
)
LIST_START = re.compile(
    r"^(first|firstly|second|secondly|third|fourth|fifth|next|finally|lastly|also|number \w+|"
    r"step \w+|#\d|اول|دوم|سوم|بعدی|در آخر|سپس)\b",
    re.I,
)
CAUSE = re.compile(
    r"\b(so|then|but|because|which means|that's why|until|when|and that|پس|بعد|اما|ولی|چون|برای همین|وقتی|تا)\b", re.I
)
ANALOGY = re.compile(  # "like a crowd", "the same trick as sucking gas out with a hose", "works the way a … does"
    r"\b(like (?:an?|the|your|you|when|how|two|three|\w+ing)|(?:the )?same \w+ as|same as|similar to|"
    r"as \w+ as|the way (?:an?|you|your)|imagine|think of|picture this|it's basically|the size of|"
    r"مثل|مانند|تصور کن)\b",
    re.I,
)
WOW = re.compile(
    r"\b(wait|weird|crazy|strange|insane|wild|surprising|here's the \w+|the secret|the trick|turns out|actually|"
    r"don't|doesn't|isn't|aren't|never|not at all|myth|عجیب|اصلاً|هرگز|در واقع|باورت|جالب)\b",
    re.I,
)
CONTRACTION = re.compile(r"\b\w+'(s|re|t|ll|ve|d|m)\b", re.I)
VIEWER = re.compile(r"\b(you|your|would|which|guess|comment|تو|شما|کامنت|بنویس|کدام|کدوم|حدس)\b", re.I)
ANSWER = re.compile(
    r"\b(that's why|which is why|so|because|now you know|the answer|that's how|برای همین|به همین دلیل|پس|چون)\b", re.I
)


def guide_score(text: str, video_format: str = "how_it_works", series: bool = False) -> dict[str, tuple[int, str]]:
    """{rule: (0-10, what to fix or '')} for the 7 rules of docs/SCRIPT_GUIDE.md. series = a part with a next
    part: rule 7 asks for a cliffhanger instead of the answer and a comment question."""
    first = (paste.split_scripts(text) or [""])[0]
    sents = [x for ln in spoken_lines(first) for x in _sentences(ln.text)]
    if not sents:
        return {k: (0, "Write the script first.") for k, _ in GUIDE}
    out = {}
    s1, n1 = sents[0], len(sents[0].split())
    h, why = 10, []
    if not s1.rstrip().endswith(("?", "؟")):
        h -= 3
        why.append("make it a question")
    if n1 > 10:
        h -= 3 if n1 <= 14 else 5
        why.append(f"{n1} words: keep it to 10 (2 seconds)")
    if beats.SLOW_INTRO.match(s1):
        h -= 4
        why.append("a slow intro: start with the question")
    out["hook"] = (max(0, h), "; ".join(why))
    s2 = sents[1] if len(sents) > 1 else ""
    shared = {w for w in re.findall(r"\w{4,}", s1.lower()) if w not in beats.STOP} & set(
        re.findall(r"\w{4,}", s2.lower())
    )
    ok = bool(s2) and (PROMISE.search(s2) or shared)
    out["promise"] = (10, "") if ok else (4, "say the answer is coming, or name the hidden thing it's about")
    lists = sum(1 for x in sents if LIST_START.match(x.strip()))
    causes = len(CAUSE.findall(" ".join(sents)))
    st = 10 - 3 * lists - max(0, 3 - causes)
    if video_format == "top_list":  # a countdown is a list on purpose
        st = 10
    out["story"] = (max(0, min(10, st)), "" if st >= PASS else "link the lines: so, then, but, because (no First/Next)")
    na = len(ANALOGY.findall(" ".join(sents)))
    out["analogy"] = {0: (3, "add one everyday picture: “like a …”"), 1: (10, ""), 2: (8, "")}.get(
        na, (6, f"{na} analogies: keep the best one")
    )
    third = max(1, len(sents) // 3)
    middle = " ".join(sents[third : len(sents) - third] or sents)
    if WOW.search(middle) or re.search(r"\d|billion|million|thousand", middle):
        out["wait_what"] = (10, "")
    elif WOW.search(" ".join(sents)):
        out["wait_what"] = (6, "move the surprise to the middle")
    else:
        out["wait_what"] = (2, "add a surprising fact or a busted myth halfway")
    lens = [len(x.split()) for x in sents]
    avg, long = sum(lens) / len(lens), sum(1 for n in lens if n > 18)
    nc = len(CONTRACTION.findall(" ".join(sents)))
    fa = bool(re.search("[\u0600-\u06ff]", first))  # Farsi has no contractions to ask for
    sp = 10 - max(0.0, avg - 11) * 0.8 - 1.5 * long - (0 if fa else 2 if nc == 0 else 1 if nc == 1 else 0)
    tip = [f"{long} sentences over 18 words"] if long else []
    tip += [f"average {avg:.0f} words"] if avg > 13 else []
    tip += ["use contractions (it's, don't)"] if nc < 2 and not fa else []
    out["spoken"] = (int(max(0, min(10, round(sp)))), "; ".join(tip))
    last, before = sents[-1], (sents[-2] if len(sents) > 1 else "")
    if series:  # Part 1 of 2: keep the answer for the next part, end on an open question or a threat
        open_end = last.rstrip().endswith(("?", "؟", "…", "...")) or beats.has_any(
            last, beats.SHOCK + beats.SCARY + beats.REVEAL
        )
        c = (6 if open_end else 0) + (0 if beats.RESOLVED_END.search(last) else 4)
        out["payoff"] = (
            c,
            "" if c >= PASS else "end on a cliffhanger for the next part (an open question or a threat)",
        )
        return out
    pay, tip = 0, []
    if last.rstrip().endswith(("?", "؟")) and VIEWER.search(last):
        pay += 5
    else:
        tip.append("end with ONE question to the viewer")

    def stems(x: str) -> set:
        return (
            {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", x.lower())} - beats.STOP - {"does", "how", "why", "what"}
        )

    answers_hook = stems(sents[0]) & stems(before)  # "A fan cools people, not rooms" answers "does a fan cool…?"
    if ANSWER.search(before) or ANSWER.search(last.split("?")[0] if "?" in last else "") or answers_hook:
        pay += 5
    else:
        tip.append("answer the hook just before the last line")
    if sum(x.count("?") for x in sents[-2:]) > 1:
        pay -= 2
        tip.append("only one question at the end")
    out["payoff"] = (max(0, pay), "; ".join(tip))
    return out


def length_score(text: str, length: str = "short", video_format: str = "how_it_works") -> tuple[int, str]:
    """A Short lasts 45-60 s at a calm pace (paste.WORDS_PER_MINUTE, pauses included): not 40 s of rushed speech."""
    if length != "short":
        return 10, ""
    words = paste.count_words(" ".join(ln.text for ln in spoken_lines(text)))
    sec = words / (paste.WORDS_PER_MINUTE / 60 * paste.narrator_speed(video_format))
    lo, hi = paste.SHORT_SECONDS
    off = max(lo - sec, sec - hi, 0.0)
    per = paste.WORDS_PER_MINUTE / 60 * paste.narrator_speed(video_format)
    tip = f"{words} words ≈ {sec:.0f} s: a Short is {lo}-{hi} s, about {lo * per:.0f}-{hi * per:.0f} words"
    return max(0, 10 - int(off * 1.2 + 0.999)), tip if off else ""  # 2.5 s off still passes (7)


def main(argv=None) -> int:
    import argparse  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415

    ap = argparse.ArgumentParser(prog="python -m storyforge.doctor", description="Score a script, rule by rule")
    ap.add_argument("script", type=Path)
    ap.add_argument("--format", default="how_it_works")
    ap.add_argument("--series", action="store_true", help="a series part with a next part: end on a cliffhanger")
    ap.add_argument("--length", default="short", choices=["short", "long"], help="short = a 45-60 s Short")
    args = ap.parse_args(argv)
    try:
        text = args.script.read_text(encoding="utf-8")
    except OSError as e:
        print(f"❌ Couldn't read the script ({e}). Check the path.")
        return 2
    if args.format == "story":
        rep = score(text, video_format="story")
        rows = [(label, rep.scores[k], "") for k, label in CATEGORIES]
    else:
        g = guide_score(text, args.format, args.series)
        rows = [(label, g[k][0], g[k][1]) for k, label in GUIDE]
    rows.append(("Length (calm pace)", *length_score(text, args.length, args.format)))
    for label, sc, tip in rows:
        print(f"{'✅' if sc >= PASS else '❌'} {sc:2d}/10  {label}" + (f"  → {tip}" if tip and sc < PASS else ""))
    bad = [r for r in rows if r[1] < PASS]
    print(f"{'✅ Every rule scores 7 or more.' if not bad else f'✏️ Rewrite {len(bad)} rule(s) under 7.'}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
