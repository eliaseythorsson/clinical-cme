# Case and question design

<!--if apart-->Read this before writing any item: it is how items are designed, for whoever writes them — the
author agent (`author.md`), or the assistant running the round when there is none. The rules
every item must meet are numbered in `standards.md` (the rulebook) and cited here by number.<!--end-->
The goal is that the learner reasons from the same information a clinician would actually
have at that point in the encounter, and that nothing in the format, the order of
presentation or the choice of tests reveals the answer before they commit.

<!--if apart-->
## 1. Topic blinding

Rule 1 (`standards.md`), all of it: the presented text, the blocks, tool activity, reasoning,
the questions' feedback, a requested domain, no previews. Sections 2–4 below are how an item
is designed so that its content does not give it away either.<!--end-->

## 2. Short questions first, and on other topics

The short questions — the MCQs and any focused questions (`question_design.md` §11), in that order, in one message —
are presented, answered **and given their feedback before** the case is shown
(`config.item_order` `mcqs_first`). The case therefore cannot help with them. To stop them, and
the teaching in their feedback, from cueing the case, they must be about something else
entirely. Everything below about MCQs applies to focused questions too. `plan` enforces this:

- **Only the theme** (the plan's `block`), or a domain asked for, may be shared with the case.
- **No MCQ is related to the case topic.** Related means a blueprint cross-reference in either
  direction ("(see RENAL-02)", "(see also PULM/HEME)"), a shared reference, or a shared
  significant word in the topic labels (for example two "sepsis" topics).
- Off the theme, MCQs prefer domains different from each other as well.

Each MCQ and focused item from `plan` carries a `separation` note. The selector works on topic
labels; you must also check the content:

- No MCQ or focused stem, option or explanation may name, test or hint at the case's diagnosis, its
  leading alternatives, its key investigation or its management, even through a shared
  mechanism. For example, with a hyponatraemia case, avoid an MCQ on thiazide adverse effects
  or on osmolality. The explanation counts double now: the learner reads it minutes before the
  case, so an evidence briefing must not teach anything the case tests.
- The short questions are written before the case. The case is then written to stay clear of
  them and of what their feedback will teach: if the planned case topic cannot be kept apart from a question already
  drafted, change the case's angle or decision point, not the question.
- If a selected MCQ topic cannot be written without touching the case, pick another untested
  topic from a different domain and record it as `new` with the reason.
- MCQs on related themes stay apart in a later round, not in this one.
- The short questions must not cue one another either: no two share a diagnosis, key test or
  drug, and a focused question's vignette must not answer an MCQ presented beside it.

## 3. Standard information: always provide it, whether or not it matters

Every vignette carries the same scaffolding, so the presence of a section is never a
clue. Write it as a ward clinician would document it.

**History** (always all of these, concise):
- Presenting complaint and history in the patient's or referrer's words, with the
  timeline.
- Past medical history: 2–4 items, mostly common conditions, usually including at least
  one that is not relevant to today's problem.
- Medications, including over-the-counter drugs and supplements, with doses where a
  clinician would know them. Allergies.
- Social history: occupation, living situation and functional status, smoking
  (pack-years), alcohol (units or grams per week), other substances, and recent travel
  ("none", or something ordinary, as the default).
- Family history: usually vague and non-contributory, the way patients actually report
  it ("father had 'heart trouble', died at 78; mother has thyroid problems; no known
  inherited conditions").

**Hospital cases (ED, ward, ICU or consult): the standard admission workup.** Always give:
- Vital signs: temperature, heart rate, blood pressure, respiratory rate, SpO₂ with
  oxygen delivery, and weight when relevant to dosing.
- Full blood count: haemoglobin, white cell count with differential, platelets.
- Basic metabolic panel ("chem-7"): sodium, potassium, chloride, bicarbonate, urea,
  creatinine (with eGFR), glucose.
- 12-lead ECG, reported as a clinician would read it (rate, rhythm, axis, intervals,
  conduction, ST and T waves).
- Chest X-ray, reported as a radiologist would describe it.

Add the tests a typical emergency department or admitting team orders for the chief
complaint, whether or not they help: for example CRP, liver panel, albumin, calcium,
magnesium, phosphate, INR/APTT, troponin, lactate, venous blood gas and urine dipstick.
Choose them by the presenting problem and setting, never by the answer. Raw numbers
only (rule 3).

**Outpatient cases**: vital signs and BMI, plus "recent routine bloods" a GP would
have (FBC, basic panel, HbA1c, lipids, TSH, eGFR/urine ACR as appropriate to the
patient).

**ICU cases**: the admission set plus an arterial blood gas, lactate, current
ventilator or vasopressor settings, and fluid balance.

**Paediatric, obstetric and other specialties**: use the equivalent routine baseline for
that setting, defined once in the onboarding blueprint and applied to every case.

## 4. Non-routine tests: the rarity budget

The commonest way a case gives itself away is through which tests were done. A urine
electrolyte panel, a renin–aldosterone ratio, ANCA, a free light chain assay, an
ACTH level or a cardiac MRI announces the diagnosis.

- In the opening of a case, include **no more than one** result beyond the standard
  workup, and only when it is realistic that it is already available at that point (for
  example a CT head done in the ED for confusion, or a CT pulmonary angiogram for
  pleuritic chest pain and hypoxaemia). It should be justified by the presenting
  complaint, not by the diagnosis.
- Specialised results (urine electrolytes and osmolality, autoantibodies, hormone
  levels and dynamic tests, genetic tests, specialised imaging, biopsy or cytology,
  CSF beyond basic studies) are not handed over up front. The learner has to ask for
  them (`case_formats.md` §5). The decisive test least of all: rule 7.
- When a key clue must be present at the start (an exposure, a medication, a family
  history), write it at the same level of detail as the surrounding unremarkable items
  and place it among them. It must never be the only unusual detail in the vignette.
- Add one or two genuine but non-contributory findings (mild macrocytosis in a regular
  drinker, an old right bundle branch block, a calcified granuloma on the X-ray). They
  are realistic noise, not traps: each must be explainable in the feedback as incidental.

### Base rates

Do not make every case a rarity. Across rounds, roughly two thirds of cases should
resolve to common or high-stakes diagnoses where the test lies in management, thresholds
or a recent guideline change; no more than a third should be uncommon diagnoses. When a
rare diagnosis is the target, the vignette should be compatible with two or three common
alternatives as well.

<!--if apart-->
## 5. Case formats

In `case_formats.md`, for the case.

## 6. MCQs (single best answer)

In `question_design.md`, for the short questions.

## 7. Difficulty and conventions

- Pitch: rule 4, from the learner's own paragraphs in the plan's profile (which decisions are
  tested, and for an exam aim which sources key them). Guidelines: rule 2. Units and drug
  names: rule 3.
- Abbreviations: rule 5. Timings: rule 6, one anchor per case. The decisive test: rule 7.
- Cases are fictional. Never request or include identifiable patient information.<!--end-->

## 8. Pre-flight check (in the sealed draft, before sending)

Check every line that applies and record the outcome in the sealed file as one line: the
numbers that pass, and for each that fails the fix you made ("pre-flight 6, 10–13 pass" or
"pre-flight 1–5, 7–9 pass; 4: added the family history"). `sealed_questions.md` carries lines 6
and 10–16, `sealed_case.md` lines 1–5, 7–9 and 14–16; with no case in the round, only the lines
that apply. The
text the learner will see goes between `<!-- present: questions|case -->` and
`<!-- /present -->` exactly as it will be sent: `cme.py save` copies it into the log. Do not
work through the list in your thinking: there it would expose the content it checks.

1. Could a clinician guess the diagnosis from the list of tests alone?
2. Is any detail present only because it is the answer?
3. Does any word (title, heading, lead-in, eponym, test name, unusual exposure) point to
   the topic?
4. Are all standard sections present (history incl. family and social history, vitals,
   FBC, basic panel, ECG and chest X-ray for hospital cases)?
5. At most one non-routine result in the opening, justified by the complaint?
6. Are the short questions unrelated to the case in content as well as by topic ID (not its
   diagnosis, differential, key test or treatment), with homogeneous options and varied answer
   positions? Would reading them **and their feedback** first make the case easier? If so,
   change the question — or, when the questions were drafted first, the case (§2).
7. Have any tool calls, searches or task items named the topic? If so, change the plan.
8. Is the vignette clearly different from every `already_used` and `recent_cases_any_topic`
   entry: patient, setting, presentation and twist (§10)?
9. If this round has a drill, is the trap fair, avoidable from the data given, and invisible
   as a trap (`drills.md`)?
10. Does each focused question ask for exactly one decision, open-ended (no options), with the
    reasoning required in the lead-in (`question_design.md` §11.2)?
11. Does it have one best answer under the learner's guidelines, with the acceptable
    alternatives and the unacceptable answers written in the key before it is sent (`question_design.md` §11.3)?
12. Can it be answered from the vignette in a few lines and about three or four minutes, without
    any datum that is there only because it is the answer (§4)?
13. Is each focused question different from every `already_used` stem for its topic, and from
    the other short questions (§2)?
14. Rule 5: is every abbreviation spelled out where the session first shows it (the questions,
    then the case, then the bank)?
15. Rule 6: does each short question, and the case with its bank, count time from one anchor?
16. Rule 7: is the result of a crux test (a source says that it changes what is done here) out of every
    stem and out of the case's opening: in the bank and on its "Add if not ordered" line, or the
    question's aspect is `testing`?

Fix anything that fails before presenting the round.

<!--if drill-->
## 9. Drills: provoking a known thinking pattern

Only when the plan attaches a `drill`: how the case (or a focused question, `question_design.md` §11.5) is built
around it, the drill codes and what the feedback and the round JSON record: `drills.md`.<!--end-->

## 10. Novelty: never reuse a vignette

`plan` lists, for each chosen topic, the cases and MCQ stems already used (`already_used`),
plus the most recent cases on any topic. A re-test of the same topic must use a different
patient, setting, presentation and twist; the decision point may be the same (`question_design.md` §6). Where the
blueprint has two levels, the plan names the sub-topic (`subtopic`) and its decision points:
the item is written to that sub-topic, so the disease returns on schedule while what is asked
of it rotates; `already_used` carries each earlier stem's sub-topic. The key
headers keep what later rounds are compared with: the case's compact description, each short
question's `stem_summary` and each focused question's `aspect` (rule 9).

<!--if apart-->
## 11. Focused questions (mini-case, one free-text decision)

In `question_design.md`, for the short questions.<!--end-->
