# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The trial filing that ends a batch: filing was once tried on one batch only, and the first full
try showed that every picture batch would have been refused.

`close RUN BATCH ...` files each batch into a throwaway copy of the private bank and runs the
bank's own `check.py` on it. The copy lies in the run folder, holds no git, and is deleted
afterwards. It does so twice: on the bank as it is, and on one that has changed since the batch was
judged (a claim close to one of each document's is added), which must file as many. For a picture
batch the text batches of the same documents are filed into the copy first.

Only a batch with nothing refused and 0 problems is closed: `CLOSED.json` says so, `file` asks for
it, and a batch that changes afterwards is to be closed again. What the bank said of its documents
when their pairs were judged is kept in `judged/`, so that the bank may change before the batch is
filed. Printed: counts only. What stands in the way, by document and id, goes to
`todo/close_<batch>.json`."""

import collections
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from .alike import same_fact
from .base import load, names_of, pc, read_json, save
from .filing import CLOSED, clone_for, code_of_batch, file_claims, judged_bank, text_batches
from .layout import is_pictures, put_json
from .state import finals, of_document

LONGEST = 400  # characters of a claim that the made-up one may be made from


def left_by_reason(folder):
    """{why: how many} of what the reviews left out."""
    n = collections.Counter()
    for path in glob.glob(os.path.join(folder, "left", "*.jsonl")):
        n.update(str(r.get("why")).split(":")[0] for r in load(path))
    return dict(n)


def close_to(claim):
    """A claim's statement as another session might have put it: close, but not the same fact."""
    return claim["statement"].rstrip(". ") + ", unless told otherwise."


def changed_since(copy, folder):
    """Adds to the copy a claim close to one of each document's, as another session might have
    filed it since the pairs were judged."""
    meta = read_json(os.path.join(folder, "meta.json"), {})
    for d in meta["docs"].values():
        claims = [c for u in d["units"] for c in finals(folder, u)]
        # a claim that already says "unless" would come out as the same fact, and be left out
        claims = [
            c
            for c in claims
            if len(c["statement"]) <= LONGEST and not same_fact(c["statement"], close_to(c))
        ]
        if not claims:
            continue
        c = dict(min(claims, key=lambda c: (len(c["statement"]), c["id"])))
        c.pop("gate", None)
        c.pop("about", None)
        c["statement"] = close_to(c)
        c["id"] = "lib-1-" + hashlib.sha256(c["id"].encode("utf-8")).hexdigest()[:16]
        path = os.path.join(copy, "claims", c["point"].split("-")[0])
        path = os.path.join(path, c["point"].split("#")[0] + ".jsonl")
        save(path, load(path) + [c])


def check(copy):
    """(problems, their lines) of the bank's own check on the copy."""
    if not os.path.isfile(os.path.join(copy, "check.py")):
        raise SystemExit("the bank has no check.py")
    done = subprocess.run(
        [sys.executable, "-B", "check.py"],
        cwd=copy,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    lines = done.stdout.decode("utf-8", "replace").splitlines()
    said = re.search(r"(\d+) problems\s*$", lines[-1]) if lines else None
    n = int(said.group(1)) if said else 0
    # a check that broke off, or that says 0 and fails, found something
    return max(n, 1) if done.returncode or not said else n, lines


def once(run, folder, bank, options, changed):
    """One trial; (counts, refused, problems, lines of the check)."""
    os.makedirs(os.path.join(run, "trial"), exist_ok=True)
    place = tempfile.mkdtemp(dir=os.path.join(run, "trial"))
    copy = os.path.join(place, "bank")
    options = options + (bank,)
    try:
        shutil.copytree(bank, copy, ignore=shutil.ignore_patterns(".git"))
        if changed:
            changed_since(copy, folder)
        meta = read_json(os.path.join(folder, "meta.json"), {})
        refused = {}
        for other, docs in text_batches(folder, [d["tag"] for d in meta["docs"].values()]):
            refused.update(file_claims(other, copy, docs, *options)[1])
        n, more = file_claims(folder, copy, names_of(folder, []), *options)
        refused.update(more)
        problems, lines = check(copy)
    finally:
        shutil.rmtree(place, ignore_errors=True)
    return n, refused, problems, lines


def keep_judged(folder, bank):
    """`judged/`: the claims the bank held of this batch's documents when the pairs were judged."""
    if os.path.isdir(os.path.join(folder, "bank")):
        return
    meta = read_json(os.path.join(folder, "meta.json"), {})
    held = pc.bank_claims(bank)
    units = [u for d in meta["docs"].values() for u in d["units"]]
    own = {c["id"] for u in units for c in finals(folder, u)}
    rows = {c["id"]: c for c in held if c["id"] in own}
    for d in meta["docs"].values():
        rows.update((c["id"], c) for c in of_document(held, d))
    save(os.path.join(folder, "judged", "claims", "all", "held.jsonl"), list(rows.values()))


def close(run, folder, bank, date, useful_first=False, judged_on=None):
    """The report of a batch's trial, in counts; `closed` says whether it may be filed."""
    name = os.path.basename(os.path.abspath(folder))
    path, todo = os.path.join(folder, CLOSED), os.path.join(run, "todo", "close_%s.json" % name)
    for old in (path, todo):
        if os.path.isfile(old):
            os.remove(old)
    options = (date, useful_first, judged_on)
    n, refused, problems, lines = once(run, folder, bank, options, changed=False)
    n2, refused2, problems2, lines2 = once(run, folder, bank, options, changed=True)
    n, n2 = collections.Counter(n), collections.Counter(n2)
    same = n["claims"] == n2["claims"]
    done = not (refused or refused2 or problems or problems2) and same
    left = collections.Counter(left_by_reason(folder))
    left["the bank or the batch says the same"] += n["twins"] + n["twice"]
    report = {
        "batch": name,
        "closed": done,
        "filed": n["claims"],
        "held": n["for_later"],
        "in the bank already": n["held"],
        "left out": {k: v for k, v in sorted(left.items()) if v},
        "corrected": {k: n[k] for k in ("changed", "dropped", "added")},
        "readings": n["readings"],
        "documents refused": len(refused),
        "problems": problems,
        "on a changed bank": {
            "filed": n2["claims"],
            "documents refused": len(refused2),
            "problems": problems2,
        },
    }
    if done:
        keep_judged(folder, judged_bank(folder, bank, judged_on))
        put_json(path, dict(report, of=code_of_batch(folder), useful_first=bool(useful_first)))
    else:
        os.makedirs(os.path.dirname(todo), exist_ok=True)
        found = {"refused": refused, "problems": lines if problems else []}
        found["on a changed bank"] = {
            "refused": refused2,
            "problems": lines2 if problems2 else [],
        }
        put_json(todo, found)
    return report


# ---------------------------------------------------------------- commands


def _close_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="+")
    p.add_argument("--bank")
    p.add_argument("--date", type=pc.day_arg, default=pc.today())
    p.add_argument("--useful-first", action="store_true")
    p.add_argument("--judged-on", help="the bank as it was when the pairs were judged")


def _close(a):
    bank, code = clone_for(a.folder, a.bank), 0
    for folder in sorted((os.path.join(a.folder, b) for b in a.batches), key=is_pictures):
        got = close(a.folder, folder, bank, a.date, a.useful_first, a.judged_on)
        print(json.dumps(got, ensure_ascii=False))
        code = code if got["closed"] else 1
    return code


COMMANDS = {"close": (_close_args, _close, "a batch filed on trial; only then is it done")}
