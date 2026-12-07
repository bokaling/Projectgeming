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


# ---------------------------------------------------------------- Part 2: pace and voice
def test_pace_is_measured_while_speaking_and_corrected(monkeypatch):
    from storyforge.audio import tts

    words = [{"w": "w", "s": k * 0.5, "e": k * 0.5 + 0.35} for k in range(10)]  # 0.35 s a word, 0.15 s gaps
    assert abs(tts.pace(words) - 10 / (10 * 0.35 + 9 * 0.15) * 60) < 0.1
    words[5:] = [{**w, "s": w["s"] + 2, "e": w["e"] + 2} for w in words[5:]]  # a long pause is not speaking time
    assert abs(tts.pace(words) - 10 / (10 * 0.35 + 8 * 0.15) * 60) < 0.1
    speeds = []

    def synth(eng, voice, text, lang, speed):  # a fast voice: 0.2 s a word at speed 1
        speeds.append(speed)
        n = len(text.split())
        ws = [{"w": w, "s": k * 0.2 / speed, "e": (k + 1) * 0.2 / speed} for k, w in enumerate(text.split())]
        return np.full(int(n * 0.2 / speed * tts.SR), 0.1, np.float32), ws

    monkeypatch.setattr(tts, "_synth", synth)
    x, w = tts._speak_samples("one two three four five six seven eight", "en", "kokoro", "bm_fable", 1.0)
    assert speeds[0] == 1.0 and speeds[-1] < 1.0  # 300 wpm was said again, slower
    assert tts.PACE[0] - 5 <= tts.pace(w) <= tts.PACE[1] + 5
    assert tts.DEFAULT_VOICE["en"]["voice"] == "bm_fable" and 0.85 <= tts.base_speed(tts.DEFAULT_VOICE["en"]) <= 0.95


def test_a_rushed_voice_fails_the_render_check(tmp_path, monkeypatch):
    from storyforge.audio import tts

    fast = [{"w": "w", "s": k * 0.3, "e": k * 0.3 + 0.28} for k in range(40)]  # 200 wpm
    assert tts.pace(fast) > tts.PACE_FAIL


def test_speech_text_is_normalized_and_captions_keep_the_written_words():
    from storyforge.audio import tts

    said = dict(tts.speech_words("In 1947, it was A or B at 4 °C and 100% and 2.45GHz with 1500 watts."))
    assert said["1947,"] == "nineteen forty-seven," and said["A"] == "A," and said["°C"] == "degrees Celsius"
    assert said["100%"] == "100 percent" and said["2.45GHz"] == "2.45 gigahertz" and said["1500"] == "1500"
    pairs = tts.speech_words("In 1947 it")
    spoken = [{"w": x, "s": k, "e": k + 0.5} for k, x in enumerate("In nineteen forty-seven it".split())]
    assert [(w["w"], w["s"], w["e"]) for w in tts.regroup(pairs, spoken)] == [
        ("In", 0, 0.5), ("1947", 1, 2.5), ("it", 3, 3.5)]  # fmt: skip


def test_no_garbled_tails(sf_root, tmp_path):
    """The last 0.5 s of every line: nothing but room tone after the last word (a garbled tail is noise there)."""
    from storyforge.audio import tts

    rng = np.random.default_rng(1)
    speech = 0.3 * np.sin(np.arange(int(tts.SR * 1.0)) / tts.SR * 2 * np.pi * 180).astype(np.float32)
    garble = 0.15 * rng.normal(size=int(tts.SR * 0.4)).astype(np.float32)  # what Kokoro sometimes adds
    words = [{"w": "hello", "s": 0.0, "e": 1.0}]
    raw = np.concatenate([speech, garble])
    assert tts.tail_noise(raw, words) > -20  # the check sees the garble…
    clean = tts.clean_tail(raw, words)
    assert tts.tail_noise(clean, words) < -40  # …and clean_tail removes it
    for line in ("The soup gets hot.", "Is it A or B?"):
        out = tmp_path / "l.wav"
        _, w = tts.speak(line, "en", {"engine": "espeak", "voice": "m3"}, out)
        x, _sr = tts.read_wav(out)
        assert tts.tail_noise(x, w) < -35, line


