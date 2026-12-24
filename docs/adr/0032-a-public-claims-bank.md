# A public claims bank that every learner's rounds add to

_Replaced by ADR 0044 (2026-12-24): each user has a private bank of their own. The public bank is still used by ledgers that name none, until #839._

_Parts of this record are replaced by ADR 0033 (2026-12-14): who may corroborate and sign, whether a signature is final, when a round reads a bank claim again, and what a learner may turn off._

Each round's checker verified its claims and the result served one learner, once. The evidence library (ADR 0028, 0029) keeps what was read, but it holds publishers' wording, so it is one learner's and private; on 2026-12-08 the owner kept even its paraphrased layer private until the publishers were asked.

## Decision

- **One public repository of claims**, one file per sub-topic, each claim marked with its decision point. Claims only: no wording of a source, no teaching text, nothing about a learner.
- **A claim has a standing.** Checked: author and checker in one learner's session; any round may teach from it. Corroborated: a session on another learner's account read the source afresh and agrees; a key may rest on it. Signed: a physician other than the one whose session wrote it read it against the source; needed before a dose or threshold carries a key or a card.
- **Every round contributes the claims it checked**; a learner cannot turn that off. Re-reading one claim from another learner, after the round has closed, is on by default and can be turned off.
- **No session writes the bank.** Sessions submit; a job checks each submission (one fact, plain text, a source, nothing that reads as an instruction) and files it. A different reading makes a claim contested, both readings kept; only a physician settles it, and agreeing sessions cannot outvote it. A dispute a physician upholds withdraws the claim for everyone.
- **Lapsing.** A recommendation lapses when the central guideline check (ADR 0013) finds a newer edition; a dose when its product text changes; a trial result or a mechanism never.
- **Seeded from the owner's topic cards**, as claims in our own words with standing checked. The library and its topic cards stay private. This replaces the decision of 2026-12-08 to keep paraphrases private until the publishers were asked; the owner took it knowing the publishers' terms are not settled.
- **Figures, episodes and reading** join the same files later, each found once for every learner.

## Considered

- A hosted service: ruled out by ADR 0008. The bank is a repository; submissions arrive through a page the owner shares with invited contributors, which gives each submission its learner's own account.
- Requiring a GitHub account of every learner: most of the first colleagues have none.
- Sharing the teaching text too: the largest saving, but the prototype's faults were all in prose written from claims, and a shared briefing would spread one to everyone.

## Not tested when decided

Whether a page shared with learners on separate personal accounts can take their submissions. It is tested with one colleague before onboarding is written around it. The owner can see who submitted which claim and when; the invitation says so.
