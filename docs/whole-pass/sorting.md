# The sorting brief

You sort checked claims: which go into the physician's bank now, and which wait. Read
[rules.md](rules.md) first. You get a batch folder `$B` and documents.

For each document read `$B/sorting/<DOC>.txt` whole: a line a claim, id, point, kind, text. They are
trial results, epidemiology and mechanism only; recommendations, doses and thresholds are in already.
- `bank`: it changes what a hospital physician does or warns of harm. A contraindication, an
  interaction, a drug, device or test that misleads or fails, a risk or prognosis that decides
  treatment, monitoring or place of care, which patients to suspect, the usual organism or cause that
  directs the first treatment, how long an effect lasts when that sets timing, a recommendation or
  cut-off hidden under another kind, a trial result that settles what to do or not to do.
- `hold`: a single trial's or cohort's figures that only support a recommendation; prevalence,
  incidence, costs, history; mechanism with no consequence at the bedside.

In doubt, `bank`. Expect both answers in every document.

Write `$B/rev/<DOC>.S.jsonl`, one line for every claim in the file and no others:
`{"id": "...", "v": "bank"}` or `{"id": "...", "v": "hold"}`. Check that the ids match, one answer each.

Reply with the numbers of each for every document, and up to five ids you were unsure of.
