# Question design: MCQs and focused questions

<!--if apart-->`case_design.md` §6 and §11, in their own file: read with it when you write the short questions
or their kit. A § without a file name is a section of this file.<!--end-->

<!--if mcq|mend !mend|weak_options|unreal_datum-->
## 6. MCQs (single best answer)

- Clinical stem (patient, setting, findings) followed by a single, focused lead-in
  question ("What is the most appropriate next step?"). The lead-in must be answerable
  before reading the options.
- It tests a decision or an interpretation, never a fact recalled for its own sake: that fact
  becomes a card (rule 15, `standards_cards.md`).
- Four or five options, homogeneous in kind (all diagnoses, all tests or all
  management steps), similar in length and specificity. The correct option must not be
  the longest, the most hedged or the only one using guideline language.
- Distractors must be plausible to a competent clinician, at least two of them tempting: the right
  action in a neighbouring scenario, an outdated recommendation, the correct drug at the wrong time.
- Vary the position of the correct answer between items and rounds.
- Each result in the stem is one a team would have at that point. The rarity budget holds: the
  stem carries data that bear on several options, not only on the correct one.
- When re-testing an open gap (the plan's `retest_gap`), put the same decision point in a new
  clinical context: it tests transfer, not recall. The key header names the gap (`retests: G0007`, rule 9).
- Each stem stands alone: no "the patient above", and no reference to the case.
- Write the key before the stem (in the sealed file: the correct answer and its one-line
  reason, then a few words per distractor on the scenario in which it would be right). One
  without such a scenario is not plausible; replace it.<!--end-->

<!--if focused-->
## 11. Focused questions (mini-case, one free-text decision)

A focused question sits between the MCQ and the case. Like an MCQ it is short and on one topic;
like the case it is answered in the learner's own words and graded on the reasoning. It tests
one decision point and shows *why* the learner chose what they chose, which an MCQ cannot.
`plan` gives each one a topic, a reason and an `aspect_hint` (the aspect tested least
recently). Use the hint unless the item re-tests an open gap: then ask about the gap's decision
point, in a new clinical context (§6, transfer). If the hint fits the topic badly (a prognosis
question on a topic where nothing about prognosis changes care), take the next-best aspect.

### 11.1 The vignette (about 100–200 words)

- Patient (age, sex), setting, presenting problem with its timeline.
- Relevant history in one or two lines: past history (including one item that does not
  matter), medications with doses where they matter, allergies; social history when it could
  matter.
- Vital signs, and the results a clinician would actually have **at this decision point**: the
  routine set for the setting (`case_design.md` §3), abbreviated to what bears on the question
  and on its plausible alternatives. Units as in rule 3.
- One realistic but non-contributory finding.
- The rarity budget (`case_design.md` §4) and rule 7 hold. One exception: for an
  `interpretation` question the result to interpret is given — that is the question — but it
  must be one a team would plausibly have, and the vignette must still fit two or three
  alternatives.

### 11.2 The lead-in: one decision, open, reasoned

End with a single question that asks the learner to commit and to justify. Patterns by aspect:

| Aspect | Lead-in pattern |
|---|---|
| `diagnosis` | What is the most likely diagnosis, and which findings favour it over the main alternative? |
| `interpretation` | How do you interpret these results, and what do they mean for this patient now? |
| `testing` | What single investigation would you do next, and how would its result change what you do? |
| `management` | What would you do now? Be specific (drug, dose, route or target where it matters) and say why. |
| `disposition` | Where should this patient be managed (or can they go home), and why? What would change that? |
| `prevention` | What would you recommend to prevent this or its recurrence, and why for this patient? |
| `prognosis` | What would you tell the patient about the likely course, and what drives that estimate? |

- Exactly one decision. No "list", "name three" or "discuss"; no two-part questions on different
  decisions. Asking for the reason, or for what would change the decision, is part of the one
  decision.
- The question must be answerable without options (there are none) and in a few lines.
- Test what changes care — a threshold, a choice of drug, a next step, a red flag — not trivia
  (eponyms, percentages, history) unless that number drives the decision.
- The lead-in must not name the diagnosis when the aspect is not `diagnosis` unless a
  clinician would already know it at that point (then the vignette says so, as a referral
  would: "admitted with confirmed …").

### 11.3 The key (sealed, written before sending)

In `sealed_questions.md`, for each focused question:

- **Best answer** in two to four sentences, with the guideline or evidence it rests on (to be
  verified before grading; put the searches on the verification list).
- **Rubric**, in the key's rubric block (`standards.md` rule 9), which the examiner marks in the
  grading form: two to four elements (five where two actions part), each one line — usually
  (1) the decision; (2) the decisive reason or discriminating finding; (3) the safety element,
  threshold or dose that matters; (4) optionally, what should change the decision.
- **Acceptable alternatives** (defensible under current guidance or regional variation, and
  how they score) and **unacceptable answers** (unsafe, outdated) — decided now, not after
  reading the learner's answer.
- `aspect` and `stem_summary` (in the key header), and the separation check against the case
  and the other questions.

### 11.4 Presentation

Focused questions follow the MCQs in the same message, numbered on ("Question 4 — focused").
End the message with one answer prompt covering both kinds, for example:

> For Questions 1–3 reply with a letter; for Question 4 answer in a few lines — your decision and
> why. For each you may add sure / unsure / guess and anything specific you are unsure about.
> Feedback on these comes as soon as you answer, then the case.

Without a case in the round, end with "Feedback comes as soon as you answer."; without MCQs,
ask only for the free-text answers.<!--end-->

<!--if focused drill-->
### 11.5 Drills

When the round has no case, `plan` may attach a drill to the first focused question (never the
patterns that need two stages or a full differential: anchoring, search satisficing, problem
representation, differential). Build one tempting wrong turn into the vignette, as in `drills.md`, and
keep it fair and invisible.<!--end-->
