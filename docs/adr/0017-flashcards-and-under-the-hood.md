# Flashcards for facts, Under the hood for the basis of a decision: two tracks, never mixed

_Amended by ADR 0042: the deck lives in the main page; the three reasons below against it no longer hold._
_Amended on 2026-12-27 (#920, part 5; built in #930): an explanation took the note's place. Its length, the
practice it ended with and its absence beside a basis question no longer hold; see "Amendment" below._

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

## Amendment: an explanation in place of the note (2026-12-27)

The note was at most 150 words, tied to a decision, could be skipped and was missing from a round with a
basis question. The owner wants the concept itself taught, in every round and at the depth of a textbook:
understanding is worth something even when it changes no decision that day. Clinical reviews leave out how a
laboratory measures an ion or how a breakpoint is set, and 150 words cannot hold it.

- **Every round prepared ahead has one explanation of 500 to 1,000 words** while the setting is on, which keeps the
  name **Under the hood**. It is on the concept behind the round's items that teaches most about how
  something works, and opens with what that has to do with one of them. A close at the bedside is no longer asked
  for. The ways to skip it are gone, and a basis question no longer takes its place: the explanation is then on
  another item and another mechanism.
- **It is in the Library and never in the chat**, so that the round gets no longer and the conversation types nothing
  twice. It has a sealed file of its own, in no kit, no draft and nothing that the examiner reads or that is
  printed. `save` moves it into the session document, when the item it belongs to was played. The page reads it
  from there when it is opened: in the page file, thirty years of them would be read at every visit.
- **It is checked as a part of its own, and more strictly than teaching is**, since nobody reads it after the checker:
  a sentence on any claim that was not confirmed goes, and what cannot be mended goes back to the author, once.
  What is still wrong then leaves the round without one (ADR 0051).
- **So a round has none where nobody would have read it**: written at the session, without claims first, or without
  helpers.
- **The author chooses, and the plan helps** (#931). It gives the learner's open gaps and repeated errors as hints, and
  the concepts of the last four calendar months with their other names. None of those comes back, counted by
  concept and not by title, from the day it was given: the engine refuses it by any name it has, and the
  checker says when it is one of them under another. After that it may return, written afresh: the author never sees
  the earlier text, and every bank claim it cites is read against its page again. Of two that fit equally, the one not
  had before.
- **What was given is in a store file of its own**, `data/concepts.json`, one row a round, read only when a round is
  prepared. It starts from the notes in the page's library. The ledger holds its generation and nothing else, so
  that a preparation that did not read it never writes over it.
- **What stands**: two tracks, never mixed. It never becomes a card, for the reason given above. The notes kept so far
  stay in the Library, and a round prepared with one is played as it was written.

Considered:

- **The explanation in the final feedback**, where the note was. The learner could no longer choose when to read it, and it
  would be written at the preparation and typed again at the session.
- **Showing the examiner a doubtful sentence**, as for teaching. He would correct a text he is not to see before the
  round is over, and the learner would get it from him and not from the page.
- **The concepts in the ledger.** It is read at every step of a round, and would grow for thirty years.
- **Refusing by meaning in the engine.** It compares names; what a concept is, the checker judges.
- **Keeping it, unchecked, in a round no checker reads.** The learner could not tell it from the others.
