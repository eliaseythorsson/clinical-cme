# The maintainer's tools live outside the shipped engine

The plugin ships everything under `plugins/clinical-cme/`, and every commit on `main` reaches
every install. Until #134 the engine (`cme.py`) also carried commands only the maintainer runs:
`key-table`, `command-table` and `file-table` (the tables pasted into `standards.md` rule 9 and
`state_schema.md` §6 and §6.1), `blueprint-md` (a Markdown blueprint to JSON) and
`central-checks` (listing, filing, sharing and validating the central guideline records,
ADR 0013). A learner's assistant never runs them, yet they sat in its command list and in the
file it loads, and one of them writes a file that ships to every install.

- **One maintenance script at the repo root, `maintain.py`.** It holds those five commands with
  the same names, options and output (one JSON line; `{"ok": false, "error": …}` and exit 2 on a
  refusal), and imports the engine by path, so the rules it applies (tag records, blueprint
  parsing, the KEY_* definitions) exist once, in the engine. It is not in the plugin folder and
  never ships. The engine's parser no longer offers the five commands.
- **The engine reads the central records; it no longer writes them.** Only `maintain.py
  central-checks` writes `templates/guideline_checks.json`; the engine's merge with a learner's
  own records (ADR 0013) is unchanged.
- **The table rows stay in the engine.** `COMMANDS`, `MAINTENANCE_COMMANDS`, `WORK_FILES` and
  `KEY_FIELD_NOTES` describe the engine's own commands, files and key fields, so they stay
  beside the parser and the KEY_* definitions they document, where a change to a command is made;
  only the printers moved. A test still fails when a pasted table differs, or when a command of
  the engine's parser is missing from the command table.
- **Learner-facing commands stay**: `keys`, `rebuild-page`, `tag-checks`, `verify`, `import`,
  `validate`. `apply-mapping` and the pre-7.0 upgrade steps stayed at first; #135 then moved `apply-mapping` here too (only the maintainer's own ledger needed it) and replaced the pre-7.0 upgrade steps with one refusal.
- **A module map** at the top of `cme.py` names its sections in order and the commands whose
  handlers each holds; each handler sits in the section it belongs to. A test keeps the map and
  the file in step, so a reader finds a command without searching.

Considered: a `dev/` folder of several scripts (more to find, and the tables, the blueprint
converter and the central checks share the one import of the engine); moving the table rows out
with their printers (the engine would then not describe its own commands, and adding a command
would mean editing two files in step).
