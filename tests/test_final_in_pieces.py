# SPDX-License-Identifier: MIT
"""Issue #928 (#920, part 4): the final feedback of a round with a case goes out in pieces, as the
questions' feedback does (#717): first the reveal and the case step by step, then the case's
points, then the closing parts with the reflection prompt. The draft is written whole, with every
mark and cause in, and only cut, so the message, its order and its log are those of a round sent
whole. The tests run `turn` on made-up rounds and read what it prints and files."""

import copy
import json
import os
import re

import pytest

from examples import cme
from test_forms import fill, item
from test_round_copy import chatting, copies  # noqa: F401  (a fixture)
from test_turn import REFLECTION, at, fill_reflection
from test_turn_case import FEEDBACK_Q, FINAL, STAGE1, authored, learner

STEPS, POINTS, CLOSING = "the case step by step", "the case's points", "the closing parts"
PIECE = "turn --sent --piece"
PROMPT = "**Quick reflection** (about a minute)\n1. Comfort, 1-5: _"
GLOSSARY = "Abbreviations: none."


def missed(form):
    """Graded as an examiner would: two elements of the case marked down, the rest as they should."""
    fill(form)
    rubric = item(form, "case")["rubric"]
    rubric[0].update(mark="missed", quote="", cause="knowledge:missing")
    rubric[1].update(mark="partial", cause="knowledge:numeric")
    return form


def to_marking(t):
    """A round played to its last answers (08:30 where it has a case), through `turn` alone."""
    out = t.begin("--at", at("08:00"))
    files = authored(t)
    for name, text in files.items():
        t.write(name, text)
    out = t.turn("--at", at("08:01"))
    for _ in range(12):
        p, nxt = out["phase"], out["next"]
        if nxt.get("then") == "turn --sent --printed":
            out = t.turn("--sent", "--printed", "--at", at("08:02"), input="")
        elif p == "asked":
            out = t.turn("--label", "answer", "--at", at("08:10"), input="Q1 B sure\nQ2: LP")
        elif (
            p == "marking"
            and "sealed_case.md" in files
            and "case" not in [i["key"] for i in t.read_json("round.json")["items"]]
        ):
            t.write("round.json", fill(t.read_json("round.json")))
            out = t.turn("--at", at("08:11"))
        elif p == "questions_feedback":
            out = t.turn("--sent", "--at", at("08:12"), input=FEEDBACK_Q)
        elif p == "case":
            out = t.turn("--label", "answer", "--at", at("08:20"), input=STAGE1)
        elif p == "stage2":
            out = t.turn("--sent", "--at", at("08:21"), input="Stage 2.\n\n" + nxt["bank"])
        elif p == "final":
            out = t.turn("--label", "answer", "--at", at("08:30"), input=FINAL)
        elif p == "marking":
            return out
    raise AssertionError(out["phase"])


def drafted(t, mark=missed):
    to_marking(t)
    t.write("round.json", mark(t.read_json("round.json")))
    return t.turn("--at", at("08:31"))


def read(t, name):
    with open(t.p(name), encoding="utf-8") as fh:
        return fh.read()


def written(t):
    """[(name, text)]: the final feedback as an examiner writes it from the draft, piece by piece:
    the finished blocks as they stand, the live parts written, the comment lines out."""
    head, *rest = re.split(r"^<!-- piece: (.+) -->\n", read(t, "draft.md"), flags=re.M)
    out = []
    for name, text in zip(rest[::2], rest[1::2]):
        text = re.sub(r"<!-- notes: .*?<!-- /notes -->\n?", "", text, flags=re.S)
        text = re.sub(r"<!--.*?-->\n?", "", text, flags=re.S)
        text = text.replace("[live: the reflection prompt]", PROMPT)
        text = re.sub(r"\[live: point (\S+).*?\]\n", r"\1 A made-up rule.\n", text, flags=re.S)
        text = re.sub(r"\[live:.*?\]", "Written live for %s." % name, text, flags=re.S)
        out.append((name, (text if out else GLOSSARY + "\n\n" + text).strip()))
    return out


def stamp(t):
    return next(e for e in t.read_json("times.json")["stamps"] if e["what"] == "sent:feedback")


