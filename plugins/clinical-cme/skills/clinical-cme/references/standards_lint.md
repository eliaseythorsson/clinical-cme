# The lint

Part of the rulebook (`standards.md`), kept in its own file: the author reads it when `cme.py
keys` prints a problem or a finding to review (`author.md` §4).

`cme.py finish-prepare` lints a round prepared ahead, while nobody waits; `cme.py keys
<folder> --plan <plan>` runs the same checks for the author. It prints file names, key ids,
section names and counts only.

| Category | What | Then |
|---|---|---|
| **Blocking** (definite) | a key header that is missing or malformed (rule 9); a kit that is missing, a question without its section in `kit_questions.md`, a missing section of `kit_case.md`, a prepared block that is missing, empty, unclosed or names no item, element or kind of the round, or, with listening on, a kit without `## Listening`, a topic without its line there, or a topic line whose `names:` field is empty or not plain text (a link, markup); with the plan's `under_the_hood` true (or its basis question skipped), a last kit without `## Under the hood`, a section with neither a note nor a `none:` line, two notes, a note in another kit or for no item of the round, or one out of form (no heading line, a `#` heading inside, over 150 words, no closing `How this changes what you do`) (rule 8); with the plan's `basis_question`, neither one focused question with `basis: yes` nor a `## Basis question` section with a `none:` line in `kit_questions.md`, or both, or two such questions, or one that retests a gap; without it, a `basis` line or that section; the words "basis question" in the text to present (rule 14) | Nothing is stashed until it is corrected. |
| **Judgement call** (heuristic) | an abbreviation in the presented text that is not spelled out where the session first shows it (rule 5); a case or short question that counts time both from now and from a numbered day (rule 6); a card whose key nests with one of the plan's `card_facts`: a statement key with known keys under it, or a fact key under a known statement (rule 13, only new facts) | The author revises once (`author_revise.md`, Parts `revise`); what the lint still finds is accepted, and listed as a warning. A round is never left unprepared over a heuristic. |
| **Warning only** (keywords) | with listening on: a topic line without a `names:` or a `broad:` field (rule 8's Listening section) | Never blocks and never sends the author back, so that a kit written before the field still goes through; listed as a warning. The examiner then gives the keywords to `listen-match` itself (`listening.md`). |
| **Warning only** (figures) | with figures on: a kit without `## Figures`, a finding line out of form or naming an item or rubric element the kit does not have, more findings in the round than the plan's `figures.prepared` (with Economy, findings and visual cards together: rule 13); once a checker has run, a finding without one figure in form and without `none found` (rule 8's Figures section) | Never blocks and never sends the author back: the finding lines are listed as warnings. A finding without its figure sends that kit's checker back once, with the listening candidates (`evidence_check.md` §7); what is still found is then listed as a warning. |

What the heuristics look at, so that a finding can be judged:

- **Abbreviations**: every token of two to six capital letters (a plural "s" allowed), in the
  order of rule 5.1, at its first appearance. It passes when it is on the list of rule 5.2,
  when it is a Roman numeral, when an expansion in brackets follows it, or when it stands
  first in brackets after its expansion. A word written in capitals for emphasis is flagged
  too: do not write one.
- **Time anchors**: phrases that count from now ("3 hours ago", "since this morning",
  "yesterday", "last night") against phrases that count from a numbered day ("day 3",
  "hospital day", "the third postoperative day", "POD 2"), within one short question, or
  within the case and its bank together. Periods of months or years ("stopped smoking ten
  years ago") are not counted.

- **Known facts**: a card's key against the plan's `card_facts`. A statement key
  (`gentamicin/endocarditis`) is flagged when a known key starts with it
  (`gentamicin/endocarditis/dose`); a fact key is flagged when the learner has its first two parts
  as a statement (not a card with `update: yes`, which rewrites one the learner keeps). The finding does not say a blank is wrong: check that each known fact stands in
  the statement as plain text, and that a fact under a known statement gets no card of its own.
  A key the learner has itself is the blocking repeat, not this.

- **Listening keywords**: each topic line's `names:` and `broad:` fields. A field is in form
  when it holds at least one keyword, in plain words separated by `;` (no link, no markup). A
  field out of form blocks; a missing one is a warning. No episode is looked at: the kits name
  none.

- **Figures**: a finding line starts with a rubric element's id (`case.2`, `Q4.1`) or a short
  question's key id and `decisive`, then `| must show: …`; the element must be one of that
  item's rubric (the case's figures always go with an element). Under it, a figure line is in
  form with three fields: an http(s) link, the source, and `look: …`. One figure per finding.
  Whether the page shows the finding is the checker's work, not the lint's.

The findings themselves name content, so they are written to `lint.md` beside the sealed
files, for the author only; the examiner never opens it.

**Claims first** (blocking, only with the plan's `claims_first` true: a round prepared ahead with
the setting on, written to `author_claims.md`). A prepared block (every kind but `reveal`) whose
factual sentences do not each end with claim ids in square brackets (`[qc3]`, `[qc3, cc1]`); a card
without a `claims:` line; claim ids in the text to present or the results bank; an id cited that
no claims file in the folder holds (`claims_plan.json`, `claims_<part>.jsonl`; checked only when
one is there). What counts as a factual sentence is a simple rule, so it can be tested:

- a block is split into lines, and a line into sentences at `.`, `!` or `?` followed by a space
  and no lower-case letter ("e.g.", "vs." and "et al." do not split), after a list's own mark
  ("1. ", "- ") is taken off; a table row is one sentence;
- headings and source lines (`Source:`, `Sources:`, `Reference:`) are not checked;
- a sentence is factual when, without its links and claim ids, it holds a **digit** or one of the
  words **recommend** (and its forms), **indicated**, **contraindicated**, **first-line**,
  **second-line**, **guideline**;
- it is cited when claim ids end it, before or after its closing punctuation (ids inside it may
  cite its clauses too); an id holds a letter (`[12]` is not one), and a link's text
  (`[NICE](…)`) is not one.

A sentence the rule flags that states no fact is reworded (a count in words, "two of the three"),
never given an id it does not rest on.

**Rank words** (claims first, issue #423): a sentence that cites claims and holds a word of rank
or comparison (**main**, **only**, **first-line**, **second-line**, **strongest**, **preferred**,
**equal**, **best**, **most**, **least**, **always**, **never**; "mainly", "equally", "first
line" the same; "at least" and "at most" are bounds, not ranks) that none of its cited claims'
statements holds ("only" before a figure, "only 38%", is not counted). In a key's prose it is
**blocking** (the key is what the learner is graded against, and `keys` finds it before the round
is handed in), but after the one revision it never stops the round: the sentence is shown to the
examiner in the draft; in a prepared block a **warning**
(the item check reads the teaching, and after the revision a teaching sentence it still finds
beyond its claims is taken out). Off, none of this is checked, and the draft leaves brackets
alone; on, the draft takes the ids out of the blocks it offers the examiner.
