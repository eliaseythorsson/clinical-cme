# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""What every part of the whole-guideline pass shares: the ids and kinds of its claims, which
claims two reviewers read, the names of a batch folder's files, and reading and writing them. The
map of the parts is in `whole_pass/__init__.py`, the files of a batch and a run in `layout.py`."""

import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.append(ROOT)  # passage_claims.py and what it loads lie beside the package
import passage_claims as pc  # noqa: E402
from passage_common import cf, ei, read_json, write_json  # noqa: E402

__all__ = ["cf", "ei", "pc", "read_json", "write_json"]  # what the other parts take from here

WHOLE = "whl-"  # the prefix of a claim of this pass: `select` of the old pass does not count it
WORDS = 6000  # words of a unit's own pages at most (one page may be over it alone)
BEFORE = 250  # words of the page before a unit, given for context
ROUNDS = 3
RULES = 2  # the rules a new batch is made under (`rules` of its meta.json); see `strict`
LINE_FIELDS = {"point", "statement", "kind", "page"}
LINE_OPTIONAL = {"about"}
# what a reviewer may call a fault; `kind`, `point` and `page` are labels, counted apart
FAULTS = ("figure", "sign", "strength", "population", "condition", "not_in_source", "unclear")
LABELS = ("kind", "point", "page", "duplicate")
DROPS = ("not_clinical", "duplicate", "not_in_source", "unreadable")
UNITS = r"(?:mg|µg|mcg|micrograms?|ng|g|kg|units?|iu|miu|meq|mmol|µmol|mosm|ml|l|kcal|mmhg)"
AMOUNT = re.compile(r"\d\s?" + UNITS + r"\b", re.I)


def load(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(x) for x in fh if x.strip()]


def save(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(path + ".tmp", path)


def claim_id(point, statement):
    return WHOLE + hashlib.sha256(("%s|%s" % (point, statement)).encode("utf-8")).hexdigest()[:16]


def needs_two(claim):
    """Whether a claim is read by two reviewers: it waits for a signature, or it holds an amount
    or a compared figure under a kind that signing does not gate (a mislabel must not decide how
    often a figure is read)."""
    st = claim["statement"].replace("μ", "µ")
    return bool(
        cf().claim_needs_signature(claim) or AMOUNT.search(st) or cf().CLAIM_COMPARED.search(st)
    )


def gated(claim):
    """`gate` stays with a claim through its rounds, whatever a reviewer relabels it to."""
    return bool(claim.get("gate")) or needs_two(claim)


def path_of(folder, what, unit, n):
    return os.path.join(folder, what, "%s.%d.jsonl" % (unit, n))


def rpath(folder, n, unit):
    return os.path.join(folder, "r%d" % n, unit + ".jsonl")


def digest(claims):
    return hashlib.sha256(
        "\n".join(c["id"] + "|" + c["kind"] + "|" + c["locator"] for c in claims).encode("utf-8")
    ).hexdigest()[:12]


def as_line(claim):
    line = {
        "point": claim["point"],
        "statement": claim["statement"],
        "kind": claim["kind"],
        "page": int(claim["locator"][3:]),
    }
    if claim.get("about"):
        line["about"] = claim["about"]
    return line


def strict(meta):
    """Whether a batch was made under the rules of #829 and #830. Those finished before them stay
    as they were judged: other rules would name other pairs, and none could be filed."""
    return meta.get("rules", 1) >= 2


def names_of(folder, tags):
    meta = read_json(os.path.join(folder, "meta.json"), {})
    if not tags:
        return sorted(meta["docs"])
    keys = {ei().tag_key(t) for t in tags}
    got = [n for n, d in meta["docs"].items() if n in tags or ei().tag_key(d["tag"]) in keys]
    if len(got) != len(set(tags)):
        raise SystemExit("not all of these are documents of the folder: %s" % ", ".join(tags))
    return sorted(got)
