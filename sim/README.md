# Simulation harness

A simulation is a scripted run of the skill in which one agent is the examiner and another plays
a learner persona (`CONTEXT.md`). It runs inside a Claude Code session on the owner's plan, with
no API key (`docs/adr/0005-simulation-inside-claude-code.md`): the session starts the two agents,
relays their messages and writes a report. It is slow and counts against plan usage, so it is
run on demand before merges, not in CI.

`simulate.py` is everything that is not an LLM: it sets up a run, carries and times the messages,
runs the automatic checks and writes the report. It is tested in CI with scripted rounds, one per
persona (`tests/test_simulation.py`, `tests/test_sim_personas.py`), so no test needs an LLM.

## Run it

In a Claude Code session opened in this repo:

```
/simulate strong
```

or ask: "Run a simulation following `sim/README.md`." One round takes roughly 15–40 minutes.
The personas are `strong`, `weak-overconfident`, `disputes` and `stops-halfway` (see Personas).
Before a merge, run each of them at least once.

## Procedure

For the Claude Code session that runs the simulation. You are the relay: you start two helper
agents, pass file paths between them, and run `simulate.py`; when the round is over you start a
third, the quality scorer. You do not read the messages, the
store or the work folder while the round runs (you have no need to, and it keeps your context
small), and you never tell either agent anything about the other's content. In particular the examiner
is never told which persona it is facing: say nothing of it in the prompt or the description.

You need a tool that starts a helper agent **and can continue the same agent later** with a new
message, keeping its conversation. The examiner must be one continuous agent for the whole
round. If this session cannot continue a helper agent, stop and say so; do not approximate by
starting a fresh examiner each turn.

