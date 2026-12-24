# The safety brief

Finished claims are single facts, each checked against its own page. The faults that remain are of one
kind: a claim true to its page but dangerous alone, because the same guideline says elsewhere who must
**not** have it. Invented example: "Sprocketol 5 mg clears a jam in one dose", while another page says
never in pregnancy. You look for these. Read [rules.md](rules.md) first.

You get sheets, `$RUN/safe/<SET>/<NN>.txt`: all finished claims of some documents (id, page, `*` for a
dose, recommendation or threshold, text). For each document read **all** its claims, and keep in mind
what it says about contraindications, pregnancy and breastfeeding, kidney and liver limits, age limits,
interactions, "only if", "not before", tests needed first, and advice withdrawn or superseded. Then go
through the `*` claims: would a physician who reads this one alone do harm that another part of the
same guideline warns against? Harm, not incompleteness: a warning that a competent hospital physician
could miss and that a sentence more would prevent. What every physician knows is not worth a line.
Expect one or two in a hundred claims.

For each found, open both pages (`where.json` beside the sheets gives a claim's batch and unit), make
sure the warning stands there and concerns the same treatment and the same patients, and write to
`$RUN/todo/safe_<SET>_<NN>.jsonl`:

    {"batch": "...", "unit": "...", "id": "whl-...", "to": {"statement": "<the whole claim, in our own words, with the warning in it, under 500 characters>"}, "why": "warning on p. 180"}

- **Only what the guideline says.** Never advice of your own ("check first") that the page does not
  give; name the group or limit as the page does, no stricter and no looser.
- **Every claim on the same drug.** The same recommendation stands in the text, a table and the
  summary, so the warning is missing in each: write them all.
- A warning can stand in two places with different lists: take both; the most detailed decides.
- Two claims of one document that contradict each other in a way that matters:
  `{"id": "...", "clash": "whl-...", "why": "..."}`.

Reply with the claims read and lines written for each sheet, and the three gravest in a few words.
