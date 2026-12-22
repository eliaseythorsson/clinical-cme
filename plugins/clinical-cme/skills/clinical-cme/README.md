# clinical-cme (version 8.16.0)

Blinded clinical self-assessment rounds for physicians, run by Claude. Rounds are made of
single-best-answer MCQs, focused questions (a short case ending in one free-text decision) and
full clinical cases, in the mix the learner chooses; by default two focused questions one round and
a full case the next. Answers are graded against current
guidelines with cited sources, a one-minute reflection feeds spaced repetition, every round is
logged in full, and a periodic progress review looks for patterns in clinical reasoning.

What changed in each version: [CHANGELOG.md](CHANGELOG.md).

## How a round works

1. **Questions, blind.** The learner sees each item without its topic, answer or sources; nothing
   in the conversation gives the answer away before it is committed.
2. **Feedback.** Each answer is graded with evidence-based feedback: the key decision, the
   guideline behind it, and reading or listening to follow up.
3. **Reflection.** One minute on confidence and what to revisit, which sets when each topic
   comes back, within the learner's spacing: **Wide** (the default: three weeks to a year and a
   half, about half of each round on new ground), **Balanced** or **Focused** (sooner).
4. **Record.** The round is saved to the learner's ledger and their page: scores, the full
   transcript, mastery by topic, reading list and settings.

Rounds can be **prepared ahead**, overnight if asked, so the next one starts at once. Every six
weeks by default a **progress review** reports calibration, recurring error types and reasoning patterns.

## What a learner can ask for

| Request | Examples |
|---|---|
| A round | "quiz me", "a cardiology round", "set up CME" |
| Round mix and settings | "add a focused question", "two focused questions, then a case", "sessions of 30 minutes", "use kPa", "use UK guidelines" |
| Level and goals | "I'm a fellow now", "aim at the exam in May", "make it harder" |
| Usage | "use less of my usage" (Economy), "full quality again" (Full) |
| Spacing | "spacing focused", "spacing balanced", "spacing wide" |
| Preparation | "prepare my next round", "prepare my rounds overnight" |
| Review and search | "how am I doing?", "find my cases on sepsis", "turn S0042 into a teaching case" |
| Corrections | dispute a grade, "record that as 4", "I know this, stop bringing it back" |
| Data | "show my page", "give me my data", "move my data to a folder" |

## Where the data lives

The skill holds no personal data. Each learner's first run creates their own store:

- **Claude app** (desktop, web, mobile): a private "Clinical CME" page that the learner owns and
  can open on any device. Nothing is shared unless they share it.
- **Claude Code**: a folder the learner names.

"Give me my data" exports everything as one file, which can be imported again.

## Requirements

Python 3.8 or later in the session (standard library only); in the Claude app, **Code execution
and file creation** on under Settings → Capabilities. Supported in the Claude app and in
Claude Code; other assistants and the API on its own are not supported. Helper agents, web
search and scheduled tasks are used where the environment offers them.

## Contents

