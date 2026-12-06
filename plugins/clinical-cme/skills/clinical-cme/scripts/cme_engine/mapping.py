# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A mapping onto a two-level blueprint (issue #81)."""

import copy
import datetime as dt
import hashlib
import json
import os
import re

from .blueprint import BP_ID_RE, bp_subtopics, bp_topics, is_retired
from .constants import CAP_HISTORY, CLIP_GAP
from .record import lapse_positions
from .scheduling import adjusted_item_mastery, ensure_topic, gap_awaits_retest, number_gaps
from .spacing import spacing_policy
from .store import ROUND, commit
from .utilities import clip, die, is_case, iso, parse_date, read_text, round_half, today_from
from .work import current_ledger, job

# ---------------------------------------------------------------- a mapping onto a two-level blueprint (issue #81)
#
# A ledger with history moves to a two-level blueprint once: a mapping file says, for past items,
# which sub-topic each actually tested (which may sit under another disease), for open gaps where
# they go, and which retired diseases fold into another. Each past question goes to the sub-topic
# it tested; sub-topics never tested start as new; a disease keeps its due date. The mapping is
# applied through the normal write path (`apply-mapping`), never by editing the ledger by hand.

MAPPING_TYPES = {"mcq": "mcq", "focused": "focused", "case": "case", "essay": "case"}


def read_mapping(path):
    """The mapping file as {"name", "items": [...], "gaps": [...], "topics": [...], "text"}: JSON
    (state_schema.md §9) or a markdown table with the columns Session, Item, Recorded under and
    Goes to (a row whose Session is "gap" maps the open gap on its topic; "topic" retires the
    topic into the one it goes to; a Session cell may list several sessions; the first id in
    Goes to is the target, so "CARD-02d (touches CARD-10b)" and "stays GEN-10" read as meant)."""
    try:
        text = read_text(path)
    except OSError:
        die("mapping file not found: %s" % path)
    if path.endswith(".json"):
        try:
            m = json.loads(text)
        except json.JSONDecodeError as e:
            die("invalid JSON in %s: %s" % (path, e))
        if not isinstance(m, dict):
            die('a mapping file is {"items": [...], "gaps": [...], "topics": [...]}')
        out = {k: list(m.get(k) or []) for k in ("items", "gaps", "topics")}
        out["name"] = m.get("name") or os.path.basename(path)
    else:
        out = {"items": [], "gaps": [], "topics": [], "name": os.path.basename(path)}
        cols = None
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("|"):
                cols = None if not line else cols
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            low = [c.lower().strip("*_` ") for c in cells]
            if "session" in low and "goes to" in low:
                cols = {name: low.index(name) for name in low}
                continue
            if cols is None or all(re.match(r"^:?-+:?$", c) for c in cells if c):
                continue

            def cell(name, cells=cells, cols=cols):  # this row's cells, bound now
                return cells[cols[name]] if name in cols and cols[name] < len(cells) else ""

            to = re.search(BP_ID_RE, cell("goes to"))
            under = re.search(BP_ID_RE, cell("recorded under"))
            if not to:
                continue
            kind = cell("session").lower().strip("*_` ")
            if kind == "gap":
                out["gaps"].append({"topic": under.group(0) if under else None, "to": to.group(0)})
            elif kind in ("topic", "disease"):
                out["topics"].append(
                    {"topic": under.group(0) if under else None, "to": to.group(0)}
                )
            else:
                for sid in re.findall(r"S\d{4}", cell("session")):
                    e = {
                        "session": sid,
                        "type": cell("item").lower().strip("*_` "),
                        "topic": under.group(0) if under else None,
                        "to": to.group(0),
                    }
                    if cell("stem"):
                        e["stem"] = cell("stem")
                    out["items"].append(e)
    out["text"] = text
    return out


def mapping_target(st, to):
    """(topic, sub-topic) that `to` names in the ledger's blueprint: a sub-topic (and its
    topic), or a topic alone; None when the blueprint has neither."""
    subs = bp_subtopics(st)
    if to in subs:
        return subs[to]["topic"], to
    if to in bp_topics(st):
        return to, None
    return None


def merge_gaps(kept, others):
    """One open gap from several the mapping puts on one topic (the ledger keeps one per topic):
    the texts joined, every source, the earliest opening, and still awaiting its retest if any
    of them was."""
    g = dict(kept)
    texts = [x.get("gap") for x in [kept] + others if x.get("gap")]
    g["gap"] = clip("; ".join(dict.fromkeys(texts)), CLIP_GAP)
    srcs = set()
    for x in [kept] + others:
        v = x.get("source") or []
        srcs |= set([v] if isinstance(v, str) else v)
    g["source"] = sorted(srcs)
    opened = [
        x.get("opened") or x.get("date")
        for x in [kept] + others
        if x.get("opened") or x.get("date")
    ]
    if opened:
        g["opened"] = min(opened)
    dates = [x.get("date") for x in [kept] + others if x.get("date")]
    if dates:
        g["date"] = max(dates)
    selves = [x.get("self") for x in [kept] + others if x.get("self")]
    g["self"] = clip("; ".join(selves), 200) if selves else kept.get("self")
    if any(gap_awaits_retest(x) for x in [kept] + others):
        g.pop("last_retested", None)
    if not g.get("subtopic"):
        sub = next((x.get("subtopic") for x in others if x.get("subtopic")), None)
        if sub:
            g["subtopic"] = sub
    return g


