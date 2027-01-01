# Rule 17. The Under the hood explanation

<!--if apart-->A rule of the rulebook (`standards.md`), in its own file: the author reads it when the plan's
`under_the_hood` is true.<!--end-->

**One a round: how something works** (how a laboratory measures an ion, how a breakpoint is set, how an
imaging sequence makes its contrast), at the depth of a good textbook. The learner reads it in the
Library after the round. Nobody reads it after the checker, the examiner neither, and it never
becomes a card (ADR 0017).

1. **Which concept**: once all the items are written, the one behind them that teaches most about how
   something works, whether or not it changes a decision. It belongs to that item; with a basis question
   in the round, to another item where there is one, and it is another mechanism than the question asks.
   Tied to a question, it holds nothing of the case and cites no claim of the case's.
2. **Where**: `sealed_concept.md`, one block named by that item's key id, `<!-- block: case concept -->` …
   `<!-- /block -->`, and nothing of it in a kit. Its first line: `**Under the hood: <what it explains>**`.
3. **500 to 1,000 words** after that line, at the profile's pitch (rule 4), written to be understood:
   paragraphs that build on each other, not a list, each on one line, with `###` headings where they help
   (no figure or word of rank in them or the title).
   It is read by itself, perhaps weeks later: it spells out its abbreviations (rule 5).
4. **It opens with the item**: a first paragraph of one or two sentences on what it has to do with it. It
   needs no close at the bedside.
5. **Every factual sentence ends with its claims** (`author_claims.md` §3), and each later paragraph cites
   one. New ones go into `claims_concept.jsonl` (`hc1`, `hc2` …), for this file alone. A textbook or a teaching
   article (tier 3) is enough for a mechanism; a dose, a threshold or another figure needs what it needs
   anywhere; a fact with no claim is left out. No link and no source line: its claims' sources are
   listed under it.
