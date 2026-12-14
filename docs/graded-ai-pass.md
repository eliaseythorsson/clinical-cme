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
  their wording is one: the same letters, figures and signs in order, a decimal point, a minus
  and a plus among them ("2.5" is not "25"). Only a reference number or a footnote letter set
  where one stands (close after a word or a sign, or in brackets) may be in the rule's alone.
  The row is the rule's, `rule+ai` (an agreed reading, ADR 0030), with the model's `context` where it read one.
- Where the rule cut the row (its start, its end, a list's items after the stem, a heading read
  into it) and the model read it whole with the same grade, the model's wording is the row's,
  with the rule's marker (`ai_wording` counts them), as for ESC (#328).
- Any other pair is a **disagreement**: the rule's row stays (`rule`, unconfirmed) and is
  **disputed**, never guessed: `disputed` holds its kinds, `strength`, `certainty`, `figures`
  (a digit, a decimal point, a sign, a per cent or micro sign, a range's dash differs: a dose
  or a threshold may be wrong) or `words` (words lost, added or foreign to the statement), and
  `second_text` the model's wording beside it. Both go into the library's database and to the
  round's checker, which reads the page before using the row (`evidence_check.md` §3); the
  summary lists the page and kinds, without wording.
- A row only the model read is kept as `ai`, unconfirmed; one it gave twice is kept once.
- A row only the rule read is **never dropped unseen**. It is left out (`rule_only_out`) only
  where its wording is the model's wording of rows kept, cut up: each run of 20 letters and
  figures or more of it stands whole in one of them (a list's stem cut inside an item, one
  statement in two overlapping rows, a list's items as rows): nothing of it is lost. Any other
  stays `rule`, unconfirmed, and is disputed where a reading the model kept is like it (a
  second copy of a statement worded otherwise, as a summary's and the body's: its kinds
  against that reading, which is its `second_text`), or where the model read its page and has
  nothing like it (`rule only`: the model missed it, or the rule misread it; the page
  decides). A word no reading of the model has ("not", a dose, a population) keeps a row.
  The pilot's 7 rule-only rows on pages the model read were all the rule's misreadings, but
  a model can miss a statement too, and a rule's fragment kept and disputed costs a page
  check, where one dropped costs a recommendation (the owner's rule). ESC leaves out every
  rule-only row once the model answered (#321), as its pass reads every table; here the
  pages are chosen by marks.
- Where the model's wording is the rule's and goes on past the rule's marker with an
  exception or an alternative ("..., except ...", "..., or ...", "unless ..."), the two are
  not called agreed: the rule closed the statement at its marker and did not read the part,
  so the row is disputed (`ai_past_marker` counts them; issue #424).
- Rows of one guideline, on the same or the next page, that repeat an opening the pages print
  fewer times than the rows hold it (one recommendation read in parts, each row its lead-in
  and one part: in any family) are disputed `parts`, with the whole statement as printed as
  their `context` where the build finds it on the page (`mark_parts`, `rows_parts` in the
  summary; issue #424). A `parts` answer says whether a row as it stands is a
  recommendation of its own (`text`), or what the page prints for it (`neither`, with the
  whole statement in `correct`).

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
4. Rebuild the library (`python3 evidence_rows.py graded "WGS widgets 2031.pdf"` first shows
   what the library will hold for the file, with the answers kept in its `_rows/`; `--raw`, the
   rule's rows alone). `summary.json` lists the document under `rows_ai`: `ai`, `agree`,
   `rule_only`, `rule_only_out`, `ai_only`, `ai_wording`, `ai_repeats`, `problems`, and each
   disputed row's page, `kinds` and grades, without wording.
5. A disagreement is settled by reading the page: correct the answer's line where the model
   was wrong and rebuild; where the rule was wrong, file the kind of fault, by guideline and
   page. Until the rule is fixed, a disagreement read on its page (issue #358) is written to
   `_rows/_settled.jsonl`, one line per row: the page reader's line as it is, with the row's
   `id` and the disputed `kinds` it settles, its `verdict` (`text`, the row as it stands;
   `second`, the other reading, the model's or a twin's other copy, with that reading's
   grade; `both`; `neither`, with what the page prints in `correct`; `not_a_row`; or
   `undecided`, which settles nothing) and, for `second` or `neither`, `fields` (`wording`,
   `strength`, `level`: each `text`, `second`, `both` or `neither`). The build applies it
   while the row and its kinds are as they were: the row is confirmed (source `page` where it
   took the other reading's or the page's wording or grade) or left out; an answer whose row
   or kinds changed is stale and the row stays disputed. An answer may also give `second_sha`,
   the hash of the other reading it was read against (`evidence_rows.second_sha` of the row's
   `second_text`): where a model's answer file is done again and the other reading changes
   while the kinds stay the same, that answer is stale too; give it whenever a line takes the
   other reading. `summary.json`'s `rows_settled`
   counts what the answers did. Each copy of a twin needs its own line. The form is in
   `evidence_rows.py` (`read_settled`); the file holds guideline text and stays in the folder.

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
- **One sentence with two or more grades inside it: one row**, the markers left in its text
  where they stand, all of them in `"grade"`. This rule wins over the next one (issue #424):
  a part that is an exception, a condition or an alternative of the clause before it
  ("... (1B), except 1) ... (2C) or 2) ... (2C)", "unless ...", "either ... or ...", "A or
  B") is never a row of its own, nor the lead-in with one such part: each would read as the
  whole recommendation, with one exception or one alternative only. Its row is the whole
  sentence, every connecting word ("except", "unless", "or") and every label kept.
- **A statement in parts.** Only where the parts are coordinate recommendations that each
  stand alone (the items of a list after a colon, each with its own grade): one row per part,
  its text the lead-in, a colon and that part; its `"strength"`, `"certainty"` and `"grade"`
  are that part's own marker, never the lead-in's: a grade the lead-in itself carries ("(1D):"
  before parts graded "(2D)") is named in `"note"` only. The whole statement as printed (the
  lead-in and every part) is each part's `"context"`. A lead-in with one grade (before its
  colon or after its last part) and ungraded parts: one row, the lead-in and every part. In
  doubt whether a part stands alone: one row.
- **A row's wording comes from the page it names.** Where the statement is printed twice (a
  summary and the body's box), `"page"`, `"number"` and `"text"` are all of one place: never
  the body's page and number with the summary's wording, or the summary's first line before
  the box's text.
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

| Document | Read | Rule rows there | Model rows | Agree (model's wording) | Disagree | Rule only: left out, kept | Model only |
|---|---|---|---|---|---|---|---|
| ESMO irAE 2022 | whole, lines near a marker (11 pages) | 59 | 60 | 56 (2) | 1 figures | 2, 0 | 3 |
| ESGE Barrett 2023 | the body's boxes, lines near a marker (12 pages) | 34 | 31 | 30 (1) | 0 | 0, 4 | 1 |
| BTS nodules 2015 | the summary, whole pages 1-6 | 71 | 70 | 69 (0) | 1 figures | 0, 1 | 0 |
| Baveno VIII 2026 | pages 12-13, whole | 41 | 41 | 40 (0) | 0 | 1, 0 | 1 |
| KDIGO transplant recipient 2009 | pages 46-51, lines near a marker | 26 | 24 | 23 (0) | 1 words | 2, 0 | 0 |
| EASL HBV 2025 | page 56 of the closing table, whole | 8 | 24 | 23 (0) | 0 | 2, 0 | 1 |
| All six | | 239 | 250 | 241 (3) | 3 | 7, 5 | 6 |

In the trial build 241 rows of these families are `rule+ai`, confirmed (none before), 6 are
`ai`, and the library has one row fewer. EASL HBV's table repeats the body: 23 of its 24
statements were paired with the rule's rows of other pages.

With the review's rules (#346: every figure and sign, rule-only rows never dropped unseen) the
same six give the same 241 confirmed rows; 7 rule-only rows are left out as the model's rows cut
up (ESGE Barrett 1, KDIGO transplant 2, EASL HBV 4), 3 rule-only rows on pages the model read
are kept as `rule only` (ESMO irAE p. 13 and 15, Baveno VIII p. 13: the rule's misreadings
above, now beside the model's row until the rule is fixed), and 8 second copies worded
otherwise are disputed against the confirmed copy (ESGE Barrett p. 2: 3; EASL HBV, body pages:
5, one with another certainty than the closing table's): 14 disputed rows in all, the library
with one row fewer than before.

What the merge showed, by kind (guideline and page; the wording is in the library folder):

- A known gate fault caught: a list's stem without its items (ESMO irAE p. 17, gate B6): the
  model's wording, confirmed. A stem cut inside its second item (KDIGO transplant p. 48, a
  sibling of gate B3's row): left out, the model's rows of each item agree with the rule's.
- New, in no gate: a start cut at a column break with another paragraph's sentence in front
  (ESMO irAE p. 13) and at a page break with the running head in front (Baveno VIII p. 13):
  left out, the model's row kept as `ai`; a figure's caption and legend inside a statement
  (ESMO irAE p. 15-16): the same; a statement begun on the page before (ESMO irAE p. 18-19):
  the model's wording; a dose range without its dash (ESMO irAE p. 16) and a page number
  inside a sentence (BTS nodules p. 2): listed as `figures`; a recommendation with a list
  that the rule read in neither place (ESGE Barrett p. 2 and 8): `ai`; one statement in two
  overlapping rows (KDIGO transplant p. 51) and a list's items as rows of their own (EASL
  HBV p. 56): left out.
- Of the 3 disagreements, 2 were the rule's faults and 1 the model's (a joining word set
  with the wrong item of a list): a disagreement cannot say which reading is right.
- Of the 6 model-only rows, 4 are statements the rule misread or missed and 2 are statements
  without a grade in a list of graded ones.
- Lines near a marker (`--window`) cost the model four box starts in one guideline (ESGE
  Barrett), a list under its stem and a statement's first lines on the page before (ESMO
  irAE): whole pages, and the page before, are the rule above.

Tokens: 250 rows for about 55,000 tokens (30,000 of pages read, 25,000 of answer written as
JSON lines; the brief not counted): 220 a row, with half the pages cut to the lines near a
marker. With whole pages, about 350 a row. The rest of the two families (about 4,100 rows in
81 documents) is then about 1.4 million tokens, and about 1.8 million with the brief given to
each of some 110 readers; a long guideline with few graded statements (a 200-page guideline
with 30 rows) costs by its pages, not its rows.
