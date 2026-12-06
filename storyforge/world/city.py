"""A whole city district around the main object (Part 15): an area with `"setting": "city"`.

What you get (all seeded, so the same plan always gives the same city):
* a grid of at least 5 x 5 blocks (`"blocks"`: 5-11, default 7) with roads, raised sidewalks, dashed lane markings,
  zebra crossings at every corner, traffic lights, street lights, signs, hydrants, benches, bins and trees;
* mixed buildings (glass towers, offices, apartments, low shops), taller towards the middle, every one with windows
  (drawn by the shader: no extra triangles), some with rooftop boxes and tanks;
* parked cars along the curbs, cars driving in the lanes, people walking on the sidewalks (pure functions of time);
* two skyline rings behind the district that melt into the fog;
* day, sunset or night (`"time"` on the area or the plan): at night the sky is dark, windows are lit (a fixed hash:
  the same windows every frame), street lamps glow and light the street, cars have head and tail lights.

The main object stands on a paved plaza in the middle block. It is NEVER blocked: for every shot the buildings and
props between the camera and the subject are found once (camera samples over the shot) and sink smoothly into the
ground during the flight into that shot (and rise again after). Speed: every kind of thing is ONE instanced draw
(one mesh, many copies); small things are only drawn near the camera (they shrink away before the cut-off, no pop)
and the skyline casts no shadows. Without any downloaded model the props are our own procedural objects.
"""

from __future__ import annotations

import math
import zlib

import numpy as np

from . import mesh as M

TIMES = ("day", "sunset", "night")
STREET = 14.0  # road width (m): parking lane + driving lane each way
CURB = 0.15  # sidewalk height
SIDEWALK = 4.0
FLOOR_H = 3.3
CAR_ASSETS = ("taxi", "hatchback", "station_wagon", "police_car", "car")
CAR_COLORS = ["#c0392b", "#2f6fb5", "#f2f2ee", "#2b2f36", "#8e9aa6", "#d9a521", "#3f8f5a", "#7a3e8c", "#e67e22"]
FACADES = {  # building class: (colours, window spacing m, floor height m, lit share at night)
    "tower": (["#7f9bb3", "#5f7f9c", "#8aa5b8", "#6d8796"], 1.9, 3.6, 0.55),
    "office": (["#b8bfc6", "#9aa4ad", "#c9c3b6", "#a7b3bd"], 2.6, 3.5, 0.5),
    "apartment": (["#c98f6a", "#b8775a", "#d8c3a0", "#a9876b", "#cfb59a"], 3.1, 3.0, 0.62),
    "shop": (["#e3d6c0", "#c7d3d8", "#d9b99b", "#b9c9b4"], 2.8, 3.8, 0.7),
}
SINK = 0.6  # seconds a blocking building takes to sink (or rise)


def _rng(*parts):
    return np.random.default_rng(zlib.crc32("/".join(map(str, parts)).encode()))


def smooth(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def half_size(blocks: int, block: float) -> float:
    """Half the width of a district (m), streets included."""
    return (blocks * block + (blocks + 1) * STREET) / 2


def options(area: dict, plan: dict) -> dict:
    n = int(area.get("blocks") or 7)
    n = max(5, min(11, n + (1 - n % 2)))  # odd: the plaza is the middle block
    t = str(area.get("time") or plan.get("time") or "day").lower()
    t = {
        "evening": "sunset",
        "dusk": "sunset",
        "dawn": "sunset",
        "sunrise": "sunset",
        "dark": "night",
        "midnight": "night",
        "noon": "day",
        "morning": "day",
        "afternoon": "day",
    }.get(t, t)
    return {"blocks": n, "time": t if t in TIMES else "day", "seed": int(area.get("seed") or 1)}


def _mat(x, y, z, sx=1.0, sy=1.0, sz=1.0, yaw=0.0) -> np.ndarray:
    a = math.radians(yaw)
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4, dtype=np.float32)
    m[:3, :3] = np.array([[c * sx, 0, s * sz], [0, sy, 0], [-s * sx, 0, c * sz]], np.float32)
    m[:3, 3] = (x, y, z)
    return m


