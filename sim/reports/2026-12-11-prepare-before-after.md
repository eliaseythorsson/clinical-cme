# Preparing ahead, before and after `turn --prepare` (#143), 2026-12-11

What the examiner does after the close, on the old procedure (`prepare` and `finish-prepare`
from the steps in `preparing.md` §2) and on the new one (`turn --prepare` on `next`, PR #327).
The two runs' own reports are next to this file:

| Side | Skill | Report |
|---|---|---|
| before | `cab9d37` (8.11.0, the commit before `c2d89c1`) | `2026-12-11-strong.md` / `.json` |
| after | `309a18c` (`main`, 8.12.0) | `2026-12-11-strong-2.md` / `.json` |

Both reports give the harness commit (`309a18c`) as "commit". The skill version (8.11.0 or
8.12.0) is what tells the two sides apart.

## Set-up

- `simulate.py init --persona strong --prepare-ahead --today 2026-12-11 --config
  '{"helpers": true, "mcqs": 2, "focused": 0, "case": false}'`. The before side added
  `--skill` set to an export of the skill at `cab9d37`.
- **One session played every role in turn**: examiner, learner, author, checker and tag
  checker. It could not start helper agents. Each helper that `next` (or the old step list)
  asked for was "started" by doing its work in sequence, with the same output files. So this
  run measures the **procedure**: commands, helpers asked for, references, slips, and what was
  stashed. It does not measure blinding, model behaviour or tokens. The waiting times in the
  two reports are the time one session took to play the roles, so do not compare them.
- **The content was the same on both sides.** The same plan came out on both sides (items
  diffed equal for the played round and for the prepared one). The same text was used for the
  items, kits, evidence files, feedback and tag results. Any difference therefore comes from
  the procedure.
- The round was small (2 MCQs, no case), so only `sealed_questions.md` has a checker. One
  rolling tag-check list was due (2 tags). No review sweep was due.

## Result

| | Before (`cab9d37`) | After (`309a18c`) |
|---|---|---|
| What the close's `turn --sent` printed | `read: preparing.md §2`, `then: done` | `read: preparing.md §2`, `then: turn --prepare` |
| Engine commands after the close (publish excluded) | 2: `prepare`, `finish-prepare` | 3: `turn --prepare` ×3 (plan, then after the author, then after the checkers) |
| Publishes | 1 | 1 |
| Helpers started | 3: author (Parts `all`), checker (`sealed_questions.md`), tag checker (`tag_checks_1.md`) | 3: the same three |
| Where the briefs came from | The examiner put them together from SKILL.md's prompt block (author, checker). The tag checker's list came from `tag_checks.checkers` in `prepare`'s JSON. | `next.helpers` gave each brief in full, with role, model, `wait` and paths |
| References the examiner read | `preparing.md` §2 (69 lines, 811 words; this session read the whole file, 138 lines), plus SKILL.md's preparation prompts (SKILL.md 250 lines) | `preparing.md` §2 (41 lines, 442 words); SKILL.md 243 lines, with no prompt block |
| Slip: a checker missed | none | none |
| Slip: `--revised` missing | not exercised (clean round, no send-back) | not exercised |
| Slip: `next/lint.md` read by the examiner | no | no |
| Slip: `--no-evidence` used to get past a check | no | no |
| `finish` result | stashed; 3 claims, 0 not verified; tag checks 2 asked, 2 filed (current); 1 card verified; lint clean | the same, field for field |
| Stashed `data/prepared.json` | `gen` 4, `S0002`, `has` = questions, kit_questions, evidence_questions | the same; the decoded payload is byte-identical once the run folder's path is masked |
| `data/guidelines.json` in the store | – | identical to before |
| `data/state.json` in the store | – | the same apart from the round's timings, the random step ids and `skill_version` |
| `next/turn_prepare.json` | – | not written. It is written only on a send-back or a sweep, and neither happened here. |
| The next `start` (a copy of the store, the next day) | `prepared.used: true` | `prepared.used: true` |
| Automatic checks of the played round | all pass | all pass |

**Acceptance (B4): no slip that the old path did not have.** Met. Neither side had a slip, and
both stashed the same prepared round.

## Observations

- **The old path depends on prose to keep going.** On the old path, the close's `turn --sent`
  ends with `then: done`. Preparation then happens only because the examiner reads
  `preparing.md` §2 from `next.read` and does the steps by hand. An examiner that obeys `then:
  done` stops there, so the next round is never prepared. The new path ends with `then: turn
  --prepare` and repeats it until `done`.
- **The old path was ambiguous without helper agents.** Old step 3 says "Without helpers, skip
  this step" while `helpers` is true in the ledger, so a session that cannot start helpers has
  to decide what that means. The new `next.fix` in `prepare_checking` names the choice
  outright: wait for the checkers, or run `turn --prepare --no-evidence` in a session that
  runs no checker.
- **The old path has more places to slip.** The tag checker's list has to be fished out of
  `prepare`'s JSON, and the examiner has to compose the checker briefs. On the new path,
  `next.helpers` carries all three.
- **Cost:** one more engine call on the new path (3 against 2). Each call is short and prints
  counts and file names only.

## Not covered by this run

- The send-back paths are covered by `tests/test_turn_prepare.py` in #327, not here: `revise`,
  `recheck` with `--revised`, a key-header error back to the author, an evidence file back to
  its checker, the review sweep, a case with its checker, and `--deck`.
- A prepare-only session (`turn --prepare --store`, the nightly task) was not simulated. The
  owner's sign-off on one real overnight preparation stays open (#143).
- Blinding with a separate examiner agent, token cost and clinical quality: no helper agent
  or scorer could be started.
- Variation between runs: there was one run per side, so a slip that happens only some of the
  time would not show here.
