# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The round's turns, the text just sent: what `cme.py turn --sent` files (issue #683).

A part of turn.py (ADR 0020) in a file of its own: `turn_sent` files the message the assistant has
just sent by the round's phase (the first message, the short questions after Stage 1, the
questions' feedback whole or item by item with `--piece`, Stage 2, the final feedback, the close,
the reply to a dispute; with `--printed`, `present`'s text in place of a copy typed again: `printed`,
#714), and the late first message is here with it: one the learner answered
before it was filed (`first_filed`, `file_first_late`, `first_late_next`, `first_reads`).

turn.py loads this file from beside it and sets `T`, its own names read when used, as cme.py
hands turn.py the engine's names as `E`: every function here still takes `E`, and reaches the
rest of the round's turns (the phases, `step`, `call`, the helpers' briefs) through `T`. So the
two files ship together, and neither is run alone.

Standard library, Python 3.8+. MIT licence, as cme.py.
"""

import os
import re

T = None  # turn.py's names (the phases, `step`, `call`, ...): set by turn.py when it loads this file


def normal(text):
    return re.sub(r"\s+", " ", text or "").strip()


def turn_sent(E, args, ph, message):
    """File what the assistant has just sent: the log's copy where the round keeps one, and the
    round's clock from it."""
    p, work = ph["phase"], args.work
    E.stamp_time(args.at)  # a bad --at stops here, before anything is written
    ahead = p == T.MARKING and T.by_item(E, work, ph)  # drafted item by item (#717)
    if getattr(args, "piece", False) and (
        p != T.QFEEDBACK and not ahead or T.dispute_pending(E, work)
    ):
        E.die(
            "--piece is for the questions' feedback sent item by item (phase questions_feedback, or "
            "marking once an item's draft is written), not phase %s: give the message to `turn "
            "--sent` alone" % p
        )
    if ahead and getattr(args, "piece", False) and not T.unsent_items(E, work):
        E.die(
            "--piece in phase marking follows an item's draft (#717), and none waits to be sent: "
            "run `turn`, which drafts the next item once its marks are in"
        )
    if T.dispute_pending(E, work):  # the reply to a dispute: filed with it, the exchange in the log
        T.step(
            E,
            [
                "answer",
                "--work",
                work,
                "--part",
                "notes",
                "--text=" + T.REPLY_HEAD + "\n" + message.strip("\n"),
            ],
            at=args.at,
        )
        nxt = {"then": T.AFTER[p]}
        if T.AFTER[p] == "turn --sent":  # the phase's own message comes next, filed apart
            nxt["fix"] = [
                "if this message also held the %s, give the same message to `turn --sent` once more: it "
                "is filed as that as well"
                % {
                    T.QUESTIONS: "short questions",
                    T.STAGE2: "Stage 2",
                    T.QFEEDBACK: "questions' feedback and the case",
                    T.FEEDBACK: "final feedback",
                }.get(p, "round's next message")
            ]
        return "sent:dispute", nxt
    if p in (T.ASKED, T.CASE) and not first_filed(E, work, ph["first"]):
        return "sent:%s" % ph["first"], first_sent(E, work, args, ph, message)
    if p == T.QUESTIONS:
        return "sent:questions", questions_sent(E, work, args, message)
    if p == T.QFEEDBACK:
        return "sent:questions_feedback", questions_feedback_sent(E, work, args, message)
    if ahead and getattr(args, "piece", False):
        return "sent:questions_feedback", feedback_piece(E, work, args, message, marking=True)
    if p == T.STAGE2:
        write(E, work, E.STAGE2_FILE, message)
        T.step(E, ["sent", "--work", work, "--part", "stage2"], at=args.at)
        return "sent:stage2", {"end": "Answer when ready.", "then": "wait"}
    if p == T.FEEDBACK:
        write(E, work, E.FEEDBACK_FILE, message)
        T.step(E, ["sent", "--work", work, "--part", "feedback"], at=args.at)
        nxt = {"mark": T.completing(work), "then": "turn"}
        if T.deck_at_save(E, work):  # the save sends the cards to the deck (deck.md §2)
            nxt.update(T.deck_step(E, work), mark=T.completing(work))
        return "sent:feedback", nxt
    if p == T.CLOSED and not any(
        e.get("what") == "sent:close" for e in E.read_times(work)["stamps"]
    ):
        T.step(E, ["sent", "--work", work, "--part", "close"], at=args.at)
        nxt = {
            "read": [T.ref("preparing.md", "after the close: prepare the next round", "§2")],
            "then": "done",
        }
        if T.prepares_ahead(
            E, work
        ):  # the next round, behind the scenes, by `turn --prepare` (#143)
            nxt["then"] = "turn --prepare"
        return "sent:close", nxt
    E.die(
        "nothing is waiting to be sent in this phase (%s): `turn --sent` follows a message `next` asked for. "
        "A message filed already stays filed; %s"
        % (
            p,
            "the learner's next message goes in with `turn --label`"
            if T.AFTER[p] == "wait"
            else "`turn`, with nothing given, says what comes next",
        )
    )


