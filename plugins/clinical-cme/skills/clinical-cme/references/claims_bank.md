# The learner's own claims bank

Read this when the learner names, moves or asks about a claims bank of their own (ADR 0044). In a
round and a preparation `turn`'s `next` says all there is to do.

`config.claims_bank` names it, in force only with `claims_first` on; it leaves the prepared round
standing:

- `"page"`: their own store (the Clinical CME page, or their folder).
- `"owner/name"`: a private GitHub repository of theirs. `settings` takes it only once GitHub has
  said that it is private, and gives the line that asks. Add it to the session first, for writing, where
  you can. One made public since is neither read nor written.
- null: not chosen, which reads as the page.

Nothing of it goes to anyone else.

**Who has one.** `init` makes one. A learner set up before gets it at their next save or
close, told once (`bank_moved`), one who used the
older shared bank too; not one with a bank, with claims first off, or without rounds prepared ahead. Never move them by hand (`bank_started`: done).

What a round adds is one document in the store, `data/claims/<id>.out.json`, published with the save or
the close and listed in the ledger's `claims_out` until it is in the bank: a repository gets it by the
line in `next.bank` after the publish, the page at the next preparation. A failure is tried again.

A bank file with a line out of form is never written to: what rounds add there waits, and the learner
is told after three tries. Asked to look: name the file and line, never what it says; change nothing
without their yes.

**Signing** comes with the bank to every learner with a page (`claims_signing` `"page"`; a folder has
none): `signing_setup.md`. In the Signing view and on a card they sign, edit, mark wrong or reject a claim;
doses in use come first. The next preparation carries it into the bank. The close reminds at most every
`signing_reminder_days` (7; 0: never). "Turn signing off": `'{"claims_signing": null}'`; back: `"page"`.

**Links** (what disputes have taught it, `disputes.md`): `bank --links` lists them, `bank --unlink <id>`
takes one back for good. Say what the two claims say, and ask first.

Export it, or move it to GitHub: `claims_bank_move.md`.

`claims-wanted` lists the subjects rounds looked for in the bank in vain: subjects and counts only,
kept in the learner's own store.

`settings` prints `claims_bank`: `place`, `waiting` (documents not merged yet) and, for the page,
`claims` and `bytes`; the page shows them under Settings.
