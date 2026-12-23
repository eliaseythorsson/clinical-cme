# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The index a search over the whole claims bank asks (issue #801, ADR 0042)."""

import array
import json
import os
import sqlite3
import sys

from .claims_bundle import bundle_header, bundle_lines
from .claims_format import claim_subtopic
from .guidelines import DEFAULT_BLUEPRINT_PATH, cached_json
from .library_format import FOLD_VERSION, FTS_TOKENIZE, fold_text
from .work import file_digest

# ---------------------------------------------------------------- the bank's index (issue #801)
#
# Built once from a fetched bundle, beside it (CLAIMS_INDEX_FILE), and asked by every search of the
# job: a bank of 150,000 claims is not read into memory for a few words. A SQLite database with a
# full-text index (FTS5) over folded text, as the evidence library's (library_format.py): per claim
# in use, what it says (its statement and fact label) and its place (its source's title, and the
# words the blueprint has for its point). The index only says which claims hold a phrase; the order
# is the search's own (claims_search.py). A claim's number is its rank by standing, tier, newest
# source and id, so that a tie between two claims is settled by their numbers.
#
# Whole or not there: it is written beside its place and moved there once the bundle's hash holds.
# Built anew when the bundle, the blueprint or this module's version is another. A Python whose
# SQLite has no FTS5 cannot build it: ValueError, and the round goes on without the search.

CLAIMS_INDEX_FILE = "bundle.db"
CLAIMS_INDEX_VERSION = 1
CLAIMS_INDEX_BATCH = 5000
SEARCH_STANDINGS = {"signed": 0, "corroborated": 1, "checked": 2, "contested": 3}
_ENTRY = "\ue000"  # parts one text from the next while a batch is folded; no text keeps one
_INDEX_TABLES = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value);
CREATE TABLE claim (n INTEGER PRIMARY KEY, id TEXT, doc TEXT);
CREATE TABLE tag (label TEXT, n INTEGER, PRIMARY KEY (label, n)) WITHOUT ROWID;
CREATE TABLE fact (key TEXT, n INTEGER, PRIMARY KEY (key, n)) WITHOUT ROWID;
CREATE TABLE reading (claim TEXT, doc TEXT);
"""


class NoFullText(ValueError):
    """This Python's SQLite cannot build a full-text index: fetching the bank again is no help."""


def _point_words(blueprint):
    """{point: its words in the blueprint}: the topic's and the sub-topic's names, and a numbered
    point's own text."""
    out = {}
    for domain in blueprint.values():
        if not isinstance(domain, dict):
            continue
        subtopics = domain.get("subtopics") or {}
        for topic, title in (domain.get("topics") or {}).items():
            for sid, sub in (subtopics.get(topic) or {topic: None}).items():
                sub = sub if isinstance(sub, dict) else {}
                head = "%s %s" % (title, sub.get("label") or "")
                out[sid] = head
                for n, text in enumerate(sub.get("points") or [], 1):
                    out["%s#%d" % (sid, n)] = "%s %s" % (head, text)
    return out


def claim_text(claim):
    """What a claim says, as the index holds it before folding."""
    return "%s \n %s" % (claim["statement"], claim.get("fact") or "")


def claim_fact_key(claim):
    """What two claims of one sub-topic share when they state one fact, or None."""
    fact = " ".join(str(claim.get("fact") or "").casefold().split())
    return "%s %s" % (claim_subtopic(claim["point"]), fact) if fact else None


def _source(claim):
    source = claim.get("source")
    return source if isinstance(source, dict) else {}


def _rank(claim):
    tier, year = claim.get("tier"), _source(claim).get("year")
    return (
        SEARCH_STANDINGS[claim["standing"]],
        tier if isinstance(tier, int) else 9,
        -(year if isinstance(year, int) else 0),
        claim["id"],
    )


def _usable(claim):
    return (
        isinstance(claim, dict)
        and all(isinstance(claim.get(k), str) for k in ("id", "statement", "point", "standing"))
        and claim["standing"] in SEARCH_STANDINGS
    )


def _index_key(header):
    return "%s %s %s %s" % (
        CLAIMS_INDEX_VERSION,
        FOLD_VERSION,
        header.get("sha256"),
        file_digest(DEFAULT_BLUEPRINT_PATH),
    )


