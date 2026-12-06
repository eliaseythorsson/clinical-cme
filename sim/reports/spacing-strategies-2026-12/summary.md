# Spacing strategies S0-S8 (#199): results for the owner's choice

## Read this first: what these numbers rest on

- **One synthetic learner, scripted.** A new learner on the default blueprint, default settings,
  one round a week, two graded items a round, with a scripted knowledge model; not real learners.
  The replay of a real ledger (#191's learner (i)) is run privately and is not here.
- **The fact-only gap rule is the engine's (#228).** Under S1-S8 (`fact_misses_to_cards` on)
  `save` opens no gap for a topic whose misses are all facts with the main decision right. The
  first version of this report imitated that with a sim-only examiner rule that dropped the gap
  whatever the decision; the engine's rule is narrower (a focused question or case scored 2 or
  less is a wrong decision and keeps its gap), so with it the same sub-topic comes back 2-8 points
  more often under S2-S8 than that version showed (S3 18% → 26%, S4 17% → 22%), the same disease
  up to 8 points more (S2 at 104 weeks 67% → 75%), and breadth, retention and cards moved by 0-2
  points (0.01 in what is known).
- **S5 is an approximation.** The engine cannot switch themed blocks off; S5 uses 1-round blocks
  with no theme share, and its short questions split 40% repeat / 60% new: more new ground than S4
  (40%) or S6 (50%), so part of S5's breadth comes from that share, not from dropping themes alone.
- **Cards are modelled generously.** Every item tested releases cards, and once a sub-topic has a
  card its fact share (25-60%) is held at the deck's recall (82-96%) for good. That props up what
  is known of anything touched even once, so it favours the wider strategies (longer ladders, more
  new ground): under a stricter card model "known at the end" would likely fall further for S5/S6.
- **Noise.** Across seeds "known at the end" spans 0.70-0.77 under every strategy, wider than
  the spread of the strategies' medians (0.72-0.76): differences of 0.01-0.02 there are not
  distinguishable. Medians are taken measure by measure, so a cell's counts (21 of 29) need not
  divide to its share.

The section from "# Scheduler simulation" down to "## How this was made" is the tool's own
`summary.md`, unchanged; everything else was written by hand from it.

# Scheduler simulation

52 and 104 weeks, one round a week; seeds 1, 2, 3, 4, 5, 6, 7, 8, 9, 10; medians over the seeds (skill 8.2.0).

