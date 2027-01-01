# The page file and the page settings

What the learner's page shows (`data/page.json`, written by the engine) and the settings the page
keeps (`cme/prefs`, §7.1). Section numbers are those of the old single `state_schema.md` (now an
index of these files), kept so that pointers stay stable; a § without a file name is a section of
this file.

## 7. The page: its file (`data/page.json`) and its settings (`cme/prefs`)

The page opens on one file, the **page file**, which `cme.py` writes from the ledger with every
command that writes the ledger (`save`, `close`, `override`, `position`, `settings`, `theme`, `review`,
`snooze`, `init`) and with `review-doc`. It holds exactly what the page may show, so the
blinding of the page is decided in the engine (`page_doc`, `cme_engine/page.py`) and tested there: never that a gap is
open, a topic's due date, a topic not yet tested, an active drill, the reason for a theme or
anything of the prepared round. The page reads nothing else of the store except the session
and review documents the learner opens, `data/blueprint.json` (below) when they open the blueprint,
the card files (`deck.md`), and the ledger when the learner exports.

```json
{"schema": 1, "page_version": "6.1.1", "gen": 14, "updated": "2026-11-20",
 "who": {"name": null, "role": "attending", "specialty": "Internal/hospital medicine", "subspecialty": null, "practice": []},
 "totals": {"topics": 9, "mean_mastery": 3.8, "since": "2026-10-01", "sessions": 4, "mean_score": 3.6},
 "sessions": [{"id": "S0004", "date": "2026-11-20", "title": "…", "summary": "…", "tags": [], "topics": ["GI-06"],
               "score": 3.5, "minutes": 38, "format": "unfolding", "drill": null, "reflected": true,
               "mix": {"mcqs": 0, "focused": 1, "case": true}}],
 "topics": [{"id": "GI-06", "label": "…", "mastery": 4, "last": "2026-11-20", "calibration": "aligned", "times": 2}],
 "round": {"mix": {"mcqs": 0, "focused": 1, "case": true}, "set_at": "2026-10-08T09:12:00Z", "minutes": 35,
           "minutes_per": {"mcq": 5, "focused": 10, "case": 25}, "limits": {"mcqs": [0, 10], "focused": [0, 6]},
           "timed_rounds": 0, "time_hint": null},
 "block": {"theme": "CARD", "name": "Cardiology", "done": 4, "length": 12},
 "reviews": [{"date": "2026-11-01", "title": "…", "headline": "…"}], "next_review": "2026-12-13",
 "deck": {"home": "page", "url": null, "cards_due": 23, "as_of": "2026-11-20", "struggling": 2,
          "recall": [{"topic": "GI-06", "label": "…", "reviews": 12, "recalled": 83}], "recall_days": 90},
 "library": [{"session": "S0004", "date": "2026-11-20", "kind": "reading", "topic": "GI-06", "label": "…",
              "title": "…", "link": "https://…", "minutes": 8, "section": "section 9 and its table"},
             {"session": "S0004", "date": "2026-11-20", "kind": "listening", "topic": "GI-06", "label": "…",
              "title": "…", "link": "https://pod.link/…", "minutes": 52, "show": "…", "apple": "https://podcasts.apple.com/…"},
             {"session": "S0004", "date": "2026-11-20", "kind": "figures", "topic": "GI-06", "label": "…",
              "title": "the finding", "link": "https://…", "minutes": null, "source": "…", "look": "…"},
             {"session": "S0004", "date": "2026-11-20", "kind": "under_the_hood", "topic": "GI-06", "label": "…",
              "title": "…", "text": "", "minutes": 4, "concept": "…", "also": ["…"]}],
 "positions": [{"id": "P0001", "topic": "GI-06", "label": "…", "point": "…", "text": "the learner's words",
                "set": "2026-11-20", "confirmed": "2026-11-20"}],
 "settings": {"session_length": 35, "per_week": 3, "region": "International", "units": {"labs": "SI", "gases": "mmHg"},
              "case_style": "unfolding", "order": "mcqs_first", "feedback": "detailed", "coding_line": true,
              "review_every_days": 42, "reminders": false, "emphasis": {}, "self_ratings": {},
              "level": {"label": "attending", "text": "Hospitalist for eight years; …"},
              "aim": {"tags": ["keep up to date"], "text": "Stay current, and …"}},
 "tools": null, "websites": ["www.example-society.org"],
 "misconceptions": [{"id": "M-G0007", "topic": "RENAL-02", "subtopic": "RENAL-02b", "had": "You took …", "right": "It is …",
                     "session": "S0002", "item": "Q2", "point": "②"}],
 "maintainer": null, "link": "https://claude.ai/artifact/…"}
```

