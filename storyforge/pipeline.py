"""Runs every step in order and skips work that is already finished (resume after a disconnect).

script → (scene plan ∥ voiceover) → timing → 3D render of every scene (keyword captions burned in)
→ music + sound design → join without re-encoding → thumbnail + title/description/hashtags/chapters.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path

from . import beats, captions, characters, config, formats, paste, publish, render, script
from .audio import music, tts
from .messages import FriendlyError, Reporter, Timer
from .paste import NARRATOR
from .project import Episode, EpisodeOptions, Series, dims, fingerprint, read_json, write_json

LEAD, TAIL, LAST_TAIL, MIN_SCENE = 0.08, 0.22, 0.6, 1.6  # seconds: short gaps between scenes
TAIL_3D = 0.5  # explainers: half a second after each shot's line, so the animation finishes before the camera moves
MIN_SCENE_3D = 3.0  # explainers and documentaries: no shot shorter than this (no jumpy cuts)
END_CARD = 1.6
SPEAKER_GAP, REVEAL_PAUSE = 0.2, 0.55  # pause between speakers / before a reveal
CHARACTER_SPEED = 1.05


def split_for_pauses(text: str) -> list[str]:
    """Split before sentences with a reveal, so a short dramatic pause can go there."""
    sents = [x for x in re.split(r"(?<=[.!?؟…])\s+", (text or "").strip()) if x.strip()]
    out: list[str] = []
    for k, s in enumerate(sents):
        if out and k > 0 and beats.has_any(s, beats.STRONG_REVEAL):
            out.append(s)
        elif out:
            out[-1] += " " + s
        else:
            out.append(s)
    return out or [text]


def file_sig(path: Path | None) -> str:
    if not path or not Path(path).exists():
        return ""
    st = Path(path).stat()
    return f"{st.st_size}-{int(st.st_mtime)}"


MAX_SFX_SECONDS = music.MAX_SFX_SECONDS
BIG_MOMENTS = {"snap": "snap", "clamp": "clamp", "drop": "thud", "shake": "thud"}  # one soft sound each
FULL_SOUNDS = {
    "spin": "hum",
    "flow": "pour",
    "fill": "pour",
    "drain": "pour",
    "bubbles": "bubbles",
    "sparks": "zap",
    "light_on": "click",
    "appear": "pop",
    "alarm": "alarm_hum",
    "smoke": "steam",
    "cutaway": "low_whoosh",
}


def sound_events(level: str, tl: dict, plan: dict, lang: str, reveals: list) -> list[tuple]:
    """Which sound effects play when: [(seconds, name, max seconds)].
    off: none (voice + soft music). subtle (default): a gentle whoosh when the camera flies to the next shot, and ONE
    short soft sound for each big moment (a rope snaps, brakes clamp, something heavy lands). full: also short machine
    sounds when something starts (a motor hum, pouring, a click), booms on reveals and a riser before the end.
    Nothing loops: every sound is a one-shot of at most 2 s, so nothing hums under the voice the whole time."""
    if level == "off":
        return []
    out = []
    world = None
    if plan.get("scenes"):
        from .world.scene import World  # noqa: PLC0415

        world = World(plan, tl, (1080, 1920), lang)
    for k, info in enumerate(tl["scenes"][1:], 1):  # the camera flies to the next shot (no whoosh on a hard cut)
        if world is not None and k < len(world.scenes) and world.flight(k) <= 0:
            continue
        if all(abs(info["start"] - r) > 0.6 for r in reveals) or level == "subtle":
            out.append((round(max(0.0, info["start"] - 0.1), 3), "low_whoosh", 0))
    if world is not None:
        seen = set()
        for e in world.events:
            snd = BIG_MOMENTS.get(e.do)
            if level == "full" and not snd:
                snd = FULL_SOUNDS.get(e.do)
                if e.do == "move" and any(p.kind == "wheel" for p in world.groups[e.oid][0].model.parts):
                    snd = "rumble"  # a vehicle drives off
            if not snd or (snd, e.scene) in seen:
                continue  # one of each kind per shot (5 houses lighting up = one click)
            if any(abs(e.start - t0) < 1.0 and n not in ("low_whoosh",) for t0, n, _ in out):
                continue  # one sound per moment
            seen.add((snd, e.scene))
            at = e.start + (0.25 if e.do == "snap" else 0.0)
            out.append((round(at, 3), snd, MAX_SFX_SECONDS if snd in music.LOOPED else 0))
    if level == "full":
        for r in reveals:
            out.append((round(max(0.0, r - 0.02), 3), "boom", 0))
        if len(tl["scenes"]) > 1:
            out.append((round(max(0.0, tl["scenes"][-1]["start"] - 2.55), 3), "soft_riser", 0))
    if tl.get("end", {}).get("kind") == "overview":  # up to the overview, and back down to shot 1
        out.append((round(tl["end"]["start"], 3), "low_whoosh", 0))
        out.append((round(tl["total"] - 1.0, 3), "low_whoosh", 0))
    return sorted(out)


def thumb_shot(plan: dict, script: dict) -> int:
    """The thumbnail's shot: the one whose line says what the title asks about (the hot back, the snapping rope),
    then the busiest one (actions, labels); shot 1 only if it clearly wins."""
    title = set(re.findall(r"\w{3,}", str(script.get("title", "")).lower())) - beats.STOP
    lines = [str(s.get("narration", "")).lower() for s in script.get("scenes", [])]

    def score(i: int) -> int:
        said = title & set(re.findall(r"\w{3,}", lines[i])) if i < len(lines) else set()
        sc = plan["scenes"][i]
        return 3 * len(said) + len(sc["actions"]) + 2 * len(sc["labels"]) - (3 if i == 0 else 0)

    return max(range(len(plan["scenes"])), key=score) if plan.get("scenes") else 0


class Pipeline:
    def __init__(self, series: Series, episode: Episode, rep: Reporter, opts: EpisodeOptions | None = None):
        self.series, self.ep, self.rep = series, episode, rep
        self.opts = opts or episode.load_options()
        try:  # designed objects (recipes) must be known before any plan is read
            from .world import builder  # noqa: PLC0415

            builder.load_all()
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ basics
    @property
    def script(self) -> dict:
        sc = self.ep.load_script()
        if not sc or not sc.get("scenes"):
            raise FriendlyError("This episode has no script yet.", "Paste a script or type a topic on step 1.")
        return sc

    def out_size(self, fmt: str) -> tuple[int, int]:
        return dims(fmt, self.opts.resolution)

    def voice_choice(self, lang: str) -> dict:
        """The narrator at a calm pace (about 160 words a minute: tts.base_speed; stories a little faster). Word
        times come from the engine, so captions stay in sync."""
        c = tts.parse_voice("own:you" if self.opts.own_voice else self.series.data.get("voices", {}).get(lang), lang)
        own = c.get("engine") == "own"
        c["speed"] = 1.0 if own else round(paste.narrator_speed(self.video_format()) * tts.base_speed(c), 2)
        return c

    def narrator_value(self, lang: str) -> str:
        v = self.series.data.get("voices", {}).get(lang)
        return (
            v if isinstance(v, str) and v else f"{tts.DEFAULT_VOICE[lang]['engine']}:{tts.DEFAULT_VOICE[lang]['voice']}"
        )

    def voice_for(self, speaker: str, lang: str) -> dict:
        if speaker in (None, "", NARRATOR):
            return self.voice_choice(lang)
        c = dict(characters.voice_for(self.series, speaker, lang, self.narrator_value(lang)))
        c["speed"] = CHARACTER_SPEED
        return c

    def scene_speech(self, sc: dict, lang: str) -> list[tuple[str, dict, float]]:
        """What is said in a scene, by which voice, and the pause before it: [(text, voice, pause), ...].

        A short dramatic pause comes before a sentence with a reveal ("that's when…", "it was never…").
        """
        if lang == self.script.get("language", "en") and sc.get("lines"):
            groups: list[list[str]] = []
            for ln in sc["lines"]:  # consecutive lines by the same speaker are spoken in one go
                if groups and groups[-1][0] == ln["speaker"]:
                    groups[-1][1] += " " + ln["text"]
                else:
                    groups.append([ln["speaker"], ln["text"]])
            items = [(text, self.voice_for(speaker, lang)) for speaker, text in groups if text.strip()]
        else:
            text = sc["narration"] if lang == "en" else sc.get("narration_fa", "")
            items = [(text, self.voice_choice(lang))] if text.strip() else []
        out = []
        for text, voice in items:
            for j, chunk in enumerate(paste.PAUSE.split(text)):  # [PAUSE] after a reveal: the voice stops a moment
                if not chunk.strip():
                    continue
                for k, piece in enumerate(split_for_pauses(chunk.strip())):
                    gap = paste.PAUSE_SECONDS if (j and not k) else (REVEAL_PAUSE if k else SPEAKER_GAP)
                    out.append((piece, voice, gap))
        return out

    def voices(self, lang: str) -> None:
        sc_all = self.script["scenes"]
        choice = self.voice_choice(lang)
        speech = []
        for i, sc in enumerate(sc_all, 1):
            parts = self.scene_speech(sc, lang)
            if not parts:
                raise FriendlyError(
                    f"Scene {i} has no {'Farsi ' if lang == 'fa' else 'English '}text.",
                    f"Add it on the Script step (line '{'Farsi' if lang == 'fa' else 'English'}:'), "
                    "or turn that language off.",
                )
            speech.append(parts)
        texts = [" ".join(t for t, _, _ in parts) for parts in speech]
        adir = self.ep.audio_dir(lang)
        if choice["engine"] == "own":
            rec = self.ep.own_voice_path(lang)
            if rec is None:
                raise FriendlyError(
                    "You chose your own voice but no recording is uploaded.",
                    f"Put it here (one file for the whole episode): {adir / 'own_voice.m4a'}.",
                )
            fp = fingerprint(texts, file_sig(rec))
            if all(self.ep.state.fresh(f"voice:{lang}:{sc['id']}", fp, [adir / f"{sc['id']}.wav"]) for sc in sc_all):
                return
            self.rep.step("🎙️ Cutting your recording into scenes")
            method, parts = tts.split_own_recording(rec, texts, lang, adir)
            for sc, (wav, words) in zip(sc_all, parts):
                shutil.move(str(wav), adir / f"{sc['id']}.wav")
                write_json(adir / f"{sc['id']}.json", {"words": words, "engine": "your voice"})
                self.ep.state.done(f"voice:{lang}:{sc['id']}", fp, engine="your voice")
            self.rep.ok(f"Your recording is split into {len(parts)} scenes ({method})")
            self.rep.record("ok", f"Voice ({lang})", f"your voice, {method}")
            return
        self._tts_voices(lang, sc_all, speech, adir)

    def _tts_voices(self, lang: str, sc_all: list, speech: list, adir: Path) -> None:
        # Check every voice ONCE (a blocked download stops here with its URL), so no scene is left silent.
        resolved = {}
        for parts in speech:
            for _, ch, _ in parts:
                key = (ch.get("engine"), ch.get("voice"))
                if key not in resolved:
                    resolved[key] = tts.resolve(lang, ch, self.rep)

        def fp_of(parts):
            return fingerprint(
                [(t, resolved[(c.get("engine"), c.get("voice"))], c.get("speed"), round(g, 2)) for t, c, g in parts]
            )

        todo = [
            (i, sc, parts)
            for i, (sc, parts) in enumerate(zip(sc_all, speech), 1)
            if not self.ep.state.fresh(f"voice:{lang}:{sc['id']}", fp_of(parts), [adir / f"{sc['id']}.wav"])
        ]
        if not todo:
            return
        voices_used = sorted({tts.label(*v) for v in resolved.values()})
        self.rep.step(
            f"🗣️ Voiceover ({'Farsi' if lang == 'fa' else 'English'}, {len(todo)} scenes, "
            f"{len(voices_used)} voice{'s' if len(voices_used) > 1 else ''}, narrator "
            f"{paste.narrator_speed(self.video_format()):g}x speed)"
        )
        engines = set()
        for i, sc, parts in todo:
            self.rep.check_stop()
            with Timer() as t:
                used, words = tts.speak_lines(parts, lang, adir / f"{sc['id']}.wav", self.rep)
            write_json(adir / f"{sc['id']}.json", {"words": words, "engine": ", ".join(used)})
            self.ep.state.done(f"voice:{lang}:{sc['id']}", fp_of(parts), engine=", ".join(used))
            engines.update(used)
            if i == 1 or i % 10 == 0 or i == len(sc_all):
                self.rep.ok(f"Scene {i}/{len(sc_all)} voice ({', '.join(used)}, {t.label})")
        self.rep.record("ok", f"Voice ({lang})", ", ".join(sorted(engines)))

    def all_voices(self) -> None:
        for lang in self.opts.languages:
            self.voices(lang)

    # ------------------------------------------------------------------ the 3D scene plan
    def scene_plan(self, force: bool = False) -> dict:
        """Script → scene plan (AI, checked and repaired). Saved as plan.json; reused while the script is the same."""
        from .world import plan as P  # noqa: PLC0415
        from .world import planner  # noqa: PLC0415
        from .world.scene import freeze_layout  # noqa: PLC0415

        sc = self.script
        texts = [s["narration"] for s in sc["scenes"]]
        fp = fingerprint(texts, [s.get("visual", "") for s in sc["scenes"]], self.opts.length, "plan-1")
        plan = self.ep.load_plan()
        if plan and not force and self.ep.state.fresh("plan", fp, [self.ep.plan_path]):
            return plan
        self.rep.step("🧭 Scene plan (the 3D world and every shot)")
        with Timer() as t:
            plan, provider, fixes = planner.make_plan(sc, self.opts.length, self.rep)
        plan["format"] = self.video_format()  # explainers: calm cameras; stories: faster cuts
        freeze_layout(plan)
        self.ep.save_plan(plan)
        (self.ep.dir / "plan.md").write_text(P.summary(plan), encoding="utf-8")
        self.ep.state.done("plan", fp, provider=provider, fixes=fixes)
        n_obj = sum(o["count"] for o in plan["objects"])
        self.rep.ok(
            f"Plan by {provider}: {len(plan['areas'])} areas, {n_obj} objects, {len(plan['scenes'])} shots ({t.label})"
        )
        if fixes:
            self.rep.info(
                f"🔧 Auto-fixed {len(fixes)} thing(s) in the plan: "
                + "; ".join(fixes[:4])
                + (" …" if len(fixes) > 4 else "")
            )
        self.rep.record("ok" if "no AI" not in provider else "warn", "Scene plan", provider)
        return plan

    def save_plan(self, plan: dict) -> dict:
        """Your edited plan (or a fixed scene): checked, saved, kept until the script changes."""
        from .world import plan as P  # noqa: PLC0415
        from .world.scene import freeze_layout  # noqa: PLC0415

        sc = self.script
        plan = {**plan, "format": plan.get("format") or self.video_format()}
        try:  # a pasted plan may name new objects ("about": …): design them (or build them from the kit) first
            from .world import builder  # noqa: PLC0415

            plan = json.loads(json.dumps(plan))
            builder.ensure_objects(plan, self.rep)
        except Exception:  # noqa: BLE001
            pass
        plan, fixes = P.validate(plan, [s["narration"] for s in sc["scenes"]])
        freeze_layout(plan)  # new areas get a fixed place too
        self.ep.save_plan(plan)
        (self.ep.dir / "plan.md").write_text(P.summary(plan), encoding="utf-8")
        fp = fingerprint(
            [s["narration"] for s in sc["scenes"]],
            [s.get("visual", "") for s in sc["scenes"]],
            self.opts.length,
            "plan-1",
        )
        self.ep.state.done("plan", fp, provider="edited", fixes=fixes)
        return plan

    # ------------------------------------------------------------------ timing
    def timeline(self, lang: str) -> dict:
        """Every scene lasts exactly as long as its voice (plus a short breath)."""
        adir = self.ep.audio_dir(lang)
        scenes, words, t = [], [], 0.0
        sc_all = self.script["scenes"]
        story = self.video_format() == "story"  # stories cut fast; 3D explainers breathe (the action finishes)
        for i, sc in enumerate(sc_all):
            x, sr = tts.read_wav(adir / f"{sc['id']}.wav")
            vlen = len(x) / sr
            tail = LAST_TAIL if i == len(sc_all) - 1 else (TAIL if story else TAIL_3D)
            said = " ".join(ln.get("text", "") for ln in sc.get("lines", [])) or sc.get("narration", "")
            if re.search(r"\[\s*PAUSE\s*\]\W*$", said, re.I):  # a pause after the last words: hold the picture
                tail += paste.PAUSE_SECONDS
            dur = render.snap(max(MIN_SCENE if story else MIN_SCENE_3D, LEAD + vlen + tail))
            scenes.append({"id": sc["id"], "start": round(t, 3), "dur": round(dur, 3), "voice": round(vlen, 3)})
            for w in (read_json(adir / f"{sc['id']}.json", {}) or {}).get("words", []):
                words.append({"w": w["w"], "s": round(t + LEAD + w["s"], 3), "e": round(t + LEAD + w["e"], 3)})
            t += dur
        from .world.scene import END_OVERVIEW  # noqa: PLC0415

        # explainers end on an overview of the whole system that flies back to shot 1 (the video loops);
        # "Part X" end cards are only for story series (option)
        card = formats.end_card(self.video_format(), self.opts.end_card)  # only stories: "Part X"
        end = render.snap(END_CARD if card else END_OVERVIEW)
        total = round(t + end, 3)
        tl = {
            "scenes": scenes,
            "words": words,
            "total": total,
            "end": {"start": round(t, 3), "dur": end, "kind": "card" if card else "overview"},
            "beats": beats.find_beats(words, total, self.opts.length),
        }
        tl["pace"] = round(tts.pace([w for w in words if w["e"] > w["s"]]), 1)
        own = self.voice_choice(lang).get("engine") == "own"  # a real person's recording is never blocked
        if tl["pace"] > tts.PACE_FAIL and not own:  # a rushed synthetic voice: nobody follows 190 words a minute
            raise FriendlyError(
                f"The narration is too fast: {tl['pace']:.0f} words a minute while speaking (the limit is "
                f"{tts.PACE_FAIL}, the target {tts.PACE[0]}-{tts.PACE[1]}).",
                "Use a calmer voice (--voice kokoro:bm_fable) or shorter sentences, then make the video again.",
            )
        self.rep.ok(f"🗣️ Pace {tl['pace']:.0f} words a minute while speaking (target {tts.PACE[0]}-{tts.PACE[1]})")
        write_json(adir / "timeline.json", tl)
        return tl

    # ------------------------------------------------------------------ 3D render
    def keyword_items(self, world) -> list[dict]:
        items = []
        for i, sc in enumerate(world.scenes):
            for k in sc["plan"]["keywords"]:
                st = sc["start"] + world.at_time(i, k.get("at"), 0.15)
                items.append({"text": k["text"], "kind": k["kind"], "start": st, "end": sc["end"]})
        return items

    def scene_fp(self, plan: dict, tl: dict, i: int, size, extra="") -> str:
        """What a scene clip depends on: the objects it can show (their areas, earlier lasting changes and when they
        first appear), this shot's actions, labels and keywords, this camera and the one before, and the timing.
        So fixing one shot re-renders that shot (and the ones that really show the change), not the whole video."""
        from .world.plan import relevant_objects  # noqa: PLC0415
        from .world.scene import PERSIST  # noqa: PLC0415
        from .world.video import RENDER_VERSION  # noqa: PLC0415

        sc = plan["scenes"]
        rel = relevant_objects(plan, i)
        objs = [o for o in plan["objects"] if o["id"] in rel]
        areas = [a for a in plan["areas"] if a["id"] in {o["area"] for o in objs}]
        lasting = [a for s in sc[:i] for a in s["actions"] if a["do"] in PERSIST and a["target"].split(".")[0] in rel]
        first_seen = {}  # an object that 'appears' later is hidden until then, even in earlier shots
        for s in sc:
            for a in s["actions"]:
                oid = a["target"].split(".")[0]
                if oid in rel and (
                    a["do"] in ("appear", "disappear") and oid not in first_seen or a["do"] == "show_part"
                ):
                    first_seen.setdefault(a["target"] if a["do"] == "show_part" else oid, a["do"])
        return fingerprint(
            areas,
            objs,
            lasting,
            sorted(first_seen.items()),
            sc[i]["actions"],
            [s["camera"] for s in sc[max(0, i - 1) : i + 1]],
            sc[i]["labels"],
            sc[i]["keywords"],
            [plan.get(k) for k in ("hud", "countdown", "choice")],  # overlays on every shot
            tl["scenes"][max(0, i - 1) : i + 1],
            [
                w
                for w in tl["words"]
                if tl["scenes"][i]["start"] <= w["s"] < tl["scenes"][i]["start"] + tl["scenes"][i]["dur"]
            ],
            size,
            self.opts.captions,
            RENDER_VERSION,
            extra,
        )

    def render_clips(
        self, lang: str, fmt: str, tl: dict, plan: dict, only: list[int] | None = None, progress=(0.0, 1.0)
    ) -> list[Path]:
        from .world import video  # noqa: PLC0415
        from .world.labels import LabelMaker  # noqa: PLC0415
        from .world.scene import World  # noqa: PLC0415

        size = self.out_size(fmt)
        lang_plan = plan
        world = World(lang_plan, tl, size, lang)
        n = len(world.scenes)
        items = [("end", tl["end"]["start"], tl["end"]["start"] + tl["end"]["dur"])]
        items = [
            (s["id"], world.scenes[k]["start"], world.scenes[k]["end"]) for k, s in enumerate(self.script["scenes"])
        ] + items
        events = []
        words_mode = formats.get(self.video_format())["captions"] == "words"
        if self.opts.captions and words_mode:  # story: single big words, red key words
            events = captions.caption_events(tl["words"], size, fmt, lang, accent="red", total=tl["total"], single=True)
        elif self.opts.captions:  # explainers and documentaries: 2-4 karaoke words low + one big wow keyword on top
            subs = [e for e in captions.subtitle_events(tl["words"], size, lang, tl["total"]) if not world.card_at(e)]
            events = captions.keyword_events(self.keyword_items(world), size, lang, tl["total"]) + subs
        head = (
            captions.header(size, fmt, lang, style="pop", accent="red")
            if words_mode
            else captions.two_layer_header(size, fmt, lang)
        )
        outs, todo = [], []
        for k, (cid, t0, t1) in enumerate(items):
            out = self.ep.clip_path(cid, fmt, lang)
            outs.append(out)
            ev = captions.slice_events(events, t0, t1) if cid != "end" else []
            ass_text = captions.to_text(head, ev) if ev else ""
            card = self.end_card_text(lang) if cid == "end" else ""
            fp = (
                self.scene_fp(plan, tl, k, size, ass_text)
                if cid != "end"
                else fingerprint(plan, tl["end"], tl["scenes"][-1], size, card, video.RENDER_VERSION)
            )
            key = f"clip:{cid}:{fmt}:{lang}"
            if only is not None and k not in only and self.ep.state.fresh(key, None, [out]):
                continue
            if self.ep.state.fresh(key, fp, [out]):
                continue
            vf = ""
            if ass_text:
                ass = self.ep.captions_dir() / f"{lang}_{fmt}_{cid}.ass"
                ass.write_text(ass_text, encoding="utf-8")
                vf = captions.ass_filter(ass)
            todo.append((k, cid, t0, t1, out, vf, card, key, fp))
        if not todo:
            return outs
        a, b = progress
        count = len(todo)

        def finished(item, took: str) -> None:
            k, cid, t0, t1, _out, _vf, card, key, fp = item
            self.ep.state.done(key, fp, frames=int(round((t1 - t0) * video.FPS)))
            label = ("End card" if card else "Overview of the whole system") if cid == "end" else f"Scene {k + 1}/{n}"
            self.rep.ok(f"{label} ({t1 - t0:.1f} s video, {took})")
            j = count - len(todo)  # the caller removed `item` from todo first
            self.rep.progress(a + (b - a) * j / count, f"3D render {j}/{count}")

        helpers = min(config.workers(), len(todo))
        if helpers > 1:
            self.rep.step(f"🎬 3D render ({fmt.replace('x', ':')}, {len(todo)} clip(s), {helpers} helper processes)")
            todo = self.render_in_helpers(todo, plan, tl, size, lang, helpers, finished)
            if not todo:
                self.rep.record("ok", "3D render", f"{helpers} processes")
                return outs
        renderer, rsize, how = video.make_renderer(size)
        try:
            if tuple(rsize) != tuple(size):  # drawn smaller on a CPU: labels must be placed in the pixels drawn
                world = World(lang_plan, tl, rsize, lang)
            world.upload(renderer)
            labels = LabelMaker((renderer.W, renderer.H), lang)
            self.rep.step(
                f"🎬 3D render ({fmt.replace('x', ':')}, {len(todo)} clip(s), {how}, encoder {config.video_encoder()})"
            )
            while todo:
                item = todo[0]
                self.rep.check_stop()
                _k, cid, t0, t1, out, vf, card, _key, _fp = item
                with Timer() as tm:
                    video.render_span(
                        world,
                        renderer,
                        labels,
                        t0,
                        t1,
                        out,
                        size,
                        vf,
                        card={"text": card, "lang": lang} if card else None,
                        stop=lambda: self.rep.stop_requested,
                    )
                todo.pop(0)
                finished(item, tm.label)
            self.rep.record("ok", "3D render", how)
        finally:
            renderer.release()
        return outs

    def render_in_helpers(self, todo: list, plan: dict, tl: dict, size, lang: str, n: int, finished) -> list:
        """Draw the clips in n `python -m storyforge.world.render_worker` processes, one llvmpipe thread each
        (measured on 4 cores: 1.75x the frames per second of one process). Returns the clips still missing if a
        helper failed: those are drawn in this process instead, so a video is never lost."""
        import sys  # noqa: PLC0415

        from . import media  # noqa: PLC0415

        jobs: list[list] = [[] for _ in range(n)]
        for item in sorted(todo, key=lambda it: it[3] - it[2], reverse=True):  # longest first, to the least busy
            min(jobs, key=lambda jb: sum(it[3] - it[2] for it in jb)).append(item)
        s = config.get()
        env = {
            **os.environ,
            "LP_NUM_THREADS": str(max(1, config.cpu_count() // n)),
            "STORYFORGE_HOME": str(s.root),
            "STORYFORGE_CACHE": str(s.cache),
        }
        folder = self.ep.dir / "render"
        procs = []
        for j, items in enumerate(jobs):
            spans = []
            for _k, _cid, t0, t1, out, vf, card, _key, _fp in items:
                out.unlink(missing_ok=True)  # an old clip must not look finished
                spans.append({"t0": t0, "t1": t1, "out": str(out), "vf": vf, "card": card})
            job = folder / f"job{j}_{lang}.json"
            write_json(job, {"plan": plan, "tl": tl, "size": list(size), "lang": lang, "spans": spans})
            log = (folder / f"job{j}_{lang}.log").open("w", encoding="utf-8")
            cmd = [sys.executable, "-m", "storyforge.world.render_worker", str(job)]
            procs.append((media.popen(cmd, env=env, cwd=config.REPO_DIR, stdout=log, stderr=log), log))
        start, pending = time.time(), list(todo)
        try:
            while pending:
                alive = any(p.poll() is None for p, _ in procs)
                for item in [it for it in pending if it[4].exists()]:  # a clip appears only when it is complete
                    pending.remove(item)
                    todo.remove(item)
                    finished(item, f"{time.time() - start:.0f} s since the start")
                if not alive:
                    break
                self.rep.check_stop()
                time.sleep(0.3)
        finally:
            for p, log in procs:
                if p.poll() is None:
                    p.kill()
                p.wait()
                log.close()
        if pending:
            logs = " ".join((folder / f"job{j}_{lang}.log").read_text(encoding="utf-8")[-300:] for j in range(n))
            self.rep.warn(f"⚠️ A render helper failed ({logs.strip()[-300:]}): drawing the rest here instead")
        return pending

    def end_card_text(self, lang: str) -> str:
        card = formats.end_card(self.video_format(), self.opts.end_card)
        return publish.end_card_text(self.ep.number, lang, self.opts.final_episode) if card else ""

    def video_format(self) -> str:
        """The format of this video (the user's choice, or guessed from the title and the first lines)."""
        if self.opts.video_format in formats.FORMATS:
            return self.opts.video_format
        try:
            sc = self.script or {}
        except FriendlyError:
            sc = {}
        text = " ".join([sc.get("title", "")] + [s.get("narration", "") for s in sc.get("scenes", [])[:2]])
        return formats.resolve(self.opts.video_format, text)

    def audio_mix(self, lang: str, tl: dict, plan: dict | None = None) -> tuple[Path, list[str], str]:
        """Voice + soft music + sound effects at the chosen level (sound_events). Nothing above 8 kHz, -14 LUFS."""
        sc = self.script
        plan = plan or {"scenes": []}
        mood = formats.music_mood(self.video_format(), self.opts.music_mood, sc.get("music_mood", ""))
        seed = characters.stable_seed(f"{self.series.slug}/{self.ep.number}/music")
        prev = [p.get("music", "") for p in self.series.previous_summaries(self.ep.number, 3)]
        pick = music.choose_music(mood, seed, avoid=prev)
        reveals = list(tl.get("beats", {}).get("reveal", []))
        level = self.opts.sfx
        events_spec = sound_events(level, tl, plan, lang, reveals)
        mix_path = self.ep.audio_dir(lang) / "mix.wav"
        fp = fingerprint(
            tl,
            pick.get("name"),
            events_spec,
            self.opts.music_volume,
            level,
            reveals,
            "sound-3d-4",
            [file_sig(self.ep.audio_dir(lang) / f"{s['id']}.wav") for s in sc["scenes"]],
        )
        credits = [pick["credit"]] if pick.get("credit") else []
        if self.ep.state.fresh(f"mix:{lang}", fp, [mix_path]):
            info = self.ep.state.info(f"mix:{lang}")
            return mix_path, info.get("credits", credits), pick["name"]
        self.rep.step("🎵 Music and sound design")
        n = int(tl["total"] * tts.SR)
        import numpy as np  # noqa: PLC0415

        voice = np.zeros(n, np.float32)
        for s, info in zip(sc["scenes"], tl["scenes"]):
            x, _ = tts.read_wav(self.ep.audio_dir(lang) / f"{s['id']}.wav")
            i0 = int((info["start"] + LEAD) * tts.SR)
            voice[i0 : i0 + len(x)] += x[: max(0, n - i0)]
        if pick["kind"] == "library":
            bed = music.load_audio(Path(pick["path"]))
            self.rep.ok(f"Music: {pick['name']} (your library)")
        else:
            bed = music.generate_music(mood, tl["total"], seed)
            self.rep.ok(f"Music: generated '{mood}' track (yours to use, no license needed)")
        env, hits = music.tension_envelope(tl["total"], reveals, hits=level == "full")
        events = []
        for at, name, max_sec in events_spec:
            audio, credit = music.get_sfx(name, seed)
            if credit and credit not in credits:
                credits.append(credit)
            events.append((at, audio, music.SFX_GAIN.get(name, 0.3), max_sec))
        for h in hits:
            events.append((h, music.make_sfx("boom", seed), 0.22, 0))
        mixed = music.mix(
            voice,
            tl["total"],
            bed,
            self.opts.music_volume,
            events,
            music_env=env,
            sfx_lowpass=3200 if level == "subtle" else 5000,
            sfx_duck=0.8 if level == "subtle" else 0.6,
        )
        raw = self.ep.audio_dir(lang) / "mix_raw.wav"
        music.write_stereo(raw, mixed)
        music.loudnorm(raw, mix_path)
        raw.unlink(missing_ok=True)
        self.ep.state.done(f"mix:{lang}", fp, credits=credits, music=pick["name"])
        self.rep.ok(f"Mixed: voice + music + {len(events)} sound(s), loudness -14 LUFS")
        self.rep.record("ok", "Music & sound", pick["name"])
        return mix_path, credits, pick["name"]

    # ------------------------------------------------------------------ final video
    def final_videos(self, plan: dict) -> list[Path]:
        sc = self.script
        outs = []
        jobs = [(lang, fmt) for lang in self.opts.languages for fmt in self.opts.formats]
        for j, (lang, fmt) in enumerate(jobs):
            base = 0.4 + 0.5 * j / len(jobs)
            span = 0.5 / len(jobs)
            self.rep.check_stop()
            tl = self.timeline(lang)
            label = f"{fmt.replace('x', ':')}, {'Farsi' if lang == 'fa' else 'English'}"
            with self.rep.timed(f"🎬 3D render ({label})"):
                clips = self.render_clips(lang, fmt, tl, plan, progress=(base, base + span * 0.85))
            with self.rep.timed(f"🎵 Music & sound ({'Farsi' if lang == 'fa' else 'English'})"):
                mix_path, credits, music_name = self.audio_mix(lang, tl, plan)
            out = self.ep.video_path(lang, fmt)
            fp = fingerprint([file_sig(c) for c in clips], file_sig(mix_path))
            key = f"video:{lang}:{fmt}"
            if not self.ep.state.fresh(key, fp, [out]):
                title = sc.get("title", "")
                with self.rep.timed(f"🔗 Join, no re-encoding ({label})"):
                    render.mux(clips, mix_path, out, tl["total"], title)
                self.ep.state.done(key, fp, credits=credits, music=music_name)
                self.rep.ok(f"{out.name} ({_mmss(tl['total'])} video, {len(clips)} clips joined without re-encoding)")
            outs.append(out)
            self.rep.progress(base + span)
        self.rep.record("ok", "Final video", f"{len(outs)} file(s)")
        return outs

    def thumbnails_and_text(self, plan: dict) -> dict:
        sc = self.script
        self.rep.step("🖼️ Thumbnail, titles, description, hashtags")
        thumbs = []
        best = thumb_shot(plan, sc)
        for lang in self.opts.languages:
            tl = read_json(self.ep.audio_dir(lang) / "timeline.json", None)
            if not tl:
                continue
            for fmt in self.opts.formats:
                try:
                    from .world import video  # noqa: PLC0415
                    from .world.labels import LabelMaker  # noqa: PLC0415
                    from .world.scene import World  # noqa: PLC0415

                    size = (1280, 720) if fmt == "16x9" else (1080, 1920)
                    renderer, rsize, _ = video.make_renderer(size)
                    clean = {
                        k: v for k, v in plan.items() if k not in ("hud", "countdown", "choice")
                    }  # no live counters
                    world = World(clean, tl, rsize, lang)
                    try:
                        world.upload(renderer)
                        s = world.scenes[best]
                        still = self.ep.dir / "stills" / f"thumb_{fmt}_{lang}.jpg"
                        video.render_still(
                            world,
                            renderer,
                            LabelMaker((renderer.W, renderer.H), lang),
                            s["start"] + s["dur"] * 0.7,
                            still,
                        )
                    finally:
                        renderer.release()
                    out = self.ep.export_dir / f"thumbnail_{lang}_{fmt}.jpg"
                    publish.make_thumbnail(
                        still, sc.get("thumbnail_text", ""), lang, size, out, badge=f"EP {self.ep.number}"
                    )
                    thumbs.append(out)
                except Exception as exc:  # noqa: BLE001 - a thumbnail must never stop the video
                    self.rep.warn(f"No thumbnail this time ({type(exc).__name__}). The video is fine.")
        credits, music_name = [], ""
        for key in self.ep.state.keys("mix:"):
            info = self.ep.state.info(key)
            credits += [c for c in info.get("credits", []) if c not in credits]
            music_name = info.get("music", music_name)
        cams = [(s.get("camera") or {}).get("move", "") for s in plan.get("scenes", [])]
        warnings = publish.variation_warnings(self.series, self.ep, sc, music_name, cams)
        chapters = {}
        if self.opts.length == "long":
            for lang in self.opts.languages:
                tl = read_json(self.ep.audio_dir(lang) / "timeline.json", None)
                if tl:
                    chapters[lang] = publish.make_chapters(sc, tl, lang)
        meta = publish.write_metadata(
            self.series,
            self.ep,
            sc,
            self.opts.languages,
            credits,
            self.opts.creator_note,
            self.rep,
            warnings=warnings,
            chapters=chapters,
        )
        for w in warnings:
            self.rep.warn(w)
        self.series.remember_episode(
            self.ep.number,
            title=sc.get("title", ""),
            summary=sc.get("summary", ""),
            cliffhanger=sc.get("cliffhanger", ""),
            music=music_name,
            cameras=cams,
        )
        self.rep.ok("metadata.md is ready in the export folder")
        self.rep.record("ok", "Thumbnail & text", ", ".join({m["provider"] for m in meta["languages"].values()}))
        return {"thumbnails": thumbs, "metadata": meta}

    # ------------------------------------------------------------------ all together
    def make_video(self, final: bool = True) -> dict:
        """Everything after the script. The voiceover is made at the same time as the scene plan."""
        import concurrent.futures  # noqa: PLC0415

        rep = self.rep
        rep.timings.clear()
        with Timer() as total:
            rep.progress(0.03, "Plan + voice")
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                t_voice = time.time()
                voice_job = pool.submit(self.all_voices)
                pool.submit(self._cc0_models)  # free CC0 models (sofas, stoves, street lights) into the cache, once
                try:
                    with rep.timed("🧭 Scene plan"):
                        plan = self.scene_plan()
                finally:
                    voice_job.result()
                with rep.timed_lock():
                    rep.timings.append(("🗣️ Voice (made at the same time)", time.time() - t_voice))
            if self.opts.quality_check:
                with rep.timed("🔍 Quality check"):
                    plan = self.quality_check(plan)
            videos = self.final_videos(plan)
            with rep.timed("🧐 Self-review"):
                plan, videos = self.self_review(plan, videos)
            rep.progress(0.95, "Thumbnail")
            with rep.timed("🖼️ Thumbnail & text"):
                extra = self.thumbnails_and_text(plan)
        report = [(n, round(sec, 1)) for n, sec in rep.timings if sec >= 0.05]
        rep.info("")
        rep.info("⏱ Timing report:")
        for line in rep.timing_report(total.seconds):
            rep.info("   " + line)
        result = {
            "videos": [str(v) for v in videos],
            "thumbnails": [str(t) for t in extra["thumbnails"]],
            "metadata": str(self.ep.export_dir / "metadata.md"),
            "contact_sheet": str(self.ep.export_dir / "contact_sheet.jpg"),
            "minutes": round(total.seconds / 60, 1),
            "computer": config.get().gpu.label,
            "length": self.opts.length,
            "timings": report,
        }
        write_json(self.ep.export_dir / "result.json", result)
        msg = f"Done in {total.label} on {config.get().gpu.label}. 📂 Your video is in {self.ep.export_dir}"
        if final:
            rep.done(result, msg)
        else:
            rep.ok(msg)
        return result

    def _cc0_models(self) -> None:
        try:
            from .world import imported  # noqa: PLC0415

            imported.fetch_all(self.rep)
        except Exception:  # noqa: BLE001  (no internet: the box-built pieces are used)
            pass

    def quality_check(self, plan: dict) -> dict:
        """🔍 Before rendering: one still per shot, local checks (subject in frame, camera not inside a wall, labels
        on screen and apart, nothing empty). Broken shots are fixed."""
        from .world import checker, video  # noqa: PLC0415
        from .world.labels import LabelMaker  # noqa: PLC0415
        from .world.scene import World  # noqa: PLC0415

        lang, fmt = self.opts.languages[0], self.opts.formats[0]
        tl = self.timeline(lang)
        fp = fingerprint(plan, tl, fmt, "qc-2")
        if self.ep.state.fresh("qc", fp):
            return plan
        self.rep.step("🔍 Quality check (one still per shot)")
        size = self.out_size(fmt)
        small = (size[0] // 3 // 2 * 2, size[1] // 3 // 2 * 2)  # small stills are enough to judge a shot
        renderer = None
        try:
            renderer, rsize, _ = video.make_renderer(small)
            labels = LabelMaker((renderer.W, renderer.H), lang)
            texts = [s["narration"] for s in self.script["scenes"]]

            def make_world(p):
                w = World(p, tl, (renderer.W, renderer.H), lang)
                w.upload(renderer)
                w.label_tex = labels
                return w

            def still(w, i):
                sc = w.scenes[i]
                return renderer.render(w.frame(sc["start"] + sc["dur"] * 0.6, labels))

            with Timer() as t:
                new, report, _ = checker.check(plan, make_world, still, texts, self.rep)
                for note in make_world(new).notes[:8]:  # how things were connected and grounded
                    self.rep.info("🔗 " + note)
        except Exception as exc:  # noqa: BLE001  (never stop a video because the check broke)
            from .messages import StopRequested  # noqa: PLC0415

            if isinstance(exc, StopRequested):
                raise
            self.rep.warn(f"The quality check didn't work ({type(exc).__name__}), so the plan is used as it is.")
            return plan
        finally:
            if renderer is not None:
                renderer.release()
        if report:
            new = self.save_plan(new)
            for line in report[:12]:
                self.rep.info("🔧 " + line)
        self.rep.ok(f"{len(plan['scenes'])} shots checked, {len(report)} fixed ({t.label})")
        self.rep.record("ok" if not report else "warn", "Quality check", f"{len(report)} fixed")
        self.ep.state.done("qc", fingerprint(new, tl, fmt, "qc-2"))
        return new

    def contact_sheet(self, video: Path, tl: dict, cols: int = 7) -> tuple[Path, list]:
        """One frame per shot (60 % into it) + the ending, from the finished video → export/contact_sheet.jpg."""
        import subprocess  # noqa: PLC0415

        import numpy as np  # noqa: PLC0415
        from PIL import Image, ImageDraw  # noqa: PLC0415

        times = [s["start"] + s["dur"] * 0.6 for s in tl["scenes"]] + [tl["end"]["start"] + tl["end"]["dur"] * 0.55]
        frames = []
        for t in times:
            p = subprocess.run(
                [
                    config.ffmpeg_path(),
                    "-v",
                    "error",
                    "-ss",
                    f"{t:.3f}",
                    "-i",
                    str(video),
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=270:-2",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-",
                ],
                capture_output=True,
            )
            w = 270
            h = len(p.stdout) // (w * 3)
            frames.append(
                np.frombuffer(p.stdout[: w * h * 3], np.uint8).reshape(h, w, 3)
                if h
                else np.zeros((480, 270, 3), np.uint8)
            )
        h = max(f.shape[0] for f in frames)
        rows = (len(frames) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * 270, rows * h), (8, 20, 24))
        draw = ImageDraw.Draw(sheet)
        for k, f in enumerate(frames):
            x, y = (k % cols) * 270, (k // cols) * h
            sheet.paste(Image.fromarray(f), (x, y))
            draw.text((x + 6, y + 4), f"{k + 1}" if k < len(tl["scenes"]) else "end", fill=(255, 255, 255))
        out = self.ep.export_dir / "contact_sheet.jpg"
        sheet.save(out, quality=85)
        return out, frames

    def self_review(self, plan: dict, videos: list) -> tuple[dict, list]:
        """🧐 After rendering: every shot scored 0-10 on five things (review.py) from the 3D world and its real frame.
        A shot under 7 is fixed in the plan and only fixed shots are rendered again (2 rounds at most). Writes
        export/review.md and 1 fps sheets with the words under each frame (review_*.jpg) for Claude's own look."""
        from . import review  # noqa: PLC0415
        from .world import checker  # noqa: PLC0415
        from .world.labels import LabelMaker  # noqa: PLC0415
        from .world.scene import World  # noqa: PLC0415

        if not videos:
            return plan, videos
        lang, fmt = self.opts.languages[0], self.opts.formats[0]
        tl = read_json(self.ep.audio_dir(lang) / "timeline.json", None)
        if not tl:
            return plan, videos
        self.rep.step("🧐 Self-review (5 scores per shot, 1 fps sheets)")
        texts = [s["narration"] for s in self.script["scenes"]]
        n = len(texts)
        fp = fingerprint(file_sig(Path(videos[0])), "review-2")
        out_md = self.ep.export_dir / "review.md"
        if self.ep.state.fresh("review", fp) and out_md.exists():
            self.rep.ok(f"Review: {out_md} (already reviewed)")
            return plan, videos
        W, H = self.out_size(fmt)
        small = (W // 4 // 2 * 2, H // 4 // 2 * 2)  # judged in the video's own shape (tall or wide)
        labels = LabelMaker(small, lang)
        rounds = []
        fix_rounds = max(0, int(self.opts.review_rounds))
        for rnd in range(fix_rounds + 1):  # score, fix, render again (2 fix rounds by default), then final scores
            _, frames = self.contact_sheet(Path(videos[0]), tl)
            world = World(plan, tl, small, lang)
            dark = checker.dark_problems(frames[:n], [checker.dark_style(world.look_of(i)[1]) for i in range(n)])
            probs = [review.problems(world, i, frames[i], labels) + dark.get(i, []) for i in range(n)]
            scores = [review.scores(p) for p in probs]
            low = [i for i in range(n) if min(scores[i].values()) < review.PASS]
            new = json.loads(json.dumps(plan))
            fixes = {i: checker.fix_local(new, i, probs[i]) for i in low} if rnd < fix_rounds else {}
            rounds.append({"round": rnd + 1, "scores": scores, "problems": probs, "fixes": {}})
            # written every round: a stop during a re-render keeps the scores of the video already in export/
            out_md.write_text(review.table(self.script.get("title", ""), texts, rounds), encoding="utf-8")
            for i in low:
                self.rep.info(f"📉 Shot {i + 1}: " + ", ".join(f"{k} {v}" for k, v in scores[i].items() if v < 7))
            if not any(fixes.values()) or new == plan:
                break
            rounds[-1]["fixes"] = {i: d for i, d in fixes.items() if d}
            for i, d in rounds[-1]["fixes"].items():
                self.rep.info(f"🔧 Shot {i + 1}: {', '.join(d)}")
            plan = self.save_plan(new)
            videos = self.final_videos(plan)  # only the fixed shots are rendered again
        out_md.write_text(review.table(self.script.get("title", ""), texts, rounds), encoding="utf-8")
        pages = review.sheets(Path(videos[0]), tl, (W, H), self.ep.export_dir, lang)
        low = sum(min(s.values()) < review.PASS for s in rounds[-1]["scores"])
        self.rep.ok(f"{n} shots scored, {low} still under {review.PASS}. {out_md.name} + {len(pages)} sheet(s) (1 fps)")
        self.ep.state.done("review", fingerprint(file_sig(Path(videos[0])), "review-2"))
        return plan, videos


_LOCKS: dict = {}  # episode folder → open lock file, held until this process ends


def lock_episode(ep: Episode) -> None:
    """One process per episode: a second run (or an old one still going) would write the same files."""
    lock_folder(ep.dir, "This video is already being made")


def lock_folder(folder: Path, busy: str) -> None:
    """Hold <folder>/.lock until this process ends; another process holding it stops us with `busy`."""
    try:
        import fcntl  # noqa: PLC0415
    except ImportError:  # Windows: no lock
        return
    key = str(folder)
    if key in _LOCKS:
        return
    folder.mkdir(parents=True, exist_ok=True)
    f = (folder / ".lock").open("a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.seek(0)
        pid = f.read().strip() or "?"
        f.close()
        raise FriendlyError(
            f"{busy} by another process (pid {pid}).",
            f"Wait for it to finish, or stop it (kill {pid}), then run the same command again: it resumes.",
        ) from None
    f.truncate(0)
    f.write(str(os.getpid()))
    f.flush()
    _LOCKS[key] = f


def _mmss(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 60}:{sec % 60:02d}"


def auto_series(opts: EpisodeOptions, text: str = "") -> Series:
    """No series picked: one per video format ("How it works"), so a new topic never lands in an old story series.
    A story gets its own series named after its title."""
    topic = (paste.parse_lines(text or opts.script_text or "").get("title") or "").strip()
    key = formats.resolve(opts.video_format, topic)
    return Series.create((topic[:60] or "My story") if key == "story" else formats.get(key)["label"])


def same_topic_episode(series: Series, opts: EpisodeOptions, text: str) -> int | None:
    """An episode of this series with (nearly) the same title: making it again REPLACES it (no second copy)."""
    import difflib  # noqa: PLC0415

    def norm(t):
        return re.sub(r"[\W_]+", " ", (t or "").lower()).strip()  # any language's letters (Farsi titles too)

    title = norm(paste.parse_lines(text or "").get("title", ""))
    for n in reversed(series.episode_numbers()):
        ep = series.episode(n)
        old_title = norm((ep.load_script() or {}).get("title", ""))
        if title and old_title and difflib.SequenceMatcher(None, title, old_title).ratio() >= 0.9:
            return n
    return None


def make(
    series: Series, opts: EpisodeOptions, text: str, rep: Reporter, plan: dict | None = None, own_voice: str = ""
) -> dict:
    """Script text (+ Claude's plan) → finished video. The same title again replaces (resumes) that episode.
    own_voice: a recording of the exact script (it is cut into scenes at its pauses; no TTS, no pace limit)."""
    if not (text or "").strip():
        raise FriendlyError("The script is empty.", "Write the script first: plans/<slug>/script.txt.")
    ep = series.episode(same_topic_episode(series, opts, text) or series.next_episode_number())
    lock_episode(ep)
    if own_voice:  # copied in once (same file again = nothing to do), so resume works without the original
        for lang in opts.languages[:1]:
            dst = ep.audio_dir(lang) / ("own_voice" + Path(own_voice).suffix.lower())
            if file_sig(dst) != file_sig(Path(own_voice)) or not dst.exists():
                for old in ep.audio_dir(lang).glob("own_voice.*"):
                    old.unlink()
                shutil.copy2(own_voice, dst)
    opts.script_text = text
    ep.save_options(opts)
    script.script_from_text(series, ep, opts, text, rep)
    pipe = Pipeline(series, ep, rep, opts)
    if plan is not None:
        plan = pipe.save_plan(plan)
        rep.ok(f"Your plan is checked and used: {len(plan['scenes'])} shots")
    return pipe.make_video()
