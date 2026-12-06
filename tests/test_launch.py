"""Launch upgrade: key parts look real, effects, brightness, sync, voice, scripts."""

import numpy as np

from storyforge.world import checker, presets


def test_dark_frames_in_a_light_look_are_found_and_fixed():
    light, black = np.full((64, 36, 3), 180, np.uint8), np.zeros((64, 36, 3), np.uint8)
    hole = light.copy()
    hole[:32] = 0  # half the picture is a black hole in the world
    dim = np.full((64, 36, 3), 70, np.uint8)
    probs = checker.dark_problems([light, black, light, hole, light, dim], [False] * 6)
    assert probs == {1: ["dark_frame"], 3: ["black_background"], 5: ["dark_after_big"]}
    assert checker.dark_problems([light, black], [False, True]) == {}  # a macro on black may be black
    assert checker.dark_style(presets.LOOKS["macro_dark"]) and checker.dark_style(presets.LOOKS["city_night"])
    assert not checker.dark_style(presets.LOOKS["studio_light"])
    plan = {"scenes": [{"camera": {"move": "push_in", "zoom": 2.0}, "look": "macro"}]}
    assert checker.fix_local(plan, 0, ["dark_frame"]) and "look" not in plan["scenes"][0]
    assert plan["scenes"][0]["camera"]["zoom"] < 2.0


def test_captions_and_labels_are_readable_on_a_phone():
    from storyforge import captions
    from storyforge.world.labels import LabelMaker

    for size, fmt in (((1080, 1920), "9x16"), ((1920, 1080), "16x9")):
        style = next(ln for ln in captions.header(size, fmt, "en") if ln.startswith("Style: Main"))
        assert int(style.split(",")[2]) >= 0.065 * min(size)  # caption letters: ≥ 6.5% of the short side
        lm = LabelMaker(size)
        assert lm.px >= 0.035 * min(size)
        img, _ = lm("Condenser coils and fan")  # a long part name still fits the picture
        assert img.shape[1] < 0.9 * size[0]


def test_a_tall_thin_subject_fills_a_wide_frame():
    from test_world import fake_timeline

    from storyforge.world import plan as P
    from storyforge.world.scene import World, safe_band

    assert safe_band((1920, 1080), 1.0, 3.0) == (0.05, 0.06) and safe_band((1080, 1920), 1.0, 3.0)[1] == 0.2
    texts = ["Look at this rocket.", "It is very tall."]
    raw = {"areas": [{"id": "a"}], "objects": [{"id": "o", "asset": "rocket", "area": "a"}]}
    raw["scenes"] = [{"camera": {"move": "push_in", "target": "o"}}] * 2
    p, _ = P.validate(raw, texts)
    w = World(p, fake_timeline(texts), (480, 270))
    t = w.scenes[0]["dur"] * 0.6
    eye, tgt, fov, _ = w.camera(0, t)
    lo, hi = w.focus_box(0, t)
    c = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    pts = checker.project_points(eye, tgt, fov, (480, 270), c)
    assert np.ptp(pts[:, 1]) / 270 > 0.78  # (it was 0.6: the phone margins of a tall video)
    assert checker.local_problems(w, 0) == []


def test_key_parts_are_recognizable_and_plain_parts_are_never_a_hero_cut():
    from storyforge.world import assets, quality
    from storyforge.world import mesh as M
    from storyforge.world import plan as P

    mw = assets.build("microwave")
    for name in ("magnetron", "transformer"):  # round finned body + antenna dome; laminated core + coils
        assert not quality.plain_part(mw, name) and len(quality.group(mw, name)) >= 5
    assert {"waveguide_collar", "waveguide_bolts"} <= {p.name for p in mw.parts}  # a plain key part got detail
    assert quality.plain_part(mw, "chassis") and not quality.plain_key_parts(mw)
    lump = M.Model().add("core", M.xf(M.box(0.6, 0.5, 0.5), (0, 0.25, 0)))
    lump.tour = [("core", "it does the work")]
    assert quality.plain_key_parts(lump) and quality.detail_plain(lump) and not quality.plain_part(lump, "core")
    texts = ["The metal box holds it all.", "Then the magnetron fires."]
    raw = {"areas": [{"id": "k", "setting": "kitchen"}], "objects": [{"id": "mw", "asset": "microwave", "area": "k"}]}
    raw["scenes"] = [{"camera": {"move": "hero", "target": f"mw.{n}"}} for n in ("chassis", "magnetron")]
    p, fixes = P.validate(raw, texts)
    assert [s["camera"]["move"] for s in p["scenes"]] == ["close_up", "hero"]
    assert any("plain shape" in f and "close_up" in f for f in fixes)