def write(E, work, name, text):
    """The log's copy, whole or not at all: its file is what moves the round on, so half a message
    left by a write cut short could never be filed again."""
    E.save_text(text, os.path.join(work, name))


def add_piece(E, work, text, e):
    """Add a piece to the questions' feedback, unless it is the last one given again (the command run
    twice). `e`: the feedback's stamp, whose `words` count the file as it was last filed. Returns
    whether the piece is still to count: a piece whose filing was cut short before its stamp is in
    the file, and not counted yet."""
    path = os.path.join(work, E.FEEDBACK_QUESTIONS_FILE)
    have, piece = E.read_text(path), text.rstrip() + "\n"
    if ("\n\n" + have).endswith("\n\n" + piece):
        return e.get("words") != len(have.split())
    write(E, work, E.FEEDBACK_QUESTIONS_FILE, have + "\n" + piece)
    return True


def printed(E, args, ph):
    """`turn --sent --printed` (#714): the message is `present`'s text alone (with the opening's
    `say` lines, the engine's too), so the engine files its own print and nothing is typed again:
    the first message, or the short questions after Stage 1. Refused in any other phase."""
    p, work = ph["phase"], args.work
    if T.dispute_pending(E, work):  # `present`'s text is never the reply to a dispute
        E.die(
            "--printed is refused while a dispute waits for its reply: send the reply in a message of "
            "its own and give it, as sent, to `turn --sent` on standard input"
        )
    part = None
    if p in (T.ASKED, T.CASE) and not first_filed(E, work, ph["first"]):
        part = ph["first"] or "questions"
    elif p == T.QUESTIONS:  # no grade is out before them, so no dispute's reply to file instead
        part = "questions"
    if part is None:
        E.die(
            "--printed files a message that is `present`'s text alone: the first message (phase asked or "
            "case, before it is filed) or the short questions after Stage 1 (phase questions); not phase "
            "%s: give the message as sent to `turn --sent` on standard input" % p
        )
    code, text = T.call(E, ["present", "--work", work, "--block", part])
    if code:
        E.die(T.error_of(text))
    return text.strip()


CASE_FOLLOWS = "The case follows."  # the questions' feedback's last line, the case after it


def questions_feedback_sent(E, work, args, message):
    """The questions' feedback and the case went out in one message: the feedback is filed as sent
    (feedback_questions.md), without the case, which the log takes from its present block. Given
    to `turn --sent` up to "The case follows." (#714); a message with the case after it, the form
    before, is still taken, and the case in it compared with `present`'s."""
    code, case = T.call(E, ["present", "--work", work, "--block", "case"])
    case = case.strip() if not code else ""
    # the case's first line, as a line of its own: "Case" alone may stand anywhere in the feedback
    first = re.escape(case.splitlines()[0].strip()) if case else ""
    head = re.search(r"^[ \t]*%s[ \t]*$" % first, message, re.M) if first else None
    nxt = {}
    if case and case in message:
        feedback = message[: message.index(case)]
    elif head:
        feedback = message[: head.start()]
        if normal(case) not in normal(message):
            nxt["fix"] = [
                "the case as sent differs from what `present` printed: send nothing again; grade what "
                "the learner saw"
            ]
    elif message.rstrip().endswith(CASE_FOLLOWS):  # the feedback alone (#714): the case went out
        feedback = message  # after it, as `present` printed it, and is not typed again
        args.also_sent = case  # the learner's words sent all the same (#669)
    elif getattr(args, "piece", False) and CASE_FOLLOWS not in message:
        return feedback_piece(E, work, args, message)  # one item's, ahead (feedback_live.md §2)
    else:  # the case missing, or (a last piece saying it follows) not as printed
        feedback = message
        if CASE_FOLLOWS in message:
            feedback = message[: message.index(CASE_FOLLOWS) + len(CASE_FOLLOWS)]
        nxt["fix"] = [
            "the message as sent does not hold the case exactly as `present` printed it: send nothing "
            "again; grade what the learner saw"
        ]
    pieces = pieces_open(E, work)
    if pieces:  # the last piece, with the case: the feedback complete
        add_piece(E, work, feedback, pieces)
        doc = E.read_times(work)
        e = pieces_open(E, work, doc)
        e.pop("open", None)
        e["pieces"] += 1
        e["complete_at"] = E.stamp_time(args.at)
        e["words"] = len(E.read_text(os.path.join(work, E.FEEDBACK_QUESTIONS_FILE)).split())
        E.save_json(doc, os.path.join(work, E.TIMES_FILE))
    else:
        write(E, work, E.FEEDBACK_QUESTIONS_FILE, feedback.rstrip() + "\n")
        T.step(E, ["sent", "--work", work, "--part", "questions_feedback"], at=args.at)
    lost = lost_items(E, work)
    if lost:
        nxt.setdefault("fix", []).append(
            "the feedback on %s was drafted (%s) but is not in what was sent: send it now, in a "
            "message of its own, and add it as sent to the end of %s"
            % (
                ", ".join(lost),
                ", ".join(T.item_path(E, work, k) for k in lost),
                os.path.join(os.path.abspath(work), E.FEEDBACK_QUESTIONS_FILE),
            )
        )
    nxt["mark"] = {
        "form": os.path.join(os.path.abspath(work), "round.json"),
        "what": "the questions' scores and coding (coding.md), to be finished after the case",
    }
    nxt["end"] = "Answer when ready."
    nxt["then"] = "wait"
    return nxt


