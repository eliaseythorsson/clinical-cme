# First-run setup and FAQ

## When this applies

- **New learner**: no store found (`store.md` §3) and the learner confirms they have not
  used the skill before. Run the setup (about five minutes): welcome (§1) → the page (`store.md`
  §5 step 1) → settings (§2) → the ledger (§3) → reminders and first round (§4).
- **Setup stopped half-way**: a page **Clinical CME** whose file list shows neither
  `data/state.json` nor `data/page.json` (its button says "Set up"): say so in one line and go on
  from the questions, into that same page. With either of them the learner is set up: never run the
  setup; read again (`store.md` §6).
- **On request**: "set up", "how does this work", "FAQ", "change my settings".
- **A tool missing** (code execution, Python, artifact tools, web search): `missing_tools.md`.

Ask before assuming someone is new: "I can't find your Clinical CME data. Have you used this
before? If you have, paste the link of your Clinical CME page, tell me the folder your CME files
are in, or attach your `state.json`."

## 1. Welcome (show this, lightly adapted)

> **Clinical CME — how it works**
>
> - **Pitched to you, in your own words.** You say in a few sentences where you are in your
>   training or career and what you want the rounds to do for you; the questions and the
>   feedback are written for that, and you can rewrite either at any time.
> - **Short rounds, in the mix you choose.** **Focused questions** (a short case ending in one
>   free-text question on a single decision — a diagnosis, the next test, the management —
>   graded on your reasoning); a full clinical case; and, if you want them, single-best-answer
>   questions. Short questions come first, on unrelated topics, with their feedback as soon as
>   you answer; then the case and its feedback. Unless you choose otherwise, two
>   kinds of round take turns: two focused questions (about 20 minutes with feedback), then the
>   case alone (about 25); with Economy, short questions every round and the case every other. You can change the mix at any time.
> - **You choose how much of your Claude usage it takes.** Full, or Economy: noticeably lower
>   usage, with less checking and smaller rounds. You can switch at any time.
> - **No waiting.** Each round is written at the end of the one before, so it starts at once;
>   the sources are checked while you answer; and your answers are graded by a different
>   assistant than the one that wrote the questions.
> - **Blind topics, in themed blocks.** Rounds come in blocks of 6 on one area (say, cardiology;
>   fewer for a small area): the case and some of the short questions are from it, the rest are
>   repeats that have come due and, for about half, something from elsewhere. You are told the
>   area and where you are in the block, and you can change the area at any time; which topic is
>   being tested, and why, you learn after you have answered.
> - **Realistic work-up.** Cases come with the history and the routine tests a ward team would
>   have. Anything more specialised, you ask for, and you say what result you expect.
> - **Self-contained feedback.** Grading against current guidelines, with the key evidence
>   summarised in the feedback itself and precise pointers to the source.
> - **Something to listen to.** Each round ends with podcast episodes chosen for the points
>   you missed, with links that open your podcast app; you can name shows to avoid, or turn it
>   off.
> - **One-minute reflection.** You rate your comfort and name what feels shaky; with your score,
>   this decides when each topic comes back and which areas get more weight.
> - **A full, searchable log.** Every session is saved word for word in your own private
>   "Clinical CME" page (or a folder of your own), which you can open on any device to browse or
>   search past cases.
> - **Your data stays with you.** The ledger and the log live in that page, in your own account
>   (or in your folder). Nothing is stored in the skill, and you can export everything at any time.
> - **Regular reviews, with a deep analysis.** Every one to three months (you choose) a progress
>   review, optionally with a candid analysis of your reasoning across the period.
>
> Setup takes about five minutes: I create your page, then ask a few questions.
>
> This is self-directed learning, not accredited CME. AI-generated content can contain errors —
> check anything before you apply it to patient care. Never enter information that could
> identify a patient.

## 2. Personal settings

Ask in at most two or three batches. Use structured multiple-choice questions where the app
offers them; otherwise one compact message. Offer defaults so the learner can accept
and move on.

