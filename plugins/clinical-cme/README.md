# clinical-cme

Blinded clinical self-assessment rounds for physicians. Each round mixes single-best-answer
MCQs, focused questions (a short case ending in one free-text decision) and a full clinical
case, graded against current guidelines with cited sources, followed by a one-minute reflection
that drives spaced repetition. Every round is logged in full, and a periodic progress review
looks for patterns in your clinical reasoning.

Current version: **8.1.0**. Documentation: [skill README](skills/clinical-cme/README.md) ·
[changelog](skills/clinical-cme/CHANGELOG.md).

## Install

- **Claude app:** in the plugin directory, find **clinical-cme** and click **Install**. Or add
  the marketplace yourself: Customize → Plugins → Add marketplace →
  `eliaseythorsson/clinical-cme`, then **Install**.
- **Claude Code:**

  ```
  /plugin marketplace add eliaseythorsson/clinical-cme
  /plugin install clinical-cme@clinical-cme
  ```

## Get started

Say **"set up CME"** or **"quiz me"**. Setup asks a few questions (your level, what you are
aiming for, whose guidelines to follow: International unless you choose a country, and how much
of your Claude usage rounds should take) and creates your own private store. The plugin itself
holds no personal data.

## Full or Economy

Rounds use your Claude usage. You choose how much at setup and can switch at any time, by asking
or under Settings on your page.

| | Full | Economy |
|---|---|---|
| Evidence checked | Every claim the feedback rests on | The facts the answer keys turn on |
| Podcast picks and deeper evidence | Yes | No |
| Meant for (anything below is warned about) | Claude Opus 5.5 or above | Claude Sonnet 5.5 or above |
| Sources checked on | Opus | Sonnet |
| Default round | Your chosen mix | 2 MCQs and a focused question; the full case every other round |
| Best for | Plans with high usage limits | Everyone else |

Settings you choose yourself, such as your round mix, always take precedence.

## Where it runs

| Where | What you get |
|---|---|
| **Claude app** (desktop, web, mobile) | Everything: a private "Clinical CME" page you can open on any device (sessions, progress, reading, settings), helper agents that write and source-check rounds, and rounds prepared ahead, overnight if you ask. |
| **Claude Code** | Rounds, feedback, spaced repetition and reviews, with your ledger in a folder you name. No page and no overnight preparation. |

Requires Python 3.8 or later in the session. Other assistants and the API on its own are not
supported.

## Licence

Content (instructions, references, templates, blueprints) CC BY-NC 4.0; the engine
(`scripts/cme.py`) MIT. See [LICENSE.md](LICENSE.md).

Self-directed learning, not accredited CME. Content can contain errors; feedback cites its
sources so that every point can be checked.
