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
- null: none named. The shared bank and its inbox are used as before.

While it is set, `claims_inbox` is not used and nothing goes to anyone else.

What a round adds (its checked claims, its readings, live findings, claims in doubt) is one document
in the store, `data/claims/<id>.out.json`, published with the save or the close. The ledger's
`claims_out` lists it until it is in the bank: a repository gets it by the line in `next.bank` after the
publish, a bank on the page at the next preparation. A failure needs nothing: it is tried again.

A file of the bank with a line out of form is never written to: what rounds add there waits, and the
learner is told after three tries. Asked to look: name the file and the line to them, never what it
says, and change nothing without their yes.

**Signing** (optional, #841). `settings --config '{"claims_signing": "page"}'` gives them the Signing
view of their page, for this bank only; then set it up once as `deck.md` §8 says. There, and on the back
of a card, they sign, edit, mark wrong or reject a claim: those a card waits for first, those behind
their cards, then those that decided an answer and the others (not for a bank in a repository). A
signature means that they read the claim against its source; nothing waits for it. A preparation reads
the entries and carries them into the bank by itself. The close's line on what waits comes at most every
`signing_reminder_days` (7; 0: never): set it as they ask, off with `claims_signing` null.

Export it, or move it from the page to GitHub: `claims_bank_move.md`.

`settings` prints `claims_bank`: `place`, `waiting` (documents not merged yet) and, for the page,
`claims` and `bytes` (from the ledger's `claims_page`).
