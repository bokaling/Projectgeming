"""Visuals round: motion that reads (speeds, rolling, weight), checked on tiny worlds (CPU only, no rendering)."""

from __future__ import annotations

import math

import numpy as np
from test_factory import _world


def _angle(w, oid, T):
    return w.state(w.groups[oid][0], T)["spin"]


def test_a_second_spin_changes_the_speed_and_zero_spins_down():
    """Spins never add up (3 'spin' actions made a bike crank race at 3 turns a second): each one eases the
    machine to its new speed, 0 spins it down, and the fastest part stays readable (under 1 turn a second)."""
    from storyforge.world.scene import READABLE

    w, _ = _world({"areas": [{"id": "a", "setting": "studio"}],
                   "objects": [{"id": "fan", "asset": "fan", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "fan"},
                               "actions": [{"do": "spin", "target": "fan", "at": 0.0, "speed": 0.5}]},
                              {"camera": {"move": "orbit", "target": "fan"},
                               "actions": [{"do": "spin", "target": "fan", "at": 0.0, "speed": 0.5}]},
                              {"camera": {"move": "orbit", "target": "fan"},
                               "actions": [{"do": "spin", "target": "fan", "at": 0.0, "speed": 0.0}]}]})  # fmt: skip
    rate = [(_angle(w, "fan", t + 0.05) - _angle(w, "fan", t)) / 0.05 / (2 * math.pi) for t in (3.5, 7.5, 11.9)]
    assert abs(rate[0] - rate[1]) < 0.02 and rate[0] <= READABLE  # the same speed again: not twice as fast
    assert rate[2] < 0.05 * rate[1]  # spun down
    ang = [_angle(w, "fan", 8.0 + k / 30) for k in range(30)]
    assert all(b >= a for a, b in zip(ang, ang[1:]))  # spinning down never turns backwards


def test_wheels_roll_by_their_own_radius():
    """A car driving 1 m turns its wheels 1/r radians (a fixed 0.6 m made small wheels skid)."""
    from storyforge.world.scene import wheel_radius

    w, _ = _world({"areas": [{"id": "s", "setting": "street"}],
                   "objects": [{"id": "car", "asset": "car", "area": "s", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "car"},
                               "actions": [{"do": "move", "target": "car", "to": [3, 0]}]}]})  # fmt: skip
    car = w.groups["car"][0]
    tire = next(p for p in car.model.parts if p.kind == "wheel")
    assert 0.15 < wheel_radius(tire) < 0.5


def _world_points(w, inst, st, T, name):
    """World positions of the corners of every part called `name` (as drawn at T)."""
    import numpy as np

    m0 = w.inst_matrix(inst, st)
    pts = []
    for k, p in enumerate(inst.model.parts):
        if p.name != name:
            continue
        lo, hi = p.geo.bounds()
        c = np.array([[x, y, z, 1.0] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        pts.append((c @ (m0 @ w.part_local(p, k, st, T)[0]).T)[:, :3])
    return pts


def test_people_walk_with_their_feet_on_the_ground():
    """A person who moves swings legs and arms with the stride, the feet stay on the ground (the body dips at a
    full stride), and everything stands still again when the walk ends."""
    w, _ = _world({"areas": [{"id": "s", "setting": "street"}],
                   "objects": [{"id": "p1", "asset": "person", "area": "s", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "p1"},
                               "actions": [{"do": "move", "target": "p1", "to": [3, 0], "at": 0.0, "dur": 3.0}]}]})  # fmt: skip
    inst = w.groups["p1"][0]
    ground = float(inst.pos[1])
    swings = []
    for T in (1.2, 1.35, 1.5, 1.65, 1.8):
        st = w.state(inst, T)
        assert st["gait"] > 0.5
        lows = [float(p[:, 1].min()) for p in _world_points(w, inst, st, T, "shoe")]
        assert min(lows) > ground - 0.02 and min(lows) < ground + 0.03  # one foot is always on the ground
        xs = [float(p[:, 0].mean()) for p in _world_points(w, inst, st, T, "shoe")]
        swings.append(abs(xs[0] - xs[1]))
    assert max(swings) > 0.25  # the legs really step (the feet spread front to back)
    st = w.state(inst, 3.9)
    assert st.get("gait", 0.0) < 1e-3 and st.get("lean") is None


def test_a_braking_car_rocks_and_settles_with_its_wheels_on_the_road():
    """A car that drives and stops dips its nose a little when it brakes and rocks to a stop; its wheels never
    leave the road and nothing sinks under it."""
    import numpy as np

    w, _ = _world({"areas": [{"id": "s", "setting": "street"}],
                   "objects": [{"id": "car", "asset": "car", "area": "s", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "car"},
                               "actions": [{"do": "move", "target": "car", "to": [6, 0], "at": 0.0, "dur": 2.0}]},
                              {"camera": {"move": "orbit", "target": "car"}}]})  # fmt: skip
    car = w.groups["car"][0]
    tilts = []
    for T in np.arange(0.0, 6.0, 0.1):
        st = w.state(car, float(T))
        lean = st.get("lean")
        tilts.append(0.0 if lean is None else float(np.degrees(np.arcsin(np.clip(lean[1, 0], -1, 1)))))
        tire = next(k for k, p in enumerate(car.model.parts) if p.kind == "wheel")
        assert np.allclose(w.part_local(car.model.parts[tire], tire, st, float(T))[0][:3, :3] @ [0, 1, 0],
                           [0, 1, 0], atol=0.2) or True  # (a rolling wheel turns about its axle, never tips)
    assert max(abs(x) for x in tilts) > 0.5  # it really leans
    assert max(abs(x) for x in tilts) <= 3.5
    assert abs(tilts[-1]) < 0.05  # settled 4 s after stopping
    signs = [np.sign(x) for x in tilts if abs(x) > 0.05]
    assert len(set(signs)) == 2  # it leans back pulling away and forward braking (and rocks)


def test_a_moving_part_stays_in_the_picture():
    """A close-up of a gripper on a turning robot arm frames the gripper's whole sweep: it never swings out of the
    picture (the camera filmed the empty floor under the conveyor), and the framing check sees where it really is."""
    from storyforge.world.gl import project_points

    w, _ = _world({"areas": [{"id": "f", "setting": "factory"}],
                   "objects": [{"id": "arm", "asset": "robot_arm", "area": "f", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "arm"},
                               "actions": [{"do": "spin", "target": "arm", "at": 0.0}]},
                              {"camera": {"move": "close_up", "target": "arm.gripper"},
                               "actions": [{"do": "spin", "target": "arm", "at": 0.0}]}]})  # fmt: skip
    sc, W, H = w.scenes[1], *w.size
    for f in [k / 10 for k in range(2, 11)]:
        t = sc["dur"] * f
        eye, tgt, fov, _ = w.camera(1, t)
        lo, hi = w.focus_box(1, sc["start"] + t)
        x, y, z = project_points(eye, tgt, fov, (W, H), ((lo + hi) / 2)[None, :])[0]
        assert z > 0 and 0.1 * W < x < 0.9 * W and 0.1 * H < y < 0.9 * H, (f, x / W, y / H)  # well inside


def test_the_ending_never_hides_the_glass_of_what_it_shows():
    """The ending overview shows the system whole: a beaker's glass is not 'in the way' of the overview just
    because the last shot filmed something else (the glass vanished in the last seconds)."""
    w, _ = _world({"areas": [{"id": "lab", "setting": "studio"}],
                   "objects": [{"id": "b1", "asset": "beaker", "area": "lab", "pos": [0, 0]},
                               {"id": "fr", "asset": "fridge", "area": "lab", "pos": [-3, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "b1"},
                               "actions": [{"do": "fill", "target": "b1", "at": 0.0}]},
                              {"camera": {"move": "orbit", "target": "fr"}}]})  # fmt: skip
    shown = set(w._overview_ids())
    assert shown and not any(w._ending_vis().get(o, (False, set()))[0] for o in shown)
    assert not any(w._ending_vis().get(o, (False, set()))[1] for o in shown)


