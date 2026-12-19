# The round's clock

How the engine times a round, measures the learner's pace and gives the time hint (§6.2). The work
folder's files are in `work_folder.md`. Section numbers are those of the old single `state_schema.md` (now an index of
these files), kept so that pointers stay stable; a § without a file name is a section of this file.

### 6.2 The round's clock, the learner's pace and the hint

**Nobody types a time.** The commands a round already runs note when they ran, in
`times.json`, and `save` and `close` compute the round's time from that:

| Stamp | Set by | Means |
|---|---|---|
| `start` | `start` | the learner asked for a round |
| `sent:questions` (or `sent:case`) | `start` with a prepared round; else `present` of the first part | the first part went out |
| `answer:questions`, `answer:case`, `answer:final`, `answer:reflection` | `answer --part …` | a message from the learner arrived (so `answer` runs first in a turn) |
| `sent:questions_feedback`, `sent:stage2`, `sent:feedback` | the next command, from the time `feedback_questions.md`, `stage2.md`, `feedback.md` was written (so each is written straight after sending) | that message went out |
| `save`, `close` | `save`, `close` | the final feedback was filed; the reflection arrived |

Each of these commands takes `--at <ISO time>` for another time than now (a step filed
late, tests); with `--at` the files' own times are not used, and `sent --part … --at …` gives
them. A command run again keeps its first time. The questions' feedback sent item by item
(`--piece`) is stamped at its first piece, with `pieces` and `complete_at` (the case's piece);
the time between is `delivering` (below). A first message never filed gets, when its answer is
labelled, its earliest print time.

From the stamps in time order: after a message **arrived**, the time until the next one goes
out is `waiting`; after a message **went out**, the time until the next step is the learner's:
`reading` after the final feedback, `answering` after anything else. The short questions'
feedback and the case go out together, so the time after that message is answering, less the
time its words take to read (200 words a minute, at most half of it), which is reading. Any
stretch between two stamps longer than 15 minutes counts as 15 and the rest is `idle_cut`
(nothing tells a long answer from a break, so a long stretch is neither dropped nor counted
whole). The round ends when the reflection arrives. `minutes` is answering + waiting + reading
(+ delivering). A round in which no `answer` was filed as it went has no `timing`.

**First words and complete (#681).** For feedback sent item by item, the time from its first
piece to `complete_at` is `delivering`, a part of its own (only in such a round); answering and
the reading of its words start at `complete_at`. `timing.questions_feedback` is `{"first_words",
"complete"}`: the minutes from the questions' last answer to the feedback's first piece and to
its last (equal for one message), to two places, not cut. `stats` gives the medians of both:
the feedback's speed is read from these, not from `waiting` (a round's whole wait).

**Pace.** A round is *timed* when it has `timing` and at least 3 minutes. Minutes are measured
per round, not per item, so they are not shared out among item types: each timed round gives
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
change named is the single one to the mix in force (dropping one or more MCQs, one or more
focused questions, the case, or a one-step case instead of an unfolding one) after which a
round, at the learner's own pace, comes nearest the budget; at least one item always stays.
Within budget the hint says so and names nothing.
