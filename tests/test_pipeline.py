"""End-to-end: the whole 3D pipeline on CPU, offline (espeak voice, built-in planner)."""

import sys

import pytest

from storyforge import media, pipeline, project
from storyforge.messages import Reporter

TINY = """[TITLE] The Tank That Breathes
[SCENE] cows in a barn
NARRATOR: These 40 cows make a mountain of manure.
[SCENE] the storage tank fills up
NARRATOR: It all flows into a giant tank. Then the gas starts.
[SCENE] houses light up
NARRATOR: And suddenly, 12 houses have power.
"""


def make(name="Test Show", **kw):
    series = project.Series.create(name)
    opts = project.EpisodeOptions(length="short", resolution="480p", **kw)
    return series, opts


def test_full_short_and_resume(offline, needs_gl):
    series, opts = make()
    rep = Reporter(echo=False)
    res = pipeline.make(series, opts, TINY, rep)
    ep = series.episode(1)
    video = res["videos"][0]
    tl = project.read_json(ep.audio_dir("en") / "timeline.json")
    assert media.has_audio(video) and abs(media.duration(video) - tl["total"]) < 0.1  # picture and sound line up
    assert media.video_size(video) == (480, 854)
    plan = ep.load_plan()
    assert len(plan["scenes"]) == 3 and {o["asset"] for o in plan["objects"]} >= {"cow", "tank", "house"}
    text = rep.text(400)
    assert "Built-in planner" in text and "3D render" in text and "Timing report" in text
    assert "joined without re-encoding" in text
    assert res["thumbnails"] and (ep.export_dir / "metadata.md").exists()
    # every scene lasts exactly as long as its voice line (+ a short breath)
    for s in tl["scenes"][:-1]:
        assert 0 < s["dur"] - s["voice"] < 0.7  # explainers: a 0.5 s breath so the action finishes
    assert tl["scenes"][-1]["dur"] - tl["scenes"][-1]["voice"] < 0.75  # a slightly longer breath before the end
    # resume: nothing is made again
    rep2 = Reporter(echo=False)
    pipeline.Pipeline(series, ep, rep2, ep.load_options()).make_video()
    t2 = rep2.text(200)
    assert "3D render (" not in t2.split("Timing report")[0] and "Voiceover" not in t2 and "Scene plan (" not in t2


def test_changing_one_line_redoes_only_that_voice_and_later_shots(offline, needs_gl, monkeypatch):
    from storyforge import script as script_mod

    series, opts = make("Edit Show")
    pipeline.make(series, opts, TINY, Reporter(echo=False))
    ep = series.episode(1)
    sc = ep.load_script()
    sc["scenes"][2]["lines"] = [{"speaker": "NARRATOR", "text": "And suddenly, 99 houses have power."}]
    sc["scenes"][2]["narration"] = sc["scenes"][2]["lines"][0]["text"]
    script_mod.save_script(ep, sc)
    rep = Reporter(echo=False)
    monkeypatch.setattr(sys, "executable", "/bin/false")  # every render helper fails at once
    pipeline.Pipeline(series, ep, rep, ep.load_options()).make_video()
    text = rep.text(200)
    assert "render helper failed" in text  # ... so the clips are drawn in this process: never a lost video
    assert "Voiceover (English, 1 scenes" in text
    assert "Scene 3/3" in text and "Scene 1/3" not in text  # shot 1 and 2 kept


def test_empty_script_is_a_friendly_error(offline):
    from storyforge.messages import FriendlyError

    series, opts = make("Empty")
    with pytest.raises(FriendlyError):
        pipeline.make(series, opts, "   ", Reporter(echo=False))
