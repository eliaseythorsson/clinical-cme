# Figures are links to verified pages, never images in items

When the feedback teaches a visual finding (an ECG pattern, a rash, a sign on a radiograph or CT),
the learner reads about something they never see. Decided with the learner on 2026-11-28 (issue
#95, a grilling session): the feedback gives a **link to a real figure** of the finding.

- **What qualifies.** A visual finding that is a rubric element of a focused question or the
  case, or the decisive datum of a short question. A finding the text conveys adequately (a
  laboratory value, a creatinine kinase) never does.
- **Links only.** Each figure is a link, its source and one line on what to look at. Nothing is
  downloaded, copied or embedded: the feedback writes no `![…](…)`, and the page makes a link only
  of an http(s) address and fetches no picture (the page's security rules of 5.7.1). Licence and
  identifiability are therefore not checked: the learner is sent to the publisher's own page.
- **Never inside an item.** Showing the ECG or the radiograph in the item instead of describing
  it was considered and **rejected**: it would change the blinding (an image carries more than
  the author chose to show, and searching for one names the topic), the item format and the
  no-cueing rule (an image beside a short question can cue the case). Items keep describing
  findings in words (rule 1.1). This is not to be implemented.
- **Who finds them.** The author, who may not search (rule 1.3), names each finding in the kits'
  `## Figures` section with what the image must show. The checker searches out of the learner's
  sight and verifies a link, in the same pass as the listening candidates (`evidence_check.md`
  §7). The examiner may search after the answers for a visual gap the learner's answer exposed
  that the author did not foresee.
- **The verification rule.** A figure is kept only if its page was reached and the page's text or
  the figure's caption states the finding; for a page behind a sign-in, its public title,
  abstract or caption must. Freely viewable pages first (open-access case reports, Radiopaedia,
  the LITFL ECG library, DermNet, Wikimedia Commons, NLM Open-i); a sign-in page (NEJM Images in
  Clinical Medicine) only when no free figure is found or the free one is poor, marked
  "(sign-in)". Nothing verified → "none found"; never a guessed link.
- **Caps by usage (ADR 0015).** Full: up to 3 prepared findings per round, and figures the
  examiner finds after the answers come on top. Economy: 1 figure per round in all, and a gap
  the answer exposed outranks a prepared one (`save` keeps a `search` figure before a `kit` one).
  The figures of visual cards (#206) share the Economy cap (#232, the owner's decision in #192):
  one figure per round, card and feedback together; a finding the feedback teaches comes before
  a card when preparing, and at `save` the feedback's figure before a card's (a gap card's first).
  Full leaves card figures uncapped.
  Economy keeps figures on: one search and one fetch buy the cheapest teaching there is for a
  visual finding. `config.figures` (default on) is decided by no preset, but it is among the
  settings `set_by_learner` records, so the learner's own choice wins over any preset.
- **Never a block.** The lint of the Figures section warns and never stops a round prepared
  ahead; a finding without its figure in form sends the checker back once, like the listening
  candidates, and what is still found is a warning. A missing figure costs the learner a link;
  a round not prepared costs them the round.
- **Recorded like reading and listening.** The examiner lists the figures given in `round.json`
  as `figures`; `save` writes them into the session document (never the ledger), and the page
  lists them under "Reading, listening & figures" with a viewed toggle kept in the browser.

## Radiopaedia and LITFL: linked, never read (2026-12-24)

The shell reader (ADR 0038) refuses both sites: they are not on the gate's list, whose condition 2
keeps out wikis and blog platforms. So a checker that could no longer read them gave no figure from
them, and an ECG or imaging finding often ended as "none found". The owner trusts both, and decided
on 2026-12-24 that they be used if they are usable and help.

**Decision.** One narrow exception to the verification rule above, for `radiopaedia.org` and
`litfl.com` only: a figure link there is kept without its page being read when a web search listed
that address and the title the search gives names the finding. No tool fetches either site. They come
after the pages a checker can read, and before a page behind a sign-in. They show a finding; they are
never the source of an answer, a dose, a threshold or a claim's tier.

**The gate's list is unchanged.** Nothing is fetched, so condition 2 needs no exception, and a learner
has no website to allow. `tests/test_figures.py` pins both.

**What their terms say** (read 2026-12-24 through a web tool, some of it stored copies; in our words):

- Radiopaedia (terms of 20 August 2022; content CC BY-NC-SA 3.0): the site is not offered as a data
  set for machine learning or for bulk download by a script, and it may block automated access that it
  has not authorised. It agrees in advance to links that open the site full-screen, outside a frame,
  and suggest no endorsement; it can withdraw that. The learner's page opens a figure link in a new
  tab, so it is such a link.
- LITFL (about page and disclaimer; CC BY-NC-SA 4.0): no clause on automated access, on AI or on links
  to it was found.
- Neither site's `robots.txt` was read: the web tool and the shell were both refused.

**What was measured** (2026-12-24; ten made-up findings, five ECG and five imaging; one search each
for open pages, and one limited to the two sites for eight of them):

| | Findings with a link |
|---|---|
| Open articles whose text, read by the shell reader, states the finding | 8 of 10 (the other two articles were not reached: Europe PMC answered with an error) |
| Radiopaedia or LITFL, by the title in a search | 10 of 10 |

So the gain is the findings the first route misses, and a teaching page in place of one patient's case
report. What the figure on a linked page looks like was not checked.

**Considered.** Adding the hosts to the gate's list: refused, as reading them adds nothing a title does
not already say, Radiopaedia reserves the right to block it, and each learner would have to allow two
more websites.
