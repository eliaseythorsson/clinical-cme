# Spacing rules

How `save` and `close` decide when a topic returns: the ladder, blocks and themes (§4.1), evidence
depth (§4.2), the spacing policy and its settings (§4.3), and the caps that keep the ledger small
(§5). Section numbers are those of the old single `state_schema.md` (now an index of these files),
kept so that pointers stay stable; a § without a file name is a section of this file.

## 4. Spacing rules (applied by `save` and `close`)

The numbers below (three days, the steps of the ladder, twelve-round blocks) are the **base**'s;
the learner's spacing preset changes them (Wide, the default: 21 days' rest, the ladder 21 to 545
days, six-round blocks): §4.3.

Mastery per topic is the mean of its items' scores this round, after confidence rules:

- MCQ correct but marked **guess** → counts as at most 3.
- MCQ wrong but marked **sure**, or a case or focused question scoring ≤ 2 marked **sure** → a **confident error**
  (misconception): step resets to 0 and a gap with source `misconception` is added.

| Mastery | Step (`intervals_days` index) |
|---|---|
| ≥ 4 | advance one |
| 2.5–3.5 | hold |
| ≤ 2 | reset to 0 |

**Fact misses** (with `config.spacing.fact_misses_to_cards` true, §4.3: on in every preset, off
in the base; issue #196). When every error record on the topic's items this round is `category: knowledge` with
`knowledge_type` `missing`, `numeric` or `outdated` (at least one, and every item without an
error record answered well: an uncoded miss is not known to be a fact), the topic **keeps its
step** whatever the mastery: no advance, no reset. Its interval is that step's when the main
decision of every item was right, and the step below's when one was wrong because of the fact:
the topic comes back sooner, from its rung, without the few-day repeat of a reset. The main decision is an
MCQ's `correct`; for a focused question or the case, the examiner's score of 3 or more (the
grading tables give 3 only to the right decision; `graded` where the learner set the score). A
confident error, `misapplied`, and every other category schedule as above. Such a topic, the
main decision right or wrong, **opens no gap** (issue #228) unless an item on it is a basis
question or a confident error: `save` drops a gap the round writes on it with source `graded`
(with a warning; a `transfer` gap and the learner's `self` report are kept) and its items' cards
are released as gap cards (`from_gap`, queued first); an open gap on it stays open. `save` and `close` report `"fact_miss": "decision_right"` or
`"decision_wrong"` for such a topic. A gap a ledger opened before the switch, from fact misses
alone, is turned into cards and closed once by the fact-gap pass
(`backfill --gaps`, #205, `backfill.md`).

**No topic returns sooner than three days** (`min_return_days`; 21 with Wide), whatever the
step, the answer or the calibration (with the base's intervals: a miss, a confident error and a topic held at step 0 all return
after three days). The day after a round the learner still holds the feedback in short-term
memory: a re-test then is answered from the explanation just read, so it shows little about
what will be kept and adds little to it, and a topic stuck at 3/5 filled every round. `start`
applies the same rest to ledgers written before this rule (a topic tested in the last two days
is not chosen, even if its stored due date has passed); only `--allow-repeat` overrides it.

**Drill-down limit.** Coming back to a topic round after round because it was missed is limited,
so that a block stays on its theme and one weak point does not fill the rounds:

- The plan never puts a topic in a third round in a row: a topic that was in both of the last two
  recorded rounds is left out of the next one, due or not, with an open gap or not (again only
  `--allow-repeat` overrides it). It is eligible again the round after.
- In the block's theme a missed topic comes back after the three-day rest, once. A theme topic
  missed on its second round of the block (in a row or not), or on any later one, waits at
  least seven days (the pause), and the plan does not bring it back before that date by any
  route (a gap awaiting its retest, a revisit when the theme runs out), as with the learner's
  stop. A good answer is not paused. The rounds counted are those recorded in the current
  block (each session's `block`); a new block, also on the same theme, counts afresh.
- Outside the theme a miss gets one targeted retest (its gap, after the rest). If the topic is
  not answered well then either, it waits at least seven days, and so after every further miss
  until its domain is the theme: no short returns outside the theme. When its domain becomes
  the theme (the next block, or the learner changing the theme), an open gap of a topic last
  tested under another theme is ready for a retest at once, whatever is left of that wait.

"Not answered well" is the bar a retest must clear: below 4, or overconfident, or a confident
error. A good answer is never delayed by this. Where the limit lengthened an interval, `save`
and `close` report `"drilldown_limit": true` for the topic. The theme that counts is that of
the block the round was recorded in (the session's `block`), also when the round is reflected
on later.

Self-assessment, with comfort *c* for the topic:

| Condition | Label | Effect |
|---|---|---|
| c − mastery ≥ 2 | overconfident | do not advance; back after 3 days |
| mastery − c ≥ 2 and mastery ≥ 4 | underconfident | advance, but halve the interval (never under 3 days) |
| otherwise | aligned | none |
| no rating | not_rated | none |

**What the learner sets.** A learner-set score is used as given: it replaces the examiner's
score in the topic's mastery, and no confidence rule is laid over it (no cap for a guess, no
confident error, so no misconception gap). Calibration and the Brier score still compare the
confidence with what the examiner graded. A gap the learner closes is removed with **no
retest**, not even a light one: it is the learner's call, and a retest they did not want
would undo it. The topic itself keeps the due date its score gave it, so the subject still
returns as an ordinary repeat. `override` after the close schedules the topic again from the
round's date exactly as `close` does with that score (`round_forms.md` §3.1): drill-down limit, gaps and all. It
leaves the schedule alone when the topic has been tested again since, and always sets the
prepared round aside (it is never content-neutral: a score moves the topic's step and due date,
a closed gap takes its retest out of the plan). A gap closed after the close is an amendment
of the round that is the latest on its topic; a gap no round of the period owns is closed
outright and listed in the session named.

**The learner's stop** ("I know this, stop bringing it back"; issue #75) is one more amended
input of a round. The item gets the learner's score (5 unless named), every open gap on the
topic is closed by the learner (`closed_by: learner`, `stop: true`; also one the same round
opened), and the topic goes to the last step of the ladder with that interval (545 days with
Wide, §4.3), whatever the score, the drill-down limit, a self-reported gap or the calibration
would have said. The topic is marked `stopped` and is not revisited in its theme before that
date; tested again after it, the mark goes. No topic is retired for good. Said after the close
(`override --stops`), the stop is an amendment of the round that is the latest on the topic
(the score stays on the round it was said on); where no round of the period is, the topic is
stopped outright from the day it was said, and the stop is listed in that round. The review
counts stops apart (`learner_overrides.stops`). A position note said with it goes into
`positions` (`state_layout.md` §1).

A self-reported gap caps the interval at 7 days. Comfort ratings feed `domain_self_ratings`
(rolling, weighted 2:1 toward history), which weight how often new topics from each domain are
sampled (rating 1→1.6, 2→1.3, 3→1.0, 4→0.8, 5→0.6, times blueprint weight, times emphasis,
divided by how often the domain appeared in the last ten sessions).

The rating is **corrected for overconfidence** when the weight is worked out: once a domain has
tested topics, the rating used is the lower of the stored rating and the mean current mastery of
those topics, rounded down. So a 5/5 over answers averaging 3 counts as 3 and does not reduce
the domain's share; a 5/5 over answers averaging 4.6 counts as 4. A low rating always counts as
given, and so does a rating for a domain with nothing tested yet. The stored rating stays the
learner's own, so the progress review can still compare it with performance. Reason: physicians'
self-assessment agrees poorly with measured performance, and worst where performance is weakest,
so an unchecked "comfortable" would steer questions away from exactly the domains that need them.

**Blocks.** Rounds run in blocks of 12 on one domain, the theme (`docs/adr/0003`); a domain with
fewer than four blueprint topics gets a short block of two rounds per topic (three topics, six
rounds; `length` says which). `block` is
the current block: `round` counts the rounds recorded in it (`save` adds one; a
reflection does not), `chosen` is `auto` or `learner` (§4.1). `blocks` keeps the finished ones. A
ledger with no `block` (new, or written before blocks) or with a finished one gets its next
block when the next round is recorded: nothing else in the ledger changes, so history, gaps and
due dates carry over. The theme is proposed without chance: each domain with at least one
blueprint topic is scored as its weight for new material (above), times its measured weakness,
raised by 10% per open gap (to 50%), times how long it has been without a block (a quarter
straight after its own, full again after four others; never a theme counts in full); the highest
score wins, ties by blueprint order, and never the theme just finished. The measured weakness is
read off the mean current mastery of the domain's tested topics: 1.5 at a mean of 2.5 or below,
1.0 at 3.5, 0.7 at 4.5 or above, linear between; a domain with nothing tested counts 1.0. Weight
still leads (Pulmonary at 1.0 and a mean of 3.5 stays ahead of Endocrinology at 0.6 and 2.5), but
a clearly weaker lighter domain overtakes (Endocrinology at 2.5 over Pulmonary at 4.5).

**One code per area.** A ledger whose blueprint lists one area under two codes with the same
name (the default blueprint used to list "Emergencies / Toxicology" as `TOX` and as `EMRG`) is
brought to one when it is read (`migrate_domains`): the topics keep their ids and join the first
code, the higher weight stands, and the ratings, emphasis, block, blocks and session entries name
the first code. A self-rating or emphasis given for both keeps the one asking for more practice
(the lower rating, the higher emphasis). Every topic record then takes its domain from the
blueprint. The old code still names the area (`theme --set EMRG`, `--domain EMRG`). In the
markdown blueprint an area is a `##` heading; its code is that of its first topic. Each session entry keeps its `block` (`theme`,
`round`, `length`).

In a block the case is always on the theme, and the short questions are shared 60% theme, 25%
due repeats, 15% wildcard. The shares are met over the block, not in each round (round `n` gets
what the first `n` rounds are owed less what the earlier ones got), so three short questions are
2 theme + 1 repeat in most rounds and a wildcard takes a slot in five of the twelve.

**A large backlog.** While six or more topics are overdue (their date has come, as `status`
counts `due_count`), repeats take 40% and the theme 45%; the wildcard keeps its 15%. The theme
hands the repeats, in each round, what 15% of the short questions owes the first `n` rounds
(rounded up, so the first round of a backlog gains a repeat at once) less what it owed the first
`n − 1`; with three short questions that is one more repeat every other round. Below six the
shares are 60/25/15 again from the next round. The wildcard's slots are the same either way. The
plan's `block` then carries `backlog` (`overdue`: the count, `shares`); the learner is not told.

Each plan item says which `share` it fills:

- `theme`: a theme topic that is due or has a gap ready for its retest, then an untested theme
  topic, then the theme topic tested longest ago (`reason_code: revisit`: another decision point
  of it), then the domain alone (`new_in_domain`) while the theme has an untested topic left for
  the author to choose; otherwise a short question's slot goes to whatever the ledger has, and the
  case stays on the theme, on its topic tested longest ago though it is still resting (`revisit`;
  not one drilled, paused or stopped, nor the last round's case while another is there). The last theme slot goes to an untested topic
  first when the round has nothing new yet. The case is not on the topic of the last round's
  case while the theme has another to give.
- `repeat`: the most urgent due topic or gap outside the theme, then inside it. With nothing
  waiting the slot goes to the theme.
- `wildcard`: an untested topic outside the theme, by domain weight.

Short questions on the theme share the case's domain but are still unrelated to its topic. The
plan's `block` holds `theme`, `name`, `round` (this round's number), `length`, `starts`, `mix`
(`backlog` too while the backlog is large) and `line`, the one thing the learner is told: "Block: Gastroenterology & Hepatology, round 4 of
12". `open`, `start` and `prepare` print it too. A one-off `--domain` round ignores the
theme (`mix` is null) and still counts as a round of the block. A prepared round is used only
for the round of the block it was planned for.

**Sub-topics** (two-level blueprint, issue #81): **the disease returns on schedule; the
sub-topic rotates and is recorded.** Spacing, the rest, the drill-down limit, blocks and the
theme all run on the topic (the disease), as above. When the plan has chosen a topic that has
sub-topics, it gives the item `subtopic` (`id`, `label`, `points`, `aspects`, `why`, `how`):
the gap's own sub-topic when the item retests an open gap that has one (`gap`: the exact point
comes back); otherwise a sub-topic not yet tested, in blueprint order (`untested`); otherwise
the weakest, by the score of its last round, then tested longest ago (`weakest`); never the
sub-topic of the last round on the disease while it has another. What a sub-topic has had is
counted from the recorded items that name it (`subtopic_status`: rounds, last date, last
score); nothing is stored for it. A focused question on a sub-topic with `aspects` gets as
`aspect_hint` the listed aspect furthest behind its share by importance. A gap takes the
sub-topic it names, else that of the round's items on its topic when they share one (a
confident error: the sub-topic of the item it was made on); a gap written again keeps it unless
the new one names another. The feedback links the sibling: `answer` and the grading form give
each item the other sub-topic of its disease answered last time (`sibling`,
`feedback_live.md` §4.2).

### 4.1 Changing the theme

The theme is proposed; the learner decides. Three places carry it:

- **The end of a block.** `save` and `close` of a block's last round print `next_block`:
  `finished`, the proposed `theme` and `name`, its `reason`, and `line`, which goes into the
  close message word for word: "Block finished: Cardiology. Next block: Nephrology &
  Electrolytes: mean 2.4 of 5 over 3 topics tested, 1 open gap, not yet a theme. To change it,
  say "pick another" or name an area." The reason is at the level of the domain (mean mastery,
  number of open gaps, when it last was a theme) and names no topic. Nothing is written for the
  proposal: if the learner says nothing, the next round starts that block.
- **The opening line of a block's first round.** `open`/`start` give `block.reason` while
  `block.starts` is true ("New block: Nephrology & Electrolytes: … . Round 1 of 12"), so a learner
  who missed the close message can still change it before answering anything.
- **The learner's line.** "pick another" → `theme --work W --another`; an area named
  ("cardiology next", "switch to GI") → `theme --work W --set "<what they said>"`
  (`--set` takes a domain id, a name, or a part of one that fits one domain only; otherwise it
  stops and lists the domains). Publish the `files` like a settings change and send `say` ("New
  block: Gastroenterology & Hepatology: your choice. Round 1 of 12."; a short block says its own
  length). `theme --work W` alone
  writes nothing and prints the block, the proposal if a block has just ended, and `choices`
  (every domain, the proposal's ranking first) for "which areas are there?".

What the change does: the block the next round would have belonged to is replaced by a new block
of 12 (or a short block) on the new theme, at round 0, `chosen: "learner"`. At the end of a block that is simply
another theme for the block about to start. In the middle of one, the current block ends where
it is and is kept in `blocks` with the rounds it had (a block changed before its first round is
not kept); the new block starts with the next round. Nothing else in the ledger moves: history,
gaps and due dates stay, and topics of the theme left behind come back as due repeats. A theme
left mid-block counts as having had its block when the next themes are proposed. `--another`
takes the next domain of the ranking and keeps the ones turned down in `block.declined` until
the block's first round is recorded, so asking again moves on and does not come back; after the
last one it starts from the top. Any domain with topics can be named; one with fewer than four
gets a short block, as when it is proposed. The prepared round is emptied (`prepared_round.md` §8).

When to run it: between rounds. At the opening line, before any answer: run `theme`, then
`start` again on the changed ledger (the first plan is discarded; nothing was recorded). Once
the learner has answered anything, finish the round on the theme it was planned on and run
`theme` on the ledger `close` wrote; say so in one line. A change run on the ledger read at the
start of a round in progress would be lost when `save` writes that round.

The rest of this paragraph is the order within those shares, and the whole rule for a `--domain`
round. Selection (the plan): due topics first (overconfident and misconception ahead, then most overdue,
then lowest mastery), then open gaps that no item has tested since they were written and that are
at least three days old (misconception > self > transfer > graded), then new topics by domain
weight. A topic tested in the last two days is never chosen. Every chosen item whose topic has an
open gap carries `retest_gap` (`id`, `gap`, `how`): the author writes the item on that decision
point and names the gap in the item's key header (`retests`), from where it reaches the round record. Every chosen item whose topic has a
position note in force carries `positions` (`notes`: `id`, `point`, `text`, `set`, `reopened`; `how`): no item is keyed on that point (`standards_positions.md` rule 12). Slots are filled case first, then focused questions,
then MCQs, so due topics and open gaps go to the formats that show reasoning. MCQs and focused
questions come from other domains than the case and are unrelated to it and to each other
(cross-references, shared significant words). In rounds of four or more items the last short
slot (the last MCQ, or the last focused question when there are no MCQs) is reserved for a new
topic; in smaller rounds whenever the previous session introduced nothing new
(`new_topics_per_round: 0` or `--no-new` disables this). Each focused item gets an
`aspect_hint`: the aspect tested least recently.

Open gaps: one per topic, each with an id (`G0007`; gaps from older ledgers are numbered at the
next `save`, and until then an item may name such a gap by its topic id). A new entry replaces
the old one and keeps its id, so its text must carry forward anything still unresolved. A gap
retires to `resolved` only when, in a later round, the items whose `retests` names it score ≥ 4
(after the confidence rules, so not a guess and not a confident error), the topic is not
overconfident, and no new gap is logged on the topic. A good answer on another point of the same
topic leaves the gap open and still waiting for its retest: the learner showed they know
something else, not that the missed point is fixed. A retest that falls short sets
`last_retested`; from then on the gap comes back with its topic's spacing. That holds too when
the examiner writes the gap again after the failed retest: the new text keeps the id and
`last_retested`, so a gap gets one targeted retest, not one per rewrite.

Review due: when `review_interval_days` has passed and at least three sessions were done, or
the interval plus 21 days has passed regardless. A snooze always wins.

### 4.2 Evidence depth

How far behind the recommendation the feedback on an item goes when it is answered well
(`evidence_depth.md`). Nothing is stored for it: the engine counts it from the items of
the recorded rounds (`sessions` and `previous`) each time.

- `in_a_row`: the number of items on the topic, counting back from the last round, that
  were answered well (mastery ≥ 4 as the schedule counts it, so a guessed MCQ is not; no
  misconception; a score the learner set counts as set), up to the first that was not.
- `level`: 1 `guidance` (0 in a row), 2 `studies` (1), 3 `design` (2–3), 4 `frontier` (4 or
  more).
- A focused question: at most one level beyond the level its own `aspect` of the topic has
  earned, counted the same way over the topic's focused questions on that aspect.
- An item that retests a gap, or whose topic has an open gap: level 1.
- An item on a sub-topic (§4, "Sub-topics") is counted over the items on that sub-topic only,
  and its aspect over that sub-topic's focused questions; an open gap on another sub-topic of
  the disease does not hold it at level 1 (a gap without a sub-topic does).
- The plan gives an item `depth` (`level`, `name`, `in_a_row`, `how`) only beyond level 1,
  with the focused question's `aspect_hint` as its aspect; `answer` gives the examiner the
  level for the topic and aspect the key header names. `config.evidence_ladder` false: neither.

### 4.3 The spacing policy

Every number in §4 and in the themed blocks is read through one **spacing policy** (the engine's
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
| `fact_misses_to_cards` | false | — | a topic whose misses are all facts keeps its step (§4, "Fact misses") |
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

## 5. Caps that keep the state small

`save`, `close` and `review` compact the state: at most 50 full sessions (older ones move to
`previous`, compact), 60 previous sessions, 8 history rows per topic, 40 resolved gaps, 6 reviews,
40 errata; gap text ≤ 400 characters, error elements ≤ 220, bias evidence ≤ 140. All-time figures
survive in `agg`. The verbatim detail is in the session documents, which are never compacted.
