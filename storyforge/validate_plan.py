"""Check a plan.json against the real library names and the script's spoken words, before any rendering.

    python -m storyforge.validate_plan plans/<slug>/plan.json [--script plans/<slug>/script.txt] [--length long]
    python -m storyforge.validate_plan plans/<slug>/plan.json --fix   # also writes the repaired plan back

Problems (wrong names, a word that is never said, the wrong number of scenes) fail with exit code 1.
Notes (the camera was improved, a part was cut open) only inform: `plan.validate` makes those itself.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import paste
from .world.scene import word_norm

# a repair that means the plan named something that does not exist (or broke a rule): the writer must fix it
PROBLEM_WORDS = (
    "→ '",
    "not a part",
    "unknown",
    "is not an object",
    "scenes, the script has",
    "removed",
    "could not fix",
    "no such part",
    "added missing area",
    "without a known target",
    "no 'to'",
)


def scene_texts(script_text: str, length: str = "short") -> list[str]:
    """The narration of every scene, split exactly as the pipeline splits it."""
    scenes = paste.to_scenes(paste.parse_lines(script_text), length)
    return [" ".join(ln["text"] for ln in sc["lines"]) for sc in scenes]


def said(word: str, text: str) -> bool:
    """Is `word` (one or more words) spoken in `text`? Same matching as `World.at_time`."""
    target = [word_norm(w) for w in word.split() if word_norm(w)]
    norm = [word_norm(w) for w in text.split()]
    if not target:
        return False
    if any(norm[k : k + len(target)] == target for k in range(len(norm))):
        return True
    return any(n and len(n) > 2 and (n.startswith(target[0]) or target[0].startswith(n)) for n in norm)


def check(plan: dict, texts: list[str]) -> tuple[dict, list[str], list[str]]:
    """(repaired plan, problems, notes). Every message names its scene when it belongs to one."""
    from .world import plan as P  # noqa: PLC0415

    problems = []
    if len(plan.get("scenes") or []) != len(texts):
        problems.append(f"the plan has {len(plan.get('scenes') or [])} scenes, the script has {len(texts)}")
    for i, (sc, text) in enumerate(zip(plan.get("scenes") or [], texts, strict=False)):
        for kind in ("actions", "labels", "keywords"):
            for item in sc.get(kind) or []:
                at = item.get("at") if isinstance(item, dict) else None
                if isinstance(at, str) and at.strip() and not said(at, text):
                    problems.append(f"scene {i + 1}: {kind[:-1]} 'at': “{at}” is never said in “{text[:60]}”")
        for kind, most in (("labels", 4), ("keywords", 4)):
            for item in sc.get(kind) or []:
                n = len(str(item.get("text", "") if isinstance(item, dict) else item).split())
                if n > most:  # drawn smaller to fit, never cut: shorter reads better on a phone
                    problems.append(f"scene {i + 1}: {kind[:-1]} “{item['text']}” has {n} words: use 2-{most}")
    fixed, fixes = P.validate(plan, texts)
    problems += [f for f in fixes if any(w in f for w in PROBLEM_WORDS) and f not in problems]
    notes = [f for f in fixes if f not in problems]
    return fixed, problems, notes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("plan", type=Path)
    ap.add_argument("--script", type=Path, help="default: script.txt next to the plan")
    ap.add_argument("--length", default="short", choices=["short", "long"])
    ap.add_argument("--fix", action="store_true", help="write the repaired plan back")
    args = ap.parse_args(argv)
    script_path = args.script or args.plan.with_name("script.txt")
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        texts = scene_texts(script_path.read_text(encoding="utf-8"), args.length)
    except (OSError, json.JSONDecodeError) as e:
        print(f"❌ Couldn't read the plan or the script ({e}). Check the paths and that plan.json is valid JSON.")
        return 2
    fixed, problems, notes = check(plan, texts)
    for n in notes:
        print(f"ℹ️ {n}")
    for p in problems:
        print(f"❌ {p}")
    if args.fix:
        args.plan.write_text(json.dumps(fixed, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"🔧 Wrote the repaired plan to {args.plan}")
    if problems:
        print(f"❌ {len(problems)} problems. Use the exact names in docs/CATALOG.md and words the narrator says.")
        return 1
    print(f"✅ Plan OK: {len(texts)} scenes, every name and word checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
