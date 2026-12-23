# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Twins of the whole-guideline pass (`whole_claims.py`, `docs/whole-guideline-pass.md`): pairs of
claims of one document, or of one and a claim the bank holds of it, that are close in words but
not surely one fact. An agent says of each whether they are; `whole_claims.py file` leaves one of
the same out. Nothing here ships."""

import hashlib
import json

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