def by_look(m, paint: bool = False):
    """The same object with its parts merged by look (colour, glass, glow, material). The city draws every part of
    every kind of object as ONE instanced draw, so a 33-part stand-in car would cost 33 draws: merged it is ~12. Lamps
    stay apart (they glow at night). paint: the body's look (the colour of its biggest part) comes first, so the paint
    of each car or person goes on all its body panels."""

    def look(p):
        lamp = p.kind in ("lamp", "light", "beam")
        return str(p.color).lower(), round(float(p.opacity), 3), round(float(p.emissive), 3), p.material, lamp

    parts = [p for p in m.parts if p.geo.tris]
    body = max(parts, key=lambda p: p.geo.tris) if (paint and parts) else None
    groups: dict = {}
    if body is not None:
        groups[look(body)] = []  # the body's look first: every panel of the body colour gets the car's paint
    for p in parts:
        groups.setdefault(look(p), []).append(p)
    out = []
    for ps in groups.values():
        f = ps[0]
        geo = M.merge(*[q.geo for q in ps]) if len(ps) > 1 else f.geo
        out.append(
            M.Part(
                f.name,
                geo,
                f.color,
                f.emissive,
                f.opacity,
                False,
                kind=f.kind if f.kind in ("lamp", "light", "beam") else "",
                material=f.material,
            )
        )
    mm = M.Model(parts=out, anchors=dict(m.anchors))
    mm.body_first = body is not None
    return mm


def _rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[k : k + 2], 16) / 255.0 for k in (0, 2, 4))


