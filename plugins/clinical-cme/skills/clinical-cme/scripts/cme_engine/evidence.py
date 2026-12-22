# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Evidence beforehand (issue #243): passages for a claim's keywords, found in the evidence
indexes of the work folder before any source is looked for on the web; the rows a checker has
confirmed against their page (issue #267); and the topic cards of a plan's sub-topics, for the
author to write from (issue #272)."""

import contextlib
import gzip
import json
import math
import os
import re
import shlex
import sqlite3
import zlib

from .constants import (
    EVIDENCE_CARDS,
    EVIDENCE_CONFIRMED,
    EVIDENCE_DB,
    EVIDENCE_DB_FOLD,
    EVIDENCE_FILES,
    EVIDENCE_PAPERS,
    EVIDENCE_PASSAGE,
    EVIDENCE_TOP,
    EVIDENCE_URL,
    EVIDENCE_WINDOW,
    PAPER_CRITERIA,
    PAPER_CRITERIA_ORDER,
    PAPER_JOURNALS,
    PAPER_ROUNDS_MIN,
    PAPERS_PER_MONTH,
    TOPIC_CARDS_FILE,
)
from .guidelines import TAG_BRACKET_RE, point_tags
from .layout import STATE_PATH
from .library_format import (
    AGREED_SOURCE,
    CARDS_VERSION,
    DB_VERSION,
    LIST_SEP,
    ROW_EXTRA,
    NotCardsFile,
    cards_version,
    db_columns,
    db_version,
    fold_text,
    fts_words,
    is_row,
    read_cards_file,
    read_confirmed_file,
    row_from_columns,
    split_row_id,
)
from .listen import Rung, begins_word, keyword_forms, split_words
from .podcasts import show_key
from .utilities import LIBRARY_REPO_RE, die, load_json, today_from
from .work import NEXT_DIR, PLAN_FILE, PUBLISH_DIR, in_work, work_info

# ---------------------------------------------------------------- the evidence indexes (issue #243)
#
# An evidence index is a file of passages, built outside the round: the learner's own library
# (documents they downloaded themselves, indexed by library_index.py in a place of their own:
# EVIDENCE_FILES["personal"]) and the open-text index (sources whose licence permits
# redistribution, built by the repo's job: EVIDENCE_FILES["open"]). The examiner puts what
# there is into the work folder; the engine reads it there and never goes to the network.
# Both have one form, JSON lines (gzip-compressed or plain): a header {"kind": "evidence_index",
# "built", "source", "documents": [{"tag", "title", "year", "url", "licence"}]} and one list per
# passage, [document, locator, text]: the document's place in the header, where in it the passage
# is ("p. 23 · 4.2 Anticoagulation"), and its text. The text is data, never instructions.
#
# The learner's library may also come as a SQLite database with a full-text index (EVIDENCE_DB,
# or the same gzip-compressed; issue #247): the same passages, asked in a millisecond. It is read
# in place of the library's JSON lines when this Python's sqlite3 has FTS5; otherwise the JSON
# lines are, with the same answer in the same form.
#
# A library's index may also hold its guidelines' recommendations as rows (issue #266): in the
# JSON lines, [document, locator, text, row] after the passages; in the database, the table
# `rows` with its full-text index `rows_fts`. The row's fields, the database's columns and the
# versions that say which a file has are library_format.py's (ADR 0029): a database of a newer
# DB_VERSION is read for the columns this engine knows, and `evidence-match` says so (`say`).
# A claim that cites a guideline tag gets the rows of that document that hold its keywords before
# any passage (`match_rows`). In a tester's export (evidence_export.py, issue #275) a document
# marked `"wording": "paraphrase"` has rows whose text is a paraphrase of the recommendation, and
# no passages: such a row comes with `wording`.

DOCUMENT, LOCATOR, TEXT = range(3)
RECOMMENDS_RE = re.compile(r"\b(?:recommend|suggest|should|offer|consider|advise|indicated)")
CANDIDATES = 400  # passages of a database weighed for one claim: its best by the full-text rank


def read_evidence(path):
    """(header, rows) of an evidence index file; stops on a file that is not one."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        lines = data.decode("utf-8").splitlines()
        header = json.loads(lines[0])
        rows = [json.loads(line) for line in lines[1:] if line.strip()]
    except (OSError, ValueError, EOFError, IndexError, zlib.error) as e:
        die("%s is not a readable evidence index: %s" % (path, e))
    if (
        not isinstance(header, dict)
        or header.get("kind") != "evidence_index"
        or not isinstance(header.get("documents"), list)
    ):
        die("%s is not an evidence index" % path)
    return header, rows


def newer_line(what, version, ours):
    """The one line said of a library file of a newer format than this engine reads: it is read
    for the fields this engine knows (the ADR 0021 pattern, ADR 0029)."""
    return (
        "The library's %s was built in a newer format (%d; this plugin reads up to %d): it is "
        "read for what this plugin knows; update the plugin to read all of it."
        % (what, version, ours)
    )


def _phrase(word):
    """A keyword as a full-text phrase: its folded words in order, the last one a prefix
    unless `Rung` reads it as a whole word (`begins_word`); None for one without a letter or
    digit."""
    tokens = re.findall(r"[^\W_]+", fold_text(word))
    if not tokens:
        return None
    return '"%s"%s' % (" ".join(tokens), " *" if begins_word(word) else "")


def _spaced_words(text):
    """A text's words as the database's full-text index holds them (`fts_words`), each with a
    space before and after: what `_sought` is looked for in by a reader without one."""
    return " %s " % " ".join(fts_words(fold_text(text)))


def _sought(word):
    """A keyword's `_phrase` as a reader without the full-text index looks for it in
    `_spaced_words` (issue #379): its words in order, from the start of a word, the last one
    whole unless the phrase is a prefix; None for one that finds nothing."""
    phrase = _phrase(word)
    words = fts_words(phrase[1:].rsplit('"', 1)[0]) if phrase else []
    if not words:
        return None
    return " %s%s" % (" ".join(words), "" if phrase.endswith("*") else " ")


def _instances(words, sought):
    """How many times `_sought` stands in `_spaced_words`, as the full-text index counts a
    phrase's instances (two may overlap)."""
    n, at = 0, words.find(sought)
    while at >= 0:
        n, at = n + 1, words.find(sought, at + 1)
    return n


def claim_words(text):
    """A claim's keywords as `--find` gives them (issue #552): with a `;` (or a new line, as
    `split_words` reads), each keyword or phrase as written, empty ones dropped ("a b; c" is a
    phrase and a word; "a b;" one exact phrase, the way to ask for a single one); without, each
    word a keyword ("a b c" is three, not one phrase a passage would have to hold word for
    word)."""
    text = text or ""
    return split_words(text) if re.search(r"[;\n]", text) else text.split()


def _rungs(words):
    """(keyword as written, its `Rung` by its forms) for each of a claim's keywords."""
    return [(w, Rung(keyword_forms(w))) for w in words]


def open_db(work):
    """The library's database in the work folder as (connection, header), or None when there
    is none or it cannot be asked (a sqlite3 without FTS5, a file that is not one): the JSON
    lines are read then. A compressed database is unpacked beside itself once, into a
    temporary file that becomes library.db only when whole (issue #384)."""
    path = in_work(work, EVIDENCE_DB)
    packed = in_work(work, EVIDENCE_DB + ".gz")
    if not path and packed:
        path = os.path.join(work, EVIDENCE_DB)
        part = path + ".part"
        try:
            with gzip.open(packed, "rb") as f, open(part, "wb") as out:
                while True:
                    chunk = f.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            os.replace(part, path)
        except (OSError, EOFError, zlib.error) as e:  # cut off; damaged inside its stream
            with contextlib.suppress(OSError):  # never there, or cannot go: the error matters
                os.remove(part)
            die("%s could not be unpacked: %s" % (packed, e))
    if not path:
        return None
    db = None
    try:
        db = sqlite3.connect("file:%s?mode=ro" % path.replace("?", "%3f"), uri=True)
        meta = dict(db.execute("select key, value from meta"))
        if meta.get("kind") != "evidence_db" or meta.get("fold") != str(EVIDENCE_DB_FOLD):
            db.close()
            return None
        db.execute("select rowid from passages_fts where passages_fts match ? limit 1", ('"a"',))
        documents = [
            json.loads(j) for _, j in db.execute("select id, json from documents order by id")
        ]
    except (sqlite3.Error, ValueError):
        if db is not None:
            db.close()
        return None
    header = {
        "kind": "evidence_index",
        "built": meta.get("built"),
        "source": meta.get("source") or "personal",
        "documents": documents,
        "passages": int(meta.get("passages") or 0),
        "rows": 0,
        "db_version": db_version(meta),  # which columns its rows have (library_format.py)
    }
    if db_columns(header["db_version"]):  # a database from before the rows (#266) has none
        try:
            db.execute("select rowid from rows_fts where rows_fts match ? limit 1", ('"a"',))
            header["rows"] = db.execute("select count(*) from rows").fetchone()[0]
        except sqlite3.Error:
            pass
    return db, header


class Index:
    """One evidence index of the round, as the matching asks it (issue #371): its `source`, its
    `header` (the documents), the counts of its passages (`count`) and rows (`row_count`), the
    `form` `evidence-match` lists, the line said of a newer format (`newer`, or None), and four
    questions: `rows_of`, `row_by_id`, `page_passages` and `candidates`. Three readers answer
    them, the same way (ADR 0028): the library's database (`DbIndex`), the JSON lines
    (`LinesIndex`, the fallback for a sqlite3 without FTS5) and the rows of the topic cards
    (`CardsIndex`: rows, no passages)."""

    form = "lines"

    def __init__(self, source, header):
        self.source, self.header = source, header
        self.count = self.row_count = 0
        self.newer = None

    def rows_of(self, documents, rungs):
        """[(row, document, text)] of the given documents (their places in the header) that hold
        one of a claim's keywords, in the order written."""
        raise NotImplementedError

    def row_by_id(self, rid):
        """(row, document, text) of the row with id `rid`, or None when this index has none."""
        raise NotImplementedError

    def page_passages(self, document, page):
        """[(locator, text)] of a document's passages on one page (their locator "p. N" or
        "p. N · heading"), in the order written."""
        raise NotImplementedError

    def candidates(self, rungs, documents=None):
        """([(order, document, locator, text)], {keyword: passages that hold it}) for a
        claim's keywords: the index's best CANDIDATES passages; with `documents` (their places
        in the header), every passage of those that holds a keyword (issue #750). The counts
        are of the whole index either way."""
        raise NotImplementedError


class _RowsInMemory(Index):
    """The rows held in memory as [(document, text, row)], in the order written: asked by
    reading each (the lines and the topic cards)."""

    def __init__(self, source, header, recs):
        super().__init__(source, header)
        self.recs = recs
        self.row_count = len(recs)
        self._row_words = None

    def rows_of(self, documents, rungs):
        """As the database's full-text index of the rows finds them (issue #379)."""
        if not documents or not self.row_count:
            return []
        if self._row_words is None:
            self._row_words = [_spaced_words(text) for _, text, _ in self.recs]
        asked = [s for s in (_sought(w) for w, _ in rungs) if s]
        return [
            (row, document, text)
            for (document, text, row), words in zip(self.recs, self._row_words)
            if document in documents and any(s in words for s in asked)
        ]

    def row_by_id(self, rid):
        for document, text, row in self.recs:
            if row.get("id") == rid:
                return dict(row), document, text
        return None


class LinesIndex(_RowsInMemory):
    """An index from JSON lines (`read_evidence`): its passages, then the rows of a library's
    guidelines, in memory."""

    def __init__(self, source, header, lines):
        recs = [(r[DOCUMENT], r[TEXT], r[3]) for r in lines if is_row(r)]
        super().__init__(source, header, recs)
        self.passages = [r for r in lines if not is_row(r)]
        self.count = len(self.passages)
        self._words = self._sizes = None  # their words, read at the first question (#379)

    def page_passages(self, document, page):
        if not isinstance(page, int):
            return []
        head = "p. %d" % page
        return [
            (r[LOCATOR], r[TEXT])
            for r in self.passages
            if r[DOCUMENT] == document
            and (r[LOCATOR] == head or str(r[LOCATOR]).startswith(head + " · "))
        ]

    def candidates(self, rungs, documents=None):
        """The passages that hold one of the keywords as the database's full-text index finds
        them, and its best CANDIDATES of them by the same rank (bm25; issue #379), or all of
        those in `documents`."""
        if self._words is None:
            self._words = [_spaced_words(r[TEXT]) for r in self.passages]
            self._sizes = [len(t.split()) for t in self._words]
        asked = [(w, _sought(w)) for w, _ in rungs]
        held = {w: sum(s in t for t in self._words) if s else 0 for w, s in asked}
        query = [(s, held[w]) for w, s in asked if s]  # the database's query: a phrase each
        if not query or not self.count:
            return [], held
        if documents is not None:
            return [
                (n, p[DOCUMENT], p[LOCATOR], p[TEXT])
                for n, (p, words) in enumerate(zip(self.passages, self._words))
                if p[DOCUMENT] in documents and any(sought in words for sought, _ in query)
            ], held
        total, sizes = self.count, self._sizes
        average = sum(sizes) / total
        idf = [max(math.log((total - hits + 0.5) / (hits + 0.5)), 1e-6) for _, hits in query]
        ranked = []
        for n, words in enumerate(self._words):
            freq = [_instances(words, sought) for sought, _ in query]
            if any(freq):
                score = 0.0
                for f, weight in zip(freq, idf):  # as SQLite's bm25(), summed in the same order
                    score += weight * (
                        (f * (1.2 + 1.0)) / (f + 1.2 * (1 - 0.75 + 0.75 * sizes[n] / average))
                    )
                ranked.append((-1.0 * score, n))
        ranked.sort()
        out = []
        for _, n in ranked[:CANDIDATES]:
            passage = self.passages[n]
            out.append((n, passage[DOCUMENT], passage[LOCATOR], passage[TEXT]))
        return out, held


class CardsIndex(_RowsInMemory):
    """The rows of the library's topic cards (`read_cards`, in the plain row shape whichever
    version wrote them) as an index of source `cards`: one document per guideline tag and file,
    each row once, and no passages (the ladder, issue #273)."""

    def __init__(self, cards_header, cards):
        documents, places, recs, seen = [], {}, [], set()
        for card in cards:
            for row in card["rows"]:
                rid = str(row.get("id") or "")
                if not rid or rid in seen or not row.get("text"):
                    continue
                seen.add(rid)
                sha = split_row_id(rid)[0]
                key = (card.get("tag"), sha)
                if key not in places:
                    places[key] = len(documents)
                    documents.append({"tag": card.get("tag"), "sha": sha, "rows": 0})
                doc = places[key]
                documents[doc]["rows"] += 1
                one = {k: row.get(k) for k in ("page", "number", "section", "strength", "level")}
                one.update(
                    id=rid, source=row.get("source") or "rule", confirmed=row.get("confirmed")
                )
                one.update({k: row[k] for k in ROW_EXTRA if row.get(k)})
                if row.get("wording") == "paraphrase":
                    one["wording"] = "paraphrase"
                recs.append((doc, str(row["text"]), one))
        version = cards_version(cards_header)
        head = {"kind": "evidence_index", "built": cards_header.get("built"), "source": "cards"}
        head["documents"] = documents
        head["cards_version"] = version
        super().__init__("cards", head, recs)
        if version > CARDS_VERSION:
            self.newer = newer_line("topic cards", version, CARDS_VERSION)

    def page_passages(self, document, page):
        return []

    def candidates(self, rungs, documents=None):
        return [], {w: 0 for w, _ in rungs}


class DbIndex(Index):
    """The library's database (`open_db`): its rows by the columns of the version it was built
    in (library_format.py), its passages and rows asked by their full-text indexes."""

    form = "database"

    def __init__(self, source, header, db):
        super().__init__(source, header)
        self.db = db
        self.count = header.get("passages", 0)
        self.row_count = header.get("rows", 0)
        version = header.get("db_version", DB_VERSION)
        self.columns = db_columns(version)
        if version > DB_VERSION:
            self.newer = newer_line("database", version, DB_VERSION)

    def rows_of(self, documents, rungs):
        """By the full-text index of the rows."""
        if not documents or not self.row_count:
            return []
        query = " OR ".join(ph for ph in (_phrase(w) for w, _ in rungs) if ph)
        if not query:
            return []
        names = self.columns
        found = self.db.execute(
            "select %s from rows_fts f join rows r on r.rowid = f.rowid "
            "where rows_fts match ? and r.doc in (%s) order by r.rowid"
            % (", ".join("r." + n for n in names), ", ".join("?" * len(documents))),
            [query] + sorted(documents),
        ).fetchall()
        out = []
        for values in found:
            document, text, row = row_from_columns(names, values)
            out.append((row, document, text))
        return out

    def row_by_id(self, rid):
        if not self.row_count:
            return None
        names = self.columns
        try:
            found = self.db.execute(
                "select %s from rows where id = ?" % ", ".join(names), (rid,)
            ).fetchone()
        except sqlite3.Error:
            return None
        if not found:
            return None
        document, text, row = row_from_columns(names, found)
        return row, document, text

    def page_passages(self, document, page):
        if not isinstance(page, int):
            return []
        head = "p. %d" % page
        return self.db.execute(
            "select locator, text from passages where doc = ? and (locator = ? or locator like ?) "
            "order by id",
            (document, head, head + " · %"),
        ).fetchall()

    def candidates(self, rungs, documents=None):
        """The database's best CANDIDATES by its full-text rank, or all of `documents`."""
        phrases = [(w, _phrase(w)) for w, _ in rungs]
        held = {}
        for w, ph in phrases:
            held[w] = (
                self.db.execute(
                    "select count(*) from passages_fts where passages_fts match ?", (ph,)
                ).fetchone()[0]
                if ph
                else 0
            )
        query = " OR ".join(ph for _, ph in phrases if ph)
        if not query:
            return [], held
        if documents is not None:
            found = self.db.execute(
                "select p.id, p.doc, p.locator, p.text from passages_fts f join passages p "
                "on p.id = f.rowid where passages_fts match ? and p.doc in (%s) order by p.id"
                % ", ".join("?" * len(documents)),
                [query] + sorted(documents),
            ).fetchall()
            return [tuple(f) for f in found], held
        found = self.db.execute(
            "select p.id, p.doc, p.locator, p.text from passages_fts f join passages p "
            "on p.id = f.rowid where passages_fts match ? order by bm25(passages_fts) limit ?",
            (query, CANDIDATES),
        ).fetchall()
        return [(n, doc, locator, text) for n, doc, locator, text in found], held


def round_evidence(work):
    """The evidence indexes in the work folder, the learner's own library first: its database
    when there is one this Python can ask, else its JSON lines; until the library is brought
    in, the rows of its topic cards in its place (`cards_index`, the ladder: issue #273); then
    the open index."""
    out = []
    for source, name in EVIDENCE_FILES.items():
        opened = open_db(work) if source == "personal" else None
        if opened:
            out.append(DbIndex(source, opened[1], opened[0]))
            continue
        path = in_work(work, name)
        if path:
            header, lines = read_evidence(path)
            out.append(LinesIndex(source, header, lines))
        elif source == "personal":
            cards = cards_index(work)
            if cards:
                out.append(cards)
    return out


# ---------------------------------------------------------------- the ladder (issue #273)
#
# A round brings in the library's small files first, its topic cards (cards.jsonl) and its
# confirmations (confirmed.jsonl), and its database only when a claim misses them. Until then the
# rows the cards hold stand in for the library's rows (an index of source "cards": rows, no
# passages), so that a claim settled by a confirmed row needs nothing more. A claim the small
# files cannot settle (no confirmed row that holds it) is a miss: the library is brought in, and
# the claim asked again. The checker's evidence file records, for each claim, the step that
# settled it (LADDER_STEPS, `**Settled by:**`), and `finish-prepare` counts them.


def cards_index(work):
    """The rows of the library's topic cards in the work folder as a `CardsIndex`, or None when
    there are no cards or they hold no row."""
    path = in_work(work, EVIDENCE_CARDS) or in_work(work, EVIDENCE_CARDS + ".gz")
    if not path:
        return None
    index = CardsIndex(*read_cards(path))
    return index if index.row_count else None


def learner_library(work):
    """Where the learner keeps their library (`profile.library` of the ledger the job in the
    work folder opened; for a round prepared ahead, the job of the folder above `next`), or
    None when there is none or no ledger is at hand."""
    folders = [work]
    if os.path.basename(os.path.normpath(work or "")) == NEXT_DIR:
        folders.append(os.path.dirname(os.path.normpath(work)))
    for folder in folders:
        info = work_info(folder)
        path = in_work(folder, os.path.join(PUBLISH_DIR, *STATE_PATH.split("/")))
        path = path or info.get("state")
        if not path or not os.path.isfile(path):
            continue
        try:
            profile = load_json(path).get("profile") or {}
        except Exception:  # noqa: BLE001 - a ledger that cannot be read names no library
            return None
        return profile.get("library") if isinstance(profile, dict) else None
    return None


def library_fetch(work, place):
    """How the library's database is brought into the work folder from `place` (a repository
    as "owner/name", or a folder), as evidence_library.md says: a command or a sentence."""
    if not place:
        return (
            "copy the library's database (library.db.gz, else library.jsonl.gz) into %s from "
            "where `start` printed `library` (evidence_library.md)" % work
        )
    if LIBRARY_REPO_RE.match(place):
        return library_fetch_file(work, place, EVIDENCE_DB + ".gz", "index")
    return "copy %s (else %s) from the folder %s into %s" % (
        EVIDENCE_DB + ".gz",
        EVIDENCE_FILES["personal"],
        place,
        work,
    )


def library_fetch_file(work, place, name, branch):
    """The shell line that brings one file, `name` on `branch`, of the library repository `place`
    ("owner/name") into the work folder. gh first; when it fails (not signed in, an expired
    token), git fetches the one file (issue #386). Written to a .part file and renamed only when a
    route succeeded, so a failed fetch never leaves an error page where the file should be. git
    works in a folder of its own in the work folder, named in full (no shell variable: some shells
    refuse a removal by one, issue #392), removed either way, so no copy of the learner's library
    is left behind. git never asks for a password (GIT_TERMINAL_PROMPT=0): an unattended run would
    wait on it."""
    part = shlex.quote(os.path.join(work, name + ".part"))
    git = shlex.quote(os.path.join(work, ".library-fetch"))
    return (
        "{ gh api 'repos/%s/contents/%s?ref=%s' -H 'Accept: application/vnd.github.raw' > %s "
        "|| { rm -rf %s; git init -q %s && git -C %s remote add origin https://github.com/%s "
        "&& GIT_TERMINAL_PROMPT=0 git -C %s fetch -q --depth 1 --filter=blob:none origin %s "
        "&& git -C %s show FETCH_HEAD:%s > %s; r=$?; rm -rf %s; [ $r -eq 0 ]; }; } "
        "&& mv %s %s || { rm -f %s; false; }"
        % (
            place,
            name,
            branch,
            part,
            git,
            git,
            git,
            place,
            git,
            branch,
            git,
            name,
            part,
            git,
            part,
            shlex.quote(os.path.join(work, name)),
            part,
        )
    )


# A preparation ahead (issue #497) brings in a library repository's two small files by one shell
# line `turn` hands over, and learns from LIBRARY_REACH whether the repository answered at all, so
# that a preparation made without the library says so in its one line. A file the repository lacks
# is no error (a library not built yet); a repository the session cannot read is.
LIBRARY_REACH = "library_reach.txt"
LIBRARY_REACHED = "reached"
LIBRARY_UNREACHABLE = "unreachable"


def library_small_fetch(folder, place):
    """The one shell line that brings the topic cards (`index` branch) and the confirmed rows (the
    default branch) of the library repository `place` into `folder`, then writes LIBRARY_REACH:
    LIBRARY_REACHED when the repository answered (by gh, else by git), else LIBRARY_UNREACHABLE.
    It always ends well: what came is in the folder. None for a library that is not a repository."""
    if not (place and LIBRARY_REPO_RE.match(place)):
        return None
    reach = shlex.quote(os.path.join(folder, LIBRARY_REACH))
    probe = (
        "{ gh api 'repos/%s' --silent >/dev/null 2>&1 || GIT_TERMINAL_PROMPT=0 git ls-remote -q "
        "https://github.com/%s HEAD >/dev/null 2>&1; }" % (place, place)
    )
    return "; ".join(
        [
            "( %s )" % library_fetch_file(folder, place, EVIDENCE_CARDS, "index"),
            "( %s )" % library_fetch_file(folder, place, EVIDENCE_CONFIRMED, "HEAD"),
            "if %s; then echo %s > %s; else echo %s > %s; fi"
            % (probe, LIBRARY_REACHED, reach, LIBRARY_UNREACHABLE, reach),
        ]
    )


def library_reach(folder):
    """What the last `library_small_fetch` line found (LIBRARY_REACHED, LIBRARY_UNREACHABLE), or
    None when it was not run in `folder`."""
    path = os.path.join(folder, LIBRARY_REACH)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        got = fh.read().strip()
    return got if got in (LIBRARY_REACHED, LIBRARY_UNREACHABLE) else None


def ladder_misses(work, indexes, claims, confirmed):
    """The keys of the claims the small files leave open ([] when the library is in the work
    folder, or the learner has none): no row that settles a claim (`confirmed` or `agreed`,
    ROW_SETTLES), cited or matched, came back for them, or, of several guidelines a claim cites,
    one is in none of the small files, which hold only a part of the library (issue #750)."""
    if any(index.source == "personal" for index in indexes):
        return []
    has_small = any(index.source == "cards" for index in indexes) or bool(confirmed.by_row)
    if not has_small and not learner_library(work):
        return []
    out = []
    for claim in claims:
        rows = [r for r in claim.get("cited") or [] if r.get("found")] + list(
            claim.get("rows") or []
        )
        searched = claim.get("searched") or []
        unseen = len(searched) > 1 and not all(s["in"] for s in searched)
        if unseen or not any(r.get("status") in ROW_SETTLES for r in rows):
            out.append(claim["key"])
    return out


def _tag_key(tag):
    return " ".join(re.sub(r"[^\w]+", " ", show_key(tag or "")).split())


def _tags(doc):
    """The tag keys a document answers to: its own, and those of the same file under another
    name (`also`)."""
    return {_tag_key(t) for t in [doc.get("tag")] + list(doc.get("also") or []) if t}


def _tagged(index, want):
    """The places in an index's header of the documents that answer to a tag key."""
    if not want:
        return set()
    return {n for n, doc in enumerate(index.header["documents"]) if want in _tags(doc)}


# NG and CG are NICE's own; the other series only where the tag names NICE ("ATS PH 2022" is
# pulmonary hypertension), and never a year
NICE_NUMBER_RE = re.compile(r"\b(ng|cg|ta|qs|ph|sg) ?(?!(?:19|20)\d\d\b)(\d{1,4})\b")


def _nice_number(tag):
    """The NICE number a tag names ("NICE NG239 2024": "ng239"); None for none, or for two."""
    key = _tag_key(tag)
    nice = "nice" in key.split()
    found = {a + n for a, n in NICE_NUMBER_RE.findall(key) if nice or a in ("ng", "cg")}
    return found.pop() if len(found) == 1 else None


def held_tag(indexes, tag):
    """The tag under which the indexes list the guideline a claim's line names as `tag` (issue
    #750), or None: the tag itself; else, for a line that writes no edition ("NICE NG239") or
    writes a NICE number in other words ("NG239 (B12 deficiency)"), the newest listed document
    of that name or number, never one older than the year the line gives (a document's year is
    its tag's, else its own `year`)."""
    want = _tag_key(tag)
    if not want:
        return None
    if any(_tagged(index, want) for index in indexes):
        return tag
    (name, year), number, best = _edition(tag), _nice_number(tag), None
    for index in indexes:
        for doc in index.header["documents"]:
            for listed in [doc.get("tag")] + list(doc.get("also") or []):
                theirs, edition = _edition(listed)
                same = (
                    number == _nice_number(listed)
                    if number
                    else bool(name) and not year and name == theirs
                )
                edition = edition or _year(doc)
                if same and edition >= year and (best is None or edition > best[0]):
                    best = (edition, listed)
    return best[1] if best else None


def _year(doc):
    return doc.get("year") if isinstance(doc.get("year"), int) else 0


TAG_BREAK_RE = re.compile(
    r"\s*(?:(;|\n)|(,)(?:\s*(?:and|&)\s)?|\sand\s|[/+&])\s*(?:the\s)?\s*", re.I
)
# words that say when or how an edition was revised, and name no guideline
REVISED_WORDS = frozenset(
    re.findall(
        r"\S+",
        """addendum a as at by date dated edition expedited focused full in interim last living
    major minor of on online partial published rapid reviewed revised revision since the update updated
    updates version amended amendment corrected january february march april may june july
    august september october november december jan feb mar apr jun jul aug sep sept oct nov
    dec""",
    )
)


def _revised(piece):
    """Whether a piece of a line only dates the guideline before it ("last updated 2027")."""
    words = _tag_key(piece).split()
    return all(w in REVISED_WORDS or re.match(r"\d+(?:st|nd|rd|th)?$", w) for w in words)


def _names_a_body(piece):
    """Whether a piece starts as a guideline's tag does: a body's initials ("ESC", "ESO-ESMINT")."""
    return len(re.findall(r"[A-Z]", piece.split(" ", 1)[0])) >= 2


def _split_tags(indexes, value):
    """The tags of one `--tag` value. It is cut only where two guidelines are surely named, for a
    tag may hold a comma, an "and" or a "/" itself, and a cut part without the year that dates
    it would let an older edition pass for the cited one: what is not cut is looked for whole."""

    def exact(text):
        return held_tag(indexes, text) == text

    if exact(value):
        return [value]
    pieces, breaks, at = [], [], 0  # [start, end] of each, and what stands before each
    before = ""
    for m in list(TAG_BREAK_RE.finditer(value)) + [None]:
        end = m.start() if m else len(value)
        if pieces and _revised(value[at:end]):
            pieces[-1][1] = end
        else:
            pieces.append([at, end])
            breaks.append(before)
        if m:
            at, before = m.end(), ";" if m.group(1) else "," if m.group(2) else "and"
    out, start, n = [], 0, 1
    while n <= len(pieces):
        first = pieces[start][0]
        runs = [k for k in range(n, len(pieces) + 1) if exact(value[first : pieces[k - 1][1]])]
        if runs:  # a listed tag that holds a comma or an "and" itself
            n = runs[-1]
        left = value[first : pieces[n - 1][1]]
        if n == len(pieces) or _two_tags(indexes, left, value, pieces[n:], breaks[n], exact):
            out.append(left)
            start = n
        n += 1
    return out


def _two_tags(indexes, left, value, rest, before, exact):
    """Whether the text before a break and the pieces after it name two guidelines."""
    right = value[rest[0][0] : rest[0][1]]
    dated = bool(_edition(left)[1] or _nice_number(left))
    if before == ";" or (
        _nice_number(right) and re.match(r"(?:nice|ng|cg)\b|(?:ng|cg)\d", right, re.I)
    ):
        return True
    if dated and _names_a_body(right):
        return True
    if before != ",":
        return False
    return bool(
        (exact(left) and _edition(right)[1] <= _edition(left)[1])
        or held_tag(indexes, right)
        or any(exact(value[rest[0][0] : end]) for _, end in rest)
        or (held_tag(indexes, left) and _names_a_body(right) and not _edition(right)[1])
    )


def claim_tags(indexes, given):
    """[(tag as given, the tag it is listed under or None)] of a claim's `--tag` values (issue
    #750), each once: a value or a list of them, each one tag or several (`_split_tags`)."""
    out = {}
    for value in [given] if isinstance(given, str) else given or []:
        for piece in _split_tags(indexes, value.strip()):
            if _tag_key(piece):
                out.setdefault(_tag_key(piece), (piece, held_tag(indexes, piece)))
    return list(out.values())


def window(text, rungs, size):
    """The part of a passage a claim is checked from: about `size` characters round the place
    where the most of its keywords stand together, cut at spaces, with … where it was cut."""
    if len(text) <= size:
        return text
    low = text.lower()
    spots = sorted((m.start(), w) for w, r in rungs for m in r.pattern.finditer(low))
    if not spots:
        return text[:size].rsplit(" ", 1)[0] + " …"
    lead = size // 6
    best, start = (0, 0, 0), 0
    for at, _ in spots:
        a = max(0, at - lead)
        inside = [w for s, w in spots if a <= s < a + size]
        # of two places with the same keywords, the one that words a recommendation
        score = (len(set(inside)), len(RECOMMENDS_RE.findall(low[a : a + size])), len(inside))
        if score > best:
            best, start = score, a
    end = min(len(text), start + size)
    start = max(0, end - size)
    cut = text[start:end]
    if start > 0:
        cut = "… " + cut.split(" ", 1)[-1]
    if end < len(text):
        cut = cut.rsplit(" ", 1)[0] + " …"
    return cut


LOCATOR_PAGE_RE = re.compile(r"p\. (\d+)(?: · |$)")


def locator_page(locator):
    """The page of a passage's locator ("p. N" or "p. N · heading"), or None."""
    m = LOCATOR_PAGE_RE.match(str(locator or ""))
    return int(m.group(1)) if m else None


def _pages_first(found, given):
    """(fresh, again): the passages of `found` whose page is not in `given` (nor given by an
    earlier one of them), then the rest, each in its order; `given` gains their pages (#586)."""
    fresh, again = [], []
    for f in found:
        page = (_tag_key(f[3].get("tag")), locator_page(f[4]))
        (again if page[1] is not None and page in given else fresh).append(f)
        given.add(page)
    return fresh, again


def match_claim(indexes, words, tag=None, top=EVIDENCE_TOP, confirmed=None, full=False, shown=()):
    """(rows, passages, need) for one claim, as `evidence-match` gives them (`search_claim`)."""
    return search_claim(indexes, words, tag, top, confirmed, full, shown)[:3]


def search_claim(indexes, words, tag=None, top=EVIDENCE_TOP, confirmed=None, full=False, shown=()):
    """(rows, passages, need, searched) for one claim. `tag` names the guidelines it cites, one
    or several (`claim_tags`), and each one an index lists is searched on its own, in the order
    given (issue #750): its rows (`match_rows`; None when no tagged document has any), up to
    `top` a guideline, then its passages (`match_passages`), as many, a page a row gives (or one
    in `shown`) giving its passages last. When no passage of a tagged document answers, the
    passages are those of any document. `searched`: per tag, how it was searched and how many
    of its rows and passages hold enough of the keywords (`tag_search`)."""
    named = claim_tags(indexes, tag)
    tags, seen = [], set()  # the listed tags, each document searched once
    for _, listed in named:
        places = {
            (n, d) for n, index in enumerate(indexes) for d in _tagged(index, _tag_key(listed))
        }
        if places and not places & seen:
            tags.append(listed)
        seen |= places
    rows = None
    for one in tags:
        found = match_rows(indexes, words, one, top, confirmed)
        if found is not None:
            rows = (rows or []) + found
    pages = set(shown) | {(_tag_key(r.get("tag")), r.get("page")) for r in rows or []}
    need, passages = min(2, len(_rungs(words))), []
    searched = [tag_search(indexes, words, given, listed) for given, listed in named]
    answering = [
        one for one in tags if any(s["passages"] for s in searched if s.get("as", s["tag"]) == one)
    ]
    for one in answering or [None]:
        passages += match_passages(indexes, words, one, top, full, pages)[0]
    return rows, passages, need, searched


def tag_search(indexes, words, given, listed):
    """How one tag of a claim was searched: {"tag" as given, "as" the tag it is listed under
    when written otherwise, "in" the sources of the indexes that hold its text (none: no index
    here could be searched for it), "rows" and "passages" the number of its rows and passages
    that hold enough of the keywords, and its "url" when an index lists it}."""
    out = {"tag": given}
    if listed and listed != given:
        out["as"] = listed
    want, rungs = _tag_key(listed), _rungs(words)
    held = []
    for index in indexes:
        docs = [index.header["documents"][n] for n in sorted(_tagged(index, want))]
        if any(doc.get("rows") or doc.get("passages") for doc in docs):
            held.append(index.source)
    out["in"] = held
    out["rows"] = len(_row_hits(indexes, rungs, want) or []) if held else 0
    out["passages"] = len(_passage_hits(indexes, rungs, want)[0]) if held else 0
    document = tagged_document(indexes, listed)
    if document and document["url"]:
        out["url"] = document["url"]
    return out


def _passage_hits(indexes, rungs, want=None):
    """([(at, index, order, document, locator, text, keywords held)], the keyword counts of each
    index) of the passages that hold enough of the keywords: with a tag key, every such passage
    of its documents (never cut to an index's best, issue #750), else of each index's
    CANDIDATES."""
    need, out, counts = min(2, len(rungs)), [], []
    for at, index in enumerate(indexes):
        documents = None if want is None else _tagged(index, want)
        rows, held_by = index.candidates(rungs, documents)
        counts.append(held_by)
        for n, document, locator, text in rows:
            low = text.lower()
            held = [w for w, r in rungs if r.where(low, "") == 0]
            if len(held) >= need:
                out.append((at, index, n, document, locator, text, held))
    return out, counts


def match_passages(indexes, words, tag=None, top=EVIDENCE_TOP, full=False, shown=()):
    """The passages for one claim's keywords: ([passage, …] best first, up to `top`, the number
    of keywords a passage must hold). A passage counts when it holds at least two of the
    keywords (the one keyword, when only one is given). Best first: the keywords held, each
    weighing more the rarer it is in its index (a word of every abbreviation list weighs
    little); then the learner's own library before the open index; then the newer document;
    then the order written. When the document of the guideline `tag` the claim cites answers,
    only it does, and all its passages are weighed (issue #750). A document (of one index) gives at most two
    passages, except the tagged document answering alone, whose further passages fill the
    places left (issue #586). A page already given (`shown`: (tag key, page) of the rows before
    the passages, or an earlier passage) gives a passage only after the pages not yet given;
    among those, a document's first two come before its further ones. Neither rule can put a
    page later than it stood. A passage's text is the window round
    its keywords (EVIDENCE_WINDOW characters), or with `full` the passage (up to
    EVIDENCE_PASSAGE)."""
    rungs = _rungs(words)
    need = min(2, len(rungs))
    want = _tag_key(tag)
    hits, counts = _passage_hits(indexes, rungs, want)
    alone = bool(hits)  # the tagged document answers: only it does
    if not alone:
        hits, counts = _passage_hits(indexes, rungs)
    total = sum(index.count for index in indexes)
    weight = {
        w: math.log(1 + (total + 1) / (sum(held_by.get(w, 0) for held_by in counts) + 1))
        for w, _ in rungs
    }
    found = []
    for at, index, n, document, locator, text, held in hits:
        doc = index.header["documents"][document]
        year = doc.get("year") if isinstance(doc.get("year"), int) else 0
        score = round(sum(weight[w] for w in held), 3)
        found.append(((-score, at, -year, n), index.source, document, doc, locator, text, held))
    found.sort(key=lambda x: x[0])
    taken, within, over = {}, [], []
    for f in found:
        place = (f[1], f[2])
        if taken.get(place, 0) < 2:  # a document gives two before any gives a third
            taken[place] = taken.get(place, 0) + 1
            within.append(f)
        elif alone:  # the tagged document is the only one that answers: it fills the rest
            over.append(f)
    given = set(shown)
    fresh, again = _pages_first(within, given)
    more, more_again = _pages_first(over, given)
    order = fresh + more + again + more_again  # a page not yet given before one that is
    out = []
    for _, source, _document, doc, locator, text, held in order:
        out.append(
            {
                "source": source,
                "tag": doc.get("tag"),
                "title": doc.get("title"),
                "year": doc.get("year"),
                "url": doc.get("url"),
                "locator": locator,
                "matched": held,
                "text": text[:EVIDENCE_PASSAGE] if full else window(text, rungs, EVIDENCE_WINDOW),
            }
        )
        if len(out) >= top:
            break
    return out, need


def match_rows(indexes, words, tag, top=EVIDENCE_TOP, confirmed=None):
    """The recommendation rows of the document a guideline `tag` stands for that hold a claim's
    keywords: (rows best first, up to `top`; or None when no index has rows of that document).
    A row counts when it holds at least two of the keywords (the one, when only one is given);
    best first: the keywords held, each weighing more the rarer it is among the document's
    rows; then the order written. A row is given whole (up to EVIDENCE_PASSAGE characters),
    with its `status` by the confirmations (`confirmed`, as `Confirmations` holds them)."""
    found = _row_hits(indexes, _rungs(words), _tag_key(tag))
    if found is None:
        return None
    confirmed = confirmed or Confirmations([])
    out = []
    for _, _, index, row, document, text, held in found[:top]:
        out.append(row_out(index, row, document, text, confirmed, tag))
        out[-1]["matched"] = held
        for k in ("context", "text", "expanded", "unexplained", "second_text"):  # wording last
            if k in out[-1]:
                out[-1][k] = out[-1].pop(k)
    return out


def _row_hits(indexes, rungs, want):
    """The rows of a tag key's documents that hold enough of the keywords, best first, as
    `match_rows` orders them; None when no index has rows of them."""
    if not want:
        return None
    need = min(2, len(rungs))
    asked, has_rows = [], False
    for index in indexes:
        documents = _tagged(index, want)
        if documents and index.row_count:
            has_rows = has_rows or any(index.header["documents"][n].get("rows") for n in documents)
            asked += [
                (index, row, document, text)
                for row, document, text in index.rows_of(documents, rungs)
            ]
    if not has_rows and not asked:
        return None
    held_by = [[w for w, r in rungs if r.where(text.lower(), "") == 0] for _, _, _, text in asked]
    total = len(asked)
    weight = {
        w: math.log(1 + (total + 1) / (sum(w in held for held in held_by) + 1)) for w, _ in rungs
    }
    found = []
    for n, ((index, row, document, text), held) in enumerate(zip(asked, held_by)):
        if len(held) >= need:
            found.append(
                (-round(sum(weight[w] for w in held), 3), n, index, row, document, text, held)
            )
    found.sort(key=lambda x: x[:2])
    return found


def _listed(value):
    """A list field of a row as a list of words: the readers give a list (library_format.py);
    a string, joined by LIST_SEP as a database column holds it, is split the same way."""
    if isinstance(value, str):
        value = [x for x in value.split(LIST_SEP) if x]
    return [str(x) for x in value or []]


def _row_extras(row, doc):
    """{context, expanded, unexplained} of a row, each only where set; none for a tester's
    export, whose rows are paraphrases (issue #275)."""
    if (doc or {}).get("wording") == "paraphrase" or row.get("wording") == "paraphrase":
        return {}
    out = {}
    if row.get("context"):
        out["context"] = str(row["context"])
    if row.get("expanded"):
        out["expanded"] = str(row["expanded"])[:EVIDENCE_PASSAGE]
    left = _listed(row.get("unexplained"))
    if left:
        out["unexplained"] = left
    kinds = _listed(row.get("disputed"))
    if kinds:  # issue #344: read the page before using the row
        out["disputed"] = kinds
    if row.get("second_text"):
        out["second_text"] = str(row["second_text"])[:EVIDENCE_PASSAGE]
    return out


def row_out(index, row, document, text, confirmed, tag):
    """A row as `evidence-match` gives it, with its `status` for a claim citing `tag`."""
    doc = index.header["documents"][document]
    status, date = confirmed.status(row, doc, tag or doc.get("tag"))
    out = {
        "source": index.source,
        "tag": doc.get("tag"),
        "year": doc.get("year"),
        "url": doc.get("url"),
        "row": row.get("id"),
        "page": row.get("page"),
        "number": row.get("number"),
        "section": row.get("section"),
        "strength": row.get("strength"),
        "level": row.get("level"),
    }
    if row.get("grade"):  # the marker as printed (issue #369)
        out["grade"] = str(row["grade"])
    out.update(read_by=row.get("source") or "rule", status=status, confirmed=status == "confirmed")
    if date:
        out["confirmed_on"] = date
    if doc.get("wording") == "paraphrase":  # a tester's export (issue #275): not the wording
        out["wording"] = "paraphrase"
    extra = _row_extras(row, doc)
    if "context" in extra:  # the table's sub-heading before the row's wording
        out["context"] = extra.pop("context")
    out["text"] = text[:EVIDENCE_PASSAGE]
    out.update(extra)  # then the wording written out, and what was left
    return out


def _word_set(text):
    return {w for w in re.findall(r"[^\W_]{4,}", fold_text(text))}


def cited_row(indexes, rid, words, tag, confirmed):
    """The row a claim cites by its id (rule 16: the author wrote from it), whether or not it
    holds the claim's keywords: as `row_out` gives it, with `tag_cited` (whether its document is a
    guideline the claim cites: `tag`, one or a list) and, unless it settles the claim
    (ROW_SETTLES), `passage`: the passage of its page that shares most of its words, to read it
    against (the part round the claim's keywords when it is long). {"row": id, "found": false}
    when no index holds it (a rebuilt library may have given the row another id)."""
    rungs, tags = _rungs(words), [tag] if isinstance(tag, str) else list(tag or [])
    for index in indexes:
        got = index.row_by_id(rid)
        if not got:
            continue
        row, document, text = got
        doc = index.header["documents"][document]
        own = [t for t in tags if _tag_key(t) in _tags(doc)]
        later = [
            t for t in tags if newer_edition(t, doc.get("tag"), _year(doc))
        ]  # the row is then stale
        out = row_out(index, row, document, text, confirmed, (own + later + tags + [None])[0])
        out["found"] = True
        if tags:
            out["tag_cited"] = bool(own)
        if out["status"] not in ROW_SETTLES:
            mine = _word_set(text)
            on_page = index.page_passages(document, row.get("page"))
            best = max(
                enumerate(on_page),
                key=lambda x: (len(mine & _word_set(x[1][1])), -x[0]),
                default=None,
            )
            if best:
                locator, passage = best[1]
                out["passage"] = {
                    "locator": locator,
                    "text": window(passage, rungs, EVIDENCE_PASSAGE),
                }
        return out
    return {"row": rid, "found": False}


def tagged_document(indexes, tag):
    """What the indexes know of the document a guideline tag stands for, whether or not they
    hold its text: {"title", "year", "url", "licence", "indexed"}, the one with text first;
    None for a tag no index lists. Its `url` is where the document is read (its DOI), which
    saves the checker a search."""
    want = _tag_key(tag)
    if not want:
        return None
    found = [
        (not doc.get("passages"), at, n, doc)
        for at, index in enumerate(indexes)
        for n, doc in enumerate(index.header["documents"])
        if want in _tags(doc) and (doc.get("url") or doc.get("passages"))
    ]
    if not found:
        return None
    doc = sorted(found, key=lambda x: x[:3])[0][3]
    return {
        "title": doc.get("title"),
        "year": doc.get("year"),
        "url": doc.get("url"),
        "licence": doc.get("licence"),
        "indexed": bool(doc.get("passages")),
    }


def _finds(values, flag):
    """[(key, words-or-tag)] from repeated `KEY=…` options, in the order given."""
    out = []
    for v in values or []:
        key, sep, rest = v.partition("=")
        if not sep or not key.strip() or not rest.strip():
            die("%s takes KEY=… (the claim's number, then its keywords or its tag)" % flag)
        out.append((key.strip(), rest.strip()))
    return out


# What a checker reads before it settles a claim from a row (issue #483): the steps for rows and
# rule 16 are files of their own, opened only when rows can come back (an index with rows, a row
# the author cites, a claim the small files leave to the library, a library still to be brought
# in): `evidence-match` then says so.
ROWS_READ = (
    "rows of the learner's library: read references/evidence_rows.md and "
    "references/standards_evidence.md (rule 16) before settling a claim from a row"
)


# A guideline an index holds in full whose text has none of a claim's keywords together (issue
# #750: a claim on a drug's schedule, a guideline that never names the drug) is not a guideline
# without an answer.
ASK_AGAIN = (
    "an index holds the text of these guidelines, but no passage or row of theirs holds two of the "
    "claim's keywords: before any web route, ask again under that tag with the guideline's own "
    "words for its part of the claim (the condition, the test, what it recommends; no drug name "
    "it may not use)"
)


def cmd_evidence_match(args):
    """Passages for claims' keywords from the evidence indexes in the work folder
    (references/evidence_library.md): the checker's first route."""
    indexes = round_evidence(args.work)
    finds = _finds(args.find, "--find")
    tags, cites = {}, {}
    for k, tag in _finds(args.tag, "--tag"):  # a claim may cite several guidelines (#750)
        tags.setdefault(k, []).append(tag)
    for k, ids in _finds(args.row, "--row"):
        cites.setdefault(k, []).extend(i for i in split_words(ids) if i)
    stray = sorted(set(tags) - {k for k, _ in finds})
    if stray:
        die("--tag names %s, which no --find does" % ", ".join(stray))
    stray = sorted(set(cites) - {k for k, _ in finds})
    if stray:
        die("--row names %s, which no --find does" % ", ".join(stray))
    listing = [
        {
            "source": index.source,
            "built": index.header.get("built"),
            "documents": len(index.header["documents"]),
            "passages": index.count,
            "form": index.form,
        }
        for index in indexes
    ]
    for said, index in zip(listing, indexes):
        if index.row_count:
            said["rows"] = index.row_count
    if not indexes:
        out = {
            "ok": True,
            "indexes": [],
            "claims": [],
            "open_index": EVIDENCE_URL,
            "note": "no evidence index in the work folder: check the claims by the "
            "routes of evidence_check.md §2 and checker_rules.md §2",
        }
        place = learner_library(args.work)
        if place:  # the learner keeps one: on a miss it is brought in (the ladder, issue #273)
            out["read"] = ROWS_READ
            out["library"] = "not brought in"
            out["then"] = (
                "the learner keeps a library: bring in its database (%s) and ask again"
                % (library_fetch(args.work, place))
            )
        print(json.dumps(out))
        return
    if not finds:
        die("evidence-match takes --find KEY='keyword; keyword' for each claim")
    top = max(1, min(args.top or EVIDENCE_TOP, 5))
    confirmed = Confirmations(round_confirmed(args.work))
    claims = []
    for key, text in finds:
        words = claim_words(text)
        if not words:
            die("--find %s has no keyword" % key)
        named = claim_tags(indexes, tags.get(key))
        cited = [  # the rows the author cites for it (rule 16): read by their id first
            cited_row(indexes, rid, words, [listed or given for given, listed in named], confirmed)
            for rid in dict.fromkeys(cites.get(key, ()))
        ]
        shown = {(_tag_key(r.get("tag")), r.get("page")) for r in cited}
        rows, passages, need, searched = search_claim(
            indexes, words, tags.get(key), top, confirmed, args.full, shown
        )
        claim = {"key": key, "need": need}
        if key in cites:
            claim["cited"] = cited
        if rows is not None:  # the tagged document has rows: those first, then the passages
            claim["rows"] = rows
        claim["found"] = passages
        if searched:
            claim["searched"] = searched
        documents = (tagged_document(indexes, listed) for _, listed in named)
        document = next((d for d in documents if d), None)
        if document:
            claim["document"] = document
        claims.append(claim)
    out = {"ok": True, "indexes": listing, "claims": claims}
    newer = [index.newer for index in indexes if index.newer]
    if newer:  # a library built by a newer builder: read for what this plugin knows
        out["say"] = newer[0]
    misses = ladder_misses(args.work, indexes, claims, confirmed)
    rows_held = any(index.row_count for index in indexes)
    if cites or rows_held or misses:  # a library without rows brings none back (#567)
        out["read"] = ROWS_READ
    if misses:
        out["library"] = "not brought in"
        out["misses"] = misses
        out["then"] = (
            "the small files leave these claims open: bring in the library's database (%s), "
            "then ask evidence-match again for them only (evidence_check.md §0)"
            % library_fetch(args.work, learner_library(args.work))
        )
    asked = [
        (c["key"], _tag_key(s.get("as", s["tag"])), s)
        for c in claims
        for s in c.get("searched") or []
    ]
    answered = {(key, tag) for key, tag, s in asked if s["rows"] or s["passages"]}
    silent = {  # by no `--find` of the claim, each once
        (key, tag): {"key": key, "tag": s["tag"]}
        for key, tag, s in asked
        if set(s["in"]) - {"cards"} and (key, tag) not in answered
    }
    if silent:
        out["ask_again"] = list(silent.values())
        out["ask_again_how"] = ASK_AGAIN
    print(json.dumps(out, ensure_ascii=False))


# ---------------------------------------------------------------- confirmed rows (issue #267)
#
# A row a checker has read against its page and found to say what its page says is confirmed:
# a later claim that cites it is settled by the row alone. The mark is a line of a small text
# file kept beside the library's index (EVIDENCE_CONFIRMED: {"row": its id, "sha": the hash of
# the document it was read in, "tag": that document's guideline tag, "date"}), never in the index
# or the database, so that a rebuild keeps it. A row's id holds its document's hash, so a
# confirmation holds only for the file it was read in: a document replaced under the same tag
# (a corrected file) gives its rows new ids, and a confirmation of a row of the same number in the
# file it replaced makes that row `stale`; so does a claim citing a newer edition of the guideline
# than the one confirmed. A stale or unconfirmed row is read against its page again, then
# confirmed (evidence_check.md §0).

EDITION_YEAR_RE = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")


def _edition(tag):
    """(the guideline a tag names without its year, the year or 0): "ESC AF 2024" → ("esc af",
    2024)."""
    key = _tag_key(tag)
    years = EDITION_YEAR_RE.findall(key)
    return " ".join(EDITION_YEAR_RE.sub(" ", key).split()), max(map(int, years), default=0)


def newer_edition(cited, tag, year=0):
    """Whether the tag a claim cites is a later edition of the guideline `tag` names: of the same
    name, whatever it says of its revision, or NICE number. `year`: its document's, for a tag
    without one."""
    (name, cites), (was, then) = _edition(cited), _edition(tag)
    name, was = (" ".join(w for w in x.split() if w not in REVISED_WORDS) for x in (name, was))
    number = _nice_number(cited)
    same = bool(name) and name == was or bool(number) and number == _nice_number(tag)
    return same and cites > (then or year) > 0


def read_confirmed(path):
    """The confirmations of a file, one per row id (the latest by date; library_format.py's
    `read_confirmed_file`); stops on a file that cannot be read."""
    try:
        return read_confirmed_file(path)
    except (OSError, UnicodeDecodeError) as e:
        die("%s could not be read: %s" % (path, e))


def write_confirmed(path, records):
    """The confirmations as the file holds them: one line each, by row id; written beside the
    file, then moved over it."""
    text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


# Is this row trusted, and why (issue #370, ADR 0030): decided here alone. A row's status is
# `confirmed` (a checker read it against its page: a line of confirmed.jsonl; or the build read it
# so, its `confirmed` field: a resolved dispute, a tester's export of a confirmed row), `agreed`
# (an agreed reading: its rule and model readings agreed at build, source AGREED_SOURCE, whatever
# an older build wrote in `confirmed`), `stale` (either of those for a claim citing a newer edition,
# or a confirmation of a file since replaced) or `unconfirmed`. The first two settle a claim at the
# first step of the ladder (ROW_SETTLES); which of them did is the claim's `Settled by:`.
ROW_STATUSES = ("confirmed", "agreed", "unconfirmed", "stale")
ROW_SETTLES = ("confirmed", "agreed")


def row_trust(row, doc, cited, confirmations):
    """(status, the date of the confirmation or None) of a row of the document `doc`, for a
    claim citing the tag `cited`, by the work folder's `confirmations` and the row's own fields."""
    rid = row.get("id")
    sha = doc.get("sha") or split_row_id(rid)[0]
    rec = confirmations.by_row.get(rid)
    if rec and rec["sha"] == sha:
        if newer_edition(cited, rec.get("tag"), _year(doc)):
            return "stale", rec.get("date")
        return "confirmed", rec.get("date")
    if row.get("source") == AGREED_SOURCE:
        mark = "agreed"
    elif row.get("confirmed"):
        mark = "confirmed"
    else:
        mark = None
    if mark:
        return ("stale" if newer_edition(cited, doc.get("tag"), _year(doc)) else mark), None
    tags = _tags(doc)
    older = [
        r
        for r in confirmations.by_key.get(split_row_id(rid)[1], [])
        if r["sha"] != sha and _tag_key(r.get("tag")) in tags
    ]
    if older:
        return "stale", max(str(r.get("date") or "") for r in older) or None
    return "unconfirmed", None


class Confirmations:
    """The confirmations of the work folder (confirmed.jsonl), asked for a row's status."""

    def __init__(self, records):
        self.by_row = {r["row"]: r for r in records}
        self.by_key = {}
        for r in records:
            self.by_key.setdefault(split_row_id(r["row"])[1], []).append(r)

    def status(self, row, doc, cited):
        """A row's (status, date): `row_trust`."""
        return row_trust(row, doc, cited, self)


def round_confirmed(work):
    """The confirmations in the work folder ([] when it has none)."""
    path = in_work(work, EVIDENCE_CONFIRMED)
    return read_confirmed(path) if path else []


def find_row(indexes, rid):
    """(index, document) of the row with id `rid`, or None when no index holds it."""
    for index in indexes:
        got = index.row_by_id(rid)
        if got:
            return index, index.header["documents"][got[1]]
    return None


def cmd_evidence_confirm(args):
    """Mark rows confirmed once a checker has read each against its page (`--row`), and merge
    another copy of the file into the work folder's (`--merge`): references/evidence_check.md §0,
    evidence_library.md."""
    work = args.work
    ids = list(dict.fromkeys(r.strip() for group in args.row or [] for r in group if r.strip()))
    merge = args.merge or []
    if not ids and not merge and not args.merge_papers:
        die(
            "evidence-confirm takes --row ID… (the rows read against their page), --merge FILE "
            "or --merge-papers FILE"
        )
    if not ids and not merge:  # the papers list alone (issue #277)
        print(json.dumps(dict({"ok": True}, **merge_papers_file(work, args.merge_papers))))
        return
    path = os.path.join(work, EVIDENCE_CONFIRMED)
    before = read_confirmed(path)
    records = {r["row"]: r for r in before}
    merged = 0
    for other in merge:
        if not os.path.isfile(other):
            die("--merge: file not found: %s" % other)
        for rec in read_confirmed(other):
            was = records.get(rec["row"])
            if was is None or str(rec.get("date") or "") > str(was.get("date") or ""):
                records[rec["row"]] = rec
                merged += 1
    if ids:
        indexes = round_evidence(work)
        today = today_from(args).isoformat()
        unknown = []
        for rid in ids:
            found = find_row(indexes, rid)
            if not found:
                unknown.append(rid)
                continue
            doc = found[1]
            records[rid] = {
                "row": rid,
                "sha": doc.get("sha") or split_row_id(rid)[0],
                "tag": doc.get("tag"),
                "date": today,
            }
        if unknown:
            die("no index in the work folder holds the row(s) %s" % ", ".join(unknown))
    after = [records[k] for k in sorted(records)]
    changed = after != before
    if changed:
        write_confirmed(path, after)
    out = {
        "ok": True,
        "confirmed": ids,
        "merged": merged,
        "records": len(after),
        "changed": changed,
        "file": path,
        "then": "put the file back beside the library's index after the check (evidence_library.md)"
        if changed
        else None,
    }
    if args.merge_papers:
        out["papers"] = merge_papers_file(work, args.merge_papers)
    print(json.dumps(out))


# ---------------------------------------------------------------- topic cards (issue #272)
#
# A topic card (issue #271: built by evidence_index.py library beside the library's index, a
# header line {"v", "kind": "topic_cards", "built"} and one line per card, {"subtopic", "point" (its
# place in the sub-topic, from 1), "decision" (the point's text), "tag", "rows": [the row's fields
# with "rank", "matched", "text"]}; the card's row is library_format.py's, read in either shape)
# holds, for one decision point and one guideline tag it cites, the rows its words ranked first.
# After the card pass (issue #310) a card marked `"chosen_by": "model"` holds only the rows a
# model read as governing the point, in its order, each with its one-line `paraphrase`; a card
# without the mark (and every card built before) is the rank's alone.
# A card whose tag a newer edition replaced (issue #548) holds that edition's rows and names it
# `edition`: it keeps the blueprint's tag, so it serves a point that cites either, the plan's
# point after the central records overlaid it (ADR 0011) as well as before.
# A rank by words finds candidates, not answers: in the first sample half the rows did not govern
# their point. So a card settles nothing by itself (rule 16, standards_evidence.md): the author
# writes from a row only when its text answers the point, and cites it by id on the verification
# list; the checker reads each cited row by its id (`evidence-match --row`), against its page
# unless it is confirmed, and judges whether it says what the claim says. `topic-cards` puts the
# cards of a plan's sub-topics, each row with its status, into the work folder for the author.


def read_cards(path):
    """(header, cards) of a topic cards file, gzip-compressed or plain, its rows in the plain
    row shape whichever version wrote them (library_format.py's `read_cards_file`); stops on
    one that is not."""
    try:
        header, cards = read_cards_file(path)
    except NotCardsFile:
        die("%s is not a topic cards file" % path)
    except (OSError, ValueError, EOFError, UnicodeDecodeError) as e:
        die("%s is not a readable topic cards file: %s" % (path, e))
    if header is None:
        die("%s is not a readable topic cards file: not found" % path)
    return header, cards


def _point_body(point):
    """A decision point without the tags it cites, as two texts of it are compared."""
    return " ".join(TAG_BRACKET_RE.sub("", point or "").casefold().split())


def card_point(card, points):
    """((its place among the points, from 1, and the plan's decision point a card was built for),
    None), or (None, why it is left out):
    `point_changed` when no point of the sub-topic has the card's words any more (the blueprint
    changed since the build), `tag_changed` when the point cites neither the card's guideline
    nor the edition whose rows it holds (`edition`, issue #548: a newer one is cited now, and
    an older edition settles nothing)."""
    body = _point_body(card.get("decision"))
    n = card.get("point")
    at = n - 1 if isinstance(n, int) and 0 < n <= len(points) else None
    if at is None or _point_body(points[at]) != body:
        at = next((i for i, p in enumerate(points) if _point_body(p) == body), None)
    if at is None:
        return None, "point_changed"
    cited = {_tag_key(t) for t in point_tags(points[at])}
    if not cited & {_tag_key(t) for t in (card.get("tag"), card.get("edition")) if t}:
        return None, "tag_changed"
    return (at + 1, points[at]), None


def card_rows_out(card, confirmed, counts):
    """A card's rows as the author reads them, each with its `status` (`row_trust`, as
    `evidence-match` has it)."""
    out = []
    for row in card["rows"]:
        rid = str(row.get("id") or "")
        if not rid:
            continue
        sha = split_row_id(rid)[0]
        status, date = confirmed.status(row, {"sha": sha, "tag": card.get("tag")}, card["tag"])
        counts[status] = counts.get(status, 0) + 1
        one = {"row": rid}
        one.update({k: row.get(k) for k in ("page", "number", "section", "strength", "level")})
        if row.get("grade"):  # the marker as printed (issue #369)
            one["grade"] = str(row["grade"])
        one.update(read_by=row.get("source") or "rule", status=status)
        if date:
            one["confirmed_on"] = date
        if row.get("wording") == "paraphrase":  # a tester's export (issue #275)
            one["wording"] = "paraphrase"
        extra = _row_extras(row, None)
        if "context" in extra:
            one["context"] = extra.pop("context")
        one["text"] = str(row.get("text") or "")[:EVIDENCE_PASSAGE]
        one.update(extra)
        if row.get("paraphrase") and row.get("wording") != "paraphrase":  # the card pass, #310
            one["paraphrase"] = str(row["paraphrase"])[:EVIDENCE_PASSAGE]
        out.append(one)
    return out


def _card_out(card, place, confirmed, counts):
    rows = card_rows_out(card, confirmed, counts)
    n, point = place
    out = {"point": n, "decision": point, "tag": card.get("tag")}
    new = card.get("edition")
    if new:  # the rows are a newer edition's (#548): the tag the point cites, and the edition
        cited = {_tag_key(t) for t in point_tags(point)}
        out["tag"] = new if _tag_key(new) in cited else card.get("tag")
        if _tag_key(new) != _tag_key(out["tag"]):
            out["edition"] = new
    out["chosen_by"] = "model" if card.get("chosen_by") == "model" else "words"
    out["rows"] = rows
    return out


def cmd_topic_cards(args):
    """The topic cards of a plan's sub-topics (and of any sub-topic asked with --subtopic), each
    row with its status, into the work folder's topic_cards.json for the author (rule 16,
    references/standards_evidence.md; issue #272). Prints counts only."""
    work = args.work
    out_path = os.path.join(work, TOPIC_CARDS_FILE)
    source = in_work(work, EVIDENCE_CARDS) or in_work(work, EVIDENCE_CARDS + ".gz")
    if not source:
        if os.path.isfile(out_path):  # the cards of another library or plan: not these
            os.remove(out_path)
        print(
            json.dumps(
                {
                    "ok": True,
                    "cards": 0,
                    "note": "no cards.jsonl in the work folder: the items are written as before "
                    "(evidence_library.md, topic cards)",
                }
            )
        )
        return
    header, cards = read_cards(source)
    by_sub = {}
    for card in cards:
        by_sub.setdefault(card.get("subtopic"), []).append(card)
    plan_path = args.plan or in_work(work, PLAN_FILE)
    if args.plan and not os.path.isfile(args.plan):
        die("--plan: file not found: %s" % args.plan)
    plan = load_json(plan_path) if plan_path else {}
    confirmed = Confirmations(round_confirmed(work))
    counts, left_out, items, planned = {}, {}, [], {}
    for n, item in enumerate(plan.get("items") or [], 1):
        sub = item.get("subtopic") if isinstance(item, dict) else None
        if not isinstance(sub, dict) or not sub.get("id"):
            continue
        planned[sub["id"]] = sub.get("points") or []
        got = []
        for card in by_sub.get(sub["id"], []):
            place, why = card_point(card, sub.get("points") or [])
            if why:
                left_out[why] = left_out.get(why, 0) + 1
                continue
            got.append(_card_out(card, place, confirmed, counts))
        if got:
            items.append(
                {
                    "item": n,
                    "slot": item.get("slot"),
                    "topic": item.get("topic"),
                    "subtopic": sub["id"],
                    "cards": got,
                }
            )
    asked = {}
    for sid in dict.fromkeys(s.strip() for s in args.subtopic or [] if s.strip()):
        got = []
        for card in by_sub.get(sid, []):
            place = (card.get("point"), card.get("decision"))  # as the cards were built
            if sid in planned:
                place, why = card_point(card, planned[sid])
                if why:
                    continue
            got.append(_card_out(card, place, confirmed, counts))
        asked[sid] = got
    if args.subtopic and os.path.isfile(out_path):  # sub-topics asked before stay
        try:
            before = load_json(out_path).get("subtopics") or {}
        except Exception:  # noqa: BLE001 - a broken file of ours is simply written again
            before = {}
        asked = dict(before, **asked)
    doc = {
        "v": 1,
        "kind": "topic_cards_for_plan",
        "built": header.get("built"),
        "how": "Rows matched to each decision point ahead of the round, by words "
        "(`chosen_by` words) or kept by a model from those as governing the point "
        "(`chosen_by` model, each row with the model's one-line `paraphrase`): candidates, "
        "not answers. Write from a row only when its own text answers the point you ask about, "
        "and cite it on the verification list; a row's status says whether a checker has read "
        "it against its page (rule 16, standards_evidence.md). Library text: paraphrase it. "
        "`expanded` is the row with its abbreviations written out (by the guideline's own legend "
        "or list, else by a model): read it for the meaning, and take `text` as the page's "
        "wording. `context` is the sub-heading of the table the row stands under: the row applies "
        "only within it. `unexplained` names abbreviations nobody could write out: do not guess "
        "them. `edition` names the newer edition of the cited guideline that the rows come from.",
        "items": items,
    }
    if asked:
        doc["subtopics"] = asked
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    n_cards = sum(len(i["cards"]) for i in items) + sum(len(c) for c in asked.values())
    said = {
        "ok": True,
        "file": out_path,
        "built": header.get("built"),
        "items": len(items),
        "cards": n_cards,
        "rows": sum(counts.values()),
        "status": counts,
        "left_out": left_out,
        "subtopics": {
            "asked": len(asked),
            "with_cards": sum(1 for c in asked.values() if c),
        },
    }
    if cards_version(header) > CARDS_VERSION:  # built by a newer builder: read for what it knows
        said["say"] = newer_line("topic cards", cards_version(header), CARDS_VERSION)
    print(json.dumps(said))


# ---------------------------------------------------------------- papers worth adding (issue #277)
#
# A claim the evidence check settled on the web from a paper (a trial, a meta-analysis, a review)
# names it on a `**Paper:**` line of its block (evidence_check.md §4; read by prepared.py's
# `paper_notes`). The close keeps them in a running list, EVIDENCE_PAPERS, kept beside the
# library's index like the confirmed rows: brought into the work folder before the close, merged
# with a fresh copy before it is put back (`evidence-confirm --merge-papers`). One JSON line a
# paper: {"paper": its key ("doi:<doi>", else "pmid:<pmid>"), "doi", "pmid", "kind", "journal",
# "year", "author", "acronym", "first_seen", "last_seen", "sessions" (the rounds that settled a
# claim from it), "count" (how many), "topics" (the blueprint sub-topics, else topics, of those
# claims), "contradicts" (the library rows it contradicts), "criteria" (the numbers of
# PAPER_CRITERIA it met), "cited_by" (criterion 3, the guidelines citing it: #278), "shown" (the
# month it was named at a close, YYYY-MM), "shown_in" (the round whose close named it, so that the
# close run again names it again) and "dismissed"}. It holds ids, names and dates only:
# never a paper's or a guideline's text.

PAPER_FIELDS = ("doi", "pmid", "kind", "journal", "year", "author", "acronym")
PAPER_LISTS = ("sessions", "topics", "contradicts", "criteria", "cited_by")


def paper_key(rec):
    """A paper's key in the list: its DOI (lower case), else its PubMed id; None without either."""
    if rec.get("doi"):
        return "doi:" + str(rec["doi"]).lower()
    if rec.get("pmid"):
        return "pmid:" + str(rec["pmid"])
    return None


def _paper_record(rec):
    """A list record in its one form, or None when it names no paper."""
    if not isinstance(rec, dict):
        return None
    out = {f: (str(rec[f]) if rec.get(f) not in (None, "") else None) for f in PAPER_FIELDS}
    if out["doi"]:
        out["doi"] = out["doi"].lower()
    key = paper_key(out)
    if not key:
        return None
    for f in PAPER_LISTS:
        vals = rec.get(f) if isinstance(rec.get(f), list) else []
        out[f] = sorted(set(v for v in vals if isinstance(v, (str, int)) and v != ""), key=str)
    out["criteria"] = sorted(int(c) for c in out["criteria"] if str(c).isdigit())
    out["first_seen"] = rec.get("first_seen") or None
    out["last_seen"] = rec.get("last_seen") or None
    out["shown"] = rec.get("shown") or None
    out["shown_in"] = (rec.get("shown_in") or None) if out["shown"] else None
    out["dismissed"] = bool(rec.get("dismissed"))
    out["count"] = len(out["sessions"]) or int(rec.get("count") or 0)
    out["paper"] = key
    return out


def _combine_papers(a, b):
    """Two records of one paper as one: the lists joined, the first and last seen widened, the
    earlier month shown, dismissed when either is, the details of the one seen later filling in."""
    newer, older = (
        (b, a) if str(b.get("last_seen") or "") >= str(a.get("last_seen") or "") else (a, b)
    )
    out = {f: newer.get(f) or older.get(f) for f in PAPER_FIELDS}
    for f in PAPER_LISTS:
        out[f] = sorted(set(a.get(f) or []) | set(b.get(f) or []), key=str)
    seen = [r.get("first_seen") for r in (a, b) if r.get("first_seen")]
    out["first_seen"] = min(seen) if seen else None
    seen = [r.get("last_seen") for r in (a, b) if r.get("last_seen")]
    out["last_seen"] = max(seen) if seen else None
    shown = sorted((r["shown"], r.get("shown_in") or "") for r in (a, b) if r.get("shown"))
    out["shown"] = shown[0][0] if shown else None
    out["shown_in"] = (shown[0][1] or None) if shown else None
    out["dismissed"] = bool(a.get("dismissed") or b.get("dismissed"))
    out["count"] = len(out["sessions"]) or max(a.get("count") or 0, b.get("count") or 0)
    out["paper"] = paper_key(out)
    return out


def merge_papers(*lists):
    """The records of several copies of the list as one list, a paper once (found by its DOI or
    its PubMed id, so a paper first noted by one and then by both is one), by key."""
    out = []
    for records in lists:
        for rec in records:
            rec = _paper_record(rec)
            if rec is None:
                continue
            same = [
                i
                for i, r in enumerate(out)
                if (rec["doi"] and r["doi"] == rec["doi"])
                or (rec["pmid"] and r["pmid"] == rec["pmid"])
            ]
            for i in reversed(same):
                rec = _combine_papers(out.pop(i), rec)
            out.append(rec)
    return sorted(out, key=lambda r: r["paper"])


def read_papers(path):
    """The records of a papers list ([] when the file is not there); lines that are not one are
    passed over."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as e:
        die("%s could not be read: %s" % (path, e))
    recs = []
    for line in lines:
        try:
            recs.append(json.loads(line))
        except ValueError:
            continue
    return merge_papers(recs)


def write_papers(path, records):
    """The list as the file holds it, one line a paper by key; written beside it, then moved."""
    write_confirmed(path, records)


def merge_papers_file(work, others):
    """`evidence-confirm --merge-papers`: other copies of the list into the work folder's."""
    path = os.path.join(work, EVIDENCE_PAPERS)
    before = read_papers(path)
    copies = []
    for other in others:
        if not os.path.isfile(other):
            die("--merge-papers: file not found: %s" % other)
        copies.append(read_papers(other))
    after = merge_papers(before, *copies)
    changed = after != before
    if changed:
        write_papers(path, after)
    return {
        "records": len(after),
        "changed": changed,
        "file": path,
        "then": "put the file back beside the library's index (evidence_library.md, Papers "
        "worth adding)",
    }


def _journal_key(name):
    t = re.sub(r"[^a-z0-9 ]+", " ", str(name or "").lower().replace("&", " and "))
    t = " ".join(t.split())
    return t[4:] if t.startswith("the ") else t


def leading_journal(journal, section):
    """The short name of `journal` when it is a leading journal for `section` (criterion 1:
    PAPER_JOURNALS, the four general ones or the section's own), else None."""
    key = _journal_key(journal)
    if not key:
        return None
    for names in PAPER_JOURNALS["*"] + PAPER_JOURNALS.get(section or "", ()):
        if key in {_journal_key(n) for n in names}:
            return names[0]
    return None


def paper_criteria(rec):
    """The criteria a record meets by what it holds: its noted 1 and 2 (kept as they were met),
    4 by its count; 3 is #278's."""
    met = set(c for c in rec.get("criteria") or [] if c in (1, 2, 3))
    if rec.get("contradicts"):
        met.add(2)
    if rec.get("cited_by"):
        met.add(3)
    if (rec.get("count") or 0) >= PAPER_ROUNDS_MIN:
        met.add(4)
    return sorted(met)


def paper_criterion(rec):
    """The one criterion a suggestion names: the first of PAPER_CRITERIA_ORDER it met."""
    met = paper_criteria(rec)
    for c in PAPER_CRITERIA_ORDER:
        if c in met:
            text = PAPER_CRITERIA[c]
            return c, text % PAPER_ROUNDS_MIN if "%d" in text else text
    return None, None


def _journal_short(journal):
    for names in [n for group in PAPER_JOURNALS.values() for n in group]:
        if _journal_key(journal) in {_journal_key(n) for n in names}:
            return names[0]
    return str(journal or "").replace(".", "").strip() or None


def paper_file_name(rec):
    """The file name to save a paper under (docs/personal-library.md): `<first author> <journal>
    <year> <acronym>.pdf`, the parts it has; without author and journal, its id."""
    parts = [
        rec.get("author"),
        _journal_short(rec.get("journal")),
        rec.get("year"),
        rec.get("acronym"),
    ]
    parts = [str(p) for p in parts if p]
    if not rec.get("author") and not rec.get("journal"):
        parts = [paper_key(rec).replace(":", " ").replace("/", "_")] + parts
    name = " ".join(re.sub(r'[\\/:*?"<>|]+', " ", " ".join(parts)).split())
    return name + ".pdf"


def paper_ref(rec):
    """A short reference: `<author> et al., <journal> <year> (<acronym>)`, the parts it has."""
    head = "%s et al." % rec["author"] if rec.get("author") else None
    where = " ".join(str(p) for p in (_journal_short(rec.get("journal")), rec.get("year")) if p)
    ref = ", ".join(p for p in (head, where) if p) or paper_key(rec)
    return ref + (" (%s)" % rec["acronym"] if rec.get("acronym") else "")


def paper_link(rec):
    if rec.get("doi"):
        return "https://doi.org/" + rec["doi"]
    return "https://pubmed.ncbi.nlm.nih.gov/%s/" % rec["pmid"]


def papers_to_show(records, month, noted=(), sid=None):
    """The papers a close names (each with a criterion, not shown before, not dismissed), the ones
    this round noted first, then the most rounds, the latest; at most PAPERS_PER_MONTH less those
    already named this calendar month. Marks them shown in `records` (by round `sid`); returns
    them, after those this round's close named already (the close run again names them again)."""
    again = sorted(
        (r for r in records if sid and r.get("shown") and r.get("shown_in") == sid),
        key=lambda r: r["paper"],
    )
    left = PAPERS_PER_MONTH - sum(1 for r in records if r.get("shown") == month)
    pool = [
        r for r in records if paper_criteria(r) and not r.get("shown") and not r.get("dismissed")
    ]
    pool.sort(key=lambda r: r["paper"])
    pool.sort(key=lambda r: str(r.get("last_seen") or ""), reverse=True)
    pool.sort(key=lambda r: (r["paper"] not in noted, -(r.get("count") or 0)))
    chosen = pool[: max(0, left)]
    for r in chosen:
        r["shown"], r["shown_in"] = month, sid
    return again + chosen


def papers_line(chosen):
    """The close's one line: "N papers worth adding: <ref> (<criterion>), <link>, save as
    `<file>`; …", or None with none."""
    if not chosen:
        return None
    parts = []
    for r in chosen:
        parts.append(
            "%s (%s), %s, save as `%s`"
            % (paper_ref(r), paper_criterion(r)[1], paper_link(r), paper_file_name(r))
        )
    return "%d %s worth adding: %s" % (
        len(chosen),
        "paper" if len(chosen) == 1 else "papers",
        "; ".join(parts),
    )
