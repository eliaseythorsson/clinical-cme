# Cards reach the deck as files the deck page adds; Claude reads only its summary

_Amended by ADR 0022: a page store's save sends the round's cards and reads the summary; the close
sends only what is left. Where this record says "at the close", read "at the save". Amended by ADR 0042:
the files go into the main page's own artifact, in the store's publish; a separate deck only until it
is moved._

ADR 0017 put the learner's cards and reviews in a standalone deck artifact (**CME Flashcards**)
with its own page `db`, read by Claude only at close/save. Building it (issue #104) needed two
more decisions: how a round's cards get into that `db`, and what Claude reads back for the main
page's **Review cards (~N due as of <date>)** button.

- **Cards travel as files, never as database writes by Claude.** At the close the engine writes
  the deck's files into the work folder (`W/deck/`: the deck page, `cards/index.json` listing the
  rounds sent, `cards/<session>.json` with the round's released cards); Claude publishes them to
  the deck artifact from disk, as it publishes the store. The deck page, when opened, adds each
  card it does not hold yet to its `db`, keyed on the card's id (`cme-` + 16 hex digits of the
  SHA-1 of the fact key, the same as its Anki GUID). Writing cards with the database tool would
  have Claude copy every card's text into a tool call: a dose retyped is a dose that can be
  wrong, the harm ADR 0017 checks every card against. The same key makes a close run again, a
  rebase, a file read twice or a second device harmless: nothing is added twice and no review
  is overwritten.
- **Claude reads one small document.** The deck page keeps `deck/summary` up to date: counts
  only (total, new, the day's new allowance, reviews due per day for 30 days, the rounds merged),
  never card text. At the close Claude passes it to `close --deck` with the deck's link; the
  engine works out about how many cards are due that day (reviews due plus new cards up to 15 a
  day, this round's included while the summary does not count it yet) and keeps it in the
  ledger (`deck`), so the page file carries the snapshot. A deck never opened has no summary:
  the count is then this round's new cards up to the day's limit.
- **The scheduler lives in the page.** FSRS-5 with its default weights, target retention 0.9,
  Again / Hard / Good / Easy, 15 new cards a day, a gap's cards first; Again brings a card back
  the same day, after every other card of the day (FSRS-5's same-day stability), the others give
  at least a day, Hard < Good < Easy.
  Each card holds its own state and its review log (`[date, rating, elapsed days, interval]`),
  one `db` document per card, well inside the store's limits. The engine never schedules cards.
- **A round's cards are owed until a close sends them.** `save` marks a page-store round that
  released cards as owed (`deck.owed` in the ledger); a close sends this round's cards and those
  of any earlier round still owed (its close never ran: the reflection was skipped), from that
  round's session document, which Claude reads into the store copy when `save` names it. A
  round whose document was not read stays owed. No released card is lost to a skipped close.
- **Created at the first close with cards**, from the skill's template, found again by its title
  like the main page. A folder or carried store has no deck and keeps the Anki file.

_Amended 2026-12-22 (#757, ADR 0033): in the deck of an owner who signs claims Claude also reads the
collection `signatures`, when a round is prepared, and writes one document, `deck/signing`, that says
since when only the owner may write them and when they were read. Cards still travel only as files._

Rejected:

- **Claude writes the cards into the deck's `db`** (`db_write`). Retyped card text, a call of at
  most 50 operations, and an existence check per card to stay idempotent.
- **Claude lists the deck's cards at the close to count what is due.** Hundreds of documents
  read into the conversation at every close, to compute one number the page can keep for it.
- **Reading the deck at `start`.** ADR 0017: the start stays within its ≤10 s.
