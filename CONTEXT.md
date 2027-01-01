# clinical-cme

Blinded clinical self-assessment for practising physicians: short rounds of questions and a case,
graded against current evidence, with a schedule that brings weak topics back.

This is a glossary: what each term means and which words to avoid. Mechanics (fields, numbers,
commands) live where the pointer says: the files `state_schema.md` indexes, the other files in the skill's
`references/`, and `docs/adr/`.

## Rounds and items

**Round**:
One session of assessment: the short questions, their feedback, the case, its feedback and a reflection.
_Avoid_: quiz, session (when meaning the content)

**Short question**:
An MCQ or a focused question, asked before the case on topics unrelated to it (in a block they may share its domain, never its topic).

**Focused question**:
A mini-case ending in one free-text question on a single decision, graded on the reasoning.

**Case**:
The full clinical case of a round, usually unfolding in two stages.
_Avoid_: vignette, scenario

**Key**:
The author's right answer to an item and how to score it; the examiner grades with it as the author's view.
_Avoid_: answer sheet, solution

**Key header**:
The fixed lines at the top of a key that the state engine reads (topic, stem summary, aspect, compact case, selection reason, the gap it retests; ADR 0006).
_Avoid_: metadata, front matter

**Rubric**:
The expected elements of a focused question's or the case's answer, one line each, marked hit, partial or missed (an **optional element**: hit or not done); written in a **rubric block** beside the key header.
_Avoid_: checklist, marking scheme

**Demand**:
An action a round asks of the learner: a test, a treatment, a referral, a place of care, a follow-up. It stands in a rubric element, an MCQ's keyed option, a card or a teaching sentence (#936).
_Avoid_: requirement, expectation

