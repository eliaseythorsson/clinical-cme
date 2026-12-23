# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Notes for gaps from before ADR 0042: what the learner believed, and where."""

import json
import os
import re

from .blueprint import bp_topics
from .layout import PAGE_PATH, session_path
from .misconceptions import (
    GAP_NOTE_MAX,
    ITEM_RE,
    ORIGIN,
    OVERRULED,
    PAST_NOTES,
    POINT_RE,
    gap_note,
    item_key,
    noted,
    one_line,
    overruled,
)
from .page import page_lists
from .scheduling import adjusted_item_mastery, number_gaps
from .store import NEUTRAL, commit
from .utilities import die, is_case, load_json, save_json, today_from
from .work import current_ledger, job, refuse_newer, store_copy_file, store_file

# ---------------------------------------------------------------- notes for old gaps (ADR 0042)
#
# A gap from before origins were kept, open or closed, names neither its round nor what the learner
# believed. `misconceptions --list FILE` writes each with the rounds it may have come from: a round
# of the day the gap was last written (an open one) or first opened, else, for a closed one, a round
# up to the day it closed; with an item on its topic, on its sub-topic when both name one, not
# answered well. The assistant reads that round's document, fills in `session`, `item`, `had`,
# `right` and `point`, or leaves the entry blank when it is not sure, and the owner reads the list
# before `misconceptions --notes FILE` stores it. An entry whose round and item are not among its
# candidates is refused.
#
# Left out, and never said why: a gap from the deck, one only the learner reported or closed
# themselves, one on which their version stands, and one whose only item was a hidden retest. The
# file is the assistant's, in the work folder; what is printed is counts, so that nothing of an
# open gap reaches the conversation.

OLD_GAPS_KIND = "old_gaps"
DECK_GAP_RE = re.compile(r"^A flashcard on this topic failed ")
TRANSCRIPT_ITEM_RE = re.compile(r"\bQ([1-9]\d?)\b")


def item_keys(items):
    """The key id of each recorded item, in order: its own, else by its place among the short
    questions (a round recorded before the ledger kept the keys)."""
    out, n = [], 0
    for it in items:
        n += not is_case(it)
        out.append(item_key(it) or "Q%d" % n)
    return out


def _wanted(g):
    """Whether gap `g`, open or closed, lacks a note and may have one."""
    if not isinstance(g, dict) or not g.get("id") or g.get("partial"):
        return False
    text = g.get("gap") or g.get("note") or ""
    sources = g.get("source") or []
    origin = g.get(ORIGIN) or {}
    return not (
        noted(origin)
        or origin.get(OVERRULED)
        or g.get("closed_by") == "learner"
        or "deck" in sources
        or DECK_GAP_RE.match(text)
        or sources == ["self"]
    )


def old_gaps(st):
    from_deck = {
        (e.get("gap"), e.get("date"))
        for e in ((st.get("deck") or {}).get("struggled") or {}).values()
        if isinstance(e, dict)
    }
    return [
        g
        for g in st["gaps"] + st["resolved"]
        if _wanted(g) and (g.get("id"), g.get("opened")) not in from_deck
    ]


def _rounds(work, info, st):
    """The rounds a gap may have come from, by id: {"date", "items": [(key, topic, sub-topic,
    well, hidden)], "doc": the document's path or None}: the ledger's, and older ones whose
    document is in the store copy."""
    out = {}
    listed = page_lists(store_file(work, info, PAGE_PATH))["sessions"]
    elsewhere = {e["id"] for e in listed if e.get("url")}  # no document for the page to open
    for s in st["previous"] + st["sessions"]:
        if s.get("id") in elsewhere:
            continue
        items = s.get("items") or []
        out[s["id"]] = {
            "date": s.get("date"),
            "items": [
                (
                    k,
                    it.get("topic"),
                    it.get("subtopic"),
                    adjusted_item_mastery(it)[0] >= 4,
                    bool(it.get("pair")),
                )
                for k, it in zip(item_keys(items), items)
            ],
        }
    store = info.get("store")
    folder = os.path.dirname(store_copy_file(store, session_path("S0001")) or "") or os.path.join(
        store or "", "data", "sessions"
    )
    for n in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if n.endswith(".json") and n[:-5] not in out and n[:-5] not in elsewhere:
            doc = load_json(os.path.join(folder, n))
            if not isinstance(doc, dict) or doc.get("id") != n[:-5]:
                continue
            text = str(doc.get("transcript") or "")
            keys = ["Q%s" % q for q in sorted(set(TRANSCRIPT_ITEM_RE.findall(text)), key=int)]
            out[doc["id"]] = {
                "date": doc.get("date"),
                "items": [
                    (k, t, None, False, False)
                    for t in doc.get("topics") or []
                    for k in keys + ["case"]
                ],
            }
    for sid, r in out.items():
        r["doc"] = store_file(work, info, session_path(sid))
    return out


def candidates(g, rounds, won):
    """The rounds and items gap `g` may have come from, [(session, item)], the likeliest first."""

    def on(dates):
        found = []
        for sid, r in rounds.items():
            if not r["date"] or not dates(r["date"]):
                continue
            mine = [i for i in r["items"] if i[1] == g.get("topic") and not i[3]]
            exact = [i for i in mine if g.get("subtopic") and i[2] == g["subtopic"]]
            mine = exact or [i for i in mine if not (g.get("subtopic") and i[2])]
            found += [
                (sid, i[0])
                for i in mine
                if not i[4] and not {(sid, i[0], i[1]), (sid, None, i[1])} & won
            ]
        return found

    written, opened, closed = g.get("date"), g.get("opened"), g.get("resolved")
    return (
        (written and on(lambda d: d == written))
        or (opened and on(lambda d: d == opened))
        or (closed and on(lambda d: str(opened or "") <= d <= closed))
        or []
    )


