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

    {"batch": "...", "unit": "...", "id": "whl-...", "old": "...", "to": {"statement": "..."}, "why": "...", "by": "<your id>"}
    {"batch": "...", "unit": "...", "id": "whl-...", "old": "...", "drop": true, "why": "...", "by": "<your id>"}
    {"batch": "...", "unit": "...", "new": {"point": "...", "statement": "...", "kind": "...", "page": 12}, "why": "...", "by": "<your id>"}

- `to` holds only what changes: `statement`, `point`, `page`, `kind`; the tool refuses any other field.
- `old`: the first 40 characters of the claim's text as it stands. Never find a claim by a line's number.
- `by`: who wrote the words. If you take a proposal **word for word**, `by` is the proposer and
  `"compared": "<your id>"` says that you compared the whole of it with the old text and the page: that counts as a reading of it. Your own wording is compared by
  another agent ([comparing.md](comparing.md)).
- **Search the id in all of `$RUN/fixes/` first.** Two lines that change the same thing in one claim stop
  the step; yours must then hold what both mend, decide every field they differ in, and say so:
  `"merges": ["<the other file>"]`. Where one of them drops the claim, say `"drop": true`, or
  `"drop": false` if it stays.
- A signed claim is never changed: the tool puts your proposal on the owner's list.

Then `$TOOL fixes $RUN/<batch>` for each batch, without `--write`:
- `REFUSED`: mend it. Until nothing is refused and `--write` has been run, the batch cannot be filed.
- `NO SUCH BATCH`: the batch's name is misspelt, and the line did nothing.
- `MERGED`: what a merged line sets aside. Read it: a line added after the merge may be among it.
- `DROPPED BEFORE`: another file dropped the claim, and a claim once dropped stays dropped; your line did
  nothing. If the drop was wrong, say so to the lead.
- `TWIN GONE`: a claim was dropped for which another, judged the same, had been left out: nothing says the
  fact now. Read the other one. If it is true, bring it back with
  `{"batch": "...", "unit": "...", "id": "<the other>", "keep": true}`; if it was wrong too, drop it.
- `OVERWRITTEN` (batches made before these rules): a later file replaced the wording of an earlier; read
  both, and see that the later holds what the earlier mended.

**A warning added** (from the safety reading): read the claim's own page and the warning's. Take it only if
the guideline gives it for this very drug or test and these patients, for one indication only if it says
so, and no stronger than the page; nothing from your own knowledge. Give the same warning to every other
claim of the document on that drug that lacks it (its group on the sheet in `$RUN/safe/<SET>/`). Keep the
claim's page. `why`: `safety, warning on p. N`. Your file is `$RUN/fixes/safe_<SET>_<NN>.jsonl`; a proposal
you refuse gets a line with `"v": "no"` and `why`. Then `$TOOL safety-check $RUN --set <SET> <NN> --second`:
it names what is undecided and what your wording lost.

**The same misreading elsewhere.** After your last file, `$TOOL sisters $RUN` writes
`$RUN/todo/sisters.jsonl`: claims that still say what a correction took out of another claim on the same
thing. Open the page of each; correct those that share the fault. Many are right as they are.

**A clash:** read both pages. One claim is wrong: mend or drop it. The guideline disagrees with itself:
each says which part it comes from. Different patients: say so in the words.

**A new claim** (from a rescue): the writer may have read only part of the page. Compare every element:
patients, drug, dose, unit, sign, figure, time, strength, conditions, exceptions, the gravest
contraindication. Leave out what you cannot confirm, and say which.

Reply with the numbers taken, changed and rejected, and what the lead must know.
