"""Word-by-word TikTok style captions as an ASS subtitle file (burned in by FFmpeg/libass).

Farsi rules (libass):
* logical-order Unicode (no arabic-reshaper for libass),
* each RTL line wrapped in U+202B … U+202C,
* Vazirmatn font, Spacing 0 (letter spacing breaks Persian),
* burned with the `ass` filter and `shaping=complex`.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

from . import config

RLE, PDF = "‫", "‬"
ACCENTS = {
    "yellow": (255, 230, 0),
    "pink": (255, 46, 151),
    "green": (57, 255, 136),
    "cyan": (0, 229, 255),
    "purple": (176, 92, 255),
    "red": (255, 59, 48),
}
HOOK_SECONDS = 3.0  # on-screen hook text at the top
FONT_EN = "Montserrat ExtraBold"
FONT_FA = "Vazirmatn"


def ass_color(rgb: tuple[int, int, int], alpha: int = 0) -> str:
    r, g, b = rgb
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def is_rtl(lang: str) -> bool:
    return lang == "fa"


def escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


def group_pop(words: list[dict], fmt: str, lang: str) -> list[list[dict]]:
    """Big captions: 1-3 words at a time (a new group at sentence ends and pauses)."""
    max_chars = (13 if fmt == "9x16" else 20) + (3 if is_rtl(lang) else 0)
    groups, cur = [], []
    for w in words:
        if cur:
            length = sum(len(x["w"]) + 1 for x in cur) + len(w["w"])
            if len(cur) >= 3 or length > max_chars or w["s"] - cur[-1]["e"] > 0.35:
                groups.append(cur)
                cur = []
        cur.append(w)
        if w["w"][-1:] in ".!?؟…,،;":
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def _t(sec: float) -> str:
    sec = max(0.0, sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def header(size: tuple[int, int], fmt: str, lang: str, style: str = "highlight", accent: str = "yellow") -> list[str]:
    """ASS header: Main (captions) and Hook (the text at the top in the first 3 s) styles."""
    W, H = size
    rtl = is_rtl(lang)
    font = FONT_FA if rtl else FONT_EN
    bold = -1 if rtl else 0
    base = min(W, H)
    big = style == "pop"
    size_k = (0.096 if fmt == "9x16" else 0.085) if big else (0.08 if fmt == "9x16" else 0.066)
    fontsize = int(base * size_k * (1.12 if rtl else 1.0))  # Persian glyphs look smaller
    margin_v = int(H * (0.30 if fmt == "9x16" else 0.09))
    outline = max(3, int(fontsize * (0.09 if big else 0.075)))
    acc = ACCENTS.get(accent, ACCENTS["yellow"])
    hook_size = int(base * (0.07 if fmt == "9x16" else 0.056) * (1.1 if rtl else 1.0))
    enc = -1 if rtl else 1
    return [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        # Spacing must stay 0 (non-zero letter spacing reverses Persian letters in libass)
        f"Style: Main,{font},{fontsize},{ass_color((255, 255, 255))},{ass_color(acc)},{ass_color((0, 0, 0))},"
        f"{ass_color((0, 0, 0), 0x80)},{bold},0,0,0,100,100,0,0,1,{outline},{max(1, outline // 2)},2,"
        # Encoding -1 = libass detects the base direction; without it Farsi word order comes out mirrored
        f"{int(W * 0.07)},{int(W * 0.07)},{margin_v},{enc}",
        # Hook: black text on a white box at the top (BorderStyle 3 = box in the outline colour)
        f"Style: Hook,{font},{hook_size},{ass_color((10, 10, 14))},{ass_color((10, 10, 14))},{ass_color((255, 255, 255))},"
        f"{ass_color((0, 0, 0), 0xFF)},-1,0,0,0,100,100,0,0,3,{max(8, hook_size // 4)},0,8,"
        f"{int(W * 0.08)},{int(W * 0.08)},{int(H * (0.11 if fmt == '9x16' else 0.07))},{enc}",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]


def hook_event(text: str, lang: str, seconds: float = HOOK_SECONDS) -> tuple[float, float, str, str]:
    """The on-screen hook text (top of the screen, first 3 s), popping in."""
    rtl = is_rtl(lang)
    t = escape(text.strip().upper() if not rtl else text.strip())
    pop = r"{\fscx70\fscy70\t(0,120,\fscx104\fscy104)\t(120,200,\fscx100\fscy100)\fad(0,150)}"
    return (0.0, seconds, "Hook", pop + _wrap(t, rtl))


def caption_events(
    words: list[dict],
    size: tuple[int, int],
    fmt: str,
    lang: str,
    accent: str = "red",
    uppercase: bool = True,
    total: float | None = None,
    single: bool = False,
) -> list[tuple]:
    """Story captions: 1-3 big popping words (single = one word at a time), key words in the accent colour."""
    from .beats import is_key, key_word_index  # noqa: PLC0415

    rtl = is_rtl(lang)
    hl = ass_color(ACCENTS.get(accent, ACCENTS["red"]))
    words = [w for w in words if w.get("w")]
    events = []
    groups = [[w] for w in words] if single else group_pop(words, fmt, lang)
    for gi, g in enumerate(groups):
        start = g[0]["s"]
        nxt = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else (total or g[-1]["e"] + 0.5)
        end = max(g[-1]["e"], min(nxt, g[-1]["e"] + 0.35))
        texts = [escape(w["w"].upper() if (uppercase and not rtl) else w["w"]) for w in g]
        key = key_word_index([w["w"] for w in g]) if len(g) > 1 else (0 if is_key(g[0]["w"]) else -1)
        parts = [f"{{\\c{hl}}}{tx}{{\\c&H00FFFFFF&}}" if j == key else tx for j, tx in enumerate(texts)]
        pop = r"{\fscx78\fscy78\t(0,90,\fscx106\fscy106)\t(90,160,\fscx100\fscy100)}"
        events.append((start, end, "Main", pop + _wrap(" ".join(parts), rtl)))
    return events


def to_text(head: list[str], events: list[tuple]) -> str:
    body = [f"Dialogue: {1 if st == 'Hook' else 0},{_t(s)},{_t(e)},{st},,0,0,0,,{text}" for s, e, st, text in events]
    return "\n".join(head + body) + "\n"


def build_ass(
    words: list[dict], size: tuple[int, int], fmt: str, lang: str, total: float | None = None, hook: str = ""
) -> str:
    """The narration captions (and the hook text at the top) of a whole video as one ASS file."""
    events = subtitle_events(words, size, lang, total)
    if hook:
        events = [hook_event(hook, lang)] + events
    head = two_layer_header(size, fmt, lang)
    if hook:
        k = head.index("[Events]") - 1
        head = head[:k] + [ln for ln in header(size, fmt, lang) if ln.startswith("Style: Hook")] + head[k:]
    return to_text(head, events)


def slice_events(events: list[tuple], t0: float, t1: float) -> list[tuple]:
    """The events seen between t0 and t1, with times starting at 0 (captions of one scene clip)."""
    out = []
    for s, e, st, text in events:
        if e <= t0 + 1e-3 or s >= t1 - 1e-3:
            continue
        if s < t0 - 0.05:  # started in the scene before: no second pop animation
            text = re.sub(r"\\t\([^)]*\)|\\fscx\d+|\\fscy\d+|\\fad\(\d+,\d+\)", "", text).replace("{}", "")
        out.append((round(max(0.0, s - t0), 3), round(min(t1, e) - t0, 3), st, text))
    return out


def _wrap(text: str, rtl: bool) -> str:
    return f"{RLE}{text}{PDF}" if rtl else text


def write_ass(path: Path, words: list[dict], size, fmt, lang, total=None, hook: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_ass(words, size, fmt, lang, total=total, hook=hook), encoding="utf-8")
    return path


def ass_filter(ass_path: Path) -> str:
    """FFmpeg filter that burns the captions with full text shaping (needed for Farsi)."""

    def q(p: Path) -> str:
        return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

    return f"ass=filename='{q(ass_path)}':fontsdir='{q(config.FONTS_DIR)}':shaping=complex"


# ---------------------------------------------------------------------------------------------------------------
# Layout zones and text fitting (director pass): every overlay has its own band of the frame, text is never cut
# ---------------------------------------------------------------------------------------------------------------

CAP_H = 0.065  # narration caption letters (font size): 6.5 % of the frame height, in 9:16 and 16:9 alike
KEY_H = {"tall": 0.058, "wide": 0.07}  # the big keyword up top (one line, shrunk to fit, never cut)
ZONES = {  # (top, bottom) of each overlay's band as a share of the frame height: nothing overlaps
    "tall": {"keyword": (0.035, 0.135), "hud": (0.145, 0.40), "subtitle": (0.60, 0.765), "buttons": (0.80, 1.0)},
    "wide": {"keyword": (0.03, 0.13), "hud": (0.14, 0.45), "subtitle": (0.80, 0.93), "buttons": (0.94, 1.0)},
}
SIDE = 0.08  # captions keep 8 % of the width free on both sides (platform buttons on the right)
LIBASS_EM = {"en": 0.64, "fa": 0.57}  # libass fits ascender + descender in the ASS size: the letters come out smaller


def ass_size(em_px: float, lang: str) -> int:
    """The ASS font size that draws letters em_px tall (em) with libass (measured on Montserrat / Vazirmatn)."""
    return int(round(em_px / LIBASS_EM["fa" if is_rtl(lang) else "en"]))


def zone(size: tuple[int, int], name: str) -> tuple[float, float]:
    """(top, bottom) of a zone in pixels."""
    a, b = ZONES["tall" if size[1] >= size[0] else "wide"][name]
    return a * size[1], b * size[1]


@functools.lru_cache(maxsize=8)
def _font(lang: str, px: int = 100):
    from PIL import ImageFont  # noqa: PLC0415

    name = "Vazirmatn-Bold.ttf" if is_rtl(lang) else "Montserrat-ExtraBold.ttf"
    return ImageFont.truetype(str(config.FONTS_DIR / name), px)


def text_width(text: str, lang: str, px: float) -> float:
    """Width in pixels of `text` at font size px (Farsi unshaped: a little wider than the real thing, so safe)."""
    try:
        return _font(lang).getlength(text) * px / 100.0
    except OSError:  # font missing: a generous guess
        return len(text) * px * 0.62


def fit_lines(words: list[str], lang: str, px: float, width: float, max_lines: int) -> tuple[list[str], float]:
    """Break words into at most max_lines lines no wider than width; (lines, scale ≤ 1 so the widest fits)."""
    lines: list[str] = []
    for w in words:
        if lines and text_width(lines[-1] + " " + w, lang, px) <= width:
            lines[-1] += " " + w
        else:
            lines.append(w)
    while len(lines) > max_lines:  # too many lines: join the two shortest neighbours (then shrink)
        k = min(range(len(lines) - 1), key=lambda j: len(lines[j]) + len(lines[j + 1]))
        lines[k : k + 2] = [lines[k] + " " + lines[k + 1]]
    widest = max(text_width(ln, lang, px) for ln in lines)
    return lines, min(1.0, width / max(widest, 1.0))


# ---------------------------------------------------------------------------
# 3D explainer: small keyword captions at the top, colored by meaning
# ---------------------------------------------------------------------------

KEY_COLORS = {
    "problem": (255, 92, 92),
    "part": (255, 170, 60),
    "number": (255, 255, 255),
    "info": (120, 235, 225),
    "wow": (255, 214, 10),
}


def keyword_header(size: tuple[int, int], fmt: str, lang: str) -> list[str]:
    """ASS styles for the top keywords (one style per meaning)."""
    W, H = size
    rtl = is_rtl(lang)
    font = FONT_FA if rtl else FONT_EN
    fs = ass_size(H * KEY_H["tall" if H >= W else "wide"] * (1.1 if rtl else 1.0), lang)  # big and bold on a phone
    outline = max(5, fs // 8)
    margin = int(zone(size, "keyword")[0])  # one line inside the keyword band, above the subject
    enc = -1 if rtl else 1
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
    ]
    for kind, rgb in KEY_COLORS.items():
        # Spacing must stay 0 (non-zero letter spacing reverses Persian letters in libass)
        lines.append(
            f"Style: Key_{kind},{font},{fs},{ass_color(rgb)},{ass_color(rgb)},{ass_color((6, 20, 24))},"
            f"{ass_color((0, 0, 0), 0x90)},{-1 if rtl else 0},0,0,0,100,100,0,0,1,{outline},{max(1, outline // 2)},"
            f"8,{int(W * 0.08)},{int(W * 0.08)},{margin},{enc}"
        )
    lines += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    return lines


def keyword_events(items: list[dict], size: tuple[int, int], lang: str, total: float) -> list[tuple]:
    """items: [{"text", "kind", "start", "end"}] (seconds) → events (start, end, style, text). One at a time, always
    on one line inside the keyword band: a long keyword is drawn smaller, never cut."""
    W, H = size
    rtl = is_rtl(lang)
    px = H * KEY_H["tall" if H >= W else "wide"] * (1.1 if rtl else 1.0)
    items = sorted(items, key=lambda x: x["start"])
    events = []
    for k, it in enumerate(items):
        end = min(it["end"], items[k + 1]["start"]) if k + 1 < len(items) else min(it["end"], total)
        if end - it["start"] < 0.15:
            continue
        text = escape(it["text"].upper() if not rtl else it["text"])
        fit = min(1.0, W * 0.84 / max(text_width(text, lang, px), 1.0))
        fs = rf"\fs{ass_size(px * fit, lang)}" if fit < 0.999 else ""
        pop = r"{\blur1.5" + fs + r"\fscx70\fscy70\t(0,110,\fscx106\fscy106)\t(110,180,\fscx100\fscy100)}"
        style = f"Key_{it.get('kind') if it.get('kind') in KEY_COLORS else 'info'}"
        events.append((round(it["start"], 3), round(end, 3), style, pop + _wrap(text, rtl)))
    return events


# ---------------------------------------------------------------------------------------------------------------
# Narration captions for 3D explainers and documentaries: 2-4 big bold words in the lower middle, the word being
# said turns yellow (a colour change, never a box over it), a thick dark outline so it reads on any picture. One
# big coloured keyword at the top for wow facts (MORE AIR, 10x SMALLER, 40,000 VOLTS).
# ---------------------------------------------------------------------------------------------------------------

HIGHLIGHT = (255, 214, 10)


def two_layer_header(size: tuple[int, int], fmt: str, lang: str) -> list[str]:
    W, H = size
    rtl = is_rtl(lang)
    head = keyword_header(size, fmt, lang)
    fs = ass_size(H * CAP_H * (1.08 if rtl else 1.0), lang)  # Persian glyphs look smaller
    margin = int(H - zone(size, "subtitle")[1])  # the bottom of the caption band, above the app buttons
    font = FONT_FA if rtl else FONT_EN
    sub = (
        f"Style: Sub,{font},{fs},{ass_color((255, 255, 255))},{ass_color(HIGHLIGHT)},"
        f"{ass_color((0, 0, 0))},{ass_color((0, 0, 0), 0x60)},-1,0,0,0,100,100,0,0,1,"
        f"{max(3, round(fs * 0.07))},{max(2, round(fs * 0.03))},2,{int(W * SIDE)},{int(W * SIDE)},{margin},"
        f"{-1 if rtl else 1}"
    )
    k = head.index("[Events]") - 1
    return head[:k] + [sub] + head[k:]


def subtitle_groups(words: list[dict], size: tuple[int, int], lang: str) -> list[list[dict]]:
    """2-4 words a caption (one alone only at a sentence end or a long pause) that fit the caption band."""
    W, H = size
    px = H * CAP_H * (1.08 if is_rtl(lang) else 1.0)
    room = W * (1 - 2 * SIDE) * (2 if H >= W else 1) * 0.92  # two lines on 9:16, one on 16:9
    groups, cur = [], []
    for w in words:
        if cur and (
            len(cur) >= 4
            or (len(cur) >= 2 and w["s"] - cur[-1]["e"] > 0.45)
            or text_width(" ".join(x["w"] for x in cur + [w]), lang, px) > room
        ):
            groups.append(cur)
            cur = []
        cur.append(w)
        if w["w"][-1:] in ".!?؟…" or (w["w"][-1:] in ",;:،" and len(cur) >= 2):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    out: list[list[dict]] = []  # a lone word joins its neighbour (≤ 4 words), or takes one from it (3 + 2)
    for g in groups:
        if out and len(g) == 1 and out[-1][-1]["w"][-1:] not in ".!?؟…" and g[0]["s"] - out[-1][-1]["e"] < 0.45:
            if len(out[-1]) < 4:
                out[-1] = out[-1] + g
                continue
            g = [out[-1].pop()] + g
        out.append(g)
    return out


def subtitle_events(words: list[dict], size: tuple[int, int], lang: str, total: float | None = None) -> list[tuple]:
    """The narration in the lower middle: one event per spoken word, the whole 2-4 word group stays and the word
    being said turns yellow (karaoke). Lines are broken here with the real font widths and shrunk if needed."""
    W, H = size
    rtl = is_rtl(lang)
    words = [w for w in words if w.get("w")]
    px = H * CAP_H * (1.08 if rtl else 1.0)
    hl = ass_color(HIGHLIGHT)
    events = []
    groups = subtitle_groups(words, size, lang)
    for gi, g in enumerate(groups):
        nxt = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else (total or g[-1]["e"] + 0.5)
        end = max(g[-1]["e"], min(nxt, g[-1]["e"] + 0.3))
        lines, scale = fit_lines([x["w"] for x in g], lang, px, W * (1 - 2 * SIDE) * 0.96, 2 if H >= W else 1)
        sizes = [len(ln.split()) for ln in lines]
        fs = rf"\fs{ass_size(px * scale, lang)}" if scale < 0.999 else ""
        for k, w in enumerate(g):
            ws = g[0]["s"] if k == 0 else w["s"]
            we = g[k + 1]["s"] if k + 1 < len(g) else end
            if we <= ws:
                continue
            j, rows = 0, []
            for n in sizes:
                row = []
                for x in g[j : j + n]:
                    tx = escape(x["w"])
                    row.append(f"{{\\c{hl}}}{tx}{{\\c&HFFFFFF&}}" if x is w else tx)
                rows.append(_wrap(" ".join(row), rtl))
                j += n
            pre = "{" + (r"\fad(60,0)" if k == 0 else "") + fs + "}"
            events.append((round(ws, 3), round(we, 3), "Sub", pre.replace("{}", "") + r"\N".join(rows)))
    return events
