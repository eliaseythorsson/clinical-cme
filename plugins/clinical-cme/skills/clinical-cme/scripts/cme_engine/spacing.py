# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The spacing policy (issue #194): every number that decides when a topic returns and how a
themed block shares out its rounds, read from the learner's settings, with the engine's constants
as the defaults. Planning, scheduling and the themed blocks read these numbers here and nowhere
else, so that a simulation and the learner's presets (#200) can vary them.

Where each number comes from (references/spacing_policy.md §4.3), each layer over the one before:

- the engine's constants (`spacing_defaults`), the base under every preset;
- the learner's preset (config.spacing_preset, issue #200, ADR 0026): `focused`, `balanced` or
  `wide` (the default), each a whole spacing configuration (SPACING_PRESETS);
- what the learner set themselves: config.intervals_days for the ladder (the stored default,
  INTERVALS_DAYS, the default before the presets, reads as "not set": the preset's, so no upgrade
  step and no ledger-format bump is needed; ADR 0026) and config.spacing.<field> for every field,
  an optional object a ledger need not hold (its `intervals_days` only while config.intervals_days
  is the stored default: the way to keep that ladder as one's own). A field
  it does not name, or names with a value that does not fit (below its minimum, not a whole
  number, shares that do not name the three slots or do not add up to 100), reads as the preset
  gives it.

A new switch of the policy (fact-miss routing #196, card pull-back #197, nearness weights #198)
is added in three places: a field of SpacingPolicy, its default in
`spacing_defaults` (a constant in constants.py where the number is the engine's), and its row in
SPACING_SETTINGS (how config.spacing gives it); then a row in spacing_policy.md §4.3. A preset that
should set it names it in SPACING_PRESETS (and the simulation strategy it equals, too).
"""

import math
from dataclasses import dataclass, replace

from .constants import (
    BACKLOG_OVERDUE,
    BACKLOG_SHARES,
    BLOCK_LENGTH,
    BLOCK_SHARES,
    CARD_PULLBACK_DAYS,
    DRILLDOWN_BLOCK_ROUNDS,
    DRILLDOWN_MAX_ROUNDS,
    DRILLDOWN_PAUSE_DAYS,
    FACT_MISSES_TO_CARDS,
    INTERVALS_DAYS,
    MIN_RETURN_DAYS,
    OVERCONFIDENT_RETURN_DAYS,
    SELF_GAP_RETURN_DAYS,
    SHORT_BLOCK_ROUNDS,
    SHORT_BLOCK_TOPICS,
)

# ---------------------------------------------------------------- the spacing policy (issue #194)


@dataclass(frozen=True)
class SpacingPolicy:
    """The spacing numbers one ledger is scheduled and planned with (see the module's docstring)."""

    # the interval ladder: the days to the next return at each step (config.intervals_days)
    intervals_days: tuple
    # no tested topic and no open gap comes back sooner than this (ADR 0003)
    min_return_days: int
    # an overconfident answer (comfort two or more above the score) returns at most this soon
    overconfident_return_days: int
    # a gap the learner reported themselves caps the interval at this
    self_gap_return_days: int
    # the drill-down limit (ADR 0003, issue #79): no topic in more than this many rounds in a row;
    # a miss whose drill-down is used up waits at least the pause; a theme topic seen in this many
    # rounds of the block waits the pause after each further miss
    drilldown_max_rounds: int
    drilldown_pause_days: int
    drilldown_block_rounds: int
    # themed blocks (ADR 0003): rounds in a block, and the shares of a round's short questions
    # (percent; theme, repeat, wildcard, in that order)
    block_length: int
    block_shares: tuple
    # a large backlog (issue #79): while this many topics are overdue, these shares instead
    backlog_overdue: int
    backlog_shares: tuple
    # a small area (issue #80): fewer than this many topics gets a short block of this many
    # rounds per topic
    short_block_topics: int
    short_block_rounds: int
    # nearness in the blueprint (issue #198): how near two ids are at each level (a fraction, 0
    # to 1; same sub-topic, same disease, same domain), the most days a due date is pushed back
    # by a near neighbour tested just now, and the days over which a neighbour's test fades out.
    # All zero weights (the default): no delay and no down-weighting, the plan as before.
    nearness_subtopic: float
    nearness_disease: float
    nearness_domain: float
    nearness_delay_days: int
    nearness_window_days: int
    # fact misses go to cards (issue #196): a topic whose misses are all facts keeps its rung
    fact_misses_to_cards: bool
    # struggling cards pull their topic back (issue #197): the days a struggling card brings its
    # topic's due date forward at a close (never sooner than min_return_days from then); 0: off
    card_pullback_days: int


def spacing_defaults():
    """The policy of a ledger that sets nothing: the engine's constants. Read when called, so that
    a test that changes a constant changes the default with it."""
    return SpacingPolicy(
        intervals_days=tuple(INTERVALS_DAYS),
        min_return_days=MIN_RETURN_DAYS,
        overconfident_return_days=OVERCONFIDENT_RETURN_DAYS,
        self_gap_return_days=SELF_GAP_RETURN_DAYS,
        drilldown_max_rounds=DRILLDOWN_MAX_ROUNDS,
        drilldown_pause_days=DRILLDOWN_PAUSE_DAYS,
        drilldown_block_rounds=DRILLDOWN_BLOCK_ROUNDS,
        block_length=BLOCK_LENGTH,
        block_shares=tuple(BLOCK_SHARES),
        backlog_overdue=BACKLOG_OVERDUE,
        backlog_shares=tuple(BACKLOG_SHARES),
        short_block_topics=SHORT_BLOCK_TOPICS,
        short_block_rounds=SHORT_BLOCK_ROUNDS,
        nearness_subtopic=0.0,
        nearness_disease=0.0,
        nearness_domain=0.0,
        nearness_delay_days=0,
        nearness_window_days=14,
        fact_misses_to_cards=FACT_MISSES_TO_CARDS,
        card_pullback_days=CARD_PULLBACK_DAYS,
    )


# What config.spacing may give: field -> the least whole number it takes, "shares" for a
# share of a round's short questions, "fraction" for a number from 0 to 1, "switch" for
# true or false, or "ladder" for a list of whole days of at least 1. `intervals_days` here is read
# only while config.intervals_days holds its stored default (INTERVALS_DAYS, which reads as the
# preset's): it is how a learner keeps that ladder, the default before the presets, as their own.
SPACING_SETTINGS = {
    "intervals_days": "ladder",
    "min_return_days": 0,
    "overconfident_return_days": 0,
    "self_gap_return_days": 0,
    "drilldown_max_rounds": 1,
    "drilldown_pause_days": 0,
    "drilldown_block_rounds": 1,
    "block_length": 1,
    "block_shares": "shares",
    "backlog_overdue": 1,
    "backlog_shares": "shares",
    "short_block_topics": 1,
    "short_block_rounds": 1,
    "nearness_subtopic": "fraction",
    "nearness_disease": "fraction",
    "nearness_domain": "fraction",
    "nearness_delay_days": 0,
    "nearness_window_days": 1,
    "fact_misses_to_cards": "switch",
    "card_pullback_days": 0,
}


# The learner's presets (issue #200, ADR 0026): each a whole spacing configuration in the shape a
# ledger's config holds it (and a simulation strategy's `config`: Focused is #199's S7, Balanced
# S4, Wide S6, tests/test_spacing_presets.py holds them equal). Every preset sends a fact-only
# miss to the deck instead of opening a gap (fact_misses_to_cards, #196, #228). Chosen with the
# owner from the simulation of #199 (#191): Wide is the default for new and existing learners.
_SHARED = {
    "fact_misses_to_cards": True,
    "nearness_subtopic": 1.0,
    "nearness_disease": 0.6,
    "nearness_domain": 0.2,
    "nearness_delay_days": 21,
    "nearness_window_days": 28,
    "block_length": 6,
    "card_pullback_days": 14,
}
SPACING_PRESETS = {
    "focused": {
        "intervals_days": [7, 14, 30, 60, 120, 180],
        "spacing": dict(
            _SHARED,
            min_return_days=7,
            block_shares={"theme": 40, "repeat": 20, "wildcard": 40},
            backlog_shares={"theme": 25, "repeat": 35, "wildcard": 40},
        ),
    },
    "balanced": {
        "intervals_days": [14, 30, 60, 120, 240, 365],
        "spacing": dict(
            _SHARED,
            min_return_days=14,
            block_shares={"theme": 40, "repeat": 20, "wildcard": 40},
            backlog_shares={"theme": 25, "repeat": 35, "wildcard": 40},
        ),
    },
    "wide": {
        "intervals_days": [21, 45, 90, 180, 365, 545],
        "spacing": dict(
            _SHARED,
            min_return_days=21,
            block_shares={"theme": 30, "repeat": 20, "wildcard": 50},
            backlog_shares={"theme": 15, "repeat": 35, "wildcard": 50},
        ),
    },
}
SPACING_PRESET_DEFAULT = "wide"
SPACING_PRESET_NAMES = {"focused": "Focused", "balanced": "Balanced", "wide": "Wide"}
# What setup, the page and the notice say of each, in one line (onboarding.md §2)
SPACING_PRESET_LINES = {
    "focused": "Topics come back sooner (from a week to six months), for a few areas you want "
    "to hold tightly.",
    "balanced": "Topics come back in two weeks to a year, with about 40% of each round on new "
    "ground.",
    "wide": "Topics come back in three weeks to a year and a half, and about half of each round "
    "covers new ground: the most of your field in the time you have.",
}


def _fraction(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1:
        return None
    return float(v)


def _whole(v, least):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    if v != int(v) or v < least:
        return None
    return int(v)


def _shares(v, default):
    """Shares given as {"theme": 60, …} or [["theme", 60], …]: in the default's order, or None
    when they do not name the same slots with whole percentages adding up to 100."""
    try:
        given = dict(v)
    except (TypeError, ValueError):
        return None
    names = [name for name, _ in default]
    if set(given) != set(names):
        return None
    out = tuple((name, _whole(given[name], 0)) for name in names)
    if any(pct is None for _, pct in out) or sum(pct for _, pct in out) != 100:
        return None
    return out


def spacing_problems(own):
    """What is wrong with `own`, a config.spacing given to `settings --config`: a list of
    messages, empty when every field it names is one of SPACING_SETTINGS with a value that fits.
    The policy itself reads a value that does not fit as the default (a ledger edited by hand still
    plans); this is what keeps such a value from being stored in the first place."""
    if not isinstance(own, dict):
        return ["config.spacing must be a JSON object of spacing settings"]
    problems = []
    defaults = spacing_defaults()
    for name, v in own.items():
        least = SPACING_SETTINGS.get(name)
        if least is None:
            problems.append(
                "config.spacing.%s is not a spacing setting (settings: %s)"
                % (name, ", ".join(SPACING_SETTINGS))
            )
        elif v is None:
            continue  # null: the default
        elif least == "switch":
            if not isinstance(v, bool):
                problems.append("config.spacing.%s must be true or false" % name)
        elif least == "ladder":
            if _ladder(v) is None:
                problems.append(
                    "config.spacing.%s must be a list of whole days of at least 1" % name
                )
        elif least == "shares":
            if _shares(v, getattr(defaults, name)) is None:
                problems.append(
                    "config.spacing.%s must name theme, repeat and wildcard with whole"
                    " percentages adding up to 100" % name
                )
        elif least == "fraction":
            if _fraction(v) is None:
                problems.append("config.spacing.%s must be a number from 0 to 1" % name)
        elif _whole(v, least) is None:
            problems.append(
                "config.spacing.%s must be a whole number of at least %d" % (name, least)
            )
    return problems


def _fitting(own, policy):
    """The fields of `own` (a config.spacing) whose values fit, as the policy holds them."""
    changes = {}
    if not isinstance(own, dict):
        return changes
    for name, least in SPACING_SETTINGS.items():
        if own.get(name) is None:
            continue
        if least == "switch":
            v = own[name] if isinstance(own[name], bool) else None
        elif least == "ladder":
            v = _ladder(own[name])
        elif least == "shares":
            v = _shares(own[name], getattr(policy, name))
        elif least == "fraction":
            v = _fraction(own[name])
        else:
            v = _whole(own[name], least)
        if v is not None:
            changes[name] = v
    return changes


def _ladder(v):
    """A ladder as the policy holds it, or None for one that does not fit (not a list of whole
    days of at least 1)."""
    if not isinstance(v, (list, tuple)) or not v:
        return None
    days = [_whole(x, 1) for x in v]
    return None if None in days else tuple(days)


def _own_ladder(v):
    """The learner's own ladder, or None: one that does not fit, or the stored default
    (INTERVALS_DAYS), which every ledger held before the presets and which therefore says nothing
    about the learner's choice (ADR 0026: no upgrade step rewrites it, so no ledger-format bump)."""
    days = _ladder(v)
    return None if days == tuple(INTERVALS_DAYS) else days


def spacing_preset(cfg):
    """The preset in force: config.spacing_preset when it is one of SPACING_PRESETS, else the
    default (a missing or unknown value never stops a round)."""
    name = (cfg or {}).get("spacing_preset") if isinstance(cfg, dict) else None
    return name if isinstance(name, str) and name in SPACING_PRESETS else SPACING_PRESET_DEFAULT


def spacing_policy(st=None):
    """The spacing policy of ledger `st` (None: a ledger that sets nothing, so the default
    preset): the engine's constants, the preset's configuration over them, and over that the
    learner's own config.spacing, field by field, and config.intervals_days when it is not the
    stored default (that one wins over config.spacing.intervals_days)."""
    cfg = (st or {}).get("config")
    cfg = cfg if isinstance(cfg, dict) else {}
    preset = SPACING_PRESETS[spacing_preset(cfg)]
    policy = spacing_defaults()
    policy = replace(
        policy,
        intervals_days=_ladder(preset["intervals_days"]),
        **_fitting(preset["spacing"], policy),
    )
    changes = _fitting(cfg.get("spacing"), policy)
    own_ladder = _own_ladder(cfg.get("intervals_days"))
    if own_ladder:
        changes["intervals_days"] = own_ladder
    return replace(policy, **changes) if changes else policy


def spacing_own(cfg):
    """The spacing settings the learner set themselves, which the preset leaves alone: `intervals_days`
    and the config.spacing fields with a value that fits."""
    cfg = cfg if isinstance(cfg, dict) else {}
    own = set(_fitting(cfg.get("spacing"), spacing_defaults()))
    if _own_ladder(cfg.get("intervals_days")):
        own.add("intervals_days")
    return sorted(own)


def spacing_status(st):
    """What `start`, `settings` and `init` print about the spacing: the preset in force, its name
    and one-line description as the learner reads them, and the settings of the learner's own that
    it leaves alone (`own`; empty for nearly everyone)."""
    cfg = (st or {}).get("config") or {}
    name = spacing_preset(cfg)
    return {
        "preset": name,
        "name": SPACING_PRESET_NAMES[name],
        "line": SPACING_PRESET_LINES[name],
        "own": spacing_own(cfg),
    }


def spacing_notice(cfg):
    """The one line that tells a learner from before the presets what their spacing now is (ADR
    0026): said once, at the close of the first round after the change."""
    name = spacing_preset(cfg)
    others = [SPACING_PRESET_NAMES[n].lower() for n in SPACING_PRESETS if n != name]
    return "Spacing is now %s: %s Say 'spacing %s' or 'spacing %s' to change it." % (
        SPACING_PRESET_NAMES[name],
        SPACING_PRESET_LINES[name][0].lower() + SPACING_PRESET_LINES[name][1:],
        others[0],
        others[1],
    )
