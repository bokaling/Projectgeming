"""Free ready-made model PACKS (Part 15): only CC0. Where each pack comes from, the license check, a manifest per
pack (what every model is: id, tags, real size, what it rests on, pack, license), the checks every imported model
must pass, and a trimesh reader for file types our own glTF/OBJ reader doesn't know.

How it works, simply:
1. `fetch(pack)` downloads a pack ONCE into `StoryForge/library/models/<pack>/` (Drive on Colab).
2. `license_ok(folder)` reads the pack's license file. Not CC0 (CC BY, non commercial, unknown) = the pack is deleted
   and skipped. Only CC0 packs are ever used.
3. `build_manifest(folder)` reads every model, scales it to its real size (`guess(name)`: a car 4.5 m long, a chair
   0.9 m tall…), stands it on the floor, pulls its colours to our palette and runs the quality checks. A model that
   fails them is kept out. The result is `manifest.json` in the pack folder.
4. `register_all()` adds every good model of every pack to the asset library as `<pack>_<name>`, with its tags,
   real size and resting place. Our own machines (engines, elevators…) always stay our own procedural objects.

Without any pack (no network, tests) nothing changes: the library has a procedural object for everything.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

CC0_RE = re.compile(r"\bCC0\b|CC-0|creative\s*commons\s*zero|public\s*domain\s*dedication|publicdomain/zero", re.I)
NOT_FREE_RE = re.compile(
    r"non[- ]?commercial|\bNC\b|CC[- ]BY|attribution[- ]share|no[- ]?deriv|\bND\b|"
    r"all rights reserved|personal use only",
    re.I,
)
MODEL_EXT = (".glb", ".gltf", ".obj", ".ply", ".stl", ".off", ".dae", ".3mf")
PREFER = {".glb": 0, ".gltf": 1, ".obj": 2, ".dae": 3, ".ply": 4, ".3mf": 5, ".stl": 6, ".off": 7}
Z_UP = (".stl", ".3mf", ".ply", ".off")  # these formats are usually Z-up: turned to our Y-up on import

# Every pack the tool knows. kind: github (raw files, a list in imported.CATALOG), kenney (the zip linked from the
# asset page on kenney.nl), polyhaven (models by id from api.polyhaven.com), zip (any CC0 zip URL you pass).
SOURCES: dict[str, dict] = {
    "kaykit_city": {
        "kind": "github",
        "author": "Kay Lousberg (KayKit)",
        "tags": ["city"],
        "home": "https://kaylousberg.itch.io/city-builder-bits",
    },
    "kaykit_furniture": {
        "kind": "github",
        "author": "Kay Lousberg (KayKit)",
        "tags": ["home"],
        "home": "https://kaylousberg.itch.io/furniture-bits",
    },
    "kaykit_restaurant": {
        "kind": "github",
        "author": "Kay Lousberg (KayKit)",
        "tags": ["kitchen"],
        "home": "https://kaylousberg.itch.io/restaurant-bits",
    },
    "kaykit_space": {
        "kind": "github",
        "author": "Kay Lousberg (KayKit)",
        "tags": ["space"],
        "home": "https://kaylousberg.itch.io/space-base-bits",
    },
    "kenney_city": {
        "kind": "github",
        "author": "Kenney (kenney.nl)",
        "tags": ["city"],
        "home": "https://github.com/KenneyNL/Starter-Kit-City-Builder",
    },
    "kenney_racing": {
        "kind": "github",
        "author": "Kenney (kenney.nl)",
        "tags": ["vehicle"],
        "home": "https://github.com/KenneyNL/Starter-Kit-Racing",
    },
    "kenney_city_roads": {
        "kind": "kenney",
        "slug": "city-kit-roads",
        "author": "Kenney (kenney.nl)",
        "tags": ["city", "road"],
    },
    "kenney_city_commercial": {
        "kind": "kenney",
        "slug": "city-kit-commercial",
        "author": "Kenney (kenney.nl)",
        "tags": ["city", "building"],
    },
    "kenney_city_suburban": {
        "kind": "kenney",
        "slug": "city-kit-suburban",
        "author": "Kenney (kenney.nl)",
        "tags": ["city", "building"],
    },
    "kenney_city_industrial": {
        "kind": "kenney",
        "slug": "city-kit-industrial",
        "author": "Kenney (kenney.nl)",
        "tags": ["city", "industry"],
    },
    "kenney_car_kit": {"kind": "kenney", "slug": "car-kit", "author": "Kenney (kenney.nl)", "tags": ["vehicle"]},
    "kenney_furniture_kit": {
        "kind": "kenney",
        "slug": "furniture-kit",
        "author": "Kenney (kenney.nl)",
        "tags": ["home"],
    },
    "kenney_building_kit": {
        "kind": "kenney",
        "slug": "building-kit",
        "author": "Kenney (kenney.nl)",
        "tags": ["building"],
    },
    "polyhaven": {
        "kind": "polyhaven",
        "author": "Poly Haven contributors",
        "tags": [],
        "home": "https://polyhaven.com/models",
    },
    # Quaternius packs (all CC0) are shared through download pages that change: download the zip in a browser (or
    # copy its direct link) and run `python tools/fetch_assets.py --zip <url> --pack quaternius_<name>`.
}
KENNEY_PAGE = "https://kenney.nl/assets/{slug}"

# real size + resting place from the words of a model's name: (pattern, size kind, metres, rests on, tags)
# size kind: h = height, l = longest side on the ground, max = longest side
GUESS = [
    (r"skyscraper|highrise|tower_?block", "h", 45.0, "ground", ["building", "city"]),
    (r"bus_?stop|shelter", "h", 2.6, "street", ["city"]),
    (r"street_?light|lamp_?post|street_?lamp|light_?pole", "h", 5.0, "street", ["city", "light"]),
    (r"traffic_?light|traffic_?signal", "h", 3.6, "street", ["city"]),
    (r"bus", "l", 11.0, "street", ["vehicle", "city"]),
    (r"truck|lorry|fire_?truck|tanker", "l", 7.0, "street", ["vehicle", "city"]),
    (r"van|ambulance|suv|pickup", "l", 5.0, "street", ["vehicle", "city"]),
    (
        r"car|sedan|taxi|police|hatchback|coupe|station_?wagon|wagon|race_?car|kart",
        "l",
        4.5,
        "street",
        ["vehicle", "city"],
    ),
    (r"motor_?(bike|cycle)|scooter", "l", 2.1, "street", ["vehicle"]),
    (r"bicycle|bike", "l", 1.8, "street", ["vehicle"]),
    (r"apartment|office_?building|building_?(tall|large|high)", "h", 18.0, "ground", ["building", "city"]),
    (r"garage_?building|shed|kiosk|booth", "h", 3.5, "ground", ["building"]),
    (
        r"building|house|shop|store|cafe|restaurant|bank|hotel|school|hospital|factory|warehouse|station",
        "h",
        9.0,
        "ground",
        ["building", "city"],
    ),
    (
        r"road|street|crossing|crosswalk|intersection|junction|roundabout|lane|pavement|sidewalk|tile|bridge",
        "l",
        10.0,
        "ground",
        ["road", "city"],
    ),
    (r"(fire_?)?hydrant", "h", 0.75, "street", ["city"]),
    (r"bench", "l", 1.8, "street", ["city"]),
    (r"dumpster|skip", "h", 1.3, "street", ["city"]),
    (r"(trash|garbage|waste|litter)(_?(bin|can|bag))?|bin", "h", 1.0, "street", ["city"]),
    (r"sign|billboard", "h", 2.6, "street", ["city"]),
    (r"cone", "h", 0.7, "street", ["city"]),
    (r"fence|barrier|railing", "l", 2.0, "ground", ["city"]),
    (r"palm|tree|pine|oak|birch", "h", 6.0, "ground", ["plant", "nature"]),
    (r"bush|shrub|hedge", "h", 1.0, "ground", ["plant", "nature"]),
    (r"plant|flower|cactus", "h", 0.6, "floor", ["plant", "home"]),
    (r"rock|stone|boulder", "max", 1.2, "ground", ["nature"]),
    (r"fridge|refrigerator", "h", 1.8, "floor", ["kitchen", "appliance"]),
    (r"washer|washing_?machine|dryer|dishwasher", "h", 0.85, "floor", ["appliance"]),
    (r"stove|oven|cooker", "h", 0.92, "floor", ["kitchen", "appliance"]),
    (r"microwave|toaster|kettle|blender|coffee_?machine", "max", 0.45, "counter", ["kitchen", "appliance"]),
    (r"(kitchen_?)?(sink|counter)", "h", 0.92, "floor", ["kitchen"]),
    (r"toilet", "h", 0.78, "floor", ["bathroom"]),
    (r"bath|bathtub|tub", "l", 1.6, "floor", ["bathroom"]),
    (r"shower", "h", 2.1, "floor", ["bathroom"]),
    (r"sofa|couch", "l", 2.0, "floor", ["home", "furniture"]),
    (r"bed", "l", 2.1, "floor", ["home", "furniture"]),
    (r"lamp_?(floor|standing)|floor_?lamp", "h", 1.6, "floor", ["home", "light"]),
    (r"lamp", "h", 0.5, "table", ["home", "light"]),
    (r"book_?case|book_?shelf|shelf|shelves|wardrobe|closet", "h", 1.9, "floor", ["home", "furniture"]),
    (r"(kitchen_?)?cabinet|drawer|dresser", "h", 0.9, "floor", ["home", "furniture"]),
    (r"desk", "l", 1.4, "floor", ["office", "furniture"]),
    (r"table", "h", 0.75, "floor", ["home", "furniture"]),
    (r"chair|stool|seat|armchair", "h", 0.9, "floor", ["home", "furniture"]),
    (r"tv|television|monitor|screen", "l", 1.1, "table", ["home", "electronics"]),
    (r"laptop|computer|keyboard", "l", 0.4, "table", ["office", "electronics"]),
    (r"rug|carpet|mat", "l", 2.0, "floor", ["home"]),
    (r"door", "h", 2.1, "wall", ["building"]),
    (r"window", "h", 1.3, "wall", ["building"]),
    (r"wall|panel", "l", 3.0, "floor", ["building"]),
    (r"stair|stairs|steps", "h", 3.0, "floor", ["building"]),
    (r"roof", "l", 6.0, "object", ["building"]),
    (r"crate|box|package|parcel|cargo", "max", 0.6, "floor", ["prop"]),
    (r"barrel|drum|keg", "h", 0.9, "floor", ["prop"]),
    (r"pallet", "l", 1.2, "floor", ["prop"]),
    (r"container|containers", "l", 6.0, "ground", ["industry"]),
    (r"tank|silo", "h", 6.0, "ground", ["industry"]),
    (r"cup|mug|glass", "h", 0.1, "table", ["kitchen"]),
    (r"plate|bowl|pan|pot", "l", 0.3, "counter", ["kitchen"]),
    (r"bottle", "h", 0.28, "table", ["kitchen"]),
    (r"book|books", "h", 0.25, "table", ["home"]),
]


def guess(name: str, pack_tags=()) -> dict:
    """What a model probably is, from the words of its file name: its real size, what it rests on and some tags."""
    n = re.sub(r"[^a-z0-9]+", "_", name.lower())
    for pat, kind, value, rests, tags in GUESS:  # words count from their start: "cabinet" is not a "bin"
        if re.search(r"(^|_)(?:" + pat + r")(s|es)?(_|$|\d)", n):
            return {"size": [kind, value], "rests_on": rests, "tags": sorted(set(tags) | set(pack_tags))}
    return {"size": ["max", 1.0], "rests_on": "floor", "tags": sorted(set(pack_tags) | {"prop"})}


# ------------------------------------------------------------------ license
def license_text(folder: Path) -> str:
    texts = []
    for f in sorted(Path(folder).rglob("*")):
        if f.is_file() and re.match(r"(license|licence|copying|readme)", f.name, re.I) and f.stat().st_size < 200_000:
            texts.append(f.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(texts)


def license_ok(folder: Path) -> tuple[bool, str]:
    """(True, why) only when the pack's own license file says CC0 and nothing in it says non-commercial, attribution
    required or similar. No license file = unknown = NOT used."""
    return license_ok_text(license_text(folder))


def license_ok_text(text: str) -> tuple[bool, str]:
    if not text.strip():
        return False, "no license file (unknown license: not used)"
    if not CC0_RE.search(text):
        return False, "the license is not CC0 (not used)"
    lic_only = "\n".join(p for p in re.split(r"\n\s*\n", text) if re.search(r"licen[cs]e|CC0|commons", p, re.I))
    if NOT_FREE_RE.search(lic_only) and not re.search(
        r"not mandatory|no attribution|not required|optional", lic_only, re.I
    ):
        return False, "the license has extra conditions (not used)"
    return True, "CC0"


# ------------------------------------------------------------------ files
def model_files(folder: Path) -> list[Path]:
    """Every model file of a pack, ONE file per model (a pack often ships GLB + OBJ + FBX of each: GLB wins)."""
    best: dict[str, Path] = {}
    for f in sorted(Path(folder).rglob("*")):
        ext = f.suffix.lower()
        if not f.is_file() or ext not in MODEL_EXT or "__macosx" in str(f).lower():
            continue
        key = f.stem.lower()
        if key not in best or PREFER[ext] < PREFER[best[key].suffix.lower()]:
            best[key] = f
    return [best[k] for k in sorted(best)]


def read_trimesh(path) -> list[dict]:
    """Any file trimesh can read (PLY, STL, OFF, DAE, 3MF, and glTF/OBJ as a second try) → our triangle lists, Y up."""
    import trimesh  # noqa: PLC0415  (MIT, pure Python; only needed for these formats)

    path = Path(path)
    sc = trimesh.load(str(path), force="scene")
    out = []
    for node in sc.graph.nodes_geometry:
        mat, gname = sc.graph[node]
        g = sc.geometry[gname]
        if not hasattr(g, "faces") or not len(g.faces):
            continue
        v = trimesh.transformations.transform_points(np.asarray(g.vertices, np.float64), mat)
        if path.suffix.lower() in Z_UP:  # z up → y up
            v = v[:, [0, 2, 1]] * np.array([1.0, 1.0, -1.0])
        tris = v[np.asarray(g.faces)]
        if path.suffix.lower() in Z_UP:
            tris = tris[:, ::-1]  # (the axis swap mirrors: keep the faces facing out)
        vcol = None
        try:
            vis = g.visual if g.visual.kind != "texture" else g.visual.to_color()
            if vis.kind == "face":
                fc = np.asarray(vis.face_colors, np.float64)[:, :3] / 255.0
                vcol = np.repeat(fc[:, None, :], 3, axis=1)
            elif vis.kind == "vertex":
                vc = np.asarray(vis.vertex_colors, np.float64)[:, :3] / 255.0
                vcol = vc[np.asarray(g.faces)]
        except Exception:  # noqa: BLE001  (no colours: plain grey)
            vcol = None
        out.append(
            {
                "tris": tris,
                "uv": None,
                "vcol": vcol,
                "color": np.array([1.0, 1.0, 1.0, 1.0]),
                "texture": None,
                "metal": 0.0,
                "name": str(gname),
                "alpha": "OPAQUE",
            }
        )
    return out


def read_any(path) -> list[dict]:
    """Our own reader for glTF/GLB/OBJ (no extra package), trimesh for the rest or when ours can't read a file."""
    from . import imported  # noqa: PLC0415

    ext = Path(path).suffix.lower()
    if ext in (".glb", ".gltf", ".obj"):
        try:
            return imported.read_model(path)
        except Exception:  # noqa: BLE001
            pass
    return read_trimesh(path)