def lost_items(E, work):
    """Items drafted alone (#717) whose feedback is not in what was sent (feedback_unsent)."""
    if not os.path.isdir(os.path.join(work, E.DRAFT_ITEMS_DIR)):
        return []
    return T.unsent_items(E, work)


def pieces_open(E, work, doc=None):
    """The questions' feedback stamp while it goes out item by item and the case is not out yet, else
    None (the stamp itself, from `doc` when given, so that it can be changed in place)."""
    doc = doc or E.read_times(work)
    return next(
        (e for e in doc["stamps"] if e.get("what") == "sent:questions_feedback" and e.get("open")),
        None,
    )


def feedback_piece(E, work, args, message, marking=False):
    """Part of the questions' feedback, sent ahead of the rest: kept in the log's copy, the learner's
    wait ended by the first piece; the phase stays until the piece that holds the case. `marking`:
    drafted item by item (#717), so the next item is marked and drafted next."""
    path = os.path.join(work, E.FEEDBACK_QUESTIONS_FILE)
    doc = E.read_times(work)
    e = pieces_open(E, work, doc)
    if e is None:
        write(E, work, E.FEEDBACK_QUESTIONS_FILE, message.rstrip() + "\n")
        doc["stamps"] = [x for x in doc["stamps"] if x.get("what") != "sent:questions_feedback"]
        e = {"what": "sent:questions_feedback", "at": E.stamp_time(args.at), "by": "sent"}
        # `first`: where the first piece, which opens with the reveals, ends (feedback_unsent)
        e.update(open=True, pieces=0, first=len(message.rstrip()))
        doc["stamps"].append(e)
        new = True
    else:
        new = add_piece(E, work, message, e)
    if new:
        e["pieces"] += 1
        e["words"] = len(E.read_text(path).split())
        E.save_json(doc, os.path.join(work, E.TIMES_FILE))
    key = T.next_item(E, work) if marking else None
    if key:
        return {"mark": T.grading_form(work, item=key), "then": "turn"}
    nxt = {
        "send": "the next item's feedback as soon as it is written (`turn --sent --piece`); the last "
        'ends "The case follows.", with `present` exactly as printed after it in the same message, '
        "and goes to `turn --sent` without the case",
        "then": "turn --sent",
    }
    code, case = T.call(E, ["present", "--work", work, "--block", "case"])
    if not code:
        nxt["present"] = case.strip()
    return nxt


def questions_sent(E, work, args, message):
    """case_first: the short questions are out after Stage 1."""
    nxt = {}
    code, text = T.call(E, ["present", "--work", work, "--block", "questions"])
    if not code and normal(text) not in normal(message):
        nxt["fix"] = [
            "the message as sent does not hold the short questions exactly as `present` printed them: "
            "send nothing again; grade what the learner saw"
        ]
    T.step(E, ["sent", "--work", work, "--part", "questions"], at=args.at)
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
        name in T.ANSWER_PART.values()
        for name, _ in E.answer_blocks(E.in_work(work, E.ANSWERS_FILE))
    )


