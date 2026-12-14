# Rule 8. What a kit contains

A rule of the rulebook (`standards.md`), kept in its own file because the checkers read it too.

A kit holds the feedback's text that does not depend on the answers, written as **finished text
for the learner** when the round is prepared, and checked with it (ADR 0009). It is sealed with
the items and reaches the learner only through the examiner, once the answers are in: the
examiner marks the answers first, then `cme.py draft` takes the blocks the marks call for, and
the examiner adapts them (`grading.md` §2). Each part sits under a Markdown heading that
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
| Focused question | `reveal`; `model` (the best answer, two to four sentences); `decisive` (the decisive point and the tempting wrong turn); and for **every element** of its rubric, `n missed`, `n partial` and `n hit` |
| Case | `reveal`; `model` (the final diagnosis and the model answer in one paragraph); `differential` (the table of how the differential separates, complete, with the incidental findings and why they are noise); `pearls` (one to three pearls or pitfalls); and for every element of its rubric, `n missed`, `n partial` and `n hit` |
| Any item the plan gives a `depth` | `deeper` (below) |

With `claims_first` in the plan (issue #452), no finished text is written for every mark: every
element of a rubric gets one **teaching block**, `n teach`, and an MCQ one `teach` block in place
of `hit` and `missed`. A teaching block holds the facts the feedback on that element rests on (the
rule, why, the decisive figure or threshold, the source line), at most 90 words, each sentence
ending with its claim ids, in plain sentences, not polished for the learner. Once the answer is
marked, the examiner writes the feedback on the mark from it (`feedback_guide.md`: the full
briefing for a miss, what was lacking for a partial, two lines for a hit), adding no figure, dose
or source the block, the key or the answer does not hold. Rules 1 and 2 below then apply to the
examiner's text; rule 3 (checked) applies to the teaching block. The `reveal`, `model`,
`distractors`, `decisive`, `differential` and `pearls` blocks are written as before.

How they are written:

1. **For the learner, finished**: written to `feedback_guide.md`, as the feedback would say it
   — its structure (§2), the evidence briefing (§3), the scaling (§4), the
   rules of §6 (no glossary line: that is the examiner's, per message), pitched by the
   profile's paragraphs (§1), in the plan's units. Never an outline, never a note to the
   examiner, no `(verify)` marks, nothing about the learner's answer, which is not known yet:
   the examiner opens with the learner's words (`feedback_guide.md` §7).
2. **By the mark**: `missed`, the full briefing on that element (§3: the rule, why, the
   evidence, the source line; 120–300 words, about 120 with `feedback_depth: standard`);
   `partial`, what a part-answer usually lacks and the rule that completes it (60–120 words;
   none with `claims_first`, above);
   `hit`, two or three lines confirming why it is right, with the source. A missed testing
   element of the case is written for the test not ordered (`feedback_guide.md` §6.2).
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
| `## Briefing` | the element blocks, `case.1 missed` … , three per element of the rubric block |
| `## Pearls` | `case pearls` |
| `## Reading` | the reading pointers for the round (notes, below) |

**Deeper** (`<id> deeper`, in the question's section of `kit_questions.md`; under `## Deeper` in
`kit_case.md`): only for an item that has `depth` in the plan, which means the learner has
answered the topic well before and, if they do again, the feedback goes behind the
recommendation (`evidence_depth.md`). Finished text at the plan's `depth.level`, starting
with one line of the depth before it: 2 `studies`, the one or two studies the recommendation
rests on (name, year, population, comparison, primary result in absolute figures, the class and
level the guideline gives); 3 `design`, the design features that decide how far the result can
be trusted and for whom; 4 `frontier`, where the evidence stops or is disputed and how the panel
got from evidence to recommendation. Each study and figure is **put on the verification list**
as its own line, so the checker confirms it. An item without `depth` in the plan gets no such
block; one that is missed never uses it.

**Reading pointers** (`## Reading`; in `kit_questions.md` when the round has no case): notes,
not a block. Up to two for the round, in the form of `feedback_guide.md` §2 E (the exact
section, why it fits, a reading time) with the document's link and the key id of the topic it
serves, each marked `(verify)` until the checker has confirmed that the section exists.

**Under the hood** (`## Under the hood`, in `kit_case.md`, or in `kit_questions.md` when the
round has no case; only when the plan has `under_the_hood` true, or its basis question is
skipped, `standards.md` rule 14): **one note per round** on the
underlying knowledge behind a decision the round tested — how a test is measured, how a dose
was derived, how a breakpoint is set, how an analyser classifies cells — for the item whose
mechanism most changes what the learner does. It is the block `<id> hood`, where `<id>` is that
item's key id (`<!-- block: Q2 hood -->`, `<!-- block: case hood -->`), and it is written like
every block (points 1 and 3 above), with these limits:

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

The note is sealed with the kit; the final feedback gives it last, before the reflection prompt
(`feedback_guide.md` §2 E3), and the learner's page lists it under "Reading, listening & figures".

**Listening** (`## Listening`, the last section of both kits; left out only when the plan
has `listening` false): the keywords by which the round's podcast episodes, up to three, are
found once it is graded. What the section holds and the form of a topic line:
`standards_listening.md`.

**Figures** (`## Figures`, in both kits; left out only when the plan has `figures.on` false):
links to real figures of the visual findings the feedback teaches, so the learner sees what
they read about (ADR 0016). **Links only**: never an image in an item (an ECG, a rash or a
radiograph is still described in words, rule 1.1 holds), never one copied into the feedback.

1. **What qualifies**: a visual finding (an ECG, a skin or other clinical sign, a radiograph,
   CT or MRI, a smear or a fundus) that is a **rubric element** of a focused question or the
   case, or the **decisive datum** of a short question. A finding the text conveys well enough
   (a laboratory value, a creatinine kinase, a blood pressure) never qualifies.
2. **The cap** is the plan's `figures.prepared`: up to 3 findings in a round with Full usage, 1
   in all with Economy, shared with the cards' `visual:` lines (rule 13, a finding first). More than qualify → the findings the teaching turns on most.
3. **Two hands.** The **author** writes one line per finding, headed with the rubric element's
   id (`Q4.2`, `case.3`, numbered as the blocks are) or the short question's key id and
   `decisive` (`Q1 decisive`), then `must show:` and what the image must show for the finding to
   be seen. Or, when no finding qualifies, the one line `none: <why>`. The author searches for
   nothing (rule 1.3). The **checker** finds and verifies the figure (`evidence_check.md` §7)
   and writes it under the finding line, three fields separated by ` | `: the page's http(s)
   link, the source (`(sign-in)` at its end when the page needs one) and `look:` with one line on
   what to look at; or `- none found`.

```
## Figures
case.2 | must show: a CT slice with ground glass ringed by consolidation
- https://radiopaedia.org/articles/<page> | Radiopaedia | look: the reversed halo: ground glass inside a complete ring of consolidation
Q1 decisive | must show: an ECG with the pattern in the stem
- none found
```

The lint checks the form and the cap and only **warns**: a Figures section out of form never
stops a round prepared ahead (`standards_lint.md`).
