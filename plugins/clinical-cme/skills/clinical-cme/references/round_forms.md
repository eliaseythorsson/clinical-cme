# The grading form and the reflection form

What the examiner fills in after grading (`round.json`, §2) and after the reflection
(`reflection.json`, §3), the round record `save` writes, and applying a round again (§3.1). Read
when a form `cme.py` printed is unclear. Section numbers are those of the old single
`state_schema.md` (now an index of these files), kept so that pointers stay stable; a § without a
file name is a section of this file.

## 2. The grading form (`round.json`) and the round record

The examiner does not write `round.json` from nothing. Once a part's answers are in, `answer`
writes the **grading form** into it: one entry per key id of that part, with everything the
author and the ledger already know filled in, and blanks for what only grading decides. The
case's entry is added when its last answer is in, beside the short questions' as graded; a form
never overwrites what was filled in. The form carries its own instructions and the allowed
codes, from the engine's lists, in `_form` (`how`, `codes`, `shapes`); `save` takes it off.

```json
{"_form": {"how": ["…"], "codes": {"confidence": ["sure", "unsure", "guess", "…"], "art": {"DG": "0-2, …"}, "…": "…"},
           "shapes": {"error": {"…": "…"}, "gap": {"…": "…"}, "…": "…"}},
 "items": [
  {"key": "Q2", "type": "focused", "topic": "HEME-04", "label": "Anticoagulation reversal", "aspect": "management",
   "given": {"depth": {"level": 2, "name": "studies", "in_a_row": 1}},
   "rubric": [{"id": "Q2.1", "element": "the decision: …", "mark": null, "quote": "", "note": ""},
              {"id": "Q2.2", "element": "the decisive reason: …", "mark": null, "quote": "", "note": ""}],
   "mastery": null, "confidence": null,
   "coding": {"art": {"DG": null, "PR": null, "DDX": null, "TEST": null, "META": null, "MGMT": null}, "errors": []}}],
 "gaps": [], "resolved": [], "key_learning": [], "grade_changes": [], "errata": [], "reading": [], "listening": [],
 "figures": []}
```

- Filled in from the key header (rule 9): `key`, `type`, `topic`, `label`, `aspect`, `retests`;
  the case's rubric elements carry their `stage`. From the ledger, under `given` (read, not
  edited): `depth` (`spacing.md` §4.2) and `positions` (`standards_positions.md` rule 12), as `answer` printed them,
  and `basis` on the round's basis question (`standards.md` rule 14).
  From the plan: `drill` with its `code` when the item carries one; `pending_errata_logged:
  "all"` when errata are pending. `listening` only with listening on, `figures` only with figures on.
- The rubric is the author's rubric block (`standards.md` rule 9), one element per line, `id`
  numbered down the block as the kit's prepared blocks are (rule 8), each to be marked `hit`,
  `partial` or `missed` with the learner's words in `quote`, **before** the draft
  (`grading.md` §2.1): `draft` refuses while a mark or an MCQ's `correct` is blank, and
  `answer` prints, under `form`, the `draft` part to give it. A key without a block (a round written before rubric
  blocks) gets an empty list and `answer` names it under `rubric_missing`: mark the rubric the
  key or the kit holds, as before.
- `save` stops, recording nothing, while a `mastery`, an MCQ's `correct` or the drill's
  `result` is still blank. A blank `confidence` means the learner gave none; ART and IDEA
  scores left blank are dropped (a focused question scores only the domains it tested; the
  case is warned about). It warns when a rubric element is not marked, when one marked hit or
  partial has no `quote`, or when more elements
  are missed or partial than the item has error records (one per element,
  `coding.md` §3). The marks stay in `record.json`; the ledger keeps the coding.

What `save` fills in, and from where:

| Field | From |
|---|---|
| per item: `type`, `topic`, `label`, `domain`, `stem_summary`, `aspect`, `retests`, `basis` | the item's key header |
| `basis` (`why`) | the plan's `basis_question`, when it has one |
| `case` (the compact description) | the header `<!-- key: case -->`, when the case was graded |
| `selection_reasons` | each graded header's `reason` (`new_in_domain` is recorded as `new`) |
| `case_format` | `plan.json` in the work folder |
| `log_id`, `date` | the ledger's next session ID; today |
| `title` | the case's "presentation — diagnosis"; without a case, the first stem summary |
| `tags` | the topics tested |
| `summary` | the first two `key_learning` lines |

