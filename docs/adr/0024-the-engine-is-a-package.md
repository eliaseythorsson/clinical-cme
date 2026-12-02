# The engine is a package, one module per part

Until #164 the engine was one file, `scripts/cme.py`: 18,100 lines and 783 KiB, in 48 sections
named by a module map at its top (ADR 0019). Two things made that the wrong shape now:

- **The directory's size rule.** The Claude plugin directory holds for a reviewer any file in a
  plugin that is over 256 KiB and is not an image; `cme.py` was three times that, and would have
  been held on every commit (`tests/test_plugin_layout.py` lists such files and names the issue
  that removes each one).
- **Readability.** The first thing an engineer or a researcher opening the repo meets is one file
  of 18,000 lines. Sections helped a reader find a command, but nothing kept a section from
  calling any other: the file had 245 calls from a section to one further down, and 42 of its 48
  sections were tied into a single knot.

The split was considered before. The architecture plan of 2026-11-30 (candidate 6) weighed
splitting the engine against putting only the new round logic into a file of its own, and chose
the latter (option c): `turn.py` (ADR 0020), with the split deferred until it could be done as a
pure move, after the code was formatted (#162) and while no other change to the engine was open.

## Decision

- **`scripts/cme.py` stays the command the assistant runs** (`python3 <skill>/scripts/cme.py
  <command>`), unchanged for SKILL.md, the references and every install; it now only calls `main`
  of the package beside it, `scripts/cme_engine/`. It sets `sys.dont_write_bytecode` before the
  import, so the engine writes nothing into the skill, as the single file did (no `__pycache__`;
  each run compiles the engine, which the single file also did). Run isolated (`python3 -I`, `-P`,
  `PYTHONSAFEPATH`), Python leaves the script's folder off `sys.path`; `cme.py` then puts it back,
  so the package is found wherever the single file ran.
- **One module per part**, named plainly after the sections it holds (`ledger.py`,
  `scheduling.py`, `cards.py`, `round_commands.py`, `main.py` …); 33 modules, the largest
  (`cards.py`) 93 KiB. Sections stay as they were, under their titles; sections too small or too
  entangled to stand alone share a module (sub-topics and status with scheduling; the commit step
  with the store; the five card sections of ADR 0017 in one `cards.py`).
- **Imports point one way.** Each module imports by name only from the modules above it in the
  module map, which now lives in `cme_engine/__init__.py` and lists the modules in import order,
  the sections each holds and the commands each section handles. A test walks every module's
  imports and fails on one that points up the map or closes a cycle; another fails on a module
  that does anything when imported but define.
- **Where a section's code was needed below it, the code moved down; nothing was rewritten.** 49
  of the 850 top-level names (about 6%) live in another module than their section's: mostly
  file names of the work folder (now all in `work.py`) and small helpers a lower part uses (the
  usage settings in `usage.py`, store paths in `layout.py`). One knot could not be untied by
  placing code: `open` and `publish` replay a job's steps through `main` (issue #57), so
  `cmd_open`, `cmd_publish` and the replay (`publish_job`, `rebase_job`, `run_step`) sit in
  `main.py`, in a section of their own. The list is in the pull request of #164.
- **A pure move.** Every function, class and constant has the source it had, but for what the
  move needs: four paths to the skill's files gain one level (`templates/`, `references/`), and
  `cmd_turn` finds `turn.py` one folder up and hands it `namespace()`, every top-level name of the
  engine in one namespace, where it handed the file's `globals()`. The simulator and `maintain.py`
  read the engine through the same namespace; the tests through a view of the modules that also
  lets `monkeypatch` rebind a name in every module holding it (`tests/conftest.py`).
- **Tests keep running the engine in their own process** (#73): each call imports fresh modules of
  the package beside the script it runs, from code compiled once, and leaves `sys.modules` as it
  was, so no state passes from one call to the next.

## Considered

- **Fewer, larger modules** (the issue's own layering: utilities, ledger, plan, round, commands,
  main). Fewer names would have had to move, but modules of 3,000 lines read little better than
  one of 18,000, and the sections would no longer say where a command is.
- **Imports inside functions, or modules reaching each other as `module.name`.** Either keeps
  every name in its section, but changes function bodies (so the move could not be checked by
  comparing them) and leaves the cycles in place, only hidden from the import system.
- **A package `__init__` that re-exports every name.** It would make `cme_engine` look like the
  old file to its readers, at the price of importing everything on any import and of a second
  list of names to keep in step; `main.namespace()` gives that view to the few that need it.
