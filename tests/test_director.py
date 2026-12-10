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
    text = np.abs(a - [0x6A, 0x7F, 0x8F]).sum(axis=2) > 60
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
    from storyforge import doctor

    assert doctor.PROMISE.search("جوابش در یک لوله‌ی باریک است.")  # Farsi glues "its" onto the word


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
    fridge["scenes"][0]["camera"]["angle"] = 20
    assert any("from behind" in p for p in V.world_problems(fridge, ["چرا پشت یخچال داغ است؟ جوابش ساده است."]))
    fridge["scenes"][0]["camera"]["target"] = "f.condenser"  # the hot part at the back: seen through the shell
    assert not V.world_problems(fridge, ["Why is the back of your fridge warm?"])
    fridge["scenes"][0] = {"camera": {"target": "f", "move": "orbit"}, "actions": [{"do": "xray", "target": "f"}]}
    assert not V.world_problems(fridge, ["Why is the back of your fridge warm?"])  # x-rayed: its back shows
    assert any("nobody is in the world" in p for p in V.world_problems({"objects": [], "scenes": [{}]}, ["A worker."]))

    cards = {"objects": [], "scenes": [{"keywords": [{"text": "TOWER 7"}, {"text": "2.5 BILLION"}]}]}
    probs = V.world_problems(cards, ["Tower Nine has a secret."])
    assert any("Tower Nine" in p for p in probs) and any("2.5 is never said" in p for p in probs)


def test_a_machine_is_seen_whole_before_it_is_cut_open():
    from test_round2 import _world

    from storyforge import validate_plan as V
    from storyforge.world.scene import ESTABLISH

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

    w = _world([{"camera": {"move": "macro", "target": "e.spark"}}], [{"id": "e", "asset": "car_engine", "area": "a"}])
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


# ---------------------------------------------------------------- Part 5: objects look real


def _rgb_lum(color):
    from storyforge.world.gl import hex_rgb

    c = hex_rgb(color)
    return 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]


def test_the_fridge_is_a_real_fridge():
    from storyforge import validate_plan as V
    from storyforge.world import assets, quality
    from storyforge.world.scene import World

    m = assets.build("fridge")
    names = {p.name for p in m.parts}
    assert {"door", "freezer_door", "door_handle", "freezer_handle", "compressor", "condenser"} <= names
    (dome,) = [p for p in m.parts if p.name == "compressor"]
    lo, hi = dome.geo.bounds()
    back = min(float(p.geo.bounds()[0][2]) for p in m.parts if p.name == "back_wall")
    assert _rgb_lum(dome.color) < 0.25 and hi[1] < 0.4  # a black dome, low down…
    assert lo[2] >= back - 0.01 and hi[2] < 0.0  # …at the back, inside the footprint: it stands flat to the wall
    behind = min(float(p.geo.bounds()[0][2]) for p in m.parts)
    assert behind > back - 0.08  # nothing sticks out behind the condenser coils
    assert not V.look_problems(m, "condenser", ["copper"]) and not V.look_problems(m, "suction_pipe", ["copper"])
    assert not quality.plain_key_parts(m) and not [p for p in m.parts if p.name.startswith("door_collar")]
    assert len(World.part_names(m, "door")) == 1  # "fridge.door" is the fridge door, the freezer has its own


def test_key_parts_are_recognizable_and_items_rest_on_their_shelf():
    from storyforge.world import assets, mesh, quality

    lift, fridge = assets.build("elevator"), assets.build("fridge")
    for model, part in ((lift, "governor"), (lift, "safety_brakes"), (fridge, "compressor")):
        assert not quality.plain_part(model, part), part
    (brakes,) = [p for p in lift.parts if p.name == "safety_brakes"]
    assert len(quality.components(brakes.geo)) >= 6  # a clamp on each rail: back plate + two jaws
    assert not quality.resting_problems(fridge)
    milk = next(p for p in fridge.parts if p.name == "milk")
    milk.geo = mesh.Geo(milk.geo.pos + np.array([0, 0.012, 0], np.float32))
    assert any("milk floats" in x for x in quality.resting_problems(fridge))


def test_water_is_one_oxygen_and_two_hydrogens_at_104_5_degrees():
    import math

    from storyforge.world import assets, quality

    m = assets.build("molecule", formula="H2O")
    (o,) = [p for p in m.parts if p.name == "O"]
    hs = [c for p in m.parts if p.name == "H" for c in quality.components(p.geo)]
    assert len(quality.components(o.geo)) == 1 and len(hs) == 2
    oc = o.geo.pos.mean(0)
    v = [h.mean(0) - oc for h in hs]
    ang = math.degrees(math.acos(float(np.dot(v[0], v[1]) / np.linalg.norm(v[0]) / np.linalg.norm(v[1]))))
    assert abs(ang - 104.5) < 1.5 and abs(np.linalg.norm(v[0]) - np.linalg.norm(v[1])) < 1e-3


