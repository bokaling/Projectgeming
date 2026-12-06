"""Part 15 (mega upgrade): stable frames, crossfades instead of flashes, cut colours, housings cut open (not removed),
quality checks for every object, a big city, night mode, clean sound."""

import numpy as np
import pytest
from test_round2 import _world


# ---------------------------------------------------------------- Part 1: stable pictures
def _flicker(frames: list[np.ndarray], level: int = 6) -> tuple[float, float]:
    """(worst share of pixels that change by more than `level` between two frames, mean absolute change)."""
    worst, mean = 0.0, 0.0
    for a, b in zip(frames, frames[1:]):
        d = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2)
        worst = max(worst, float(np.mean(d > level)))
        mean += float(d.mean()) / (len(frames) - 1)
    return worst, mean


def test_static_camera_30_frames_do_not_flicker(needs_gl):
    """30 frames from a camera held still on a room full of flat walls, a car and shadows: nothing in the picture
    may change (no shadow acne crawling, no SSAO noise, no grain, no swimming shadow texels)."""
    from storyforge.world import gl

    w = _world(
        [{"camera": {"move": "static", "target": "car1"}}],
        [
            {"id": "car1", "asset": "car", "area": "a"},
            {"id": "w1", "asset": "washing_machine", "area": "a", "pos": [3.5, 0]},
        ],
        areas=[{"id": "a", "setting": "garage"}],
    )
    r = gl.Renderer((144, 256), msaa=4, shadow_size=1024, shadow_taps=3)
    w.upload(r)
    cam = w.camera_at(2.0)
    frames = [r.render(w.frame(2.0 + k / 30.0, cam=cam)) for k in range(30)]
    r.release()
    worst, mean = _flicker(frames)
    assert worst < 0.002 and mean < 0.05, (worst, mean)


def test_shadows_stay_put_while_the_camera_drifts(needs_gl):
    """A slow camera drift (the normal 'breathing' camera) over flat walls: frame-to-frame change stays tiny."""
    from storyforge.world import gl

    w = _world(
        [{"camera": {"move": "static", "target": "car1"}}],
        [{"id": "car1", "asset": "car", "area": "a"}],
        areas=[{"id": "a", "setting": "garage"}],
    )
    r = gl.Renderer((144, 256), msaa=4, shadow_size=1024, shadow_taps=3)
    w.upload(r)
    frames = [r.render(w.frame(2.0 + k / 30.0)) for k in range(20)]
    r.release()
    worst, mean = _flicker(frames, level=24)
    assert worst < 0.01 and mean < 1.0, (worst, mean)


def test_micro_world_change_is_a_crossfade_not_a_flash(needs_gl):
    """Into the micro world (and back) the picture crossfades: no frame is brighter or darker than both shots."""
    from storyforge.world import gl

    w = _world(
        [{"camera": {"move": "orbit", "target": "t1"}}, {"camera": {"move": "orbit", "target": "b1"}}],
        [{"id": "t1", "asset": "tank", "area": "a"}, {"id": "b1", "asset": "bacteria", "area": "m"}],
        areas=[{"id": "a", "setting": "studio"}, {"id": "m", "micro": True}],
    )
    assert w.hard_change(1) and w.flight(1) == 0.0
    fr = w.frame(5.1)
    assert fr.cross is not None and fr.fade == 0.0  # a crossfade, never a dip to a colour
    r = gl.Renderer((90, 160), msaa=2, shadow_size=512, shadow_taps=3)
    w.upload(r)
    lum = [float(r.render(w.frame(5.0 + k / 30.0)).mean()) for k in range(-3, 16)]
    r.release()
    lo, hi = min(lum[0], lum[-1]), max(lum[0], lum[-1])
    assert min(lum) >= lo - 6 and max(lum) <= hi + 6, lum


def test_no_frame_fades_to_the_background_colour():
    w = _world(
        [{"camera": {"move": "zoom_into", "target": "t1"}}, {"camera": {"move": "orbit", "target": "b1"}}],
        [{"id": "t1", "asset": "tank", "area": "a"}, {"id": "b1", "asset": "bacteria", "area": "m"}],
        areas=[{"id": "a", "setting": "studio"}, {"id": "m", "micro": True}],
    )
    for k in range(60):
        T = k * 10.0 / 60
        assert w.camera_at(T)[3] == 0.0  # the old fade-to-background (a white flash on light looks) is gone


