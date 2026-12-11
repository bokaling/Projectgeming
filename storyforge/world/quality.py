"""Object quality checks for EVERY asset and machine (Part 15): general rules, never fixes for one object.

* orientation: a disc that spins (fan, propeller, turbine stage, gear, wheel, pulley) turns about its own face normal;
  a shaft turns about its length; blades face the airflow path through them; parts that share a pivot line turn
  about one axis; wheels touch the ground; feet/legs/stands are low and roofs/lids are high (nothing upside down);
  a sliding piston stays inside its cylinder.
* housings: a machine whose works have a casing in real life has a shell part around its moving parts (it can be cut
  open) — open machines (a bicycle, an elevator shaft, a crane) are named in OPEN.
* mesh: round parts have enough sides (mesh.round_seg), no zero-area triangles, closed parts face outward,
  moving parts don't sit inside other solid parts by mistake.
* placement: what the object rests on (floor, counter, table, wall, ceiling, water, air), and that it stands on
  y = 0 (nothing floats, nothing sinks).
* real size: every object has a real size in metres (`real_size`), checked against what is built.

`check(name)` → list of plain-English problems ([] = fine). tools/asset_qa.py runs it on the whole library.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np

from . import assets
from . import motion as motion_mod
from .mesh import CONTAINER_WORDS as M_CONTAINER_WORDS
from .mesh import round_seg

DISC_WORDS = re.compile(
    r"(^|_)(fan|blades?|propeller|prop|rotor|turbine|compressor|impeller|stage\d*|gear|wheel|"
    r"pulley|sprocket|flywheel|disc|disk|cog|platter|turntable|sheave|drum)(_|\d|$)"
)
SHAFT_WORDS = re.compile(r"(^|_)(shaft|axle|spindle|crankshaft|camshaft|roller|bit)(_|\d|$)")
WHEEL_WORDS = re.compile(r"(^|_)(wheels?|tyres?|tires?|casters?)(_|\d|$)")
NOT_GROUND_WHEEL = re.compile(
    r"steering|fly|water|ferris|spare|gear|hand|spin|balance|pulley|cog|chain|sprocket|"
    r"wheel_hub|crank|pedal|top|turbine|wind|mill"
)
LOW_WORDS = re.compile(
    r"(^|_)(base|foot|feet|legs?|stand|plinth|pedestal|skids?|sole|hoof|hooves|footing|"
    r"foundation|pallet|castors?|kickplate|toe_kick)(_|\d|$)"
)
HIGH_WORDS = re.compile(r"(^|_)(roof|lid|chimney|spire|antenna|canopy|cupola|hat|crown|top_cap|shade)(_|\d|$)")
AIR_PATHS = re.compile(r"air|flow|intake|bypass|exhaust|wind|gas|thrust|draft")
LINER_WORDS = re.compile(r"(^|_)(cylinders?|liners?|bores?|barrel|sleeve)(_|\d|$)")

# machines that are open in real life (no casing around their works)
CONTROLS = ("handle", "lever", "pedal", "crank_handle", "socket", "trigger", "knob")
OPEN = {
    "bicycle",
    "disc_brake",  # a wheel and its brake: the spinning parts are outside on every car
    "printer_3d",  # an open frame: head, bed and spool in plain view
    "helicopter",  # rotors turn in the open air
    "hovercraft",  # lift and thrust fans in open ducts, rudders behind them
    "mars_rover",  # wheels on a rocker-bogie, a mast, an arm and a dish: all outside the body
    "steam_locomotive",  # rods and wheels work outside, as on every real one
    "robot_arm",
    "elevator",
    "crane",
    "windmill",
    "wind_turbine",
    "seesaw",
    "balance_scale",
    "counter",
    "pulley",
    "lever",
    "pumpjack",
    "oil_rig",
    "ferris_wheel",
    "conveyor",
    "excavator",
    "car_engine",
    "piston_pump",
    "water_wheel",
    "ceiling_fan",
    "desk_lamp",
    "drill_rig",
    "tractor",
    "scraper",
    "agitator",
    "gear_train",
    "steam_engine",
    "printing_press",
    "loom",
    "clock",
    "rocket",
    "pyramid",
    "sled",
    "reed_boat",
}
REAL_SIZES = Path(__file__).with_name("real_sizes.json")
# what things rest on when it isn't the floor (a phone on a table, cabinets on a wall, a wire between poles…);
# "ground" = sits IN the ground a little on purpose (a rock, a pile, a drill going down)
RESTS = {
    "tool_wall": "wall",
    "towel_rail": "wall",
    "upper_cabinets": "wall",
    "wall_cabinet": "wall",
    "tv": "wall",
    "clock": "wall",
    "wire": "air",
    "explosion": "air",
    "water_drop": "air",
    "pipe": "object",
    "valve": "object",
    "phone": "table",
    "coin": "table",
    "coin_stack": "table",
    "wrench": "table",
    "hammer": "table",
    "cash": "table",
    "gold_bar": "table",
    "lightbulb": "table",
    "laptop": "table",
    "battery": "table",
    "microwave": "counter",
    "toaster": "counter",
    "blender": "counter",
    "kettle": "counter",
    "coffee_machine": "counter",
    "cordless_drill": "table",
    "desk_lamp": "table",
    "ceiling_fan": "ceiling",
    "rescue_capsule": "object",
    "rock": "ground",
    "manure": "ground",
    "water": "ground",
    "drill": "ground",
    "toilet": "floor",
}


def _motions(p) -> list[dict]:
    mo = p.motion
    return [m for m in (mo if isinstance(mo, list) else [mo]) if isinstance(m, dict)]


def spin_axis(p) -> np.ndarray | None:
    """The axis a part spins about (its spin motion, or its `axis` for the old 'blade'/'wheel' kinds)."""
    for m in _motions(p):
        if m.get("type") == "spin" and m.get("drive") != "lift":
            return np.asarray(motion_mod.AXES.get(str(m.get("axis", "y")), (0, 1, 0)), np.float64)
        if m.get("type") == "spin":
            return np.asarray(motion_mod.AXES.get(str(m.get("axis", "y")), (0, 1, 0)), np.float64)
    if p.kind in ("blade", "wheel"):
        return np.asarray(motion_mod.AXES.get(p.axis, (0, 1, 0)), np.float64)
    return None


def components(geo) -> list[np.ndarray]:
    """The separate pieces of a mesh (triangles that share corners), each as (K*3, 3) points. Merged parts (four
    stand wheels in one mesh) are judged piece by piece."""
    from scipy.sparse import coo_matrix  # noqa: PLC0415
    from scipy.sparse.csgraph import connected_components  # noqa: PLC0415

    pos = geo.pos.astype(np.float64)
    if len(pos) < 3:
        return []
    key = np.round(pos * 2000).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    nt = len(pos) // 3
    tri = np.repeat(np.arange(nt), 3)
    g = coo_matrix((np.ones(len(inv)), (tri, inv)), shape=(nt, int(inv.max()) + 1)).tocsr()
    adj = g @ g.T
    n, lab = connected_components(adj, directed=False)
    t = pos.reshape(-1, 3, 3)
    return [t[lab == k].reshape(-1, 3) for k in range(n)]


def _shape_pts(pts: np.ndarray) -> tuple[str, np.ndarray, float]:
    class _P:  # (a tiny stand-in so _shape can look at one piece)
        pass

    q = _P()
    from .mesh import Geo  # noqa: PLC0415

    q.geo = Geo(np.asarray(pts, np.float32))
    return _shape(q)


def _shape(p) -> tuple[str, np.ndarray, float]:
    """('disc' | 'rod' | 'blob', main direction, size): a disc's direction is its face normal, a rod's its length.
    From the spread of the triangle centres, weighted by area (vertex counts lie)."""
    t = p.geo.pos.reshape(-1, 3, 3).astype(np.float64)
    if len(t) < 2:
        return "blob", np.zeros(3), 0.0
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2 + 1e-12
    pts = t.reshape(-1, 3)
    w = np.repeat(area, 3)
    c = (pts * w[:, None]).sum(0) / w.sum()
    cov = ((pts - c) * w[:, None]).T @ (pts - c) / w.sum()
    ev, vec = np.linalg.eigh(cov)  # ascending
    ev = np.maximum(ev, 1e-12)
    size = float(np.max(p.geo.bounds()[1] - p.geo.bounds()[0]))
    if ev[0] < 0.2 * ev[1] and ev[1] > 0.45 * ev[2]:
        return "disc", vec[:, 0], size
    if ev[2] > 5.0 * ev[1]:
        return "rod", vec[:, 2], size
    return "blob", vec[:, 2], size


def orientation(model, name: str = "") -> list[str]:
    out = []
    lo, hi = model.bounds()
    height = float(hi[1] - lo[1]) or 1.0
    size = float(np.max(hi - lo)) or 1.0
    paths = [(k, np.asarray(v, np.float64)) for k, v in model.paths.items() if AIR_PATHS.search(k) and len(v) >= 2]
    spinners = []
    for p in model.parts:
        ax = spin_axis(p)
        if ax is None or not p.geo.tris:
            continue
        kind, d, sz = _shape(p)
        spinners.append((p, ax, kind, d))
        if kind == "disc" and (DISC_WORDS.search(p.name) or p.kind == "wheel") and abs(float(d @ ax)) < 0.8:
            out.append(f"{p.name}: a disc that spins about {_ax(ax)} but faces {_ax(d)} (it would wobble edge-on)")
        if kind == "rod" and SHAFT_WORDS.search(p.name) and abs(float(d @ ax)) < 0.8:
            out.append(f"{p.name}: a shaft that spins about {_ax(ax)} but lies along {_ax(d)}")
        if kind == "disc" and paths and re.search(r"fan|blade|propeller|turbine|compressor|impeller|stage", p.name):
            c = (p.geo.bounds()[0] + p.geo.bounds()[1]) / 2
            rad = sz / 2
            for pname, pts in paths:
                for a, b in zip(pts[:-1], pts[1:]):
                    seg = b - a
                    ln = float(np.linalg.norm(seg))
                    if ln < 1e-6:
                        continue
                    u = float(np.clip((c - a) @ seg / ln**2, 0, 1))
                    if np.linalg.norm(a + seg * u - c) < 0.6 * rad and abs(float(seg / ln @ d)) < 0.7:
                        out.append(
                            f"{p.name}: its blades face {_ax(d)} but the {pname} flows {_ax(seg / ln)} through them"
                        )
                        break
    for i, (p, ax, _kind, _d) in enumerate(spinners):  # parts on one pivot line turn about one axis
        piv = np.asarray(p.pivot, np.float64)
        for q, ax2, _, _ in spinners[i + 1 :]:
            piv2 = np.asarray(q.pivot, np.float64)
            gap = piv2 - piv
            if np.linalg.norm(gap) < 0.02 * size or abs(float(ax @ ax2)) > 0.98:
                continue
            on_a = np.linalg.norm(gap - (gap @ ax) * ax) < 0.01 * size
            on_b = np.linalg.norm(gap - (gap @ ax2) * ax2) < 0.01 * size
            if on_a and on_b and _same_speed(p, q):
                out.append(f"{p.name} and {q.name}: on one shaft but they turn about different axes")
    floor = float(lo[1])
    info = assets.REGISTRY.get(name)
    rolls = (
        rests_on(name) in ("floor", "ground")
        and bool(info and ({"vehicle", "transport"} & set(info.tags)))
        or bool(re.search(r"cart|trolley|wagon|truck|bike|bicycle|tractor|car$|^car_|bus|train|skateboard", name))
    )
    for p in model.parts:
        if not p.geo.tris:
            continue
        plo, phi = p.geo.bounds()
        mid = (float(plo[1]) + float(phi[1])) / 2
        rel = (mid - floor) / height
        if (
            rolls
            and WHEEL_WORDS.search(p.name)
            and not NOT_GROUND_WHEEL.search(p.name)
            and p.kind != "blade"
            and not re.search(r"spoke|hub|rim|cap|well|arch|guard|fender|mud|nut|bolt|trim", p.name)
        ):
            for piece in components(p.geo):
                kind, d, _ = _shape_pts(piece)
                if kind == "disc" and abs(float(d[1])) > 0.5:
                    out.append(f"{p.name}: a wheel lying flat (its axle should be level)")
                    break
            key = p.name[: WHEEL_WORDS.search(p.name).start()]
            grp = [
                q
                for q in model.parts
                if WHEEL_WORDS.search(q.name) and q.name[: WHEEL_WORDS.search(q.name).start()] == key
            ] or [p]
            gb = min(float(q.geo.bounds()[0][1]) for q in grp)
            low = [c[c[:, 1] < gb + 0.02].mean(0) for q in grp for c in components(q.geo) if c[:, 1].min() < gb + 0.02]
            # each tyre's tread middle (its edge can overhang a rail; a pair's middle falls between the rails)
            under = [_top_hit(q.geo, float(x), float(z), gb + 0.03) for q in model.parts if all(q is not g for g in grp) and q.geo.tris for x, _, z in low]
            ground = max([floor] + [u for u in under if u is not None])  # a rail or a road under it is its ground
            if gb - ground < 0.25 * height and gb - ground > max(0.03, 0.02 * height):
                out.append(f"{p.name}: a wheel {gb - ground:.2f} m above the ground (wheels touch it)")
        stem = p.name.rsplit("_", 1)[0] if "_" in p.name else ""  # a house_roof sits on top of the house, not of
        if LOW_WORDS.search(stem) or HIGH_WORDS.search(stem):  # its storm (base_bolts sit on TOP of the base)
            stem = ""
        own = [q.geo.bounds() for q in model.parts if stem and q.name.startswith(stem) and q.geo.tris]
        if len(own) >= 2:
            olo, ohi = min(float(b[0][1]) for b in own), max(float(b[1][1]) for b in own)
            rel = (mid - olo) / max(ohi - olo, 1e-6)
        if LOW_WORDS.search(p.name) and rel > 0.6 and height > 0.05:
            out.append(f"{p.name}: should be at the bottom but sits at {rel:.0%} of the height (upside down?)")
        if HIGH_WORDS.search(p.name) and rel < 0.4 and height > 0.05:
            out.append(f"{p.name}: should be at the top but sits at {rel:.0%} of the height (upside down?)")
    out += _pistons_in_liners(model)
    return out


def _same_speed(p, q) -> bool:
    sp = lambda x: next((float(m.get("speed", 1.0)) for m in _motions(x) if m.get("type") == "spin"), None)  # noqa: E731
    a, b = sp(p), sp(q)
    return a is not None and b is not None and abs(a - b) < 1e-6


def _ax(v) -> str:
    v = np.asarray(v, np.float64)
    k = int(np.argmax(np.abs(v)))
    return ("-" if v[k] < 0 else "") + "xyz"[k] if abs(v[k]) > 0.9 else "(" + ", ".join(f"{x:.1f}" for x in v) + ")"


def _pistons_in_liners(model) -> list[str]:
    """A part that slides (a piston, a plunger) inside a cylinder/liner stays inside it over a whole cycle."""
    out = []
    liners = [p for p in model.parts if LINER_WORDS.search(p.name) and p.geo.tris]
    if not liners:
        return out
    for p in model.parts:
        mos = [m for m in _motions(p) if m.get("type") in ("slide", "pump")]
        if not mos or not re.search(r"piston|plunger", p.name) or "rod" in p.name:
            continue  # (a piston ROD leaves its cylinder through the back cover: it is meant to)
        lo0, hi0 = p.geo.bounds()
        c0 = (lo0 + hi0) / 2
        host = None
        for q in liners:
            qlo, qhi = q.geo.bounds()
            g = (qhi - qlo) * 0.08
            if np.all(c0 >= qlo - g) and np.all(c0 <= qhi + g):
                host = q
                break
        if host is None:
            continue
        qlo, qhi = host.geo.bounds()
        g = (qhi - qlo) * 0.15 + 0.01
        for th in np.linspace(0, 2 * math.pi, 9):
            st = {
                "spin_on": True,
                "spin": th,
                "lift": 0.5,
                "open": 0.0,
                "opens": {},
                "fills": {},
                "fill": 1.0,
                "light": 1.0,
            }
            mm, _, _ = motion_mod.evaluate(p, st, 1.0, mos[0])
            if mm is None:
                continue
            c = (mm @ np.append(c0, 1.0))[:3]
            if np.any(c < qlo - g) or np.any(c > qhi + g):
                out.append(f"{p.name}: slides out of its {host.name}")
                break
    return out


# ------------------------------------------------------------------ housings
def housing(model, name: str, tags) -> list[str]:
    """Machines that have a casing in real life: their moving works sit inside a shell part (cut open, not missing)."""
    tags = set(tags or [])
    if name in OPEN or not ({"machine", "appliance"} & tags) or {"kit", "symbol", "imported", "set"} & tags:
        return []
    if assets.ORGANIC & tags:  # a bee's wings, a flower in the wind: living things move in the open
        return []
    movers = [
        p
        for p in model.parts
        if _motions(p)
        and p.kind != "detail"  # collars and bolts ride on their part: the part itself is judged
        and not any(m.get("type") in ("open", "pulse", "flicker", "lift", "zip") for m in _motions(p))  # (a ram rises out)
        and not p.name.startswith(CONTROLS)  # the handle you work it with is outside by design
    ]
    shells = [p for p in model.parts if p.shell]
    drawn = [p for p in model.parts if p.geo.tris]
    def same(ms):  # (the build may nudge one part's pivot a little: it still rocks with the rest)
        return [{k: v for k, v in m.items() if k != "pivot"} for m in ms]

    whole = [m for p in shells for m in same(_motions(p))]
    whole += [m for m in (same(_motions(drawn[0])) if drawn else []) if all(m in same(_motions(q)) for q in drawn)]
    movers = [p for p in movers if not all(m in whole for m in same(_motions(p)))]  # (a boat rocking as one: not works)
    if len(movers) < 2:
        return []
    if not shells:
        return [f"{len(movers)} moving parts but no casing (shell) around them"]
    slo = np.min([s.geo.bounds()[0] for s in shells], 0)
    shi = np.max([s.geo.bounds()[1] for s in shells], 0)
    g = (shi - slo) * 0.05
    inside = sum(
        1
        for p in movers
        if np.all((p.geo.bounds()[0] + p.geo.bounds()[1]) / 2 >= slo - g)
        and np.all((p.geo.bounds()[0] + p.geo.bounds()[1]) / 2 <= shi + g)
    )
    if inside < 0.6 * len(movers):
        return [f"only {inside} of {len(movers)} moving parts are inside the casing"]
    return []


# ------------------------------------------------------------------ mesh
def mesh_problems(model, name: str = "") -> list[str]:
    out = []
    for p in model.parts:
        if not p.geo.tris:
            continue
        t = p.geo.pos.reshape(-1, 3, 3).astype(np.float64)
        cr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        area = np.linalg.norm(cr, axis=1) / 2
        ext = float(np.max(p.geo.bounds()[1] - p.geo.bounds()[0])) or 1.0
        bad = float(np.mean(area < (ext * 1e-4) ** 2))
        if bad > 0.02:
            out.append(f"{p.name}: {bad:.0%} of its triangles have no area")
        seg = int(getattr(p.geo, "seg", 0) or 0)
        if seg >= 8 and seg < round_seg(p.geo.seg_r, 8):
            out.append(f"{p.name}: only {seg} sides for a {p.geo.seg_r:.2f} m round part")
        if p.geo.closed() and p.geo.nrm is None:
            vol = float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum()) / 6
            if vol < -1e-9 * ext**3:
                out.append(f"{p.name}: its faces point inward (dark, inside-out)")
    out += interpenetration(model)
    return out


FLOAT_OK = {"micro", "sky", "symbol", "particles", "weather"}  # things that really hang in the air or in a cell


def loose_parts(model, tags) -> list[str]:
    """Part groups that touch nothing (a rotor with no mast, skids with no struts, leaves above a pot): every piece of
    an object must be held by another piece or stand on the floor. Cells, clouds and symbols are exempt."""
    from . import sense  # noqa: PLC0415

    if FLOAT_OK & set(tags or []):
        return []
    return [f"{g} touches nothing (add the bracket, mast or strut that holds it)" for g in sense.floating_parts(model)]


CONTAINER_WORDS = M_CONTAINER_WORDS  # (mesh.py: shared with the stand-in rule in imported.py)


def _top_hit(geo, x: float, z: float, below: float | None = None) -> float | None:
    """Height of the highest surface of a mesh straight above/below the point (x, z) (only those under `below`)."""
    t = geo.pos.reshape(-1, 3, 3).astype(np.float64)
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    ok = np.abs(d) > 1e-12
    d = np.where(ok, d, 1.0)
    l1 = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / d
    l2 = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / d
    l3 = 1 - l1 - l2
    inside = ok & (l1 >= -1e-9) & (l2 >= -1e-9) & (l3 >= -1e-9)
    y = l1 * a[:, 1] + l2 * b[:, 1] + l3 * c[:, 1]
    if below is not None:
        inside &= y <= below
    if not inside.any():
        return None
    return float(y[inside].max())


ITEM_WORDS = re.compile(r"^(apples?|oranges?|fruits?|milk|cheese|bottles?|vegetables|ice|eggs?|bread|jars?|cans?)$")


def resting_problems(model) -> list[str]:
    """Food and things on a shelf rest ON it: no gap under them (never a centimetre above the shelf)."""
    out = []
    for k, p in enumerate(model.parts):
        if not ITEM_WORDS.match(p.name) or p.motion:
            continue
        for piece in components(p.geo):
            lo, hi = piece.min(0), piece.max(0)
            x, z = float(lo[0] + hi[0]) / 2, float(lo[2] + hi[2]) / 2
            tops = [_top_hit(q.geo, x, z, below=float(lo[1]) + 0.005) for j, q in enumerate(model.parts) if j != k]
            tops = [t for t in tops if t is not None]
            if tops and float(lo[1]) - max(tops) > 0.004:  # (nothing under it: the object itself, grounded)
                gap = float(lo[1]) - max(tops)
                out.append(f"{p.name} floats {gap * 100:.1f} cm above what holds it")
                break
    return out


def open_top(model, name: str) -> list[str]:
    """A container (bucket, tub, bowl, cup…) must be OPEN: looking down into its middle you see its floor, not a lid
    flush with the rim (a solid block reads as a stool, not a bucket)."""
    if not CONTAINER_WORDS.search(name):
        return []
    walls = [p for p in model.parts if p.kind != "liquid" and p.material != "water" and p.geo.tris]
    if not walls:
        return []
    big = [p for p in walls if CONTAINER_WORDS.search(p.name)] or [
        max(walls, key=lambda p: float(np.prod(np.maximum(p.geo.bounds()[1] - p.geo.bounds()[0], 1e-3))))
    ]
    out = []
    for p in big:
        lo, hi = p.geo.bounds()
        h = float(hi[1] - lo[1])
        y = _top_hit(p.geo, float(lo[0] + hi[0]) / 2, float(lo[2] + hi[2]) / 2)
        if h > 0 and y is not None and y > hi[1] - 0.12 * h:
            out.append(f"{p.name}: a container that is closed at the top (no opening to look into)")
    return out


ALLOWED_OVERLAP = re.compile(
    r"shaft|axle|rod|pin|bolt|hub|bearing|rope|cable|belt|chain|spring|hose|pipe|wire|"
    r"spindle|crank|cam|seal|gasket|ring|liner|bore|plug|nozzle|valve|stem|coil|"
    r"magnet|core|winding|filament|wick|axis"
)


def buried(model) -> list[tuple[int, int]]:
    """(moving part, solid part) pairs where a moving solid sits inside a solid block (not a shaft in its hub, not in
    a casing): the moving part can never be seen, even in a cutaway (the cut opens shells only)."""
    from scipy.spatial import ConvexHull, Delaunay  # noqa: PLC0415

    out = []
    parts = model.parts
    solid = [
        k
        for k, p in enumerate(parts)
        if p.geo.tris
        and not p.shell
        and p.opacity > 0.6
        and p.kind not in ("liquid", "flame", "chamber", "light", "beam", "glow", "heater")
    ]
    hulls = {}
    for k in solid:
        p = parts[k]
        if not _motions(p) or ALLOWED_OVERLAP.search(p.name):
            continue
        ppts = p.geo.pos.astype(np.float64)
        plo, phi = ppts.min(0), ppts.max(0)
        for j in solid:
            q = parts[j]
            if j == k or q.name == p.name or ALLOWED_OVERLAP.search(q.name) or _motions(q) == _motions(p):
                continue
            qlo, qhi = q.geo.bounds()
            if np.any(phi < qlo) or np.any(plo > qhi) or not q.geo.closed() or q.hollow > 0:
                continue
            if float(np.prod(qhi - qlo)) < float(np.prod(phi - plo)) * 1.2:
                continue
            if j not in hulls:
                try:
                    qpts = np.unique(np.round(q.geo.pos.astype(np.float64), 5), axis=0)
                    hull = ConvexHull(qpts)
                    t = q.geo.pos.reshape(-1, 3, 3).astype(np.float64)
                    vol = abs(float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum()) / 6)
                    c = qpts.mean(0)  # not one solid block (rails, frames, merged pieces): can't bury anything
                    hulls[j] = Delaunay(c + (qpts - c) * 0.9) if vol >= 0.6 * hull.volume else None
                except Exception:  # noqa: BLE001  (flat or degenerate: can't hold anything)
                    hulls[j] = None
            if hulls[j] is None:
                continue
            sample = ppts[:: max(1, len(ppts) // 300)]
            if float(np.mean(hulls[j].find_simplex(sample) >= 0)) > 0.9:
                out.append((k, j))
                break
    return out


def interpenetration(model) -> list[str]:
    """A moving solid part buried inside a different solid part (not a shaft in its hub, not inside a casing)."""
    return [f"{model.parts[k].name}: moves but is buried inside {model.parts[j].name}" for k, j in buried(model)]


def open_buried(model) -> list[str]:
    """(Build fix) a solid block that holds moving works (a microwave cavity, a washer tub) becomes a shell: a cutaway
    opens it and the works show, instead of turning forever out of sight."""
    names = []
    for _, j in buried(model):
        q = model.parts[j]
        if not q.shell:
            q.shell = True
            names.append(q.name)
    return names


def ground(model, name: str) -> float:
    """(Build fix) a thing that stands on a floor, counter or table touches it: lift or lower the whole model so its
    lowest point is y = 0 (parts, pivots, anchors and paths together). Returns the shift (m)."""
    from .mesh import Geo, shift_motion  # noqa: PLC0415

    if rests_on(name) not in ("floor", "counter", "table"):
        return 0.0
    lo, hi = model.bounds()
    dy = -float(lo[1])
    if abs(dy) <= 1e-4:  # zero gap: it stands ON the floor, neither above it nor sunk in
        return 0.0
    v = np.array([0.0, dy, 0.0], np.float32)
    for p in model.parts:
        p.geo = Geo(p.geo.pos + v, p.geo.nrm, p.geo.seg, p.geo.seg_r)
        p.pivot = tuple(float(a + b) for a, b in zip(p.pivot, v))
        shift_motion(p, v)
        p.boxes = [(np.asarray(b0) + v, np.asarray(b1) + v) for b0, b1 in p.boxes] if p.boxes else p.boxes
    model.anchors = {
        k: (a[0], a[1] + dy, a[2]) if isinstance(a, (tuple, list)) and len(a) == 3 else a
        for k, a in model.anchors.items()
    }
    model.paths = {k: [(q[0], q[1] + dy, q[2]) for q in pts] for k, pts in model.paths.items()}
    return dy


# ------------------------------------------------------------------ placement + real size
def rests_on(name: str) -> str:
    """What the object rests on: floor (default), counter, table, wall, ceiling, object (mounted), water, air."""
    name = assets.resolve(name) if name not in assets.REGISTRY else name
    info = assets.REGISTRY.get(name)
    tags = set(info.tags) if info else set()
    if name in RESTS:
        return RESTS[name]
    p = assets.placement(name)
    if p != "floor":
        return p
    if {"terrain"} & tags:
        return "ground"
    if {"sky", "space"} & tags or name in (
        "cloud",
        "sun",
        "moon",
        "methane",
        "bird",
        "airplane",
        "satellite",
        "planet",
        "star",
    ):
        return "air"
    if {"micro", "body", "symbol"} & tags:
        return "air"
    if name in ("sea_surface", "boat", "ship", "reed_boat", "submarine", "fish", "buoy"):
        return "water"
    return "floor"


def _sizes() -> dict:
    cache = globals().setdefault("_SIZES", {})
    if not cache and REAL_SIZES.exists():
        cache.update(json.loads(REAL_SIZES.read_text(encoding="utf-8")))
    return cache


def real_size(name: str) -> float | None:
    """The real size (largest side, metres) the object is meant to have: REAL_SIZE (things drawn far from life
    size), else the library table (real_sizes.json, one entry per object), else a recipe's blueprint."""
    name = assets.resolve(name) if name not in assets.REGISTRY else name
    if name in assets.REAL_SIZE:
        return float(assets.REAL_SIZE[name])
    if name in _sizes():
        return float(_sizes()[name])
    info = assets.REGISTRY.get(name)
    if info is not None and getattr(info.fn, "real_m", None):  # a model from a downloaded pack (manifest.json)
        return float(info.fn.real_m)
    bp = getattr(info.fn, "recipe", {}).get("blueprint") if info else None
    if isinstance(bp, dict) and isinstance(bp.get("size_m"), (list, tuple)) and bp["size_m"]:
        try:
            return float(max(bp["size_m"]))
        except (TypeError, ValueError):
            return None
    return None


