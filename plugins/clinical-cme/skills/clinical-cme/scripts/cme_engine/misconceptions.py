# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Past misconceptions: where a gap came from, and what the learner's page may show of it."""

import re

from .blueprint import bp_subtopics, is_retired
from .constants import DISPUTE_OUTCOMES, LEARNER_SET
from .scheduling import adjusted_item_mastery
from .utilities import clip, id_num, is_case

# ---------------------------------------------------------------- past misconceptions (ADR 0042)
#
# A gap keeps its **origin**: {"session", "item" (Q2, case), "subtopic", "had", "right", "point"},
# the item it came from and one sentence each on what the learner believed or did and on what is
# right (the examiner's `note` on the gap, in the grading form), with the number of the feedback's
# point when given. It goes with the gap when it closes (`resolved`), and a noted origin that would
# leave the ledger, because the list of closed gaps is full or because the gap is written again on
# another sub-topic, is kept in `past_notes` (ledger.LEDGER_CARRIED).
#
# The page shows them as past misconceptions, and the blinding is decided here: never that a gap
# is open, never a date or when it was last tested, so an open and a closed gap give the same
# entry and the order is the topics'. Nothing is shown of a gap that came from the deck or from a
# hidden retest (ADR 0041: no origin is kept, and nothing says so), of a topic no round has tested
# yet (its gap could only be open), or without a session document and an item to open. Where the
# learner's word stands (they closed the gap or stopped the topic, set a higher score, or won the
# dispute) nothing is shown either: the note leaves the gap (drop_overruled).
#
# Written wrong again: the new round's note takes the old one's place on the same sub-topic; without
# a note the old one stays. A gap opened anew after it closed is another entry.

ORIGIN = "origin"
PAST_NOTES = "past_notes"
PAST_NOTES_MAX = 200
GAP_NOTE_MAX = 240  # characters of `had` and of `right`: a sentence or two
OVERRULED = "overruled"
POINT_RE = re.compile(r"^[\u2460-\u2473]$")  # ① … ⑳
ITEM_RE = re.compile(r"^(case|Q\d+)$")
WON = tuple(o for o in DISPUTE_OUTCOMES if o != "upheld")


def one_line(text):
    """Text on one line, without control characters; "" for anything else."""
    if not isinstance(text, str):
        return ""
    return re.sub(
        r"\s+", " ", re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e]", " ", text)
    ).strip()


def gap_note(raw):
    """A gap's note in form, {"had", "right"} and `point` when it names one, or None."""
    raw = raw if isinstance(raw, dict) else {}
    had, right = one_line(raw.get("had")), one_line(raw.get("right"))
    if not had or not right:
        return None
    out = {"had": clip(had, GAP_NOTE_MAX), "right": clip(right, GAP_NOTE_MAX)}
    point = one_line(raw.get("point"))
    return dict(out, point=point) if POINT_RE.match(point) else out


def item_key(it):
    """An item's key id (Q2, case), or None when its record holds none."""
    if is_case(it):
        return "case"
    key = str(it.get("key") or "").strip().upper()
    return key if ITEM_RE.match(key) else None


def noted(origin):
    return isinstance(origin, dict) and bool(origin.get("had") and origin.get("right"))


def new_origin(tid, new, items, sid, subtopic):
    """The origin of what round `sid` writes on topic `tid`, or None. `new`: the round's gaps on
    it, `items`: all the round's items. The item is the one the gap names, else the topic's item
    answered worst, on the gap's sub-topic first; of a hidden retest no origin is kept."""
    new = [g for g in new if g.get("source") != "self"]
    if not new:
        return None
    g = next((x for x in new if gap_note(x.get("note"))), new[0])
    named = str(g.get("item") or "").strip()
    named = "case" if named.lower() == "case" else named.upper()
    it = next((i for i in items if named and item_key(i) == named), None)
    if it is None:
        mine = [i for i in items if i.get("topic") == tid]
        sub = g.get("subtopic") or subtopic
        mine.sort(key=lambda i: (i.get("subtopic") != sub, adjusted_item_mastery(i)[0]))
        it = mine[0] if mine else None
    if it is None or it.get("pair"):
        return None
    out = {"session": sid}
    if item_key(it):
        out["item"] = item_key(it)
    if subtopic:
        out["subtopic"] = subtopic
    return dict(out, **(gap_note(g.get("note")) or {}))


