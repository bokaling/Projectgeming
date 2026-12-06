"""Director pass: captions people can read, pace, shots that show what is said, real objects, layout zones."""

import subprocess

import numpy as np
import pytest
from PIL import Image

from storyforge import captions
from storyforge.audio import align


def _burn(tmp_path, ass_text, size, t, name="f.png"):
    ass = tmp_path / f"{name}.ass"
    ass.write_text(ass_text, encoding="utf-8")
    png = tmp_path / name
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=0x6a7f8f:s={size[0]}x{size[1]}:d=4",
         "-vf", captions.ass_filter(ass), "-ss", f"{t:.2f}", "-frames:v", "1", str(png)],
        check=True,
    )  # fmt: skip
    return np.asarray(Image.open(png).convert("RGB")).astype(int)


def _text_rows(a):
    """Rows and columns of bright caption letters (white or yellow) on the grey-blue test picture."""
    text = (a.min(axis=2) > 200) | ((a[..., 0] > 200) & (a[..., 1] > 170) & (a[..., 2] < 90))
    return np.where(text.any(1))[0], np.where(text.any(0))[0], text


@pytest.mark.parametrize("lang,line", [("en", "HOT SOUP"), ("fa", "سوپ داغ")])
@pytest.mark.parametrize("size", [(400, 711), (711, 400)])  # a phone: a Short held upright, a long video sideways
def test_captions_read_on_a_phone(tmp_path, lang, line, size):
    w = align.proportional(align.split_words(line), 0.0, 2.0)
    a = _burn(tmp_path, captions.build_ass(w, size, "9x16" if size[1] > size[0] else "16x9", lang), size, 1.5)
    rows, cols, _ = _text_rows(a)
    W, H = size
    height = rows.max() - rows.min() + 1
    assert height >= max(16, 0.6 * captions.CAP_H * H), height  # big letters (font 6.5 % of the frame height)
    lo, hi = captions.zone(size, "subtitle")
    assert lo - 0.02 * H <= rows.min() and rows.max() <= hi + 0.01 * H  # in the lower-middle caption band
    assert cols.min() > 0.03 * W and cols.max() < 0.97 * W


def test_highlight_is_a_colour_never_a_box(tmp_path):
    w = align.proportional(align.split_words("Soup gets hot"), 0.0, 3.0)
    a = _burn(tmp_path, captions.build_ass(w, (400, 711), "9x16", "en"), (400, 711), 1.5)
    yellow = (a[..., 0] > 200) & (a[..., 1] > 170) & (a[..., 2] < 90)
    white = a.min(axis=2) > 200
    assert yellow.sum() > 30 and white.sum() > 30  # the said word is yellow, the others stay white
    ys, xs = np.where(yellow)
    box = (ys.max() - ys.min() + 1) * (xs.max() - xs.min() + 1)
    assert yellow.sum() / box < 0.6  # yellow letters with holes between them, not a filled box over the word
    ev = captions.subtitle_events(w, (1080, 1920), "en", 3.0)
    assert len(ev) == 3 and all("\\bord" not in e[3] and "\\3c" not in e[3] for e in ev)


def test_keywords_are_never_cut(tmp_path):
    size = (400, 711)
    long_kw = "2,500 KILOPASCALS INSIDE THE COPPER TUBES"
    ev = captions.keyword_events([{"text": long_kw, "kind": "number", "start": 0, "end": 3}], size, "en", 3.0)
    a = _burn(tmp_path, captions.to_text(captions.keyword_header(size, "9x16", "en"), ev), size, 1.0)
    text = (np.abs(a - [0x6A, 0x7F, 0x8F]).sum(axis=2) > 60)
    cols, rows = np.where(text.any(0))[0], np.where(text.any(1))[0]
    assert cols.min() > 0.03 * size[0] and cols.max() < 0.97 * size[0]  # the whole keyword is inside the picture
    assert rows.max() < captions.zone(size, "keyword")[1] + 0.03 * size[1]  # one line: it never covers the subject
    from storyforge import validate_plan

    plan = {"scenes": [{"keywords": [{"text": long_kw}], "labels": []}]}
    assert any("6 words" in p for p in validate_plan.check(plan, ["Two thousand five hundred."])[1])


def test_farsi_numbers_and_latin_stay_left_to_right():
    from storyforge import publish

    shaped, _ = publish.shape_text("دمای 4 °C", "fa")
    assert "4 °C" in shaped  # the Latin run keeps its order
    ev = captions.subtitle_events(align.proportional(["سال", "1947"], 0, 2), (1080, 1920), "fa", 2.0)
    assert all("1947" in e[3] and e[3].count(captions.RLE) == e[3].count(captions.PDF) for e in ev)