def build_claims_index(bundle, path):
    """Build the index of the bundle at `bundle` into `path`; ValueError, with the reason, when the
    bundle is not whole or this Python cannot build one."""
    header, claims, readings = bundle_lines(bundle)
    ranked = []
    for i, line in enumerate(claims):
        c = json.loads(line)
        if _usable(c):
            ranked.append((_rank(c), i))
    ranked.sort()
    points = _point_words(cached_json(DEFAULT_BLUEPRINT_PATH))
    part = "%s.%d.part" % (path, os.getpid())
    if os.path.exists(part):
        os.remove(part)
    db = sqlite3.connect(part)
    try:
        db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + _INDEX_TABLES)
        try:
            db.execute(
                "CREATE VIRTUAL TABLE words USING fts5(says, place, content='', tokenize='%s')"
                % FTS_TOKENIZE
            )
        except sqlite3.OperationalError as e:
            raise NoFullText("this Python's SQLite has no full-text search (%s)" % e) from None
        sources, subs = {}, {}
        source_of, sub_of = array.array("i"), array.array("i")
        for at in range(0, len(ranked), CLAIMS_INDEX_BATCH):
            batch = [json.loads(claims[i]) for _, i in ranked[at : at + CLAIMS_INDEX_BATCH]]
            texts, rows, tags, facts = [], [], [], []
            for n, c in enumerate(batch, at):
                title, sub = str(_source(c).get("title") or ""), claim_subtopic(c["point"])
                source_of.append(sources.setdefault(title.casefold(), len(sources)))
                sub_of.append(subs.setdefault(sub, len(subs)))
                place = "%s \n %s" % (title, points.get(c["point"]) or points.get(sub) or "")
                texts += [claim_text(c), place]
                rows.append((n, c["id"], json.dumps(c, ensure_ascii=False)))
                labels = c.get("subjects")
                for label in labels if isinstance(labels, list) else []:
                    if isinstance(label, str):
                        tags.append((label, n))
                if claim_fact_key(c):
                    facts.append((claim_fact_key(c), n))
            joined = _ENTRY.join(t.replace(_ENTRY, " ") + "\n" for t in texts)
            folded = fold_text(joined).split(_ENTRY)
            db.executemany("INSERT INTO claim VALUES (?, ?, ?)", rows)
            db.executemany("INSERT OR IGNORE INTO tag VALUES (?, ?)", tags)
            db.executemany("INSERT INTO fact VALUES (?, ?)", facts)
            db.executemany(
                "INSERT INTO words (rowid, says, place) VALUES (?, ?, ?)",
                ((at + k, folded[2 * k], folded[2 * k + 1]) for k in range(len(batch))),
            )
        for line in readings:
            r = json.loads(line)
            if isinstance(r, dict) and isinstance(r.get("claim"), str):
                db.execute(
                    "INSERT INTO reading VALUES (?, ?)", (r["claim"], json.dumps(r, sort_keys=True))
                )
        db.execute("CREATE INDEX reading_claim ON reading (claim)")
        meta = {
            "key": _index_key(header),
            "header": json.dumps(header),
            "order": sys.byteorder,
            "sources": source_of.tobytes(),
            "subs": sub_of.tobytes(),
            "sub_names": json.dumps(list(subs)),
        }
        db.executemany("INSERT INTO meta VALUES (?, ?)", meta.items())
        db.commit()
        db.close()
        os.replace(part, path)
    except (sqlite3.Error, OSError) as e:
        raise ValueError("its index could not be built (%s)" % e) from None
    finally:
        db.close()
        if os.path.exists(part):
            os.remove(part)


class BankIndex:
    """The index of a bundle, opened; built first when it is not there or is another's."""

    def __init__(self, bundle, path=None):
        path = path or os.path.join(os.path.dirname(os.path.abspath(bundle)), CLAIMS_INDEX_FILE)
        self.header = bundle_header(bundle)
        self.db, meta = self._open(path)
        if meta.get("key") != _index_key(self.header) or meta.get("order") != sys.byteorder:
            self.close()
            build_claims_index(bundle, path)
            self.db, meta = self._open(path)
        self.source_of, self.sub_of = array.array("i"), array.array("i")
        try:
            self.source_of.frombytes(meta["sources"])
            self.sub_of.frombytes(meta["subs"])
            self.sub_names = json.loads(meta["sub_names"])
        except (KeyError, ValueError) as e:
            raise ValueError("its index cannot be read (%s)" % e) from None
        self.total = len(self.source_of)

    @staticmethod
    def _open(path):
        if not os.path.isfile(path):
            return None, {}
        db = sqlite3.connect(path)
        try:
            return db, dict(db.execute("SELECT key, value FROM meta"))
        except sqlite3.Error:
            db.close()
            return None, {}

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None

    def holding(self, column, phrases):
        """The claims whose `column` (`says` or `place`) holds one of `phrases` (folded words)."""
        out, phrases = set(), list(phrases)
        for at in range(0, len(phrases), 200):
            asked = " OR ".join('"%s"' % " ".join(p) for p in phrases[at : at + 200])
            sql = "SELECT rowid FROM words WHERE words MATCH ?"
            out.update(n for (n,) in self.db.execute(sql, ("%s : (%s)" % (column, asked),)))
        return out

    def tagged(self, labels):
        """The claims that carry one of `labels`."""
        out = set()
        for label in labels:
            out.update(n for (n,) in self.db.execute("SELECT n FROM tag WHERE label = ?", (label,)))
        return out

    def claim(self, n):
        (text,) = self.db.execute("SELECT doc FROM claim WHERE n = ?", (n,)).fetchone()
        return json.loads(text)

    def claims(self):
        """Every claim of the index, by its number."""
        return (json.loads(t) for (t,) in self.db.execute("SELECT doc FROM claim ORDER BY n"))

    def same_fact(self, claim):
        """The other claims that state the claim's fact in its sub-topic."""
        key = claim_fact_key(claim)
        sql = "SELECT n FROM fact WHERE key = ? ORDER BY n"
        found = [self.claim(n) for (n,) in self.db.execute(sql, (key,))] if key else []
        return [c for c in found if c["id"] != claim["id"]]

    def readings(self, cid):
        sql = "SELECT doc FROM reading WHERE claim = ? ORDER BY rowid"
        return [json.loads(t) for (t,) in self.db.execute(sql, (cid,))]
