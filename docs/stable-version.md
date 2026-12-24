# The stable version

Colleagues install a version that has been tried; a merge to `main` does not reach them. The owner's
install goes on following `main`. Issue #168; owner's decision, 2026-12-24.

| | Marketplace to add | What it gives |
|---|---|---|
| Colleagues | `eliaseythorsson/clinical-cme-stable` | the version last put there, on the owner's word |
| The owner | `eliaseythorsson/clinical-cme` | every commit on `main`, as before |

`clinical-cme-stable` is a small public repository: a marketplace manifest, a README, the licence and
a copy of `plugins/clinical-cme/` as one commit of `main` has it. Plugin and skill keep their name
(#56), and `plugin.json` still has no version: a commit in that repository is the new version.

## Why a repository of its own

What had to work is the Claude app, where colleagues are. Looked up on 2026-12-24:

| Way to hold a version | Claude Code | Claude app |
|---|---|---|
| A repository's default branch, the plugin by a path inside it | documented | documented for adding `owner/repo`; the owner's install runs this way |
| `#branch` or `#tag` after the marketplace | [documented](https://code.claude.com/docs/en/plugins/host-marketplace) | not documented; [reported](https://github.com/anthropics/claude-code/issues/76450) to be shown and ignored, the default branch synced |
| `ref` or `sha` on the plugin's entry | [documented](https://code.claude.com/docs/en/plugins/marketplace-reference) | documented source types only for [an organization's marketplace](https://claude.com/docs/plugins/org-sync), without a word on `ref`; for one a person adds, [reported](https://github.com/anthropics/claude-code/issues/101242) (2026-10-11) not to be looked at again until the marketplace itself changes |

Tried on 2026-12-24 with Claude Code 2.1.358, a throwaway configuration and local stand-ins for the two
repositories: a commit on `main` reached the ordinary install and not the stable one, which changed
only when the copy was moved forward, and again when it was moved back. The app has not been tried.

The two reports are users', without an answer from Anthropic. So the app is given only the first row.
The others were left for these reasons:

- **A `stable` branch here**: a colleague in the app would, as reported, get `main` without a sign of it.
- **A second entry in this repository's manifest**, pinned: colleagues would choose between two
  plugins, one name would have to change, and the owner's marketplace would hold a source the app may
  not read.
- **A small repository that only points here** (`git-subdir` with `sha`): no copy, but it rests on
  the third row.

## Once, before the first stable version

The first stable version is 9.0.0. In this order:

1. The owner creates the public repository `eliaseythorsson/clinical-cme-stable`, empty, with `main` as
   its default branch, and gives the Claude GitHub app access to it if an agent is to push.
2. 9.0.0 is merged.
3. The pull request with the install words is merged, just before the first copy: until then the words
   would send people to an empty repository. It has to be before the tag, since the README ships
   with the plugin.
4. The owner sets the tag `v9.0.0` on that commit.
5. "Forward", below, with `v9.0.0`, straight away.
6. The owner sets a ruleset for `main` in `clinical-cme-stable` (Settings → Rules → Rulesets): block
   force pushes and restrict deletions. If every version is to pass through his own hands, also
   require a pull request; an agent then opens one instead of the push under "Forward".
7. "The check in the app"; then the invitations.

**A listing in Claude's directory** (#167, on hold) must point at `clinical-cme-stable`, never at this
repository: its text now names this one with the branch `main`, which would give everyone who finds the
plugin there every merge.

## Forward

Only on the owner's word, which names the version. He can do it, or an agent. Choose a commit whose
checks on `main` are green and that the owner's own rounds have run on.

```bash
git fetch origin --tags                                      # in a clone of this repository, on main
git clone https://github.com/eliaseythorsson/clinical-cme-stable /tmp/stable
python3 maintain.py stable-copy --ref v9.0.0 --to /tmp/stable    # a tag, or a commit on main
claude plugin validate /tmp/stable && claude plugin validate /tmp/stable/plugins/clinical-cme
git -C /tmp/stable commit -m "<message, from the answer>"
git -C /tmp/stable push origin HEAD:main
```

The command makes the new tree in git and checks it before it touches the clone, and puts the clone
back if anything fails later. The plugin is the commit's; the manifest and the README are those of
`stable/` on `main` as it is now, so a change to them is merged here first. A colleague gets the version at the next sync, or with **Check for updates**. Never edit that repository by hand:
the next run replaces everything in it.

**What else waits for this.** The central guideline checks and the podcast snapshot ship with the
plugin, so colleagues get the monthly check only when the stable version moves: move it after each
monthly check, or their feedback rests on older ones. The claims bank and the episode index are read
live and reach every version at once. A change to them that an older plugin cannot read waits until
the stable version can (ADR 0045 gives the order).

## Back

Run "Forward" with the earlier tag. It is a new commit, never a rewritten history, since an install
updates when the commit changes.

It is refused when the earlier version writes an older ledger format: it could read a record that the
newer one has written, but not save to it (ADR 0021), and every colleague's rounds would stop. Then
mend it on `main` and go forward to that. The page a newer version has published is not taken back
either.

## Someone who already has the plugin

Nothing changes by itself: an install from `eliaseythorsson/clinical-cme` goes on following `main`. To
change, they finish any open round, add the stable marketplace, and only when it is there remove the
old plugin and its marketplace, and add the plugin from the new one: they are never left without a way
to install it.
The record is on their own page (in Claude Code: in the folder they named) and stays. Two copies of
one name must not be on together: Claude Code then
[runs the hooks of only one](https://code.claude.com/docs/en/plugins/loading). If the stable version is
older than what they had, "Back" applies to them too.

## The check in the app

Two minutes, by the owner, before the first invitation. Best in an account that does not have the
plugin; in the owner's own, stop after step 2.

1. **Plugins** (in some versions under **Customize**) → **Add** → **Add marketplace**, type `eliaseythorsson/clinical-cme-stable`.
2. Open the marketplace's ⋯ menu: the synced commit is the newest one in
   [clinical-cme-stable](https://github.com/eliaseythorsson/clinical-cme-stable/commits/main), not one
   of `clinical-cme`. The owner removes the marketplace again here.
3. Add **clinical-cme** from Discover, start a new chat and ask "Which version of clinical-cme is
   this?": the stable version's number.
4. After the next merge to `main` here, press **Check for updates**: the synced commit is the same.
5. After the next "Forward", press it again: it has changed, and a new chat gives the new number.
