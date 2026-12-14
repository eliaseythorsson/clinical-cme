# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Three scheduling rules a mutation probe found unpinned (issue #479): an overconfident answer
does not move a topic up a step; a 4 or 5 given overconfidently or with a confident error does
not count as answered well; a gap the learner reports on a tested topic brings it back within
the policy's self_gap_return_days."""

import dataclasses
import datetime as dt

import pytest

from conftest import load_engine

cme = load_engine()

DAY = dt.date(2026, 11, 2)
# A ladder whose every rung is longer than the one below and than the policy's short returns,
# so an advance, a self-gap ignored or an overconfident answer ignored each shows in the result.
LADDER = [1, 3, 7, 16, 35, 90]


# ---- an overconfident answer does not move the topic up a step


@pytest.mark.parametrize("step", [0, 1, 2, 3, 4])
def test_an_overconfident_score_of_four_does_not_advance(step):
    """A 4 would move the topic up a step; rated two or more above the score it does not.
    record.py caps comfort at 5, so a 4 is overconfident only when the rule is called directly
    with a comfort of 6: the rule is pinned here, where it is written."""
    policy = cme.spacing_defaults()
    k, _, calibration, interval = cme.schedule_topic(step, 4, 6, False, False, LADDER, DAY)
    assert calibration == "overconfident"
    assert k == step  # without the rule: step + 1
    assert interval == max(
        policy.min_return_days, min(LADDER[step], policy.overconfident_return_days)
    )


@pytest.mark.parametrize("step", [0, 1, 2, 3, 4])
def test_an_overconfident_three_keeps_its_step_and_returns_soon(step):
    k, _, calibration, interval = cme.schedule_topic(step, 3, 5, False, False, LADDER, DAY)
    assert (k, calibration) == (step, "overconfident")
    assert interval == cme.spacing_defaults().overconfident_return_days


def test_the_same_score_rated_aligned_does_advance():
    """The contrast: without overconfidence a 4 moves the topic up."""
    assert cme.schedule_topic(2, 4, 4, False, False, LADDER, DAY)[0] == 3


def test_an_overconfident_return_follows_the_policy_and_keeps_the_step():
    long = dataclasses.replace(cme.spacing_defaults(), overconfident_return_days=60)
    k, _, calibration, interval = cme.schedule_topic(3, 4, 6, False, False, LADDER, DAY, long)
    assert (k, calibration) == (3, "overconfident")
    assert interval == LADDER[3]  # the rung it stayed on, not the next one (35)


# ---- answered well: a 4 or 5 does not count when overconfident or confidently wrong


@pytest.mark.parametrize(
    "mastery,calibration,well",
    [
        (4, "overconfident", False),
        (5, "overconfident", False),
        (4, "confident_error", False),
        (5, "confident_error", False),
        (4, "aligned", True),
        (5, "underconfident", True),
        (4, "not_rated", True),
        (3, "aligned", False),
        (None, "aligned", False),
    ],
)
def test_answered_well_needs_four_and_no_overconfidence(mastery, calibration, well):
    assert cme.answered_well(mastery, calibration) is well


def _state(history, domain="cardio"):
    return {
        "topics": {"t1": {"domain": domain, "history": history}},
        "gaps": [],
        "sessions": [],
        "previous": [],
    }


@pytest.mark.parametrize("calibration", ["overconfident", "confident_error"])
def test_an_overconfident_four_last_time_ends_the_drilldown(calibration):
    """Outside the block's theme a miss gets one retest; a last answer of 4 given
    overconfidently was a miss, so the drill-down is over."""
    st = _state([["2026-10-20", 4, 5, calibration]])
    assert cme.drilldown_over(st, "t1", theme="other") is True


def test_an_aligned_four_last_time_leaves_the_drilldown_open():
    st = _state([["2026-10-20", 4, 4, "aligned"]])
    assert cme.drilldown_over(st, "t1", theme="other") is False


# ---- a self-reported gap on a tested topic brings it back within self_gap_return_days


@pytest.mark.parametrize("step", [2, 3, 4, 5])
def test_a_self_gap_on_a_tested_topic_brings_it_back_within_the_policy(step):
    policy = cme.spacing_defaults()
    k, due, _, interval = cme.schedule_topic(step, 5, None, False, True, LADDER, DAY)
    assert k == min(step + 1, len(LADDER) - 1)  # the step still advances
    assert interval == policy.self_gap_return_days
    assert due == DAY + dt.timedelta(days=policy.self_gap_return_days)


def test_a_self_gap_follows_the_policy_and_keeps_the_minimum_rest():
    base = cme.spacing_defaults()
    soon = dataclasses.replace(base, self_gap_return_days=1)
    assert cme.schedule_topic(4, 5, None, False, True, LADDER, DAY, soon)[3] == (
        base.min_return_days
    )
    later = dataclasses.replace(base, self_gap_return_days=20)
    assert cme.schedule_topic(4, 5, None, False, True, LADDER, DAY, later)[3] == 20
    assert cme.schedule_topic(4, 5, None, False, False, LADDER, DAY, later)[3] == LADDER[5]