def _micro_world(texts, move="orbit"):
    from storyforge.world import plan as P
    from storyforge.world.scene import World, freeze_layout

    raw = {"areas": [{"id": "k", "setting": "kitchen"}, {"id": "mic", "micro": True}],
           "objects": [{"id": "mw", "asset": "microwave", "area": "k"},
                       {"id": "wat", "asset": "molecule", "area": "mic", "count": 6, "params": {"formula": "H2O"}},
                       {"id": "salt", "asset": "molecule", "area": "mic", "count": 4, "params": {"formula": "NaCl"}}],
           "scenes": [{"camera": {"move": "orbit", "target": "mw"}},
                      {"camera": {"move": move, "target": "wat"}, "actions": [{"do": "spin", "target": "wat"}]},
                      {"camera": {"move": "orbit", "target": "salt"}}]}  # fmt: skip
    plan, _ = P.validate(raw, texts)
    freeze_layout(plan)
    tl = {"scenes": [{"id": s["id"], "start": 6.0 * k, "dur": 6.0, "voice": 5.5} for k, s in enumerate(plan["scenes"])],
          "words": [], "total": 21.6, "end": {"start": 18.0, "dur": 3.6, "kind": "overview"}}  # fmt: skip
    return World(plan, tl, (270, 480))


def test_micro_worlds_look_like_their_substance_and_hide_unrelated_groups():
    from storyforge.world import presets

    assert presets.micro_look("water molecules in the soup") == "underwater"
    assert (
        presets.micro_look("oxygen in the air") == "micro_air"
        and presets.micro_look("a red blood cell") == "micro_body"
    )
    w = _micro_world(["The microwave hums.", "Water molecules flip back and forth.", "Salt just sits there."])
    assert w._looks[1][0] == "underwater"
    assert _micro_world(["", "Each water molecule flips.", ""], "macro")._looks[1][0] == "underwater"  # never black
    assert w.isolated(1) == "micro" and w._micro_hide(1) == {"salt"}
    assert not [i for i in w.insts if i.area == "mic" and i.asset in ("ball", "pad")]  # no mud, no stray bits in water
    salt_keys = {k for inst in w.groups["salt"] for k in inst.keys}
    assert not salt_keys & {d.key for d in w.frame(w.scenes[1]["start"] + 3.0).draws}
    yaws = [w.state(w.groups["wat"][0], w.scenes[1]["start"] + t)["yaw"] for t in np.arange(0.2, 5.5, 0.1)]
    rot = w.groups["wat"][0].rot
    assert max(yaws) - rot > 30 and rot - min(yaws) > 30  # the molecules flip back and forth: clear motion


def test_a_dark_part_alone_is_lit_never_a_silhouette():
    w = _world10([{"camera": {"move": "orbit", "target": "f"}}, {"camera": {"move": "macro", "target": "f.compressor"}},
                  {"camera": {"move": "hero", "target": "f.compressor"}}], [{"id": "f", "asset": "fridge", "area": "a"}])  # fmt: skip
    assert w._dark_subject(1) and not w._dark_subject(0)
    assert w._looks[1][0] == "studio_light"  # not black on black
    fr = w.frame(w.scenes[1]["start"] + 5.0)
    assert fr.lights and max(fr.lights[0][1]) > 0.6  # a strong work light on the dark dome


def test_a_mentioned_person_is_in_the_picture():
    from test_world import fake_timeline

    from storyforge.world import checker
    from storyforge.world import plan as P
    from storyforge.world.scene import World, freeze_layout

    texts = ["The lift hums.", "Up on the roof the sheave turns while two passengers wait inside."]
    raw = {"areas": [{"id": "a", "setting": "studio"}], "objects": [{"id": "lift", "asset": "elevator", "area": "a"}],
           "scenes": [{"camera": {"move": "orbit", "target": "lift"}},
                      {"camera": {"move": "close_up", "target": "lift.sheave"}}]}  # fmt: skip
    plan, _ = P.validate(raw, texts)
    freeze_layout(plan)
    w = World(plan, fake_timeline(texts), (270, 480))
    probs = checker.people_problems(w, 1)
    assert probs and probs[0].startswith("unsynced:passenger:")
    checker.fix_local(plan, 1, probs)
    assert plan["scenes"][1]["camera"]["then"]["part"] == "passenger"
    assert checker.people_problems(World(plan, fake_timeline(texts), (270, 480)), 1) == []


def test_everything_stands_on_the_ground_with_zero_gap():
    from storyforge.world import assets, quality

    for name in sorted(assets.REGISTRY):
        if quality.rests_on(name) in ("floor", "counter", "table"):
            assert abs(float(assets.build(name).bounds()[0][1])) < 1e-3, name


