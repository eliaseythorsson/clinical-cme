# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The round's turns, the text just sent: what `cme.py turn --sent` files (issue #683).

A part of turn.py (ADR 0020) in a file of its own: `turn_sent` files the message the assistant has
just sent by the round's phase (the first message, the short questions after Stage 1, the
questions' feedback whole or item by item with `--piece`, Stage 2, the final feedback whole or in
pieces, each by its name (`--piece Q2`, `--sure`; #928), the close, the reply to a dispute; with
`--printed`, `present`'s text in place of a copy typed again: `printed`, #714), and the late first
message is here with it: one the learner answered before it was filed (`first_filed`,
`file_first_late`, `first_late_next`, `first_reads`).

turn.py loads this file from beside it and sets `T`, its own names read when used, as cme.py
hands turn.py the engine's names as `E`: every function here still takes `E`, and reaches the
rest of the round's turns (the phases, `step`, `call`, the helpers' briefs) through `T`. So the
two files ship together, and neither is run alone.

Standard library, Python 3.8+. MIT licence, as cme.py.
"""

import os
import re

SAME = 0.8  # of a text's runs of words, found in another that is the same typed again

T = None  # turn.py's names (the phases, `step`, `call`, ...): set by turn.py when it loads this file


def normal(text):
    return re.sub(r"\s+", " ", text or "").strip()


def turn_sent(E, args, ph, message):
    """File what the assistant has just sent: the log's copy where the round keeps one, and the
    round's clock from it."""
    p, work = ph["phase"], args.work
    E.stamp_time(args.at)  # a bad --at stops here, before anything is written
    ahead = p == T.MARKING and T.by_item(E, work, ph)  # drafted item by item (#717)
    if p == T.FEEDBACK and lines_lost(E, work) and not T.dispute_pending(E, work):
        E.die(
            "a piece of the final feedback is out, and %s has lost its `piece` lines, so what this text is "
            "cannot be told: nothing was filed. Run `turn`, which drafts it again, then give the text again"
            % E.DRAFT_FILES["final"]
        )
    if getattr(args, "piece", False) and (
        not (p == T.QFEEDBACK or ahead or p == T.FEEDBACK and E.final_pieces(work))
        or T.dispute_pending(E, work)
    ):
        E.die(
            "--piece is for the questions' feedback sent item by item (phase questions_feedback, or "
            "marking once an item's draft is written) and the final feedback in the pieces its draft "
            "is cut in (phase feedback), not phase %s: give the message to `turn --sent` alone" % p
        )
    if ahead and getattr(args, "piece", False) and not T.unsent_items(E, work):
        E.die(
            "--piece in phase marking follows an item's draft (#717), and none waits to be sent: "
            "run `turn`, which drafts the next item once its marks are in"
        )
    word = getattr(args, "sure", False) is not False, getattr(args, "reply", None) is not None
    if any(word) and (p != T.FEEDBACK or not E.final_pieces(work) or T.dispute_pending(E, work)):
        E.die(
            "--sure and --reply are your word on a piece of the final feedback, or on a text in doubt, while "
            "it goes out in pieces (phase feedback, no dispute waiting for its reply)"
        )
    if word[1] and (word[0] or getattr(args, "piece", False)):
        E.die("--reply says that a text in doubt is no piece: give it without --piece and --sure")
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
        names, left = final_left(E, work) if p == T.FEEDBACK else ([], [])
        if T.AFTER[p] == "turn --sent" and (left or not names):  # the phase's own, filed apart
            nxt["fix"] = [
                "if this message also held the %s, give the same message to `%s` once more: it "
                "is filed as that as well%s"
                % (
                    {
                        T.QUESTIONS: "short questions",
                        T.STAGE2: "Stage 2",
                        T.QFEEDBACK: "questions' feedback and the case",
                        T.FEEDBACK: "%sfinal feedback" % ("next piece of the " if left else ""),
                    }.get(p, "round's next message"),
                    piece_then(left),
                    "; if it changed a mark, run `turn` first: the pieces not sent are drafted again"
                    if left
                    else "",
                )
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
        nxt = final_sent(E, work, args, message)
        return ("sent:feedback" if nxt.pop("filed", True) else None), nxt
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


def paragraphs(text):
    return [p for p in re.split(r"\n[ \t]*\n", text or "") if p.strip()]


def alike(a, b):
    """How far these are one text typed twice, a slip or two in one of them allowed (0 to 1): 0 where a
    number differs."""
    if a == b:
        return 1.0
    x, y = T.COPIES.grams(a), T.COPIES.grams(b)
    same_numbers = re.findall(r"\d+", a) == re.findall(r"\d+", b)
    return len(x & y) / (max(len(x), len(y)) + 1.0) if same_numbers else 0.0


def run_at(text, whole):
    """Where the text stands in the paragraphs `whole`: (its first, how many), or None."""
    n, run = len(paragraphs(text)), normal(text)
    spans = [
        (alike(run, normal("\n".join(whole[i : i + n]))), -i) for i in range(len(whole) - n + 1)
    ]
    share, at = max(spans) if n and spans else (0, 0)
    return (-at, n) if share >= SAME else None


def filings(have, e):
    """The texts a feedback file `have` was filed in, by its stamp `e` (`filed`: where each ends). What
    stands after the last was filed too, its filing cut short before its stamp."""
    filed = e.get("filed")
    if not filed and e.get("words") == len(have.split()):
        filed = [len(have)]  # a round begun before `filed` was noted
    ends = [0] + (filed or []) + [len(have)]
    return [x for x in (have[i:k] for i, k in zip(ends, ends[1:])) if x.strip()]


def add_piece(E, work, text, e, name=None):
    """Add a piece to the questions' feedback (`name`: another message's file). What was filed before is
    never added again: a piece given twice, whenever, or the pieces sent before inside a message with
    the rest. `e`: the feedback's stamp. Returns whether something is still to count: new text, or
    a piece whose filing was cut short, which is in the file and not counted yet."""
    name = name or E.FEEDBACK_QUESTIONS_FILE
    path = os.path.join(work, name)
    have, piece = E.read_text(path) if os.path.isfile(path) else "", text.rstrip() + "\n"
    if ("\n\n" + have).endswith("\n\n" + piece):
        return e.get("words") != len(have.split())
    raw = paragraphs(piece)
    for filed in sorted(filings(have, e), key=len, reverse=True):
        at = run_at(filed, raw)
        if at:
            raw[at[0] : sum(at)] = []
            piece = "\n\n".join(raw).strip("\n").rstrip() + "\n"
    if not piece.strip():
        return False
    write(E, work, name, have + "\n" + piece if have else piece)
    return True


def count_piece(E, work, e, name):
    """The stamp `e` of a feedback message sent in pieces, with one more filed in `name`."""
    text = E.read_text(os.path.join(work, name))
    e["pieces"] += 1
    e["words"] = len(text.split())
    e.setdefault("filed", []).append(len(text))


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
        e["complete_at"] = E.stamp_time(args.at)
        count_piece(E, work, e, E.FEEDBACK_QUESTIONS_FILE)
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


def pieces_open(E, work, doc=None, part="questions_feedback"):
    """The questions' feedback stamp while it goes out item by item and the case is not out yet, or the
    final feedback's (`part` "feedback") while its last piece is not, else None (the stamp itself,
    from `doc` when given, so that it can be changed in place)."""
    doc = doc or E.read_times(work)
    return next(
        (e for e in doc["stamps"] if e.get("what") == "sent:" + part and e.get("open")), None
    )


def feedback_piece(E, work, args, message, marking=False):
    """Part of the questions' feedback, sent ahead of the rest: kept in the log's copy, the learner's
    wait ended by the first piece; the phase stays until the piece that holds the case. `marking`:
    drafted item by item (#717), so the next item is marked and drafted next."""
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
        count_piece(E, work, e, E.FEEDBACK_QUESTIONS_FILE)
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


# ---- the final feedback in pieces (#928, #929): its draft is written whole and cut at its `piece` lines
# (draft.py), so what is filed here, joined in order, is the one message it would have been. The examiner
# names the piece it sent, as `next` prints it (`--piece Q2`); the text is only checked. One that does not
# read as what it is given as is kept apart (`in_doubt`, a list), counted for nothing and named on every call
# until it is settled: filed (`--piece Q2 --sure 1`), given again, or said to be a reply (`--reply 1`). Where
# nothing of a piece is left to send, `--sure` without a number says so. So no piece is counted by a guess,
# no text is lost without a word, and no round is held for want of a sign.

# the reflection prompt: its title (grading.md §3) on a line of its own, or the comfort it asks for
PROMPT_RE = re.compile(
    r"^[ \t>#*_-]*(?:[A-Z][.)][ \t]+)?(?:quick )?reflection[.:]?[*_]*[ \t]*(?:[(\u2013\u2014-].*)?$"
    r"|\bhow comfortable (?:are|do|did|would) you\b|\bcomfort\b.{0,60}\b1[ \t]?(?:[-\u2013\u2014]|to)[ \t]?5\b",
    re.I | re.M,
)
STEP_RE = re.compile(r"^- [\u2713\u25d0\u2717] (?!\[live:)(.+?)(?: \u2192 .*| \u2014 .*)?$", re.M)
HELD_SHARE = 0.5  # of a finished block's runs of words, found in a text that holds it


def final_left(E, work):
    """(the names of the pieces the final draft is cut in, those still to be sent), in order; two empty
    lists when it goes out as one message."""
    names = [name for name, _ in E.final_pieces(work)]
    gone = (pieces_open(E, work, part="feedback") or {}).get("names") or []
    return names, [n for n in names if n not in gone]


def lines_lost(E, work):
    """Is a piece of the final feedback out, and the draft without the lines that say where it is cut?"""
    return not E.final_pieces(work) and bool(pieces_open(E, work, part="feedback"))


def given_as(E, work, piece):
    """The pieces a text is given as: those that `--piece` names, the one due for `--piece` alone, all
    that are left without it."""
    names, left = final_left(E, work)
    if not piece or piece is True:
        return left[:1] if piece else left
    said = [x.strip().lower() for x in piece.split(",") if x.strip()]
    if not said or set(said) - {n.lower() for n in names}:
        E.die(
            "--piece %s names no piece of this feedback, or one it does not have: they are %s (two in "
            "one message: both names, with a comma between)" % (piece, ", ".join(names))
        )
    return [n for n in names if n.lower() in said]


def said(own, text):
    """Does the text say this block or step: HELD_SHARE of its runs of words, a short one whole?"""
    runs = T.COPIES.grams(own)
    if len(runs) < T.COPIES.KNOWN_MIN:
        return normal(own) in normal(text)
    return len(T.COPIES.grams(text) & runs) >= HELD_SHARE * len(runs)


def titled(title, text):
    """Where the title stands in the text on a line of its own, or -1."""
    line = r"^[ \t>#*_-]*%s[ \t.:*_]*(?:[(\u2013\u2014-].{0,60})?$" % re.escape(title.strip("*"))
    m = re.search(line, text, re.I | re.M)
    return m.start() if m else -1


def shows(E, name, prepared, text):
    """Does the text read as this piece of the draft? By the reflection prompt; the title of the case's steps
    or points, or most of what was prepared for them; a question's heading and most of what was prepared:
    a reply to the learner may name it and quote a block. None: nothing was prepared to know it by."""
    if name == E.PIECE_CLOSING:
        return bool(PROMPT_RE.search(text))
    blocks = E.parse_blocks(prepared, E.DRAFT_FILES["final"])[0]
    # a reveal is no part of an item's feedback, and a teaching block is written from, not sent
    own = [x for bid, x in blocks.items() if not bid.endswith((" reveal", " teach"))]
    own = [x for x in own + STEP_RE.findall(prepared) if len(x.split()) > 2]
    most = 2 * sum(said(x, text) for x in own) > len(own) if own else None
    if name not in (E.PIECE_CASE, E.PIECE_POINTS):
        return most if name in {"Q" + n for n in E.ITEM_HEADING_RE.findall(text)} else False
    # the case's part of the text ends at a question's heading: its points have the same title
    text = text[max(titled(E.STEPS_TITLE["case"], text), 0) :]
    item = E.ITEM_HEADING_RE.search(text)
    title = E.STEPS_TITLE["case"] if name == E.PIECE_CASE else E.POINTS_TITLE
    if title not in prepared:
        return most
    return bool(most) or titled(title, text[: item.start()] if item else text) >= 0


def reads_as(E, work, claim, text):
    """{piece: does the text show it (`shows`)} for the pieces it is given as."""
    cut = dict(E.final_pieces(work))
    return {n: shows(E, n, cut[n], text) for n in claim}


def settles(E, work, args, doubts, claim, message):
    """What this call settles of the texts in doubt: (their places in `doubts`, the text to file, whether that
    is on the examiner's word). A number names one, to be filed or, with `--reply`, dropped; a text given
    again is no longer in doubt as it was given before, and the same way twice is the examiner's word."""
    sure, reply = getattr(args, "sure", False), getattr(args, "reply", None)
    number = reply if reply is not None else sure if type(sure) is int else None
    if number is None:
        again = [i for i, x in enumerate(doubts) if x and normal(x["text"]) == normal(message)]
        return again, message, sure or any(doubts[i]["as"] == claim for i in again)
    if number not in [n for n, x in enumerate(doubts, 1) if x]:
        E.die("no text %d is in doubt. %s" % (number, "; ".join(in_doubt(E, work))))
    kept = doubts[number - 1]
    if reply is not None:
        return [number - 1], "", True
    if message and normal(message) != normal(kept["text"]):
        E.die("--sure %d files the text that is kept: give another text without it" % number)
    args.at = args.at or kept["at"]
    return [number - 1], kept["text"], True


def final_sent(E, work, args, message):
    """The final feedback went out, whole or in the pieces that `--piece` names: a draft that is cut is out
    once every piece of it is counted and no text is in doubt, and until then the phase stays and the save
    waits. `counted` in what it returns names the pieces this call counted; `filed` is False where no
    text was filed."""
    names, left = final_left(E, work)
    if not names:
        return final_whole(E, work, args, message)
    piece, nothing = getattr(args, "piece", False), getattr(args, "sure", False) is True
    claim = given_as(E, work, piece) if getattr(args, "reply", None) is None else []
    path, doc = os.path.join(work, E.FEEDBACK_FILE), E.read_times(work)
    have = E.read_text(path) if os.path.isfile(path) else ""
    e = pieces_open(E, work, doc, "feedback")
    # each text in doubt by its number, which is its place here; None once it is settled
    doubts = doc["in_doubt"] = doc.get("in_doubt") or []
    settled, message, sure = settles(E, work, args, doubts, claim, message)
    others = [x for i, x in enumerate(doubts) if x and i not in settled]
    if nothing and not message:  # nothing of these pieces is left to send
        if any(set(x["as"]) & set(claim) for x in others):
            E.die(
                "--sure without a number says that nothing is left to send, and a text given as this is still in "
                "doubt, so nothing is counted: %s" % "; ".join(in_doubt(E, work))
            )
        if not have:
            E.die(
                "--sure with no text, and nothing of the final feedback is in the log: give the first "
                "piece, as sent, to `%s`" % piece_then(left)
            )
    filed = paragraphs(have[: ((e or {}).get("filed") or [0])[-1]])
    again = run_at(message, filed) is not None
    if again and not sure and (not isinstance(piece, str) or not set(claim) & set(left)):
        line = (
            "this text was filed before: nothing is changed (%s keeps it as first given; if the learner "
            "got other words, correct them there)" % E.FEEDBACK_FILE
        )
        return dict(piece_next(E, work, line), counted=[], filed=False)
    if message and not sure and not claim:
        E.die(
            "every piece of the final feedback is counted, and a text is in doubt, so this one is not "
            "filed: %s" % "; ".join(in_doubt(E, work))
        )
    if message and not sure and False in reads_as(E, work, claim, message).values():
        doubts[:] = [None if i in settled else x for i, x in enumerate(doubts)]
        doubts.append({"as": claim, "text": message, "at": E.stamp_time(args.at)})
        E.save_json(doc, os.path.join(work, E.TIMES_FILE))
        return dict(piece_next(E, work), counted=[], filed=False)
    if e is None and claim == names and not others:
        nxt = final_whole(E, work, args, message)
        doc = E.read_times(work)
        doc.pop("in_doubt", None)
        E.save_json(doc, os.path.join(work, E.TIMES_FILE))
        return dict(nxt, counted=names)
    if e is None and message:  # its stamp first: the file alone would say that the whole is out
        doc["stamps"] = [x for x in doc["stamps"] if x.get("what") != "sent:feedback"]
        e = {"what": "sent:feedback", "at": E.stamp_time(args.at), "by": "sent"}
        e.update(open=True, pieces=0, names=[])
        doc["stamps"].append(e)
        E.save_json(doc, os.path.join(work, E.TIMES_FILE))
    if message and not again and add_piece(E, work, message, e, E.FEEDBACK_FILE):
        count_piece(E, work, e, E.FEEDBACK_FILE)
        e["last_at"] = E.stamp_time(args.at)
    doubts[:] = [None if i in settled else x for i, x in enumerate(doubts)]  # only now it is filed
    done = False
    if e:
        e["names"] = [n for n in names if n in e["names"] + claim]
        if E.PIECE_CASE in claim and E.PIECE_CASE in left and E.PIECE_POINTS not in e["names"]:
            e["points"] = E.case_points(work)  # the numbers that the steps sent to
        done = e["names"] == names and not others
    if done:
        doc.pop("in_doubt")
        e.pop("open")
        at = e.pop("last_at", e["at"])
        if e["pieces"] > 1:
            e["complete_at"] = at
        else:  # one message after all
            e.pop("pieces")
    E.save_json(doc, os.path.join(work, E.TIMES_FILE))
    nxt = final_out(E, work) if done else piece_next(E, work)
    return dict(nxt, counted=[n for n in claim if n in left], filed=bool(message))


def final_whole(E, work, args, message):
    """The final feedback as one message."""
    write(E, work, E.FEEDBACK_FILE, message)
    T.step(E, ["sent", "--work", work, "--part", "feedback"], at=args.at)
    return final_out(E, work)


def final_out(E, work):
    """The whole final feedback is out: the form to complete, then the save."""
    nxt = {"mark": T.completing(work), "then": "turn"}
    if T.deck_at_save(E, work):  # the save sends the cards to the deck (deck.md §2)
        nxt.update(T.deck_step(E, work), mark=T.completing(work))
    return nxt


def piece_then(pieces):
    """The command that files the first of these pieces; a message that has none, whole."""
    return "turn --sent" + (" --piece " + pieces[0] if pieces else "")


def way_on(E, work, left):
    """What stands before and after the call for the first piece still named: that a text in doubt was given as
    this piece, which is settled first, so that the learner does not get it twice; else the way on where
    nothing of it is left to send, which is true, and always printed."""
    if any(x and left[0] in x["as"] for x in E.read_times(work).get("in_doubt") or []):
        return (
            "first settle the text in doubt that was given as %s (`fix`), and send %s only if that was not "
            "it: " % (left[0], left[0]),
            "",
        )
    why = "it went out in a text given before, or it has nothing to say"
    if left[0] == E.PIECE_CLOSING:  # the prompt always goes out
        why = "the learner has its reflection prompt already"
    way = "; nothing of it left to send (%s): `%s --sure`, with no text" % (why, piece_then(left))
    return "", way


def in_doubt(E, work):
    """A line on each text kept in doubt: its number, what it was given as, what it does not show, and the
    commands that settle it, one for each thing it can be."""
    lines = []
    for number, kept in enumerate(E.read_times(work).get("in_doubt") or [], 1):
        if not kept:
            continue
        seen = reads_as(E, work, kept["as"], kept["text"])
        lacks = [n for n in seen if seen[n] is False]
        holds = [n for n in seen if n not in lacks]
        way = "`turn --sent --piece %%s --sure %d`" % number
        ways = (
            ["it is %s and no more: %s" % (", ".join(holds), way % ",".join(holds))]
            if holds
            else []
        )
        if lacks:
            too = " too" if holds else ""
            ways.append(
                "the learner has %s in it%s, in other words: %s"
                % (", ".join(lacks), too, way % ",".join(kept["as"]))
            )
        ways.append("it is another piece: the same with its name")
        ways.append("it was a reply to the learner: `turn --sent --reply %d`" % number)
        lines.append(
            'text %d, "%s \u2026", given as %s, is kept and not filed, and counts for nothing%s. Say which it '
            "is, with no text: %s"
            % (
                number,
                " ".join(kept["text"].split()[:8]),
                ", ".join(kept["as"]),
                ": it does not read as %s" % ", ".join(lacks) if lacks else "",
                "; ".join(ways),
            )
        )
    return lines


def piece_next(E, work, line=None):
    """The piece of the final feedback to send now, with the draft it is written from; once all are counted,
    the texts in doubt that the save waits for. `line`: on the text just given."""
    names, left = final_left(E, work)
    fix = ([line] if line else []) + in_doubt(E, work)
    if not left:
        return {"send": ALL_COUNTED, "fix": fix, "then": "turn"}
    before, after = way_on(E, work, left)
    nxt = {
        "draft": os.path.join(os.path.abspath(work), E.DRAFT_FILES["final"]),
        "send": "%s%s (piece %d of %d), as soon as it is written, from the draft's part under its `piece` "
        "line; a rule that a piece before explained is named by its point's number, not said again%s. "
        "Give it to `%s` (two in one message: both names, with a comma between)%s"
        % (
            before,
            left[0],
            names.index(left[0]) + 1,
            len(names),
            "; it ends with the reflection prompt" if left[0] == E.PIECE_CLOSING else "",
            piece_then(left),
            after,
        ),
        "then": piece_then(left),
    }
    fix += renumbered(E, work, left)
    if fix:
        nxt["fix"] = fix
    return nxt


ALL_COUNTED = (
    "nothing more: every piece of the feedback is counted, and the round goes on to the save once each text "
    "in doubt is settled (`fix`)"
)


def renumbered(E, work, left):
    """A line when the marks changed after the case's steps went out (a dispute upheld), so that the
    points still to come no longer stand under the numbers the steps sent to."""
    sent = (pieces_open(E, work, part="feedback") or {}).get("points")
    if E.PIECE_POINTS not in left or not sent or sent == E.case_points(work):
        return []
    return [
        "the steps went out while the draft had its points as %s, and the marks have changed since: in %s "
        "keep the numbers that the steps sent to (their arrows are in the log), whatever the draft has "
        "now, and say in one line at a number whose point has fallen that it no longer holds"
        % (
            ", ".join("%s (%s)" % (n, ", ".join(about)) for n, about in sorted(sent.items())),
            E.PIECE_POINTS,
        )
    ]


def in_pieces(E, work, nxt, out):
    """`nxt`, the final feedback to write from its draft as one message, with how it goes out in
    pieces (`out`: what `draft` printed); once some are out, the piece that comes next instead."""
    if not out.get("pieces"):
        return nxt
    names, left = final_left(E, work)
    if left != names:
        return dict(nxt, **piece_next(E, work))
    ahead = ""  # what the case's first piece takes from the part of the draft under the next line
    if names[0] == E.PIECE_CASE and out.get("points", 0) > 1:
        ahead = "; the steps' arrows go out with it, so settle the points' order and numbers first"
    if names[0] == E.PIECE_CASE and "notes: Figures" in dict(E.final_pieces(work))[E.PIECE_POINTS]:
        ahead += "; a figure that belongs to a step goes with it (the notes under the next line)"
    nxt["send"] += (
        ". In %d pieces (%s), cut at the draft's `piece` lines: send each as soon as it is written and "
        "give it, by its name, to `turn --sent --piece`; now the first, with the glossary line above it"
        "%s. Where you cannot send mid-turn, all of it in one message, given to `turn --sent`"
        % (len(names), ", ".join(names), ahead)
    )
    nxt["then"] = piece_then(left)
    return nxt


def unsent_pieces(E, work):
    """The lines that name each text in doubt, and the pieces of the final feedback that are drafted and not
    sent, and how to go on; none when it goes out as one message, or all of it is out."""
    names, left = final_left(E, work)
    lines, one = in_doubt(E, work) if names else [], len(left) == 1
    if left:
        before, after = way_on(E, work, left)
        lines.append(
            "drafted, not sent yet: %s, %s its `piece` line in %s: %s%s and give it to `%s`%s. The round is "
            "saved once %s%s. A reply to the learner is no piece and is not given to `turn`%s"
            % (
                ", ".join(left),
                "under" if one else "each under",
                os.path.join(os.path.abspath(work), E.DRAFT_FILES["final"]),
                before,
                "send it now" if one else "go on there, the first now,",
                piece_then(left),
                ""
                if one
                else ", or where you cannot send mid-turn all of them in one message to `turn --sent`",
                "it is out" if one else "none is left",
                after,
                "; %s holds what has gone out: nothing of it again"
                % os.path.join(os.path.abspath(work), E.FEEDBACK_FILE)
                if left != names
                else "",
            )
        )
    return lines


def name_unsent(E, work, nxt):
    """Every later call names the pieces of the final feedback that are drafted and not sent, so that
    a chat that stopped goes on from the right place."""
    names, left = final_left(E, work)
    lines, fix = unsent_pieces(E, work), nxt.get("fix") or []
    if not lines:
        return
    if left != names:  # some of it is filed: the line says which is not
        fix = [x for x in fix if not x.startswith(T.SENT_ALREADY[T.FEEDBACK])]
    nxt["fix"] = [x for x in fix if x not in lines] + lines
    if nxt.get("then") == "turn --sent" and not T.dispute_pending(E, work):
        nxt["then"] = piece_then(left) if left else "turn"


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
