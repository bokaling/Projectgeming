"""The video factory: no broken files, no orphan helpers, honest checks (production-ready round)."""

import json
import os
import subprocess
import sys
import time

import numpy as np
import pytest


def _clip(path, frames=12, size=(64, 64)):
    from storyforge.world.video import Writer

    w = Writer(path, size, size, 30)
    for k in range(frames):
        w.write(np.full((size[1], size[0], 3), k * 10, np.uint8))
    w.close()


def test_writer_makes_only_whole_clips(tmp_path):
    from storyforge import media
    from storyforge.project import State

    out = tmp_path / "a.mp4"
    _clip(out)
    assert media.video_frames(out) >= 11 and media.good_video(out, 12)
    assert not list(tmp_path.glob("*.part.mp4"))  # the temp file got its real name
    broken = tmp_path / "b.mp4"
    broken.write_bytes(out.read_bytes()[: len(out.read_bytes()) // 3])  # cut short, like a killed writer
    assert not media.good_video(broken)
    st = State(tmp_path / "state.json")
    st.done("clip:a", "fp")
    st.done("clip:b", "fp")
    assert st.fresh("clip:a", "fp", [out]) and not st.fresh("clip:b", "fp", [broken])  # redrawn, never joined


def test_mux_refuses_a_broken_clip(tmp_path):
    from storyforge import render

    good = tmp_path / "a.mp4"
    _clip(good)
    bad = tmp_path / "b.mp4"
    bad.write_bytes(b"\x00" * 4096)
    with pytest.raises(RuntimeError, match="broken clip"):
        render.mux([good, bad], tmp_path / "x.wav", tmp_path / "out.mp4", 0.8)


def test_helper_dies_with_its_parent(tmp_path):
    """A helper started with media.popen is killed when its parent dies, even by kill -9."""
    root = str(__import__("pathlib").Path(__file__).resolve().parents[1])
    code = (
        f"import sys, time; sys.path.insert(0, {root!r})\n"
        "from storyforge import media\n"
        "p = media.popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "print(p.pid, flush=True); time.sleep(60)\n"
    )
    parent = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    child = int(parent.stdout.readline())
    parent.kill()
    parent.wait()
    for _ in range(50):
        try:
            with open(f"/proc/{child}/stat") as f:
                if f.read().split()[2] == "Z":
                    break
        except FileNotFoundError:
            break
        time.sleep(0.1)
    else:
        raise AssertionError("the helper outlived its parent")


def test_cpu_count_is_what_we_may_use():
    from storyforge import config

    assert 1 <= config.cpu_count() <= (__import__("os").cpu_count() or 1)


def test_second_run_on_an_episode_is_refused(sf_root):
    from storyforge import pipeline
    from storyforge.messages import FriendlyError
    from storyforge.project import Series

    ep = Series.create("Lock test").episode(1)
    pipeline.lock_episode(ep)
    held = pipeline._LOCKS.pop(str(ep.dir))  # pretend another process holds it (our open handle keeps the lock)
    other = subprocess.run(
        [
            sys.executable,
            "-c",
            "import fcntl, sys; f = open(sys.argv[1], 'a'); fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)",
            str(ep.dir / ".lock"),
        ],  # fmt: skip
        capture_output=True,
    )
    assert other.returncode != 0  # held: a second process can't take it
    with pytest.raises(FriendlyError, match="already being made"):
        pipeline.lock_episode(ep)
    held.close()


def test_noexec_temp_switch(tmp_path, monkeypatch):
    import os
    import tempfile

    from storyforge import config

    class V:
        f_flag = getattr(os, "ST_NOEXEC", 8)

    real = os.statvfs
    monkeypatch.setattr(os, "statvfs", lambda p: V() if str(p) == tempfile.gettempdir() else real(p))
    old = tempfile.tempdir
    try:
        config.use_exec_temp(tmp_path)
        assert tempfile.tempdir == str(tmp_path) and os.environ["TMPDIR"] == str(tmp_path)
    finally:
        tempfile.tempdir = old
        monkeypatch.delenv("TMPDIR", raising=False)


def test_checks_that_used_to_be_wrong():
    from storyforge.doctor import ANALOGY
    from storyforge.validate_plan import _measure

    assert ANALOGY.findall("It's the same trick as sucking gas out of a car with a hose.")
    assert ANALOGY.findall("just like your legs turn bike pedals")
    assert not ANALOGY.findall("Would you like to know?")
    assert _measure(["six", "liters", "of", "water"], 0) and not _measure(["four", "ropes"], 0)


def test_decor_keeps_out_of_objects_and_their_swing():
    from types import SimpleNamespace

    from storyforge.world import decor
    from storyforge.world import mesh as M
    from storyforge.world.mesh import Model

    m = Model().add("plank", M.box(4.0, 0.1, 0.4), "#a0522d", pivot=(0, 0.6, 0), motion={"type": "swing"})
    lo, hi = m.bounds()
    inst = SimpleNamespace(model=m, lo=lo, hi=hi, pos=np.zeros(3), rot=0.0, scale=1.0)
    keep = [decor.keepout_box(inst)]
    assert keep[0][1][1] > 2.0  # the plank tilting sweeps up to ~2.6 m
    items = [{"asset": "rock", "at": (1.5, 0.0, 0.0)}, {"asset": "rock", "at": (6.0, 0.0, 0.0)},
             {"asset": "slab", "at": (0.0, 0.0, 0.0)}]  # fmt: skip

    def box(it):
        p = np.asarray(it["at"])
        return p - 0.3, p + 0.3

    kept = decor.clear_of(items, keep, box)
    assert [it["at"][0] for it in kept] == [6.0, 0.0]  # the rock on the plank is gone, the floor stays


def test_batch_topics_budget_and_gate(tmp_path, monkeypatch):
    """Topics file → slugs + extra options; the budget picks a smaller size; a topic without a script is blocked."""
    from storyforge import batch

    f = tmp_path / "topics.txt"
    f.write_text("# my list\nHydraulic Jack | --format documentary\nplans/lock-and-key\n\nhydraulic jack\n")
    items = batch.read_topics(f)
    assert [i["slug"] for i in items] == ["hydraulic-jack", "lock-and-key"]
    assert items[0]["extra"] == ["--format", "documentary"]
    assert batch.pick(55, 0, 2, {}) == ("1080p", 2)  # no budget: the best
    assert batch.pick(55, 8 * 60, 2, {})[0] == "1080p"
    assert batch.pick(55, 200, 2, {}) == ("480p", 0)  # nearly no time: the fastest
    assert batch.pick(55, 0, 2, {}, "720p") == ("720p", 1)
    monkeypatch.setattr(batch, "PLANS", tmp_path)
    block, _ = batch.gate(items[0])
    assert block and "no script" in block[0]
    (tmp_path / "hydraulic-jack").mkdir()
    (tmp_path / "hydraulic-jack" / "script.txt").write_text("[TITLE] Jack\n[SCENE]\nNARRATOR: Push the handle down.\n")
    assert batch.gate(items[0])[0] == []
    plan = {"objects": [{"id": "jb", "asset": "jukebox"}], "scenes": [{"target": "jb"}]}
    (tmp_path / "hydraulic-jack" / "plan.json").write_text(json.dumps(plan))
    block = batch.gate(items[0])[0]  # an object the library can't build blocks: never a stand-in drawn by surprise
    assert len(block) == 1 and "jukebox" in block[0] and "design" in block[0].lower()
    speed = tmp_path / "speed.json"
    batch.learn(speed, "720p", 1, 50, 300, 2)
    assert 3.5 <= batch.speeds(speed)["720p"] <= 21


def test_batch_stop_kills_the_whole_group():
    """A timed-out make run is stopped with every helper it started (no CPU hogs left behind)."""
    from storyforge import batch, media

    code = (
        "import subprocess, sys, time; p = subprocess.Popen(['sleep', '60']); print(p.pid, flush=True); time.sleep(60)"
    )
    proc = media.popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, start_new_session=True)
    child = int(proc.stdout.readline())
    batch.stop(proc)
    assert proc.poll() is not None
    for _ in range(50):
        if not os.path.exists(f"/proc/{child}") or open(f"/proc/{child}/stat").read().split()[2] == "Z":
            break
        time.sleep(0.1)
    else:
        raise AssertionError("the helper is still running")


def _world(plan):
    from storyforge.world import plan as P
    from storyforge.world.scene import World

    n = len(plan["scenes"])
    p, _ = P.validate(plan, ["word " * 8] * n)
    tl = {"scenes": [{"start": i * 4.0, "dur": 4.0, "voice": 3.7} for i in range(n)], "words": [],
          "total": n * 4 + 3.6, "end": {"start": n * 4.0, "dur": 3.6, "kind": "overview"}}  # fmt: skip
    return World(p, tl, (180, 320)), p


def test_scene_rules_no_clipping_no_ceiling_no_foreground_hog():
    """Objects that cut into each other are pushed apart; the camera stays under a ceiling a fan hangs from;
    a person standing in front of the subject either leaves the foreground or is left out of the shot."""
    from storyforge.world.decor import inst_box

    w, _ = _world({"areas": [{"id": "f", "setting": "factory"}],
                   "objects": [{"id": "arm", "asset": "robot_arm", "area": "f", "pos": [0, 0]},
                               {"id": "belt", "asset": "conveyor", "area": "f", "pos": [0.3, 0.2]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "arm"}}]})  # fmt: skip
    (la, ha), (lb, hb) = inst_box(w.groups["arm"][0]), inst_box(w.groups["belt"][0])
    assert np.any(np.minimum(ha, hb) - np.maximum(la, lb) <= 0.03)  # no longer inside each other

    moves = ["low_angle", "orbit", "cutaway", "push_in"]
    w, _ = _world({"areas": [{"id": "room", "setting": "living_room"}],
                   "objects": [{"id": "fan", "asset": "ceiling_fan", "area": "room", "pos": [0, 0]},
                               {"id": "p1", "asset": "person", "area": "room", "pos": [0.7, 0.5], "rot": 180}],
                   "scenes": [{"camera": {"move": m, "target": "fan"}} for m in moves]})  # fmt: skip
    ceil = w._ceiling("fan")
    assert ceil is not None
    p1 = w.groups["p1"][0]
    for i in range(len(moves)):
        for t in (0.5, 2.0, 3.9):
            assert w.camera(i, t)[0][1] <= ceil + 1e-4
        eye, tgt, fov, _ = w._camera(i, 2.4)
        w._aim_i = i
        if not w._shot_vis(i).get("p1", (False,))[0]:
            assert not w._in_front_of_subject(p1, w.state(p1, 2.4 + 4 * i), eye, tgt, fov, i, big_only=True)