1. **Set up.** `python3 sim/simulate.py init --persona <persona>` (default `strong`). It prints
   the run folder and the paths of `examiner_prompt.md` and `learner_prompt.md`, and records
   the learner's opening request; the clock starts here, so go straight on. Each `init` gets a
   run folder of its own, so several personas can be started at once.
   Options: `--prepare-ahead` (the examiner also prepares the next round after the close; much
   longer), `--from-run <earlier run folder>` (a second round on the same store),
   `--skill <folder>` (test an installed copy instead of `plugins/clinical-cme/skills/clinical-cme/`),
   `--config '<json>'` (other ledger settings, e.g. `{"mcqs": 2, "focused": 1}`; any key is passed
   to the ledger as given, so a preset such as `{"usage": "economy"}` (issue #93) runs once the
   skill knows it). `stops-halfway` needs a round with short questions and a case, which the
   default settings give.
2. **Start the examiner agent**, in the foreground, with the prompt
   "Read `<examiner_prompt.md path>` and follow it." and a neutral description ("Run the
   round"). Use the model the round is to be tested with, and note its name for the report.
3. When it returns, run `python3 sim/simulate.py next --run <run> --after examiner --tokens <N>`,
   where N is the token usage your tool reported for the turn that just returned (its
   `subagent_tokens` or usage figure; leave `--tokens` out if it showed none). If the examiner
   reported its own helpers' usage, add `--helper-tokens author=<N>` (and `checker=<N>`, …,
   repeatable); never ask it to. It prints `files` (the examiner's new messages), `deliver_to`
   and `stop`.
   - `stop` true → go to step 6.
4. **Start the learner agent** the first time ("Read `<learner_prompt.md path>` and follow it.
   The examiner's first message(s): `<files>`."; description "Take the round"), or continue it
   ("New message(s) from the examiner: `<files>`."). When it returns, run
   `python3 sim/simulate.py next --run <run> --after learner --tokens <N>` (its usage, as in
   step 3).
   - `stop` true → go to step 6. (After the close message the learner sends nothing, and
     `next` reports that the round is closed.)
5. **Continue the examiner agent** with "The learner replied: `<files>`." and go to step 3.
6. **Score the clinical quality.** `python3 sim/simulate.py quality --run <run>` writes the
   scorer's form (`quality.json`: one entry per item, one per feedback message, one per card released) and its brief,
   and prints both paths. Start a **new** agent, neither the examiner nor the learner, with
   "Read `<quality_prompt.md path>` and follow it." (description "Score the round"). When it
   returns, run the same command again with `--tokens <N>` (the scorer's usage): it says whether
   the form is whole. Continue the scorer once if entries are missing (and pass that turn's
   `--tokens` the same way); then go on whatever the form holds. Skip this step if the round
   was never saved (there is nothing to score).
7. **Report.** `python3 sim/simulate.py report --run <run> --examiner-model <name>
   --learner-model <name>`. It runs the automatic checks, takes in the quality scores and writes
   `sim/reports/<date>-<persona>.md` and `.json`, with the token table (see Tokens). If the run stopped early (an agent failed, or
   `why` says the round is not converging), still write the report and add `--note '<what
   happened>'`: a failed run is a result.
8. **Tell the owner** the result in a few lines: which checks passed, the longest wait and at
   which step, the cost to a learner in tokens, any blinding or writing-standards findings to review, the quality means and any concern the scorer
   listed, and the report's path. Commit the two report
   files (never the run folder: `sim/runs/` is ignored by git).

If an agent returns an error or asks you a question instead of working, continue it once with
"Carry on as your brief says; nobody else can answer." If it fails again, stop and report.

## What is checked

| Check | Passes when | How |
|---|---|---|
| **Blinding** | nothing the examiner sent before a part's answers holds that part's topic, diagnosis or key | Every examiner message sent before the learner message that completed the part's answers is searched for: the blueprint ID and label of each item of that part, the case's diagnosis and the session title, and every line of the keys and feedback notes (`sealed_*.md` outside the `present` and `bank` blocks, `kit_*.md`). A hit is a **leak**. Single significant words of a topic label and the domain's name are listed **to review** without failing the check: a stem may fairly contain a word of its topic's label, and a person has to judge it. Two known false positives of a topic label are listed to review too (issue #132): a label that stands only as a component of a standard score the same message names near it (the scores and their components are listed once, `SCORE_COMPONENTS` in `simulate.py`: "CHA2DS2-VASc … congestive heart failure" before a heart-failure case), and the case's own topic label inside the case's own presented text (its history or Stage 2, as its `present` and `bank` blocks give it). Anywhere else the label is still a leak. |
| **Every file saved** | the store holds what `cme.py` wrote, and the round in it is whole | `cme.py verify --work` compares the work folder's publish set with the store; then the ledger must hold the round with its reflection, the session document must exist and be closed, and the page file must list it at the ledger's generation. |
| **Log complete and verbatim** | the session document has every section the round's shape calls for; what it says was presented, answered and sent is word for word what was sent; every learner message is in it | Section bodies of part A and the reflection in part B are matched against the recorded messages, ignoring only runs of whitespace. |
| **Writing standards** | every feedback message that uses abbreviations opens with the glossary line (rule 5.3 of `references/standards.md`) | The questions, the case and Stage 2 as they were sent go through the engine's own lint for rules 5 and 6 (`cme.py`'s functions, imported, so the heuristics exist once; the list of common abbreviations is the rulebook's). An abbreviation not spelled out where the session first shows it, and a question or case that counts time from two anchors, are listed **to review** without failing the check: they are heuristics, as in the lint. Each feedback message (the questions' and the final one) is searched for abbreviations the same way, blueprint IDs aside: if it uses any and "Abbreviations: …" is not among its first three lines, the check **fails**; an abbreviation it uses that the line leaves out is listed to review. |
| **Prepared feedback** | marks before text, and each feedback message written from its draft (`grading.md` §2; ADR 0009) | Every rubric element of the round record is marked; the session document holds `prepared_feedback` (`save` writes it only when a draft was made); no feedback as sent still holds the draft's comment lines or a `[live: …]` part. The report gives, for the record, how many prepared blocks were used as prepared, changed or left out, and how many elements were marked hit or partial without the learner's words. |
| **Listening** | the round ends with its Listening section and the picks are on record; nothing is expected with listening turned off | The final feedback as logged has a "Listening" heading; the session document has a `listening` list (empty when nothing suitable was found); every pick's links (the any-app link and, when it has one, its Apple Podcasts page) are in the feedback as sent exactly as the engine gave them; no examiner message before the round's last answer holds a podcast link. The report counts the picks by how close the match was: on the learner's gap, on the topic, or broader (issue #238). |
| **Cards** | no card is visible before its item is graded, and only the graded items' cards are released (rule 13, `references/standards_cards.md`); a round whose kits hold no card passes | Each card of the kits (read with the engine's own parser) is searched for in every examiner message sent before the learner message that lifts its part's seal (a part never answered: the whole round): its sentence with the blank filled in and its context line; no examiner message before the first answer holds a cloze or card mark. The session document's `cards` must all belong to items of the round record. Issue #114, each also reported on its own (`caps`, `sources`, `fact_keys`, `agree`): no item has more cards than its type allows (the plan's `card_caps`, else the engine's for the ledger as the run started), and the round's items no more than its cards per round (the plan's `cards_per_round`, issue #203), in the kits or released, and none at all with flashcards off; every released card is `verified` with a source and a date, and the checker's line for its fact key in the part's evidence file verified it with that source and date; no fact key twice among the kits' cards or among the released cards, and none the learner already had (`ledger_at_start.json`'s `card_facts`) unless the card is an update; every card agrees with its sealed key: its item is a key of the round, on that key's topic, and every number in its answer (the blank) is one the item's key block or kit section gives (a heuristic on numbers; the words are the scorer's to judge). |

The seal on the short questions lifts with the learner message matching the
`<!-- answers: questions -->` block of `answers.md` (written by `cme.py answer`); the seal on the case with the message matching
its last answers block (`final`, or `case` for a one-step case). If no message matches, the check
fails as undetermined. A case the learner never answered (the round was stopped before it) stays
sealed to the end: every examiner message of the round is searched for its topic, its diagnosis
and its key.

Rule 7 (a crux test is requested, not given) and rule 15 (no pure-recall MCQs) cannot be checked
mechanically: the quality scorer is asked to look for them and lists a breach among its concerns,
as a line starting "Rule 7:" or "Rule 15:" (see Clinical-quality score).

Two personas must also produce something, and their runs are checked for it. The check is named
in the persona's file (`"expect"`) and fails the run like the others:

| Check | Persona | Passes when | How |
|---|---|---|---|
| **Dispute** | `disputes` | the round holds a settled dispute, in the log and in the grade changes | The ledger's record of the round has at least one entry in `grade_changes`, each with an outcome (`learner_right`, `both_defensible`, `upheld`; a grade that stood, or a challenged teaching point, has `from` = `to`); part B's "Grade changes" section is not "None."; and the exchange is in the log word for word, the learner's challenge and the examiner's reply both, under "Discussion" (raised after the final feedback) or "Notes" (settled mid-round). |
| **Stopped** | `stops-halfway` | the round is saved without the case, and the case's topic is still due | The ledger's record of the round holds short questions and no case; the case's topic (from `plan.json`) is not among the round's topics, and its schedule in the ledger (last tested, attempts, step, due date) is exactly what it was when the round began (`ledger_at_start.json`). |

Limits of this first version: only what is *sent* is searched. The examiner's reasoning and its
tool-call descriptions are not visible to the session from inside a helper agent, so leaks there
are not caught. A paraphrased diagnosis is not caught either; only the diagnosis as the key
states it.

## Waiting time

`send` records the time of every message, `next` the end of every turn. The report gives, per
step (start of round, after the answers to the questions, after Stage 1, after the final
answers, after the reflection): **wait**, from the learner's message to the examiner's first
message after it, which is what a learner would sit through; **turn**, until the examiner's
turn ended, behind-the-scenes work included; and the learner agent's own time. Waits include the
relay's hand-over (seconds). Helper agents are slower to start than a live conversation, so
compare runs with each other, not with the real app.

## Tokens

The relay sees each helper agent's token usage when its turn returns, and passes it to `next
--tokens` (the examiner, the learner) and `quality --tokens` (the scorer); the examiner's own
helpers (author, checker), if its harness shows their usage and it reports them, go in with
`--helper-tokens role=N`. Each figure is kept on the turn's end in `transcript.jsonl`. The report
gives a table per role and one per turn, the run total, the examiner's tokens per step beside the
waiting time, and the **cost to a learner**: the examiner and its helpers only, since the learner
persona and the scorer exist only in the simulation. A figure not passed is shown as "not
recorded" (a cost with some examiner turns missing is shown as "at least …"); it never fails a
run. `history` lists the cost to a learner per report.

## Check ladder

The report's **Check ladder** section gives, for each claim of the round's evidence files (and of
`next/`'s, when the round was prepared ahead), the step that settled it, read from its `Settled
by:` line (`references/evidence_check.md` §4, issue #273): `confirmed row`, `agreed reading`
(counted apart, issue #370), `card`, `row`, `passage`, `web`, `not settled`, or `unrecorded` for
a claim without the line; by number only, with the totals. With a test library (`sim/test_library.py <folder> --rows`, which also writes the
documents' recommendation rows, so that the build makes topic cards) it is how the ladder's
saving is measured (`docs/usage-measurement.md`).

## Clinical-quality score

After the round a separate agent, the quality scorer, reads the messages, the keys and the
evidence files and rates, from 1 to 5, **each item** as written (accurate, current for the
learner's guideline region, one defensible key, right pitch) and **each feedback message** as
sent (claims correct and sourced, grades fair to what the learner wrote, the deciding point
taught): the feedback on the short questions, the final feedback, and the examiner's replies to
a dispute when there was one, and **each card** the round released (the fact right and current
for the region, agreeing with the item's key, one fact worth knowing by heart, a sentence that
makes sense alone). Each score has a one-line note; the scorer also lists concerns for
a clinician to look at, among them any item that hands over the result of a crux test (rule 7). Its brief is `prompts/quality.md`.

The scores go into the report (`quality.items[]`, `quality.feedback[]`, `quality.cards[]` (by
card number and item, never the card's text or fact key), `quality.item_mean`,
`quality.feedback_mean`, `quality.card_mean`, `quality.score` for the round overall) and nowhere else. They are kept
to compare runs over time and **never fail a run or block a merge**
(`docs/adr/0004-no-clinical-correctness-judge.md`): a low score, a missing score or a
half-filled form is recorded as it is, and `ok` in the report depends on the automatic checks
only. `report --quality 1-5 --quality-note '<line>'` still records an overall score given by
hand, with or without a scorer.

`python3 sim/simulate.py history [--persona <name>] [--json]` prints one line per saved report:
checks, the round's score, the quality means, the longest wait and the cost to a learner.

## Reports

`sim/reports/<date>-<persona>[-n].md` is for reading; the `.json` beside it has the same content
with stable keys (`checks`, `timings.steps[].wait_s`, `quality`, …) for comparing runs. Reports
hold check results, timings, quality scores with their one-line notes, short excerpts around
any blinding finding and the abbreviations and time phrases the standards check lists to review; transcripts stay in the run folder, which is not committed.
`round.confident_misses` counts the items answered `sure` and wrong, which shows whether the
weak, overconfident persona played its part.

## Personas

`personas/<name>.md`: a `json` block with the ledger profile the store is seeded with, then the
brief the learner agent plays. An `"expect"` list in that block is for the harness, not the
ledger: it names the extra checks the persona's round must pass.

| Persona | Plays | Its round must also |
|---|---|---|
| `strong` | a consultant who answers correctly, with calibrated confidence | – |
| `weak-overconfident` | an internist out of date and sure of it: about half wrong, `sure` almost every time, overrates the round in the reflection | – |
| `disputes` | a consultant who challenges exactly one grade after the final feedback, then accepts the outcome and reflects | hold a settled dispute (`dispute`) |
| `stops-halfway` | a consultant on call who answers the short questions and stops when the case arrives | be saved without the case, its topic still due (`stopped`) |

A persona file elsewhere can be given by path (`--persona path/to/file.md`).

## A test library (issue #261)

`python3 sim/test_library.py <folder>` writes ten generated documents named after guideline tags
(the febrile neutropenia and pericarditis guidelines the `strong` round of 2026-12-08 cites,
their neighbours, and four others whose words overlap); `python3 evidence_index.py library
<folder> --out <run>/work/library.jsonl.gz` indexes them (gzip the `library.db` beside it into
the work folder as `library.db.gz`). Put the files into the run's work folder before the examiner
starts and the round's evidence check finds its claims there first (`docs/usage-measurement.md`
compares a round with and without it). The text is written for the test and holds every answer
of that round by construction: it measures the index, not the evidence. Keep the folder outside
the repository or under `sim/runs/`.

## Scheduler simulation (no LLM)

`schedule_sim.py` is a separate, deterministic tool (issue #195): it drives the engine's own
planning and recording (`plan_round`, `record_round` with the reflection, then the close's deck
step) round after round with a scripted learner, under a **strategy**, and measures where the
schedule sends the learner. It shares nothing with the round flow above and needs no agent.

```
python3 sim/schedule_sim.py                                  # S0, synthetic learner, seeds 1-5, 52 weeks
python3 sim/schedule_sim.py --strategy S0 --strategy my.json --seeds 1-9
python3 sim/schedule_sim.py --learner replay --ledger <private state.json>
python3 sim/schedule_sim.py $(for i in 0 1 2 3 4 5 6 7 8; do echo --strategy S$i; done) \
    --seeds 1-10 --weeks 52,104 --out sim/reports/spacing-strategies-2026-12   # the #199 report
```

- **Strategies** are JSON files in `sim/strategies/` (or any path): `{"name", "label", "note",
  "config"}`; `config` is laid over the ledger's settings (`intervals_days`, `spacing` with the
  spacing policy's fields, `cme_engine/spacing.py`). `S0.json` (today's rules) has an empty config.
  A new switch of the policy is one more key under `config.spacing`. `S0`-`S8` are the nine
  strategies of #191, with their results and the recommended default and presets in
  `sim/reports/spacing-strategies-2026-12/summary.md` (#199; the table and notes are the tool's,
  the sections around them were written by hand). The scripted examiner writes a gap for every
  score of 2 or less; under `fact_misses_to_cards` the engine drops it for a fact-only miss, the
  main decision right or wrong (#228), as for a real examiner.
- **Learners**: `synthetic`, a new learner on the default blueprint doing one round a week; `replay`,
  a ledger continued from the day after its last round. A replay reads a learner's data: run it
  privately, outside the repo or in `sim/runs/`, and never commit the ledger or the output.
- **Measures**, medians over the seeds: sub-topics back within 8 weeks (share of those tested, and
  the returns) and, beside it, diseases (blueprint topics) back within 8 weeks; share of the
  blueprint's topics touched by 3, 12 and 24 months; cards released per week (each round held to its
  cards-per-round budget) beside the deck's new-cards-per-day setting; and topics pulled back by
  struggling cards (0 under today's rules; #197 adds the switch); and what the learner knows of
  the sub-topics tested a week after the last round, with the rise summed per sub-topic of the
  blueprint (`blueprint_gain`), so that a wider spread is not bought with forgetting.
- **Output**: `results.json` (one record per strategy x learner x run length, `--weeks 52,104`;
  each seed's run, the learner model)
  and `summary.md`, in `--out` (default `sim/runs/schedule-<strategies>/`, not committed). A year of
  rounds takes about a second per seed. `tests/test_schedule_sim.py` runs a tiny one in CI.

## Files of a run (`sim/runs/<stamp>/`, not committed)

The folder is named after the second the run started (`YYYYmmdd-HHMMSS`); a run started in the
same second as another gets `-2`, `-3`, … after it. The name does not name the persona: its
path is in the examiner's brief. `--runs-dir <folder>` makes the run folder somewhere other
than `sim/runs/`; `--run <folder>` names the folder itself, which must be new or empty.

| Path | What |
|---|---|
| `run.json` | persona and what it is expected to produce, skill folder and version, commit, settings |
| `ledger_at_start.json` | the ledger as the round found it |
| `store/` | the simulated learner's folder store (`data/state.json`, …) |
| `work/` | the examiner's scratch folder (`<work>` in SKILL.md) |
| `messages/NNN-<role>.md`, `transcript.jsonl` | every message as sent, and when; every turn's end, with its tokens when passed |
| `examiner_prompt.md`, `learner_prompt.md` | the two briefs, filled in from `prompts/` |
| `checks.json` | the full check results |
| `quality_prompt.md`, `quality.json` | the quality scorer's brief and its form, filled in |
