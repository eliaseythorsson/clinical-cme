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
