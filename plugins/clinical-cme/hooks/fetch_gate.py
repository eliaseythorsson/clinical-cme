# SPDX-License-Identifier: MIT
"""The fetch gate: a `PreToolUse` hook that answers the web-permission request for the pages
the clinical-cme helpers read (issue #555, ADR 0037). Python 3.8+, standard library only.

Since #601 no helper of the plugin has `WebFetch` (`HELPERS` is empty): the helpers read pages
with the shell reader, `scripts/fetch_source.py`, which judges every address by this file's
`judge` and list (ADR 0038). So the gate now decides no fetch, and its one live part is the
guard on its own files; the fetch decision below stays for a fetching helper added later.

What it does, and nothing else:

- **`WebFetch`, called by one of the plugin's fetching helpers** (`HELPERS`, by their
  plugin-scoped name, `clinical-cme:cme-checker`: what Claude Code gives as the agent type of a
  plugin's agent, and a name no user's or project's agent can carry):
  - the address's host is on a list: **allow**, so no prompt is shown;
  - anything else: **deny** with a reason, so no prompt is shown either. The helper is told to
    mark the claim not verified and go on. The gate never asks.
- **`Write`, `Edit` or `Bash`, called by one of the plugin's agents**, on the gate's own files
  (the lists, the log, the plugin's folder and its data folder): **deny**. So a helper misled by
  a page cannot add a host for later sessions. For `Bash` this is a match on the command's
  text: a help, not a wall. Every other such call: nothing.
- **Every other call** (the learner's own, any other tool, any other agent, a helper's bare name
  such as `cme-checker`): it prints nothing and exits 0. Claude Code's normal permission flow
  decides, as if the gate were absent.
- **Any fault** (input that is not the expected JSON, a missing or unreadable list, an
  exception): it also prints nothing and exits 0, which Claude Code documents as "no decision":
  the normal prompt appears. The gate has no path that exits with another code, so it can never
  block a call (exit code 2), and no fault can turn into an allow.

The lists. The shipped one is `fetch_hosts.txt` beside this file. A learner's own is one file,
`fetch_hosts.txt` in the plugin's data folder (`CLAUDE_PLUGIN_DATA`, which Claude Code sets for
hook processes and keeps across plugin updates: `~/.claude/plugins/data/<plugin id>/`). Nothing
in the hook's input can name a list.

- An entry is a plain host name and covers that name and `www.` + that name
  (`nice.org.uk`: also `www.nice.org.uk`; never `x.nice.org.uk`, never `evil-nice.org.uk`).
- In the shipped list a leading dot marks a tree, the name and every name under it. A learner's
  file cannot hold one.
- No list can hold a registry's own name (`co.uk`, `eu.com`) or a name on or under a host where
  anyone can publish (`OPEN_HOSTS`): such a line adds nothing (`refused_entry`).

The address is read by the strict rules below, not by a URL library: a lenient parser and the
program that later makes the request can disagree about which host an odd address names, and
the gate must never approve a host other than the one that is fetched. So the gate accepts only
addresses every parser reads the same way, and refuses the rest:

- printable ASCII only, no space, no backslash, at most `MAX_URL` characters, of which at most
  `MAX_AFTER_HOST` after the host (path, query and fragment);
- `https://` only;
- no user-info (`@` before the path);
- no port other than the default, 443;
- a host made of plain labels (letters, digits, inner hyphens) ending in a letters-only or
  punycode label: so no IP address in any spelling, no percent-escape, no bare word. A name
  with letters outside ASCII must be written in its punycode form (`xn--`), and is compared as
  written, never decoded;
- compared in lower case, one trailing dot dropped.

What the gate is not: a fence round the helper. A helper that can run shell commands can reach
the network without `WebFetch`; the product's own permissions cover the shell, and the helpers'
briefs forbid the other routes. A redirect to another host is not followed by `WebFetch` (it
returns the new address, which is a new call, judged here on its own): the gate relies on that.
A query string is not inspected: it can only go to a listed host, `MAX_AFTER_HOST` at a time.

The log (`fetch_gate.log` in the data folder, when there is one) holds one line per decision:
time, decision, reason code, host, agent. `listed-own` marks a host allowed from the learner's
own file; `bare-name` a fetch by an agent with a helper's bare name (no decision); `bad-entry`
lines of the learner's file that were not read. Never a path or a query. It is the learner's
alone (mode 0600), never written through a link, and stops at `LOG_LIMIT`.
"""

