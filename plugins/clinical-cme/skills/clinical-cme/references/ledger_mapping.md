# Moving a ledger to a two-level blueprint

The mapping file and the maintainer's `apply-mapping`, used once when a ledger with history moves
to a two-level blueprint. Section numbers are those of the old single `state_schema.md` (now an
index of these files), kept so that pointers stay stable; a § without a file name is a section of
this file.

## 9. Moving a ledger to a two-level blueprint: the mapping file

A ledger with history moves to a two-level blueprint once: set the blueprint
(`settings --work W --blueprint FILE`), then, in the same job, apply the mapping with the
maintainer's tool, `python3 maintain.py apply-mapping --work W --mapping FILE [--check]`
(`--check` first to see what it would do), and publish the job at once (`publish`, or the
page's save): the mapping is not a step of the job, so a rebase would not apply it again.
`maintain.py` is in the skill's source repository and does not ship: only ledgers from before
the two-level default (issue #82) ever needed it, and since issue #135 a round never runs it. It
moved those ledgers onto the two-level default (`templates/blueprint.json`): its mapping folds the retired ids into their successors (`PULM-06` into
`CARD-08`, `EMRG-01` into `RHEUM-04`, and, for a ledger that had them, `GEN-01`/`GEN-02` into
`PERIOP-01`/`PERIOP-02`) and sends each past item to the sub-topic it tested. A learner who
added topics or areas of their own (a `PERIOP` area, say) merges them into the new file before
it is set: `settings --blueprint` replaces the whole blueprint. Each past question goes to the
sub-topic it actually tested; sub-topics never tested start as new; a disease keeps its due
date. It goes through the publish set like any change: never edit the ledger by hand.

The mapping file is JSON:

```json
{"name": "blueprint v2",
 "items": [{"session": "S0029", "type": "focused", "topic": "CARD-02", "to": "CARD-03c"},
           {"session": "S0031", "type": "mcq", "topic": "HEME-02", "to": "HEME-02c", "stem": "platelets 11"},
           {"session": "S0018", "type": "mcq", "topic": "PULM-06", "to": "CARD-08"}],
 "gaps": [{"topic": "CARD-05", "to": "CARD-12b"}, {"gap": "G0012", "to": "ID-11a"}],
 "topics": [{"topic": "PULM-06", "to": "CARD-08"}]}
```

or a markdown table with the columns `Session`, `Item`, `Recorded under` and `Goes to` (others,
such as "What it asked", are ignored; a `Stem` column is read as `stem`). A `Session` cell may
list several sessions (`S0018, S0022`); `gap` in it maps the open gap on the topic recorded
under; `topic` retires that topic into the one it goes to. The first id in `Goes to` is the
target, so `CARD-02d (touches CARD-10b)` reads as `CARD-02d` and `stays GEN-10` as `GEN-10`.

- `items`: one recorded item each, found by `session`, `type` (`mcq`, `focused`, `case`) and
  `topic`, the topic it was recorded under. Two items of one type on one topic in a session
  need `stem` (words of its stem) or `n` (1, 2, … in the session's order). `to` is a sub-topic
  (the item gets it, and its topic becomes the sub-topic's disease) or a topic (the disease
  only, no sub-topic). An item moved to another disease keeps where it was recorded as
  `recorded_under`; the session's `topics`, `why` and `case` follow its items. Scores, coding
  and the topic records' schedules are not changed. Items the file does not name stay on their
  disease with no sub-topic.
- `gaps`: an open gap by `gap` (its id) or `topic`, to a sub-topic or a topic. Where several
  open gaps land on one topic they are merged into one (the ledger keeps one per topic): the
  texts joined, every source, the earliest opening; it awaits its retest if any of them did,
  and keeps the id of the gap that was already on that topic (`merged` lists the others).
- `topics`: a topic retired from the blueprint, folded into another: the items and the open
  gap still on it go there (disease only), its position notes too, and its record becomes the
  other's when that has none (otherwise it is dropped and the other keeps its due date).
- A topic that receives items and has no record yet gets one built from them (rounds, last
  date, last score), on the step and due date of the topic its latest item came from
  (`new_records`).
- **Frozen rounds.** A round with an item the mapping moved, or whose undo record held a topic
  the mapping changed, can no longer be applied again: its undo record is emptied and marked
  `frozen` with the date. Its scores can no longer be set by the learner (`override --scores`
  is refused, as for a round before the last review); a gap closed or a stop said on one of its
  topics applies outright (`spacing.md` §4). `frozen` lists them.
- Refused, with nothing changed: while a round awaits its reflection; when the blueprint has no
  sub-topics; for a mapping already applied (the same file, by `sha256`); and whenever any
  entry does not resolve (every problem is named at once). `not_in_blueprint` lists topic
  records left outside the blueprint, or on a topic the blueprint marks retired, to fold into
  another with a further mapping (a retired topic is never planned, so its record would
  otherwise wait unused).
- A learner's mapping is learner data: it is never committed to the skill's repository.
