# SPDX-License-Identifier: MIT
"""A checker's verdict lines for tests: a confirmed dose, threshold or figure with the reading its
brief asks for (issue #840), made from the claim itself; and a plan whose claims check vouches for
the cards of a kit."""

import json
import re
from pathlib import Path

from examples import cme

NUMBER = r"(?:\d+(?:\.\d+)?|one|two|three|four)"
SIGNS = {"above": ">", "below": "<", "at least": "≥", "up to": "≤", ">": ">", "<": "<"}
OFTEN = "once daily|twice daily|daily|weekly|every \\d+ (?:hours|weeks)"
UNIT = "mg/kg|mg/m2|mg|g|mmol/L|mmol/mol|mL/min|units|tablets|hours|days|weeks|months|years|%"
FIGURE = re.compile(
    r"(?:(%s)\s*)?\b(%s)\s?(?:(%s)(?!\w))?(?:\s(%s)\b)?" % ("|".join(SIGNS), NUMBER, UNIT, OFTEN)
)
WORDS = {"one": "1", "two": "2", "three": "3", "four": "4"}
WHO = re.compile(r"\b(?:adults|children|patients|women)\b(?: (?:on|with) \w+)?")


def reading_of(claim):
    """The form of a reader who read on the page what `claim` says, for the plain statements of these
    tests."""
    said, who = claim["statement"], WHO.search(claim["statement"])
    rows = [
        {"n": WORDS.get(n, n), "sign": SIGNS.get(sign, ""), "unit": unit, "often": often}
        for sign, n, unit, often in FIGURE.findall(said)
    ]
    rows += [{"often": x} for x in re.findall(r"[a-z] (yearly|weekly)\b", said) if not rows]
    names = re.findall(r"\b(widgetol) \d", said)
    return {"figures": rows, "who": who.group(0) if who else "anyone", "names": names}


def with_form(claim, first=None):
    """`claim` as its writer hands it in: a figure with the form he filled in from the source."""
    if not cme.claim_needs_signature(claim):
        return claim
    return dict({"reading": first or reading_of(claim)}, **claim)


def forms_of(claims):
    """{id: digest} of bank claims that an earlier round has read alike (readings.forms_before)."""
    got = {c["id"]: cme.reading_digest(c, reading_of(c)) for c in claims}
    return {cid: digest for cid, digest in got.items() if digest}


def agreed_by_two(*claims):
    """The ledger's `figure_forms` of claims two readers' forms agree on."""
    st = {}
    rows = [
        (c["id"], c, cme.reading_digest(c, reading_of(c)), [":writer", ""], reading_of(c))
        for c in claims
    ]
    assert all(r[2] for r in rows), "the form of a test's claim is not what it says"
    cme.note_figure_forms(st, "S0000", rows, cme.parse_date("2026-12-01"))
    return st["figure_forms"]


def keep_forms(path, *claims):
    """The ledger at `path` with two agreeing forms of each claim, as earlier rounds left them."""
    st = json.loads(Path(path).read_text(encoding="utf-8"))
    st["figure_forms"] = agreed_by_two(*claims)
    Path(path).write_text(json.dumps(st), encoding="utf-8")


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
                record[cme.card_digest(card)] = {"on": None, "claims": [], "waits": True}
    plan["cards_signatures"] = record
    if twice:
        plan["figures_read_twice"] = True
    rnd.write("plan.json", json.dumps(plan))
