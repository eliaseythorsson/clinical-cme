# State, round JSON, reflection JSON and spacing rules: the index

The ledger (`data/state.json`) is the learner's scheduling memory: one JSON document, read to a
file and written from a file (`publishing.md`). Change it only through `scripts/cme.py`.

What used to be this one file is split, one file per section, each read whole when it is needed;
the section numbers are kept, so `state_layout.md` §1 is the old §1. Never read all of them in a
round: the forms `cme.py` prints say what a step needs, and `SKILL.md` says which file to open.

| § | File | What it holds | Read when |
|---|---|---|---|
| 1 | `state_layout.md` | The ledger's layout (schema 4) and its top-level fields | A field of the ledger is unclear |
| 1.1 | `state_settings.md` | The fields of `config` and `profile` | A setting or the profile |
| 1.2 | `state_session.md` | A session entry | A field of a session |
| 1.3 | `state_usage.md` | A round's usage record (`usage`) | A session's `usage` |
| 1.3 | `state_usage_prepared.md` | What preparing the round cost: by helper, why it was sent back, the page text (`usage.prepared`) | A field of `usage.prepared` |
| 2 | `round_forms.md` | The grading form (`round.json`) and the round record | The grading form `cme.py` printed is unclear |
| 3 | `reflection_form.md` | The reflection form (`reflection.json`), applying a round again (§3.1) | The reflection form is unclear |
| 4–5 | `spacing.md` | Spacing rules: the ladder, evidence depth (§4.2), the caps (§5) | How a topic's level and due date move |
| 4.1 | `spacing_theme.md` | Blocks and themes | A block or the theme |
| 4.3 | `spacing_policy.md` | The spacing policy and its settings | A spacing setting or preset |
| 6 | `commands.md`, `commands/<command>.md` | Every command's options (generated list); what one command reads, writes and prints, a file each (generated) | A command's options; one command |
| 6.1 | `work_folder.md` | The work folder's files (generated table) | A work file |
| 6.2 | `round_clock.md` | The round's clock, the learner's pace and the hint | The round's clock |
| 6.2 | `round_waits.md` | The waits of a round by name (`timing.waits`, `timing.waits_outside`) | A field of `waits` |
| 7 | `page_state.md` | The page file (`data/page.json`) and the page settings (`cme/prefs`, §7.1) | The page or its settings |
| 8 | `prepared_round.md` | The prepared round (`data/prepared.json`) | Whether a prepared round stands |
| 9 | `ledger_mapping.md` | Moving a ledger to a two-level blueprint: the mapping file | Only for that move (maintainer) |
| 10 | `guideline_records.md` | Guideline tags and their check records (`data/guidelines.json`) | Guideline tags or checks |

## 1. State layout

In `state_layout.md` §1; settings and the profile in `state_settings.md` §1.1, a session entry in
`state_session.md` §1.2, its usage record in `state_usage.md` §1.3.

## 2. The grading form and the round record

In `round_forms.md` §2.

## 3. The reflection form

In `reflection_form.md` §3.

## 4. Spacing rules

In `spacing.md` §4.

## 5. Caps that keep the state small

In `spacing.md` §5.

## 6. Commands

The options in `commands.md` §6, each command in `commands/<command>.md`; the work folder in `work_folder.md` §6.1, the round's clock in `round_clock.md` §6.2.

## 7. The page

In `page_state.md` §7.

## 8. The prepared round

In `prepared_round.md` §8.

## 9. Moving a ledger to a two-level blueprint

In `ledger_mapping.md` §9.

## 10. Guideline tags and their check records

In `guideline_records.md` §10.
