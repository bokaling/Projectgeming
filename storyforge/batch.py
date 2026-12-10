"""Make many videos with ONE command: a topics file in, finished videos out.

    python -m storyforge.batch topics.txt [--budget 120] [--res auto] [--out work/out] [--check]

topics.txt has one topic per line (`#` starts a comment). Each topic lives in plans/<slug>/ (slug = the topic in
kebab-case): script.txt (needed), plan.json (optional), voice.wav|mp3|m4a (optional: your own recording of the
exact script, no TTS). Extra options for storyforge.make go after a `|`, e.g.
`hydraulic jack | --format documentary --long`.

Out: <out>/<slug>.mp4 + <slug>.jpg (thumbnail) + <slug>.md (title, description, hashtags), <out>/batch.md (the
table) and <out>/logs/<slug>.log. Progress is saved after every step (<out>/batch.json): run the same command
again after a crash, a timeout or a shutdown and it goes on where it stopped (finished shots are kept).
--budget (minutes for this run) picks the size and review rounds that fit on this CPU.
"""

from __future__ import annotations

import argparse
import os
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import config, media
from .project import read_json, slugify, write_json

PLANS = config.REPO_DIR / "plans"
LADDER = [("1080p", 2), ("1080p", 1), ("1080p", 0), ("720p", 1), ("720p", 0), ("480p", 0)]  # best first
# core-seconds of work per second of finished video (2 review rounds excluded); learned again after every video
COST = {"1080p": 13.0, "720p": 7.0, "480p": 4.0}
REVIEW = 0.12  # each review round renders the weak shots again and scores them: about +12 %
FIXED = 45.0  # seconds: voice, music, export and thumbnail, whatever the size


def read_topics(path: Path) -> list[dict]:
    items, seen = [], set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        name, _, extra = line.partition("|")
        slug = slugify(Path(name.strip()).name, "")  # "plans/lock-and-key" works too
        if slug and slug not in seen:
            seen.add(slug)
            items.append({"topic": name.strip(), "slug": slug, "extra": shlex.split(extra)})
    return items


def topic_files(slug: str) -> tuple[Path, Path, Path | None]:
    d = PLANS / slug
    voice = next((d / f"voice.{x}" for x in ("wav", "mp3", "m4a") if (d / f"voice.{x}").is_file()), None)
    return d / "script.txt", d / "plan.json", voice


def video_seconds(script: Path, voice: Path | None) -> float:
    from . import doctor, paste  # noqa: PLC0415

    if voice:
        return media.duration(voice) + 4
    words = paste.count_words(" ".join(ln.text for ln in doctor.spoken_lines(script.read_text(encoding="utf-8"))))
    return words / (paste.WORDS_PER_MINUTE / 60) + 4  # + the ending overview


def estimate(sec: float, res: str, rounds: int, cores: int, speed: dict) -> float:
    return sec * speed.get(res, COST[res]) * (1 + REVIEW * rounds) / cores + FIXED


def pick(sec: float, share: float, cores: int, speed: dict, res: str = "auto") -> tuple[str, int]:
    """The best size and review rounds whose estimate fits in `share` seconds (0 = no limit)."""
    ladder = [x for x in LADDER if res in ("auto", x[0])]
    for r, k in ladder:
        if not share or estimate(sec, r, k, cores, speed) <= share:
            return r, k
    return ladder[-1]


def learn(speed_file: Path, res: str, rounds: int, sec: float, took: float, cores: int) -> None:
    # shortcut: a topic resumed from saved shots looks fast; clamped to 0.5-3x the default, median of the last 5
    v = max(COST[res] * 0.5, min(COST[res] * 3, (took - FIXED) * cores / (sec * (1 + REVIEW * rounds))))
    data = read_json(speed_file, {}) or {}
    data[res] = (data.get(res, []) + [round(v, 2)])[-5:]
    write_json(speed_file, data)


