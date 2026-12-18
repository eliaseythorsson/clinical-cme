# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The network log: which websites a job asked for, and how each answered (issue #670)."""

import datetime as dt
import json
import os
import re
import urllib.parse

from .store import _RUN, NEUTRAL, commit, step_now
from .utilities import die, iso, parse_date, today_from
from .websites import host_entry, websites_entries, websites_list_path
from .work import EARLIER_DIR, KEPT_DIR, PUBLISH_DIR, STEPS_DIR, current_ledger, job

# ---------------------------------------------------------------- the network log (issue #670)
#
# Every fetch of a job (the examiner's and the helpers') may end in a site the learner's account
# does not allow ("Allowed websites", ADR 0038) or in an approval asked of the learner. Each
# fetch is one JSON line appended to `network.jsonl` in the work folder or in a folder of it a
# helper writes into (NETWORK_FILE): the site's host and how it answered, never a path, a query
# or a word of a page. The steps that end a job's parts (`save`, `close`, `finish-prepare`,
# `finish-backfill`, `review`, `network --add`) take those lines into the ledger's `network.log`
# (take_network): each file is moved to <work>/steps/network-<token>.jsonl, so a step run again,
# or applied again by a rebase, reads the same lines, and the step's token on each row keeps
# a step from being counted twice. So the log merges across devices as the rest of the ledger
# does: rows are only appended, by steps, and a rebase applies each step once.
#
# The site to add (`site`) follows how an entry of "Allowed websites" matches, as measured
# (ADR 0038): exactly the host written, and `*.name` covers the hosts under `name`, not `name`
# itself. So a host is never cut to its registrable domain (`nih.gov` would not open
# `pmc.ncbi.nlm.nih.gov`): it is the plugin's list entry that covers it (`*.name` for a host
# under a tree of `hooks/allowed_websites.txt`), else the host as written.
#
# Suggesting (network_due): only at the close and at a progress review, never during a round.
# A site is suggested when it was refused by the account (`not_allowed`) or needed an approval
# more than once (NETWORK_TIMES) since it last answered without one, and the learner has not
# declined it (`network --decline`). The suggestion comes when at least one such site was not in
# the last one, at most once every NETWORK_PERIOD_DAYS at a close (a review: once a day), never
# while the learner declined the websites' setup (`config.websites_reminder` false).

NETWORK_FILE = "network.jsonl"  # in the work folder, or a folder of it: one fetch a line
NETWORK_ROWS_MAX = 200  # rows the ledger keeps, the latest
NETWORK_DAYS = 180  # rows older than this go
NETWORK_TIMES = 2  # a site suggested once refused or asked approval for this often
NETWORK_PERIOD_DAYS = 7  # at a close, at most one suggestion in this many days (owner's choice)
NETWORK_LINES_MAX = 2000  # lines read from one step's files
NETWORK_ROW = ("step", "date", "round", "who", "phase", "tool", "host", "outcome", "n")
WHO = ("examiner", "author", "checker", "tag_checker", "other")
PHASES = ("round", "prepare", "review", "backfill", "other")
TOOLS = ("web_fetch", "shell", "artifact", "other")
OUTCOMES = ("ok", "not_allowed", "approval", "refused", "failed")
WANTED = ("not_allowed", "approval")  # what adding the site to Allowed websites would spare
# the first line of scripts/fetch_source.py: `<outcome>: <host> …` (ADR 0038); `no gate:` and
# `not written:` are decided before any request, so they are no fetch
READER_LINE = re.compile(r"^(read|not allowed|refused|not reached):\s+(\S+)")
READER_OUTCOME = {
    "read": "ok",
    "not allowed": "not_allowed",
    "refused": "refused",
    "not reached": "failed",
}
SKIP_DIRS = (STEPS_DIR, PUBLISH_DIR, KEPT_DIR, EARLIER_DIR)


def fetch_host(value):
    """The host of an address or a bare host name, in lower case, or None (no host name: an IP
    address, a tree, a single label)."""
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        return None
    text = value.strip()
    if "://" in text:
        try:
            parts = urllib.parse.urlsplit(text)
        except ValueError:
            return None
        if parts.scheme.lower() not in ("http", "https"):
            return None
        text = parts.hostname or ""
    text = text.lower().rstrip(".")
    if text.startswith(("*", ".")):
        return None
    return host_entry(text)


def _choice(value, allowed, default):
    value = value.strip().lower().replace(" ", "_") if isinstance(value, str) else ""
    return value if value in allowed else default