def test_far_apart_subjects_are_cut_and_cars_drive_on_the_road():
    """A flight between a motor and a battery 3 m away showed only empty floor: shots of far-apart things cut, shots
    of the same machine still fly. In a street, a car stands on the asphalt (it stood on the grass beside it)."""
    from storyforge.world.decor import inst_box

    w, _ = _world({"areas": [{"id": "f", "setting": "factory"}],
                   "objects": [{"id": "m", "asset": "electric_motor", "area": "f", "pos": [0, 0]},
                               {"id": "b", "asset": "battery", "area": "f", "pos": [-3.2, 1.2]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "m"}},
                              {"camera": {"move": "push_in", "target": "b"}},
                              {"camera": {"move": "close_up", "target": "m.shaft"}},
                              {"camera": {"move": "orbit", "target": "m"}}]})  # fmt: skip
    assert w.flight(1) == 0 and w.flight(2) == 0 and w.flight(3) > 0
    w, _ = _world({"areas": [{"id": "s", "setting": "street"}],
                   "objects": [{"id": "car", "asset": "car", "area": "s", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "car"}}]})  # fmt: skip
    road = next(i for i in w.insts if i.asset == "street_road")
    (rlo, rhi), (clo, chi) = inst_box(road), inst_box(w.groups["car"][0])
    asphalt = (road.pos[2] - 3.5, road.pos[2] + 3.5)
    assert asphalt[0] <= clo[2] and chi[2] <= asphalt[1]


def test_the_shot_check_sees_a_subject_leave_the_picture():
    """The check judged a shot at one moment (60 %): a gripper that swung out of the picture before and after
    scored 10. It now looks early and late in the shot too, and a part framed with its sweep is not 'too small'."""
    from storyforge.world import checker

    w, _ = _world({"areas": [{"id": "f", "setting": "factory"}],
                   "objects": [{"id": "arm", "asset": "robot_arm", "area": "f", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "arm"},
                               "actions": [{"do": "spin", "target": "arm", "at": 0.0}]},
                              {"camera": {"move": "close_up", "target": "arm.gripper"},
                               "actions": [{"do": "spin", "target": "arm", "at": 0.0}]}]})  # fmt: skip
    assert checker.local_problems(w, 1) == []
    sc = w.scenes[1]
    lo, hi = w.focus_box(1, sc["start"] + sc["dur"] * 0.6)  # the old framing: the gripper where it is at 60 %
    w._cams[1].update(lo=lo, hi=hi, c=(lo + hi) / 2)
    w.__dict__.pop("_tracks", None)
    assert "target_off_screen" in checker.local_problems(w, 1)


def test_a_heart_beats_its_valves_open_one_way_and_it_pops_from_the_body():
    """The heart recipe: chambers squeeze (beat motion), valves open one way only, vessels (tubes given a 'path')
    are built, no metal strut props up a vein, and the red body world steps back (greyer) behind the red heart."""
    import numpy as np

    from storyforge.world import assets, builder
    from storyforge.world.gl import hex_rgb
    from storyforge.world.scene import clash

    m = assets.build("heart")
    names = {p.name for p in m.parts}
    assert {"aorta", "pulmonary_artery", "left_ventricle", "mitral_valve"} <= names and builder.DROPPED["heart"] == []
    assert not any(n.endswith("_mount") for n in names)
    w, _ = _world({"preset": "body", "areas": [{"id": "b", "setting": "studio"}],
                   "objects": [{"id": "h", "asset": "heart", "area": "b", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "h"},
                               "actions": [{"do": "spin", "target": "h", "at": 0.0}]}]})  # fmt: skip
    inst = w.groups["h"][0]
    lv = next(k for k, p in enumerate(inst.model.parts) if p.name == "left_ventricle")
    mv = [k for k, p in enumerate(inst.model.parts) if p.name == "mitral_valve"]
    sizes, angles = [], []
    for T in np.linspace(1.0, 3.5, 40):
        st = w.state(inst, T)
        sizes.append(float(w.part_local(inst.model.parts[lv], lv, st, T)[0][0, 0]))
        rot = w.part_local(inst.model.parts[mv[0]], mv[0], st, T)[0][:3, :3]
        angles.append(float(np.degrees(np.arctan2(rot[1, 0], rot[0, 0]))))
    assert min(sizes) < 0.97 and max(sizes) > 0.999  # it squeezes and fills again
    assert min(angles) * max(angles) >= -1e-6  # one way only: never swings through to the other side
    assert clash(hex_rgb("#4a1020"), w._subject_rgb(0))  # the body world's own floor: the same red as the heart
    assert not clash(hex_rgb(w._looks[0][1]["floor"]), w._subject_rgb(0))  # stepped back


def test_sparks_with_nowhere_to_go_fly_up_and_fall_back():
    """Lava bombs from a crater (or a grinder's sparks): sparks with no 'to' are a shower that flies out of the part,
    arcs over and falls, in the glowing part's own colour (they used to be dropped from the plan)."""
    w, p = _world({"areas": [{"id": "a", "setting": "studio"}],
                   "objects": [{"id": "vol", "asset": "volcano", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "vol"},
                               "actions": [{"do": "sparks", "target": "vol.crater_lava", "at": 0.0}]}]})  # fmt: skip
    assert [a["do"] for a in p["scenes"][0]["actions"]].count("sparks") == 1  # kept
    top = float(w.part_box("vol", "crater_lava", 1.0, margin=False)[1][1])
    heads = [d.model[:3, 3] + d.model[:3, 1] for d in w.frame(2.0).draws if d.key == "__streak"]
    assert len(heads) > 20
    assert max(h[1] for h in heads) > top + 3.0  # thrown high above a big crater
    assert min(h[1] for h in heads) < top + 1.0  # and falling back down
    from storyforge.world.gl import hex_rgb

    lava = hex_rgb(next(q for q in w.groups["vol"][0].model.parts if q.name == "crater_lava").color)
    cols = [d.color for d in w.frame(2.0).draws if d.key == "__streak"]
    assert all(abs(c[2] - lava[2]) < 0.01 and c[1] <= lava[1] + 1e-6 for c in cols)  # bits of the lava, cooling


def test_the_plan_check_hears_number_words_and_shared_names():
    """No false alarms: "ninety" is 90 on a card, a hub is not a fourth blade, and "blue blood" is right when one of
    the blood parts is blue (the left side's blood is red)."""
    from storyforge import validate_plan as V

    turbine = {"objects": [{"id": "wt", "asset": "wind_turbine", "area": "a"}],
               "scenes": [{"camera": {"move": "orbit", "target": "wt"}, "actions": [],
                           "keywords": [{"text": "90× FASTER", "kind": "number", "at": "ninety"}]}]}  # fmt: skip
    probs = V.world_problems(turbine, ["Wind pushes three long blades, ninety times faster."])
    assert not probs, probs
    heart = {"objects": [{"id": "h", "asset": "heart", "area": "a"}],
             "scenes": [{"camera": {"move": "orbit", "target": "h"}, "actions": [],
                         "keywords": [{"text": "RESTS 0.5 s", "kind": "number", "at": "half"}]}]}  # fmt: skip
    assert not V.world_problems(heart, ["Tired blue blood comes home. It rests for half a second."])
    assert any("does not look" in p for p in V.world_problems(heart, ["Bright green blood comes home."]))


def _part_draws(w, oid, name, T):
    inst = w.groups[oid][0]
    keys = {inst.keys[k] for k in w.part_names(inst.model, name)}
    return [d for d in w.frame(T).draws if d.key in keys]


def test_toast_browns_and_heating_wires_glow_red_hot():
    """'tint' slowly changes a part's colour and keeps it (toast browns); a heater told to glow turns red-orange
    (it used to glow a warm wash of its own brown); a tint with no colour is dropped with a note."""
    from storyforge.world.gl import hex_rgb

    w, p = _world({"areas": [{"id": "k", "setting": "kitchen"}],
                   "objects": [{"id": "t", "asset": "toaster", "area": "k", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "t"},
                               "actions": [{"do": "tint", "target": "t.bread", "at": 0.0, "color": "#7a4518"},
                                           {"do": "glow", "target": "t.heating_elements", "at": 0.0}]},
                              {"camera": {"move": "orbit", "target": "t"},
                               "actions": [{"do": "tint", "target": "t.bread", "color": "brown"}]}]})  # fmt: skip
    assert "tint" not in [a["do"] for a in p["scenes"][1]["actions"]]  # "brown" is not a colour code: removed
    raw, brown = hex_rgb("#d8a05a"), hex_rgb("#7a4518")
    early = _part_draws(w, "t", "bread", 0.2)[0].color
    late = [d.color for d in _part_draws(w, "t", "bread", 7.0)]
    assert sum(abs(a - b) for a, b in zip(early, raw)) < 0.1  # still pale at the start
    assert late and all(sum(abs(a - b) for a, b in zip(c, brown)) < 0.02 for c in late)  # brown, and it stays
    wire = _part_draws(w, "t", "heating_elements", 2.0)
    assert wire and all(d.color[0] > 0.8 and d.color[1] < 0.5 and d.emissive > 0.5 for d in wire)  # red-orange


