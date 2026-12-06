# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The spacing policy (issue #194): every number that decides when a topic returns and how a
themed block shares out its rounds, read from the learner's settings, with the engine's constants
as the defaults. Planning, scheduling and the themed blocks read these numbers here and nowhere
else, so that a simulation (and later the learner's presets, #200) can vary them.

Where each number comes from (references/state_schema.md §4.3):

- `intervals_days`: the setting of that name (config.intervals_days), as before;
- every other field: config.spacing.<field>, an optional object a ledger need not hold. A field
  it does not name, or names with a value that does not fit (below its minimum, not a whole
  number, shares that do not name the three slots or do not add up to 100), reads as the default.

A new switch of the policy (fact-miss routing #196, card pull-back #197, nearness weights #198,
presets #200) is added in three places: a field of SpacingPolicy, its default in
`spacing_defaults` (a constant in constants.py where the number is the engine's), and its row in
SPACING_SETTINGS (how config.spacing gives it); then a row in state_schema.md §4.3.
"""

from dataclasses import dataclass, replace

from .constants import (
    BACKLOG_OVERDUE,
    BACKLOG_SHARES,
    BLOCK_LENGTH,
    BLOCK_SHARES,
    CARD_PULLBACK_DAYS,
    DEFAULT_CONFIG,
    DRILLDOWN_BLOCK_ROUNDS,
    DRILLDOWN_MAX_ROUNDS,
    DRILLDOWN_PAUSE_DAYS,
    FACT_MISSES_TO_CARDS,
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
        intervals_days=tuple(int(x) for x in DEFAULT_CONFIG["intervals_days"]),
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
# share of a round's short questions, "fraction" for a number from 0 to 1, or "switch" for
# true or false.
SPACING_SETTINGS = {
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


def _fraction(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1:
        return None
    return float(v)


def _whole(v, least):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or v < least:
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
    if sorted(given) != sorted(names):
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


def spacing_policy(st=None):
    """The spacing policy of ledger `st` (None: the defaults): its config.intervals_days and what
    its config.spacing names, the rest as spacing_defaults gives it."""
    policy = spacing_defaults()
    cfg = (st or {}).get("config")
    if not isinstance(cfg, dict):
        return policy
    changes = {}
    if cfg.get("intervals_days"):
        changes["intervals_days"] = tuple(int(x) for x in cfg["intervals_days"])
    own = cfg.get("spacing")
    if isinstance(own, dict):
        for name, least in SPACING_SETTINGS.items():
            if own.get(name) is None:
                continue
            if least == "switch":
                v = own[name] if isinstance(own[name], bool) else None
            elif least == "shares":
                v = _shares(own[name], getattr(policy, name))
            elif least == "fraction":
                v = _fraction(own[name])
            else:
                v = _whole(own[name], least)
            if v is not None:
                changes[name] = v
    return replace(policy, **changes) if changes else policy
