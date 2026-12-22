# Hidden retests: the skill measures whether its teaching sticks, and tells nobody in the round

There was no measure of whether what a round teaches is still there weeks later. The ordinary
repeats cannot give one: a topic that returns moves to another sub-topic or decision point, so a
low score may mean "forgotten" or "never asked", and a gap's retest looks only at misses, which
improve by regression to the mean alone. The owner decided (#755, 2026-12-21): about one focused
question or case in eight asks a decision point tested at least three weeks earlier again, in a
new case, drawn at random whatever its first score, and nothing names it before the progress
review. A **hidden retest** is not a **retest** (`retests`, a gap's): it closes no gap and is
never planned because of one.

- **Drawn per item, from a generator of its own** seeded with the plan's seed, and each fitting
  point is as likely as the next. The chance starts at 1/8 and makes up, within 1 in 16 and 1 in
  2, for what focused questions and cases, each kind by itself, are owed so far: a flat 1/8 gave
  cases only 1 in 14 (three rounds a week) to 1 in 21 (one), because a case has fewer points that
  fit. It goes by counts (`agg.drawn`), never by a score. In the scheduling simulation focused
  questions then reach 13% and cases 11 to 13% with a case every round. With the default for new
  learners (two focused questions, then a case, in turn) cases reach 12% at three rounds a week and
  only 6% at one: a case every other week rarely meets an old case on its theme.
- **It takes the slot, whatever share that has** (theme, repeat, wildcard). The rules on a topic
  hold as for any item: the few days' rest, never three rounds in a row, a stop, the pause. A
  block's case stays on its theme: an ordinary case always is, so one off it would show itself.
- **A topic tested in the last three weeks is held out, whatever it was or scored.** Holding out
  only topics whose gap had been retested, as first built, held out 15% of the low first scores
  and 2.5% of the others. Holding out every fresh topic still leaves out more low ones (19%
  against 9%, since a missed topic returns sooner), but only until it rests. With random scores
  the first scores drawn averaged 3.12 before (standard error 0.05) and 3.02 after (0.04), where
  3.00 is expected.
- **One reason for every topic tested before.** The reason reaches the learner in the reveal. It
  said "due" or, not yet due, "revisit", and off the theme only a hidden retest was ever the
  second. Both are now `repeat`, "tested before; last 3/5 on <date>".
- **The same kind of item, on the same task.** A focused question for a focused question, on the
  same aspect, a case for a case: the scores are then on one scale. MCQs are left out (another
  scale, and the decision is to compare free answers). So are basis questions and rounds' drilled
  items, which are harder on purpose, and a hidden retest never carries a drill.
- **What ties an old item to its decision point** is what its key header said: a focused
  question's stem summary and aspect, a case's diagnosis and twist. A focused question already
  compacted by an earlier version has lost its stem and is not used; from now on compacting keeps
  it. Each point is asked again once.
- **The author is told what to write, not why**: `decision_point` in the plan, with the instruction
  that nothing written, and nothing said to the learner then or later, says that this point was
  asked before. **With an author, the examiner is not told**: it may not open the plan before the
  answers, and `answer` takes the point out of the plan before it may. It then marks the second
  answer without knowing it will be compared. Without helper agents the examiner writes the items
  and does know (Limits).
- **An open gap on the topic is not mentioned to that item**, and `save` says nothing of it. The
  gap's own retest comes in its turn. `retests` on a hidden retest means what it means on any
  item: it asked the gap's point too, and answered well it closes the gap; it counts in both.
- **`save` carries the mark** from the plan to the ledger's item (`pair`: the earlier item, its
  date, score, and whether its main decision was right, by the rule that already decides that for
  #196). No command prints it; the page file and the session document do not hold it. Totals are
  kept with the all-time aggregates, since a review drops the rounds before the last period.
- **The review shows one line of totals**, and never which items, so that later ones stay
  unnoticed. Below 20 it says only how many and that they are too few to read (the number the
  skill already uses for calibration); from 20 it gives both means, the change with its range, and
  the main decisions right each time.

## What was weighed

- **Telling the examiner**, so that the second answer could be marked beside the first: marks would
  follow the expectation, and one careless sentence in the feedback ends the blinding.
- **Not counting an answer that repeats the first feedback word for word**: remembering the
  feedback is one way of its having stuck, and whoever could judge it would have to be told.
- **Only the learner's own results.** Pooling across learners needs a collection channel and a
  change to "sends nothing to its author"; out of scope by the owner's decision.

## Limits

- **Not blind to whoever writes the items.** In a session without helper agents the examiner is
  the author: it has read the point, marks the answer knowing it, and is only told not to say so.
  An examiner who opens the plan before the answers, against its instructions, sees it too.
- **An open gap on the topic can still give it away to an examiner who compares.** Both items'
  reasons name the gap, but only the ordinary one carries `retests` in its key and form, and its
  gap closes or is reported not closed; of a hidden retest nothing is said.
- **It is slow.** Simulated with the default for new learners, 20 points take 7 to 8 months at
  three rounds a week and about 2 to 2.7 years at one; with a focused question and a case in every
  round, 5 to 6 months and 15 to 22 months.
- A learner who remembers when a topic last came can notice one back sooner than its answers
  would have brought it.
- An older engine that closes a round saved by this one drops the item's mark; the totals stay,
  but the earlier point may then be asked once more.
- A mark is lost, and its item counts as an ordinary one (`save` may then name its open gap), when a job is read again after the
  round's questions were answered but before its first save and another device has recorded a round
  under its id meanwhile (the round's files then still carry the old id), or when `times.json` is
  lost after the answers. The draw makes up for it; no other item gets the mark.
- A new case is only checked against the short line on record: `keys` refuses a stem summary or
  presentation nearly the same as an earlier one, not a case reworded.
- Since compacting now keeps a question's stem, a plan after a review tells the author more of what
  was already asked, and suggests aspects by it, with or without a hidden retest in the round.
- The ledger and the prepared round lie in the learner's own store, and whoever opens those files
  can read the mark, as they can the gaps, the due dates and the keys. The blinding is of the
  round, the page and the conversation.
- It is a before and after, without a control: other rounds, cards, the ward and the first test
  itself count too. An item on the same point asked in between under another name is not detected.
- The new case may be easier or harder than the first. The same model family writes and marks both.
- "Main decision right" is a score of 3 or more, not a judgement of its own.
