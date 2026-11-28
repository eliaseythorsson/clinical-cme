# Rule 13. Cards

A rule of the rulebook (`standards.md`), kept in its own file so that a checker can read it alone.

The author writes the round's **cards** when the round is prepared, with the keys and the kits:
cloze flashcards for the facts a physician has to have by heart, for **every important fact each
item touches**, not only the ones the learner is likely to miss (ADR 0017). Cards are sealed in
the kit like the key: the learner sees an item's cards only once that item is graded, and an item
never reached keeps them sealed. Mechanisms and the reasons behind a decision never become cards.

**What makes a card.** A drug and its dose per kg with the maximum; an infusion rate; how a drug
is drawn up and given; a threshold that changes a decision; the organisms to cover. One fact per
card. A fact a clinician looks up rather than knows, and a fact the item did not touch, get no
card.

**Where.** In the item's kit (`kit_questions.md` for a short question, `kit_case.md` for the
case), under a heading `## Cards` placed before `## Listening`. Never in a sealed file: a card
there is a blocking problem, so that no card can sit near a `present` block.

**Form.** One block per card, naming its item's key id:

```
<!-- card: Q1 -->
fact: levetiracetam/status-epilepticus/dose
cloze: In convulsive status epilepticus after two benzodiazepine doses, levetiracetam is given at {{c1::60 mg/kg IV, maximum 4500 mg}}.
context: Second-line drug when seizures continue after two benzodiazepine doses.
tags: NEURO-04, NEURO-04b
source: NICE NG217, Epilepsies in children, young people and adults
date: 2022
guideline: NICE-NG217
<!-- /card -->
```

| Field | Holds |
|---|---|
| `fact` | the **fact key**: `<drug or subject>/<context>/<what>`, lower case, words joined by `-` (`levetiracetam/status-epilepticus/dose`). One fact key, one card: the same fact twice in a round is a problem |
| `cloze` | one sentence that makes sense alone, with **exactly one blank**, `{{c1::…}}` (a hint after a second `::` is allowed). The blank is the fact; the sentence gives the setting that makes it the right answer, in the plan's units (rule 3) |
| `context` | one line of clinical context: when this fact is the one that matters |
| `tags` | the item's blueprint tags: its topic id, and its sub-topic id where the key header has one |
| `source` | the guideline or document the fact is from, as the kit cites it (rule 2) |
| `date` | the source's date: `YYYY`, `YYYY-MM` or `YYYY-MM-DD` |
| `guideline` | optional: the guideline tag the fact rests on, where the item's decision point cites one |

**Caps.** At most `card_caps` in the plan per item: an MCQ 3, a focused question 6, the case 10.
When an item touches more facts than that, keep the ones a wrong answer would hurt most.

**Checked.** Every figure on a card is on the verification list like the kit's, the line ending
with the card's place (`[Q1 card]`), and checked against the learner's guideline region.

`cme.py keys` and `finish-prepare` block a card that is malformed, names no item of its kit,
lacks its item's topic among its tags, goes over its item's cap or repeats a fact key; they name
the file, the key and the card's number, never its text.