def test_cut_faces_layer_by_size_and_compressor_stages_are_filmed_together():
    from storyforge.world import builder
    from storyforge.world import mesh as M
    from storyforge.world.scene import _cap_layer, _stages

    small, big = M.Part("coil", M.box(0.1, 0.1, 0.1)), M.Part("core", M.box(1.0, 1.0, 1.0))
    assert _cap_layer(small, np.eye(4), None) > _cap_layer(big, np.eye(4), None)  # the small one wins (no moiré)
    spin = {"type": "spin", "axis": "x"}
    rotor = M.Model()
    for x in (0.0, 0.5, 1.0):  # three stages along the shaft
        rotor.add("stage", M.xf(M.cylinder(0.4, 0.1, 12), (x, 0, 0)), motion=spin)
    assert _stages(rotor, [0, 1, 2])
    pistons = M.Model()
    for z in (0.0, 0.5, 1.0):  # side by side across their axis: four pistons, not stages
        pistons.add("piston", M.xf(M.box(0.3, 0.3, 0.3), (0, 0, z)), motion={**spin, "axis": "y"})
    assert not _stages(pistons, [0, 1, 2])

    def hub(count, seen={}):  # noqa: B006
        real = M.blades

        def spy(radius, *a, **kw):
            seen["hub"] = kw["hub"] / radius
            return real(radius, *a, **kw)

        M.blades = spy
        try:
            builder.model_from_recipe(
                {"name": "t", "parts": [{"name": "b", "shape": "blades", "size": [1, 0.2, 0.05], "count": count}]}
            )
        finally:
            M.blades = real
        return seen["hub"]

    assert hub(32) > 2 * hub(6)  # a compressor stage: short blades on a big drum, a fan: long blades


def test_flows_get_real_effects():
    from test_world import fake_timeline

    from storyforge.world import plan as P
    from storyforge.world.scene import World

    assert P.flow_style({"path": "microwaves"}) == "waves" and P.flow_style({"style": "arc"}) == "arc"
    assert P.flow_style({"path": "hot_air"}) in ("heat", "air") and P.flow_style({}) == ""
    texts = ["The magnetron sends out waves.", "They bounce around."]
    raw = {"areas": [{"id": "k"}], "objects": [{"id": "mw", "asset": "microwave", "area": "k"}]}
    flows = [
        {"do": "flow", "target": "mw", "path": "waves"},
        {"do": "flow", "target": "mw", "to": [1.5, 0.6], "style": "arc"},
    ]
    raw["scenes"] = [{"camera": {"move": "orbit", "target": "mw"}, "actions": [f]} for f in flows]
    p, _ = P.validate(raw, texts)
    w = World(p, fake_timeline(texts), (270, 480))
    for i in range(2):
        T = w.scenes[i]["start"] + w.scenes[i]["dur"] * 0.6
        assert w.effects(i, T), f"no effect for {flows[i]}"
        assert not w.effects(i, w.scenes[i]["start"] - 0.5)  # only in its own shot


