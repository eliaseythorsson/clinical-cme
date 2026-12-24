# Task: monthly watch

The 3rd of each month, 02:17 (Atlantic/Reykjavik). One session, one report: Part C (papers newer
than the guideline) **then** Part A (the central guideline checks) of `docs/maintaining-guidelines.md`.
Model: Opus, the session and its helpers (ADR 0035). Budget: at most one helper per list in Part A (that part's own rule), none in
Part C; at most 2 hours. No Mac.

**Web searches are one budget.** A run is one turn, and a turn allows 200 web searches, counted
together for the session and every helper (seen 2026-12-15, #500: Part A's checkers used all 200
and every search of Part C was refused). So the run splits them, and the order is the guard:

| Part | Searches | How it is kept |
|---|---|---|
| C, first | at most 40 | the session's own, made before any helper starts; it counts them |
| A, second | 150 | `central-checks --list --searches 150` lists only the checks 150 covers and writes each list's part into the list |
| spare | 10 | |

A refused search is never tried again and never read as "nothing found": Part C reports it
(`--refused`), a checker leaves the tag without a line. If the limit changes, change the three
numbers here and nowhere else.

**Trial** (README "Trial runs"): Part C at most 10 searches, Part A `--searches 30`; the rest as
written.

The hard rule: guideline wording and PDFs live only on the owner's Mac and in the private
`cme-library`; never in a public repository, an issue, a PR, a comment or a doc. Part A and Part C
write ids, tags, years and links only.

## Access

- `clinical-cme`: public. Clone read-only with `git clone --depth 1`; **do not attach it**. Part A
  must have no write access to it. A task made from a chat that had it can push to it all the
  same (#501): the preflight's first check then has the report say so (#589).
- `cme-library` (the ledger's `profile.library`): push access, used for three things only: Part C
  step 7 writes `suggested.jsonl`, and Part A step 5 pushes the results files and `results.digest`
  to branch `guideline-checks` (#505), and step 4 pushes the run record to branch `task-reports` (#461); `index` is read (step 3a) and never pushed. The task is made with it (push); a run cannot attach it
  (README "Making a task", #761).
- The owner's private bank, `<private bank>`, named in the prompt of a task made since the move to it
  (README): push access, for step 3a only. It is asked about there, and a run without it goes on.
- Connector: Claude_Docs (Part A's doc). The learner's store (the artifact page "Clinical CME") is
  read only, `data/state.json`.

## Steps

**Times** (README "Times", #507): write a line at the start of steps 1 to 3, named `preflight`
(the first, which starts the file), `part-c` and `part-a`, and `end` just before the report.

1. **Preflight** (`docs/tasks/README.md`): first, run `gh api repos/eliaseythorsson/clinical-cme --jq .permissions.push`,
   and the same for `eliaseythorsson/clinical-cme-stable`.
   On `true` do not stop (#589): note it for the report (step 4) and go on; never push, commit,
   open a PR or comment on either in this run. Then `git ls-remote https://github.com/eliaseythorsson/clinical-cme HEAD`;
   `gh api repos/eliaseythorsson/cme-library --jq .permissions.push` prints `true` (else
   the fix to name is: make the task again from a chat with that repo added, for push); Claude_Docs answers a `guide`
   call; `data/state.json` of the store reads (`mkdir -p /tmp/papers`, then into
   `/tmp/papers/state.json`, which Part C step 2 then uses as it is). First failure: one line, stop.
2. **Part C, first.** Follow `docs/maintaining-guidelines.md`, "Part C: papers newer than the
   guideline", steps 1 to 8, with at most 40 web searches (step 5 counts them). No helper is
   started before Part C's step 5 has ended.
3. **Part A.** Follow "Part A: the check", whole, including its push of the results and its one Claude Doc, with `--searches 150`
   in its step 2 and `--seal` in its step 4: the doc's first block is `results.digest`, without
   which Part B refuses the results (#505). Its checkers search the web, and read a page only with the
   clone's `fetch_source.py`, as the prompt in its step 3 says, never with `WebFetch`: that can wait
   for an approval nobody is there to give (#605). Keep the doc's link and its summary. A failure in Part C does not stop Part A,
   and the other way round; report both. The two parts' own "Finish" replies go into the report
   below.
   **3a. Corrections, retractions and old reviews** (#807): follow `docs/article-watch.md`. It uses no
   web search and no helper, and a failure in it stops nothing else. It reads branch `index` of
   `cme-library` and works in the owner's private bank, the one the prompt names; where it names none, or
   the task was made without it (`gh api repos/<private bank> --jq '[.private, .permissions.push]'` does not print
   `[true,true]`), it asks about the library's documents only, changes nothing, and the report names
   every retracted or corrected one and `not read: the private bank`.
4. **Report.** First leave the run record (README "Run records"), with `prs` empty, but only if
   the task's prompt names `task-reports` among the library repo's branches: if it does not, push
   nothing to that branch, leave no record and end the report `no run record`. Write the record to
   `/tmp/run-record.json`, then:

   ```
   set -e
   rm -rf /tmp/tr-push
   git init -q /tmp/tr-push && cd /tmp/tr-push
   git remote add origin https://github.com/<library>
   seen=0; git ls-remote --exit-code --heads origin task-reports >/dev/null || seen=$?
   if [ "$seen" = 0 ]; then
     git fetch -q --depth 1 origin task-reports || git fetch -q --depth 1 origin task-reports
     git checkout -q -b task-reports FETCH_HEAD
   elif [ "$seen" = 2 ]; then git checkout -q --orphan task-reports
   else echo "cannot read the library repo"; false; fi
   mkdir -p monthly-watch
   cp /tmp/run-record.json "monthly-watch/<run's date>.json"
   git add monthly-watch
   git -c user.name="Monthly watch" -c user.email="monthly-watch@users.noreply.github.com" \
     commit -qm "Run record <run's date>"
   git push -q origin task-reports
   ```

   `<library>` is the ledger's `profile.library`. The branch starts afresh (`--orphan`) only when
   `ls-remote` answers that it does not exist (exit 2); otherwise a failed read stops the script
   and the record counts as not written. Never force-push. Then, as your final reply, 5 lines or fewer: step 3a (its doc's step 5, on the line of Part C), Part C (the step 8 line: papers named, how
   the search went in `searched_line`'s words, `over_cap`, `refused`), Part A (the doc's link,
   counts by status (the editions, and each set's region), tags superseded or changed by name, tags listed that got no line, tags held
   back), token use (the helpers' summed `subagent_tokens`, README rule 4; no estimate of the
   session's own), the
   times (README "Times"), and `push: clinical-cme` when step 1's first check printed `true`
   (#589). A
   result of Part A is filed later in a session with the owner (Part B), not here.
