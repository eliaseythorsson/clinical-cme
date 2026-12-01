# Cards reach the deck at the save, not the close

ADR 0018 sent a round's cards to the deck at the close, with the reflection. A learner who
leaves after the final feedback never reaches the close: the round is saved, its cards are
checked and released into the session document, and the ledger keeps them as owed to the deck
(`deck.owed`) until some later close sends them. On 2026-11-30 a real round (16 verified cards)
stayed out of the deck this way, and the learner read it as cards missing.

- **A page store's save sends the cards.** `save` takes the close's `--deck` (the deck's link and
  its `deck/summary`) and does the close's deck step: it writes the deck's files, reads the
  summary back (struggling cards, flags, suggestions) and updates the due snapshot. The round is
  then not owed.
- **`turn` asks for the deck before saving** when the store is a page, flashcards are on and the
  kits hold cards, or when something is still owed to the deck. The deck is read once per round,
  as before, only earlier: at the save instead of the close.
- **The close sends only what is left**: earlier rounds still owed, suspensions, answers to the
  learner's suggestions. It does not send the round's cards again (the work folder notes that the
  save sent them). The Anki file is still written and attached at the close.
- **`save` without `--deck` behaves as before** (the round is owed and the close sends it), so a
  round run with the old commands, or a save run again after a fix, still reaches the deck.

Considered: sending at the save with a separate command (a second write of the ledger after
every save), or holding the cards until the reflection and reminding the learner (the reflection
stays optional, so cards would still be held back).
