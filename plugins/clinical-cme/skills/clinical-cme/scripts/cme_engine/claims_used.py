# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""What a round took from the whole claims bank (issues #803 and #804, ADR 0045).

Imports only from modules above it in the module map (`__init__.py`)."""

import json
import os

from .claims import claims_item_subtopic
from .claims_checks import checks_bank_claims, checks_cited, checks_found_claims, checks_slot_part
from .claims_search import live_searches
from .constants import EXPERT_MARK
from .lint import CLAIMS_FOUND_FILE
from .utilities import load_json, read_text
from .work import PLAN_FILE

# ---------------------------------------------------------------- what a round took from the whole bank (issue #803)
#
# The author searches the bank for each side problem of the case and of the questions. Those
# searches name what the round is about, so they are sealed with it: `finish-prepare` packs them by
# part inside the prepared round, with the round's own claims (prepared.py's `own`), `start` puts
# them in the work folder unread, and `save` writes them into the session document, for a part in
# the record only. Nothing of them is printed at any step.

SIDE_KEY = "side"


def side_searches(folder, sealed):
    """What the part `sealed` of the round prepared in `folder` took from searches of the whole bank:
    {"searches": [{"find", "found"}], "demands": [{"demand", "found"}], what the bank was asked to hold
    against (left out when nothing), "other_branches": the ids it cites of claims a search found under
    a sub-topic that no item of the part has}, None when there was no search for it."""
    path = os.path.join(folder, CLAIMS_FOUND_FILE)
    try:
        doc = json.loads(read_text(path)) if os.path.isfile(path) else {}
        items = (load_json(os.path.join(folder, PLAN_FILE)) or {}).get("items") or []
    except ValueError:
        return None
    mine = [n for n, it in enumerate(items, 1) if checks_slot_part(it.get("slot")) == sealed]
    searches, demands = {}, {}
    for some, key in ((searches, "find"), (demands, "demand")):
        for s in doc.get("searches" if key == "find" else "demands") or []:
            if s.get("item") in mine:  # the same words again: as the bank last answered
                some[s[key]] = {key: s[key], "found": s["found"]}
    bank = checks_bank_claims(folder)
    found = {c["id"]: c for c in checks_found_claims(folder) if bank.get(c["id"]) == c}
    own = {claims_item_subtopic(items[n - 1]) for n in mine}
    other = [
        cid
        for cid in checks_cited(folder, sealed)
        if cid in found and str(found[cid].get("point")).split("#")[0] not in own
    ]
    if not searches and not demands and not other:
        return None
    out = {"searches": list(searches.values()), "other_branches": sorted(other)}
    return dict(out, demands=list(demands.values())) if demands else out


def live_claims(work):
    """What the examiner searched for and used while grading (issue #804): {"searches": [{"find",
    "ids"}], "demands": [{"demand", "subtopic", "ids"}] (left out when none), "ms": the time they
    took together, "used": [{"id", "why", "source_line"}]}, None without a search or a use. A claim
    noted twice stands as last noted. The form's own search (form_search_ms) is none of these."""
    searches, demands, ms, used = [], [], 0, {}
    for x in live_searches(work):
        if "used" in x:
            used[x["used"]] = {"id": x["used"], "why": x["why"], "source_line": x["source_line"]}
        elif "form" not in x:
            searches += [{"find": s["find"], "ids": s["ids"]} for s in x["searches"]]
            demands += x.get("demands") or []
            ms += x["ms"]
    if not searches and not demands and not used:
        return None
    out = {"searches": searches, "ms": ms, "used": list(used.values())}
    return dict(out, demands=demands) if demands else out


def form_search_ms(work):
    """The milliseconds that looking for what limits the rubric's elements took as the grading form was
    written (#938), None without such a search."""
    took = [x["ms"] for x in live_searches(work) if "form" in x]
    return sum(took) if took else None


def unnamed_sources(live, sent):
    """How many of the claims used live have no source named in the feedback as sent: their
    address, and for expert opinion its mark with the source's name."""
    lost = 0
    for c in (live or {}).get("used") or []:
        name, _, url = c["source_line"].rpartition(" — ")
        lost += url not in sent or (
            name.startswith(EXPERT_MARK) and EXPERT_MARK.lower() not in sent.lower()
        )
    return lost


def claims_used(parts, graded, live=None):
    """The session document's `claims_used`, None with nothing to say: of the parts of the round
    as recorded (`graded`: their sealed files), `other_branches`, how many claims from other
    branches they cite, `side_searches`, the author's searches, and `demands`, what the author had
    the bank searched against (left out when nothing); and `live` (live_claims). A demand is apart:
    one that nothing limits names no subject the bank lacks (claims_wanted.py). `parts`: the round's
    own (ROUND_CLAIMS_FILE), or None."""
    while_grading = {"live": live} if live else {}
    sides = [
        part[SIDE_KEY]
        for sealed, part in (parts or {}).items()
        if sealed in graded and isinstance(part, dict) and isinstance(part.get(SIDE_KEY), dict)
    ]
    if not sides:
        return while_grading or None
    ids = {cid for s in sides for cid in s.get("other_branches") or []}
    searches = {x["find"]: x for s in sides for x in s.get("searches") or []}
    demands = {x["demand"]: x for s in sides for x in s.get("demands") or []}
    out = dict(while_grading, other_branches=len(ids), side_searches=list(searches.values()))
    return dict(out, demands=list(demands.values())) if demands else out