def placement_problems(model, name: str) -> list[str]:
    where = rests_on(name)
    if where in ("air", "water", "wall", "ceiling", "object"):
        return []
    lo, hi = model.bounds()
    tol = max(0.03, 0.02 * float(hi[1] - lo[1]))
    if where == "ground":
        return [f"floats {float(lo[1]):.2f} m above the ground"] if float(lo[1]) > tol else []
    if float(lo[1]) > tol:
        return [f"floats {float(lo[1]):.2f} m above what it stands on"]
    if float(lo[1]) < -tol:
        return [f"sinks {-float(lo[1]):.2f} m into what it stands on"]
    return []


def size_problems(model, name: str) -> list[str]:
    want = real_size(name)
    if want is None:
        return ["no real size declared (real_sizes.json)"]
    lo, hi = model.bounds()
    got = float(np.max(hi - lo))
    if name in assets.REAL_SIZE:  # drawn at another size on purpose; the world scales it (plan.validate)
        return []
    if got > want * 1.6 or got < want / 1.6:
        return [f"built {got:.2f} m but the real thing is {want:.2f} m"]
    return []


def group(model, name: str) -> list[int]:
    """A part and its own pieces: 'magnetron' → magnetron, magnetron_fins, magnetron_antenna (and piston1..4)."""
    return [
        k
        for k, p in enumerate(model.parts)
        if p.name == name
        or p.name.startswith(name + "_")
        or (p.name.startswith(name) and p.name[len(name) :].isdigit())
    ]


