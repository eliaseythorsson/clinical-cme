# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Guideline tags (issue #90) and the central records (issue #91)."""

import contextlib
import copy
import datetime as dt
import json
import math
import os
import re
import shutil

from .blueprint import blueprint_shape, bp_live_topics, bp_subtopics
from .keys import KEY_EMPTY
from .layout import GUIDELINES_KIND, GUIDELINES_PATH
from .scheduling import review_status
from .store import store_documents
from .usage import guideline_context, guideline_sweeps
from .utilities import CmeError, clip, iso, load_json, parse_date, read_text
from .work import PUBLISH_DIR, STEPS_DIR, in_work, store_copy_file

# ---------------------------------------------------------------- guideline tags (issue #90)
#
# A decision point of the blueprint ends with the guideline it rests on, in brackets ("[ESC ACS
# 2023]"; two or more separated by semicolons). The tags are a baseline: each distinct tag has a
# check record (tag, last_checked, status, superseded_by, source, note) in a store file of its own,
# data/guidelines.json, so that the ledger does not grow; the ledger keeps only the generation of
# the last one written (`guidelines_gen`), so that a job that did not read it never publishes over
# it. Tags are checked while the next round is prepared, never while the learner waits (`prepare`
# lists them in chunks for checkers side by side, `finish-prepare` files the results): the tags of
# the decision points the next round's items rest on unless checked within TAG_FRESH_DAYS, and a
# rolling sweep of a fixed share of the whole set (ceil(N / sweep)), never-checked first, then the
# oldest; in a preparation before a progress review falls due, every tag not checked within
# TAG_REVIEW_DAYS instead, filed after the round is stashed. A tag found changed or superseded
# writes no erratum: the review's guideline-change check gets the teaching that rested on it
# (guideline_recheck). A superseded tag is never written back into the learner's blueprint: the
# record overlays it wherever the engine hands decision points to the author (ADR 0011).
#
# Central checks (issue #91, ADR 0013): the default blueprint's tags are checked once, in the repo,
# per supported region (templates/guideline_checks.json, kept by the repo's `maintain.py
# central-checks`; the engine only reads them), and ship with plugin updates. A learner's tag reads
# the newer of the shipped record and their own; the tags their blueprint shares with the default
# blueprint (same sub-topic id, same tag) are not swept per learner unless `config.guideline_sweeps`
# is "all" (the round's own items' tags are still checked when the newest record is older than
# TAG_FRESH_DAYS).
TEMPLATES_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "templates"
)
GUIDELINE_SEED = os.path.join(
    TEMPLATES_DIR, "guideline_checks.json"
)  # the central records (and the seed)
DEFAULT_BLUEPRINT_PATH = os.path.join(TEMPLATES_DIR, "blueprint.json")
CENTRAL_KIND = "guideline_checks_central"
CENTRAL_FALLBACK = "International"  # the set a region matching no set or family reads
GUIDELINE_STATUSES = ("current", "changed", "superseded", "uncertain")
TAG_FRESH_DAYS = 90  # a tag an item rests on, and the rolling sweep: not checked within this
TAG_REVIEW_DAYS = 30  # before a progress review: every tag not checked within this
SWEEP_DIVISORS = (12, 16)  # the rolling sweep checks ceil(N / sweep) tags; the default is the first
TAG_BRACKET_RE = re.compile(r"\[([^\[\]]+)\][ \t]*$")
TAG_LINE_RE = re.compile(r"^[ \t>*_`-]*Tag[ \t*_`]*:[ \t*_`]*(.+?)[ \t]*$", re.M | re.I)
TAG_CHUNK_MAX = 40  # tags per checker: a large sweep goes out in lists of 30 to 40
TAG_FILE_RE = re.compile(
    r"^(?:tag|review)_(?:checks|results)_\d+\.md$"
)  # in next/: the lists and their results
REVIEW_LOOKAHEAD_MIN = (
    7  # days: a review falling due within this (or the gap between rounds) is swept ahead
)


def point_tags(point):
    """The guideline tags a decision point ends with ([] when it has none)."""
    m = TAG_BRACKET_RE.search(point or "")
    return [t.strip() for t in m.group(1).split(";") if t.strip()] if m else []


def blueprint_tags(st):
    """{tag: decision points citing it}, over the sub-topics of the live topics, as the blueprint has them."""
    live = bp_live_topics(st)
    out = {}
    for info in bp_subtopics(st).values():
        if info["topic"] in live:
            for p in info.get("points") or []:
                for t in point_tags(p):
                    out[t] = out.get(t, 0) + 1
    return out


def guideline_records(doc):
    """{tag: record} of a records document."""
    return {
        r["tag"]: r
        for r in (doc or {}).get("records") or []
        if isinstance(r, dict) and r.get("tag")
    }


