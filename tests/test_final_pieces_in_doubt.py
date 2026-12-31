# SPDX-License-Identifier: MIT
"""The review of #951 (issues #928, #929): in doubt a piece of the final feedback is not sent, and is
named. A text counts as a piece only by the signs of a piece that is still to be sent, or on the
examiner's word; every filing prints which pieces it counted; what the log holds is never added
again; and the round is not saved while a piece has not been seen. Whole rounds, with the app's
copies on and off, made up throughout."""

import json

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
    stamp,
    to_close,
)
from test_final_in_pieces_by_item import marked, pieces_of, round_of
from test_forms import fill, item
from test_round_copy import LONG, chatting, copies  # noqa: F401  (a fixture)
from test_turn import ANSWERS, PROMPT, REFLECTION, at, play, written
from test_turn_case import learner

ONE = "turn --sent"


@pytest.fixture
def t(tmp_path):
    return learner(tmp_path, "questions_one_step")


def texts(t):
    return [text for _, text in written(t)]


def joined(pieces):
    return "\n\n".join(pieces) + "\n"


def rule_of(t, name):
    """The finished blocks of the piece, word for word: what a reply to the learner would quote."""
    prepared = dict(cme.final_pieces(t.path))[name]
    return " ".join(cme.parse_blocks(prepared, "draft.md")[0].values())


def long_rule(t):
    """The first point of the case with a rule long enough to be known by its words alone."""
    drafted(t)
    kit, block = read(t, "kit_case.md"), "<!-- block: case.1 missed -->\n"
    assert block in kit
    t.write("kit_case.md", kit.replace(block, block + LONG + "\n"))
    t.turn()
    assert LONG in rule_of(t, POINTS)


def saved(t):
    return (t.read_json("work.json").get("saved") or {}).get("session")


# ---------------------------------------------------------------- 1. a reply between two pieces is no piece


@pytest.mark.parametrize("how", ["stop", "sent"])
@pytest.mark.parametrize("n", [1, 2])
def test_a_reply_that_quotes_the_rule_is_not_filed_as_a_piece_from_its_copy(t, chatting, how, n):  # noqa: F811
    """After the first piece it was taken for the points; after the second for the closing parts, and
    the round was saved without its summary and its reflection prompt."""
    long_rule(t)
    pieces = texts(t)
    for text in pieces[:n]:
        t.turn("--sent", "--piece", input=text)
    before = read(t, "feedback.md")
    chatting.learner("Why that one?", "08:40")
    t.turn("--label", "notes", input="Why that one?")
    reply = "Because of this rule: %s It holds here too." % rule_of(t, POINTS)
    getattr(chatting, how)(*((("08:41", reply)) if how == "stop" else (reply, "08:41")))
    for _ in range(2):  # named on every call, never filed
        out = t.turn()
        assert out["phase"] == "feedback" and read(t, "feedback.md") == before
        assert "1 message(s) went out" in out["next"]["fix"][0]
        assert out["next"]["send"].startswith([POINTS, CLOSING][n - 1])
    for text in pieces[n:]:
        out = t.turn("--sent", "--piece", input=text)
    assert out["phase"] == "saving" and read(t, "feedback.md") == joined(pieces)


def test_a_reply_is_not_taken_from_its_copy_with_as_sent_either(t, chatting):  # noqa: F811
    long_rule(t)
    pieces = texts(t)
    chatting.sent(pieces[0], "08:32")
    out = t.turn("--sent", "--piece", input=pieces[0])
    assert out["next"]["then"] == PIECE + " --as-sent"
    chatting.sent("The rule is this: %s" % rule_of(t, POINTS), "08:34")
    r = t.turn("--sent", "--piece", "--as-sent", ok=False)
    assert r.returncode == 2 and "does not read as" in r.stdout
    assert read(t, "feedback.md") == pieces[0] + "\n"


def test_a_piece_among_replies_is_the_only_copy_filed(t, chatting):  # noqa: F811
    long_rule(t)
    pieces = texts(t)
    chatting.sent(pieces[0], "08:32")
    chatting.sent("As I said: %s" % rule_of(t, POINTS), "08:33")
    chatting.sent(pieces[1], "08:34")
    chatting.stop("08:35")
    out = t.turn()
    assert read(t, "feedback.md") == joined(pieces[:2]) and stamp(t)["names"] == [STEPS, POINTS]
    assert "1 message(s) went out" in out["next"]["fix"][0]
    assert out["next"]["send"].startswith(CLOSING)


