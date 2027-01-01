# SPDX-License-Identifier: MIT
"""Issue #929 (#920, part 4): the one feedback message of a round without a case, or with the case
first, goes out in pieces too: item by item (the case its steps, then its points), then the closing
parts. As in #928 the draft is written whole and only cut. A round the learner ended early gets what
is left of its feedback alike, with the line on the case."""

import re

import pytest

from examples import cme
from test_final_in_pieces import (
    CLOSING,
    PIECE,
    POINTS,
    STEPS,
    drafted,
    missed,
    read,
    send,
    stamp,
    to_close,
    to_marking,
    untimed,
)
from test_forms import fill, item
from test_round_copy import chatting  # noqa: F401  (a fixture)
from test_turn import DAY, PROMPT, Turns, at, written
from test_turn_case import learner

NO_CASE = {"mcqs": 1, "focused": 2, "case": False, "item_order": "mcqs_first"}
UNSEEN = "The case is set aside unread and comes back in a later round."
SEEN = "The case is left ungraded, and its topic comes back in a later round."


def round_of(tmp_path, shape):
    if shape != "no_case":
        return learner(tmp_path, shape)
    t = Turns(tmp_path)
    t.init(today=DAY, config=dict(NO_CASE, session_minutes=60))
    return t


def marked(form):
    """Every item graded, each focused question and the case with an element missed."""
    if any(i["key"] == "case" for i in form["items"]):
        missed(form)
    else:
        fill(form)
    for it in form["items"]:
        if it["type"] == "focused":
            it["rubric"][0].update(
                mark="missed",
                asks="action",
                changes="something",
                without="the harm goes on",
                quote="",
                cause="knowledge:missing",
            )
    return form


def order(t):
    """The short questions as the feedback has them: MCQs, then focused questions."""
    items = t.read_json("round.json")["items"]
    return [i["key"] for kind in ("mcq", "focused") for i in items if i["type"] == kind]


def pieces_of(t, shape):
    return ([STEPS, POINTS] if shape.startswith("case_first") else []) + order(t) + [CLOSING]


BOTH = ["no_case", "case_first", "case_first_one_step"]


@pytest.mark.parametrize("shape", BOTH)
def test_the_message_goes_out_item_by_item_and_then_its_closing_parts(tmp_path, shape):
    t = round_of(tmp_path, shape)
    out = drafted(t, marked)
    names = pieces_of(t, shape)
    assert out["phase"] == "feedback" and out["next"]["result"]["pieces"] == len(names)
    pieces = written(t)
    assert [n for n, _ in pieces] == names
    # today's order: every reveal first, then each item whole, the case (when first) before them
    first = dict(cme.final_pieces(t.path))[names[0]]
    assert all("<!-- block: %s reveal -->" % k in first for k in order(t))
    for name, text in cme.final_pieces(t.path)[:-1]:
        heads = set(re.findall(r"^\*\*(Q\d+)", text, re.M))
        assert heads == ({name} if name.startswith("Q") else set())
    for n, piece in enumerate(pieces[:-1]):
        assert out["next"]["then"] == PIECE + names[n]
        out = send(t, *piece)
        assert out["phase"] == "feedback" and out["next"]["send"].startswith(names[n + 1])
        assert "mark" not in out["next"] and "fix" not in out["next"]
    assert out["next"]["then"] == PIECE + CLOSING
    out = send(t, *pieces[-1])
    assert out["phase"] == "saving" and "fix" not in out["next"]
    assert read(t, "feedback.md") == "\n\n".join(p for _, p in pieces) + "\n"


