"""One continuous 3D world, evaluated at any time T: objects, animations, particles, labels, camera.

Everything is a pure function of time, so any scene can be rendered on its own (resume after a
disconnect, or re-render one fixed scene) and the camera still flies in from where the previous
scene ended.
"""

from __future__ import annotations

import hashlib
import json
import math
import zlib
from dataclasses import dataclass, field

import numpy as np

from ..captions import zone
from . import assets, motion, quality
from . import mesh as M
from . import plan as P
from .gl import Draw, Frame, Label, hex_rgb, project_points
from .mesh import rot_matrix, section

NO_SHADOW = {"wall", "tool_wall", "city_block"}
FLOORS = {
    "pad",
    "ground_plate",
    "ground",
    "rail",
    "fence",
    "railing",
    "pipe_stand",
    "slab",
    "floor_tiles",
    "planks",
    "street_road",
    "turntable",
}  # never "in front of" the subject: they are under it  # a room's walls don't throw big shadows over the machine
SHINE = {"metal": 0.85, "paint": 0.55, "glass": 0.9, "plastic": 0.3, "water": 0.7, "rubber": 0.05, "ceramic": 0.45}

OWN_LOOK = ("waves", "arc", "heat", "light")  # flow effects drawn without arrows (air and water keep them)
SAFE_TOP, SAFE_BOTTOM = 0.15, 0.20  # keep the top 15 % for keywords and the bottom 20 % clear for app buttons
LABEL_MARGIN = 0.12  # labels stay 12 % away from every edge of the frame
CARD_SECONDS = 3.0  # a stat or date card stays this long (the captions hide under it)
ESTABLISH = 1.5  # the first shot of a machine shows it whole and closed this long before it is cut or x-rayed
BIG_HIT = {"snap": 0.25, "clamp": 0.0, "shake": 0.0}  # big moments: seconds from the event start to the hit
FLOORS_FLAT = {
    "pad",
    "slab",
    "ground",
    "terrain",
    "ground_plate",
    "floor_tiles",
    "planks",
    "street_road",
    "rug",
    "bath_mat",
    "grass_patch",
}  # flat floor pieces: never in front of anything, never left out
ENV_DIM = 0.8  # light looks: set dressing 20 % darker (and a little greyer) than its own colour: the subject pops
MIN_TURN = 1.0  # every shot turns at least this many degrees a second: never a still picture for 3 s


def safe_band(size, w: float, h: float) -> tuple[float, float]:
    """(top, bottom) margins of the frame a subject w wide and h tall may use. A tall thin subject (a rocket, a
    tower) in a wide 16:9 frame (no app buttons there) uses nearly the full height, so it fills the picture."""
    if size[0] > size[1] and h > 1.6 * max(w, 1e-6):
        return 0.05, 0.06
    return SAFE_TOP, SAFE_BOTTOM


def label_floor(W: int, H: int) -> float:
    """Pixels at the bottom a label must stay above: the narration caption band (captions.ZONES) and the app
    buttons under it."""
    return H - zone((W, H), "subtitle")[0]


FILL = 0.78  # how big the subject is (1 = as big as allowed): see W_DIV / H_DIV
W_DIV = 0.68 / FILL  # a normal shot: the subject's box is 68 % of the frame width (the rule: 60-75 %)
H_DIV = 0.92 / FILL  # …but never more than 92 % of the safe height (captions on top, app buttons below)
FILL_MOVES = {"close_up": 1.0, "fly_over": 0.7, "pull_out": 0.78, "top_down": 0.8, "hero": 0.95, "macro": 1.0}
END_OVERVIEW = 3.6  # explainers end on an overview of the whole system, then fly back to the first shot (loop)


def cap_color(rgb) -> tuple:
    """The colour of a cut face: a darker, slightly richer version of the part's own colour (Part 15). A cut never
    shows a foreign colour (it was pink, then red): a white casing shows a grey cut, a red block a dark red one."""
    r, g, b = (float(x) for x in rgb[:3])
    m = (r + g + b) / 3
    return tuple(max(0.035, min(1.0, (c + (c - m) * 0.25) * 0.5)) for c in (r, g, b))


HERO_FLOORS = {"floor_tiles", "planks", "slab", "pad", "turntable", "ground", "ground_plate", "terrain"}
CALM_FLIGHT = 1.8  # seconds: explainers fly smoothly from shot to shot (stories cut faster)
FINISH_IN_SHOT = {
    "open",
    "close",
    "lift",
    "fill",
    "drain",
    "appear",
    "drop",
    "grow",
    "show_part",
    "hide_part",
    "light_on",
    "light_off",
    "cutaway",
}
PERSIST = {
    "snap",
    "appear",
    "disappear",
    "grow",
    "move",
    "spin",
    "fill",
    "drain",
    "light_on",
    "light_off",
    "float",
    "drop",
    "show_part",
    "hide_part",
    "lift",
    "open",
    "close",
}
DEFAULT_DUR = {
    "snap": 0.6,
    "clamp": 0.4,
    "drop": 0.6,
    "appear": 0.45,
    "disappear": 0.4,
    "grow": 1.2,
    "fill": 1.6,
    "drain": 1.6,
    "light_on": 0.6,
    "light_off": 0.5,
    "shake": 0.7,
    "cutaway": 1.4,
    "xray": 0.6,
    "show_part": 0.5,
    "hide_part": 0.4,
    "lift": 2.6,
    "open": 0.8,
    "close": 0.7,
}
STAGGER = {"appear": 0.16, "disappear": 0.12, "light_on": 0.28, "grow": 0.1, "light_off": 0.15, "show_part": 0.1}
FLOW_COLORS = {
    "flow": (0.42, 0.29, 0.17),
    "bubbles": (0.82, 0.94, 1.0),
    "smoke": (0.72, 0.76, 0.8),
    "sparks": (1.0, 0.85, 0.35),
}


FADE_OUT = 0.4  # seconds a glow or alarm takes to fade away after its shot
SPIN_UP = 0.6  # seconds a machine takes to reach full speed: it has weight
LEAN_K, LEAN_MAX, LEAN_WINDOW = 0.5, 3.5, 2.0  # degrees per m/s² of push, at most; seconds a push is felt
READABLE = 0.9  # turns a second of a machine's fastest part (12° a frame at 30 fps): the eye can follow it
XFADE = 0.45  # seconds of the crossfade into / out of the micro world (no dip to a colour, no flash)


def slow_pulse(t: float, hz: float) -> float:
    """0 → 1 → 0, smooth (a cosine), at most 2 times a second, starting from 0 (no jump when it begins)."""
    return 0.5 - 0.5 * math.cos(2 * math.pi * min(hz, 2.0) * max(t, 0.0))


def slowmo(t: float) -> float:
    """A big moment in slow motion: 40 % speed for its first second, easing back to real speed by 1.8 s."""
    if t < 1.0:
        return 0.4 * t
    if t < 1.8:
        return 0.4 + 0.4 * (t - 1.0) + 0.375 * (t - 1.0) ** 2
    return 0.96 + (t - 1.8)


def soft_ramp(t: float, T: float, end: float, rise: float = 0.4) -> float:
    """An effect fades in over `rise` seconds and out over FADE_OUT after its end."""
    k = ease(t / rise)
    if end != math.inf:
        k *= 1.0 - ease((T - end) / FADE_OUT)
    return k


def _snap_cut(n: np.ndarray, m0: np.ndarray) -> np.ndarray:
    """A cutaway's plane pulled toward the object's own x or z axis (whichever faces the camera most), smoothly:
    near an axis it is that axis, at 45° it stays diagonal, so an orbit eases from one clean section to the next."""
    s = np.zeros(3)
    for a in (m0[:3, 0], m0[:3, 2]):
        a = np.array([a[0], 0.0, a[2]], dtype=float)
        a /= max(float(np.linalg.norm(a)), 1e-6)
        d = float(np.dot(a, n))
        s += a * math.copysign(abs(d) ** 6, d)
    k = float(np.linalg.norm(s))
    return (s / k).astype(n.dtype) if k > 1e-6 else n


def arc_eye(e0, t0, e1, t1, w: float, lift: float = 0.08, clear: float = 0.0) -> np.ndarray:
    """The camera between two views, flown AROUND what it looks at: the direction from the look-at point turns
    (slerp) and the distance changes smoothly, so the lens never passes through the machine between them (a
    straight line from one side to the other went right through a generator). A small lift keeps it graceful."""
    e0, t0, e1, t1 = (np.asarray(v, np.float64) for v in (e0, t0, e1, t1))
    c = t0 + (t1 - t0) * w
    r0, r1 = e0 - t0, e1 - t1
    d0, d1 = float(np.linalg.norm(r0)), float(np.linalg.norm(r1))
    if d0 < 1e-6 or d1 < 1e-6:
        return e0 + (e1 - e0) * w
    u0, u1 = r0 / d0, r1 / d1
    dot = float(np.clip(np.dot(u0, u1), -1.0, 1.0))
    if dot < -0.97:  # straight opposite: go over the top, not through
        mid = np.array([0.0, 1.0, 0.0]) - u0 * u0[1]
        mid /= max(float(np.linalg.norm(mid)), 1e-6)
        u = _slerp(u0, mid, w * 2) if w < 0.5 else _slerp(mid, u1, w * 2 - 1)
    else:
        u = _slerp(u0, u1, w)
    d = d0 + (d1 - d0) * w
    # clear: from one close-up to another around the same machine, back off while swinging round (no lens skimming
    # the casing, a white panel filling the frame), more the further it turns
    turn = min(1.0, math.degrees(math.acos(dot)) / 90.0)
    d += max(0.0, clear - min(d0, d1)) * turn * math.sin(math.pi * w)
    return c + u * d + np.array([0.0, lift * d * math.sin(math.pi * w), 0.0])


def _slerp(a: np.ndarray, b: np.ndarray, w: float) -> np.ndarray:
    dot = float(np.clip(np.dot(a, b), -1.0, 1.0))
    om = math.acos(dot)
    if om < 1e-4:
        return a + (b - a) * w
    return (math.sin((1 - w) * om) * a + math.sin(w * om) * b) / math.sin(om)


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def smoother(x: float) -> float:
    """Quintic ease in/out: starts and stops even more gently (calm camera flights)."""
    x = min(1.0, max(0.0, x))
    return x * x * x * (x * (x * 6 - 15) + 10)