def test_a_reply_given_with_piece_is_not_counted_and_the_piece_that_follows_is(t):
    """Typed, as `next` asks for a piece after the learner's question: the words of the rule are no
    sign of the piece."""
    long_rule(t)
    pieces = texts(t)
    t.turn("--sent", "--piece", input=pieces[0])
    out = t.turn("--label", "notes", input="Why?")
    assert "a reply to the learner is no piece" in out["next"]["fix"][-1]
    out = t.turn("--sent", "--piece", input="Because: %s" % rule_of(t, POINTS))
    assert out["next"]["counted"] == [] and "none is counted" in out["next"]["fix"][0]
    assert out["next"]["send"].startswith(POINTS)
    out = t.turn("--sent", "--piece", input=pieces[1])
    assert out["next"]["counted"] == [POINTS] and out["next"]["send"].startswith(CLOSING)


# ---------------------------------------------------------------- 2, 3. what the log holds is not added again


@pytest.mark.parametrize("flag", [["--piece"], []])
def test_a_piece_given_again_after_the_next_changes_nothing(t, flag):
    drafted(t)
    pieces = texts(t)
    for text in pieces[:2]:
        t.turn("--sent", "--piece", input=text)
    before = stamp(t)
    for text in (pieces[0], pieces[1], pieces[0] + "\n\n"):
        out = t.turn("--sent", *flag, input=text)
        assert out["phase"] == "feedback" and out["next"]["counted"] == []
        assert "filed before" in out["next"]["fix"][0] and out["next"]["send"].startswith(CLOSING)
    assert read(t, "feedback.md") == joined(pieces[:2]) and stamp(t) == before
    assert t.turn("--sent", input=pieces[2])["phase"] == "saving"


@pytest.mark.parametrize("flag", [["--piece"], []])
@pytest.mark.parametrize("n", [1, 2])
def test_the_whole_message_given_after_some_pieces_adds_only_the_rest(t, n, flag):
    drafted(t)
    pieces = texts(t)
    for text in pieces[:n]:
        t.turn("--sent", "--piece", input=text)
    out = t.turn("--sent", *flag, input="\n\n".join(pieces))
    assert out["phase"] == "saving" and out["next"]["counted"] == [STEPS, POINTS, CLOSING][n:]
    assert read(t, "feedback.md") == joined(pieces)


def test_the_first_piece_again_with_the_last_adds_only_the_last(t):
    drafted(t)
    pieces = texts(t)
    for text in pieces[:2]:
        t.turn("--sent", "--piece", input=text)
    out = t.turn("--sent", input=pieces[0] + "\n\n" + pieces[2])
    assert out["phase"] == "saving" and read(t, "feedback.md") == joined(pieces)


def test_the_questions_feedback_holds_a_piece_given_again_once(tmp_path):
    """The same function files the questions' feedback, where the case's piece ends it."""
    from test_feedback_wait import feedback_log, to_questions_feedback

    t = learner(tmp_path, "questions_one_step")
    to_questions_feedback(t)
    one, two = "**Q2** right, by a made-up rule.", "**Q1** right, by another."
    for text in (one, two, one):
        out = t.turn("--sent", "--piece", input=text)
    assert out["phase"] == "questions_feedback" and feedback_log(t) == joined([one, two])
    t.turn("--sent", input="\n\n".join([one, two, "The case follows."]))
    assert feedback_log(t) == joined([one, two, "The case follows."])


def test_a_piece_whose_filing_was_cut_short_is_counted_with_the_next(t):
    """In the log and not in the stamp, and the chat went on with the piece after it."""
    from test_feedback_wait import cut_short

    drafted(t)
    pieces = texts(t)
    t.turn("--sent", "--piece", input=pieces[0])
    cut_short(t, "times.json", "--sent", "--piece", text=pieces[1])
    out = t.turn("--sent", input=pieces[2])
    assert out["phase"] == "saving" and out["next"]["counted"] == [CLOSING, POINTS]
    assert read(t, "feedback.md") == joined(pieces) and stamp(t)["pieces"] == 3


