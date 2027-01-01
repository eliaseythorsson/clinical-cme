# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""clinical-cme v8.16.0 state engine (standard library only, Python 3.8+).

The assistant runs it as `python3 <skill>/scripts/cme.py <command>`: that file only calls main
(main.py). The engine is this package, one module per part, as the module map below lists.

The learner's scheduling memory is ONE JSON document, the ledger (state.json); each round also
has a session document, and the page file (data/page.json) holds exactly what the learner's
page may show. The engine never talks to a store or to any assistant tool: the assistant reads
the learner's store into a local folder (the store copy; see references/store.md), opens a work
folder on it, and from then on every command takes only that work folder, `--work W`.

Every command that writes puts its files into the publish set, W/publish/ (store paths:
data/state.json, data/sessions/…), and prints the whole set as `files` ({"as": store path,
"path": local file}, in write order, the ledger last) with `publish`, the path of its manifest
W/publish.json ({"version": the store version read, "files": […]}). The assistant publishes
whatever the set lists; it is cumulative, so a failed publish is covered by the next one.

A job is one work folder. The commands, what each takes and prints, and the files of the work
folder are tabled once, in COMMANDS, MAINTENANCE_COMMANDS and WORK_FILES (tables.py): the repo's
`maintain.py command-table` and `maintain.py file-table` print them as references/commands.md
(§6, with a file per command in references/commands/) and references/work_folder.md (§6.1) hold
them. A round in short: start → present → answer
(which writes the grading form, round.json) → save → answer --part reflection (the reflection
form) → close.

