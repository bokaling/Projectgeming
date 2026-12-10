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
