# Rule 13. Cards

<!--if apart-->Part of the rulebook (`standards.md`), in its own file for the checker, with rule 15 after it.<!--end-->

<!--if cards-->The author writes the round's **cards** when the round is prepared, with the keys and the kits:
cloze flashcards for the facts a physician has to have by heart, for **every important fact each
item touches**, not only the ones the learner is likely to miss (ADR 0017). Cards are sealed in
the kit like the key: the learner sees an item's cards only once that item is graded, and an item
never reached keeps them sealed. Mechanisms, the reasons behind a decision and judgement calls ("restart once clinically
reasonable") never become cards: a blank holds a fact one can check (a drug, a figure, a criterion).

**What makes a card.** A drug and its dose per kg with the maximum; an infusion rate; how a drug
is drawn up and given; a threshold that changes a decision; the organisms to cover. A fact a
clinician looks up rather than knows, and a fact the item did not touch, get no card.

**One fact, one blank** (#664, ADR 0039). A card is one self-contained fact with exactly one
blank, `{{c1::…}}`, in at most two sentences that name the subject and the setting. Blank the
fact, never the subject or the setting; another fact may stand as plain text where the setting
needs it, never one that gives the answer away. A regimen is split, a card per fact, and a list is
never one blank. The explanation goes in `context`, never into the cloze.

**Where.** In the item's kit (`kit_questions.md` for a short question, `kit_case.md` for the
case), under a heading `## Cards` placed before `## Listening`. Never in a sealed file: a card
there is a blocking problem, so that no card can sit near a `present` block.<!--end-->

<!--if cards-->**Form.** One block per card, naming its item's key id:

```
<!-- card: Q1 -->
fact: gentamicin/endocarditis/dose
cloze: In streptococcal endocarditis, gentamicin for synergy is given IV at {{c1::3 mg/kg}} once daily.
context: Synergy with a penicillin for a fully susceptible streptococcus. It is given with the penicillin, not instead of it.
tags: CARD-04, CARD-04c
source: ESC Guidelines for the management of endocarditis
date: 2023
guideline: ESC-ENDOCARDITIS-2023
<!-- /card -->
```

| Field | Holds |
|---|---|
| `fact` | the card's **fact key**, lower case, words joined by `-`: `<subject>/<context>/<what>` (`levetiracetam/status-epilepticus/dose`); its first two parts are its group. One key, one card: the same key twice in a round is a problem. A statement key `<subject>/<setting>` is an older card's, refused on a new one |
| `cloze` | the fact: at most two sentences that make sense alone, with exactly one blank `{{c1::…}}` (a hint after a second `::` is allowed), in the plan's units (rule 3) |
| `context` | one to three sentences, no blank, on the back only: the first says when this fact is the one that matters; any after it explain the fact (why, the caveat), from the card's own `source`, each checked (below) |
| `tags` | the item's blueprint tags: its topic id, and its sub-topic id where the key header has one |
| `source` | the guideline or document the fact (and its context) is from, as the kit cites it (rule 2): the card's tagged guideline (`guideline`) where that guideline states the fact; when it does not, another reputable source, said openly with the mark `(not in <tag>)` naming the card's tag (`source: ESH 2023 hypertension guidelines, pregnancy section (not in ESC hypertension 2024)`). No mark on a card with `guideline: none` |
| `date` | the source's date: `YYYY`, `YYYY-MM` or `YYYY-MM-DD` |
| `guideline` | the guideline tag the fact rests on: one of the tags its item's sub-topic cites in the plan (`[ESC ACS 2023]` → `ESC ACS 2023`, as cited now: a superseded tag is already replaced there), or `none` when it rests on another source (a product text, a paper). Required when the sub-topic's decision points cite a tag; it is how a card is suspended when that guideline changes (below) |
| `update` | optional: `yes` only on a card that rewrites one the learner already has (Only new facts) |
| `visual` | optional: only on a card whose fact is **seen** (an imaging sign, an ECG pattern, a rash, a smear): one line on what an image of it must show (`visual: CT with ground glass inside a complete ring of consolidation`). Never a link: you do not search for figures |
| `figure` | the **checker's**, never yours: the figure it verified for a `visual` card (`evidence_figures.md`), or `none found`. Shown on the card's back only, as a link with what to look at |<!--end-->

<!--if apart-->**Only new facts, the caps, one figure with Economy, what `cme.py` blocks.** In
`standards_cards_writing.md`: for whoever writes cards, not the checker.<!--end-->

<!--if checker cards-->**Checked.** Every card is source-checked by the checker against the learner's guideline region
(`evidence_check.md` §8; issue #103), in either usage mode. The checker alone decides a card's
status: it writes one line per card in its evidence file, `verified` with the source and date it
checked the fact against (these go on the card's back, and may differ from the ones you cite),
or `dropped` with the reason, then deletes from the kit any sentence of `context` after the first
that source does not state (the card stays). For a card with a `guideline` tag it checks that guideline first;
a fact the tagged guideline does not state may still be verified from another reputable source,
and the back then says so: the checker's source carries the same `(not in <tag>)` mark. A card
the check drops, or leaves without a verdict, is never released; you do not rewrite it.<!--end-->

<!--if apart-->**Rewrites, suggestions and a changed guideline.** In `standards_cards_rewrite.md`, read only
when the plan has `cards_rewrite` (the author) or a kit holds a `<!-- card: rewrite -->` or a
`<!-- suggestion: declined -->` block (the checker).

**Requested cards.** A card the learner asks for in a round is the examiner's: `requests.md` §4.<!--end-->

## Rule 15. No pure-recall MCQs

<!--if mcq-->An MCQ whose only point is recalling a fact (a dose, a named organism, a threshold, an imaging
sign's name) is not written. The fact becomes a **card** on an item of the round (rule 13), and
the MCQ slot tests a **decision or an interpretation**: what to do for this patient, or what
these findings mean. The fact may still be needed to answer; it is never all the answer needs.

1. **How to decide.** Read the lead-in and the options with the vignette deleted. If a learner
   who knows the fact now picks the keyed option as surely as before, the MCQ is pure recall:
   the vignette only dresses the fact. If the vignette decides between options (an age, a renal
   function, an allergy, a result that changes the drug, the dose or the next step), it is not.
2. **What to write instead.** Keep the topic, the sub-topic and the reason the plan gives; put the
   patient's features to work, so that the keyed option is right for this patient and a
   distractor is right for a neighbouring one (`question_design.md` §6). Give the fact its card
   unless the plan's `card_facts` already has it; it counts against the MCQ's cap, and with
   flashcards off it gets none. The rule holds all the same.
3. **The example.** "A man with neutropenic fever has a reversed halo sign on CT: which organism
   is most likely?" is pure recall: the stem names the sign, and the answer is its textbook
   association. Written to this rule, the card carries the sign and the organism, and the MCQ
   gives the CT and the patient on voriconazole prophylaxis and asks for the next step in
   treatment, so that the learner has to read the finding and act on it.<!--end-->
<!--if checker-->4. **Checked.** The checker reads every MCQ against this rule and flags a breach in its
   evidence file (`evidence_check.md` §1.2); the author then rewrites the item once
   (`author_revise.md`). Focused questions and the case are free text and are not judged by it.<!--end-->
