# The round's clock

How the engine times a round, measures the learner's pace and gives the time hint (§6.2).
Section numbers are those of the old single `state_schema.md`, kept so that pointers stay stable.

### 6.2 The round's clock, the learner's pace and the hint

**Nobody types a time.** The commands a round already runs note when they ran, in
`times.json`, and `save` and `close` compute the round's time from that:

| Stamp | Set by | Means |
|---|---|---|
| `start` | `start` | the learner asked for a round |
| `sent:questions` (or `sent:case`) | `start` with a prepared round; else `present` of the first part | the first part went out |
| `answer:questions`, `answer:case`, `answer:final`, `answer:reflection` | `answer --part …` | a message from the learner arrived (so `answer` runs first in a turn) |
| `sent:questions_feedback`, `sent:stage2`, `sent:feedback` | `turn --sent`; else the next command, from the time its file (`feedback_questions.md`, `stage2.md`, `feedback.md`) was written | that message went out |
| `draft:questions_feedback`, `draft:feedback` | `draft` | its (first item's) draft written |
| `save`, `close` | `save`, `close` | the final feedback was filed; the reflection arrived |

Each of these commands takes `--at <ISO time>` for another time than now (a step filed
late); with `--at` the files' own times are not used, and `sent --part … --at …` gives
them. A command run again keeps its first time. The questions' feedback sent in pieces
(`--piece`) is stamped at its first piece, with `pieces` and `complete_at` (the case's piece);
the time between is `delivering`, a part of its own; answering starts at
`complete_at`; `timing.questions_feedback`, `timing.feedback`: `state_session.md`. A first
message never filed gets, when its answer is labelled, its earliest print time. A stamp of
`turn` follows its typing of the message: `answer:` waits run short by it, and `sent:`
completions late (first words only from pieces).

From the stamps in time order: after a message **arrived**, the time until the next one goes
out is `waiting`; after a message **went out**, the time until the next step is the learner's:
`reading` after the final feedback, `answering` after anything else. The short questions'
feedback and the case go out together, so the time after that message is answering, less the
time its words take to read (200 words a minute, at most half of it), which is reading. A
stretch between two stamps of over 15 minutes counts as 15, the rest `idle_cut`.
The round ends when the reflection arrives. `minutes` is answering + waiting + reading
+ delivering. A round in which no `answer` was filed as it went has no `timing`.

**Pace.** A round is *timed* when it has `timing` and at least 3 minutes. Each timed round gives
one number, its minutes divided by what the defaults (`MINUTES_PER`: 5 per MCQ, 10 per focused
question, 25 for an unfolding case, 15 for a one-step one) give for the items it had, kept
between 0.25 and 4. The learner's pace is the median of that number over their last 10 timed
rounds. Every estimate (the plan's `estimated_minutes`, the page's `round.minutes` and
`minutes_per`) is the default times `1 + w × (pace − 1)` with `w = timed rounds / 10`, at most
1: the defaults before any timed round, the learner's own pace alone from 10 timed rounds.
Wherever an estimate is shown with `w > 0` it says "based on your last N rounds".

**Hint.** From 5 timed rounds, `close` prints `time_hint` and the page file carries it: "Your
rounds take a median of 56 min against your budget of 30; dropping 3 MCQs would save about 21
min." The median is of the last 10 timed rounds, the budget is `config.session_minutes`. The
change named is the one to the mix in force (of two in turn, the longer: fewer MCQs or focused
questions, no case, or a one-step case instead of an unfolding one) after which a
round, at the learner's own pace, comes nearest the budget; one item always stays.
Within budget the hint says so and names nothing.
