# clinical-cme

Source repo for the `clinical-cme` skill (currently version 8.16.0): blinded clinical
self-assessment rounds for physicians — MCQs, focused questions and a full case, with
evidence-based feedback, reflection-informed spaced repetition and periodic reasoning review.

## Two standing rules from Elías (2027-01-01)

They apply in every session on any product in the family (clinical-cme, clinical-modules, his private
claims bank and its library). He should never have to repeat them.

1. **Whatever a session reads goes into his private claims bank.** When work here reads a guideline, trial,
   review or product text, turn the facts worth keeping into claims in the bank, have someone other than
   their writer (a helper agent) read them against the source, and then work from those claims. Spend the
   extra tokens: every product gains from it.
2. **What Elías reads and accepts in chat is signed.** Show him each claim in full, with its source, place
   and link. When he accepts, sign them in the bank the same day; he does not have to open the signing page.
   Only claims he was shown in full count, and only his own message in the chat.

The details are in the bank's own `CLAUDE.md`.
Claims, and the list of their sources, never go into this public repository, an issue or a pull request.

## Boundaries

- **Guideline wording and PDFs live only on the owner's Mac and in the private `cme-library`
  repo** — never in this public repo, an issue, a PR, a comment or a doc. That covers the
  library, its rows, paraphrase files, the tester export and the passage-claims inputs: none is
  ever committed here.
