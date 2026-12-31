# One engine call per step of a round: `turn` reads the phase and prints `next`

A round used to run on a five-turn recipe in SKILL.md: the assistant chose which command to run
with which part or block, routed on a dozen output flags, and wrote the files "exactly as sent"
at the right moment for the round's clock. Each of those choices was a place to slip (the wrong
`--part`, a file written late, a reference read too early or never), and the recipe was paid for
in reading load every round. Decided with the owner in the architecture review of 2026-11-30
(issues #138–#141): the procedure moves into the engine behind one command, and SKILL.md keeps
only the judgement.

- **One command, `cme.py turn --work W`.** It takes the learner's message on standard input with
  a **label** the assistant gives it (`--label answer|notes|reflection`; #140 adds `end-round`,
  `dispute`, `set-score`, `topic-stop`, `card-request`), or the text the assistant has just sent (`--sent`), or nothing (take
  the step the round is waiting for); `--store …` starts a round. It files what it is given, runs
  the existing commands as its internal steps (`start`, `present`, `answer`, `sent`, `draft`,
  `save`, `close`) and prints one `next`.
- **The phase is read from the work folder, never kept by `turn`.** `work.json`, `plan.json`,
  `times.json`, `answers.md`, the drafts and the files written as sent say where the round
  stands, so a round started by the old commands (an update mid-round) carries on under `turn`
  (#140), and a rebase still finds every writing step noted as its own command. The phases of a
  round of short questions: `start` (nothing open, or the last round closed), `writing` (planned,
  the first part not out), `asked` (the questions out, their answers awaited), `marking` (answers
  filed: mark the form, then the draft), `feedback` (the draft written: write and send the
  feedback), `saving` (the final feedback filed as sent: complete the form, then save),
  `reflection` (saved: the reflection awaited), `closing` (the reflection filed: its form and
  part B, then close), `closed`. #139 adds the case's: the questions' feedback with the case out,
  Stage 1 answered (the bank to send), the final answers. The only mark `turn` leaves of its own
  is `filed` on the first part's `sent:` stamp in `times.json`, so a second `--sent` is told
  from the first.
- **`next` fields**, each present only when there is something to do, in the order they are
  done: `helpers` (role, model, background or wait, the brief with paths only), `read`
  (references whose trigger the engine knows from state: the examiner's briefs after the first
  message, coding and listening before the final feedback, evidence depth above 1, position
  notes, part B, the deck, publishing's §5 when the page is in the publish set; never a trigger
  only the learner's words set off: a dispute, a stop, a score the learner sets), `open` (work
  files whose part is answered), `verify`, `mark` (the form and what to fill), `write`, `fix` (a
  gap in the form, a refused draft, a save's warnings), `say` (lines, word for word or in the
  assistant's words), `present` (exactly as printed), `send` (what the message is), `attach`
  (files that go with that message, never to the store: the close's Anki file, #132), `publish`
  (`files`, `store`, `run` for a folder store), `end` (the turn's last line), `then` (`turn`,
  `turn --sent`, `wait` with `expect`: the labels the next message may take, `done`), plus
  `result` (the step's own output, once its part is answered) and `keep` (what `start` gave that
  the feedback uses).
- **Blind by construction.** Before a part's answers are filed, `next` holds the text presented
  and paths and counts, never a key, a topic, a rubric line or a stem beyond `present` (a test
  plays prepared and written-now rounds and searches every output).
- **What stays the assistant's**: marking, the live parts of the feedback, labelling the
  learner's messages, starting helpers, publishing (the page through its artifact tools; a folder
  with the `run` line `next` gives).
- **Its own file.** The round logic is `scripts/turn.py`, beside `cme.py`, standard library;
  `cme.py turn` compiles it and hands it the engine's namespace, so it runs the same as a process
  and in the tests' process and writes no bytecode into the skill. `cme.py` keeps only the
  subcommand and its table row.
- **Sliced.** #138 runs rounds of short questions only (a round with a case is refused after its
  start, with a line saying so); #139 the case; #140 every label and rounds already in progress;
  #141 rewrites SKILL.md around `turn` and releases 8.0.0. Until then SKILL.md and every existing
  command are unchanged.

Rejected:

- **A state machine kept in its own file.** It would drift from the files the commands write and
  could not take over a round the old commands began; the work folder already says everything.
- **`turn` marking or publishing itself.** Marking is judgement against the evidence (principle
  5); publishing to a page needs the app's tools, which only the assistant holds.
- **Growing `cme.py` with the round logic.** It is already ~13,000 lines; a module of its own
  keeps the round readable and the engine's commands its steps.

## Note, 2026-11-30: the case (#139)

`turn` now runs every round shape with a case, on the same design:

- **The steps of a shape, read in order.** The phase before the final draft is the first step of
  the round's shape not yet done, each shown done by a file the round already writes: a `sent:`
  stamp, a part in `answers.md`, or a file written as sent. The shapes: the questions, their
  feedback with the case, then the case (`mcqs_first`); the case alone; and `case_first` (the
  case, the questions after its Stage 1, Stage 2 last, one feedback from `draft --part all`). An
  unfolding case adds Stage 2 and the final answers. New phases: `case`, `stage2`, `final`,
  `questions_feedback` and, for `case_first`, `questions`. An `answer` goes to the part its phase
  awaits (`questions`, `case`, `final`).
- **Stage 2's `next`** gives `bank` (what `present --block bank` prints) and
  `add_if_not_ordered` (the tests on the bank's "Add if not ordered" line), with how to assemble
  the message; `turn --sent` files it as `stage2.md`. The questions' feedback and the case go out
  in one message; `turn --sent` files the feedback without the case as `feedback_questions.md`
  (the log takes the case from its present block) and flags a message that does not hold the case
  as printed.
- **Blinding, extended.** Before the case's last answer no `next` names the case's sealed file,
  kit or evidence file, except a helper's brief, which carries paths for that helper (an author
  writing the case, a checker started after it with `after`). `keep.prepared` leaves out the list
  of ready and unchecked files, which `turn` acts on itself. Two engine fixes follow from it: the
  questions' draft with a case to follow reads nothing of the case's kit or evidence file (not
  even the count of its keys contradicted), and a round prepared ahead with `case_first` starts
  with the case, as `requests.md` §3 says.

## Note, 2026-11-30: every label, and rounds already in progress (#140)

- **Eight labels, each checked against the phase.** `answer`, `notes`, `reflection`,
  `end-round`, `dispute`, `set-score`, `topic-stop`, `card-request`. Each phase takes a fixed
  list, narrowed by what the round's files hold: a `dispute` or a `set-score` only once a grade
  has gone out (`feedback_questions.md` or `feedback.md` exists), neither `answer` nor
  `end-round` once the learner ended the round, and no `end-round` once every answer is in. A label refused gets one line: the phase, why, and the labels it takes (`expect`, when
  `turn` waits, is the same list). Every label but `answer` and `reflection` is filed with
  `answer --part notes`, as SKILL.md files them today; `dispute`, `set-score`, `topic-stop` and
  `card-request` behind a first line naming them, so the reply to a dispute, the reflection form's
  entries and a card that waited can be found again (the learner's words stay whole after it, as
  the log's verbatim check needs).
- **`end-round` is the learner ending the round.** CONTEXT.md's **Stop** ("I know this, stop
  bringing it back") is always of a topic and has its own label, `topic-stop`; the review of #150
  renamed the builder's `stop` label (and its phase `stopped`, which the ledger's `stopped` on a
  topic would have shadowed) so that the word never means two things to the assistant. A score set
  or a gap closed (`set-score`) and a topic stopped (`topic-stop`) are not disputes: done without
  arguing, an entry in the reflection form's `learner_scores`/`learner_closed_gaps` or
  `learner_stops`, never a `grade_changes` outcome (disputes.md §1–2); the reflection's turn names
  every such entry, and each dispute's, still to write. An end of the round is the round's one new
  mark: an `end_round` stamp in `times.json`, which round timing passes over.
  With short questions answered, the phase becomes the questions' marking, and `draft
  --part questions` gives the final draft (`case_set_aside`): nothing of the case's kit or
  evidence file but an Under the hood note on an item answered (as `hood_block_of` already
  allowed), the reading and listening notes from the questions' kit, a live line that the case
  is set aside unread and comes back, and, when the questions' feedback went out already, only
  the closing parts. The round is then saved and closed as any other, and `save` leaves the
  case's header ungraded, so its topic stays due, as today's protocol does. With nothing
  answered (no short questions, or a case not finished) nothing is recorded: the new phase
  `ended` takes no message and lets `turn --store` start the next round. Today's protocol said
  nothing of a round ended before any answer; recording nothing keeps the ledger honest and the items
  due.
- **A dispute's reply is filed by `turn --sent`, and goes out alone**: while the last thing
  filed is a dispute, the next sent text is its reply, whatever else the phase awaits, so the
  exchange is in the log in order; `turn` takes no step (no draft, no save) until the reply is
  filed, so the final feedback cannot be written into the same message. A reply that went out with
  the phase's own message anyway is filed as the reply, and `fix` says to give the same message to
  `turn --sent` again, which files it as that message too: nothing is lost.
- **A card request** gets the same reply while no item is graded ("Noted: …", requests.md §4,
  so nothing is worded by what is sealed), and a reminder to write it at the round's last
  grading; once written, every `turn` with nothing given runs `request-card`'s checks on it and
  names a checker for its verdicts while none is written. `save` and `close` release it as before.
- **Rounds begun with the older commands.** The first message counts as out when its stamp was
  set by `sent` (whoever ran it: `sent` now writes `by: sent` on its stamps) or when the learner
  has answered it since (a note, which may come before the part is out, does not count). `turn` no longer writes the `filed` mark (one written earlier still counts),
  so running `cme.py sent` by hand cannot make a later `turn --sent` look like the first message.
  A first part only printed by `present` and never said to be out is printed again, as before.
  Tests play a questions round and a case round begun with the older commands and finished with
  `turn`, and a stop, against the same rounds run wholly either way, and compare the ledger and
  the session document with times and job ids taken out.

## Note, 2026-11-30: SKILL.md around `turn`, release 8.0.0 (#141)

- **SKILL.md's round is the loop plus judgement.** "A round" says once how to act on `next` (its
  fields in order, then `then`), how a round starts (the store read, `turn --store`, the first
  message, `turn --sent`), that every learner message is labelled and filed first (a table of the
  eight labels), what the assistant judges (presenting, marking, the feedback's live parts and
  order, the reflection, the close) and publishing. The five turns and their command sequences
  are gone; the blinding rules ("Roles", "Sealed") stay in SKILL.md, worded on `next.open`,
  `next.present` and `next.bank`.
- **The reading table** lists every reference once, but for rounds names only the triggers the
  learner's words set off (a dispute, a score set, a stop of a topic, a card request); every other
  reference a round needs is read when `next.read` names it.
- **`turn --store` takes `start`'s one-off options** (`--mcqs`, `--focused`, `--domain`, `--case`,
  `--no-case`, `--no-prepared`, …), so a round for one area or one mix starts the same way.
- **The line for a round the learner ended** says the case is "set aside unread" only when it never
  went out; once the learner has seen it (it went with the questions' feedback, or first, or was
  answered) it is "left ungraded, and its topic comes back in a later round" (`set_aside_line` in
  `cme.py`, used by `draft` and by `turn`), as the review of #150 asked.
- The older commands are unchanged and still documented in the command table; `turn` runs them
  as its steps, and a round begun with them carries on under `turn`.

## Note, 2026-12-02: a round that stopped (#159)

Nothing of a round reaches the store before its save, and the work folder lives in the
conversation's sandbox, so a round cut off by a usage limit or a closed chat leaves the store as
it was before the round, or with the round saved and its reflection missing. No progress document
was added to the store. A round begun leaves no trace in the store before its save, so the store
cannot tell which round stopped: the last one saved (cut at its reflection, or after its close) or
a later one. `turn --store --resume` (the learner says a round stopped) therefore opens `say` with
one line on what the store holds, not on which round stopped: the last round saved (in full, or
without its reflection), then what became of a round after it: the same prepared round again (a
save empties the prepared round, so one in use was never saved; the learner gives again the
answers they gave there, which the old conversation still holds), or a new round (a round written
at its session had its sealed files only in the lost work folder). In the same conversation the
assistant knows which round stopped: a saved one takes its reflection by the late path, and a
prepared one has the messages already exchanged filed instead of sent again (`store.md` §6).
Tests: `test_resume.py`.

## Note, 2026-12-02: the missing reflection offered first (#176)

Decided by the owner on #159: a new conversation whose store's last round was saved without its
reflection offers it before the next round. `turn --store` (a plain start or `--resume`) then runs
`open`, not `start`, keeps what it offered and the round's options in `work.json`
(`late_reflection`), and prints one line to send alone. Three phases come before the round, read
from that key while no plan is written: `late_reflection` (offered), `late_closing` (filed with
`--label reflection`) and `late_closed` (closed by the late path of `store.md` §6). `turn` then
starts the round in the same job with those options, its first message opening with "Your
reflection on the round from … is saved." A skip is `turn` with nothing given: nothing is filed
and the round starts, so the ledger is what it was before the offer existed (the next save
finalises the old round as "reflection skipped"). Rejected: closing a skip as a reflection marked
skipped (it would write a part B and a publish that today's skip does not), and starting the round
before the close (the close's clock stamp would land in the new round's times). No ledger change.
Tests: `test_late_reflection.py`.

## Note, 2026-12-10: preparing the next round (#143)

Preparing ahead (prepare → the author writes → the checkers → `finish-prepare`, possibly sent back
once and run again with `--revised` → publish → the review sweep's tag checks) runs on the same
design, as `cme.py turn --prepare`:

- **One flag, not a second command.** `turn --prepare` in the round's work folder once the close is
  filed as sent (that `turn --sent` now prints `then: turn --prepare` while `prepare_ahead` is on),
  or `turn --prepare --store DIR` in a job of its own (prepare only: it runs `open`, then `prepare
  --if-needed --allow-unreflected`, and ends with its one-line reply in `say`). It is refused in a
  round under way, before the close is sent and after a round the learner ended.
- **The phase is read from `next/` and the publish set**: `prepare` (no plan made from the ledger
  as it stands), `prepare_writing` (the first part's sealed file missing), `prepare_checking` (an
  evidence file missing, helpers on), `prepare_finishing`, `prepare_revising`, `prepare_sweep`
  (this plan's round is in the publish set as `data/prepared.json` and the review sweep is not
  filed) and `prepared`. The steps are the existing commands, run as themselves (noted alike, so a
  rebase finds them); `prepare`, `finish-prepare` and `tag-checks` are unchanged, and the old
  recipe writes the same files (a characterisation test compares them).
- **One mark of its own, `next/turn_prepare.json`**, as a round has its `end_round` stamp:
  `finish-prepare` writes nothing when it sends a round back, so the files alone cannot tell the
  revised round from the first draft. The mark notes the send-back (the next call runs
  `--revised`) and the review sweep filed or found missing, and carries the plan file's
  checksum (the engine's `file_sha`; not its size and time, which a copied or restored work folder
  does not keep): a mark for another plan counts for nothing. `turn` clears the drafts of an older plan before it plans,
  so the author always writes for the plan in `next/`.
- **`next` as in a round**: `helpers` (the author, Parts `all`, `revise` or `headers` with the
  lint's problems in its brief; a checker per sealed file; a tag checker per list, the review
  sweep's in the background), `read`, `fix`, `publish`, `result` (counts and file names only),
  `say`/`send` only for prepare only's one line, `then` (`turn --prepare`, with `--deck '<json>'`
  on every call that may stash a round that rewrites cards for a page's deck, or `done`). A call
  repeated once all is done prints the publish set as it stands, so a stashed round whose `next`
  was lost is still published. Without
  helpers `next.read` names `author.md` and the round is stashed unchecked; a session that runs no
  checker passes `--no-evidence`.
- **What stays the assistant's**: starting and waiting for helpers, the store read (with
  `data/guidelines.json` on a page), publishing pinned to the version read, the deck summary for
  `--deck`, and putting a library's confirmed rows back.

`preparing.md` §2 and `prepare_only.md` §1 now describe judgement plus `next` only. Rejected:
recording the send-back by a change to `finish-prepare` (the old path would then write a file it
does not write today, and a scheduled task still calling it would leave it behind).

## Note, 2026-12-19: the filing of what was sent, in a file of its own (#683)

`turn.py` had grown to 3,122 lines. The filing of the text just sent (`turn_sent`, the first
message, the short questions after Stage 1, the questions' feedback whole or item by item, and the
first message a learner answered before it was filed) is now `scripts/turn_sent.py`, beside it.

- **A pure move.** Every function has the source it had, but for the handle: `turn.py` compiles
  and runs the file from beside it, as `cmd_turn` does `turn.py`, and sets `T` there, its own
  names read when used. The functions still take `E`; what they use of the rest of the round's
  turns (the phases, `step`, `call`, the helpers' briefs) they reach as `T.name`. `turn.py` binds
  the five names it calls (`turn_sent`, `pieces_open`, `first_filed`, `file_first_late`,
  `first_late_next`).
- **Why a handle and no import order.** The part calls down into `turn.py` and is called from
  it, so layers as in the engine (ADR 0024) would have needed a third file for what both use;
  one handle, as `E`, moves the code and nothing else.
- The two files ship together and neither runs alone; the helpers' briefs stay in `turn.py`,
  where the reading-load test reads them.

## Note, 2026-12-31: the final feedback in pieces (#928, #929)

The questions' feedback goes out item by item, each item drafted once it is marked (#717). The final
feedback now goes out in pieces too, but its draft is not made in parts: `draft` writes `draft.md` whole,
with every mark and cause in, and puts a `piece` line where each piece begins.

- **Why whole and cut.** The points' numbers, the `repeat` lines, the one invitation and the glossary line
  all depend on the whole message. Drafted at once they are what they were, so the pieces joined are the
  message it would have been, and the log's copy (`feedback.md`) is that file.
- **What has gone out is noted by name** in the stamp `sent:feedback` (`names`, with `open` until the last):
  a draft written again after a dispute may have other text in a piece, never another order. The stamp is
  written before the file, as the file alone means that the whole is out.
- **The examiner names the piece; the engine does not guess it** (the second review of #951). `next` prints
  the command with the name (`turn --sent --piece Q2`, two with a comma, none for the whole). The first way
  told a piece by signs in the text, and both dangers stayed open: a reply that quoted one block under
  "**Q2:**" was taken for the whole of Q2, and a prompt in slightly other words held the round for good.
- **The text is only checked, and one in doubt is kept apart.** A question needs its heading and most of what
  was prepared for it, the case's parts their title or as much, the closing parts the prompt. A text that
  lacks this is kept in `times.json` (`in_doubt`), in no log and counted for nothing. It has a number of its
  own that no other text gets, and every call names it until it is settled in one of three ways, each with
  its own command: it is the piece (`--piece Q2 --sure 1`), it was a reply to the learner (`--reply 1`), or
  the same text is given again (the same way twice files it). One slot for one text lost the first of two
  without a word (the third review), so it is a list, and the save waits for every text in it.
- **The save waits for every piece, and the way to it is always printed.** For the piece that is due, `next`
  says what to do when nothing of it is left to send (it went out in a text given before, or the examiner
  rightly dropped all of it, `grading.md` §2.3): `--sure` without a number, refused while a text given as
  that piece is in doubt. Every filing prints what it counted (`counted`).
- **A draft without its `piece` lines after a piece went out** takes no text: it would be filed as the whole,
  over what the log holds. `turn` drafts it again.
- **From the app's copies the engine files only a whole final feedback.** Any other copy may be a piece or a
  reply: it is named with its time and its first words, and `--piece <name> --as-sent --at <time>` files it.
- **What was filed is never added again**: a piece given twice, or the pieces before inside the whole, a slip
  of typing allowed but never another number. The stamp notes where each filing ends (`filed`).
- **The points keep the numbers the steps sent to** when a dispute changes a mark between the two: the
  stamp holds them (`points`), and `next` says so until the points are out.
- **One message stays possible**: the same draft, given to `turn --sent` whole.
- **Every final message is cut** (#929): without a case, or with the case first, item by item, then the
  closing parts; for a round the learner ended, what is left of the questions' feedback and the closing
  parts, which alone are one piece and so are not cut. Here too every mark comes before the first piece,
  where the questions ahead of a case are marked and drafted one at a time (#717): the message is the
  round's only one, and it is not worth a second way to draft. If the first words come too late in such a
  round, marking item by item is what is left to gain.
