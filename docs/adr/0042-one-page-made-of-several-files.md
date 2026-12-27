# One page made of several files: the deck and the blueprint move into the main page, which may show past misconceptions

_Amends ADR 0017 (the deck as a standalone artifact) and ADR 0018 (how cards reach it)._

A learner's CME lived on pages that looked and behaved like different products: the main page, the
deck (**CME Flashcards**), and for the owner more. The owner decided on 2026-12-22 (#791) that
sessions, cards, progress, blueprint, library, reviews and settings become one page, **Folio**, at
the main page's present address. Rounds stay in the chat.

- **One artifact.** The main page's artifact stays, with its title, address and files; the cards and
  their reviews move into its database. ADR 0017 rejected "the deck as a tab of the main page" for
  three reasons, and none of them holds now:
  1. _One `db` holding the ledger's page data and every daily review._ The ledger never went into
     the `db`: it is a file, `data/state.json`. What the page keeps there is one small settings
     document and the marks of the library, and a round's start asks for the settings document by
     name, whatever else the database holds.
  2. _A page read at `start` that grows with the reviews._ `start` reads four files. Reviews are
     database documents, in none of them; the card files are read by the page alone.
  3. _No small page for the home screen._ The page opens at the view its address names, so a
     shortcut can point at the cards, and it asks the database for the cards only there.
- **Cards still travel only as files** (ADR 0018). The engine writes `cards/index.json` and a file a
  round, now into the publish set beside the ledger, so one publish carries the round and its cards
  or neither; the page adds each card once, keyed on its fact. Claude never writes a card into the
  database and reads of it only the deck's summary, at a save or a close, and the signatures of an
  owner who signs claims. A dose retyped is still a dose that can be wrong. The save sends the cards
  also when no summary was read, since they no longer need a second page to be found.
- **Where a learner's cards live is in the ledger** (`deck.home`): `page`, or `own` for a deck page
  of its own made before. A ledger that names none is `own` when it knows a deck's link and `page`
  otherwise. `own` behaves exactly as before, `templates/deck.html` included, until the cards have been moved
  and `settings --deck-home page` says so. The ledger format does not change: an older engine drops
  `deck.home` but carries the top-level `cards_on_page`, which says the same and lists what the page was
  sent. A round such an engine saves goes to the old deck, or to one it makes; the next engine that
  knows the home sees a round the page was never sent and owes its cards again from the session
  document, and asks again for a rewrite that went the same way.
- **Several files.** A plugin file over 256 KiB is held for review, and one page with everything in it
  would pass that. The page is `templates/folio/`, served at the same relative paths; `index.html`
  carries the version. Home is drawn by the first four scripts and asks for its file before they have
  come; the rest follow at low priority, so that home is no slower than the one-file page was. Every
  file of a version is published in the same call or none is, the store's `index.html` alone decides
  whether the page is out of date, and a file that a new version no longer has may stay behind:
  nothing loads it.
- **The page comes first at setup**, before the questions, so that a setup stopped half-way leaves a
  page that says how to go on, and the next one goes on into that page.

## Past misconceptions, and what the page may say of a gap

The page file's rule was "never an open gap". The owner wants to find again where he once held
something wrong, and to open the case it came from. The new rule is **never that a gap is open**:

- A gap keeps its **origin**: the round and item it came from, one sentence on what the learner
  believed or did and one on what is right, which the examiner writes in the grading form with the
  gap. It stays with the gap when it closes.
- The page file lists the origins of open and closed gaps alike, by topic. It never says which are
  open, never a date or when one was tested, and nothing in an entry differs between the two.
- **Only with an original to open**: a session document and an item. Never a gap from the deck (it has
  no case), nor anything of a **hidden retest** (ADR 0041: a later miss on the same point would say that
  it was asked again), nor a gap on a topic no round has tested, which could only be open.
- **The learner's version stands**: a gap they closed, a topic they stopped, a score they set higher or
  a dispute they won takes the note away for good.
- Missed again on the same sub-topic, the newer note replaces the older; on another sub-topic both
  are kept. A round's save never waits for a note.
- The blueprint the page shows is a file of its own without weights, dates or anything of the
  learner. No job reads it.

## The day ends at 04:00, and the chain

- **The CME day** ends at 04:00 on the device's clock, for what is due, for the date of a review and
  for the chain: a review at 01:00 belongs to the evening before. The engine's own dates (a round's,
  a gap's) are as before.
- **The chain** draws a line for each day on which a card was reviewed or nothing was waiting. One or
  two missed days in a row leave a dip; three or more end it, and a new one begins with the next day
  finished. It climbs a step for each day with a review and loses one for each day of a break
  (`Chain.path`), drawn as a gap of that length, two weeks at most; at the end of the day the learner
  can look back to the first day. It is shown when the day's cards are done and, since page 6.3.0, small in the header, since 6.3.1 of every view
  (the owner's wish, 2026-12-27), where a broken chain hangs open: no words of warning, no reminder. Its shape
  says how the cards went, its colour whether a round was played that day (by the round's own date).
  The page keeps it (`deck/days`); the engine never reads it, and it steers nothing.

## Rejected

- **A page of its own for the blueprint or the cards**, sharing only the look: moving between them
  still feels like leaving one app for another, and the setup makes and explains two pages.
- **One bundled file**: over the review limit, and a change to one view would be read as a change to
  all.
- **Raising the ledger format** for `deck.home`: every device on an older plugin would stop saving
  rounds, for a home and a list of rounds that a carried record already keeps.
- **Showing a closed gap's note only**: an entry that appears when its gap closes says of every other
  miss that it is still open.

## Limits

- A learner who opens the page just before a round sees what they once missed, some of which will
  come back. It says neither what nor when, and the same feedback has been in the log all along.
- The page must never be shared (`deck.md` §8): an editor could change its database rules unseen.
  With signing set up, the whole database is owner-only (a rule on `""`), so a colleague let in by
  mistake neither reads nor plants a card. The page, the assistant and the weekly merge act as the owner.
- Gaps from before this have no origin. `misconceptions` lists them with the rounds they may have come
  from, for notes written once and read by the owner before they are stored; one without a match
  shows nothing.
- An older engine writes a page file without past misconceptions until a newer one writes the next, and
  drops the origin of a gap that it closes or writes again: those entries are gone.
