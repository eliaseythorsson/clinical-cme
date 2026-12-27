# Figures: a verified link for each visual finding

<!--if apart-->The evidence checker's figures (`evidence_check.md` §7 points here). Read it only when the kit
beside the list file has a `## Figures` section with finding lines; without one, or where it says
`none:` (no finding qualifies), nothing in it applies and visual cards get no figure. The rules of
`evidence_check.md` and `checker_rules.md` apply as for the claims.<!--end-->

Do this after the output file is written. What the section holds, what qualifies and the form of a figure line is rule 8's Figures section (`standards_kits_figures.md`, read with this file);
this is how the figures are found. Figures are **links only**: nothing is downloaded, copied or
embedded, and the items never show an image (ADR 0016).

1. **Read the section.** Each finding line (`case.2 | must show: …`, `Q1 decisive | must show:
   …`) names what the image must show. A finding that already has one figure in form is left
   alone.
2. **Search**, all findings in one parallel batch, for a page whose figure shows exactly that
   finding. Any **freely viewable** page will do; in this order:

   | Source | Use |
   |---|---|
   | Open-access case reports and reviews | PubMed Central: read with `pmc:PMC<digits>` (its address often gives a browser check); that text, legends included, counts as the figure's own page; its link: `https://pmc.ncbi.nlm.nih.gov/articles/PMC<digits>/` |
   | Teaching collections | DermNet (skin). The reader refuses Wikimedia Commons and Open-i: do not try them |
   | Radiopaedia (imaging), LITFL (ECG) | When no page you can read shows it: a link only, by step 3's last rule |
   | A page behind a sign-in | NEJM Images in Clinical Medicine and the like: **only** when no freely viewable figure is found, or the free one is poor (the finding hard to see) |

3. **Verify each from its own page**, all in one parallel batch: fetch the page and keep the
   figure only if the page was reached (as in `checker_rules.md` §2: a browser
   check, a login wall or an error is not reached) **and** its text or the figure's caption states the finding. For a page behind
   a sign-in, its public title, abstract or caption must state it. A caption that names
   another finding, or an image with nothing saying what it is, is not kept. Licence and
   identifiability are not checked: the learner gets a link, not a copy.
   Never build or guess a link.
   **`radiopaedia.org` and `litfl.com`** are never fetched, by any tool. A link there is kept when
   a web search listed it and its title there names the finding; take one without a `?`, as listed.
   It shows a finding: never the source of an answer, a dose, a threshold or a tier.
4. **Write it into the kit's section**, one line under its finding line, changing nothing else
   in the kit: `- <link> | <source> | look: <one line on what to look at>` ("look: the reversed
   halo: ground glass inside a complete ring of consolidation"). A source behind a sign-in ends
   with `(sign-in)`: `NEJM Images in Clinical Medicine (sign-in)`. Nothing verified → `- none
   found` under that finding. An honest "none found" is better than a figure that does not
   show the finding.

**Visual cards.** In the same batches, when the kit has a `## Figures` section: a card in its
`## Cards` section with a `visual:` line (what an image of its fact must show) gets one figure by
steps 2 and 3, in the same order and by the same check. Write it into the card, one line after `visual:`,
changing nothing else: `figure: <link> | <source> | look: <one line on what to look at>`, or
`figure: none found`. The deck shows it on the card's back only, never with the blank. A card
without `visual:` gets no figure; a card you drop (`evidence_check.md` §8) needs none.
**With Economy** (the plan's `figures.round` set) the round has one figure in all (the author's rule 13, "One
figure with Economy"): search for the findings first, then the visual cards in kit order, the questions'
kit before the case's, and stop at the plan's `figures.prepared` in all; a visual card beyond it
gets no figure line and no search.

`cme.py finish-prepare` checks the lines: a finding or a visual card without a figure in form and
without `none found`, or a figure line out of form, sends you back once (the retry pass,
`evidence_check.md`'s rules for a checker agent). After that the round is kept as it is, with a
warning: the Figures section never stops a round.
