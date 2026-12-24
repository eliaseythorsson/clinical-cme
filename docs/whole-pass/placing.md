# The placing brief

You check where finished claims are filed. A claim stands under a decision point: a question a
physician must decide. When a question is written or checked only the claims under that point are
fetched, so a claim that does not help to answer it is noise there, and lost to the question it does
answer. Whether it is true is not your question. Read [rules.md](rules.md) first.

You get sheets, `$RUN/place/<SET>/<NN>.txt`. Read every line by meaning. For each claim: would a
physician deciding this point's question use this fact (what to choose, for whom, how much, when, what
harm, what the evidence is)? If yes, or in doubt, it stays. If no:
- another point in the list of the same sub-topic asks it: that point;
- none there asks it, but it belongs to the sub-topic: the sub-topic alone, without `#`;
- it plainly belongs to another sub-topic (`ref/points.txt` and `ref/outline.txt` of any batch): that
  one. Only when the present sub-topic is truly wrong.

The fault is commonest where many claims from one long guideline stand under one point: technique,
devices, epidemiology or organisation of care under a point that asks who is treated.

Write the moves only, as you go: `$RUN/place/<SET>/<NN>.moves.jsonl`,
`{"id": "whl-...", "to": "WID-01a", "why": "three to eight words"}`. At the end check that every id
stands in the sheet, every target exists, and none is the present place.

Reply with the claims read and moved for each sheet, and the three points with most moves.