- Only items the learner answered go into `items`. A header without an item is listed under
  `keys.not_graded` in the `save` output and is not recorded (a case the learner stopped
  before stays due).
- A field the examiner does write wins over the header and is listed under `keys.overridden`
  ("Q2.aspect"). Use it only to correct the author: for example `"retests": null` on an item
  that, as written, did not ask about the gap's decision point. A better `title`, `summary` or
  `tags` can always be given.
- **Missing or malformed headers.** If an item names a key that has no header, or its header
  lacks a field, has a misspelt one, a line that is not `field: value`, an unknown `type` or
  `aspect`, or an id used twice, `save` stops with `"ok": false` and one `error` that lists
  every problem by file, key and field ("sealed_questions.md, key Q2: 'aspect' is missing").
  Nothing is recorded. Correct the header in the sealed file and run `save` again. A problem
  in a header that no item names is only a warning.
- `python3 cme.py keys <folder> [--plan PLAN]` runs the same check on sealed files before a
  round is played, and prints no content (`commands.md` §6). `finish-prepare` runs it on a round prepared
  ahead and stashes nothing while a header is missing or malformed, so a prepared round does
  not fail at `save`. The fields are tabulated once, in `standards.md` rule 9.

The round record, as `save` writes it to `record.json`. A
`round.json` written out in full like this, with no `key` on its items, is recorded as it is:

```json
{
  "date": "2026-10-26", "started_at": "2026-10-26T08:00:00Z", "ended_at": "2026-10-26T09:29:00Z", "minutes": 41,
  "timing": {"answering": 22.5, "waiting": 6.0, "reading": 12.5, "idle_cut": 48.0},
  "case_format": "unfolding", "log_id": "S0021",
  "items": [
    {"type": "case", "topic": "RENAL-02", "label": "Hyponatraemia", "domain": "RENAL", "mastery": 3, "confidence": "unsure",
     "coding": {"art": {"DG": 2, "PR": 1, "DDX": 1, "TEST": 2, "META": 0, "MGMT": 1}, "idea": {"I": 2, "D": 1, "E": 1, "A": 0},
                "errors": [{"element": "…", "stage": 1, "category": "synthesis", "knowledge_type": null, "art_domain": "DDX",
                            "bias": ["premature_closure"], "bias_evidence": "'clearly dry from the run'", "severity": "critical", "confidence": "sure"}]}},
    {"type": "mcq", "topic": "ID-06", "mastery": 1, "correct": false, "confidence": "guess", "retests": "G0005",
     "stem_summary": "First CDI episode, outpatient, choice of agent",
     "coding": {"errors": [{"element": "…", "category": "knowledge", "knowledge_type": "outdated", "severity": "important"}]}},
    {"type": "focused", "topic": "HEME-04", "mastery": 3, "confidence": "unsure", "aspect": "management",
     "stem_summary": "Warfarin, INR 9, minor gum bleeding, what now",
     "coding": {"art": {"MGMT": 1}, "errors": [{"element": "…", "category": "knowledge", "knowledge_type": "numeric",
                                                "art_domain": "MGMT", "severity": "important"}]}}
  ],
  "gaps": [{"topic": "RENAL-02", "gap": "Precise description incl. still-unresolved prior parts", "source": "graded"}],
  "resolved": [{"topic": "CARD-03", "note": "What was closed this time"}],
  "key_learning": ["One-line teaching points"],
  "selection_reasons": {"RENAL-02": "due", "CARD-03": "new"},
  "title": "presentation — diagnosis or main point (≤ 90 chars)",
  "summary": "One or two sentences on the main teaching.",
  "tags": ["RENAL-02", "CARD-03", "hyponatraemia", "premature-closure"],
  "case": {"patient": "34M", "setting": "ED", "presentation": "confusion after a marathon",
           "diagnosis": "exercise-associated hyponatraemia", "twist": "looked hypovolaemic"},
  "grade_changes": [], "drill": {"code": "bias:premature_closure", "result": "fell_for"},
  "errata": [{"corrects": "S0012", "point": "…", "correction": "…", "source": "…"}],
  "pending_errata_logged": "all"
}
```

