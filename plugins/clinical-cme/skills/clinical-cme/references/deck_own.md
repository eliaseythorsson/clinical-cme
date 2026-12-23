# The deck on a page of its own (CME Flashcards)

For a learner whose cards still live in the standalone artifact **CME Flashcards** (the ledger's
`deck.home` `own`; ADR 0017, 0018), made before page 6.0.0. These steps take the place of
`deck.md` §2; the rest of `deck.md` holds. A new learner has no such page, and none is made for
one. Once its cards have been moved to the Clinical CME page: `settings --work <work> --deck-home
page --page-link <that page's link>`, with every `data/sessions/<id>.json` in the store copy (their cards' signatures are followed
from then on), and this file is done with. `--deck-home own` goes back to the page moved from.

## 2. At the save or the close

When `turn` asks for it, or when `save` printed `cards.deck`, `deck_owed` or `deck_suspend`, or
a card asked for is to be released at the close:

0. **`deck_owed`**: `deck.md` §2 step 0.
1. **Find the deck** in the learner's artifact list: the title **CME Flashcards**. Never create a
   second one; two with that title → ask the learner which one is theirs. Not found → ask for its
   link.
2. Read its summary, one call: the database document `deck/summary` of the deck artifact (counts
   only, no card text). `--deck` is `{"url": "<the deck's link>", "summary": <the document's data
   as read, or null when it does not exist>}`.
3. Run `turn --work <work> --deck '<json>'` (outside a round `close --work <work> --deck
   '<json>'`). It prints `deck` (through `turn`: `next.result.deck`): `files` to publish to the
   deck (also `next.publish.deck`), `cards` (how many), `due` and `as_of` (the snapshot the main page
   shows); `rounds` when earlier rounds' cards went too, `owed` for rounds still not sent.
4. **Publish `deck.files` to the deck** in one call of its own (`as` → served path, `path` →
   local file), keeping the other files (patch; where the server lists the artifact's files first,
   do so), pinned to the deck's current version. A deck that declared only `db` and `user` gets
   `{"db": {}, "user": {}, "downloads": {}}` declared first, keeping anything else declared, and the
   publish pinned to the version that makes. The files are the deck page itself (`index.html`, only
   when the deck's is older than the skill's, or not known), the index, the card file of each round
   sent (cards added after it went: `cards/<round>-rq.json`, `-rq2`, …; what the save sent goes
   again beside them, in case that publish failed) and the lists of `deck.md` §5 to §7.
5. **Tell the learner** in one line of the close: how many new cards are in their deck, with the
   Anki file attached (`cards.deliver`).

A failed deck publish: say so in one line; the attached `cards.anki` holds the cards, and a later
save or close that finds the deck went past that file prints the round in `deck_owed` once more.
Never report cards as in the deck when the publish failed.

Signing claims on its cards: `deck.md` §8, done on this artifact.