def new_guidelines(st):
    return {
        "v": 1,
        "kind": GUIDELINES_KIND,
        "gen": 0,
        "region": guideline_context(st)["guideline_region"],
        "sweep": SWEEP_DIVISORS[0],
        "updated": None,
        "records": [],
    }


def seeded_guidelines(st):
    """The records document a learner starts with: empty, since the shipped central records
    (central_guidelines) are read at every plan and never copied into it. `how` is "seeded" when a
    central set applies to the learner's region and holds a record of a tag their blueprint cites,
    else "new"."""
    doc = new_guidelines(st)
    central = central_guidelines(st)
    tags = blueprint_tags(st)
    return doc, "seeded" if any(t in tags for t in central["records"]) else "new"


# ---- the central records (issue #91)

_JSON_CACHE = {}


def cached_json(path):
    """A shipped template read once per process (keyed by path, size and mtime); {} when absent or unreadable."""
    try:
        s = os.stat(path)
    except OSError:
        return {}
    key = (os.path.abspath(path), s.st_size, s.st_mtime)
    if key not in _JSON_CACHE:
        try:
            with open(path, encoding="utf-8") as fh:
                _JSON_CACHE[key] = json.load(fh)
        except (OSError, ValueError):
            _JSON_CACHE[key] = {}
    return _JSON_CACHE[key]


def central_sets(doc):
    """{set name: set} of a central records document. A seed of the #90 shape (`regions` and
    `records` at the top) reads as one set."""
    if not isinstance(doc, dict):
        return {}
    if isinstance(doc.get("sets"), dict):
        return {k: v for k, v in doc["sets"].items() if isinstance(v, dict)}
    if doc.get("records") is not None:
        return {"Seed": {"regions": doc.get("regions") or [], "records": doc.get("records") or []}}
    return {}


def region_key(text):
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def central_set_for(region, doc):
    """The name of the central set that answers for a learner's guideline region. A region matches a
    set when it is one of the set's `regions` (case and spacing ignored); else a region written
    "<country>/<family>" (e.g. "Norway/Europe") matches by its last part, the family: the set of
    that name or with that alias. Any other region ("Japan") reads CENTRAL_FALLBACK, International:
    a central record says only whether a cited edition is current, and the round's own evidence
    check still grades against the learner's national guidance; their per-learner sweeps of the
    default blueprint's tags come only with guideline_sweeps "all". None only for a file without
    sets (or without the fallback set when nothing matched)."""
    sets = central_sets(doc)
    key = region_key(region)
    for name, s in sets.items():
        if key and key in {region_key(r) for r in s.get("regions") or []}:
            return name
    if "/" in key:
        fam = region_key(key.rsplit("/", 1)[1])
        for name, s in sets.items():
            if fam == region_key(name) or fam in {region_key(r) for r in s.get("regions") or []}:
                return name
    return CENTRAL_FALLBACK if CENTRAL_FALLBACK in sets else None


def default_pairs(path=None):
    """{(sub-topic id, tag)} of the default blueprint's live decision points: what the central records answer for."""
    bp = cached_json(path or DEFAULT_BLUEPRINT_PATH)
    if not bp:
        return set()
    if id(bp) not in _PAIRS_CACHE:
        try:
            st = {"blueprint": blueprint_shape(copy.deepcopy(bp))}
        except CmeError:
            return set()
        live = bp_live_topics(st)
        _PAIRS_CACHE[id(bp)] = (
            bp,
            {
                (sid, t)
                for sid, info in bp_subtopics(st).items()
                if info["topic"] in live
                for p in info.get("points") or []
                for t in point_tags(p)
            },
        )
    return _PAIRS_CACHE[id(bp)][1]


_PAIRS_CACHE = {}


def central_guidelines(st, path=None):
    """What the shipped central records hold for this learner: {"set": name or None, "records":
    {tag: record}, "updated", "covered": the learner's tags they answer for}. A tag is covered when
    the learner's blueprint cites it on a sub-topic that cites it in the default blueprint too (the
    same id): the learner's own areas, another specialty's blueprint and a tag an edited sub-topic
    added are not; a covered tag's successor down the central records' chain is covered too."""
    doc = cached_json(path or GUIDELINE_SEED)
    name = central_set_for(guideline_context(st)["guideline_region"], doc)
    if name is None:
        return {"set": None, "records": {}, "updated": None, "covered": set()}
    s = central_sets(doc)[name]
    idx = guideline_records(s)
    pairs = default_pairs()
    covered = set()
    for sid, info in bp_subtopics(st).items():
        for p in info.get("points") or []:
            for t in point_tags(p):
                if (sid, t) in pairs:
                    covered.add(t)
    covered |= {current_tag(t, idx) for t in covered}
    return {
        "set": name,
        "records": idx,
        "updated": s.get("updated") or doc.get("updated"),
        "covered": covered,
    }


