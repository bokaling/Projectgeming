"""Object builder: objects the library doesn't have are low poly RECIPES (basic parts with sizes, colours,
positions, ports and moving parts), checked and turned into models.

* Built-in recipes live in storyforge/world/recipes/*.json (Claude designs new ones with the `design-object`
  skill); recipes in work/library/objects/ are loaded too.
* A plan object the library doesn't know is built from the mechanism kit when the kind of machine is known;
  otherwise the closest existing object is used.
"""

from __future__ import annotations

import json
import math
import re
import zlib
from pathlib import Path

import numpy as np

from . import mesh as M
from . import motion as motion_mod
from .mesh import Model

SHAPES = {
    "box",
    "cylinder",
    "cone",
    "sphere",
    "capsule",
    "torus",
    "tube",
    "wedge",
    "extrude",
    "lathe",
    "dome",
    "gear",
    "spring",
    "blades",
    "taper",
    "puffs",
}
KINDS = {"", "blade", "wheel", "piston", "rocker", "flame", "liquid", "light", "lamp", "load", "heater", "puff"}
MATERIALS = {"metal", "paint", "plastic", "glass", "rubber", "ceramic", "water", "facade"}
RECIPES_DIR = Path(__file__).parent / "recipes"
_loaded: set = set()
_BUILTIN: dict = {}  # {"on": True} while the built-in recipes load: their CAD meshes are kept in the repo


def _num(v, default, lo, hi) -> float:
    try:
        x = float(v)
        return default if x != x else max(lo, min(hi, x))
    except (TypeError, ValueError):
        return default


def _vec(v, n=3, default=0.0, lo=-80.0, hi=80.0) -> list[float]:
    v = list(v) if isinstance(v, (list, tuple)) else []
    return [_num(v[k] if k < len(v) else default, default, lo, hi) for k in range(n)]


def _color(c) -> str:
    c = str(c or "")
    if re.fullmatch(r"#[0-9a-fA-F]{6}", c):
        return c
    return assets.C.get(c, "#9aa3ab")


