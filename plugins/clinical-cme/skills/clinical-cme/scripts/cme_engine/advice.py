# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""What a round advises beside what it asks for: the sentences of its kits and the cards that tell the learner to
do something (issue #941, ADR 0053)."""

import os
import re

from .card_readings import card_statement
from .cards import parse_cards
from .claims_limits import CARD_DOES, LIMIT_BARE, DemandNames, acts_of, announces_plan, text_advises
from .claims_search import item_blueprints
from .keys import parse_key_headers
from .lint import BLOCK_CONCEPT, BLOCK_HOOD, citation_ids, strip_citations
from .mending import kit_sentences, sentence_key
from .round_text import key_id
from .subjects import SubjectIndex, subject_list
from .utilities import read_text
from .work import KIT_FOR

# ---------------------------------------------------------------- what is listed of a kit
#
# The checker rules on each action of a rubric (#940). Advice stands elsewhere too: in the round of #936 it was a
# sentence of another element's teaching that told the learner to repeat a test, on a claim that only lists it.
# So his list holds, after the actions, the sentences of prepared blocks and the cards that **give advice**
# (claims_limits.text_advises: an order, `should`, `is given`, something named with the patient's going home; in a
# model answer or under `Plan:` a test or a drug that is named) **and ask for more than the item does**.
#
# More than the item does: it names a test, a drug or a step that no action of the item's rubric, nor its keyed
# option or best answer, names; or it asks for an act on one that none of them asks for (`repeat torvin`, where
# the rubric has `measure torvin`; acts_of). So neither a threshold, a mechanism nor the dose of a drug that the
# item gives is on the list. An optional action counts for nothing here, as it is advised to nobody.
#
# Advice that says no more than the item is not listed a second time: **it stands or falls with the action**
# (advice_fallen). One that was made optional takes its own teaching with it (#940); the model answer, another
# element's teaching or a card may give the same advice, and is treated as advice that was ruled out.
#
# **A sentence is settled when its own claim says to do just that** (said_by_its_claim): a claim that it cites gives
# the advice, and names nothing else to do. One that names more is one of several, and a sentence that takes one
# of them from it is what this is for. What limits a settled one is looked for as for any, and it is listed with
# the nearest of that, as far as the room of the list goes (demands.ADVICE_ROOM); a large bank limits nearly every
# advice somewhere, in some patient. Else the item check, which holds the sentence against that claim, is enough.
# A card is drilled for months: each one is listed.
#
# The rule is one on words. What it misses is held against its claims by the item check as every sentence is, and
# what it lists for nothing costs the checker a line. The Under the hood explanation is on no patient, and not read.

# `an ECG, a urine test and torvin`: names that the subject list does not know are told to be several by this alone
_SEVERAL_RE = re.compile(r"[^,;]+,\s[^,;]+(?:,\s*|\s)(?:and|or)\s", re.I)
MODEL = "model"  # the block that says what to do: a test or a drug named there is advice
NOT_ON_A_PATIENT = (BLOCK_HOOD, BLOCK_CONCEPT)


def finder_of(st):
    """DemandNames by the subject list that ships and the blueprints of the ledger `st`."""
    return DemandNames(SubjectIndex(subject_list()), *item_blueprints(st))


# to the subject list a word like these beside a name that it does not know is one more thing to do
_ONLY_HOW = frozenset(
    (
        *(
            "measured",
            "taken",
            "given",
            "started",
            "checked",
            "repeated",
            "done",
            "performed",
            "used",
            "ordered",
        ),
        *("tested", "drawn", "sent", "added", "read", "level", "levels", "value", "values"),
    )
)


def things_in(said, finder, sid):
    """What a text asks for, as DemandNames.asked has it, and what is named beside it where the list has it as a
    test or a drug (`aspirin is given with a statin`); `treat early` names nothing to do."""
    parts = finder.asked(said, sid)
    parts += [(q, []) for _, beside in parts for q in beside if q.labels and not q.condition]
    parts = [x for x in parts if not set(x[0].labels or "-") <= LIMIT_BARE]
    some = [x for x in parts if x[0].labels or {w.low for w in x[0].words} - _ONLY_HOW]
    return some or parts


def asks_for_more(said, demands, finder, sid):
    """Whether a text asks for more than `demands`, what the item asks for: for a thing that none of them names, or
    for an act on one that none of those asks for. `finder`: DemandNames; `sid`: the item's sub-topic."""
    things = things_in(said, finder, sid)
    on = [d for d in demands if any(finder.found([x], d) for x in things)]
    new = [x for x in things if not any(finder.found([x], d) for d in on)]
    return bool(things) and bool(new or acts_of(said) - {act for d in on for act in acts_of(d)})


def said_by_its_claim(said, statements, finder, sid):
    """Whether one of `statements`, the claims that a sentence cites, gives the same advice and names nothing else to
    do (the comment above)."""
    things, several = things_in(said, finder, sid), _SEVERAL_RE.search(said)
    for claim in statements:
        more = [x for x in things_in(claim, finder, sid) if not finder.found([x], said)]
        if (
            text_advises(claim, finder.names)
            and acts_of(said) <= acts_of(claim)
            and all(finder.found([x], claim) for x in things)
            and not more
            and (several or not _SEVERAL_RE.search(claim))
        ):
            return True
    return False


def _card_gives_advice(card, names):
    """What a card says, when it tells the learner to do something, by its sentence, its context or its fact key
    (`…/repeat`, `…/first-line`); else None."""
    says, context = card_statement(card), " ".join(str(card.get("context") or "").split())
    if text_advises(context, names):
        return "%s (%s)" % (says, context)
    by_key = CARD_DOES & set(str(card.get("fact") or "").split("/")[1:])
    return says if by_key or text_advises(says, names) else None


def _card_topic(card, headers):
    """The sub-topic or topic of a card: its item's, else the first of its tags (a rewrite, a card of the round's
    discussion)."""
    h = headers.get(card.get("item")) or {}
    return h.get("subtopic") or h.get("topic") or (card.get("tags") or [None])[0]


def cards_that_advise(text, finder):
    """[{"card": its fact key, "says", "sid"}] of the cards of `text` that tell the learner to do something: of those
    he asked for, which belong to no rubric."""
    out = []
    for card in parse_cards(text)[0]:
        says = card.get("fact") and _card_gives_advice(card, finder.names)
        if says:
            out.append({"card": card["fact"], "says": says, "sid": _card_topic(card, {})})
    return out


def kit_advice(kit, headers, finder, source=None, was=()):
    """All that a kit advises, in order: [{"id": `case.4 teach 2`, the block and the number of its sentence, or
    `Q1 card <fact key>`, "item", "block", "sentence"? (as it stands there), "says", "support": [claim ids], "sid"}].
    `headers`: parse_key_headers of its sealed file; `was`: [(block, sentence)] that the mending took out of it."""
    count, out = {}, []
    some = [*kit_sentences(kit), *((block, None, sentence) for block, sentence in was)]
    for n, (block, over, sentence) in enumerate(some, len(was) - len(some)):
        count[block] = count.get(block, 0) + 1
        item, kind = key_id(re.split(r"[. ]", block)[0]), block.rsplit(" ", 1)[-1]
        says = " ".join(strip_citations(sentence).split())
        plan = kind == MODEL or announces_plan(over) or n >= 0
        if kind in NOT_ON_A_PATIENT or not text_advises(says, finder.names, plan):
            continue
        h = headers.get(item) or {}
        one = {"id": "%s %d" % (block, count[block]), "item": item, "block": block}
        one.update(sentence=sentence, says=says, support=citation_ids(sentence))
        out.append(dict(one, sid=h.get("subtopic") or h.get("topic")))
    for card in parse_cards(kit, source)[0]:
        says = card.get("fact") and _card_gives_advice(card, finder.names)
        if says:
            one = {"id": "%s card %s" % (card["item"], card["fact"]), "item": card["item"]}
            one.update(block="card " + card["fact"], says=says, sid=_card_topic(card, headers))
            out.append(dict(one, support=citation_ids("[%s]" % (card.get("claims") or ""))))
    return out


def advice_given(folder, sealed, demands, finder, statements, his, items=None):
    """What a part's kit advises beyond what its items ask for (the comment above): [{"id", "says", "support", "item",
    "sid", "settled"}] of kit_advice. `demands`: what counts, or did until it fell; `finder`: finder_of;
    `statements`: {claim id: what it says}; `his`: {(block, sentence_key)} of the sentences that the checker himself
    narrowed, not listed again: nobody asks him about his own words; `items`: those alone, when given."""
    if sealed not in KIT_FOR:  # the explanation
        return []
    path = os.path.join(folder, KIT_FOR[sealed])
    kit = read_text(path) if os.path.isfile(path) else ""
    headers = parse_key_headers(read_text(os.path.join(folder, sealed)), sealed)[0]
    asked, out = {}, []
    for d in demands:
        asked.setdefault(d["item"], []).append(d["what"])
    for x in kit_advice(kit, headers, finder, KIT_FOR[sealed]):
        if (items is not None and x["item"] not in items) or (
            (x["block"].lower(), sentence_key(x.get("sentence"))) in his
        ):
            continue
        if not asks_for_more(x["says"], asked.get(x["item"], ()), finder, x["sid"]):
            continue
        theirs = [statements[cid] for cid in x["support"] if statements.get(cid)]
        settled = "sentence" in x and said_by_its_claim(x["says"], theirs, finder, x["sid"])
        one = {k: x[k] for k in ("id", "item", "says", "support", "sid")}
        out.append(dict(one, settled=settled))
    return out


def advice_fallen(advice, stand, fell, finder):
    """[(a row of `advice`, the action that fell)]: what says no more than an action of its item that was made
    optional, and more than those that stand. It was on no list, as it stood or fell with that action, and the
    teaching written for the action is not all that gives it: the model answer does, or another element's. `stand`,
    `fell`: [{"item", "asks"}]."""
    out = []
    for x in advice:
        down = [d for d in fell if d["item"] == x["item"]]
        up = [d["asks"] for d in stand if d["item"] == x["item"]]
        if not down or not asks_for_more(x["says"], up, finder, x["sid"]):
            continue
        by = [d for d in down if not asks_for_more(x["says"], up + [d["asks"]], finder, x["sid"])]
        if by or not asks_for_more(x["says"], up + [d["asks"] for d in down], finder, x["sid"]):
            out.append((x, (by or down)[0]))
    return out