def newest_record(recs):
    """Of one tag's records the one checked last (on a tie the later in `recs`). An amendment that an
    older one holds and it does not (earlier_change) goes with it, unless one of them took it back
    (`withdrawn`, file_tag_results) on or after that day. The records given are left as they are."""
    best = recs[0]
    for r in recs[1:]:
        if (r.get("last_checked") or "") >= (best.get("last_checked") or ""):
            best = r
    if best.get("status") not in ("current", "uncertain"):
        return best
    back = max((r.get("withdrawn") or "" for r in recs), default="")
    found = [c for c in map(earlier_change, recs) if c and c["since"] > back]
    out = {k: v for k, v in best.items() if k not in ("changed", "withdrawn")}
    if found:
        out["changed"] = max(found, key=lambda c: c["since"])
    if back:
        out["withdrawn"] = back
    return best if out == best else out


def newest_of(indexes):
    """{tag: newest_record} over several {tag: record}."""
    recs = {}
    for idx in indexes:
        for tag, r in idx.items():
            recs.setdefault(tag, []).append(r)
    return {tag: newest_record(rs) for tag, rs in recs.items()}


def newer_records(*indexes):
    """Per tag the record checked last ({tag: record}); on a tie the later index wins (the
    learner's); an amendment found stays with it (newest_record)."""
    return newest_of(indexes)


def effective_guidelines(st, doc, central=None):
    """The records a learner's install reads: per tag the newer of the shipped central record and
    their own (a plugin update bringing newer checks is never hidden by an older learner file, and a
    learner's newer check is never hidden by an older template). A copy: `doc` is left as it is."""
    central = central_guidelines(st) if central is None else central
    out = dict(doc or {}, records=None)
    idx = newer_records(central["records"], guideline_records(doc))
    out["records"] = [idx[t] for t in sorted(idx)]
    return out


def swept_pool(st, idx, central):
    """The tags this install sweeps (rolling and review), as tags cited now: every tag with
    guideline_sweeps "all", none with "off", and with "custom" (the default) those the central
    records do not cover."""
    mode = guideline_sweeps(st)
    if mode == "off":
        return set()
    tags = {current_tag(t, idx) for t in blueprint_tags(st)}
    if mode == "all":
        return tags
    covered = {current_tag(t, idx) for t in central["covered"]}
    return tags - covered


def merge_guidelines(docs):
    """Copies of the records document (the store's now, and as this job first read it) as one: the
    copy with the highest `gen` for the rest, and per tag the record checked last (newest_record)."""
    docs = [d for d in docs if isinstance(d, dict) and d.get("kind") == GUIDELINES_KIND]
    if not docs:
        return None
    out = copy.deepcopy(max(docs, key=lambda d: int(d.get("gen") or 0)))
    best = newest_of(guideline_records(d) for d in docs)
    out["records"] = [copy.deepcopy(best[t]) for t in sorted(best)]
    return out


def load_guidelines(work, info, st):
    """(records document, how) for this job: "job" (written in this job), "read" (the store's copy),
    "seeded" or "new" (the store has none yet); or (None, "not read") when the ledger says the store
    holds a records file newer than any copy this job has: it was not read, and is never published over.
    The store's copy is looked for at its place, under its bare name or by its content, and kept as
    first read (<work>/steps/0/), so a rebase that does not read it again still builds on it. A
    document kept for another guideline region counts as never checked (its overlays stay)."""
    own = in_work(work, os.path.join(PUBLISH_DIR, *GUIDELINES_PATH.split("/")))
    if own:
        return load_json(own), "job"
    store = info.get("store")
    found = (info.get("found") or {}).get(GUIDELINES_PATH)
    path = found if found and os.path.isfile(found) else store_copy_file(store, GUIDELINES_PATH)
    if not path and store and os.path.isdir(store):
        path = store_documents(store)[0].get(GUIDELINES_PATH)
    first = os.path.join(work, STEPS_DIR, "0", *GUIDELINES_PATH.split("/"))
    if path and not os.path.isfile(first):
        os.makedirs(os.path.dirname(first), exist_ok=True)
        shutil.copyfile(path, first)
    docs = []
    for p in dict.fromkeys(x for x in (path, first) if x and os.path.isfile(x)):
        with contextlib.suppress(CmeError):
            docs.append(load_json(p))
    doc, flag = merge_guidelines(docs), int(st.get("guidelines_gen") or 0)
    if doc is None:
        return (None, "not read") if flag else seeded_guidelines(st)
    if int(doc.get("gen") or 0) < flag:
        return None, "not read"
    region = guideline_context(st)["guideline_region"]
    if (doc.get("region") or "") != region:
        for r in doc.get("records") or []:
            r["last_checked"] = None
        doc["region"] = region
    return doc, "read"


NOT_READ = (
    "data/guidelines.json is in the store but was not read in this job: read it into the store copy "
    "(publishing.md) and run the command again"
)


def sweep_divisor(doc):
    try:
        n = int((doc or {}).get("sweep") or SWEEP_DIVISORS[0])
    except (TypeError, ValueError):
        n = SWEEP_DIVISORS[0]
    return min(max(n, SWEEP_DIVISORS[0]), SWEEP_DIVISORS[1])


