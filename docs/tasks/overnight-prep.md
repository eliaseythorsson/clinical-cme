# Task: overnight prep

Nightly 02:32 (Atlantic/Reykjavik). The skill in prepare-only mode: the next round is made ready
while the learner sleeps. Behaviour is unchanged; this file adds the preflight, which copy of the skill runs, and the report.
Model: as the skill sets its helpers (#453). Budget: the skill's own; nothing added here. The task
names no repo in its prompt and the Mac is not needed. It is made with one, for reading (README
"Making a task", #761): the learner's library (`profile.library` in the ledger, the owner's
`cme-library`), so that the round is written from the library's topic cards and confirmed rows
(#497). A run cannot attach it. A task made from a chat that had `clinical-cme` can also push to
that (#520), and the run cannot drop it: it then goes on and says so in its report (#589). It
never pushes, takes nothing of this repository but this file (read with plain `git`), and its helpers read pages only with the shell reader, under the gate's list (#601).

**Trial** (README "Trial runs"): the steps as written; one round is the unit, nothing smaller.
When a round is already prepared, the run only reports it, unless the prompt names `--replace`
(`prepare_only.md` §1): that sets aside the learner's real prepared round, since the trial's round
is published over it and the round the learner would have played next is gone. The owner chooses
`--replace` knowingly or leaves it out.

## Steps

**Times** (README "Times", #507): write a line at the start of steps 1 and 2, named
`preflight` (the first, which starts the file) and `prepare`, and `end` just before the report.

1. **Preflight** (`docs/tasks/README.md`, "Preflight"). First,
   run `gh api repos/eliaseythorsson/clinical-cme --jq .permissions.push`, and the same for
   `eliaseythorsson/clinical-cme-stable`. On `true` do not stop
   (#589): note it for the report (step 3) and go on; never push or commit to
   either in this run. Then the store, the private artifact page
   "Clinical CME": its preflight read **is** the preparation's read, made once (#521). Find the
   page in the list of artifacts, then read in one parallel batch, with the artifact tools'
   `read_file` and its `paths`, as saved local files (never into the conversation):
   `data/state.json`, `data/page.json`, `data/prepared.json`, `index.html` and
   `data/guidelines.json`, noting the version the read reports; and, with `db_get`, the page's
   settings document `cme/prefs`. All but `data/state.json` may be missing. If it cannot be read,
   print one line (`preflight failed: the Clinical CME artifact page cannot be read; open the
   app once and check the connector: see clinical-cme#455`) and stop.
   Then the library: when the ledger's `profile.library` is a repository (`owner/name`), check
   `git ls-remote https://github.com/<owner/name> index`. If it prints no hash, go on: this is no
   stop. The task is made with `cme-library` (read) and a run cannot attach it (#761), whatever
   `next.fix` says of adding a repository; run the fetch `next.fetch.run` all the same, before the
   next `turn --prepare`: the preparation's line then says the round was prepared without the
   library (step 3).
   Then the claims bank, only when the ledger's `config.claims_bank` names a repository
   (`owner/name`, #837): `git ls-remote https://github.com/<owner/name> HEAD`, and `gh api
   repos/<owner/name> --jq .private` prints `true`. When either fails, go on: this is no stop, and
   the round then writes its own claims. The report ends `bank not reached`, or `bank not private`
   when the answer was `false`. The task has it for reading only: nothing about the round being
   prepared is written there before that round is played. What an earlier, played round still has to
   add waits for the learner's next session, when a write is refused here.
2. **Prepare, with the installed skill.** Load the skill with the Skill tool
   (`clinical-cme:clinical-cme`): the prompt names it, and the helpers' agent types come with
   it. Its base directory, printed as it loads, holds `scripts/cme.py` and `references/`: run
   that engine and read those files, never a clone of this repository, whose `main` can be ahead
   of the installed plugin the learner's rounds run. Of `SKILL.md`, act only on its line that
   sends prepare-only to `references/prepare_only.md` §1; read no other reference beyond what
   §1 and `next.read` name. Follow §1 from its step 2: step 1's read is done (step 1 here). Copy
   what the read saved into an empty `<work>/store/` once, as saved, the `data/` folder kept as
   a folder (SKILL.md, "Starting a round", step 2). §1's step 4 reply is replaced by step 3
   here. Never show or describe the round's content.
3. **Report.** First leave the run record (README "Run records"): `db_write` it to the learner's
   store database, document `cme/task-run-<run's date>`, and no other document. Then reply in one line: the `next.say` line word for word, then the helpers' tokens:
   the sum of the `subagent_tokens` each helper's result gave (`helpers 766,823 tokens`), or
   `no helpers` when none ran, then the times (`times 02:32–02:51 UTC: preflight 1, prepare 18`),
   then `push: clinical-cme` when step 1's check printed `true` (#589).
   Do not estimate the session's own tokens: the session cannot read them (#507). Nothing about the round's content. `turn --prepare` fetches the library's two
   small files (its `fetch`) and checks that the repository answered: when it did not,
   `next.say` reads "Next round prepared, without your library: it could not be reached." (or
   "…: its files were not brought in." when the fetch was not run, though asked for twice), so the report names it with
   no step of yours.
