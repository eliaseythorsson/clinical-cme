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
| Tables and flowcharts that are pictures, or whose columns are mixed, never reach the text | Readers write only what is certain and list the page; the pages are transcribed from images by one agent, checked by another against the image, and read as units (73 transcripts audited blind: 72 right, 1 small fault) | run only → `whole_claims.py` |
| Two print errors or two parts of one guideline that disagree (a table against its text, a figure against its corrigendum) | Copied as printed and marked; no claim from a line that contradicts itself; where both readings are usable, the claim says which part it comes from and what the other says | run only → both briefs |
| Running text missing from about 150 pages: paragraphs with several author-year citations taken for reference lists, first lines of numbered items taken for headings, passages dropped beside an unreadable figure; ranges joined (`75-100` to `75100`) | Compared with every PDF's own text; the pages read afterwards | mended on branch `feat/extractor-losses`, not yet rebuilt or merged |
| A flattened table joined one row's dose to the text of the next row; the page's text alone looked right | Readers and reviewers open the picture of any page with a table before they pass a row; claims written earlier from such pages are checked against it | run only → both briefs |
| **Writing** | | |
| Claims true but missing the condition, exception or second group beside them: nearly every fault the audits found | The briefs ask for the next sentence and the rest of the item, a larger or later trial with the opposite result, and the limit below which the guideline advises against | `whole-guideline-pass.md`, both briefs |
| A rewrite saved on another claim's line | Changes go by the old text, not the line number; two lines that say the same fail the check | check built; the mending script run only |
| A claim that is clear under its chapter heading and misleading without it (a risk score for fasting that did not say Ramadan) | Second reading of what the audits found; the brief's test is a reader who has not seen the page | brief |
| Doses true to their page and dangerous alone, because the guideline names elsewhere who must not have the drug: the gravest faults the audits found | One reading of all claims of a guideline together, looking only for this (1 to 2.4% of a guideline's claims rewritten, most in long drug-heavy ones); the brief asks for the warning from the start | brief built; the joint reading run only |
| One claim in eight stood under a decision point it does not help to answer, most from long guidelines on one narrow point | One reading of all claims grouped by point (14,259 read, 1,831 moved); the brief names what does not belong | brief built; the grouping script run only |
| The same recommendation stands in the text, a table and the summary, so a missing warning is missing in each copy | The second reader corrects every claim on the same drug in that guideline, not only the ones named | run only → the safety brief |
| A proposed warning that the page does not print ("check kidney function first") | The second reader keeps only what a page says, and says where the guideline gives it for one indication only | run only → the safety brief |
| **Reviewing** | | |
| A claim no two reviewers could agree on in three rounds is lost | Rewritten once from the page by a fresh reader, then read by another (206 lost: 154 rewritten, 51 already said elsewhere, 1 given up) | run only |
| A sheet reprinted while it was being read | A verdict file must carry its sheet's code; a stale one goes back to the queue | built |
| A verdict changed after its round had closed | A script lists the late changes; they are applied at filing | run only |
| Rounds 2 and 3 re-read whole units for one claim | Cited page, its neighbours, and a search of the unit | run only → the reviewer brief |
| **Duplicates** | | |
| Of two claims judged the same, the one kept lacked the class or the patients (10 of 100) | The one kept must name both; else both stay; a lost class is copied over. Read the copies: a class can land on a claim that says more than its twin | brief built; the copying run only |
| Comparing claims took minutes on a large guideline | Each statement is taken apart once | built |
| Two claims from one guideline that disagree (its text and its summary list give different limits) | Both stay, each true to its page; the pair is listed and both pages are read | run only → the twins brief |
| **Filing** | | |
| Far more claims than expected | Most useful first; the rest sorted by an agent and held | built |
| Audit corrections must not change the sheets that verdicts answer to | `amend.jsonl`, applied as the claims are written | built |
| Some guidelines' terms bar reuse in AI tools or of derived material | Their claims go to a private bank (owner, 2026-12-23) | under way |
| **Running many agents** | | |
| Agents ran out of room on pages with pictures | Half as many units in one assignment | run only |
| Agents left extracts outside the run folder | To do: the brief names one scratch folder and the check looks for others | open |
| Stopping a run | A `STOP` file: the queue answers `FINISHED` and every agent ends after the job in hand | run only |
| A run lives in one container | The whole folder saved to a private branch at the end; it should have been saved every hour from the start, the inputs too | run only |
| Agents cannot start agents; workers waited on one lock | One queue; one process that settles and prints sheets; an assignment is given only when its sheet exists | run only |

## Measured

- Faults at the first review: about 3% of claims.
- Independent audits of finished claims (100 each from eleven batches): 1,033 right, 63 with a
  smaller fault, mostly a qualifier left out, 4 wrong, all by omission; no wrong figure, unit or sign.
- Reviewers given 34 planted errors found 33.
