# Rule 8, Listening: the kits' `## Listening` section

<!--if apart-->Part of rule 8 of the rulebook (`standards.md`), kept in its own file because the examiner
reads it too.<!--end-->

**Listening** (`## Listening`, the last section of both kits; left out only when the plan
has `listening` false): the keywords by which the round's episodes are found once it is graded
(`listening.md`). The author writes the heading, one `Sources` line copied from the plan's
`podcast_sources`, and one line per topic of that kit, headed with its key id (`Q1`, `Q2`, …;
`case` in `kit_case.md`), with three fields separated by ` | `:

- `points:` the point the item tests and its likely failure points (the tempting wrong turn,
  the rubric elements a learner may miss);
- `names:` the one entity an episode has to be about: the disease, organism, drug or trial the
  topic turns on, as short as an episode's title would name it (`sickle cell`), with its
  synonyms, older names and usual abbreviation;
- `broad:` the broader field's keywords, for when no episode is on the topic itself: the
  parent condition (neutropenia, for neutropenic fever), the organism's order or group
  (Mucorales, for mucormycosis), the drug's class, the syndrome the topic belongs to.

```
## Listening
Sources | trusted: Example Show, Another Show | avoid: none
Q1 | points: when to anticoagulate new AF after surgery; tempting: starting at once | names: postoperative atrial fibrillation; atrial fibrillation; AF | broad: anticoagulation; perioperative medicine; arrhythmia
Q2 | points: … | names: mucormycosis; zygomycosis | broad: Mucorales; invasive fungal infection; mould infection
```

1. Keywords are plain words (parentheses, hyphens and digits are fine), separated by `;`, with
   no link or markup. Two to five in each field. British or American spelling, either: the
   match folds them.
2. A keyword is matched at the start of a word, so a plural or a longer form counts
   (`tubercul` is not needed for tuberculosis and tuberculous: write `tuberculosis`); a keyword
   of up to four letters is matched as a whole word (`TB`, `SAB`).
3. `names:` is one entity: an episode holding any of its words is about the topic (for myositis
   on a checkpoint inhibitor: the inhibitor, not `myositis`); `broad:` is the next field out,
   not a word every episode holds ("infection", "treatment").
4. The author searches for nothing (rule 1.3): naming the keywords is not searching. No
   episode is named in a kit; the examiner chooses them after grading, by the points missed.
5. An episode may be of any length. A show on the `avoid` list is never given.
