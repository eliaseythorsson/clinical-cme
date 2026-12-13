# Claims first: an author states nothing it has not read

Until now an author wrote a round from what it knew, and a checker verified afterwards the three to six claims per part that the author chose to list (ADR 0028 put the evidence indexes before the web in that check). Cards, the one output where every fact was checked, were contradicted often (7 of 26 in one preparation of 2026-12-13), and the feedback's unlisted figures were never checked at all.

A prototype on three decision points (2026-12-13; branch `prototype/claims-pipeline`) had the author fetch its sources first and write **claims**, then write the item only from them. Of 46 claims read again by a separate checker, none was contradicted and four were overstated. The faults moved into the prose: 24 sentences said more than the claims they cited. It was not cheaper: about 194k helper tokens per focused question.

## Decision

- **An author states no fact it has not read on a fetched page or found in the claims bank.** A fact with no claim is left out or said without figures, and is logged as a claim still to be found.
- **Three checks at preparation replace the questions checker and the case checker**: each new claim against its own page; the item against its claims (no web); a solver that sees only the stem and reviews it (another defensible answer, a give-away, a key too narrow). A claim already corroborated in the bank is not read again.
- **A key may rest on review articles** where no guideline or trial exists, when two independent sources agree and a physician has signed, and the feedback says it is expert opinion.
- **Behind one setting, off by default**, until the owner's own rounds bear it out. If feedback written this way proves too thin to teach, the decision is reopened.

## Considered

- Keeping memory-first authoring and widening the verification list: every figure would still be checked after the fact, at the checker's cost per round, with nothing kept.
- A check of numbers alone (every figure in the feedback must be in a cited claim): tried in the prototype; it flagged 23 sentences, none a real fault, and missed all 24 that were.

## Not shown

That it saves anything. The saving would come from a second item written from claims already in the bank; that is measured before the setting becomes the default.
