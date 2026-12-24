# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""What a batch folder says about its units: which are settled, which claims came out right, and
how those stand with their corrections applied."""

import os

from .base import ROUNDS, ei, load, path_of, read_json, rpath


def settled(folder, unit, code):
    """Whether nothing of a unit is still to be judged. `code`: the unit's text as `meta.json`
    has it; a round settled on another text does not count."""
    for n in range(1, ROUNDS + 1):
        log = load(path_of(folder, "log", unit, n))
        if not log or log[0].get("unit") != code:
            return False
        if not os.path.isfile(rpath(folder, n + 1, unit)):
            return False
        if not load(rpath(folder, n + 1, unit)):
            return True
    return True


def finals(folder, unit):
    """The claims that the logs of a unit's settled rounds call right."""
    out = {}
    for n in range(1, ROUNDS + 1):
        log = load(path_of(folder, "log", unit, n))
        right = {e.get("id") for e in log if e.get("what") == "ok"}
        for c in load(path_of(folder, "final", unit, n)):
            if c["id"] in right:
                out[c["id"]] = c
    return list(out.values())


def of_document(claims, d):
    """The live claims of the bank that come from a document."""
    key = ei().tag_key(d["source"]["title"])
    return [
        c
        for c in claims
        if ei().tag_key((c.get("source") or {}).get("title")) == key
        and c.get("standing") not in ("withdrawn", "lapsed")
    ]


def document_settled(folder, meta, doc):
    return all(settled(folder, u, meta["units"][u]["code"]) for u in meta["docs"][doc]["units"])


def amendments(folder):
    """({id: the corrections of a claim, one row}, [rows of new claims]) of `amend.jsonl`."""
    rows = load(os.path.join(folder, "amend.jsonl"))
    return {r["id"]: r for r in rows if "id" in r}, [r for r in rows if "new" in r]


def amended(claims, amend):
    """The claims with their corrections applied, those dropped left out."""
    return [
        dict(c, **amend.get(c["id"], {}).get("to", {}))
        for c in claims
        if not amend.get(c["id"], {}).get("drop")
    ]


def standing(folder, docs=None):
    """[(document, unit or None, claim)] of a batch (of `docs` alone where given) as they would be
    filed: the claims called right with their corrections, and those added afterwards (no unit)."""
    meta = read_json(os.path.join(folder, "meta.json"), {"docs": {}})
    amend, more = amendments(folder)
    out = [
        (doc, unit, c)
        for doc, d in sorted(meta["docs"].items())
        if docs is None or doc in docs
        for unit in d["units"]
        for c in amended(finals(folder, unit), amend)
    ]
    return out + [(r["doc"], None, r["new"]) for r in more if docs is None or r["doc"] in docs]