def fetch_row(obj, phase):
    """(who, phase, tool, host, outcome) of one line, or None when it names no host or no
    outcome. A line holds `host` (or `url`, of which only the host is kept) and `outcome`, or the
    reader's first line as `line`; `who`, `tool` and `phase` are optional."""
    if not isinstance(obj, dict):
        return None
    tool, outcome, host = obj.get("tool"), obj.get("outcome"), None
    m = READER_LINE.match(obj["line"].strip()) if isinstance(obj.get("line"), str) else None
    if m:
        host, outcome = fetch_host(m.group(2)), READER_OUTCOME[m.group(1)]
        tool = tool or "shell"
    else:
        host = fetch_host(obj.get("host")) or fetch_host(obj.get("url"))
        outcome = _choice(outcome, OUTCOMES, None)
    if not host or not outcome:
        return None
    return (
        _choice(obj.get("who"), WHO, "other"),
        _choice(obj.get("phase"), PHASES, phase),
        _choice(tool, TOOLS, "other"),
        host,
        outcome,
    )


def read_lines(texts, phase):
    """({(who, phase, tool, host, outcome): count}, lines skipped) of the given texts, in the
    order first met."""
    rows, skipped, seen = {}, 0, 0
    for text in texts:
        for line in text.splitlines():
            if not line.strip():
                continue
            seen += 1
            if seen > NETWORK_LINES_MAX:
                skipped += 1
                continue
            try:
                row = fetch_row(json.loads(line), phase)
            except ValueError:
                row = None
            if row is None:
                skipped += 1
            else:
                rows[row] = rows.get(row, 0) + 1
    return rows, skipped


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def work_logs(work):
    """The network files a job's helpers and the examiner wrote: the work folder's and those in a
    folder of it (not the engine's own folders)."""
    out = []
    top = os.path.join(work, NETWORK_FILE)
    if os.path.isfile(top):
        out.append(top)
    try:
        names = sorted(os.listdir(work))
    except OSError:
        names = []
    for name in names:
        path = os.path.join(work, name, NETWORK_FILE)
        if name not in SKIP_DIRS and not name.startswith(".") and os.path.isfile(path):
            out.append(path)
    return out


def step_lines(work, info, given=None):
    """(the step's token, the texts of its network lines). The first run of a step moves the job's
    network files (or copies the file `given`) into <work>/steps/network-<token>.jsonl; a run
    again, or a rebase applying the step again, reads that file and takes nothing new."""
    step = step_now(info)
    if step is None:
        return None, []
    token = step["token"]
    kept = os.path.join(work, STEPS_DIR, "network-%s.jsonl" % token)
    if os.path.isfile(kept):
        return token, [_read(kept)]
    if _RUN["replaying"]:
        return token, []
    texts = []
    if given:
        texts.append(_read(given))
    else:
        for path in work_logs(work):
            moving = path + ".taken"
            try:  # a helper still writing starts a new file
                os.replace(path, moving)
            except OSError:
                continue
            texts.append(_read(moving))
            os.remove(moving)
    os.makedirs(os.path.dirname(kept), exist_ok=True)
    with open(kept, "w", encoding="utf-8") as fh:
        fh.write("".join(t if t.endswith("\n") or not t else t + "\n" for t in texts))
    return token, texts


def network_of(st):
    """The ledger's `network` record, made when absent: `log` (rows of NETWORK_ROW), `declined`
    (sites the learner will not add) and `suggested` (the last suggestion: `on`, `sites`)."""
    net = st.get("network")
    if not isinstance(net, dict):
        net = st["network"] = {}
    if not isinstance(net.get("log"), list):
        net["log"] = []
    if not isinstance(net.get("declined"), list):
        net["declined"] = []
    return net


def take_network(work, info, st, today, phase, round_id=None, given=None):
    """The job's network lines into the ledger as rows of this step (see the section's head).
    Returns what the command prints as `network_log` (`rows`, `skipped`), or None when there was
    nothing to take."""
    token, texts = step_lines(work, info, given)
    if token is None or not any(t.strip() for t in texts):
        return None
    counts, skipped = read_lines(texts, phase)
    net = network_of(st)
    if any(isinstance(r, list) and r and r[0] == token for r in net["log"]):
        return {"rows": 0, "skipped": skipped}  # this step's rows are in already
    for (who, ph, tool, host, outcome), n in counts.items():
        net["log"].append([token, iso(today), round_id, who, ph, tool, host, outcome, n])
    cut = iso(today - dt.timedelta(days=NETWORK_DAYS))
    net["log"] = [r for r in net["log"] if _row(r) and _row(r)["date"] >= cut][-NETWORK_ROWS_MAX:]
    return {"rows": len(counts), "skipped": skipped}