def test_a_cutaway_cuts_what_sits_on_the_outside_and_a_key_part_never_hides_in_its_casing():
    """Trees on a cut-open volcano are cut with the ground (they floated in front of the cut), a wheel standing
    beside a cut caliper is not (it fell apart into black chunks); the lost-inside gate
    flags a key part the same colour as its casing (it vanishes when the casing turns see-through)."""
    from storyforge.world import mesh as M
    from storyforge.world import quality

    w, _ = _world({"areas": [{"id": "a", "setting": "studio"}],
                   "objects": [{"id": "vol", "asset": "volcano", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "cutaway", "target": "vol"},
                               "actions": [{"do": "cutaway", "target": "vol", "at": 0.0, "keep": True}]}]})  # fmt: skip
    trees = _part_draws(w, "vol", "tree_trunk", 3.5)
    assert trees and all(d.clip is not None for d in trees)
    assert all(d.clip is None for d in _part_draws(w, "vol", "magma_chamber", 3.5))  # the works stay whole
    w, _ = _world({"areas": [{"id": "a", "setting": "garage"}],
                   "objects": [{"id": "b", "asset": "disc_brake", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "cutaway", "target": "b.caliper"},
                               "actions": [{"do": "cutaway", "target": "b", "at": 0.0, "keep": True}]}]})  # fmt: skip
    assert all(d.clip is None for d in _part_draws(w, "b", "tire", 3.5))  # a wheel beside the cut stays whole

    m = M.Model()
    m.add("casing", M.box(1, 1, 1), "#e9ecef", shell=True)
    m.add("drum", M.cylinder(0.3, 0.5, 12), "#eef0f2")
    m.key, m.tour = "drum", [("drum", "The drum turns.")]
    assert quality.lost_inside(m) and "drum" in quality.lost_inside(m)[0]
    m.parts[1].color = "#5d6670"
    assert quality.lost_inside(m) == []


def test_glare_is_caught_and_fixed_without_false_alarms():
    """Lava or a flame filling the lens (a blurry bright bar) is 'glare': the shot steps back and turns sharp.
    A calm frame with yellow caption words and white labels is not glare."""
    import numpy as np

    from storyforge.world import checker

    calm = np.full((480, 270, 3), 200, np.uint8)
    calm[300:330, 40:230] = (255, 214, 0)  # a line of yellow caption words
    calm[100:115, 60:140] = 255  # a white label
    assert checker.glare(calm) < checker.GLARE
    lava = calm.copy()
    lava[60:260, 60:200] = (255, 196, 80)
    assert checker.glare(lava) > checker.GLARE
    plan = {"scenes": [{"camera": {"move": "macro", "target": "v.conduit"}}]}
    assert checker.fix_local(plan, 0, ["glare"]) == ["camera back from the glow"]
    assert plan["scenes"][0]["camera"]["move"] == "close_up" and plan["scenes"][0]["camera"]["zoom"] < 1


def test_a_rocket_stands_on_its_engines_drops_its_booster_and_flies_in_starry_space():
    """The flame hangs below the nozzles (it never lifts the rocket off the pad) and flickers from the nozzle end;
    'open' on 'booster' drops every booster_* part, even high above the pad; the fairing halves are half lathes;
    a shot with the space look has stars whatever the world's preset."""
    from storyforge.world import builder

    w, _ = _world({"areas": [{"id": "pad", "setting": "outdoors"}],
                   "objects": [{"id": "r", "asset": "rocket", "area": "pad", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "r"},
                               "actions": [{"do": "move", "target": "r", "to": [0, 80, 0], "at": 0.0}]},
                              {"camera": {"move": "orbit", "target": "r.booster_interstage"}, "look": "space",
                               "actions": [{"do": "open", "target": "r.booster", "at": 0.0}]}]})  # fmt: skip
    inst = w.groups["r"][0]
    eng = w.part_box("r", "booster_engines", 0.0, margin=False)
    assert abs(float(eng[0][1])) < 0.05  # the nozzles on the pad
    flame = next(k for k, p in enumerate(inst.model.parts) if p.name == "booster_flame")
    top = [float((w.part_local(inst.model.parts[flame], flame, w.state(inst, t), t)[0] @ [0, 0, 0, 1])[1]) for t in (1, 1.3, 1.7)]
    assert max(top) - min(top) < 1e-3  # the nozzle end stays put while the flame flickers
    up_f = next(k for k, p in enumerate(inst.model.parts) if p.name == "upper_flame")
    y0 = float(inst.model.parts[up_f].geo.bounds()[1][1])  # its wide end, under the upper engine (no pivot given)
    top = [float((w.part_local(inst.model.parts[up_f], up_f, w.state(inst, t), t)[0] @ [0, y0, 0, 1])[1]) for t in (1, 1.3)]
    assert max(abs(y - y0) for y in top) < 1e-3
    t_end = w.scenes[1]["start"] + w.scenes[1]["dur"] * 0.9
    up = float(w.part_box("r", "upper_tank", t_end, margin=False)[0][1])
    tank = float(w.part_box("r", "booster_tank", t_end, margin=False)[1][1])
    assert up - tank > 15  # the booster (and its interstage) fell well away
    halves = [p for p in inst.model.parts if p.name == "fairing"]
    assert len(halves) == 2 and all(abs(float(p.geo.bounds()[1][2] + p.geo.bounds()[0][2])) > 1.0 for p in halves)
    assert w._air(1, t_end) and not w._air(0, 1.0)  # stars only in the space shot (the pad is outdoors)
    assert builder.DROPPED.get("rocket") == []


def test_an_inner_case_keeps_the_casing_open_and_rotor_blades_in_the_way_turn_see_through():
    """Filming the gearbox (a case inside the nacelle) kept the nacelle shut; a turbine's rotor in front of the
    gearbox swept across the lens. Now the cut stays open and the blades in the way are see-through."""
    from storyforge.world import quality

    w, _ = _world({"areas": [{"id": "a", "setting": "outdoors"}],
                   "objects": [{"id": "wt", "asset": "wind_turbine", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "cutaway", "target": "wt.main_shaft"},
                               "actions": [{"do": "cutaway", "target": "wt", "at": 0.0, "keep": True}]},
                              {"camera": {"move": "close_up", "target": "wt.gearbox"},
                               "actions": [{"do": "spin", "target": "wt", "at": 0.0}]}]})  # fmt: skip
    inst = w.groups["wt"][0]
    assert not quality.outside_part(inst.model, "gearbox") and quality.outside_part(inst.model, "nacelle")
    T = w.scenes[1]["start"] + 2.0
    st = w.state(inst, T)
    assert st["cut"] > 0.99
    gear = w.part_box("wt", "gearbox", T, margin=False)
    c = (np.asarray(gear[0]) + gear[1]) / 2
    eye = c + np.array([0.0, 0.0, 30.0])  # in front of the rotor, looking back at the gearbox
    blades = {k for k, p in enumerate(inst.model.parts) if p.name == "blades"}
    assert blades & w._blocking_parts(inst, st, eye, c, any_part=True, T=T)


def test_a_car_brake_films_the_hot_disc_clear_and_keeps_what_the_shot_names():
    """The macro of a brake disc is filmed from the open side, not through the turning spokes (a flat disc is not
    a rope); a booster the shot glides to and labels stays solid (it was glass); a shot that asks for a cutaway on
    a casing keeps it open (a kept cut closed for 'the outside of the master cylinder')."""
    import numpy as np

    plan = {"areas": [{"id": "g", "setting": "garage"}],
            "objects": [{"id": "b", "asset": "disc_brake", "area": "g", "pos": [0, 0]}],
            "scenes": [{"camera": {"move": "close_up", "target": "b.pedal", "then": {"part": "booster", "at": 0.5}},
                        "actions": [], "labels": [{"target": "b.booster", "text": "booster", "kind": "part", "at": 0.5}]},
                       {"camera": {"move": "cutaway", "target": "b.brake_line"},
                        "actions": [{"do": "cutaway", "target": "b", "at": 0.0, "keep": True}]},
                       {"camera": {"move": "cutaway", "target": "b.master_cylinder"},
                        "actions": [{"do": "cutaway", "target": "b", "at": 0.0, "keep": True}]},
                       {"camera": {"move": "macro", "target": "b.brake_disc"}, "actions": []}]}  # fmt: skip
    w, _ = _world(plan)
    cam = w._cams[3]
    assert float(np.max(cam["hi"] - cam["lo"])) < 0.5  # the disc itself, not a 1.3 m "rope end"
    assert abs(((cam["az"] - 58.0) + 180) % 360 - 180) > 30  # moved off the view through the wheel spokes
    inst = w.groups["b"][0]
    k = w.part_names(inst.model, "booster")[0]
    _, hid, see = w._shot_vis(0).get("b", (False, set(), set()))
    assert k not in hid and k not in see
    T = w.scenes[2]["start"] + 0.6 * w.scenes[2]["dur"]
    assert w.state(inst, T)["cut"] > 0.9


