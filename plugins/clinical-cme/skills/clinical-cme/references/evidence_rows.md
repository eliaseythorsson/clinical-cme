# Evidence check: rows of the learner's library

The evidence checker's steps for a learner who keeps a library of their own
(`evidence_check.md` §0, steps 3 and 5, point here). Read it, with `standards_evidence.md`
(rule 16), only when `evidence-match` says so (its `read` line: an index of the work folder
holds recommendation rows, a list line cites rows, or the learner keeps a library that is not
brought in yet); without that line no claim comes back with `rows`, `cited` or `misses`, and
nothing here applies. The rules of `evidence_check.md` and `checker_rules.md` apply as for every
claim.

## 1. Settled from a row

A claim is **settled from a row** when the row (one recommendation of the cited guideline,
in its own words, with its `number`, `page`, `strength` and `level` where the guideline gives
them) gives the recommendation in question: under **Source** give the document, the row's
number or page and its strength, "read in the learner's own library". Each row has a
`status`. A row may come with `context`, `expanded` and `unexplained` (rule 16): judge what
the row says by `expanded` within its `context`, and compare `text` with the passage. A `confirmed` row was read against its page before, in this very file (by a
checker, or at the build: a disputed row settled on its page image, `read_by` `page` where it
took that reading, issue #358): it settles the claim by itself. So does an `agreed` row, an
agreed reading (the rule and a model read it alike at the build, `read_by` `rule+ai`; no one
has read it against its page; issue #370). An `unconfirmed` or `stale` row (never read against
its page, or read in a file since replaced, or confirmed or agreed for an older edition than
the claim cites) settles nothing yet: read its page's passage
(the same keywords, `--full`) first. When the passage says what the row says (the same
recommendation, strength and level), settle the claim, and confirm the row: `python3
<skill>/scripts/cme.py evidence-confirm --work <work> --row <row id> …` (every such row of the
list in one call, after the batch). When it does not, confirm nothing and settle from the
passage. A row may also come `disputed` (issue #344): two
readings of it (the rule's and a model's, or two copies of the statement) disagreed, by kind
(`strength`, `certainty`, `figures`: a dose or threshold may be wrong, `words`, `rule only`:
the model did not find it on a page it read; `twin`: the guideline prints the
recommendation twice and the copies differ, issue #348: read both pages), with the other
reading or copy in `second_text`. It
settles nothing by itself: read the passage, and where `text` and `second_text` differ, take
only what the passage gives; a figure the passage leaves in doubt (a range without its
dash, a sign) is not settled from the library. Confirm it only when the passage says what
`text` says, where it and `second_text` differ too. **A table read as text** (issue #313): the passage of
a recommendation table often holds the wording without the table's class and level columns.
When it has the row's wording but no strength or level, the wording is confirmed from the
passage, and the strength and level are looked up by the web routes for them alone (`evidence_check.md` §2, §3).
Seen there to be the row's, settle the claim and confirm the row; not found, settle from the
passage what the passage says, report the class and level as not verified, and confirm
nothing. Never confirm a strength or level you did not see. Rows that do not answer the
claim leave it to the passages.
**Rows the author cites** (`--row`) come first, as `cited`, each by its id whatever its
words, with the same fields and `status`, and, unless confirmed or agreed, `passage`: the passage of
its page that shares most of its words. Settle such a claim by key, as rule 16 says: judge
yourself whether the row says what the claim says (the citation proves nothing); a
`confirmed` or `agreed` row that does settles it alone; an `unconfirmed` or `stale` one is read against
its `passage` first (`--full` with the claim's keywords when the passage is cut off or is not
the one), then confirmed as above. A cited row that does not govern the claim, is not found
(`found` false) or is of another guideline (`tag_cited` false) settles nothing: say so in the
claim's **Note** and check the claim as if it cited none.

## 2. The ladder: the library on a miss

When `evidence-match` prints `misses` (the claims
for which the small files gave no `confirmed` or `agreed` row), run its `then` line once: it brings the
library's database into `<work>` (a repository: the command it gives, which tries `gh api`
and, when that fails, git; a folder: copy the file it names). Then ask `evidence-match` again for those claims only, and settle
them by §1 and `evidence_check.md` §0, step 4. A confirmed or agreed row you judge does not say what its claim says makes that
claim a miss too. A shell that cannot bring the library in: go on to the open index's
passages and the web for them, and say `library not reached` in the claim's **Note**.
