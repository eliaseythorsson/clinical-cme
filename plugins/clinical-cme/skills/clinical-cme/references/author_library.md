# Author: writing from the learner's library

<!--if apart-->Part of the author's brief (`author.md` §1, step 5), kept in its own file: read only when
`cards.jsonl` is in the output folder, with `standards_evidence.md` (rule 16).<!--end-->

## 1. The topic cards

**The topic cards**, when the learner keeps a library of their own: if `cards.jsonl` is in
the output folder, run `python3 <this file's folder>/../scripts/cme.py topic-cards --work
<output folder> --plan <plan>` (description "Prepare the round"; it prints counts only) and
read `topic_cards.json` there: per item, the cards of its sub-topic, each a decision point
with a few rows of the guideline it cites (a row's `expanded` is its wording with
abbreviations written out, its `context` the population or setting of its table: rule 16). An item you place yourself (`new_in_domain`): once
you have chosen its sub-topic, run the command again with `--subtopic <its id>` and read that
sub-topic's cards under `subtopics`. The rows were matched by words and many do not govern
their point: write from a row only as rule 16 says, cite it on the list line by its id, and
never copy its text (no `cards.jsonl`: skip this step).

## 2. A card's fact from the library

**A card's fact from the library** (issue #390), when `cards.jsonl` is in the output folder:
before you write the cards, look their facts up there, all in one call (description "Prepare
the round"; it prints the rows to you only), with `python3 <this file's folder>/../scripts/cme.py
evidence-match --work <output folder> --find 'c1=<two to five words the guideline would use>'
--tag 'c1=<the card's guideline tag>' --find 'c2=…'` (it reads the library in the folder; it is
not a search). Use only the rows and passages it returns; ignore its `misses`, `library` and
`then` (bringing the library itself in is the checker's job, never yours). Give a card the
figures as the row gives them (number, unit, maximum, setting), in your own words (rule 16),
never from memory where they differ. A fact it does not hold, write only when you are sure it
is current guidance in the learner's region; when unsure, leave the card out. A card the
checker drops costs its time and gives the learner nothing.
