# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The network log: which websites a job asked for, and how each answered (issue #670)."""

import contextlib
import datetime as dt
import json
import os
import re
import urllib.parse

from .store import _RUN, NEUTRAL, commit, step_now
from .utilities import die, iso, parse_date, today_from
from .websites import host_entry, listed_entry, plugin_sites, websites_said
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
# Lines in a helper's folder `next/` are the next round's preparation (phase `prepare`, no round
# id) and in `backfill/` the backfill's, whichever step takes them (FOLDER_PHASE); lines in any
# other folder are the job's own, with its phase and its round's id. Taking them is
# best effort: a line too long, not JSON or nesting too deep is skipped and counted, and nothing
# in the files can stop the step.
#
# The site to add (`site`) follows how an entry of "Allowed websites" matches, as measured
# (ADR 0038): exactly the host written, and `*.name` covers the hosts under `name`, not `name`
# itself. So a host is never cut to its registrable domain (`nih.gov` would not open
# `pmc.ncbi.nlm.nih.gov`): it is the plugin's list entry that covers it (`*.name` for a host
# under a tree of `hooks/allowed_websites.txt`), else the host as written.
#
# Only a site on the plugin's own list (plugin_sites: `hooks/allowed_websites.txt`, else the
# gate's `fetch_hosts.txt`, read as `start` reads it for #598; none when neither is there) is
# ever named: the shell reader reads no other host, whatever the account allows, and a line a
# helper wrote after reading a page must not put a host of that page before the learner. Others
# are counted, never named.
#
# Suggesting (network_due): only at the close and at a progress review, never during a round.
# A site is suggested when it was refused by the account (`not_allowed`) more than once
# (NETWORK_TIMES) since it last answered, and the learner has not declined it
# (`network --decline`). An approval (`approval`) is logged and counted per site, never
# suggested for (issue #680): it is `WebFetch`'s prompt for the site, which "Allowed websites"
# does not silence (ADR 0038's table of the three controls), and the helpers fetched by
# `WebFetch` until #601 (since then they read with the shell reader), so adding the site would
# change nothing. The suggestion comes when at least one such site was not in
# the last one, at most once every NETWORK_PERIOD_DAYS at a close (a review: once a day), never
# while the learner declined the websites' setup (`config.websites_reminder` false), and never
# before a close has offered that setup, nor in the same message (websites.py, #599). The step
# that made it (`suggested.step`), run again, says it again.
#
# Found later (issue #733): the sites to add, by the same bar, are kept in the ledger as
# `network.wanted` whenever the log or the declined sites change (note_wanted), so the page
# lists them under "Websites to add"; `network` alone answers "which websites should I add?".

NETWORK_FILE = "network.jsonl"  # in the work folder, or a folder of it: one fetch a line
NETWORK_ROWS_MAX = 200  # rows the ledger keeps, the latest
NETWORK_DAYS = 180  # rows older than this go
NETWORK_TIMES = 2  # a site suggested once the account refused it this often
NETWORK_PERIOD_DAYS = 7  # at a close, at most one suggestion in this many days (owner's choice)
NETWORK_LINES_MAX = 2000  # lines read from one step's files
NETWORK_LINE_MAX = 2048  # characters of one line: a longer one is skipped unread
NETWORK_FILE_MAX = 1024 * 1024  # bytes read of one network file
FOLDER_PHASE = {"next": "prepare", "backfill": "backfill"}  # a helper's folder: its lines' phase
NETWORK_ROW = ("step", "date", "round", "who", "phase", "tool", "host", "outcome", "n")
# after them, only in a row whose lines gave them (#921): the characters of text the pages hold and
# those the reader printed of them (None: written to a file, `--out`), summed over the row's `n`
NETWORK_CHARS = ("page", "printed")
WHO = ("examiner", "author", "checker", "tag_checker", "other")
PHASES = ("round", "prepare", "review", "backfill", "other")
TOOLS = ("web_fetch", "shell", "artifact", "other")
OUTCOMES = ("ok", "not_allowed", "approval", "refused", "failed")
# what adding the site to Allowed websites would spare: the account's refusal alone, not
# `approval` (issue #680, see the section's head)
WANTED = ("not_allowed",)
# the first line of scripts/fetch_source.py: `<outcome>: <host> …` (ADR 0038); `no gate:` and
# `not written:` are decided before any request, so they are no fetch
READER_LINE = re.compile(r"^(read|not allowed|refused|not reached):\s+(\S+)")
# `read: <host> <type> <characters> … (cut at N) (to a file)`: what the page holds, what was printed
READER_CHARS = re.compile(r"^read:\s+\S+\s+\S+\s+([0-9]{1,9})(?![0-9])(.*)$")
READER_CUT = re.compile(r"\(cut at ([0-9]{1,9})\)")
READER_FILE = "(to a file)"
# with `--find` or `--section` (#927): the characters of the headings and sections printed; and a
# page read again from the reader's own copy, which is no fetch: only what it printed is counted
READER_PRINTED = re.compile(r"\(printed ([0-9]{1,9})\)")
READER_KEPT = "(kept)"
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


