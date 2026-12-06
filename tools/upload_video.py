"""Share a finished video: a GitHub Release (tag video-<slug>) with the MP4 and thumbnail as assets.
If releases are refused, the files go to the orphan branch `videos` instead (never a code branch).

    python tools/upload_video.py <slug> <file> [<file> ...] [--meta plans/<slug>/meta.json]

Prints one download link per file.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def _run(*cmd: str, cwd=None, data: bytes | None = None) -> str:
    out = subprocess.run(cmd, cwd=cwd, input=data, capture_output=True, check=False)
    if out.returncode:
        raise RuntimeError(f"{' '.join(cmd[:4])}… failed: {out.stderr.decode(errors='replace').strip()[-300:]}")
    return out.stdout.decode(errors="replace")


def repo_name(remote: str) -> str:
    """owner/repo from a GitHub remote URL (https or ssh)."""
    tail = remote.rstrip("/").removesuffix(".git").replace(":", "/").split("/")
    return f"{tail[-2]}/{tail[-1]}"


def release(repo: str, slug: str, title: str, notes: str, files: list[Path]) -> list[str]:
    tag = f"video-{slug}"
    try:
        rel = json.loads(_run("gh", "api", f"repos/{repo}/releases/tags/{tag}"))
    except RuntimeError:  # no release yet
        body = json.dumps({"tag_name": tag, "name": title or slug, "body": notes}).encode()
        rel = json.loads(_run("gh", "api", "-X", "POST", f"repos/{repo}/releases", "--input", "-", data=body))
    have = {a["name"]: a for a in rel.get("assets", [])}
    links = []
    for f in files:
        if f.name in have:  # a new render replaces the old file
            _run("gh", "api", "-X", "DELETE", f"repos/{repo}/releases/assets/{have[f.name]['id']}")
        url = f"https://uploads.github.com/repos/{repo}/releases/{rel['id']}/assets?name={f.name}"
        asset = json.loads(
            _run("gh", "api", "-X", "POST", url, "-H", "Content-Type: application/octet-stream", "--input", str(f))
        )
        links.append(asset["browser_download_url"])
    return links


def videos_branch(remote: str, repo: str, slug: str, files: list[Path]) -> list[str]:
    """Fallback: commit the files to <slug>/ on the orphan branch `videos` (its own history, no code)."""
    with tempfile.TemporaryDirectory() as tmp:
        _run("git", "init", "-q", tmp)
        _run("git", "remote", "add", "origin", remote, cwd=tmp)
        try:
            _run("git", "fetch", "-q", "--depth", "1", "origin", "videos", cwd=tmp)
            _run("git", "checkout", "-q", "-b", "videos", "FETCH_HEAD", cwd=tmp)
        except RuntimeError:  # first video: start the branch
            _run("git", "checkout", "-q", "--orphan", "videos", cwd=tmp)
        (Path(tmp) / slug).mkdir(exist_ok=True)
        for f in files:
            shutil.copy2(f, Path(tmp) / slug / f.name)
        _run("git", "add", slug, cwd=tmp)
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=tmp, check=False).returncode:  # 0 = same files
            _run("git", "-c", "user.name=StoryForge", "-c", "user.email=storyforge@users.noreply.github.com",
                 "commit", "-q", "-m", f"Video {slug}", cwd=tmp)  # fmt: skip
            _run("git", "push", "-q", "origin", "videos", cwd=tmp)
    return [f"https://github.com/{repo}/raw/videos/{slug}/{f.name}" for f in files]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python tools/upload_video.py", description=__doc__.split("\n")[0])
    ap.add_argument("slug")
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--meta", type=Path, help="meta.json: the release title and text (description, hashtags)")
    ap.add_argument("--remote", default="", help="git remote URL (default: origin)")
    a = ap.parse_args(argv)
    missing = [str(f) for f in a.files if not f.is_file()]
    if missing:
        print(f"❌ Not found: {', '.join(missing)}. Render the video first.")
        return 2
    remote = a.remote or _run("git", "remote", "get-url", "origin").strip()
    repo = repo_name(remote)
    meta = json.loads(a.meta.read_text(encoding="utf-8")) if a.meta and a.meta.is_file() else {}
    tags = meta.get("hashtags") or {}
    notes = "\n\n".join([meta.get("description", "")] + [f"{k}: {' '.join(v)}" for k, v in tags.items()]).strip()
    try:
        links = release(repo, a.slug, meta.get("title", ""), notes, a.files)
        print("📦 GitHub Release video-" + a.slug)
    except (RuntimeError, KeyError, json.JSONDecodeError) as e:
        print(f"⚠️ Release refused ({e}). 1/2 Trying the 'videos' branch…")
        try:
            links = videos_branch(remote, repo, a.slug, a.files)
            print("🌿 Branch videos")
        except RuntimeError as e2:
            print(
                f"❌ Couldn't upload ({e2}). 2/2 The files are still on this computer: {', '.join(map(str, a.files))}"
            )
            return 1
    for link in links:
        print(f"⬇️ {link}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
