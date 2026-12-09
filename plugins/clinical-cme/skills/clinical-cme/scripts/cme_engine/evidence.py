# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Evidence beforehand (issue #243): passages for a claim's keywords, found in the evidence
indexes of the work folder before any source is looked for on the web; and the rows a checker
has confirmed against their page (issue #267)."""

import gzip
import json
import math
import os
import re
import sqlite3

from .constants import (
    EVIDENCE_CONFIRMED,
    EVIDENCE_DB,
    EVIDENCE_DB_FOLD,
    EVIDENCE_FILES,
    EVIDENCE_PASSAGE,
    EVIDENCE_TOP,
    EVIDENCE_URL,
    EVIDENCE_WINDOW,
)
from .listen import SHORT_WORD, Rung, _plain, split_words
from .podcasts import show_key
from .utilities import die, today_from
from .work import in_work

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
# JSON lines, [document, locator, text, row] after the passages (row: {"id", "page", "number",
# "section", "strength", "level", "family", "source", "confirmed"}); in the database, the table
# `rows` with its full-text index `rows_fts`. A claim that cites a guideline tag gets the rows of
# that document that hold its keywords before any passage (`match_rows`). In a tester's export
# (evidence_export.py, issue #275) a document marked `"wording": "paraphrase"` has rows whose text
# is a paraphrase of the recommendation, and no passages: such a row comes with `wording`.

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
    except (OSError, ValueError, EOFError, IndexError) as e:
        die("%s is not a readable evidence index: %s" % (path, e))
    if (
        not isinstance(header, dict)
        or header.get("kind") != "evidence_index"
        or not isinstance(header.get("documents"), list)
    ):
        die("%s is not an evidence index" % path)
    return header, rows


def fold_text(text):
    """Text as an evidence database's full-text index holds it (evidence_index.py's
    `fold_text`, EVIDENCE_DB_FOLD): lower case, hyphens and slashes as spaces, British and
    American spelling alike."""
    t = re.sub(r"[-‐‑–—/]", " ", str(text or "").casefold())
    t = t.replace("sulph", "sulf")
    t = re.sub(r"ae|oe", "e", t)
    t = re.sub(r"is(?=[aei])", "iz", t)
    t = re.sub(r"our\b", "or", t)
    return re.sub(r"re\b", "er", t)


def _phrase(word):
    """A keyword as a full-text phrase: its folded words in order, the last one a prefix
    unless the keyword is short (as `Rung` reads a keyword); None for one without a letter or
    digit."""
    tokens = re.findall(r"[^\W_]+", fold_text(word))
    if not tokens:
        return None
    return '"%s"%s' % (" ".join(tokens), " *" if len(_plain(word)) > SHORT_WORD else "")


def open_db(work):
    """The library's database in the work folder as (connection, header), or None when there
    is none or it cannot be asked (a sqlite3 without FTS5, a file that is not one): the JSON
    lines are read then. A compressed database is unpacked beside itself once."""
    path = in_work(work, EVIDENCE_DB)
    packed = in_work(work, EVIDENCE_DB + ".gz")
    if not path and packed:
        path = os.path.join(work, EVIDENCE_DB)
        try:
            with gzip.open(packed, "rb") as f, open(path, "wb") as out:
                while True:
                    chunk = f.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
        except (OSError, EOFError) as e:
            die("%s could not be unpacked: %s" % (packed, e))
    if not path:
        return None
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
        return None
    header = {
        "kind": "evidence_index",
        "built": meta.get("built"),
        "source": meta.get("source") or "personal",
        "documents": documents,
        "passages": int(meta.get("passages") or 0),
        "rows": 0,
    }
    try:  # a database from before the rows (issue #266) has none
        db.execute("select rowid from rows_fts where rows_fts match ? limit 1", ('"a"',))
        header["rows"] = db.execute("select count(*) from rows").fetchone()[0]
    except sqlite3.Error:
        pass
    return db, header


class Index:
    """One evidence index of the round: its source, its header, and its passages either in
    memory (`rows`, from JSON lines) or in a database (`db`)."""

    def __init__(self, source, header, rows=None, db=None):
        self.source, self.header, self.db = source, header, db
        self.recs = None
        if rows is not None:  # the lines: passages, then the rows of a library's guidelines
            self.recs = [r for r in rows if len(r) > 3 and isinstance(r[3], dict)]
            rows = [r for r in rows if not (len(r) > 3 and isinstance(r[3], dict))]
        self.rows = rows
        self.low = [r[TEXT].lower() for r in rows] if rows is not None else None
        self.count = len(rows) if rows is not None else header.get("passages", 0)
        self.row_count = len(self.recs) if self.recs is not None else header.get("rows", 0)

    def rows_of(self, documents, rungs):
        """[(row, document, text)] of the given documents (their places in the header) that hold
        one of a claim's keywords, in the order written: from the lines, or by the database's
        full-text index of the rows."""
        if not documents or not self.row_count:
            return []
        if self.db is None:
            out = []
            for document, _, text, row in (r[:4] for r in self.recs):
                if document in documents and any(r.where(text.lower(), "") == 0 for _, r in rungs):
                    out.append((row, document, text))
            return out
        query = " OR ".join(ph for ph in (_phrase(w) for w, _ in rungs) if ph)
        if not query:
            return []
        found = self.db.execute(
            "select r.id, r.doc, r.page, r.number, r.section, r.text, r.strength, r.level, "
            "r.family, r.source, r.confirmed from rows_fts f join rows r on r.rowid = f.rowid "
            "where rows_fts match ? and r.doc in (%s) order by r.rowid"
            % ", ".join("?" * len(documents)),
            [query] + sorted(documents),
        ).fetchall()
        names = ("id", "doc", "page", "number", "section", "text", "strength", "level")
        names += ("family", "source", "confirmed")
        out = []
        for values in found:
            row = dict(zip(names, values))
            out.append((row, row.pop("doc"), row.pop("text")))
        return out

    def candidates(self, rungs):
        """([(order, document, locator, text)], {keyword: passages that hold it}) for a
        claim's keywords: every passage that holds one (JSON lines), or the database's best
        CANDIDATES by its full-text rank."""
        if self.db is None:
            out, held = [], {w: 0 for w, _ in rungs}
            for n, row in enumerate(self.rows):
                hit = False
                for w, r in rungs:
                    if r.where(self.low[n], "") == 0:
                        held[w] += 1
                        hit = True
                if hit:
                    out.append((n, row[DOCUMENT], row[LOCATOR], row[TEXT]))
            return out, held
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
        found = self.db.execute(
            "select p.id, p.doc, p.locator, p.text from passages_fts f join passages p "
            "on p.id = f.rowid where passages_fts match ? order by bm25(passages_fts) limit ?",
            (query, CANDIDATES),
        ).fetchall()
        return [(n, doc, locator, text) for n, doc, locator, text in found], held


def round_evidence(work):
    """The evidence indexes in the work folder, the learner's own library first: its database
    when there is one this Python can ask, else its JSON lines; then the open index."""
    out = []
    for source, name in EVIDENCE_FILES.items():
        opened = open_db(work) if source == "personal" else None
        if opened:
            out.append(Index(source, opened[1], db=opened[0]))
            continue
        path = in_work(work, name)
        if path:
            header, rows = read_evidence(path)
            out.append(Index(source, header, rows=rows))
    return out


def _tag_key(tag):
    return " ".join(re.sub(r"[^\w]+", " ", show_key(tag or "")).split())


def _tags(doc):
    """The tag keys a document answers to: its own, and those of the same file under another
    name (`also`)."""
    return {_tag_key(t) for t in [doc.get("tag")] + list(doc.get("also") or []) if t}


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


def match_passages(indexes, words, tag=None, top=EVIDENCE_TOP, full=False):
    """The passages for one claim's keywords: ([passage, …] best first, up to `top`, the number
    of keywords a passage must hold). A passage counts when it holds at least two of the
    keywords (the one keyword, when only one is given). Best first: the keywords held, each
    weighing more the rarer it is in its index (a word of every abbreviation list weighs
    little); then a document carrying the guideline `tag` the claim cites; then the learner's
    own library before the open index; then the newer document; then the order written. When
    the tagged document answers, only it does. Not two passages from one place: a document
    gives at most two. A passage's text is the window round its keywords (EVIDENCE_WINDOW
    characters), or with `full` the passage (up to EVIDENCE_PASSAGE)."""
    rungs = [(w, Rung([w])) for w in words]
    need = min(2, len(rungs))
    want = _tag_key(tag)
    asked = [index.candidates(rungs) for index in indexes]
    total = sum(index.count for index in indexes)
    weight = {
        w: math.log(1 + (total + 1) / (sum(held_by.get(w, 0) for _, held_by in asked) + 1))
        for w, _ in rungs
    }
    found = []
    for at, (index, (rows, _)) in enumerate(zip(indexes, asked)):
        docs = index.header["documents"]
        for n, document, locator, text in rows:
            low = text.lower()
            held = [w for w, r in rungs if r.where(low, "") == 0]
            if len(held) < need:
                continue
            doc = docs[document]
            tagged = bool(want) and want in _tags(doc)
            year = doc.get("year") if isinstance(doc.get("year"), int) else 0
            score = round(sum(weight[w] for w in held), 3)
            key = (-score, not tagged, at, -year, n)
            found.append((key, index.source, document, doc, locator, text, held, tagged))
    if any(f[7] for f in found):
        found = [f for f in found if f[7]]
    found.sort(key=lambda x: x[0])
    out, per_doc = [], {}
    for _, source, document, doc, locator, text, held, _tagged in found:
        key = (source, document)
        if per_doc.get(key, 0) >= 2:
            continue
        per_doc[key] = per_doc.get(key, 0) + 1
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
    want = _tag_key(tag)
    if not want:
        return None
    rungs = [(w, Rung([w])) for w in words]
    need = min(2, len(rungs))
    asked, has_rows = [], False
    for index in indexes:
        documents = {n for n, doc in enumerate(index.header["documents"]) if want in _tags(doc)}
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
    confirmed = confirmed or Confirmations([])
    out = []
    for _, _, index, row, document, text, held in found[:top]:
        doc = index.header["documents"][document]
        status, date = confirmed.status(row, doc, tag)
        out.append(
            {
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
                "read_by": row.get("source") or "rule",
                "status": status,
                "confirmed": status == "confirmed",
                "matched": held,
                "text": text[:EVIDENCE_PASSAGE],
            }
        )
        if date:
            out[-1]["confirmed_on"] = date
        if doc.get("wording") == "paraphrase":  # a tester's export (issue #275): not the wording
            out[-1]["wording"] = "paraphrase"
    return out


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


def cmd_evidence_match(args):
    """Passages for claims' keywords from the evidence indexes in the work folder
    (references/evidence_library.md): the checker's first route."""
    indexes = round_evidence(args.work)
    finds = _finds(args.find, "--find")
    tags = dict(_finds(args.tag, "--tag"))
    stray = sorted(set(tags) - {k for k, _ in finds})
    if stray:
        die("--tag names %s, which no --find does" % ", ".join(stray))
    listing = [
        {
            "source": index.source,
            "built": index.header.get("built"),
            "documents": len(index.header["documents"]),
            "passages": index.count,
            "form": "database" if index.db is not None else "lines",
        }
        for index in indexes
    ]
    for said, index in zip(listing, indexes):
        if index.row_count:
            said["rows"] = index.row_count
    if not indexes:
        print(
            json.dumps(
                {
                    "ok": True,
                    "indexes": [],
                    "claims": [],
                    "open_index": EVIDENCE_URL,
                    "note": "no evidence index in the work folder: check the claims by the "
                    "routes of evidence_check.md §2 and §3",
                }
            )
        )
        return
    if not finds:
        die("evidence-match takes --find KEY='keyword; keyword' for each claim")
    top = max(1, min(args.top or EVIDENCE_TOP, 5))
    confirmed = Confirmations(round_confirmed(args.work))
    claims = []
    for key, text in finds:
        words = split_words(text)
        if not words:
            die("--find %s has no keyword" % key)
        rows = match_rows(indexes, words, tags.get(key), top, confirmed)
        passages, need = match_passages(indexes, words, tags.get(key), top, args.full)
        claim = {"key": key, "need": need}
        if rows is not None:  # the tagged document has rows: those first, then the passages
            claim["rows"] = rows
        claim["found"] = passages
        document = tagged_document(indexes, tags.get(key))
        if document:
            claim["document"] = document
        claims.append(claim)
    print(json.dumps({"ok": True, "indexes": listing, "claims": claims}, ensure_ascii=False))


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
    return " ".join(EDITION_YEAR_RE.sub(" ", key).split()), int(years[-1]) if years else 0


def newer_edition(cited, tag):
    """Whether the tag a claim cites is a later edition of the guideline `tag` names."""
    (name, year), (was, then) = _edition(cited), _edition(tag)
    return bool(name) and name == was and year > then > 0


def _row_parts(rid):
    """(the document's hash, the row's key within it) of a row's id ("<sha>:<number>")."""
    sha, _, key = str(rid or "").partition(":")
    return sha, key


def read_confirmed(path):
    """The confirmations of a file, one per row id (the latest by date); lines that are not one
    are passed over. A file that is not there holds none."""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as e:
        die("%s could not be read: %s" % (path, e))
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


def write_confirmed(path, records):
    """The confirmations as the file holds them: one line each, by row id; written beside the
    file, then moved over it."""
    text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


class Confirmations:
    """The confirmations of the work folder, asked for a row's status."""

    def __init__(self, records):
        self.by_row = {r["row"]: r for r in records}
        self.by_key = {}
        for r in records:
            self.by_key.setdefault(_row_parts(r["row"])[1], []).append(r)

    def status(self, row, doc, cited):
        """(`confirmed`, `unconfirmed` or `stale`, the date of the confirmation or None) of a
        row of the document `doc`, for a claim citing the tag `cited`."""
        rid = row.get("id")
        sha = doc.get("sha") or _row_parts(rid)[0]
        rec = self.by_row.get(rid)
        if rec and rec["sha"] == sha:
            if newer_edition(cited, rec.get("tag")):
                return "stale", rec.get("date")
            return "confirmed", rec.get("date")
        tags = _tags(doc)
        older = [
            r
            for r in self.by_key.get(_row_parts(rid)[1], [])
            if r["sha"] != sha and _tag_key(r.get("tag")) in tags
        ]
        if older:
            return "stale", max(str(r.get("date") or "") for r in older) or None
        return ("confirmed" if row.get("confirmed") else "unconfirmed"), None


def round_confirmed(work):
    """The confirmations in the work folder ([] when it has none)."""
    path = in_work(work, EVIDENCE_CONFIRMED)
    return read_confirmed(path) if path else []


def find_row(indexes, rid):
    """(index, document) of the row with id `rid`, or None when no index holds it."""
    for index in indexes:
        if not index.row_count:
            continue
        if index.db is None:
            for line in index.recs:
                if line[3].get("id") == rid:
                    return index, index.header["documents"][line[0]]
            continue
        try:
            found = index.db.execute("select doc from rows where id = ?", (rid,)).fetchone()
        except sqlite3.Error:
            found = None
        if found:
            return index, index.header["documents"][found[0]]
    return None


def cmd_evidence_confirm(args):
    """Mark rows confirmed once a checker has read each against its page (`--row`), and merge
    another copy of the file into the work folder's (`--merge`): references/evidence_check.md §0,
    evidence_library.md."""
    work = args.work
    ids = list(dict.fromkeys(r.strip() for group in args.row or [] for r in group if r.strip()))
    merge = args.merge or []
    if not ids and not merge:
        die("evidence-confirm takes --row ID… (the rows read against their page) or --merge FILE")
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
                "sha": doc.get("sha") or _row_parts(rid)[0],
                "tag": doc.get("tag"),
                "date": today,
            }
        if unknown:
            die("no index in the work folder holds the row(s) %s" % ", ".join(unknown))
    after = [records[k] for k in sorted(records)]
    changed = after != before
    if changed:
        write_confirmed(path, after)
    print(
        json.dumps(
            {
                "ok": True,
                "confirmed": ids,
                "merged": merged,
                "records": len(after),
                "changed": changed,
                "file": path,
                "then": "put the file back beside the library's index after the check "
                "(evidence_library.md)"
                if changed
                else None,
            }
        )
    )