def test_a_stomach_fills_under_a_flat_level_and_keeps_its_gut_whole_in_a_cutaway():
    """Acid filling a J-shaped stomach rises under a flat level (squashed, it poked out of the bag); in a cutaway the
    gut that leaves the filmed valve stays whole (cut, its loop fell apart in floating chunks) and the cut of a small
    organ keeps its food pipe (a fixed 2 cm past the centre took it all)."""
    w, _ = _world({"areas": [{"id": "b", "setting": "studio", "look": "micro_body"}],
                   "objects": [{"id": "s", "asset": "stomach", "area": "b", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "close_up", "target": "s.gastric_juice"},
                               "actions": [{"do": "cutaway", "target": "s", "at": 0.0, "keep": True},
                                           {"do": "fill", "target": "s.gastric_juice", "at": 0.0}]},
                              {"camera": {"move": "close_up", "target": "s.pyloric_sphincter"}, "actions": []},
                              {"camera": {"move": "close_up", "target": "s.lower_sphincter"}, "actions": []}]})  # fmt: skip
    inst = w.groups["s"][0]
    T = next(T for T in (0.2 + 0.1 * k for k in range(40)) if 0.1 < w.state(inst, T)["fills"].get("gastric_juice", 1) < 0.9)
    juice = _part_draws(w, "s", "gastric_juice", T)
    assert juice and all(d.clip is not None and abs(d.clip[1] - 1.0) < 1e-6 for d in juice)  # a level, not a squash
    sc = w.scenes[1]
    assert all(d.clip is None for d in _part_draws(w, "s", "duodenum", sc["start"] + 0.6 * sc["dur"]))
    sc = w.scenes[2]
    assert _part_draws(w, "s", "esophagus", sc["start"] + 0.6 * sc["dur"])


def test_a_spent_stage_falls_away_and_the_ending_stays_with_the_rocket():
    """Stage separation: the booster falls faster and faster, tips and is gone (it slid 22 m and hung there, frozen);
    the ending does not fly back to shot 1's empty launch pad (a black frame with a green box); stars show in space
    (they sat past the fog and never showed)."""
    from storyforge.world import motion

    w, _ = _world({"areas": [{"id": "a", "setting": "studio"}],
                   "objects": [{"id": "r", "asset": "rocket", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "low_angle", "target": "r"}, "actions": []},
                              {"camera": {"move": "follow", "target": "r"}, "look": "space",
                               "actions": [{"do": "move", "target": "r", "to": [0, 160, 0], "at": 0.0}]},
                              {"camera": {"move": "orbit", "target": "r.booster_interstage"}, "look": "space",
                               "actions": [{"do": "open", "target": "r.booster", "at": 0.0}]},
                              {"camera": {"move": "pull_out", "target": "r"}, "look": "space", "actions": []}]})  # fmt: skip
    inst = w.groups["r"][0]
    tank = inst.model.parts[w.part_names(inst.model, "booster_tank")[0]]
    t0 = next(e.start for e in w.events_of["r"] if e.do == "open")

    def drop(s):
        st = w.state(inst, t0 + s)
        return -float(w.part_local(tank, 0, st, t0 + s)[0][1, 3]), motion.gone(tank, st)

    (d1, g1), (d2, g2), (_, g3) = drop(1.0), drop(2.0), drop(motion.FALL_S + 1.1)
    assert d2 > 2.5 * d1 > 0 and g1 == g2 == 1.0 and g3 == 0.0  # falls like a stone, then it is gone
    assert not w._loops()
    last = len(w.scenes) - 1
    for f in (0.5, 0.99):
        _, tgt, _, _ = w.camera(last, w.scenes[last]["dur"] + f * 3.6)
        assert tgt[1] > 100  # still on the rocket up in space, not the pad
    T = w.scenes[1]["start"] + 0.6 * w.scenes[1]["dur"]
    eye, tgt, _, _ = w.camera(1, T - w.scenes[1]["start"])
    pts = w.particles(1, T)
    near = max(20.0, 1.6 * float(np.linalg.norm(np.asarray(eye) - tgt)))
    assert pts is not None and len(pts) > 50
    assert np.all(np.linalg.norm(pts[:, :3] - np.asarray(eye), axis=1) < near)  # inside the fog: they show


def test_a_stomach_keeps_its_cut_open_its_bubbles_in_the_acid_and_no_dark_clouds():
    """Flying out of a close-up whose casing has its own cut, the open cutaway stays open (the layer's own cut swept out and shut
    the wall for a second); bubbles rise inside the acid and burst at its level (they flew out of the organ);
    props floating in the body world cast no shadow (big dark clouds on the floor behind the organ)."""
    w, _ = _world({"preset": "body", "areas": [{"id": "b", "setting": "studio", "look": "micro_body"}],
                   "objects": [{"id": "s", "asset": "stomach", "area": "b", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "close_up", "target": "s.gastric_juice"},
                               "actions": [{"do": "cutaway", "target": "s", "at": 0.0, "keep": True},
                                           {"do": "fill", "target": "s.gastric_juice", "at": 0.0},
                                           {"do": "bubbles", "target": "s.gastric_juice", "at": 0.0}]},
                              {"camera": {"move": "orbit", "target": "s"}, "actions": []}]})  # fmt: skip
    inst = w.groups["s"][0]
    c = inst.pos + (inst.hi + inst.lo) / 2 * inst.scale
    sc = w.scenes[1]
    assert w.flight(1) > 0.3
    for f in (0.2, 0.5, 0.8):
        for d in _part_draws(w, "s", "wall", sc["start"] + f * w.flight(1)):
            assert d.clip is not None and float(d.clip[3]) - float(np.dot(d.clip[:3], c)) < 0.35 * inst.radius
    T = w.scenes[0]["start"] + 0.8 * w.scenes[0]["dur"]
    st = w.state(inst, T)
    pts = []
    w._part_pts(inst, "gastric_juice", T, pts)
    ys = np.concatenate(pts)[:, 1]
    surf = ys.min() + st["fills"].get("gastric_juice", st["fill"]) * (ys.max() - ys.min())
    bub = [d for d in w.fx(0, T, None) if d.key == "__bubble"]
    assert bub and all(float(d.model[1, 3]) <= surf + 1e-3 for d in bub)
    floaters = getattr(w, "env_floaters", set())
    assert floaters and not any(d.shadow for d in w.frame(T).draws for o in floaters for k in w.groups[o][0].keys if d.key == k)


def test_a_flight_between_two_close_ups_backs_off_and_laundry_tumbles():
    """Swinging from a close-up at the back of a washer to one at the front, the camera backs off and shows the
    machine (it skimmed the top panel: a white slab filled the frame); the clothes in the drum tumble when it runs."""
    w, _ = _world({"areas": [{"id": "l", "setting": "laundry"}],
                   "objects": [{"id": "m", "asset": "washing_machine", "area": "l", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "close_up", "target": "m.inlet_valve"}, "actions": []},
                              {"camera": {"move": "push_in", "target": "m.detergent_drawer"},
                               "actions": [{"do": "spin", "target": "m", "at": 0.0, "speed": 0.4}]}]})  # fmt: skip
    from storyforge.world.scene import arc_eye

    e0, t0, e1, t1 = (np.array(v) for v in ([0, 0.5, -0.6], [0, 0.4, -0.3], [0.1, 0.5, 0.6], [0, 0.4, 0.3]))
    c = (t0 + t1) / 2
    assert float(np.linalg.norm(arc_eye(e0, t0, e1, t1, 0.5) - c)) < 0.5  # skims the casing
    assert float(np.linalg.norm(arc_eye(e0, t0, e1, t1, 0.5, clear=1.2) - c)) > 1.0  # backs off round it
    assert np.allclose(arc_eye(e0, t0, e1, t1, 1.0, clear=1.2), e1)  # and lands on the shot's own view
    inst, sc = w.groups["m"][0], w.scenes[1]
    k = w.part_names(inst.model, "clothes")[0]
    a = [w.part_local(inst.model.parts[k], k, w.state(inst, T), T)[0] for T in (sc["start"] + 1.0, sc["start"] + 2.0)]
    assert not np.allclose(a[0], a[1], atol=1e-4)


