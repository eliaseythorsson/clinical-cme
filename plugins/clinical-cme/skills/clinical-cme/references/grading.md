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

**How a part is graded** (ADR 0009), once its answers are in: verify against the checked evidence
(§1); **mark the form before any prepared text is used** (§2.1); the draft then puts in order the
prepared text your marks call for (§2.2); write its live parts and send the rest as it stands
(§2.3). Score and code in the form (`feedback_live.md` §2, `coding.md`).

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

<!--if apart-->What is prepared ahead and what only the answer can prompt, written live: `feedback_guide.md` §7.<!--end-->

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
- **Every element marked partial or missed** says what it `asks` for, an action or reasoning. An
  action, and any element with `limits` beside it, also says whether leaving it out would have
  changed something **for this patient** (`changes`), and in `without` what, or why nothing.
  Nothing sets it aside: no loss of score, no cause, error, gap or point. A claim in `limits`
  decides nothing by itself, and no claim is no support: an action this patient needed is marked
  down as strictly as ever. Of two joined actions mark the one needed; the other goes in `aside`.
  What its author wrote is filled in, after `author:` what goes wrong without the action: keep it or
  change it. Whether it would have gone wrong here is yours to say.
- **An `optional` element** is hit or `not done`: no source asks for it in this patient. Credit it when
  done (one `wrong` here: say why not instead); it is never a miss, and lifts no item over a missed main
  decision (2 at most).
- An answer that follows one of the learner's position notes (`given.positions`; rule 12 of
  `standards.md`, `disputes.md` §2) is not a miss on that point: mark it hit, with no gap and no error.

- **A fact-only miss opens no gap** when the ledger's `config.spacing.fact_misses_to_cards` is
  on (issue #228): on a topic where every error this round is coded `knowledge` with
  `knowledge_type` `missing`, `numeric` or `outdated`, the item's cards carry the facts, not a
  retest. Write the `gaps` as you would; `save` drops such a one and says so (a basis question's
  miss, a confident error, a transfer gap and the learner's own report keep theirs).

Mastery and the coding may wait until after the draft, but not the marks and causes.

**A reason counts only if it is this patient's** (any item, the case's too). Before you credit
or endorse a reason the learner gives (a comorbidity, a drug, a result, an age), check that it
is in this item's stem or in the results this patient's case gave. In a round of several items a
detail can travel from another item's patient. Then do not endorse it: say in one line that this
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
`[live: …]` where only you can write; a `<!-- check: … -->` line where a claim is not confirmed,
a key was contradicted, or a sentence narrowed, taken out or left in doubt; and a
`<!-- repeat: … -->` line above a block whose claims an earlier block carries.

With a case to follow, mark the questions one at a time in the feedback's order: `turn` drafts
each (`--item`) and its piece goes out before you mark the next; the last closes the part.

Read the draft, not the kit. What was set aside or is optional is listed at its top.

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
flawed (two defensible best answers, too few tempting options, an answer given away, a datum missing or unrealistic), say
so, score it generously, and do not record a gap from it. Never defend a key because it is the
key, and never a block because it was prepared.

## 3. Reflection prompt (append to the feedback)

Use this wording under this title, adapted to the round's topics:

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
per topic, for example: "Noted — the reversal question you raised is on the list."

## 4. The log needs the feedback verbatim

Part A of the log copies both feedback messages as sent (`session_log.md` §2): give each to
`turn --sent` right after sending it<!--if apart-->; it writes part 1 to `feedback_questions.md` (up to "The
case follows.", never the case) and part 2 to `feedback.md` in the work folder (pieces joined), where
`cme.py save` finds them<!--end-->. Keep tables and headings
in plain Markdown so the copy renders well on the page.