# ---------------------------------------------------------------- 4. the save waits for what is not seen


def test_without_the_piece_flag_every_piece_still_goes_out(t):
    """`--piece` left out once ended the feedback, refused the rest and let the save go on."""
    drafted(t)
    pieces = texts(t)
    for n, text in enumerate(pieces[:-1]):
        out = t.turn("--sent", input=text)
        assert out["phase"] == "feedback" and out["next"]["counted"] == [[STEPS, POINTS][n]]
        r = t.run("save", "--work", t.path, ok=False)
        assert r.returncode == 2 and not saved(t)
    assert t.turn("--sent", input=pieces[-1])["phase"] == "saving"
    assert read(t, "feedback.md") == joined(pieces) and stamp(t)["pieces"] == 3


@pytest.mark.parametrize("before", [0, 1])
def test_a_last_message_without_a_piece_drafted_names_it_on_every_call(t, before):
    drafted(t)
    pieces = texts(t)
    for text in pieces[:before]:
        t.turn("--sent", "--piece", input=text)
    rest = pieces[before:1] + pieces[2:]
    outs = [t.turn("--sent", input="\n\n".join(rest))]
    outs += [t.turn(), t.turn("--label", "notes", input="Thanks."), t.turn()]
    for out in outs:
        assert out["phase"] == "feedback" and out["next"]["then"] == ONE
        assert any("not seen in what went out: %s (" % POINTS in f for f in out["next"]["fix"])
    r = t.run("save", "--work", t.path, ok=False)
    assert r.returncode == 2 and "`turn` names those not sent yet" in r.stdout and not saved(t)
    r = t.turn("--label", "reflection", input=REFLECTION, ok=False)
    assert r.returncode == 2 and "not seen in what went out: %s (" % POINTS in r.stdout
    out = t.turn("--sent", input=pieces[1])  # sent now, after the prompt
    assert out["phase"] == "saving" and out["next"]["counted"] == [POINTS]
    log = read(t, "feedback.md")
    assert log.count(pieces[1]) == 1 and log.endswith(pieces[1] + "\n")  # as sent, in that order
    assert log.strip() in to_close(t)[0]["transcript"]


def test_a_piece_that_did_go_out_unseen_is_counted_by_its_first_paragraph(t):
    """One message whose points stand under another title: the examiner says that they are there."""
    drafted(t)
    pieces = texts(t)
    text = "\n\n".join(pieces).replace("What to take from it", "The lessons")
    out = t.turn("--sent", "--at", at("08:36"), input=text)
    assert out["phase"] == "feedback" and out["next"]["counted"] == [STEPS, CLOSING]
    paragraph = next(p for p in text.split("\n\n") if "The lessons" in p)
    out = t.turn("--sent", "--at", at("08:37"), input=paragraph)
    assert out["phase"] == "saving" and out["next"]["on_your_word"] == [POINTS]
    assert read(t, "feedback.md") == text + "\n"
    feedback = to_close(t)[1]["timing"]["feedback"]  # one message: its first words are not known
    assert feedback["whole"] is True and "first_words" not in feedback


def test_closing_parts_without_the_prompt_do_not_end_the_feedback(t):
    drafted(t)
    pieces = texts(t)
    for text in pieces[:2]:
        t.turn("--sent", "--piece", input=text)
    live = "**Remember**\n\nOne made-up rule."
    for _ in range(2):
        out = t.turn("--sent", input=live)
        assert out["phase"] == "feedback" and out["next"]["counted"] == [] and not saved(t)
        assert '"Quick reflection"' in out["next"]["send"]
    out = t.turn("--sent", input=PROMPT)
    assert out["phase"] == "saving" and read(t, "feedback.md") == joined(
        pieces[:2] + [live, PROMPT]
    )


