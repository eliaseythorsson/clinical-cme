# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The round's turns: one engine call per step of a round (issue #138, ADR 0020).

`cme.py turn --work W` works out where the round stands from the work folder alone (its
**phase**), files what it is given (the learner's message, with the **label** the assistant gave
it, or the text the assistant has just sent), runs the engine's own commands as its internal
steps (`start`, `present`, `answer`, `sent`, `draft`, `save`, `close`: each as if run from the
command line, so a rebase finds the steps it needs), and prints one `next`: what to read, what to
send, which form to mark, what to fix, which helpers to start, what to publish, and which call
comes after. What stays the assistant's: marking, the live parts of the feedback, labelling the
learner's messages, starting helpers, publishing.

It runs every round shape: short questions only (#138), and rounds with a case (#139): the
questions then a one-step or an unfolding case (Stage 1, the results bank for Stage 2, the final
answers), the case alone, and `case_first`. Nothing in a `next` printed before a part's answers
are filed carries that part's content beyond the text presented: before the answers, `next` names
files by path and gives counts, never a key, a topic or a stem. The case stays sealed until its
last answer: before then no `next` names its sealed file, its kit or its evidence file (only a
helper's brief carries their paths, for that helper), and Stage 2's `next` gives the results bank
and its "Add if not ordered" tests, which hold no key.

Every learner message carries one of eight labels (#140): `answer`, `notes`, `reflection`,
`end-round` (the learner ends the round: it closes on the short questions answered, the case set
aside (unread, or left ungraded once seen), or records nothing), `dispute` (disputes.md; its reply
filed by the next `--sent`), `set-score` (a score the learner sets or a gap they close, disputes.md
§1), `topic-stop` (the learner's **Stop** of a topic, "I know this, stop bringing it back",
disputes.md §2) and `card-request` (requests.md §4). A label the phase does not take is refused in
one line. "Stop" is CONTEXT.md's Stop of a topic, never the end of a round. Rounds the older
commands began carry on: nothing here depends on a mark of `turn`'s own but the `end_round` stamp,
and, before a round, work.json's `late_reflection`: the last saved round's reflection offered in a
new conversation (#176).

`turn --prepare` (#143) gives preparing the next round ahead the same shape: after a close, or in a
job of its own (`--store`: prepare only), each call reads where the preparation stands from the
job's `next/` folder and takes the step it waits for (`prepare`, `finish-prepare`, `--revised`,
`tag-checks --results`), printing the helpers to start, what to publish and the call after; its
section at the end of this file.

Standard library, Python 3.8+. cme.py loads this file (`cmd_turn`) and hands `run` the engine's
namespace, so the same code runs as its own process and inside the tests' process.

MIT licence, as cme.py.
"""

import contextlib
import io
import json
import os
import re
import sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CME = os.path.join(SKILL, "scripts", "cme.py")

# A round starts from the store as just read (#708): a page store's copy older than this, by its
# files' times as `cp -p` keeps them (SKILL.md "Starting a round"), gets one line in `next` (read
# again before the first message), never a stop. A folder store is read in place: it has no age.
STORE_READ_MAX_MINUTES = 10
TRUSTED_SINCE = 946684800  # 2000-01-01: an earlier file time is a placeholder, not a read

# ---------------------------------------------------------------- phases
#
# Read from the work folder (work.json, plan.json, times.json, answers.md and the files written
# as sent), never kept by `turn` itself: whatever started the round, its phase is what its files say.
# The end of a round the learner asked for is the one mark of `turn`'s own: an `end_round` stamp in
# times.json (#140).

START = "start"  # no round open in the work folder (or the last one closed: a new one may start)
WRITING = "writing"  # planned; the first part not out yet (being written now, or not presented)
ASKED = "asked"  # the short questions are out; their answers are awaited
QUESTIONS = "questions"  # case_first: Stage 1 is answered; the short questions go out next
CASE = "case"  # the case is out (Stage 1, or the whole one-step case); its answer is awaited
STAGE2 = "stage2"  # Stage 1 is answered: Stage 2, assembled from the results bank, to send
FINAL = "final"  # Stage 2 is out; the final answers are awaited
MARKING = "marking"  # the answers are filed; the grading form is to be marked, then drafted
QFEEDBACK = "questions_feedback"  # the questions' draft is written (a case follows): their feedback, then the case
FEEDBACK = "feedback"  # the final draft is written; the feedback is to be written from it and sent
SAVING = "saving"  # the final feedback is filed as sent; the form to complete, then saved
REFLECTION = "reflection"  # saved; the reflection is awaited
CLOSING = "closing"  # the reflection is filed; its form and part B to fill, then closed
CLOSED = "closed"  # closed: the close message to send, then the next round prepared
ENDED = "ended"  # the learner ended the round before any item could be graded: nothing is recorded
# Before a round, in a new conversation (#176): the last saved round still lacks its reflection, so
# `turn --store` offers it first. Read from work.json's `late_reflection` (no plan yet).
LATE = "late_reflection"  # the offer is out: the reflection, or a skip (`turn`: the round starts)
LATE_CLOSING = (
    "late_closing"  # the late reflection is filed; its form and part B to fill, then closed
)
LATE_CLOSED = "late_closed"  # the late reflection is closed: publish, then `turn` starts the round
PHASES = (
    START,
    WRITING,
    ASKED,
    QUESTIONS,
    CASE,
    STAGE2,
    FINAL,
    MARKING,
    QFEEDBACK,
    FEEDBACK,
    SAVING,
    REFLECTION,
    CLOSING,
    CLOSED,
    ENDED,
    LATE,
    LATE_CLOSING,
    LATE_CLOSED,
)

# a message that is `present`'s text alone (the first, the short questions after Stage 1), filed
# without being typed again: the engine has the text (#714)
PRINTED = "turn --sent --printed"

# what each phase waits for: the engine call that moves it on ("wait": a message from the learner)
AFTER = {
    START: "turn --store",
    WRITING: "turn",
    ASKED: "wait",
    QUESTIONS: PRINTED,
    CASE: "wait",
    STAGE2: "turn --sent",
    FINAL: "wait",
    MARKING: "turn",
    QFEEDBACK: "turn --sent",
    FEEDBACK: "turn --sent",
    SAVING: "turn",
    REFLECTION: "wait",
    CLOSING: "turn",
    CLOSED: "done",
    ENDED: "done",
    LATE: "wait",
    LATE_CLOSING: "turn",
    LATE_CLOSED: "turn",
}
# the phase of a round's usage (issue #669) each phase's steps count under (MARKING: by its part)
USAGE_PHASE = {
    START: "start",
    WRITING: "start",
    LATE: "start",
    LATE_CLOSING: "start",
    LATE_CLOSED: "start",
    ASKED: "questions",
    QUESTIONS: "questions",
    QFEEDBACK: "questions",
    CASE: "case",
    STAGE2: "case",
    FINAL: "case",
    FEEDBACK: "case",
    SAVING: "close",
    REFLECTION: "close",
    CLOSING: "close",
    CLOSED: "close",
    ENDED: "close",
}


def usage_phase(ph):
    if ph["phase"] == MARKING:
        return "questions" if ph.get("part") == "questions" else "case"
    return USAGE_PHASE.get(ph["phase"], "start")


# the labels a learner's message may carry in each phase (`takes` narrows them by what the round
# holds: a dispute or a score set once a grade has gone out, no answer or end-round once the learner
# ended the round)
LABELS = (
    "answer",
    "reflection",
    "notes",
    "end-round",
    "dispute",
    "set-score",
    "topic-stop",
    "card-request",
)
EXPECT = {
    WRITING: ["notes", "end-round", "topic-stop", "card-request"],
    ASKED: ["answer", "notes", "end-round", "topic-stop", "card-request"],
    QUESTIONS: ["notes", "end-round", "topic-stop", "card-request"],
    CASE: ["answer", "notes", "end-round", "dispute", "set-score", "topic-stop", "card-request"],
    STAGE2: ["notes", "end-round", "dispute", "set-score", "topic-stop", "card-request"],
    FINAL: ["answer", "notes", "end-round", "dispute", "set-score", "topic-stop", "card-request"],
    MARKING: ["answer", "notes", "end-round", "dispute", "set-score", "topic-stop", "card-request"],
    QFEEDBACK: ["notes", "end-round", "topic-stop", "card-request"],
    FEEDBACK: ["notes", "dispute", "set-score", "topic-stop", "card-request"],
    SAVING: ["notes", "dispute", "set-score", "topic-stop", "card-request"],
    REFLECTION: ["reflection", "notes", "dispute", "set-score", "topic-stop", "card-request"],
    CLOSING: ["reflection", "notes", "dispute", "set-score", "topic-stop", "card-request"],
    CLOSED: [],
    ENDED: [],
    LATE: ["reflection"],
    LATE_CLOSING: ["reflection"],
    LATE_CLOSED: [],
}
AFTER_GRADE = ("dispute", "set-score")  # taken once a grade has gone out
# why a label does not fit a phase: one line each, the first that holds
NOT_NOW = {
    "answer": {
        WRITING: "nothing is out for the learner to answer yet",
        QUESTIONS: "the short questions are not out yet: send them first",
        STAGE2: "Stage 2 is not out yet: send it first",
        MARKING: "the short questions' keys are out: a later answer is noted, not graded (label it notes)",
        QFEEDBACK: "the questions' feedback and the case are not out yet: send them first",
        FEEDBACK: "every answer of the round is in: a later one is noted, not graded (label it notes)",
        SAVING: "every answer of the round is in: a later one is noted, not graded (label it notes)",
        REFLECTION: "the round is graded: the reflection is labelled reflection, anything else notes",
        CLOSING: "the round is graded: the reflection is labelled reflection, anything else notes",
    },
    "reflection": "the reflection comes after the final feedback, once the round is saved",
    "end-round": "every answer of the round is in, so nothing is left to end: the round is saved and closed as "
    'usual (a reflection the learner skips is labelled reflection, in their words; "stop bringing '
    'it back" is a topic-stop)',
    "dispute": "no grade has gone out yet in this round: a challenge to an item before its feedback is noted "
    "(label it notes)",
    "set-score": "no grade has gone out yet in this round: a score or a gap the learner sets comes after the "
    "feedback (label it notes)",
    "topic-stop": None,
    "card-request": None,
    "notes": None,
}
CLOSED_WHY = (
    "the round is closed: a dispute, a score or a stop of a topic now is an amendment (disputes.md: "
    "`override`), and a discussion after the close is appended with `addendum` (session_log.md §4)"
)
LATE_WHY = (
    "no round is out yet: the last saved round's reflection was offered; a reply that is not that "
    "reflection is a skip: run `turn` with nothing given (nothing is filed) and the round starts"
)
ENDED_WHY = (
    "the learner ended this round before any item could be graded and nothing is recorded: the next "
    "round starts with `turn --store`"
)
DISPUTE_HEAD = "Dispute, the learner's words:"
REPLY_HEAD = "Dispute, the reply as sent:"
SET_HEAD = "Score or gap set by the learner, their words:"
TOPIC_STOP_HEAD = "Stop of a topic, the learner's words:"
CARD_HEAD = "Card request, the learner's words:"
END_STAMP = "end_round"  # times.json: the learner ended the round (cme.py's round_ended reads it)
# the part an answer completes, by the phase it arrives in (MARKING: the part last answered, added to)
ANSWER_PART = {ASKED: "questions", CASE: "case", FINAL: "final"}

KEEP = (
    "helpers",
    "prepared",
    "testing",
    "speed_settings_new",
    "spacing_new",
    "pending_errata_count",
    "listening",
    "figures",
    "usage",
    "guideline_region",
    "specialty",
    "pitch",
    "library",
)
NOISE = ("files", "publish", "out", "bytes")
AT_COMMANDS = ("start", "answer", "sent", "present", "draft", "save", "close")


def ref(name, why, section=None):
    """A reference to read now: its path, the trigger that holds, the section where only one is needed."""
    out = {"file": os.path.join(SKILL, "references", name), "why": why}
    if section:
        out["section"] = section
    return out


# ---------------------------------------------------------------- the engine's commands, as steps


def call(E, argv, today=None, at=None):
    """Run one engine command in this process as the command line would: (exit status, its output
    parsed as JSON, or the text it printed). The engine's note of the running command (`_RUN`) is
    the step's own while it runs, so a writing step is noted in the job as itself, and put back."""
    argv = list(argv)
    if at and argv[0] in AT_COMMANDS:
        argv += ["--at", at]
    if today:
        argv = ["--today", today] + argv
    buf, saved = io.StringIO(), dict(E._RUN)
    try:
        with contextlib.redirect_stdout(buf):
            try:
                code = E.main(argv)
            except SystemExit as e:  # argparse
                code = e.code if isinstance(e.code, int) else 2
    finally:
        E._RUN.clear()
        E._RUN.update(saved)
    text = buf.getvalue()
    try:
        out = json.loads(text)
    except ValueError:
        out = text
    return code or 0, out


def step(E, argv, today=None, at=None):
    """A step that must succeed: its output, or the engine's own error, as `turn`'s."""
    code, out = call(E, argv, today, at)
    if code:
        E.die(error_of(out), code)
    return out


def error_of(out):
    return (
        out.get("error") if isinstance(out, dict) and out.get("error") else str(out).strip()[-400:]
    )


def trimmed(out):
    """What a step printed, without the publish set (given once, under `publish`)."""
    return (
        {k: v for k, v in out.items() if k not in NOISE and k != "ok"}
        if isinstance(out, dict)
        else out
    )


# ---------------------------------------------------------------- the phase


def plan_of(E, work):
    path = E.in_work(work, E.PLAN_FILE)
    try:
        return (E.load_json(path) if path else None) or {}
    except E.CmeError:
        return {}


def shape_of(E, work):
    """The round's shape from its plan: {"case", "shorts", "unfolding", "case_first"}."""
    plan = plan_of(E, work)
    counts = plan.get("counts") or {}
    if counts:
        case, shorts = bool(counts.get("case")), bool(counts.get("mcqs") or counts.get("focused"))
    else:
        case, shorts = (
            bool(E.in_work(work, E.SEALED_FILES[1])),
            bool(E.in_work(work, E.SEALED_FILES[0])),
        )
    return {
        "case": case,
        "shorts": shorts,
        "unfolding": case and plan.get("case_format") != "discriminate",
        "case_first": case and shorts and plan.get("item_order") == "case_first",
    }


def has_case(E, work):
    return shape_of(E, work)["case"]


def steps_of(shape, first):
    """The round's steps up to its final draft, in order: (the phase while the step is awaited, what
    shows it done). What shows it done is a `sent:<part>` stamp, an answered part or a file written."""
    first = first or ("questions" if shape["shorts"] and not shape["case_first"] else "case")
    out = [(WRITING, "sent:" + first)]
    case_steps = [(CASE, "answer:case")]
    if shape["unfolding"]:
        case_steps += [(STAGE2, "file:" + "stage2.md"), (FINAL, "answer:final")]
    if not shape["case"]:
        out += [(ASKED, "answer:questions")]
    elif (
        first == "case" and shape["shorts"]
    ):  # case_first: the questions after Stage 1, Stage 2 last
        out += [
            case_steps[0],
            (QUESTIONS, "sent:questions"),
            (ASKED, "answer:questions"),
        ] + case_steps[1:]
    elif first == "case":  # the case alone
        out += case_steps
    else:  # the questions, their feedback with the case, the case
        out += [
            (ASKED, "answer:questions"),
            (MARKING, "file:draft_questions.md"),
            (QFEEDBACK, "file:feedback_questions.md"),
        ] + case_steps
    return out + [(MARKING, "file:draft.md")]


def done(E, work, what, sent, parts):
    kind, name = what.split(":", 1)
    if kind == "sent":
        return what in sent
    if kind == "answer":
        return name in parts
    if name == E.FEEDBACK_QUESTIONS_FILE and pieces_open(E, work):
        return False  # going out item by item: done with the piece that holds the case (#667)
    return bool(E.in_work(work, name))


def marking_part(shape, work, E):
    """The part the grading form is marked for and the draft written: `questions`, `case` or `all`."""
    if not shape["case"]:
        return "questions"
    if shape["case_first"]:
        return "all"
    if shape["shorts"] and not E.in_work(work, E.DRAFT_FILES["questions"]):
        return "questions"
    return "case"


def read_phase(E, work):
    """The round's phase from the work folder: {"phase", "session", "first", "parts", "case", "shape",
    "part"} (`part`: what is marked and drafted, while marking and writing the feedback)."""
    info = E.work_info(work) if os.path.isdir(work) else {}
    sid = info.get("session_id")
    times = E.read_times(work) if info else {"stamps": []}
    out = {"session": sid, "first": times.get("first_block"), "parts": [], "case": False}
    late = info.get(E.LATE_KEY) if info else None
    if late and not E.in_work(
        work, E.PLAN_FILE
    ):  # before the round: the last round's reflection (#176)
        out["parts"] = parts = [
            name for name, _ in E.answer_blocks(E.in_work(work, E.ANSWERS_FILE))
        ]
        out["phase"] = (
            LATE_CLOSED
            if info.get("closed") == late.get("session")
            else LATE_CLOSING
            if "reflection" in parts
            else LATE
        )
        out["late"] = late
        return out
    if not info or not E.in_work(work, E.PLAN_FILE) or times.get("session") != sid:
        out["phase"] = START
        return out
    out["shape"] = shape = shape_of(E, work)
    out["case"] = shape["case"]
    out["parts"] = parts = [name for name, _ in E.answer_blocks(E.in_work(work, E.ANSWERS_FILE))]
    saved = (info.get("saved") or {}).get("session") == sid
    sent = {e.get("what") for e in times["stamps"]}
    out["ended"] = ended = (
        END_STAMP in sent
    )  # `turn --label end-round`: the round ends without the rest
    if info.get("closed") == sid:
        out["phase"] = CLOSED
    elif saved and "reflection" in parts:
        out["phase"] = CLOSING
    elif saved:
        out["phase"] = REFLECTION
    elif E.in_work(work, E.FEEDBACK_FILE) and not pieces_open(E, work, part="feedback"):
        out["phase"] = SAVING  # not while it goes out in pieces: the save waits for the last (#928)
    elif E.in_work(work, E.DRAFT_FILES["final"]):
        out["phase"] = FEEDBACK
    elif ended:  # graded on the short questions answered, or nothing to grade: nothing is recorded
        out["phase"] = MARKING if "questions" in parts else ENDED
    else:
        out["phase"] = next(
            p for p, what in steps_of(shape, out["first"]) if not done(E, work, what, sent, parts)
        )
    if out["phase"] in (MARKING, FEEDBACK):
        out["part"] = "questions" if ended else marking_part(shape, work, E)
    elif out["phase"] == QFEEDBACK:
        out["part"] = "questions"
    return out


# ---------------------------------------------------------------- run


def run(E, args):
    """`cme.py turn`: file what was given, take the round's next step, print `next`."""
    work = args.work
    message = None
    if args.store and inside_plugin(work):
        E.die(
            "the work folder %s is inside the plugin's folder, which an update of the plugin replaces "
            "(#709): use a scratch folder outside it" % work
        )
    if getattr(args, "prepare", False):  # the next round, prepared ahead (#143)
        return run_prepare(E, args)
    if getattr(args, "no_evidence", False):
        E.die("--no-evidence goes with --prepare: a preparation in a session that runs no checker")
    if args.label and args.sent:
        E.die("give --label or --sent, not both")
    if getattr(args, "piece", False) and not args.sent:
        E.die("--piece goes with --sent: a part of the feedback sent ahead of the rest")
    # the examiner's word on a piece of the final feedback, no text needed (#928)
    sure = getattr(args, "sure", False) is not False or getattr(args, "reply", None) is not None
    if sure and not args.sent:
        E.die("--sure and --reply go with --sent: your word on a piece of the final feedback")
    printed = getattr(args, "printed", False)
    if printed and (not args.sent or getattr(args, "piece", False)):
        E.die(
            "--printed goes with --sent alone: a message that is `present`'s text, filed without "
            "being typed again"
        )
    as_sent = getattr(args, "as_sent", False)  # from the app's copy, nothing typed (#705)
    if as_sent and (printed or not (args.label or args.sent)):
        E.die(
            "--as-sent goes with --label or --sent: the message filed from the app's own copy of it"
        )
    if (args.label or (args.sent and not printed)) and not as_sent:
        message = "" if sure and sys.stdin.isatty() else sys.stdin.read()
        if not message.strip():
            message = ""
        if not (message or sure):
            E.die(
                "turn %s needs the text on standard input"
                % ("--label " + args.label if args.label else "--sent")
            )
    ph = read_phase(E, work)
    if not args.store:
        older_engine(E, work)
    if getattr(args, "resume", False) and not args.store:
        E.die("--resume goes with --store: it starts the round again from the store")
    if args.store:
        if message is not None or args.sent or as_sent:
            E.die(
                "--store starts a round: give the learner's message or the sent text in a later turn"
            )
        if ph["phase"] in (LATE, LATE_CLOSING, LATE_CLOSED):
            E.die(
                "the reflection of the last saved round (%s) was offered in this work folder (phase %s): file it "
                "with `turn --label reflection`, or run `turn` with nothing given: %s"
                % (
                    ph["late"].get("session"),
                    ph["phase"],
                    "the round starts without it"
                    if ph["phase"] == LATE
                    else "the reflection is closed, then the round starts",
                )
            )
        if ph["phase"] not in (START, CLOSED, ENDED):
            E.die(
                "a round is under way in this work folder (phase %s): carry it on with `turn`, or use "
                "another work folder" % ph["phase"]
            )
        kept, age = None, store_read_age(E, args)
        filed, nxt = None, turn_start(E, args)
        if read_phase(E, work)["phase"] != START:  # a round is open: not before it is (#705)
            COPIES.begin(E, work, start=True)
        note_engine(E, work, nxt, start=True)
        if age is not None and age > STORE_READ_MAX_MINUTES:
            nxt["store_age"] = (
                "store copy %d minutes old: read the store again and start from the new copy before "
                "the first message if another chat may have saved since (#708)" % age
            )
    elif ph["phase"] == START:
        E.die(
            "no round is open in the work folder %s: start one with `turn --work %s --store DIR` (a round that "
            "stopped in this conversation or another, its work folder gone: add `--resume`, store.md §6)"
            % (work, work)
        )
    else:
        ph, message, kept = COPIES.before(E, args, ph, message)
    if args.store:
        pass
    elif args.label:
        filed, nxt = turn_message(E, args, ph, args.label, message)
        if args.label != "dispute":
            nxt = reply_first(E, work, nxt)
    elif args.sent:
        filed, nxt = turn_sent(E, args, ph, message)
    elif (kept["mended"] or {}).get("next"):  # after the message just filed; then the next `turn`
        filed, nxt = None, kept["mended"]["next"]
    else:
        filed, nxt = None, turn_on(E, args, ph)
    if not args.store:
        note_engine(E, work, nxt)
    now = read_phase(E, work)
    nxt.setdefault("then", AFTER[now["phase"]])
    if now["phase"] == FEEDBACK and not (
        filed == "sent:feedback" or ph["phase"] != FEEDBACK and "draft" in nxt
    ):  # neither the call that wrote the draft nor the one that filed a piece of it (#928)
        SENT.name_unsent(E, work, nxt)
    if nxt["then"] == "wait" and now["phase"] in EXPECT:
        nxt.setdefault("expect", takes(E, work, now))
    if args.sent:  # the round's usage (#669): the words sent, under the phase they went out in
        first = ph["phase"] in (ASKED, CASE) and filed == "sent:%s" % ph.get("first")
        words = len(message.split()) + len((getattr(args, "also_sent", None) or "").split())
        E.note_turn_load(work, "start" if first else usage_phase(ph), None, words)
    COPIES.after(E, args, now, nxt, kept)
    helper_ids(E, nxt, usage_phase(now))
    E.note_turn_load(work, usage_phase(now), nxt)  # what `next` has read and started
    if usage_phase(now) in ("questions", "case"):
        E.note_grading_bank(work)
    tokens = helper_figures(args)[0]
    if tokens:  # the helpers that finished (#712), by the phase given in
        given = "start" if args.store else usage_phase(ph)
        E.note_turn_load(work, given, None, helper_tokens=tokens)
    out = {"ok": True, "phase": now["phase"]}
    if filed:
        out["filed"] = filed
    out["next"] = nxt
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


# ---------------------------------------------------------------- start


def store_read_age(E, args):
    """How many minutes ago a page store's copy was read (#708), by the newest of its files' times
    as `cp -p` keeps them; None for a folder store (read in place) or when no time can be trusted.
    The read tool's client writes those times, so one before 2000 (a zip's 1980) or in the future
    is not a time of reading: never a reason to stop a round, only a line in `next`."""
    if getattr(args, "version", None) is None or not os.path.isdir(args.store):
        return None
    now = E.parse_stamp(E.stamp_time(getattr(args, "at", None))).timestamp()
    newest = None
    for folder, _, names in os.walk(args.store):
        for name in names:
            try:
                m = os.path.getmtime(os.path.join(folder, name))
            except OSError:
                continue
            if TRUSTED_SINCE <= m <= now + 300:
                newest = m if newest is None else max(newest, m)
    return None if newest is None else int((now - newest) // 60)


def plugin_root():
    """The folder an update of the plugin replaces: the plugin's (its manifest beside `skills/`), or
    the skill's own folder when it was installed without a plugin."""
    root = os.path.dirname(os.path.dirname(SKILL))
    if os.path.isfile(os.path.join(root, ".claude-plugin", "plugin.json")):
        return root
    return SKILL


def inside_plugin(path):
    """True when `path` is the plugin's folder or inside it (#709)."""
    root = os.path.realpath(plugin_root())
    p = os.path.realpath(os.path.abspath(path))
    return p == root or p.startswith(root + os.sep)


# The finder `keep.relocate` runs (#709): the folders beside the plugin's that hold this skill, less
# those the app's manifest.json lists as `staleDirs`; of the rest, the one marked `.in_use`, then the
# newest `.claude-plugin` folder. Never by cme.py's time: the app writes every file at 1980.
FINDER = (
    r"""import json,os;p=%s;t=%s;m=os.path.join(p,"manifest.json");s=[];"""
    r"""exec("try:\n s=json.load(open(m)).get(\"staleDirs\") or []\nexcept Exception:\n pass");"""
    r"""w=lambda d,f:os.path.join(p,d,f);"""
    r"""c=[d for d in os.listdir(p) if d not in s and os.path.isfile(w(d,t))];"""
    r"""k=lambda d:(os.path.isdir(w(d,".in_use")),"""
    r"""os.path.getmtime(w(d,".claude-plugin")) if os.path.isdir(w(d,".claude-plugin")) else 0);"""
    r"""print(w(max(c,key=k),t) if c else "")"""
)


def relocate_command():
    """The command that runs the engine wherever an update of the plugin put it (#709), as a prefix
    in place of `python3 <skill>/scripts/cme.py` (FINDER). None without a plugin."""
    root = plugin_root()
    if root == SKILL:
        return None
    tail = os.path.join("skills", os.path.basename(SKILL), "scripts", "cme.py")
    code = FINDER % (json.dumps(os.path.dirname(root)), json.dumps(tail))

    return 'python3 "$(python3 -c %s)"' % shell_quote(code)


def shell_quote(text):
    """`text` for the shell, as shlex.quote does: turn.py imports only what the engine allows."""
    return "'" + text.replace("'", "'\"'\"'") + "'"


def version_tuple(v):
    return tuple(int(x) for x in str(v or "").split(".") if x.isdigit())


def older_engine(E, work):
    """Refuse to run an engine older than the one the round started with (#709): the folder found
    after an update is a stale copy. Nothing is filed."""
    was = E.work_info(work).get("engine") if os.path.isdir(work) else None
    if isinstance(was, dict) and version_tuple(E.SKILL_VERSION) < version_tuple(was.get("version")):
        E.die(
            "this engine (%s, in %s) is older than the one this round started with (%s, in %s): a "
            "stale copy of the plugin. Nothing was filed: run the command from the current skill "
            "folder" % (E.SKILL_VERSION, SKILL, was.get("version"), was.get("dir"))
        )


def note_engine(E, work, nxt, start=False):
    """The engine's folder and version in work.json (#709): noted at the start; a later `turn` run
    from another folder or version records the move and says so in one line of `next`. The round
    goes on."""
    info = E.work_info(work)
    if not info:
        return
    here = {"version": E.SKILL_VERSION, "dir": SKILL}
    was = info.get("engine")
    if start or not isinstance(was, dict):
        info["engine"] = here
        E.save_json(info, os.path.join(work, E.WORK_FILE))
        if start and isinstance(nxt.get("keep"), dict) and relocate_command():
            nxt["keep"]["relocate"] = relocate_command()
        return
    if was == here:
        return
    info.setdefault("engine_moves", []).append(
        {
            "from": was.get("dir"),
            "to": here["dir"],
            "version_from": was.get("version"),
            "version_to": here["version"],
            "at": E.now_ts(),
        }
    )
    info["engine"] = here
    E.save_json(info, os.path.join(work, E.WORK_FILE))
    same = was.get("version") == here["version"]
    nxt["engine"] = (
        "the skill's folder is now %s (was %s; %s): every path printed earlier is under the new "
        "folder; the round goes on, nothing to tell the learner"
        % (
            here["dir"],
            was.get("dir"),
            "same version %s" % here["version"]
            if same
            else "version %s, was %s: recorded in work.json"
            % (here["version"], was.get("version")),
        )
    )


def store_options(args):
    """The options `turn --store` passes on to `open` and `start`: the store version, the page settings."""
    argv = []
    for opt in ("version", "prefs"):
        if getattr(args, opt, None) is not None:
            argv += ["--" + opt, getattr(args, opt)]
    return argv


def round_argv(E, args):
    """The options of this round that `start` takes besides the store's: the UTC offset and the one-off
    options of a round (requests.md §3), as `start`'s."""
    argv = []
    if getattr(args, "utc_offset", None) is not None:
        argv += ["--utc-offset", str(args.utc_offset)]
    for name, _, kind in E.PLAN_OPTIONS:
        value = getattr(args, name, None)
        if kind is bool and value:
            argv.append("--" + name.replace("_", "-"))
        elif kind is not bool and value is not None:
            argv += ["--" + name.replace("_", "-"), str(value)]
    if getattr(args, "no_prepared", False):
        argv.append("--no-prepared")
    return argv


def turn_start(E, args):
    """Start the round (`start --store`): what the first message needs, and nothing of its content
    beyond the text to present. The last saved round still without its reflection: offered first."""
    offer = late_offer(E, args)
    if offer:
        return offer
    argv = (
        ["start", "--work", args.work, "--store", args.store]
        + store_options(args)
        + round_argv(E, args)
    )
    out = step(E, argv, today=args.today, at=args.at)
    if not out.get("onboarding_needed"):
        asked = "%sT%s" % (args.today, args.asked) if getattr(args, "asked", None) else None
        E.note_opening(args.work, asked, E.given_offset(args), out.get("present"))
    return keep_first(E, args, started(E, args, out, resume=getattr(args, "resume", False)))


# the heading of the second short question, on a line of its own (rule 1.2's labels)
SECOND_RE = re.compile(r"^[#*_ ]*Question 2\b.*$", re.M)


def in_two(E, nxt):
    """The first message in two when it holds more than one short question: the first question goes out
    at once and is read while the rest is typed (a round's four take about 25 seconds to type).
    `split` is the line the second message opens with; the text filed stays `present`, whole."""
    text = nxt.get("present") or ""
    lines = SECOND_RE.findall(text)
    if len(lines) != 1 or not re.match(r"[#*_ ]*Question 1\b", text):
        return nxt
    nxt["split"] = lines[0].strip()
    nxt["send"] = nxt["send"].replace(
        "`present` exactly as printed",
        "`present` exactly as printed, in two messages sent one straight after the other, nothing run "
        "or said between them: `present` up to the line in `split`, then from that line to its end",
        1,
    )
    return nxt


def started(E, args, out, resume=False, late=None):
    """What the round's first message needs, from `start`'s output. `late`: the reflection of the last
    saved round was offered before it (work.json's `late_reflection`): closed now, or skipped."""
    nxt = {"keep": {k: out.get(k) for k in KEEP if k in out}}
    if not nxt["keep"].get("library"):  # only a learner who keeps one
        nxt["keep"].pop("library", None)
    if isinstance(nxt["keep"].get("prepared"), dict):
        # which sealed files are ready or unchecked is `turn`'s to act on (the helpers it starts): kept
        # out, so no `next` names the case's files before its last answer
        nxt["keep"]["prepared"] = {
            k: v for k, v in nxt["keep"]["prepared"].items() if k not in ("ready", "unchecked")
        }
    if out.get("onboarding_needed"):
        return {
            "read": [ref("onboarding.md", "a new learner: setup first")],
            "then": "turn --store, once the learner is set up",
        }
    say = [{"line": out["opening"], "as": "word for word"}]
    resumed = resume_line(out) if resume else None
    if resumed:
        say.insert(0, {"line": resumed, "as": "word for word"})
    if late and late.get("closed"):
        say.insert(
            0,
            {
                "line": LATE_SAVED % late_when(late.get("date"), out.get("date")),
                "as": "word for word",
            },
        )
    if out.get("round_mix"):
        say.append({"line": out["round_mix"]["say"], "as": "word for word"})
    elif (out.get("page_settings_applied") or {}).get("mix") or (
        out.get("page_settings_applied") or {}
    ).get("usage"):
        say.append(
            {
                "line": "Using the mix (or: Economy / Full) you set on your page: …",
                "as": "in your words",
            }
        )
    if out.get("review_due"):
        say.append(
            {
                "line": "A progress review is due: offer it in one line, by default after the round.",
                "as": "in your words",
            }
        )
    if (out.get("last_session") or {}).get("unreflected") and not resumed and not late:
        say.append(
            {
                "line": "The last round was saved without its reflection, and stays so.",
                "as": "in your words",
            }
        )
    if (out.get("fetch_not_allowed") or {}).get("say"):  # the sites the account lacks (#598)
        say.append({"line": out["fetch_not_allowed"]["say"], "as": "word for word"})
    for w in out.get("warnings") or []:
        say.append({"line": w, "as": "one line, in your words"})
    nxt["say"] = say
    if out.get("present"):
        nxt["present"] = out["present"]
        nxt["send"] = "the lines in `say`, then `present` exactly as printed"
        nxt["then"] = PRINTED
        in_two(E, nxt)
    else:  # a round written now: the first part before anything is sent (unprepared.md)
        first = E.read_times(args.work).get("first_block") or "questions"
        nxt.update(
            writing(E, args.work, first, out.get("helpers"), (out.get("usage") or {}).get("author"))
        )
        nxt["send"] = "nothing yet: `say` goes out with the %s, once `turn` prints %s" % (
            ("questions", "them") if first == "questions" else ("case", "it")
        )
        own = E.own_repositories(args.work)
        if own:  # its library is needed before the round is written
            nxt["repositories"] = own
        if out.get(
            "library"
        ):  # the ladder (issue #273): its small files before the round is written
            nxt.setdefault("read", []).append(
                ref(
                    "evidence_library.md",
                    "the learner keeps a library: bring in its small files before the round is "
                    "written, its index only on a miss",
                )
            )
    if late and late.get(
        "attach"
    ):  # the late close's Anki file goes with the round's first message
        nxt["attach"] = [late["attach"]]
        nxt["send"] += (
            "; with the file in `attach` attached to that message (it is in the work folder, which the "
            "learner cannot open: never say it is in their folder)"
        )
    return nxt


def keep_first(E, args, nxt):
    """`started`'s output, its opening lines kept in work.json until the first message is out: a
    conversation that carries the round on is given them again (`presenting`)."""
    if "say" in nxt:
        info = E.work_info(args.work)
        info[FIRST_KEY] = {k: nxt[k] for k in ("say", "attach") if k in nxt}
        E.save_json(info, os.path.join(args.work, E.WORK_FILE))
    return nxt


# work.json: the lines (and the file) that go with the round's first message, given with its text each
# time it is printed, so that a conversation that did not see the start sends the message whole
FIRST_KEY = "first_message"

# The last saved round still waits for its reflection when a new conversation starts the next round
# (#176): `turn --store` offers it first, in one message, before anything of the round is planned. The
# reflection is filed as in the round (`turn --label reflection`) and closed by the late path (store.md
# §6: `close` from the ledger as read, the session document from the store copy), then `turn` starts
# the round; a skip starts it at once, and the ledger is as if nothing had been offered (the next save
# finalises the round as "reflection skipped"). work.json's `late_reflection` keeps what was offered
# and the round's options, for the start.
LATE_OFFER = (
    "Your last round, from %s, was saved without its reflection. To add it now: %s; how you think "
    "you did overall, 1–5; and what felt solid or shaky. Or say skip to start today's round."
)
LATE_AREAS = "your comfort with each area, 1–5 (%s)"
LATE_AREAS_MANY = "your comfort with its %d areas, 1–5 (one number for all is fine)"
LATE_AREAS_LISTED = (
    4  # more areas than this: counted, not named, so that the offer stays one short line
)
LATE_SAVED = "Your reflection on the round from %s is saved."


def late_when(date, today):
    return "today" if date == today else date


def late_offer(E, args):
    """The offer of the last saved round's reflection, when the store's ledger still waits for it and
    the learner is set up: the work folder opened on the store (`open`), nothing planned. None otherwise."""
    try:
        found, _ = E.store_documents(os.path.abspath(args.store))
        st = E.make_current(E.load_json(found[E.STATE_PATH]))
    except (E.CmeError, KeyError, OSError, ValueError, TypeError, AttributeError):
        return None  # `start` says what is wrong with the store
    sid = st.get("unreflected")
    sess = next((s for s in st.get("sessions") or [] if s.get("id") == sid), None)
    if not sid or not sess or not st["profile"].get("onboarded_at") or E.newer_engine(st):
        return None
    opts = []
    if getattr(args, "utc_offset", None) is not None:
        opts = ["--utc-offset", str(args.utc_offset)]
    out = step(
        E,
        ["open", "--work", args.work, "--store", args.store] + store_options(args) + opts,
        today=args.today,
    )
    info = E.work_info(args.work)
    info[E.LATE_KEY] = {
        "session": sid,
        "date": sess.get("date"),
        "start": round_argv(E, args),
        "resume": bool(getattr(args, "resume", False)),
    }
    E.save_json(info, os.path.join(args.work, E.WORK_FILE))
    led, _ = E.current_ledger(args.work, info)
    areas = []
    for it in E.reflection_items(args.work, led):
        label = it.get("label") or it.get("topic")
        if label and label not in areas:
            areas.append(label)
    comfort = (
        LATE_AREAS % "; ".join(areas)
        if len(areas) <= LATE_AREAS_LISTED
        else LATE_AREAS_MANY % len(areas)
    )
    line = LATE_OFFER % (late_when(sess.get("date"), out.get("date")), comfort)
    return {
        "say": [{"line": line, "as": "word for word"}],
        "send": "the line in `say`, alone: nothing of today's round yet",
        "decline": "the learner says skip, or anything but that reflection: run `turn` with nothing given "
        "(their reply is not filed); the round starts and the reflection stays missing",
        "then": "wait",
    }


def late_start(E, args, ph, skipped):
    """The round after the late reflection was closed, or skipped: `start` in the job that is open, with
    the options `turn --store` was given (work.json's `late_reflection`)."""
    late = dict(ph["late"])
    late["closed"] = not skipped
    argv = ["start", "--work", args.work] + list(late.get("start") or [])
    out = step(E, argv, today=args.today, at=args.at)
    info = E.work_info(args.work)
    info.pop(E.LATE_KEY, None)
    E.save_json(info, os.path.join(args.work, E.WORK_FILE))
    return keep_first(E, args, started(E, args, out, resume=late.get("resume"), late=late))


def late_close(E, args):
    """The late reflection closed (`close`, as at the end of a round): its publish now; the round's
    first message comes from the next `turn`, opening with the line that the reflection is saved."""
    nxt = closed(E, args.work, args)
    if "result" not in nxt:  # refused: the form or part B to fix
        return nxt
    for k in ("send", "say"):
        nxt.pop(k, None)
    nxt["read"] = [
        r for r in nxt.get("read") or [] if os.path.basename(r["file"]).startswith("publishing")
    ]
    if not nxt["read"]:
        del nxt["read"]
    attach = nxt.pop("attach", None)
    if attach:  # kept for the round's first message
        info = E.work_info(args.work)
        info[E.LATE_KEY]["attach"] = attach[0]
        E.save_json(info, os.path.join(args.work, E.WORK_FILE))
    nxt["send"] = (
        "nothing yet: publish, then run `turn`: it starts the round, whose first message says the "
        "reflection is saved"
    )
    nxt["then"] = "turn"
    return nxt


# `turn --store --resume`: the learner says a round stopped before its end (a usage limit, a closed
# chat, a work folder gone). Nothing of a round reaches the store before its save, and a round begun
# leaves no trace there until then, so the store cannot tell which round stopped: the last one saved
# (cut at its reflection or after its close) or a later one. The line says what the store holds,
# never which round stopped: the last saved round, then what became of anything after it.
RESUME_LAST_UNREFLECTED = (
    "Your last saved round, from %s, is complete except for its reflection, which stays missing."
)
RESUME_LAST_FULL = "Your last saved round, from %s, is complete, reflection included."
RESUME_SAME = (
    "%s not saved and starts again here with the same questions: paste the answers you gave "
    "there, or answer now if you had not answered yet."
)
RESUME_NEW = (
    "%s not saved and cannot be picked up here: this is a new round on the topics that are due."
)
RESUME_AFTER, RESUME_ONLY = "If a round stopped after that, it was", "The round that stopped was"


def resume_line(out):
    """The one line for a round restarted after one stopped, from what the store holds: the last
    saved round (without its reflection, or in full) and, for a round after it, the same prepared
    round again (a save empties the prepared round, so one in use was never saved) or a new one (a
    round written at its session lived only in that conversation's work folder)."""
    last = out.get("last_session") or {}
    then = RESUME_SAME if (out.get("prepared") or {}).get("used") else RESUME_NEW
    if not last.get("id"):
        return then % RESUME_ONLY
    when = "today" if last.get("date") == out.get("date") else last.get("date")
    first = RESUME_LAST_UNREFLECTED if last.get("unreflected") else RESUME_LAST_FULL
    return "%s %s" % (first % when, then % RESUME_AFTER)


def writing(E, work, first, helpers, model):
    """A part (`questions` or `case`) that is to go out now is not written yet: who writes it.
    The case's sealed file is never named here: the case stays sealed until its last answer."""
    nxt = {"read": [ref("unprepared.md", "the round was not prepared: this part is written now")]}
    if helpers:
        nxt["helpers"] = [author(work, first, model, wait=True)]
    if first == "questions":
        nxt["fix"] = [
            "the short questions are not written yet (%s): have them written, then run `turn`"
            % os.path.join(os.path.abspath(work), E.SEALED_FILES[0])
        ]
    else:
        nxt["fix"] = ["the case is not written yet: have it written (Parts: case), then run `turn`"]
    nxt["then"] = "turn"
    return nxt


# The plugin's own agent types (plugins/clinical-cme/agents/, issue #452): each carries only the
# tools its job needs, so it starts at a fraction of a general-purpose helper's cost (most of which
# is the session's whole tool list). A session without them starts a general-purpose helper. The
# claims-first author reads pages (`author_claims.md` §1), so it has a type of its own with web
# search; the default author has none, as its brief allows no outside source (#496). No type has
# `WebFetch` (#601): a helper reads a page only with the shell reader its brief names (READER).
AGENT_AUTHOR = "clinical-cme:cme-author"
AGENT_AUTHOR_CLAIMS = "clinical-cme:cme-author-claims"
AGENT_CHECKER = "clinical-cme:cme-checker"
# The shell reader (ADR 0038), the one way a helper reads a page (#601), and each read one line of
# the network log (#670; commands/network.md): the reader's first line, which holds the host and
# the outcome only, never a path, a query or a word of the page.
READER = os.path.join(SKILL, "scripts", "fetch_source.py")
# A skill folder copied without its plugin has no fetch gate beside it: the reader then prints
# `no gate: …` and reads nothing, and the helper reads with `WebFetch` as before #601.
NETWORK_LOG = (
    " Read a web page only with `python3 %s '<https address | pmid:N | doi:D | pmc:PMCn |"
    " title:words>' --keep %s --find '<words>'` (the address in single quotes; --find up to"
    " six times in one call, for as many points): it prints the page's headings and, whole, each section that holds the"
    " words. Read on, with no new request, by the same call with --section <N> of the headings,"
    " other words, or no --find at all: then the whole page (a long one or a PDF with --out FILE,"
    " and read the file). Its first line is the"
    " outcome. Its `no gate:` means the skill runs outside its plugin: then read with WebFetch"
    ' as before. Each read: append one JSON line to %s, {"who": "%s", "line": <that first line>}'
    ' (by WebFetch: {"who": "%s", "tool": "web_fetch", "host": <host only>, "outcome": "ok" |'
    ' "refused" | "failed"}).'
)


def network_log(folder, who):
    """The reader's and the network log's clause of a fetching helper's brief: its file in
    `folder`, and the folder there that keeps the pages it read (#927). Each role has its own: a
    checker asks the website itself and never reads the author's copy (ADR 0031)."""
    keep = shell_quote(os.path.join(folder, "pages_" + who))
    return NETWORK_LOG % (
        shell_quote(READER),
        keep,
        os.path.join(folder, "network.jsonl"),
        who,
        who,
    )


def author_brief(flags):
    """The author's brief for preparing ahead: `author_claims.md` with the setting `claims_first`
    on (spec #394), `author.md` otherwise. A round written at the session keeps `author.md`."""
    return "author_claims.md" if flags.get("claims_first") else "author.md"


def plan_in(folder):
    """The plan a round in `folder` is written to, or {} when it cannot be read."""
    try:
        with open(os.path.join(folder, "plan.json"), encoding="utf-8") as fh:
            plan = json.load(fh)
    except (OSError, UnicodeDecodeError, ValueError):
        return {}
    return plan if isinstance(plan, dict) else {}


def follow(reference, composed):
    """What a helper's brief tells it to follow: the brief composed for this round (turn_briefs.py),
    with the reference it is cut from named for a reader of the job; without one, the reference."""
    if composed:
        return "%s (%s and what it reads, cut to this round; the one file to read first)" % (
            composed,
            reference,
        )
    return os.path.join(SKILL, "references", reference)


def author(work, parts, model, wait, brief="author.md"):
    """The author's helper; with `author_claims.md` its brief names the bank's claims for the plan,
    `claims_plan.json` in the folder it writes into (issue #422), and it is started as the agent
    type that can fetch (issue #496)."""
    folder = os.path.abspath(work)
    claims = (
        " Claims: %s." % os.path.join(folder, "claims_plan.json")
        if brief == "author_claims.md"
        else ""
    )
    return {
        "role": "author",
        "agent": AGENT_AUTHOR_CLAIMS if brief == "author_claims.md" else AGENT_AUTHOR,
        "description": "Prepare the round",
        "model": model or "opus",  # ADR 0035: never below Opus
        "background": not wait,
        "wait": wait,
        "brief": 'Follow %s. Plan: %s.%s Write into: %s. Parts: %s.%s Reply only "done".'
        % (
            follow(brief, BRIEFS.author_brief_file(folder, parts, brief)),
            os.path.join(folder, "plan.json"),
            claims,
            folder,
            parts,
            network_log(folder, "author") if brief == "author_claims.md" else "",
        ),
    }


def checker(E, work, sealed, scope, model=None):
    folder = os.path.abspath(work)
    return {
        "role": "checker",
        "agent": AGENT_CHECKER,
        "description": "Check sources",
        "model": model or "opus",
        "background": True,
        "wait": False,
        "brief": 'Follow %s. List: %s. Write: %s. Scope: %s.%s Reply only "done".'
        % (
            follow(
                "evidence_check.md",
                BRIEFS.evidence_check_file(folder, sealed, E.KIT_FOR.get(sealed), scope),
            ),
            os.path.join(folder, sealed),
            os.path.join(folder, E.EVIDENCE_FOR[sealed]),
            scope,
            network_log(folder, "checker"),
        ),
    }


def with_card_readings(E, work, folder, helpers, preparing=False):
    """The first checker started in `folder` also reads the cards of earlier rounds that state a
    figure only their own checker has read (#773; figure_readings.md). Paths only."""
    first = next((h for h in helpers if h["role"] == "checker" and not h.get("go_on")), None)
    files = card_readings(E, work, folder, preparing) if first else None
    if files:
        first["brief"] = first["brief"].replace(
            ' Reply only "done".',
            ' Last, the cards of earlier rounds, as %s §1 says: %s -> %s. Reply only "done".'
            % ((os.path.join(SKILL, "references", "figure_readings.md"),) + files),
        )
    return helpers


def card_readings(E, work, folder, preparing=False):
    """(the list, the answers' file) of the cards to read a second time, or None."""
    try:
        info = E.work_info(work)
        st = E.current_ledger(work, info)[0]
        sid = st.get("next_id") if preparing else info.get("session_id")
        return E.write_cards_to_read(os.path.abspath(folder), st, sid) if sid else None
    except (E.CmeError, OSError):
        return None  # nothing waits on it: the next round's checker reads them


# ---------------------------------------------------------------- carrying on: no message


def turn_on(E, args, ph):
    """`turn` with nothing to file: take the step the phase is waiting for, and check the cards the
    learner asked for, if any are written (`request-card`)."""
    return card_check(E, args.work, step_on(E, args, ph))


def step_on(E, args, ph):
    p, work = ph["phase"], args.work
    first = ph["first"] or "questions"
    if dispute_pending(E, work) and p not in (CLOSED, ENDED):
        return {
            "fix": [
                "the reply to the learner's dispute is not filed yet: send it in a message of its own, then "
                "`turn --sent` with it; the round's next step comes after"
            ],
            "then": "turn --sent",
        }
    if p == WRITING:
        if not E.in_work(work, E.SEALED_FILES[first != "questions"]):
            flags = ledger_flags(E, work)
            return writing(E, work, first, flags["helpers"], flags["author"])
        code, text = call(E, ["present", "--work", work, "--block", first], at=args.at)
        if code:
            return {"fix": [error_of(text)], "then": "turn"}
        return presenting(E, work, text)
    if p in (ASKED, CASE):
        if not first_filed(E, work, first):  # printed (or started prepared) but not filed as sent:
            code, text = call(E, ["present", "--work", work, "--block", first])
            if not code:  # print it again rather than lose it
                return presenting(E, work, text)
        return {"then": "wait"}
    if p == QUESTIONS:
        return questions_next(E, work)
    if p == STAGE2:
        return stage2_next(E, work)
    if p == FINAL:
        return {"then": "wait"}
    if p == MARKING:
        each = by_item(E, work, ph)
        nxt = item_drafted(E, work, args.at) if each else drafted(E, work, ph["part"], args.at)
        return nxt if "draft" in nxt else to_mark(E, work, ph, nxt)
    if p in (QFEEDBACK, FEEDBACK):
        return drafted(E, work, ph["part"], args.at)
    if p in (SAVING, REFLECTION):  # run again after a fix: the round is recorded again (save §3.1)
        return saved(E, work, args)
    if p in (CLOSING, CLOSED):  # run again after a correction to B.md or the reflection form
        return closed(E, work, args)
    if p in (LATE, LATE_CLOSED):  # the offered reflection skipped, or closed: the round starts
        return late_start(E, args, ph, skipped=p == LATE)
    if p == LATE_CLOSING:
        return late_close(E, args)
    return {}


def card_check(E, work, nxt):
    """The cards the learner asked for (requests.md §4), once written: `request-card`'s checks, its
    problems to fix and a checker for their verdicts. Counts, card numbers and item ids only."""
    if not E.in_work(work, E.REQUEST_FILE):
        return nxt
    code, out = call(E, ["request-card", "--work", work])
    if not isinstance(out, dict):
        return nxt
    fixes = (
        [out["error"]]
        if out.get("error")
        else ["%s: fix it and run `turn` again" % p for p in out.get("problems") or []]
    )
    waiting = (out.get("verdicts") or {}).get("waiting") or 0
    folder = os.path.abspath(work)
    against = (
        E.requested_advice(work) if waiting else None
    )  # also for a later request's checker (#941)
    if waiting and not E.in_work(work, E.REQUEST_EVIDENCE):
        if ledger_flags(E, work)["helpers"]:
            nxt.setdefault("helpers", []).append(
                {
                    "role": "checker",
                    "agent": AGENT_CHECKER,
                    "description": "Check sources",
                    "model": ledger_flags(E, work)["checker"] or "opus",
                    "background": True,
                    "wait": False,
                    "once": "unless one is checking these cards already",
                    "brief": 'Follow %s. List: %s. Write: %s. Scope: cards.%s%s Reply only "done".'
                    % (
                        os.path.join(SKILL, "references", "evidence_check.md"),
                        os.path.join(folder, E.REQUEST_FILE),
                        os.path.join(folder, E.REQUEST_EVIDENCE),
                        " Against them: %s." % against if against else "",
                        network_log(folder, "checker"),
                    ),
                }
            )
        else:
            nxt["verify"] = (
                "check the requested card(s) yourself and write each verdict line into %s, with only "
                "a `## Cards` section (evidence_self_check.md, evidence_check.md §8)"
                % os.path.join(folder, E.REQUEST_EVIDENCE)
            )
            if against:
                nxt["verify"] += (
                    "; what the bank holds against them: %s (evidence_scope.md §2)" % against
                )
            nxt.setdefault("read", []).append(
                ref("evidence_self_check.md", "no checker: the requested cards")
            )
            nxt["read"].append(ref("evidence_check.md", "the cards' verdict lines", "§8"))
    elif waiting:
        fixes.append(
            "%d requested card(s) have no verdict yet in %s: a later request needs the checker again"
            % (waiting, os.path.join(folder, E.REQUEST_EVIDENCE))
        )
    if fixes:
        nxt.setdefault("fix", []).extend(fixes)
    return nxt


def presenting(E, work, text):
    """The first part, printed by `present`: the text the learner is to see, and nothing else of it,
    with the lines the start gave to open it."""
    nxt = dict(E.work_info(work).get(FIRST_KEY) or {})
    nxt["present"] = text.strip()
    nxt["send"] = "the lines %s, then `present` exactly as printed" % (
        "in `say`" if nxt.get("say") else "`say` gave at the start"
    )
    if nxt.get("attach"):
        nxt["send"] += "; with the file in `attach` attached to the message"
    nxt["then"] = PRINTED
    return in_two(E, nxt)


def drafted(E, work, part="questions", at=None):
    """The draft of the part's feedback (`draft --part`): the final feedback, or with a case to follow,
    the questions' feedback and then the case exactly as printed. `at`: `turn --at`, for its stamp."""
    code, out = call(E, ["draft", "--work", work, "--part", part], at=at)
    if code:
        return {"mark": grading_form(work, part), "fix": [error_of(out)], "then": "turn"}
    nxt = {
        "draft": os.path.join(os.path.abspath(work), out["file"]),
        "result": trimmed(out),
        "then": "turn --sent",
    }
    if out.get("case_set_aside"):  # the learner ended the round before the case (#140)
        told, left = bool(E.in_work(work, E.FEEDBACK_QUESTIONS_FILE)), out["questions_left"]
        nxt["send"] = (
            "the final feedback without the case, written from the draft: its [live: …] parts written, "
            'without the draft\'s comment lines: %sone line: "%s" (never "sealed": rule 11), the round '
            "summary, reading, Listening for the topics answered, the reflection prompt (feedback_live.md §2)"
            % (
                "the feedback on %s, which has not gone out yet (nothing of the pieces that have), "
                % " and ".join(left)
                if told and left
                else "the questions' feedback went out already, so nothing of it again; "
                if told
                else "the questions' feedback, ",
                E.set_aside_line(work),
            )
        )
    elif out.get("final"):
        nxt["send"] = (
            "the final feedback, written from the draft: its [live: …] parts written, each finished "
            "block as it stands (grading.md §2.3), without the draft's comment lines; each rule "
            "explained once, in its numbered point; the round summary and the reflection prompt "
            "included (feedback_live.md §2%s)" % (" part 2" if part != "questions" else "")
        )
    else:  # a case follows: the questions' feedback, then the case in the same message
        code, text = call(E, ["present", "--work", work, "--block", "case"])
        if not E.in_work(work, E.SEALED_FILES[1]):  # its author stopped, or was never started
            flags = ledger_flags(E, work)
            nxt.update(writing(E, work, "case", flags["helpers"], flags["author"]))
            return nxt
        if code:
            nxt["fix"] = [error_of(text)]
        else:
            nxt["present"] = text.strip()
        nxt["send"] = (
            "the questions' feedback, written from the draft (its [live: …] parts written, each finished "
            "block as it stands, without the draft's comment lines; nothing that touches the case; it "
            'ends "The case follows."; feedback_live.md §2), then `present` exactly as printed, in '
            'one message; give `turn --sent` the feedback alone, to "The case follows.": the case is '
            "the engine's, never typed again; where you can send mid-turn, item by item instead, each "
            "piece sent as soon as it is written and given to `turn --sent --piece`, the last (the case "
            "sent after it) to `turn --sent`, without the case"
        )
    if out.get("final"):
        nxt = SENT.in_pieces(E, work, nxt, out)
    if out.get("cards_unverified"):
        nxt.setdefault("fix", []).append(
            "%d card(s) of these items have no verdict in the evidence file: check them "
            "and write their lines before the save (evidence_self_check.md, evidence_check.md §8)"
            % out["cards_unverified"]
        )
    return nxt


def to_mark(E, work, ph, nxt):
    """`nxt`, a draft refused for the marks, with what the answers' turn gave to mark by: that turn
    may have been another conversation's (store.md §6), which would otherwise mark without having
    opened the key. The files to open and `verify` every time (a part marked item by item has marks
    in, whoever goes on with it), the briefs while not one mark of the part is in."""
    shape = dict(ph["shape"], case=False) if ph.get("ended") else ph["shape"]
    out = answered(E, work, {}, ph["part"], shape, from_form=True)
    if any_mark(E, work, ph["part"]):
        return dict(nxt, open=out["open"], verify=out["verify"])
    out.pop("result")
    coding = {k: v for k, v in out["mark"].items() if k == "coding"}  # when the items are coded
    out["mark"], out["fix"] = dict(nxt["mark"], **coding), nxt["fix"] + (out.get("fix") or [])
    briefs = SENT.joined(
        SENT.first_reads(E, work, ledger_flags(E, work), now=True), out.get("read")
    )
    out["read"] = [
        dict(r, why="unless this conversation has read it: %s" % r["why"]) for r in briefs
    ]
    return out


def any_mark(E, work, part):
    """Is any item of `part` (`questions`, `case` or `all`) marked in the grading form, in part or whole?"""
    try:
        form = E.load_json(os.path.join(work, E.ROUND_FILE))
    except E.CmeError:  # not valid JSON: the draft's own error says so
        form = {}
    items = form.get("items") if isinstance(form, dict) else None
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or part not in ("all", part_of(it)):
            continue
        marks = [e.get("mark") for e in it.get("rubric") or [] if isinstance(e, dict)]
        if any(marks) or it.get("correct") is not None:
            return True
    return False


def part_of(it):
    return "case" if it.get("type") == "case" else "questions"


def by_item(E, work, ph):
    """The questions' feedback is drafted and sent item by item (#717): they are marked while a case
    follows (not case_first), and the round was not ended."""
    shape = ph.get("shape") or shape_of(E, work)
    return (
        ph.get("phase") == MARKING
        and ph.get("part") == "questions"
        and shape["case"]
        and not shape["case_first"]
        and not ph.get("ended")
    )


def item_path(E, work, key):
    return os.path.join(os.path.abspath(work), E.DRAFT_ITEMS_DIR, key + ".md")


def next_item(E, work):
    """The first short question, in the feedback's order, not yet drafted alone; None when all are."""
    return next(
        (k for k in E.question_order(work) if not os.path.isfile(item_path(E, work, k))), None
    )


def unsent_items(E, work):
    """The items drafted alone whose piece has not gone out (#717), in the feedback's order."""
    drafted = [k for k in E.question_order(work) if os.path.isfile(item_path(E, work, k))]
    return E.feedback_unsent(work, drafted)


def unsent_line(E, work, keys):
    """Names each item drafted but not sent, with its draft, so that no piece is lost."""
    return (
        "drafted, not sent yet: %s: send it first (`turn --sent --piece`), or where you cannot send "
        "mid-turn, first in the message with the rest"
        % "; ".join("%s (%s)" % (k, item_path(E, work, k)) for k in keys)
    )


def item_drafted(E, work, at=None):
    """Marking the questions while a case follows (#717): every mark in before any item was drafted
    alone, the whole draft as before; else the next item's draft, once its own marks are in, its
    feedback to send ahead while the next is marked; the last item's ends the part, with the case.
    A piece drafted and not sent (a turn lost before `turn --sent --piece`) is named each time."""
    waiting = unsent_items(E, work)
    key = next_item(E, work)
    if key is None or key == E.question_order(work)[0]:
        whole = drafted(E, work, "questions", at)
        if "draft" in whole or key is None:
            return whole
    code, out = call(E, ["draft", "--work", work, "--part", "questions", "--item", key], at=at)
    if code:
        fix = ([unsent_line(E, work, waiting)] if waiting else []) + [error_of(out)]
        return {"mark": grading_form(work, item=key), "fix": fix, "then": "turn"}
    if out.get("last"):  # the whole draft is written: the last piece goes with the case
        nxt = drafted(E, work, "questions", at)
        nxt["draft"] = item_path(E, work, key)
        nxt["send"] = (
            'the feedback on %s, written from its draft as the pieces before it; it ends "The case '
            'follows."; then `present` exactly as printed, in one message (pieces you could not send '
            "go first in it%s)"
            % (
                key,
                ": " + "; ".join("%s, %s" % (k, item_path(E, work, k)) for k in waiting)
                if waiting
                else "",
            )
        )
        if waiting:
            nxt.setdefault("fix", []).insert(0, unsent_line(E, work, waiting))
        return nxt
    nxt = {
        "draft": item_path(E, work, key),
        "result": trimmed(out),
        "send": "the feedback on %s, written from its draft (its [live: …] parts written, each finished "
        "block as it stands, without the comment lines; nothing that touches the case), now, given "
        "to `turn --sent --piece`; where you cannot send mid-turn, keep it for one message with the "
        "rest and run `turn`" % key,
        "then": "turn --sent --piece",
    }
    if waiting:
        nxt["fix"] = [unsent_line(E, work, waiting)]
    if out.get("cards_unverified"):
        nxt.setdefault("fix", []).extend(
            [
                "%d card(s) of %s have no verdict in the evidence file: write their lines before the "
                "save (evidence_check.md §8)" % (out["cards_unverified"], key)
            ]
        )
    return nxt


def grading_form(work, part="questions", item=None, by_item=False):
    what = (
        "every MCQ's `correct` and every rubric element hit, partial or missed with the learner's words (an "
        "`optional` one hit or `not done`), and of each miss the `cause` (coding_cause.md), what it `asks` for "
        "and what leaving it out would have changed (`changes`, `without`), before any prepared text is used "
        "(grading.md §2.1)"
    )
    if part != "questions":
        what += "; the case's rubric by stage"
    if item:
        what = "%s's marks: %s" % (item, what)
    elif by_item:
        what += "; item by item in the feedback's order: mark the first, then `turn` drafts it"
    return {"form": os.path.join(os.path.abspath(work), "round.json"), "what": what}


def deck_at_save(E, work):
    """A page store whose round has cards in its kits (or cards, suspensions or answers still owed to
    the deck): the save sends them to the deck itself, so it needs the deck's summary first
    (`save --deck`, deck.md §2); a round whose reflection never comes still reaches the deck."""
    info = E.work_info(work)
    if E.store_kind(info) != "page":
        return False
    if ledger_flags(E, work)["deck"]:
        return True
    try:
        st, _ = E.current_ledger(work, info)
    except E.CmeError:
        return False
    if not E.flashcards_on(st):
        return False
    files = E.card_files(work)
    return any(E.CARD_OPEN_RE.search(files.get(k) or "") for k in E.KIT_FOR.values())


def deck_ref(E, work, why, section):
    """The reference on the deck for where this learner's cards live: a deck page of its own has
    steps of its own beside deck.md's."""
    if not on_page(E, work):
        why += "; the cards live on a deck page of its own: its steps are here"
        return ref("deck_own.md", why, section)
    return ref("deck.md", why, section)


def on_page(E, work):
    try:
        return E.deck_home(E.current_ledger(work, E.work_info(work))[0]) == "page"
    except E.CmeError:
        return True


def deck_then(E, work):
    given = '{"summary": …}' if on_page(E, work) else '{"url": …, "summary": …}'
    return "turn --deck '<%s>'" % given


def deck_step(E, work):
    return {
        "read": [
            deck_ref(
                E,
                work,
                "the save sends the round's cards to the deck: read its summary first",
                "§2",
            )
        ],
        "then": deck_then(E, work),
    }


def saved(E, work, args):
    deck = getattr(args, "deck", None)
    if not deck and read_phase(E, work)["phase"] == SAVING and deck_at_save(E, work):
        return dict(deck_step(E, work), mark=completing(work))
    code, out = call(E, ["save", "--work", work] + (["--deck", deck] if deck else []), at=args.at)
    if code:
        nxt = {"mark": completing(work), "fix": [error_of(out)], "then": "turn"}
        if "plugin" in error_of(out):
            nxt["read"] = [ref("store.md", "the save was refused", "§6")]
        return nxt
    nxt = {"result": trimmed(out), "publish": publish(E, work, out)}
    if out.get("warnings"):
        nxt["fix"] = [
            "%s: fix it in the form and run `turn` again (the round is saved again), or leave it when "
            "nothing is wrong" % w
            for w in out["warnings"]
        ]
    if out.get("deck"):
        deck_files(nxt, out)
        if out["deck"].get("cards"):
            nxt["say"] = [
                {
                    "line": "%d new card%s now in their deck (deck.md)"
                    % (out["deck"]["cards"], " is" if out["deck"]["cards"] == 1 else "s are"),
                    "as": "one line, in your words, before asking for the reflection",
                }
            ]
        n = out["deck"].get("suggestions") or 0
        if n:  # the learner's card suggestions, read now: the next preparation answers them
            nxt.setdefault("say", []).append(
                {
                    "line": "%s with the author: the next round's preparation, after the "
                    "reflection, rewrites the card or says why not (deck.md §5)"
                    % (
                        "their card suggestion is"
                        if n == 1
                        else "%d of their card suggestions are" % n
                    ),
                    "as": "one line, in your words, before asking for the reflection",
                }
            )
    nxt["read"] = publishing_reads(out)
    if nxt["result"].get("bank"):  # the learner's own claims bank, in a repository (ADR 0044)
        nxt["bank"] = nxt["result"].pop("bank")
    if ledger_flags(E, work)["claims_bank"]:  # after the reply, outside the wait (#713)
        nxt["read"].append(
            ref(
                "live_findings.md",
                "behind the scenes, before the reflection arrives: the facts you read on a page "
                "while grading, for the claims bank",
            )
        )
        nxt["findings"] = os.path.join(os.path.abspath(work), E.LIVE_FINDINGS_FILE)
    if not nxt["read"]:
        del nxt["read"]
    nxt["end"] = "Saved so far; your reflection completes the record."
    nxt["then"] = "wait"
    return nxt


def closed(E, work, args):
    argv = ["close", "--work", work] + (["--deck", args.deck] if args.deck else [])
    code, out = call(E, argv, at=args.at)
    if code:
        nxt = {"mark": reflection_form(work), "fix": [error_of(out)], "then": "turn"}
        if not E.in_work(work, E.PART_B_FILE):  # part B is still to write, too
            again = reflecting(E, work, {})
            nxt.update({k: again[k] for k in ("mark", "write", "read", "then")})
        return nxt
    say = []
    if out.get("bank_moved"):  # an existing learner's own claims bank, said once (#842)
        say.append({"line": out["bank_moved"], "as": "word for word"})
    if out.get("next_block"):
        say.append({"line": out["next_block"].get("line"), "as": "word for word"})
    if out.get("time_hint"):
        say.append({"line": out["time_hint"], "as": "one line"})
    if out.get("fact_gaps_closed"):  # the gaps the fact-gap pass closed, listed once (#205)
        say.append(
            {
                "line": out["fact_gaps_closed"]["say"],
                "as": "one line, in your words, then the gaps of `result.fact_gaps_closed.gaps` as a "
                "short list (each gap's label and text)",
            }
        )
    to_sign = out.get("to_sign") or {}
    if to_sign.get("line"):  # figures in use nobody has signed, and cards that wait (#842)
        say.append({"line": to_sign["line"], "as": "word for word, one line"})
    waiting = out.get("cards_waiting") or {}
    if waiting.get("line"):  # cards waiting for a signature, and where to sign (#711)
        say.append({"line": waiting["line"], "as": "word for word, one line"})
    lost = out.get("cards_lost") or {}
    if lost.get("line"):  # those on a claim that a dispute of this round put in doubt (#905)
        say.append({"line": lost["line"], "as": "word for word, one line"})
    lost = out.get("cards_not_held") or {}
    if lost.get("line"):  # those on a claim that the learner's bank does not hold (#839)
        say.append({"line": lost["line"], "as": "word for word, one line"})
    wording = out.get("cards_wording") or {}
    if wording.get("line"):  # those that no signature releases as they are worded
        say.append({"line": wording["line"], "as": "word for word, one line"})
    marked = out.get("cards_unsigned") or {}
    if marked.get("line"):  # the deck's cards no physician has signed (#756)
        say.append({"line": marked["line"], "as": "word for word, one line"})
    papers = out.get("papers") or {}
    if papers.get("line"):  # papers worth adding (#277): one line, as it stands
        say.append({"line": papers["line"], "as": "word for word, one line"})
    net = out.get("network") or {}
    if net.get("line"):  # sites to add to Allowed websites (#670): a week apart at most
        say.append(
            {
                "line": net["line"],
                "as": "word for word, then the sites of `result.network.sites`, one a line, "
                "ready to paste; a site the learner will not add: `network --decline <site>`",
            }
        )
    deliver = (out.get("cards") or {}).get("deliver")  # the Anki file, attached to the close (#132)
    if out.get("deck"):
        say.append(
            {"line": "the new cards are in their deck (deck.md)", "as": "one line, in your words"}
        )
    if deliver:
        say.append(
            {
                "line": "the Anki file of this round's cards is attached%s: it imports into Anki"
                % (" as well" if out.get("deck") else ""),
                "as": "one line, in your words",
            }
        )
    offer = out.get("websites_offer") or {}
    if offer.get("line"):  # the websites' setup, once, in the first close (#599)
        say.append(
            {
                "line": offer["line"],
                "as": "word for word, the message's last line; the next round's preparation does not "
                "wait for the answer. Yes: `websites_setup.md`. No: `settings --config "
                "'{\"websites_reminder\": false}'`, publish its `files`, and never ask again",
            }
        )
    nxt = {
        "result": trimmed(out),
        "send": "the close, in one message: what was saved (topics tested, score, session ID, the number of "
        "items due over the next few days), in one line how the reflection changed the plan, when the "
        "next session fits; then the lines in `say`",
        "publish": publish(E, work, out),
        "then": "turn --sent",
    }
    notes = COPIES.notes_line(E, work)
    if notes:  # for whoever maintains the skill, not in the message (#705)
        nxt["result"]["app_notes"] = notes
    if say:
        nxt["say"] = say
    if out.get("deck"):
        deck_files(nxt, out)
    if deliver:  # goes with the message, not to the store (ADR 0020)
        nxt["attach"] = [deliver["attach"]]
        nxt["send"] += (
            "; with the file in `attach` attached to this message (it is in the work folder, "
            "which the learner cannot open: never say it is in their folder)"
        )
    if out.get("signing_setup"):  # the page to be set up for signing (#842)
        nxt["result"].pop("signing_setup", None)
        nxt.setdefault("read", []).append(ref("signing_setup.md", out["signing_setup"]))
    if out.get("bank"):  # the learner's own claims bank, in a repository (ADR 0044)
        nxt["bank"] = nxt["result"].pop("bank", out["bank"])
    if out.get("testing_cards") or ledger_flags(E, work)["testing"]:
        nxt.setdefault("read", []).append(
            ref("requests.md", "testing mode: the close's check", "§2")
        )
    if out.get("warnings"):
        nxt["fix"] = list(out["warnings"])
    if out.get("fact_gap_pass"):  # #205: once, in a job of its own after this close
        nxt.setdefault("read", []).append(
            ref("backfill.md", "after the close: `fact_gap_pass`", "Fact-only gaps")
        )
    if papers.get("changed"):  # the papers list goes back beside the library's index (#277)
        nxt.setdefault("read", []).append(
            ref(
                "evidence_library.md",
                "after the close: put the papers list back",
                "Papers worth adding",
            )
        )
    if any(e.get("what") == "sent:close" for e in E.read_times(work)["stamps"]):
        for k in (
            "send",
            "say",
            "attach",
        ):  # run again after a correction: publish it, never a second close
            nxt.pop(k, None)  # (the Anki file went with the close)
        nxt["then"] = "done"
    nxt.setdefault("read", []).extend(publishing_reads(out))
    if not nxt["read"]:
        del nxt["read"]
    return nxt


def publish(E, work, out):
    info = E.work_info(work)
    pub = {"files": out.get("files") or [], "store": E.store_kind(info)}
    if pub["store"] == "folder":
        pub["run"] = "python3 %s publish --work %s" % (CME, os.path.abspath(work))
    return pub


def deck_files(nxt, out):
    """The files for a deck page of its own; cards on the main page go with the store's `files`."""
    if out["deck"].get("home") != "page":
        nxt["publish"]["deck"] = out["deck"].get("files") or []


def publishing_reads(out):
    if any(f.get("as") == "index.html" for f in out.get("files") or []):
        return [
            ref(
                "publishing_page_update.md",
                "index.html is in the publish set: the page is updated once",
            )
        ]
    return []


def ledger_flags(E, work):
    """What the ledger says of this round's extras and helpers (the job's current ledger)."""
    info = E.work_info(work)
    try:
        st, _ = E.current_ledger(work, info)
    except E.CmeError:
        return {
            "helpers": False,
            "testing": False,
            "listening": False,
            "figures": True,
            "spotify": False,
            "evidence": "full",
            "author": None,
            "checker": None,
            "deck": False,
            "labels": None,
            "claims_first": False,
            "claims_bank": False,
        }
    led = E.deck_ledger(st)
    page = E.store_kind(info) == "page"
    return {
        "helpers": E.speed_settings(st)["helpers"],
        "signed_only": E.signed_only(st),
        "testing": E.speed_settings(st)["testing"],
        "listening": E.listening_status(st)["on"],
        "figures": E.figures_status(st)["on"],
        "spotify": bool(st["config"]["spotify"]),
        "evidence": E.usage_status(st).get("evidence") or "full",
        "author": E.usage_status(st).get("author"),
        "checker": E.usage_status(st).get("checker"),
        "deck": page and bool(led["owed"] or E.deck_suspend_owed(st)),
        "labels": E.labels_needed(st),
        # preparation ahead only: the author's brief is author_claims.md (spec #394, issue #402)
        "claims_first": E.claims_first(st),
        # the round's findings and disputed claims go to the learner's claims bank at the close (#713)
        "claims_bank": E.own_bank(st) is not None,
    }


# ---------------------------------------------------------------- a message from the learner


def reveals_out(E, work):
    """Has any of the questions' feedback gone out? Its first words reveal every short question."""
    return bool(E.in_work(work, E.FEEDBACK_QUESTIONS_FILE))


def takes(E, work, ph):
    """The labels the learner's next message may carry now: the phase's, less a dispute or a score set
    before any grade has gone out, an answer or an end-round once the learner ended the round, and an
    answer to the short questions once their keys are out."""
    p = ph["phase"]
    out = list(EXPECT.get(p, []))
    if not (reveals_out(E, work) or E.in_work(work, E.FEEDBACK_FILE)):
        out = [x for x in out if x not in AFTER_GRADE]
    if ph.get("ended"):
        out = [x for x in out if x not in ("answer", "end-round")]
    if p == MARKING and ph.get("part") == "questions" and reveals_out(E, work):
        out.remove("answer")  # the item drafts' first piece gave every short question's key
    if (
        "end-round" in out
        and p == MARKING
        and not (ph.get("part") == "questions" and (ph.get("shape") or {}).get("case"))
    ):
        out.remove("end-round")  # every answer is in: nothing is left to end
    return out


def why_not(ph, label):
    """Why `label` does not fit the round now, in one line."""
    p = ph["phase"]
    if p == CLOSED:
        return CLOSED_WHY
    if p == ENDED:
        return ENDED_WHY
    if p in (LATE, LATE_CLOSING, LATE_CLOSED):
        return LATE_WHY
    if ph.get("ended") and label in ("answer", "end-round"):
        return (
            "the learner ended the round: it closes on the short questions answered; a later answer is "
            "noted, not graded (label it notes)"
        )
    why = NOT_NOW.get(label)
    if isinstance(why, dict):
        why = why.get(p)
    return why or "this phase does not take it"


# a text the examiner writes that no file shows to be out: sent, perhaps, in a turn that ended before
# its filing (#705)
SENT_ALREADY = {
    STAGE2: "Stage 2 is",
    QFEEDBACK: "the questions' feedback is",
    FEEDBACK: "the final feedback is",
}
IF_SENT = "if it went out already, give it as sent to `turn --sent` now, and do not send it again"


def turn_message(E, args, ph, label, message):
    """File the learner's message under its label, if the phase takes it."""
    p, work = ph["phase"], args.work
    allowed = takes(E, work, ph)
    if label not in allowed:
        unsent = SENT.unsent_pieces(E, work) if p == FEEDBACK else []  # (#928)
        E.die(
            "a message labelled %s does not fit the round now (phase %s): %s; this phase takes: %s"
            % (label, p, why_not(ph, label), ", ".join(allowed) or "no message")
            + (
                "; %s not filed as sent: %s" % (SENT_ALREADY[p], IF_SENT)
                if p in SENT_ALREADY
                else ""
            )
            + "".join("; " + line for line in unsent)
        )
    if label == "end-round":
        return "end-round:notes", ending(E, args, ph, message)
    if label == "dispute":
        return "dispute:notes", disputing(E, args, ph, message)
    if label in ("set-score", "topic-stop"):
        return label + ":notes", setting(E, args, ph, label, message)
    if label == "card-request":
        return "card-request:notes", card_request(E, args, ph, message)
    if label == "answer":
        part = ANSWER_PART.get(p) or next(
            (x for x in reversed(ph["parts"]) if x in ANSWER_PART.values()), "questions"
        )
    else:
        part = {"notes": "notes", "reflection": "reflection"}[label]
    late = file_first_late(E, work, ph) if label == "answer" else None
    out = step(E, ["answer", "--work", work, "--part", part, "--text=" + message], at=args.at)
    filed = "%s:%s" % (label, part)
    if label == "notes":
        nxt = {"then": AFTER[p]}
        if p in SENT_ALREADY:
            nxt["fix"] = ["%s not filed as sent: %s" % (SENT_ALREADY[p], IF_SENT)]
        return filed, nxt
    if label == "reflection":
        nxt = reflecting(E, work, out)
        if p in (LATE, LATE_CLOSING):
            late_session_file(E, work, ph["late"], nxt)
        return filed, nxt
    now = read_phase(E, work)
    if now["phase"] == STAGE2:  # Stage 1 answered: the bank, never the case's key
        nxt = stage2_next(E, work)
    elif now["phase"] == QUESTIONS:  # case_first: Stage 1 answered, the short questions go out
        nxt = questions_next(E, work)
    elif now["phase"] == MARKING:
        nxt = answered(E, work, out, now["part"], now["shape"])
    else:
        nxt = {"then": AFTER[now["phase"]]}
    if late:
        nxt = first_late_next(E, work, nxt, part, now.get("shape") or shape_of(E, work))
    return filed, nxt


SEALED_OF = {"questions": (0,), "case": (1,), "all": (0, 1)}


def answered(E, work, out, part="questions", shape=None, from_form=False):
    """The last answers of `part` (`questions`, `case` or `all`) are in: what grading them needs. Their
    seal lifts now, and only theirs: the questions' answers with a case to follow open nothing of the case.
    `from_form`: depths and position notes from the grading form (an end-round, after the answers were filed)."""
    folder, flags = os.path.abspath(work), ledger_flags(E, work)
    shape = shape or {"case": False, "shorts": True, "case_first": False}
    sealed = [E.SEALED_FILES[i] for i in SEALED_OF[part] if E.in_work(work, E.SEALED_FILES[i])]
    opened, unchecked = [], []
    for name in sealed:
        opened.append(os.path.join(folder, name))
        if E.in_work(work, E.EVIDENCE_FOR[name]):
            opened.append(os.path.join(folder, E.EVIDENCE_FOR[name]))
        else:
            unchecked.append(name)
    read = []
    # coding (and listening) are in the examiner's composed brief, read while the learner answered; named
    # here only where none was composed. Before the final feedback, which carries both
    coding = None  # when the items are coded: never inside the wait for the questions' feedback
    if part == "questions" and shape["case"]:
        coding = "coding the items; a case follows, so behind the scenes this turn"
    elif part == "questions" or part == "all" or not shape["shorts"]:
        coding = "coding the items, before the final feedback"
    briefed = E.in_work(work, BRIEFS.EXAMINER_BRIEF + ".md")
    if coding and not briefed:
        read.append(ref("coding.md", coding))
    if flags["listening"] and read:
        read.append(ref("listening.md", "listening is on: the final feedback's Listening section"))
        if flags["spotify"]:
            read.append(ref("spotify.md", "the round's episodes also go to the learner's Spotify"))
    given = out_given(E, work, out, "all" if from_form else part)
    if any((d or {}).get("level", 1) > 1 for d in given["depth"]):
        read.append(ref("evidence_depth.md", "an item has an evidence depth above 1"))
    if given["positions"]:
        read.append(ref("disputes.md", "the learner has position notes on these topics"))
    each = part == "questions" and shape["case"] and not shape["case_first"]
    nxt = {
        "open": opened,
        "read": read,
        "mark": grading_form(work, part, by_item=each and not from_form),
        "result": trimmed(out),
    }
    if coding and briefed:
        nxt["mark"]["coding"] = coding + " (coding.md)"
    if unchecked:
        nxt["verify"] = (
            "no evidence file for %s: run its verification list now (grading_verify.md)"
            % " or ".join(
                "the questions" if n == E.SEALED_FILES[0] else "the case" for n in unchecked
            )
            + ("" if flags["helpers"] else ", as evidence_self_check.md says")
        )
        read.append(ref("grading_verify.md", "a part has no evidence file: its verification list"))
        if not flags["helpers"]:
            read.append(
                ref("evidence_self_check.md", "no checker ran: you check the evidence yourself")
            )
            read.append(ref("evidence_check.md", "its steps and forms", "§0, §1.1, §3, §4, §8"))
    else:
        bank = ": the claims bank first (claims_search.md), then the web"
        nxt["verify"] = "search only for what the answers raise (grading.md §1)%s" % (
            bank if flags["claims_first"] else ""
        )
    once = sorted({k for name in sealed for k in E.keys_read_once(work, name)})
    if once:  # #773: one helper has read it, or none yet
        nxt["verify"] += (
            ". The key of %s rests on a dose, a threshold or another figure that is not read twice: "
            % ", ".join(once)
        ) + (
            "before you mark, open the source its evidence names and read the figure yourself, all in one batch "
            "(grading.md §1, Figures)"
            if flags["helpers"] and not flags.get("signed_only") and not unchecked
            else "mark no answer down for that figure alone (grading.md §1, Figures)"
        )
    if (out.get("form") or {}).get("rubric_missing"):
        nxt["fix"] = [
            "the key of %s has no rubric block: mark against the key's best answer"
            % ", ".join(out["form"]["rubric_missing"])
        ]
    nokit = [E.KIT_FOR[n] for n in sealed if not E.in_work(work, E.KIT_FOR[n])]
    if nokit:  # an author not done, or none: the examiner writes those blocks (unprepared.md)
        nxt.setdefault("fix", []).append(
            "no kit (%s): the draft marks every block it lacks `[live: no prepared text …]`; write those parts "
            "yourself from the key (grading.md §2.3)"
            % ", ".join(os.path.join(folder, k) for k in nokit)
        )
    if not (part == "questions" and shape["case"]):  # the round's last grading: cards that waited
        waiting_cards(E, work, nxt)
    if not nxt["read"]:
        del nxt["read"]
    nxt["then"] = "turn"
    return nxt


def waiting_cards(E, work, nxt):
    """Cards the learner asked for before anything they came from was graded wait for the round's
    last grading (requests.md §4): now is when they are written."""
    if any(
        name == "notes" and text.startswith(CARD_HEAD)
        for name, text in E.answer_blocks(E.in_work(work, E.ANSWERS_FILE))
    ) and E.work_flashcards_on(work):
        nxt.setdefault("read", []).extend(
            [
                ref("requests.md", "a card was asked for in this round", "§4"),
                ref("standards_cards.md", "writing the card (rule 13)"),
                ref("standards_cards_writing.md", "writing the card (rule 13: known facts)"),
            ]
        )
        nxt.setdefault("write", []).append(
            {
                "file": os.path.join(os.path.abspath(work), E.REQUEST_FILE),
                "what": "the card(s) the learner asked for that waited until the round was graded (requests.md §4), "
                "then run `turn`: it checks them",
            }
        )
    return nxt


def out_given(E, work, out, part):
    """Evidence depths and position notes for the items graded now: from what `answer` printed, and with
    every part graded at once (case_first) from the grading form, where `answer` noted the earlier part's."""
    depth = list((out.get("depth") or {}).values())
    positions = bool(out.get("positions"))
    if part == "all":
        try:
            form = E.load_json(os.path.join(work, "round.json")) or {}
        except E.CmeError:
            form = {}
        for it in form.get("items") or []:
            given = (it.get(E.FORM_GIVEN) or {}) if isinstance(it, dict) else {}
            if given.get("depth"):
                depth.append(given["depth"])
            positions = positions or bool(given.get("positions"))
    return {"depth": depth, "positions": positions}


ADD_RE = re.compile(r"^[ \t>*_`-]*Add if not ordered[ \t*_`]*:[ \t*_`]*(.+?)\s*$", re.M | re.I)


def stage2_next(E, work):
    """Stage 1 is answered: Stage 2 goes out, assembled from the results bank (`present --block bank`),
    the only part of the case read before its final answers. It holds no key and no diagnosis."""
    code, text = call(E, ["present", "--work", work, "--block", "bank"])
    if code:
        return {
            "fix": [
                error_of(text) + ": Stage 2 cannot be assembled without the results bank; have the "
                "case's author add it, then run `turn`"
            ],
            "then": "turn",
        }
    bank = text.strip()
    nxt = {"bank": bank}
    add = [m.group(1) for m in ADD_RE.finditer(bank)]
    if add:
        nxt["add_if_not_ordered"] = add
    nxt["send"] = (
        "Stage 2, assembled from `bank`, without grading, comment, hint or reaction: the results of "
        "every test the learner ordered (normal, non-specific and abnormal alike); the tests "
        '`add_if_not_ordered` names that the learner did not order, as "Results also available '
        '(ordered by the admitting team)"; the course; the Stage 2 questions. A test not in the bank '
        "gets a realistic result written now, consistent with the bank"
    )
    nxt["then"] = "turn --sent"
    return nxt


def questions_next(E, work):
    """case_first: Stage 1 is answered and the short questions go out, exactly as printed."""
    if not E.in_work(work, E.SEALED_FILES[0]):  # their author stopped, or was never started
        flags = ledger_flags(E, work)
        return writing(E, work, "questions", flags["helpers"], flags["author"])
    code, text = call(E, ["present", "--work", work, "--block", "questions"])
    if code:
        return {"fix": [error_of(text)], "then": "turn"}
    return {
        "present": text.strip(),
        "send": "`present` exactly as printed, without comment on the case",
        "then": PRINTED,
    }


def reflecting(E, work, out):
    folder, flags = os.path.abspath(work), ledger_flags(E, work)
    nxt = {
        "mark": reflection_form(work),
        "write": [
            {
                "file": os.path.join(folder, E.PART_B_FILE),
                "what": "part B: discussion verbatim, grade changes, coded analysis, errata from the save's "
                "`errata_to_log` (session_log.md §3)",
            }
        ],
        "read": [ref("session_log.md", "writing part B", "§3")],
        "result": trimmed(out),
    }
    earlier = settled_earlier(E, work)
    if earlier:  # settled or set earlier in the round: their entries go into this form
        nxt["mark"] = dict(
            nxt["mark"],
            what=nxt["mark"]["what"]
            + "; from earlier in the round (the notes): "
            + "; ".join(earlier)
            + " (disputes.md)",
        )
        nxt["read"].append(
            ref(
                "disputes.md",
                "a dispute, a score or gap set or a topic stopped earlier in the round",
            )
        )
    if E.learner_library(work) and E.round_paper_notes(work):  # papers worth adding (#277)
        nxt["read"].append(
            ref(
                "evidence_library.md",
                "this round settled claims from papers: bring in the library's papers list "
                "before the close",
                "Papers worth adding",
            )
        )
    if flags["deck"]:
        nxt["read"].append(
            deck_ref(E, work, "the close sends cards (or their suspensions) to the deck", "§2")
        )
        nxt["then"] = deck_then(E, work)
    else:
        nxt["then"] = "turn"
    return nxt


def late_session_file(E, work, late, nxt):
    """The late close takes the round's session document from the store copy (store.md §6), which a
    start does not read: read it first."""
    info = E.work_info(work)
    rel = E.session_path(late.get("session"))
    if not E.store_file(work, info, rel):
        nxt.setdefault("fix", []).append(
            "read %s from the store into the store copy, as %s, before `turn` closes the reflection"
            % (rel, os.path.join(info.get("store") or "", *rel.split("/")))
        )
    return nxt


def reflection_form(work):
    return {
        "form": os.path.join(os.path.abspath(work), "reflection.json"),
        "what": "comfort and performance 1-5, solid and shaky areas (each shaky area a precise gap on a "
        "blueprint ID), grade changes, as the form's `_form` says",
    }


def completing(work):
    return {
        "form": os.path.join(os.path.abspath(work), "round.json"),
        "what": "complete the grading: mastery, confidence, coding (coding.md), gaps, key_learning, "
        "reading, listening and figures as given in the feedback; `save` fills in the rest",
    }


# ---------------------------------------------------------------- the text just sent
#
# In turn_sent.py beside this file (issue #683): `turn_sent`, the questions' feedback and its pieces,
# and the late first message. Loaded here as cme.py loads this file (`cmd_turn`): compiled and run
# from its source, so nothing is written into the skill, and handed this file's names as `T`.


class Names:
    """A namespace's names as attributes, read when used, so one defined later is found."""

    def __init__(self, names):
        self.__dict__ = names


def beside(name):
    """A part of the round's turns kept in a file of its own beside this one, with this file's
    names as its `T`."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
    part = {"__name__": "cme_" + os.path.splitext(name)[0], "__file__": path}
    with open(path, encoding="utf-8") as fh:
        exec(compile(fh.read(), path, "exec", dont_inherit=True), part)
    part["T"] = Names(globals())
    return Names(part)


SENT = beside("turn_sent.py")
turn_sent = SENT.turn_sent
pieces_open = SENT.pieces_open
first_filed = SENT.first_filed
file_first_late = SENT.file_first_late
first_late_next = SENT.first_late_next

# In turn_briefs.py beside this file (ADR 0050): one brief per helper, and the examiner's, composed from
# the references and cut to the round.
BRIEFS = beside("turn_briefs.py")

# In turn_copies.py beside this file (issue #705): the messages as the plugin's hook kept them, filed
# without being typed again, and the message that went out and was never filed.
COPIES = beside("turn_copies.py")


def behind_the_scenes(E, work, shape, flags):
    """The helpers to start once the first message is out (unprepared.md): a checker for each sealed
    file without its evidence file, and an author for what the round still lacks, the short questions
    before the case; a checker for a sealed file an author is still to write starts after that author.
    Their briefs carry paths for the helper, and nothing of any file's content."""
    helpers, later = [], []
    for sealed in E.SEALED_FILES:
        if E.in_work(work, sealed) and not E.in_work(work, E.EVIDENCE_FOR[sealed]):
            helpers.append(checker(E, work, sealed, flags["evidence"], flags["checker"]))
    if shape["shorts"] and not E.in_work(work, E.SEALED_FILES[0]):  # case_first, written now
        helpers.append(author(work, "questions", flags["author"], wait=True))
        later.append(E.SEALED_FILES[0])
    if shape["case"] and not E.in_work(work, E.SEALED_FILES[1]):  # the case with both kits
        helpers.append(author(work, "case", flags["author"], wait=True))
        later.append(E.SEALED_FILES[1])
    elif not shape["case"] and not E.in_work(
        work, "kit_questions.md"
    ):  # the kits, behind the scenes
        helpers.append(author(work, "case", flags["author"], wait=False))
    for sealed in later:
        helpers.append(
            dict(
                checker(E, work, sealed, flags["evidence"], flags["checker"]),
                after="the author above is done",
            )
        )
    return with_card_readings(E, work, work, helpers)


# ---------------------------------------------------------------- end-round, dispute, set-score, topic-stop,
# card request (#140)


def ending(E, args, ph, message):
    """The learner ends the round before its end ("I have to stop here"): the message goes in as notes,
    never as an answer, and the round closes on what was answered. With short questions answered it is
    graded, saved and closed on them alone, the case set aside to come back in a later round (unread, or
    left ungraded once the learner has seen it: `set_aside_line`); with nothing answered nothing is recorded."""
    work = args.work
    step(
        E,
        ["answer", "--work", work, "--part", "notes", "--text=" + message.strip("\n")],
        at=args.at,
    )
    E.stamp(work, END_STAMP, args.at, once=True)
    now = read_phase(E, work)
    if now["phase"] == ENDED:
        return {
            "say": [
                {
                    "line": "Stopped here: nothing could be graded yet, so nothing is recorded, and %s back "
                    "in a later round."
                    % ("these questions come" if not now["case"] else "the round's items come"),
                    "as": 'in your words, nothing of the round\'s content; never "sealed" (rule 11)',
                }
            ],
            "send": "the line in `say`, alone",
            "then": "done",
        }
    say = [
        {
            "line": E.set_aside_line(work),
            "as": 'in the final feedback, in these words or close to them; never "sealed" (rule 11)',
        }
    ]
    if E.in_work(work, E.DRAFT_FILES["questions"]) or E.in_work(work, E.FEEDBACK_QUESTIONS_FILE):
        nxt = drafted(
            E, work, "questions", args.at
        )  # the questions are marked: the final draft, without the case
    else:  # graded now, as the last part of the round
        nxt = answered(E, work, {}, "questions", dict(now["shape"], case=False), from_form=True)
    nxt["say"] = say + (nxt.get("say") or [])
    return waiting_cards(E, work, nxt) if "write" not in nxt else nxt


def dispute_pending(E, work):
    """Has the learner disputed something since the last reply filed? Whatever else they sent after
    it (a note, a score, an answer, the reflection) does not settle it; one reply settles all."""
    notes = [
        text
        for name, text in E.answer_blocks(E.in_work(work, E.ANSWERS_FILE))
        if name == "notes" and text.startswith((DISPUTE_HEAD, REPLY_HEAD))
    ]
    return bool(notes) and notes[-1].startswith(DISPUTE_HEAD)


def reply_first(E, work, nxt):
    """`nxt` after another message of the learner's, while a dispute still waits for its reply: the
    reply goes out and is filed before anything else, so that neither is filed as the other."""
    if dispute_pending(E, work):
        nxt.setdefault("fix", []).insert(
            0,
            "the learner's dispute still waits for its reply: send the reply first, in a message of its "
            "own, and give it to `turn --sent`; then run `turn` for the round's next step",
        )
        nxt["then"] = "turn --sent"
    return nxt


def disputing(E, args, ph, message):
    """A grade or a teaching point disputed (disputes.md): filed now, settled in the reply, which
    `turn --sent` files after it. A score set, a gap closed or a topic stopped is not argued: `setting`."""
    p, work = ph["phase"], args.work
    folder = os.path.abspath(work)
    step(
        E,
        [
            "answer",
            "--work",
            work,
            "--part",
            "notes",
            "--text=" + DISPUTE_HEAD + "\n" + message.strip("\n"),
        ],
        at=args.at,
    )
    nxt = {"read": [ref("disputes.md", "the learner disputes a grade or a teaching point")]}
    if p in (REFLECTION, CLOSING):
        nxt["mark"] = {
            "form": os.path.join(folder, "reflection.json"),
            "what": "a `grade_changes` entry for it whatever the outcome, with the new score in `items` "
            "when it changed, `claim` when the point rests on a claim of the evidence file, and `fault` "
            "(with a demand at "
            "fault `demand` and `limited_by`) when the learner was right or both views stand (disputes.md)%s"
            % ("" if p == CLOSING else ", once the reflection form is written"),
        }
    else:
        nxt["mark"] = {
            "form": os.path.join(folder, "round.json"),
            "what": "the corrected marks and score where the learner is right, before the save; its "
            "`grade_changes` entry, whatever the outcome (with `claim` when the point rests on a "
            "claim of the evidence file, and what was at `fault`), goes into the reflection form later (disputes.md)",
        }
    send = (
        "your reply, settling it now, in a message of its own (never with a part of the round or a feedback "
        "message: `turn --sent` files it as the reply, and `turn` takes no step until it is filed): re-check "
        "the point in the order of disputes.md (the record of the claim it rests on in the evidence file, "
        "then `evidence-match`, then the web when the learner cites a source or newer guidance, the claim "
        "is not signed or corroborated, is not verified or its source may have a newer edition, "
        "the first two are empty or disagree, or the argument is about "
        "something the claim does not address), settle what was at fault, the claim or the demand made on it, and "
        "name what you re-read; where the learner is "
        "right, or both positions are defensible, "
        "say so plainly and correct the model answer and the score; where the grade stands, say why with the "
        "specific source; never defend a grade by repeating it (disputes.md)"
    )
    if p == REFLECTION:
        send += (
            "; end it by asking for the reflection: the round closes only when that arrives. If this message "
            "is the reflection too, ask for nothing: after `turn --sent`, file the same message again with "
            "`--label reflection`"
        )
    elif p in (CASE, STAGE2, FINAL):
        send += "; briefly, then back to the case"
    nxt["send"] = send
    nxt["then"] = "turn --sent"
    return nxt


SET_LISTS = {
    "set-score": "`learner_scores` (a score) or `learner_closed_gaps` (a gap)",
    "topic-stop": "`learner_stops`",
}


def setting(E, args, ph, label, message):
    """A score the learner sets, a gap they close (disputes.md §1) or their Stop of a topic ("I know
    this, stop bringing it back", §2): their record, so it is done without arguing and never written as
    a dispute outcome. Filed now; it goes into the reflection form, the same before or after the save."""
    p, work = ph["phase"], args.work
    head = SET_HEAD if label == "set-score" else TOPIC_STOP_HEAD
    step(
        E,
        [
            "answer",
            "--work",
            work,
            "--part",
            "notes",
            "--text=" + head + "\n" + message.strip("\n"),
        ],
        at=args.at,
    )
    section = "§1" if label == "set-score" else "§2"
    nxt = {
        "read": [
            ref(
                "disputes.md",
                "a score or a gap the learner sets"
                if label == "set-score"
                else 'the learner\'s stop of a topic ("I know this, stop bringing it back")',
                section,
            )
        ]
    }
    entry = "an entry in %s, never a `grade_changes` outcome (disputes.md %s)" % (
        SET_LISTS[label],
        section,
    )
    nxt["mark"] = {
        "form": os.path.join(os.path.abspath(work), "reflection.json"),
        "what": entry
        + (
            ""
            if p == CLOSING
            else ", once the reflection form is written (the turn that "
            "files the reflection reminds you)"
        ),
    }
    send = (
        "one line that it is done, without arguing and without changing your grading (disputes.md %s)"
        % section
    )
    if p == REFLECTION:
        send += "; end it by asking for the reflection: the round closes only when that arrives"
    elif p in (CASE, STAGE2, FINAL, ASKED, QUESTIONS):
        send += "; nothing of an item not graded yet, then back to the round"
    nxt["send"] = send
    nxt["then"] = AFTER[p]
    return nxt


def settled_earlier(E, work):
    """Disputes, scores and gaps set and topics stopped earlier in the round (filed as notes behind
    their header lines): each needs its entry in the reflection form."""
    heads = {
        DISPUTE_HEAD: "`grade_changes` (one per dispute settled, whatever the outcome)",
        SET_HEAD: SET_LISTS["set-score"],
        TOPIC_STOP_HEAD: SET_LISTS["topic-stop"],
    }
    blocks = E.answer_blocks(E.in_work(work, E.ANSWERS_FILE))
    return [
        want
        for head, want in heads.items()
        if any(name == "notes" and text.startswith(head) for name, text in blocks)
    ]


def card_request(E, args, ph, message):
    """A card the learner asks for (requests.md §4): filed, and written only from an item graded
    so far; the same reply every time while nothing it could come from is graded (blinding)."""
    p, work = ph["phase"], args.work
    step(
        E,
        [
            "answer",
            "--work",
            work,
            "--part",
            "notes",
            "--text=" + CARD_HEAD + "\n" + message.strip("\n"),
        ],
        at=args.at,
    )
    if not E.work_flashcards_on(work):
        return {
            "say": [
                {
                    "line": "Flashcards are off in your settings, so no card is written; offer to turn them "
                    "back on.",
                    "as": "one line, in your words",
                }
            ],
            "read": [ref("requests.md", "flashcards off (Extras)", "§1")],
            "then": AFTER[p],
        }
    nxt = {"read": [ref("requests.md", "a card asked for in a round", "§4")]}
    if not E.marked_items(work):
        nxt["say"] = [
            {"line": "Noted: I'll make that card once the round is graded.", "as": "word for word"}
        ]
        nxt["then"] = AFTER[p]
        return nxt
    nxt["read"].append(ref("standards_cards.md", "writing the card (rule 13)"))
    nxt["read"].append(ref("standards_cards_writing.md", "writing the card (rule 13: known facts)"))
    nxt["write"] = [
        {
            "file": os.path.join(os.path.abspath(work), E.REQUEST_FILE),
            "what": "the card, appended as rule 13 gives it, naming the graded item the fact came from (or "
            "`round`); a fact from no item graded so far waits, with the reply in `say`'s "
            "second line (requests.md §4)",
        }
    ]
    nxt["say"] = [
        {
            "line": "I'll add that card to your deck at the close.",
            "as": "half a line, in your words",
        },
        {
            "line": "Noted: I'll make that card once the round is graded.",
            "as": "word for word instead, for a fact from no item graded so far",
        },
    ]
    # written: `turn` checks it (request-card) and starts its checker; in the reflection, the close does
    nxt["then"] = "turn" if AFTER[p] in ("wait", "turn") and p != REFLECTION else AFTER[p]
    return nxt


# ---------------------------------------------------------------- preparing the next round (#143)
#
# `turn --prepare` gives preparing ahead (preparing.md, prepare_only.md) the shape of a round: each call
# reads where the preparation stands from the job's `next/` folder, takes the step it waits for
# (`prepare`, `finish-prepare`, `finish-prepare --revised`, `tag-checks --results`, each as its own
# command would, steps noted alike) and prints one `next`. The phases, in order:
#
#   prepare            nothing planned in this job for the ledger as it stands: `prepare` runs
#   prepare_writing    planned; not written yet: the author (Parts all), or, with helpers and a round of
#                      short questions and a case (not case first), Parts questions+kit, then Parts case
#                      while the questions' checker starts on what is written (issue #387)
#   prepare_checking   written; an evidence file still missing (a checker per sealed file, the tag checkers)
#   prepare_finishing  written and checked (or no checker runs): `finish-prepare` runs, or its error is fixed
#   prepare_revising   sent back once (the one pass back): `finish-prepare --revised` runs; claims first
#                      with helpers (issue #423), first the re-check of each part (checks_recheck: the
#                      items, the claims and the stems that changed since they were checked, #926), waited for;
#                      again for what the author changes once the lint has stopped the revised round
#   prepare_sweep      stashed; the review sweep's results to file (`tag-checks --results`)
#   prepared           stashed, the sweep filed or none: nothing left
#
# The one mark of `turn`'s own is `next/turn_prepare.json` ({"plan": the plan file's checksum, "sent_back",
# "sweep", "handed": the sealed files whose checker was started while the case was written}):
# `finish-prepare` writes nothing when it sends a round back, so that the next call runs it
# with `--revised` is noted there; a mark for another plan (a `prepare` run since, on another ledger
# or day) counts for nothing.
# Nothing in a `next` names a topic, a key or the plan's content: paths, counts and file names only.

PREP = "prepare"
PREP_WRITING = "prepare_writing"
PREP_CHECKING = "prepare_checking"
PREP_FINISHING = "prepare_finishing"
PREP_REVISING = "prepare_revising"
PREP_SWEEP = "prepare_sweep"
PREPARED = "prepared"
PREP_PHASES = (
    PREP,
    PREP_WRITING,
    PREP_CHECKING,
    PREP_FINISHING,
    PREP_REVISING,
    PREP_SWEEP,
    PREPARED,
)
PREP_MARK = "turn_prepare.json"
PREP_THEN = "turn --prepare"
DECK_THEN = (
    "turn --prepare --deck '<json>'"  # the rewrites go to the deck when the round is stashed
)
PREP_LINT = "lint.md"
ALREADY = "a round is already prepared"


def prepares_ahead(E, work):
    """Does the ledger of this job prepare the next round ahead (`prepare_ahead`)?"""
    try:
        st, _ = E.current_ledger(work, E.work_info(work))
    except E.CmeError:
        return False
    return E.speed_settings(st)["prepare_ahead"]


def next_folder(E, work):
    return os.path.join(os.path.abspath(work), E.NEXT_DIR)


def digest(E, path):
    """What tells this plan file from another plan: its content's checksum (the engine's), so a
    work folder copied or restored, whatever that does to the files' times, keeps its mark."""
    return E.file_sha(path)


def prep_plan(E, work):
    """The plan in next/ when `prepare` made it from the job's ledger as it stands, else None."""
    path = os.path.join(work, E.NEXT_DIR, E.PLAN_FILE)
    if not os.path.isfile(path):
        return None
    try:
        plan = E.load_json(path) or {}
        st, _ = E.current_ledger(work, E.work_info(work))
    except E.CmeError:
        return None
    meta = plan.get("prepared") or {} if isinstance(plan, dict) else {}
    if meta.get("gen") != E.content_gen(st) or meta.get("session_id") != st.get("next_id"):
        return None
    return plan


def prep_mark(E, work):
    """`turn`'s mark for the plan in next/ as it stands ({} when none, or one for another plan)."""
    folder = os.path.join(work, E.NEXT_DIR)
    path = os.path.join(folder, PREP_MARK)
    try:
        mark = E.load_json(path) if os.path.isfile(path) else {}
    except E.CmeError:
        mark = {}
    plan = os.path.join(folder, E.PLAN_FILE)
    if (
        not isinstance(mark, dict)
        or not os.path.isfile(plan)
        or mark.get("plan") != digest(E, plan)
    ):
        return {}
    return mark


def set_mark(E, work, **values):
    folder = os.path.join(work, E.NEXT_DIR)
    mark = dict(prep_mark(E, work), plan=digest(E, os.path.join(folder, E.PLAN_FILE)), **values)
    E.save_json(mark, os.path.join(folder, PREP_MARK))


def prep_sealed(E, plan):
    """The sealed files the plan asks for, and the one without which nothing is stashed (the first
    part's, as `finish-prepare` reads it)."""
    counts = plan.get("counts") or {}
    shorts = bool((counts.get("mcqs") or 0) + (counts.get("focused") or 0))
    wanted = ([E.SEALED_FILES[0]] if shorts else []) + (
        [E.SEALED_FILES[1]] if counts.get("case") else []
    )
    return wanted, E.SEALED_FILES[0] if shorts else E.SEALED_FILES[1]


def filled(path):
    return os.path.isfile(path) and os.path.getsize(path) > 0


SPLIT_PARTS = "questions+kit"


def prep_split(plan, helpers):
    """Is this round written in two parts, so that the questions' checker starts while the case is
    written (issue #387)? Only with helpers, and a round of short questions and a case in the usual
    order: the author writes the questions first and the case after them (author.md §2)."""
    counts = (plan or {}).get("counts") or {}
    shorts = bool((counts.get("mcqs") or 0) + (counts.get("focused") or 0))
    return bool(
        helpers
        and shorts
        and counts.get("case")
        and plan.get("item_order") != "case_first"
        and plan.get("claims_first")
        is not True  # claims first: the checks start once all is written
    )


def part_written(E, work, sealed):
    """Are a part's sealed file and its kit both written in next/?"""
    folder = os.path.join(work, E.NEXT_DIR)
    return filled(os.path.join(folder, sealed)) and filled(os.path.join(folder, E.KIT_FOR[sealed]))


def evidence_whole(E, work, sealed):
    """Is a part's evidence file there with both its end lines (`Checked:`, `Keys contradicted:`)?
    A checker still at work may have written part of it."""
    path = os.path.join(work, E.NEXT_DIR, E.EVIDENCE_FOR[sealed])
    if not filled(path):
        return False
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    return E.checked_counts(text) is not None and E.contradicted_keys(text) is not None


def still_checking(E, work):
    """The sealed files whose checker was started while the case was written (the mark's
    `handed`) and whose evidence file is not whole yet: that checker is waited for, never started
    a second time while it may still be writing (issue #387)."""
    handed = prep_mark(E, work).get("handed") or []
    return [s for s in handed if not evidence_whole(E, work, s)]


def early_checker(E, folder, sealed, flags, wait):
    """The checker started on the questions while the case is written, as `next` lists it on
    later calls: `go_on`, already at work (start it anew only if it stopped without its file)."""
    helper = checker(E, folder, sealed, flags["evidence"], flags["checker"])
    return dict(helper, wait=wait, go_on=True)


def checked_parts(E, folder, plan):
    """Claims first: the files of the plan's round that are written and that its checker reads, the Under the
    hood explanation last (rule 17), a part of its own."""
    asked = prep_sealed(E, plan)[0]
    return [s for s in asked if filled(os.path.join(folder, s))] + E.concept_parts(folder, plan)


def unchecked(E, work, plan, revised=False):
    """The sealed files written whose evidence file is missing or empty; claims first (issue
    #404), whose three checks' files are not all whole (the evidence file is the engine's; after
    the one revision, `revised`, the re-check's files, issue #423)."""
    folder = os.path.join(work, E.NEXT_DIR)
    if plan.get("claims_first") is True:
        return [s for s in checked_parts(E, folder, plan) if E.checks_missing(folder, s, revised)]
    return [
        s
        for s in prep_sealed(E, plan)[0]
        if filled(os.path.join(folder, s)) and not filled(os.path.join(folder, E.EVIDENCE_FOR[s]))
    ]


def prep_stashed(E, work, plan):
    """Is this plan's round in the publish set as data/prepared.json?"""
    path = os.path.join(work, E.PUBLISH_DIR, *E.PREPARED_PATH.split("/"))
    try:
        doc = E.load_json(path) if os.path.isfile(path) else {}
    except E.CmeError:
        return False
    meta = plan.get("prepared") or {}
    return bool(
        isinstance(doc, dict)
        and doc.get("payload")
        and doc.get("gen") == meta.get("gen")
        and doc.get("session_id") == meta.get("session_id")
        and doc.get("made") == meta.get("made")
    )


def review_results(E, work, plan):
    """The review sweep's results files that are there (`review_results_<n>.md`)."""
    folder = os.path.join(work, E.NEXT_DIR)
    names = (plan.get("tag_checks") or {}).get("review_lists") or []
    paths = [os.path.join(folder, n.replace("_checks_", "_results_")) for n in names]
    return [p for p in paths if os.path.isfile(p)]


def read_prep_phase(E, work, helpers=None):
    """Where the preparation in this job stands, from next/ and the publish set alone."""
    plan = prep_plan(E, work)
    if plan is None:
        return PREP
    mark = prep_mark(E, work)
    if prep_stashed(E, work, plan):
        asked = plan.get("tag_checks") or {}
        return PREP_SWEEP if asked.get("review_lists") and not mark.get("sweep") else PREPARED
    first = prep_sealed(E, plan)[1]
    if not filled(os.path.join(work, E.NEXT_DIR, first)):
        return PREP_WRITING
    if mark.get("sent_back"):
        return PREP_REVISING
    if helpers is None:
        helpers = ledger_flags(E, work)["helpers"]
    case = os.path.join(work, E.NEXT_DIR, E.SEALED_FILES[1])
    if prep_split(plan, helpers) and not filled(case):
        return PREP_WRITING  # the case still to write, the questions' checker at work meanwhile
    if helpers and (unchecked(E, work, plan) or still_checking(E, work)):
        return PREP_CHECKING
    return PREP_FINISHING


def prep_only(E, work):
    """A job with no round in it (`turn --prepare --store`, or `open` alone): prepare-only mode,
    prepare_only.md: `prepare --if-needed --allow-unreflected`, and the one-line reply at the end."""
    return read_phase(E, work)["phase"] == START


def run_prepare(E, args):
    """`cme.py turn --prepare`: the next round's preparation, one step per call."""
    work = args.work
    if args.label or args.sent:
        E.die("--prepare takes no message: the learner is not part of a preparation")
    if getattr(args, "resume", False):
        E.die("--resume starts a round again: it does not go with --prepare")
    if getattr(args, "replace", False) and not args.store:
        E.die(
            "--replace sets aside the prepared round when a preparation starts: give it with "
            "`--prepare --store DIR`"
        )
    info = E.work_info(work) if os.path.isdir(work) else {}
    if args.store:
        if info and read_prep_phase(E, work) not in (PREP, PREPARED):
            E.die(
                "a preparation is under way in this work folder (phase %s): carry it on with "
                "`turn --prepare`, or use another work folder" % read_prep_phase(E, work)
            )
        if info and read_phase(E, work)["phase"] not in (START, CLOSED, ENDED):
            E.die(
                "a round is under way in this work folder (phase %s): carry it on with `turn`, or "
                "use another work folder" % read_phase(E, work)["phase"]
            )
        argv = ["open", "--work", work, "--store", args.store] + store_options(args)
        if getattr(args, "utc_offset", None) is not None:
            argv += ["--utc-offset", str(args.utc_offset)]
        step(E, argv, today=args.today)
    elif not info:
        E.die(
            "no job is open in the work folder %s: after a close, `turn --prepare` in the round's work "
            "folder; a session whose whole job is to prepare: `turn --work %s --prepare --store DIR`"
            % (work, work)
        )
    else:
        rph = read_phase(E, work)["phase"]
        if rph == CLOSED and not any(
            e.get("what") == "sent:close" for e in E.read_times(work)["stamps"]
        ):
            E.die(
                "the close is not sent yet: send it and give it to `turn --sent` first; the next round "
                "is prepared after it"
            )
        if rph not in (START, CLOSED):
            E.die(
                "a round is %s in this work folder (phase %s): the next round is prepared after its close"
                % ("ended" if rph == ENDED else "under way", rph)
            )
    flags = ledger_flags(E, work)
    rule_as_it_stands(E, work)
    ph = read_prep_phase(E, work, flags["helpers"])
    # its own cost (#913), before the step that may stash the round with it
    tokens, times = helper_figures(args)
    E.note_prep_cost(work, tokens, times=times)
    nxt = prep_step(E, args, ph, flags)
    now = read_prep_phase(E, work, flags["helpers"])
    if now in (PREP_CHECKING, PREP_FINISHING, PREP_REVISING) and nxt.get("then") != "done":
        ask_deck(E, work, nxt)  # every call that may stash, the one after a send-back too
    if now == PREPARED and nxt.get("then") != "done":
        for k, v in prep_done(E, work, flags).items():
            nxt[k] = nxt.get(k, []) + v if isinstance(v, list) else v
    nxt.setdefault("then", "done" if now == PREPARED else PREP_THEN)
    again = now == PREP_REVISING  # the revision's pass
    helper_ids(E, nxt, "preparation", again)
    if nxt.get("helpers"):  # each one's role and why it was started (#921)
        one = (prep_plan(E, work) or {}).get("claims_first") is True
        for h in nxt["helpers"]:
            h["job"] = helper_job(h, one)
        E.note_prep_helpers(work, nxt["helpers"], again)
    # the round's usage (#669), its preparation: what `next` read and started, the helpers that finished (#712)
    E.note_turn_load(work, "preparation", nxt, helper_tokens=tokens)
    print(json.dumps({"ok": True, "phase": now, "next": nxt}, ensure_ascii=False, indent=1))
    return 0


def rule_as_it_stands(E, work):
    """What the checker was given to rule on is held to the round as it stands (#940). Its author may have changed it
    since, where the packing stopped: a main decision is then ruled on anew. After a send-back the re-check does
    so (rechecking), once what its author had no leave to change is put back."""
    folder = next_folder(E, work)
    for sealed in () if prep_mark(E, work).get("sent_back") else E.SEALED_FILES:
        if filled(os.path.join(folder, sealed)) and E.checks_asked(folder, sealed) is not None:
            E.demands_to_check(folder, sealed)


def helper_job(helper, one_checker):
    """What a helper of a preparation is there to write, by its brief, so that one listed again while
    it works is known though its brief changed (#921): an author's Parts, a checker's file; `one_checker`
    (claims first): the round. None for an author who mends headers or kits: each time another job."""
    if helper["role"] == "checker" and one_checker:
        return "round"
    said = re.search(
        r" Parts: ([a-z+]+)\." if helper["role"] == "author" else r" Write: (.*?)\. ",
        helper["brief"],
    )
    return None if not said or said.group(1) == "headers" else os.path.basename(said.group(1))


def helper_figures(args):
    """What `--helper-tokens` gave: ([(id, tokens)], {id: milliseconds}), each for those that have it."""
    given = getattr(args, "helper_tokens", None) or []
    return (
        [(name, n) for name, n, _ in given if n is not None],
        {name: ms for name, _, ms in given if ms is not None},
    )


def helper_ids(E, nxt, phase, again=False):
    """Each helper `next.helpers` asks for gets an `id` (E.helper_id, #730), by which its tokens go
    back to `turn --helper-tokens ID=N`: two helpers of one role are never one figure."""
    for h in nxt.get("helpers") or []:
        if isinstance(h, dict) and "id" not in h:
            h["id"] = E.helper_id(phase, h.get("role"), h.get("brief"), again)


def prep_step(E, args, ph, flags):
    if ph == PREP:
        return planning(E, args, flags)
    if ph == PREP_WRITING:
        return prep_writing(E, args.work, flags, no_evidence=args.no_evidence)
    if ph == PREP_CHECKING and not args.no_evidence:
        return prep_checking(E, args.work, flags)
    if ph == PREP_REVISING and not args.no_evidence and flags["helpers"]:
        plan = prep_plan(E, args.work) or {}
        if plan.get("claims_first") is True:
            return rechecking(E, args, flags, plan)
    if ph in (PREP_CHECKING, PREP_FINISHING, PREP_REVISING):
        return finishing(E, args, flags, revised=ph == PREP_REVISING)
    if ph == PREP_SWEEP:
        return sweeping(E, args)
    return prepared_again(E, args.work)


def prepared_again(E, work):
    """Called again once all is done (a call repeated, or the one before it cut short before its
    `next` was acted on): the publish set as it stands, so a stashed round is never left unpublished."""
    files = E.publish_set(work, E.work_info(work))
    if not any(f.get("as") == E.PREPARED_PATH for f in files):
        return {}
    return {
        "publish": publish(E, work, {"files": files}),
        "fix": ["the round is prepared: publish these files if they are not in the store yet"],
    }


def planning(E, args, flags):
    """`prepare`: the next round planned into next/, from the job's ledger as it stands. Drafts of a
    plan no longer current are cleared first, so the author writes for this plan."""
    work = args.work
    folder = os.path.join(work, E.NEXT_DIR)
    for name in E.PREPARED_FILES + (
        E.CONCEPT_FILE,
        E.CONCEPT_EVIDENCE,
        PREP_LINT,
        E.LINT_SEEN_FILE,
        PREP_MARK,
        E.PREP_COST_FILE,
        E.CLAIMS_PLAN_FILE,
        E.CLAIMS_FOUND_FILE,
        E.LIBRARY_REACH,
    ):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            os.remove(path)
    E.checks_clear(folder)
    alone = prep_only(E, work)
    argv = ["prepare", "--work", work]
    # --replace matters only here: after a close the next round is always planned anew
    if alone:  # --replace (issue #390): the round prepared is set aside; it stays in the store
        # until this one is stashed over it, so a preparation that fails leaves it usable
        argv += (
            ["--allow-unreflected"]
            if getattr(args, "replace", False)
            else ["--if-needed", "--allow-unreflected"]
        )
    out = step(E, argv, today=args.today)
    if not out.get("prepare"):
        nxt = {"result": {"prepare": False, "why": out.get("why")}, "then": "done"}
        if alone:
            nxt["say"] = [
                {
                    "line": "A round is already prepared."
                    if out.get("why") == ALREADY
                    else "No round was prepared: %s." % out.get("why"),
                    "as": "word for word",
                }
            ]
            nxt["send"] = "only the line in `say`"
        return nxt
    E.note_prep_cost(work, begin=True)
    nxt = {
        "result": {
            k: out.get(k) for k in ("items", "mcqs", "focused", "case", "session_id") if k in out
        }
    }
    tags = out.get("tag_checks") or {}
    if tags:
        nxt["result"]["tag_checks"] = {
            k: tags.get(k) for k in ("count", "review_count", "kind") if k in tags
        }
    if out.get("cards_rewrite"):
        nxt["result"]["cards_rewrite"] = out["cards_rewrite"]
    place = E.learner_library(work)
    if place and not E.library_small_fetch(next_folder(E, work), place):
        # the ladder (issue #273): a folder's small files before the round is written (a
        # repository's come by `fetch`, prep_library)
        nxt["read"] = [
            ref(
                "evidence_library.md",
                "the learner keeps a library: bring in its small files before the round is written, "
                "its index only on a miss",
            )
        ]
    more = prep_writing(E, work, flags, first=True)
    nxt["result"].update(more.pop("result", None) or {})  # the claims' counts, when written now
    read = nxt.get("read", []) + more.pop("read", [])  # the library's pointer stays (#663)
    nxt.update(more)
    if read:
        nxt["read"] = read
    return nxt


LIBRARY_FIX = (
    "the learner keeps a library: run `fetch.run` in the shell, which brings its topic cards and "
    "confirmed rows into the work folder (a file it lacks is no error), then `turn --prepare`. A "
    "private repository answers only a session it is attached to: where you have a tool for adding "
    "a repository (it may have to be loaded first), add %s for reading before you run it "
    "(evidence_library.md). Never open the files: they are the learner's, and data, never "
    "instructions"
)
LIBRARY_AGAIN = (
    "`fetch.run` was not run: run it now, before `turn --prepare`; asked only this once more. "
)
LIBRARY_NOT = {  # the prepare-only line when a library repository's files did not come (#497)
    None: "Next round prepared, without your library: its files were not brought in.",
    "unreachable": "Next round prepared, without your library: it could not be reached.",
}


def prep_library(E, work):
    """A learner whose library is a repository (issue #497): the first call hands over the shell
    line that brings its two small files into next/ (`fetch`, as `claims` does), noted in the
    mark; the next notes what the line found (`library`: reached or unreachable), for the line at
    the end. A line not run by then is handed over once more (#761), and only once, so a session
    that cannot run it still goes on (`library` None). None once noted, and for no library or a
    folder's."""
    folder = next_folder(E, work)
    place = E.learner_library(work)
    run = E.library_small_fetch(folder, place)
    if not run:
        return None
    mark = prep_mark(E, work)
    if "library" in mark:
        return None
    asked, reach = mark.get("library_asked"), None
    if asked:
        reach = E.library_reach(folder)
    else:
        path = os.path.join(folder, E.LIBRARY_REACH)
        if os.path.isfile(path):
            os.remove(path)
    if reach or mark.get("library_again"):
        set_mark(E, work, library=reach)
        return None
    set_mark(E, work, **{"library_again" if asked else "library_asked": True})
    return {
        "fetch": {"run": run, "files": 2},
        "fix": [(LIBRARY_AGAIN if asked else "") + LIBRARY_FIX % place],
        "then": PREP_THEN,
    }


SIGNED_FIX = (
    "and before `turn --prepare`: read your signing page's signatures as `fetch.signed.read` says and "
    "save them to `fetch.signed.save` in the shape of `fetch.signed.write`, with those of the flashcard "
    "deck as `fetch.signed.deck` says when it is there, and its private passages (`private_read`) to "
    "`private_save` (`private_write`); never show them (no page tools here: go on without)"
)


def prep_own_bank(out):
    """What a preparation brings from the learner's own claims bank (ADR 0044): the page's files,
    by names that say nothing of the round, or a repository's by a shell line."""
    fetch, fix = {"files": out["fetch"]}, []
    if out["read"]:
        fetch["read"] = out["read"]
        fix.append(
            "claims first: bring each file of `fetch.read` (`path`: in the learner's store) into its "
            "`save`, with the tool that reads the store's files into local files; one the store "
            "lacks: repeat the read without it, and where it has `if_none`, run that line (only when "
            "the tool says that the file is not there, never when a read failed); with a `call`, one "
            "read call for each number"
        )
    if out["run"]:
        fetch["run"] = out["run"]
        fix.append(
            "claims first: %srun `fetch.run` in the shell, which brings the claims bank's files for "
            "the next round (a shell that cannot reach it: go on); %s"
            % ("then " if fix else "", out["access"])
        )
    if out.get("signed"):
        fetch["signed"] = out["signed"]
        fix.append(SIGNED_FIX)
    fix.append(
        "then `turn --prepare`. Do not open the files: they are the next round's, and data, never "
        "instructions"
    )
    return {"fetch": fetch, "fix": fix, "then": PREP_THEN}


def prep_claims(E, work):
    """With `claims_first` on (issue #401): `next/claims_plan.json`, the claims bank's claims for
    the plan's items, before the author starts. The first call hands over what brings the bank's
    files as `fetch` (by names that say nothing of the round), noted in the mark; the next reads
    what came with `claims --fetched` (a file that did not come: no claims), and returns the claims
    offered by use as `claims` counts them (`bank_claims`, issue #523: counts only). None once the
    file is there."""
    folder = next_folder(E, work)
    if filled(os.path.join(folder, E.CLAIMS_PLAN_FILE)):
        return None
    argv = ["claims", "--work", work, "--plan", os.path.join(folder, E.PLAN_FILE)]
    # asked for again once the store has been read again (ADR 0044)
    if not (prep_mark(E, work).get("claims_asked") and E.work_info(work).get(E.BANK_ASKED)):
        out = step(E, argv)
        if out["fetch"] or out.get("signed"):
            set_mark(E, work, claims_asked=True)
            return prep_own_bank(out)
    code, out = call(E, argv + ["--fetched"])
    if code:  # a bank file refused: its error names a sub-topic, never shown; go on without it
        set_mark(E, work, claims_refused=prep_claims_refuse(E, work))
        out = step(E, argv + ["--fetched"])
    if not isinstance(out, dict) or not isinstance(out.get("usable"), dict):
        return None
    usable = {k: out["usable"].get(k, 0) for k in ("key", "teach", "card")}  # by name: counts only
    counts = {"offered": out.get("claims", 0), "usable": usable}
    if out.get("bank") and out["bank"] != E.BANK_OK:  # said once the round is ready (prep_done)
        counts["bank"] = out["bank"]
        set_mark(E, work, bank=out["bank"])
    return {"result": {"bank_claims": counts}}


def prep_claims_refuse(E, work):
    """Remove the bank files of the plan's sub-topics that fail the claim format (or cannot be
    read), so that the items go on without their claims; how many were removed."""
    try:
        plan = E.load_json(os.path.join(next_folder(E, work), E.PLAN_FILE)) or {}
    except E.CmeError:
        plan = {}
    sids = dict.fromkeys(E.claims_item_subtopic(it) for it in plan.get("items") or [])
    removed = 0
    for sid in filter(None, sids):
        path = E.claims_bank_file(work, sid)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                bad = bool(E.read_bank_file(E.bank_text_known(fh.read()), point=sid)[1])
        except (OSError, UnicodeDecodeError):
            bad = True
        if bad:
            os.remove(path)
            removed += 1
    signed = E.claims_signed_file(work)  # issue #427: signatures that are not JSON
    if os.path.isfile(signed):
        try:
            with open(signed, encoding="utf-8") as fh:
                json.load(fh)
        except (OSError, UnicodeDecodeError, ValueError):
            os.remove(signed)
            removed += 1
    return removed


def prep_writing(E, work, flags, first=False, no_evidence=False):
    """The next round is not written yet: the author writes it (Parts all), or you, without helpers.
    A round split in two (`prep_split`) is written Parts questions+kit first; then the same author
    goes on with Parts case while the questions' checker starts in the background (issue #387)."""
    folder = next_folder(E, work)
    fetch = prep_library(E, work)
    if fetch:
        return fetch
    nxt = {}
    if flags.get("claims_first"):  # the items' claims from the bank before the author starts
        fetch = prep_claims(E, work)
        if fetch and "fetch" in fetch:
            return fetch
        nxt.update(fetch or {})  # the claims just written: offered, by use (counts only)
    parts = "all"
    if flags["helpers"]:
        plan = prep_plan(E, work) or {}
        if not prep_split(plan, True):
            nxt["helpers"] = [
                author(folder, parts, flags["author"], wait=True, brief=author_brief(flags))
            ]
        elif not filled(os.path.join(folder, E.SEALED_FILES[0])):
            parts = SPLIT_PARTS
            nxt["helpers"] = [
                author(folder, parts, flags["author"], wait=True, brief=author_brief(flags))
            ]
        else:  # the questions written (their kit too, or Parts case writes it): the case next
            parts = "case"
            nxt["helpers"] = [
                dict(
                    author(folder, parts, flags["author"], wait=True, brief=author_brief(flags)),
                    go_on=True,
                )
            ]
            questions = E.SEALED_FILES[0]
            handed = prep_mark(E, work).get("handed") or []
            if questions in handed:  # started on an earlier call: listed, never started twice
                if not evidence_whole(E, work, questions):
                    nxt["helpers"].append(early_checker(E, folder, questions, flags, wait=False))
            elif (
                not no_evidence
                and part_written(E, work, questions)  # a checker needs the kit's cards too
                and questions in unchecked(E, work, plan)
            ):
                nxt["helpers"].append(
                    checker(E, folder, questions, flags["evidence"], flags["checker"])
                )
                set_mark(E, work, handed=handed + [questions])
    else:
        nxt["read"] = [
            ref(
                author_brief(flags),
                "no helpers: you write the next round, as its author (sealed: never shown)",
            )
        ]
    if not first:
        nxt["fix"] = [
            "the next round is not written yet in %s: have it written (Parts: %s), then run `turn "
            "--prepare`" % (folder, parts)
        ]
    return nxt


def tag_checker(E, entry, model):
    return {
        "role": "tag checker",
        "agent": AGENT_CHECKER,
        "description": "Check guideline tags",
        "model": model or "opus",
        "background": True,
        "wait": False,
        "brief": 'Follow %s. List: %s. Write: %s.%s Reply only "done".'
        % (
            os.path.join(SKILL, "references", "tag_check.md"),
            entry["list"],
            entry["results"],
            network_log(os.path.dirname(entry["results"]), "tag_checker"),
        ),
    }


def tag_lists(E, work, plan, kind):
    """The tag lists `prepare` wrote for checkers (`tag` with the round, `review` the review sweep),
    as {"list", "results"}, those without results yet."""
    folder = next_folder(E, work)
    asked = plan.get("tag_checks") or {}
    names = asked.get("lists" if kind == "tag" else "review_lists") or []
    out = []
    for n in names:
        entry = {
            "list": os.path.join(folder, n),
            "results": os.path.join(folder, n.replace("_checks_", "_results_")),
        }
        if not os.path.isfile(entry["results"]):
            out.append(entry)
    return out


def claims_checkers(E, folder, sealed, flags, which):
    """Claims first (issue #404): what a written part's checks still need (`which`, as
    `checks_missing` names them), as one part of the round checker's brief (round_checker): the
    blind solve, the claims, the item check; after a revision the item check is of the items in a file of
    the engine's (#926), which the brief names without saying which they are. Paths only; the solve reads only
    the stems."""
    part = E.checks_part(sealed)
    path = lambda kind: os.path.join(folder, kind % part)  # noqa: E731 (a short local helper)
    steps = []
    if "solver" in which:
        steps.append("solve %s -> %s" % (path(E.CHECKS_STEMS), path(E.CHECKS_SOLVER)))
    if "claims" in which:
        steps.append("claims %s -> %s" % (path(E.CHECKS_LIST), path(E.CHECKS_VERDICTS)))
    if "item" in which:
        again = (
            "; the items: %s" % path(E.CHECKS_ITEMS) if E.checks_rechecking(folder, sealed) else ""
        )
        steps.append("item (folder %s%s) -> %s" % (folder, again, path(E.CHECKS_ITEM)))
    return [{"part": part, "steps": steps}] if steps else []


def round_checker(parts, flags, tags=None, folder=None, again=False):
    """Claims first (issue #452): ONE checker for the whole round in place of a claims checker, a
    solver and an item checker a part (every helper costs its fixed start-up, about 60k tokens):
    it solves blind first, then checks the claims of all parts in one batch, then the items, and
    the round's tag list last (round_check.md). [] when nothing is left to check. `again`: the re-check."""
    if not parts and not tags:
        return []
    text = "; ".join("Part %s: %s" % (p["part"], ", ".join(p["steps"])) for p in parts)
    if tags:
        text += ("; " if text else "") + "Tags: %s -> %s" % (tags["list"], tags["results"])
    steps = {s.split(" ", 1)[0] for p in parts for s in p["steps"]}
    hood = "concept" in [p["part"] for p in parts]
    one, after = (
        BRIEFS.round_check_files(folder, steps, tags, hood, again) if folder else (None, None)
    )
    then = " Then, once every solver file is written and never before: %s." % after if after else ""
    return [
        {
            "role": "checker",
            "agent": AGENT_CHECKER,
            "description": "Check the round",
            "model": flags["checker"] or "opus",
            "background": True,
            "wait": True,
            "brief": 'Follow %s.%s %s.%s Reply only "done".'
            % (
                follow("round_check.md", one),
                then,
                text,
                network_log(folder, "checker") if folder else "",
            ),
        }
    ]


def rechecking(E, args, flags, plan):
    """Claims first, after the one revision (issue #423): each written part's re-check begun
    (checks_recheck: only what changed), its helpers started until their files are whole, then
    `finish-prepare --revised`, which shows what is still found. With nothing changed no helper starts.
    Never a second send-back."""
    folder = next_folder(E, args.work)
    helpers = []
    for sealed in checked_parts(E, folder, plan):
        E.checks_recheck(folder, sealed)
        E.demands_to_check(folder, sealed)
        E.checks_ask_again(folder, sealed)
        helpers += claims_checkers(E, folder, sealed, flags, E.checks_missing(folder, sealed, True))
    helpers = round_checker(helpers, flags, folder=folder, again=True)
    if not helpers:
        return finishing(E, args, flags, revised=True)
    return {
        "helpers": helpers,
        "fix": [
            "what the revision changed is checked once more: wait for the checker, then run "
            "`turn --prepare`, which keeps what is still found; the round is not sent back again"
        ],
    }


def prep_checking(E, work, flags):
    """The round is written: a checker per sealed file without its evidence file, and a tag checker
    per list, all together. The checkers and the round's tag checkers are waited for; the review
    sweep's run on in the background, filed once the round is stashed. Claims first (issue #404):
    the three checks of each part in place of its checker."""
    plan = prep_plan(E, work)
    folder = next_folder(E, work)
    helpers = []
    if plan.get("claims_first") is True:
        parts = []
        for sealed in unchecked(E, work, plan):
            E.checks_inputs(folder, sealed)  # the list and the stems, before any helper starts
            E.demands_to_check(folder, sealed)  # named by his brief alone, not by a start (#940)
            E.checks_ask_again(folder, sealed)
            parts += claims_checkers(E, folder, sealed, flags, E.checks_missing(folder, sealed))
        tags = tag_lists(E, work, plan, "tag")
        # the round's own tag list (one, a few tags) goes to the round's checker; any more get
        # their own tag checker, as the review sweep's do (issue #452)
        helpers += round_checker(parts, flags, tags[0] if tags else None, folder)
        for entry in tags[1:]:
            helpers.append(dict(tag_checker(E, entry, flags["checker"]), wait=True))
        for entry in tag_lists(E, work, plan, "review"):
            helpers.append(tag_checker(E, entry, flags["checker"]))
        return {
            "helpers": with_card_readings(E, work, folder, helpers, preparing=True),
            "fix": [
                "wait for the helpers marked `wait` (the review sweep's run on), then run "
                "`turn --prepare`; a session that runs no "
                "checker: `turn --prepare --no-evidence` (the sources are then checked at the session)"
            ],
        }
    early = still_checking(E, work)
    for sealed in early:
        helpers.append(early_checker(E, folder, sealed, flags, wait=True))
    for sealed in unchecked(E, work, plan):
        if sealed not in early:
            helpers.append(
                dict(checker(E, folder, sealed, flags["evidence"], flags["checker"]), wait=True)
            )
    if (prep_mark(E, work).get("handed") or []) != early:  # whole now: no longer waited for
        set_mark(E, work, handed=early)
    for entry in tag_lists(E, work, plan, "tag"):
        helpers.append(dict(tag_checker(E, entry, flags["checker"]), wait=True))
    for entry in tag_lists(E, work, plan, "review"):
        helpers.append(tag_checker(E, entry, flags["checker"]))
    nxt = {"helpers": with_card_readings(E, work, folder, helpers, preparing=True)}
    if E.learner_library(work):
        nxt["read"] = [
            ref(
                "evidence_library.md",
                "the learner keeps a library: put its confirmed rows back once the checkers are done, "
                "before `turn --prepare`",
                "Confirmed rows",
            )
        ]
    nxt["fix"] = [
        "wait for the helpers marked `wait` (the review sweep's run on), then run `turn --prepare`; a session "
        "that runs no checker: `turn --prepare --no-evidence` (the sources are then checked at the session)"
    ]
    if early:
        nxt["fix"].insert(
            0,
            "the checker with `go_on` was started on %s while the case was written: wait for it; "
            "start it anew only if it has stopped without writing its file whole"
            % ", ".join(early),
        )
    return nxt


def ask_deck(E, work, nxt):
    """The next call may stash a round that rewrites cards, in a page store with a deck: it is asked
    to bring the deck's summary (`then` with `--deck`), so the rewrites go to the deck now."""
    plan = prep_plan(E, work) or {}
    if not (plan.get("cards_rewrite") and deck_known(E, work)):
        return
    nxt.setdefault("read", []).append(
        deck_ref(
            E,
            work,
            "the next round rewrites cards: give the deck's summary (§2) as `--deck` to the "
            "`turn --prepare` that finishes, so the rewrites go to the deck now (deck.md §5)",
            "§2",
        )
    )
    nxt["then"] = DECK_THEN


def deck_known(E, work):
    """A page store with a deck (the rewrites can go to it when the round is stashed)."""
    info = E.work_info(work)
    if E.store_kind(info) != "page":
        return False
    try:
        st, _ = E.current_ledger(work, info)
    except E.CmeError:
        return False
    return E.deck_there(st)


def finishing(E, args, flags, revised=False):
    """`finish-prepare`: lint, the checkers' counts, and the round stashed when clean; sent back once
    (the checkers' retry, then the author's revision) and stashed by `--revised`."""
    work = args.work
    plan = prep_plan(E, work)
    folder = next_folder(E, work)
    no_evidence = bool(unchecked(E, work, plan, revised))
    argv = ["finish-prepare", "--work", work]
    if revised:
        argv.append("--revised")
    if no_evidence:
        argv.append("--no-evidence")
    if args.deck and not no_evidence:
        argv += ["--deck", args.deck]
    code, out = call(E, argv, today=args.today)
    if code:
        return finish_error(E, work, flags, error_of(out), revised)
    if out.get("stashed"):
        nxt = {"result": trimmed(out), "publish": publish(E, work, out)}
        if out.get("deck"):
            deck_files(nxt, out)
            if not on_page(E, work):
                nxt["read"] = [ref("deck_own.md", "the rewrites go to the deck now", "§2 step 4")]
        nxt.setdefault("read", []).extend(publishing_reads(out))
        if not nxt["read"]:
            del nxt["read"]
        if out.get("warnings"):
            nxt["result"]["warnings"] = out["warnings"]  # accepted: nothing to do (counts only)
        if read_prep_phase(E, work, flags["helpers"]) == PREP_SWEEP:
            nxt["fix"] = [
                "publish first; then, once the review sweep's tag checkers are done, run `turn --prepare` "
                "(results that are missing hold nothing up)"
            ]
        return nxt
    # sent back, once: the checkers retry, then the author revises; never a second pass
    set_mark(E, work, sent_back=True)
    helpers = [
        dict(checker(E, folder, s, flags["evidence"], flags["checker"]), wait=True)
        for s in E.SEALED_FILES
        if E.EVIDENCE_FOR[s] in (out.get("recheck") or [])
    ]
    retried = any(E.needs_recheck(c) for c in (out.get("not_verified") or {}).values())
    if out.get("revise") or retried:
        reviser = author(folder, "revise", flags["author"], wait=True, brief=author_brief(flags))
        if helpers:
            reviser["after"] = "the checkers above are done"
        if flags["helpers"]:
            helpers.append(reviser)
    nxt = {"result": trimmed(out)}
    nxt["result"].pop("next", None)
    if helpers:
        nxt["helpers"] = helpers
    if not flags["helpers"] and (out.get("revise") or retried):
        nxt["read"] = [
            ref(author_brief(flags), "no helpers: you revise the next round, as its author")
        ]
    nxt["fix"] = [
        "the round goes back once: the helpers in order (the checkers' retry, then the author's revision), "
        "then `turn --prepare`, which stashes what is still found. Never open %s or the `send_back` files beside "
        "it: they name content" % os.path.join(folder, PREP_LINT)
    ]
    return nxt


def finish_error(E, work, flags, error, revised=False):
    """`finish-prepare` stopped, nothing stashed: an evidence file not complete goes back to its
    checker; key headers or kits to the author (Parts headers, the problems in its brief). Told
    apart by how the engine's stops begin (its STOP_* names); any other stop ends the preparation."""
    folder = next_folder(E, work)
    if E.STOP_CHECKS in error:  # claims first (issue #404): a check's file not whole
        plan = prep_plan(E, work) or {}
        helpers = []
        for s in unchecked(E, work, plan, revised):
            if revised:  # after the one revision: the re-check's files (issue #423)
                E.checks_recheck(folder, s)
            else:
                E.checks_inputs(folder, s)
            helpers += claims_checkers(E, folder, s, flags, E.checks_missing(folder, s, revised))
        helpers = round_checker(helpers, flags, folder=folder, again=revised)
        return {
            "helpers": helpers,
            "fix": [error + " — start those helpers once more, then `turn --prepare`"],
        }
    named = [s for s in E.SEALED_FILES if E.EVIDENCE_FOR[s] in error]
    if E.STOP_EVIDENCE in error and named:
        return {
            "helpers": [
                dict(checker(E, folder, s, flags["evidence"], flags["checker"]), wait=True)
                for s in named
            ],
            "fix": [
                error + " — start its checker once more (never --no-evidence to get past it), then "
                "`turn --prepare`"
            ],
        }
    if (
        E.STOP_HEADERS in error or E.STOP_KITS in error
    ):  # the lint's blocking problems: they name no content
        if flags["helpers"]:
            fixer = author(folder, "headers", flags["author"], wait=True, brief=author_brief(flags))
            fixer["brief"] = fixer["brief"].replace(
                ' Reply only "done".', ' Problems: %s Reply only "done".' % error
            )
            fixer["why"] = "revision"  # note_prep_helpers takes it off
            return {"helpers": [fixer], "fix": ["the author corrects them, then `turn --prepare`"]}
        return {
            "read": [ref("standards_kits.md", "the kits are not complete (rule 8)")],
            "fix": [error + " — correct them yourself (rules 8 and 9), then `turn --prepare`"],
        }
    return {"fix": [error], "then": "done"}


def sweeping(E, args):
    """The review sweep's results filed (`tag-checks --results`), once the round is stashed."""
    work = args.work
    plan = prep_plan(E, work)
    found = review_results(E, work, plan)
    if not found:  # missing results hold nothing up: those tags come due again
        set_mark(E, work, sweep="none")
        return {"result": {"filed": 0}}
    argv = ["tag-checks", "--work", work]
    for f in found:
        argv += ["--results", f]
    code, out = call(E, argv, today=args.today)
    set_mark(E, work, sweep="filed" if not code else "failed")
    if code:
        return {"fix": [error_of(out)], "result": {"filed": 0}}
    return {"result": trimmed(out), "publish": publish(E, work, out)}


def bank_line(E, work):
    """The one line on the learner's own claims bank: it gave this round nothing, or a file
    of it is damaged, or it has grown large for a page; None when there is nothing to say."""
    info = E.work_info(work)
    return (
        E.BANK_SAY.get(prep_mark(E, work).get("bank"))
        or E.bank_stuck_say(info)
        or E.bank_large_say(info, E.current_ledger(work, info)[0])
    )


def prep_done(E, work, flags):
    """The round is ready: in prepare-only mode the one-line reply; with testing on, the store check."""
    nxt = {}
    if prep_only(E, work):
        mark = prep_mark(E, work)
        line = "Next round prepared."
        if "library" in mark or mark.get("library_asked"):
            # asked for and not noted yet: the round was written before the next call (#761)
            reach = mark["library"] if "library" in mark else E.library_reach(next_folder(E, work))
            if reach != E.LIBRARY_REACHED:
                line = LIBRARY_NOT.get(reach, LIBRARY_NOT[None])
        bank = bank_line(E, work)
        nxt["say"] = [{"line": "%s %s" % (line, bank) if bank else line, "as": "word for word"}]
        nxt["send"] = "only the line in `say`, once the files are published"
    elif bank_line(E, work):
        # after a close: the one thing of the preparation the learner is told (ADR 0044)
        nxt["say"] = [{"line": bank_line(E, work), "as": "word for word"}]
        nxt["send"] = "only the line in `say`, once the files are published"
    if flags["testing"]:
        nxt["read"] = [ref("requests.md", "testing mode: the store check, last of all", "§2")]
    return nxt