def current_tag(tag, idx):
    """The tag a record says is cited now: the newest guideline down the chain of supersessions."""
    seen = set()
    while tag not in seen:
        seen.add(tag)
        r = idx.get(tag) or {}
        if r.get("status") != "superseded" or not r.get("superseded_by"):
            break
        tag = r["superseded_by"]
    return tag


def overlay_point(point, idx):
    """A decision point with each superseded tag replaced by the guideline that superseded it."""
    m = TAG_BRACKET_RE.search(point or "")
    if not m:
        return point
    tags = point_tags(point)
    new = list(dict.fromkeys(current_tag(t, idx) for t in tags))
    return point if new == tags else point[: m.start()] + "[%s]" % "; ".join(new)


def not_read_retry(rec):
    """Filed `not_read` once, not twice in a row (#660): due again at the next check, right after the
    never-checked tags. From the second in a row (`not_read_since` before `last_checked`) it backs
    off: due and sorted by its date like a tag read, so a site that always refuses the checker
    cannot hold the head of the list."""
    rec = rec or {}
    since = parse_date(rec.get("not_read_since"))
    return bool(rec.get("not_read")) and not (
        since and since < (parse_date(rec.get("last_checked")) or since)
    )


def tag_stale(rec, today, days):
    """Not checked within `days` (never checked counts as stale), or filed `not_read` once (#579,
    #660: not_read_retry)."""
    d = parse_date((rec or {}).get("last_checked"))
    return d is None or (today - d).days > days or not_read_retry(rec)


def record_age(rec, tag):
    """Oldest first: never checked, then a `not_read` retry (#579, #660), then by the day last
    checked, then by name."""
    rec = rec or {}
    d = rec.get("last_checked")
    return (0 if d is None else 1 if not_read_retry(rec) else 2, d or "", tag)


def tag_age(idx, tag):
    """record_age of the tag's record in `idx`."""
    return record_age(idx.get(tag), tag)


def due_tags(st, idx, today, items=(), kind="rolling", sweep=SWEEP_DIVISORS[0], pool=None):
    """The tags to check now, as (the items' tags, the sweep's), each sorted. The items' tags: those
    not checked within TAG_FRESH_DAYS. The rolling sweep: ceil(N / sweep) of the other tags not checked
    within TAG_FRESH_DAYS (N: the tags swept, so the quota does not shrink as tags become fresh),
    oldest first; the review sweep: every other tag not checked within TAG_REVIEW_DAYS. `pool`: the
    tags this install sweeps (swept_pool; None: every tag)."""
    tags = sorted({current_tag(t, idx) for t in blueprint_tags(st)})
    if pool is not None:
        tags = [t for t in tags if t in pool]
    mine = sorted({t for t in items if tag_stale(idx.get(t), today, TAG_FRESH_DAYS)})
    days = TAG_REVIEW_DAYS if kind == "review" else TAG_FRESH_DAYS
    rest = sorted(
        (t for t in tags if t not in mine and tag_stale(idx.get(t), today, days)),
        key=lambda t: tag_age(idx, t),
    )
    if kind != "review":
        rest = rest[: int(math.ceil(len(tags) / float(sweep)))]
    return mine, sorted(rest)


def plan_tags(plan):
    """The tags of the decision points the plan's items rest on (their sub-topics' points, as handed over)."""
    return sorted(
        {
            t
            for c in plan.get("items") or []
            for p in (c.get("subtopic") or {}).get("points") or []
            for t in point_tags(p)
        }
    )


def overlay_plan(plan, idx):
    """The records over the plan's decision points: a superseded tag is replaced by its successor, and
    each sub-topic whose tags have a record other than "current" gets `guidelines` (what the record
    says), so that the key and the kit cite the guideline in force. Returns the points changed."""
    changed = 0
    for c in plan.get("items") or []:
        sub = c.get("subtopic")
        if not sub or not sub.get("points"):
            continue
        new = [overlay_point(p, idx) for p in sub["points"]]
        changed += sum(1 for a, b in zip(new, sub["points"]) if a != b)
        notes = []
        for t in dict.fromkeys(t for p in sub["points"] for t in point_tags(p)):
            r = idx.get(t)
            if r and r.get("status") in ("changed", "superseded", "uncertain"):
                notes.append(
                    {
                        k: r.get(k)
                        for k in (
                            "tag",
                            "status",
                            "superseded_by",
                            "last_checked",
                            "note",
                            "source",
                        )
                    }
                )
        sub["points"] = new
        if notes:
            sub["guidelines"] = notes
    return changed


