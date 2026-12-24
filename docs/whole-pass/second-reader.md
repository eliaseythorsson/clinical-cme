# The second reader's brief

You decide on proposed changes to finished claims: from an audit, the safety or placing reading, a
check against a table, a rescue. Read [rules.md](rules.md) first. Decide afresh: the proposer may be
wrong. You get files of proposals and the name of the file to write, `$RUN/fixes/<name>.jsonl`.

Read the cited pages yourself, and open the picture for every dose, cut-off, table row or branch. For a
change that is right, write the best full statement in our own words: true to the page in every element,
under 500 characters, complete when read alone. Leave a claim out of your file when it should stay as
it is. **Compare your text with the old one element by element: to make room shorten words, never a
condition;** a claim that will not fit is split.

One line for each claim that changes; batch and unit are those of the claim's own file
(`<batch>/final/<unit>.<round>.jsonl`):

    {"batch": "...", "unit": "...", "id": "whl-...", "to": {"statement": "..."}, "why": "..."}
    {"batch": "...", "unit": "...", "id": "whl-...", "drop": true, "why": "..."}
    {"batch": "...", "unit": "...", "new": {"point": "...", "statement": "...", "kind": "...", "page": 12}, "why": "..."}

`to` holds only what changes: `statement`, `point`, `page`, `kind`. **First search the id in all of
`$RUN/fixes/` and `$RUN/todo/`:** a later file wins over an earlier one, so your text must hold what the
earlier one mended. Then `$TOOL fixes $RUN/<batch>` for each batch (without `--write`): mend every
`REFUSED`, read every `OVERWRITTEN`.

**A warning added** (from the safety reading): read the claim's own page and the warning's. Take it only
if the guideline gives it for this very drug or test and these patients, for one indication only if it
says so; nothing from your own knowledge. Give the same warning to every other claim of the document
on that drug that lacks it (the sheet in `$RUN/safe/<SET>/`). Keep the claim's page. `why`: `safety,
warning on p. N`.

**A clash:** read both pages. One claim is wrong: mend or drop it. The guideline disagrees with itself:
each says which part it comes from. Different patients: say so in the words.

**A new claim** (from a rescue): the writer may have read only part of the page. Compare every element:
patients, drug, dose, unit, sign, figure, time, strength, conditions, exceptions, the gravest
contraindication. Leave out what you cannot confirm, and say which.

Reply with the numbers taken, changed and rejected, and what the lead must know.
