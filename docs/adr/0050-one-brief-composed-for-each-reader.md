# One brief for each reader, composed from the references and cut to the round

_Amended by ADR 0052: an author sent back with his faults known item by item gets a short brief, cut to those faults._

Every cut of the reading load so far (#92, #473, #482 to #486) moved text into more and smaller files. By 8.16.0 a claims-first author opened up to 21 of them, each whole: the rules for settings its round did not have, for the other kind of author, and the sentences that only say which file holds what. The engine had the plan and knew all of that. Splitting further saves little: each new file brings its own heading and pointers.

## Decision

- **The engine composes one brief per reader** (`scripts/turn_briefs.py`): the author, the author sent back, the evidence checker, the round checker and the examiner each get the references they need in one file in the work folder, in reading order, without the parts the plan, the kit or the settings rule out. The helper's start names that file.
- **A rule is still written once**, in `references/`. A part that only some readers need stands between `<!--if WORDS-->` and `<!--end-->`. No rule was reworded for this.
- **A doubt keeps the text.** A condition nobody set counts as met. A brief that cannot be made (no plan, no place to write) sends the reader to the references as before.
- **The blind solve keeps a brief of its own.** The round checker gets a second file for the claims and the items, opened only once every solver file is written (ADR 0034).
- **An author sent back gets no item-design files**; its brief says to open them before it rewrites a stem.
- **The questions written while the learner waits** come with no kit rules: that author writes no kit.
- **The examiner's coding and listening references are read while the learner answers**, with the rest of its brief. They used to be named with the answer, inside the wait.
- **`SKILL.md` keeps a short table** of what the learner's words set off. The list of every reference is `references/index.md`, which no round reads.
- A session without helper agents reads the references whole, marks and all.

## Consequences

- Characters read, usual round with claims first: author 111,002 to about 90,000; the revision, 115,237 to about 73,000; the questions written while the learner waits, 97,846 to about 48,000; `SKILL.md` 27,583 to about 23,000, in every request of the conversation. `docs/reading-load.md` has every reader.
- One or two reads in place of up to 21.
- The instructions are the smaller part of a preparation. A helper's reported tokens are mostly its start, the pages and claims it reads and what it writes; how much a round's preparation falls is for the usage record (#712, #913) to show.
- A new part that only some readers need gets a mark, and `tests/test_briefs.py` checks that every marked part still reaches somebody.
- The examiner's brief is cut by the ledger's settings and the round's shape alone. It is read before the answers, so nothing of an item may decide what is in it.

## Considered

- Rewording the rules shorter. Each sentence stands for a fault found in a round, and only benchmark rounds could show that a shorter one still prevents it. Not done.
- Putting the composed text into the helper's start message: it would pass through the main conversation, which then carries it to the end.
