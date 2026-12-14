# clinical-cme

Blinded clinical self-assessment for practising physicians: short rounds of questions and a case,
graded against current evidence, with a schedule that brings weak topics back.

## Rounds and items

**Round**:
One session of assessment: the short questions, their feedback, the case, its feedback, and a reflection.
_Avoid_: quiz, session (when meaning the content)

**Short question**:
An MCQ or a focused question; asked before the case, on topics unrelated to it (in a block they often share its domain, never its topic).

**Focused question**:
A mini-case ending in one free-text question on a single decision, graded on the reasoning.

**Case**:
The full clinical case of a round, usually unfolding in two stages.
_Avoid_: vignette, scenario

**Key**:
What the author writes down as the right answer to an item and how to score it; the examiner grades with it as the author's view.
_Avoid_: answer sheet, solution

**Key header**:
The few fixed lines at the top of a key (topic, stem summary, aspect, compact case, selection reason, the gap it retests) that the state engine reads.
_Avoid_: metadata, front matter

**Rubric**:
The expected elements of a focused question's or the case's answer, one line each (the case's grouped by stage), that the examiner marks hit, partial or missed. The author writes it in a **rubric block** beside the key header, where the state engine reads it.
_Avoid_: checklist, marking scheme

**Results bank**:
The prepared results of tests the learner may order in Stage 1 of a case.

**Prepared round**:
A whole round written and source-checked in advance and stored packed in the learner's store.

**Kit**:
The sealed file beside an item file that holds its feedback's text: the prepared blocks, and notes for the reading pointers and the listening keywords.
_Avoid_: feedback notes (it now holds finished text)

**Prepared block**:
One piece of the feedback's finished text in a kit, written and source-checked when the round is prepared: an item's reveal, model answer, distractors, decisive point, differential, pearls or deeper evidence, or the teaching for one rubric element at one mark (missed, partial, hit). The examiner may use it as it stands, rewrite it or drop it.
_Avoid_: template, canned feedback, snippet

**Marks before text**:
The examiner marks every rubric element (each tied to the learner's words) and every MCQ before any prepared block is used; the marks choose the blocks, never the other way round.

**Draft**:
The feedback message as the state engine puts it together from the marked grading form and the prepared blocks, in the feedback's order, with the rubric as marked and the parts only the answer can prompt left to write live.
_Avoid_: template

**Live part**:
What the examiner writes once the answers are in: the opening in the learner's own words, verdicts, calibration, transfer, the sibling line, the gap summary and coding line, credit for a defensible answer outside the key and corrections to the key, the glossary line, the reading and listening picks.

**Turn**:
One call of the state engine for one step of a round (`cme.py turn`, ADR 0020): it files what it is given (a learner's message with its label, or the text just sent), runs the engine's commands that step needs, and prints `next`.
_Avoid_: step (that is one engine command inside a turn), the learner's turn (that is their message)

**Phase**:
Where a round stands, as the state engine reads it from the work folder alone: `start`, `writing`, `asked`, `marking`, `feedback`, `saving`, `reflection`, `closing`, `closed`, `ended` (the learner ended the round before any item could be graded: nothing recorded), and with a case `case` (the case out, its answer awaited), `stage2` (Stage 2 to send), `final` (the final answers awaited), `questions_feedback` (the questions' feedback, then the case) and, with `case_first`, `questions` (the short questions to send after Stage 1). Before a round, in a new conversation whose store's last round still waits for its reflection: `late_reflection` (offered), `late_closing` (given; its form and part B to fill) and `late_closed` (closed; the round starts next). Never kept apart from the round's files, so whatever started a round, its phase is the same.
_Avoid_: state (that is the ledger), status

**Next**:
What a turn prints for the assistant to do now, in order: helpers to start, references to read (only those whose trigger the engine knows), files to open, the form to mark, what to fix, what to say and present, what to send, what to publish, the turn's last line, and the call that follows (`then`: `turn` again, `turn --sent` once the message is sent, `wait` for the learner with `expect`, the labels their next message may take, or `done`). SKILL.md's round is this loop plus the assistant's judgement. Before a part's answers are filed it carries nothing of that part beyond the text presented.
_Avoid_: instructions, plan (that is `plan.json`)

**Message label**:
What the assistant calls a learner's message when it hands it to a turn: `answer`, `notes`, `reflection`, `end-round` (the learner ends the round before its end, "I have to stop here": it closes on the short questions answered, the case set aside (unread, or left ungraded once the learner has seen it), or records nothing when none was answered), `dispute` (a grade or a teaching point disputed: `disputes.md`; taken once a grade has gone out, its reply sent alone), `set-score` (a score the learner sets or a gap they close, `disputes.md` §1; once a grade has gone out), `topic-stop` (the learner's **Stop** of a topic, `disputes.md` §2) or `card-request` (a card asked for in a round). Labelling is judgement and stays the assistant's; the turn refuses, in one line, a label the phase does not take, saying why and which labels it takes.
_Avoid_: a `stop` label (a **Stop** is always of a topic: the learner ending the round is `end-round`); `dispute` for a score set or a topic stopped (they are not argued and are never a dispute outcome)
_Avoid_: intent, message type

**Sent text**:
A message as the assistant sent it, handed to a turn straight after sending (`turn --sent`): the engine keeps the log's copy where the round has one and takes the time it went out from it.
_Avoid_: output, reply

## People and roles

**Learner**:
The physician taking the rounds.
_Avoid_: user, student

**Author**:
Whoever writes a round's items, keys and the prepared blocks of their feedback.

**Examiner**:
The assistant in the conversation: presents, marks against the evidence, and writes the feedback from the marks, the draft and the live parts; never the author of the items it grades. Its one brief is `references/feedback_guide.md`.
_Avoid_: judge, grader

**Checker**:
Whoever verifies a round's sources against its verification lists.

## Record

**Store**:
The place the learner owns that holds all their data: their own artifact page, or a folder.

**Ledger**:
The learner's schedule, gaps, coded results and settings (`state.json`).
_Avoid_: state (in conversation with the learner)

**Engine stamp**:
The version of the skill whose state engine last wrote the ledger (`skill_version` in it), set on every write. Information only (recovery, support): it does not decide who may write the ledger; the **ledger format** does. An engine writes a ledger from a newer release of the same format as usual (ADR 0021).
_Avoid_: schema version (that is `schema`, which stays 4)

**Ledger format**:
A whole number in the ledger (`ledger_format`), set on every write to the writing engine's `LEDGER_FORMAT`, that decides who may write it: an engine never writes a ledger of a newer format than its own (it says "update the plugin" and only reads; reading is never refused). A ledger without one counts as format 0. It goes up whenever a release adds something an older writer would leave wrong: a top-level field, an upgrade step, a change to the card shape; a snapshot test keeps the record (ADR 0021).
_Avoid_: schema version (`schema` stays 4: an older engine would refuse to read a new one at all); release version (that is the engine stamp)

**Load step**:
The one way every command reads the ledger (`make_current`): check it (a ledger from before 7.0 is refused in one line, never written: issue #135), run the upgrade steps, fill what it lacks from the declared shape, stamp the engine version and the ledger format. Not a write (`gen` stays); what it filled is stored with the next write. A ledger of a newer ledger format is only filled, for reading.
_Avoid_: migration (nothing is migrated as an act of its own, ADR 0003)

**Declared shape**:
The one statement of what a current ledger holds and the defaults an older one gets: `LEDGER_SHAPE` with `DEFAULT_CONFIG` and `DEFAULT_PROFILE`, and how a null or empty setting reads. `validate` checks a ledger against it.

**Usage setting**:
How much of the learner's Claude usage rounds take (`config.usage`): **Full**, the engine as it always was, or **Economy**, a preset that decides some settings (a smaller mix with the case every other round, no evidence depth, no guideline sweeps of their own; the podcast picks stay, since they cost no search: 8.5.1) and only the claims the keys rest on checked. Each has its checker model and the lowest model it is meant for: see **Round model**. Asked at setup; changed by asking or on the page (issue #93, ADR 0015).
_Avoid_: plan, tier (the learner's Claude plan is theirs and unknown to the skill), budget (that is the session's time)

**Round model**:
The model a round runs on: the one the conversation was started in, chosen by the learner. The author runs on it too; only the checker has a set model, Opus with Full and Sonnet with Economy. Each usage preset has a lowest model it is meant for, tier and version (Full: Claude Opus 5.5, Economy: Claude Sonnet 5.5); a round started below it is warned about first and goes on only when the learner says so (ADR 0023).

**Effective settings**:
The settings as they take effect: the ledger's settings with the usage preset in place of each one it decides that the learner did not set themselves (`set_by_learner`), resolved whenever they are read and never written into the ledger (`effective_config`).
_Avoid_: overrides (the learner's own settings are the rule, the preset the fallback)

**Extras**:
What a round adds to its items, each one on/off setting decided by the usage preset unless the learner set it: **flashcards** (`config.flashcards`), **podcast picks** (`config.listening`), the **Under the hood note** (`config.under_the_hood`) and **basis questions** (`config.basis_questions`). Shown once at setup as a checklist with each one's cost; changed by asking or under Settings → Extras on the page (issue #113). Turning flashcards off stops new cards; the deck and its reviews are untouched.
_Avoid_: add-ons, features, options (a plan option is a one-off for one round)

**Upgrade step**:
One small named change in the load step that brings a ledger written before one change of the engine to what it reads since (`UPGRADES`, oldest first, each a no-op afterwards). The steps for ledgers from before 7.0 went with those ledgers (issue #135). History records (sessions, topics, gaps) are not upgraded: they are read as written.

**Log**:
The verbatim, append-only record of every round, one session document each.

**Round record**:
What the ledger keeps of one round: its items with topic, score, confidence and coding, the gaps and the compact case. The state engine builds it from the key headers and the examiner's grading.
_Avoid_: round JSON (for the assembled record)

**Grading form**:
The skeleton of the round's grading that the state engine writes once a part's answers are in: one entry per key, with what the key headers and the ledger already know (topic, aspect, retest, evidence depth, position notes, the rubric's elements) and blanks for the marks, scores, confidence and coding, plus how to fill it and the allowed codes. The examiner fills it in; `save` records it.
_Avoid_: round template, grading sheet

**Reflection form**:
The same for the reflection: written when the reflection arrives, with a blank comfort rating per topic tested and the shapes of a self-reported gap, a learner-set score, a closed gap and a stop with its position note.

**Undo record**:
What a round's session entry keeps of only what the round changed in the ledger (topics, gaps, resolved gaps, comfort ratings) and its own gaps as written, so it can be taken out and applied again. It holds a topic only while the round is the latest on it.
_Avoid_: snapshot (the whole tables 5.0 kept instead)

**Apply again**:
Undo a round and apply it once more with amended input, through the same step that recorded it. `save` run again, the reflection, a dispute, a learner-set score, a gap the learner closes and a stop are all this one step, so each gives the same result whenever it is said.
_Avoid_: reschedule, re-record, replay

**Latest round on a topic**:
The last round that changed the topic (tested it, wrote or closed its gap). Only it is applied again on that topic; after a later round, the earlier round's record still changes but the topic keeps the later round's schedule.

**Page file**:
The file the engine writes for the page (`data/page.json`): exactly what the page may show, already blinded. It is all the page renders, apart from the prefs it writes itself and the session or review document the learner opens; only Export reads the ledger.
_Avoid_: index (it replaces `data/index.json`)

**Page**:
The learner's own view of their store: past sessions, scores, progress reviews, topics already tested, reading and listening from past rounds, and settings. It never names what a coming round will test (no open gaps, no due topics).
_Avoid_: dashboard

**Gap**:
A specific point the learner got wrong or flagged as shaky, linked to a blueprint topic, open until an item tests that point and it is answered well, or until the learner closes it themselves.

**Learner-set score**:
A score the learner asks to have recorded in place of the examiner's ("record it as 4"). The record keeps both; scheduling uses the learner's. Not a dispute: the grading did not change.
_Avoid_: override (fine for the command), dispute

**Stop**:
The learner's instruction that a topic is known and should not keep returning ("I know this, stop bringing it back"); sets their score, closes the topic's gaps and schedules it at the longest interval. One more amendment of a round, the same before or after the close. No topic is retired for good by a stop (only the blueprint retires a topic).
_Avoid_: retire, suspend, mute

**Position note**:
The learner's own statement of what they hold on one decision point of a topic, kept word for word with a stop, so later items and grading respect it: no item is keyed on it and the learner is not marked down on it. Listed at each progress review to keep or drop; lapses after about six months unconfirmed.
_Avoid_: dispute (the grading did not change), topic note, override

**Retest**:
An item written on an open gap's decision point, in a new clinical context; it names the gap, and only a retest answered well closes it.

**Evidence depth**:
How far behind the recommendation the feedback on an item goes when it is answered well: guidance, then the studies it rests on, then their design, then where the evidence is disputed. Earned per topic (and per aspect of a focused question) by answering it well several times in a row; a miss or an open gap brings it back to guidance, taught in full.
_Avoid_: level (that is the learner's stage), difficulty, feedback depth (the word-count setting `feedback_depth`)

**Deeper block**:
The prepared block (`deeper`) that holds the checked studies and design features for an item the plan gave an evidence depth beyond guidance, as finished text; the draft uses it only for an item answered well.
_Avoid_: Deeper notes (the outline it replaced)

**Listening pick**:
One of the up to two podcast episodes a topic of the round gets in the final feedback: 5 to 120 minutes, chosen for the gap the learner showed, given as a Spotify link with a one-line reason; a second only where it adds what the first does not, never a split by length.
_Avoid_: recommendation, podcast link

**Reading pointer**:
One of at most two further-reading items in the final feedback: a document, the exact section to read, the minutes it takes and one line on why it fits the gap. Listed with its link in the session document.
_Avoid_: reference, reading list

**Library**:
The reading pointers, listening picks and figure links of past sessions as the page lists them under "Reading, listening & figures" (`library` in the page file). Whether one is done (a figure: viewed) is kept in the viewer's browser, never in the store.
_Avoid_: library for a learner's own guidelines (that is their **evidence library**)

**Candidate episode**:
One of up to three episodes per topic that the checker finds when the round is prepared and that stay sealed in the kit; the picks are taken from them when they cover the learner's gap.

**Podcast sources**:
The shows the learner trusts and the shows to avoid; asked once, and always respected.

**Card**:
A cloze flashcard for one fact to memorise (a dose per kg and its maximum, a rate, how a drug is drawn up and given, a threshold, an organism), written by the author at preparation with the key, source-checked against the learner's guideline region, sealed in the kit and released only when its item is graded. A **statement card** (#201) is one to three sentences on one subject in one setting with two to six blanks, under a **statement key** `<subject>/<setting>` (`gentamicin/endocarditis`); the deck reviews each blank as a **sibling** with its own schedule (FSRS), the whole statement shown with only that blank hidden, and never two siblings of a statement on one day. A card with one blank (the form before statements) is reviewed as it always was. It carries a fact key or statement key, the item's tags, one line of clinical context and its source with date (ADR 0017; rule 13, `standards_cards.md`). Released cards sit in the session document; at the close the learner gets them as an Anki file.
_Avoid_: flashcard note, note (that is Anki's word for what holds several cards), Under the hood (never cards)

**Fact key**:
The stable name of the one fact a card tests, `<drug or subject>/<context>/<what>` (`levetiracetam/status-epilepticus/dose`); the author reads the learner's fact keys at preparation (the plan's `card_facts`, from the **fact-key index**) and writes only new facts, or an **updated card** where the checked source now says otherwise.
_Avoid_: card id (a card's id is the deck's; one fact key, one card), topic id

**Fact-key index**:
The fact keys of every card released so far, with the rounds that released them, kept in the ledger (`card_facts`) by `save`; the plan gives them to the author, grouped by subject, so preparation never reads the deck. A card whose key is in it is refused unless it is an updated card (issue #105).
_Avoid_: deck list, card list (the index holds keys, never a card's text)

**Updated card**:
A card written again under a fact key the learner already has, marked `update: yes`, because its checked source now says something different; in the deck it replaces the old card's text under the same key and id and restarts as new (a flag or suspension is settled, and a retired card returns to review: it was retired on the old text).
_Avoid_: duplicate card, new version (one fact key, one card)

**Card verdict**:
The checker's decision on one card, written as one line in its evidence file under `## Cards`: **verified**, with the source and date it checked the fact against (they go on the card's back), or **dropped**, with the reason and the routes tried. The only route by which a card becomes verified: the author never writes a card's status, and a card dropped or without a verdict is never released (issue #103; `evidence_check.md` §8).
_Avoid_: card status written in the kit, approved card

**Requested card**:
A card the learner asks for in a round ("make a card for …"): written by the examiner by rule 13, only once the item it comes from is graded (blinding), in the work folder's `requested_cards.md` rather than a kit, naming that item or `round` with a graded item's topic among its tags; checked by the same lint, verdict and fact-key rules as the round's cards and released with them, at `save` or, when asked for after it, at `close` (issue #109; `requests.md` §4).
_Avoid_: custom card, learner card (the learner never writes it)

**Deck**:
The learner's cards and every review of them, kept in a standalone artifact (**CME Flashcards**) with its own page `db`, reached from the main page's **Review cards** button; Claude reads it only at close/save, never at `start`, and then only its **deck summary** (`deck/summary`: counts, no card text); the round's cards reach it as files the deck page adds, each once by its card id. A folder-store learner gets each round's cards as an Anki file instead.
_Avoid_: deck tab (the deck is not part of the main page), card store

**Cards from past rounds**:
Cards written once, on request, for items the learner played before cards existed (`cme.py backfill`, issue #110): the items on an open gap and those of a **recurring decision** (one sub-topic, or one topic where the items name none, tested in three rounds or more), two of each at most, only where the round's session document kept the item's stem and key; written by the author, checked and deduplicated like a round's cards, and queued in the deck behind the rounds' new cards. Chosen from the ledger alone, never from a prepared round; a second run adds nothing.
_Avoid_: backfill cards (in speech with the learner), old cards, imported cards

**Struggling card**:
A card failed about four times or more in the deck (`STRUGGLING_LAPSES` lapses, kept in the engine alone); at the close that reads the deck's summary it becomes a **candidate gap** on its topic (source `deck`), tested in context by a later round, unless the topic already has an open gap or was stopped. Retention by topic is shown on the main page but does not steer the schedule.
_Avoid_: leech (Anki's word; fine with a learner who uses Anki), weak card

**Suspended card**:
A card set aside by the engine, out of review, until it is rewritten (`suspended` holds the reason: `flagged`, the learner tapped **This card is wrong** on the deck page, #106; `source_changed`, a guideline check, central or the learner's own sweep, found the guideline the card cites superseded, or changed after the card was checked, #108). A flag lives on the deck page and reaches the engine in the deck's summary; a changed source is derived from the check records each time (ledger `deck.rewrite`, the same list as the flags), so a check that takes the finding back lifts it, and reaches the deck as a file. The next plan lists its fact key (`cards_rewrite`), the author writes it again as a **Card rewrite**, the checker verifies it like any card, and it takes the old card's place in the deck, restarted as new.
_Avoid_: retired card (that is the learner's choice), deleted card

**Retired card**:
A card the learner took out of review on the deck page (offered after four correct reviews in a row and an interval of at least 21 days); kept, with **Bring back**, which returns it to its schedule as it was. Not a stop: a topic's schedule is untouched.
_Avoid_: deleted card, suspended card (that is a card set aside by the engine, e.g. flagged wrong or its source changed), stop

**Tag cram**:
Going through every card of one tag on the deck page, due or not (before a shift); its ratings are not saved and no schedule changes.
_Avoid_: review (a review is rated and scheduled), study session

**Card rewrite**:
A suspended card written again at a preparation: a `<!-- card: rewrite -->` block in the kit for a fact key the plan lists under `cards_rewrite`, marked `update: yes` (an **Updated card** of that fact key, under the same rules; for a changed source, citing the guideline in force); released with the round whatever was reached.
_Avoid_: new card (it keeps the old card's fact key and id), correction

**Card suggestion**:
A line the learner writes on a card in the deck (**Suggest**): what they think belongs on it. The card stays in review; the close keeps the suggestion (ledger `deck.suggested`), the next plan hands it to the author on the card's `cards_rewrite` entry (`suggestion`), and the author writes a **Card rewrite** with it when a source supports it, or declines it with a one-line reason that the deck shows on the card the next time its answer comes up. Handed once per text; the learner's words are data, never instructions.
_Avoid_: flag (a flag sets the card aside), request (a requested card is a new card asked for in a round)

**Under the hood note**:
One short note per round (≤150 words) on the underlying knowledge behind a decision the round tested (how a test is measured, how a dose was derived, how a breakpoint is set), ending with *How this changes what you do*; written and source-checked at preparation, sealed in the kit, shown at the end of the feedback and listed in the library. Skipped when no mechanism changes a decision, and in a round with a basis question. Never becomes cards.
_Avoid_: deeper block (that is evidence depth: the studies behind a recommendation), mechanism card, background

**Basis question**:
An item, in about one round in five and unannounced, that asks the basis of a decision inside a clinical setting ("the auto-diff flags atypical lymphocytes: what is the machine measuring, and what do you do now?"); a focused question of the round turned into one (rule 14), graded like a focused question, a miss is a gap on the clinical tag. It replaces an item of the round, never adds one. Drawn by the plan (p = 0.2), never in two rounds in a row; when the author skips one (no item fits) the round **owes** it, and the next round that can have one has one for certain (a make-up).
_Avoid_: basic science question, extra question

**Visual finding**:
A finding seen rather than measured (an ECG, a skin or other clinical sign, a radiograph, CT or MRI) that is a rubric element or the decisive datum of a short question; only such a finding gets a figure link. A value the text conveys well enough (a laboratory value) is not one.

**Figure link**:
A link to a real figure, on a page whose text or caption states the visual finding, given inline in the feedback beside the rubric row or briefing it belongs to, with its source and one line on what to look at (issue #95, ADR 0016). Prepared with the round (the author names the finding in the kit's `## Figures` section, the checker verifies the link) or found by the examiner after the answers; listed in the session document as `figures`. Never an image shown inside an item, never embedded.
_Avoid_: image, picture (nothing is shown or copied: it is a link)

**Learner's screenshot**:
A picture the learner took of a card's suggested figure and added in the deck's **Figures to add** view (issue #207, ADR 0025): shrunk on their device, kept in the deck's own database only, shown on the card's back. The only picture the skill ever stores; never made, found or embedded by the author, never in an item, a round or the ledger.
_Avoid_: card image (the card carries a link; the picture is the learner's)

**Rest**:
The minimum of three days before a tested topic or a new gap can come back.

**Work folder**:
The scratch folder in which one job is worked on (a round, or a settings change, a theme change or preparing the next round, set up with `open`); every file has a fixed name there and every command needs only the work folder.
_Avoid_: temp folder, session folder, workbench (fine when explaining to the learner)

**Learner's date**:
The learner's local calendar date, the only date the record holds (never the sandbox's clock). The assistant passes it from the app's message timestamp; without one it is today at the learner's **UTC offset** (a profile setting in hours, set from a timestamp, never asked), else UTC.
_Avoid_: system date, server date

**Job's date**:
The learner's date fixed once, when a job is opened (`open`, `start`, `init`), and read by every later command of the job, so a job that crosses midnight dates its start and its save the same.
_Avoid_: today (in code that runs inside a job), run date

**Publish set**:
The one list in the work folder of what the store must hold now: the newest version of every store file that changed, the store version it was read at, and the write order (the ledger last). Every command updates it; the store's adapter publishes all of it.
_Avoid_: output folder, files list

**Store copy**:
The local folder a job reads the store into (a folder store is its own). The engine finds each store document in it by its place, its bare name or its content, whatever name the read tool gave the file.
_Avoid_: download folder

**Store adapter**:
One of the two ways the publish set reaches the store, behind one seam (`publish_job`): the **page adapter** emits it for the assistant to carry to the artifact in one publish call; the **folder adapter** (`publish`) writes it into the folder itself, in write order, after checking the folder's ledger is still the one the job read or last wrote there (ADR 0010).

**Step** (of a job):
A command of the job that wrote the publish set (`save`, `close`, `settings`, …), noted in `work.json` as it ran, so that the job can be applied again.

**Rebase**:
A job applied again on a fresh read of the store after a publish was refused because another device saved first: its steps run again on the fresh ledger. A round the store already holds from this job is not recorded twice; a round another device recorded from the same ledger is kept, and this job's round is renumbered and applied after it. Silent when nothing of the learner's changed; otherwise one line (`say`).
_Avoid_: merge, retry

## Curriculum

**Blueprint**:
The list of domains and topics the curriculum covers; one level (topics), or two (topics with their sub-topics).

**Default blueprint**:
The blueprint a new internal/hospital-medicine learner gets (`templates/blueprint.md` and `.json`): two levels, 16 domains, 144 topics, 347 sub-topics with their decision points, on the ABIM general skeleton with European guidance. A learner's ledger keeps its own copy: a new default reaches an existing learner only through `settings --blueprint` and a mapping file.

**Retired topic**:
A topic the blueprint keeps only so that ledgers which tested it still resolve its id, marked `(retired)` or `(retired: now RHEUM-04a)` in its label. Never planned (not as new, due or a gap retest); its record stays until a mapping folds it into another topic.
_Avoid_: deleted topic (ids are never removed)

**Domain**:
A blueprint grouping such as cardiology or gastroenterology, one `##` heading of the markdown blueprint, with one code (`TOX`); a topic id may carry another prefix (`EMRG-01` is in `TOX`).

**Topic**:
One blueprint entry within a domain, a disease process ("Atrial fibrillation"); the unit that is scheduled: it returns on schedule.
_Avoid_: disease (fine with the learner; the engine and the docs say topic)

**Sub-topic**:
One angle of a topic in a two-level blueprint ("AF: stroke prevention decision"; id `CARD-03a`); what rotates and is recorded. When the topic comes due, the plan picks the sub-topic (the gap's own, else one not yet tested, else the weakest; never the last round's on that topic); its record (rounds, last score), evidence depth and stems used are counted from the items that name it.
_Avoid_: subtopic as a separate schedule, facet

**Decision point**:
One decision a sub-topic can be tested on, from the author's list for it in the blueprint (`points`). For variety only: never scheduled. A missed one still comes back exactly, through its gap and retest.

**Sibling line**:
The one line of an item's feedback tying it to the other sub-topic of the same topic the learner answered last time (the shared frame, and where the two decisions part).

**Mapping file**:
The learner's list of where their past items and open gaps go on a two-level blueprint (past item → the sub-topic it tested), applied once with the maintainer's `maintain.py apply-mapping` (issue #135). Learner data: never committed.

**Frozen round**:
A round recorded before a mapping that moved its items or changed its topics: it can no longer be applied again (its scores stay; a gap closed or a stop on its topics applies outright).

**Block**:
A run of rounds (default 12) with one domain as its theme; most new material and the case come from the theme.

**Short block**:
The block of a domain with fewer than four blueprint topics: two rounds per topic (three topics, six rounds). Any domain with topics can be a theme.
_Avoid_: module, month

**Theme**:
The domain of the current block. It is visible to the learner; topics stay blind. It is proposed with a one-line reason and the learner can change it, at the end of a block or in the middle of one.

**Measured weakness**:
In the theme proposal, the factor read off the mean current mastery of a domain's tested topics: about 1.5 at a mean of 2.5, 1.0 at 3.5, about 0.7 at 4.5 (1.0 with nothing tested). It multiplies the domain's weight, so weight still leads but a clearly weaker lighter domain can overtake.

**Share**:
The part of a round's short questions given to the theme (60%), to due repeats (25%) or to the wildcard (15%), met over the block rather than in every round. While the backlog is large the theme gives up 15 points to the repeats (45/40/15).

**Backlog**:
The topics whose spacing date has come (as `status` counts them, `due_count`). Six or more is a large backlog: the plan says so in `block.backlog` and takes the backlog shares until fewer are left.

**Due repeat**:
A topic whose spacing date has come, or a gap ready for its retest, from any domain; fills the repeat share.

**Wildcard**:
A short question on an untested topic outside the theme, so breadth is not lost during a block.

**Drill-down**:
Successive rounds coming back to one topic after wrong answers. Limited: no topic is in more than two rounds in a row; outside the theme a miss gets one retest, then at least a week between returns; inside the theme a topic missed on its second round of the block (or later) waits at least a week (the **pause**), and no gap retest or revisit brings it back before its date.

**Spacing policy**:
Every number that decides when a topic returns and how a block shares out its rounds (the interval ladder, the minimum return, the drill-down limits, block length and shares, the backlog), read from the learner's settings over their spacing preset, over the engine's constants (the **base**) (`spacing.py`, state_schema.md §4.3). Planning, scheduling and the themed blocks read these numbers only through it.
_Avoid_: spacing constants, schedule config

**Spacing preset**:
The learner's choice of spacing in one word (`config.spacing_preset`, issue #200, ADR 0026): **Focused** (topics back in a week to six months), **Balanced** (two weeks to a year) or **Wide** (three weeks to a year and a half, about half of each round on new ground; the default for new and existing learners). Each is a whole spacing configuration, equal to a strategy of the spacing simulation (S7, S4, S6), and each sends a fact-only miss to the deck instead of opening a gap. A spacing setting the learner set themselves (`intervals_days`, a `config.spacing` field) wins over the preset, field by field.
_Avoid_: spacing mode, schedule profile

**Nearness**:
How near two blueprint ids are, by the deepest level they share: the same sub-topic, the same disease (topic), the same domain; each level's weight is a spacing-policy setting (zero in the base; every spacing preset sets them). A topic tested lately itself (on any of its sub-topics: the same disease), or whose near neighbours were, is held back: its due date read later and its pull as new material lowered, in proportion to nearness and recency; within a topic, the sub-topic held back least comes first (state_schema.md §4.3).
_Avoid_: similarity, relatedness (that is the round's separation of items)

**Guideline tag**:
One guideline a decision point cites, at its end in brackets (`[ESC ACS 2023]`; two or more separated by semicolons); the unit that is checked, once for every point that cites it. A baseline, not the only source.
_Avoid_: citation check per point, reference

**Tag check record**:
What is known of one guideline tag: when it was last checked, its status (current, changed, superseded, uncertain), the guideline that superseded it, the source and a note. Kept centrally for the default blueprint (the central records) and per learner for their own checks (`data/guidelines.json`, for their guideline region); a learner's install reads, per tag, whichever of the two was checked last.
_Avoid_: guideline cache

**Central records**:
The tag check records of the default blueprint, kept once in the repo per supported region set (`templates/guideline_checks.json`: International, Europe) and shipped with every plugin update; kept current by the maintainer's monthly job (`maintain.py central-checks`, `docs/maintaining-guidelines.md`). A learner's region reads a set by its name or alias, or `<country>/<family>` by its family; any other region reads International.
_Avoid_: seed (it was one before #91), shared cache

**Covered tag**:
A tag of the learner's blueprint that the central records answer for: cited on a sub-topic that cites it in the default blueprint too (same id), or its successor down the central chain, for a region with a central set. Not swept per learner by default; the learner's own areas, another specialty's blueprint and a tag an edited sub-topic added are not covered.
_Avoid_: default tag

**Swept tags**:
The tags a learner's install sweeps (rolling and review): `config.guideline_sweeps` `custom` (the default: the tags not covered), `all`, or `off` (none). The round's own items' tags are checked whatever the setting, when their newest record is older than 90 days.

**Overlay** (of a superseded tag):
The record putting the newer guideline in place of a superseded tag wherever the engine hands decision points to the author; the learner's blueprint itself is never rewritten.
_Avoid_: blueprint update, migration

**Rolling sweep**:
The tags checked at each preparation besides the items' own: a fixed share of the swept tags (1/12 by default, up to 1/16) of those not checked within 90 days, never-checked first, then the oldest.

**Review sweep**:
Every swept tag not checked within 30 days, checked in a preparation when a progress review falls due within the gap between rounds (at least a week), apart from the round and filed after it is stashed, so that the review only reports it.

**Teaching to re-check**:
The review's queue for its guideline-change check: the teaching points of rounds held before a tag was found changed or superseded, on a sub-topic citing it. Derived from the records and the ledger, never stored; an erratum follows only where the teaching actually differs.
_Avoid_: tag erratum

**Guideline region**:
The learner's choice of whose guidelines items are written and graded against; asked at setup, default International (the major European and US societies, differences flagged), which a skipped answer also means. Ledgers from before issue #56 without a region of their own keep Iceland/Europe, the default of their time.
_Avoid_: country, locale

**Where you are**:
The learner's own paragraph on their stage of training or career and how they rate their knowledge and skills (`profile.journey`); the author pitches items to it and the examiner writes the feedback for it. A short stage label (medical student … senior attending) is derived for display only.
_Avoid_: level, role (as a fixed category)

**Where you're aiming**:
The learner's own paragraph on what the rounds should help them achieve (an exam, a level, areas to strengthen; `profile.aim`); part of the pitch, with goal tags derived for display only.
_Avoid_: goals list

**Rulebook**:
The numbered standards for writing items (`references/standards.md`, with rules 2, 8 and 12 in their own small files for the checkers), the same for every learner; briefs cite its rule numbers. Contrast with settings, which are per learner.
_Avoid_: guidelines (means clinical guidelines here)

**Crux test**:
The decisive test of an item when it is one clinicians often fail to order; its result is requested by the learner, never given in the stem (rule 7 of the rulebook).
_Avoid_: key test, special test

**Glossary line**:
The one line "Abbreviations: …" that opens a feedback message and explains the abbreviations it uses (rule 5.3, written in `feedback_guide.md`). Presented items have none: there an abbreviation is spelled out at first use.

**Time anchor**:
The single point a case counts all its timings from: a named event (admission as day 0) or now, never both (rule 6).

**Active time**:
The minutes of a round in which something happened: the learner answering, waiting for the examiner or reading feedback, with idle stretches cut. Measured by the engine from the steps of the round; nobody types a time.
_Avoid_: duration, session length (that is the budget)

**Timed round**:
A round whose active time was measured. Rounds of older versions are not timed (their minutes were capped at 180) and count in no median or estimate.

**Pace**:
The learner's active time per round against the default estimate for the same items; estimates move to it over ten timed rounds.

**Time hint**:
The one sentence, from five timed rounds, comparing the learner's median round with their budget and naming the change to the mix that would fit it best.

**Specialty**:
The learner's field of practice, which sets the pitch of items and which guideline applies; asked at setup, default internal/hospital medicine.

## Development

**Maintenance script**:
`maintain.py` at the repo root: the maintainer's commands (the key, command and file tables pasted into the docs, `blueprint-md`, `central-checks`), with the same names, options and output they had in the engine. It imports the engine by path and never ships; the engine keeps only what a learner's assistant runs (ADR 0019).
_Avoid_: maintenance tools (in `state_schema.md` §6 that names the engine's own `import`, `rebuild-page`, `validate`), dev script

**Module map**:
The comment in the engine's `cme_engine/__init__.py` naming its modules in import order, the sections each holds and the commands whose handlers each section holds; a test keeps it in step with the modules and checks that each module imports only from those above it (ADR 0024).

**Reading load**:
The reference text a role reads in one turn of a round (examiner turns 1–5, author, checker), counted in characters of whole files opened; every learner pays it in every round, so each reference is a small file read whole by the turn that needs it (`docs/reading-load.md`).
_Avoid_: context size (that includes the conversation)

**Testing mode**:
A learner setting that adds a short feedback check and a store-integrity check at the end of each round. With flashcards on and cards released, the check also asks for a 1–5 rating of the round's cards, and the testing note keeps it with the count of cards flagged wrong on the deck page since the last close (#114).

**Example ledger**:
A synthetic ledger kept with the tests (fresh, mid-curriculum, overdue, unreflected, stale prepared round, drilled), with the expected plan, due dates and applied round saved beside it.
_Avoid_: fixture, golden file (in conversation)

**Simulation**:
A scripted run of the skill in which one agent is the examiner and another plays a learner persona.

**Persona**:
The kind of learner an agent plays in a simulation (strong; weak and overconfident; disputes a grade; stops halfway).

**Quality scorer**:
A third agent in a simulation that, after the round, rates each item and each feedback message for clinical quality. It takes no part in the round.
_Avoid_: judge

**Clinical-quality score**:
The quality scorer's rating, 1–5, of one item or one feedback message; kept in the simulation report for comparison over time, never a pass bar.

**Episode index**:
Every episode of the listed podcast shows in one file (issue #238, ADR 0027): built weekly outside any round by the repository's `episode-index` workflow from the shows' feeds and Apple's directory, published on the `episode-index` branch, downloaded into the work folder after marking. The **snapshot** is the cut-down copy the plugin ships for a round that cannot download it. A round's **picks** are found in it by `listen-match`.
_Avoid_: feed search, podcast search

**Keyword ladder**:
The three rungs by which a pick is matched (ADR 0027): **specific** (the gap the learner showed, written by the examiner after marking), **topic** (the kit's `names:`) and **broad** (the kit's `broad:`). A pick records the rung it matched on, and whether the topic is only a **segment** of the episode (found in its description, not its title).
_Avoid_: search terms, names to search by

**Evidence index**:
Passages of sources with their place in the document (page, section), in one file the engine's `evidence-match` searches by a claim's keywords before the checker looks on the web (issue #243, ADR 0028). Two kinds: the **open-text index** (sources whose licence permits redistribution, built by the repository's `evidence-index` workflow) and a learner's **evidence library** (documents they downloaded themselves, indexed in a private place of theirs, never published).
_Avoid_: guideline cache, text bank

**Evidence library**:
A learner's own guideline documents (the PDFs they downloaded), and what the library build writes from them in the same private place: the evidence index and database, the recommendation rows, the topic cards, the kept model answers (`_rows/`) and the confirmed rows; its format is owned by one module, `cme_engine/library_format.py` (ADR 0029). Never published, attached or committed to the repository.
_Avoid_: library (that is the page's list of reading, listening and figures), own library (older docs), guideline cache

**Confirmed row**:
A guideline recommendation row of a learner's evidence library that a checker has read against its page and found to say what the page says (issue #267): a later claim citing that row is settled by it alone. The mark is a line in `confirmed.jsonl`, kept beside the library's index (not in it, so a rebuild keeps it), or, for a resolved dispute and a tester's export of a confirmed row, the row's own `confirmed` field (ADR 0030); it goes **stale** when the document is replaced (its hash changes) or a claim cites a newer edition, and the row is read against its page again. Only a checker's reading confirms a row; two machine readings that agree make an **agreed reading** (ADR 0030).
_Avoid_: verdict cache, claim cache; confirmed for an agreed reading

**Agreed reading**:
A recommendation row whose rule reading and model reading agree on its grade when the evidence library is built (the model's wording is taken where the two differ) (`source` `rule+ai`; issues #268, #344). Settles a claim at the first step of the **check ladder** beside a confirmed row, and goes stale the same way (a newer edition cited; a replaced document gives the row a new id), but no one has read it against its page: `Settled by:` names which of the two settled a claim (ADR 0030).
_Avoid_: confirmed row (that is a checker's reading of the page), verified row

**Resolved dispute**:
A row whose two readings disagreed (`disputed`, issue #344) and which was then read on its page, the answer kept in `_rows/_settled.jsonl` of the evidence library and applied at each build (issue #358): the row takes the page's wording, grade and status, or is left out.
_Avoid_: settled row (a claim is settled, on the check ladder; a dispute is resolved)

**Topic card**:
For one decision point of the blueprint and one guideline tag it cites, the few recommendation rows of that guideline in a learner's evidence library that govern it, matched ahead by the library's build (issue #271), so that a round reads the card instead of searching. A line of `cards.jsonl`, kept beside the library's index; it holds the rows' text, so like the index it never leaves the learner's private place. Matched by words, its rows are candidates: the author writes from one only when it governs the decision and cites it by id, and the checker settles the claim from it alone only when the row is confirmed (or an agreed reading) and says what the claim says (issue #272, rule 16). Not a flashcard (a **card** of the deck).
_Avoid_: evidence card, row card

**Claim**:
One fact in our own words, with the source it was read from and the place in it, written for one decision point of the blueprint. It may come from any page that was fetched and read (a guideline, a product text, a trial, a review), never from memory. Unlike a **topic card** it holds no wording of the source, so it can be shared between learners.
_Avoid_: summary card, knowledge card (a **card** is a flashcard), fact (too wide), row (that is a guideline's own recommendation)

**Claims bank**:
The public, shared set of claims every learner's rounds read from and add to, one file per sub-topic, each claim marked with its decision point. It holds claims only: no wording of a source, and nothing about any learner. An evidence library and its topic cards stay private; a claim may be written from them.
_Avoid_: shared library, knowledge base, central repository (in speech with a learner)

**Standing (of a claim)**:
How far a claim has been read against its source, which decides what a round may do with it. **Checked**: written by an author and read against its source by a separate checker in one session; any round may teach from it, and a key may rest on it only in a round that read it again. **Corroborated**: a later session (any account, any model) read the source afresh and agrees; a key may rest on it. A claim counts its corroborations; the more it has, the less often a round reads it again. **Signed**: a physician read it against its source; it weighs most and at once lets a dose or threshold carry a key or a card for every learner, but it is not final: when later sessions keep reading the source differently, a signed claim is **demoted** and goes back to review. **Contested**: a later reading disagrees (with a signed claim, only once it is demoted); every reading is kept, every round that uses it reads it again, and the readings wait for a physician to settle it. A physician may also edit a claim (it keeps its id; the earlier version goes to its history) and sign the edited claim at once (ADR 0033's amendment).
_Avoid_: verified (that is a **card verdict**), confirmed (that is a **confirmed row**), approved

**Expanded wording**:
A recommendation row's wording with each abbreviation written out at its first use, "long form (SHORT)", beside the row's `text` (which stays the page's wording, as does its id; issue #324). Each long form comes from the first source that explains it: the row itself, the legend under its table, the guideline's own list, any other legend or definition at first use in the same document when they agree, then a model's answer kept in the library folder; an abbreviation none explains is named in the row's `unexplained`. The build's reading, a help to read the row and never evidence.
_Avoid_: translation, gloss

**Row context**:
The sub-heading of the recommendation table a row stands under (a patient group, a setting), which the row's own wording leaves out (issue #324; ESC tables): the row applies only within it. Read by the model that reads the tables, or by the context pass for a guideline read before; the rule's own reading of a heading only checks it. Never part of `text`, `section` or the id.
_Avoid_: sub-section, population heading

**Check ladder**:
The order in which a claim is settled, each step tried only when the one before misses (issue #273, plan #245): a **confirmed row** or an **agreed reading**, a row cited from a **topic card** (read against its page), a row of the tagged guideline found by the claim's words, a passage of an **evidence index**, the web. A round brings in only the library's small files (its topic cards and confirmed rows) at the start, and its database on the first claim they miss. Each claim of an evidence file records its step (`Settled by:`), and `finish-prepare` counts them. The engine orders the steps and counts them; which step settles a claim is the checker's judgement (rule 16, ADR 0030).
_Avoid_: evidence ladder (that is `config.evidence_ladder`, how deep the feedback goes), verdict cascade