**Batch 1 — who you are**, in the learner's own words. Ask these two open questions word for
word (free text, never multiple choice; the page asks the same two under Settings):

- **Where you are** → `profile.journey`:
  > In a few sentences, describe where you are in your training or career and how you'd rate
  > your own knowledge and clinical skills: for example your stage, your specialty, how
  > independently you work, and what kinds of decisions you're comfortable making.
- **Where you're aiming** → `profile.aim`:
  > What do you want these rounds to help you achieve? For example an exam you're preparing
  > for, the level you want to reach, where you want to be stronger, or anything else.

Store each answer as the learner wrote it: no summary, no tidying, their language. These
paragraphs are what every item is pitched to and every feedback written for (`standards.md`
rule 4). A learner who skips one leaves it empty; they can write it later, in a chat or on
the page. From each paragraph derive, without asking, a display label for the page:

- `profile.journey_label`, one of: medical student · intern · resident · fellow · attending · senior attending;
- `profile.aim_tags`, any that fit (an empty list when none does): exam · independent practice · specialist-level decisions outside own specialty · keep up to date · teach.

The labels are shown on the page and nowhere used to write items; pass them to `init` with
the paragraphs. If the paragraph does not say which specialty or setting, ask those in the
same batch: main setting (inpatient · outpatient · ED/ICU · mixed) → `profile.practice_setting`.
And, always, these two questions, each with its default offered so the learner can simply
accept it:

- **Whose guidelines should the questions and the grading follow?** International (default:
  the major European and US societies, with any difference between them flagged; SI units) ·
  your country or region (its national guidance where it exists: "UK" for NICE etc., SI;
  "North America" for US guidelines, conventional units) · other (free text, in their words).
  The question may be asked open ("whose guidelines do you follow?"); no answer, or "don't
  mind", is International. A European country is written `<country>/Europe` ("Norway/Europe"):
  its national guidance first, then the European societies. These answers (International, UK,
  North America, US, Canada, `<country>/Europe`) read the plugin's centrally checked guideline
  editions, and so does any other answer (it reads the International set): no round pays for
  edition sweeps of the default blueprint, while each round's evidence check still grades against
  the learner's own national guidance. `guideline_sweeps` `all` is for a learner who wants their
  national editions tracked too (about 30 extra searches a round).
  → `config.guideline_region`, with `lab_units` to match. Ask separately about blood gases in
  mmHg or kPa if the region varies.
- **Which specialty?** Internal/hospital medicine (default) · other (free text), plus a
  subspecialty if any. → `profile.specialty`, `profile.subspecialty`.

