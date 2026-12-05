---
paths:
  - "storyforge/captions.py"
  - "storyforge/publish.py"
  - "storyforge/world/labels.py"
---
# Rules for captions and text

* Farsi: logical-order Unicode, each RTL line wrapped in U+202B … U+202C, Vazirmatn, `Spacing: 0`, `Encoding: -1`
  (else word order mirrors on highlight), burn with the `ass` filter and `shaping=complex`.
  Never arabic-reshaper for libass (fine for Pillow without raqm).
* Speaker labels can carry notes or markdown (`MIRA (whispering):`, `**NARRATOR:**`). Count words with
  `paste.count_words`.
* Sizes scale with the frame's short side, so 9:16 and 16:9 both read on a phone.
