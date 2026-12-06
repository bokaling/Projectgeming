"""Download the free ready-made model packs (CC0 ONLY), check them and add them to the library.

    python tools/fetch_assets.py                  # every pack the tool knows (skips what is already there)
    python tools/fetch_assets.py --packs kaykit_city,kenney_city
    python tools/fetch_assets.py --zip https://…/pack.zip --pack quaternius_cars --author Quaternius
    python tools/fetch_assets.py --list            # what is downloaded, and how many models passed the checks
    python tools/fetch_assets.py --licenses        # rewrite LICENSES.md from the pack list

Files go to work/library/models/<pack>/ (from GitHub, once; setup_env.sh runs this). A pack whose
license file does not say CC0 (CC BY, non commercial, unknown) is deleted again and never used. Every model is
scaled to its real size, stood on the floor, recoloured to our palette and checked (storyforge/world/packs.py);
`manifest.json` in each pack folder lists them with tags, real size, what they rest on, pack and license.
Nothing here is needed: without packs every object is built by StoryForge itself.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def licenses_md() -> str:
    from storyforge.world import imported, packs

    rows = [
        "# Licenses of downloaded 3D model packs",
        "",
        "StoryForge only uses packs whose own license file says **CC0 1.0** (public domain: free for commercial "
        "use, changes allowed, no credit needed; we name the authors as a thank-you). `tools/fetch_assets.py` "
        "reads each pack's license file after downloading and deletes the pack if it is not CC0 "
        "(CC BY, non commercial, no derivatives or an unknown license are never used). The files live in "
        "`work/library/models/<pack>/` and are never committed to git.",
        "",
        "| Pack (folder) | Author | Where it comes from | License | Checked by |",
        "|---|---|---|---|---|",
    ]
    for name, src in packs.SOURCES.items():
        gh = imported.PACKS.get(name, {})
        where = f"https://github.com/{gh.get('repo', '?')} ({src.get('home', '')})"
        check = "repo LICENSE + README (models: CC0)"
        rows.append(f"| `{name}` | {src['author']} | {where} | CC0 1.0 | {check} |")
    rows.append(
        "| `quaternius_<name>` (by hand: `--zip`) | Quaternius | https://quaternius.com | CC0 1.0 | "
        "License.txt inside the zip |"
    )
    rows += [
        "",
        "Code that only ships next to the models (the Kenney starter kits' Godot scripts, MIT) is not downloaded.",
        "",
        "## Models used by name (`storyforge/world/imported.py`)",
        "",
        "| Object | Pack | File |",
        "|---|---|---|",
    ]
    rows += [f"| {it.name} | {it.pack} | {it.file} |" for it in imported.CATALOG]
    return "\n".join(rows) + "\n"


def main(argv: list[str] | None = None) -> int:
    from storyforge.world import imported, packs

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--packs", default="", help="comma separated pack names (default: all)")
    ap.add_argument("--zip", default="", help="a CC0 zip URL (with --pack, --author)")
    ap.add_argument("--pack", default="", help="folder name for --zip")
    ap.add_argument("--author", default="", help="author for --zip")
    ap.add_argument("--list", action="store_true", help="show what is downloaded")
    ap.add_argument("--licenses", action="store_true", help="rewrite LICENSES.md")
    args = ap.parse_args(argv)

    if args.licenses:
        (ROOT / "LICENSES.md").write_text(licenses_md(), encoding="utf-8")
        print(f"📝 {ROOT / 'LICENSES.md'}")
        return 0
    root = imported.models_dir()
    if args.list:
        for folder in sorted(p for p in root.glob("*") if p.is_dir()):
            ok, why = packs.license_ok(folder)
            man = packs.manifest(folder, folder.name) if ok and folder.name not in imported.PACKS else {}
            good = sum(1 for e in man.get("models", []) if not e.get("skip"))
            print(
                f"{'✅' if ok else '⛔'} {folder.name}: {why}" + (f", {good} models passed the checks" if man else "")
            )
        return 0
    if args.zip:
        if not args.pack:
            print("❌ --zip needs --pack <name>")
            return 2
        try:
            folder = packs.fetch_zip(args.pack, args.zip, args.author)
        except Exception as exc:  # noqa: BLE001
            print(f"❌ {args.pack}: {exc}")
            return 1
        man = packs.build_manifest(folder, packs.slug(args.pack), {"author": args.author, "url": args.zip})
        print(f"✅ {args.pack}: {sum(1 for e in man['models'] if not e.get('skip'))} models ready")
        return 0
    names = [n.strip() for n in args.packs.split(",") if n.strip()] or list(packs.SOURCES)
    failed = 0
    for name in names:
        src = packs.SOURCES.get(name)
        if src is None:
            print(f"❓ {name}: unknown pack (see --help)")
            failed += 1
            continue
        try:
            ok, bad = packs.fetch_github(name)
            print(f"✅ {name}: {ok} models" + (f" ({len(bad)} failed)" if bad else ""))
        except PermissionError as exc:
            print(f"⛔ {exc}")
            failed += 1
        except Exception as exc:  # noqa: BLE001  (no internet, the site moved: never fatal)
            print(f"⚠️ {name}: not downloaded ({type(exc).__name__}: {str(exc)[:80]})")
            failed += 1
    print(f"📦 done ({failed} packs not available). Run with --list to see them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
