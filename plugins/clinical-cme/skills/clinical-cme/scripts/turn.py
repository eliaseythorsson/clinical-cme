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

# what each phase waits for: the engine call that moves it on ("wait": a message from the learner)
AFTER = {
    START: "turn --store",
    WRITING: "turn",
    ASKED: "wait",
    QUESTIONS: "turn --sent",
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
AT_COMMANDS = ("start", "answer", "sent", "present", "save", "close")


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
    elif E.in_work(work, E.FEEDBACK_FILE):
        out["phase"] = SAVING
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
    if args.label and args.sent:
        E.die("give --label or --sent, not both")
    if args.label or args.sent:
        message = sys.stdin.read()
        if not message.strip():
            E.die(
                "turn %s needs the text on standard input"
                % ("--label " + args.label if args.label else "--sent")
            )
    ph = read_phase(E, work)
    if getattr(args, "resume", False) and not args.store:
        E.die("--resume goes with --store: it starts the round again from the store")
    if args.store:
        if message is not None:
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
        filed, nxt = None, turn_start(E, args)
    elif ph["phase"] == START:
        E.die(
            "no round is open in the work folder %s: start one with `turn --work %s --store DIR` (a round that "
            "stopped in this conversation or another, its work folder gone: add `--resume`, store.md §6)"
            % (work, work)
        )
    elif args.label:
        filed, nxt = turn_message(E, args, ph, args.label, message)
    elif args.sent:
        filed, nxt = turn_sent(E, args, ph, message)
    else:
        filed, nxt = None, turn_on(E, args, ph)
    now = read_phase(E, work)
    nxt.setdefault("then", AFTER[now["phase"]])
    if nxt["then"] == "wait" and now["phase"] in EXPECT:
        nxt.setdefault("expect", takes(E, work, now))
    out = {"ok": True, "phase": now["phase"]}
    if filed:
        out["filed"] = filed
    out["next"] = nxt
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


# ---------------------------------------------------------------- start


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
    return started(E, args, out, resume=getattr(args, "resume", False))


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
    for w in out.get("warnings") or []:
        say.append({"line": w, "as": "one line, in your words"})
    nxt["say"] = say
    if out.get("present"):
        nxt["present"] = out["present"]
        nxt["send"] = "the lines in `say`, then `present` exactly as printed"
        nxt["then"] = "turn --sent"
    else:  # a round written now: the first part before anything is sent (unprepared.md)
        first = E.read_times(args.work).get("first_block") or "questions"
        nxt.update(
            writing(E, args.work, first, out.get("helpers"), (out.get("usage") or {}).get("author"))
        )
        nxt["send"] = "nothing yet: `say` goes out with the %s, once `turn` prints %s" % (
            ("questions", "them") if first == "questions" else ("case", "it")
        )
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
    return started(E, args, out, resume=late.get("resume"), late=late)


def late_close(E, args):
    """The late reflection closed (`close`, as at the end of a round): its publish now; the round's
    first message comes from the next `turn`, opening with the line that the reflection is saved."""
    nxt = closed(E, args.work, args)
    if "result" not in nxt:  # refused: the form or part B to fix
        return nxt
    for k in ("send", "say"):
        nxt.pop(k, None)
    nxt["read"] = [r for r in nxt.get("read") or [] if r["file"].endswith("publishing.md")]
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
    """The first part (`questions`, or `case` when it goes first) is not written yet: who writes it.
    The case's sealed file is never named here: the case stays sealed until its last answer."""
    nxt = {
        "read": [ref("unprepared.md", "the round was not prepared: the first part is written now")]
    }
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


def author(work, parts, model, wait):
    folder = os.path.abspath(work)
    return {
        "role": "author",
        "description": "Prepare the round",
        "model": model or "examiner",
        "background": not wait,
        "wait": wait,
        "brief": 'Follow %s. Plan: %s. Write into: %s. Parts: %s. Reply only "done".'
        % (
            os.path.join(SKILL, "references", "author.md"),
            os.path.join(folder, "plan.json"),
            folder,
            parts,
        ),
    }


def checker(E, work, sealed, scope, model=None):
    folder = os.path.abspath(work)
    return {
        "role": "checker",
        "description": "Check sources",
        "model": model or "opus",
        "background": True,
        "wait": False,
        "brief": 'Follow %s. List: %s. Write: %s. Scope: %s. Reply only "done".'
        % (
            os.path.join(SKILL, "references", "evidence_check.md"),
            os.path.join(folder, sealed),
            os.path.join(folder, E.EVIDENCE_FOR[sealed]),
            scope,
        ),
    }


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
        return presenting(text)
    if p in (ASKED, CASE):
        if not first_filed(E, work, first):  # printed (or started prepared) but not filed as sent:
            code, text = call(E, ["present", "--work", work, "--block", first])
            if not code:  # print it again rather than lose it
                return presenting(text)
        return {"then": "wait"}
    if p == QUESTIONS:
        return questions_next(E, work)
    if p == STAGE2:
        return stage2_next(E, work)
    if p == FINAL:
        return {"then": "wait"}
    if p in (MARKING, QFEEDBACK, FEEDBACK):
        return drafted(E, work, ph["part"])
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
    if waiting and not E.in_work(work, E.REQUEST_EVIDENCE):
        if ledger_flags(E, work)["helpers"]:
            nxt.setdefault("helpers", []).append(
                {
                    "role": "checker",
                    "description": "Check sources",
                    "model": ledger_flags(E, work)["checker"] or "opus",
                    "background": True,
                    "wait": False,
                    "once": "unless one is checking these cards already",
                    "brief": 'Follow %s. List: %s. Write: %s. Scope: cards. Reply only "done".'
                    % (
                        os.path.join(SKILL, "references", "evidence_check.md"),
                        os.path.join(folder, E.REQUEST_FILE),
                        os.path.join(folder, E.REQUEST_EVIDENCE),
                    ),
                }
            )
        else:
            nxt["verify"] = (
                "check the requested card(s) yourself and write each verdict line into %s, with only "
                "a `## Cards` section (evidence_check.md §5 and §8)"
                % os.path.join(folder, E.REQUEST_EVIDENCE)
            )
            nxt.setdefault("read", []).append(
                ref("evidence_check.md", "no checker: the requested cards", "§5, §8")
            )
    elif waiting:
        fixes.append(
            "%d requested card(s) have no verdict yet in %s: a later request needs the checker again"
            % (waiting, os.path.join(folder, E.REQUEST_EVIDENCE))
        )
    if fixes:
        nxt.setdefault("fix", []).extend(fixes)
    return nxt


def presenting(text):
    """The first part, printed by `present`: the text the learner is to see, and nothing else of it."""
    return {
        "present": text.strip(),
        "send": "the lines `say` gave at the start, then `present` exactly as printed",
        "then": "turn --sent",
    }


def drafted(E, work, part="questions"):
    """The draft of the part's feedback (`draft --part`): the final feedback, or with a case to follow,
    the questions' feedback and then the case exactly as printed."""
    code, out = call(E, ["draft", "--work", work, "--part", part])
    if code:
        return {"mark": grading_form(work, part), "fix": [error_of(out)], "then": "turn"}
    nxt = {
        "draft": os.path.join(os.path.abspath(work), out["file"]),
        "result": trimmed(out),
        "then": "turn --sent",
    }
    if out.get("case_set_aside"):  # the learner ended the round before the case (#140)
        told = bool(E.in_work(work, E.FEEDBACK_QUESTIONS_FILE))
        nxt["send"] = (
            "the final feedback without the case, written from the draft: its [live: …] parts written, "
            'without the draft\'s comment lines: %sone line: "%s" (never "sealed": rule 11), the gap '
            "summary, reading, Listening for the topics answered, the Under the hood note if the draft has "
            "one, the reflection prompt (feedback_guide.md §2)"
            % (
                "the questions' feedback went out already, so nothing of it again; "
                if told
                else "the questions' feedback, ",
                E.set_aside_line(work),
            )
        )
    elif out.get("final"):
        nxt["send"] = (
            "the final feedback, written from the draft: its [live: …] parts written, any block the "
            "answers call for rewritten or dropped, without the draft's comment lines; the gap summary "
            "for the whole round and the reflection prompt included (feedback_guide.md §2%s)"
            % (" part 2" if part != "questions" else "")
        )
    else:  # a case follows: the questions' feedback, then the case in the same message
        code, text = call(E, ["present", "--work", work, "--block", "case"])
        if code:
            nxt["fix"] = [error_of(text)]
        else:
            nxt["present"] = text.strip()
        nxt["send"] = (
            "the questions' feedback, written from the draft (its [live: …] parts written, without the "
            'draft\'s comment lines; nothing that touches the case; it ends "The case follows."; '
            "feedback_guide.md §2), then `present` exactly as printed, in one message"
        )
    if out.get("cards_unverified"):
        nxt.setdefault("fix", []).append(
            "%d card(s) of these items have no verdict in the evidence file: check them "
            "and write their lines before the save (evidence_check.md §5 and §8)"
            % out["cards_unverified"]
        )
    return nxt


def grading_form(work, part="questions"):
    what = (
        "every MCQ's `correct` and every rubric element hit, partial or missed with the learner's words, "
        "before any prepared text is used (grading.md §2.1)"
    )
    if part != "questions":
        what += "; the case's rubric by stage"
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


def deck_step():
    return {
        "read": [
            ref(
                "deck.md",
                "the save sends the round's cards to the deck: find or create it and read "
                "its summary first",
                "§2",
            )
        ],
        "then": 'turn --deck \'<{"url": …, "summary": …}>\'',
    }


def saved(E, work, args):
    deck = getattr(args, "deck", None)
    if not deck and read_phase(E, work)["phase"] == SAVING and deck_at_save(E, work):
        return dict(deck_step(), mark=completing(work))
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
        nxt["publish"]["deck"] = out["deck"].get("files") or []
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
    if not nxt["read"]:
        del nxt["read"]
    nxt["end"] = "Saved so far; your reflection completes the record."
    nxt["then"] = "wait"
    return nxt


def closed(E, work, args):
    argv = ["close", "--work", work] + (["--deck", args.deck] if args.deck else [])
    code, out = call(E, argv, at=args.at)
    if code:
        return {"mark": reflection_form(work), "fix": [error_of(out)], "then": "turn"}
    say = []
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
    nxt = {
        "result": trimmed(out),
        "send": "the close, in one message: what was saved (topics tested, score, session ID, the number of "
        "items due over the next few days), in one line how the reflection changed the plan, when the "
        "next session fits; then the lines in `say`",
        "publish": publish(E, work, out),
        "then": "turn --sent",
    }
    if say:
        nxt["say"] = say
    if out.get("deck"):
        nxt["publish"]["deck"] = out["deck"].get("files") or []
    if deliver:  # goes with the message, not to the store (ADR 0020)
        nxt["attach"] = [deliver["attach"]]
        nxt["send"] += (
            "; with the file in `attach` attached to this message (it is in the work folder, "
            "which the learner cannot open: never say it is in their folder)"
        )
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


def publishing_reads(out):
    if any(f.get("as") == "index.html" for f in out.get("files") or []):
        return [
            ref("publishing.md", "index.html is in the publish set: the page is updated once", "§5")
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
            "evidence": "full",
            "author": None,
            "checker": None,
            "deck": False,
            "labels": None,
        }
    led = E.deck_ledger(st)
    page = E.store_kind(info) == "page"
    return {
        "helpers": E.speed_settings(st)["helpers"],
        "testing": E.speed_settings(st)["testing"],
        "listening": E.listening_status(st)["on"],
        "evidence": E.usage_status(st).get("evidence") or "full",
        "author": E.usage_status(st).get("author"),
        "checker": E.usage_status(st).get("checker"),
        "deck": page and bool(led["owed"] or E.deck_suspend_owed(st)),
        "labels": E.labels_needed(st),
    }


# ---------------------------------------------------------------- a message from the learner


def takes(E, work, ph):
    """The labels the learner's next message may carry now: the phase's, less a dispute or a score set
    before any grade has gone out, and an answer or an end-round once the learner ended the round."""
    p = ph["phase"]
    out = list(EXPECT.get(p, []))
    if not (E.in_work(work, E.FEEDBACK_QUESTIONS_FILE) or E.in_work(work, E.FEEDBACK_FILE)):
        out = [x for x in out if x not in AFTER_GRADE]
    if ph.get("ended"):
        out = [x for x in out if x not in ("answer", "end-round")]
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


def turn_message(E, args, ph, label, message):
    """File the learner's message under its label, if the phase takes it."""
    p, work = ph["phase"], args.work
    allowed = takes(E, work, ph)
    if label not in allowed:
        E.die(
            "a message labelled %s does not fit the round now (phase %s): %s; this phase takes: %s"
            % (label, p, why_not(ph, label), ", ".join(allowed) or "no message")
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
    out = step(E, ["answer", "--work", work, "--part", part, "--text=" + message], at=args.at)
    filed = "%s:%s" % (label, part)
    if label == "notes":
        return filed, {"then": AFTER[p]}
    if label == "reflection":
        nxt = reflecting(E, work, out)
        if p in (LATE, LATE_CLOSING):
            late_session_file(E, work, ph["late"], nxt)
        return filed, nxt
    now = read_phase(E, work)
    if now["phase"] == STAGE2:  # Stage 1 answered: the bank, never the case's key
        return filed, stage2_next(E, work)
    if now["phase"] == QUESTIONS:  # case_first: Stage 1 answered, the short questions go out
        return filed, questions_next(E, work)
    if now["phase"] == MARKING:
        return filed, answered(E, work, out, now["part"], now["shape"])
    return filed, {"then": AFTER[now["phase"]]}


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
    # coding (and listening) before the final feedback, which carries the coding line and the episodes
    if part == "questions" and shape["case"]:
        read.append(
            ref("coding.md", "coding the items; a case follows, so behind the scenes this turn")
        )
    elif part == "questions" or part == "all" or not shape["shorts"]:
        read.append(ref("coding.md", "coding the items, before the final feedback"))
    if flags["listening"] and read:
        read.append(ref("listening.md", "listening is on: the final feedback's Listening section"))
    given = out_given(E, work, out, "all" if from_form else part)
    if any((d or {}).get("level", 1) > 1 for d in given["depth"]):
        read.append(ref("evidence_depth.md", "an item has an evidence depth above 1"))
    if given["positions"]:
        read.append(ref("disputes.md", "the learner has position notes on these topics"))
    nxt = {"open": opened, "read": read, "mark": grading_form(work, part), "result": trimmed(out)}
    if unchecked:
        nxt["verify"] = (
            "no evidence file for %s: run its verification list now (grading.md §1)"
            % " or ".join(
                "the questions" if n == E.SEALED_FILES[0] else "the case" for n in unchecked
            )
            + ("" if flags["helpers"] else ", as evidence_check.md §5 says")
        )
        if not flags["helpers"]:
            read.append(
                ref("evidence_check.md", "no checker ran: you check the evidence yourself", "§5")
            )
    else:
        nxt["verify"] = "search only for what the answers raise (grading.md §1)"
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
    code, text = call(E, ["present", "--work", work, "--block", "questions"])
    if code:
        return {"fix": [error_of(text)], "then": "turn"}
    return {
        "present": text.strip(),
        "send": "`present` exactly as printed, without comment on the case",
        "then": "turn --sent",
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
    if flags["deck"]:
        nxt["read"].append(
            ref("deck.md", "the close sends cards (or their suspensions) to the deck", "§2")
        )
        nxt["then"] = 'turn --deck \'<{"url": …, "summary": …}>\''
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
        "blueprint ID), reading minutes, grade changes, as the form's `_form` says",
    }


def completing(work):
    return {
        "form": os.path.join(os.path.abspath(work), "round.json"),
        "what": "complete the grading: mastery, confidence, coding (coding.md), gaps, key_learning, "
        "reading, listening and figures as given in the feedback; `save` fills in the rest",
    }


# ---------------------------------------------------------------- the text just sent


def normal(text):
    return re.sub(r"\s+", " ", text or "").strip()


def turn_sent(E, args, ph, message):
    """File what the assistant has just sent: the log's copy where the round keeps one, and the
    round's clock from it."""
    p, work = ph["phase"], args.work
    if dispute_pending(E, work):  # the reply to a dispute: filed with it, the exchange in the log
        step(
            E,
            [
                "answer",
                "--work",
                work,
                "--part",
                "notes",
                "--text=" + REPLY_HEAD + "\n" + message.strip("\n"),
            ],
            at=args.at,
        )
        nxt = {"then": AFTER[p]}
        if AFTER[p] == "turn --sent":  # the phase's own message comes next, filed apart
            nxt["fix"] = [
                "if this message also held the %s, give the same message to `turn --sent` once more: it "
                "is filed as that as well"
                % {
                    QUESTIONS: "short questions",
                    STAGE2: "Stage 2",
                    QFEEDBACK: "questions' feedback and the case",
                    FEEDBACK: "final feedback",
                }.get(p, "round's next message")
            ]
        return "sent:dispute", nxt
    if p in (ASKED, CASE) and not first_filed(E, work, ph["first"]):
        return "sent:%s" % ph["first"], first_sent(E, work, args, ph, message)
    if p == QUESTIONS:
        return "sent:questions", questions_sent(E, work, args, message)
    if p == QFEEDBACK:
        return "sent:questions_feedback", questions_feedback_sent(E, work, args, message)
    if p == STAGE2:
        write(work, E.STAGE2_FILE, message)
        step(E, ["sent", "--work", work, "--part", "stage2"], at=args.at)
        return "sent:stage2", {"end": "Answer when ready.", "then": "wait"}
    if p == FEEDBACK:
        write(work, E.FEEDBACK_FILE, message)
        step(E, ["sent", "--work", work, "--part", "feedback"], at=args.at)
        nxt = {"mark": completing(work), "then": "turn"}
        if deck_at_save(E, work):  # the save sends the cards to the deck (deck.md §2)
            nxt.update(deck_step(), mark=completing(work))
        return "sent:feedback", nxt
    if p == CLOSED and not any(e.get("what") == "sent:close" for e in E.read_times(work)["stamps"]):
        step(E, ["sent", "--work", work, "--part", "close"], at=args.at)
        return "sent:close", {
            "read": [ref("preparing.md", "after the close: prepare the next round", "§2")],
            "then": "done",
        }
    E.die(
        "nothing is waiting to be sent in this phase (%s): `turn --sent` follows a message `next` asked for"
        % p
    )


def write(work, name, text):
    with open(os.path.join(work, name), "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def questions_feedback_sent(E, work, args, message):
    """The questions' feedback and the case went out in one message: the feedback is filed as sent
    (feedback_questions.md), without the case, which the log takes from its present block."""
    code, case = call(E, ["present", "--work", work, "--block", "case"])
    case = case.strip() if not code else ""
    head = case.splitlines()[0].strip() if case else ""
    nxt = {}
    if case and case in message:
        feedback = message[: message.index(case)]
    elif head and head in message:
        feedback = message[: message.index(head)]
        if normal(case) not in normal(message):
            nxt["fix"] = [
                "the case as sent differs from what `present` printed: send nothing again; grade what "
                "the learner saw"
            ]
    else:
        feedback = message
        nxt["fix"] = [
            "the message as sent does not hold the case exactly as `present` printed it: send nothing "
            "again; grade what the learner saw"
        ]
    write(work, E.FEEDBACK_QUESTIONS_FILE, feedback.rstrip() + "\n")
    step(E, ["sent", "--work", work, "--part", "questions_feedback"], at=args.at)
    nxt["mark"] = {
        "form": os.path.join(os.path.abspath(work), "round.json"),
        "what": "the questions' scores and coding (coding.md), to be finished after the case",
    }
    nxt["end"] = "Answer when ready."
    nxt["then"] = "wait"
    return nxt


def questions_sent(E, work, args, message):
    """case_first: the short questions are out after Stage 1."""
    nxt = {}
    code, text = call(E, ["present", "--work", work, "--block", "questions"])
    if not code and normal(text) not in normal(message):
        nxt["fix"] = [
            "the message as sent does not hold the short questions exactly as `present` printed them: "
            "send nothing again; grade what the learner saw"
        ]
    step(E, ["sent", "--work", work, "--part", "questions"], at=args.at)
    nxt["end"] = "Answer when ready."
    nxt["then"] = "wait"
    return nxt


def first_filed(E, work, first):
    """Is the first message known to be out, not only printed? Its stamp was set by `sent` (`turn --sent`,
    or the command run by hand; `filed` is the mark `turn` set before #140), or the learner has answered
    it since (a note, which may come before the part is out, does not count). Read from the round's
    files alone, so a round begun with the older commands is read alike."""
    if any(
        e.get("what") == "sent:%s" % first and (e.get("by") == "sent" or e.get("filed"))
        for e in E.read_times(work)["stamps"]
    ):
        return True
    return any(
        name in ANSWER_PART.values() for name, _ in E.answer_blocks(E.in_work(work, E.ANSWERS_FILE))
    )


def first_sent(E, work, args, ph, message):
    """The first message is out: the round's clock from now, and what goes on behind the scenes."""
    first = ph["first"] or "questions"
    code, text = call(E, ["present", "--work", work, "--block", first])
    nxt = {}
    if not code and normal(text) not in normal(message):
        nxt["fix"] = [
            "the message as sent does not hold the %s exactly as `present` printed them: send nothing "
            "again; grade what the learner saw"
            % ("short questions" if first == "questions" else first)
        ]
    step(
        E, ["sent", "--work", work, "--part", first], at=args.at
    )  # its stamp says it is out (`by`)
    flags = ledger_flags(E, work)
    helpers = (
        behind_the_scenes(E, work, ph.get("shape") or shape_of(E, work), flags)
        if flags["helpers"]
        else []
    )
    if helpers:
        nxt["helpers"] = helpers
    read = [
        ref("grading.md", "the examiner's brief, before grading"),
        ref("feedback_guide.md", "what the feedback says"),
        ref("publishing.md", "publishing the save"),
    ]
    if flags["labels"]:
        read.append(ref("requests.md", "display labels to set (`labels_needed`)", "§1, last row"))
    nxt["read"] = read
    nxt["end"] = "Answer when ready."
    nxt["then"] = "wait"
    return nxt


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
    return helpers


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
            E, work, "questions"
        )  # the questions are marked: the final draft, without the case
    else:  # graded now, as the last part of the round
        nxt = answered(E, work, {}, "questions", dict(now["shape"], case=False), from_form=True)
    nxt["say"] = say + (nxt.get("say") or [])
    return waiting_cards(E, work, nxt) if "write" not in nxt else nxt


def dispute_pending(E, work):
    blocks = E.answer_blocks(E.in_work(work, E.ANSWERS_FILE))
    return bool(blocks) and blocks[-1][0] == "notes" and blocks[-1][1].startswith(DISPUTE_HEAD)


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
            "when it changed (disputes.md)%s"
            % ("" if p == CLOSING else ", once the reflection form is written"),
        }
    else:
        nxt["mark"] = {
            "form": os.path.join(folder, "round.json"),
            "what": "the corrected marks and score where the learner is right, before the save; its "
            "`grade_changes` entry, whatever the outcome, goes into the reflection form later "
            "(disputes.md)",
        }
    send = (
        "your reply, settling it now, in a message of its own (never with a part of the round or a feedback "
        "message: `turn --sent` files it as the reply, and `turn` takes no step until it is filed): re-check "
        "the point against the primary source; where the learner is right, or both positions are defensible, "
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
