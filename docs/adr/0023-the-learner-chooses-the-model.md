# The learner chooses the model; the skill never picks one

Status: accepted (2026-12-01, version 8.1.0). Supersedes the author's and checker's model in
ADR 0015.

Until 8.1.0, SKILL.md's roles table asked for the author on "the most capable model the session
offers" with Full usage and the checker on "a mid-tier model". A learner who started a
conversation in one model could therefore have rounds written on another, and the learner did
not know it: the owner ran rounds on Claude Fable 5.2 because of it, without having chosen to.
Which model to use (quality against usage, and which models a plan includes) is the learner's
decision, and the app already has a way to make it: the model a conversation is started in.

- **Rounds run on the conversation's model.** The examiner is the conversation; every helper
  (author, checker, tag checker) runs on the same model: `turn` prints `model: examiner` for
  each, and the examiner starts them without a model of their own. `USAGE_WORK`'s `author` is
  `examiner` for both presets. Full and Economy no longer differ in the model.
- **The learner's model is a setting**, `config.model` (a name, null until chosen). Setup writes
  the setup conversation's model unless the learner names another. `start --model M` (and `turn
  --store --model M`) records M only while the setting is null, so learners from before 8.1.0
  get the model of their next round, which is the model they chose by starting it there. It is
  content-neutral: a prepared round stands when it changes.
- **The warning.** `usage.model` reaches the examiner in `next.keep`. When it names a higher
  model than the examiner's own (a higher tier, Haiku < Sonnet < Opus < Mythos-class, or the
  same tier at a higher version), the examiner asks before the first message whether to go on
  or start again in the learner's model. Nothing is filed or saved before the answer. A lower or
  equal setting is never mentioned, and when the examiner cannot tell which is higher it does not
  warn. The comparison is the examiner's judgement, not the engine's: model names change faster
  than releases.

Consequences: usage under Full no longer depends on which models the session offers, and
Economy users no longer get a cheaper checker than their conversation's model, so a round's
checker may cost more for a learner who runs rounds on a large model. The measurements in
`docs/usage-measurement.md` were taken with the author on the most capable model; they describe
8.0.0.