def speeds(speed_file: Path) -> dict:
    return {r: sorted(v)[len(v) // 2] for r, v in (read_json(speed_file, {}) or {}).items() if v and r in COST}


def gate(item: dict) -> tuple[list[str], list[str]]:
    """(blocking problems, warnings) before a render: a missing script blocks; weak rules only warn."""
    from . import doctor, validate_plan  # noqa: PLC0415

    script, plan, _ = topic_files(item["slug"])
    if not script.is_file():
        return [f"no script: write plans/{item['slug']}/script.txt (docs/SCRIPT_GUIDE.md)"], []
    text = script.read_text(encoding="utf-8")
    fmt = next((item["extra"][i + 1] for i, a in enumerate(item["extra"][:-1]) if a == "--format"), "how_it_works")
    warn = []
    if fmt != "story":
        warn += [f"script: {k} {sc}/10" for k, (sc, _) in doctor.guide_score(text, fmt, False).items() if sc < 7]
    if plan.is_file():
        try:
            plan_data = __import__("json").loads(plan.read_text(encoding="utf-8"))
        except ValueError as exc:
            return [f"plan.json is not valid JSON ({exc})"], warn
        length = "long" if "--long" in item["extra"] else "short"
        _, problems, _ = validate_plan.check(plan_data, validate_plan.scene_texts(text, length))
        missing, weak = validate_plan.object_problems(plan_data)  # never a plain box in place of the real thing
        block = [p for p in problems if "scenes, the script has" in p] + missing + weak
        warn += [p for p in problems if p not in block]
        return block, warn
    return [], warn


def stop(proc: subprocess.Popen) -> None:
    """Stop a make run and everything it started (render helpers, FFmpeg): its whole process group."""
    for sig, wait in ((signal.SIGTERM, 30), (signal.SIGKILL, 10)):  # TERM first: half-written clips are deleted
        try:
            os.killpg(proc.pid, sig)
            proc.wait(timeout=wait)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            pass


def run_one(item: dict, res: str, rounds: int, out: Path, timeout: float, root: str) -> str:
    """'done', 'failed' or 'timed out'. The make run lives in its own process group and dies with this one."""
    script, plan, voice = topic_files(item["slug"])
    cmd = [sys.executable, "-m", "storyforge.make", "--script", str(script), "--res", res]
    cmd += ["--review-rounds", str(rounds), "--out", str(out / f"{item['slug']}.mp4")]
    cmd += ["--plan", str(plan)] if plan.is_file() else []
    cmd += ["--own-voice", str(voice)] if voice else []
    cmd += ["--root", root] if root else []
    log = out / "logs" / f"{item['slug']}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {shlex.join(cmd + item['extra'])}\n")
        f.flush()
        proc = media.popen(
            cmd + item["extra"], stdout=f, stderr=subprocess.STDOUT, cwd=config.REPO_DIR, start_new_session=True
        )
        try:
            code = proc.wait(timeout=timeout or None)
        except subprocess.TimeoutExpired:
            stop(proc)
            return "timed out"
        except BaseException:
            stop(proc)
            raise
    return "done" if code == 0 and media.good_video(out / f"{item['slug']}.mp4") else "failed"


def last_lines(log: Path, n: int = 3) -> str:
    try:
        lines = [ln for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except OSError:
        return ""
    bad = [ln for ln in lines if ln.lstrip().startswith(("❌", "Traceback", "RuntimeError", "Error"))]
    return " | ".join((bad or lines)[-n:])[:400]


def write_report(out: Path, state: dict) -> None:
    rows = ["| # | Topic | Status | Size | Length | Minutes | Notes |", "|---|---|---|---|---|---|---|"]
    for i, (slug, t) in enumerate(state["topics"].items(), 1):
        notes = "; ".join(t.get("blocked") or []) or t.get("error", "") or "; ".join(t.get("warnings", [])[:3])
        rows.append(
            f"| {i} | {slug} | {t['status']} | {t.get('res', '')} | {t.get('length', '')} | "
            f"{t.get('minutes', '')} | {notes.replace('|', '/')} |"
        )
    write_json(out / "batch.json", state)
    tmp = out / "batch.md.tmp"
    tmp.write_text("# Batch\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
    os.replace(tmp, out / "batch.md")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m storyforge.batch", description="Topics file → finished videos")
    ap.add_argument("topics", type=Path, help="one topic per line; each has plans/<slug>/script.txt")
    ap.add_argument("--out", type=Path, default=config.REPO_DIR / "work" / "out", help="where videos go")
    ap.add_argument("--budget", type=float, default=0, help="minutes for this whole run (0 = no limit)")
    ap.add_argument("--res", default="auto", choices=["auto", "480p", "720p", "1080p"], help="auto = budget picks")
    ap.add_argument("--check", action="store_true", help="only check every topic and list what to fix")
    ap.add_argument("--root", default="", help="work folder for episodes (default: work/)")
    args = ap.parse_args(argv)
    from .make import stop_cleanly_on_term  # noqa: PLC0415
    from .messages import FriendlyError  # noqa: PLC0415
    from .pipeline import lock_folder  # noqa: PLC0415

    stop_cleanly_on_term()
    config.init(args.root or None)
    try:
        items = read_topics(args.topics)
        lock_folder(args.out, "A batch in this folder is already running")
    except (OSError, FriendlyError) as exc:
        print(f"❌ {exc}")
        return 2
    if not items:
        print(f"❌ {args.topics} has no topics. Write one topic per line.")
        return 2
    state = read_json(args.out / "batch.json", {}) or {}
    state.setdefault("topics", {})
    state["topics"] = {it["slug"]: state["topics"].get(it["slug"], {"status": "waiting"}) for it in items}
    cores, start, speed_file = config.cpu_count(), time.time(), config.get().root / "speed.json"
    print(f"📋 {len(items)} topics, {cores} CPU core(s)" + (f", {args.budget:.0f} min budget" if args.budget else ""))

    todo = []
    for n, it in enumerate(items, 1):
        t = state["topics"][it["slug"]]
        if t["status"] == "done" and media.good_video(args.out / f"{it['slug']}.mp4"):
            print(f"✅ {n}/{len(items)} {it['slug']}: already made")
            continue
        block, warn = gate(it)
        t.update(blocked=block, warnings=warn, status="blocked" if block else "waiting")
        print(
            f"{'❌' if block else '🔍'} {n}/{len(items)} {it['slug']}: "
            + ("; ".join(block) or "ready")
            + (f" ({len(warn)} warning(s) in batch.md)" if warn and not block else "")
        )
        if not block:
            todo.append(it)
    write_report(args.out, state)
    if args.check:
        return 1 if any(t["status"] == "blocked" for t in state["topics"].values()) else 0

    for attempt in (1, 2):  # a second go for what failed or ran out of time: it resumes from the saved shots
        for k, it in enumerate(todo):
            t = state["topics"][it["slug"]]
            if t["status"] == "done" or (attempt == 2 and t["status"] not in ("failed", "timed out")):
                continue
            script, _, voice = topic_files(it["slug"])
            sec = video_seconds(script, voice)
            left = args.budget * 60 - (time.time() - start) if args.budget else 0
            if args.budget and left < 60:
                print(f"⏰ The budget is used up: {it['slug']} waits for the next run (same command).")
                break
            share = left / len([x for x in todo[k:] if state["topics"][x["slug"]]["status"] != "done"]) if left else 0
            res, rounds = (
                (t["res"], t["rounds"])
                if attempt == 2 and "res" in t
                else pick(sec, share, cores, speeds(speed_file), args.res)
            )
            est = estimate(sec, res, rounds, cores, speeds(speed_file))
            timeout = max(left, 0) or est * 4  # no budget: only a hang is stopped
            t.update(status="making", res=res, rounds=rounds, length=f"{sec:.0f}s", attempt=attempt)
            write_report(args.out, state)
            print(f"🎬 {it['slug']}: {res}, {rounds} review round(s), about {est / 60:.0f} min")
            took = time.time()
            t["status"] = run_one(it, res, rounds, args.out, timeout, args.root)
            took = time.time() - took
            t["minutes"] = round(took / 60, 1)
            t["error"] = "" if t["status"] == "done" else last_lines(args.out / "logs" / f"{it['slug']}.log")
            if t["status"] == "done" and attempt == 1:
                learn(speed_file, res, rounds, sec, took, cores)
            write_report(args.out, state)
            print(
                ("✅" if t["status"] == "done" else "❌")
                + f" {it['slug']}: {t['status']} in {t['minutes']} min"
                + (f" → {args.out / (it['slug'] + '.mp4')}" if t["status"] == "done" else f" ({t['error']})")
            )
    done = sum(t["status"] == "done" for t in state["topics"].values())
    print(f"📦 {done}/{len(items)} videos in {args.out} (table: {args.out / 'batch.md'})")
    return 0 if done == len(items) else 1


if __name__ == "__main__":
    raise SystemExit(main())
