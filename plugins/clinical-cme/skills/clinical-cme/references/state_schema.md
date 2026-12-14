# State, round JSON, reflection JSON and spacing rules: the index

The ledger (`data/state.json`) is the learner's scheduling memory: one JSON document, read to a
file and written from a file (`publishing.md`). Change it only through `scripts/cme.py`.

What used to be this one file is split, one file per section, each read whole when it is needed;
the section numbers are kept, so `state_layout.md` §1 is the old §1. Never read all of them in a
round: the forms `cme.py` prints say what a step needs, and `SKILL.md` says which file to open.

| § | File | What it holds | Read when |
|---|---|---|---|
| 1 | `state_layout.md` | The ledger's layout, field by field (schema 4) | A field of the ledger is unclear |
| 2–3 | `round_forms.md` | The grading form (`round.json`), the round record, the reflection form (`reflection.json`), applying a round again (§3.1) | A form `cme.py` printed is unclear |
| 4–5 | `spacing.md` | Spacing rules: the ladder, blocks and themes (§4.1), evidence depth (§4.2), the spacing policy (§4.3), the caps (§5) | Spacing, blocks or the theme |
| 6 | `commands.md` | Every command, what it reads, writes and prints (generated table) | A command's options or output |
| 6.1–6.2 | `work_folder.md` | The work folder's files (generated table); the round's clock, pace and hint | A work file or the round's clock |
| 7 | `page_state.md` | The page file (`data/page.json`) and the page settings (`cme/prefs`, §7.1) | The page or its settings |
| 8 | `prepared_round.md` | The prepared round (`data/prepared.json`) | Whether a prepared round stands |
| 9 | `ledger_mapping.md` | Moving a ledger to a two-level blueprint: the mapping file | Only for that move (maintainer) |
| 10 | `guideline_records.md` | Guideline tags and their check records (`data/guidelines.json`) | Guideline tags or checks |

## 1. State layout

In `state_layout.md` §1.

## 2. The grading form and the round record

In `round_forms.md` §2.

## 3. The reflection form

In `round_forms.md` §3.

## 4. Spacing rules

In `spacing.md` §4.

## 5. Caps that keep the state small

In `spacing.md` §5.

## 6. Commands

In `commands.md` §6; the work folder (§6.1) and the round's clock (§6.2) in `work_folder.md`.

## 7. The page

In `page_state.md` §7.

## 8. The prepared round

In `prepared_round.md` §8.

## 9. Moving a ledger to a two-level blueprint

In `ledger_mapping.md` §9.

## 10. Guideline tags and their check records

In `guideline_records.md` §10.
