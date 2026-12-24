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
import unicodedata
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


# ---------------------------------------------------------------- what a document is, and its links
#
# Issue #797, ADR 0046. A library folder's `library.json` holds one record a document, written by
# `library_records.py`; the build copies the RECORD_FIELDS onto the document's entry of the
# index's header. A document's type is held there and nowhere else, and so are the sub-topics
# (`WID-01a`) and decision points (`WID-01a#2`) it answers beyond those whose bracket names it.

LIBRARY_TYPES = {  # each kind of document, with the tier its claims get
    "guideline": 1,
    "product text": 1,
    "trial": 2,
    "systematic review": 2,
    "review": 3,
    "teaching": 3,
}
NO_SOURCE = ("expert review", "no guideline")  # a bracket's words for a point with no guideline
RECORDS_MARK = "records"  # in library.json: the documents have records since this date
RECORD_FIELDS = (
    "type",
    "unclear",
    "specialty",
    "subtopics",
    "points",
    "authors",
    "journal",
    "doi",
    "pmid",
    "duplicate_of",
    "corrected",  # when the owner last said what (`later_words`)
)


def source_key(tag):
    """A guideline tag as two of them are compared: case and punctuation apart."""
    return " ".join(re.sub(r"[^\w]+", " ", str(tag or "").casefold()).split())


def cited_keys(tags):
    """The keys of the tags a blueprint cites that name a guideline."""
    return {source_key(t) for t in tags} - set(NO_SOURCE)


def record_onto(doc, told, dated):
    """Puts the record `told` (an entry of library.json, or {}) of a document onto `doc`, its
    entry of the header, which has its `sha`. A record is for one file: where the file has
    been replaced since, or a folder with records (`dated`) has none for it yet, `doc` is marked
    `unrecorded` and its type is not known. An entry with no `sha` is what the owner wrote by
    hand: a type there is his word."""
    if told.get("type") and not told.get("sha"):
        doc["type"] = told["type"]
    elif told.get("sha") and told["sha"] == doc.get("sha"):
        doc.update((k, told[k]) for k in RECORD_FIELDS if told.get(k))
    elif dated or told.get("sha"):
        doc["unrecorded"] = True


CORRECTIONS_FILE = "passes/corrections.jsonl"  # in the owner's private bank: his word on a document


def later_words(doc, x):
    """What of the correction `x` still counts for a document or its record: {"type", "specialty",
    "link", "unlink"}, without what has been said later. `corrected` of the document holds when
    each thing was last said, at the folder or in the bank: "type", "specialty", an id linked or
    unlinked, and "WID-01a#" for all points of a sub-topic unlinked."""
    have, at = doc.get("corrected") or {}, str(x.get("at") or "")

    def new(what):
        return at > have.get(what, "")

    out = {k: x[k] for k in ("type", "specialty") if x.get(k) and new(k)}
    link = [i for i in x.get("link") or [] if new(i) and new(i.split("#")[0] + "#")]
    unlink = []
    for i in x.get("unlink") or []:
        if "#" in i:
            unlink += [i] if new(i) else []
        elif new(i + "#"):
            under = [p for p in doc.get("points") or [] if p.startswith(i + "#")]
            gone = [p for p in under if new(p)]
            # linked since, itself or a point of it: the sub-topic stays
            unlink += [i] if new(i) and gone == under else gone
    out.update((k, v) for k, v in (("link", link), ("unlink", unlink)) if v)
    return out


def said_at(doc, x, at):
    """`corrected` of a document once `x` ({"type", "specialty", "link", "unlink"}) was said `at`
    that time. A time never goes back: a clock may be wrong."""
    unlink = x.get("unlink") or []
    what = [k for k in ("type", "specialty") if x.get(k)] + list(x.get("link") or []) + unlink
    have = dict(doc.get("corrected") or {})
    for k in what + [i + "#" for i in unlink if "#" not in i]:
        have[k] = max(at, have.get(k, ""))
    return have


def link_onto(doc, link, unlink):
    """The links of a document or its record changed: a point's sub-topic is linked with it, and
    goes with its points."""
    points = {p for p in doc.get("points") or [] if not {p, p.split("#")[0]} & set(unlink)}
    points |= {i for i in link if "#" in i}
    subs = (set(doc.get("subtopics") or []) - set(unlink)) | {i for i in link if "#" not in i}
    subs |= {p.split("#")[0] for p in points}
    for k, v in (("points", points), ("subtopics", subs)):
        if v:
            doc[k] = sorted(v)
        else:
            doc.pop(k, None)


def correct_onto(doc, lines):
    """The owner's corrections (`lines` of CORRECTIONS_FILE; issue #800) put onto a document's
    entry of the header, the oldest first: he makes them in any chat, and the index is built
    later. What its record was told later stands."""
    for x in sorted(lines, key=lambda x: str(x.get("at") or "")):
        if x.get("sha") != doc.get("sha"):
            continue
        word = later_words(doc, x)
        if word.get("type"):
            doc["type"] = word["type"]
            doc.pop("unclear", None)
            doc.pop("unrecorded", None)
        if word.get("specialty"):
            doc["specialty"] = word["specialty"]
        if word.get("link") or word.get("unlink"):
            link_onto(doc, word.get("link") or [], word.get("unlink") or [])
        if word:
            doc["corrected"] = said_at(doc, x, x["at"])
    return doc