def test_the_picture_follows_the_words():
    from test_world import fake_timeline

    from storyforge.world import plan as P
    from storyforge.world.scene import World

    assert P.named_at("Then the steel ropes pull.", "ropes") == (3, "ropes")
    assert P.named_at("The speed governor spins.", "governor")[1] == "governor"
    assert P.named_at("The brakes grab the rail.", "safety_brakes") == (1, "brakes")
    assert P.named_at("Nothing here.", "magnetron") is None
    texts = ["The magnetron makes the waves, and then the turntable spins the soup.", "That is all."]
    raw = {"areas": [{"id": "k", "setting": "kitchen"}], "objects": [{"id": "mw", "asset": "microwave", "area": "k"}]}
    raw["scenes"] = [
        {
            "camera": {"move": "close_up", "target": "mw.magnetron"},
            "labels": [{"text": "Turntable", "target": "mw.turntable"}],
        },
        {"camera": {"move": "orbit", "target": "mw"}},
    ]
    p, fixes = P.validate(raw, texts)
    cam = p["scenes"][0]["camera"]
    assert cam["then"] == {"part": "turntable", "at": "turntable"}  # two parts named → two framings
    assert p["scenes"][0]["labels"][0]["at"] == "turntable"  # the label starts on its word
    assert P.validate(p, texts)[0] == p  # idempotent
    w = World(p, fake_timeline(texts), (270, 480))
    assert checker.sync_problems(w, 0) == []  # the turntable is on screen 0.5 s after its word
    t_word = next(x["s"] for x in w.scenes[0]["words"] if x["w"].startswith("turntable"))
    early, late = w.camera(0, 0.3)[1], w.camera(0, t_word + 0.6)[1]
    assert np.linalg.norm(np.asarray(late) - np.asarray(early)) > 0.05  # the camera moved over to it
    hero = {**raw, "scenes": [{"camera": {"move": "hero", "target": "mw.magnetron"}}, raw["scenes"][1]]}
    p2, _ = P.validate(hero, texts)
    w2 = World(p2, fake_timeline(texts), (270, 480))
    probs = checker.sync_problems(w2, 0)
    assert probs == ["unsynced:turntable:turntable"]  # a hero shot draws the magnetron alone
    assert checker.fix_local(p2, 0, probs) and p2["scenes"][0]["camera"]["then"]["part"] == "turntable"


def test_own_recording_is_timed_by_its_real_pauses():
    from storyforge.audio import align

    sr = 16000
    rng = np.random.default_rng(1)

    def talk(sec):
        return rng.normal(0, 0.3, int(sr * sec)).astype(np.float32)

    def hush(sec):
        return np.zeros(int(sr * sec), np.float32)

    # "One two three," (1.5 s of speech, a long pause) "four." (0.4 s)
    x = np.concatenate([hush(0.2), talk(1.5), hush(0.6), talk(0.4), hush(0.2)])
    words, how = align.align_audio(x, sr, "One two three, four.", "en")
    assert how == "timed by the pauses"
    assert abs(words[3]["s"] - 2.3) < 0.05 and words[2]["e"] <= 1.75  # “four” starts after the real pause


def test_a_line_is_spoken_clause_by_clause_like_a_person(monkeypatch):
    from storyforge.audio import tts

    said = []

    def synth(eng, voice, text, lang, speed):  # loud first clause, quiet second, a click at both ends
        said.append((text, speed))
        x = (0.3 if len(said) == 1 else 0.12) * np.sin(np.arange(int(tts.SR * 0.5)) / tts.SR * 2 * np.pi * 160)
        x[0], x[-1] = 0.9, -0.9
        return x.astype(np.float32), None

    monkeypatch.setattr(tts, "_synth", synth)
    x, words = tts._speak_samples("The waves bounce. It heats 2,450 times a second.", "en", "kokoro", "am_fenrir", 1.0)
    assert [s for s, _ in said] == ["The waves bounce.", "It heats 2,450 times a second."]
    assert said[1][1] < said[0][1]  # a number is said a little slower
    pause = tts.PAUSE["stop"] + tts.PAUSE["beat"]  # a full stop + a beat before the big number
    assert abs(len(x) / tts.SR - (0.5 + pause + 0.5)) < 0.12
    assert words[3]["s"] > 0.5 + pause - 0.05  # “It” starts after the pause: captions stay in sync
    a, b = x[: int(tts.SR * 0.45)], x[-int(tts.SR * 0.45) :]
    rms = [float(np.sqrt((v**2).mean())) for v in (a, b)]
    assert max(rms) / min(rms) < 1.3  # every clause at the same loudness
    assert abs(float(x[0])) < 0.02 and abs(float(x[-1])) < 0.02  # soft edges: no clicks
    gap = x[int(tts.SR * 0.6) : int(tts.SR * 0.7)]
    assert 0 < float(np.abs(gap).max()) < 0.01  # the pause is a quiet room, not digital silence


