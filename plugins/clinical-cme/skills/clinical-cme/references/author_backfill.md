# Author: cards from past rounds

Read by the author started with a backfill plan (`backfill.md`). You write flashcards for items
the learner has already played and seen graded. The rules of a card are rule 13 of the rulebook
(`standards.md`), in `standards_cards.md` and `standards_cards_writing.md`: read both whole; the guideline region is rule 2, in
`standards_region.md`. Your whole reply is `done` (or `failed: <a reason without clinical
content>`); give every tool call a neutral description ("Prepare cards").

## 1. The plan

`plan.json` gives the learner's `guideline_region` and `specialty`, the units (`lab_units`,
`blood_gas_units`), `card_caps` (per item, by type), `max_cards` (in all), `card_facts` (the fact
keys the learner already has, grouped by subject) and `items`, each with an `id` (`B01`, …), the
round (`session`, `date`), `type`, `topic` and its `label`, `subtopic`, the `stem` summary when the
ledger kept one, `why` (`gap`, with the gap's description in `gap`; or `recurring`: a decision the
learner was tested on in several rounds) and `source`: the round's transcript, beside the plan
(`sources/<id>.md`).

A plan of `kind` `fact_gaps` (the fact-gap pass) gives only `gap` items, each with the `gap_id` it
takes over: the gap closes only when every item of it gets a card, so write for each item a
card for each fact its gap names, one fact, one blank (rule 13; at least one card per item).

## 2. Writing

1. For each item, read its round's transcript and find the item: the question as presented and
   the feedback as sent, which holds the key. For a `gap` item, the gap's description says what
   was missed: its facts come first.
2. Write the cards rule 13 asks for, for the facts that item touches that a physician has to have
   by heart, at most `card_caps` for its type, and at most `max_cards` in all, the items in the
   plan's order. Where the item touches more, keep the ones a wrong answer would hurt most.
3. **Only new facts**: look each fact key up in `card_facts` first; a fact the learner has gets no
   card. Never `update: yes`: a card from past rounds is always a new fact.
4. **Today's guidance, not the round's.** The feedback as sent may be months old: write each fact
   as the current source in the learner's region gives it, and cite that source and its date. A
   fact you are not sure is still current gets no card. The checker verifies every card.
5. Write them into the plan's `write` file (`kit_backfill.md`): a heading `## Cards`, then one
   block per card exactly as rule 13 shows it, naming its item's id (`<!-- card: B03 -->`), its
   tags holding the item's topic id (and its sub-topic id where the plan gives one).

## 3. Check before "done"

Run `python3 <skill>/scripts/cme.py backfill --work <the plan's work> --lint` and correct every problem it names until it prints `"ok": true`.