# ------------------------------------------------------------------ checks + manifest
def check_model(model, name: str, rests: str) -> list[str]:
    """The same checks as the library's own objects: clean mesh, standing on what it rests on, nothing loose."""
    from . import quality  # noqa: PLC0415

    out = [p for p in quality.mesh_problems(model, name) if "inward" in p or "no area" in p]
    lo, hi = model.bounds()
    if rests in ("floor", "ground", "street", "counter", "table") and abs(float(lo[1])) > max(
        0.03, 0.02 * float(hi[1] - lo[1])
    ):
        out.append(f"does not stand on y = 0 ({float(lo[1]):.2f} m)")
    if not np.all(np.isfinite(np.asarray(hi - lo))) or float(np.max(hi - lo)) <= 0:
        out.append("empty or broken model")
    return out


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def build_manifest(folder: Path, pack: str, info: dict | None = None, limit: int = 400) -> dict:
    """Read every model of a pack folder, size it, check it and write manifest.json. → the manifest."""
    from . import imported  # noqa: PLC0415

    folder = Path(folder)
    info = info or SOURCES.get(pack, {})
    ok, why = license_ok(folder)
    man = {
        "pack": pack,
        "license": "CC0 1.0" if ok else why,
        "author": info.get("author", ""),
        "source": info.get("home") or info.get("url", ""),
        "models": [],
    }
    if not ok:
        return man
    for f in model_files(folder)[:limit]:
        name = slug(f"{pack}_{f.stem}")
        g = guess(f.stem, info.get("tags", []))
        entry = {"id": name, "file": str(f.relative_to(folder)), **g, "pack": pack, "license": "CC0 1.0"}
        try:
            m = imported.to_model(read_any(f), tuple(g["size"]), name)
            probs = check_model(m, name, g["rests_on"])
            lo, hi = m.bounds()
            entry["real_m"] = round(float(np.max(hi - lo)), 3)
        except Exception as exc:  # noqa: BLE001
            probs = [f"can't read: {type(exc).__name__}"]
        if probs:
            entry["skip"] = probs
        man["models"].append(entry)
    _write_json(folder / "manifest.json", man)
    return man


