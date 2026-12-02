"""Card quality checks in testing mode (issue #114): the close asks one more question, "cards from
this round, 1-5", when the round released cards and flashcards are on, and the testing note keeps
the answer with the cards released and the cards flagged wrong on the deck page since the last
close (the deck summary read at the close, #106). The simulation's card checks are in
test_simulation.py."""

import json

from examples import cme
from test_cards import C_CARDS, Q_CARDS, checked, kit_c, kit_q
from test_deck import SUMMARY, URL, close
from test_keys import CASE_KEY, GRADES, Q_KEYS
from test_work_folder import DAY, Round

HEME = "ferritin/iron-deficiency/threshold"
NEURO = "lumbar-puncture/thunderclap-headache/timing"


def flagged(*facts, reason="flagged"):
    return [
        {"fact": f, "topic": "HEME-01", "subtopic": None, "reason": reason, "tags": ["HEME-01"]}
        for f in facts
    ]


def make_round(tmp_path, config=None, version="5", cards=True):
    tmp_path.mkdir(parents=True, exist_ok=True)
    rnd = Round(tmp_path).setup(config=dict({"testing": True}, **(config or {})))
    rnd.start(DAY, *(("--version", version) if version else ()))
    rnd.play_to_feedback(GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    if cards:
        rnd.write("kit_questions.md", kit_q(*Q_CARDS))
        rnd.write("kit_case.md", kit_c(*C_CARDS))
        checked(rnd)
    return rnd


def note(rnd, feedback):
    rnd.run_json(
        "--today", DAY, "testing-note", "--work", rnd.path, "--feedback", json.dumps(feedback)
    )
    return rnd.read_json("publish", "data", "testing", "S0001.json")


def test_the_close_asks_the_cards_question_and_the_note_keeps_it_with_the_flags(tmp_path):
    rnd = make_round(tmp_path)
    rnd.save()
    out = close(rnd, {"url": URL, "summary": dict(SUMMARY, suspended=flagged(HEME, NEURO))})
    assert out["testing_cards"] == {"released": 3, "flagged_since_last": 2, "ask": True}
    assert out["deck"]["flagged_new"] == 2
    fb = {
        "waiting": "fine",
        "items": 4,
        "feedback": 4,
        "cards": 3,
        "cards_note": "one card too long",
    }
    got = note(rnd, fb)
    assert got["feedback"] == fb and got["cards_check"] == {"released": 3, "flagged_since_last": 2}
    # the close run again (after a correction) counts the same flags, not none
    again = close(rnd, {"url": URL, "summary": dict(SUMMARY, suspended=flagged(HEME, NEURO))})
    assert again["testing_cards"]["flagged_since_last"] == 2


def test_flags_are_counted_once_from_the_close_that_first_sees_them():
    led = {}
    assert cme.deck_flagged_since(led, flagged("a/b/c", "d/e/f"), {}, "S0001") == 2
    assert led["flagged"] == {"a/b/c": "S0001", "d/e/f": "S0001"}
    # the next round's close: one flag still there, one new, one whose source changed (not a flag)
    now = flagged("a/b/c", "g/h/i") + flagged("x/y/z", reason="source_changed")
    assert cme.deck_flagged_since(led, now, {}, "S0002") == 1
    assert led["flagged"] == {"a/b/c": "S0001", "g/h/i": "S0002"}
    # a flag settled by its rewrite leaves the list; flagged again later, it counts again
    assert cme.deck_flagged_since(led, flagged("g/h/i"), {}, "S0003") == 0
    assert cme.deck_flagged_since(led, flagged("a/b/c", "g/h/i"), {}, "S0004") == 1
    # a rewrite on its way (sent, not taken in by the deck yet) is the old flag
    assert cme.deck_flagged_since({}, flagged("q/r/s"), {"q/r/s": "S0004"}, "S0005") == 0
    # a ledger from before #114: what was on the list to rewrite was seen by an earlier close
    old = {"rewrite": [{"fact": "a/b/c", "reason": "flagged", "tags": []}]}
    assert cme.deck_flagged_since(old, flagged("a/b/c", "d/e/f"), {}, "S0006") == 1
    assert old["flagged"] == {"a/b/c": cme.EARLIER, "d/e/f": "S0006"}


def test_no_cards_question_without_cards_released(tmp_path):
    rnd = make_round(tmp_path, cards=False)
    rnd.save()
    out = close(rnd, {"url": URL, "summary": SUMMARY})
    assert out["testing_cards"] == {"released": 0, "flagged_since_last": None, "ask": False}
    assert note(rnd, {"items": 4})["cards_check"] == {"released": 0, "flagged_since_last": None}


def test_a_folder_store_has_no_flag_count(tmp_path):
    rnd = make_round(tmp_path, version=None)
    rnd.save()
    out = close(rnd)
    assert out["testing_cards"] == {"released": 3, "flagged_since_last": None, "ask": True}


def test_nothing_with_flashcards_off_or_testing_off(tmp_path):
    rnd = make_round(tmp_path / "off", config={"flashcards": False})
    rnd.save()
    assert "testing_cards" not in close(rnd, {"url": URL, "summary": SUMMARY})
    assert note(rnd, {"items": 4})["cards_check"] is None
    plain = make_round(tmp_path / "plain", config={"testing": False})
    plain.save()
    out = close(plain, {"url": URL, "summary": dict(SUMMARY, suspended=flagged(HEME))})
    assert "testing_cards" not in out and out["deck"]["flagged_new"] == 1
