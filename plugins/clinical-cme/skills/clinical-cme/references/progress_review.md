# Progress review (every 30–90 days, as the learner chose)

A periodic look back that resets goals and settings. Two parts:

- **Check-in**, always: about 5–10 minutes.
- **Deep analysis**, offered every time: the assistant reads the coded rounds and the session log and
  gives personal, candid feedback (strengths, weaknesses, thought errors, knowledge errors,
  calibration, progress), ending with an agreed change plan and a saved report.

`status` reports `review_due` when `review_interval_days` has passed and at least three
sessions were done, or the interval plus 21 days has passed regardless. A snooze always wins.

## When to run it

- When `review_due` is true at the start of a session: offer it in one line (now · after
  today's round, the default · postpone a week with `snooze`). Do not let it crowd out the round.
- Any time the learner asks ("how am I doing", "review my progress", "analyse my answers").

Offer the two parts in one question (as structured choices where the app offers them):

> Your review covers <n> sessions since <date>. **Check-in** (5–10 min): figures, goals and
> settings. **Deep analysis** (I read your coded answers and the session log, then give detailed
> and critical feedback with a written report; it takes me 15–30 minutes and you about 10 to
> read and discuss): **both** (recommended) · **check-in only** · **deep analysis later this week**.

If some of the period's older sessions have no transcript (only scores, gaps and coding), say so.

**What to read.** Every review: this file, `publishing.md` and `review_guideline_check.md`. Only
once the learner has chosen the deep analysis: `analysis_framework.md`, and `coding.md` with it
(the review counts its codes). A check-in alone reads neither.

## 1. Gather

1. Read the store and `open` the work folder (`publishing.md`), then `python3 cme.py stats --work <work>`. Use only these figures and the
   state; never estimate numbers in prose. It lists the period's session IDs.
2. With the deep analysis on: take the period's session IDs from `stats` (or the page file), and
   read those session documents into local files in `<work>/period` (the page: the read-files
   tool with up to the allowed number of paths per call; a folder: copy) — no transcript enters the conversation unread. Then
   `python3 cme.py review-files --work <work>`: it writes each as `period/read/<id>.md` (the case,
   questions and answers as they were, then the closing; the feedback as sent goes to
   `period/feedback/<id>.md`). Read the `read` files in batches of about six, take notes per batch in `<work>/review_notes.md`
   (patterns, quotations, session IDs) and rely on those notes rather than memory. Large periods
   (> 15 sessions): `analysis_framework.md` §2.1, step 5.
3. Run the guideline-change check (`review_guideline_check.md`) on `teaching_points_unchecked`.
   The blueprint's guideline tags were checked ahead: the default blueprint's centrally, shipped
   with the plugin, the learner's own while a round was prepared (`preparing.md` §1;
   `guideline_records.md` §10): report `stats` `guidelines` (tags checked, counts by status, the
   tags superseded, changed and uncertain, by name; `central.updated`, the date of the shipped
   records). Only when its `review_sweep_due` is above zero (swept tags the sweep did not reach
   ahead; on the default blueprint usually none), run it now, behind the scenes: `python3 cme.py tag-checks
   --work <work> --list <work>/tags`, one tag checker per entry of its `checkers`, together
   (`tag_check.md`), then `tag-checks --work <work>` with `--results <file>` for each,
   publish its `files`, and run `stats` again. Its `guidelines.teaching_to_recheck` (the
   teaching earlier rounds based on a tag found changed or superseded, centrally or by the
   learner's own checks) goes into the
   guideline-change check first. (Read `data/guidelines.json` with the store; without it
   `guidelines` says so.)
4. With the deep analysis on: draft the report (`analysis_framework.md` §2.6). Use a task list with neutral items.

## 2. Present (R2C2: relationship, reaction, content, coaching)

**Relationship and headline.** One screen:

**Your last N weeks**
- Sessions: *n* (≈ *x* per week; target *y*). Time: about *m* minutes in sessions, plus *r*
  of reading where older rounds reported it (say when timings are estimates). With timed rounds (`stats`
  `timing`): the median round against the budget, split into answering, waiting and reading,
  and its `hint`; the sessions it leaves out are older ones without measured time.
- Usage, with `stats` `usage`: the trend of its `last` rounds and `by_settings`, and its
  `note` (what is and is not counted) in one line.
- Items: cases, focused questions (mean score) and MCQs (accuracy), from `stats` `items`.
- Coverage: domains practised with mean latest score; blueprint domains not yet touched.
- **What you learned**: gaps resolved in the period, one plain line each, plus key learning
  points. The most useful part; keep it concrete. `gaps_resolved` holds only gaps closed by a
  retest; those the learner closed are in `gaps_closed_by_learner` and those the fact-gap pass
  handed to flashcards in `gaps_closed_by_cards` (#205): neither is "learned".
- Still open: persisting gaps, grouped by domain, shortest description each.
- Calibration: how often comfort matched performance; confident-but-low and good-but-unsure topics
  (below about 20 rated items: the pattern, not the numbers).
- Trend: topics that clearly improved or declined.
- Set by you: scores the learner set themselves, gaps they closed by request and topics they
  stopped (`analysis.period.learner_overrides`: `scores`, `mean_change`, `gaps_closed`,
  `stops`), one neutral line, only when there are any ("You set 2 scores yourself, on average
  1.5 above my grading, closed 1 gap without a retest, and stopped 1 topic"). A stop's score is
  among `scores`; its stops are counted apart. Counted apart from disputes (`grade_disputes`):
  a dispute changed the grading, these did not. The mean score includes the learner's scores;
  calibration uses the grading.
- Your positions: each position note in force (`stats` `positions`), one line each, in the
  learner's own words with its topic and date: **keep** or **drop** ("<topic label>, <the
  point>: '<the learner's words>' (since <date>): keep or drop?").
  Only when there are any. Do not argue them again (`standards_positions.md` rule 12); a note not kept
  lapses on its own about six months after it was set or last kept (`lapses`).
- With the deep analysis: its three-line headline, the reasoning-step profile in one line, the
  number of critical errors.

**Reaction.** Ask how this matches their own sense, and anything surprising or unfair. Wait.

**Content.** With the deep analysis, send the full report (as a page or file) and summarise it
in chat if it does not fit on one screen. Discuss what they want. Correct the report if their
context changes a finding.

**Coaching and check-in questions.** One message, or batches of structured questions:

1. Is the format working? Including the mix (MCQs, focused questions, full case): keep, or change?
2. Time per session and frequency still realistic? Compare with the actual numbers, without judgement.
3. Difficulty: too easy, about right, too hard?
4. Feedback length and depth? Keep the one-line coding?
5. Goals for the next period: anything to emphasise or de-emphasise (domains, exams, a new rotation)?
6. Updated self-ratings where their sense of a domain has changed.
7. Review interval: keep or change (30–90 days)?
8. With the deep analysis: agree two or three change-plan goals and the drills that support them
   (which patterns, how often; default one round in three).

## 3. Apply and record

1. **Report.** With the deep analysis, write the final report (Markdown, template in
   `analysis_framework.md` §2.6) to `<work>/report.md`, wrap it as
   `{"date": "…", "title": "CME progress review — <date>", "headline": "…", "report": "<markdown>"}`
   `python3 cme.py review-doc --work <work> --md <work>/report.md --headline "<headline>"`.
   The page renders it. Offer a shareable document (for an appraisal or revalidation
   portfolio) if they want one.
2. **Review JSON** → `python3 cme.py review --work <work> --review <work>/review.json` →
   publish every file in its `files` in one write (`publishing.md`; the report from step 1 is
   among them):

```json
{
  "doc": "reviews/2026-11-20",
  "headline": "Three lines", "summary": "Two-line summary of the period",
  "learner_feedback": {"format": "…", "time": "…", "difficulty": "about right", "feedback": "…"},
  "goals": ["…"],
  "config_changes": {"session_minutes": 25, "target_sessions_per_week": 2, "review_interval_days": 60},
  "profile_changes": {"aim": "the learner's own new paragraph, if what they are aiming at changed"},
  "domain_self_ratings": {"GEN": 2}, "domain_emphasis": {"GEN": 1.5, "RENAL": 0.7},
  "deep_analysis": true,
  "key_figures": {"sessions": 14, "mean_score": 3.4, "brier": 0.21, "errors_per_session": 1.8, "critical_errors": 2},
  "change_plan": ["Before closing a differential, name one diagnosis that would explain the unexplained finding"],
  "drill_targets": [{"code": "bias:premature_closure", "description": "Closing on the first explanation", "rate": 0.33}],
  "teaching_point_checks": [{"id": "S0012.2", "status": "superseded", "point": "…", "note": "What changed", "source": "…"},
                            {"id": "S0015.1", "status": "current"}],
  "positions": {"keep": ["P0001"], "drop": ["P0002"]}
}
```

- `positions`: the learner's answer on each position note: `keep` confirms it for another six
  months, `drop` ends it; a note not named stays as it was and lapses on its own.

- `domain_emphasis` multiplies the sampling weight for new topics (1.5 more, 0.5–0.7 less, 1.0 reset).
- `drill_targets` replaces the previous set; `[]` stops drills. Drills run until the next review.
- `teaching_point_checks` marked `changed` or `superseded` become pending errata, written into
  the next session's part B. The review itself never writes to the log.
- `review` closes the period: the current sessions move to `previous`, compact, and the next
  review date is set from the interval.

3. **Close** with one line on what changes from now on.

## After the review is saved

When `review` prints `network`, end with its `line` and its `sites`, one a line.

Recording a review changes the ledger, which sets aside any round prepared ahead. If the
review ran at the end of a session, prepare the next round now, in the same work folder
(`preparing.md` §2: it plans from the ledger the review wrote), after your last message of
the review.

