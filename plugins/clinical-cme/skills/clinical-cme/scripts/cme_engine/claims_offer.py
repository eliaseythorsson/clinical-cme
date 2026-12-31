# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Which of its sub-topic's bank claims a plan item is offered (ADR 0032, amendment of 2026-12-23)."""

import json
import math
import re

from .claims_format import CLAIM_NEEDS_SIGNATURE, claim_needs_signature
from .claims_links import limits_all
from .constants import (
    CLAIMS_OFFER_CHARS,
    CLAIMS_OFFER_CONTESTED,
    CLAIMS_OFFER_FIRM,
    CLAIMS_OFFER_LINKED,
    CLAIMS_OFFER_MAX,
    CLAIMS_OFFER_NAMED,
)
from .library_format import fold_text, fts_words
from .lint import CLAIMS_PLAN_ASIDE

# ---------------------------------------------------------------- the best claims of a sub-topic
#
# A sub-topic may hold hundreds of claims, and the author reads what an item is offered. Within
# CLAIMS_OFFER_MAX claims and CLAIMS_OFFER_CHARS characters of statements an item gets them all, in
# the file's order. Beyond either it gets its best:
#
#   1. contested claims, at most CLAIMS_OFFER_CONTESTED: each is read again in the round, and an
#      item written past one would teach what a reader doubted;
#   2. doses, thresholds and gated figures that may carry a key (signed, or as claim_uses says), at
#      most CLAIMS_OFFER_FIRM, of 3 and then of 4: they are few, and what a round needs most;
#   3. claims of the numbered decision points, up to two thirds of the places left;
#   4. claims of the sub-topic alone that are like the item (OFFER_LIKE or more);
#   5. in what is still free, the rest of 3, then of 4.
#
# The list is in that order: contested, the points', the sub-topic's own.
#
# **What limits a claim comes with it, and before all others** (#942, claims_links.py), also from another
# sub-topic: a claim is offered with all that limits it or not at all, within the same two limits. And what
# limits an action that a round has asked for in this sub-topic comes whatever else does, the newest
# CLAIMS_OFFER_LINKED of them: the item may ask for it again.
#
# Within 3 and 4 the decision points take turns, so that one point's claims never fill the list (a
# claim of the sub-topic alone goes with the point it is most like). A point's claims come by
# likeness to its text in steps of a tenth, then those that may carry a key, then those that may be
# taught, then likeness, tier and id. Likeness is the cosine of the two texts' words, each weighed by
# how rare it is in the sub-topic; a claim's words include its source's title, since a point names its
# guideline. An item that asks one decision again (`decision_point`) is matched to that decision
# alone. The same plan and bank give the same list, on any machine.
#
# A claim too long for the characters left is passed over, and a shorter one after it still taken.
#
# What is left out is said, never silent. `more` counts it (`claims`), and of it the doses, the
# thresholds and the statements of a contraindication (`of_them`). It names the contested claims,
# those under an open dispute (`disputed`, the contested among them too) and the signed ones, of
# whatever kind (`signed`): how many, and the CLAIMS_OFFER_NAMED likest by id, point and what each is
# `about`, its text under a name that is not a claim's (`statement`), so that the lint lets none be
# cited. Of the disputed and the signed, few in any bank, the `others` are named by id too, so none of
# them is ever hidden.

PLAN_LINE = 1000  # characters: well under what a reading tool cuts a line at
OFFER_LIKE = 0.1  # a cosine under this is a common word or two
CONTRAINDICATED_RE = re.compile(r"\bcontra-?indicat", re.I)
BRACKETS_RE = re.compile(r"[\[\];,]")


def _offer_words(text):
    return set(fts_words(fold_text(BRACKETS_RE.sub(" ", str(text or "")))))


def _plan_texts(x):
    """Every text inside a value of the plan, as one."""
    if isinstance(x, dict):
        x = list(x.values())
    if isinstance(x, list):
        return " ".join(_plan_texts(v) for v in x)
    return x if isinstance(x, str) else ""


