# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The round's clock (issue #47)."""

import datetime as dt
import hashlib
import json
import os
import re

from .bank_place import BANK_PAGE, own_bank
from .claims_bundle import bundle_header, claims_bundle_path
from .keys import parse_key_headers, parse_rubrics
from .mending import CONCEPT_FAULT, ENGINE_SEND_BACK, ITEM_SEND_BACK
from .network import page_text, page_text_lines
from .record import position_for_round, standing_positions
from .round_text import ANSWER_RE
from .scheduling import evidence_depth, sibling_of
from .store import NEUTRAL, commit
from .themed_blocks import round_timing
from .usage import claims_first, speed_settings, usage_mode
from .utilities import (
    CmeError,
    die,
    iso,
    load_json,
    load_json_arg,
    now_ts,
    parse_date,
    parse_stamp,
    read_text,
    save_json,
    today_from,
)
from .work import (
    CHECKED_FILES,
    FEEDBACK_FILE,
    FEEDBACK_QUESTIONS_FILE,
    NEXT_DIR,
    PLAN_FILE,
    SEALED_FILES,
    STAGE2_FILE,
    TIMES_FILE,
    current_ledger,
    in_work,
    job,
    job_round,
    job_session,
    text_file,
    work_info,
)

# ---------------------------------------------------------------- the round's clock (issue #47)
#
# Nobody types a time. Every command of a round that the protocol already runs notes when it
# ran in <work>/times.json: `start` (the learner asked for a round; with a prepared round the
# first part goes out with it), `present` of the first part (a round written now: it goes out
# then), `answer` (a message from the learner arrived), `save` and `close` (the reflection
# arrived). What the assistant sent in between is timed by the file it writes "exactly as
# sent" straight after sending (feedback_questions.md, stage2.md, feedback.md): the next
# command notes the file's own time, once. `sent` sets such a time by hand, and `--at` gives
# any of these commands another time than now (tests, a step filed late).

SENT_PARTS = ("questions", "questions_feedback", "case", "stage2", "feedback", "close")
SENT_FILES = (
    ("questions_feedback", FEEDBACK_QUESTIONS_FILE),
    ("stage2", STAGE2_FILE),
    ("feedback", FEEDBACK_FILE),
)


def stamp_time(at):
    """The time a stamp gets: now, or `--at` (which must be an ISO time)."""
    if at is None:
        return now_ts()
    t = parse_stamp(at)
    if not t:
        die("--at must be an ISO time such as 2026-11-26T08:15:00Z, not %r" % at)
    return t.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_times(work):
    path = os.path.join(work, TIMES_FILE)
    try:
        doc = load_json(path) if os.path.isfile(path) else {}
    except CmeError:
        doc = {}
    doc = doc if isinstance(doc, dict) else {}
    if not isinstance(doc.get("stamps"), list):
        doc["stamps"] = []
    return doc


def note_sent_files(work, doc, before=None):
    """Note, once each, when the messages filed "exactly as sent" went out: the file's own
    time (never later than `before`, the step being stamped now), with its length in words."""
    have = {e.get("what") for e in doc["stamps"]}
    for part, name in SENT_FILES:
        path = in_work(work, name)
        if not path or "sent:" + part in have:
            continue
        t = dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc).replace(
            microsecond=0
        )
        limit = parse_stamp(before) if before else None
        if limit and t > limit:
            t = limit
        doc["stamps"].append(
            {
                "what": "sent:" + part,
                "at": t.isoformat().replace("+00:00", "Z"),
                "words": len(read_text(path).split()),
                "from": name,
            }
        )


def stamped(work, what, at=None, once=False):
    """The work folder's times with step `what` noted (now, or at `at`), and when the files
    written as sent went out; not written yet (a command that fails leaves no trace). `once`:
    a step that is run again keeps its first time. With `--at` the sent files are not timed by
    their own clock: use `sent --at`."""
    doc = read_times(work)
    when = stamp_time(at)
    if at is None:
        note_sent_files(work, doc, when)
    if not (once and any(e.get("what") == what for e in doc["stamps"])):
        doc["stamps"].append({"what": what, "at": when})
    return doc


def stamp(work, what, at=None, once=False):
    """Note step `what` in the work folder's times.json; returns the time it has there."""
    doc = stamped(work, what, at, once)
    save_json(doc, os.path.join(work, TIMES_FILE))
    return [e["at"] for e in doc["stamps"] if e.get("what") == what][0 if once else -1]


def start_times(work, session, first_block, sent, at=None):
    """A round starts: a new times.json for it. `first_block`: the part that goes out first;
    `sent`: it goes out with this very command (a prepared round)."""
    when = stamp_time(at)
    stamps = [{"what": "start", "at": when}] + (
        [{"what": "sent:" + first_block, "at": when}] if sent else []
    )
    save_json(
        {"session": session, "first_block": first_block, "stamps": stamps},
        os.path.join(work, TIMES_FILE),
    )
    return when


OPENING_MAX = 1800  # seconds: a longer way to the start was a pause, not a wait


def note_opening(work, asked, offset, prepared):
    """A round's start (`turn --store`): `asked`, when the learner's message came (their local time,
    at `offset` hours from UTC; None without either: not known), and whether the round lay
    `prepared`, kept beside the stamps for `opening_wait`. Not a stamp of its own: a round's minutes
    run from `start`, as they always have."""
    doc, t = read_times(work), parse_stamp(asked) if offset is not None else None
    when = stamp_time((t - dt.timedelta(hours=offset)).isoformat()) if t else None
    doc["opening"] = {"asked": when, "prepared": bool(prepared)}
    save_json(doc, os.path.join(work, TIMES_FILE))


