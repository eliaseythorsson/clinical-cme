# Documentation

| Document | What it is |
|---|---|
| [how-it-works.md](how-it-works.md) | The method for a researcher: blinding, roles, evidence, scheduling, reasoning analysis, evaluation and its limits, privacy |
| [maintaining-guidelines.md](maintaining-guidelines.md) | The monthly central guideline check: the scheduled check (Part A) and the filing with the owner (Part B); the monthly papers newer than the guideline for the owner's library (Part C, issue #278) |
| [default-blueprint.md](default-blueprint.md) | The default internal and hospital medicine blueprint: domains, weights and sources |
| [reading-load.md](reading-load.md) | How much reference text each role reads per turn |
| [esc-ai-pass.md](esc-ai-pass.md) | The AI pass for ESC guidelines' recommendations: the model's brief, and how its rows are merged with the rule's (issue #268) |
| [card-pass.md](card-pass.md) | The card pass: a model keeps only the rows that govern each topic card's decision point, with a one-line paraphrase; how to run it and the brief (issue #310) |
| [guideline-ai-pass.md](guideline-ai-pass.md) | The AI pass for a guideline no rule reads: which pages the model is given, its brief, and its answer as the document's rows in the publisher's own grades (issue #282) |
| [graded-ai-pass.md](graded-ai-pass.md) | The second (model) reading of a graded or BTS guideline: what is added to the generic brief, how the merge with the rule's rows agrees, disagrees and leaves out, and the pilot on six (issue #344) |
| [abbreviation-pass.md](abbreviation-pass.md) | Abbreviations written out beside a row's wording and a table's sub-headings kept as its context: the sources in order, and the model's two passes with their briefs (issue #324) |
| [tester-export.md](tester-export.md) | The tester export: rows and topic cards as paraphrases without the guidelines' wording, the paraphrase brief, and how a tester builds the full version from their own downloads (issue #275) |
| [tasks/](tasks/) | The scheduled tasks: one table (when, model, access, inputs, outputs, budget) and one instruction file per task, with the preflight and the rules every task follows (issue #459, spec #454) |
| [personal-library.md](personal-library.md) | A library of one's own: the documents, how the index is built and where it is kept, and how a round reads it |
| [whole-guideline-pass.md](whole-guideline-pass.md) | The whole-guideline pass: every guideline of the library read cover to cover, every claim read by a reviewer who did not write it, doses and thresholds by two; the procedure (owner, 2026-12-23) |
| [whole-pass/](whole-pass/README.md) | The briefs of that pass, one for each job an agent is given |
| [whole-guideline-pass-lessons.md](whole-guideline-pass-lessons.md) | What the runs of that pass taught, and where each fix lives |
| [article-pass.md](article-pass.md) | The article pass: a library's trials, reviews and teaching articles read whole, their claims for the owner's private bank, with the reader's and checker's briefs (issue #799) |
| [article-watch.md](article-watch.md) | Corrections and retractions looked for each month, and reviews over five years old held against what is newer (issue #807) |
| [passage-claims-pass.md](passage-claims-pass.md) | The passage-claims pass: claims for the bank written from the library's explanatory text, the procedure from selecting points to one PR per domain, the reader and checker briefs, and the gathering faults `passage_claims.py` prevents (issue #442) |
| [usage-measurement.md](usage-measurement.md) | Measured usage of Full and Economy rounds |
| [fetch-survey.md](fetch-survey.md) | Which hosts of the fetch gate's list answer the shell reader with a page, measured live: host names, outcome lines and counts, and the hosts left out with their reason (issue #593) |
| [moving-the-deck.md](moving-the-deck.md) | Moving a learner's flashcards from the old deck into the main page: backup, rehearsal, copy, comparison, switch and the way back, with `maintain.py move-deck` (issue #791) |
| [stable-version.md](stable-version.md) | The version colleagues install: why it has a repository of its own, how it is moved forward and back, and the check in the app (issue #168) |
| [adr/](adr/) | Architecture decision records, one per decision (the newest: 0031 claims first, 0032 the public claims bank, 0033 corroboration, signing and re-reading, 0034 one checker a round and teaching blocks, 0035 Opus for every helper and task, 0036 one generated file per command, 0037 the fetch gate, 0038 sources are read from the shell, 0039 one fact, one blank, 0040 one home per point, 0041 hidden retests, 0042 one page made of several files, 0044 a private claims bank for each user, 0045 one search over the whole claims bank, 0046 document types and links, 0047 a message is filed from the app's copy, 0049 a private bank's checks run in the session, 0050 one brief composed for each reader, 0051 what goes back to the author and what the checker narrows, 0052 mended and checked again only where faulty, 0053 the checker rules on what a round asks for) |
| [agents/](agents/) | Configuration read by the engineering skills (issue tracker, labels, domain docs) |

The vocabulary used throughout is defined in [CONTEXT.md](../CONTEXT.md). Older plans and dated
records are not kept here: they are in the git history (the last ones were removed in issue #161).
