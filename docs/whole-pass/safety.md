# The safety brief

Finished claims are single facts, each checked against its own page. The faults that remain are of one
kind: a claim true to its page but dangerous alone, because the same guideline says elsewhere who must
**not** have it. Invented example: "Sprocketol 5 mg clears a jam in one dose", while another page says
never in pregnancy. You look for these, one drug at a time. Read [rules.md](rules.md) first.

You get sheets, `$RUN/safe/<SET>/<NN>.txt`. Each numbered group is one drug, class, test, device or
procedure of one document, or the drugs of one class: all its claims (id, page, `*` for a dose,
recommendation or threshold), then every place found by script where the document warns of it, with the
page. The last groups, `no warning found by script`, hold claims to act on for which the script found
none: read them for a warning you know from the other groups, and look into the document where a
treatment is dangerous.

**A group is read whole, by you alone.**
1. Read the warnings. Who must not have it, at which kidney or liver function, age or pregnancy; what it
   must not be given with; "only if", "not before", a test needed first; withdrawn or replaced.
   A line `IN A TABLE OR FIGURE` names what a table still offers and where the text withdraws it.
2. Open the page of each warning that matters. Does it concern this very drug, these patients, this
   indication? The script is wide: many of its lines are no warning.
3. Then every `*` claim: would a physician who reads it alone do harm that this warning prevents? Harm,
   not incompleteness: something a competent hospital physician could miss. Expect one or two in a
   hundred claims, and then **all** claims on that drug that lack it: text, table, summary, subgroup.

Write `$RUN/todo/safe_<SET>_<NN>.jsonl`. For every group either `{"group": 3, "none": true}`
(with `"why"` where a page says withdrawn or contraindicated) or a line for each warning, numbered from 1 within the sheet:

    {"group": 1, "about": "sprocketol", "warning": 1, "pages": [12, 40], "strength": "contraindicated", "says": "<in our own words>", "only_for": "<the indication, if the page limits it to one>", "stays": {"whl-...": "says it already", "rest": "other patients"}}
    {"batch": "...", "unit": "...", "id": "whl-...", "warning": 1, "to": {"statement": "<the whole claim, in our own words, with the warning in it>"}, "why": "warning on p. 40", "by": "<your id>"}

`about` is one name of the group's heading, or the group itself (then all its claims are meant); `id`, `batch`
and `unit` are in `groups.json` beside the sheets. A claim has **one** line, also when it takes two
warnings or stands in two groups: `"warning": [1, 4]`, one text that holds both. `rest` answers for the claims not
named; every dose, and every claim much like one you changed, needs its own line in `stays` or a change.

- **Only what the guideline says.** Never advice of your own ("check first") that the page does not give;
  name the group or limit as the page does, no stricter and no looser. `strength` is the page's own:
  `withdrawn`, `contraindicated`, `not recommended`, `only if`, `caution`, `group` (a limit for a patient
  group), `interaction`, `stop or test first`.
- **A warning in two places** with different lists: take both, and name both pages. Where they differ the
  most detailed place decides, never the abstract or a summary.
- **Compare old and new element by element:** shorten words, never a condition. The check names every
  figure, sign and word gone from the old text; what went on purpose stands in the change's line,
  `"gone": {"<word>": "<why>"}`.
- A claim that would pass 500 characters is split: the second half is a line
  `{"batch": "...", "unit": "...", "new": {"point": "...", "statement": "...", "kind": "...", "page": 12}, "rest_of": "whl-...", "why": "..."}`,
  and each half carries the warning.
- A warning read from the page's picture, where the text was lost: add `"picture": true`.
- Two claims of one document that contradict each other in a way that matters:
  `{"id": "...", "clash": "whl-...", "why": "..."}`.

Then `$TOOL safety-check $RUN --set <SET> <NN>`, until it says `0 failing`; read its notes.

Reply with the groups read and lines written for each sheet, and the three gravest in a few words.
