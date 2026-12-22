# Guideline tags and their check records

The guideline a decision point cites, as a tag, and the record of each check
(`data/guidelines.json`). Section numbers are those of the old single `state_schema.md` (now an
index of these files), kept so that pointers stay stable; a § without a file name is a section of
this file.

## 10. Guideline tags and their check records (`data/guidelines.json`)

A decision point of the blueprint (`state_layout.md` §1) ends with the guideline it rests on, in brackets:
`[ESC ACS 2023]`, or two or more separated by semicolons (`[GOLD 2027; ERS/ATS COPD
exacerbations 2017]`). Each distinct citation is a **guideline tag**, the unit that is checked:
one check of `ESC ACS 2023` covers every point that cites it (the default blueprint has 391).
The tags are a baseline (`standards.md` rule 2.4); their check records live in a store file of
their own, so that the ledger does not grow (ADR 0011):

```json
{"v": 1, "kind": "guideline_checks", "gen": 4, "region": "International", "sweep": 12, "updated": "2026-12-03",
 "records": [{"tag": "ESC ACS 2023", "last_checked": "2026-12-03", "status": "current", "superseded_by": null,
              "source": "https://…", "note": "…"},
             {"tag": "ESC HF 2021", "last_checked": "2026-12-03", "status": "superseded", "superseded_by": "ESC HF 2026",
              "source": "https://…", "note": "…"}]}
```

- `status`: `current`, `changed` (revised in place), `superseded` (by `superseded_by`) or
  `uncertain`; `since` (changed or superseded only): the day that finding was first filed.
  `changed` (`since`, `source`, `note`): an amendment found by an earlier check, kept when a later one answers
  `current` or `uncertain`, so that the review's queue below still holds it and the cards on it stay aside until rewritten.
  **A `changed` found in error is taken back** by one line, once its page is read: `Tag: <tag> | current | - |
  <the page> | finding withdrawn: <why>`, filed with `tag-checks --results`; `withdrawn` keeps the day, and no
  older record brings the finding back. A plain `current` never does. `last_checked` is the job's date when the result was filed; null or no record:
  never checked. `sweep`: the rolling sweep's share, 1/12 to 1/16 (`tag-checks --sweep`).
  `not_read` (true, only on an `uncertain` record): the checker wrote `current` with no page
  read (no source, a source that is not a URL such as `s`, `search:` or `blocked:`, or a note
  saying the page was not read), so it was filed `uncertain`, its note saying why; such a tag is
  due again at the next check, right after the never-checked tags, and a later `current` read
  from a page drops the mark (issue #579). `not_read_since`: the first day of its run of
  `not_read` filings; from the second in a row the tag is due and sorted by its date, as a tag
  read (issue #660). `region`: the guideline region the records were checked for; after the learner changes it,
  every record counts as never checked (its supersessions stay).
- **Overlay, never rewrite.** A superseded tag stays in the learner's copy of the blueprint;
  wherever the engine hands decision points to the author (the plan `prepare` writes) the
  record puts the newest guideline down the chain of supersessions in its place, and the
  sub-topic carries `guidelines`: what the records say of its tags that are not `current`. The
  round written at a session (`start`) does not read the records (the start stays as fast); its
  checker's evidence check still verifies each claim.
- **Central records** (issue #91, ADR 0013). The default blueprint's tags are checked once, in
  the plugin's repo, and shipped in `templates/guideline_checks.json` (kind
  `guideline_checks_central`): `sets.<name>` (International, Europe) each with `regions` (names
  and aliases, e.g. Europe and Iceland/Europe), `updated` and `records` as above. A learner's
  region reads a set when it is one of its `regions` (case and spacing ignored), or when written
  `<country>/<family>` and the family names a set; any other region reads International (it says
  only whether a cited edition is current; the round's evidence check still grades by the region). Wherever the
  engine reads the records (`prepare`, `finish-prepare`, `tag-checks`, `stats`) a tag's record
  is the newer by `last_checked` of the central record and the learner's own (a tie: the
  learner's), with an amendment only the older one holds (`changed`); the learner's file holds only their own checks, so a plugin update with newer
  records is never hidden by it. A tag is **covered** when the learner's blueprint cites it on a
  sub-topic that cites it in the default blueprint too (same id), or it succeeds a covered tag
  down the central chain. The maintainer keeps the file current with the repo's `maintain.py central-checks`
  (`docs/maintaining-guidelines.md` in the repo); the engine only reads it.
- **When tags are checked**, always while the next round is prepared (`preparing.md` §2, `prepare_only.md` §1),
  never while the learner waits: the tags of the decision points the next round's items rest
  on, unless their newest record is within 90 days; and a rolling sweep of ceil(N/12) of the
  other swept tags not checked within 90 days (N: the swept tags), never-checked first, then
  the oldest. The swept tags (`config.guideline_sweeps`): `custom`, the default, the tags not
  covered; `all`; `off`, none. When a
  progress review falls due within the learner's gap between rounds (7 / their target rounds a
  week, at least 7 days), the sweep is every swept tag not checked within 30 days instead, listed
  apart (`review_checks_<n>.md`) and filed after the round is stashed, so the review only
  reports it (`stats` `guidelines`; `progress_review.md`). Lists hold at most 40 tags (a large
  sweep: 30 to 40 each), one checker each.
- **Filing** (`finish-prepare` when the round is stashed, or `tag-checks --results`): each
  result's record is dated with the job's date; a superseded tag's successor gets a record of its
  own (current) unless the results say otherwise; a `current` on no page read is filed
  `uncertain` and marked `not_read` (both commands print those tags as `not_read` and count
  them as `uncertain` in `by_status`). The ledger is written with it (`guidelines_gen`
  only) as a content-neutral write: the prepared round stays. No erratum is written.
- **The review's queue** (`stats` and `tag-checks`: `guidelines.teaching_to_recheck`): per tag
  whose record (central or the learner's, the newer) is changed (or keeps `changed`) or superseded, the rounds held before its `since` with items on a
  sub-topic citing it (directly or down the chain of supersessions), and their teaching points
  not checked since (`points` null for a round of an earlier period). Derived from the records
  and the ledger whenever it is asked for, never stored, so a publish that stopped between the
  two files loses nothing. The review's guideline-change check (`review_guideline_check.md`)
  takes it first and raises an erratum only where the teaching actually differs.
- **Seed.** A store without the file starts with no records of its own (`tag_checks.records`
  "seeded" when a central set answers for its region, else "new"). The central records started
  from the checks made before issue #90 (the #82 pass, and the tags the #89 pass searched, both
  run on 2026-11-27); the tags the #89 pass did not search had no record, so the first central
  run checks them.
- **The store.** `open` finds the file by its place, bare name or content, like any store
  document. It is published before `data/prepared.json` and the ledger. A job that did not read
  it (the ledger's `guidelines_gen` is higher than any copy it has) does not check or file tags:
  `prepare` prints `tag_checks.skipped`, `tag-checks` stops. A rebase files the results again on
  the store as read then (and on the copy the job first read, kept in `steps/0/`), per tag the
  record checked last; a `finish-prepare` dropped by a rebase still files its tag checks.
