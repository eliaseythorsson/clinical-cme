# The lint with `claims_first`

<!--if apart-->Part of the lint (`standards_lint.md`), read only when the plan has `claims_first`: by that
author and by the round checker's item check (`item_check.md`).<!--end-->

**Claims first** (blocking, only with the plan's `claims_first` true: a round prepared ahead with
the setting on, written to `author_claims.md`). A prepared block (every kind but `reveal`) or a key's prose
whose factual sentences do not each end with claim ids in square brackets (`[qc3]`, `[qc3, cc1]`); a card
without a `claims:` line; claim ids in the text to present or the results bank; an id cited that
no claims file in the folder holds (`claims_plan.json`, `claims_found.json`, `claims_<part>.jsonl`; checked only when
one is there); one id on two claims. In a rubric ids stand only where they open a line (`do [qc1]: …`, rule 9). What counts as a factual sentence is a simple rule:

- a block is split into lines, and a line into sentences at `.`, `!` or `?` followed by a space
  and no lower-case letter ("e.g.", "vs." and "et al." do not split), after a list's own mark
  ("1. ", "- ") is taken off; a table row is one sentence;
- headings and source lines (`Source:`, `Sources:`, `Reference:`) are not checked;
- a sentence is factual when, without its links and claim ids, it holds a **digit** or one of the
  words **recommend** (and its forms), **indicated**, **contraindicated**, **first-line**,
  **second-line**, **guideline**;
- in a **key's prose** it is factual too when it says that a test or a treatment **settles** or **decides**, is
  **needed** (required, necessary) or **should** be done (must, has to), with a digit or without. Not so how the
  item is marked (`At most 3 without the reason`), what is accepted (`Acceptable: …`) or what its own text says
  of the patient (`her INR of 9.2`), but for a dose, a treatment's length or a bound (`above 65`);<!--if apart-->
  `keys` alone asks for the ids of a key's sentences, each named in `lint.md`;<!--end-->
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
(the item check reads the teaching, and a sentence it finds beyond its claims is narrowed or taken
out). Off, none of this is checked, and the draft leaves brackets
alone; on, the draft takes the ids out of the blocks it offers the examiner.