def ease_out(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def min_eye(lo, hi) -> float:
    """Lowest camera height: above the floor, but low enough to look a small thing (a key, a lock) in the eye."""
    return min(0.35, float(lo[1]) + 0.02 + 0.3 * float(np.max(np.asarray(hi) - np.asarray(lo))))


def spin_angle(t: float, w0: float, w1: float) -> float:
    """Angle (rad) t s after a machine's speed starts changing from w0 to w1 rad/s: it eases to the new speed over
    SPIN_UP s (it has weight), so it never jumps to full speed and a second 'spin' changes the speed (0 = spin down)
    instead of adding a second one."""
    return w1 * t + (w0 - w1) * SPIN_UP * (1 - math.exp(-t / SPIN_UP)) if t > 0 else 0.0


def spin_speed(t: float, w0: float, w1: float) -> float:
    return w1 + (w0 - w1) * math.exp(-max(t, 0.0) / SPIN_UP)


def readable_speed(speed: float, fastest: float) -> float:
    """Turns per second of a machine whose fastest part turns `fastest` times per machine turn: that part stays under
    READABLE turns a second (above it a part jumps 40° a frame and strobes); slower and faster still read as such."""
    cap = READABLE / max(fastest, 1e-3)
    return cap * math.tanh(speed / cap) if speed > 0 else 0.0


def settle(x: float) -> float:
    """0 → 1 with zero speed at both ends and a small follow-through (about 2 % past 1 near the end)."""
    x = min(1.0, max(0.0, x))
    return 1 + (1 - x) ** 2 * (5 * x * x - 1 - 2 * x)


def back_in(x: float, s: float = 1.2) -> float:
    """0 → 1, dipping a little below 0 first: anticipation (a wind-up before it goes)."""
    x = min(1.0, max(0.0, x))
    return x * x * ((s + 1) * x - s)


def slam(x: float) -> float:
    """1 → 0 for a closing door or lid: it speeds up as it swings shut, hits, bounces back a little and settles."""
    x = min(1.0, max(0.0, x))
    if x < 0.78:
        return 1.0 - (x / 0.78) ** 2
    q = (x - 0.78) / 0.22
    return 0.06 * math.sin(math.pi * q) * (1.0 - q)


def clash(a, b) -> bool:
    """Two colours of the same strong hue (a red heart on a red floor): the subject would melt into the set."""
    import colorsys  # noqa: PLC0415

    ha, la, sa = colorsys.rgb_to_hls(*a)
    hb, lb, sb = colorsys.rgb_to_hls(*b)
    d = min(abs(ha - hb), 1.0 - abs(ha - hb)) * 360.0
    if sa < 0.35 and sb < 0.35:  # plain colours: the same lightness melts too (a beige dishwasher in a beige kitchen)
        return abs(la - lb) < 0.15 and lb > 0.45
    return d < 35.0 and sa > 0.3 and sb > 0.3


def apart(c) -> tuple:
    """The same brightness with less colour, a touch darker: the set steps back (still the body's pink, the farm's
    green), the subject pops."""
    g = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
    dim = 0.9 if max(c) - min(c) > 0.25 else 0.7  # (a plain set steps clearly darker: lightness is all it has)
    return tuple(max(0.0, min(1.0, (g + (x - g) * 0.45) * dim)) for x in c)


def spring_kernel(tau: np.ndarray, hz: float, zeta: float) -> np.ndarray:
    """Impulse response of a damped spring (static gain 1): a body pushed by a force leans, overshoots and settles."""
    w = 2 * math.pi * hz
    wd = w * math.sqrt(1 - zeta * zeta)
    return np.exp(-zeta * w * tau) * np.sin(wd * tau) * (w * w / wd)


def pop(x: float) -> float:
    """0 → overshoot 1.12 → 1."""
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3 + 0.35 * math.sin(math.pi * x) * (1 - x)


def wheel_radius(part) -> float:
    """A wheel's radius across its axle: it rolls this far per radian, so it never skids along the road."""
    r = part.__dict__.get("_r")
    if r is None:
        lo, hi = part.geo.bounds()
        i = "xyz".index(part.axis) if part.axis in ("x", "y", "z") else 2
        r = part._r = max(0.02, max(float(hi[j] - lo[j]) for j in range(3) if j != i) / 2)
    return r


def _inside(geo, q) -> bool:
    """Is the point inside the closed mesh? (an odd number of surfaces straight above it)"""
    x, y, z = float(q[0]) + 1.3e-6, float(q[1]), float(q[2]) + 0.7e-6  # (off the shared edges)
    t = geo.pos.reshape(-1, 3, 3).astype(np.float64)
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    ok = np.abs(d) > 1e-15
    d = np.where(ok, d, 1.0)
    l1 = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / d
    l2 = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / d
    hit = ok & (l1 >= 0) & (l2 >= 0) & (1 - l1 - l2 >= 0) & (l1 * a[:, 1] + l2 * b[:, 1] + (1 - l1 - l2) * c[:, 1] > y)
    return bool(int(hit.sum()) % 2)


def _plain_shaft(part, mo) -> bool:
    """A long thin round part spinning about its own long axis (a drive shaft): its turning cannot be seen."""
    if not len(part.geo.pos):
        return False
    a = np.asarray({"x": (1, 0, 0), "z": (0, 0, 1)}.get(str(mo.get("axis", "y")), (0, 1, 0)), np.float64)
    d = part.geo.pos.astype(np.float64) - np.asarray(mo.get("pivot", part.pivot), np.float64)
    along = d @ a
    r = np.linalg.norm(d - along[:, None] * a, axis=1)
    return float(r.max()) < 0.25 * float(along.max() - along.min()) and float(np.median(r)) > 0.6 * float(r.max())


def _extent_along(part, m, n) -> tuple[float, float, float]:
    """(from, to) of a part's box along direction n in the world, and its biggest world size (m = its matrix)."""
    lo, hi = part.geo.bounds()
    c = np.array([[x, y, z, 1.0] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    w = (c @ np.asarray(m, np.float64).T)[:, :3]
    d = w @ np.asarray(n, np.float64)
    return float(d.min()), float(d.max()), float(np.max(w.max(0) - w.min(0)))


EFFECT_COLORS = {
    "waves": (1.0, 0.86, 0.35),
    "arc": (0.72, 0.86, 1.0),
    "heat": (1.0, 0.5, 0.18),
    "air": (0.86, 0.94, 1.0),
    "water": (0.3, 0.66, 0.98),
    "light": (1.0, 0.96, 0.78),
}


def _dir_along(path: np.ndarray, lengths: np.ndarray, s: float, total: float) -> np.ndarray:
    d = _along(path, lengths, min(total, s + 0.02 * total)) - _along(path, lengths, max(0.0, s - 0.02 * total))
    n = float(np.linalg.norm(d))
    return d / n if n > 1e-9 else np.array([0.0, 1.0, 0.0])


def _y_to(d: np.ndarray) -> np.ndarray:
    """A rotation that turns +y onto direction d (rings lie across the way the waves go)."""
    y = np.array([0.0, 1.0, 0.0])
    v, c = np.cross(y, d), float(np.dot(y, d))
    if c < -0.9999:
        return np.diag([1.0, -1.0, -1.0])
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx / (1.0 + c)


def _stages(model, ks: list) -> bool:
    """Parts with one name that turn about the line they stand on (compressor or turbine stages on a shaft), not
    side by side like four pistons."""
    mos = [model.parts[k].motion for k in ks]
    mo = mos[0][0] if isinstance(mos[0], list) and mos[0] else mos[0]
    if not isinstance(mo, dict) or mo.get("type") != "spin" or mo.get("axis") not in ("x", "y", "z"):
        return False
    c = np.array([np.mean(model.parts[k].geo.bounds(), 0) for k in ks])
    spread = c.max(0) - c.min(0)
    a = "xyz".index(mo["axis"])
    return bool(spread[a] > 2 * max(np.delete(spread, a).max(), 1e-6))


def _cap_layer(part, m, plane) -> int:
    """Cut faces of pieces that overlap (a coil through an iron core) lie in the same plane and fight (a moiré of
    dots): the smaller piece (by volume) is drawn on top. 0 = 1 m³ or more, up to 30 (about 2x smaller a step)."""
    lo, hi = part.geo.bounds()
    vol = float(np.prod(np.maximum(hi - lo, 1e-4))) * abs(float(np.linalg.det(np.asarray(m, np.float64)[:3, :3])))
    return int(np.clip(round(-3.0 * math.log10(max(vol, 1e-12))), 0, 30))


def word_norm(w: str) -> str:
    return "".join(ch for ch in str(w).lower() if ch.isalnum())


NO_VIS = (False, frozenset(), frozenset())  # nothing left out


@dataclass
class Inst:
    oid: str
    index: int
    asset: str
    model: object
    keys: list
    pos: np.ndarray
    rot: float
    scale: float
    area: str
    radius: float
    lo: np.ndarray
    hi: np.ndarray


@dataclass
class Event:
    do: str
    oid: str
    part: str
    start: float
    dur: float
    end: float  # effect ends (persistent states: inf)
    scene: int
    params: dict = field(default_factory=dict)


class World:
    def __init__(self, plan: dict, timeline: dict, size: tuple[int, int], lang: str = "en"):
        import copy  # noqa: PLC0415

        from . import (
            logic,  # noqa: PLC0415
            presets,  # noqa: PLC0415
        )

        plan = copy.deepcopy(plan)  # the world may add links (auto-connected pipes): never change the caller's plan
        self.plan, self.tl, self.size, self.lang = plan, timeline, size, lang
        self.city = None  # a whole city district around a street scene (world/city.py), built after the layout
        self.preset = presets.resolve(plan.get("preset")) or "studio"
        self.look = presets.PRESETS[self.preset]
        self.style = {**presets.style_of(self.preset), "fog": float(self.look.get("fog", 1.0))}
        self.fmt = str(plan.get("format") or "how_it_works")
        self.calm = self.fmt != "story"  # explainers + documentaries: slow eased moves, no fast shakes
        self.fov = 40.0 if size[0] < size[1] else 34.0
        self.models: dict = {}
        self.insts: list[Inst] = []
        self.groups: dict[str, list[Inst]] = {}
        self.obj = {o["id"]: o for o in plan["objects"]}
        self._areas()
        notes = logic.deep_enough(self)  # (before building: the water's depth is a parameter)
        self._build()
        self.notes = notes + logic.place_on_surfaces(self)  # a microwave on the counter, a ceiling fan on the ceiling
        self.notes += logic.ground_everything(self)  # nothing floats without support
        self.notes += logic.on_water(self)  # ice and boats on the water, fish in it
        self.notes += logic.separate(self)  # nothing cuts into anything else
        self.notes += logic.auto_connect(self)  # pipes/cables without ends get connected to the nearest ports
        self.notes += logic.build_connections(self)  # routed pipes, cables, chains between ports
        self._build_env()
        logic.on_floor(self)  # on the slab's top, not buried in it
        self._timing()
        self._events()
        self._add_env(logic.assemblies(self))  # complete machines (scraper rail, chain, motor)
        self.push = logic.push_links(self)  # blades push piles
        self.notes += logic.arrival_clamps(self)  # lights start when the flow arrives
        self.events.sort(key=lambda e: e.start)
        for evs in self.events_of.values():
            evs.sort(key=lambda e: e.start)
        self.open_max = self._door_room()
        self.ending = "overview" if (timeline.get("end") or {}).get("kind") == "overview" else "hold"
        self._focus = [self.focus_ids(i) for i in range(len(self.scenes))]
        self._looks = [self.look_of(i) for i in range(len(self.scenes))]
        self._cams = [self._cam_spec(i) for i in range(len(self.scenes))]
        for a, b in zip(self._cams, self._cams[1:]):  # subjects far apart (a battery 3 m from a small motor): a
            size = max(float(np.max(a["hi"] - a["lo"])), float(np.max(b["hi"] - b["lo"])))  # flight would show
            if float(np.linalg.norm(b["c"] - a["c"])) > 3.0 * size + 0.5:  # empty floor between them: cut
                b["cut"] = True
        city_area = next((a for a in self.plan["areas"] if a.get("setting") == "city" and not a.get("micro")), None)
        if city_area is not None:
            from . import city as city_mod  # noqa: PLC0415

            self.city = city_mod.City(self, city_area)
        self.notes += self._auto_frame()  # every shot: subject in the safe area, big enough, not hidden

    # ------------------------------------------------------------------ looks (per shot)
    def look_of(self, i: int) -> tuple[str, dict]:
        """(name, renderer style) of shot i; a set in the subject's own hue (a red heart in the red body world) goes
        greyer, so the subject pops."""
        name, style = self._look_base(i)
        subj = self._subject_rgb(i)
        out = dict(style)
        for k in ("floor", "background", "horizon", "ground_light", "base"):
            v = out.get(k)
            if isinstance(v, str) and v.startswith("#") and clash(hex_rgb(v), subj):
                out[k] = "#%02x%02x%02x" % tuple(int(round(255 * x)) for x in apart(hex_rgb(v)))
        return name, out

    def _subject_rgb(self, i: int) -> tuple:
        """The main colour of what shot i films (its big visible parts)."""
        cache = self.__dict__.setdefault("_subj_rgb", {})
        tgt = self._target(i)
        if tgt not in cache:
            parts = [p for p in self.groups[tgt][0].model.parts if p.opacity > 0.6 and not p.emissive and p.geo.tris]
            w = [float(np.prod(np.maximum(p.geo.bounds()[1] - p.geo.bounds()[0], 1e-4))) ** (2 / 3) for p in parts]
            cache[tgt] = tuple(np.average([hex_rgb(p.color) for p in parts], 0, w)) if parts else (0.5, 0.5, 0.5)
        return cache[tgt]

    def _look_base(self, i: int) -> tuple[str, dict]:
        """(name, renderer style) of shot i: the shot's own look, else hero → clean light studio, macro → dark with
        glow, a comparison table → light studio, an outdoor place → sunny sky; else the world preset's colours."""
        from . import presets  # noqa: PLC0415

        sc = self.scenes[i]["plan"]
        cam = sc["camera"]
        name = presets.look(sc.get("look"))
        if not name and cam["move"] == "hero":
            name = "studio_light"
        area = next(
            (
                a
                for a in self.plan["areas"]
                if self.groups.get(self._target(i)) and a["id"] == self.groups[self._target(i)][0].area
            ),
            {},
        )
        sc_ = self.scenes[i]
        opened = self.groups.get(self._target(i)) and self.state(  # inside a cut-open machine its own walls are the
            self.groups[self._target(i)][0], sc_["start"] + 0.5 * sc_["dur"])["cut"] > 0.5  # fmt: skip (backdrop: a black void under its tub otherwise)
        if not name and cam["move"] == "macro" and not area.get("micro") and not opened:  # (micro keeps its water)
            name = "studio_light" if self._dark_subject(i) else "macro_dark"  # a dark part on black: a silhouette
        if not name:
            name = presets.look(area.get("look"))
        if not name and area.get("micro"):  # the micro world looks like its substance (water, air, blood, food…)
            name = presets.micro_look(self._area_words(area.get("id", "")))
        if not name and area.get("setting") == "table":
            name = "studio_light"
        from . import city as city_mod  # noqa: PLC0415

        time = city_mod.options(area, self.plan)["time"]
        if not name and area.get("setting") == "city":  # a city by day, at sunset or at night
            name = "city_" + time
        if not name and self.fmt == "documentary" and not area.get("micro"):
            name = "documentary"  # a true story: dark and cinematic everywhere (headlamps, dust, warm vs cold)
        if (
            not name
            and area.get("setting") in presets.OUTDOOR_SETTINGS
            and not area.get("micro")
            and self.preset not in ("ocean", "space", "body", "planet_surface")
        ):
            own = presets.look((presets.PRESETS.get(self.preset) or {}).get("look"))
            name = own if own and own != "studio_light" else "outdoor_day"  # a storm keeps its slate sky
        if not name:
            return self.preset, presets.at_time(dict(self.style), time)
        if name in ("outdoor_day", "documentary"):  # a place follows the time of day (a studio never does)
            return name, presets.at_time(self._own_ground({**presets.LOOKS[name]}), time)
        return name, {**presets.LOOKS[name]}

    def _own_ground(self, style: dict) -> dict:
        """A sunny or cinematic look keeps the WORLD's ground: the sea, snow, sand or flesh, never the look's lawn."""
        if self.look.get("natural") and self.look.get("base"):
            ground = self.look.get("surface") or self.look["base"]
            style["floor"] = ground
            style["ground_light"] = self.look.get("ground_light", style.get("ground_light"))
        return style

    def _door_room(self) -> dict:
        """{id(inst): how far (0-1) its doors and lids may open}: never through a wall, the counter or a
        neighbour. Things that hold it all around (a room, the car around its engine) don't count."""
        from .decor import inst_box  # noqa: PLC0415

        out = {}
        for inst in self.insts:
            doors = [(k, p) for k, p in enumerate(inst.model.parts) if _opens(p)]
            if not doors or inst.oid.startswith("_env") or any(e.do == "move" for e in self.events_of.get(inst.oid, ())):
                continue  # (a rocket that climbs to space leaves the pad: its booster may drop away)
            lo0, hi0 = inst_box(inst)
            c0 = (lo0 + hi0) / 2
            others = []
            for o in self.insts:
                if o.oid == inst.oid or o.area != inst.area:
                    continue
                lo, hi = inst_box(o)
                if not np.all((lo <= c0) & (c0 <= hi)):  # an enclosure holds it: not in the way
                    others.append((lo + 0.01, hi - 0.01))
            if not others:
                continue
            st = self.state(inst, 0.0)
            for f in np.arange(1.0, 0.0, -0.1):
                st2 = {**st, "open": f, "opens": {p.name: f for _, p in doors}}
                m0 = self.inst_matrix(inst, {**st2, "vis": 1.0})
                hit = False
                for k, p in doors:
                    local, _, _ = self.part_local(p, k, st2, 0.0)
                    lo, hi = p.geo.bounds()
                    cs = np.array(
                        [[x, y, z, 1.0] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
                    )
                    w = (m0 @ local @ cs.T).T[:, :3]  # fmt: skip
                    blo, bhi = w.min(0), w.max(0)
                    hit = any(np.all(bhi > a) and np.all(blo < b) for a, b in others)
                    if hit:
                        break
                if not hit:
                    if f < 0.999:
                        out[id(inst)] = round(float(f), 2)
                    break
            else:
                out[id(inst)] = 0.1
        return out

    def _dark_subject(self, i: int) -> bool:
        """Is what shot i films dark (a black compressor dome, a rubber belt)? Filmed alone it must be lit."""
        model = self.groups[self._target(i)][0].model
        part = self._cam_part(i)
        ks = self.part_names(model, part) if part else [k for k, p in enumerate(model.parts) if not p.shell]
        cols = [hex_rgb(model.parts[k].color) for k in ks if model.parts[k].emissive < 0.2]
        return bool(cols) and float(np.mean([0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2] for c in cols])) < 0.22

    def _area_words(self, aid: str) -> str:
        """What a micro area is about: its id, its objects (and their formulas) and the lines of the shots in it."""
        objs = [o for o in self.plan["objects"] if o["area"] == aid]
        ids = {o["id"] for o in objs}
        words = [aid] + [f"{o['id']} {o['asset']} {json.dumps(o.get('params') or {})}" for o in objs]
        words += [str(sc.get("text") or "") for sc in self.plan["scenes"] if sc["camera"]["target"] in ids]
        return " ".join(words).lower()

    def _micro_hide(self, i: int) -> set:
        """A micro shot shows only the groups it is about (its subject, what it acts on or labels, what its line
        names): the other molecules of that micro world are left out for the whole shot."""
        cache = self.__dict__.setdefault("_micro_cache", {})
        if i not in cache:
            tgt = self._target(i)
            aid = self.groups[tgt][0].area
            out = set()
            if any(a["id"] == aid and a.get("micro") for a in self.plan["areas"]):
                sc = self.scenes[i]["plan"]
                keep = {tgt} | {lb["target"] for lb in sc["labels"]}
                keep |= {str(a.get(k) or "").split(".")[0] for a in sc["actions"] for k in ("target", "to")}
                text = str(sc.get("text") or "")
                objs = [o for o in self.plan["objects"] if o["area"] == aid and o["id"] in self.groups]
                assets_ = [o["asset"] for o in objs]
                for o in objs:  # named by its id, or by its kind when it is the only one of that kind there
                    named = P.named_at(text, o["id"]) is not None or (
                        assets_.count(o["asset"]) == 1 and P.named_at(text, o["asset"]) is not None
                    )
                    if o["id"] not in keep and not named:
                        out.add(o["id"])
            cache[i] = out
        return cache[i]

    def isolated(self, i: int) -> str:
        """'' = the whole world; 'hero' = one part alone; 'macro' = one part and what touches it, on black;
        'subject' = only the filmed machine; 'area' = only its area."""
        mv = self.scenes[i]["plan"]["camera"]["move"]
        if mv == "hero" and self._cam_part(i):
            return "hero"
        if mv == "macro" and self._cam_part(i):
            return "macro"
        if mv == "macro" or self._looks[i][1].get("env") is False:
            return "subject"
        if self._micro_hide(i):
            return "micro"
        area = next((a for a in self.plan["areas"] if a["id"] == self.groups[self._target(i)][0].area), {})
        return "area" if area.get("setting") == "table" else ""

    def hero_parts(self, i: int, T: float) -> tuple[str, set, np.ndarray, np.ndarray] | None:
        """The ONE part a hero shot is about (piston1 of four) + what sits inside it, and their box."""
        oid, name = self._target(i), self._cam_part(i)
        insts = self.groups.get(oid)
        if not insts or not name:
            return None
        model = insts[0].model
        ks = self.part_names(model, name)
        if not ks:
            return None
        sc = self.scenes[i]
        inst = insts[0]
        k0 = ks[0]  # 'piston1' (or the first of four parts all called 'liner'): one cylinder, not the whole engine
        boxes = [self._part_k_box(inst, k0, sc["start"] + sc["dur"] * f) for f in (0.1, 0.35, 0.6, 0.85)]
        lo, hi = np.min([b[0] for b in boxes], 0), np.max([b[1] for b in boxes], 0)  # all the way it travels
        first = model.parts[k0].name
        num = first[len(first.rstrip("0123456789")) :]
        size = float(np.max(hi - lo))
        grow = np.maximum((hi - lo) * 0.3, 0.01)
        keep = {k0}
        cand = []
        for k, p in enumerate(model.parts):  # what sits in it or right at it (rings, rod, gas, the cylinder wall)
            if (
                k == k0
                or (p.shell and not p.name.startswith(name))
                or p.opacity < 0.2
                or (p.kind == "liquid" and not p.name.startswith(name))
            ):
                continue  # (water around a heating element is not part of the hero)
            pn = p.name[len(p.name.rstrip("0123456789")) :]
            if num and pn and pn != num:
                continue
            b = self._part_k_box(inst, k, T)
            if float(np.max(b[1] - b[0])) > size * 2.2:
                continue
            if np.all(b[1] >= lo - grow) and np.all(b[0] <= hi + grow):
                cand.append((k, b))
        for k, _b in cand:
            keep.add(k)
        assembly = [
            k for k, p in enumerate(model.parts) if k not in keep and p.name.startswith(name + "_") and not num
        ]  # a kit assembly ("compressor", "compressor_stage2"…): all its stages together
        if cand:  # frame the part with what is right at it, but never wider than twice the part
            blo = np.minimum(lo, np.min([b[0] for _, b in cand], 0))
            bhi = np.maximum(hi, np.max([b[1] for _, b in cand], 0))
            c, half = (lo + hi) / 2, (hi - lo) / 2
            lo, hi = np.maximum(blo, c - 2 * half - 0.01), np.minimum(bhi, c + 2 * half + 0.01)
        if len(ks) > 1 and _stages(model, ks):  # compressor stages on one shaft: the hero is all of them
            assembly = [k for k in ks if k not in keep] + assembly
        if 0 < len(assembly) <= 14:
            for k in assembly:
                b = self._part_k_box(inst, k, T)
                if float(np.max(b[1] - b[0])) > size * 2.2:
                    continue  # the kit's long bracket or frame is not the hero (it stays a ghost around it)
                keep.add(k)
                lo, hi = np.minimum(lo, b[0]), np.maximum(hi, b[1])
        return oid, keep, lo, hi

    def _part_k_box(self, inst: Inst, k: int, T: float) -> tuple[np.ndarray, np.ndarray]:
        """World box of ONE part (by index) where it is now."""
        st = self.state(inst, T)
        m0 = self.inst_matrix(inst, {**st, "vis": 1.0})
        p = inst.model.parts[k]
        local, _, _ = self.part_local(p, k, st, T)
        pts = np.hstack([p.geo.pos, np.ones((len(p.geo.pos), 1), np.float32)]) @ (m0 @ local).T
        return pts[:, :3].min(0), pts[:, :3].max(0)

    # ------------------------------------------------------------------ building
    def _model(self, asset: str, params: dict):
        key = asset + ":" + hashlib.md5(json.dumps(params, sort_keys=True, default=str).encode()).hexdigest()[:8]
        if key not in self.models:
            self.models[key] = assets.build(asset, **params)
        return key, self.models[key]

    def _areas(self) -> None:
        objs = self.plan["objects"]
        ext = {}
        for a in self.plan["areas"]:
            r = 4.0
            for o in objs:
                if o["area"] != a["id"]:
                    continue
                _, m = self._model(o["asset"], o["params"])
                lo, hi = m.bounds()
                rad = float(max(hi[0] - lo[0], hi[2] - lo[2])) / 2 * o["scale"]
                spread = o["spacing"] * (o["count"] - 1) / 2 if o["count"] > 1 else 0
                r = max(r, math.hypot(*o["pos"]) + rad + spread)
            if a.get("setting") == "city":  # a whole district (+ its skyline) around the object: room for it
                from . import city as city_mod  # noqa: PLC0415

                r = city_mod.half_size(city_mod.options(a, self.plan)["blocks"], max(40.0, 2 * r + 22.0)) + 200.0
            ext[a["id"]] = r
        self.area_xz, self.area_r = {}, ext
        right, prev = None, None  # the right edge of the areas placed so far
        for a in self.plan["areas"]:
            if "x" in a:  # a frozen position (saved with the plan, so a fix never moves other areas)
                self.area_xz[a["id"]] = (a["x"], a["z"])
                if not a.get("micro"):
                    right = max(right if right is not None else -1e9, a["x"] + ext[a["id"]])
                    prev = a["id"]
                continue
            if a.get("micro"):
                base = self.area_xz.get(prev, (0.0, 0.0))
                self.area_xz[a["id"]] = (base[0], -90.0)
                continue
            x = 0.0 if right is None else right + 4 + ext[a["id"]]
            self.area_xz[a["id"]] = (x, 0.0)
            right, prev = x + ext[a["id"]], a["id"]

    def _layout(self, o: dict, width: float) -> list[tuple[float, float, float]]:
        n = o["count"]
        sp = max(o["spacing"], width) if o["spacing"] else width * 1.35  # copies never inside each other
        if n == 1:
            return [(0.0, 0.0, 0.0)]
        rng = np.random.default_rng(len(o["id"]) * 7 + n)
        if o["layout"] == "column":
            return [(0.0, (i - (n - 1) / 2) * sp, 0.0) for i in range(n)]
        if o["layout"] == "grid":
            cols = math.ceil(math.sqrt(n))
            rows = math.ceil(n / cols)
            return [((i % cols - (cols - 1) / 2) * sp, (i // cols - (rows - 1) / 2) * sp, 0.0) for i in range(n)]
        if o["layout"] == "circle":
            r = max(sp * n / (2 * math.pi), sp)
            return [
                (r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), -360 * i / n) for i in range(n)
            ]
        if o["layout"] == "scatter":
            r = sp * math.sqrt(n) * 0.6
            pts = []
            for _i in range(n):
                for _ in range(30):
                    p = rng.uniform(-r, r, 2)
                    if all(np.hypot(*(p - q[:2])) > max(sp * 0.8, width * 1.1) for q in pts):
                        break
                pts.append((float(p[0]), float(p[1]), float(rng.uniform(-35, 35))))
            return pts
        return [((i - (n - 1) / 2) * sp, 0.0, 0.0) for i in range(n)]

    @staticmethod
    def solid_bounds(m) -> tuple[np.ndarray, np.ndarray]:
        """The box of the parts you actually see (thin cables, chains and rods don't make an object 'bigger').
        Machines: the box of 94 % of their visible surface, so a flywheel or a manifold sticking out doesn't
        make the whole engine small in the picture."""
        bs, cs, ws = [], [], []
        for p in m.parts:
            if not p.geo.tris or p.opacity < 0.3 or p.kind == "beam":
                continue
            lo, hi = p.geo.bounds()
            if sorted(hi - lo)[1] > 0.15 or float(np.max(hi - lo)) < 1.5:  # thick, or a small machine's part
                bs.append((lo, hi))
                t = p.geo.pos.reshape(-1, 3, 3).astype(np.float64)
                cs.append(t.mean(1))
                ws.append(0.5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1))
        if not bs:
            return m.bounds()
        lo, hi = np.min([b[0] for b in bs], 0), np.max([b[1] for b in bs], 0)
        if len(m.parts) >= 12 and cs:  # a machine: trim the 3 % of surface furthest out on each side
            c, w = np.concatenate(cs), np.concatenate(ws)
            if w.sum() > 0:
                tl, th = [], []
                for ax in range(3):
                    o = np.argsort(c[:, ax])
                    cw = np.cumsum(w[o]) / w.sum()
                    tl.append(c[o][np.searchsorted(cw, 0.03), ax])
                    th.append(c[o][min(len(o) - 1, np.searchsorted(cw, 0.97)), ax])
                tl, th = np.array(tl), np.array(th)
                pad = (th - tl) * 0.06
                lo, hi = np.maximum(lo, tl - pad), np.minimum(hi, th + pad)
        return lo.astype(np.float32), hi.astype(np.float32)

    def _build(self) -> None:
        for o in self.plan["objects"]:
            key, m = self._model(o["asset"], o["params"])
            lo, hi = self.solid_bounds(m)
            width = float(max(hi[0] - lo[0], hi[2] - lo[2])) * o["scale"]
            ax, az = self.area_xz.get(o["area"], (0.0, 0.0))
            group = []
            for i, (dx, dz, dr) in enumerate(self._layout(o, width)):
                pos = np.array([ax + o["pos"][0] + dx, o["y"], az + o["pos"][1] + dz], np.float32)
                keys = [f"{key}:{k}" for k in range(len(m.parts))]
                inst = Inst(
                    o["id"],
                    i,
                    o["asset"],
                    m,
                    keys,
                    pos,
                    o["rot"] + dr,
                    o["scale"],
                    o["area"],
                    float(np.linalg.norm(hi - lo)) / 2 * o["scale"],
                    lo,
                    hi,
                )
                group.append(inst)
                self.insts.append(inst)
            self.groups[o["id"]] = group
        self.mounts = {}
        for o in self.plan["objects"]:  # sits on / inside another object: at its anchor point ("car1.engine_bay")
            if not o.get("mount"):
                continue
            base, _, anchor = o["mount"].partition(".")
            if base not in self.groups or o["id"] not in self.groups:
                continue
            parent = self.groups[base][0]
            a = assets.part_center(parent.model, anchor or "top")  # an anchor point, or the top of a real part
            if a is None:
                a = np.asarray(parent.model.anchors.get("top", (0.0, 0.0, 0.0)), np.float32)
            self.mounts[o["id"]] = (parent, a)
            m = self.inst_matrix(
                parent,
                {"pos": parent.pos, "yaw": parent.rot, "scale": 1.0, "vis": 1.0, "shake": np.zeros(3), "bob": 0.0},
            )
            grp = self.groups[o["id"]]
            mid = np.mean([g.pos for g in grp], 0)  # a group (33 miners) stands AROUND the anchor, not beside it
            mid[1] = grp[0].pos[1]
            for inst in grp:
                inst.pos = ((m @ np.append(a, 1.0))[:3] + (inst.pos - mid)).astype(np.float32)
                inst.rot = parent.rot + o["rot"]

    def _build_env(self) -> None:
        """The set dressing around every area (pads, props, people, lamps, pipe stands): see decor.py."""
        from . import decor  # noqa: PLC0415

        self.env_ids = set()
        keep = [
            decor.keepout_box(i) for i in self.insts if not i.oid.startswith("_env") and i.asset not in decor.GROUNDS
        ]

        def box(it):
            _, m = self._model(it["asset"], it.get("params", {}))
            lo, hi = self.solid_bounds(m)
            probe = Inst("_probe", 0, it["asset"], m, [], np.asarray(it["at"], np.float32), float(it.get("rot", 0.0)),
                         1.0, it["area"], 0.0, lo, hi)  # fmt: skip
            return decor.inst_box(probe)

        sunny = {a["id"] for a in self.plan["areas"] if self.look.get("surface") and a.get("look") in ("outdoor_day", "documentary")}
        items = [o for o in decor.dress(self) if not (o["area"] in sunny and o["asset"] in decor.FLOATERS)]  # (above the
        self._add_env(decor.clear_of(items, keep, box))  # sea, a fish hung in the sky like a lemon)
        # props hanging in the water / air (blood cells around a stomach): their shadows on the far floor are dark clouds
        self.env_floaters = {o for o in self.env_ids if self.groups[o][0].asset in decor.FLOATERS}

    def _add_env(self, items: list) -> None:
        for o in items:
            k = len(self.env_ids)
            key, m = self._model(o["asset"], o.get("params", {}))
            lo, hi = self.solid_bounds(m)
            oid = f"_env{k}"
            inst = Inst(
                oid,
                0,
                o["asset"],
                m,
                [f"{key}:{j}" for j in range(len(m.parts))],
                np.asarray(o["at"], np.float32),
                float(o.get("rot", 0.0)),
                1.0,
                o["area"],
                float(np.linalg.norm(hi - lo)) / 2,
                lo,
                hi,
            )
            self.insts.append(inst)
            self.groups[oid] = [inst]
            self.env_ids.add(oid)

    def upload(self, renderer) -> None:
        renderer.style = {**renderer.style, **self.style}  # the preset's background, floor, light and fog
        if self.city is not None:
            self.city.upload(renderer)
        for key, m in self.models.items():
            for k, p in enumerate(m.parts):
                renderer.upload(f"{key}:{k}", p.geo)

    # ------------------------------------------------------------------ timing
    def _timing(self) -> None:
        self.scenes = []
        words = self.tl.get("words", [])
        for i, s in enumerate(self.plan["scenes"]):
            info = self.tl["scenes"][i] if i < len(self.tl["scenes"]) else {"start": i * 4.0, "dur": 4.0}
            st, du = float(info["start"]), float(info["dur"])
            ws = [w for w in words if st - 0.01 <= w["s"] < st + du]
            self.scenes.append({"plan": s, "start": st, "dur": du, "end": st + du, "words": ws})
        self.total = float(self.tl.get("total") or (self.scenes[-1]["end"] if self.scenes else 1.0))

    def at_time(self, i: int, at, default_frac: float = 0.1) -> float:
        """'at' (a spoken word, a fraction 0-1, or seconds) → seconds from the scene start."""
        sc = self.scenes[i]
        du = sc["dur"]
        if isinstance(at, (int, float)):
            return float(at) * du if 0 <= at <= 1 else min(du * 0.95, max(0.0, float(at)))
        if isinstance(at, str) and at.strip():
            target = [word_norm(w) for w in at.split() if word_norm(w)]
            ws = sc["words"]
            norm = [word_norm(w["w"]) for w in ws]
            for k in range(len(norm)):
                if target and norm[k : k + len(target)] == target:
                    return ws[k]["s"] - sc["start"]
            for k, n in enumerate(norm):  # "manure" matches "manure," / "methane" matches "methane."
                if target and n and (n.startswith(target[0]) or target[0].startswith(n)) and len(n) > 2:
                    return ws[k]["s"] - sc["start"]
        return du * default_frac

    def _events(self) -> None:
        self.events: list[Event] = []
        seen = set()
        for i, sc in enumerate(self.scenes):
            tgt = sc["plan"]["camera"]["target"].split(".")[0]
            first_look, _ = tgt not in seen, seen.add(tgt)
            for a in sc["plan"]["actions"]:
                oid, _, part = a["target"].partition(".")
                if oid not in self.groups:
                    continue
                do = a["do"]
                t0 = sc["start"] + self.at_time(
                    i,
                    a.get("at"),
                    0.0 if do in ("spin", "float", "flow", "bubbles", "smoke", "sparks", "glow") else 0.12,
                )
                if do in ("cutaway", "xray") and first_look and oid == tgt:  # establishing: seen whole and closed,
                    t0 = max(t0, sc["start"] + min(ESTABLISH, 0.4 * sc["dur"]))  # as people know it, THEN opened
                if do in ("move", "tint"):  # (toast browns over the whole shot)
                    dur = a.get("dur") or max(1.0, sc["end"] - t0 - 0.25)
                else:
                    dur = a.get("dur") or DEFAULT_DUR.get(do, 0.6)
                    if do in FINISH_IN_SHOT:  # said on the last word: start a bit earlier, so it is SEEN finishing
                        t0 = max(sc["start"], min(t0, sc["end"] - dur - 0.35))
                keep = bool(a.get("keep")) or do in PERSIST
                end = math.inf if keep else sc["end"] + (0.0 if do not in ("flow", "sparks") else 0.0)
                self.events.append(Event(do, oid, part, t0, float(dur), end, i, dict(a)))
        self.events.sort(key=lambda e: e.start)
        open_cut, keep = {}, []
        for e in self.events:  # a cut still open when the next shot cuts the same thing stays open (no close + reopen)
            prev = open_cut.get((e.oid, e.do))
            if e.do in ("cutaway", "xray") and prev is not None and prev.end >= self.scenes[e.scene]["start"] - 1e-6:
                prev.end = max(prev.end, e.end)
                continue
            if e.do in ("cutaway", "xray"):
                open_cut[(e.oid, e.do)] = e
            keep.append(e)
        self.events = keep + self._outside_shots(keep)
        self.events.sort(key=lambda e: e.start)
        self.hits = sorted(e.start + BIG_HIT[e.do] for e in self.events if e.do in BIG_HIT)
        self.events_of: dict[str, list] = {}  # per object (long videos have hundreds of events)
        for e in self.events:
            self.events_of.setdefault(e.oid, []).append(e)
        # things that appear (or parts that are shown) later start hidden
        self.hidden_at_start = {o["id"] for o in self.plan["objects"] if o.get("hidden")}
        first = {}
        for e in self.events:
            if e.do in ("appear", "disappear", "drop") and e.oid not in first:
                first[e.oid] = "appear" if e.do == "drop" else e.do
        self.hidden_at_start |= {k for k, v in first.items() if v == "appear"}
        self.hidden_parts = {(e.oid, e.part) for e in self.events if e.do == "show_part"}
        if (self.tl.get("end") or {}).get("kind") == "overview" and self.scenes:  # the ending: everything working
            last, t_end = len(self.scenes) - 1, self.scenes[-1]["end"]
            seen = set()
            for e in list(self.events):
                if e.do in ("flow", "sparks", "bubbles") and (e.oid, e.do) not in seen:
                    seen.add((e.oid, e.do))
                    # (everything working: no teaching arrows; they read as flames on small things)
                    self.events.append(Event(e.do, e.oid, e.part, t_end, e.dur, math.inf, last, {**e.params, "arrows": False}))
            self.events.sort(key=lambda e: e.start)
            self.events_of = {}
            for e in self.events:
                self.events_of.setdefault(e.oid, []).append(e)

    # ------------------------------------------------------------------ state of one object at time T
    def state(self, inst: Inst, T: float) -> dict:
        st = {
            "vis": 0.0 if inst.oid in self.hidden_at_start else 1.0,
            "scale": 1.0,
            "pos": inst.pos.copy(),
            "yaw": inst.rot,
            "spin": 0.0,
            "spin_on": False,
            "fill": 1.0,
            "light": 0.0,
            "glow": 0.0,
            "alarm": 0.0,
            "shake": np.zeros(3),
            "drop": 0.0,
            "cut": 0.0,
            "cut_dir": None,
            "xray": False,
            "parts": {},
            "travel": 0.0,
            "bob": 0.0,
            "lift": 0.0,
            "open": 0.0,
            "opens": {},
            "opened": {},  # part (or "") -> seconds since its open began (a spent stage keeps falling)
            "fills": {},
            "size": float(inst.scale),
        }
        for part in [p for (o, p) in self.hidden_parts if o == inst.oid]:
            st["parts"][part] = 0.0
        if any(par is inst for par, _ in getattr(self, "mounts", {}).values()) and any(
            p.name == "hood" for p in inst.model.parts
        ):
            st["opens"]["hood"] = 1.0  # an engine sits in the bay: the hood is open so we can see it
        n_group = len(self.groups[inst.oid])
        seg = None  # the machine's speed: (start, angle then, speed then, new speed)
        for e in self.events_of.get(inst.oid, ()):
            if e.start > T:
                break  # sorted by start time
            stagger = e.params.get("stagger", STAGGER.get(e.do, 0.0))
            t = T - e.start - stagger * inst.index * (1 if n_group > 1 else 0)
            if t < 0:
                continue
            active = T < e.end
            p = t / max(e.dur, 1e-3)
            if e.do == "appear":
                st["vis"] = pop(p)
            elif e.do == "drop":  # falls (faster and faster), stretches, lands with a squash, hops once, settles
                st["vis"] = 1.0
                h = float(e.params.get("from", 2.2))
                st["drop"] = h * (1 - min(1.0, p) ** 2)
                if p < 1:
                    st["squash"] = 1.0 + 0.08 * p * p
                else:
                    q = t - e.dur
                    hop = min(0.06 * h, 0.12 * inst.radius * inst.scale)
                    th = 2 * math.sqrt(2 * hop / 9.8) if hop > 0 else 0.0
                    if q < th:  # one small hop, a real parabola
                        st["drop"] = 4 * hop * (q / th) * (1 - q / th)
                    st["squash"] = 1.0 - 0.2 * math.exp(-5.0 * q) * math.cos(2 * math.pi * 2.4 * q)
            elif e.do == "disappear":
                st["vis"] = 1 - back_in(p)  # swells a touch, then shrinks away
            elif e.do == "grow":
                a, b = e.params.get("from", 0.2), e.params.get("to_value", 1.0)
                st["scale"] = a + (b - a) * settle(p)  # grows a touch past its size and settles
            elif e.do == "move":
                start = st["pos"].copy()
                dest = self._dest(inst, e)
                u = ease(p)
                st["pos"] = start + (dest - start) * u
                d = dest - start
                if 0 <= p <= 1:  # walking pace: legs swing and the body bobs only while it moves
                    st["gait"] = float(np.linalg.norm(d)) * 6 * p * (1 - p) / max(e.dur, 1e-3)
                if np.hypot(d[0], d[2]) > 0.3 and self._faces_travel(inst):
                    st["yaw"] = math.degrees(math.atan2(-d[2], d[0]))
                st["travel"] += float(np.linalg.norm(d)) * u
            elif e.do == "spin" and active:
                s0, th0, w0 = T - t, 0.0, 0.0
                if seg is not None:  # already running: the angle goes on from where it is, the speed eases over
                    th0, w0 = seg[1] + spin_angle(s0 - seg[0], seg[2], seg[3]), spin_speed(s0 - seg[0], seg[2], seg[3])
                seg = (s0, th0, w0, 2 * math.pi * readable_speed(float(e.params.get("speed", 1.2)), self._fastest(inst)))
                st["spin_on"] = True
                st["spin"] = th0 + spin_angle(t, w0, seg[3])
                if not any(_works(q) or q.kind == "wheel" for q in inst.model.parts):  # nothing inside moves:
                    k = soft_ramp(t, T, e.end)  # the whole thing turns (a molecule flips back and forth in the field)
                    if "micro" in getattr(assets.REGISTRY.get(inst.asset), "tags", ()):
                        st["yaw"] = inst.rot + 70.0 * k * math.sin(2 * math.pi * 0.9 * e.params.get("speed", 1.2) * t)
                    else:
                        st["yaw"] = inst.rot + math.degrees(st["spin"]) / 4  # a quarter turn per machine turn
            elif e.do in ("fill", "drain"):
                now = st["fills"].get(e.part, st["fill"]) if e.part else st["fill"]
                a = e.params.get("from", now if e.do == "fill" else 1.0)
                b = e.params.get("to_value", 1.0 if e.do == "fill" else 0.25)
                if e.do == "fill" and "from" not in e.params and now >= 0.99:
                    a = 0.15
                if e.do == "drain" and "from" not in e.params:
                    a = now
                level = a + (b - a) * ease(p)
                if e.part:  # one liquid of the machine (the toilet's tank, not its bowl)
                    st["fills"][e.part] = level
                else:
                    st["fill"] = level
            elif e.do == "lift":  # the machine's lifting part: 0 = bottom, 1 = top (elevator car, counterweight…)
                a = e.params.get("from", st["lift"])
                b = e.params.get("to_value", 0.0 if st["lift"] > 0.5 else 1.0)
                st["lift"] = a + (b - a) * smoother(p)  # heavy: starts and stops gently
            elif e.do in ("open", "close"):
                u = settle(p) if e.do == "open" else slam(p)  # past open and settles / shuts with a small bounce
                if e.part:
                    st["opens"][e.part] = u
                else:
                    st["open"] = u
                if e.do == "open":
                    st["opened"][e.part or ""] = t
                else:
                    st["opened"].pop(e.part or "", None)
            elif e.do == "light_on":
                st["light"] = ease(p)
            elif e.do == "light_off":
                st["light"] = 1 - ease(p)
            elif e.do == "glow" and (active or T < e.end + FADE_OUT):
                k = soft_ramp(t, T, e.end)  # glows fade in and out, and pulse slowly (under 1 per second)
                g = k * ((0.06 + 0.12 * slow_pulse(t, 0.7)) if not e.part else (0.4 + 0.3 * slow_pulse(t, 0.6)))
                if e.part:  # one part glows (hot coils, a heating element), not the whole machine
                    st.setdefault("glows", {})[e.part] = g
                else:
                    st["glow"] = g
            elif e.do == "tint":  # a part slowly changes colour and keeps it (toast browns, steel heats)
                st.setdefault("tints", {})[e.part] = (hex_rgb(e.params.get("color")), smoother(min(1.0, p)))
            elif e.do == "alarm" and (active or T < e.end + FADE_OUT):
                part = e.part or self._scene_part(e.scene, inst.oid)
                a_k = soft_ramp(t, T, e.end) * (0.25 + 0.75 * slow_pulse(t, 0.8))  # a slow red pulse, soft fades
                if part:  # a huge machine: only the part in the picture turns red (the ropes, not the building)
                    st.setdefault("alarms", {})[part] = a_k
                else:
                    st["alarm"] = a_k
            elif e.do == "shake" and p < 1:
                env = (1 - p) * min(1.0, t / 0.12)
                if self.fmt == "story":  # stories keep a real jolt
                    k = env * 0.08 * max(1.0, inst.radius * 0.3)
                    st["shake"] = np.array([math.sin(t * 61), math.sin(t * 47) * 0.4, math.sin(t * 53)]) * k
                else:  # explainers and documentaries: a slow rock (a fast shake of a big object reads as flicker)
                    k = env * 0.03 * max(1.0, inst.radius * 0.15)
                    st["shake"] = np.array([math.sin(t * 13.0), math.sin(t * 11.0) * 0.4, math.sin(t * 12.0)]) * k
            elif e.do == "cutaway" and (active or T < e.end + 0.6):  # closes softly while the camera flies on
                st["cut"] = ease(p) * (1.0 if active else 1.0 - ease((T - e.end) / 0.6))
                st["cut_dir"] = e.scene
            elif e.do == "xray" and active:
                st["xray"] = max(float(st["xray"]), ease(p))  # the shell turns see-through gradually
            elif e.do == "snap":  # a rope breaks: it whips back, the car drops until the safety brakes clamp
                st.setdefault("snaps", {})[e.part or "ropes"] = slowmo(t)  # in slow motion: we SEE it break
                st["sag"] = 0.55 * ease(min(1.0, slowmo(t) / 0.5))
            elif e.do == "float":
                ph = inst.index * 1.7
                st["bob"] = 0.18 * math.sin(t * 1.6 + ph)
                st["yaw"] = inst.rot + 12 * math.sin(t * 0.5 + ph)
            elif e.do == "show_part":
                st["parts"][e.part] = pop(p)
            elif e.do == "hide_part":
                st["parts"][e.part] = 1 - back_in(p)
        self._body_motion(inst, st, T)
        if inst.oid in getattr(self, "mounts", {}):  # riding on its parent (an engine in a car that drives away)
            parent, a = self.mounts[inst.oid]
            pst = self.state(parent, T)
            if np.linalg.norm(pst["pos"] - parent.pos) > 1e-4 or abs(pst["yaw"] - parent.rot) > 1e-3:
                pm = self.inst_matrix(parent, {**pst, "vis": 1.0, "scale": 1.0})
                st["pos"] = (pm @ np.append(a, 1.0))[:3].astype(np.float32)
                st["yaw"] = pst["yaw"] + (inst.rot - parent.rot)
        if getattr(self, "push", None) and (inst.oid, inst.index) in self.push:
            from .logic import pushed_state  # noqa: PLC0415

            pushed_state(self, inst, st, T)
        om = self.__dict__.get("open_max", {}).get(id(inst), 1.0)
        if om < 1.0:  # a door opens only as far as it is free (never through the wall or a neighbour)
            st["open"] = min(st["open"], om)
            st["opens"] = {k: min(v, om) for k, v in st["opens"].items()}
        return st

    def _walk_leg(self, inst: Inst) -> float:
        """Hip height (m) of a thing that walks (legs that swing with the stride), 0 for everything else."""
        got = self.__dict__.setdefault("_hips", {}).get(id(inst.model))
        if got is None:
            hips = [
                float(mo.get("pivot", p.pivot)[1])
                for p in inst.model.parts
                for mo in (p.motion if isinstance(p.motion, list) else [p.motion] if p.motion else [])
                if mo.get("drive") == "walk"
            ]
            got = self._hips[id(inst.model)] = min(hips, default=0.0)  # the hips (legs), not the shoulders
        return got * inst.scale

    def _wave(self, inst: Inst, st: dict, part, T: float) -> tuple | None:
        """How a liquid's surface tilts now (shader slosh): against its container's push, and swirling while it fills
        or drains (a slow 1 Hz spring that keeps rocking a little after the pour stops)."""
        slope = np.zeros(3)
        if st.get("slosh") is not None:
            slope += np.asarray(st["slosh"], np.float64)
        tau = np.linspace(0.0, 4.0, 49)
        rate = np.zeros(49)
        for e in self.events_of.get(inst.oid, ()):
            if e.do in ("fill", "drain") and e.part in ("", part.name) and e.start <= T:
                a = float(e.params.get("from", 0.15 if e.do == "fill" else 1.0))
                b = float(e.params.get("to_value", 1.0 if e.do == "fill" else 0.25))
                pp = (T - tau - e.start) / max(e.dur, 1e-3)
                on = (pp >= 0) & (pp <= 1)
                rate[on] += abs(b - a) * 6 * pp[on] * (1 - pp[on]) / max(e.dur, 1e-3)
        if rate.any():
            k = spring_kernel(tau, 1.0, 0.12) * rate
            x = float((k[1:] + k[:-1]).sum() * (tau[1] - tau[0]) / 2)
            k2 = spring_kernel(np.maximum(tau - 0.25, 0.0), 1.0, 0.12) * rate  # a quarter turn later: it swirls
            z = float((k2[1:] + k2[:-1]).sum() * (tau[1] - tau[0]) / 2)
            yaw = math.radians(st["yaw"])
            slope += 0.05 * np.array([x * math.cos(yaw) - z * math.sin(yaw), 0.0, x * math.sin(yaw) + z * math.cos(yaw)])
        if float(np.abs(slope).max()) < 1e-4:
            return None
        local = np.asarray(rot_matrix(0, st["yaw"], 0), np.float64).T @ slope  # into the object's own axes
        level = max(0.1, float(st["fills"].get(part.name, st["fill"])))
        lo, hi = part.geo.bounds()
        h = max(float(hi[1] - lo[1]), 1e-4)
        sx, sz = (float(np.clip(v / level, -0.25, 0.25)) for v in (local[0], local[2]))  # (the level squashes it)
        return (sx, sz, float(lo[1]), 1.0 / h, float(lo[0] + hi[0]) / 2, float(lo[2] + hi[2]) / 2)

    def _foot_drop(self, inst: Inst, g: float, stride: float) -> float:
        """How far the body moves up (+) or down (-) so its lowest swinging foot (a shoe, a hoof) just touches the
        ground: the body dips at a full stride and rises a little as the legs pass (no sinking, no floating)."""
        from .motion import _axis  # noqa: PLC0415

        lo_rest, low = float(inst.lo[1]), math.inf
        for p in inst.model.parts:
            mo = p.motion if isinstance(p.motion, dict) else None
            if not mo or mo.get("drive") != "walk":
                continue
            lo, hi = p.geo.bounds()
            if float(lo[1]) > lo_rest + 0.02:  # an arm: it never touches the ground
                continue
            c = np.array([[x, lo[1], z] for x in (lo[0], hi[0]) for z in (lo[2], hi[2])], np.float64)
            ang = float(mo.get("deg", 0.0)) * g * math.sin(stride + math.radians(float(mo.get("phase", 0.0))))
            r = np.asarray(rot_matrix(*(_axis(mo) * ang)), np.float64)
            pv = np.asarray(mo.get("pivot", p.pivot), np.float64)
            low = min(low, float(((c - pv) @ r.T + pv)[:, 1].min()))
        return 0.0 if low == math.inf else (lo_rest - low) * float(inst.scale)

    def _legs(self, inst: Inst) -> list:
        """The object's moves as (start time, seconds, from, to): its speed and push at any time, in closed form."""
        key = (inst.oid, inst.index)
        got = self.__dict__.setdefault("_moves", {}).get(key)
        if got is None:
            got, pos = [], inst.pos.astype(np.float64)
            n_group = len(self.groups[inst.oid])
            for e in self.events_of.get(inst.oid, ()):
                if e.do != "move":
                    continue
                t0 = e.start + e.params.get("stagger", STAGGER.get(e.do, 0.0)) * inst.index * (n_group > 1)
                dest = self._dest(inst, e).astype(np.float64)
                got.append((t0, max(float(e.dur), 1e-3), pos, dest))
                pos = dest
            self._moves[key] = got
        return got

    def _push(self, inst: Inst, T: float) -> np.ndarray | None:
        """The object's acceleration seen through a damped spring (1.3 Hz): how far its top leans behind when it
        speeds up, swings ahead when it brakes, and rocks after it stops. None when it is not moving."""
        legs = self._legs(inst)
        if not legs or T < legs[0][0] or T > legs[-1][0] + legs[-1][1] + LEAN_WINDOW:
            return None
        tau = np.linspace(0.0, LEAN_WINDOW, 33)
        acc = np.zeros((33, 3))
        for t0, du, a, b in legs:
            p = (T - tau - t0) / du
            on = (p >= 0) & (p <= 1)
            acc[on] += np.outer((6 - 12 * p[on]) / (du * du), b - a)  # smoothstep: accel 6-12p
        if not acc.any():
            return None
        y = spring_kernel(tau, 1.3, 0.3)[:, None] * acc
        return (y[1:] + y[:-1]).sum(0) * (tau[1] - tau[0]) / 2

    def _body_motion(self, inst: Inst, st: dict, T: float) -> None:
        """Life on top of the action: a walker swings its legs with its stride, bobs and leans into the walk; anything
        else that moves leans with its acceleration and rocks to a stop (a car dips when it brakes)."""
        hip = self._walk_leg(inst)
        if hip:
            g = min(1.0, st.get("gait", 0.0) / (1.4 * hip))
            st["gait"] = g
            st["stride"] = st["travel"] * 2 * math.pi / (1.7 * hip)
            if g > 1e-3:
                st["bob"] += self._foot_drop(inst, g, st["stride"])  # the lowest foot stays on the ground
                st["lean"] = self._tilt(inst, st, np.array([1.0, 0.0, 0.0]), 3.0 * g, local=True)
            return
        if inst.oid in getattr(self, "mounts", {}) or getattr(inst, "support", "") in ("wall", "ceiling"):
            return
        a = self._push(inst, T)
        if a is None:
            return
        a[1] = 0.0
        mag = float(np.linalg.norm(a))
        if mag > 1e-4:
            top = min(LEAN_MAX, 5.0 / (1.0 + inst.radius * inst.scale))  # a bus tips less than a box
            st["lean"] = self._tilt(inst, st, -a / mag, min(top, LEAN_K * mag))
            st["slosh"] = -a / 9.8  # a liquid inside tilts against the push too

    def _tilt(self, inst: Inst, st: dict, d: np.ndarray, deg: float, local: bool = False) -> np.ndarray:
        """Local 4x4 that tips the object's top toward direction d by deg degrees, about the bottom edge on that side
        (nothing sinks into the floor) or, for a vehicle, about its axles (the wheels stay on the road)."""
        if not local:
            r = rot_matrix(0, st["yaw"], 0)
            d = np.asarray(r, np.float64).T @ d
        d = np.array([d[0], 0.0, d[2]])
        d /= max(float(np.linalg.norm(d)), 1e-6)
        lo, hi = np.asarray(inst.lo, np.float64), np.asarray(inst.hi, np.float64)
        c = (lo + hi) / 2
        wheels = [p for p in inst.model.parts if _rolls(p)]
        if wheels:
            pv = np.array([c[0], float(np.mean([w.pivot[1] for w in wheels])), c[2]])
        else:
            half = abs(d[0]) * (hi[0] - lo[0]) / 2 + abs(d[2]) * (hi[2] - lo[2]) / 2
            pv = np.array([c[0], lo[1], c[2]]) + d * half
        axis = np.cross([0.0, 1.0, 0.0], d)
        ang = math.radians(deg)
        k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
        rot = np.eye(3) + math.sin(ang) * k + (1 - math.cos(ang)) * (k @ k)  # Rodrigues
        out = np.eye(4, dtype=np.float32)
        out[:3, :3] = rot
        out[:3, 3] = pv - rot @ pv
        return out

    def _fastest(self, inst: Inst) -> float:
        """Turns of the machine's fastest part per machine turn (a small gear driven by a big one: 2.5)."""
        got = self.__dict__.setdefault("_fast", {}).get(id(inst.model))
        if got is None:
            sp = [1.0 if p.kind in ("blade", "wheel") else 0.0 for p in inst.model.parts]
            for p in inst.model.parts:
                for mo in p.motion if isinstance(p.motion, list) else [p.motion] if p.motion else []:
                    if mo.get("drive") is None and mo.get("type") not in ("open", "lift", "stretch", "level", "flicker"):
                        if mo.get("type") == "spin" and _plain_shaft(p, mo):
                            continue  # a smooth shaft on its own axis looks the same at any speed: it sets no limit
                        sp.append(abs(float(mo.get("speed", 1.0))))
            got = self._fast[id(inst.model)] = max(sp + [0.5])
        return got

    def _faces_travel(self, inst: Inst) -> bool:
        return (
            any(p.kind == "wheel" for p in inst.model.parts)
            or inst.asset in ("cow", "person", "scraper")
            or bool(self._walk_leg(inst))
        )

    def _dest(self, inst: Inst, e: Event) -> np.ndarray:
        to = e.params.get("to")
        y = float(e.params["y"]) if isinstance(e.params.get("y"), (int, float)) else inst.pos[1]  # dive, climb, rise
        if isinstance(to, list):  # a group keeps its formation (each member keeps its offset from the first)
            ax, az = self.area_xz.get(inst.area, (0, 0))
            g = self.groups.get(inst.oid) or [inst]
            off = inst.pos - g[0].pos
            yy = y + off[1] if "y" in e.params else inst.pos[1]
            return np.array([ax + to[0] + off[0], yy, az + to[1] + off[2]], np.float32)
        if isinstance(to, str) and to.split(".")[0] in self.groups:
            other = self.groups[to.split(".")[0]][0]
            c = other.pos
            d = inst.pos - c
            d[1] = 0
            n = float(np.linalg.norm(d)) or 1.0
            return (c + d / n * (other.radius * 0.8 + inst.radius * 0.9)).astype(np.float32)
        if "y" in e.params:  # straight up or down (a capsule rising up its shaft, a sub diving)
            return np.array([inst.pos[0], y, inst.pos[2]], np.float32)
        return inst.pos

    # ------------------------------------------------------------------ geometry helpers
    def part_local(self, part, k: int, st: dict, T: float) -> tuple[np.ndarray, float, tuple | None]:
        """How one part moves inside its object right now: (local 4x4, extra glow, colour override)."""
        local = np.eye(4, dtype=np.float32)
        extra_glow, recolor = 0.0, None
        if part.motion:  # real working parts: pistons, rods, valves, doors, ropes, floats…
            for mo in part.motion if isinstance(part.motion, list) else [part.motion]:
                mat, g, c2 = motion.evaluate(part, st, T, mo)
                if mat is not None:
                    local = mat @ local
                extra_glow += g
                recolor = c2 or recolor
        for name, ts in st.get("snaps", {}).items():  # the snapped rope: its loose end whips back up
            if (
                part.name == name
                or part.name.startswith(name + "_")
                or (part.name.startswith(name) and part.name[len(name) :].isdigit())
            ):
                lo, hi = part.geo.bounds()
                pv = np.asarray(
                    part.pivot if any(part.pivot) else ((lo + hi) / 2 * [1, 0, 1] + [0, hi[1], 0]), np.float32
                )
                k = 1.0 - 0.6 * ease(min(1.0, ts / 0.9))  # the loose end springs back (smooth, readable)
                sm = np.eye(4, dtype=np.float32)
                sm[1, 1] = k
                sm[1, 3] = float(pv[1]) * (1 - k)
                ang = 12.0 * math.exp(-1.6 * ts) * math.sin(5.0 * ts) * min(1.0, ts / 0.25)  # a slow sway
                r = np.eye(4, dtype=np.float32)
                r[:3, :3] = rot_matrix(0, 0, ang)
                r[:3, 3] = pv - r[:3, :3] @ pv
                local = r @ sm @ local
                extra_glow += 0.3 * min(1.0, ts / 0.25) * math.exp(-1.8 * max(0.0, ts - 0.25))  # a soft glow, no flash
        if part.kind in ("blade", "wheel") and st["spin_on"] or (part.kind == "wheel" and st["travel"]):
            ang = st["spin"] if part.kind == "blade" else (st["travel"] / (wheel_radius(part) * st.get("size", 1.0)) + st["spin"])
            axis = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[part.axis]
            deg = math.degrees(ang) * (-1 if part.kind == "wheel" else 1)
            r = rot_matrix(*(np.array(axis) * deg))
            pv = np.asarray(part.pivot, np.float32)
            local[:3, :3] = r
            local[:3, 3] = pv - r @ pv
        if part.kind == "piston" and st["spin_on"]:  # engines: pistons go up and down in turn
            local[1, 3] += 0.22 * math.sin(st["spin"] * 2.0 + k * 1.9)
        if part.kind == "rocker" and st["spin_on"]:  # pumpjacks, arms, wings, needles: swing back and forth
            axis = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[part.axis]
            r = rot_matrix(*(np.array(axis) * 18.0 * math.sin(st["spin"])))
            pv = np.asarray(part.pivot, np.float32)
            local[:3, :3] = r
            local[:3, 3] = pv - r @ pv
        if part.kind == "flame":  # fire flickers all the time (a pure function of T)
            lo, hi = part.geo.bounds()
            f = 1.0 + 0.14 * math.sin(T * 11.0 + k * 1.7) + 0.06 * math.sin(T * 23.0 + k)
            sm = np.eye(4, dtype=np.float32)
            sm[1, 1] = f  # it flickers from its wide end, where it is attached (a wick, a rocket's nozzle above it)
            sm[1, 3] = self._flame_base(part) * (1 - f)
            local = local @ sm
        mos = part.motion if isinstance(part.motion, list) else [part.motion] if part.motion else []
        if part.kind == "puff" and all(mo.get("type") == "pulse" for mo in mos):  # a plume, a cloud: it billows
            # (a frozen white statue, no; a pulse only glows)
            lo, hi = part.geo.bounds()
            w = 2.4 / (1.0 + 0.15 * float(hi[1] - lo[1]))  # a tall plume churns slowly, a wisp of steam quickly
            a, b = math.sin(T * w + k * 1.3), math.sin(T * w * 0.77 + k * 0.7)
            sm = np.eye(4, dtype=np.float32)
            sm[:3, :3] = rot_matrix(0, 5.0 * b, 0) @ np.diag([1 + 0.06 * a, 1 + 0.04 * b, 1 - 0.05 * a])
            base = np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2], np.float32)
            sm[:3, 3] = base - sm[:3, :3] @ base  # from its base, where it comes out
            local = local @ sm
        level = st["fills"].get(part.name, st["fill"])
        if part.kind == "liquid" and level != 1.0 and not self._curved(part):  # the level drops inside its tank
            lo, hi = part.geo.bounds()
            f = max(0.02, level)
            sm = np.diag([1, f, 1, 1]).astype(np.float32)
            sm[1, 3] = float(lo[1]) * (1 - f)
            local = local @ sm
        if part.kind == "crust" and st["fill"] != 1.0:
            lo, hi = part.geo.bounds()
            local[1, 3] += (st["fill"] - 1) * float(lo[1])
        if st.get("lean") is not None and not _rolls(part):  # the body leans; wheels stay on the road
            local = st["lean"] @ local
        return local, extra_glow, recolor

    def _outside_shots(self, events: list) -> list:
        """A cut kept open closes for a shot about the outside (the fins on the case, the handle) and opens again
        at the next shot about a part inside. Returns the reopening events (the closing edits `end`)."""
        more = []
        for e in [x for x in events if x.do in ("cutaway", "xray") and x.end == math.inf]:
            model, shut = self.groups[e.oid][0].model, None
            for j in range(e.scene + 1, len(self.scenes)):
                cam = self.scenes[j]["plan"]["camera"]
                if cam["target"].split(".")[0] != e.oid or not cam.get("part"):
                    continue
                ks = self.part_names(model, cam["part"])  # (an inner case, a gearbox in the nacelle, stays cut open)
                outside = bool(ks) and all(model.parts[k].shell for k in ks) and quality.outside_part(model, cam["part"])
                acts = self.scenes[j]["plan"]["actions"]  # a shot that asks for the cut itself keeps it open
                outside = outside and cam["move"] != e.do and not any(
                    a.get("do") == e.do and str(a.get("target", "")).split(".")[0] == e.oid for a in acts
                )
                named = [(str(x.get("target", "")).partition("."), x.get("part")) for x in acts + self.scenes[j]["plan"]["labels"]]
                outside = outside and not any(  # it labels or works a part inside (the charges in a storm cloud)
                    o == e.oid and (pn or lp) and quality.inner_part(model, pn or lp) for (o, _, pn), lp in named
                ) and not any(  # or something flows inside it (the updraft through the cloud)
                    a.get("do") in ("flow", "fill", "drain", "bubbles") and str(a.get("target", "")).split(".")[0] == e.oid
                    for a in acts
                )
                if outside and shut is None:
                    e.end = shut = self.scenes[j]["start"]  # closes softly while the camera flies over
                elif not outside and shut is not None:
                    t0 = self.scenes[j]["start"]
                    more += [Event(e.do, e.oid, e.part, t0, e.dur, math.inf, j, dict(e.params))]
                    more += self._outside_shots(more[-1:])
                    break
        return more

    @staticmethod
    def part_names(model, name: str) -> list[int]:
        """The parts a name means: 'piston' → piston1..piston4, 'car' → car_floor, car_walls, car_door…
        An exact name wins ('governor' is the wheel, not also the 16 m governor_rope)."""
        exact = [k for k, p in enumerate(model.parts) if p.name == name]
        if exact:
            return exact
        out = []
        for k, p in enumerate(model.parts):
            n = p.name
            if n.startswith(name + "_") or (n.startswith(name) and n[len(name) :].isdigit()):
                out.append(k)
        return out

    def _part_pts(self, inst, name: str, T: float, pts: list) -> tuple[dict, np.ndarray]:
        """Adds a sample of whole triangles of the named parts, in world space at T (homogeneous rows), to pts."""
        st = self.state(inst, T)
        m0 = self.inst_matrix(inst, {**st, "vis": 1.0})
        for k in self.part_names(inst.model, name):
            p = inst.model.parts[k]
            local, _, _ = self.part_local(p, k, st, T)
            tri = p.geo.pos.reshape(-1, 3, 3)
            tri = tri[:: max(1, len(tri) // 400)].reshape(-1, 3).astype(np.float64)  # whole triangles (a sample)
            pts.append(np.hstack([tri, np.ones((len(tri), 1))]) @ (m0 @ local).T.astype(np.float64))
        return st, m0

    def part_box(self, oid: str, name: str, T: float, margin: bool = True) -> tuple[np.ndarray, np.ndarray] | None:
        """World box of a machine's part (where it is NOW, moving parts included) or of a named anchor point."""
        insts = self.groups.get(oid)
        if not insts:
            return None
        inst = insts[0]
        pts, hang = [], None
        st, m0 = self._part_pts(inst, name, T, pts)
        for k in self.part_names(inst.model, name):
            p = inst.model.parts[k]
            mos = p.motion if isinstance(p.motion, list) else [p.motion] if p.motion else []
            if any(mo.get("type") == "stretch" for mo in mos):  # a hanging rope: its pivot end is fixed
                hang = (m0 @ np.append(np.asarray(p.pivot, np.float32), 1.0))[:3]
        if pts:
            P = np.concatenate(pts)[:, :3]
            lo, hi = P.min(0), P.max(0)
            ext = hi - lo
            ax = int(np.argmax(ext))
            rest = max(float(np.sort(ext)[1]), 0.3)
            spans = P[:, ax].reshape(-1, 3)  # each triangle covers [min, max] along the long axis
            bins = np.linspace(float(lo[ax]), float(hi[ax]) + 1e-6, 25)
            mid = (bins[:-1] + bins[1:]) / 2
            covered = ((spans.min(1)[None, :] <= mid[:, None]) & (spans.max(1)[None, :] >= mid[:, None])).any(1)
            solid_along = float(covered.mean())  # a rope fills its length; two brake blocks 2 m apart don't
            if margin and ext[ax] > 3.5 * rest and solid_along > 0.6:  # a long rope / rail / cable: frame a piece
                win = max(3.0 * rest, 0.18 * float(ext[ax]))
                if hang is not None:  # the end that holds the load (the car), away from the fixed end
                    c0 = lo[ax] + win / 2 if abs(hang[ax] - hi[ax]) < abs(hang[ax] - lo[ax]) else hi[ax] - win / 2
                else:
                    c0 = (lo[ax] + hi[ax]) / 2
                if hang is not None or ax == 1:  # ropes and cables hang: a piece; a shaft or a rail: all of it
                    lo, hi = lo.copy(), hi.copy()
                    lo[ax], hi[ax] = c0 - win / 2, c0 + win / 2
        elif name in inst.model.anchors:
            a = self.anchor(oid, name, T)
            r = max(min(0.08, inst.radius * 0.4), inst.radius * 0.18)
            lo, hi = a - r, a + r
        else:
            return None
        if not margin:
            return lo, hi
        c, half = (lo + hi) / 2, (hi - lo) / 2  # room around it: the part and what it works with stay readable
        floor = min(
            inst.radius * 0.22, 0.35 + 0.6 * float(np.max(half))
        )  # thin parts get some context, not a whole wall
        whole = (inst.hi - inst.lo) / 2 * inst.scale  # a part as big as its object (a diaphragm): no extra room
        # (a fifth of a small object, not half: an ear's 13 mm cochlea was framed as a 48 mm cube, tiny in the shot)
        half = np.maximum(np.minimum(half * 1.6, np.maximum(half, whole)), max(min(0.06, inst.radius * 0.2), floor))
        return c - half, c + half

    def label_point(self, i: int, lb: dict, T: float) -> np.ndarray:
        """Where a label points: at its part (named in the label, or the part the camera is on), else the object."""
        oid = lb["target"]
        insts = self.groups.get(oid)
        part = lb.get("part", "")
        if insts and not part:
            model = insts[0].model
            words = {w.lower().rstrip("s") for w in str(lb.get("text", "")).replace("-", " ").split() if len(w) > 2}
            for p in model.parts:  # "Sheave" → the sheave, "Spark plug" → spark1
                stem = p.name.rstrip("0123456789").lower()
                if stem and (stem in words or stem.rstrip("s") in words or stem.split("_")[0] in words):
                    part = stem
                    break
            if not part and self._target(i) == oid and self._cam_part(i):
                part = self._cam_part(i)
        if part and insts:
            box = self.part_box(oid, part, T, margin=False)
            if box is not None:
                lo, hi = box
                return np.array(
                    [(lo[0] + hi[0]) / 2, hi[1] + max(0.03, 0.06 * float(np.max(hi - lo))), (lo[2] + hi[2]) / 2]
                )
        return self.anchor(oid, "label", T)

    def _cam_part(self, i: int) -> str:
        return str(self.scenes[i]["plan"]["camera"].get("part") or "")

    def _scene_part(self, i: int, oid: str) -> str:
        """The part shot i's camera is on, if it looks at this object."""
        if not 0 <= i < len(self.scenes):
            return ""
        cam = self.scenes[i]["plan"]["camera"]
        return str(cam.get("part") or "") if cam.get("target") == oid else ""

    def inst_matrix(self, inst: Inst, st: dict) -> np.ndarray:
        m = np.eye(4, dtype=np.float32)
        s = inst.scale * st["scale"] * max(0.0, st["vis"])
        m[:3, :3] = rot_matrix(0, st["yaw"], 0) * s
        sq = st.get("squash", 1.0)
        if sq != 1.0:  # squash and stretch keep the volume: flatter is wider (about its base: nothing sinks)
            m[:3, :3] = m[:3, :3] @ np.diag([1 / math.sqrt(sq), sq, 1 / math.sqrt(sq)]).astype(np.float32)
        m[:3, 3] = st["pos"] + st["shake"] + np.array([0, st["bob"] + st.get("drop", 0.0), 0])
        return m

    def group_box(self, oid: str, T: float | None = None, insts=None, landed: bool = False) -> tuple[np.ndarray, np.ndarray]:
        from .decor import inst_box  # noqa: PLC0415

        los, his = [], []
        for inst in insts if insts is not None else self.groups.get(oid, []):
            if T is None:
                lo, hi = inst_box(inst)
            else:
                st = self.state(inst, T)
                lo, hi = inst_box(inst, st["pos"], st["yaw"], st["scale"])
                if not landed:  # (landed: where a falling thing will land, the spot a shot frames)
                    lo, hi = lo + [0, st.get("drop", 0.0), 0], hi + [0, st.get("drop", 0.0), 0]
            los.append(lo)
            his.append(hi)
        if not los:
            return np.zeros(3), np.ones(3)
        return np.min(los, 0), np.max(his, 0)

    def _sub_box(self, oid: str, T: float) -> tuple[np.ndarray, np.ndarray]:
        """A long group (a row of 10 cows) is framed by its middle 3: the row runs out of the picture, like a real shot."""
        insts = self.groups.get(oid, [])
        if len(insts) > 3:  # the 3 closest to the middle (rows, grids and scatters alike)
            mid = np.mean([i.pos for i in insts], 0)
            insts = sorted(insts, key=lambda i: float(np.linalg.norm(i.pos - mid)))[:3]
        return self.group_box(oid, T, insts, landed=True)  # a drop falls INTO the picture and lands in it

    def focus_ids(self, i: int) -> list[str]:
        """What shot i is about: the camera's subject + the things its line acts on or labels nearby.
        A comparison table: everything on it, side by side."""
        sc = self.scenes[i]
        tgt = self._target(i)
        ids = [tgt]
        area = next((a for a in self.plan["areas"] if a["id"] == self.groups[tgt][0].area), {})
        if area.get("setting") == "table":
            return [o["id"] for o in self.plan["objects"] if o["area"] == area["id"] and o["id"] in self.groups]
        if self._cam_part(i):
            return ids
        T = sc["start"] + sc["dur"] * 0.6
        lo, hi = self._sub_box(tgt, T)
        c = (lo + hi) / 2
        named = [{"target": oid} for oid, _ in self.named_props(i)]  # what the line names is framed too
        for a in sc["plan"]["actions"] + sc["plan"]["labels"] + named:
            oid = a["target"].split(".")[0]
            if oid in ids or oid not in self.groups or oid in getattr(self, "env_ids", ()):
                continue
            if self.groups[oid][0].area != self.groups[tgt][0].area:
                continue
            l2, h2 = self._sub_box(oid, T)
            if np.linalg.norm((l2 + h2) / 2 - c) > 9.0 or a.get("do") in ("flow", "sparks", "move"):
                continue
            u_lo, u_hi = np.minimum(lo, l2), np.maximum(hi, h2)  # only if the subject stays big in the picture
            if float((u_hi - u_lo)[[0, 2]].max()) <= 1.5 * max(float((hi - lo)[[0, 2]].max()), 1.0):
                ids.append(oid)
                lo, hi = u_lo, u_hi
        return ids

    def _needed(self, i: int) -> set:
        """Every object shot i's story uses: its subject, what it acts on, points to or labels, what its line names
        (people when it talks about someone), and what those are mounted on or carry."""
        cache = self.__dict__.setdefault("_needed_c", {})
        if i not in cache:
            from ..validate_plan import PEOPLE  # noqa: PLC0415
            from . import plan as P  # noqa: PLC0415
            from .logic import ROUTED  # noqa: PLC0415

            sc = self.scenes[i]
            out = set(self._focus[i])
            for a in sc["plan"]["actions"] + sc["plan"]["labels"]:
                for ref in (a.get("target"), a.get("to")):
                    if isinstance(ref, str):
                        out.add(ref.split(".")[0])
            text = " ".join(w["w"] for w in sc["words"])
            people = any(word_norm(w["w"]) in PEOPLE for w in sc["words"])
            for o in self.plan["objects"]:
                if (
                    P.named_at(text, o["id"])
                    or P.named_at(text, o["asset"])
                    or o["asset"] in ROUTED
                    or people
                    and o["asset"] in PEOPLE_ASSETS
                ):
                    out.add(o["id"])
            for child, (parent, _) in self.mounts.items():  # a car around its engine, a rider in its car
                if child in out or parent.oid in out:
                    out |= {child, parent.oid}
            cache[i] = out
        return cache[i]

    def named_props(self, i: int) -> list[tuple[str, tuple]]:
        """[(object id, (word index, word))]: the other objects in the filmed area that shot i's line names, by id or
        kind (“the candy bar” = id 'bar'). People are left to `checker.people_problems`."""
        from . import plan as P  # noqa: PLC0415

        sc, tgt = self.scenes[i], self._target(i)
        text = " ".join(w["w"] for w in sc["words"])
        out = []
        for o in self.plan["objects"]:
            g = self.groups.get(o["id"])
            if o["id"] == tgt or not g or g[0].area != self.groups[tgt][0].area or o["asset"] in PEOPLE_ASSETS:
                continue
            hit = next((h for h in (P.named_at(text, o["id"]), P.named_at(text, o["asset"])) if h), None)
            if hit is not None and hit[0] < len(sc["words"]):
                out.append((o["id"], hit))
        return out

    def focus_box(self, i: int, T: float) -> tuple[np.ndarray, np.ndarray]:
        part = self._cam_part(i)
        if part:  # the camera looks at one part of the machine (the car of an elevator, a piston, the sheave)
            box = self.part_box(self._target(i), part, T)
            model = self.groups[self._target(i)][0].model
            ks = self.part_names(model, part)
            if box is not None and ks and model.parts[ks[0]].kind == "blade" and self.size[1] > self.size[0]:
                c, half = (box[0] + box[1]) / 2, (box[1] - box[0]) / 2  # a tall frame: a rotor's tips sweep out of
                half[np.argsort(half)[1:]] *= 0.55  # the picture (an 11 m disc framed whole left the helicopter tiny)
                return c - half, c + half
            if box is not None:
                return box
        boxes = [self._sub_box(oid, T) for oid in self._focus[i]]
        return np.min([b[0] for b in boxes], 0), np.max([b[1] for b in boxes], 0)

    def then_box(self, i: int, T: float):
        """The second part shot i glides to: where it is at T in a follow shot (a passenger rides up with the car,
        the motor stays on the roof), else where it was on its word. None without a glide."""
        th = self._cams[i].get("then")
        if not th:
            return None
        box = self.part_box(self._cams[i]["target"], th[3], T) if th[3] else None
        return box if box is not None else (th[1], th[2])

    def _target(self, i: int) -> str:
        t = self.scenes[i]["plan"]["camera"]["target"]
        return t if t in self.groups else next(iter(self.groups))

    def fit(self, lo, hi, az: float, el: float, fov: float, fill: float) -> tuple[np.ndarray, np.ndarray]:
        """(eye, look-at) so the box fills `fill` of the safe area and sits in its middle, seen from (az, el)."""
        W, H = self.size
        c = (np.asarray(lo, np.float64) + np.asarray(hi, np.float64)) / 2
        corners = np.array(
            [[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], np.float64
        )
        ra, re = math.radians(az), math.radians(el)
        v = np.array([math.sin(ra) * math.cos(re), math.sin(re), math.cos(ra) * math.cos(re)])
        fwd = -v
        right = np.cross(fwd, [0.0, 1.0, 0.0])
        right /= max(np.linalg.norm(right), 1e-9)
        up = np.cross(right, fwd)
        tv = math.tan(math.radians(fov) / 2)
        th = tv * W / H
        rel = corners - c
        rx, ry, rz = rel @ right, rel @ up, rel @ fwd
        top, bottom = safe_band(self.size, float(np.ptp(rx)), float(np.ptp(ry)))
        half_h = 1 - top - bottom  # usable half height in screen units (-1..1)
        y_mid = 1 - 2 * (top + half_h / 2)

        def size(d):  # at fill = FILL: 68 % of the width (60-75 %), at most 92 % of the safe height
            depth = d + rz
            x, y = rx / (depth * th), ry / (depth * tv)
            return max((x.max() - x.min()) / 2 / W_DIV, (y.max() - y.min()) / 2 / (half_h * H_DIV)), x, y

        gap = min(0.3, 0.5 * float(np.max(np.asarray(hi) - np.asarray(lo))) + 0.01)  # a key: 3 cm off, not 30
        a, b = float(max(-rz.min(), 0.0) + gap), 600.0
        for _ in range(40):  # bigger distance = smaller subject
            m = (a + b) / 2
            if size(m)[0] > fill:
                a = m
            else:
                b = m
        d = b
        _, x, y = size(d)
        shift = right * ((x.max() + x.min()) / 2) * d * th + up * ((y.max() + y.min()) / 2 - y_mid) * d * tv
        return c + v * d + shift, c + shift

    def anchor(self, oid: str, name: str, T: float) -> np.ndarray:
        insts = self.groups.get(oid, [])
        if not insts:
            return np.zeros(3)
        if len(insts) > 1 and name == "label":
            lo, hi = self.group_box(oid, T)
            return np.array([(lo[0] + hi[0]) / 2, hi[1] + 0.5, (lo[2] + hi[2]) / 2])
        inst = insts[0]
        st = self.state(inst, T)
        a = np.asarray(inst.model.anchors.get(name, inst.model.anchors.get("center", (0, 1, 0))), np.float32)
        return (self.inst_matrix(inst, {**st, "vis": 1.0}) @ np.append(a, 1.0))[:3]

    def _carriers(self, inst, T: float) -> dict:
        """{part index: 0-0.65}: solid parts a running flow goes through turn see-through while it runs (signals drawn
        inside a solid optic nerve were never seen); never fully: a vacuum's filmed wand vanished, its hose left rings."""
        out = {}
        for e in self.events_of.get(inst.oid, ()):
            if e.do != "flow" or not e.params.get("path") or not (e.start <= T < e.end):
                continue
            f = smoother(min(1.0, (T - e.start) / 0.6))
            f *= min(1.0, max(0.0, (e.end - T) / 0.35)) if e.end != math.inf else 1.0
            for k in self._path_parts(inst.model, e.params["path"]):
                out[k] = max(out.get(k, 0.0), 0.65 * f)  # a glassy tube with the flow inside
        return out

    def _path_parts(self, model, name: str) -> list:
        """The solid parts that hold most of a path (a nerve around its signals, a wall around its pipe)."""
        cache = self.__dict__.setdefault("_path_parts_cache", {})
        if (id(model), name) not in cache:
            pts = np.asarray(model.paths.get(name) or [], np.float64)
            out = []
            if len(pts) >= 2:
                s = np.concatenate([a + (b - a) * np.linspace(0, 1, 8, endpoint=False)[:, None] for a, b in zip(pts[:-1], pts[1:])])
                for k, p in enumerate(model.parts):
                    if p.shell or not p.geo.tris or p.opacity < 0.6 or p.kind in ("light", "flame", "liquid", "beam"):
                        continue
                    lo, hi = p.geo.bounds()
                    near = s[np.all((s > lo) & (s < hi), axis=1)]
                    if len(near) > 0.3 * len(s) and p.geo.closed() and np.mean([_inside(p.geo, q) for q in near]) * len(near) > 0.3 * len(s):
                        out.append(k)  # (inside its solid, not just its box: an eyeball's wall holds no signal)
            cache[(id(model), name)] = out
        return cache[(id(model), name)]

    def path_world(self, oid: str, T: float, name: str = "flow") -> list | None:
        inst = self.groups[oid][0]
        path = inst.model.paths.get(name)
        if not path:
            return None
        m = self.inst_matrix(inst, {**self.state(inst, T), "vis": 1.0})
        return [(m @ np.append(np.asarray(p, np.float32), 1.0))[:3] for p in path]

    # ------------------------------------------------------------------ camera
    def _cam_spec(self, i: int) -> dict:
        sc = self.scenes[i]
        cam = sc["plan"]["camera"]
        tgt = self._target(i)
        lo, hi = self.focus_box(i, sc["start"] + sc["dur"] * 0.6)
        if self._cam_part(i) and cam["move"] not in ("follow", "hero", "macro"):
            # a part that moves (a gripper on a swinging arm, a piston): its whole sweep is in the picture, so it
            # never leaves the frame (a camera chasing a fast part would shake)
            for f in (0.15, 0.3, 0.45, 0.75, 0.9, 1.0):
                b = self.focus_box(i, sc["start"] + sc["dur"] * f)
                lo, hi = np.minimum(lo, b[0]), np.maximum(hi, b[1])
        track = ""
        if cam["move"] == "hero":
            hp = self.hero_parts(i, sc["start"] + sc["dur"] * 0.6)
            if hp is not None:
                lo, hi = hp[2], hp[3]
        elif cam["move"] == "macro" and self._cam_part(i):  # ONE spark, not all four across the engine
            model = self.groups[tgt][0].model
            ks = self.part_names(model, self._cam_part(i))
            # framed as it is when the shot starts (a rope that snaps later whips OUT of this box: we watch it go)
            b = self.part_box(tgt, model.parts[ks[0]].name, sc["start"] + sc["dur"] * 0.1, margin=False) if ks else None
            if b is not None and len(model.parts[ks[0]].boxes or ()) > 1:  # pieces merged in one part (three leaves
                inst, T0, p0 = self.groups[tgt][0], sc["start"] + sc["dur"] * 0.1, model.parts[ks[0]]  # round a crown,
                st0 = self.state(inst, T0)  # 14 m away): the first piece alone
                mk = (self.inst_matrix(inst, {**st0, "vis": 1.0}) @ self.part_local(p0, ks[0], st0, T0)[0]).astype(np.float64)
                a, z = p0.boxes[0]
                c8 = np.array([[x, y, w, 1.0] for x in (a[0], z[0]) for y in (a[1], z[1]) for w in (a[2], z[2])]) @ mk.T
                b = (c8[:, :3].min(0), c8[:, :3].max(0))
            if b is not None:
                mlo, mhi = model.bounds()
                big = float(np.max(mhi - mlo)) * self.groups[tgt][0].scale  # (5 cm at least, a third of a small
                g = max(min(0.05, 0.3 * big), 0.12 * big)  # thing at most: an ear's hair cells were lost in a 5 cm view)
                ext = b[1] - b[0]
                if float(np.max(ext)) > 6 * max(float(np.sort(ext)[1]), 1e-3):  # a rope (long one way only, not a
                    # flat disc): its lower (load) end only
                    k = int(np.argmax(ext))
                    b = (b[0].copy(), b[1].copy())
                    b[1][k] = b[0][k] + max(0.6, 4 * float(np.sort(ext)[1]))
                c = (b[0] + b[1]) / 2
                half = np.maximum((b[1] - b[0]) / 2, min(g / 2, 0.04 + 0.25 * float(np.max(b[1] - b[0]))))
                lo, hi = c - half, c + half
                track = self._slow_part(tgt, model.parts[ks[0]].name, i, float(np.max(half))) if ks else ""
        az = cam.get("angle", 25.0 + 15 * ((i * 7) % 5 - 2))
        el = cam.get("height", 22.0)
        ext = hi - lo
        tags = set(getattr(assets.REGISTRY.get(self.groups[tgt][0].asset), "tags", []))
        if "cutaway" in tags and "angle" not in cam:  # a machine is designed to be seen (and cut) from its front
            az += self.groups[tgt][0].rot
        la = self._long_axis(self.groups[tgt][0].model)
        tall = self.size[1] > self.size[0]
        if cam["move"] == "cutaway" and "angle" not in cam and la is not None:  # a long body is cut lengthwise:
            az = self.groups[tgt][0].rot + (70.0 if la == 2 else 20.0)  # filmed from its 3/4 side, not its nose
            if tall:  # (a tall frame: nearer its length and higher, so it runs up the picture instead of shrinking)
                az, el = self.groups[tgt][0].rot + (40.0 if la == 2 else 50.0), max(el, 30.0)
        if "symbol" in tags and not self._cam_part(i):  # counters, signs, scales, charts: read them face-on
            az = cam.get("angle", 8.0 + 6 * ((i % 3) - 1)) + self.groups[tgt][0].rot
            el = min(cam.get("height", 12.0), 16.0)
        if self._cam_part(i) and "height" not in cam and self._sunk(tgt, self._cam_part(i)):
            el = max(el, 50.0)  # a lake between hills, a river between banks: from above, not through the hills
        if tags & {"animal", "people"}:
            el = min(max(el, 6.0), 20.0)  # animals and people: from the side or 3/4, never from above
        elif "vehicle" in tags:
            el = min(el, 30.0)
        elif self.size[1] > self.size[0] and max(ext[0], ext[2]) > 2.2 * max(ext[1], 0.5):
            el = max(el, 36.0)  # a wide, low subject in a tall frame: look down more, so the place fills the picture
        flat = "height" not in cam and self._flat(self.groups[tgt][0].model)
        if flat:  # a flat thing (a zipper on a table, a board, a phone): from above, never edge-on
            el = max(el, 40.0)
        keys = [sc["start"] + self.at_time(i, k.get("at"), 0.2) for k in sc["plan"]["keywords"]]
        area = self.groups[tgt][0].area
        area_of = next((a for a in self.plan["areas"] if a["id"] == area), {})
        micro = any(a.get("micro") and a["id"] == area for a in self.plan["areas"])
        fill = FILL_MOVES.get(cam["move"], FILL) * min(1.25, max(0.8, cam.get("zoom", 1.0) ** 0.5))
        if cam["move"] in ("hero", "macro") and not flat:
            el = min(el, 18.0)
        part = self._cam_part(i)
        if part and "angle" not in cam:  # a wheel / pulley / governor: look at its face, not its edge
            model = self.groups[tgt][0].model
            ks = self.part_names(model, part)
            mos = [
                mo
                for k in ks[:1]
                for mo in (
                    model.parts[k].motion
                    if isinstance(model.parts[k].motion, list)
                    else [model.parts[k].motion]
                    if model.parts[k].motion
                    else []
                )
            ]
            if any(mo.get("type") == "spin" for mo in mos) or (ks and model.parts[ks[0]].kind in ("wheel", "blade")):
                axis = next((mo.get("axis") for mo in mos if mo.get("type") == "spin"), model.parts[ks[0]].axis)
                if axis == "x":
                    az = self.groups[tgt][0].rot + 58.0
                elif axis == "z":
                    az = self.groups[tgt][0].rot + 18.0
            elif any(mo.get("type") in ("slide", "lift", "zip") and mo.get("axis") in ("x", "z") for mo in mos):
                axis = next(mo["axis"] for mo in mos if mo.get("type") in ("slide", "lift", "zip") and mo.get("axis") in ("x", "z"))
                az = self.groups[tgt][0].rot + (70.0 if axis == "z" else 20.0)  # a piston, a zipper's slider: from the side
                # of its travel (seen end-on, it slid straight at the lens and looked still)
            elif ks:  # a still flat part (a cochlea's spiral, a dial, a coin): its face (edge-on it read as a sliver)
                ext = np.max([model.parts[k].geo.bounds()[1] for k in ks], 0) - np.min(
                    [model.parts[k].geo.bounds()[0] for k in ks], 0)
                o = np.sort(ext)
                if o[0] < 0.6 * o[1] and o[1] > 0.75 * o[2]:
                    thin = int(np.argmin(ext))
                    if thin == 1:
                        el = max(el, 50.0)
                    else:
                        az = self.groups[tgt][0].rot + (58.0 if thin == 0 else 18.0)
        room = area_of.get("setting") in ("kitchen", "bathroom", "garage", "living_room", "office", "lab", "laundry")
        if part and "angle" not in cam and cam["move"] != "hero":  # film the part from its clear side
            az, el = self._clear_side(i, tgt, part, lo, hi, az, el, cam.get("fov", self.fov), min(1.0, fill), room)
        elif not part and "angle" not in cam and cam["move"] not in ("hero", "macro", "top_down"):
            named = self._label_part(i, tgt) or self._flow_part(i, tgt)  # a label or a flow: the side where it shows
            if named:
                az, el = self._clear_side(i, tgt, named, lo, hi, az, el, cam.get("fov", self.fov), min(1.0, fill), room)
        prev_look = self._looks[i - 1][0] if i > 0 else self._looks[i][0]
        cut = bool(sc["plan"].get("cut")) or (
            i > 0 and (prev_look != self._looks[i][0] or self.isolated(i) or self.isolated(i - 1))
        )
        then = None
        th = cam.get("then")
        if th and part and cam["move"] not in ("hero", "macro", "zoom_into"):
            t_then = sc["start"] + self.at_time(i, th.get("at"), 0.5)
            box = self.part_box(tgt, th["part"], t_then)
            then = (t_then, box[0], box[1], th["part"] if cam["move"] == "follow" else "") if box is not None else None
        return {
            "move": cam["move"],
            "target": tgt,
            "then": then,  # (time, lo, hi, part if it is followed): glide on to a second part when it is named
            "lo": lo,
            "hi": hi,
            "c": (lo + hi) / 2,
            "cut": cut,
            "flat": flat,
            "room": room,
            "r": max(1.2, float(np.linalg.norm(hi - lo)) / 2),
            "az": az,
            "el": el,
            "to_az": cam.get("to_angle"),
            "fov": cam.get("fov", self.fov),
            "keys": keys,
            "micro": micro,
            "fill": min(1.0, fill),
            "track": track,  # a macro on a part that slides slowly (a print head) follows it from where it was framed
        }

    def _label_part(self, i: int, tgt: str) -> str:
        """The first part of the filmed machine that this shot's labels point at ('' = none)."""
        model = self.groups[tgt][0].model
        for lab in self.scenes[i]["plan"].get("labels", []):
            oid, _, sub = str(lab.get("target", "")).partition(".")
            name = lab.get("part") or sub
            if oid == tgt and name and self.part_names(model, name):
                return name
        return ""

    def _flow_part(self, i: int, tgt: str) -> str:
        """The part where this shot's flow on the filmed machine shows (the smallest part around the middle of its
        path): a wide shot is filmed from the side where the waves, water or air are seen ('' = none)."""
        sc = self.scenes[i]
        model = self.groups[tgt][0].model
        for a in sc["plan"].get("actions", []):
            if a.get("do") != "flow" or str(a.get("target", "")).split(".")[0] != tgt:
                continue
            pts = self.path_world(tgt, sc["start"], a.get("path") or "flow")
            if not pts:
                continue
            mid, best = pts[len(pts) // 2], None
            for name in dict.fromkeys(pt.name for pt in model.parts):
                box = self.part_box(tgt, name, sc["start"], margin=False)
                if box is None or min(box[1] - box[0]) < 0.02 or not (np.all(box[0] <= mid) and np.all(mid <= box[1])):
                    continue
                vol = float(np.prod(box[1] - box[0]))
                best = (vol, name) if best is None or vol < best[0] else best
            if best:
                return best[1]
        return ""

    def _clear_side(
        self, i: int, tgt: str, part: str, lo, hi, az0: float, el: float, fov: float, fill: float, room: bool
    ) -> tuple[float, float]:
        """The camera angle near az0 from which the fewest of the machine's own solid parts stand in front of the
        part this shot is about. It moves only when that clearly shows more of the part: a motor under a washer's
        tub is filmed from the side, not through the drum and the drain pump."""
        inst = self.groups[tgt][0]
        sc = self.scenes[i]
        T = sc["start"] + 0.5 * sc["dur"]
        st = self.state(inst, T)
        try:
            inv = np.linalg.inv(self.inst_matrix(inst, {**st, "vis": 1.0}).astype(np.float64))
        except np.linalg.LinAlgError:
            return az0, el
        keep = set(self.part_names(inst.model, part))
        if st["cut"] > 0.5:  # cut open now: the outside pieces in front are cut away with the casing, not in the way
            keep |= self._outer(inst.model) - self._attached(inst.model, part)
        solid = [
            p
            for k, p in enumerate(inst.model.parts)
            if k not in keep and not p.shell and p.kind != "liquid" and p.opacity >= 0.6
        ]
        box = self.part_box(tgt, part, T, margin=False) or (lo, hi)
        c, half = (np.asarray(box[0], np.float64) + box[1]) / 2, (np.asarray(box[1], np.float64) - box[0]) / 2 * 0.7
        pts = [c] + [c + half * np.array([sx, sy, sz]) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        pts = [(inv @ np.append(q, 1.0))[:3] for q in pts]
        if not solid:
            return az0, el
        own = np.concatenate([inst.model.parts[k].geo.pos for k in self.part_names(inst.model, part)] or [np.zeros((1, 3))])
        olo, ohi = own.min(0), own.max(0)
        oc, oh = (olo + ohi) / 2, (ohi - olo) / 2
        twin = next((a for a in range(3) if oh[a] > 0.1 and not np.any(np.abs(own[:, a] - oc[a]) < 0.25 * oh[a])), None)
        groups = [pts]
        if twin is not None:  # a pair on both sides (coupling rods, cylinders): one side seen whole is enough (aimed
            on = own[np.linspace(0, len(own) - 1, 24).astype(int)]  # at its own vertices: box corners fell in the wheels)
            groups = [[q for q in on if (q[twin] - oc[twin]) * sg > 0] for sg in (-1, 1)]

        def spins(p) -> bool:
            return any(m.get("type") == "spin" for m in (p.motion if isinstance(p.motion, list) else [p.motion] if p.motion else []))

        sweeps = [_sweep_box(p) for p in solid if spins(p)]  # wheel spokes turn: their whole disc is in the way
        still = [p for p in solid if not spins(p)]
        tris = (  # real triangles: a bent hose's box covers half the machine, its triangles don't
            np.concatenate([p.geo.pos.reshape(-1, 3, 3) for p in still]).astype(np.float64) if still else np.zeros((0, 3, 3))
        )

        def blocked(a: float, e: float = el) -> float:
            eye, _ = self.fit(lo, hi, a, e, fov, fill)
            e = (inv @ np.append(eye, 1.0))[:3]
            return min(sum(_seg_hits(e, q, tris) or any(_seg_box(e, q, *b) for b in sweeps) for q in g) / max(len(g), 1)
                       for g in groups if g)

        from .decor import inst_box  # noqa: PLC0415

        blo = inst_box(inst)[0]

        def ok(a: float) -> bool:  # a room's open side, or a close camera still in front of the back wall (a few cm
            # behind the machine) and inside the left wall (a hot brake disc filmed from its open inner side)
            if not room or -5.0 <= a <= 95.0:
                return True
            eye = self.fit(lo, hi, a, el, fov, fill)[0]
            return bool(eye[2] >= blo[2] - 0.05 and eye[0] >= blo[0] - 1.0)

        def norm(a: float) -> float:
            a = (a + 180.0) % 360.0 - 180.0
            return a if ok(a) else min(95.0, max(-5.0, a))

        start = norm(az0)
        here = blocked(start)
        if here < 0.3:
            return az0, el
        best, best_s = start, here
        for d in (25, -25, 50, -50, 75, -75, 100, -100, 130, -130, 180):
            a = (az0 + d + 180.0) % 360.0 - 180.0
            if not ok(a):
                continue
            s = blocked(a)
            if s < best_s - 0.05:
                best, best_s = a, s
        best = best if here - best_s >= 0.25 else az0
        best_s = blocked(best)
        best_e = el
        if best_s >= 0.3:  # hidden from every side at this height (a hot end under its fan duct): lower, or higher
            for e in (45.0, 70.0) if self._flat(inst.model) else (4.0, 45.0):  # (a flat watch edge-on: a sliver)
                s = blocked(best, e)
                if s < best_s - 0.25:
                    best_e, best_s = e, s
        return best, best_e

    def _cam_path(self, i: int, t: float) -> tuple[np.ndarray, np.ndarray, float]:
        """Every move is framed from the subject's box (fit), then moves a little: every shot has motion."""
        sp = self._cams[i]
        du = self.scenes[i]["dur"]
        u = min(1.0, max(0.0, t / max(du, 1e-3)))
        mv = sp["move"]
        lo, hi = sp["lo"], sp["hi"]
        az, el, k = sp["az"], sp["el"], 1.0  # k > 1 = further than the fit, < 1 = closer
        if mv == "orbit":
            az = az + ((sp["to_az"] - sp["az"]) if sp["to_az"] is not None else 32) * ease(u)
        elif mv == "push_in":
            k = 1.2 - 0.3 * ease_out(u)
            az += 8 * u
        elif mv == "pull_out":
            k = 0.78 + 0.32 * ease(u)
            az -= 12 * u
        elif mv == "reveal":
            k = 0.8 + 0.35 * ease(u)
            el = 6 + (el - 6) * ease(u)
        elif mv == "fly_over":
            span = 40 if self.calm else 70
            az = az - span / 2 + span * ease(u)
            el = max(40.0, min(el, 60.0))  # (a lake between hills: higher, it looks down into the valley)
        elif mv == "top_down":
            el = 66
            az += 22 * u
        elif mv == "close_up":
            k = 1.05 - 0.12 * ease_out(u)
            el = el if sp.get("flat") else min(el, 16)
            az += 14 * u
        elif mv == "low_angle":
            el = 30 if sp.get("flat") else 7  # (a flat watch from 7° up: a thin edge)
            k = 1.0 - 0.1 * u
        elif mv == "follow":
            lo, hi = self.focus_box(i, self.scenes[i]["start"] + t)
            az += 10 * u
        elif mv == "cutaway":
            az += 24 * u
            el = el if sp.get("flat") else 24
        elif mv == "static":
            k = 1.0 - 0.06 * u
            az += 5 * u
        elif mv == "hero":  # one part alone, cut in half: a slow turn and a gentle push in
            k = 1.08 - 0.1 * ease(u)
            az += 18 * ease(u)
        elif mv == "macro":  # extreme close-up: almost still, a slow creep in
            k = 0.95 - 0.12 * ease(u)
            az += 6 * u
        az += MIN_TURN * t * (-1.0 if mv == "pull_out" else 1.0)  # a slow creep: no still picture longer than 3 s
        punch = 0.025 if self.calm else 0.05
        for tk in sp["keys"]:  # punch-in on key words (gentle in explainers)
            dt = self.scenes[i]["start"] + t - tk
            if 0 <= dt < 1.2:
                k *= 1 - punch * math.sin(min(1.0, dt / 0.25) * math.pi / 2) * math.exp(-dt * 1.6)
        if sp.get("then"):  # on the word that names the second part, glide over to it (arrives ~0.5 s later)
            t2 = sp["then"][0]
            lo2, hi2 = self.then_box(i, self.scenes[i]["start"] + t)
            w = smoother(min(1.0, max(0.0, (self.scenes[i]["start"] + t - t2 + 0.1) / 0.6)))
            lo, hi = lo + (lo2 - lo) * w, hi + (hi2 - hi) * w
        if mv != "follow":  # the subject walks, drives or falls: the camera glides with it (a touch behind)
            off = self._track(i, t)
            lo, hi = lo + off, hi + off
        if sp.get("room"):  # a room set is open at the front and the right: never film it from behind a wall
            a = (az + 180.0) % 360.0 - 180.0
            az = min(95.0, max(-5.0, a))
        if getattr(self.groups[sp["target"]][0], "support", "") == "ceiling":
            el = -max(10.0, min(abs(el), 35.0))  # a ceiling fan or lamp: from below, looking up (moves assume a floor)
        eye, tgt = self.fit(lo, hi, az, el, sp["fov"], sp["fill"])
        eye = tgt + (eye - tgt) * k * sp.get("kfix", 1.0)  # (kfix: the framing check's own correction)
        if mv == "zoom_into":  # dive toward the cut-open tank at the end of the shot (stops before the wall; the
            q = 0.53 * ease(max(0.0, (u - 0.62) / 0.38))  # next shot crossfades in from here)
            inside = self.anchor(sp["target"], "inside", self.scenes[i]["start"] + t)
            tgt2 = tgt + (inside - tgt) * ease(q)
            eye = tgt2 + (eye - tgt) * (1.0 - 0.85 * (q * q * (3 - 2 * q)))
            tgt = tgt2
        eye[1] = max(eye[1], min_eye(lo, hi))
        ceil = self._ceiling(sp["target"])
        if ceil is not None:  # a ceiling fan: filmed from under its ceiling, never through it from above
            eye[1] = min(eye[1], ceil)
        return eye, tgt, sp["fov"]

    def _where(self, i: int, T: float) -> np.ndarray:
        """Where the shot's subject is at T (its middle few members: a herd, a fleet), sampled 20 times a second."""
        cache = self.__dict__.setdefault("_where_cache", {})
        k = T * 20.0
        k0 = math.floor(k)
        out = []
        for kk in (k0, k0 + 1):
            if (i, kk) not in cache:  # (a fall is not followed: we watch it land)
                sp = self._cams[i]
                b = self.part_box(sp["target"], sp["track"], kk / 20.0, margin=False) if sp.get("track") else None
                insts = self.groups[sp["target"]][:3]
                cache[i, kk] = (b[0] + b[1]) / 2 if b is not None else np.mean(
                    [np.asarray(self.state(x, kk / 20.0)["pos"], np.float64) for x in insts], 0)  # fmt: skip
            out.append(cache[i, kk])
        return out[0] + (out[1] - out[0]) * (k - k0)

    def _track(self, i: int, t: float) -> np.ndarray:
        """How far the camera has to slide at time t of shot i to keep a moving subject where it was framed (at 60 %
        of the shot). It eases in behind the subject (a smooth average of the last 0.3 s), like an operator: a stop
        ends in a soft catch-up, never a jerk."""
        cache = self.__dict__.setdefault("_tracks", {})
        sc = self.scenes[i]
        if i not in cache:
            f = 0.1 if self._cams[i].get("track") else 0.6  # (a macro is framed as its shot starts)
            a, b = self._where(i, sc["start"]), self._where(i, sc["start"] + sc["dur"])
            ref = self._where(i, sc["start"] + sc["dur"] * f)
            moves = bool(self._cams[i].get("track")) or float(np.linalg.norm(b - a)) > 0.02 or float(
                np.linalg.norm(ref - a)) > 0.02  # fmt: skip (a print head can slide away and back by the end)
            cache[i] = self._smooth_where(i, sc["start"] + sc["dur"] * f) if moves else None
        ref = cache[i]
        if ref is None:
            return np.zeros(3)
        return self._smooth_where(i, sc["start"] + t) - ref

    def _slow_part(self, oid: str, name: str, i: int, half: float) -> str:
        """`name` when the part wanders out of a macro's frame but slowly enough to follow without shaking (moves
        under 30 % of the frame in 0.2 s); '' for a still part or a fast one (a piston: the frame stays put)."""
        sc = self.scenes[i]
        if any(e.do == "snap" and e.scene == i for e in self.events):
            return ""  # a snapped rope whips away: we watch it go
        cs = []
        for T in np.arange(sc["start"], sc["start"] + sc["dur"], 0.1):
            b = self.part_box(oid, name, float(T), margin=False)
            if b is None:
                return ""
            cs.append((b[0] + b[1]) / 2)
        cs = np.asarray(cs)
        far = float(np.max(np.linalg.norm(cs - cs[0], axis=1)))
        quick = float(np.max(np.linalg.norm(cs[2:] - cs[:-2], axis=1))) if len(cs) > 2 else 0.0
        return name if far > 0.5 * half and quick < 0.6 * half else ""

    def _smooth_where(self, i: int, T: float) -> np.ndarray:
        lags = np.linspace(0.0, 0.3, 4)
        w = 1.0 - lags / 0.4  # recent moments count more (a triangle filter)
        return np.sum([self._where(i, T - lag) * wk for lag, wk in zip(lags, w)], 0) / w.sum()

    def _ceiling(self, oid: str) -> float | None:
        """How high the camera may go in the room of `oid` when something there hangs from the ceiling."""
        from .decor import inst_box  # noqa: PLC0415

        cache = self.__dict__.setdefault("_ceil_cache", {})
        if oid not in cache:
            area = self.groups[oid][0].area if oid in self.groups else None
            tops = [inst_box(x)[1][1] for x in self.insts if getattr(x, "support", "") == "ceiling" and x.area == area]
            cache[oid] = float(min(tops)) - 0.2 if tops else None
        return cache[oid]

    # ------------------------------------------------------------------ framing check (Part 15)
    def framing_problems(self, i: int) -> list[str]:
        """How shot i frames what its line talks about, measured on the camera path itself (no picture needed), at
        the start, middle and end of the shot: 'behind' (not in front of the camera), 'cut_off' (outside the safe
        area: under the captions or the app buttons), 'small' (under 30 % of the frame), 'low' (camera under the
        floor), 'blocked' (another solid object between the camera and the subject), 'own_front' (a big part of the
        filmed object itself in front of the filmed part)."""
        from .gl import project_points  # noqa: PLC0415
        from .logic import ROUTED  # noqa: PLC0415

        sp = self._cams[i]
        if sp["move"] in ("hero", "macro", "zoom_into") or self.isolated(i) in ("hero", "macro"):
            return []  # one part alone / a dive inside: framed on purpose
        sc = self.scenes[i]
        W, H = self.size
        fl = self.flight(i)
        out = set()
        for u in (0.15, 0.55, 0.95):
            t = fl + (sc["dur"] - fl) * u
            eye, tgt, fov = self._cam_path(i, t)
            lo, hi = (sp["lo"], sp["hi"]) if sp["move"] != "follow" else self.focus_box(i, sc["start"] + t)
            corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
            pts = project_points(eye, tgt, fov, (W, H), corners)
            if self._cam_part(i):  # where the part really is now (a gripper on a swinging arm can leave the frame)
                nlo, nhi = self.focus_box(i, sc["start"] + t)
                c = project_points(eye, tgt, fov, (W, H), ((nlo + nhi) / 2)[None, :])[0]
                if c[2] <= 0.05 or not (0.0 < c[0] < W and 0.0 < c[1] < H):
                    out.add("cut_off")
            front = pts[pts[:, 2] > 0.05]
            if eye[1] < 0.85 * min_eye(lo, hi):
                out.add("low")
            if len(front) < 8:
                out.add("behind")
                continue
            x0, x1 = float(front[:, 0].min()), float(front[:, 0].max())
            y0, y1 = float(front[:, 1].min()), float(front[:, 1].max())
            if max((x1 - x0) / W, (y1 - y0) / H) < 0.3:
                out.add("small")
            top, bottom = safe_band((W, H), x1 - x0, y1 - y0)
            if sp["move"] != "close_up" and (
                x0 < -0.03 * W or x1 > 1.03 * W or y0 < (top - 0.04) * H or y1 > (1 - bottom + 0.04) * H
            ):
                out.add("cut_off")
            if u == 0.55 and self._blocked(i, eye, tgt, sc["start"] + t, ROUTED, fov):
                out.add("blocked")
            if self._cam_part(i) and self._own_in_front(i, sc["start"] + t, eye, lo, hi):
                out.add("own_front")
        return sorted(out)

    def _blocked(self, i: int, eye, tgt, T: float, connectors=(), fov: float | None = None) -> bool:
        """Something solid hides the subject, or (given fov) fills the foreground in front of it."""
        parents = {self.mounts[f][0].oid for f in self._focus[i] if f in getattr(self, "mounts", {})}
        self._aim_i = i
        for inst in self.insts:
            if (
                inst.oid.startswith("_env")
                or inst.oid in self._focus[i]
                or inst.asset in connectors
                or inst.oid in parents
                or any(p.shell for p in inst.model.parts)
            ):
                continue  # props in front and walls in the way are left out of the picture anyway
            st = self.state(inst, T)
            if st["vis"] > 0.5 and (
                self._blocks(inst, st, eye, tgt)
                or fov is not None
                and not self._around_subject(inst, st, i)
                and self._in_front_of_subject(inst, st, eye, tgt, fov, i, big_only=True)
            ):
                return True
        return False

    def _own_in_front(self, i: int, T: float, eye, lo, hi) -> bool:
        """A solid part of the filmed object, bigger than the filmed part, on the line from the lens to it (or around
        the lens): the shot would look through a see-through planet or wall at a small subject."""
        oid = self._cams[i]["target"]
        inst = self.groups[oid][0]
        st = self.state(inst, T)
        if st["cut"] > 0 or st["xray"]:
            return False
        m = self.inst_matrix(inst, {**st, "vis": 1.0})
        a = np.linalg.solve(m, np.append(np.asarray(eye, np.float64), 1.0))[:3]
        b = np.linalg.solve(m, np.append((np.asarray(lo, np.float64) + np.asarray(hi, np.float64)) / 2, 1.0))[:3]
        own = set(self.part_names(inst.model, self._cam_part(i)))
        size = float(np.prod(np.maximum(np.asarray(hi) - np.asarray(lo), 1e-3)))
        for k, p in enumerate(inst.model.parts):
            if k in own or p.shell or p.opacity < 0.9 or not p.geo.tris:
                continue
            plo, phi = p.geo.bounds()
            if float(np.prod(np.maximum(phi - plo, 1e-3))) * float(inst.scale) ** 3 < 2.0 * size:
                continue
            d = b - a  # does the segment lens → subject cross this part's box (slab test, last 10 % left out)?
            t0, t1 = 0.0, 0.9
            for ax in range(3):
                if abs(d[ax]) < 1e-9:
                    if not plo[ax] <= a[ax] <= phi[ax]:
                        break
                    continue
                u, v = (plo[ax] - a[ax]) / d[ax], (phi[ax] - a[ax]) / d[ax]
                t0, t1 = max(t0, min(u, v)), min(t1, max(u, v))
            else:
                if t0 <= t1:
                    return True
        return False

    def _auto_frame(self) -> list[str]:
        """Fix every shot's framing on its own camera (Part 15): further out when the subject is cut off, closer
        when it is small, higher when the camera dips under the floor, round to a clear side when something
        hides it. A few small steps, each checked again; plain-word notes of what changed."""
        notes = []
        for i in range(len(self.scenes)):
            sp = self._cams[i]
            sp["kfix"] = 1.0
            did = []
            for _ in range(5):
                probs = self.framing_problems(i)
                if not probs:
                    break
                if "own_front" in probs and sp["kfix"] > 0.62:  # the Earth before the Moon: in front of it first
                    sp["kfix"] = max(0.62, sp["kfix"] / 1.12)
                    did.append("closer, in front of the part in the way")
                    continue
                if "blocked" in probs or "own_front" in probs:
                    az0, best = sp["az"], None
                    sp["kfix"] = 1.0 if "own_front" in probs else sp["kfix"]
                    for d in (35.0, -35.0, 70.0, -70.0, 110.0):
                        sp["az"] = az0 + d
                        if not {"blocked", "own_front"} & set(self.framing_problems(i)):
                            best = sp["az"]
                            break
                    sp["az"] = best if best is not None else az0
                    if best is None:
                        sp["el"] = min(65.0, sp["el"] + 14.0)  # no clear side: look over it
                    did.append("moved round so nothing hides the subject")
                    continue
                if "behind" in probs or "cut_off" in probs:
                    if sp["kfix"] >= 1.7:
                        break
                    sp["kfix"] = min(1.7, sp["kfix"] * 1.12)
                    did.append("further out so the whole subject is in the safe area")
                elif "small" in probs:
                    if sp["kfix"] <= 0.62:
                        break
                    sp["kfix"] = max(0.62, sp["kfix"] / 1.12)
                    did.append("closer so the subject fills the frame")
                if "low" in probs:
                    sp["el"] = min(65.0, sp["el"] + 8.0)
                    did.append("higher (it was under the floor)")
            if did:
                notes.append(f"shot {i + 1}: camera " + ", ".join(dict.fromkeys(did)))
        return notes

    def _overview(self) -> tuple[np.ndarray, np.ndarray]:
        """The whole system, all normal areas at once (for the ending)."""
        ids = self._overview_ids()
        boxes = [self.group_box(o, self.total) for o in ids] or [(np.zeros(3), np.ones(3))]
        lo, hi = np.min([b[0] for b in boxes], 0), np.max([b[1] for b in boxes], 0)
        if any("cross_section" in getattr(assets.REGISTRY.get(self.groups[o][0].asset), "tags", []) for o in ids):
            return self.fit(lo, hi, 12.0, 14.0, self.fov, 0.95)  # a cut-open mountain: from the front, like a cake
        if len({self.groups[o][0].area for o in ids}) <= 1:  # one machine: the whole of it, working, 3/4 view
            az = float(self._cams[-1]["az"]) + 25.0 if self._cams else 30.0
            hung = all(getattr(self.groups[o][0], "support", "") == "ceiling" for o in ids)
            return self.fit(lo, hi, az, -20.0 if hung else 24.0, self.fov, 0.9)  # (a ceiling fan: from below)
        long_x = (hi[0] - lo[0]) > (hi[2] - lo[2])
        tall = self.size[1] > self.size[0]
        az = (-90.0 if long_x else 0.0) if tall else (20.0 if long_x else -70.0)  # along the chain in a tall frame
        return self.fit(lo, hi, az, 20.0 if tall else 32.0, self.fov, 1.9 if tall else 1.0)

    def _overview_ids(self) -> list:
        """The objects the ending shows: the system the video is about."""
        cache = self.__dict__.setdefault("_vis_cache", {})
        if "end_ids" in cache:
            return cache["end_ids"]
        micro = {a["id"] for a in self.plan["areas"] if a.get("micro") or a.get("setting") == "table"}
        when = {}  # an area filmed only in history beats (the 1945 stage) is the past, not the system
        for k, sc in enumerate(self.scenes):
            when.setdefault(self.groups[self._target(k)][0].area, set()).add(sc["plan"].get("look") == "archive")
        micro |= {a for a, w in when.items() if w == {True}}
        ids = [o["id"] for o in self.plan["objects"] if o["area"] not in micro and o["id"] in self.groups]
        ids = ids or [o["id"] for o in self.plan["objects"] if o["id"] in self.groups]  # a lock alone on a table
        real = [o for o in ids if "symbol" not in getattr(assets.REGISTRY.get(self.groups[o][0].asset), "tags", [])]
        ids = real or ids  # counters, scales and arrows are not "the system"
        sea = {w for w, _ in getattr(self, "afloat", {}).values()}
        ids = [o for o in ids if o not in sea] or ids  # the boat, not the whole sea it floats on
        shots = [self._target(k) for k in range(len(self.scenes))]
        main = [o for o in ids if shots.count(o) >= max(2, len(shots) // 4)]
        if main and all(o in self.mounts for o in main):
            ids = main  # the engine the video is about, not the whole car it sits in
        elif len(main) > 1 and len({self.groups[o][0].asset for o in main}) == 1:
            # the same machine twice (in the car and on a stand): the one shot 1 films (the video loops back to it),
            # else the one filmed most
            best = shots[0] if shots and shots[0] in main else max(main, key=shots.count)
            ids = [o for o in ids if self.groups[o][0].area == self.groups[best][0].area]
        cache["end_ids"] = self._overview_core(ids, shots)
        return cache["end_ids"]

    def _overview_core(self, ids: list, shots: list) -> list:
        """The ending is about the machine the video films most: when the rest of the world is much bigger than it
        (a battery 3 m from a small motor), keep the machine and what stands right at it, so it stays big."""
        from .logic import CONNECTORS  # noqa: PLC0415

        solid = [o for o in ids if self.groups[o][0].asset not in CONNECTORS]
        filmed = [o for o in shots if o in solid]
        if len(solid) < 2 or not filmed:
            return ids
        main = max(dict.fromkeys(filmed), key=filmed.count)
        mlo, mhi = self.group_box(main, self.total)
        size = float(np.max(mhi - mlo))
        boxes = {o: self.group_box(o, self.total) for o in solid}
        ulo, uhi = np.min([b[0] for b in boxes.values()], 0), np.max([b[1] for b in boxes.values()], 0)
        if float(np.max(uhi - ulo)) <= 2.5 * size:
            return ids
        near = [o for o, (lo, hi) in boxes.items() if float(np.max(np.maximum(lo - mhi, mlo - hi))) < 0.6 * size]
        return near or [main]

    def camera(self, i: int, t: float) -> tuple[np.ndarray, np.ndarray, float, float]:
        """(eye, target, fov, fade) for scene i at local time t, flying in from the previous scene.

        A very small, slow drift (like a camera operator breathing) keeps even still shots alive. It follows the
        clock of the whole video, so it never jumps from one shot to the next."""
        eye, tgt, fov, fade = self._camera(i, t)
        T = self.scenes[i]["start"] + t
        d = float(np.linalg.norm(np.asarray(eye) - np.asarray(tgt)))
        k = 0.011 * d
        drift = np.array([math.sin(T * 0.61), 0.6 * math.sin(T * 0.47 + 1.3), math.sin(T * 0.53 + 2.1)]) * k
        look = np.array([math.sin(T * 0.43 + 0.7), 0.5 * math.sin(T * 0.37 + 2.4), math.sin(T * 0.51 + 1.1)]) * k * 0.35
        for th in self.hits:  # a big moment (a rope snaps, brakes clamp): a short jolt that dies out fast
            dt = T - th
            if 0.0 <= dt < 0.9:
                a = 0.012 * d * math.exp(-5.0 * dt)
                drift = drift + np.array([math.sin(dt * 55), 0.6 * math.sin(dt * 47 + 1), math.sin(dt * 51 + 2)]) * a
        eye = np.asarray(eye) + drift
        ceil = self._ceiling(self._cams[i]["target"])
        if ceil is not None:  # flights and the ending stay under the ceiling of a room with a ceiling fan
            eye[1] = min(eye[1], ceil)
        return eye, np.asarray(tgt) + look, fov, fade

    def _camera(self, i: int, t: float) -> tuple[np.ndarray, np.ndarray, float, float]:
        du_i = self.scenes[i]["dur"]
        if i == len(self.scenes) - 1 and t > du_i and self.ending == "overview":
            return self._ending_camera(t - du_i)
        eye, tgt, fov = self._cam_path(i, t)
        fade = 0.0  # no dips to a colour: a dive or a jump into the micro world is a short crossfade (frame())
        if i == 0:
            return eye, tgt, fov, fade
        if self.hard_change(i):  # into / out of the micro world: a crossfade instead of flying
            return eye, tgt, fov, fade
        if self._cams[i]["cut"]:  # a big change of place, time or look: a clean hard cut
            return eye, tgt, fov, fade
        tr = self.flight(i)
        if t < tr:
            pe, pt, pf = self._cam_path(i - 1, self.scenes[i - 1]["dur"])
            ne, nt, nf = self._cam_path(i, tr)
            w = smoother(t / tr) if self.calm else ease(t / tr)
            same = self._cams[i]["target"] == self._cams[i - 1]["target"] and self._cams[i]["target"] in self.groups
            clear = 2.0 * float(self.groups[self._cams[i]["target"]][0].radius) if same else 0.0
            eye = arc_eye(pe, pt, ne, nt, w, clear=clear)  # around the subject, never through it
            tgt = pt + (nt - pt) * w
            fov = pf + (nf - pf) * w
        return eye, tgt, fov, fade

    def flight(self, i: int) -> float:
        """Seconds the camera flies from shot i-1 into shot i (0 = a hard cut or a crossfade)."""
        if i == 0 or self._cams[i]["cut"] or self.hard_change(i):
            return 0.0
        du = self.scenes[i]["dur"]
        return min(CALM_FLIGHT, 0.35 * du) if self.calm else min(1.1, 0.4 * du)

    def _end_ab(self) -> tuple[float, float, float]:
        """(a, b, end) of the ending: out to the overview until a, a slow turn until b, then back down to shot 1 (the
        video loops). When shot 1's subject has left the spot shot 1 filmed (a rocket in orbit, a car that drove off),
        there is nothing to loop back to (an empty pad): the overview turns until the end."""
        end = self.tl.get("end", {}).get("dur", END_OVERVIEW)
        a = min(1.3, end * 0.36)
        return a, (max(a + 0.1, end - 1.2) if self._loops() else end + 1.0), end

    def _loops(self) -> bool:
        cache = self.__dict__.setdefault("_vis_cache", {})
        if "loops" not in cache:
            o = self._target(0)
            lo0, hi0 = self.group_box(o, self.scenes[0]["start"] + 0.5 * self.scenes[0]["dur"])
            lo1, hi1 = self.group_box(o, self.total)
            moved = float(np.linalg.norm((lo0 + hi0) / 2 - (lo1 + hi1) / 2))
            cache["loops"] = moved < 0.5 * max(float(np.max(hi0 - lo0)), 0.05)
        return cache["loops"]

    def _ending_camera(self, t: float):
        n = len(self.scenes) - 1
        e0, t0, f0 = self._cam_path(n, self.scenes[n]["dur"])
        oe, ot = self._overview()
        fe, ft, ff = self._cam_path(0, 0.0)
        a, b, end = self._end_ab()
        if t < a:  # up and out to the overview (around the machine, never through it)
            w = ease(t / a)
            return arc_eye(e0, t0, oe, ot, w), t0 + (ot - t0) * w, f0 + (self.fov - f0) * w, 0.0
        if t < b:  # the whole system working, slowly turning
            ang = math.radians(8 * (t - a) / max(b - a, 1e-3))
            rel = oe - ot
            rel = np.array(
                [
                    rel[0] * math.cos(ang) - rel[2] * math.sin(ang),
                    rel[1],
                    rel[0] * math.sin(ang) + rel[2] * math.cos(ang),
                ]
            )
            return ot + rel, ot, self.fov, 0.0
        w = ease(min(1.0, (t - b) / max(end - b, 1e-3)))  # back down to the first shot: the video loops
        ang = math.radians(8)
        rel = oe - ot
        oe2 = ot + np.array(
            [rel[0] * math.cos(ang) - rel[2] * math.sin(ang), rel[1], rel[0] * math.sin(ang) + rel[2] * math.cos(ang)]
        )
        return arc_eye(oe2, ot, fe, ft, w), ot + (ft - ot) * w, self.fov + (ff - self.fov) * w, 0.0

    def _shot_light(self, i: int) -> tuple:
        """The sun and the shadow box of shot i: FIXED for the whole shot (sun from the upper left of the shot's main
        view, sharp shadow map around its subject). Only the camera moves, so shadows don't swim or crawl."""
        cache = self.__dict__.setdefault("_light_cache", {})
        if i not in cache:
            sp = self._cams[i]
            du = self.scenes[i]["dur"]
            tr = self.flight(i)
            eye, tgt, fov = self._cam_path(i, tr + 0.5 * max(du - tr, 0.0))
            dist = float(np.linalg.norm(np.asarray(eye) - np.asarray(tgt)))
            r0 = max(float(sp["r"]) * 1.35, dist * math.tan(math.radians(fov) / 2) * 1.25, 0.12)
            if self.isolated(i) in ("hero", "macro"):
                r0 = max(float(np.linalg.norm(sp["hi"] - sp["lo"])) * 0.75, 0.08)
            fc, fr_ = self._view_cover(i, tr, du)
            cache[i] = (
                np.asarray(self.sun(eye, tgt), np.float64),
                np.asarray(sp["c"], np.float64),
                r0,
                min(max(r0 * 4.0, dist * 1.6, 6.0, fr_), max(r0 * 4.0, 220.0)),
                fc,
            )
        return cache[i]

    def _view_cover(self, i: int, tr: float, du: float) -> tuple:
        """Where the wide shadow map goes: a circle around everything shot i's camera sees from the lens to a bit
        behind the subject, over the WHOLE shot (5 camera samples). Fixed per shot: the map never swims; walls and
        floors near the lens are inside it, so they get real shadows instead of coarse leftovers."""
        pts = []
        for f in (0.0, 0.25, 0.5, 0.75, 1.0):
            eye, tgt, fov = self._cam_path(i, tr + (du - tr) * f)
            eye, tgt = np.asarray(eye, np.float64), np.asarray(tgt, np.float64)
            fwd = tgt - eye
            d = float(np.linalg.norm(fwd))
            fwd /= max(d, 1e-9)
            up = np.array([0.0, 1.0, 0.0]) if abs(fwd[1]) < 0.99 else np.array([0.0, 0.0, 1.0])
            rt = np.cross(fwd, up)
            rt /= max(np.linalg.norm(rt), 1e-9)
            up = np.cross(rt, fwd)
            ty = math.tan(math.radians(fov) / 2)
            tx = ty * self.size[0] / max(self.size[1], 1)
            for depth in (0.0, d, d * 1.8):
                c = eye + fwd * depth
                for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    pts.append(c + rt * sx * tx * depth + up * sy * ty * depth)
        P = np.asarray(pts)
        P[:, 1] = np.clip(P[:, 1], 0.0, None)  # below the floor there is nothing to shade
        c = (P.min(0) + P.max(0)) / 2
        return c, float(np.max(np.linalg.norm(P - c, axis=1)))

    def _overview_light(self) -> tuple:
        oe, ot = self._overview()
        dist = float(np.linalg.norm(oe - ot))
        r0 = max(dist * 0.5, 1.0)
        return (
            np.asarray(self.sun(oe, ot), np.float64),
            np.asarray(ot, np.float64),
            r0,
            max(r0 * 4.0, dist * 1.6),
            np.asarray(ot, np.float64),
        )

    @staticmethod
    def _blend_light(a: tuple, b: tuple, w: float) -> tuple:
        sun = a[0] + (b[0] - a[0]) * w
        sun /= max(np.linalg.norm(sun), 1e-9)
        lr = lambda x, y: math.exp(math.log(x) + (math.log(y) - math.log(x)) * w)  # noqa: E731
        return sun, a[1] + (b[1] - a[1]) * w, lr(a[2], b[2]), lr(a[3], b[3]), a[4] + (b[4] - a[4]) * w

    def light_at(self, i: int, t: float) -> tuple:
        """(sun, shadow centre, sharp radius, wide radius) at local time t of shot i: the shot's own light, blended
        from the previous shot's only while the camera flies in (and over the ending's overview)."""
        cur = self._shot_light(i)
        du = self.scenes[i]["dur"]
        if i == len(self.scenes) - 1 and t > du and self.ending == "overview":
            tt = t - du
            a, b, end = self._end_ab()
            ov = self._overview_light()
            if tt < a:
                return self._blend_light(cur, ov, ease(tt / a))
            if tt < b:
                return ov
            return self._blend_light(ov, self._shot_light(0), ease(min(1.0, (tt - b) / max(end - b, 1e-3))))
        tr = self.flight(i)
        if i > 0 and t < tr and not self._cams[i]["cut"]:
            w = smoother(t / tr) if self.calm else ease(t / tr)
            return self._blend_light(self._shot_light(i - 1), cur, w)
        return cur

    def sun(self, eye, tgt) -> tuple:
        star = self._star()
        if star is not None:  # in space a sun in the world lights it from where it is (night sides, a dark moon in
            d = star - np.asarray(tgt, np.float64)  # front of it), never a key light from beside the camera
            if float(np.linalg.norm(d)) > 1e-3:
                d = d / np.linalg.norm(d)
                d[1] = max(float(d[1]), 0.12)  # (a little from above: the shadow map keeps working)
                return tuple(float(x) for x in d / np.linalg.norm(d))
        d = np.asarray(eye) - np.asarray(tgt)
        az = math.atan2(d[0], d[2]) - math.radians(40)
        el = math.radians(52)
        return (math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el))

    def _star(self):
        """The centre of a glowing sun in a space world (or None): it is where the light comes from."""
        if not hasattr(self, "_star_c"):
            self._star_c = None
            if self.preset == "space":
                for inst in self.insts:
                    if any(p.name == "sun" and p.emissive >= 0.9 for p in inst.model.parts):
                        box = self.part_box(inst.oid, "sun", 0.0)
                        if box is not None:
                            self._star_c = (np.asarray(box[0], np.float64) + box[1]) / 2
                            break
        return self._star_c

    # ------------------------------------------------------------------ one frame
    def scene_at(self, T: float) -> int:
        for i, sc in enumerate(self.scenes):
            if T < sc["end"] - 1e-6:
                return i
        return len(self.scenes) - 1

    def camera_at(self, T: float) -> tuple:
        """(eye, target, fov, fade) at video time T."""
        i = self.scene_at(T)
        sc = self.scenes[i]
        t = (
            T - sc["start"]
            if (self.ending == "overview" and i == len(self.scenes) - 1)
            else min(T - sc["start"], sc["dur"])
        )
        return self.camera(i, t)

    def frame(self, T: float, label_tex=None, cam: tuple | None = None, _cross: bool = True) -> Frame:
        """Everything to draw at time T. cam = (eye, target, fov, fade) films the world at T from another camera
        (the flicker check holds the camera still to see what changes in the world itself)."""
        i = self.scene_at(T)
        sc = self.scenes[i]
        t = (
            T - sc["start"]
            if (self.ending == "overview" and i == len(self.scenes) - 1)
            else min(T - sc["start"], sc["dur"])
        )
        eye, tgt, fov, fade = cam if cam is not None else self.camera(i, t)
        draws = []
        dyn = []  # cut faces made for this frame (hero shots)
        door_shot = {a["target"].split(".")[0] for a in sc["plan"]["actions"] if a["do"] in ("open", "close")}
        self._aim_i = i
        cam_dir = np.asarray(eye) - np.asarray(tgt)
        focus_id = self._cams[i]["target"]
        ending = self.ending == "overview" and i == len(self.scenes) - 1 and t > sc["dur"]
        iso = "" if ending else self.isolated(i)
        # light looks: the set (walls, floors, props) is a little darker and greyer than the subject, so the subject
        # stands out (a white toilet in a white bathroom, a silver engine in a white hangar)
        env_dim = ENV_DIM if (self._looks[-1 if ending else i][1].get("grade", "bright") == "bright") else 1.0
        subj_rgb = self._subject_rgb(i)
        hero = self.hero_parts(i, T) if iso == "hero" else None
        if iso == "hero" and hero is None:
            iso = "subject"
        near_box = None
        if iso == "macro":  # only the parts near the filmed one (no building walls behind it)
            sp = self._cams[i]
            g = np.maximum((sp["hi"] - sp["lo"]) * 0.9, 0.1)
            near_box = (sp["lo"] - g, sp["hi"] + g)
        own_area = self.groups[focus_id][0].area if focus_id in self.groups else None
        mount_parents = {self.mounts[f][0].oid for f in self._focus[i] if f in self.mounts}
        fwd = np.asarray(tgt, np.float64) - np.asarray(eye, np.float64)
        fwd /= max(np.linalg.norm(fwd), 1e-9)
        half = math.radians(fov) / 2 * max(1.0, self.size[0] / self.size[1]) * 1.25  # a little wider than the view
        far_cut = max(260.0, 2.5 * float(np.linalg.norm(np.asarray(eye) - np.asarray(tgt))))  # huge cross-sections
        vis_now, vis_prev, vw = self._shot_vis(i), None, 1.0
        vis_fly, dip = {}, 0.0
        own_w = ((i, 1.0), (None, 0.0))  # casing cuts: (shot, weight) now and before (they sweep, never pop)
        if ending:  # the overview: everything comes back while the camera flies out, then shot 1's choices
            tt = t - sc["dur"]
            a_, b_, end = self._end_ab()
            ov = self._ending_vis()
            own_w = ((None, 0.0), (None, 0.0))
            if tt < a_:
                vis_now, vis_prev, vw = ov, vis_now, ease(tt / a_)
                own_w = ((None, 0.0), (i, 1.0 - vw))
            elif tt < b_:
                vis_now = ov
            else:
                vis_now, vis_prev, vw = self._shot_vis(0), ov, ease(min(1.0, (tt - b_) / max(end - b_, 1e-3)))
                own_w = ((0, vw), (None, 0.0))
        elif i > 0 and not self._cams[i]["cut"] and t < self.flight(i):
            vis_prev = self._shot_vis(i - 1)
            u_fl = t / self.flight(i)
            vw = smoother(u_fl) if self.calm else ease(u_fl)
            own_w = ((i, vw), (i - 1, 1.0 - vw))
            vis_fly = self._flight_vis(i)  # whatever blocks the way while flying: out early, back in at the end
            dip = smoother(u_fl / 0.45) * (1.0 - smoother((u_fl - 0.55) / 0.45))
        sun, s_c, s_r0, s_r1, s_fc = self.light_at(i, t)
        no_cast = self._no_cast()
        nite = float(self._looks[i][1].get("night", 0.0))
        for inst in self.insts:
            if iso == "hero" and inst.oid != hero[0] and inst.asset not in HERO_FLOORS:
                continue  # a hero shot: ONE part, its machine as a faint ghost around it, on its floor
            if iso in ("subject", "macro") and inst.oid not in self._focus[i] and inst.oid not in mount_parents:
                continue  # a macro shot: only the subject on a dark background
            if iso == "micro" and inst.oid in self._micro_hide(i):
                continue
            if iso == "area" and inst.area != own_area:
                continue  # a comparison on its own plain table
            rel = inst.pos - eye  # skip what is behind the camera or far outside the picture (much faster)
            dist = float(np.linalg.norm(rel))
            shadow_only = False
            if dist > far_cut or (
                dist > inst.radius * 1.5
                and float(np.dot(rel, fwd)) / dist
                < math.cos(min(math.pi / 2, half + math.asin(min(1.0, inst.radius * 1.5 / dist))))
            ):
                if inst.oid not in self.groups or not self.events_of.get(inst.oid):
                    if iso or float(np.linalg.norm(inst.pos - s_fc)) > s_r1 + inst.radius:
                        continue
                    shadow_only = True  # just outside the picture: its shadow still falls into it (no shadow pop)
            st = self.state(inst, T)
            if st["vis"] <= 0.01:
                continue
            if np.linalg.norm(st["pos"] - eye) > far_cut:
                continue
            # what is left out / see-through is decided once per shot (no part pops away mid-shot); while the
            # camera flies in from the last shot, parts fade between the two shots' choices
            skip_a, hid_a, see_a = vis_now.get(inst.oid, NO_VIS)
            if vis_prev is not None:
                skip_b, hid_b, see_b = vis_prev.get(inst.oid, NO_VIS)
            else:
                skip_b, hid_b, see_b = skip_a, hid_a, see_a
            skip_f, hid_f, see_f = vis_fly.get(inst.oid, NO_VIS)
            inst_k = (0.0 if skip_a else 1.0) * vw + (0.0 if skip_b else 1.0) * (1.0 - vw)
            if skip_f:
                inst_k = min(inst_k, 1.0 - dip)
            if inst_k <= 0.01:
                continue
            hidden_parts, fade_k = set(), {}
            for k in hid_a | hid_b | see_a | see_b | hid_f | see_f:
                fa = 0.0 if k in hid_a else (0.3 if k in see_a else 1.0)
                fb = 0.0 if k in hid_b else (0.3 if k in see_b else 1.0)
                fk = fa * vw + fb * (1.0 - vw)
                if k in hid_f or k in see_f:
                    fk = min(fk, 1.0 - dip * (1.0 if k in hid_f else 0.7))
                if fk <= 0.01:
                    hidden_parts.add(k)
                else:
                    fade_k[k] = fk
            m0 = self.inst_matrix(inst, st)
            clip, lid = None, False
            if st["cut"] > 0:
                n = cam_dir.copy()
                n[1] = 0
                n /= max(np.linalg.norm(n), 1e-6)
                n = _snap_cut(n, m0)  # a clean section along the machine's own sides, not a random diagonal slice
                la = self._long_axis(inst.model)
                if la is not None:  # a long body (a helicopter, a bus) is cut lengthwise: cut across, its cabin went
                    n = self._long_cut(i, m0, la).astype(n.dtype)
                c = st["pos"]  # remove the half that faces the camera
                if "key" in inst.model.anchors:  # a designed machine: cut right through its most important part
                    c = (m0 @ np.append(np.asarray(inst.model.anchors["key"], np.float32), 1.0))[:3]
                if inst.oid == focus_id and self._cam_part(i):  # filming one part: cut right through THAT part
                    pb = self.part_box(inst.oid, self._cam_part(i), T, margin=False)
                    if pb is not None:
                        c = (pb[0] + pb[1]) / 2
                ky = float(np.linalg.solve(m0, np.append(c, 1.0))[1])
                lids = [p.geo.bounds()[0][1] for p in inst.model.parts if p.shell and p.geo.bounds()[0][1] > ky]
                lid = bool(lids) and self._flat(inst.model)
                if not lids and self._flat(inst.model):  # the hands on the dial: nothing above them to cut away
                    st = {**st, "cut": 0.0}  # (a vertical half cut sliced the watch face in two)
                elif lid:  # a watch, a board: its lid (and the hands on it) comes off with a level cut just
                    n = np.asarray(m0[:3, 1], n.dtype)  # under the lowest shell above the works (sliced in half, no)
                    n /= max(float(np.linalg.norm(n)), 1e-6)
                    c = (m0 @ np.array([0.0, float(min(lids)), 0.0, 1.0], np.float32))[:3]
                # sweeps in gently; just past the centre (a fixed 2 cm took a whole food pipe off a small stomach)
                clip = (*n, float(np.dot(n, c) + inst.radius * (1 - st["cut"]) * 1.2 - 0.01 * inst.radius)) if st["cut"] > 0 else None
            if clip is None and (sea := self._sea_cut(i, inst, T)) is not None:  # a keel under the sea: the
                n = cam_dir.copy()  # near half of the water is cut away (a dark camera sunk under the surface, no)
                n[1] = 0
                n = _snap_cut(n / max(np.linalg.norm(n), 1e-6), m0)
                clip = (*n, float(np.dot(n, sea)))
            has_shell = clip is not None and any(p.shell for p in inst.model.parts)
            own_cut = {}  # a shell part the camera films (a compressor's dome): cut through ITS centre, not removed
            if clip is not None and inst.oid == focus_id and self._cam_part(i):
                for k in self.part_names(inst.model, self._cam_part(i)):
                    if inst.model.parts[k].shell:
                        plo, phi = inst.model.parts[k].geo.bounds()
                        pc = (m0 @ np.append((plo + phi) / 2, 1.0))[:3]
                        own_cut[k] = (
                            clip[0],
                            clip[1],
                            clip[2],  # sweeps in with the cutaway (no one-frame hole)
                            float(np.dot(clip[:3], pc)) + inst.radius * (1 - st["cut"]) * 1.2,
                        )
            base = None  # an open cutaway: a casing cut that sweeps out eases into it (never shuts the casing)
            if st["cut"] > 0:
                base = (n, c + n * (inst.radius * (1 - st["cut"]) * 1.2 - 0.01 * inst.radius))
            own_cut.update({} if lid else self._own_cut_planes(inst, own_w, T, base))  # (the lid is off: none in the way)
            hero_clip = None
            if hero is not None:  # cut the hero part through its middle, turned 55° so we see the cut AND the outside
                n = self._hero_normal(i)  # fixed for the shot (the cut doesn't turn with the camera)
                hc = (hero[2] + hero[3]) / 2
                hero_clip = (*n, float(np.dot(n, hc)))
            near_keep = None
            if near_box is not None and inst.oid == focus_id:
                near_keep = set(self.part_names(inst.model, self._cam_part(i)))  # the filmed part, however long
                for k, part in enumerate(inst.model.parts):
                    lo, hi = part.geo.bounds()
                    w = (m0 @ np.array([[lo[0], lo[1], lo[2], 1], [hi[0], hi[1], hi[2], 1]], np.float32).T).T[:, :3]
                    blo, bhi = np.minimum(w[0], w[1]), np.maximum(w[0], w[1])
                    if (
                        np.all(bhi >= near_box[0])
                        and np.all(blo <= near_box[1])
                        and float(np.max(bhi - blo)) < 3.0 * float(np.max(near_box[1] - near_box[0]))
                    ):
                        near_keep.add(k)
            beam_ok = None
            filmed = self._attached(inst.model, self._cam_part(i)) if inst.oid == focus_id and self._cam_part(i) else set()
            carry = self._carriers(inst, T)
            for k, part in enumerate(inst.model.parts):
                vis = st["parts"].get(part.name, 1.0) * motion.gone(part, st)
                ghost = hero is not None and inst.oid == hero[0] and k not in hero[1]
                if vis <= 0.01 or k in hidden_parts or (ghost and (part.opacity < 0.5 or part.kind == "beam")):
                    continue
                if part.kind == "beam":  # headlamp beams: only a few, never right at the lens (no white-out)
                    if beam_ok is None:  # fades out as the camera comes close (no on/off pop)
                        d_eye = float(np.linalg.norm(st["pos"] - np.asarray(eye)))
                        beam_ok = min(1.0, max(0.0, (d_eye - 4.0 - inst.radius) / 2.5)) if inst.index < 6 else 0.0
                    if beam_ok <= 0.01:
                        continue
                if near_keep is not None and k not in near_keep:
                    if k not in self._macro_ghosts(i, inst, near_box):
                        continue  # in front of the filmed part (a white haze), a shell, or too big
                    local, _, _ = self.part_local(part, k, st, T)
                    col = tuple(0.35 + 0.5 * x for x in hex_rgb(part.color))
                    draws.append(Draw(inst.keys[k], m0 @ local, col, 0.0, 0.22, None, cap_color(col), 0.8,
                                      shadow=False, shine=0.0))  # fmt: skip
                    continue
                m = m0
                local, extra_glow, recolor = self.part_local(part, k, st, T)
                if vis < 0.999:
                    lo, hi = part.geo.bounds()
                    pc = (lo + hi) / 2
                    sv = np.array([vis, vis, vis], np.float32)
                    if part.kind == "puff":  # a plume blasts up out of its base (an eruption, a jet of steam)
                        wide = 0.4 + 0.6 * vis
                        pc, sv = np.array([pc[0], lo[1], pc[2]], np.float32), np.array([wide, vis, wide], np.float32)
                    sm = np.eye(4, dtype=np.float32)
                    sm[:3, :3] = np.diag(sv)
                    sm[:3, 3] = pc - pc * sv
                    local = local @ sm
                if not np.allclose(local, np.eye(4)):
                    m = m0 @ local
                color = recolor or hex_rgb(part.color)
                for name, (rgb, u) in st.get("tints", {}).items():
                    if not name or k in self.part_names(inst.model, name):
                        color = tuple(a + (b - a) * u for a, b in zip(color, rgb))
                if inst.oid.startswith("_env") and not part.emissive and clash(color, subj_rgb):
                    color = apart(color)  # the floor of the red body world under a red heart: greyer
                if env_dim < 1.0 and inst.oid.startswith("_env") and not part.emissive:
                    g = sum(color) / 3
                    color = tuple((g + (x - g) * 0.8) * env_dim for x in color)
                emi = part.emissive + extra_glow
                if part.kind == "light":
                    emi = max(emi, st["light"])
                    if st["light"] > 0:
                        lamp = (1.0, 0.85, 0.42)
                        color = tuple(a + (b - a) * st["light"] for a, b in zip(color, lamp))
                elif part.kind == "heater":  # a heating coil glows orange when it is turned on (light_on or glow)
                    hot = max([st["light"]] + [min(1.0, 2.5 * g) for name, g in st.get("glows", {}).items()
                                               if k in self.part_names(inst.model, name)])  # fmt: skip
                    if hot > 0:
                        emi = max(emi, 0.9 * hot)
                        color = tuple(a + (b - a) * hot for a, b in zip(color, (1.0, 0.36, 0.1)))
                emi += st["glow"] + part.emissive * 0.6 * nite  # at night small lights and screens glow brighter
                for name, g in st.get("glows", {}).items():
                    if part.kind == "heater":
                        break  # (hot red-orange above, not a warm wash of its own colour)
                    if part.name == name or (part.name.startswith(name) and part.name[len(name) :].isdigit()):
                        mx = max(color)  # a white or grey part glows warm and softer, never a blown-out white blob
                        w = min(0.6, g) * (1.0 - (mx - min(color)) / max(mx, 1e-6))
                        color = tuple(a + (b - a) * w for a, b in zip(color, (1.0, 0.6, 0.25)))
                        emi += g * (1.0 - 0.5 * sum(color) / 3)
                    elif part.name.startswith(name + "_"):  # its fins and brackets: a soft glow, the detail stays
                        emi += 0.3 * g
                al = st["alarm"]
                for name, g in st.get("alarms", {}).items():
                    if k in self.part_names(inst.model, name):
                        al = max(al, g)
                if al:
                    color = tuple(a + (b - a) * (0.55 + 0.35 * al) for a, b in zip(color, (0.95, 0.12, 0.08)))
                    emi += 0.25 + 0.35 * al
                inner = cap_color(color)
                xr = float(st["xray"]) if part.shell else 0.0  # (a car around a filmed engine: near side left out)
                xr = max(xr, carry.get(k, 0.0))
                outer = k in self._outer(inst.model) and k not in filmed  # (the lever the shot films stays whole)
                part_clip = clip if (lid or part.shell or not has_shell or outer) else None  # cut the outside, keep the works whole
                if part_clip is not None and inst.oid in door_shot and _opens(part):
                    part_clip = None  # "the door closes": the door stays in the picture, it isn't cut away
                part_clip = own_cut.get(k, part_clip)
                if part_clip is not None and part.kind == "liquid":
                    inner = tuple(0.8 * x for x in color)  # its cut face is water, a shade deeper (not a dark cave)
                lev = st["fills"].get(part.name, st["fill"])
                if part.kind == "liquid" and lev < 1.0 and self._curved(part):
                    lo_p, hi_p = part.geo.bounds()  # a bag or a flask fills under a flat level (squashed, it poked out)
                    if part_clip is None:
                        ys = [(m @ np.array([x, y, z, 1.0], np.float32))[1] for x in (lo_p[0], hi_p[0])
                              for y in (lo_p[1], hi_p[1]) for z in (lo_p[2], hi_p[2])]  # fmt: skip
                        part_clip, inner = (0.0, 1.0, 0.0, float(min(ys) + max(0.02, lev) * (max(ys) - min(ys)))), color
                    else:  # the clip is taken (a hero cut): squashed, as a tank's water
                        sm = np.diag([1.0, max(0.02, lev), 1.0, 1.0]).astype(np.float32)
                        sm[1, 3] = float(lo_p[1]) * (1 - max(0.02, lev))
                        m = m @ sm
                op = part.opacity * inst_k * (beam_ok if part.kind == "beam" else 1.0)
                if k in fade_k and fade_k[k] < 0.999:  # fading out (left out / see-through here) or back in
                    op = min(op, fade_k[k])
                cut = hero_clip
                if hero is not None and inst.oid == hero[0] and hero_clip is not None:
                    a_n, b_n, size_k = _extent_along(part, m, hero_clip[:3])
                    if ghost and size_k > 1.2 * float(np.max(hero[3] - hero[2])):
                        continue  # a big case or wall as a ghost is a milky veil over the whole picture (haze)
                    kept = (hero_clip[3] - a_n) / max(b_n - a_n, 1e-6)  # how much of this piece the cut keeps
                    if not ghost and kept < 0.2:
                        continue  # the cut would leave a thin sliver of it: it is cut away completely
                    if not ghost and kept > 0.8:
                        cut = None  # the cut only grazes it: shown whole, never a sliver of cut face
                if ghost:  # the rest of the machine: a faint ghost, so the hero part is clearly IN its machine;
                    # cut by the hero's own plane: nothing of it stands between the lens and the part (no white haze)
                    draws.append(
                        Draw(
                            inst.keys[k],
                            m,
                            tuple(0.35 + 0.5 * c for c in color),
                            0.0,
                            0.3,
                            hero_clip,
                            inner,
                            0.8,
                            shadow=False,
                            shine=0.0,
                        )
                    )
                    continue
                if (
                    hero is not None
                    and inst.oid == hero[0]
                    and cut is not None
                    and op > 0.6
                    and part.kind not in ("chamber", "flame", "light")
                    and self._hero_cut(inst, k, part, m, cut, color, emi, dyn)
                ):
                    continue  # cut exactly (manifold3d): the body and its cut face are in `dyn`
                if hero is not None and inst.oid == hero[0]:  # every piece cut in half, the cut faces in the cut colour
                    part_clip, inner, xr = cut, cap_color(color), 0.0
                    op = max(op, 0.35) if part.kind == "liquid" or part.opacity < 0.6 else op
                elif part_clip is not None and part.kind == "liquid" and op > 0.6:
                    op = max(op, 0.92)  # water cut in section reads as water, not tinted glass (trees seen through it)
                closed = (
                    hero is not None
                    and inst.oid == hero[0]
                    and cut is not None
                    and op > 0.6
                    and part.kind not in ("chamber", "flame", "light")
                    and not part.shell
                    and part.geo.closed()
                )  # a hollow shell (a capsule's skin) shows a rim, not a slab
                lit = 0.35 * nite
                if part.material == "facade" and nite:  # a building at night: dim walls, the lit windows read
                    color = tuple(x * (1.0 - 0.55 * nite) for x in color)
                    lo_p, hi_p = part.geo.bounds()  # a wall by the lens: its lit windows are giant glowing slabs
                    c8 = np.array([[x, y, z, 1.0] for x in (lo_p[0], hi_p[0]) for y in (lo_p[1], hi_p[1])
                                   for z in (lo_p[2], hi_p[2])]) @ np.asarray(m, np.float64).T  # fmt: skip
                    gap = np.maximum(np.maximum(c8[:, :3].min(0) - eye, eye - c8[:, :3].max(0)), 0.0)
                    lit *= min(1.0, max(0.0, (float(np.linalg.norm(gap)) - 10.0) / 10.0))  # dark within 10 m, fades
                draws.append(
                    Draw(
                        inst.keys[k],
                        m,
                        color,
                        emi,
                        op,
                        part_clip,
                        inner,
                        xr,
                        shadow=part.opacity > 0.5
                        and inst.asset not in NO_SHADOW
                        and inst.oid not in getattr(self, "env_floaters", ())
                        and inst.oid not in no_cast[0]
                        and (inst.oid, k) not in no_cast[1],
                        visible=not shadow_only,
                        shine=SHINE.get(part.material, 0.0),
                        cap=1  # cut water (a dam's lake in section): a flat face of water, never a hollow box
                        if part_clip is not None and part.kind == "liquid" and op > 0.6 and hero is None
                        and _extent_along(part, m, part_clip[:3])[0] < part_clip[3] < _extent_along(part, m, part_clip[:3])[1]
                        else 1  # a cut cloud is cloud all through, not a hollow bowl
                        if part_clip is not None and part.kind == "puff" and op > 0.6
                        else 2
                        if (hero is not None and inst.oid == hero[0] and cut is not None and op > 0.6 and not closed)
                        or (part_clip is not None and part.shell and op > 0.6)
                        else 0,
                        additive=part.kind == "beam",
                        soft=part.kind == "flame",  # fire glows in its core and fades at its edges (not a cone)
                        windows=(2.4, 3.2, lit, 1.0) if part.material == "facade" else None,
                        wave=self._wave(inst, st, part, T) if part.kind == "liquid" else None,
                    )
                )  # headlamp beams: light added on top; a building's outer wall gets windows (lit at night)
                if shadow_only:
                    continue
                if closed and cut is not None:  # the flat cut face of a solid piece, in the signature colour
                    wp = (np.hstack([part.geo.pos, np.ones((len(part.geo.pos), 1), np.float32)]) @ m.T)[:, :3]
                    face = section(wp, cut[:3], cut[3] - 1e-4)
                    if face is not None:
                        dyn.append((face, cap_color(color), 0.12, 0.0, None, _cap_layer(part, m, cut)))
        parts = self.particles(i, T)
        near = 0.3 * float(np.linalg.norm(np.asarray(eye) - np.asarray(tgt)))  # right in front of the lens: big blobs
        if parts is not None and len(parts):
            d = np.linalg.norm(parts[:, :3] - np.asarray(eye, np.float32), axis=1)
            parts, d = parts[d > near], d[d > near]
            cam_d = float(np.linalg.norm(np.asarray(eye) - np.asarray(tgt)))
            # close-ups: small dots, never big balls; a dot nearer the lens is kept as small ON SCREEN as one at the
            # subject, and shrinks away smoothly before it would reach the lens (no big glowing diamonds, no pop)
            parts[:, 3] = np.minimum(parts[:, 3], 0.012 * np.minimum(cam_d, d))
            u = np.clip((d - near) / max(near, 1e-6), 0.0, 1.0)
            parts[:, 3] *= u * u * (3 - 2 * u)
            if hero is not None:  # only what happens inside the hero part
                g = np.maximum((hero[3] - hero[2]) * 0.25, 0.05)
                inside = np.all((parts[:, :3] >= hero[2] - g) & (parts[:, :3] <= hero[3] + g), axis=1)
                parts = parts[inside]
        draws += self.puffs(i, T)
        for d in self.fx(i, T, eye):  # comets, sparks, bubbles, heat haze: never right at the lens
            pc = d.model[:3, 3]
            if float(np.linalg.norm(pc - np.asarray(eye))) <= near:
                continue
            if hero is not None and not np.all((pc >= hero[2] - 0.05) & (pc <= hero[3] + 0.05)):
                continue
            draws.append(d)
        draws += [d for d in self.arrows(i, T) if float(np.linalg.norm(d.model[:3, 3] - np.asarray(eye))) > near]
        dyn += self.effects(i, T)
        c = np.asarray(tgt, np.float64)
        dist = float(np.linalg.norm(np.asarray(eye) - c))
        labels = self.labels(i, T, eye, tgt, fov, label_tex) if label_tex and t <= sc["dur"] else []
        if label_tex and t > sc["dur"] and self.plan.get("choice") and hasattr(label_tex, "panel"):
            labels = self.hud_labels(i, T, label_tex)  # the tail: the A or B question stays to the last frame
        look_name, style = self._looks[i] if not ending else (self._looks[0][0], self._looks[-1][1])
        if style.get("floor") and clash(hex_rgb(style["floor"]), subj_rgb):  # the floor steps back as the set does
            style = {**style, "floor": "#%02x%02x%02x" % tuple(round(255 * x) for x in apart(hex_rgb(style["floor"])))}
        mv = self._cams[i]["move"]
        dof = (
            0.0
            if ending
            else {"macro": 0.45, "close_up": 0.25, "hero": 0.0}.get(mv, 0.0)
            * float(style.get("dof", 1.0) if mv != "macro" else 1.0)
        )
        if dof and i > 0 and not self._cams[i]["cut"]:  # the blur comes in softly after the flight (no pop)
            dof *= ease((t - self.flight(i)) / 0.6)
        if hero is not None:
            focus_d = float(np.linalg.norm(np.asarray(eye) - (hero[2] + hero[3]) / 2))
        else:
            focus_d = dist
        if look_name == "macro_dark" and parts is not None and len(parts):
            parts = parts.copy()
            parts[:, 7] *= 0.55  # strong bloom on black: dots glow softly instead of flaring
            parts[:, 3] *= 0.7  # an extreme close-up: finer dots (they are seen from very near)
        fr = Frame(
            eye=tuple(eye),
            target=tuple(tgt),
            fov=fov,
            draws=draws,
            particles=parts,
            labels=labels,
            focus=tuple(float(x) for x in s_c),
            focus_radius=float(s_r0),
            far_radius=float(s_r1),
            far_center=tuple(float(x) for x in s_fc),
            grid_center=(c[0], c[2]),
            fade=fade,
            sun=tuple(float(x) for x in sun),
            bloom=0.9 if look_name == "macro_dark" else 0.6,
            lights=self._lights(c, T),
            style=style,
            dof=dof,
            focus_dist=focus_d,
            time=float(T),
            dyn=dyn,
            night=float(style.get("night", 0.0)),
        )
        if self.city is not None and not iso and self._city_shot(i, ending, t):
            self.city.add_draws(fr, i, T, self)
            if fr.night > 0.3:  # street lamps light the street at night
                fr.lights = sorted(
                    fr.lights + self.city.lights(c, T), key=lambda li: float(np.linalg.norm(np.asarray(li[0]) - c))
                )[:4]
                if not ending:  # + a soft warm work light on what we film: the subject never sinks into the blue
                    fr.lights = [self._night_key(eye, c, lo_hi=self._cams[i])] + fr.lights[:3]
        elif iso in ("hero", "macro") and self._dark_subject(i):  # a dark part alone: a work light shows its shape
            pos, col, reach = self._night_key(eye, c, lo_hi=self._cams[i])
            fr.lights = [(pos, tuple(x * 2.2 for x in col), reach)] + fr.lights[:3]
        elif fr.night > 0.3 and not ending:  # a room at night: lamps on, + a warm work light on the subject
            pos, col, reach = self._night_key(eye, c, lo_hi=self._cams[i])
            fr.lights = [(pos, tuple(x * 1.5 for x in col), reach)] + fr.lights[:3]  # no street lamps: brighter
        if cam is None and not ending and i > 0 and self.hard_change(i) and t < XFADE and _cross:
            # into / out of the micro world (or after a dive into a tank): a short crossfade from the last moment of
            # the previous shot, never a dip to a colour (that was a white flash on the light looks)
            fr.cross = (self.frame(sc["start"] - 1e-3, label_tex, _cross=False), 1.0 - smoother(t / XFADE))
        return fr

    @staticmethod
    def _night_key(eye, c, lo_hi: dict) -> tuple:
        """A warm point light above the subject, on the camera's side (like a work lamp): at night the filmed thing
        reads clearly against the dark blue city. Its reach follows the camera distance and the subject's size."""
        c = np.asarray(c, np.float64)
        to_cam = np.asarray(eye, np.float64) - c
        dist = max(float(np.linalg.norm(to_cam)), 0.3)
        size = float(np.max(np.asarray(lo_hi["hi"]) - np.asarray(lo_hi["lo"])))
        up = min(0.3 * dist, 0.2 * dist + 0.25 * size)
        pos = c + to_cam * 0.22 + np.array([0.0, up, 0.0])  # near the subject: walls by the lens stay dark
        reach = 1.05 * float(np.linalg.norm(pos - c)) + 0.45 * dist + 0.3 * size
        return tuple(float(x) for x in pos), (0.34, 0.27, 0.19), float(max(2.5, reach))

    def _city_shot(self, i: int, ending: bool, t: float) -> bool:
        """The city is drawn in shots of its area (and while flying out of one), and in the ending overview."""
        aid = self.city.aid

        def in_city(j):
            tgt = self._target(j)
            return bool(self.groups.get(tgt)) and self.groups[tgt][0].area == aid

        if ending:
            return in_city(0) or in_city(len(self.scenes) - 1)
        return in_city(i) or (i > 0 and in_city(i - 1) and t < self.flight(i) + 0.05)

    def hard_change(self, i: int) -> bool:
        """Shot i can't be flown into: it starts in another world (micro ↔ normal) or after a dive into a tank."""
        if i <= 0:
            return False
        prev = self._cams[i - 1]
        return prev["move"] == "zoom_into" or prev["micro"] != self._cams[i]["micro"]

    def _holders(self) -> set:
        """Set pieces that hold something up: the counter, desk or table top under an object placed on it, the
        ceiling panel above one hung from it. A shot or the ending overview may leave walls and props out, never
        these (or the object would float)."""
        if "_holders_c" not in self.__dict__:
            from .decor import inst_box  # noqa: PLC0415

            out = set()
            held = [x for x in self.insts if getattr(x, "support", "")]
            env = [x for x in self.insts if x.oid in self.env_ids]
            for obj in held:
                lo, hi = inst_box(obj)
                for e in env:
                    elo, ehi = inst_box(e)
                    if ehi[0] < lo[0] or elo[0] > hi[0] or ehi[2] < lo[2] or elo[2] > hi[2]:
                        continue  # not under / over it
                    if (obj.support != "ceiling" and abs(float(ehi[1] - lo[1])) < 0.12) or (
                        obj.support == "ceiling" and abs(float(elo[1] - hi[1])) < 0.12
                    ):
                        out.add(e.oid)
            self._holders_c = out
        return self._holders_c

    def _vis_of(
        self, i: int, inst: Inst, st: dict, eye, tgt, fov: float, flying: bool = False, T: float | None = None
    ) -> tuple:
        """(leave the whole object out?, parts left out, parts made see-through) for camera (eye, tgt) in shot i.
        flying: the camera is on its way into shot i; then even the filmed machine's own casing that comes right up
        to the lens fades out (the flight may pass through a wall of the building around it)."""
        focus_id = self._cams[i]["target"]
        sea = getattr(self, "afloat", {}).get(focus_id, ("",))[0] == inst.oid  # the water its boat floats on
        if inst.oid in self._holders() or inst.asset in FLOORS_FLAT or sea:
            return False, set(), set()  # the counter under a microwave stays, floors stay: nothing floats or shows
            # what is under it (a floor slab left out showed the yellow pad below it)
        if inst.oid in self.env_ids and self._in_front_of_subject(inst, st, eye, tgt, fov, i):
            return True, set(), set()  # a prop drawn over the subject: leave it out (clean composition)
        if (
            inst.oid in self.groups
            and inst.oid not in self._needed(i)
            and inst.oid not in self._focus[i]  # (the ending's overview: the flower the bee visits stays)
            and not any(p.shell for p in inst.model.parts)
            and not self._around_subject(inst, st, i)
            and self._in_front_of_subject(inst, st, eye, tgt, fov, i)
        ):
            return True, set(), set()  # an object this line doesn't use, in front of the subject: out of the shot
        hidden_parts = set()
        if (
            inst.oid not in self._focus[i]
            and inst.asset not in ("pad", "ground", "terrain", "ground_plate")
            and self._blocks(inst, st, eye, tgt)
        ):
            if inst.oid in self.env_ids:
                return True, set(), set()  # a prop in front of the subject: leave it out
            if any(p.shell for p in inst.model.parts):  # a roof or wall in the way: leave out exactly the
                hidden_parts = self._blocking_parts(inst, st, eye, tgt)  # parts that block (no ghost lines)
        if inst.oid not in self._focus[i] and inst.asset not in ("pad", "ground", "terrain", "ground_plate"):
            near = self._near_lens_parts(inst, st, eye, tgt, fov)  # a post sweeping past right in front of the lens
            if near and inst.oid in self.env_ids:
                return True, set(), set()
            hidden_parts |= {k for k in near if not _works(inst.model.parts[k])}
        elif flying and inst.asset not in ("pad", "ground", "terrain", "ground_plate"):
            keep = set(self.part_names(inst.model, self._cam_part(i))) if self._cam_part(i) else set()
            near = self._near_lens_parts(inst, st, eye, tgt, fov)
            hidden_parts |= {
                k
                for k in near - keep
                if inst.model.parts[k].shell or not _works(inst.model.parts[k]) and inst.model.parts[k].opacity > 0.6
            }
        see_through = set()
        part = getattr(self, "_aim_part", "") or self._cam_part(i)  # (after a glide: the second part)
        if inst.oid == focus_id and part:  # its own walls/panels in front of the part we film
            keep = set(self.part_names(inst.model, part))
            sc = self.scenes[i]  # (cut open by the shot's end: decided once per shot, from before the cut opens too)
            if max(st["cut"], self.state(inst, sc["start"] + 0.9 * sc["dur"])["cut"]) > 0.5:  # cut open: the outside
                # pieces in front (a lake, a tree) are cut away, not in the way
                keep |= self._outer(inst.model) - self._attached(inst.model, part)
            blocking = self._blocking_parts(inst, st, eye, tgt, any_part=True, liquids=True, T=T) - keep
            see_through = {
                k
                for k in blocking
                if inst.model.parts[k].kind == "liquid"  # water: see through it
                or not inst.model.parts[k].shell
            }  # a working part in front: glass, never missing
            # its own casing in front of the part (a nacelle around the fan, an engine block around a piston) is
            # CUT OPEN through the part, never removed: the part stays inside its body (Part 15). Only the
            # machine's flat side panels that are not round the part are left out.
            shells = {k for k in blocking - see_through if inst.model.parts[k].shell}
            if quality.outside_part(inst.model, part) or self._sunk(inst.oid, part):
                blocking -= shells  # fins on the case, a door, a lake seen over its hills: the casing stays closed
                shells = set()
            if shells:
                self.__dict__.setdefault("_own_cut", {}).setdefault((i, inst.oid), set()).update(shells)
            hidden_parts |= blocking - see_through - shells
        parent_of_focus = (
            any(self.mounts.get(f, (None,))[0] is inst for f in self._focus[i])
            and float(np.linalg.norm(np.asarray(eye) - np.asarray(tgt))) < inst.radius * 1.15
        )
        # the car around its engine is a ghost only when the camera is close on the engine; wide shots and
        # shots of the car show the real car with its hood open
        if parent_of_focus:  # an engine inside its car: the car is a ghost, nothing of it in front of the engine
            hidden_parts |= self._shell_parts_over_subject(inst, st, eye, tgt, fov, i, any_size=True, any_part=True)
            hidden_parts |= self._blocking_parts(inst, st, eye, tgt, any_part=True)
        elif inst.oid not in self._focus[i] and any(p.shell for p in inst.model.parts):
            hidden_parts |= self._shell_parts_over_subject(inst, st, eye, tgt, fov, i)
        return False, hidden_parts, see_through - hidden_parts

    def _macro_ghosts(self, i: int, inst, near_box) -> set:
        """The parts of the filmed machine a macro shot keeps as a faint outline: BEHIND the filmed part (its
        context: never a part floating alone), never between the lens and it. Decided once per shot (no pops)."""
        cache = self.__dict__.setdefault("_ghost_cache", {})
        if i in cache:
            return cache[i]
        sc = self.scenes[i]
        tr = self.flight(i)
        old_aim, self._aim_i = getattr(self, "_aim_i", None), i
        eye = np.asarray(self._camera(i, tr + (sc["dur"] - tr) * 0.5)[0], np.float32)
        self._aim_i = old_aim
        m0 = self.inst_matrix(inst, self.state(inst, sc["start"] + sc["dur"] * 0.5))
        nc, nsz = (near_box[0] + near_box[1]) / 2, float(np.max(near_box[1] - near_box[0]))
        out = set()
        for k, part in enumerate(inst.model.parts):
            lo, hi = part.geo.bounds()
            if part.shell or part.opacity < 0.5 or part.kind == "beam" or float(np.max(hi - lo)) > 3.0 * nsz:
                continue
            c = (m0 @ np.append((lo + hi) / 2, 1.0).astype(np.float32))[:3]
            if np.linalg.norm(c - eye) >= np.linalg.norm(nc - eye) + 0.25 * nsz:
                out.add(k)
        cache[i] = out
        return out

    def _shot_vis(self, i: int) -> dict:
        """What shot i leaves out, decided ONCE for the whole shot from a few camera positions after the flight in
        (a union): a panel never vanishes in one frame in the middle of a shot (that was a visible pop)."""
        cache = self.__dict__.setdefault("_vis_cache", {})
        if i in cache:
            return cache[i]
        sc = self.scenes[i]
        du, tr = sc["dur"], self.flight(i)
        out: dict = {}
        old_aim = getattr(self, "_aim_i", None)
        self._aim_i = i
        n_s = max(4, min(14, int((du - tr) / 0.4) + 2))  # every ~0.4 s: a post the camera passes is caught too
        th = self._cams[i].get("then")
        for f in [k / (n_s - 1) for k in range(n_s)]:
            t = tr + (du - tr) * f
            T = sc["start"] + min(t, du - 1e-3)
            eye, tgt, fov, _ = self._camera(i, min(t, du))
            # the car walls in front of the passenger the camera glides to: see-through (a rider is never hidden)
            self._aim_part = sc["plan"]["camera"]["then"]["part"] if th and T >= th[0] else ""
            for inst in self.insts:
                st = self.state(inst, T)
                if st["vis"] <= 0.01:
                    continue
                skip, hid, see = self._vis_of(i, inst, st, eye, tgt, fov, T=T)
                if not (skip or hid or see):
                    continue
                o = out.setdefault(inst.oid, [False, set(), set()])
                o[0] = o[0] or skip
                o[1] |= hid
                o[2] |= see
        self._aim_i, self._aim_part = old_aim, ""
        named: dict = {}  # the parts this shot glides to or labels stay solid all shot (a booster was glass)
        for tg in [sc["plan"]["camera"]["then"]["part"] if th else ""] + [lb.get("target", "") for lb in sc["plan"]["labels"]]:
            oid, _, pn = (tg if "." in tg else f"{self._target(i)}.{tg}").partition(".")
            if pn and oid in self.groups and oid in out:
                named.setdefault(oid, set()).update(self.part_names(self.groups[oid][0].model, pn))
        res = {oid: (sk, hid - named.get(oid, set()), see - hid - named.get(oid, set())) for oid, (sk, hid, see) in out.items()}
        cache[i] = res
        return res

    def _own_cut_planes(self, inst, own_w: tuple, T: float, base: tuple | None = None) -> dict:
        """{part index: clip plane} for the casing parts of the filmed machine that stand between the camera and the
        filmed part: cut through the part's middle, square to the view (fixed per shot). own_w = ((shot, weight)
        now, (shot, weight) before): while the camera flies between shots the cut sweeps in / out (no one-frame hole)."""
        own = self.__dict__.get("_own_cut", {})
        if not own:
            return {}
        out = {}
        ks = set()
        for j, wt in own_w:
            if j is not None and wt > 0:
                ks |= own.get((j, inst.oid), set())
        for k in ks:
            acc_n, acc_c, w = np.zeros(3), np.zeros(3), 0.0
            for j, wt in own_w:
                if j is None or wt <= 0 or k not in own.get((j, inst.oid), set()):
                    continue
                n, c = self._own_cut_plane(j, inst, T)
                acc_n += n * wt
                acc_c += c * wt
                w += wt
            if w <= 1e-4:
                continue
            if base is not None and w < 1.0:  # (base: the open cutaway's plane takes the rest of the weight)
                acc_n, acc_c, w = acc_n + base[0] * (1.0 - w), acc_c + base[1] * (1.0 - w), 1.0
            n = acc_n / max(np.linalg.norm(acc_n), 1e-9)
            c = acc_c / w
            out[k] = (*n, float(np.dot(n, c)) + inst.radius * 1.2 * (1.0 - min(1.0, w)))
        return out

    def _own_cut_plane(self, j: int, inst, T: float) -> tuple:
        cache = self.__dict__.setdefault("_own_n", {})
        if j not in cache:
            du, tr = self.scenes[j]["dur"], self.flight(j)
            eye, tgt, _ = self._cam_path(j, tr + 0.5 * max(du - tr, 0.0))
            n = np.asarray(eye, np.float64) - np.asarray(tgt, np.float64)
            n /= max(np.linalg.norm(n), 1e-9)  # (camera-facing: an upright or snapped cut sweeps a whole wall away
            cache[j] = n  # in one frame, a flash the brightness gate catches)
        pb = self.part_box(inst.oid, self._cam_part(j), T, margin=False) if self._cam_part(j) else None
        c = (pb[0] + pb[1]) / 2 if pb is not None else np.asarray(inst.pos, np.float64)
        return cache[j], np.asarray(c, np.float64)

    def _hero_normal(self, i: int) -> np.ndarray:
        cache = self.__dict__.setdefault("_hero_n", {})
        if i not in cache:
            du, tr = self.scenes[i]["dur"], self.flight(i)
            eye, tgt, _ = self._cam_path(i, tr + 0.5 * max(du - tr, 0.0))
            n = np.asarray(eye, np.float64) - np.asarray(tgt, np.float64)
            n[1] = 0
            n /= max(np.linalg.norm(n), 1e-6)
            ca, sa = math.cos(math.radians(55)), math.sin(math.radians(55))
            cache[i] = np.array([n[0] * ca - n[2] * sa, 0.0, n[0] * sa + n[2] * ca])
        return cache[i]

    def _hero_cut(self, inst, k: int, part, m, plane, color, emi: float, dyn: list) -> bool:
        """Cut one hero part exactly with manifold3d: its body + a cut face in its own darker colour, piece by piece (12 blades
        get 12 small faces, not a comb), hollow parts as a thin rim. False = not a closed solid (clip it instead)."""
        from . import cad  # noqa: PLC0415

        if not cad.manifold_available():
            return False
        key = (inst.oid, k, np.round(m, 5).tobytes(), tuple(round(float(x), 5) for x in plane))
        cache = self.__dict__.setdefault("_cut_cache", {})
        if key not in cache:
            if len(cache) > 600:
                cache.clear()
            wp = (np.hstack([part.geo.pos, np.ones((len(part.geo.pos), 1), np.float32)]) @ m.T)[:, :3]
            try:
                kept, caps, loose = cad.cut(wp, plane[:3], plane[3], hollow=float(getattr(part, "hollow", 0.0) or 0.0))
            except Exception:  # noqa: BLE001
                kept, caps, loose = None, None, None
            if kept is None or len(loose) or (not len(kept) and not len(caps)):
                cache[key] = None
            else:
                smooth = part.geo.nrm is not None
                cache[key] = (
                    kept.reshape(-1, 3),
                    M.smooth_normals(kept.reshape(-1, 3)) if smooth else None,
                    caps.reshape(-1, 3),
                )
        res = cache[key]
        if res is None:
            return False
        kept, knrm, caps = res
        if len(kept):
            dyn.append((kept, color, emi, SHINE.get(part.material, 0.0), knrm))
        if len(caps):
            dyn.append((caps, cap_color(color), 0.06, 0.0, None, _cap_layer(part, m, plane)))
        return True

    def _near_lens_parts(self, inst: Inst, st: dict, eye, tgt, fov: float) -> set:
        """Parts of another object that come within a third of the subject distance of the lens, inside the picture:
        they would fill the frame with a big blurry shape (a barn post, a stall wall) while the camera passes."""
        eye = np.asarray(eye, np.float64)
        fwd = np.asarray(tgt, np.float64) - eye
        dist = float(np.linalg.norm(fwd))
        if dist < 1e-6:
            return set()
        fwd /= dist
        reach = 0.33 * dist
        if float(np.linalg.norm(st["pos"] - eye)) > inst.radius * max(1.0, inst.scale * st["scale"]) * 1.2 + reach:
            return set()
        m = self.inst_matrix(inst, {**st, "vis": 1.0})
        try:
            inv = np.linalg.inv(m.astype(np.float64))
        except np.linalg.LinAlgError:
            return set()
        e = (inv @ np.append(eye, 1.0))[:3]
        cos_half = math.cos(math.radians(fov) / 2 * max(1.0, self.size[0] / self.size[1]) * 1.3)
        out = set()
        for k, part in enumerate(inst.model.parts):
            for a, b in part.boxes or [part.geo.bounds()]:
                q = np.clip(e, a, b)  # the closest point of the part's box to the lens
                w = (m @ np.append(q, 1.0))[:3]
                d = w - eye
                dl = float(np.linalg.norm(d))
                if dl < reach and (dl < 1e-6 or float(np.dot(d, fwd)) / dl > cos_half * 0.6):
                    out.add(k)
                    break
        return out

    def _flight_vis(self, i: int) -> dict:
        """What blocks the view anywhere along the camera's flight into shot i (sampled), like a short shot of its own."""
        cache = self.__dict__.setdefault("_vis_cache", {})
        key = ("fly", i)
        if key not in cache:
            sc = self.scenes[i]
            tr = self.flight(i)
            out: dict = {}
            old_aim = getattr(self, "_aim_i", None)
            self._aim_i = i
            n_f = max(5, min(12, int(tr / 0.15)))  # every ~0.15 s of the flight
            fs = [0.08 + 0.84 * k / (n_f - 1) for k in range(n_f)]
            path = [self._camera(i, tr * f) for f in [0.0] + [k / 40 for k in range(1, 40)] + [1.0]]
            for inst in self.insts:  # a thin wall the camera passes THROUGH between two samples (it filled the frame)
                st = self.state(inst, sc["start"] + tr * 0.5)
                if st["vis"] <= 0.01 or inst.asset in ("pad", "ground", "terrain", "ground_plate"):
                    continue
                hit = self._path_through(inst, st, path)
                if hit:
                    o = out.setdefault(inst.oid, [False, set(), set()])
                    if inst.oid in self.env_ids:
                        o[0] = True
                    else:
                        o[1] |= {k for k in hit if not _works(inst.model.parts[k]) or inst.model.parts[k].shell}
            for f in fs:
                eye, tgt, fov, _ = self._camera(i, tr * f)
                T = sc["start"] + tr * f
                for inst in self.insts:
                    st = self.state(inst, T)
                    if st["vis"] <= 0.01:
                        continue
                    skip, hid, see = self._vis_of(i, inst, st, eye, tgt, fov, flying=True)
                    if skip or hid or see:
                        o = out.setdefault(inst.oid, [False, set(), set()])
                        o[0], o[1], o[2] = o[0] or skip, o[1] | hid, o[2] | see
            self._aim_i = old_aim
            cache[key] = {oid: (sk, hid, see - hid) for oid, (sk, hid, see) in out.items()}
        return cache[key]

    def _path_through(self, inst: Inst, st: dict, path: list) -> set:
        """Parts whose box the camera path [(eye, tgt, fov, _), …] passes through or grazes (within 4 % of the
        distance to what the camera looks at, at least 5 cm): a wall, a floor slab, a post the flight goes through."""
        P = np.array([np.asarray(c[0], np.float64) for c in path])
        lo_w, hi_w = P.min(0), P.max(0)
        r = inst.radius * max(1.0, inst.scale * st["scale"]) * 1.2
        if np.any(st["pos"] < lo_w - r) or np.any(st["pos"] > hi_w + r):
            return set()
        m = self.inst_matrix(inst, {**st, "vis": 1.0}).astype(np.float64)
        try:
            inv = np.linalg.inv(m)
        except np.linalg.LinAlgError:
            return set()
        sc_ = float(np.cbrt(abs(np.linalg.det(m[:3, :3])))) or 1.0
        L = (inv @ np.hstack([P, np.ones((len(P), 1))]).T).T[:, :3]
        D = np.array([float(np.linalg.norm(np.asarray(c[1]) - np.asarray(c[0]))) for c in path])
        out = set()
        for k, part in enumerate(inst.model.parts):
            for a, b in part.boxes or [part.geo.bounds()]:
                a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
                for j in range(len(L) - 1):
                    mg = max(0.05, 0.04 * float(D[j])) / sc_
                    if _seg_box(L[j], L[j + 1], a - mg, b + mg):
                        out.add(k)
                        break
                if k in out:
                    break
        return out

    def _no_cast(self) -> tuple:
        """(objects, (object, part) pairs) that never cast a shadow in this video: whatever any shot leaves out,
        makes see-through or turns x-ray. Their shadow can't fade with them, so it is never there: no shadow pops."""
        cache = self.__dict__.setdefault("_vis_cache", {})
        if "no_cast" not in cache:
            objs, parts = set(), set()
            flights = [self._flight_vis(k) for k in range(1, len(self.scenes)) if self.flight(k) > 0]
            for vis in (
                [self._shot_vis(k) for k in range(len(self.scenes))]
                + flights
                + ([self._ending_vis()] if self.ending == "overview" else [])
            ):
                for oid, (skip, hid, see) in vis.items():
                    if skip:
                        objs.add(oid)
                    parts |= {(oid, k) for k in hid | see}
            for e in self.events:
                if e.do == "xray" and e.oid in self.groups:
                    for inst in self.groups[e.oid]:
                        parts |= {(inst.oid, k) for k, p in enumerate(inst.model.parts) if p.shell}
            cache["no_cast"] = (objs, parts)
        return cache["no_cast"]

    def _ending_vis(self) -> dict:
        """What the ending's overview leaves out (a wall between the overview camera and the machine)."""
        cache = self.__dict__.setdefault("_vis_cache", {})
        if "end" not in cache:
            last = len(self.scenes) - 1
            oe, ot = self._overview()
            out = {}
            old_aim, old_focus = getattr(self, "_aim_i", None), self._focus[last]
            self._aim_i = last
            # the system the ending shows is the subject: a beaker's glass is never "in the way" of the overview
            self._focus[last] = list(dict.fromkeys([*old_focus, *self._overview_ids()]))
            try:
                for inst in self.insts:
                    st = self.state(inst, self.total)
                    if st["vis"] <= 0.01:
                        continue
                    skip, hid, see = self._vis_of(last, inst, st, oe, ot, self.fov)
                    if skip or hid:
                        out[inst.oid] = (skip, hid, set())
            finally:
                self._aim_i, self._focus[last] = old_aim, old_focus
            cache["end"] = out
        return cache["end"]

    def _lights(self, c, T: float) -> list:
        """Warm point lights: lamps (always on) and windows that are lit, nearest to what we look at (max 4)."""
        found = []
        for inst in self.insts:
            if float(np.linalg.norm(inst.pos - c)) > 45:
                continue
            kinds = {p.kind for p in inst.model.parts}
            if not kinds & {"lamp", "light"}:
                continue
            st = self.state(inst, T)
            if st["vis"] < 0.5:
                continue
            m = self.inst_matrix(inst, st)
            for p in inst.model.parts:
                on = p.kind == "lamp" or (
                    p.kind == "light" and st["light"] > 0.5 and inst.asset in ("house", "factory", "skyscraper")
                )
                if not on:
                    continue
                lo, hi = p.geo.bounds()
                pos = (m @ np.append((lo + hi) / 2, 1.0))[:3]
                found.append(
                    (float(np.linalg.norm(pos - c)), tuple(pos), (1.0, 0.72, 0.4), 6.0 if p.kind == "lamp" else 4.0)
                )
        found.sort(key=lambda x: x[0])
        return [(p, col, r) for _, p, col, r in found[:4]]

    # ------------------------------------------------------------------ particles
    def _wake(self, T: float) -> list:
        """White foam behind a boat on the move: the 19.5 degree V (Kelvin's wedge) and a trail, made from where it
        was in the last 2.4 s, so a boat the camera follows over a calm sea still shows that it sails."""
        out = []
        for oid, (_, top) in getattr(self, "afloat", {}).items():
            inst = self.groups[oid][0]
            path = [np.asarray(self.state(inst, max(0.0, T - 0.04 * k))["pos"], np.float64) for k in range(62)]
            for k in range(1, 61):
                v = (path[k] - path[k + 1])[[0, 2]] / 0.04
                sp = float(np.linalg.norm(v))
                if sp < 0.3:
                    continue
                side = np.array([-v[1], v[0]]) / sp
                fade = (1.0 - k / 61) * min(1.0, sp / 1.5)
                wid = float(np.linalg.norm((path[0] - path[k])[[0, 2]])) * 0.354  # tan 19.5 degrees
                for sd in (-1.0, 0.0, 1.0):
                    size = max((0.22 + 0.012 * k) * float(inst.scale), 0.05 * sp) * (0.7 if sd == 0 else 1.0) * fade
                    # (at least the gap to the next blob: a foam line, not a trail of dots)  # soft, overlapping
                    out.append([path[k][0] + side[0] * wid * sd, top + 0.03, path[k][2] + side[1] * wid * sd, size,
                                0.95, 0.98, 1.0, 0.3])
        return out

    def particles(self, i: int, T: float) -> np.ndarray | None:
        out = self._air(i, T) + self._wake(T)
        for e in self.events:
            if e.do not in ("flow", "bubbles", "smoke", "sparks", "cutaway") or not (e.start <= T < e.end):
                continue
            if abs(e.scene - i) > 1:
                continue
            t = T - e.start
            color = hex_rgb(e.params["color"]) if e.params.get("color") else FLOW_COLORS.get(e.do, (0.45, 0.86, 0.36))
            rise = smoother(t / 1.0) if e.do == "flow" else min(1.0, t / 0.4)  # a stream glows up over 1 s (no pop)
            fade = rise * (min(1.0, max(0.0, (e.end - T) / 0.35)) if e.end != math.inf else 1.0)
            rng = np.random.default_rng(zlib.crc32(f"{e.oid}/{e.do}/{e.scene}".encode()))
            if e.do in ("flow", "sparks", "bubbles"):  # drawn by fx(): comets and see-through bubbles
                continue
            if e.do in ("flow", "sparks"):
                path = self._flow_path(e, T)
                if path is None or (e.do == "flow" and P.flow_style(e.params) in OWN_LOOK):
                    continue  # (a styled flow is drawn by `effects`: wave fronts, an arc, streaks)
                lengths = np.linalg.norm(np.diff(path, axis=0), axis=1)
                total = float(lengths.sum()) or 1.0
                k_size = self._flow_scale(e)  # small machines get small particles (an engine is 0.6 m)
                pipe_r = self._pipe_radius(e)  # a dot never bulges out of the tube it runs in
                n = int(e.params.get("count", max(18, min(60, int(total / (0.55 * k_size)))) if e.do == "flow" else 14))
                speed = e.params.get("speed", (2.2 if e.do == "flow" else 7.0) * max(0.25, k_size))
                c2 = hex_rgb(e.params["color2"]) if e.params.get("color2") else None
                ph = rng.random(n)
                for k in range(n):
                    s = ((ph[k] + speed * t / total) % 1.0) * total
                    if s > speed * t:  # particles start at the beginning (no pop-in in the middle)
                        continue
                    p = _along(path, lengths, s)
                    if e.do == "sparks":
                        p = p + rng.normal(0, 0.05 * k_size, 3)
                    ends = min(1.0, s / (0.06 * total), (total - s) / (0.06 * total))  # shrink in/out at the path ends
                    size = min((0.16 if e.do == "flow" else 0.1) * k_size, 1.25 * pipe_r) * fade * max(0.0, ends)
                    col = color if c2 is None else tuple(a + (b - a) * (s / total) for a, b in zip(color, c2))
                    out.append([*p, size, *col, 0.5 if e.do == "flow" else 1.2])
            elif e.do == "cutaway":  # the cut-open tank shows what lives inside: drifting bacteria
                inst = self.groups[e.oid][0]
                if inst.asset not in ("tank", "digester") and not e.params.get("bacteria"):
                    continue  # a machine cut open shows its own working parts, not germs
                lo, hi = self.group_box(e.oid, T)
                c = (lo + hi) / 2
                surf = (
                    self.anchor(e.oid, "surface", T)
                    if "surface" in inst.model.anchors
                    else self.anchor(e.oid, "inside", T) * np.array([1, 2.0, 1])
                )
                r = min(hi[0] - lo[0], hi[2] - lo[2]) * 0.4
                for k in range(46):
                    a, rr, h = rng.random() * 6.283, math.sqrt(rng.random()) * r, rng.random()
                    y = float(lo[1]) + 0.3 + h * max(0.5, float(surf[1]) - float(lo[1]) - 0.5)
                    wob = 0.15 * math.sin(t * 1.7 + k)
                    out.append(
                        [
                            c[0] + rr * math.cos(a) + wob,
                            y + 0.1 * math.sin(t * 2.1 + k * 0.7),
                            c[2] + rr * math.sin(a),
                            0.11 * min(1.0, t / 0.6) * fade,
                            0.45,
                            0.86,
                            0.36,
                            0.4,
                        ]
                    )
            elif e.do == "bubbles":
                inst = self.groups[e.oid][0]
                lo, hi = self.group_box(e.oid, T)
                c = (lo + hi) / 2
                surf = (
                    self.anchor(e.oid, "surface", T)
                    if "surface" in inst.model.anchors
                    else np.array([c[0], hi[1], c[2]])
                )
                r = min(hi[0] - lo[0], hi[2] - lo[2]) * 0.35
                kb = float(min(1.0, max(0.08, inst.radius / 4.0)))  # bubbles in a toilet bowl are small
                cols, surf_y, kb = self._bubble_cols(e, inst, T, kb)
                for _ in range(int(e.params.get("count", 26))):
                    a, rr, ph = rng.random() * 6.283, math.sqrt(rng.random()) * r, rng.random()
                    h = (ph + t * 0.45) % 1.0
                    y = float(lo[1]) + 0.3 * kb + h * (float(surf[1]) - float(lo[1]) + 1.2 * kb)
                    wrap = min(1.0, h / 0.1, (1.0 - h) / 0.1)  # grow at the bottom, fade at the top (no pop)
                    x, z = c[0] + rr * math.cos(a), c[2] + rr * math.sin(a)
                    if cols is not None:
                        b0 = cols[int(ph * len(cols)) % len(cols)]
                        x, y, z = float(b0[0]), float(b0[1]) + h * max(surf_y - float(b0[1]) - kb * 0.15, 0.0), float(b0[2])
                    out.append(
                        [
                            x,
                            y,
                            z,
                            (0.1 + 0.08 * h) * kb * fade * wrap,
                            *color,
                            0.35,
                        ]
                    )
        return np.asarray(out, np.float32) if out else None

    def _pipe_radius(self, e: Event) -> float:
        """Radius (m) of the tube a flow runs in: from the middle of each path segment, rays go out sideways to the
        machine's surface; the median distance. inf when the flow is in the open (no machine path, nothing around)."""
        oid, name, to = e.oid, e.params.get("path"), e.params.get("to")
        if not (name and name in self.groups[oid][0].model.paths):
            name = "flow"
            if isinstance(to, str) and to.split(".")[0] in self.groups:
                oid = to.split(".")[0]
            elif to:
                return math.inf
        inst = self.groups[oid][0]
        path = inst.model.paths.get(name)
        if not path:
            return math.inf
        cache = self.__dict__.setdefault("_pipe_r", {})
        if (oid, name) not in cache:
            tris = np.concatenate([p.geo.pos.reshape(-1, 3, 3) for p in inst.model.parts if p.geo.tris])
            reach = float(np.max(np.ptp(tris.reshape(-1, 3), 0)))
            d = []
            for a, b in zip(np.asarray(path[:-1], np.float64), np.asarray(path[1:], np.float64)):
                if np.linalg.norm(b - a) < 1e-6:
                    continue
                ax = (b - a) / np.linalg.norm(b - a)
                n1 = np.cross(ax, [0.0, 1.0, 0.0] if abs(ax[1]) < 0.9 else [1.0, 0.0, 0.0])
                n1 /= np.linalg.norm(n1)
                for n in (n1, -n1, np.cross(ax, n1), -np.cross(ax, n1)):
                    t = _hit_t((a + b) / 2, (a + b) / 2 + n * reach, tris)
                    t = t[t > 1e-6]
                    d.append(float(t.min()) * reach if len(t) else math.inf)
            cache[(oid, name)] = float(np.median(d)) * inst.scale if d else math.inf
        return cache[(oid, name)]

    def _flow_scale(self, e: Event) -> float:
        """Particle size for a flow: 1 for big plants (tanks, pipes), smaller for small machines."""
        inst = self.groups[e.oid][0]
        r = inst.radius
        if inst.asset in ("pipe", "wire", "cable", "chain") and e.params.get("to"):
            to = str(e.params["to"]).split(".")[0]
            r = self.groups[to][0].radius if to in self.groups else r
        return float(min(1.0, max(min(0.1, 0.6 * r), r / 4.0)))  # (small things: small particles, never toy-sized)

    def arrows(self, i: int, T: float) -> list:
        """Glowing arrows that travel along every flow: the viewer sees where things go."""
        out = []
        for e in self.events:
            if e.do not in ("flow", "sparks") or not (e.start <= T < e.end) or abs(e.scene - i) > 0:
                continue
            if e.params.get("arrows") is False or (e.do == "flow" and P.flow_style(e.params) in OWN_LOOK):
                continue
            path = self._flow_path(e, T)
            if path is None or len(path) < 2:
                continue
            lengths = np.linalg.norm(np.diff(path, axis=0), axis=1)
            total = float(lengths.sum())
            k = self._flow_scale(e)
            if total < 1.5 * k:
                continue
            t = T - e.start
            style = P.flow_style(e.params) if e.do == "flow" else ""
            color = hex_rgb(e.params["color"]) if e.params.get("color") else (
                EFFECT_COLORS.get(style) or FLOW_COLORS.get(e.do, (0.45, 0.86, 0.36)))  # fmt: skip (as its streaks)
            c2 = hex_rgb(e.params["color2"]) if e.params.get("color2") else None
            n = max(1, min(4, int(total / (2.2 * k))))
            speed = 0.6 * max(0.25, k) * (2.0 if e.do == "sparks" else 1.0)
            for a in range(n):
                s = ((a / n + speed * t / total) % 1.0) * total
                p = _along(path, lengths, s)
                q = _along(path, lengths, min(total, s + 0.05 * total))
                d = q - p
                if float(np.linalg.norm(d)) < 1e-6:
                    continue
                d /= np.linalg.norm(d)
                yaw = math.degrees(math.atan2(-d[2], d[0]))
                pitch = math.degrees(math.asin(max(-1.0, min(1.0, d[1]))))
                m = np.eye(4, dtype=np.float32)
                m[:3, :3] = rot_matrix(0, yaw, pitch) * (0.45 * k)
                m[:3, 3] = p
                col = color if c2 is None else tuple(x + (y - x) * (s / total) for x, y in zip(color, c2))
                fade = min(1.0, t / 0.4) * min(1.0, s / (0.3 * k + 1e-6), (total - s) / (0.3 * k + 1e-6))
                out.append(
                    Draw("__arrow", m, tuple(min(1.0, c * 1.05 + 0.03) for c in col), 0.55, 0.95 * fade, shadow=False)
                )
        return out

    def effects(self, i: int, T: float) -> list:
        """Flows that look like the real thing (dyn meshes): microwaves as rippling wave FRONTS (rings that grow as
        they travel), electricity as a flickering jagged arc, heat as wavy shimmer rising, air and water as streaks."""
        out = []
        for e in self.events:
            style = P.flow_style(e.params) if e.do == "flow" else ""
            if not style or not (e.start <= T < e.end) or abs(e.scene - i) > 0:
                continue
            path = self._flow_path(e, T)
            if path is None or len(path) < 2:
                continue
            lengths = np.linalg.norm(np.diff(path, axis=0), axis=1)
            total = float(lengths.sum()) or 1.0
            k, t = self._flow_scale(e), T - e.start
            kr = float(self.groups[e.oid][0].radius)  # effects sized by the object (k is for dots)
            eye, _, fov, _ = self.camera(i, T - self.scenes[i]["start"])
            px = 2.0 * float(np.linalg.norm(np.mean(path, 0) - eye)) * math.tan(math.radians(fov) / 2) / self.size[1]
            thin = max(0.01 * kr, 1.6 * px)  # one line stays ~2 pixels thick in a wide shot (else it vanishes)
            fade = smoother(min(1.0, t / 0.6)) * (min(1.0, max(0.0, (e.end - T) / 0.35)) if e.end != math.inf else 1.0)
            col = hex_rgb(e.params["color"]) if e.params.get("color") else EFFECT_COLORS[style]
            seed = zlib.crc32(f"{e.oid}/{e.scene}/{style}".encode())
            if style == "waves":
                for f in range(5):
                    s = ((f / 5 + 0.35 * max(0.25, k) * t / total) % 1.0) * total
                    p, d = _along(path, lengths, s), _dir_along(path, lengths, s, total)
                    u = s / total
                    ring = M.torus(max(kr * (0.05 + 0.2 * u), 4 * thin), thin, 20, 4).pos @ _y_to(d).T + p
                    out.append((ring, col, 1.2 * fade * (1.0 - 0.6 * u)))
            elif style == "arc":
                rng = np.random.default_rng(seed + int(T * 15))  # a new jagged path 15 times a second: it flickers
                pts = [_along(path, lengths, total * q) for q in np.linspace(0, 1, 9)]
                pts = [pts[0]] + [q + rng.normal(0, 0.04 * total, 3) for q in pts[1:-1]] + [pts[-1]]
                out.append((M.tube(pts, thin, 5, joints=True).pos, col, 1.6 * fade))
            elif style in ("heat", "air", "water"):  # soft haze and comets: fx()
                continue
        return out

    def _air(self, i: int, T: float) -> list:
        """Ambient particles of the place: bubbles under water, dust, snow, stars, blood cells. Each shot has its own
        cloud around its subject; while the camera flies in, the old cloud fades out and the new one fades in."""
        style = self._looks[min(i, len(self._looks) - 1)][1]
        kind = style.get("air") or self.look.get("air")
        if not kind or (kind == "bubbles" and self.look.get("surface") and style.get("floor") == self.look["surface"]):
            return []  # (a sunny shot above the sea: no bubbles in the sky)
        eye = np.asarray(self.camera(i, T - self.scenes[i]["start"])[0], np.float64) if i < len(self.scenes) else None
        t = T - self.scenes[i]["start"]
        tr = self.flight(i)
        if i > 0 and t < tr and not self._cams[i]["cut"]:
            w = smoother(t / tr) if self.calm else ease(t / tr)
            return self._air_field(i - 1, T, eye, kind, 1.0 - w) + self._air_field(i, T, eye, kind, w)
        return self._air_field(i, T, eye, kind, 1.0)

    def _air_field(self, i: int, T: float, eye, kind: str, k_all: float) -> list:
        if k_all <= 0.01:
            return []
        c = np.asarray(self._cams[i]["c"], np.float64)
        r = max(8.0, self._cams[i]["r"] * 3)
        rng = np.random.default_rng(zlib.crc32(f"air/{kind}".encode()))
        n = {"stars": 160, "snow": 110, "bubbles": 80, "dust": 70, "cells": 36}[kind]
        base = rng.random((n, 3))
        eye = c if eye is None else eye
        near = max(2.0, 0.45 * float(np.linalg.norm(eye - c)))  # nothing big and blurry right in front of the lens
        fog = float(self._looks[min(i, len(self._looks) - 1)][1].get("fog", self.look.get("fog", 1.0)) or 1.0)
        out = []
        for k in range(n):
            x, y, z = (base[k] - 0.5) * 2 * r
            if kind == "stars":  # far away: around the lens (they never slide), inside the fog (they show)
                rs = 0.8 * max(20.0, 1.6 * float(np.linalg.norm(eye - c))) * fog
                d = np.array([x, y, z])
                p = eye + d / max(np.linalg.norm(d), 1e-6) * rs
                out.append([*p, rs * 0.0045 * (0.5 + base[k][0]) * k_all, 1.0, 1.0, 1.0, 1.5])
                continue
            h = 2 * r
            edge = 1.0  # particles fade where they wrap around (no pop at the top / bottom / side)
            if kind == "bubbles":
                u = (base[k][1] * h + T * 0.9) % h
                y = u - r * 0.2
                edge = min(1.0, u / (0.08 * h), (h - u) / (0.08 * h))
                col, size, emi = (0.75, 0.92, 1.0), 0.07 + 0.05 * base[k][2], 0.5
            elif kind == "snow":
                u = (base[k][1] * h + T * 0.7) % h
                y = h - u
                edge = min(1.0, u / (0.08 * h), (h - u) / (0.08 * h))
                col, size, emi = (1.0, 1.0, 1.0), 0.06, 0.4
            elif kind == "cells":
                y = abs(y) * 0.5 + 0.5 + 0.3 * np.sin(T * 0.8 + k)
                x += np.sin(T * 0.3 + k) * 0.8
                col, size, emi = (0.82, 0.12, 0.16), 0.16 + 0.1 * base[k][2], 0.1
            else:  # dust
                y = abs(y) * 0.4 + 0.3 + 0.2 * np.sin(T * 0.5 + k)
                u = (x + r + T * 0.25) % (2 * r)
                x = u - r
                edge = min(1.0, u / (0.1 * r), (2 * r - u) / (0.1 * r))
                col, size, emi = (0.95, 0.85, 0.65), 0.04, 0.2
            dist = float(np.linalg.norm(np.array([c[0] + x, y, c[2] + z]) - eye))
            lens = min(1.0, max(0.0, (dist - near) / (0.4 * near)))  # near the lens: shrinks away smoothly
            kk = k_all * edge * lens
            if kk <= 0.01:
                continue
            out.append([c[0] + x, y, c[2] + z, size * kk, *col, emi])
        return out

    def _px(self, i: int, T: float, at) -> float:
        """Metres per pixel at a point (lines stay a few pixels thick in every shot)."""
        eye, _, fov, _ = self.camera(i, T - self.scenes[i]["start"])
        d = float(np.linalg.norm(np.asarray(at, np.float64) - np.asarray(eye, np.float64)))
        return 2.0 * d * math.tan(math.radians(fov) / 2) / self.size[1]

    def fx(self, i: int, T: float, eye) -> list:
        """Effects that look like the real thing in our style, as see-through or glowing meshes: air and water as
        tapered comets racing along the flow, a liquid in a pipe as soft blobs stretched along it, sparks as bright
        streaks that fly and fall, bubbles as shiny see-through balls that wobble up and grow, heat as a warm haze that
        rises and sways, electricity with a soft glow around its jagged core."""
        out = []
        for e in self.events:
            if e.do not in ("flow", "sparks", "bubbles", "snap", "clamp") or abs(e.scene - i) > 1:
                continue
            if e.do in ("snap", "clamp"):
                if e.start + 0.25 <= T < e.start + 2.2:
                    out += self._brake_sparks(e, T)
                continue
            if not (e.start <= T < e.end):
                continue
            t = T - e.start
            fade = smoother(min(1.0, t / 0.6)) * (min(1.0, max(0.0, (e.end - T) / 0.35)) if e.end != math.inf else 1.0)
            rng = np.random.default_rng(zlib.crc32(f"{e.oid}/{e.do}/{e.scene}/fx".encode()))
            if e.do == "bubbles":
                out += self._bubbles(e, T, t, fade, rng)
                continue
            if e.do == "sparks" and not e.params.get("to") and not e.params.get("path"):
                out += self._shower(e, T, t, fade, rng)
                continue
            if e.do == "flow" and any(w in str(e.params.get("path", "")) for w in ("spray", "sprinkl", "squirt")):
                out += self._jets(e, T, t, fade, rng)
            path = self._flow_path(e, T)
            if path is None or len(path) < 2:
                continue
            lengths = np.linalg.norm(np.diff(path, axis=0), axis=1)
            total = float(lengths.sum()) or 1.0
            style = P.flow_style(e.params) if e.do == "flow" else "sparks"
            kr = float(self.groups[e.oid][0].radius)
            px = self._px(i, T, np.mean(path, 0))
            col = hex_rgb(e.params["color"]) if e.params.get("color") else (
                EFFECT_COLORS.get(style) or FLOW_COLORS.get(e.do, (0.45, 0.86, 0.36)))  # fmt: skip
            if style == "heat" and float(path[-1][1] - path[0][1]) > 0.5 * total:  # rising off a hot part: a haze
                out += self._heat(path[0], min(kr, max(1.5 * total, 0.15 * kr)), T, t, fade, col, rng)  # its hot spot's size
                continue
            if style == "heat":  # hot gas led through tubes: warm streaks along them (no haze out of the roof)
                style = "air"
            if style == "arc":
                pts = [_along(path, lengths, total * q) for q in np.linspace(0, 1, 9)]
                jr = np.random.default_rng(zlib.crc32(f"{e.oid}/{e.scene}/arc".encode()) + int(T * 15))
                pts = [pts[0]] + [q + jr.normal(0, 0.04 * total, 3) for q in pts[1:-1]] + [pts[-1]]
                for a_, b_ in zip(pts[:-1], pts[1:]):  # the glow around the jagged core (same jitter as the core)
                    out.append(self._streak(a_, b_, 5.0 * px, col, 0.45 * fade, emi=1.4, additive=True))
                continue
            if style == "waves":
                continue
            k_size = self._flow_scale(e)
            streaks = style in ("air", "light") or (style == "water" and not self._pipe_radius(e) < 0.3 * kr)  # (blood in a vessel)
            if style == "light":  # rays of light: thin, bright, glowing threads that follow the path's bends
                n, rate = 12, 1.2 * max(0.25, k_size) / total
                ln, spread = min(0.3 * total, 160 * px), min(0.01 * kr, 0.01 * total)
                r, op, emi = 2.2 * px, 0.85, 1.4
            elif streaks:  # streaks racing along: a few px thick, tapered, see-through
                n = 14 if style == "air" else 10
                rate = (1.6 if style == "air" else 0.9) * max(0.25, k_size) / total  # of the path per second
                ln = min(0.35 * kr, 0.12 * total, 110 * px)
                spread = min(0.12 * kr, 0.05 * total)
                r = min(max((0.008 if style == "air" else 0.016) * kr, 1.6 * px), 4.0 * px)
                op, emi = (0.4, 0.5) if style == "air" else (0.5, 0.35)
            else:  # a liquid or gas in a pipe, or electric sparks: blobs stretched along the flow
                n = int(e.params.get("count", max(18, min(60, int(total / (0.55 * k_size))))) if e.do == "flow" else 14)
                rate = e.params.get("speed", (2.2 if e.do == "flow" else 7.0) * max(0.25, k_size)) / total
                r = min((0.16 if e.do == "flow" else 0.1) * k_size, 1.25 * self._pipe_radius(e)) * 0.6
                ln, spread = r * (2.2 if e.do == "flow" else 5.0), (0.05 * k_size if e.do == "sparks" else 0.0)
                op, emi = (0.55, 0.5) if e.do == "flow" else (0.9, 1.6)
            c2 = hex_rgb(e.params["color2"]) if e.params.get("color2") else None
            ph = rng.random(n)
            offs = rng.normal(0, 1, (n, 3))
            for k in range(n):
                s = ((ph[k] + rate * t) % 1.0) * total
                if not streaks and s > rate * t * total:
                    continue  # it starts at the beginning (no pop-in in the middle)
                ends = min(1.0, s / (0.06 * total), (total - s) / (0.06 * total))
                if ends <= 0.02:
                    continue
                off = offs[k] * spread
                a_ = _along(path, lengths, max(0.0, s - ln)) + off
                b_ = _along(path, lengths, s) + off
                c = col if c2 is None else tuple(x + (y - x) * (s / total) for x, y in zip(col, c2))
                if not streaks and e.do == "flow":  # lumps and liquid: soft round blobs (a glowing cone reads as fire)
                    d = b_ - a_
                    ln_d = float(np.linalg.norm(d))
                    if ln_d > 1e-6 and op * fade * ends > 0.01:
                        m = np.eye(4, dtype=np.float32)
                        m[:3, :3] = _y_to(d / ln_d) @ np.diag([r * max(0.3, ends), 0.5 * ln_d, r * max(0.3, ends)])
                        m[:3, 3] = (a_ + b_) / 2
                        out.append(Draw("__bubble", m, tuple(c), 0.2, min(0.59, op * fade * ends) + 0.3, shadow=False))
                    continue
                if style == "light":  # a long ray bends with the path (a straight piece cut through the lens)
                    qs = [_along(path, lengths, max(0.0, s - ln * (1 - q))) + off for q in np.linspace(0, 1, 5)]
                    out += [self._streak(p0, p1, r, c, op * fade * ends, emi=emi, additive=True) for p0, p1 in zip(qs, qs[1:])]
                    continue
                out.append(self._streak(a_, b_, r * max(0.3, ends), c, op * fade * ends, emi=emi,
                                        additive=e.do == "sparks"))  # fmt: skip
        return [d for d in out if d is not None]

    @staticmethod
    def _streak(a, b, r: float, color, opacity: float, emi: float = 0.5, additive: bool = False):
        """A tapered comet from tail a to head b, r thick at the head."""
        d = np.asarray(b, np.float64) - np.asarray(a, np.float64)
        ln = float(np.linalg.norm(d))
        if ln < 1e-5 or opacity <= 0.01 or r <= 0:
            return None
        m = np.eye(4, dtype=np.float32)
        m[:3, :3] = _y_to(d / ln) @ np.diag([r, ln, r])
        m[:3, 3] = a
        return Draw("__streak", m, tuple(color), emi, min(0.59, opacity) if not additive else opacity,
                    shadow=False, additive=additive)  # fmt: skip

    def _bubble_cols(self, e: Event, inst, T: float, kb: float) -> tuple:
        """(start points, surface height, size) of bubbles in ONE liquid part (acid in a stomach): they rise inside it
        and burst at its level, never out of the organ. (None, 0, kb) for bubbles in a whole object (a toilet bowl)."""
        if not (e.part and self.part_names(inst.model, e.part)):
            return None, 0.0, kb
        pts = []
        st = self._part_pts(inst, e.part, T, pts)[0]
        Q = np.concatenate(pts)[:, :3]
        lev = float(st["fills"].get(e.part, st["fill"]))
        ylo, yhi = float(Q[:, 1].min()), float(Q[:, 1].max())
        surf_y = ylo + max(0.05, min(lev, 1.0)) * (yhi - ylo)
        mid = Q.mean(0)
        low = Q[Q[:, 1] < ylo + 0.5 * (surf_y - ylo)]
        cols = (low if len(low) else Q)[:: max(1, len(Q) // 64)]
        return mid + (cols - mid) * [0.55, 1.0, 0.55], surf_y, min(kb, 0.12 * (yhi - ylo) + 1e-3)  # off the wall

    def _bubbles(self, e: Event, T: float, t: float, fade: float, rng) -> list:
        inst = self.groups[e.oid][0]
        lo, hi = self.group_box(e.oid, T)
        c = (lo + hi) / 2
        surf = self.anchor(e.oid, "surface", T) if "surface" in inst.model.anchors else np.array([c[0], hi[1], c[2]])
        r = min(hi[0] - lo[0], hi[2] - lo[2]) * 0.35
        kb = float(min(1.0, max(0.08, inst.radius / 4.0)))  # bubbles in a toilet bowl are small
        top = float(surf[1]) - float(lo[1]) + 1.2 * kb
        color = hex_rgb(e.params["color"]) if e.params.get("color") else (0.82, 0.94, 1.0)
        out = []
        cols, surf_y, kb = self._bubble_cols(e, inst, T, kb)
        for k in range(int(e.params.get("count", 26))):
            a, rr, ph, v = rng.random() * 6.283, math.sqrt(rng.random()) * r, rng.random(), 0.35 + 0.25 * rng.random()
            if cols is not None:
                b0 = cols[int(rng.integers(len(cols)))]
                u = (ph + t * v) % 1.0
                h = u * u * (1.6 - 0.6 * u)
                size = (0.08 + 0.07 * h) * kb * fade * min(1.0, u / 0.08, (1.0 - u) / 0.08)
                if size <= 1e-4:
                    continue
                y = float(b0[1]) + min(h, 1.0) * max(surf_y - float(b0[1]) - size, 0.0)
                m = np.eye(4, dtype=np.float32)
                m[:3, :3] = np.diag([size, size * (0.9 + 0.1 * math.sin(9 * t + k)), size])
                m[:3, 3] = [float(b0[0]) + 0.15 * kb * math.sin(6.0 * t + 6.3 * ph), y, float(b0[2])]
                out.append(Draw("__bubble", m, color, 0.15, 0.32, shadow=False, shine=1.0))
                continue
            u = (ph + t * v) % 1.0
            h = u * u * (1.6 - 0.6 * u)  # it speeds up as it rises (buoyancy), then keeps going
            wob = 0.25 * kb * (0.4 + h) * math.sin(2 * math.pi * (2.2 + rng.random()) * t + 6.3 * ph)  # a zig-zag
            size = (0.08 + 0.07 * h) * kb * fade * min(1.0, u / 0.08, (1.0 - u) / 0.08)
            if size <= 1e-4:
                continue
            m = np.eye(4, dtype=np.float32)
            m[:3, :3] = np.diag([size, size * (0.9 + 0.1 * math.sin(9 * t + k)), size])  # it wobbles in shape too
            m[:3, 3] = [c[0] + rr * math.cos(a) + wob, float(lo[1]) + 0.3 * kb + h * top, c[2] + rr * math.sin(a)]
            out.append(Draw("__bubble", m, color, 0.15, 0.32, shadow=False, shine=1.0))
        return out

    def _heat(self, src, kr: float, T: float, t: float, fade: float, col, rng) -> list:
        """Heat: a warm, see-through haze rising off the hot part, swaying and fading as it climbs."""
        out = []
        for _ in range(10):
            ph, x0, z0 = rng.random(), rng.normal(0, 0.18), rng.normal(0, 0.1)
            h = (ph + t * 0.35) % 1.0
            if h > t * 0.35 + 0.02:
                continue
            sway = 0.12 * kr * math.sin(2 * math.pi * (0.8 * t + ph)) * h
            s = (0.08 + 0.16 * h) * kr
            m = np.eye(4, dtype=np.float32)
            m[:3, :3] = np.diag([s * 0.7, s * 1.6, s * 0.7])
            m[:3, 3] = np.asarray(src) + np.array([x0 * kr + sway, 1.1 * kr * h, z0 * kr])
            op = 0.35 * fade * min(1.0, h / 0.12) * (1.0 - h) ** 1.3
            out.append(Draw("__puff", m, tuple(col), 1.0, op, shadow=False, additive=True, soft=True))
        return out

    def _brake_sparks(self, e: Event, T: float) -> list:
        """A snapped rope / a clamp: the brakes grip the rails with a shower of sparks that fly out and fall."""
        brake = (e.part or "safety_brakes") if e.do == "clamp" else "safety_brakes"
        box = self.part_box(e.oid, brake, T, margin=False) if e.oid in self.groups else None
        if box is None:
            return []
        t = T - e.start - 0.25
        rng = np.random.default_rng(zlib.crc32(f"{e.oid}/brake/{e.scene}".encode()))
        lo, hi = box
        out = []
        fade = min(1.0, t / 0.3) * max(0.0, 1.0 - t / 2.0)  # the shower builds up and dies down
        for side in (lo[0], hi[0]):
            p0 = np.array([side, lo[1] + 0.1, (lo[2] + hi[2]) / 2])
            out += self._throw(p0, (0, 1.8, 0), (1.4, 0.6, 1.4), 0.6, 34, t, fade, rng, 0.012, (1.0, 0.78, 0.25))
        return out

    def _shower(self, e: Event, T: float, t: float, fade: float, rng) -> list:
        """Sparks with nowhere to go: a shower flies up out of the part and falls back (a grinder, lava bombs from a
        crater). Bigger things throw higher; a glowing part throws bits of its own colour."""
        box = self.part_box(e.oid, e.part, T, margin=False) if e.part else None
        lo, hi = box if box is not None else self.group_box(e.oid, T)
        kr = float(self.groups[e.oid][0].radius)
        vy = math.sqrt(2 * 9.8 * min(12.0, max(0.25, 0.45 * kr)))  # they climb to about half the object's size
        hot = [q for q in self.groups[e.oid][0].model.parts if e.part and q.name == e.part and q.emissive > 0.3]
        col = hex_rgb(e.params["color"]) if e.params.get("color") else (
            hex_rgb(hot[0].color) if hot else (1.0, 0.78, 0.25))  # fmt: skip
        p0 = np.array([(lo[0] + hi[0]) / 2, hi[1], (lo[2] + hi[2]) / 2])
        sd = (0.3 * vy, 0.2 * vy, 0.3 * vy)
        return self._throw(p0, (0, vy, 0), sd, 2.2 * vy / 9.8, 40, t, fade, rng, max(0.012, 0.01 * kr), col, 1.5)

    def _jets(self, e: Event, T: float, t: float, fade: float, rng) -> list:
        """Water jets from a spinning spray part (a dishwasher's spray arm, a lawn sprinkler): fans of drops shoot
        from along it and turn with it (a spray along a fixed pipe path never left the arm)."""
        inst = self.groups[e.oid][0]
        part = e.part or self._scene_part(e.scene, e.oid)
        ks = self.part_names(inst.model, part) if part else []
        p = inst.model.parts[ks[0]] if ks else None
        mos = [mo for mo in ((p.motion if isinstance(p.motion, list) else [p.motion]) if p and p.motion else [])
               if mo.get("type") == "spin"]  # fmt: skip
        if not mos:
            return []
        st = self.state(inst, T)
        m = (self.inst_matrix(inst, st) @ self.part_local(p, ks[0], st, T)[0]).astype(np.float64)
        pos = p.geo.pos.astype(np.float64)
        c = pos.mean(0)
        ax = np.linalg.svd(pos - c, full_matrices=False)[2][0]  # along the arm
        half = float(np.max(np.abs((pos - c) @ ax)))
        spin = m[:3, :3] @ np.array({"x": (1.0, 0, 0), "z": (0, 0, 1.0)}.get(mos[0].get("axis"), (0, 1.0, 0)))
        spin = spin / max(float(np.linalg.norm(spin)), 1e-9) * (1 if spin[1] >= 0 else -1)
        v = math.sqrt(2 * 9.8 * 2.0 * half * inst.scale)  # the jets reach about twice the arm's half length
        life, col = 1.3 * v / 9.8, hex_rgb(e.params["color"]) if e.params.get("color") else EFFECT_COLORS["water"]
        out = []
        for side in (-1, 1):
            for f in (0.5, 0.75, 1.0):
                a = (m @ np.append(c + ax * side * f * half, 1.0))[:3]
                rad = m[:3, :3] @ (ax * side)
                tang = np.cross(spin, rad)
                tang /= max(float(np.linalg.norm(tang)), 1e-9)
                v0 = v * (0.9 * spin + 0.3 * tang)  # up, leaning back as it pushes the arm round
                for k in range(7):
                    age = ((k + rng.random() * 0.5) / 7 + t / life) % 1.0 * life
                    q = a + v0 * age - np.array([0, 4.9 * age * age, 0])
                    vel = v0 - np.array([0, 9.8 * age, 0])
                    out.append(self._streak(q - vel * 0.04, q, max(0.003, 0.03 * half * inst.scale), col,
                                            0.8 * fade * (1 - age / life), 0.35))  # fmt: skip
        return [d for d in out if d is not None]

    def _throw(self, p0, v0, sd, life, n, t, fade, rng, r, col, emi: float = 2.0) -> list:
        """Bits thrown out of p0 (sparks, lava bombs): each flies on its own arc, falls (gravity) and cools."""
        out = []
        for _ in range(n):
            ph = rng.random()
            age = (ph * life + t) % life
            v = rng.normal(0, 1, 3) * np.asarray(sd) + np.asarray(v0, np.float64)
            p = p0 + v * age - np.array([0, 4.9 * age * age, 0])
            vel = v - np.array([0, 9.8 * age, 0])
            c = (col[0], max(0.0, col[1] - 0.24 * age / life), col[2])  # it cools: yellow, then orange, then red
            out.append(self._streak(p - vel * 0.035, p, r, c, 1.5 * fade * (1 - age / life), emi, True))
        return [d for d in out if d is not None]

    def puffs(self, i: int, T: float) -> list:
        """Smoke: soft see-through puffs that rise, grow and fade."""
        out = []
        for e in self.events:
            if e.do != "smoke" or not (e.start <= T < e.end) or abs(e.scene - i) > 1:
                continue
            t = T - e.start
            src = self.anchor(e.oid, "exhaust" if "exhaust" in self.groups[e.oid][0].model.anchors else "top", T)
            part = self._scene_part(e.scene, e.oid)
            kk = float(min(5.0, max(0.15, self.groups[e.oid][0].radius / 3.0)))  # a fridge's mist is small, a volcano's plume huge
            if part and "exhaust" not in self.groups[e.oid][0].model.anchors:  # mist from the opened door, steam
                box = self.part_box(e.oid, part, T, margin=False)  # from the valve: where the shot is
                if box is not None:
                    src = (box[0] + box[1]) / 2
                    kk = min(kk, max(0.03, 0.4 * float(np.linalg.norm(box[1] - box[0]))))  # steam fits a bowl
            color = hex_rgb(e.params["color"]) if e.params.get("color") else FLOW_COLORS["smoke"]
            rng = np.random.default_rng(zlib.crc32(f"{e.oid}/smoke/{e.scene}".encode()))
            end_k = min(1.0, max(0.0, (e.end - T) / 0.4)) if e.end != math.inf else 1.0
            for k in range(14):  # a rising column of soft puffs, each its own size, swirl and turn
                ph, big, turn, side = rng.random(), 0.75 + 0.5 * rng.random(), rng.random() * 6.28, rng.normal(0, 1, 2)
                h = (k / 14 + ph * 0.05 + t * 0.3) % 1.0
                if h > t * 0.3 + 0.02:
                    continue
                rise = 3.2 * (1 - (1 - h) ** 1.6)  # it rises fast, then slows as it spreads (it cools)
                curl = 0.3 * h * np.array([math.sin(6.28 * (0.6 * h + ph) + t), 0.0, math.cos(6.28 * (0.5 * h + ph))])
                drift = (np.array([0.9 * h + 0.12 * side[0] * h, rise, 0.12 * side[1] * h]) + curl) * kk
                sz = (0.22 + 0.85 * h**0.7) * kk * big
                m = np.eye(4, dtype=np.float32)
                m[:3, :3] = rot_matrix(0, math.degrees(turn + 0.6 * t), 0) @ np.diag([sz, sz * 0.82, sz * 1.05])
                m[:3, 3] = src + drift
                c = tuple(min(1.0, x * (1.0 + 0.15 * h)) for x in color)  # lighter as it thins out
                op = 0.55 * min(1.0, h / 0.08) * (1 - h) ** 1.2 * end_k
                out.append(Draw("__puff", m, c, 0.0, op, shadow=False, soft=True))
        return out

    def _ends(self, part) -> tuple:
        """(bottom y, top y, width at the bottom, width at the top, widest width) of a part (x + z extents)."""
        cache = self.__dict__.setdefault("_ends_cache", {})
        if id(part) not in cache:
            v = np.asarray(part.geo.pos, np.float64).reshape(-1, 3)
            lo, hi = v[:, 1].min(), v[:, 1].max()
            band = 0.15 * (hi - lo)

            def width(y0: float) -> float:
                q = v[np.abs(v[:, 1] - y0) <= band]
                return float(np.ptp(q[:, 0]) + np.ptp(q[:, 2])) if len(q) else 0.0

            cache[id(part)] = (float(lo), float(hi), width(lo), width(hi), float(np.ptp(v[:, 0]) + np.ptp(v[:, 2])))
        return cache[id(part)]

    def _flame_base(self, part) -> float:
        """The height of a flame's wide end (its base on the burner or nozzle; the tip is the narrow end)."""
        lo, hi, w_lo, w_hi, _ = self._ends(part)
        return lo if w_lo >= w_hi else hi

    def _curved(self, part) -> bool:
        """A liquid in a bag or a flask (narrow at the bottom): it fills under a flat level, it is not squashed."""
        _, _, w_lo, _, w = self._ends(part)
        return w_lo < 0.75 * w

    def _long_axis(self, model) -> int | None:
        """2 or 0: the model axis (z or x) a long casing runs along (a helicopter's body, a bus), None if compact."""
        cache = self.__dict__.setdefault("_long_cache", {})
        if id(model) not in cache:
            bs = [p.geo.bounds() for p in model.parts if p.shell and p.geo.tris]
            lo, hi = (np.min([b[0] for b in bs], 0), np.max([b[1] for b in bs], 0)) if bs else model.bounds()
            ext = hi - lo
            cache[id(model)] = 2 if ext[2] > 2 * ext[0] else 0 if ext[0] > 2 * ext[2] else None
        return cache[id(model)]

    def _long_cut(self, i: int, m0, la: int) -> np.ndarray:
        """The lengthwise cut's normal: the body's short side, on the side the shot's camera is (once per shot)."""
        a = np.array(m0[:3, 2 - la], np.float64)
        a[1] = 0.0
        a /= max(float(np.linalg.norm(a)), 1e-6)
        cache = self.__dict__.setdefault("_long_side", {})
        if i not in cache:
            eye, tgt, _, _ = self.camera(i, self.scenes[i]["dur"] * 0.5)
            cache[i] = 1.0 if float(np.dot(a, np.asarray(eye) - np.asarray(tgt))) >= 0 else -1.0
        return a * cache[i]

    def _sunk(self, tgt: str, name: str) -> bool:
        """A part open to the sky but walled in on two opposite sides by taller casing (a dam's lake between its
        hills, a river between its banks): seen from the side, only the walls show."""
        model = self.groups[tgt][0].model
        ks = self.part_names(model, name)
        if not ks or quality.inner_part(model, name):
            return False
        lo = np.min([model.parts[k].geo.bounds()[0] for k in ks], 0)
        hi = np.max([model.parts[k].geo.bounds()[1] for k in ks], 0)
        c = (lo + hi) / 2
        walls = [  # beside it and taller (an anvil cloud above a tower is not a wall)
            p.geo.bounds() for p in model.parts
            if p.shell and p.geo.tris and p.geo.bounds()[1][1] > hi[1] and p.geo.bounds()[0][1] < c[1]
        ]  # fmt: skip
        for ax, other in ((0, 2), (2, 0)):
            sides = {
                int(np.sign(((a + b) / 2)[ax] - c[ax]))
                for a, b in walls
                if a[other] <= c[other] <= b[other] and not a[ax] <= c[ax] <= b[ax]
            }
            if {-1, 1} <= sides:
                return True
        return False

    @staticmethod
    def _flat(model) -> bool:
        """A flat thing (a zipper on a table, a watch, a board): filmed from above, a cutaway lifts its lid."""
        lo, hi = model.bounds()
        return float(hi[1] - lo[1]) < 0.25 * float(max(hi[0] - lo[0], hi[2] - lo[2]))

    def _sea_cut(self, i: int, inst: Inst, T: float):
        """The middle of the filmed part when it is under the surface of THIS water, which its boat floats on (a
        keel, a rudder): the water is cut in section through it. None otherwise."""
        f, part = self._cams[i]["target"], self._cam_part(i)
        sea = getattr(self, "afloat", {}).get(f)
        if not part or sea is None or sea[0] != inst.oid:
            return None
        pb = self.part_box(f, part, T, margin=False)
        return None if pb is None or (pb[0][1] + pb[1][1]) / 2 > sea[1] else (pb[0] + pb[1]) / 2

    def _attached(self, model, name: str) -> set:
        """The filmed part and the outside parts that touch it (the food pipe through its ring muscle, the gut after
        the valve): a cutaway keeps them whole, so the part is seen in its place (cut, a loop fell apart in chunks)."""
        cache = self.__dict__.setdefault("_attached_cache", {})
        key = (id(model), name)
        if key not in cache:
            ks = set(self.part_names(model, name))
            boxes = [model.parts[k].geo.bounds() for k in ks]
            g = [0.02 * float(np.max(b - a)) for a, b in boxes]
            cache[key] = ks | {
                k
                for k in self._outer(model)
                if model.parts[k].kind != "liquid"  # (a lake beside the spillway is cut in section, not kept whole)
                and any(np.all(model.parts[k].geo.bounds()[0] <= b + e) and np.all(model.parts[k].geo.bounds()[1] >= a - e)
                       for (a, b), e in zip(boxes, g))
            }  # fmt: skip
        return cache[key]

    def _outer(self, model) -> set:
        """Parts on the OUTSIDE of an object's shells (a tree on the ground, a handle on the casing): a cutaway cuts
        them with the shells, or they float in front of the cut."""
        cache = self.__dict__.setdefault("_outer_cache", {})
        if id(model) not in cache:
            boxes = [p.geo.bounds() for p in model.parts if p.shell]

            def inside(lo, hi) -> bool:
                return any(np.all((lo + hi) / 2 >= a - 1e-6) and np.all((lo + hi) / 2 <= b + 1e-6) for a, b in boxes)

            def touches(lo, hi, liquid=False) -> bool:  # small and on a shell (trees, the vessels along a stomach): a wheel beside
                # the caliper, a booster bolted to the master cylinder stay whole
                return any(
                    np.all(lo <= b + 0.05 * (b - a)) and np.all(hi >= a - 0.05 * (b - a))
                    and (np.prod(hi - lo) < 0.5 * np.prod(b - a) or liquid)  # (a dam's lake is cut in section too)
                    for a, b in boxes
                )  # fmt: skip

            cache[id(model)] = {  # most pieces outside (six trees merged into one part, one by the cone's box corner)
                k
                for k, p in enumerate(model.parts)
                if boxes and not p.shell
                and 2 * sum(inside(lo, hi) for lo, hi in (p.boxes or [p.geo.bounds()])) < len(p.boxes or [0])
                and any(touches(lo, hi, p.kind == "liquid") for lo, hi in (p.boxes or [p.geo.bounds()]))
            }  # fmt: skip
        return cache[id(model)]

    def _blocking_parts(
        self, inst: Inst, st: dict, eye, tgt, any_part: bool = False, liquids: bool = False, T: float | None = None
    ) -> set:
        """Indexes of the shell parts (walls, posts, roofs) that are between the camera and the subject.
        With T, a moving part (a car riding up its shaft) is tested where it is at T, not at rest."""
        m = self.inst_matrix(inst, {**st, "vis": 1.0})
        try:
            inv = np.linalg.inv(m.astype(np.float64))
        except np.linalg.LinAlgError:
            return set()
        out = set()
        for k, part in enumerate(inst.model.parts):
            if not part.shell and not any_part:
                continue
            boxes = part.boxes or [part.geo.bounds()]
            if any_part and not part.shell and _works(part) and not (liquids and part.kind == "liquid"):
                if part.kind != "blade":
                    continue  # never hide a working part (pistons, gears, valves: what the viewer should see)
                boxes = [_sweep_box(part)]  # rotor blades sweep across the lens: in the way, they turn see-through
                pinv = inv
            else:
                pinv = inv
            if T is not None and part.motion and part.kind != "blade":
                pinv = np.linalg.inv((m @ self.part_local(part, k, st, T)[0]).astype(np.float64))
            e = (pinv @ np.append(np.asarray(eye, np.float64), 1.0))[:3]
            for tp in self._aim_points(tgt):
                t = (pinv @ np.append(tp, 1.0))[:3]
                if any(_seg_box(e, t, a, b) for a, b in boxes):
                    out.add(k)
                    break
        return out

    def _around_subject(self, inst: Inst, st: dict, i: int) -> bool:
        """The subject is in it or on it (a fish in its lake, a cup on its table): never left out."""
        from .decor import inst_box  # noqa: PLC0415

        lo, hi = inst_box(inst, st["pos"], st["yaw"], st["scale"])
        c = (np.asarray(self._cams[i]["lo"]) + self._cams[i]["hi"]) / 2
        return bool(np.all(c[[0, 2]] >= lo[[0, 2]] - 0.05) and np.all(c[[0, 2]] <= hi[[0, 2]] + 0.05))

    def _in_front_of_subject(self, inst: Inst, st: dict, eye, tgt, fov, i: int, big_only: bool = False) -> bool:
        """A prop that is nearer than the subject and overlaps it on screen. big_only: only one that fills a big
        part of the picture (a head in front of a ceiling fan steals the shot even when it hides nothing)."""
        if inst.asset in FLOORS:
            return False
        from .decor import inst_box  # noqa: PLC0415

        lo, hi = inst_box(inst, st["pos"], st["yaw"], st["scale"])
        slo, shi = self._cams[i]["lo"], self._cams[i]["hi"]
        e = np.asarray(eye, np.float64)
        if np.linalg.norm((lo + hi) / 2 - e) >= np.linalg.norm((slo + shi) / 2 - e) * (0.85 if big_only else 1.0):
            return False

        def rect(a, b):  # noqa: E306
            c = np.array([[x, y, z] for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])])
            p = project_points(eye, tgt, fov, self.size, c)
            return p[:, 0].min(), p[:, 0].max(), p[:, 1].min(), p[:, 1].max(), (p[:, 2] > 0).all()

        px0, px1, py0, py1, ok1 = rect(lo, hi)
        sx0, sx1, sy0, sy1, ok2 = rect(slo, shi)
        W, H = self.size
        if not ok1:  # nearer than the subject and partly behind the lens: it wraps around the camera
            return not big_only or float(np.linalg.norm(np.clip(e, lo, hi) - e)) < 0.6
        big = (min(px1, W) - max(px0, 0)) * (min(py1, H) - max(py0, 0)) > 0.12 * W * H  # a big blob up front
        if big_only:
            return bool(big)
        return bool(ok2 and (px0 < sx1 and px1 > sx0 and py0 < sy1 and py1 > sy0 or big))

    def _shell_parts_over_subject(
        self, inst: Inst, st: dict, eye, tgt, fov, i: int, any_size: bool = False, any_part: bool = False
    ) -> set:
        """Posts, walls and roof parts that are nearer than the subject and cover it on screen."""
        m = self.inst_matrix(inst, {**st, "vis": 1.0})
        slo, shi = self._cams[i]["lo"], self._cams[i]["hi"]
        e = np.asarray(eye, np.float64)
        ds = float(np.linalg.norm((slo + shi) / 2 - e))
        sc = np.array([[x, y, z] for x in (slo[0], shi[0]) for y in (slo[1], shi[1]) for z in (slo[2], shi[2])])
        sp = project_points(eye, tgt, fov, self.size, sc)
        if not (sp[:, 2] > 0).all():
            return set()
        sx0, sx1, sy0, sy1 = sp[:, 0].min(), sp[:, 0].max(), sp[:, 1].min(), sp[:, 1].max()
        out = set()
        for k, part in enumerate(inst.model.parts):
            if not part.shell and not any_part:
                continue
            for a, b in part.boxes or [part.geo.bounds()]:
                if sorted(np.asarray(b) - np.asarray(a))[1] > 0.5 and not any_size:
                    continue  # only thin posts and beams; walls and domes stay (no hollow tanks)
                c = np.array([[x, y, z, 1.0] for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])])
                w = (c @ m.T.astype(np.float64))[:, :3]
                if float(np.linalg.norm(w.mean(0) - e)) >= ds * 0.92:
                    continue
                p = project_points(eye, tgt, fov, self.size, w)
                if (
                    (p[:, 2] > 0).all()
                    and p[:, 0].min() < sx1
                    and p[:, 0].max() > sx0
                    and p[:, 1].min() < sy1
                    and p[:, 1].max() > sy0
                ):
                    out.add(k)
                    break
        return out

    def _aim_points(self, tgt) -> list:
        """The look-at point and the top corners of the subject: if any of them is hidden, the thing blocks."""
        i = getattr(self, "_aim_i", None)
        pts = [np.asarray(tgt, np.float64)]
        if i is not None:
            lo, hi = self._cams[i]["lo"], self._cams[i]["hi"]
            pts += [np.array([x, hi[1] * 0.8 + lo[1] * 0.2, z]) for x in (lo[0], hi[0]) for z in (lo[2], hi[2])]
        return pts

    def _blocks(self, inst: Inst, st: dict, eye, tgt) -> bool:
        """Does this object stand between the camera and what it looks at? (rays vs box)"""
        from .decor import inst_box  # noqa: PLC0415

        lo, hi = inst_box(inst, st["pos"], st["yaw"], st["scale"])
        return any(_seg_box(np.asarray(eye, np.float64), tp, lo, hi) for tp in self._aim_points(tgt))

    def _flow_path(self, e: Event, T: float):
        if e.params.get("path"):  # one of the machine's own paths (intake, exhaust, refrigerant loop…)
            own = self.path_world(e.oid, T, e.params["path"])
            if own is not None:
                return np.asarray(own)
        own = self.path_world(e.oid, T)
        if own is not None and not e.params.get("to"):
            return np.asarray(own)
        a = self.anchor(e.oid, "outlet" if "outlet" in self.groups[e.oid][0].model.anchors else "top", T)
        to = e.params.get("to")
        if isinstance(to, str) and to.split(".")[0] in self.groups:
            oid = to.split(".")[0]
            other = self.path_world(oid, T)
            if other is not None:
                return np.asarray(other)
            names = self.groups[oid][0].model.anchors
            b = self.anchor(oid, "inlet" if "inlet" in names else ("wire" if "wire" in names else "top"), T)
        elif isinstance(to, list):
            ax, az = self.area_xz.get(self.groups[e.oid][0].area, (0, 0))
            b = np.array([ax + to[0], 1.0, az + to[1]])
        else:
            b = a + np.array([0, 3.0, 0])
        mid = (a + b) / 2 + np.array([0, 0.25 * float(np.linalg.norm(b - a)), 0])
        return np.asarray([a + (mid - a) * k / 6 for k in range(6)] + [mid + (b - mid) * k / 6 for k in range(7)])

    # ------------------------------------------------------------------ labels
    def labels(self, i: int, T: float, eye, tgt, fov, label_tex) -> list:
        """Part labels: each follows its part, inside the safe area (12 % from every edge, under the keyword band,
        over the captions). A label hands over to the next one named later in the shot (the part being talked
        about now) and is left out while its part is out of the picture (never pinned on the wrong thing)."""
        sc = self.scenes[i]
        t = T - sc["start"]
        W, H = self.size
        out = []
        starts = [self.at_time(i, lb.get("at"), 0.15) for lb in sc["plan"]["labels"]]
        floor = H - label_floor(W, H)
        for n, lb in enumerate(sc["plan"]["labels"]):
            t0 = starts[n]
            if t < t0 or lb["target"] not in self.groups:
                continue
            later = [s2 for s2 in starts if s2 > t0 + 0.3]  # labels said together stay together
            t_end = min(later) + 0.05 if later else sc["dur"]  # gone as the next pops in (no two on one spot)
            p = self.label_point(i, lb, T)
            x, y, w = project_points(eye, tgt, fov, self.size, [p])[0]
            if w <= 0.1 or t > t_end or not (0.06 * W <= x <= 0.94 * W and 0.1 * H <= y <= floor + 0.05 * H):
                continue  # its part is out of the picture (or under the captions): a moved label would lie
            text = lb["text"]
            if lb.get("count"):
                a, b = lb["count"]
                v = a + (b - a) * ease_out(min(1.0, (t - t0) / max(0.8, sc["dur"] - t0 - 0.4)))
                num = f"{int(round(v)):,}"
                text = text.replace("{n}", num) if "{n}" in text else f"{num} {text}"
            img, key = label_tex(text, lb["kind"])
            k = min(1.0, (t - t0) / 0.22)
            out_fade = min(1.0, (min(sc["dur"], t_end) - t) / 0.2)
            out.append(Label(key, img, float(x), float(y), scale=pop(k) * 0.98 + 0.02, alpha=min(k * 1.5, out_fade)))
        out.sort(key=lambda lb: lb.y)  # push overlapping labels apart
        for a in range(1, len(out)):
            for b in range(a):
                la, lb2 = out[a], out[b]
                if (
                    abs(la.x - lb2.x) < (la.image.shape[1] + lb2.image.shape[1]) / 2
                    and abs(la.y - lb2.y) < la.image.shape[0] * 1.05
                ):
                    la.y = lb2.y + la.image.shape[0] * 1.08
        cards = self.overlays(i, T, label_tex)
        boxes = [
            (
                c.x - c.image.shape[1] * c.scale / 2,
                c.y - c.image.shape[0] * c.scale / 2,
                c.x + c.image.shape[1] * c.scale / 2,
                c.y + c.image.shape[0] * c.scale / 2,
            )
            for c in cards
            if c.alpha > 0.01
        ]
        top = max(LABEL_MARGIN * H, zone(self.size, "keyword")[1] + 0.01 * H)
        for lb in out:  # never cut off: shrink a too-wide label, keep it inside the safe area
            w, h = lb.image.shape[1], lb.image.shape[0]
            fit = min(1.0, (W * (1 - 2 * LABEL_MARGIN)) / max(w, 1))
            lb.scale *= fit
            half = w * lb.scale / 2
            lb.x = min(max(lb.x, half + LABEL_MARGIN * W), W - half - LABEL_MARGIN * W)
            lb.y = min(max(lb.y, h * lb.scale + top), H - label_floor(W, H))  # above the captions + buttons
            for x0, y0, x1, y1 in boxes:  # never hidden under a card (counter, timer, map, stat card)
                if lb.x + half > x0 and lb.x - half < x1 and lb.y > y0 and lb.y - h * lb.scale < y1:
                    lb.y = y1 + h * lb.scale + 0.01 * H if y1 < H / 2 else y0 - 0.01 * H
        return out + cards

    def card_spans(self) -> dict:
        """{scene index: (t0, t1)} when a full card (stat/date card, the A or B question) owns the caption band."""
        out = {}
        for i, sc in enumerate(self.scenes):
            if sc["plan"].get("stat"):
                out[i] = self.stat_span(i)
        last = len(self.scenes) - 1
        if self.plan.get("choice") and last >= 0:  # the A or B question follows a stat card in the same shot
            out[last] = (out.get(last, (self.choice_start(),))[0], self.scenes[last]["end"])
        return out

    def stat_span(self, i: int) -> tuple[float, float]:
        """(t0, t1) of a shot's stat or date card."""
        sc = self.scenes[i]
        return sc["start"] + 0.35, min(sc["end"], sc["start"] + 0.35 + CARD_SECONDS)

    def choice_start(self) -> float:
        """When the A or B question comes in: 35 % into the last shot, after its stat card."""
        sc = self.scenes[-1]
        t = sc["start"] + sc["dur"] * 0.35
        return max(t, self.stat_span(len(self.scenes) - 1)[1]) if sc["plan"].get("stat") else t

    def choice_k(self, i: int, T: float) -> float:
        """0 → 1 as the A or B question comes in (the counters, timer and map make room)."""
        if not self.plan.get("choice") or i != len(self.scenes) - 1:
            return 0.0
        return min(1.0, max(0.0, (T - self.choice_start()) / 0.4))

    def card_at(self, ev) -> bool:
        """Does a full card cover most of this caption event (start, end, …), or come in while it is still up? Then
        the caption hides (never a caption under a card fading in)."""
        mid = (ev[0] + ev[1]) / 2
        return any(a <= mid <= b or ev[0] < a < ev[1] - 0.1 for a, b in self.card_spans().values())

    def overlays(self, i: int, T: float, label_tex) -> list:
        """Documentary cards: a stat card at the bottom (700 M / UNDERGROUND, DAY 17) and a small map with a
        location marker at the top, both sliding in and out."""
        sc = self.scenes[i]
        p = sc["plan"]
        t = T - sc["start"]
        W, H = self.size
        out = []
        if not hasattr(label_tex, "stat_card"):
            return out
        out += self.hud_labels(i, T, label_tex)
        k_in = min(1.0, max(0.0, (t - 0.35) / 0.35))
        k_out = min(1.0, max(0.0, (sc["dur"] - t) / 0.3))
        a = ease(k_in) * k_out * (1.0 - self.choice_k(i, T))
        if p.get("stat"):  # a stat or date card has the caption band for a few seconds (the captions hide)
            t0, t1 = self.stat_span(i)
            a_st = ease(min(1.0, max(0.0, (T - t0) / 0.35))) * min(1.0, max(0.0, (t1 - T) / 0.3))
            if a_st > 0.01:
                img, key = label_tex.stat_card(p["stat"].get("big", ""), p["stat"].get("small", ""))
                lo, hi = zone(self.size, "subtitle")[0], zone(self.size, "buttons")[0] - 0.01 * H  # never on buttons
                fit = min(1.0, (hi - lo) / img.shape[0], W * 0.84 / img.shape[1])
                y = (lo + hi) / 2 - (1 - ease(min(1.0, (T - t0) / 0.35))) * H * 0.03
                out.append(Label(key, img, W / 2, float(y), scale=fit, alpha=a_st, anchor="center"))
        if a > 0.01 and p.get("map"):
            pulse = 0.5 + 0.5 * math.sin(t * 5.0)
            img, key = label_tex.map_inset(
                p["map"].get("lat", 0.0),
                p["map"].get("lon", 0.0),
                p["map"].get("place", ""),
                p["map"].get("region", ""),
                round(pulse * 4) / 4,
            )
            hud = zone(self.size, "hud")
            right = [c.y + c.image.shape[0] / 2 for c in out if c.x > W / 2 and c.y < hud[1]]  # under the timer
            y = max(right, default=hud[0]) + 0.01 * H + img.shape[0] / 2 + (1 - ease(k_in)) * H * 0.02  # slides up
            out.append(Label(key, img, W - img.shape[1] / 2 - W * 0.05, float(y), scale=1.0, alpha=a, anchor="center"))
        return out


def hud_text(value: float, unit: str, decimals: int = 1) -> str:
    """9.8 m/s · 1,250 km/h · $4,000 (money units go in front). decimals = 0 when the plan's values are whole."""
    num = f"{value:,.0f}" if abs(value) >= 100 or not decimals else f"{value:.{decimals}f}"
    return f"{unit}{num}" if unit in ("$", "€", "£") else f"{num} {unit}".strip()


def _hud_labels(self, i: int, T: float, label_tex) -> list:
    """The viral overlays a plan asks for, each in its own band (captions.ZONES): live counters (`hud`, one value
    per shot, counting while the shot's machine works) top left of the HUD band, a countdown timer (`countdown`)
    top right with the map under it, and an A or B question (`choice`) in the last shot: the question in the HUD
    band, A and B where the captions were (they hide), never over the app buttons."""
    W, H = self.size
    top, hud_lo = zone(self.size, "hud")
    sc = self.scenes[i]
    t = T - sc["start"]
    out = []
    ch = self.plan.get("choice")
    k_ch = self.choice_k(i, T)
    fade = 1.0 - k_ch  # counters make room for the question
    work = [e.start - sc["start"] for e in self.events if e.scene == i and e.do not in STAGING]
    t0 = min(work, default=0.2)  # the numbers move when the machine does (the heat, the speed, the drop)
    dts = [T - th for th in self.hits if 0.0 <= T - th < 1.5]
    react = math.exp(-2.5 * min(dts)) if dts else 0.0  # a big moment: the counters flash red and pop
    y = top
    for h in self.plan.get("hud") or []:
        vals = h["values"]
        now = vals[i] if i < len(vals) else None
        if now is None or fade < 0.01:
            continue
        prev = next((v for v in reversed(vals[:i]) if v is not None), now)
        u = smoother(min(1.0, max(0.0, (t - t0) / max(0.6 * (sc["dur"] - t0), 0.3))))
        dec = int(any(v % 1 for v in vals if v is not None))  # 20 → 74 °C counts in whole degrees
        kind = "alarm" if react > 0.3 else h["kind"]
        img, key = label_tex.hud_card(h["label"], hud_text(prev + (now - prev) * u, h["unit"], dec), kind)
        sc_ = min(1.0, 0.42 * W / img.shape[1]) * (1.0 + 0.18 * react)  # the left half: the timer + map are right
        x = W * 0.05 + img.shape[1] * sc_ / 2
        out.append(Label(key, img, x, y + img.shape[0] / 2, scale=sc_, alpha=fade, anchor="center"))
        y += img.shape[0] * 1.12
    cd = self.plan.get("countdown")
    t0 = self.scenes[min(cd["scene"] - 1, len(self.scenes) - 1)]["start"] if cd else 0.0
    if cd and T >= t0 and fade > 0.01:
        left = max(0.0, cd["seconds"] - (T - t0))
        img, key = label_tex.timer_card(f"{int(left) // 60:02d}:{int(left) % 60:02d}", left <= 10)
        a = min(1.0, (T - t0) / 0.3) * fade
        out.append(Label(key, img, W * 0.95 - img.shape[1] / 2, top + img.shape[0] / 2, alpha=a, anchor="center"))
    if k_ch > 0.0:
        words = ch["question"].upper().split()
        cut = (len(words) + 1) // 2 if len(words) > 5 else len(words)  # a long question on two lines
        rows = [" ".join(words[:cut]), " ".join(words[cut:])]
        q, kq = label_tex.panel([(r, 0.05, (255, 255, 255)) for r in rows if r])
        s = min(1.0, W * 0.9 / q.shape[1], (hud_lo - top) / q.shape[0])
        out.append(Label(kq, q, W / 2, top + q.shape[0] * s / 2, scale=s, alpha=k_ch, anchor="center"))
        ab = [
            label_tex.panel([(letter, 0.08, col), (text.upper(), 0.038, (255, 255, 255))], accent=col)
            for letter, text, col in (("A", ch["a"], (90, 200, 255)), ("B", ch["b"], (255, 120, 90)))
        ]
        c, kc = label_tex.panel([("COMMENT A OR B", 0.032, (255, 214, 10))])
        lo, hi = zone(self.size, "subtitle")[0], zone(self.size, "buttons")[0] - 0.01 * H  # the caption band
        h_ab, gap = max(img.shape[0] for img, _ in ab), 0.01 * H
        if W > H:  # a wide frame: one row, A · COMMENT A OR B · B (the band is low, the frame is wide)
            s = min(1.0, (hi - lo) / h_ab, *(W * 0.25 / img.shape[1] for img, _ in ab))
            ys, xs = ((lo + hi) / 2,) * 3, (W * 0.2, W * 0.8, W / 2)
        else:  # tall: A and B side by side, the comment line under them
            s = min(1.0, (hi - lo - gap) / (h_ab + c.shape[0]), *(W * 0.4 / img.shape[1] for img, _ in ab))
            ys, xs = (lo + h_ab * s / 2, lo + h_ab * s / 2, hi - c.shape[0] * s / 2), (W * 0.28, W * 0.72, W / 2)
        for (img, key), x, y in zip([*ab, (c, kc)], xs, ys):
            out.append(Label(key, img, x, y, scale=s, alpha=k_ch, anchor="center"))
    return out


World.hud_labels = _hud_labels
STAGING = {"cutaway", "xray", "show_part", "hide_part", "open", "close", "appear", "disappear", "light_off",
           "count_up"}  # fmt: skip  # how a shot shows the machine, not the machine working

PEOPLE_ASSETS = ("person", "people", "worker", "child")
WORKS = {"spin", "slide", "rod", "valve", "swing", "pulse", "chamber", "level", "stretch"}


def _rolls(part) -> bool:
    """A wheel and what turns with it (tyre, rim, hub, spokes): it stays on the road when the body leans."""
    return part.kind == "wheel" or any(
        w.rstrip("s") in ("wheel", "tire", "tyre", "rim", "hub", "spoke") for w in part.name.split("_")
    )


def _opens(part) -> bool:
    mos = part.motion if isinstance(part.motion, list) else [part.motion] if part.motion else []
    return any(m.get("type") == "open" or m.get("drive") == "open" for m in mos)


def _sweep_box(part) -> tuple:
    """The box a spinning rotor sweeps through (all its turns): a disc around its pivot, as thick as the blades."""
    lo, hi = (np.asarray(v, np.float64) for v in part.geo.bounds())
    mos = part.motion if isinstance(part.motion, list) else [part.motion] if part.motion else []
    pv = np.asarray(next((m["pivot"] for m in mos if m.get("pivot")), part.pivot), np.float64)
    ax = "xyz".index(part.axis) if part.axis in ("x", "y", "z") else 1
    others = [i for i in range(3) if i != ax]
    r = float(np.max(np.linalg.norm((np.asarray(part.geo.pos, np.float64) - pv)[:, others], axis=1)))
    a, b = pv - r, pv + r
    a[ax], b[ax] = lo[ax], hi[ax]
    return a, b


def _works(part) -> bool:
    mos = part.motion if isinstance(part.motion, list) else [part.motion] if part.motion else []
    return any(m.get("type") in WORKS for m in mos) or part.kind in ("blade", "piston", "rocker", "liquid")


def _along(path: np.ndarray, lengths: np.ndarray, s: float) -> np.ndarray:
    for k, ln in enumerate(lengths):
        if s <= ln or k == len(lengths) - 1:
            u = s / ln if ln > 0 else 0
            return path[k] + (path[k + 1] - path[k]) * min(1.0, u)
        s -= ln
    return path[-1]


def area_layout(plan: dict) -> dict:
    """Where every area goes (x, z), without building the whole world."""
    w = World.__new__(World)
    w.plan, w.models = plan, {}
    w._areas()
    return {k: (round(float(x), 2), round(float(z), 2)) for k, (x, z) in w.area_xz.items()}


def freeze_layout(plan: dict) -> dict:
    """Write the area positions into the plan, so a later fix (a bigger tank) doesn't move every other area."""
    pos = area_layout(plan)
    for a in plan["areas"]:
        if "x" not in a and a["id"] in pos:
            a["x"], a["z"] = pos[a["id"]]
    return plan


def _seg_hits(a, b, tris: np.ndarray, t0: float = 0.02, t1: float = 0.94) -> bool:
    """Does the segment a→b (between 2 % and 94 % of the way) pass through any of the triangles (n, 3, 3)?"""
    t = _hit_t(a, b, tris)
    return bool(np.any((t > t0) & (t < t1)))


def _hit_t(a, b, tris: np.ndarray) -> np.ndarray:
    """Where the line a→b crosses each triangle (n, 3, 3), as a share of the way a→b (nan: it misses)."""
    d = np.asarray(b, np.float64) - np.asarray(a, np.float64)
    v0, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    pv = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, pv)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    tv = np.asarray(a, np.float64) - v0
    u = np.einsum("ij,ij->i", tv, pv) * inv
    qv = np.cross(tv, e1)
    v = (qv @ d) * inv
    t = np.einsum("ij,ij->i", e2, qv) * inv
    return np.where(ok & (u >= 0) & (v >= 0) & (u + v <= 1), t, np.nan)


def _seg_box(a, b, lo, hi, t0: float = 0.02, t1: float = 0.94) -> bool:
    """Does the segment a→b (between 2 % and 94 % of the way) pass through the box?"""
    d = np.asarray(b, np.float64) - np.asarray(a, np.float64)
    tmin, tmax = t0, t1
    for k in range(3):
        if abs(d[k]) < 1e-9:
            if a[k] < lo[k] or a[k] > hi[k]:
                return False
            continue
        u, v = (lo[k] - a[k]) / d[k], (hi[k] - a[k]) / d[k]
        tmin, tmax = max(tmin, min(u, v)), min(tmax, max(u, v))
        if tmin > tmax:
            return False
    return True