@pytest.mark.parametrize("shape", BOTH)
def test_the_log_is_that_of_the_same_round_sent_whole(tmp_path, shape):
    docs = []
    for way in ("whole", "pieces"):
        (tmp_path / way).mkdir()
        t = round_of(tmp_path / way, shape)
        drafted(t, marked)
        pieces = written(t)
        if way == "pieces":
            for piece in pieces[:-1]:
                send(t, *piece, "--at", at("08:33"))
            out = send(t, *pieces[-1], "--at", at("08:36"))
        else:
            whole = "\n\n".join(text for _, text in pieces)
            out = t.turn("--sent", "--at", at("08:36"), input=whole)
        assert out["phase"] == "saving" and "fix" not in out["next"]
        docs.append(to_close(t) + (read(t, "feedback.md").strip(),))
    whole, cut = docs
    assert whole[2] == cut[2] and whole[2] in cut[0]["transcript"]
    assert untimed(whole[0]) == untimed(cut[0])
    usage = ("timing", "usage", "ended_at", "started_at", "minutes")
    assert {k: v for k, v in whole[1].items() if k not in usage} == {
        k: v for k, v in cut[1].items() if k not in usage
    }
    assert whole[1]["timing"]["feedback"]["whole"] is True
    assert cut[1]["timing"]["feedback"]["first_words"] < cut[1]["timing"]["feedback"]["complete"]


def test_every_mark_of_the_round_is_in_before_the_first_piece(tmp_path):
    t = round_of(tmp_path, "no_case")
    to_marking(t)
    form = marked(t.read_json("round.json"))
    last = order(t)[-1]
    item(form, last)["rubric"][-1]["mark"] = None
    t.write("round.json", form)
    out = t.turn()
    assert out["phase"] == "marking" and last in out["next"]["fix"][0]


# ---------------------------------------------------------------- a chat that stops, a session that cannot send


@pytest.mark.parametrize("shape", ["no_case", "case_first"])
@pytest.mark.parametrize("sent", [0, 1, 2])
def test_a_chat_that_stopped_goes_on_with_the_piece_not_sent(tmp_path, shape, sent):
    t = round_of(tmp_path, shape)
    drafted(t, marked)
    names, pieces = pieces_of(t, shape), written(t)
    for piece in pieces[:sent]:
        send(t, *piece)
    for out in (t.turn(), t.turn("--label", "notes", input="Are you there?"), t.turn()):
        line = out["next"]["fix"][-1]
        assert "not sent yet: %s, each under" % ", ".join(names[sent:]) in line
        assert out["phase"] == "feedback" and out["next"]["then"] == PIECE + names[sent]
    for piece in pieces[sent:]:
        out = send(t, *piece)
    assert out["phase"] == "saving"
    assert read(t, "feedback.md") == "\n\n".join(p for _, p in pieces) + "\n"


def test_a_piece_sent_and_never_filed_is_named_and_filed_by_its_name(tmp_path, chatting):  # noqa: F811
    """The question it is on is the examiner's to say: `turn` alone files nothing."""
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, pieces = pieces_of(t, "no_case"), written(t)
    chatting.sent(pieces[0][1], "08:32")
    chatting.sent(pieces[1][1], "08:33")
    chatting.stop("08:34")
    line = t.turn()["next"]["fix"][0]
    whens = re.findall(r"2026-11-01T08:3\d:\d\dZ", line)
    assert "are not filed" in line and "**%s" % names[1] in line and len(whens) == 3
    t.turn("--sent", "--piece", names[0], "--as-sent", "--at", whens[0])
    out = t.turn("--sent", "--piece", names[1], "--as-sent", "--at", whens[1])
    assert stamp(t)["names"] == names[:2] and out["next"]["send"].startswith(names[2])
    assert stamp(t)["at"] == whens[0] and read(t, "feedback.md").count(pieces[1][1]) == 1


@pytest.mark.parametrize("shape", BOTH)
def test_a_session_that_cannot_send_mid_turn_sends_one_message(tmp_path, shape):
    t = round_of(tmp_path, shape)
    assert "all of it in one message" in drafted(t, marked)["next"]["send"]
    text = "\n\n".join(p for _, p in written(t))
    out = t.turn("--sent", input=text)
    assert out["phase"] == "saving" and "fix" not in out["next"]
    assert read(t, "feedback.md") == text and "pieces" not in stamp(t)


# ---------------------------------------------------------------- which piece a text is: the examiner says


BOLD = "**%s** a gap.\n**%s** due.\n**%s** new topic."


