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

    w = _world([{"camera": {"move": "static", "target": "car1"}}],
               [{"id": "car1", "asset": "car", "area": "a"}, {"id": "w1", "asset": "washing_machine", "area": "a",
                                                               "pos": [3.5, 0]}],
               areas=[{"id": "a", "setting": "garage"}])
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

    w = _world([{"camera": {"move": "static", "target": "car1"}}], [{"id": "car1", "asset": "car", "area": "a"}],
               areas=[{"id": "a", "setting": "garage"}])
    r = gl.Renderer((144, 256), msaa=4, shadow_size=1024, shadow_taps=3)
    w.upload(r)
    frames = [r.render(w.frame(2.0 + k / 30.0)) for k in range(20)]
    r.release()
    worst, mean = _flicker(frames, level=24)
    assert worst < 0.01 and mean < 1.0, (worst, mean)


def test_micro_world_change_is_a_crossfade_not_a_flash(needs_gl):
    """Into the micro world (and back) the picture crossfades: no frame is brighter or darker than both shots."""
    from storyforge.world import gl

    w = _world([{"camera": {"move": "orbit", "target": "t1"}}, {"camera": {"move": "orbit", "target": "b1"}}],
               [{"id": "t1", "asset": "tank", "area": "a"}, {"id": "b1", "asset": "bacteria", "area": "m"}],
               areas=[{"id": "a", "setting": "studio"}, {"id": "m", "micro": True}])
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
    w = _world([{"camera": {"move": "zoom_into", "target": "t1"}}, {"camera": {"move": "orbit", "target": "b1"}}],
               [{"id": "t1", "asset": "tank", "area": "a"}, {"id": "b1", "asset": "bacteria", "area": "m"}],
               areas=[{"id": "a", "setting": "studio"}, {"id": "m", "micro": True}])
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
    w = _world([{"camera": {"move": "orbit", "target": "j"}}, {"camera": {"move": "close_up", "target": "j.fan"}}],
               [{"id": "j", "asset": "jet_engine", "area": "a"}])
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
    events = [(1.0 + 2.5 * k, music.make_sfx(name, k), 1.6, 0) for k, name in
              enumerate(sorted(music.LOOPED) + ["thud", "clamp", "snap", "low_whoosh"])]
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
        a, b = x[k * seg - 200:k * seg], x[k * seg:k * seg + 200]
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
    before = 20 * np.log10(rms(v[:5 * sr]) / rms(v[5 * sr:]))
    after = 20 * np.log10(rms(out[:5 * sr]) / rms(out[5 * sr:]))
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
    from storyforge.world import mesh as M, quality
    from storyforge.world.mesh import Model

    # a fan whose blades face sideways to the air that flows through them (the jet engine screenshot)
    m = Model().add("fan", M.xf(M.cylinder(0.5, 0.1, 18, base=False), (0, 1, 0)), "#ccc",
                    motion={"type": "spin", "axis": "z"}, pivot=(0, 1, 0))
    m.paths["airflow"] = [(0, 1, -2), (0, 1, 2)]
    assert any("disc that spins about z" in p for p in quality.orientation(m))
    # a closed bucket, a rotor with nothing holding it, too few sides, inside-out faces
    assert quality.open_top(Model().add("bucket", M.cylinder(0.22, 0.35, 16, r_top=0.27), "#00f"), "bucket")
    rot = Model().add("body", M.box(1, 1, 1, base=True), "#ccc").add("rotor", M.xf(M.box(3, 0.05, 0.3), (0, 1.6, 0)),
                                                                       "#222")
    assert quality.loose_parts(rot, ["vehicle"])
    few = M.cylinder(1.0, 1.0, 12)
    few = M.Geo(few.pos, None, 9, 1.0)
    assert any("sides" in p for p in quality.mesh_problems(Model().add("tank", few, "#ccc")))
    inv = M.box(1, 1, 1)
    inv = M.Geo(inv.pos.reshape(-1, 3, 3)[:, [0, 2, 1]].reshape(-1, 3).copy())
    assert any("inward" in p for p in quality.mesh_problems(Model().add("block", inv, "#ccc")))
    # a base at the top: upside down
    up = Model().add("base", M.xf(M.box(1, 0.1, 1), (0, 1.95, 0)), "#ccc").add("column", M.box(0.2, 2, 0.2, base=True),
                                                                              "#ccc")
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
    w = _world([{"camera": {"move": "orbit", "target": "mw"}}], [{"id": "mw", "asset": "microwave", "area": "k"}],
               areas=[{"id": "k", "setting": "kitchen"}])
    inst = w.groups["mw"][0]
    from storyforge.world import assets

    assert abs(inst.pos[1] - assets.SURFACE_Y["counter"]) < 0.05 and inst.support == "counter"


def test_without_build123d_cad_parts_fall_back_to_mesh_shapes(monkeypatch):
    """A Colab where installing build123d/OCC failed: every CAD part still gets a mesh, nothing crashes."""
    import sys

    from storyforge.world import cad

    monkeypatch.setitem(sys.modules, "build123d", None)  # `import build123d` now raises ImportError
    monkeypatch.setattr(cad, "_STATE", {})
    monkeypatch.setattr(cad, "_MEM", {})
    monkeypatch.setattr(cad, "_load", lambda key: None)
    assert not cad.available()
    for spec in ({"cad": "box", "size": [0.4, 0.2, 0.3], "fillet": 0.02}, {"cad": "gear", "teeth": 20, "module": 2},
                 {"cad": "cylinder", "size": [0.1, 0.3], "bore": 0.03}, {"cad": "bearing", "kind": "6206"}):
        g = cad.shape(spec)
        assert g.tris > 0
