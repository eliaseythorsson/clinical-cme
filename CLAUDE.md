# clinical-cme

Source repo for the `clinical-cme` skill (currently version 8.13.0): blinded clinical
self-assessment rounds for physicians — MCQs, focused questions and a full case, with
evidence-based feedback, reflection-informed spaced repetition and periodic reasoning review.

## Layout

- `plugins/clinical-cme/` — the plugin, the only part that ships (manifest in
  `.claude-plugin/plugin.json`, `README.md`, `LICENSE.md`). Keep it free of personal/learner data
  and of anything for developers (tests, sim, docs stay at the repo root).
- `plugins/clinical-cme/skills/clinical-cme/` — the skill folder. Without plugins: copy this
  folder into a skills directory (or zip it for upload); it carries its own `LICENSE.md`.
  - `SKILL.md` — the protocol the assistant follows in a round; about 250 lines, only what
    needs judgement (presenting, grading, feedback): procedure belongs in the engine, the rest
    in `references/`
  - `README.md` and `CHANGELOG.md` — what the skill is, and what changed in each version and page update
  - `scripts/cme.py` — the state engine as the assistant runs it (`python3 <skill>/scripts/cme.py
    <command>`, Python 3.8+, standard library only); it only calls `main` of the package beside
    it, `scripts/cme_engine/`, which holds the code: one module per part, each importing only
    from the modules above it, with the module map in its `__init__.py` (ADR 0024)
  - `scripts/turn.py` — a round's steps, which `cme.py turn` loads (ADR 0020)
  - `references/` — store, schema, the rulebook (`standards.md`), case design, feedback, analysis, logging, review, onboarding,
    preparing ahead, other requests. Small files, each read whole by the role and turn that needs
    it (SKILL.md's table; #92, `docs/reading-load.md`): split a file rather than point into part of
    a large one, and never send a round to `state_schema.md` whole
  - `templates/` — learner page (`page.html`), flashcard deck page (`deck.html`, ADR 0018), default blueprint, resource library, the default podcast shows with their feeds (`podcast_shows.json`, #211) and the snapshot of the episode index (`episode_snapshot.jsonl`, #238, ADR 0027; cut from a published index with `maintain.py episode-snapshot` at a release), the default
    blueprint's central guideline-tag check records per region (`guideline_checks.json`, #91;
    kept current by `maintain.py central-checks`, procedure in `docs/maintaining-guidelines.md`)
  - `blueprints/` — checked blueprints for specialties other than the default, contributed from
    learners' setups; setup looks here before drafting one (`blueprints/README.md`)
- `maintain.py` — the maintainer's tools, which do not ship (issue #134): `key-table`,
  `command-table`, `file-table` (the tables pasted into the docs), `blueprint-md`,
  `central-checks`, `apply-mapping` (a ledger with history onto a two-level blueprint, issue #135), `monthly-papers` (the monthly papers newer than the cited guideline for the owner's library, issue #278; Part C of `docs/maintaining-guidelines.md`), and `episode-index` (the podcast episode index, issue #238: its code is
  `episode_index.py` beside it, run weekly by `.github/workflows/episode-index.yml`, which
  publishes the file as the only commit of the `episode-index` branch, never on `main`; `episode_shows_extra.json` lists the shows it indexes beyond the shipped list). `evidence_index.py` (issue #243, ADR 0028; run on its own, not through `maintain.py`) builds the evidence indexes the engine's `evidence-match` reads: `open`, from `evidence_sources.json` by the `evidence-index` workflow onto the `evidence-index` branch, only for sources whose licence permits redistribution; and `library`, a learner's own documents in a private place of theirs (`docs/personal-library.md`, `docs/library-template/`), which must never be committed here. `evidence_rows.py` (issue #249; does not ship) reads a guideline's recommendations as rows by rule, one reader per family (`PARSERS`; the row format and the module map, its sections in order, are in its docstring; a family's section reads only from the shared ones, a test checks), and its `read_guideline` makes a document's rows as the library holds them, every pass in order (family, reader, tidy, the model's reading, twins, settled disputes, context, abbreviations; issue #372), which `evidence_index.py library` only calls per document and packs into the library's index and database; what is particular to one guideline's file is one table, `DOCUMENTS`, and `evidence_rows.py <family> FILE` shows what the library would hold (`--raw`: the rule alone); every model answer the library folder keeps (`_rows/`: the model's rows, abbreviations, context, settled disputes, the card pass, paraphrases) is read by its kind in one section, `answers(folder, kind)`, with its key, staleness rule, problems and to-do list, its files and hashes as they were (issue #373) (issue #266: every family in `PARSERS` is picked up by its tag, its `FAMILY_FILES` or `FALLBACK`; a model's reading of ESC tables is merged with them, issue #268, brief in `docs/esc-ai-pass.md`; a guideline no rule reads has its rows from a model's answer alone, issue #282, brief in `docs/guideline-ai-pass.md`; a graded or BTS guideline is read a second time by a model and merged with the rule's rows, issue #344, brief in `docs/graded-ai-pass.md`; abbreviations written out beside a row's wording and a table's sub-heading kept as its context, issue #324, brief in `docs/abbreviation-pass.md`; topic cards pruned by a model to the rows that govern each point, issue #310, brief in `docs/card-pass.md`); rows hold guideline text, so like the library they are never committed here. `evidence_export.py` (issue #275; does not ship) writes the tester export: rows and topic cards with a model's paraphrase in place of the wording, from paraphrases kept in the library folder (`_rows/paraphrases.jsonl`; brief and how-to in `docs/tester-export.md`); the export too is never committed here. `passage_claims.py` (issue #442; does not ship) runs the passage-claims pass for the claims bank: `select` points, `gather` each point's input of whole pages from every source its decision names, read from the PDFs in the owner's library folder or, with `--from-index DIR`, from the passages of the private index (`library.db` and `cards.jsonl` of the `index` branch of `cme-library`; no OCR then) (with a gaps report: missing sources, sources without body text, uncovered parts of the decision, pages without a text layer, carried-over statements, pages the cap cut), `copytest`, `dups` over the batch and bank `main`, and `report`; procedure and briefs in `docs/passage-claims-pass.md`; guideline wording and PDFs live only on the owner's Mac and in the private `cme-library`; never in a public repository, an issue, a PR, a comment or a doc, so its inputs are never committed here. `maintain.py` imports the engine by path; the engine keeps only what a learner's
  assistant runs, with a module map in `cme_engine/__init__.py` (each command's handler in its
  section)
- `tests/` — pytest suite for the engine (`conftest.py` runs `cme.py` the way the assistant does,
  its `main(argv)` in the test process with fresh modules of the package, isolated as a process
  would be; `CME_TEST_SUBPROCESS=1` runs every call as a real process, as CI does on `main`;
  `examples.cme` is the package's names as one namespace)
  - `tests/fixtures/` — synthetic test data: `ledgers/` (example ledgers with their expected plan,
    schedule and applied round; `tests/examples.py` says how to accept a deliberate change) and
    the small blueprints `one_level/` and `two_level/`
- `sim/` — simulation harness (`simulate.py`, personas, saved reports); run with `/simulate`,
  procedure in `sim/README.md`. Run folders (`sim/runs/`) are never committed
- `docs/` — `tasks/` (the scheduled tasks: `README.md` is the one table, one file per task, each
  scheduled prompt points at its file), `maintaining-guidelines.md` (the monthly guideline job; the
  monthly-watch task runs it), `default-blueprint.md`, measurements, `adr/` (architecture decision records) and
  `agents/` (config read by the engineering skills, see below); `docs/README.md` lists them.
  Superseded plans are not kept: git history has them

## Distribution

The repo root is a single-plugin marketplace (`.claude-plugin/marketplace.json`, `source:
"./plugins/clinical-cme"`); the plugin's manifest is `plugins/clinical-cme/.claude-plugin/plugin.json`.
Plugin and skill keep the name `clinical-cme`, so installs from before the move (issue #56) update
in place. `plugin.json` deliberately has **no
`version`**, so every commit on `main` is a new plugin version and reaches installs on update —
do not add one. Run `claude plugin validate .` and `claude plugin validate plugins/clinical-cme` after touching
either manifest or the plugin folder's layout. No release action (tags, catalog submissions) from
an agent session: releasing is the owner's.

## Working rules

- The version is `SKILL_VERSION` in `cme_engine/constants.py`; a bump also touches the engine's
  docstring (`cme_engine/__init__.py`), the `SKILL.md` heading, the skill's `README.md` heading,
  the "Current version" lines of the root and plugin READMEs and this file, and `version:` in
  `CITATION.cff` (`tests/test_version.py` compares them all), with a "What is new in version" entry at
  the top of the skill's `CHANGELOG.md`; and `PAGE_VERSION` when the page changes (its `<meta>`
  in `page.html` and a "Page update" entry in `CHANGELOG.md`).
- Licences: content (SKILL.md, references, templates, blueprints, docs) CC BY-NC 4.0; code
  (the skill's `scripts/`: `cme.py`, `cme_engine/`, `turn.py`; `maintain.py`, tests, `sim/*.py`)
  MIT, each file with an `SPDX-License-Identifier` line. The licence files are `LICENSE.md` at the
  root, in the plugin and in the skill folder (the last two identical; a test checks).
- `python3 -m py_compile` on `cme.py`, `turn.py`, `cme_engine/*.py` and `maintain.py`, and `python3 -m pytest -q tests` must
  pass before committing (GitHub Actions runs both on every pull request). With `pytest-xdist`
  installed (test-only; the engine stays standard library), `-n auto` runs it on every core, as CI
  does; tests must stay independent under it: own `tmp_path`, nothing written into the repo tree.
- Run `ruff format .` and `ruff check .` before committing (CI's `lint` job; settings in
  `pyproject.toml`, the ruff version pinned in the workflow); a `noqa` names its reason on its line.
- Domain vocabulary: `CONTEXT.md`. Decisions: `docs/adr/`. Current work: GitHub issues.
- A rule for writing items is written once, in the rulebook (`references/standards.md`; rules 2, 8, 8's
  Listening section, 12, 13, 16 and the lint in `standards_region.md`, `standards_kits.md`, `standards_listening.md`,
  `standards_positions.md`, `standards_cards.md`, `standards_evidence.md`, `standards_lint.md`); briefs cite its number, and send their role to the file that holds it.
  After changing `KEY_*` (in `cme_engine/keys.py`), paste `python3 maintain.py key-table` into rule 9 (a test compares them).
- After changing a command or a work-folder file (the rows `COMMANDS`, `MAINTENANCE_COMMANDS` and
  `WORK_FILES` in `cme_engine/tables.py`), paste `python3 maintain.py command-table` and `python3 maintain.py file-table`
  into `state_schema.md` §6 and §6.1 (a test compares them). A new command's handler goes in the
  section it belongs to, and the module map in `cme_engine/__init__.py` names it (a test compares
  them). A new module goes into the map in import order: it imports only from modules above it (a
  test fails on an import that points up or a cycle). Every file over 256 KiB in the plugin is held
  for the directory's review (`tests/test_plugin_layout.py`): split a module before it gets there.
- Maintainer-only commands go into `maintain.py`, never into the shipped engine.
- Never commit learner data (`data/`, `state.json`, session logs).

## Agent skills

### Issue tracker

Issues and specs are tracked as GitHub issues in this repo, via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-role vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `CONTEXT.md` plus `docs/adr/` at the repo root. See `docs/agents/domain.md`.
