# If the learner disputes a grade, sets a score or stops a topic

Read when the learner disputes a grade or a teaching point, sets a score or closes a gap, says
"stop bringing it back", or when `answer` prints `positions` for an item.

## Disputes

Re-check the point, in this order, stopping once it is settled (#719):

1. **The record** of the claim the point rests on, in the part's evidence file: its source, its
   date and how firm it is (signed, corroborated, checked, expert opinion not yet signed, not
   verified).
2. **`cme.py evidence-match`** for the disputed point: the open index and the learner's library, no
   web; with claims first on, `claims-search` too (`claims_search.md`): when the learner says that a
   test, treatment or step was not needed, with `--demand`.
3. **The web** (the primary source, read as SKILL.md's tools row says), whenever the learner cites a source or says guidance has
   changed; the claim is not signed or corroborated, is not verified, or its source may have a
   newer edition; steps 1 and 2 are empty or disagree; or the learner argues from something the
   claim does not address. Such a learner is never answered from the record alone.

The reply always names what was re-read (the guideline or paper and its date, in clinical
language: rule 11). If the learner is right, or the evidence supports both positions, say so
plainly, correct the model answer and adjust the score before recording. If the original
grading stands, explain why with the specific source. Never defend a grade by repeating it:
re-reading the record and showing it is not that.

A page you read in step 3 is a live finding (`live_findings.md`, with claims first on).

The whole debate goes into the log verbatim (Discussion section), and every dispute settled
goes into `grade_changes` in the reflection JSON, one entry each, whatever the outcome (with
the new score in `items` when it changed, with its `item`):
`{"item": "Q2", "topic": "CARD-03", "from": 2, "to": 4, "outcome": "learner_right", "fault": "claim"}`.
Use `both_defensible` or `upheld` as appropriate; an upheld grade is recorded too, with `from`
equal to `to`. Where the point rests on a claim with an id in the evidence file (the bank's, or this
round's own, as `qc2`), add `"claim": "<that id>"`.

**What was at fault** (`fault`): `learner_right` and `both_defensible` say it, or the close stops. Read
the claim alone, for the patients it speaks of. Is it still true, and does its source say it?

- **No: `"claim"`.** The fact is wrong, outdated, or says more than its source. The close lists it
  as disputed (its id in the bank and the outcome only). In a bank of the learner's own it is contested from
  then on: no round uses it before it has read it again, and the close holds back this round's cards on it
  (`cards_lost`).
- **Yes, but the round asked for more than it supports in this patient: `"demand"`.** As when a guideline
  lists a test in the work-up of a suspected disease, and the learner lost marks for leaving it out where the
  diagnosis was plain. The claim stands as it was. Add `"demand"`, the action in a few clinical words that
  name the test, drug or step ("repeat troponin before discharge"; never the learner's words), and
  `"limited_by"`, what your reply rested on: the id of the claim that limits the action (a list for several; the
  record's, or one that `claims-search` gave), or the address of the page, as in `live_findings.json`. The
  bank then keeps a **link**: every later round that meets the one claim, or the action, gets the other
  first. This round's cards on the claim are held back until one is written anew. A warning at the close
  that no link is kept: put right what it names and run close again.
- **Neither: `"neither"`.** The answer was read or marked wrongly, or the question was unclear.

**In a later conversation** the evidence file is gone: the
session file's `claims_held` gives each claim's id, the items it is behind (`items`) and its id in the bank
(`claim`); where an item has several, `claims-search` shows what each says. The close warns when a dispute
with the claim at fault reaches no bank. A challenge to a teaching point rather than a mark ("correct it in the record")
is a dispute as well: the item's score as `from` and `to`, the outcome saying who was right,
and the corrected point in the Discussion. If the dispute changes the coding, code the final
position.

A dispute that arrives without the reflection: settle it in that reply, end it by asking for
the reflection, and close only when the reflection (or "skip") arrives; never close on the
dispute message as if it were the reflection. The review reports dispute outcomes, and what was at fault, honestly; a learner who is often
right is telling you something about the grading.

## 1. A score the learner sets, a gap the learner closes

"Record it as 4" or "close that gap" is not a dispute (and "I know this, stop bringing it
back" is one step that does both and more: §2): the learner is not arguing the
evidence, they are deciding what their record says. It is their record, so do it, without
arguing and without changing your grading. Never write it as a dispute outcome (your
grading did not change), and never edit the ledger by hand.

- **Before the close**, in the reflection JSON (`reflection_form.md` §3):
  `"learner_scores": [{"item": "Q2", "type": "mcq", "topic": "CARD-03", "score": 4, "note": "the learner's words"}]`
  and `"learner_closed_gaps": [{"gap": "G0007", "note": "…"}]` (a gap by its id, or
  `{"topic": "CARD-03"}` for one this round opened).
- **After the close** (also in a later conversation, after reading the store with the
  session's document and `open`): `python3 cme.py override --work <work> --scores '[…]'
  --close-gaps '[…]'` with the same entries (`--session <id>` for a round other than the
  last), then publish its `files`.

What the engine does with it: the item keeps both scores, `graded` (yours) and `mastery`
(the learner's, marked `set_by: learner`); the topic is scheduled with the learner's score,
exactly as it would be either side of the close (`reflection_form.md` §3.1), and the round's score follows it; the change is a `grade_changes` entry with outcome
`learner_set`. A gap closed this way moves to `resolved` marked `closed_by: learner` and
gets **no retest**; the topic still comes back when its score says so. The session document
gets a "Set by the learner" section naming both scores and who closed the gap, so the log
does not depend on what you write in part B. A learner-set score does not close the gap on
that point: it stays open unless the learner asks for that too (say so in one line). The
review counts these apart from disputes.

If the learner gives a reason that is about the evidence ("the guideline says otherwise"),
it is a dispute: re-check first, and use this path only if they still want their own score
after your grading stands.

## 2. The learner's stop: "I know this, stop bringing it back"

Said in any words (also "stop this loop", "I disagree with the premise, drop it"), it is one
action with one entry, the same before or after the close: the learner's score for the item
(5 unless they name one), every open gap on that topic closed by the learner, and the topic
scheduled at the longest interval (545 days with Wide), whatever drill-down or gaps would have
said. The learner's judgement decides: do it at once, without arguing, and do not ask them to
choose between a score and a gap. No topic is retired for good: after the interval it comes
back like any other.

- **Before the close**, in the reflection JSON: `"learner_stops": [{"item": "Q2", "type":
  "mcq", "topic": "CARD-03", "score": 5, "position": {"point": "…", "text": "…"}}]` (`score`
  and `position` optional).
- **After the close**: `python3 cme.py override --work <work> --stops '[…]'` with the same
  entries, then publish its `files`.

**The position note.** If the learner says what they disagree with, keep it as `position`:
`point` names the one decision point in a few words, `text` is what they hold, in their own
words, unedited. It is not a note on the whole topic. From then on, every round on the topic
respects it (`standards_positions.md` rule 12): no item turns on that point, and you never mark the
learner down on it. When `answer` prints `positions` for an item, grade with them: an answer
that follows the note is not a miss, gets no gap and no error code on that point, and the
feedback does not reopen it.

- You may say what the evidence says **once**, at the moment the note is set: one line, with
  the source ("Noted. For the record, ESC 2023 recommends X; your position is kept."). Then
  never again on that point.
- Only if the evidence file for a later item says that guidance on that exact point has
  changed since the note's date (and the note has no `reopened`) may you raise it once more,
  in one line with the source; then run `cme.py position --work <work> --reopened <id>`.
- The learner can take a note back at any time ("drop my position on …"): `cme.py position
  --work <work> --drop <id>` (alone, `position` lists the notes in force). Each progress review
  lists the notes to keep or drop (`progress_review.md`); a note not kept at a review lapses
  after about six months.

The session document gets the stop and the note word for word in its "Set by the learner"
section. The review counts stops apart from disputes and from other learner-set scores.
