#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The checkers' lists of the central checks (#500, #502, #504, #613): `--list` writes the edition
lists and each set's region lists (or one set's own with --region), each naming its question, its
blocked routes and its part of the searches. Used by `maintain.py central-checks`."""

import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools are no package; a test loads maintain.py by path
    sys.path.append(HERE)

from central_records import (  # noqa: E402
    CENTRAL_FILE_RE,
    DIGEST_FILE,
    EDITIONS,
    REGION_PREFIX,
    central_due,
    central_slug,
    edition_due,
    region_due,
)
from maintain_engine import cme  # noqa: E402

# A turn's web searches are one budget for the session and every helper (#500): `--list --searches
# N` lists only the checks N covers, at one search a tag and a second for every other tag, and
# gives each list its part. The 2026-12-15 run's 170 checks used up 200 with some left unsearched.
CENTRAL_SEARCHES_PER_TAG = 1.5

REGION_CHECKS = 10  # at most this many region checks a run (--region-checks), before the editions

# A page not reached: the routes a checker takes, in order, written into every list (#504; the
# routes of checker_rules.md §2 for a guideline, and for a NICE guidance its own history page).
# They name the hosts and the reader's short forms §2 names for a guideline, no more and no
# fewer: a test compares them (#608). Since #601 a paper is named by the shell reader's short
# forms (`scripts/fetch_source.py`), which build the addresses that read from the shell.
BLOCKED_ROUTES = (
    "1. the body's own page on the guidance's history or updates (for NICE, beside the tag)",
    "2. the guideline paper's record and abstract with the reader: pmid:<PMID> or doi:<DOI>, "
    "else title:<words>",
    "3. its open full text: pmc:<PMCID> when the record names one",
    "4. the body's or a journal's published summary of the guideline",
)
BLOCKED_NEVER = (
    "Never a cached copy, a web archive, a mirror, a proxy or another way round a bot check or a "
    "login: a page none of these reach is `blocked: <link>`, and the tag `uncertain`."
)

NICE_CODE_RE = re.compile(r"\b(NG|CG|QS|TA|PH|NM|DG|IPG|MTG|HTG)(\d+)\b", re.I)


def blocked_route(tag):
    """The first route for a tag's page when it is blocked, where one can be named from the tag:
    a NICE guidance's history page (None for any other)."""
    m = NICE_CODE_RE.search(tag) if re.search(r"\bNICE\b", tag) else None
    if not m:
        return None
    return "https://www.nice.org.uk/guidance/%s%s/history" % (m.group(1).lower(), m.group(2))


EDITION_QUESTION = (
    "Question: the edition only, the same for every set: is there a newer edition of this same "
    "document, or was it amended in place since the date below? A guideline of another body is "
    "never `superseded` here: the region is asked on lists of its own."
)
REGION_QUESTION = (
    "Question: the region only (rule 2.1, `standards_region.md`): is there a guideline more "
    "appropriate for this region than this tag's document? `superseded` names it, `current` when "
    "there is none, else `uncertain`; never `changed`: the edition is asked on lists of its own."
)


def central_searches_line(searches):
    """A list's part of the turn's web searches, as the checker reads it (#500)."""
    return (
        "Searches: at most %d web searches for this whole list (the run's searches are one budget, "
        "shared with every other checker). First one a tag, tags of one body sharing a search of "
        "that body's guideline list; then a second only where the first did not settle it. A tag "
        "you had no search left for, or whose search was refused, gets **no line**: it comes due "
        "again. Never write `current` or `uncertain` for a tag you did not search." % searches
    )


def write_central_list(path, title, region, items, today, searches=None, question=None):
    """One checker's list: its title, region and specialty, the result line, its question (#502)
    and searches (#500), then one `- <tag> — <what is known>` line per tag."""
    lines = [
        "# Guideline tags to check (central records, %s)" % title,
        "",
        "Region: %s · Specialty: %s (the default blueprint) · Date: %s"
        % (region, cme.DEFAULT_PROFILE["specialty"], cme.iso(today)),
        "Brief: references/tag_check.md. Write one line per tag into the output file:",
        "`Tag: <tag> | current|changed|superseded|uncertain | <the newer guideline, or -> | <source link> | <note>`",
    ]
    if question:
        lines.append(question)
    lines.append(
        "Blocked: if a page is not reached, %s. %s" % ("; ".join(BLOCKED_ROUTES), BLOCKED_NEVER)
    )
    if searches is not None:
        lines.append(central_searches_line(searches))
    lines.append("")
    lines += [
        "- %s — %s%s" % (t, said, "; if blocked: %s" % blocked_route(t) if blocked_route(t) else "")
        for t, said in items
    ]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def last_said(r):
    return (
        "last checked %s: %s" % (r["last_checked"], r.get("status"))
        if r.get("last_checked")
        else "never checked"
    )


