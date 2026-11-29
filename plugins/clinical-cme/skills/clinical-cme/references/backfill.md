# Cards from past rounds (once per learner)

Read this when the learner asks for flashcards from the rounds they played before cards existed
("make cards from my past rounds", "can I have cards for my old questions?"; `requests.md` §1).
It runs once: the cards are written for the past items that matter most, checked like a round's,
and join the learner's deck behind their rounds' new cards. Expect a few dozen cards for an
established learner (at most 40; 20 with Economy usage).

**Which items.** `cme.py backfill` chooses them from the ledger, never from a round prepared
ahead: items on an **open gap** and items of a **recurring decision** (one sub-topic, or one topic
where the items name none, tested in 3 rounds or more), the 2 most recent of each, at most 20.
An item counts only when its round's session document holds its stem and its key (the part as
presented and the feedback as sent); one without them is skipped. Not a basis question, nor a
round that released cards already, nor a topic the learner stopped. The cards carry no mark of
why their item was chosen.

**Sealed, like preparation.** You never read the plan, the sources, the kit or the evidence file
in `<work>/backfill/`, and you say nothing of which topics the cards are on.

## Steps

1. **Read the store and open a job of its own**: as for any request (`requests.md` §1: read
   the store, `open`). Never inside a round's work folder (`backfill` refuses one under way).
2. **Select**: `python3 cme.py backfill --work <work>`.
   - `backfill` false: `why` `flashcards_off` → say flashcards are off (they can be turned on,
     `requests.md` §1, Extras); `done` → say the cards from past rounds were made on `date`, and
     running it again adds nothing; `nothing_eligible` → say there are no past items it can make
     cards from (no open gap or recurring decision with its key kept).
   - `ready` false: read each file of `read` (`data/sessions/<id>.json`) from the store into the
     store copy, in one call, then run `backfill --work <work> --read`.
3. **Write**: start the author ("Prepare cards") and wait for "done":

   > Follow `<skill>/references/author_backfill.md`. Plan: `<work>/backfill/plan.json`. Reply only "done".

   Without helpers, write them yourself as that file says.
4. **Check**: start one checker ("Check sources") and wait:

   > Follow `<skill>/references/evidence_check.md`. List: `<work>/backfill/kit_backfill.md`.
   > Write: `<work>/backfill/evidence_backfill.md`. Scope: `cards`. Reply only "done".

   Without helpers, check each card yourself (`evidence_check.md` §8).
5. **Release**: `python3 cme.py finish-backfill --work <work>`, on a page store with `--deck`
   as at the close (`deck.md` §2, steps 1–2: find or create the deck, read its summary).
   `recheck` → start the checker once more with the same prompt, wait, and run the command
   again with `--revised` (one pass only).
6. **Publish**: on a page store, first `deck.files` to the deck as at the close (`deck.md` §2,
   step 4); only once that landed, the store's `files` (`publishing.md`). A deck publish that
   failed: publish nothing to the store and say so in one line; the backfill can be run again.
   A folder store: `cme.py publish --work <work>`, and attach the Anki file (`anki`).
7. **Tell the learner** in one or two lines: how many cards were added (`cards.released`), that
   they come in their deck after the cards of new rounds, a few new ones a day; with a folder
   store, that the attached file imports into Anki. Counts only: no topic.

The prepared round stays as it is. A card of it on a fact now carded is simply not released at
its save.
