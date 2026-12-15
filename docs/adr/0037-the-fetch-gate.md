# The fetch gate: the plugin answers the web-permission request for its helpers' pages

Status: accepted (2026-12-16, unreleased; issue #555). One point is not yet shown: that a
session in the Claude app runs a synced plugin's hooks (the owner's check, below).

## Decision

- **The plugin ships a `PreToolUse` hook for `WebFetch`**, `hooks/fetch_gate.py`, registered in
  `hooks/hooks.json`. For a call by one of the plugin's fetching helpers (`cme-checker`,
  `cme-author-claims`; named in the hook input's `agent_type`) it decides: a host on the list
  is **allowed**, any other address is **refused with a reason**. It never asks.
- **For every other call it says nothing** (no output, exit 0): the learner's own fetches, any
  other tool, any other agent. The learner's permissions decide as before.
- **A fault is "no decision"**: input that cannot be read, a missing list, an exception. The
  gate prints nothing and exits 0, which Claude Code documents as the normal permission flow.
  It has no exit other than 0, so it cannot block a call, and no fault can become an allow.
- **The list is one data file**, `hooks/fetch_hosts.txt`; its header says what may be listed:
  one body answers for the host; nobody else can publish there; the entry is as narrow as the
  use needs; and it was counted in the bank or the guideline checks, is where a counted DOI
  prefix lands, or is a route a brief names.
- **A learner's additions are one file**, `fetch_hosts.txt` in the plugin's data folder
  (`CLAUDE_PLUGIN_DATA`). Nothing in the hook's input can name a list.
- **The address is read by the gate's own strict rules**, not a URL library: `https` only, no
  user-info, no port but 443, a plain host name ending in letters (so no IP address in any
  spelling), printable ASCII without a backslash, at most 2,048 characters. An entry matches
  its own name and names under it at a dot.
- **A refused fetch is a route tried** (`checker_rules.md` §2): written `refused: <host>`, and
  never gone round by a mirror, a cached copy or a shell fetch. `finish-prepare` counts them
  with their hosts (`fetch_refused`), which is how the list is tuned.

## Why

A helper's fetch of a new host can stop and ask the learner. A background helper's request
waits in the main chat until someone answers (the sub-agents page of the product
documentation), so one unanswered request stalls a round's preparation (#555, S0047).

What the product documentation says (read 2026-12-15, Claude Code 2.1.348; the full findings
are a comment on #555):

- A plugin cannot ship allow rules, and a plugin agent's `permissionMode` is ignored.
- A plugin's hooks run inside helpers, and the input names the helper.
- `allow` skips the prompt; the learner's own deny and ask rules still win. `deny` prevents the
  call and its reason is shown to the helper.
- A hook that exits 0 without output, fails, or times out leaves the normal permission flow.

So a hook is the one route a plugin has, and it fails safe.

## What the gate is not

- **Not a fence round the helper.** A helper that may run shell commands can reach the network
  without `WebFetch`. The gate removes prompts for the listed hosts and refuses the rest; the
  briefs forbid the other routes; the product's own permissions cover the shell.
- **Not a check of what a page says.** A listed host can still carry text addressed to an
  assistant (journal sites show moderated reader responses). Every brief treats a page as data.
- **Not a query filter.** A query string can only go to a listed host, and is capped by the
  address length.
- The learner's file is trusted as the learner's. A helper could write to it only through a
  shell it was already allowed to use, with which it could fetch directly.

## Considered

- **A one-time setup step that adds allow rules to the learner's settings.** Works where user
  settings exist, but the learner must do it, a session in Claude's cloud starts without it,
  and exact-host rules need a `*.host` twin for each. Still open to an owner as a belt beside
  the gate (`permissions.denyInsteadOfPrompting`, `WebFetch(domain:…)`).
- **A skill's `allowed-tools`.** Documented for shell rules, cleared at the next message, and
  for synced skills applied only on the learner's own machine.
- **Fetching through the shell.** Moves the request from one tool to another and loses the
  host-level control; refused.
- **Suffix or wildcard matching, a URL library.** Refused: `evil-nice.org.uk` must not match
  `nice.org.uk`, and two parsers can disagree on which host an odd address names.
- **Asking for hosts not on the list.** That is the stall this removes; a refused claim is
  "not verified", which every later step already handles.
- **Dropping the other routes** (#562's "no second host"). Kept: the routes of
  `checker_rules.md` §2 are listed hosts, the engine sends back a claim given up without them
  (issue #44), and without them every browser check on PubMed Central is a claim not verified.

## The owner's check

No unattended session can show that an `allow` is honoured without a prompt, or that the app
runs the hook at all. In a normal chat with the plugin installed: ask for one check that
fetches a listed host and one that names an unlisted host. Expected: no prompt for either; the
second comes back "not verified". `fetch_gate.log` in the plugin's data folder then holds one
line for each, with the helper's name as the app gives it.
