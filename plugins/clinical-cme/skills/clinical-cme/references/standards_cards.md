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
| `update` | optional: `yes` only on a card that rewrites one the learner already has (see below) |

**Only new facts.** The plan's `card_facts` lists the fact keys the learner already has cards
for, grouped by subject (`{"levetiracetam": ["status-epilepticus/dose"]}` is
`levetiracetam/status-epilepticus/dose`). Before writing a card, look its key up there: a fact
the learner has gets no new card, even when this round touches it again. Use the same key for
the same fact (look under the subject first) rather than coining a near twin. The one exception:
when the source you check now says something different from what that fact said (a new dose, a
changed threshold), write the card again under the **same** key with `update: yes`; it replaces
the learner's card, which restarts as new in their deck. A known key without `update: yes`, or
`update: yes` on a key the learner does not have, is a blocking problem; at `save` a repeat is
not released.

**Caps.** At most `card_caps` in the plan per item: an MCQ 3, a focused question 6, the case 10
(with Economy usage 2, 3 and 5). When an item touches more facts than that, keep the ones a wrong
answer would hurt most. **Flashcards off**: `card_caps` is 0 for every type when the learner
turned flashcards off; write no cards and no `## Cards` section (a card is then a blocking
problem).

**Checked.** Every card is source-checked by the checker against the learner's guideline region
(`evidence_check.md` §8; issue #103), in either usage mode. The checker alone decides a card's
status: it writes one line per card in its evidence file, `verified` with the source and date it
checked the fact against (these go on the card's back, and may differ from the ones you cite),
or `dropped` with the reason. Never write a `status` line in a card: the lint refuses it. A card
the check drops, or leaves without a verdict, is never released; you do not rewrite it.

**Rewrites.** When the plan has `cards_rewrite` (cards the learner flagged wrong on their deck,
or whose source changed), write each listed fact again, from its source, in the first kit of the
round under `## Cards`, as `<!-- card: rewrite -->` instead of an item id, with the same fact key,
the card's tags as listed (its topic id first) and `update: yes`: a rewrite is an update of that
fact key (the listed keys count as known). It names no item and has no cap; the lint refuses a
rewrite whose fact key the plan does not list or that is not marked `update: yes`. It is checked
like any card, released with the round once verified (whatever items were graded) as an update,
and takes the old card's place in the deck, restarted as new.

`cme.py keys` and `finish-prepare` block a card that is malformed (a `status` line included),
names no item of its kit, lacks its item's topic among its tags, goes over its item's cap,
repeats a fact key, or repeats one of the plan's `card_facts` without `update: yes`; they name the file, the key and the card's number, never its text.
`finish-prepare` then counts the checker's verdicts and sends the checker back once for a card
without one; `save` releases only the `verified`.

**Requested cards.** A card the learner asks for in a round (`requests.md` §4) is written by the
examiner after its item is graded, in `requested_cards.md` rather than a kit, by this same rule:
it names a graded item, or `round` with a graded item's topic among its tags, and no tag is the
topic of an item not graded yet; at most 10 a round. None with flashcards off. A fact key the
learner already has a card for (or one on the plan's `cards_rewrite`) is refused unless marked
`update: yes`, as in a kit.
`cme.py request-card` checks it as the lint checks a kit's; the checker's verdict goes in
`evidence_requests.md`, and only a `verified` one is released, with the round's cards.