def test_script_guide_rules_score_the_bad_and_good_examples():
    import pathlib
    import re

    from storyforge import doctor

    guide = (pathlib.Path(__file__).parent.parent / "docs" / "SCRIPT_GUIDE.md").read_text(encoding="utf-8")
    bad, good = re.findall(r"```\n(.*?)```", guide, re.S)[:2]
    g, b = doctor.guide_score(good), doctor.guide_score(bad)
    assert set(g) == {k for k, _ in doctor.GUIDE}
    assert all(sc >= doctor.PASS for sc, _ in g.values()), g  # the good example passes every rule
    assert b["story"][0] < doctor.PASS and b["payoff"][0] < doctor.PASS and b["hook"][0] < doctor.PASS
    assert "First/Next" in b["story"][1]
    assert doctor.guide_score(bad, "top_list")["story"][0] == 10  # a countdown may be a list
    fa = "[TITLE] یخچال\n[SCENE] a\nNARRATOR: چرا پشت یخچال تو گرم است؟\n[SCENE] b\n"
    fa += "NARRATOR: جوابش داخل یخچال پنهان است. اما راز عجیب اینجاست. گاز مثل یک اسفنج گرما را جمع می‌کند.\n"
    fa += "[SCENE] c\nNARRATOR: بعد گرما بیرون می‌رود. برای همین پشت یخچال گرم است. تو تا حالا آن را لمس کرده‌ای؟"
    assert all(sc >= doctor.PASS for sc, _ in doctor.guide_score(fa).values())  # Farsi words count too
    from storyforge.publish import shape_text

    assert shape_text("4 °C", "fa") == ("4 °C", {}) and shape_text("دما", "fa")[0]  # numbers stay left to right


def test_viral_overlays_counters_timer_and_an_a_or_b_ending():
    from test_world import fake_timeline

    from storyforge.world import plan as P
    from storyforge.world.labels import LabelMaker
    from storyforge.world.scene import World, hud_text

    assert hud_text(1250, "km/h") == "1,250 km/h" and hud_text(9.84, "m/s") == "9.8 m/s"
    assert hud_text(4000, "$") == "$4,000" and hud_text(3.0, "bar", 0) == "3 bar"
    texts = ["Why is the soup so hot?", "The magnetron fires waves into it.", "Soup or pizza, which heats faster?"]
    raw = {
        "areas": [{"id": "k", "setting": "kitchen"}],
        "objects": [{"id": "mw", "asset": "microwave", "area": "k"}],
        "scenes": [
            {"camera": {"move": "orbit", "target": "mw"}},
            {
                "camera": {"move": "close_up", "target": "mw.magnetron"},
                "labels": [{"text": "magnetron", "target": "mw.magnetron"}],
            },
            {"camera": {"move": "orbit", "target": "mw"}},
        ],
        "hud": [{"kind": "temperature", "values": [20, 80]}, {"kind": "rpm", "values": [1]}],
        "countdown": {"seconds": 30, "scene": 2},
        "choice": {"question": "Soup or pizza?", "a": "Soup", "b": "Pizza"},
    }
    p, fixes = P.validate(raw, texts)
    assert [h["kind"] for h in p["hud"]] == ["temperature"] and p["hud"][0]["values"] == [20.0, 80.0, None]
    assert p["hud"][0]["unit"] == "°C" and any("rpm" in f for f in fixes)
    assert p["countdown"] == {"seconds": 30.0, "scene": 2} and p["choice"]["b"] == "Pizza"
    assert P.validate(p, texts)[0] == p  # idempotent
    bad, fx = P.validate({**raw, "hud": {"kind": "speed", "values": 5}, "countdown": {"seconds": "45"}}, texts)
    assert "hud" not in bad and bad["countdown"]["seconds"] == 45.0  # bad values never crash; "45" counts
    assert any("countdown" in f for f in P.validate({**raw, "countdown": {"seconds": "soon"}}, texts)[1])
    w = World(p, fake_timeline(texts), (270, 480))
    lab = LabelMaker((270, 480))

    def keys(i, frac):
        sc = w.scenes[i]
        return " ".join(lb.texture_key for lb in w.hud_labels(i, sc["start"] + sc["dur"] * frac, lab))

    assert "20 °C" in keys(1, 0.02) and "80 °C" in keys(1, 0.98)  # counts up from the last shot's value
    assert "TIME LEFT" not in keys(0, 0.5) and "00:30" in keys(1, 0.0)  # the timer starts on scene 2
    assert "°C" not in keys(2, 0.1)  # null = hidden
    assert "SOUP OR PIZZA?" in keys(2, 0.9) and "SOUP" not in keys(1, 0.9)  # the question only at the end
    sc = w.scenes[1]
    T = sc["start"] + sc["dur"] * 0.8
    eye, tgt, fov, _ = w.camera(1, T - sc["start"])
    out = w.labels(1, T, eye, tgt, fov, lab)
    cards = [lb for lb in out if lb.anchor == "center"]
    for lb in (lb for lb in out if lb.anchor != "center"):  # a part label is never hidden under a card
        h, half = lb.image.shape[0] * lb.scale, lb.image.shape[1] * lb.scale / 2
        for c in cards:
            ch, cw = c.image.shape[0] * c.scale / 2, c.image.shape[1] * c.scale / 2
            assert not (abs(lb.x - c.x) < half + cw and lb.y > c.y - ch and lb.y - h < c.y + ch)


