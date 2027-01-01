# One checker a round, and teaching blocks in place of feedback for every mark

_Amended by ADR 0051: a sentence of a teaching block beyond its claims is narrowed, taken out or left to
the examiner at the first check, and a fault of its content sends the round back only when it bears on an
answer or a dose. And by ADR 0052: the check after a revision covers only what changed. And by ADR 0053: with the
items, and never before the blind solve, the checker rules on each action that the round asks for._

Claims first (ADR 0031) made a preparation dearer, not cheaper: on the owner's round S0046 (2026-12-14) it cost about 899k helper tokens and 35 minutes against about 667k and 19 minutes on today's path, and the bank gave that round no claim. Measured the same day (issue #452): a helper that does nothing costs about 60k tokens (the app's own start-up: instructions and tool definitions, the same for every helper whatever its brief); six tool calls add about 2.5k; reading the author's rulebook adds about 45k. A claims-first round started a claims checker, a solver and an item checker for each part, the tag checker and, after a revision, the checkers again: about nine helpers, so more than half its cost was start-up. The author wrote finished feedback for every mark of every rubric element, about 70% of its output; in S0046, 4 of 35 prepared blocks were sent as written. And a checked bank claim was drawn to be read again half the time, so a round re-read more claims of the bank than it checked of its own: a lookup in name only.

## Decision

- **One checker for the whole round** (`round_check.md`), with the three briefs kept as they were and read in order: the blind solve of every part first, from the text to present alone, before any other file is opened; then the claims of all parts, their pages in one batch; then the items against their claims; then the round's tag list. The blindness of the solve rests on its order within one agent instead of on a separate agent.
- **Teaching blocks.** With `claims_first`, a kit holds one `teach` block per rubric element (and one per MCQ in place of `hit` and `missed`): at most 90 words of the facts the feedback on that element rests on, each sentence with its claim ids. The examiner writes the feedback on the mark from it and adds no fact it, the key or the answer lacks. The `reveal`, `model`, `distractors`, `decisive`, `differential` and `pearls` blocks stay as finished text. The item check and the cut of a sentence beyond its claims apply to teaching blocks as to any other.
- **A checked bank claim is read again 15% of the time** (was 50%); corroborated, signed and contested are unchanged.
- **Helpers start as the plugin's own agent types**, `cme-author` and `cme-checker`, each with only the tools its job needs: a general-purpose helper's start-up is mostly the session's whole tool list (an agent type with two tools measured about 13k against about 60k). Where the session lacks them, a general-purpose helper is started.
- **With Full, the author runs on Opus**, not on the conversation's model. Full's floor is Opus, so this never costs more; a conversation on Fable no longer makes the author its dearest helper.

## Consequences

- A claims-first preparation starts two helpers (author, checker) instead of about nine; after a revision, one checker again.
- The examiner writes more of each feedback live. Its guard against drift is the teaching block's claims, checked at preparation, and the rule that live text adds no fact; a check of numbers alone was tried in ADR 0031's prototype and did not catch the faults that mattered, so none is added here.
- One agent solving and then reading the keys is a weaker blind than two agents. If the solver's findings drop (fewer second answers or give-aways found than in the three-agent runs), this is reopened.
- Corroboration of bank claims grows more slowly.

## Considered

- Sonnet for the checker: the 2026-12-02 test found it safe (no wrong fact confirmed) but less complete (card checks skipped, more claims not reached); that is a loss of quality for the owner's rounds, so it stays Economy's choice (ADR 0023).
- Keeping finished blocks for a miss only: still the longest text of the three, and changed by the examiner most of the time.
