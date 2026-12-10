# The learner's own screenshots of a card's figure, kept in the deck only

ADR 0016 made figures links, never images, and kept images out of items for good. Cards whose
fact is seen (an imaging sign, an ECG pattern, a rash) now carry a verified figure link on their
back (#206). Agreed with the owner on 2026-12-06 (#192): a flashcard about a sign is learnt
better with the sign in view at every review, and a link opened once is not that. Issue #207
adds a **Figures to add** view to the deck, where the learner adds a picture themselves.

## Decision

- **ADR 0016 stands.** Items never carry images; feedback figures stay links; the author and the
  checker never download, copy or embed a found image, and nothing the skill writes (kits, round
  files, the session document, the ledger, the main page) holds one.
- **Only the learner's own screenshot is stored.** The deck lists every card (a statement once)
  with a suggested figure and no picture yet. The learner opens the link, judges whether it shows
  the card's finding, and either adds a screenshot of it (pasted, or chosen with the file picker,
  which is what most phones offer; pasting on the computer is the accepted fallback) or marks it
  "doesn't fit" (undone with Put back). A picture can be replaced or removed.
- **The list does not spoil a new card.** A card none of whose blanks has been reviewed shows
  its statement with the blanks hidden, and its answer and figure link (whose "look at" line
  names the finding) only after the learner taps Show answer on that row; a reviewed card shows
  both. Listing only reviewed cards was rejected: with a few new cards a day a card can wait
  weeks for its first review and then meet its first reviews without its picture, and the
  learner has already seen the finding in the round's feedback, so the choice to look is theirs.
- **Shrunk on the device, kept in the deck's own database.** The page draws the picture at most
  1000 px on its longer side, on white, and keeps it as a JPEG (quality 0.8, then 0.7, then 0.6)
  only if its data URL is under 240,000 characters (about 175 KB): the database holds a document
  of at most 256 KiB, so each picture is a document of its own, `figures/<card id>`, beside a
  small `figure-marks/<card id>` (picture added, or doesn't fit) that the page reads at every
  visit without the pictures. A picture still over the cap is refused, with a line asking for a
  tighter crop. The database syncs it between the learner's phone and computer, like their
  reviews; it counts against the database's 25,000 documents, two per picture, and its total
  size (a full database answers `quota_exceeded`, which the page reports: remove some pictures).
  The limits are the artifact runtime's `db` contract (0.2.103).
- **Keyed by card, shown on the back only.** A statement's picture is kept under the statement's
  id, so every blank shows it; it shows with the answer, never on the front, so it cannot give the
  answer away. A picture read from the database is shown only if it is still a JPEG data URL under
  the cap (data from another device is checked again).
- **Never sent anywhere.** Claude reads only `deck/summary`, which carries no picture and no
  mark; the engine and the ledger never see one. The Anki export of pictures (#208) is built in the page, from the learner's own deck: a ZIP of the notes (HTML, `<img>`) and the pictures for Anki's `collection.media` folder, saved to the learner's device only.

## Why the learner, and why private

Copying a figure from a publisher's page into material the skill distributes would raise the
licence and identifiability questions ADR 0016 avoided by linking. A screenshot the learner takes
for their own study and keeps in their own private deck is personal use, the same as a note in a
textbook's margin: the skill neither chooses nor copies it, and nobody else sees it unless the
learner shares the deck. The learner's judgement that the picture fits the card is also a check
the checker cannot make from a link alone.

Rejected:

- **The checker or author embeds the figure** (downloaded or inline). ADR 0016's reasons: licence,
  identifiability, and an image carrying more than the author chose to show.
- **The picture on the card document.** A rewritten card (an update, #105) replaces the card's
  content, and one 256 KiB document would have to hold card, reviews and picture; a statement's
  blanks would each need a copy.
- **A larger cap** (300 KB as first proposed). Base64 makes a 300 KB JPEG about 400 KB, over the
  database's limit for a document.