def to_close(t):
    """From the final feedback filed to the close; the session document and the ledger's entry."""
    saved = t.turn("--at", at("08:40"))
    assert saved["phase"] == "reflection"
    t.turn("--label", "reflection", "--at", at("08:45"), input=REFLECTION)
    fill_reflection(t)
    assert t.turn("--at", at("08:46"))["phase"] == "closed"
    entry = t.read_json("publish", "data", "state.json")["sessions"][-1]
    return t.read_json("publish", "data", "sessions", "S0001.json"), entry


@pytest.fixture
def t(tmp_path):
    return learner(tmp_path, "questions_one_step")


# ---------------------------------------------------------------- the draft: whole, and cut


def test_the_draft_is_cut_after_the_steps_and_before_the_closing_parts(t):
    out = drafted(t)
    assert out["phase"] == "feedback" and out["next"]["then"] == PIECE
    assert out["next"]["draft"] == t.p("draft.md") and out["next"]["result"]["pieces"] == 3
    text = read(t, "draft.md")
    cuts = [m.group(1) for m in re.finditer(r"^<!-- piece: (.+) -->$", text, re.M)]
    assert cuts == [STEPS, POINTS, CLOSING]
    steps, points, closing = (text.index("<!-- piece: %s -->" % c) for c in cuts)
    # the glossary line stands above the first, the reveal and the steps in it
    assert text.index("the glossary line") < steps < text.index("<!-- block: case reveal -->")
    assert text.index("**The case, step by step**") < points
    assert points < text.index("**What to take from it**") < text.index("[live: point \u2460")
    assert text.index("<!-- block: case differential -->") < closing
    assert closing < text.index("[live: the round summary") < text.index("the reflection prompt]")
    assert out["next"]["send"].count("in one message") == 1  # a session that cannot send mid-turn


def test_the_steps_go_out_before_the_points_so_their_numbers_are_settled_first(t):
    assert "settle the points' order and numbers first" in drafted(t)["next"]["send"]


def test_a_figure_that_belongs_to_a_step_goes_out_with_the_steps(t):
    """The figures' notes stand at the end of the item, under the points' line."""
    assert "a figure that belongs to a step" not in drafted(t)["next"]["send"]
    figures = (
        "## Figures\ncase.1 | a made-up sign\n- made-up source | https://example.org/x | look\n"
    )
    kit = re.sub(r"## Figures\n.*?(?=\n## |\Z)", figures, read(t, "kit_case.md"), flags=re.S)
    t.write("kit_case.md", kit)
    send = t.turn()["next"]["send"]
    assert "<!-- notes: Figures, case -->" in dict(cme.final_pieces(t.path))[POINTS]
    assert "a figure that belongs to a step goes with it" in send


def test_with_one_point_or_none_there_is_no_order_to_settle(t):
    out = drafted(t, fill)
    assert "settle the points" not in out["next"]["send"]
    # nothing marked down: the differential and what follows it is the second piece all the same
    assert [n for n, _ in written(t)] == [STEPS, POINTS, CLOSING]


def test_every_mark_and_cause_of_the_case_is_in_before_the_first_piece_is_drafted(t):
    to_marking(t)
    form = missed(t.read_json("round.json"))
    item(form, "case")["rubric"][0]["cause"] = None
    t.write("round.json", form)
    out = t.turn()
    assert out["phase"] == "marking" and "the `cause` of case.1" in out["next"]["fix"][0]
    item(form, "case")["rubric"][0]["cause"] = "knowledge:missing"
    item(form, "case")["rubric"][-1]["mark"] = None
    t.write("round.json", form)
    out = t.turn()
    assert out["phase"] == "marking" and "case: 1 rubric element" in out["next"]["fix"][0]
    assert not os.path.exists(t.p("draft.md"))
    r = t.turn("--sent", "--piece", input="**Case**\n\nToo early.", ok=False)
    assert r.returncode == 2 and not os.path.exists(t.p("feedback.md"))


