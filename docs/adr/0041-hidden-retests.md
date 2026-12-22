# Hidden retests: the skill measures whether its teaching sticks, and tells nobody in the round

There was no measure of whether what a round teaches is still there weeks later. The ordinary
repeats cannot give one: a topic that returns moves to another sub-topic or decision point, so a
low score may mean "forgotten" or "never asked", and a gap's retest looks only at misses, which
improve by regression to the mean alone. The owner decided (#755, 2026-12-21): about one focused
question or case in eight asks a decision point tested at least three weeks earlier again, in a
new case, drawn at random whatever its first score, and nothing names it before the progress
review. A **hidden retest** is not a **retest** (`retests`, a gap's): it closes no gap and is
never planned because of one.

- **Drawn per item, not per round.** Each focused question and case has the chance 1/8, from a
  generator of its own seeded with the plan's seed. With nothing old enough to ask, the item is an
  ordinary one: no debt is kept, so the share over a new learner's first weeks is lower.
- **It takes the slot, whatever share that has** (theme, repeat, wildcard). The rules on a topic
  hold as for any item: the few days' rest, never three rounds in a row, a stop, the pause. A
  block's case stays on its theme, so a case is asked again only while a theme it fits is on.
- **The same kind of item, on the same task.** A focused question for a focused question, on the
  same aspect, a case for a case: the scores are then on one scale. MCQs are left out (another
  scale, and the decision is to compare free answers). So are basis questions and rounds' drilled
  items, which are harder on purpose, and a hidden retest never carries a drill.
- **What ties an old item to its decision point** is what its key header said: a focused
  question's stem summary and aspect, a case's diagnosis and twist. A focused question already
  compacted by an earlier version has lost its stem and is not used; from now on compacting keeps
  it. Each point is asked again once.
- **The author is told what to write, not why**: `decision_point` in the plan, with the instruction
  that nothing written says the point was asked before. **The examiner is told nothing**: it cannot
  leak what it does not know, and it marks the second answer without knowing it will be compared.
  An open gap on the topic is left out of that item's plan; its own retest comes in its turn.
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

- The ledger and the prepared round lie in the learner's own store, and whoever opens those files
  can read the mark, as they can the gaps, the due dates and the keys. The blinding is of the
  round, the page and the conversation.
- It is a before and after, without a control: other rounds, cards, the ward and the first test
  itself count too. An item on the same point asked in between under another name is not detected.
- The new case may be easier or harder than the first. The same model family writes and marks both.
- "Main decision right" is a score of 3 or more, not a judgement of its own.
