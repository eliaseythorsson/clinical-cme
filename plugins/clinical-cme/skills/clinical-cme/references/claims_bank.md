# The learner's own claims bank

Read this when the learner names, moves or asks about a claims bank of their own (ADR 0044). In a
round and a preparation `turn`'s `next` says all there is to do.

`config.claims_bank` names it, in force only with `claims_first` on; it leaves the prepared round
standing:

- `"page"`: their own store (the Clinical CME page, or their folder).
- `"owner/name"`: a private GitHub repository of theirs. `settings` takes it only once GitHub has
  said that it is private, and gives the line that asks (`scripts/bank_repo.py check`). A private
  repository answers only a session it is attached to: add it first, for writing, where you have a
  tool for that. It is asked again before every write; a repository made public since is neither
  read nor written.
- null: none named, for a ledger with an inbox or a signing page of the owner's kind. The shared bank and its inbox are used as before.

While it is set, `claims_inbox` is not used and nothing goes to anyone else. Nobody is invited to the
shared bank any more.

**Who has one.** `init` makes one on the page for every new learner. One set up before is given it by
their next save or close, and the close says so once (`bank_moved`, word for word), unless they named a
bank, have an inbox or that signing page, turned claims first off, or do not prepare rounds ahead. Never
move them by hand. The ledger's `bank_started` (`{"told"}`) says that it is settled.

What a round adds (its checked claims, its readings, live findings, claims in doubt) is one document
in the store, `data/claims/<id>.out.json`, published with the save or the close. The ledger's
`claims_out` lists it until it is in the bank: a repository gets it by the line in `next.bank` after the
publish, a bank on the page at the next preparation. A failure needs nothing: it is tried again.

A file of the bank with a line out of form is never written to: what rounds add there waits, and the
learner is told after three tries. Asked to look: name the file and the line to them, never what it
says, and change nothing without their yes.

Export it, or move it from the page to GitHub: `claims_bank_move.md`.

`settings` prints `claims_bank`: `place`, `waiting` (documents not merged yet) and, for the page,
`claims` and `bytes` (from the ledger's `claims_page`). The page shows the same under Settings, **Your
claims bank**.
