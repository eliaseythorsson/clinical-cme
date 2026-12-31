# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The benchmark of the search over the whole claims bank (issue #801, ADR 0045).

`maintain.py search-eval --bundle FILE` searches the bundle FILE (the bank's
tools/build_bundle.py writes it) for every case of search_cases.json (beside this file; `--cases`
for another list) as `claims-search` does, before a round's own signatures and readings count,
and prints one JSON line: `cases`, `first` (the cases whose first claim is one worth finding),
`listed` (those with one among the eight), `good` (how many of all the claims given are), the ids
of the cases that are `not_first` and `not_listed`, and `none_held`, the cases of which the bank
holds no claim worth finding, which count as neither. `limits` has the same counts for the file's
`limits` (issue #937): actions a round may ask for, each searched as `claims-search --demand` does
for claims that limit it, `listed` among the five. It exits 1 when a count is under its `floor`; the
limiting cases have one of their own. The floors hold for the owner's bank and the shipped subject
list (`--subjects` for another).

Python 3.8+, standard library only. It goes to the network for nothing.
"""

import json
import os
import re
import tempfile
import time

CASES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "search_cases.json")
FIELDS = ("id", "find", "what", "holds")
LIMIT_FIELDS = ("id", "demand", "subtopic", "what", "holds")


def _read(path):
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if not isinstance(doc, dict) or doc.get("kind") != "claims_search_cases":
        raise ValueError("%s is not a list of search cases" % path)
    return doc


def _checked(cases, fields):
    seen = set()
    for c in cases:
        if set(c) != set(fields) or c["id"] in seen or not all(c[k] for k in fields):
            raise ValueError("case %r: a new id and the fields %s" % (c.get("id"), fields))
        seen.add(c["id"])
        for expression in c["holds"]:
            re.compile(expression)
    return cases


def read_cases(path=CASES):
    """(cases, floor) of a benchmark file, each case checked."""
    doc = _read(path)
    return _checked(doc["cases"], FIELDS), doc["floor"]


def read_limits(path=CASES):
    """(the limiting cases, their floor) of a benchmark file, each case checked. What every claim
    that limits an action says (`limiting`) is asked of each beside what its case `holds`."""
    doc = _read(path)
    says = [doc["limiting"]] if doc.get("limits") else []
    cases = _checked(doc.get("limits") or [], LIMIT_FIELDS)
    cases = [dict(c, holds=c["holds"] + says) for c in cases]
    return cases, doc["floor"].get("limits") or {"first": 0, "listed": 0}


def worth_finding(case, claim):
    return all(re.search(x, claim["statement"], re.I) for x in case["holds"])


def evaluate(cme, bank, cases, subjects):
    """Each case searched in `bank` (the engine's BankIndex) with the engine's own search: the
    counts, and the ids of the cases that fell short."""
    index = cme.SubjectIndex(subjects)

    def given(case):
        _, rows = cme.search_claims(bank, cme.search_parts(case["find"], index))
        return cme.search_pool(bank, rows)[0][: cme.SEARCH_TOP]

    return _counted(bank, cases, given)


def evaluate_limits(cme, bank, cases, subjects):
    """The same of the limiting cases, on the shipped blueprint."""
    blueprint = cme.cached_json(cme.DEFAULT_BLUEPRINT_PATH)
    limits = cme.LimitSearch(bank, cme.SubjectIndex(subjects), blueprint)

    def given(case):
        pool = cme.limits_pool(bank, limits, case["demand"], case["subtopic"])[1]
        return pool[: cme.LIMITS_TOP]

    return _counted(bank, cases, given)


def _counted(bank, cases, given):
    out = {"cases": len(cases), "first": 0, "listed": 0, "good": 0}
    out.update(not_first=[], not_listed=[], none_held=[])
    held = set()
    for claim in bank.claims():
        held.update(c["id"] for c in cases if c["id"] not in held and worth_finding(c, claim))
    for case in cases:
        if case["id"] not in held:
            out["none_held"].append(case["id"])
            continue
        good = [worth_finding(case, claim) for claim, _ in given(case)]
        out["good"] += sum(good)
        out["first"] += good[:1] == [True]
        out["listed"] += any(good)
        if good[:1] != [True]:
            out["not_first"].append(case["id"])
        if not any(good):
            out["not_listed"].append(case["id"])
    return out


def cmd_search_eval(args, cme):
    """`maintain.py search-eval`: the benchmark against a bundle."""
    cases, floor = read_cases(args.cases or CASES)
    limits, limits_floor = read_limits(args.cases or CASES)
    with tempfile.TemporaryDirectory() as folder:
        began = time.monotonic()
        bank = cme.BankIndex(args.bundle, os.path.join(folder, "bundle.db"))
        out = {"ok": True, "bank": bank.header.get("commit"), "claims": bank.total, "floor": floor}
        out["index_seconds"] = round(time.monotonic() - began, 1)
        began = time.monotonic()
        out.update(evaluate(cme, bank, cases, cme.subject_list(args.subjects)))
        out["search_seconds"] = round(time.monotonic() - began, 1)
        if limits:
            began = time.monotonic()
            out["limits"] = evaluate_limits(cme, bank, limits, cme.subject_list(args.subjects))
            out["limits"]["seconds"] = round(time.monotonic() - began, 1)
        bank.close()
    short = ["%s %d < %d" % (k, out[k], floor[k]) for k in ("first", "listed") if out[k] < floor[k]]
    if limits:
        found = out["limits"]
        short += [
            "limits %s %d < %d" % (k, found[k], limits_floor[k])
            for k in ("first", "listed")
            if found[k] < limits_floor[k]
        ]
    if short:
        out.update(ok=False, short=short)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1
