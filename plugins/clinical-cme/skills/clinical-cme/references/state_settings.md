# The ledger: settings and the profile

The learner's settings (`config`) and profile (`profile`) in the ledger, field by field (§1.1);
the ledger's whole layout is in `state_layout.md` §1. Section numbers continue those of the old single `state_schema.md` (now an index of these files);
a § without a file name is a section of this file.

## 1.1 Settings and the profile (`config`, `profile`)

Order: `item_order` `mcqs_first` (the default) runs short questions → their feedback → case →
its feedback; `case_first` puts the case first and all feedback at the end. Speed settings:
`helpers` (where the app has helper agents: an author agent writes the items, a checker
verifies the evidence while the learner answers, and the conversation grades; SKILL.md,
"Roles") and `prepare_ahead` (the whole next round is written and source-checked after each close, `prepared_round.md` §8);
`prepare_task` (false by default: the learner has a scheduled task that does the same
preparation whenever no round is ready). Both are on unless the learner turns them off; ledgers older than 4.3 get them
at their next save, and `start` reports `speed_settings_new` until then.

Region and specialty: `config.guideline_region` (default "International": the major European
and US societies, differences flagged; `standards.md` rule 2) and `profile.specialty` (default
"Internal/hospital medicine") are free text, asked at setup (`onboarding.md` §2) and changed
with `settings`. `start`, the plan and `settings` print both as `guideline_region` and
`specialty`, with the default standing in where a ledger has none; the author chooses
guidelines by them and the examiner grades by them. A skipped answer at setup is the default,
written into the new ledger.

Guideline sweeps: `config.guideline_sweeps` (issue #91, `guideline_records.md` §10) says which guideline tags the
learner's install sweeps for newer editions: `custom` (the default; a ledger without it gets it
at the load step) only the tags the shipped central records do not cover, `all` every tag,
`off` none. The round's own items' tags are checked whatever it says, when their newest record
is older than 90 days. It cannot change what a round contains (`prepared_round.md` §8).

Usage (issue #93, ADR 0015): `config.usage` is `full` (the default; a ledger without it gets it
at the load step, so nothing changes for it) or `economy`, how much of the learner's Claude usage
rounds take. A preset (`USAGE_PRESETS` in `cme_engine/usage.py`) decides some settings, resolved whenever the
settings are read (`effective_config`) and never written into the config, so leaving the preset
gives the settings back as they were. Economy: `evidence_ladder` false,
`guideline_sweeps` `off`, and the mix 2 MCQs + 1 focused question with the case every other round.
`set_by_learner` lists the settings among those (`mcqs`, `focused`, `case`, `evidence_ladder`,
`listening`, `guideline_sweeps`, `figures`, `flashcards`, `under_the_hood`, `basis_questions`) that the learner set themselves: they keep the learner's value
whatever the preset, and the mix counts as one (one of its three set makes it all theirs).
`settings`, `init` and a page setting add what they set; `settings --config '{"set_by_learner":
[…]}'` replaces the list (`[]`: the preset decides them all). A ledger from before has the list
filled by the load step (upgrade step `set_by_learner`): its mix, chosen at setup, and each of
the others whose value differs from the default. `usage_set_at` is when the usage was last set
(setup, a chat, the page: `page_state.md` §7.1).