import json
import os
import re
import stat
import sys
import time

PLUGIN = "clinical-cme"
# The plugin's agents whose tools include WebFetch (a test compares this with `agents/`): none
# since #601 (the owner's option A, 2026-12-21), as the helpers read pages with the shell reader
# (`scripts/fetch_source.py`, ADR 0038). The decision stays for a fetching helper added later.
HELPERS = frozenset()
# The tools the hook is registered for (hooks.json): WebFetch is decided, the other three are
# only guarded (a helper may not write the gate's files).
TOOLS = ("WebFetch", "Write", "Edit", "Bash")

HOSTS_NAME = "fetch_hosts.txt"
LOG_NAME = "fetch_gate.log"
MAX_INPUT = 1024 * 1024  # bytes of hook input read; more than this is not a call the gate reads
MAX_URL = 2048
MAX_AFTER_HOST = 512  # path, query and fragment together; the bank's longest has 123
MAX_LIST = 256 * 1024  # bytes of a host list read
LOG_LIMIT = 512 * 1024

_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
_LAST_LABEL = re.compile(r"(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})\Z")
_PRINTABLE = re.compile(r"[\x21-\x7e]*\Z")

# No list, the shipped one or a learner's, can hold these (`refused_entry`).
# General second levels under a country code: `co.uk`, `org.au`, `ac.jp` are registries, not sites.
REGISTRY_SECOND = frozenset(
    [
        "ac",
        "co",
        "com",
        "edu",
        "go",
        "gob",
        "gouv",
        "gov",
        "gv",
        "mil",
        "ne",
        "net",
        "nhs",
        "nom",
        "or",
        "org",
        "sch",
    ]
)
# Private registries that sell names under themselves.
REGISTRIES = frozenset(["eu.com", "uk.com", "us.com", "de.com", "gb.net", "uk.net", "co.com"])
# Hosts where anyone can publish text: an entry on or under one adds nothing. Not complete.
OPEN_HOSTS = (
    "academia.edu",
    "akamaihd.net",
    "amazonaws.com",
    "archive.org",
    "archive.ph",
    "arxiv.org",
    "azureedge.net",
    "biorxiv.org",
    "blogspot.com",
    "cloudfront.net",
    "dropbox.com",
    "facebook.com",
    "fandom.com",
    "fastly.net",
    "figshare.com",
    "github.com",
    "github.io",
    "githubusercontent.com",
    "gitlab.com",
    "gitlab.io",
    "google.com",
    "googleusercontent.com",
    "jsdelivr.net",
    "medium.com",
    "medrxiv.org",
    "netlify.app",
    "osf.io",
    "pages.dev",
    "pastebin.com",
    "preprints.org",
    "quora.com",
    "reddit.com",
    "researchgate.net",
    "researchsquare.com",
    "scribd.com",
    "sharepoint.com",
    "slideshare.net",
    "ssrn.com",
    "stackexchange.com",
    "substack.com",
    "translate.goog",
    "twitter.com",
    "unpkg.com",
    "vercel.app",
    "web.app",
    "wikimedia.org",
    "wikipedia.org",
    "windows.net",
    "wordpress.com",
    "x.com",
    "youtube.com",
    "zenodo.org",
)

