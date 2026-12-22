# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Edges of the ledger found in the step-by-step review: a round applied again leaves alone what a
later round or the learner settled since; the first plan after a progress review still knows the
rounds before it; retired topics are neither a backlog nor a theme."""

import copy
import datetime as dt
import json
import os
import shutil

import pytest

from conftest import BLUEPRINT
from examples import cme
from test_store import DAY, PageDevice, pages  # noqa: F401 (pages is a fixture)

with open(BLUEPRINT, encoding="utf-8") as fh:
    BP = json.load(fh)
DAY1 = dt.date(2026, 1, 5)


def day(n):
    return DAY1 + dt.timedelta(days=n)


def ledger():
    st = cme.new_state(DAY1)
    st["blueprint"] = copy.deepcopy(BP)
    return st


def item(topic, mastery, **more):
    return dict(
        {
            "type": "focused",
            "topic": topic,
            "mastery": mastery,
            "aspect": "management",
            "stem_summary": "x",
            "coding": {"art": {}, "errors": []},
        },
        **more,
    )


def play(st, when, items, reflection=None, **more):
    """Record a round and close it."""
    rnd = dict({"items": items, "title": "t", "summary": "s", "tags": ["a"]}, **more)
    out = cme.record_round(st, rnd, when)
    cme.reflect_round(st, reflection or {}, when)
    return out["session_id"]


def gaps_on(st, topic):
    return [g for g in st["gaps"] if g["topic"] == topic]


def reviewed(st):
    """The ledger as a progress review leaves its rounds."""
    st["previous"], st["sessions"] = [cme.to_previous(s) for s in st["sessions"]], []
    return st


# ---- a round applied again


def test_a_stop_is_not_applied_again_over_a_later_round_on_its_topic():
    """The stop is kept on the round that wrote a gap on the topic without testing it. A later
    round tests the topic and misses it: changing a score of the earlier round leaves that alone."""
    st = ledger()
    first = play(st, day(0), [item("CARD-03", 5)])
    gap = {"topic": "CARD-03", "gap": "transfer", "source": "transfer"}
    second = play(st, day(5), [item("CARD-01", 4)], gaps=[gap])
    cme.amend_round(st, first, [], [], cme.iso(day(6)), day(6), [{"topic": "CARD-03"}])
    assert st["sessions"][1]["stops"] and st["topics"]["CARD-03"]["stopped"]
    play(st, day(60), [item("CARD-03", 1, confidence="sure")])
    before, counted = copy.deepcopy(st), copy.deepcopy(st["agg"]["overrides"])
    assert gaps_on(st, "CARD-03")
    score = [{"topic": "CARD-01", "score": 5}]
    cme.amend_round(st, second, score, [], cme.iso(day(61)), day(61))
    assert st["topics"]["CARD-03"] == before["topics"]["CARD-03"]
    assert gaps_on(st, "CARD-03") == gaps_on(before, "CARD-03")
    for k in ("stops", "learner_closed_gaps"):  # the record of what was said stays
        assert st["sessions"][1][k] == before["sessions"][1][k]
    assert st["agg"]["overrides"] == dict(counted, scores=counted["scores"] + 1)


def test_a_gap_the_learner_closed_stays_closed_when_its_topic_had_one_before():
    st = ledger()
    gap = {"topic": "CARD-03", "gap": "g", "source": "graded"}
    play(st, day(0), [item("CARD-01", 4)], {"learner_closed_gaps": ["CARD-03"]}, gaps=[gap])
    sid = play(st, day(30), [item("GI-01", 3)], {"learner_closed_gaps": ["CARD-03"]}, gaps=[gap])
    assert not gaps_on(st, "CARD-03")
    closed = copy.deepcopy(st["sessions"][-1]["learner_closed_gaps"])
    cme.amend_round(st, sid, [{"topic": "GI-01", "score": 4}], [], cme.iso(day(31)), day(31))
    assert not gaps_on(st, "CARD-03")
    assert st["sessions"][-1]["learner_closed_gaps"] == closed
    assert [r["id"] for r in st["resolved"]] == ["G0001", "G0002"]


@pytest.mark.parametrize("said", ["learner_scores", "learner_stops"])
@pytest.mark.parametrize("ref", ["G0001", "CARD-01"])
def test_a_score_and_the_gap_it_undoes_can_be_said_together(said, ref):
    """ "Give me a 5 and close that gap": with the score the round opens no gap at all."""
    st = ledger()
    rnd = {"items": [item("CARD-01", 1, confidence="sure")], "title": "t", "summary": "s"}
    cme.record_round(st, dict(rnd, tags=["a"]), DAY1)
    assert gaps_on(st, "CARD-01")[0]["id"] == "G0001"
    refl = {said: [{"topic": "CARD-01", "score": 5}], "learner_closed_gaps": [{"gap": ref}]}
    cme.reflect_round(st, refl, DAY1)
    assert not gaps_on(st, "CARD-01") and st["topics"]["CARD-01"]["mastery"] == 5


def test_closing_a_gap_that_never_was_still_stops():
    st = ledger()
    rnd = {"items": [item("CARD-01", 5)], "title": "t", "summary": "s", "tags": ["a"]}
    cme.record_round(st, rnd, DAY1)
    for ref in ("G0009", "CARD-01"):
        with pytest.raises(cme.CmeError, match="no open gap"):
            cme.reflect_round(copy.deepcopy(st), {"learner_closed_gaps": [ref]}, DAY1)


def test_a_gap_keeps_its_number_when_an_earlier_one_of_the_round_is_another_rounds_now():
    st = ledger()
    refl = {
        "learner_closed_gaps": ["HEME-04"],
        "self_gaps": [{"topic": "ID-09", "gap": "mine", "source": "self"}],
    }
    sid = play(st, day(0), [item("GI-01", 4), item("HEME-04", 1, confidence="sure")], refl)
    play(st, day(40), [item("HEME-04", 4)])
    before = gaps_on(st, "ID-09")
    assert before[0]["id"] == "G0002"
    cme.amend_round(st, sid, [{"topic": "GI-01", "score": 5}], [], cme.iso(day(41)), day(41))
    assert gaps_on(st, "ID-09") == before


# ---- the first round after a progress review


def test_the_first_plan_after_a_review_knows_the_rounds_before_it():
    st = ledger()
    st["config"].update(case_format="alternate", session_minutes=40)
    case = dict(item("CARD-01", 3), type="case")
    more = {"case": {"diagnosis": "d"}, "selection_reasons": {"CARD-01": "new"}}
    play(st, day(0), [case], case_format="unfolding", **more)
    for ledger_now in (st, reviewed(copy.deepcopy(st))):
        el = cme.Eligible(ledger_now, cme.plan_options(), day(2))
        assert cme.next_case_format(ledger_now) == "discriminate"
        slots = cme._Slots(ledger_now, el, None)
        assert slots.last_case == "CARD-01" and slots.last_session_had_new()
        assert el.recent == {"CARD-01"} and el.recent_domains == ["CARD"]
        assert cme.drilldown_over(ledger_now, "CARD-01", "CARD", {"theme": "GI", "round": 1})
        status = cme.status_dict(ledger_now, BLUEPRINT, day(2))
        assert status["last_session"]["id"] == "S0001" and status["sessions_this_week"] == 1
        assert status["days_since_last_session"] == 2


def test_a_round_is_kept_when_another_device_took_its_id_and_then_did_the_review(pages, tmp_path):  # noqa: F811
    a, b = pages
    b.begin("start", at="2026-11-01T08:05:00Z")
    b.play_to_feedback(start=False).save()
    a.begin("start", at="2026-11-01T08:00:00Z")
    a.play_to_feedback(start=False).save()
    a.reflect()
    assert a.push()
    c = PageDevice(tmp_path / "third", a.page)
    c.begin("open")
    c.run_json("--today", DAY, "review", "--work", c.path, "--review", '{"headline": "h"}')
    assert c.push() and not b.push()
    out = b.reread()
    assert out["rebased"]["renumbered"] == {"from": "S0001", "to": "S0002"}
    assert b.push()
    st = b.ledger()
    assert [s["id"] for s in st["previous"] + st["sessions"]] == ["S0001", "S0002"]


@pytest.mark.parametrize("name", ["state.json", "saved-0"])
def test_a_fresh_read_of_the_page_beside_an_earlier_one_is_the_one_opened(pages, tmp_path, name):  # noqa: F811
    a, b = pages
    old = b.read()[0]
    a.begin("start", at="2026-11-01T08:00:00Z")
    a.play_to_feedback(start=False).save()
    assert a.push()
    store = tmp_path / "both"
    (store / "data").mkdir(parents=True)
    shutil.copy(os.path.join(old, "saved-0"), str(store / "data" / "state.json"))
    shutil.copy(os.path.join(a.page, "data", "state.json"), str(store / name))
    out = b.run_json("open", "--work", b.path, "--store", str(store), "--version", b.version())
    assert out["gen"] == a.ledger()["gen"] and out["next_id"] == "S0002"


# ---- retired topics


def retire(st, topics):
    for area in st["blueprint"].values():
        for tid in area["topics"]:
            if tid in topics:
                area["topics"][tid] += " (retired)"


def test_retired_topics_are_no_backlog():
    st = ledger()
    old = list(cme.bp_topics(st))[:7]
    for tid in old:
        cme.ensure_topic(st, tid).update(last=cme.iso(day(0)), due=cme.iso(day(1)))
    assert cme.Eligible(st, cme.plan_options(), day(90)).backlog
    assert cme.status_dict(st, BLUEPRINT, day(90))["due_count"] == 7
    retire(st, old)
    el = cme.Eligible(st, cme.plan_options(), day(90))
    assert el.due_ids == [] and el.overdue == 0 and not el.backlog
    assert cme.status_dict(st, BLUEPRINT, day(90))["due_count"] == 0


def test_an_area_whose_topics_are_all_retired_is_no_theme():
    st = ledger()
    assert cme.propose_theme(st)["theme"] == "CARD"
    retire(st, set(st["blueprint"]["CARD"]["topics"]))
    assert "CARD" not in cme.propose_theme(st)["ranking"]
    with pytest.raises(cme.CmeError, match="no topics"):
        cme.change_theme(st, "CARD")
