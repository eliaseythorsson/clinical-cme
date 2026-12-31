# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The round's turns, the text just sent: what `cme.py turn --sent` files (issue #683).

A part of turn.py (ADR 0020) in a file of its own: `turn_sent` files the message the assistant has
just sent by the round's phase (the first message, the short questions after Stage 1, the
questions' feedback whole or item by item with `--piece`, Stage 2, the final feedback whole or in
pieces with `--piece` (#928), the close, the reply to a dispute; with `--printed`, `present`'s text in
place of a copy typed again: `printed`, #714), and the late first message is here with it: one the learner answered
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
            left = final_left(E, work)[1] if p == T.FEEDBACK else []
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
        return "sent:feedback", final_sent(E, work, args, message)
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


def run_at(run, whole):
    """Where the paragraphs `run` stand in `whole`, one after the other, or None."""
    n = len(run)
    return next((i for i in range(len(whole) - n + 1) if n and whole[i : i + n] == run), None)


def filings(have, e):
    """[(text, its note)]: the texts a feedback file `have` was filed in, by its stamp `e` (`filed`:
    where each ends, `to`, and the pieces it counted for, `counts`). What stands after the last was
    filed and counted for nothing: its filing was cut short before its stamp."""
    filed = e.get("filed")
    if not filed and e.get("words") == len(have.split()):
        filed = [{"to": len(have)}]  # a round begun before `filed` was noted
    out, at = [], 0
    for note in (filed or []) + [{"to": len(have), "counts": []}]:
        out.append((have[at : note["to"]], note))
        at = note["to"]
    return [(text, note) for text, note in out if text.strip()]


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
    for filed, _ in sorted(filings(have, e), key=lambda x: len(x[0]), reverse=True):
        run = paragraphs(filed)
        at = run_at([normal(p) for p in run], [normal(p) for p in raw])
        if at is not None:
            raw[at : at + len(run)] = []
            piece = "\n\n".join(raw).strip("\n").rstrip() + "\n"
    if not piece.strip():
        return False
    write(E, work, name, have + "\n" + piece if have else piece)
    return True


def count_piece(E, work, e, name, **counts):
    """The stamp `e` of a feedback message sent in pieces, with one more filed in `name`."""
    text = E.read_text(os.path.join(work, name))
    e["pieces"] += 1
    e["words"] = len(text.split())
    e.setdefault("filed", []).append(dict(to=len(text), **counts))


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
# (draft.py), so what is filed here, joined in order, is the one message it would have been. In doubt a
# piece is not sent and is named: it counts only by its own signs in the text (`pieces_shown`), or by the
# examiner's word (`on_word`), and every filing prints which it counted.

# the reflection prompt: its title as grading.md §3 words it, a heading of its own, or its questions
PROMPT_RE = re.compile(
    r"^[ \t>#*_-]*(?:[A-Z][.)][ \t]+)?(?:quick reflection[*_]*[ \t]*(?:[(:\u2013\u2014-]|$)|reflection[ \t:*_]*$)"
    r"|\bhow comfortable (?:are|do|did|would) you\b|\bcomfort\b[^\n]{0,60}\b1[ \t]?[-\u2013\u2014][ \t]?5\b",
    re.I | re.M,
)
PROMPT_TITLE = "Quick reflection"
STEP_RE = re.compile(r"^- [\u2713\u25d0\u2717] (?!\[live:)(.+?)(?: \u2192 .*| \u2014 .*)?$", re.M)
MARK_RE = re.compile(r"^[ \t>*-]*[\u2713\u25d0\u2717]", re.M)  # a step as marked
POINT_RE = re.compile(r"^[ \t>#*_-]*[\u2460-\u2473]", re.M)  # a numbered point's opening
HELD_SHARE = 0.5  # of a finished block's runs of words, found in a text that holds it


def final_left(E, work):
    """(the names of the pieces the final draft is cut in, those not sent yet), in order; two empty
    lists when it goes out as one message."""
    names = [name for name, _ in E.final_pieces(work)]
    gone = (pieces_open(E, work, part="feedback") or {}).get("names") or []
    return names, [n for n in names if n not in gone]


def own_text(E, prepared):
    """What a piece of the draft holds that only its own feedback says: its finished blocks (a reveal
    is no part of an item's feedback) and its steps."""
    blocks = E.parse_blocks(prepared, E.DRAFT_FILES["final"])[0]
    out = [text for bid, text in blocks.items() if not bid.endswith(" reveal")]
    return [t for t in out + STEP_RE.findall(prepared) if len(t.split()) > 2]


def said(own, text):
    """Does the text say this block or step: HELD_SHARE of its runs of words, a short one whole?"""
    runs = T.COPIES.grams(own)
    if len(runs) < T.COPIES.KNOWN_MIN:
        return normal(own) in normal(text)
    return len(T.COPIES.grams(text) & runs) >= HELD_SHARE * len(runs)


def titled(title, text, start=0):
    """Where the title stands in the text on a line of its own, from `start` on, or -1."""
    line = r"^[ \t>#*_-]*%s[ \t:*_]*(?:[(\u2013\u2014-][^\n]{0,60})?$" % re.escape(title.strip("*"))
    m = re.compile(line, re.I | re.M).search(text, start)
    return m.start() if m else -1


def headed(E, text):
    """The questions that head a line of the text (`**Q2**`, `## Question 2`)."""
    return {"Q" + n for n in E.ITEM_HEADING_RE.findall(text)}


def case_titles(E, text):
    """Where the text has the title of the case's steps, and that of its points, or -1: a question's
    points have the same title, under the question's own heading."""
    steps = titled(E.STEPS_TITLE["case"], text)
    points = titled(E.POINTS_TITLE, text, max(steps, 0))
    item = E.ITEM_HEADING_RE.search(text, max(steps, 0))
    return steps, -1 if item and points > item.start() else points


def shows_itself(E, name, prepared):
    """Can a text show by itself that it is this piece? Not one that has neither a title nor words of
    its own to look for (a question none of whose feedback was prepared)."""
    if name in (E.PIECE_CASE, E.PIECE_CLOSING):
        return True
    return name == E.PIECE_POINTS and E.POINTS_TITLE in prepared or bool(own_text(E, prepared))


def pieces_shown(E, work, text):
    """The pieces of the final draft that the text plainly shows, sent before or not: the case's steps
    or its points under their title, with a mark, a number or a finished block; a question's heading
    with what only its feedback says; the reflection prompt. A heading alone is none (the reveals
    name every item, and a later one may be mentioned), nor are words of a block alone: a reply to
    the learner may quote the rule."""
    out, (steps, points), heads = [], case_titles(E, text), headed(E, text)
    untitled = None
    for name, prepared in E.final_pieces(work):
        own = [said(t, text) for t in own_text(E, prepared)]
        if name == E.PIECE_CASE:
            shown = steps >= 0 and (MARK_RE.search(text, steps) or any(own))
        elif name == E.PIECE_POINTS and E.POINTS_TITLE not in prepared:  # no point was missed
            shown, untitled = bool(own) and all(own), any(own)
        elif name == E.PIECE_POINTS:
            shown = points >= 0 and (POINT_RE.search(text, points) or any(own))
        elif name == E.PIECE_CLOSING:
            shown = PROMPT_RE.search(text)
        else:
            shown = name in heads and any(own)
        if shown:
            out.append(name)
    if untitled and out and E.PIECE_POINTS not in out:  # beside another piece, some of it is enough
        out.append(E.PIECE_POINTS)
    return out


def on_word(E, work, left, shown, text, again):
    """The piece counted because the examiner gave the text as the feedback, though it does not show
    it plainly: the one that is due, where the text has at least its heading, or was filed before,
    counted for nothing, and is given once more (`again`). Never the closing parts, which end the
    round; and nothing where the text shows any piece."""
    due = left[0]
    if shown or due == E.PIECE_CLOSING:
        return []
    steps, points = case_titles(E, text)
    hint = {
        E.PIECE_CASE: steps >= 0 or bool(MARK_RE.search(text)),
        E.PIECE_POINTS: points >= 0,
    }.get(due, due in headed(E, text))
    return [due] if hint or again else []


def final_sent(E, work, args, message):
    """The final feedback went out, whole or a piece of it, with `--piece` or without: a draft that is
    cut is out once every piece of it is counted, and until then the phase stays and the save waits.
    `counted` in what it returns names the pieces this filing was taken for."""
    names, left = final_left(E, work)
    if not names:
        return final_whole(E, work, args, message)
    doc = E.read_times(work)
    e = pieces_open(E, work, doc, "feedback")
    have = log_text(E, work) if e else ""
    before = [note for text, note in filings(have, e or {}) if normal(text) == normal(message)]
    lines = [[normal(p) for p in paragraphs(x)] for x in (message, have)]
    inside = not before and run_at(*lines) is not None  # a part of what was filed
    if inside and E.PIECE_CLOSING in left or any(n.get("counts", True) for n in before):
        return dict(piece_next(E, work, FILED_BEFORE), counted=[])
    shown = pieces_shown(E, work, message)
    word = on_word(E, work, left, shown, message, bool(before) or inside)
    if (
        e is None and E.PIECE_CLOSING in shown
    ):  # the whole: a question no text could show, on the word
        mute = [n for n, x in E.final_pieces(work) if not shows_itself(E, n, x)]
        word = [n for n in mute if n in headed(E, message)]
    now = [n for n in left if n in shown or n in word]
    word = [n for n in now if n not in shown]
    if e is None and now == left:
        return dict(final_whole(E, work, args, message), **counted(now, word))
    if e is None:  # its stamp first: the file alone would say that the whole is out
        doc["stamps"] = [x for x in doc["stamps"] if x.get("what") != "sent:feedback"]
        e = {"what": "sent:feedback", "at": E.stamp_time(args.at), "by": "sent"}
        e.update(open=True, pieces=0, names=[])
        doc["stamps"].append(e)
        E.save_json(doc, os.path.join(work, E.TIMES_FILE))
    if not inside:
        now = now + log_piece(E, work, args, e, message, now, before)
    if E.PIECE_CASE in now and E.PIECE_POINTS in left and E.PIECE_POINTS not in now:
        e["points"] = E.case_points(work)  # the numbers that the steps sent to
    e["names"] = [n for n in names if n in e["names"] + now]
    done = e["names"] == names
    if done:
        e.pop("open")
        at = e.pop("last_at", None)
        if e["pieces"] > 1:
            e["complete_at"] = at
        else:  # one message after all
            e.pop("pieces")
    E.save_json(doc, os.path.join(work, E.TIMES_FILE))
    nxt = final_out(E, work) if done else piece_next(E, work, None if now else NOT_COUNTED)
    return dict(nxt, **counted(now, word))


FILED_BEFORE = "this text was filed before: nothing is changed"
NOT_COUNTED = (
    "the text is in the log, but it shows no piece that was still to be sent, so none is counted: if it was "
    "%s, give the same text once more (the closing parts count by their prompt alone); a reply to the "
    "learner is no piece"
)


def log_text(E, work):
    path = E.in_work(work, E.FEEDBACK_FILE)
    return E.read_text(path) if path else ""


def final_whole(E, work, args, message):
    """The final feedback as one message."""
    write(E, work, E.FEEDBACK_FILE, message)
    T.step(E, ["sent", "--work", work, "--part", "feedback"], at=args.at)
    return final_out(E, work)


def log_piece(E, work, args, e, message, now, before):
    """The message added to the log's copy of the final feedback, its filing noted in the stamp `e` with
    what it counts for. Returns what a filing before it, cut short before its stamp, shows."""
    was, (text, note) = [], (filings(log_text(E, work), e) or [("", {})])[-1]
    if text and note not in (e.get("filed") or []) and not before:
        was = [n for n in pieces_shown(E, work, text) if n not in e["names"] + now]
        count_piece(E, work, e, E.FEEDBACK_FILE, counts=was)
    if add_piece(E, work, message, e, E.FEEDBACK_FILE):
        count_piece(E, work, e, E.FEEDBACK_FILE, counts=now)
        e["last_at"] = E.stamp_time(args.at)
    for x in before:
        x["counts"] = now  # filed before and counted for nothing, and now it is
    return was


def counted(now, word):
    """Which pieces a filing was taken for, and which of them on the examiner's word alone: printed
    every time, so that a piece taken for another is seen at once."""
    out = {"counted": now}
    if word:
        out["on_your_word"] = word
    return out


def final_out(E, work):
    """The whole final feedback is out: the form to complete, then the save."""
    nxt = {"mark": T.completing(work), "then": "turn"}
    if T.deck_at_save(E, work):  # the save sends the cards to the deck (deck.md §2)
        nxt.update(T.deck_step(E, work), mark=T.completing(work))
    return nxt


def piece_then(left):
    return "turn --sent --piece" if len(left) > 1 else "turn --sent"


def piece_next(E, work, said=None):
    """The piece of the final feedback to send now, with the draft it is written from. `said`: a line on
    the text just filed."""
    names, left = final_left(E, work)
    nxt = {
        "draft": os.path.join(os.path.abspath(work), E.DRAFT_FILES["final"]),
        "send": "%s (piece %d of %d), as soon as it is written, from the draft's part under its `piece` "
        "line; a rule that a piece before explained is named by its point's number, not said again. "
        "Give it to `%s`%s"
        % (
            left[0],
            names.index(left[0]) + 1,
            len(names),
            piece_then(left),
            '. It ends with the reflection prompt under its title, "%s", by which the last piece is known'
            % PROMPT_TITLE
            if left == [E.PIECE_CLOSING]
            else "",
        ),
        "then": piece_then(left),
    }
    fix = [said % left[0] if "%s" in said else said] if said else []
    fix += renumbered(E, work, left)
    if E.PIECE_CLOSING not in left:  # the learner has the prompt, and this is still owed
        fix.append(unsent_pieces(E, work))
    if fix:
        nxt["fix"] = fix
    return nxt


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
        "give it to `turn --sent --piece`, the last to `turn --sent`; now the first, with the glossary "
        "line above it%s. Where you cannot send mid-turn, all of it in one message, given to `turn "
        '--sent`. The titles stay as the draft and the prompt have them ("%s"): by them it is known '
        "what is out" % (len(names), ", ".join(names), ahead, PROMPT_TITLE)
    )
    nxt["then"] = piece_then(left)
    return nxt


