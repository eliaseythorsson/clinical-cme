# The prepared round

The round written ahead (`data/prepared.json`): what it holds, and what keeps it standing or sets
it aside. Section numbers are those of the old single `state_schema.md` (now an index of these
files), kept so that pointers stay stable; a § without a file name is a section of this file.

## 8. The prepared round (`data/prepared.json`)

```json
{"v": 3, "gen": 23, "made": "2026-11-20", "session_id": "S0023",
 "counts": {"mcqs": 2, "focused": 1, "case": 1},
 "has": ["questions", "case", "kit_questions", "kit_case"], "payload": "",
 "packed": "<compressed, base64>"}
```

Written by `finish-prepare` after a close; `packed` holds the next round's plan and everything
written for it: the sealed short questions and the sealed case (keys, results bank,
verification lists, `present` blocks), the two feedback kits, the two evidence files from
the check and, as the learner will read it, the Under the hood explanation (rule 17; `has` does not
name it, and no file a round opens holds it before `save`), packed so that nobody reads
them by accident: they are in the learner's own store. `{"v": 1, "empty": true}` means
there is none, and the file always exists. `payload` is empty since `v` 3: an engine before it would mark an
optional action as one that counts, and takes such a round for none; this one reads both forms. With `claims_first`, `claims` packs the round's claims
and readings as written to `data/claims/` (`store.md` §1); an emptied round keeps it, so a
preparation of the same round id keeps them (issue #522). This section is the one place that says when a
prepared round is kept and when it is set aside; other files point here.

**Who empties it.** Every command that changes what the next round would contain writes the
empty document: `save` (a round was recorded), `review`, `theme`, `init`, and `settings` when it
changes a setting of the second group below. `close` (the reflection) normally comes before
the next round is prepared and leaves the file alone; a reflection that arrives after a round
was prepared moves the generation (below), so that round is no longer used.

**Settings: two groups.** `settings` prints `prepared`: `{"kept": true, "why": …}` or
`{"kept": false, "changed": […], "why": …}`, where `changed` names the settings that set it
aside. What counts is the values that changed, not the keys that were sent; `listening` and
`podcast_sources` count as they take effect (on, and no shows named, in a ledger without them).

| Group | Settings | Prepared round |
|---|---|---|
| Cannot change what a round contains | config: `claims_reread` (which bank claims a later preparation reads again), `testing`, `spotify`, `reminders`, `prepare_task`, `prepare_ahead`, `helpers`, `show_coding`, `target_sessions_per_week`, `review_interval_days`, `guideline_sweeps`, `claims_signing` (the owner's signing page, issue #427: its signatures are read when a round is prepared), `unsigned_cards` (#756: which waiting cards a save releases), `claims_bank`, `websites`, `websites_reminder`, `cards_per_round`, `flashcards` (a round's cards only add to it: turned off, it keeps them sealed) (and `round_set_at`, `usage_set_at`, `extras_set_at`, `spacing_preset_set_at`, `set_by_learner` on their own: what they change shows in the settings they decide); profile: `display_name`, `onboarded_at`, the display labels `journey_label` and `aim_tags` (and `journey_set_at`, `aim_set_at` on their own), `utc_offset`, `library`, `tools`. Also `snooze`. | kept, untouched; the next `start` uses it and puts today's `testing`, `helpers`, `prepare_ahead` and `show_coding` into its plan |
| Can change the plan, the items or the feedback notes | everything else, including any setting not listed above: the mix (`mcqs`, `focused`, `case`, `other_round`; only when it changes the round that is next), `session_minutes`, `case_format`, `item_order`, `feedback_depth`, `evidence_ladder`, `claims_first`, `intervals_days`, `spacing_preset`, `spacing`, `new_topics_per_round`, `lab_units`, `blood_gas_units`, `guideline_region`, `resource_preferences`, `listening`, `figures`, `usage` (the evidence check; the settings its preset decides are compared as they take effect); every other profile field (the paragraphs `journey` and `aim`, from a chat or from the page; `specialty`, `subspecialty`, `practice_setting`, `goals`, `strengths`, `weaknesses`, `domain_self_ratings`, `domain_emphasis`, `notes`, `podcast_sources`); a blueprint that differs from the current one | set aside (emptied), and the output says which setting did it |

**The generation it is tied to.** `gen` counts every write of the ledger, also a change of the
first group. A prepared round is therefore tied to `content_gen`: the generation of the last
change that could alter a round. The ledger holds `content_gen` only while it differs from
`gen` (after changes of the first group); without it, it is `gen`. Every command counts a write
through one function (`bump_gen`), which either moves both or leaves `content_gen` behind, so
the prepared round's `gen` is compared with `content_gen` and nothing has to be restamped.

`start` uses it only when all of this holds, and otherwise plans afresh (`--no-prepared` leaves
it alone for one round):

- the round mix in force is the mix it was written for (see below), and no one-off option
  (`--mcqs`, `--focused`, `--no-case`, `--domain`, `--no-new`, …) was given;
- the ledger is the one it was made from (`content_gen` and `next_id` unchanged: no round,
  review, theme change or settings change of the second group since);
- it is for this round of the block (`spacing.md` §4);
- it is at most 30 days old;
- none of its topics was tested today.

**Page mix against prepared mix.** The mix in force is the ledger's after the page's document
(`page_state.md` §7.1) has been applied, whether in this `start` or earlier. When the prepared round was written
for another mix, the learner's latest choice wins: the prepared round is set aside
(`prepared.why`: "the round mix changed"), the round is planned for the mix in force, and
`start` prints `round_mix`: `used`, `prepared` (the two mixes), `source` (`page` when this
`start` applied the page's mix, else `settings`) and `say`, the sentence for the opening line.
`prepare` plans with a page mix that is waiting, so a round prepared after the learner changed
the page is written for it.

The plan is made as of the day after the close, so everything in it is due by any later day.
Whatever part a prepared round lacks (`prepared.ready` lists what it has) is written at the
session, from the same plan, while the learner answers the part that is there.