def carry_origin(state, entry, existing, new, items, sid):
    """Give the gap `entry`, just written by round `sid`, its origin (the module's comment)."""
    was = (existing or {}).get(ORIGIN)
    origin = new_origin(entry["topic"], new, items, sid, entry.get("subtopic"))
    if origin is None:
        if was:
            entry[ORIGIN] = was
        return
    if noted(was):
        subs = {was.get("subtopic"), origin.get("subtopic")}
        elsewhere = len(subs) == 2 and None not in subs
        if not noted(origin) and not elsewhere:
            entry[ORIGIN] = was
            return
        if elsewhere:
            keep_past(state, existing, "%s-%s" % (existing.get("id"), was.get("session")))
    entry[ORIGIN] = origin


def closed_gap(g, date, **more):
    """The `resolved` entry of the open gap `g`, closed on `date`, with its origin and sub-topic."""
    out = {
        "id": g.get("id"),
        "topic": g.get("topic"),
        "note": clip(g.get("gap"), 200),
        "opened": g.get("opened") or g.get("date"),
        "resolved": date,
        "partial": False,
    }
    for k in ("subtopic", ORIGIN):
        if g.get(k):
            out[k] = g[k]
    return dict(out, **more)


def keep_past(state, g, gid):
    """Keep the noted origin of gap `g` in `past_notes`, under the id `gid`; each origin once."""
    o = g.get(ORIGIN)
    if not noted(o) or g.get("closed_by") == "learner":
        return
    entry = dict({"id": gid, "topic": g.get("topic")}, **o)
    if not entry.get("subtopic") and g.get("subtopic"):
        entry["subtopic"] = g["subtopic"]
    past = [
        x for x in state.get(PAST_NOTES) or [] if isinstance(x, dict) and _same(x) != _same(entry)
    ]
    state[PAST_NOTES] = (past + [entry])[-PAST_NOTES_MAX:]


def _same(e):
    return e.get("topic"), e.get("session"), e.get("item"), e.get("subtopic")


def cut_resolved(state, most):
    """Keep the last `most` closed gaps; the noted origins of those that leave stay in `past_notes`."""
    for g in state["resolved"][:-most]:
        keep_past(state, g, g.get("id"))
    state["resolved"] = state["resolved"][-most:]


def overruled(state):
    """{(session, item key or None, topic)}: the items on which the learner's version stands, by
    the last of each item's grade changes: a dispute they won, or a score they set higher."""
    last = {}
    for s in state["previous"] + state["sessions"]:
        for c in s.get("grade_changes") or []:
            if not isinstance(c, dict) or not c.get("topic"):
                continue
            key = str(c.get("item") or "").strip()
            key = "case" if key.lower() == "case" else key.upper()
            up = [c.get("from"), c.get("to")]
            higher = all(isinstance(x, (int, float)) for x in up) and up[1] > up[0]
            last[(s.get("id"), key if ITEM_RE.match(key) else None, c["topic"])] = (
                higher if c.get("outcome") == LEARNER_SET else c.get("outcome") in WON
            )
    return {k for k, v in last.items() if v}


