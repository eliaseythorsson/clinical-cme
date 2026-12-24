# The rescue brief

Some claims were left out because two reviewers still wanted a change after three rounds. Most are good
facts with one condition missing. Read [rules.md](rules.md) and [second-reader.md](second-reader.md)
first. You get batches.

Take every line of `$RUN/<batch>/left/*.jsonl` whose `why` begins `not settled` (not `duplicate`,
`not_clinical`, `unreadable`, `not_in_source`). The reviewers' last texts are in
`rev/<unit>.3.A.jsonl` and `.3.B.jsonl` (lines with `n` and `to`). For each:
1. read the whole cited page and its neighbours;
2. see whether it is already said, in three places: the finished claims of the same document in every
   batch (`final/<DOC>-*.jsonl`), the corrections waiting in `$RUN/fixes/*.jsonl`, and the bank. Then
   leave it out; if only half of it is new, write only that half;
3. else write it anew by the reader brief ([reader.md](reader.md)), true to the page in every element,
   with every condition that matters. If a figure, sign or patient group is not certain, leave it out.

Write `$RUN/todo/rescue_<batch>.jsonl`:

    {"batch": "...", "unit": "...", "new": {"point": "...", "statement": "...", "kind": "...", "page": 12, "about": ["..."]}, "why": "what was missing"}

Another reader checks them after you. Reply with the numbers read, written, already there, given up.
