"""Phase 2: the bigger asset library, liquids, fingerprints of one changed shot, the quality check."""

import copy

import numpy as np
import pytest
from test_world import fake_timeline, make_script

from storyforge import pipeline, project
from storyforge.messages import Reporter
from storyforge.world import assets, checker, examples
from storyforge.world import plan as P
from storyforge.world.scene import World, area_layout, freeze_layout


@pytest.fixture(scope="module")
def cow():
    sc = make_script(examples.COW_POOP_SCRIPT)
    texts = [s["narration"] for s in sc["scenes"]]
    p, _ = P.validate(examples.COW_POOP_PLAN, texts)
    return freeze_layout(p), texts


# ---------------------------------------------------------------- asset library
def test_the_library_covers_every_kind_of_topic():
    names = set(assets.names())
    assert len(names) >= 120
    for need in (
        "pig",
        "factory",
        "wind_turbine",
        "car",
        "train",
        "rocket",
        "pump",
        "gear",
        "car_engine",
        "turbine",
        "conveyor",
        "battery",
        "fire",
        "cell",
        "virus",
        "molecule",
        "atom",
        "dna",
        "planet",
        "coin",
        "cash",
        "bar_chart",
        "beaker",
        "ground_layers",
        "terrain",
        "water",
        "cloud",
        "explosion",
        "skyscraper",
    ):
        assert need in names, need
    tags = {t for i in assets.REGISTRY.values() for t in i.tags}
    assert {"animal", "building", "vehicle", "machine", "micro", "space", "money", "symbol", "helper"} <= tags
    assert assets.resolve("windmill") == "wind_turbine" and assets.resolve("H2O") == "molecule"
    assert assets.resolve("power plant") == "power_station" and assets.resolve("turbine") == "turbine"
    w = assets.build("molecule", formula="CO2")
    from storyforge.world.assets_more import ATOM_COLORS

    assert {ATOM_COLORS["C"], ATOM_COLORS["O"]} <= {p.color for p in w.parts}  # carbon and oxygen (merged per colour)


def test_new_moving_parts_animate(cow):
    p, texts = cow
    p = copy.deepcopy(p)
    p["objects"] += [
        {"id": "eng", "asset": "engine", "area": "power", "pos": [1.5, 8]},
        {"id": "jack", "asset": "pumpjack", "area": "power", "pos": [-2.5, 9]},
        {"id": "camp", "asset": "fire", "area": "power", "pos": [0, 10]},
    ]
    p["scenes"][10]["camera"] = {"move": "static", "target": "camp", "angle": 0, "height": 40, "zoom": 0.3}
    p["scenes"][10]["actions"] += [
        {"do": "spin", "target": "eng", "at": 0.0},
        {"do": "spin", "target": "jack", "at": 0.0},
    ]
    p, _ = P.validate(p, texts)
    w = World(p, fake_timeline(texts), (180, 320))
    T = w.scenes[10]["start"] + 1.0

    def part_matrices(oid, kind, t):
        fr = w.frame(t)
        inst = w.groups[oid][0]
        keys = {
            inst.keys[k]
            for k, pt in enumerate(inst.model.parts)
            if pt.kind == kind or (pt.motion and pt.name.startswith(kind))
        }  # the real engine: piston motion
        return [d.model.copy() for d in fr.draws if d.key in keys]

    for oid, kind in (("eng", "piston"), ("jack", "rocker"), ("camp", "flame")):
        a, b = part_matrices(oid, kind, T), part_matrices(oid, kind, T + 0.13)
        assert a and not all(np.allclose(x, y) for x, y in zip(a, b)), (oid, kind)


def test_liquid_shows_through_glass(needs_gl):
    from storyforge.world import gl

    r = gl.Renderer((160, 160), msaa=1, shadow_size=256)
    try:
        m = assets.build("beaker")
        draws = []
        for i, part in enumerate(m.parts):
            r.upload(f"b{i}", part.geo)
            draws.append(gl.Draw(f"b{i}", np.eye(4, dtype=np.float32), gl.hex_rgb(part.color), opacity=part.opacity))
        c = np.array([0, 0.9, 0.0])
        img = r.render(
            gl.Frame(
                eye=tuple(c + [3, 2, 4]),
                target=tuple(c),
                draws=draws,
                focus=tuple(c),
                focus_radius=3,
                grid_center=(0, 0),
            )
        )
    finally:
        r.release()
    px = img[80, 80].astype(int)
    assert px[1] > 120 and px[1] > px[0] + 60  # the teal liquid inside the glass, not hidden by it