def fetch_chars(obj):
    """(the characters of text the page holds, those the reader printed or None when it printed
    none and wrote a file) of one line, or None when the line does not say: a page read by another
    tool, or none read."""
    line = obj.get("line") if isinstance(obj, dict) else None
    m = READER_CHARS.match(line.strip()) if isinstance(line, str) else None
    if not m:
        return None
    page, cut = int(m.group(1)), READER_CUT.search(m.group(2))
    if READER_FILE in m.group(2):
        return page, None
    printed = READER_PRINTED.search(m.group(2))
    if printed:
        return page, int(printed.group(1))
    return page, min(page, int(cut.group(1))) if cut else page


def is_kept(obj):
    """True for a line of a page read again from the reader's copy (`--keep`): no website was asked."""
    m = READER_CHARS.match(obj["line"].strip()) if isinstance(obj.get("line"), str) else None
    return bool(m) and READER_KEPT in m.group(2)


def page_text_lines(folder):
    """How many lines the network file of `folder` holds now (page_text's `before`)."""
    return len(_read(os.path.join(folder, NETWORK_FILE)).splitlines())


def page_text(folder, before=0):
    """How much page text the helpers that write into `folder` were given by now (#921): {"reads":
    pages read, "held": the characters they hold, "printed": those printed, "not_counted": reads
    without both figures, in neither sum}; None when no line says of a page read. A page looked at
    again from the reader's copy (is_kept) adds what was printed, and is no further read. `before`: the
    lines there when their job began, which are not theirs. Counts alone, no site."""
    lines = _read(os.path.join(folder, NETWORK_FILE)).splitlines()
    out = {"reads": 0, "held": 0, "printed": 0, "not_counted": 0}
    for line in lines[before if before <= len(lines) else 0 :][:NETWORK_LINES_MAX]:
        try:
            obj = json.loads(line) if len(line) <= NETWORK_LINE_MAX else None
            row = fetch_row(obj, "prepare")
        except Exception:  # noqa: BLE001 - as read_lines: a bad line is passed over
            continue
        if row is None or row[4] != "ok" or row[0] == "examiner":
            continue
        chars = fetch_chars(obj)
        if is_kept(obj):
            out["printed"] += chars[1] or 0
            continue
        out["reads"] += 1
        if chars is None or chars[1] is None:
            out["not_counted"] += 1
            continue
        out["held"] += chars[0]
        out["printed"] += chars[1]
    if not out["reads"] and not out["printed"]:
        return None
    if out["not_counted"] and out["not_counted"] == out["reads"]:  # nothing known: blank, not zero
        return {k: out[k] for k in ("reads", "not_counted")}
    return out if out["not_counted"] else {k: v for k, v in out.items() if k != "not_counted"}


