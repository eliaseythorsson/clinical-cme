# Task: overnight prep

Nightly 02:32 (Atlantic/Reykjavik). The skill in prepare-only mode: the next round is made ready
while the learner sleeps. Behaviour is unchanged; this file only adds the preflight and the report.
Model: as the skill sets its helpers (#453). Budget: the skill's own; nothing added here. The task
asks for no repo in its prompt and the Mac is not needed. It attaches one itself, for reading:
the learner's library (`profile.library` in the ledger, the owner's `cme-library`), so that the
round is written from the library's topic cards and confirmed rows (#497). Its environment may
still attach and clone `clinical-cme` (#520); the preflight stops the run if the session can push
to it, since the preparation's checker helpers read web pages.

## Steps

1. **Preflight** (`docs/tasks/README.md`, "Preflight"). First,
   `gh api repos/eliaseythorsson/clinical-cme --jq .permissions.push` must not print `true`; on
   `true`, print the README's line for it and stop. Then the connector: the learner's store, the private
   artifact page "Clinical CME". Read `data/state.json` from it. If it cannot be read, print one
   line (`preflight failed: the Clinical CME artifact page cannot be read; open the app once and
   check the connector: see clinical-cme#455`) and stop.
   Then the library: when the ledger's `profile.library` is a repository (`owner/name`), attach
   it **for reading** with `add_repo` (a deferred tool: load it with ToolSearch first; the task
   carries the Claude_Code_Remote connector that provides it), never for push. This is no stop:
   if it cannot be attached, or `add_repo` is absent, go on; the preparation's line says the round
   was prepared without the library (step 3).
2. **Prepare.** Follow `plugins/clinical-cme/skills/clinical-cme/references/prepare_only.md` §1,
   with the skill installed in the session. Its last step is the one reply it allows: the line in
   `next.say`, word for word. Never show or describe the round's content.
3. **Report.** Reply in one line: the `next.say` line and your token use. Nothing about
   the round's content. `turn --prepare` fetches the library's two small files (its `fetch`) and
   checks that the repository answered: when it did not, `next.say` reads "Next round prepared,
   without your library: it could not be reached." (or "…: its files were not brought in." when
   the fetch was not run), so the report names it with no step of yours.
