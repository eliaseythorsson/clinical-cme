# SPDX-License-Identifier: MIT
"""The reviews of #951 (issues #928, #929). Two dangers pull against each other: a piece counted that
never went out, and a round that cannot be saved though all of it did. So the examiner names the piece
it sent and the engine only checks the text: one that does not read as what it is given as is kept
apart under a number, counted for nothing and named on every call until it is settled: the piece it
is (`--sure 1`), or a reply to the learner (`--reply 1`), no text needed. `--sure` alone is the
printed way on for a piece of which nothing is left to send. Every filing prints what it counted,
and what the log holds is never added again. Whole rounds, with the app's copies on and off, made
up throughout."""

import json
import os
import re

import pytest

from examples import cme
from test_final_in_pieces import (
    CLOSING,
    NAMES,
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
)
from test_final_in_pieces_by_item import marked, pieces_of, round_of
from test_forms import fill, item
from test_round_copy import LONG, chatting, copies  # noqa: F401  (a fixture)
from test_turn import ANSWERS, PROMPT, REFLECTION, at, play, written
from test_turn_case import learner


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


def sure(t, name, *number, ok=True):
    """The examiner's word on a piece, with no text: of a text in doubt, or that nothing is left."""
    return t.turn("--sent", "--piece", name, "--sure", *number, ok=ok)


def as_printed(t, out, what):
    """The command that `next` prints after these words, run as it stands."""
    said = "; ".join(out["next"].get("fix", []) + [out["next"].get("send", "")])
    return t.turn(*re.search(re.escape(what) + r"[^`]*`turn ([^`]+)`", said).group(1).split())


def doubts(out):
    """The numbers of the texts that `next` names as in doubt."""
    return [
        int(n) for n in re.findall(r'^text (\d+), "', "\n".join(out["next"].get("fix", [])), re.M)
    ]


def way_on(name):
    return "`%s%s --sure`, with no text" % (PIECE, name)


def saved(t):
    return (t.read_json("work.json").get("saved") or {}).get("session")


# ---------------------------------------------------------------- 1. a reply between two pieces is no piece


@pytest.mark.parametrize("how", ["stop", "sent"])
@pytest.mark.parametrize("n", [1, 2])
def test_a_reply_that_quotes_the_rule_is_not_filed_as_a_piece_from_its_copy(t, chatting, how, n):  # noqa: F811
    """After the first piece it was taken for the points; after the second for the closing parts, and
    the round was saved without its summary and its reflection prompt."""
    long_rule(t)
    pieces = written(t)
    for piece in pieces[:n]:
        send(t, *piece)
    before = read(t, "feedback.md")
    chatting.learner("Why that one?", "08:40")
    t.turn("--label", "notes", input="Why that one?")
    reply = "Because of this rule: %s It holds here too." % rule_of(t, POINTS)
    getattr(chatting, how)(*((("08:41", reply)) if how == "stop" else (reply, "08:41")))
    for _ in range(2):  # named on every call, never filed
        out = t.turn()
        assert out["phase"] == "feedback" and read(t, "feedback.md") == before
        assert "1 message(s) went out" in out["next"]["fix"][0]
        assert out["next"]["send"].startswith(NAMES[n])
    for piece in pieces[n:]:
        out = send(t, *piece)
    assert out["phase"] == "saving" and read(t, "feedback.md") == joined(x for _, x in pieces)


def quoting(t, name):
    """A reply to the learner that opens with a question's name and quotes the first of the finished
    blocks its feedback has: once enough for the whole of its feedback."""
    prepared = dict(cme.final_pieces(t.path))[name]
    blocks = cme.parse_blocks(prepared, "draft.md")[0]
    block = next(text for bid, text in blocks.items() if not bid.endswith("reveal"))
    return "**%s:** You asked for the reason. %s" % (name, block)


def only_two_blocks(t, name):
    """The question's kit cut to the first two finished blocks its feedback has, and drafted again."""
    prepared, kit = dict(cme.final_pieces(t.path))[name], read(t, "kit_questions.md")
    own = [b for b in cme.parse_blocks(prepared, "draft.md")[0] if not b.endswith("reveal")]
    for bid in own[2:]:
        kit, n = re.subn(
            r"<!-- block: %s -->.*?<!-- /block -->\n" % re.escape(bid), "", kit, flags=re.S
        )
        assert n == 1
    t.write("kit_questions.md", kit)
    t.turn()