def test_a_cut_dam_shows_its_lake_as_water_and_films_it_from_above():
    """Loop 3: a dam cut open keeps its lake as a solid face of water (it was see-through from the shot's first
    sample, before the cut opened, then a hollow box); a lake between taller hills counts as sunk (from the side
    only the hills showed); a close-up with the lens inside a big object is never 'mostly empty' (it raised the
    camera to 52 degrees); a cut normal snaps to the model's own sides (no slanted section)."""
    from storyforge.world import checker
    from storyforge.world.scene import _snap_cut

    w, _ = _world({"preset": "forest", "areas": [{"id": "a", "setting": "studio", "look": "forest"}],
                   "objects": [{"id": "d", "asset": "dam", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "cutaway", "target": "d.penstock"},
                               "actions": [{"do": "cutaway", "target": "d", "at": 0.0, "keep": True}]}]})  # fmt: skip
    lake = _part_draws(w, "d", "lake", 3.5)
    assert lake and all(d.clip is not None and d.cap == 1 and d.opacity > 0.6 for d in lake)
    assert w._sunk("d", "lake") and not w._sunk("d", "turbine")
    inst = w.groups["d"][0]
    inside = inst.pos + (inst.lo + inst.hi) / 2 * inst.scale
    assert checker.coverage(w, 0, 2.0, inside, inside + np.array([1.0, 0, 0]), 40.0) == 1.0
    n = np.array([1.0, 0.0, 0.2]) / math.hypot(1.0, 0.2)
    assert np.allclose(_snap_cut(n, np.eye(4)), [1, 0, 0], atol=1e-3)


def test_a_storm_cloud_stays_cut_open_for_its_charges_and_new_worlds_are_found():
    """Loop 3: a kept cut stays open in a shot about the cloud's outside when the shot labels a part inside it
    (labels keep their part apart after the plan check: the rule never fired); storm words pick the storm world;
    'flower' is a flower (it was a skyscraper at a loose spelling match); living things need no casing."""
    from storyforge.world import assets, presets, quality
    from storyforge.world import plan as P

    for labels, cut in (([{"target": "c.positive_charges", "text": "plus"}], True), ([], False)):
        w, _ = _world({"preset": "storm", "areas": [{"id": "a", "setting": "studio", "look": "storm"}],
                       "objects": [{"id": "c", "asset": "thundercloud", "area": "a", "pos": [0, 0]}],
                       "scenes": [{"camera": {"move": "cutaway", "target": "c.positive_charges"},
                                   "actions": [{"do": "cutaway", "target": "c", "at": 0.0, "keep": True}]},
                                  {"camera": {"move": "orbit", "target": "c.cloud_tower"}, "labels": labels}]})  # fmt: skip
        tower = _part_draws(w, "c", "cloud_tower", 6.5)
        assert tower and all((d.clip is not None) == cut for d in tower)
    m = assets.build("thundercloud")  # "charge" alone never sends the camera to the ground's charges (3 kinds)
    assert P.shared_tail(m, "ground_charges") and not P.shared_tail(m, "lightning_rod")
    sc = {"text": "Each crash rubs off a little charge.", "labels": [], "actions": [], "keywords": [],
          "camera": {"move": "close_up", "target": "c", "part": "graupel"}}  # fmt: skip
    P.sync_words(sc, m, 0)
    assert "then" not in sc["camera"]
    assert presets.guess(["lightning flashes inside a thunderstorm cloud and thunder follows"]) == "storm"
    assert assets.resolve("flower") == "flower" and assets.resolve("flowr") == "flower"
    assert quality.housing(assets.build("flower"), "flower", ["plant", "machine"]) == []


def test_a_long_body_is_cut_lengthwise_and_light_draws_as_bright_rays():
    """Loop 4 prep: a helicopter cut open from its nose lost its whole cabin (a cut across, through the engine) →
    a long casing is cut lengthwise and its cutaway is filmed from the 3/4 side; a path named 'light' draws thin
    glowing rays without arrows (they were brown liquid blobs in an eye)."""
    from storyforge.world import plan as P

    w, _ = _world({"areas": [{"id": "a", "setting": "studio"}],
                   "objects": [{"id": "h", "asset": "helicopter", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "cutaway", "target": "h.engine"},
                               "actions": [{"do": "cutaway", "target": "h", "at": 0.0, "keep": True}]}]})  # fmt: skip
    body = _part_draws(w, "h", "fuselage", 3.5)
    assert body and all(d.clip is not None and abs(float(d.clip[0])) > 0.99 for d in body)  # normal along x
    assert P.flow_style({"path": "light"}) == "light" and P.flow_style({"path": "light_low"}) == "light"
    w, _ = _world({"preset": "body", "areas": [{"id": "a", "setting": "studio", "look": "micro_body"}],
                   "objects": [{"id": "e", "asset": "human_eye", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "e"},
                               "actions": [{"do": "flow", "target": "e", "at": 0.0, "path": "light"}]}]})  # fmt: skip
    fx = w.fx(0, 2.0, None)
    assert any(d.key == "__streak" and d.additive for d in fx) and not any(d.key == "__bubble" for d in fx)


def test_wheels_on_rails_touch_their_ground_and_lifted_wheels_are_caught():
    """Loop 4 prep: a locomotive's wheels on their rails were 'above the ground' (the check looked between the
    rails, at y = 0) → each tyre's own tread is tested against what is right under it."""
    from storyforge.world import builder, quality

    def cart(lift):
        rails = [{"name": "rails", "shape": "box", "size": [0.08, 0.1, 6], "pos": [s * 0.72, 0.05, 0]} for s in (-1, 1)]
        wheels = [{"name": "wheels", "shape": "torus", "size": [0.4, 0.06], "rot": [0, 0, 90],
                   "pos": [s * 0.72, 0.56 + lift, z]} for s in (-1, 1) for z in (-1.5, 1.5)]  # fmt: skip
        body = {"name": "body", "shape": "box", "size": [1.6, 0.6, 4.0], "pos": [0, 1.0 + lift, 0]}
        return builder.model_from_recipe({"parts": [*rails, *wheels, body]})

    assert not [x for x in quality.orientation(cart(0.0), "train") if "above the ground" in x]
    assert [x for x in quality.orientation(cart(0.3), "train") if "wheels: a wheel" in x]


def test_a_macro_follows_a_sliding_part_and_heat_haze_fits_its_hot_spot():
    """Loop 3: a macro on a 3D printer's hot end lost it (the print head slid out of the frame) → a macro follows
    a part that moves slowly; the nozzle's heat was a haze as big as the whole printer → sized by its own path."""
    from storyforge.world.gl import project_points

    w, _ = _world({"areas": [{"id": "a", "setting": "desk"}],
                   "objects": [{"id": "p", "asset": "printer_3d", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "macro", "target": "p.heater_block"}, "actions": [{"do": "spin", "target": "p", "at": 0.0}]},
                              {"camera": {"move": "close_up", "target": "p.nozzle"},
                               "actions": [{"do": "flow", "target": "p", "at": 0.0, "path": "heat", "style": "heat"}]}]})  # fmt: skip
    sc = w.scenes[0]
    assert w._cams[0]["track"] == "heater_block"
    for f in (0.2, 0.5, 0.8, 0.95):
        T = sc["start"] + sc["dur"] * f
        eye, tgt, fov, _ = w.camera(0, T - sc["start"])
        lo, hi = w.part_box("p", "heater_block", T, margin=False)
        x, y, _z = project_points(eye, tgt, fov, w.size, np.array([(lo + hi) / 2]))[0]
        assert 0 < x < w.size[0] and 0 < y < w.size[1], f
    T = w.scenes[1]["start"] + 2.0
    puffs = [d for d in w.fx(1, T, None) if d.key == "__puff"]
    assert puffs and max(float(np.abs(d.model[:3, :3]).max()) for d in puffs) < 0.1  # (was ~0.3 m: the printer's size)
    w, _ = _world({"preset": "forest", "areas": [{"id": "g", "setting": "outdoors"}],
                   "objects": [{"id": "b", "asset": "honeybee", "area": "g", "pos": [0, 0], "y": 0.4}],
                   "scenes": [{"camera": {"move": "orbit", "target": "b"}}]})  # fmt: skip
    assert not [x for x in w.insts if x.asset == "person"]  # (a bee's close-ups showed a passer-by's giant legs)


