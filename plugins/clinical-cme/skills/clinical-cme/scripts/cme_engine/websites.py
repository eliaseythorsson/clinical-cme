# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The websites: whether the learner's account allows the plugin's sites (issue #597)."""

import json
import os
import re

from .store import NEUTRAL, commit, step_now
from .utilities import die, iso, load_json_arg, today_from
from .work import current_ledger, job

# ---------------------------------------------------------------- the websites (issue #597)
#
# The shell reads sources only from the hosts the learner's account allows ("Allowed websites",
# ADR 0038), and a round must know, without a request, whether this learner has set them up.
# `scripts/check_sites.py --json` asks the sites; `websites --result` stores what it found in
# `config.websites`. What there is to do (websites_status):
#
#   never checked, or the last check found a site missing  -> {"state": "setup", ...}
#   the last check found none missing, the list unchanged  -> nothing
#   ... and the plugin's list has entries added since      -> {"state": "changed", "added": [...]}
#
# When it is said (issue #599, the owner's decision of 2026-12-24): nothing before a learner's first
# round is closed. That close offers the setup, once (websites_offer), to whoever has not begun it;
# a learner with rounds behind them gets the offer at their next close. WEBSITES_TOLD in the ledger
# notes that close, and only after it do `open` and `start` print `websites` (websites_to_say: a
# site the check left missing, or entries added since; never the offer again), and the lines that
# name a site the account refused come (network.py, `start`'s `fetch_not_allowed`).
#
# Nothing is printed while the learner declined the setup (`config.websites_reminder` false), and
# nothing where the plugin ships no list of sites for a learner to enter (`WEBSITES_LIST`, issue
# #593; the skill folder installed without the plugin has none). A round is never refused for it.
# The engine makes no request: it reads the plugin's list and the check's record only. Only host
# names and counts are kept, never a page or a fault's words.

WEBSITES_LIST = "allowed_websites.txt"  # the entries a learner adds, beside the fetch gate (#593)
WEBSITES_READ = "websites_setup.md"  # where the setup is (issue #599)
# the offer, in the closing message of a round (issue #599); the words are the owner's to change
WEBSITES_OFFER_SAY = (
    "One optional setup, offered only this once: your Claude account can let Claude open %d medical "
    "websites, so that more of the facts in your feedback are checked at their source. You add them "
    "to a list in your settings, by hand, on a computer. It takes six or seven minutes, and the "
    "setting lasts. Say \u201cset up my websites\u201d now or at any time. Rounds work without it."
)
WEBSITES_LIST_MAX = 256 * 1024  # bytes of the list read, as the gate's own MAX_LIST
NO_HOST_NAME = "an entry that is no host name"  # check_sites.py's name for such an entry
CHECK_HASH_RE = re.compile(r"^sha256:[0-9a-f]{16}$")
_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_LAST_LABEL_RE = re.compile(r"^[a-z][a-z0-9-]*$")


def websites_list_path():
    """The plugin's list of the sites a learner enters: `hooks/allowed_websites.txt` of the
    plugin that holds this skill (scripts/cme_engine/ -> the plugin's root)."""
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.join(here, os.pardir, os.pardir, os.pardir, os.pardir)
    return os.path.normpath(os.path.join(root, "hooks", WEBSITES_LIST))


def host_entry(text):
    """An entry as check_sites.py names it: a host name in lower case (`www.nice.org.uk`) or a
    tree (`*.name`; the gate's `.name` reads as it), or None when it is no host name."""
    entry = text.strip().lower()
    tree = entry.startswith("*.") or entry.startswith(".")
    name = entry[2:] if entry.startswith("*.") else entry[1:] if tree else entry
    labels = name.split(".")
    if (
        len(name) > 253
        or len(labels) < 2
        or not all(_LABEL_RE.match(label) for label in labels)
        or not _LAST_LABEL_RE.match(labels[-1])
    ):
        return None
    return "*." + name if tree else name


