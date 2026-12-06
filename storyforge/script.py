"""Your script → scenes. Claude writes the script in the session (docs/SCRIPT_GUIDE.md).

Script format:
    [TITLE] How cow poop becomes electricity
    [STYLE] clean low poly farm (optional)
    [SCENE] what we see in this shot
    NARRATOR: what is said in this shot
Several scripts separated by a line of ===== = batch mode.
"""

from __future__ import annotations

import re

from . import beats, paste
from .messages import FriendlyError, Timer
from .paste import NARRATOR
from .project import Episode, EpisodeOptions, Series


def normalize_script(raw: dict, opts: EpisodeOptions) -> dict:
    scenes = []
    for i, sc in enumerate(raw.get("scenes") or []):
        lines = [
            {"speaker": str(ln.get("speaker") or NARRATOR), "text": re.sub(r"\s+", " ", str(ln["text"])).strip()}
            for ln in sc.get("lines", [])
            if str(ln.get("text", "")).strip()
        ]
        if not lines:
            continue
        scenes.append(
            {
                "id": f"s{len(scenes) + 1:02d}",
                "lines": lines,
                "narration": " ".join(x["text"] for x in lines),
                "visual": str(sc.get("visual") or "").strip(),
                "chapter": str(sc.get("chapter") or "").strip(),
                "kind": "hook" if i == 0 else "scene",
            }
        )
    if scenes:
        scenes[-1]["kind"] = "cliffhanger" if len(scenes) > 1 else "hook"
    first = scenes[0]["narration"] if scenes else ""
    return {
        "title": str(raw.get("title") or "Untitled").strip(),
        "language": raw.get("language", "en"),
        "length": opts.length,
        "style": str(raw.get("style") or "").strip(),
        "scenes": scenes,
        "hook_text": beats.hook_text(first, raw.get("language", "en")),
        "thumbnail_text": " ".join(str(raw.get("title") or "").split()[:4]),
        "music_mood": _explainer_mood(" ".join(s["narration"] for s in scenes)),
        "summary": " ".join(" ".join(s["narration"] for s in scenes).split()[:60]),
        "cliffhanger": scenes[-1]["narration"] if scenes else "",
        "text": raw.get("text", ""),
    }


def _explainer_mood(text: str) -> str:
    """Music for an explainer: the curious 'explainer' bed by default, tense or dark only when the story is."""
    m = beats.guess_mood(text, "explainer")
    return m if m in ("tense", "dark", "action", "epic", "sad", "mysterious") else "explainer"


def script_from_text(series: Series, episode: Episode, opts: EpisodeOptions, text: str, rep) -> dict:
    """Read your script, split it into scenes and save it."""
    from .characters import add_character, set_description  # noqa: PLC0415

    rep.step("📝 Reading your script")
    with Timer():
        parsed = paste.parse_lines(text)
    if not parsed["blocks"]:
        raise FriendlyError(
            "I couldn't find any story lines in your script.",
            "Paste the text (NARRATOR: lines, with [SCENE] lines for the shots), then run again.",
        )
    warning = paste.length_warning(text, opts.length)
    if warning:
        rep.warn("📏 " + warning)
        rep.record("warn", "Script length", warning.split(".")[0])
    for c in parsed.get("characters", []):
        set_description(series, c["name"].title() if paste.LATIN.search(c["name"]) else c["name"], c["description"])
    for sp in parsed["speakers"]:
        if series.character(sp) is None:
            add_character(series, sp.title() if paste.LATIN.search(sp) else sp)
    scenes = paste.to_scenes(parsed, opts.length)
    words = " ".join(ln["text"] for sc in scenes for ln in sc["lines"]).split()
    title = parsed["title"] or " ".join(words[:6]).rstrip(".,!?؟") + "…"
    raw = {
        "title": title,
        "language": parsed["language"],
        "scenes": scenes,
        "style": parsed.get("style", ""),
        "text": text,
    }
    script = normalize_script(raw, opts)
    if parsed["language"] not in opts.languages:
        opts.languages = [parsed["language"]]
    series.save()
    episode.save_options(opts)
    save_script(episode, script)
    rep.ok(f"Script ready: “{title}”, {len(script['scenes'])} scenes")
    rep.record("ok", "Script", f"{len(script['scenes'])} scenes")
    return script


def save_script(episode: Episode, script: dict) -> None:
    episode.save_script(script)
    episode.script_md_path.write_text(script.get("text") or to_text(script), encoding="utf-8")


def to_text(script: dict) -> str:
    """The script back in the paste format."""
    lines = [f"[TITLE] {script.get('title', '')}"]
    if script.get("style"):
        lines.append(f"[STYLE] {script['style']}")
    for sc in script["scenes"]:
        if sc.get("chapter"):
            lines.append(f"[CHAPTER] {sc['chapter']}")
        lines.append(f"[SCENE] {sc.get('visual', '')}".rstrip())
        lines += [f"{ln['speaker']}: {ln['text']}" for ln in sc["lines"]]
    return "\n".join(lines) + "\n"
