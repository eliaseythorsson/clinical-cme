# SPDX-License-Identifier: MIT
"""The fetch gate: a `PreToolUse` hook that answers the web-permission request for the pages
the clinical-cme helpers read (issue #555). Python 3.8+, standard library only.

What it does, and nothing else:

- It speaks only for a `WebFetch` call made by one of the plugin's own fetching helpers
  (`HELPERS`; Claude Code names the helper in the hook input's `agent_type`).
  - The address's host is on the list: **allow**, so no prompt is shown.
  - Anything else: **deny** with a reason, so no prompt is shown either. The helper is told to
    mark the claim not verified and go on. The gate never asks.
- For every other call (the learner's own fetches, any other tool, any other agent) it prints
  nothing and exits 0: Claude Code's normal permission flow decides, as if the gate were absent.
- On any fault (input that is not the expected JSON, a missing or unreadable list, an exception)
  it also prints nothing and exits 0. Claude Code documents that as "no decision": the normal
  prompt appears. The gate has no path that exits with another code, so it can never block a
  call (exit code 2), and no fault can turn into an allow.

The list is `fetch_hosts.txt` beside this file. A learner's own additions are one file,
`fetch_hosts.txt` in the plugin's data folder (`CLAUDE_PLUGIN_DATA`, which Claude Code sets for
hook processes and keeps across plugin updates: `~/.claude/plugins/data/<plugin id>/`). Both
hold one host name per line. Nothing in the hook's input can name a list.

An entry matches its own name and any name under it at a dot (`nice.org.uk` matches
`www.nice.org.uk`, never `evil-nice.org.uk`).

The address is read by the strict rules below, not by a URL library: a lenient parser and the
program that later makes the request can disagree about which host an odd address names, and
the gate must never approve a host other than the one that is fetched. So the gate accepts only
addresses every parser reads the same way, and refuses the rest:

- printable ASCII only, no space, no backslash, at most `MAX_URL` characters;
- `https://` only;
- no user-info (`@` before the path);
- no port other than the default, 443;
- a host made of plain labels (letters, digits, inner hyphens) ending in a letters-only or
  punycode label: so no IP address in any spelling, no percent-escape, no bare word. A name
  with letters outside ASCII must be written in its punycode form (`xn--`), and is compared as
  written, never decoded;
- compared in lower case, one trailing dot dropped.

What the gate is not: a fence round the helper. A helper that can run shell commands can reach
the network without `WebFetch`, and the learner's file is trusted as the learner's. The gate
removes prompts for the listed hosts and refuses the rest; the helpers' briefs forbid the
other routes. A query string is not inspected: it can only go to a listed host, and the length
limit bounds it.

The log (`fetch_gate.log` in the data folder, when there is one) holds one line per decision:
time, decision, reason code, host, helper. Never a path or a query. It stops at `LOG_LIMIT`.
"""

import json
import os
import re
import sys
import time

PLUGIN = "clinical-cme"
# The plugin's agents whose tools include WebFetch (a test compares this with `agents/`).
HELPERS = frozenset({"cme-checker", "cme-author-claims"})

HOSTS_NAME = "fetch_hosts.txt"
LOG_NAME = "fetch_gate.log"
MAX_INPUT = 1024 * 1024  # bytes of hook input read; more than this is not a WebFetch call
MAX_URL = 2048
MAX_LIST = 256 * 1024  # bytes of a host list read
LOG_LIMIT = 512 * 1024

_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
_LAST_LABEL = re.compile(r"(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})\Z")
_PRINTABLE = re.compile(r"[\x21-\x7e]*\Z")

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
    return host, None


def listed(host, hosts):
    """True when `host` is an entry, or lies under an entry at a dot."""
    parts = host.split(".")
    return any(".".join(parts[i:]) in hosts for i in range(len(parts) - 1))


def judge(url, hosts):
    """(allowed, reason code, host or None) for one address."""
    host, fault = host_of(url)
    if fault:
        return False, fault, None
    if listed(host, hosts):
        return True, "listed", host
    return False, "not-listed", host


def read_hosts(path):
    """(the hosts of a list file, its lines that are not plain host names). `#` starts a
    comment. Raises when the file cannot be read as UTF-8 text."""
    with open(path, "rb") as fh:
        data = fh.read(MAX_LIST + 1)
    if len(data) > MAX_LIST:
        raise ValueError("host list too large")
    hosts, bad = set(), []
    for line in data.decode("utf-8").splitlines():
        entry = line.split("#", 1)[0].strip()
        if not entry:
            continue
        host = normalise_host(entry)
        # an entry is written in plain form already: no trailing dot, no scheme, no wildcard
        if host is None or entry.endswith("."):
            bad.append(entry)
        else:
            hosts.add(host)
    return frozenset(hosts), bad


def is_helper(agent_type):
    """True for the plugin's fetching helpers, by scoped name (`clinical-cme:cme-checker`) or
    bare name (`cme-checker`): the documentation does not say which of the two a hook sees."""
    if not isinstance(agent_type, str):
        return False
    prefix = PLUGIN + ":"
    name = agent_type[len(prefix) :] if agent_type.startswith(prefix) else agent_type
    return name in HELPERS


def decide(payload, hosts):
    """None (no decision), or ("allow" | "deny", reason) for one hook input."""
    if not isinstance(payload, dict):
        return None
    if payload.get("hook_event_name") != "PreToolUse" or payload.get("tool_name") != "WebFetch":
        return None
    if not is_helper(payload.get("agent_type")):
        return None
    tool_input = payload.get("tool_input")
    url = tool_input.get("url") if isinstance(tool_input, dict) else None
    allowed, code, host = judge(url, hosts)
    if allowed:
        return "allow", "clinical-cme fetch gate: %s is on the list of source hosts" % host
    # every code but "not-listed" has its sentence in WHY, and none of them names the address
    why = WHY.get(code, "the host %s is not on the plugin's list of source hosts" % host)
    return "deny", REFUSAL % why


def _log(folder, kind, payload, hosts):
    """One line for a decision; any failure here is ignored."""
    try:
        path = os.path.join(folder, LOG_NAME)
        if os.path.exists(path) and os.path.getsize(path) >= LOG_LIMIT:
            return
        tool_input = payload.get("tool_input")
        url = tool_input.get("url") if isinstance(tool_input, dict) else None
        _allowed, code, host = judge(url, hosts)
        line = "\t".join(
            [
                time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                kind,
                code,
                host or "-",
                re.sub(r"[^A-Za-z0-9:_-]", "?", str(payload.get("agent_type")))[:80],
            ]
        )
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:  # the log must never change a decision
        return


def _data_folder(env):
    folder = env.get("CLAUDE_PLUGIN_DATA")
    return folder if isinstance(folder, str) and folder and os.path.isdir(folder) else None


def _run(stdin, stdout, env):
    data = stdin.read(MAX_INPUT + 1)
    if len(data) > MAX_INPUT:
        return
    payload = json.loads(data.decode("utf-8"))
    # cheap exits first, so that calls the gate has no say in cost no file read
    if decide(payload, frozenset()) is None:
        return
    hosts, _bad = read_hosts(os.path.join(os.path.dirname(os.path.abspath(__file__)), HOSTS_NAME))
    folder = _data_folder(env)
    if folder:
        try:
            mine, _bad = read_hosts(os.path.join(folder, HOSTS_NAME))
            hosts = hosts | mine
        except (OSError, ValueError):
            pass  # no file of additions, or one that cannot be read: the shipped list holds
    decision = decide(payload, hosts)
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
        _log(folder, kind, payload, hosts)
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
