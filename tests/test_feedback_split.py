"""Issue #706 (#553 step 1, the rest): each feedback message's wait split in two. `draft` stamps
when it ran (`draft:questions_feedback`, `draft:feedback`), so the round's timing gives, per
feedback message, the seconds from the answers to the draft (marking), from the draft to the first
words (composing) and to the whole message (writing), its words, and the minutes to its first
words and to its completion: the final feedback's too, which was only inside `waiting`. The
session document's `prepared_feedback` gives each block's share of words as sent."""

import copy
import os

from examples import cme
from test_feedback_wait import stamps as stamps_of
from test_feedback_wait import to_questions_feedback
from test_turn import at as turn_at
from test_turn_case import learner

DAY = "2026-11-26"


def at(hhmm, ss="00"):
    return "%sT%s:%sZ" % (DAY, hhmm, ss)


ROUND = [
    {"what": "start", "at": at("08:00")},
    {"what": "sent:questions", "at": at("08:00")},
    {"what": "answer:questions", "at": at("08:09")},
    {"what": "draft:questions_feedback", "at": at("08:09", "40")},
    {"what": "sent:questions_feedback", "at": at("08:11"), "words": 600},
    {"what": "answer:case", "at": at("08:21")},
    {"what": "sent:stage2", "at": at("08:22")},
    {"what": "answer:final", "at": at("08:28")},
    {"what": "draft:feedback", "at": at("08:29", "30")},
    {"what": "sent:feedback", "at": at("08:31"), "words": 900},
    {"what": "save", "at": at("08:32")},
    {"what": "close", "at": at("08:40")},
]


def test_each_feedback_message_has_its_marking_and_writing_seconds_words_and_wait():
    t = cme.round_timing(ROUND)["timing"]
    # each sent whole: its stamp says when it was complete, not when its first words went
    assert t["questions_feedback"] == {
        "whole": True,
        "complete": 2.0,
        "marking_seconds": 40,
        "writing_seconds": 80,
        "words": 600,
    }
    # the final feedback's own wait, from the last answer (08:28), no longer only in `waiting`
    assert t["feedback"] == {
        "whole": True,
        "complete": 3.0,
        "marking_seconds": 90,
        "writing_seconds": 90,
        "words": 900,
    }
    # the parts of the round are as they were: the draft stamps are steps that change no mode
    plain = [e for e in ROUND if not e["what"].startswith("draft:")]
    keep = ("answering", "waiting", "reading", "idle_cut")
    assert {k: t[k] for k in keep} == {k: cme.round_timing(plain)["timing"][k] for k in keep}
    assert cme.round_timing(plain)["minutes"] == cme.round_timing(ROUND)["minutes"]


def test_in_pieces_composing_ends_at_the_first_piece_and_writing_at_the_last():
    s = copy.deepcopy(ROUND)
    s[4].update(complete_at=at("08:15"), pieces=3)
    q = cme.round_timing(s)["timing"]["questions_feedback"]
    assert q["first_words"] == 2.0 and q["complete"] == 6.0 and "whole" not in q
    assert q["marking_seconds"] == 40
    assert q["composing_seconds"] == 80 and q["writing_seconds"] == 320


def test_without_a_draft_stamp_or_with_one_out_of_place_there_is_no_split():
    older = [e for e in ROUND if not e["what"].startswith("draft:")]
    t = cme.round_timing(older)["timing"]
    assert t["questions_feedback"] == {"whole": True, "complete": 2.0, "words": 600}
    assert t["feedback"] == {"whole": True, "complete": 3.0, "words": 900}
    for when in (at("08:27"), at("08:32")):  # before the answers, or after the message went out
        s = copy.deepcopy(ROUND)
        s[8]["at"] = when
        assert "marking_seconds" not in cme.round_timing(s)["timing"]["feedback"]
    # a draft run again keeps its first time: the first one in place counts
    again = ROUND + [{"what": "draft:feedback", "at": at("08:30")}]
    assert cme.round_timing(again)["timing"]["feedback"]["marking_seconds"] == 90


def test_pieces_never_finished_give_no_writing_seconds_and_no_words():
    s = copy.deepcopy(ROUND)
    s[4].update(open=True, pieces=1)
    q = cme.round_timing(s)["timing"]["questions_feedback"]
    assert q == {"first_words": 2.0, "marking_seconds": 40, "composing_seconds": 80}


def test_the_final_feedback_waits_only_on_an_answer_since_the_message_before_it():
    s = [e for e in ROUND if e["what"] != "answer:final"]
    assert "feedback" not in cme.round_timing(s)["timing"]
    # without its own stamp (the save stands in for it) the final feedback has no wait of its own
    s = [e for e in ROUND if e["what"] != "sent:feedback"]
    assert "feedback" not in cme.round_timing(s)["timing"]
    # a round of short questions only: its one feedback is the final one
    only = [
        {"what": "start", "at": at("08:00")},
        {"what": "sent:questions", "at": at("08:00")},
        {"what": "answer:questions", "at": at("08:09")},
        {"what": "answer:notes", "at": at("08:10")},  # a note is not what the feedback waits on
        {"what": "draft:feedback", "at": at("08:10")},
        {"what": "sent:feedback", "at": at("08:12")},
        {"what": "close", "at": at("08:20")},
    ]
    t = cme.round_timing(only)["timing"]
    assert "questions_feedback" not in t
    assert t["feedback"] == {
        "whole": True,
        "complete": 3.0,
        "marking_seconds": 60,
        "writing_seconds": 120,
    }


