from storyforge import project, script
from storyforge.messages import Reporter

GOOD = (
    "[TITLE] How a Dam Makes Power\n[SCENE] a huge dam\nNARRATOR: This concrete wall holds back 40 trillion liters "
    "of water, more than a whole lake.\n"
    "[SCENE] water rushes into a pipe\nNARRATOR: At the bottom, the water rushes into a steel pipe and falls 200 "
    "meters.\n[SCENE] a turbine spins\n"
    "NARRATOR: It hits the blades of a turbine and spins it very fast.\n[SCENE] houses light up\nNARRATOR: The "
    "spinning generator makes power, and a million homes light up."
)


def test_script_from_text_scenes_and_style(sf_root):
    series = project.Series.create("Dams")
    ep = series.episode(1)
    opts = project.EpisodeOptions()
    sc = script.script_from_text(series, ep, opts, "[STYLE] blue engineering look\n" + GOOD, Reporter(echo=False))
    assert sc["title"] == "How a Dam Makes Power" and len(sc["scenes"]) == 4 and sc["style"] == "blue engineering look"
    assert sc["scenes"][0]["kind"] == "hook" and sc["scenes"][-1]["kind"] == "cliffhanger"
    assert sc["scenes"][1]["visual"] == "water rushes into a pipe"
    assert ep.script_md_path.read_text(encoding="utf-8").startswith("[STYLE] blue")
    assert "[SCENE] a huge dam" in script.to_text(sc)