def test_a_short_is_45_to_60_seconds_at_a_calm_pace():
    from storyforge import doctor

    line = "NARRATOR: The soup gets hot because water molecules spin back and forth very fast.\n"  # 14 words
    assert doctor.length_score("[SCENE] a\n" + line * 3)[0] < 7  # 42 words: a rushed 18 s
    assert doctor.length_score("[SCENE] a\n" + line * 9)[0] == 10  # 126 words ≈ 54 s
    assert doctor.length_score("[SCENE] a\n" + line * 14)[0] < 7  # 196 words: too long for a Short
    assert doctor.length_score("[SCENE] a\n" + line * 3, length="long")[0] == 10


# ---------------------------------------------------------------- Part 3: every shot shows what is said


def test_description_words_must_match_the_part_they_describe():
    from storyforge import validate_plan as V
    from storyforge.world import mesh as M
    from storyforge.world.mesh import Model

    m = Model()
    m.add("coil", M.box(0.4, 0.4, 0.4), "#8a8f95", material="metal")  # grey block
    m.add("ropes", M.merge(*[M.xf(M.cylinder(0.02, 3.0, 6), (x, 0, 0)) for x in (-0.2, 0, 0.2)]), "#2e3338")
    assert any("copper" in p for p in V.look_problems(m, "coil", ["copper"]))
    assert not V.look_problems(m, "coil", ["steel"])
    assert any("has 3" in p for p in V.look_problems(m, "ropes", ["four"]))  # three ropes merged in one mesh
    assert not V.look_problems(m, "ropes", ["three"])
    m.add("tubes", M.box(0.5, 0.5, 0.6), "#b87333")
    assert any("long tubes" in p for p in V.look_problems(m, "tubes", []))


def test_the_script_and_the_world_agree_on_numbers_people_names_and_the_hook():
    from storyforge import validate_plan as V

    lift = {"id": "lift", "asset": "elevator", "params": {"floors": 4}}
    plan = {"objects": [lift], "scenes": [{"camera": {"target": "lift", "move": "orbit"}}] * 2}
    probs = V.world_problems(plan, ["Why do lifts never fall?", "It stops at floor 30. Two passengers ride."])
    assert any("floor 30" in p for p in probs) and any("2 passengers" in p for p in probs)
    lift["params"]["floors"] = 30
    assert not any("floor" in p for p in V.world_problems(plan, ["Why?", "It stops at floor 30."]))

    fridge = {"objects": [{"id": "f", "asset": "fridge"}, {"id": "p", "asset": "person"}],
              "scenes": [{"camera": {"target": "p", "move": "orbit", "angle": 20}}]}  # fmt: skip
    probs = V.world_problems(fridge, ["Why is the back of your fridge warm?"])
    assert any("hook asks about" in p for p in probs) and any("from behind" in p for p in probs)
    fridge["scenes"][0]["camera"] = {"target": "f", "move": "orbit", "angle": 180}
    assert not V.world_problems(fridge, ["Why is the back of your fridge warm?"])
    assert any("nobody is in the world" in p for p in V.world_problems({"objects": [], "scenes": [{}]}, ["A worker."]))

    cards = {"objects": [], "scenes": [{"keywords": [{"text": "TOWER 7"}, {"text": "2.5 BILLION"}]}]}
    probs = V.world_problems(cards, ["Tower Nine has a secret."])
    assert any("Tower Nine" in p for p in probs) and any("2.5 is never said" in p for p in probs)