def test_object_rules_parts_children_and_joint_chains():
    """Fins are outside the motor and the rotor inside; a hero shot on a rod films it close; a child is smaller
    than a grown-up; a motion with its own pivot turns about that pivot (robot joints)."""
    import math
    from types import SimpleNamespace

    from storyforge.world import assets, motion, quality
    from storyforge.world import plan as P

    m = assets.build("electric_motor")
    assert quality.outside_part(m, "fin") and not quality.inner_part(m, "fin")
    assert quality.inner_part(m, "rotor") and not quality.outside_part(m, "rotor")
    assert quality.rod_part(m, "shaft")
    p, _ = P.validate({"areas": [{"id": "a"}], "objects": [{"id": "m", "asset": "electric_motor", "area": "a"}],
                       "scenes": [{"camera": {"move": "hero", "target": "m.shaft"}}]}, ["word " * 8])  # fmt: skip
    assert p["scenes"][0]["camera"]["move"] == "close_up"
    assert P.SYNONYMS.get("kid") == "child"
    kid, adult = assets.build("child").bounds(), assets.build("person").bounds()
    assert kid[1][1] - kid[0][1] < 0.8 * (adult[1][1] - adult[0][1])

    mv = motion.check({"type": "spin", "axis": "z", "pivot": [1, 0, 0]})
    assert mv["pivot"] == [1.0, 0.0, 0.0]
    part = SimpleNamespace(pivot=(0.0, 0.0, 0.0), motion=mv)
    mat, _, _ = motion.evaluate(part, {"spin_on": True, "spin": math.pi / 2}, 0.0)
    assert np.allclose((mat @ np.array([1, 0, 0, 1.0]))[:3], [1, 0, 0], atol=1e-5)  # the joint stays put


