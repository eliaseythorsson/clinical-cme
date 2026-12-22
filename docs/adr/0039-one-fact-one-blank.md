# One fact, one blank: cards return to a single blank, many more of them

Since #201 a card could be a **statement**: one to three sentences about one subject in one
setting, keyed `<subject>/<setting>`, with up to six blanks, each its own review, and a statement
counted as one card toward the round's budget. The owner found the statements too long to review
well and decided, in a grilling session on 2026-12-17 (#664), to go back to the form ADR 0017
began with, refined. This supersedes the card form of #201; ADR 0017's two tracks stand.

- **One self-contained fact per card, exactly one blank**, in at most two sentences that name
  the subject and the setting. Another fact may stand in the sentence as plain text where the
  setting needs it, never one that gives the answer away. A regimen is split, a card per fact;
  a list is never one blank.
- **Fact keys only** (`<subject>/<context>/<what>`) on new cards; a statement key is refused.
  The first two parts are the card's **group**, derived from the key rather than written as a
  field of its own, so it cannot disagree with it. The deck shows one card of a group a day, the
  burying #201 used for a statement's blanks, now across the cards of a regimen.
- **A longer `context`**: one to three sentences on the back (Anki's Back Extra), the first on
  when the fact matters, any after it explaining the fact. The checker verifies each sentence
  after the first against the card's own source and deletes one it cannot; the card stays. The
  references (`source`, `date`, `guideline`, the `(not in <tag>)` mark) are unchanged.
- **A bigger budget**: `cards_per_round` 40 by default, 20 with Economy, at most 100 as before,
  a ceiling and never a target. A learner's own number stays theirs; a ledger that only stored
  the old default reads the new one.
- **Older cards stay.** A learner's statements stay in the deck with their reviews and their
  keys in `card_facts`. A statement listed for a rewrite is written as single cards keyed under
  it; they are new cards, and the deck lays the statement to rest (`replaces`).
- **A round prepared before 8.16.0 keeps its statements.** Its kits passed the lint of the engine
  that prepared them, so `save` releases a statement as a statement, never leaves it out as
  malformed. `finish-prepare` records its engine in the plan (`prepared.engine`); a prepared round
  without one, or from before 8.16.0, is read in the statement form, any other round in this one.
  Sending such a kit back at `start` was rejected: the round is sealed and ready, and rewriting
  its cards then would cost the learner the prepared round.

Rejected:

- **A separate `extra` field for the explanation** (first built in #665). Both it and the
  context line show only on the back, one under the other, and both go to Anki's Back Extra: two
  fields with one place. The owner chose one longer `context`.
- **A `group:` field written by the author.** It would say again what the key already says,
  and could say it differently.
- **Splitting every statement in the deck.** Every blank's review history would be lost for a
  form the cards already work in; a statement is split only when it is rewritten anyway.
- **Scaling a learner's own `cards_per_round`.** The number is theirs; the new meaning shows in
  what a round gives.

## Amendment (2026-12-22, #758)

- **The learner may delete any card, and all old statements at once** (the owner's decision,
  2026-12-21). A deleted card is kept in the deck's database, out of review, so it can be brought
  back as it was; until then no round rewrites, splits or adds it. The engine learns of it from the
  deck's summary, by fact key.
- **Its fact is not carded again unless the learner asks.** A deleted *statement* is different: its
  key covers several facts, so it no longer keeps a later round from carding one of them. The jobs
  that card past rounds still count it, so its facts are not remade from the past.
- Rejected: erasing the document (no undo, and a round's file read again would add the card back);
  only "Retire" with looser conditions (retiring says "I know this", and an update brings the card
  back to review).