REFUSAL = (
    "clinical-cme fetch gate: %s, so this page is not fetched. Do not try another address, "
    "a mirror, a cached copy or a shell fetch for it: give the claim the verdict for a page "
    "that could not be read (not verified), note the host, and go on with the rest."
)
WHY = {
    "no-address": "the call names no address",
    "length": "the address is longer than the gate reads",
    "characters": "the address holds a character the gate does not read (a space, a backslash "
    "or a character outside plain ASCII)",
    "scheme": "the address does not begin with https://",
    "userinfo": "the address carries a user name before the host",
    "port": "the address names a port",
    "host": "the address's host is not a plain host name",
}
GUARDED = (
    "clinical-cme fetch gate: a helper does not write, change or read through the shell the "
    "gate's own files (its lists of hosts, its log, the plugin's folders). Write only into the "
    "folders your brief names, and go on with your work."
)


def normalise_host(text):
    """The host name in the one form the gate compares (lower case, one trailing dot dropped),
    or None when `text` is not a plain host name of at least two labels."""
    if not isinstance(text, str) or not text or len(text) > 254:
        return None
    host = text.lower()
    if host.endswith("."):
        host = host[:-1]
    if not host or len(host) > 253:
        return None
    labels = host.split(".")
    if len(labels) < 2:
        return None
    if not all(_LABEL.match(label) for label in labels):
        return None
    if not _LAST_LABEL.match(labels[-1]):
        return None
    return host


def host_of(url):
    """(host, None) for an address the gate reads, else (None, reason code)."""
    if not isinstance(url, str):
        return None, "no-address"
    if len(url) > MAX_URL:
        return None, "length"
    if not _PRINTABLE.match(url) or "\\" in url:
        return None, "characters"
    if url[:8].lower() != "https://":
        return None, "scheme"
    authority = re.split(r"[/?#]", url[8:], maxsplit=1)[0]
    if "@" in authority:
        return None, "userinfo"
    if authority.startswith("["):
        return None, "host"
    name, colon, port = authority.partition(":")
    if colon and port != "443":
        return None, "port"
    host = normalise_host(name)
    if host is None:
        return None, "host"
    if len(url) - 8 - len(authority) > MAX_AFTER_HOST:
        return None, "length"
    return host, None


def refused_entry(host):
    """True for a name no list may hold: a registry's own name, or a name on or under a host
    where anyone can publish."""
    labels = host.split(".")
    if len(labels) == 2 and len(labels[1]) == 2 and labels[0] in REGISTRY_SECOND:
        return True
    if host in REGISTRIES:
        return True
    return any(host == name or host.endswith("." + name) for name in OPEN_HOSTS)


def hosts_of(entries, own=False):
    """((names, trees), the entries not read) for a list's entries as written. A name covers
    itself and `www.` + itself. An entry with a leading dot is a tree: the name and every name
    under it; a learner's own list (`own`) cannot hold one. An entry is written in plain form
    (no scheme, no wildcard, no trailing dot), and `refused_entry` holds for every list."""
    names, trees, bad = set(), set(), []
    for entry in entries:
        tree = isinstance(entry, str) and entry.startswith(".")
        name = entry[1:] if tree else entry
        host = normalise_host(name)
        if host is None or name.endswith(".") or (tree and own) or refused_entry(host):
            bad.append(entry)
        elif tree:
            trees.add(host)
        else:
            names.add(host)
    return (frozenset(names), frozenset(trees)), bad


def listed(host, hosts):
    """True when `host` is a listed name, `www.` + a listed name, or on or under a tree."""
    names, trees = hosts
    parts = host.split(".")
    if len(parts) < 2:
        return False
    if host in names or (parts[0] == "www" and len(parts) > 2 and host[4:] in names):
        return True
    return any(".".join(parts[i:]) in trees for i in range(len(parts) - 1))


def judge(url, hosts, own=None):
    """(allowed, reason code, host or None) for one address: `listed` from the shipped list,
    `listed-own` from the learner's own."""
    host, fault = host_of(url)
    if fault:
        return False, fault, None
    if listed(host, hosts):
        return True, "listed", host
    if own is not None and listed(host, own):
        return True, "listed-own", host
    return False, "not-listed", host


