# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The review: what each reviewer reads, their verdicts, and what becomes of each claim.

`sheets` writes what the reviewers of round N read beside `in/<unit>.txt`: `sheets/<unit>.N.A.txt`,
all claims to be judged; `sheets/<unit>.N.B.txt`, only those that two must read.

`verdicts` is a reviewer's check of its own files `rev/<unit>.N.<A or B>.jsonl`: a verdict on every
claim it was given, and its rewritten and added claims by the reader's rules.

`settle` reads both files. A claim every reviewer it needs calls right goes to `final/`; one with
a fault goes to round N+1 as the reviewer rewrote it, to be judged by others; one dropped is listed
in `left/`. A fact a reviewer found missing enters round N+1 as a claim. After round 3 what is not
settled is left out and listed."""

import collections
import json
import os

from .base import (
    DROPS,
    FAULTS,
    LABELS,
    LINE_FIELDS,
    LINE_OPTIONAL,
    ROUNDS,
    as_line,
    digest,
    gated,
    load,
    names_of,
    path_of,
    read_json,
    rpath,
    save,
)
from .checker import begin, checkers, checking_args, unquoted
from .layout import locked, questions_of, run_of, write_lines


def sheet(claims, which, unit, n, also=(), asked=None):
    """`asked`: {decision point: its question}, printed below each claim filed there."""
    lines = ["UNIT %s | round %d | reviewer %s | sheet %s" % (unit, n, which, digest(claims)), ""]
    for i, c in enumerate(claims, 1):
        if which == "B" and not gated(c):
            continue
        page = c["locator"][3:]
        lines.append("%d. [%s | %s | p. %s] %s" % (i, c["point"], c["kind"], page, c["statement"]))
        if "#" in c["point"] and (asked or {}).get(c["point"]):
            lines.append("   the point asks: " + asked[c["point"]])
    if also and which == "A":
        lines += ["", "SAID ELSEWHERE (already claims; not missing, do not judge)"]
        lines += ["- " + s for s in also]
    return "\n".join(lines) + "\n"


def judge(claims, votes_a, votes_b):
    """What becomes of each claim: [(claim, "ok"|"fix"|"drop"|"wait", the votes against)]."""
    out = []
    for i, c in enumerate(claims, 1):
        votes = [votes_a.get(i)] + ([votes_b.get(i)] if gated(c) else [])
        if any(v is None for v in votes):
            out.append((c, "wait", []))
        elif any(v["v"] == "drop" for v in votes):
            out.append((c, "drop", [v for v in votes if v["v"] == "drop"]))
        elif any(v["v"] == "fix" for v in votes):
            order = FAULTS + LABELS
            found = [v for v in votes if v["v"] == "fix"]
            out.append((c, "fix", sorted(found, key=lambda v: order.index(v["why"]))))
        else:
            out.append((c, "ok", []))
    return out


def merged(votes):
    """The changed fields of one or two fixes: where both change a field, the graver fault's
    holds (`votes` come gravest first). The next round's reviewers judge the result."""
    to = {}
    for v in reversed(votes):
        to.update(v["to"])
    return to


def read_votes(path, claims, which):
    """({n: vote}, [missing facts], [problems]) of a reviewer's file."""
    votes, new, bad = {}, [], []
    try:
        rows = load(path)
    except ValueError as e:
        return {}, [], ["not JSON lines: %s" % e]
    if not rows or not isinstance(rows[0], dict) or set(rows[0]) != {"sheet"}:
        return {}, [], ['the first line must be {"sheet": "<the code of the sheet>"}']
    if rows[0]["sheet"] != digest(claims):
        return {}, [], ["made for another version of the sheet"]
    for at, r in enumerate(rows[1:], 2):
        if not isinstance(r, dict) or "sheet" in r:
            bad.append("line %d: not a verdict" % at)
            continue
        if "new" in r:
            if which == "A" and isinstance(r["new"], dict):
                new.append(r["new"])
            else:
                bad.append("line %d: only reviewer A adds facts, each an object" % at)
            continue
        n, v, to = r.get("n"), r.get("v"), r.get("to")
        if type(n) is not int or not 1 <= n <= len(claims):
            bad.append("line %d: no such claim" % at)
        elif n in votes:
            bad.append("%d: two verdicts" % n)
        elif v not in ("ok", "fix", "drop"):
            bad.append("%d: v must be ok, fix or drop" % n)
        elif v == "fix" and r.get("why") not in FAULTS + LABELS:
            bad.append("%d: why must be one of %s" % (n, ", ".join(FAULTS + LABELS)))
        elif v == "fix" and (
            not isinstance(to, dict) or not to or set(to) - LINE_FIELDS - LINE_OPTIONAL
        ):
            bad.append('%d: a fix gives the changed fields in "to", and no other' % n)
        elif v == "fix" and all(as_line(claims[n - 1]).get(k) == x for k, x in to.items()):
            bad.append("%d: the fix changes nothing" % n)
        elif v == "drop" and r.get("why") not in DROPS:
            bad.append("%d: why must be one of %s" % (n, ", ".join(DROPS)))
        else:
            votes[n] = r
    need = [i for i, c in enumerate(claims, 1) if which == "A" or gated(c)]
    gone = [i for i in need if i not in votes]
    if gone and not bad:
        bad.append("no verdict on %s" % ", ".join(map(str, gone)))
    return votes, new, bad


