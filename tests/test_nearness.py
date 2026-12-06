# SPDX-License-Identifier: MIT
"""Nearness in the blueprint (issue #198): how near two blueprint ids are at each level of the
tree (domain -> disease -> sub-topic), the delay a due topic gets when its near neighbours were
tested lately, the lower pull of a new topic beside them, and no change at all with the weights at
zero (the base's; every preset turns them on). The ledgers here are on the base."""

import dataclasses
import datetime as dt

import pytest

from conftest import on_base
from examples import cme, load_ledger, play, today_of

D = dt.date(2026, 11, 20)

TREE = {
    "blueprint": {
        "CARD": {
            "name": "Cardiology",
            "topics": {"CARD-03": "Atrial fibrillation", "CARD-04": "Arrhythmias"},
            "subtopics": {
                "CARD-03": {
                    "CARD-03a": {"label": "AF prevention"},
                    "CARD-03c": {"label": "AF treatment"},
                },
                "CARD-04": {"CARD-04b": {"label": "VT treatment"}},
            },
        },
        "HEME": {"name": "Haematology", "topics": {"HEME-01": "Anaemia"}},
    }
}


def policy(**kw):
    return dataclasses.replace(cme.spacing_defaults(), **kw)


NEAR = policy(
    nearness_subtopic=1.0,
    nearness_disease=0.6,
    nearness_domain=0.2,
    nearness_delay_days=10,
    nearness_window_days=10,
)


def test_nearness_at_the_three_levels():
    paths = cme.blueprint_paths(TREE)
    assert paths["CARD-03c"] == ("CARD", "CARD-03", "CARD-03c")
    near = lambda a, b: cme.nearness(a, b, NEAR, paths)  # noqa: E731 (a short local alias)
    assert near("CARD-03c", "CARD-03c") == 1.0  # same sub-topic
    assert near("CARD-03a", "CARD-03c") == 0.6  # same disease: AF prevention, AF treatment
    assert near("CARD-03", "CARD-03c") == 0.6  # a disease and one of its points
    assert near("CARD-03c", "CARD-04b") == 0.2  # same domain: AF and VT treatment
    assert near("CARD-03", "CARD-04") == 0.2
    assert near("CARD-03", "HEME-01") == 0.0  # other domain
    # symmetric, and an id the blueprint does not hold is read by its prefix
    assert near("CARD-04b", "CARD-03c") == near("CARD-03c", "CARD-04b")
    assert near("CARD-99", "CARD-03") == 0.2
    assert near("PULM-01", "CARD-03") == 0.0


def test_the_weights_are_the_policys():
    paths = cme.blueprint_paths(TREE)
    zero = cme.spacing_defaults()
    assert not cme.nearness_on(zero)
    assert cme.nearness_on(NEAR)
    for a, b in (("CARD-03c", "CARD-03c"), ("CARD-03a", "CARD-03c"), ("CARD-03", "CARD-04")):
        assert cme.nearness(a, b, zero, paths) == 0.0


def test_the_delay_grows_with_nearness_and_fades_with_time():
    paths = cme.blueprint_paths(TREE)

    def delay(other, days_ago, tid="CARD-03c"):
        tested = {other: D - dt.timedelta(days=days_ago)}
        return cme.nearness_delay(cme.nearness_pull(tid, tested, D, NEAR, paths), NEAR)

    # tested today: the cap times the nearness
    assert delay("CARD-03a", 0) == 6
    assert delay("CARD-04b", 0) == 2
    assert delay("HEME-01", 0) == 0
    # fades evenly over the window, gone after it
    assert delay("CARD-03a", 5) == 3
    assert delay("CARD-03a", 10) == 0
    assert delay("CARD-03a", 30) == 0
    # the nearest recent test counts, and the cap holds
    tested = {"CARD-03a": D, "CARD-04b": D}
    assert cme.nearness_pull("CARD-03c", tested, D, NEAR, paths) == 0.6
    assert cme.nearness_delay(1.0, NEAR) == NEAR.nearness_delay_days
    # an id's own test counts at its own level: a sub-topic's as the same sub-topic, a topic's
    # (a disease's) as the same disease, since its next item is on another of its sub-topics
    assert cme.nearness_pull("CARD-03c", {"CARD-03c": D}, D, NEAR, paths) == 1.0
    assert delay("CARD-03", 2, tid="CARD-03") == 5  # 10 x 0.6 x (1 - 2/10)


def test_a_disease_tested_lately_waits_whatever_sub_topic_it_was():
    # mid_curriculum on 2026-10-28: TOX-02 is due (10-25), tested itself on 10-22; with the
    # disease weight alone (no domain weight) its own recent test holds it back
    near = eligible(
        "mid_curriculum", nearness_disease=1.0, nearness_delay_days=10, nearness_window_days=14
    )
    assert "TOX-02" not in near.due_ids  # 6 days ago: pull 1 - 6/14, delay 6, due 10-31
    assert "CARD-04" in near.due_ids  # tested long ago: as due as before