def _write_json(path: Path, data) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


def manifest(folder: Path, pack: str) -> dict:
    p = Path(folder) / "manifest.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return build_manifest(folder, pack)


# ------------------------------------------------------------------ the library
def register_all(root: Path | None = None) -> list[str]:
    """Every checked model of every CC0 pack folder (not the curated ones: imported.CATALOG names those) becomes a
    library object `<pack>_<name>` with its tags, real size and resting place. Never replaces our own objects."""
    from . import assets, imported  # noqa: PLC0415

    found = []
    try:
        root = Path(root) if root else imported.models_dir()
    except Exception:  # noqa: BLE001
        return found
    if not root.exists():
        return found
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and p.name not in imported.PACKS):
        if not license_ok(folder)[0]:
            continue
        man = manifest(folder, folder.name)
        for e in man.get("models", []):
            if e.get("skip") or e["id"] in assets.REGISTRY:
                continue
            path = folder / e["file"]

            def fn(_p=path, _e=e, **_):
                m = imported.to_model(read_any(_p), tuple(_e["size"]), _e["id"])
                return m

            fn.real_m = e.get("real_m")
            tags = sorted(set(e.get("tags", [])) | {"cc0", "imported"})
            about = f"{Path(e['file']).stem.replace('_', ' ').replace('-', ' ')} (CC0 model, {folder.name})"
            assets.REGISTRY[e["id"]] = assets.AssetInfo(e["id"], fn, about, tags, {})
            if e.get("rests_on") in ("counter", "table", "wall", "ceiling"):
                assets.PLACE[e["id"]] = e["rests_on"]
            found.append(e["id"])
    return found