class PointSources:
    """The documents a decision point rests on: the one place that says so (issue #797).
    `documents` are the entries of an index's header, in order; `newest(tag)` gives the tag
    of the newest edition on record, or None."""

    def __init__(self, documents, newest=None):
        self.documents, self.newest = list(documents), newest or (lambda tag: None)
        self.by_tag, self.by_point = {}, {}
        for n, doc in enumerate(self.documents):
            for tag in [doc.get("tag")] + list(doc.get("also") or []):
                if tag:
                    self.by_tag.setdefault(source_key(tag), []).append(n)
            if doc.get("tag") and not doc.get("duplicate_of"):
                for point in doc.get("points") or []:
                    self.by_point.setdefault(point, []).append(n)

    def kind(self, n, cited=False):
        """The type of document `n`: its record's; else, where a decision point cites it and
        it is not waiting for a record, "guideline"; else None (not known)."""
        doc = self.documents[n]
        if doc.get("type"):
            return doc["type"] if doc["type"] in LIBRARY_TYPES else None
        named = source_key(doc.get("tag")) not in NO_SOURCE
        return "guideline" if cited and named and not doc.get("unrecorded") else None

    def under(self, tag):
        """The document that stands for the tag `tag`: the first under it that is guideline or
        product text, else the first; None where there is none."""
        found = self.by_tag.get(source_key(tag)) or [None]
        return next((n for n in found if self.gives_guidance(n)), found[0])

    def gives_guidance(self, n):
        """Whether document `n`, found by a tag a decision point cites, may stand as tier 1."""
        return n is not None and LIBRARY_TYPES.get(self.kind(n, cited=True)) == 1

    def _replaced(self, tag):
        """Whether the library also holds the edition on record that replaced `tag`."""
        new = self.newest(tag)
        return bool(new) and source_key(new) in self.by_tag

    def of(self, point, cited):
        """[{"tag", "document" (its place, None: not in the library), "type", "tier",
        "linked"}] of the point `point` ("WID-01a#2"), whose bracket cites the tags `cited`:
        these first, then the documents its records link to it. `tier` is None where the type
        is not known."""
        out, seen = [], set()
        found = [
            (
                tag,
                None if source_key(tag) in NO_SOURCE else self.under(self.newest(tag) or tag),
            )
            for tag in cited
        ]
        linked = [(self.documents[n]["tag"], n) for n in self.by_point.get(point, [])]
        for k, (tag, n) in enumerate(found + linked):
            if k >= len(found) and (n in seen or self._replaced(tag)):
                continue
            seen.add(n)
            kind = None if n is None else self.kind(n, cited=k < len(found))
            out.append(
                {
                    "tag": tag,
                    "document": n,
                    "type": kind,
                    "tier": LIBRARY_TYPES.get(kind),
                    "linked": k >= len(found),
                }
            )
        return out

    def guidelines(self, point, cited):
        """The tags of `of` a pass over guidelines reads: every cited one, but for a document
        its record says is no guideline or whose type is not known, and the linked ones that
        are guideline or product text."""
        return [s["tag"] for s in self.of(point, cited) if s["document"] is None or s["tier"] == 1]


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


# ---------------------------------------------------------------- the full-text index's words
#
# The database's full-text indexes (FTS5) read folded text with FTS_TOKENIZE: SQLite's unicode61
# splits it into words (letters and digits; the common Latin accents dropped) and porter stems
# each. A Python whose sqlite3 has no FTS5 reads the JSON lines instead (ADR 0028), and asks them
# by `fts_words`: the same words, so that both readers find the same passages and rows (issue
# #379). Checked against SQLite's own words (fts5vocab) for every code point and for 280,000
# generated words: the same, but for 3,345 of the 1,111,936 code points, symbols and marks of
# other scripts that SQLite's Unicode tables and Python's read apart (the first is U+058D).

FTS_TOKENIZE = "porter unicode61"
# the combining marks unicode61 drops inside a word; any other is a space
FTS_DIACRITICS = frozenset(
    list(range(0x300, 0x305))
    + list(range(0x306, 0x30D))
    + [0x30F, 0x311, 0x31B]
    + list(range(0x323, 0x329))
    + [0x32D, 0x32E, 0x330, 0x331]
)


class _FtsChars(dict):
    """A character's part in a word as unicode61 reads it (for `str.translate`): itself (a
    letter, a digit or a private-use character), its letter without an accent unicode61 drops,
    nothing (such an accent alone) or a space."""

    def __missing__(self, cp):
        ch = chr(cp)
        kind = unicodedata.category(ch)
        if kind[0] in "LN" or kind in ("Co", "Cn"):  # unassigned: a letter, as in SQLite
            d = unicodedata.normalize("NFD", ch)
            plain = len(d) == 2 and d[0] < "\x80" and ord(d[1]) in FTS_DIACRITICS
            out = d[0] if plain else ch
        else:
            out = "" if cp in FTS_DIACRITICS else " "
        self[cp] = out
        return out


