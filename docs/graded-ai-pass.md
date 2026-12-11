# The second reading of a graded or BTS guideline: the brief and the merge

Issue #344 (part of #249; plan #245; the owner's decision of 2026-12-11). The guidelines whose
statements end in a grade marker (`graded`: KDIGO, EASL, Baveno, ESMO, ESGE, BSH and others)
and the BTS guidelines are read by rule (`evidence_rows.py`). Six quality gates in one week
found a new font or layout fault of these rule-only rows each time, while the ESC rows, read by
rule and by a model and merged (`esc-ai-pass.md`), came out near-perfect. So these two families
are read a second time as well, by a model under the generic brief (`guideline-ai-pass.md`,
strength and certainty as printed), and `second_merge` sets the two readings side by side:

- Two rows are one recommendation by their wording, wherever each reading found it (the
  summary, the body).
- They **agree** when strength and certainty agree as printed, normalised ("1" is "strong",
  "LoE 2" is "2", "Grade D" is "d"; a statement of several grades: each alike, in order), and
  their wording is one: the same letters, figures and signs in order. The row is the rule's,
  `rule+ai`, confirmed, with the model's `context` where it read one.
- Where the rule cut the row (its start, its end, a list's items after the stem, a heading read
  into it) and the model read it whole with the same grade, the model's wording is the row's,
  with the rule's marker (`ai_wording` counts them), as for ESC (#328).
- Any other pair is a **disagreement**: the rule's row stays as it was (`rule`, unconfirmed)
  and is listed with its page and kinds, never guessed: `strength`, `certainty`, `figures` (a
  digit, a comparison sign, a per cent or micro sign, a range's dash differs: a dose or a
  threshold may be wrong) or `words` (words lost, added or foreign to the statement).
- A row only the model read is kept as `ai`, unconfirmed; one it gave twice is kept once.
- A row only the rule read is **left out where the model read its page** (a row of the
  model's starts on that page) and kept elsewhere (`rule_only` counts all, `rule_only_out`
  those left out). Why, with numbers: in the pilot below 11 rule rows had no partner on a page
  the model read; 8 were the rule's misreadings (a start cut off at a page or column break,
  a figure's caption or a running head inside, a list's stem with one item, one statement in
  two overlapping rows), whose statement the model read whole, and 3 were second rows of a
  statement another row of the rule already holds; none was a recommendation the model had
  missed. Kept, they would stand beside the model's row of the same statement. This is #321's
  finding for ESC again; unlike ESC a page the model was not given keeps its rule rows, since
  here the pages are chosen by marks, not by a table's header.

An answer under the generic brief for a document of another family (NICE, ESC) is still held,
not merged (#331).

Everything the model reads and returns is the owner's guideline text. It runs on the owner's
account, on his own copies, and its answer is kept in his library folder (`_rows/`); none of
it enters this repository, the plugin or a data branch.

## Running it (the owner)

For each graded or BTS file, in the library folder (`evidence_rows.py` from the repository's
root):

1. `python3 evidence_rows.py read "WGS widgets 2031.pdf" --generic > /tmp/pages.txt`: the
   pages with two or more marks of a recommendation, which for these families include the
   family's own markers ("[IV, A]", "(1B)", "(LoE 2; ...)", BTS's arrow and "Grade D").
   - Give **whole pages**. `--window` cut a list under its stem and a statement at a column
     break in the pilot; use it only for a guideline of long prose between boxes, and give
     again whole any page whose answer says a statement was cut.
   - A statement that starts on the page before the first marked page, or ends on the page
     after, needs that page too: add it with `--pages` when the answer's notes say so.
   - Where the guideline prints all its statements once more in a summary (a list at the
     front, a table at the end), give either the summary or the body, not both: the merge
     pairs a statement wherever the rule found it.
   - A summary set in two columns of boxes (ESGE's first pages) is scrambled in reading order:
     give the body, or add `--layout`.
2. Give one agent the section **The brief** of `guideline-ai-pass.md`, the section **What is
   particular to these families** below, and the pages. It writes its answer to
   `_rows/WGS widgets 2031.ai.jsonl`. A long guideline goes to several agents by page range,
   their answers one after another in the one file.
3. `python3 evidence_rows.py merge "WGS widgets 2031.pdf" "_rows/WGS widgets 2031.ai.jsonl"`:
   the counts, each disagreement with its page, kinds and the two grades, and each line of the
   answer that is not a row (`--pages 12-13`: only the rule's rows of those pages, for a part
   read; a row whose partner the rule has on another page then shows as model only).
4. Rebuild the library. `summary.json` lists the document under `rows_ai`: `ai`, `agree`,
   `rule_only`, `rule_only_out`, `ai_only`, `ai_wording`, `ai_repeats`, `problems`, and each
   disagreement's page, `kinds` and grades, without wording.
5. A disagreement is settled by reading the page: correct the answer's line where the model
   was wrong and rebuild; where the rule was wrong, the row stays unconfirmed until the rule is
   fixed (file the kind of fault, by guideline and page).

## What is particular to these families

Add this to the generic brief for a graded or BTS guideline:

- **Every statement that carries the guideline's grade marker is a row**, in a box, a list, a
  table or a sentence of the panel: "(1B)", "(Not Graded)", "(LoE 2; strong recommendation;
  97% agreement)", "[IV, A]", "Strong recommendation, low quality of evidence", BTS's "Grade
  D", "(Conditional)", a good practice point's tick. So is a statement of the same list or box
  that has none (`"strength": ""`). Research recommendations ("RR", a research agenda) are
  not rows.
- **`"grade"` is the whole marker as printed**, with its brackets' content and nothing else:
  the merge reads the grade from it. "Strong consensus" and "97% agreement" are the panel's
  agreement, not a strength: they stay in `"grade"` and out of `"strength"`.
- **A statement in parts.** A lead-in whose parts each carry a grade: one row per part, its
  text the lead-in, a colon and that part; a grade the lead-in itself carries is named in
  `"note"`. A lead-in with one grade (before its colon or after its last part) and ungraded
  parts: one row, the lead-in and every part. One sentence with two or more grades inside it:
  one row, the markers left in its text where they stand, all of them in `"grade"`.
- **A statement that crosses a column or a page is one row, whole.** What the page sets
  between its halves is not part of it: a figure's caption and legend, a table, the page
  number, the journal's running head or foot. A statement whose start is not among the lines
  given is returned from where it can be read, `"unsure"`, saying which page is needed.
- **Figures and signs as the page prints them.** A range keeps its dash where the text layer
  lost it at a line's end ("5001000 mg" for "500-1000 mg": say so in `"note"`); ">" with a bar
  on the next line is "≥"; a unit's micro sign read as "l" or "m" is put right and named.

## Pilot (2026-12-11)

Six documents with the most gate faults, read by one model in one session under the brief (no
wording here). Three were read whole and three in part (the pages of their known faults); the
part reads are counted against the rule's rows of those pages.

PILOT_TABLE

Tokens: PILOT_TOKENS
