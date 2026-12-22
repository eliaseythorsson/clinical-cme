# Reading load: reference text each role reads, per turn (#92)

Every learner pays for the reference text the skill reads in every round. This file counts it
per role and turn, in characters (Python `len` of the file as UTF-8 text).

**How it is counted.** A pointer to a section of a file loads the whole file: a role reads a
reference with one file read, so "`store.md` §4" costs all of `store.md`. Hence the rule since
#92: a reference is a small file read whole by the turn that needs it, and a large one is split
rather than pointed into. `SKILL.md` is loaded with the skill in every round and is not counted
below; nor are the round's own files (sealed files, kits, evidence files, draft), the forms
`cme.py` prints, or a helper's start-up (the app's instructions and tool definitions: about 13k
tokens for the plugin's agent types, ADR 0034).

**The guard.** The roles, the files each opens and each role's ceiling are `READING_LOAD` in
`maintain.py`; `python3 maintain.py reading-load` prints the table below, and
`tests/test_reading_load.py` fails when a role reads more than its ceiling, when this table
differs from the printed one, or when a helper brief the engine starts is in no role. Growth is
then a decision made in review: raise a ceiling only with the reason in the PR; lower it when a
role is cut. After changing a reference, paste the command's output here.



Only when needed, on top of the rows above: the examiner's `evidence_depth.md` (a `depth` above
1) and `disputes.md` (a dispute, a learner-set score, a stop); its `publishing_stores.md` (the
store is a folder or carried files), `publishing_page_update.md` (`index.html` is in the publish
set) and `grading_verify.md` (a part has no evidence file once its answers are in), which its
second row counts together (#484); the author's `drills.md`,
`standards_lint.md` (when `keys` finds something), `author_revise.md` (a pass back) and
`evidence_depth.md` (an item with a `depth`: it holds the kit's `deeper` block, #482). The
author's optional files (listening, positions, a basis question, topic cards with
`author_library.md`, and `standards_cards_rewrite.md` for cards to rewrite) are read
only when the plan turns each on, so a round costs between the author's least and most rows.
`standards_kits_claims.md` (rule 8's teaching blocks) is read only with `claims_first`: by that
author and the round checker, not by the default author or the evidence checker (#483).
`standards_lint_claims.md` (the lint's claim ids and rank words) is likewise read only with
`claims_first`: by that author and the round checker's item check, which no longer reads the rest
of `standards_lint.md` (#486: the round checker's rows fell by 5,306 characters).
Rule 8's Under the hood note (`standards_kits_hood.md`) and its Figures section
(`standards_kits_figures.md`) are files of their own (#486): the author reads both by default
(the note and figures are on unless the plan says otherwise), no checker reads the note's rules
(the lint checks its form; its claims are on the verification list like any other), and the
evidence checker reads the Figures section only with `evidence_figures.md`, when its kit has
finding lines. Each evidence checker reads 3,639 characters less and the round checker 3,593;
the author's rows grew by about 600 for the pointers, the one ceiling raised in #486 (by 500).
`standards_cards_writing.md` (rule 13's known facts, caps, the one figure with Economy and what
`cme.py` blocks) is read by whoever writes cards, the author and the examiner for a requested
card, never by the evidence checker (#483: the author's rows grew by 328 characters, each
checker's fell by 4,378).
The evidence checker does not read `standards_listening.md` (it has nothing to check in a kit's
Listening section, #483), and reads `standards_positions.md` only when a line of its list asks
whether guidance changed since a date (a position note), and `evidence_rows.md` with
`standards_evidence.md` (rule 16) only when `evidence-match` prints a `read` line: an index with
recommendation rows, a row the author cites, a claim the small files leave to the learner's library
(`misses`), or no index yet with a library the learner keeps to bring in (a library brought in
without rows gives none, #567); and `evidence_scope.md` only when its
brief names `Scope: keys` (Economy) or `Scope: cards` (a requested card, cards from past rounds).
It opens `standards_cards_rewrite.md` only when a kit holds a card marked
`rewrite` or a `suggestion` block. `standards_checks.md` (which rule `cme.py` checks) is read by
no role in a round.
The evidence checker opens `evidence_figures.md` only when its kit has finding lines (figures
on); `evidence_self_check.md` is the examiner's, when no checker ran. An author started for one part reads only that part's design file (`question_design.md` or
`case_formats.md`); one writing both parts, at once or one after the other, reads both. A round
written at the session (`unprepared.md`) has the same author and checkers, started during the
round. `state_schema.md` is an index: its sections are files of their own
(`state_layout.md`, `state_settings.md`, `state_session.md`, `round_forms.md`, `reflection_form.md`, `spacing.md`, `spacing_theme.md`,
`spacing_policy.md`, `commands.md`, `work_folder.md`, `round_clock.md`, `page_state.md`, `prepared_round.md`, `ledger_mapping.md`, `guideline_records.md`), opened one at
a time when `SKILL.md`'s table says, and the forms `cme.py` prints say what a step needs. `tests/test_skill_docs.py` checks that every
"`file.md` §N" pointer into the split files names a section that exists, and
`tests/test_standards.py` that every rule a brief cites is in a file its role reads.

A command is looked up in its own file, `commands/<command>.md`, one generated file per command
(#477, ADR 0036): 170 to 8,528 characters, where the single table was 63,825. `commands.md` keeps
every command's options (4,375). `tests/test_tables.py` compares each file with the engine's row
and holds every one under 9,000 characters; the table's second row shows the largest.

`tag_check.md` no longer says how the tag lists are made or what the engine does with the
results (1,121 characters, cut, not moved: `guideline_records.md` §10 holds both; #486), so each
tag checker reads 8,939 in place of 10,060, and its ceiling, which was loose, is 9,500.
Measured and not done in #486: the three briefs the round checker reads step by step
(`solver.md`, `claims_check.md`, `item_check.md`) repeat `round_check.md`'s rules and still speak
as three agents; about 1,000 characters, of which 520 are plain repeats. The rest words the blind
solve, so it waits for benchmark rounds.

Three lookups were split again where their sections are looked up apart (#486): the reflection
form (§3, 5.6k) out of `round_forms.md` (21.2k → 16.0k), the round's clock (§6.2, 3.7k) out of
`work_folder.md` (15.1k → 11.7k), and the theme (§4.1, 6.2k) and the spacing policy (§4.3, 6.8k)
out of `spacing.md` (29.3k → 17.2k). `state_layout.md` (39.6k, one section) keeps the skeleton and the top-level fields (16.9k); the
fields of `config` and `profile` are `state_settings.md` §1.1 (18.0k) and a session entry
`state_session.md` §1.2 (5.7k), each pointer repointed to the file that holds its field. Section numbers are kept. A lookup saves only when it
happens: how often is for #461's measured runs.

The cause of a miss (`coding_cause.md`: the error categories, their decision rules and the
knowledge types; the categories' examples stay in `coding.md` §3) moved out of `coding.md` §3 in #716, so that the examiner gives
the cause with the mark and the feedback follows it: it is read in turn 1, not turn 2. Turn 1's
ceilings rose by 2,500 and turn 2's fell by 2,000. To make room, `grading.md` lost its table of
the files `turn` names (a sentence now), the list of what the draft holds (the draft shows it),
the basis-question bullet (the form's `given.basis` says it) and how `close` uses the reflection
(`reflection_form.md` §3). With listening on, a round's first two turns read 949 characters more
than before: the cause table and the record line in `feedback_live.md` (§4, §4.3, #715). The deep
review reads `coding_cause.md` beside `coding.md` (its ceiling +500).

One home per point (#749, ADR 0040) changed what the feedback's three files and rule 8 say: the
rubric and the model answer became the answer step by step, the per-element briefings became
numbered points, pearls and the per-hit blocks went, and the gap summary became the round summary.
The new parts (the principle, rule 9's step, the points' order, the fourth test) are about 1,000
characters more than what they replaced, after `feedback_guide.md` §7 and `feedback_live.md` §5
were cut: the seven rows that read `feedback_guide.md` (the examiner's two and the author's five)
each rose by 1,000. Against that, the final message of the round that prompted it came out about
1,200 words shorter when rewritten in the new shape (ADR 0040; a live round is still to be
played), and the author writes no pearls and no block for an element answered well.

A progress review reads in two steps (#485): `progress_review.md`, `publishing.md` and
`review_guideline_check.md` (the guideline-change check, which every review runs) for the
check-in; `analysis_framework.md` and `coding.md` only once the learner has chosen the deep
analysis. `analysis_sources.md` (the framework's references) is read by no role unless the
learner asks for a reference. The deep analysis's larger load is not in this table: the period's
session documents. `cme.py review-files` writes each without the feedback as sent (about 4,500
words a round, `feedback_live.md`), which goes to a file opened only when a point needs it; the
command prints the characters of both, so a review's own output says what was set aside.
Measured and not done: `coding.md` §4–§5 (1,690 characters the review does not need) to a file
of their own, because every round's turn 2 would pay about 150 characters for a saving a review
collects once in 30–90 days.