def plain_part(model, name: str) -> bool:
    """True when a part is ONE plain lump (a box, a can, a ball, maybe with a stick on it): nobody can tell what it
    is. Judged on the part and its own pieces; pieces hidden inside the main one don't count. Water, glass, rods
    (shafts, ropes) and plates (doors, panels) are recognizable in their machine, so they are never plain."""
    from scipy.spatial import ConvexHull  # noqa: PLC0415

    ks = group(model, name)
    if not ks or any(
        p.kind == "liquid" or p.opacity < 0.6 or p.material == "glass" for p in (model.parts[k] for k in ks)
    ):
        return False
    solid = [k for k in ks if not model.parts[k].shell] or ks  # a cutaway opens the shell: judge what is inside
    pieces = sorted((c for k in solid for c in components(model.parts[k].geo)), key=len, reverse=True)
    if not pieces:
        return False
    lo, hi = pieces[0].min(0), pieces[0].max(0)
    grow = (hi - lo) * 0.15
    pieces = [pieces[0]] + [c for c in pieces[1:] if np.mean(np.all((c >= lo - grow) & (c <= hi + grow), 1)) < 0.8]
    if len(pieces) > 2:
        return False
    pts = np.concatenate(pieces)
    if _shape_pts(pts)[0] != "blob":
        return False
    t = pts.reshape(-1, 3, 3).astype(np.float64)
    vol = abs(float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum()) / 6.0)
    try:
        hull = ConvexHull(pts.astype(np.float64)).volume
    except Exception:  # noqa: BLE001  (flat: a plate)
        return False
    return hull > 0 and vol / hull > 0.8


