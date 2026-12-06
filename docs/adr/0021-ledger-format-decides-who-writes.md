# A ledger-format number decides who may write the ledger

Since #83 every write stamps the ledger with the release whose engine wrote it (`skill_version`,
the engine stamp), and an engine refused to write a ledger stamped by any newer release. That
protected a ledger from an older engine that would drop or misread what a newer one added, but
it counted every release as such a change. The plugin has no `version` (every commit on `main`
reaches installs on update), and a learner keeps their store on several devices that update at
different times: each release locked the learner's other devices out of saving until each
updated, even when the release changed nothing an older engine could get wrong in the ledger
(a wording fix, a new reference file, a page update).

- **The ledger carries a format number** (`ledger_format`, the engine's `LEDGER_FORMAT`, starting
  at 1), set on every write beside the stamp. A ledger without one (every engine before #136), or
  with one that is not a whole number, counts as format 0 and is written as the current format.
- **The format decides who may write.** An engine refuses to write only a ledger whose format is
  newer than its own, with the same "update the plugin" line, the same `newer_version` report and
  the same recovery as before (`store.md` §6: nothing written, a round's files kept in the work
  folder and handed over if the conversation ends). A ledger from a newer release of the same
  format is written as usual. Reading is never refused; a ledger of a newer format is filled for
  reading only, as ADR 0003 has it.
- **The release stamp stays, as information only**: which release last wrote the ledger, for
  recovery and support. An engine that writes a ledger from a newer release of its format
  stamps its own release. The old default region's era test (ADR 0012) still reads it: every
  engine that can write a ledger now is far newer than 6.0.0.
- **The format goes up whenever a release adds something an older writer would leave wrong**: a
  top-level field (`LEDGER_SHAPE`, `LEDGER_OPTIONAL`; e.g. an older engine not maintaining the
  card fact-key index), an upgrade step (`UPGRADES`), a change to the card shape (`CARD_SHAPE`).
  Nobody has to remember: `tests/test_ledger_format.py` keeps a snapshot of those beside the
  number (`tests/fixtures/ledger_format.json`) and fails when they change without a bump, saying
  to bump `LEDGER_FORMAT` and update the snapshot.
- **A carried record is not in the snapshot either** (`LEDGER_CARRIED`, added for #205): an
  optional top-level record that only the release that writes it reads, and that an older engine
  leaves nothing wrong by not knowing (a one-off marker such as `fact_gap_pass`). An older engine
  keeps an unknown top-level key as it is (the load step fills, never drops; checked by hand against the
  engine before #205), so it needs no bump; its type is still checked. A record an older engine
  would have to maintain (an index, a count, a link other records rely on) is never carried: it is
  declared in `LEDGER_OPTIONAL`, with a bump.
- **Settings and profile fields are not in the snapshot.** An older engine keeps a setting it
  does not know as it is (the load step fills, never drops), so a new setting needs no bump unless
  it comes with an upgrade step, which the snapshot does catch. What the snapshot cannot see is
  a bump by judgement: a change of meaning (the same field read another way), and a new key an
  older engine would have to maintain inside a record or a top-level dict (a session, a topic,
  `deck`, `cards`), since only the top level is declared. The page file (`data/page.json`) an
  older engine writes beside the ledger is its own shape: a page that needs a field an older
  engine does not write must read its absence.
- **`schema` stays 4**, for the reason ADR 0003 gives: raising it would make an older engine
  refuse to read at all.

Considered: comparing major versions only (a release number says nothing about the ledger; the
author would have to remember which releases change it, which is what the snapshot replaces);
letting an older engine write and keep unknown fields as they are (it would still run without an
upgrade step a newer one needs, and leave an index such as `card_facts` stale).

The first engine with a format (8.0) is still refused by engines before it, which know only the
stamp; from then on a release that keeps the format does not lock any device.
