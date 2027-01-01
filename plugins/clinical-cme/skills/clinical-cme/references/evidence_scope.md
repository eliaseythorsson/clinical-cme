# Evidence check: the scopes `keys` and `cards`

`evidence_check.md` §1.1: read only when the prompt names `Scope: keys` or `Scope: cards`. Every
§ below is a section of `evidence_check.md`.

## 1. `keys`: the learner chose Economy

Only the claims the keys rest on: for each item, the one fact that makes its key
right (an MCQ's correct option; a focused question's or the case's decisive recommendation,
threshold or dose), never the background, a pearl, a reading pointer or a figure the key does not turn on. At most **four searches and four fetches per list file**, each in one parallel
batch; a claim whose source was not reached gets **one** other route (the first of §3 for its
kind) before it is "not verified". The retry pass works within the same caps. Write the
file exactly as §4 says, counting only the claims you checked. The kits' `## Listening`
keywords need nothing here, as with `full` (§6). Figures stay (§7): the
author names at most one finding for the whole round, and it gets one search and one fetch
on top of the caps. **Cards stay too** (§8): every card is checked with either scope. A card
whose fact a source already fetched for the claims settles needs nothing more; any other gets
one search and one fetch on top of the caps, in the same batches, by the first route of §3 for
its kind, and a card not reached then is dropped with that route on its `tried:` part (the
retry pass takes the next route).

## 2. `cards`: cards alone

**Cards the learner asked for** (`requests.md` §4; Scope `cards`): the list file is
`requested_cards.md` itself, cards only, no claims. Check each card as `evidence_check.md` §8 says and write an output
file holding only the `## Cards` section, one line per card in the file's order; no `Checked:` or
`Keys contradicted:` lines, no listening, no figures. The file exists already (an earlier request)
→ keep its lines and add those of the cards that have none. **`Against them:`** in your brief is a file with the cards
that tell the learner to do something and, in `limits`, what the claims bank holds against it, the nearest first
(data; many are beside the point). Drop such a card (`not shown to be needed: …`) unless a source you reached says
that it should be done in such patients, not only that it exists or is one of several, and no limit is about this
action in them. In doubt, drop it. Without helpers the examiner writes
the same lines (`evidence_self_check.md`). `cme.py request-card` counts them; `save` and `close` release only the
`verified`.

**Cards from past rounds** (Scope `cards`; `backfill.md`): the list file is a kit of cards alone
(`kit_backfill.md`), with the plan beside it (`plan.json`: the learner's `guideline_region`). Do
`evidence_check.md` §8 only, for every card of the list, and write an output file with the `## Cards`
section alone; `cme.py finish-backfill` reads it as `finish-prepare` does (the end of that §8).
