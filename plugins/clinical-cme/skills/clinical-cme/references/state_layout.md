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
  "config": {"session_minutes": 35, "mcqs": 0, "focused": 1, "case": true, "case_format": "unfolding",
             "round_set_at": "2026-10-08T09:12:00Z",
             "feedback_depth": "detailed", "evidence_ladder": true, "claims_inbox": null, "claims_first": false, "claims_reread": true, "claims_signing": null, "target_sessions_per_week": 3, "review_interval_days": 42,
             "intervals_days": [1, 3, 7, 16, 35, 90], "spacing_preset": "wide", "spacing_preset_set_at": null,
             "new_topics_per_round": 1,
             "lab_units": "SI", "blood_gas_units": "mmHg", "guideline_region": "International",
             "item_order": "mcqs_first", "helpers": true, "prepare_ahead": true,
             "show_coding": true, "reminders": false, "listening": true, "figures": true,
             "flashcards": true, "cards_per_round": 16, "under_the_hood": true, "basis_questions": true, "extras_set_at": null,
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
            "subtopic": "RENAL-02b"}],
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

`guidelines_gen` (kept only once tag checks were filed) is the generation of the guideline
tags' check records last written (`data/guidelines.json`, `guideline_records.md` §10): a job whose copy of that file is
missing or older does not publish over it.

`applied_steps` (kept only once a command has written it) lists the tokens of the latest
writing steps (up to 64: a job's id and the step's number). A rebase reads off it which of a
job's steps the store already holds (`publishing.md`, ADR 0010); nothing else reads it.

