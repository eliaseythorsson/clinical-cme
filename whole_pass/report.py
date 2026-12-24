# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""`report`: counts by document (units, read, written, final, left out) and the faults of the first
review by kind of claim and of fault. `words_a_part`: a part's own pages, and what is added from the rest
of the document (#825), whose tokens each of its readers pays. Counts and tags only."""

import collections
import json
import os

from .base import LABELS, ROUNDS, load, path_of, read_json, rpath
from .state import finals, settled

TOKENS = 1.4  # tokens a word of clinical text, roughly; each agent that reads a part pays them


def report(folder):
    meta = read_json(os.path.join(folder, "meta.json"), {})
    docs, total = {}, collections.Counter()
    why, kinds, first = collections.Counter(), collections.Counter(), collections.Counter()
    words = collections.Counter()
    soft = set(LABELS + ("duplicate", "not_clinical"))
    for doc, d in sorted(meta["docs"].items()):
        n = collections.Counter(units=len(d["units"]))
        for unit in d["units"]:
            n["read"] += os.path.isfile(rpath(folder, 1, unit))
            n["written"] += len(load(rpath(folder, 1, unit)))
            n["settled"] += settled(folder, unit, meta["units"][unit]["code"])
            n["final"] += len(finals(folder, unit))
            for r in range(1, ROUNDS + 1):
                n["left"] += len(load(path_of(folder, "left", unit, r)))
                for e in load(path_of(folder, "log", unit, r))[1:]:
                    first["found missing"] += e["what"] == "new"
                    if r > 1 or e["what"] not in ("ok", "fix", "drop"):
                        continue
                    first["judged"] += 1
                    kinds[e["kind"]] += 1
                    if e["what"] != "ok":
                        first["labels" if set(e["why"]) <= soft else "faults"] += 1
                        why.update("%s: %s" % (e["kind"], x) for x in e["why"])
            words["parts"] += 1
            words["own"] += meta["units"][unit]["words"]
            words["added"] += meta["units"][unit].get("context_words", 0)
        n["dups"] = len(load(os.path.join(folder, "dups", doc + ".jsonl")))
        docs[d["tag"]] = dict(n)
        total.update(n)
    rate = round(100.0 * first["faults"] / first["judged"], 2) if first["judged"] else None
    each = {k: round(words[k] / words["parts"]) for k in ("own", "added") if words["parts"]}
    return {
        "total": dict(total),
        "words_a_part": dict(each, added_tokens=round(each.get("added", 0) * TOKENS)),
        "round_1": dict(first, fault_rate_percent=rate),
        "judged_by_kind": dict(kinds),
        "why": dict(why.most_common()),
        "docs": docs,
    }


# ---------------------------------------------------------------- commands


def _report(a):
    print(json.dumps(report(a.folder), indent=1, ensure_ascii=False))
    return 0


COMMANDS = {"report": (lambda p: p.add_argument("folder"), _report, "counts by document")}
