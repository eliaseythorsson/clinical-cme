# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Twins: pairs of claims of one document, or of one and a claim the bank holds of it, that are
close in words but not surely one fact (those are `alike.py`'s).

`twins` writes `sheets/<doc>.T.txt` for each settled document and names the faults of the verdicts
`rev/<doc>.T.jsonl` (docs/whole-pass/twins.md); a document with pairs that nobody has judged is one
of them, and exits 1. An agent says of each pair whether it is one fact; `file` leaves one of the
same out, and refuses a document whose pairs are not judged."""

import collections
import hashlib
import json
import os

from .alike import FILLER, words_of
from .base import names_of, pc, read_json
from .layout import bank_for, write_lines
from .state import document_settled, finals, of_document

CLOSE = 0.75  # the share of the shorter claim's words that makes a pair worth comparing


def pairs_of(claims, old, words):
    """[(claim, other, "b"|"bank")] of a document's claims among themselves and against `old`, the
    bank's of that document. `words(statement)` gives the set of words compared."""
    sets = [(c, words(c["statement"])) for c in claims]
    known = [(c, words(c["statement"])) for c in old]
    out = []
    for i, (c, a) in enumerate(sets):
        for name, group in (("b", sets[i + 1 :]), ("bank", known)):
            for other, b in group:
                small = min(len(a), len(b))
                if small and len(a & b) >= CLOSE * small:
                    out.append((c, other, name))
    return out


def code_of(pairs):
    text = "\n".join("%s|%s" % (c["id"], o["id"]) for c, o, _ in pairs)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def sheet(doc, pairs):
    lines = ["DOCUMENT %s | %d pairs | sheet %s" % (doc, len(pairs), code_of(pairs)), ""]
    for i, (c, o, name) in enumerate(pairs, 1):
        lines.append("%d. a: [%s] %s" % (i, c["point"], c["statement"]))
        lines.append("   %s: [%s] %s" % (name, o["point"], o["statement"]))
    return "\n".join(lines) + "\n"


def same_pairs(path, pairs):
    """[(the claim that gives way, the one that says it, "b"|"bank")] of the pairs a verdict file
    calls one fact. The file is one that `votes` found no fault in."""
    if not pairs:
        return []
    with open(path, encoding="utf-8") as fh:
        rows = [json.loads(x) for x in fh if x.strip()][1:]
    out = []
    for r in rows:
        if r["v"] == "same":
            c, o, kind = pairs[r["p"] - 1]
            out.append((o, c, kind) if r["keep"] == "a" else (c, o, kind))
    return out


def votes(path, pairs):
    """({ids to leave out}, [problems]) of the verdicts in `path` on a document's pairs. A claim
    is left out only for one that stays: a pair whose other half is already out decides
    nothing, so a ring of three cannot lose all."""
    if not pairs:
        return set(), []
    try:
        with open(path, encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh if x.strip()]
    except OSError:
        return set(), ["the pairs are not judged"]
    except ValueError as e:
        return set(), ["not JSON lines: %s" % e]
    if not rows or rows[0] != {"sheet": code_of(pairs)}:
        return set(), ["the first line must give the code of this sheet"]
    got, bad = {}, []
    for at, r in enumerate(rows[1:], 2):
        p = r.get("p") if isinstance(r, dict) else None
        if type(p) is not int or not 1 <= p <= len(pairs) or p in got:
            bad.append("line %d: no such pair, or a second verdict on it" % at)
        elif r.get("v") not in ("same", "two"):
            bad.append("%d: v must be same or two" % p)
        elif r["v"] == "same" and r.get("keep") not in ("a", pairs[p - 1][2]):
            bad.append("%d: keep must be a or %s" % (p, pairs[p - 1][2]))
        elif r["v"] == "same" and r["keep"] == "a" and pairs[p - 1][2] == "bank":
            bad.append("%d: the bank's claim stays; if the new one says more, v is two" % p)
        else:
            got[p] = r
    gone = [str(i) for i in range(1, len(pairs) + 1) if i not in got]
    if gone and not bad:
        bad.append("no verdict on %s" % ", ".join(gone))
    out = set()
    for p, r in sorted(got.items()):
        c, o, _ = pairs[p - 1]
        if r["v"] == "same" and c["id"] not in out and o["id"] not in out:
            out.add(o["id"] if r["keep"] == "a" else c["id"])
    return out, bad


def twins(folder, doc, meta, bank):
    """The close pairs of a settled document; none with a claim of its own that the bank holds
    already, so that filing twice asks nothing new. `bank`: the claims the pairs are, or were,
    judged against."""
    d = meta["docs"][doc]
    claims = [c for u in d["units"] for c in finals(folder, u)]
    ids = {c["id"] for c in claims}
    filed = {c["id"] for c in bank} & ids
    old = [c for c in of_document(bank, d) if c["id"] not in ids]
    new = [] if filed else claims
    return pairs_of(new, old, lambda st: set(words_of(st)) - FILLER)


def verdicts_of(folder, doc):
    return os.path.join(folder, "rev", doc + ".T.jsonl")


# ---------------------------------------------------------------- commands


def _twins_args(p):
    p.add_argument("folder")
    p.add_argument("--bank")
    p.add_argument("--docs", nargs="*", default=[])


def make_twin_sheets(folder, bank, docs=()):
    """(counts, {document: [problems]}) of the settled documents, each with its sheet written."""
    meta = read_json(os.path.join(folder, "meta.json"), {})
    os.makedirs(os.path.join(folder, "sheets"), exist_ok=True)
    n, bad = collections.Counter(), {}
    for doc in names_of(folder, docs):
        if not document_settled(folder, meta, doc):
            continue
        pairs = twins(folder, doc, meta, bank)
        write_lines(os.path.join(folder, "sheets", doc + ".T.txt"), sheet(doc, pairs).splitlines())
        n["documents"] += 1
        n["pairs"] += len(pairs)
        path = verdicts_of(folder, doc)
        # a document whose pairs nobody has judged is a problem, never finished
        if pairs or os.path.isfile(path):
            problems = votes(path, pairs)[1]
            if problems:
                bad[doc] = problems
    return dict(n), bad


def _twins(a):
    bank = pc.bank_claims(bank_for(a.folder, a.bank))
    n, bad = make_twin_sheets(a.folder, bank, a.docs)
    print(json.dumps(dict(n, problems=bad)))
    return 1 if bad else 0


COMMANDS = {"twins": (_twins_args, _twins, "close pairs, for an agent to judge")}