@pytest.mark.parametrize("blocks", [2, 3])
@pytest.mark.parametrize("how", ["stop", "sent"])
def test_a_reply_headed_by_a_question_with_a_block_of_it_is_never_its_feedback(
    tmp_path,
    chatting,  # noqa: F811
    how,
    blocks,
):
    """A plain `turn` filed it from the copy by itself, and the question's feedback was never sent."""
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names = pieces_of(t, "no_case")
    if blocks == 2:
        only_two_blocks(t, names[1])
    pieces = written(t)
    send(t, *pieces[0])
    before, reply = read(t, "feedback.md"), quoting(t, names[1])
    getattr(chatting, how)(*((("08:41", reply)) if how == "stop" else (reply, "08:41")))
    out = t.turn()
    assert read(t, "feedback.md") == before and out["next"]["then"].startswith(PIECE + names[1])
    assert '("**%s:** You asked for the reason.' % names[1] in out["next"]["fix"][0]
    # nor under its name: the copy is refused, and the text typed is kept in doubt
    r = t.turn("--sent", "--piece", names[1], "--as-sent", ok=False)
    assert '"counted": []' in r.stdout or r.returncode == 2
    assert read(t, "feedback.md") == before
    out = send(t, names[1], reply)
    assert out["next"]["counted"] == [] and read(t, "feedback.md") == before
    assert as_printed(t, out, "it was a reply to the learner")["phase"] == "feedback"
    for piece in pieces[1:]:
        out = send(t, *piece)
    assert out["phase"] == "saving" and read(t, "feedback.md") == joined(x for _, x in pieces)


def test_the_same_reply_typed_without_copies_is_kept_apart_too(tmp_path):
    """Run by habit with the command `next` printed for the piece: named, and in no log."""
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, pieces = pieces_of(t, "no_case"), written(t)
    send(t, *pieces[0])
    out = send(t, names[1], quoting(t, names[1]))
    assert out["next"]["counted"] == [] and "does not read as %s." % names[1] in str(out["next"])
    out = as_printed(t, t.turn(), "it was a reply to the learner")
    assert out["next"]["then"] == PIECE + names[1] and doubts(out) == []
    for piece in pieces[1:]:
        out = send(t, *piece)
    assert out["phase"] == "saving" and read(t, "feedback.md") == joined(x for _, x in pieces)


def test_a_reply_is_not_taken_from_its_copy_with_as_sent_either(t, chatting):  # noqa: F811
    long_rule(t)
    pieces = texts(t)
    chatting.sent(pieces[0], "08:32")
    out = send(t, STEPS, pieces[0])
    assert out["next"]["then"] == PIECE + POINTS + " --as-sent"
    chatting.sent("My answer: it is so by the source, as I wrote before.", "08:34")
    out = t.turn("--sent", "--piece", POINTS, "--as-sent")
    assert out["next"]["counted"] == [] and "does not read as" in out["next"]["fix"][0]
    assert read(t, "feedback.md") == pieces[0] + "\n"


def test_a_piece_among_replies_is_filed_by_its_time_and_the_reply_stays_out(t, chatting):  # noqa: F811
    long_rule(t)
    pieces = texts(t)
    chatting.sent(pieces[0], "08:32")
    chatting.sent("As I said: %s" % rule_of(t, POINTS), "08:33")
    chatting.sent(pieces[1], "08:34")
    line = t.turn()["next"]["fix"][0]
    whens = re.findall(r"2026-11-01T08:3\d:\d\dZ", line)
    assert "3 message(s) went out" in line and len(whens) == 3
    r = t.turn("--label", "reflection", input=REFLECTION, ok=False)  # refused for what is owed
    assert r.returncode == 2 and "not sent yet: %s, " % STEPS in r.stdout
    r = t.turn("--sent", "--piece", STEPS, "--as-sent", ok=False)  # which of the three?
    assert r.returncode == 2 and all(when in r.stdout for when in whens)
    for name, when in ((STEPS, whens[0]), (POINTS, whens[2])):
        out = t.turn("--sent", "--piece", name, "--as-sent", "--at", when)
    assert read(t, "feedback.md") == joined(pieces[:2]) and stamp(t)["names"] == [STEPS, POINTS]
    assert "1 message(s) went out" in out["next"]["fix"][0]
    assert out["next"]["send"].startswith(CLOSING)


def test_the_examiners_word_with_no_text_uses_no_copy(t, chatting):  # noqa: F811
    """The copies not filed yet are still there, and are named, after a word on another piece."""
    drafted(t)
    pieces = texts(t)
    send(t, STEPS, pieces[0])
    chatting.sent(pieces[2], "08:36")
    line = sure(t, POINTS)["next"]["fix"][0]
    when = re.search(r"2026-11-01T08:36:\d\dZ", line).group()
    out = t.turn("--sent", "--piece", CLOSING, "--as-sent", "--at", when)
    assert out["phase"] == "saving" and read(t, "feedback.md") == joined([pieces[0], pieces[2]])