def test_a_rule_a_piece_before_explains_is_marked_as_said_in_the_pieces_after(tmp_path):
    """The `repeat` lines are written over the whole message: the closing parts' note is flagged by
    what the points of the piece before it hold."""
    from test_claims_partial import prepared_claims_first
    from test_forms import answered
    from test_forms import form as form_of
    from test_prepared_feedback import KIT_CASE, KIT_QUESTIONS
    from test_under_the_hood import NOTE, hood
    from test_work_folder import Round

    w = Round(tmp_path).setup(config={"claims_first": True})
    answered(w, "questions", "case", "final")
    w.write("kit_questions.md", KIT_QUESTIONS)
    block = "<!-- block: case.%d teach -->\nA made-up fact number %d [c%d].\n<!-- /block -->\n"
    teach = "".join(block % (n, n, n) for n in (1, 2, 3))
    note = NOTE.replace("covers the organism (verify).", "covers the organism [c2] (verify).")
    kit = KIT_CASE.replace("## Briefing\n", "## Briefing\n" + teach) + hood("case", note)
    w.write("kit_case.md", kit)
    prepared_claims_first(w)
    f = fill(form_of(w))
    item(f, "case")["rubric"][1].update(mark="missed", cause="knowledge:missing")
    w.write("round.json", f)
    w.run("draft", "--work", w.path, "--part", "case")
    pieces = dict(cme.final_pieces(w.path))
    assert "already stated in case.2 teach (" in pieces[CLOSING]
    assert "<!-- block: case.2 teach -->" in pieces[POINTS]


# ---------------------------------------------------------------- the pieces, one after the other


def test_the_pieces_are_sent_one_by_one_and_the_save_waits_for_the_last(t):
    drafted(t)
    pieces = written(t)
    first = t.turn("--sent", "--piece", "--at", at("08:32"), input=pieces[0][1])
    assert first["phase"] == "feedback" and first["filed"] == "sent:feedback"
    assert first["next"]["then"] == PIECE and first["next"]["send"].startswith(POINTS)
    assert "mark" not in first["next"] and "reflection prompt" not in first["next"]["send"]
    second = t.turn("--sent", "--piece", "--at", at("08:34"), input=pieces[1][1])
    assert second["phase"] == "feedback" and second["next"]["then"] == "turn --sent"
    assert second["next"]["send"].startswith(CLOSING)
    assert "ends with the reflection prompt" in second["next"]["send"]
    # neither `turn`, the save itself nor a reflection ends the round before the last piece
    assert t.turn()["phase"] == "feedback"
    r = t.run("save", "--work", t.path, ok=False)
    assert r.returncode == 2 and "still going out in pieces" in r.stdout
    r = t.turn("--label", "reflection", input=REFLECTION, ok=False)
    assert r.returncode == 2 and CLOSING in r.stdout
    assert not os.path.exists(t.p("publish", "data", "state.json"))
    last = t.turn("--sent", "--at", at("08:36"), input=pieces[2][1])
    assert last["phase"] == "saving" and last["next"]["mark"]["form"] == t.p("round.json")
    assert "fix" not in last["next"]
    s = stamp(t)
    assert (s["at"], s["complete_at"], s["pieces"]) == (at("08:32"), at("08:36"), 3)
    assert "open" not in s and s["words"] == len(read(t, "feedback.md").split())


def untimed(doc):
    return {
        k: v for k, v in doc.items() if k not in ("timing", "started_at", "ended_at", "minutes")
    }


@pytest.mark.parametrize("shape", ["questions_unfolding", "questions_one_step", "case_only"])
def test_the_log_of_a_round_sent_in_pieces_is_that_of_the_round_sent_whole(tmp_path, shape):
    docs = []
    for way in ("whole", "pieces"):
        (tmp_path / way).mkdir()
        t = learner(tmp_path / way, shape)
        drafted(t)
        pieces = [text for _, text in written(t)]
        if way == "whole":
            assert t.turn("--sent", "--at", at("08:36"), input="\n\n".join(pieces))["phase"] == (
                "saving"
            )
        else:
            for text in pieces[:-1]:
                t.turn("--sent", "--piece", "--at", at("08:33"), input=text)
            t.turn("--sent", "--at", at("08:36"), input=pieces[-1])
        docs.append(to_close(t) + (read(t, "feedback.md").strip(),))
    whole, cut = docs
    assert whole[2] == cut[2] and whole[2] in cut[0]["transcript"]
    assert whole[0]["prepared_feedback"]["as_prepared"]  # the drafts' blocks are known in both
    assert untimed(whole[0]) == untimed(cut[0])
    usage = ("timing", "usage", "ended_at", "started_at", "minutes")
    assert {k: v for k, v in whole[1].items() if k not in usage} == {
        k: v for k, v in cut[1].items() if k not in usage
    }
    assert "delivering" in cut[1]["timing"]


