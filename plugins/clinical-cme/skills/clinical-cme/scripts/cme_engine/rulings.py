# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""What the round's checker rules on each action that a round asks for (issue #940, ADR 0053)."""

import re

from .keys import parse_rubrics
from .lint import strip_citations
from .round_text import key_id
from .rubric import ACTION, OPTIONAL, is_optional, main_elements

# ---------------------------------------------------------------- what the checker rules on (issue #940)
#
# The round's one checker is given a list of what the round asks for, with what supports each and what the bank
# holds against it (demands.demands_to_check), and says of each, in a line among his findings, whether it
# `stands` for this patient, is `optional` or is `wrong` (RULINGS). The engine carries that out
# (claims_checks.checks_compose), and **it can only take away**:
#
#   an action of a rubric  counts only where he says that it stands. Optional, wrong, a line that cannot be read or
#                          none: it becomes an optional element, and the teaching written for it leaves the kit
#   a main decision        is never optional. One that does not stand sends the round back once (`main_decision`),
#                          and is shown to the examiner as a key to correct after that. Without a ruling that can be
#                          read the check is not whole, as without a verdict on a claim: the fault is the check's
#
# A main decision here is an element that main_elements names, where it asks for an action; an MCQ's keyed option; and
# a focused question's best answer where its rubric has no such element. Where it has one, that is the same
# decision: what the best answer asks for beside it costs no mark, and is shown to the examiner.
#
# **A ruling is on the words it was given on.** An action is found on the list by what it asks for and what it rests
# on, never by its number alone, which may be another's by now. One that was made optional stays so, whatever is
# said later of the same action on the same support. A line on what is not on the list counts for nothing: the
# checker can neither add a demand nor bring an optional one back.

STANDS, WRONG_HERE = "stands", "wrong"
RULINGS = (STANDS, OPTIONAL, WRONG_HERE)
BEST = "best answer"  # of a focused question: `Q4 best answer`


def demand_item(name):
    """The key id of the item that a demand's id names: `Q4` of `Q4.2` and of `Q4 best answer`, `Q2`."""
    return key_id(re.split(r"[. ]", " ".join(str(name or "").split()))[0])


def is_ruling(line):
    """Whether a line of the item checker's is a ruling, and no finding."""
    return "ruling" in line


def demand_key(name):
    """A demand's id in one spelling, as the checker may write it."""
    return " ".join(str(name or "").split()).lower()


def rulings_said(lines):
    """{a demand's id in one spelling: (one of RULINGS, why)} of the checker's lines that can be read, the
    last one on each."""
    out = {}
    for x in lines:
        ruling, name, note = (
            v if isinstance(v, str) else "" for v in map(x.get, ("ruling", "item", "note"))
        )
        if ruling.strip().lower() in RULINGS and name.strip():
            out[demand_key(name)] = (ruling.strip().lower(), " ".join(note.split()))
    return out


def element_asks(e):
    """(what a rubric's element asks for, the ids of the claims it rests on), as the list holds them."""
    return strip_citations(e["element"]), list(e.get("support") or e.get("either") or ())


def demands_ruled(text, rows, lines, before=()):
    """What a sealed file asks for and marks by, in its order, each with its ruling: [{"id", "item", "n" (an
    element's number, else None), "asks", "support", "main", "ruling" (None: none that can be read), "why"}].
    `rows`: what the checker was given (CHECKS_ASKED); `lines`: his; `before`: what was made optional earlier in
    this preparation (CHECKS_OPTIONAL)."""
    said, out = rulings_said(lines), []
    listed = [(demand_item(r["id"]), r) for r in rows]

    def ids(row):
        return [s.get("id") for s in row.get("support") or [] if isinstance(s, dict)]

    for kid, elements in parse_rubrics(text)[0].items():
        main = main_elements(elements)
        for n, e in enumerate(elements, 1):
            if is_optional(e) or not (e.get("kind") == ACTION or e.get("either")):
                continue
            asks, support = element_asks(e)
            one = {"id": "%s.%d" % (kid, n), "item": kid, "n": n, "asks": asks, "support": support}
            mine = [r for of, r in listed if (of, r.get("asks"), ids(r)) == (kid, asks, support)]
            ruling, why = said.get(demand_key(mine[0]["id"]), (None, "")) if mine else (None, "")
            was = [
                b for b in before if all(b.get(k) == one[k] for k in ("item", "asks", "support"))
            ]
            if was:
                ruling, why = was[-1].get("ruling"), str(was[-1].get("why") or "")
            out.append(dict(one, main=n in main, ruling=ruling, why=why))
    decided = {d["item"] for d in out if d["main"]}
    for of, r in listed:
        if "." in r["id"]:
            continue
        ruling, why = said.get(demand_key(r["id"]), (None, ""))
        main = not r["id"].endswith(BEST) or of not in decided
        one = {"id": r["id"], "item": of, "n": None, "asks": r.get("asks"), "support": ids(r)}
        out.append(dict(one, main=main, ruling=ruling, why=why))
    return out


def unruled(demands):
    """The ids of the main decisions on which there is no ruling that can be read."""
    return [d["id"] for d in demands if d["main"] and d["ruling"] is None]


def not_standing(demands):
    """The actions that the rulings make optional: every one that is no main decision and is not said to stand."""
    return [d for d in demands if d["n"] and not d["main"] and d["ruling"] != STANDS]


def main_faults(demands):
    """The findings that the rulings are, for what the engine cannot make optional: each main decision that does
    not stand, and a best answer that asks for more than the decision that does."""
    down = [d for d in demands if d["ruling"] in (OPTIONAL, WRONG_HERE)]
    main = [d for d in down if d["main"]]
    faulty = {d["item"] for d in main}
    out = []
    for d in main + [d for d in down if not (d["n"] or d["main"] or d["item"] in faulty)]:
        said = (
            "wrong for this patient" if d["ruling"] == WRONG_HERE else "not shown to be needed here"
        )
        out.append(
            {
                "kind": "main_decision" if d["main"] else "best_answer",
                "item": d["item"],
                "block": "%s model" % d["item"],
                "sentence": d["asks"],
                "note": ". ".join(x for x in ("%s: %s" % (d["id"], said), d["why"]) if x),
            }
        )
    return out


def without_actions(text, made):
    """The items of a sealed file that have lost their last action that counts: {item: the ids of those
    among `made` (what was made optional) that it had}."""
    out = {}
    for kid, elements in parse_rubrics(text)[0].items():
        had = [d["id"] for d in made if d["item"] == kid]
        left = any(
            not is_optional(e) and (e.get("kind") == ACTION or e.get("either")) for e in elements
        )
        if had and not left:
            out[kid] = had
    return out