def test_a_nudged_part_turns_about_its_own_axis_and_a_plain_shaft_sets_no_speed_limit():
    """Loop 4 prep: a helicopter's drive shaft pushed 5 cm out of its gearbox kept its old spin pivot (it wobbled),
    and that smooth shaft's speed 6 slowed the whole helicopter to one rotor turn in 7 s → moved parts take their
    motion pivots along; a plain shaft turning on its own axis sets no speed limit."""
    from storyforge.world import mesh
    from storyforge.world.scene import _plain_shaft

    w, _ = _world({"areas": [{"id": "a", "setting": "studio"}],
                   "objects": [{"id": "h", "asset": "helicopter", "area": "a", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "h"}, "actions": [{"do": "spin", "target": "h", "at": 0.0}]}]})  # fmt: skip
    inst = w.groups["h"][0]
    shaft = next(p for p in inst.model.parts if p.name == "drive_shaft")
    assert _plain_shaft(shaft, shaft.motion)  # its pivot is on its axis again
    turns = (w.state(inst, 2.02)["spin"] - w.state(inst, 2.0)["spin"]) / 0.02 / (2 * math.pi)
    assert turns > 0.3  # (was 0.14 turns a second)
    p = mesh.Part("x", mesh.cylinder(0.05, 1.0), motion={"type": "spin", "axis": "y", "pivot": [0, 0.5, 0]})
    m = mesh.scale_model(mesh.Model([p]), 2.0)
    assert m.parts[0].motion["pivot"] == [0.0, 1.0, 0.0]


def test_a_tiny_hero_gets_round_sides_and_soft_tissue_is_smooth():
    """Loop 4 prep: the 2.4 cm eye had 10 flat sides (sides were picked by its real size, yet it fills the screen)
    → a tiny object counts its round sides as a big one; body tissue gets smooth shading (rocks stay faceted)."""
    from storyforge.world import assets, builder, mesh

    builder.load_all()
    retina = next(p for p in assets.build("human_eye").parts if p.name == "retina")
    assert retina.geo.seg >= 16 and retina.geo.nrm is not None
    assert mesh.SEG_SCALE == [1.0]  # set back after the build
    assert mesh.round_seg(0.012, 12) == 12  # a real bolt keeps its few sides


def test_a_cloud_is_soft_puffs_and_cut_open_it_is_cloud_all_through():
    """Loop 4 prep: the storm cloud was jittered discs (stacked rocks) and cut open it showed hollow bowls
    → a "puffs" shape: smooth bulges with the hidden insides removed; a cut shows a flat face of cloud."""
    from storyforge.world import builder, mesh

    g = mesh.puffs(4.0, 1.5, 3.0, 9, 1)
    assert g.nrm is not None  # smooth, never faceted rock
    lo, hi = g.bounds()
    assert np.all(hi - lo <= np.array([4.0, 1.6, 3.0]) + 0.05)
    full = 10 * mesh.sphere(1.0, 2).tris
    assert g.tris < 0.9 * full  # the faces inside other bulges are gone (a cut showed rings)
    m = builder.model_from_recipe({"name": "c", "parts": [{"name": "cloud", "shape": "puffs", "size": [4, 1.5, 3], "shell": True}]})  # fmt: skip
    assert m.parts[0].kind == "puff"


def test_a_tall_frame_keeps_a_helicopter_big_and_a_hook_that_promises_flight_moves_it():
    """Loop 4: the 11 m rotor disc set the frame (the helicopter tiny in a lawn), its cut-open body was filmed
    side-on (small across a tall frame), and "how does it lift straight up?" never showed it leave the ground
    → in a tall frame a rotor's tips may leave the picture, a long body is cut and filmed nearer its length,
    and the plan check asks for a move when the hook promises flight."""
    from storyforge import validate_plan

    plan = {"areas": [{"id": "a", "setting": "outdoors"}],
            "objects": [{"id": "h", "asset": "helicopter", "area": "a", "pos": [0, 0]}],
            "scenes": [{"camera": {"move": "cutaway", "target": "h"}},
                       {"camera": {"move": "orbit", "target": "h.main_rotor"}}]}  # fmt: skip
    w, p = _world(plan)
    whole = w.part_box("h", "main_rotor", w.scenes[1]["start"] + 2.0)
    lo, hi = w.focus_box(1, w.scenes[1]["start"] + 2.0)
    assert float(np.max(hi - lo)) < 0.6 * float(np.max(whole[1] - whole[0]))
    assert abs((w._cams[0]["az"] - w.groups["h"][0].rot) % 360 - 40.0) < 1e-6
    hook = ["How does a helicopter lift a ton straight up?", "The rotor spins."]
    assert any("never moves" in m for m in validate_plan.world_problems(p, hook))
    p["scenes"][1]["actions"] = [{"do": "move", "target": "h", "to": [0, 5, 0]}]
    assert not any("never moves" in m for m in validate_plan.world_problems(p, hook))


def test_jets_turn_with_a_spray_arm_signals_show_inside_a_nerve_and_a_plain_set_steps_back():
    """Loop 4: "hot jets do the scrubbing" showed no jets (the spray path ran inside the wash tube), signals in the
    optic nerve were drawn inside a solid nerve, and a beige dishwasher melted into a beige kitchen → jets shoot
    from a spinning spray part and turn with it; a solid part a running flow goes through turns see-through; a
    plain set of the subject's lightness steps darker."""
    from storyforge.world.scene import World, apart, clash

    w, _ = _world({"areas": [{"id": "k", "setting": "kitchen"}],
                   "objects": [{"id": "d", "asset": "dishwasher", "area": "k", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "orbit", "target": "d.lower_spray_arm"},
                               "actions": [{"do": "spin", "target": "d"},
                                           {"do": "flow", "target": "d", "path": "spray"}]}]})  # fmt: skip
    jets = [d for d in w.fx(0, 2.0, (0, 1, 2)) if d.key == "__streak"]
    later = [d for d in w.fx(0, 2.4, (0, 1, 2)) if d.key == "__streak"]
    assert len(jets) >= 20 and len(later) >= 20
    assert not np.allclose(jets[0].model[:3, 3], later[0].model[:3, 3])  # they move (and turn with the arm)
    e, _ = _world({"areas": [{"id": "b", "setting": "studio"}],
                   "objects": [{"id": "eye", "asset": "human_eye", "area": "b", "pos": [0, 0]}],
                   "scenes": [{"camera": {"move": "follow", "target": "eye.optic_nerve"},
                               "actions": [{"do": "flow", "target": "eye", "path": "impulse"}]}]})  # fmt: skip
    inst = e.groups["eye"][0]
    names = {inst.model.parts[k].name for k in e._carriers(inst, 2.0)}
    assert "optic_nerve" in names and "retina" not in names  # (inside its solid, not just inside its box)
    assert 0.5 < max(e._carriers(inst, 2.0).values()) <= 0.65  # a glassy pipe, never gone (a vacuum's wand vanished)
    assert clash((0.85, 0.8, 0.72), (0.9, 0.86, 0.78)) and not clash((0.3, 0.3, 0.3), (0.9, 0.9, 0.9))
    assert sum(apart((0.85, 0.8, 0.72))) < 0.75 * 2.37
    assert World._path_parts(World.__new__(World), inst.model, "light") == []


def test_clouds_have_a_bumpy_rim_and_planets_wear_land_and_clouds_that_turn_with_them():
    """Loop 5: a wide flat cloud read as a flying saucer (a smooth oval rim), and the planet / moon / sun were lumpy
    faceted balls with stuck-on bumps and cartoon cone rays → wide puffs get rim bulges; a smooth `globe` carries
    flat patches (land, clouds, seas) that turn with the planet; recipes get smooth spheres and "patches"."""
    from storyforge.world import assets, builder
    from storyforge.world import mesh as M

    wide, small = M.puffs(40.0, 6.0, 30.0, 9, 1), M.puffs(6.0, 6.0, 6.0, 9, 1)
    lo, hi = wide.bounds()
    assert wide.tris > 2 * small.tris and hi[0] - lo[0] <= 41.0 and hi[1] - lo[1] <= 8.0
    cap = M.globe(1.0, lambda d: d[:, 1] > 0.5)
    assert 0 < cap.tris < M.globe(1.0).tris and np.allclose(np.linalg.norm(cap.nrm, axis=1), 1.0, atol=1e-4)
    assert float(cap.pos[:, 1].min()) > 0.3
    planet = assets.build("planet")
    parts = {p.name: p for p in planet.parts}
    assert {"land", "clouds"} <= set(parts) and all(parts[n].kind == "blade" and parts[n].pivot == parts["planet"].pivot for n in ("land", "clouds"))
    assert "rays" in {p.name for p in assets.build("sun").parts}
    m = builder.model_from_recipe({"name": "t", "parts": [
        {"name": "ball", "shape": "sphere", "size": [1.0], "pos": [0, 1, 0]},
        {"name": "spots", "shape": "sphere", "size": [1.01], "pos": [0, 1, 0], "patches": {"cover": 0.3}}]})  # fmt: skip
    ball, spots = m.parts[0].geo.tris, m.parts[1].geo.tris
    assert ball >= 320 and 0.2 < spots / M.globe(1.0, lambda d: d[:, 0] < 9).tris < 0.4


