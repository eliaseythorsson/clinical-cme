# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""What a round took from the whole claims bank (issue #803, ADR 0045).

Imports only from modules above it in the module map (`__init__.py`)."""

import json
import os

from .claims import claims_item_subtopic
from .claims_checks import checks_bank_claims, checks_cited, checks_found_claims, checks_slot_part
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
    {"searches": [{"find", "found"}], "other_branches": the ids it cites of claims a search found
    under a sub-topic that no item of the part has}, None when there was no search for it."""
    path = os.path.join(folder, CLAIMS_FOUND_FILE)
    try:
        doc = json.loads(read_text(path)) if os.path.isfile(path) else {}
        items = (load_json(os.path.join(folder, PLAN_FILE)) or {}).get("items") or []
    except ValueError:
        return None
    mine = [n for n, it in enumerate(items, 1) if checks_slot_part(it.get("slot")) == sealed]
    searches = {}
    for s in doc.get("searches") or []:
        if s.get("item") in mine:  # the same words again: as the bank last answered
            searches[s["find"]] = {"find": s["find"], "found": s["found"]}
    bank = checks_bank_claims(folder)
    found = {c["id"]: c for c in checks_found_claims(folder) if bank.get(c["id"]) == c}
    own = {claims_item_subtopic(items[n - 1]) for n in mine}
    other = [
        cid
        for cid in checks_cited(folder, sealed)
        if cid in found and str(found[cid].get("point")).split("#")[0] not in own
    ]
    if not searches and not other:
        return None
    return {"searches": list(searches.values()), "other_branches": sorted(other)}


def claims_used(parts, graded):
    """The session document's `claims_used`, None with nothing to say: of the parts of the round
    as recorded (`graded`: their sealed files), `other_branches`, how many claims from other
    branches they cite, and `side_searches`, the author's searches. `parts`: the round's own
    (ROUND_CLAIMS_FILE), or None."""
    sides = [
        part[SIDE_KEY]
        for sealed, part in (parts or {}).items()
        if sealed in graded and isinstance(part, dict) and isinstance(part.get(SIDE_KEY), dict)
    ]
    if not sides:
        return None
    ids = {cid for s in sides for cid in s.get("other_branches") or []}
    searches = {x["find"]: x for s in sides for x in s.get("searches") or []}
    return {"other_branches": len(ids), "side_searches": list(searches.values())}