def test_a_series_part_ends_on_a_cliffhanger_and_a_part_card(tmp_path, monkeypatch):
    from storyforge import doctor, make, pipeline

    part1 = "[TITLE] The Tower 9 File, Part 1\n[SCENE] a\nNARRATOR: Why did the Tower 9 elevator stop?\n"
    part1 += "[SCENE] b\nNARRATOR: Then they opened the motor room, and found something nobody expected…"
    assert doctor.guide_score(part1, series=True)["payoff"][0] == 10
    closed = part1.replace("and found something nobody expected…", "and that's how they fixed it.")
    assert doctor.guide_score(closed, series=True)["payoff"][0] < doctor.PASS
    seen = {}
    monkeypatch.setattr(pipeline, "make", lambda s, opts, *a: seen.update(opts=opts) or {"videos": ["v.mp4"]})
    (tmp_path / "s.txt").write_text(part1)
    assert make.main(["--script", str(tmp_path / "s.txt"), "--root", str(tmp_path), "--series", "t", "--end-card"]) == 0
    assert seen["opts"].end_card and not seen["opts"].final_episode
    make.main(["--script", str(tmp_path / "s.txt"), "--root", str(tmp_path), "--series", "t", "--final"])
    assert seen["opts"].end_card and seen["opts"].final_episode


def test_upload_falls_back_to_the_videos_branch(tmp_path, monkeypatch):
    import subprocess
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import upload_video as up

    assert up.repo_name("https://github.com/a/b.git") == "a/b" and up.repo_name("git@github.com:a/b") == "a/b"
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)

    def refused(*a, **k):
        raise RuntimeError("403")

    monkeypatch.setattr(up, "release", refused)
    for name in ("v1.mp4", "v2.mp4"):  # the second upload adds to the branch, keeps the first
        (tmp_path / name).write_bytes(b"mp4")
        assert up.main([name[:2], str(tmp_path / name), "--remote", str(bare)]) == 0
    files = subprocess.run(
        ["git", "--git-dir", str(bare), "ls-tree", "-r", "--name-only", "videos"], capture_output=True
    )
    assert files.stdout.decode().split() == ["v1/v1.mp4", "v2/v2.mp4"]
    assert up.main(["v1", str(tmp_path / "v1.mp4"), "--remote", str(bare)]) == 0  # the same file again: no error
    assert up.main(["x", str(tmp_path / "missing.mp4")]) == 2