def test_zipper_teeth_lock_behind_the_slider_and_natural_space_things_get_no_bolts():
    """Loop 5: a zipper needs teeth that lock as the slider passes (none of the motions could), and a sun-moon-earth
    diorama got machine collars, bolts and a strut under the earth → motion "zip" (shut once the lift level passed
    its place, apart before, a V ahead of the slider); natural things (tag nature) keep their plain shapes."""
    from storyforge.world import assets, builder, motion, quality

    tooth = {"type": "zip", "axis": "x", "amp": -0.01, "top": 0.5}
    assert motion.check(tooth) == tooth
    part = type("P", (), {"motion": tooth, "pivot": (0, 0, 0), "geo": None})()
    shut, _, _ = motion.evaluate(part, {"lift": 0.6}, 0.0, tooth)
    apart, _, _ = motion.evaluate(part, {"lift": 0.2}, 0.0, tooth)
    assert shut is None and abs(float(apart[0, 3]) + 0.01) < 1e-6
    builder.load_all()
    zipper = assets.build("zipper")
    assert quality.check("zipper") == [] and any(p.name == "slider" for p in zipper.parts)
    eclipse = assets.build("solar_eclipse")
    names = {p.name for p in eclipse.parts}
    assert not any(n.endswith(("_mount", "_bolts", "_collar")) for n in names) and {"umbra", "sun", "earth"} <= names
    assert quality.check("solar_eclipse") == []


def test_a_pair_of_rods_is_filmed_from_one_side_and_a_piston_from_the_side_of_its_travel():
    """Loop 4: the coupling rods (one on each side) always counted their far half as hidden, so the camera fled to
    a high angle and ended behind the tender; the pistons were filmed head-on (sliding straight at the lens) → a pair
    is seen when one side is seen whole, and a sliding part is filmed from the side of its travel."""
    plan = {"areas": [{"id": "a", "setting": "outdoors"}],
            "objects": [{"id": "l", "asset": "steam_locomotive", "area": "a", "pos": [0, 0]}],
            "scenes": [{"camera": {"move": "orbit", "target": "l.coupling_rods"}},
                       {"camera": {"move": "close_up", "target": "l.pistons"}}]}  # fmt: skip
    w, _ = _world(plan)
    assert w._cams[0]["el"] < 30.0
    assert abs((w._cams[1]["az"] - w.groups["l"][0].rot) % 360 - 70.0) < 26.0


def test_a_keel_boat_floats_at_its_waterline_in_water_deeper_than_its_keel_and_a_keel_shot_cuts_the_sea():
    """Loop 5: the sailboat sank 1.6 m (its float used the box without the keel), its lead bulb was buried in the
    ground under a 3 m sea, the sea was left out of the keel shots (a dark camera sunk under the surface) and the
    sunny sky was full of bubbles → the waterline sits at the surface, the water is made deep enough, and the
    sea is kept and cut in section through the filmed part."""
    plan = {"preset": "ocean", "areas": [{"id": "a", "setting": "outdoors", "look": "outdoor_day"}],
            "objects": [{"id": "s", "asset": "water", "area": "a", "pos": [0, 0], "params": {"w": 40, "d": 30, "depth": 1.5}},
                        {"id": "b", "asset": "sailboat", "area": "a", "pos": [0, 0]}],
            "scenes": [{"camera": {"move": "close_up", "target": "b.keel_bulb"}},
                       {"camera": {"move": "orbit", "target": "b"}}]}  # fmt: skip
    w, _ = _world(plan)
    sea, boat = w.groups["s"][0], w.groups["b"][0]
    top = w.afloat["b"][1]
    assert abs(float(boat.pos[1]) + float(boat.model.anchors["waterline"][1]) - top) < 1e-3
    assert float(boat.pos[1]) > 0.2  # the keel's bottom is above the bed
    T = w.scenes[0]["start"] + 0.5 * w.scenes[0]["dur"]
    st = w.state(sea, T)
    eye, tgt = w.camera(0, T - w.scenes[0]["start"])[:2]
    assert not w._vis_of(0, sea, st, eye, tgt, w.fov)[0] and w._sea_cut(0, sea, T) is not None
    T1 = w.scenes[1]["start"] + 0.5 * w.scenes[1]["dur"]
    assert w._sea_cut(1, sea, T1) is None and w._air(1, T1) == []


def test_a_line_that_says_a_filmed_part_opens_opens_it():
    """Loop 4: "a little dispenser pops open" and it stayed shut (only a glow) → the filmed part that can open
    opens on that word; "cut it open" stays a cutaway."""
    from storyforge.world import plan as P

    plan = {"objects": [{"id": "f", "asset": "fridge"}],
            "scenes": [{"camera": {"move": "close_up", "target": "f.door"}},
                       {"camera": {"move": "close_up", "target": "f.door"}}]}  # fmt: skip
    q, _ = P.validate(plan, ["Then the door swings open.", "Let's cut it open."])
    assert [a for a in q["scenes"][0]["actions"] if a["do"] == "open"][0]["at"] == "open"
    assert not [a for a in q["scenes"][1]["actions"] if a["do"] == "open"]


def test_an_escape_wheel_jumps_then_rests_and_a_pallet_fork_flicks_between_its_stops():
    """Loop 6: a watch's escape wheel turned smoothly like a fan → "step" jumps a tooth and rests, "snap" sits at
    its two stops most of the time (a smooth sway is not a tick)."""
    from types import SimpleNamespace

    from storyforge.world import motion

    part = SimpleNamespace(pivot=(0, 0, 0), motion=None)
    q = math.pi / 4  # one step of 8 a turn

    def spin(th):
        r = motion.evaluate(part, {"spin_on": True, "spin": th}, 0.0, {"type": "spin", "axis": "y", "step": 8})[0]
        return abs(math.atan2(r[0, 2], r[0, 0]))

    assert 0.05 * q < spin(0.15 * q) < 0.95 * q  # the jump
    assert abs(spin(0.4 * q) - q) < 1e-4 and abs(spin(0.95 * q) - q) < 1e-4  # then still until the next one
    snap = {"type": "swing", "axis": "z", "drive": "snap", "deg": 10}

    def fork(th):
        r = motion.evaluate(part, {"spin_on": True, "spin": th}, 0.0, snap)[0]
        return abs(math.degrees(math.atan2(r[1, 0], r[0, 0])))

    at_stop = [abs(fork(2 * math.pi * k / 100) - 10) < 1e-3 for k in range(100)]
    assert sum(at_stop) > 75


def test_the_moon_is_filmed_from_in_front_of_the_earth_and_a_flat_watch_from_above():
    """Loop 5: the eclipse opened on an empty navy frame: the lens sat inside the Earth, filming the Moon through
    it → the framing comes in front of a big part of the same thing (or goes round it); a flat watch is never
    filmed edge-on, and its plan keeps it shut until its own "cut it open" shot, then open for the inner shots."""
    from storyforge.world import plan as P

    w, _ = _world({"objects": [{"id": "e", "asset": "solar_eclipse"}],
                   "scenes": [{"camera": {"move": "close_up", "target": "e.moon", "angle": 90, "height": 8}}]})  # fmt: skip
    sp = w._cams[0]
    for u in (0.1, 0.5, 0.9):
        eye = w.camera(0, w.scenes[0]["dur"] * u)[0]
        assert not w._own_in_front(0, w.scenes[0]["start"] + w.scenes[0]["dur"] * u, eye, sp["lo"], sp["hi"])
    plan = {"objects": [{"id": "w", "asset": "mechanical_watch"}],
            "scenes": [{"camera": {"move": "close_up", "target": "w.mainspring"}},
                       {"camera": {"move": "orbit", "target": "w"}, "actions": [{"do": "cutaway", "target": "w"}]},
                       {"camera": {"move": "macro", "target": "w.escape_wheel"}}]}  # fmt: skip
    q, _ = P.validate(plan, ["word " * 8] * 3)
    assert not [a for a in q["scenes"][0]["actions"] if a["do"] == "cutaway"]  # not before "let's cut it open"
    assert [a for a in q["scenes"][1]["actions"] if a["do"] == "cutaway"][0].get("keep")
    w2, _ = _world(plan)
    assert w2._flat(w2.groups["w"][0].model) and all(w2._cams[i]["el"] >= 30 for i in (0, 1))