@pytest.mark.parametrize(
    "prompt, ends",
    [
        ("### Quick reflection", True),
        ("**Reflection**\n\nHow did it go?", True),
        ("How comfortable are you with each of these?", True),
        ("1. Comfort with each area, 1\u20135: _", True),
        ("The quick reflection comes last.", False),
        ("Quick reflections of light are made up.", False),
        ("Give 1-5 mg for comfort.", False),
    ],
)
def test_what_is_taken_for_the_reflection_prompt(t, prompt, ends):
    drafted(t)
    for text in texts(t)[:2]:
        t.turn("--sent", "--piece", input=text)
    assert (t.turn("--sent", input="Summary.\n\n" + prompt)["phase"] == "saving") is ends


def test_a_round_without_a_kit_goes_out_as_one_message_on_the_examiners_word(tmp_path):
    """Nothing prepared, so no text can show which question it is on: said, not hidden."""
    from test_turn import Turns

    t = Turns(tmp_path).setup()
    out = play(t)["sent_feedback"]
    assert out["phase"] == "saving" and out["next"]["on_your_word"] == ["Q1", "Q2"]
    assert out["next"]["counted"] == ["Q1", "Q2", CLOSING]


def test_a_question_without_a_kit_that_the_message_does_not_name_is_still_owed(tmp_path):
    from test_turn import Turns

    t = Turns(tmp_path).setup()
    play(t, until="asked")
    t.turn("--label", "answer", input=ANSWERS)
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    out = t.turn("--sent", input="**Q1** right.\n\n" + PROMPT)
    assert out["phase"] == "feedback" and out["next"]["on_your_word"] == ["Q1"]
    assert "not seen in what went out: Q2 (" in out["next"]["fix"][-1]


# ---------------------------------------------------------------- 5. the reply to a dispute that held a piece


def test_the_reply_that_held_a_piece_is_given_again_with_the_flag_its_place_asks_for(t):
    drafted(t)
    pieces = texts(t)
    t.turn("--sent", "--piece", input=pieces[0])
    t.turn("--label", "dispute", input="I did say so.")
    both = "The grade stands, by the source.\n\n" + pieces[1]
    out = t.turn("--sent", input=both)["next"]
    assert "give the same message to `%s` once more" % PIECE in out["fix"][0]
    assert out["then"] == PIECE and "run `turn` first" in out["fix"][0]
    out = t.turn("--sent", "--piece", input=both)["next"]
    assert out["counted"] == [POINTS]
    t.turn("--label", "dispute", input="And that too.")
    out = t.turn("--sent", input="It stands.")["next"]  # one left: the last
    assert "to `%s` once more" % ONE in out["fix"][0] and out["then"] == ONE


# ---------------------------------------------------------------- 6. a question's name is not its feedback


@pytest.mark.parametrize("reveals", ["mixed", "later"])
def test_a_question_only_named_at_the_start_of_a_line_is_still_to_be_sent(tmp_path, reveals):
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, pieces = pieces_of(t, "no_case"), texts(t)
    if reveals == "mixed":  # one reveal live and in bold, the others as they were prepared
        text = pieces[0].replace("\n\n", "\n\n**%s** new: a made-up topic.\n" % names[1], 1)
    else:
        text = pieces[0] + "\n\n**%s** and **%s** are next." % tuple(names[1:3])
        text += "\n\n**%s** needs a longer look." % names[2]
    out = t.turn("--sent", "--piece", input=text)
    assert out["next"]["counted"] == names[:1] and out["next"]["send"].startswith(names[1])
    for text in pieces[1:]:
        out = t.turn("--sent", "--piece", input=text)
    assert out["phase"] == "saving"


def test_a_text_headed_by_another_question_is_not_taken_for_the_one_that_is_due(tmp_path):
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names = pieces_of(t, "no_case")
    t.turn("--sent", "--piece", input=texts(t)[0])
    out = t.turn("--sent", "--piece", input="**%s** right." % names[2])
    assert out["next"]["counted"] == [] and stamp(t)["names"] == names[:1]
    assert names[1] in out["next"]["fix"][0]  # which one it would be, if given once more


def test_every_filing_prints_what_it_counted(tmp_path):
    t = round_of(tmp_path, "case_first")
    drafted(t, marked)
    names = pieces_of(t, "case_first")
    for name, text in written(t):
        assert t.turn("--sent", "--piece", input=text)["next"]["counted"] == [name]
    assert [n["counts"] for n in stamp(t)["filed"]] == [[n] for n in names]


