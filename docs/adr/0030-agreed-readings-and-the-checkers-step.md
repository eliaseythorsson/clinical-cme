# Agreed readings are not confirmed rows; the checker chooses the step

Two things settle a claim at the first step of the check ladder (ADR 0028, #273):

- a row a checker has read against its page (`confirmed.jsonl`, #267)
- a row whose rule reading and model reading agree on the grade when the library is built (the model's wording is taken where the two differ) (`source: rule+ai`, #268, #344); since 2026-12-24 an ESC row must agree on its figures too, as a graded one always had to

Both were called `confirmed`, but they are different kinds of trust. One is a checker's reading of the page. The other is two machine readings agreeing, which no one has checked against the page. Only the first could go stale.

## Decision (#366)

- **Two terms.** An **agreed reading** is the build's agreement. A **confirmed row** is the checker's reading against the page. The build's flag stops being called `confirmed` in code.
- **Both settle a claim at the first step**, and both go stale when the claim cites a newer edition. (An agreed reading also lapses when its document is replaced, because its id holds the document's hash.)
- **`Settled by:` records which of the two it was**, and `finish-prepare` and the simulation report count them apart. If agreed readings settle a large share of claims, moving them down the ladder is a one-line change.
- **In the library's format (#370)** the agreed reading's mark is its `source`, `rule+ai`; the build no longer writes `confirmed` 1 on it. A row with that source reads as agreed whatever its `confirmed` says, so a library built before (which wrote 1) reads the same without a rebuild. The `confirmed` field stays, for the two readings of a row against its page that are made at the build and cannot be lines of `confirmed.jsonl`: a disputed row settled on its page (`_settled.jsonl`, #358), and a tester's export of a row the owner confirmed (#275), whose tester has no `confirmed.jsonl` of the owner's. Whether a row is trusted, and why, is decided in one function, `row_trust` in `cme_engine/evidence.py`: `confirmed`, `agreed`, `unconfirmed` or `stale`. The source is read first, so a row that is both, a tester's export of a `rule+ai` row the owner confirmed (or a `rule+ai` twin settled on its page), reads as agreed, not confirmed; it still settles a claim at the first step.
- **The engine orders the steps and counts them; the checker chooses the step.** Whether a row governs a claim and says what the claim says is a judgement (rule 16). A function that "walks the ladder" and returns the step would take that judgement over. The architecture review of 2026-12-11 considered such a module and set it aside for this reason; later reviews need not raise it again.