def opening_wait(doc):
    """{"asked_seconds", "typed_seconds"} of the round's opening, each only when known. `asked_seconds`:
    from the learner's message to `start`; the app gives the minute, so it runs up to 59 s long.
    `typed_seconds`: from `start` to the first message filed as sent, for a prepared round (one written
    now has its writing in between). A first message filed late, at its print time, gives none."""
    op = doc.get("opening")
    if not isinstance(op, dict):
        return None
    first = "sent:%s" % (doc.get("first_block") or "questions")
    start = next(
        (parse_stamp(e.get("at")) for e in doc["stamps"] if e.get("what") == "start"), None
    )
    sent = next(
        (parse_stamp(e.get("at")) for e in doc["stamps"] if e.get("what") == first and e.get("by")),
        None,
    )
    out = {}
    for name, a, b in (
        ("asked_seconds", parse_stamp(op.get("asked")), start),
        ("typed_seconds", start if op.get("prepared") else None, sent),
    ):
        gap = int((b - a).total_seconds()) if a and b else 0
        if 0 < gap <= OPENING_MAX:
            out[name] = gap
    return out or None


def measured_time(doc, sid):
    """The round's measured time (round_timing) from the work folder's stamps `doc`, or None
    when they are not this round's (a reflection given in a later session) or no answer was
    filed as the round went (nothing then says when the learner's messages arrived)."""
    if not sid or doc.get("session") != sid:
        return None
    if not any(str(e.get("what")).startswith("answer:") for e in doc["stamps"]):
        return None
    measured = round_timing(doc["stamps"])
    opening = opening_wait(doc)
    if measured and opening:
        measured["timing"]["opening"] = opening
    return measured


def note_close_wait(sess, times):
    """The close's wait on the session entry `sess` (#922): its message went out after `close` had filed
    the round's time, so `usage-note`, which runs once it has, files `waits_outside` again. Nothing
    else of the time is touched, and nothing at all where the clock is not this round's."""
    measured = measured_time(times, sess.get("id"))
    outside = measured["timing"].get("waits_outside") if measured else None
    if outside and isinstance(sess.get("timing"), dict):
        sess["timing"]["waits_outside"] = outside


def cmd_sent(args):
    """Note when a message went out, for a part the engine cannot time itself (no file written
    as sent, or the file written late). Replaces the time taken from the file."""
    if not os.path.isdir(args.work):
        die("work folder not found: %s" % args.work)
    doc = read_times(args.work)
    what = "sent:" + args.part
    if any(e.get("what") == what and e.get("open") for e in doc["stamps"]):  # (#928)
        die(
            "the %s is going out in pieces and is not complete: its time is kept piece by piece. Go on "
            "with `turn`, which says what is still to be sent" % args.part.replace("_", " ")
        )
    doc["stamps"] = [e for e in doc["stamps"] if e.get("what") != what]
    e = {
        "what": what,
        "at": stamp_time(args.at),
        "by": "sent",
    }  # said to be out, not only printed (#140)
    name = dict(SENT_FILES).get(args.part)
    if name and in_work(args.work, name):
        e["words"] = len(read_text(in_work(args.work, name)).split())
    doc["stamps"].append(e)
    save_json(doc, os.path.join(args.work, TIMES_FILE))
    print(json.dumps({"ok": True, "sent": args.part, "at": e["at"]}, ensure_ascii=False))


def answer_blocks(path):
    """[(part, text)] of an answers file, in the order they were added."""
    if not path or not os.path.isfile(path):
        return []
    return [(name, body.strip()) for name, body in ANSWER_RE.findall(read_text(path))]


def part_keys(work, part):
    """The key headers of the items whose answers `part` completes, in the order written, with
    their rubrics and the ledger they are graded against: (headers, rubrics, ledger), or None.
    Only for a part whose sealed file may now be opened: the questions, and the case once its
    last answer is in (`case` for a one-step case, `final` for an unfolding one)."""
    name = {"questions": SEALED_FILES[0], "final": SEALED_FILES[1], "case": SEALED_FILES[1]}.get(
        part
    )
    sealed, info = in_work(work, name) if name else None, work_info(work)
    if not sealed or not info:
        return None
    if part == "case":
        plan_path = in_work(work, PLAN_FILE)
        fmt = (load_json(plan_path) if plan_path else {}).get("case_format")
        if fmt != "discriminate":  # an unfolding case stays sealed until its final answers
            return None
    try:
        st, _ = current_ledger(work, info)
        text = read_text(sealed)
        headers = parse_key_headers(text, name)[0]
        rubrics = parse_rubrics(text, name)[0]
    except (CmeError, OSError):
        return None
    headers = {
        k: h
        for k, h in headers.items()
        if not h.get("_bad") and (k == "case") == (name == SEALED_FILES[1])
    }
    return headers, rubrics, st


