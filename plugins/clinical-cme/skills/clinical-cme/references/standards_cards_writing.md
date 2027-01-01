# Rule 13. Cards: for whoever writes them

<!--if apart-->Part of rule 13 (`standards_cards.md`): the author's and the examiner's, not the checker's.<!--end-->

**Only new facts.** The plan's `card_facts` lists the fact keys the learner already has cards
for, grouped by subject (`{"levetiracetam": ["status-epilepticus/dose"]}` is
`levetiracetam/status-epilepticus/dose`). Before writing a card, look its key up there: a fact
the learner has gets no new card, even when this round touches it again. Use the same key for
the same fact (look under the subject first) rather than coining a near twin. A known fact may
stand as plain text in a new card's setting; it is never blanked again. A learner may hold an
older **statement** card (a key `<subject>/<setting>` in `card_facts`, such as
`gentamicin/endocarditis`): a fact one of its blanks already holds gets no card of its own, and a
fact it lacks gets one under the same `<subject>/<setting>` (its group). The lint cannot see what
a blank is about, so it only points at the fact keys under a known statement (a judgement call,
`standards_lint.md`); whether the statement already holds the fact is yours to check. The one
exception:
when the source you check now says something different from what that fact said (a new dose, a
changed threshold), write the card again under the **same** key with `update: yes`; it replaces
the learner's card, which restarts as new in their deck. A known key without `update: yes`, or
`update: yes` on a key the learner does not have, is a blocking problem; at `save` a repeat is
not released.

**Many short cards.** Split a regimen (dose per kg, maximum, route, frequency, infusion time,
trough, duration, interaction) into a card each, under one `<subject>/<context>`: the deck shows
one card of that group a day. A list gets a card per member that matters. The learner's older
statement cards (`<subject>/<setting>`, up to six blanks) stay as they are; none is written now.

**Caps.** At most `cards_per_round` in the plan for the round's items in all: the learner's
setting (40 by default, 20 with Economy usage; they may set from 1 to 100). Each card counts
**once**, one fact, one blank (the deck's new cards per day paces its reviews). Spread it over the items,
**gap items first**: an item that retests a gap (`retests` in its key header) or whose topic has
an open gap gets its cards before the others, then the rest go where a wrong answer would hurt
most. No item takes more than `card_caps` for its type (each type's share of the budget, with room
to give a gap item more). When the items touch more facts than the budget, leave out the ones that
matter least; never pad a round up to the budget. Rewrites and the learner's own requests do not
count. **Flashcards off**: `cards_per_round` and `card_caps` are 0 when the learner turned
flashcards off; write no cards and no `## Cards` section (a card is then a blocking problem).

<!--if one_figure-->**One figure with Economy** (#232). When the plan's `figures.round` is set (Economy), the
round has one figure in all, and the visual cards share it with the kits' Figures findings (rule 8,
`standards_kits_figures.md`): findings and `visual:` lines together at most `figures.prepared`. **A finding
the feedback teaches comes first**: mark a card `visual` only when the Figures sections hold no
finding, and then one card, the one whose image teaches most. More is a warning: the checker finds
a figure for the findings first and then the visual cards in kit order (the questions' kit, then
the case's) up to the cap, and none for the rest. At `save` the feedback's figure (one the examiner
found after the answers included) comes first; a card keeps its figure only when the feedback gave
none, a gap card's first, and the others are released without theirs. With Full usage visual cards
are not capped.<!--end-->

`cme.py keys` and `finish-prepare` block a card that is malformed (a key that is not a fact key,
a statement key included; no blank, or more than one; more than two sentences in `cloze`; a
`context` that holds a blank or runs over three sentences; a `status` line included; a `(not in …)` mark in `source` that does not name the card's
`guideline` tag or stands on a card with `guideline: none`),
names no item of its kit, lacks its item's topic among its tags, lacks or misnames its
`guideline` (with the plan), goes over its item's cap, repeats a fact key, or repeats one of the
plan's `card_facts` without `update: yes`; and a rewrite whose fact key the plan does not list,
that is not marked `update: yes` (a card split from a listed statement is the exception: it is a
new card, and `update: yes` on it is the problem), or (a changed source) that does not cite the tag in force.
They name the file, the key and the card's number, never its text.<!--if apart-->
`finish-prepare` then counts the checker's verdicts and sends the checker back once for a card
without one; `save` releases only the `verified`.<!--end-->
