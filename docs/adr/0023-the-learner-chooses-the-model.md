# The learner chooses the round's model; each preset sets its checker and its lowest model

Status: accepted (2026-12-02, version 8.1.0). Supersedes the author's and checker's model in
ADR 0015. **The helpers' models are superseded by ADR 0035** (2026-12-14): every helper runs on
Opus with both presets, and both are meant for Claude Opus 5.5 or above. The learner still
chooses the examiner's model.

Until 8.1.0, SKILL.md asked for the author on "the most capable model the session offers" with
Full usage and the checker on "a mid-tier model". A learner who started a conversation in one
model could have rounds written on another without knowing it: the owner ran rounds on Claude
Fable 5.2 because of it, without having chosen to.

- **The round runs on the conversation's model.** The examiner is the conversation, and the
  author runs on the same model (`model: examiner`). `USAGE_WORK`'s `author` is `examiner` for
  both presets.
- **The checker has a set model per preset**: Opus with Full, Sonnet with Economy
  (`usage.checker`, printed on each checker helper). A session that cannot start that model runs
  the checker on the examiner's own. Measured 2026-12-02 (project doc
  `checker-model-test-2026-12-02.md`): 5 kits, 30 planted errors (19 subtle), 25 correct
  controls, one run per model per kit. No model verified a planted error. Opus 5.5 and Fable 5.2
  caught 29 each; Sonnet 5.5 caught 22, skipped the card checks in 2 of 5 kits and lost more
  controls as "not reached". Sonnet is safe but less complete, so it suits Economy; Fable adds
  nothing over Opus for this job and is slower.
- **Each preset has a lowest model, tier and version** (`usage.min_model`: Full `Claude Opus 5.5`,
  Economy `Claude Sonnet 5.5`, the versions tested). When the conversation's model is a lower tier
  (Haiku < Sonnet < Opus < Mythos-class) or the same tier at a lower version, the examiner asks
  before the first message whether to go on or start again in a stronger model. Nothing is
  filed or saved before the answer; at or above it the model is never mentioned. The
  comparison is the examiner's judgement, not the engine's: model names change faster than
  releases. A per-learner "my model" setting was built and dropped the same day: the usage
  preset already says what the learner wants.

- The checker is named by tier (`opus`, `sonnet`): the helper tool starts the newest model of a
  tier and cannot pin a version. `min_model` is raised in a release when a newer version is tested.

Consequences: Full's author cost now follows the learner's own model choice. The measurements in
`docs/usage-measurement.md` were taken with the author on the most capable model; they describe
8.0.0.
