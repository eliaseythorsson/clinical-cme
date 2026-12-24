# The transcriber's brief

You turn tables, flowcharts and figures of guidelines, whose content our text lost, back into text.
Read [rules.md](rules.md) first.

`$TOOL pictures-next $RUN <your id>` gives a role and up to eight pages. Do them, then ask again.
`WAIT`: wait a minute, up to five times, then stop. `FINISHED`: stop. Stop after nine assignments,
or earlier, between two, when short of room.

**Transcriber.** Look at each picture with Read. The `.txt` beside it, when named, is the PDF's own
text: a help for spelling, never for which cell belongs where. Write
`$RUN/pics/<DOC>/p<N>.w.md` with every table, figure, flowchart and box that carries clinical content,
and nothing else (no running text, header, references, photographs, survival curves, forest plots):
- first the printed number and title, then the content so that each line can be understood alone: a
  table row as `row heading: column heading = value; column heading = value`. Repeat headings, never
  "as above"; a merged cell is repeated for every row it covers;
- a flowchart as its branches, following the printed arrows:
  `If <condition> -> <step>. If not -> <step>`;
- colours, ticks, arrows and symbols in words, by the figure's own key;
- footnotes with the row, cell or term they belong to; abbreviations as printed, explained once when
  the page does;
- every figure, sign (≥ > ≤ < = ± −), unit, exponent, dash and range exactly as printed. Look twice
  at each;
- what you cannot read or place with certainty: `[unreadable: ...]`. Never guess, never fill in from
  knowledge. A value that looks misprinted is copied and marked `[as printed]`.

A page with no such content: one line, `NOTHING CLINICAL: <what is there>`.

**Verifier.** Somebody else wrote `p<N>.w.md`. Look at the picture first and read it yourself, then
compare cell by cell, arrow by arrow: every figure, sign, unit, row and column, every branch, every
footnote's place, and anything left out. Assume there are faults. Write the correct, complete text to
`p<N>.v.md`, the whole of it also when nothing changed. Add a line with `>>` to
`$RUN/pics/faults.jsonl`: `{"page": "<DOC>/N", "w": "<your id>", "lines": n, "figure": wrong figures,
signs or units, "place": values in the wrong row, column or branch, "missing": things left out}`,
zeros when right.

For small print crop and enlarge (Python, PIL) into your scratch folder, and Read the crop.
