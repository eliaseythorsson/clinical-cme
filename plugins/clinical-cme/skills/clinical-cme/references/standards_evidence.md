# Rule 16. Topic cards: the author writes from the card, the checker confirms its rows

Kept in its own file so that the checker reads it without the rest of the rulebook
(`standards.md`). It applies only when the learner keeps a library of their own
(`evidence_library.md`) and the work folder holds its topic cards: then `topic_cards.json`,
beside the plan, holds for each item's sub-topic its **topic cards**. A card is, for one decision
point and one guideline tag it cites, a few recommendation rows of that guideline, each with its
id (`row`), page, number, strength and level, and, where the library's build wrote them, `context`
(the sub-heading of the table it stands under: the population or setting the row is for),
`expanded` (its wording with the abbreviations written out) and `unexplained` (abbreviations left
as they are), `disputed` (two readings of the row, or two copies of it in the guideline, `twin`, disagreed,
by kind, with the other's wording in `second_text`: written from only after its page is read, `checker_rules.md` §2), and a `status`: `confirmed` (read against its page, in
this file of the guideline), `agreed` (an agreed reading: the rule and a model read it alike when
the library was built, and no one has read it against its page), `unconfirmed` or `stale` (not
read against this file, or confirmed or agreed for an older edition). The rows were matched to the point **by its words** when
the library was built, so that a round need not search; a card marked `chosen_by: model` holds
only the rows a model then read as governing the point, each with the model's one-line
`paraphrase` (a reading to orient by, not the guideline's words and not evidence: rule 1 still
holds, and the row is cited and checked by its `text`).

1. **A card is a starting point, never an answer.** A row matched by words may share the point's
   words without governing it: the other population ("tolerated" against "not tolerated"), the
   other setting (primary against secondary prophylaxis), a neighbouring condition, the
   population its `context` names when the item's patient is another, a footnote or
   an abbreviation list read as a row. In the first sample of the owner's library half the rows
   did not govern their point, and a third of the cards held no row that did. A row **governs**
   a decision only when its own text answers that decision for the patient the item describes.
2. **The author writes from a row that governs.** The key, the model answer and the prepared
   blocks that state the recommendation follow that row: its recommendation as it gives it
   (its strength and level only as `feedback_guide.md` §3 allows), paraphrased (at most a
   short phrase quoted: the library is the learner's own). A card with no row that governs the decision asked is passed over, and the
   item is written from what the author knows, as without a card. The card never chooses the
   item: topic, sub-topic and decision point still come from the plan. Read a row by its
   `expanded` wording where it has one; an abbreviation under `unexplained` is not guessed: the
   row is passed over unless the rest of it answers the decision without it.
3. **The author cites the row.** The verification list line of the claim a row supports ends,
   after its block ids, with the ids of the rows written from: `[Q1 missed, Q4.2 missed] rows:
   <row id>; <row id>`. Only rows read as governing that claim, never a card's other rows. Every
   claim the feedback rests on stays on the list, cited or not: a citation tells the checker
   where to look first, it does not replace the check.
<!--if checker-->4. **The checker settles a cited claim by key, and judges the row itself.** It asks for the cited
   rows by their ids (`evidence_rows.md` §1) and decides on its own whether each says what the
   claim says: the author's citation is no evidence that a row governs. A `confirmed` or
   `agreed` row that says what the claim says settles it alone (`Settled by:` names which). An `unconfirmed` or `stale` row is first read
   against the passage of its page: when the passage says the same (recommendation, strength,
   level), the claim is settled from the row and the row is confirmed; when it does not, nothing
   is confirmed and the claim goes on by the other routes. Where the passage has the wording
   but not the strength and level (a table read as text), those two are looked up on the web
   alone, and the row is confirmed only when they were seen there (`evidence_rows.md` §1). A
   row marked `wording: paraphrase` (a
   tester's export) has no page to read: it is checked against the guideline by the web routes
   first, as `evidence_library.md` says. A cited row that does not govern the
   claim, is not found, or belongs to another guideline than the claim cites settles nothing:
   the claim's **Note** says so in one line (`row <id> does not govern the claim`), and the claim
   is checked as if it cited no row. A key the checked source contradicts is a key contradicted,
   as always. The row is read against its page by `text` (the page's wording); `expanded` and
   `context` are the build's reading, a help and not evidence: when the passage shows an
   abbreviation means something else, or the row stands under another sub-heading, the passage
   is right, the row is not confirmed, and the claim's Note says `row <id>: abbreviation <X>
   written out wrongly` or `row <id>: context wrong`.<!--end-->
5. **The card's text stays in the work folder.** `topic_cards.json` is never published, attached
   or copied into a sealed file, a kit, a card or the log: they hold a paraphrase, the source and
   the row's id only.
