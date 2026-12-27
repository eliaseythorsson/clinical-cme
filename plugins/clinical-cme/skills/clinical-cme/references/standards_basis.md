# Rule 14. Basis questions

<!--if apart-->A rule of the rulebook (`standards.md`), kept in its own file because the author reads it only
when the plan has a `basis_question` (`author.md` §1).<!--end-->

About one round in five, the plan's `basis_question` turns one focused question into a **basis
question**: the decision is asked together with what it rests on, inside its clinical setting
("the auto-diff flags atypical lymphocytes: what is the machine measuring, and what do you do
now?"; ADR 0017). It **replaces** that item, never adds one, so the round's mix and time stay.

1. **Which item**: one of those the plan marks `basis_candidate` (a focused question with no
   drill and no gap to retest), the one whose decision rests most on how something works: how
   a test is measured, how a dose was derived, how a breakpoint is set, how an analyser
   classifies cells. Its topic, sub-topic and aspect stay the plan's.
2. **The stem** is a focused question like any other (`question_design.md` §11): a vignette and one
   free-text decision, whose answer needs the mechanism ("what is it measuring, and what do you
   do now?"). Never a textbook question cut loose from a patient, and **unannounced**: nothing
   the learner reads names the kind of question (rule 11).
3. **The rubric** (rule 9) has two to four elements, at least one for the **basis** (what the
   test measures, what the dose was derived from, in the words a clinician would use) and at
   least one for the **decision** it changes; each element can be marked against an answer.
   The kit's blocks are those of a focused question (rule 8); the round has **no Under the
   hood note** (the plan's `under_the_hood` is false).
4. **The key header** carries `basis: yes` (rule 9); no other item does.
5. **Skipped** only when no candidate has a mechanism that changes its decision: then
   `kit_questions.md` gets a section `## Basis question` with the one line `none: <why>`, and no
   header carries `basis`. The engine owes the round's share and makes it up: the next round
   that can have one has one for certain (`make_up`), still never in two rounds in a row. A
   round that skips it has no basis question, so it has its Under the hood note as any round
   does (rule 8; a `none:` line there too when no mechanism changes a decision).

<!--if examiner-->Graded like any focused question (`grading.md` §2.1); a miss is a **gap on the item's own
topic**, the clinical tag, not on a topic of lab methods or pharmacology: `save` opens it when the
examiner wrote none there.<!--end-->