`claims_inbox` (issue #426, ADR 0033) is the slug or claude.ai link of the claims inbox page the
bank's owner shared with the learner, or null (none, the default): with `claims_first` on, each
prepared round's claims and readings are posted there once it is saved (`claims_submit.md`). Settable only to
a slug, a `https://claude.ai/` link or null.

`spacing_preset` is the learner's spacing, `focused`, `balanced` or `wide` (the default; `spacing_policy.md` §4.3,
issue #200), and `spacing_preset_set_at` when it was last set (setup, a chat, the page: `page_state.md` §7.1).
`intervals_days` holds its stored default, the ladder from before the presets (1, 3, 7, 16, 35,
90), unless the learner set a ladder of their own: the stored default (or null) reads as the
preset's ladder, any other as the learner's. So a ledger from before the presets needs no upgrade
step (and no ledger-format bump, ADR 0026): its old default reads as the preset's, a ladder its
learner changed stays theirs, and the load step gives it the default preset. A learner who wants
that very ladder as their own names it in `config.spacing.intervals_days` (`spacing_policy.md` §4.3). What the preset changes beyond the settings, who writes the items
(`author`: the author's model, `opus`; `checker`: the checker's model, `opus`; `min_model`: the
lowest model the preset is meant for, tier and version (`Claude Opus 5.5`), below which the
examiner warns first; ADR 0023, ADR 0035: Opus for every helper in both presets) and how far the evidence check
goes (`evidence`: `full`, or `keys`, `evidence_check.md` §1.1), is printed as `usage` by `start`,
`open`, `settings` and `init`, with the preset's settings as they take effect, `case_every` and
`kept` (the ones the learner set: `mix` for the mix); the plan has `usage` (`mode`, `author`,
`evidence`) only when it is not `full`. **The case every other round**: with Economy's own mix,
the next round has the case unless the last round recorded had one (a round stopped before its
case leaves it for the next); a round without it is planned as the same mix with no case, so the
topics it does not play keep their schedule.

Where you are, where you're aiming: `profile.journey` and `profile.aim` are the learner's own
paragraphs, the answers to the two open questions of setup (`onboarding.md` §2), kept word for
word. They are what items are pitched to and feedback is written for (`standards.md` rule 4):
the plan's `profile` carries them to the author, and `start` prints them as `pitch` for the
examiner. `journey_set_at` / `aim_set_at` date the last writing of each (setup, a chat, or
the page, `page_state.md` §7.1). `journey_label` (one of: medical student, intern, resident, fellow,
attending, senior attending) and `aim_tags` (any of: exam, independent practice,
specialist-level decisions outside own specialty, keep up to date, teach; `[]` when none
fits) are derived by the assistant for display on the page and are never used to write an
item; `null` means not derived yet, and `start`, `open`, `init` and `settings` then print
`labels_needed`: per label, the paragraph to read (`from`) and the labels to choose from.
A new paragraph, from wherever, clears its label. Changing a paragraph sets the prepared
round aside; changing only labels does not (`prepared_round.md` §8).

Ledgers from before the paragraphs: every command that reads a ledger folds `role` and
`notes` into an empty `journey` (role, a blank line, the notes) and `goals` into an empty
`aim` (one per line), in the learner's words, unchanged; the next write keeps it. A stage
label is read off `role` where it names a stage (otherwise `labels_needed` asks for it). The
old fields stay in the ledger as they were and are no longer read for the pitch; `goals` and
`notes` remain free fields.

Listening: `config.listening` (true by default, also in a ledger that has no such key) puts a
`## Listening` section into the kits (`standards_kits.md` rule 8) and a Listening section into the
final feedback (`listening.md`). `profile.podcast_sources` is `{"trusted": [shows],
"avoid": [shows]}` (a ledger of an older version may also hold `"feeds": {show: RSS feed URL}`
for trusted shows, which nothing reads any more), or null while the learner has not been asked: it is asked once, at setup
or in the first Listening section, and `close` then writes the answer from the reflection, or
two empty lists when none was given. `start`, `open` and `settings` print `listening`: `{"on",
"trusted", "avoid", "ask_sources"}` (`start` adds `thin_coverage`, `{"area", "shows", "field"}`,
in the first round of a block whose field fewer than two of the listed shows cover); the plan
carries `listening` and `podcast_sources` for the author. `settings` stores the lists without
blanks or repeats and refuses any other shape. The episodes come from the episode index
(issue #238): a list of every episode of the listed shows, built weekly outside the round and
downloaded into the work folder after grading (`episodes.jsonl.gz`, `work_folder.md` §6.1), or the snapshot
shipped in `templates/episode_snapshot.jsonl`; `listen-match` (`commands/listen-match.md`) finds the round's picks
in it. Both settings change what a kit holds (`prepared_round.md` §8).

Figures (issue #95, ADR 0016): `config.figures` (true by default, also in a ledger that has no
such key; `settings` refuses anything but true or false) puts a `## Figures` section into the
kits (`standards_kits_figures.md` rule 8): links to real figures of the visual findings that are a rubric
element or a short question's decisive datum, never an image inside an item. No usage preset
turns it off, but it is one of the settings `set_by_learner` records, so the learner's own value
wins over any preset. The usage mode sets the caps (`FIGURE_CAPS`): `prepared`, the findings the
author may name for a round (Full 3, Economy 1), and `round`, the figures the feedback may give
in all (Full `null`: the prepared ones plus those the examiner finds for a gap the answer showed;
Economy 1, prepared and found together). `start` and `settings` print `figures`: `{"on",
"prepared", "round"}`, the plan carries the same for the author, and `usage` has `figures` as it
takes effect. Turning it on or off changes what a kit holds (`prepared_round.md` §8).

Under the hood (ADR 0017): the plan carries `under_the_hood`, true when the round's last kit is
to hold an Under the hood note (`standards_kits_hood.md` rule 8). One function of the engine
(`under_the_hood_this_round`, `cme_engine/usage.py`) decides it: true for every round except one with a basis question.
A round whose author skips its basis question (the `none:` line of rule 14) has no basis question
after all and expects the note too: the lint and the draft read the skip in `kit_questions.md`
(`under_the_hood_expected`). A plan without the key (a round planned before the note) asks for none.

The extras (issue #113): `config.flashcards`, `config.listening` (the podcast picks, above),
`config.under_the_hood` and `config.basis_questions`, each true by default (also in a ledger that
has no such key, and when null) and refused by `settings` unless true or false. Each is one of
the settings `set_by_learner` records, so the usage preset decides it unless the learner set it:
Full and Economy have them all on, Economy with fewer cards (the podcast picks cost no search since 8.5.0, and Economy keeps them since 8.5.1).
`config.cards_per_round` (issue #203; 1 to 100, `CARDS_PER_ROUND_LIMITS`, refused by `settings`
otherwise) is the most cards a round's items get in all: 40 by default, Economy's preset 20 (one fact, one blank
a card since #664), also a setting `set_by_learner` records (a value the learner never set reads
as the default or preset in force, so a ledger that stored the old 16 takes the new number), and content-neutral (`prepared_round.md` §8). The plan carries it as
`cards_per_round` and derives `card_caps` from it, the most per item by type: the type's share of
the budget over the round mix in effect (`CARD_WEIGHTS` MCQ 3, focused 6, case 10), twice over
(`CARD_SPREAD`), rounded up, at most the budget. The lint refuses kits whose items' cards exceed
the budget; `save` releases the gap cards first and leaves out those beyond it (rewrites and the
learner's requests do not count). With flashcards off both are 0: the author then writes no cards
and no `## Cards` section, and the lint refuses a card. `save` releases no card
with flashcards off, a page setting applied at that `save` included (a round prepared with cards
keeps them sealed in its kit and they are never released; a warning gives the count), so `close`
writes no Anki file; the deck and its reviews are left as they are. Flashcards are therefore
content-neutral (`prepared_round.md` §8): a prepared round stands when they are turned off or on. With
`under_the_hood` off the plan's `under_the_hood` is false in every round, and a basis question
drawn then has `note_if_skipped: false` (no note even when the author skips it). With
`basis_questions` off nothing is drawn and no item is marked `basis_candidate`; what is owed stays
owed, and the next eligible round after they are turned on makes it up. `settings` and `init`
print `extras`: `{"flashcards", "cards_per_round", "card_caps", "listening", "under_the_hood", "basis_questions"}`
as they take effect (`start` does not, so its output never names basis questions).
`extras_set_at` is when an extra was last set (setup, a chat, the page: `page_state.md` §7.1).

Cards to rewrite (#106, `deck.md` §5): when the learner's deck has suspended cards (the deck
card's `suspended` holds the reason, `flagged` or `source_changed`), the plan carries
`cards_rewrite` (absent otherwise, and with flashcards off): at most 6, each `{fact, reason,
tags}`; the author writes each again as `<!-- card: rewrite -->` under `## Cards`, marked
`update: yes` (`standards_cards_rewrite.md`, Rewrites). A rewrite is an update of its fact key (#105):
its key counts as known for the lint, `save` releases it with `update: true` (counted in
`updated`) and its round in `card_facts`, and the deck page's merge restarts the card as new and
clears its flag and suspension.

Basis questions (ADR 0017, `standards.md` rule 14): the plan carries `basis_question`, null or
`{"why", "how"}`, and marks the items that may become it `basis_candidate` (its focused questions
without a drill or a gap to retest). One function (`basis_question_eligible`) decides whether a
round may have one: a candidate, and the last recorded round did not ask one (never two rounds in
a row). An eligible round has one for certain while one is owed (`why` `make_up`), else with
chance 0.2 (`chance`), drawn from the plan's own random generator after everything else, so a
seed (`--seed`) gives the same plan and the rest of the plan is the same with or without it. What
is owed is read from the sessions' `basis` records in order (`basis_owed`): a `chance` round the
author skipped owes one (at most 2 owed), a `make_up` asked pays one back, a `make_up` skipped
still owes it. Nothing the learner sees says so: `start` prints counts only and the stem is
unannounced. `save` records it on the session as `basis: {"why", "asked"}` (the plan's `why`;
`asked` true when the item with `basis: yes` in its header was graded) and on that item as
`basis: true`; a basis question not answered well (below 4, or a misconception) opens a gap on
the item's own topic, source `graded`, unless the examiner wrote one there.

The learner's date (issue #84): every date the engine records (a round's, a gap's, a due
date, the three-day rest, sessions per week) is the learner's local date, never the sandbox's.
A job's date is fixed once, when the job is opened (`open`, `start`, `init`), and noted in
`work.json` (`started`); every later command of the job reads it, so a job that crosses
midnight dates its start, its save and its session document the same. When the job is opened
the date is, in order: `--today` (the learner's local date, which the assistant takes from the
message timestamp the app provides), else the date at the UTC offset (`--utc-offset H`, else
`profile.utc_offset`: hours from UTC, a whole or decimal number from -12 to 14: Los Angeles -8,
Delhi 5.5) at `start --at` or now, else, for `start` in an open job, the job's date, else the
sandbox's date (UTC), as before. The learner is never asked. `utc_offset` is null until set:
`open` and `start` record a `--utc-offset` that differs from the profile's (`utc_offset_recorded`;
the ledger joins the publish set, and the change, like any to `utc_offset`, leaves the prepared
round standing: `prepared_round.md` §8); `init` takes it in its profile and `settings --profile '{"utc_offset": H}'`
sets it too; anything else is refused. It dates the jobs that have no timestamp to go by, such
as overnight preparation (`prepare_only.md` §1).

`profile.library` (issue #245): where the learner keeps the index of a library of their own, a
repository of theirs as `owner/name` or a folder's absolute path; null: none. `settings
--profile '{"library": …}'` sets it (a GitHub address is cut to `owner/name`; anything else is
refused), `start` prints it, and the examiner brings the index into the work folder
(`evidence_library.md`). It leaves the prepared round standing (`prepared_round.md` §8).

`config.websites` (#597): the last site check's record (host names and counts; null: never
checked), written only by `websites --result` (`commands/websites.md`).
`config.websites_reminder` false: the learner declined that setup for good.
Both keep the prepared round.

`profile.tools` (issue #439): what the page's **Your tools** tab lists that the page cannot see
for itself, the learner's scheduled tasks: `{"tasks": [{"name": "Overnight preparation", "when":
"daily 03:10", "what": "prepares the next round", "needs_mac": false}]}`; null: none. `name` and
`when` are one line of text (at most 80 characters), `what` one line or empty (at most 300),
`needs_mac` true when the task runs on the learner's own computer (false when left out); at most
20 tasks, no other key. `settings --profile '{"tools": {"tasks": […]}}'` sets it (and `init` takes
it in its profile); the value given replaces the one before (`{"tasks": []}` or null clears it),
and anything out of that shape is refused. It leaves the prepared round standing (`prepared_round.md` §8).

Round mix: `mcqs` (0–10), `focused` (0–6) and `case` (true/false); at least one item. A new
learner starts with one focused question and the case (about 35 minutes; `session_minutes`
35); a ledger that has no mix of its own keeps three MCQs and the case.
`round_set_at` marks the last change of the mix (setup, a chat `settings` change, or a page
setting applied). The learner can also change the mix on their page; the page stores it as its
own settings document, `cme/prefs` (`page_state.md` §7.1), and the next round applies it.
