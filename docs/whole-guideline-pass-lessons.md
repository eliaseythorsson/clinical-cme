# What the first whole-library pass taught

Two sessions of 2026-12-23 (357 guidelines, 1,900 parts; 1,230 read). Each row: what went wrong,
what was done, and where the fix lives now: the part of `whole_pass/`, the brief in `whole-pass/`,
or the ticket of #820 that builds it. **Nothing lives only in the run any more** (#822). Add a row
when a pass finds something new.

## The first session

| Found | Done | Where |
|---|---|---|
| **The text the readers get** | | |
| Comparison and minus signs lost or misread in the extracted text, some without a trace | Signs read from the glyphs and drawings in the PDFs and put back; doubtful ones named at the end of the unit's text, no cut-off written from them | The library build: `sign_survey.py`, `evidence_text.py`; a cut-off beside a doubtful sign is refused (`checker.py`, `passage_claims.py copytest`) |
| Claims written before a sign was mended | Claims on those pages, new and old, read again | `evidence_changes.py OLD NEW --bank BANK` lists the claims on changed pages |
| Corrigenda on a PDF's last page change an earlier page | Found by search, a notice added to the unit that holds the page | The library build finds them and shows each with the page it changes (`evidence_text.py`); `notices.jsonl` for what a run finds itself |
| Tables and flowcharts that are pictures, or whose columns are mixed, never reach the text | Readers write only what is certain and list the page; the pages are transcribed from images by one agent, checked by another against the image, and read as units (73 transcripts audited blind: 72 right, 1 small fault). A page that prints a caption and not its table goes on the list by itself | `pictures.py`, briefs `transcriber`, `pictures` |
| Two print errors or two parts of one guideline that disagree (a table against its text, a figure against its corrigendum) | Copied as printed and marked; no claim from a line that contradicts itself; where both readings are usable, the claim says which part it comes from and what the other says | brief `reader`; found by script: `conflicts` (`conflicts.py`), brief `conflicts` |
| Running text missing from about 150 pages: paragraphs with several author-year citations taken for reference lists, first lines of numbered items taken for headings, passages dropped beside an unreadable figure; ranges joined (`75-100` to `75100`) | Compared with every PDF's own text; the pages read afterwards | The library build keeps them (`evidence_index.py`), compares its text with the PDF's own and names the pages where running text is missing (the summary's `text`) |
| A flattened table joined one row's dose to the text of the next row; the page's text alone looked right | Readers and reviewers open the picture of any page with a table before they pass a row; claims written earlier from such pages are checked against it | brief `reader` ("The picture decides"), brief `pictures` for the earlier claims |
| **Writing** | | |
| Claims true but missing the condition, exception or second group beside them: nearly every fault the audits found | The briefs ask for the next sentence and the rest of the item, a larger or later trial with the opposite result, and the limit below which the guideline advises against | briefs `reader`, `reviewer`: the twelve faults |
| A rewrite saved on another claim's line | Changes go by the old text, not the line number; two lines that say the same fail the check | `check`; `mend` (`fixes.py`) |
| A claim that is clear under its chapter heading and misleading without it (a widget score that did not say it was for night use) | Second reading of what the audits found; the brief's test is a reader who has not seen the page | brief `reader` |
| Doses true to their page and dangerous alone, because the guideline names elsewhere who must not have the drug: the gravest faults the audits found | One reading of all claims of a guideline together, looking only for this (1 to 2.4% of a guideline's claims rewritten, most in long drug-heavy ones); the brief asks for the warning from the start | `safety-drugs` (`safety.py`), brief `safety`: one reading per drug |
| One claim in eight stood under a decision point it does not help to answer, most from long guidelines on one narrow point | One reading of all claims grouped by point (14,259 read, 1,831 moved); the brief names what does not belong | `place-sheets`, `place-apply` (`readings.py`), brief `placing` |
| The same recommendation stands in the text, a table and the summary, so a missing warning is missing in each copy | The second reader corrects every claim on the same drug in that guideline, not only the ones named | `safety-check`, `sisters` (`safety.py`), briefs `safety`, `second-reader` |
| A proposed warning that the page does not print ("check kidney function first") | The second reader keeps only what a page says, and says where the guideline gives it for one indication only | briefs `safety`, `second-reader` |
| **Reviewing** | | |
| A claim no two reviewers could agree on in three rounds is lost | Rewritten once from the page by a fresh reader, then read by another (206 lost: 154 rewritten, 51 already said elsewhere, 1 given up) | brief `rescue`, filed through `fixes` |
| A sheet reprinted while it was being read | A verdict file must carry its sheet's code; a stale one goes back to the queue | `review.py`, `advance` (`jobs.py`) |
| A verdict changed after its round had closed | A script lists the late changes; they are applied at filing | `late` (`fixes.py`) |
| Rounds 2 and 3 re-read whole units for one claim | Cited page, its neighbours, and a search of the unit | brief `reviewer` |
| **Duplicates** | | |
| Of two claims judged the same, the one kept lacked the class or the patients (10 of 100) | The one kept must name both; else both stay; a lost class is copied over. Read the copies: a class can land on a claim that says more than its twin | brief `twins`; `fixes` copies it |
| Comparing claims took minutes on a large guideline | Each statement is taken apart once | `alike.py` |
| Two claims from one guideline that disagree (its text and its summary list give different limits) | Both stay, each true to its page; the pair is listed and both pages are read | brief `twins` (`todo/disagree.txt`); another figure or sign by script: `conflicts` |
| **Filing** | | |
| Far more claims than expected | Most useful first; the rest sorted by an agent and held | `sorting.py`, brief `sorting` |
| Audit corrections must not change the sheets that verdicts answer to | `amend.jsonl`, applied as the claims are written | `filing.py`, `fixes` |
| Some guidelines' terms bar reuse in AI tools or of derived material | All claims go to the owner's private bank (owner, 2026-12-24) | ADR 0043; #821 |
| **Running many agents** | | |
| Agents ran out of room on pages with pictures | Half as many units in one assignment | the words of the tables and 2,500 for each picture count: `jobs.py` (`CAP`, `PICTURE`) |
| Agents left extracts outside the run folder | The brief names one scratch folder | brief `rules`; `strays` |
| Stopping a run | A `STOP` file: the queue answers `FINISHED` and every agent ends after the job in hand | `stop` (`jobs.py`) |
| A run lives in one container | The whole folder and its inputs saved to a private branch every hour from the start; a run is taken up from there alone | `save`, `restore` (`saving.py`) |
| Agents cannot start agents; workers waited on one lock | One queue; one process that settles and prints sheets; an assignment is given only when its sheet exists | `next`, `advance` (`jobs.py`) |

### Measured in the first session

- Faults at the first review: about 3% of claims.
- Independent audits of finished claims (100 each from eleven batches): 1,033 right, 63 with a
  smaller fault, mostly a qualifier left out, 4 wrong, all by omission; no wrong figure, unit or sign.
- Reviewers given 34 planted errors found 33.

## The second session (100 parts, 242 problem notes from the workers)

**Six that matter most.** (1) Nearly every fault is a condition left out, and it stands in a few
known places: 180 of 302 faults at the first review, against 5 of figure and sign together. (2) A
part is read alone, but its conditions stand in another part. (3) A warning added to one claim must
be added to every claim on that drug: 134 sister claims beside 208 proposals. (4) A script that looks
for each number on the cited page is worth having. (5) Corrections need the same checks as new
claims. (6) Try the last step early: the first full trial filing showed that every picture batch
would have been refused.

| Found | Done or proposed | Where |
|---|---|---|
| **Writing** | | |
| The missing condition stands in a footnote, a note under a figure, the text beside a table, the closing summary, a later section on a subgroup, or the next sentence; an added exception has an exception of its own | The list of these places; read on to the end of the paragraph | briefs `reader`, `reviewer`, fault 1 |
| A table with layers (mandatory, minimum, optimal) became one claim a layer, each read as the whole list; a list cut for length looked complete | One claim holds all that must be met; a list whole, or "includes" | both briefs, faults 2 and 3 |
| A claim from an abstract or key-points box lacked what the full recommendation says | None from it when the body has it | brief `reader`, fault 4; the recommendations beside each part: #825 |
| Text and recommendation box differ in strength; a single trial beside a pooled result; a trial's regimen without its entry criteria; "and" for "or"; a direction the page does not print; durations written as windows; a mean as "most patients"; "the criteria" unnamed; a licence or a running trial told as if of today | One plain rule each, with an invented example | both briefs, faults 4 to 12 |
| Lists of criteria fail the eight-words check nearly every time | The check prints the matching words with their page, and counts a figure with its interval as one | `check` (`checker.py`); brief `reader`: a list from its last item |
| **What a part is given** | | |
| The condition, the exclusion or the contradicting statement stands in another part; a reviewer calls a true condition "not in source" | Every part carries the document's graded recommendations on its drugs and tests; reviewers search all parts | #825 |
| A fact the guideline repeats is written again from the other part; half of what three rounds lost was said already | The bank's and the run's claims of the whole document are listed; duplicates looked for before round 2 | #825 |
| Parts of tables show only the table's text; pages were read before their transcription, or without their picture | The text beside the table is added; a part waits until its pages are transcribed and checked, and the queue names them | `pictures-units`, `status`, `next` |
| A part that is only references went through reviewers | It closes by itself | #825 |
| **Warnings** | | |
| A warning reached one claim, not its sisters; the contraindication column did not follow each row; two places with different lists; a figure still offers a withdrawn product; a stop rule without those in whom one must act | One reading per drug over the document | `safety-drugs`, `safety-check` (`safety.py`); the row's own: `pictures-check`, `pictures-units` |
| To make room, a true condition of the old claim was dropped | Old and new compared element by element, by script and by the reader | `safety-check` (`alike.dropped`), brief `second-reader` |
| **Checks by script** | | |
| A number of a dose or threshold is not on the cited page | 208 hits in 55,689 finished claims: 5 stand nowhere in the document, 52 on another page only | `lint.py` (`number`), at hand-back, on corrections and at filing. 194 of the 208 were right as they stood (36 of those it no longer names): a note, never a fault |
| A recommendation that holds a number with a unit | 20 hits looked at, 13 true | `lint.py` (`amount`): a note |
| A threshold without a number | 6 hits looked at, 2 true: weak | `lint.py` (`no_figure`), yearly, stages and "normal" now understood: 30 of 9,258 finished thresholds, about 23 of them under the wrong kind. A note |
| Units that cannot be right, percentages that do not fit their counts | Marked `[CHECK]`; a claim whose figure stands only there is refused | `units_check.py`, `pictures-check`, `check` |
| The same limit with another sign or value in one guideline: about fifteen pairs, found by chance | Claims that say nearly the same with another figure, judged with both pages open | `conflicts`, `conflicts-check` (`conflicts.py`) |
| An unjudged document passed the twins check | It is a problem, exit 1 | `twins` |
| Twins paired 40 of 48 rows of one side-effect table | Claims that share only a list of drugs are not paired | `twins` (`only_names_shared`) |
| A failing line named by its number: the wrong claim was mended; a point named without its question | The claim's first words, the matching words, the question | `check`, `verdicts`, the reviewers' sheets; `mend` finds a line by its text |
| **Corrections and filing** | | |
| 45 corrected claims were too long or too close to the wording | The full check on each; another agent compares it with the old text | `fixes`, brief `comparing` |
| Two files changed one claim, the later silently (9 claims) | They stop the step and a reader merges them | `fixes` (`corrections.py`) |
| A corrected page did not change the address where one file holds several papers | It does | `fixes` |
| A rescued claim was said already in the older bank or in a waiting correction | Three places are searched, by script | `lost`, `fixes` (`corrections.py`), brief `rescue` |
| **The judged pairs answer to the bank as it was**: every picture batch, and every text batch once the bank had changed, would have been refused | The bank they were judged against is named | `file --judged-on`, `file-all`, `fixes` |
| A claim was left out for a twin that was itself held back or not filed (14 in two batches) | Only for one that is in the bank filed into; text batches first | `file`, `file-all` |
| Two units gave the very same claim: paired with its own copy and judged the same, both went (22 claims); a claim went because another close claim, judged a different fact, was in the bank (2) | Left out only while one judged the same stands | `file` (`left_out`) |
| Filing had been tried on one batch | A trial filing closes every batch, also on a bank that has changed; `file` refuses a batch without one | `close` (`trial.py`) |
| **Running** | | |
| "Do 100 parts and stop" was not possible | | `limit` (`jobs.py`) |
| The last parts wait for reviewers who have not seen them | Two or three workers are kept back | `keep`, `status` |
| Two helpers used one script name in `/tmp`; results written only at the end | A folder of one's own; writing in steps | brief `rules`; `status` names a job without a file |
| Solutions scattered over reports | A problem log for each worker, in one format | brief `rules`, `problems` |

### Measured in the second session

- First review: 246 of 2,854 claims (8.6%) got a fix or were dropped by at least one reviewer. The
  first session's 3% was counted differently and under looser briefs: do not compare them.
- Audits of finished claims before their corrections, both sessions: 14 audits, 1,400 claims, 1,312
  right, 83 with a small fault, 5 wrong. Every wrong one left something out.
- About 120,000 helper tokens a part for reading and reviewing.
- Joint reading for warnings: missing in 5 to 8% of the claims from figures, about 2% from text.
- Misplaced under a decision point: 1.8%, against 13% before the brief was tightened.

### Found by the trial that was stopped (#833)

| Problem | Solution | Where |
|---|---|---|
| In round 3 a claim stood beside its own older wording as `CLOSE TO IT`, so good claims were dropped as duplicates | Only finished claims and those still to be judged are shown | `review.py` (`close_to`) |
| A `fix` in round 3 leaves the claim out, and no brief said so | It is said | brief `reviewer` |
| The last claims of a sheet stood again under `SAID ELSEWHERE` | What is numbered on the sheet is not listed there | `review.py` (`sheet`) |
| Is a summary page to be written from? | Only what the full text lacks: the heading says it | `context.py` (`REPEATS`) |
| `next` gave new work while the last file still failed its check | `YOURS FIRST`, with the parts | `jobs.py` (`not_right`) |
| An audit's sample held claims without their corrections | They are drawn as they would be filed | `audit-sample` |
| A page names "ACE inhibitors", the warning ramipril | The drugs of a class that is named count as the part's own | `context.py` (`drugs`) |
| Rounds 2 and 3 cost about as much an assignment as the first, with few claims on a sheet | A sheet that holds the cited pages: tried by script only, no agent has read one | `short_rounds`, off |

### Measured for the reading per drug (#827)

`safety-drugs` was run over the 55,883 finished claims (208 guidelines) to see whether it would have
shown 1,269 warnings that second readers had confirmed there. In 1,171 (92%) the claim names a drug,
class, test, device or procedure the script knows; in 1,069 (84%) the page of the warning stands beside
the claim on the sheet. The rest is why the last groups are read too. The corrections had dropped a
figure, a sign or a word that turns a fact in 34 of 1,272 claims, another word in 91. `sisters` names 55
claims for 1,582 corrections. These are counts by script: no agent has worked with the new sheets yet.

### Measured for the corrections (#830)

Of 3,703 claims corrected in the first two sessions, 66 had been corrected twice in different ways (62
in their wording): each would now stop until a reader merges them. Of 259 claims left
unsettled after three rounds, 160 have a claim that shares three quarters of their words, in the run, the
bank or a waiting correction. The finished batches keep the rules they were corrected under.

### Measured for conflicts and twins (#829)

`conflicts` names 1,371 pairs in 120 of 208 guidelines, about 100 of them two claims that share one
value and differ in another (a maximum dose). Of 14 pairs that the twin judges had noted as
giving a figure or sign in two ways, it finds 13 (the last says "threefold" in a word). Of the 5,779
judged pairs, the rule on lists of drugs takes away 152: 115 judged two facts, 37 judged one (those stay in
the bank twice, which harms nobody). Of 3,034 pairs judged one fact, 320 kept the claim without
the other's class, grade or patient group, or with another strength: the check now refuses that. The finished batches keep their pairs:
every judged document still answers to its sheet.

Since 2026-12-24 units of mass, of volume and of time are turned into each other first ("1 g" against
"500 mg" is a pair, against "1000 mg" none; a month or a year may be 2% off against days or weeks). On the
same claims that adds 25 pairs (1,396 in the same 120 guidelines) and takes none away. Concentrations and doses by
weight are not turned.

### Left in the run on purpose

Scripts used once, or whose work another ticket builds from the ground: the repair of lost signs in
the index and putting recovered text into units (now the library build's),
subject labels for finished claims (#802), planted faults to test reviewers with (#833).