def test_a_reply_given_as_a_piece_is_kept_apart_until_it_is_said_to_be_one(t):
    """Typed, as `next` asks for a piece after the learner's question. It is no part of the log, and is
    named on every call, also once the piece itself has come: the save waits for the word on it."""
    long_rule(t)
    pieces = texts(t)
    send(t, STEPS, pieces[0])
    out = t.turn("--label", "notes", input="Why?")
    assert "A reply to the learner is no piece" in out["next"]["fix"][-1]
    out = send(t, POINTS, "Because the source says so, and it holds in this case too.")
    first = "first settle the text in doubt that was given as %s" % POINTS  # not sent twice
    assert out["next"]["counted"] == [] and out["next"]["send"].startswith(first)
    assert first in t.turn()["next"]["fix"][-1]
    for later in (out, t.turn(), t.turn("--label", "notes", input="I see.")):
        line = later["next"]["fix"][0]
        assert line.startswith('text 1, "Because the source says so,') and "is kept" in line
        assert "it was a reply to the learner: `turn --sent --reply 1`" in line
        assert way_on(POINTS) not in str(later["next"])  # one meaning for a command: not both
    assert read(t, "feedback.md") == pieces[0] + "\n"
    out = send(t, POINTS, pieces[1])
    assert out["next"]["counted"] == [POINTS] and doubts(out) == [1]
    send(t, CLOSING, pieces[2])
    r = t.run("save", "--work", t.path, ok=False)
    assert r.returncode == 2 and not saved(t)
    for out in (t.turn(), t.turn("--label", "notes", input="I see."), t.turn()):
        assert out["phase"] == "feedback" and out["next"]["then"] == "turn" and doubts(out) == [1]
    r = t.turn("--sent", input="One more thing.", ok=False)  # no piece is left for it to be
    assert r.returncode == 2 and "text 1, " in r.stdout
    out = as_printed(t, out, "it was a reply to the learner")
    assert out["phase"] == "saving" and out["next"]["counted"] == [] and "filed" not in out
    assert read(t, "feedback.md") == joined(pieces) and stamp(t)["pieces"] == 3
    assert "in_doubt" not in t.read_json("times.json")


# ---------------------------------------------------------------- 2, 3. what the log holds is not added again


@pytest.mark.parametrize("flag", ["name", "due", "none"])
def test_a_piece_given_again_after_the_next_changes_nothing(t, flag):
    drafted(t)
    pieces = texts(t)
    for name, text in zip(NAMES[:2], pieces):
        send(t, name, text)
    before = stamp(t)
    for n, text in ((0, pieces[0]), (1, pieces[1]), (0, pieces[0] + "\n\n")):
        how = {"name": ["--piece", NAMES[n]], "due": ["--piece"], "none": []}[flag]
        out = t.turn("--sent", *how, input=text)
        assert out["phase"] == "feedback" and out["next"]["counted"] == []
        assert "filed before" in out["next"]["fix"][0] and out["next"]["send"].startswith(CLOSING)
    assert read(t, "feedback.md") == joined(pieces[:2]) and stamp(t) == before
    assert send(t, CLOSING, pieces[2])["phase"] == "saving"


@pytest.mark.parametrize("slip", [False, True])
@pytest.mark.parametrize("n", [1, 2])
def test_the_whole_message_given_after_some_pieces_adds_only_the_rest(t, n, slip):
    """Also where the first was typed with a slip: the log once held it twice."""
    drafted(t)
    pieces = texts(t)
    first = pieces[0].replace("Written live", "Writen live", 1) if slip else pieces[0]
    assert (first == pieces[0]) is not slip
    for name, text in zip(NAMES[:n], [first] + pieces[1:]):
        send(t, name, text)
    out = t.turn("--sent", input="\n\n".join(pieces))
    assert out["phase"] == "saving" and out["next"]["counted"] == NAMES[n:]
    assert read(t, "feedback.md") == joined([first] + pieces[1:])


def test_a_piece_given_again_with_another_figure_is_not_the_same_text(t):
    """A corrected dose is new, and stands in the log as it was sent."""
    drafted(t)
    pieces = texts(t)
    old = pieces[0] + "\n\nGive 5 mg of the made-up agent at once, and again after a day."
    send(t, STEPS, old)
    new = old.replace("5 mg", "50 mg")
    out = send(t, STEPS, new)
    assert out["next"]["counted"] == [] and "50 mg" in read(t, "feedback.md")


def test_the_first_piece_again_with_the_last_adds_only_the_last(t):
    drafted(t)
    pieces = texts(t)
    for name, text in zip(NAMES[:2], pieces):
        send(t, name, text)
    out = t.turn("--sent", input="An answer to you.\n\n" + pieces[0] + "\n\n" + pieces[2])
    assert out["phase"] == "saving"
    assert read(t, "feedback.md") == joined(pieces[:2] + ["An answer to you.", pieces[2]])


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


