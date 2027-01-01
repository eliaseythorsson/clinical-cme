# The ledger: state layout

The ledger (`data/state.json`) is the learner's scheduling memory: one JSON document, read to a
file and written from a file (`publishing.md`). Change it only through `scripts/cme.py`. This file
holds its layout, field by field. Section numbers are those of the old single `state_schema.md`
(now an index of these files), kept so that pointers stay stable; a § without a file name is a
section of this file.

## 1. State layout (schema 4)

```json
{
  "schema": 4, "skill_version": "7.1.0", "ledger_format": 1, "gen": 21, "content_gen": 20, "created": "2026-10-08", "updated": "2026-10-26", "next_id": "S0022",
  "profile": {"display_name": "Dr A", "specialty": "Internal medicine",
              "subspecialty": null, "practice_setting": ["University hospital, inpatient"],
              "journey": "Hospitalist for eight years; I run the take alone at night …",
              "journey_set_at": "2026-10-08T09:12:00Z", "journey_label": "attending",
              "aim": "Stay current, and make the specialist's call when nobody is there to ask.",
              "aim_set_at": "2026-10-08T09:12:00Z", "aim_tags": ["keep up to date"],
              "strengths": ["…"], "weaknesses": ["…"], "goals": [],
              "domain_self_ratings": {"CARD": 3.8}, "domain_emphasis": {"GEN": 1.5},
              "notes": "free text", "onboarded_at": "2026-10-08",
              "podcast_sources": {"trusted": ["The Curbsiders"], "avoid": []}, "utc_offset": null,
              "library": null, "tools": null},
  "config": {"session_minutes": 35, "mcqs": 0, "focused": 2, "case": false, "other_round": {"mcqs": 0, "focused": 0, "case": true}, "case_format": "unfolding",
             "round_set_at": "2026-10-08T09:12:00Z",
             "feedback_depth": "detailed", "evidence_ladder": true, "claims_bank": null, "claims_first": false, "claims_reread": true, "claims_signing": null, "signing_reminder_days": null, "signed_only": false, "unsigned_cards": false, "target_sessions_per_week": 3, "review_interval_days": 42,
             "intervals_days": [1, 3, 7, 16, 35, 90], "spacing_preset": "wide", "spacing_preset_set_at": null,
             "new_topics_per_round": 1,
             "lab_units": "SI", "blood_gas_units": "mmHg", "guideline_region": "International",
             "item_order": "mcqs_first", "helpers": true, "prepare_ahead": true,
             "show_coding": true, "reminders": false, "listening": true, "spotify": false, "figures": true,
             "flashcards": true, "cards_per_round": 40, "under_the_hood": true, "basis_questions": true, "extras_set_at": null,
             "usage": "full", "usage_set_at": null, "set_by_learner": ["mcqs", "focused", "case"],
             "resource_preferences": {"free_only": false, "formats": ["guidelines"]}},
  "review": {"last": null, "next_due": "2026-11-19", "period_start": "2026-10-08"},
  "blueprint": {"CARD": {"name": "Cardiology", "weight": 1.0,
                         "topics": {"CARD-01": "Acute coronary syndrome", "CARD-03": "Atrial fibrillation"},
                         "subtopics": {"CARD-03": {"CARD-03a": {"label": "Stroke prevention decision",
                                                                "points": ["…"], "aspects": {"management": 1.0}}}}}},
  "topics": {"RENAL-02": {"domain": "RENAL", "label": "Hyponatraemia / hypernatraemia",
                          "last": "2026-10-26", "attempts": 4, "mastery": 3.5, "step": 3, "due": "2026-11-11",
                          "comfort": 5, "calibration": "aligned",
                          "history": [["2026-10-26", 3.5, 5, "aligned"]]}},
  "gaps": [{"id": "G0007", "topic": "RENAL-02", "gap": "re-testable description", "self": null,
            "source": ["graded"], "date": "2026-10-26", "opened": "2026-09-17", "last_retested": null,
            "subtopic": "RENAL-02b", "origin": {"session": "S0021", "item": "Q2", "subtopic": "RENAL-02b", "had": "…", "right": "…", "point": "②"}}],
  "resolved": [{"id": "G0004", "topic": "CARD-03", "note": "…", "opened": "…", "resolved": "…", "partial": false},
               {"id": "G0006", "topic": "HEME-04", "note": "…", "opened": "…", "resolved": "…", "partial": false,
                "closed_by": "learner", "learner_note": "…", "session": "S0021"}],
  "block": {"theme": "GI", "round": 4, "length": 12, "started": "2026-10-12", "last": "2026-10-26",
            "chosen": "auto", "reason": "Gastroenterology & Hepatology: nothing tested yet, not yet a theme"},
  "blocks": [{"theme": "CARD", "started": "2026-09-01", "last": "2026-10-09", "round": 12, "length": 12, "chosen": "auto"}],
  "sessions": [ { "…one entry per session of the current review period (full coding)…" } ],
  "previous": [ { "…sessions of the previous period, compact coding…" } ],
  "agg": { "…all-time counters: sessions, items, errors by category/type/step/severity/bias, ART, IDEA, calibration, Brier, drills, disputes, overrides (scores and gaps the learner set)…" },
  "reviews": [{"date": "…", "doc": "reviews/2026-11-20", "headline": "…", "change_plan": ["…"]}],
  "drills": [{"code": "bias:premature_closure", "description": "…", "rate": 0.33, "set": "…", "until": "…"}],
  "errata": [], "pending_errata": [], "teaching_point_checks": {}, "unreflected": null,
  "positions": [{"id": "P0001", "topic": "CARD-03", "point": "the one decision point, in a few words",
                 "text": "what the learner holds, in their own words", "set": "2026-10-26", "confirmed": "2026-10-26",
                 "session": "S0021", "from": "reflection", "reopened": null}]
}
```