def model_from_recipe(recipe: dict) -> Model:
    """Build a model from a recipe (raises ValueError if it can't be a sensible object)."""
    parts = recipe.get("parts") if isinstance(recipe, dict) else None
    if not isinstance(parts, list) or not parts:
        raise ValueError("a recipe needs a list of parts")
    from . import kit as kit_mod  # noqa: PLC0415

    m = Model()
    flat, kit_paths, kit_ports = [], {}, {}
    dropped = [f"only the first 100 of {len(parts)} parts are used"] if len(parts) > 100 else []
    for p in parts[:100]:  # mechanism kit pieces ({"kit": "turbine", …}) become their own named parts
        if isinstance(p, dict) and p.get("kit"):
            kp, kpaths, kports = kit_mod.expand(p)
            flat += kp
            kit_paths.update(kpaths)
            for k, v in kports.items():
                kit_ports.setdefault(k, v)  # plain "inlet"/"outlet": the first piece that has one
        else:
            flat.append(p)
    for p in flat[:160]:
        if not isinstance(p, dict):
            continue
        name = p.get("name") or "?"
        shape = str(p.get("shape", "box")).lower()
        if not p.get("cad") and shape in ("box", "cylinder") and (p.get("fillet") or p.get("chamfer")):
            p = {**p, "cad": shape}  # round edges asked for on a plain shape: only the CAD box makes them (ignored, no)
        if shape not in SHAPES:
            dropped.append(f"{name}: unknown shape '{shape}' (drawn as a box)")
            shape = "box"
        size = p.get("size") if isinstance(p.get("size"), (list, tuple)) else [p.get("size", 1.0)]
        s = [_num(x, 0.1 if p.get("cad") else 1.0, 0.001, 60.0) for x in size] or [1.0]  # (1 mm: a heart's vessels)
        while len(s) < 3:
            s.append(s[-1])
        if p.get("cad"):  # a real CAD shape (build123d / bd_warehouse; mesh version without the CAD kernel)
            from . import cad  # noqa: PLC0415

            if str(p["cad"]).lower() not in cad.KINDS:
                dropped.append(f"{name}: unknown cad '{p['cad']}' (drawn as a box)")
            if len(p.get("path") or []) > cad.PATH_MAX:
                dropped.append(f"{name}: only the first {cad.PATH_MAX} path points are used")
            try:
                g = cad.shape(p, builtin=_BUILTIN.get("on", False))
            except Exception as exc:  # noqa: BLE001
                dropped.append(f"{name}: left out ({exc})")
                continue
            shape = "cad"
        elif shape == "box":
            g = M.box(s[0], s[1], s[2])
        elif shape == "cylinder":
            g = M.cylinder(s[0], s[1], 14, base=False)
        elif shape == "cone":
            g = M.cone(s[0], s[1], 12)
        elif shape == "sphere":  # smooth; "patches" {cover 0-1, count, spot}: only soft random patches of it (land, craters)
            pt, seed = p.get("patches"), zlib.crc32(name.encode())
            if isinstance(pt, dict):
                n, spot, cover = int(_num(pt.get("count"), 9, 1, 40)), _num(pt.get("spot"), 0.3, 0.05, 1.5), _num(pt.get("cover"), 0.35, 0.02, 0.98)
                g = M.globe(s[0], lambda d: (v := M.blotches(d, seed, n, spot)) >= np.quantile(v, 1.0 - cover))
            else:
                g = M.globe(s[0], None, 2)
        elif shape == "capsule":
            g = M.capsule(s[0], s[1], 12)
        elif shape == "torus":
            g = M.torus(s[0], min(s[1], s[0] * 0.9), 32, 8)  # (a balance wheel's rim close up: round)
        elif shape == "wedge":
            g = M.xf(M.prism_roof(s[0], s[2], s[1]), (0, -s[1] / 2, 0))
        elif shape == "lathe":  # a curved, round shape: a profile [[radius, height], ...] spun around (bowls, domes)
            prof = [
                (_num(q[0], 0.1, 0.0, 60.0), _num(q[1], 0.0, -60.0, 60.0))
                for q in (p.get("profile") or [])
                if isinstance(q, (list, tuple)) and len(q) >= 2
            ][:24]
            if len(prof) < 2:
                dropped.append(f"{name}: a lathe needs 2+ profile points (left out)")
                continue
            closed = p.get("caps", True) is not False  # "caps": false = an open ring (an engine intake, a pipe)
            arc = _num(p.get("arc"), 360.0, 30.0, 360.0)  # "arc": 180 = half of it (a fairing half, a half pipe)
            g = M.lathe(prof, 16, close_bottom=closed and prof[0][0] > 0, close_top=closed and prof[-1][0] > 0, arc=arc)
        elif shape == "dome":  # half a sphere (a compressor dome, a tank top): size [radius, height]
            r, h = s[0], s[1]
            g = M.lathe([(r * math.cos(a), h * math.sin(a)) for a in np.linspace(0, math.pi / 2, 7)], 16)
        elif shape == "gear":  # a toothed gear in the XY plane (it spins about z): size [radius, thickness]
            n = int(_num(p.get("teeth"), 12, 5, 60))
            g = M.gear(s[0], n, s[1], tooth=max(0.004, s[0] * 0.16), spokes=5 if n >= 30 else 0)  # a big wheel
        elif shape == "spring":  # a coil spring / heating coil along y: size [radius, length, wire]
            n = int(_num(p.get("turns"), 6, 1, 40))
            r, ln, w = s[0], s[1], min(s[2], s[0] * 0.5)
            pts = [
                (r * math.cos(a), -ln / 2 + ln * a / (2 * math.pi * n), r * math.sin(a))
                for a in np.linspace(0, 2 * math.pi * n, n * 24 + 1)
            ]  # 24 points a turn: a smooth coil
            g = M.sweep(pts, w, 8)
        elif shape == "blades":  # fan / turbine / propeller blades around z: size [radius, width, thickness]
            n = int(_num(p.get("count"), 6, 2, 60))  # real twisted blades (mesh.blades): no staircase look
            dense = n >= 24  # a compressor / turbine stage: many SHORT blades on a big drum, not a fan's long ones
            g = M.blades(
                s[0],
                s[1],
                s[2],
                n,
                hub=s[0] * _num(p.get("hub"), 0.55 if dense else 0.18, 0.05, 0.9),
                pitch_root=_num(p.get("pitch_root"), 48.0 if dense else 58.0, 10.0, 85.0),
                pitch_tip=_num(p.get("pitch_tip"), 36.0 if dense else 24.0, 0.0, 80.0),
                taper=_num(p.get("taper"), 1.0, 0.1, 1.0) if p.get("taper") is not None else None,
            )
        elif shape == "puffs":  # a billowing cluster (a cloud, smoke, foam): size [width, height, depth]
            g = M.puffs(s[0], s[1], s[2], int(_num(p.get("count"), 9, 3, 24)), zlib.crc32(name.encode()))
        elif shape == "taper":  # a cylinder that narrows: size [bottom radius, height, top radius]
            g = M.cylinder(
                s[0], s[1], 14, r_top=_num(size[2] if len(size) > 2 else s[0] * 0.5, s[0] * 0.5, 0.0, 60.0), base=False
            )
        elif shape == "tube":
            pts = [_vec(q) for q in (p.get("points") or p.get("path") or [])][:40]  # (a sweep's "path" works too)
            if len(pts) < 2:
                dropped.append(f"{name}: a tube needs 2+ points (left out)")
                continue
            if len(pts) >= 3 and max(M.bends(pts), default=0.0) < 85.0 and p.get("smooth", True):
                rad = p.get("radii")  # one radius per point: a stomach that bulges and narrows, a horn, a branch
                if isinstance(rad, list) and len(rad) >= len(pts):
                    rr = [_num(x, s[0], 0.001, 60.0) for x in rad[: len(pts)]]
                    rr = [rr[j // 6] + (rr[min(j // 6 + 1, len(rr) - 1)] - rr[j // 6]) * (j % 6) / 6 for j in range(6 * (len(rr) - 1) + 1)]
                else:
                    rr = s[0]
                g = M.sweep(M.smooth_path(pts), rr, 12)  # a curvy tube (hose, gut, vessel): smooth bends
            else:
                g = M.tube(pts, s[0], 8)  # right-angle pipe runs keep their elbow joints
        elif shape != "cad":  # extrude
            poly = [_vec(q, 2) for q in (p.get("poly") or [])][:64]  # (an escape wheel's 15 hooked teeth: 45)
            if len(poly) < 3:
                dropped.append(f"{name}: an extrude needs 3+ poly points (left out)")
                continue
            g = M.extrude(poly, s[0], "y" if p.get("axis") == "y" else "z")  # axis y: a plan outline, built upward (a hull)
        if p.get("jitter") and shape != "cad":  # rugged rock, a mountain, a volcano: corners nudged, no cracks
            g = M.jitter(g, _num(p.get("jitter"), 0.0, 0.0, 5.0), zlib.crc32(name.encode()))
        if shape != "tube":
            if p.get("post_rot"):  # a kit piece turned to its axis: the part's own rot first, then the piece's
                g = M.xf(
                    M.xf(g, (0, 0, 0), _vec(p.get("rot"), 3, 0.0, -360, 360)),
                    _vec(p.get("pos")),
                    _vec(p.get("post_rot"), 3, 0.0, -360, 360),
                )
            else:
                g = M.xf(g, _vec(p.get("pos")), _vec(p.get("rot"), 3, 0.0, -360, 360))
        kind = str(p.get("kind") or "")
        kind = kind if kind in KINDS and kind else "puff" if shape == "puffs" else ""
        mo = p.get("motion")
        mo = [x for x in (motion_mod.check(q) for q in (mo if isinstance(mo, list) else [mo])) if x]
        mat = str(p.get("material") or "").lower()
        piv = p.get("pivot")
        if piv is None and (mo or kind in ("blade", "wheel")) and shape != "tube":
            piv = p.get("pos")  # no pivot given: it turns about its own centre, not about the model's origin
        m.add(
            re.sub(r"[^a-z0-9_]+", "_", str(p.get("name") or shape).lower())[:24] or shape,
            g,
            _color(p.get("color")),
            emissive=_num(p.get("emissive"), 0.0, 0, 1),
            opacity=_num(p.get("opacity"), 1.0, 0.1, 1.0),
            shell=bool(p.get("shell", False)),
            kind=kind,
            pivot=tuple(_vec(piv)),
            axis=str(p.get("axis") or "y") if p.get("axis") in ("x", "y", "z") else "y",
            motion=(mo[0] if len(mo) == 1 else mo) or None,
            material=mat if mat in MATERIALS else "",
            hollow=0.0 if p.get("cad") else _num(p.get("hollow"), 0.0, 0.0, 2.0),
        )
    if not m.parts:
        raise ValueError("no usable parts")
    lo, hi = m.bounds()
    ext = hi - lo
    if not np.all(np.isfinite(ext)) or float(ext.max()) < 0.01 or float(ext.max()) > 120:  # mm or km by mistake
        raise ValueError(f"odd size ({ext.round(2).tolist()} m)")
    low = min((float(q.geo.bounds()[0][1]) for q in m.parts if q.kind != "flame" and q.geo.tris), default=float(lo[1]))
    dy = -low if low < -0.3 else 0.0  # stand it on the ground (a rocket's flame goes into the trench below it)

    def up(q) -> tuple:
        x, y, z = _vec(q)
        return x, y + dy, z

    if dy:
        m.parts = [
            M.Part(
                q.name,
                M.xf(q.geo, (0, dy, 0)),
                q.color,
                q.emissive,
                q.opacity,
                q.shell,
                tuple(np.asarray(q.pivot) + [0, dy, 0]),
                q.axis,
                q.kind,
                motion=q.motion,
                material=q.material,
            )
            for q in m.parts
        ]
    for name, pt in {**kit_ports, **(recipe.get("ports") or {})}.items():
        m.anchors[str(name)] = up(pt)
    for name, pts in kit_paths.items():
        if len(pts) >= 2:
            m.paths[str(name)] = [list(up(q)) for q in pts]
    key = re.sub(r"[^a-z0-9_]+", "_", str(recipe.get("key_part") or "").lower()).strip("_")
    if key and any(q.name == key or q.name.startswith(key + "_") for q in m.parts):
        m.key = key  # the most important part: a cutaway of the whole object cuts right through it
        c = assets.part_center(m, key)
        if c is not None:
            lo_k = [q.geo.bounds() for q in m.parts if q.name == key or q.name.startswith(key + "_")]
            mid = (np.min([b[0] for b in lo_k], 0) + np.max([b[1] for b in lo_k], 0)) / 2
            m.anchors["key"] = tuple(float(x) for x in mid)
    if recipe.get("label"):
        m.anchors["label"] = up(recipe["label"])
    wl = (recipe.get("blueprint") or {}).get("waterline")
    if isinstance(wl, (int, float)) and not isinstance(wl, bool):
        m.anchors["waterline"] = up([0.0, float(wl), 0.0])  # a boat floats with this height at the water's surface
    for item in (recipe.get("tour") or [])[:10]:  # the key parts in working order, one plain sentence each
        if isinstance(item, (list, tuple)) and len(item) == 2:
            m.tour.append((re.sub(r"[^a-z0-9_]+", "_", str(item[0]).lower())[:24], str(item[1])[:120]))
    for name, pts in (recipe.get("paths") or {}).items():  # e.g. "flow": blood through a vessel
        if isinstance(pts, list) and len(pts) >= 2:
            m.paths[str(name)] = [up(q) for q in pts[:40]]
    m.dropped = dropped  # parts drawn as a box or left out: the object check reports them (never silent)
    return m


def register(recipe: dict) -> str:
    """Add a recipe to the library (checked first). Returns its asset name."""
    name = re.sub(r"[^a-z0-9_]+", "_", str(recipe.get("name") or "").lower()).strip("_")
    if not name:
        raise ValueError("a recipe needs a name")
    m = model_from_recipe(recipe)  # check it builds
    DROPPED[name] = m.dropped
    sits = str((recipe.get("blueprint") or {}).get("sits_on") or recipe.get("sits_on") or "").lower()
    if sits in ("counter", "table", "wall", "ceiling", "floor", "water"):
        assets.PLACE[name] = sits  # where it belongs (a microwave on the counter, a ceiling fan on the ceiling)

    def make(**_):
        m = model_from_recipe(recipe)
        from . import sense  # noqa: PLC0415

        if not assets.ORGANIC & set(recipe.get("tags") or []):  # (a vein on a heart is held by tissue, not a strut)
            sense.add_supports(m)  # nothing floats: a part with nothing under it gets a bracket
        return m

    make.__name__ = name
    make.recipe = recipe  # its blueprint gives the real size (quality.real_size)
    tags = [str(t) for t in (recipe.get("tags") or ["built"])][:8]
    if any(p.motion for p in m.parts) and "machine" not in tags:
        tags.append("machine")
    if any(p.shell for p in m.parts) and any(p.motion or p.kind in ("liquid", "blade") for p in m.parts):
        tags.append("cutaway")  # it has works inside an outer casing: the checker cuts it open when it works
    tags = list(dict.fromkeys(tags))
    assets.asset(
        name,
        str(recipe.get("about") or name.replace("_", " "))[:160],
        tags,
        [re.sub(r"[^a-z0-9_]+", "_", str(a).lower()) for a in (recipe.get("aliases") or [])][:10],
    )(make)
    return name


def load_dir(folder: Path) -> list[str]:
    names = []
    if not folder.is_dir():
        return names
    _BUILTIN["on"] = Path(folder).resolve() == RECIPES_DIR.resolve()
    try:
        return _load_dir(folder, names)
    finally:
        _BUILTIN["on"] = False


FAILED: dict[str, str] = {}  # recipe file stem → why it doesn't load
DROPPED: dict[str, list] = {}  # asset name → its parts drawn as a box or left out


def _load_dir(folder: Path, names: list) -> list[str]:
    for f in sorted(folder.glob("*.json")):
        if str(f) in _loaded:
            continue
        try:
            names.append(register(json.loads(f.read_text(encoding="utf-8"))))
            _loaded.add(str(f))
            FAILED.pop(f.stem, None)
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            FAILED[f.stem] = f"{f.name}: {exc}"  # told by validate_plan, never a silent stand-in
            continue
    return names


def user_dir() -> Path:
    from .. import config  # noqa: PLC0415

    return config.get().root / "library" / "objects"


def register_kit() -> list[str]:
    """Every mechanism kit piece is also a library object (kit_gear_train, kit_turbine…), standing on the floor."""
    from . import kit as kit_mod  # noqa: PLC0415

    names = []
    for k, fn in kit_mod.KIT.items():
        name = f"kit_{k}"
        if name in assets.REGISTRY:
            continue
        recipe = {
            "name": name,
            "about": f"mechanism kit: {fn.__doc__.strip()}",
            "tags": ["kit", "machine"],
            "aliases": [],
            "key_part": k,
            "parts": [{"kit": k, "name": k, "pos": [0, 0, 0]}],
        }
        lo = model_from_recipe(recipe).bounds()[0]
        recipe["parts"][0]["pos"] = [0.0, round(max(0.0, -float(lo[1])) + 0.001, 4), 0.0]  # on the floor
        try:
            names.append(register(recipe))
        except ValueError:
            continue
    return names


def load_all() -> None:
    """Built-in recipes + the mechanism kit + recipes in work/library/objects."""
    load_dir(RECIPES_DIR)
    register_kit()
    try:
        load_dir(user_dir())
    except Exception:  # noqa: BLE001  (no settings yet: built-in recipes only)
        pass
    try:
        from . import imported  # noqa: PLC0415

        imported.scan_folders()  # other CC0 packs you put in work/library/models
    except Exception:  # noqa: BLE001
        pass


def known(name: str) -> str | None:
    """The library object for a name, without guessing ('submarine' → None if there is none)."""
    n = str(name or "").strip().lower().replace(" ", "_").replace("-", "_")
    for cand in (n, n.rstrip("s"), n[:-2] if n.endswith("es") else ""):
        if cand in assets.REGISTRY:
            return cand
        if cand in assets.ALIASES:
            return assets.ALIASES[cand]
    return None


def compose(name: str, about: str = "", rep=None) -> str | None:
    """A machine made of mechanism kit pieces for a known kind of machine (not saved)."""
    from . import kit  # noqa: PLC0415

    recipe = kit.compose(f"{name.replace('_', ' ')} {about}")
    if recipe is None:
        return None
    if known(recipe["name"]):
        return known(recipe["name"])
    try:
        out = register(recipe)
        if rep is not None:
            rep.info(f"🧩 Built a {out.replace('_', ' ')} from the mechanism kit")
        return out
    except ValueError:
        return None


def ensure_objects(plan: dict, rep=None, limit: int = 6) -> list[str]:
    """Objects a plan needs that the library doesn't have: built from the mechanism kit when possible, else the
    closest object is used (design a real one with the `design-object` skill)."""
    load_all()
    done = []
    for o in plan.get("objects") or []:
        if not isinstance(o, dict):
            continue
        raw = str(o.get("asset") or o.get("type") or "")
        if not raw or known(raw) or len(done) >= limit:
            continue
        name = re.sub(r"[^a-z0-9_]+", "_", raw.lower()).strip("_")
        made = compose(name, str(o.get("about") or o.get("description") or ""), rep)
        if made:
            o["asset"] = made
            done.append(made)
        elif rep is not None:
            rep.info(f"↪ No recipe for {raw}: the closest object is used (design it with the design-object skill)")
    return done


from . import assets  # noqa: E402  (at the end: assets imports this module to load the built-in recipes)