| Strategy | Learner | Weeks | Same disease back within 8 wk | Same sub-topic back within 8 wk | Diseases touched 3 / 12 / 24 mo | Cards / week (deck: 15 new/day) | Card pull-backs | Known at the end (tested; gain) | Blueprint gain |
|---|---|---|---|---|---|---|---|---|---|
| S0 | synthetic | 52 | 76% (21 of 29; 61.5 returns) | 40% (22 of 56.5; 32 returns) | 6% / 20% / – | 6.4 (round budget 16) | 0 | 0.76 (+0.21) | 0.034 |
| S0 | synthetic | 104 | 73% (38 of 52; 110.5 returns) | 41% (41 of 100.5; 59.5 returns) | 6% / 20% / 36% | 6.4 (round budget 16) | 0 | 0.75 (+0.19) | 0.056 |
| S1 | synthetic | 52 | 79% (22.5 of 29; 61.5 returns) | 40% (22.5 of 56.5; 32.5 returns) | 6% / 20% / – | 6.3 (round budget 16) | 0 | 0.76 (+0.21) | 0.034 |
| S1 | synthetic | 104 | 73% (37.5 of 52; 109 returns) | 40% (39.5 of 101; 58 returns) | 6% / 20% / 36% | 6.4 (round budget 16) | 0 | 0.74 (+0.19) | 0.057 |
| S2 | synthetic | 52 | 77% (28.5 of 37; 54 returns) | 29% (19 of 64.5; 24.5 returns) | 8% / 26% / – | 6.4 (round budget 16) | 0 | 0.75 (+0.19) | 0.037 |
| S2 | synthetic | 104 | 75% (48.5 of 66.5; 92 returns) | 29% (33.5 of 116.5; 45.5 returns) | 8% / 26% / 46% | 6.4 (round budget 16) | 0 | 0.73 (+0.19) | 0.064 |
| S3 | synthetic | 52 | 73% (28.5 of 39.5; 51 returns) | 26% (17 of 66; 22 returns) | 8% / 27% / – | 6.4 (round budget 16) | 0 | 0.74 (+0.19) | 0.036 |
| S3 | synthetic | 104 | 71% (45.5 of 65; 84 returns) | 25% (30 of 120; 41 returns) | 8% / 27% / 45% | 6.4 (round budget 16) | 0 | 0.73 (+0.18) | 0.062 |
| S4 | synthetic | 52 | 48% (22.5 of 46.5; 34 returns) | 22% (15 of 70; 19.5 returns) | 11% / 32% / – | 6.4 (round budget 16) | 4.5 | 0.74 (+0.19) | 0.037 |
| S4 | synthetic | 104 | 42% (34 of 78.5; 51 returns) | 19% (23 of 122; 30.5 returns) | 11% / 32% / 55% | 6.4 (round budget 16) | 14 | 0.73 (+0.18) | 0.063 |
| S5 | synthetic | 52 | 27% (16 of 59; 25.5 returns) | 18% (13.5 of 74.5; 15.5 returns) | 13% / 41% / – | 6.5 (round budget 16) | 0 | 0.73 (+0.18) | 0.040 |
| S5 | synthetic | 104 | 22% (24 of 111; 38.5 returns) | 16% (22 of 135.5; 29 returns) | 13% / 41% / 77% | 6.4 (round budget 16) | 0 | 0.72 (+0.18) | 0.067 |
| S6 | synthetic | 52 | 31% (18 of 56; 21 returns) | 15% (11 of 77; 13 returns) | 13% / 39% / – | 6.4 (round budget 16) | 3 | 0.73 (+0.18) | 0.040 |
| S6 | synthetic | 104 | 30% (26 of 84; 36 returns) | 17% (20.5 of 128.5; 24.5 returns) | 13% / 39% / 58% | 6.4 (round budget 16) | 9 | 0.73 (+0.18) | 0.065 |
| S7 | synthetic | 52 | 56% (23 of 41; 42.5 returns) | 28% (18 of 65.5; 23.5 returns) | 8% / 28% / – | 6.4 (round budget 16) | 3 | 0.75 (+0.20) | 0.037 |
| S7 | synthetic | 104 | 51% (35.5 of 68.5; 70 returns) | 25% (28.5 of 113; 41 returns) | 8% / 28% / 48% | 6.4 (round budget 16) | 12.5 | 0.74 (+0.18) | 0.061 |
| S8 | synthetic | 52 | 48% (22.5 of 46.5; 34 returns) | 22% (15 of 70; 19.5 returns) | 11% / 32% / – | 6.4 (round budget 16) | 0 | 0.74 (+0.19) | 0.037 |
| S8 | synthetic | 104 | 42% (32.5 of 76.5; 51 returns) | 19% (23 of 120; 31 returns) | 11% / 32% / 53% | 6.4 (round budget 16) | 0 | 0.73 (+0.18) | 0.061 |

