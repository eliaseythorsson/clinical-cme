# What goes back to the author, and what the checker narrows

A round prepared claims first went back to its author for every sentence the item check found beyond its claims and for every claim its page did not bear out, wherever they stood: one overstated teaching sentence was enough. A second pass is a new author and a new checker. The last five recorded preparations before this used four helpers each and 761,000 to 961,000 tokens (#920), which fits an author, a checker and both again. The engine could already take such a sentence out of the kit, but only after the re-check (#423). And the checker who finds the sentence has the source open, while an author sent back must open it anew.

Decided with the owner on 2026-12-27 (#920, part 2; #925). Amends ADR 0034. Amended by #930: the Under the hood explanation (last point of the decision).

## Decision

**A fault of its content sends a round back only when it bears on an answer or a dose, and once.** One module says which fault that is, and mends the rest: `cme_engine/mending.py`. (A point of style is another matter: #924.)

| The fault | Who mends it |
|---|---|
| A sentence beyond its claims in a key, a rubric, a stem, the results bank, a model answer or the reasons against the other options | The author |
| The solver's answer differs, or a second one is defensible; a key on a missing fact; a claim id the learner would see; a term without its content; a decision that is not clinical; two positions of a key that do not stand; one id for two claims; a claim changed after it was read; a changed guideline of an item | The author, as before |
| A claim its page gives otherwise, or only in part, that one of the first row's places rests on | The author |
| Such a claim on a dose or its limit, wherever it is cited, a card included: of kind `dose` or `threshold`; a recommendation or a mechanism that states a figure to act on, advises against a treatment, or changes or caps an amount; or one whose page forbids what the claim does not | The author |
| A sentence beyond its claims in a teaching block, or one there on any other such claim | The checker's narrower sentence, put in by the engine; or it is taken out; or, where that would do harm, it stays and the examiner corrects it |
| A card beyond its claims, or on any other such claim | Held back, as before, and no more than that |
| A stem that gives the answer away, a key too narrow, a key on evidence not signed | Shown to the examiner, as before |

- **A doubt is the author's**: a fault in a block nobody can name, one whose sentence is not there as quoted, and one in a reveal, which is no teaching block. So is a claim its page does not bear out when it is cited in a line that is no block, key or card, and when it is the second source of what an answer or a dose rests on.
- **The same words are the same fault, in the whole round.** The checker names a sentence where he meets it. Where a key, a rubric, a model answer or the reasons against the other options say it too, in either part, word for word and on the same claims, that one is the author's; in another teaching block it is mended with the first, and a card that says it is held back. The text to present is not searched: an option there may be wrong on purpose.
- **The checker narrows and never corrects.** His line holds the sentence again, in its order, with something left out: a word of rank or strength, or a whole part between commas or joining words. Nobody reads it after him, so the engine lets in only what it can hold against the sentence it replaces and the claims that one cites, by closed lists of words, and refuses where they cannot tell.
- **A limit is never what is left out**: a figure, a condition, people, a maximum, another dose for some, how it is given, a `may`, a `not`, or whatever a claim it rests on holds. Of a sentence that limits a treatment only words of rank and strength may go, and so of one that the next sentence leans on; of a dose, besides those, only a reason (`as it is cheap`) or some of the people.
- **A word of rank or strength goes only where it plainly is one**: `the best drug`, `clearly helps`. Not `ideal` of an ideal body weight, `markedly` of a markedly raised level or `all` of `if all signs are present`, on which a dose may turn; and none after a no, since `not the main cause` without `main` says more.
- **What may be put in**: nothing, where the sentence holds a figure, so that no two doses change drugs and no figure loses its limit. Elsewhere a word that weakens it, and a qualifier in the words of a claim it cites that stands; in the words of the page, for a claim that does not, only when nothing but words of strength went. People named by neither the sentence, those claims nor the page are refused.
- **A figure stays only if it is a claim's.** Where a claim it cites is on a dose or states a figure, each figure of the narrower sentence is one of theirs, whole: with its sign, its unit and how often. On a claim its page gives otherwise, the page's as the checker gives them.
- **Also refused**, as before: a claim id the sentence has not, or none; a word of rank that no sound claim it cites holds; a no where the sentence says yes, or the other way round; and what is no plain sentence.
- **What is not narrowed is taken out**, so that a doubt never stands as a fact, **but not where the rest would then say something else**: when it limits a treatment or takes back what stands before it; when the next sentence leans on it or names nothing itself (`It is contraindicated in frost`, `Avoid in frost` would then speak of another drug); when it is the last thing, or one of a counted list, that a heading or a lead-in brings in; and when it is all its block says. Such a sentence stays as it was, and the examiner corrects it.
- **No teaching is left standing in silence on a claim its page does not bear out.** The checker does his claims before his items and has a line for every such sentence, also for one that says no more than the page. One he says nothing of is treated as one with no narrower sentence.
- **What rests on a claim that goes back is left to the author with it**, so that the corrected dose is taught and not lost. After the re-check nothing goes back, and such a sentence is mended like the others.
- **The examiner is told of every sentence that was changed or left in doubt**, above its block (`<!-- check: … -->`) and in the evidence file: the sentence as it was, the checker's note, what its claims say, or the page where one does not stand, and what to do. After a change he reads the block again: a sentence less, or half a one, can change what the rest says, so no line says that there is nothing to correct. One fault has one line: a claim's own is left out above a block where each sentence on it has its own. The usage record counts what was narrowed, taken out or held back as `settled`; `sent_back` holds only what sent the round back.
- **What the author judged stays judged** (#924): a lab value in a paragraph where the engine mended a sentence is the call he saw, and one that the engine's evidence file only quotes is no second call.
- **The Under the hood explanation is mended as a teaching block is, without an examiner behind it** (#930, ADR 0017). Nobody reads it after the checker and the learner gets it from his page, so three things differ. A sentence on any claim that was not confirmed on its page goes, not only on one whose page says otherwise. A sentence that may not be taken out, and any other finding, goes back to the author and not to the examiner; so does an explanation that the mending leaves under 500 words or broken. After the one revision a short one is kept, down to half that length, and the round goes without one that still has a fault. An explanation changed after the checker read it is read again.

## Consequences

- A round whose only faults are in its teaching needs no second pass, unless a claim on a dose or its limit is among them. How many rounds that is, the record will show (#921). Whether the feedback is thinner for it, the owner will see in his own rounds, and that decides (#920).
- A narrowed sentence reaches the examiner on one reader's word, where an author's correction was read by a second. Every word of it is the sentence's, a sound claim's, the page's as the checker gives it, or one that weakens; but words of a claim can still be put together wrongly, and there the examiner has the old wording, the new and the claims.
- Refusing too often is accepted: a sentence is lost, not a round, and the examiner is shown what its claims say. The lists refuse some good sentences (`eases rust and is safe in frost` cut to `eases rust`).
- A doubtful sentence on a limit stays in the block, and the examiner's correction of it is not read by a second. That is as the owner settled it for a block's only sentence (#920).
- A wrong claim that only teaching cites, and that is on no dose or limit, is no longer corrected, so that round gives the claims bank nothing in its place. What its page says is shown to the examiner.
- More goes back than the two kinds that #920 names. How much more, the record will show; `on_a_dose` in `mending.py` decides it.
- The Under the hood explanation (#930), and the rulings on a demand and on advice in teaching (#940, #941), take their decisions and their mending from the same module.

## Considered

- **Only the kinds `dose` and `threshold` going back**, as the owner's words name them (#920). A contraindication and a dose adjustment are often filed as recommendations, and a wrong one that only teaching cites then reached the learner without a second author pass. The claim has no field that says it limits a treatment. A figure is told as the rule on signatures tells it (ADR 0033); the rest is a closed list of words (`contraindicated`, `avoid`, `halve`, `at most`, `only if`), and what that misses is shown to the examiner with what the page says.
- **Taking out what leans on a sentence together with it.** That may be a sound contraindication.
- **Sending back a sentence that may not be taken out.** Safest, and a second pass for what is often one word of the teaching: sentences that open with `It` or `This` are common. The examiner has the claim's own words beside it.
- **Putting the claim's own statement in its place.** Checked, but written for no context: a second author's work for the engine.
- **Letting a sentence with a figure take a condition back in.** It could as well take in another drug's.
- **A misquoted teaching sentence shown to the examiner** in place of the send-back, as after the re-check. Cheaper, but nobody can say what that fault is about.
- **Letting the checker correct a sentence.** He would then write facts that nobody checks.