def _shell_box(model, name: str):
    """(part indices, part box, shell box) or None when the part or the machine's shell is missing."""
    from .scene import World  # noqa: PLC0415

    ks = World.part_names(model, name)
    shells = [p.geo.bounds() for p in model.parts if p.shell and p.geo.tris]
    if not ks or not shells:
        return None
    lo = np.min([model.parts[k].geo.bounds()[0] for k in ks], 0)
    hi = np.max([model.parts[k].geo.bounds()[1] for k in ks], 0)
    return ks, (lo, hi), (np.min([b[0] for b in shells], 0), np.max([b[1] for b in shells], 0))


def outside_part(model, name: str) -> bool:
    """A part seen from outside: a piece of the shell itself (fins on the case) or one sticking out of it (a
    shaft): the casing stays closed when the camera films it."""
    got = _shell_box(model, name)
    if got is None:
        return False
    ks, (lo, hi), (slo, shi) = got
    out = np.maximum(slo - lo, 0) + np.maximum(hi - shi, 0)
    names = {model.parts[k].name for k in ks}
    held = any(q.shell and q.name not in names and np.all(lo >= q.geo.bounds()[0] - 1e-3)
               and np.all(hi <= q.geo.bounds()[1] + 1e-3) for q in model.parts if q.geo.tris)  # fmt: skip
    if held:  # an inner case (the gearbox inside the nacelle): the outer casing opens to show it
        return False
    return any(model.parts[k].shell for k in ks) or bool(np.any(out > 0.15 * np.maximum(hi - lo, 1e-6)))


