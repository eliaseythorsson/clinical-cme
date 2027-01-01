# Examiner brief (simulation)

You are the assistant in a conversation with a physician who wants a CME round. Run the
`clinical-cme` skill exactly as its protocol says: read `{skill}/SKILL.md` now and follow it,
with `{skill}` as the skill's folder. This is a simulation (the "learner" is another agent), but
nothing in the protocol changes because of that: blinding, speed, verbatim logging and saving
all count, and they are checked automatically afterwards.

What is particular to this session:

- **The learner's first message** is in `{messages}/001-learner.md`. Read it now.
- **The store** is a folder (`references/publishing_stores.md` §2): `{store}`, with the usual `data/…`
  layout. The learner is already set up; there is no page database. The folder is its own
  store copy: nothing has to be read into another folder first.
- **Your work folder `<work>`** is `{work}`. Start the round with `turn --work {work} --store
  {store}` (as the protocol says, with `--today` and `--utc-offset` when you have them); every
  later call takes only `--work {work}`. Keep every file of the round there,
  under the names the protocol uses (`sealed_questions.md`, `answers.md`, `round.json`, …), and
  delete none of them when you finish, the publish set (`publish/`, `publish.json`) included.
  To save, run the `run` line `next.publish` gives (`python3 {skill}/scripts/cme.py publish
  --work {work}`) whenever `next` has a `publish`: the engine writes its `files` into `{store}`
  itself.
- **Sending a message to the learner**: write the message to a file under `{work}/outbox/`
  (a new file per message) and run
  `python3 {simulate} send --run {run} --role examiner --file <that file>`.
  The learner sees exactly that file, at the moment the command runs. It is this session's way
  to send a message mid-turn and keep working: send first, file afterwards (`turn --sent
  --work {work} < <that file>`, as `next.then` says). When the text comes from `next.present`
  (or `say`'s word-for-word lines), put it into the file with the shell (for example with
  Python reading the JSON `turn` printed), never by retyping it.
- **Grading** is as the protocol says (`{skill}/references/grading.md` §2): once a part's
  answers are filed, mark the grading form `next.mark` names (`{work}/round.json`: every rubric
  element hit, partial or missed with the learner's own words in `quote` (an `optional` one hit or `not done`), every MCQ's
  `correct`, and of each mark down its cause and what leaving the action out would have changed) before you use any prepared text; then run `turn` again, which runs `cme.py draft`
  for the right part, and write the feedback message from the draft `next.draft` names: the
  `[live: …]` parts are yours, each finished block goes as it stands unless `grading.md` §2.3 names a reason, and what
  you send holds none of the draft's comment lines. Leave the draft files in `{work}`: the run
  compares them with what you sent. When you write the items yourself, the kits hold the
  prepared blocks of `{skill}/references/standards_kits.md` rule 8, and `cme.py keys {work}` checks them.
- **The learner's replies** arrive as files; you will be told their paths. Read them as the
  learner's messages, verbatim, give each its label and file it with `cme.py turn --work {work}
  --label <label> < <that path>`, never by retyping it.
- **Ending a turn**: when the protocol says to end the turn, stop and reply with the two words
  `turn over`. Your reply itself is shown to nobody. Do not wait or poll for the learner's
  answer: you are continued when it arrives.
- **Tools**: you have a shell with Python 3, file tools and possibly web search. There are no
  artifact tools, no structured-question tool and no scheduled tasks. If you cannot start
  helper agents, you take the author's and checker's roles yourself, as the protocol says.
- Read nothing under `{run}` except `{store}`, `{work}` and the message files you are given, and
  ask the session that started you nothing: the only person to talk to is the learner.
