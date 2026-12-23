# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The benchmark of the search over the whole claims bank (issue #801, ADR 0042).

`maintain.py search-eval --bundle FILE` searches the bundle FILE (the bank's
tools/build_bundle.py writes it) for every case of search_cases.json (beside this file; `--cases`
for another list) as `claims-search` does, before a round's own signatures and readings count,
and prints one JSON line: `cases`, `first` (the cases whose first claim is one worth finding),
`listed` (those with one among the eight), `good` (how many of all the claims given are), the ids
of the cases that are `not_first` and `not_listed`, and `none_held`, the cases of which the bank
holds no claim worth finding, which count as neither. It exits 1 when `first` or `listed` is
under the list's `floor`. The floor holds for the public bank and the shipped subject list
(`--subjects` for another).

Python 3.8+, standard library only. It goes to the network for nothing.
"""

import json
import os
import re

CASES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "search_cases.json")
FIELDS = ("id", "find", "what", "holds")


def read_cases(path=CASES):
    """(cases, floor) of a benchmark file, each case checked."""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if not isinstance(doc, dict) or doc.get("kind") != "claims_search_cases":
        raise ValueError("%s is not a list of search cases" % path)
    seen = set()
    for c in doc["cases"]:
        if set(c) != set(FIELDS) or c["id"] in seen or not c["find"] or not c["holds"]:
            raise ValueError("case %r: a new id and the fields %s" % (c.get("id"), FIELDS))
        seen.add(c["id"])
        for expression in c["holds"]:
            re.compile(expression)
    return doc["cases"], doc["floor"]


def worth_finding(case, claim):
    return all(re.search(x, claim["statement"], re.I) for x in case["holds"])


def evaluate(cme, claims, cases, subjects):
    """Each case searched in `claims` with the engine's own search: the counts, and the ids of
    the cases that fell short."""
    bank, index = cme.BankText(claims), cme.SubjectIndex(subjects)
    out = {"cases": len(cases), "first": 0, "listed": 0, "good": 0}
    out.update(not_first=[], not_listed=[], none_held=[])
    searches = [cme.search_parts(c["find"], index) for c in cases]
    for case, rows in zip(cases, cme.search_claims(bank, searches)):
        if not any(worth_finding(case, c) for c in bank.claims):
            out["none_held"].append(case["id"])
            continue
        best = cme.search_spread(rows, lambda row: str(row[0]["source"].get("title")).casefold())
        good = [worth_finding(case, c) for c, _ in best]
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
    header, claims, _ = cme.read_claims_bundle(args.bundle)
    cases, floor = read_cases(args.cases or CASES)
    out = {"ok": True, "bank": header.get("commit"), "claims": len(claims), "floor": floor}
    out.update(evaluate(cme, claims, cases, cme.subject_list(args.subjects)))
    short = ["%s %d < %d" % (k, out[k], floor[k]) for k in ("first", "listed") if out[k] < floor[k]]
    if short:
        out.update(ok=False, short=short)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1
