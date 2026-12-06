import json

import pytest

from storyforge import config, messages, net, project


def test_settings_folders(sf_root):
    s = config.get()
    assert s.root == sf_root
    assert s.series_dir.is_dir() and s.music_dir.is_dir()
    assert s.gpu.available is False  # forced CPU in tests
    assert "cpu" in s.gpu.label.lower()
    assert s.model_dir == s.cache / "models" and s.cache != s.root  # downloads apart from the episodes
    assert config.workers() >= 1


def test_slugify():
    assert project.slugify("The Last Signal!") == "the-last-signal"
    assert project.slugify("سیگنال آخر") == "سیگنال-آخر"
    assert project.slugify("   ") == "series"


def test_state_resume(tmp_path):
    st = project.State(tmp_path / "state.json")
    f = tmp_path / "a.png"
    f.write_text("x")
    fp = project.fingerprint("prompt", 1)
    assert not st.fresh("image:s01:9x16", fp)
    st.done("image:s01:9x16", fp, provider="test")
    st.done("image:s02:9x16", fp)
    # reload from disk, like after a disconnect
    st2 = project.State(tmp_path / "state.json")
    assert st2.fresh("image:s01:9x16", fp, files=[f])
    assert not st2.fresh("image:s01:9x16", project.fingerprint("new prompt", 1))
    assert not st2.fresh("image:s01:9x16", fp, files=[tmp_path / "missing.png"])
    st2.forget("image:s01")
    assert not st2.fresh("image:s01:9x16", fp) and st2.fresh("image:s02:9x16", fp)
    assert json.loads((tmp_path / "state.json").read_text())["steps"]["image:s02:9x16"]["fp"] == fp


def test_options_clamped():
    o = project.EpisodeOptions.from_dict({"hero_count": 99, "languages": ["xx"], "formats": [], "junk": 1})
    assert o.languages == ["en"] and o.formats == ["9x16"] and not hasattr(o, "hero_count")
    d = project.EpisodeOptions()
    assert d.sfx == "subtle" and d.captions  # subtle sounds, keyword captions
    assert not d.end_card and not d.final_episode and d.quality_check  # explainers: overview ending, no "Part 2"
    assert project.EpisodeOptions.from_dict({"length": "long"}).formats == ["16x9"]


def test_series_and_episodes(sf_root):
    s = project.Series.create("My Show")
    assert s.next_episode_number() == 1
    ep = s.episode(1)
    s.episode(2)
    assert s.next_episode_number() == 3 and s.episode_numbers() == [1, 2]
    assert ep.still_path("s01", "9x16").name == "s01_9x16.jpg" and ep.clip_path("s01", "9x16", "en").suffix == ".mp4"
    assert project.dims("9x16") == (1080, 1920) and project.dims("16x9", "720p") == (1280, 720)
    s.remember_episode(1, title="Pilot", summary="It begins.")
    again = project.list_series()[0]
    assert again.name == "My Show" and again.previous_summaries(2)[0]["title"] == "Pilot"


def test_explain_messages():
    what, todo = messages.explain(RuntimeError("CUDA out of memory. Tried to allocate 2 GiB"))
    assert "ran out of memory" in what and "720p" in todo
    what, _ = messages.explain(OSError(28, "No space left on device"))
    assert "disk is full" in what
    what, todo = messages.explain(messages.FriendlyError("A", "B"))
    assert (what, todo) == ("A", "B")


def test_reporter_collects():
    r = messages.Reporter(echo=False)
    r.step("Pictures")
    r.ok("Scene 1/3 picture (4 s)")
    r.progress(0.5)
    r.record("ok", "Images", "GPU")
    assert "Scene 1/3" in r.text() and r.fraction == 0.5 and r.summary[0][1] == "Images"
    r.request_stop()
    with pytest.raises(messages.StopRequested):
        r.check_stop()


class FakeResp:
    def __init__(self, code, text="", headers=None):
        self.status_code = code
        self.text = text
        self.headers = headers or {}


def test_request_retries_then_succeeds(monkeypatch):
    import requests

    calls = []

    def fake(method, url, **kw):
        calls.append(url)
        return FakeResp(429 if len(calls) < 3 else 200, "busy")

    monkeypatch.setattr(requests, "request", fake)
    monkeypatch.setattr(net, "_sleep", lambda s: None)
    assert net.request("GET", "http://x", retries=3).status_code == 200
    assert len(calls) == 3


def test_request_no_retry_on_401(monkeypatch):
    import requests

    monkeypatch.setattr(requests, "request", lambda *a, **k: FakeResp(401, "bad key"))
    with pytest.raises(net.ServiceError) as err:
        net.request("GET", "http://x")
    assert err.value.status == 401