def read_lines(sources, chars=None):
    """({(who, phase, tool, host, outcome, round): count}, lines skipped) of `sources`, each
    (text, phase, round id), in the order first met. A line that is too long, is not JSON, nests
    too deep or names no host or outcome is skipped and counted: nothing a line holds stops the
    step that takes it. `chars`, a dictionary given, is filled with the lines' characters
    (fetch_chars), summed: {the row's key: {whether the printed ones are known: [lines, page, printed]}}.
    A line of a page looked at again from the reader's copy (is_kept) is no fetch: it adds what was
    printed to the fetches of its row, and none when there are none."""
    rows, skipped, seen = {}, 0, 0
    for text, phase, round_id in sources:
        for line in text.splitlines():
            if not line.strip():
                continue
            seen += 1
            row = obj = None
            if seen <= NETWORK_LINES_MAX and len(line) <= NETWORK_LINE_MAX:
                try:
                    obj = json.loads(line)
                    row = fetch_row(obj, phase)
                except Exception:  # noqa: BLE001 - a helper's bad line (deep nesting too) is skipped
                    row = None
            if row is None:
                skipped += 1
            else:
                key = row + (round_id,)
                kept = is_kept(obj)
                if not kept:
                    rows[key] = rows.get(key, 0) + 1
                got = fetch_chars(obj) if chars is not None else None
                if got and kept:
                    n, page, printed = chars.setdefault(key, {}).get(True, (0, 0, 0))
                    chars[key][True] = (n, page, printed + (got[1] or 0))
                elif got:
                    known = got[1] is not None
                    n, page, printed = chars.setdefault(key, {}).get(known, (0, 0, 0))
                    chars[key][known] = (
                        n + 1,
                        page + got[0],
                        printed + got[1] if known else None,
                    )
    return rows, skipped


def _read(path):
    """A network file's text, its first NETWORK_FILE_MAX bytes at most ("" when unreadable)."""
    try:
        with open(path, "rb") as fh:
            return fh.read(NETWORK_FILE_MAX).decode("utf-8", errors="replace")
    except OSError:
        return ""


def work_logs(work):
    """[(the folder's name, "" for the work folder, path)] of the network files a job's helpers
    and the examiner wrote: the work folder's and those in a folder of it (not the engine's)."""
    out = []
    if os.path.isfile(os.path.join(work, NETWORK_FILE)):
        out.append(("", os.path.join(work, NETWORK_FILE)))
    try:
        names = sorted(os.listdir(work))
    except OSError:
        names = []
    for name in names:
        path = os.path.join(work, name, NETWORK_FILE)
        if name not in SKIP_DIRS and re.match(r"^[A-Za-z0-9_-]+$", name) and os.path.isfile(path):
            out.append((name, path))
    return out


def _kept(work, token, folder=""):
    return os.path.join(
        work, STEPS_DIR, "network-%s%s.jsonl" % (token, "." + folder if folder else "")
    )


def step_lines(work, info, given=None):
    """(the step's token, [(folder, text)] of its network lines). The first run of a step moves
    the job's network files (or copies the file `given`) into <work>/steps/, as
    network-<token>.jsonl (always written: the mark that the step took its lines) and
    network-<token>.<folder>.jsonl for a folder's; a run again, or a rebase applying the step
    again, reads those files and takes nothing new."""
    step = step_now(info)
    if step is None:
        return None, []
    token = step["token"]
    mark = _kept(work, token)
    if os.path.isfile(mark):
        out = [("", _read(mark))]
        prefix = "network-%s." % token
        for name in sorted(os.listdir(os.path.dirname(mark))):
            if (
                name.startswith(prefix)
                and name.endswith(".jsonl")
                and name != os.path.basename(mark)
            ):
                out.append(
                    (
                        name[len(prefix) : -len(".jsonl")],
                        _read(os.path.join(os.path.dirname(mark), name)),
                    )
                )
        return token, out
    if _RUN["replaying"]:
        return token, []
    found = [("", given)] if given else work_logs(work)
    out = []
    os.makedirs(os.path.dirname(mark), exist_ok=True)
    for folder, path in found:
        if given:
            text = _read(path)
        else:
            moving = path + ".taken"
            try:  # a helper still writing starts a new file
                os.replace(path, moving)
            except OSError:
                continue
            text = _read(moving)
            with contextlib.suppress(OSError):
                os.remove(moving)
        if folder:
            with open(_kept(work, token, folder), "w", encoding="utf-8") as fh:
                fh.write(text)
        out.append((folder, text))
    with open(mark, "w", encoding="utf-8") as fh:
        fh.write("".join(t for f, t in out if not f))
    return token, out