- `source` of a gap: `graded`, `transfer`, `misconception` or `self`; `deck` for a candidate gap
  the close opened from a struggling card (#106, `deck.md` §5), which also carries the card's `fact`.
- `retests` on an item: the id of the open gap the item was written to test. The author
  copies it from the plan's `retest_gap.id` into the item's key header, and `save` carries it
  into the record. It belongs only on an item that asked about the gap's decision point. It is
  the only way a gap closes (`spacing.md` §4); `save` warns when a topic with an open gap was tested and
  no item carries it.
- `mastery` per item: cases 0–5 from the rubric; focused questions 0–5 from their table
  (`feedback_guide.md` §2 B2); MCQs typically 4–5 if correct with sound reasoning, 3 if correct
  with flawed reasoning, 1–2 if wrong.
- Focused questions need `aspect` (`diagnosis`, `interpretation`, `testing`, `management`,
  `disposition`, `prevention` or `prognosis`), `stem_summary`, and `coding` with ART for the
  domains they tested only, no `idea` (`coding.md` §5). `case` (the compact
  description) is for the full case only; omit it in a round without one.
- Every item needs a `coding` block (`coding.md`); a perfect item has ART scores
  and an empty `errors` list. `save` prints `warnings` for anything missing; fix and re-run.
- `pending_errata_logged: "all"` whenever `start` reported pending errata; `save` prints
  `errata_to_log` (full text) for part B.
- Times are never typed: `save` and `close` fill `started_at`, `ended_at`, `minutes` and
  `timing` from the round's clock (`work_folder.md` §6.2). A round recorded without a work folder may carry its
  own per-part timestamps instead, `"stamps": [{"what": "start", "at": "<ISO time>"}, {"what":
  "sent:questions", "at": "…"}, {"what": "answer:questions", "at": "…"}, …]` (the names of `work_folder.md` §6.2),
  from which the same figures are computed. With only `started_at` and `ended_at` the minutes
  are their difference, without `timing`, and no duration at all beyond 180 minutes.
- `reading`: the pointers of the feedback's Further reading section (`feedback_guide.md` §2
  E), at most two: the blueprint ID of the topic each serves (one of this round's), the title,
  the document's own http(s) link, the section to read, the minutes and the one-line reason.
  An empty list when the feedback gave none. `save` moves the list into the session document
  as its `reading` list (the ledger and `record.json` never hold it) and leaves out a pointer
  that is not complete, or a third one, with a warning naming what to correct. The feedback
  text keeps its Further reading section as before.
- `listening`: the picks of the feedback's Listening section (`listening.md`), one entry per
  pick, up to three a round: `{"key": "Q2", "why": "the one-line reason"}`. `save` completes
  each from the picks `listen-match` wrote for the round (`listening_picks.json`): the blueprint
  ID, the `link` (the any-app link, or the episode's own page), the show, the title, the minutes
  (null when the feed gives none) and, when the pick has them, `apple` (its Apple Podcasts
  page), `rung` (`specific`, `topic` or `broad`: how close to the gap the match was) and
  `segment` (true: one part of the episode). An entry may carry those itself. An empty list
  when no item got one; no key at all with listening off. `save` moves the list into the
  session document as its `listening` list (the ledger and `record.json` never hold it), and
  leaves out a pick that is not complete, a fourth one or the same episode twice, with a
  warning naming what to correct. A session of an older version holds a Spotify episode link
  as its `link`.
- `figures`: the figure links the feedback gave (`feedback_live.md` §2, Figures), one entry
  each: the blueprint ID of the topic (one of this round's), `item` (`Q2`, `case`), `element`
  (`Q2.1`, `case.3` or `decisive`), the `finding` in a few words, the page's own http(s)
  `link`, the `source` (ending "(sign-in)" when the page needs one), `look` (one line on what to
  look at) and `found` (`kit`: prepared with the round; `search`: found by the examiner after
  the answers). An empty list when none was given; no key at all with figures off. `save` moves
  the list into the session document as its `figures` list (the ledger and `record.json` never
  hold it), adds `sign_in: true` for a source so marked, and leaves out a figure that is not
  complete, or one beyond the usage mode's caps, with a warning: Full keeps at most 3 with `found`
  `kit` and every one found after the answers; Economy keeps 1 in all, a `search` one before a
  `kit` one.
- `cards`: the round's flashcards (`standards_cards.md` rule 13; ADR 0017). They are not in
  `round.json` and the examiner writes none: `save` reads them from the kits and releases into
  the session document (its `cards` list; the ledger, `record.json` and the page file never hold
  them) only those of the items graded that the checker verified (a `verified` line in the
  part's evidence file, `evidence_check.md` §8; a card it dropped, or without a verdict, is never
  released, the latter with a warning), so a card of an item never reached (a stop, a skip) stays
  sealed; a card malformed, beyond its item's cap (the plan's `card_caps`) or beyond the round's
  `cards_per_round` (the gap cards kept first; a statement counts as one card) is left out with a
  warning. Each released card: `fact` (the fact key, or a
  statement's key `<subject>/<setting>`, #201),
  `item` (key id), `type`, `topic`, `subtopic`, `tags`, `context`, `cloze` (one to six blanks,
  `{{c1::…}}` … `{{cN::…}}`: the deck reviews each blank of a statement as its own sibling card), `source` and `date` (those the checker verified the fact against, not the
  author's), `guideline` (the cited guideline tag, or null for none), `status` (always `verified`),
  `update` (a rewrite of a card set aside, issue #108: the deck restarts the card of that fact key),
  `from_gap` (the item retested a gap, or the round opened one on its topic: queued first; `gap`:
  the retested gap's id), `session`, `released`, `update` (true: it rewrites the learner's card
  with that fact key, which keeps its key and restarts as new in the deck; #105), `requested`
  (true for a card the learner asked for in the round, `requests.md` §4: written by the examiner
  in `W/requested_cards.md`, checked and verified like the kits' cards, the fact-key rule
  included, `item` a graded key id or `round`; one asked for or verified after `save` joins at
  `close`). A card whose
  fact key the learner already has (`card_facts`, `state_layout.md` §1) and that is not an update is not released
  (a warning; `repeated` in the counts, `updated` for the updates). A rewrite of a suspended card
(#106) is an update with `item` `REWRITE` (no item, `type` null): released with the round
whatever was graded, once the checker verified it. A card from past rounds (#110, `backfill.md`)
has `item` `BACKFILL`, the round it was written from as `session`, `from_gap` false and
`backfill` true (the deck queues it behind the rounds' new cards); it sits in no session document.
`close` writes them, the
  gap's first, as an Anki-importable file (`W/anki/clinical-cme-cards-<id>.txt`: `#separator:tab`, `#html:false`,
  `#notetype:Cloze`, columns Text, Back Extra, tags and a GUID from the fact key, so a card
  imported again updates its note).
- Omit `reflection`: the first save is provisional. `save` can be run again in the same job: it undoes the round and records it again (§3.1).

## 3. The reflection form (`reflection.json`, input to `close`)

When the reflection arrives, `answer --part reflection` writes the **reflection form** (only if
there is no `reflection.json` yet): `_form` with how to fill it, the round's items (`round`:
key id where known, type, topic, label, for matching what the learner names) and the shape of
each list entry; then the fields to fill. `close` takes `_form` off, and drops blanks (a null
comfort rating, performance or reading time, an empty position note).

```json
{"topic_comfort": {"RENAL-02": 5, "CARD-03": 4}, "performance": 3,
 "solid": "the learner's words", "gaps": "the learner's words", "reading_minutes": 10, "skipped": false,
 "self_gaps": [{"topic": "ENDO-04", "gap": "Adrenal crisis management (self-reported)", "source": "self",
                "domain": "ENDO", "label": "Adrenal insufficiency / crisis"}],
 "grade_changes": [{"item": "Case stage 2", "topic": "RENAL-02", "from": 3, "to": 3.5, "outcome": "both_defensible"}],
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
- `items` carries any score changed after a dispute (matched by type and topic); the coding of a
  changed item may be updated the same way (`"coding": {…}` replaces it).
- `learner_scores`: a score the learner sets themselves ("record it as 4"; `disputes.md`
  §1), matched by topic, and by `type` where the round has two items on the topic. `item` is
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
