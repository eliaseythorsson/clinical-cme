# SPDX-License-Identifier: MIT
"""The spacing policy (issue #194): every spacing number is read from one policy built from the
learner's settings, over the learner's preset (#200), over the engine's constants (the base). The
characterisation tests pin the schedule three example ledgers get on the base (the default until
#200), written out here rather than read from their expected files, so that a change of the base
shows up as a change of these numbers. The presets: test_spacing_presets.py."""

import dataclasses
import datetime as dt

import pytest

from conftest import on_base
from examples import cme, load_ledger, play

# What playing each example ledger on the base gives (examples.play: plan on its date, record the
# scripted round, reflect the next day): the plan's items and block mix, and each tested topic's
# (step, due date) after the reflection.
PINNED = {
    "mid_curriculum": {
        "items": ["ENDO-06", "TOX-03", "RENAL-03", "ENDO-05", "GEN-11"],
        "mix": {"theme": 1, "repeat": 2, "wildcard": 1},
        "schedule": {
            "ENDO-05": (1, "2026-10-31"),
            "ENDO-06": (1, "2026-10-31"),
            "GEN-11": (1, "2026-10-31"),
            "RENAL-03": (3, "2026-11-13"),
            "TOX-03": (0, "2026-11-04"),
        },
    },
    "overdue": {
        "items": ["NEURO-05", "TOX-02", "ID-10", "NEURO-06"],
        "mix": {"theme": 1, "repeat": 2, "wildcard": 0},
        "schedule": {
            "ID-10": (1, "2026-11-23"),
            "NEURO-05": (1, "2026-11-23"),
            "NEURO-06": (0, "2026-11-23"),
            "TOX-02": (0, "2026-11-23"),
        },
    },
    "drilled": {
        "items": ["CARD-08", "GI-05", "CARD-07", "CARD-06", "NEURO-04"],
        "mix": {"theme": 2, "repeat": 1, "wildcard": 1},
        "schedule": {
            "CARD-06": (2, "2026-10-29"),
            "CARD-07": (2, "2026-10-26"),
            "CARD-08": (2, "2026-10-29"),
            "GI-05": (1, "2026-10-25"),
            "NEURO-04": (0, "2026-10-25"),
        },
    },
}


def summary(result):
    return {
        "items": [it["topic"] for it in result["plan"]["items"]],
        "mix": (result["plan"]["block"] or {}).get("mix"),
        "schedule": {
            tid: (t["step"], t["due"]) for tid, t in result["schedule"]["after_reflect"].items()
        },
    }


def preset_policy(name):
    return cme.spacing_policy({"config": {"spacing_preset": name}})


def every_default():
    """config.spacing naming every field with its base value, shares as pairs."""
    return {
        name: list(v)
        if name == "intervals_days"
        else [list(pair) for pair in v]
        if isinstance(v, tuple)
        else v
        for name, v in dataclasses.asdict(cme.spacing_defaults()).items()
        if name in cme.SPACING_SETTINGS
    }


@pytest.mark.parametrize("name", sorted(PINNED))
def test_the_schedule_of_an_example_ledger_on_the_base_is_pinned(name):
    got = summary(play(name, on_base(load_ledger(name))))
    assert got == PINNED[name]


@pytest.mark.parametrize("name", sorted(PINNED))
def test_the_base_given_as_pairs_over_any_preset_is_the_base(name):
    st = on_base(load_ledger(name))
    st["config"]["spacing"] = every_default()
    st["config"]["spacing_preset"] = "focused"  # the learner's own settings win field by field
    assert summary(play(name, st)) == PINNED[name]


def test_the_base_is_the_constants_and_a_ledger_that_sets_nothing_is_wide():
    assert cme.spacing_policy() == cme.spacing_policy({"config": {}}) == preset_policy("wide")
    p = cme.spacing_defaults()
    assert p.intervals_days == (1, 3, 7, 16, 35, 90) == cme.INTERVALS_DAYS
    assert (p.min_return_days, p.overconfident_return_days, p.self_gap_return_days) == (3, 3, 7)
    assert (p.drilldown_max_rounds, p.drilldown_pause_days, p.drilldown_block_rounds) == (2, 7, 2)
    assert p.block_length == cme.BLOCK_LENGTH == 12
    assert p.block_shares == cme.BLOCK_SHARES and p.backlog_shares == cme.BACKLOG_SHARES
    assert (p.backlog_overdue, p.short_block_topics, p.short_block_rounds) == (6, 4, 2)
    # every field can be set in config.spacing (the ladder there only to keep the stored default
    # as one's own, ADR 0026)
    names = {f.name for f in dataclasses.fields(cme.SpacingPolicy)}
    assert set(cme.SPACING_SETTINGS) == names