def _strings(value):
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def network_of(st):
    """The ledger's `network` record, made when absent and its parts repaired: `log` (rows of
    NETWORK_ROW), `declined` (sites the learner will not add), `wanted` (the sites to add, for
    the page: note_wanted) and `suggested` (the last suggestion: `on`, `sites`, `step`)."""
    net = st.get("network")
    if not isinstance(net, dict):
        net = st["network"] = {}
    if not isinstance(net.get("log"), list):
        net["log"] = []
    net["declined"] = _strings(net.get("declined"))
    if "suggested" in net and not isinstance(net["suggested"], dict):
        net.pop("suggested")
    return net


def take_network(work, info, st, today, phase, round_id=None, given=None):
    """The job's network lines into the ledger as rows of this step (see the section's head).
    Returns what the command prints as `network_log` (`rows`, `skipped`), or None when there was
    nothing to take. Best effort: whatever goes wrong here, the step that called it goes on and
    the ledger keeps its log as it was."""
    try:
        return _take(work, info, st, today, phase, round_id, given)
    except Exception:  # noqa: BLE001 - the log never stops a save (#670)
        return None


def _take(work, info, st, today, phase, round_id, given):
    token, found = step_lines(work, info, given)
    if token is None or not any(t.strip() for _, t in found):
        return None
    sources = [
        (text, FOLDER_PHASE.get(folder, phase), None if folder in FOLDER_PHASE else round_id)
        for folder, text in found
    ]
    chars = {}
    counts, skipped = read_lines(sources, chars)
    net = network_of(st)
    if any(isinstance(r, list) and r and r[0] == token for r in net["log"]):
        return {"rows": 0, "skipped": skipped}  # this step's rows are in already
    for key, n in counts.items():
        who, ph, tool, host, outcome, rid = key
        row = [token, iso(today), rid, who, ph, tool, host, outcome]
        for known in chars.get(key, {}).values():  # a row apart: its sums are of all its lines
            if known[0]:
                net["log"].append(row + list(known))
                n -= known[0]
        if n:
            net["log"].append(row + [n])
    cut = iso(today - dt.timedelta(days=NETWORK_DAYS))
    net["log"] = [r for r in net["log"] if _row(r) and _row(r)["date"] >= cut][-NETWORK_ROWS_MAX:]
    note_wanted(st)
    return {"rows": len(counts), "skipped": skipped}


def _row(r):
    if not isinstance(r, list) or len(r) not in (
        len(NETWORK_ROW),
        len(NETWORK_ROW + NETWORK_CHARS),
    ):
        return None
    row = dict(zip(NETWORK_ROW + NETWORK_CHARS, r))
    if any(
        row.get(k) is not None and (type(row[k]) is not int or row[k] < 0) for k in NETWORK_CHARS
    ):
        return None
    if not all(isinstance(row[k], str) for k in ("host", "date", "outcome")):
        return None
    if not isinstance(row["n"], int) or isinstance(row["n"], bool) or row["n"] < 1:
        return None
    return row


def site_of(host, entries):
    """The entry a learner adds to "Allowed websites" for `host` (see the section's head): as
    `start` names it (listed_entry, #598), else the host as written."""
    return listed_entry(host, entries or []) or host


def network_sites(st, entries):
    """{site: counts of each outcome, `last` (the date), `waits` (the account's refusals
    since it last answered), `listed` (on the plugin's list)}, the rows in the order they
    were added."""
    out = {}
    net = st.get("network") if isinstance(st.get("network"), dict) else {}
    for r in net.get("log") if isinstance(net.get("log"), list) else []:
        row = _row(r)
        if not row:
            continue
        site = site_of(row["host"], entries)
        s = out.setdefault(
            site,
            dict(
                {k: 0 for k in OUTCOMES},
                waits=0,
                last=None,
                listed=listed_entry(site, entries or []) is not None,
            ),
        )
        if row["outcome"] in OUTCOMES:
            s[row["outcome"]] += row["n"]
        s["last"] = max(s["last"] or "", row["date"])
        if row["outcome"] == "ok":
            s["waits"] = 0
        elif row["outcome"] in WANTED:
            s["waits"] += row["n"]
    return out