def test_cut_faces_are_a_darker_version_of_the_part():
    from storyforge.world.scene import cap_color

    for rgb in ((0.9, 0.9, 0.92), (0.8, 0.2, 0.15), (0.2, 0.4, 0.8), (0.05, 0.05, 0.05)):
        c = cap_color(rgb)
        assert sum(c) < sum(rgb) + 0.11  # darker (never a bright foreign colour)
        assert np.argmax(c) == np.argmax(rgb) or max(rgb) - min(rgb) < 0.05  # same hue family


def test_casing_in_front_of_the_filmed_part_is_cut_open_not_removed():
    """Filming the fan of a jet engine: the nacelle in front of it is cut through the fan (it stays around the fan),
    not left out (that made the fan float in front of a bare core)."""
    w = _world(
        [{"camera": {"move": "orbit", "target": "j"}}, {"camera": {"move": "close_up", "target": "j.fan"}}],
        [{"id": "j", "asset": "jet_engine", "area": "a"}],
    )
    fr = w.frame(8.0)
    inst = w.groups["j"][0]
    nac = [k for k, p in enumerate(inst.model.parts) if p.name == "nacelle"]
    keys = {d.key: d for d in fr.draws}
    shown = [keys.get(inst.keys[k]) for k in nac]
    assert all(d is not None for d in shown)  # the nacelle is still drawn
    assert any(d.clip is not None and d.cap == 2 for d in shown)  # … cut open, with a rim at the cut


# ---------------------------------------------------------------- Part 2: clean sound
def _speechy(seconds: float, seed: int, level: float = 0.3) -> np.ndarray:
    """Something that behaves like speech for a mixer: words of filtered noise and a moving pitch, never repeating."""
    from storyforge.audio import music

    rng = np.random.default_rng(seed)
    n = int(seconds * music.SR)
    t = np.arange(n) / music.SR
    pitch = 120 + 30 * np.sin(t * 2.3) + 15 * np.sin(t * 5.1 + 1)
    tone = np.sin(2 * np.pi * np.cumsum(pitch) / music.SR) * 0.6 + rng.normal(0, 0.25, n)
    words = (np.sin(t * 2 * np.pi * 2.7 + rng.uniform(0, 6)) > -0.2).astype(np.float32)
    return (tone * words * level).astype(np.float32)


def test_final_mix_never_clips_and_has_no_noise_loops():
    """Voice + music + every machine sound (full level, the old loop candidates hum/pour/steam…): the chain ends in a
    limiter at -1 dBFS, nothing repeats as an identical noise loop, every effect has soft edges."""
    from storyforge.audio import music

    sr = music.SR
    voice = _speechy(30, 1)
    bed = music.generate_music("explainer", 12, 3)  # shorter than the video: looped with crossfades
    events = [
        (1.0 + 2.5 * k, music.make_sfx(name, k), 1.6, 0)
        for k, name in enumerate(sorted(music.LOOPED) + ["thud", "clamp", "snap", "low_whoosh"])
    ]
    parts = {}
    out = music.mix(voice, 30.0, bed, 0.6, events, parts=parts)
    assert float(np.abs(out).max()) <= 10 ** (-1 / 20) + 1e-4  # ≤ -1 dBFS: no clipping anywhere
    assert np.mean(np.abs(out) > 0.999) == 0.0
    assert music.repeated_noise(parts["sfx"]) < 0.5  # no sound effect is tiled into a loop
    assert music.repeated_noise(out) < 0.5
    tiled = np.tile(music.make_sfx("hum", 1)[: int(0.7 * sr)], (12, 1))
    assert music.repeated_noise(tiled) > 0.8  # (the check does catch a looped noise)


