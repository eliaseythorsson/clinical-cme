# What goes back to the author, and what the checker narrows

A round prepared claims first went back to its author for every sentence the item check found beyond its claims and for every claim its page did not bear out, wherever they stood: one overstated teaching sentence was enough. A second pass is a new author and a new checker. The last five recorded preparations before this used four helpers each and 761,000 to 961,000 tokens (#920), which fits an author, a checker and both again. The engine could already take such a sentence out of the kit, but only after the re-check (#423). And the checker who finds the sentence has the source open, while an author sent back must open it anew.

Decided with the owner on 2026-12-27 (#920, part 2; #925). Amends ADR 0034.

## Decision

**A fault of its content sends a round back only when it bears on an answer or a dose, and once.** One module says which fault that is, and mends the rest: `cme_engine/mending.py`. (A point of style is another matter: #924.)

| The fault | Who mends it |
|---|---|
| A sentence beyond its claims in a key, a rubric, a stem, the results bank, a model answer or the reasons against the other options | The author |
| The solver's answer differs, or a second one is defensible; a key on a missing fact; a claim id the learner would see; a term without its content; a decision that is not clinical; two positions of a key that do not stand; one id for two claims; a claim changed after it was read; a changed guideline of an item | The author, as before |
| A claim its page gives otherwise, or only in part, that one of the first row's places rests on | The author |
| Such a claim of kind `dose` or `threshold`, wherever it is cited, a card included | The author |
| A sentence beyond its claims in a teaching block, or one there on any other such claim | The checker's narrower sentence, put in by the engine, or it is taken out |
| A card beyond its claims, or on any other such claim | Held back, as before, and no more than that |
| A stem that gives the answer away, a key too narrow, a key on evidence not signed | Shown to the examiner, as before |

- **A doubt is the author's**: a fault in a block nobody can name, one whose sentence is not there as quoted, and one in a reveal or the Under the hood note, which are no teaching blocks. So is a claim its page does not bear out when it is cited in a line that is no block, key or card, and when it is the second source of what an answer or a dose rests on.
- **The same words are the same fault.** The checker names a sentence where he meets it. Where a key, a model answer or the reasons against the other options say it too, word for word and on the same claims, that one is the author's; in another teaching block it is mended with the first.
- **The checker narrows and never corrects.** His line holds the sentence again, saying less. Nobody reads it after him, so the engine lets in only what it can hold against the sentence it replaces and the claims that one cites. A refused one is taken out, so that a doubt never stands as a fact. A block's only sentence that can be neither narrowed nor taken out stays, and the examiner is shown it.
- **What the engine refuses**: a number, a unit, how often or another amount that the sentence has not, and its own figures put together anew or moved to another column of a table; a claim id it has not, or none; a word of rank that no sound claim it cites holds; a no where the sentence says yes, or the other way round; and what is no plain sentence. On a claim its page gives otherwise, also a number that neither the checker's words on that page nor another claim it cites has. On a sound claim the engine does not ask whether the claim holds a number the sentence already had, since a sentence on the patient holds the patient's.
- **No teaching is left standing on a claim its page does not bear out.** The checker does his claims before his items and has a line for every such sentence, also for one that says no more than the page. One he leaves out is taken out by the engine.
- **What rests on a claim that goes back is left to the author with it**, so that the corrected dose is taught and not lost. After the re-check nothing goes back, and such a sentence is mended like the others.
- **The examiner sees what was done**: the evidence file, and the draft above the block (`<!-- mended: … -->`), give each sentence narrowed or taken out and what stands there now. The usage record counts them as `settled`; `sent_back` holds only what sent the round back.

## Consequences

- A round whose only faults are in its teaching needs no second pass. How many rounds that is, the record will show (#921). Whether the feedback is thinner for it, the owner will see in his own rounds, and that decides (#920).
- A narrowed sentence reaches the examiner on one reader's word, where an author's correction was read by a second. The engine cannot see a plain word that adds a fact. The brief forbids it, and the examiner has the old wording beside the new.
- Refusing too often is accepted: a sentence is lost, not a round.
- A wrong claim that only teaching cites is no longer corrected, so that round gives the claims bank nothing in its place.
- The concept explanation (#930), and the rulings on a demand and on advice in teaching (#940, #941), take their decisions and their mending from the same module.

## Considered

- **A figure under another kind treated as a dose** (a recommendation that states one), as the rule on signatures does (ADR 0033). The owner's words name the two kinds, and many claims with a number in them would then go back. Such a claim that only teaching cites has its sentences narrowed or taken out. One line in `claim_mended_by` changes it.
- **A misquoted teaching sentence shown to the examiner** in place of the send-back, as after the re-check. Cheaper, but nobody can say what that fault is about.
- **Letting the checker correct a sentence.** He would then write facts that nobody checks.
