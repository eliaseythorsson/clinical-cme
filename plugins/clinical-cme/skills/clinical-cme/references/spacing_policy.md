# Spacing: the policy and its settings

Every number that decides when a topic returns, and the settings and presets that change it
(§4.3). The spacing rules themselves are in `spacing.md`. Section numbers are those of the old single `state_schema.md` (now an index of
these files), kept so that pointers stay stable; a § without a file name is a section of this file.

### 4.3 The spacing policy

Every number in `spacing.md` §4 and in the themed blocks is read through one **spacing policy** (the engine's
`spacing_policy`, issue #194). Planning, scheduling and the themed blocks read no spacing number
anywhere else. It is built in three layers, each over the one before:

1. **the base**: the engine's constants (`spacing_defaults`; the "Base" column below, and the
   ladder 1, 3, 7, 16, 35, 90 days), every ledger's spacing until the presets;
2. **the preset**, `config.spacing_preset` (issue #200, ADR 0026), a whole spacing configuration
   (`SPACING_PRESETS` in `spacing.py`) laid over the base; a missing or unknown value reads as the
   default, `wide`;
3. **the learner's own**: `config.intervals_days` for the ladder (its stored default, 1, 3, 7,
   16, 35, 90, or null: the preset's) and `config.spacing`, an optional object a ledger need not
   hold, for every field (its `intervals_days` is read only while `config.intervals_days` is the
   stored default: the way to keep that ladder as one's own). Each field
   it names wins over the preset, field by field; one it names with a value that does not fit
   reads as the preset gives it.

| Preset | Ladder (days) | `min_return_days` | `block_shares` (theme/repeat/wildcard) | `backlog_shares` | Simulated as (#199) |
|---|---|---|---|---|---|
| `focused` (Focused) | 7, 14, 30, 60, 120, 180 | 7 | 40/20/40 | 25/35/40 | S7 |
| `balanced` (Balanced) | 14, 30, 60, 120, 240, 365 | 14 | 40/20/40 | 25/35/40 | S4 |
| `wide` (Wide, the default) | 21, 45, 90, 180, 365, 545 | 21 | 30/20/50 | 15/35/50 | S6 |

Every preset also sets `block_length` 6, the nearness weights 1.0 / 0.6 / 0.2 with
`nearness_delay_days` 21 and `nearness_window_days` 28, `card_pullback_days` 14 and
`fact_misses_to_cards` true (so a fact-only miss opens no gap, #228); the other fields are the
base's. Each preset equals the simulation strategy named (`sim/strategies/`; a test holds them
equal). `start`, `settings` and `init` print `spacing`: `preset`, `name`, `line` (the one-line
description setup and the page show) and `own` (the settings of the learner's own the preset
leaves alone). `start` also prints `spacing_new`, the line that tells a learner from before the
presets once what their spacing now is (null for everyone else): it is set while the stored
ledger has no `spacing_preset`, which the first save writes. Due dates are not touched by a
change of preset: each topic is spaced by the new one from its next scheduling on.

| `config.spacing` field | Base | Least | What it sets |
|---|---|---|---|
| `min_return_days` | 3 | 0 | no tested topic and no open gap returns sooner (the rest above) |
| `overconfident_return_days` | 3 | 0 | an overconfident answer returns at most this soon |
| `self_gap_return_days` | 7 | 0 | a self-reported gap caps the interval at this |
| `drilldown_max_rounds` | 2 | 1 | no topic in more rounds in a row |
| `drilldown_pause_days` | 7 | 0 | the pause of a used-up drill-down |
| `drilldown_block_rounds` | 2 | 1 | rounds of the block on a theme topic before a miss is paused |
| `block_length` | 12 | 1 | rounds in a block (also what a stored block without a length reads as) |
| `block_shares` | theme 60, repeat 25, wildcard 15 | — | shares of a round's short questions in a block |
| `backlog_overdue` | 6 | 1 | overdue topics that make a large backlog |
| `backlog_shares` | theme 45, repeat 40, wildcard 15 | — | the shares while the backlog is large |
| `short_block_topics` | 4 | 1 | an area with fewer topics gets a short block… |
| `short_block_rounds` | 2 | 1 | …of this many rounds per topic |
| `nearness_subtopic` | 0 | 0 to 1 | how near two items on the same sub-topic are (CARD-03c, CARD-03c) |
| `nearness_disease` | 0 | 0 to 1 | …on the same disease (topic: CARD-03a, CARD-03c) |
| `nearness_domain` | 0 | 0 to 1 | …in the same domain (CARD-03, CARD-04) |
| `nearness_delay_days` | 0 | 0 | the most days a due date is pushed back by a near neighbour |
| `nearness_window_days` | 14 | 1 | the days over which a neighbour's test fades out |
| `fact_misses_to_cards` | false | — | a topic whose misses are all facts keeps its step (`spacing.md` §4, "Fact misses") |
| `card_pullback_days` | 0 | 0 | days a struggling card brings its topic's due date forward at a close (`deck.md` §5), a date the nearness delay leaves alone until the topic is tested again; 0: off |

Numbers are whole days or counts, at least the value in "Least"; the nearness weights are
numbers from 0 to 1; a switch is `true` or `false`. Shares are given as
`{"theme": …, "repeat": …, "wildcard": …}` (or a list of `[name, percent]` pairs) naming exactly
these three, whole percentages adding up to 100. `config.spacing` is a setting like any other
(`settings --config '{"spacing": {…}}'`): `settings` refuses a field it does not know or a value
that does not fit (one in a ledger edited by hand reads as the default), and a change to it can
change the plan, so it sets a prepared round aside (`prepared_round.md` §8).

**Nearness** (issue #198): how near two blueprint ids are is the weight of the deepest level
they share (`nearness` in `scheduling.py`). An id's **pull** is the most, over the ids tested, of
its nearness to one times how recent that test is (1 the same day, fading evenly to 0 after
`nearness_window_days`). A topic's own last test counts at `nearness_disease` (whichever
sub-topic it was on, the next item is on another: AF treatment tested lately holds AF back),
another topic's at `nearness_domain` when they share a domain. The plan reads a topic as due
`round(nearness_delay_days × pull)` days after its due date (the date stored, a gap's retest and
`status`'s count of overdue topics are not changed), and an untested topic's weight as new or
wildcard material is multiplied by `1 − pull`. When a topic comes, a tested sub-topic's pull
(its own test at `nearness_subtopic`, its siblings' at `nearness_disease`) ranks it before its
last score: the least held back first. All three weights at 0 (the base): no delay, no
down-weighting, the same sub-topic, every plan as in the base.

**New switches.** Later rules of the spacing design (#187: fact-miss routing #196, card pull-back
#197, nearness weights #198) add their numbers here: a field of the policy, its base value, its
row in `SPACING_SETTINGS` (`spacing.py`) and a row in this table; a preset that sets it names it in
`SPACING_PRESETS` and in the strategy it equals.
