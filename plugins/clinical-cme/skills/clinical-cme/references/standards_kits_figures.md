# Rule 8. The kits' Figures section

<!--if apart-->Part of rule 8 (`standards_kits.md`); a checker reads it only with `evidence_figures.md`.<!--end-->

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
   nothing (rule 1.3). The **checker** finds and verifies the figure (`evidence_figures.md`)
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