- `sessions` (newest first) and `reviews` list the past; a session's `url` is there when its
  transcript is kept elsewhere. The ledger drops old sessions (`spacing.md` §5), so these two lists are
  carried on from the page file as it was read, and the ledger is the authority on `score`,
  `minutes` and `reflected` for the sessions it still holds. A page file that is missing or
  unreadable is built from the ledger alone (`store.md` §6; `rebuild-page` reads the session
  files); a store from before 5.1 has `data/index.json`, whose lists are taken over once.
- `topics`: only topics already tested, most recently tested first, with the result, the
  date of the last test and how many rounds tested it (`times`, null when not known; also per
  sub-topic, over the rounds the ledger still holds, so it can fall). A topic that has a gap but was never tested is not listed. With a
  two-level blueprint a topic carries `subtopics`: those already tested, in blueprint order,
  each with `id`, `label`, `mastery` (its last round) and `last`; the page shows them under
  their disease. A sub-topic not yet tested is never named.
- `round`: with two rounds that take turns (#759), `other` (the second) and `next` (`"mix"` or
  `"other"`); Economy's own mix comes as two, with its case and without. The mix in force and when it was set (`set_at` is `config.round_set_at`, the `base`
  of a page setting, below), the estimate for it (`minutes`), the minutes one more item costs
  (`minutes_per`, the case at the format the next round's case takes) and the limits of the
  steppers. The estimates are `MINUTES_PER` in `cme_engine/constants.py`: 5 minutes per MCQ, 10 per focused
  question, 25 for an unfolding case and 15 for a one-step one, feedback included, moved to
  the learner's own pace as their rounds are timed (`round_clock.md` §6.2): `timed_rounds` says how many the
  figures rest on (the page then adds "based on your last N rounds"), and `time_hint` is the
  sentence on their measured time against their budget, from five timed rounds. The page
  has no figures of its own.
- `block`: the theme (visible by ADR 0003) and how many of its rounds are done; `totals.since`
  and `totals.sessions` are the current review period's; `next_review` is when the next
  progress review is due.
- `settings.usage`: `{"value": "full" or "economy", "set_at"}` (`config.usage` and when it was
  set: the page's own usage setting goes by it, §7.1).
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
  `listening` picks and `figures` of saved session documents (`round_forms.md` §2), newest session first and in
  the order the feedback gave them, then the session's Under the hood explanation (`under_the_hood`):
  the session and its date, the `kind`, the topic with its label, the title (a figure's finding),
  the link, the minutes (none for a figure), and the `section` (reading), the `show` and `apple` (listening)
  or the `source` and `look` (figures). An explanation has no link, its `text` is empty and its `minutes`
  are its length at 200 words a minute: the page opens the session document for the text and its
  sources (`session_log.md` §2), so that this file does not grow with them. `concept` and `also`, its names, are not shown: the next
  preparation counts repeats by them (`data/concepts.json`). The note of an older round has
  its `text` here. Both are shown as safe Markdown. The page makes a link only of
  an http(s) address. The
  reasons stay in the session document. It is carried on from the page file like `sessions`
  (`rebuild-page` reads it from the session files) and holds the last 400 entries. Nothing
  in it comes from the plan, a prepared round or the gaps: only from sessions already saved.
  A page file from before 5.4 has no `library`, and the view says so in one line. Whether an
  entry is done is kept by the page in its own database, never in the store: one document,
  `cme/library-done`, `{"done": ["<session>|<kind>|<link>", …], "updated": "<ISO time>"}`, so
  every device sees the same marks (page 5.8.1; before, each browser kept its own). The browser's
  storage keeps a copy for when the database cannot be reached; marks a browser held before
  5.8.1 are added to the document once. The engine never reads it. The marks of the last six weeks
  stand, with their day, in a second, small document, `cme/library-recent` (page 6.0.3, #815):
  `{"done": {"2026-12-23": "<code> <code> …"}, "updated"}`, a code the FNV-1a hash (32 bits, hex) of
  the mark's `<session>|<kind>|<link>`. The examiner hands it to `listen-match --done`: what was
  marked is not given again until the six weeks have passed, what was not may be. A mark made before
  6.0.3 counts from the day the page first dates it.

- `deck`: the learner's flashcards (`deck.md`), null until a round has sent some: where they live
  (`home`: `page`, in this page; `own`, still on a deck page of their own, whose link is `url`) and
  about how many were due (`cards_due`, null when the summary was not read) as of the last save or
  close that read it (`as_of`). Cards are released facts: the count names no coming topic. At home
  `page` the count shown is the deck's own, from its summary in the page's database (`deck.md` §5; its
  `queue_ahead` has the number for each of the coming two weeks), and this one stands in when that cannot be read. With #106: `struggling` (how many cards are struggling, null before a close read
  the summary), `recall` (`[{topic, label, reviews, recalled}]`: the share of scheduled reviews
  remembered, in percent, over the last `recall_days` days, only for topics already tested, in
  the order of their ids) shown under Progress as **Flashcards**; nothing marks the topic a
  struggling card brings back.
- `misconceptions` (ADR 0042): what the learner once believed or did and what is right, in the
  examiner's words (the grading form's `note`), with the `session`, the `item` (`Q2`, `case`) and
  the feedback's `point` to open. An entry is the same whether its gap is open or closed and says
  neither, nor a date; by topic. Left out: a gap from the deck or a hidden retest, a topic not tested
  yet, one without its document, and one where the learner's version stands (`disputes.md`: a gap they
  closed, a topic stopped, a higher score of theirs, a dispute won).
- `link`: this page's own address (`settings --link`), null until it was given; `mix` of a
  session: the items as played, null for an old one whose record does not say.
- `maintainer`: `{"signing"}`, a link, only for the owner of a signing page; null for
  everyone else. `signing_view` is true for a learner who signs on this page (#841).
- `bank` (#842), only with a claims bank of their own: `{"repo", "claims", "full", "waiting", "signing",
  "signing_on", "signing_old", "can_sign", "reminder_days", "only_signed"}`, what Settings show under **Your claims bank**. `repo` null: it is on this page,
  and `full` is the percent of the size at which the learner is told that it is large; `claims` and `full` are null for a
  repository. `signing_on`: the page is set up for signing; `signing_old`: entries of an earlier set-up stop that; `can_sign` false: there is no page to sign on. Counts only.
- `tools` (issue #439): what the page's Settings show under **Your tools**, null for a learner with none of
  claims first on (but with a bank on this page: `bank` shows that), a claims bank in a repository, a signing page, a library (`profile.library`) or scheduled
  tasks (`profile.tools.tasks`): it is then left out, so the page is unchanged for them.
  `pages` and `repos` (`{name, what, link, where}`: this page and the signing page
  as claude.ai links, a slug made into `https://claude.ai/artifact/<slug>`; the library,
  the claims bank and the skill's source), `settings` (`{name, value}`, in the page's words:
  claims first, reading bank claims again, signing page set or not, preparing ahead,
  helpers, evidence depth, library), `tasks` (`{name, when, what, mac}`) and `say` (`{phrase,
  what}`: what to say in a chat, from `requests.md`; the claims, signing page and library
  phrases only when those are set). The page makes a link only of an https address.
- `websites` (#733): the sites to add to the account's Allowed websites, as the close's hint
  picks them (`commands/network.md`; the ledger's last note), `[]` when none: Settings'
  **Websites to add**, one a line with a Copy button, hidden when empty.
- `positions`: the learner's position notes in force, in their own words, with the topic and
  its label (shown under the topics tested). They say what the learner holds, never what a
  round will test; the day a note lapses is not in the file.

**`data/blueprint.json`**: `{"schema": 1, "areas": [{"id", "name", "topics": [{"id", "label",
"subtopics": [{"id", "label", "points": […]}]}]}]}`: the learner's blueprint without retired topics and
weights, each decision with the guideline tag it ends with; nothing of the learner. Written at setup and with the ledger when the
blueprint changed; no job reads it.

The names in the page file are the page's own, not the ledger's: the page knows no ledger
field. `schema` changes when a page would misread the file; `page_version` is the
`PAGE_VERSION` of the engine that wrote it.

### 7.1 Page settings (`cme/prefs`)

The page's Settings let the learner switch MCQs, focused questions and the case on or off
and set the counts, and rewrite either of their two paragraphs (an "Update" box under each,
with the open question of setup). The page cannot rewrite the ledger, so it writes one small
document of its own; every part is optional, and saving one part keeps the others:

```json
{"round": {"mcqs": 2, "focused": 1, "case": true}, "base": "2026-10-08T09:12:00Z", "updated": "2026-11-06T21:40:12.512Z",
 "journey": {"text": "I started as a cardiology fellow in September …", "updated": "2026-11-07T07:02:41.090Z"},
 "aim": {"text": "Pass the European exam in May.", "updated": "2026-11-07T07:03:55.412Z"}}
```

**The round mix** is `round`, `base` and the top-level `updated`. `round.other` is the second of two
rounds that take turns, or null; without it (an older page) the mix is for every round.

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
round has applied it. What happens to a round prepared ahead for another mix is in `prepared_round.md` §8.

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
the hood and basis questions change what a prepared round holds: `start` and `prepare` write them to the
ledger at once and set the prepared round aside (`prepared.why` "the extras changed on the
page", `opening` ending "This round is written now, for the extras you switched on your page.").
Flashcards alone do not (`prepared_round.md` §8): `start` plans with them and `save` keeps them. `save` and `prepare`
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
