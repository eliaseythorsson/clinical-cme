# The reflection form

What the examiner fills in after the reflection (`reflection.json`, §3) and applying a round
again (§3.1). Read when the form `cme.py` printed is unclear. The grading form is in
`round_forms.md`. Section numbers are those of the old single `state_schema.md` (now an index of
these files), kept so that pointers stay stable; a § without a file name is a section of this file.

## 3. The reflection form (`reflection.json`, input to `close`)

When the reflection arrives, `answer --part reflection` writes the **reflection form** (only if
there is no `reflection.json` yet): `_form` with how to fill it, the round's items (`round`:
key id where known, type, topic, label, for matching what the learner names) and the shape of
each list entry; then the fields to fill. `close` takes `_form` off, and drops blanks (a null
comfort rating or performance, an empty position note). The reflection no longer asks for
minutes of further reading (#710); a `reading_minutes` left in an older form is still recorded.

```json
{"topic_comfort": {"RENAL-02": 5, "CARD-03": 4}, "performance": 3,
 "solid": "the learner's words", "gaps": "the learner's words", "skipped": false,
 "self_gaps": [{"topic": "ENDO-04", "gap": "Adrenal crisis management (self-reported)", "source": "self",
                "domain": "ENDO", "label": "Adrenal insufficiency / crisis"}],
 "grade_changes": [{"item": "Case stage 2", "topic": "RENAL-02", "from": 3, "to": 3.5, "outcome": "both_defensible", "fault": "neither"}],
 "items": [{"type": "case", "topic": "RENAL-02", "mastery": 3.5}],
 "learner_scores": [{"item": "Q2", "type": "mcq", "topic": "CARD-03", "score": 4, "note": "the learner's words"}],
 "learner_closed_gaps": [{"gap": "G0007", "note": "the learner's words"}],
 "learner_stops": [{"item": "Q3", "type": "focused", "topic": "HEME-04", "score": 5,
                    "position": {"point": "the one decision point", "text": "the learner's words"}}],
 "podcast_sources": {"trusted": ["The Curbsiders"], "avoid": []}}
```

`podcast_sources` is in the form only while the learner has not been asked (`listening.ask_sources`).

- `self_gaps` map each shaky area to a blueprint ID; an untested topic is created (or pulled
  forward) to within seven days. If no ID fits, make one in the blueprint's style and say so.
- `items` carries any score changed after a dispute (matched by `type` and `topic`, and by `item`, its key id, where
  two are alike: told apart only in the job that saved the round; later neither score changes, and the
  dispute goes in part B); the coding of a changed item may be updated the same way (`"coding": {…}` replaces it).
- `learner_scores`: a score the learner sets themselves ("record it as 4"; `disputes.md`
  §1), matched by topic, and by `item` (its key id) or `type` where the round has two items on the topic. `item` is also
  the name used in the log. Applied after `items`, so `graded` is the examiner's final score.
  Not a dispute: do not add a `grade_changes` entry for it, `close` writes one (`learner_set`).
- `learner_closed_gaps`: gaps the learner asks to close, by id (`{"gap": "G0007"}`) or by topic
  (`{"topic": "RENAL-02"}`, also for a gap this round opened). `close` stops with an error,
  writing nothing, when a named item or gap does not exist.
- `learner_stops`: "I know this, stop bringing it back" (`disputes.md` §2), matched
  like `learner_scores`. `score` is optional (5 when the learner names none); `position`
  optional (`point` and `text`, both needed). `close` records the score as a learner-set score
  marked `stop`, closes every open gap on the topic and schedules it at the longest interval
  (`spacing.md` §4), and keeps the note in `positions`.
- `podcast_sources`: only when the learner named shows to trust or to avoid in reply to the
  one-time question of the Listening section (`listening.md`); `close` writes it to
  the profile. Leave the key out otherwise: `close` then notes that the question was asked.
  A later change is a settings change (`requests.md` §1).
- `{"skipped": true}` records the round without a reflection.

### 3.1 Applying a round again

A round is recorded once, by `save`. Every later change to it is one step: the round is undone
(its session entry, its count in `agg`, and what its undo record says it changed) and applied
again with the amended input, by the same code that recorded it. That step is `save` run again
(from the new `round.json`), `close` (the round with its reflection, disputes, learner-set
scores and closed gaps), `close` run again after a correction (from the round as it stood
before the reflection, `close_from.json`), and `override` after the close (the round as its
session entry holds it, with the learner's score, closed gap or stop). So:

- **The same result whenever it is said.** A score the learner sets, a gap the learner
  closes, or a stop, gives exactly the same schedule in the reflection and after the close.
- **Only the latest round on a topic is applied again.** If the topic has been tested since
  (it is in a later round's undo record), the round's record changes and the topic keeps the
  schedule the later round gave it; so do comfort ratings a later round changed.
- Applied again with the same input, a round gives the same ledger: `save` twice and `close`
  twice are the same as once (the second run counts as the same write, `gen` included, when
  nothing was written in between). An erratum is logged once: the same erratum given again is
  found already logged. The round keeps its block and the ids of the gaps it opened.
- `close` cannot run again once `override` has changed the round: the further change goes in
  with `override`.
- A round recorded by 5.0 or earlier has no undo record: applied again (`override`), its topics start
  from `steps_before` and the history row before it, and its gaps, resolved gaps and comfort
  ratings stay as they are.
