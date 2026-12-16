#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The filing of the central checks' results (#502, #504, #506, #613): `--results` reads each
checker's lines, verified against the seal, and files them into the sets they answer for. Used by
`maintain.py central-checks`."""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools are no package; a test loads maintain.py by path
    sys.path.append(HERE)

from central_records import (  # noqa: E402
    CENTRAL_FILE_RE,
    EDITIONS,
    EVERY_SET_BY_REGION,
    REGION_PREFIX,
    REGION_STATUSES,
    central_now,
    central_problems,
    central_slug,
    central_summary,
    region_date,
    region_lapse,
)
from central_seal import (  # noqa: E402
    file_questions,
    refuse_answered_twice,
    refuse_twice,
    verify_results,
)
from maintain_engine import cme  # noqa: E402

REGION_KEYS = ("region_checked", "region_status", "region_note")

# A `current` rests a tag for 90 days, so it rests on a page the checker read (#504). A line whose
# source is missing, marked `search:` (seen in a search result only) or `blocked:` (fetched, but
# refused, a login or a bot check), or whose note says the page was not read, is filed `uncertain`
# and marked `not_read`: listed again at the next run, right after the never-checked tags. A
# `changed` or `superseded` is a finding the owner reads in Part B: never downgraded.
SOURCE_MARK_RE = re.compile(r"^\s*(search|blocked)\s*:\s*", re.I)
SOURCE_NOT_READ = {"search": "the source was a search result", "blocked": "the page was blocked"}
NOTE_NOT_READ_RE = re.compile(
    r"\bnot (?:been )?(?:fetched|read|reached|opened|accessible)\b"
    r"|\bcould not (?:be )?(?:fetch|read|open|reach|access)"
    r"|\b(?:bot|browser|captcha|robot|human) (?:check|verification)"
    r"|\bblocked\b|\baccess denied\b|\bsearch (?:was )?not completed\b"
    r"|\bsearch (?:result|snippet|extract)s? only\b",
    re.I,
)


def not_read(result):
    """Why a `current` line rests on no page read (#504), or None."""
    if result["status"] != "current":
        return None
    source = result.get("source") or ""
    m = SOURCE_MARK_RE.match(source)
    if m:
        return SOURCE_NOT_READ[m.group(1).lower()]
    if not re.match(r"https?://", source):
        return "no source"
    if NOTE_NOT_READ_RE.search(result.get("note") or ""):
        return "the note says the page was not read"
    return None


# A note names the edition, date and kind of change, never what a recommendation says (#506,
# tag_check.md): a number with a unit, or a dose, is listed for the owner's review (Part B step 5).
NOTE_CONTENT_RE = re.compile(
    r"\d(?:[.,]\d+)?\s*-?\s*(?:%|(?:mg|mcg|[µμu]g|ng|g|kg|ml|l|mmol|[µμu]mol|nmol|pmol|meq|iu|"
    r"units?|mmhg|bpm|h|hrs?|hours?|d|days?|wks?|weeks?)(?![a-z]))"
    r"|\bdos(?:e|es|ing|age)\b",
    re.I,
)


def central_note_problem(result):
    """True when a results line's note or source names a number with a unit, or a dose (#506)."""
    return any(NOTE_CONTENT_RE.search(result.get(k) or "") for k in ("note", "source"))


def results_kind(f, sets, region):
    """(kind, set name) of a results file: "editions" (every set), "regional" or "set" (one set:
    both questions, as before #502), from --region or the file's name; dies when neither names one."""
    by_slug = {central_slug(n): n for n in sets}
    m = CENTRAL_FILE_RE.match(os.path.basename(f))
    prefix = m.group(1) if m else None
    if region:
        if prefix == EDITIONS or (prefix or "").startswith(REGION_PREFIX):
            cme.die(
                "%s: --region files a set's own list (both questions); an edition or a region "
                "file is filed by its name, without --region" % f
            )
        return "set", region
    if prefix == EDITIONS:
        return "editions", None
    if prefix and prefix.startswith(REGION_PREFIX) and prefix[len(REGION_PREFIX) :] in by_slug:
        return "regional", by_slug[prefix[len(REGION_PREFIX) :]]
    if prefix in by_slug:
        return "set", by_slug[prefix]
    cme.die(
        "%s: name the set with --region, or keep the results file's name (<set>_results_<n>.md, "
        "editions_results_<n>.md, region-<set>_results_<n>.md)" % f
    )


def file_lines(s, results, today, keep=None, why=None):
    """File `results` ({tag: result}) into one set as the engine files a checker's lines (one batch:
    a successor on the same file keeps its own line), then put back each record's region fields
    (`keep`: {tag: {field: value}}), which a new successor inherits, and mark a superseded one
    `why`. A successor already on record is left as it was (#570). Returns the successors created."""
    if not results:
        return set()
    had = set(cme.guideline_records(s))
    cme.file_tag_results(None, s, results, today)
    idx = cme.guideline_records(s)
    new = set()
    for t, r in results.items():
        for k in REGION_KEYS + ("why",):
            idx[t].pop(k, None)
        idx[t].update((keep or {}).get(t) or {})
        if r["status"] == "superseded":
            if why:
                idx[t]["why"] = why
            by = r["superseded_by"]
            if by not in results and by not in had:
                idx[by].update((keep or {}).get(t) or {})
                new.add(by)
    return new


def region_keep(r):
    """A record's region fields as they stand, `region_checked` made explicit (#502)."""
    r = r or {}
    out = {k: r[k] for k in REGION_KEYS if k in r}
    out["region_checked"] = region_date(r)
    return out


# The three kinds of results file (results_kind), each filed by a filer of its own (#613): which
# tags it may answer when no list is beside it, which sets a line goes into, which lines it refuses,
# whether a `current` with no page read is downgraded (#504), a superseded record's `why`, how its
# lines are filed into one set, and which counts they join. file_central reads, verifies, sorts out
# and reports; the filer answers for its kind alone.


class EditionLines:
    """An edition list's lines (`editions_results_<n>.md`): one answer for every set citing a tag,
    filed into each with the record's region fields kept (#502)."""

    why = "edition"  # a superseded record's `why`
    tally, statuses = "filed", cme.GUIDELINE_STATUSES  # the counts its lines join
    downgrades = True  # a `current` with no page read is filed `uncertain` (#504)

    def asked(self, now, name):
        return set().union(*now.values())

    def targets(self, t, now, sets, name):
        return [n for n in sets if t in now[n]]

    def refused(self, sets, name, t, r):
        return None

    def file(self, s, n, mine, today, by_set):
        idx = cme.guideline_records(s)
        file_lines(s, mine, today, {t: region_keep(idx.get(t)) for t in mine}, "edition")


class RegionLines:
    """A set's region list's lines (`region-<set>_results_<n>.md`): that set's `region_*` fields;
    a `superseded` replaces the tag in that set alone, by the region's own guideline (#502)."""

    why = "region"
    tally, statuses = "regional_filed", REGION_STATUSES
    downgrades = False

    def asked(self, now, name):
        return now[name]

    def targets(self, t, now, sets, name):
        return [name]

    def refused(self, sets, name, t, r):
        if r["status"] == "changed":
            return "changed is the edition's"
        if not (cme.guideline_records(sets[name]).get(t) or {}).get("last_checked"):
            return "its edition was never checked"
        return None

    def file(self, s, n, mine, today, by_set):
        idx = cme.guideline_records(s)
        for t, r in mine.items():
            if r["status"] != "superseded":
                rec = idx[t]
                rec.update(region_checked=cme.iso(today), region_status=r["status"])
                rec.pop("region_note", None)
                if r["status"] == "uncertain" and r["note"]:
                    rec["region_note"] = r["note"]
        sup = {t: r for t, r in mine.items() if r["status"] == "superseded"}
        new = file_lines(
            s,
            sup,
            today,
            {t: {"region_checked": cme.iso(today), "region_status": "superseded"} for t in sup},
            "region",
        )
        for by in new:  # the region's own guideline, new to the set: asked of the region today
            cme.guideline_records(s)[by].update(
                region_checked=cme.iso(today), region_status="current"
            )


class SetLines:
    """A set's own list's lines (`<set>_results_<n>.md`, or --region): both questions on one line,
    as before #502, so the region is asked today too; the sets' answers are compared (`differs`)."""

    why = "set"
    tally, statuses = "filed", cme.GUIDELINE_STATUSES
    downgrades = True

    def asked(self, now, name):
        return now[name]

    def targets(self, t, now, sets, name):
        return [name]

    def refused(self, sets, name, t, r):
        return None

    def file(self, s, n, mine, today, by_set):
        file_lines(s, mine, today, why="set")
        for t, r in mine.items():
            by_set.setdefault(t, {})[n] = (r["status"], r["superseded_by"])


FILERS = {"editions": EditionLines(), "regional": RegionLines(), "set": SetLines()}


def file_central(args, doc, path, sets, tags, today, marked=frozenset()):
    """--results: the checkers' lines filed (cmd_central_checks)."""
    verified = verify_results(args)
    texts, seen = [], set()
    for f in args.results:  # with --unverified too, and before anything is filed (#609, #620)
        if os.path.isfile(f) and os.path.realpath(f) not in seen:
            seen.add(os.path.realpath(f))  # checked once: it cannot contradict itself (filed twice)
            refuse_twice(os.path.basename(f), cme.read_text(f))
            kind, name = results_kind(f, sets, args.region)
            questions = file_questions(kind, central_slug(name) if name else None)
            texts.append((os.path.basename(f), questions, cme.read_text(f)))
    refuse_answered_twice(texts)
    filed, regional_filed, missing, bad_total, not_listed, notes_to_check = {}, {}, [], 0, [], {}
    held, not_filed, by_set, read, not_read_all = [], [], {}, 0, []
    tallies = {"filed": filed, "regional_filed": regional_filed}
    for f in args.results:
        kind, name = results_kind(f, sets, args.region)
        filer = FILERS[kind]
        if not os.path.isfile(f):
            missing.append(f)
            continue
        read += 1
        downgraded = []
        # a BOM is dropped, as results_digest drops it, so the lines filed are the lines sealed
        results, bad = cme.parse_tag_results(cme.read_text(f).lstrip("\ufeff"))
        bad_total += bad
        now = {n: set(central_now(s, tags)) for n, s in sets.items()}
        # only the tags asked: those on the paired list when it is there, else the tags cited now
        lst = os.path.join(os.path.dirname(f), os.path.basename(f).replace("_results_", "_checks_"))
        if CENTRAL_FILE_RE.match(os.path.basename(f)) and os.path.isfile(lst):
            asked = {
                line[2:].split(" — ")[0].strip()
                for line in cme.read_text(lst).splitlines()
                if line.startswith("- ")
            }
        else:
            asked = filer.asked(now, name)
        for t in sorted(set(results) & marked):
            not_filed.append({"set": name, "tag": t, "why": "not checkable"})
            del results[t]
        for t in sorted(set(results) - asked):
            not_listed.append(t)
            del results[t]
        targets = {t: filer.targets(t, now, sets, name) for t in results}
        for t in sorted(results):
            r = results[t]
            refused = filer.refused(sets, name, t, r) if targets[t] else None
            if not targets[t]:
                not_listed.append(t)
                del results[t]
            elif refused:
                not_filed.append({"set": name, "tag": t, "why": refused})
                del results[t]
            elif filer.downgrades and not_read(r):
                why = not_read(r)
                note = "Not read (%s)%s" % (why, ": " + r["note"] if r["note"] else ".")
                results[t] = dict(
                    r, status="uncertain", note=cme.plain_line(note, cme.TAG_NOTE_MAX)
                )
                downgraded.append({"set": name, "tag": t, "why": why})
            elif r["status"] == "superseded":
                if region_lapse(sets, t, {n: ("superseded", filer.why) for n in targets[t]}):
                    held.append({"set": name, "tag": t, "why": EVERY_SET_BY_REGION})
                    del results[t]
        to_check = sorted(t for t, r in results.items() if central_note_problem(r))
        if to_check:
            notes_to_check.setdefault(name or EDITIONS, []).extend(to_check)
        touched = {n for t in results for n in targets[t]}
        for n in sets:
            if n not in touched:
                continue
            s = sets[n]
            mine = {t: r for t, r in results.items() if n in targets[t]}
            filer.file(s, n, mine, today, by_set)
            for d in downgraded:  # only a filer that downgrades has any
                if d["tag"] in mine:
                    cme.guideline_records(s)[d["tag"]]["not_read"] = True
            s["updated"] = cme.iso(today)
        not_read_all += downgraded
        acc = tallies[filer.tally].setdefault(name or EDITIONS, {k: 0 for k in filer.statuses})
        for r in results.values():
            acc[r["status"]] += 1
    if not read:
        cme.die("no results file among %s" % ", ".join(args.results))
    doc["updated"] = cme.iso(today)
    problems = central_problems(doc, today, args.blueprint)
    if problems:
        cme.die(
            "the results would leave %s unable to ship (nothing written): %s"
            % (path, "; ".join(problems))
        )
    cme.save_json(doc, path)
    out = {
        "ok": True,
        "file": os.path.abspath(path),
        # the hash each file matched (#505); False: filed with --unverified
        "verified": verified,
        "filed": filed,
        "regional_filed": regional_filed,
        "unreadable": bad_total,
        "not_listed": not_listed,
        "not_filed": not_filed,
        # `current` lines filed `uncertain`: no page read (#504); listed again next run
        "not_read": not_read_all,
        # lines not filed: they would make a region's guideline lapse claims (#502); the owner's
        "held": held,
        # tags the sets' own lines (one list per set) disagree on, for the owner (#502)
        "differs": sorted(t for t, v in by_set.items() if len(set(v.values())) > 1),
        "notes_to_check": {k: sorted(v) for k, v in notes_to_check.items()},
        "files_missing": missing,
        "sets": central_summary(doc, tags, today, args.days),
    }
    print(json.dumps(out, ensure_ascii=False))