def test_contact_shadows_under_what_stands_on_the_floor(needs_gl):
    from storyforge.world import gl
    from storyforge.world.gl import project_points

    w = _world10([{"camera": {"move": "orbit", "target": "b", "angle": 30, "height": 8}}],
                 [{"id": "b", "asset": "crate", "area": "a"}])  # fmt: skip
    r = gl.Renderer((160, 160), msaa=0, shadow_size=512)
    try:
        w.upload(r)
        fr = w.frame(3.0)
        img = r.render(fr).astype(float).mean(axis=2)
        eye, tgt = np.asarray(fr.eye), np.asarray(fr.target)
        lo, hi = w.group_box("b", 3.0)
        cx = (lo[0] + hi[0]) / 2
        pts = project_points(eye, tgt, fr.fov, (160, 160), np.array([[cx, 0.0, hi[2] + 0.05], [cx, 0.0, hi[2] + 0.6]]))
        near, far = (img[int(v) - 1 : int(v) + 2, int(u) - 1 : int(u) + 2].mean() for u, v, _ in pts)
        assert near < far - 15, (near, far)  # the floor right at its foot is darker: it stands, it doesn't hover
    finally:
        r.release()


def test_doors_open_only_as_far_as_they_are_free():
    from storyforge.world import plan as P
    from storyforge.world.scene import World, freeze_layout

    raw = {"areas": [{"id": "a", "setting": "studio"}],
           "objects": [{"id": "f", "asset": "fridge", "area": "a", "pos": [0, 0]},
                       {"id": "c", "asset": "crate", "area": "a", "pos": [0.9, 0.7]}],
           "scenes": [{"camera": {"move": "orbit", "target": "f"}, "actions": [{"do": "open", "target": "f"}]}]}  # fmt: skip
    plan, _ = P.validate(raw, None)
    freeze_layout(plan)
    tl = {"scenes": [{"id": "s01", "start": 0.0, "dur": 6.0, "voice": 5.5}], "words": [], "total": 6.8,
          "end": {"start": 6.0, "dur": 0.8}}  # fmt: skip
    w = World(plan, tl, (270, 480))
    fridge = w.groups["f"][0]
    om = w.open_max.get(id(fridge), 1.0)
    assert om < 1.0, "the open door would swing through the crate"
    assert w.state(fridge, 5.5)["open"] <= om + 1e-6


def test_no_ghost_duplicates():
    w = _world10([{"camera": {"move": "orbit", "target": "e"}, "actions": [{"do": "cutaway", "target": "e"}]},
                  {"camera": {"move": "hero", "target": "e.piston"}}, {"camera": {"move": "macro", "target": "e.spark"}}],
                 [{"id": "e", "asset": "car_engine", "area": "a"}])  # fmt: skip
    for T in (2.0, 6.0, 12.0, 15.0, 25.0):
        seen = []
        for d in w.frame(T).draws:
            if d.opacity < 0.5 or d.instances:
                continue
            dup = any(k == d.key and np.allclose(m, d.model, atol=1e-4) for k, m in seen)
            assert not dup, f"{d.key} drawn twice at {T} s"
            seen.append((d.key, d.model))


@pytest.mark.parametrize("floors", [4, 12, 30])
def test_tower_floors_match_and_the_car_never_hits_a_slab(floors):
    from storyforge.world import assets, quality

    m = assets.build("elevator", floors=floors)
    assert m.floors == floors
    (slabs,) = [p for p in m.parts if p.name == "floors"]
    assert len(quality.components(slabs.geo)) == floors + 1  # one slab per floor + the machine room floor
    car = [p for p in m.parts if p.name.startswith(("car", "safety_brakes"))]
    clo = np.min([p.geo.bounds()[0] for p in car], 0)
    chi = np.max([p.geo.bounds()[1] for p in car], 0)
    for x in np.linspace(clo[0], chi[0], 7):  # the car rides the whole height: no slab inside its footprint
        for z in np.linspace(clo[2], chi[2], 7):
            assert quality._top_hit(slabs.geo, float(x), float(z)) is None, (x, z)
    sky = assets.build("skyscraper", floors=floors)
    assert sky.floors == floors
    wins = [c for p in sky.parts if p.name == "window" for c in quality.components(p.geo)]
    assert len(wins) == floors * 3 * 4  # windows on all four sides, one row per floor


# ------------------------------------------------------------------ Part 6: effects, HUD, labels, layout zones
def test_lit_tower_windows_never_glow_right_by_the_lens():
    w = _world10(
        [{"camera": {"move": "close_up", "target": "lift.car", "zoom": 0.6}}, {"camera": {"move": "pull_out", "target": "lift"}}],
        [{"id": "lift", "asset": "elevator", "area": "t", "params": {"floors": 12}}],
        areas=[{"id": "t", "setting": "city", "time": "night"}],
    )  # fmt: skip
    for i, near in ((0, True), (1, False)):
        fr = w.frame(w.scenes[i]["start"] + 5.0)
        lit = []
        for d in fr.draws:
            if d.windows and not d.instances:  # the tower's own walls (the city has its own instanced draws)
                lit.append(d.windows[2])
        assert lit, "the tower has facade walls"
        if near:  # a close-up inside the tower: no giant glowing slabs
            assert min(lit) < 0.05
        else:  # a wide shot: its windows glow
            assert max(lit) > 0.2


