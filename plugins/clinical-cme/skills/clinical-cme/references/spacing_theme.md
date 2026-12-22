# Spacing: changing the theme

Blocks and themes: how a theme is set, changed and ended (§4.1). The spacing rules themselves are in
`spacing.md`. Section numbers are those of the old single `state_schema.md` (now an index of
these files), kept so that pointers stay stable; a § without a file name is a section of this file.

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
  `block.starts` is true ("New block: Nephrology & Electrolytes: … . Round 1 of 6"), so a learner
  who missed the close message can still change it before answering anything.
- **The learner's line.** "pick another" → `theme --work W --another`; an area named
  ("cardiology next", "switch to GI") → `theme --work W --set "<what they said>"`
  (`--set` takes a domain id, a name, or a part of one that fits one domain only; otherwise it
  stops and lists the domains). Publish the `files` like a settings change and send `say` ("New
  block: Gastroenterology & Hepatology: your choice. Round 1 of 6."; a short block says its own
  length). `theme --work W` alone
  writes nothing and prints the block, the proposal if a block has just ended, and `choices`
  (every domain, the proposal's ranking first) for "which areas are there?".

What the change does: the block the next round would have belonged to is replaced by a new block
of 6 (or a short block) on the new theme, at round 0, `chosen: "learner"`. At the end of a block that is simply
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
as old as the rest, `min_return_days` (21 days with Wide, `spacing_policy.md` §4.3; misconception > self > transfer > graded), then new topics by domain
weight. A topic still in its rest is never chosen. Every chosen item whose topic has an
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