def test_the_clock_gives_the_first_words_and_the_completion(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    drafted(t)  # answered 08:30, drafted 08:31
    pieces = [text for _, text in written(t)]
    t.turn("--sent", "--piece", "--at", at("08:32"), input=pieces[0])
    t.turn("--label", "notes", "--at", at("08:33"), input="Thanks, reading.")  # between two pieces
    t.turn("--sent", "--piece", "--at", at("08:34"), input=pieces[1])
    t.turn("--sent", "--at", at("08:36"), input=pieces[2])
    timing = to_close(t)[1]["timing"]
    assert timing["feedback"] == {
        "first_words": 2.0,
        "complete": 6.0,
        "words": len(read(t, "feedback.md").split()),
        "marking_seconds": 60,
        "composing_seconds": 60,
        "writing_seconds": 300,
    }
    assert timing["waits"]["feedback"] == {"minutes": 2.0}  # the wait ends at the first piece
    assert timing["delivering"] == 4.0 and timing["reading"] >= 9.0  # 08:36 to the reflection
    out = t.run_json("stats", "--work", t.path)["timing"]["feedback"]
    assert out["median_first_words"] == 2.0 and out["median_complete"] == 6.0


ROUND = [
    {"what": "start", "at": at("08:00")},
    {"what": "sent:questions", "at": at("08:00")},
    {"what": "answer:questions", "at": at("08:09")},
    {"what": "sent:questions_feedback", "at": at("08:11"), "complete_at": at("08:14"), "words": 0},
    {"what": "answer:final", "at": at("08:28")},
    {"what": "sent:feedback", "at": at("08:29"), "complete_at": at("08:31"), "words": 900},
    {"what": "close", "at": at("08:40")},
]


def test_both_messages_in_pieces_are_delivered_apart_and_added_up():
    t = cme.round_timing(ROUND)["timing"]
    assert t["delivering"] == 5.0 and t["waiting"] == 3.0
    assert t["answering"] == 23.0 and t["reading"] == 9.0  # 08:31 to 08:40
    assert t["questions_feedback"]["complete"] == 5.0 and t["feedback"]["first_words"] == 1.0
    # one of them whole: the other's pieces stay its own
    s = copy.deepcopy(ROUND)
    del s[3]["complete_at"]
    t = cme.round_timing(s)["timing"]
    assert t["delivering"] == 2.0 and t["questions_feedback"]["whole"] is True


# ---------------------------------------------------------------- a chat that stops between two pieces


def test_a_piece_drafted_and_not_sent_is_named_on_every_later_call(t):
    fresh = drafted(t)
    assert "fix" not in fresh["next"]  # the call that wrote the draft asks for the first
    again = t.turn()["next"]
    assert "not sent yet: %s, %s, %s," % (STEPS, POINTS, CLOSING) in again["fix"][0]
    assert t.p("draft.md") in again["fix"][0] and again["then"] == PIECE
    t.turn("--sent", "--piece", input=written(t)[0][1])
    # the chat stops here; another goes on from the same work folder
    for out in (
        t.turn(),
        t.turn("--label", "notes", input="Are you there?"),
        t.turn("--label", "set-score", input="Record Q1 as 4."),
        t.turn("--label", "topic-stop", input="I know Q2, stop bringing it back."),
        t.turn("--label", "card-request", input="Make a card of that."),
    ):
        line = out["next"]["fix"][-1]
        assert "not sent yet: %s, %s," % (POINTS, CLOSING) in line and STEPS not in line
        assert t.p("feedback.md") in line and out["phase"] == "feedback"
        assert out["next"]["then"] == PIECE
    nxt = t.turn()["next"]
    assert nxt["send"].startswith(POINTS) and nxt["draft"] == t.p("draft.md")
    t.turn("--sent", "--piece", input=written(t)[1][1])
    nxt = t.turn()["next"]
    assert "not sent yet: %s," % CLOSING in nxt["fix"][0] and nxt["then"] == "turn --sent"


def test_a_dispute_between_two_pieces_is_answered_first_and_the_next_piece_is_named(t):
    drafted(t)
    pieces = written(t)
    t.turn("--sent", "--piece", input=pieces[0][1])
    out = t.turn("--label", "dispute", input="I did say the first step.")
    assert out["next"]["then"] == "turn --sent" and POINTS in out["next"]["fix"][-1]
    r = t.turn("--sent", "--piece", input=pieces[1][1], ok=False)  # the reply comes first
    assert r.returncode == 2 and pieces[1][1] not in read(t, "feedback.md")
    out = t.turn("--sent", input="You did: corrected.")
    assert out["filed"] == "sent:dispute" and out["next"]["then"] == PIECE
    assert "not sent yet: %s, %s," % (POINTS, CLOSING) in out["next"]["fix"][-1]
    assert "corrected" not in read(t, "feedback.md")
    # the marks the reply changed reach the pieces still to come
    form = t.read_json("round.json")
    item(form, "case")["rubric"][0].update(mark="hit", quote="the first step", cause=None)
    t.write("round.json", form)
    assert t.turn()["next"]["send"].startswith(POINTS)
    assert "case.1 missed" not in dict(cme.final_pieces(t.path))[POINTS]


def test_a_piece_given_again_is_filed_once_and_moves_nothing_on(t):
    drafted(t)
    pieces = written(t)
    first = t.turn("--sent", "--piece", input=pieces[0][1])
    assert t.turn("--sent", "--piece", input=pieces[0][1] + "\n")["next"] == first["next"]
    t.turn("--sent", "--piece", input=pieces[1][1])
    again = t.turn("--sent", "--piece", input=pieces[1][1])
    assert again["phase"] == "feedback" and again["next"]["send"].startswith(CLOSING)
    assert stamp(t)["pieces"] == 2 and read(t, "feedback.md").count(pieces[1][1]) == 1


@pytest.mark.parametrize("n", [0, 1, 2])
@pytest.mark.parametrize("name", ["feedback.md", "times.json"])
def test_a_piece_whose_filing_was_cut_short_is_filed_whole_when_given_again(t, name, n):
    from test_feedback_wait import cut_short

    drafted(t)
    pieces = [text for _, text in written(t)]
    how = [("--sent", "--piece")] * 2 + [("--sent",)]
    for i in range(n):
        t.turn(*how[i], input=pieces[i])
    cut_short(t, name, *how[n], text=pieces[n])
    out = t.turn()  # half a filing never moves the round on
    assert out["phase"] == "feedback" and out["next"]["send"] and "not sent yet" in str(out["next"])
    for i in range(n, 3):
        out = t.turn(*how[i], input=pieces[i])
    assert out["phase"] == "saving" and stamp(t)["pieces"] == 3
    assert read(t, "feedback.md") == "\n\n".join(pieces) + "\n"


# ---------------------------------------------------------------- one message, and pieces sent together


def test_a_session_that_cannot_send_mid_turn_sends_one_message_as_before(t):
    out = drafted(t)
    assert "Where you cannot send mid-turn, all of it in one message" in out["next"]["send"]
    text = "\n\n".join(p for _, p in written(t))
    out = t.turn("--sent", "--at", at("08:36"), input=text)
    assert out["phase"] == "saving" and "fix" not in out["next"]
    assert read(t, "feedback.md") == text  # not a character added
    s = stamp(t)
    assert s["at"] == at("08:36") and not {"pieces", "names", "complete_at"} & set(s)
    feedback = to_close(t)[1]["timing"]["feedback"]
    assert feedback["whole"] is True and "first_words" not in feedback


def test_a_whole_message_given_with_piece_is_the_whole_message(t):
    drafted(t)
    out = t.turn("--sent", "--piece", input="\n\n".join(p for _, p in written(t)))
    assert out["phase"] == "saving" and "fix" not in out["next"] and "pieces" not in stamp(t)


def test_what_is_left_can_go_out_in_one_message(t):
    drafted(t)
    pieces = [text for _, text in written(t)]
    t.turn("--sent", "--piece", input=pieces[0])
    out = t.turn("--sent", input="\n\n".join(pieces[1:]))
    assert out["phase"] == "saving" and "fix" not in out["next"]
    assert read(t, "feedback.md") == "\n\n".join(pieces) + "\n" and stamp(t)["pieces"] == 2


def test_two_pieces_in_one_message_are_both_out(t):
    drafted(t)
    pieces = [text for _, text in written(t)]
    out = t.turn("--sent", "--piece", input="\n\n".join(pieces[:2]))
    assert out["phase"] == "feedback" and out["next"]["send"].startswith(CLOSING)


@pytest.mark.parametrize("before", [0, 1])
def test_a_last_message_without_a_piece_drafted_names_it(t, before):
    """`turn --sent` says that it was the last: what the text does not show is named, not lost."""
    drafted(t)
    pieces = [text for _, text in written(t)]
    for text in pieces[:before]:
        t.turn("--sent", "--piece", input=text)
    out = t.turn("--sent", input="\n\n".join([] if before else [pieces[0]]) + "\n\n" + pieces[2])
    assert out["phase"] == "saving"
    assert out["next"]["fix"][0].startswith("not seen in what was sent: %s (" % POINTS)


def test_the_first_piece_given_without_piece_names_the_two_that_are_missing(t):
    drafted(t)
    out = t.turn("--sent", input=written(t)[0][1])
    assert "not seen in what was sent: %s and %s (" % (POINTS, CLOSING) in out["next"]["fix"][0]


def test_a_piece_line_left_in_the_text_is_named_at_the_save(t):
    drafted(t)
    text = "\n\n".join("<!-- piece: %s -->\n%s" % p for p in written(t))
    t.turn("--sent", input=text)
    saved = t.turn()
    assert any("still holds the draft's comment lines" in f for f in saved["next"]["fix"])


def test_the_same_sentence_in_two_pieces_is_named_at_the_save_as_in_one_message(t):
    drafted(t)
    rules = [
        "Give the made-up agent within four hours of the first dose of the other one.",
        "Stop the second made-up agent once the count has fallen under half of the first.",
        "Ask for the made-up test again after three days and not before the fourth dose.",
    ]
    pieces = [text for _, text in written(t)]
    pieces[1] += "\n\n" + " ".join(rules)
    closing = "**Remember**\n\n" + " ".join(rules) + "\n\n" + pieces[2]
    t.turn("--sent", "--piece", input=pieces[0])
    t.turn("--sent", "--piece", input=pieces[1])
    t.turn("--sent", input=closing)
    assert "says the same thing in more than one part" in json.dumps(t.turn()["next"]["fix"])


def test_the_reflection_prompt_stands_in_the_last_piece_alone(t):
    drafted(t)
    text = read(t, "draft.md")
    assert text.count("the reflection prompt]") == 1
    assert "the reflection prompt]" in dict(cme.final_pieces(t.path))[CLOSING]


# ---------------------------------------------------------------- from the app's copies (ADR 0047)


@pytest.mark.parametrize("n", [1, 2, 3])
def test_pieces_sent_and_never_filed_are_filed_from_their_copies_each_as_its_own(t, chatting, n):
    """The chat ended before the filing: two pieces were once joined and taken for the whole."""
    drafted(t)
    pieces = [text for _, text in written(t)]
    for i, text in enumerate(pieces[:n]):
        chatting.sent(text, "08:3%d" % (2 + i))
    chatting.stop("08:36")
    out = t.turn()
    assert "never filed" in out["next"]["fix"][0]
    assert read(t, "feedback.md") == "\n\n".join(pieces[:n]) + "\n"
    s = stamp(t)
    assert s["pieces"] == n and s["at"].startswith("2026-11-01T08:32:")
    if n == 3:
        assert out["phase"] == "saving" and s["complete_at"].startswith("2026-11-01T08:34:")
        return
    assert out["phase"] == "feedback" and s["open"] is True
    assert out["next"]["send"].startswith([STEPS, POINTS, CLOSING][n])
    assert "not sent yet: %s," % (", ".join([POINTS, CLOSING][n - 1 :])) in out["next"]["fix"][-1]


def test_a_whole_feedback_sent_and_never_filed_is_filed_as_one_message(t, chatting):
    drafted(t)
    text = "\n\n".join(p for _, p in written(t))
    chatting.stop("08:34", text)
    out = t.turn()
    assert out["phase"] == "saving" and read(t, "feedback.md") == text
    assert "pieces" not in stamp(t)


def test_each_piece_is_filed_from_its_copy_the_last_known_by_its_prompt(t, chatting):
    """The closing parts are written live: only the reflection prompt tells what they are."""
    drafted(t)
    pieces = [text for _, text in written(t)]
    chatting.sent(pieces[0], "08:32")
    out = t.turn("--sent", "--piece", input=pieces[0])  # typed once: the copies are trusted
    assert out["next"]["then"] == PIECE + " --as-sent" and "sent" in copies(t)["same"]
    chatting.sent(pieces[1], "08:34")
    out = t.turn("--sent", "--piece", "--as-sent")
    assert out["next"]["then"] == "turn --sent --as-sent"
    live = "Remember: one made-up rule for each of the points.\n\n" + PROMPT
    chatting.sent(live, "08:36")
    out = t.turn("--sent", "--as-sent")
    assert out["phase"] == "saving" and copies(t)["as_sent"] == 2
    assert read(t, "feedback.md") == "\n\n".join(pieces[:2] + [live]) + "\n"
