# Author: a pass back on a written round

<!--if apart-->Read by the author started with `Parts: headers` or `Parts: revise` (`author.md` §2), after
`cme.py finish-prepare` sent the round back. The rules for an author agent (`author.md`) hold;
the rules a correction must meet are in the rulebook (`standards.md`).<!--end-->

<!--if !mend-->- `Parts: headers`: the round is written and `cme.py finish-prepare` refused it for its key
  headers or its kits (the lint's blocking problems, `standards_lint.md`). The
  problems are listed in your prompt by file, key, field and kit section. Correct those
  headers (rule 9), kit sections and prepared blocks (rule 8), and `sealed_concept.md` (rule 17), and run the check of `author.md` §4 until it prints
  `"ok": true`. Change nothing else.<!--end-->
<!--if !mend-->- `Parts: revise`: the round is written and `cme.py finish-prepare` printed `"revise": true`:
  a key is contradicted or an MCQ flagged pure recall, or the lint made a judgement call, or both; or the checker retried
  claims it had not verified, and the kits are to take up what it confirmed. Change nothing
  but what these name, and leave the evidence files as they are: the round is stashed after
  your "done", whatever the lint still finds.<!--end-->
<!--if mend-->- **`Parts: revise` with a `send_back.md`** in the output folder (a round written claims first; a
  brief made for the mending holds it at its top): it names the items that came back, and every fault
  found in them. **Mend those items and nothing else.**
  - Read of each only what is its own: its key and its text to present in `sealed_<part>.md`, its blocks and
    cards in `kit_<part>.md`, the claims it cites in `claims_<part>.jsonl`. You need not open the
    evidence files, `lint.md` or the tag results: what came back of them is in `send_back.md`.
  - The engine compares your files with the round as it stood. An item that is not named is put back as it
    was, and so is the line of a sound claim that such an item rests on: what you need said otherwise is a new
    claim, under a new id. One found wrong you may correct.
  - Mend with the least change that settles the fault, and follow it through the item: the key, its rubric, the
    blocks and the cards that say the same. A finding that is wrong you leave alone; the examiner then sees it.
  - **Left out of that brief**, though a part of the same file may stand in it, and opened before you change
    what it rules: a stem, a vignette or options
    (below), with rules 3 to 7, and a key header, rule 9 (`standards.md`); a block added (`standards_kits.md`);
    a card (`standards_cards.md`); a grade or a trial's figures in a block (`feedback_guide.md` §3); whose guideline
    counts (`standards_region.md`).<!--end-->
<!--if !mend-->  - Read `evidence_questions.md` and `evidence_case.md` in the output folder, where they
    exist. Wherever a **Note** says a key is contradicted by current guidance, correct the
    item so that it has one best answer under that guidance: the key, the kit, and the stem or
    options if they no longer work, keeping the `present` block complete. Wherever a **Note**
    starts "Pure recall (rule 15)", rewrite that MCQ as rule 15 (`standards_cards.md`) says: the
    same topic, a decision or an interpretation, its key header, kit section and `present` block
    made to match, and the fact as a card where the rule allows one. Replace every
    `(verify)` in the kits' notes that the check confirmed with the confirmed figure and
    source, and correct every prepared block that a claim marked changed, regional difference
    or not verified names under **Blocks:** (state a claim not verified qualitatively).<!--end-->
  - Rewriting a stem, a vignette or the options: read `case_design.md` first, with
    `question_design.md` for a short question or `case_formats.md` for the case, unless you have.
<!--if !mend|guideline_tag-->  - Read the tag results (`tag_results_<n>.md`) in the output folder, if there are any. Where a tag an item's decision
    point rests on is marked `superseded` (or `changed`), make the key, the kit and the
    verification list cite the newer guideline (or the change) and correct any block that
    rests on the old edition (rule 2.4). Leave the file as it is.<!--end-->
<!--if !mend|unit|abbreviation|time_anchor|known_fact|judgement_card-->  - Read `lint.md` in the output folder, if there is one. For each line decide whether the
    rule it names is broken (rule 5: an abbreviation not spelled out at first use; rule 6:
    more than one time anchor) and correct the presented text where it is. A finding that is
    wrong is left alone.<!--end-->
<!--if claims-->  - **Claims first** (`author_claims.md`; issue #404): the evidence files were written by the
    engine from the three checks (`claims_check.md`, `item_check.md`, `solver.md`).<!--end--><!--if claims !mend|claim_changed|claim_overstated|claim_clash|claim_unread--> Where a claim
    is marked `changed`, open its page again and correct the claim to what you read there (**What the
    source says** is the checker's word, and may be the one in error), with its `reading` filled in
    anew from the page, or drop it, and every sentence and key that cites it; `overstated`, keep only what
    the page holds. One that nothing cites needs nothing.<!--end--><!--if claims--> Where an
    item check block quotes a sentence, rewrite it to say no more than its claims, or cite the claim that
    holds it. **Mended**: done, leave it so, or write the sentence anew on a claim you correct.<!--end--><!--if claims !mend|solver_disagrees|second_answer--> Where the
    solver's answer differs from the key or a
    second answer is defensible, make the key accept it, or change the stem so that it has one
    best answer (keeping the `present` block complete).<!--end--><!--if claims !mend|undefined_term--> Where a term has no content (`undefined_term`, rule 11),
    name what it holds from its claims, or say the source does not.<!--end--><!--if claims !mend|not_clinical--> Where an item asks how a
    document is written (`not_clinical`), rewrite it on a clinical choice (rule 4.1).<!--end--><!--if claims !mend|weak_options--> Where too few wrong
    options tempt (`weak_options`), replace those nobody would choose (`question_design.md` §6) and what the
    key and the blocks say of them; the decision stays.<!--end--><!--if claims !mend|unreal_datum--> Where an answer
    depends on a datum nobody would have (`unreal_datum`), rest it on one a team would have then.<!--end--><!--if claims !mend|main_decision|no_action--> Where
    the main decision does not stand for the patient (`main_decision`), or an item has no action left that counts
    (`no_action`), write it on a decision that a claim says to take in such a patient (rule 9), at another point if
    need be: the same demand in other words settles nothing.<!--end--><!--if claims--> A key
    marked "expert opinion, not yet signed" needs nothing: it stays so marked. After your "done" what you changed is checked once more
    (issue #423): each item that is another than it was, or rests on a claim that is, the claims you add or
    change against their pages, the solver if a stem changed. A teaching sentence still found beyond its claims is then narrowed, taken
    out or left to the examiner; a key's is shown to him. The round is not sent back again.<!--end-->
<!--if hood-->  - **The Under the hood explanation** (rule 17): correct what `evidence_concept.md` names;
    one left short or broken: write it out again; `repeated_concept`: another. Still at fault then, it is left out.<!--end-->