```
SKILL.md                      the round protocol: what needs judgement (presenting, labelling the
                              learner's messages, grading, feedback); the procedure is `turn`'s
CHANGELOG.md                  what changed in each version and page update
scripts/cme.py                the state engine (turn, start, present, save, close, prepare, finish-prepare, stats …)
scripts/cme_engine/           the engine's code, one module per part (cme.py runs it)
scripts/turn.py               a round's steps: `cme.py turn` reads the phase and prints `next`
scripts/turn_sent.py          the part of turn.py that files what was sent (`turn --sent`)
references/store.md           the store: documents, tools, kinds of store, setup, recovery, export
references/publishing.md      reading the store and publishing what a job wrote (every job)
references/state_schema.md    the index of the ledger and command files below, by section
references/state_layout.md    §1, the ledger's layout and top-level fields
references/state_settings.md  §1.1, the fields of config and profile
references/state_session.md   §1.2, a session entry
references/state_usage.md     §1.3, a round's usage record
references/round_forms.md     §2, the grading form and the round record
references/reflection_form.md §3, the reflection form, applying a round again
references/spacing.md         §4–5, spacing rules, evidence depth, the caps
references/spacing_theme.md   §4.1, blocks and themes
references/spacing_policy.md  §4.3, the spacing policy and its settings
references/commands.md        §6, every command's options (generated list)
references/commands/          one file per command: what it reads, writes and prints (generated)
references/work_folder.md     §6.1, the work folder's files (generated table)
references/round_clock.md     §6.2, the round's clock, the learner's pace and the hint
references/page_state.md      §7, the page file and the page settings
references/prepared_round.md  §8, the prepared round
references/ledger_mapping.md  §9, moving a ledger to a two-level blueprint
references/guideline_records.md  §10, guideline tags and their check records
references/standards.md       the rulebook: numbered rules for items, keys and kits; what the lint checks
references/standards_region.md     rule 2, guideline region (read by the checkers too)
references/standards_kits.md  rule 8, what a kit contains (read by the checkers too)
references/standards_kits_hood.md     rule 8's Under the hood note (the author)
references/standards_kits_figures.md  rule 8's Figures section (the author; a checker with finding lines)
references/standards_listening.md  rule 8's Listening section (read by the examiner too)
references/standards_positions.md  rule 12, the learner's position notes (read by the checkers too)
references/standards_basis.md      rule 14, basis questions (the author, when the plan has one)
references/standards_lint.md  what the lint checks, and its heuristics
references/standards_lint_claims.md  the lint with claims_first: claim ids and rank words
references/case_design.md     how items are designed (realism, rarity, pre-flight, novelty)
references/question_design.md MCQs and focused questions (case_design.md §6, §11)
references/case_formats.md    the case's formats (case_design.md §5)
references/drills.md          building an item around a drill (a thinking pattern to practise against)
references/grading.md         the examiner's brief: verifying, marks before text, the draft,
                              live text, reflection prompt, the log
references/feedback_guide.md  what the feedback says (examiner and author): guidance, each
                              section, evidence briefing, scaling, the rules it keeps
references/feedback_live.md   what the examiner writes live: the messages' order, round summary,
                              figure links, sibling line, length
references/evidence_depth.md  how far behind the recommendation feedback goes on a topic known well
references/listening.md       the final feedback's Listening section: an episode for each point that mattered
references/coding.md          coding a round at grading time (ART, Revised-IDEA, errors)
references/disputes.md        disputes, scores and gaps the learner sets, the learner's stop
references/author.md          the author's brief: how a round's items and prepared feedback are written
references/author_revise.md   the author's pass back on a written round (headers, revise)
references/evidence_check.md  the checker's brief: how the evidence is verified
references/checker_rules.md   the rules every checker works to, and the other routes to a source
references/evidence_library.md  a learner's own library of documents: bringing its index into a round
references/tag_check.md       the tag checker's brief: is a cited guideline still the one to cite
references/analysis_framework.md  the deep review, and calibration as `stats` reports it
references/session_log.md     the per-session document, errata, search, teaching export
references/progress_review.md the periodic review
references/onboarding.md      first run, FAQ
references/missing_tools.md   the message to send when a tool is missing
references/preparing.md       preparing a round ahead: what is made ready, after the close
references/prepare_only.md    prepare-only sessions and overnight (always-ready) preparation
references/unprepared.md      a round that was not prepared: written at the session
references/requests.md        requests other than a round, testing mode, round variants
templates/page.html           the learner's page, published at setup
templates/deck.html           the flashcard deck (CME Flashcards), published at the first close with cards
templates/blueprint.json      default internal/hospital-medicine curriculum, two levels (also blueprint.md)
templates/guideline_checks.json  central check records of the default blueprint's guideline citations
templates/resource_library.md dependable sources by domain
templates/podcast_shows.json  the default podcast shows with their feeds, whose episodes the episode index holds
templates/episode_snapshot.jsonl  the newest episodes of each show by title, read when a round cannot fetch the index
blueprints/                   checked blueprints for other specialties, and how one is contributed
LICENSE.md                    content CC BY-NC 4.0, scripts/ (the engine) MIT
```

## Sharing and licence

The folder can be given to colleagues as it is: install the plugin (step by step in the
[plugin README](https://github.com/eliaseythorsson/clinical-cme/blob/main/plugins/clinical-cme/README.md))
or copy this `clinical-cme` folder into a skills directory. Content is licensed CC BY-NC 4.0 and
the engine (`scripts/`: `cme.py`, `cme_engine/` and `turn.py`) MIT; see [LICENSE.md](LICENSE.md).

Self-directed learning, not accredited CME. Content can contain errors; feedback cites its
sources so that every point can be checked.