`deck` (page store, kept from the first `save` that releases cards, `deck.md`): `{"url", "sessions",
"owed", "due", "as_of"}`: the deck artifact's link (null until a close knows it), the rounds whose
card files were sent (the last 60, listed in the deck's `cards/index.json`), the rounds whose
released cards no close has sent yet (a round whose close never ran is sent by a later close),
and about how many cards were due as of the last close that read the deck's summary. With #106
(`deck.md` §5) also, once a close read a summary: `review` (`struggling`, `suspended`, `recall`:
{topic: [reviews, recalled]}, `recall_days`), `rewrite` (the cards to rewrite, the plan's `cards_rewrite`: `fact`, `reason`, `tags`. Reason
`flagged`: flagged wrong on the deck page, refreshed from each summary. Reason `source_changed`
(#108; a folder store has a `deck` holding only this list): the card's guideline moved on, written
by `finish-prepare` and `tag-checks --results` from the check records (the tag superseded, or
changed with its `since` after the card's `checked`), lifted when a later check takes it back,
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
from the last summary read, waiting for a plan; the plan's `cards_rewrite` carries each as
`suggestion`) and `suggest_done` ({fact key: text}: suggestions a saved round's plan handed to
the author, not handed again while the summary lists the same text), `suggest_replies` ({fact
key: {`text`, `on`, `reason`, `session`}}: the answer to each suggestion a saved round did not take
into a released rewrite, sent to the deck as `cards/suggestions.json` until the summary no longer
lists that suggestion) and `replies_sent` (what the last close sent, `<deck id>@<text>`). The page file shows it as `deck` (`page_state.md` §7):
the link, the counts and recall by topic tested, never a fact key or a gap. `suspended` (#108,
only while there are some): the suspensions for a changed source last sent to the deck
(`<deck id>@<round>`), so that `save` knows whether a close has a list to send (`deck_suspend`).

`card_facts` (kept from the first `save` that releases a card, any store; issue #105): the
fact-key index, `{"<fact key>": ["<round id>", …]}`, the fact keys of every card released so far
and the rounds that released one (an update adds its round). `save` keeps it from the cards it
releases (run again, it takes its round out first), so preparation never reads the deck: the
plan gives the author the keys as `card_facts`, grouped by subject (`{"levetiracetam":
["status-epilepticus/dose"]}`), and the lint and `save` refuse a known key on a card not marked
`update: yes` (rule 13). Keys only: never a card's text. The cards from past rounds (#110,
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
under this secret (its first 32 hex digits), so the bank can count a round's reading once while
nobody without the secret can tell whose round it was by guessing store or round ids. Private:
never in the bank, never printed by a command, never on the page; only the learner's own export
(a full backup) holds it.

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

Order: `item_order` `mcqs_first` (the default) runs short questions → their feedback → case →
its feedback; `case_first` puts the case first and all feedback at the end. Speed settings:
`helpers` (where the app has helper agents: an author agent writes the items, a checker
verifies the evidence while the learner answers, and the conversation grades; SKILL.md,
"Roles") and `prepare_ahead` (the whole next round is written and source-checked after each close, `prepared_round.md` §8);
`prepare_task` (false by default: the learner has a scheduled task that does the same
preparation whenever no round is ready). Both are on unless the learner turns them off; ledgers older than 4.3 get them
at their next save, and `start` reports `speed_settings_new` until then.

Region and specialty: `config.guideline_region` (default "International": the major European
and US societies, differences flagged; `standards.md` rule 2) and `profile.specialty` (default
"Internal/hospital medicine") are free text, asked at setup (`onboarding.md` §2) and changed
with `settings`. `start`, the plan and `settings` print both as `guideline_region` and
`specialty`, with the default standing in where a ledger has none; the author chooses
guidelines by them and the examiner grades by them. A skipped answer at setup is the default,
written into the new ledger.

Guideline sweeps: `config.guideline_sweeps` (issue #91, `guideline_records.md` §10) says which guideline tags the
learner's install sweeps for newer editions: `custom` (the default; a ledger without it gets it
at the load step) only the tags the shipped central records do not cover, `all` every tag,
`off` none. The round's own items' tags are checked whatever it says, when their newest record
is older than 90 days. It cannot change what a round contains (`prepared_round.md` §8).

Usage (issue #93, ADR 0015): `config.usage` is `full` (the default; a ledger without it gets it
at the load step, so nothing changes for it) or `economy`, how much of the learner's Claude usage
rounds take. A preset (`USAGE_PRESETS` in `cme_engine/usage.py`) decides some settings, resolved whenever the
settings are read (`effective_config`) and never written into the config, so leaving the preset
gives the settings back as they were. Economy: `evidence_ladder` false,
`guideline_sweeps` `off`, and the mix 2 MCQs + 1 focused question with the case every other round.
`set_by_learner` lists the settings among those (`mcqs`, `focused`, `case`, `evidence_ladder`,
`listening`, `guideline_sweeps`, `figures`, `flashcards`, `under_the_hood`, `basis_questions`) that the learner set themselves: they keep the learner's value
whatever the preset, and the mix counts as one (one of its three set makes it all theirs).
`settings`, `init` and a page setting add what they set; `settings --config '{"set_by_learner":
[…]}'` replaces the list (`[]`: the preset decides them all). A ledger from before has the list
filled by the load step (upgrade step `set_by_learner`): its mix, chosen at setup, and each of
the others whose value differs from the default. `usage_set_at` is when the usage was last set
(setup, a chat, the page: `page_state.md` §7.1).

`claims_inbox` (issue #426, ADR 0033) is the slug or claude.ai link of the claims inbox page the
bank's owner shared with the learner, or null (none, the default): with `claims_first` on, each
preparation's claims and readings are posted there (`preparing.md` §2, `submit`). Settable only to
a slug, a `https://claude.ai/` link or null.

`spacing_preset` is the learner's spacing, `focused`, `balanced` or `wide` (the default; `spacing_policy.md` §4.3,
issue #200), and `spacing_preset_set_at` when it was last set (setup, a chat, the page: `page_state.md` §7.1).
`intervals_days` holds its stored default, the ladder from before the presets (1, 3, 7, 16, 35,
90), unless the learner set a ladder of their own: the stored default (or null) reads as the
preset's ladder, any other as the learner's. So a ledger from before the presets needs no upgrade
step (and no ledger-format bump, ADR 0026): its old default reads as the preset's, a ladder its
learner changed stays theirs, and the load step gives it the default preset. A learner who wants
that very ladder as their own names it in `config.spacing.intervals_days` (`spacing_policy.md` §4.3). What the preset changes beyond the settings, who writes the items
(`author`: the author's model, `opus`; `checker`: the checker's model, `opus`; `min_model`: the
lowest model the preset is meant for, tier and version (`Claude Opus 5.5`), below which the
examiner warns first; ADR 0023, ADR 0035: Opus for every helper in both presets) and how far the evidence check
goes (`evidence`: `full`, or `keys`, `evidence_check.md` §1.1), is printed as `usage` by `start`,
`open`, `settings` and `init`, with the preset's settings as they take effect, `case_every` and
`kept` (the ones the learner set: `mix` for the mix); the plan has `usage` (`mode`, `author`,
`evidence`) only when it is not `full`. **The case every other round**: with Economy's own mix,
the next round has the case unless the last round recorded had one (a round stopped before its
case leaves it for the next); a round without it is planned as the same mix with no case, so the
topics it does not play keep their schedule.

Where you are, where you're aiming: `profile.journey` and `profile.aim` are the learner's own
paragraphs, the answers to the two open questions of setup (`onboarding.md` §2), kept word for
word. They are what items are pitched to and feedback is written for (`standards.md` rule 4):
the plan's `profile` carries them to the author, and `start` prints them as `pitch` for the
examiner. `journey_set_at` / `aim_set_at` date the last writing of each (setup, a chat, or
the page, `page_state.md` §7.1). `journey_label` (one of: medical student, intern, resident, fellow,
attending, senior attending) and `aim_tags` (any of: exam, independent practice,
specialist-level decisions outside own specialty, keep up to date, teach; `[]` when none
fits) are derived by the assistant for display on the page and are never used to write an
item; `null` means not derived yet, and `start`, `open`, `init` and `settings` then print
`labels_needed`: per label, the paragraph to read (`from`) and the labels to choose from.
A new paragraph, from wherever, clears its label. Changing a paragraph sets the prepared
round aside; changing only labels does not (`prepared_round.md` §8).

Ledgers from before the paragraphs: every command that reads a ledger folds `role` and
`notes` into an empty `journey` (role, a blank line, the notes) and `goals` into an empty
`aim` (one per line), in the learner's words, unchanged; the next write keeps it. A stage
label is read off `role` where it names a stage (otherwise `labels_needed` asks for it). The
old fields stay in the ledger as they were and are no longer read for the pitch; `goals` and
`notes` remain free fields.

Listening: `config.listening` (true by default, also in a ledger that has no such key) puts a
`## Listening` section into the kits (`standards_kits.md` rule 8) and a Listening section into the
final feedback (`listening.md`). `profile.podcast_sources` is `{"trusted": [shows],
"avoid": [shows]}` (a ledger of an older version may also hold `"feeds": {show: RSS feed URL}`
for trusted shows, which nothing reads any more), or null while the learner has not been asked: it is asked once, at setup
or in the first Listening section, and `close` then writes the answer from the reflection, or
two empty lists when none was given. `start`, `open` and `settings` print `listening`: `{"on",
"trusted", "avoid", "ask_sources"}` (`start` adds `thin_coverage`, `{"area", "shows", "field"}`,
in the first round of a block whose field fewer than two of the listed shows cover); the plan
carries `listening` and `podcast_sources` for the author. `settings` stores the lists without
blanks or repeats and refuses any other shape. The episodes come from the episode index
(issue #238): a list of every episode of the listed shows, built weekly outside the round and
downloaded into the work folder after grading (`episodes.jsonl.gz`, `work_folder.md` §6.1), or the snapshot
shipped in `templates/episode_snapshot.jsonl`; `listen-match` (`commands.md` §6) finds the round's picks
in it. Both settings change what a kit holds (`prepared_round.md` §8).

Figures (issue #95, ADR 0016): `config.figures` (true by default, also in a ledger that has no
such key; `settings` refuses anything but true or false) puts a `## Figures` section into the
kits (`standards_kits_figures.md` rule 8): links to real figures of the visual findings that are a rubric
element or a short question's decisive datum, never an image inside an item. No usage preset
turns it off, but it is one of the settings `set_by_learner` records, so the learner's own value
wins over any preset. The usage mode sets the caps (`FIGURE_CAPS`): `prepared`, the findings the
author may name for a round (Full 3, Economy 1), and `round`, the figures the feedback may give
in all (Full `null`: the prepared ones plus those the examiner finds for a gap the answer showed;
Economy 1, prepared and found together). `start` and `settings` print `figures`: `{"on",
"prepared", "round"}`, the plan carries the same for the author, and `usage` has `figures` as it
takes effect. Turning it on or off changes what a kit holds (`prepared_round.md` §8).

Under the hood (ADR 0017): the plan carries `under_the_hood`, true when the round's last kit is
to hold an Under the hood note (`standards_kits_hood.md` rule 8). One function of the engine
(`under_the_hood_this_round`, `cme_engine/usage.py`) decides it: true for every round except one with a basis question.
A round whose author skips its basis question (the `none:` line of rule 14) has no basis question
after all and expects the note too: the lint and the draft read the skip in `kit_questions.md`
(`under_the_hood_expected`). A plan without the key (a round planned before the note) asks for none.

The extras (issue #113): `config.flashcards`, `config.listening` (the podcast picks, above),
`config.under_the_hood` and `config.basis_questions`, each true by default (also in a ledger that
has no such key, and when null) and refused by `settings` unless true or false. Each is one of
the settings `set_by_learner` records, so the usage preset decides it unless the learner set it:
Full and Economy have them all on, Economy with fewer cards (the podcast picks cost no search since 8.5.0, and Economy keeps them since 8.5.1).
`config.cards_per_round` (issue #203; 1 to 100, `CARDS_PER_ROUND_LIMITS`, refused by `settings`
otherwise) is the most cards a round's items get in all: 16 by default, Economy's preset 8, also a
setting `set_by_learner` records, and content-neutral (`prepared_round.md` §8). The plan carries it as
`cards_per_round` and derives `card_caps` from it, the most per item by type: the type's share of
the budget over the round mix in effect (`CARD_WEIGHTS` MCQ 3, focused 6, case 10), twice over
(`CARD_SPREAD`), rounded up, at most the budget. The lint refuses kits whose items' cards exceed
the budget; `save` releases the gap cards first and leaves out those beyond it (rewrites and the
learner's requests do not count). With flashcards off both are 0: the author then writes no cards
and no `## Cards` section, and the lint refuses a card. `save` releases no card
with flashcards off, a page setting applied at that `save` included (a round prepared with cards
keeps them sealed in its kit and they are never released; a warning gives the count), so `close`
writes no Anki file; the deck and its reviews are left as they are. Flashcards are therefore
content-neutral (`prepared_round.md` §8): a prepared round stands when they are turned off or on. With
`under_the_hood` off the plan's `under_the_hood` is false in every round, and a basis question
drawn then has `note_if_skipped: false` (no note even when the author skips it). With
`basis_questions` off nothing is drawn and no item is marked `basis_candidate`; what is owed stays
owed, and the next eligible round after they are turned on makes it up. `settings` and `init`
print `extras`: `{"flashcards", "cards_per_round", "card_caps", "listening", "under_the_hood", "basis_questions"}`
as they take effect (`start` does not, so its output never names basis questions).
`extras_set_at` is when an extra was last set (setup, a chat, the page: `page_state.md` §7.1).

Cards to rewrite (#106, `deck.md` §5): when the learner's deck has suspended cards (the deck
card's `suspended` holds the reason, `flagged` or `source_changed`), the plan carries
`cards_rewrite` (absent otherwise, and with flashcards off): at most 6, each `{fact, reason,
tags}`; the author writes each again as `<!-- card: rewrite -->` under `## Cards`, marked
`update: yes` (`standards_cards_rewrite.md`, Rewrites). A rewrite is an update of its fact key (#105):
its key counts as known for the lint, `save` releases it with `update: true` (counted in
`updated`) and its round in `card_facts`, and the deck page's merge restarts the card as new and
clears its flag and suspension.

Basis questions (ADR 0017, `standards.md` rule 14): the plan carries `basis_question`, null or
`{"why", "how"}`, and marks the items that may become it `basis_candidate` (its focused questions
without a drill or a gap to retest). One function (`basis_question_eligible`) decides whether a
round may have one: a candidate, and the last recorded round did not ask one (never two rounds in
a row). An eligible round has one for certain while one is owed (`why` `make_up`), else with
chance 0.2 (`chance`), drawn from the plan's own random generator after everything else, so a
seed (`--seed`) gives the same plan and the rest of the plan is the same with or without it. What
is owed is read from the sessions' `basis` records in order (`basis_owed`): a `chance` round the
author skipped owes one (at most 2 owed), a `make_up` asked pays one back, a `make_up` skipped
still owes it. Nothing the learner sees says so: `start` prints counts only and the stem is
unannounced. `save` records it on the session as `basis: {"why", "asked"}` (the plan's `why`;
`asked` true when the item with `basis: yes` in its header was graded) and on that item as
`basis: true`; a basis question not answered well (below 4, or a misconception) opens a gap on
the item's own topic, source `graded`, unless the examiner wrote one there.

The learner's date (issue #84): every date the engine records (a round's, a gap's, a due
date, the three-day rest, sessions per week) is the learner's local date, never the sandbox's.
A job's date is fixed once, when the job is opened (`open`, `start`, `init`), and noted in
`work.json` (`started`); every later command of the job reads it, so a job that crosses
midnight dates its start, its save and its session document the same. When the job is opened
the date is, in order: `--today` (the learner's local date, which the assistant takes from the
message timestamp the app provides), else the date at the UTC offset (`--utc-offset H`, else
`profile.utc_offset`: hours from UTC, a whole or decimal number from -12 to 14: Los Angeles -8,
Delhi 5.5) at `start --at` or now, else, for `start` in an open job, the job's date, else the
sandbox's date (UTC), as before. The learner is never asked. `utc_offset` is null until set:
`open` and `start` record a `--utc-offset` that differs from the profile's (`utc_offset_recorded`;
the ledger joins the publish set, and the change, like any to `utc_offset`, leaves the prepared
round standing: `prepared_round.md` §8); `init` takes it in its profile and `settings --profile '{"utc_offset": H}'`
sets it too; anything else is refused. It dates the jobs that have no timestamp to go by, such
as overnight preparation (`prepare_only.md` §1).

`profile.library` (issue #245): where the learner keeps the index of a library of their own, a
repository of theirs as `owner/name` or a folder's absolute path; null: none. `settings
--profile '{"library": …}'` sets it (a GitHub address is cut to `owner/name`; anything else is
refused), `start` prints it, and the examiner brings the index into the work folder
(`evidence_library.md`). It leaves the prepared round standing (`prepared_round.md` §8).

`profile.tools` (issue #439): what the page's **Your tools** tab lists that the page cannot see
for itself, the learner's scheduled tasks: `{"tasks": [{"name": "Overnight preparation", "when":
"daily 03:10", "what": "prepares the next round", "needs_mac": false}]}`; null: none. `name` and
`when` are one line of text (at most 80 characters), `what` one line or empty (at most 300),
`needs_mac` true when the task runs on the learner's own computer (false when left out); at most
20 tasks, no other key. `settings --profile '{"tools": {"tasks": […]}}'` sets it (and `init` takes
it in its profile); the value given replaces the one before (`{"tasks": []}` or null clears it),
and anything out of that shape is refused. It leaves the prepared round standing (`prepared_round.md` §8).

Round mix: `mcqs` (0–10), `focused` (0–6) and `case` (true/false); at least one item. A new
learner starts with one focused question and the case (about 35 minutes; `session_minutes`
35); a ledger that has no mix of its own keeps three MCQs and the case.
`round_set_at` marks the last change of the mix (setup, a chat `settings` change, or a page
setting applied). The learner can also change the mix on their page; the page stores it as its
own settings document, `cme/prefs` (`page_state.md` §7.1), and the next round applies it.

A session entry:

```json
{"id": "S0021", "date": "2026-10-26", "started_at": "…", "ended_at": "…", "minutes": 41, "reading_minutes": 10,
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
 "why": {"RENAL-02": "due", "CARD-03": "due"}, "self_performance": 3, "self_comfort": {"RENAL-02": 5},
 "reflection": {"solid": "…", "gaps": "…", "skipped": false}, "key_learning": ["…"],
 "case": {"topic": "RENAL-02", "patient": "34M", "setting": "ED", "presentation": "…", "diagnosis": "…", "twist": "…"},
 "grade_changes": [{"item": "Case stage 2", "topic": "RENAL-02", "from": 3, "to": 3.5, "outcome": "both_defensible"}],
 "drill": null, "errata": ["E0003"],
 "undo": {"topics": {"RENAL-02": {"was": {"step": 2, "due": "2026-10-20", "mastery": 3, "last": "2026-10-05", "attempts": 1},
                                  "row": true, "gap": [0, {"id": "G0003", "topic": "RENAL-02", "gap": "…"}], "in": [{"gap": "…", "source": "graded"}]},
                     "HEME-04": {"new": true}},
          "ratings": {"RENAL": 3.0}}}
```

`minutes` is the round's **active time** and `timing` its parts, in minutes, measured by the
engine (`round_clock.md` §6.2): the learner `answering`, `waiting` for the examiner and `reading` feedback; a
stretch of more than 15 minutes without a step counts as 15 and the rest is `idle_cut`. A
session without `timing` is from an older version, whose `minutes` were the time from start to
end capped at 180 (sessions left open show exactly 180): it counts in no median and no estimate.
`reading_minutes` is something else: the further reading the learner reports in the reflection.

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

Teaching points are the `key_learning` lines, identified as `<id>.<n>` (`S0021.2`).
