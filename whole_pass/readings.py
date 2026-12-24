# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The sheets of the readings that follow a finished batch; each reading is an agent's.

`place-sheets` groups finished claims by decision point, whole sub-topics together, for one
question: does the claim help to answer the point it stands under (docs/whole-pass/placing.md)?
The answers are `place/<set>/<NN>.moves.jsonl`, {"id", "to": <point or sub-topic>, "why"};
`place-apply` makes them corrections, `fixes/zplace_<set>.jsonl`, and refuses a claim or a place it
does not know.

`audit-sample` draws finished claims for an auditor who took no part, half of them claims that two
reviewers read (docs/whole-pass/audit.md): `audit/<name>.txt` and the ids in `<name>.ids`. The same
seed draws the same claims.

The joint reading for warnings is `safety.py`'s."""

import collections
import glob
import json
import os
import random

from .base import gated, load, read_json, save
from .context import page_of
from .layout import put_json, references, write_lines
from .state import settled, standing

SHEET = 900  # claims of a placing sheet at most, unless one sub-topic holds more


def in_sheets(groups, size):
    """[[key]] of (key, count) in order: each sheet at most `size`, a key never split."""
    out, n = [[]], 0
    for key, count in groups:
        if n and n + count > size:
            out.append([])
            n = 0
        out[-1].append(key)
        n += count
    return out


# ---------------------------------------------------------------- does it answer its point


def place_sheets(run, name, batches, size=SHEET):
    """Writes the sheets of a set; (sheets, claims)."""
    questions, labels = references(run)
    under, where = collections.defaultdict(list), {}
    for b in batches:
        for _, unit, c in standing(os.path.join(run, b)):
            if unit and "#" in c["point"]:
                under[c["point"]].append(c)
                where[c["id"]] = [b, unit, c["statement"]]
    points = collections.defaultdict(list)
    for p in sorted(under):
        points[p.split("#")[0]].append(p)
    groups = [(s, sum(len(under[p]) for p in points[s])) for s in sorted(points)]
    sheets = in_sheets(groups, size) if groups else []
    for i, subs in enumerate(sheets, 1):
        lines = []
        for s in subs:
            lines += ["", "=== %s %s" % (s, labels.get(s, "")), "Its points:"]
            lines += ["  %s %s" % (q, questions[q]) for q in questions if q.split("#")[0] == s]
            for p in points[s]:
                lines += ["", "--- %s %s (%d claims)" % (p, questions.get(p, "?"), len(under[p]))]
                lines += ["%s %s" % (c["id"], c["statement"]) for c in under[p]]
        write_lines(os.path.join(run, "place", name, "%02d.txt" % i), lines)
    if sheets:
        put_json(os.path.join(run, "place", name, "where.json"), where)
    return len(sheets), len(where)


def place_moves(run, name):
    """(corrections, [problems]) of the moves of a set."""
    folder = os.path.join(run, "place", name)
    where = read_json(os.path.join(folder, "where.json"), {})
    known = set().union(*references(run))
    out, bad = {}, []
    for path in sorted(glob.glob(os.path.join(folder, "*.moves.jsonl"))):
        for at, r in enumerate(load(path), 1):
            if r.get("id") not in where or r.get("to") not in known:
                bad.append("%s line %d: no such claim or place" % (os.path.basename(path), at))
                continue
            batch, unit = where[r["id"]][:2]
            why = "place: " + str(r.get("why") or "")
            row = {"batch": batch, "unit": unit, "id": r["id"], "to": {"point": r["to"]}}
            row["old"] = "".join(where[r["id"]][2:])
            out[r["id"]] = dict(row, why=why)
    return list(out.values()), bad


# ---------------------------------------------------------------- the audit's sample


def audit_sample(run, batches, n, seed):
    """[(batch, unit, claim)], half of them claims that two reviewers read, where there are: each
    as it would be filed, with its corrections, and the claims that a correction added."""
    twice, once = [], []
    for b in batches:
        folder = os.path.join(run, b)
        units = read_json(os.path.join(folder, "meta.json"), {})["units"]
        done = {u for u, x in units.items() if settled(folder, u, x["code"])}
        home = {(units[u]["doc"], p): u for u in sorted(done) for p in units[u]["pages"]}
        for doc, unit, c in standing(folder):
            unit = home.get((doc, page_of(c)), unit)  # a correction may have moved its page
            if unit in done:
                (twice if gated(c) else once).append((b, unit, c))
    draw = random.Random(seed)
    out = draw.sample(twice, min(n // 2, len(twice))) + draw.sample(
        once, min(n - n // 2, len(once))
    )
    return sorted(out, key=lambda x: (x[0], x[1], page_of(x[2]) or 0, x[2]["id"]))


# ---------------------------------------------------------------- commands


def _place_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="+")
    p.add_argument("--set", required=True)


def _place(a):
    sheets, claims = place_sheets(a.folder, a.set, a.batches)
    print(json.dumps({"sheets": sheets, "claims": claims}))
    return 0


def _apply_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("--set", required=True)


def _apply(a):
    rows, bad = place_moves(a.folder, a.set)
    for b in bad:
        print("BAD " + b)
    # sorted late among the files, so that a move wins over an earlier one
    save(os.path.join(a.folder, "fixes", "zplace_%s.jsonl" % a.set), rows)
    counts = collections.Counter(r["batch"] for r in rows)
    print(json.dumps({"moved": len(rows), "bad": len(bad), "batches": dict(counts)}))
    return 1 if bad else 0


def _audit_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="+")
    p.add_argument("--name", required=True)
    p.add_argument("--claims", type=int, default=100)
    p.add_argument("--seed", type=int, required=True)


def _audit(a):
    rows = audit_sample(a.folder, a.batches, a.claims, a.seed)
    lines = []
    for i, (b, unit, c) in enumerate(rows, 1):
        text = os.path.join(os.path.abspath(a.folder), b, "in", unit + ".txt")
        lines.append(
            "%d. text %s %s | %s | %s | %s"
            % (i, text, c["locator"], c["point"], c["kind"], c["statement"])
        )
    write_lines(os.path.join(a.folder, "audit", a.name + ".txt"), lines)
    put_json(os.path.join(a.folder, "audit", a.name + ".ids"), [c["id"] for _, _, c in rows])
    print(json.dumps({"claims": len(rows), "read_by_two": sum(gated(c) for _, _, c in rows)}))
    return 0


COMMANDS = {
    "place-sheets": (_place_args, _place, "finished claims grouped by decision point"),
    "place-apply": (_apply_args, _apply, "the moves of a set, made corrections"),
    "audit-sample": (_audit_args, _audit, "finished claims drawn for an auditor"),
}
