# Case formats

`case_design.md` §5, in its own file: read with it when you write the case.

## 5. Case formats

The setting `case_format` chooses the format (`unfolding`, `discriminate`, or `alternate`);
`plan` applies it (`case_format` in `plan.json`) and drops to `discriminate` for very short
sessions.

### Discriminate (one step)
Give the presentation and the standard workup only. Ask:

0. A one-sentence summary of the problem, as you would open a case presentation (problem
   representation).
1. Your differential diagnosis, ranked, with the main argument for and against each of
   the top three.
2. The next two to four investigations you would order to separate them, and for each,
   the result that would move you toward or away from each leading diagnosis.
3. What you would do while awaiting results (immediate management, monitoring,
   disposition).

Grade the quality of the reasoning and the discriminating strategy. The feedback reveals
the final diagnosis and shows the actual results of the decisive tests.

### Unfolding (two steps)
**Stage 1** is the Discriminate prompt above. After the learner answers Stage 1, present
**Stage 2** without any grading or comment yet. So that Stage 2 can go out at once, the sealed
case holds a **results bank**, written with the case: the result of every investigation a
competent clinician might reasonably order here (typically ten to fifteen: the decisive ones,
the tempting low-yield ones and the specialised ones), each as it would be reported, plus the
clinical course and the Stage 2 questions. The bank sits between `<!-- bank -->` and
`<!-- /bank -->` and holds no diagnosis or key: it is all the assistant running the round reads
before the final answers. Stage 2 is assembled from it once the learner has answered Stage 1:

- Give the results of every test the learner ordered, written realistically (normal,
  non-specific and abnormal results alike). A test that is not in the bank gets a realistic
  result consistent with the case, written on the spot.
- If they did not order the decisive test, add it as "Results also available (ordered by
  the admitting team / consultant)", together with one or two other reasonable tests,
  so that the decisive one is not singled out.
- Advance the clinical course if useful (response to initial treatment, a new finding).
- Ask for the final diagnosis, the specific management plan (drugs, doses where they
  matter, targets, monitoring) and disposition or follow-up.

Do not let Stage 2 grade or hint at Stage 1. Keep both stages in the final feedback. After
sending Stage 2, write its text exactly as sent to `stage2.md` in the work folder: the log
copies it from there, and the sealed case stays closed.

### Answer format prompt
Close the presentation with a short instruction such as:

> Answer each part in your own words; brief notes are fine. For each answer you may add
> how sure you are (sure / unsure / guess) and anything specific you are unsure about.
> The feedback will concentrate on those points.

Confidence and stated uncertainty are optional, but when given they drive both the
depth of feedback and the spacing of the topic.