def tag_chunks(tags):
    """The tags split for checkers working side by side: ceil(n / TAG_CHUNK_MAX) lists of nearly equal
    size, in order (a large sweep in lists of 30 to 40)."""
    tags = sorted(tags)
    k = max(1, int(math.ceil(len(tags) / float(TAG_CHUNK_MAX))))
    size, extra = divmod(len(tags), k)
    out, at = [], 0
    for i in range(k):
        n = size + (1 if i < extra else 0)
        out.append(tags[at : at + n])
        at += n
    return [c for c in out if c]


def write_tag_list(path, st, idx, tags, today):
    """One list a checker works from (references/tag_check.md): one line per tag, sorted, with
    what its record says; the items' tags are not told apart from the sweep's."""
    ctx = guideline_context(st)
    lines = [
        "# Guideline tags to check",
        "",
        "Region: %s · Specialty: %s · Date: %s"
        % (ctx["guideline_region"], ctx["specialty"], iso(today)),
        "Brief: references/tag_check.md. Write one line per tag into the output file:",
        "`Tag: <tag> | current|changed|superseded|uncertain | <the newer guideline, or -> | <source link> | <note>`",
        "",
    ]
    for t in sorted(tags):
        r = idx.get(t) or {}
        lines.append(
            "- %s — %s"
            % (
                t,
                "last checked %s: %s" % (r["last_checked"], r.get("status"))
                if r.get("last_checked")
                else "never checked",
            )
        )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def write_tag_lists(folder, kind, st, idx, tags, today):
    """The tags in chunks (tag_chunks), each list <kind>_checks_<n>.md beside its results file
    <kind>_results_<n>.md; returns [{"list", "results"}] (absolute paths)."""
    out = []
    for n, chunk in enumerate(tag_chunks(tags), 1):
        lst = os.path.abspath(os.path.join(folder, "%s_checks_%d.md" % (kind, n)))
        write_tag_list(lst, st, idx, chunk, today)
        out.append(
            {
                "list": lst,
                "results": os.path.abspath(os.path.join(folder, "%s_results_%d.md" % (kind, n))),
            }
        )
    return out


def clear_tag_lists(folder):
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if TAG_FILE_RE.match(name):
                os.remove(os.path.join(folder, name))


def read_tag_results(paths):
    """The `Tag:` lines of several results files as one ({tag: result}, unreadable lines, files missing).
    A tag given a readable line by more than one file, or twice in one, is not returned and each of
    its lines counts as unreadable (#629): no record is written, so it stays due."""
    return read_tag_results_twice(paths)[:3]


def read_tag_results_twice(paths):
    """read_tag_results, and the tags it did not return for being named twice (sorted)."""
    lines, bad, missing = [], 0, 0
    for path in paths:
        if not os.path.isfile(path):
            missing += 1
            continue
        found, b = tag_result_lines(read_text(path))
        lines += found
        bad += b
    results, twice, named = settle_tag_lines(lines)
    return results, bad + twice, missing, named


# The text a checker brings back from the web (source, note) is shipped with the plugin and read by
# every install's assistant: it is kept to one line of plain text, with no markup and no control
# characters, so it can carry a finding but not a page or a hidden block (security review 2026-11-28).
TAG_SOURCE_MAX, TAG_NOTE_MAX, TAG_NAME_MAX = 300, 400, 80
MARKUP_RE = re.compile(r"<\s*[A-Za-z/!?]|`|\]\(|[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮⁠-⁤﻿]")
TAG_NAME_RE = re.compile(r"^[^\s|<>\[\]`*_][^|<>\[\]`]{0,%d}$" % (TAG_NAME_MAX - 1))


def plain_line(text, n):
    """One line of plain text, at most n characters: control and invisible characters dropped, an
    HTML tag's opening '<' made harmless, backticks and link brackets removed; None when empty."""
    if text is None:
        return None
    s = re.sub(r"[\x00-\x1f\x7f​-‏‪-‮⁠-⁤﻿]", " ", str(text))
    s = re.sub(r"<(\s*[A-Za-z/!?])", r"‹\1", s).replace("`", "'").replace("](", "] (")
    s = re.sub(r"\s+", " ", s).strip()
    return clip(s, n) or None


def tag_text_problem(value, n):
    """Why a record's source or note could not ship as it is (None when it can)."""
    if value is None:
        return None
    if not isinstance(value, str):
        return "is not text"
    if len(value) > n:
        return "is longer than %d characters" % n
    if MARKUP_RE.search(value):
        return "holds markup or control characters"
    return None


def parse_tag_results(text):
    """The checker's `Tag: <tag> | <status> | <superseded_by> | <source> | <note>` lines: ({tag: result},
    the number of lines that could not be read: an unknown status, "superseded" without its successor,
    or a tag or successor that is not a plain tag name). Source and note are made plain_line. A tag
    named on more than one readable line, the same result or not, is not returned and each of its
    lines counts as unreadable (#629): line order does not settle a checker contradicting itself."""
    found, bad = tag_result_lines(text)
    out, twice, _ = settle_tag_lines(found)
    return out, bad + twice


