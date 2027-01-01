# The checker rules on what a round asks for, and can only take away

In one round a learner was marked down for leaving out a test, and then advised to have it repeated, though his patient's illness was evident without it and the claims bank held three claims against it. Every check had asked whether what was cited is true. None had asked whether the action should be taken in that patient. The engine now finds what limits an action (#937), shows it to the examiner before he marks (#938) and to the author, who names what supports the action (#939). But the author judged his own demand, and the examiner saw it only once the learner had been asked.

Decided with the owner on 2026-12-31 (#936); how it is carried out, on 2027-01-01 (#940). Amends ADR 0004 and ADR 0034, and adds to the table of ADR 0051.

## Decision

**The one checker of a round prepared claims first rules on each action that the round asks for. The engine carries the ruling out, and a ruling can only take a demand away.** There is no new helper, no new search and no second pass for a demand that can be made optional.

- **What he rules on is a list that the engine writes** as the check begins (`demands_to_check_<part>.jsonl`, `demands.py`): each action of a rubric that costs a mark, each MCQ's keyed option and each focused question's best answer, with the words of the claims that support it, what goes wrong without it, at most five claims of the whole bank that limit it, the nearest first, and why it stands by its author where he answered those. Reasoning is not on it, nor what is optional already. A claim's words stand once, and the claims that limit share 6,000 characters a part. Without a bank to search the list says so, and the rulings rest on the round's own claims.
- **The blind solve comes first.** No start and no brief opened before the solver's files are written names the list (ADR 0034).
- **One of three rulings, with a short reason, for this patient**: it `stands`, it is `optional`, or it is `wrong`. It stands only if a claim that supports it says that the action should be taken in such a patient, not only that it exists or is one of several, if something would go wrong here without it, and if nothing limits it here. **In doubt, optional.** What the checker knows himself may take a demand away and never hold one up.

| Ruled on | It stands | `optional`, or no ruling that can be read | `wrong` |
|---|---|---|---|
| An action of a rubric | It counts | It becomes an optional element at once, and its teaching leaves the kit | The same, and the examiner is told that it is wrong for this patient: it earns nothing |
| An item's main decision: the rubric's, where that is an action; an MCQ's keyed option; a best answer whose rubric has no such decision | It counts | The item goes back to the author once. Without a ruling the check is not whole, and the checker is started again on that part's items | The item goes back once |
| A best answer beside such a decision | | The examiner is shown that it asks for more | The same |

- **Nothing goes back twice.** A main decision that still does not stand after the revision is shown to the examiner as a key to correct: he scores it by what its claims support for the patient, takes no mark for leaving it out and records no gap from it.
- **An item whose last action that counted was made optional goes back once as well.** As its author leaves it, it is kept. An item that never asked for an action is none of these.
- **A ruling is on the words it was given on.** The engine finds an action on the list by what it asks for and what it rests on, never by its number. One that reads otherwise by now has no ruling. One made optional stays so, whoever asks for it again on the same support. It is written as its author would write one (`do [optional]`), and called `unconfirmed` only where it was its support that fell (#939).
- **A ruling on what is not on the list counts for nothing.** So the checker can neither add a demand nor bring an optional one back.
- **The rulings are carried out before anything else is settled.** A claim that only an action made optional, or its teaching, rested on then bears on nothing. It sends nothing back, though it be a dose (ADR 0051), and so does a finding in that teaching.
- **What else in the round asks for the same action stays where it is**, and is the examiner's to deal with as for every optional action: the draft names it above its block, and the action is on the list of what not to advise (#938).
- **What became of the demands is counted** in the round's usage record: how many he ruled on, made optional, called wrong, and sent the round back. `stats` shows them by round and as medians. Nothing printed or kept there names an item.

`cme_engine/rulings.py` says what a ruling means, `claims_checks.py` carries it out. What is wrong with a main decision (`main_decision`, `no_action`) has its place among the kinds of fault in `mending.py`.

## Consequences

- A test that only stands on a list of the work-up, as in that round, costs nobody a mark and is not taught, though its author named a claim for it and no second pass was made.
- One reader's word is enough to take an action's mark away. A supported action may be lost that way, and the learner who leaves it out then hears nothing of it. That is accepted: the owner chose the safe direction. Above about a quarter of the actions made optional the rule is looked at again (#936), and the record shows the share.
- The checker reads about 1,700 characters of rules more, and the list. He writes a line for each demand.
- A wrong `stands` is caught by nobody before the examiner, who sees the same claims as he marks.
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
