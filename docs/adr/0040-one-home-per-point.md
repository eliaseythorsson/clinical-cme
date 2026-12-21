# One home per point: a feedback message teaches each rule once

After round S0052 the owner found the case's feedback "way too verbose", repeating the same
information several times (#749, measured on #704: the one critical miss was stated in eight
sections of one message). The cause was the format, not one examiner: a case's final message
stacked seven parts that each restated the key (rubric rows, verdict, model answer, a block per
element, the differential table, pearls, the gap summary), rule 11 asked for a restatement
wherever a rule decided something, and no step removed a duplicate.

The message had become both the lesson and the record. The rubric's quotes are the evidence for
the marks, the gap summary is "precise enough to re-test" for the scheduling, the coding line is
for the analysis; all three are already in the grading form and the log. The owner decided
(2026-12-21, in chat) that the message only teaches, and on these rules:

- **One home per point.** A rule is stated in full once in a message. An element answered well
  has its **step** line and no more. An element marked down is a numbered **teaching point**,
  the only place its rule is explained, and its step sends there (`→ ①`). Every other part names
  a point by its number or leaves it out.
- **The parts follow the learner's questions**: the result (how did I do), the answer step by
  step (what was the answer), the points (what must I change), the round summary (what do I
  keep). The rubric, the model answer and the hit lines became the steps; the per-element
  briefings became the points; pearls went; the gap summary became the round summary, whose
  "Remember" lines are the one repeat a message is allowed, in short form.
- **The step is the author's**, written beside its rubric element after ` :: `, an action in at
  most 20 words. The element is what the examiner marks against and is never shown. A round
  prepared before this has no steps: the examiner writes them live from the elements.
- **Depth follows the miss.** A point opens with its rule as one sentence, then the learner's
  own words; what it holds follows the cause of the miss (#716), and a wrong belief (a rule
  misapplied or outdated, a confident error) gets the depth: the belief named, where it would
  hold, why not here. A slip is no point: its one line sits on its step.
- **Elements on one rule are one point.** With claims first, the draft reads this from the
  claim ids the teaching blocks already carry (two blocks that share half of the smaller one's
  claims), so it needs no change to what the author writes and stays independent of #718. A
  sentence all of whose claims an earlier block of the message carries gets a `repeat` line.
- **Within a message a point is named by its number**; "above" and "earlier" stay warned
  (rule 11). What another message or an earlier round taught is still restated, briefly.
- **No word target.** The 4,500 words of #704 are retired: depth is set per point, by the cause,
  and the length follows from the answer. `save` records the words of each part and those an
  earlier part already said (`feedback_words`, the session document), and warns from four
  repeated sentences in a message, and on a step whose point the message does not hold.

## What was weighed

- **Thinning each of the seven parts** (#749 as first written): keeps the parts, so each still
  has to say something about every element, and the examiner still writes seven times about a
  miss, only shorter. Removing the parts whose job the form already does is simpler to follow
  and to check.
- **Detecting repeats only after the message is written**: a warning at `save` comes after the
  learner has read it. The draft now plans the message (the steps, the points, the `repeat`
  lines); the fourth test of `grading.md` §2.3 and the warning at `save` are backstops.
- **Comparing by meaning**: the check at `save` compares words (their first six letters, common
  words left out; a sentence repeats an earlier part's when they share five such words, at least
  half of the shorter one's). It finds a rule restated in similar words and passes one restated
  in other words. On the feedback of S0049 to S0052 as sent it found 3, 5, 17 and 20 repeated
  sentences in the final message; the owner called S0049's good and S0052's too verbose. The
  threshold of four sits between them and is an estimate from four rounds.
- **A replay of S0052.** The round's work folder was gone, so its final message was rewritten by
  hand in the new shape from its own content, every teaching point kept: 3,306 words became
  2,133, the seven points taking about 1,000 of them, and the check found no repeated sentence.
  It also showed three things the first draft of this change had wrong: a point's heading (its
  rule as a sentence) is longer than the 80 characters a part's heading was read to, the marks
  of a step line ("-", "✓", "→ ①") were counted as words against its limit, and a round with
  more points than five cannot have "the rule of each point" under Remember: it is the rules
  most worth keeping.
- **The learner's words on every row**: kept in the form, where `save` still warns on a mark
  without them. In the message they open the result and each point, once.

## Consequences

- Rule 8: a focused question's or the case's `model` block is the answer in one or two
  sentences; no `pearls`; per element `n missed` and `n partial` only (claims first: `n teach`,
  as before). A kit written before this still passes the lint and still drafts: its `n hit`
  blocks and pearls are never offered, and a `model` block over 60 words gets a line to cut it.
- The reading load of the seven roles that read `feedback_guide.md` rose by 1,000 characters
  (`docs/reading-load.md`). The saving is in what is written: about 1,200 words of the final
  message in the replay above; a live round is still to be played.
- For the default path (#718, not decided): a `hit` block for a rubric element was the least
  used prepared text and is now never sent, so it is no longer written.