def test_a_case_with_no_point_missed_is_sent_in_its_pieces_all_the_same(t):
    """What follows the steps has then no title: known by all that it was prepared to say."""
    drafted(t, fill)
    pieces = texts(t)
    assert "What to take from it" not in pieces[1]
    t.turn("--sent", "--piece", input=pieces[0])
    out = t.turn("--sent", "--piece", input="A made-up answer to your question.")
    assert out["next"]["counted"] == []
    for n in (1, 2):
        out = t.turn("--sent", "--piece", input=pieces[n])
        assert out["next"]["counted"] == [[STEPS, POINTS, CLOSING][n]]
    assert out["phase"] == "saving"


# ---------------------------------------------------------------- 7. a dispute upheld between two pieces


def test_the_numbers_that_the_steps_sent_to_are_kept_when_a_mark_changes(t):
    """The first point fell, and the draft numbered the second as the first: an arrow that had gone
    out led nowhere."""
    drafted(t)
    pieces = texts(t)
    assert "\u2192 \u2460" in pieces[0] and "\u2192 \u2461" in pieces[0]
    out = t.turn("--sent", "--piece", input=pieces[0])
    assert "keep the numbers" not in json.dumps(out)
    t.turn("--label", "dispute", input="I did say the first step.")
    t.turn("--sent", input="You did: corrected.")
    form = t.read_json("round.json")
    item(form, "case")["rubric"][0].update(mark="hit", quote="the first step", cause=None)
    t.write("round.json", form)
    for _ in range(2):  # on every call until the points are out
        fix = t.turn()["next"]["fix"]
        assert (
            "points as \u2460 (case.1), \u2461 (case.2)" in fix[0] and "keep the numbers" in fix[0]
        )
        assert "a number whose point has fallen" in fix[0]
    out = t.turn("--sent", "--piece", input=texts(t)[1])
    assert out["next"]["counted"] == [POINTS] and "keep the numbers" not in json.dumps(out)


def test_a_dispute_that_changes_no_mark_says_nothing_of_the_numbers(t):
    drafted(t)
    t.turn("--sent", "--piece", input=texts(t)[0])
    t.turn("--label", "dispute", input="I did say the first step.")
    t.turn("--sent", input="It stands.")
    assert "keep the numbers" not in json.dumps(t.turn())


# ---------------------------------------------------------------- `sent` run by hand


def test_sent_by_hand_does_not_end_a_feedback_that_goes_out_in_pieces(t):
    drafted(t)
    t.turn("--sent", "--piece", input=texts(t)[0])
    r = t.run("sent", "--work", t.path, "--part", "feedback", ok=False)
    assert r.returncode == 2 and "going out in pieces" in r.stdout
    assert stamp(t)["open"] is True and t.turn()["phase"] == "feedback"


# ---------------------------------------------------------------- whole rounds with the app's copies on


@pytest.mark.parametrize("shape", ["questions_unfolding", "case_only", "case_first", "no_case"])
def test_a_whole_round_from_the_copies_with_a_question_between_the_pieces(
    tmp_path, chatting, shape
):  # noqa: F811
    """Each piece filed from its copy, the learner's question and its reply between them in no log of
    the feedback, and the session document as with one message."""
    t = round_of(tmp_path, shape)
    drafted(t, marked if shape in ("case_first", "no_case") else missed)
    pieces = written(t)
    chatting.sent(pieces[0][1], "08:32")
    out = t.turn("--sent", "--piece", input=pieces[0][1])
    assert "sent" in copies(t)["same"]
    chatting.learner("Why?", "08:33")
    t.turn("--label", "notes", input="Why?")
    chatting.stop("08:34", "Because of a made-up rule that I have just explained to you above.")
    assert t.turn()["phase"] == "feedback"
    for n, (name, text) in enumerate(pieces[1:], 35):
        chatting.sent(text, "08:%d" % n)
        out = t.turn("--sent", "--piece", "--as-sent")
        assert out["next"]["counted"] == [name]
    assert out["phase"] == "saving" and copies(t)["as_sent"] == len(pieces) - 1
    assert read(t, "feedback.md") == joined([text for _, text in pieces])
    doc = to_close(t)[0]
    assert read(t, "feedback.md").strip() in doc["transcript"]
