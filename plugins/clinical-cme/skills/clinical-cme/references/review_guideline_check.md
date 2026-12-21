# Progress review: the guideline-change check

`progress_review.md` §1, step 3: every review runs it, the check-in alone included.

1. `stats` lists `teaching_points_unchecked` (this period's key-learning lines not yet
   checked, as `<session>.<n>`).
   Check first the points `stats` lists under `guidelines.teaching_to_recheck`: per guideline
   tag found changed or superseded while rounds were prepared, the rounds held before that
   finding on a sub-topic citing it, with their points (`points` null: a round of an earlier
   period; its session document holds them). Each still gets its own verdict: a newer edition
   is an erratum only where what was taught differs.
2. Verify the ones most likely to have changed (thresholds, drug choices, doses,
   recommendation classes, screening intervals) against current primary sources, read as
   SKILL.md's tools row says: 10–15 a review, more if the learner asks.
3. Classify each point:
   - `current`
   - `changed` (the substance holds but a detail moved)
   - `superseded`
   - `uncertain` (could not verify)
4. Record the results in the review JSON (`teaching_point_checks`). Each `changed` or
   `superseded` point becomes a pending erratum. The next session writes it into the log
   (`session_log.md` §5), so the log is only ever written during sessions.
