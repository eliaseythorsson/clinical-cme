# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The listening benchmark (issue #751): how well the round's matching finds an episode worth
giving, measured on an episode index.

`maintain.py listen-eval --index FILE` matches every case of listen_cases.json (beside this
file; `--cases` for another list) against the index FILE as a round would (the engine's
`shortlist`, with no learner: no show avoided, no verdict) and prints one JSON line: `cases`,
`first` (the cases whose first episode is a good one), `listed` (those with a good one anywhere
in the shortlist), and the ids of the cases that are `not_first` and `not_listed`. With
`--min-first N` or `--min-listed N` it exits 1 when a count is lower: the weekly index job
(.github/workflows/episode-index.yml) runs it so on each build, so a change to the matching or
to the index that loses episodes shows the week it happens.

`maintain.py listen-eval --index FILE --ledger STATE` reads a learner's ledger instead and prints
what the matching has learnt from their verdicts on the episodes they were given: `judged`,
`bar` (the fit under which their verdicts say an episode is not worth giving), `standing` (each
judged show's factor) and `replay`, the newest judged episodes matched again against the index.
Counts, shows and numbers only; no title and no link.

Python 3.8+, standard library only. It goes to the network for nothing.
"""

import json
import os
import re

CASES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "listen_cases.json")
FIELDS = ("id", "what", "core", "points", "broad", "good", "not")


def read_cases(path=CASES):
    """The cases of a benchmark file, each checked: its id, the focus's three fields of
    keywords (a core word at least) and the two expressions over a title."""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    cases = doc.get("cases") if isinstance(doc, dict) else None
    if not isinstance(cases, list) or doc.get("kind") != "listening_cases":
        raise ValueError("%s is not a list of listening cases" % path)
    seen = set()
    for c in cases:
        if not isinstance(c, dict) or set(c) != set(FIELDS):
            raise ValueError("a case has the fields %s" % ", ".join(FIELDS))
        if c["id"] in seen or not c["core"] or not c["good"]:
            raise ValueError("case %r: a new id, a core word and a `good` expression" % c["id"])
        seen.add(c["id"])
        for part in ("core", "points", "broad"):
            if not all(isinstance(w, str) and w.strip() for w in c[part]):
                raise ValueError("case %r: `%s` is a list of keywords" % (c["id"], part))
        re.compile(c["good"])
        re.compile(c["not"] or "")
    return cases


def good_episode(case, title):
    """Whether an episode of this title is one worth giving for the case."""
    if not re.search(case["good"], title, re.I):
        return False
    return not (case["not"] and re.search(case["not"], title, re.I))


def evaluate(cme, episodes, cases):
    """Each case matched against the index (`episodes`: the engine's Episodes): the counts and
    the ids of the cases that fell short."""
    out = {"cases": len(cases), "first": 0, "listed": 0, "not_first": [], "not_listed": []}
    for c in cases:
        found, _ = cme.shortlist(episodes, {k: c[k] for k in ("core", "points", "broad")})
        good = [good_episode(c, e["title"]) for e in found]
        if good[:1] == [True]:
            out["first"] += 1
        else:
            out["not_first"].append(c["id"])
        if any(good):
            out["listed"] += 1
        else:
            out["not_listed"].append(c["id"])
    return out


def cmd_listen_eval(args, cme):
    """`maintain.py listen-eval`: the benchmark, or a learner's verdicts, against an index."""
    episodes = cme.Episodes(*cme.read_index(args.index))
    out = {"ok": True, "index": episodes.info()}
    if args.ledger:
        with open(args.ledger, encoding="utf-8") as f:
            cases = cme.listening_cases(json.load(f))
        out.update(
            judged=sum(1 for c in cases if c.get("verdict")),
            given=len(cases),
            bar=cme.fit_bar(cases),
            standing=cme.show_standing(cases),
            replay=cme.replay(episodes, cases),
        )
    else:
        out.update(evaluate(cme, episodes, read_cases(args.cases or CASES)))
        short = [
            "%s %d < %d" % (name, out[name], least)
            for name, least in (("first", args.min_first), ("listed", args.min_listed))
            if least is not None and out[name] < least
        ]
        if short:
            out.update(ok=False, short=short)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1