- **S0** (Today's rules (baseline)): The engine's defaults: ladder 1-3-7-16-35-90 days, 3-day minimum return, 12-round themed blocks at 60/25/15; a struggling card only opens a candidate gap.
- **S1** (Fact misses go to cards): A topic whose misses are all facts keeps its rung: the fact goes to the deck instead of the topic coming back (#196). Everything else as today.
- **S2** (S1 + longer ladder): S1, with the ladder 14-30-60-120-240-365 days and nothing back sooner than 14 days: a scenario waits at least two weekly rounds, a well-known one up to a year.
- **S3** (S2 + nearness): S2, and a test pushes its neighbours back: same sub-topic 1.0, same disease 0.6, same domain 0.2, up to 21 days, fading over 28 days (#198).
- **S4** (S3 + short blocks 40/20/40, card pull-back): S3 in 6-round themed blocks at 40% theme, 20% repeat, 40% new ground (wildcard); a struggling card brings its topic back up to 14 days sooner (#197).
- **S5** (S3 without themes): S3 with the theme's share of the short questions at 0 (40% repeat, 60% wildcard) and 1-round blocks, so the case's area changes every round. The engine has no switch for 'no blocks': a block's case is always on its theme; this is the closest legal policy.
- **S6** (Aggressive (S4, 21 d to 18 months, 50% new)): S4 with the ladder 21-45-90-180-365-545 days, nothing back sooner than 21 days, and blocks at 30% theme, 20% repeat, 50% new.
- **S7** (Gentle (S4, 7 d to 6 months)): S4 with the ladder 7-14-30-60-120-180 days and nothing back sooner than 7 days.
- **S8** (S4 without card pull-backs): S4 with card_pullback_days 0: struggling cards stay in the deck and never bring their topic back sooner.

Same disease / sub-topic back: the share of the diseases (sub-topics) tested that came back within 8 weeks of an earlier test, with the counts and the returns one by one. Card pull-backs: topics whose due date a close moved earlier because of struggling cards (#197). Known at the end: the scripted learner's mean knowledge (0-1) of the sub-topics tested, a week after the last round, and its rise over what practice alone gave; blueprint gain: that rise summed over the sub-topics tested, per sub-topic of the blueprint (breadth and retention together). The JSON beside this file has every seed's run and the learner model.
## How this was made" is the tool's own
`summary.md`, unchanged; everything else was written by hand from it.

# Scheduler simulation

52 and 104 weeks, one round a week; seeds 1, 2, 3, 4, 5, 6, 7, 8, 9, 10; medians over the seeds (skill 8.2.0).

| Strategy | Learner | Weeks | Same disease back within 8 wk | Same sub-topic back within 8 wk | Diseases touched 3 / 12 / 24 mo | Cards / week (deck: 15 new/day) | Card pull-backs | Known at the end (tested; gain) | Blueprint gain |
|---|---|---|---|---|---|---|---|---|---|
| S0 | synthetic | 52 | 76% (21 of 29; 61.5 returns) | 40% (22 of 56.5; 32 returns) | 6% / 20% / – | 6.4 (round budget 16) | 0 | 0.76 (+0.21) | 0.034 |
| S0 | synthetic | 104 | 73% (38 of 52; 110.5 returns) | 41% (41 of 100.5; 59.5 returns) | 6% / 20% / 36% | 6.4 (round budget 16) | 0 | 0.75 (+0.19) | 0.056 |
| S1 | synthetic | 52 | 78% (22 of 29; 63.5 returns) | 38% (22 of 58.5; 32 returns) | 6% / 20% / – | 6.4 (round budget 16) | 0 | 0.75 (+0.20) | 0.035 |
| S1 | synthetic | 104 | 74% (38 of 52; 112 returns) | 40% (40.5 of 103.5; 57 returns) | 6% / 20% / 36% | 6.4 (round budget 16) | 0 | 0.74 (+0.19) | 0.057 |
| S2 | synthetic | 52 | 74% (27 of 37; 52.5 returns) | 25% (17 of 67.5; 21.5 returns) | 8% / 26% / – | 6.4 (round budget 16) | 0 | 0.74 (+0.19) | 0.037 |
| S2 | synthetic | 104 | 67% (43 of 63.5; 89 returns) | 24% (28.5 of 119.5; 37 returns) | 8% / 26% / 44% | 6.4 (round budget 16) | 0 | 0.73 (+0.18) | 0.062 |
| S3 | synthetic | 52 | 74% (29 of 38.5; 50 returns) | 18% (13 of 72; 15.5 returns) | 8% / 27% / – | 6.4 (round budget 16) | 0 | 0.74 (+0.19) | 0.038 |
| S3 | synthetic | 104 | 72% (47 of 65.5; 87.5 returns) | 20% (24.5 of 125.5; 30.5 returns) | 8% / 27% / 45% | 6.4 (round budget 16) | 0 | 0.73 (+0.18) | 0.064 |
| S4 | synthetic | 52 | 45% (21.5 of 48; 32.5 returns) | 17% (12.5 of 72.5; 15.5 returns) | 10% / 33% / – | 6.4 (round budget 16) | 5 | 0.73 (+0.19) | 0.039 |
| S4 | synthetic | 104 | 38% (31 of 77.5; 48 returns) | 16% (20.5 of 126; 25 returns) | 10% / 33% / 54% | 6.4 (round budget 16) | 12.5 | 0.73 (+0.18) | 0.064 |
| S5 | synthetic | 52 | 26% (15 of 59; 24.5 returns) | 13% (10 of 75.5; 12 returns) | 13% / 41% / – | 6.4 (round budget 16) | 0 | 0.73 (+0.18) | 0.041 |
| S5 | synthetic | 104 | 19% (21 of 111; 36 returns) | 12% (16 of 138.5; 22.5 returns) | 13% / 41% / 77% | 6.4 (round budget 16) | 0 | 0.72 (+0.17) | 0.069 |
| S6 | synthetic | 52 | 29% (16 of 55.5; 20 returns) | 12% (9.5 of 79; 11.5 returns) | 13% / 39% / – | 6.5 (round budget 16) | 3.5 | 0.73 (+0.18) | 0.041 |
| S6 | synthetic | 104 | 33% (28 of 86.5; 34 returns) | 13% (17 of 132; 21 returns) | 13% / 39% / 60% | 6.4 (round budget 16) | 10 | 0.73 (+0.18) | 0.066 |
| S7 | synthetic | 52 | 59% (25 of 40.5; 45 returns) | 22% (14.5 of 67; 20 returns) | 8% / 28% / – | 6.5 (round budget 16) | 2.5 | 0.74 (+0.20) | 0.038 |
| S7 | synthetic | 104 | 53% (37 of 68.5; 67.5 returns) | 23% (26 of 113; 35 returns) | 8% / 28% / 48% | 6.4 (round budget 16) | 9.5 | 0.74 (+0.19) | 0.061 |
| S8 | synthetic | 52 | 44% (20.5 of 46.5; 30 returns) | 14% (10.5 of 74; 13.5 returns) | 10% / 32% / – | 6.4 (round budget 16) | 0 | 0.73 (+0.19) | 0.039 |
| S8 | synthetic | 104 | 39% (31 of 77; 45.5 returns) | 15% (19 of 127.5; 22.5 returns) | 10% / 32% / 53% | 6.4 (round budget 16) | 0 | 0.73 (+0.18) | 0.066 |

- **S0** (Today's rules (baseline)): The engine's defaults: ladder 1-3-7-16-35-90 days, 3-day minimum return, 12-round themed blocks at 60/25/15; a struggling card only opens a candidate gap.
- **S1** (Fact misses go to cards): A topic whose misses are all facts keeps its rung: the fact goes to the deck instead of the topic coming back (#196). Everything else as today.
- **S2** (S1 + longer ladder): S1, with the ladder 14-30-60-120-240-365 days and nothing back sooner than 14 days: a scenario waits at least two weekly rounds, a well-known one up to a year.
- **S3** (S2 + nearness): S2, and a test pushes its neighbours back: same sub-topic 1.0, same disease 0.6, same domain 0.2, up to 21 days, fading over 28 days (#198).
- **S4** (S3 + short blocks 40/20/40, card pull-back): S3 in 6-round themed blocks at 40% theme, 20% repeat, 40% new ground (wildcard); a struggling card brings its topic back up to 14 days sooner (#197).
- **S5** (S3 without themes): S3 with the theme's share of the short questions at 0 (40% repeat, 60% wildcard) and 1-round blocks, so the case's area changes every round. The engine has no switch for 'no blocks': a block's case is always on its theme; this is the closest legal policy.
- **S6** (Aggressive (S4, 21 d to 18 months, 50% new)): S4 with the ladder 21-45-90-180-365-545 days, nothing back sooner than 21 days, and blocks at 30% theme, 20% repeat, 50% new.
- **S7** (Gentle (S4, 7 d to 6 months)): S4 with the ladder 7-14-30-60-120-180 days and nothing back sooner than 7 days.
- **S8** (S4 without card pull-backs): S4 with card_pullback_days 0: struggling cards stay in the deck and never bring their topic back sooner.

Same disease / sub-topic back: the share of the diseases (sub-topics) tested that came back within 8 weeks of an earlier test, with the counts and the returns one by one. Card pull-backs: topics whose due date a close moved earlier because of struggling cards (#197). Known at the end: the scripted learner's mean knowledge (0-1) of the sub-topics tested, a week after the last round, and its rise over what practice alone gave; blueprint gain: that rise summed over the sub-topics tested, per sub-topic of the blueprint (breadth and retention together). The JSON beside this file has every seed's run and the learner model.
## How this was made

`python3 sim/schedule_sim.py --strategy S0 … --strategy S8 --seeds 1-10 --weeks 52,104 --out
sim/reports/spacing-strategies-2026-12` (issue #199; about a minute), then the hand-written
sections added around the tool's output; rerunning it reproduces the JSON and the tool's section
byte for byte. Learner: the
synthetic weekly learner only (a new learner on the default blueprint, default settings, one round
a week, two graded items a round); the replay of a real ledger is run privately and is not here.
Seeds 1-10, medians; across the seeds "diseases touched by 12 months" spreads over 2-7 points
(S6 more: 35-44%), and "known at the end" stays within 0.70-0.77 for every strategy.

Two choices of the scripted examiner and learner that the strategies rest on (both in
`sim/schedule_sim.py`):

- **Cards carry facts.** Every item releases its cards (one more for a fact miss) and, once a
  sub-topic has a card, the fact share of that sub-topic (25-60%) is held at the deck's recall for
  it (82-96%) instead of fading. That was already the model (#195) and is the same for every
  strategy; it is what lets a longer ladder lose little. It is generous: one card holds all the
  facts of its sub-topic, and cards never retire.
- **The scripted examiner writes a gap for every score of 2 or less**, and under S1-S8 the
  engine drops it where the misses were facts only with the main decision right (#228; in the
  script, an MCQ answered right with a fact miss): such a fact goes to cards, not to a retest.

## What each strategy did (one line each)

- **S0, today:** three of every four diseases tested come back within 8 weeks; a fifth of the
  blueprint seen in a year, a third in two.
- **S1, fact misses to cards:** no change on its own: with weekly rounds and a 1-3-7-day bottom
  of the ladder, a reset and a kept rung both mean "next week".
- **S2, longer ladder:** sub-topics come back less often (29% vs 40%), a quarter more of the
  blueprint reached, at the cost of 0.01-0.02 in what is known of the sub-topics tested.
- **S3, nearness:** the same sub-topic back within 8 weeks falls a little more (26%), but the same
  disease still comes back three times in four: the 12-round themes keep the learner in one area.
- **S4, short blocks 40/20/40 + card pull-back:** the same disease back falls from 73% to 48%, a
  third of the blueprint in a year and over half in two; about 5 topics a year pulled back by
  struggling cards.
- **S5, S3 without themes (approximated):** the widest: about a quarter of diseases back within 8
  weeks, 41% of the blueprint in a year and 77% in two, the highest blueprint gain; what is known
  of what was tested is level with S6 in a year (0.73) and the lowest in two (0.72); the case's
  area changes every round.
- **S6, aggressive:** nearly as wide as S5 in a year (39%) with the blocks kept, sub-topic
  returns as rare as S5's (15-17%), but less than S5 in the second year (58% vs 77%); what is
  known of what was tested is 0.01 below S4 in a year and level in two (0.73).
- **S7, gentle:** between S3 and S4: 56% of diseases back within 8 weeks, 28% of the blueprint in
  a year; keeps as much of what was tested as S2 does (0.75 / 0.74).
- **S8, S4 without card pull-backs:** within two points of S4 on every measure: in this model
  the pull-backs cost little and show no gain.

**Cards** are about 6.4 a week under every strategy (round budget 16 cards, deck 15 new a day), so
the card load does not choose between them. **Retention** falls only a little as the spread widens
(known at the end 0.76 → 0.72-0.74), while the blueprint gain, which counts both, rises (0.034 →
0.037-0.040 in a year; 0.056 → 0.061-0.067 in two): wider is not bought with forgetting in this
model, within the caveat above that cards hold facts generously.

## Recommendation (for the owner's choice)

**The choice of default is between S4 and S6, and the numbers alone lean to S6.** S6 is ahead of
S4 on breadth and blueprint gain and level on what is known at two years; it is 0.01 behind in a
year, within the noise:

| | Same disease back within 8 wk | Touched 12 / 24 mo | Known at the end (52 / 104 wk) | Blueprint gain (52 / 104 wk) | Cards / week |
|---|---|---|---|---|---|
| S4 | 48% | 32% / 55% | 0.74 / 0.73 | 0.037 / 0.063 | 6.4 |
| S6 | 31% | 39% / 58% | 0.73 / 0.73 | 0.040 / 0.065 | 6.4 |

The case for S4 as the default rests on caution about the model, not on these numbers: the
generous card model favours longer gaps, so part of S6's free breadth may be the model's; S6's
21-day minimum keeps a missed scenario away for at least three weekly rounds; and S4 is the smaller
step from today's rules. The case for S6 is that it is the better strategy on everything this
simulation measures but one, and on that one by a margin the seeds do not separate. The owner
chooses; the builder's proposal and the alternative are:

- **Proposed: default S4** (fact misses to cards; ladder 14-30-60-120-240-365 days, nothing back
  sooner than 14 days; nearness 1.0/0.6/0.2, up to 21 days over 28; 6-round blocks at 40% theme,
  20% repeat, 40% new; card pull-back 14 days). It cuts the weekly learner's returns to the same
  disease from 76% to 48% and to the same sub-topic from 40% to 22%, reaches 32% of the blueprint
  in a year and 55% in two (S0: 20% and 36%), keeps themed blocks (ADR 0003) and costs 0.02
  of what is known of the topics tested. The pull-back is kept although S8 shows no gain in this
  model: it is cheap (5-7 topics a year) and it is the only way a struggling deck reaches the
  questions.
  - Presets: **Focused: S7** (7 days to 6 months, same blocks), for a learner preparing for an
    exam in one area or who wants a scenario back sooner: more returns (56% of diseases within 8
    weeks), the most kept of what was tested among S2-S8 (0.75, level with S2), 28% of the blueprint in a year.
    **Balanced: S4**, the default. **Wide: S6** (21 days to 18 months, 50% new), for a learner who
    wants to cover the whole field: 39% of the blueprint in a year, under a third of diseases back
    within 8 weeks, blocks kept.
- **Alternative: default S6**, with the same presets (focused S7, balanced S4, wide S6 as the
  default), if the owner trusts the model's verdict on retention.
- **Either way**, the rule these numbers rest on (no gap for a fact-only miss with the decision
  right) is now the engine's (#228), under the same `fact_misses_to_cards` switch.
- **Not recommended as a preset now: S5.** It is the widest of all, but the engine has no switch
  that turns themed blocks off (a block's case is always on its theme); S5 is an approximation
  with 1-round blocks and no theme share. If the owner wants a "no themes" preset, it needs that
  switch first; S5 then shows what it would give.
- **Nearness weights (S3) and the 21/28-day numbers** were chosen as: same sub-topic counts as the
  same scenario (1.0), same disease shares most of a scenario (0.6), same domain only loosely
  (0.2); 21 days is three weekly rounds, 28 days is the 4-week window in which a neighbour's test
  still matters. S3's effect is small on sub-topics (29% → 26%) and swamped on diseases while the
  12-round themed blocks stand; with S4's shorter blocks the two together do most of the work.
