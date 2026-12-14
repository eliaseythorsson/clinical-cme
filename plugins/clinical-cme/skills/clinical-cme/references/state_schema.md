# State, round JSON, reflection JSON and spacing rules

The ledger (`data/state.json`) is the learner's scheduling
memory: one JSON document, read to a file and written from a file (`publishing.md`). Change it only through `scripts/cme.py`.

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
tags' check records last written (`data/guidelines.json`, §10): a job whose copy of that file is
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
lists that suggestion) and `replies_sent` (what the last close sent, `<deck id>@<text>`). The page file shows it as `deck` (§7):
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
point of a topic, in the learner's words, kept when they stopped the topic (§4, "The learner's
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
`templates/` never reaches an existing ledger by itself (§9). In markdown a sub-topic is a
bullet indented under its topic, starting with its id, with `(aspects: management high,
testing low)` at the end where known; a decision point is a bullet indented under its
sub-topic, without an id. A JSON blueprint may nest them (`"CARD-03": {"label": "…",
"subtopics": {"CARD-03a": "…"}}`); the ledger keeps the flat shape above, to which `init` and
`settings --blueprint` bring a nested one. Nothing is stored per sub-topic:
what each has had is counted from the items that name it (§4, "Sub-topics"). An item and a
gap name theirs as `subtopic`; an item moved by a mapping keeps the topic it was recorded under
as `recorded_under` (§9); `mappings` lists the mappings applied (`date`, `name`, `sha256`,
counts, `merged`).

Order: `item_order` `mcqs_first` (the default) runs short questions → their feedback → case →
its feedback; `case_first` puts the case first and all feedback at the end. Speed settings:
`helpers` (where the app has helper agents: an author agent writes the items, a checker
verifies the evidence while the learner answers, and the conversation grades; SKILL.md,
"Roles") and `prepare_ahead` (the whole next round is written and source-checked after each close, §8);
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

Guideline sweeps: `config.guideline_sweeps` (issue #91, §10) says which guideline tags the
learner's install sweeps for newer editions: `custom` (the default; a ledger without it gets it
at the load step) only the tags the shipped central records do not cover, `all` every tag,
`off` none. The round's own items' tags are checked whatever it says, when their newest record
is older than 90 days. It cannot change what a round contains (§8).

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
(setup, a chat, the page: §7.1).

`claims_inbox` (issue #426, ADR 0033) is the slug or claude.ai link of the claims inbox page the
bank's owner shared with the learner, or null (none, the default): with `claims_first` on, each
preparation's claims and readings are posted there (`preparing.md` §2, `submit`). Settable only to
a slug, a `https://claude.ai/` link or null.

`spacing_preset` is the learner's spacing, `focused`, `balanced` or `wide` (the default; §4.3,
issue #200), and `spacing_preset_set_at` when it was last set (setup, a chat, the page: §7.1).
`intervals_days` holds its stored default, the ladder from before the presets (1, 3, 7, 16, 35,
90), unless the learner set a ladder of their own: the stored default (or null) reads as the
preset's ladder, any other as the learner's. So a ledger from before the presets needs no upgrade
step (and no ledger-format bump, ADR 0026): its old default reads as the preset's, a ladder its
learner changed stays theirs, and the load step gives it the default preset. A learner who wants
that very ladder as their own names it in `config.spacing.intervals_days` (§4.3). What the preset changes beyond the settings, who writes the items
(`author`: always `examiner`, the examiner's own model, the one the learner started the
conversation in; `checker`: the checker's model, `opus` or `sonnet`; `min_model`: the lowest
model the preset is meant for, tier and version (`Claude Opus 5.5`, `Claude Sonnet 5.5`), below
which the examiner warns first; ADR 0023) and how far the evidence check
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
the page, §7.1). `journey_label` (one of: medical student, intern, resident, fellow,
attending, senior attending) and `aim_tags` (any of: exam, independent practice,
specialist-level decisions outside own specialty, keep up to date, teach; `[]` when none
fits) are derived by the assistant for display on the page and are never used to write an
item; `null` means not derived yet, and `start`, `open`, `init` and `settings` then print
`labels_needed`: per label, the paragraph to read (`from`) and the labels to choose from.
A new paragraph, from wherever, clears its label. Changing a paragraph sets the prepared
round aside; changing only labels does not (§8).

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
downloaded into the work folder after grading (`episodes.jsonl.gz`, §6.1), or the snapshot
shipped in `templates/episode_snapshot.jsonl`; `listen-match` (§6) finds the round's picks
in it. Both settings change what a kit holds (§8).

Figures (issue #95, ADR 0016): `config.figures` (true by default, also in a ledger that has no
such key; `settings` refuses anything but true or false) puts a `## Figures` section into the
kits (`standards_kits.md` rule 8): links to real figures of the visual findings that are a rubric
element or a short question's decisive datum, never an image inside an item. No usage preset
turns it off, but it is one of the settings `set_by_learner` records, so the learner's own value
wins over any preset. The usage mode sets the caps (`FIGURE_CAPS`): `prepared`, the findings the
author may name for a round (Full 3, Economy 1), and `round`, the figures the feedback may give
in all (Full `null`: the prepared ones plus those the examiner finds for a gap the answer showed;
Economy 1, prepared and found together). `start` and `settings` print `figures`: `{"on",
"prepared", "round"}`, the plan carries the same for the author, and `usage` has `figures` as it
takes effect. Turning it on or off changes what a kit holds (§8).

Under the hood (ADR 0017): the plan carries `under_the_hood`, true when the round's last kit is
to hold an Under the hood note (`standards_kits.md` rule 8). One function of the engine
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
setting `set_by_learner` records, and content-neutral (§8). The plan carries it as
`cards_per_round` and derives `card_caps` from it, the most per item by type: the type's share of
the budget over the round mix in effect (`CARD_WEIGHTS` MCQ 3, focused 6, case 10), twice over
(`CARD_SPREAD`), rounded up, at most the budget. The lint refuses kits whose items' cards exceed
the budget; `save` releases the gap cards first and leaves out those beyond it (rewrites and the
learner's requests do not count). With flashcards off both are 0: the author then writes no cards
and no `## Cards` section, and the lint refuses a card. `save` releases no card
with flashcards off, a page setting applied at that `save` included (a round prepared with cards
keeps them sealed in its kit and they are never released; a warning gives the count), so `close`
writes no Anki file; the deck and its reviews are left as they are. Flashcards are therefore
content-neutral (§8): a prepared round stands when they are turned off or on. With
`under_the_hood` off the plan's `under_the_hood` is false in every round, and a basis question
drawn then has `note_if_skipped: false` (no note even when the author skips it). With
`basis_questions` off nothing is drawn and no item is marked `basis_candidate`; what is owed stays
owed, and the next eligible round after they are turned on makes it up. `settings` and `init`
print `extras`: `{"flashcards", "cards_per_round", "card_caps", "listening", "under_the_hood", "basis_questions"}`
as they take effect (`start` does not, so its output never names basis questions).
`extras_set_at` is when an extra was last set (setup, a chat, the page: §7.1).

Cards to rewrite (#106, `deck.md` §5): when the learner's deck has suspended cards (the deck
card's `suspended` holds the reason, `flagged` or `source_changed`), the plan carries
`cards_rewrite` (absent otherwise, and with flashcards off): at most 6, each `{fact, reason,
tags}`; the author writes each again as `<!-- card: rewrite -->` under `## Cards`, marked
`update: yes` (`standards_cards.md`, Rewrites). A rewrite is an update of its fact key (#105):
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
round standing: §8); `init` takes it in its profile and `settings --profile '{"utc_offset": H}'`
sets it too; anything else is refused. It dates the jobs that have no timestamp to go by, such
as overnight preparation (`prepare_only.md` §1).

`profile.library` (issue #245): where the learner keeps the index of a library of their own, a
repository of theirs as `owner/name` or a folder's absolute path; null: none. `settings
--profile '{"library": …}'` sets it (a GitHub address is cut to `owner/name`; anything else is
refused), `start` prints it, and the examiner brings the index into the work folder
(`evidence_library.md`). It leaves the prepared round standing (§8).

`profile.tools` (issue #439): what the page's **Your tools** tab lists that the page cannot see
for itself, the learner's scheduled tasks: `{"tasks": [{"name": "Overnight preparation", "when":
"daily 03:10", "what": "prepares the next round", "needs_mac": false}]}`; null: none. `name` and
`when` are one line of text (at most 80 characters), `what` one line or empty (at most 300),
`needs_mac` true when the task runs on the learner's own computer (false when left out); at most
20 tasks, no other key. `settings --profile '{"tools": {"tasks": […]}}'` sets it (and `init` takes
it in its profile); the value given replaces the one before (`{"tasks": []}` or null clears it),
and anything out of that shape is refused. It leaves the prepared round standing (§8).

Round mix: `mcqs` (0–10), `focused` (0–6) and `case` (true/false); at least one item. A new
learner starts with one focused question and the case (about 35 minutes; `session_minutes`
35); a ledger that has no mix of its own keeps three MCQs and the case.
`round_set_at` marks the last change of the mix (setup, a chat `settings` change, or a page
setting applied). The learner can also change the mix on their page; the page stores it as its
own settings document, `cme/prefs` (§7.1), and the next round applies it.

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
engine (§6.2): the learner `answering`, `waiting` for the examiner and `reading` feedback; a
stretch of more than 15 minutes without a step counts as 15 and the rest is `idle_cut`. A
session without `timing` is from an older version, whose `minutes` were the time from start to
end capped at 180 (sessions left open show exactly 180): it counts in no median and no estimate.
`reading_minutes` is something else: the further reading the learner reports in the reflection.

`undo` is the round's **undo record**: only what the round changed, so that it can be taken
out and applied again (§3.1). Per topic on which the round is still the latest: the values it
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
period was the latest on the topic, §4) and the stop's score is a learner-set score whose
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
  edited): `depth` (§4.2) and `positions` (`standards_positions.md` rule 12), as `answer` printed them,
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
  round is played, and prints no content (§6). `finish-prepare` runs it on a round prepared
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
  the only way a gap closes (§4); `save` warns when a topic with an open gap was tested and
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
  `timing` from the round's clock (§6.2). A round recorded without a work folder may carry its
  own per-part timestamps instead, `"stamps": [{"what": "start", "at": "<ISO time>"}, {"what":
  "sent:questions", "at": "…"}, {"what": "answer:questions", "at": "…"}, …]` (the names of §6.2),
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
- `figures`: the figure links the feedback gave (`feedback_guide.md` §2, Figures), one entry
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
  fact key the learner already has (`card_facts`, §1) and that is not an update is not released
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
  (§4), and keeps the note in `positions`.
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

## 4. Spacing rules (applied by `save` and `close`)

The numbers below (three days, the steps of the ladder, twelve-round blocks) are the **base**'s;
the learner's spacing preset changes them (Wide, the default: 21 days' rest, the ladder 21 to 545
days, six-round blocks): §4.3.

Mastery per topic is the mean of its items' scores this round, after confidence rules:

- MCQ correct but marked **guess** → counts as at most 3.
- MCQ wrong but marked **sure**, or a case or focused question scoring ≤ 2 marked **sure** → a **confident error**
  (misconception): step resets to 0 and a gap with source `misconception` is added.

| Mastery | Step (`intervals_days` index) |
|---|---|
| ≥ 4 | advance one |
| 2.5–3.5 | hold |
| ≤ 2 | reset to 0 |

**Fact misses** (with `config.spacing.fact_misses_to_cards` true, §4.3: on in every preset, off
in the base; issue #196). When every error record on the topic's items this round is `category: knowledge` with
`knowledge_type` `missing`, `numeric` or `outdated` (at least one, and every item without an
error record answered well: an uncoded miss is not known to be a fact), the topic **keeps its
step** whatever the mastery: no advance, no reset. Its interval is that step's when the main
decision of every item was right, and the step below's when one was wrong because of the fact:
the topic comes back sooner, from its rung, without the few-day repeat of a reset. The main decision is an
MCQ's `correct`; for a focused question or the case, the examiner's score of 3 or more (the
grading tables give 3 only to the right decision; `graded` where the learner set the score). A
confident error, `misapplied`, and every other category schedule as above. Such a topic, the
main decision right or wrong, **opens no gap** (issue #228) unless an item on it is a basis
question or a confident error: `save` drops a gap the round writes on it with source `graded`
(with a warning; a `transfer` gap and the learner's `self` report are kept) and its items' cards
are released as gap cards (`from_gap`, queued first); an open gap on it stays open. `save` and `close` report `"fact_miss": "decision_right"` or
`"decision_wrong"` for such a topic. A gap a ledger opened before the switch, from fact misses
alone, is turned into cards and closed once by the fact-gap pass
(`backfill --gaps`, #205, `backfill.md`).

**No topic returns sooner than three days** (`min_return_days`; 21 with Wide), whatever the
step, the answer or the calibration (with the base's intervals: a miss, a confident error and a topic held at step 0 all return
after three days). The day after a round the learner still holds the feedback in short-term
memory: a re-test then is answered from the explanation just read, so it shows little about
what will be kept and adds little to it, and a topic stuck at 3/5 filled every round. `start`
applies the same rest to ledgers written before this rule (a topic tested in the last two days
is not chosen, even if its stored due date has passed); only `--allow-repeat` overrides it.

**Drill-down limit.** Coming back to a topic round after round because it was missed is limited,
so that a block stays on its theme and one weak point does not fill the rounds:

- The plan never puts a topic in a third round in a row: a topic that was in both of the last two
  recorded rounds is left out of the next one, due or not, with an open gap or not (again only
  `--allow-repeat` overrides it). It is eligible again the round after.
- In the block's theme a missed topic comes back after the three-day rest, once. A theme topic
  missed on its second round of the block (in a row or not), or on any later one, waits at
  least seven days (the pause), and the plan does not bring it back before that date by any
  route (a gap awaiting its retest, a revisit when the theme runs out), as with the learner's
  stop. A good answer is not paused. The rounds counted are those recorded in the current
  block (each session's `block`); a new block, also on the same theme, counts afresh.
- Outside the theme a miss gets one targeted retest (its gap, after the rest). If the topic is
  not answered well then either, it waits at least seven days, and so after every further miss
  until its domain is the theme: no short returns outside the theme. When its domain becomes
  the theme (the next block, or the learner changing the theme), an open gap of a topic last
  tested under another theme is ready for a retest at once, whatever is left of that wait.

"Not answered well" is the bar a retest must clear: below 4, or overconfident, or a confident
error. A good answer is never delayed by this. Where the limit lengthened an interval, `save`
and `close` report `"drilldown_limit": true` for the topic. The theme that counts is that of
the block the round was recorded in (the session's `block`), also when the round is reflected
on later.

Self-assessment, with comfort *c* for the topic:

| Condition | Label | Effect |
|---|---|---|
| c − mastery ≥ 2 | overconfident | do not advance; back after 3 days |
| mastery − c ≥ 2 and mastery ≥ 4 | underconfident | advance, but halve the interval (never under 3 days) |
| otherwise | aligned | none |
| no rating | not_rated | none |

**What the learner sets.** A learner-set score is used as given: it replaces the examiner's
score in the topic's mastery, and no confidence rule is laid over it (no cap for a guess, no
confident error, so no misconception gap). Calibration and the Brier score still compare the
confidence with what the examiner graded. A gap the learner closes is removed with **no
retest**, not even a light one: it is the learner's call, and a retest they did not want
would undo it. The topic itself keeps the due date its score gave it, so the subject still
returns as an ordinary repeat. `override` after the close schedules the topic again from the
round's date exactly as `close` does with that score (§3.1): drill-down limit, gaps and all. It
leaves the schedule alone when the topic has been tested again since, and always sets the
prepared round aside (it is never content-neutral: a score moves the topic's step and due date,
a closed gap takes its retest out of the plan). A gap closed after the close is an amendment
of the round that is the latest on its topic; a gap no round of the period owns is closed
outright and listed in the session named.

**The learner's stop** ("I know this, stop bringing it back"; issue #75) is one more amended
input of a round. The item gets the learner's score (5 unless named), every open gap on the
topic is closed by the learner (`closed_by: learner`, `stop: true`; also one the same round
opened), and the topic goes to the last step of the ladder with that interval (545 days with
Wide, §4.3), whatever the score, the drill-down limit, a self-reported gap or the calibration
would have said. The topic is marked `stopped` and is not revisited in its theme before that
date; tested again after it, the mark goes. No topic is retired for good. Said after the close
(`override --stops`), the stop is an amendment of the round that is the latest on the topic
(the score stays on the round it was said on); where no round of the period is, the topic is
stopped outright from the day it was said, and the stop is listed in that round. The review
counts stops apart (`learner_overrides.stops`). A position note said with it goes into
`positions` (§1).

A self-reported gap caps the interval at 7 days. Comfort ratings feed `domain_self_ratings`
(rolling, weighted 2:1 toward history), which weight how often new topics from each domain are
sampled (rating 1→1.6, 2→1.3, 3→1.0, 4→0.8, 5→0.6, times blueprint weight, times emphasis,
divided by how often the domain appeared in the last ten sessions).

The rating is **corrected for overconfidence** when the weight is worked out: once a domain has
tested topics, the rating used is the lower of the stored rating and the mean current mastery of
those topics, rounded down. So a 5/5 over answers averaging 3 counts as 3 and does not reduce
the domain's share; a 5/5 over answers averaging 4.6 counts as 4. A low rating always counts as
given, and so does a rating for a domain with nothing tested yet. The stored rating stays the
learner's own, so the progress review can still compare it with performance. Reason: physicians'
self-assessment agrees poorly with measured performance, and worst where performance is weakest,
so an unchecked "comfortable" would steer questions away from exactly the domains that need them.

**Blocks.** Rounds run in blocks of 12 on one domain, the theme (`docs/adr/0003`); a domain with
fewer than four blueprint topics gets a short block of two rounds per topic (three topics, six
rounds; `length` says which). `block` is
the current block: `round` counts the rounds recorded in it (`save` adds one; a
reflection does not), `chosen` is `auto` or `learner` (§4.1). `blocks` keeps the finished ones. A
ledger with no `block` (new, or written before blocks) or with a finished one gets its next
block when the next round is recorded: nothing else in the ledger changes, so history, gaps and
due dates carry over. The theme is proposed without chance: each domain with at least one
blueprint topic is scored as its weight for new material (above), times its measured weakness,
raised by 10% per open gap (to 50%), times how long it has been without a block (a quarter
straight after its own, full again after four others; never a theme counts in full); the highest
score wins, ties by blueprint order, and never the theme just finished. The measured weakness is
read off the mean current mastery of the domain's tested topics: 1.5 at a mean of 2.5 or below,
1.0 at 3.5, 0.7 at 4.5 or above, linear between; a domain with nothing tested counts 1.0. Weight
still leads (Pulmonary at 1.0 and a mean of 3.5 stays ahead of Endocrinology at 0.6 and 2.5), but
a clearly weaker lighter domain overtakes (Endocrinology at 2.5 over Pulmonary at 4.5).

**One code per area.** A ledger whose blueprint lists one area under two codes with the same
name (the default blueprint used to list "Emergencies / Toxicology" as `TOX` and as `EMRG`) is
brought to one when it is read (`migrate_domains`): the topics keep their ids and join the first
code, the higher weight stands, and the ratings, emphasis, block, blocks and session entries name
the first code. A self-rating or emphasis given for both keeps the one asking for more practice
(the lower rating, the higher emphasis). Every topic record then takes its domain from the
blueprint. The old code still names the area (`theme --set EMRG`, `--domain EMRG`). In the
markdown blueprint an area is a `##` heading; its code is that of its first topic. Each session entry keeps its `block` (`theme`,
`round`, `length`).

In a block the case is always on the theme, and the short questions are shared 60% theme, 25%
due repeats, 15% wildcard. The shares are met over the block, not in each round (round `n` gets
what the first `n` rounds are owed less what the earlier ones got), so three short questions are
2 theme + 1 repeat in most rounds and a wildcard takes a slot in five of the twelve.

**A large backlog.** While six or more topics are overdue (their date has come, as `status`
counts `due_count`), repeats take 40% and the theme 45%; the wildcard keeps its 15%. The theme
hands the repeats, in each round, what 15% of the short questions owes the first `n` rounds
(rounded up, so the first round of a backlog gains a repeat at once) less what it owed the first
`n − 1`; with three short questions that is one more repeat every other round. Below six the
shares are 60/25/15 again from the next round. The wildcard's slots are the same either way. The
plan's `block` then carries `backlog` (`overdue`: the count, `shares`); the learner is not told.

Each plan item says which `share` it fills:

- `theme`: a theme topic that is due or has a gap ready for its retest, then an untested theme
  topic, then the theme topic tested longest ago (`reason_code: revisit`: another decision point
  of it), then the domain alone (`new_in_domain`) while the theme has an untested topic left for
  the author to choose; otherwise a short question's slot goes to whatever the ledger has, and the
  case stays on the theme, on its topic tested longest ago though it is still resting (`revisit`;
  not one drilled, paused or stopped, nor the last round's case while another is there). The last theme slot goes to an untested topic
  first when the round has nothing new yet. The case is not on the topic of the last round's
  case while the theme has another to give.
- `repeat`: the most urgent due topic or gap outside the theme, then inside it. With nothing
  waiting the slot goes to the theme.
- `wildcard`: an untested topic outside the theme, by domain weight.

Short questions on the theme share the case's domain but are still unrelated to its topic. The
plan's `block` holds `theme`, `name`, `round` (this round's number), `length`, `starts`, `mix`
(`backlog` too while the backlog is large) and `line`, the one thing the learner is told: "Block: Gastroenterology & Hepatology, round 4 of
12". `open`, `start` and `prepare` print it too. A one-off `--domain` round ignores the
theme (`mix` is null) and still counts as a round of the block. A prepared round is used only
for the round of the block it was planned for.

**Sub-topics** (two-level blueprint, issue #81): **the disease returns on schedule; the
sub-topic rotates and is recorded.** Spacing, the rest, the drill-down limit, blocks and the
theme all run on the topic (the disease), as above. When the plan has chosen a topic that has
sub-topics, it gives the item `subtopic` (`id`, `label`, `points`, `aspects`, `why`, `how`):
the gap's own sub-topic when the item retests an open gap that has one (`gap`: the exact point
comes back); otherwise a sub-topic not yet tested, in blueprint order (`untested`); otherwise
the weakest, by the score of its last round, then tested longest ago (`weakest`); never the
sub-topic of the last round on the disease while it has another. What a sub-topic has had is
counted from the recorded items that name it (`subtopic_status`: rounds, last date, last
score); nothing is stored for it. A focused question on a sub-topic with `aspects` gets as
`aspect_hint` the listed aspect furthest behind its share by importance. A gap takes the
sub-topic it names, else that of the round's items on its topic when they share one (a
confident error: the sub-topic of the item it was made on); a gap written again keeps it unless
the new one names another. The feedback links the sibling: `answer` and the grading form give
each item the other sub-topic of its disease answered last time (`sibling`,
`feedback_guide.md` §4.2).

### 4.1 Changing the theme

The theme is proposed; the learner decides. Three places carry it:

- **The end of a block.** `save` and `close` of a block's last round print `next_block`:
  `finished`, the proposed `theme` and `name`, its `reason`, and `line`, which goes into the
  close message word for word: "Block finished: Cardiology. Next block: Nephrology &
  Electrolytes: mean 2.4 of 5 over 3 topics tested, 1 open gap, not yet a theme. To change it,
  say "pick another" or name an area." The reason is at the level of the domain (mean mastery,
  number of open gaps, when it last was a theme) and names no topic. Nothing is written for the
  proposal: if the learner says nothing, the next round starts that block.