def inner_part(model, name: str) -> bool:
    """Is this part inside its machine's shell (seen only when it is cut open)? Not a wall of the shell itself,
    not a handle on its face, not a shaft sticking out of the case."""
    got = _shell_box(model, name)
    if got is None or outside_part(model, name):
        return False
    _, (lo, hi), (slo, shi) = got
    c, pad = (lo + hi) / 2, (shi - slo) * 0.05  # inside the casing, not a handle on its face
    roofed = any(  # a casing above it: a lake between hills or a pylon on a bank is open to the sky, not inside
        b[0][0] <= c[0] <= b[1][0] and b[0][2] <= c[2] <= b[1][2] and b[1][1] >= c[1]
        for b in (p.geo.bounds() for p in model.parts if p.shell and p.geo.tris)
    )
    return bool(roofed and np.all(c > slo + pad) and np.all(c < shi - pad))


def rod_part(model, name: str) -> bool:
    """A shaft, a rope, a rod: its biggest piece is long and thin, so cut in half it shows one round face."""
    ks = [k for k in group(model, name) if len(model.parts[k].geo.pos)]
    own = [k for k in ks if model.parts[k].name[len(name) :].isdigit() or model.parts[k].name == name]
    if not ks:
        return False  # (the part itself, not its bracket or antenna)
    big = max(own or ks, key=lambda k: float(np.ptp(model.parts[k].geo.pos, axis=0).max()))
    return _shape(model.parts[big])[0] == "rod"


