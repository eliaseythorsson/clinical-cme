# A private bank's checks run in the session that writes it, not on GitHub

A public repository's Actions are free. A private one's draw on a monthly allowance, and the claims
bank becomes private (#821). From 14 to 23 December 2026 the public bank started 240 runs of four
jobs each. Counting every job as one whole minute, that is 960 minutes in ten days,
or about 2,900 in a month. A free account has about 2,000 for all its private repositories.

## Decision

- **The session that writes runs the checks, with one command**: `python3 tools/bank_push.py` in the
  bank. It runs ruff, `check.py`, the bank's tests and the parity with this repository, and pushes
  nothing when one fails or cannot run. A parity test that was skipped counts as failed.
- **What ran is recorded with the change**: one commit on top that changes no file, whose line
  `Bank-checked: {...}` names the commit and the tree that were checked, this repository's commit
  and the versions. The commit pushed to `main` therefore has the tree that was checked.
- **Two writers cannot lose each other's work.** `main` is pushed without force, so the second push
  is refused; the command then brings the first one's work in, checks both together and tries again.
  Files are joined entry by entry: a claim by its id, a reading by its claim and round. When both
  changed one claim, nothing is pushed and the session does its change again.
- **Nothing relies on rulesets, required checks or auto-merge.** GitHub offers protected branches in
  a private repository only on a paid plan, and the owner's plan is not known here. A pull request
  in the bank is merged by running the command with `--main` on its branch; GitHub's merge button
  would take in a combination that nobody checked.
- **A private bank is pushed only where GitHub itself says the repository is private.** No answer is
  a refusal.
- **One workflow, once a week** (`private_bank/workflows/safety.yml`): the same command with
  `--check`, on Python 3.8, which the session usually does not have. None starts on a push or a pull
  request; a test in the bank holds that.
- **This repository's CI fetches no bank.** The tests that need one stay in
  `tests/test_passage_editions.py`, and the bank's command runs them against itself. Here, a test
  holds the checksum of the text the two share, so whoever changes it is told to change the copy.
- **While both banks exist, the tools have one source, the public bank.** The private bank takes them
  with each copy (#836) and changes none itself.

The public bank keeps its workflow, its ruleset and auto-merge until it is retired (#846): there the
minutes are free, and the weekly claims task still merges through them (#843).

**Since 2026-12-24 (#839, #846)** no round, task or test here reads the public bank. The tools of the
private bank have changed there since the last copy (#775), and a copy stops when it finds that. So the
private bank is the tools' source from now on; its `README.md` and `FORMAT.md` still name the public one
and are to be mended there, before the next change of a tool. The marks round the text the two
repositories share still name the public bank too: both sides are changed on one day, or the bank's check
refuses every push.

## The minutes

| | Runs a month | Minutes a run | Minutes a month |
|---|---|---|---|
| Expected | 4 or 5 | 1 | 4 to 5 |
| At the very most (the job stops after 5 minutes) | 5 | 5 | 25 |
| First full month of the private bank | to fill in | | to fill in |

The last row is filled in after the first full month, with what the owner's billing page says
(Settings, Billing and licensing, Usage, by repository), or from the runs:

    gh api "repos/<owner>/<bank>/actions/runs?created=<YYYY-MM-01>..<YYYY-MM-31>&per_page=100" \
      --jq '.workflow_runs[] | [.name, .event, .run_started_at, .updated_at] | @tsv'

A run that is not `safety`, or more than 25 minutes, means something starts on a change again: find
it before the next month.

## Considered

- The same jobs on a paid plan, or on a machine of the owner's: a cost or a machine to keep up, for
  checks that take seconds where the change is written.
- A git hook: a clone does not bring its hooks along, and a cloud session starts from a clone.
- The record in a file or a git note: a file would change the tree that was checked, and notes are
  not pushed or fetched unless asked for.
- git's own merge of text: two sessions that add a claim at the end of one file conflict, though
  nothing is in doubt.

## What it does not give

The session that writes also checks. A session that pushes with plain `git push` skips the command;
nothing in a private repository on a free plan can stop it. The weekly run finds what the checks
would have found, at most a week later.
