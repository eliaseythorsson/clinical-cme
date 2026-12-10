# SPDX-License-Identifier: MIT
"""Fact misses keep the topic's rung (issue #196, behind config.spacing.fact_misses_to_cards).

A topic whose misses this round are all facts (knowledge: missing, numeric, outdated) neither
resets nor advances: with the main decision right it returns after its rung's interval; with the
decision wrong because of the fact, after the interval of the rung below, still from its rung.
`misapplied`, every other category, an uncoded miss and a confident error schedule as before,
and with the switch off nothing changes."""

import dataclasses
import datetime as dt

import pytest

from examples import cme, load_ledger

DAY = cme.parse_date("2026-11-01")
LADDER = [1, 3, 7, 16, 35, 90]
# on the base (the constants under every preset), with the switch on and off
ON = dataclasses.replace(cme.spacing_defaults(), fact_misses_to_cards=True)
OFF = cme.spacing_defaults()
TOPIC = "ENDO-05"


def error(category="knowledge", knowledge_type="missing", severity="important"):
    e = {"element": "…", "category": category, "severity": severity}
    if knowledge_type:
        e["knowledge_type"] = knowledge_type
    return e


def mcq(correct, *errors, confidence="unsure"):
    return {
        "type": "mcq",
        "topic": TOPIC,
        "mastery": 5 if correct else 1,
        "correct": correct,
        "confidence": confidence,
        "coding": {"errors": list(errors)},
    }


def focused(mastery, *errors, confidence="unsure"):
    return {
        "type": "focused",
        "topic": TOPIC,
        "mastery": mastery,
        "confidence": confidence,
        "aspect": "management",
        "coding": {"errors": list(errors)},
    }


# ---- the classification


@pytest.mark.parametrize("kind", ["missing", "numeric", "outdated"])
def test_each_fact_type_with_the_decision_right(kind):
    assert cme.fact_miss_kind([focused(3, error(knowledge_type=kind))]) == "decision_right"


@pytest.mark.parametrize("kind", ["missing", "numeric", "outdated"])
def test_each_fact_type_with_the_decision_wrong(kind):
    assert cme.fact_miss_kind([focused(2, error(knowledge_type=kind))]) == "decision_wrong"
    assert cme.fact_miss_kind([mcq(False, error(knowledge_type=kind))]) == "decision_wrong"


@pytest.mark.parametrize(
    "err",
    [
        error(knowledge_type="misapplied"),
        error(category="synthesis", knowledge_type=None),
        error(category="data_gathering", knowledge_type=None),
        error(category="slip", knowledge_type=None),
        error(category="unclassified", knowledge_type=None),
        error(knowledge_type=None),  # a knowledge error without its type is not known to be a fact
    ],
)
def test_a_reasoning_miss_is_not_a_fact_miss(err):
    assert cme.fact_miss_kind([focused(3, err)]) is None


def test_mixed_misses_are_not_fact_misses():
    """One reasoning miss among fact misses, on the same item or another item of the topic."""
    assert cme.fact_miss_kind([focused(3, error(), error(category="synthesis"))]) is None
    assert cme.fact_miss_kind([focused(3, error()), focused(3, error("synthesis", None))]) is None


def test_several_items_with_fact_misses_only():
    items = [mcq(True), focused(3, error(knowledge_type="numeric"))]
    assert cme.fact_miss_kind(items) == "decision_right"
    items = [mcq(False, error(knowledge_type="outdated")), focused(4, error())]
    assert cme.fact_miss_kind(items) == "decision_wrong"


def test_no_miss_or_an_uncoded_miss_is_not_a_fact_miss():
    assert cme.fact_miss_kind([mcq(True), focused(5)]) is None  # nothing missed
    assert cme.fact_miss_kind([focused(2)]) is None  # missed, but nobody said why
    assert cme.fact_miss_kind([focused(3, error()), mcq(False)]) is None


def test_the_decision_of_a_score_the_learner_set_is_the_examiner_s():
    it = dict(focused(4, error()), set_by="learner", graded=2)
    assert cme.fact_miss_kind([it]) == "decision_wrong"


# ---- the schedule


