# One generated file per command; `commands.md` is an index of options

Status: accepted (2026-12-14, unreleased; issue #477).

## Decision

- **Each command has its own reference file**, `references/commands/<name>.md`: its call and
  what it reads, writes and prints. `maintain.py command-table --write` makes all of them from
  the rows of `cme_engine/tables.py` (`COMMANDS`, `MAINTENANCE_COMMANDS`).
- **`references/commands.md` is an index**: its prose and every command's call, nothing more.
- **`cme.py <command> --help` names the command's file.** It prints a fixed sentence with the
  command's name in it; the engine still never reads `tables.py`.
- The files are in a folder of their own, so `SKILL.md`'s table names the pattern once
  (`commands/<command>.md`) instead of 39 files.

## Why

`commands.md` was 63,825 characters, of which 62,016 were the table. A pointer into a file loads
the whole file, so looking up one command read about 16k tokens: the largest lookup in
`docs/reading-load.md`. Now a lookup reads 170 to 8,528 characters (the median file 766; 33 of 39 under 3,000),
and the options of every command are 4,375.

How often a session looks a command up is not measured. The trial runs of #461 could not have
measured it: two of the three tasks never run `cme.py`, and the third follows `prepare_only.md`,
which gives its command lines. The split was made without that number because it is generated
and guarded, so its cost is small whatever the number is.

## Considered

- **The engine prints the row** (`--help` reads `COMMANDS`): exactly one row, but the engine
  would read a table kept for the docs. The fixed sentence gives `--help` the same use without it.
- **Four group files** (round, prepare, evidence, the rest): fewer files, but a lookup reads 8.7k
  to 23.9k, and each file is a line in `SKILL.md`'s table, which every round reads.
- **`grep` for the row in the one table**: no new file, but nothing can test that a reader runs
  it instead of opening the file, and the pattern holds a backtick.
- **Leave it**: the cost stays on every job outside a round that looks a command up.

## Guards

- `tests/test_tables.py`: the index and every file equal what `maintain.py` generates; the folder
  holds no other file; no file is over 9,000 characters (`COMMAND_FILE_CEILING`); every
  `commands/<name>.md` written in the skill exists; every command's `--help` names a file that
  exists; `--write` brings a stale copy into step.
- `docs/reading-load.md`: two rows, the index (ceiling 4,500) and the largest file (9,000).

## Consequences

- After changing `COMMANDS` or `MAINTENANCE_COMMANDS`: `python3 maintain.py command-table
  --write`, not a paste.
- 39 more small files ship in the plugin.
- Section pointers to `commands.md` §6 still resolve; a pointer for one command names its file.
