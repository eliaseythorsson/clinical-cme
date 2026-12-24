# The passage-claims pass

**No longer run (owner, 2026-12-23).** Claims are written by the whole-guideline pass
([whole-guideline-pass.md](whole-guideline-pass.md)). `passage_claims.py` stays: that pass uses
its library, copy test and duplicate score, and the weekly task its `editions`.

Issue #442 (after the pilot #435 and batch 2 #440). The claims bank
(`eliaseythorsson/clinical-cme-claims`) holds facts in our own words, each with its source and
page. The passage-claims pass writes such claims from the explanatory text of the owner's
guideline library, near each decision point's topic-card recommendations: doses, timing,
monitoring, test accuracy, trial results, epidemiology and mechanism, the facts a clinician needs
for the decision that are not already a recommendation claim. It runs in batches of about 100
points. `passage_claims.py` at the repository root (a maintainer tool; it does not ship) does
every mechanical step; readers write the claims, and an independent checker samples them before
any pull request.

It ran as one step of the weekly scheduled task (spec #454), about 60 points a week, until
2026-12-23. This page is the procedure and the briefs as they were.

**The one hard rule.** Guideline wording and PDFs live only on the owner's Mac and in the private `cme-library`; never in a public repository, an issue, a PR, a comment or a doc. The inputs hold guideline text, so they are built, read and kept in a work folder in the session's workspace, outside every repository, and never committed. What the tool prints, the gaps report, the reports of readers and checker, issues and PRs carry ids, tags, page numbers and counts only. Claims are our own words; they stay in the work folder until the domain's pull request to the bank.

## The procedure

The pass runs in a cloud session (a scheduled task or a chat), from the text in the private repository, not from the PDFs. The session needs two repositories: the private `eliaseythorsson/cme-library` (read) and the bank `eliaseythorsson/clinical-cme-claims` (push). Check them as `docs/tasks/README.md`, "Preflight" does (#516): `git ls-remote https://github.com/eliaseythorsson/cme-library index` prints a hash, and `gh api repos/eliaseythorsson/clinical-cme-claims --jq .permissions.push` prints `true`. A scheduled run cannot add a repository (#761): a check that fails stops it. In a chat, a check that fails is retried once after attaching that repo with `add_repo`, if the tool is there. If one is still missing, say which in one line and stop.

Setup, once per session. `W` is the workspace folder, `B=$W/_passage_<batch>` the batch folder (never inside a clone):

- Clone `cme-library` branch `index` into `$W/cme-library` and unpack the database:
  `git clone --depth 1 -b index https://github.com/eliaseythorsson/cme-library $W/cme-library`
  (or, in a chat where `add_repo` was called, the clone command it returned, with `-b index`), then
  `gzip -dk $W/cme-library/library.db.gz`. `$W/cme-library` now holds `library.db` and
  `cards.jsonl`; call it `X`. Do not commit or push anything from it.
- From `main` of `clinical-cme`, copy into `$B/tools/`: `passage_claims.py` and the modules it
  loads from beside it (`passage_common.py`, `passage_pages.py`, `passage_misfiled.py`,
  `passage_editions.py`) and `evidence_index.py` (repository root), `library_format.py` and
  `claims_format.py` (the plugin's `skills/clinical-cme/scripts/cme_engine/`) and the default
  `blueprint.json` (the skill's
  `templates/`), so that points without a topic card are known too, and `guideline_checks.json`
  (the same `templates/`), so that a superseded tag reads its new edition (#546).
- Every command below takes `--from-index $X` in place of the library folder (leave the folder
  out). Pages are the passages of the database, in order; a page with no passage is an empty page
  (a scan, a figure, a blank page, or a reference list, which the index leaves out). `--ocr` is
  refused with `--from-index`: there are no page images here. A claim is checked against this
  extracted text, not the page image. (Without `--from-index` the tool still reads the PDFs of a
  library folder, as before; that is for the owner's Mac.)

1. **The bank, fresh.** Put a checkout of the bank's current `main` at
   `$B/bank/clinical-cme-claims-main`: clone `eliaseythorsson/clinical-cme-claims` into
   `$W/clinical-cme-claims` once, then `git -C $W/clinical-cme-claims fetch origin main` and
   `git -C $W/clinical-cme-claims archive origin/main | tar -x -C $B/bank/clinical-cme-claims-main`
   (into an empty folder, made with `mkdir -p`). Every later step reads
   it; refresh it again before step 7.
2. **Select** the points:
   `python3 $B/tools/passage_claims.py select --from-index $X --bank
   $B/bank/clinical-cme-claims-main -n 100 --prefer ID,PULM --exclude <earlier batches'
   points.json> --out $B/points.json`.
   It takes points with no passage claim (`pas-`) in the bank and at least one named source in
   the library, the `--prefer` domains first, in the order the seed (`--seed`) draws. A `nbr-`
   claim (written for the point from a neighbour's pages, below) does not count: the point has
   not had its own pass.
   **After a lapse** (#546): `select` and `gather` follow the successors on record (the
   checks' tags superseded in every set's edition answer, `guideline_checks.json` in `$B/tools/`, and the
   owner's rows in the bank's `successors.json`, read as the bank's `audit.py lapse` reads
   them, by the same readers word for word: a `successors.json` the lapse refuses stops
   `select`, `gather` and `editions` too, and a checks file it refuses `select` and `gather`,
   exit 2, #561, #569).
   A decision still names the old tag; its
   point reads the new edition's document, or nothing when the library lacks it (the
   successor is then the missing source, for the owner's list). A point holding a lapsed
   claim (`pas-` or `lib-`) whose new edition the library holds, and no `pas-` claim from it
   yet, is taken again, first; `select` prints them ("written again after a lapse"), and the
   batch report names them. Its input says `NEW EDITION`, leaves the lapsed claims out of the
   claims to avoid, and gives the new document's source.
   **A point left empty** (#549): a point whose reader finished and wrote no claim of its own is
   recorded in the bank (`empty/`, step 9), and `select --date <today>` leaves it for eight
   weeks after that pass, or until a document of its sources changes (the library's file for a
   named tag has another hash, a source the library lacked is added, a new edition is on
   record, or the decision names other sources). `select` prints them ("held back, left empty
   by a pass"). Without the record, such a point came back every week for nothing (about
   21,500 reader tokens a time, #454).
   **A point short of a source** (#581): a point with a `pas-` claim is taken again, after the
   points due after a lapse and before the rest, when a named source the library holds gave it no live `pas-` claim (its pass drew on one
   of two guidelines only; or its one `pas-` claim was added by hand, as in bank#56, and it
   never had a pass of its own). `select` prints them ("taken again for a named source with
   no claim", with the tags). Its input names the sources under `SOURCES WITHOUT A CLAIM`, and
   its `ROOM` line counts the passage claims it holds. A pass that still leaves such a source
   without a claim is recorded with the points left empty (`report`'s `short`, step 9), so
   `select` leaves it for eight weeks as above. A claim added by hand outside a pass takes no
   `pas-` id: such an id takes the point out of `select`'s pool for every source the claim
   is not from, and for a point of one source, for good (RHEUM-03b#2).
3. **Gather** the inputs:
   `python3 $B/tools/passage_claims.py gather $B/points.json --from-index $X --out $B --bank
   $B/bank/clinical-cme-claims-main [--urls $B/urls.json]`.
   For each point it writes `$B/in/<point>.txt`, and for the batch `meta.json`, `gaps.json` and
   `gaps.md`. An input holds: the decision and its parts; the gaps found; the other decision
   points near this one (its sub-topic's, and others whose decision shares two words); the bank's
   claims of the point, its sub-topic and its guidelines (not to be repeated); then, for **every
   guideline the decision line names**, its source and url for claims, its card rows, and whole
   pages, each under `---- PDF p. N | why: ...`. The pages, in order of priority: the card
   rows' pages; the recommendation's rationale where the guideline keeps it apart (NICE's
   "Rationale and impact", found by the recommendation's number); for each part of the decision,
   the pages its words match best (tables of contents, glossaries and reference lists are
   skipped) and the page after each; the rest of the card rows' section; the pages whose section
   headings hold a part's words; the pages next to a card row. The word cap (`--cap`, 12,000)
   never cuts a card-row or rationale page, and every page it cuts is reported. A page with no
   text layer (here: no passage in the index) is flagged. `gather` refuses an `--out` inside the repository.
4. **Review and fix the gaps report** (`$B/gaps.md`), before any reader starts:
   - *named source not in the library*: tell the owner to add the document to the library (the Mac rebuilds it on demand), or
     accept that the point gets no claims from it (say so in the batch issue);
   - *source gives no body text beyond card rows*: search the document's pages in the index for the discussion, and if the
     gather missed it, fix the cause (a new heading pattern, a page rule) and gather again;
   - *part of the decision no page matches*: a part is looked for by the words its source
     itself uses, so a word of the decision that is on none of the source's pages cannot cause
     this gap (#512); the report names such words beside the part. Check whether the sources
     truly lack the part (then a reader writes nothing for it) or say it in other words (gather
     again with the page added, or file an issue for the rule);
   - *part matched by one word only*: the source holds one of the part's words and a kept page
     has it; the report names the words the source lacks. Not in the reader's input. Read the
     lacking words: a word of the question's frame ("give", "look") is nothing; a word that
     names the part's subject means the source most likely lacks the part, and a reader will
     write nothing for it;
   - *page with no text layer*: the index holds no passage for the page (a scan, a
     figure, a blank page or a reference list): note it for the checker, who cannot read it either;
   - *carried over*: nothing to fix; the input tells the reader not to hunt for absent reasons;
   - *page cut by the word cap*: read the list; if a cut page matters, raise `--cap` for that
     point and gather it again (`--points`);
   - *no https url for claims* (#509): the bank's `check.py` refuses every claim of the source,
     and the reader's input says to write none from it. Find the url as for a derived source
     (below) and gather the point again; the input, `meta.json` and `copytest` then all carry it.
     Once a claim of that guideline is in the bank, later batches take its url from there, so a
     url is needed once. A point whose only source still has none is held out of the readers'
     lists and named in the batch report;
   - *derived source*: no claim of this guideline in the bank yet. Check title, body, year and
     url against the document's first pages in the index; never a DOI from memory. Give a url or a corrected body
     in `$B/urls.json` (`{"<tag>": "<url>"}` or `{"<tag>": {"url": ..., "body": ...}}`) and gather
     the point again.
5. **Readers** (about 9, each with a list of point ids, the inputs only in the work folder) follow the reader brief below, one point at a time, end to end.
6. **Per point**, the reader runs `copytest` and the bank's `check.py --submission` on their file
   (and reruns them after any change).
7. **Batch checks**, by the orchestrator once every reader is done, with the bank refreshed to
   current `main`:
   - the readers reply only `done`, so a point that went wrong, or a page that answers no
     point listed, is found on its log's third line: `report` prints every third line that is
     more than a count (`log_notes`), and the batch report names those points, since the folder
     is removed at the end;
   - `python3 $B/tools/passage_claims.py copytest $B --from-index $X --checked <date>`: 0 failing;
   - `python3 $B/tools/passage_claims.py dups $B --bank $B/bank/clinical-cme-claims-main`: the whole
     batch against itself and the bank at once; every DUP is dropped or rewritten to carry only
     what the other lacks (one marked "lapsed, same id" took a lapsed claim's exact words: it
     is reworded and kept, never dropped; so is one marked "same id in another claims file",
     whose id another sub-topic's file holds, #689), every NEAR read (`--show` prints the statements, into the work folder's session only);
   - `python3 $B/tools/passage_claims.py report $B --bank $B/bank/clinical-cme-claims-main`: the
     points over the 10-claim cap (cut to the ten a clinician needs most; a point of another
     batch that is over it only by this batch's neighbour claims loses those, the bank already
     holding its ten), the points under two claims of their own (each with its reason in the
     log), the points with no claims file, the claims written for a neighbouring point
     (`neighbour`: id, the point whose pages it came from, the point it is filed under; counted
     under that point everywhere in the report), and the claims
     more like a neighbouring point that names the claim's guideline than like their own
     (`misfiled`, a list for review: move each to the point whose decision it answers, drop it
     if no point asks it, or keep it). A point is known by its decision line and its other
     claims, the batch's and the bank's, so give `--bank`: without it only the batch's claims
     count, and a claim about a neighbour with claims only in the bank goes unflagged. By
     decision words alone, 95% of flags were false (#511).
8. **Independent check** by a separate session under the checker brief below: a stratified
   sample of at least 70 claims, read against the index text of the locator pages; the **stop rule**: if any kind's fault
   rate in the sample is over 5%, draw at least 10 more of that kind; if it stays over 5%, every
   claim of that kind in the batch is read (the checker brief, step 3) and fixed, and the batch
   goes on to the PRs. Points whose claims of that kind could not all be read are left out of
   every PR, whole. A `nbr-` claim left unread is left out alone: it holds no point back, and is
   not held with the point whose file it is in.
9. **One pull request per domain** to the bank, each claim in the file of its own `point` (a
   `nbr-` claim goes to its neighbour's sub-topic and domain, not to those of the file it was
   written in), branch `passage-<batch>/<DOMAIN>` from current
   `main`, title "Passage claims <batch>: <DOMAIN> (clinical-cme#<issue>)", the bank's
   `check.py` and tests passing on each branch. The body: counts by kind, the sample's verdicts
   by id, the gaps left open. No guideline wording.

   **The points left empty** (#549): `report`'s `empty` lists the points a reader finished with
   no claim of its own, `empty_again` those the bank's record already holds, `short` those
   with claims of their own but none from a named source they were given (#581; recorded
   too, and taken out once each source has given a claim). On a branch
   `passage-<batch>/empty` of a clone of the bank's `main`, run `python3 $B/tools/passage_claims.py
   empty --from-index $X $B --bank $B/bank/clinical-cme-claims-main --write <the clone> --date
   <today>`, then `git add -A empty` and one PR, "Passage claims <batch>: points left empty
   (clinical-cme#549)", beside the domain PRs (ids, tags and hashes only). `--date` takes
   YYYY-MM-DD only. Points it prints
   under `again` (left empty twice) go on the owner's list in the batch report: the library may
   lack the right document, or the point may need another source.
10. **Auto-merge, no separate reviewer** (spec #454): the independent checker's sample (step 8),
    `copytest`, `dups` and the bank's checks on every PR are the gate. Turn on auto-merge for each
    PR with `gh api -X PUT repos/eliaseythorsson/clinical-cme-claims/pulls/<n>/ccr/auto_merge`;
    GitHub merges it when every required check passes. Never call the merge endpoint.
    `docs/tasks/claims-weekly.md` runs this step.
11. **After merging**, the batch's `points.json`, less any point held back (step 8), joins the
    `--exclude` list of the next batch. (`select` already skips a point with a claim in the bank;
    claims weekly passes no `--exclude`.)

## The reader brief

You turn the explanatory text of guidelines, near one decision point's recommendations, into bank
claims in your own words. You get a list of point ids (in the session). Do them in order, one at
a time, end to end.

**The hard rule.** The inputs hold guideline text. Read them only in the work
folder. Never copy guideline text into a repository, an issue, a comment, a file
outside the batch folder, or into your reply. Your logs carry ids, counts, page numbers and
times only. Work only under `$B`; never `rm`; quote point ids (they hold `#`). Scripts and
temporary files go in `$B/work/`, the rest where the steps say. The scratchpad folder your own
instructions may name for temporary files, `/tmp` and every other temporary folder are outside
`$B`: for this work do not use them, not even for a short-lived copy.

**Per point.**

1. `date -u +%FT%TZ > "$B/log/<POINT>.txt"`.
2. Read `"$B/in/<POINT>.txt"` whole (in pieces with `sed -n 'a,bp'` if long). It holds the
   `DECISION` and its `PARTS`; `SOURCES WITHOUT A CLAIM` on a point taken again for a source
   that gave it none (read that source's pages first; the bank's claims of the point, listed
   below, already cover the others); `GAPS` (a named source not in the library, a source with no https
   url, a part no page matches, a page without text, pages the cap cut: do not hunt for what the
   gaps say is absent, and write no claim from a source with no https url);
   `OTHER DECISION POINTS NEAR THIS ONE`; the bank's claims, which you must not repeat even
   reworded or in part; then per guideline its `SOURCE FOR CLAIMS` and `URL FOR CLAIMS` (copy both
   exactly into every claim from it), a `NOTE` on statements carried over from an earlier
   edition (their reasons are not in this document), its `CARD ROWS`, and its pages under
   `---- PDF p. N | why: ...`. Text extraction is rough (flattened tables, footnote letters,
   download notices); a page marked as read by OCR may hold misread figures: leave out any figure
   you cannot read with certainty there.
3. Write 2 to 10 claims to `"$B/out/<POINT>.jsonl"` with a small script saved as
   `"$B/work/<POINT>.py"` and run in the session, so the id is computed (sha256 of
   `<POINT>|<statement>`, first 16 hex, after `pas-`). A claim for a neighbouring point (below)
   goes in the same file: its `point` is the neighbour's id and its id is `nbr-` and the same
   hash over `<NEIGHBOUR>|<statement>`.
4. Run `python3 "$B/tools/passage_claims.py" copytest "$B" --from-index "$X" --points "<POINT>" --checked <date>`
   and fix every FAIL by rephrasing (never by dropping one word), until it ends `N claims, 0 failing`
   with N your claim count, neighbour claims included (`--points` takes several ids, spaced or comma-separated; `nothing was
   tested` or `FAIL: no claims file` means a wrong id or folder, never a pass); then the
   bank's `check.py --submission "$B/out/<POINT>.jsonl"` must say `0 problems`. A `note` that a
   page is outside the input is no fault: the checker reads that page. A `note: kind` names a
   claim of an ungated kind with a figure in it: apply the `kind` tests below again and relabel
   it if it is a dose or a cut-off; if it is neither, keep the label (the note is no fault).
5. `date -u +%FT%TZ >> "$B/log/<POINT>.txt"` and, on a third line, the claim count (and a few
   words if fewer than 2 of the point's own, or if a page holds facts that answer no point
   listed: the guideline's tag and the page, never the facts).

**Which point a claim belongs to.** File each claim under the point whose decision it answers,
which need not be the point whose input showed you the page. A fact that answers a neighbouring
point listed in the input, and not this point, is not lost and not left for later (#514): write
it now as a claim of that neighbour, in this point's file, by every rule below, with `point` the
neighbour's id and a `nbr-` id (step 3). You have read its page; the neighbour's own reader may
never see it. At most 3 such claims a file, only for a neighbour whose decision line names the
guideline the fact is from, and never one the bank's claims listed in the input already hold.
They do not count towards this point's 2 to 10. If a fact answers none of the points listed, do
not write it.

**What to write.** At most 10 claims a point (fewer where the input's `ROOM` line says the bank
already holds some of the point's), those a clinician facing the decision needs most.
Aim for supporting facts that are not already a recommendation claim: dose schedules and
regimens, route, timing and duration, monitoring, test accuracy, mechanism, epidemiology and
natural history, trial results (trial name or design, population, effect). A new recommendation
claim only when the pages hold one that is not on the card and not in the bank. Do not turn the
card rows themselves into claims. Cover every part of the decision the pages answer.

Each claim:
- one fact that stands alone: name the drug, test, population and condition it holds for; never
  a figure out of its condition (a dose without indication, population and route; a sensitivity
  without test, threshold and reference standard; a risk without population and time frame; a
  trial effect without its comparison);
- in your own words: no run of eight words from the source (the copy test checks every page of
  the source), and not a sentence with a few words swapped;
- the source's strength kept (`can`, `may be considered`, `should`, `is recommended` differ), its
  numbers, units and qualifiers exactly;
- only what the page says, not what you know: no trial name, population size or arm detail the
  page does not print; a comparison sign (`≥`, `<`, `±`) you cannot read with certainty means the
  figure is left out (the copy test refuses a cut-off whose sign is lost or doubtful on its page);
- plain text, at most 500 characters, no markup, links or line breaks, and none of the words the
  bank reads as an instruction to a model (ignore, disregard, instruction(s), you must, you
  should, assistant).

`kind`, decided by these tests in this order: `trial_result` (a trial's or study's result, its
arms with their doses); `test_accuracy` (sensitivity, specificity, predictive value or likelihood
ratio, also at a stated cut-off); `dose` (any amount, ratio, frequency, duration or
dose-adjustment rule of a drug or product, a course length too); `threshold` (any numeric
cut-off, target, time window or monitoring interval that changes what is done); otherwise
`recommendation`, `mechanism` or `epidemiology`. A recommendation with a dose figure is `dose`,
with a cut-off or time window `threshold`. Signing is gated on `dose` and `threshold` only, so a
dose or cut-off under another kind is taught and keyed unsigned; when a figure might be either,
choose `dose` or `threshold`.

Fields, exactly: `id`, `point`, `statement`, `kind`, `tier` (1), `source` (the `SOURCE FOR
CLAIMS` object of the guideline it came from), `url` (its `URL FOR CLAIMS`), `locator` (`p. N`,
the PDF page of the `---- PDF p. N` header, or another page of the same PDF where the fact is),
`standing` (`checked`), `origin` (`library`), `checked` (the batch's date), and, only where
the input has a `TYPE FOR CLAIMS` line for the source, `type` as that line gives it and, optionally,
`rests_on` (without the line, neither: an older engine refuses a file that holds them): a list of the
studies or guidelines the passage itself cites for the fact, each as `doi:10...`, `pmid:<number>`
or a guideline's tag; empty when it cites none, left out when you cannot tell. No `anchor`. A source
marked `(derived ...)`: check its `body` against the document's first page in the index and correct it in every
claim of the point if wrong (noted in the log); title, year and url stay as given.

**Before you hand back**, for each point: the out file exists, `copytest` says `0 failing`,
`check.py` says `0 problems`, and the log has start, end and count. Write only your own points'
files. Anything that went wrong with a point goes on its log's third line, in a few words. Your
whole reply is `done` (or `failed: <a reason without clinical content>`): the orchestrator reads
the logs, not the reply.

## The checker brief

You are a separate session; you wrote none of the claims. Work in the work folder only: scripts
and temporary files go in `$B/work/`, never in the scratchpad folder your own instructions may
name, `/tmp` or any other temporary folder. Your report holds
ids, verdicts, pages and counts, never guideline wording.

1. **Totals** by kind, by domain and by point (`report`), and the gaps report's open items.
2. **Sample** at least 70 claims, stratified by domain and kind with a recorded seed: every
   domain, at least 6 of every kind, at least 25 dose or threshold claims. For each, read the
   locator page from the index (`library.db`: its passages in order; the pages either side too;
   a page flagged as empty cannot be read, so note it). Verdicts: confirmed; not in source (wholly or partly: a figure, a trial name
   or a population not on the pages); wrong (figure, sign, strength, population or condition);
   kind wrong (by the reader brief's tests in order); filed under the wrong point (a `nbr-`
   claim is judged against the decision of the point it names); locator off by
   a page (a note, not a fault, when the fact spans two pages).
3. **The stop rule.** A kind whose faults in the sample are over 5%: draw at least 10 more of
   that kind (new seed). Still over 5%: **read every claim of that kind** in the batch not yet
   read, with the same verdicts, and write each verdict into the report as you go (so a run cut
   short keeps what it read). The full read replaces the sample for that kind: its faults are
   fixed like the sample's (step 5) and the kind goes into the PRs; give the kind's fault rate
   over the full read in the report. If the full read cannot be finished, list the claims left
   unread: every point holding one is **held back whole** (all its claims, of every kind, leave
   the batch and its PRs, listed by point id). A held point has no claim in the bank, so a later
   `select` picks it again and it is written afresh; nothing of it is kept, so nothing has to be
   stored outside the batch folder. Never send part of a point: `select` skips a point with a
   `pas-` claim from each of its sources, so the held part would never come back. A `nbr-` claim is apart:
   unread, it alone is left out, whatever happens to the point whose file holds it. Kind mislabels count apart:
   relabel them all (every dose and threshold claim, and every claim `report` lists under
   `kind_check`: a recommendation or mechanism with a figure, an epidemiology claim with a
   compared figure), since signing is gated on those kinds.

   Why a full read and not a stop: with seven kinds, each sampled in a dozen or two, some kind
   goes over 5% by chance in a third to a half of batches even when the true fault rate is 2%
   (#508). Stopping then throws away the whole batch (1.5M tokens of readers on 2026-12-15) for
   faults in one kind; reading that kind in full costs about 1,800 tokens a claim (#461's small
   batch: 96 claims read for 170k) and finds every fault the sample only estimated.
4. **Full scans** over every claim: `copytest` (0 failing), `dups` against current bank `main` (0
   DUP; of a neighbour claim and a claim of the point's own pass, the neighbour claim is the
   one dropped), `report` with `--bank` (no point over the cap; every `misfiled` claim read and
   moved, dropped or kept; every `neighbour` claim read against the decision of its point), and a figure screen (every number of each statement found on its locator page
   or the next; the others read by hand).
5. **Fixes** go into a fixed copy of the claims, with ids recomputed for any rewritten statement;
   nothing is dropped silently (a list of dropped ids with reasons).
6. **Pull requests**: one per domain from current `main` (procedure step 9), the bank's
   `check.py` and tests passing. Do not merge.

## Lessons: how the inputs missed text in #435 and #440

Each fault is now prevented or reported by `passage_claims.py` (or a module it loads), with a
test in `tests/test_passage_*.py` on generated text.

1. **A named guideline left out.** The gatherer built an input only from guidelines with card rows
   on the point, so a guideline the decision line named was missing. Now every named source is
   gathered (by the decision's words where it has no card rows), and one not in the library is
   listed under `missing_sources`, by name.
2. **A source present only as its card rows and glossary.** Now each named source must give body
   pages that match the decision (beyond card rows, glossaries, contents and reference lists), or
   it is listed under `no_body`.
3. **The rationale far from the recommendation.** NICE gives the committee's reasons at the end of
   the document, beyond any window around the card row. Now the rationale that names the card
   row's recommendation number is gathered with the page after it.
4. **Relevant pages just outside the input** (figures, recommendation panels, step-down
   criteria), by section ranking or the word cap. Now the card row's whole section, the best
   pages for each part of the decision wherever they are, and the page after each are gathered,
   the cap is 12,000 words, and every page it cuts is reported.
5. **A page without a text layer** came through empty. Now near-empty pages are flagged (and, in a PDF run, read
   by OCR where the tools exist).
6. **Only one part of a two-part decision covered.** Now the decision is split into its parts,
   pages are gathered for each, and a part no page matches is reported. A part is looked for
   by the words its source holds (#512): two thirds of these reports (102 of 155 over the whole
   blueprint) could not have come out otherwise, whatever page was gathered, because the part
   was asked for a word on no page of the source (a word of the decision's own, or any word of
   one or two letters such as "CT"), or was left with too few words once those on more than
   half the pages were set aside (a guideline on the part's own subject). Synonyms would not
   have mended either. Now a word on no page is not asked for, short words in capitals are
   read from the page, and the two least common of the source's frequent words are used when
   fewer than two rarer ones are left. Over the blueprint: 155 such reports become 57, none
   new; 35 parts matched by the one word their source holds are listed apart; the newly matched
   parts have a bank claim citing a matching page as often as the parts that always matched
   (16 of 19 against 208 of 246), and the parts still reported never do (0 of 9). The same
   words choose each part's pages and decide whether a source gave body text, so inputs grow
   by about 5% (5,535 to 5,803 words a point) and "no body text" reports fall from 120 to 61.
7. **Statements carried over from an earlier edition** without their reasons sent readers hunting.
   Now such pages, and NICE rows dated before the edition, are flagged in the input.
8. **The copy test's page rule pushed claims onto the point whose input held the page.** Now the
   eight-word test reads every page of the point's named sources, and a page outside the input is
   a note for the checker, not a fault.
9. **Duplicates across readers.** (An input lists at most 60 of the bank's claims of its sub-topic
   and 60 of its guidelines, those most like the decision, and says how many there are; the
   duplicate scan compares with every one.) Now the duplicate scan runs over the whole batch at once and
   against current bank `main`, before any PR.
10. **Points over the 10-claim cap after a rebuild.** Now `report` lists them (and exits 1).
11. **Claims filed under a sibling point** (batch 2's reviewer: claims under one point that answer
    another point of its sub-topic or a related one). Now each input lists the neighbouring
    decision points, the reader files a claim under the point whose decision it answers, and
    `report` flags claims whose words match a neighbour's decision better than their own.
12. **A fact found for a neighbouring point was left out, and its flag lost** (#514: the reader
    named its page on the log's third line, and the run removes the batch folder; 16 such flags
    in one batch of 60 points). A list of flags for a later `select` would not have served: of the
    27 flagged pages, 16 are outside the input the neighbour's own gather builds; a page number
    does not say which fact was meant; and `select` never takes a point again once it has had
    its pass (3 of the 16 neighbours had, and after about nine more weeks all will have). Now
    the reader writes the fact as a claim of the neighbour at once (`nbr-`, at most 3 a file):
    it goes through the same copy test, checker and pull request, `select` does not count it as
    the neighbour's pass, the neighbour's own input lists it with its room under the cap, and
    `report` carries the logs' other notes out of the folder.

Not gaps: a guideline that truly lacks the topic. The gaps report says a part is uncovered; the
reviewer of the gaps report decides whether the source lacks it or the gather missed it.