The learner's date: `open`, `start` and `init` fix the job's date, from `--today YYYY-MM-DD`
(before the command; the learner's local date), else profile.utc_offset, else UTC, and note it in
work.json; every later command of the job reads it there (a `--today` given to it still wins).
"""

# Module map: the package's modules in import order, each importing only from those above it
# (tests/test_module_map.py), then under each the sections it holds, in order (each opens with
# a `# ----…` line of its title), and after `->` the commands whose handlers (`cmd_<name>`) a
# section holds: a command's handler sits in the section it belongs to. main.py, last, builds the
# parser and dispatches. The maintainer's tools (the pasted tables, blueprint-md, central-checks,
# apply-mapping) are not here: they are the repo's maintain.py. The same test keeps this map and
# the modules in step; why the engine is a package and how its modules were cut: ADR 0024.
#
#   library_format.py
#     the library's files
#     what a document is, and its links
#     folding text
#     the full-text index's words
#     a row
#     the line
#     the database's columns
#     topic cards
#     confirmations
#   claims_format.py
#     a claim's fields
#     the entry check
#     the bank's files
#     readings
#     links
#     a submission
#     standing
#     what a round may do
#     a bank newer than this engine
#     reading again
#   constants.py
#     the defaults and the constants
#   spacing.py
#     the spacing policy (issue #194)
#   layout.py
#     store layout, fast path
#     where the cards live (ADR 0042)
#   utilities.py
#     utilities
#   subjects.py
#     the subject list
#   usage.py
#     usage: full or economy (issue #93, ADR 0015)
#   readings.py
#     two readings of a figure (#840)
#     what a teaching sentence states (ADR 0051)
#   bank_place.py
#     the learner's own claims bank: its place (ADR 0044)
#   claims_links.py
#     linked claims
#   signatures.py
#     an entry on a claim (#775, #841)
#   bank_start.py
#     a bank for every learner (#842)
#   podcasts.py
#     podcast shows (issues #211, #238)
#   blueprint.py
#     blueprint
#   scheduling.py
#     scheduling
#     sub-topics (issue #81)
#     status
#     nearness in the blueprint (issue #198)
#   hidden_retests.py
#     hidden retests (issue #755)
#   misconceptions.py
#     past misconceptions (ADR 0042)
#     the blueprint as the page shows it
#   ledger.py
#     engine stamp and ledger format (issues #83, #136)
#     the ledger's shape and the load step (issue #83)
#     cards an older engine sent elsewhere (ADR 0042)
#   themed_blocks.py
#     themed blocks (ADR 0003)
#   page.py
#     the page file
#   work.py
#     the work folder
#   round_text.py
#     round text: present, part A, extras, page upgrade
#   rubric.py
#     what an element asks for, and whether it counts
#   keys.py
#     structured keys
#   tables.py
#     the command and file tables
#   store.py
#     the commit step (issue #85)
#     the store: recognise, publish, rebase (issue #57)
#   websites.py
#     the websites (issue #597) -> websites
#   network.py
#     the network log (issue #670) -> network
#   record.py
#     record
#     a round in the ledger: record, amend, undo
#     position notes (issue #75)
#     what the learner sets themselves -> override
#   old_gaps.py
#     notes for old gaps (ADR 0042) -> misconceptions
#   guidelines.py
#     guideline tags (issue #90)
#   card_readings.py
#     a card's second reading (#773)
#   cards.py
#     cards (rule 13; issue #102, ADR 0017)
#     cards the learner asks for (#109) -> request-card
#     cards waiting for a signature (#711)
#     cards marked UNSIGNED (#756)
#     the deck (#104, ADR 0017)
#     reviews feed back (#106, ADR 0017)
#     changed sources (#108, ADR 0017) -> tag-checks
#   lint.py
#     the lint of a written round
#   mending.py
#     who mends a fault (ADR 0051)
#     a sentence narrowed or taken out
#   rulings.py
#     what the checker rules on (issue #940)
#   round_items.py
#     what belongs to an item (#926)
#     what a revision leaves as it was
#   feedback_text.py
#     the feedback as sent: parts, repeats, points
#   listen.py
#     the listening picks (issues #238, #751) -> listen-match
#     what the learner said of an episode (issue #751)
#   evidence.py
#     the evidence indexes (issue #243)
#     the ladder (issue #273) -> evidence-match
#     confirmed rows (issue #267) -> evidence-confirm
#     topic cards (issue #272) -> topic-cards
#     papers worth adding (issue #277)
#   bank_merge.py
#     what a round adds, merged into the bank
#   claims_signing.py
#     the owner's signatures (issue #427)
#   claims_bundle.py
#     the bank's bundle (issue #801)
#   bank_own.py
#     a round and the learner's own bank (ADR 0044)
#   bank_move.py
#     the claims bank as a whole (ADR 0044) -> bank
#   claims_offer.py
#     the best claims of a sub-topic
#   claims.py
#     the plan's claims (issue #401) -> claims
#   claims_cues.py
#     the words that limit an action
#   claims_index.py
#     the bank's index (issue #801)
#   claims_limits.py
#     the words of a demand
#     the claims that limit a demand
#     other text that names what a demand asks for
#     whether a text tells its reader to do something
#   claims_search.py
#     a search's words
#     the claims found
#     what a round gets -> claims-search
#   advice.py
#     what is listed of a kit
#   claims_checks.py
#     the three checks (issue #404)
#   asides.py
#     what was set aside, in the round's other texts
#   concept.py
#     how it reaches the learner (#930)
#     which concepts the learner has had (#931)
#   claims_used.py
#     what a round took from the whole bank (issue #803)
#   claims_wanted.py
#     subjects the bank lacks (issue #805) -> claims-wanted
#   clock.py
#     the round's clock (issue #47) -> sent
#     a round's usage (issue #669) -> usage-note
#   send_back.py
#     what came back (#926)
#   plan.py
#     the plan of a round (issue #85: in three parts)
#   prepared.py
#     prepared round (drafted ahead) -> prepare, finish-prepare, present
#   claims_disputes.py
#     what a dispute teaches the bank (issue #942)
#   start.py
#     open and start: neutral status and first message -> start
#   stats.py
#     stats -> stats
#   settings.py
#     review, position, snooze, settings, theme -> review, position, snooze, settings, theme
#   init.py
#     init, blueprint export, validate -> init, blueprint-export, validate
#   backfill.py
#     cards from past rounds (#110) -> backfill, finish-backfill
#   forms.py
#     the grading and reflection forms
#     the learner's record (issue #715)
#     the claims that limit an element (issue #938)
#   demands.py
#     what a round asks for (issue #939) -> keys
#   draft.py
#     the draft: prepared text by the marks -> draft
#   testing.py
#     testing mode: verify, testing-note -> verify, testing-note
#   round_commands.py
#     the round's commands: answer, save, close -> answer, save, close
#   logs.py
#     logs: addendum, review-doc; rebuild-page, import -> addendum, rebuild-page, import, review-doc
#     the review's reading files -> review-files
#   main.py
#     open and publish, which run steps again (issue #57) -> open, publish
#     the round's turns (scripts/turn.py) -> turn
#     main