def test_the_ledger_keeps_the_final_feedbacks_wait_and_stats_gives_its_medians(work):
    from conftest import REFLECTION
    from conftest import ROUND as RND

    work.init(today="2026-11-01")
    st = work.read_ledger()
    cme.record_round(
        st, dict(copy.deepcopy(RND), stamps=ROUND, reflection=REFLECTION), cme.parse_date(DAY)
    )
    s = st["sessions"][-1]
    assert s["timing"]["feedback"]["marking_seconds"] == 90
    out = cme.timing_stats(st)
    # whole messages: their completion, and no first words to hold against a target
    assert out["feedback"] == {
        "median_first_words": None,
        "median_complete": 3.0,
        "rounds_first_words": 0,
        "rounds_complete": 1,
    }
    assert out["questions_feedback"]["rounds_complete"] == 1


def test_draft_stamps_the_message_it_drafts_once_and_turn_gives_it_the_time(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    to_questions_feedback(t)  # `turn --at 08:11` ran `draft --part questions`
    s = stamps_of(t)
    assert s["draft:questions_feedback"]["at"] == turn_at("08:11")
    assert t.turn("--at", turn_at("08:12"))["phase"] == "questions_feedback"  # drafted again
    assert stamps_of(t)["draft:questions_feedback"]["at"] == turn_at("08:11")
    assert [e["what"] for e in t.read_json("times.json")["stamps"]].count(
        "draft:questions_feedback"
    ) == 1
    case = t.turn("--at", turn_at("08:12"))["next"]["present"]
    t.turn(
        "--sent", "--at", turn_at("08:13"), input="Q1 — correct.\n\nThe case follows.\n\n" + case
    )
    q = cme.round_timing(t.read_json("times.json")["stamps"])["timing"]["questions_feedback"]
    assert q["marking_seconds"] == 60 and q["writing_seconds"] == 120
    assert q["whole"] is True and "first_words" not in q and "composing_seconds" not in q
    with open(t.p("feedback_questions.md"), encoding="utf-8") as fh:
        log = fh.read()
    # the words are the feedback's alone: the case that went out with it is not filed or counted
    assert q["words"] == len(log.split()) == 6 and case.splitlines()[0] not in log


def test_a_round_ended_early_stamps_its_final_draft_at_the_turns_time(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    to_questions_feedback(t)  # the questions' draft is written: ending now drafts the final one
    t.turn("--label", "end-round", "--at", turn_at("08:12"), input="Sorry, I have to stop here.")
    assert stamps_of(t)["draft:feedback"]["at"] == turn_at("08:12")


def test_draft_refuses_a_bad_time_before_it_writes_anything(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    to_questions_feedback(t)
    path = t.p("draft_questions.md")
    os.utime(path, (1, 1))
    out = t.run("draft", "--work", t.path, "--part", "questions", "--at", "soon", ok=False)
    assert out.returncode != 0
    assert os.path.getmtime(path) == 1  # refused before the draft was written again
    assert stamps_of(t)["draft:questions_feedback"]["at"] == turn_at("08:11")


# ---- each prepared block's share of words as sent


def test_block_share_is_the_share_of_its_three_word_runs_in_the_message():
    sent = cme.shingles("one two three four five six seven eight nine ten")
    assert cme.block_share("one two three four five six seven eight nine ten", sent) == 1.0
    assert cme.block_share("nothing of this was sent at all, not a word", sent) == 0.0
    half = cme.block_share("one two three four five six other words entirely here now", sent)
    assert 0.2 <= half < 0.9 and cme.block_use("one two three four five six other", sent) in (
        "changed",
        "as_prepared",
    )
    assert cme.block_share("", sent) == 1.0  # nothing to compare: as prepared, as before


def test_prepared_feedback_gives_each_blocks_share_as_a_number(tmp_path):
    block = "<!-- block: %s -->\n%s\n<!-- /block -->\n"
    kept = "The model answer is made-up text for a test of the share."
    draft = block % ("Q2 model", kept) + block % ("Q2.1 missed", "Nothing like it went out today.")
    (tmp_path / "draft.md").write_text(draft, encoding="utf-8")
    (tmp_path / "feedback.md").write_text(kept + "\n", encoding="utf-8")
    out = cme.prepared_feedback(str(tmp_path), [])
    assert out["shares"] == {"Q2 model": 1.0, "Q2.1 missed": 0.0}
    assert out["as_prepared"] == ["Q2 model"] and out["discarded"] == ["Q2.1 missed"]