def read_hosts(path, own=False):
    """(hosts, the lines not read) of a list file, as `hosts_of` reads its entries. `#` starts a
    comment. Raises when the path is not a regular file of at most MAX_LIST bytes of UTF-8."""
    if not stat.S_ISREG(os.stat(path).st_mode):  # never a pipe or a device: reading could hang
        raise ValueError("host list is not a regular file")
    with open(path, "rb") as fh:
        data = fh.read(MAX_LIST + 1)
    if len(data) > MAX_LIST:
        raise ValueError("host list too large")
    lines = [line.split("#", 1)[0].strip() for line in data.decode("utf-8").splitlines()]
    return hosts_of([line for line in lines if line], own=own)


def is_helper(agent_type):
    """True for the plugin's fetching helpers, by their plugin-scoped name
    (`clinical-cme:cme-checker`): what Claude Code gives as the agent type of a plugin's agent,
    and a name no user's or project's agent can carry (theirs cannot hold a colon)."""
    return isinstance(agent_type, str) and agent_type in {PLUGIN + ":" + n for n in HELPERS}


def is_own_agent(agent_type):
    """True for any agent of this plugin (`clinical-cme:<name>`)."""
    prefix = PLUGIN + ":"
    return (
        isinstance(agent_type, str)
        and agent_type.startswith(prefix)
        and ":" not in agent_type[len(prefix) :]
        and len(agent_type) > len(prefix)
    )


def _inside(path, folder):
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:  # different drives
        return False


def _forms(path):
    """A path as written and with its links followed; nothing for what is not an absolute path."""
    if not isinstance(path, str) or not os.path.isabs(path):
        return []
    return [os.path.normpath(path), os.path.realpath(path)]


def guarded(tool, tool_input, places, cwd=None):
    """True when a Write, Edit or Bash call touches the gate's own files: a list of hosts or the
    log by name, wherever it is, or anything in `places` (the plugin's folder, its data folder).
    For Bash a text match on the command: the engine runs from the plugin's skill folder, so
    only the hooks folder, the data folder, the files' names and the variables that name the
    folders (`CLAUDE_PLUGIN_DATA`; `CLAUDE_PLUGIN_ROOT` with `hooks`) are matched."""
    if not isinstance(tool_input, dict):
        return False
    root, data = (tuple(places) + (None, None))[:2]
    root, data = _forms(root), _forms(data)
    if tool == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            return False
        text = command.lower().replace("\\", "/")
        if "fetch_hosts" in text or "fetch_gate" in text or "plugins/data" in text:
            return True
        # the variables that name the folders (issue #573), written in the command unexpanded
        if "claude_plugin_data" in text or ("claude_plugin_root" in text and "hooks" in text):
            return True
        marks = [os.path.join(form, "hooks") for form in root] + data
        return any(mark.lower().replace("\\", "/") in text for mark in marks)
    path = tool_input.get("file_path")
    if not isinstance(path, str) or not path:
        return False
    if os.path.basename(path).lower() in (HOSTS_NAME, LOG_NAME, "fetch_gate.py"):
        return True
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        base = cwd if isinstance(cwd, str) and os.path.isabs(cwd) else os.getcwd()
        path = os.path.join(base, path)
    return any(_inside(form, folder) for form in _forms(path) for folder in root + data)


