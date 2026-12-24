# The rescue brief

Some claims were left out because two reviewers still wanted a change after three rounds. Most are good
facts with one condition missing. Read [rules.md](rules.md) and [second-reader.md](second-reader.md)
first. You get batches.

`$TOOL lost $RUN/<batch>` writes `$RUN/todo/lost_<batch>.txt`: each such claim, the reviewers' last texts,
and what comes near it in three places: the run's claims of the same document, the bank, and the
corrections that wait. For each:
1. read the whole cited page and its neighbours;
2. read the claims named as near: about half of what was lost before was said already. If one says it, leave
   yours out; if only half of it is new, write only that half;
3. else write it anew by the reader brief ([reader.md](reader.md)), true to the page in every element,
   with every condition that matters. If a figure, sign or patient group is not certain, leave it out.

Write `$RUN/todo/rescue_<batch>.jsonl`:

    {"batch": "...", "unit": "...", "new": {"point": "...", "statement": "...", "kind": "...", "page": 12, "about": ["..."]}, "why": "what was missing", "by": "<your id>"}

Another reader checks them after you. Reply with the numbers read, written, already there, given up.
