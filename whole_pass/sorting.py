# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The claims a physician acts on go to the bank first; the rest is sorted by an agent and waits.

`sort` writes for each finished document `sorting/<doc>.txt`: the claims of the kinds that are not
filed by themselves. The agent's answers (docs/whole-pass/sorting.md) go in `rev/<doc>.S.jsonl`,
{"id": "...", "v": "bank" or "hold"}."""

import collections
import json
import os

from .base import names_of, read_json
from .layout import write_lines
from .state import document_settled, finals

USEFUL_KINDS = ("recommendation", "dose", "threshold", "test_accuracy")


def to_sort(claims):
    return [c for c in claims if c["kind"] not in USEFUL_KINDS]


def sorted_out(path, claims):
    """({ids to hold}, [problems]) of the answers in `path` on the claims that need one."""
    need = {c["id"] for c in to_sort(claims)}
    if not need:
        return set(), []
    try:
        with open(path, encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh if x.strip()]
    except OSError:
        return set(), ["not sorted"]
    except ValueError as e:
        return set(), ["not JSON lines: %s" % e]
    got, bad = {}, []
    for at, r in enumerate(rows, 1):
        if not isinstance(r, dict) or r.get("v") not in ("bank", "hold"):
            bad.append("line %d: v must be bank or hold" % at)
        elif not isinstance(r.get("id"), str) or r["id"] in got:
            bad.append("line %d: no id, or a second answer on it" % at)
        else:
            got[r["id"]] = r["v"]
    gone = sorted(need - set(got))
    if gone and not bad:
        bad.append("no answer on %s" % ", ".join(gone))
    return {i for i in need if got.get(i) == "hold"}, bad


# ---------------------------------------------------------------- commands


def _sort_args(p):
    p.add_argument("folder")
    p.add_argument("--docs", nargs="*", default=[])


def _sort(a):
    meta = read_json(os.path.join(a.folder, "meta.json"), {})
    n = collections.Counter()
    for name in names_of(a.folder, a.docs):
        d = meta["docs"][name]
        if not document_settled(a.folder, meta, name):
            n["not ready"] += 1
            continue
        rows = to_sort([c for u in d["units"] for c in finals(a.folder, u)])
        lines = ["DOCUMENT %s | %d claims" % (d["tag"], len(rows)), ""]
        lines += [
            "%s [%s | %s] %s" % (c["id"], c["point"], c["kind"], c["statement"]) for c in rows
        ]
        write_lines(os.path.join(a.folder, "sorting", name + ".txt"), lines)
        n["documents"] += 1
        n["claims"] += len(rows)
    print(json.dumps(dict(n)))
    return 0


COMMANDS = {"sort": (_sort_args, _sort, "the claims an agent sorts before filing")}