def decide(payload, hosts, own=None, places=()):
    """None (no decision), or ("allow" | "deny", reason) for one hook input. Only a WebFetch call
    can be allowed; a Write, Edit or Bash call is refused or left alone."""
    if not isinstance(payload, dict) or payload.get("hook_event_name") != "PreToolUse":
        return None
    tool, agent = payload.get("tool_name"), payload.get("agent_type")
    tool_input = payload.get("tool_input")
    if tool in ("Write", "Edit", "Bash"):
        if is_own_agent(agent) and guarded(tool, tool_input, places, payload.get("cwd")):
            return "deny", GUARDED
        return None
    if tool != "WebFetch" or not is_helper(agent):
        return None
    url = tool_input.get("url") if isinstance(tool_input, dict) else None
    allowed, code, host = judge(url, hosts, own)
    if allowed:
        return "allow", "clinical-cme fetch gate: %s is on the list of source hosts" % host
    # every code but "not-listed" has its sentence in WHY, and none of them names the address
    why = WHY.get(code, "the host %s is not on the plugin's list of source hosts" % host)
    return "deny", REFUSAL % why


def _log(folder, kind, code, host, agent_type):
    """One line: time, decision, reason code, host, agent. Never through a link, never into a
    pipe, readable by the learner alone; any failure here is ignored."""
    try:
        path = os.path.join(folder, LOG_NAME)
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT
        flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(path, flags, 0o600)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size >= LOG_LIMIT:
                return
            line = "\t".join(
                [
                    time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    kind,
                    code,
                    host or "-",
                    re.sub(r"[^A-Za-z0-9:_-]", "?", str(agent_type))[:80],
                ]
            )
            os.write(fd, (line + "\n").encode("utf-8"))
        finally:
            os.close(fd)
    except Exception:  # the log must never change a decision
        return


def data_folder(env):
    """The plugin's data folder (`CLAUDE_PLUGIN_DATA`) when it is an absolute path of a folder."""
    folder = env.get("CLAUDE_PLUGIN_DATA")
    if isinstance(folder, str) and os.path.isabs(folder) and os.path.isdir(folder):
        return folder
    return None


def _run(stdin, stdout, env):
    data = stdin.read(MAX_INPUT + 1)
    if len(data) > MAX_INPUT:
        return
    payload = json.loads(data.decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("hook_event_name") != "PreToolUse":
        return
    tool, agent = payload.get("tool_name"), payload.get("agent_type")
    # cheap exits first, so that calls the gate has no say in cost no file read
    if tool not in TOOLS or not isinstance(agent, str):
        return
    folder = data_folder(env)
    if tool == "WebFetch" and agent in HELPERS:
        # the bare name: any agent can carry it, so no decision; noted for the owner's check
        if folder:
            _log(folder, "none", "bare-name", None, agent)
        return
    if not is_own_agent(agent):
        return
    here = os.path.dirname(os.path.abspath(__file__))
    hosts, own, code, host, bad = hosts_of([])[0], None, "guarded", None, []
    if tool == "WebFetch":
        if not is_helper(agent):
            return
        hosts, _unread = read_hosts(os.path.join(here, HOSTS_NAME))
        if folder:
            try:
                own, bad = read_hosts(os.path.join(folder, HOSTS_NAME), own=True)
            except (OSError, ValueError):
                own = None  # no file of additions, or one that cannot be read
        tool_input = payload.get("tool_input")
        url = tool_input.get("url") if isinstance(tool_input, dict) else None
        _allowed, code, host = judge(url, hosts, own)
    decision = decide(payload, hosts, own, places=(os.path.dirname(here), folder))
    if decision is None:
        return
    kind, reason = decision
    answer = json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": kind,
                "permissionDecisionReason": reason,
            }
        }
    )
    if folder:
        if bad:  # lines of the learner's file that were not read
            _log(folder, "note", "bad-entry", None, agent)
        _log(folder, kind, code, host, agent)
    stdout.write(answer + "\n")


def main(stdin, stdout, env):
    """Always 0. A fault prints nothing, which Claude Code reads as "no decision"."""
    try:
        _run(stdin, stdout, env)
    except BaseException:  # any fault must end as "no decision", never as a block
        return 0
    return 0


if __name__ == "__main__":
    main(sys.stdin.buffer, sys.stdout, os.environ)
    try:
        sys.stdout.flush()
    finally:
        os._exit(0)