`skill_version` is the **engine stamp**: the version of the skill whose engine last wrote the
ledger, set on every write; information only (recovery, support). `ledger_format` is the
**ledger format** (ADR 0021): a whole number, set on every write to the writing engine's
`LEDGER_FORMAT`, that decides who may write the ledger. An engine never writes a ledger of a
newer format than its own: every command that would (`start` and `prepare` too) stops with
nothing written and says "update the plugin to continue"; `open` reports it as `newer_version`
(`ledger`: the stamp, `format`, `this`, `this_format`, `say`), and read-only requests work as
usual (`store.md` §6). A ledger from a newer release of the same format is written as usual. A
ledger without a format (written before 8.0), or with one that is not a whole number, is format 0
and is written as the current format. The format goes up whenever a release adds something an
older writer would leave wrong (a top-level field, an upgrade step, a change to the card shape;
`tests/test_ledger_format.py` keeps the snapshot).

`guidelines_gen`: the generation of the guideline tags' check records last written
(`guideline_records.md` §10): a job with an older copy does not publish over them. `concepts_gen`: so
for `data/concepts.json`.

`applied_steps` (kept only once a command has written it) lists the tokens of the latest
writing steps (up to 64), from which a rebase reads which of a job's steps the store already holds (ADR 0010).

`origin` (a gap's, open or closed; ADR 0042): the item it came from, what the learner believed and
what is right (`round_forms.md` §2), for the page's past misconceptions; `overruled` in place of the
note once the learner's version stands. `past_notes`: the origins of gaps no longer listed.

`deck` (page store, `deck.md`): `{"home", "url", "sessions", "owed", "due", "as_of"}`: where the cards
live (`page` or `own`; absent with a `url`: `own`), the link of a deck page of its own, the rounds
whose card files were sent (the last 60), those not sent yet, and about how many cards were due at
the last summary read; `cards_on_page`: since when they live in the main page, and the page they
were moved from. Also (`deck.md` §5), once a summary was read: `review` (`struggling`, `suspended`, `recall`:
{topic: [reviews, recalled]}, `recall_days`), `rewrite` (the cards to rewrite, the plan's `cards_rewrite`: `fact`, `reason`, `tags`. Reasons
`suggested`, `claim_doubt`: `deck.md` §5, §7. `flagged`: flagged wrong on the deck page, refreshed from each summary. Reason `source_changed`
(#108; a folder store has a `deck` holding only this list): the card's guideline moved on, written
by `finish-prepare` and `tag-checks --results` from the check records (the tag superseded, or
changed with its `since` after the card's `checked`), lifted when the finding is withdrawn,
and kept whatever the summary says; these also carry `session` (the round of the version set
aside), `guideline`, `now` (the tag cited now), `status`, `since`, `topic` and `subtopic`. Any
update `save` releases ends its card's `source_changed` entry), `rewrite_sent`
({fact key: round} for rewrites released and not yet taken in by the deck page: the plan leaves
them out until the summary's `merged` lists that round) and `struggled` ({fact key: {`lapses`, `gap`,
`date`}}: the candidate gap each struggling card had), `pulled` ({fact key: {`lapses`, `topic`,
`date`, and for the card that moved its topic `due`, the date set, and `attempts`, the topic's
attempts then}}: the struggling cards whose struggle pulled their topic back, #197) and `flagged` ({fact key: the round whose
close first saw the card flagged wrong, or `earlier`}: the cards flagged now; from it `close`
counts the cards flagged since the last close, `deck.flagged_new`, for testing mode, #114),
`suggested` ({fact key: {`text`, `on`, `tags`, `topic`, `subtopic`}}: the learner's suggestions
waiting for a plan), `suggest_done` ({fact key: text}: those handed to an author already),
`suggest_replies` ({fact key: {`text`, `on`, `reason`, `session`}}: the answers to those not taken
up, sent until the summary no longer lists the suggestion) and `replies_sent`, `deleted` (the fact keys the learner deleted, `deck.md` §3). The page file shows it as `deck` (`page_state.md` §7):
the link, the counts and recall by topic tested, never a fact key or a gap. `suspended` (#108,
only while there are some): the suspensions for a changed source last sent to the deck
(`<deck id>@<round>`), so that `save` knows whether a close has a list to send (`deck_suspend`).

`card_facts` (kept from the first `save` that releases a card, any store; issue #105): the
fact-key index, `{"<fact key>": ["<round id>", …]}`: every card released so far
and the rounds that released it (an update adds its round), so preparation never reads the deck: the
plan gives the author the keys by subject, and the lint and `save` refuse a known
key on a card not marked `update: yes` (rule 13). Keys only: never a card's text. The cards from past rounds (#110,
`backfill.md`) are listed under the round `backfill`.

`card_backfill` (once the cards from past rounds were made, #110): `{"date", "items", "cards", "job"}`
(`job`: the job that made them, the only one that may run `finish-backfill` again); while it is
there `backfill` makes no more.

`fact_gap_pass` (once the open fact-only gaps were turned into cards, #205, `backfill.md`):
`{"date", "job", "cards", "closed": [the gaps closed, each as it was open, with its topic's
`label`], "kept": fact-only gaps left open, "shown": the round whose close listed them, or null}`;
while it is there `backfill --gaps` makes no more. Its cards are listed under the round
`backfill-gaps`.

`claims_secret` (from the first round prepared with `claims_first`, issue #422): 64 random hex
digits, made once (by `claims`, kept in `W/work.json` until `finish-prepare` puts it here) and
never changed. A round's readings of bank claims name the round by the HMAC/SHA-256 of its id
under this secret (its first 32 hex digits): the bank counts a round's reading once, and nobody
without the secret can tell whose round it was. Private: never in the bank, printed or on the
page; only the learner's own export (a full backup) holds it.

`network` (#670): the network log, the sites jobs fetched (`commands/network.md`).

`listening` (#751): `cases`, the episodes given, each with its focus, fit and the learner's
verdict (`commands/testing-note.md`).

`cards_waiting`: held back for a signature or its wording (`commands/close.md`); `cards_unsigned`: released on a
figure nobody has signed; `cards_reread`: on a figure to be read a second time; `figure_forms`: what rounds read of figures in bank claims, a digest until two agree (#840); `cards_to_sign`: released on claims nobody has signed (`deck.md` §7).
`blueprint_file`: the digest of `data/blueprint.json`. `claims_wanted`: `commands/claims-wanted.md`. `claims_links`: links disputes made (#942).

`cards` (kept from the first `save` that releases a card citing a guideline, issue #108;
`standards_cards.md` rule 13): `{"cites": {<fact key>: {"guideline", "checked", "session",
"topic", "subtopic", "tags"}}}`: per released card that names a guideline, the tag and the day
its round was prepared (when its checker verified it), so a guideline check can find the cards
that rest on it (they go on `deck.rewrite` with reason `source_changed`, above). Content-neutral.

**The load step** (issue #83). Every command reads the ledger through one step
(`make_current`, `cme_engine/ledger.py`): it checks the ledger (schema 4, the fields no ledger
was ever without, written by an engine of 7.0 or later), runs the named **upgrade steps** in
order (`UPGRADES`: `set_by_learner`; each a no-op afterwards), fills
everything the ledger lacks from its **declared shape** (`LEDGER_SHAPE`, `DEFAULT_CONFIG`,
`DEFAULT_PROFILE`), and stamps the engine version. Reading is not a write (`gen` stays); what
was filled is stored with the next write. A ledger stamped by a newer engine is filled for
reading only: no upgrade step runs and its stamp stays, so writing it is still refused. A
ledger from before 7.0 (`OLDEST_READ`: no engine stamp, or an older one, and no ledger format)
is refused by every command, `open` and `validate` included, in one line, and never written
(issue #135): a release from 7.0 to 8.8 still reads it and saves it in a form this one reads. How
an older or odd value reads, once, there: a missing setting reads as its default, except that
a ledger without a session length gets 20 minutes; a null count reads as 0 and a null switch as
off, except `listening`, which is on unless false (`CONFIG_NULL`); an empty review interval,
spacing intervals, region or specialty reads as the default. The records of history (sessions,
topics, gaps, blocks) are read as they were written. `schema` stays 4: an older engine meeting a
higher schema would refuse to read the ledger at all, where the stamp lets it read and not
write. `validate` checks a ledger against the declared shape and names the upgrade steps the
stored ledger still needs (`upgrades`).

`positions` are the learner's **position notes** (`standards_positions.md` rule 12): each on one decision
point of a topic, in the learner's words, kept when they stopped the topic (`spacing.md` §4, "The learner's
stop"); `from` is where it was said (`reflection` or `override`). A note is in force until the
learner drops it (`position --drop`), a review drops it, or `POSITION_LAPSE_DAYS` (182) pass
after `confirmed` (the day it was set or last kept at a review); a lapsed note leaves the
ledger at the next write that touches notes. `reopened` is the day the examiner raised a
changed guideline on it once more; it is not raised again. A ledger without `positions` has none.

**Blueprint, one or two levels** (issue #81). An area (`blueprint.<code>`) has `name`,
`weight` and `topics` ({id: label}); the topic is the **disease**, the unit that is scheduled.
A two-level blueprint adds `subtopics`: per topic, its sub-topics in order, each with `label`,
optional `points` (the author's list of decision points to draw on; not scheduled) and
optional `aspects` ({aspect: importance}, the weights of `weight_from_text`). A topic without
sub-topics, and a blueprint without any, work exactly as before. A topic whose label is marked
`(retired)` (`(retired: now RHEUM-04a)`) stays only so that ledgers which tested it still
resolve its id: it is never planned, as new, due or a gap retest. In a two-level blueprint an
area's `weight` is its share of new material, divided among its diseases (`new_topic_weights`);
in a one-level blueprint each topic carries its area's weight, as before. The ledger keeps its own copy
of the blueprint, set at `init` and changed only by `settings --blueprint`: a new default in
`templates/` never reaches an existing ledger by itself (`ledger_mapping.md` §9). In markdown a sub-topic is a
bullet indented under its topic, starting with its id, with `(aspects: management high,
testing low)` at the end where known; a decision point is a bullet indented under its
sub-topic, without an id. A JSON blueprint may nest them (`"CARD-03": {"label": "…",
"subtopics": {"CARD-03a": "…"}}`); the ledger keeps the flat shape above, to which `init` and
`settings --blueprint` bring a nested one. Nothing is stored per sub-topic:
what each has had is counted from the items that name it (`spacing.md` §4, "Sub-topics"). An item and a
gap name theirs as `subtopic`; an item moved by a mapping keeps the topic it was recorded under
as `recorded_under` (`ledger_mapping.md` §9); `mappings` lists the mappings applied (`date`, `name`, `sha256`,
counts, `merged`).

The fields of `config` and `profile` (the round mix, order, region, usage, spacing preset, the
learner's paragraphs and date, the extras): `state_settings.md` §1.1. A session entry (`sessions`,
its `timing` and `undo` record): `state_session.md` §1.2.
