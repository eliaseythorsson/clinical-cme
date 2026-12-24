# clinical-cme

[![tests](https://github.com/eliaseythorsson/clinical-cme/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/eliaseythorsson/clinical-cme/actions/workflows/tests.yml)
![licence: CC BY-NC 4.0 content, MIT code](https://img.shields.io/badge/licence-CC%20BY--NC%204.0%20%2F%20MIT-blue)

Blinded clinical self-assessment rounds for physicians, as a Claude plugin. Rounds are made
of single-best-answer MCQs, focused questions (a short case ending in one free-text decision) and a
full clinical case, graded against current guidelines with cited sources. A one-minute
reflection drives spaced repetition, every round is logged in full, and a periodic progress
review looks for patterns in clinical reasoning.

Current version: **8.16.0** · [Changelog](plugins/clinical-cme/skills/clinical-cme/CHANGELOG.md) ·
[Skill documentation](plugins/clinical-cme/skills/clinical-cme/README.md)

## Features

- **Blind by design.** Topics, answers and sources stay hidden until each answer is committed.
- **Short rounds that take turns.** By default two focused questions, then a full case alone
  (about 20 and 25 minutes); the learner can set any two mixes, or one for every round.
- **Evidence-based feedback.** Grading cites the guideline behind each decision, checked against
  its source, for the guideline region the learner chooses (International by default).
- **Spaced repetition from reflection.** Confidence and the learner's own reflection decide when
  each topic returns; topics answered well get the studies behind the recommendation.
- **Reasoning analysis.** Rounds are coded for reasoning steps, error types and calibration, and
  summarised in a progress review every six weeks by default.
- **A page per learner.** In the Claude app, a private page shows sessions, mastery by topic,
  reading and listening, and settings, on any device.
- **Full or Economy.** Learners choose how much of their Claude usage rounds take.

## Install

The [plugin README](plugins/clinical-cme/README.md) is the step-by-step guide for physicians:
what to turn on first, how to install, the first round, and what to do if something goes wrong.
In short:

- **Claude app** (desktop or claude.ai, any paid plan): turn on **Code execution and file
  creation** under Settings → Capabilities. Then Customize → Plugins → Add → Add marketplace →
  `eliaseythorsson/clinical-cme-stable`, and add **clinical-cme** from the Discover tab. Once the plugin
  is listed in Claude's plugin directory, it can be added from Discover directly.
- **Claude Code:**

  ```
  /plugin marketplace add eliaseythorsson/clinical-cme-stable
  /plugin install clinical-cme@clinical-cme-stable
  ```

- **Without plugins:** copy `plugins/clinical-cme/skills/clinical-cme/` into a skills folder, or
  zip and upload it.

Then start a new chat and say **"set up CME"**. The plugin holds no personal data; each learner's
first run creates their own private store. New versions arrive as plugin updates.

[clinical-cme-stable](https://github.com/eliaseythorsson/clinical-cme-stable) holds a copy of the
version that has been tried ([docs/stable-version.md](docs/stable-version.md)). This repository is a
marketplace too, `eliaseythorsson/clinical-cme`, and gives every change on `main` as it is merged.

## Repository layout

```
plugins/clinical-cme/          the plugin (the only part that ships)
  .claude-plugin/plugin.json   plugin manifest
  agents/                      the helpers: author, claims-first author, checker
  hooks/                       the fetch gate (ADR 0037): hooks.json, fetch_gate.py, fetch_hosts.txt
  skills/clinical-cme/         the skill: SKILL.md, scripts/ (cme.py and its package cme_engine/;
                               fetch_source.py, the shell reader of ADR 0038, its
                               pdf_text.py and check_sites.py), references/,
                               templates/, blueprints/
.claude-plugin/                marketplace manifest
stable/                        marketplace manifest and README of the stable version's repository
docs/                          maintenance procedure, design notes, decision records (docs/README.md)
tests/                         pytest suite for the engine, the page and the simulation harness
sim/                           simulated rounds: an examiner agent and a learner persona
CONTEXT.md                     glossary of the project's terms
CITATION.cff                   how to cite the project
CLAUDE.md                      working rules for agents in this repository
maintain.py                    the maintainer's tools (pasted tables, blueprint-md, central-checks)
```

## How it works

The method (blinding, who writes, grades and checks, evidence checks, scheduling, reasoning
analysis, evaluation so far and its limits, privacy) is described for researchers in
[docs/how-it-works.md](docs/how-it-works.md).

## Development

The engine (`cme.py` and the package beside it, `cme_engine/`) is Python 3.8+ using only the
standard library. The tests need `pytest` (and optionally `pytest-xdist`) and Node.js for the page
tests:

```
python3 -m pip install pytest pytest-xdist
python3 -m pytest -q -n auto tests
```

Every pull request runs the suite on Python 3.12 and 3.8; `main` accepts changes only through
pull requests with passing tests. Simulated rounds are run from Claude Code (`/simulate`, see
[sim/README.md](sim/README.md)). The guideline citations of the default blueprint are re-checked
monthly ([docs/maintaining-guidelines.md](docs/maintaining-guidelines.md)). Issues and proposals
go in [GitHub Issues](https://github.com/eliaseythorsson/clinical-cme/issues).

## Licence

Content (instructions, references, templates, blueprints, documentation) is licensed
[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/); code (the engine in the skill's
`scripts/`, `maintain.py`, tests, simulation scripts) is MIT. See [LICENSE.md](LICENSE.md).

Self-directed learning, not accredited CME. Content can contain errors; feedback cites its
sources so that every point can be checked.