def cmd_misconceptions(args):
    """Notes for the gaps that have none: --list writes them with their candidate rounds into a
    file for the assistant to fill, --notes stores a filled one. Prints counts and the file only:
    never a gap, its topic or whether it is open."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    if bool(args.list) == bool(args.notes):
        die("misconceptions takes --list FILE or --notes FILE")
    refuse_newer(st, work)
    number_gaps(st)
    rounds, won = _rounds(work, info, st), overruled(st)
    gaps = {g["id"]: (g, candidates(g, rounds, won)) for g in old_gaps(st)}
    if args.list:
        rows, unread = [], set()
        labels = bp_topics(st)
        for gid, (g, found) in gaps.items():
            if not found:
                continue
            unread |= {sid for sid, _ in found if not rounds[sid]["doc"]}
            rows.append(
                {
                    "gap": gid,
                    "topic": g.get("topic"),
                    "label": (labels.get(g.get("topic")) or {}).get("label"),
                    "subtopic": g.get("subtopic"),
                    "text": g.get("gap") or g.get("note"),
                    "candidates": [
                        {"session": s, "item": i, "file": rounds[s]["doc"]} for s, i in found
                    ],
                    "session": found[0][0] if len(found) == 1 else None,
                    "item": found[0][1] if len(found) == 1 else None,
                    "had": "",
                    "right": "",
                    "point": None,
                }
            )
        save_json(
            {
                "kind": OLD_GAPS_KIND,
                "how": "For the assistant alone: never show or read out this file before a round. "
                "Per gap: read the candidate round's document, set `session` and `item` to the "
                "candidate it came from, and write `had` (what the learner believed or did) and "
                '`right` (what is right), one plain sentence each to the learner ("you"), at most '
                "%d characters, only what that document says; `point`, the number (①) of the "
                "feedback's point it rests on, or null. Not sure: leave `had` and `right` empty. "
                "The owner reads the list before it is stored." % GAP_NOTE_MAX,
                "sessions_not_read": sorted(unread),
                "gaps": sorted(rows, key=lambda r: (r["topic"] or "", r["gap"])),
            },
            args.list,
        )
        print(
            json.dumps(
                {
                    "ok": True,
                    "file": os.path.abspath(args.list),
                    "to_note": len(rows),
                    "sure": sum(1 for r in rows if r["session"]),
                    "without_a_match": len(gaps) - len(rows),
                    "sessions_not_read": len(unread),
                }
            )
        )
        return
    doc = load_json(args.notes)
    rows = doc.get("gaps") if isinstance(doc, dict) and doc.get("kind") == OLD_GAPS_KIND else None
    if not isinstance(rows, list):
        die("--notes: not a file that `misconceptions --list` wrote")
    stored, blank, refused = 0, 0, {}
    taken = {
        (e.get("topic"), o["session"], o.get("item"), o.get("subtopic") or e.get("subtopic"))
        for e, o in [(g, g.get(ORIGIN)) for g in st["gaps"] + st["resolved"]]
        + [(n, n) for n in st.get(PAST_NOTES) or []]
        if noted(o)
    }
    for n, r in enumerate(rows, 1):
        r = r if isinstance(r, dict) else {}
        if not one_line(r.get("had")) and not one_line(r.get("right")):
            blank += 1
            continue
        g, found = (
            gaps.pop(r.get("gap"), (None, ())) if isinstance(r.get("gap"), str) else (None, ())
        )
        point = r.get("point")
        why = (
            "no such gap, or it has a note"
            if g is None
            else "the session and item are not among its candidates"
            if not ITEM_RE.match(str(r.get("item")))
            or (r.get("session"), r.get("item")) not in found
            else "the session's document was not read"
            if not rounds[r["session"]]["doc"]
            else "had and right are both needed"
            if not gap_note(r)
            else "had or right is over %d characters" % GAP_NOTE_MAX
            if max(len(one_line(r["had"])), len(one_line(r["right"]))) > GAP_NOTE_MAX
            else "point is not a number such as ①"
            if point is not None and not POINT_RE.match(str(point))
            else "another gap has a note from that item already"
            if (g.get("topic"), r["session"], r["item"], g.get("subtopic")) in taken
            else None
        )
        if why:
            refused.setdefault(why, []).append(n)
            continue
        g[ORIGIN] = dict(
            {"session": r["session"], "item": r["item"]},
            **({"subtopic": g["subtopic"]} if g.get("subtopic") else {}),
            **gap_note(r),
        )
        taken.add((g.get("topic"), r["session"], r["item"], g.get("subtopic")))
        stored += 1
    out = {"ok": not refused, "stored": stored, "left_blank": blank}
    if refused:  # by its place in the file: nothing of the gap
        out["refused"] = [{"why": w, "entries": ns} for w, ns in refused.items()]
    if not stored:
        print(json.dumps(out))
        return 0 if not refused else 1
    commit(work, info, lambda: dict(out, gen=st["gen"]), st, today, NEUTRAL)
