"""The start of a round: the first question goes out alone, the rest straight after, and how long the
learner waited for it is kept with the round (owner, round S0053: 40 to 45 seconds to a prepared
round's first words, of which about 25 went on typing four questions into one message)."""

import json
import os

import pytest

import examples
from conftest import Work
from examples import cme
from test_first_message import prepare_next, write_store
from test_forms import fill
from test_turn import (  # noqa: F401 (t: the fixture)
    ANSWERS,
    DAY,
    FEEDBACK,
    PRINTED,
    Q_KEYS,
    Turns,
    at,
    t,
)

ONE = "**Question 1**\n\nA first stem.\n\nA. one\nB. two"
TWO = "**Question 2 — focused**\n\nA second stem.\n\nWhat would you do?"
CLOSING = "For Question 1 reply with a letter; for Question 2 answer in a few lines."
TABLE = (
    "| Test | Result | Reference |\n|---|---|---|\n| Haemoglobin | 101 g/L | 120–150 |\n"
    "| Sodium | 139 mmol/L | 135–145 |\n| Potassium | 4.9 mmol/L | 3.5–5.0 |\n"
    "| Creatinine | 238 µmol/L | 45–90 |"
)


def sealed(present):
    """Q_KEYS with `present` as its text to present."""
    head, rest = Q_KEYS.split("<!-- present: questions -->", 1)
    return "%s<!-- present: questions -->\n%s\n%s" % (
        head,
        present,
        rest[rest.index("<!-- /present -->") :],
    )


def presented(t, present):
    t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", sealed(present))
    return t.turn("--at", at("08:01"))["next"]


def test_two_questions_go_out_in_two_messages_and_are_filed_as_one(t):  # noqa: F811
    text = "\n\n".join([ONE, TWO, CLOSING])
    nxt = presented(t, text)
    assert nxt["split"] == "**Question 2 — focused**"
    assert nxt["present"] == text  # whole: what is filed and logged does not change
    assert nxt["present"].count(nxt["split"]) == 1
    assert "two messages" in nxt["send"] and "`split`" in nxt["send"]
    assert nxt["then"] == PRINTED
    out = t.turn("--sent", "--printed", "--at", at("08:02"))
    assert out["next"]["then"] == "wait" and not out["next"].get("fix")


@pytest.mark.parametrize(
    "present",
    [
        ONE,  # one question
        "\n\n".join([ONE, TWO, TWO]),  # the line stands twice: no place to cut at
        "Read both first.\n\n" + ONE + "\n\n" + TWO,  # not opening with the first question
        ONE + "\n\nSee Question 2 below.",  # named inside a line, not a heading
    ],
)
def test_a_text_with_no_clear_place_to_cut_goes_out_whole(t, present):  # noqa: F811
    nxt = presented(t, present)
    assert "split" not in nxt and "two messages" not in nxt["send"]
    assert nxt["present"] == present


def test_a_table_of_blood_results_is_presented_and_checked_as_written(t):  # noqa: F811
    text = "\n\n".join([ONE, TWO.replace("A second stem.", "A second stem.\n\n" + TABLE)])
    nxt = presented(t, text)
    assert TABLE in nxt["present"] and nxt["split"].startswith("**Question 2")
    t.turn("--sent", "--printed", "--at", at("08:02"))
    t.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
    assert t.turn()["phase"] == "marking"


# ---------------------------------------------------------------- how long the start took


@pytest.fixture(scope="module")
def ready(tmp_path_factory):
    """A page store with the next round prepared."""
    st = examples.load_ledger("mid_curriculum")
    docs = {s["id"]: dict(cme.page_session(s)) for s in st["sessions"]}
    root = str(tmp_path_factory.mktemp("opening"))
    write_store(root, st, docs)
    w = Work(root)
    prepare_next(w, st["sessions"][-1]["date"])
    return w


def begin(w, today, *extra):
    r = w.run(
        "--today", today, "turn", "--work", w.path, "--store", w.store(), "--version", "3", *extra
    )
    return json.loads(r.stdout)


def times(w):
    return w.read_json("times.json")


def test_a_prepared_round_keeps_both_waits(ready):
    out = begin(
        ready, DAY + "T09:37", "--utc-offset", "2", "--at", at("07:37").replace("00Z", "40Z")
    )
    assert out["ok"] is True
    doc = times(ready)
    assert doc["opening"]["asked"] == at("07:37")  # 09:37 local, two hours ahead
    doc["opening"]["prepared"] = True
    first = "sent:" + doc["first_block"]
    doc["stamps"] = [e for e in doc["stamps"] if e["what"] == "start"] + [
        {"what": first, "at": at("07:38").replace("00Z", "05Z"), "by": "sent"}
    ]
    assert cme.opening_wait(doc) == {"asked_seconds": 40, "typed_seconds": 25}