Say in one line that all of it can be changed later just by asking ("use UK guidelines", "my
specialty is geriatrics", "I've started as a fellow") or, for the two paragraphs and the
round mix, on the page. An answer of "defaults" or no answer keeps the defaults; `cme.py
init` fills them in when they are left out.

**Batch 2 — how you want to work.** First, one plain question about usage (it decides what the
round looks like), asked word for word, with its two answers:

> How much of your Claude usage should rounds use?
> - **Full**: more sources are checked, and rounds are larger. Best on a plan with high usage
>   limits.
> - **Economy**: noticeably lower usage, and lower quality: fewer sources are checked, and
>   smaller rounds: 2 MCQs and a focused question, with the full case every other round.

→ `config.usage` `full` / `economy`. There is no default to accept silently: a learner who does
not know their plan, or answers "not sure", gets **Economy**, said in one line ("Economy for now;
say 'full' any time"). The reason (ADR 0015): running out of usage in the middle of a round costs
a learner more than a less polished item, and going up to Full is one sentence or one tap on the
page, while nobody notices usage they did not spend. Say in the same line that it can be changed
on the page or by asking.

With **Economy**, Economy's own round is the recommendation in place of the one below: if the
learner takes it, pass no `mcqs`, `focused` or `case` to `init`, so that the preset decides them
(and they follow the usage if it changes later); a mix they pick instead is passed and stays
theirs. Against the session-length table below, Economy's round is "2 MCQs + 1 focused" at about
20 minutes on the rounds without the case and about 45 with an unfolding case (35 with a
one-step one): it fits a session of 25 minutes or more on most rounds; for a shorter session, or
the case in every round, offer the table's cell instead, and a mix chosen from the table becomes
the learner's own (passed to `init`, kept whatever the usage). Do not offer deeper
evidence (Economy has none) unless they ask; one they ask for is passed and stays theirs too.

Then, once, **the extras** as one checklist, each with its cost, ticked as the usage answer has
them (all four, with Full and with Economy); the learner unticks what they do not
want, or accepts it as it stands (use multiple choice allowing several answers where the app
offers it):

> What should each round add? Untick anything you'd rather not have:
> - **Flashcards**: cards for the facts each question touched, released when it is graded, to
>   review daily. A few minutes more preparation per round, and about 10–15 minutes of review a day.
> - **Podcast picks**: episodes at the end of a round, one for each point you missed, with a
>   link for Apple Podcasts and one that opens any podcast app.
> - **Under the hood**: after each round prepared ahead, an explanation in your Library of how
>   something behind it works, such as how a laboratory measures an ion. Three to five minutes to
>   read, when you choose.
> - **Basis questions**: about one round in five, a question asks what a decision rests on. It
>   takes the place of a question, so a round is no longer.

→ pass **only what differs** from the usage's ticks: `config.flashcards`, `listening`,
`under_the_hood`, `basis_questions` false. What is passed becomes
the learner's own (kept whatever the usage); what is not follows the usage. `init` prints `extras`
as they take effect: confirm from it in one line. Say that each can be changed later by asking
("no flashcards") or under Settings → Extras on the page; turning flashcards off stops new cards
and leaves the cards already in the deck, and their reviews, as they are. With flashcards kept,
say in the same line how many cards a round makes at most (`extras.cards_per_round`: 40, Economy
20; one fact a card) and that they can change it; a number the learner gives (1 to 100) is passed as
`config.cards_per_round` and stays theirs. The deck's new cards per day is set on the deck itself.

Then what a round should contain. Recommend **two rounds that take turns: two focused
questions (about 20 minutes), then the full case alone (about 25)**, the default: pass no `mcqs`,
`focused`, `case` or `other_round`, and `session_minutes` 25. A learner who wants the same round every time
gets one mix from the table below; two others may take turns too (`other_round`, `requests.md` §1). Free-text answers show the
reasoning, which is what the feedback and the reviews work from. MCQs are there for whoever
asks for them (quick recognition checks, exam practice); do not add them unasked. The three
kinds, several may be chosen:
- **Focused questions** — a short case ending in one free-text question on a single decision,
  graded on your reasoning (about 10 minutes each);
- **Full case** — history and work-up; differential, tests and management in your own words;
- **Single-best-answer questions (MCQs)** — quick knowledge and recognition checks.

Then: time per session (about 15 · 25 · 35 · 45 min); how often (workdays · three times a week ·
twice · weekly); case style (unfolding · one step · alternate; only if the full case is chosen);
feedback depth (detailed · standard); review with deep analysis every 1 · 2 · 3 months.
Where the app offers structured questions, ask the mix as one multiple-choice question
allowing several answers; if nothing is chosen, use the default.

Spacing, one question with the three choices and their lines (`spacing.line` in `init`'s output
says the same; ADR 0026):

> How soon should topics come back?
> - **Wide** (recommended): topics come back in three weeks to a year and a half, and about half
>   of each round covers new ground: the most of your field in the time you have.
> - **Balanced**: topics come back in two weeks to a year, with about 40% of each round on new
>   ground.
> - **Focused**: topics come back sooner (from a week to six months), for a few areas you want to
>   hold tightly.

→ `config.spacing_preset` `wide` / `balanced` / `focused`; no answer: Wide, the default (pass
nothing). Every choice sends a missed fact to the flashcards rather than bringing the whole topic
back. It can be changed at any time ("spacing focused") or on the page.

Helpers, one question (only where this session can start helper agents; otherwise keep the
default and do not ask): **With helpers (default)** — a separate author writes each round, a
helper checks the sources while you answer, and this conversation only grades, so the grader never marks its own questions and feedback follows
your answers at once · **Single assistant** — one assistant writes, checks and grades; less
usage, a short wait before each feedback. With helpers → `helpers` true; Single → `helpers`
false. `prepare_ahead` stays true unless the learner asks otherwise.

The claims bank and signing are not questions: `init` turns both on (§3; not with `prepare_ahead` false), and §3 explains them. Mention
GitHub only when they ask. One who does not want a bank: pass `config.claims_first` false.

Model, one line, not a question (ADR 0023): "Rounds run on the model you start the conversation
in, and the questions and grading are only as good as that model: rounds are meant for Claude
Opus 5.5 or above. If you start a round below that, I'll check with you first."

**Batch 3 — where you stand** (free text is fine): the domain list with a 1–5 self-rating per
domain, or the two or three strongest and weakest areas; resource preferences (free only?);
anything else to know. And (with podcast picks on) one line on listening: "Any podcast shows you
trust, or want me to avoid?" → `profile.podcast_sources`, always written at setup, with two empty
lists when none are named, so that it is not asked again. Episodes come from the shows on the
episode index's list (`templates/podcast_shows.json` and the shows added since): a trusted show
on it comes first among equal matches; one that is not on it is not searched, so say so and
offer to pass the name on to be added.

The mix sets `mcqs`, `focused` and `case`; the time sets `session_minutes` (15, 25, 35 or 45).
`cme.py` estimates a round at about 5 minutes per MCQ, 10 per focused question, 15 for a
one-step case and 25 for an unfolding one, feedback included (`MINUTES_PER`; `init` and
`settings` print the estimate for the mix as `round`, the opening line of every round gives
it, and the page shows it). Size the mix to the time the learner names, so that the estimate
(in brackets) fits it:

| Mix chosen | ~15 min | ~25 min | ~35 min | ~45 min |
|---|---|---|---|---|
| Focused + full case | one-step case, `focused` 0 (15) | 1 focused + one-step case (25) | 1 focused + unfolding case (35) | 2 focused + unfolding case (45) |
| MCQs + full case | one-step case, `mcqs` 0 (15) | 2 MCQs + one-step case (25) | 2 MCQs + unfolding case (35) | 4 MCQs + unfolding case (45) |
| MCQs + focused + full case | one-step case, `mcqs` 0, `focused` 0 (15) | 1 focused + one-step case, `mcqs` 0 (25) | 2 MCQs + 1 focused + one-step case (35) | 2 MCQs + 1 focused + unfolding case (45) |
| Focused only | 1 focused (10) | 2 focused (20) | 3 focused (30) | 4 focused (40) |
| MCQs + focused | 1 MCQ + 1 focused (15) | 3 MCQs + 1 focused (25) | 3 MCQs + 2 focused (35) | 3 MCQs + 3 focused (45) |
| MCQs only | 3 MCQs (15) | 5 MCQs (25) | 7 MCQs (35) | 9 MCQs (45) |
| Full case only | one-step case (15) | unfolding case (25) | unfolding case (25) | unfolding case (25) |

A cell with a one-step case sets `case_format` discriminate; an unfolding case is the learner's
case style (unfolding unless they chose otherwise; "alternate" takes 15 or 25 minutes for the
case in turn). An unfolding case alone is 25 minutes, so a session of 15 gets a one-step case
or short questions only, and a cell that had to drop a kind the learner chose says so: offer
it ("in 15 minutes there is room for a one-step case, or for one focused question and an MCQ:
which would you rather have?"). Say the estimate when you confirm the mix ("one focused
question and the case: about 35 minutes with feedback"). The learner chooses; they can always
pick other numbers, here or on the page.

| Answer | Setting |
|---|---|
| Where you are / where you're aiming | `profile.journey` / `profile.aim`, the learner's words; `profile.journey_label`, `profile.aim_tags` derived |
| Usage: Full / Economy (also "not sure", or no answer) | `usage` "full" / "economy" (Economy) |
| Guidelines: International / UK / North America / a country / other | `guideline_region` "International" (also when skipped) / "UK" / "North America" / "<country>/Europe" for a European country, else the country / the learner's words |
| Specialty | `profile.specialty` (default "Internal/hospital medicine") |
| Time per session | `session_minutes` 15 / 25 / 35 / 45, and the default rounds (25 or more) or the mix from the table above |
| Two rounds that take turns (default) / one mix for every round | nothing / `mcqs`, `focused`, `case` |
| Feedback depth | `feedback_depth` detailed (default) / standard |
| Spacing: Wide / Balanced / Focused (or no answer) | `spacing_preset` "wide" (default) / "balanced" / "focused" |
| No deeper evidence on topics answered well | `evidence_ladder` false (default true: `evidence_depth.md`) |
| Frequency | `target_sessions_per_week` 5 / 3 / 2 / 1 |
| Self-ratings | `profile.domain_self_ratings` {CODE: n} |
| Podcasts trusted / avoided | `profile.podcast_sources` {"trusted": […], "avoid": […]} |
| Extras unticked (or ticked against the usage) | `flashcards`, `listening`, `under_the_hood`, `basis_questions` false (or true); only those that differ from the usage's |
| Cards per round named (1 to 100) | `cards_per_round` n (default 40, Economy 20) |
| Weakest areas named without ratings | 2 for those domains; strongest → 4 |
| Review every 1 / 2 / 3 months | `review_interval_days` 30 / 60 / 90 |
| (not asked) The app's message timestamp shows the learner's UTC offset | `profile.utc_offset` in hours (-8, 5.5): the date when no timestamp is given (`state_settings.md` §1.1); later `start`/`open --utc-offset` keep it current |

## 3. Create the ledger and the page

`store.md` §5: `cme.py --today <date> init --work <work>` with the answers (the profile holds `journey`, `aim`
and their labels; the config holds `usage`, and `mcqs`, `focused`, `case`, `other_round` only for a mix the learner
chose instead of the recommended rounds: the default passed as `mcqs` 0, `focused` 2, `case` false
is two focused questions in every round and never a case). Pass only what the learner chose or answered: `init` counts every setting a
usage preset decides that it is given as the learner's own, kept whatever the usage (`usage.kept`
in its output). Then publish the `files` it prints to the page made before the questions, or put
them in a folder the learner names or files they keep. Ask which only if more than one is possible and the learner has a preference;
default to the page. Blueprint: `templates/blueprint.json` for internal/hospital medicine (two
levels: 16 areas, 144 topics, 347 sub-topics with their decision points); for another
specialty, first a checked one from `blueprints/` whose specialty matches, else draft one in the same shape (domains with weights, topics with stable IDs such as
`PEDS-01`; sub-topics optional) from that specialty's core-competency or board outline; either way show the domain list for a
quick check before saving. Lower weights for domains that do not fit the practice setting.
After a drafted one is saved, offer once to share it (`blueprints/README.md`: `blueprint-export`;
no is the default).

Tell the learner (show this):

> Your ledger and log are in your private **Clinical CME** page. Rounds work from any device where
> you are signed in; nothing to download or attach. Please keep the page's title as it is — that
> is how the skill finds it. Everything in it can be exported at any time.
> You can put it on your phone's home screen as an icon: I can show you how.

> **Your claims bank** is there too. It holds the medical facts behind your rounds, each with its
> source. It is yours and it is private. It starts empty and grows with every round.
>
> **Doses and thresholds.** Two helpers read each one in its source, separately. One they agree on is used
> at once, in answers and on flashcards. No physician has checked it unless you sign it.
>
> **Signing** is yours to do, and your responsibility. In the **Signing** view of your page you read a
> fact against its source and sign it, correct it or reject it. Doses and thresholds in use stand first.
> Your rounds never wait for it. Keep the page to yourself: signatures do not count while it is shared.

(These only when `init` printed `claims_bank`. `signing.on` false with a `say`: add that line after them.
With a folder: "in your folder" for "there", and in place of **Signing** one line: "You cannot sign facts
yourself: signing needs a Clinical CME page, and your record is kept in a folder." With a single assistant:
"Two separate readings of the source must agree on each one, and it is then used at once". The icon: `phone_icon.md`, read only when they want it. For a folder or files you keep, say where they are and, for files they keep, to attach `state.json` and
`page.json` at the start of each session.)

## 4. Finish setup

- **Always-ready rounds; ask once**, where this session can create scheduled tasks: "Shall I
  add a nightly task that makes sure your next round is prepared, so it always starts at once
  even if you close the app early?" Yes → `prepare_only.md` §2. No is the default.
- **Reminders are optional; ask once.** "Would you like reminders for your sessions?" No (the
  default) · Yes, matching my frequency. Save with `settings --config '{"reminders": …}'`.
  Yes: if this session can create scheduled tasks, create one matching `target_sessions_per_week`
  (days and time the learner names, their time zone) with the prompt "Run a clinical-cme round";
  confirm in one line. No scheduling here: say so, keep `reminders` true for a later session.
- Offer the first round now. After its feedback, ask whether it felt too easy, about right or
  too hard. Too easy or too hard: ask what they would add to "where you are", and save their
  words with `settings --profile '{"journey": "…"}'` (`requests.md` §1). The difficulty is
  never adjusted from scores on its own.

## 5. FAQ (answer on request)

**What is my claims bank?** The medical facts behind your rounds, one short sentence each, with the
source and where in it the fact stands. New questions are written from it, and each round reads some
of it again and adds more. It is on your Clinical CME page, under Settings, and nobody else sees it.
You need not do anything with it. You can save it as a file at any time ("export my claims bank").

**What if the claims bank gets too large?** You are told once, long before it stops working. You can
then move it to a private GitHub repository of your own ("move my claims bank to GitHub").

**Has a physician checked the doses?** No, unless you signed them. Two helpers read each dose or threshold
in its source, separately, and it is used as settled only when they agree. Signing is yours to do, and your
responsibility: open **Signing** on your Clinical CME page, where those in use stand first. You can also ask
for only signed doses on your cards ("only signed doses").

**Do I have to sign?** No round, answer or card waits for it, unless you ask for only signed doses. You are
reminded at most once in seven days, and can stop that ("stop reminding me to sign") or do without the view
("turn signing off"). Until you sign a fact, its card says that no physician has.

**What is the difference between Full and Economy?** How much of your Claude usage the rounds
take. Full: every claim the feedback rests on is
checked against its source, and repeat topics you answer well get the studies behind the recommendation. Economy uses noticeably less: only the
facts the answer keys turn on are checked, there is no deeper evidence, and
rounds are smaller (2 MCQs and a focused question, the case every other round). The quality is
lower, as fewer sources are checked. The helpers run on Opus either way; the rest runs on the
model you start the conversation in (see "Which model runs my rounds?").
Switch at any time: "use Full", "economy please", or Settings on your page. A setting you chose
yourself (the round mix, listening) stays as you chose it either way.

**Can I turn flashcards, podcast picks, Under the hood or basis questions off?** Yes, each on its
own: ask ("no flashcards", "podcasts back on") or use Settings → Extras on your page. Flashcards
cost a few minutes more preparation per round and about 10–15 minutes of review a day; turned
off, no new cards are made, and the cards already in your deck, with their reviews, stay as they
are. Each choice is yours whatever the usage (Full or Economy). How many cards a round makes at
most is yours to set too (40 by default, 20 with Economy; each card one fact): ask ("60 cards per round") or set it
under Extras.

**How long does a session take?** As long as you set; ask for a shorter or longer round any time
("just three MCQs today", "only focused questions today").

**What is a focused question?** A short case — a few lines of history and the results you would
have at that moment — that ends in one open question on a single decision: the most likely
diagnosis, the next test, what to do now, where the patient should go. You answer in a few lines
and say why; the grading is on that reasoning (the right answer without a reason scores at most
3 of 5). It takes about ten minutes with its feedback.

**Can I make the questions harder, easier or aimed at an exam?** Yes: say so in your own words
("I'm a fellow now", "I'm sitting the exam in May, aim at that"), or rewrite the paragraph under
Settings on your Clinical CME page ("Where you are", "Where you're aiming" → Update). The next
round is written for what you wrote. Nothing changes the level behind your back: your scores
decide when a topic comes back, not how hard the questions are.

**Can I change what a round contains?** Yes, any time: in your Clinical CME page (Settings → "What
goes into a round": switch MCQs, focused questions and the full case on or off and set how many),
or ask in a chat ("add a focused question to my rounds"). A change on the page applies from your
next round; whichever change you made last wins.

**Can I choose the area of a block?** Yes. At the end of a block the next area is proposed with
the reason (where you are weakest, or what has waited longest); say "pick another" for the next
suggestion, or name the area you want ("cardiology next"). You can do the same in the middle of
a block: it ends there, and the new one starts with your next round. Nothing is lost: what you
have done stays in your record and comes back as repeats. Your page shows the current block and
how far you are through it.

**Why won't it tell me the topic?** Knowing the topic changes how you think. The topic and the
reason it was chosen are revealed with the feedback: the short questions' when you have
answered them, the case's at the end.

**Can I see the answer in the assistant's working steps?** Helpers' work appears as steps
called "Prepare the round" and "Check sources", and the assistant's own as "Update today's
round"; with helpers on, the assistant you talk to has not even read the answers until you
have given yours. Do not expand those steps before answering.

**How is it this fast?** Each round — the short questions, the case and the notes for your
feedback — is written, and its sources checked, at the end of the round before and kept,
packed, in your page. So a session starts at once, the case appears the moment the questions
are graded, and nothing has to be looked up after you reply. Say "helpers off" or "don't
prepare ahead" to turn either off.

**Does the preparation finish if I close the app?** It runs right after the closing message.
Where your sessions run in the cloud it carries on; where they do not, or if you leave before
the reflection, it may not finish — nothing is lost, the next round is then written at its
start. To be sure a round is always ready, say "prepare my rounds overnight": a small
scheduled task checks each night and prepares one only if none is ready.

**Who writes the questions and who grades them?** With helpers on, three different assistants.
An *author* writes the round. The assistant you talk to *examines*:
it grades your answers against the checked evidence, and treats the author's answer key as a
colleague's opinion, not as the truth — if the key is wrong or too narrow, it says so and
credits you. A *checker* looks up and reports the sources. The author and the checker run on
Opus; the examiner on the model you started the conversation in.
With helpers off, one assistant does all three.

**Which model runs my rounds?** The one you start the conversation in grades your round. The
helpers that write and check it run on Opus, with Full and with Economy: in tests on the
owner's past rounds, Sonnet and Haiku missed answers and faults that Opus caught every time.
Rounds are meant for Claude Opus 5.5 or above: a round started on anything below (Haiku, Sonnet,
or an older Opus) asks you first whether to go on or start again in a stronger model.

**Why did my round start with a pause this time?** The prepared round is used only if nothing
changed since it was written (the round mix, a setting that changes the questions, a review) and you did not ask for
a special round; otherwise it is written at the start.

**What is the Listening section?** Podcast episodes for the round, one for each point that
mattered, short or long: for each point the few episodes that fit it best are listed and the
one that teaches it best is chosen, or none when none is good enough; the section says when an
episode only touches the point. Each comes with a link for Apple Podcasts and one that opens
the episode in whichever podcast app you use. The episodes come from a list of about a hundred
medical shows that is refreshed weekly; nothing is searched while you answer. An episode is not
given twice, and what you say of an episode ("that one was weak") is kept and moves its show up
or down. Name shows you want avoided at any time, or say "listening off".

**Whose guidelines does it use, and for which specialty?** The ones you chose at setup
(International, meaning the major European and US societies, and internal/hospital medicine
unless you said otherwise). Change either any time: "use UK guidelines", "my specialty is
geriatrics".

**What is in a round, and can I change it?** Unless you chose otherwise at setup, two kinds of
round take turns: two focused questions (about 20 minutes with feedback), then a full case alone (about 25);
with Economy, 2 MCQs and a focused question every round, with the case every other. Change either, or have the same mix every time, under Settings on your page or by asking. If you
stop a round part-way, that kind comes again; "just the case today" counts as the case's turn.

**Can I choose the area?** Yes: "a cardiology round". The domain is then known, the question is not.

**Can I use it from my phone or a work computer?** Yes, when your ledger is in your Clinical CME
page: open any chat in an app that can read the page's files, invoke the skill, and the round
starts. With a folder or files you keep, use a device that can reach them.

**What is stored, and where?** Everything is in your private Clinical CME page (or your folder):
the ledger (scores, due dates, gaps, coded errors, settings) and one document per session, word
for word. Nothing is shared unless you share the page. "Give me my data" exports it all.

**How do I find an old case?** Open the page and search, or ask: "find my cases on sepsis".

**Can I use the cases for teaching?** Yes: "make S0042 into a teaching case" gives a student
handout and a facilitator guide; your own answers are never included.

**Can I edit the log?** Please don't. Corrections are added as dated errata pointing to the
original session.

**What is the deep analysis?** At each review, the assistant reads your coded answers and the log for
the period and reports strengths, weaknesses, recurring thinking and knowledge errors,
calibration and progress, with a candid "critical feedback" section and an agreed plan. It uses
published frameworks (SIDM ART, Graber's error categories, Croskerry's biases, Revised-IDEA,
Brier calibration, R2C2), adapted; it is one rater's judgement, not a validated test.

**What are drills?** A recurring pattern found at a review can become practice: some later
cases are built to tempt it, and the feedback says whether you avoided it.

**How is the next date decided?** Spaced repetition: strong answers come back later, weak ones
sooner, though never sooner than three weeks (two with Balanced spacing, one with Focused), so that a repeat tests what you kept rather than
what you just read; feeling confident while scoring low brings a topic back quickly. A gap stays
open until a later question tests that exact point and you answer it well.

**What if I skip the reflection or walk away?** After the final feedback the round is saved; reply
"skip" to save without a reflection. If you leave before giving it, the next conversation offers it
once before the next round; say "skip" there to go straight to the round. If you stop after the
short questions, say so ("no time for the case") and they are saved on their own; if you simply
leave mid-round, nothing is recorded and the same topics come back next time.

**I ran out of usage in the middle of a round (or closed the chat). What now?** Once your usage is
back, open the same conversation and say "continue": the round usually carries on where it stopped.
If that conversation cannot go on, start a new one and say "my last round stopped". The assistant
tells you in one line what your record holds: your last saved round, and what becomes of a round
after it. A round is saved just after its final feedback; once saved, nothing is lost: a reflection
still to come is offered first, and you can give it or skip it. A round stopped before then was not
saved: one prepared ahead starts again with the same questions, so paste the answers you gave in
the old conversation (do not answer afresh if you had already seen the feedback); one written
during that session starts again as a new round, with new questions on the topics that are due.

**What if I fall behind?** Nothing breaks: overdue topics come first at your normal round size,
and while six or more are overdue, repeats get more of each round until fewer are left.

**How do I reset or stop?** Say "start over" (a fresh ledger in the same page) or delete the page.

**Does this count as CME credit?** Not on its own; the review can summarise time and topics for
a self-directed-learning record. Check your regulator's rules.