def apply_mapping(st, mapping, today):
    """Apply `mapping` (read_mapping) to ledger `st`, in place. Every problem is collected and
    the command stops with all of them before anything changes. Returns what apply-mapping
    prints."""
    if st.get("unreflected"):
        die(
            "round %s is waiting for its reflection: close it (or record it as skipped) before the mapping "
            "is applied" % st["unreflected"]
        )
    digest = hashlib.sha256(mapping["text"].encode("utf-8")).hexdigest()
    done = next((m for m in st["mappings"] if m.get("sha256") == digest), None)
    if done:
        die("this mapping was applied on %s already: nothing to do" % done.get("date"))
    if not bp_subtopics(st):
        die(
            "the ledger's blueprint has no sub-topics: set the two-level blueprint first "
            "(`settings --work W --blueprint FILE`, in the same job), then apply the mapping"
        )
    number_gaps(st)  # gaps from older ledgers are named by id from here on
    bpt = bp_topics(st)
    history = st["previous"] + st["sessions"]
    problems = []
    moves = _mapped_items(st, mapping["items"], history, problems)
    retire = _retired_topics(st, mapping["topics"], history, bpt, problems)
    gap_to = _mapped_gaps(st, mapping["gaps"], problems)
    if problems:
        die("the mapping cannot be applied: " + "; ".join(problems) + ". Nothing was changed.")

    date = iso(today)
    topics_before = copy.deepcopy(st["topics"])
    affected, changed_sessions, moved_out = set(), set(), []
    sources = {}  # a topic the mapping gives items to: the topics they came from, latest last
    moved = (affected, changed_sessions, moved_out, sources)
    for sess, it, (topic, sub) in moves:
        _move_item(sess, it, topic, sub, moved)
    for sess in history:
        for it in sess.get("items") or []:
            if it.get("topic") in retire:
                _move_item(sess, it, retire[it["topic"]], None, moved)
    _sessions_follow_items(history, changed_sessions)
    gaps_out, merged = _move_gaps(st, gap_to, retire, affected)
    _retire_records(st, retire, bpt, affected)
    new_records = _records_from_items(st, sources, history, topics_before)
    # the rounds the mapping changed, or that were the latest on a topic it changed, can no longer
    # be applied again: their undo records no longer fit the ledger (state_schema.md §9)
    affected.discard(None)
    frozen = _freeze_rounds(st, changed_sessions, affected, date)
    for g in st["gaps"]:
        if g.get("topic") and g["topic"] not in st["topics"]:
            ensure_topic(st, g["topic"])
    entry = {
        "date": date,
        "name": mapping.get("name"),
        "sha256": digest,
        "items": len(moved_out),
        "gaps": len(gaps_out),
        "topics": sorted(retire),
    }
    if merged:
        entry["merged"] = merged
    st["mappings"].append(entry)
    out = {
        "mapping": mapping.get("name"),
        "items": moved_out,
        "gaps": gaps_out,
        "merged": merged,
        "retired": [{"topic": a, "into": b} for a, b in retire.items()],
        "new_records": new_records,
        "frozen": frozen,
        "not_in_blueprint": sorted(
            t for t in st["topics"] if t not in bpt or is_retired(bpt[t]["label"])
        ),
    }
    return out


# ---- apply_mapping's steps: reading the mapping (each problem added to `problems`), then
# applying it