# ------------------------------------------------------------------ downloading (Colab: open internet)
def fetch_kenney(pack: str, rep=print) -> Path:
    """A Kenney kit: the zip linked from its page on kenney.nl, unpacked into library/models/<pack>/."""
    from .. import net  # noqa: PLC0415

    info = SOURCES[pack]
    page = KENNEY_PAGE.format(slug=info["slug"])
    html = net.request("GET", page, timeout=30, retries=1).text
    links = re.findall(r'href="([^"]+\.zip)"', html)
    if not links:
        raise RuntimeError(f"no download link on {page}")
    url = links[0] if links[0].startswith("http") else "https://kenney.nl" + links[0]
    info["url"] = page
    return fetch_zip(pack, url, info["author"], rep=rep)


def fetch_zip(pack: str, url: str, author: str = "", rep=print) -> Path:
    """Any CC0 zip into library/models/<pack>/ (models, textures and the license file). The license inside the zip
    is checked: not CC0 → the folder is deleted again."""
    import shutil  # noqa: PLC0415
    import zipfile  # noqa: PLC0415

    from . import imported  # noqa: PLC0415

    folder = imported.models_dir() / slug(pack)
    z = folder / "pack.zip"
    imported._fetch(url, z)
    with zipfile.ZipFile(z) as zf:
        for member in zf.namelist():
            target = (folder / member).resolve()
            if folder.resolve() not in target.parents:
                continue
            if re.search(r"\.(glb|gltf|bin|obj|mtl|png|jpg|jpeg|ply|stl|dae|txt|md)$", member, re.I):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(member))
    z.unlink(missing_ok=True)
    ok, why = license_ok(folder)
    if not ok:
        shutil.rmtree(folder, ignore_errors=True)
        raise PermissionError(f"{pack}: {why}")
    (folder / "SOURCE.txt").write_text(f"{author}\nDownloaded from: {url}\n", encoding="utf-8")
    return folder


