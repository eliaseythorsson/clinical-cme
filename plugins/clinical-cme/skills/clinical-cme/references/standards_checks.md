# Which rule `cme.py` checks

Part of the rulebook (`standards.md`), kept in its own file: no role reads it to write, check
or grade a round. For each numbered rule, what the engine and the simulation check of it; "–"
means nothing does, so the rule rests on the author's pre-flight and the checker.

| Rule | Title | Checked by `cme.py` |
|---|---|---|
| 1 | Blinding | `present` prints only the blocks; the simulation's blinding check |
| 2 | Guideline region | – |
| 3 | Units and drug names | 3.4 only: lint, blocking (DDU in any file of the round) and judgement call (a D-dimer value without FEU) |
| 4 | Pitch | – (4.1, a decision on a document's form: the item check's `not_clinical`, claims first) |
| 5 | Abbreviations | lint, judgement call; the simulation's standards check |
| 6 | One time anchor per case | lint, judgement call; the simulation's standards check |
| 7 | Crux tests are requested, not given | – (pre-flight line 16; the simulation's quality scorer); claims first, the test's support with the rubric (9) |
| 8 | What a kit contains | lint, blocking (sections, prepared blocks, the listening keywords' form) |
| 9 | Key headers | lint, blocking; the rubric with `claims_first`: `keys` finds an action without support, without what goes wrong, or joined with another, and lists what limits each; only a main decision without support stops `finish-prepare` |
| 10 | Results the learner did not see (in `feedback_guide.md` §6.2) | – (the simulation's quality scorer) |
| 11 | Text for the learner speaks plainly (in `feedback_guide.md` §6.3) | `save` warns on the skill's machinery; the simulation's standards check fails the run; a term without its content: the item check's `undefined_term` (claims first). pointing back: `save` warns |
| 12 | The learner's position notes | – (nothing a lint can check) |
| 13 | Cards | lint, blocking (form, caps, fact key, tags, no author-written `status`), and judgement call (a blank that reads as a judgement); every card source-checked (`evidence_check.md` §8, one retry); `present` never prints a card, `save` releases only the graded items' cards the checker verified |
| 14 | Basis questions | lint, blocking (one per planned round or the skip line, never unplanned, unannounced in the text to present); `save` records it, a miss opens a gap on its topic |
| 15 | No pure-recall MCQs | – (no reliable heuristic); the checker flags a breach (`evidence_check.md` §1.2) and the author rewrites the item once; the simulation's quality scorer |
| 16 | Topic cards: the author writes from the card, the checker confirms its rows | – (`topic-cards` hands the cards over, each row with its status; the checker reads a cited row by its id, `evidence-match --row`) |
| 17 | The Under the hood explanation | lint, blocking (one where the plan asks for it and in its own file alone, its length, heading and opening, claim ids, no link and no card; not on the basis question); every sentence read by the round's checker, a faulty one narrowed, taken out or sent back once, and after that a round goes without it; `save` gives it to the page only with its item |
