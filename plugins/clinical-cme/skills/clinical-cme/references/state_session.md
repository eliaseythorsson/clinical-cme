# The ledger: a session entry

One entry of the ledger's `sessions` (§1.2); the whole layout is in `state_layout.md` §1.
Section numbers continue those of the old `state_schema.md` (now an index);
a § without a file name is in this file.

## 1.2 A session entry

A session entry:

```json
{"id": "S0021", "date": "2026-10-26", "started_at": "…", "ended_at": "…", "minutes": 41, "reading_minutes": null,
 "timing": {"answering": 22.5, "waiting": 6.0, "reading": 12.5, "idle_cut": 48.0},
 "title": "Confusion after a marathon — exercise-associated hyponatraemia", "summary": "…", "tags": ["RENAL-02", "…"],
 "topics": ["RENAL-02", "CARD-03", "TOX-03", "NEURO-01"], "format": "unfolding", "mcqs": 3, "mcq_correct": 2, "focused": 1, "score": 3.4,
 "items": [{"type": "case", "topic": "RENAL-02", "mastery": 3.5, "confidence": "unsure",
            "coding": {"art": {"DG": 2, "PR": 1, "DDX": 1, "TEST": 2, "META": 0, "MGMT": 1}, "idea": {"I": 2, "D": 1, "E": 1, "A": 0},
                       "errors": [{"element": "…", "stage": 1, "category": "synthesis", "art_domain": "DDX",
                                   "bias": ["premature_closure"], "bias_evidence": "the learner's words", "severity": "critical", "confidence": "sure"}]}},
           {"type": "mcq", "topic": "CARD-03", "mastery": 5, "confidence": "sure", "correct": true, "retests": "G0004", "stem": "…", "coding": {"errors": []}},
           {"type": "focused", "topic": "HEME-04", "mastery": 3, "confidence": "unsure", "aspect": "management", "stem": "…",
            "coding": {"art": {"MGMT": 1}, "errors": [{"element": "…", "category": "knowledge", "knowledge_type": "numeric", "art_domain": "MGMT", "severity": "important"}]}}],
 "why": {"RENAL-02": "repeat", "CARD-03": "gap"}, "self_performance": 3, "self_comfort": {"RENAL-02": 5},
 "reflection": {"solid": "…", "gaps": "…", "skipped": false}, "key_learning": ["…"],
 "case": {"topic": "RENAL-02", "patient": "34M", "setting": "ED", "presentation": "…", "diagnosis": "…", "twist": "…"},
 "grade_changes": [{"item": "Case stage 2", "topic": "RENAL-02", "from": 3, "to": 3.5, "outcome": "both_defensible", "fault": "claim"}],
 "drill": null, "errata": ["E0003"],
 "undo": {"topics": {"RENAL-02": {"was": {"step": 2, "due": "2026-10-20", "mastery": 3, "last": "2026-10-05", "attempts": 1},
                                  "row": true, "gap": [0, {"id": "G0003", "topic": "RENAL-02", "gap": "…"}], "in": [{"gap": "…", "source": "graded"}]},
                     "HEME-04": {"new": true}},
          "ratings": {"RENAL": 3.0}}}
```

`minutes` is the round's active time and `timing` its parts, in minutes, measured by the
engine (`round_clock.md` §6.2): the learner `answering`, `waiting` and `reading` feedback, and
`idle_cut` (over 15 minutes counts as 15). Parts only some rounds have: `delivering` (first
piece to last), and per feedback message (`questions_feedback`, `feedback`) its wait, in
minutes from the answers: `complete` (none if pieces never ended), and `first_words` if sent
in pieces, else `whole`; `words` (not the case); `marking_seconds` (answers→draft; per
item, the first's), `composing_seconds` (draft→first piece), `writing_seconds` (draft→complete). `opening`:
the start in seconds, `asked_seconds` (the learner's message to `start`; up to 59 too long, as
the app gives the minute) and `typed_seconds` (`start` to the first message filed; prepared rounds only). A
session without `timing` (older: `minutes` from start to end, capped at 180) counts
in no median or estimate. `waits`: `round_waits.md`.
`reading_minutes`: further reading once reported in the reflection (#710).

`undo` is the round's **undo record**: only what the round changed, so that it can be taken
out and applied again (`reflection_form.md` §3.1). Per topic on which the round is still the latest: the values it
changed (`was`), `new` when it created the topic, `row` when it added a history row (`cut`: the
rows the cap dropped), `gap` when it changed the topic's open gap (the gap before it with its
place in the list, or `null` for none), `resolved` (how many resolved entries it added), and its
own input on the topic (`in`: the gaps written on it; `notes`: partly resolved notes).
`ratings`: the comfort ratings before it, per domain it changed. Recording a later round on a
topic takes the topic out of the earlier round's record (the record changes, the log does not).
A session recorded by 5.0 or earlier has none (it may have `steps_before`, each topic's step before
the round); `partial: true` marks a record built for such a round. An item
whose score the learner set carries `"mastery": 4, "graded": 2, "set_by": "learner"`: `mastery`
is the learner's score, `graded` the examiner's; its `grade_changes` entry is
`{"item": "Q2", "topic": "CARD-03", "from": 2, "to": 4, "outcome": "learner_set", "examiner": 2,
"learner": 4, "date": "…", "note": "…"}`. A session in which the learner closed a gap lists it
in `learner_closed_gaps` (`[{"id": "G0006", "topic": "HEME-04"}]`; `"stop": true` when the
learner's stop closed it). A round on which the learner stopped a topic lists it in `stops`
(`[{"topic": "CARD-03", "date": "…", "item": "Q2"}]`; `"outright": true` when no round of the
period was the latest on the topic, `spacing.md` §4) and the stop's score is a learner-set score whose
`grade_changes` entry has `"stop": true`; the topic carries `"stopped": "<date>"` until it is
tested again (the undo record's `added` lists keys the round put on a topic, taken off again
when it is undone). A `resolved` entry without
`closed_by` was closed by a retest; `"closed_by": "cards"` (with `"reason": "carried by cards"`)
was closed by the fact-gap pass (#205), and undoing a round never takes it out.

A session saved by 5.0 whose reflection is pending also carries `_snapshot` and `_round` (the
whole tables before it, and the round as recorded): `close` puts the tables back and applies
the round with the reflection, once, writing the entry in the current shape; `save` of the next
session drops them and marks the reflection skipped.

`usage`, optional: the round's usage record (`state_usage.md` §1.3). `pair` on an item: for
`stats` only.

Teaching points are the `key_learning` lines, identified as `<id>.<n>` (`S0021.2`).