def network_wanted(st, entries):
    """The sites to suggest now, sorted: on the plugin's list (`entries`, plugin_sites: none when
    there is no list), refused by the account NETWORK_TIMES times since they last answered, and not
    declined (an approval never counts: issue #680). A site off the list is counted, never named."""
    net = st.get("network") if isinstance(st.get("network"), dict) else {}
    declined = set(_strings(net.get("declined")))
    return sorted(
        site
        for site, s in network_sites(st, entries).items()
        if s["listed"] and s["waits"] >= NETWORK_TIMES and site not in declined
    )


def note_wanted(st, entries=None):
    """The sites to add as of now kept in the ledger (`network.wanted`, issue #733), for the
    page's "Websites to add": the page file is made from the ledger alone, so the bar is applied
    here, whenever the log or the declined sites change (network_wanted: a site leaves once it
    answers or is declined). Not gated by `websites_reminder`: the page only lists, never asks."""
    net = network_of(st)
    net["wanted"] = network_wanted(st, plugin_sites() if entries is None else entries)
    return net["wanted"]


def suggestion_line(sites):
    if len(sites) == 1:
        return (
            "Your account's settings refused this site more than once in your recent rounds; "
            "adding it under Settings > Capabilities > Allowed websites would let it be read:"
        )
    return (
        "Your account's settings refused these %d sites more than once in your recent rounds; "
        "adding them under Settings > Capabilities > Allowed websites, one at a time, would let "
        "them be read:" % len(sites)
    )


def network_due(st, today, review=False, entries=None, token=None):
    """The suggestion due now ({"line", "sites"}), or None (see the section's head). `review`:
    at a progress review, where the period is one day. `token`: the step asking; the suggestion
    it made already (a close run again) is due again, as it was."""
    if not websites_said(st):  # declined, or no round closed yet (#599)
        return None
    net = st.get("network") if isinstance(st.get("network"), dict) else {}
    last = net.get("suggested") if isinstance(net.get("suggested"), dict) else {}
    told = _strings(last.get("sites"))
    if token and last.get("step") == token and told:
        return {"line": suggestion_line(told), "sites": told}
    if entries is None:
        entries = plugin_sites()
    sites = network_wanted(st, entries)
    if not sites or not [s for s in sites if s not in told]:
        return None
    on = parse_date(last["on"]) if isinstance(last.get("on"), str) else None
    if on and (today - on).days < (1 if review else NETWORK_PERIOD_DAYS):
        return None
    return {"line": suggestion_line(sites), "sites": sites}


def suggest_network(st, today, info=None, review=False):
    """The suggestion due now, noted in the ledger as made by this step (`network.suggested`), or
    None. Best effort, as take_network."""
    try:
        step = step_now(info) if info is not None else None
        token = step["token"] if step else None
        due = network_due(st, today, review, token=token)
        if due:
            network_of(st)["suggested"] = {
                "on": iso(today),
                "sites": list(due["sites"]),
                "step": token,
            }
        return due
    except Exception:  # noqa: BLE001 - the suggestion never stops a close (#670)
        return None


def cmd_network(args):
    """`--add [F]`: the job's network lines (or the file F) into the ledger (take_network).
    `--decline S`: sites (comma-separated) the learner will not add, never suggested again.
    Alone: the log summed up per site, writing nothing."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    entries = plugin_sites()
    if args.add is None and not args.decline:
        net = st.get("network") if isinstance(st.get("network"), dict) else {}
        print(
            json.dumps(
                {
                    "ok": True,
                    "rows": len(net.get("log") or []),
                    "sites": network_sites(st, entries),
                    "wanted": network_wanted(st, entries),
                    "due": network_due(st, today, entries=entries),
                    "declined": _strings(net.get("declined")),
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
    note_wanted(st, entries)

    def report():
        return {
            "ok": True,
            "gen": st["gen"],
            "network_log": taken or {"rows": 0, "skipped": 0},
            "declined": net["declined"],
            "wanted": network_wanted(st, entries),
        }

    commit(work, info, report, st, today, NEUTRAL)