def edition_said(sets, t):
    """What the sets citing `t` know of its edition, for its line on an edition list."""
    said = {}
    for name, s in sets.items():
        r = cme.guideline_records(s).get(t) or {}
        if r.get("status") != "superseded":
            said[name] = last_said(r)
    if len(set(said.values())) <= 1:
        return next(iter(said.values()), "never checked")
    return "; ".join("%s %s" % (n, v) for n, v in said.items())


def clear_lists(folder):
    """Make room for new lists in `folder`: an earlier run's lists go, but when it holds results
    files (searches spent, and perhaps not filed) or a seal, those move with their lists into
    `earlier-<n>` beside them, so that no result is lost and none is paired with a new list. Returns
    that folder, or None when nothing was kept."""
    names = [n for n in os.listdir(folder) if CENTRAL_FILE_RE.match(n) or n == DIGEST_FILE]
    if all("_checks_" in n for n in names):
        for name in names:
            os.remove(os.path.join(folder, name))
        return None
    n = 1
    while os.path.exists(os.path.join(folder, "earlier-%d" % n)):
        n += 1
    aside = os.path.join(folder, "earlier-%d" % n)
    os.mkdir(aside)
    for name in names:
        os.replace(os.path.join(folder, name), os.path.join(aside, name))
    return aside


def list_central(args, sets, tags, today):
    """--list: the checkers' lists (cmd_central_checks)."""
    if args.share is not None and args.share < 1:
        cme.die("--share is N in ceil(tags / N), N at least 1")
    if args.searches is not None and args.searches < 1:
        cme.die("--searches is the web searches the run has for these checks, at least 1")
    os.makedirs(args.list, exist_ok=True)
    aside = clear_lists(args.list)
    checks = None if args.searches is None else int(args.searches / CENTRAL_SEARCHES_PER_TAG)
    lists, out = [], {"ok": True}

    def add(kind, name, prefix, title, question, items):
        region = "every set" if name is None else " / ".join(sets[name].get("regions") or [name])
        for chunk in cme.tag_chunks(t for t, _ in items):
            said = dict(items)
            lists.append(
                dict(
                    kind=kind,
                    set=name,
                    prefix=prefix,
                    title=title,
                    region=region,
                    question=question,
                    items=[(t, said[t]) for t in chunk],
                )
            )

    if args.region:
        # one set on its own, both questions on one line, as before #502 (a new set, a one-off)
        s = sets[args.region]
        _, wanted = central_due(s, tags, today, args.days, args.share)
        _, due = central_due(s, tags, today, args.days, args.share, checks)
        idx = cme.guideline_records(s)
        items = [(t, last_said(idx.get(t) or {})) for t in due]
        add("set", args.region, central_slug(args.region), "set %s" % args.region, None, items)
        out.update(due={args.region: len(due)})
        held = {args.region: len(wanted) - len(due)}
    else:
        _, wanted = edition_due(sets, tags, today, args.days, args.share)
        asked = region_due(sets, tags)
        cap = REGION_CHECKS if args.region_checks is None else max(0, args.region_checks)
        regional = asked[: min(cap, len(asked), cap if checks is None else checks)]
        editions = wanted if checks is None else wanted[: checks - len(regional)]
        items = [(t, edition_said(sets, t)) for t in editions]
        add("editions", None, EDITIONS, "the edition, for every set", EDITION_QUESTION, items)
        for name, s in sets.items():
            idx = cme.guideline_records(s)
            items = [(t, "region never asked") for n, t in regional if n == name]
            title = "set %s: the region" % name
            add("regional", name, REGION_PREFIX + central_slug(name), title, REGION_QUESTION, items)
        out.update(
            editions=len(editions),
            regional={n: sum(1 for m, _ in regional if m == n) for n in sets},
        )
        held = {"editions": len(wanted) - len(editions), "regional": len(asked) - len(regional)}
    total = sum(len(x["items"]) for x in lists)
    checkers, numbers = [], {}
    for x in lists:
        numbers[x["prefix"]] = n = numbers.get(x["prefix"], 0) + 1
        stem = os.path.join(args.list, "%s_%%s_%d.md" % (x["prefix"], n))
        # each list's part of the searches, by its tags (rounded down), and never more than one a
        # tag and a second for every other tag (#559: a short list); the rest stays spare
        part = None
        if args.searches is not None:
            part = min(
                args.searches * len(x["items"]) // max(total, 1),
                int(math.ceil(CENTRAL_SEARCHES_PER_TAG * len(x["items"]))),
            )
        write_central_list(
            stem % "checks", x["title"], x["region"], x["items"], today, part, x["question"]
        )
        checker = {
            "kind": x["kind"],
            "set": x["set"],
            "list": os.path.abspath(stem % "checks"),
            "results": os.path.abspath(stem % "results"),
            "tags": len(x["items"]),
        }
        if part is not None:
            checker["searches"] = part
        checkers.append(checker)
    out.update(count=total, checkers=checkers)
    if aside:
        out["set_aside"] = os.path.abspath(aside)
    if args.searches is not None:
        out.update(searches=args.searches, held_back=held)
    print(json.dumps(out, ensure_ascii=False))