@pytest.mark.parametrize("flag", [["--piece"], []])
def test_reveals_in_bold_do_not_bring_the_other_items_with_them(tmp_path, flag):
    """The first piece's reveals name every item. Given as the piece due, or by mistake as the whole:
    never more than the first is counted."""
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, first = pieces_of(t, "no_case"), written(t)[0][1]
    text = BOLD % tuple(sorted(names[:3])) + "\n\n" + first
    out = t.turn("--sent", *flag, input=text)
    if flag:
        assert stamp(t)["names"] == names[:1] and out["next"]["send"].startswith(names[1])
        return
    fix = out["next"]["fix"][0]  # kept, and what it does not show is said
    assert out["next"]["counted"] == [] and "filed" not in out
    assert "does not read as %s." % ", ".join(names[1:]) in fix
    # what it does read as comes first, so that the whole is never counted by copying a line
    assert "it is %s and no more: `%s%s --sure 1`" % (names[0], PIECE, names[0]) in fix
    assert fix.index("and no more") < fix.index("in other words")
    out = t.turn("--sent", "--piece", names[0], "--sure", "1")
    assert out["next"]["counted"] == names[:1] and out["next"]["send"].startswith(names[1])
    assert read(t, "feedback.md") == text + "\n"


def test_two_items_in_one_message_are_both_out(tmp_path):
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, pieces = pieces_of(t, "no_case"), written(t)
    send(t, *pieces[0])
    out = send(t, ",".join(names[1:3]), pieces[1][1] + "\n\n" + pieces[2][1])
    assert out["next"]["counted"] == names[1:3] and out["next"]["send"].startswith(CLOSING)


def test_two_items_of_which_one_was_named_are_not_asked_for_twice(tmp_path):
    """The second is still named, with the way on that needs no text and sends nothing again."""
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, pieces = pieces_of(t, "no_case"), written(t)
    send(t, *pieces[0])
    out = send(t, names[1], pieces[1][1] + "\n\n" + pieces[2][1])
    way = "`%s%s --sure`, with no text" % (PIECE, names[2])
    assert out["next"]["counted"] == [names[1]] and way in out["next"]["send"]
    log = read(t, "feedback.md")
    out = t.turn("--sent", "--piece", names[2], "--sure")
    assert out["next"]["counted"] == [names[2]] and read(t, "feedback.md") == log


def test_an_item_skipped_is_still_owed(tmp_path):
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, pieces = pieces_of(t, "no_case"), written(t)
    send(t, *pieces[0])
    out = send(t, *pieces[2])
    assert stamp(t)["names"] == [names[0], names[2]] and out["next"]["counted"] == [names[2]]
    assert out["next"]["send"].startswith(names[1])


def test_a_questions_points_are_not_taken_for_the_cases(tmp_path):
    """Both stand under the same title: a whole message without the case's points is not the whole."""
    t = round_of(tmp_path, "case_first")
    drafted(t, marked)
    names, pieces = pieces_of(t, "case_first"), written(t)
    assert "**What to take from it**" in pieces[-2][1]  # a focused question, with its points
    text = "\n\n".join(x for name, x in pieces if name != POINTS)
    out = t.turn("--sent", input=text)
    assert out["next"]["counted"] == [] and "does not read as %s." % POINTS in out["next"]["fix"][0]
    rest = [n for n in names if n != POINTS]
    out = t.turn("--sent", "--piece", ",".join(rest), "--sure", "1")
    assert out["next"]["counted"] == rest and out["next"]["then"] == PIECE + POINTS
    assert send(t, *pieces[1])["phase"] == "saving"


def test_a_name_that_is_no_piece_is_refused_with_the_names_there_are(tmp_path):
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, pieces = pieces_of(t, "no_case"), written(t)
    for bad in (POINTS, "Q1,Q9", ","):
        r = send(t, bad, pieces[0][1], ok=False)
        assert r.returncode == 2 and ", ".join(names) in r.stdout
    assert send(t, names[0].lower(), pieces[0][1])["next"]["counted"] == names[:1]


