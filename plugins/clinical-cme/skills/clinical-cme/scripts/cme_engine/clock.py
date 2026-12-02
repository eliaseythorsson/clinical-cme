# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The round's clock (issue #47)."""

import datetime as dt
import json
import os

from .keys import parse_key_headers, parse_rubrics
from .record import position_for_round, standing_positions
from .round_text import ANSWER_RE
from .scheduling import evidence_depth, sibling_of
from .themed_blocks import round_timing
from .utilities import CmeError, die, load_json, now_ts, parse_stamp, read_text, save_json
from .work import (
    FEEDBACK_FILE,
    FEEDBACK_QUESTIONS_FILE,
    PLAN_FILE,
    SEALED_FILES,
    STAGE2_FILE,
    TIMES_FILE,
    current_ledger,
    in_work,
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


def measured_time(doc, sid):
    """The round's measured time (round_timing) from the work folder's stamps `doc`, or None
    when they are not this round's (a reflection given in a later session) or no answer was
    filed as the round went (nothing then says when the learner's messages arrived)."""
    if not sid or doc.get("session") != sid:
        return None
    if not any(str(e.get("what")).startswith("answer:") for e in doc["stamps"]):
        return None
    return round_timing(doc["stamps"])


def cmd_sent(args):
    """Note when a message went out, for a part the engine cannot time itself (no file written
    as sent, or the file written late). Replaces the time taken from the file."""
    if not os.path.isdir(args.work):
        die("work folder not found: %s" % args.work)
    doc = read_times(args.work)
    what = "sent:" + args.part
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
    "mastery"}}), for the feedback's sibling line (feedback_guide.md §4.2); None when none has one."""
    if not keys:
        return None
    headers, _, st = keys
    out = {kid: sibling_of(st, h.get("topic"), h.get("subtopic")) for kid, h in headers.items()}
    return {k: v for k, v in out.items() if v} or None