def test_the_policy_reads_the_ladder_and_config_spacing():
    st = {
        "config": {
            "intervals_days": [2, 5, 11],
            "spacing": {
                "min_return_days": 14,
                "block_length": 6,
                "block_shares": {"repeat": 20, "theme": 40, "wildcard": 40},
                "drilldown_pause_days": 0,
            },
        }
    }
    p = cme.spacing_policy(st)
    assert p.intervals_days == (2, 5, 11)
    assert (p.min_return_days, p.block_length, p.drilldown_pause_days) == (14, 6, 0)
    assert p.block_shares == (("theme", 40), ("repeat", 20), ("wildcard", 40))  # default order
    assert p.backlog_shares == cme.spacing_policy().backlog_shares  # not named: the preset's


@pytest.mark.parametrize(
    "name, value",
    [
        ("min_return_days", -1),
        ("min_return_days", 2.5),
        ("min_return_days", "14"),
        ("min_return_days", True),
        ("block_length", 0),
        ("block_shares", {"theme": 50, "repeat": 25, "wildcard": 15}),  # not 100
        ("block_shares", {"theme": 60, "repeat": 40}),  # a slot missing
        ("block_shares", {"theme": 60, "repeat": 25, "new": 15}),  # another slot
        ("backlog_shares", "45/40/15"),
    ],
)
def test_a_value_that_does_not_fit_reads_as_the_preset_gives_it(name, value):
    p = cme.spacing_policy({"config": {"spacing": {name: value}}})
    assert getattr(p, name) == getattr(cme.spacing_policy(), name)
    p = cme.spacing_policy({"config": {"spacing_preset": "focused", "spacing": {name: value}}})
    assert getattr(p, name) == getattr(preset_policy("focused"), name)


def test_the_readers_follow_the_policy():
    """Each reader takes its number from the policy: a changed setting changes what it gives."""
    day = cme.parse_date("2026-11-01")
    ladder = [1, 3, 7, 16, 35, 90]
    base = cme.spacing_defaults()
    assert cme.spacing_policy(on_base({"config": {}})) == base  # named as the learner's own
    wide = dataclasses.replace(base, min_return_days=14)
    assert cme.schedule_topic(0, 2, None, False, False, ladder, day, base)[3] == 3
    assert cme.schedule_topic(0, 2, None, False, False, ladder, day, wide)[3] == 14
    shares = {"theme": 40, "repeat": 20, "wildcard": 40}
    other = dataclasses.replace(base, block_shares=tuple(shares.items()))

    def over_block(p):  # a block of twelve rounds with five short questions each
        return {k: sum(cme.block_mix(5, n, policy=p)[k] for n in range(1, 13)) for k in shares}

    assert over_block(base) == {"theme": 36, "repeat": 15, "wildcard": 9}
    assert over_block(other) == {"theme": 24, "repeat": 12, "wildcard": 24}

    st = on_base(load_ledger("mid_curriculum"))
    theme = cme.next_block(st)[0]["theme"]
    assert cme.block_length(st, theme) == cme.BLOCK_LENGTH
    st["config"]["spacing"] = {"block_length": 4}
    assert cme.block_length(st, theme) == 4


def test_a_ledger_s_own_spacing_changes_its_schedule():
    """mid_curriculum with a minimum return of fourteen days: no topic the round tested comes
    back sooner than fourteen days after the round, where today some return after three."""
    st = on_base(load_ledger("mid_curriculum"))
    st["config"]["spacing"]["min_return_days"] = 14
    got = summary(play("mid_curriculum", st))
    assert got["schedule"] != PINNED["mid_curriculum"]["schedule"]
    earliest = cme.parse_date("2026-10-28") + dt.timedelta(days=14)
    assert all(cme.parse_date(due) >= earliest for _, due in got["schedule"].values())


def test_a_backlog_share_below_the_block_s_never_leaves_fewer_than_no_repeats():
    """A ledger's own backlog shares may give the repeats less than the block's: the backlog then
    moves slots back to the theme, and no round has a negative count."""
    p = cme.spacing_policy(
        {"config": {"spacing": {"backlog_shares": {"theme": 80, "repeat": 5, "wildcard": 15}}}}
    )
    for n in range(1, 13):
        mix = cme.block_mix(3, n, backlog=True, policy=p)
        assert min(mix.values()) >= 0 and sum(mix.values()) == 3


def test_a_self_reported_gap_on_an_untested_topic_follows_the_policy():
    """A gap the learner reports on a topic the round did not test brings it back within
    self_gap_return_days (a week by default)."""
    st = load_ledger("mid_curriculum")
    st["config"]["spacing"] = {"self_gap_return_days": 4}
    today = cme.parse_date("2026-11-01")
    tid = next(iter(st["topics"]))
    st["topics"][tid]["due"] = "2027-01-01"
    target = cme.iso(today + dt.timedelta(days=4))
    by_topic, summary = {}, {}
    gaps = {tid: [{"domain": st["topics"][tid].get("domain"), "label": "x"}]}
    cme._schedule_untested_topics(
        st, by_topic, gaps, {tid}, set(), cme.spacing_policy(st), today, summary
    )
    assert st["topics"][tid]["due"] == target