def first_sent(E, work, args, ph, message):
    """The first message is out: the round's clock from now, and what goes on behind the scenes."""
    first = ph["first"] or "questions"
    code, text = T.call(E, ["present", "--work", work, "--block", first])
    nxt = {}
    if not code and normal(text) not in normal(message):
        nxt["fix"] = [
            "the message as sent does not hold the %s exactly as `present` printed them: send nothing "
            "again; grade what the learner saw"
            % ("short questions" if first == "questions" else first)
        ]
    T.step(
        E, ["sent", "--work", work, "--part", first], at=args.at
    )  # its stamp says it is out (`by`)
    flags = T.ledger_flags(E, work)
    helpers = (
        T.behind_the_scenes(E, work, ph.get("shape") or T.shape_of(E, work), flags)
        if flags["helpers"]
        else []
    )
    if helpers:
        nxt["helpers"] = helpers
    nxt["read"] = first_reads(E, work, flags)
    nxt.update(bring_own(E, work, flags))
    nxt["end"] = "Answer when ready."
    nxt["then"] = "wait"
    return nxt


def bring_own(E, work, flags):
    """The learner's private repositories to attach, once the first message is out so that they cost
    no wait, and the line that brings the whole bank, for a search while grading (#801, #804)."""
    out = {}
    own = E.own_repositories(work)
    if own:
        out["repositories"] = own
    run = E.bank_fetch_line(work) if flags["claims_first"] else None
    if run:
        out["fetch"] = {
            "run": run,
            "files": 1,
            "why": "run it in the shell while the learner answers, after `repositories`: it brings the "
            "claims bank for `claims-search` while grading; if it does not come, do as it says",
        }
    return out


def first_reads(E, work, flags, now=False):
    """The examiner's references, named once the first message is out so that they are read while
    the learner answers and grading starts warm (#667); `now`: the answer has come first."""
    when = "at once: the answer is in" if now else "now, while the learner answers"
    folder = E.store_kind(E.work_info(work)) == "folder"
    brief = T.BRIEFS.examiner_file(os.path.abspath(work), flags, T.shape_of(E, work), folder)
    if (
        brief
    ):  # one file, the coding and the episodes in it, so that no reference waits for the answer
        read = [{"file": brief, "why": "the examiner's brief, before grading: read it %s" % when}]
        return read + labels_read(flags)
    read = [
        T.ref("grading.md", "the examiner's brief, before grading: read it %s" % when),
        T.ref("feedback_guide.md", "what the feedback says"),
        T.ref("feedback_live.md", "what the examiner writes live"),
        T.ref("coding_cause.md", "the cause of a miss, given with its mark"),
        T.ref("publishing.md", "publishing the save"),
    ]
    if folder:
        read.append(T.ref("publishing_stores.md", "the store is a folder or carried files"))
    return read + labels_read(flags)


def joined(first, rest):
    """The examiner's references with those the answer names, less what the composed brief holds."""
    composed = any(os.path.basename(r["file"]).startswith(T.BRIEFS.EXAMINER_BRIEF) for r in first)
    held = ("coding.md", "listening.md", "spotify.md") if composed else ()
    return first + [r for r in rest or [] if os.path.basename(r["file"]) not in held]


def labels_read(flags):
    if not flags["labels"]:
        return []
    return [T.ref("requests.md", "display labels to set (`labels_needed`)", "§1, last row")]


def file_first_late(E, work, ph):
    """The learner answered a first message never filed with `turn --sent` (#667): it is filed now, at
    the time it was printed (`start` or `present`), so the clock never puts it after their answer and
    their wait runs from their message. Returns that part, or None when it was filed."""
    first = ph.get("first") or "questions"
    if ph["phase"] not in (T.ASKED, T.CASE) or first_filed(E, work, first):
        return None
    printed = [
        e.get("at") for e in E.read_times(work)["stamps"] if e.get("what") == "sent:" + first
    ]
    T.step(E, ["sent", "--work", work, "--part", first], at=printed[0] if printed else None)
    return first


def first_late_next(E, work, nxt, part, shape):
    """What the first message's filing would have named, given with the answer instead: the
    examiner's references, and the helpers that still have work (the case not yet written, when the
    short questions were answered); a checker of a part now answered is not, as its answers are in."""
    flags = T.ledger_flags(E, work)
    nxt.update(bring_own(E, work, flags))
    nxt["read"] = joined(first_reads(E, work, flags, now=True), nxt.get("read"))
    if flags["helpers"] and shape["case"] and part == "questions":
        case = os.path.join(os.path.abspath(work), E.SEALED_FILES[1])
        keep = [
            h
            for h in T.behind_the_scenes(E, work, shape, flags)
            if "Parts: case" in h["brief"] or case in h["brief"]
        ]
        if keep:
            nxt["helpers"] = keep
    return nxt
