# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Evidence beforehand (issue #243): passages for a claim's keywords, found in the evidence
indexes of the work folder before any source is looked for on the web."""

import gzip
import json
import math
import os
import re
import sqlite3

from .constants import (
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
from .utilities import die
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
    }
    return db, header


class Index:
    """One evidence index of the round: its source, its header, and its passages either in
    memory (`rows`, from JSON lines) or in a database (`db`)."""

    def __init__(self, source, header, rows=None, db=None):
        self.source, self.header, self.rows, self.db = source, header, rows, db
        self.low = [r[TEXT].lower() for r in rows] if rows is not None else None
        self.count = len(rows) if rows is not None else header.get("passages", 0)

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
    claims = []
    for key, text in finds:
        words = split_words(text)
        if not words:
            die("--find %s has no keyword" % key)
        passages, need = match_passages(indexes, words, tags.get(key), top, args.full)
        claim = {"key": key, "need": need, "found": passages}
        document = tagged_document(indexes, tags.get(key))
        if document:
            claim["document"] = document
        claims.append(claim)
    print(json.dumps({"ok": True, "indexes": listing, "claims": claims}, ensure_ascii=False))
