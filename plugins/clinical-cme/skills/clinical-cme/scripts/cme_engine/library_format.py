# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The evidence library's format, held once (issue #369, ADR 0029): a recommendation row's
fields and id, the index's line and the database's columns, the row inside a topic card, the
library's file names and how its text is folded, with the versions that say which form a file
is in. Rows are plain dicts; this module gives the functions that turn one form into another.

Standard library only, and it imports nothing from the engine: the engine imports it first
(the module map), and the builder (`evidence_index.py`), the parsers (`evidence_rows.py`) and
the tester export (`evidence_export.py`) at the repository's root load it by its path, from
beside themselves (a library job downloads it there) or else from the plugin."""

import gzip
import hashlib
import json
import os
import re
import zlib

# ---------------------------------------------------------------- the library's files
#
# A library is built into an index folder (`library.jsonl.gz`, the lines; `library.db`, the
# same as a SQLite database; `cards.jsonl`, the topic cards); the checker's confirmations are
# kept beside it (`confirmed.jsonl`). The library folder keeps a model's answers in AI_FOLDER:
# one file per guideline (`<file's name without .pdf>` + AI_SUFFIX) and the passes' own files,
# whose names start with "_" so that no document can be named so.

LINES_FILE = "library.jsonl.gz"
DB_FILE = "library.db"
CARDS_FILE = "cards.jsonl"
CONFIRMED_FILE = "confirmed.jsonl"
AI_FOLDER = "_rows"
AI_SUFFIX = ".ai.jsonl"
SETTLED_FILE = "_settled.jsonl"  # disputed rows read on their page (issue #358)
ABBREV_FILE = "_abbrev.ai.jsonl"  # the abbreviation pass (issue #324)
CONTEXT_FILE = "_context.ai.jsonl"  # the context pass (issue #324)
CARD_ANSWERS = "_cards.ai.jsonl"  # the card pass (issue #310)
PARAPHRASES = "paraphrases.jsonl"  # the tester export's paraphrases (issue #275)
YEAR_RE = re.compile(r"(?<!\d)(19|20)\d{2}(?!\d)")


def document_tag(rel, told=None):
    """(year, tag) of a library file `rel` as the library's header gives them: its entry in
    `library.json` (`told`) where it gives them, else the year its file name holds and, where it
    holds one, its name as the guideline tag ("ESC AF 2024.pdf": "ESC AF 2024"; underscores as
    spaces); None for what is not there."""
    told = told or {}
    name = os.path.splitext(os.path.basename(rel))[0]
    year = told.get("year")
    if not isinstance(year, int):
        m = YEAR_RE.search(name)
        year = int(m.group(0)) if m else None
    tag = told.get("tag") or (" ".join(name.replace("_", " ").split()) if year else None)
    return year, tag


# ---------------------------------------------------------------- folding text
#
# The database's full-text index holds text folded, and a claim's keywords are folded by the same
# rule before they are asked; FOLD_VERSION, in the database's `meta`, says which rule built it.

FOLD_VERSION = 1


def fold_text(text):
    """Text as the database's full-text index holds it: lower case, hyphens and slashes as
    spaces, British and American spelling alike, so that either spelling finds the other."""
    t = re.sub(r"[-‐‑–—/]", " ", str(text or "").casefold())
    t = t.replace("sulph", "sulf")
    t = re.sub(r"ae|oe", "e", t)
    t = re.sub(r"is(?=[aei])", "iz", t)
    t = re.sub(r"our\b", "or", t)
    return re.sub(r"re\b", "er", t)


# ---------------------------------------------------------------- a row
#
# A row is one recommendation of a guideline. Its fields: ROW_FIELDS always, ROW_EXTRA only where
# set. `id` is the same at every rebuild of the same file: the document's hash and the
# guideline's own number for the row, or a hash of its text where it has none ("<sha>:1.6.4",
# "<sha>:t<hash>", "~2" after a second row of the same key). `source` says how it was read
# (`rule`: by a parser of evidence_rows.py; `ai`: by a model, issue #268; AGREED_SOURCE, `rule+ai`:
# by both alike, an agreed reading; `page`: a disputed row settled on its page, issue #358);
# `confirmed` (1 or 0) whether it was read against its page at build time (a resolved dispute,
# issue #358; a tester's export of a row the owner confirmed, issue #275). An agreed reading is
# not confirmed (ADR 0030): builds before issue #370 wrote `confirmed` 1 on it, which a reader
# passes over (the engine's `row_trust`). `level` is the evidence's own grade (ESC's level, the certainty part of a
# graded marker), `grade` the marker as printed ("1B", "LoE 2; weak recommendation"). ROW_ABBREV
# (issue #324): the sub-heading of the table it stands under, its wording with the abbreviations
# written out, each abbreviation with its long form and source, and those no source explained.
# ROW_DISPUTE (issue #344): the kinds two readings disagree on, and the other reading's wording.

AGREED_SOURCE = "rule+ai"
ROW_FIELDS = (
    "id",
    "page",
    "number",
    "section",
    "strength",
    "level",
    "family",
    "source",
    "confirmed",
)
ROW_GRADE = ("grade",)
ROW_ABBREV = ("context", "expanded", "abbr", "unexplained")
ROW_DISPUTE = ("disputed", "second_text")
ROW_EXTRA = ROW_GRADE + ROW_DISPUTE + ROW_ABBREV
ROW_LISTS = ("unexplained", "disputed")  # lists of words, held in a column joined by LIST_SEP
ROW_JSON = ("abbr",)  # held in a column as JSON
LIST_SEP = "; "


def row_key(number, text):
    """A row's key within its document: the guideline's number for it, else a hash of its text."""
    return str(number) if number else "t" + hashlib.sha256(text.encode()).hexdigest()[:10]


def make_row_id(sha, key, n=1):
    """A row's id: the document's hash and the row's key, with "~n" for the nth row of a key."""
    return "%s:%s" % (sha, key) + ("~%d" % n if n > 1 else "")