def test_effects_and_steam_read_in_every_shot(monkeypatch):
    from test_world import fake_timeline

    from storyforge.world import plan as P
    from storyforge.world import scene as S

    assert S.hud_text(27.6, "°C", 0) == "28 °C" and S.hud_text(27.64, "°C") == "27.6 °C"  # whole plan values
    texts = ["It fires invisible waves into the box.", "The soup steams."]
    raw = {"areas": [{"id": "k", "setting": "kitchen"}], "objects": [{"id": "mw", "asset": "microwave", "area": "k"}]}
    raw["scenes"] = [
        {
            "camera": {"move": "orbit", "target": "mw"},
            "actions": [{"do": "flow", "target": "mw", "path": "magnetron_waves", "style": "waves", "at": 0.0}],
        },
        {
            "camera": {"move": "close_up", "target": "mw.food_soup"},
            "actions": [{"do": "smoke", "target": "mw.food_soup", "at": 0.0}],
        },
    ]
    p, _ = P.validate(raw, texts)
    w = S.World(p, fake_timeline(texts), (270, 480))
    assert w._flow_part(0, "mw") == "cavity" and w._flow_part(1, "mw") == ""  # wide shot: from the cavity's side
    tubes, torus = [], S.M.torus
    monkeypatch.setattr(S.M, "torus", lambda R, r, *a: tubes.append(r) or torus(R, r, *a))
    sc = w.scenes[0]
    assert w.effects(0, sc["start"] + sc["dur"] * 0.7) and min(tubes) > 0.01 * w.groups["mw"][0].radius  # thick enough
    sc = w.scenes[1]
    box = w.part_box("mw", "food_soup", sc["start"], margin=False)
    puffs = w.puffs(1, sc["start"] + sc["dur"] * 0.8)
    assert puffs and max(d.model[0, 0] for d in puffs) <= 0.4 * float(np.linalg.norm(box[1] - box[0])) + 1e-6


def test_a_hero_leaves_out_the_kits_long_bracket():
    from test_world import fake_timeline

    from storyforge.world import plan as P
    from storyforge.world.scene import World

    texts = ["The magnetron makes the waves.", "Done."]
    raw = {"areas": [{"id": "k", "setting": "kitchen"}], "objects": [{"id": "mw", "asset": "microwave", "area": "k"}]}
    raw["scenes"] = [
        {"camera": {"move": "hero", "target": "mw.magnetron"}},
        {"camera": {"move": "orbit", "target": "mw"}},
    ]
    p, _ = P.validate(raw, texts)
    w = World(p, fake_timeline(texts), (270, 480))
    _, keep, lo, hi = w.hero_parts(0, 0.5)
    names = {w.groups["mw"][0].model.parts[k].name for k in keep}
    assert "magnetron_vanes" in names and "magnetron_bracket" not in names  # the bracket stays a ghost
    assert float(np.max(hi - lo)) < 0.15


def test_a_wrong_voice_stops_before_the_series_remembers_it(sf_root, tmp_path, monkeypatch, capsys):
    from storyforge import make, project
    from storyforge.audio import tts
    from storyforge.messages import FriendlyError

    def no_such_voice(lang, choice):
        raise FriendlyError(f"The voice ({choice['voice']}) didn't start.")

    monkeypatch.setattr(tts, "resolve", no_such_voice)
    script = tmp_path / "s.txt"
    script.write_text("[TITLE] How a fan works\nNARRATOR: It spins.", encoding="utf-8")
    for voice in ("bm_fable", "kokoro:bm_fabel"):  # no engine, a typo
        assert make.main(["--script", str(script), "--voice", voice, "--series", "Fans", "--root", str(sf_root)]) == 1
    assert "kokoro:bm_fable" in capsys.readouterr().err
    assert not [s for s in project.list_series() if s.data.get("voices")]  # nothing was remembered