def _mapped_items(st, entries, history, problems):
    """The items the mapping moves: each entry names one recorded item, by session, type and the
    topic it was recorded under. Returns [(session, item, (topic, sub-topic))]."""
    by_id = {s.get("id"): s for s in history}
    moves, seen = [], {}
    for n, e in enumerate(entries, 1):
        e = e if isinstance(e, dict) else {}
        tag = "items[%d] (%s %s %s)" % (n, e.get("session"), e.get("type"), e.get("topic"))
        sess = by_id.get(e.get("session"))
        typ = MAPPING_TYPES.get(str(e.get("type") or "").lower())
        target = mapping_target(st, e.get("to"))
        if sess is None:
            problems.append("%s: no session %s in the ledger" % (tag, e.get("session")))
            continue
        if typ is None:
            problems.append("%s: 'type' must be mcq, focused or case" % tag)
            continue
        if target is None:
            problems.append(
                "%s: 'to' %s is neither a sub-topic nor a topic of the blueprint"
                % (tag, e.get("to"))
            )
            continue
        cands = [
            it
            for it in sess.get("items") or []
            if ("case" if is_case(it) else it.get("type")) == typ
            and (it.get("recorded_under") or it.get("topic")) == e.get("topic")
        ]
        if e.get("stem"):
            cands = [
                it for it in cands if str(e["stem"]).lower() in str(it.get("stem") or "").lower()
            ]
        if e.get("n") is not None:
            try:
                cands = [cands[int(e["n"]) - 1]]
            except (ValueError, IndexError):
                cands = []
        if len(cands) != 1:
            problems.append(
                "%s: %s"
                % (
                    tag,
                    "no such item"
                    if not cands
                    else '%d items match: add "stem" (words of its stem) or "n"' % len(cands),
                )
            )
            continue
        if id(cands[0]) in seen:
            problems.append("%s: the same item as items[%d]" % (tag, seen[id(cands[0])]))
            continue
        seen[id(cands[0])] = n
        moves.append((sess, cands[0], target))
    return moves


def _retired_topics(st, entries, history, bpt, problems):
    """The topics the mapping retires: every item and gap still on them goes to the topic named.
    Returns {retired topic: the topic it folds into}."""
    retire = {}
    for n, e in enumerate(entries, 1):
        e = e if isinstance(e, dict) else {}
        tag = "topics[%d] (%s)" % (n, e.get("topic"))
        src, dst = e.get("topic"), e.get("to")
        if not src or (
            src not in st["topics"]
            and not any(it.get("topic") == src for s in history for it in s.get("items") or [])
        ):
            problems.append("%s: no topic %s in the ledger" % (tag, src))
        elif dst not in bpt or dst == src:
            problems.append("%s: 'to' must be another topic of the blueprint" % tag)
        else:
            retire[src] = dst
    return retire


def _mapped_gaps(st, entries, problems):
    """The open gaps the mapping moves, by id or as the open gap on a topic. Returns
    {id(gap): (topic, sub-topic)}."""
    gap_to = {}
    for n, e in enumerate(entries, 1):
        e = e if isinstance(e, dict) else {}
        ref = e.get("gap") or e.get("topic")
        tag = "gaps[%d] (%s)" % (n, ref)
        g = next((x for x in st["gaps"] if ref and ref in (x.get("id"), x.get("topic"))), None)
        target = mapping_target(st, e.get("to"))
        if g is None:
            problems.append("%s: no open gap %s" % (tag, ref))
        elif target is None:
            problems.append(
                "%s: 'to' %s is neither a sub-topic nor a topic of the blueprint"
                % (tag, e.get("to"))
            )
        elif id(g) in gap_to:
            problems.append("%s: that gap is mapped twice" % tag)
        else:
            gap_to[id(g)] = target
    return gap_to


def _move_item(sess, it, topic, sub, moved):
    """Move the recorded item `it` of `sess` to `topic` and sub-topic `sub` (None: none), noting
    it in `moved`: (the topics affected, the sessions changed, the moves for the output, the
    topics each topic given items took them from)."""
    affected, changed_sessions, moved_out, sources = moved
    was = it.get("topic")
    if topic != was:
        it.setdefault("recorded_under", was)
        it["topic"] = topic
        affected.update((was, topic))
        sources.setdefault(topic, []).append((sess.get("date") or "", was))
    if sub:
        it["subtopic"] = sub
    else:
        it.pop("subtopic", None)
    changed_sessions.add(sess.get("id"))
    moved_out.append(
        dict(
            {
                "session": sess.get("id"),
                "type": "case" if is_case(it) else it.get("type"),
                "from": it.get("recorded_under") or was,
                "topic": topic,
            },
            **({"subtopic": sub} if sub else {}),
        )
    )


def _sessions_follow_items(history, changed_sessions):
    """What each changed session says it tested (its topics, reasons and case) follows its
    items."""
    for sess in history:
        if sess.get("id") not in changed_sessions:
            continue
        old = list(sess.get("topics") or [])
        sess["topics"] = list(
            dict.fromkeys(it.get("topic") for it in sess.get("items") or [] if it.get("topic"))
        )
        why = sess.get("why")
        if isinstance(why, dict):
            for it in sess.get("items") or []:
                if it.get("recorded_under") in why and it["recorded_under"] not in sess["topics"]:
                    why.setdefault(it["topic"], why[it["recorded_under"]])
            for tid in [t for t in why if t in old and t not in sess["topics"]]:
                del why[tid]
        case = sess.get("case")
        it = next((x for x in sess.get("items") or [] if is_case(x)), None)
        if isinstance(case, dict) and it is not None:
            case["topic"] = it.get("topic")
            if it.get("subtopic"):
                case["subtopic"] = it["subtopic"]
            else:
                case.pop("subtopic", None)


