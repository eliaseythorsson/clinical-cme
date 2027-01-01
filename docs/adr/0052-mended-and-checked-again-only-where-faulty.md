# A round sent back is mended, and checked again, only where it is faulty

A round that goes back (ADR 0051) had a second pass over all of it. The author read the evidence files, `lint.md` and both parts to find what was meant, with a brief of 73,500 characters that held every rule for writing items. The checker then read every item again, and solved every question of a part in which one stem had changed. Nothing held the author to the items at fault.

Decided with the owner on 2026-12-27 (#920, part 2; #926). Amends ADR 0050 (the brief of an author sent back) and ADR 0034 (what the re-check covers).

## Decision

**`finish-prepare` names the items that came back, to the author alone, and the engine finds in the files what then changed.** Nobody's word is taken for it: not the author's, and not the list of what came back.

- **What came back is in `next/send_back.md`**: each item, its faults with the checker's note, and the claims that other items rest on too. It stands at the top of the author's brief. What is printed names neither item nor fault.
- **Every item a fault touches is named.** A claim at fault names each item that rests on it, or on the claim that shares its fact, in either part, since its correction changes what they may say. A fault that cannot be placed names every item of its part.
- **The brief holds the faults, how to mend, how a claim is read and written, and the rules that these kinds of fault call for.** It is cut with the marks of ADR 0050, where each kind of fault is a condition; no rule is reworded. What it leaves out it names, to be opened before that is changed. An author whose faults are not known item by item gets the whole brief as before, and without a plan the references.
- **What did not come back stays as it was.** The engine keeps the round as it stood and puts back every change in an item that is not named, and the line of every sound claim such an item rests on, or on the claim that shares its fact. A correction needed for one item alone is a new claim under a new id. What is nobody's (a reading pointer, the podcasts) is put back too, since no item check would read it.
- **A claim found wrong is never put back.** One that only teaching or a card cites is settled without the author (ADR 0051) and names no item, but `send_back.md` tells him of it where an item of his cites it or had a sentence on it mended. He may correct its line. It is then read again, and every item that names it is checked again. A claim of the bank's has no line of his: what he needs is a new claim.
- **The re-check covers what is another than what was checked.** An item is its text and every claim it names, as that stands: a claim that was corrected changes each item on it, though their words are the same. Each item is compared with what it was when the checker was given it. What the engine itself mended in between is no change (ADR 0051: nobody reads that after the checker). The checker gets those items whole in one file, each claim that is not the one he read, and each stem that changed to solve blind. With nothing changed, no checker starts.
- **What was found in an item that is as it was still stands**: a fault the author left alone is shown to the examiner, and a card found beyond its claims stays held back.
- **When the lint stops the revised round**, its author may have to change any item, so no item and no claim is put back from then on, and whatever changes in them is checked again. What is nobody's still is.
- **A doubt covers more, never less.** A file that cannot be cut by item (a question's number that no key has, a marker not closed, a line on a claim that is nobody's) counts as the text of each item of its part. Without a note of what was checked, all of it is checked.
- The round goes back once, as before.

`cme_engine/round_items.py` says what is an item's and puts back; `send_back.py` names the items; `claims_checks.checks_recheck` starts the re-check. **A new kind of fault** (#940, #943) needs a place in `mending.ITEM_FINDINGS` and, when a rule bears on it, its name in that rule's mark: the naming, the brief, the putting back and the re-check follow.

## Consequences

- The author's brief is about 23,500 characters in a usual round, the faults included, against 73,400. With one fault of every kind it is 46,400 (48,700 since #943).
- A mended sentence in Q1 that needs another wording of a claim Q2 shares costs a new claim. That is accepted: the alternative is a sound item on a claim nobody read it against.
- A change the author makes for good reason in an item that did not come back is lost, and said in a count.
- The first pass has the same gap this closes for the second: an item whose kit or key header is corrected after its first check, because the lint stopped the round, is not read again unless the round goes back. Nor is a line that is nobody's, even then. A claim changed then does send it back (`claim_unread`).
- A round written the older way (`claims_first` off) is sent back as before.

## Considered

- **Checking again the items that were named.** An item named and left alone would be read for nothing, and one changed without being named would not be read at all.
- **Letting the author change a shared claim, and checking the other item again.** Safe too, but a sound item may then end with a fault that nobody may send back.
- **Refusing a revision that touches other items.** It would start the author a third time.
- **Comparing with the round as it was sent back, not as it was checked.** What changed between the two would go unread.
- **Naming the items in the checker's start**, which passes through the conversation.
