# SPDX-License-Identifier: MIT
"""A checker's verdict lines for tests: a confirmed dose, threshold or figure with the reading its
brief asks for (issue #840), made from the claim itself; and a plan whose claims check vouches for
the cards of a kit."""

import json
from pathlib import Path

from examples import cme

SIGNS = {"<=": "\u2264", ">=": "\u2265"}


def reading_of(claim):
    """The reading of a checker who read on the page what `claim` says: its figures, the names and
    years left out, and the claim's own words for the patients."""
    found, text = cme.figures_in(claim["statement"])
    rows = []
    for f in found:
        words = text[slice(*f["span"])]
        if isinstance(f["key"], str):
            rows.append({"n": "", "sign": "", "unit": words})
            continue
        m = cme._QUANTITY_RE.search(words)
        unit = cme._unit(words, m.end())[1]
        n = words[: m.end()].lstrip(" -\u2212\u2013") if not f["key"][0][0] else words[: m.end()]
        sign = SIGNS.get(f["sign"], f["sign"])
        rows.append({"n": n, "sign": sign, "unit": words[m.end() : unit]})
    return {"figures": rows, "who": claim["statement"][: cme.READING_WHO_MAX]}


def verdict_line(claim, verdict="confirmed", **more):
    out = dict({"id": claim["id"], "verdict": verdict}, **more)
    if verdict == "confirmed" and cme.claim_needs_signature(claim):
        out.setdefault("reading", reading_of(claim))
    return out


def vouched(rnd, *facts, twice=True):
    """The round's plan as a preparation claims first leaves it: its claims check judged the cards on
    `facts` as the kits hold them, and compared their figures' second readings."""
    plan = rnd.read_json("plan.json")
    plan["prepared"] = dict(plan.get("prepared") or {}, made=rnd.read_json("work.json")["started"])
    record = {}
    for kit in cme.KIT_FOR.values():
        for card in cme.parse_cards(Path(rnd.p(kit)).read_text(encoding="utf-8"))[0]:
            if card.get("fact") in facts:
                record[cme.card_digest(card)] = {"on": None, "claims": []}
    plan["cards_signatures"] = record
    if twice:
        plan["figures_read_twice"] = True
    rnd.write("plan.json", json.dumps(plan))
