# The whole-guideline pass

Decided by the owner on 2026-12-23 (it extends #799 from articles to guidelines; ADR 0043). Each
guideline of the owner's library is read cover to cover, once. Every fact a hospital physician could
act on or learn from becomes a claim in our own words, filed under a decision point where one asks
it, else under the sub-topic alone, with no cap. **Every claim is read against the text by a reviewer
who did not write it; every dose, threshold or gated figure by two who do not see each other.**
Nothing is sampled. The claims go to **the owner's private claims bank, never to a public one**
(owner, 2026-12-24).

`whole_claims.py` (repository root; it does not ship) does each mechanical step, its parts are in
`whole_pass/`. What agents do is in their briefs, [whole-pass/](whole-pass/README.md). What earlier
runs taught is in [whole-guideline-pass-lessons.md](whole-guideline-pass-lessons.md).

It replaces the point-by-point pass (`passage-claims-pass.md`) as the way claims are written.
Claims weekly writes none in bulk any more: it re-checks.

**Reading is stopped** (owner, 2026-12-24) until the algorithm of #820 is built and its trial (#833)
has passed. Finished claims are not read again.

**The one hard rule.** Guideline wording and PDFs live only on the owner's Mac and in the private
`cme-library`; never in a public repository, an issue, a PR, a comment or a doc. The inputs hold
guideline text: they stay in a run folder outside every repository. Reports and
PR bodies carry ids, tags, page numbers and counts only, and so does what the tool prints, but for
`check`, `verdicts`, `mend` and `search`: these quote claims and the guideline. Never paste their
output outside the run folder.

## Setting up a run

`$RUN` is the run folder, `$TOOL` is `python3 <this repository>/whole_claims.py`. What lies where in
a run is at the top of `whole_pass/layout.py`; `$TOOL <command> --help` gives a command's options and
the top of its part what it does.

1. **Source records.** `sources.json`: for each tag the title, body, year and https address, each
   address checked to be the guideline itself. `skip.json`: documents a newer edition replaces.
   `notices.jsonl`: what a run itself finds on a page and the index does not show. Corrections
   printed elsewhere in a document and signs that may be lost stand with their page in an index
   built since #823 (`docs/personal-library.md`).
2. `$RUN/run.json`: `index` (the folder with `library.db`, branch `index` of `cme-library`, unpacked),
   `bank` (a fresh clone of the bank), `sources`, `skip`, and `save` (a clone of the private
   repository that keeps the run, on an empty branch of its own: `git checkout --orphan NAME`, then
   `git rm -rf .`; the clone lies outside the run). Then `$TOOL split-index $RUN`: many agents
   open one small index each instead of the whole.
   Two entries make a part cheaper and are **off unless the owner asks for them** (#833):
   `"short_rounds": true` gives the reviewers of rounds 2 and 3 a sheet with the cited pages on it in
   place of the whole part, and `"rest_words": 700` a part fewer words of the rest of its document than
   the usual 1,500 (what contraindicates its own drugs keeps its own room). Set the second before `batch`.
   The first may be switched on in a run under way: `advance` prints the open sheets of those rounds
   again, with their pages, and until then their reviewers are told to read the whole part.
3. `$TOOL batch $RUN b01`, `b02` and so on: about 70 parts each, the documents that most decision
   points name first.

## Reading

4. **Workers** ([worker.md](whole-pass/worker.md)), each with an id of its own, take their jobs from
   the queue: reading, reviewing in up to three rounds, judging twins. `next` keeps `advance` going,
   which sets duplicates aside, settles rounds and prints sheets. About 14 to 18 workers at a time.
   `$TOOL keep $RUN w98 w99 w100` keeps three back for the end, since the last parts need reviewers who
   have not seen them; `status` says when to start them.
5. **Transcribers** ([transcriber.md](whole-pass/transcriber.md)) turn the pages whose tables and
   figures the text lost into text, and a second one checks each page against its picture. Start them
   first: `batch` puts pages on their list that print a caption and not its table or figure
   (`$TOOL pictures-captions $RUN <batch>` does it for a batch made earlier), and **a part is not
   handed out to a reader while one of its listed pages is not checked**. `status` and a `WAIT` name
   the pages that hold parts back, also those whose picture is missing: fetch these. A page that
   nobody needs gets a file that says `NOTHING CLINICAL`.
   `$TOOL pictures-units $RUN pic01` makes a batch of those that are checked, once the documents'
   text batches are done, each table with the running text of its page and the pages beside it.
   `pictures-left` names pages that readers reported and nobody has judged, `pictures-figures`
   transcriptions to look at again.
6. `$TOOL status $RUN` shows where it stands: `parts`, `settled`, and the jobs waiting by role.
   `errors.log` holds what went wrong in `advance`, `heartbeat` when it last ran.
   `no file yet` names jobs handed out 20 minutes ago that show nothing: look whether the agent lives.
   **"Do 100 parts and stop"** is `$TOOL limit $RUN b13 --parts 100`: these and no more, transcribers
   too. **"Stop now"** is `$TOOL stop $RUN`: every agent ends after the job in hand.

While it runs, the lead also sees to three things:

- **The copy.** `next` saves the whole run with its inputs to the private branch every hour, from the
  first assignment on; `status` says how many minutes ago, and `the last saving failed` or `not in the
  copy` when something is wrong: mend it at once. Run `$TOOL save $RUN` once by hand at the
  start (the first copy, with its pictures, takes minutes), then **try a restore once**: clone the branch
  afresh, `$TOOL restore <clone> <new folder>`, and `status` there must say the same. Save again after
  the last agent.
- **The cost.** After each agent, `$TOOL tokens $RUN --add <id>=<tokens it used>` (with `--step audit`
  and the like for one that took no jobs). It gives tokens by step and by part, shared by the words of
  each job. Above 180,000 a part for reading and reviewing (owner, 2026-12-24) it stops the queue: show
  him what each step costs and prevents. On his word go on with `--limit`.
- **Files elsewhere.** `$TOOL strays $RUN` names files outside the places that `layout.py` lists.

**In a new session**, from the saved copy alone: clone the branch, `$TOOL restore`, set `save` in
`run.json`, see with `status` whether a limit is set, `stop --clear` (a restored run stands still until
then), and start workers under new ids. Only filing needs more: a clone of the
private bank.

**The rest of the document** (#825). A part comes with what other pages recommend and warn of on its
subjects (at most 1,500 words; what withdraws or contraindicates one of its drugs comes first, in 1,000
of its own, and one that does not fit is named with its page), the claims that exist from other pages, and which of its pages repeat
others. Reader and reviewer can search every page (`$TOOL search $RUN/<batch> <UNIT> WORDS`), and a
reviewer must before `not_in_source`. Round 2 waits until all parts of the document have round 1
behind them; what a finished claim says in the same words is then set aside, and close claims stand on the
sheets. A part of references only, in which nothing was written, is closed without reviewers.
`$TOOL report $RUN/<batch>` says how many words this adds to a part.

A unit's round is settled when all its verdicts are in and hold no fault: a claim every reviewer calls
right is final, one with a fault goes to the next round as rewritten, to be judged by others. After
three rounds what is not settled is left out and listed.

## When a batch is done

It then holds a file `DONE`. First read `$TOOL problems $RUN <batch>`, the workers' problem logs added
up: what is seen often is mended, in a brief or a check, before the next batch. Then in this order, each with agents who had no part in it before:

7. **Sorting** ([sorting.md](whole-pass/sorting.md)) after `$TOOL sort $RUN/<batch>`. The claims a
   physician acts on go to the bank first (owner, 2026-12-23): every recommendation, dose, threshold
   and test accuracy, and of the rest what the sorter calls `bank`. The others are kept, checked and
   ready, in `filed/<doc>.held.jsonl`.
8. **Audit** ([audit.md](whole-pass/audit.md)) after `$TOOL audit-sample $RUN <batch> --name <batch>
   --seed <n>`: it measures what got through. Over 2% wrong: find the cause before anything is filed.
9. **Placing** ([placing.md](whole-pass/placing.md)) after `$TOOL place-sheets $RUN <batch> --set p1`;
   then `place-apply`.
10. **Safety** ([safety.md](whole-pass/safety.md)) after `$TOOL safety-drugs $RUN <batches> --set s1`,
    with every batch that holds parts of the same documents: one agent reads all claims on a drug
    beside every warning on it. Drugs with claims from tables and figures come first: warnings are
    missing in 5 to 8% of those, in about 2% of claims from text.
    Then **conflicts** ([conflicts.md](whole-pass/conflicts.md)) after `$TOOL conflicts $RUN <batches>
    --set k1`: claims that give one limit with another sign, value or unit.
11. **Rescue** ([rescue.md](whole-pass/rescue.md)) of what three rounds could not settle.
12. **Second readers** ([second-reader.md](whole-pass/second-reader.md)) decide on what 8, 10 and 11 proposed, on the fixes in `chk/` of a picture batch, on `$TOOL late $RUN` and on
    `todo/disagree.txt`, into `$RUN/fixes/`. `$TOOL lint $RUN <batch>` gives them more places to look.
13. `$TOOL fixes $RUN/<batch>`: no `REFUSED` line may be left: a claim corrected twice in different ways
    is merged by a reader, never overwritten. What its writer alone has seen is compared with the old
    text by another agent ([comparing.md](whole-pass/comparing.md)). Read each `TWIN GONE` line: the
    claim that stood for two was dropped, so the other comes back (`"keep": true`) or is dropped
    too. `DROPPED BEFORE` names a correction of a claim that is already dropped: it stays dropped.
    `todo/owner_signed.jsonl` lists what was proposed for signed claims: the owner's to decide. Then
    the same with `--write`.
14. **The trial filing**: `$TOOL close $RUN <batch> --useful-first --bank <clone of the private
    bank>`. It files the batch into a throwaway copy of the bank, twice (as the bank is, and with the
    bank changed since the batch was judged), and runs the bank's `check.py` each time. Only at 0
    problems is the batch done (`"closed": true`). It prints counts only: filed, held, left out with
    the reason, corrected; what stands in the way is in `todo/close_<batch>.json`. A batch that
    changes afterwards is closed again.

## Filing

15. `$TOOL file-all $RUN <batches> --useful-first --bank <clone of the private bank> --date
    YYYY-MM-DD`, `check.py` and the bank's tests, one pull request a batch with counts only. It
    files only a closed batch, and only into a clone whose every remote GitHub calls private: there
    is no way from here to a public repository. Text batches go before picture batches, by
    themselves, and the tables of a document wait until its text is in the bank: a claim of a table
    is left out for its twin only when that twin is there. The pairs of a document answer to the bank
    they were judged against; `close` keeps what is needed of it in `<batch>/judged/`. For a batch
    judged earlier, `judged_on` in `run.json` (or `--judged-on`) names a clone of the bank as it was.
    With each dose, threshold or other claim that needs a signature go its reviewers' agreeing
    readings, under anonymous hashes, so that the bank holds it as `corroborated`. Where both
    reviewers of a part called it right exactly as it is filed, the two are marked (`exact`), and a
    round may then key and card it unsigned (ADR 0033; `read by both` in the counts). A dose worded
    anew afterwards has no mark, whoever agreed with it. The bank's `check.py` must be one that
    knows the mark: bring it up to date first, or the trial of `close` finds a problem in each.

A document is filed only when every unit is settled and every close pair judged.