def unsent_pieces(E, work):
    """The line that names the pieces of the final feedback that are drafted and not sent, and how to
    go on; None when there are none, or it goes out as one message."""
    names, left = final_left(E, work)
    if not left:
        return None
    draft, sent = (
        os.path.join(os.path.abspath(work), E.DRAFT_FILES["final"]),
        os.path.join(os.path.abspath(work), E.FEEDBACK_FILE),
    )
    if E.PIECE_CLOSING not in left:
        return (
            "not seen in what went out: %s (each under its `piece` line in %s). The round is saved once it "
            "is: send it now and give it to `%s`; if it did go out, give its first paragraph, as sent: it "
            "is counted, and %s stays as it is" % (", ".join(left), draft, piece_then(left), sent)
        )
    return (
        "drafted, not sent yet: %s, each under its `piece` line in %s: go on there, the first now "
        "(`%s`)%s. One that went out already: give it as sent, and do not send it again; a reply to the "
        "learner is no piece and is not filed%s"
        % (
            ", ".join(left),
            draft,
            piece_then(left),
            ", or where you cannot send mid-turn all of them in one message (`turn --sent`)"
            if len(left) > 1
            else ' (known by its prompt\'s title, "%s")' % PROMPT_TITLE,
            "; %s holds what has gone out: nothing of it again" % sent if left != names else "",
        )
    )


def name_unsent(E, work, nxt):
    """Every later call names the pieces of the final feedback that are drafted and not sent, so that
    a chat that stopped goes on from the right place."""
    names, left = final_left(E, work)
    if not left:
        return
    line, fix = unsent_pieces(E, work), nxt.get("fix") or []
    if left != names:  # some of it is filed: the line says which is not
        fix = [x for x in fix if not x.startswith(T.SENT_ALREADY[T.FEEDBACK])]
    nxt["fix"] = [x for x in fix if x != line] + [line]
    if nxt.get("then") == "turn --sent" and not T.dispute_pending(E, work):
        nxt["then"] = piece_then(left)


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