def answer_depth(work, part, today=None, keys=None):
    """What the examiner grades with for each item whose answers this part completes, by key id:
    its evidence depth ({"Q1": {"level", "name", "in_a_row"}}, evidence_depth.md) and the
    learner's position notes on its topic ({"Q1": [{"id", "point", "text", "set"}]},
    standards_positions.md rule 12). Read from the key headers and the ledger as it stands before the
    round is recorded. Returns (depth, positions), each None where there is nothing to say (no
    job open here, no key headers, the ladder turned off, no note): filing an answer never
    fails over it."""
    keys = keys or part_keys(work, part)
    if not keys:
        return None, None
    headers, _, st = keys
    out, notes = {}, {}
    for kid, h in headers.items():
        d = evidence_depth(
            st, h.get("topic"), h.get("aspect"), bool(h.get("retests")), h.get("subtopic")
        )
        if d:
            out[kid] = d
        held = (
            standing_positions(st, today or dt.date.today(), h.get("topic"))
            if h.get("topic")
            else []
        )
        if held:
            notes[kid] = [position_for_round(p) for p in held]
    return out or None, notes or None


def answer_siblings(keys):
    """For each item whose answers a part completes and that names a sub-topic: the sibling
    sub-topic of its topic answered last time ({"Q1": {"subtopic", "label", "date", "session",
    "mastery"}}), for the feedback's sibling line (feedback_live.md §4.2); None when none has one."""
    if not keys:
        return None
    headers, _, st = keys
    out = {kid: sibling_of(st, h.get("topic"), h.get("subtopic")) for kid, h in headers.items()}
    return {k: v for k, v in out.items() if v} or None


# ---------------------------------------------------------------- a round's usage (issue #669)
#
# What a round cost, so that rounds can be compared over time and across the presets: the
# session entry's optional `usage` (references/state_usage.md §1.3). Two kinds of figure, kept
# apart. `host`: what the app reports of the conversation (requests and tokens, the model, the
# helpers'), given to `usage-note` by whoever can see it; never estimated. `engine`: proxies the
# engine knows itself, noted by `turn` in times.json as the round goes (`load`): the words of
# the messages given to `turn --sent`, the bytes of the reference files `next.read` named (each
# file once a phase) and the helpers `next.helpers` asked for, per phase. `close` files the
# engine's part as it stands then; `usage-note` files the host's and the engine's again later
# (the close message and the preparation are counted only then). The helpers' tokens (#712): the
# figure each finished helper's result gave, handed to the next `turn` call (`--helper-tokens
# ID=N`, the id `next.helpers` gave it), noted in `load` under that call's phase by that id, so
# that a call run again notes it once (#730), and filed as the host's `helpers`, every round.
#
# What each helper of a preparation did (#921; references/state_usage_prepared.md): `turn --prepare`
# notes in next/prep_cost.json when a call first asked for a helper, its role and why, and when a
# call handed in its tokens; finish-prepare notes why the round went back, as counts per kind. The
# prepared round carries roles, reasons, minutes and counts alone: an id, a host, a file or a word
# of the round never leaves that file. What is not known is left out, never estimated.

USAGE_PHASES = ("start", "questions", "case", "close", "preparation")
USAGE_COUNTS = ("requests", "input", "cache_read", "cache_write", "output")
USAGE_HELPER_KEYS = ("count", "tokens")
USAGE_HELPER_LOAD = (
    "helpers_done",
    "helper_tokens",
)  # times.json `load` before #730: (count, tokens)
USAGE_HELPER_NAMED = "helper_figures"  # times.json `load`: {helper's name: tokens} (#730)
USAGE_NOTE_MAX = 200  # the host's `note`: why the main conversation's figures are blank (#730)
USAGE_ENGINE = ("words_sent", "messages_sent", "reference_bytes", "helpers_started")
USAGE_MODEL_MAX = 80
USAGE_RECORD = ("filed", "settings", "engine", "host", "prepared")
USAGE_COPIES = ("as_sent", "typed", "mended")  # times.json `copies` (turn_copies.py, #705)
USAGE_BANK = ("came", "missing")  # times.json `bank`: was it there to search while grading (#913)
PREP_COST_FILE = "prep_cost.json"  # in next/: when the preparation began, its helpers' figures
PREP_COUNTS = ("minutes", "helpers", "tokens")  # the totals (#913)
PREP_DEMANDS = (
    "demands",
    "actions",
    "optional",
    "wrong",
    "sent_back",
)  # what the checker ruled on (#940)
HELPER_ROLES = ("author", "checker", "tag_checker")
HELPER_REASONS = ("first_writing", "first_check", "revision", "recheck", "retry")
# why a round goes back, once: the item check's kinds that send back, what is wrong with a claim or a
# key, and what the lint, the tag check and the cards' and figures' check find
SENT_BACK_KINDS = (
    ITEM_SEND_BACK
    + ENGINE_SEND_BACK
    + (CONCEPT_FAULT,)
    + ("claim_changed", "claim_overstated", "claim_clash", "claim_unread", "claim_not_verified")
    + ("key_contradicted", "key_header", "kit", "guideline_tag", "card", "figure")
    + ("unit", "abbreviation", "time_anchor", "known_fact", "judgement_card")
)
PAGE_TEXT = ("reads", "held", "printed", "not_counted")
USAGE_SETTINGS = ("usage", "claims_first", "helpers")