# ---------------------------------------------------------------- a round the learner ended early


def stop(t):
    return t.turn("--label", "end-round", input="I have to stop here.")


def test_a_round_ended_before_its_questions_feedback_gets_it_in_pieces(tmp_path):
    """Nothing had gone out: the questions item by item, then the closing parts with the line on the
    case, and nothing of the case itself."""
    t = learner(tmp_path, "questions_unfolding")
    to_questions(t)
    stop(t)
    t.write("round.json", marked(t.read_json("round.json")))
    out = t.turn()
    names = order(t) + [CLOSING]
    assert out["phase"] == "feedback" and out["next"]["then"] == PIECE + names[0]
    assert UNSEEN in out["next"]["send"] and [n for n, _ in written(t)] == names
    assert UNSEEN.rstrip(".") in dict(cme.final_pieces(t.path))[CLOSING]
    for piece in written(t)[:-1]:
        out = send(t, *piece)
    assert out["next"]["send"].startswith(CLOSING) and out["next"]["then"] == PIECE + CLOSING
    assert send(t, CLOSING, UNSEEN + "\n\n" + PROMPT)["phase"] == "saving"
    assert UNSEEN in to_close(t)[0]["transcript"]


def to_questions(t):
    """A round with a case played to the short questions' answers."""
    from test_turn_case import authored

    t.begin("--at", at("08:00"))
    for name, text in authored(t).items():
        t.write(name, text)
    t.turn("--at", at("08:01"))
    t.turn("--sent", "--printed", "--at", at("08:02"), input="")
    return t.turn("--label", "answer", "--at", at("08:10"), input="Q1 B sure\nQ2: LP")


def test_a_round_ended_between_the_questions_pieces_gets_the_rest_in_pieces(tmp_path):
    from test_draft_per_item import mark_only

    t = learner(tmp_path, "questions_one_step")
    to_questions(t)
    first, second = order(t)
    mark_only(t, first)
    t.turn()
    t.turn("--sent", "--piece", input="Q1, Q2: due.\n\n**%s** right." % first)
    stop(t)
    t.write("round.json", marked(t.read_json("round.json")))
    out = t.turn()
    assert [n for n, _ in written(t)] == [second, CLOSING]
    assert out["next"]["then"] == PIECE + second
    # `turn` again, and the piece sent: only the closing parts are left, and only they are named
    piece = written(t)[0][1]
    out = send(t, second, piece)
    assert out["phase"] == "feedback" and out["next"]["then"] == PIECE + CLOSING
    again = t.turn()
    assert "not sent yet: %s, under its" % CLOSING in again["next"]["fix"][0]
    assert "send it now and give it to `%s%s`" % (PIECE, CLOSING) in again["next"]["fix"][0]
    assert again["next"]["send"].startswith(CLOSING)
    assert send(t, CLOSING, UNSEEN + "\n\n" + PROMPT)["phase"] == "saving"
    transcript = to_close(t)[0]["transcript"]
    assert transcript.count(piece) == 1 and UNSEEN in transcript


def test_a_round_ended_during_its_case_has_its_closing_parts_in_one_message(tmp_path):
    """The questions' feedback is out: what is left is one piece, so it is not cut."""
    t = learner(tmp_path, "questions_unfolding")
    to_questions(t)
    t.write("round.json", marked(t.read_json("round.json")))
    t.turn()
    t.turn("--sent", input="**Q1** right.\n\n**Q2** right.\n\nThe case follows.")
    out = stop(t)
    assert out["phase"] == "feedback" and out["next"]["then"] == "turn --sent"
    assert SEEN in out["next"]["send"] and "pieces" not in out["next"]["result"]
    assert "<!-- piece:" not in read(t, "draft.md") and "fix" not in t.turn()["next"]
    r = t.turn("--sent", "--piece", input=PROMPT, ok=False)  # nothing to send ahead
    assert r.returncode == 2 and "not phase feedback" in r.stdout
    assert t.turn("--sent", input=SEEN + "\n\n" + PROMPT)["phase"] == "saving"
