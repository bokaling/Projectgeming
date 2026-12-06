"""validate_plan: wrong names and words that are never said fail, with the scene number."""

import json

from storyforge import validate_plan

SCRIPT = "[TITLE] T\n[SCENE] a\nNARRATOR: One cow eats grass all day.\n[SCENE] b\nNARRATOR: The tank fills with gas.\n"


def test_good_plan_passes_and_bad_names_and_words_fail(tmp_path):
    good = {
        "areas": [{"id": "farm"}],
        "objects": [{"id": "c", "asset": "cow", "area": "farm"}, {"id": "t", "asset": "tank", "area": "farm"}],
        "scenes": [
            {"camera": {"move": "orbit", "target": "c"}, "labels": [{"target": "c", "text": "Cow", "at": "cow"}]},
            {"camera": {"move": "orbit", "target": "t"}, "actions": [{"do": "fill", "target": "t", "at": "fills"}]},
        ],
    }
    texts = validate_plan.scene_texts(SCRIPT)
    assert len(texts) == 2 and validate_plan.check(good, texts)[1] == []
    bad = json.loads(json.dumps(good))
    bad["objects"][0]["asset"] = "zeppelinx"
    bad["scenes"][1]["actions"][0]["at"] = "explodes"
    bad["scenes"][0]["actions"] = [{"do": "dance", "target": "c"}]
    problems = validate_plan.check(bad, texts)[1]
    assert any("zeppelinx" in p for p in problems)
    assert any(p.startswith("scene 2:") and "explodes" in p for p in problems)
    assert any(p.startswith("scene 1:") and "dance" in p for p in problems)
    (tmp_path / "plan.json").write_text(json.dumps(bad))
    (tmp_path / "script.txt").write_text(SCRIPT)
    assert validate_plan.main([str(tmp_path / "plan.json")]) == 1
    (tmp_path / "plan.json").write_text(json.dumps(good))
    assert validate_plan.main([str(tmp_path / "plan.json")]) == 0
