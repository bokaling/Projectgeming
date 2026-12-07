# Script guide

How to write a StoryForge script that people watch to the end. Claude follows it for every video
(`/make-video`); `python -m storyforge.doctor plans/<slug>/script.txt` scores every rule 0-10.

## The 7 rules

1. **Hook in 2 seconds: a question.** At most 10 words, about the thing the first shot shows.
   "Why does your microwave heat soup but not the plate?"
2. **The second sentence keeps the promise.** Tell them they will get the answer, or name the hidden thing.
   "The answer is hiding inside, in a copper tube."
3. **A story, not a list.** Each line causes the next (so, then, but, because, that's why). Never "First…
   Second… Next… Finally…".
4. **One everyday analogy.** Exactly one picture from daily life: "like a crowd doing the wave".
5. **A "wait, what?" moment in the middle.** A surprising fact or a myth busted, about halfway.
   "The waves don't heat the soup at all. They spin it."
6. **Short spoken sentences.** 6-12 words, contractions (it's, don't, that's), words you'd say to a friend.
7. **Payoff, then one comment question.** The last-but-one line answers the hook. The very last line asks the
   viewer ONE question they can answer in a comment: "What would you microwave first?"

Also:
* Say what a part DOES. Name a part only when the picture shows it (the plan puts it on screen on that word).
* Numbers: one big number per video, said simply and compared ("two and a half billion times a second").
  A counter (HUD) ends on a number the narrator says.
* History: a year gets ONE short line (at most 11 words, about 4 s): when, who, the key action ("In 1854, Elisha
  Otis cut the only rope."). The video shows it as a little stage scene with a date card, then goes back.
* Length: Shorts 120-160 words (45-60 s). Long videos: chapters of 6-10 scenes, each with its own mini hook.

## Series (Part 1, Part 2)

* Part 1 keeps the answer for Part 2: the last line is a **cliffhanger** (an open question or a threat), not a
  comment question. "Then they opened the motor room, and found something nobody expected…"
* Part 2 opens with ONE recap line, then a new hook. The last part pays off and asks the comment question.
* Score a part with `python -m storyforge.doctor script.txt --series`. Render with `--end-card` ("PART 2" card), the
  last part with `--final` ("THE END").

## The process

1. Write **3 hooks**. Pick the one that is a real question, shortest, and shows something.
2. Write the script with that hook (one `[SCENE]` per 1-3 sentences).
3. Score it: `python -m storyforge.doctor plans/<slug>/script.txt` (every rule 0-10).
4. Rewrite every rule under **7**, score again. Never more than 2 rewrites.

## Bad vs good (the same topic)

**Bad (a list):** every line is a separate fact; nothing pulls you to the next line.

```
[TITLE] How a microwave works
[SCENE] a microwave on a kitchen counter
NARRATOR: Microwave ovens are common kitchen appliances found in many homes around the world today.
[SCENE] the magnetron
NARRATOR: First, the magnetron generates electromagnetic radiation at a frequency of 2.45 gigahertz.
[SCENE] the waveguide
NARRATOR: Second, the waveguide directs the radiation into the cooking chamber.
[SCENE] the food
NARRATOR: Next, water molecules in the food absorb the energy and the temperature increases.
[SCENE] the turntable
NARRATOR: Finally, the turntable rotates the food for even heating. Thank you for watching.
```

**Good (a story):**

```
[TITLE] Why your microwave heats the soup but not the plate
[SCENE] a bowl of soup steaming in a microwave, the plate under it cold
NARRATOR: Why does your microwave heat soup but not the plate?
[SCENE] the magnetron inside the microwave
NARRATOR: The answer's hiding inside, in a little copper tube called the magnetron.
[SCENE] waves leaving the magnetron
NARRATOR: It fires invisible waves. They bounce around the metal box, so they hit the soup from every side.
[SCENE] water molecules spinning
NARRATOR: But here's the weird part. The waves don't heat the soup at all. They spin its water.
[SCENE] water molecules spinning faster
NARRATOR: Each tiny water molecule flips back and forth, like a crowd doing the wave in a stadium.
[SCENE] the number on screen
NARRATOR: That's two and a half billion flips every second. And all that rubbing is heat.
[SCENE] the cold plate
NARRATOR: The plate has almost no water, so the waves fly straight through it. That's why it stays cool.
[SCENE] the whole microwave working
NARRATOR: What would you microwave first, if you could see the waves?
```
