# One module owns the evidence library's format

ADR 0028 decided one index format. Since then, every amendment has added to it: rows (#266), confirmations (#267), topic cards (#271), abbreviations and context (#324), disputes (#344). Each addition was written in five places:

- the builder's line form and database columns (`evidence_index.py`)
- the engine's reader (`cme_engine/evidence.py`)
- the topic cards (`build_cards`, which renames `id`→`row` and `source`→`read_by`, and the engine renames them back)
- the export (`evidence_export.py`)
- the row's description, a docstring in `evidence_rows.py`

These had drifted apart:

- Two constants are both named `ROW_EXTRA` but hold different fields.
- Whether a row counts as confirmed is decided in four places.
- A graded row's certainty was dropped on its way into every library (#366, wave 0).

## Decision (#366)

- **`cme_engine/library_format.py` owns the format.** It holds:
  - a row's fields and its id (made and split)
  - the line `[document, locator, text, fields]` and the database's columns, including how a list is held in a column
  - the row inside a topic card
  - the library's file names
  - `fold_text`
  - `DB_VERSION` and `CARDS_VERSION`, with the fields each version holds

  It uses only the standard library and imports nothing from the engine, so it comes first in the module map.
- **Rows stay plain dicts.** The parsers keep making dicts; the module gives functions to turn a parser's dict into a line and back, and into database columns and back. A class would have changed every parser for no gain at the interface.
- **Topic cards hold the plain row**: no more `id`→`row` and `source`→`read_by` renames. `CARDS_VERSION` goes up, and the engine reads both shapes for one release.
- **The copies go**: the parity tests (`fold_text`, `AI_FOLDER`, `SETTLED_FILE`) and the export's own readers of the cards and the confirmations.
- **The builder and the export load the module by path**, as `maintain.py` loads the engine (ADR 0019). A library build downloads three files: the two scripts, and this module from the plugin's path. `docs/library-template/` and `docs/personal-library.md` say so.
- **Versions are read the way the ledger's format is (ADR 0021).** The engine reads a database or card file of any version up to its own. For a newer one it reads the fields it knows and says "update the plugin", in one line. It no longer guesses a database's version from its columns. The builder and the engine are different releases more often than not: a library is rebuilt when its documents change, while the plugin updates with every commit. An engine from before #369 reads a version-2 `cards.jsonl` as having no rows (it looks for `row`), which lasts only until the plugin updates, as it does with every commit.

## Considered

- **The module in `evidence_rows.py`, with the engine keeping its own reader held equal by a test.** That is today's pattern made tidier. It keeps two copies, and only the tests know they must agree.
- **A new file at the repository's root.** The engine ships alone and cannot import it.
- **A `Row` class.** It would mean a larger interface and every parser rewritten.