def _seg_dist(p, path):
    a, b = path[:-1], path[1:]
    ab = b - a
    u = np.clip(np.einsum("ij,ij->i", p - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-12), 0, 1)
    return float(np.min(np.linalg.norm(a + ab * u[:, None] - p, axis=1)))


def test_flow_dots_stay_inside_their_pipes():
    from types import SimpleNamespace

    from storyforge.world import assets
    from storyforge.world.scene import Event, World

    w = _world10([{"camera": {"move": "orbit", "target": "f"}, "actions": [{"do": "flow", "target": "f", "path": "loop"}]}],
                 [{"id": "f", "asset": "fridge", "area": "a"}])  # fmt: skip
    e = next(e for e in w.events if e.do == "flow")
    r = w._pipe_radius(e)
    assert 0.004 < r < 0.03  # the refrigerant tube, not the cabinet
    path = np.asarray(w._flow_path(e, 5.0))
    eye = w.camera(0, 1.0)[0]
    blobs = [d.model for d in w.fx(0, 5.0, eye) if d.key == "__streak"]  # (tail, tail + length along the flow)
    blobs = [m for m in blobs if _seg_dist(m[:3, 3], path) < 1e-3 and _seg_dist(m[:3, 3] + m[:3, 1], path) < 1e-3]
    assert len(blobs) > 5 and max(np.linalg.norm(m[:3, 0]) for m in blobs) <= 1.3 * r  # in the tube, not around it
    for name, path_name, lo in (("valve", "flow", 0.05), ("kit_turbine", "turbine_flow", 0.02)):
        probe = World.__new__(World)  # a cap's centre vertex on the path, a kit lifted onto the floor: never 0
        probe.groups = {"o": [SimpleNamespace(model=assets.build(name), scale=1.0)]}
        assert probe._pipe_radius(Event("flow", "o", "", 0, 1, 1, 0, {"path": path_name})) > lo, name


