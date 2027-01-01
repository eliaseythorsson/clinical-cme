# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""What the round's checker rules on each action that a round asks for (issue #940, ADR 0053)."""

import re

from .keys import parse_rubrics
from .lint import strip_citations
from .mending import ADVICE
from .round_text import key_id
from .rubric import ACTION, OPTIONAL, is_optional, main_elements, opens_with_decision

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
#                          read the check is not whole, as without a verdict on a claim: the fault is the check's. He
#                          is started again once for it (claims_checks.checks_ask_again); after that the decision
#                          stays as its author wrote it, and the examiner is told (`unruled`)
#
# A main decision here is an element that main_elements names, where it asks for an action; an MCQ's keyed option; and
# a focused question's best answer where its rubric names no main decision in any form. Where it does, be it a
# diagnosis, the item is decided: what the best answer asks for beside it costs no mark, and is shown to the examiner.
#
# **An item that is on no list was not asked about** (an engine that had no list checked it, before an update), and
# nothing is taken from it.
#
# **Advice** (#941, advice.py) is ruled on in the same words: a sentence of a prepared block or a card that tells the
# learner to do more than its item asks for. What is not said to stand is a fault of the kind ADVICE, and never the
# author's: the sentence is narrowed or taken out as one beyond its claims is, where that is shown to be safe, else
# left in with a word to the examiner; the card is held back (mending.py, claims_checks._compose_part).
#
# **A ruling is on the words it was given on.** An action is found on the list by what it asks for and what it rests
# on, never by its number alone, which may be another's by now. One that was made optional stays so, whatever is
# said later of the same action on the same support. A line on what is not on the list counts for nothing: the
# checker can neither add a demand nor bring an optional one back.

STANDS, WRONG_HERE = "stands", "wrong"
RULINGS = (STANDS, OPTIONAL, WRONG_HERE)
BEST = "best answer"  # of a focused question: `Q4 best answer`
ADVICE_HOW = {  # said of advice that he gives no reason for
    OPTIONAL: "not shown to be needed here",
    WRONG_HERE: "wrong for this patient",
    None: "the checker does not say that it stands",
}


def demand_item(name):
    """The key id of the item that a demand's id names: `Q4` of `Q4.2` and of `Q4 best answer`, `Q2`."""
    return key_id(re.split(r"[. ]", " ".join(str(name or "").split()))[0])


def is_ruling(line):
    """Whether a line of the item checker's is a ruling and no finding; one with a `kind` is both."""
    return "ruling" in line and not line.get("kind")


def demand_key(name):
    """A demand's id in one spelling, as the checker may write it."""
    return " ".join(str(name or "").split()).lower()


def ruling_on(name, ids):
    """Which of `ids`, in one spelling (demand_key), a ruling names: that one, one that it opens with (`case.2:
    measure it`), or the only one of an item that it names alone (`Q1`, of `Q1 best answer`); else None."""
    name = demand_key(name).strip("`*\"' ")
    if name in ids:
        return name
    # never `case.4 teach 2`, a sentence, as the action `case.4`
    opens = [
        x for x in ids if re.match(re.escape(x) + r"\s*(?:[:;,(\u2013\u2014-]|\.(?!\d))", name)
    ]
    if opens:
        return max(opens, key=len)
    of = [x for x in ids if re.split(r"[. ]", x)[0] == name and (" " not in x or x.endswith(BEST))]
    return of[0] if len(of) == 1 else None


def rulings_said(lines, ids):
    """{a demand's id in one spelling: (one of RULINGS, why)} of the checker's lines that can be read, the
    last one on each of `ids` (ruling_on)."""
    out, ids = {}, [demand_key(x) for x in ids]
    for x in lines:
        ruling, name, note = (
            v if isinstance(v, str) else "" for v in map(x.get, ("ruling", "item", "note"))
        )
        on = ruling_on(name, ids)
        if ruling.strip().lower() in RULINGS and on:
            out[on] = (ruling.strip().lower(), " ".join(note.split()))
    return out


def element_asks(e):
    """(what a rubric's element asks for, the ids of the claims it rests on), as the list holds them."""
    return strip_citations(e["element"]), list(e.get("support") or e.get("either") or ())


def demands_ruled(text, rows, lines, before=()):
    """What a sealed file asks for and marks by, in its order, each with its ruling: [{"id", "item", "n" (an
    element's number, else None), "asks", "support", "main", "ruling" (None: none that can be read), "why"}].
    `rows`: what the checker was given (CHECKS_ASKED); `lines`: his; `before`: what was made optional earlier in
    this preparation (CHECKS_OPTIONAL). Nothing of an item of which he was given nothing."""
    said, out = rulings_said(lines, [r["id"] for r in rows]), []
    listed = [(demand_item(r["id"]), r) for r in rows]
    given = {of for of, _ in listed}
    decided = set()

    def ids(row):
        return [s.get("id") for s in row.get("support") or [] if isinstance(s, dict)]

    for kid, elements in parse_rubrics(text)[0].items():
        main = main_elements(elements)
        if any(opens_with_decision(e.get("element")) for e in elements):
            decided.add(kid)
        for n, e in enumerate(elements, 1):
            if kid not in given:
                break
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
    decided |= {d["item"] for d in out if d["main"]}
    for of, r in listed:
        if "." in r["id"] or "says" in r:
            continue
        ruling, why = said.get(demand_key(r["id"]), (None, ""))
        main = not r["id"].endswith(BEST) or of not in decided
        one = {"id": r["id"], "item": of, "n": None, "asks": r.get("asks"), "support": ids(r)}
        out.append(dict(one, main=main, ruling=ruling, why=why))
    return out


def advice_faults(rows, lines):
    """The findings that the rulings on advice are (`rows`: what the checker was given; `lines`: his): one for each
    line of it that he does not say stands. A sentence is found again by its words, a card by its fact key."""
    ids = [demand_key(r["id"]) for r in rows]
    said, narrowed, out = rulings_said(lines, ids), {}, []
    for x in lines:
        if "ruling" in x and isinstance(x.get("item"), str):
            narrowed[ruling_on(x["item"], ids)] = x.get("narrowed")
    for r in rows:
        ruling, why = said.get(demand_key(r["id"]), (None, ""))
        if "says" not in r or ruling == STANDS:
            continue
        place, _, fact = r["id"].partition(" card ")
        one = {"kind": ADVICE, "item": demand_item(r["id"]), "note": why or ADVICE_HOW[ruling]}
        if fact:
            out.append(dict(one, item=demand_item(place), block="card " + fact))
            continue
        block = r["id"].rsplit(" ", 1)[0]
        more = {"sentence": r["says"], "narrowed": narrowed.get(demand_key(r["id"]))}
        out.append(dict(one, block=block, **{k: v for k, v in more.items() if v}))
    return out


def unruled(demands):
    """The main decisions on which there is no ruling that can be read."""
    return [d for d in demands if d["main"] and d["ruling"] is None]


def unruled_faults(demands):
    """The findings on those, where he was asked twice: each is its author's as it stands, and the examiner's."""
    note = (
        "%s: asked twice, he gives no ruling. Mark it by what its claims support for this patient"
    )
    return [
        {
            "kind": "unruled",
            "item": d["item"],
            "block": "%s model" % d["item"],
            "sentence": d["asks"],
            "note": note % d["id"],
        }
        for d in unruled(demands)
    ]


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