- Never commit learner data (`data/`, `state.json`, session logs) or run folders (`sim/runs/`).
- Related repos: `clinical-cme-stable` (public: the version colleagues install),
  `cme-library` (private: the library's text, branch `index`) and the owner's private claims bank,
  whose name is written in no public file. `clinical-cme-claims`, the public bank before it, is
  retired: nothing reads or writes it (#846). `clinical-modules` (private: the
  open textbook and its tutor) shares this project's topic list and claims: a session on either may read the
  other when the work calls for it (owner, 2027-01-01). The scheduled tasks still never attach it.
  `fallaskoli` and `phd_thesis` have nothing to do with this project: never list, query or attach them.
- Changes reach `main` only by pull request. No release action (release tags, catalog
  submissions) from an agent session: releasing is the owner's. A session moves no
  tag: the library update keeps its way back on the branch `index-backup` in `cme-library`
  (`docs/tasks/library-update.md` step 6; owner, 2026-12-24, #823).

## Commands

```bash
git ls-files -z '*.py' | PYTHONPYCACHEPREFIX=/tmp/pycache xargs -0 python3 -m py_compile   # as CI: every Python file
python3 -m pytest -q -n auto tests   # CI: in parts (--shard K/N), and with CME_TEST_SUBPROCESS=1 on main
ruff format . && ruff check .        # CI's lint job; version pinned in the workflow
claude plugin validate . && claude plugin validate plugins/clinical-cme   # after manifest/layout changes
```

All must pass before committing; GitHub Actions runs tests and lint on every pull request.

## Layout

- `plugins/clinical-cme/` — the plugin, the only part that ships (manifest in
  `.claude-plugin/plugin.json`, `README.md`, `LICENSE.md`). Keep it free of personal/learner
  data and of anything for developers (tests, sim, docs stay at the repo root).
- `plugins/clinical-cme/hooks/` — the fetch gate (ADR 0037): `hooks.json` registers
  `fetch_gate.py` (standard library, no import from the engine); it refuses the plugin's agents
  a write to its own files, and would answer `WebFetch` from `fetch_hosts.txt` for a helper in
  `agents/` that can fetch: none since #601, as the helpers read pages only with the shell
  reader, which applies the same list. A host joins that list by its header's four conditions, as
  one host unless marked as a tree; `tests/test_fetch_gate.py` pins the gate, and
  `tests/fetch_gate_inversions.py` inverts each of its conditions, and the shell reader's and
  the site check's, on a temporary copy. And the round's copies (ADR 0047): `round_copy.py`, on every
  message of every chat, keeps each one in a temporary folder while a round is open there and nothing
  otherwise (`tests/test_round_copy.py`; `tests/round_copy_inversions.py` inverts its conditions)
- `plugins/clinical-cme/skills/clinical-cme/` — the skill folder (without plugins: copy it into a
  skills directory or zip it; it carries its own `LICENSE.md`).
  - `SKILL.md` — the round protocol, about 250 lines, only what needs judgement; procedure
    belongs in the engine, the rest in `references/`
  - `README.md`, `CHANGELOG.md`
  - `scripts/cme.py` — the engine entry point (Python 3.8+, standard library only); it only
    calls `main` of `scripts/cme_engine/`: one module per part, each importing only from modules
    above it, module map in its `__init__.py` (ADR 0024). `scripts/turn.py` — a round's steps
    (ADR 0020); it loads `turn_sent.py` (the filing of what was sent, #683), `turn_copies.py`
    (from the app's copies, #705) and `turn_briefs.py` (one brief per reader, composed from
    `references/`, ADR 0050) from beside it, so the four ship together. `scripts/fetch_source.py` — the shell reader (ADR 0038): one address in, an
    outcome line and the page's text out, under the fetch gate's list; it loads
    `hooks/fetch_gate.py` by path and imports nothing from the engine
    (`tests/test_fetch_source.py`); a paper it names by `pmid:`, `doi:`, `pmc:` or `title:`,
    paced and polite under load (`tests/test_fetch_papers.py`); a PDF it reads with `scripts/pdf_text.py` from beside it,
    standard library and bounded, which runs and follows nothing a PDF holds
    (`tests/test_pdf_text.py`). `scripts/check_sites.py` — the site check (#596): one `HEAD` to
    the front page of each listed host, judged by the gate, and only host names and outcomes
    printed (`tests/test_check_sites.py`). `scripts/bank_repo.py` — a learner's own claims bank in
    a private GitHub repository (ADR 0044): the one program that reaches it, `check`, `fetch` and `add`;
    it merges with the engine's `bank_merge.py` (`tests/test_own_bank.py`)
  - `references/` — small files, listed with when each is read in `index.md`; in a round the
    engine composes what each reader needs of them into one brief (ADR 0050,
    `docs/reading-load.md`). Text only some readers need stands between `<!--if WORDS-->` and
    `<!--end-->` (the words: `scripts/turn_briefs.py`), its rule still written once;
    `state_schema.md` is only an index of the ledger and command files;
    `references/commands/` holds one generated file per command (ADR 0036)
  - `templates/` — `folio/`, the learner's page (Folio) as several files published at the same paths
    (ADR 0042; what each `js/` file holds is at its top, `js/base.js` the ground they share), `deck.html` (ADR 0018; only for cards not moved to the page yet), default blueprint, resource library,
    `podcast_shows.json`, `episode_snapshot.jsonl` (ADR 0027; cut with `maintain.py
    episode-snapshot` at a release), `guideline_checks.json` (kept current by `maintain.py
    central-checks`, `docs/maintaining-guidelines.md`), `subjects.json` (what claims are about,
    ADR 0045; `maintain.py subjects-check`; near 256 KiB it goes on in `subjects_2.json`; the
    bank's `subjects.txt` is cut from it, so a change here is a second pull request there)
  - `blueprints/` — checked blueprints for other specialties (`blueprints/README.md`)
- Maintainer tools at the root, none ships:
  - `maintain.py` — `key-table`, `command-table`, `file-table`, `reading-load`, `blueprint-md`,
    `add-point` (#808), `central-checks`, `apply-mapping` (#135), `monthly-papers` (#278), `episode-index` (#238),
    `listen-eval` (#751), `move-deck` (#791), `subjects-check` and `search-eval` (#801)
    - `central-checks` loads its parts from beside it (#613): `maintain_engine.py` (the engine,
      one load shared with `maintain.py`), then `central_records.py` (the records' problems,
      what is due), `central_seal.py` (`--seal`, the hash checked at `--results`),
      `central_lists.py` (`--list`) and `central_filing.py` (`--results`); each imports only
      from those above it, so a run copies all six
  - `episode_index.py` — the podcast episode index; `.github/workflows/episode-index.yml`
    publishes it to the `episode-index` branch, never `main`, each build merged with the one
    before
  - `listen_eval.py` — the listening benchmark (#751): `listen_cases.json`, thirty foci with
    the episodes worth giving, matched against an index as a round matches; the weekly index
    job runs it on every build. With `--ledger`, what the matching learnt from a learner's
    verdicts
  - `search_eval.py` — the benchmark of the search over the claims bank (#801, ADR 0045):
    `search_cases.json`, side problems with what a claim worth finding says, and actions with what
    limits them (#937), each kind with its floor; run by hand on a bundle of the private bank (ADR 0045)
  - `evidence_index.py` — evidence indexes (ADR 0028): `open` (redistributable sources only,
    `evidence-index` branch) and `library` (`docs/personal-library.md`)
  - `library_records.py` — one record for each library document (#797, ADR 0046): recognises new
    files, asks the session what it cannot tell, links them to points; part of "update the
    library" (`docs/tasks/library-update.md`). It loads `passage_common.py`
  - `library_names.py` — names those documents and sorts them into folders by specialty, with a
    record of each run and `undo` (#798); it loads `library_records.py`
  - `evidence_text.py` — what the library build does to make a PDF's text whole (#823): signs by
    place, corrections with the page they change, pages where running text is missing; loaded from
    beside `evidence_index.py`. `sign_survey.py` finds the signs from glyphs and drawings (it alone
    needs PyMuPDF and fontTools); `evidence_changes.py` compares two indexes and lists the bank's
    claims on changed pages
  - `library_articles.py` — the article pass (`docs/article-pass.md`, #799): claims from the library's
    trials, reviews and teaching articles for the private bank; it loads the `passage_*.py` files
    and `library_records.py`
  - `article_watch.py` — the monthly look for corrections, retractions and what is newer than an old
    review (`docs/article-watch.md`, #807), through PubMed; it loads `library_articles.py`
  - `library_correct.py` — the owner's word on a document's type or place, its claims changed with
    it (`docs/article-pass.md`, #800); it loads `article_watch.py`
  - `signing_list.py` — a private bank written out as the list the Signing view reads (#775, ADR 0044):
    the weekly task publishes it to the owner's own page; prints counts only. With it go the decision
    points proposed to the owner, and `--answers` gives his answers to the bank's own tool (#808)
  - `evidence_rows.py` — guideline recommendations as rows; row format and module map in its
    docstring; the model passes are in `docs/*-pass.md`
  - `evidence_export.py` — the tester export (`docs/tester-export.md`)
  - `passage_claims.py` — the passage-claims pass for the claims bank
    (`docs/passage-claims-pass.md`); it loads `passage_common.py`, `passage_pages.py`,
    `passage_misfiled.py` and `passage_editions.py` from beside it, so a run copies all five
  - `whole_claims.py` — the whole-guideline pass (`docs/whole-guideline-pass.md`), which replaced
    the passage pass as the way claims are written: the way in to the package `whole_pass/` (one
    part per step, map in its `__init__.py`), which loads `passage_claims.py` from beside it; the
    agents' briefs are in `docs/whole-pass/`
  - `evidence_recall.py` — how often `evidence-match` finds the page a bank claim cites, on a
    library of one's own (#552); prints counts only
  - `fetch_survey.py` — `maintain.py fetch-survey` (#593): asks every host of
    `hooks/fetch_hosts.txt` through the shell reader and writes `docs/fetch-survey.md` (hosts,
    outcomes and counts only) and, with `--websites`, the list a learner enters
  - `move_deck.py` — `maintain.py move-deck` (#791): a learner's cards from the old deck's artifact
    into the main page's, on saved lists only, proved with the deck's own scripts in node; it
    prints counts and ids, never a card's text (`docs/moving-the-deck.md`)
  - `stable_copy.py` — `maintain.py stable-copy` (#168): the plugin of one commit into a clone of
    `clinical-cme-stable`, with the manifest and README of `stable/`; it neither commits nor pushes
- `tests/` — pytest suite (`conftest.py` runs `cme.py` as the assistant does; `tests/fixtures/`:
  synthetic ledgers and blueprints; `tests/examples.py` says how to accept a deliberate change).
  Folio: `test_folio_*.py` open it in node through `folio.py` (`folio_harness.js`, whose top lists
  every switch and action), `test_folio_end_to_end.py` on what the engine published;
  `folio_browser/` is for looking: `serve.py` (a made-up learner in a browser) and `shots.py`
  (pictures at three widths, day and night, with a list of what is wrong in them). The older deck
  page keeps `deck_harness.js`; its tests also run on Folio (`test_folio_cards_ported.py`)
- `sim/` — simulation harness, run with `/simulate` (`sim/README.md`)
- `docs/` — `tasks/` (the scheduled tasks: one table plus one file per task), `adr/`, `agents/`,
  method and measurements; `docs/README.md` lists them. Superseded plans are not kept: git
  history has them

## Distribution

The repo root is a single-plugin marketplace (`.claude-plugin/marketplace.json`, `source:
"./plugins/clinical-cme"`). Plugin and skill are both named `clinical-cme`, so old installs
update in place (#56). `plugin.json` deliberately has **no `version`**: every commit on `main`
is a new plugin version — do not add one.

From 9.0.0 colleagues install from `clinical-cme-stable`, a public repository that holds a copy of one
tried version; the owner's install follows `main` here. That copy moves only on the owner's word
(by him, or by a session he tells to), as `docs/stable-version.md` says.

## Working rules

- Version bump: `SKILL_VERSION` in `cme_engine/constants.py`, plus the engine docstring, the
  `SKILL.md` and skill `README.md` headings, the "Current version" lines of both READMEs and this
  file, and `CITATION.cff` (`tests/test_version.py` checks), with a "What is new in version" entry
  at the top of `CHANGELOG.md`. A page change bumps `PAGE_VERSION` (its `<meta>` in
  `folio/index.html` and a "Page update" entry): without it no learner gets the changed files.
- A change to what Folio shows: look at it with `shots.py` before the pull request. Home needs only
  the first four scripts of `index.html`; nothing home draws may depend on a later one.
- Licences: content CC BY-NC 4.0; code MIT, each file with an `SPDX-License-Identifier` line.
  `LICENSE.md` at the root, in the plugin and in the skill folder (last two identical; a test
  checks).
- Tests stay independent under `-n auto`: own `tmp_path`, nothing written into the repo tree.
  The engine stays standard library (`pytest-xdist` is test-only). A `noqa` names its reason.
- A rule for writing items is written once, in the rulebook (`references/standards.md` and its
  `standards_*.md` files); briefs cite its number and send their role to the file that holds it.
- After changing `KEY_*` (`cme_engine/keys.py`): paste `python3 maintain.py key-table` into
  rule 9. After changing `COMMANDS`, `MAINTENANCE_COMMANDS` or `WORK_FILES`
  (`cme_engine/tables.py`): run `command-table --write` (the index in `commands.md` §6 and
  `references/commands/<name>.md`, one generated file per command) and paste `file-table` into
  `work_folder.md` §6.1. Tests compare all three. After changing a file in `references/`: paste
  `maintain.py reading-load` into `docs/reading-load.md`; a role over its ceiling fails a test.
- A new command's handler goes in its section and the module map names it; a new module goes
  into the map in import order (tests fail on an upward import or a cycle). A plugin file over
  256 KiB is held for the directory's review (`tests/test_plugin_layout.py`): split it first.
- Maintainer-only commands go into `maintain.py`, never into the shipped engine.
- Domain vocabulary: `CONTEXT.md`. Decisions: `docs/adr/`. Current work: GitHub issues.

## Agent skills

- Issue tracker: GitHub issues in this repo via `gh` (`docs/agents/issue-tracker.md`).
- Triage labels: the default five (`needs-triage`, `needs-info`, `ready-for-agent`,
  `ready-for-human`, `wontfix`; `docs/agents/triage-labels.md`).
- Domain docs: single-context, `CONTEXT.md` plus `docs/adr/` (`docs/agents/domain.md`).