@pytest.mark.parametrize("size", [(270, 480), (480, 270)])
def test_overlays_keep_to_their_zones_and_the_captions_hide_under_cards(size):
    from storyforge.world import plan as P
    from storyforge.world.labels import LabelMaker
    from storyforge.world.scene import World, freeze_layout

    raw = {
        "areas": [{"id": "a", "setting": "studio"}],
        "objects": [{"id": "mw", "asset": "microwave", "area": "a"}],
        "scenes": [
            {"camera": {"move": "orbit", "target": "mw"}, "map": {"lat": 40.7, "lon": -74.0, "place": "New York"}},
            {"camera": {"move": "push_in", "target": "mw"}, "stat": {"big": "74 °C", "small": "soup"}},
            {"camera": {"move": "low_angle", "target": "mw"}, "stat": {"big": "2.45 GHz"}},
        ],
        "hud": [{"kind": "temperature", "values": [20, 74, 90]}, {"kind": "money", "values": [1, 2, 3]}],
        "countdown": {"seconds": 30, "scene": 1},
        "choice": {"question": "Would you heat soup or a plate first?", "a": "Soup", "b": "Plate"},
    }
    plan, _ = P.validate(raw, None)
    freeze_layout(plan)
    tl = {"scenes": [{"id": s["id"], "start": 8.0 * k, "dur": 8.0, "voice": 7.5} for k, s in enumerate(plan["scenes"])],
          "words": [], "total": 27.6, "end": {"start": 24.0, "dur": 3.6, "kind": "overview"}}  # fmt: skip
    w = World(plan, tl, size)
    lab = LabelMaker(size)
    W, H = size
    key_lo = captions.zone(size, "keyword")[1]
    sub_lo, sub_hi = captions.zone(size, "subtitle")
    btn = captions.zone(size, "buttons")[0]
    for T in np.arange(0.1, 24.0, 0.25):
        i = min(int(T // 8), 2)
        boxes = []
        for c in w.overlays(i, float(T), lab):
            if c.alpha < 0.55:
                continue  # one fades out while the next fades in
            hw, hh = c.image.shape[1] * c.scale / 2, c.image.shape[0] * c.scale / 2
            box = (c.x - hw, c.y - hh, c.x + hw, c.y + hh)
            assert box[0] >= -1 and box[2] <= W + 1 and box[1] >= key_lo - 1 and box[3] <= btn + 1, (T, c.texture_key)
            if box[3] > sub_lo and box[1] < sub_hi:  # a card in the caption band: the captions hide under it
                assert w.card_at((T - 0.05, T + 0.05)), (T, c.texture_key)
            for o in boxes:
                assert box[2] <= o[0] + 1 or box[0] >= o[2] - 1 or box[3] <= o[1] + 1 or box[1] >= o[3] - 1, (
                    T,
                    c.texture_key,
                )
            boxes.append(box)
    last = w.scenes[2]
    keys = " ".join(c.texture_key for c in w.overlays(2, last["end"] - 0.1, lab))
    assert "SOUP" in keys and "TEMP" not in keys and "map" not in keys  # the question takes over the screen
    tail = " ".join(c.texture_key for c in w.frame(27.0, lab).labels)
    assert "SOUP" in tail and "PLATE" in tail  # the question stays over the ending, to the last frame
    a = w.stat_span(1)[0]
    assert w.card_at((a - 0.6, a + 0.3)) and not w.card_at((a - 0.6, a + 0.05))  # never under a card coming in


def test_hud_counts_while_the_machine_works():
    from storyforge.world.labels import LabelMaker

    w = _world10([{"camera": {"move": "orbit", "target": "mw"}},
                  {"camera": {"move": "push_in", "target": "mw"}, "actions": [{"do": "spin", "target": "mw", "at": 0.5}]}],
                 [{"id": "mw", "asset": "microwave", "area": "a"}], hud=[{"kind": "temperature", "values": [20, 74]}])  # fmt: skip
    lab = LabelMaker((270, 480))
    sc = w.scenes[1]

    def shown(frac):
        return " ".join(c.texture_key for c in w.hud_labels(1, sc["start"] + sc["dur"] * frac, lab))

    assert "20 °C" in shown(0.45) and "74 °C" not in shown(0.6) and "74 °C" in shown(0.99)  # starts with the turntable


def test_hud_numbers_are_said_in_the_script():
    from storyforge import validate_plan
    from storyforge.world import plan as P

    raw = {"areas": [{"id": "a", "setting": "kitchen"}], "objects": [{"id": "mw", "asset": "microwave", "area": "a"}],
           "scenes": [{"camera": {"move": "orbit", "target": "mw"}}, {"camera": {"move": "push_in", "target": "mw"}}],
           "hud": [{"kind": "temperature", "values": [20, 74]}]}  # fmt: skip
    plan, _ = P.validate(raw, None)
    said = ["The microwave hums.", "The soup hits 74 degrees."]
    assert not any("74" in p for p in validate_plan.world_problems(plan, said))
    assert any("74" in p for p in validate_plan.world_problems(plan, ["The microwave hums.", "The soup gets hot."]))


def test_labels_stay_in_the_safe_area_and_follow_the_narration():
    from storyforge.world.labels import LabelMaker
    from storyforge.world.scene import LABEL_MARGIN

    w = _world10([{"camera": {"move": "orbit", "target": "mw"},
                   "labels": [{"text": "magnetron", "target": "mw.magnetron", "at": 0.1},
                              {"text": "turntable", "target": "mw.turntable", "at": 0.55}]}],
                 [{"id": "mw", "asset": "microwave", "area": "a"}])  # fmt: skip
    lab = LabelMaker((270, 480))
    W, H = 270, 480
    seen = {}
    for frac in np.arange(0.12, 0.98, 0.04):
        T = w.scenes[0]["start"] + w.scenes[0]["dur"] * float(frac)
        eye, tgt, fov, _ = w.camera(0, T - w.scenes[0]["start"])
        for lb in w.labels(0, T, eye, tgt, fov, lab):
            if lb.anchor == "center" or lb.alpha < 0.05:
                continue
            half, h = lb.image.shape[1] * lb.scale / 2, lb.image.shape[0] * lb.scale
            assert LABEL_MARGIN * W - 1 <= lb.x - half and lb.x + half <= W * (1 - LABEL_MARGIN) + 1
            assert lb.y - h >= LABEL_MARGIN * H - 1 and lb.y <= captions.zone((W, H), "subtitle")[0] + 1
            seen.setdefault(lb.texture_key.split("|")[-1], []).append(float(frac))
    assert max(seen["magnetron"]) < 0.6 and min(seen["turntable"]) >= 0.55  # the label hands over as it is said


# ------------------------------------------------------------------ Part 7: history beats
def test_a_history_beat_is_a_short_illustrated_scene_with_a_date_card():
    from test_world import fake_timeline

    from storyforge import beats, doctor, validate_plan
    from storyforge.world import plan as P
    from storyforge.world.scene import World

    assert beats.history_year("In 1854, Elisha Otis cut the rope.") == "1854"
    assert beats.history_year("in the 1850s") == "1850s" and beats.history_year("در سال ۱۸۵۴ اوتیس") == "1854"
    assert not beats.history_year("It heats at 1000 watts in 1000 watts.") and not beats.history_year("from 1200 rpm")
    texts = ["Why does soup heat faster?", "In 1945, Percy Spencer's candy bar melted.", "Water molecules spin."]
    raw = {
        "areas": [{"id": "k", "setting": "kitchen"}, {"id": "st", "setting": "stage"}],
        "objects": [{"id": "mw", "asset": "microwave", "area": "k"}, {"id": "percy", "asset": "person", "area": "st"},
                    {"id": "bar", "asset": "gold_bar", "area": "st", "pos": [0.5, 0.3]}],
        "scenes": [{"camera": {"move": "orbit", "target": "mw"}},
                   {"camera": {"move": "push_in", "target": "percy"}, "map": {"lat": 42.4, "lon": -71.1},
                    "actions": [{"do": "shake", "target": "bar"}]},
                   {"camera": {"move": "low_angle", "target": "mw"}}],
    }  # fmt: skip
    plan, fixes = P.validate(raw, texts)
    sc = plan["scenes"][1]
    assert sc["stat"]["big"] == "1945" and "map" not in sc and sc["look"] == "archive"  # a date card, no blob map
    assert any("date card" in f for f in fixes) and P.validate(plan, texts)[0] == plan  # idempotent
    assert not [p for p in validate_plan.world_problems(plan, texts) if "history" in p]
    w = World(plan, fake_timeline(texts), (270, 480))
    assert w._looks[1][0] == "archive" and w._cam_spec(1)["cut"] and w._cam_spec(2)["cut"]  # into the past and back
    assert 1 in w.card_spans() and w.card_at((w.scenes[1]["start"] + 1.0, w.scenes[1]["start"] + 1.5))
    unrelated = {**raw, "scenes": [raw["scenes"][0], {"camera": {"move": "orbit", "target": "mw"}}, raw["scenes"][2]]}
    long = [texts[0], "In 1945, an engineer called Percy Spencer noticed that his candy bar had melted.", texts[2]]
    probs = validate_plan.world_problems(P.validate(unrelated, long)[0], long)
    assert any("low poly person" in p for p in probs) and any("at most 4 s" in p for p in probs)
    rep = doctor.score("NARRATOR: " + "\nNARRATOR: ".join(long))
    assert any("history beat" in why for w_ in rep.weak for why in w_["why"])


# ------------------------------------------------------------------ Part 8: self review
def test_the_thumbnail_shows_what_the_title_asks():
    from storyforge.pipeline import thumb_shot

    plan = {
        "scenes": [
            {"actions": [], "labels": []},
            {"actions": [{}, {}], "labels": [{}]},
            {"actions": [{}], "labels": []},
        ]
    }
    script = {"title": "Why is the back of a fridge hot?",
              "scenes": [{"narration": "Look."}, {"narration": "A compressor squeezes gas."},
                         {"narration": "That's why the back is hot."}]}  # fmt: skip
    assert thumb_shot(plan, script) == 2  # the line about the hot back, not the busiest shot
    script["title"] = "Compressors"
    assert thumb_shot(plan, script) == 1  # nothing said: the busiest shot


def test_self_review_scores_fixes_and_writes_the_table(tmp_path):
    from storyforge import config, make, review
    from storyforge.world import checker

    w = _world10(
        [
            {"camera": {"move": "orbit", "target": "mw"}},
            {"camera": {"move": "static", "target": "mw"}},
            {"camera": {"move": "push_in", "target": "mw"}},
        ],
        [{"id": "mw", "asset": "microwave", "area": "a"}],
    )  # fmt: skip (the last shot always moves)
    probs = [review.problems(w, i) for i in range(2)]
    scores = [review.scores(p) for p in probs]
    assert set(scores[0]) == {"words", "subject", "text", "interest", "clean"}
    assert "still_shot" in probs[1] and scores[1]["interest"] < review.PASS  # nothing moves: under 7
    plan = {"scenes": [{"camera": dict(s["plan"]["camera"]), "labels": []} for s in w.scenes]}
    assert checker.fix_local(plan, 1, probs[1]) and plan["scenes"][1]["camera"]["move"] == "push_in"
    after = [dict(s) for s in scores]
    after[1]["interest"] = 10
    rounds = [{"round": 1, "scores": scores, "problems": probs, "fixes": {1: ["the camera moves in"]}},
              {"round": 2, "scores": after, "problems": [[], []], "fixes": {}}]  # fmt: skip
    md = review.table("Soup vs plate", ["The microwave hums.", "Nothing moves here."], rounds)
    assert "| Shot | Line | Words | Subject | Text | Interest | Clean | Changed |" in md
    assert f"{scores[1]['interest']} → 10" in md and "round 1: the camera moves in" in md and "Round 2: every" in md
    dst = tmp_path / "plans" / "review.md"
    dst.parent.mkdir()
    dst.write_text("old table\n\n## Claude's look\n* shot 2: the turntable was hidden, camera lower\n")
    (tmp_path / "review.md").write_text(md)
    make.keep_review_notes(tmp_path / "review.md", dst)
    assert dst.read_text().startswith("# Self review") and "the turntable was hidden" in dst.read_text()
    vid = tmp_path / "v.mp4"  # 1 fps sheets: one frame a second, the words said under it
    cmd = [
        config.ffmpeg_path(),
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=gray:s=270x480:d=4",
        "-pix_fmt",
        "yuv420p",
    ]
    subprocess.run([*cmd, str(vid)], check=True)
    tl = {
        "scenes": [{"start": 0.0, "dur": 4.0}],
        "words": [{"w": "soup", "s": 0.2}, {"w": "heats", "s": 1.4}],
    }  # 3 s: a pause
    (page,) = review.sheets(vid, tl, (270, 480), tmp_path)
    img = np.asarray(Image.open(page))
    assert img.shape[:2] == (426 + 50, 6 * 240)  # 240 px frames, 6 a row, a 50 px band for the words
    assert (img[img.shape[0] - 40 :, :240] > 200).any()  # the narration is printed under the first frame


# ------------------------------------------------------------------ Part 9: what the proof videos' review found
def test_named_props_show_copies_never_overlap_and_the_ending_skips_the_past():
    from test_world import fake_timeline

    from storyforge.world import checker
    from storyforge.world import plan as P
    from storyforge.world.scene import World, freeze_layout

    texts = ["Why does soup boil?", "In 1945, Percy Spencer's candy bar melted.", "Water molecules spin."]
    raw = {
        "areas": [{"id": "k", "setting": "kitchen"}, {"id": "st", "setting": "stage"}, {"id": "w", "micro": True}],
        "objects": [{"id": "mw", "asset": "microwave", "area": "k"}, {"id": "percy", "asset": "person", "area": "st"},
                    {"id": "bar", "asset": "gold_bar", "area": "st", "pos": [3.0, 3.0]},
                    {"id": "mol", "asset": "molecule", "area": "w", "count": 5, "layout": "scatter", "spacing": 0.6}],
        "scenes": [{"camera": {"move": "orbit", "target": "mw"}},
                   {"camera": {"move": "close_up", "target": "percy"}},
                   {"camera": {"move": "orbit", "target": "mol"}}],
    }  # fmt: skip
    plan, _ = P.validate(raw, texts)
    freeze_layout(plan)
    w = World(plan, fake_timeline(texts), (270, 480))
    assert w.named_props(1) == [("bar", (5, "bar"))] and "bar" not in w._focus[1]  # 3 m off: Percy stays the subject
    assert not [p for p in checker.sync_problems(w, 1) if p.startswith("prop_unseen")]  # (never closer AND back)
    assert checker.fix_local({"scenes": [{"camera": {}}]}, 0, ["target_too_small", "prop_unseen:bar:bar"]) == [
        "camera back: what the line names is in the picture"
    ]
    near = P.validate(
        {**raw, "objects": [*raw["objects"][:2], {**raw["objects"][2], "pos": [0.5, 0.2]}, raw["objects"][3]]}, texts
    )[0]
    freeze_layout(near)
    wn = World(near, fake_timeline(texts), (270, 480))
    assert "bar" in wn._focus[1] and not checker.prop_problems(wn, 1)  # said and near: framed with him, and seen
    mols = [inst for inst in w.insts if inst.oid == "mol"]
    lo, hi = w.solid_bounds(mols[0].model)
    width = float(max(hi[0] - lo[0], hi[2] - lo[2]))
    gaps = [np.hypot(*(a.pos - b.pos)[[0, 2]]) for k, a in enumerate(mols) for b in mols[:k]]
    assert min(gaps) >= width  # a spacing smaller than the molecule never puts one inside another
    olo, ohi = w._overview()
    kitchen = w.group_box("mw")
    assert np.linalg.norm(ohi - kitchen[1]) < 2  # the ending frames the microwave, not the 1945 stage (7 m off)


def test_a_long_part_counts_as_seen_by_its_piece_a_speck_does_not():
    from storyforge.world import checker

    eye, look, fov = np.array([0.0, 1.0, 6.0]), np.array([0.0, 1.0, 0.0]), 40.0
    rope = (np.array([-0.05, 0.0, -0.05]), np.array([0.05, 60.0, 0.05]))  # its middle (30 m up) is off screen
    assert checker.piece_seen(eye, look, fov, (270, 480), rope)
    speck = (np.array([0.0, 1.0, -400.0]), np.array([0.3, 1.3, -399.7]))  # in the middle, but a few pixels
    assert not checker.piece_seen(eye, look, fov, (270, 480), speck)
    gone = (np.array([40.0, 0.0, 0.0]), np.array([41.0, 1.0, 1.0]))
    assert not checker.piece_seen(eye, look, fov, (270, 480), gone)


def test_aiming_again_drops_the_glide_that_lost_the_subject():
    from storyforge.world import checker

    plan = {"scenes": [{"camera": {"move": "orbit", "target": "l", "part": "car", "then": {"part": "ropes"}}}]}
    assert checker.fix_local(plan, 0, ["target_off_screen"])
    assert "then" not in plan["scenes"][0]["camera"]  # a real change: the next round is not the same shot again


def test_a_rider_inside_the_car_is_seen_only_when_the_camera_goes_to_them():
    from test_world import fake_timeline

    from storyforge.world import checker
    from storyforge.world import plan as P
    from storyforge.world.scene import World, freeze_layout

    texts = ["The lift hums.", "One passenger rides up in the car."]
    raw = {"areas": [{"id": "a", "setting": "studio"}], "objects": [{"id": "lift", "asset": "elevator", "area": "a"}],
           "scenes": [{"camera": {"move": "orbit", "target": "lift"}},
                      {"camera": {"move": "close_up", "target": "lift.car"}}]}  # fmt: skip
    plan, _ = P.validate(raw, texts)
    freeze_layout(plan)
    probs = checker.people_problems(World(plan, fake_timeline(texts), (270, 480)), 1)
    assert probs == ["unsynced:passenger:passenger"]  # the car is on screen, its walls hide the rider
    checker.fix_local(plan, 1, probs)
    assert checker.people_problems(World(plan, fake_timeline(texts), (270, 480)), 1) == []


def test_a_follow_shot_glides_along_to_the_rider_and_sees_through_the_car():
    from test_world import fake_timeline

    from storyforge.world import checker
    from storyforge.world import plan as P
    from storyforge.world.scene import World, freeze_layout

    texts = ["The lift hums.", "One passenger rides up in the car, all the way to the top."]
    raw = {"areas": [{"id": "a", "setting": "studio"}],
           "objects": [{"id": "lift", "asset": "elevator", "area": "a", "params": {"floors": 6}}],
           "scenes": [{"camera": {"move": "orbit", "target": "lift"}},
                      {"camera": {"move": "follow", "target": "lift.car"},
                       "actions": [{"do": "lift", "target": "lift", "to": 0.9, "at": 0.05}]}]}  # fmt: skip
    plan, _ = P.validate(raw, texts)
    freeze_layout(plan)
    checker.fix_local(plan, 1, checker.people_problems(World(plan, fake_timeline(texts), (480, 270)), 1))
    cam = plan["scenes"][1]["camera"]
    assert cam["move"] == "follow" and cam["then"]["part"] == "passenger"  # it keeps following the riding car
    plan, _ = P.validate(plan, texts)
    assert plan["scenes"][1]["camera"].get("then")  # validate keeps the glide on a follow shot
    w = World(plan, fake_timeline(texts), (480, 270))
    sc = w.scenes[1]
    T = sc["start"] + sc["dur"] * 0.9
    lo, hi = w.part_box("lift", "passenger", T)
    look = np.asarray(w.camera(1, sc["dur"] * 0.9)[1])
    assert np.linalg.norm(look - (lo + hi) / 2) < 1.5  # the camera is on the rider, high up the shaft
    m = w.groups["lift"][0].model
    see = {m.parts[k].name for k in w._shot_vis(1).get("lift", (False, set(), set()))[2]}
    assert "car_walls" in see  # the car's walls in front of the rider are glass: never a hidden passenger


def test_never_closer_and_back_for_a_cut_off_subject():
    from storyforge.world import checker

    plan = {"scenes": [{"camera": {"move": "orbit", "target": "l", "zoom": 1.0}}]}
    assert checker.fix_local(plan, 0, ["cut_off", "mostly_empty"]) == ["whole object in the safe area"]
    assert plan["scenes"][0]["camera"]["zoom"] == 0.8  # one real change, not two that cancel out


def test_the_checks_judge_the_part_the_camera_glided_to():
    from test_world import fake_timeline

    from storyforge.world import checker
    from storyforge.world import plan as P
    from storyforge.world.scene import World, freeze_layout

    texts = ["The lift hums.", "The car waits down here, and far above it all turns the sheave on the roof."]
    raw = {"areas": [{"id": "a", "setting": "studio"}],
           "objects": [{"id": "lift", "asset": "elevator", "area": "a", "params": {"floors": 8}}],
           "scenes": [{"camera": {"move": "orbit", "target": "lift"}},
                      {"camera": {"move": "close_up", "target": "lift.car"}}]}  # fmt: skip
    plan, _ = P.validate(raw, texts)
    freeze_layout(plan)
    assert plan["scenes"][1]["camera"]["then"]["part"] == "sheave"
    w = World(plan, fake_timeline(texts), (480, 270))
    sc = w.scenes[1]
    T = sc["start"] + sc["dur"] * 0.9
    assert np.linalg.norm(np.asarray(w.camera(1, sc["dur"] * 0.9)[1]) - sum(w.then_box(1, T)) / 2) < 1.0
    probs = checker.local_problems(w, 1, at=0.9)
    assert not {"target_off_screen", "target_behind"} & set(probs)  # the car far below is not "lost"
