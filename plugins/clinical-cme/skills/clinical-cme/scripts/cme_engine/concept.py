# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A round's Under the hood explanation (ADR 0017, rule 17): from the stash to the Library, and which concepts
the learner has had."""

import calendar
import json
import os

from .asides import Asides
from .blueprint import bp_topics, topic_domain
from .claims_checks import checks_used
from .claims_format import claim_expert
from .constants import CLIP_GAP
from .layout import CONCEPTS_KIND, CONCEPTS_PATH, PAGE_PATH
from .lint import (
    citation_ids,
    concept_block,
    concept_keys,
    concept_names,
    hood_parts,
    strip_citations,
)
from .page import page_lists
from .round_text import key_id
from .rubric import elements_aside
from .store import doc_copies
from .usage import under_the_hood_on
from .utilities import CmeError, clip, iso, load_json, parse_date, read_text, save_json
from .work import CONCEPT_FILE, CONCEPT_READY, CONCEPTS_PAST, PLAN_FILE, store_file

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
    ids taken out, and the sources of the claims it cites in their place, each once, in the text's order.
    With it what its concept is called (`concept`, `also`), by which the next ones are chosen."""
    written = read_text(os.path.join(folder, CONCEPT_FILE))
    (kid, body), names = concept_block(written), concept_names(written)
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
        **({"concept": names[0], "also": names[1]} if names else {}),
    }