def test_the_sub_topic_held_back_least_comes_first():
    # AF (CARD-03): prevention weak but tested 5 days ago, treatment stronger, tested 9 days ago,
    # and the last round on AF was on a third point
    from test_two_level import fresh_two_level, it, record

    st = fresh_two_level()
    day = dt.date(2026, 11, 1)
    record(st, day, it("CARD-03", "CARD-03a", mastery=4))
    record(st, day + dt.timedelta(days=4), it("CARD-03", "CARD-03b", mastery=2))
    record(st, day + dt.timedelta(days=8), it("CARD-03", "CARD-03c", mastery=5))
    today = day + dt.timedelta(days=9)
    # weights at zero: the weakest
    assert cme.choose_subtopic(st, "CARD-03", today=today) == ("CARD-03b", "weakest")
    # nearness on: the one tested longer ago is held back less and comes first
    st["config"]["spacing"].update(nearness_subtopic=1.0, nearness_window_days=14)
    assert cme.choose_subtopic(st, "CARD-03", today=today) == ("CARD-03a", "weakest")
    # without a day nothing is held back
    assert cme.choose_subtopic(st, "CARD-03") == ("CARD-03b", "weakest")


def eligible(name, **spacing):
    st = on_base(load_ledger(name))
    st["config"]["spacing"].update(spacing)
    return cme.Eligible(st, cme.plan_options(), today_of(name))


def test_a_due_topic_beside_a_lately_tested_neighbour_waits():
    # mid_curriculum on 2026-10-28: TOX-02 (due 10-25) and TOX-03 (due 10-24) were tested on
    # 10-22 and 10-23, ID-07 is due beside ID-09 tested on 10-23
    before = eligible("mid_curriculum").due_ids
    assert {"TOX-02", "TOX-03", "ID-07"} <= set(before)
    after = eligible(
        "mid_curriculum", nearness_domain=1.0, nearness_delay_days=10, nearness_window_days=14
    ).due_ids
    assert not {"TOX-02", "TOX-03", "ID-07"} & set(after)
    # a topic whose domain nobody tested lately stays due
    assert "CARD-04" in after and "CARD-05" in after
    # a short delay pushes it back less: TOX-03 (4 days overdue) comes back with a cap of 2
    short = eligible(
        "mid_curriculum", nearness_domain=1.0, nearness_delay_days=2, nearness_window_days=14
    ).due_ids
    assert "TOX-03" in short


def test_a_topic_a_struggling_card_pulled_back_is_not_held_back_by_nearness():
    # #197: TOX-03 (due 10-24) pulled there by a struggling card, not tested since: its pulled
    # date stands, whatever its neighbours; tested again, nearness acts on it as on any topic
    spacing = dict(
        nearness_domain=1.0, nearness_delay_days=10, nearness_window_days=14, card_pullback_days=14
    )
    st = on_base(load_ledger("mid_curriculum"))
    st["config"]["spacing"].update(spacing)
    t = st["topics"]["TOX-03"]
    pull = {"lapses": 4, "topic": "TOX-03", "due": t["due"], "attempts": t.get("attempts")}
    st["deck"] = {"pulled": {"tox/fact/key": pull}}
    today = today_of("mid_curriculum")
    near = cme.Eligible(st, cme.plan_options(), today).due_ids
    assert "TOX-03" in near and "TOX-02" not in near
    pull["attempts"] = int(t.get("attempts") or 0) - 1  # tested since the pull
    assert "TOX-03" not in cme.Eligible(st, cme.plan_options(), today).due_ids


def test_a_new_topic_beside_a_lately_tested_neighbour_weighs_less():
    plain = {tid: w for w, tid, _ in eligible("mid_curriculum").new_candidates()}
    near = eligible("mid_curriculum", nearness_domain=0.5, nearness_window_days=10)
    pulled = {tid: w for w, tid, _ in near.new_candidates()}
    assert set(pulled) <= set(plain)
    tox = [tid for tid in plain if tid.startswith("TOX-")]
    assert tox
    for tid in tox:  # TOX-03 tested 5 days before: pull 0.5 x 0.5 = 0.25
        assert pulled[tid] == pytest.approx(plain[tid] * 0.75)
    today = today_of("mid_curriculum")
    lately = {cme.domain_of(t) for t, last in near.tested.items() if (today - last).days < 10}
    untouched = [tid for tid in plain if cme.domain_of(tid) not in lately]
    assert untouched
    for tid in untouched:
        assert pulled[tid] == plain[tid]


@pytest.mark.parametrize("name", ["mid_curriculum", "overdue", "drilled"])
def test_zero_weights_plan_as_the_base(name):
    st = on_base(load_ledger(name))
    st["config"]["spacing"].update(
        nearness_subtopic=0,
        nearness_disease=0,
        nearness_domain=0,
        nearness_delay_days=30,
        nearness_window_days=60,
    )
    got = play(name, st)
    want = play(name, on_base(load_ledger(name)))
    assert got["plan"] == want["plan"]
    assert got["schedule"] == want["schedule"]


def test_settings_take_the_weights_and_refuse_what_does_not_fit():
    ok = {
        "nearness_subtopic": 1,
        "nearness_disease": 0.6,
        "nearness_domain": 0.2,
        "nearness_delay_days": 5,
        "nearness_window_days": 14,
    }
    assert cme.spacing_problems(ok) == []
    p = cme.spacing_policy({"config": {"spacing": ok}})
    assert (p.nearness_subtopic, p.nearness_disease, p.nearness_domain) == (1.0, 0.6, 0.2)
    assert (p.nearness_delay_days, p.nearness_window_days) == (5, 14)
    for bad in (
        {"nearness_domain": 1.5},
        {"nearness_domain": -0.1},
        {"nearness_domain": True},
        {"nearness_domain": "0.2"},
        {"nearness_window_days": 0},
        {"nearness_delay_days": 1.5},
    ):
        assert cme.spacing_problems(bad), bad
        # one in a ledger edited by hand reads as the preset gives it
        p = cme.spacing_policy({"config": {"spacing": bad}})
        assert p == cme.spacing_policy()
