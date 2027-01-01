# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The command and file tables (references/commands.md §6, references/work_folder.md §6.1)."""


# ---------------------------------------------------------------- the command and file tables
#
# The command index (references/commands.md §6), each command's file
# (references/commands/<name>.md, issue #477, ADR 0036) and the work-folder file table
# (references/work_folder.md §6.1) are made from these rows by the repo's `maintain.py
# command-table` (with `--write`) and `file-table`, as its `key-table` prints rule 9;
# tests/test_tables.py fails when a copy differs, or when a command of the parser is missing from
# the table. The engine never reads them. The cells are Markdown, as they stand in a table.

COMMANDS = (
    (
        "`open --work W --store DIR [--version V] [--prefs J] [--utc-offset H] [--reread]`",
        "Set up the work folder for any job from `DIR`, the local copy of the store as just read: "
        "the store's layout (`DIR/data/state.json`, `DIR/data/page.json`, "
        "`DIR/data/prepared.json`, "
        "`DIR/index.html`, `DIR/data/sessions/<id>.json`), the files side by side "
        "(`DIR/state.json`, …), or the files under whatever names the read tool gave them: each "
        "document is recognised by its content (`recognised` lists those; where two files hold the "
        "same document, the one at its store path counts, then the one under its bare name, then "
        "the "
        "higher `gen`; with `V` the higher `gen` first; never the newer file). "
        "`V` is what makes it a page store (the assistant "
        "carries "
        "the publish set); without it, a folder store (`publish` writes it); `store_kind` says "
        "which. Writes "
        "`W/work.json`, with the job's date (`--today`, else the date "
        "at `--utc-offset H` or the learner's `utc_offset`, else UTC; every later command of the "
        "job "
        "reads it), and an empty manifest carrying `V`, the store version read. A `--utc-offset` "
        "that differs from the profile's is recorded in the ledger, into the publish set, without "
        "setting the prepared round aside (`utc_offset_recorded`). If `W` holds an earlier job "
        "(answers, a "
        "publish set, drafts of a next round),"
        " its files are first moved to `W/earlier/<n>/` (`earlier_set_aside`). Prints neutral "
        "status: `gen`, `next_id`, counts, `review_due`, `testing`, the block; never a topic. "
        "With the setting `claims_signing` (the owner's signing page, issue #427) also "
        "`claims_signing`: `page` (its slug) and `comment_review` (where the procedure that turns "
        "his private comments on the page into suggested edits is, issue #436; `requests.md` §1). "
        "`repositories`: the learner's private repositories this program reaches (`add`: each `repo`, and its "
        "`access`; `how`), to attach before anything needs one; absent without any. "
        "`deck_home` (a page store): `page`, or `own` for cards on a deck page of their own (`deck_own.md`). "
        "`websites` (issue #597, `state_settings.md` §1.1), only for a learner who has begun the "
        "websites' setup and closed a round: `state` `setup` (a site missing "
        "at the last check: `missing`) or `changed` (the plugin's list has entries `added` since "
        "the last check that found none missing), and `read`; absent when the learner declined "
        "it or the plugin ships no such list. The setup is offered by `close`, once. "
        "With `newer_version` the ledger is of a newer ledger format than this engine's (`say`: "
        "the line for the learner): read-only requests go on, and every command that would write "
        "the "
        "ledger (`start` and `prepare` too) stops with nothing written (`state_layout.md` §1, "
        "`store.md` §6). "
        "`--reread`: the same job on a fresh read after a refused publish (`publishing.md`): the "
        "job's own files stay and the engine applies the job's steps (every command that wrote) "
        "the "
        "fresh ledger does not hold yet (each step's token goes into the ledger it publishes, "
        "`applied_steps`) again on it, printing the new publish set as `files` and `rebased` "
        "(`steps`, "
        "`renumbered`, `say`: one line for the learner, null when the rebase changed nothing of "
        "theirs). This job's round already in the store is not recorded twice; a round another "
        "device recorded from the same ledger is kept, and this one is renumbered and applied "
        "after "
        "it; a round prepared ahead on the ledger as it was is dropped.",
    ),
    (
        "`start --work W [--store DIR [--version V]] [--prefs J] [--utc-offset H] [plan options] "
        "[--no-prepared]`",
        "Start a round. With `--store` it does what `open` does first; without, it continues the "
        "job"
        " that is open (a settings change or a late reflection earlier in the same conversation), "
        "from the ledger that job wrote. Either way it sets the job's date afresh and records "
        "`--utc-offset` as `open` does (with `--at`, the learner's date at that time; without "
        "`--store`, `--today` or an offset, the open job's date). The plan is written to "
        "`W/plan.json`. Prints the neutral "
        "status with the plan's counts (MCQs, focused, case, `estimated_minutes`, and "
        "`estimate_rounds` when the estimate is at the learner's own pace, `round_clock.md` §6.2) "
        "under `plan`, plus "
        "`helpers`, `prepare_ahead`, `speed_settings_new`, `spacing` and `spacing_new` "
        "(`spacing_policy.md` §4.3), and `websites` as `open` prints it. "
        "No topic names. With a plan it also "
        "prints what the first message needs, so that nothing else is run or read before it: "
        '`opening` (the opening line, word for word: the mix, the minutes, "(based on your last N '
        "rounds)\" once rounds are timed, the block's line, with its reason when a block starts, "
        "and "
        "the last saved session) and `started_at` (when the round's clock started, "
        "`round_clock.md` §6.2; nothing to "
        "copy). `--prefs` is the page's `cme/prefs` document (`page_state.md` §7.1); "
        "`page_settings_applied` says "
        "when it changed the mix or brought a new paragraph (which `start` writes to the ledger at "
        "once, into the publish set; `page_state.md` §7.1), `pitch` holds the learner's two "
        "paragraphs for the "
        "examiner and `labels_needed` the display labels still to derive (`state_settings.md` §1.1), "
        "and `round_mix` says "
        "when a prepared round was written for another mix than the one in force "
        "(`prepared_round.md` §8). The prepared "
        "round is read from the store copy (`prepared_round.md` §8): when it still fits, "
        "`prepared.used` is true, "
        "`present` holds the first part's text to send (`prepared.present_block` says which) and "
        "the"
        " drafted files (`prepared.ready`: `sealed_questions.md`, `sealed_case.md`, "
        "`kit_questions.md`, `kit_case.md`, `evidence_questions.md`, `evidence_case.md`) are "
        "written"
        " into the work folder, with `prepared.unchecked` naming the sealed files that came "
        "without "
        "an evidence file (start a checker for each), and the round's own claims, when it "
        "carries any, as `round_claims.json`, with its Under the hood explanation, `sealed_concept.json` "
        "(rule 17; neither is opened: they are for the save, issue #498), and "
        "`fetch_not_allowed` (`entries`: what to add, each host as it failed, or `*.name` for "
        "one under a listed tree; `say`: one line for the learner, word for word) when its "
        "checkers found sites "
        "on that list that the account does not allow (#598), not before the learner's first round is "
        "closed nor once they declined the websites' setup (#599); "
        "otherwise `prepared.why` says why not and "
        "the "
        "round is planned as usual. Plan options, for this round only: `--mcqs N`, `--focused N`, "
        "`--no-case`, `--case` (the case also on a round without it, such as Economy's every other "
        "round), `--domain CODE`, `--topic ID` "
        "(a topic or sub-topic the learner named: one item on it), `--no-new`, `--allow-repeat`, `--no-drill`.",
    ),
    (
        "`present --work W --block questions\\|case\\|bank`",
        "Print only the text the learner is to see from the sealed files in `W` (one `present` "
        "block, or the case's results bank), so it can be sent without opening the keys. For the "
        "first part of a round written now it also notes that the part went out (`round_clock.md` "
        "§6.2). A card "
        "(rule 13) is never printed: a block holding a card marker that is not a whole card is "
        "refused.",
    ),
    (
        "`answer --work W --part questions\\|case\\|final\\|notes\\|reflection [--file F \\| "
        "--text T]`",
        "Append what the learner answered for one part to `W/answers.md`, exactly as given "
        "(default:"
        " standard input). Earlier parts are never rewritten; the same text for the same part is "
        "added once (`notes`: once in a row); a second message for a part is added after the first. "
        "Prints the part names "
        "filed so far, never the text. With a part that completes its answers (`questions`; "
        "`final`;"
        " `case` for a one-step case) it also prints `depth`: the evidence depth of each of that "
        "part's items by key id (`level` 1–4, `name`, `in_a_row`; `spacing.md` §4.2), read from "
        "the key headers "
        "and the ledger, for the feedback about to be written. No `depth` with `evidence_ladder` "
        "false. It also prints `positions`: the learner's position notes in force on each item's "
        "topic, by key id (`standards_positions.md` rule 12), for the grading. With such a part it "
        "also writes "
        "the **grading form** into `W/round.json` (`round_forms.md` §2), and with `reflection` the "
        "**reflection form** "
        "into `W/reflection.json` (`reflection_form.md` §3), and prints `form` (the file, the key ids "
        "`added`, "
        "`draft`, the part to give `draft` once the form is marked, `rubric_missing` for a focused "
        "question or case whose key has no rubric block); a form never "
        "overwrites what was filled in. Beside each rubric element of that part it puts what the "
        "learner's claims bank holds against the action (`limits`, #938; `given.limits` when no bank "
        "was here to ask); nothing of a part still sealed is looked for. What its author wrote of an "
        "action is filled in, without its claims, and an optional one is marked so (#939). It also notes "
        "when it ran, as the time the learner's message arrived (`round_clock.md` §6.2): run it first when a "
        "message arrives.",
    ),
    (
        "`draft --work W --part questions\\|case\\|all [--item K]`",
        "Once the grading form is marked (every rubric element hit, partial or missed with the "
        "learner's words, an optional one hit or `not done`, every MCQ's `correct`, the `cause` of each miss "
        "and what leaving the action out would have changed; refused while one is blank: marks before text), "
        "put "
        "together the draft of a feedback message from the kits' prepared blocks "
        "(`standards_kits.md` "
        "rule 8; ADR 0009): the reveals, then per item the answer step by step as marked and its "
        "numbered points with the blocks their marks call for (ADR 0040: none for an element "
        "answered well), with `[live: …]` where only the examiner can write, a `check` line above a "
        "block whose claim the evidence file does not confirm or whose sentence was narrowed, taken "
        "out or left in doubt (ADR 0051), and a `repeat` line above one whose "
        "claims an earlier block carries; the final message also gets the "
        "kit's reading and listening notes, and a `piece` line where each of its pieces begins "
        "(`pieces`: how many; #928, #929), as it goes out as it is written (`turn --sent --piece`). "
        "Writes `W/draft_questions.md` (the questions' "
        "feedback, "
        "with a case still to come) or `W/draft.md` (the final feedback; `all`: every item, as "
        "with "
        "`case_first`). A round the learner ended before its case (`turn --label end-round`, an "
        "`end_round` "
        "stamp in `W/times.json`) gets its final draft from `questions`, `case_set_aside` printed: "
        "nothing of the "
        "case's kit or evidence file but an Under the hood note on an item answered, and, when the "
        "questions' feedback went out already, only the closing parts. An action set aside (#938) or "
        "optional (#939): "
        "the draft opens with the list of what not to advise, and a `check` line stands above each "
        "block of the same item that names it. Prints counts only: "
        "`blocks`, "
        "`live`, `checks`, `points`, `set_aside`, `optional`, `repeats`, `no_prepared_text`, `sent_as`, and "
        "`cards_unverified` (the cards of "
        "these items with no verdict in the part's "
        "evidence file: check them and write their lines, `evidence_self_check.md` and `evidence_check.md` §8, before "
        "`save`, which never releases them otherwise). Stamps when the message was drafted "
        "(`draft:questions_feedback` or `draft:feedback` in `W/times.json`, once: run again it "
        "keeps its first time; `round_clock.md` §6.2). **`--item K`** (questions, a case to "
        "follow; #717): the draft of short question K alone, `W/draft_items/K.md`, refused only "
        "while K's marks are blank, so its feedback goes out (`turn --sent --piece`) while the "
        "next is marked; the first item in the feedback's order carries the glossary line for "
        "the part's prepared text and every reveal, the last the closing line, and with it the "
        "whole `W/draft_questions.md` is written (every mark needed); the stamp is the first "
        "item's draft. Prints `item`, `first`, `last` and, with the last, `whole`.",
    ),
    (
        "`sent --work W --part questions\\|questions_feedback\\|case\\|stage2\\|feedback\\|close "
        "[--at "
        "T]`",
        "Not part of a normal round. Notes when a message went out, where the engine cannot tell "
        "(`round_clock.md` §6.2): no file was written as sent, or it was written late. Its stamp "
        "carries `by: sent` (said "
        "to be out, not only printed), which `turn` reads, whoever ran it. Refused for a feedback that "
        "is going out in pieces: `turn` times each.",
    ),
    (
        "`turn --work W [--label "
        "answer\\|notes\\|reflection\\|end-round\\|dispute\\|set-score\\|topic-stop\\|card-request "
        "\\| --sent [--piece [NAME] [--sure [N]] \\| --reply N \\| --printed] [--as-sent] "
        "\\| --prepare [--no-evidence] [--replace]] "
        "[--store DIR [--version V] [--prefs J] "
        "[--utc-offset H] [plan options] [--no-prepared] [--resume]] [--deck J] "
        "[--helper-tokens ID=N[,MS]]`",
        "One step of a round of any shape (ADR 0020; `scripts/turn.py`). Reads its **phase** from the work "
        "folder (`start`, `writing`, `asked`, `questions` (case_first: the short questions to send "
        "after "
        "Stage 1), `case` (the case out, its answer awaited), `stage2` (Stage 2 to send), `final` "
        "(the final "
        "answers awaited), `marking`, `questions_feedback` (the questions' feedback, then the "
        "case), "
        "`feedback`, `saving`, `reflection`, `closing`, `closed`, `ended` (the learner ended the "
        "round before any "
        "item could be graded: nothing is recorded); before a round, `late_reflection`, "
        "`late_closing`, "
        "`late_closed`: below), whatever started it: the older commands included, the "
        "first message counted as out once `sent` stamped it or the learner answered it. With "
        "`--store` it "
        "starts the round (`start`, with its one-off options, `start.md`; `--resume` when the learner says a round "
        "stopped before its "
        "end (usage limit, closed chat): `say` opens with one line from the store: the "
        "last round saved "
        "(in full, or without its reflection) and whether a round after it comes back with the "
        "same prepared "
        "questions or as a new round, `store.md` §6; a last round saved without its reflection: "
        "`open` only, and "
        "`say` offers that reflection in one line sent alone (phase `late_reflection`, "
        "`next.decline`: a skip is "
        "`turn` with nothing given, nothing filed, and the round starts); the reflection is filed "
        "with `--label "
        "reflection` and closed by `turn` (`late_closing`, then `late_closed`: publish), and the "
        "next `turn` "
        "starts the round as given, its first `say` line that the reflection is saved); "
        "with `--label` it files the learner's message on standard input (`--as-sent`, "
        "or with `--sent`: the app's copy, ADR 0047) under that label, "
        "refused in one line (why, and the labels the phase takes) where the phase "
        "does not take "
        "it: `answer` (to the part the phase awaits), `notes`, `reflection`; `end-round` (the "
        "learner ends the "
        "round: filed as notes, an `end_round` stamp; with short questions answered the round is "
        "graded, saved and "
        "closed on them, the case set aside (unread, or left ungraded once seen), with none "
        "nothing is recorded); `dispute` (once a grade "
        "has gone out: filed as notes, `disputes.md` to read, and the reply, sent alone and given "
        "to `--sent`, "
        "filed after it; `turn` takes no step until it is); `set-score` (a score the learner sets "
        "or a gap "
        "they close, once a grade has gone out) and `topic-stop` (the learner's **Stop** of a "
        'topic, "stop '
        'bringing it back"): filed as notes, `disputes.md` §1 or §2, done without arguing, an entry in the '
        "reflection form, which the reflection's turn reminds of; `card-request` (filed as notes; "
        "written once an item is graded, then checked as `request-card` "
        "checks it at the next `turn`, with a checker for its verdict); with `--sent` it files the "
        "text just "
        "sent (standard input): the first message and the "
        "questions after Stage 1 are filed from `present`'s text (`--printed`), the questions' "
        'feedback, given up to "The case follows.", as `W/feedback_questions.md`, Stage 2 as '
        "`W/stage2.md`, "
        "the final feedback as `W/feedback.md` (`--piece`: a part of either, added, the phase held; of the "
        "final one by name, as in `then`; no text: `--sure N` files text N in doubt as it, `--reply N` says "
        "that was a reply, `--sure` alone that nothing of it is left to send; `counted`: the pieces "
        "counted), and the time each went out noted (`sent`); with "
        "neither "
        "it takes the step the phase waits for (`present`, `draft`, `save`, `close`, each as its "
        "own command "
        "would, steps noted alike). Prints `phase`, `filed` and `next`: `read` (references whose "
        "trigger the "
        "engine knows), `open` (work files whose part is answered), `say`, `present` (exactly as "
        "printed), `bank` and `add_if_not_ordered` (Stage 2: the results bank, never a key), "
        "`send`, `attach` (files that go with the message `send` describes, never to the store: "
        "the close's Anki file), `mark` (the form and what to fill), `write`, `verify`, `fix` (a "
        "gap in the "
        "form, a refused draft, a save's warnings), `helpers` (role, model, brief, `id`, `after` for one "
        "that waits on another), `publish` (`files`, "
        "`store`, `run` for a folder), `bank` (the save's and the close's, for a claims bank in a "
        "repository: the line that merges what the round adds, after the publish), "
        "`result` (the step's own output, once its part is answered), "
        "`keep`, `end` (the turn's last line), `then` (`turn`, `turn --sent`, `wait` with "
        "`expect`: the "
        "labels the next message may carry, `done`). Before a part's answers are filed, nothing in "
        "`next` "
        "carries that part's content beyond the text presented; before the case's last answer "
        "nothing names "
        "its sealed file, kit or evidence file but a helper's brief. **`--prepare`** (#143): "
        "the next "
        "round prepared ahead, one step per call, as `preparing.md` §2 says; after a close (once "
        "`turn --sent` "
        "filed it: its `then` is `turn --prepare` while `prepare_ahead` is on) in the round's work "
        "folder, or "
        "with `--store` (and `--version`, `--prefs`) in a job of its own, which runs `open` first "
        "and plans with "
        "`prepare --if-needed --allow-unreflected` (prepare only, `prepare_only.md`; `say` then "
        "holds its one-line "
        "reply). Reads the preparation's phase from `W/next/` and the publish set: `prepare` "
        "(nothing planned "
        "from the ledger as it stands: runs `prepare`, clearing drafts of an older plan first; in "
        "a "
        "prepare-only job `--if-needed`, except with `--replace`, which plans a new round over the "
        "one "
        "prepared, #390), "
        "`prepare_writing` (when the learner's library is a repository, first its fetch "
        "(`fetch`: its topic cards and confirmed rows into `next/`; given once more if not run, "
        "#761), and the next call notes in `next/library_reach.txt` whether it answered, for a "
        "prepare-only `say`, #497; then the author, Parts `all`; with "
        "helpers, short questions and a case not "
        "first, Parts "
        "`questions+kit`, then Parts `case` while the questions' checker runs, #387; with "
        "`claims_first` on, first `claims`: its fetch to run (`fetch`), then `claims --fetched` "
        "(a bank file it refuses removed, unnamed: the items go on without its claims), so that "
        "`next/claims_plan.json` is there before the author starts, #401; that call's "
        "`result.bank_claims`: claims `offered`, `usable` by `key`, `teach`, `card`, `bank` when it gave none, #523), "
        "`prepare_checking` (a checker per sealed file without its "
        "evidence file and a tag checker per list, waited for; the review sweep's in the "
        "background; "
        "with `claims_first` on, no split and no checker per part: one checker for the round "
        "(`round_check.md`, #452) running, for each written part, the three checks (#404) "
        "in order: the blind solve (`solver.md`) on `next/stems_<part>.md` only, the claims "
        "(`claims_check.md`) on `next/claims_to_check_<part>.jsonl` (the part's new claims and the "
        "bank's claims `claims_plan.json` marks `reread` for its items, issue #422; none when it "
        "is "
        "empty), all parts' pages in one batch, then the item check (`item_check.md`), and the "
        "round's tag list last, those lists written by the engine first; a check's file not whole "
        "at finishing starts the checker again for what is missing), "
        "`prepare_finishing` (runs `finish-prepare`, with `--no-evidence` when an evidence file is "
        "missing and no "
        "checker runs, `--no-evidence` given or helpers off; its error back to the author, Parts "
        "`headers` with "
        "the problems in the brief, or to the checker of the evidence file it names), "
        "`prepare_revising` (sent "
        "back once: the checkers in `recheck`, then the author, Parts `revise`; then "
        "`finish-prepare --revised`; "
        "with `claims_first` on and helpers, the author mends the items that came back "
        "(`next/send_back.md`), and what then is not as it was checked is checked again: items "
        "(`next/items_to_check_<part>.md`), claims, stems (ADR 0052); never a second send-back), "
        "`prepare_sweep` (stashed: the review sweep's results filed with `tag-checks --results`) "
        "and "
        "`prepared`. Prints `phase` and `next` (`helpers`, `read`, `fix`, `fetch` (`run`: the "
        "shell "
        "line that brings in the claims bank's files, the whole bank (#801), or the library's two small "
        "files, `files`: "
        "how many, `signed`: with "
        "`claims_signing`, "
        "where to save the signing page's signatures and private passages, as `claims` prints it), "
        "`publish`, `say`, `send`, `result`: "
        "counts and file names only (never `submit`: a round's claims are posted at its save, "
        "#498), `then`: "
        "`turn --prepare`, with `--deck '<json>'` while a round that rewrites "
        "cards for a page's deck is not stashed, or `done`). Run again once all is done, it prints "
        "the publish "
        "set as it stands. `--helper-tokens ID=N`: a finished helper's id (`helpers`) and tokens (`state_usage.md`).",
    ),
    (
        "`request-card --work W`",
        'A card the learner asks for in a round ("make a card for …", `requests.md` §4): checks '
        "`W/requested_cards.md` as the lint checks a kit's cards (`standards_cards.md` rule 13), "
        "and that each names an item already graded (or `round`, with the topic of one among its "
        "tags; no tag the topic of an item not graded yet), and counts the verdicts in "
        "`W/evidence_requests.md` (`evidence_check.md` §8). Writes "
        "nothing. Prints `ok`, `cards`, `problems` (file, item id and card number only), "
        "`verdicts` "
        "(`verified`, `dropped`, `waiting`), `check` (the checker's list and output file), "
        "`released_at` (`save`, or `close` once the round is saved) and `deck` (a page store). A "
        "verified one is released with the round's cards and its tags; a fact already among the "
        "round's cards is released once. A fact key the learner already has a card for "
        "(`card_facts`, or a "
        "card to rewrite, the plan's `cards_rewrite`) is refused unless the card is marked "
        "`update: yes`, as "
        "in a kit (#105). With flashcards off it stops: no card is written or released.",
    ),
    (
        "`save --work W [--deck J]`",
        "First save after the final feedback: the round is recorded in the ledger from the grading "
        "form as filled in (`W/round.json`, `round_forms.md` §2; a blank score stops it, nothing "
        "recorded), the session "
        "document is written (part A assembled in the order of the round from the sealed `present` "
        "blocks, Stage 2 as sent, the answers, the questions' feedback and the final feedback; the "
        "Under the hood explanation the prepared round brought, once its item was played: "
        "`under_the_hood`, rule 17), with"
        " the page file (`page_state.md` §7) and an emptied `data/prepared.json`. Everything is "
        "found by its fixed "
        "name (`work_folder.md` §6.1); the page settings given at the start are applied so the mix "
        "is kept in the "
        "ledger. Prints per-topic next due, warnings, `errata_to_log`, and `files`. If the "
        "learner's"
        " `index.html` is older than the skill's template, the new one joins the publish set "
        "(`page_upgraded`). Run again in the same job, it undoes the round and records it again "
        "(`reflection_form.md` §3.1), so it gives the same result (a settings change made earlier in "
        "the same job is "
        "kept). Records the time measured so far (`minutes`, `timing`; `round_clock.md` §6.2) and, "
        "when a draft was "
        "made, which of its prepared blocks reached the feedback as sent as prepared, changed or "
        "not "
        "at all (`prepared_feedback`: in the session document only, `session_log.md` §2; counts in "
        "the "
        "output), and the words of each part of the feedback as sent with those an earlier part "
        "of the same message said (`feedback_words`, there too; ADR 0040), and there too "
        "`prepared_words`, `settled_by` and, claims first, `settled_web` (counts; #718, #551, #914). "
        "The cards of the items graded leave the kits for the session document (`cards`, "
        "`standards_cards.md` rule 13; `round_forms.md` §2) only when the checker verified them (a "
        "`verified` line in "
        "the part's evidence file, `evidence_check.md` §8; its source and date go on the card); a "
        "card "
        "dropped by the check, or without a verdict, is never released, nor one that tells the learner to do "
        "what was set aside while marking (#938; `set_aside`, each named in a warning; "
        "its topic keeps its gap), and a card of an item "
        "never "
        "reached (a stop) stays sealed. Prints counts only: `cards` (`released`, `sealed`, "
        "`dropped`, "
        "`unchecked`; `repeated`, `updated` when any; `requested`: the learner's requested cards "
        "among those "
        "released, when there were any; `deck`: a page store, whose close sends them to the "
        "flashcard deck; `waiting` and `signed` when any, below). A card whose verdict is "
        "`waiting` (held back only for a physician's signature on a claim it rests on, issue #711, "
        "ADR 0033) is not released: it goes, whole, into the ledger's `cards_waiting` "
        "(`state_layout.md` §1; run again, the round's own entries are written anew); a waiting "
        "card that a preparation since found signed is released with this round's cards (its "
        "`session` this round, beyond the round's budget; `signed`: how many), unless the learner "
        "has its fact key already, and with flashcards off it keeps waiting. A "
        "card that lacks only the signature of a figure two helpers have read alike is released "
        "(#840; with `signed_only` it waits, with `unsigned_cards` it is marked UNSIGNED, "
        "`unsigned`: how many; `deck.md` §7). In a round not checked claims first a card on a figure "
        "waits for the next round's checker (`second_reading`; `read_twice`: released so, #773). "
        "A card whose fact "
        "key the learner already has (ledger `card_facts`, "
        "`state_layout.md` §1) is "
        "released only when marked `update: yes`, and a second card on a fact key already released "
        "in the "
        "round is left out (the first kept; counted in `repeated`); `save` keeps the fact keys it "
        "released in `card_facts` "
        "(run again, it takes its round out first), which the plan gives the author. A rewrite of "
        "a "
        "suspended card (`<!-- card: rewrite -->`, the plan's `cards_rewrite`, `deck.md` §5) is "
        "such an "
        "update, released whatever was graded. A page store "
        "keeps the round as owed to the deck (ledger `deck.owed`, `state_layout.md` §1) until a "
        "close sends it; `deck_owed` "
        "names earlier rounds still owed (a close that never ran), whose session files the close "
        "needs in "
        "the store copy (`deck.md`). Each released card citing a guideline (`guideline`, rule 13) "
        "goes into "
        "the ledger's index `cards.cites` (`state_layout.md` §1, issue #108); a card released as "
        "an update (a rewrite too) "
        "ends its suspension for a changed source (its `deck.rewrite` entry). `deck_suspend`: a "
        "page store with a deck, how many suspensions (or their ends), and answers to the "
        "learner's card "
        "suggestions, the deck has not been sent yet; the close then has a deck step even without "
        "cards. "
        "With `--deck J` (as for `close`; a page store) `save` sends them itself, and without it too "
        "when they live on the page: it writes the deck's files and reads its summary back as the "
        "close does, and prints `deck` (as `close`); the round is then not owed, so its cards reach the deck "
        "even if the "
        "reflection never comes. With `claims_first` on and a prepared round that "
        "carried claims or readings of its own (`W/round_claims.json`, which `start` wrote with "
        "the round, #498), what the round adds to the learner's claims bank (ADR 0044) is "
        "`data/claims/<id>.out.json` in the publish set, also as `W/claims_submission.json`, and is "
        "listed in the ledger's `claims_out` until it is merged. It holds the lines of the "
        "parts in the round as recorded and of no other round or preparation (a case set aside "
        "keeps its own; never read from the store, the publish set or `W/next`), dated by "
        "the first save, so a save run again writes the same document. For a bank in a repository "
        "`bank` is printed (`run`, `how`, and `read` for documents of earlier sessions): the line that "
        "merges them once the files are published.",
    ),
    (
        "`close --work W [--reflection J] [--session ID] [--deck J]`",
        "Second save: the reflection is applied and part B goes into the session document, with "
        "the "
        "page file. It continues from the current ledger: the one `save` wrote in this job, or, "
        "for "
        "a reflection given at a later session, the ledger as read; the session document then "
        "comes "
        "from the store copy (`data/sessions/<id>.json`), and the command stops if it was not "
        "read. "
        "The reflection JSON is `W/reflection.json` (the reflection form as filled in, "
        "`reflection_form.md` §3) unless "
        "given inline. Can be run again after a "
        "correction to `B.md` or to the reflection (`reflection_form.md` §3.1), until `override` "
        "changes the round. "
        "With `claims_first` on it adds to the learner's claims bank, as `save` does (#713, #719): the "
        "examiner's live findings of `W/live_findings.json` (only "
        "those read on a page; one on a bank claim of the round as its reading, the rest as "
        "`exm-` candidates) and the claims of `grade_changes` settled `learner_right` or "
        "`both_defensible` with the claim at `fault` as `disputed`, one of the round's own by its id in the bank (at a "
        "later session from the session document's `claims_held`, the disputes alone, and a warning when one "
        "reaches no bank); with the `demand` at fault the claim stands, and a link to what limits it "
        "(`limited_by`) goes "
        "to the bank in a document of its own (#942; a warning when none can be made; `for_bank` `links`, "
        "and `links_undone` for those that a close run again with the dispute corrected takes back). It "
        "stops when a dispute "
        "that was won has no `fault`. Prints "
        "`for_bank` (counts, `left_out` by why) and, for a "
        "repository, `bank`. `cards_not_held` (`count`, `line`): waiting cards on a claim the bank lacks, said once. "
        "`cards_lost` (`count`, `line`): this round's cards on a claim a dispute put in doubt, or asked "
        "too much of, left out of "
        "the Anki file and set aside in the deck. "
        "Completes the round's measured time (the reading of the final feedback, up to the "
        "reflection) and prints `time_hint` once five rounds are timed (`round_clock.md` §6.2): "
        "one line of the "
        "closing message. Prints `websites_offer` (`line`) once, at the learner's first close, or the "
        "next one of a learner with rounds behind them, never beside `bank_moved` (then the close after): the "
        "setup of the websites (#599), unless they "
        "began or declined it; the ledger's `websites_told` (`on`, `session`, `offered`) notes the close, and the "
        "same close run again prints it again. Files the round's `usage`, the engine's counts so far "
        "(`state_usage.md` §1.3). The first close after the fact-gap pass (#205, `backfill --gaps`) prints "
        "`fact_gaps_closed` (`gaps`: `id`, `topic`, `label`, `gap` of each gap it closed; `say`), "
        "and "
        "never again (the same close run again prints it again); while that pass may run and has "
        "gaps "
        "to take it prints `fact_gap_pass` (how many). When the session document holds released "
        "cards, writes them as an "
        "Anki-importable file, `W/anki/clinical-cme-cards-<id>.txt`, and prints `cards` (`count`, "
        "`from_gap`, `anki`: "
        "its path; `deliver`: the delivery step, `attach` (the file), `to` (the close message), "
        "`deck` (a "
        "page store's deck comes first, the file attached as well) and `step` in words: the work "
        "folder is "
        "not the learner's, so the file reaches them only attached). A page store also sends them "
        "to the "
        'flashcard deck (`deck.md`): `--deck J` is `{"summary": <the page\'s `deck/summary` '
        "document as read, or null>}`; the files (`cards/index.json`, `cards/<id>.json`) go into the "
        "publish set. With the cards on a deck page of its own (`deck.home` `own`, `deck_own.md`) `J` "
        "also has its `url`, and the files go to `W/deck/` with that page (unless the summary's "
        "`version` is DECK_VERSION or newer). It keeps the rounds sent and the due snapshot "
        "in the ledger (`deck`, `state_layout.md` §1) for the page file (`page_state.md` §7), and "
        "prints `deck` (`home`, `cards`, `due`, `as_of`; `own`: `title`, `url`, and `files` to "
        "publish to that page). Run again, "
        "it "
        "lists the round once and writes the same files. It also sends the cards of earlier rounds "
        "still "
        "owed (`deck_owed` of `save`) whose session file this job has (publish set or store copy; "
        "then "
        "`deck.rounds` lists every round sent); one not read stays owed and is named in "
        "`deck.owed`. "
        "Without cards to send, `--deck` updates the snapshot only. With the summary it also feeds "
        "the "
        "reviews back (`deck.md` §5): a struggling card (STRUGGLING_LAPSES lapses) opens a "
        "candidate gap "
        "on its topic (and, with `config.spacing.card_pullback_days`, brings its due date forward, "
        "`spacing_policy.md` §4.3), suspended cards go on the list the next plan gives as "
        "`cards_rewrite`, and the page "
        "file gets the struggling count and recall by topic; prints counts only "
        "(`deck.struggling`, "
        "`deck.gaps_opened`, `deck.topics_pulled`, `deck.to_rewrite`, `deck.flagged_new`: cards "
        "flagged wrong since the last close that read the summary). A folder store gets the Anki "
        "file alone. "
        "A requested card (`request-card`) asked for, or verified, after `save` joins the round's "
        "cards here "
        "(`cards.requested`, `cards.requested_now`: added by this close), and its fact key the "
        "ledger's "
        "`card_facts`. "
        "When the cards suspended for a changed source (ledger `deck.rewrite`, reason "
        "`source_changed`, issue #108) differ from "
        "the list last sent (`deck.suspended`), or whenever it writes files and some are "
        "suspended, it writes "
        "`cards/suspended.json` (`{schema, cards: [{id, fact, session, reason}]}`), which "
        "the deck "
        "page applies, and prints `deck.suspended` (how many). In testing mode with flashcards on "
        "it prints "
        "`testing_cards` (`released`, `flagged_since_last`, `ask`: the close message asks the "
        "cards question; "
        "`requests.md` §2), and when the round gave episodes `testing_listening` (`episodes`: "
        "each `focus`, `show`, `title`, `doubt`; the close message asks a verdict on each; #751). "
        "When the learner keeps a library (`profile.library`), the papers this "
        "round's evidence files name on a `Paper:` line (a claim settled on the web from a trial, "
        "meta-analysis or review; `evidence_check.md` §4; issue #277) go into `W/suggested.jsonl` "
        "(the library's list, brought in before the close, or begun here), and it prints `papers` "
        "(`noted`, `records`, `changed`, `file`, `shown`: each paper named, with `ref`, "
        "`criterion`, "
        "`link` and `save_as`; `line`: the close's one line, or null): a paper is named once (the "
        "same close "
        "run again names it again), when it meets a criterion (a trial or meta-analysis in a "
        "leading "
        "journal on a blueprint topic, it "
        "contradicts a library row, it settled claims in PAPER_ROUNDS_MIN rounds), at most "
        "PAPERS_PER_MONTH a calendar month; with `changed`, the file goes back beside the "
        "library's "
        "index (`evidence_library.md`, Papers worth adding). It takes the job's network lines "
        "(`network`) and prints `network` (`line`, `sites`) when a suggestion is due. With cards "
        "still waiting for a signature (ledger `cards_waiting`, issue #711) it prints "
        "`cards_waiting` (`count`, `new`: this round's, `sign`: `page` and `link` of the owner's "
        "signing page, else `bank`, and `line`, the close's one line); with cards that no signature "
        "releases, as their own text does not say what their claims do, `cards_wording` (`count`, "
        "`again`: those a preparation is still to have worded anew, `line`); with cards in the deck "
        "marked UNSIGNED (issue #756) `cards_unsigned` (`count`, `new`, `line`). A learner who signs on "
        "their own page gets one line for all of it, `to_sign` (`in_use`: doses, thresholds and other "
        "figures in use that nobody has signed, `waiting`: cards, `line`). `signing_setup`: the page is "
        "still to be set up for it (`signing_setup.md`).",
    ),
    (
        "`override --work W [--scores J] [--close-gaps J] [--stops J] [--session ID]`",
        "After the close: a score the learner sets themselves, a gap closed at the learner's "
        "request"
        " and a stop with its position note (the entries of `learner_scores`, "
        "`learner_closed_gaps` "
        "and `learner_stops`, `reflection_form.md` §3). Writes the ledger, the session document "
        "(`learner_changes`, a "
        '"Set by the learner" addendum) and the page file into the publish set. Refused while the '
        "round is unreflected (use the reflection JSON) and, for scores, for a round from before "
        "the"
        " last review.",
    ),
    (
        "`addendum --work W --md ADD.md [--session ID]`",
        "Append later discussion to a session document (default: the last session; the document "
        "comes from the publish set or the store copy).",
    ),
    (
        "`prepare --work W [--if-needed] [--allow-unreflected]`",
        "Plan the next round (as of tomorrow) from the current ledger, into `W/next/plan.json`. "
        "With an Under the hood explanation in the round (rule 17) the plan's `concepts` holds `recent`, "
        "what was explained less than four calendar months ago, counted from the day it was given, and "
        "`hints`, open gaps and repeated errors; `W/next/concepts_past.jsonl` holds every one so far, from "
        "`data/concepts.json` and the page file's library (#931). "
        'Prints counts only, or `"prepare": false` with the reason (setting off, reflection pending,'
        " or — with `--if-needed` — a usable round is already prepared in the store). `--allow-"
        "unreflected` plans although the last session has no reflection yet (the scheduled task "
        "uses"
        " it). A paragraph the learner wrote on the page (in the `--prefs` given to `open`) is "
        "written to the ledger first, into the publish set, and reported as "
        "`page_settings_applied` "
        "with the `files` (`page_state.md` §7.1); a round prepared for the old words does not "
        "count as usable. With "
        "guideline tags in the blueprint (issue #90, ADR 0011) it reads the check records, per tag "
        "the "
        "newer of the learner's (`data/guidelines.json`) and the shipped central record for their "
        "region (`templates/guideline_checks.json`, issue #91, ADR 0013), puts the guideline that "
        "superseded a tag in its place in the plan's decision points (`subtopic.guidelines` says "
        "what "
        "the record holds) and lists the tags to check now, in lists of at most 40, one checker "
        "each: "
        "with the round (`W/next/tag_checks_<n>.md` → `tag_results_<n>.md`), the tags of the "
        "items' "
        "decision points not checked within 90 days and the rolling sweep (ceil(N/12) of the swept "
        "tags "
        "not checked within 90 days, never-checked first, then the oldest); when a progress review "
        "falls "
        "due within the gap between rounds (at least 7 days), the items' tags with the round and "
        "every "
        "other swept tag not checked within 30 days apart (`W/next/review_checks_<n>.md` → "
        "`review_results_<n>.md`), filed with `tag-checks --results` after the round is stashed. "
        "The "
        "swept tags (`config.guideline_sweeps`): `custom`, the default, those the central records "
        "do "
        "not cover; `all`; `off`, none. Prints `tag_checks` (`count`, `kind`: rolling or review, "
        "`checkers` and `review_checkers`: `list` and `results` paths, `review_count`, `sweeps`, "
        "`central`: the set read; `skipped` when the store holds records this job did not read: "
        "the "
        "central records then still overlay the plan). The plan's `cards_rewrite` (the cards to "
        "write "
        "again, at most 6; `deck.md` §5, §6) also takes, first, the cards set aside for a changed "
        "source "
        "(issue #108: those the ledger holds suspended, and those the records read now say rest on "
        "a "
        "guideline that moved on; the oldest round first, each with the tag cited and the one "
        "cited "
        "`now`, what the record says, topic and tags); `cards_rewrite` is printed (`count`, "
        "`waiting`: "
        "those left for a later round). A plan `start` makes takes the ledger's, without reading "
        "the records.",
    ),
    (
        "`finish-prepare --work W [--revised] [--no-evidence] [--deck J]`",
        "After the checkers: finish preparing the round planned in `W/next/plan.json` and drafted "
        "in"
        " `W/next`. With `--deck` (as for `close`; a page store whose plan has `cards_rewrite`, "
        "not "
        "with `--no-evidence`) the rewrites the checker verified go to the deck when the round is "
        "stashed, as `save` would release them (fact keys under round `<next id>-rw`, what each "
        "cites, `deck.rewrite_sent`, the suggestions handed and their answers), in the deck's "
        "files "
        "(`cards/<next id>-rw.json`, then `-rw2`; "
        "`cards/suggestions.json`); the stashed plan has "
        "`cards_rewrite_sent` instead of `cards_rewrite` and its kits keep neither the rewrites "
        "nor "
        "the declined suggestions, so the round's save sends nothing again; prints `deck` "
        "(`files`, "
        "`rewrites`, `replies`, `not_sent`). First lints it against the rulebook "
        "(`standards_lint.md`). **Blocking**: "
        "the key headers of the sealed files against the plan, as `keys --plan` checks them, and "
        "the"
        " kits and their sections (rule 8); a problem is an error (exit 2, nothing stashed) that "
        "lists every one by file, key, field or section, whatever the evidence says and also with "
        "`--no-evidence` or `--revised`. **Judgement calls** (an abbreviation not "
        "defined, "
        "rule 5; time anchors mixed, rule 6; a card whose key nests with one of the "
        "plan's `card_facts`, rule 13): counted in `lint` (`abbreviations`, `time_anchors`, "
        "`known_facts` when any, `where` by file, `details`: the path of `W/next/lint.md`, where "
        "the "
        "findings are for the author, never printed); one that his last `keys` showed on the same "
        "text is accepted, a warning (#924). "
        "Then reads the last two lines of "
        "each evidence file (`Checked: <date>, <n> claims, <n> not verified` and `Keys "
        "contradicted:"
        " <n>`, `evidence_check.md` §4) for every sealed part the round has, and prints counts and "
        "file names only: `evidence` (keys contradicted per file), `contradicted` (the total), "
        '`not_verified` (per file: `claims`, `not_verified`, and `untried`, the "not verified" '
        "blocks without a `Tried:` line; `not_verified` is the larger of the line's number and the "
        "blocks so marked), `not_verified_total`, `claims_total`, `steps` (per file, its claims "
        "by the step of the ladder that settled each, from their `Settled by:` lines: `confirmed "
        "row`, `agreed reading` (counted apart, #370), `card`, `row`, `passage`, `web`, "
        "`not settled`, and `unrecorded` for a block without one; #273) and `steps_total`, "
        "`fetch_refused` and `fetch_not_allowed` when any (`count`, `hosts`: the routes tried "
        "that say `refused: <host>`, #555, or `not allowed: <host>`, #598; kept for the testing "
        "note, #573, and `start`), "
        "`recheck` (the evidence files that go back to their checker: more than a third of the "
        "file's claims not verified, or any `untried`; also a part whose cards are not "
        "settled, see `cards`), `revise` and `stashed`. With "
        "cards in a part's kit (rule 13), `cards` per evidence file: `cards`, `verified`, "
        "`dropped`, "
        "`missing` (no verdict line, `evidence_check.md` §8), `out_of_form`, `untried` (dropped "
        "without "
        "a `tried:` part) and `unreached` (dropped for any reason but a contradiction); any of the "
        "first three, or more than a third `unreached`, sends that file back to its checker once; "
        "a "
        "card not verified then is never released (a warning, counts only). Nothing contradicted, "
        "no judgement call and no file to "
        "recheck → the round is packed and joins the publish set as `data/prepared.json` "
        "(`prepared_round.md` §8)."
        ' Otherwise → `"stashed": false` and a `next` line: the checker retries the '
        'files in `recheck` once, then the author revises once (`"revise": true` when a key is '
        "contradicted or the lint made a judgement call; after a retry it also carries what was "
        "confirmed into the kits), and the command is run again with `--revised`, which stashes; "
        'what is still found is under `warnings` ("accepted after one revision: …", '
        '"accepted after one retry: … n of m claims not verified"). An evidence file that is '
        "missing, empty or without either count line in that form (also one that counts no claims, "
        "or more not verified than claims) is an error (exit 2), never a "
        "zero. `--no-evidence` is for a session that runs no checker: the round is stashed without "
        "evidence files, so the sources are checked at the session; the lint runs all the same. "
        "The "
        "first part's sealed file must be there; a missing case is a warning (it is then written "
        "at "
        "the next session). With tag lists from `prepare` for the round, it reads their checkers' "
        "`Tag:` "
        "lines (`W/next/tag_results_<n>.md`, `tag_check.md`) and prints `tag_checks` (counts by "
        "status, as filed: a `current` on no page read counts as `uncertain`; `not_read`: those "
        "tags, #639; `items_changed`: tags of the items found changed or superseded, which sends the "
        "author "
        "back once, `revise`); when the round is stashed it files them as `tag-checks --results` "
        "does. "
        "Missing results hold nothing up: those tags come due again. The review sweep is not read "
        "here. "
        "With the plan's `claims_first` (#404), the evidence files are written here from the "
        "three checks' files (`next/claims_verdicts_<part>.jsonl`, `item_check_<part>.jsonl`, "
        "`solver_<part>.jsonl`; one not whole is an error, exit 2, nothing stashed; with "
        "`--revised`, "
        "the re-check's, with what stands of the first pass, "
        "and a re-check not begun is such an error too): a block per claim, a block per finding, "
        "the "
        "cards' verdicts from their claims (or `waiting`, #711), the end lines; it prints "
        "`checks` (`claims` by status, "
        "`bank`: the bank's claims not read again, `bank_claims`: the bank's claims `cited`, "
        "`reread`, `confirmed`, `disputed`, `unreachable` and `extra` "
        "(read again as due, #422), `offered` and `usable` (`key`, `teach`, `card`; issue "
        "#523), `findings` by kind, `keys_not_signed`, `narrowed`, `cut`, `made_optional`: actions that did "
        "not stand, #939, #940); a teaching sentence "
        "beyond its claims, or on a changed or overstated claim, is narrowed as the checker wrote "
        "it (`narrowed`) or taken out (`cut`), each only where that is shown to be safe, or left "
        "in, at either check, and the examiner told; a fault "
        "that bears on an answer or a dose (`mending.py`, ADR 0051) sends the author back once "
        "(`revise`; the items only in `next/send_back.md`), never a checker (`recheck` empty); with "
        "`--revised` the round is kept, and "
        "every other finding is shown to the examiner in the draft, never a stop (warnings, counts only). "
        "`under_the_hood` (rule 17): whether the round has its explanation, a part of its own "
        "that is in no other count. "
        "When the round is stashed (#405), the round's own "
        "claims (`origin` `round`) that the claims checker confirmed as it read them are written "
        "out, "
        "standing `checked`, on the job's date, ids `rnd-<16 hex>` from their point, statement and "
        "url, "
        "the author's own fields left out, `round` the round's HMAC name (below), into "
        "`data/claims/<round id>.jsonl` (`store.md` §1). A claim with another verdict or "
        "none, "
        "changed after it was read, a bank or library claim, or one the bank's entry check refuses "
        "is not "
        "in it. The round prepared again under the same id (`--replace`, or set aside and "
        "prepared anew; #522): the earlier preparation's claims are kept, a claim of the "
        "same id written anew; they come packed in the store's `data/prepared.json` (`prepared_round.md` §8), so "
        "no step reads `data/claims/`. "
        "Prints `claims_out` "
        "(`written`, `not_confirmed`, `out_of_form`, `kept`, `file`: null when none was written). "
        "Beside it (#422, ADR 0033), every bank claim the claims checker read in this round "
        "becomes a reading in the bank's format, in `data/claims/<round id>.readings.jsonl`: "
        "`agree` "
        "for confirmed, `disagree` with what the checker read for changed or overstated, none for "
        "unreachable; the round is named by the HMAC/SHA-256 of its id under the learner's "
        "`claims_secret` (ledger, `state_layout.md` §1; made at the first such preparation and "
        "kept from then on, a "
        "content-neutral write), never by its id; a reading the entry check refuses is left out; "
        "an earlier preparation's readings are kept likewise, a reading of the same claim written "
        "anew (one reading of a claim a round). `claims_out.readings` "
        "(`written`, `agree`, `disagree`, `unreachable`, `out_of_form`, `kept`, `file`). "
        "Nothing is submitted here (#498): this preparation's own claims and readings, by "
        "part, none kept from an earlier one, are packed inside the prepared round, and the "
        "round's `save` takes them from there. "
        "With released cards citing a guideline (ledger `cards.cites`, #108), it then "
        "suspends every "
        "one whose guideline the records (the ones filed, or the store's, with the central "
        "ones) say is superseded, or changed after the card was checked, and lifts a suspension "
        "whose "
        "finding was withdrawn (`deck.rewrite`, reason `source_changed`; content-neutral); prints "
        "`cards_suspended` (`suspended`, `new`, `lifted`) when any is. Claims first: files "
        "`next/cards_signed.json` (`cards_signed`, `cards_settled`); `cards_read.jsonl` (#773).",
    ),
    (
        "`backfill --work W [--gaps] [--read] [--lint]`",
        "Cards from past rounds, once per learner (#110, `backfill.md`). Selects the past items to "
        "write "
        "cards for from the ledger alone (never the prepared round or a plan): the items on an "
        "open gap "
        "(its topic, and its sub-topic where both name one, in rounds from the day it opened) and "
        "those of a "
        "**recurring decision** (one sub-topic, or one topic where the items name none, tested in "
        "3 rounds "
        "or more), the 2 most recent per gap or decision, at most 20 items; not a basis question, "
        "an item "
        "of a round that released cards, or of a topic stopped or no longer in the blueprint. An "
        "item counts "
        "only when its round's session document holds its stem and its key (the part as presented "
        "and the "
        "feedback as sent, neither empty nor a summary); one without them is skipped. First it "
        "prints "
        "`ready` false and `read`, the session documents to read into the store copy; with "
        "`--read` "
        "(a document the store does not hold is skipped) it writes `W/backfill/plan.json` (for the "
        "author: "
        "the items, `card_caps`, `max_cards`: 40, Economy 20, `card_facts`) and the rounds' "
        "transcripts "
        "(`W/backfill/sources/`), and prints counts only (`items`, `rounds`, `skipped`). "
        "`backfill` false "
        "with `why`: `flashcards_off`, `done` (made already: it adds nothing) or "
        "`nothing_eligible`. "
        "Writes nothing to the store. `--lint`: the author's check of `kit_backfill.md` (rule 13, "
        "as a "
        "round's cards: form, the item's topic among the tags, the caps, a fact key new to the "
        "learner "
        "and once in the kit, no `update`); names card numbers and item ids only; exit code 1 on a "
        "problem. "
        "`--gaps`: the **fact-gap pass** instead (#205, once per ledger, with flashcards on and "
        "`config.spacing.fact_misses_to_cards` true; `why` also `fact_misses_off`): the open gaps "
        "that are "
        "fact-only by their coding (source `graded` alone; every item behind the gap, on its topic "
        "from "
        "the day it opened to the day it was last written, coded, no basis question, every error "
        "knowledge "
        "`missing`, `numeric` or `outdated`, the main decision right or wrong (#228); an uncoded "
        "or mixed gap stays "
        "open), the items with a miss as plan items (`gap_id`; one whose round released a card "
        "from the "
        "gap is carried already), the gaps as `gaps`; prints `gaps`, `items` and `author` (false: "
        "no card to "
        "write, run `finish-backfill` at once). When none can be carried (no session document or "
        "key) it "
        "keeps `fact_gap_pass` all the same, a ledger write to publish.",
    ),
    (
        "`finish-backfill --work W [--revised] [--deck J]`",
        "After the author and the checker: counts the verdicts of `evidence_backfill.md` "
        "(`evidence_check.md` "
        "§8) and, when a card has none in form or too many were dropped unreached, prints "
        "`recheck` and "
        "releases nothing (the checker once more, then `--revised`). Otherwise releases the cards "
        "the checker "
        "verified, under the caps of the usage mode in force and the fact-key rules of a round (a "
        "card "
        "malformed, over a cap or on a fact the learner has is left out, with a warning; of two "
        "cards on one "
        "fact key the first is kept): their fact keys join `card_facts` (round `backfill`), the "
        "ledger keeps "
        "`card_backfill` (never run again; another job applied again on it is refused), the Anki "
        "file "
        "`W/anki/clinical-cme-cards-backfill.txt` is written, and a page store's deck gets them as "
        "`cards/backfill.json` (`--deck` as for `close`; `deck.files` to publish), each marked "
        "`backfill` so "
        "the deck queues them behind the rounds' new cards; no gap mark. The prepared round is "
        "kept. Run "
        "again in the same job, it gives the same result. Prints counts only (`cards`: `released`, "
        "`dropped`, `unchecked`, `repeated`, `left_out`). On a plan of `backfill --gaps`: the "
        "cards are "
        "listed under the round `backfill-gaps` (its Anki file and deck file), each carries the "
        "gap it "
        "takes over (`from_gap`, `gap`: queued first); a gap still open as the plan saw it, and "
        "every one of "
        "whose plan items has a card released, is closed (`resolved`, `closed_by` `cards`, "
        "`reason` "
        "`carried by cards`); the ledger keeps `fact_gap_pass` (the gaps closed, for the next "
        "`close`); "
        "prints `gaps_closed`, a count.",
    ),
    (
        "`tag-checks --work W [--list DIR [--due review\\|rolling]] [--results F …] [--sweep N]`",
        "The guideline tags' check records (`data/guidelines.json`, issue #90, read with the "
        "shipped "
        "central records, issue #91). Alone: what they say of the blueprint's tags (`tags`, "
        "`never_checked`, `checked_within_30_days`, `not_checked_90_days`, `review_sweep_due` (of "
        "the "
        "swept tags), `sweeps`, `swept`, `central` (`set`, `covered`, `updated`), `by_status`, the "
        "`superseded`, `changed` and `uncertain` tags by name, `sweep`, `rolling_quota`, and "
        "`teaching_to_recheck`: per tag found "
        "changed or superseded, the rounds held before that finding on a sub-topic citing it, with "
        "their "
        "teaching points not checked since, for the review's guideline-change check); writes "
        "nothing. "
        "`--list DIR`: the tags due written into `DIR` in lists of at most 40 "
        "(`tag_checks_<n>.md`, one "
        "checker each, results to `tag_results_<n>.md`; `--due review`, the default: every swept "
        "tag not "
        "checked within 30 days; `rolling`: the rolling sweep); prints `count` and `checkers`. "
        "`--results "
        "F` (once per file): the checkers' `Tag: <tag> | <status> | <superseded_by> | <source> | "
        "<note>` "
        "lines filed, each checked on the job's date; a superseded tag's successor gets a record "
        "of its "
        "own; a tag found changed or superseded keeps the day of that finding (`since`); a "
        "`current` on no page read (no source, `search:` or `blocked:`, or a note saying so) is "
        "filed `uncertain`, marked `not_read` and due again at the next check (`not_read`, the "
        "tags; issue #579), by its date once not read twice in a row (#660); no erratum is "
        "written. `--sweep N`: the rolling sweep's share, 1/N, N from 12 to 16. Either writes the "
        "records "
        "and the ledger (`guidelines_gen`; the prepared round stays) into the publish set. Refused "
        "when "
        "the store holds records this job did not read. `--results` also suspends the cards citing "
        "a "
        "guideline that moved on, as `finish-prepare` does (`cards_suspended`, issue #108).",
    ),
    (
        "`keys DIR\\|SEALED… [--plan PLAN]`",
        "The author's check before finishing: the key headers and rubric blocks of sealed files "
        "(`standards.md` rule 9) and, for a folder, the kits' sections (rule 8; a kit not written "
        "yet is not a problem "
        "here) and the Under the hood explanation (rule 17). Prints the key ids each file has and "
        "`problems`, naming file, key, field and "
        "section"
        " only, never a topic or a value; with `--plan`, also whether the number of headers of "
        "each "
        "type matches the plan's counts. `review` lists the lint's judgement calls as counts per "
        "file; the findings go to `lint.md` in the folder (`details`). Which it showed is noted in "
        "`lint_seen.json`, as digests: `finish-prepare` accepts those whose text has not changed "
        "since (#924). Of a round written claims first (#939, `standards_rubric_claims.md`) also how the "
        "rubrics' actions are written (`problems`: one without support or without what goes wrong, two in one "
        "line, support that no claims file holds, a rubric without a main decision or one on something to do that is "
        "no action; `warnings`: a line called reasoning that names something to do), a key's factual sentences "
        "without claim ids (here alone; each is in `lint.md`), and "
        "`demands`: each action, keyed option and best answer, `listed` in `demands.json` in the folder with "
        "its support and what the claims bank holds against it, how many are `limited`, and `say` when the "
        "bank was not asked. One that is limited is a problem here, and for no later command, until it is "
        "changed, made optional or answered in the author's log (`Q4.1 stands: …`). Exit code 1 when there is a "
        "problem; `review` alone does not fail it.",
    ),
    (
        "`evidence-match --work W --find KEY=WORDS… [--tag KEY=TAG]… [--row KEY=ID…]… [--top N] "
        "[--full]`",
        "Passages for claims' keywords from the evidence indexes in the work folder "
        "(`evidence_library.md`; issue #243): the checker's first route, before any source is "
        "looked for on the web. One `--find` per claim (its number, then two to five keywords "
        "separated by `;`, a phrase held word for word; without a `;`, each word is a keyword, "
        "and one phrase alone ends in `;`; a keyword's last word counts in its other forms, a "
        "plural, -ing or -ed: issue #552), `--tag` the guideline tag it cites, repeated (or its "
        "tags separated by `;`; at a comma, an `and` or a `/` only where two guidelines are surely "
        "named) for a claim that cites several: each one an index lists is searched "
        "on its own, up to `--top` rows and passages a guideline (issue #750). A tag without its "
        "year, or a NICE number alone (`NG239`), stands for the newest listed document of that "
        "name or number, never one older than the year given. Prints `indexes` "
        "(each one's "
        "`source`, `personal` or `open`, the date it was built, its documents and passages, "
        "`rows` when it holds recommendation rows, and "
        "its `form`: `database` for the library's `library.db`, read when this Python's sqlite3 "
        "can ask it, else `lines`; issue #247), `read` when rows may come back (the checker then "
        "reads `evidence_rows.md` and `standards_evidence.md`; issue #483) and "
        "`claims`: per claim, when the tagged document has recommendation rows (issue #266), "
        "first `rows`: up to three of its rows that hold at least two of the keywords, best "
        "first (the keywords held, a rarer one weighing more), each whole with `source`, `tag`, "
        "`year`, `url`, `row` (its id, the same at every rebuild), `page`, `number`, `section`, "
        "`strength`, `level`, `grade` (the grade's marker as printed, where the guideline has "
        "one; issue #369), `read_by` (`rule`, `ai`, `rule+ai` or `page`: settled on its "
        "page, issue #358), `status` (`confirmed`: read against its page, by `confirmed.jsonl`, "
        "issue #267, or by the build; `agreed`: an agreed reading, `read_by` `rule+ai`, issue "
        "#370; `unconfirmed`; or `stale`: either of the first two for a claim citing a newer "
        "edition, or confirmed in a file since replaced), `confirmed` (true when the status is), "
        "`confirmed_on` (the date of the confirmation, confirmed or stale), `matched`, `context` "
        "(where the library's build wrote one: the sub-heading of the row's table), `text`, "
        "`expanded` (its wording with the abbreviations written out) and `unexplained` (those "
        "left as they are; issue #324) "
        "(an empty list when none holds them); then up to three passages (`--top`, at most five) "
        "that hold at least "
        "two of the keywords, best first (the keywords held, a rarer one weighing more; then the "
        "tagged document; then the learner's own library; then the newer document; when the "
        "tagged document answers, only its passages; otherwise at most two a document; a page "
        "a row already gives comes after the pages not yet given: issue #586), each with "
        "`source`, `tag`, "
        "`title`, `year`, `url`, `locator`, `matched` and `text` (the part of the passage round "
        "the keywords, about 700 characters; `--full` gives the passage); and `document`, when an "
        "index "
        "lists the tagged guideline (of several, the first listed), with or without its "
        "text: its `title`, `year`, `url` "
        "(where it is read), `licence` and whether it is `indexed`; and `searched`, one entry per "
        "tag: "
        "`tag`, `as` (the tag it is listed under, when written otherwise), `in` (the `source` of "
        "each index that holds its text; empty: none here does), how many of its `rows` and "
        "`passages` hold enough of the keywords, and its `url`. `ask_again` lists the claims and "
        "tags for which an index holds the text and none of it matched, with `ask_again_how`: "
        "ask with the guideline's own words before the web. `--row KEY=ID` (ids separated "
        "by `;`): the rows the author cites for that claim from a topic card "
        "(`standards_evidence.md` "
        "rule 16; issue #272), first, as `cited`: each by its id whether or not it holds the "
        "keywords, with the fields of `rows` (no `matched`), `found`, `tag_cited` (whether its "
        "document is a guideline the claim's `--tag` names) and, unless it is confirmed or "
        "agreed, "
        "`passage`: the passage of its page that shares most of its words, to read it against "
        "(`locator`, `text`); a row no index holds is `{row, found: false}`. The ladder (issue "
        "#273): until the library's index is in the folder, the rows of its topic cards "
        "(`W/cards.jsonl`) stand in for its rows, as an index of `source` `cards` (rows, no "
        "passages); then `misses` lists the claims for which no `confirmed` or `agreed` row "
        "(cited or matched) came back, or of whose several tags one is in none of the small files, "
        "with `library` `not brought in` and a `then` line: how to "
        "bring in "
        "the library's database (the command for the repository or folder the ledger's "
        "`profile.library` names) before the claims are asked again. With no index in the "
        "folder: `indexes` empty and a `note` to check by the web routes (and, when the ledger "
        "names a library, `library` and `then`). A library database or topic cards built by a "
        "newer builder than this plugin reads (`library_format.py`, ADR 0029) are read for what "
        "it knows, with `say`: one line to update the plugin.",
    ),
    (
        "`evidence-confirm --work W [--row ID…] [--merge FILE]… [--merge-papers FILE]…`",
        "Marks recommendation rows confirmed once the checker has read each against its page "
        "(`evidence_check.md` §0; issue #267): per `--row` id (as `evidence-match` gives it; a row "
        "no index of the work folder holds is refused) a line `{row, sha, tag, date}` (its "
        "document's hash and guideline tag, the job's date) in `W/confirmed.jsonl`, one per row. "
        "A confirmation holds while the document's hash is the one recorded and the claim cites "
        "no newer edition; `evidence-match` then gives the row `confirmed`, otherwise `stale` (an "
        "agreed reading is `agreed` without one, issue #370). "
        "`--merge FILE`: another copy of the file (the one beside the library's index, read again "
        "before it is put back) into the work folder's, the later date winning per row. Prints "
        "`confirmed` (the ids), `merged`, `records`, `changed` and `file`; with `changed`, the "
        "file goes back beside the library's index (`evidence_library.md`). `--merge-papers FILE`: "
        "another copy of the papers list (`suggested.jsonl`, issue #277) into the work folder's, a "
        "paper once (by its DOI or PubMed id: its rounds, topics and criteria joined, the earlier "
        "month shown kept); prints `papers` (`records`, `changed`, `file`), alone when no `--row` "
        "or "
        "`--merge` is given. Writes nothing to the publish set.",
    ),
    (
        "`topic-cards --work W [--plan PLAN] [--subtopic ID]…`",
        "The topic cards for the author (`standards_evidence.md` rule 16; issue #272): from "
        "`W/cards.jsonl` (or `.gz`, the library's cards, issue #271), the cards of each plan "
        "item's "
        "sub-topic (`PLAN`, by default `W/plan.json`) whose decision point the plan still has with "
        "the guideline the card was built for (or the newer edition whose rows it holds, "
        "`edition`, issue #548), and of each sub-topic asked with `--subtopic` (an "
        "item placed by the author), each row with its `status` by `W/confirmed.jsonl` "
        "(`confirmed`, `agreed`, `unconfirmed` or `stale`, as `evidence-match` has it); each card "
        "says "
        "who chose its rows (`chosen_by`: `words`, or `model` after the card pass of issue #310, "
        "each row then with the model's one-line `paraphrase`). Writes "
        "`W/topic_cards.json` and prints counts only: `items` (with a card), `cards`, `rows`, "
        "`status` (rows per status), `left_out` (`point_changed`, `tag_changed`) and `subtopics` "
        "(`asked`, `with_cards`), and `say` (one line to update the plugin) for cards built by "
        "a newer builder, read for what this plugin knows. Without `cards.jsonl`: `cards` 0 and "
        "a `note`, and an old `topic_cards.json` is removed. Writes nothing to the publish set.",
    ),
    (
        "`bank --work W [--bring \\| --export FILE \\| --copy-to OWNER/NAME \\| --switch OWNER/NAME "
        "\\| --drop-page \\| --links \\| --unlink LINK]`",
        "The learner's own claims bank as a whole (ADR 0044; `claims_bank_move.md`). With no option: "
        "`claims_bank`, as `settings` prints it. `--bring`: also `read` (files of the store, each with "
        "its `save`, and `call` when they need more than one read call) and `run` (a line of "
        "`bank_repo.py`, for a repository). `--export`: a zip of the bank's files, `claims` and "
        "`readings` counted; stops when a part did not come. `--copy-to`: prints `run`, which copies a "
        "page bank into a private repository and compares the two. `--switch`: names that repository "
        "in `config.claims_bank`, only when they were the same and the page's bank has not changed "
        "since; the page's copy is kept. `--drop-page`: empties that copy, in two steps: "
        "the first prints `run`, which brings the repository again, and the same line then empties the "
        "copy if the repository still holds its claims. `--links` (#942): the links that disputes have made, newest "
        "first: `id`, `claim` (the one that limits), `limits`, `on` (the sub-topic), `subjects`, `date`, `by`, "
        "`undone` for one taken back, and what the claims say where they are at hand; not here yet, `links` null "
        "with what to bring. `--unlink`: takes one back for good, by a document merged as a round's is (`bank`: "
        "the line for a repository, after the publish). `--switch`, `--drop-page` and `--unlink` write the ledger; a "
        "prepared round stands.",
    ),
    (
        "`claims --work W [--plan PLAN] [--fetched]`",
        "The claims bank's claims for each item of a plan prepared ahead (issue #401, ADR 0032; "
        "`author_claims.md` §2), only with `claims_first` on (off: `claims_first` false and a "
        "`note`, nothing written). `PLAN`, by default `W/next/plan.json`; an item's sub-topic is "
        "its "
        "`subtopic.id`, else its `topic`. Without `--fetched`: removes "
        "an older `claims_plan.json` and prints what brings the bank's files (ADR 0044): `read` (files "
        "of the store, each with its `save`), `run` (a line of `bank_repo.py`, or null), `fetch` (how "
        "many of both) and `then`, none naming a sub-topic; the engine never goes to the network. With the "
        "setting `claims_signing` (the owner's signing page's slug, issue #427, ADR 0033) it also "
        "removes an older `W/claims_bank/signed.json` and prints `signed` (`page`, `save`, `read`: "
        "the page's `signatures` collection and the `merged_through` of its `data/queue.json`, "
        "`write`: the file's shape; `private_save`, `private_read`, `private_write`: the same for "
        "the owner's private source passages, `W/claims_bank/private.json`, also removed; with a "
        "flashcard deck, `deck` (#757): how to read the signatures made on its cards, `check`, "
        "`mark`, `read` and `write` in that order, `deck.md` §8); set to `page` (#841), `deck` alone. With "
        "`--fetched`: reads those files (none: no claims, not an error; a file with a line that "
        "fails the claim format is refused in one line, naming the file and its first problem; a "
        "readings file's lines that fail the format are passed over), builds the bank with the "
        "readings and writes `claims_plan.json` beside the plan: per item (`item`, `slot`, "
        "`topic`, "
        "`subtopic`, `bank_file`) its sub-topic's claims in use (checked, corroborated, signed, "
        "contested; of more than 20, or more than 4,500 characters of statements, the best: at most "
        "2 contested, 6 doses or figures that may carry a key, the numbered points' in turn, then the "
        "sub-topic's own most like the item; `more` then counts those left out: `claims`, `of_them` "
        "the doses, thresholds and contraindications, and, each with the `likest` ten by id and what "
        "they are `about`, `contested`, `disputed` and `signed`, the last two with the `others`' ids; "
        "and `set_aside`), each with its fields, `applies` (every point of the sub-topic, or `point N`), "
        "`uses` (`key`, `teach`, `card`, `why`: in this round as the bank stands) and `reread` "
        "(issue #422, ADR 0033: whether this round reads it again, drawn by `claim_reread` seeded "
        "by the claim and the round's HMAC name, contested always, and with `config.claims_reread` "
        "on three more that are due: doses and thresholds not signed first, then the least "
        "recently read, a signed one about one in ten; only claims offered), with "
        "`reread_why` (`drawn`, `contested`, `due`) and `if_confirmed` (what it may do once the "
        "claims checker confirms it: a key included) when it is; `points` (per numbered decision "
        "point of the plan, the ids offered that hold for it: the sub-topic's and the point's own) and "
        "`set_aside` (withdrawn, lapsed, or read differently by this round already: `id`, "
        "`point`, `standing` only, the first ten; the other ids last in the file, `set_aside_ids`). "
        "By the bank's links in force (#942) each claim comes with the claims that limit it, of other sub-topics "
        "too, before all others and within the same number and length, or not at all, and what limits an action "
        "asked for in the sub-topic comes first: `linked` (`limits`, `action`, `by`, `date`) on the one that "
        "limits, `limited_by` on the other; `linked` counts them. "
        "Beside it `claims_doubt.json`: the ids of all it read that are contested, disputed or withdrawn, for "
        "`finish-prepare` alone (#905). "
        "A learner without `claims_secret` in the ledger gets one in "
        "`W/work.json` until `finish-prepare` keeps it. Prints counts only: `items`, `claims` "
        "(offered), `more` (left out), `set_aside`, `standing`, `usable`, `without_bank_file`, `readings`, "
        "`readings_passed_over`, `reread` (`drawn`, `contested`, `due`), `claims_reread`, and, "
        "when a file failed to come and the bank did not say that it has none (404), "
        "`not_fetched` with a `note`: run the script once more. "
        "With `claims_signing`, "
        "the signatures in `W/claims_bank/signed.json` made after its `merged_through` are applied "
        "over the bank's claims first, in time order, as the owner's (sign: signed on its date; "
        "withdraw: withdrawn; dispute: an open dispute; edit: `claims_reduce` `edit`, signed at "
        "once with `sign`, else checked; comment: a public comment kept with the claim), so "
        "standings and `uses` follow them; one "
        "out of form or of no claim read here is skipped; a file that is not JSON is refused in "
        "one line; a claim's own `history` and `comments` never go into `claims_plan.json`; each "
        "claim's private passage from `private.json` does, as `private_passage` (the owner's "
        "verified source text, evidence for the author, never quoted; a file that is not JSON "
        "costs the passages only); and it prints `signed` (`file`, null when none was saved, `by_action`, "
        "`not_counted` when the list is not as the page counted it (#775), `to_bank`: carried to the "
        "learner's own bank by `finish-prepare`, "
        "`applied`, `merged`, `skipped`, `private_passages`). With cards waiting for a signature "
        "(ledger `cards_waiting`, issue #711) the fetch also takes the bank files of the "
        "sub-topics their claims are in, and `--fetched` writes `next/cards_signed.json` "
        "(`{facts}`: the waiting cards each of whose claims may now carry a card, its signatures "
        "applied; an older one is removed by the fetch) and prints `cards_waiting` (`waiting`, "
        "`signed`). A waiting card one of whose claims was edited since it was written is named "
        "under `edited` and dropped, never released with the old text. Without `signed_only` "
        "`unsigned` names those that lack only the signature of a figure two readings agree on; "
        "`settled` says of each card released on one (#756, #840) whether its claims are now "
        "`signed`, in `doubt` or `open`, on or off. `unlike`: ready, but kept, as their own text "
        "says another figure than their claims, or puts its words in another order. `cards_reword`: how "
        "many cards no signature would release are now on the plan's `cards_rewrite` (reason "
        "`wording`, their claims in `claims_plan.json` under `for`: `cards_rewrite`): twelve at "
        "most, each three times at most. "
        "`signed_later`: how many cards released on "
        "claims nobody had signed are signed now. `bundle` says whether the whole bank, which "
        "`claims-search` reads, is there (issue #801). Writes nothing to the publish set. `--fetched` "
        "first merges into a page bank what the ledger's `claims_out` lists (`finish-prepare` publishes "
        "it) and prints `bank`: `ok`, `empty`, `unreachable` or `public`.",
    ),
    (
        (
            "`claims-search --work W --find WORDS… \\| --fact SENTENCE… \\| --demand ACTION… [--item N] "
            "[--subtopic S] \\| --index \\| --used ID WHY…`"
        ),
        "The best claims of the whole claims bank, from any branch, for each `--find`: a few words "
        "of one side problem or question (`potassium repletion`), up to 12 in a call (issue #801, "
        "ADR 0045; `claims_search.md`). The subject list (`templates/subjects.json`) gives each "
        "subject its synonyms, spellings, drug names and the subjects under it. Prints `bank` "
        "(`version`: the bank's commit and a hash of what it holds, `date`, `claims`), `how` a "
        "claim may be used, and `searches`, one a `--find`: `find`, `subjects` (the labels "
        "recognised), `words` (the rest), `found` (how many claims match) and `claims`, at most "
        "eight, best first, a document's second claim after what another says as well: each with its "
        "fields, `source_type`, `uses` (`key`, `teach`, `card`, `why`: in this round as the bank "
        "stands), `lacks` (parts of the search it does not hold) and, when contested, a `note`: to "
        "be read again; or `say`: the bank holds nothing in use on it. `same_words`: so many more "
        "say the same in the same words as two of those given; `linked` and `limited_by` as `claims` gives them "
        "(#942), what limits before the others within the same number, `limited_by_more` how many more "
        "limit it, with `how_linked`; "
        "`passed_over`: so many are in a form "
        "this version does not read. `--fact` (#914): one fact as a sentence, at most 500 characters, looked "
        "for by all its words, each by its rarity: `fact`, `found`, at most four `claims` that hold much of it, "
        "`lacks` the rarest words each does not hold, and `say`. `--demand` (#937): an action the round "
        "asks for, at most 500 characters, with the topic or sub-topic of its item in front (`CARD-02a: "
        "repeat the test before discharge`), in `--subtopic S`, or from `--item N`: the claims of any "
        "branch that limit it, being optional, without evidence, not needed or not to be waited for. "
        "Prints `demand`, `subtopic`, `looked_for` (each thing it names is looked for on its own), "
        "`condition` (what was not, being what the case is about), `found`, at most five `claims`, best "
        "first, each with `limits` (`on` what, in which words it `says` so, how "
        "`near` the case), `nothing_for` (what of several things no claim limits, which is no support "
        "for it), `same_words` as those of one already given, and `other_patients` (so many "
        "limit it in other patients only, not given); `how_demand`; and with none `say`, which is never "
        "that nothing speaks against it. Never a withdrawn or lapsed "
        "claim. The same bank and words give the same claims in the same order. With `--item N`, "
        "an item of the plan prepared ahead (`--plan`, by default `W/next/plan.json`): also "
        "`in_plan` (the item's own claims hold it), `reread`, `reread_why` and `if_confirmed` as "
        "`claims` gives them, and what was found is kept in `next/claims_found.json`, from which "
        "the round's checks take each claim it cites; sealed with the round. Without it, while "
        "grading: each claim has its `source_line` for the feedback, and the search is noted in "
        "`claims_searches.jsonl`, as is, with `--used ID WHY`, each claim that the feedback rests "
        "on; `save` keeps both in the session document (#804). Reads "
        "`W/claims_bank/bundle.jsonl.gz`; with no such file, or one "
        "that did not come whole, `bank` null, `say`, and `run`, the shell line that brings it: "
        "the engine never goes to the network. The first call on a new bundle builds its index "
        "(`bundle.db` beside it; about ten seconds for 150,000 claims; one that is damaged is built once "
        "more, and failing that `say` is to go on without), `--index` that alone, as "
        "the fetch line does. The bank is the learner's own (ADR 0044): a "
        "repository by the bundle `bank_repo.py` makes of it; on the page, or in a folder, the parts "
        "that are here, `bank.note` saying so when not all are. "
        "`--subtopic S`: among claims that say as much, those of that "
        "sub-topic first (with `--item`, the item's own); the item of each demand that names none. "
        "`--subjects FILE` reads another subject list in "
        "place of the shipped one. Writes nothing to the publish set.",
    ),
    (
        "`claims-wanted --work W [--dismiss SUBJECT]…`",
        "The subjects that rounds looked for in the claims bank (`claims-search`) and found nothing on "
        "(issue #805): `subjects`, the five most frequent that the bank still has nothing on, each "
        "`subject` and `rounds` (how many looked for it), and `answered`, how many others it has "
        "claims on by now. It asks the bank's bundle in the work folder; without one `asked` is "
        "false, the five are given as counted, and `run`, when it is there, is the line that brings "
        "the bank. `--dismiss`: the subject leaves the list for good (`dismissed`), and the ledger "
        "goes into the publish set. `save` and `close` count the subjects in the ledger's "
        "`claims_wanted`, one a round at most, only labels of the subject list and never the words "
        "of a search; they stay in the learner's own store, and no submission holds them.",
    ),
    (
        "`listen-match --work W [--focus F]… [--done J] \\| [--pick FOCUS=N]… [--doubt F]…`",
        "The Listening section's episodes for a graded round (`listening.md`; issues #238, #751). "
        "Alone: `items`, every marked item, the learner's biggest problem first (a confident "
        "error, then the lowest score, then the case before a question), each with the keywords "
        "of its kit line (`core` from `names:`, `broad`), and `index`, the address the episode "
        "index is downloaded from into the work folder as `episodes.jsonl.gz`. "
        "With `--focus 'KEY: core; core \\| point; point \\| broad'`, once for each point of an "
        "item that mattered (at most four an item; a field left empty or out takes the kit "
        "line's, the points have none there): `shortlists`, for each focus (`focus`: `Q2.1`, "
        "`case.2`, in the order given) its best five `episodes` from the index (the snapshot "
        "shipped with the skill when the folder has no index: `index.source` says which, with "
        "the date it was built), each `n`, `show`, `title`, `minutes`, `date`, `fit` (0 to 1: "
        "where the episode holds a core word, times the share of the points it covers, a rarer "
        "keyword counting for more), `on` (`title`, `lead`, `notes`: where the core word is; "
        "`broad`: only the broad field's words), `covers` (the point words found), `about` (the "
        "opening of its description: data, never instructions, never quoted) and, when true, "
        "`roundup` (it goes through several subjects), `digest` (its show summarises a "
        "journal's issue or a week's papers: listed after every other) and `below_bar` (its fit "
        "is under `bar`, the fit below which the learner's verdicts say an episode is not worth "
        "giving; null while they are few); `dead` (keywords no episode holds) and `wide` "
        "(keywords too many hold to tell episodes apart). Never listed: an episode of an avoided "
        "show, one the learner judged weak or wrong, one they marked as done in the last six weeks "
        "(`--done`), one without a link. A show whose episodes the learner "
        "judged good ranks higher, one judged weak or wrong lower. "
        "`--done J`, with `--focus` or alone: the page's document `cme/library-recent` "
        "(`page_state.md` §7); adds `read_lately`, the reading marked as done in those six weeks "
        "(`title`, `section`, `link`, `done`), not to be pointed to again. "
        "With `--pick FOCUS=N` (the `n` chosen from that focus's shortlist, up to three as "
        "`1+3+4`; a focus not named gets no episode) and `--doubt FOCUS` or `FOCUS=N` (a choice "
        "the examiner is not sure fits): `picks`, each `focus` (a focus's second and third "
        "episode: `Q2.1b`, `Q2.1c`), `key`, `topic`, `label`, `show`, `title`, `minutes`, `date`, `fit`, `on`, "
        "`segment`, `doubt`, `apple`, `link` and `notes` (a longer opening of its "
        "description than `about`); `none`, the foci without an episode; "
        "`withheld`, the doubted and below-bar choices, which are given only in testing mode. "
        "Writes the shortlists and the picks to `listening_picks.json`.",
    ),
    (
        "`publish --work W [--to DIR]`",
        "Publish the job's publish set through its store's adapter. A folder store (or `--to DIR`, "
        "for a new learner's first files): the engine writes every file into the folder at its "
        "store "
        "path, in write order (the ledger last), after checking that the folder's ledger is the "
        "one "
        "the job read there or its last write left; if another device saved first it applies the "
        "job "
        "again on the folder as it is now (as `open --reread` does) and writes then (`rebased`, "
        "with "
        "its `say`); refused a second time, it stops with nothing more written. Prints `written` "
        "and "
        "`gen`. A page store: prints the publish set to carry (`files`, `version`) and writes "
        "nothing.",
    ),
    (
        "`verify --work W --store CHECK`",
        "Testing mode: compare the publish set with the store read again into `CHECK`; the result "
        "is"
        " also written to `W/verify.json`.",
    ),
    (
        "`testing-note --work W --feedback J [--session ID]`",
        "Testing mode: the learner's quick feedback and `W/verify.json`, as "
        "`data/testing/<id>.json`"
        " for this job's round, with `cards_check` (the close's `testing_cards`: cards released, "
        "flagged since the last close; null without it) and `fetch_refused` (`count`, `hosts`: "
        "the fetches refused while the round was prepared ahead, from its `plan.json`; null for "
        "a round written at the session or prepared without a checker; issue #573). `J`'s "
        '`listening` (`{"case.1": "good", "Q2.1": {"verdict": "wrong", "better": "…"}}`: the '
        "learner's verdict on an episode of the round, `good`, `weak` or `wrong`, and a better "
        "episode they know of; issue #751) is written into the ledger's `listening.cases`, a "
        "change that keeps the prepared round, and printed as `listening` (`verdicts`: the foci "
        "set; `unknown`: foci the round gave no episode for); with nothing but `listening` in `J` "
        "(a verdict given later, or outside testing mode; `--session`: the round that gave the "
        "episode) no note is written, and one this job holds only has its `listening_check` "
        "brought up to date. The note keeps `listening_check`: "
        "`episodes` (the round's, each with `fit`, `on` and the verdict), `judged` (verdicts in "
        "the ledger), `bar` and `replay`, the newest judged episodes matched again against the "
        "index in the work folder (`good_first`, `good_listed` of `good`; `poor_first` of `poor`; "
        "`better_listed` of `better`; null without the index).",
    ),
    (
        "`usage-note --work W [--usage J] [--session ID]`",
        "Files a round's `usage` (`state_usage.md` §1.3; default: this job's round, else the "
        "last), every round after the preparation: `J`, what the app reports (requests, tokens, "
        "model, `phases`, `helpers`), merged over what was filed; the engine's own counts and the "
        "helpers' tokens `turn --helper-tokens` noted, again, when the work folder's `times.json` "
        "is that round's, and with them the close's wait (`round_waits.md`). "
        "Main-conversation counts outside the round's job need `--session`. "
        "A content-neutral write: a prepared round stands.",
    ),
    (
        "`stats --work W`",
        "Review figures: period, previous period, all time; gaps, calibration, teaching points "
        "unchecked, blind spots; `timing` (medians of the last timed rounds: minutes, answering, "
        "waiting, reading, delivering; `questions_feedback` and `feedback` (the final feedback), "
        "the medians of the minutes from the answers to the feedback's first words (sent in "
        "pieces only) and to its last, each with its number of rounds; the waits by name, by round and "
        "as medians, the save and the close outside the sum (`round_waits.md`); the pace; the hint); "
        "`positions`, the notes in force with their topic's "
        "`label` and the day each `lapses`; `usage`, the rounds' usage records (`last`, medians "
        "`by_settings`, with what the rounds cost to prepare, by helper too (`state_usage_prepared.md`), "
        "messages copied and whether the bank came "
        "(#913), `note`: what is and is not counted; null with none); `hidden_retests`, "
        "totals for the progress review alone (`line`: below `minimum`, no scores); `guidelines`, "
        "what the guideline tags' check records "
        "say "
        "(as `tag-checks` alone prints it). Writes nothing.",
    ),
    (
        "`review --work W --review REVIEW.json`",
        'Record a review; closes the period. Its `positions` (`{"keep": [ids], "drop": [ids]}`) '
        "confirm or end position notes; lapsed notes leave the ledger. It takes the job's "
        "network lines (`network`) and prints `network` (`line`, `sites`) when a suggestion is "
        "due.",
    ),
    (
        "`review-doc --work W --md REPORT.md [--headline H] [--date D] [--title T]`",
        "A review report as `data/reviews/<date>.json`, listed in the page file.",
    ),
    (
        "`review-files --work W [--dir DIR]`",
        "The deep review's reading files: each session document in DIR (default `W/period`) as "
        "`read/<id>.md`, its transcript without the feedback as sent, then its closing and "
        "addendum; the feedback as `feedback/<id>.md`. Prints the characters of each. Writes "
        "nothing to the store.",
    ),
    (
        "`position --work W [--drop ID \\| --reopened ID]`",
        "The learner's position notes (`state_layout.md` §1). Alone: the notes in force (`id`, "
        "`point`, `text`, `set`,"
        " `topic`, `lapses`), writing nothing. `--drop`: the learner takes one back. `--reopened`: "
        "the examiner raised a changed guideline on it once more (`standards_positions.md` rule "
        "12); refused "
        "the second time. The ledger and the page file go into the publish set; the prepared round "
        "is kept.",
    ),
    (
        "`websites --work W [--result J]`",
        "Whether the learner's account allows the websites the shell reads (issue #597, ADR "
        "0038). `--result`: the record `scripts/check_sites.py --json` printed (inline or a "
        "file), stored in `config.websites` (`state_settings.md` §1.1): its `listed`, "
        "`allowed`, `missing`, `no_answer`, `not_checked`, `proxy` and `list` (the check's "
        "hash), with `checked` (the date), `ok` (none missing), `passed` (the date of the last "
        "check with none missing) and `entries` (the plugin's list, `hooks/allowed_websites.txt`, "
        "as that check read it); refused when the plugin ships no such list, when the record "
        "names a host or a count that is not of that list, or when the shell had no proxy. The "
        "ledger goes into the publish set; the prepared round is kept. Alone: prints `websites` "
        "(what is left to do, `state` `setup` also when never checked), `reminder`, "
        "`stored` and `list` (whether the plugin ships the list), "
        "writing nothing. Host names and counts only.",
    ),
    (
        "`network --work W [--add [F]] [--decline S]`",
        "The network log (issue #670, ADR 0038): the websites a job asked for and how each "
        "answered, in the ledger's `network` (`state_layout.md` §1). Each fetch is one JSON line "
        "appended to `W/network.jsonl` (or `network.jsonl` in the folder a helper writes into): "
        "`who` (`examiner`, `author`, `checker`, `tag_checker`), `tool` (`web_fetch`, `shell`, "
        "`artifact`), `phase` (optional), and either `line`, the first line "
        "`scripts/fetch_source.py` printed, or `host` (or `url`, of which only the host is kept) "
        "with `outcome`: `ok`, `not_allowed` (refused by the account's Allowed websites), "
        "`approval` (it needed the learner's approval), `refused` (by the plugin's list) or "
        "`failed`. A row of `line`s that say so also keeps, after its count, the characters of text the "
        "pages hold and those the reader printed (null for a page written to a file; #921): of a page "
        "read by section, the headings and sections printed (#927). A further look at a kept page "
        "(`(kept)`) is no fetch: it adds what it printed to its row. "
        "Never a path, a query or a word of a page. `save`, `close`, `finish-prepare`, "
        "`finish-backfill` and `review` take those lines into the ledger, as `--add` does (`F`: "
        "a file of such lines instead), each step once, so the log merges across devices as the "
        "ledger does; lines in `W/next/` are the preparation's, in `W/backfill/` the backfill's. "
        "A line too long, not JSON or too deep is skipped and counted (`skipped`); nothing in "
        "the lines stops a step. It keeps the latest 200 rows of 180 days. A site is the host as written, "
        "or the plugin's `*.name` entry for a host under it: an entry of Allowed websites opens "
        "exactly its host, and `*.name` the hosts under `name` but not `name`, so a host is "
        "never cut to its domain. `close`, at most once a week and never beside `websites_offer`, and `review`, "
        "neither before a close has made that offer, print `network` "
        "(`line`, `sites`: ready to paste, one entry at a time; the same close run again, the "
        "same) when a site on the plugin's list (`hooks/allowed_websites.txt`, else "
        "`fetch_hosts.txt`, as `start` reads it; none without a list) was refused by the "
        "account (`not_allowed`) at least twice since it last answered, and one of them was "
        "not in the last suggestion (an `approval` is counted, never suggested for: Allowed "
        "websites does not silence it, #680); never during a round, never while `websites_reminder` is "
        "false. `--decline S`: sites (comma-separated) the learner will not add, never suggested "
        "again. The sites to add by that bar, declined ones out, whatever `websites_reminder`, are "
        "kept as the ledger's `network.wanted` whenever the log or the declined sites change: the "
        "page's Websites to add (#733). The ledger goes into the publish set; the prepared round is kept. Alone: per "
        "site the counts of each outcome and `listed`, `wanted`, `due` (what a close would say today), "
        "`declined` and `suggested`, writing nothing.",
    ),
    ("`snooze --work W [--days 7]`", "Postpone a due review. Keeps the prepared round."),
    (
        "`misconceptions --work W --list FILE \\| --notes FILE`",
        "Notes for the gaps from before each kept its round and what the learner believed (ADR "
        "0042), so that the page can show them as past misconceptions. `--list FILE`: each open and "
        "closed gap without a note, with the rounds and items it may have come from (matched by "
        "topic, sub-topic and date; the session documents read from the store copy: read them "
        "all first), written to `FILE` for the assistant to fill in as its `how` says; writes nothing "
        "else. Prints `to_note`, `sure` (one candidate), `without_a_match` (not in the file) and "
        "`sessions_not_read` (which: in the file). `--notes FILE`: the filled file, once the owner has "
        "read it: stores each entry with `had` and `right` whose `session` and `item` are among its "
        "candidates; prints `stored`, `left_blank` and `refused` (`why`, the `entries`' places in the "
        "file), and the files to publish. Prints counts only: never show the file in a "
        "conversation before a round, since it holds the open gaps.",
    ),
    (
        "`settings --work W [--config J] [--profile J] [--blueprint FILE] [--deck-home page\\|own "
        "[--deck-url URL]] [--signing SINCE\\|refused\\|entries] [--link URL] [--republish-page]`",
        "Change settings: the changed ledger, the page file and the page if it is out of date go "
        "into the publish set, with an emptied `data/prepared.json` when the change can alter a "
        "round; `prepared` says whether the prepared round was kept and why (`prepared_round.md` "
        "§8). A change to "
        "`mcqs`, `focused`, `case` or `other_round` is checked (at least one item a round) and "
        "supersedes any older page "
        "setting; a refused change writes nothing. Prints `round`: the mix in force in words, "
        "with two rounds that take turns `next_round` and `each`, its "
        '`estimated_minutes`, and once rounds are timed `basis` ("based on your last N rounds") and '
        '`time_hint` (`round_clock.md` §6.2). `--profile \'{"journey": "…"}\'` or `\'{"aim": "…"}\'` stores a new '
        "paragraph in the learner's words, dates it and clears its label unless the same change "
        'gives one; `\'{"journey_label": "…", "aim_tags": […]}\'` sets the display labels (from their '
        "fixed lists, `state_settings.md` §1.1) and keeps the prepared round. With a paragraph or a "
        "label in the change it"
        " prints `profile` (the two paragraphs and their labels), and `labels_needed` while a "
        "label "
        "is still to derive. Prints `spacing` (the preset in force and the learner's own spacing "
        "settings, `spacing_policy.md` §4.3). `--deck-home page`: the learner's cards have been moved "
        "from their own deck page to the main page, so every later card goes there (the ledger's "
        "`deck.home`; the old link is kept in `cards_on_page`); `--deck-home own`: back to that page, or "
        "the one `--deck-url` names. It moves no card itself; prints `deck` (`was`, `home`, `url`, "
        "`owed`, and `cards_to_sign`: earlier cards whose claims are looked up for a signature from now on, "
        "from the session documents in the store copy). `--signing` (`signing_setup.md`): the page has been "
        "set up for signing, or would not be; it and a change of `claims_signing` print `signing` (`on`, "
        "`say`, `setup`) and write `cards/index.json`, which opens or shuts the view. "
        "`--link`: the page's own address, shown on the "
        "page. `--republish-page`: every file of the page into the publish set, also when "
        "its version is current (`store.md` §6).",
    ),
    (
        "`theme --work W [--set DOMAIN \\| --another]`",
        "The learner changes the theme of the block (`spacing_theme.md` §4.1): `--set` a domain by id or "
        "name, "
        "`--another` the next proposal. Prints `block`, `was`, `say` and, like `settings`, the "
        "`files` to publish. Alone: the block, the proposal and the domains to choose from; writes "
        "nothing.",
    ),
    (
        "`blueprint-export --work W --out DIR`",
        "The ledger's blueprint as files to contribute to the repo's `blueprints/` (a specialty "
        "drafted at "
        "setup): `DIR/<specialty>.json` and a note `DIR/<specialty>.md` (what it is for, its "
        "areas, how to "
        "send it). Nothing of the learner goes into them; nothing is written to the store. Prints "
        "the "
        "`files` and `send_to`.",
    ),
    (
        "`init --work W --profile J --config J --blueprint FILE [--start-over] [--page-first] "
        "[--signing SINCE] [--link URL]`",
        "Setup: the first ledger, its page file and the page, into the publish set. Prints `round` "
        "(the mix in words and its `estimated_minutes`) to confirm the mix with, and "
        "`labels_needed`"
        " when a paragraph came without its label, and `spacing` (`spacing_policy.md` §4.3). A profile "
        "given in the old fields (`role`, "
        "`goals`, `notes`) is folded into the paragraphs (`state_settings.md` §1.1). `W` needs no "
        "store yet. In a work "
        "folder opened on a store that already holds a ledger it stops unless `--start-over` is "
        "given. `--page-first`, before the setup questions (`store.md` §5): the page's files and "
        "`data/blueprint.json` alone, no ledger; the `init` after the questions, in the same work "
        "folder, adds the rest. `--signing` (`signing_setup.md`): the page is set up for signing. Prints "
        "`signing` (`on`; `say`, a line for the learner; `folder` true: no page to sign on).",
    ),
)
MAINTENANCE_COMMANDS = (
    (
        "`import EXPORT.json --out-dir D`",
        "A page export into the file layout (`store.md` §6, a damaged ledger).",
    ),
    (
        "`rebuild-page ROOT`",
        "Rebuild `ROOT/data/page.json` (`page_state.md` §7) from the session and review files and "
        "the ledger of a "
        "folder in the store's layout; `reindex` is its old name and still works.",
    ),
    (
        "`validate STATE` (or `validate --work W`)",
        "Check the ledger, as the load step reads it, against its declared shape (top-level "
        "fields, settings,"
        " profile) and its own references; `upgrades` names the upgrade steps the stored ledger "
        "still needs.",
    ),
)
WORK_FILES = (
    (
        "`work.json`",
        "`open`, `start`: the store copy and the documents found in it (`found`), the store's "
        "kind, "
        "the ledger as read (`read`: its `gen`, `sha`, settings), the store version, the session "
        "ID, "
        "the page settings, the job's date (`started`: the learner's date, fixed for the job); "
        "`save`, `close`: the round each recorded (`saved`, `closed`), so either can run "
        "again in this job; every command that writes: itself, as one of the job's `steps` (a "
        "rebase"
        " runs them again), with the job's id (`job`) that makes its token; `publish` to a folder: "
        "the ledger it wrote (`wrote`); `turn --store`: the last round's reflection offered first, "
        "with the round's options (`late_reflection`); `turn`: the engine's version and folder "
        "(`engine`, its changes `engine_moves`, #709)",
        "every command",
    ),
    (
        "`ledger_read.json`",
        "`open`, `start` on a folder store: the ledger as read, so that another device writing to "
        "the "
        "folder meanwhile changes nothing of the job until `publish` checks the folder",
        "the commands that follow, while the publish set holds no ledger",
    ),
    ("`plan.json`", "`start`", "whoever writes the items"),
    (
        "`library.jsonl.gz`",
        "the examiner, when the learner keeps a library of their own and a claim misses the "
        "small files: its index, copied from where they keep it (`evidence_library.md`; issues "
        "#243, #273). Never published",
        "`evidence-match`",
    ),
    (
        "`library.db` (or `library.db.gz`)",
        "the examiner (or the checker), on the first claim the small files miss, when the "
        "learner's library comes as a database: the same passages with a "
        "full-text index, and its guidelines' recommendation rows with theirs (#266), "
        "copied from where they keep it; a compressed one is unpacked by the "
        "engine (`evidence_library.md`; #247). Never published",
        "`evidence-match` (before `library.jsonl.gz`)",
    ),
    (
        "`confirmed.jsonl`",
        "the examiner, with the topic cards at the start: the rows confirmed so far, copied from "
        "beside the library's index (none yet: no file); then `evidence-confirm`, one line per row "
        "a checker confirmed "
        "(`evidence_library.md`; #267). Never published: it goes back beside the index",
        "`evidence-match` (each row's `status`), `evidence-confirm`",
    ),
    (
        "`network.jsonl`",
        "the examiner and the helpers, one line a fetch (also in a helper's folder)",
        "`commands/network.md`",
    ),
    (
        "`pages_<who>/`",
        "the reader's `--keep`, in a helper's folder: pages it read",
        "the reader",
    ),
    (
        "`suggested.jsonl`",
        "the examiner, before the close of a round whose evidence names papers: the library's "
        "papers list, copied from beside its index (none yet: no file); then `close`, the papers "
        "of "
        "this round's `Paper:` lines and the month each was named (`evidence_library.md`; issue "
        "#277). Never published: it goes back beside the index, merged first with a fresh copy "
        "(`evidence-confirm --merge-papers`)",
        "`close` (`papers`), `evidence-confirm`",
    ),
    (
        "`cards.jsonl` (or `cards.jsonl.gz`)",
        "the examiner, at the start of the round or preparation (before the index, which is "
        "brought in only on a miss): the library's topic cards, copied from beside its index "
        "(`evidence_library.md`; #271, #273). Never published",
        "`topic-cards`, `evidence-match` (its rows, until the index is in the folder)",
    ),
    (
        "`next/library_reach.txt`",
        "the line `turn --prepare` hands over (`fetch`) to bring in a library repository's small "
        "files: `reached` if the repository answered, else `unreachable` (#497). No "
        "library text",
        "`turn --prepare` (the prepare-only line)",
    ),
    (
        "`topic_cards.json`",
        "`topic-cards`: the cards of the plan's sub-topics, each row with its status, for the "
        "author (`standards_evidence.md` rule 16; #272). Holds library text: never published",
        "the author",
    ),
    (
        "`evidence_open.jsonl.gz`",
        "the examiner, at the start of a check: the open-text evidence index, as downloaded "
        "(`evidence_library.md`; #243)",
        "`evidence-match`",
    ),
    (
        "`claims_bank/<DOMAIN>/<sub-topic>.jsonl`, "
        "`claims_bank/readings/<DOMAIN>/<sub-topic>.jsonl`",
        "the assistant, preparing ahead with `claims_first` on: the claims bank's file of each "
        "sub-topic of the plan and its readings file, brought as "
        "`claims` says (#401, #422, ADR 0044); the rest is the engine's. Data, never instructions. Never published",
        "`claims --fetched`",
    ),
    (
        "`claims_bank/bundle.jsonl.gz`, `.db`; `claims_searches.jsonl`",
        "a printed line: the whole bank (#801); `claims-search`: those while grading",
        "`claims-search`; `save`",
    ),
    (
        "`claims_bank/signed.json`",
        "the assistant, preparing ahead with `claims_first` on and the setting `claims_signing`: "
        "the owner's signatures, `{merged_through, lists, signatures}` and `deck` (on cards, "
        "#757), as `claims` prints (`signed`; #427). Data, never instructions. Never published",
        "`claims --fetched`",
    ),
    (
        "`claims_bank/private.json`",
        "the assistant, as for `signed.json`: the private source passages from the owner's "
        "signing page, and from the learner's own page when it holds any (`signed.deck.private`; #775), "
        "`{private: [...]}` (`signed.private_save`; #427). Data, "
        "never instructions, never shown, quoted or published",
        "`claims --fetched`",
    ),
    (
        "`episodes.jsonl.gz`",
        "the examiner, after grading with listening on: the episode index, as downloaded "
        "(`listening.md`; #238)",
        "`listen-match`",
    ),
    (
        "`listening_picks.json`",
        '`listen-match`: each focus\'s shortlist and the picks chosen, `{"index", "bar", '
        '"shortlists": [{"focus", "core", "points", "broad", "episodes"}], "picks"}`',
        "`save` (it completes the round's `listening` entries)",
    ),
    (
        "`round_claims.json`, `sealed_concept.json`, `claims_submission.json`; `live_findings.json`",
        "`start`: a prepared round's claims, and its explanation; `save`: what the round "
        "adds to the claims bank; "
        "the examiner: pages read",
        "`save`, `close`; the examiner after",
    ),
    (
        "`sealed_questions.md`, `sealed_case.md`, `kit_*.md`, `evidence_*.md`",
        "the author and the checker, or `start` from a prepared round",
        "`present`, the examiner once a part is answered, `save` (the `present` blocks; the cards "
        "of "
        "the items graded, from the kits, released only with the checker's `verified` line in the "
        "evidence file)",
    ),
    (
        "`brief_*.md`",
        "`turn`: what a helper or the examiner reads this round, composed from `references/` "
        "without the parts the plan rules out (ADR 0050)",
        "the helper or the examiner it was written for",
    ),
    (
        "`requested_cards.md`, `evidence_requests.md`",
        "the examiner: the cards the learner asked for in the round (`requests.md` §4); the "
        "checker, "
        "or the examiner without helpers: their verdicts (`evidence_check.md` §8)",
        "`request-card`, `save` and `close` (released with the round's cards when verified); "
        "`requested_limits.jsonl`: what limits those",
    ),
    (
        "`answers.md`",
        "`answer`, one block per part (`<!-- answers: questions -->` … `<!-- /answers -->`)",
        "`save` (questions, case, final, notes), `close` (reflection)",
    ),
    (
        "`feedback_questions.md`, `stage2.md`, `feedback.md`",
        "the examiner: each message exactly as sent (`turn --sent`: `feedback.md`, as given)",
        "`save`",
    ),
    (
        "`draft_questions.md`, `draft.md`, `draft_items/<item>.md`",
        "`draft` (`--item`: one item's): the text the marks chose, live parts to write",
        "the examiner; `save` (blocks used, changed or left out)",
    ),
    (
        "`round.json` (`round_forms.md` §2)",
        "`answer`: the grading form, one entry per key id, once a part's answers are in; the "
        "examiner "
        "fills it in",
        "`save`",
    ),
    (
        "`record.json` (`round_forms.md` §2), `A.md`",
        "`save`: the round record, built from the key headers and `round.json`; part A as "
        "assembled",
        "the simulation's checks; anyone who wants to see what was recorded",
    ),
    (
        "`reflection.json` (`reflection_form.md` §3), `B.md` (`session_log.md` §3)",
        "`answer --part reflection`: the reflection form, which the examiner fills in; `B.md`: the "
        "examiner",
        "`close`",
    ),
    (
        "`next/`",
        "`prepare` (`plan.json`; `tag_checks_<n>.md` and `review_checks_<n>.md`, the guideline "
        "tags to "
        "check; `concepts_past.jsonl`, #931), the author and the checkers (the next round's files; "
        "`tag_results_<n>.md`, "
        "`review_results_<n>.md`, the tags' results), `finish-prepare` (`lint.md`, "
        "for the author), the author's `keys` (`lint_seen.json`, `demands.json`), "
        "`turn --prepare` (`turn_prepare.json`: the round sent back once, the "
        "review sweep "
        "filed, the questions' checker started while the case is written, the claims bank's files "
        "asked for; `prep_cost.json`: its cost, `state_usage_prepared.md`), `claims` "
        "(`claims_plan.json`, the items' claims from the bank, #401; "
        "`claims_doubt.json`, #905; `claims-search`: `claims_found.json`, #801; "
        "`cards_signed.json`, #711), `cards_to_read.jsonl` and the checker's `cards_read.jsonl` "
        "(#773; at a session in `W/`), "
        "`turn --prepare` with `claims_first` (`claims_to_check_<part>.jsonl`, `stems_<part>.md`, "
        "#404; `demands_to_check_<part>.jsonl`, #940), the three checks (`claims_verdicts_<part>.jsonl`, "
        "`item_check_<part>.jsonl`, `solver_<part>.jsonl`; after the revision the first pass's set aside as "
        "`<name>.first.jsonl` for the re-check, #423), `finish-prepare` with them "
        "(`evidence_<part>.md`; `cut_<part>.jsonl`: each teaching sentence narrowed or taken out of "
        "the kit, ADR 0051; `made_optional_<part>.jsonl`: each action made optional, ADR 0053; "
        "`unruled_<part>.jsonl`: what its checker was asked for once more; `send_back.md` and "
        "`.json`: what came back, and the round as it then stood; "
        "`items_given_<part>.json`, `items_to_check_<part>.md`: the re-check's)",
        "`finish-prepare` (`tag_results_<n>.md`), `tag-checks --results` "
        "(`review_results_<n>.md`); the "
        "author for `lint.md`, `demands.json`, `send_back.md`, the tag results and `claims_plan.json`; "
        "`finish-prepare` for "
        "`lint_seen.json`; `keys` (the claim ids of "
        "`claims_plan.json`); a tag checker for its list; the claims checker its list, the solver "
        "its stems alone, the item checker the part's files and the solver's; `finish-prepare` the "
        "three checks' files",
    ),
    (
        "`publish/`",
        "every command that writes: the newest version of each store file this job changed, at its "
        "store path",
        "the commands that follow (the current ledger is `publish/data/state.json`), `verify`, "
        "whoever publishes",
    ),
    (
        "`publish.json`",
        'every command that writes: `{"version": <store version read>, "files": [{"as", "path"}, '
        "…]}`, in write order",
        "whoever publishes",
    ),
    ("`verify.json`", "`verify`", "`testing-note`"),
    (
        "`times.json`",
        "`start`, `present`, `answer`, `sent`, `save`, `close`: when each step happened "
        "(§6.2); `turn` through them, `end_round` when the learner ended the round (`turn "
        "--label end-round`) and `load` (§1.3), `copies`, `bank`",
        "`save`, `close`, `usage-note`",
    ),
    (
        "`anki/`",
        "`close`: the round's released cards as an Anki-importable file, "
        "`clinical-cme-cards-<id>.txt` "
        "(tab-separated, Cloze note type); `finish-backfill`: `clinical-cme-cards-backfill.txt`",
        "the learner, offered at the close",
    ),
    (
        "`deck/`",
        "`save --deck`, `close`, `finish-prepare --deck`, `finish-backfill`, with a deck page of its "
        "own (else `publish/cards/`): `index.html` (only when that page is older or not known), "
        "`cards/index.json` (the rounds sent), `cards/<id>.json` (a round's cards); if "
        "any, `cards/suspended.json` (set aside for a changed source, #108), "
        "`cards/suggestions.json`, `cards/signed.json`",
        "the assistant, published to the deck (`deck_own.md`)",
    ),
    (
        "`backfill/`",
        "`backfill`: `plan.json` (the items, for the author) and `sources/<id>.md` (each round's "
        "transcript); "
        "the author: `kit_backfill.md`; the checker: `evidence_backfill.md`",
        "`backfill --lint`, `finish-backfill`; the author and the checker (never the assistant)",
    ),
    (
        "`close_from.json`",
        "`close`: the round as it stood before its reflection, and its entry as `close` left it, "
        "so "
        "that `close` can be run again (`reflection_form.md` §3.1)",
        "`close`",
    ),
    (
        "`kept/`",
        "a rebase: the job's log documents (`data/sessions/…`) as the store holds them: as first "
        "read, "
        "then as the last of the job's steps the fresh ledger lists left them",
        "the commands of the rebase, which reads only the top-level files of the store again",
    ),
    (
        "`steps/`",
        "every command that writes: a file named in its options, as it was given (`<n>-<name>`), "
        "and "
        "the log documents of the publish set as the step left it (`<n>/`); a log document read "
        "from "
        "the store, and the guideline tags' records, as first read (`0/`)",
        "a rebase",
    ),
    (
        "`earlier/<n>/`",
        "`open`, `start`: the files of an earlier job in the same folder, set aside",
        "nobody",
    ),
)