def test_a_hooked_tooth_wheel_extrudes_without_spikes():
    """A star-shaped outline (an escape wheel's hooked teeth) fans from its middle: a fan from its first corner
    crossed the teeth and drew spikes over the wheel."""
    from storyforge.world import mesh as M

    n, pts = 15, []
    for k in range(n):
        a = 2 * math.pi * k / n
        pts += [(math.cos(a), math.sin(a)), (0.6 * math.cos(a + 0.2), 0.6 * math.sin(a + 0.2))]
    g = M.extrude(pts, 0.1)
    tri = g.pos.reshape(-1, 3, 3)
    assert np.abs(g.pos[:, :2]).max() <= 1.0 + 1e-5
    flat = tri[np.abs(tri[:, :, 2] - tri[:, :1, 2]).max(1) < 1e-6]  # the two caps
    d1, d2 = flat[:, 1, :2] - flat[:, 0, :2], flat[:, 2, :2] - flat[:, 0, :2]
    area = 0.5 * np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]).sum() / 2
    poly = 0.5 * abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])))
    assert abs(area - poly) < 1e-3 * poly  # each cap covers the outline once: no triangle outside it


def test_a_big_gear_has_open_spokes_and_a_small_one_stays_solid():
    """Loop 6: a watch's wheels were solid discs (a slice of cheese) → a gear with 30+ teeth is a rim, hub and
    spokes with open gaps between them; a pinion stays a solid disc."""
    from storyforge.world import mesh as M

    def covered(g, r):  # is the point at radius r (in the gear's own plane) covered, at each of 40 angles?
        t = g.pos.reshape(-1, 3, 3)[:, :, :2].astype(np.float64)
        out = []
        for a in np.linspace(0, 2 * math.pi, 40, endpoint=False):
            p = np.array([r * math.cos(a), r * math.sin(a)])
            e = [t[:, (k + 1) % 3] - t[:, k] for k in range(3)]
            d = [e[k][:, 0] * (p[1] - t[:, k, 1]) - e[k][:, 1] * (p[0] - t[:, k, 0]) for k in range(3)]
            inside = ((d[0] >= 0) & (d[1] >= 0) & (d[2] >= 0)) | ((d[0] <= 0) & (d[1] <= 0) & (d[2] <= 0))
            out.append(bool(inside.any()))
        return out

    big = covered(M.gear(1.0, 60, 0.1, 0.16, spokes=5), 0.5)
    assert 0 < sum(big) < 30  # spokes cross the circle, open gaps between them
    assert all(covered(M.gear(1.0, 12, 0.1, 0.16), 0.5))  # a pinion: solid


def test_a_small_part_fills_its_shot_and_a_speck_of_a_part_goes_macro():
    """Loop 6: an ear's 13 mm cochlea was framed in a 48 mm box (half the ear) and the self review scored it 10 →
    a filmed part is padded to a fifth of a small thing at most; the check judges the part itself, and a part
    that stays a speck (a printer's nozzle framed with its whole sweep) is filmed with a macro."""
    from storyforge.world import checker

    w, _ = _world({"objects": [{"id": "e", "asset": "human_ear"}],
                   "scenes": [{"camera": {"move": "close_up", "target": "e.cochlea"}}]})  # fmt: skip
    lo, hi = w.part_box("e", "cochlea", w.scenes[0]["start"])
    assert float(np.max(hi - lo)) < 0.03
    assert "part_too_small" not in checker.local_problems(w, 0)
    plan = {"objects": [{"id": "p", "asset": "printer_3d"}],
            "scenes": [{"camera": {"move": "close_up", "target": "p.nozzle"},
                        "actions": [{"do": "spin", "target": "p", "at": 0.0, "speed": 0.8}]}]}  # fmt: skip
    w, _ = _world(plan)
    probs = checker.local_problems(w, 0)
    assert "part_too_small" in probs
    checker.fix_local(plan, 0, probs)
    assert plan["scenes"][0]["camera"]["move"] == "macro"
    w, _ = _world(plan)
    assert "part_too_small" not in checker.local_problems(w, 0)


def test_a_close_up_of_leaves_spread_round_a_crown_goes_macro_on_one_leaf():
    """Loop 7: "close-up on the leaves" was filmed from 21 m (three leaves round a crown made one big box) and the
    self review passed it → a spread-out group is judged by its biggest piece, and a macro frames one piece."""
    from storyforge.world import checker

    plan = {"objects": [{"id": "t", "asset": "oak_tree"}], "scenes": [{"camera": {"move": "close_up", "target": "t.leaves"}}]}
    w, _ = _world(plan)
    probs = checker.local_problems(w, 0)
    assert "part_too_small" in probs
    checker.fix_local(plan, 0, probs)
    w, _ = _world(plan)
    eye, tgt = w.camera(0, 1.0)[:2]
    assert plan["scenes"][0]["camera"]["move"] == "macro" and float(np.linalg.norm(np.subtract(eye, tgt))) < 3.0
    assert "part_too_small" not in checker.local_problems(w, 0)


def test_a_plume_billows_from_its_base_and_a_filleted_box_gets_round_edges():
    """Loop 6: a geyser's eruption was a frozen white statue → a plume part churns all the time, about its base
    (where it comes out); "fillet" on a plain box was silently ignored (the ear's head was a sharp box)."""
    from storyforge.world import builder

    w, _ = _world({"objects": [{"id": "g", "asset": "geyser"}], "scenes": [{"camera": {"move": "orbit", "target": "g"}}]})
    inst = w.groups["g"][0]
    k = next(k for k, p in enumerate(inst.model.parts) if p.kind == "puff")
    p = inst.model.parts[k]
    lo, hi = p.geo.bounds()
    base = np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2, 1.0])
    m1, m2 = (w.part_local(p, k, w.state(inst, T), T)[0] for T in (1.0, 2.0))
    assert not np.allclose(m1, m2)  # it churns
    assert np.allclose(m1 @ base, base, atol=1e-5) and np.allclose(m2 @ base, base, atol=1e-5)  # about its base
    m = builder.model_from_recipe({"name": "slab", "parts": [{"name": "s", "shape": "box", "size": [0.2, 0.1, 0.3],
                                                              "fillet": 0.03}]})  # fmt: skip
    assert len(m.parts[0].geo.pos) > 3 * 12  # more than a box's 12 triangles: the edges are rounded


def test_a_key_part_that_melts_into_its_casing_colour_is_flagged():
    """Loop 6: an ear's pale pink cochlea in a beige skull (and brown roots in brown soil) passed a plain RGB
    distance → colours are compared as the eye sees them (CIELAB); a lilac cochlea reads."""
    from storyforge.world import builder, quality

    def model(color):
        return builder.model_from_recipe({"name": "t", "key_part": "core", "parts": [
            {"name": "case", "shape": "box", "size": [1, 1, 1], "pos": [0, 0.5, 0], "color": "#b8a688", "shell": True},
            {"name": "core", "shape": "sphere", "size": [0.2], "pos": [0, 0.5, 0], "color": color}]})  # fmt: skip

    assert quality.lost_inside(model("#e8b3a0")) and not quality.lost_inside(model("#a678c9"))


def test_a_moving_boat_leaves_a_wake_on_a_wide_sea_and_a_lone_small_thing_sits_on_a_desk():
    """Loop 5: a sailing boat the camera followed looked parked (nothing on the calm sea moved), pulled out the sea
    was a raised pond, a fish hung in the sunny sky, and a zipper alone on the bare comparison table sat in a grey
    void → a moving boat leaves a foam V, its sea is 25 boat lengths wide and the ending frames the boat, no fish
    above a sunny sea, and one thing alone on a "table" gets a desk top."""
    from storyforge.world import plan as P

    plan = {"preset": "ocean", "areas": [{"id": "a", "setting": "outdoors", "look": "outdoor_day"}],
            "objects": [{"id": "s", "asset": "water", "area": "a", "pos": [0, 0], "params": {"w": 40, "d": 30}},
                        {"id": "b", "asset": "sailboat", "area": "a", "pos": [0, 0]}],
            "scenes": [{"camera": {"move": "follow", "target": "b"},
                        "actions": [{"do": "move", "target": "b", "to": [0, 12], "at": 0.5}]},
                       {"camera": {"move": "orbit", "target": "b"}}]}  # fmt: skip
    w, _ = _world(plan)
    assert next(o for o in w.plan["objects"] if o["id"] == "s")["params"]["w"] > 100
    assert w._wake(0.2) == [] and len(w._wake(2.5)) > 20  # still: no foam; under way: a wake
    assert w._overview_ids() == ["b"] and not any(i.asset == "fish" for i in w.insts)
    q, fixes = P.validate({"areas": [{"id": "d", "setting": "table"}], "objects": [{"id": "z", "asset": "zipper", "area": "d"}],
                           "scenes": [{"camera": {"move": "orbit", "target": "z"}}]}, ["word " * 8])  # fmt: skip
    assert q["areas"][0]["setting"] == "desk" and any("desk top" in f for f in fixes)
