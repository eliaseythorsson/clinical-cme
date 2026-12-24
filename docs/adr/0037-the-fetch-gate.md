# The fetch gate: the plugin answers the web-permission request for its helpers' pages

Status: accepted (2026-12-16; issue #555). The owner's check (below) was run on 2026-12-16 in
a cloud session from the Claude app: the hook runs and decides as designed, but the app asks
the learner about each new site all the same (§ Measured in the app). Amended 2026-12-16 by
ADR 0038: sources are read from the shell, under this gate's list. Since #601 (2026-12-21,
the owner's option A) no agent of the plugin has `WebFetch`, so `HELPERS` is empty and the gate
decides no fetch: its live part is the guard on its own files, and its list and `judge` are
what the shell reader applies. The fetch decision is kept for a fetching helper added later.

## Decision

- **The plugin ships a `PreToolUse` hook**, `hooks/fetch_gate.py`, registered in
  `hooks/hooks.json`. For a `WebFetch` call by one of the plugin's fetching helpers it decides:
  a host on the list is **allowed**, any other address is **refused with a reason**. It never
  asks.
- **A helper is known by its plugin-scoped name only** (`clinical-cme:cme-checker`,
  `clinical-cme:cme-author-claims`, in the hook input's `agent_type`). The bare name
  (`cme-checker`) is what any user's or project's agent can be called, so it gets no decision,
  and one line in the log.
- **For every other call it says nothing** (no output, exit 0): the learner's own fetches, any
  other tool, any other agent. The learner's permissions decide as before.
- **The plugin's agents cannot write the gate's files.** A `Write`, `Edit` or `Bash` call by a
  `clinical-cme:` agent on the lists, the log, the plugin's folder or its data folder is
  refused; the hook is registered for those three tools for this alone and never allows one.
- **A fault is "no decision"**: input that cannot be read, a missing list, an exception. The
  gate prints nothing and exits 0, which Claude Code documents as the normal permission flow.
  It has no exit other than 0, so it cannot block a call, and no fault can become an allow.
- **The list is one data file**, `hooks/fetch_hosts.txt`; its header says what may be listed:
  one body answers for the host; nobody else can publish there; the entry is as narrow as the
  use needs; and it was counted in the bank or the guideline checks, is where a counted DOI
  prefix lands, or is a route a brief names. Since 2026-12-24 (the owner, #606) also a host a
  round asked for and could not read, if the first three hold and its terms allow a program to
  read a page for one reader; ADR 0038 records what the terms say.
- **An entry is one host**: the name and `www.` + the name. A leading dot marks a tree (the
  name and everything under it), in the shipped list only, for a publisher that gives each
  journal a host; a test names the trees (two).
  This is the gate's list only: an account's "Allowed websites" entry opens exactly the host
  written, with no `www.` rule (ADR 0038).
- **No list but the shipped one** (#573, owner 2026-12-21). A learner's own `fetch_hosts.txt` in
  the data folder was read until then; it was empty at every new cloud session, and the shell
  reader never read it. A learner asks for a host to join the shipped list.
- **No list can hold a registry's name or an open host.** A two-label name under a country
  code whose first label is a general second level (`co.uk`, `org.au`), a private registry
  (`eu.com`), and a name on or under one of the gate's `OPEN_HOSTS` (`github.io`,
  `pastebin.com`, the preprint servers …) add nothing.
- **The address is read by the gate's own strict rules**, not a URL library: `https` only, no
  user-info, no port but 443, a plain host name ending in letters (so no IP address in any
  spelling), printable ASCII without a backslash, at most 2,048 characters, of which at most
  512 after the host (the bank's longest address has 123 there).
- **A refused fetch is a route tried** (`checker_rules.md` §2): written `refused: <host>`, and
  never gone round by a mirror, a cached copy or a shell fetch. `finish-prepare` counts them
  with their hosts (`fetch_refused`), which is how the list is tuned; the count goes with the
  prepared round (its plan) to that round's testing note (#573).

## Why

A helper's fetch of a new host can stop and ask the learner. A background helper's request
waits in the main chat until someone answers (the sub-agents page of the product
documentation), so one unanswered request stalls a round's preparation (#555, S0047).

What the product documentation says (read 2026-12-15, Claude Code 2.1.348; the full findings
are a comment on #555):

- A plugin cannot ship allow rules, and a plugin agent's `permissionMode` is ignored.
- A plugin's hooks run inside helpers, and the input names the helper: "For subagents shipped
  by a plugin, the agent type is the plugin-scoped identifier such as `my-plugin:reviewer`, not
  the bare frontmatter name" (hooks reference, SubagentStart). A user's or project's agent name
  cannot contain a colon (sub-agents page).
- "When a redirect changes the host by more than adding or dropping `www.`, WebFetch returns
  the new URL and no page content" (tools reference). The gate rests on this: it never sees a
  redirect, so "the next host is judged on its own" holds only while the product behaves so.
  No test here can pin it; the owner's check below looks at it.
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
- **Not a query filter.** A query string can only go to a listed host, 512 characters a call;
  the number of calls is not limited.
- **The guard on the gate's files is firm for `Write` and `Edit`, and a help for `Bash`.** For
  `Write` and `Edit` the path is resolved, links followed. For `Bash` it is a match on the
  command's text (the files' names, the data folders, the hooks folder, and the variables
  `CLAUDE_PLUGIN_DATA`, and `CLAUDE_PLUGIN_ROOT` with `hooks`, as written; #573), which a
  command that builds the name in pieces gets past (`cd ~/.claude/plugins && cd data` is one). `~/.claude` is also a protected path of the product:
  a write there asks in the default mode, but is decided by the classifier in auto mode and
  allowed where all permissions are skipped, which is why the guard exists. What remains: a
  helper misled by a page, in a run that approves shell commands on its own, could still add a
  change the shipped list by a disguised shell command, until the plugin is next updated; the
  same shell could have fetched directly.
- **Not for the examiner's own fetches.** A part graded without an evidence file is checked in
  the main chat (`grading_verify.md`), where the gate says nothing: the learner's permissions
  decide, and the learner is asked.
- **Inert where the hook does not run**: a Cowork session in the desktop app (it fetches with
  `mcp__workspace__web_fetch`, which the matcher does not name), a fetch carried out by the
  product's own `web-fetch` subagent, settings that turn hooks off, no `python3`. All fall back
  to the normal prompt: safe, and #555 is then not fixed there (#573). Since #601 no helper has
  `WebFetch`, so no source depends on the hook any more: where it does not run, only the guard on
  the gate's own files is lost, and the shell reader applies the list by itself (measured
  2026-12-24, ADR 0038, "Where it holds").

## Considered

- **A one-time setup step that adds allow rules to the learner's settings.** Works where user
  settings exist, but the learner must do it, a session in Claude's cloud starts without it,
  and exact-host rules need a `*.host` twin for each. Still open to an owner as a belt beside
  the gate (`permissions.denyInsteadOfPrompting`, `WebFetch(domain:…)`).
- **A skill's `allowed-tools`.** Documented for shell rules, cleared at the next message, and
  for synced skills applied only on the learner's own machine.
- **Fetching through the shell.** Superseded by ADR 0038 (it was refused here: "moves the
  request from one tool to another and loses the host-level control"). The reader of ADR 0038
  keeps that control: it asks this gate's `judge` about the first address and every redirect.
  A host refused here is refused there, so a refused fetch is still never gone round by a
  shell fetch.
- **Suffix or wildcard matching, a URL library.** Refused: `evil-nice.org.uk` must not match
  `nice.org.uk`, and two parsers can disagree on which host an odd address names.
- **Every entry covering the names under it** (the first version). Refused after the security
  review: it trusted every present and future subdomain of 59 names, among them agency and
  publisher trees with blogs, reader comments and submitted records.
- **Accepting a helper's bare name** (the first version, because the documentation had not been
  read far enough). Refused: any project's agent file can carry it.
- **Dropping the learner's file**, so that nothing can be widened. Kept, as #562 asks, with the
  guard and the entry rules above.
- **A public-suffix list.** Not in the standard library and too large to ship in a hook; the
  rule above is fixed and small, and names what it does not cover.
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
line for each, with the helper's name as the app gives it: `allow` and `deny` lines mean the
gate works; `none … bare-name` lines mean the app sends the bare name, and the gate stays
silent until that is decided with this evidence. A claim cited by DOI shows the redirect: one
line for `doi.org`, then one for the publisher's host.

## Measured in the app (2026-12-16)

The owner's check, then a sweep of 82 DOIs (one for each prefix and journal of the bank at
1321b56; the counts are in PR #590), by `clinical-cme:cme-checker` and
`clinical-cme:cme-author-claims` in a cloud session started from the Claude app:

- **The gate works.** The input names the helper by its plugin-scoped name; every listed host was
  `allow`, every other address `deny` with its reason, no `bare-name` line. The parser was also
  compared with the WHATWG URL parser on addresses built round the host's boundary (PR #590):
  none of the 30,779 it allows names another host.
- **The app asks all the same.** The learner was asked to approve each new site a helper fetched,
  including sites the gate had allowed, and also when the address was written in the helper's
  brief. The prompt offers "Allow once", "Always for this site" and "Deny"; once the learner had
  approved `who.int`, a new page of it was not asked about again. A `PreToolUse` allow does not
  reach that approval, so #555 is not fixed in the app by the gate alone: the learner approves
  each source site once. Whether that approval lasts beyond the chat is not yet known.
- **A cross-host redirect is not handed back.** WebFetch answers `SITE_BLOCKED` ("may not leave
  doi.org"), with no address, for most DOIs, and once named the next host
  (`jama.jamanetwork.com`, now listed). So in the app `doi.org` reads almost nothing: the routes
  (`checker_rules.md` §2) try PubMed by DOI first (`?term=<DOI>`, one host).
- **Two other routes read nothing.** Europe PMC's site needs JavaScript (its API, on
  `www.ebi.ac.uk`, is now route 2 and listed), and Elsevier's `linkinghub` page redirects by
  script (route 3 names `sciencedirect.com/science/article/pii/<PII>`).
- WebFetch's shared cap on a site (`RATE_LIMIT_EXCEEDED`) hit doi.org and PubMed when many
  fetches ran at once.