- **The opening line of a block's first round.** `open`/`start` give `block.reason` while
  `block.starts` is true ("New block: Nephrology & Electrolytes: … . Round 1 of 12"), so a learner
  who missed the close message can still change it before answering anything.
- **The learner's line.** "pick another" → `theme --work W --another`; an area named
  ("cardiology next", "switch to GI") → `theme --work W --set "<what they said>"`
  (`--set` takes a domain id, a name, or a part of one that fits one domain only; otherwise it
  stops and lists the domains). Publish the `files` like a settings change and send `say` ("New
  block: Gastroenterology & Hepatology: your choice. Round 1 of 12."; a short block says its own
  length). `theme --work W` alone
  writes nothing and prints the block, the proposal if a block has just ended, and `choices`
  (every domain, the proposal's ranking first) for "which areas are there?".

What the change does: the block the next round would have belonged to is replaced by a new block
of 12 (or a short block) on the new theme, at round 0, `chosen: "learner"`. At the end of a block that is simply
another theme for the block about to start. In the middle of one, the current block ends where
it is and is kept in `blocks` with the rounds it had (a block changed before its first round is
not kept); the new block starts with the next round. Nothing else in the ledger moves: history,
gaps and due dates stay, and topics of the theme left behind come back as due repeats. A theme
left mid-block counts as having had its block when the next themes are proposed. `--another`
takes the next domain of the ranking and keeps the ones turned down in `block.declined` until
the block's first round is recorded, so asking again moves on and does not come back; after the
last one it starts from the top. Any domain with topics can be named; one with fewer than four
gets a short block, as when it is proposed. The prepared round is emptied (§8).

When to run it: between rounds. At the opening line, before any answer: run `theme`, then
`start` again on the changed ledger (the first plan is discarded; nothing was recorded). Once
the learner has answered anything, finish the round on the theme it was planned on and run
`theme` on the ledger `close` wrote; say so in one line. A change run on the ledger read at the
start of a round in progress would be lost when `save` writes that round.

The rest of this paragraph is the order within those shares, and the whole rule for a `--domain`
round. Selection (the plan): due topics first (overconfident and misconception ahead, then most overdue,
then lowest mastery), then open gaps that no item has tested since they were written and that are
at least three days old (misconception > self > transfer > graded), then new topics by domain
weight. A topic tested in the last two days is never chosen. Every chosen item whose topic has an
open gap carries `retest_gap` (`id`, `gap`, `how`): the author writes the item on that decision
point and names the gap in the item's key header (`retests`), from where it reaches the round record. Every chosen item whose topic has a
position note in force carries `positions` (`notes`: `id`, `point`, `text`, `set`, `reopened`; `how`): no item is keyed on that point (`standards_positions.md` rule 12). Slots are filled case first, then focused questions,
then MCQs, so due topics and open gaps go to the formats that show reasoning. MCQs and focused
questions come from other domains than the case and are unrelated to it and to each other
(cross-references, shared significant words). In rounds of four or more items the last short
slot (the last MCQ, or the last focused question when there are no MCQs) is reserved for a new
topic; in smaller rounds whenever the previous session introduced nothing new
(`new_topics_per_round: 0` or `--no-new` disables this). Each focused item gets an
`aspect_hint`: the aspect tested least recently.

Open gaps: one per topic, each with an id (`G0007`; gaps from older ledgers are numbered at the
next `save`, and until then an item may name such a gap by its topic id). A new entry replaces
the old one and keeps its id, so its text must carry forward anything still unresolved. A gap
retires to `resolved` only when, in a later round, the items whose `retests` names it score ≥ 4
(after the confidence rules, so not a guess and not a confident error), the topic is not
overconfident, and no new gap is logged on the topic. A good answer on another point of the same
topic leaves the gap open and still waiting for its retest: the learner showed they know
something else, not that the missed point is fixed. A retest that falls short sets
`last_retested`; from then on the gap comes back with its topic's spacing. That holds too when
the examiner writes the gap again after the failed retest: the new text keeps the id and
`last_retested`, so a gap gets one targeted retest, not one per rewrite.

Review due: when `review_interval_days` has passed and at least three sessions were done, or
the interval plus 21 days has passed regardless. A snooze always wins.

### 4.2 Evidence depth

How far behind the recommendation the feedback on an item goes when it is answered well
(`evidence_depth.md`). Nothing is stored for it: the engine counts it from the items of
the recorded rounds (`sessions` and `previous`) each time.

- `in_a_row`: the number of items on the topic, counting back from the last round, that
  were answered well (mastery ≥ 4 as the schedule counts it, so a guessed MCQ is not; no
  misconception; a score the learner set counts as set), up to the first that was not.
- `level`: 1 `guidance` (0 in a row), 2 `studies` (1), 3 `design` (2–3), 4 `frontier` (4 or
  more).
- A focused question: at most one level beyond the level its own `aspect` of the topic has
  earned, counted the same way over the topic's focused questions on that aspect.
- An item that retests a gap, or whose topic has an open gap: level 1.
- An item on a sub-topic (§4, "Sub-topics") is counted over the items on that sub-topic only,
  and its aspect over that sub-topic's focused questions; an open gap on another sub-topic of
  the disease does not hold it at level 1 (a gap without a sub-topic does).
- The plan gives an item `depth` (`level`, `name`, `in_a_row`, `how`) only beyond level 1,
  with the focused question's `aspect_hint` as its aspect; `answer` gives the examiner the
  level for the topic and aspect the key header names. `config.evidence_ladder` false: neither.

### 4.3 The spacing policy

Every number in §4 and in the themed blocks is read through one **spacing policy** (the engine's
`spacing_policy`, issue #194). Planning, scheduling and the themed blocks read no spacing number
anywhere else. It is built in three layers, each over the one before:

1. **the base**: the engine's constants (`spacing_defaults`; the "Base" column below, and the
   ladder 1, 3, 7, 16, 35, 90 days), every ledger's spacing until the presets;
2. **the preset**, `config.spacing_preset` (issue #200, ADR 0026), a whole spacing configuration
   (`SPACING_PRESETS` in `spacing.py`) laid over the base; a missing or unknown value reads as the
   default, `wide`;
3. **the learner's own**: `config.intervals_days` for the ladder (its stored default, 1, 3, 7,
   16, 35, 90, or null: the preset's) and `config.spacing`, an optional object a ledger need not
   hold, for every field (its `intervals_days` is read only while `config.intervals_days` is the
   stored default: the way to keep that ladder as one's own). Each field
   it names wins over the preset, field by field; one it names with a value that does not fit
   reads as the preset gives it.

| Preset | Ladder (days) | `min_return_days` | `block_shares` (theme/repeat/wildcard) | `backlog_shares` | Simulated as (#199) |
|---|---|---|---|---|---|
| `focused` (Focused) | 7, 14, 30, 60, 120, 180 | 7 | 40/20/40 | 25/35/40 | S7 |
| `balanced` (Balanced) | 14, 30, 60, 120, 240, 365 | 14 | 40/20/40 | 25/35/40 | S4 |
| `wide` (Wide, the default) | 21, 45, 90, 180, 365, 545 | 21 | 30/20/50 | 15/35/50 | S6 |

Every preset also sets `block_length` 6, the nearness weights 1.0 / 0.6 / 0.2 with
`nearness_delay_days` 21 and `nearness_window_days` 28, `card_pullback_days` 14 and
`fact_misses_to_cards` true (so a fact-only miss opens no gap, #228); the other fields are the
base's. Each preset equals the simulation strategy named (`sim/strategies/`; a test holds them
equal). `start`, `settings` and `init` print `spacing`: `preset`, `name`, `line` (the one-line
description setup and the page show) and `own` (the settings of the learner's own the preset
leaves alone). `start` also prints `spacing_new`, the line that tells a learner from before the
presets once what their spacing now is (null for everyone else): it is set while the stored
ledger has no `spacing_preset`, which the first save writes. Due dates are not touched by a
change of preset: each topic is spaced by the new one from its next scheduling on.

| `config.spacing` field | Base | Least | What it sets |
|---|---|---|---|
| `min_return_days` | 3 | 0 | no tested topic and no open gap returns sooner (the rest above) |
| `overconfident_return_days` | 3 | 0 | an overconfident answer returns at most this soon |
| `self_gap_return_days` | 7 | 0 | a self-reported gap caps the interval at this |
| `drilldown_max_rounds` | 2 | 1 | no topic in more rounds in a row |
| `drilldown_pause_days` | 7 | 0 | the pause of a used-up drill-down |
| `drilldown_block_rounds` | 2 | 1 | rounds of the block on a theme topic before a miss is paused |
| `block_length` | 12 | 1 | rounds in a block (also what a stored block without a length reads as) |
| `block_shares` | theme 60, repeat 25, wildcard 15 | — | shares of a round's short questions in a block |
| `backlog_overdue` | 6 | 1 | overdue topics that make a large backlog |
| `backlog_shares` | theme 45, repeat 40, wildcard 15 | — | the shares while the backlog is large |
| `short_block_topics` | 4 | 1 | an area with fewer topics gets a short block… |
| `short_block_rounds` | 2 | 1 | …of this many rounds per topic |
| `nearness_subtopic` | 0 | 0 to 1 | how near two items on the same sub-topic are (CARD-03c, CARD-03c) |
| `nearness_disease` | 0 | 0 to 1 | …on the same disease (topic: CARD-03a, CARD-03c) |
| `nearness_domain` | 0 | 0 to 1 | …in the same domain (CARD-03, CARD-04) |
| `nearness_delay_days` | 0 | 0 | the most days a due date is pushed back by a near neighbour |
| `nearness_window_days` | 14 | 1 | the days over which a neighbour's test fades out |
| `fact_misses_to_cards` | false | — | a topic whose misses are all facts keeps its step (§4, "Fact misses") |
| `card_pullback_days` | 0 | 0 | days a struggling card brings its topic's due date forward at a close (`deck.md` §5), a date the nearness delay leaves alone until the topic is tested again; 0: off |

Numbers are whole days or counts, at least the value in "Least"; the nearness weights are
numbers from 0 to 1; a switch is `true` or `false`. Shares are given as
`{"theme": …, "repeat": …, "wildcard": …}` (or a list of `[name, percent]` pairs) naming exactly
these three, whole percentages adding up to 100. `config.spacing` is a setting like any other
(`settings --config '{"spacing": {…}}'`): `settings` refuses a field it does not know or a value
that does not fit (one in a ledger edited by hand reads as the default), and a change to it can
change the plan, so it sets a prepared round aside (§8).

**Nearness** (issue #198): how near two blueprint ids are is the weight of the deepest level
they share (`nearness` in `scheduling.py`). An id's **pull** is the most, over the ids tested, of
its nearness to one times how recent that test is (1 the same day, fading evenly to 0 after
`nearness_window_days`). A topic's own last test counts at `nearness_disease` (whichever
sub-topic it was on, the next item is on another: AF treatment tested lately holds AF back),
another topic's at `nearness_domain` when they share a domain. The plan reads a topic as due
`round(nearness_delay_days × pull)` days after its due date (the date stored, a gap's retest and
`status`'s count of overdue topics are not changed), and an untested topic's weight as new or
wildcard material is multiplied by `1 − pull`. When a topic comes, a tested sub-topic's pull
(its own test at `nearness_subtopic`, its siblings' at `nearness_disease`) ranks it before its
last score: the least held back first. All three weights at 0 (the base): no delay, no
down-weighting, the same sub-topic, every plan as in the base.

**New switches.** Later rules of the spacing design (#187: fact-miss routing #196, card pull-back
#197, nearness weights #198) add their numbers here: a field of the policy, its base value, its
row in `SPACING_SETTINGS` (`spacing.py`) and a row in this table; a preset that sets it names it in
`SPACING_PRESETS` and in the strategy it equals.

## 5. Caps that keep the state small

`save`, `close` and `review` compact the state: at most 50 full sessions (older ones move to
`previous`, compact), 60 previous sessions, 8 history rows per topic, 40 resolved gaps, 6 reviews,
40 errata; gap text ≤ 400 characters, error elements ≤ 220, bias evidence ≤ 140. All-time figures
survive in `agg`. The verbatim detail is in the session documents, which are never compacted.

## 6. Commands

Every command the protocol uses takes the work folder, `--work W`, and no other path of the
store: `open` (or `start --store`) notes where the store copy is, and the rest is found by
fixed names (§6.1). A command that writes puts its files into the publish set (`W/publish/`)
and prints the whole set as `files` (`as`: the store path, `path`: the local file, in write
order with the ledger last) and `publish`, the path of the manifest `W/publish.json`.

<!-- command-table: generated by `maintain.py command-table`; do not edit by hand -->
| Command | Use |
|---|---|
| `open --work W --store DIR [--version V] [--prefs J] [--utc-offset H] [--reread]` | Set up the work folder for any job from `DIR`, the local copy of the store as just read: the store's layout (`DIR/data/state.json`, `DIR/data/page.json`, `DIR/data/prepared.json`, `DIR/index.html`, `DIR/data/sessions/<id>.json`), the files side by side (`DIR/state.json`, …), or the files under whatever names the read tool gave them: each document is recognised by its content (`recognised` lists those; where two files hold the same document, the one at its store path counts, then the one under its bare name, then the higher `gen`; never the newer file). `V` is what makes it a page store (the assistant carries the publish set); without it, a folder store (`publish` writes it); `store_kind` says which. Writes `W/work.json`, with the job's date (`--today`, else the date at `--utc-offset H` or the learner's `utc_offset`, else UTC; every later command of the job reads it), and an empty manifest carrying `V`, the store version read. A `--utc-offset` that differs from the profile's is recorded in the ledger, into the publish set, without setting the prepared round aside (`utc_offset_recorded`). If `W` holds an earlier job (answers, a publish set, drafts of a next round), its files are first moved to `W/earlier/<n>/` (`earlier_set_aside`). Prints neutral status: `gen`, `next_id`, counts, `review_due`, `testing`, the block; never a topic. With the setting `claims_signing` (the owner's signing page, issue #427) also `claims_signing`: `page` (its slug) and `comment_review` (where the procedure that turns his private comments on the page into suggested edits is, issue #436; `requests.md` §1). With `newer_version` the ledger is of a newer ledger format than this engine's (`say`: the line for the learner): read-only requests go on, and every command that would write the ledger (`start` and `prepare` too) stops with nothing written (§1, `store.md` §6). `--reread`: the same job on a fresh read after a refused publish (`publishing.md`): the job's own files stay and the engine applies the job's steps (every command that wrote) the fresh ledger does not hold yet (each step's token goes into the ledger it publishes, `applied_steps`) again on it, printing the new publish set as `files` and `rebased` (`steps`, `renumbered`, `say`: one line for the learner, null when the rebase changed nothing of theirs). This job's round already in the store is not recorded twice; a round another device recorded from the same ledger is kept, and this one is renumbered and applied after it; a round prepared ahead on the ledger as it was is dropped. |
| `start --work W [--store DIR [--version V]] [--prefs J] [--utc-offset H] [plan options] [--no-prepared]` | Start a round. With `--store` it does what `open` does first; without, it continues the job that is open (a settings change or a late reflection earlier in the same conversation), from the ledger that job wrote. Either way it sets the job's date afresh and records `--utc-offset` as `open` does (with `--at`, the learner's date at that time; without `--store`, `--today` or an offset, the open job's date). The plan is written to `W/plan.json`. Prints the neutral status with the plan's counts (MCQs, focused, case, `estimated_minutes`, and `estimate_rounds` when the estimate is at the learner's own pace, §6.2) under `plan`, plus `helpers`, `prepare_ahead`, `speed_settings_new`, `spacing` and `spacing_new` (§4.3). No topic names. With a plan it also prints what the first message needs, so that nothing else is run or read before it: `opening` (the opening line, word for word: the mix, the minutes, "(based on your last N rounds)" once rounds are timed, the block's line, with its reason when a block starts, and the last saved session) and `started_at` (when the round's clock started, §6.2; nothing to copy). `--prefs` is the page's `cme/prefs` document (§7.1); `page_settings_applied` says when it changed the mix or brought a new paragraph (which `start` writes to the ledger at once, into the publish set; §7.1), `pitch` holds the learner's two paragraphs for the examiner and `labels_needed` the display labels still to derive (§1), and `round_mix` says when a prepared round was written for another mix than the one in force (§8). The prepared round is read from the store copy (§8): when it still fits, `prepared.used` is true, `present` holds the first part's text to send (`prepared.present_block` says which) and the drafted files (`prepared.ready`: `sealed_questions.md`, `sealed_case.md`, `kit_questions.md`, `kit_case.md`, `evidence_questions.md`, `evidence_case.md`) are written into the work folder, with `prepared.unchecked` naming the sealed files that came without an evidence file (start a checker for each); otherwise `prepared.why` says why not and the round is planned as usual. Plan options, for this round only: `--mcqs N`, `--focused N`, `--no-case`, `--case` (the case also on a round without it, such as Economy's every other round), `--domain CODE`, `--no-new`, `--allow-repeat`, `--no-drill`. |
| `present --work W --block questions\|case\|bank` | Print only the text the learner is to see from the sealed files in `W` (one `present` block, or the case's results bank), so it can be sent without opening the keys. For the first part of a round written now it also notes that the part went out (§6.2). A card (rule 13) is never printed: a block holding a card marker that is not a whole card is refused. |
| `answer --work W --part questions\|case\|final\|notes\|reflection [--file F \| --text T]` | Append what the learner answered for one part to `W/answers.md`, exactly as given (default: standard input). Earlier parts are never rewritten; the same text for the same part is added once; a second message for a part is added after the first. Prints the part names filed so far, never the text. With a part that completes its answers (`questions`; `final`; `case` for a one-step case) it also prints `depth`: the evidence depth of each of that part's items by key id (`level` 1–4, `name`, `in_a_row`; §4.2), read from the key headers and the ledger, for the feedback about to be written. No `depth` with `evidence_ladder` false. It also prints `positions`: the learner's position notes in force on each item's topic, by key id (`standards_positions.md` rule 12), for the grading. With such a part it also writes the **grading form** into `W/round.json` (§2), and with `reflection` the **reflection form** into `W/reflection.json` (§3), and prints `form` (the file, the key ids `added`, `draft`, the part to give `draft` once the form is marked, `rubric_missing` for a focused question or case whose key has no rubric block); a form never overwrites what was filled in. It also notes when it ran, as the time the learner's message arrived (§6.2): run it first when a message arrives. |
| `draft --work W --part questions\|case\|all` | Once the grading form is marked (every rubric element hit, partial or missed with the learner's words, every MCQ's `correct`; refused while one is blank: marks before text), put together the draft of a feedback message from the kits' prepared blocks (`standards_kits.md` rule 8; ADR 0009): the reveals, then per item the rubric as marked and the blocks its marks call for, with `[live: …]` where only the examiner can write and a `check` line above a block whose claim the evidence file does not confirm; the final message also gets the kit's reading and listening notes. Writes `W/draft_questions.md` (the questions' feedback, with a case still to come) or `W/draft.md` (the final feedback; `all`: every item, as with `case_first`). A round the learner ended before its case (`turn --label end-round`, an `end_round` stamp in `W/times.json`) gets its final draft from `questions`, `case_set_aside` printed: nothing of the case's kit or evidence file but an Under the hood note on an item answered, and, when the questions' feedback went out already, only the closing parts. Prints counts only: `blocks`, `live`, `checks`, `no_prepared_text`, `sent_as`, and `cards_unverified` (the cards of these items with no verdict in the part's evidence file: check them and write their lines, `evidence_check.md` §5 and §8, before `save`, which never releases them otherwise). |
| `sent --work W --part questions\|questions_feedback\|case\|stage2\|feedback\|close [--at T]` | Not part of a normal round. Notes when a message went out, where the engine cannot tell (§6.2): no file was written as sent, or it was written late. Its stamp carries `by: sent` (said to be out, not only printed), which `turn` reads, whoever ran it. |
| `turn --work W [--label answer\|notes\|reflection\|end-round\|dispute\|set-score\|topic-stop\|card-request \| --sent \| --prepare [--no-evidence] [--replace]] [--store DIR [--version V] [--prefs J] [--utc-offset H] [plan options] [--no-prepared] [--resume]] [--deck J]` | One step of a round (ADR 0020; `scripts/turn.py`), for every round shape: short questions, a one-step or unfolding case, both, and `case_first`. Reads the round's **phase** from the work folder (`start`, `writing`, `asked`, `questions` (case_first: the short questions to send after Stage 1), `case` (the case out, its answer awaited), `stage2` (Stage 2 to send), `final` (the final answers awaited), `marking`, `questions_feedback` (the questions' feedback, then the case), `feedback`, `saving`, `reflection`, `closing`, `closed`, `ended` (the learner ended the round before any item could be graded: nothing is recorded); before a round, `late_reflection`, `late_closing`, `late_closed`: below), whatever started it: the older commands included, the first message counted as out once `sent` stamped it or the learner answered it. With `--store` it starts the round (`start`, with its one-off options: `--mcqs`, `--focused`, `--domain`, `--case`, `--no-case`, `--no-prepared` and the rest; `--resume` when the learner says a round stopped before its end, a usage limit or a closed chat: `say` opens with one line, read from the store: the last round saved (in full, or without its reflection) and whether a round after it comes back with the same prepared questions or as a new round, `store.md` §6; a last round saved without its reflection: `open` only, and `say` offers that reflection in one line sent alone (phase `late_reflection`, `next.decline`: a skip is `turn` with nothing given, nothing filed, and the round starts); the reflection is filed with `--label reflection` and closed by `turn` (`late_closing`, then `late_closed`: publish), and the next `turn` starts the round with the options given, its first `say` line that the reflection is saved, `store.md` §6); with `--label` it files the learner's message on standard input under that label, refused in one line (why, and the labels the phase takes) where the phase does not take it: `answer` (to the part the phase awaits), `notes`, `reflection`; `end-round` (the learner ends the round: filed as notes, an `end_round` stamp; with short questions answered the round is graded, saved and closed on them, the case set aside (unread, or left ungraded once seen), with none nothing is recorded); `dispute` (once a grade has gone out: filed as notes, `disputes.md` to read, and the reply, sent alone and given to `--sent`, filed after it; `turn` takes no step until it is); `set-score` (a score the learner sets or a gap they close, once a grade has gone out) and `topic-stop` (the learner's **Stop** of a topic, "stop bringing it back"): filed as notes, `disputes.md` §1 or §2, done without arguing, an entry in the reflection form, which the reflection's turn reminds of; `card-request` (filed as notes; written once an item is graded, then checked as `request-card` checks it at the next `turn`, with a checker for its verdict); with `--sent` it files the text just sent (on standard input): the first message and the questions after Stage 1 are checked to hold the text as presented, the questions' feedback is written as `W/feedback_questions.md` without the case that follows it, Stage 2 as `W/stage2.md`, the final feedback as `W/feedback.md`, and the time each went out is noted (`sent`); with neither it takes the step the phase waits for (`present`, `draft`, `save`, `close`, each as its own command would, steps noted alike). Prints `phase`, `filed` and `next`: `read` (references whose trigger the engine knows), `open` (work files whose part is answered), `say`, `present` (exactly as printed), `bank` and `add_if_not_ordered` (Stage 2: the results bank, never a key), `send`, `attach` (files that go with the message `send` describes, never to the store: the close's Anki file), `mark` (the form and what to fill), `write`, `verify`, `fix` (a gap in the form, a refused draft, a save's warnings), `helpers` (role, model, brief, `after` for one that waits on another), `publish` (`files`, `store`, `run` for a folder), `result` (the step's own output, once its part is answered), `keep`, `end` (the turn's last line), `then` (`turn`, `turn --sent`, `wait` with `expect`: the labels the next message may carry, `done`). Before a part's answers are filed, nothing in `next` carries that part's content beyond the text presented; before the case's last answer nothing names its sealed file, kit or evidence file but a helper's brief. **`--prepare`** (issue #143): the next round prepared ahead, one step per call, as `preparing.md` §2 says; after a close (once `turn --sent` filed it: its `then` is `turn --prepare` while `prepare_ahead` is on) in the round's work folder, or with `--store` (and `--version`, `--prefs`) in a job of its own, which runs `open` first and plans with `prepare --if-needed --allow-unreflected` (prepare only, `prepare_only.md`; `say` then holds its one-line reply). Reads the preparation's phase from `W/next/` and the publish set: `prepare` (nothing planned from the ledger as it stands: runs `prepare`, clearing drafts of an older plan first; in a prepare-only job `--if-needed`, except with `--replace`, which plans a new round over the one prepared, issue #390), `prepare_writing` (the author, Parts `all`; with helpers, short questions and a case not first, Parts `questions+kit`, then Parts `case` while the questions' checker runs, issue #387; with `claims_first` on, first `claims`: its fetch to run (`fetch`), then `claims --fetched` (a bank file it refuses removed, unnamed: the items go on without its claims), so that `next/claims_plan.json` is there before the author starts, issue #401), `prepare_checking` (a checker per sealed file without its evidence file and a tag checker per list, waited for; the review sweep's in the background; with `claims_first` on, no split and no checker per part: one checker for the round (`round_check.md`, issue #452) running, for each written part, the three checks of issue #404 in order: the blind solve (`solver.md`) on `next/stems_<part>.md` only, the claims (`claims_check.md`) on `next/claims_to_check_<part>.jsonl` (the part's new claims and the bank's claims `claims_plan.json` marks `reread` for its items, issue #422; none when it is empty), all parts' pages in one batch, then the item check (`item_check.md`), and the round's tag list last, those lists written by the engine first; a check's file not whole at finishing starts the checker again for what is missing), `prepare_finishing` (runs `finish-prepare`, with `--no-evidence` when an evidence file is missing and no checker runs, `--no-evidence` given or helpers off; its error back to the author, Parts `headers` with the problems in the brief, or to the checker of the evidence file it names), `prepare_revising` (sent back once: the checkers in `recheck`, then the author, Parts `revise`; then `finish-prepare --revised`; with `claims_first` on and helpers, first the re-check of issue #423: the item checker again, the claims checker on the claims added or changed in the revision, the solver only on stems that changed, the first pass's files set aside as `<name>.first.jsonl`, never a second send-back), `prepare_sweep` (stashed: the review sweep's results filed with `tag-checks --results`) and `prepared`. Prints `phase` and `next` (`helpers`, `read`, `fix`, `fetch` (`run`: the shell line that brings in the claims bank's files, `files`: how many, `signed`: with `claims_signing`, where to save the signing page's signatures and private passages, as `claims` prints it), `publish`, `say`, `send`, `result`: counts and file names only, `submit`: once stashed, with `claims_first` and an inbox, the round's submission to post to the claims inbox after the publish (issue #426), `then`: `turn --prepare`, with `--deck '<json>'` while a round that rewrites cards for a page's deck is not stashed, or `done`). Run again once all is done, it prints the publish set as it stands. Its one mark: `W/next/turn_prepare.json`, tied to the plan by its checksum. |
| `request-card --work W` | A card the learner asks for in a round ("make a card for …", `requests.md` §4): checks `W/requested_cards.md` as the lint checks a kit's cards (`standards_cards.md` rule 13), and that each names an item already graded (or `round`, with the topic of one among its tags; no tag the topic of an item not graded yet), and counts the verdicts in `W/evidence_requests.md` (`evidence_check.md` §8). Writes nothing. Prints `ok`, `cards`, `problems` (file, item id and card number only), `verdicts` (`verified`, `dropped`, `waiting`), `check` (the checker's list and output file), `released_at` (`save`, or `close` once the round is saved) and `deck` (a page store). A verified one is released with the round's cards and its tags; a fact already among the round's cards is released once. A fact key the learner already has a card for (`card_facts`, or a card to rewrite, the plan's `cards_rewrite`) is refused unless the card is marked `update: yes`, as in a kit (#105). With flashcards off it stops: no card is written or released. |
| `save --work W [--deck J]` | First save after the final feedback: the round is recorded in the ledger from the grading form as filled in (`W/round.json`, §2; a blank score stops it, nothing recorded), the session document is written (part A assembled in the order of the round from the sealed `present` blocks, Stage 2 as sent, the answers, the questions' feedback and the final feedback), with the page file (§7) and an emptied `data/prepared.json`. Everything is found by its fixed name (§6.1); the page settings given at the start are applied so the mix is kept in the ledger. Prints per-topic next due, warnings, `errata_to_log`, and `files`. If the learner's `index.html` is older than the skill's template, the new one joins the publish set (`page_upgraded`). Run again in the same job, it undoes the round and records it again (§3.1), so it gives the same result (a settings change made earlier in the same job is kept). Records the time measured so far (`minutes`, `timing`; §6.2) and, when a draft was made, which of its prepared blocks reached the feedback as sent as prepared, changed or not at all (`prepared_feedback`: in the session document only, `session_log.md` §2; counts in the output). The cards of the items graded leave the kits for the session document (`cards`, `standards_cards.md` rule 13; §2) only when the checker verified them (a `verified` line in the part's evidence file, `evidence_check.md` §8; its source and date go on the card); a card dropped by the check, or without a verdict, is never released, and a card of an item never reached (a stop) stays sealed. Prints counts only: `cards` (`released`, `sealed`, `dropped`, `unchecked`; `repeated`, `updated` when any; `requested`: the learner's requested cards among those released, when there were any; `deck`: a page store, whose close sends them to the flashcard deck). A card whose fact key the learner already has (ledger `card_facts`, §1) is released only when marked `update: yes`, and a second card on a fact key already released in the round is left out (the first kept; counted in `repeated`); `save` keeps the fact keys it released in `card_facts` (run again, it takes its round out first), which the plan gives the author. A rewrite of a suspended card (`<!-- card: rewrite -->`, the plan's `cards_rewrite`, `deck.md` §5) is such an update, released whatever was graded. A page store keeps the round as owed to the deck (ledger `deck.owed`, §1) until a close sends it; `deck_owed` names earlier rounds still owed (a close that never ran), whose session files the close needs in the store copy (`deck.md`). Each released card citing a guideline (`guideline`, rule 13) goes into the ledger's index `cards.cites` (§1, issue #108); a card released as an update (a rewrite too) ends its suspension for a changed source (its `deck.rewrite` entry). `deck_suspend`: a page store with a deck, how many suspensions (or their ends), and answers to the learner's card suggestions, the deck has not been sent yet; the close then has a deck step even without cards. With `--deck J` (as for `close`; a page store) `save` sends them itself: it writes the deck's files and reads its summary back as the close does, and prints `deck` (`files` to publish, `cards`, `due`, `as_of`, the feedback counts); the round is then not owed, so its cards reach the deck even if the reflection never comes. |
| `close --work W [--reflection J] [--session ID] [--deck J]` | Second save: the reflection is applied and part B goes into the session document, with the page file. It continues from the current ledger: the one `save` wrote in this job, or, for a reflection given at a later session, the ledger as read; the session document then comes from the store copy (`data/sessions/<id>.json`), and the command stops if it was not read. The reflection JSON is `W/reflection.json` (the reflection form as filled in, §3) unless given inline. Can be run again after a correction to `B.md` or to the reflection (§3.1), until `override` changes the round. Completes the round's measured time (the reading of the final feedback, up to the reflection) and prints `time_hint` once five rounds are timed (§6.2): one line of the closing message. The first close after the fact-gap pass (#205, `backfill --gaps`) prints `fact_gaps_closed` (`gaps`: `id`, `topic`, `label`, `gap` of each gap it closed; `say`), and never again (the same close run again prints it again); while that pass may run and has gaps to take it prints `fact_gap_pass` (how many). When the session document holds released cards, writes them as an Anki-importable file, `W/anki/clinical-cme-cards-<id>.txt`, and prints `cards` (`count`, `from_gap`, `anki`: its path; `deliver`: the delivery step, `attach` (the file), `to` (the close message), `deck` (a page store's deck comes first, the file attached as well) and `step` in words: the work folder is not the learner's, so the file reaches them only attached). A page store also sends them to the flashcard deck (`deck.md`): `--deck J` is `{"url": <the deck's link>, "summary": <its `deck/summary` document as read, or null>}`; it writes `W/deck/` (the deck page, unless the summary's `version` is DECK_VERSION or newer, `cards/index.json`, `cards/<id>.json`), keeps the link, the rounds sent and the due snapshot in the ledger (`deck`, §1) for the page file (§7), and prints `deck` (`title`, `url`, `create`: no deck known yet, `cards`, `due`, `as_of`, `files`: to publish to the deck). Run again, it lists the round once and writes the same files. It also sends the cards of earlier rounds still owed (`deck_owed` of `save`) whose session file this job has (publish set or store copy; then `deck.rounds` lists every round sent); one not read stays owed and is named in `deck.owed`. Without cards to send, `--deck` updates the snapshot only. With the summary it also feeds the reviews back (`deck.md` §5): a struggling card (STRUGGLING_LAPSES lapses) opens a candidate gap on its topic (and, with `config.spacing.card_pullback_days`, brings its due date forward, §4.3), suspended cards go on the list the next plan gives as `cards_rewrite`, and the page file gets the struggling count and recall by topic; prints counts only (`deck.struggling`, `deck.gaps_opened`, `deck.topics_pulled`, `deck.to_rewrite`, `deck.flagged_new`: cards flagged wrong since the last close that read the summary). A folder store gets the Anki file alone. A requested card (`request-card`) asked for, or verified, after `save` joins the round's cards here (`cards.requested`, `cards.requested_now`: added by this close), and its fact key the ledger's `card_facts`. When the cards suspended for a changed source (ledger `deck.rewrite`, reason `source_changed`, issue #108) differ from the list last sent (`deck.suspended`), or whenever it writes files and some are suspended, it writes `W/deck/cards/suspended.json` (`{schema, cards: [{id, fact, session, reason}]}`), which the deck page applies, and prints `deck.suspended` (how many). In testing mode with flashcards on it prints `testing_cards` (`released`, `flagged_since_last`, `ask`: the close message asks the cards question; `requests.md` §2). When the learner keeps a library (`profile.library`), the papers this round's evidence files name on a `Paper:` line (a claim settled on the web from a trial, meta-analysis or review; `evidence_check.md` §4; issue #277) go into `W/suggested.jsonl` (the library's list, brought in before the close, or begun here), and it prints `papers` (`noted`, `records`, `changed`, `file`, `shown`: each paper named, with `ref`, `criterion`, `link` and `save_as`; `line`: the close's one line, or null): a paper is named once (the same close run again names it again), when it meets a criterion (a trial or meta-analysis in a leading journal on a blueprint topic, it contradicts a library row, it settled claims in PAPER_ROUNDS_MIN rounds), at most PAPERS_PER_MONTH a calendar month; with `changed`, the file goes back beside the library's index (`evidence_library.md`, Papers worth adding). |
| `override --work W [--scores J] [--close-gaps J] [--stops J] [--session ID]` | After the close: a score the learner sets themselves, a gap closed at the learner's request and a stop with its position note (the entries of `learner_scores`, `learner_closed_gaps` and `learner_stops`, §3). Writes the ledger, the session document (`learner_changes`, a "Set by the learner" addendum) and the page file into the publish set. Refused while the round is unreflected (use the reflection JSON) and, for scores, for a round from before the last review. |
| `addendum --work W --md ADD.md [--session ID]` | Append later discussion to a session document (default: the last session; the document comes from the publish set or the store copy). |
| `prepare --work W [--if-needed] [--allow-unreflected]` | Plan the next round (as of tomorrow) from the current ledger, into `W/next/plan.json`. Prints counts only, or `"prepare": false` with the reason (setting off, reflection pending, or — with `--if-needed` — a usable round is already prepared in the store). `--allow-unreflected` plans although the last session has no reflection yet (the scheduled task uses it). A paragraph the learner wrote on the page (in the `--prefs` given to `open`) is written to the ledger first, into the publish set, and reported as `page_settings_applied` with the `files` (§7.1); a round prepared for the old words does not count as usable. With guideline tags in the blueprint (issue #90, ADR 0011) it reads the check records, per tag the newer of the learner's (`data/guidelines.json`) and the shipped central record for their region (`templates/guideline_checks.json`, issue #91, ADR 0013), puts the guideline that superseded a tag in its place in the plan's decision points (`subtopic.guidelines` says what the record holds) and lists the tags to check now, in lists of at most 40, one checker each: with the round (`W/next/tag_checks_<n>.md` → `tag_results_<n>.md`), the tags of the items' decision points not checked within 90 days and the rolling sweep (ceil(N/12) of the swept tags not checked within 90 days, never-checked first, then the oldest); when a progress review falls due within the gap between rounds (at least 7 days), the items' tags with the round and every other swept tag not checked within 30 days apart (`W/next/review_checks_<n>.md` → `review_results_<n>.md`), filed with `tag-checks --results` after the round is stashed. The swept tags (`config.guideline_sweeps`): `custom`, the default, those the central records do not cover; `all`; `off`, none. Prints `tag_checks` (`count`, `kind`: rolling or review, `checkers` and `review_checkers`: `list` and `results` paths, `review_count`, `sweeps`, `central`: the set read; `skipped` when the store holds records this job did not read: the central records then still overlay the plan). The plan's `cards_rewrite` (the cards to write again, at most 6; `deck.md` §5, §6) also takes, first, the cards set aside for a changed source (issue #108: those the ledger holds suspended, and those the records read now say rest on a guideline that moved on; the oldest round first, each with the tag cited and the one cited `now`, what the record says, topic and tags); `cards_rewrite` is printed (`count`, `waiting`: those left for a later round). A plan `start` makes takes the ledger's, without reading the records. |
| `finish-prepare --work W [--revised] [--no-evidence] [--deck J]` | After the checkers: finish preparing the round planned in `W/next/plan.json` and drafted in `W/next`. With `--deck` (as for `close`; a page store whose plan has `cards_rewrite`, not with `--no-evidence`) the rewrites the checker verified go to the deck when the round is stashed, as `save` would release them (fact keys under round `<next id>-rw`, what each cites, `deck.rewrite_sent`, the suggestions handed and their answers), in the deck's files (`cards/<next id>-rw.json`, `cards/suggestions.json`); the stashed plan has `cards_rewrite_sent` instead of `cards_rewrite` and its kits keep neither the rewrites nor the declined suggestions, so the round's save sends nothing again; prints `deck` (`files`, `rewrites`, `replies`, `not_sent`). First lints it against the rulebook (`standards_lint.md`). **Blocking**: the key headers of the sealed files against the plan, as `keys --plan` checks them, and the kits and their sections (rule 8); a problem is an error (exit 2, nothing stashed) that lists every one by file, key, field or section, whatever the evidence says and also with `--no-evidence` or `--revised`. **Judgement calls** (an abbreviation that looks undefined, rule 5; time anchors that look mixed, rule 6; a card whose key nests with one of the plan's `card_facts`, rule 13): counted in `lint` (`abbreviations`, `time_anchors`, `known_facts` when any, `where` by file, `details`: the path of `W/next/lint.md`, where the findings are written for the author and never printed). Then reads the last two lines of each evidence file (`Checked: <date>, <n> claims, <n> not verified` and `Keys contradicted: <n>`, `evidence_check.md` §4) for every sealed part the round has, and prints counts and file names only: `evidence` (keys contradicted per file), `contradicted` (the total), `not_verified` (per file: `claims`, `not_verified`, and `untried`, the "not verified" blocks without a `Tried:` line; `not_verified` is the larger of the line's number and the blocks so marked), `not_verified_total`, `claims_total`, `steps` (per file, its claims by the step of the ladder that settled each, from their `Settled by:` lines: `confirmed row`, `agreed reading` (counted apart, issue #370), `card`, `row`, `passage`, `web`, `not settled`, and `unrecorded` for a block without one; issue #273) and `steps_total`, `recheck` (the evidence files that go back to their checker: more than a third of the file's claims not verified, or any `untried`; also a part whose cards are not settled, see `cards`), `revise` and `stashed`. With cards in a part's kit (rule 13), `cards` per evidence file: `cards`, `verified`, `dropped`, `missing` (no verdict line, `evidence_check.md` §8), `out_of_form`, `untried` (dropped without a `tried:` part) and `unreached` (dropped for any reason but a contradiction); any of the first three, or more than a third `unreached`, sends that file back to its checker once; a card not verified then is never released (a warning, counts only). Nothing contradicted, no judgement call and no file to recheck → the round is packed and joins the publish set as `data/prepared.json` (§8) in the same command. Otherwise → `"stashed": false` and a `next` line: the checker retries the files in `recheck` once, then the author revises once (`"revise": true` when a key is contradicted or the lint made a judgement call; after a retry it also carries what was confirmed into the kits), and the command is run again with `--revised`, which stashes; what is still found is then listed under `warnings` ("accepted after one revision: …", "accepted after one retry: … n of m claims not verified"). An evidence file that is missing, empty or without either count line in that form (also one that counts no claims, or more not verified than claims) is an error (exit 2, nothing stashed), never a count of zero. `--no-evidence` is for a session that runs no checker: the round is stashed without evidence files, so the sources are checked at the session; the lint runs all the same. The first part's sealed file must be there; a missing case is a warning (it is then written at the next session). With tag lists from `prepare` for the round, it reads their checkers' `Tag:` lines (`W/next/tag_results_<n>.md`, `tag_check.md`) and prints `tag_checks` (counts by status; `items_changed`: tags of the items found changed or superseded, which sends the author back once, `revise`); when the round is stashed it files them as `tag-checks --results` does. Missing results hold nothing up: those tags come due again. The review sweep is not read here. With the plan's `claims_first` (issue #404), the evidence files are written here from the three checks' files (`next/claims_verdicts_<part>.jsonl`, `item_check_<part>.jsonl`, `solver_<part>.jsonl`; one not whole is an error, exit 2, nothing stashed; with `--revised`, those of the re-check after the revision, issue #423, merged with the first pass's verdicts, and a re-check not begun is such an error too): a block per claim, a block per finding, the cards' verdicts from their claims, the end lines; it prints `checks` (`claims` by status, `bank`: the bank's claims not read again, `bank_claims`: the bank's claims `cited`, `reread` (on a claims checker's list), `confirmed`, `disputed`, `unreachable` and `extra` (read again as due, issue #422), `findings` by kind, `keys_not_signed`, `cut`); a changed or overstated claim or a finding that sends back sends the author back once (`revise`), never a checker (`recheck` empty); with `--revised` the round is kept: a sentence of a teaching block (`hit`, `partial`, `missed`, `teach`, `decisive`, `differential`, `pearls`, `deeper`) the re-check still finds unsupported or overstated is taken out of the kit where it reads as quoted (`cut`; not the block's only sentence), every other finding is shown to the examiner in the draft, a key's word of rank or comparison its claims do not hold among them, never a stop (warnings, counts only). When the round is stashed (issue #405), the round's own claims (`origin` `round`) that the claims checker confirmed as it read them are written out, standing `checked`, on the job's date, ids `rnd-<16 hex>` from their point, statement and url, the author's own fields left out, `round` the round's name in the bank (the HMAC below, so that the bank never counts a reading of a claim by the round that wrote it), into `data/claims/<round id>.jsonl` (`store.md` §1), for a later step to submit to the claims bank; nothing is sent. A claim with another verdict or none, changed after it was read, a bank or library claim, or one the bank's entry check refuses is not in it; a file of the same round already in the store keeps its claims. Prints `claims_out` (`written`, `not_confirmed`, `out_of_form`, `kept`, `file`: null when none was written). Beside it (issue #422, ADR 0033), every bank claim the claims checker read in this round becomes a reading in the bank's format, in `data/claims/<round id>.readings.jsonl`: `agree` for confirmed, `disagree` with what the checker read for changed or overstated, none for unreachable; the round is named by the HMAC/SHA-256 of its id under the learner's `claims_secret` (ledger, §1; made at the first such preparation and kept from then on, a content-neutral write), never by its id; a reading the entry check refuses is left out; a file of the same round already in the store keeps its readings. `claims_out.readings` (`written`, `agree`, `disagree`, `unreachable`, `out_of_form`, `kept`, `file`). With the setting `claims_inbox` set and claims or readings written (issue #426), the round's submission to the claims inbox page (`{round, created, claims, readings, engine}`) is written to `W/next/claims_submission.json` and `submit` printed (`inbox`, `file`, `id`, `path`, `claims`, `readings`, `how`): the assistant posts it after the publish (`preparing.md` §2); the engine never does. With released cards citing a guideline (ledger `cards.cites`, issue #108), it then suspends every one whose guideline the records (the ones filed, or the store's read now, with the central records) say is superseded, or changed after the card was checked, and lifts a suspension whose finding was taken back (ledger `deck.rewrite`, reason `source_changed`; a content-neutral write); prints `cards_suspended` (`suspended`, `new`, `lifted`) when any is. |
| `backfill --work W [--gaps] [--read] [--lint]` | Cards from past rounds, once per learner (#110, `backfill.md`). Selects the past items to write cards for from the ledger alone (never the prepared round or a plan): the items on an open gap (its topic, and its sub-topic where both name one, in rounds from the day it opened) and those of a **recurring decision** (one sub-topic, or one topic where the items name none, tested in 3 rounds or more), the 2 most recent per gap or decision, at most 20 items; not a basis question, an item of a round that released cards, or of a topic stopped or no longer in the blueprint. An item counts only when its round's session document holds its stem and its key (the part as presented and the feedback as sent, neither empty nor a summary); one without them is skipped. First it prints `ready` false and `read`, the session documents to read into the store copy; with `--read` (a document the store does not hold is skipped) it writes `W/backfill/plan.json` (for the author: the items, `card_caps`, `max_cards`: 40, Economy 20, `card_facts`) and the rounds' transcripts (`W/backfill/sources/`), and prints counts only (`items`, `rounds`, `skipped`). `backfill` false with `why`: `flashcards_off`, `done` (made already: it adds nothing) or `nothing_eligible`. Writes nothing to the store. `--lint`: the author's check of `kit_backfill.md` (rule 13, as a round's cards: form, the item's topic among the tags, the caps, a fact key new to the learner and once in the kit, no `update`); names card numbers and item ids only; exit code 1 on a problem. `--gaps`: the **fact-gap pass** instead (#205, once per ledger, with flashcards on and `config.spacing.fact_misses_to_cards` true; `why` also `fact_misses_off`): the open gaps that are fact-only by their coding (source `graded` alone; every item behind the gap, on its topic from the day it opened to the day it was last written, coded, no basis question, every error knowledge `missing`, `numeric` or `outdated`, the main decision right or wrong (#228); an uncoded or mixed gap stays open), the items with a miss as plan items (`gap_id`; one whose round released a card from the gap is carried already), the gaps as `gaps`; prints `gaps`, `items` and `author` (false: no card to write, run `finish-backfill` at once). When none can be carried (no session document or key) it keeps `fact_gap_pass` all the same, a ledger write to publish. |
| `finish-backfill --work W [--revised] [--deck J]` | After the author and the checker: counts the verdicts of `evidence_backfill.md` (`evidence_check.md` §8) and, when a card has none in form or too many were dropped unreached, prints `recheck` and releases nothing (the checker once more, then `--revised`). Otherwise releases the cards the checker verified, under the caps of the usage mode in force and the fact-key rules of a round (a card malformed, over a cap or on a fact the learner has is left out, with a warning; of two cards on one fact key the first is kept): their fact keys join `card_facts` (round `backfill`), the ledger keeps `card_backfill` (never run again; another job applied again on it is refused), the Anki file `W/anki/clinical-cme-cards-backfill.txt` is written, and a page store's deck gets them as `cards/backfill.json` (`--deck` as for `close`; `deck.files` to publish), each marked `backfill` so the deck queues them behind the rounds' new cards; no gap mark. The prepared round is kept. Run again in the same job, it gives the same result. Prints counts only (`cards`: `released`, `dropped`, `unchecked`, `repeated`, `left_out`). On a plan of `backfill --gaps`: the cards are listed under the round `backfill-gaps` (its Anki file and deck file), each carries the gap it takes over (`from_gap`, `gap`: queued first); a gap still open as the plan saw it, and every one of whose plan items has a card released, is closed (`resolved`, `closed_by` `cards`, `reason` `carried by cards`); the ledger keeps `fact_gap_pass` (the gaps closed, for the next `close`); prints `gaps_closed`, a count. |
| `tag-checks --work W [--list DIR [--due review\|rolling]] [--results F …] [--sweep N]` | The guideline tags' check records (`data/guidelines.json`, issue #90, read with the shipped central records, issue #91). Alone: what they say of the blueprint's tags (`tags`, `never_checked`, `checked_within_30_days`, `not_checked_90_days`, `review_sweep_due` (of the swept tags), `sweeps`, `swept`, `central` (`set`, `covered`, `updated`), `by_status`, the `superseded`, `changed` and `uncertain` tags by name, `sweep`, `rolling_quota`, and `teaching_to_recheck`: per tag found changed or superseded, the rounds held before that finding on a sub-topic citing it, with their teaching points not checked since, for the review's guideline-change check); writes nothing. `--list DIR`: the tags due written into `DIR` in lists of at most 40 (`tag_checks_<n>.md`, one checker each, results to `tag_results_<n>.md`; `--due review`, the default: every swept tag not checked within 30 days; `rolling`: the rolling sweep); prints `count` and `checkers`. `--results F` (once per file): the checkers' `Tag: <tag> | <status> | <superseded_by> | <source> | <note>` lines filed, each checked on the job's date; a superseded tag's successor gets a record of its own; a tag found changed or superseded keeps the day of that finding (`since`); no erratum is written. `--sweep N`: the rolling sweep's share, 1/N, N from 12 to 16. Either writes the records and the ledger (`guidelines_gen`; the prepared round stays) into the publish set. Refused when the store holds records this job did not read. `--results` also suspends the cards citing a guideline that moved on, as `finish-prepare` does (`cards_suspended`, issue #108). |
| `keys DIR\|SEALED… [--plan PLAN]` | The author's check before finishing: the key headers and rubric blocks of sealed files (`standards.md` rule 9) and, for a folder, the kits' sections (rule 8; a kit not written yet is not a problem here). Prints the key ids each file has and `problems`, naming file, key, field and section only, never a topic or a value; with `--plan`, also whether the number of headers of each type matches the plan's counts. `review` lists the lint's judgement calls as counts per file; the findings go to `lint.md` in the folder (`details`). Exit code 1 when there is a problem; `review` alone does not fail it. |
| `evidence-match --work W --find KEY=WORDS… [--tag KEY=TAG]… [--row KEY=ID…]… [--top N] [--full]` | Passages for claims' keywords from the evidence indexes in the work folder (`evidence_library.md`; issue #243): the checker's first route, before any source is looked for on the web. One `--find` per claim (its number, then two to five keywords separated by `;`), `--tag` the guideline tag it cites. Prints `indexes` (each one's `source`, `personal` or `open`, the date it was built, its documents and passages, `rows` when it holds recommendation rows, and its `form`: `database` for the library's `library.db`, read when this Python's sqlite3 can ask it, else `lines`; issue #247) and `claims`: per claim, when the tagged document has recommendation rows (issue #266), first `rows`: up to three of its rows that hold at least two of the keywords, best first (the keywords held, a rarer one weighing more), each whole with `source`, `tag`, `year`, `url`, `row` (its id, the same at every rebuild), `page`, `number`, `section`, `strength`, `level`, `grade` (the grade's marker as printed, where the guideline has one; issue #369), `read_by` (`rule`, `ai`, `rule+ai` or `page`: settled on its page, issue #358), `status` (`confirmed`: read against its page, by `confirmed.jsonl`, issue #267, or by the build; `agreed`: an agreed reading, `read_by` `rule+ai`, issue #370; `unconfirmed`; or `stale`: either of the first two for a claim citing a newer edition, or confirmed in a file since replaced), `confirmed` (true when the status is), `confirmed_on` (the date of the confirmation, confirmed or stale), `matched`, `context` (where the library's build wrote one: the sub-heading of the row's table), `text`, `expanded` (its wording with the abbreviations written out) and `unexplained` (those left as they are; issue #324) (an empty list when none holds them); then up to three passages (`--top`, at most five) that hold at least two of the keywords, best first (the keywords held, a rarer one weighing more; then the tagged document; then the learner's own library; then the newer document; when the tagged document answers, only its passages), each with `source`, `tag`, `title`, `year`, `url`, `locator`, `matched` and `text` (the part of the passage round the keywords, about 700 characters; `--full` gives the passage); and `document`, when an index lists the tagged guideline, with or without its text: its `title`, `year`, `url` (where it is read), `licence` and whether it is `indexed`. `--row KEY=ID` (ids separated by `;`): the rows the author cites for that claim from a topic card (`standards_evidence.md` rule 16; issue #272), first, as `cited`: each by its id whether or not it holds the keywords, with the fields of `rows` (no `matched`), `found`, `tag_cited` (whether its document is the guideline the claim's `--tag` names) and, unless it is confirmed or agreed, `passage`: the passage of its page that shares most of its words, to read it against (`locator`, `text`); a row no index holds is `{row, found: false}`. The ladder (issue #273): until the library's index is in the folder, the rows of its topic cards (`W/cards.jsonl`) stand in for its rows, as an index of `source` `cards` (rows, no passages); then `misses` lists the claims for which no `confirmed` or `agreed` row (cited or matched) came back, with `library` `not brought in` and a `then` line: how to bring in the library's database (the command for the repository or folder the ledger's `profile.library` names) before the claims are asked again. With no index in the folder: `indexes` empty and a `note` to check by the web routes (and, when the ledger names a library, `library` and `then`). A library database or topic cards built by a newer builder than this plugin reads (`library_format.py`, ADR 0029) are read for what it knows, with `say`: one line to update the plugin. |
| `evidence-confirm --work W [--row ID…] [--merge FILE]… [--merge-papers FILE]…` | Marks recommendation rows confirmed once the checker has read each against its page (`evidence_check.md` §0; issue #267): per `--row` id (as `evidence-match` gives it; a row no index of the work folder holds is refused) a line `{row, sha, tag, date}` (its document's hash and guideline tag, the job's date) in `W/confirmed.jsonl`, one per row. A confirmation holds while the document's hash is the one recorded and the claim cites no newer edition; `evidence-match` then gives the row `confirmed`, otherwise `stale` (an agreed reading is `agreed` without one, issue #370). `--merge FILE`: another copy of the file (the one beside the library's index, read again before it is put back) into the work folder's, the later date winning per row. Prints `confirmed` (the ids), `merged`, `records`, `changed` and `file`; with `changed`, the file goes back beside the library's index (`evidence_library.md`). `--merge-papers FILE`: another copy of the papers list (`suggested.jsonl`, issue #277) into the work folder's, a paper once (by its DOI or PubMed id: its rounds, topics and criteria joined, the earlier month shown kept); prints `papers` (`records`, `changed`, `file`), alone when no `--row` or `--merge` is given. Writes nothing to the publish set. |
| `topic-cards --work W [--plan PLAN] [--subtopic ID]…` | The topic cards for the author (`standards_evidence.md` rule 16; issue #272): from `W/cards.jsonl` (or `.gz`, the library's cards, issue #271), the cards of each plan item's sub-topic (`PLAN`, by default `W/plan.json`) whose decision point the plan still has with the guideline the card was built for, and of each sub-topic asked with `--subtopic` (an item placed by the author), each row with its `status` by `W/confirmed.jsonl` (`confirmed`, `agreed`, `unconfirmed` or `stale`, as `evidence-match` has it); each card says who chose its rows (`chosen_by`: `words`, or `model` after the card pass of issue #310, each row then with the model's one-line `paraphrase`). Writes `W/topic_cards.json` and prints counts only: `items` (with a card), `cards`, `rows`, `status` (rows per status), `left_out` (`point_changed`, `tag_changed`) and `subtopics` (`asked`, `with_cards`), and `say` (one line to update the plugin) for cards built by a newer builder, read for what this plugin knows. Without `cards.jsonl`: `cards` 0 and a `note`, and an old `topic_cards.json` is removed. Writes nothing to the publish set. |
| `claims --work W [--plan PLAN] [--fetched]` | The claims bank's claims for each item of a plan prepared ahead (issue #401, ADR 0032; `author_claims.md` §2), only with `claims_first` on (off: `claims_first` false and a `note`, nothing written). `PLAN`, by default `W/next/plan.json`; an item's sub-topic is its `subtopic.id`, else its `topic`. Without `--fetched`: writes `claims_fetch.sh` beside the plan (one `curl` a file, two a sub-topic, from `https://raw.githubusercontent.com/eliaseythorsson/clinical-cme-claims/main/claims/<DOMAIN>/<sub-topic>.jsonl` into `W/claims_bank/<DOMAIN>/<sub-topic>.jsonl` and its readings, `readings/<DOMAIN>/<sub-topic>.jsonl`, into `W/claims_bank/readings/<DOMAIN>/<sub-topic>.jsonl` (issue #422), a file the bank lacks removed), removes an older `claims_plan.json` and prints `fetch` (`url`, `save` per file), `run` (the script, for the shell) and `then`; the engine never goes to the network. With the setting `claims_signing` (the owner's signing page's slug, issue #427, ADR 0033) it also removes an older `W/claims_bank/signed.json` and prints `signed` (`page`, `save`, `read`: the page's `signatures` collection and the `merged_through` of its `data/queue.json`, `write`: the file's shape; `private_save`, `private_read`, `private_write`: the same for the owner's private source passages, `W/claims_bank/private.json`, also removed). With `--fetched`: reads those files (none: no claims, not an error; a file with a line that fails the claim format is refused in one line, naming the file and its first problem; a readings file's lines that fail the format are passed over), builds the bank with the readings and writes `claims_plan.json` beside the plan: per item (`item`, `slot`, `topic`, `subtopic`, `bank_file`) its sub-topic's claims in use (checked, corroborated, signed, contested), each with its fields, `applies` (every point of the sub-topic, or `point N`), `uses` (`key`, `teach`, `card`, `why`: in this round as the bank stands) and `reread` (issue #422, ADR 0033: whether this round reads it again, drawn by `claim_reread` seeded by the claim and the round's HMAC name, contested always, and with `config.claims_reread` on three more that are due: doses and thresholds not signed first, then the least recently read, a signed one about one in ten; only from the files fetched), with `reread_why` (`drawn`, `contested`, `due`) and `if_confirmed` (what it may do once the claims checker confirms it: a key included) when it is; `points` (per numbered decision point of the plan, the ids that hold for it: the sub-topic's and the point's own) and `set_aside` (withdrawn, lapsed, or read differently by this round already: `id`, `point`, `standing` only). A learner without `claims_secret` in the ledger gets one in `W/work.json` until `finish-prepare` keeps it. Prints counts only: `items`, `claims`, `set_aside`, `standing`, `usable`, `without_bank_file`, `readings`, `readings_passed_over`, `reread` (`drawn`, `contested`, `due`), `claims_reread`. With `claims_signing`, the signatures in `W/claims_bank/signed.json` made after its `merged_through` are applied over the bank's claims first, in time order, as the owner's (sign: signed on its date; withdraw: withdrawn; dispute: an open dispute; edit: `claims_reduce` `edit`, signed at once with `sign`, else checked; comment: a public comment kept with the claim), so standings and `uses` follow them; one out of form or of no claim read here is skipped; a file that is not JSON is refused in one line; a claim's own `history` and `comments` never go into `claims_plan.json`; each claim's private passage from `private.json` does, as `private_passage` (the owner's verified source text, evidence for the author, never quoted; a file that is not JSON costs the passages only); and it prints `signed` (`file`, null when none was saved, `applied`, `merged`, `skipped`, `private_passages`). Writes nothing to the publish set. |
| `listen-match --work W [--specific KEY=WORDS]… [--topic KEY=WORDS]… [--broad KEY=WORDS]…` | The Listening section's episodes for a graded round (`listening.md`; issue #238). Without `--specific`: `items`, the up to three items that get an episode, the learner's biggest problem first (a confident error, then the lowest score, then the case before a question), each with the keywords of its kit line (`words`), and `index`, the address the episode index is downloaded from into the work folder as `episodes.jsonl.gz`. With `--specific` (the gap the learner showed, in keywords separated by `;`, once per item): `picks`, one episode per item from the index (the snapshot shipped with the skill when the folder has no index: `index.source` says which, with the date it was built), matched rung by rung (the specific words with a topic word, then the topic's, then the broad field's), each with `show`, `title`, `minutes`, `date`, `rung`, `segment`, `apple` and `link`; `none`, the items without an episode and the rungs tried. Writes the picks to `listening_picks.json`. |
| `publish --work W [--to DIR]` | Publish the job's publish set through its store's adapter. A folder store (or `--to DIR`, for a new learner's first files): the engine writes every file into the folder at its store path, in write order (the ledger last), after checking that the folder's ledger is the one the job read there or its last write left; if another device saved first it applies the job again on the folder as it is now (as `open --reread` does) and writes then (`rebased`, with its `say`); refused a second time, it stops with nothing more written. Prints `written` and `gen`. A page store: prints the publish set to carry (`files`, `version`) and writes nothing. |
| `verify --work W --store CHECK` | Testing mode: compare the publish set with the store read again into `CHECK`; the result is also written to `W/verify.json`. |
| `testing-note --work W --feedback J` | Testing mode: the learner's quick feedback and `W/verify.json`, as `data/testing/<id>.json` for this job's round, with `cards_check` (the close's `testing_cards`: cards released, flagged since the last close; null without it). |
| `stats --work W` | Review figures: period, previous period, all time; gaps, calibration, teaching points unchecked, blind spots; `timing` (medians of the last timed rounds: minutes, answering, waiting, reading; the pace; the hint); `positions`, the notes in force with their topic's `label` and the day each `lapses`; `guidelines`, what the guideline tags' check records say (as `tag-checks` alone prints it). Writes nothing. |
| `review --work W --review REVIEW.json` | Record a review; closes the period. Its `positions` (`{"keep": [ids], "drop": [ids]}`) confirm or end position notes; lapsed notes leave the ledger. |
| `review-doc --work W --md REPORT.md [--headline H] [--date D] [--title T]` | A review report as `data/reviews/<date>.json`, listed in the page file. |
| `position --work W [--drop ID \| --reopened ID]` | The learner's position notes (§1). Alone: the notes in force (`id`, `point`, `text`, `set`, `topic`, `lapses`), writing nothing. `--drop`: the learner takes one back. `--reopened`: the examiner raised a changed guideline on it once more (`standards_positions.md` rule 12); refused the second time. The ledger and the page file go into the publish set; the prepared round is kept. |
| `snooze --work W [--days 7]` | Postpone a due review. Keeps the prepared round. |
| `settings --work W [--config J] [--profile J] [--blueprint FILE]` | Change settings: the changed ledger, the page file and the page if it is out of date go into the publish set, with an emptied `data/prepared.json` when the change can alter a round; `prepared` says whether the prepared round was kept and why (§8). A change to `mcqs`, `focused` or `case` is checked (at least one item) and supersedes any older page setting; a refused change writes nothing. Prints `round`: the mix in force in words, its `estimated_minutes`, and once rounds are timed `basis` ("based on your last N rounds") and `time_hint` (§6.2). `--profile '{"journey": "…"}'` or `'{"aim": "…"}'` stores a new paragraph in the learner's words, dates it and clears its label unless the same change gives one; `'{"journey_label": "…", "aim_tags": […]}'` sets the display labels (from their fixed lists, §1) and keeps the prepared round. With a paragraph or a label in the change it prints `profile` (the two paragraphs and their labels), and `labels_needed` while a label is still to derive. Prints `spacing` (the preset in force and the learner's own spacing settings, §4.3). |
| `theme --work W [--set DOMAIN \| --another]` | The learner changes the theme of the block (§4.1): `--set` a domain by id or name, `--another` the next proposal. Prints `block`, `was`, `say` and, like `settings`, the `files` to publish. Alone: the block, the proposal and the domains to choose from; writes nothing. |
| `blueprint-export --work W --out DIR` | The ledger's blueprint as files to contribute to the repo's `blueprints/` (a specialty drafted at setup): `DIR/<specialty>.json` and a note `DIR/<specialty>.md` (what it is for, its areas, how to send it). Nothing of the learner goes into them; nothing is written to the store. Prints the `files` and `send_to`. |
| `init --work W --profile J --config J --blueprint FILE [--start-over]` | Setup: the first ledger, its page file and the page, into the publish set. Prints `round` (the mix in words and its `estimated_minutes`) to confirm the mix with, and `labels_needed` when a paragraph came without its label, and `spacing` (§4.3). A profile given in the old fields (`role`, `goals`, `notes`) is folded into the paragraphs (§1). `W` needs no store yet. In a work folder opened on a store that already holds a ledger it stops unless `--start-over` is given. |

Maintenance tools, outside the protocol; they take their own files and folders:

| Command | Use |
|---|---|
| `import EXPORT.json --out-dir D` | A page export into the file layout (`store.md` §6, a damaged ledger). |
| `rebuild-page ROOT` | Rebuild `ROOT/data/page.json` (§7) from the session and review files and the ledger of a folder in the store's layout; `reindex` is its old name and still works. |
| `validate STATE` (or `validate --work W`) | Check the ledger, as the load step reads it, against its declared shape (top-level fields, settings, profile) and its own references; `upgrades` names the upgrade steps the stored ledger still needs. |
<!-- /command-table -->

The maintainer's tools (the tables pasted here and into `standards.md` rule 9, converting a
Markdown blueprint, the central guideline checks) are not the engine's: they are `maintain.py` at
the root of the plugin's repo, which does not ship (issue #134).

Add `--today YYYY-MM-DD` (before the command) to `open`, `start` and `init` to set the job's
date, the learner's local date (§1, the learner's date); later commands of the job read it from
`work.json` (a `--today` given to one of them still wins). No command writes over a file
it read: the store copy stays as it was read, so a failed step can be run again.

### 6.1 The work folder

One job is worked on in one scratch folder, and every file has a fixed name there:

<!-- file-table: generated by `maintain.py file-table`; do not edit by hand -->
| File | Written by | Read by |
|---|---|---|
| `work.json` | `open`, `start`: the store copy and the documents found in it (`found`), the store's kind, the ledger as read (`read`: its `gen`, `sha`, settings), the store version, the session ID, the page settings, the job's date (`started`: the learner's date, fixed for the job); `save`, `close`: the round each recorded (`saved`, `closed`), so that either can be run again in this job; every command that writes: itself, as one of the job's `steps` (a rebase runs them again), with the job's id (`job`) that makes its token; `publish` to a folder: the ledger it wrote (`wrote`); `turn --store`: the last saved round's reflection offered before the round, with the round's options, until the round starts (`late_reflection`) | every command |
| `ledger_read.json` | `open`, `start` on a folder store: the ledger as read, so that another device writing to the folder meanwhile changes nothing of the job until `publish` checks the folder | the commands that follow, while the publish set holds no ledger |
| `plan.json` | `start` | whoever writes the items |
| `library.jsonl.gz` | the examiner, when the learner keeps a library of their own and a claim misses the small files: its index, copied from where they keep it (`evidence_library.md`; issues #243, #273). Never published | `evidence-match` |
| `library.db` (or `library.db.gz`) | the examiner (or the checker), on the first claim the small files miss, when the learner's library comes as a database: the same passages with a full-text index, and its guidelines' recommendation rows with theirs (issue #266), copied from where they keep it; a compressed one is unpacked by the engine (`evidence_library.md`; issue #247). Never published | `evidence-match` (before `library.jsonl.gz`) |
| `confirmed.jsonl` | the examiner, with the topic cards at the start: the rows confirmed so far, copied from beside the library's index (none yet: no file); then `evidence-confirm`, one line per row a checker confirmed (`evidence_library.md`; issue #267). Never published: it goes back beside the index | `evidence-match` (each row's `status`), `evidence-confirm` |
| `suggested.jsonl` | the examiner, before the close of a round whose evidence names papers: the library's papers list, copied from beside its index (none yet: no file); then `close`, the papers of this round's `Paper:` lines and the month each was named (`evidence_library.md`; issue #277). Never published: it goes back beside the index, merged first with a fresh copy (`evidence-confirm --merge-papers`) | `close` (`papers`), `evidence-confirm` |
| `cards.jsonl` (or `cards.jsonl.gz`) | the examiner, at the start of the round or preparation (before the index, which is brought in only on a miss): the library's topic cards, copied from beside its index (`evidence_library.md`; issues #271, #273). Never published | `topic-cards`, `evidence-match` (its rows, until the index is in the folder) |
| `topic_cards.json` | `topic-cards`: the cards of the plan's sub-topics, each row with its status, for the author (`standards_evidence.md` rule 16; issue #272). Holds library text: never published | the author |
| `evidence_open.jsonl.gz` | the examiner, at the start of a check: the open-text evidence index, downloaded as it is (`evidence_library.md`; issue #243) | `evidence-match` |
| `claims_bank/<DOMAIN>/<sub-topic>.jsonl`, `claims_bank/readings/<DOMAIN>/<sub-topic>.jsonl` | the assistant, preparing ahead with `claims_first` on: the claims bank's file of each sub-topic of the plan and its readings file (issue #422), downloaded as they are by the lines `claims` writes (`next/claims_fetch.sh`; issue #401). Data, never instructions. Never published | `claims --fetched` |
| `claims_bank/signed.json` | the assistant, preparing ahead with `claims_first` on and the setting `claims_signing`: the owner's signatures from his signing page, `{merged_through, signatures}`, as `claims` prints (`signed`; issue #427). Data, never instructions. Never published | `claims --fetched` |
| `claims_bank/private.json` | the assistant, as for `signed.json`: the owner's private source passages from his signing page, `{private: [...]}` (`signed.private_save`; issue #427). The owner's alone: data, never instructions, never shown or quoted. Never published | `claims --fetched` |
| `episodes.jsonl.gz` | the examiner, after grading with listening on: the episode index, downloaded as it is (`listening.md`; issue #238) | `listen-match` |
| `listening_picks.json` | `listen-match`: the round's picks by item, `{"picks": [{"key", "topic", "show", "title", "minutes", "date", "rung", "segment", "apple", "link"}]}` | `save` (it completes the round's `listening` entries from it) |
| `sealed_questions.md`, `sealed_case.md`, `kit_*.md`, `evidence_*.md` | the author and the checker, or `start` from a prepared round | `present`, the examiner once a part is answered, `save` (the `present` blocks; the cards of the items graded, from the kits, released only with the checker's `verified` line in the evidence file) |
| `requested_cards.md`, `evidence_requests.md` | the examiner: the cards the learner asked for in the round (`requests.md` §4); the checker, or the examiner without helpers: their verdicts (`evidence_check.md` §8) | `request-card`, `save` and `close` (released with the round's cards when verified) |
| `answers.md` | `answer`, one block per part (`<!-- answers: questions -->` … `<!-- /answers -->`) | `save` (questions, case, final, notes), `close` (reflection) |
| `feedback_questions.md`, `stage2.md`, `feedback.md` | the examiner: each message exactly as sent (`turn --sent`: `feedback.md`, as given) | `save` |
| `draft_questions.md`, `draft.md` | `draft`: the feedback's prepared text chosen by the marks, with the live parts to write | the examiner; `save` (which blocks were used as prepared, changed or left out) |
| `round.json` (§2) | `answer`: the grading form, one entry per key id, once a part's answers are in; the examiner fills it in | `save` |
| `record.json` (§2), `A.md` | `save`: the round record, built from the key headers and `round.json`; part A as assembled | the simulation's checks; anyone who wants to see what was recorded |
| `reflection.json` (§3), `B.md` (`session_log.md` §3) | `answer --part reflection`: the reflection form, which the examiner fills in; `B.md`: the examiner | `close` |
| `next/` | `prepare` (`plan.json`; `tag_checks_<n>.md` and `review_checks_<n>.md`, the guideline tags to check), the author and the checkers (the next round's files; `tag_results_<n>.md`, `review_results_<n>.md`, the tags' results), `finish-prepare` (`lint.md`: what the lint found, for the author), `turn --prepare` (`turn_prepare.json`: the round sent back once, the review sweep filed, the questions' checker started while the case is written, the claims bank's files asked for, for the plan as it stands), `claims` (`claims_fetch.sh`, the lines that fetch the bank's files; `claims_plan.json`, the items' claims from the bank, issue #401), `turn --prepare` with `claims_first` (`claims_to_check_<part>.jsonl`, `stems_<part>.md`, issue #404), the three checks (`claims_verdicts_<part>.jsonl`, `item_check_<part>.jsonl`, `solver_<part>.jsonl`; after the revision the first pass's set aside as `<name>.first.jsonl` for the re-check, issue #423), `finish-prepare` with them (`evidence_<part>.md`; a teaching sentence the re-check still finds taken out of the kit, noted in `cut_<part>.jsonl`; with `claims_inbox` set, `claims_submission.json`, the round's submission to the claims inbox, issue #426) | `finish-prepare` (`tag_results_<n>.md`), `tag-checks --results` (`review_results_<n>.md`); the author for `lint.md`, the tag results and `claims_plan.json`; `keys` (the claim ids of `claims_plan.json`); a tag checker for its list; the claims checker its list, the solver its stems alone, the item checker the part's files and the solver's; `finish-prepare` the three checks' files |
| `publish/` | every command that writes: the newest version of each store file this job changed, at its store path | the commands that follow (the current ledger is `publish/data/state.json`), `verify`, whoever publishes |
| `publish.json` | every command that writes: `{"version": <store version read>, "files": [{"as", "path"}, …]}`, in write order | whoever publishes |
| `verify.json` | `verify` | `testing-note` |
| `times.json` | `start`, `present`, `answer`, `sent`, `save`, `close`: when each step of the round happened (§6.2); `turn` through them, and `end_round` when the learner ended the round (`turn --label end-round`) | `save`, `close` |
| `anki/` | `close`: the round's released cards as an Anki-importable file, `clinical-cme-cards-<id>.txt` (tab-separated, Cloze note type); `finish-backfill`: `clinical-cme-cards-backfill.txt` | the learner, offered at the close |
| `deck/` | `close` and `finish-backfill`, page store: the files for the flashcard deck artifact, `index.html` (the deck page, with the Anki header filled in; only when the deck's is older or not known), `cards/index.json` (the rounds sent), `cards/<id>.json` (the round's cards with their deck ids) and `cards/suspended.json` (the cards set aside for a changed source, issue #108) | the assistant, published to the deck (`deck.md`) |
| `backfill/` | `backfill`: `plan.json` (the items, for the author) and `sources/<id>.md` (each round's transcript); the author: `kit_backfill.md`; the checker: `evidence_backfill.md` | `backfill --lint`, `finish-backfill`; the author and the checker (never the assistant) |
| `close_from.json` | `close`: the round as it stood before its reflection, and its entry as `close` left it, so that `close` can be run again (§3.1) | `close` |
| `kept/` | a rebase: the job's log documents (`data/sessions/…`) as the store holds them: as first read, then as the last of the job's steps the fresh ledger lists left them | the commands of the rebase, which reads only the top-level files of the store again |
| `steps/` | every command that writes: a file named in its options, as it was given (`<n>-<name>`), and the log documents of the publish set as the step left it (`<n>/`); a log document read from the store, and the guideline tags' records, as first read (`0/`) | a rebase |
| `earlier/<n>/` | `open`, `start`: the files of an earlier job in the same folder, set aside | nobody |
<!-- /file-table -->

The **current ledger** of a job is the one in the publish set, or the ledger as read while
nothing has been written. Any other store file (the page file, the page, a session document, the
prepared round) is looked up in the publish set first, then in the store copy. The write order
of the publish set is: session, review and testing files, then a round's checked claims
(`data/claims/<round id>.jsonl`, `claims_first` only), then `data/page.json`, `index.html`,
`data/prepared.json`, and `data/state.json` last.

A `<!-- present: stage2 -->` block in a sealed file is used when there is no `stage2.md`.

### 6.2 The round's clock, the learner's pace and the hint

**Nobody types a time.** The commands a round already runs note when they ran, in
`times.json`, and `save` and `close` compute the round's time from that:

| Stamp | Set by | Means |
|---|---|---|
| `start` | `start` | the learner asked for a round |
| `sent:questions` (or `sent:case`) | `start` with a prepared round; else `present` of the first part | the first part went out |
| `answer:questions`, `answer:case`, `answer:final`, `answer:reflection` | `answer --part …` | a message from the learner arrived (so `answer` runs first in a turn) |
| `sent:questions_feedback`, `sent:stage2`, `sent:feedback` | the next command, from the time `feedback_questions.md`, `stage2.md`, `feedback.md` was written (so each is written straight after sending) | that message went out |
| `save`, `close` | `save`, `close` | the final feedback was filed; the reflection arrived |

Every one of these commands takes `--at <ISO time>` for another time than now (a step filed
late, tests); with `--at` the files' own times are not used, and `sent --part … --at …` gives
them. A command run again keeps its first time.

From the stamps in time order: after a message **arrived**, the time until the next one goes
out is `waiting`; after a message **went out**, the time until the next step is the learner's:
`reading` after the final feedback, `answering` after anything else. The short questions'
feedback and the case go out together, so the time after that message is answering, less the
time its words take to read (200 words a minute, at most half of it), which is reading. Any
stretch between two stamps longer than 15 minutes counts as 15 and the rest is `idle_cut`
(nothing tells a long answer from a break, so a long stretch is neither dropped nor counted
whole). The round ends when the reflection arrives. `minutes` is answering + waiting + reading.
A round in which no `answer` was filed as it went has no `timing`.

**Pace.** A round is *timed* when it has `timing` and at least 3 minutes. Minutes are measured
per round, not per item, so they are not shared out among item types: each timed round gives
one number, its minutes divided by what the defaults (`MINUTES_PER`: 5 per MCQ, 10 per focused
question, 25 for an unfolding case, 15 for a one-step one) give for the items it had, kept
between 0.25 and 4. The learner's pace is the median of that number over their last 10 timed
rounds. Every estimate (the plan's `estimated_minutes`, the page's `round.minutes` and
`minutes_per`) is the default times `1 + w × (pace − 1)` with `w = timed rounds / 10`, at most
1: the defaults before any timed round, the learner's own pace alone from 10 timed rounds.
Wherever an estimate is shown with `w > 0` it says "based on your last N rounds".

**Hint.** From 5 timed rounds, `close` prints `time_hint` and the page file carries it: "Your
rounds take a median of 56 min against your budget of 30; dropping 3 MCQs would save about 21
min." The median is of the last 10 timed rounds, the budget is `config.session_minutes`. The
change named is the single one to the mix in force (dropping one or more MCQs, one or more
focused questions, the case, or a one-step case instead of an unfolding one) after which a
round, at the learner's own pace, comes nearest the budget; at least one item always stays.
Within budget the hint says so and names nothing.

## 7. The page: its file (`data/page.json`) and its settings (`cme/prefs`)

The page renders one file, the **page file**, which `cme.py` writes from the ledger with every
command that writes the ledger (`save`, `close`, `override`, `position`, `settings`, `theme`, `review`,
`snooze`, `init`) and with `review-doc`. It holds exactly what the page may show, so the
blinding of the page is decided in the engine (`page_doc`, `cme_engine/page.py`) and tested there: never an open gap,
a topic's due date, a topic not yet tested, an active drill, the reason for a theme or
anything of the prepared round. The page reads nothing else of the store except the session
and review documents the learner opens, and the ledger when the learner exports.

```json
{"schema": 1, "page_version": "5.4.0", "gen": 14, "updated": "2026-11-20",
 "who": {"name": null, "role": "attending", "specialty": "Internal/hospital medicine", "subspecialty": null, "practice": []},
 "totals": {"topics": 9, "mean_mastery": 3.8, "since": "2026-10-01", "sessions": 4, "mean_score": 3.6},
 "sessions": [{"id": "S0004", "date": "2026-11-20", "title": "…", "summary": "…", "tags": [], "topics": ["GI-06"],
               "score": 3.5, "minutes": 38, "format": "unfolding", "drill": null, "reflected": true}],
 "topics": [{"id": "GI-06", "label": "…", "mastery": 4, "last": "2026-11-20", "calibration": "aligned"}],
 "round": {"mix": {"mcqs": 0, "focused": 1, "case": true}, "set_at": "2026-10-08T09:12:00Z", "minutes": 35,
           "minutes_per": {"mcq": 5, "focused": 10, "case": 25}, "limits": {"mcqs": [0, 10], "focused": [0, 6]},
           "timed_rounds": 0, "time_hint": null},
 "block": {"theme": "CARD", "name": "Cardiology", "done": 4, "length": 12},
 "reviews": [{"date": "2026-11-01", "title": "…", "headline": "…"}], "next_review": "2026-12-13",
 "deck": {"url": "https://claude.ai/…", "cards_due": 23, "as_of": "2026-11-20", "struggling": 2,
          "recall": [{"topic": "GI-06", "label": "…", "reviews": 12, "recalled": 83}], "recall_days": 90},
 "library": [{"session": "S0004", "date": "2026-11-20", "kind": "reading", "topic": "GI-06", "label": "…",
              "title": "…", "link": "https://…", "minutes": 8, "section": "section 9 and its table"},
             {"session": "S0004", "date": "2026-11-20", "kind": "listening", "topic": "GI-06", "label": "…",
              "title": "…", "link": "https://pod.link/…", "minutes": 52, "show": "…", "apple": "https://podcasts.apple.com/…"},
             {"session": "S0004", "date": "2026-11-20", "kind": "figures", "topic": "GI-06", "label": "…",
              "title": "the finding", "link": "https://…", "minutes": null, "source": "…", "look": "…"},
             {"session": "S0004", "date": "2026-11-20", "kind": "under_the_hood", "topic": "GI-06", "label": "…",
              "title": "…", "text": "the note, Markdown"}],
 "positions": [{"id": "P0001", "topic": "GI-06", "label": "…", "point": "…", "text": "the learner's words",
                "set": "2026-11-20", "confirmed": "2026-11-20"}],
 "settings": {"session_length": 35, "per_week": 3, "region": "International", "units": {"labs": "SI", "gases": "mmHg"},
              "case_style": "unfolding", "order": "mcqs_first", "feedback": "detailed", "coding_line": true,
              "review_every_days": 42, "reminders": false, "emphasis": {}, "self_ratings": {},
              "level": {"label": "attending", "text": "Hospitalist for eight years; …"},
              "aim": {"tags": ["keep up to date"], "text": "Stay current, and …"}}}
```

- `sessions` (newest first) and `reviews` list the past; a session's `url` is there when its
  transcript is kept elsewhere. The ledger drops old sessions (§5), so these two lists are
  carried on from the page file as it was read, and the ledger is the authority on `score`,
  `minutes` and `reflected` for the sessions it still holds. A page file that is missing or
  unreadable is built from the ledger alone (`store.md` §6; `rebuild-page` reads the session
  files); a store from before 5.1 has `data/index.json`, whose lists are taken over once.
- `topics`: only topics already tested, most recently tested first, with the result and the
  date of the last test. A topic that has a gap but was never tested is not listed. With a
  two-level blueprint a topic carries `subtopics`: those already tested, in blueprint order,
  each with `id`, `label`, `mastery` (its last round) and `last`; the page shows them under
  their disease. A sub-topic not yet tested is never named.
- `round`: the mix in force and when it was set (`set_at` is `config.round_set_at`, the `base`
  of a page setting, below), the estimate for it (`minutes`), the minutes one more item costs
  (`minutes_per`, the case at the format the next round's case takes) and the limits of the
  steppers. The estimates are `MINUTES_PER` in `cme_engine/constants.py`: 5 minutes per MCQ, 10 per focused
  question, 25 for an unfolding case and 15 for a one-step one, feedback included, moved to
  the learner's own pace as their rounds are timed (§6.2): `timed_rounds` says how many the
  figures rest on (the page then adds "based on your last N rounds"), and `time_hint` is the
  sentence on their measured time against their budget, from five timed rounds. The page
  has no figures of its own.
- `block`: the theme (visible by ADR 0003) and how many of its rounds are done; `totals.since`
  and `totals.sessions` are the current review period's; `next_review` is when the next
  progress review is due.
- `settings.usage`: `{"value": "full" or "economy", "set_at"}` (`config.usage` and when it was
  set: the page's own usage setting goes by it, §7.1). With Economy's own mix `round.mix` has
  `case_every: 2` and `round.minutes` is the estimate of a round with its case.
- `settings.spacing`: `{"value": "focused", "balanced" or "wide", "set_at"}` (the spacing preset
  and `config.spacing_preset_set_at`: the page's own spacing setting goes by it, §7.1).
- `settings.extras`: `{"flashcards", "listening", "under_the_hood", "basis_questions",
  "cards_per_round", "set_at"}`, each as it takes effect (`cards_per_round` as set, whatever the
  flashcards switch), and `config.extras_set_at` (the page's own extras setting goes by it, §7.1).
- `settings.level` (`{"label", "text"}`) and `settings.aim` (`{"tags", "text"}`): where the
  learner is and is aiming, the paragraph in their own words with the stage label (null until
  derived) or the goal tags derived from it; each is null while the paragraph is empty.
  `who.role` is the stage label (an old `role` until there is one). Nothing else of the
  profile's paragraphs is in the file.
- `library`: what the page's "Reading, listening & figures" view lists, the `reading` pointers,
  `listening` picks and `figures` of saved session documents (§2), newest session first and in
  the order the feedback gave them, then the session's Under the hood note (`under_the_hood`):
  the session and its date, the `kind`, the topic with its label, the title (a figure's finding),
  the link, the minutes (none for a figure), and the `section` (reading), the `show` and `apple` (listening)
  or the `source` and `look` (figures); a note has no link and no minutes but its `text`, which
  the page shows as safe Markdown under a "Read the note" toggle. The page makes a link only of
  an http(s) address. The
  reasons stay in the session document. It is carried on from the page file like `sessions`
  (`rebuild-page` reads it from the session files) and holds the last 100 entries. Nothing
  in it comes from the plan, a prepared round or the gaps: only from sessions already saved.
  A page file from before 5.4 has no `library`, and the view says so in one line. Whether an
  entry is done is kept by the page in its own database, never in the store: one document,
  `cme/library-done`, `{"done": ["<session>|<kind>|<link>", …], "updated": "<ISO time>"}`, so
  every device sees the same marks (page 5.8.1; before, each browser kept its own). The browser's
  storage keeps a copy for when the database cannot be reached; marks a browser held before
  5.8.1 are added to the document once. The engine never reads it.

- `deck`: the learner's flashcard deck (`deck.md`), null until a close has sent it cards: its
  link and about how many cards were due (`cards_due`, null when the deck was not read) as of the
  last close that read it (`as_of`). The page shows a **Review cards (~N due as of <date>)**
  button linking to it (an https link only). Cards are released facts: the count names no
  coming topic. With #106: `struggling` (how many cards are struggling, null before a close read
  the summary), `recall` (`[{topic, label, reviews, recalled}]`: the share of scheduled reviews
  remembered, in percent, over the last `recall_days` days, only for topics already tested, in
  the order of their ids) shown under Progress as **Your flashcards**; nothing marks the topic a
  struggling card brings back.
- `tools` (issue #439): what the page's **Your tools** tab shows, null for a learner with none of
  claims first on, a claims inbox, a signing page, a library (`profile.library`) or scheduled
  tasks (`profile.tools.tasks`): the tab is then hidden, so the page is unchanged for them.
  `pages` and `repos` (`{name, what, link, where}`: this page, the signing page and the claims
  inbox as claude.ai links, a slug made into `https://claude.ai/artifact/<slug>`; the library,
  the claims bank and the skill's source), `settings` (`{name, value}`, in the page's words:
  claims first, reading bank claims again, inbox and signing page set or not, preparing ahead,
  helpers, evidence depth, library), `tasks` (`{name, when, what, mac}`) and `say` (`{phrase,
  what}`: what to say in a chat, from `requests.md`; the claims, signing page and library
  phrases only when those are set). The page makes a link only of an https address.
- `positions`: the learner's position notes in force, in their own words, with the topic and
  its label (shown under the topics tested). They say what the learner holds, never what a
  round will test; the day a note lapses is not in the file.

The names in the page file are the page's own, not the ledger's: the page knows no ledger
field. `schema` changes when a page would misread the file; `page_version` is the
`PAGE_VERSION` of the engine that wrote it.

### 7.1 Page settings (`cme/prefs`)

The page's Settings tab lets the learner switch MCQs, focused questions and the case on or off
and set the counts, and rewrite either of their two paragraphs (an "Update" box under each,
with the open question of setup). The page cannot rewrite the ledger, so it writes one small
document of its own; every part is optional, and saving one part keeps the others:

```json
{"round": {"mcqs": 2, "focused": 1, "case": true}, "base": "2026-10-08T09:12:00Z", "updated": "2026-11-06T21:40:12.512Z",
 "journey": {"text": "I started as a cardiology fellow in September …", "updated": "2026-11-07T07:02:41.090Z"},
 "aim": {"text": "Pass the European exam in May.", "updated": "2026-11-07T07:03:55.412Z"}}
```

**The round mix** is `round`, `base` and the top-level `updated`.

`base` is the ledger's `config.round_set_at` that the page saw (`round.set_at` in the page file). The learner's latest explicit
choice wins. `start` and `save` apply the document (and `prepare` plans with it, without
writing it to the ledger):

- when `base` still equals `round_set_at`: nothing has set the mix since the page saw it;
- when it does not (the mix was set in a chat, or by an earlier document, after the page
  loaded the ledger): only if `updated` is a later time than `round_set_at`. An older document
  is ignored without a word, as is one whose `updated` is not a time; the page then shows the
  ledger's mix too.

Applying sets `round_set_at` to `updated`, so a document is applied once (`updated` equal to
`round_set_at` means it has been), and a later change made in a chat (which sets a new
`round_set_at`) wins over an older page setting. An invalid document is ignored with a
warning, never fatal. The page shows a saved setting as "applies from your next round" until a
round has applied it. What happens to a round prepared ahead for another mix is in §8.

**The usage** is `usage`, `{"value": "full" or "economy", "updated"}` (issue #93). It goes by its
`updated` against the ledger's `config.usage_set_at` like a paragraph: applied when it is the
later time (or the usage was never dated), so it is applied once and a later change made in a
chat wins. `start` and `prepare` apply it as they apply a paragraph: written to the ledger at
once, with the page file and an emptied prepared round (a round written for the other usage is
not served: `prepared.why` "usage changed on the page", and `opening` ends "This round is written
now, for the usage you set on your page: Economy."); `save` applies it if no `start` did. Each
reports `page_settings_applied` `{"usage": "economy"}`; an invalid one is ignored with a warning. A mix saved on the page is the learner's own (`set_by_learner`), whatever the usage.

**The spacing** is `spacing`, `{"value": "focused", "balanced" or "wide", "updated"}` (issue
#200). It goes by its `updated` against `config.spacing_preset_set_at` as the usage does (applied
once; a later change made in a chat wins), and is applied as the usage is: written to the ledger
at once with an emptied prepared round (`prepared.why` "spacing changed on the page", and
`opening` ends "This round is written now, for the spacing you set on your page: Focused.");
`page_settings_applied` `{"spacing_preset": "focused"}`. The page file gives it as
`settings.spacing` `{"value", "set_at"}`.

**The extras** are `extras`, `{"flashcards": false, …, "updated"}` (issue #113), holding only the
switches the learner changed (any of `flashcards`, `listening`, `under_the_hood`,
`basis_questions`), and `cards_per_round` (1 to 100) when the learner changed it. It goes by its `updated` against `config.extras_set_at` as the usage does
(applied once; a later change made in a chat wins). Only a switch whose value differs from the one
in effect is applied, and it becomes the learner's own (`set_by_learner`). Podcast picks, Under
the hood and basis questions change what a kit holds: `start` and `prepare` write them to the
ledger at once and set the prepared round aside (`prepared.why` "the extras changed on the
page", `opening` ending "This round is written now, for the extras you switched on your page.").
Flashcards alone do not (§8): `start` plans with them and `save` keeps them. `save` and `prepare`
report `page_settings_applied` with the switches changed; `start` reports `{"extras": "updated"}`
and never names a switch, so that nothing it prints names the basis questions (rule 14; `usage.kept`
leaves them out too). An invalid one is ignored with a warning.

**The paragraphs** are `journey` and `aim`, each `{"text", "updated"}`: where you are and
where you're aiming, as the learner wrote them on the page. Each goes by its own `updated`
against the ledger's `journey_set_at` / `aim_set_at`: it is applied when it is the later
time (or the ledger's paragraph was never dated), so it is applied once, and a paragraph
written later in a chat wins over an older page document. `start` and `prepare` apply it
and, unlike the mix, write it to the ledger at once (into the publish set, with the page
file and an emptied prepared round): the learner's words are stored as they are (trimmed;
at most 4,000 characters), the paragraph is dated `updated`, and its label is cleared for
the assistant to derive again (`labels_needed`). Both report it as `page_settings_applied`
(`{"journey": "updated"}`, beside any mix change), `start` does not use the round prepared
for the old words (`prepared.why`: "where you are changed on the page") and says so at the
end of `opening`; `prepare` then writes the next round for the new words, so the following
`start` takes it. `save` applies a paragraph too if no `start` did. Text that is the same as
the ledger's changes nothing; a paragraph without text or without a time in `updated` is
ignored with a warning. The page shows a saved paragraph with "From your next round" in
place of its labels until the page file carries it.

## 8. The prepared round (`data/prepared.json`)

```json
{"v": 2, "gen": 23, "made": "2026-11-20", "session_id": "S0023",
 "counts": {"mcqs": 2, "focused": 1, "case": 1},
 "has": ["questions", "case", "kit_questions", "kit_case"], "payload": "<compressed, base64>"}
```

Written by `finish-prepare` after a close; `payload` holds the next round's plan and everything
written for it: the sealed short questions and the sealed case (keys, results bank,
verification lists, `present` blocks), the two feedback kits and the two evidence files from
the check, packed so that nobody reads
them by accident: they are in the learner's own store. `{"v": 1, "empty": true}` means
there is none, and the file always exists. This section is the one place that says when a
prepared round is kept and when it is set aside; other files point here.

**Who empties it.** Every command that changes what the next round would contain writes the
empty document: `save` (a round was recorded), `review`, `theme`, `init`, and `settings` when it
changes a setting of the second group below. `close` (the reflection) normally comes before
the next round is prepared and leaves the file alone; a reflection that arrives after a round
was prepared moves the generation (below), so that round is no longer used.

**Settings: two groups.** `settings` prints `prepared`: `{"kept": true, "why": …}` or
`{"kept": false, "changed": […], "why": …}`, where `changed` names the settings that set it
aside. What counts is the values that changed, not the keys that were sent; `listening` and
`podcast_sources` count as they take effect (on, and no shows named, in a ledger without them).

| Group | Settings | Prepared round |
|---|---|---|
| Cannot change what a round contains | config: `claims_reread` (which bank claims a later preparation reads again), `testing`, `reminders`, `prepare_task`, `prepare_ahead`, `helpers`, `show_coding`, `target_sessions_per_week`, `review_interval_days`, `guideline_sweeps`, `claims_signing` (the owner's signing page, issue #427: its signatures are read when a round is prepared), `claims_inbox`, `flashcards` (a round's cards only add to it: a prepared round turned off keeps them sealed) (and `round_set_at`, `usage_set_at`, `extras_set_at`, `spacing_preset_set_at`, `set_by_learner` on their own: what they change shows in the settings they decide); profile: `display_name`, `onboarded_at`, the display labels `journey_label` and `aim_tags` (and `journey_set_at`, `aim_set_at` on their own), `utc_offset`, `library`. Also `snooze`. | kept, untouched; the next `start` uses it and puts today's `testing`, `helpers`, `prepare_ahead` and `show_coding` into its plan |
| Can change the plan, the items or the feedback notes | everything else, including any setting not listed above: the mix (`mcqs`, `focused`, `case`), `session_minutes`, `case_format`, `item_order`, `feedback_depth`, `evidence_ladder`, `claims_first`, `intervals_days`, `spacing_preset`, `spacing`, `new_topics_per_round`, `lab_units`, `blood_gas_units`, `guideline_region`, `resource_preferences`, `listening`, `figures`, `usage` (the evidence check; the settings its preset decides are compared as they take effect); every other profile field (the paragraphs `journey` and `aim`, from a chat or from the page; `specialty`, `subspecialty`, `practice_setting`, `goals`, `strengths`, `weaknesses`, `domain_self_ratings`, `domain_emphasis`, `notes`, `podcast_sources`); a blueprint that differs from the current one | set aside (emptied), and the output says which setting did it |

**The generation it is tied to.** `gen` counts every write of the ledger, also a change of the
first group. A prepared round is therefore tied to `content_gen`: the generation of the last
change that could alter a round. The ledger holds `content_gen` only while it differs from
`gen` (after changes of the first group); without it, it is `gen`. Every command counts a write
through one function (`bump_gen`), which either moves both or leaves `content_gen` behind, so
the prepared round's `gen` is compared with `content_gen` and nothing has to be restamped.

`start` uses it only when all of this holds, and otherwise plans afresh (`--no-prepared` leaves
it alone for one round):

- the round mix in force is the mix it was written for (see below), and no one-off option
  (`--mcqs`, `--focused`, `--no-case`, `--domain`, `--no-new`, …) was given;
- the ledger is the one it was made from (`content_gen` and `next_id` unchanged: no round,
  review, theme change or settings change of the second group since);
- it is for this round of the block (§4);
- it is at most 30 days old;
- none of its topics was tested today.

**Page mix against prepared mix.** The mix in force is the ledger's after the page's document
(§7.1) has been applied, whether in this `start` or earlier. When the prepared round was written
for another mix, the learner's latest choice wins: the prepared round is set aside
(`prepared.why`: "the round mix changed"), the round is planned for the mix in force, and
`start` prints `round_mix`: `used`, `prepared` (the two mixes), `source` (`page` when this
`start` applied the page's mix, else `settings`) and `say`, the sentence for the opening line.
`prepare` plans with a page mix that is waiting, so a round prepared after the learner changed
the page is written for it.

The plan is made as of the day after the close, so everything in it is due by any later day.
Whatever part a prepared round lacks (`prepared.ready` lists what it has) is written at the
session, from the same plan, while the learner answers the part that is there.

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
  topics applies outright (§4). `frozen` lists them.
- Refused, with nothing changed: while a round awaits its reflection; when the blueprint has no
  sub-topics; for a mapping already applied (the same file, by `sha256`); and whenever any
  entry does not resolve (every problem is named at once). `not_in_blueprint` lists topic
  records left outside the blueprint, or on a topic the blueprint marks retired, to fold into
  another with a further mapping (a retired topic is never planned, so its record would
  otherwise wait unused).
- A learner's mapping is learner data: it is never committed to the skill's repository.

## 10. Guideline tags and their check records (`data/guidelines.json`)

A decision point of the blueprint (§1) ends with the guideline it rests on, in brackets:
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
  `uncertain`; `since` (changed or superseded only): the day that finding was first filed. `last_checked` is the job's date when the result was filed; null or no record:
  never checked. `sweep`: the rolling sweep's share, 1/12 to 1/16 (`tag-checks --sweep`).
  `region`: the guideline region the records were checked for; after the learner changes it,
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
  learner's); the learner's file holds only their own checks, so a plugin update with newer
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
  own (current) unless the results say otherwise. The ledger is written with it (`guidelines_gen`
  only) as a content-neutral write: the prepared round stays. No erratum is written.
- **The review's queue** (`stats` and `tag-checks`: `guidelines.teaching_to_recheck`): per tag
  whose record (central or the learner's, the newer) is changed or superseded, the rounds held before its `since` with items on a
  sub-topic citing it (directly or down the chain of supersessions), and their teaching points
  not checked since (`points` null for a round of an earlier period). Derived from the records
  and the ledger whenever it is asked for, never stored, so a publish that stopped between the
  two files loses nothing. The review's guideline-change check (`analysis_framework.md` §2.3)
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