def _move_gaps(st, gap_to, retire, affected):
    """The open gaps moved, and merged where two land on one topic (the ledger keeps one open gap
    per topic). Returns (the moves, the merges) for the output."""
    gaps_out, merged, staged = [], [], []
    for g in st["gaps"]:
        ng = dict(g)
        target = gap_to.get(id(g)) or (
            (retire[g["topic"]], None) if g.get("topic") in retire else None
        )
        if target:
            topic, sub = target
            if topic != g.get("topic"):
                ng.setdefault("recorded_under", g.get("topic"))
                affected.update((g.get("topic"), topic))
            ng["topic"] = topic
            if sub:
                ng["subtopic"] = sub
            elif topic != g.get("topic"):
                ng.pop("subtopic", None)
            gaps_out.append(
                {"id": g.get("id"), "from": g.get("topic"), "topic": topic, "subtopic": sub}
            )
        staged.append((g, ng))
    groups = {}
    for g, ng in staged:
        groups.setdefault(ng["topic"], []).append((g, ng))
    new_gaps = []
    for g, ng in staged:
        group = groups[ng["topic"]]
        if len(group) == 1:
            new_gaps.append(ng)
            continue
        kept = next((x for x in group if x[0].get("topic") == ng["topic"]), group[0])
        if kept[0] is not g:
            continue
        others = [x[1] for x in group if x is not kept]
        new_gaps.append(merge_gaps(ng, others))
        merged += [{"id": o.get("id"), "into": ng.get("id"), "topic": ng["topic"]} for o in others]
    st["gaps"] = new_gaps
    return gaps_out, merged


def _retire_records(st, retire, bpt, affected):
    """Retired topics: their record goes to the topic they fold into, unless it has its own, and
    the learner's position notes on them follow."""
    for src, dst in retire.items():
        affected.update((src, dst))
        rec = st["topics"].pop(src, None)
        if rec is not None and dst not in st["topics"]:
            rec = dict(rec, domain=bpt[dst]["domain"], label=bpt[dst]["label"])
            st["topics"][dst] = rec
        for p in st["positions"]:
            if p.get("topic") == src:
                p["topic"] = dst


def _records_from_items(st, sources, history, topics_before):
    """A topic that gets items and has no record yet: built from its items, on the schedule (step
    and due date) of the topic its latest item came from. Returns the records made, for the
    output."""
    new_records = []
    intervals = list(spacing_policy(st).intervals_days)
    for tid, srcs in sources.items():
        if tid in st["topics"]:
            continue
        rows = []
        for sess in history:
            ms = [
                adjusted_item_mastery(it)[0]
                for it in sess.get("items") or []
                if it.get("topic") == tid and it.get("mastery") is not None
            ]
            if ms:
                rows.append([sess.get("date"), round_half(sum(ms) / len(ms)), None, "not_rated"])
        if not rows:
            continue
        src = topics_before.get(sorted(srcs)[-1][1]) or {}
        t = ensure_topic(st, tid)
        step = max(0, min(int(src.get("step") or 0), len(intervals) - 1))
        due = src.get("due") or iso(parse_date(rows[-1][0]) + dt.timedelta(days=intervals[step]))
        t.update(
            {
                "last": rows[-1][0],
                "attempts": len(rows),
                "mastery": rows[-1][1],
                "step": step,
                "due": due,
                "calibration": "not_rated",
                "history": rows[-CAP_HISTORY:],
            }
        )
        new_records.append({"topic": tid, "due": due, "from": sorted(srcs)[-1][1]})
    return new_records


def _freeze_rounds(st, changed_sessions, affected, date):
    """Freeze the undo records of the rounds the mapping changed or that were the latest on a
    topic it changed. Returns their ids."""
    frozen = []
    for sess in st["sessions"]:
        u = sess.get("undo")
        owns = (
            set((u or {}).get("topics") or {}) if u is not None else set(sess.get("topics") or [])
        )
        if sess.get("id") in changed_sessions or owns & affected:
            sess["undo"] = dict(u or {}, topics={}, frozen=date)
            sess["undo"].pop("partial", None)
            frozen.append(sess.get("id"))
    return frozen


def cmd_apply_mapping(args):
    """Apply a mapping file to the ledger (issue #81): past items to the sub-topics they tested,
    open gaps to theirs, retired topics folded into others. Through the publish set like any
    change; `--check` prints what it would do and writes nothing."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    res = apply_mapping(st, read_mapping(args.mapping), today)
    out = dict({"ok": True, "check": bool(args.check)}, **res)
    if args.check:
        print(json.dumps(out, ensure_ascii=False))
        return
    lapse_positions(st, today)
    commit(work, info, lambda: dict(out, gen=st["gen"]), st, today, ROUND)
