# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The whole document searched, for a reader or reviewer who holds only one part of it.

`search BATCH UNIT WORDS` prints every sentence of the unit's document that holds all the words, in
page order: running text, checked tables, and the claims that the bank and the run hold of it. A
name of a drug, class or test is found under its other names too, and a drug where only its class is
named (`subjects.py`); another word is found by its beginning. Where no sentence holds them all,
those that hold most are printed, and the output says so. It prints the guideline's own text, for
the agent alone: never paste it outside the run folder.

Each search is noted in `searched/<unit>.jsonl`. A reviewer who says `not_in_source` names in
`"searched"` the words looked for, and `verdicts` looks for them there; they must hold a name or a
rarer word of the claim."""

import collections
import json
import math
import os
import re

from .base import load, read_json
from .context import RARE, SHOWN, page_of, short, words
from .doctext import running_text, sentences, transcriptions
from .layout import batches, run_of
from .lint import figures
from .state import standing
from .subjects import family, names_in

MOST = 30  # places printed unless --most says otherwise


def places(folder, doc):
    """[(page, "text"|"table"|a claim's id, sentence)] of a document, in page order."""
    run, out = run_of(folder), []
    for page, text in running_text(run, doc).items():
        out += [(page, "text", x) for x in sentences(text)]
    for page, text in transcriptions(run, doc).items():
        out += [(page, "table", x) for x in sentences(text, line_by_line=True)]
    claims = {c["id"]: c for c in load(os.path.join(folder, "ref", "held", doc + ".jsonl"))}
    for name in sorted(set(batches(run)) | {os.path.basename(os.path.abspath(folder))}):
        docs = read_json(os.path.join(run, name, "meta.json"), {"docs": {}})["docs"]
        if doc in docs:
            claims.update((c["id"], c) for _, _, c in standing(os.path.join(run, name), {doc}))
    out += [(page_of(c) or 0, i, c["statement"]) for i, c in claims.items()]
    return sorted(out, key=lambda x: (x[0], x[1] not in ("text", "table")))


def terms(asked):
    """({names}, [other words]) of what is looked for."""
    names = names_in(asked)
    left = [w for w in re.findall(r"[^\W_]+(?:[.,]\d+)*", asked.lower())]
    left = [w for w in left if not names_in(w) and not any(w in n.split() for n in names)]
    return names, [w[:-1] if len(w) > 4 and w.endswith("s") else w for w in left]


def held_in(text, names, others):
    """How many of the names and words a sentence holds."""
    there = names_in(text) if names else set()
    wide = {f for n in there for f in family(n)}
    n = sum(1 for x in names if x in wide or set(family(x)) & there)
    return n + sum(1 for w in others if re.search(r"(?<!\w)" + re.escape(w), text, re.I))


def search(folder, doc, asked):
    """([place], whether each holds all the words) of a document, in page order."""
    names, others = terms(asked)
    want = len(names) + len(others)
    if not want:
        return [], True
    found = [(held_in(x[2], names, others), x) for x in places(folder, doc)]
    best = max([n for n, _ in found] or [0])
    if best < want and 2 * best < want:
        return [], False
    return [x for n, x in found if n == best], best == want


def likely_pages(checker, doc, claim, most=3):
    """The other pages of a document that hold most of what is particular to a claim: its names,
    its figures and its rarer words; those that hold hardly less than the best."""
    pages = checker.lib.pages(int(doc[1:]))
    has = [(names_in(t), figures(t), set(words(t))) for t in pages]
    st = claim["statement"]
    mine = [names_in(st), {x for x in figures(st) if len(x) > 1}, set(words(st))]
    on = [collections.Counter(x for page in has for x in page[k]) for k in range(3)]
    weight = [{x: math.log((len(pages) + 1) / (on[k][x] or 1)) for x in mine[k]} for k in range(3)]
    whole = sum(sum(w.values()) for w in weight)
    scores = {
        p: sum(weight[k][x] for k in range(3) for x in mine[k] & page[k])
        for p, page in enumerate(has, 1)
        if p != page_of(claim)
    }
    top = max(scores.values(), default=0)
    if not whole or top < 0.5 * whole:
        return []
    near = [p for p, s in scores.items() if s >= 0.8 * top]
    return sorted(sorted(near, key=lambda p: -scores[p])[:most])


def says_what_about(checker, doc, claim, asked):
    """Whether the words looked for hold a name of a claim, or a word of it that few pages of its
    document have (any longer word, where it has neither): "the" finds nothing out."""
    names = {f for n in names_in(claim["statement"]) for f in family(n)}
    if names & names_in(asked):
        return True
    pages = [set(words(t)) for t in checker.lib.pages(int(doc[1:]))]
    on = {w: sum(w in p for p in pages) for w in words(claim["statement"])}
    rare = {w for w, n in on.items() if n <= max(2, RARE * len(pages))}
    return bool((rare or (set() if names else set(on))) & set(words(asked)))


def log_path(folder, unit):
    return os.path.join(folder, "searched", unit + ".jsonl")


def was_searched(folder, unit, asked):
    """Whether these words were looked for from this unit."""
    plain = " ".join(str(asked or "").lower().split())
    return bool(plain) and any(r["words"] == plain for r in load(log_path(folder, unit)))


# ---------------------------------------------------------------- commands


def _args(p):
    p.add_argument("folder")
    p.add_argument("unit")
    p.add_argument("words", nargs="+")
    p.add_argument("--most", type=int, default=MOST)


def _search(a):
    units = read_json(os.path.join(a.folder, "meta.json"), {"units": {}})["units"]
    if a.unit not in units:
        print("%s: not a unit of this folder" % a.unit)
        return 2
    asked = " ".join(" ".join(a.words).lower().split())
    found, whole = search(a.folder, units[a.unit]["doc"], asked)
    path = log_path(a.folder, a.unit)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"words": asked, "found": len(found)}, ensure_ascii=False) + "\n")
    pages = sorted({p for p, _, _ in found})
    said = "" if whole or not found else "; none holds all the words, these hold most"
    print("%d places, p. %s%s" % (len(found), ", ".join(map(str, pages)) or "none", said))
    for page, what, text in found[: a.most]:
        print("p. %d [%s] %s" % (page, what, short(text, SHOWN)))
    if len(found) > a.most:
        print("%d more: add a word, or --most" % (len(found) - a.most))
    return 0


COMMANDS = {"search": (_args, _search, "every place of a unit's document that holds given words")}