def key_parts(model) -> list[str]:
    """The parts a video names and films up close: the key part and the tour (in working order)."""
    names = [getattr(model, "key", "")] + [t for t, _ in model.tour]
    return [n for n in dict.fromkeys(names) if n and group(model, n)]


def plate(model, name: str) -> bool:
    """A door or a panel: thin and flat. Plain, but recognizable in its machine (it never gets collars)."""
    ks = group(model, name)
    if not ks:
        return False
    lo, hi = model.parts[ks[0]].geo.bounds()
    e = np.sort(hi - lo)
    return bool(e[0] < 0.12 * e[1])


def lost_inside(model) -> list[str]:
    """A key part inside a casing that vanishes when the casing goes x-ray: the same colour as the casing, or pale
    and see-through (a toilet's white siphon in a white bowl, a steel drum in a steel washer)."""
    shells = [p for p in model.parts if p.shell and p.geo.tris]
    out = []
    for n in key_parts(model):
        ks = group(model, n)
        p = model.parts[ks[0]]
        if p.shell or p.emissive > 0.3 or p.kind == "liquid":
            continue
        lo, hi = p.geo.bounds()
        c = (lo + hi) / 2
        rgb = np.asarray(_rgb(p.color))
        if any(q.kind == "liquid" and np.all(q.geo.bounds()[0] >= lo) and np.all(q.geo.bounds()[1] <= hi) for q in model.parts):
            continue  # a glass tank: the water in it is what reads
        for s in shells:
            slo, shi = s.geo.bounds()
            if s in [model.parts[k] for k in ks] or not (np.all(c >= slo) and np.all(c <= shi)):
                continue
            pale = p.opacity < 0.6 and float(rgb @ [0.3, 0.59, 0.11]) > 0.7
            if float(np.linalg.norm(_lab(rgb) - _lab(_rgb(s.color)))) < 18.0 or pale:  # (as an eye sees colour: an
                # ear's pale pink cochlea in its beige skull, brown roots in brown soil passed a plain RGB distance)
                out.append(f"'{n}' ({p.color}) is lost inside '{s.name}' ({s.color}) in a cutaway: give it a contrasting colour")
                break
    return out


