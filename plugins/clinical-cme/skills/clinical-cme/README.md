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
| Claims bank | "export my claims bank", "stop reminding me to sign", "turn signing off", "claims first off" |
| Data | "show my page", "give me my data", "move my data to a folder" |

## Where the data lives

The skill holds no personal data. Each learner's first run creates their own store:

- **Claude app** (desktop, web, mobile): a private "Clinical CME" page that the learner owns and
  can open on any device. Nothing is shared unless they share it.
- **Claude Code**: a folder the learner names.

The medical facts behind the rounds, each with its source, are kept there too, in a private claims
bank of the learner's own. It starts empty and grows with every round. On the page, a Signing view
lets the learner sign those facts; doses in use stand first, and rounds never wait for it.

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
scripts/turn_briefs.py        the part of turn.py that composes each reader's brief from references/, cut to the round
scripts/turn_copies.py        the part of turn.py that files a message from the app's copy of it (`--as-sent`)
references/                   small files, listed in index.md; in a round, composed into one brief per reader; each
                              opens with who reads it and when. Good ones to start with:
                              standards.md (the rulebook for items), grading.md and
                              feedback_guide.md (the examiner), author.md, evidence_check.md (the
                              checker), store.md (where the data lives), onboarding.md (setup, FAQ)
references/state_schema.md    the index of the ledger and command files, by section
references/commands/          one file per command: what it reads, writes and prints (generated)
templates/folio/              the learner's page (index.html, folio.css, js/, fonts/, icons), published at
                              setup: sessions, cards, progress, blueprint, library, reviews, settings
templates/deck.html           the older flashcard deck (CME Flashcards), for cards not moved to the page yet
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
