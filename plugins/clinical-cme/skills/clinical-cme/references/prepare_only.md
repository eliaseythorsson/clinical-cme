# Prepare only, and always-ready rounds

Sessions with no round in them: the whole job is to make sure the next round is ready. The
preparation itself runs on `turn --prepare`, as `preparing.md` §2 says; what is made ready, and
when, is `preparing.md` §1.

## 1. Prepare only (a scheduled task, or "prepare my next round")

The learner is not there: ask nothing, and never write anything about the round's content.

1. Read the store as at the start of a round (SKILL.md, "Starting a round", step 1: `state.json`,
   `page.json`, `prepared.json`, and `cme/prefs` when it exists) `data/guidelines.json` and `data/concepts.json`.
2. `python3 cme.py turn --work <work> --prepare --store <work>/store --version <version read>`
   (plus `--prefs '<the cme/prefs JSON>'`, so the round is written for the mix and the
   paragraphs set on the page). A scheduled task has no message from the learner: pass no
   `--today` and no `--utc-offset`; the job is dated by the offset the learner's rounds recorded
   (`state_settings.md` §1.1). The learner asking for a **new** round in place of the one prepared
   ("set aside my prepared round", "make me a fresh one", "redo the prepared round"): add
   `--replace` (issue #390). The round prepared stays in the store until the new one is
   published over it, so it is not lost if the preparation stops; say nothing of its content.
3. Act on each `next` as `preparing.md` §2 says, `turn --prepare` again until `then` is `done`.
   Give each finished helper's tokens to the next call, `--helper-tokens ID=N` (`id` from
   `next.helpers`; `ID=N,MS` when the result gives its duration in milliseconds): the round carries
   what it cost.
   Publish its `files` pinned to the version you read; if the store changed in between, stop: a
   round is being played.
4. Reply with the line in `next.say` ("Next round prepared.", or that a round is already
   prepared, or why none was), word for word. Nothing else.

## 2. Always-ready rounds ("prepare my rounds overnight", and off again)

Create (or delete) a scheduled task, daily at a quiet hour in the learner's time zone, with the
prompt "Run the clinical-cme skill in prepare-only mode: make sure the next round is prepared.
Do not show or describe its content." and set `settings --config '{"prepare_task": true}'` (or
false; `requests.md` §1 for the `settings` call). Say which approval setting the task got: a
run that has to ask waits with nobody there, so its settings need "Automatically approve" on.
It covers the days when the preparation after the close did not finish (the app closed early,
the reflection skipped) and stops at once when a round is ready. If this session cannot
schedule tasks, say so.
