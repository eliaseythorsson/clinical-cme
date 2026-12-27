# Rule 8. The Under the hood note

<!--if apart-->Part of rule 8 (`standards_kits.md`), in its own file: no checker reads it.<!--end-->

**Under the hood** (`## Under the hood`, in `kit_case.md`, or in `kit_questions.md` when the
round has no case; only when the plan has `under_the_hood` true, or its basis question is
skipped, `standards.md` rule 14): **one note per round** on the
underlying knowledge behind a decision the round tested — how a test is measured, how a dose
was derived, how a breakpoint is set, how an analyser classifies cells — for the item whose
mechanism most changes what the learner does. It is the block `<id> hood`, where `<id>` is that
item's key id (`<!-- block: Q2 hood -->`, `<!-- block: case hood -->`), and it is written like
every block (points 1 and 3 of "How they are written", `standards_kits.md`), with these limits:

1. **Its first line is its heading**, `**Under the hood: <what it explains>**`; no Markdown
   heading (`#`) inside it.
2. **At most 150 words**, the heading included: the mechanism, only as far as the decision needs
   it, in the profile's pitch (rule 4).
3. **It ends with a paragraph that starts `**How this changes what you do:**`**: the bedside
   decision the mechanism changes, in one to three sentences.
4. **Checked**: its mechanism and the practice it ends with are on the verification list of the
   sealed file beside that kit, the line ending with `[Q2 hood]`, so the checker confirms them
   like any other claim.
5. **Skipped** with one line in the section, `none: <why>`, when no mechanism behind a decision
   of the round really changes one; never a note for its own sake. It never becomes a card
   (ADR 0017).

<!--if examiner-->The note is sealed with the kit; the final feedback gives it last, before the reflection prompt
(`feedback_live.md` §2 E3), and the learner's page lists it under "Reading, listening & figures".<!--end-->