def test_a_piece_whose_filing_was_cut_short_is_still_named_and_given_again_is_not_doubled(t):
    """In the log and not in the stamp, and the chat went on with the piece after it."""
    from test_feedback_wait import cut_short

    drafted(t)
    pieces = texts(t)
    send(t, STEPS, pieces[0])
    cut_short(t, "times.json", "--sent", "--piece", POINTS, text=pieces[1])
    out = send(t, CLOSING, pieces[2])
    assert out["phase"] == "feedback" and out["next"]["then"] == PIECE + POINTS
    out = send(t, POINTS, pieces[1])
    assert out["phase"] == "saving" and out["next"]["counted"] == [POINTS]
    assert read(t, "feedback.md") == joined(pieces)


# ---------------------------------------------------------------- 4. the save waits, and there is always a way on


def test_without_the_piece_flag_no_piece_is_taken_for_the_whole(t):
    """`--piece` left out once ended the feedback, refused the rest and let the save go on. The text is
    kept, so naming it costs one short line."""
    drafted(t)
    pieces = texts(t)
    for n, text in enumerate(pieces[:-1]):
        out = t.turn("--sent", input=text)
        assert out["phase"] == "feedback" and out["next"]["counted"] == []
        assert t.turn()["phase"] == "feedback" and not saved(t)
        out = sure(t, NAMES[n], str(n + 1))
        assert out["next"]["counted"] == [NAMES[n]] and "fix" not in out["next"]
        r = t.run("save", "--work", t.path, ok=False)
        assert r.returncode == 2 and not saved(t)
    assert t.turn("--sent", input=pieces[-1])["phase"] == "saving"  # all that was left
    assert read(t, "feedback.md") == joined(pieces) and stamp(t)["pieces"] == 3


def test_the_word_on_a_text_in_doubt_files_it_at_the_time_it_was_given(t):
    drafted(t)
    pieces = texts(t)
    text = "My own words for all of it, under no title at all."
    t.turn("--sent", "--piece", STEPS, "--at", at("08:32"), input=text)
    out = t.turn("--sent", "--piece", STEPS, "--sure", "1", "--at", at("08:33"))
    assert out["next"]["counted"] == [STEPS] and read(t, "feedback.md") == text + "\n"
    send(t, POINTS, "No title here either.", "--at", at("08:34"))
    sure(t, POINTS, "2")
    assert stamp(t)["last_at"] == at("08:34")
    assert send(t, CLOSING, pieces[2])["phase"] == "saving"


@pytest.mark.parametrize("before", [0, 1])
def test_a_last_message_without_a_piece_drafted_names_it_on_every_call(t, before):
    drafted(t)
    pieces = texts(t)
    for name, text in zip(NAMES[:before], pieces):
        send(t, name, text)
    given = [n for n in NAMES[before:] if n != POINTS]
    rest = [text for name, text in zip(NAMES, pieces) if name in given]
    outs = [send(t, ",".join(given), "\n\n".join(rest))]
    outs += [t.turn(), t.turn("--label", "notes", input="Thanks."), t.turn()]
    for out in outs:
        assert out["phase"] == "feedback" and out["next"]["then"] == PIECE + POINTS
        assert way_on(POINTS) in str(out["next"])
    r = t.run("save", "--work", t.path, ok=False)
    assert r.returncode == 2 and "`turn` names those not sent yet" in r.stdout and not saved(t)
    r = t.turn("--label", "reflection", input=REFLECTION, ok=False)
    assert r.returncode == 2 and "not sent yet: %s," % POINTS in r.stdout
    out = send(t, POINTS, pieces[1])  # sent now, after the prompt
    assert out["phase"] == "saving" and out["next"]["counted"] == [POINTS]
    log = read(t, "feedback.md")
    assert log.count(pieces[1]) == 1 and log.endswith(pieces[1] + "\n")  # as sent, in that order
    assert log.strip() in to_close(t)[0]["transcript"]


def test_a_case_with_no_point_missed_is_saved_without_a_points_piece(t):
    """All that was prepared for it is a block the examiner may drop (grading.md §2.3): said, not
    sent, and nothing false is filed."""
    drafted(t, fill)
    pieces = texts(t)
    out = send(t, STEPS, pieces[0], "--at", at("08:32"))
    assert way_on(POINTS) in out["next"]["send"] and "nothing to say" in out["next"]["send"]
    out = sure(t, POINTS)
    assert out["next"]["counted"] == [POINTS] and out["next"]["then"] == PIECE + CLOSING
    assert send(t, CLOSING, pieces[2], "--at", at("08:35"))["phase"] == "saving"
    assert read(t, "feedback.md") == joined([pieces[0], pieces[2]]) and stamp(t)["pieces"] == 2
    timing = to_close(t)[1]["timing"]["feedback"]
    assert timing["first_words"] == 12.0 and timing["complete"] == 15.0


