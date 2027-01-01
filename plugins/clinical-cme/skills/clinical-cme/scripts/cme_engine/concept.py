# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A round's Under the hood explanation, from the stash to the Library (ADR 0017, rule 17)."""

import os

from .asides import Asides
from .claims_checks import checks_used
from .claims_format import claim_expert
from .lint import citation_ids, concept_block, hood_parts, strip_citations
from .round_text import key_id
from .rubric import elements_aside
from .usage import under_the_hood_on
from .utilities import CmeError, load_json, read_text, save_json
from .work import CONCEPT_FILE, CONCEPT_READY, PLAN_FILE

# ---------------------------------------------------------------- how it reaches the learner (#930)
#
# The author writes it once (CONCEPT_FILE), the checker reads it and the engine mends it
# (claims_checks._compose_concept). `finish-prepare` packs it inside the prepared round as the learner will
# read it (concept_ready), `start` puts it in the work folder (concept_take), tied to the plan by the prepared
# round's key as the round's own claims are, and `save` moves it into the session document (concept_given), from
# which the page lists it in the Library. Until then it is in no file the examiner reads and in nothing
# that is printed. It goes with its item: a round that ends before that item keeps it sealed.

CONCEPT_KEY = "concept"  # in the prepared round's payload, and in the plan's `prepared`: the key that ties them


def concept_source(claim):
    """A claim's source as the Library lists it: {"title", "by", "year", "link"}, and `expert` on expert
    opinion (#794); None for a claim that names none."""
    src = claim.get("source") if isinstance(claim.get("source"), dict) else {}
    text = {k: " ".join(str(src.get(k) or "").split()) for k in ("title", "body")}
    url = claim.get("url") if isinstance(claim.get("url"), str) else ""
    title, by = text["title"] or text["body"], text["body"] if text["title"] else ""
    if not title:
        return None
    return {
        "title": title,
        "by": by or None,
        "year": src.get("year") if isinstance(src.get("year"), int) else None,
        "link": url.strip() if url.strip().lower().startswith(("http://", "https://")) else None,
        **({"expert": True} if claim_expert(claim) else {}),
    }


def concept_ready(folder):
    """The explanation in `folder` as the learner reads it, {"v": 1, "item", "title", "text", "sources"}: its claim
    ids taken out, and the sources of the claims it cites in their place, each once, in the text's order."""
    kid, body = concept_block(read_text(os.path.join(folder, CONCEPT_FILE)))
    title, text = hood_parts(body)
    claims, sources, seen = checks_used(folder), [], set()
    for cid in citation_ids(text):
        src = concept_source(claims.get(cid) or {})
        # two places on one page are one source
        known = src and (src["title"], src["by"], src["year"], (src["link"] or "").split("#")[0])
        if src and known not in seen:
            seen.add(known)
            sources.append(src)
    return {
        "v": 1,
        "item": kid,
        "title": title,
        "text": strip_citations(text),
        "sources": sources,
    }


def _in_form(doc):
    return (
        isinstance(doc, dict)
        and doc.get("v") == 1
        and all(isinstance(doc.get(k), str) and doc[k] for k in ("item", "title", "text"))
        and isinstance(doc.get("sources"), list)
        and all(isinstance(x, dict) for x in doc["sources"])
    )


def concept_take(work, plan, doc, key):
    """A prepared round is taken: its explanation (`doc`, from the payload) into the work folder, under the
    key that the plan, changed in place, holds too. Nothing of it is printed. One not in form is none."""
    plan["prepared"].pop(CONCEPT_KEY, None)
    if _in_form(doc):
        plan["prepared"][CONCEPT_KEY] = key
        save_json(dict(doc, key=key), os.path.join(work, CONCEPT_READY))


SET_ASIDE = "left out of the page's list: something of its item was set aside, or it names an optional action"


def _not_to_be_told(rnd, it, held, st):
    """May the explanation hold what the feedback on its item `it` advises nobody to do? Nobody reads it for that
    before the page shows it: so it stays sealed where the examiner set something aside (#938), and where it
    names the thing of an optional action (#939), which most items have."""
    if any(not a.get("optional") for a in elements_aside(it)):
        return True
    some = [x for x in rnd["items"] if isinstance(x, dict)]
    return bool(Asides(some, st).named(it.get("key"), "%s\n%s" % (held["title"], held["text"])))


def concept_given(work, st, rnd, kept_off=None):
    """What `save` keeps in the session document as `under_the_hood`: {"item", "topic", "title", "text", "sources"},
    when the plan's round brought an explanation and the item it belongs to is in the round as recorded (`rnd`).
    None otherwise: it stays sealed with that item, or since the learner has turned it off meanwhile, or since
    it may hold what the feedback advises nobody to do (_not_to_be_told; `kept_off`, a list, is told so)."""
    if not under_the_hood_on(st):
        return None
    try:
        held = load_json(os.path.join(work, CONCEPT_READY))
        taken = load_json(os.path.join(work, PLAN_FILE)).get("prepared") or {}
    except (CmeError, OSError, AttributeError):
        return None
    if not _in_form(held) or taken.get("used") is not True:
        return None
    if not held.get("key") or held["key"] != taken.get(CONCEPT_KEY):
        return None
    for it in rnd.get("items") or []:
        if isinstance(it, dict) and key_id(it.get("key") or "") == key_id(held["item"]):
            if _not_to_be_told(rnd, it, held, st):
                if kept_off is not None:
                    kept_off.append(SET_ASIDE)
                return None
            kept = {k: held[k] for k in ("title", "text", "sources")}
            return dict({"item": held["item"], "topic": it.get("topic")}, **kept)
    return None