def split_row_id(rid):
    """(the document's hash, the row's key within it, with any "~n") of a row's id."""
    sha, _, key = str(rid or "").partition(":")
    return sha, key


def row_fields(parsed, rid, family):
    """A row's fields from a parser's dict (the row's form in evidence_rows.py's docstring): the
    class as the strength where it has no other ("class I"), the level or a graded marker's
    certainty as `level`, the marker itself as `grade`, and the dispute of two readings."""
    strength = parsed.get("strength")
    if not strength and parsed.get("class"):
        strength = "class %s" % parsed["class"]
    page = parsed.get("page") if isinstance(parsed.get("page"), int) else None
    number = parsed.get("number")
    fields = {
        "id": rid,
        "page": page,
        "number": str(number) if number else None,
        "section": parsed.get("section"),
        "strength": strength,
        "level": parsed.get("level") or parsed.get("certainty"),
        "family": family,
        "source": parsed.get("source") or "rule",
        "confirmed": 1 if parsed.get("confirmed") else 0,
    }
    if parsed.get("grade"):
        fields["grade"] = str(parsed["grade"])
    if parsed.get("disputed"):
        fields["disputed"] = list(parsed["disputed"])
    if parsed.get("second_text"):
        fields["second_text"] = str(parsed["second_text"])
    return fields


# ---------------------------------------------------------------- the line
#
# The index's lines (`library.jsonl.gz`): a header, then one list a passage, [document, locator,
# text], and one a row, [document, locator, text, fields]: the document's place in the header,
# where in it the text stands ("p. 23 · 4.2 Anticoagulation"), the text, and the row's fields.


def make_line(document, locator, text, fields=None):
    """A line of the index: a passage without `fields`, a row with them."""
    return [document, locator, text] if fields is None else [document, locator, text, fields]


def is_row(line):
    """Whether a line of the index is a row (it has its fields)."""
    return isinstance(line, (list, tuple)) and len(line) > 3 and isinstance(line[3], dict)


def read_line(line):
    """(document, locator, text, fields or None) of a line of the index."""
    return line[0], line[1], line[2], (line[3] if is_row(line) else None)


# ---------------------------------------------------------------- the database's columns
#
# The database's `rows` table holds a row's line as columns: its document and text beside its
# fields, a list joined by LIST_SEP, the abbreviations as JSON, a field not set as null.
# DB_VERSION, in the database's `meta` as `v`, says which columns it has: 1 none (no `rows`
# table, issue #247), 2 the row (issue #266), 3 ROW_ABBREV (#324), 4 ROW_DISPUTE (#344), 5 the
# grade (#369). A reader knows a database's columns from its version and never guesses them; one
# of a newer version than its own is read for the columns it knows.

DB_VERSION = 5
ROW_COLUMNS = (
    ("id", "text primary key", 2),
    ("doc", "integer", 2),
    ("page", "integer", 2),
    ("number", "text", 2),
    ("section", "text", 2),
    ("text", "text", 2),
    ("strength", "text", 2),
    ("level", "text", 2),
    ("family", "text", 2),
    ("source", "text", 2),
    ("confirmed", "integer", 2),
    ("context", "text", 3),
    ("expanded", "text", 3),
    ("unexplained", "text", 3),
    ("abbr", "text", 3),
    ("disputed", "text", 4),
    ("second_text", "text", 4),
    ("grade", "text", 5),
)


def column_defs():
    """The `rows` table's columns as `create table` takes them."""
    return ", ".join("%s %s" % (name, kind) for name, kind, _ in ROW_COLUMNS)


def db_version(meta):
    """The DB_VERSION a database's `meta` ({key: value}) says it was written in (1 when none)."""
    try:
        return int((meta or {}).get("v") or 1)
    except (TypeError, ValueError):
        return 1


def db_columns(version=DB_VERSION):
    """The columns of the `rows` table of a database of `version`, in their order (none before
    2; a newer version's: those this module knows)."""
    return tuple(name for name, _, since in ROW_COLUMNS if since <= version)