def drop_overruled(state):
    """Take the note off every origin whose item the learner's version stands on, and off every one of
    a topic they stopped or a gap they closed: for good, since the round that says so leaves the
    ledger in time."""
    won = overruled(state)
    stopped = {tid for tid, t in state["topics"].items() if t.get("stopped")}
    # a gap the learner closed: also what it was about before, on another sub-topic
    closed = {g.get("id") for g in state["resolved"] if g.get("closed_by") == "learner"} - {None}
    if not (won or stopped or closed):
        return

    def beaten(topic, o):
        return topic in stopped or bool(
            {(o.get("session"), o.get("item"), topic), (o.get("session"), None, topic)} & won
        )

    for g in state["gaps"] + state["resolved"]:
        o = g.get(ORIGIN) if isinstance(g, dict) else None
        if isinstance(o, dict) and not o.get(OVERRULED) and beaten(g.get("topic"), o):
            g[ORIGIN] = dict(
                {k: o[k] for k in ("session", "item", "subtopic") if o.get(k)}, **{OVERRULED: True}
            )
    if state.get(PAST_NOTES):
        state[PAST_NOTES] = [
            e
            for e in state[PAST_NOTES]
            if not beaten(e.get("topic"), e)
            and not {str(e.get("id")), str(e.get("id")).rpartition("-")[0]} & closed
        ]


def page_misconceptions(state, sessions):
    """The page file's `misconceptions`. `sessions`: the ids of the sessions whose document the
    page can open."""
    found, seen = [], set()
    rows = [
        (g.get("id"), g.get("topic"), g.get("subtopic"), g.get(ORIGIN))
        for g in state["gaps"] + state["resolved"]
        if isinstance(g, dict)
        and g.get("closed_by") != "learner"
        and "deck" not in (g.get("source") or [])
    ] + [
        (e.get("id"), e.get("topic"), e.get("subtopic"), e)
        for e in state.get(PAST_NOTES) or []
        if isinstance(e, dict)
    ]
    # of two notes on one item the older gap's is shown, whichever of them is open: an entry that
    # changed when a gap closed would say so
    rows.sort(key=lambda r: (id_num(r[0]), str(r[0])))
    for gid, tid, sub, o in rows:
        t = state["topics"].get(tid) or {}
        if not gid or not noted(o) or not (t.get("last") or t.get("mastery") is not None):
            continue
        if o.get("session") not in sessions or not ITEM_RE.match(str(o.get("item"))):
            continue
        e = {
            "id": "M-%s" % gid,
            "topic": tid,
            "subtopic": o.get("subtopic") or sub,
            "had": o["had"],
            "right": o["right"],
            "session": o["session"],
            "item": o["item"],
            "point": o.get("point"),
        }
        if _same(e) not in seen:
            seen.add(_same(e))
            found.append(e)
    return sorted(found, key=lambda e: (e["topic"], e["subtopic"] or "", e["had"], e["id"]))


# ---------------------------------------------------------------- the blueprint as the page shows it
#
# data/blueprint.json, read by the page alone, when its blueprint view opens: areas, topics,
# sub-topics and the decisions each one tests, a decision with the guideline tag it ends with;
# without the retired ones and the weights. Nothing of the learner is in it. The ledger's
# `blueprint_file` is the digest of the one last written, so it is written when the blueprint
# changed or none ever was, and no job has to read it.

BLUEPRINT_FILE = "blueprint_file"


def page_blueprint(st):
    """data/blueprint.json for ledger `st` (only its `blueprint` is read)."""
    subs = bp_subtopics(st)
    areas = []
    for area, info in (st.get("blueprint") or {}).items():
        info = info or {}
        topics = []
        for tid, label in (info.get("topics") or {}).items():
            if is_retired(label):
                continue
            topics.append(
                {
                    "id": tid,
                    "label": label,
                    "subtopics": [
                        {
                            "id": sid,
                            "label": s.get("label"),
                            "points": list(s.get("points") or []),
                        }
                        for sid, s in subs.items()
                        if s.get("topic") == tid and not is_retired(s.get("label"))
                    ],
                }
            )
        areas.append({"id": area, "name": info.get("name") or area, "topics": topics})
    return {"schema": 1, "areas": areas}
