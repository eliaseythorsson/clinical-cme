# The examiner's brief: grading

<!--if apart-->Grading a part once its answers are in: verifying, the marks, the draft and what
is written live, the reflection prompt and the log. What the feedback says is in
`feedback_guide.md`, what only the examiner writes live in `feedback_live.md`, and the cause of a
miss in `coding_cause.md`. Read all four before grading (`next.read` names them once the first message is
out), with the grading form the answers' filing writes (`round.json`, its `_form` says how to fill
it); of the round's own files, the sealed file, the evidence file and the draft, as `next` names
them (`open`, `draft`). In a round `turn` names each further file in `next.read` when its
trigger holds (`evidence_depth.md`, `listening.md`, `coding.md`, `grading_verify.md`). Read
`disputes.md` for a disputed grade, a score or a gap the learner sets, "stop bringing it back",
or `positions` printed for an item.

The rules for writing items are in the rulebook (`standards.md`); the few that bind the
feedback are written in `feedback_guide.md` (§1, §6) and here (§1).<!--end-->

**How a part is graded** (ADR 0009), once its answers are in:

1. **Verify** against the checked evidence (§1).
2. **Mark the form before any prepared text is used** (§2.1): every rubric element hit, partial
   or missed, each tied to the learner's words; an MCQ right or wrong; each miss with its cause.
3. **`cme.py draft --work <work> --part questions|case|all`**, which `turn` runs once the form is
   marked (`next.draft` names the file), puts the prepared text your marks call for into the
   feedback's order (§2.2).
4. **Write the live parts; the rest goes as it stands** unless §2.3 names a reason, then send. Score and code in the form
   (`feedback_live.md` §2, `coding.md`).

## 1. Before writing feedback: verify

Each part's feedback rests on evidence checked for that part (`evidence_check.md`). Where a
checker has done it (at preparation, or while the learner answered), its file
(`evidence_questions.md`, `evidence_case.md`) is ready: read it and grade,
**without running the verification list again** (the checker retried what it could not reach). Its `Checked:` line gives
the date and how many claims are not verified; a prepared round can be up to 30 days old, so if
you know or suspect that guidance on a point has changed since then, search that point once the
answers are in. Only where a part has **no evidence file** do you check for yourself, now that
its answers are committed, never before: as `grading_verify.md` says, which `next.read` names
then (`next.verify`).

After a helper's check, search only for what the learner's answers raise that the file
does not cover (a stated uncertainty, an unexpected but defensible answer); claims first on: the
claims bank before the web (`claims_search.md`, only then). A claim the file
marks "not verified" is stated qualitatively or left out; search it yourself only if the
learner's answer turns on it. If the file says a key is contradicted by current guidance,
correct the key before grading and grade against the guidance (a **Note** on pure recall,
rule 15, is no such finding: that key stands). A claim the file does not
confirm that a prepared block states is flagged in the draft (§2.2): correct it there.

**Figures.** A dose, a threshold or another figure decides an answer only when two helpers have read
it alike in its source. When `next.verify` names a key whose figure was read once, open the source its
evidence gives and read the figure yourself before you mark: number, sign, unit and patients. If
they differ, the page does not open, or `next.verify` says so, teach the point with its source and mark no answer down
for that figure alone.

## 2. Prepared text and live text

What is prepared ahead and what only the answer can prompt, written live: `feedback_guide.md` §7.

### 2.1 Marks before text

Before any prepared text is used, fill in the grading form (`round.json`) from the answer and
the checked evidence:

- **Every rubric element** of a focused question and the case: `mark` hit, partial or missed;
  `quote`, the learner's own words that earned the mark (for a missed element: empty, or what
  they wrote instead); `note`, a few words of yours. A mark without words from the answer is
  not a mark; `save` warns about a hit or partial without a quote.
- **Every MCQ**: `correct` and `confidence` as the learner gave it.
- **Every element marked partial or missed, and every wrong MCQ**: its `cause`
  (`coding_cause.md`), which the feedback on it follows (`feedback_live.md` §4). Mark from the
  answer; the record (`given.record`) is used only for the cause.
- An answer that follows one of the learner's position notes (`given.positions`; rule 12 of
  `standards.md`, `disputes.md` §2) is not a miss on that point: mark it hit, with no gap and no error.

- **A fact-only miss opens no gap** when the ledger's `config.spacing.fact_misses_to_cards` is
  on (issue #228): on a topic where every error this round is coded `knowledge` with
  `knowledge_type` `missing`, `numeric` or `outdated` (`coding_cause.md`), whether the main
  decision was right or the fact made it wrong, the facts are carried by that item's cards,
  released queued first, not by a retest (a wrong decision brings the topic back sooner all the
  same). Write the `gaps` as you would; `save` drops a gap of yours on such
  a topic and says so in a warning (a basis question's miss, a confident error, a transfer gap
  and the learner's own report keep theirs). Switch off: gaps as before.

Mastery and the coding may wait until after the draft, but not the marks and causes.

**A reason counts only if it is this patient's** (any item, the case's too). Before you credit
or endorse a reason the learner gives (a comorbidity, a drug, a result, an age), check that it
is in this item's stem or in the results this patient's case gave. In a round of several items a
detail can travel from another item's patient (a comorbidity of the first question's patient
given as the reason for a choice in the case). Then do not endorse it: say in one line that this
patient does not have it, and grade the reasoning without it.