def doc(asked=None, prepared=True, sent="08:00:25", by="sent"):
    s = {"what": "sent:questions", "at": "%sT%sZ" % (DAY, sent)}
    return {
        "session": "S0001",
        "first_block": "questions",
        "opening": {"asked": asked, "prepared": prepared},
        "stamps": [{"what": "start", "at": at("08:00")}, dict(s, **({"by": by} if by else {}))],
    }


def test_what_is_not_known_is_left_out():
    assert cme.opening_wait(doc()) == {"typed_seconds": 25}
    assert cme.opening_wait(doc(prepared=False)) is None  # its writing lies in between
    assert cme.opening_wait(doc(by=None)) is None  # printed, not known to be out
    assert cme.opening_wait(doc(sent="08:00:00")) is None  # filed late, at its print time
    assert cme.opening_wait(doc(asked=at("08:05"), prepared=False)) is None  # a clock ahead
    assert cme.opening_wait(doc(asked=at("07:00"), prepared=False)) is None  # a pause, not a wait
    assert cme.opening_wait(doc(asked=at("07:59"), prepared=False)) == {"asked_seconds": 60}
    assert cme.opening_wait({"stamps": []}) is None  # a round begun by an older version


def test_the_waits_stay_out_of_the_rounds_minutes_and_reach_its_timing():
    d = doc(asked=at("07:59"))
    d["stamps"] += [
        {"what": "answer:questions", "at": at("08:10")},
        {"what": "close", "at": at("08:20")},
    ]
    with_it = cme.measured_time(d, "S0001")
    del d["opening"]
    without = cme.measured_time(d, "S0001")
    assert with_it["timing"].pop("opening") == {"asked_seconds": 60, "typed_seconds": 25}
    assert with_it == without


def test_the_time_is_kept_only_with_an_offset_and_the_date_reads_as_before(tmp_path):
    for i, (today, extra, asked) in enumerate(
        [
            (DAY + "T10:37", ("--utc-offset", "0"), at("10:37")),
            (DAY + "T00:10", ("--utc-offset", "2"), "2026-10-31T22:10:00Z"),
            (DAY + "T10:37", (), None),
            (DAY, ("--utc-offset", "0"), None),
        ]
    ):
        os.makedirs(str(tmp_path / str(i)))
        w = Turns(tmp_path / str(i)).setup()
        begin(w, today, *extra)
        assert times(w)["opening"] == {"asked": asked, "prepared": False}
        assert w.read_json("work.json")["started"] == DAY


def test_a_time_that_is_none_is_not_kept_and_stops_no_round(tmp_path):
    w = Turns(tmp_path).setup()
    assert begin(w, DAY + "T25:00", "--utc-offset", "0")["ok"] is True
    assert times(w)["opening"]["asked"] is None


def test_stats_give_the_median_of_the_rounds_that_have_it(t):  # noqa: F811
    st = examples.load_ledger("mid_curriculum")
    base = {"answering": 10.0, "waiting": 2.0, "reading": 1.0, "idle_cut": 0.0}
    for s, opening in zip(
        st["sessions"][-3:],
        [None, {"asked_seconds": 20, "typed_seconds": 25}, {"asked_seconds": 40}],
    ):
        s["minutes"], s["timing"] = 13, dict(base, **({"opening": opening} if opening else {}))
    got = cme.timing_stats(st)["opening"]
    assert got == {"asked_seconds": 30.0, "typed_seconds": 25.0}


def test_the_waits_are_saved_with_the_round(t):  # noqa: F811
    t.turn(
        "--store",
        t.store(),
        "--version",
        "3",
        "--utc-offset",
        "0",
        "--at",
        at("08:00"),
        today=DAY + "T07:59",
    )
    t.write("sealed_questions.md", Q_KEYS)
    printed = t.turn("--at", at("08:01"))["next"]["present"]
    t.turn("--sent", "--at", at("08:02"), input=printed)
    t.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    t.turn("--sent", "--at", at("08:14"), input=FEEDBACK)
    t.turn("--at", at("08:15"))
    saved = t.read_json("publish", "data", "state.json")["sessions"][-1]
    assert saved["timing"]["opening"] == {"asked_seconds": 60}


def test_a_learner_not_yet_set_up_gets_setup_and_no_clock(tmp_path):
    w = Turns(tmp_path).setup()
    st = w.read_ledger()
    st["profile"] = None
    store = tmp_path / "bare"
    store.mkdir()
    (store / "state.json").write_text(json.dumps(st), encoding="utf-8")
    fresh = tmp_path / "work"
    fresh.mkdir()
    r = w.run("--today", DAY + "T10:37", "turn", "--work", str(fresh), "--store", str(store))
    assert "onboarding.md" in r.stdout
    assert "opening" not in (cme.read_times(str(fresh)))
