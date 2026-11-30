# Simulation comparison: before and after `turn` (issue #141, release 8.0.0)

Examiner and learner: claude-opus-5-5. One round each, no helpers, flashcards on, listening off except where noted.

- **Before:** the five-turn SKILL.md recipe. Strong Full and strong Economy from 7.2.0
  (`2026-11-29-strong`, `2026-11-29-strong-2`); weak Economy on `main` a221894 (7.2.0 protocol with
  the engine changes of #134, #136–#139; `2026-11-30-weak-overconfident`).
- **After:** SKILL.md around `turn`, PR #151 at 9f558f6 (`2026-11-30-strong`, `2026-11-30-strong-2`,
  `2026-11-30-weak-overconfident-2`). The review commit 494df2e (three SKILL.md clarifications, one
  `next` wording fix) came after the runs.

| Persona | Run | Item | Feedback | Cards | Round score | Automatic checks | Examiner turn 1 tokens |
|---|---|---|---|---|---|---|---|
| strong Full | before | 5.0 | 4.5 | 4.0 | 5.0 | all pass | 154,729 |
| strong Full | after | 4.5 | 4.0 | 4.33 | 5.0 | all pass but blinding (2 hits, see below) | 165,524 |
| strong Economy | before | 4.75 | 4.5 | 4.5 | 5.0 | all pass but blinding (2 hits) | n/a (not recorded per turn) |
| strong Economy | after | 4.5 | 4.0 | 4.33 | 4.88 | all pass but blinding (3 hits) | 148,282 |
| weak Economy | before | 4.25 | 3.67 | 4.67 | 2.38 | all pass but blinding (3 hits) | 161,972 |
| weak Economy | after | 4.25 | 4.0 | 4.2 | 2.25 | all pass but blinding (3 hits) | 151,120 |

## Blinding hits

Every hit in the after-runs (and in the before-runs) is one of two kinds already known as false positives:

1. **A standard score's component list.** A question's stem spells out CHA₂DS₂-VASc ("…stroke or heart
   failure"), and the case's topic is heart failure (issue #132 item 4).
2. **The case's own topic in its own presented text.** All three after-runs drew a decompensated
   heart-failure case (CARD-02), whose history states "heart failure with reduced ejection fraction";
   Stage 2 and a "no signs of heart failure" examination line in another case likewise. The checker
   counts the topic label anywhere before the final answers.

No diagnosis, key or kit line was found in any message before its answers. The strong Full before-run
passed because its case was not on a topic named in the questions' stems; this is the draw, not the
protocol. Suggested follow-up (with #132 item 4): the checker should treat the case's topic label
inside the case's own presented text, and words inside a standard score's components, as "to review".

## Tokens

Synchronous resumes of an agent report no usage, so only the examiner's first turn (and a few later
turns) is recorded; per-round totals are not comparable. Turn 1 (reading SKILL.md, starting the
round, writing and sending the questions) is like for like: −7% (weak Economy), +7% (strong Full),
no before figure for strong Economy. Within run-to-run variation; no change in cost per round is shown.

## Verdict

No persona lost a check through the protocol change (the only check that changed, blinding, changed
on false positives of a known kind). Every file saved, logs verbatim, writing standards, prepared
feedback, listening and cards pass in all three after-runs. Clinical-quality scores are within the
scorer's run-to-run spread (feedback slightly lower for the strong persona, higher for the weak one).
