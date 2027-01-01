# Rule 9. The rubric with `claims_first`: one demand a line, with its support

<!--if apart-->Part of rule 9 (`standards.md`), read only when the plan has `claims_first`.<!--end-->

An action may cost the learner a mark only when a source supports it **for this patient** and something goes
wrong without it. So each line of a rubric asks for one thing, and is one of three kinds:

```
<!-- rubric: Q4 -->
- do [qc1]: the decision: give oral vitamin K || the INR stays above 9 for days, and he may bleed :: Give oral vitamin K
- do [qc1, qc4]: hold warfarin || it keeps the INR up :: Hold warfarin
- the decisive reason: INR above 9 with only minor bleeding :: Judge by the INR and the bleeding together
- do [optional]: repeat the INR the same evening :: Repeat the INR the same evening
<!-- /rubric -->
```

1. **An action** (a test, a treatment, a referral, a place of care, a follow-up, or keeping from one):
   `do [its support]: <the action> || <what goes wrong without it> :: <step>`. Two actions are two lines,
   each with its own support, so that missing one never costs the mark for the other.
2. **Support** is a claim that says the action should be taken in such a patient and situation. A claim
   that lists a test among several does not support that test alone; nor does one on its accuracy or on
   other patients; nor is it support that no claim speaks against it.
3. **Optional**, `do [optional]: <the action> :: <step>`: an action without support, or without harm when
   left out, and any you doubt. It can earn credit, never costs a mark and is advised in no block or card.
   (`[optional, unconfirmed]` is the engine's: its support fell.)
4. **Reasoning** is any other line: a diagnosis, a ranking, what a result in the stem means. It rests on the
   case and needs no source. A line that asks for a test or a drug is an action.
5. **The main decision** opens with `the decision:`, one in a focused question, at least one in the case. In a
   question on management, testing, disposition or prevention it is an action. It is never optional: without
   support the item is not written; take another decision point. An `either` line (`author_claims.md` §3) is
   its own support, and may be the main decision.

The learner reads the step alone; the examiner's form opens with what you say goes wrong.
