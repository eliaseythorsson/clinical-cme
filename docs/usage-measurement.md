# Usage measurement, 2026-11-27 (issues #92, #93, #94)

> Measured on 8.0.0, when Full ran the author on the most capable model. Since 8.1.0 the author runs
> on the conversation's model and the checker on Opus (Full) or Sonnet (Economy) (ADR 0023);
> since 8.14.0 both run on Opus with either preset (ADR 0035).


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
#261 ran the same round with the ten-document test library: the second column, with its notes after the claims.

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
pericarditis). Report: `sim/reports/2026-12-08-strong` (`.md`, `.json`); #261's: `sim/reports/2026-12-08-strong-2`.

| | Without library (#260) | With test library (#261) | With the check ladder (#273) |
|---|---|---|---|
| Round | 1 focused + case (two stages), Full | the same plan: 1 focused (HEME-08a) + case (CARD-07a, two stages), Full | the same plan: 1 focused (HEME-08a) + case (CARD-07a, two stages), Full; written anew |
| Claims on the verification lists | 6 (questions) + 6 (case) = 12 | 5 (questions) + 6 (case) = 11 | 5 (questions) + 6 (case) = 11 |
| Claims settled by `evidence-match` | 0 of 12: the open index (304 documents) held no passage that settled one; it named the guideline document for 6 (ESMO febrile neutropenia 2016, ESC myocarditis and pericarditis 2025), none of them indexed | 11 of 11, every one from the tagged document of the test library, none from the open index; the ten claims asked word for word as #260 asked them: 10 of 10 (see below for what this does and does not show) | 9 of 11 from the test library, none from the open index; by step (`Settled by:`): **confirmed row 2**, card 2, row 3, passage 2, web 2 (see below) |
| Web searches, evidence (questions + case) | 5 + 6 = 11 | 1 + 1 = 2: a card's dose interval (the product text), and a point the learner's answer raised (starting colchicine after clarithromycin) | 2 + 1 = 3: the oral antibiotic doses (questions), the RHAPSODY trial (case) |
| Page fetches, evidence (questions + case) | 10 + 10 = 20 attempted; 14 reached content, 6 did not (1 site error, 1 browser check, 1 robots refusal, 1 redirect not followed, 2 addresses refused by the session's allowlist because no search had given them) | 1 + 1 = 2, both reached | 6 + 1 = 7, all reached; 5 of the 6 were for one claim (the oral doses: the guidelines named the drugs without doses, read at last in the product text) |
| Web searches + fetches, figures (2 findings) | 2 + 2 | 1 + 1 (1 finding) | 1 + 1 (1 finding) |
| Web lookups in all | 13 searches + 22 fetches = **35** (8.0.0 Full: 18) | 3 searches + 3 fetches = **6** | 4 searches + 8 fetches = **12** |
| Listening | episode index downloaded, no web lookup | the same | the same |
| Examiner time, whole round (turns added) | 655 s; whole run 662 s | 473 s; whole run 507 s | whole run 410 s |
| Wait after the questions' answers (their evidence check inside it) | 112 s | 82 s (the evidence check about 45 s of it) | 100 s (the evidence check about 70 s of it, most of it the dose fetches) |
| Wait after the final answers (the case's evidence check, figures and listening inside it) | 201 s | 104 s (the evidence check about 40 s of it) | 89 s (the evidence check about 35 s of it) |
| Tokens (examiner) | not recorded (no per-turn figure in this session) | not recorded (the same limit) | not recorded (the same limit) |
| Reference text read by the examiner (characters, counted from the files read) | about 180 000 (it writes the round itself, so `author.md`, the rulebook and `case_design.md` are in it) | about 192 000, the same files; plus about 11 400 characters of library passages for the 11 claims (20 passages, about 1 000 a claim) | not comparable: the examiner read `author.md`, `evidence_check.md` and `evidence_library.md` whole but took the items' file formats from #261's run rather than reading the rulebook, `case_design.md` and `feedback_guide.md` again; library text: about 6 000 characters of passages and rows for the 11 claims; the small files at the start: `cards.jsonl` 3 KB, `confirmed.jsonl` 0.4 KB |
| Keys contradicted by the check | 1 (the case's return-to-sport element: ESC 2025 gives at least 1 month of rest, then an individualised return; the key had the older 6 months) | 0 (this round's key already had ESC 2025's one month; the learner gave the older 3 to 6 months) | 0 |
| Other corrections from the check | 1 figure wrong in a prepared block (the colchicine trial's relative risk); 4 citations removed as not checked (ECIL-4, a time-to-antibiotic cohort, the revised Lake Louise criteria, a reading pointer's section, kept without naming one) | 1 citation removed as not checked (IDSA 2010: not in the library) | 0 (one dose in the key, ciprofloxacin, found to be a range: the learner's lower dose credited) |
| Items rejected or rewritten before sending | 0: without helpers the evidence is checked only after each part's answers (`evidence_check.md` §5), so a wrong key is corrected in the feedback, not rewritten | 0, for the same reason | 0, for the same reason |
| Prepared feedback blocks (offered / as prepared / changed / left out) | 18 / 11 / 4 / 3 | 19 / 17 / 2 / 0 | 17 / 4 / 9 / 4 |
| Cards (written / verified / dropped) | 6 / 4 / 2 (1 contradicted, 1 thresholds not reached) | 5 / 5 / 0 | 4 / 4 / 0 |
| Automatic checks | all pass except `cards`, which fails on a harness bug (statement keys read as malformed fact keys, #294) and on one card whose number its item's key does not give | all pass (the report written with #294's fix of the cards check; before it, `cards` failed on that bug alone) | all pass |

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

### With the ten-document test library, 2026-12-08 (issue #261)

The second column: the same `init` (`--persona strong --today 2026-12-08`, no `--config`) on
`main` at b2f0297, run the same way (one Claude Opus 5.5 agent in both roles, no helper agents,
no quality scorer, no per-turn tokens), with the test library put into the work folder before
the examiner's first turn: `python3 sim/test_library.py <folder>` writes ten generated
documents named after guideline tags (ESMO FN 2016 and ESC myocarditis and pericarditis 2025,
the round's two; ESC pericardial 2015, an older edition; the outpatient, aspergillosis and
cardio-oncology guidance beside them; ESC ACS 2023, ESC endocarditis 2023, ESC AF 2024 and SSC
2026, whose words overlap), and `python3 evidence_index.py library <folder> --out
<work>/library.jsonl.gz --today 2026-12-08` indexes them (10 documents, 60 passages,
`library.db` beside it, gzipped into the work folder as `library.db.gz`). The persona's ledger
has no `library` setting, so the relay put the files there by hand, as the assistant does when
it is set (`evidence_library.md`). Neither the documents nor the index are committed.

**What it shows.** With the claims in the library, the evidence check stops being the cost of
a round: 35 web lookups became 6, and of those only 2 were for claims (a card's exact dose
interval, which the guideline gives as a range, and a question the learner's answer raised); 1
search and 1 fetch were the figure, which no library replaces. The checks themselves took about
45 and 40 seconds inside waits of 82 and 104 s (#260: 112 and 201 s). Each claim read about
1 000 characters of passages, the figure #245 estimated for the passage step.

**What it does not show.** The documents were written for the test by the agent that then
wrote and checked the round, after #260's twelve claims had been read: they hold every answer
by construction, so 11 of 11 is the ceiling of the passage index (every lookup that finds its
claim), not what a real library gives. The items are written anew in each run, so the two lists
differ by one claim. As a check against the owner's own library (287 documents, 44 361 passages,
asked on his Mac with nothing copied off it), the ten claims #260 asked of the index, asked the
same way (with `--full` where a passage was cut off), settled 4: the MASCC threshold, the
colchicine dose (its table gives the course as 3 to 6 months), the ESC 2025 return to exercise
(which contradicts the six months asked for) and the ECG of pericarditis. It missed the one-hour
target and the vancomycin indications (ESMO FN 2016 has them, but other passages ranked first),
the piperacillin-tazobactam dose, the high-risk features (only the table of contents came up),
the place of corticosteroids, and the colchicine interaction (no document of the library holds
it). That is the gap rows (#266) and topic cards (#271) are to close.


### With the check ladder, 2026-12-09 (issue #273)

The third column: the same `init` (`--persona strong --today 2026-12-08`, no `--config`) on the
branch of #273, run the same way (one Claude Opus 5.5 agent in both roles, no helper agents, no
quality scorer, no per-turn tokens). The library was the same ten generated documents, this time
with their recommendation tables as rows (`python3 sim/test_library.py <folder> --rows`, then
`evidence_index.py library` as before: 18 rows, 5 topic cards for the round's decision points),
kept in a folder that the ledger's `library` setting named, as a learner's would be. Before the
run the four rows of the febrile neutropenia cards were marked confirmed, as an earlier round on
that topic would have left them; the pericarditis rows were not. Report:
`sim/reports/2026-12-09-strong` (`.md`, `.json`), whose **Check ladder** section gives the step of
each claim.

What happened, step by step: `turn` named `evidence_library.md` at the start (it now does when
the ledger names a library), and the examiner brought in only `cards.jsonl` and
`confirmed.jsonl`. The author wrote two claims from card rows (one per part's list) and cited
them. At the questions' check `evidence-match` answered claims 1 and 4 from the cards' confirmed
rows alone and listed claims 2, 3 and 5 under `misses`, with the command that copies the database
in; after it, claim 3 was settled from a row (read against its passage and confirmed), claim 2
from its passage and claim 5 (the oral doses, which the library does not hold) on the web. The
case's check used the database already in the folder: two cited card rows and two matched rows,
each read against its passage and confirmed (`evidence-confirm`), one passage, and the trial on
the web. Nine rows were confirmed at the end (four before), and the file was put back.

**What it shows.** The ladder works in a round as designed: the small files settle what they
hold without the database, a claim they miss brings it in once, and every claim records its step,
so the totals can be read off the report. Web lookups stayed low (12 against #260's 35); most of
them were one drug-dose claim that no guideline in the library gives. The rows the author cited
from the cards governed their claims, and both were confirmed for the next round.

**What it does not show.** The database was still needed in this round: only 2 of 11 claims
(the two whose rows were already confirmed) were settled by the small files, because one earlier
"round" had confirmed only four rows. The saving grows with the confirmed rows, round by round;
measuring that needs a run of several rounds on one library (or the owner's own, #274). The
library is the generated one of #261, so 9 of 11 is again a ceiling. Two artefacts of the test
library: its documents are Markdown, which have no pages, so a cited row came without the passage
of its page and was read against the passage its keywords found (`--full`); and the class "II"
of its ESMO-style tables was given to the rows as "IIa", so the outpatient rows did not match
their passage and that claim was settled from the passage, not the rows. Neither happens with
the PDFs of a real library. The items were written anew, so the claims differ from #260's and
#261's (11 here).

## Claims first on and off: the sheet (issues #718, #551)

Not measured yet. Every round fills its column by itself; the table is copied from the learner's
store, so nobody counts by hand. Two fields are written by `save` since 2026-12-24 and are absent
from older rounds.

What the owner does, once: in a chat, "prepare the next round with claims first off", play it; then
the same with claims first on; and one with it on and an empty bank, as a new user has. On the same
plan, the same day where possible. Then: "fill the sheet of `docs/usage-measurement.md` from my last
three rounds". Counts only are copied: no block's id with a topic, no text.

| Row | Where it is (session `S`) | Off | On | On, empty bank |
|---|---|---|---|---|
| Round and date | the ledger's session entry | | | |
| Helper tokens of the round's preparation | prepared after a close: the session **before** `S`, `usage.host.helpers.phases.preparation`; overnight: the run record `cme/task-run-<date>` | | | |
| Helper tokens while it was played | `S`, `usage.host.helpers.phases`: all but `preparation`, which is the next round's | | | |
| Words prepared, all kinds | `data/sessions/S.json`, `prepared_words`: the sum of `words` | | | |
| Of them per mark (`missed`, `partial`, `hit`) | the same, those kinds | | | |
| Teaching blocks (`teach`) | the same | | | |
| Of them sent, about | the same, the sum of `sent` | | | |
| Per-mark blocks: prepared, offered, sent as prepared | `blocks` and `offered` there; `prepared_feedback.as_prepared` | | | |
| Claims, by what settled them | `settled_by` (#551: `confirmed row`, `agreed reading`, `bank`) | | | |
| Sites refused in the preparation | `data/testing/S.json`, `fetch_refused` (testing mode) | | | |
| Waits | `timing` of the session document | | | |
| The owner's verdict on the feedback | `data/testing/S.json`, `feedback` | | | |

How to read it:

- `sent` is an estimate: a block's words times its share of three-word runs found in the message. A
  teaching block is written from, never sent as it stands, so its share says little.
- With claims first on, a prepared round's evidence file is composed by the engine from the claims
  check, and names only `bank`, `web` and `not settled`: it cannot show a confirmed row. The question of
  #551 is then read from `bank` against `web`, and from the rounds written at the session.
- The number of web fetches is not kept with the round; `network` in the ledger has the lines by job.
- Two or three rounds settle what is prepared and not sent. They do not settle quality.