def test_broken_recipe_is_reported_not_silently_a_crate(tmp_path, monkeypatch):
    from storyforge import validate_plan
    from storyforge.world import assets, builder

    reg, al = dict(assets.REGISTRY), dict(assets.ALIASES)
    try:
        (tmp_path / "jelly_jar.json").write_text('{"name": "jelly_jar", "parts": []}')
        (tmp_path / "jam_pot.json").write_text(
            '{"name": "jam_pot", "parts": [{"name": "body", "cad": "cylindre", "size": [0.05, 0.1]}]}'
        )
        builder._load_dir(tmp_path, [])
        assert "jelly_jar" in builder.FAILED
        plan = {"areas": [{"id": "a"}], "scenes": [],
                "objects": [{"id": "j", "asset": "jelly_jar", "area": "a"}, {"id": "p", "asset": "jam_pot", "area": "a"}]}  # fmt: skip
        missing, weak = validate_plan.object_problems(plan)
        assert any("does not load" in x for x in missing)
        assert any("unknown cad 'cylindre'" in x for x in weak)  # a typo is told, not drawn as a box in silence
    finally:
        builder.FAILED.pop("jelly_jar", None)
        builder.DROPPED.pop("jam_pot", None)
        assets.REGISTRY.clear(), assets.REGISTRY.update(reg)
        assets.ALIASES.clear(), assets.ALIASES.update(al)