def test_a_case_with_no_point_missed_is_sent_in_its_pieces_all_the_same(t):
    """What follows the steps has then no title: known by most of what it was prepared to say."""
    drafted(t, fill)
    pieces = texts(t)
    assert "What to take from it" not in pieces[1]
    send(t, STEPS, pieces[0])
    out = send(t, POINTS, "A made-up answer to your question.")
    assert out["next"]["counted"] == []
    as_printed(t, out, "it was a reply to the learner")
    for n in (1, 2):
        out = send(t, NAMES[n], pieces[n])
        assert out["next"]["counted"] == [NAMES[n]]
    assert out["phase"] == "saving"


def test_a_piece_that_went_out_in_other_words_is_counted_on_the_examiners_word(t):
    """One message whose points stand under another title: the way on is printed, with no text to give."""
    drafted(t)
    pieces = texts(t)
    text = "\n\n".join(pieces).replace("What to take from it", "The lessons")
    text = text.replace(rule_of(t, POINTS).split(".")[0], "Said otherwise")
    out = t.turn("--sent", "--at", at("08:36"), input=text)
    line = out["next"]["fix"][0]
    assert out["phase"] == "feedback" and out["next"]["counted"] == []
    assert "does not read as %s." % POINTS in line
    out = as_printed(t, out, "the learner has %s in it too, in other words" % POINTS)
    assert out["phase"] == "saving" and out["next"]["counted"] == NAMES
    assert read(t, "feedback.md") == text and stamp(t)["at"] == at("08:36")
    feedback = to_close(t)[1]["timing"]["feedback"]  # one message: its first words are not known
    assert feedback["whole"] is True and "first_words" not in feedback


def test_a_text_in_doubt_stays_named_while_another_piece_is_filed(t):
    """The examiner goes on with the next piece and settles the doubt after it: the text is not lost, and
    a word on another piece does not file it."""
    drafted(t)
    pieces, own = texts(t), "My own words on the two points, under no title."
    send(t, STEPS, pieces[0])
    send(t, POINTS, own)
    out = send(t, CLOSING, pieces[2])
    assert out["next"]["counted"] == [CLOSING] and doubts(out) == [1]
    assert own not in read(t, "feedback.md")
    assert as_printed(t, out, "the learner has %s in it" % POINTS)["phase"] == "saving"
    assert read(t, "feedback.md") == joined([pieces[0], pieces[2], own])


def test_a_word_on_one_piece_does_not_file_a_reply_given_as_another(t):
    drafted(t)
    pieces, reply = texts(t), "A reply to you, given by mistake."
    send(t, STEPS, pieces[0])
    send(t, CLOSING, reply)
    out = sure(t, POINTS)
    assert out["next"]["counted"] == [POINTS] and reply not in read(t, "feedback.md")
    t.turn("--sent", "--reply", "1")
    assert send(t, CLOSING, pieces[2])["phase"] == "saving"
    assert read(t, "feedback.md") == joined([pieces[0], pieces[2]])


@pytest.mark.parametrize("copies_on", [False, True])
@pytest.mark.parametrize("first", [1, 2])
def test_two_texts_in_doubt_are_both_settled_and_neither_is_lost(
    tmp_path, request, copies_on, first
):
    """One question in the examiner's own words, then all the rest in one message: the second text took
    the place of the first without a word, and the round was saved without that question's feedback."""
    chat = request.getfixturevalue("chatting") if copies_on else None
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, pieces = pieces_of(t, "no_case"), texts(t)
    own = "**%s** In my own words: a made-up rule, told as one tells it to a friend." % names[2]
    rest = "\n\n".join(pieces[:2] + pieces[3:])
    if chat:
        chat.sent(own, "08:32")
    out = send(t, names[2], own)
    assert out["next"]["counted"] == [] and doubts(out) == [1]
    if chat:
        chat.sent(rest, "08:34")
    out = t.turn("--sent", *(["--as-sent"] if chat else []), input=rest)
    assert out["next"]["counted"] == [] and doubts(out) == [1, 2]
    for out in (t.turn(), t.turn("--label", "notes", input="Reading.")):  # each, on every call
        assert doubts(out) == [1, 2]
    # nothing of either piece is counted without its text
    for name in (names[2], names[0]):
        r = sure(t, name, ok=False)
        assert r.returncode == 2 and "so nothing is counted: text 1, " in r.stdout
    of_rest = "it is %s and no more" % ", ".join(names[:2] + names[3:])
    of_own = "the learner has %s in it, in other words" % names[2]
    for n, what in enumerate([of_own, of_rest] if first == 1 else [of_rest, of_own]):
        out = as_printed(t, t.turn(), what)
        assert out["phase"] == ("saving" if n else "feedback")
        assert n or doubts(out) == [3 - first]  # the other keeps its number
    assert read(t, "feedback.md") == joined([own, rest] if first == 1 else [rest, own])
    transcript = to_close(t)[0]["transcript"]
    assert own in transcript and rest in transcript


