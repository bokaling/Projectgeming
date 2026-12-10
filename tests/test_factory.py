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
    plan = {"objects": [{"id": "vm", "asset": "vending_machine"}], "scenes": [{"target": "vm"}]}
    (tmp_path / "hydraulic-jack" / "plan.json").write_text(json.dumps(plan))
    block = batch.gate(items[0])[0]  # an object the library can't build blocks: never a stand-in drawn by surprise
    assert len(block) == 1 and "vending_machine" in block[0] and "design" in block[0].lower()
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