def test_switch_off_schedules_as_today():
    for m in (1, 2, 3, 4, 5):
        for fact in (None, "decision_right", "decision_wrong"):
            assert cme.schedule_topic(
                3, m, None, False, False, LADDER, DAY, OFF, fact
            ) == cme.schedule_topic(3, m, None, False, False, LADDER, DAY)


@pytest.mark.parametrize("mastery", [1, 2, 3, 4, 5])
def test_decision_right_keeps_the_rung_and_its_interval(mastery):
    step, due, _, interval = cme.schedule_topic(
        3, mastery, None, False, False, LADDER, DAY, ON, "decision_right"
    )
    assert (step, interval) == (3, 16)
    assert due == DAY + dt.timedelta(days=16)


@pytest.mark.parametrize("mastery", [0, 1, 2, 3])
def test_decision_wrong_keeps_the_rung_and_comes_back_a_rung_sooner(mastery):
    step, _, _, interval = cme.schedule_topic(
        3, mastery, None, False, False, LADDER, DAY, ON, "decision_wrong"
    )
    assert step == 3  # not reset to 0
    assert interval == 7  # the rung below's interval, not a reset's few days


@pytest.mark.parametrize("prev, interval", [(0, 3), (1, 3), (2, 3), (4, 16), (5, 35)])
def test_decision_wrong_on_each_rung(prev, interval):
    step, _, _, got = cme.schedule_topic(
        prev, 1, None, False, False, LADDER, DAY, ON, "decision_wrong"
    )
    assert (step, got) == (prev, interval)  # the lowest rungs: the minimum return


def test_a_confident_error_resets_as_today():
    got = cme.schedule_topic(3, 1, None, True, False, LADDER, DAY, ON, "decision_wrong")
    assert got[0] == 0 and got[2] == "confident_error"


# ---- through the recording of a round


def schedule(items, policy, step=3):
    st = load_ledger("mid_curriculum")
    st["gaps"] = [g for g in st["gaps"] if g.get("topic") != TOPIC]
    t = cme.ensure_topic(st, TOPIC)
    t["step"], t["history"] = step, [["2026-10-01", 5, None, "not_rated"]]
    line = cme._schedule_tested_topic(
        st, TOPIC, items, None, False, {}, policy, DAY, None, None, {}
    )
    return st["topics"][TOPIC]["step"], line


@pytest.mark.parametrize("kind", ["missing", "numeric", "outdated"])
def test_recording_a_fact_miss_keeps_the_rung(kind):
    items = [mcq(False, error(knowledge_type=kind))]
    assert schedule(items, OFF)[0] == 0  # today: reset
    step, line = schedule(items, ON)
    assert step == 3 and line["fact_miss"] == "decision_wrong" and line["interval_days"] == 7
    step, line = schedule([focused(3, error(knowledge_type=kind))], ON)
    assert step == 3 and line["fact_miss"] == "decision_right"
    assert line["interval_days"] == 16


def test_recording_mixed_misses_schedules_as_today():
    items = [mcq(False, error()), focused(2, error(category="synthesis", knowledge_type=None))]
    off, on = schedule(items, OFF), schedule(items, ON)
    assert off[0] == on[0] == 0 and "fact_miss" not in on[1]
    assert off[1] == on[1]


def test_recording_a_confident_fact_miss_resets_as_today():
    items = [mcq(False, error(), confidence="sure")]
    step, line = schedule(items, ON)
    assert step == 0 and "fact_miss" not in line


# ---- the setting


def test_the_switch_is_off_in_the_base_on_in_every_preset_and_read_from_config_spacing():
    assert cme.spacing_defaults().fact_misses_to_cards is False
    for name in cme.SPACING_PRESETS:
        assert cme.spacing_policy({"config": {"spacing_preset": name}}).fact_misses_to_cards
    assert ON.fact_misses_to_cards is True
    assert cme.spacing_problems({"fact_misses_to_cards": True}) == []
    assert cme.spacing_problems({"fact_misses_to_cards": "yes"}) == [
        "config.spacing.fact_misses_to_cards must be true or false"
    ]
    assert cme.spacing_policy({"config": {"spacing": {"fact_misses_to_cards": 1}}}) == (
        cme.spacing_policy()
    )  # a value that does not fit: the preset's
