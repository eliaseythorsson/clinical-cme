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
    REGION_PREFIX,
    REGION_STATUSES,
    central_now,
    central_problems,
    central_slug,
    central_summary,
    region_date,
)
from central_seal import (  # noqa: E402
    file_questions,
    refuse_answered_twice,
    refuse_twice,
    verify_results,
)
from maintain_engine import cme  # noqa: E402

REGION_KEYS = ("region_checked", "region_status", "region_note")

# A `current` rests a tag for 90 days, so it rests on a page the checker read (#504): the rule is
# the engine's (cme.tag_not_read, cme.downgrade_not_read), shared with the learner's filing (#579).
# A line it downgrades is filed `uncertain` and marked `not_read` (cme.mark_not_read): listed again
# at the next run, right after the never-checked tags, then by its date from the second in a row
# (#660). A region line is never downgraded (RegionLines).
not_read = cme.tag_not_read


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


def newest_edition(idx, tag):
    """The tag a region line for `tag` answers for now: the newest edition down the chain of the
    editions' supersessions (a region's or a set's own line ends it). A record without `why` was
    filed before #502 and votes as an edition's (central_records.WHY)."""
    seen = set()
    while tag not in seen:
        seen.add(tag)
        r = idx.get(tag) or {}
        if r.get("status") != "superseded" or r.get("why") not in (None, "edition"):
            break
        tag = r["superseded_by"]
    return tag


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

    def refused(self, sets, name, t, results):
        return None

    def file(self, s, n, mine, today, by_set):
        idx = cme.guideline_records(s)
        file_lines(s, mine, today, {t: region_keep(idx.get(t)) for t in mine}, self.why)


class RegionLines:
    """A set's region list's lines (`region-<set>_results_<n>.md`): that set's `region_*` fields;
    a `superseded` replaces the tag in that set alone, by the region's own guideline (#502). A tag
    whose new edition is on record (often filed a moment before, from the same run) keeps that
    answer: the line is filed on the new edition (newest_edition), the document cited now."""

    why = "region"
    tally, statuses = "regional_filed", REGION_STATUSES
    downgrades = False

    def asked(self, now, name):
        return now[name]

    def targets(self, t, now, sets, name):
        return [name]

    def refused(self, sets, name, t, results):
        if results[t]["status"] == "changed":
            return "changed is the edition's"
        idx = cme.guideline_records(sets[name])
        if not (idx.get(t) or {}).get("last_checked"):
            return "its edition was never checked"
        new = newest_edition(idx, t)
        if new == t:
            return None
        lines = {u: r for u, r in results.items() if r["status"] != "changed"}
        if new in lines or region_date(idx.get(new)):
            return "its new edition (%s) has a region's answer of its own" % new
        mine = self.answer(idx, new, results[t])
        for u in sorted(lines):
            if newest_edition(idx, u) == new and self.answer(idx, new, lines[u]) != mine:
                return "%s has the same new edition (%s) and another answer" % (u, new)
        return None

    def answer(self, idx, t, r):
        """(status, the region's guideline) of the line `r` as filed on the edition `t`: a pick that
        is `t` itself, or leads to it down its own supersessions, says there is none better."""
        if r["status"] == "superseded" and cme.current_tag(r["superseded_by"], idx) == t:
            return "current", None
        return r["status"], r["superseded_by"]

    def file(self, s, n, mine, today, by_set):
        idx = cme.guideline_records(s)
        answers = {}
        for t, r in mine.items():
            t = newest_edition(idx, t)
            status, by = self.answer(idx, t, r)
            answers[t] = dict(r, status=status, superseded_by=by)
        for t, r in answers.items():
            if r["status"] != "superseded":
                rec = idx[t]
                rec.update(region_checked=cme.iso(today), region_status=r["status"])
                rec.pop("region_note", None)
                if r["status"] == "uncertain" and r["note"]:
                    rec["region_note"] = r["note"]
        sup = {t: r for t, r in answers.items() if r["status"] == "superseded"}
        new = file_lines(
            s,
            sup,
            today,
            {t: {"region_checked": cme.iso(today), "region_status": "superseded"} for t in sup},
            self.why,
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

    def refused(self, sets, name, t, results):
        return None

    def file(self, s, n, mine, today, by_set):
        file_lines(s, mine, today, why=self.why)
        for t, r in mine.items():
            by_set.setdefault(t, {})[n] = (r["status"], r["superseded_by"])


FILERS = {"editions": EditionLines(), "regional": RegionLines(), "set": SetLines()}
FILING_ORDER = ("editions", "set", "regional")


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
    not_filed, by_set, read, not_read_all = [], {}, 0, []
    tallies = {"filed": filed, "regional_filed": regional_filed}
    # The editions first, the regions last, whatever the order named: a region line is filed on the
    # edition in force (RegionLines), and may answer a tag cited before this filing replaced it.
    kinds = {f: results_kind(f, sets, args.region) for f in args.results}
    first = {n: set(central_now(s, tags)) for n, s in sets.items()}
    for f in sorted(args.results, key=lambda f: FILING_ORDER.index(kinds[f][0])):
        kind, name = kinds[f]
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
            asked = filer.asked(now, name) | (first[name] if kind == "regional" else set())
        for t in sorted(set(results) & marked):
            not_filed.append({"set": name, "tag": t, "why": "not checkable"})
            del results[t]
        for t in sorted(set(results) - asked):
            not_listed.append(t)
            del results[t]
        read_lines = dict(results)  # as read: a line refused below still speaks against another
        targets = {t: filer.targets(t, now, sets, name) for t in results}
        for t in sorted(results):
            r = results[t]
            refused = filer.refused(sets, name, t, read_lines) if targets[t] else None
            if not targets[t]:
                not_listed.append(t)
                del results[t]
            elif refused:
                not_filed.append({"set": name, "tag": t, "why": refused})
                del results[t]
            elif filer.downgrades and not_read(r):
                results[t], why = cme.downgrade_not_read(r)
                downgraded.append({"set": name, "tag": t, "why": why})
        to_check = sorted(t for t, r in results.items() if central_note_problem(r))
        if to_check:
            notes_to_check.setdefault(name or EDITIONS, []).extend(to_check)
        touched = {n for t in results for n in targets[t]}
        for n in sets:
            if n not in touched:
                continue
            s = sets[n]
            mine = {t: r for t, r in results.items() if n in targets[t]}
            before = {t: dict(cme.guideline_records(s).get(t) or {}) for t in mine}
            filer.file(s, n, mine, today, by_set)
            for d in downgraded:  # only a filer that downgrades has any
                if d["tag"] in mine:
                    cme.mark_not_read(cme.guideline_records(s)[d["tag"]], before[d["tag"]], today)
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
        # tags the sets' own lines (one list per set) disagree on, for the owner (#502)
        "differs": sorted(t for t, v in by_set.items() if len(set(v.values())) > 1),
        "notes_to_check": {k: sorted(v) for k, v in notes_to_check.items()},
        "files_missing": missing,
        "sets": central_summary(doc, tags, today, args.days),
    }
    print(json.dumps(out, ensure_ascii=False))
