#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The central guideline checks' records and what is due (#91, #502, #503, #613): the records
file's problems, the tags due for their edition and for their region, and the summary per set.
`maintain.py central-checks` runs the job (docs/maintaining-guidelines.md); the lists, the seal
and the filing are in central_lists.py, central_seal.py and central_filing.py beside this."""

import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools are no package; a test loads maintain.py by path
    sys.path.append(HERE)

from maintain_engine import cme  # noqa: E402

CENTRAL_FILE_RE = re.compile(r"^([a-z0-9-]+)_(checks|results)_(\d+)\.md$")
# Two questions, asked apart (#502). Whether a cited document has a newer edition is one answer for
# every set: it is asked once a tag (`editions_checks_<n>.md`) and its line filed into every set that
# cites the tag. Whether another guideline suits a set's region better (rule 2.1) is that set's own:
# it is asked on lists of its own (`region-<set>_checks_<n>.md`), filed into that set alone, and kept
# in the record's `region_*` fields beside the edition's. A tag lapses claims only when every set
# holding it says `superseded` (the bank's `audit.py lapse`, passage_claims.successors, #517): a
# regional answer never completes that (EVERY_SET_BY_REGION), so a line that would is held for the
# owner and a file holding one cannot ship. A record without `region_checked` was checked before
# #502, when one line answered both questions: its region was asked on its `last_checked`.
EDITIONS = "editions"  # the file prefix of the edition lists
REGION_PREFIX = "region-"  # region-<set slug>_checks_<n>.md
REGION_DAYS = 365  # the region is asked again after this, or when it never was

REGION_STATUSES = ("current", "superseded", "uncertain")

# A superseded record's `why`: a new edition, the region's guideline, or "set": a line that asked
# both questions at once (one set's own list, as before #502), which may be either. A region or a
# set's own line never completes "superseded in every set" (#571 review: one set's old-style line
# for a tag no other set holds a record of lapsed its claims, the shape of the 2026-12-15 run).
WHY = ("edition", "region", "set")
MAY_BE_REGIONAL = ("region", "set")
EVERY_SET_BY_REGION = "superseded in every set, by a region"

# Tags no check can settle (#503): a law in force, a living database, or no document at all. They
# are marked once for every set in the records file's `not_checkable` ([{"tag", "why"}]: the mark
# is the tag's, not a region's); `--list` never lists them and a line for one is not filed. A tag
# that names a document ambiguously is renamed in the blueprint (the owner's), never marked.
NOT_CHECKABLE_WHY = ("law", "living", "no document")


def not_checkable(doc):
    """The tags the records file marks not checkable (well-formed entries only)."""
    return {
        m["tag"]
        for m in (doc or {}).get("not_checkable") or []
        if isinstance(m, dict) and isinstance(m.get("tag"), str)
    }


def central_stale(r, today, days):
    """Due for its edition: not checked within `days`, or filed `not_read` (#504)."""
    return bool((r or {}).get("not_read")) or cme.tag_stale(r, today, days)


def central_age(r, t):
    """Oldest first: never checked, then `not_read` (#504), then by the day last checked, then name."""
    r = r or {}
    d = r.get("last_checked")
    return (0 if d is None else 1 if r.get("not_read") else 2, d or "", t)


def central_slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "set"


def region_date(r):
    """The day the region question was last answered for a record (None: never): `region_checked`,
    or for a record checked before #502 (no such key) its `last_checked`."""
    if not r:
        return None
    return r["region_checked"] if "region_checked" in r else r.get("last_checked")


def region_lapse(sets, tag, new=None):
    """True when `tag` is (or, with `new` {set name: (status, why)} written, would be) superseded in
    every set holding a record of it, with a region or a set's own line (MAY_BE_REGIONAL) among the
    reasons: the bank would lapse its claims for what may not be a new edition (#502). A set without
    a record is not counted, as the bank's audit.read_checks does not count it."""
    new = new or {}
    states = []
    for name, s in sets.items():
        r = cme.guideline_records(s).get(tag)
        if name in new:
            states.append(new[name])
        elif r is not None:
            ok = r.get("status") == "superseded" and r.get("superseded_by")
            states.append(("superseded" if ok else r.get("status"), r.get("why")))
    return (
        bool(states)
        and all(st == "superseded" for st, _ in states)
        and any(why in MAY_BE_REGIONAL for _, why in states)
    )


def central_problems(doc, today, bp_path=None):
    """What is wrong with a central records document ([] when it can ship)."""
    out = []
    if not isinstance(doc, dict) or doc.get("kind") != cme.CENTRAL_KIND:
        return ["kind is not %s" % cme.CENTRAL_KIND]
    sets = doc.get("sets")
    if not isinstance(sets, dict) or not sets:
        return ["no sets"]
    seen_alias, slugs = {}, {}
    for name, s in sets.items():
        if not isinstance(s, dict):
            out.append("%s: not an object" % name)
            continue
        if central_slug(name) in slugs:
            out.append(
                "%s: its file prefix %s is %s's too"
                % (name, central_slug(name), slugs[central_slug(name)])
            )
        if central_slug(name) == EDITIONS or central_slug(name).startswith(REGION_PREFIX):
            out.append("%s: its file prefix %s is a kind of list's" % (name, central_slug(name)))
        slugs[central_slug(name)] = name
        regions = s.get("regions")
        if (
            not isinstance(regions, list)
            or not regions
            or not all(isinstance(r, str) and r.strip() for r in regions)
        ):
            out.append("%s: regions must be a non-empty list of names" % name)
            regions = []
        for r in regions:
            if cme.region_key(r) in seen_alias:
                out.append("%s: region %r is %s's too" % (name, r, seen_alias[cme.region_key(r)]))
            seen_alias[cme.region_key(r)] = name
        recs = s.get("records")
        if not isinstance(recs, list):
            out.append("%s: records must be a list" % name)
            continue
        tags = set()
        for i, r in enumerate(recs):
            where = "%s: record %d" % (name, i + 1)
            if not isinstance(r, dict) or not isinstance(r.get("tag"), str) or not r["tag"].strip():
                out.append("%s has no tag" % where)
                continue
            where = "%s: %s" % (name, r["tag"])
            if r["tag"] in tags:
                out.append("%s is recorded twice" % where)
            tags.add(r["tag"])
            if r.get("status") not in cme.GUIDELINE_STATUSES:
                out.append("%s: status %r" % (where, r.get("status")))
            for field in ("last_checked", "region_checked"):
                d = r.get(field)
                if d is not None and (cme.parse_date(d) is None or cme.parse_date(d) > today):
                    out.append("%s: %s %r is not a date up to today" % (where, field, d))
            if r.get("status") == "superseded" and (
                not r.get("superseded_by") or r["superseded_by"] == r["tag"]
            ):
                out.append("%s: superseded without its successor" % where)
            if r.get("status") != "superseded" and r.get("superseded_by"):
                out.append("%s: superseded_by on a record that is %s" % (where, r.get("status")))
            if r.get("why") is not None and (
                r.get("why") not in WHY or r.get("status") != "superseded"
            ):
                out.append("%s: why %r on a record that is %s" % (where, r["why"], r.get("status")))
            if r.get("not_read") is not None and (
                r["not_read"] is not True or r.get("status") != "uncertain"
            ):
                out.append("%s: not_read on a record that is %s" % (where, r.get("status")))
            if r.get("region_status") is not None and r["region_status"] not in REGION_STATUSES:
                out.append("%s: region_status %r" % (where, r["region_status"]))
            if r.get("since") is not None and cme.parse_date(r["since"]) is None:
                out.append("%s: since %r is not a date" % (where, r["since"]))
            if not cme.TAG_NAME_RE.match(r["tag"]):
                out.append("%s: the tag is not a plain tag name" % where)
            if r.get("superseded_by") and not (
                isinstance(r["superseded_by"], str) and cme.TAG_NAME_RE.match(r["superseded_by"])
            ):
                out.append("%s: superseded_by is not a plain tag name" % where)
            for field, n in (
                ("source", cme.TAG_SOURCE_MAX),
                ("note", cme.TAG_NOTE_MAX),
                ("region_note", cme.TAG_NOTE_MAX),
            ):
                why = cme.tag_text_problem(r.get(field), n)
                if why:
                    out.append("%s: %s %s" % (where, field, why))
        idx = cme.guideline_records(s)
        for tag in sorted(idx):
            t, seen = tag, set()
            while (idx.get(t) or {}).get("status") == "superseded" and idx[t].get("superseded_by"):
                if t in seen:
                    out.append("%s: %s supersedes itself down its chain" % (name, tag))
                    break
                seen.add(t)
                t = idx[t]["superseded_by"]
    marks = doc.get("not_checkable", [])
    if not isinstance(marks, list):
        out.append("not_checkable must be a list")
        marks = []
    cited = {t for _, t in cme.default_pairs(bp_path)}
    seen_marks = set()
    for i, m in enumerate(marks, 1):
        if not isinstance(m, dict) or not isinstance(m.get("tag"), str):
            out.append('not_checkable: entry %d is not {"tag", "why"}' % i)
            continue
        if m["tag"] in seen_marks:
            out.append("not_checkable: %s is marked twice" % m["tag"])
        seen_marks.add(m["tag"])
        if m["tag"] not in cited:
            out.append("not_checkable: %s is no tag of the default blueprint" % m["tag"])
        if m.get("why") not in NOT_CHECKABLE_WHY:
            out.append("not_checkable: %s: why %r" % (m["tag"], m.get("why")))
    good = {
        n: s for n, s in sets.items() if isinstance(s, dict) and isinstance(s.get("records"), list)
    }
    for tag in sorted({t for s in good.values() for t in cme.guideline_records(s)}):
        if region_lapse(good, tag):
            out.append(
                "%s: %s, so its claims would lapse; only the owner confirms that (#502)"
                % (tag, EVERY_SET_BY_REGION)
            )
    if not cme.default_pairs(bp_path):
        out.append(
            "the default blueprint (%s) has no tagged decision points"
            % (bp_path or cme.DEFAULT_BLUEPRINT_PATH)
        )
    return out


def central_now(s, tags):
    """The default blueprint's tags as one set cites them now (down its chain of supersessions)."""
    idx = cme.guideline_records(s)
    return sorted({cme.current_tag(t, idx) for t in tags})


def central_due(s, tags, today, days, share=None, most=None):
    """The tags of one set to check: the default blueprint's tags as cited now (down the set's chain),
    not checked within `days`, never-checked first, then the oldest; at most ceil(len(tags) / share)
    when `share` is given, and at most `most` of those."""
    idx = cme.guideline_records(s)
    now = central_now(s, tags)
    due = sorted(
        (t for t in now if central_stale(idx.get(t), today, days)),
        key=lambda t: central_age(idx.get(t), t),
    )
    if share:
        due = due[: int(math.ceil(len(now) / float(share)))]
    if most is not None:
        due = due[:most]
    return now, sorted(due)


def edition_due(sets, tags, today, days, share=None):
    """(every tag some set cites now, the tags whose edition is due, the oldest first): a tag is due
    when a set citing it has not checked it within `days`; its age is its oldest record among those
    sets (never-checked first); at most ceil(N / share) when `share` is given (#502)."""
    now = {n: set(central_now(s, tags)) for n, s in sets.items()}
    idxs = {n: cme.guideline_records(s) for n, s in sets.items()}
    pool = sorted(set().union(*now.values())) if now else []

    def citing(t):
        return [idxs[n].get(t) for n in sets if t in now[n]]

    def age(t):
        return min(central_age(r, t) for r in citing(t))

    due = sorted(
        (t for t in pool if any(central_stale(r, today, days) for r in citing(t))), key=age
    )
    if share:
        due = due[: int(math.ceil(len(pool) / float(share)))]
    return pool, due


def region_due(sets, tags, today):
    """[(set, tag)] whose region question is due, in order: a tag the set cites now whose edition it
    has checked, its region never asked or not within REGION_DAYS; never asked first, then the
    oldest, then by the sets' order and the tag."""
    out = []
    for i, (name, s) in enumerate(sets.items()):
        idx = cme.guideline_records(s)
        for t in central_now(s, tags):
            r = idx.get(t)
            if not r or not r.get("last_checked"):
                continue
            d = cme.parse_date(region_date(r))
            if d is None or (today - d).days > REGION_DAYS:
                out.append(((d is not None, cme.iso(d) if d else ""), i, t, name))
    return [(name, t) for _, _, t, name in sorted(out)]


def central_summary(doc, tags, today, days):
    out = {}
    sets = cme.central_sets(doc)
    regional = region_due(sets, tags, today)
    for name, s in sets.items():
        idx = cme.guideline_records(s)
        now, due = central_due(s, tags, today, days)
        out[name] = {
            "regions": s.get("regions"),
            "updated": s.get("updated"),
            "tags": len(now),
            "records": len(idx),
            "never_checked": sum(1 for t in now if not (idx.get(t) or {}).get("last_checked")),
            "due": len(due),
            "region_due": sum(1 for n, _ in regional if n == name),
            "by_status": {
                k: sum(
                    1
                    for t in now
                    if (idx.get(t) or {}).get("status") == k and idx[t].get("last_checked")
                )
                for k in cme.GUIDELINE_STATUSES
            },
            "superseded": sorted(t for t, r in idx.items() if r.get("status") == "superseded"),
        }
    return out
