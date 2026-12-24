# A round that was not prepared

Read when `turn --store` names it in `next.read` (`prepared.used` false); what is made ready
ahead, and why, is `preparing.md` §1. `turn` gives the helpers to start (`next.helpers`) and
says what is missing (`next.fix`); this file is what you do when you write it yourself.

`prepared.used` is false in the `start` output (a first round, a changed mix, a setting that
changes the round (`prepared_round.md` §8), a one-off option, or a preparation that did not finish): the round is written at the session
from `<work>/plan.json`, the first part before the opening message and the rest while the
learner answers. If `prepared.ready` lists some files, only what is missing is written.

- **The first part, before anything is sent.** With an author: start one (Plan
  `<work>/plan.json`, Write into `<work>`, Parts `questions`; `case` if the round has no short
  questions), wait, then run `turn`: its `next.present` is the text to send, after the `say`
  lines the start gave. Without an author: read
  `author.md`, what its §1 lists (the rulebook's files, `case_design.md` and the part's own design file) and `plan.json`
  (never paste it) and write
  `<work>/sealed_questions.md` yourself (`author.md` §3), in the file and not in your
  reasoning; its `present` block is the text.
- **The rest, behind the scenes once the first message is out** (`next.helpers` after `turn
  --sent`), after the checker for the first part is started:
  the case (`sealed_case.md`) and both kits. With an author: start it again (Parts `case`),
  wait, then start the case's checker in the background. Without: write them yourself
  (`author.md` §3; `standards_kits.md` rule 8), the case first. A kit not finished when its part's
  answers arrive is not waited for: the draft marks the blocks it lacks, and the examiner
  writes them (`grading.md` §2.3). With `case_first` the case is the first part (Parts `case`:
  the case and its kit), and the short questions with their kit come behind the scenes (Parts
  `questions`, waited for, before Stage 1's answer), then their checker.
- **Evidence**: a checker is started in the background for every sealed file without an
  evidence file. Without helpers, the examiner runs each part's verification list only after
  that part's answers are in (`evidence_self_check.md`), and writes the verdicts on that part's
  cards into its evidence file (`evidence_check.md` §8): a card without one is never released.
- **Listening**: nothing to prepare beyond the kits' keywords; the episodes are matched after
  grading (`listening.md`).
