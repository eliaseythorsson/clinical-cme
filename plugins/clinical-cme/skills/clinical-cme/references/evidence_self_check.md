# Evidence check by the examiner

When the assistant running a round checks the evidence itself: no checker ran (no helper agents, or
`helpers` false), or a card was requested with no checker. The steps, the routes and the forms are
`evidence_check.md`'s (§0, §1.1, §3, §4, §8), read with this file.

Same steps, the indexes first (`evidence_check.md` §0), and the same routes (`evidence_check.md`
§3), run only **after that part's answers are in** (a search names the topic, and the learner can
see your searches): one batch of searches, one batch of fetches, then grade. With `usage.evidence`
`keys`, `evidence_check.md` §1.1's scope and caps hold for you too. Fetch with the reader, never
`WebFetch` (SKILL.md's tools table). Cite from what you fetched.
Record the claims in the part's evidence file (create it) in a short form, so that the round's log
shows which step of the ladder settled each (`evidence_check.md` §4): per claim its heading,
**Status:**, **Settled by:** and **Source:** in one line (**Tried:** when not verified), then the
two end lines. The **cards** (`evidence_check.md` §8) go in the same file: no card is released
without a verdict line, so check the graded items' cards in the same batches and write their
verdicts, in `evidence_check.md` §8's form, into its `## Cards` section before `save`. Where a file
exists but lacks a card's verdict (the checker ran before the kit was written), add the missing
lines to its `## Cards` section the same way. This is for a part that has **no evidence file**.
Where a file exists, its list is not run again: search only for what the answers raise
(`grading.md` §1).

A card on a dose, a threshold or another figure needs a second helper's reading as well: without
helpers it is kept back, and no answer is marked down for such a figure alone.

Figures follow the same rule: the examiner searches for a figure only once the part's answers are
in, by the routes and the verification of `evidence_figures.md` (`feedback_live.md` §2, Figures).