def plain_key_parts(model) -> list[str]:
    return [
        f"key part '{n}' is one plain shape: build it from kit pieces"
        for n in key_parts(model)
        if plain_part(model, n) and not plate(model, n) and not all(model.parts[k].shell for k in group(model, n))
    ]  # (a casing is a smooth skin: a fairing, a tank)


def detail_plain(model) -> list[str]:
    """Every plain key part gets low poly detail, so it reads as a made part and not a grey lump: a collar at each
    end of its long axis (round on round parts) and four bolts on one collar. They move with the part."""
    from . import mesh as M  # noqa: PLC0415

    done = []
    for name in key_parts(model):
        if not plain_part(model, name) or plate(model, name):
            continue
        if all(model.parts[k].shell for k in group(model, name)):
            continue  # a casing is a smooth skin (collars stuck out of a rocket's fairing and interstage)
        part = model.parts[group(model, name)[0]]
        lo, hi = part.geo.bounds()
        c, d = (lo + hi) / 2, np.maximum(hi - lo, 1e-4)
        q = (part.geo.pos - c) / (d / 2)

        def round_about(a):  # no vertex in the corners of the cross-section: the part is round about axis a
            u, v = [i for i in range(3) if i != a]
            return float(np.max(q[:, u] ** 2 + q[:, v] ** 2)) < 1.5

        rounds = [a for a in range(3) if round_about(a)]
        ax = max(rounds, key=lambda a: d[a]) if rounds else int(np.argmax(d))  # a can stands on its round axis
        u, v = [i for i in range(3) if i != ax]
        rnd = bool(rounds)
        rot = [(0, 0, 90), (0, 0, 0), (90, 0, 0)][ax]  # y-up shapes turned onto the long axis
        cl = d[ax] * 0.09
        dark = "#{:02x}{:02x}{:02x}".format(*[int(x * 255 * 0.7) for x in _rgb(part.color)])
        for sgn in (-1, 1):
            at = c.copy()
            at[ax] += sgn * (d[ax] / 2 - cl * 1.2)  # a little in from the end: no face flush with the part's end
            if rnd:
                g = M.xf(M.cylinder(max(d[u], d[v]) * 0.68, cl, 14, base=False), tuple(at), rot)
            else:
                size = d * 1.36
                size[ax] = cl
                g = M.xf(M.box(*size), tuple(at))
            model.parts.append(_detail(part, f"{name}_collar", g, dark))
        r = min(d[u], d[v]) * 0.07
        for su, sv in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            at = c.copy()
            at[ax] += d[ax] / 2 + r * 0.4
            at[u] += su * d[u] * 0.32
            at[v] += sv * d[v] * 0.32
            model.parts.append(_detail(part, f"{name}_bolts", M.xf(M.box(r * 2, r * 2, r * 2), tuple(at)), "#c3c9ce"))
        done.append(name)
    return done


