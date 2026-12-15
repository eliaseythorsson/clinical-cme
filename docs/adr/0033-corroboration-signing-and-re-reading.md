# Who may corroborate and sign a claim, how often rounds read claims again, and the inbox

ADR 0032 set out a public claims bank in which a claim was corroborated only by a session on another learner's account and signed only by a physician other than the one whose session wrote it, and in which a signature was final. The first night of claims first (#394, #408) showed what that meant with one learner: nothing could ever be corroborated or signed, so every claim from the bank stayed teach-only and the author ignored it. The owner decided on 2026-12-14, in a grilling session, to replace those rules.

## Decision

- **Corroboration needs a later session, not another account.** Every session is a new instance of a model with no memory of the one that wrote the claim, often a different model; a different account adds nothing to that. A reading counts when its round is not the one that wrote the claim. One agreeing reading makes a checked claim corroborated; the bank counts agreeing and disagreeing readings.
- **A round reads a bank claim again by chance, less often the more it is corroborated**: checked 50%, corroborated once 10%, corroborated twice or more or signed 2.5%, contested 100%. The draw is seeded by round and claim, so it can be tested. A round that reads a claim again and agrees corroborates it, and may rest this round's key on it.
- **What a round may do without reading again**: a checked claim teaches only; a corroborated claim may carry a key; a dose or threshold carries a key or a card only when signed.
- **Any physician may sign any claim, the owner included**, whatever session wrote it: the claims are written by models, not by the physician, so there is no conflict of interest. A signature lets the claim be used at its full weight for every learner at once.
- **A signature is not final.** A weekly job counts every learner's readings since the signature; when at least three later sessions read the source differently and the disagreeing readings outnumber the agreeing ones, the claim is demoted: contested, back on the signing page, and until it is signed again it may do only what a corroborated claim may.
- **A claim not signed is contested at once when one reading differs.** Every reading is kept, every round that uses it reads it again, and every reading is shown to the physician who settles it.
- **Every round submits the claims it wrote and checked**; this cannot be turned off. Reading three due bank claims again in each preparation is on by default, highlighted at setup, and can be turned off.
- **Submissions go through an inbox page** the owner shares by name with invited learners; a nightly job of the owner's runs the bank's check on them and merges what passes, with no review. Invited learners are trusted from the start; if the bank opens to people who were not invited, a probation for new submitters is added then.
- **Guards**: at most 300 claims a day per submitter; a submission over 1 MB refused; a source must be an https page and not a private address; every refusal logged on the inbox page; the nightly job reads submissions as data only and reaches nothing but the inbox and the bank.
- **Signing** happens on a private page of the owner's (sign, dispute with a note, withdraw; a correction is a note, never an edit). The bank changes at the next nightly merge; the owner's own rounds read signatures from the page at once.

## Considered

- Keeping ADR 0032's rules until colleagues join: the bank would teach only, and the author would keep ignoring it.
- Corroboration counted on every agreeing reading with no rate: every round would re-read every claim, which is the cost the bank exists to save.
- A probation for every new submitter now: the first submitters are invited colleagues; it waits until the bank is open more widely.

## Amendment (2026-12-14, the owner's decisions during #427)

- **A physician may edit a claim and keep it signed**, replacing "a correction is a note, never an edit": its statement, source, locator, url and full-text url, signed at once or not; the claim keeps its id, the earlier version goes to its `history`, its readings stay recorded, and the demote rule counts only the readings after the latest signature. An edit not signed leaves the claim checked. **A physician may comment on a claim** (`comments`, shown on the signing page, never in a round). Comments are private by default and only a comment marked public reaches the bank; a private source passage the physician pastes, and his private comments, stay in his page's owner-only database, and his own rounds use the passages as private evidence (never quoted, never sent).

## Amendment (2026-12-15, #513)

- **A figure needs a signature whatever the claim's kind.** Writers mislabel: the 2026-12-15 passage batches relabelled 15 of 513 and 6 of 96 claims, and the bank held about ten doses and cut-offs filed as recommendations. So a recommendation or mechanism with a figure, and an epidemiology claim with a compared figure that is not a share, age or count, carries a key or a card only once signed, as a dose or threshold does (`claim_needs_signature` in `claims_format.py`; the bank's `check.py` copies it, and its signing queue lists such claims). A figure is a number that is not part of a name, year, section, grade, share or count, or a spelled-out duration or interval. On the bank of 2026-12-15 the test finds a figure in 95% of dose and of threshold claims and gates 48 more claims (1.4%); trial results and test accuracy are not gated by it. The cost is the owner's signing time for the false ones (about two thirds of the 48).

## Amendment (2026-12-16, #557)

- **A number from 1900 to 2099 is an edition's year only beside a name.** The screen of #513 took every such number without a unit out as a year, so a dose or a cut-off in that range ("a dose of 2000", "above 2000 per microlitre") held no figure and could be keyed unsigned. Now the number is a year only directly after a name (an acronym, a capitalised word inside a sentence, or a word such as `guideline`) or, after `the`, `a`, `its`, `own` or a bracket, directly before one, and never when a unit or a quantity word follows it; any other such number is a figure. `units` is a unit, and the number words thirteen, fifteen to nineteen and fifty to ninety are read in a spelled-out duration. On the bank at `88e93fa` (3,394 claims) 957 of 988 such numbers are still read as a year, three recommendations gain a flag (each names its guideline as acronym, topic, year, so the word before the year is no name) and none loses one: 42 claims of the other kinds are gated. Not covered: a bare number in that range directly after an acronym or a capitalised name with no unit or quantity word after it still reads as a year.
