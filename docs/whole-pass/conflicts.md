# The conflict brief

A guideline can give one limit in two ways: "at least 30" in the text, "above 30" in a figure. Or it only
looks so: one figure is for adults, the other for the old. You get sheets, `$RUN/conflict/<SET>/<NN>.txt`:
numbered pairs of claims of one document that say nearly the same words with another sign, value or unit,
found by script, each with its page. Read [rules.md](rules.md) and [second-reader.md](second-reader.md) first.

For each pair open **both** pages, and the picture where one is a table or figure (a sign is easily lost in
the text). Then one of four answers in `$RUN/conflict/<SET>/<NN>.jsonl`, whose first line gives the code
in the sheet's first line; a sheet made anew has another code, and is answered anew:

    {"sheet": "<code>"}
    {"p": 1, "v": "misread"}
    {"p": 2, "v": "situations", "a": "in adults", "b": "after surgery"}
    {"p": 3, "v": "guideline"}
    {"p": 4, "v": "agree", "why": "one is the dose, the other the interval"}

- `misread`: a claim does not say what its page says. Mend it, or drop it if the other then says all.
- `situations`: both are right, for different patients, times or tests. Each claim must **name its own**; `a`
  and `b` are those words as they stand in the claims. If one does not name it, mend it first.
- `guideline`: the two places disagree. Both stay, and each says which part it comes from **and what the
  other place says**, with the other's sign, figure and unit: "above 30 (the summary table: at least 30)".
  Never choose for the guideline.
- `agree`: they give no different limit for one thing. Say why in a few words.

Corrections go to `$RUN/fixes/conflict_<SET>_<NN>.jsonl`, in the second reader's format, with your id as `by`.
What you correct in one claim, look for in its sisters on the same drug. Then
`$TOOL conflicts-check $RUN --set <SET> <NN>` until `0 failing`.

Reply with the number of each answer, and the pairs a physician could be harmed by.
