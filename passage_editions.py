#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""When a point is read again (#517, #546, #549, #561): the successors on record that the pass
follows (`successors`, `newest_editions`), the points to write again after a lapse
(`due_again`), the bank's sources the library holds a newer edition of (`editions`), and the
points a pass left empty, which `select` leaves for a time (`held`, the bank's record of them).
A point short of a named source (#581) is taken again too (`uncovered`), and recorded with
the points left empty when its pass still leaves the source without a claim (`batch_short`).
The rest of the pass meets this through `Library.follow`, `Library.newest` and the command
line."""

import collections
import datetime
import glob
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools folder of a run is no package; a test loads this by path
    sys.path.append(HERE)

from passage_common import NEIGHBOUR, PASSAGE, cf, ei, named_sources  # noqa: E402

CHECKS_FILE = "guideline_checks.json"
REPO_CHECKS = os.path.join(
    "plugins", "clinical-cme", "skills", "clinical-cme", "templates", CHECKS_FILE
)
SUCCESSORS_FILE = "successors.json"  # at the bank's root: the editions the owner confirmed


def successors(bank=None, checks=None):
    """{tag key: successor tag}, the successors on record, from the two sources of the bank's
    `audit.py lapse` by its rule and its readers (the section below): the central checks' tags
    (`read_checks`; `checks`, else `guideline_checks.json` beside this file, else the
    repository's), and over them the owner's rows in the bank's `successors.json`
    (`successor_rows`). ValueError when `checks` names no file, or either file is refused (#569:
    a checks file the lapse refuses is refused here too, not read as an empty one)."""
    if checks and not os.path.isfile(checks):
        raise ValueError("no checks file %s" % checks)
    here = os.path.dirname(os.path.abspath(__file__))
    found = {}
    for path in (checks, os.path.join(here, CHECKS_FILE), os.path.join(here, REPO_CHECKS)):
        if path and os.path.isfile(path):
            found = {key: new for key, (_tag, new) in read_checks(path)[0].items()}
            break
    for tag, new in successor_rows(bank):
        found[_key(tag)] = new
    return found


def successor_rows(bank):
    """[(tag, successor)] of the owner's rows, the bank's `successors.json` ([] when there is
    no bank or no file), one a tag. ValueError for a file the bank's `audit.py lapse` refuses
    (`read_successors`), so that the pass never follows an edition the lapse of the same run did
    not apply (#561)."""
    path = os.path.join(bank, SUCCESSORS_FILE) if bank else None
    if not path or not os.path.isfile(path):
        return []
    return list(read_successors(path).values())


def _key(tag):
    """A tag folded as the bank compares a claim's title (claims_format's `_claim_title`): the
    one name the section below needs from the file that holds it."""
    return ei().tag_key(tag)


# The two readers of the successors on record (#561, #569) are held word for word in the bank's
# tools/audit.py, which `lapse` runs: change them here, then paste them there between its COPY
# lines; the bank's parity check compares the two (ADR 0049), and SHARED in
# tests/test_passage_editions.py says when they changed. Standard library, Python 3.8; `_key` is
# each file's own.
# ==== COPY to clinical-cme-claims tools/audit.py: begin ====
SUCCESSOR_KEYS = frozenset(("tag", "successor", "confirmed"))


def read_successors(path):
    """{tag key: (tag, successor)} of a successors file, the owner's rows. ValueError, naming
    the file, when it cannot be read or is not a list of {"tag", "successor"[, "confirmed":
    YYYY-MM-DD]} with non-empty tags, or a tag is its own successor or has two."""
    try:
        with open(path, encoding="utf-8") as fh:
            rows = json.load(fh)
    except (OSError, ValueError) as e:
        raise ValueError("cannot read %s: %s" % (path, type(e).__name__)) from e
    if not isinstance(rows, list):
        raise ValueError("%s is not a list" % path)
    found = {}
    for n, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not {"tag", "successor"} <= set(row) <= SUCCESSOR_KEYS:
            raise ValueError('%s: entry %d is not {"tag", "successor"[, "confirmed"]}' % (path, n))
        tag, new = row["tag"], row["successor"]
        if not all(isinstance(x, str) and x.strip() for x in (tag, new)):
            raise ValueError("%s: entry %d: tag and successor must be non-empty text" % (path, n))
        if "confirmed" in row:
            try:
                datetime.datetime.strptime(str(row["confirmed"]), "%Y-%m-%d")
            except ValueError:
                raise ValueError(
                    "%s: entry %d: confirmed: %r is not a date YYYY-MM-DD"
                    % (path, n, row["confirmed"])
                ) from None
        key, new_key = _key(tag), _key(new)
        if key == new_key:
            raise ValueError("%s: entry %d: a tag is its own successor" % (path, n))
        if key in found and _key(found[key][1]) != new_key:
            raise ValueError("%s: entry %d: %r has two successors" % (path, n, tag))
        found[key] = (tag, new)
    return found


def read_checks(path):
    """({tag key: (tag, successor)}, [tags superseded but not taken]) of clinical-cme's
    `guideline_checks.json`. Only a record's edition answer votes: one whose `why` is "edition",
    or has none (filed before #502). A record superseded by a region's guideline (`why: region`),
    or by a set's own line that may be one (`why: set`), replaces the tag in that set alone and
    is left out of the vote (#583). A tag is taken when it has a vote and every vote says
    `superseded` and names a successor that is not blank, the same one by `_key` (#663): a new
    edition is one everywhere. The successor is the first vote's; a tag that is its own successor
    is not taken. A tag that a record says `superseded` and that is not taken is listed, for the
    owner, as is one whose votes name different successors. ValueError, naming the file, when it
    cannot be read or is not that file: an object whose `sets` is an object of sets, each with a
    list `records` of objects with a non-empty `tag`."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as e:
        raise ValueError("cannot read %s: %s" % (path, type(e).__name__)) from e
    sets = data.get("sets") if isinstance(data, dict) else None
    if not isinstance(sets, dict):
        raise ValueError('%s has no "sets" object' % path)
    seen = {}
    for name, group in sets.items():
        records = group.get("records") if isinstance(group, dict) else None
        if not isinstance(records, list):
            raise ValueError('%s: set %r has no "records" list' % (path, name))
        for n, r in enumerate(records, 1):
            tag = r.get("tag") if isinstance(r, dict) else None
            if not isinstance(tag, str) or not tag.strip():
                raise ValueError("%s: set %r, record %d has no tag" % (path, name, n))
            new = r.get("superseded_by")
            over = r.get("status") == "superseded" and isinstance(new, str) and bool(new.strip())
            votes = r.get("why") in (None, "edition")
            seen.setdefault(_key(tag), []).append((tag, new if over else None, votes))
    found, one_set_only = {}, []
    for key, rows in seen.items():
        votes = [new for _tag, new, vote in rows if vote]
        agreed = votes and all(votes) and len({_key(new) for new in votes}) == 1
        if agreed and _key(votes[0]) != key:
            found[key] = (rows[0][0], votes[0])
        elif any(new for _tag, new, _vote in rows) and not agreed:
            one_set_only.append(rows[0][0])
    return found, sorted(one_set_only)


# ==== COPY to clinical-cme-claims tools/audit.py: end ====


def due_again(lib, bank):
    """The points to write again (#546): each holds a lapsed claim of a guideline whose newest
    edition the library holds, and no passage claim (`pas-`) from that edition yet. The lapsed
    claim may be the row pass's (`lib-`), which no task writes any more: the passage pass is
    what writes its point again. A point the new edition gave no claim comes back each time:
    the report names it (`no_claims_file`)."""
    title = lambda c: ei().tag_key((c.get("source") or {}).get("title"))  # noqa: E731 - a key
    have = collections.defaultdict(set)
    for c in bank:
        if str(c.get("id", "")).startswith(PASSAGE):
            have[c.get("point")].add(title(c))
    out = set()
    for c in bank:
        old = (c.get("source") or {}).get("title") if c.get("standing") == "lapsed" else None
        doc = lib.doc_of(old) if old and lib.newest(old) else None
        if doc is not None:
            names = [lib.docs[doc].get("tag")] + list(lib.docs[doc].get("also") or [])
            if not have[c.get("point")] & {ei().tag_key(t) for t in names if t}:
                out.add(c.get("point"))
    return out


def newest_editions(found):
    """{tag key: the newest tag down the chain of the successors on record} (`found`: {tag key:
    successor tag}, `successors`): a replaced tag answers with the newest edition's document."""
    replaced = {}
    for key in found:
        new, seen = found[key], {key}
        while ei().tag_key(new) in found and ei().tag_key(new) not in seen:
            seen.add(ei().tag_key(new))
            new = found[ei().tag_key(new)]
        if ei().tag_key(new) not in seen:  # a chain that loops back replaces nothing
            replaced[key] = new
    return replaced


# ---------------------------------------------------------------- newer editions (#517)

YEAR_RE = re.compile(r"\b(?:19|20)\d\d\b")
EDITION_WORDS = frozenset(("update", "updated", "focused", "expedited", "and"))


def tag_family(tag):
    """(family, year) of a guideline tag: the tag folded as the bank compares titles, without
    its years and the words an update adds; the latest year in it, or None."""
    years = [int(y) for y in YEAR_RE.findall(str(tag or ""))]
    words = ei().tag_key(YEAR_RE.sub(" ", str(tag or ""))).split()
    family = " ".join(w for w in words if w not in EDITION_WORDS)
    return family, (max(years) if years else None)


def library_tags(db_path):
    """The tags of the library's documents, from its database alone (no passage is read)."""
    db = sqlite3.connect(db_path)
    try:
        docs = [json.loads(j) for (j,) in db.execute("select json from documents")]
    finally:
        db.close()
    # an article is no edition of a guideline (#797)
    tier = ei().lf.LIBRARY_TYPES
    return sorted({d["tag"] for d in docs if d.get("tag") and tier.get(d.get("type"), 1) == 1})


def editions(tags, claims, recorded=()):
    """{"to_confirm": [...], "not_in_library": [...]}: the bank's sources with claims that lapse
    with an edition, set against the library's tags. `recorded` holds the tags that already
    have a successor on record. Tags and counts only."""
    key = ei().tag_key  # the fold of claims_format's _claim_title, which the lapse compares by
    held = {key(t) for t in tags}
    families = collections.defaultdict(list)
    for t in tags:
        family, year = tag_family(t)
        if year:
            families[family].append((year, t))
    done = {key(t) for t in recorded}
    live, name = collections.Counter(), {}
    for c in claims:
        source = c.get("source")
        title = source.get("title") if isinstance(source, dict) else source
        if (
            title
            and cf().CLAIM_LAPSES.get(c.get("kind")) == "edition"
            and c.get("standing") not in ("withdrawn", "lapsed")
        ):
            live[key(title)] += 1
            name.setdefault(key(title), str(title))
    to_confirm, gone = [], []
    for k in sorted(live):
        if k in done:
            continue
        family, year = tag_family(name[k])
        # a tag with no year can only be told from its family's dated tag once it is gone
        later = [(y, t) for y, t in families[family] if key(t) != k and y > (year or 0)]
        if later and (year or k not in held):
            to_confirm.append(
                {"tag": name[k], "successor": max(later)[1], "claims": live[k], "held": k in held}
            )
        elif k not in held:
            gone.append({"tag": name[k], "claims": live[k]})
    return {"to_confirm": to_confirm, "not_in_library": gone}


# ---------------------------------------------------------------- points left empty (#549)
#
# A point whose reader finished and wrote no claim of its own (the pages hold nothing for the
# decision, every fact was already in the bank, or the source carries the statement over without
# reasons) has no passage claim, so `select` would take it again every week and get nothing
# back: about 21,500 reader tokens a time (#454: the full batch of 2026-12-15, 1,287,294 tokens
# for 60 points). The passage PR records it in the bank, ids, tags and hashes only, one file a
# sub-topic beside its claims: empty/<DOMAIN>/<sub-topic>.jsonl, a line a point,
# {"point", "date", "tries", "sources": {named tag: the hash of the library's file for it, or
# null}}. `select` leaves such a point for HOLD_WEEKS, or until a document of its sources
# changes: a file replaced (another hash), a source the library lacked now held, a new edition
# on record (the tag reads another file), or a decision that names other sources. Not the
# gathered pages: they also move with the word cap, the gather's rules and the bank's claims,
# none of which gives the reader new text. A point left empty a second time goes on the
# owner's list in the report (`report`'s `empty_again`).

EMPTY_FOLDER = "empty"
EMPTY_FIELDS = ("point", "date", "tries", "sources")
HOLD_WEEKS = 8


def empty_path(point):
    """The record's file of a point's sub-topic: empty/RHEUM/RHEUM-01b.jsonl for RHEUM-01b#2."""
    sid = point.split("#", 1)[0]
    return "%s/%s/%s.jsonl" % (EMPTY_FOLDER, sid.split("-", 1)[0], sid)


def empty_record(bank):
    """{point: entry} of the bank's record of points left empty ({} without a bank or one)."""
    out = {}
    if not bank:
        return out  # never the working folder's
    for path in sorted(glob.glob(os.path.join(bank, EMPTY_FOLDER, "*", "*.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            for n, line in enumerate(fh, 1):
                try:
                    e = json.loads(line) if line.strip() else None
                except ValueError:
                    raise ValueError("%s: line %d is not JSON" % (path, n)) from None
                if isinstance(e, dict) and isinstance(e.get("point"), str):
                    out[e["point"]] = e
    return out


def fingerprint(lib, decision):
    """{tag the decision names: the hash of the file the library reads for it (the newest
    edition's on record), or None when it holds none}, in the decision's order."""
    out = {}
    for tag in named_sources(decision):
        doc = lib.doc_of(tag)
        out[tag] = lib.docs[doc].get("sha") if doc is not None else None
    return out


DAY_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def run_day(value):
    """A day as the record and the bank's check write it, YYYY-MM-DD and nothing else (#575's
    review: `date.fromisoformat` reads `20310302` on Python 3.11+ and not on 3.8). ValueError
    otherwise; argparse reports it and exits 2."""
    text = str(value)
    if not DAY_RE.match(text):
        raise ValueError("%r is not a day YYYY-MM-DD" % text)
    return datetime.datetime.strptime(text, "%Y-%m-%d").date()


def _age(today, entry):
    """Days from an entry's date to `today` (a date), or None when the entry's date is no day."""
    try:
        return (today - run_day(entry.get("date"))).days
    except ValueError:
        return None  # an entry the bank's check refuses holds nothing back


def held(lib, decisions, record, today):
    """The points of `decisions` ({point: decision line}) that `select` leaves: the record holds
    them, from `today` or less than HOLD_WEEKS before it, with the same sources' files as now.
    An entry dated after `today` holds nothing (`dated_after` names it): it would hold its point
    with nothing to stop it."""
    today = run_day(today) if not isinstance(today, datetime.date) else today
    out = set()
    for point, decision in decisions.items():
        e = record.get(point)
        age = _age(today, e) if e else None
        if age is None or not 0 <= age < HOLD_WEEKS * 7:
            continue
        if e.get("sources") == fingerprint(lib, decision):
            out.add(point)
    return out


def dated_after(decisions, record, today):
    """The points of `decisions` whose entry in the record is dated after `today`."""
    today = run_day(today) if not isinstance(today, datetime.date) else today
    return sorted(p for p in decisions if p in record and (_age(today, record[p]) or 0) < 0)


def finished(folder, point):
    """True when the reader finished the point: its log has its start and end lines."""
    log = os.path.join(folder, "log", point + ".txt")
    if not os.path.isfile(log):
        return False
    with open(log, encoding="utf-8", errors="replace") as fh:
        return len([x for x in fh.read().splitlines() if x.strip()]) >= 2


def batch_own(folder, point):
    """The claims of the point's own pass in its file of the batch (not those for a neighbour,
    `nbr-`), each with the point's id."""
    path = os.path.join(folder, "out", point + ".jsonl")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as fh:
        found = [json.loads(x) for x in fh if x.strip()]
    return [dict(c, point=point) for c in found if not str(c.get("id", "")).startswith(NEIGHBOUR)]


def batch_empty(folder, meta):
    """The points of a batch a reader finished (its log has its start and end lines) with no
    claim of their own in its file (a claim for a neighbour, `nbr-`, is not the point's own). A
    point the reader did not finish, or never had, is not empty: it was not read."""
    return [p for p in sorted(meta) if finished(folder, p) and not batch_own(folder, p)]


# ---------------------------------------------------------------- a named source left unread (#581)
#
# `select` takes a point with no passage claim; once it holds one, it is out of the pool. A
# point whose pass drew claims from one named source and none from another, or whose only
# `pas-` claim was added by hand from one source (bank#56), was never taken again for the
# other, and nothing else tracked the source left unread. Such a point is now taken again
# (`select`), its input names the source (`gather`), and a pass that still leaves the source
# without a claim is recorded with the points left empty (`report`'s `short`, `empty`), so it
# is held for eight weeks, as they are, and not taken every week for nothing.


def _title(claim):
    source = claim.get("source")
    return source.get("title") if isinstance(source, dict) else source


def own_titles(point, claims):
    """The folded source titles of the point's live claims of its own pass (`pas-`: not the
    row pass's `lib-`, nor one written from a neighbour's pages, `nbr-`; not withdrawn or
    lapsed)."""
    return {
        ei().tag_key(_title(c))
        for c in claims
        if c.get("point") == point
        and str(c.get("id", "")).startswith(PASSAGE)
        and c.get("standing") not in ("withdrawn", "lapsed")
        and _title(c)
    }


def library_names(lib, tags):
    """{named tag: the tags of the library's document for it (its tag and `also`)}, for the
    tags the library holds (the newest edition's on record), one tag a document."""
    out, seen = {}, set()
    for tag in tags:
        doc = lib.doc_of(tag)
        if doc is not None and doc not in seen:
            seen.add(doc)
            d = lib.docs[doc]
            out[tag] = [t for t in [d.get("tag")] + list(d.get("also") or []) if t]
    return out


def short_of(point, names, claims):
    """The tags of `names` ({named tag: its document's tags}) that gave the point no live claim
    of its own pass among `claims`."""
    have = own_titles(point, claims)
    return [t for t, ns in names.items() if not have & {ei().tag_key(n) for n in ns}]


def uncovered(lib, point, tags, claims):
    """The named tags (`tags`) whose document the library holds and that gave the point no live
    claim of its own pass (`short_of`). A tag the library lacks is the gaps report's."""
    return short_of(point, library_names(lib, tags), claims)


def batch_short(folder, meta, claims, names=None):
    """{point: [tags]} of the batch's points a reader finished with claims of its own, short of
    a named source the library holds: no live claim of the point's own pass from it, in the
    batch (`folder`) or in `claims` (the bank's). `names` ({point: {tag: its document's
    tags}}, `library_names`) defaults to the sources `meta` gathered."""
    out = {}
    for point in sorted(meta):
        mine = batch_own(folder, point)
        if not mine or not finished(folder, point):
            continue
        if names is not None:
            got = names.get(point) or {}
        else:
            got = {
                d.get("named") or d.get("tag"): d.get("names") or [d.get("tag"), d.get("named")]
                for d in meta[point].get("docs") or []
            }
        tags = short_of(point, got, list(claims) + mine)
        if tags:
            out[point] = tags
    return out


def _point_key(point):
    sid, _, n = point.partition("#")
    return (sid, int(n) if n.isdigit() else 0, point)


def update_record(record, empty, done, prints, today):
    """(the new record, {"recorded", "again", "removed"}): each point of `empty` recorded with
    `today`, its sources' files (`prints`: {point: fingerprint}) and one more try; each point of
    `done` (it has a claim of its own now) taken out; the rest as it was."""
    new = dict(record)
    removed = sorted((p for p in new if p in done), key=_point_key)
    for p in removed:
        del new[p]
    for p in empty:
        tries = record[p].get("tries", 0) if p in record else 0
        new[p] = {"point": p, "date": str(today), "tries": tries + 1, "sources": prints[p]}
    said = {
        "recorded": sorted(empty, key=_point_key),
        "again": sorted((p for p in empty if new[p]["tries"] >= 2), key=_point_key),
        "removed": removed,
    }
    return new, said


def write_record(root, record, points):
    """Writes the record's files of the sub-topics of `points` under `root` (a clone of the
    bank), a line an entry in the points' order, fields in EMPTY_FIELDS' order; a file left with
    no entry is removed. Returns the files' paths, relative to `root`."""
    files = sorted({empty_path(p) for p in points})
    for rel in files:
        path = os.path.join(root, *rel.split("/"))
        mine = sorted((p for p in record if empty_path(p) == rel), key=_point_key)
        if not mine:
            if os.path.isfile(path):
                os.remove(path)
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            for p in mine:
                e = record[p]
                fh.write(json.dumps({k: e[k] for k in EMPTY_FIELDS}, ensure_ascii=False) + "\n")
    return files