_FTS_CHARS = _FtsChars()
_FTS_STEMS = {}
_STEP2 = (
    ("ational", "ate"),
    ("tional", "tion"),
    ("enci", "ence"),
    ("anci", "ance"),
    ("izer", "ize"),
    ("bli", "ble"),
    ("alli", "al"),
    ("entli", "ent"),
    ("eli", "e"),
    ("ousli", "ous"),
    ("ization", "ize"),
    ("ation", "ate"),
    ("ator", "ate"),
    ("alism", "al"),
    ("iveness", "ive"),
    ("fulness", "ful"),
    ("ousness", "ous"),
    ("aliti", "al"),
    ("iviti", "ive"),
    ("biliti", "ble"),
    ("logi", "log"),
)
_STEP3 = (
    ("icate", "ic"),
    ("ative", ""),
    ("alize", "al"),
    ("iciti", "ic"),
    ("ical", "ic"),
    ("ful", ""),
    ("ness", ""),
)
_STEP4 = [
    "al",
    "ance",
    "ence",
    "er",
    "ic",
    "able",
    "ible",
    "ant",
    "ement",
    "ment",
    "ent",
    "ion",
    "ou",
    "ism",
    "ate",
    "iti",
    "ous",
    "ive",
    "ize",
]


def _consonant(w, i):
    if w[i] in "aeiou":
        return False
    return w[i] != "y" or i == 0 or not _consonant(w, i - 1)


def _measure(w):
    """Porter's m: the vowel-consonant sequences of `w`."""
    n, i, k = 0, 0, len(w)
    while i < k and _consonant(w, i):
        i += 1
    while i < k:
        while i < k and not _consonant(w, i):
            i += 1
        if i == k:
            break
        while i < k and _consonant(w, i):
            i += 1
        n += 1
    return n


def _has_vowel(w):
    return any(not _consonant(w, i) for i in range(len(w)))


def _cvc(w):
    k = len(w)
    return (
        k >= 3
        and _consonant(w, k - 1)
        and not _consonant(w, k - 2)
        and _consonant(w, k - 3)
        and w[-1] not in "wxy"
    )


def _ends(w, end):
    return len(w) > len(end) and w.endswith(end)


def _longest(w, ends):
    found = [e for e in ends if _ends(w, e[0] if isinstance(e, tuple) else e)]
    return max(found, key=lambda e: len(e[0] if isinstance(e, tuple) else e), default=None)


def _porter(w):
    """A word's stem by Porter's algorithm as SQLite's porter tokenizer has it (its bytes as
    Latin-1, so that a letter outside ASCII is a consonant, as there)."""
    if _ends(w, "sses") or _ends(w, "ies"):
        w = w[:-2]
    elif not _ends(w, "ss") and _ends(w, "s"):
        w = w[:-1]
    cut = False
    if _ends(w, "eed"):
        w = w[:-1] if _measure(w[:-3]) > 0 else w
    elif _ends(w, "ed") and _has_vowel(w[:-2]):
        w, cut = w[:-2], True
    elif _ends(w, "ing") and _has_vowel(w[:-3]):
        w, cut = w[:-3], True
    if cut:
        if _ends(w, "at") or _ends(w, "bl") or _ends(w, "iz"):
            w += "e"
        elif len(w) > 1 and w[-1] == w[-2] and w[-1] not in "aeioulsz":
            w = w[:-1]
        elif _measure(w) == 1 and _cvc(w):
            w += "e"
    if _ends(w, "y") and _has_vowel(w[:-1]):
        w = w[:-1] + "i"
    for table in (_STEP2, _STEP3):
        found = _longest(w, table)
        if found and _measure(w[: -len(found[0])]) > 0:
            w = w[: -len(found[0])] + found[1]
    found = _longest(w, _STEP4)
    if found:
        stem = w[: -len(found)]
        if _measure(stem) > 1 and (found != "ion" or stem.endswith(("s", "t"))):
            w = stem
    if _ends(w, "e"):
        stem = w[:-1]
        if _measure(stem) > 1 or (_measure(stem) == 1 and not _cvc(stem)):
            w = stem
    if _ends(w, "ll") and _measure(w[:-1]) > 1:
        w = w[:-1]
    return w


def _fts_stem(word):
    stem = _FTS_STEMS.get(word)
    if stem is None:
        raw = word.encode("utf-8")
        stem = word
        if 3 <= len(raw) <= 64:  # as SQLite: a shorter or longer word is left as it is
            stem = _porter(raw.decode("latin-1")).encode("latin-1").decode("utf-8", "replace")
        _FTS_STEMS[word] = stem
    return stem


def fts_split(folded):
    """The words of folded text (`fold_text`), not yet stemmed."""
    return folded.translate(_FTS_CHARS).split()


def fts_words(folded):
    """The words of folded text (`fold_text`) as the database's full-text index holds them."""
    return [_fts_stem(w) for w in fts_split(folded)]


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
