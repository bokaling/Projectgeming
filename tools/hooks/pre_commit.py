"""Claude Code hook (.claude/settings.json, PreToolUse on Bash): checks that run before risky commands.

Every command: videos are delivered in the chat, never stored in git. Pushing to a `videos` branch, GitHub
release uploads and the old upload tool are blocked (deleting the old `videos` branch is allowed).
Before every `git commit`:
1. No videos, audio, models, work files, thumbnails or contact sheets in git.
2. A change to how frames look needs a new `RENDER_VERSION` (storyforge/world/video.py), or old clips are reused.
   Add "[same-look]" to the commit command when the change really does not change a single pixel.
3. All tests pass.
Exit code 2 blocks the command and shows the reason to Claude.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys

MEDIA = re.compile(
    r"\.(mp4|mov|webm|mkv|wav|mp3|m4a|ogg|onnx|pth|pt|bin|safetensors|tar|bz2|zip)$|^(cache|work)/"
    r"|(thumbnail|contact_sheet|review_sheet)[^/]*\.(jpe?g|png|webp)$|^(plans|docs/proof|docs/asset_qa)/.*\.(jpe?g|png|webp)$",
    re.I,
)
LOOK = re.compile(
    r"^storyforge/(captions\.py|world/(gl|scene|labels|city|settings|decor|assets|assets_more|machines|"
    r"mesh|cad|kit|motion|logic|presets|imported|packs)\.py|world/recipes/)"
)
DELIVERY = "Videos are delivered in the chat (SendUserFile) or a temporary host outside the repo, never in git."


def share_problem(cmd: str) -> str:
    """Why a command would put a video into the repo (a branch or a release), or ''."""
    if re.search(r"\bgit\s+push\b[^|;&]*\bvideos\b", cmd) and not re.search(r"--delete|\s:videos\b", cmd):
        return "Pushing to a `videos` branch is not allowed. " + DELIVERY
    if re.search(r"\bgh\s+release\s+(create|upload)\b|/releases/\d+/assets|POST\s+\S*/releases\b", cmd):
        return "GitHub release uploads are not allowed (they live in the public repo). " + DELIVERY
    return ""


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout


def main() -> int:
    cmd = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    if why := share_problem(cmd):
        print(why, file=sys.stderr)
        return 2
    if not re.search(r"\bgit\s+(-\S+\s+)*commit\b", cmd):
        return 0
    staged = git("diff", "--cached", "--name-only", "--diff-filter=d").split()  # deleting is always fine
    if re.search(r"\scommit\b[^|;&]*\s-\w*a", cmd):  # git commit -a / -am also takes every changed tracked file
        staged += git("diff", "--name-only", "--diff-filter=d").split()
    problems = [f"Not allowed in git (videos, audio, models, work files, thumbnails): {f}" for f in staged
                if MEDIA.search(f)]
    if any(LOOK.search(f) for f in staged) and "[same-look]" not in cmd:
        diff = git("diff", "--cached", "storyforge/world/video.py") + git("diff", "storyforge/world/video.py")
        if not re.search(r"^\+RENDER_VERSION", diff, re.M):
            problems.append(
                "The look changed but RENDER_VERSION in storyforge/world/video.py did not. Bump it "
                "(or add [same-look] to the commit command if no pixel changes)."
            )
    if not problems:
        res = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-n", "auto", "-p", "no:cacheprovider"],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            problems.append("Tests fail, fix them before committing:\n" + (res.stdout + res.stderr)[-3000:])
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
