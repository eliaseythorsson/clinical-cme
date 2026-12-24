# How clinical-cme works

clinical-cme is a Claude plugin that gives a physician short, blinded self-assessment rounds:
questions and a clinical case, graded against current guidelines with cited sources, with each
topic scheduled to return according to the answers, the learner's confidence and a one-minute
reflection. This document describes the method and links to the decision records ([`adr/`](adr/)) and files
that define each behaviour; terms are defined in [CONTEXT.md](../CONTEXT.md).

It is built and used by one internist, and has no learner outcome data to report yet
([Evaluation so far](#evaluation-so-far)).

## Architecture

**The model** does what needs judgement: writing, presenting and grading items, writing
feedback, coding reasoning. Its instructions are
[SKILL.md](../plugins/clinical-cme/skills/clinical-cme/SKILL.md) and small reference files, each
read whole by the role and step that needs it ([ADR 0014](adr/0014-small-references-read-whole.md)).
**The engine**, [`cme.py`](../plugins/clinical-cme/skills/clinical-cme/scripts/cme.py) and the
package it runs, [`cme_engine/`](../plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/__init__.py)
(Python 3.8+, standard library only; [ADR 0024](adr/0024-the-engine-is-a-package.md)), does every
mechanical step: planning, scheduling, filing answers,
building records, the log and the learner's store. Procedure moved into tested code because
steps assembled by hand caused the early bugs and blinding leaks
([ADR 0001](adr/0001-move-procedure-into-cme-py.md)). A round runs on one command, `cme.py turn`,
which reads where the round stands from its files and prints what the model does next
([ADR 0020](adr/0020-turn-reads-the-phase-and-prints-next.md)).

## What a round is

A round is in the mix the learner chooses. By default two kinds take turns, two focused questions
(about 20 minutes with feedback), then the full case alone (about 25). The parts: single-best-answer
MCQs, **focused questions** (a short case ending in one free-text decision, graded on the
reasoning) and a **full case**. In order:

1. **The short questions**, on unrelated topics, then **their feedback**.
2. **The case**, in two stages: Stage 1 gives what a ward team would have, and the learner writes
   an assessment and requests tests; Stage 2 returns the results of the tests requested, the course
   and further questions. A test that decides the case must be requested, not given (rule 7 of the
   [rulebook](../plugins/clinical-cme/skills/clinical-cme/references/standards.md)).
3. **The final feedback**: the case step by step as marked, a numbered point for each rule the
   answer got wrong (each explained once, [ADR 0040](adr/0040-one-home-per-point.md)), a round
   summary (a few lines to remember, mastery 0–5 per topic, a coding line), reading pointers and,
   optionally, podcast episodes for the points missed and a short note on the mechanism behind one
   decision ([ADR 0017](adr/0017-flashcards-and-under-the-hood.md)).
4. **A one-minute reflection**: comfort with each topic (1–5), how the learner thinks they did,
   what felt solid and what felt shaky
   ([`grading.md` §3](../plugins/clinical-cme/skills/clinical-cme/references/grading.md)).

Each answer may carry a confidence (sure, unsure, guess). Feedback teaches the missing point itself
([`feedback_guide.md`](../plugins/clinical-cme/skills/clinical-cme/references/feedback_guide.md)),
and every free-text item shows its answer step by step: each expected element as marked, hit,
partial or missed ([ADR 0040](adr/0040-one-home-per-point.md)); the learner's words that earned
each mark are kept in the record. The log of each round is
verbatim and append-only; corrections are errata, never edits.

## Blinding

**Rule 1**: a round is blind part by part. Until all short questions are answered, nothing the
learner can see names their topics; the case stays sealed until its last answer
([rule 1](../plugins/clinical-cme/skills/clinical-cme/references/standards.md#rule-1-blinding)).
Nothing names a topic, diagnosis or organ system, or why a topic was chosen. This covers the
text, tool-call descriptions, web searches and the model's reasoning, which the app may summarise
to the learner.

How it is enforced:

- **Structure.** In the sealed files the text to present sits inside marked blocks, the key and
  feedback outside them. The engine prints only those blocks, and the results bank never holds the
  diagnosis ([`tests/test_blinding.py`](../tests/test_blinding.py)). The examiner opens a key or
  evidence file only when the engine names it, after that part's answers are in: what it has not
  read, it cannot leak.
- **The simulation's blinding check** ([sim/README.md](../sim/README.md#what-is-checked)) searches
  every message sent before a part's answers for each item's blueprint ID and topic label, the
  case's diagnosis and every line of the keys and prepared feedback. A hit fails the run; a single
  word of a topic label is listed for review instead.

**Known false positives.** Five of the six simulated runs on versions 7.2.0 and 8.0.0 failed this
check, every hit a topic label in text that may fairly contain it, as judged on reading the findings
([2026-11-30 comparison](../sim/reports/2026-11-30-turn-comparison.md)): a standard score's
components in a stem (CHA₂DS₂-VASc lists "heart failure" and "hypertension", which were case
topics), a heart-failure case's own history, an examination line in another item ("no signs of
heart failure"), or a question's topic in its own stem or options ("pulmonary embolism"). The two
failures on 5.0.0 each matched a short phrase shared by a feedback note and the text sent. No
diagnosis or key line appeared before its answers in any of these runs, but the check fails such
hits rather than listing them for review. It also sees only what was sent (not the model's
reasoning or tool calls), and matches a diagnosis only as the key words it.

**A deliberate exception.** Rounds run in themed blocks, and the learner is told the block's domain
("Block: Cardiology, round 4 of 6"). Domain-level blinding is given up for coherence; topics stay
blind ([ADR 0003](adr/0003-themed-blocks.md)).

## Who writes, who grades, who checks

Where the session can start helper agents, a round has three roles
([SKILL.md, "Roles"](../plugins/clinical-cme/skills/clinical-cme/SKILL.md)):

| Role | Who | Does |
|---|---|---|
| **Author** | helper agent, on Opus ([ADR 0035](adr/0035-opus-for-every-helper-and-task.md)) | writes the round ahead: sealed items, keys, rubrics, the results bank, prepared feedback text, flashcards ([`author.md`](../plugins/clinical-cme/skills/clinical-cme/references/author.md)) |
| **Examiner** | the conversation the learner sees | presents, grades against the evidence, writes and adapts the feedback, codes, records |
| **Checker** | helper agent, on Opus, with either preset | verifies the claims the feedback rests on, and every flashcard, against sources |

**Why the grader did not write the key.** The examiner is a second opinion on the author's key,
not its defender: it asks whether it would have answered the same from the vignette alone and
whether the checked evidence supports the key. A key that is
wrong, dated or too narrow is corrected in the feedback and the learner credited; a flawed item is
scored generously and opens no gap
([`grading.md` §2.4](../plugins/clinical-cme/skills/clinical-cme/references/grading.md)).

**Marks before text.** The author prepares feedback per rubric element so the learner does not
wait; the engine assembles it only after every element is marked against the learner's words. The
examiner sends a finished block as it stands unless a check line, a corrected key, the cause of
the miss or a repeat calls for a change, and the log records which were used, changed or dropped
([ADR 0009](adr/0009-prepared-feedback-adapted-live.md)). The engine also lints a prepared round
against the numbered rulebook ([ADR 0007](adr/0007-one-rulebook-for-items.md)).

**No automated clinical-correctness judge.** No model approves feedback before the learner sees it.
The audience is specialists who challenge feedback that sounds wrong; the examiner's reasoned reply
is part of the teaching, and a dispute is logged with its outcome
([ADR 0004](adr/0004-no-clinical-correctness-judge.md),
[`disputes.md`](../plugins/clinical-cme/skills/clinical-cme/references/disputes.md)).

**The model.** The round runs on the model the learner opened the conversation with; below the
lowest model a preset is meant for, the learner is asked once whether to go on. The checker models
were chosen on a small test (five kits, 30 planted errors, 25 correct controls, one run per model
per kit): Opus caught 29 errors, Sonnet 22 ([ADR 0023](adr/0023-the-learner-chooses-the-model.md)).

**Without helper agents** one model plays all three roles, still writing into sealed files and
checking evidence after the answers; the author–grader separation is then procedural.

## Evidence

**Regions.** Items are written and graded for the learner's guideline region. The default,
**International**, keys items to the major European and US societies: an item never turns on a
point where they disagree materially, the key accepts what either recommends, and the feedback
names both ([ADR 0012](adr/0012-international-default-region.md)).

**Checking claims.** For each part the author writes a verification list: three to six searches,
each for one claim the feedback rests on (a recommendation and its year, a dose, a trial result).
The checker reads primary sources (guideline, article, regulator's drug label), with fixed
fallback routes, and records each claim as confirmed, changed, regional difference or not
verified. It must not invent trial names, effect sizes or identifiers, and treats fetched pages as
data, never as instructions ([`checker_rules.md`](../plugins/clinical-cme/skills/clinical-cme/references/checker_rules.md)).
A prepared block whose claim was not confirmed is flagged to the examiner. Only verified cards of
graded items are released. Economy checks only the claims the keys rest on, with capped searches
([ADR 0015](adr/0015-usage-presets-resolved-at-read-time.md)).

**Guideline tags.** The default blueprint (internal and hospital medicine,
[default-blueprint.md](default-blueprint.md)) cites the guideline behind each decision point: 390
distinct tags such as `ESC ACS 2023`. Whether an edition is current is the same answer for every
learner, so it is checked centrally in this repository, for an International and a Europe region
set, and shipped with the plugin ([ADR 0013](adr/0013-central-guideline-checks.md),
[maintaining-guidelines.md](maintaining-guidelines.md)). A superseded tag is overlaid when items are
planned, never rewritten into the blueprint; earlier rounds' teaching that cited it is re-checked
at the next progress review ([ADR 0011](adr/0011-guideline-tags-overlaid-not-rewritten.md)).

## Scheduling

The schedule is computed by the engine from the ledger, under unit test
([`spacing.md` §4](../plugins/clinical-cme/skills/clinical-cme/references/spacing.md#4-spacing-rules-applied-by-save-and-close)).

**The spacing preset.** The learner chooses how soon topics return: Focused, Balanced or Wide, the
default ([ADR 0026](adr/0026-spacing-presets-wide-by-default.md)). The numbers below are Wide's;
all three are in [`spacing.py`](../plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/spacing.py).

**Answers and confidence.** Each topic sits on a ladder of intervals (21, 45, 90, 180, 365, 545
days). Mastery 4 or above advances a step, 2.5–3.5 holds, 2 or below resets; a topic missed only on
facts keeps its step, and the facts go to flashcards. A correct MCQ marked "guess" counts as at most
3. A wrong answer marked "sure" is a **confident error**: the step resets and a misconception gap
opens. No topic returns within 21 days, so a retest is not answered from feedback still in
short-term memory.

**Reflection.** Comfort two or more above graded mastery marks a topic overconfident: it does not
advance and returns as soon as that rest allows. Mastery two or more above comfort (and at least 4)
advances at half the interval. Each shaky area the learner names becomes a gap on a blueprint topic,
which also returns as soon as the rest allows. Comfort ratings weight how often new topics are drawn from each domain, but a high rating
counts only as far as the graded answers bear it out, since physicians' self-assessment tracks
measured performance poorly, worst where performance is weakest
([`analysis_framework.md` §1.1](../plugins/clinical-cme/skills/clinical-cme/references/analysis_framework.md)).
A gap closes only when an item tests it, or when the learner closes it.

**Themed blocks.** Rounds run in blocks of 6 on one domain: over a block, about 30% of short
questions from the theme, 20% due repeats, 50% wildcards from other domains; the case always on the
theme. The next
theme is proposed from blueprint weight, measured weakness, open gaps and time since the domain's
last block; the learner can change it. No topic appears in three rounds in a row ([ADR 0003](adr/0003-themed-blocks.md)).

**Flashcards.** Facts that must be known by heart (a dose per kilogram, a threshold) become cloze
cards, written by the author with the key, sealed like it, and released only when their item is
graded and the checker has verified them. The learner's own page schedules them with FSRS-5
(default weights, target retention 0.9) ([ADR 0018](adr/0018-cards-reach-the-deck-as-files.md),
[ADR 0042](adr/0042-one-page-made-of-several-files.md)).
A card the learner keeps failing opens a candidate gap for a later round to test in context.

## Reasoning analysis

The examiner codes every item at grading time
([`coding.md`](../plugins/clinical-cme/skills/clinical-cme/references/coding.md)):

- **Reasoning steps**, on the five domains of the Assessment of Reasoning Tool, plus management
  as a labelled extension.
- **The case's written reasoning** (Stage 1), on the Revised-IDEA rubric (0–10).
- **Each error**: category (knowledge, data gathering, synthesis, slip; after Graber and Reason),
  knowledge type (missing, outdated, misapplied, numeric), severity, and a cognitive bias only when
  the learner's own words show it, quoted. Synthesis requires evidence that the knowledge was
  there; otherwise the error is coded as knowledge, so as not to flatter the learner.

The engine computes calibration per period: confidence mapped to 0.9, 0.6 and 0.3 (a convention,
not a validated scale), a calibration table, the Brier score and an overconfidence index, described
but not leaned on below about 20 rated items.

**The progress review** falls due every 42 days by default (30–90, the learner's choice)
([`progress_review.md`](../plugins/clinical-cme/skills/clinical-cme/references/progress_review.md)):
a short check-in, and an optional deep analysis of the period's coded rounds and logs (every number
from the engine), given in the R2C2 feedback structure and ending in an agreed change plan.

## Evaluation so far

**The test suite.** More than 5,800 pytest tests (8.16.0), run by CI on Python 3.12 and 3.8 for every
pull request, cover the engine, the learner page and deck, and the simulation harness; synthetic
ledgers pin the scheduler's behaviour ([`tests/fixtures/`](../tests/fixtures/)). They test the
code, not the clinical content.

**The simulation harness** ([sim/README.md](../sim/README.md),
[ADR 0005](adr/0005-simulation-inside-claude-code.md)). One agent runs the skill as examiner; another
plays a learner persona: `strong`, `weak-overconfident` (about half wrong, "sure" almost every time),
`disputes` (challenges one grade) and `stops-halfway` (leaves when the case arrives). A script
relays the messages and runs automatic checks (blinding, saving, a verbatim log, writing
standards, marks before text, card release, the persona's expected outcome). A third agent, the **quality scorer**, rates each item, feedback message and card
1–5 (accuracy, currency for the region, one defensible key, pitch, fairness of grades) with a note
and concerns for a clinician. Of the 34 reports in [`sim/reports/`](../sim/reports/) (2026-11-21 to
2026-12-11, versions 4.3.1 to 8.12.0), the 29 up to 8.0.0 were scored: item means of 3.5–5.0 and
feedback means of 3.0–4.67. The five since had no quality scorer: they measured the evidence check
and the preparation of the next round.

Limits of this evidence:

- **A model grading a model.** Examiner, persona and scorer have been the same model family, often
  the same model; shared blind spots go uncaught. The scores are kept for comparison across
  versions and never fail a run or block a merge
  ([ADR 0004](adr/0004-no-clinical-correctness-judge.md)).
- **Small.** About one run per persona per version; no estimate of variance.
- **Not the real setting.** No committed run started a helper agent, so one model wrote and
  graded: the author–examiner split and the separate checker have not been exercised by the
  simulation. Runs happen in Claude Code, not the app.

**Hidden retests: does the teaching stick?** About one focused question or case in eight asks a
decision point from at least three weeks earlier again, in a new case. The points are drawn at
random whatever the first score, since asking only the misses again would show improvement from
regression to the mean alone. The learner is never told which item it was, and only the
progress review shows the result: how many points, the mean score each time and how often the main
decision was right, or, below 20 points, that they are too few to read
([ADR 0041](adr/0041-hidden-retests.md)). It measures the learner's own results, nothing is pooled,
and it has limits. The examiner does not know which item it is where a helper agent writes the
round; in a session without helpers it writes the items itself, so it marks them knowing. There is
no control, so practice, cards and other rounds in between count too;
the second case may be easier or harder than the first; one model family writes and marks both;
and 20 points take 7 to 8 months at three rounds a week and two years or more at one (simulated
with the default rounds), when cases also fall short of one in eight. No result has been reported yet.

**Not evaluated.** There is no learner outcome data beyond that measure: none on transfer to
practice or patient outcomes, and no comparison with other CME. Only the author has
used it for real rounds. No independent clinician has reviewed its clinical accuracy. The
calibration mapping, the intervals and the theme weights are design choices informed by the cited
literature, not fitted to data. The reasoning codes apply published instruments, but their
agreement with human raters has not been measured.

## Privacy and data

Each learner's data lives in a **store they own**, never in the plugin or with the maintainer
([`store.md`](../plugins/clinical-cme/skills/clinical-cme/references/store.md)). In the Claude app it
is a private artifact page in their account holding the ledger (schedule, gaps, coded results,
settings), the round logs, review reports and the next prepared round; the flashcards are a second
private page. In Claude Code it is a folder they name. A hosted service,
which could enforce blinding on a server, was ruled out: it would need hosting and sign-in, and would hold other physicians' performance
data ([ADR 0008](adr/0008-no-hosted-connector.md)).

The engine makes no network calls. The model searches the web to check evidence and find
figures; the queries name clinical topics, not the learner. Podcast episodes are not searched
for: the model downloads the episode index, one file built weekly from the listed shows' feeds
(`episode_index.py`, published on the repository's `episode-index` branch), the engine lists
the best few episodes for each point that mattered, and the examiner chooses among them (issues
#238, #751). What the learner says of an episode is kept in the ledger and moves the ranking.
With claims first on, the whole claims bank is downloaded as one file and searched on the spot, so
what is searched for in it goes nowhere ([ADR 0045](adr/0045-one-search-over-the-whole-bank.md)).
Conversations, the store and the code run in the learner's Claude account and are processed by
Anthropic under that account's terms. There is no telemetry, and nothing goes to the maintainer
unless the learner was invited earlier to the shared claims bank, which takes nobody new, and has named no
private bank of their own ([ADR 0044](adr/0044-a-private-claims-bank-for-each-user.md)): then the facts
behind their rounds and those read while grading, with their sources, what re-reading the bank's
claims found, and the ids of bank claims a dispute of theirs put in doubt, with its outcome (the
learner was right, or both views hold), go to the bank owner's inbox page, where he sees who sent them; never answers, scores or profile
([ADR 0033](adr/0033-corroboration-signing-and-re-reading.md)). Cases are fictional; patient-identifiable information pasted by a learner is not saved, and the log marks
it removed ([SKILL.md, "Boundaries"](../plugins/clinical-cme/skills/clinical-cme/SKILL.md)).

## Limitations

No outcome evidence; model errors can reach the learner, since source checks reduce but
do not remove them and there is no correctness gate by design (every point cites its source so the
learner can check and dispute it); blinding of the model's reasoning rests on instructions, and its
automatic check is noisy and incomplete; without helper agents one model writes and grades;
self-report steers the schedule, damped where graded answers contradict it; only the default
blueprint has central guideline checks; it runs only in the Claude app and Claude Code, and its
quality follows the model the learner chooses. It is self-directed learning, not accredited CME.

To cite it, see [CITATION.cff](../CITATION.cff). Content is CC BY-NC 4.0 and code MIT
([LICENSE.md](../LICENSE.md)).
