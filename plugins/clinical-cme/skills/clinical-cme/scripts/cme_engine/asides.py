# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""What the examiner set aside, found again in the round's other texts (issue #938, spec #936)."""

import re

from .card_readings import card_statement
from .cards import cloze_blanks
from .claims_limits import DemandNames
from .claims_search import item_blueprints
from .rubric import element_costs, elements_aside, elements_counted
from .subjects import SubjectIndex, subject_list

# ---------------------------------------------------------------- what was set aside, in the round's other texts
#
# A text of the same item only: another item's is on another patient. Blocks, steps, reading notes and gaps
# are found by name and shown to the examiner, never changed. A card is different: nobody reads it
# between the save and the deck, so one that tells the learner to do what was set aside is held back and
# named. The same thing may be asked for twice in an item, once with reason; the examiner is therefore
# quoted the action, never the thing alone, and a card that is nearer to the action that counts goes out; one
# as near to an action that the learner missed goes out with a warning.

# the parts of a fact key that make its card one on whether or when a thing is done
_CARD_DOES = frozenset(
    (
        *("indication", "indications", "timing", "when", "repeat", "interval", "frequency"),
        *("monitoring", "follow-up", "first-line", "first-test", "choice", "test-of-choice"),
        *("workup", "work-up"),
    )
)


class Asides:
    """The actions set aside in the items of a grading form: `of`, {key: elements_aside(item)}, each with
    `known`, whether there is anything in it that other text can be searched for. `st`: the ledger."""

    def __init__(self, items, st=None):
        self.of = {it["key"]: elements_aside(it) for it in items if it.get("key")}
        self.counted = {
            it["key"]: [
                (str(e.get("element") or ""), element_costs(e))
                for _, e in elements_counted(it.get("rubric"))
            ]
            for it in items
            if self.of.get(it.get("key"))
        }
        self.asked = {}
        if not self.counted:
            return
        self.finder = DemandNames(SubjectIndex(subject_list()), *item_blueprints(st or {}))
        for it in items:
            for a in self.of.get(it.get("key")) or ():
                sid = it.get("subtopic") or it.get("topic")
                self.asked[a["id"]] = self.finder.asked(a["what"], sid)
                a["known"] = bool(self.asked[a["id"]])

    def named(self, key, text):
        """Those set aside in item `key` whose thing `text` names."""
        return [
            a for a in self.of.get(key) or () if self.finder.found(self.asked[a["id"]], text or "")
        ]

    def told_by(self, card):
        """The action set aside that a card of the kit tells the learner to do, or None. The card has to be on
        its thing: the subject of its fact key, or what the learner fills in; a thing only mentioned (`give
        dranol when torvin is high`) is no ground. With `doubt` when the card fits as well an action on the same
        thing that was marked down: what the learner missed is taught."""
        says, fact = card_statement(card), str(card.get("fact") or "").split("/")
        filled = " ; ".join(answer for _, answer in cloze_blanks(str(card.get("cloze") or "")))
        on = {a["id"] for a in self.named(card.get("item"), fact[0].replace("-", " "))}
        doubt = None
        for a in self.of.get(card.get("item")) or ():
            asked = self.asked[a["id"]]
            if a["id"] not in on and not self.finder.found(asked, filled):
                continue
            does = a["id"] in on and bool(_CARD_DOES & set(fact[1:]))
            if not self.finder.asks_for(asked, says, does):
                continue
            counted = [(x, down) for x, down in self.counted[card["item"]] if a["what"] not in x]
            nearer = self.finder.nearer(asked, says, a["what"], [x for x, _ in counted])
            if nearer is None or nearer < 0:
                return a
            missed = self.finder.nearer(asked, says, a["what"], [x for x, down in counted if down])
            if nearer == 0 and missed != 0:
                return a
            if nearer == 0:
                doubt = doubt or dict(a, doubt=True)
        return doubt


def quoted(asides):
    """`case.2: "measure torvin"`, of each of `asides`, safe inside a comment."""
    said = "; ".join('%s: "%s"' % (a["id"], a["what"]) for a in asides)
    return re.sub(r"-{2,}>?", "\u2013", said)