def test_loop_points_are_crossfaded():
    from storyforge.audio import music

    sr = music.SR
    bed = np.random.default_rng(2).normal(0, 0.2, (3 * sr, 2)).astype(np.float32)
    bed[: sr // 10] *= 4  # a loud start: a hard loop would jump at every repeat
    x = music.loop_to(bed, 10 * sr)
    assert len(x) == 10 * sr
    seg = len(bed) - int(1.0 * sr)  # loop length after the crossfade
    for k in range(1, 3):
        a, b = x[k * seg - 200 : k * seg], x[k * seg : k * seg + 200]
        assert abs(float(np.abs(a).mean()) - float(np.abs(b).mean())) < 0.25  # no step in level at the seam


def test_every_effect_starts_and_ends_softly():
    from storyforge.audio import music

    for name in ("thud", "clamp", "snap", "low_whoosh", "hum"):
        seg = music.fade_edges(music.make_sfx(name, 1)[: int(1.5 * music.SR)])
        assert float(np.abs(seg[0]).max()) < 1e-6 and float(np.abs(seg[-1]).max()) < 1e-3


def test_no_volume_jump_between_scenes():
    """One line read much louder than the next: after the compressor + limiter the jump is far smaller."""
    from storyforge.audio import music

    sr = music.SR
    v = np.concatenate([_speechy(5, 1, 0.9), _speechy(5, 2, 0.25)])
    out = music.mix(v, 10.0, None, 0.0, [])
    rms = lambda x: float(np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-9)  # noqa: E731
    before = 20 * np.log10(rms(v[: 5 * sr]) / rms(v[5 * sr :]))
    after = 20 * np.log10(rms(out[: 5 * sr]) / rms(out[5 * sr :]))
    assert after < before - 2.5, (before, after)


# ---------------------------------------------------------------- Part 3: every object built like the real thing
def test_every_library_object_passes_the_quality_check():
    """Orientation (axes, blades vs airflow, wheels on the ground, nothing upside down), housings, mesh quality
    (enough sides, no empty triangles, faces out, no parts buried in each other), open containers, nothing floating,
    resting place and real size: for EVERY object in the library."""
    from storyforge.world import assets, quality

    bad = {n: quality.check(n) for n in sorted(assets.REGISTRY)}
    bad = {n: p for n, p in bad.items() if p}
    assert not bad, bad


def test_quality_check_catches_the_usual_mistakes():
    from storyforge.world import mesh as M
    from storyforge.world import quality
    from storyforge.world.mesh import Model

    # a fan whose blades face sideways to the air that flows through them (the jet engine screenshot)
    m = Model().add(
        "fan",
        M.xf(M.cylinder(0.5, 0.1, 18, base=False), (0, 1, 0)),
        "#ccc",
        motion={"type": "spin", "axis": "z"},
        pivot=(0, 1, 0),
    )
    m.paths["airflow"] = [(0, 1, -2), (0, 1, 2)]
    assert any("disc that spins about z" in p for p in quality.orientation(m))
    # a closed bucket, a rotor with nothing holding it, too few sides, inside-out faces
    assert quality.open_top(Model().add("bucket", M.cylinder(0.22, 0.35, 16, r_top=0.27), "#00f"), "bucket")
    rot = (
        Model()
        .add("body", M.box(1, 1, 1, base=True), "#ccc")
        .add("rotor", M.xf(M.box(3, 0.05, 0.3), (0, 1.6, 0)), "#222")
    )
    assert quality.loose_parts(rot, ["vehicle"])
    few = M.cylinder(1.0, 1.0, 12)
    few = M.Geo(few.pos, None, 9, 1.0)
    assert any("sides" in p for p in quality.mesh_problems(Model().add("tank", few, "#ccc")))
    inv = M.box(1, 1, 1)
    inv = M.Geo(inv.pos.reshape(-1, 3, 3)[:, [0, 2, 1]].reshape(-1, 3).copy())
    assert any("inward" in p for p in quality.mesh_problems(Model().add("block", inv, "#ccc")))
    # a base at the top: upside down
    up = (
        Model()
        .add("base", M.xf(M.box(1, 0.1, 1), (0, 1.95, 0)), "#ccc")
        .add("column", M.box(0.2, 2, 0.2, base=True), "#ccc")
    )
    assert any("upside down" in p for p in quality.orientation(up))


def test_coils_and_cables_are_smooth_continuous_tubes():
    import math

    from storyforge.world import mesh as M

    pts = [(0.1 * math.cos(a), a * 0.01, 0.1 * math.sin(a)) for a in np.linspace(0, 12 * math.pi, 145)]
    g = M.sweep(pts, 0.01, 8)
    assert g.closed() and g.seg >= 8  # one closed tube, round enough
    zig = [(0, 0, 0), (1, 0.5, 0), (2, 0, 0.5), (3, 0.5, 0)]
    sm = M.smooth_path(zig, 6)
    assert len(sm) == 1 + 6 * 3 and max(M.bends(sm)) < max(M.bends(zig)) / 2  # bends spread out: no kinks


def test_microwave_stands_on_the_kitchen_counter():
    w = _world(
        [{"camera": {"move": "orbit", "target": "mw"}}],
        [{"id": "mw", "asset": "microwave", "area": "k"}],
        areas=[{"id": "k", "setting": "kitchen"}],
    )
    inst = w.groups["mw"][0]
    from storyforge.world import assets

    assert abs(inst.pos[1] - assets.SURFACE_Y["counter"]) < 0.05 and inst.support == "counter"


def test_without_build123d_cad_parts_fall_back_to_mesh_shapes(monkeypatch):
    """A computer where installing build123d/OCC failed: every CAD part still gets a mesh, nothing crashes."""
    import sys

    from storyforge.world import cad

    monkeypatch.setitem(sys.modules, "build123d", None)  # `import build123d` now raises ImportError
    monkeypatch.setattr(cad, "_STATE", {})
    monkeypatch.setattr(cad, "_MEM", {})
    monkeypatch.setattr(cad, "_load", lambda key: None)
    assert not cad.available()
    for spec in (
        {"cad": "box", "size": [0.4, 0.2, 0.3], "fillet": 0.02},
        {"cad": "gear", "teeth": 20, "module": 2},
        {"cad": "cylinder", "size": [0.1, 0.3], "bore": 0.03},
        {"cad": "bearing", "kind": "6206"},
    ):
        g = cad.shape(spec)
        assert g.tris > 0


# ---------------------------------------------------------------- Part 5: a big city district
def _city_world(time="night", seed=None, scenes=None):
    from storyforge.world import plan as P
    from storyforge.world.scene import World, freeze_layout

    area = {"id": "a", "setting": "city", "time": time}
    if seed is not None:
        area["seed"] = seed
    raw = {
        "title": "How an elevator works",
        "areas": [area],
        "objects": [{"id": "lift1", "asset": "elevator", "area": "a"}],
        "scenes": scenes
        or [
            {"camera": {"move": "reveal", "target": "lift1"}},
            {"camera": {"move": "close_up", "target": "lift1.car"}},
            {"camera": {"move": "orbit", "target": "lift1"}},
        ],
    }
    plan, _ = P.validate(raw, None)
    freeze_layout(plan)
    tl = {
        "scenes": [{"id": s["id"], "start": 6.0 * k, "dur": 6.0, "voice": 5.5} for k, s in enumerate(plan["scenes"])],
        "words": [],
        "total": 6.0 * len(plan["scenes"]) + 3.6,
        "end": {"start": 6.0 * len(plan["scenes"]), "dur": 3.6, "kind": "overview"},
    }
    return World(plan, tl, (180, 320))


def test_city_district_is_big_complete_and_seeded():
    """At least 5x5 blocks with roads, sidewalks, crossings, lane marks, street furniture, mixed buildings that are
    taller in the middle, a skyline, parked and moving cars and people. The same seed = the same city."""
    w = _city_world("day")
    c = w.city
    assert c is not None and c.n >= 5
    kinds = {p[0] for p in c.props}
    for need in ("lamp_post", "traffic_light", "tree", "bench", "fire_hydrant", "street_sign", "trash_can"):
        assert need in kinds, need
    assert {"walk", "pave", "marks"} <= set(c.static)
    assert len(c.static["marks"]) > 100  # lane marks + zebra crossings
    classes = {cls for cls in c.boxes if not cls.startswith("sky")}
    assert len(classes & {"tower", "office", "apartment", "shop"}) >= 3  # mixed buildings
    assert "sky0" in c.boxes and "sky1" in c.boxes  # skyline layers
    blds = [b for cls, bs in c.boxes.items() if cls in ("tower", "office", "apartment", "shop") for b in bs]
    assert len({b[0] for b in blds}) >= (c.n * c.n - 1)  # every block but the plaza has buildings
    d = np.array([np.hypot(b[1] - c.cx, b[2] - c.cz) for b in blds])
    h = np.array([b[6] for b in blds])
    assert h[d < np.median(d)].mean() > 1.3 * h[d >= np.median(d)].mean()  # taller in the middle
    assert c.parked and c.lanes and c.walkers
    again = _city_world("day").city
    assert again.props == c.props and again.boxes.keys() == c.boxes.keys()  # seeded: the same every run
    other = _city_world("day", seed=7).city
    assert other.props != c.props


def test_city_never_hides_the_subject():
    """Every sight line from the camera to the main object is clear in every shot and in the ending: buildings and
    props in the way are in that shot's hide set (they sink away smoothly while the camera flies)."""
    w = _city_world("day")
    c = w.city
    for i in list(range(len(w.scenes))) + ["end"]:
        hide = c.hide_set(i)
        if i == "end":
            cams = [w._ending_camera(t) for t in np.linspace(0.0, 3.6, 5)]
            lo, hi = w.focus_box(len(w.scenes) - 1, w.scenes[-1]["end"])
        else:
            cams = [w.camera(i, t) for t in np.linspace(w.flight(i), w.scenes[i]["dur"], 5)]
            lo, hi = w.focus_box(i, w.scenes[i]["start"] + 3.0)
        mid = (np.asarray(lo) + np.asarray(hi)) / 2
        segs = [(np.asarray(cam[0], np.float64), mid) for cam in cams]
        assert c._blocking(segs) <= hide, i
    # sinking is smooth: factors between 0 and 1, never a jump bigger than one frame's share
    prev = None
    for T in np.arange(5.5, 8.5, 1 / 30):
        i = w.shot_at(T) if hasattr(w, "shot_at") else int(T // 6.0)
        f, _ = c.standing(i, float(T))
        if prev is not None:
            for k in set(f) & set(prev):
                assert abs(f[k] - prev[k]) < 0.25
        prev = f


def test_city_at_night_has_lit_windows_street_lights_and_is_instanced(needs_gl):
    """Night: dark sky, lit windows, street lamps as warm point lights, car lights; the whole district is drawn with
    a few instanced draws (one mesh, many copies), not one draw per building."""
    from storyforge.world import gl

    r = gl.Renderer((90, 160), msaa=0, shadow_size=256, shadow_taps=3)
    means = {}
    for time in ("day", "night"):
        w = _city_world(time)
        w.upload(r)
        fr = w.frame(3.0)
        inst = [d for d in fr.draws if d.instances]
        n_bld = sum(len(v) for v in w.city.boxes.values())
        import collections

        kinds = " ".join(
            f"{k}={v}"
            for k, v in collections.Counter(d.instances.split(":")[1].rstrip("0123456789") for d in inst).most_common(
                12
            )
        )
        assert inst and len(inst) < n_bld / 3, (len(inst), n_bld, kinds)  # instanced
        if time == "night":
            assert fr.night > 0.9
            assert any(d.windows and d.windows[2] > 0.2 for d in inst)  # lit windows
            assert fr.lights  # street lamps light the street
        means[time] = float(np.asarray(r.render(fr))[..., :3].mean())
    r.release()
    assert means["night"] < 0.7 * means["day"]


# ---------------------------------------------------------------- Part 6: framing check + smooth camera
def test_framing_check_fixes_a_badly_framed_shot():
    """A shot that is too close (subject cut off), too far (small) or under the floor is found on the camera path
    and fixed by moving the camera; the notes say what changed."""
    w = _city_world("day")
    sp = w._cams[2]
    fill0 = sp["fill"]
    sp["fill"] = fill0 * 1.6  # too close: the building spills out of the safe area
    assert set(w.framing_problems(2)) & {"cut_off", "behind"}
    notes = w._auto_frame()
    assert not w.framing_problems(2)
    assert any(n.startswith("shot 3: camera further out") for n in notes)
    sp["fill"] = fill0 * 0.4  # too far: a small building in a big street
    assert "small" in w.framing_problems(2)
    notes = w._auto_frame()
    assert "small" not in w.framing_problems(2) and any("closer" in n for n in notes)


def test_camera_moves_are_smooth_except_hard_cuts():
    """The camera never jerks: frame-to-frame acceleration stays small (eased flights, eased moves)."""
    from storyforge.world import checker

    w = _city_world("day")
    cuts = checker.cut_times(w)
    fps = 30.0
    T = np.arange(0.0, w.scenes[-1]["end"], 1 / fps)
    E = np.array([w.camera_at(t)[0] if hasattr(w, "camera_at") else w.frame(float(t)).eye for t in T])
    acc = np.linalg.norm(E[2:] - 2 * E[1:-1] + E[:-2], axis=1)
    near = np.zeros(len(acc), bool)
    for c in cuts:
        k = int(round(c * fps))
        near[max(0, k - 3) : k + 2] = True
    scale = float(np.median(np.linalg.norm(E - np.asarray(w.city and [w.city.cx, 0, w.city.cz]), axis=1)))
    assert float(acc[~near].max()) < 0.02 * scale


# ---------------------------------------------------------------- Part 4: free model packs (CC0 only)
def test_pack_license_check_accepts_only_cc0():
    from storyforge.world import packs

    assert packs.license_ok_text("Creative Commons Zero, CC0 1.0 Universal. You may use these in commercial projects.")[
        0
    ]
    assert packs.license_ok_text("License: CC0 1.0. Credit (Kenney) would be nice but is not mandatory.")[0]
    for bad in (
        "",
        "Creative Commons Attribution 4.0 (CC BY 4.0)",
        "CC BY-NC 4.0: NonCommercial use only",
        "All rights reserved.",
        "Free for personal use only.",
        "CC0 for the code, but the models are CC BY-NC-ND (no derivatives, non-commercial)",
    ):
        assert not packs.license_ok_text(bad)[0], bad


def test_pack_names_tell_size_and_resting_place():
    from storyforge.world import packs

    assert packs.guess("toaster")["rests_on"] == "counter"
    assert "vehicle" not in packs.guess("carpet_large")["tags"]  # "carpet" is not a "car"
    assert packs.guess("cabinet_kitchen")["size"] != packs.guess("trash_bin")["size"]  # "cabinet" is not a "bin"
    assert "light" in packs.guess("streetlight_A")["tags"]
    assert packs.guess("Tree_Pine_3")["rests_on"] == "ground"


def _box_obj(path, w=1.0, h=2.0, d=0.5, y0=0.3, inside_out=False):
    v = [(x, y, z) for x in (0, w) for y in (y0, y0 + h) for z in (0, d)]
    faces = [(1, 3, 4, 2), (5, 6, 8, 7), (1, 2, 6, 5), (3, 7, 8, 4), (1, 5, 7, 3), (2, 4, 8, 6)]
    if not inside_out:
        faces = [f[::-1] for f in faces]
    path.write_text("\n".join([f"v {x} {y} {z}" for x, y, z in v] + [f"f {' '.join(map(str, f))}" for f in faces]))


def test_pack_import_checks_sizes_and_registers_only_cc0_packs(tmp_path):
    """A downloaded pack: every model is read, sized from its name, stood on the floor and checked; manifest.json
    lists id, tags, real size, resting place, pack and license. A pack that is not CC0 is never used."""
    from storyforge.world import assets, imported, packs

    root = tmp_path / "models"
    good, bad = root / "testpack", root / "ccby_pack"
    for f in (good, bad):
        f.mkdir(parents=True)
        _box_obj(f / "wooden_crate.obj")
        _box_obj(f / "street_lamp.obj", 0.3, 4.0, 0.3)
    _box_obj(good / "broken_box.obj", inside_out=True)  # faces inside out: checked and skipped
    (good / "License.txt").write_text("These models are CC0 1.0 Universal (public domain).")
    (bad / "License.txt").write_text("Creative Commons Attribution 4.0 International (CC BY 4.0)")
    reg, ali, place = dict(assets.REGISTRY), dict(assets.ALIASES), dict(assets.PLACE)
    try:
        man = packs.build_manifest(good, "testpack", {"author": "test"})
        assert (good / "manifest.json").exists()
        ids = {e["id"]: e for e in man["models"]}
        assert set(ids) == {"testpack_wooden_crate", "testpack_street_lamp", "testpack_broken_box"}
        assert any("inward" in p for p in ids.pop("testpack_broken_box")["skip"])
        for e in ids.values():
            assert {"id", "file", "size", "rests_on", "tags", "pack", "license", "real_m"} <= set(e)
            assert e["license"] == "CC0 1.0" and not e.get("skip")
        assert ids["testpack_street_lamp"]["real_m"] > 3.0  # sized from its name, not 1 m
        assert packs.build_manifest(bad, "ccby_pack")["models"] == []
        found = packs.register_all(root)
        assert "testpack_wooden_crate" in found and not any(n.startswith("ccby") for n in found)
        assert "testpack_broken_box" not in found
        m = assets.build("testpack_street_lamp")
        lo, hi = m.bounds()
        assert abs(float(lo[1])) < 0.02 and 3.0 < float(hi[1]) < 6.0  # on the floor, real height
        assert "cc0" in assets.REGISTRY["testpack_wooden_crate"].tags
        prims = imported.read_model(good / "wooden_crate.obj")
        assert sum(len(p["tris"]) for p in prims) >= 12
    finally:
        assets.REGISTRY.clear(), assets.REGISTRY.update(reg)
        assets.ALIASES.clear(), assets.ALIASES.update(ali)
        assets.PLACE.clear(), assets.PLACE.update(place)


def test_other_model_formats_are_read_with_trimesh(tmp_path):
    pytest.importorskip("trimesh")
    import trimesh

    from storyforge.world import imported

    p = tmp_path / "part.stl"
    trimesh.creation.box(extents=(1.0, 2.0, 3.0)).export(str(p))
    prims = imported.read_model(p)
    tris = np.concatenate([np.asarray(q["tris"]).reshape(-1, 3) for q in prims])
    ext = tris.max(0) - tris.min(0)
    assert len(tris) == 36 and np.allclose(sorted(ext), [1.0, 2.0, 3.0], atol=1e-4)
    m = imported.to_model(prims, ("h", 1.5), "part")
    lo, hi = m.bounds()
    assert abs(float(hi[1] - lo[1]) - 1.5) < 0.05  # STL is z-up: turned so it stands the right way, 1.5 m tall


def test_everything_works_with_zero_downloaded_models(tmp_path, monkeypatch):
    """No packs in the cache (offline, first run): every curated model has a stand-in at its real size, never a crash."""
    from storyforge.world import assets, imported, quality

    monkeypatch.setattr(imported, "models_dir", lambda: tmp_path / "none")
    imported._CACHE.clear()
    for it in imported.CATALOG:
        m = assets.build(it.name)
        lo, hi = m.bounds()
        want = quality.real_size(it.name)
        assert m.parts and want and 0.6 < float(max(hi - lo)) / want < 1.6, it.name


def test_city_and_time_of_day_come_from_the_words():
    from storyforge.world import plan as P

    raw = {
        "title": "How an elevator works in a big city at night",
        "areas": [{"id": "a"}],
        "objects": [{"id": "lift1", "asset": "elevator", "area": "a"}],
        "scenes": [{"camera": {"move": "orbit", "target": "lift1"}}],
    }
    plan, _ = P.validate(raw, ["Every night a million elevators carry people up."])
    assert plan["areas"][0]["setting"] == "city" and plan["areas"][0]["time"] == "night"
    assert P.validate(plan, ["Every night a million elevators carry people up."])[0] == plan  # idempotent
    raw["title"] = "How an elevator works"
    plan, _ = P.validate(raw, ["The car rises."])
    assert plan["areas"][0]["setting"] == "street" and "time" not in plan["areas"][0]


def test_rooms_are_filled_but_never_with_a_second_copy_of_the_subject():
    from storyforge.world import plan as P
    from storyforge.world.scene import World, freeze_layout

    for setting, asset, want in (
        ("garage", "car_engine", {"tool_chest", "jerry_can", "tire_stack"}),
        ("hangar", "jet_engine", {"step_ladder", "pallet_stack", "traffic_cone"}),
        ("factory", "generator", {"pallet_rack", "control_cabinet"}),
        ("laundry", "washing_machine", {"ironing_board", "detergent"}),
        ("bathroom", "toilet", {"bathtub", "bath_mat"}),
        ("kitchen", "toaster", {"trash_can"}),
    ):
        raw = {
            "areas": [{"id": "a", "setting": setting}],
            "objects": [{"id": "o", "asset": asset, "area": "a"}],
            "scenes": [{"camera": {"move": "orbit", "target": "o"}}],
        }
        plan, _ = P.validate(raw, None)
        freeze_layout(plan)
        w = World(
            plan,
            {
                "scenes": [{"id": plan["scenes"][0]["id"], "start": 0.0, "dur": 5.0, "voice": 4.5}],
                "words": [],
                "total": 5.0,
            },
            (180, 320),
        )
        env = {i.asset for i in w.insts if i.oid.startswith("_env")}
        assert want <= env, (setting, want - env)
        assert asset not in env


# ---------------------------------------------------------------- found by the proof videos (general rules)
def test_night_subject_gets_a_soft_warm_work_light():
    """At night the filmed machine has a warm light near it (on the camera's side), dimmer than daylight: it reads
    clearly against the blue city instead of sinking into it. Not in the day."""
    w = _city_world("night")
    fr = w.frame(9.0)
    pos, col, reach = fr.lights[0]
    lo, hi = w.focus_box(1, 9.0)
    c = (np.asarray(lo) + np.asarray(hi)) / 2
    d = float(np.linalg.norm(np.asarray(pos) - c))
    assert d < reach * 0.6  # the subject is well inside its reach
    assert col[0] > col[2] and max(col) < 0.6  # warm, and soft (never a floodlight)
    day = _city_world("day").frame(9.0)
    assert not any(tuple(li[1]) == tuple(col) for li in day.lights)


def test_a_labelled_part_on_the_far_side_turns_the_camera():
    """The camera films the whole jet engine, the label names the exhaust at the back: the shot is filmed from the
    side where the exhaust can be seen (not through the fan from the front)."""
    w = _world(
        [
            {"camera": {"move": "orbit", "target": "j"}},
            {
                "camera": {"move": "pull_out", "target": "j"},
                "labels": [{"target": "j.exhaust_cone", "text": "Exhaust", "kind": "part"}],
            },
        ],
        [{"id": "j", "asset": "jet_engine", "area": "a"}],
    )
    plain = _world(
        [{"camera": {"move": "orbit", "target": "j"}}, {"camera": {"move": "pull_out", "target": "j"}}],
        [{"id": "j", "asset": "jet_engine", "area": "a"}],
    )
    sp, sp0 = w._cams[1], plain._cams[1]
    lo, hi = sp["lo"], sp["hi"]

    def hidden(world, az):
        inst = world.groups["j"][0]
        keep = set(world.part_names(inst.model, "exhaust_cone"))
        eye, _ = world.fit(lo, hi, az, sp["el"], world.fov, 0.8)
        box = world.part_box("j", "exhaust_cone", 7.5, margin=False)
        c = (np.asarray(box[0]) + box[1]) / 2
        inv = np.linalg.inv(world.inst_matrix(inst, {**world.state(inst, 7.5), "vis": 1.0}).astype(np.float64))
        e, q = (inv @ np.append(eye, 1.0))[:3], (inv @ np.append(c, 1.0))[:3]
        from storyforge.world.scene import _seg_hits

        tris = np.concatenate(
            [
                p.geo.pos.reshape(-1, 3, 3)
                for k, p in enumerate(inst.model.parts)
                if k not in keep and not p.shell and p.opacity >= 0.6
            ]
        ).astype(np.float64)
        return _seg_hits(e, q, tris)

    assert hidden(w, sp["az"]) <= hidden(plain, sp0["az"])
    if hidden(plain, sp0["az"]):
        assert sp["az"] != sp0["az"]


def test_hero_ghost_never_stands_between_the_lens_and_the_part():
    """A hero shot shows the rest of the machine as a faint ghost: cut by the hero part's own plane, so nothing of
    it sits in front of the part as a big white haze near the lens."""
    w = _world(
        [{"camera": {"move": "orbit", "target": "j"}}, {"camera": {"move": "hero", "target": "j.hp_compressor"}}],
        [{"id": "j", "asset": "jet_engine", "area": "a"}],
    )
    fr = w.frame(7.5)
    ghosts = [d for d in fr.draws if d.key.startswith("jet_engine") and d.xray and d.opacity < 0.5]
    assert ghosts and all(d.clip is not None for d in ghosts)


def test_the_counter_under_a_placed_object_is_never_left_out():
    """A microwave stands on the kitchen counter: no shot and not the ending overview may leave that counter out
    (the overview used to drop it as a 'wall in the way', and the microwave floated in the air)."""
    w = _world(
        [{"camera": {"move": "orbit", "target": "mw"}}, {"camera": {"move": "close_up", "target": "fr"}}],
        [
            {"id": "mw", "asset": "microwave", "area": "a", "pos": [1.3, 0]},
            {"id": "fr", "asset": "fridge", "area": "a"},
        ],
        areas=[{"id": "a", "setting": "kitchen"}],
    )
    held = w._holders()
    assert held  # the counter (a set piece) holds the microwave up
    assert not set(w._ending_vis()) & held
    for i in range(len(w.scenes)):
        assert not {oid for oid, v in w._shot_vis(i).items() if v[0]} & held


def test_city_objects_are_merged_by_look_so_stand_ins_stay_cheap():
    """With no downloaded models a city car is our own 30+ part car: merged by look it costs a handful of instanced
    draws, the body (painted per car) stays apart and first, lamps stay apart (they glow at night)."""
    from storyforge.world import assets
    from storyforge.world.city import by_look

    car = assets.build("car")
    m = by_look(car, paint=True)
    assert len(m.parts) <= len(car.parts) // 2
    body = max(car.parts, key=lambda p: p.geo.tris)
    assert m.body_first and m.parts[0].color == body.color  # the paint goes on every body panel
    assert m.parts[0].geo.tris >= sum(
        p.geo.tris
        for p in car.parts
        if p.color == body.color and not p.kind and p.material == body.material and p.opacity == body.opacity
    )
    assert sum(p.geo.tris for p in m.parts) == sum(p.geo.tris for p in car.parts if p.geo.tris)  # nothing lost
    lamps = [p for p in car.parts if p.kind in ("lamp", "light", "beam")]
    assert all(any(q.kind == p.kind for q in m.parts) for p in lamps)
