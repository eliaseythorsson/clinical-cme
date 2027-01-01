# The lint

Part of the rulebook (`standards.md`), kept in its own file: the author reads it when `cme.py
keys` prints a problem or a finding to review (`author.md` §4).

`cme.py finish-prepare` lints a round prepared ahead, while nobody waits; `cme.py keys
<folder> --plan <plan>` runs the same checks for the author. It prints file names, key ids,
section names and counts only.

| Category | What | Then |
|---|---|---|
| **Blocking** (definite) | a key header that is missing or malformed (rule 9); a kit that is missing, a question without its section in `kit_questions.md`, a missing section of `kit_case.md`, a prepared block that is missing, empty, unclosed or names no item, element or kind of the round, or, with listening on, a kit without `## Listening`, a topic without its line there, or a topic line whose `names:` field is empty or not plain text (a link, markup); with the plan's `under_the_hood` true, no `sealed_concept.md`, or one that is not one block for an item of the round (the basis question only where there is no other), is under 500 or over 1,000 words, lacks its heading line or a first paragraph of one or two sentences, has a factual sentence or a later paragraph without claim ids, a paragraph over several lines, a link, a source line or a card (once the checks have mended it, what that left is theirs to judge); any of it in a kit or a key, or an explanation the plan does not ask for (rule 17); with the plan's `basis_question`, neither one focused question with `basis: yes` nor a `## Basis question` section with a `none:` line in `kit_questions.md`, or both, or two such questions, or one that retests a gap; without it, a `basis` line or that section; the words "basis question" in the text to present (rule 14); an assay-unit label rule 3.4 bars (DDU), in any file of the round | Nothing is stashed until it is corrected. |
| **Judgement call** (heuristic) | a D-dimer value whose mass unit has no "FEU" after it (rule 3.4); an abbreviation in the presented text that is not spelled out where the session first shows it (rule 5); a case or short question that counts time both from now and from a numbered day (rule 6); a card whose key nests with one of the plan's `card_facts`: a statement key with known keys under it, or a fact key under a known statement (rule 13, only new facts); a card whose blank reads as a judgement, not a fact (rule 13, #554) | One that the author's last `keys` showed, on text not changed since (the question, the case, the paragraph or the card it is in), is accepted: seen and left alone. For any other the author revises once (`author_revise.md`, Parts `revise`); what the lint still finds is accepted, and listed as a warning. A round is never left unprepared over a heuristic. |
| **Warning only** (keywords) | with listening on: a topic line without a `names:` or a `broad:` field (rule 8's Listening section) | Never blocks and never sends the author back, so that a kit written before the field still goes through; listed as a warning. The examiner then gives the keywords to `listen-match` itself (`listening.md`). |
| **Warning only** (figures) | with figures on: a kit without `## Figures`, a finding line out of form or naming an item or rubric element the kit does not have, more findings in the round than the plan's `figures.prepared` (with Economy, findings and visual cards together: rule 13); once a checker has run, a finding without one figure in form and without `none found` (rule 8's Figures section) | Never blocks and never sends the author back: the finding lines are listed as warnings. A finding without its figure sends that kit's checker back once, with the listening candidates (`evidence_figures.md`); what is still found is then listed as a warning. |
| **Warning only** (grades) | a prepared block (any kind but `reveal`) that states more than one graded recommendation (`feedback_guide.md` §3: a grade at most once a point) | Never blocks and never sends the author back; listed as a warning. |

What the heuristics look at, so that a finding can be judged:

- **Abbreviations**: every token of two to six capital letters (a plural "s" allowed), in the
  order of rule 5.1, at its first appearance. It passes when it is on the list of rule 5.2,
  when it is a Roman numeral, when an expansion in brackets follows it, or when it stands
  first in brackets after its expansion. A word written in capitals for emphasis is flagged
  too: do not write one.
- **D-dimer units**: "D-dimer" followed within one sentence by a value in µg, mg or ng per
  dL, mL or L, with no "FEU" in it or just after it. Write the label ("0.9 mg/L FEU").
- **Time anchors**: phrases that count from now ("3 hours ago", "since this morning",
  "yesterday", "last night") against phrases that count from a numbered day ("day 3",
  "hospital day", "the third postoperative day", "POD 2"), within one short question, or
  within the case and its bank together. Periods of months or years ("stopped smoking ten
  years ago") are not counted.

- **Known facts**: a card's key against the plan's `card_facts`. A fact key is flagged when the
  learner has its first two parts as an older statement card (`gentamicin/endocarditis/dose` when
  `gentamicin/endocarditis` is known; not an update, nor a rewrite, which may split a statement).
  The finding does not say the card is wrong: check that the statement does not already blank
  this fact; if it does, write no card.
  A key the learner has itself is the blocking repeat, not this.

- **Judgement blanks**: each card's blanks, never the sentence around them, against phrases of
  judgement: "clinically" with appropriate, reasonable, indicated, safe or stable; "when",
  "where", "if", "as" or "once" with appropriate, indicated, reasonable, safe, stable or
  feasible; clinical judgement, discretion, case by case, individualised, consider. Blank the
  fact the judgement turns on (rule 13), or write no card. A blank with a figure, "as safe as" or
  "indicated by" is a criterion and passes.

- **Listening keywords**: each topic line's `names:` and `broad:` fields. A field is in form
  when it holds at least one keyword, in plain words separated by `;` (no link, no markup). A
  field out of form blocks; a missing one is a warning. No episode is looked at: the kits name
  none.

- **Grades**: per sentence of a block (headings and source lines left out), each strength mark
  ("Class I, level A", "(Class IIa)", "COR 2a", "strong" or "conditional recommendation", "(weak,",
  "grade 1B", "(2C)", "(B-II)") counts one recommendation; a sentence with none but a quality
  mark ("level of evidence", "LOE", "level B", "low-quality evidence") counts one. "NYHA class II",
  "(class III, BMI 42)", "(weak bilaterally)" and "high-quality CPR" are no grade. Teach the
  point; keep the one grade that changes how firmly to hold it.

- **Figures**: a finding line starts with a rubric element's id (`case.2`, `Q4.1`) or a short
  question's key id and `decisive`, then `| must show: …`; the element must be one of that
  item's rubric (the case's figures always go with an element). Under it, a figure line is in
  form with three fields: an http(s) link, the source, and `look: …`. One figure per finding.
  Whether the page shows the finding is the checker's work, not the lint's.

The findings themselves name content, so they are written to `lint.md` beside the sealed
files, for the author only; the examiner never opens it.

With `claims_first` in the plan, what the lint also checks (claim ids, rank words):
`standards_lint_claims.md`.