def test_a_text_in_doubt_is_kept_while_the_rest_is_filed_as_the_whole(t):
    """Every piece is counted by a text that reads as the whole: the round still waits for the other."""
    drafted(t)
    pieces, own = texts(t), "The two points in my own words, which the learner has read."
    send(t, POINTS, own)
    out = t.turn("--sent", "--at", at("08:36"), input="\n\n".join(pieces))
    assert out["phase"] == "feedback" and out["next"]["counted"] == NAMES and doubts(out) == [1]
    assert out["next"]["then"] == "turn" and "goes on to the save" in out["next"]["send"]
    out = as_printed(t, out, "the learner has %s in it" % POINTS)
    assert out["phase"] == "saving" and read(t, "feedback.md") == joined(pieces + [own])


def test_a_number_that_is_settled_or_was_never_given_is_refused(t):
    drafted(t)
    pieces = texts(t)
    send(t, STEPS, "No title here.")
    send(t, POINTS, "Nor here.")
    t.turn("--sent", "--reply", "1")
    for bad in (["--piece", STEPS, "--sure", "1"], ["--reply", "1"], ["--reply", "3"]):
        r = t.turn("--sent", *bad, ok=False)
        assert r.returncode == 2 and "is in doubt" in r.stdout and "text 2, " in r.stdout
    r = t.turn("--sent", "--piece", POINTS, "--sure", "2", input="Another text.", ok=False)
    assert r.returncode == 2 and "give another text without it" in r.stdout
    r = t.turn("--sent", "--piece", POINTS, "--reply", "2", ok=False)
    assert r.returncode == 2 and "is no piece" in r.stdout
    assert doubts(t.turn()) == [2] and not os.path.exists(t.p("feedback.md"))
    assert send(t, STEPS, pieces[0])["next"]["counted"] == [STEPS]


@pytest.mark.parametrize("name", ["feedback.md", "times.json"])
def test_a_text_in_doubt_is_not_lost_when_its_filing_is_cut_short(t, name):
    from test_feedback_wait import cut_short

    drafted(t)
    pieces, own = texts(t), "The steps in my own words."
    send(t, STEPS, own)
    cut_short(t, name, "--sent", "--piece", STEPS, "--sure", "1", text="")
    assert doubts(t.turn()) == [1]
    assert sure(t, STEPS, "1")["next"]["counted"] == [STEPS]
    for name, text in zip(NAMES[1:], pieces[1:]):
        out = send(t, name, text)
    assert out["phase"] == "saving" and read(t, "feedback.md") == joined([own] + pieces[1:])


@pytest.mark.parametrize("copies_on", [False, True])
def test_a_draft_that_lost_its_piece_lines_lets_nothing_write_over_the_log(t, request, copies_on):
    """The text was taken for the whole, and stood in the log in place of what had gone out."""
    chat = request.getfixturevalue("chatting") if copies_on else None
    long_rule(t)  # by which a copy was known as the whole feedback
    pieces = texts(t)
    if chat:
        chat.sent(pieces[0], "08:32")
    send(t, STEPS, pieces[0])
    cut = read(t, "draft.md")
    t.write("draft.md", re.sub(r"<!-- piece: .*? -->\n", "", cut))
    if chat:
        chat.sent(pieces[1], "08:34")
    for how in ([], ["--piece", POINTS], ["--piece", POINTS, "--sure"]):
        r = t.turn("--sent", *how, input=pieces[1], ok=False)
        assert r.returncode == 2 and "nothing was filed" in r.stdout and "Run `turn`" in r.stdout
        assert read(t, "feedback.md") == pieces[0] + "\n"
    out = t.turn()  # drafted again, with its lines
    assert read(t, "draft.md") == cut and out["next"]["send"].startswith(POINTS)
    assert not chat or not any(n.endswith(".aside") for n in chat.names())
    for piece in written(t)[1:]:
        out = send(t, *piece)
    assert out["phase"] == "saving" and read(t, "feedback.md") == joined(pieces)


def test_a_word_with_no_text_is_no_feedback_where_none_was_given(t):
    drafted(t)
    r = t.turn("--sent", "--piece", STEPS, "--sure", ok=False)
    assert r.returncode == 2 and "nothing of the final feedback is in the log" in r.stdout
    assert not os.path.exists(t.p("feedback.md")) and t.turn()["next"]["then"] == PIECE + STEPS


def test_sure_is_refused_where_no_piece_of_the_final_feedback_waits(t):
    assert t.turn("--sure", ok=False).returncode == 2
    to_marking(t)
    r = t.turn("--sent", "--sure", input="x", ok=False)
    assert r.returncode == 2 and "--sure and --reply are your word" in r.stdout
    assert t.turn("--sent", "--reply", "1", ok=False).returncode == 2
    assert t.turn("--reply", "1", ok=False).returncode == 2
    t.write("round.json", missed(t.read_json("round.json")))
    t.turn()
    send(t, STEPS, texts(t)[0])
    t.turn("--label", "dispute", input="I did say so.")
    r = t.turn("--sent", "--sure", input="It stands.", ok=False)  # a reply is no piece
    assert r.returncode == 2 and "dispute" in r.stdout