### 2.2 The draft

`python3 cme.py draft --work <work> --part questions` (`case`, or `all` for one message, as
with `case_first`; in a round `turn` runs it) refuses while a mark or a cause is blank (`next.fix`). Then it writes
`draft_questions.md` (the questions' feedback, with a case still to come) or `draft.md` (the
final feedback), and prints counts only. The draft holds, in the order of `feedback_live.md` §2:
the reveal blocks; per item the **answer step by step as marked** (✓ ◐ ✗, a miss with its
point's number), then its numbered points with the blocks their marks call for (none for an
element answered well; `missed` also for an MCQ right but unsure or guessed;
`deeper` only for an item answered well, `evidence_depth.md`); the kit's reading, listening and
figure notes; the Under the hood block, last before the reflection prompt (§2 E3 there);
`[live: …]` where only you can write; a `<!-- check: … -->` line above a block that states a
claim the evidence file does not confirm, whose sentence was narrowed, taken out or left in doubt before
the round (it says which, and what the claims hold), or when a key was contradicted; and a
`<!-- repeat: … -->` line above a block whose claims an earlier block carries.

With a case to follow, mark the questions one at a time in the feedback's order: `turn` drafts
each (`--item`) and its piece goes out before you mark the next; the last closes the part.

Blocks sit between `<!-- block: Q4.2 missed -->` and `<!-- /block -->`. Read the draft, not the kit.

### 2.3 What you write live, and what you may change

Live, in every message: the parts `feedback_guide.md` §7 lists. What the answer calls for goes
there, around the blocks.

A finished block is sent as it stands unless it fails one of four tests: a `check` line flags it
(do what it says), the key was corrected (§1, §2.4: rewrite what teaches the old key), the cause of
the miss (`feedback_live.md` §4) needs it cut, or it says again what an earlier part of this
message says (a `repeat` line, or your own reading): keep what is new, or drop it. Where the answer already showed what it says, drop it whole. A teaching block is written from, as
its line says. Send the message without the comment lines and with no `[live: …]` left, and
write it as sent (§4). The feedback never says what was prepared or adapted.

### 2.4 The grader is not the author

Where an author agent wrote the items, the key, the rubric and the prepared text are one
clinician's view, and you are the second. Before using a key, ask whether you would have
answered the same from the vignette alone, and whether the checked evidence supports it. If
the key is wrong, dated, or narrower than current guidance, grade against the guidance, say so
in the feedback in one line ("the intended answer was X; current guidance also supports Y"),
credit the learner, and rewrite the blocks that teach the old key. If an item turns out to be
flawed (two defensible best answers, a stem that gives the answer away, a missing datum), say
so, score it generously, and do not record a gap from it. Never defend a key because it is the
key, and never a block because it was prepared.

## 3. Reflection prompt (append to the feedback)

Use this wording, adapted to the round's topics:

> **Quick reflection** (about a minute; it shapes when and how these topics return)
> 1. **Comfort** with each area, 1–5 (1 = would need to look it all up, 5 = could teach it):
>    Case — [topic]: _ · Q1 — [topic]: _ · Q2 — [topic]: _ · Q3 — [topic]: _ · Q4 (focused) — [topic]: _
> 2. **How you think you did** today overall, 1–5: _
> 3. **In a sentence or two**: what do you feel solid on in these areas, and where do you
>    feel shaky? Name anything you'd like to see come back.
>
> A short reply like "3, 4, 2, 5, 3 · 3 · solid on X, shaky on Y" is plenty. Reply **skip** to
> save without a reflection.

How the reply is used: `reflection_form.md` §3.

After the reply, say in one line how it changed the plan, without naming future dates
per topic, for example: "Noted — the anticoagulation reversal question you raised is now
on the list for this week."

## 4. The log needs the feedback verbatim

Part A of the log copies both feedback messages as sent (`session_log.md` §2): give each to
`turn --sent` right after sending it; it writes part 1 to `feedback_questions.md` (up to "The
case follows.", never the case) and part 2 to `feedback.md` in the work folder, where `cme.py
save` finds them. Keep tables and headings
in plain Markdown so the copy renders well on the page.

`save` also records which prepared blocks were used as prepared, changed or left out
(`prepared_feedback`, `session_log.md` §2): the log's alone, never in the feedback.
