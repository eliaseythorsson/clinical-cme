#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""A claim more like a neighbouring point than like its own (#511, #561): `passage_claims.py
report` lists such claims for review."""

import collections
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools folder of a run is no package; a test loads this by path
    sys.path.append(HERE)

from passage_common import STOP, decision_text, ei, named_sources, page_stems  # noqa: E402

MISFILED_TOP = 3  # a point's statements most like the claim, averaged
MISFILED_MARGIN = 0.10  # how much better than its own point a neighbour must match


def word_weights(texts):
    """{stem: weight} of a body of statements: a stem in fewer of them weighs more."""
    df = collections.Counter(w for t in texts for w in page_stems(t) - STOP)
    n = len(texts)
    return collections.defaultdict(
        lambda: math.log(n + 1), {w: math.log((n + 1) / (k + 1)) for w, k in df.items()}
    )


def _vector(text, weights):
    v = {w: weights[w] for w in page_stems(text) - STOP}
    return v, math.sqrt(sum(x * x for x in v.values())) or 1.0


def _cosine(a, b):
    (va, na), (vb, nb) = a, b
    if len(va) > len(vb):
        va, vb = vb, va
    return sum(x * vb[w] for w, x in va.items() if w in vb) / (na * nb)


def misfiled(claims, decisions, docs=(), others=None, weights=None):
    """[(claim id, its point, the point it fits better)]: a claim more like another point (of the
    decisions given: the point's own and its neighbours') than like its own, by
    MISFILED_MARGIN or more. A point is known by its decision line and by its other claims
    (`others`: {point: [claim]}, the bank's and the batch's; the claim itself never counts):
    the mean of the MISFILED_TOP closest, each word weighed by how rare it is among the
    statements (`weights`, from `word_weights`). A decision line alone is a handful of words, and a
    claim of the sub-topic names its condition, which only one sibling's decision may hold: so
    95% of the flags by decision words alone were false (#511). With `docs` (the point's meta
    "docs"), only the points whose decision names the guideline the claim is from: a claim can
    be filed only under a point that names its source (the copy test's rule), so a claim of one
    guideline is not sent to a point of another that shares its words."""
    others = others or {}
    if weights is None:
        texts = [decision_text(t) for t in decisions.values()]
        texts += [c.get("statement") or "" for p in decisions for c in others.get(p, ())]
        texts += [c.get("statement") or "" for c in claims]
        weights = word_weights(texts)
    profile = {
        p: [(None, _vector(decision_text(t), weights))]
        + [(o.get("id"), _vector(o.get("statement"), weights)) for o in others.get(p, ())]
        for p, t in decisions.items()
    }
    named = {p: {ei().tag_key(x) for x in named_sources(t)} for p, t in decisions.items()}
    out = []
    for c in claims:
        own = c.get("point")
        if own not in profile:
            continue
        v = _vector(c.get("statement"), weights)
        score = {}
        for p, vs in profile.items():
            near = sorted((_cosine(v, x) for i, x in vs if i is None or i != c.get("id")))
            near = near[-MISFILED_TOP:]
            score[p] = sum(near) / len(near)
        src = [d for d in docs if d.get("source") == c.get("source")]
        if src:
            keys = {ei().tag_key(src[0].get(k)) for k in ("tag", "named") if src[0].get(k)}
            score = {p: n for p, n in score.items() if p == own or named[p] & keys}
        best = max((p for p in score if p != own), key=lambda p: (score[p], p), default=None)
        if best and score[best] - score[own] >= MISFILED_MARGIN:
            out.append((c.get("id"), own, best))
    return out