# ---------------------------------------------------------------- long videos: planned in parts


# ---------------------------------------------------------------- fixing one shot


def test_a_fix_rerenders_only_the_shots_that_show_it(cow, sf_root):
    p, texts = cow
    series = project.Series.create("Fp Show")
    pipe = pipeline.Pipeline(series, series.episode(1), Reporter(echo=False), project.EpisodeOptions())
    tl = fake_timeline(texts)
    tl["words"] = []
    fps = lambda q: [pipe.scene_fp(q, tl, i, (360, 640)) for i in range(len(q["scenes"]))]  # noqa: E731
    before = fps(p)
    bigger = copy.deepcopy(p)  # the tank of shot 5 made bigger
    tank = next(o for o in bigger["objects"] if o["id"] == bigger["scenes"][4]["camera"]["target"].split(".")[0])
    tank["scale"] = float(tank.get("scale") or 1.0) * 1.5
    bigger = freeze_layout(P.validate(bigger, texts)[0])
    changed = [i for i, (a, b) in enumerate(zip(before, fps(bigger))) if a != b]
    assert 4 in changed and 0 not in changed and 1 not in changed and 11 not in changed  # the barn and town shots stay
    assert area_layout(bigger) == area_layout(p)  # frozen: nothing else moved
    labels = copy.deepcopy(p)
    labels["scenes"][9]["labels"] = []
    assert [i for i, (a, b) in enumerate(zip(before, fps(P.validate(labels, texts)[0]))) if a != b] == [9]


# ---------------------------------------------------------------- quality check
def _qc_world(texts):
    tl = fake_timeline(texts)

    def make_world(q):
        return World(q, tl, (180, 320))

    def still(w, i):  # a fake 'picture': busy unless the shot is marked empty
        return (
            np.full((32, 18, 3), 30, np.uint8)
            if w.plan["scenes"][i].get("_empty")
            else np.random.default_rng(i).integers(0, 255, (32, 18, 3), dtype=np.uint8)
        )

    return make_world, still


def test_quality_check_finds_and_fixes_broken_shots(cow, sf_root):
    """Framing is automatic now; a camera can still break (e.g. a bug, or a forced fill). The check catches it."""
    p, texts = cow
    make_world, still = _qc_world(texts)

    def broken_world(q):  # a tiny zoom stands for "something made this shot's camera wrong"
        w = make_world(q)
        for i, sc in enumerate(q["scenes"]):
            z = sc["camera"].get("zoom", 1.0)
            if z < 0.5:
                w._cams[i]["fill"] = 0.12  # the subject is a dot
            elif z > 4:
                w._cams[i]["fill"] = 9.0  # the camera ends up inside it
        return w

    bad = copy.deepcopy(p)
    bad["scenes"][4]["camera"].update({"move": "static", "zoom": 0.2})
    bad["scenes"][6]["camera"].update({"move": "static", "zoom": 5, "height": 2})
    w = broken_world(bad)
    assert "target_too_small" in checker.local_problems(w, 4)
    probs6 = checker.local_problems(w, 6)
    assert any(x.startswith("camera_inside") or x == "target_too_big" for x in probs6), probs6
    assert all(not checker.local_problems(make_world(p), i) for i in range(len(texts)))  # the good plan passes
    new, report, stills = checker.check(bad, broken_world, still, texts)
    assert any(r.startswith("Shot 5") for r in report) and any(r.startswith("Shot 7") for r in report)
    w2 = broken_world(new)
    assert not checker.local_problems(w2, 4) and not checker.local_problems(w2, 6) and len(stills) == len(texts)
    assert checker.empty_picture(np.full((64, 36, 3), 20, np.uint8))


def test_every_demo_shot_is_framed_by_the_rules(cow):
    """Rule 1: the main object fills ≥ 30 % of the frame, fully visible inside the safe area; nothing mostly empty."""
    p, texts = cow
    w = World(p, fake_timeline(texts), (270, 480))
    for i in range(len(texts)):
        assert checker.local_problems(w, i) == [], (i, checker.local_problems(w, i))
    assert p["scenes"][0]["camera"]["move"] not in P.WIDE_MOVES  # the hook is close


def test_checking_a_plan_twice_changes_nothing(cow):
    """Saved plans are checked again after every edit: nothing may drift (0 → 0.0, count-ups lost…)."""
    p, texts = cow
    again, fixes = P.validate(p, texts)
    assert again == p and fixes == []
    assert any(lb.get("count") == [0.0, 150.0] for lb in again["scenes"][11]["labels"])
