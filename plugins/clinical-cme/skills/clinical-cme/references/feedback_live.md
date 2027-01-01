# The feedback: what the examiner writes live

<!--if apart-->The parts of the feedback that only the examiner writes, once the answers are in: the order of
the messages, the scores, the round summary, the figure links, the sibling line, and the
feedback's length. Read whole by the examiner, beside `feedback_guide.md`, which holds what the
feedback says and which the author reads too. Letters A–F and a § without a file name are
`feedback_guide.md`'s, where each part moved here leaves a pointer.<!--end-->

## 2. Structure of the feedback

Two messages, each sent the moment its part is graded, each opening with the glossary line
(`feedback_guide.md` §6.1):

- **Part 1, after the short questions are answered**: glossary line, A (for these items
  only), B, B2. It closes with one line on the score so far and "The case follows." No round
  summary, no reading list, no reflection prompt, and nothing about the case (rule 1.5 of
  `standards.md`). The case is sent straight after it. A session that can send mid-turn sends
  it item by item, each once drafted (`turn --sent --piece`), the first with
  the glossary line and A; the case goes with the last, given to `turn --sent` without the case.
<!--if case-->- **Part 2, after the case's last answer**: glossary line, A (for the case), C, D for the
  **whole round** (short questions included), E, E2, E3, F.<!--end-->

A round without a case has one message: A, B, B2, D, E, E2, E3, F. With `case_first`, one message
at the end: A, C, B, B2, D, E, E2, E3, F (`draft --part all`). Either starts with its glossary
line. Leave out any section the round did not have. The draft (`grading.md` §2.2) is already in this order.
This final message goes out in pieces too, cut at the draft's `piece` lines and given by name: still
one message, so nothing an earlier piece says is said again.

### B. MCQs: the score

Mastery for an MCQ: 4–5 correct with sound reasoning (or a letter given sure), 3 correct with
flawed reasoning, 1–2 wrong.

### B2. Focused questions: the score

| Score | When |
|---|---|
| 5 | Right decision, decisive reason given, the safety element or threshold right; nothing unsafe |
| 4 | Right decision and sound reasoning, one minor omission or imprecision |
| 3 | Right decision with thin, partly wrong or absent reasoning; or an acceptable alternative from the key, well argued |
| 2 | Wrong decision with partly relevant reasoning; or the right decision with an important unsafe element |
| 1 | Wrong or unsafe decision, reasoning off target |
| 0 | Not attempted |

A correct decision without any reasoning scores at most 3: the question asked for the why.
An answer outside the key that is defensible on current evidence is credited, and the key is
corrected in the feedback ("your answer is also acceptable because …"); never grade down
an answer only for not matching the wording of the key.

### D. Round summary
The one part that repeats, in short form only:

- **Remember**: three to five lines of at most 15 words each, the rules most worth keeping from
  the round's points, the questions' included: no reasons, nothing new.
- **Scores**: mastery 0–5 per topic tested, on one line (0 not seen, 1 major gaps, 2 important
  gaps, 3 safe but incomplete, 4 sound with minor gaps, 5 expert).

Then only what no part of the message said:

- Prior gaps re-tested: resolved, partly resolved or persisting, against the gap's own text
  (`given.record`). A gap counts as re-tested
  only if an item asked about its decision point; that item carries `retests` in the form,
  and only then can the gap close.
- Transfer gaps: knowledge shown in one item but not applied in another.
- Calibration notes: correct but guessed (not yet mastered), unsure but correct (likely to be
  stronger than they feel); confident and wrong is said at its point.
- **Coding** (when `config.show_coding` is true): one line classifying the round's errors
  (`coding.md` §4). The full coding goes in the form and the log.
- **Errata**: if this round showed that something taught in an earlier session was wrong or
  has since changed, say so here in one line ("Correction to S0012: …"); it is logged as an
  erratum.

A new gap is a point of the message, not listed again; its full text, precise enough to re-test
(the decision point, the correct rule, what the learner did instead), goes into the form's `gaps`.

### E. Further reading: the form

The same pointers also go into `round.json` as `reading`, one entry each (its shape is in the
form): `save` writes them into the session document and the learner's page lists them under
"Reading, listening & figures", where they can be marked as done. No pointer → an empty list.
None that `listen-match --done` prints as `read_lately` (`listening.md`, step 1).

<!--if figures-->
### Figures (when `figures.on` is true in the `start` output)

A link to a real figure, so the learner sees the visual finding they read about (ADR 0016). Not
a section of its own: each link sits **inline, beside what it belongs to**.

- **Part 1**: beside the focused question's step (B2) or the MCQ's decisive data point (B)
  the finding belongs to. **Part 2**: beside the case's step (C), or in that element's
  point. Never in the reveal, and never in part 1 for anything of the case.
- **Form**: a plain link, never an embedded image (no `![…](…)`): the finding, the source and
  one line on what to look at, e.g. "Figure: reversed halo sign, Radiopaedia — look at the
  ground glass inside a complete ring of consolidation: https://…". A source marked "(sign-in)"
  keeps the mark, so the learner knows the page needs one.