def settle_tag_lines(found):
    """({tag: result} of the tags with one line in `found`, the number of lines of the others, those
    other tags, sorted)."""
    n = {}
    for tag, _ in found:
        n[tag] = n.get(tag, 0) + 1
    twice = sorted(t for t, k in n.items() if k > 1)
    return {t: r for t, r in found if n[t] == 1}, sum(n[t] for t in twice), twice


def tag_result_lines(text):
    """[(tag, result)] of the readable `Tag:` lines of a text, in order, and the unreadable count."""
    out, bad = [], 0
    for m in TAG_LINE_RE.finditer(text or ""):
        cells = [c.strip().strip("`*_").strip() for c in m.group(1).split("|")]
        cells += [""] * (5 - len(cells))
        tag, status, by = cells[0], cells[1].lower(), cells[2]
        by = None if by.lower() in KEY_EMPTY else by
        if (
            not tag
            or status not in GUIDELINE_STATUSES
            or (status == "superseded" and (not by or by == tag))
        ):
            bad += 1
            continue
        if not TAG_NAME_RE.match(tag) or (status == "superseded" and not TAG_NAME_RE.match(by)):
            bad += 1
            continue
        result = {
            "status": status,
            "superseded_by": by if status == "superseded" else None,
            "source": plain_line(
                cells[3] if cells[3].lower() not in KEY_EMPTY else None, TAG_SOURCE_MAX
            ),
            "note": plain_line(" | ".join(c for c in cells[4:] if c) or None, TAG_NOTE_MAX),
        }
        out.append((tag, result))
    return out, bad


# A `current` rests a tag for 90 days, so it rests on a page the checker read (#504; the learner's
# filing and the central one share this rule, #579). A line whose source is missing, marked `search:`
# (seen in a search result only) or `blocked:` (fetched, but refused, a login or a bot check), or
# whose note says the page was not read, is filed `uncertain` and marked `not_read`: due again at the
# next check, right after the never-checked tags; from the second in a row it is due and sorted by its
# date (not_read_retry, #660). A `changed` or `superseded` is never downgraded.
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


def tag_not_read(result):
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


def downgrade_not_read(result):
    """(the line as filed, why): a `current` on no page read filed `uncertain`, its note saying why
    (#504); any other line as it is, with why None."""
    why = tag_not_read(result)
    if not why:
        return result, None
    note = "Not read (%s)%s" % (why, ": " + result["note"] if result.get("note") else ".")
    return dict(result, status="uncertain", note=plain_line(note, TAG_NOTE_MAX)), why


def mark_not_read(rec, old, today):
    """Mark a record filed `not_read` today, `not_read_since` the first day of this run of `not_read`
    filings: kept from `old` (the record before) when it was `not_read` too, else today (#660)."""
    old = old or {}
    rec["not_read"] = True
    first = (old.get("not_read_since") or old.get("last_checked")) if old.get("not_read") else None
    rec["not_read_since"] = first or iso(today)


# The one way to take back a `changed` found in error: a `current` line, with a page read, whose note
# begins so. An ordinary `current` says only that nothing is newer since the last check.
WITHDRAWN_RE = re.compile(r"^finding withdrawn\b", re.I)


def earlier_change(rec):
    """The amendment in place last found on a record's tag ({"since", "source", "note"}), whether its
    status says so now or a later check answered otherwise (`changed`, kept by file_tag_results);
    None when there was none, it was taken back (WITHDRAWN_RE), or its day is not known."""
    rec = rec or {}
    found = rec.get("changed")
    if rec.get("status") == "changed":
        found = {
            "since": rec.get("since") or rec.get("last_checked"),
            "source": rec.get("source"),
            "note": rec.get("note"),
        }
    return found if isinstance(found, dict) and found.get("since") else None