def _count(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def usage_host_problems(host, where="usage"):
    """What in a host record does not have its shape: plain sentences, [] when it fits. Every
    part is optional: the counts (USAGE_COUNTS, whole numbers ≥ 0), `model` (text), `phases`
    ({phase: {count: n}}, a phase of USAGE_PHASES), `helpers` ({"count", "tokens", "model",
    "phases": {phase: {"count", "tokens"}}}) and `note` (text: why the counts are blank)."""
    if not isinstance(host, dict):
        return ["%s is not an object" % where]
    out = []
    allowed = USAGE_COUNTS + ("model", "phases", "helpers", "note")
    for k, v in host.items():
        if k not in allowed:
            out.append("%s.%s is not a usage field (%s)" % (where, k, ", ".join(allowed)))
        elif k in USAGE_COUNTS and not _count(v):
            out.append("%s.%s is not a whole number of 0 or more" % (where, k))
        elif k == "model" and not (isinstance(v, str) and 0 < len(v.strip()) <= USAGE_MODEL_MAX):
            out.append("%s.model is not a model's name" % where)
        elif k == "note" and not (
            isinstance(v, str) and 0 < len(v.strip()) <= USAGE_NOTE_MAX and "\n" not in v
        ):
            out.append("%s.note is not a line of %d characters at most" % (where, USAGE_NOTE_MAX))
    phases = host.get("phases")
    if phases is not None and not isinstance(phases, dict):
        out.append("%s.phases is not an object" % where)
    for ph, counts in (phases or {}).items() if isinstance(phases, dict) else ():
        if ph not in USAGE_PHASES:
            out.append("%s.phases.%s is not a phase (%s)" % (where, ph, ", ".join(USAGE_PHASES)))
        elif not isinstance(counts, dict):
            out.append("%s.phases.%s is not an object" % (where, ph))
        else:
            out += [
                "%s.phases.%s.%s is not a whole number of 0 or more" % (where, ph, k)
                if k in USAGE_COUNTS
                else "%s.phases.%s.%s is not a usage count" % (where, ph, k)
                for k, v in counts.items()
                if k not in USAGE_COUNTS or not _count(v)
            ]
    helpers = host.get("helpers")
    if helpers is not None and not isinstance(helpers, dict):
        out.append("%s.helpers is not an object" % where)
    elif isinstance(helpers, dict):
        for k, v in helpers.items():
            if k == "model":
                if not (isinstance(v, str) and 0 < len(v.strip()) <= USAGE_MODEL_MAX):
                    out.append("%s.helpers.model is not a model's name" % where)
            elif k == "phases":
                out += helper_phase_problems(v, where + ".helpers.phases")
            elif k not in USAGE_HELPER_KEYS:
                out.append("%s.helpers.%s is not count, tokens, model or phases" % (where, k))
            elif not _count(v):
                out.append("%s.helpers.%s is not a whole number of 0 or more" % (where, k))
    return out


def helper_phase_problems(phases, where):
    """What in the helpers' figures per phase ({phase: {"count", "tokens"}}) does not fit."""
    if not isinstance(phases, dict):
        return ["%s is not an object" % where]
    out = []
    for ph, counts in phases.items():
        if ph not in USAGE_PHASES:
            out.append("%s.%s is not a phase (%s)" % (where, ph, ", ".join(USAGE_PHASES)))
        elif not isinstance(counts, dict):
            out.append("%s.%s is not an object" % (where, ph))
        else:
            out += [
                "%s.%s.%s is not a whole number of 0 or more" % (where, ph, k)
                if k in USAGE_HELPER_KEYS
                else "%s.%s.%s is not count or tokens" % (where, ph, k)
                for k, v in counts.items()
                if k not in USAGE_HELPER_KEYS or not _count(v)
            ]
    return out


def usage_problems(rec, where="usage"):
    """What in a session's stored `usage` does not have its shape (validate): [] when it fits."""
    if not isinstance(rec, dict):
        return ["%s is not an object" % where]
    out = [
        "%s.%s is not a usage field (%s)" % (where, k, ", ".join(USAGE_RECORD))
        for k in rec
        if k not in USAGE_RECORD
    ]
    if "filed" in rec and not (isinstance(rec["filed"], str) and parse_date(rec["filed"])):
        out.append("%s.filed is not a date" % where)
    out += usage_host_problems(rec["host"], where + ".host") if "host" in rec else []
    eng = rec.get("engine")
    if eng is not None and not isinstance(eng, dict):
        out.append("%s.engine is not an object" % where)
    for k, v in (eng or {}).items() if isinstance(eng, dict) else ():
        if k == "bank":
            if v not in USAGE_BANK:
                out.append("%s.engine.bank is not %s" % (where, " or ".join(USAGE_BANK)))
        elif k == "copies":
            if not isinstance(v, dict) or not all(
                x in USAGE_COPIES and _count(n) for x, n in v.items()
            ):
                out.append("%s.engine.copies holds what it should not" % where)
        elif k not in USAGE_ENGINE or not isinstance(v, dict):
            out.append("%s.engine.%s is not a count per phase" % (where, k))
        elif not all(p in USAGE_PHASES and _count(n) for p, n in v.items()):
            out.append("%s.engine.%s holds a phase or count it should not" % (where, k))
    if "prepared" in rec:
        out += prep_cost_problems(rec["prepared"], where + ".prepared")
    sets = rec.get("settings")
    if "settings" in rec and not isinstance(sets, dict):
        out.append("%s.settings is not an object" % where)
    elif isinstance(sets, dict):
        out += [
            "%s.settings.%s is not a setting it records (%s)"
            % (where, k, ", ".join(USAGE_SETTINGS))
            for k in sets
            if k not in USAGE_SETTINGS
        ]
    return out


def prep_cost_problems(cost, where):
    """What in a round's own preparation's cost does not fit: the totals (PREP_COUNTS), `settled` and
    `accepted`, whole numbers; `by_helper`, a list of {"role", "reason", "minutes", "tokens"}; `sent_back`,
    {kind of finding: n}; `page_text`, {PAGE_TEXT: n}; `demands`, {PREP_DEMANDS: n}. Every part is optional
    (#921)."""
    if not isinstance(cost, dict):
        return ["%s is not an object" % where]
    out = []
    for k, v in cost.items():
        at = "%s.%s" % (where, k)
        if k == "by_helper":
            out += by_helper_problems(v, at)
        elif k in ("sent_back", "page_text", "demands"):
            allowed = {"page_text": PAGE_TEXT, "demands": PREP_DEMANDS}.get(k, SENT_BACK_KINDS)
            what = "a kind of finding" if k == "sent_back" else "one of %s" % ", ".join(allowed)
            if not isinstance(v, dict):
                out.append("%s is not an object" % at)
                continue
            for name, n in v.items():
                if name not in allowed:
                    out.append("%s.%s is not %s" % (at, name, what))
                elif not _count(n):
                    out.append("%s.%s is not a whole number of 0 or more" % (at, name))
        elif k not in PREP_COUNTS + ("settled", "accepted") or not _count(v):
            out.append(
                "%s is not a whole number of minutes, helpers, tokens or findings settled or accepted"
                % at
            )
    return out


def by_helper_problems(entries, where):
    """What in the entries, one a helper, does not fit."""
    if not isinstance(entries, list):
        return ["%s is not a list" % where]
    out = []
    for i, e in enumerate(entries):
        at = "%s[%d]" % (where, i)
        if not isinstance(e, dict):
            out.append("%s is not an object" % at)
            continue
        for k, v in e.items():
            if k in ("role", "reason"):
                allowed = HELPER_ROLES if k == "role" else HELPER_REASONS
                if v not in allowed:
                    out.append("%s.%s is not one of %s" % (at, k, ", ".join(allowed)))
            elif k == "minutes":
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not v >= 0:
                    out.append("%s.minutes is not a number of 0 or more" % at)
            elif k != "tokens":
                out.append("%s.%s is not role, reason, minutes or tokens" % (at, k))
            elif not _count(v):
                out.append("%s.tokens is not a whole number of 0 or more" % at)
    return out


def note_grading_bank(work):
    """Whether the learner's repository was here to search while the round was graded (#913), in
    times.json (`bank`: `came` once it is, `missing` until then), for the round's usage. Nothing for a
    bank on the page or none. Never fails."""
    try:
        doc = read_times(work)
        st, _ = current_ledger(work, work_info(work))
        place = own_bank(st)
        if not doc.get("session") or not place or place.kind == BANK_PAGE:
            return
        path = claims_bundle_path(work)
        came = os.path.isfile(path) and bundle_header(path).get("place") == place.repo
        if doc.get("bank") != "came" and doc.get("bank") != ("came" if came else "missing"):
            doc["bank"] = "came" if came else "missing"
            save_json(doc, os.path.join(work, TIMES_FILE))
    except (CmeError, OSError, ValueError, TypeError, AttributeError):
        return


def _prep_notes(work):
    """(path, next/prep_cost.json as it stands with its parts in place), or (path, None)."""
    path = os.path.join(work, NEXT_DIR, PREP_COST_FILE)
    if not os.path.isfile(path):
        return path, None
    doc = load_json(path)
    for k in ("helpers", "asked", "handed", "ms"):
        if not isinstance(doc.setdefault(k, {}), dict):
            doc[k] = {}
    return path, doc


def _other_part(name):
    """Is this the id of a helper another part of the job asked for (the round just closed)?"""
    phase = name.split(":", 1)[0]
    return ":" in name and phase in USAGE_PHASES and phase != "preparation"


def note_prep_cost(work, helper_tokens=None, begin=False, times=None):
    """A preparation's own cost (#913), in next/ beside its plan: when it began (`begin`: this call
    planned it) and each finished helper's tokens by its id, given again replacing it, with the time
    its first figure came (#921); `times`: {id: milliseconds} the app itself gave for a helper. Kept
    there because a session that only prepares has no round's times to note them in. A helper of the
    round just closed is not this preparation's. Never fails."""
    try:
        path, doc = _prep_notes(work)
        if begin:
            doc = {"began": now_ts(), "helpers": {}, "sent_back": {}}
            before = page_text_lines(os.path.join(work, NEXT_DIR))
            if before:  # lines a step has not taken yet, of an earlier preparation
                doc["lines_before"] = before
        elif doc is not None and (helper_tokens or times):
            for name, n in helper_tokens or ():
                if not _other_part(name):
                    doc["helpers"][name] = n
                    doc["handed"].setdefault(name, now_ts())
            doc["ms"].update({k: ms for k, ms in (times or {}).items() if not _other_part(k)})
        else:
            return
        save_json(doc, path)
    except (CmeError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return


def note_prep_helpers(work, helpers, again=False):
    """The helpers this call asks for (`next.helpers`), noted with the time, their role and why
    (#921). One entry a helper: one listed again for the same `job` (what it is to write, given by
    `turn` and taken off here) in the same pass keeps the id it was first given, though its brief now
    names fewer steps, since it may still be at work. Only when its figure came already is the next one
    started anew: a retry, under an id of its own (`.2`). `again`: the pass after the round went back;
    a `why` given with a helper is its reason. Never fails."""
    given = [(h.pop("job", None), h.pop("why", None)) for h in helpers]
    try:
        path, doc = _prep_notes(work)
        if doc is None:
            return
        asked = doc["asked"]
        done = set(doc["helpers"]) | set(doc["ms"])
        for h, (job_key, why) in zip(helpers, given):
            same = [k for k, e in asked.items() if job_key and [job_key, again] == e.get("job")]
            first = name = same[0] if same else h["id"]
            n = 1
            while name in done:
                n, name = n + 1, "%s.%d" % (first, n + 1)
            h["id"] = name
            if name in asked:
                asked[name]["last"] = now_ts()
                continue
            role = str(h.get("role") or "").replace(" ", "_")
            if n > 1:
                why = "retry"
            elif not why and role == "author":
                why = "revision" if again else "first_writing"
            elif not why:
                why = "recheck" if again else "first_check"
            asked[name] = {"at": now_ts(), "role": role, "reason": why, "job": [job_key, again]}
        save_json(doc, path)
    except (CmeError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return


def note_sent_back(folder, kinds, settled=None, accepted=None, demands=None):
    """Why the round in `folder` (next/) goes back, {kind of SENT_BACK_KINDS: n}, added to what sent it
    back before, and how many findings were settled without the author; `accepted`, the lint's that he
    had seen and left alone (#924), kept only when there are any. The same faults in the same
    drafts are the call repeated, and count once. `demands`: what became of what the round asks for (#940), as it
    now is, but for what sent it back. Only for a preparation `turn` keeps the cost of. Never fails."""
    try:
        path, doc = _prep_notes(os.path.dirname(os.path.abspath(folder)))
        if doc is None or not isinstance(doc.get("sent_back"), dict):
            return
        kinds = {k: n for k, n in kinds.items() if n}
        drafts = [
            read_text(p) if os.path.isfile(p) else ""
            for p in (os.path.join(folder, f) for s in CHECKED_FILES for f in (s, text_file(s)))
        ]
        state = hashlib.sha1(json.dumps([kinds, drafts], sort_keys=True).encode()).hexdigest()
        if kinds and doc.get("sent_back_at") != state:
            doc["sent_back_at"] = state
            for k, n in kinds.items():
                doc["sent_back"][k] = doc["sent_back"].get(k, 0) + n
        if settled is not None:
            doc["settled"] = settled
        if accepted is not None:
            doc["accepted"] = accepted or None
        if demands:
            was = (doc.get("demands") or {}).get("sent_back") or 0
            doc["demands"] = dict(demands, sent_back=demands["sent_back"] or was)
        save_json(doc, path)
    except (CmeError, OSError, ValueError, TypeError, AttributeError):
        return


def _started(name, asked):
    """(what is noted of a helper, whether a call asked for this very start): its own note, or for
    one the assistant started anew itself (`ID.2`) that of the helper it took the place of."""
    if name in asked:
        return asked[name], True
    while re.search(r"\.[0-9]+\Z", name):
        name = name.rsplit(".", 1)[0]
        if name in asked:
            return asked[name], False
    return {}, False


def by_helper(doc):
    """One entry a helper of a preparation, in the order asked for: {"role", "reason", "minutes",
    "tokens"}, each only when known. The minutes are the app's own where it gave them, else from the
    call that asked for it to the call that handed in its tokens."""
    out = []
    asked = doc["asked"]
    for name in list(dict.fromkeys(list(asked) + list(doc["helpers"]) + list(doc["ms"]))):
        note, own = _started(name, asked)
        role, reason = note.get("role"), note.get("reason") if own or not note else "retry"
        if not note and name.count(":") >= 2:  # asked for by an engine that noted none
            role = name.split(":")[1].replace("-", "_")
        e = {}
        if role in HELPER_ROLES:
            e["role"] = role
        if reason in HELPER_REASONS:
            e["reason"] = reason
        # a helper started anew by the assistant was asked for by the last call that listed it again
        a = parse_stamp(note.get("at" if own else "last"))
        b = parse_stamp(doc["handed"].get(name))
        if _count(doc["ms"].get(name)):
            e["minutes"] = round(doc["ms"][name] / 60000.0, 1)
        elif a and b and b >= a:
            e["minutes"] = round((b - a).total_seconds() / 60.0, 1)
        if _count(doc["helpers"].get(name)):
            e["tokens"] = doc["helpers"][name]
        out.append(e)
    return out


def prep_cost(folder):
    """What the preparation in `folder` (next/) has cost by now, for the prepared round to carry:
    {"minutes", "helpers", "tokens"}, the last two only with a figure given, and beside these totals
    what each helper did, why the round went back and the page text the helpers were given (#921),
    each only when noted; None when the preparation's beginning was not."""
    try:
        doc = _prep_notes(os.path.dirname(os.path.abspath(folder)))[1]
        spent = parse_stamp(now_ts()) - parse_stamp(doc["began"])
        out = {"minutes": max(0, int(round(spent.total_seconds() / 60)))}
        figures = [n for n in doc["helpers"].values() if _count(n)]
        more = {"by_helper": by_helper(doc)}
        for k in ("sent_back", "settled", "accepted", "demands"):
            if doc.get(k) is not None:
                more[k] = doc[k]
        more["page_text"] = page_text(folder, doc.get("lines_before") or 0)
    except (CmeError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
    if figures:
        out.update(helpers=len(figures), tokens=sum(figures))
    out.update({k: v for k, v in more.items() if v or k in ("sent_back", "settled")})
    return out


def round_prep_cost(work, sid):
    """What round `sid`, the one in the work folder, cost to prepare; None for a round written at the
    session, another's, or one prepared by an engine that did not note it."""
    try:
        plan = load_json(os.path.join(work, PLAN_FILE))
        made = plan.get("prepared") if plan.get("session_id") == sid else None
        cost = (made or {}).get("cost") if (made or {}).get("used") else None
    except (CmeError, OSError, ValueError, TypeError, AttributeError):
        return None
    return cost if cost and not prep_cost_problems(cost, "cost") else None


def helper_id(phase, role, brief, again=False):
    """A helper's id in `next.helpers` (#730): its phase, its role and a digest of its brief, so
    unique within the round and the same when a call is run again; `again`: started for the
    re-check after a revision, whose brief may be the first check's (`:r`)."""
    role = re.sub(r"[^a-z0-9]+", "-", str(role or "helper").lower()).strip("-") or "helper"
    digest = hashlib.sha1(str(brief or "").encode("utf-8")).hexdigest()[:8]
    return "%s:%s:%s%s" % (phase, role, digest, ":r" if again else "")


def note_turn_load(work, phase, nxt, words=None, helper_tokens=None):
    """`turn` notes what one of its steps cost, in times.json's `load` under `phase` (one of
    USAGE_PHASES): the words of a message given to `turn --sent` (`words`), the reference files
    `next.read` names (bytes, each file once a phase), the helpers `next.helpers` asks for, and
    the tokens of the helpers that finished, as their results gave them (`helper_tokens`, one
    (id, figure) a helper, #712): an id already noted this round, in any phase, has its figure
    replaced where it was, never added again (a call run again, #730). Only for a round's times
    (a work folder with no round open notes nothing); never fails."""
    try:
        doc = read_times(work)
        if not doc.get("session") or phase not in USAGE_PHASES:
            return
        load = doc.get("load") if isinstance(doc.get("load"), dict) else {}
        here = load.get(phase) if isinstance(load.get(phase), dict) else {}
        reads = here.get("reads") if isinstance(here.get("reads"), dict) else {}
        for r in (nxt or {}).get("read") or []:
            path = r.get("file") if isinstance(r, dict) else None
            if path and os.path.isfile(path):
                reads[os.path.basename(path)] = os.path.getsize(path)
        if reads:
            here["reads"] = reads
        if words is not None:
            here["words"] = int(here.get("words") or 0) + words
            here["messages"] = int(here.get("messages") or 0) + 1
        helpers = len((nxt or {}).get("helpers") or [])
        if helpers:
            here["helpers"] = int(here.get("helpers") or 0) + helpers
        for name, n in helper_tokens or ():
            noted = [
                v[USAGE_HELPER_NAMED]
                for ph, v in load.items()
                if ph != phase
                and isinstance(v, dict)
                and isinstance(v.get(USAGE_HELPER_NAMED), dict)
                and name in v[USAGE_HELPER_NAMED]
            ]
            if noted:
                noted[0][name] = n
                continue
            named = here.get(USAGE_HELPER_NAMED)
            here[USAGE_HELPER_NAMED] = dict(named if isinstance(named, dict) else {}, **{name: n})
        if here:  # a phase with nothing noted is not written (a figure replaced elsewhere)
            load[phase] = here
        if here or helper_tokens:
            doc["load"] = load
            save_json(doc, os.path.join(work, TIMES_FILE))
    except (CmeError, OSError, ValueError, TypeError, AttributeError):
        return


def usage_engine(times, sid):
    """The engine's part of a round's usage from its times.json `load`: {"words_sent",
    "messages_sent", "reference_bytes", "helpers_started"}, each {phase: n} for the phases with
    any, `copies` (messages filed from the app's copies, and typed) and `bank` (was it there to
    search while grading); None when the times are not this round's or noted nothing."""
    if not sid or times.get("session") != sid:
        return None
    load = times.get("load") if isinstance(times.get("load"), dict) else {}
    out = {k: {} for k in USAGE_ENGINE}
    for ph in USAGE_PHASES:
        here = load.get(ph)
        if not isinstance(here, dict):
            continue
        reads = here.get("reads") if isinstance(here.get("reads"), dict) else {}
        for key, n in (
            ("words_sent", here.get("words")),
            ("messages_sent", here.get("messages")),
            ("reference_bytes", sum(v for v in reads.values() if _count(v))),
            ("helpers_started", here.get("helpers")),
        ):
            if _count(n) and n:
                out[key][ph] = n
    copies = times.get("copies") if isinstance(times.get("copies"), dict) else {}
    out["copies"] = {k: copies[k] for k in USAGE_COPIES if _count(copies.get(k)) and copies[k]}
    out["bank"] = times.get("bank") if times.get("bank") in USAGE_BANK else None
    out = {k: v for k, v in out.items() if v}
    return out or None


def usage_helpers(times, sid):
    """The helpers' tokens of a round from its times.json `load` (#712): {"count", "tokens",
    "phases": {phase: {"count", "tokens"}}}, summed over the phases; None when the times are not
    this round's or no helper's figure was given."""
    load = times.get("load") if sid and times.get("session") == sid else None
    if not isinstance(load, dict):
        return None
    phases = {}
    for ph in USAGE_PHASES:
        here = load.get(ph) if isinstance(load.get(ph), dict) else {}
        count, tokens = (here.get(k) for k in USAGE_HELPER_LOAD)
        if not (_count(count) and _count(tokens)):
            count, tokens = 0, 0
        named = (
            here.get(USAGE_HELPER_NAMED) if isinstance(here.get(USAGE_HELPER_NAMED), dict) else {}
        )
        figures = [n for n in named.values() if _count(n)]
        count, tokens = count + len(figures), tokens + sum(figures)
        if count:
            phases[ph] = {"count": count, "tokens": tokens}
    if not phases:
        return None
    return {
        "count": sum(p["count"] for p in phases.values()),
        "tokens": sum(p["tokens"] for p in phases.values()),
        "phases": phases,
    }


def usage_settings(st):
    """The settings a round's usage is compared by: the usage preset, claims first, helpers."""
    return {
        "usage": usage_mode(st["config"]),
        "claims_first": claims_first(st),
        "helpers": speed_settings(st)["helpers"],
    }


def merge_host(old, new):
    """A host record with `new`'s figures over `old`'s; `phases` and `helpers` merged per key.
    New helpers' totals without `phases` drop the old `phases`, which would no longer add up to
    them (#730)."""
    out = dict(old) if isinstance(old, dict) else {}
    for k, v in (new or {}).items():
        if k == "phases":
            phases = dict(out["phases"]) if isinstance(out.get("phases"), dict) else {}
            for ph, counts in v.items():
                was = phases.get(ph) if isinstance(phases.get(ph), dict) else {}
                phases[ph] = dict(was, **counts)
            out["phases"] = phases
        elif k == "helpers":
            was = out.get("helpers") if isinstance(out.get("helpers"), dict) else {}
            helpers = dict(was, **v)
            if isinstance(was.get("phases"), dict) and isinstance(v.get("phases"), dict):
                helpers["phases"] = dict(was["phases"], **v["phases"])  # a phase at a time
            elif "phases" not in v and any(k in v for k in USAGE_HELPER_KEYS):
                helpers.pop("phases", None)
            out["helpers"] = helpers
        else:
            out[k] = v.strip() if isinstance(v, str) else v
    return out


def round_usage(st, sess, times, today, host=None, prepared=None):
    """File a round's usage on its session entry `sess`: the engine's part from `times` (kept as
    it was when the times are not this round's), the helpers' tokens noted there (#712), then
    `host` merged over what was filed, the settings as first filed, and what the round itself cost to
    prepare (`prepared`, round_prep_cost; the `preparation` phase is the next round's). Nothing is written when there
    is nothing to file. Returns the record or None."""
    old = sess.get("usage") if isinstance(sess.get("usage"), dict) else {}
    rec = dict(old)
    eng = usage_engine(times, sess.get("id"))
    if eng:
        rec["engine"] = eng
    helpers = usage_helpers(times, sess.get("id"))
    if helpers:
        rec["host"] = merge_host(rec.get("host"), {"helpers": helpers})
    if host:
        rec["host"] = merge_host(rec.get("host"), host)
    if prepared:
        rec["prepared"] = prepared
    if not any(rec.get(k) for k in ("engine", "host", "prepared")):
        return None
    rec.setdefault("settings", usage_settings(st))
    rec["filed"] = iso(today)
    sess["usage"] = rec
    return rec


def cmd_usage_note(args):
    """File a round's usage (default: this job's round, else the last): what the app reports,
    from --usage, with the engine's own counts from the work folder when they are this round's.
    With them the close's wait, which ended after `close` (note_close_wait). The ledger goes into
    the publish set; a content-neutral write (a prepared round stands)."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    host = load_json_arg(args.usage) if args.usage else None
    if host is not None:
        problems = usage_host_problems(host, "--usage")
        if problems:
            die("; ".join(problems))
    sid = job_session(work, info, st, args.session)
    sess = next((s for s in st["sessions"] + st["previous"] if s.get("id") == sid), None)
    if sess is None:
        die("round %s is not in the ledger" % sid)
    stored = usage_problems(sess["usage"], "%s usage" % sid) if "usage" in sess else []
    if stored:  # a hand-edited record: said plainly, never merged into
        die("the usage %s holds cannot be added to: %s" % (sid, "; ".join(stored)))
    main_counts = [k for k in USAGE_COUNTS + ("phases",) if k in (host or {})]
    if main_counts and not args.session and not job_round(info, st):  # #730
        die(
            "%s is the ledger's last round, not this job's: give the main conversation's "
            "figures (%s) with --session ID, so that they are not filed on another round"
            % (sid, ", ".join(main_counts))
        )
    rec = round_usage(st, sess, read_times(work), today, host, round_prep_cost(work, sid))
    if rec is None:
        die(
            "nothing to file for %s: give what the app reports with --usage, or run it in the "
            "round's work folder (the engine's counts are noted there by `turn`)" % sid
        )
    note_close_wait(sess, read_times(work))
    commit(work, info, {"ok": True, "session": sid, "usage": rec}, st, today, NEUTRAL, indent=1)