def _row(r):
    if not isinstance(r, list) or len(r) != len(NETWORK_ROW):
        return None
    row = dict(zip(NETWORK_ROW, r))
    if not isinstance(row["host"], str) or not isinstance(row["date"], str):
        return None
    if not isinstance(row["n"], int) or isinstance(row["n"], bool) or row["n"] < 1:
        return None
    return row


def site_of(host, entries):
    """The entry a learner adds to "Allowed websites" for `host` (see the section's head)."""
    entries = entries or []
    if host in entries:
        return host
    for entry in entries:
        if entry and entry.startswith("*.") and host.endswith(entry[1:]):
            return entry
    return host


def network_sites(st, entries):
    """{site: counts of each outcome, `last` (the date), `waits` (refusals and approvals since
    it last answered without one)}, the rows in the order they were added."""
    out = {}
    for r in (st.get("network") or {}).get("log") or []:
        row = _row(r)
        if not row:
            continue
        site = site_of(row["host"], entries)
        s = out.setdefault(site, dict({k: 0 for k in OUTCOMES}, waits=0, last=None))
        if row["outcome"] in s:
            s[row["outcome"]] += row["n"]
        s["last"] = max(s["last"] or "", row["date"])
        if row["outcome"] == "ok":
            s["waits"] = 0
        elif row["outcome"] in WANTED:
            s["waits"] += row["n"]
    return out


def network_wanted(st, entries):
    """The sites to suggest now, sorted: refused or asked approval for NETWORK_TIMES times since
    they last answered without one, and not declined."""
    declined = set((st.get("network") or {}).get("declined") or [])
    return sorted(
        site
        for site, s in network_sites(st, entries).items()
        if s["waits"] >= NETWORK_TIMES and site not in declined
    )


def suggestion_line(sites):
    if len(sites) == 1:
        return (
            "This site needed an approval or was refused more than once in your recent rounds; "
            "adding it under Settings > Capabilities > Allowed websites would cut the waits:"
        )
    return (
        "These %d sites needed an approval or were refused more than once in your recent rounds; "
        "adding them under Settings > Capabilities > Allowed websites, one at a time, would cut "
        "the waits:" % len(sites)
    )


def network_due(st, today, review=False, entries=None):
    """The suggestion due now ({"line", "sites"}), or None (see the section's head). `review`:
    at a progress review, where the period is one day."""
    if (st.get("config") or {}).get("websites_reminder") is False:
        return None
    if entries is None:
        entries = websites_entries(websites_list_path())
    sites = network_wanted(st, entries)
    last = (st.get("network") or {}).get("suggested") or {}
    told = set(last.get("sites") or []) if isinstance(last, dict) else set()
    if not sites or not [s for s in sites if s not in told]:
        return None
    on = parse_date(last.get("on")) if isinstance(last, dict) and last.get("on") else None
    if on and (today - on).days < (1 if review else NETWORK_PERIOD_DAYS):
        return None
    return {"line": suggestion_line(sites), "sites": sites}


def suggest_network(st, today, review=False):
    """The suggestion due now, noted in the ledger as made (`network.suggested`), or None."""
    due = network_due(st, today, review)
    if due:
        network_of(st)["suggested"] = {"on": iso(today), "sites": list(due["sites"])}
    return due


def cmd_network(args):
    """`--add [F]`: the job's network lines (or the file F) into the ledger (take_network).
    `--decline S`: sites (comma-separated) the learner will not add, never suggested again.
    Alone: the log summed up per site, writing nothing."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    entries = websites_entries(websites_list_path())
    if args.add is None and not args.decline:
        net = st.get("network") or {}
        print(
            json.dumps(
                {
                    "ok": True,
                    "rows": len(net.get("log") or []),
                    "sites": network_sites(st, entries),
                    "wanted": network_wanted(st, entries),
                    "due": network_due(st, today, entries=entries),
                    "declined": net.get("declined") or [],
                    "suggested": net.get("suggested"),
                },
                ensure_ascii=False,
            )
        )
        return
    declined = []
    for name in (args.decline or "").split(","):
        if not name.strip():
            continue
        site = host_entry(name)
        if not site:
            die("network --decline: %r is no host name" % name.strip())
        declined.append(site)
    if args.add and not os.path.isfile(args.add):
        die("network --add: no file %s" % args.add)
    taken = None
    if args.add is not None:
        taken = take_network(work, info, st, today, "other", given=args.add or None)
    net = network_of(st)
    for site in declined:
        if site not in net["declined"]:
            net["declined"].append(site)

    def report():
        return {
            "ok": True,
            "gen": st["gen"],
            "network_log": taken or {"rows": 0, "skipped": 0},
            "declined": net["declined"],
            "wanted": network_wanted(st, entries),
        }

    commit(work, info, report, st, today, NEUTRAL)
