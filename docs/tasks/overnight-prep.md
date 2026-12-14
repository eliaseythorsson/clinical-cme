# Task: overnight prep

Nightly 02:32 (Atlantic/Reykjavik). The skill in prepare-only mode: the next round is made ready
while the learner sleeps. Behaviour is unchanged; this file only adds the preflight and the report.
Model: as the skill sets its helpers (#453). Budget: the skill's own; nothing added here. No repo
is attached and the Mac is not needed.

## Steps

1. **Preflight** (`docs/tasks/README.md`, "Preflight"). Connector: the learner's store, the private
   artifact page "Clinical CME". Read `data/state.json` from it. If it cannot be read, print one
   line (`preflight failed: the Clinical CME artifact page cannot be read; open the app once and
   check the connector: see clinical-cme#455`) and stop.
2. **Prepare.** Follow `plugins/clinical-cme/skills/clinical-cme/references/prepare_only.md` §1,
   with the skill installed in the session. Its last step is the one reply it allows: the line in
   `next.say`, word for word. Never show or describe the round's content.
3. **Report.** Comment on #454 in one line: the `next.say` line and your token use. Nothing about
   the round's content.