@pytest.mark.parametrize("way", ["again", "sure", "prompt"])
def test_closing_parts_without_the_prompt_do_not_end_the_feedback_by_themselves(t, way):
    """In doubt they are kept; the same text a second time, the examiner's word, or the prompt itself
    ends it. The second time was once answered "filed before", and the round could not be saved."""
    drafted(t)
    pieces = texts(t)
    for name, text in zip(NAMES[:2], pieces):
        send(t, name, text)
    live = "**Remember**\n\nOne made-up rule.\n\n**Til umhugsunar**\n\nHve vel? (1 til 5)"
    out = send(t, CLOSING, live)
    assert out["phase"] == "feedback" and out["next"]["counted"] == [] and not saved(t)
    if way == "prompt":  # another text: the first is still to be settled
        assert doubts(send(t, CLOSING, live + "\n\n" + PROMPT)) == [1]
        out = t.turn("--sent", "--reply", "1")
        live += "\n\n" + PROMPT
        assert out["phase"] == "saving" and read(t, "feedback.md") == joined(pieces[:2] + [live])
        return
    if way == "sure":
        out = as_printed(t, out, "the learner has %s in it, in other words" % CLOSING)
    else:
        out = send(t, CLOSING, live)
    assert out["phase"] == "saving" and out["next"]["counted"] == [CLOSING]
    assert read(t, "feedback.md") == joined(pieces[:2] + [live])


def test_a_prompt_in_other_words_from_its_copy_ends_the_round_on_the_examiners_word(t, chatting):  # noqa: F811
    """Nothing typed again, and the time is when it went out."""
    drafted(t)
    pieces = texts(t)
    chatting.sent(pieces[0], "08:32")
    send(t, STEPS, pieces[0])
    send(t, POINTS, pieces[1])
    live = "**Remember**\n\nOne rule.\n\n**Til umhugsunar**\n\nHve vel? (1 til 5)"
    chatting.sent(live, "08:36")
    out = t.turn("--sent", "--piece", CLOSING, "--as-sent")
    assert out["phase"] == "feedback" and out["next"]["counted"] == []
    assert sure(t, CLOSING, "1")["phase"] == "saving"
    assert read(t, "feedback.md") == joined(pieces[:2] + [live])
    assert stamp(t)["complete_at"].startswith("2026-11-01T08:36:")


@pytest.mark.parametrize(
    "prompt, ends",
    [
        ("### Quick reflection", True),
        ("Quick reflection.", True),
        ("**Quick reflection.** (a minute)", True),
        ("**Reflection**\n\nHow did it go?", True),
        ("How comfortable are you with each of these?", True),
        ("1. Comfort with each area, 1\u20135: _", True),
        ("1. **Comfort** with each area, 1 to 5 (5 = could teach it):", True),
        ("*Quick reflection: at the end.*", False),
        ("The quick reflection comes last.", False),
        ("Quick reflections of light are made up.", False),
        ("Give 1-5 mg for comfort.", False),
    ],
)
def test_what_is_taken_for_the_reflection_prompt(t, prompt, ends):
    drafted(t)
    for name, text in zip(NAMES[:2], texts(t)):
        send(t, name, text)
    assert (send(t, CLOSING, "Summary.\n\n" + prompt)["phase"] == "saving") is ends


def test_the_prompt_named_in_the_first_piece_does_not_bring_the_closing_parts(t):
    drafted(t)
    pieces = texts(t)
    out = send(t, STEPS, "*Quick reflection: at the end.*\n\n**Quick reflection**\n\n" + pieces[0])
    assert out["next"]["counted"] == [STEPS] and out["next"]["then"] == PIECE + POINTS


def test_a_round_without_a_kit_goes_out_as_one_message(tmp_path):
    """Nothing prepared, so a question is known by its heading alone, and by the prompt at the end."""
    from test_turn import Turns

    t = Turns(tmp_path).setup()
    out = play(t)["sent_feedback"]
    assert out["phase"] == "saving" and out["next"]["counted"] == ["Q1", "Q2", CLOSING]


def test_a_question_without_a_kit_that_the_message_does_not_name_is_still_owed(tmp_path):
    from test_turn import Turns

    t = Turns(tmp_path).setup()
    play(t, until="asked")
    t.turn("--label", "answer", input=ANSWERS)
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    out = t.turn("--sent", input="**Q1** right.\n\n" + PROMPT)
    assert out["phase"] == "feedback" and out["next"]["counted"] == []
    assert "does not read as Q2." in out["next"]["fix"][0]
    out = as_printed(t, out, "it is Q1, %s and no more" % CLOSING)  # what it does hold
    assert out["next"]["counted"] == ["Q1", CLOSING] and out["next"]["then"] == PIECE + "Q2"
    assert send(t, "Q2", "**Q2** right.")["phase"] == "saving"


