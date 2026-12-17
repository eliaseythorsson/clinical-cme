# SPDX-License-Identifier: MIT
"""Which of the plugin's websites this account's shell may reach (issue #596, ADR 0038).
Python 3.8+, standard library only.

    python3 check_sites.py [--json]

The setup asks a learner to add some forty websites, one at a time, under "Allowed websites"
(Settings > Capabilities on claude.ai). One typo or one entry left out must be found in
seconds and named, without the learner comparing two lists. This check names it.

The list read is `hooks/allowed_websites.txt` (the entries exactly as a learner adds them,
issue #593); until that file ships, the gate's own `hooks/fetch_hosts.txt`, each entry checked
as written. One entry per line, `#` starts a comment. An entry `*.name` (or the gate's `.name`)
is a tree: it is checked through one known host under it, written beside it as
`# check: <host>`; a tree without one is `not checked`.

For each entry, one request for the front page of its host (`HEAD https://<host>/`, no body
read, no cookie, no credential, a User-Agent that names the plugin, no redirect followed):

- **any answer from the site, whatever its status, means the account allows the host**;
- the proxy's refusal of the host (a tunnel refused with 403 or 407) means it is **missing**;
- no answer at all (a dead line, a name that does not resolve, a site too slow) is
  **no answer**: reported apart, never counted as missing;
- a host the gate does not read (`judge` against the shipped list), or a tree with no host to
  check, is **not checked**: nothing is requested.

Several hosts at once (`WORKERS` threads), each within `WAIT` seconds and the whole check
within `DEADLINE`; a host still waiting then is `no answer`. Printed: one line per host that is
missing, then one per host with no answer or not checked, then one summary line:

    websites: 41 of 41 allowed
    websites: 38 of 41 allowed; missing: www.who.int, kdigo.org, uroweb.org

A shell with no proxy (a terminal on a Mac) reaches every host or none: there the summary says
that the check found no restriction, not that the setup is done. Only host names and outcomes
are ever printed: never a page, a path or the words of a fault.

`--json`, for the engine: `{"listed": n, "allowed": n, "missing": [...], "no_answer": [...],
"not_checked": [...], "proxy": true|false, "list": "<hash>"}`. The hash is of the entries and
their check hosts, not of the comments: a comment changed keeps it, an entry changed does not.

Exit 0 when no host is missing, 4 when any is, 6 when the gate or the list cannot be read
(`no gate:`; nothing is requested), 2 for a bad argument. Never a traceback.
"""

import argparse
import hashlib
import http.client
import json
import os
import re
import signal
import stat
import sys
import threading
import time
import types
import urllib.error
import urllib.request

DEADLINE = 30  # seconds for the whole check
WAIT = 10  # seconds one host may take, never more than the check has left
WORKERS = 8  # hosts asked at once
LIST_NAMES = ("allowed_websites.txt", "fetch_hosts.txt")  # the first that exists is read
EXIT_ALL, EXIT_USAGE, EXIT_MISSING, EXIT_NO_GATE = 0, 2, 4, 6
ALLOWED, MISSING, NO_ANSWER, NOT_CHECKED = "allowed", "missing", "no answer", "not checked"
NO_PROXY = (
    "no proxy in this shell: the check found no restriction, which does not show that the setup"
    " is done"
)
CHECK = re.compile(r"\bcheck:\s*([A-Za-z0-9.-]+)")


def load_reader():
    """The shell reader (`fetch_source.py`, beside this file), loaded by its path and compiled
    in memory: its gate, its list and its User-Agent are the check's."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fetch_source.py")
    module = types.ModuleType("cme_fetch_source")
    module.__file__ = path
    with open(path, encoding="utf-8") as fh:  # no cache file beside it
        exec(compile(fh.read(), path, "exec"), module.__dict__)  # noqa: S102 - the plugin's own file
    return module


def list_path(hooks):
    """The list the check reads: the first of `LIST_NAMES` in the hooks folder."""
    for name in LIST_NAMES:
        path = os.path.join(hooks, name)
        if os.path.lexists(path):
            return path
    raise FileNotFoundError("no list of websites")


def read_list(path, limit):
    """The lines of a list file: a regular file of at most `limit` bytes of UTF-8, else raised."""
    if not stat.S_ISREG(os.stat(path).st_mode):  # never a pipe: reading could hang
        raise ValueError("list is not a regular file")
    with open(path, "rb") as fh:
        data = fh.read(limit + 1)
    if len(data) > limit:
        raise ValueError("list too large")
    return data.decode("utf-8").splitlines()


def entries_of(lines, gate):
    """[(entry as a learner writes it, or None when it is no host name; the host to ask, or
    None)] in the list's order. A plain entry is asked as written; a tree (`*.name`, `.name`)
    through the host its comment names (`check: <host>`), which must lie under it."""
    found = []
    for line in lines:
        body, _hash, comment = line.partition("#")
        entry = body.strip()
        if not entry:
            continue
        tree = entry.startswith("*.") or entry.startswith(".")
        name = gate.normalise_host(
            entry[2:] if entry.startswith("*.") else entry[1:] if tree else entry
        )
        if name is None or entry.endswith("."):
            found.append((None, None))
            continue
        if not tree:
            found.append((name, name))
            continue
        mark = CHECK.search(comment)
        host = gate.normalise_host(mark.group(1)) if mark else None
        if host is not None and not host.endswith("." + name):
            host = None  # a check host outside the tree checks nothing of it
        found.append(("*." + name, host))
    return found


def list_hash(entries):
    """A short hash of the entries and their check hosts: the comments do not change it."""
    text = "\n".join("%s %s" % (entry, host) for entry, host in entries)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def proxy_refused(error):
    """True for the proxy's refusal of a host: its tunnel refused with 403 or 407."""
    text = str(error)
    return bool(re.search(r"\b(403|407)\b", text)) and "unnel" in text