def verdicts(checker, folder, unit, n, which, claims, quote=False):
    """`read_votes`, and what is wrong with the reviewer's own rewritten and added claims. With
    `quote` (the reviewer's own check) a claim is named by its first words and a copied run is
    repeated; else ids and pages only."""
    path = os.path.join(folder, "rev", "%s.%d.%s.jsonl" % (unit, n, which))
    if not os.path.isfile(path):
        return {}, [], ["no verdicts of reviewer %s" % which]
    votes, new, bad = read_votes(path, claims, which)
    if bad:
        return votes, new, bad

    def look(at, cid, line):
        why = checker.claim(unit, line)[1]
        if why and quote:
            bad.append("%s %s: %s" % (at, begin(line.get("statement") or ""), "; ".join(why)))
        elif why:
            where = [at] + ([cid] if cid else []) + ["p. %s" % line.get("page")]
            bad.append("%s: %s" % (" ".join(where), "; ".join(unquoted(why))))

    for i, v in votes.items():
        if v["v"] == "fix":
            look(str(i), claims[i - 1]["id"], dict(as_line(claims[i - 1]), **v["to"]))
    for k, line in enumerate(new, 1):
        look("added fact %d" % k, None, line)
    return votes, new, bad


def settle_unit(checker, folder, unit, n):
    """Settles round n of a unit. Returns its counts, or {"problems": [...]}: nothing is then
    written, and the reviewer is asked again. The log is written last: a round without its log
    is not settled, and is settled again from the same verdicts."""
    path = rpath(folder, n, unit)
    if not os.path.isfile(path):
        return {"problems": ["not checked yet"]}
    if n > 1 and not load(path_of(folder, "log", unit, n - 1)):
        return {"problems": ["round %d is not settled" % (n - 1)]}
    claims = load(path)
    problems, votes, new = [], {}, []
    # reviewer A reads every unit in round 1, also one in which nothing was written
    for which in ("A", "B") if any(gated(c) for c in claims) else ("A",):
        votes[which], more, bad = verdicts(checker, folder, unit, n, which, claims)
        problems += ["%s: %s" % (which, b) for b in bad]
        new += more
    if problems:
        return {"problems": problems}
    again, final, left = [], [], []
    log = [{"unit": checker.meta["units"][unit].get("code"), "sheet": digest(claims)}]
    for c, what, against in judge(claims, votes["A"], votes.get("B", {})):
        entry = {"id": c["id"], "kind": c["kind"], "what": what, "gated": gated(c)}
        if against:
            entry["why"] = [v["why"] for v in against]
        log.append(entry)
        if what == "ok":
            final.append(c)
        elif what == "drop":
            left.append(dict(as_line(c), why=against[0]["why"], round=n))
        elif n >= ROUNDS:
            left.append(dict(as_line(c), why="not settled: " + against[0]["why"], round=n))
        else:
            fixed, bad = checker.claim(unit, dict(as_line(c), **merged(against)))
            if bad:  # each fix passes alone, not together: the graver one
                fixed, _ = checker.claim(unit, dict(as_line(c), **against[0]["to"]))
            if gated(c):
                fixed["gate"] = True
            again.append(fixed)
    for line in new:
        if n >= ROUNDS:
            left.append(dict(line, why="found missing in the last round", round=n))
            continue
        claim, _ = checker.claim(unit, line)
        log.append({"id": claim["id"], "kind": claim["kind"], "what": "new"})
        again.append(claim)
    if n == 1:  # claims put back by hand, to be judged in round 2
        again += load(os.path.join(folder, "extra", unit + ".jsonl"))
    ids = {c["id"] for c in final}
    for k in range(1, n):
        ids |= {c["id"] for c in load(path_of(folder, "final", unit, k))}
    fresh = []
    for c in again:
        if c["id"] in ids:
            log.append({"id": c["id"], "kind": c["kind"], "what": "already there"})
        else:
            ids.add(c["id"])
            fresh.append(c)
    save(path_of(folder, "final", unit, n), final)
    save(path_of(folder, "left", unit, n), left)
    save(rpath(folder, n + 1, unit), fresh)
    save(path_of(folder, "log", unit, n), log)
    return {"final": len(final), "again": len(fresh), "left": len(left)}


