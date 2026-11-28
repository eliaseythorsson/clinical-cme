# The flashcard deck (CME Flashcards)

A page-store learner's cards (`standards_cards.md`, rule 13) go into their **deck**: a
standalone artifact titled **CME Flashcards**, separate from the Clinical CME page (ADR 0017,
0018).
The deck page (`templates/deck.html`) schedules the cards with FSRS (its default parameters,
90% target retention, 15 new cards a day, cards from a gap first; Again / Hard / Good / Easy)
and keeps every card and every review in its own page database. It works on a phone and can
be added to its home screen. The main page links to it: **Review cards (~N due as of <date>)**.

A folder store or carried files have no deck: the learner gets each round's cards as the Anki
file `close` writes (`cards.anki`), as before.

## 1. When Claude reads the deck

**Only at the close, never at `start`** (the start stays within its ≤10 s). Before the close,
nothing of the deck is read: not its database, not its files. The main page's count is a
snapshot as of the last close that read the deck.

## 2. At the close

When `save` printed `cards.deck` (a page store, cards released) or `deck_owed`:

0. **`deck_owed`** names earlier rounds whose cards never reached the deck (their close never
   ran: the reflection was skipped). Read each one's session file, `data/sessions/<id>.json`,
   from the store into the store copy before running `close`; `close` sends their cards with
   this round's. One not read stays owed (`deck.owed` in the output) for a later close.

1. **Find the deck** in the learner's artifact list (the one read in turn 1 holds it; list again
   if needed): the title **CME Flashcards**. Never create a second one; two with that title →
   ask the learner which one is theirs.
2. **Found**: read its summary, one call: the database document `deck/summary` of the deck
   artifact (counts only, no card text). `--deck` is
   `{"url": "<the deck's link>", "summary": <the document's data as read>}`, or `"summary": null`
   when it does not exist yet (the deck has not been opened).
   **Not found** (the first round with cards): create it now. Publish
   `<skill>/templates/deck.html` as `index.html` in a new artifact titled **CME Flashcards**,
   with a generic icon (`cards`) and the description "Your CME flashcards: the facts from your
   rounds, scheduled for review."; then declare what it uses: `{"db": {}, "user": {}}`. `--deck`
   is `{"url": "<its link>", "summary": null}`.
3. Run `close --work <work> --deck '<json>'`. It prints `deck`: `files` to publish to the deck,
   `cards` (how many), `due` and `as_of` (the snapshot the main page shows); `rounds` when
   earlier rounds' cards went too, `owed` for rounds still not sent (their session file was not
   read).
4. **Publish `deck.files` to the deck** in one call (`as` → served path, `path` → local file),
   keeping the other files (patch; where the server lists the artifact's files first, do so),
   pinned to the deck's current version. They are the deck page itself, the index and the card
   file of each round sent; the deck page adds the new cards to its database the
   next time it is opened, each once, keyed on the card's id. A close run again writes the same
   files and adds nothing twice.
5. **Tell the learner** in one line of the close: how many new cards are in their deck. The
   first time, add that the deck is theirs and private, opens from **Review cards** on their
   page, and can sit on a phone's home screen (Share → Add to Home Screen, or the browser
   menu's Add to Home screen).

A close without cards (`save` printed neither `cards.deck` nor `deck_owed`) needs no deck step. With a deck in the
page file it may still pass `--deck` (url and summary) to refresh the count; that is the only
reason to read the deck then.

## 3. Rules

- **Never write cards into the deck's database** and never read its `cards` into the
  conversation: the deck page adds them from the files `close` wrote. A card retyped can carry a
  wrong dose; the files cannot.
- The summary is the only database document Claude reads, and only at the close.
- A failed deck publish: say so in one line and attach `cards.anki` instead; the round's cards
  stay in its session document. Never report cards as in the deck when the publish failed.
- The deck's own settings (new cards a day, retention) and the learner's reviews belong to the
  deck page: Claude does not change them.
