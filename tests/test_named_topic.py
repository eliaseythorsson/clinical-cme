# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""A round on a topic or sub-topic the learner names (`--topic`, requests.md §3), as the page's
"Quiz me" asks for it; and how often each was tested, in the page file."""

import json

import pytest

from conftest import DEFAULT_BLUEPRINT
from examples import cme
from test_misconceptions import D1, D2, TOPIC, gap, item, ledger, play


def plan(st, day=D2, **opts):
    return cme.plan_round(st, opts, day)


@pytest.mark.parametrize("given, sub", [("RENAL-02", None), ("renal-02B", "RENAL-02b")])
def test_the_round_is_one_item_on_what_was_named(given, sub):
    st = ledger()
    got = plan(st, topic=given, focused=2, mcqs=1)
    (it,) = got["items"]
    assert (it["slot"], it["topic"]) == ("focused", TOPIC) and "asked_subtopic" not in it
    assert it["subtopic"]["id"] == (sub or "RENAL-02a")
    assert "decision_point" not in it and "share" not in it
    assert plan(st, topic=given, case=True)["counts"] == {"mcqs": 0, "focused": 0, "case": 1}
    only = plan(st, topic=given, mcqs=2, focused=0, no_case=True)
    assert only["counts"] == {"mcqs": 1, "focused": 0, "case": 0}


def test_it_is_given_though_the_topic_rests_and_its_gap_goes_with_its_own_sub_topic():
    st = ledger()
    play(st, D1, [item(subtopic="RENAL-02a")], [gap()])
    day = cme.parse_date("2026-10-02")  # the day after: any other round would let it rest
    (it,) = plan(st, day, topic="RENAL-02b")["items"]
    assert it["subtopic"]["id"] == "RENAL-02b" and "retest_gap" not in it
    (it,) = plan(st, day, topic="RENAL-02a")["items"]
    assert it["retest_gap"]["id"] == st["gaps"][0]["id"] and it["subtopic"]["why"] == "gap"


def test_an_unknown_name_is_refused_and_a_prepared_round_does_not_fit():
    for bad in ("RENAL-99", "sodium"):
        with pytest.raises(cme.CmeError):
            plan(ledger(), topic=bad)
    assert cme.plan_options_given({"topic": "RENAL-02"})


def test_turn_starts_it_and_says_nothing_of_it(work):
    work.run_json("init", "--work", work.path, "--blueprint", DEFAULT_BLUEPRINT)
    work.run("publish", "--work", work.path, "--to", work.store())
    work.forget_job()
    argv = ["turn", "--work", work.path, "--store", work.store(), "--topic", "RENAL-02b"]
    out = work.run_json("--today", "2026-11-02", *argv)
    (it,) = work.read_json("plan.json")["items"]
    assert it["subtopic"]["id"] == "RENAL-02b" and "RENAL" not in json.dumps(out["next"])


def test_the_page_says_how_many_rounds_tested_a_topic_and_a_sub_topic():
    st = ledger()
    play(st, D1, [item("Q1", subtopic="RENAL-02a"), item("Q2", subtopic="RENAL-02a")])
    play(st, D2, [item("Q1", subtopic="RENAL-02b")])
    (t,) = cme.page_doc(st)["topics"]
    assert t["times"] == 2
    assert [(s["id"], s["times"]) for s in t["subtopics"]] == [("RENAL-02a", 1), ("RENAL-02b", 1)]
    st["topics"][TOPIC].pop("attempts")
    assert cme.page_doc(st)["topics"][0]["times"] is None


def test_a_sub_topic_of_a_retired_topic_is_refused_and_the_reason_tells_tested_from_new():
    st = ledger()
    assert plan(st, topic=TOPIC)["items"][0]["reason_code"] == "new"
    play(st, D1, [item()])
    assert plan(st, topic=TOPIC)["items"][0]["reason_code"] == "repeat"
    area = next(v for v in st["blueprint"].values() if TOPIC in v["topics"])
    area["topics"][TOPIC] += " (retired)"
    for given in (TOPIC, "RENAL-02b"):
        with pytest.raises(cme.CmeError):
            plan(st, topic=given)
