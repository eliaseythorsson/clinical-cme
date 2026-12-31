# The grading form

What the examiner fills in after grading (`round.json`, §2) and the round record `save` writes.
The reflection form and applying a round again are in `reflection_form.md` (§3, §3.1). Read
when the form `cme.py` printed is unclear. Section numbers are those of the old single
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
   "rubric": [{"id": "Q2.1", "element": "the decision: …", "step": "…", "limits": [{"id": "…", "on": "…", "near": "…", "claim": "…", "source_line": "…"}],
               "mark": null, "quote": "", "note": "", "cause": null, "asks": null, "without": "", "aside": ""}],
   "mastery": null, "confidence": null,
   "coding": {"art": {"DG": null, "PR": null, "DDX": null, "TEST": null, "META": null, "MGMT": null}, "errors": []}}],
 "gaps": [], "resolved": [], "key_learning": [], "grade_changes": [], "errata": [], "reading": [], "listening": [],
 "figures": []}
```

- Filled in from the key header (rule 9): `key`, `type`, `topic`, `label`, `aspect`, `retests`;
  the case's rubric elements carry their `stage`. From the ledger, under `given` (read, not
  edited): `depth` (`spacing.md` §4.2) and `positions` (`standards_positions.md` rule 12), as `answer` printed them,
  `record` (the learner's record on the topic, `feedback_live.md` §4.3) and `basis` on the round's basis question (`standards.md` rule 14).
  From the plan: `drill` with its `code` when the item carries one; `pending_errata_logged:
  "all"` when errata are pending. `listening` only with listening on, `figures` only with figures on.
- The rubric is the author's rubric block (`standards.md` rule 9), one element per line, `id`
  numbered down the block as the kit's prepared blocks are (rule 8), each to be marked `hit`,
  `partial` or `missed` with the learner's words in `quote` and a miss's `cause` (as a wrong
  MCQ's, `coding_cause.md`), **before** the draft (`grading.md` §2.1): `draft` refuses while a
  mark, a cause, what a mark down has to say (`asks`, `without`) or an MCQ's `correct` is blank, and
  `answer` prints, under `form`, the `draft` part to give it. A key without a block (a round written before rubric
  blocks) gets an empty list and `answer` names it under `rubric_missing`: mark the rubric the
  key or the kit holds, as before.
- `save` stops, recording nothing, while a `mastery`, an MCQ's `correct` or the drill's
  `result` is still blank. A blank `confidence` means the learner gave none; ART and IDEA
  scores left blank are dropped (a focused question scores only the domains it tested; the
  case is warned about). It warns when a rubric element is not marked, when one marked hit or
  partial has no `quote`, when more elements count as missed or partial than the item has error records
  (one per element, `coding.md` §3), or when one set aside still costs something. The marks stay in
  `record.json` (`limits` as ids); the ledger keeps the coding.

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
  that, as written, did not ask about the gap's decision point.
- **Missing or malformed headers.** If an item names a key that has no header, or its header
  lacks a field, has a misspelt one, a line that is not `field: value`, an unknown `type` or
  `aspect`, or an id used twice, `save` stops with `"ok": false` and one `error` that lists
  every problem by file, key and field ("sealed_questions.md, key Q2: 'aspect' is missing").
  Nothing is recorded. Correct the header in the sealed file and run `save` again. A problem
  in a header that no item names is only a warning.
- `python3 cme.py keys <folder> [--plan PLAN]` runs the same check on sealed files before a
  round is played, and prints no content (`commands/keys.md`). `finish-prepare` runs it on a round prepared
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
  "gaps": [{"topic": "RENAL-02", "gap": "Precise description incl. still-unresolved prior parts", "source": "graded",
            "note": {"had": "You took …", "right": "It is …", "point": "②"}}],
  "resolved": [{"topic": "CARD-03", "note": "What was closed this time"}],
  "key_learning": ["One-line teaching points"],
  "selection_reasons": {"RENAL-02": "repeat", "CARD-03": "new"},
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
- `note` of a gap: what the learner believed or did (`had`) and what is `right`, a plain sentence
  each to the learner, and the number of its `point`. The page keeps it as
  a past misconception with the item it came from; `item` only for a gap on a topic no item was
  on. Without one `save` warns and the page shows nothing; facts alone need none.
- `retests` on an item: the id of the open gap the item was written to test. The author
  copies it from the plan's `retest_gap.id` into the item's key header, and `save` carries it
  into the record. It belongs only on an item that asked about the gap's decision point. It is
  the only way a gap closes (`spacing.md` §4); `save` warns when a topic with an open gap was tested and
  no item carries it.
- `mastery` per item: as the form's `_form` says.
- Focused questions need `aspect` (`diagnosis`, `interpretation`, `testing`, `management`,
  `disposition`, `prevention` or `prognosis`), `stem_summary`, and `coding` with ART for the
  domains they tested only, no `idea` (`coding.md` §5). `case` (the compact
  description) is for the full case only; omit it in a round without one.
- Every item needs a `coding` block (`coding.md`); a perfect item has ART scores
  and an empty `errors` list. `save` prints `warnings` for anything missing; fix and re-run.
- `pending_errata_logged: "all"` whenever `start` reported pending errata; `save` prints
  `errata_to_log` (full text) for part B.
- Times are never typed: `save` and `close` fill `started_at`, `ended_at`, `minutes` and
  `timing` from the round's clock (`round_clock.md` §6.2). A round recorded without a work folder may carry its
  own per-part timestamps instead, `"stamps": [{"what": "start", "at": "<ISO time>"}, {"what":
  "sent:questions", "at": "…"}, {"what": "answer:questions", "at": "…"}, …]` (the names of `round_clock.md` §6.2),
  from which the same figures are computed. With only `started_at` and `ended_at` the minutes
  are their difference, without `timing`, and no duration at all beyond 180 minutes.
- `reading`: the pointers of the feedback's Further reading section (`feedback_guide.md` §2
  E), at most two: the blueprint ID of the topic each serves (one of this round's), the title,
  the document's own http(s) link, the section to read, the minutes and the one-line reason.
  An empty list when the feedback gave none. `save` moves the list into the session document
  as its `reading` list (the ledger and `record.json` never hold it) and leaves out a pointer
  that is not complete, or a third one, with a warning naming what to correct.
- `listening`: the picks of the feedback's Listening section (`listening.md`), one entry per
  pick: `{"key": "Q2.1", "why": "the one-line reason"}`, `key` the pick's focus. `save` completes
  each from the picks `listen-match` kept for the round (`listening_picks.json`): the blueprint
  ID, the `link` (the any-app link, or the episode's own page), the show, the title, the minutes
  (null when the feed gives none) and, when the pick has them, `apple` (its Apple Podcasts
  page), `focus`, `fit` and `on` (how well it fitted and where its entity was found), `segment`
  (true: one part of the episode) and `doubt`. An entry may carry those itself. An empty list
  when none was given; no key at all with listening off. `save` moves the list into the
  session document as its `listening` list (`record.json` never holds it; the ledger keeps each
  as a case, `state_layout.md`), and
  leaves out a pick that is not complete, an item's thirteenth or the same episode twice, with a
  warning naming what to correct.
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
  `cards_per_round` (the gap cards kept first; one card, one fact) is left out with a
  warning. Each released card: `fact` (the fact key `<subject>/<context>/<what>`;
  a statement's key `<subject>/<setting>` only on a card released before #664),
  `item` (key id), `type`, `topic`, `subtopic`, `tags`, `context`, `cloze` (one blank, `{{c1::…}}`,
  since #664; an older statement's up to six, each reviewed as its own sibling card), `replaces` (only on a card
  split from a statement: the statement's key, which the deck lays to rest), `source` and `date` (those the checker verified the fact against, not the
  author's), `guideline` (the cited guideline tag, or null for none), `status` (always `verified`),
  `from_gap` (the item retested a gap, or the round opened one on its topic: queued first; `gap`:
  the retested gap's id), `session`, `released`, `update` (true: it rewrites the learner's card
  with that fact key, one set aside too, which keeps its key and restarts as new in the deck; #105), `requested`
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
- Omit `reflection`: the first save is provisional. `save` can be run again in the same job: it undoes the round and records it again (`reflection_form.md` §3.1).