def test_a_machine_is_seen_whole_before_it_is_cut_open():
    from storyforge import validate_plan as V
    from storyforge.world.scene import ESTABLISH

    from test_round2 import _world

    w = _world(
        [{"camera": {"move": "orbit", "target": "e"}, "actions": [{"do": "cutaway", "target": "e"}]},
         {"camera": {"move": "orbit", "target": "e"}, "actions": [{"do": "xray", "target": "e"}]}],
        [{"id": "e", "asset": "car_engine", "area": "a"}],
    )  # fmt: skip
    cuts = sorted((e.scene, e.start) for e in w.events if e.do in ("cutaway", "xray"))
    assert cuts[0][1] >= ESTABLISH - 1e-6  # shot 1 opens it only after the establishing look
    assert cuts[1][1] < w.scenes[1]["start"] + ESTABLISH  # it was seen whole already: shot 2 may open it at once
    plan = {"objects": [{"id": "e", "asset": "car_engine"}], "scenes": [{"camera": {"target": "e", "move": "macro"}}]}
    assert any("show it whole first" in p for p in V.world_problems(plan, ["An engine."]))


def test_a_macro_shot_keeps_its_machine_as_a_faint_outline_behind_the_part():
    from test_round2 import _world

    w = _world(
        [{"camera": {"move": "macro", "target": "e.spark"}}], [{"id": "e", "asset": "car_engine", "area": "a"}]
    )
    ghosts = [d for d in w.frame(2.5).draws if d.opacity == 0.22 and not d.shadow]
    assert ghosts, "the rest of the engine must show as a faint outline (context), not a part floating alone"
    assert len(ghosts) == len([d for d in w.frame(4.0).draws if d.opacity == 0.22 and not d.shadow])  # one per shot


# ---------------------------------------------------------------- Part 4: variety, endings, big moments


def _world10(scenes, objects, areas=None, dur=10.0, **top):
    from storyforge.world import plan as P
    from storyforge.world.scene import World, freeze_layout

    raw = {"areas": areas or [{"id": "a", "setting": "studio"}], "objects": objects, "scenes": scenes, **top}
    plan, _ = P.validate(raw, None)
    freeze_layout(plan)
    n = len(plan["scenes"])
    tl = {
        "scenes": [{"id": s["id"], "start": dur * k, "dur": dur, "voice": dur - 0.5} for k, s in enumerate(plan["scenes"])],
        "words": [], "total": dur * n + 3.6, "end": {"start": dur * n, "dur": 3.6, "kind": "overview"},
    }  # fmt: skip
    return World(plan, tl, (270, 480))


def test_no_framing_more_than_twice_in_a_row_or_three_times_a_video():
    from storyforge.world import plan as P

    raw = {"areas": [{"id": "a", "setting": "studio"}], "objects": [{"id": "e", "asset": "car_engine", "area": "a"}],
           "scenes": [{"camera": {"move": "orbit", "target": "e"}} for _ in range(8)]}  # fmt: skip
    plan, fixes = P.validate(raw, None)
    fam = [P.FAMILY[s["camera"]["move"]] for s in plan["scenes"]]
    assert all(not (fam[k] == fam[k - 1] == fam[k - 2]) for k in range(2, len(fam))), fam
    assert max(fam.count(f) for f in fam) <= 3 and fam[0] == "orbit"  # the hook shot is never changed
    assert plan["scenes"][-1]["camera"]["move"] != "static" and any("framing" in f for f in fixes)
    again, _ = P.validate(plan, None)
    assert [s["camera"]["move"] for s in again["scenes"]] == [s["camera"]["move"] for s in plan["scenes"]]


@pytest.mark.parametrize("move", ["static", "low_angle", "push_in", "top_down", "macro", "close_up"])
def test_no_still_picture_longer_than_3_seconds(move):
    tgt = "e.piston" if move in ("macro", "close_up") else "e"
    w = _world10([{"camera": {"move": "orbit", "target": "e"}}, {"camera": {"move": move, "target": tgt}},
                  {"camera": {"move": "orbit", "target": "e"}}], [{"id": "e", "asset": "car_engine", "area": "a"}])  # fmt: skip
    assert w._cams[1]["move"] == move
    for t in np.arange(w.flight(1), w.scenes[1]["dur"] - 3.0, 0.25):
        e0, t0, _, _ = w.camera(1, t)
        e1, _, _, _ = w.camera(1, t + 3.0)
        assert np.linalg.norm(e1 - e0) / np.linalg.norm(e0 - t0) > 0.04, f"{move}: still from {t:.2f} s"


