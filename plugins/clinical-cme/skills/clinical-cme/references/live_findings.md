# Live findings: what you read while grading, for the claims bank

Read this when the save's `next` names it (claims first on; issue #713). What you
read on a page while grading, beyond the evidence file (a stated uncertainty, an unexpected
answer, a dispute re-checked on the web), is often the round's most useful fact for this learner.
It reaches the bank as a candidate that the bank's weekly task reads against its page before
it becomes a claim.

**When: after the save, behind the scenes, before the reflection arrives.** The feedback is out,
so this costs the learner no wait. Nothing read: write nothing. A dispute later in the round
that sent you to the web: add its finding before the close; with the demand at fault, its `limited_by` is
the finding's `url` (`disputes.md`).

**What goes in: only a fact from a page you actually read** (owner, #713). Not one seen only in
a search result's snippet, not one behind a fetch that was refused or failed, not one from your
own knowledge, the evidence file, `evidence-match` or a library's text (never a page here): the feedback may still say it, but it is `"read": false` here (the engine counts
these and sends none). One finding for each fact you read and used; no cap.

Write `findings` (the path `next` gives) as `{"findings": [ … ]}`, one object a fact:

| Field | What |
|---|---|
| `read` | `true` only for a page you opened and read |
| `statement` | the fact in your own words, one fact with its figures and units, at most 500 characters: never the page's wording and never the learner's |
| `url` | the https page it was read on |
| `source` | `{"title", "body", "year"}`: the document's title, who published it, its year (or null) |
| `locator` | where on the page: section, table or paragraph |
| `kind` | `recommendation`, `dose`, `threshold`, `test_accuracy`, `trial_result`, `mechanism` or `epidemiology` |
| `tier` | 1 guideline or product text; 2 trial or systematic review; 3 review or society page |
| `point` | the nearest decision point of the blueprint (`RHEUM-01b#2`), or the sub-topic alone when no point fits (the owner sees those as a blueprint gap) |
| `claim`, `verdict` | only when the fact reads a bank claim this round's evidence file named by id: that id, and `agree` or `disagree` (then `statement` says what you read) |
| `prompted` | a few words on what in the answer prompted it: stays in the work folder, never sent |

A finding with `claim` becomes a reading of that claim, not a new claim (agreeing counts
towards its corroboration); one without becomes an `exm-` candidate. Nothing is keyed, taught or
carded from a candidate until the bank has checked it.

The close writes what it sends from this file and the reflection; a
finding out of the bank's form is left out and counted.