def _lab(rgb) -> np.ndarray:
    """CIE L*a*b* of an sRGB colour (0..1): distances in it match how different two colours look."""
    c = np.asarray(rgb, np.float64)
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]) @ c
    f = xyz / [0.9505, 1.0, 1.089]
    f = np.where(f > 0.008856, np.cbrt(f), 7.787 * f + 16 / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


def _rgb(color: str) -> tuple:
    h = str(color).lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)) if len(h) == 6 else (0.6, 0.6, 0.6)


def _detail(part, name: str, g, color: str):
    from .mesh import Part  # noqa: PLC0415

    return Part(name, g, color, pivot=part.pivot, axis=part.axis, motion=part.motion, material="metal", kind="detail")


# ------------------------------------------------------------------ all together
def check(name: str, model=None) -> list[str]:
    """Every rule for one library object: [] = fine."""
    name = assets.resolve(name) if name not in assets.REGISTRY else name
    info = assets.REGISTRY[name]
    model = model if model is not None else assets.build(name)
    from . import builder  # noqa: PLC0415

    out = [f"recipe: {x}" for x in builder.DROPPED.get(name, [])]
    out += [f"orientation: {x}" for x in orientation(model, name)]
    out += [f"housing: {x}" for x in housing(model, name, info.tags)]
    out += [f"shape: {x}" for x in open_top(model, name)]
    out += [f"floats: {x}" for x in loose_parts(model, info.tags)]
    out += [f"mesh: {x}" for x in mesh_problems(model, name)]
    out += [f"placement: {x}" for x in placement_problems(model, name)]
    out += [f"size: {x}" for x in size_problems(model, name)]
    out += [f"plain: {x}" for x in plain_key_parts(model)] if not assets.ORGANIC & set(info.tags) else []
    out += [f"floats: {x}" for x in resting_problems(model)]
    out += [f"contrast: {x}" for x in lost_inside(model)]
    return out
