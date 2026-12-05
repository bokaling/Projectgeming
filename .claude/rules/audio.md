---
paths:
  - "storyforge/audio/**"
  - "storyforge/pipeline.py"
---
# Rules for voice and sound (storyforge/audio/)

* Backup voices keep the gender. A voice that dies mid-video redoes the WHOLE video with one voice.
* Show the real engine error (`tts.error_text`) when a voice fails. Never render silence by surprise.
* Loops need a seamless crossfade (`music.loop_to`); effects are one-shots ≤ 2 s with soft fades.
* Mix chain: duck → compress → limit, -14 LUFS, true peak ≤ -1.5 dB. Nothing loops under the voice.
* Remembered things (voice engines, cards) are keyed so they can't go stale.