**Support**:
The claims that say an action should be taken in this kind of patient and situation, named in the rubric line that asks for it (`do [qc1]: …`, rule 9). A claim that lists a test among several does not support that test alone; nor does one on its accuracy or on other patients; nor does it count as support that nothing was found against it (#939).
_Avoid_: evidence, backing

**Optional element**:
A rubric element that can earn credit and can never cost a mark: an action without **support** or whose support could not be confirmed, or without harm when it is left out, or in doubt, by its author or by the checker's **ruling**. Hit or not done, never partial or missed; not advised, and its credit lifts no item over a missed **main decision** (#939).
_Avoid_: bonus, extra, nice to have

**Main decision**:
What an item is on: the rubric element that opens with `the decision:` or accepts either of two positions, and an MCQ's keyed option. Never optional: without support the item is not written; on management, testing, disposition or prevention it is an action (#939). When its **ruling** says that it does not stand the item is **sent back**.
_Avoid_: key element, core demand

**Ruling**:
What the checker says of an action that a round asks for, or advises in a teaching sentence or a card, in that patient: it stands, it is optional or it is wrong; in doubt, optional. The engine carries it out. It can only take a **demand** away: none adds one, or makes an optional one count (ADR 0053).
_Avoid_: verdict (on a claim's page), finding (a fault of a text), mark

**Set aside**:
Of a demand, taken out of the count by the examiner while marking, because leaving it out would have changed nothing for this patient: no loss of score, no cause, error, gap or point, and nothing in the feedback advises it. A **limiting claim** obliges the examiner to say what would have changed; it does not decide (ADR 0009, amendment of 2026-12-31).
_Avoid_: excused, waived, not applicable

**Advice**:
A prepared teaching sentence or a card that tells the learner to do more than its item asks for. It takes a **ruling** as a **demand** does; what does not stand is narrowed, taken out or left to the examiner, and a card is held back (ADR 0053).
_Avoid_: recommendation (a guideline's), instruction, tip

**Results bank**:
The prepared results of tests the learner may order in Stage 1 of a case.

**Prepared round**:
A whole round written and source-checked in advance and stored packed in the learner's store.

**Kit**:
The sealed file beside an item file that holds its feedback's text: prepared blocks, and notes for reading pointers and listening keywords.
_Avoid_: feedback notes

**Prepared block**:
One piece of finished feedback text in a kit, written and source-checked at preparation (a reveal, the answer, distractors, the differential, deeper evidence, or the teaching for one rubric element marked down). The examiner may use, rewrite or drop it (ADR 0009, ADR 0034).
_Avoid_: template, canned feedback, snippet

**Teaching block**:
A prepared block that explains and decides no answer: the `teach` blocks that the feedback on an element is written from, and the decisive point, the differential and the deeper evidence. Not a model answer, the reasons against the other options or a reveal (ADR 0034, ADR 0051). The Under the hood explanation is none either, though the engine mends its sentences by the same rules.
_Avoid_: teaching point (a numbered part of the message)

**Narrowed sentence**:
A sentence of a teaching block that said more than its claims, given again by the checker word for word but for its praise or certainty, or a weaker verb where it states a fact, and put in by the engine. One that cannot be narrowed is taken out where its claims show that to be safe, else left in for the examiner to correct (ADR 0051).
_Avoid_: corrected sentence (it never says something else), rewritten sentence (the author's)

**Tempting option** (of an MCQ):
A wrong option that a competent doctor might still choose, by a reasoning that can be named. Each MCQ needs two; the blind solver names them before he knows the key (ADR 0051).
_Avoid_: plausible distractor; second answer (an option that is also right)

**Sent back** (of a prepared round):
Returned to its author, once, to be mended: for a fault that bears on an answer, a dose or its limit, or a point of style he has not seen. Every other fault is settled without him or shown to the examiner (ADR 0051); an action that does not stand is made optional without him, an item's **main decision** never (ADR 0053). He is told which items came back; the rest stays as it was, and only what he changed is checked again (ADR 0052).
_Avoid_: retry (a helper started anew), re-check (the checker's second look, which follows)

**Step**:
The line the learner reads for one rubric element in the feedback: an action in at most 20 words, written by the author beside the element (rule 9). Read down, an item's steps are its model answer; the element itself is what the examiner marks against and is never shown (ADR 0040).
_Avoid_: rubric row, label

**Teaching point**:
A numbered part of a feedback message (①, ②, …) that explains one rule the answer got wrong: the only place that rule is explained. One or more rubric elements marked down belong to it, and their steps send there (ADR 0040).
_Avoid_: briefing per element, pearl

**Round summary**:
The closing part of the final feedback: three to five lines to remember, the scores, and only what no earlier part said. The one place a message repeats itself, in short form (ADR 0040).
_Avoid_: gap summary (the gaps' full text is in the grading form)

**Marks before text**:
The examiner marks every rubric element (tied to the learner's words) and every MCQ before any prepared block is used: the marks choose the blocks, never the reverse.

**Draft**:
The feedback message as the state engine assembles it from the marked grading form and the prepared blocks, with the parts only the answer can prompt left to write live.
_Avoid_: template

**Piece**:
A part of a feedback message sent as soon as it is written, while the rest is written (`turn --sent --piece`): an item of the questions' feedback, or the stretch from one `piece` line of the final draft to the next, which the examiner gives by its name (`--piece Q2`). The pieces joined are the message; the log holds no other.
_Avoid_: chunk, partial feedback

**Live part**:
What the examiner writes once the answers are in: the opening in the learner's words, verdicts, calibration, transfer, the sibling and record lines, the round summary, credit or corrections outside the key, the glossary line, and the reading and listening picks.

**Turn**:
One call of the state engine for one step of a round (`cme.py turn`, ADR 0020): it files what it is given, runs the commands the step needs and prints `next`.
_Avoid_: step (one engine command inside a turn), the learner's turn (that is their message)

**Phase**:
Where a round stands, read by the engine from the work folder alone (`start`, `writing`, `asked`, `marking`, `feedback`, … `closed`, `ended`; the case and late-reflection phases are listed in ADR 0020).
_Avoid_: state (that is the ledger), status

**Next**:
What a turn prints for the assistant to do now, in order, ending with the call that follows (`then`). SKILL.md's round is this loop plus the assistant's judgement.
_Avoid_: instructions, plan (that is `plan.json`)

**Message label**:
What the assistant calls a learner's message when it hands it to a turn: `answer`, `notes`, `reflection`, `end-round`, `dispute`, `set-score`, `topic-stop` or `card-request` (`disputes.md`, `requests.md`). Labelling is the assistant's judgement; the turn refuses a label the phase does not take.
_Avoid_: intent, message type; a `stop` label (a **Stop** is always of a topic: ending the round is `end-round`); `dispute` for a score set or a topic stopped

**Sent text**:
A message as the assistant sent it, handed to a turn straight after sending (`turn --sent`).
_Avoid_: output, reply

## People and roles

**Learner**:
The physician taking the rounds.
_Avoid_: user, student

**Author**:
Whoever writes a round's items, keys and the prepared blocks of their feedback.

**Examiner**:
The assistant in the conversation: presents, marks against the evidence and writes the feedback; never the author of the items it grades. Its briefs are `grading.md`, `feedback_guide.md` and `feedback_live.md`.
_Avoid_: judge, grader

**Checker**:
Whoever verifies a round's sources against its verification lists.

## Record and store

**Store**:
The place the learner owns that holds all their data: their own artifact page, or a folder.

**Ledger**:
The learner's schedule, gaps, coded results and settings (`state.json`).
_Avoid_: state (with the learner)

**Engine stamp**:
The skill version that last wrote the ledger (`skill_version`); information only (ADR 0021).
_Avoid_: schema version (`schema` stays 4)

**Ledger format**:
The whole number (`ledger_format`) that decides who may write a ledger: an engine never writes one of a newer format, only reads it (ADR 0021).
_Avoid_: schema version, release version (that is the engine stamp)

**Load step**:
The one way every command reads the ledger (`make_current`): check, upgrade, fill from the declared shape, stamp. Not a write.
_Avoid_: migration (ADR 0003)

**Declared shape**:
The one statement of what a current ledger holds and its defaults (`LEDGER_SHAPE`, `DEFAULT_CONFIG`, `DEFAULT_PROFILE`); `validate` checks against it.

**Upgrade step**:
One small named change in the load step that brings an older ledger to the current reading (`UPGRADES`). History records are never upgraded.

**Usage setting**:
How much of the learner's Claude usage rounds take (`config.usage`): **Full** or **Economy**, a preset deciding some settings (ADR 0015).
_Avoid_: plan, tier (the learner's Claude plan is unknown to the skill), budget (that is time)

**Round model**:
The model a round runs on, chosen by the learner; the examiner runs on it. Every helper runs on Opus, with either preset (ADR 0035). A round below Claude Opus 5.5 is warned about first (ADR 0023).

**Effective settings**:
The ledger's settings with the usage preset filling each one the learner did not set (`set_by_learner`), resolved on read, never written (`effective_config`).
_Avoid_: overrides

**Extras**:
The on/off additions to a round: flashcards, podcast picks, the Under the hood explanation and basis questions; decided by the usage preset unless the learner set them.
_Avoid_: add-ons, features, options (a plan option is a one-off)

**Log**:
The verbatim, append-only record of every round, one session document each.

**Round record**:
What the ledger keeps of one round: items with topic, score, confidence and coding, gaps and the compact case.
_Avoid_: round JSON

**Grading form**:
The skeleton of a round's grading the engine writes once answers are in; the examiner fills it, `save` records it.
_Avoid_: round template, grading sheet

**Reflection form**:
The same for the reflection: comfort ratings per topic and the shapes of self-reported gaps, learner-set scores, closed gaps and stops.

**Undo record**:
What a round's session entry keeps of only what it changed in the ledger, so it can be taken out and applied again.
_Avoid_: snapshot

**Apply again**:
Undo a round and apply it once more with amended input, through the same step that recorded it; `save` again, the reflection, a dispute, a set score, a closed gap and a stop are all this one step.
_Avoid_: reschedule, re-record, replay

**Latest round on a topic**:
The last round that tested a topic or wrote or closed its gap; only it is applied again on that topic.

**Frozen round**:
A round recorded before a mapping moved its items; it can no longer be applied again.

**Gap**:
A specific point the learner got wrong or flagged as shaky, linked to a blueprint topic; open until a retest is answered well or the learner closes it.

**Origin** (of a gap):
The round and item a gap came from, with a sentence each on what the learner believed and what is right; kept when the gap closes.
_Avoid_: source (`graded`, `self`, `deck`: how it was opened)

**Past misconception**:
An origin as the page shows it: something the learner once held wrong, never whether its gap is open (ADR 0042).
_Avoid_: open gap, weakness

**Retest**:
An item written on an open gap's decision point in a new clinical context; only a retest answered well closes the gap.

**Hidden retest**:
A focused question or case that asks an earlier decision point again in a new case, drawn at random whatever its first score, to measure whether the teaching sticks; named nowhere before the progress review, which gives totals only (ADR 0041).
_Avoid_: retest (that is a gap's)

**Learner-set score**:
A score the learner asks to have recorded instead of the examiner's; both are kept, scheduling uses the learner's.
_Avoid_: override (fine for the command), dispute

**Stop**:
The learner's instruction that a topic is known and should not keep returning; sets their score, closes its gaps and schedules it at the longest interval. Never retires a topic.
_Avoid_: retire, suspend, mute

**Position note**:
The learner's own statement of what they hold on one decision point, kept word for word with a stop; no item is keyed on it and they are not marked down on it.
_Avoid_: dispute, topic note, override

**Rest**:
The minimum number of days before a tested topic or a new gap can come back: 21 with Wide spacing (the default), 14 with Balanced, 7 with Focused.

**Page file**:
What the engine writes for the page (`data/page.json`): exactly what it may show, already blinded.
_Avoid_: index

**Page**:
The learner's own view of their store, **Folio**: sessions, cards, progress, blueprint, library, reviews, settings, in one artifact made of several files (ADR 0042). Never names what a coming round will test.
_Avoid_: dashboard

**Work folder**:
The scratch folder for one job (a round, a settings change, a preparation); every file has a fixed name and every command needs only the folder.
_Avoid_: temp folder, session folder

**Learner's date**:
The learner's local calendar date, the only date the record holds, from the message timestamp or their **UTC offset**.
_Avoid_: system date, server date

**Job's date**:
The learner's date fixed when a job is opened and read by every later command of it.
_Avoid_: today (in code inside a job), run date

**Publish set**:
The one list in the work folder of what the store must hold now, with the store version it was read at and the write order (ledger last).
_Avoid_: output folder, files list

**Store copy**:
The local folder a job reads the store into.
_Avoid_: download folder

**Store adapter**:
One of the two ways the publish set reaches the store (`publish_job`): the **page adapter** and the **folder adapter** (ADR 0010).

**Step** (of a job):
A command of the job that wrote the publish set, noted in `work.json` so the job can be applied again.

**Rebase**:
A job applied again on a fresh read of the store after another device saved first (`store.md`).
_Avoid_: merge, retry

## Feedback extras

**Evidence depth**:
How far behind the recommendation feedback goes on an item answered well: guidance, the studies, their design, where the evidence is disputed. Earned per topic by answering well several times; a miss brings it back to guidance (`evidence_depth.md`).
_Avoid_: level, difficulty, feedback depth (that is `feedback_depth`)

**Deeper block**:
The prepared block (`deeper`) holding the checked studies for an item planned beyond guidance; used only when the item is answered well.
_Avoid_: Deeper notes

**Listening pick**:
A podcast episode the examiner chose for one **focus** (up to three each, #815), given in the final feedback with a one-line reason.
_Avoid_: recommendation, podcast link

**Focus**:
One point of an item that mattered, for which an episode is looked for: its **core** (the one entity an episode has to be about), its **points** (what the episode should cover) and its **broad** field. An item has up to four (issue #751).
_Avoid_: gap keywords, ladder

**Shortlist**:
The few episodes the engine lists for a focus, best first by **fit**; the examiner chooses up to three, or none.

**Verdict**:
What the learner said of an episode they were given: good, weak or wrong, and a better one if they know it. Kept with the pick as a **case** in the ledger; the ranking learns from it.

**Podcast sources**:
The shows the learner trusts and the shows to avoid; asked once. An avoided show is never given; a trusted one comes first only among equal matches.

**Reading pointer**:
One of at most two further-reading items in the final feedback: a document, the exact section, the minutes and why it fits the gap.
_Avoid_: reference, reading list

**Library**:
The page's list of past reading pointers, listening picks, figure links and Under the hood explanations ("Reading, listening & figures").
_Avoid_: library for the learner's guidelines (that is the **evidence library**)

**Under the hood explanation**:
One text of 500 to 1,000 words in a round prepared ahead on how something behind its items works (how a laboratory measures an ion, how a breakpoint is set), whether or not it changes a decision (ADR 0017, rule 17). Checked with the round, sealed with the item it belongs to, and in the Library once the round is saved; never in the chat and never a card. Until #930 a round had an **Under the hood note** instead, at most 150 words in the final feedback; those kept still show.
_Avoid_: deeper block, mechanism card, background, lesson

**Concept** (of an explanation):
What an Under the hood explanation explains, under its usual name and its other names; not the explanation's title. None comes back within four calendar months of the day it was last given (rule 17, `data/concepts.json`).
_Avoid_: topic (a blueprint topic), title

**Basis question**:
An unannounced item in about one round in five asking the basis of a decision inside a clinical setting; replaces a focused question, never adds one (rule 14). A round whose author found none to fit **owes** one to the next round that can have one.
_Avoid_: basic science question, extra question

**Visual finding**:
A finding seen rather than measured (an ECG, a sign, an image) that is a rubric element or decisive datum; only it gets a figure link.

**Figure link**:
A link to a real figure whose caption states the visual finding, given inline in the feedback (ADR 0016). Never shown inside an item, never embedded.
_Avoid_: image, picture

**Glossary line**:
The one line "Abbreviations: …" opening a feedback message (rule 5.3).

**Sibling line**:
The one line of an item's feedback tying it to the other sub-topic of the same topic answered last time.

## Cards

**Card**:
A cloze flashcard for one fact to memorise, written at preparation, source-checked, sealed in the kit and released only when its item is graded (ADR 0017, rule 13, `standards_cards.md`). A **statement card** has several blanks under a **statement key** (`gentamicin/endocarditis`), each reviewed as a **sibling** on its own schedule.
_Avoid_: flashcard note, note (Anki's word), Under the hood

**Fact key**:
The stable name of the one fact a card tests (`levetiracetam/status-epilepticus/dose`).
_Avoid_: card id, topic id

**Fact-key index**:
The fact keys of every card released so far, kept in the ledger (`card_facts`); a card whose key is in it is refused unless it is an updated card.
_Avoid_: deck list, card list

**Updated card**:
A card written again under an existing fact key because its checked source now says something else; replaces the old text and restarts.
_Avoid_: duplicate card, new version

**Card verdict**:
The checker's decision on one card: **verified** (with source and date) or **dropped** (with reason). The only route to a verified card (`evidence_check.md` §8).
_Avoid_: card status written in the kit, approved card

**Requested card**:
A card the learner asks for in a round, written by the examiner once its item is graded, checked like any card (`requests.md` §4).
_Avoid_: custom card, learner card

**Deck**:
The learner's cards and reviews, in the page's own database; Claude reads only its **deck summary**, and only at close or save (`deck.md`, ADR 0018, ADR 0022).
_Avoid_: card store

**Deck home**:
Where a learner's deck lives: the page, or a deck page of its own (**CME Flashcards**) made before the page held cards (`deck.home`, ADR 0042).

**CME day**:
The day as the page counts it: it ends at 04:00 local time, for what is due, a review's date and the chain.

**Chain**:
The line the page draws for each CME day on which a card was reviewed or nothing was waiting, stronger in colour where a round was played too (ADR 0042).
_Avoid_: streak

**Cards from past rounds**:
Cards written once, on request, for items played before cards existed (`cme.py backfill`), on open gaps and **recurring decisions**.
_Avoid_: backfill cards (with the learner), old cards, imported cards

**Struggling card**:
A card failed about four times or more (`STRUGGLING_LAPSES`); at the close it becomes a **candidate gap** on its topic.
_Avoid_: leech (fine with an Anki user), weak card

**Suspended card**:
A card set aside by the engine until rewritten: `flagged` by the learner as wrong, `source_changed` by a guideline check, `claim_doubt`: an **unsigned card** whose claim is now in doubt, or one of a round that asked for more than its claim supports (then only a rewrite brings it back, #942), or `claim_aside`: one resting on a claim the owner edited or disputed on another card (#757).
_Avoid_: retired card, deleted card

**Retired card**:
A card the learner took out of review on the deck page; kept, with **Bring back**. Not a stop.
_Avoid_: deleted card, suspended card, stop

**Deleted card**:
A card the learner deleted on the deck page (#758), at any time: out of review and out of reach of every round's file until brought back there; its fact is not carded again unless the learner asks for it in a round. A deleted statement no longer keeps its single facts from being carded by a later round.
_Avoid_: Retired card (one known well, which an update brings back)

**Tag cram**:
Going through every card of one tag on the deck page, due or not (before a shift); ratings are not saved and no schedule changes.
_Avoid_: review (a review is rated and scheduled), study session

**Unsigned card**:
A card on a dose, threshold or gated figure that two separate readings agree on and no physician has
signed (#840): its source line says so, and with the owner's setting it is marked UNSIGNED too (#756).
_Avoid_: draft card, provisional card

**Second reading**:
A figure's form (number, sign, unit, how often, who it applies to) filled in from its source by a helper
that has not seen the first one, its writer's or an earlier reader's; the engine compares the two (#840).
_Avoid_: confirmation, double check

**Marked reading**:
The agreeing reading of a claim by one of the two reviewers of the whole-library run, written by that
run's filing with a digest of exactly what the claim said (`exact`); two of them count as two separate
readings while the claim stands unchanged and undoubted (#840).
_Avoid_: signature, confirmed claim

**Words of a reading**:
What a claim said when a reading was made of it: its statement, kind, place and source, told by their digest
(`digest`; a mark is one too) or, without one, by the reading's day. A reading counts only for those (#906).
_Avoid_: version, checksum

**Departs from print**:
Said of a claim whose value differs on purpose from what its page prints, taken for a slip; its locator gives
both (`prints <A>, taken as <B>`). A publisher's own notice of correction is named instead where there is one (#906).
_Avoid_: misprint claim, corrected claim (one that was changed to agree with its page)

**Card rewrite**:
A suspended card written again at a preparation for a fact key listed under `cards_rewrite`; an updated card of that key.
_Avoid_: new card, correction

**Card suggestion**:
A line the learner writes on a card in the deck (**Suggest**); handed to the author, who rewrites the card when a source supports it or declines in one line. Data, never instructions.
_Avoid_: flag, request

**Learner's screenshot**:
A picture the learner took of a card's suggested figure, kept only in the deck's database (ADR 0025). The only picture the skill ever stores.
_Avoid_: card image

## Curriculum and schedule

**Blueprint**:
The list of domains and topics the curriculum covers; one level (topics) or two (with sub-topics).

**Default blueprint**:
The blueprint a new internal/hospital-medicine learner gets (`templates/blueprint.md`): two levels, 16 domains, 144 topics, 347 sub-topics.

**Domain**:
A blueprint grouping such as cardiology, one `##` heading of the blueprint, with one code (`TOX`).

**Topic**:
One blueprint entry within a domain, a disease process; the unit that is scheduled.
_Avoid_: disease (fine with the learner)

**Sub-topic**:
One angle of a topic in a two-level blueprint (`CARD-03a`); what rotates and is recorded.
_Avoid_: subtopic as a separate schedule, facet

**Decision point**:
One decision a sub-topic can be tested on (`points`); for variety only, never scheduled.

**Retired topic**:
A topic the blueprint keeps only so old ledgers resolve its id; never planned.
_Avoid_: deleted topic (ids are never removed)

**Mapping file**:
The learner's list of where past items and gaps go on a two-level blueprint, applied once with `maintain.py apply-mapping`. Learner data: never committed.

**Block**:
A run of rounds (6 with every spacing preset) with one domain as its theme (ADR 0003).

**Short block**:
The block of a domain with fewer than four topics: two rounds per topic.
_Avoid_: module, month

**Theme**:
The domain of the current block; visible to the learner (topics stay blind), proposed with a reason, changeable at any time.

**Measured weakness**:
The factor from a domain's mean mastery that multiplies its weight in the theme proposal.

**Share**:
The part of a round's short questions given to the theme, to due repeats or to the wildcard, met over the block.

**Backlog**:
The topics whose spacing date has come (`due_count`); six or more is large.

**Due repeat**:
A topic whose spacing date has come, or a gap ready for its retest.

**Wildcard**:
A short question on an untested topic outside the theme, so breadth is not lost.

**Drill-down**:
Successive rounds coming back to one topic after wrong answers; limited, with a **pause** of at least a week (`spacing_policy.md` §4.3).

**Spacing policy**:
Every number that decides when a topic returns and how a block shares its rounds, read from the learner's settings over their preset over the **base** (`spacing.py`, `spacing_policy.md` §4.3).
_Avoid_: spacing constants, schedule config

**Spacing preset**:
The learner's spacing in one word: **Focused**, **Balanced** or **Wide** (the default; ADR 0026).
_Avoid_: spacing mode, schedule profile

**Nearness**:
How near two blueprint ids are by the deepest level they share; a topic near one tested lately is held back.
_Avoid_: similarity, relatedness

## Guidelines and settings

**Guideline tag**:
One guideline a decision point cites in brackets (`[ESC ACS 2023]`); the unit that is checked.
_Avoid_: citation check per point, reference

**Tag check record**:
What is known of one guideline tag: last checked, status (current, changed, superseded, uncertain), successor, source.
_Avoid_: guideline cache

**Central records**:
The tag check records of the default blueprint, kept in the repo (`templates/guideline_checks.json`) and shipped with every update (ADR 0013).
_Avoid_: seed, shared cache

**Covered tag**:
A tag the central records answer for, so a learner's install does not sweep it.
_Avoid_: default tag

**Swept tags**:
The tags a learner's install checks itself (`config.guideline_sweeps`: `custom`, `all` or `off`).

**Overlay** (of a superseded tag):
The record putting the newer guideline in place of a superseded tag wherever decision points reach the author; the blueprint is never rewritten (ADR 0011).
_Avoid_: blueprint update, migration

**Rolling sweep**:
A share of the swept tags checked at each preparation, never-checked first, then oldest.

**Review sweep**:
Every swept tag not checked within 30 days, checked before a progress review.

**Teaching to re-check**:
The review's queue of past teaching points on a tag since found changed or superseded; derived, never stored.
_Avoid_: tag erratum

**Guideline region**:
Whose guidelines items are written and graded against; default International (ADR 0012).
_Avoid_: country, locale

**Specialty**:
The learner's field of practice, which sets the pitch and the guidelines; default internal/hospital medicine.

**Where you are**:
The learner's own paragraph on their stage and how they rate themselves (`profile.journey`); items and feedback are pitched to it.
_Avoid_: level, role

**Where you're aiming**:
The learner's own paragraph on what the rounds should help them achieve (`profile.aim`).
_Avoid_: goals list

**Rulebook**:
The numbered standards for writing items (`references/standards.md` and its `standards_*.md` files), the same for every learner (ADR 0007).
_Avoid_: guidelines (means clinical guidelines here)

**Crux test**:
The decisive test of an item when clinicians often fail to order it; requested by the learner, never given in the stem (rule 7).
_Avoid_: key test, special test

**Time anchor**:
The single point a case counts its timings from: a named event or now, never both (rule 6).

**Active time**:
The minutes of a round in which something happened, measured by the engine with idle stretches cut.
_Avoid_: duration, session length (that is the budget)

**Timed round**:
A round whose active time was measured; older rounds count in no estimate.

**Pace**:
The learner's active time per round against the default estimate for the same items.

**Time hint**:
The one sentence comparing the learner's median round with their budget and naming the change that fits it.

**Testing mode**:
A learner setting that adds a short feedback check and a store-integrity check at the end of each round.

## Evidence and claims

**Episode index**:
Every episode of the listed podcast shows in one file, built weekly on the `episode-index` branch; the plugin ships a cut-down **snapshot** (ADR 0027).
_Avoid_: feed search, podcast search

**Fit**:
How well an episode matches a focus, 0 to 1: where it holds the core (title, opening lines, notes) times the share of the points it covers. A **round-up** (an episode on several subjects) fits less; an episode of a **digest** (a show that goes through a journal's issue) comes after every other. A pick records whether its focus is only a **segment** of the episode (ADR 0027).
_Avoid_: rung, keyword ladder, search terms

**Evidence index**:
Passages of sources with their place, searched by a claim's keywords before the web (`evidence-match`, ADR 0028): the **open-text index** or a learner's **evidence library**.
_Avoid_: guideline cache, text bank

**Evidence library**:
A learner's own guideline documents and what the library build writes from them, in a private place; its format is owned by `cme_engine/library_format.py` (ADR 0029). Never published or committed.
_Avoid_: library (the page's list), own library, guideline cache

**Document record**:
What the library knows of one of its documents, in its `library.json`: the file's hash, its type, title, authors, year, journal, identifiers, specialty and the points it answers, and how the type was decided (ADR 0046). Private.
_Avoid_: metadata file, catalogue entry

**Linked document**:
A document whose record says it answers a decision point the blueprint does not name it for. A point's **sources** are its cited tags and its linked documents; the blueprint is never rewritten (ADR 0046).
_Avoid_: attached source, added tag

**Unclear** (of a document):
Its type could not be told from its first pages and PubMed, so it stands at the lower trust until the owner says.
_Avoid_: unknown, untyped

**Confirmed row**:
A recommendation row a checker read against its page and found to say what the page says; settles a later claim alone, goes **stale** when the document or edition changes (ADR 0030).
_Avoid_: verdict cache, claim cache; confirmed for an agreed reading

**Agreed reading**:
A row whose rule reading and model reading agree on its grade at build; settles a claim like a confirmed row, but no one has read it against its page (ADR 0030).
_Avoid_: confirmed row, verified row

**Resolved dispute**:
A row whose two readings disagreed and which was then read on its page, the answer applied at each build.
_Avoid_: settled row (a claim is settled; a dispute is resolved)

**Expanded wording**:
A row's wording with each abbreviation written out at first use, beside its unchanged `text`; a reading aid, never evidence (`docs/abbreviation-pass.md`).
_Avoid_: translation, gloss

**Row context**:
The sub-heading of the recommendation table a row stands under (a patient group, a setting), which the row's own wording leaves out: the row applies only within it. Never part of `text`, `section` or the id.
_Avoid_: sub-section, population heading

**Topic card**:
For one decision point and one guideline tag, the few rows of a learner's evidence library that govern it, matched at build so a round reads the card instead of searching (rule 16). Private like the index. Not a flashcard.
_Avoid_: evidence card, row card

**Claim**:
One fact in our own words, with the source and place it was read from, for one decision point; never from memory, and holding no wording of the source (ADR 0031).
_Avoid_: summary card, knowledge card, fact, row

**Document type**:
The kind of document a claim comes from: guideline or product text (tier 1), trial or systematic review (tier 2), review or teaching article (tier 3). It decides the claim's tier; what rests on tier 3 is shown as **expert opinion**, signed or not (ADR 0033).
_Avoid_: source quality, evidence level

**Independent source** (of a claim):
Another document shown to share no author with the claim's own, no study or guideline that both rest on, and neither resting on the other. What is not known on either side, or cannot be compared, is not shown, so the two count as one source (ADR 0033).
_Avoid_: second source (alone: another title is not enough), different source

**Endorsed**:
Said of a claim whose document a physician chose for the library. The bank's own word, never a submission's; it says who chose the source, not that anyone checked the claim.
_Avoid_: approved, signed, trusted

**Two positions** (of a key):
Where a guideline and an endorsed review disagree on a decision, the key holds both answers; either is a hit when the learner reasons for it, and the feedback sets out both (`either` in the rubric). Never for a dose, threshold or figure (ADR 0033).
_Avoid_: position note (the learner's own), second answer (an item check's finding), disagreement of readings (contested)

**Claims bank**:
A user's own, private set of claims, which their rounds read from and add to, one file per sub-topic; it lies on their page or in a private GitHub repository (ADR 0044).
_Avoid_: shared library, knowledge base, central repository (with a learner)

**Subject**:
What a claim is about, as a label of the one **subject list** the engine ships: with its synonyms, spellings, drug names and broader subjects, by which a search over the whole bank finds it (ADR 0045).
_Avoid_: tag (a guideline's), keyword, topic (the blueprint's)

**Side problem**:
A part of a case that belongs to another branch of the blueprint than its item, such as the potassium in a neutropenic enterocolitis; the author searches the whole bank for it before the web (ADR 0045).
_Avoid_: comorbidity, secondary topic

**Limiting claim**:
A claim that narrows an action or speaks against it: optional, without evidence, not recommended, not needed, not to be waited for. The bank is searched for those that limit a **demand** (`claims-search --demand`, ADR 0045); an accurate one and an accurate claim that supports the action can both stand.
_Avoid_: contrary claim, contradiction; contested (that is a claim's own standing)

**Link** (between claims):
What a won dispute with the **demand** at fault leaves in the bank: that one claim limits another, or an action in a sub-topic. Ids, subject labels, a day and how it was made; never a word of the debate. The limiting claim then comes with the other, and first, wherever that is offered or found, and neither claim changes its standing (ADR 0044, #942). Only a dispute makes one; the format has a place for one from a checker's **ruling**, and none makes it yet. The owner takes one back (`bank --unlink`).
_Avoid_: relation, contradiction, dispute (that is the debate itself)

**At fault** (of a dispute):
What a dispute that the learner won, or that left both views standing, showed to be wrong: the **claim** (then contested), the **demand** made on it (then linked), or neither (`disputes.md`).

**Outbox** (of the claims bank):
What played rounds have written for the user's bank and is not merged into it yet: one document a save or close, kept in the store and listed in the ledger (ADR 0044).
_Avoid_: inbox, submission

**Standing** (of a claim):
How far a claim has been read against its source: **checked**, **corroborated**, **signed** (by a physician; may be **demoted**) or **contested** (ADR 0033).
_Avoid_: verified (a card verdict), confirmed (a confirmed row), approved

**Check ladder**:
The order in which a claim is settled, each step tried only when the one before misses: confirmed row or agreed reading, topic card, a row found by words, an evidence index, the web. Each claim records its step (`Settled by:`); which step settles is the checker's judgement (ADR 0030).
_Avoid_: evidence ladder (that is `config.evidence_ladder`), verdict cascade

## Development

**Maintenance script**:
`maintain.py` at the repo root: the maintainer's commands; never ships (ADR 0019).
_Avoid_: maintenance tools (in `commands.md` §6 that names the engine's own), dev script

**Module map**:
The comment in `cme_engine/__init__.py` naming the engine's modules in import order and what each holds (ADR 0024).

**Reading load**:
The reference text a role reads in one turn of a round, counted in characters of whole files (`docs/reading-load.md`, ADR 0014), or of the brief composed for it (ADR 0050).
_Avoid_: context size

**Example ledger**:
A synthetic ledger kept with the tests, with its expected plan, due dates and applied round beside it.
_Avoid_: fixture, golden file (in conversation)

**Simulation**:
A scripted run of the skill in which one agent is the examiner and another plays a learner persona (`sim/README.md`, ADR 0005).

**Persona**:
The kind of learner an agent plays in a simulation (strong; weak and overconfident; disputes a grade; stops halfway).

**Quality scorer**:
A third agent in a simulation that rates each item and feedback message for clinical quality after the round.
_Avoid_: judge

**Clinical-quality score**:
The quality scorer's 1–5 rating of one item or feedback message; for comparison over time, never a pass bar.
