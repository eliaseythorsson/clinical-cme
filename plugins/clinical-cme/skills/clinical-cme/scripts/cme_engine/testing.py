# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Testing mode: verify, testing-note."""

import json
import os

from .constants import SKILL_VERSION
from .prepared import FETCH_REFUSED_HOSTS_MAX, REFUSED_HOST_RE
from .store import commit, store_documents
from .usage import flashcards_on
from .utilities import CmeError, die, iso, load_json, load_json_arg, save_json, today_from
from .work import (
    PLAN_FILE,
    VERIFY_FILE,
    current_ledger,
    in_work,
    job,
    job_session,
    publish_set,
    store_copy_file,
)

# ---------------------------------------------------------------- testing mode: verify, testing-note


# How the artifact server may serve a page it was given (issue #390): inside a base-style document
# of its own, the page between `<body>` + newline and newline + `</body></html>`.
HOST_BODY_OPEN = b"<body>\n"
HOST_BODY_CLOSE = b"\n</body></html>"


def same_content(a, b):
    if a.endswith(".json"):
        try:
            return load_json(a) == load_json(b)
        except CmeError:
            return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        sent, kept = fa.read(), fb.read()
    if sent == kept:
        return True
    if not a.endswith(".html") or not kept.endswith(sent + HOST_BODY_CLOSE):
        return False
    head = kept[: len(kept) - len(sent) - len(HOST_BODY_CLOSE)]
    return head.endswith(HOST_BODY_OPEN) and head.lower().startswith(b"<!doctype html>")


def cmd_verify(args):
    """Testing mode: compare the publish set with what the store holds after the save (a fresh
    read of the store in --store). Writes <work>/verify.json."""
    work, info = job(args)
    wanted = publish_set(work, info)
    if not wanted:
        die("verify: the publish set of %s is empty, nothing was written in this job" % work)
    missing, mismatched = [], []
    found = store_documents(args.store)[0]
    for f in wanted:
        got = found.get(f["as"]) or store_copy_file(args.store, f["as"])
        if not got:
            missing.append(f["as"])
        elif not same_content(f["path"], got):
            mismatched.append(f["as"])
    res = {
        "ok": not missing and not mismatched,
        "checked": len(wanted),
        "missing": missing,
        "mismatched": mismatched,
    }
    save_json(res, os.path.join(work, VERIFY_FILE))
    print(json.dumps(res, indent=1))


def testing_cards(st, doc, fed):
    """Testing mode (#114): what `close` prints as `testing_cards` and `testing-note` keeps with the
    note: `released`, the cards this round released, and `flagged_since_last`, the cards flagged
    wrong on the deck page since the last close that read its summary (null when this close read
    none: a folder store, or no deck yet). `ask` says whether the close message asks the cards
    question (the round released cards). None when testing mode or flashcards are off."""
    if not st["config"].get("testing") or not flashcards_on(st):
        return None
    released = len(doc.get("cards") or [])
    return {
        "released": released,
        "flagged_since_last": fed.get("flagged_new") if fed else None,
        "ask": released > 0,
    }


def prepared_fetch_refused(work, sid):
    """The fetches refused while this round was prepared ahead (`finish-prepare`'s
    `fetch_refused`, kept in its plan; issue #573): {"count", "hosts"}, or None for a round
    written at the session, one prepared without a checker, or the plan of another round."""
    path = in_work(work, PLAN_FILE)
    try:
        plan = load_json(path) if path else None
    except CmeError:
        return None
    prepared = plan.get("prepared") if isinstance(plan, dict) else None
    if not isinstance(prepared, dict) or prepared.get("used") is not True:
        return None
    if prepared.get("session_id") != sid:
        return None
    got = prepared.get("fetch_refused")
    if not isinstance(got, dict) or type(got.get("count")) is not int or got["count"] < 0:
        return None
    hosts = got.get("hosts") if isinstance(got.get("hosts"), list) else []
    hosts = [h for h in hosts if isinstance(h, str) and REFUSED_HOST_RE.match(h)]
    return {"count": got["count"], "hosts": hosts[:FETCH_REFUSED_HOSTS_MAX]}


def cmd_testing_note(args):
    """Testing mode: the learner's quick feedback and the store check (<work>/verify.json, when
    `verify` was run), added to the publish set as data/testing/<id>.json."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    sid = job_session(work, info, st, args.session)
    fb = load_json_arg(args.feedback) or {}
    ver = in_work(work, VERIFY_FILE)
    cards = info.get("testing_cards") if isinstance(info.get("testing_cards"), dict) else None
    note = {
        "session": sid,
        "date": iso(today),
        "skill_version": SKILL_VERSION,
        "feedback": fb,
        "store_check": load_json(ver) if ver else None,
        # the cards question's context (#114): what the round released, the flags since the last close
        "cards_check": {k: cards.get(k) for k in ("released", "flagged_since_last")}
        if cards and cards.get("session") == sid
        else None,
        # the fetches refused while the round was prepared ahead, for the fetch gate (#555, #573)
        "fetch_refused": prepared_fetch_refused(work, sid),
    }
    commit(
        work,
        info,
        {"ok": True, "session": sid},
        files=[("data/testing/%s.json" % sid, note)],
        indent=1,
        ascii=True,
    )