def file_tag_results(st, doc, results, today, base=None):
    """The checker's results into the records, each checked today. A tag found changed or superseded
    keeps `since`, the day that finding was first made (the review's queue of teaching to re-check
    counts the rounds held before it: guideline_recheck). A tag found changed that a later check calls
    current (nothing newer since that check) or uncertain keeps the finding in `changed`
    (earlier_change): the teaching from before it is still to be re-checked; a `current` whose note
    begins "finding withdrawn" takes it back, and `withdrawn` keeps that day. A superseded tag's successor gets a record
    of its own (current, checked today) unless the results say otherwise or it has one already, in
    `doc` or in `base` (#570: a successor checked before keeps its status and its `since`). Nothing is written into the
    ledger: whether earlier teaching is wrong is decided at the review, point by point. `base`: the
    records read before (the effective ones, with the central records), for the day of a finding
    already made; only `doc` is written. A `current` on no page read is filed `uncertain` and marked
    `not_read` (downgrade_not_read, #579). Returns the counts by status."""
    idx = guideline_records(doc)
    before = guideline_records(base) if base is not None else idx
    counts = {s: 0 for s in GUIDELINE_STATUSES}
    for tag in sorted(results):
        (r, why), old = downgrade_not_read(results[tag]), before.get(tag) or idx.get(tag) or {}
        rec = {
            "tag": tag,
            "last_checked": iso(today),
            "status": r["status"],
            "superseded_by": r["superseded_by"],
            "source": r["source"],
            "note": r["note"],
        }
        if why:
            mark_not_read(rec, old, today)
        if r["status"] in ("changed", "superseded"):
            same = (
                old.get("status") == r["status"] and old.get("superseded_by") == r["superseded_by"]
            )
            rec["since"] = old.get("since") if same and old.get("since") else iso(today)
        elif r["status"] == "current" and WITHDRAWN_RE.match(r["note"] or ""):
            rec["withdrawn"] = iso(today)
        elif earlier_change(old):
            rec["changed"] = earlier_change(old)
        if old.get("withdrawn"):
            rec.setdefault("withdrawn", old["withdrawn"])
        idx[tag] = rec
        counts[r["status"]] += 1
        by = rec["superseded_by"]
        if by and by not in results and by not in idx and by not in before:  # its own kept (#570)
            idx[by] = {
                "tag": by,
                "last_checked": iso(today),
                "status": "current",
                "superseded_by": None,
                "source": rec["source"],
                "note": "Replaces %s." % tag,
            }
    doc["records"] = [idx[t] for t in sorted(idx)]
    return counts


def guideline_recheck(st, doc):
    """The review's queue for its guideline-change check (review_guideline_check.md), derived from the
    records and the rounds, never stored: for each tag found changed (also when checked again since:
    earlier_change) or superseded, the rounds held
    before that finding (`since`) with items on a sub-topic citing it (as the blueprint cites it, or
    down a chain of supersessions), and their teaching points not checked since. A round of an earlier
    period keeps no teaching points in the ledger: it is listed with `points` null (its session
    document holds them)."""
    idx = guideline_records(doc)
    raw = blueprint_tags(st)
    subs = bp_subtopics(st)
    checks = st["teaching_point_checks"]
    out = []
    for tag in sorted(idx):
        rec = idx[tag]
        if not rec.get("last_checked"):
            continue
        if rec.get("status") != "superseded":
            if not earlier_change(rec):
                continue
            rec = dict(earlier_change(rec), status="changed")
        since = rec.get("since") or rec["last_checked"]

        def cites(t, tag=tag):
            seen = set()
            while t not in seen:
                if t == tag:
                    return True
                seen.add(t)
                r = idx.get(t) or {}
                if r.get("status") != "superseded" or not r.get("superseded_by"):
                    return False
                t = r["superseded_by"]
            return False

        on = {
            sid
            for sid, info in subs.items()
            if any(cites(t) for p in info.get("points") or [] for t in point_tags(p) if t in raw)
        }
        rounds = []
        for s in st["previous"] + st["sessions"]:
            if not (s.get("date") and s["date"] < since):
                continue
            if not any(it.get("subtopic") in on for it in s.get("items") or []):
                continue
            if "key_learning" in s:
                points = [
                    {"id": "%s.%d" % (s["id"], i + 1), "point": k}
                    for i, k in enumerate(s.get("key_learning") or [])
                    if ((checks.get("%s.%d" % (s["id"], i + 1)) or {}).get("checked") or "") < since
                ]
                if not points:
                    continue
            elif s.get("points") and all(
                ((checks.get("%s.%d" % (s["id"], i + 1)) or {}).get("checked") or "") >= since
                for i in range(s["points"])
            ):
                continue  # an earlier period's, each of its points checked since (to_previous)
            else:
                points = None
            rounds.append({"session": s.get("id"), "date": s.get("date"), "points": points})
        if rounds:
            out.append(
                {
                    "tag": tag,
                    "status": rec["status"],
                    "superseded_by": rec.get("superseded_by"),
                    "since": since,
                    "note": rec.get("note"),
                    "source": rec.get("source"),
                    "rounds": rounds,
                }
            )
    return out