class City:
    def __init__(self, world, area: dict):
        from .decor import inst_box  # noqa: PLC0415

        self.world, self.aid = world, area["id"]
        opt = options(area, world.plan)
        self.n, self.time, seed = opt["blocks"], opt["time"], opt["seed"]
        self.night = {"day": 0.0, "sunset": 0.4, "night": 1.0}[self.time]
        hero = [i for i in world.insts if i.area == self.aid and not i.oid.startswith("_env")]
        boxes = [inst_box(i) for i in hero] or [(np.array([-2.0, 0, -2]), np.array([2.0, 3, 2]))]
        lo, hi = np.min([b[0] for b in boxes], 0), np.max([b[1] for b in boxes], 0)
        self.hero_lo, self.hero_hi = lo, hi
        self.cx, self.cz = float(lo[0] + hi[0]) / 2, float(lo[2] + hi[2]) / 2
        self.block = max(40.0, float(max(hi[0] - lo[0], hi[2] - lo[2])) + 2 * SIDEWALK + 14.0)
        self.half = half_size(self.n, self.block)
        self.rng = _rng("city", self.aid, seed)
        self.boxes: dict[str, list] = {}  # class → [(building id, x, z, w, d, y0, h, rgb)]
        self.static: dict[str, list] = {}  # kind → [(matrix, rgb)] (sidewalks, markings, rooftop things)
        self.props: list = []  # (asset, x, y, z, yaw, size class, colour or None)
        self.bld_box: list = []  # building id → (lo, hi)
        self._hide: dict = {}
        self._models: dict = {}
        self._layout()
        self._skyline()
        self._traffic()

    # ------------------------------------------------------------------ layout
    def block_origin(self, bi: int, bj: int) -> tuple[float, float]:
        """Lower x/z corner of block (bi, bj) (0..n-1), sidewalk included."""
        x0 = self.cx - self.half + STREET + bi * (self.block + STREET)
        z0 = self.cz - self.half + STREET + bj * (self.block + STREET)
        return x0, z0

    def _add_box(self, cls: str, bid: int, x, z, w, d, y0, h, rgb) -> None:
        self.boxes.setdefault(cls, []).append((bid, float(x), float(z), float(w), float(d), float(y0), float(h), rgb))

    def _ground(self, hex_: str):
        """Paving colour: light concrete by day, darker at night (the street lamps make the bright pools)."""
        return tuple(float(v) * (1.0 - 0.5 * self.night) for v in _rgb(hex_))

    def _static(self, kind: str, m: np.ndarray, rgb) -> None:
        self.static.setdefault(kind, []).append((m, rgb))

    def _layout(self) -> None:
        n, B = self.n, self.block
        mid = n // 2
        for bi in range(n):
            for bj in range(n):
                x0, z0 = self.block_origin(bi, bj)
                if bi == mid and bj == mid:  # the plaza: paving at road level, the main object stands on it
                    self._static("pave", _mat(x0 + B / 2, 0.0, z0 + B / 2, B, 0.03, B), self._ground("#cfcac0"))
                    self._plaza(x0, z0)
                    continue
                self._static("walk", _mat(x0 + B / 2, 0.0, z0 + B / 2, B, CURB, B), self._ground("#b9b5ac"))
                self._lots(bi, bj, x0, z0)
                self._sidewalk_props(bi, bj, x0, z0)
        self._roads()

    def _plaza(self, x0, z0) -> None:
        B = self.block
        hw = float(max(self.hero_hi[0] - self.hero_lo[0], self.hero_hi[2] - self.hero_lo[2])) / 2 + 3.0
        for k in range(8):  # trees and benches around the edge, never near the main object
            a = 2 * math.pi * (k + 0.5) / 8
            r = min(B / 2 - 3.0, max(hw + 4.0, B * 0.38))
            x, z = self.cx + r * math.cos(a), self.cz + r * math.sin(a)
            self.props.append(("tree" if k % 2 == 0 else "bench", x, 0.03, z, math.degrees(-a) + 90, "small", None))
        for k in range(4):  # plaza lamps on the diagonals: at night the main object stands in warm pools of light
            a = 2 * math.pi * k / 4 + math.pi / 4
            r = min(B / 2 - 2.0, max(hw + 2.5, B * 0.3))
            x, z = self.cx + r * math.cos(a), self.cz + r * math.sin(a)
            self.props.append(("lamp_post", x, 0.03, z, math.degrees(-a) - 90, "small", None))

    def _lots(self, bi, bj, x0, z0) -> None:
        """Buildings on one block: 1 big, 2 or 4 lots; taller near the middle of the district."""
        B, rng = self.block, self.rng
        inner = B - 2 * SIDEWALK
        d_mid = math.hypot((bi - self.n // 2), (bj - self.n // 2)) / max(1.0, self.n / 2)
        split = rng.choice([1, 2, 4], p=[0.25, 0.35, 0.4])
        cells = (
            [(0, 0, 1, 1)]
            if split == 1
            else ([(0, 0, 0.5, 1), (0.5, 0, 0.5, 1)] if rng.random() < 0.5 else [(0, 0, 1, 0.5), (0, 0.5, 1, 0.5)])
            if split == 2
            else [(0, 0, 0.5, 0.5), (0.5, 0, 0.5, 0.5), (0, 0.5, 0.5, 0.5), (0.5, 0.5, 0.5, 0.5)]
        )
        for u, v, su, sv in cells:
            gap = 1.2
            w, d = inner * su - gap, inner * sv - gap
            x = x0 + SIDEWALK + inner * (u + su / 2)
            z = z0 + SIDEWALK + inner * (v + sv / 2)
            tall = 70.0 * math.exp(-((d_mid / 0.55) ** 2)) + 14.0
            h = float(tall * rng.uniform(0.55, 1.25))
            cls = "tower" if h > 45 else "office" if h > 26 else ("apartment" if rng.random() < 0.65 else "shop")
            if cls == "shop":
                h = float(rng.uniform(7.0, 11.0))
            h = max(FLOOR_H * 2, round(h / FLOOR_H) * FLOOR_H)
            cols, _, _, _ = FACADES[cls]
            rgb = _rgb(cols[int(rng.integers(len(cols)))])
            bid = len(self.bld_box)
            fw, fd = w * float(rng.uniform(0.82, 1.0)), d * float(rng.uniform(0.82, 1.0))
            self._add_box(cls, bid, x, z, fw, fd, CURB, h, rgb)
            top = CURB + h
            if cls == "tower" and rng.random() < 0.7:  # a setback crown
                ch = h * float(rng.uniform(0.15, 0.3))
                self._add_box(cls, bid, x, z, fw * 0.68, fd * 0.68, top, ch, rgb)
                top += ch
            for _ in range(int(rng.integers(0, 3))):  # rooftop boxes and water tanks
                rx, rz = x + float(rng.uniform(-0.3, 0.3)) * fw, z + float(rng.uniform(-0.3, 0.3)) * fd
                s = float(rng.uniform(1.5, 3.5))
                self._add_box("roof", bid, rx, rz, s, s * float(rng.uniform(0.6, 1.2)), top, s * 0.6, _rgb("#8b9196"))
            self.bld_box.append((np.array([x - fw / 2, 0.0, z - fd / 2]), np.array([x + fw / 2, top, z + fd / 2])))

    def _sidewalk_props(self, bi, bj, x0, z0) -> None:
        """Street lights, trees, hydrants, benches, bins and signs along the block's four edges."""
        B, rng = self.block, self.rng
        edge = 1.0  # from the curb
        for side in range(4):
            for k, s in enumerate(np.arange(6.0, B - 5.0, 12.0)):
                # side 0: z0 edge (faces -z), 1: x0+B (faces +x), 2: z0+B (+z), 3: x0 (-x)
                if side == 0:
                    x, z, yaw = x0 + s, z0 + edge, 180.0
                elif side == 1:
                    x, z, yaw = x0 + B - edge, z0 + s, 90.0
                elif side == 2:
                    x, z, yaw = x0 + B - s, z0 + B - edge, 0.0
                else:
                    x, z, yaw = x0 + edge, z0 + B - s, -90.0
                kind = "lamp_post" if k % 2 == 0 else "tree"
                self.props.append(
                    (kind, x, CURB, z, yaw + 90.0 if kind == "lamp_post" else float(rng.uniform(0, 360)), "tall", None)
                )
                r = rng.random()
                if r < 0.10:
                    self.props.append(("fire_hydrant", x + 1.5, CURB, z + 1.5, yaw, "small", None))
                elif r < 0.2:
                    self.props.append(("bench", x + 2.5, CURB, z + 2.5, yaw, "small", None))
                elif r < 0.28:
                    self.props.append(
                        ("dumpster" if r < 0.23 else "trash_bag", x + 2.0, CURB, z + 2.0, yaw, "small", None)
                    )
                elif r < 0.4:
                    self.props.append(("trash_can", x + 1.6, CURB, z + 1.6, yaw, "small", None))
        for cx_, cz_ in ((x0, z0), (x0 + B, z0 + B)):  # traffic lights on two corners of each block
            self.props.append(
                (
                    "traffic_light",
                    cx_ + (1.2 if cx_ == x0 else -1.2),
                    CURB,
                    cz_ + (1.2 if cz_ == z0 else -1.2),
                    45.0 if cx_ == x0 else 225.0,
                    "tall",
                    None,
                )
            )
        for cx_, cz_ in ((x0 + B, z0), (x0, z0 + B)):  # street name signs on the other two corners
            self.props.append(
                (
                    "street_sign",
                    cx_ + (1.0 if cx_ == x0 else -1.0),
                    CURB,
                    cz_ + (1.0 if cz_ == z0 else -1.0),
                    135.0 if cx_ == x0 else -45.0,
                    "tall",
                    None,
                )
            )

    def _roads(self) -> None:
        """Lane markings and zebra crossings (the asphalt is the floor itself)."""
        n, B = self.n, self.block
        x_min, x_max = self.cx - self.half, self.cx + self.half
        z_min, z_max = self.cz - self.half, self.cz + self.half
        white, yellow = _rgb("#f1efe6"), _rgb("#e9c23a")
        for k in range(n + 1):  # road centres
            c = self.cx - self.half + STREET / 2 + k * (B + STREET)
            for t in np.arange(x_min + 3, x_max - 3, 6.0):
                if any(
                    abs(t - (self.cx - self.half + STREET / 2 + q * (B + STREET))) < STREET / 2 + 1
                    for q in range(n + 1)
                ):
                    continue  # no lines across the junctions
                self._static("marks", _mat(t, 0.0, c + (self.cz - self.cx), 3.0, 0.02, 0.18), yellow)
                self._static("marks", _mat(c, 0.0, t + (self.cz - self.cx), 0.18, 0.02, 3.0), yellow)
        for bi in range(n + 1):  # zebra crossings on every side of every junction
            for bj in range(n + 1):
                jx = self.cx - self.half + STREET / 2 + bi * (B + STREET)
                jz = self.cz - self.half + STREET / 2 + bj * (B + STREET)
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ox, oz = jx + dx * (STREET / 2 + 2.0), jz + dz * (STREET / 2 + 2.0)
                    if not (x_min < ox < x_max and z_min < oz < z_max):
                        continue
                    for s in np.arange(-STREET / 2 + 1.0, STREET / 2 - 0.5, 1.2):
                        if dx:
                            self._static("marks", _mat(ox, 0.0, oz + s, 3.0, 0.02, 0.6), white)
                        else:
                            self._static("marks", _mat(ox + s, 0.0, oz, 0.6, 0.02, 3.0), white)

    def _skyline(self) -> None:
        """Two rings of tall buildings behind the district: silhouettes that melt into the fog (no shadows)."""
        rng = _rng("skyline", self.aid)
        for ring, (r0, r1, hmin, hmax, count) in enumerate(
            ((self.half + 18, self.half + 75, 25, 95, 70), (self.half + 95, self.half + 190, 45, 150, 90))
        ):
            for k in range(count):
                a = 2 * math.pi * (k + float(rng.uniform(0, 0.8))) / count
                r = float(rng.uniform(r0, r1))
                w = float(rng.uniform(14, 30))
                h = float(rng.uniform(hmin, hmax))
                cols = FACADES["tower" if h > 70 else "office"][0]
                self._add_box(
                    f"sky{ring}",
                    -1,
                    self.cx + r * math.cos(a),
                    self.cz + r * math.sin(a),
                    w,
                    w * float(rng.uniform(0.7, 1.3)),
                    0.0,
                    h,
                    _rgb(cols[int(rng.integers(len(cols)))]),
                )

    def _traffic(self) -> None:
        """Parked cars along the curbs and lanes of moving cars; people walking on the sidewalks."""
        rng = _rng("traffic", self.aid)
        n, B = self.n, self.block
        self.parked, self.lanes, self.walkers = [], [], []
        L = 2 * self.half
        for k in range(n + 1):
            c = -self.half + STREET / 2 + k * (B + STREET)
            for axis in ("x", "z"):
                for side in (-1, 1):
                    # parked: along the curb, not in front of the plaza or in the junctions
                    for t in np.arange(-self.half + STREET + 4, self.half - STREET - 4, 7.5):
                        if rng.random() < 0.35:
                            if self._in_junction(t) or (abs(t) < B / 2 + 4 and abs(c) < B / 2 + STREET):
                                continue
                            off = side * (STREET / 2 - 1.3)
                            col = CAR_COLORS[int(rng.integers(len(CAR_COLORS)))]
                            self.parked.append(
                                (
                                    axis,
                                    c + off,
                                    t,
                                    90.0 if axis == "x" else 0.0,
                                    CAR_ASSETS[int(rng.integers(len(CAR_ASSETS)))],
                                    col,
                                )
                            )
                    # moving: one lane each way, a few cars per road
                    for _q in range(int(rng.integers(2, 5))):
                        col = CAR_COLORS[int(rng.integers(len(CAR_COLORS)))]
                        self.lanes.append(
                            (
                                axis,
                                c + side * 2.6,
                                float(rng.uniform(0, L)),
                                side * float(rng.uniform(7, 11)),
                                CAR_ASSETS[int(rng.integers(len(CAR_ASSETS) - 1))],
                                col,
                            )
                        )
        for _ in range(int(n * n * 3)):  # people walking along the sidewalks
            axis = "x" if rng.random() < 0.5 else "z"
            road = int(rng.integers(0, n + 1))
            c = -self.half + STREET / 2 + road * (B + STREET) + (1 if rng.random() < 0.5 else -1) * (STREET / 2 + 2.2)
            self.walkers.append(
                (
                    axis,
                    c,
                    float(rng.uniform(0, L)),
                    float(rng.choice([-1, 1]) * rng.uniform(1.0, 1.5)),
                    CAR_COLORS[int(rng.integers(len(CAR_COLORS)))],
                )
            )

    def _in_junction(self, t: float) -> bool:
        k = (t + self.half - STREET / 2) / (self.block + STREET)
        return abs(k - round(k)) * (self.block + STREET) < STREET / 2 + 3.0

    # ------------------------------------------------------------------ models (library objects, instanced per part)
    def models(self) -> dict:
        """asset → (model key, Model): our own objects or the free CC0 ones when they are downloaded."""
        if not self._models:
            names = {p[0] for p in self.props} | {c[4] for c in self.parked} | {c[4] for c in self.lanes} | {"person"}
            for a in sorted(names):
                key, m = self.world._model(a, {})
                m = by_look(m, paint=a in CAR_ASSETS or a == "person")
                self._models[a] = ("look:" + key, m, self._front(m))
        return self._models

    @staticmethod
    def _front(m) -> float:
        """Yaw (deg) that turns the model's long side to face +z (procedural cars are built along x)."""
        lo, hi = m.bounds()
        return -90.0 if (hi[0] - lo[0]) > 1.3 * (hi[2] - lo[2]) else 0.0

    def upload(self, renderer) -> None:
        if hasattr(renderer, "drop_instances"):
            renderer.drop_instances("city:")  # another world's city (other colours, other layout) is forgotten
        box = M.box(1.0, 1.0, 1.0, base=True)
        renderer.upload("city:box", box)
        self.models()
        for _a, (key, m, _) in self._models.items():
            for k, p in enumerate(m.parts):
                renderer.upload(f"{key}:{k}", p.geo)

    # ------------------------------------------------------------------ hero never blocked
    def _blocking(self, segs: list) -> set:
        """Buildings (ids) and props (('p', index)) that a sight line from a camera to the subject passes through."""
        if not segs:
            return set()
        a = np.array([s[0] for s in segs], np.float64)
        b = np.array([s[1] for s in segs], np.float64)
        out = set()

        def hits(lo, hi) -> bool:
            d = b - a
            inv = 1.0 / np.where(np.abs(d) < 1e-9, 1e-9, d)
            t1, t2 = (lo - a) * inv, (hi - a) * inv
            tmin = np.max(np.minimum(t1, t2), axis=1)
            tmax = np.min(np.maximum(t1, t2), axis=1)
            return bool(np.any((tmax >= np.maximum(tmin, 0.0)) & (tmin <= 0.98)))

        for bid, (lo, hi) in enumerate(self.bld_box):
            if hits(lo - 0.5, hi + 0.5):
                out.add(bid)
        c = np.array([self.cx, 0.0, self.cz])
        for k, (asset, x, _y, z, *_r) in enumerate(self.props):
            if abs(x - c[0]) > 70 or abs(z - c[2]) > 70:
                continue
            r = 0.9 if asset not in ("tree", "lamp_post", "traffic_light") else 1.6
            if hits(np.array([x - r, 0.0, z - r]), np.array([x + r, 6.0, z + r])):
                out.add(("p", k))
        return out

    def hide_set(self, i: int | str) -> set:
        """What must get out of the way in shot i ('end' = the ending overview): found once from camera samples."""
        if i in self._hide:
            return self._hide[i]
        w = self.world
        segs = []
        if i == "end":
            n = len(w.scenes) - 1
            cams = [w._ending_camera(t) for t in np.linspace(0.0, 3.6, 7)]
            lo, hi = w.focus_box(n, w.scenes[n]["end"])
        else:
            sc = w.scenes[i]
            fl = w.flight(i)
            cams = [w.camera(i, t) for t in np.linspace(fl, sc["dur"], 7)]
            lo, hi = w.focus_box(i, sc["start"] + sc["dur"] / 2)
        lo, hi = np.asarray(lo, np.float64), np.asarray(hi, np.float64)
        mid = (lo + hi) / 2
        pts = [mid] + [
            mid + (np.array(c) - 0.5) * (hi - lo) * 0.7
            for c in ((0, 0, 0), (1, 0, 0), (0, 0, 1), (1, 0, 1), (0, 1, 0), (1, 1, 0), (0, 1, 1), (1, 1, 1))
        ]
        for cam in cams:
            eye = np.asarray(cam[0], np.float64)
            for p in pts:
                segs.append((eye, p))
        self._hide[i] = self._blocking(segs)
        return self._hide[i]

    def standing(self, i: int, T: float) -> tuple[dict, float]:
        """{building id or ('p', k): height factor 0-1} for the things that are (partly) sunk at time T."""
        w = self.world
        n = len(w.scenes) - 1
        sc = w.scenes[i]
        if i == n and w.ending == "overview" and T > sc["end"]:
            now, prev, t, fl = self.hide_set("end"), self.hide_set(n), T - sc["end"], 1.6
        else:
            now = self.hide_set(i)
            prev = self.hide_set(i - 1) if i > 0 else now
            t, fl = T - sc["start"], w.flight(i)
        out = {k: 0.0 for k in now & prev}
        if fl <= 0:
            out.update({k: 0.0 for k in now})
            return out, 0.0
        go = min(SINK, fl)
        for k in now - prev:  # sinks as the flight starts
            out[k] = 1.0 - smooth(t / go)
        for k in prev - now:  # rises as the flight ends
            out[k] = smooth((t - (fl - go)) / go)
        return out, fl

    # ------------------------------------------------------------------ one frame
    def add_draws(self, fr, i: int, T: float, world) -> None:
        from .gl import Draw  # noqa: PLC0415

        eye = np.asarray(fr.eye, np.float64)
        fwd = np.asarray(fr.target, np.float64) - eye
        fwd /= max(1e-9, float(np.linalg.norm(fwd)))
        sink, _ = self.standing(i, T)
        night = float(fr.night)
        cos_half = math.cos(math.radians(min(85.0, fr.fov * 0.95 + 18.0)))

        def in_view(p, r) -> bool:
            v = np.asarray(p, np.float64) - eye
            d = float(np.linalg.norm(v))
            return d < r + 4.0 or float(v @ fwd) > cos_half * d - r

        # buildings: one instanced draw per class (windows by the shader)
        for cls, rows in self.boxes.items():
            mats, cols = [], []
            for bid, x, z, w_, d_, y0, h, rgb in rows:
                f = sink.get(bid, 1.0) if bid >= 0 else 1.0
                if f <= 0.02:
                    continue
                if not in_view((x, y0 + h / 2, z), max(w_, d_, h) * 0.75):
                    continue
                mats.append(_mat(x, y0 * f, z, w_, h * f, d_))
                cols.append(rgb)
            if not mats:
                continue
            key = f"city:{cls}"
            fr.inst[key] = (np.array(mats), np.array(cols))
            spec = FACADES.get(cls if cls in FACADES else ("tower" if cls.startswith("sky") else "office"))
            win = None if cls == "roof" else (spec[1], spec[2], spec[3] * night, 0.0)
            fr.draws.append(
                Draw(
                    "city:box",
                    np.eye(4, dtype=np.float32),
                    (0.7, 0.7, 0.7),
                    0.0,
                    1.0,
                    None,
                    (0.3, 0.3, 0.3),
                    shadow=not cls.startswith("sky"),
                    shine=0.15 if cls == "tower" else 0.0,
                    instances=key,
                    windows=win,
                )
            )
        for kind, rows in self.static.items():  # pavement, sidewalks, lane markings (static: sent once)
            key = f"city:{kind}"
            if key not in fr.inst_static:
                fr.inst_static[key] = (np.array([r[0] for r in rows]), np.array([r[1] for r in rows]))
            fr.draws.append(
                Draw(
                    "city:box",
                    np.eye(4, dtype=np.float32),
                    (0.7, 0.7, 0.7),
                    0.0,
                    1.0,
                    None,
                    (0.3, 0.3, 0.3),
                    shadow=kind != "marks",
                    instances=key,
                )
            )
        # props, parked and moving cars, people: per library object, one instanced draw per part
        groups: dict = {}

        def add(asset, x, y, z, yaw, scale=1.0, col=None, reach=150.0):
            d = math.hypot(x - eye[0], z - eye[2])
            if d > reach:
                return
            s = scale * smooth((reach - d) / 15.0)  # shrinks away before the cut-off: no pop
            if s <= 0.02 or not in_view((x, y + 1.5, z), 4.0):
                return
            groups.setdefault(asset, []).append((_mat(x, y, z, s, s, s, yaw), col))

        for k, (asset, x, y, z, yaw, size, col) in enumerate(self.props):
            f = sink.get(("p", k), 1.0)
            if f > 0.02:
                add(asset, x, y, z, yaw, f, col, 150.0 if size == "tall" else 90.0)
        mods = self.models()
        for axis, c, t, yaw, asset, col in self.parked:
            x, z = (self.cx + t, self.cz + c) if axis == "x" else (self.cx + c, self.cz + t)
            add(asset, x, 0.0, z, yaw + mods[asset][2], 1.0, col, 140.0)
        heads = []
        L = 2 * self.half
        for axis, c, s0, v, asset, col in self.lanes:
            s = (s0 + v * T) % L - self.half
            x, z = (self.cx + s, self.cz + c) if axis == "x" else (self.cx + c, self.cz + s)
            if math.hypot(x - self.cx, z - self.cz) < self.block / 2:  # (never drive through the plaza)
                continue
            yaw = (90.0 if v > 0 else -90.0) if axis == "x" else (0.0 if v > 0 else 180.0)
            add(asset, x, 0.0, z, yaw + mods[asset][2], 1.0, col, 160.0)
            if night > 0.2:
                heads.append((x, z, yaw))
        for axis, c, s0, v, col in self.walkers:
            s = (s0 + v * T) % L - self.half
            x, z = (self.cx + s, self.cz + c) if axis == "x" else (self.cx + c, self.cz + s)
            bob = 0.03 * abs(math.sin(T * 6.0 + s0))
            yaw = (90.0 if v > 0 else -90.0) if axis == "x" else (0.0 if v > 0 else 180.0)
            add("person", x, CURB + bob, z, yaw, 1.0, col, 70.0)
        for asset, rows in groups.items():
            key, m, _ = mods[asset]
            mats = np.array([r[0] for r in rows])
            body = (
                0
                if getattr(m, "body_first", False)
                else max(range(len(m.parts)), key=lambda k: m.parts[k].geo.tris)
                if m.parts
                else 0
            )
            for k, p in enumerate(m.parts):
                if not p.geo.tris:
                    continue
                base = _rgb(p.color) if p.color.startswith("#") else (0.7, 0.7, 0.7)
                paint = asset in CAR_ASSETS and k == body or (asset == "person" and k == body)
                cols = np.array([_rgb(r[1]) if (paint and r[1]) else base for r in rows])
                ikey = f"city:{key}:{k}"
                fr.inst[ikey] = (mats, cols)
                lamp = p.kind in ("lamp", "light", "beam")
                emi = p.emissive + (1.2 * night if lamp else 0.0)
                fr.draws.append(
                    Draw(
                        f"{key}:{k}",
                        np.eye(4, dtype=np.float32),
                        base,
                        emi,
                        1.0,
                        None,
                        (0.3, 0.3, 0.3),
                        shadow=asset != "person",
                        instances=ikey,
                    )
                )
        if heads:  # head and tail lights at night
            hm, hc = [], []
            for x, z, yaw in heads:
                a = math.radians(yaw)
                fx, fz = math.sin(a), math.cos(a)
                for side in (-0.6, 0.6):
                    px, pz = side * fz, -side * fx
                    hm.append(_mat(x + fx * 2.25 + px, 0.62, z + fz * 2.25 + pz, 0.32, 0.14, 0.08, yaw))
                    hc.append((1.0, 0.95, 0.8))
                    hm.append(_mat(x - fx * 2.25 + px, 0.75, z - fz * 2.25 + pz, 0.3, 0.12, 0.08, yaw))
                    hc.append((0.95, 0.12, 0.1))
            fr.inst["city:carlights"] = (np.array(hm), np.array(hc))
            fr.draws.append(
                Draw(
                    "city:box",
                    np.eye(4, dtype=np.float32),
                    (1.0, 1.0, 1.0),
                    1.6 * night,
                    1.0,
                    None,
                    (0.3, 0.3, 0.3),
                    shadow=False,
                    instances="city:carlights",
                )
            )

    def lights(self, c, T: float) -> list:
        """At night: the street lamps nearest to what we look at light the street (warm pools, max 4)."""
        if self.night < 0.3:
            return []
        c = np.asarray(c, np.float64)
        found = []
        for asset, x, y, z, *_r in self.props:
            if asset != "lamp_post":
                continue
            d = math.hypot(x - c[0], z - c[2])
            if d < 60:
                found.append((d, (x, y + 4.4, z), (1.0, 0.78, 0.5), 11.0))
        found.sort(key=lambda f: f[0])
        return [(p, col, r) for _, p, col, r in found[:4]]