# ---------------------------------------------------------------- 5. the reply to a dispute that held a piece


def test_the_reply_that_held_a_piece_is_given_again_under_the_pieces_name(t):
    drafted(t)
    pieces = texts(t)
    send(t, STEPS, pieces[0])
    t.turn("--label", "dispute", input="I did say so.")
    both = "The grade stands, by the source.\n\n" + pieces[1]
    out = t.turn("--sent", input=both)["next"]
    assert "give the same message to `%s` once more" % (PIECE + POINTS) in out["fix"][0]
    assert out["then"] == PIECE + POINTS and "run `turn` first" in out["fix"][0]
    assert send(t, POINTS, both)["next"]["counted"] == [POINTS]
    t.turn("--label", "dispute", input="And that too.")
    out = t.turn("--sent", input="It stands.")["next"]  # one left: the last
    assert "to `%s` once more" % (PIECE + CLOSING) in out["fix"][0]
    assert out["then"] == PIECE + CLOSING


# ---------------------------------------------------------------- 6. a question's name is not its feedback


def test_a_text_headed_by_another_question_is_not_taken_for_the_one_it_is_given_as(tmp_path):
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, pieces = pieces_of(t, "no_case"), texts(t)
    send(t, names[0], pieces[0])
    out = send(t, names[1], pieces[2])
    assert out["next"]["counted"] == [] and stamp(t)["names"] == names[:1]
    out = send(t, names[2], pieces[2])  # given again under its own name: in doubt no more
    assert (
        doubts(out) == []
        and out["next"]["counted"] == [names[2]]
        and out["next"]["then"] == PIECE + names[1]
    )
    assert read(t, "feedback.md") == joined([pieces[0], pieces[2]])


def test_an_item_rewritten_beside_another_is_counted_on_the_examiners_word(tmp_path):
    """Two items in one message, the second in other words: once asked for a second time."""
    t = round_of(tmp_path, "no_case")
    drafted(t, marked)
    names, pieces = pieces_of(t, "no_case"), texts(t)
    send(t, names[0], pieces[0])
    both, given = pieces[1] + "\n\n**%s** In my own words." % names[2], ",".join(names[1:3])
    out = send(t, given, both)
    assert "does not read as %s." % names[2] in out["next"]["fix"][0]
    out = as_printed(t, out, "the learner has %s in it too, in other words" % names[2])
    assert out["next"]["counted"] == names[1:3] and out["next"]["then"] == PIECE + CLOSING
    assert read(t, "feedback.md") == joined([pieces[0], both])


def test_every_filing_prints_what_it_counted(tmp_path):
    t = round_of(tmp_path, "case_first")
    drafted(t, marked)
    for name, text in written(t):
        assert send(t, name, text)["next"]["counted"] == [name]


# ---------------------------------------------------------------- 7. a dispute upheld between two pieces


def test_the_numbers_that_the_steps_sent_to_are_kept_when_a_mark_changes(t):
    """The first point fell, and the draft numbered the second as the first: an arrow that had gone
    out led nowhere."""
    drafted(t)
    pieces = texts(t)
    assert "\u2192 \u2460" in pieces[0] and "\u2192 \u2461" in pieces[0]
    out = send(t, STEPS, pieces[0])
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
    out = send(t, POINTS, texts(t)[1])
    assert out["next"]["counted"] == [POINTS] and "keep the numbers" not in json.dumps(out)


def test_a_dispute_that_changes_no_mark_says_nothing_of_the_numbers(t):
    drafted(t)
    send(t, STEPS, texts(t)[0])
    t.turn("--label", "dispute", input="I did say the first step.")
    t.turn("--sent", input="It stands.")
    assert "keep the numbers" not in json.dumps(t.turn())


# ---------------------------------------------------------------- `sent` run by hand


def test_sent_by_hand_does_not_end_a_feedback_that_goes_out_in_pieces(t):
    drafted(t)
    send(t, STEPS, texts(t)[0])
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
    out = send(t, *pieces[0])
    assert "sent" in copies(t)["same"]
    chatting.learner("Why?", "08:33")
    t.turn("--label", "notes", input="Why?")
    chatting.stop("08:34", "Because of a made-up rule that I have just explained to you above.")
    assert t.turn()["phase"] == "feedback"
    for n, (name, text) in enumerate(pieces[1:], 35):
        chatting.sent(text, "08:%d" % n)
        out = t.turn("--sent", "--piece", name, "--as-sent")
        assert out["next"]["counted"] == [name]
    assert out["phase"] == "saving" and copies(t)["as_sent"] == len(pieces) - 1
    assert read(t, "feedback.md") == joined([text for _, text in pieces])
    doc = to_close(t)[0]
    assert read(t, "feedback.md").strip() in doc["transcript"]