def test_script_checks_hear_payoff_and_surprise():
    from storyforge import doctor

    script = open("plans/ceiling-fan/script.txt").read()
    assert doctor.guide_score(script)["payoff"][0] == 10
    assert doctor.WOW.search("Here's the surprising answer.")
    assert "bottom" in __import__("storyforge.validate_plan", fromlist=["x"]).WHERE_WORDS


def test_small_things_stand_on_the_floor_slab_and_machines_have_weight():
    """A jack in a garage stands ON the slab (its 2 cm base was buried in it); a machine spins up instead of
    jumping to full speed; a door opens a touch past open and settles."""
    from storyforge.world.scene import settle, spin_angle

    w, _ = _world({"areas": [{"id": "g", "setting": "garage"}],
                   "objects": [{"id": "car", "asset": "car", "area": "g", "pos": [0, -1.2]},
                               {"id": "jack", "asset": "hydraulic_jack", "area": "g", "pos": [0.4, 0.4]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "jack"},
                               "actions": [{"do": "spin", "target": "jack", "at": 0.0}]},
                              {"camera": {"move": "orbit", "target": "car"}}]})  # fmt: skip
    slab = max(float(e.pos[1] + e.hi[1]) for e in w.insts if e.asset == "slab" and e.oid.startswith("_env"))
    assert abs(float(w.groups["jack"][0].pos[1]) - slab) < 1e-3
    a = [spin_angle(t, 0.0, 1.0) for t in (0.05, 0.1, 2.0, 2.05)]
    assert a[1] - a[0] < 0.2 * (a[3] - a[2]) and abs((a[3] - a[2]) - 0.05) < 0.002  # slow start, then full speed
    v = [settle(x / 50) for x in range(51)]
    assert v[0] == 0 and abs(v[-1] - 1) < 1e-9 and 1.0 < max(v) < 1.05


def test_small_things_are_filmed_close_and_a_key_needs_no_strut():
    """A 5 cm lock on a table fills its shots and the ending (no 30 cm / 0.35 m camera floor), its key (which slides
    in) is not propped on a block, and "this little jack" in the hook names the hydraulic_jack."""
    from storyforge import validate_plan
    from storyforge.world import assets, quality

    w, _ = _world({"areas": [{"id": "d", "setting": "table"}],
                   "objects": [{"id": "lock", "asset": "pin_tumbler_lock", "area": "d", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "close_up", "target": "lock.springs"}},
                              {"camera": {"move": "orbit", "target": "lock"}}]})  # fmt: skip
    for i in range(2):
        eye, tgt, _, _ = w.camera(i, 2.0)
        assert float(np.linalg.norm(eye - tgt)) < 0.35 and w.framing_problems(i) == []
    oe, ot = w._overview()
    assert float(np.linalg.norm(oe - ot)) < 0.6  # the ending films the lock, not a 1 m box of nothing
    w, _ = _world({"areas": [{"id": "c", "setting": "studio"}],
                   "objects": [{"id": "lungs", "asset": "human_lungs", "area": "c", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "close_up", "target": "lungs.diaphragm"}}]})  # fmt: skip
    lo, hi = w.part_box("lungs", "diaphragm", 1.0)
    inst = w.groups["lungs"][0]
    assert float(hi[0] - lo[0]) <= float(inst.hi[0] - inst.lo[0]) + 1e-3  # a part as wide as its object: no extra room
    assert not [p for p in assets.build("pin_tumbler_lock").parts if p.name.endswith("_mount")]
    assert quality.check("pin_tumbler_lock") == []
    plan = {"objects": [{"id": "jack1", "asset": "hydraulic_jack"}, {"id": "car1", "asset": "car"}],
            "scenes": [{"camera": {"move": "low_angle", "target": "jack1"}}]}  # fmt: skip
    probs = validate_plan.world_problems(plan, ["How can this little jack lift a two ton car?"])
    assert not [p for p in probs if "hook asks" in p]


def test_a_ceiling_fan_is_filmed_from_below():
    """A fan hung from the ceiling is filmed from under it, even by a move that looks down (a high eye would sit
    above the ceiling and the clamp would push the fan to the top edge); the ending looks up at it too."""
    w, _ = _world({"areas": [{"id": "r", "setting": "living_room"}],
                   "objects": [{"id": "fan", "asset": "ceiling_fan", "area": "r", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "fly_over", "target": "fan"}}]})  # fmt: skip
    eye, tgt, _, _ = w.camera(0, 2.0)
    assert eye[1] < tgt[1]  # below the fan, looking up
    oe, ot = w._overview()
    assert oe[1] < ot[1]