def guideline_summary(st, doc, how, today):
    """What the records say of the blueprint's tags now (counts; the tags changed, superseded or
    uncertain by name; the teaching to re-check): for the progress review and `tag-checks`. Read
    with the shipped central records (effective_guidelines); `central` says which set answers for
    the learner's region, how many tags it covers and when it was updated, and `sweeps` which tags
    this install sweeps (the review sweep's count is of those only)."""
    central = central_guidelines(st)
    doc = effective_guidelines(st, doc, central)
    idx = guideline_records(doc)
    raw = blueprint_tags(st)
    tags = sorted({current_tag(t, idx) for t in raw})
    pool = swept_pool(st, idx, central)
    covered = {current_tag(t, idx) for t in central["covered"]}
    recs = [idx[t] for t in tags if t in idx]

    def named(s):
        return [
            {k: idx[t].get(k) for k in ("tag", "superseded_by", "last_checked", "note", "source")}
            for t in sorted(set(raw) | set(tags))
            if (idx.get(t) or {}).get("status") == s and (s == "superseded" or t in tags)
        ]

    div = sweep_divisor(doc)
    return {
        "records": how,
        "tags": len(tags),
        "never_checked": sum(1 for t in tags if not (idx.get(t) or {}).get("last_checked")),
        "checked_within_30_days": sum(
            1 for t in tags if not tag_stale(idx.get(t), today, TAG_REVIEW_DAYS)
        ),
        "not_checked_90_days": sum(1 for t in tags if tag_stale(idx.get(t), today, TAG_FRESH_DAYS)),
        "review_sweep_due": sum(
            1 for t in tags if t in pool and tag_stale(idx.get(t), today, TAG_REVIEW_DAYS)
        ),
        "sweeps": guideline_sweeps(st),
        "swept": len(pool & set(tags)),
        "central": {
            "set": central["set"],
            "covered": len(covered & set(tags)),
            "updated": central["updated"],
        },
        "by_status": {
            s: sum(1 for r in recs if r.get("status") == s and r.get("last_checked"))
            for s in GUIDELINE_STATUSES
        },
        "sweep": "1/%d" % div,
        "rolling_quota": int(math.ceil(len(pool) / float(div))) if pool else 0,
        "superseded": named("superseded"),
        "changed": named("changed"),
        "uncertain": named("uncertain"),
        "teaching_to_recheck": guideline_recheck(st, doc),
        "updated": doc.get("updated"),
    }


def review_lookahead(st):
    """How far ahead the preparation looks for a progress review falling due, so that the review sweep
    runs in a preparation before it: the learner's expected gap between rounds (from their target
    rounds a week), at least REVIEW_LOOKAHEAD_MIN days."""
    try:
        per_week = float(st["config"]["target_sessions_per_week"] or 0)
    except (TypeError, ValueError):
        per_week = 0
    gap = int(math.ceil(7 / per_week)) if per_week > 0 else REVIEW_LOOKAHEAD_MIN
    return max(REVIEW_LOOKAHEAD_MIN, gap)


def prepare_tag_checks(work, info, st, plan, today, folder):
    """`prepare`: the records over the plan (overlay_plan) and the lists of tags to check while the round
    is prepared, in chunks of at most TAG_CHUNK_MAX, one checker each: with the round
    (next/tag_checks_<n>.md), the items' tags and the rolling sweep; when a progress review falls due
    within review_lookahead days, the items' tags with the round and the review sweep apart
    (next/review_checks_<n>.md), filed after the round is stashed. Notes it in the plan (`tag_checks`);
    returns what `prepare` prints (counts and paths only), or None for a blueprint without tags."""
    clear_tag_lists(folder)
    if not blueprint_tags(st):
        return None
    central = central_guidelines(st)
    doc, how = load_guidelines(work, info, st)
    if doc is None:  # the shipped records still overlay the plan; nothing is checked or filed
        overlay_plan(plan, central["records"])
        plan["tag_checks"] = {"count": 0, "skipped": "not read"}
        return {"count": 0, "skipped": NOT_READ}
    idx = guideline_records(effective_guidelines(st, doc, central))
    overlaid = overlay_plan(plan, idx)
    ahead = review_lookahead(st)
    kind = "review" if review_status(st, today + dt.timedelta(days=ahead))[0] else "rolling"
    mine, sweep = due_tags(
        st, idx, today, plan_tags(plan), kind, sweep_divisor(doc), swept_pool(st, idx, central)
    )
    with_round = sorted(set(mine) | set(sweep)) if kind == "rolling" else mine
    review = sweep if kind == "review" else []
    checkers = write_tag_lists(folder, "tag", st, idx, with_round, today) if with_round else []
    later = write_tag_lists(folder, "review", st, idx, review, today) if review else []
    plan["tag_checks"] = {
        "count": len(with_round),
        "kind": kind,
        "items": mine,
        "overlaid": overlaid,
        "lists": [os.path.basename(c["list"]) for c in checkers],
        "review_count": len(review),
        "review_lists": [os.path.basename(c["list"]) for c in later],
    }
    return {
        "count": len(with_round),
        "kind": kind,
        "records": how,
        "checkers": checkers,
        "review_count": len(review),
        "review_checkers": later,
        "sweeps": guideline_sweeps(st),
        "central": central["set"],
    }


def round_tag_results(folder, asked):
    """The results files of the lists checked with the round (the plan's `tag_checks.lists`)."""
    return [
        os.path.join(folder, n.replace("_checks_", "_results_")) for n in asked.get("lists") or []
    ]


def stats_guidelines(work, info, st, today):
    if not blueprint_tags(st):
        return None
    doc, how = load_guidelines(work, info, st)
    return (
        guideline_summary(st, doc, how, today)
        if doc is not None
        else {"records": how, "say": NOT_READ}
    )
