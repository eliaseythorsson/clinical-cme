# Usage measurement, 2026-11-27 (issues #92, #93, #94)

> Measured on 8.0.0, when Full ran the author on the most capable model. Since 8.1.0 the author runs
> on the conversation's model and the checker on Opus (Full) or Sonnet (Economy) (ADR 0023).


Simulated rounds (`sim/`), examiner and learner on Claude Opus 5.5, first round of a new learner,
no prepared round and **no helper agents** (the simulation's examiner writes, checks and grades
itself). Reports: `sim/reports/2026-11-27-strong-4` (Full), `-strong-5` (Economy),
`-weak-overconfident-4` (Economy). The Full weak-overconfident run was stopped (a permission
prompt blocked it) and is not counted.

| | Full (strong) | Economy (strong) | Economy (weak) |
|---|---|---|---|
| Round | 2 MCQ + 1 focused + case | same (a first round has the case) | same |
| Web searches + page fetches | 11 + 7 = 18 | 5 + 6 = 11 | 5 + 9 = 14 |
| Other tool calls | 38 | 41 | ~40 |
| Reference text read (characters, self-reported) | ~130 000 | ~138 000 | ~130 000 |
| Examiner context after turn 1 (tokens) | 131 039 | 139 930 | 139 285 |
| All checks (blinding, saved, log, standards, listening, prepared) | pass | pass | pass |
| Quality means (items / feedback) | 4.5 / 4.5 | 4.0 / 4.5 | 4.5 / 4.5 |

What this shows and what it does not:

- **Measured:** Economy cuts web lookups by about a third for the same round. Reference reading is
  about the same in both modes and about 35% below 7.0 (`docs/reading-load.md`, #92).
- **Not measurable here:** the main Economy savings. In the Claude app, Full has a helper author on
  the most capable model reading about 80 000 characters of briefs and writing the round, and
  separate checkers; Economy runs the author on the examiner's model. Every other Economy round
  has no case (a round without the case is roughly half a round with one). Podcast searches are
  off in Economy (the sims above found few to verify in either mode).
- **Per-turn token totals** could not be recorded reliably: the relay only sees an agent's token
  figure when its turn ends in the background, so `simulate.py --tokens` got the first turn only.
  A real-app measurement (the learner's own usage page before and after a round) is the better
  number and should replace this table when available.

## Evidence cost without a library, 2026-12-08 (issue #260; plan #245, #246)

The baseline the evidence ladder is judged against: one simulated round on `main` (8.8.0, c41fbac)
with the default blueprint and the default (Full) usage, **no library in the work folder**. Issue
#261 runs the same round with the ten-document test library and fills in the empty column.

**How it was run, and what that limits.** The session that ran it could not start helper agents,
so one Claude Opus 5.5 agent played both sides in turn through `simulate.py`'s relay: the
examiner (writing the round, checking the evidence and grading, as the protocol says for a round
without helpers) and then the `strong` learner. The learner had seen the keys, so its answers
say nothing about the items; no quality scorer was run (it has to be a separate agent); and no
per-turn token figure was available to pass to `next --tokens`. The evidence work, the part this
measures, is the examiner's alone and was done exactly as `evidence_check.md` §0, §5, §7 and §8
say, so its counts stand. Run #261 the same way (or record what differs), so that the two
columns compare.

To repeat it: `python3 sim/simulate.py init --persona strong --today 2026-12-08` (no `--config`).
The plan it gives is one focused question on HEME-08a (febrile neutropenia, risk stratification
and empirical therapy, aspect management) and an unfolding case on CARD-07a (acute and recurrent
pericarditis). Report: `sim/reports/2026-12-08-strong` (`.md`, `.json`).

| | Without library (#260) | With test library (#261) |
|---|---|---|
| Round | 1 focused + case (two stages), Full | |
| Claims on the verification lists | 6 (questions) + 6 (case) = 12 | |
| Claims settled by `evidence-match` | 0 of 12: the open index (304 documents) held no passage that settled one; it named the guideline document for 6 (ESMO febrile neutropenia 2016, ESC myocarditis and pericarditis 2025), none of them indexed | |
| Web searches, evidence (questions + case) | 5 + 6 = 11 | |
| Page fetches, evidence (questions + case) | 10 + 10 = 20 attempted; 14 reached content, 6 did not (1 site error, 1 browser check, 1 robots refusal, 1 redirect not followed, 2 addresses refused by the session's allowlist because no search had given them) | |
| Web searches + fetches, figures (2 findings) | 2 + 2 | |
| Web lookups in all | 13 searches + 22 fetches = **35** (8.0.0 Full: 18) | |
| Listening | episode index downloaded, no web lookup | |
| Examiner time, whole round (turns added) | 655 s; whole run 662 s | |
| Wait after the questions' answers (their evidence check inside it) | 112 s | |
| Wait after the final answers (the case's evidence check, figures and listening inside it) | 201 s | |
| Tokens (examiner) | not recorded (no per-turn figure in this session) | |
| Reference text read by the examiner (characters, counted from the files read) | about 180 000 (it writes the round itself, so `author.md`, the rulebook and `case_design.md` are in it) | |
| Keys contradicted by the check | 1 (the case's return-to-sport element: ESC 2025 gives at least 1 month of rest, then an individualised return; the key had the older 6 months) | |
| Other corrections from the check | 1 figure wrong in a prepared block (the colchicine trial's relative risk); 4 citations removed as not checked (ECIL-4, a time-to-antibiotic cohort, the revised Lake Louise criteria, a reading pointer's section, kept without naming one) | |
| Items rejected or rewritten before sending | 0: without helpers the evidence is checked only after each part's answers (`evidence_check.md` §5), so a wrong key is corrected in the feedback, not rewritten | |
| Prepared feedback blocks (offered / as prepared / changed / left out) | 18 / 11 / 4 / 3 | |
| Cards (written / verified / dropped) | 6 / 4 / 2 (1 contradicted, 1 thresholds not reached) | |
| Automatic checks | all pass except `cards`, which fails on a harness bug (statement keys read as malformed fact keys, #294) and on one card whose number its item's key does not give | |

The twelve claims, as `evidence-match` was asked for them (`--find`, with `--tag` where the claim
cites a guideline), so #261 can ask the same:

- Questions (tag `ESMO FN 2016` on 1 and 3): 1 `febrile neutropenia; empirical; within 1 hour;
  antipseudomonal beta-lactam monotherapy`; 2 `febrile neutropenia; vancomycin; initial regimen;
  catheter-related infection`; 3 `MASCC; 21; low risk; outpatient`; 4 `piperacillin-tazobactam;
  4.5 g; every 6 hours; febrile neutropenia`; the list's other two lines (ECIL-4 2013 escalation
  and de-escalation; a time-to-antibiotic cohort) were not asked of the index.
- Case (tag `ESC myocarditis and pericarditis 2025` on all but 5): 1 `acute pericarditis;
  high-risk features; hospitalisation; myocardial involvement; troponin`; 2 `colchicine; 0.5 mg;
  twice daily; 3 months; pericarditis`; 3 `corticosteroids; pericarditis; second line;
  recurrence`; 4 `myocarditis; return to sport; 6 months; athletes`; 5 `colchicine; CYP3A4;
  P-glycoprotein; clarithromycin`; 6 `pericarditis; ECG; PR depression; ST elevation`.

What the web had to supply that a library of these guidelines would hold: the ESC 2025
myocarditis and pericarditis guideline itself (its Essential Messages PDF refused the fetch; the
recommendations were read in two published summaries), the ESMO 2016 febrile neutropenia text
(its PubMed record failed, the society page gave only the abstract; the one-hour target was read
in the ASCO/IDSA 2018 and SEOM 2018 guidelines instead), and the weight-adjusted colchicine
dose (read in the ESC 2015 table, not in a 2025 source).
