# The checker rules on what a round asks for, and can only take away

In one round a learner was marked down for leaving out a test, and then advised to have it repeated, though his patient's illness was evident without it and the claims bank held three claims against it. Every check had asked whether what was cited is true. None had asked whether the action should be taken in that patient. The engine now finds what limits an action (#937), shows it to the examiner before he marks (#938) and to the author, who names what supports the action (#939). But the author judged his own demand, and the examiner saw it only once the learner had been asked.

Decided with the owner on 2026-12-31 (#936); how it is carried out, on 2027-01-01 (#940). Amends ADR 0004 and ADR 0034, and adds to the table of ADR 0051.

## Decision

**The one checker of a round prepared claims first rules on each action that the round asks for. The engine carries the ruling out, and a ruling can only take a demand away.** There is no new helper, no new search and no second pass for a demand that can be made optional.

- **What he rules on is a list that the engine writes** as the check begins (`demands_to_check_<part>.jsonl`, `demands.py`): each action of a rubric that costs a mark, each MCQ's keyed option and each focused question's best answer, with the words of the claims that support it, what goes wrong without it, at most five claims of the whole bank that limit it, the nearest first, and why it stands by its author where he answered those. Reasoning is not on it, nor what is optional already. A claim's words stand once, and the claims that limit share 6,000 characters a part. Without a bank to search the list says so, and the rulings rest on the round's own claims.
- **The blind solve comes first.** No start and no brief opened before the solver's files are written names the list (ADR 0034).
- **One of three rulings, with a short reason, for this patient**: it `stands`, it is `optional`, or it is `wrong`. It stands if a claim that supports it says that the action should be taken in patients who include this one, or that it helps in this situation, and not only that it exists or is one of several; if something would go wrong here without it; and if no claim found limits this action in this patient. **In doubt, optional**, and a doubt is one about this patient that he can name. That claims were found which limit the action is none: on a large bank nearly every plain recommendation has some, about other patients, doses or times. What the checker knows himself may take a demand away and never hold one up.

| Ruled on | It stands | `optional`, or no ruling that can be read | `wrong` |
|---|---|---|---|
| An action of a rubric | It counts | It becomes an optional element at once, and its teaching leaves the kit | The same, and the examiner is told that it is wrong for this patient: it earns nothing |
| An item's main decision: the rubric's, where that is an action; an MCQ's keyed option; a best answer whose rubric names no main decision | It counts | The item goes back to the author once. Without a ruling the check is not whole, and the checker is started again, once, on that part's items. If he leaves it out again the decision stays as its author wrote it, and the examiner is told | The item goes back once |
| A best answer beside a main decision that the rubric names, be it an action or a diagnosis | | The examiner is shown that it asks for more | The same |

- **Nothing goes back twice.** A main decision that still does not stand after the revision is shown to the examiner as a key to correct: he scores it by what its claims support for the patient, takes no mark for leaving it out and records no gap from it.
- **An item whose last action was made optional does not go back while its main decision stands.** A diagnosis that the rubric names is such a decision, and every rubric with an action names one (#939). Ticket #940 had such an item sent back; that would send sound items back, also when it was only a page that could not be reached.
- **An item that is on no list was not asked about**, and nothing is taken from it: an engine without the list checked it before an update.
- **A ruling is on the words it was given on.** The engine finds an action on the list by what it asks for and what it rests on, never by its number. One that reads otherwise by now has no ruling. One made optional stays so, whoever asks for it again on the same support. It is written as its author would write one (`do [optional]`), and called `unconfirmed` only where it was its support that fell (#939).
- **A ruling on what is not on the list counts for nothing.** So the checker can neither add a demand nor bring an optional one back.
- **The rulings are carried out before anything else is settled.** A claim that only an action made optional, or its teaching, rested on then bears on nothing. It sends nothing back, though it be a dose (ADR 0051), and so does a finding in that teaching.
- **What else in the round asks for the same action** is advice (below), and what of it stays is the examiner's to deal with as for every optional action: the draft names it above its block, and the action is on the list of what not to advise (#938).
- **What became of the demands is counted** in the round's usage record: how many he ruled on, how many of those could be made optional (`actions`: no main decision, keyed option or best answer), and how many he made optional, called wrong, and sent the round back for. `stats` shows them by round and as medians. Nothing printed or kept there names an item.

### Advice in teaching and on cards (#941)

In the round this began with, the advice to repeat the test stood in the teaching of another element than the one marked down, on a claim that only lists the test among several. **So the list also holds, after the actions, what the kit advises beyond what its item asks for**: each such sentence of a prepared block (teaching, the model answer, the reasons against other options, the discharge plan) and each such card. He rules on them in the same three words.

- **What is listed is a rule on words** (`claims_limits.text_advises`, `advice.py`). A part of the sentence orders (`repeat it`), says that it is done (`should`, `is given`, `is stopped`, `the first test`), names something with the patient's going home, or names a test or a drug in a model answer or under `Plan:`. A threshold, a mechanism, a dose or an accuracy does none of these. It may list one too many, which costs a line. A word of a limit does not take a part off it (`only to those with a rash` tells to give it); a plain no does, but not one that means yes (`never let him go without`). It passes over some: of 1,000 recommendations drawn from a large bank it lists 57 in 100, and of sixty that it passed over, read by one model, about one in eight advised something all the same.
- **More than the item does**: it names something that no action of the item that counts names, or asks for an act that none of them asks for (`repeat` where the rubric has `measure`; to stop; to change).
- **Advice for other patients, or for a later turn, is judged for those** (`B is right when …`, `if he bleeds`): it is always listed, and falls with no action of the item.
- **Advice that says no more than an action of its item stands or falls with that action.** It is not listed twice. When the action is made optional, the same advice in the model answer, in another element's teaching or on a card is treated as advice that does not stand.
- **A sentence whose own claim gives just that advice, and names nothing else, is listed only together with a claim that limits it**, as far as 3,000 characters a part go; how many were left off for want of room is said at the end of the list. Else the item check, which holds it against that claim, is enough. A claim that names several is no such claim: taking one of them out of it is the fault this is for. Each card is listed, since it is drilled for months.
- **What does not stand goes nowhere near the author.** A sentence is narrowed if he gives a narrower one, by the rules of ADR 0051. It is taken out where it is that advice and nothing more: it has no figure and no word of a limit, asks to stop or change nothing, nothing in its item that stands names what it is on, and nothing leans on it. So the rule of ADR 0051 that nothing is taken out beside a treatment does not hold here: it keeps what may limit a treatment, and this was ruled to be no such thing. Else it stays, and the examiner is told not to advise it. A card is held back and counted with the others held.
- **Advice without a ruling falls**, unless nobody was asked. It does not stop the check.
- **A card that the learner asks for** is checked by the one who checks those, with what the bank holds against it beside it. **A card rewritten** is of no item, and is ruled on with the kit it stands in. A card already in the deck is not looked at.
- **The Under the hood explanation is not read for advice**: it is on no patient, and asks for nothing (#930).

`cme_engine/rulings.py` says what a ruling means, `claims_checks.py` carries it out. What is wrong with a main decision (`main_decision`) has its place among the kinds of fault in `mending.py`.

## Consequences

- A test that only stands on a list of the work-up, as in that round, costs nobody a mark and is not taught, though its author named a claim for it and no second pass was made.
- One reader's word is enough to take an action's mark away. A supported action may be lost that way, and the learner who leaves it out then hears nothing of it. That is accepted: the owner chose the safe direction. Above about a quarter of the `actions` made optional the rule is looked at again (#936), and the record shows the share.
- The checker reads about 1,700 characters of rules more, and the list. He writes a line for each demand.
- A wrong `stands` is caught by nobody before the examiner, who sees the same claims as he marks.
- An engine from before this would mark an optional action as one that counts, since it does not know the word. So the prepared round stands in the store under a name that such an engine does not read (`packed`, with an empty `payload`): it says that there is no prepared round, writes one live, and leaves the file alone until its own save or preparation replaces it. This engine reads both forms, and uses a round only on the ledger that it was prepared on (`prepared_round.md` §8).
- A ruling leaves no link in the claims bank. The format has a place for one made by a check (ADR 0044, #942), but a ruling does not say which claim decided it.
- Where no checker ran, or an older engine checked the round before the update, nothing is taken away at the preparation, and the examiner's own gate is all there is, as it is in a round not written claims first.

## Considered

- **Letting the checker add what the author forgot to ask for.** Then a model would approve a demand, and the reason behind ADR 0004 holds: nobody could say on what.
- **Sending the round back for each demand that does not stand.** A second pass is a new author and a new checker, for what an optional element settles.
- **Taking the element out of the rubric.** A learner who did it would earn nothing, and the examiner would not be told that it was asked for.
- **Making a main decision optional, or the item with it.** Nothing would be left to ask.
- **Sending the round back for a main decision without a ruling.** The author would mend what the checker forgot.
- **Every best answer as a main decision.** It often says the rubric's decision in more words. What it asks for beside that costs no mark, and would have sent the round back.
- **Finding a ruling by the number of the element.** A line added above it, between the check and the packing, gives the number to another action.
- **A helper of its own for the rulings.** Its start alone costs about 60,000 tokens (ADR 0034).
- **Listing every sentence that advises** (#941). A usual round has about forty. Most say what a cited recommendation says, and the item check holds them against it.
- **Sending back a model answer that advises what does not stand.** A sentence beyond its claims there is the author's (ADR 0051), since the learner is marked by it. This one costs no mark.