def websites_entries(path=None):
    """[entry or None] of the plugin's list in its order (None: an entry that is no host name),
    or None when there is no list to read: no file, not a regular file, too large, not UTF-8."""
    path = path or websites_list_path()
    try:
        if not os.path.isfile(path):
            return None
        with open(path, "rb") as fh:
            data = fh.read(WEBSITES_LIST_MAX + 1)
        if len(data) > WEBSITES_LIST_MAX:  # as the gate and the check: too large is no list
            return None
        lines = data.decode("utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    out = []
    for line in lines:
        body = line.partition("#")[0].strip()
        if body:
            out.append(host_entry(body))
    return out


GATE_LIST = "fetch_hosts.txt"  # the fetch gate's own list, read until WEBSITES_LIST ships (#593)


def plugin_sites(path=None):
    """[entry] of the plugin's list of sites, as `websites_entries` reads it (no entry that is no
    host name): `hooks/allowed_websites.txt`, or the gate's own list only while nothing at all is
    there. A list that is there but cannot be read gives none: never the gate's list instead."""
    if path is None:
        path = websites_list_path()
        if not os.path.lexists(path):
            path = os.path.join(os.path.dirname(path), GATE_LIST)
    return [e for e in websites_entries(path) or [] if e]


def listed_entry(host, entries):
    """What the learner adds to "Allowed websites" for `host`, or None when the list does not
    cover it (covered as the gate reads its list: an entry, `www.` + an entry, a tree with its
    name). An account's entry opens exactly the host written (ADR 0038), so this is the host as it
    failed, and `*.name` only for a host strictly under a listed tree."""
    for entry in entries:
        if entry.startswith("*."):
            if host.endswith(entry[1:]):
                return entry
            if host == entry[2:]:
                return host
        elif host in (entry, "www." + entry):
            return host
    return None


def websites_status(st, path=None):
    """What is left to do about the websites, or None when there is nothing (see the section's
    head). `read`: the reference that holds the setup."""
    cfg = st.get("config") or {}
    if cfg.get("websites_reminder") is False:
        return None
    entries = websites_entries(path)
    if not entries:
        return None
    rec = cfg.get("websites") if isinstance(cfg.get("websites"), dict) else {}
    if not rec.get("ok"):
        out = {"state": "setup", "read": WEBSITES_READ}
        missing = [h for h in rec.get("missing") or [] if isinstance(h, str)]
        if missing:
            out["missing"] = missing
        return out
    known = set(h for h in rec.get("entries") or [] if isinstance(h, str))
    added = []
    for entry in entries:
        if entry and entry not in known and entry not in added:
            added.append(entry)
    if added:
        return {"state": "changed", "added": added, "read": WEBSITES_READ}
    return None


WEBSITES_TOLD = "websites_told"  # the ledger: {"on", "step", "offered"}, the close that offered it


def websites_said(st):
    """Whether the websites may be spoken of unasked: a round has been closed since the offer
    exists (WEBSITES_TOLD), and the learner has not declined them."""
    told = isinstance(st.get(WEBSITES_TOLD), dict)
    return told and (st.get("config") or {}).get("websites_reminder") is not False


def websites_to_say(st, path=None):
    """What `open` and `start` print as `websites`, or None: websites_status for a learner who has
    begun the setup (a check is stored). Never the offer, which is the close's."""
    begun = isinstance((st.get("config") or {}).get("websites"), dict)
    return websites_status(st, path) if begun and websites_said(st) else None


def websites_offer(st, today, info):
    """The close's offer of the setup ({"line"}), once, or None; notes in the ledger that this
    close has passed (WEBSITES_TOLD). The same close run again gives the same answer, unless the
    learner has begun or declined the setup since."""
    step = step_now(info)
    token = step["token"] if step else None
    told = st.get(WEBSITES_TOLD) if isinstance(st.get(WEBSITES_TOLD), dict) else None
    if told and not (token and told.get("step") == token and told.get("offered")):
        return None
    cfg = st["config"]
    entries = websites_entries()
    due = bool(entries) and cfg.get("websites_reminder") is not False
    due = due and not isinstance(cfg.get("websites"), dict)
    st[WEBSITES_TOLD] = {"on": iso(today), "step": token, "offered": due or bool(told)}
    return {"line": WEBSITES_OFFER_SAY % len(entries)} if due else None


def check_record(found, entries):
    """The check's `--json` record as the ledger keeps it, or a refusal (die): its shape, and
    every host it names one of the entries of the plugin's list, which it must have read whole."""
    if not isinstance(found, dict):
        die("websites --result takes the JSON record of `check_sites.py --json`")
    counts = {}
    for k in ("listed", "allowed"):
        v = found.get(k)
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            die("websites --result: `%s` must be a whole number" % k)
        counts[k] = v
    if not isinstance(found.get("proxy"), bool):
        die("websites --result: `proxy` must be true or false")
    digest = found.get("list")
    if not isinstance(digest, str) or not CHECK_HASH_RE.match(digest):
        die("websites --result: `list` must be the check's hash (sha256:<16 hex digits>)")
    if counts["listed"] != len(entries):  # `allowed` is held to it by the sum below
        die(
            "websites --result: the check read %s entries and this plugin's list has %d: run "
            "the check of this plugin again (scripts/check_sites.py --json)"
            % (counts["listed"], len(entries))
        )
    known = set(e for e in entries if e)
    named = {}
    for k in ("missing", "no_answer", "not_checked"):
        v = found.get(k)
        if not isinstance(v, list) or any(not isinstance(h, str) for h in v):
            die("websites --result: `%s` must be a list of host names" % k)
        stray = [h for h in v if h not in known and h != NO_HOST_NAME]
        if stray:
            die(
                "websites --result: `%s` names %d host(s) not on this plugin's list: run the check"
                " of this plugin again" % (k, len(stray))
            )
        named[k] = [h for h in v if h in known]
    if sum(len(found[k]) for k in named) + counts["allowed"] != len(entries):
        die("websites --result: the counts do not add up to the entries the check read")
    return dict(counts, proxy=found["proxy"], list=digest, **named)


def cmd_websites(args):
    """`--result J`: store the record of `check_sites.py --json` in `config.websites` (the
    ledger, into the publish set; the prepared round stands). Alone: print what is
    left to do, and what was stored, writing nothing."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    path = websites_list_path()
    if not args.result:
        print(
            json.dumps(
                {
                    "ok": True,
                    "websites": websites_status(st, path),
                    "reminder": st["config"].get("websites_reminder") is not False,
                    "stored": st["config"].get("websites"),
                    "list": os.path.isfile(path),
                },
                ensure_ascii=False,
            )
        )
        return
    entries = websites_entries(path)
    if not entries:
        die(
            "websites --result: this plugin ships no list of websites for a learner to enter "
            "(hooks/%s): there is nothing to record" % WEBSITES_LIST
        )
    rec = check_record(load_json_arg(args.result), entries)
    if not rec["proxy"]:
        die(
            "websites --result: this shell has no proxy, so the check shows nothing about the "
            "account's Allowed websites; run it in a session of the Claude app"
        )
    was = st["config"].get("websites") if isinstance(st["config"].get("websites"), dict) else {}
    ok = not rec["missing"]
    st["config"]["websites"] = dict(
        rec,
        checked=iso(today),
        ok=ok,
        passed=iso(today) if ok else was.get("passed"),
        entries=[e for e in entries if e],
    )

    def report():
        return {
            "ok": True,
            "gen": st["gen"],
            "stored": {k: st["config"]["websites"][k] for k in ("checked", "ok", "missing")},
            "websites": websites_status(st, path),
        }

    commit(work, info, report, st, today, NEUTRAL)
