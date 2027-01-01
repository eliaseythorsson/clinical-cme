# Rule 8. What a kit contains

<!--if apart-->A rule of the rulebook (`standards.md`), kept in its own file because the checkers read it too.<!--end-->

A kit holds the feedback's text that does not depend on the answers, written as **finished text
for the learner** when the round is prepared, and checked with it (ADR 0009).<!--if apart|!claims--> It is sealed with
the items and reaches the learner only through the examiner, once the answers are in: the
examiner marks the answers first, then `cme.py draft` takes the blocks the marks call for, and
the examiner adapts them (`grading.md` §2).<!--end--> Each part sits under a Markdown heading that
starts with the name given here; the lint looks for the headings and the blocks.

**Prepared blocks.** Each piece of finished text is one block, between
`<!-- block: <id> <kind> -->` and `<!-- /block -->`, where `<id>` is the key id, with `.n` for the
n-th element of its rubric block (rule 9), counted from 1 down the block, across both stages of
the case:

```
<!-- block: Q4.2 missed -->
You gave vitamin K but not the reason it is enough here: …
<!-- /block -->
```

| Item | Blocks |
|---|---|
| MCQ | `reveal`; `model` (why the correct option is right: the decisive datum in the stem); `distractors` (one line each: wrong here because …, right when …); `missed` (the full briefing); `hit` (the two or three lines for a correct, sure answer: why correct, one pearl, the source line) |
| Focused question | `reveal`; `model` (the answer, one or two sentences: the decision, no plan); `decisive` (the decisive point and the tempting wrong turn); and for **every element** of its rubric, `n missed` and `n partial` |
| Case | `reveal`; `model` (the final diagnosis and disposition, one or two sentences); `differential` (the table of how the differential separates: features and tests, no rule, with the incidental findings and why they are noise); and for every element of its rubric, `n missed` and `n partial` |
| Any item the plan gives a `depth` | `deeper` (below) |

With `claims_first` in the plan, teaching blocks (`n teach`, `teach`) take the place of the
blocks by the mark: `standards_kits_claims.md`.

**One home per point** (`feedback_guide.md` §2): the rubric's steps (rule 9) are the model
answer, an element answered well has no block, and a block states no rule another block of its
item states.

How they are written:

1. **For the learner, finished**: written to `feedback_guide.md`, as the feedback would say it
   — its structure (§2), the evidence briefing (§3), the scaling (§4), the
   rules of §6 (no glossary line: that is the examiner's, per message), pitched by the
   profile's paragraphs (§1), in the plan's units. Never an outline, never a note to the
   examiner, no `(verify)` marks, nothing about the learner's answer, which is not known yet:
   the examiner opens with the learner's words (`feedback_guide.md` §7).
<!--if !claims-->2. **By the mark**: `missed`, the full briefing on that element (§3: the rule, why, the
   evidence, the source line; 120–300 words, about 120 with `feedback_depth: standard`);
   `partial`, what a part-answer usually lacks and the rule that completes it (60–120 words;
   none with `claims_first`);
   an MCQ's `hit`, two or three lines confirming why it is right, with the source. A missed
   testing element of the case is written for the test not ordered (`feedback_guide.md` §6.2).<!--end-->
3. **Checked**: every figure, recommendation and source a block states is on the verification
   list, the line ending with the ids of the blocks that state it (`… [Q4.2 missed, Q4 model]`),
   so the checker can name the blocks a correction touches. The examiner sees those flags in the
   draft.
4. **Within the item**: blocks sit in their item's section (`## Q1` in `kit_questions.md`; the
   case's sections below), and a block names no other item and nothing of the case. The one
   exception is the Under the hood note (below), which sits in the kit of the round's last part.

`kit_questions.md`: one section per question, headed with its key id (`## Q1`, `## Q2`, …),
holding that question's blocks.

`kit_case.md`:

| Heading | Holds |
|---|---|
| `## Reveal` | the block `case reveal`: the reveal line, and the drill if there is one |
| `## Model answer` | `case model` |
| `## Differential` | `case differential` |
| `## Briefing` | the element blocks, `case.1 missed` … , two per element of the rubric block |
| `## Reading` | the reading pointers for the round (notes, below) |

<!--if depth-->**Deeper** (`<id> deeper`): only for an item that has `depth` in the plan. Where the block sits
and what it holds: `evidence_depth.md`, which the author reads then.<!--end-->

**Reading pointers** (`## Reading`; in `kit_questions.md` when the round has no case): notes,
not a block. Up to two for the round, in the form of `feedback_guide.md` §2 E (the exact
section, why it fits, a reading time) with the document's link and the key id of the topic it
serves, each marked `(verify)` until the checker has confirmed that the section exists.

<!--if apart-->**Under the hood** (`## Under the hood`, only when the plan asks for the note; the block
`<id> hood`): `standards_kits_hood.md`.

**Listening** (`## Listening`, the last section of both kits; left out only when the plan
has `listening` false): the keywords by which the round's podcast episodes are found once
it is graded. What the section holds and the form of a topic line:
`standards_listening.md`.

**Figures** (`## Figures`, in both kits unless the plan has `figures.on` false):
`standards_kits_figures.md`.<!--end-->