def ask(url, timeout, agent, no_redirect, proxies=None):
    """`allowed`, `missing` or `no answer` for one front page, asked with one HEAD and no body
    read. Any status from the site is an answer."""
    handlers = [no_redirect]
    if proxies is not None:
        handlers.append(urllib.request.ProxyHandler(proxies))
    opener = urllib.request.build_opener(*handlers)
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": agent})
    try:
        with opener.open(request, timeout=timeout):
            return ALLOWED
    except urllib.error.HTTPError as error:  # 3xx, 4xx, 5xx: the site answered
        error.close()
        return ALLOWED
    except (OSError, http.client.HTTPException, ValueError) as error:
        return MISSING if proxy_refused(error) else NO_ANSWER


def check(entries, gate, hosts, asker, deadline=DEADLINE, wait=WAIT):
    """[(entry, outcome)] in the list's order. Each host that the gate reads is asked once,
    `WORKERS` at a time; the whole within `deadline` seconds, after which a host still
    waiting is `no answer`."""
    end = time.monotonic() + deadline
    outcomes, todo, lock = {}, [], threading.Lock()
    for at, (_entry, host) in enumerate(entries):
        url = "https://%s/" % host if host else None
        if url is None or not gate.judge(url, hosts)[0]:
            outcomes[at] = NOT_CHECKED
        else:
            todo.append((at, url))

    def work():
        while True:
            with lock:
                if not todo:
                    return
                at, url = todo.pop(0)
            left = end - time.monotonic()
            if left <= 0:
                return
            try:
                outcome = asker(url, max(1.0, min(wait, left)))
            except Exception:  # an outcome, never a traceback
                outcome = NO_ANSWER
            with lock:
                outcomes[at] = outcome

    threads = [threading.Thread(target=work, daemon=True) for _ in range(WORKERS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(max(0.0, end - time.monotonic()))
    with lock:
        done = dict(outcomes)
    return [(entry, done.get(at, NO_ANSWER)) for at, (entry, _host) in enumerate(entries)]


def report(results, proxy, digest):
    """(lines to print, the JSON record) for the outcomes of a check."""

    def named(outcome):
        return [
            entry or "an entry that is no host name" for entry, got in results if got == outcome
        ]

    missing, silent, unchecked = named(MISSING), named(NO_ANSWER), named(NOT_CHECKED)
    allowed = sum(1 for _entry, got in results if got == ALLOWED)
    lines = ["missing: " + entry for entry in missing]
    lines += ["no answer: " + entry for entry in silent]
    lines += ["not checked: " + entry for entry in unchecked]
    summary = "websites: %d of %d allowed" % (allowed, len(results))
    for label, names in (("missing", missing), ("no answer", silent), ("not checked", unchecked)):
        if names:
            summary += "; %s: %s" % (label, ", ".join(names))
    if not proxy and not missing:
        summary += " (%s)" % NO_PROXY
    record = {
        "listed": len(results),
        "allowed": allowed,
        "missing": missing,
        "no_answer": silent,
        "not_checked": unchecked,
        "proxy": proxy,
        "list": digest,
    }
    return lines + [summary], record


def has_proxy(env):
    """True when this shell sends https through a proxy (the app's cloud does)."""
    return any(env.get(name) for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"))


def main(argv, stdout, env, asker=None):
    parser = argparse.ArgumentParser(prog="check_sites.py", description=__doc__.split("\n")[0])
    parser.add_argument("--json", action="store_true", help="one JSON record, for the engine")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return EXIT_USAGE
    try:
        reader = load_reader()
        gate = reader.load_gate()
        hosts = reader.load_hosts(gate)
        hooks = os.path.dirname(os.path.abspath(gate.__file__))
        entries = entries_of(read_list(list_path(hooks), gate.MAX_LIST), gate)
    except Exception:  # no gate, no list: nothing is requested
        stdout.write("no gate: the check works only inside the clinical-cme plugin\n")
        return EXIT_NO_GATE
    if asker is None:

        def asker(url, timeout):
            return ask(url, timeout, reader.AGENT, reader._NoRedirect)

    lines, record = report(check(entries, gate, hosts, asker), has_proxy(env), list_hash(entries))
    stdout.write(json.dumps(record) + "\n" if args.json else "\n".join(lines) + "\n")
    return EXIT_MISSING if record["missing"] else EXIT_ALL


if __name__ == "__main__":
    if hasattr(signal, "alarm"):  # the last resort: ended without a line, not on Windows
        signal.alarm(2 * DEADLINE)
    sys.exit(main(sys.argv[1:], sys.stdout, os.environ))