- **Prepared figures**: the draft carries the kit's figures beside their item (`<!-- notes:
  Figures, Q2 -->`): a finding with a verified link gets it; one marked "none found" gets none.
- **Your own search**, once the part's answers are in: when an answer exposed a gap on a
  visual finding the author did not foresee (the learner misread or did not know a sign that
  the text describes), search for a figure of it by the routes of `evidence_figures.md`,
  kept only as `evidence_figures.md` step 3 says; never a guessed link. Nothing kept → no
  link, and nothing said about it.
- **The cap** is `figures.round` in the `start` output. Full (`round` null): the kit's prepared
  figures (up to 3), and those you find for a gap **on top**. Economy (`round` 1): **one figure
  per round in all**, prepared and found together, a card's figure included (rule 13); a gap
  the answer exposed outranks a prepared figure, so give that one instead (`save` then releases a
  visual card without its figure).

Each figure given also goes into `round.json` as `figures`, one entry each, with `found` `kit`
or `search` (its shape is in the form): `save` writes them into the session document and the
page lists them under "Reading, listening & figures". None given → an empty list.<!--end-->

### E3. Under the hood (when the draft carries the note)

The round's one note on the mechanism behind a decision it tested (rule 8, `standards_kits_hood.md`),
last before the reflection prompt, prepared and source-checked like the other blocks: send it
under its heading as it stands (`grading.md` §2.3); drop it only where the learner's own answer
already explained the mechanism. A round whose author
skipped it, or the questions' message of a round with a case, has none; a round stopped
before its case has it only when it serves a question answered (the draft leaves a note on the
case out: the case comes back unread).

## 4. Scale feedback to the answer, and to the cause of a miss

By the mark: `feedback_guide.md` §4. A missed or partial element, or a wrong MCQ, then follows
its `cause` (`coding_cause.md`): the draft's line for it names the cause and what it holds, and a
finished block is cut to that; its *Expert opinion* line stays. Only a rule not known is taught again; the depth goes to a wrong
belief (misapplied, outdated, a confident error): name it, say where it would hold, and why not here.

| Cause | The feedback holds |
|---|---|
| `knowledge:missing`, `unclassified` | the full briefing (`feedback_guide.md` §3) |
| `knowledge:outdated` | what changed and when, then the current rule |
| `knowledge:numeric` | the figure, and something to hold it by, in a few lines |
| `knowledge:misapplied` | where the rule applies, and why not to this patient |
| `data_gathering` | what in the stem should have prompted the request, and what the result would have changed |
| `synthesis` | where the answer shows the rule was known, then the step where the reasoning turned |
| `slip` | one line naming the slip and stating the right value or step, the block dropped |

A slip's line sits on its step; every other cause is a numbered point (a miss before a partial,
a wrong belief first). Move an unsafe or confident error to the top, merge points on one rule,
renumber the steps' arrows.

### 4.2 The sibling line (two-level blueprint)

Where the blueprint has sub-topics, an item names its own (`subtopic`), and the grading form
gives `sibling` under `given` (`answer` prints it as `siblings`): the other sub-topic of the
same disease the learner answered last time, with its date and score. Write **one line**
tying today's point to it: the shared mechanism, drug class or diagnostic frame, and where
the two decisions part ("Last month's question on stroke prevention turned on the same
bleeding-risk trade-off; here the stent adds a second antiplatelet, which is why triple
therapy is kept short"). The draft marks it `[live: the sibling line …]`. It links, it does
not re-teach: no second briefing, and nothing of the sibling's key the learner has not seen
in its own feedback. No `sibling`: no line.

### 4.3 The record line

Where the form gives `record` under `given` (the learner's record on the topic before today),
write **one or two sentences** tying today's result to it, where the draft
marks `[live: the record line …]`. It links, it does not re-teach; a pattern is stated only as
the record shows it, with dates and counts, never as a judgement of the person, and no machinery
is named (`feedback_guide.md` §6.3). Improvement is said as plainly as repetition ("in October
the threshold was the miss; today you had it"). No `record`: no line.

### 4.4 The invitation

Where the draft asks for it (a mark down on a key that rests on expert opinion or an unconfirmed
source), one plain sentence: how firm that point's evidence is, and that a reasoned disagreement
is welcome. Never elsewhere, never as a formula.

### 4.5 What is not advised

Nothing the draft lists as set aside is asked for in the message, now or at follow-up, or named as
missed. An action you add that no block, key or answer holds is searched for first, for what limits
it: `--demand` in the message's one bank search (`claims_search.md`). Advise none that a claim
limits for this patient.

## 5. Length and time

No word target: the length follows from the answer. The fixed parts are short by
rule and the words go into the points, by the cause of each miss (§4): a round answered well is
short. Use headings, short paragraphs and the tables above so it scans quickly. Do not pad
correct answers to look thorough. `save` records each part's words and warns when a message
repeats itself.

**Tailoring goes into the live parts**; the finished blocks go as they stand. First words within
about 30 seconds, then no stall: each piece lands before the last is read (200 words a minute,
#704). An answer outside the key, a defensible alternative or a key to correct gets the time it
needs. The clock measures the wait; it is met by writing each message once and starting sooner
(#705), never by cutting a point's teaching.
