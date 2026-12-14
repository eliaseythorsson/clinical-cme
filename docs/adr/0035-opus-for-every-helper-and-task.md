# Opus for every helper and every task; nothing below it

Status: accepted (2026-12-14, unreleased; issue #468). Supersedes the helpers' models in
ADR 0023 (Economy's author on the conversation's model, its checker on Sonnet, its floor Claude
Sonnet 5.5) and rule 6 of `docs/tasks/README.md` (Haiku for mechanical steps, Sonnet for reading
and writing).

## Decision

- **Every helper runs on Opus**, with Full and with Economy: the author, the checker (the round
  checker, the evidence checker, the tag checker), and every helper a task starts.
- **Both presets are meant for Claude Opus 5.5 or above.** The examiner still runs on the model
  the learner starts the conversation in (ADR 0023); below Opus the learner is warned first.
- **Every scheduled or on-demand task runs on Opus**, the session and its helpers.
- Economy keeps its savings that are not a model: a smaller mix, fewer cards, only the claims the
  keys rest on checked, no evidence depth or guideline sweeps of its own.
- The plugin's agent files set `model: opus` (used when a brief names none) and `omitClaudeMd:
  true` (a helper's brief carries all it needs; the learner's or a repo's CLAUDE.md is not loaded
  into every helper).

**Do not reopen this to save usage.** Lower usage comes from reading less (reference size, the
agent types' tool lists, ADR 0034's one checker), never from a lower model.

## Why: the benchmark of 2026-12-14

The owner's bar: use the cheapest model that reaches 99% of the next one up. It was tested on the
cheapest check first, on the grounds that a model that fails there will not pass a harder one.

- **Role:** the solver (`solver.md`), started as in a round (`clinical-cme:cme-checker`, the
  brief unchanged), only the model changed.
- **Items:** 38 MCQs from the owner's past rounds with their keys, plus 11 copies with a planted
  fault (wrong key, a second defensible answer, a give-away; one more plant was dropped because
  Opus's reading of it was defensible), in five files of ten. Three repeats per model, 45 runs.
  The items stayed in a private working folder; only counts are recorded here.

| | Haiku | Sonnet | Opus |
|---|---|---|---|
| Correct answers | 107/114 (93.9%) | 109/114 (95.6%) | 114/114 |
| Wrong key caught | 9/9 | 9/9 | 9/9 |
| Second defensible answer caught | 12/12 | 10/12 | 12/12 |
| Give-away caught | 11/12 | 12/12 | 12/12 |
| "Other answers" listed on clean items | 104/114 | 106/114 | 46/114 |
| Mean tokens per run | about 33k | about 23k | about 24k |

Haiku reached 98.2% of Sonnet and Sonnet 95.6% of Opus. Neither cheaper model reached the bar
on the easiest role. Their misses were the same items in all three repeats, so they reflect gaps
in what the model knows, not chance. Haiku also used more tokens per run than Opus, and listed
"other answers" on nearly every item, which makes more work for the item check. The 2026-12-02
checker test (ADR 0023: Sonnet caught 22 of 30 planted errors, Opus 29) points the same way.

## Consequences

- An Economy round costs more than before (its author and checker on Opus); its other savings
  stay. A learner on a smaller plan who needs less usage gets it from Economy's smaller rounds.
- A conversation started in Sonnet with Economy is now warned about, as with Full.
- The engine's `USAGE_WORK` names Opus for both presets; a test fails on any lower model there.

## Considered

- **Sonnet for some helpers** (Economy's checker; the weekly readers and audit reader): below the
  bar in this test and in ADR 0023's.
- **Haiku for mechanical steps:** the engine does the mechanical work; a helper that reads or
  judges is not mechanical, and Haiku was the furthest below the bar.
- **A cap on helper turns (`maxTurns`):** not set. No measurement says how many turns an author
  or checker needs on a long round, and a helper stopped partway leaves a round half-prepared.