def _in_form(doc):
    return (
        isinstance(doc, dict)
        and doc.get("v") == 1
        and all(isinstance(doc.get(k), str) and doc[k] for k in ("item", "title", "text"))
        and isinstance(doc.get("sources"), list)
        and all(isinstance(x, dict) for x in doc["sources"])
        and isinstance(doc.get("concept", ""), str)
        and isinstance(doc.get("also", []), list)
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
    """What `save` keeps in the session document as `under_the_hood`: {"item", "topic", "title", "text", "sources",
    "concept", "also"},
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
            kept = {
                k: held[k]
                for k in ("title", "text", "sources", "concept", "also")
                if held.get(k) is not None
            }
            return dict({"item": held["item"], "topic": it.get("topic")}, **kept)
    return None


# ---------------------------------------------------------------- which concepts the learner has had (#931)
#
# None comes back within CONCEPT_REST_MONTHS calendar months of the day it was last given, counted by concept and not
# by title; after that it may, written afresh. What counts is the session document (concept_given): its day is the day
# the round was played, and an explanation that was prepared and not given is in none. From it `save` lists the
# explanation with its names in the page file, as a new round's reading. The next preparation takes the rounds listed
# there that it lacks into a file of its own in the store (CONCEPTS_PATH, one row a round), which nothing else
# reads, so that neither the ledger nor a visit to the page grows with it; an older round's note is one of them, by
# its title. The ledger holds the generation of the file last written (CONCEPTS_GEN): a job that did not read it
# goes by the page file's rounds and writes nothing over it.

CONCEPT_REST_MONTHS = 4
CONCEPTS_GEN = "concepts_gen"
CONCEPT_HINTS = 8  # of each kind, in the plan


def concept_row(e):
    """One round's explanation or note, {"session", "date", "concept", "also"}, from a row of the file or an entry
    of the page's library; None for anything else."""
    e = e if isinstance(e, dict) else {}
    given = parse_date(e.get("date"))
    name = " ".join(str(e.get("concept") or e.get("title") or "").split())
    if not (given and name and isinstance(e.get("session"), str)):
        return None
    also = e.get("also") if isinstance(e.get("also"), list) else []
    also = [x for x in also if isinstance(x, str) and x.strip()]
    row = {"session": e["session"], "date": iso(given), "concept": name, "also": also}
    long = e.get(
        "minutes"
    )  # of an explanation: for the page, should it lose it (page.page_named_again)
    return dict(row, minutes=long) if isinstance(long, int) and not e.get("text") else row


def concepts_read(work, info, st):
    """({session: row} of every round so far, {the sessions the store's file holds}, the generation that file was read
    at). The generation is None when the ledger knows a newer file than this job has read: then the rounds of the
    page file are what there is to go by."""
    own, docs = doc_copies(work, info, CONCEPTS_PATH)
    docs = [d for d in ([own] if own is not None else docs) if isinstance(d, dict)]
    docs = [d for d in docs if d.get("kind") == CONCEPTS_KIND and isinstance(d.get("given"), list)]
    docs.sort(key=lambda d: int(d.get("gen") or 0))
    listed = page_lists(store_file(work, info, PAGE_PATH))["library"]
    held = {r["session"]: r for d in docs for r in map(concept_row, d["given"]) if r}
    rows = {
        r["session"]: r
        for e in listed
        if e["kind"] == "under_the_hood"
        for r in [concept_row(e)]
        if r
    }
    gen = int(docs[-1].get("gen") or 0) if docs else 0
    return dict(rows, **held), set(held), gen if gen >= int(st.get(CONCEPTS_GEN) or 0) else None


def concepts_had(rows, today):
    """The concepts of `rows` (concept_row), each once whatever it was called, last given first: {"concept", "also",
    "last": the day it was last given, "times"}, and `recent` true while it may not come back."""
    out = []
    for r in sorted(rows, key=lambda r: (r["date"], r["session"]), reverse=True):
        names = [r["concept"]] + r["also"]
        keys = concept_keys(*names)
        x = next((x for x in out if x["keys"] & keys), None)
        if x is None:
            rest = today < months_after(parse_date(r["date"]), CONCEPT_REST_MONTHS)
            x = {"concept": names[0], "also": [], "last": r["date"], "times": 0, "keys": set()}
            out.append(dict(x, recent=True) if rest else x)
            x = out[-1]
        x["also"] += [n for n in names if n != x["concept"] and n not in x["also"]]
        x["times"] += 1
        x["keys"] |= keys
    return [{k: v for k, v in x.items() if k != "keys"} for x in out]


def months_after(day, n):
    """The same day `n` calendar months later, or that month's last when it has no such day."""
    year, month = divmod(day.year * 12 + day.month - 1 + n, 12)
    last = calendar.monthrange(year, month + 1)[1]
    return day.replace(year=year, month=month + 1, day=min(day.day, last))


def concepts_for_author(work, info, st, plan, today, folder):
    """The plan's `concepts`, for a round that has an explanation: {"recent": what may not be explained now, each
    {"concept", "also", "given"}, "hints": concept_hints}. Every concept explained so far goes into the folder
    (CONCEPTS_PAST), for the author to search and the checker to judge by."""
    had = concepts_had(concepts_read(work, info, st)[0].values(), today)
    with open(os.path.join(folder, CONCEPTS_PAST), "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in had))
    recent = [x for x in had if x.get("recent")]
    return {
        "recent": [
            {"concept": x["concept"], "also": x["also"], "given": x["last"]} for x in recent
        ],
        "hints": concept_hints(st, plan),
    }


def concept_hints(st, plan):
    """What the learner has missed, which may tip the author's choice: `open_gaps`, each with `again` when a later round
    missed it too; and `repeated_errors`, the topics that went wrong in two rounds or more of this review period and
    the last, with what was missed where the ledger still says so. The topics of the round's items come first, then
    those of the same areas, of each the newest; CONCEPT_HINTS of each kind at most."""
    topics, items = bp_topics(st), [x for x in plan.get("items") or [] if isinstance(x, dict)]
    asked = {x.get("topic") for x in items}
    areas = {x.get("domain") or topic_domain(st, x.get("topic") or "", topics) for x in items}

    def label(tid):
        return (topics.get(tid) or (st.get("topics") or {}).get(tid) or {}).get("label") or tid

    def near(tid):
        return 0 if tid in asked else 1 if topic_domain(st, tid, topics) in areas else 2

    gaps, missed = [], {}
    for g in reversed(st.get("gaps") or []):
        if g.get("topic") and g.get("gap"):
            again = bool(g.get("last_retested")) or str(g.get("opened")) < str(g.get("date"))
            row = {"topic": label(g["topic"]), "gap": clip(g["gap"], CLIP_GAP)}
            gaps.append((near(g["topic"]), not again, dict(row, again=True) if again else row))
    for s in reversed((st.get("previous") or []) + (st.get("sessions") or [])):
        for it in s.get("items") or []:
            errors = (it.get("coding") or {}).get("errors") or []
            if it.get("topic") and (errors or it.get("correct") is False):
                rounds, said = missed.setdefault(it["topic"], (set(), {}))
                rounds.add(s.get("id"))
                said.update((e["element"], 1) for e in errors if e.get("element"))
    errors = [
        (
            near(tid),
            -len(rounds),
            {"topic": label(tid), "rounds": len(rounds), "missed": list(said)[:3]},
        )
        for tid, (rounds, said) in missed.items()
        if len(rounds) > 1
    ]
    return {
        name: [row for _, _, row in sorted(rows, key=lambda x: x[:2])[:CONCEPT_HINTS]]
        for name, rows in (("open_gaps", gaps), ("repeated_errors", errors))
    }


def concepts_to_keep(work, info, st, today):
    """[(CONCEPTS_PATH, the file with the rounds it lacked)] for the commit step, its generation noted in the ledger;
    [] when it lacks none, or was not read."""
    rows, held, gen = concepts_read(work, info, st)
    if gen is None or not set(rows) - held:
        return []
    st[CONCEPTS_GEN] = gen + 1
    given = sorted(rows.values(), key=lambda r: (r["date"], r["session"]))
    doc = {"kind": CONCEPTS_KIND, "v": 1, "gen": gen + 1, "updated": iso(today), "given": given}
    return [(CONCEPTS_PATH, doc)]
