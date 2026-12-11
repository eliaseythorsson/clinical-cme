# Agreed readings are not confirmed rows; the checker chooses the step

Two things settle a claim at the first step of the check ladder (ADR 0028, #273):

- a row a checker has read against its page (`confirmed.jsonl`, #267)
- a row whose rule reading and model reading agree on the grade when the library is built (the model's wording is taken where the two differ) (`source: rule+ai`, #268, #344)

Both were called `confirmed`, but they are different kinds of trust. One is a checker's reading of the page. The other is two machine readings agreeing, which no one has checked against the page. Only the first could go stale.

## Decision (#366)

- **Two terms.** An **agreed reading** is the build's agreement. A **confirmed row** is the checker's reading against the page. The build's flag stops being called `confirmed` in code.
- **Both settle a claim at the first step**, and both go stale when the claim cites a newer edition. (An agreed reading also lapses when its document is replaced, because its id holds the document's hash.)
- **`Settled by:` records which of the two it was**, and `finish-prepare` and the simulation report count them apart. If agreed readings settle a large share of claims, moving them down the ladder is a one-line change.
- **The engine orders the steps and counts them; the checker chooses the step.** Whether a row governs a claim and says what the claim says is a judgement (rule 16). A function that "walks the ladder" and returns the step would take that judgement over. The architecture review of 2026-12-11 considered such a module and set it aside for this reason; later reviews need not raise it again.