def offer_targets(item):
    """{key: text} of what an item may ask: the decision it asks again (key 0), else each numbered
    point of its sub-topic (its number), else its sub-topic and topic by name (key 0)."""
    sub = item.get("subtopic") if isinstance(item.get("subtopic"), dict) else {}
    asked = item.get("decision_point")
    if isinstance(asked, dict) and _plan_texts(asked.get("asked")):
        return {0: _plan_texts(asked["asked"])}
    points = {n: str(p) for n, p in enumerate(sub.get("points") or [], 1)}
    return points or {0: "%s %s" % (sub.get("label") or "", item.get("label") or "")}


def _likeness(targets, claims):
    """{claim id: {target key: cosine}}, to four decimals."""
    words = {
        c["id"]: _offer_words("%s %s" % (c.get("statement"), (c.get("source") or {}).get("title")))
        for c in claims
    }
    held = {}
    for ws in words.values():
        for w in ws:
            held[w] = held.get(w, 0) + 1
    weight = {w: math.log((len(claims) + 1.0) / n) for w, n in held.items()}

    def norm(ws):
        return math.sqrt(math.fsum(weight.get(w, 0.0) ** 2 for w in ws)) or 1.0

    asked = {k: _offer_words(t) for k, t in targets.items()}
    norms = {k: norm(ws) for k, ws in asked.items()}
    out = {}
    for cid, ws in words.items():
        mine = norm(ws)
        out[cid] = {
            k: round(math.fsum(weight[w] ** 2 for w in ws & asked[k]) / (mine * norms[k]), 4)
            for k in asked
        }
    return out


def _turns(queues):
    """The claims of several ordered lists, one of each in turn."""
    out = []
    for n in range(max((len(q) for q in queues), default=0)):
        out.extend(q[n] for q in queues if n < len(q))
    return out


