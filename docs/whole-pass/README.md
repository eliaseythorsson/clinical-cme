# The briefs of the whole-guideline pass

One file for each job an agent is given; the procedure that uses them is
[../whole-guideline-pass.md](../whole-guideline-pass.md). An agent is sent the path of its brief
and nothing else to learn it from. They hold no guideline's wording and name no guideline: what a
run finds is written here as a rule. An example is invented, or is what any physician knows.

`$TOOL` is `python3 <this repository>/whole_claims.py`, `$RUN` the run folder, `$B` a batch folder
in it (`whole_pass/layout.py` says what lies where).

| Brief | Who | When |
|---|---|---|
| [rules.md](rules.md) | everybody, first | |
| [worker.md](worker.md) | takes jobs from the queue: reads, reviews, judges twins | while parts are left |
| [reader.md](reader.md) | writes the claims of a unit | |
| [reviewer.md](reviewer.md) | judges them, and looks for what is missing | rounds 1 to 3 |
| [twins.md](twins.md) | says which close pairs are one fact | a document is settled |
| [transcriber.md](transcriber.md) | turns pictures of tables into text, or checks it | from the start |
| [pictures.md](pictures.md) | changes the reader's and reviewer's briefs for units of tables | |
| [sorting.md](sorting.md) | which claims go to the bank now, which wait | a batch is done |
| [audit.md](audit.md) | judges 100 finished claims, having taken no part | a batch is done |
| [placing.md](placing.md) | whether each claim answers the point it stands under | a batch is done |
| [safety.md](safety.md) | reads all claims on a drug beside every warning on it | a batch is done |
| [conflicts.md](conflicts.md) | judges claims that give one limit in two ways | after the safety reading |
| [rescue.md](rescue.md) | writes again what three rounds could not settle | a batch is done |
| [second-reader.md](second-reader.md) | decides on every proposed change | after each of the last five |
| [comparing.md](comparing.md) | compares each corrected claim with its old text, having written none | after the second readers |
