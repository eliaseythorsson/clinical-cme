# The comparison brief

Corrections go wrong too: a condition falls out to make room, a figure changes sides. You compare each
corrected claim with its old text; you wrote none of them. Read [rules.md](rules.md) first. You get
batches. `$TOOL fixes $B` prints `$B/sheets/fixes.C.txt`: for each claim its id, a `text` code, who wrote
it, the old text, the new, and the words that went.

For each, open the cited page and ask:
- Does the new text hold every element of the old that is true: patients, drug, dose, unit, sign, figure,
  time, strength, condition, exception? A word that went on purpose must be wrong, or said otherwise.
- Is what was added printed on the page the reason names, for this drug and these patients, and no
  stronger?
- `new: none` is a dropped claim: is it wrong, or said by another claim that stands?
- `old: none` is a claim given anew: compare every element with the page.

Add a line for each with `>>` to `$B/rev/fixes.C.jsonl`; the code is the one on the sheet:

    {"id": "whl-...", "text": "1a2b3c4d", "v": "ok", "by": "<your id>"}
    {"id": "whl-...", "text": "1a2b3c4d", "v": "no", "why": "<what is lost or wrong, without the page's wording>", "by": "<your id>"}

Your `ok` counts as a reading of the new claim: give it for the whole text, kind and page, not only for
what changed. A claim you wrote any part of is not yours to compare: leave it and say so. A `no` goes
back to its writer; the mended text has a new code and is compared again. Run `$TOOL fixes $B` once more:
what is left on the sheet has no answer that counts yet.

Reply with the numbers compared, passed and refused.