def claims_offer(item, claims, uses, linked=None, asked=()):
    """(the claims of `claims` that plan item `item` is offered, in order; `more`, what was left
    out, or None when nothing was). `claims`: its sub-topic's claims in use; `uses`: {claim id:
    claim_uses}. `linked`: {id: the claims that limit it} by the bank's links; `asked`: those that limit an action
    asked for in this sub-topic: claims in use, of any sub-topic."""
    linked = linked or {}
    asked = list({c["id"]: c for c in asked}.values())[:CLAIMS_OFFER_LINKED]
    held_by = {cid: [c["id"] for c in some] for cid, some in linked.items()}
    every = {c["id"]: c for c in claims}
    for c in asked + [c for some in linked.values() for c in some]:
        every.setdefault(c["id"], c)

    def limiting_first(some):
        """`some` with those that limit another of them, or an action asked for here, before the others."""
        ids = [c["id"] for c in asked]
        ids += [x for c in some for x in limits_all(c["id"], held_by)]
        rows = {c["id"]: c for c in some}
        ids = [x for x in dict.fromkeys(ids) if x in rows]
        return [rows[x] for x in ids] + [c for c in some if c["id"] not in ids]

    if len(every) <= CLAIMS_OFFER_MAX and (
        sum(len(c["statement"]) for c in every.values()) <= CLAIMS_OFFER_CHARS
    ):
        return limiting_first(list(every.values())), None
    like = _likeness(offer_targets(item), claims)

    def number(c):
        return int(c["point"].partition("#")[2] or 0)

    def place(c):  # the target a claim is matched to: its own point, else the likest
        scores = like[c["id"]]
        return number(c) if number(c) in scores else max(sorted(scores), key=scores.get)

    def score(c):
        return like[c["id"]][place(c)]

    def rank(c):
        use = uses[c["id"]]
        fit = 0 if use.get("key") else 1 if use.get("teach") else 2
        return (-int(score(c) * 10), fit, -score(c), c.get("tier") or 9, c["id"])

    def queue(pool):
        by = {}
        for c in sorted(pool, key=rank):
            by.setdefault(place(c), []).append(c)
        return _turns([by[k] for k in sorted(by)])

    contested = [c for c in claims if c["standing"] == "contested"]
    contested.sort(key=lambda c: (number(c) not in like[c["id"]], -score(c), c["id"]))
    rest = [c for c in claims if c["standing"] != "contested"]
    own = queue([c for c in rest if number(c)])
    shared = queue([c for c in rest if not number(c)])
    near = [c for c in shared if score(c) >= OFFER_LIKE]
    chosen, chars, held = [], [0], set()

    def take(pool, places):
        for c in pool:
            if places <= 0:
                return
            if c["id"] in held:
                continue
            new = [every[x] for x in limits_all(c["id"], held_by) + [c["id"]] if x not in held]
            size = sum(len(x["statement"]) for x in new)
            if len(chosen) + len(new) <= CLAIMS_OFFER_MAX and chars[0] + size <= CLAIMS_OFFER_CHARS:
                chosen.extend(new)
                held.update(x["id"] for x in new)
                chars[0] += size
                places -= 1

    def firm(c):
        return claim_needs_signature(c) and (c["standing"] == "signed" or uses[c["id"]].get("key"))

    def named(pool, every=True):
        left = [c for c in pool if c["id"] not in held]
        out = {
            "count": len(left),
            "likest": [
                {"id": c["id"], "point": c["point"], "about": c["statement"]}
                for c in left[:CLAIMS_OFFER_NAMED]
            ],
        }
        if every and len(left) > CLAIMS_OFFER_NAMED:
            out["others"] = [c["id"] for c in left[CLAIMS_OFFER_NAMED:]]
        return out

    take(asked, CLAIMS_OFFER_LINKED)
    take([c for c in contested if number(c) or score(c) >= OFFER_LIKE], CLAIMS_OFFER_CONTESTED)
    take([c for c in own + near if firm(c)], CLAIMS_OFFER_FIRM)
    take(own, (CLAIMS_OFFER_MAX - len(chosen)) * 2 // 3)
    for pool in (near, own, shared):
        take(pool, CLAIMS_OFFER_MAX - len(chosen))
    chosen.sort(key=lambda c: (c["standing"] != "contested", not number(c)))
    left = [c for c in claims if c["id"] not in held]
    more = {"claims": len(left)}
    of_them = {k: sum(c["kind"] == k for c in left) for k in CLAIM_NEEDS_SIGNATURE}
    of_them["contraindication"] = sum(bool(CONTRAINDICATED_RE.search(c["statement"])) for c in left)
    of_them = {k: n for k, n in of_them.items() if n}
    if of_them:
        more["of_them"] = of_them
    likest = sorted(
        claims, key=lambda c: (-score(c), c["id"])
    )  # a contested one may be disputed too
    signed = [c for c in likest if c["standing"] == "signed"]
    disputed = [c for c in likest if c.get("dispute")]
    for k, found in (
        ("contested", named(contested, every=False)),
        ("disputed", named(disputed)),
        ("signed", named(signed)),
    ):
        if found["count"]:
            more[k] = found
    return limiting_first(chosen), more


def claims_plan_text(doc):
    """claims_plan.json as text: one claim a line, so that a helper reads it whole without a line
    a tool cuts, and without a line for every field."""

    def one(x):
        return json.dumps(x, ensure_ascii=False, separators=(",", ":"))

    def broken(x):  # a long value over several lines, each of some PLAN_LINE characters at most
        if len(one(x)) <= PLAN_LINE or not isinstance(x, (dict, list)):
            return one(x)
        if isinstance(x, dict):
            return "{%s}" % ",\n".join("%s:%s" % (one(k), broken(v)) for k, v in x.items())
        rows = [""]
        for v in x:
            text = broken(v)
            if rows[-1] and len(rows[-1]) + len(text) > PLAN_LINE:
                rows.append("")
            rows[-1] += ("," if rows[-1] else "") + text
        return "[\n%s\n]" % ",\n".join(rows)

    def fields(d):
        return ",\n".join(
            "%s:[\n%s\n]" % (one(k), ",\n".join(one(x) for x in v))
            if k in ("claims", "points", "set_aside") and v
            else "%s:%s" % (one(k), broken(v))
            for k, v in d.items()
        )

    items = ",\n".join("{%s}" % fields(i) for i in doc["items"])
    last = CLAIMS_PLAN_ASIDE  # after the items: only the engine reads it
    head = {k: v for k, v in doc.items() if k not in ("items", last)}
    return '{%s,\n"items":[\n%s\n]%s}\n' % (
        ",\n".join("%s:%s" % (one(k), one(v)) for k, v in head.items()),
        items,
        ",\n%s:%s" % (one(last), broken(doc[last])) if last in doc else "",
    )