def row_to_columns(line):
    """A row's line as the values of the `rows` table, in ROW_COLUMNS' order."""
    document, _, text, fields = read_line(line)
    out = []
    for name, _, _ in ROW_COLUMNS:
        if name == "doc":
            out.append(document)
        elif name == "text":
            out.append(text)
        elif name == "source":
            out.append(fields.get("source") or "rule")
        elif name == "confirmed":
            out.append(int(fields.get("confirmed") or 0))
        elif name in ROW_LISTS:
            out.append(LIST_SEP.join(fields[name]) if fields.get(name) else None)
        elif name in ROW_JSON:
            out.append(json.dumps(fields[name], ensure_ascii=False) if fields.get(name) else None)
        elif name in ROW_EXTRA:
            out.append(fields.get(name) or None)
        else:
            out.append(fields.get(name))
    return tuple(out)


def row_from_columns(names, values):
    """(document, text, fields) of a row read from the `rows` table as columns `names`: the
    fields as its line holds them (ROW_EXTRA only where set, a list as a list)."""
    document, text, fields = None, None, {}
    for name, value in zip(names, values):
        if name == "doc":
            document = value
        elif name == "text":
            text = value
        elif name in ROW_EXTRA:
            if value in (None, ""):
                continue
            if name in ROW_LISTS and isinstance(value, str):
                value = [x for x in value.split(LIST_SEP) if x]
            elif name in ROW_JSON and isinstance(value, str):
                try:
                    value = json.loads(value)
                except ValueError:
                    continue
            fields[name] = value
        else:
            fields[name] = value
    return document, text, fields


# ---------------------------------------------------------------- topic cards
#
# `cards.jsonl`: a header {"v": CARDS_VERSION, "kind": "topic_cards", "built"}, then one card a
# line, {"subtopic", "point", "decision", "tag", "rows": [row]}. A card's row is the row's fields
# (less CARD_LEAVES) and its text, with what the card adds: `rank`, `matched`, and after the card
# pass a `paraphrase`. CARDS_VERSION 1 named the row's id `row` and its source `read_by`; 2 holds
# the plain row. A reader takes both, and a newer version for the fields it knows.

CARDS_VERSION = 2
CARDS_KIND = "topic_cards"
CARD_LEAVES = ("abbr",)  # a card's row has `expanded`, which writes them out


class NotCardsFile(ValueError):
    """A file read as topic cards that is not one (its first line is not a cards header)."""


def cards_header(built):
    """The first line of a cards file."""
    return {"v": CARDS_VERSION, "kind": CARDS_KIND, "built": built}


def card_row(fields, text, **more):
    """A card's row: the row's fields (less CARD_LEAVES), then what the card adds, then its text."""
    out = {k: v for k, v in fields.items() if k not in CARD_LEAVES}
    out.update(more)
    out["text"] = text
    return out


def read_card_row(row):
    """A card's row in the plain row shape, from a card of any version (version 1's `row` and
    `read_by` as `id` and `source`)."""
    out = dict(row)
    if "id" not in out and "row" in out:
        out["id"] = out.pop("row")
    if "source" not in out and "read_by" in out:
        out["source"] = out.pop("read_by")
    return out


def cards_version(header):
    """The CARDS_VERSION a cards file's header says it was written in (1 when none)."""
    try:
        return int((header or {}).get("v") or 1)
    except (TypeError, ValueError):
        return 1


def read_cards_file(path):
    """(header, cards) of a cards file, gzip-compressed or plain, each card's rows in the plain
    row shape; (None, []) when there is no file. Raises NotCardsFile on a file whose header is
    not a cards header, ValueError (or OSError, EOFError) on one that cannot be read."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return None, []
    if data[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(data)
        except zlib.error as e:  # damaged inside its stream (issue #384): not an OSError
            raise ValueError("damaged: %s" % e) from e
    lines = [line for line in data.decode("utf-8").splitlines() if line.strip()]
    if not lines:
        raise ValueError("empty")
    header = json.loads(lines[0])
    if not isinstance(header, dict) or header.get("kind") != CARDS_KIND:
        raise NotCardsFile("not a topic cards file")
    cards = []
    for line in lines[1:]:
        card = json.loads(line)
        if isinstance(card, dict) and isinstance(card.get("rows"), list):
            rows = [read_card_row(r) for r in card["rows"] if isinstance(r, dict)]
            cards.append(dict(card, rows=rows))
    return header, cards


# ---------------------------------------------------------------- confirmations
#
# `confirmed.jsonl`: one line a row a checker read against its page, {"row": its id, "sha": the
# hash of the document it was read in, "tag": that document's guideline tag, "date"}.


def read_confirmed_file(path):
    """The confirmations of a file, one per row id (the latest by date), by id; lines that are
    not one are passed over; [] when there is no file. Raises OSError or UnicodeDecodeError on
    one that cannot be read."""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return []
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if not isinstance(rec, dict) or not rec.get("row") or not rec.get("sha"):
            continue
        rec = {k: rec.get(k) for k in ("row", "sha", "tag", "date")}
        rec["row"], rec["sha"] = str(rec["row"]), str(rec["sha"])
        was = out.get(rec["row"])
        if was is None or str(rec.get("date") or "") >= str(was.get("date") or ""):
            out[rec["row"]] = rec
    return [out[k] for k in sorted(out)]
