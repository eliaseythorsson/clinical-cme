# What the first whole-library pass taught

Run of 2026-12-23 (357 guidelines, 1,723 units). Each row: what went wrong, what was done, and
where the fix lives. **Built** = in this repository; **run only** = done by a script of that run,
to be brought in before the next pass. Add a row when a pass finds something new.

| Found | Done | Where |
|---|---|---|
| **The text the readers get** | | |
| Comparison and minus signs lost or misread in the extracted text, some without a trace | Signs read from the glyphs and drawings in the PDFs and put back; doubtful ones named at the end of the unit's text, no cut-off written from them | run only → `evidence_index.py` |
| Claims written before a sign was mended | Claims on those pages, new and old, read again | run only → a step after each index change |
| Corrigenda on a PDF's last page change an earlier page | Found by search, a notice added to the unit that holds the page | run only → `whole_claims.py units` |
| Tables and flowcharts that are pictures, or whose columns are mixed, never reach the text | Readers write only what is certain and list the page; the pages are transcribed from images and read as units | under way |
| **Writing** | | |
| Claims true but missing the condition, exception or second group beside them: nearly every fault the audits found | The briefs ask for the next sentence and the rest of the item, a larger or later trial with the opposite result, and the limit below which the guideline advises against | `whole-guideline-pass.md`, both briefs |
| A rewrite saved on another claim's line | Changes go by the old text, not the line number; two lines that say the same fail the check | check built; the mending script run only |
| **Reviewing** | | |
| A sheet reprinted while it was being read | A verdict file must carry its sheet's code; a stale one goes back to the queue | built |
| A verdict changed after its round had closed | A script lists the late changes; they are applied at filing | run only |
| Rounds 2 and 3 re-read whole units for one claim | Cited page, its neighbours, and a search of the unit | run only → the reviewer brief |
| **Duplicates** | | |
| Of two claims judged the same, the one kept lacked the class or the patients (10 of 100) | The one kept must name both; else both stay; a lost class is copied over | brief built; the copying run only |
| Comparing claims took minutes on a large guideline | Each statement is taken apart once | built |
| **Filing** | | |
| Far more claims than expected | Most useful first; the rest sorted by an agent and held | built |
| Audit corrections must not change the sheets that verdicts answer to | `amend.jsonl`, applied as the claims are written | built |
| Some guidelines' terms bar reuse in AI tools or of derived material | Their claims go to a private bank (owner, 2026-12-23) | under way |
| **Running many agents** | | |
| Agents cannot start agents; workers waited on one lock | One queue; one process that settles and prints sheets; an assignment is given only when its sheet exists | run only |

## Measured

- Faults at the first review: about 3% of claims.
- Independent audits of finished claims (100 each from five batches): 476 right, 22 incomplete, 2
  wrong, both by omission; no wrong figure, unit or sign.
- Reviewers given 34 planted errors found 33.