def test_the_ending_is_a_moving_payoff_with_its_machine_working():
    from storyforge.world import plan as P

    raw = {"areas": [{"id": "a", "setting": "studio"}], "objects": [{"id": "e", "asset": "car_engine", "area": "a"}],
           "scenes": [{"camera": {"move": "orbit", "target": "e"}}, {"camera": {"move": "static", "target": "e"}}]}  # fmt: skip
    plan, _ = P.validate(raw, None)
    last = plan["scenes"][-1]
    assert last["camera"]["move"] != "static" and any(a["do"] == "spin" for a in last["actions"])


def test_a_big_moment_has_slow_motion_a_jolt_and_a_hud_reaction():
    from storyforge.world.scene import slowmo

    assert slowmo(0.5) == pytest.approx(0.2) and slowmo(3.0) == pytest.approx(2.16)  # slow first, then real speed
    assert all(slowmo(t + 0.01) > slowmo(t) for t in np.arange(0, 3, 0.05))  # never stops or jumps back
    scenes = [{"camera": {"move": "orbit", "target": "lift"}},
              {"camera": {"move": "orbit", "target": "lift"}, "actions": [{"do": "snap", "target": "lift.ropes", "at": 0.3}]},
              {"camera": {"move": "orbit", "target": "lift"}}]  # fmt: skip
    hud = [{"kind": "speed", "values": [0, 2, 0]}]
    w = _world10(scenes, [{"id": "lift", "asset": "elevator", "area": "a"}], hud=hud)
    (hit,) = w.hits
    i, t = 1, hit - w.scenes[1]["start"]
    jolt = [w.camera(i, t + dt)[0] for dt in (0.05, 2.0)]
    w.hits = []
    calm = [w.camera(i, t + dt)[0] for dt in (0.05, 2.0)]
    w.hits = [hit]
    d = np.linalg.norm(calm[0] - w._cam_path(i, t)[1])
    assert np.linalg.norm(jolt[0] - calm[0]) > 0.005 * d and np.allclose(jolt[1], calm[1])  # a jolt that dies out

    class Tex:
        kinds = []

        def hud_card(self, label, value, kind):
            self.kinds.append(kind)
            return np.zeros((20, 40, 4), np.uint8), f"{label}{value}{kind}"

    tex = Tex()
    pop = w.hud_labels(1, hit + 0.1, tex)
    calm_lb = w.hud_labels(1, hit + 3.0, tex)
    assert pop[0].scale > 1.1 and calm_lb[0].scale == pytest.approx(1.0, abs=0.01)
    assert tex.kinds[0] == "alarm" and tex.kinds[-1] == "speed"


def test_a_cutaway_never_closes_and_reopens_in_the_middle_of_a_shot():
    scenes = [{"camera": {"move": "orbit", "target": "e"}, "actions": [{"do": "cutaway", "target": "e"}]},
              {"camera": {"move": "orbit", "target": "e"}, "actions": [{"do": "cutaway", "target": "e"}]},
              {"camera": {"move": "orbit", "target": "e"}, "actions": [{"do": "cutaway", "target": "e", "keep": True}]},
              {"camera": {"move": "orbit", "target": "e"}}]  # fmt: skip
    w = _world10(scenes, [{"id": "e", "asset": "car_engine", "area": "a"}])
    inst = w.groups["e"][0]
    for i, sc in enumerate(w.scenes):
        cut = [w.state(inst, sc["start"] + t)["cut"] for t in np.arange(0.0, sc["dur"], 0.1)]
        ups = sum(1 for a, b in zip(cut, cut[1:], strict=False) if b > a + 1e-6)
        downs = sum(1 for a, b in zip(cut, cut[1:], strict=False) if b < a - 1e-6)
        assert not (ups and downs), f"shot {i + 1}: the cut opens and closes ({cut[:12]}…)"
        assert max(abs(b - a) for a, b in zip(cut, cut[1:], strict=False)) < 0.35, f"shot {i + 1}: the cut pops"
