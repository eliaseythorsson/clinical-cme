# Flashcards for facts, Under the hood for the basis of a decision: two tracks, never mixed

_Amended by ADR 0042: the deck lives in the main page; the three reasons below against it no longer hold._

Rounds teach decisions, and a decision often rests on a fact the learner has to have by heart (a
dose per kg and its maximum, an infusion rate, how a drug is drawn up, a threshold, the organisms
to cover) or on knowledge of how a thing works (how a test is measured, how a dose was derived,
how an auto-diff classifies cells). Neither stuck from one round's feedback. Decided with the
owner in a grilling session on 2026-11-28 (design #100, tickets #101–#114).

- **Two tracks.** **Flashcards** are for facts to memorise. **Under the hood** is for underlying
  knowledge, always tied to a bedside decision the round tested: one short note per round, ending
  with what it changes in practice, and in about one round in five a **basis question**. Under the
  hood never becomes cards: knowledge of a mechanism recalled as a cloze blank is a fact stripped
  of the decision that made it worth knowing.
- **Cards are written by the author at preparation**, with the key and rubric, for every important
  fact each item touches (not only the likely misses), sealed in the kit like the key and released
  only when their item is graded (principle 5: whoever grades did not write them, and an item not
  reached gives nothing away). Each card is a cloze with **one blank scheduled per card**, carries a
  **fact key**, the item's blueprint tags, one line of clinical context and its source with date.
  **Every card is source-checked against the learner's guideline region**, as the key is (ADR
  0009, 0013): a wrong dose drilled daily does more harm than a wrong grade.
- **FSRS scheduling** (target retention 90%, ratings Again / Hard / Good / Easy).
- **The deck is a standalone artifact** that keeps the cards and every review in its own page `db`,
  reached from a **Review cards** button on the main page; it can sit on a phone's home screen.
  **Claude reads it only at close/save, never at `start`**, so the ≤10 s start target holds; what
  the main page shows of it (due count, struggling cards, retention by tag) is a snapshot as of the
  last save. A **struggling card** becomes a candidate gap, tested in context by a later round;
  the deck never steers the schedule otherwise.
- **A basis question replaces an item, never adds one**: the round's time and mix stay what the
  learner chose. A round with a basis question has no Under the hood note.

Rejected:

- **The deck as a tab of the main page.** One artifact would mean one `db` holding the ledger's
  page data and every daily review, a page read at `start` that grows with the reviews, and no
  small page to put on a home screen for a two-minute review.
- **SM-2.** Simpler, but it schedules worse at the same retention (more reviews for the same
  recall) and its ease factors get stuck low ("ease hell"); FSRS (built into Anki since 23.10) fits
  each card's memory from its own reviews and is small enough to run in the page.
- **Bundled cards** (a fixed card set per topic shipped with the skill). They would not follow
  the learner's region or what their rounds actually asked, would need their own source checks
  with every release, and would arrive as hundreds of new cards at once.
- **Cards for Under the hood.** See the first point: the note and the basis question keep the
  mechanism attached to the decision; a card would teach the sentence, not the reason.
