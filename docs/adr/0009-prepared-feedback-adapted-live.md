# Feedback is assembled from prepared, checked text and adapted live to the answer

_Amended by ADR 0034 (teaching blocks with claims first) and ADR 0040: rule 1 below is replaced by
the answer step by step; no block for an element answered well, and no pearls. See also the
amendment of 2026-12-18 at the end._

In round S0035 the learner waited two minutes for the short questions' feedback and could not
tell whether a rubric lay under the grading. Writing every briefing after the answers arrive is
slow, and the learner never saw the marks the grading rested on. Decided with the learner on
2026-11-26 (#49), built in #78 together with #77.

**Written ahead**, by the author when the round is prepared, and checked by the checker: the
feedback's finished text, not an outline, in the kits' **prepared blocks** (rule 8): per rubric
element of a focused question and of the case a full briefing for *missed*, a shorter one for
*partial*, two or three lines for *hit*; the model answer; each MCQ's distractors and its two
versions (wrong or unsure, right and sure); the decisive point and the tempting wrong turn; the
differential and pearls; the deeper evidence for an item with an evidence depth beyond the first.

**Written live**, by the examiner once the answers are in: the marks; the opening in the
learner's own words; verdicts, calibration, transfer and the coding; credit for a defensible
answer outside the key and corrections to the key; the glossary line and the reading and
listening picks.

## Rules

1. **The rubric is shown every time.** Each focused question and the case opens with its rubric
   as a short list: the element, the mark, and the learner's words that earned it.
2. **Marks before text.** The examiner marks every element, each tied to a quote, in the grading
   form before any prepared text is used. `cme.py draft` refuses while a mark is blank, and only
   then puts together the blocks the marks call for. The examiner may rewrite or drop any block.
3. **The log says what was adapted**: `save` compares the draft with the feedback as sent and
   records in the session document which blocks were used as prepared, changed or left out.
   Nothing of this appears in the feedback or the ledger.
4. **Tailoring always wins over speed.** About 30 seconds to feedback is the target for a typical
   answer; an answer outside the key gets the time it needs.
5. **Preparation may take longer** (about double the author's time, and more of the allowance);
   it happens after the close or overnight, never while the learner waits.

## Considered options

- **All live (as before)**: honest but slow, and the most variable in quality from round to round.
- **All prepared, pasted by mark**: fast, but grading would drift towards the text on hand, and
  answers outside the key would be taught as misses. Rejected: the examiner's independence from
  the author (SKILL.md, "Roles") is the point of having two roles.
- **Prepared blocks chosen by marks made first, every block open to change (chosen)**: the marks
  are made against the evidence and the answer alone; the text follows them.

## Consequences

- The examiner reads one brief, `feedback_guide.md` (#77): verifying, marking, the draft, the
  feedback's structure, the rules that bind it (formerly rules 5.3, 10 and 11, now pointers),
  the coding (formerly `analysis_framework.md` §1), the reflection prompt and disputes. It no
  longer reads the rulebook before grading, and it reads the draft instead of the kits.
- The checker checks the claims the blocks state: each verification-list line names its blocks,
  and the evidence file's `Blocks:` line lets the draft flag a block whose claim is not
  confirmed.
- A round prepared before this has no blocks: the draft marks what is missing and the examiner
  writes it, as before. A kit not finished when the answers arrive (a round written during the
  session) is handled the same way.
- Measured: the wait from answers to feedback (the round's clock), the learner's rating in
  testing mode, and the simulation's quality score as a breakage check; the share of blocks
  changed or left out is in each session document.
- Bytes the examiner is told to read before grading: before, 83,025 (`standards.md` 28,168,
  `feedback_guide.md` 30,759, `analysis_framework.md` §1 11,131, `store.md` §4 6,925,
  `session_log.md` §3 1,484, the grading form's guide 4,558); after, about 63,500 (the brief
  50,180, the form's guide about 4,900, `store.md` §4 and `session_log.md` §3 as before). The
  examiner then reads the draft instead of the kits.

## Amendment (2026-12-18, #553, #667)

Rules 2 and 4 change. A finished block is sent as it stands unless a check line flags it, the
key was corrected, or the feedback's length (`feedback_live.md` §5) needs it cut; where the
answer already showed what it says, it is dropped whole. What the answer calls for goes into the live parts, which the draft
cuts to one per item around the blocks (the verdict, and credit or a corrected key only where
needed). Teaching blocks (claims first) are still written from. The target is the release
criterion: first words within about 30 seconds of the answers, the whole within two minutes;
tailoring goes into the live parts rather than into rewriting blocks. #553's diagnosis found no
block rewritten because it misfit the answer, and `prepared_feedback` now counts the teaching
blocks apart, so the finished blocks used as prepared can be read.

## Amendment (2026-12-31, #936, #938)

Rule 1 grows by a statement. A mark was made against the key and the evidence that supports it, and
no step asked what speaks against an action or whether it would have changed anything for this
patient (#936 describes a round where marks were lost for a test that nothing called for).

- An element marked partial or missed says whether it asks for an action or for reasoning, and an
  action whether leaving it out would have changed something or nothing for this patient, and what, or
  why nothing. The draft refuses while that is missing, as for a mark or a cause. "Nothing" **sets the
  element aside**: it costs nothing, and the draft opens with the list of what not to advise. The choice
  is closed, so that no wording decides it; where the words beside it say the opposite, the draft asks again.
- When the form is written, the engine puts beside each element the claims of the learner's bank that
  limit what it asks for (ADR 0045), inside the call that files the answers. They are **no verdict**:
  about one demand in four gets no fitting claim, and well supported ones get claims too, many
  beside the point. A claim only obliges the statement, also of an element called reasoning; none means nothing.
- It works on the rubric's text, so a round prepared before this is protected as well, and on no part
  still sealed. Without a bank the form says so and the marking goes on.
- Rejected: to let the engine take an element out of the count on a claim's word (a supported action
  that was missed would cost nothing), and a step of its own for the search (the learner waits).
- The added text is held to 12,000 characters a round. The save only warns: the round is graded, and
  a form begun before this has no statement. Counts, and what was set aside with why, are in the
  session document alone (`demands`).
- What the save passes on without a reader is held to the same: a card that tells the learner to do what was
  set aside is held back and named. It has to be on that thing (the subject of its fact key, or the blank);
  one that only mentions it, one on how its result is read and one nearer to an action that counted go out,
  and one as near to an action that was missed goes out with a warning. Where a card is held, a gap that would
  have gone to the cards is kept, so that the learner never ends with neither. An
  Under the hood note that the examiner changed is left out of the page's list, since the page would show the
  prepared text. Blocks, steps, reading notes and gaps are only pointed out: they are
  found by name, and another use of the same thing may be right.

## Amendment (2027-01-01, #936, #939)

Of a round written claims first the author says in the rubric what supports each action for this patient and
what goes wrong without it (rule 9, `standards_rubric_claims.md`); what lacks either is optional. Rule 1
takes from that what was written:

- Of an action the form opens with what it asks for and, after `author:`, with what goes wrong when it is left
  out, for the examiner to keep or to change. Of any other line he is asked when he marks it down: filled in as
  reasoning by a rule on words, one action in six would have cost a mark with no word on what it had changed. The
  claims are not shown there. **Whether leaving it out would have
  changed something for this patient is never filled in**, whatever the bank holds: that would make the statement
  a thing to pass over in every new round, and about one demand in four that a claim limits is found by no
  search, so that nothing found says nothing.
- An **optional** element is marked hit or `not done`. Not done, it is no miss and has no line among the steps;
  done, it has one. Either way it stands on the list of what not to advise, a block that names it gets a check
  line, and a card that tells the learner to do it is held back, as for what was set aside. It counts in no
  score, and the draft says so where the main decision was missed.
- A rubric written before this has none of it and is read as before, line by line: the form of an action
  (`do [qc1]: …`) is one that no older rubric holds.
- An action whose support does not stand at the checks is made optional by the engine, without a second
  pass, and is said to have support that could not be confirmed, not to have none. A claim that the bank holds in
  force and whose page was only out of reach stands. An item's main decision is never made optional: its support
  is held as the key's own claims are.