# ---------------------------------------------------------------- commands


def _sheets_args(p):
    p.add_argument("folder")
    p.add_argument("--round", type=int, required=True)
    p.add_argument("--docs", nargs="*", default=[])
    p.add_argument("--units", nargs="*", default=[])


def make_sheets(folder, n, docs=(), units=()):
    """Writes the sheets of round `n`; [{"unit", "claims", "twice"}] of those written."""
    meta = read_json(os.path.join(folder, "meta.json"), {})
    os.makedirs(os.path.join(folder, "sheets"), exist_ok=True)
    os.makedirs(os.path.join(folder, "rev"), exist_ok=True)
    out, asked = [], questions_of(folder)
    for name in names_of(folder, docs):
        done = os.path.join(folder, "dups", name + ".jsonl")
        if n == 1 and not os.path.isfile(done):
            continue
        dups = load(done)
        for unit in meta["docs"][name]["units"]:
            claims = load(rpath(folder, n, unit))
            if (units and unit not in units) or (not claims and n > 1):
                continue
            if not os.path.isfile(rpath(folder, n, unit)):
                continue
            first, last = meta["units"][unit]["pages"][0], meta["units"][unit]["pages"][-1]
            also = [x["twin"] for x in dups if n == 1 and first <= x["page"] <= last]
            b = sum(gated(c) for c in claims)
            for which in ("A", "B") if b else ("A",):
                path = os.path.join(folder, "sheets", "%s.%d.%s.txt" % (unit, n, which))
                write_lines(path, sheet(claims, which, unit, n, also, asked).splitlines())
            out.append({"unit": unit, "claims": len(claims), "twice": b})
    return out


def _sheets(a):
    out = make_sheets(a.folder, a.round, a.docs, a.units)
    got = {"round": a.round, "units": len(out)}
    got.update({k: sum(o[k] for o in out) for k in ("claims", "twice")})
    print(json.dumps(got))
    return 0


def notes_on(checker, unit, claims, votes, new):
    """[what a script finds odd] in the claims a reviewer rewrote or added."""
    lines = [
        dict(as_line(claims[i - 1]), **v["to"]) for i, v in sorted(votes.items()) if v["v"] == "fix"
    ]
    out = []
    for line in lines + new:
        claim, _ = checker.claim(unit, line)
        out += ["%s: %s" % (begin(claim["statement"]), x) for x in checker.notes(unit, claim)]
    return out


def _verdicts_args(p):
    p.add_argument("folder")
    p.add_argument("units", nargs="+")
    p.add_argument("--round", type=int, required=True)
    p.add_argument("--reviewer", choices=["A", "B"], required=True)
    checking_args(p)


def _verdicts(a):
    meta = read_json(os.path.join(a.folder, "meta.json"), {"units": {}})
    of = checkers(a.folder, a.from_index, a.date, a.blueprint)
    failing = 0
    for unit in a.units:
        if unit not in meta["units"]:
            print("%s: not a unit of this folder" % unit)
            return 2
        claims = load(rpath(a.folder, a.round, unit))
        checker = of(meta["units"][unit]["doc"])
        votes, new, bad = verdicts(checker, a.folder, unit, a.round, a.reviewer, claims, True)
        print("%s: %d verdicts, %d added, %d failing" % (unit, len(votes), len(new), len(bad)))
        for b in bad:
            print("  FAIL " + b)
        if not bad:
            for note in notes_on(checker, unit, claims, votes, new):
                print("  note " + note)
        failing += len(bad)
    return 1 if failing else 0


def _settle_args(p):
    _sheets_args(p)
    checking_args(p)


def _settle(a):
    meta = read_json(os.path.join(a.folder, "meta.json"), {})
    of = checkers(a.folder, a.from_index, a.date, a.blueprint)
    n, bad = collections.Counter(), {}
    for name in names_of(a.folder, a.docs):
        for unit in meta["docs"][name]["units"]:
            if a.units and unit not in a.units:
                continue
            if load(path_of(a.folder, "log", unit, a.round)):
                continue
            if a.round > 1 and not load(rpath(a.folder, a.round, unit)):
                continue
            with locked(os.path.join(run_of(a.folder), "settlelock")):  # `save` waits for it
                got = settle_unit(of(name), a.folder, unit, a.round)
            if "problems" in got:
                bad[unit] = got["problems"]
            else:
                n.update(got)
                n["units"] += 1
    print(json.dumps({"settled": dict(n), "problems": bad}, indent=1, ensure_ascii=False))
    return 1 if bad else 0


COMMANDS = {
    "sheets": (_sheets_args, _sheets, "what the reviewers of a round read"),
    "verdicts": (_verdicts_args, _verdicts, "a reviewer's check of its own files"),
    "settle": (_settle_args, _settle, "what becomes of each claim of a round"),
}