def fetch_github(pack: str, rep=print) -> tuple[int, list[str]]:
    """The curated models of a KayKit/Kenney GitHub pack (imported.CATALOG) + the repo's own LICENSE file."""
    from . import imported  # noqa: PLC0415

    src = imported.PACKS[pack]
    folder = imported.models_dir() / pack
    repo_text = ""  # the repo's OWN license + readme (a starter kit: code MIT, "3D models CC0 licensed")
    for name, dest in (
        ("LICENSE.txt", "LICENSE_repo.txt"),
        ("LICENSE", "LICENSE_repo.txt"),
        ("LICENSE.md", "LICENSE_repo.txt"),
        ("README.md", "README_repo.md"),
    ):
        f = folder / dest
        if not f.exists():
            try:
                imported._fetch(imported.GITHUB_RAW.format(repo=src["repo"], ref=src["ref"], path=name), f)
            except Exception:  # noqa: BLE001
                continue
        if f.exists():
            repo_text += f.read_text(encoding="utf-8", errors="ignore") + "\n"
    ok, why = license_ok_text(repo_text)
    if not ok:
        raise PermissionError(f"{pack}: {why}")
    ok, bad = 0, []
    for it in imported.CATALOG:
        if it.pack != pack:
            continue
        try:
            imported.fetch_item(it)
            ok += 1
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{it.name}: {type(exc).__name__}")
    return ok, bad


def fetch_polyhaven(
    count: int = 12, categories=("furniture", "props", "appliances", "decorative"), rep=print
) -> list[str]:
    """Up to `count` Poly Haven models (CC0) from these categories, as glTF 1k."""
    from .. import net  # noqa: PLC0415
    from . import imported  # noqa: PLC0415

    got = []
    data = net.request("GET", "https://api.polyhaven.com/assets", params={"t": "models"}, timeout=30).json()
    ids = [k for k, v in sorted(data.items()) if set(v.get("categories", [])) & set(categories)][:count]
    for aid in ids:
        try:
            imported.fetch_polyhaven(aid)
            got.append(aid)
        except Exception as exc:  # noqa: BLE001
            rep(f"   ⚠️ Poly Haven {aid}: {type(exc).__name__}")
    return got
