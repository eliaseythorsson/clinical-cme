# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A round in the ledger: record, amend, undo; position notes (issue #75); what the learner sets themselves."""

import copy
import datetime as dt

from .constants import (
    ART_MAX,
    BIASES,
    CAP_HISTORY,
    CLIP_ELEMENT,
    CLIP_EVIDENCE,
    CLIP_GAP,
    CONF_PROB,
    CONFIDENCE_LEVELS,
    DISPUTE_FAULTS,
    DISPUTE_OUTCOMES,
    DRILL_RESULTS,
    ERROR_CATEGORIES,
    FOCUSED_ASPECTS,
    IDEA_MAX,
    ITEM_TYPES,
    KNOWLEDGE_TYPES,
    LEARNER_SET,
    LEARNER_SET_OUTCOMES,
    LEGACY_MINUTES_CAP,
    SEVERITIES,
    STOP_SCORE,
)
from .hidden_retests import count_pair, fill_pairs
from .layout import session_path
from .ledger import fill_defaults
from .misconceptions import carry_origin, closed_gap, gap_note
from .page import position_lapses
from .scheduling import (
    adjusted_item_mastery,
    answered_well,
    carded_fact_topics,
    drilldown_over,
    ensure_topic,
    fact_miss_kind,
    gap_awaits_retest,
    item_answered_well,
    item_outcome,
    number_gaps,
    schedule_topic,
)
from .spacing import spacing_policy
from .store import ROUND, commit, count_write
from .themed_blocks import TIMING_MORE, TIMING_PARTS, advance_block, round_timing
from .usage import agg_overrides
from .utilities import (
    clip,
    die,
    domain_of,
    id_num,
    is_case,
    iso,
    load_json,
    load_json_arg,
    parse_date,
    parse_stamp,
    round_half,
    today_from,
)
from .work import current_ledger, has_session, job, job_session, store_file

# ---------------------------------------------------------------- record


def validate_round(rnd):
    w = []
    for i, it in enumerate(rnd.get("items") or []):
        tag = "item %d (%s %s)" % (i + 1, it.get("type"), it.get("topic"))
        if it.get("type") not in ITEM_TYPES:
            w.append("%s: type must be case, focused or mcq" % tag)
        try:
            m = float(it.get("mastery"))
            if not 0 <= m <= 5:
                w.append("%s: mastery out of range" % tag)
        except (TypeError, ValueError):
            w.append("%s: mastery missing" % tag)
        if it.get("retests") is not None and not isinstance(it["retests"], str):
            w.append("%s: 'retests' must be the id of the gap the item retests" % tag)
        c = it.get("coding")
        if not isinstance(c, dict):
            w.append("%s: coding block missing" % tag)
            continue
        if it.get("type") != "mcq":
            for k, v in (c.get("art") or {}).items():
                if k not in ART_MAX or not isinstance(v, (int, float)) or not 0 <= v <= ART_MAX[k]:
                    w.append("%s: bad ART score %s=%r" % (tag, k, v))
            if not c.get("art"):
                w.append(
                    "%s: %s needs ART scores (%s)"
                    % (
                        tag,
                        "focused question" if it.get("type") == "focused" else "case",
                        "the domains it tested"
                        if it.get("type") == "focused"
                        else "all that apply",
                    )
                )
        if it.get("type") == "focused":
            if c.get("idea"):
                w.append("%s: Revised-IDEA is scored for the case only; drop 'idea'" % tag)
            if it.get("aspect") not in FOCUSED_ASPECTS:
                w.append(
                    "%s: focused question needs 'aspect', one of %s"
                    % (tag, ", ".join(FOCUSED_ASPECTS))
                )
        if is_case(it):  # a score off its scale would count in the reasoning profile
            for k, v in (c.get("idea") or {}).items():
                if (
                    k not in IDEA_MAX
                    or not isinstance(v, (int, float))
                    or not 0 <= v <= IDEA_MAX[k]
                ):
                    w.append("%s: bad Revised-IDEA score %s=%r" % (tag, k, v))
        for e in c.get("errors") or []:
            if e.get("category") not in ERROR_CATEGORIES:
                w.append("%s: error category %r unknown" % (tag, e.get("category")))
            if e.get("category") == "knowledge" and e.get("knowledge_type") not in KNOWLEDGE_TYPES:
                w.append("%s: knowledge error needs knowledge_type" % tag)
            if e.get("severity") not in SEVERITIES:
                w.append("%s: severity %r unknown" % (tag, e.get("severity")))
            if e.get("art_domain") and e["art_domain"] not in ART_MAX:
                w.append("%s: art_domain %r unknown" % (tag, e.get("art_domain")))
            for b in e.get("bias") or []:
                if b not in BIASES and not str(b).startswith("other:"):
                    w.append("%s: bias %r unknown" % (tag, b))
            if e.get("bias") and not e.get("bias_evidence"):
                w.append("%s: a bias needs bias_evidence (the learner's words)" % tag)
        if it.get("type") in ("mcq", "focused") and not it.get("stem_summary"):
            w.append(
                "%s: %s needs stem_summary"
                % (tag, "MCQ" if it.get("type") == "mcq" else "focused question")
            )
    if rnd.get("drill") and rnd["drill"].get("result") not in DRILL_RESULTS:
        w.append("drill.result must be one of %s" % (DRILL_RESULTS,))
    for k in ("title", "summary", "tags"):
        if not rnd.get(k):
            w.append("round needs '%s'" % k)
    if sum(1 for it in rnd.get("items") or [] if is_case(it)) > 1:
        w.append("a round has at most one case")
    if not rnd.get("case") and any(is_case(it) for it in rnd.get("items") or []):
        w.append("round needs a compact 'case' description for the novelty index")
    return w


def compact_item(it):
    typ = "case" if is_case(it) else "focused" if it.get("type") == "focused" else "mcq"
    out = {
        "type": typ,
        "topic": it.get("topic"),
        "mastery": it.get("mastery"),
        "confidence": it.get("confidence"),
    }
    for k in (
        "key",  # Q2, case: the item a gap's origin names (misconceptions.py)
        "subtopic",
        "recorded_under",
    ):  # issue #81: the sub-topic it tested; the topic a mapping moved it from
        if it.get(k):
            out[k] = it[k]
    if typ == "mcq":
        out["correct"] = it.get("correct")
    if it.get("set_by") == "learner":  # `mastery` is the learner's score, `graded` the examiner's
        out["graded"], out["set_by"] = it.get("graded"), "learner"
    if typ == "focused" and it.get("aspect"):
        out["aspect"] = it["aspect"]
    if it.get("retests"):
        out["retests"] = it["retests"]
    if typ == "focused" and it.get("basis") is True:
        out["basis"] = True
    if it.get("pair"):  # a hidden retest (#755): the earlier item it is compared with
        out["pair"] = dict(it["pair"])
    if typ != "case" and (it.get("stem_summary") or it.get("stem")):
        out["stem"] = clip(it.get("stem_summary") or it.get("stem"), 90)
    c = it.get("coding") or {}
    coding = {}
    if c.get("art"):
        coding["art"] = c["art"]
    if c.get("idea"):
        coding["idea"] = c["idea"]
    errs = []
    for e in c.get("errors") or []:
        ce = {
            "element": clip(e.get("element"), CLIP_ELEMENT),
            "category": e.get("category"),
            "severity": e.get("severity"),
        }
        for k in ("stage", "knowledge_type", "art_domain", "confidence"):
            if e.get(k) is not None:
                ce[k] = e[k]
        if e.get("bias"):
            ce["bias"] = e["bias"]
            ce["bias_evidence"] = clip(e.get("bias_evidence"), CLIP_EVIDENCE)
        errs.append(ce)
    coding["errors"] = errs
    out["coding"] = coding
    return out


def agg_add_session(agg, s, sign=1):
    """Count session entry `s` in the all-time aggregates; `sign=-1` takes it out again (a round
    undone, undo_round). Sums of fractions are kept to six decimals, so that taking a session out
    and counting it again gives the same numbers."""

    def add(d, k, v):
        d[k] = (
            round(d.get(k, 0) + sign * v, 6)
            if isinstance(v, float) or isinstance(d.get(k), float)
            else d.get(k, 0) + sign * v
        )

    def pair(p, i, v):
        p[i] = (
            round(p[i] + sign * v, 6)
            if isinstance(v, float) or isinstance(p[i], float)
            else p[i] + sign * v
        )

    add(agg, "sessions", 1)
    add(agg, "items", len(s.get("items") or []))
    add(agg, "minutes", int(s.get("minutes") or 0))
    add(agg, "reading_minutes", int(s.get("reading_minutes") or 0))
    add(agg, "mcqs", int(s.get("mcqs") or 0))
    add(agg, "mcq_correct", int(s.get("mcq_correct") or 0))
    if isinstance(s.get("score"), (int, float)):
        add(agg, "score_sum", float(s["score"]))
        add(agg, "score_n", 1)
    for it in s.get("items") or []:
        c = it.get("coding") or {}
        if it.get("type") == "focused":
            add(agg, "focused", 1)
            if isinstance(it.get("mastery"), (int, float)):
                add(agg, "focused_mastery_sum", float(it["mastery"]))
        # ART from the full case only, so the profile stays comparable across periods;
        # focused questions (which score only the domains they test) are counted apart.
        art_bucket = agg["art_focused"] if it.get("type") == "focused" else agg["art"]
        for k, v in (c.get("art") or {}).items():
            if k in art_bucket and isinstance(v, (int, float)):
                pair(art_bucket[k], 0, float(v) / ART_MAX[k])
                pair(art_bucket[k], 1, 1)
        idea = c.get("idea") or {}
        if idea and all(isinstance(idea.get(k), (int, float)) for k in IDEA_MAX):
            tot = sum(idea[k] for k in IDEA_MAX)
            pair(agg["idea"], 0, tot)
            pair(agg["idea"], 1, 1)
            pair(agg["idea"], 2, 1 if tot >= 6 else 0)
        for e in c.get("errors") or []:
            for key, v in [
                (k, e.get(k)) for k in ("category", "knowledge_type", "art_domain", "severity")
            ] + [("bias", b) for b in e.get("bias") or []]:
                if v:
                    add(agg["errors"][key], v, 1)
                    if agg["errors"][key][v] == 0:
                        del agg["errors"][key][v]  # taken out again: no trace of it
        count_pair(agg, it, sign)
        conf = (it.get("confidence") or "").lower()
        out = item_outcome(it)
        if conf in CONF_PROB and out is not None:
            pair(agg["calibration"][conf], 0, 1)
            pair(agg["calibration"][conf], 1, out)
            pair(agg["brier"], 0, (CONF_PROB[conf] - out) ** 2)
            pair(agg["brier"], 1, 1)
    d = s.get("drill")
    if isinstance(d, dict) and d.get("result") in DRILL_RESULTS:
        add(agg["drills"], d["result"], 1)
    for g in s.get("grade_changes") or []:
        if g.get("outcome") in agg["disputes"]:
            add(agg["disputes"], g["outcome"], 1)
        elif g.get("outcome") in LEARNER_SET_OUTCOMES:
            add(agg_overrides(agg), "scores", 1)
    if s.get("learner_closed_gaps"):
        add(agg_overrides(agg), "gaps", len(s["learner_closed_gaps"]))
    if s.get("stops"):
        add(agg_overrides(agg), "stops", len(s["stops"]))
        if agg_overrides(agg)["stops"] == 0:
            del agg_overrides(agg)["stops"]  # taken out again: no trace of it
    if (s.get("reflection") or {}).get("skipped"):
        add(agg, "reflection_skipped", 1)


def apply_round(state, rnd, today, theme=None, gap_ids=None, block=None):
    """Apply the graded round `rnd` to the ledger `state`, appending its session entry; `theme`
    is the theme of the block the round was recorded in, `block` that block as the session keeps
    it (theme, the round's number in it, length). The entry keeps an undo record (`undo`)
    of only what the round changed, so that undo_round can take it out again. `gap_ids`: the ids
    a round applied again gives the gaps it opens ({topic: id}), so that they keep the ids they
    had. The aggregates are the caller's (agg_add_session, once the entry is final).
    Returns (entry, summary, warnings, errata_ids, changes): `changes` are the gaps the learner
    closed (`learner_closed_gaps` in the round, after its grading), for the log."""
    if not rnd.get("items"):
        die("round JSON must contain a non-empty 'items' list")
    warnings = validate_round(rnd)
    rdate = parse_date(rnd.get("date")) or today
    policy = spacing_policy(state)  # every spacing number of this ledger (spacing.py)
    refl = rnd.get("reflection") or {}
    comfort_map = refl.get("topic_comfort") or {}

    by_topic = _items_by_topic(rnd)
    new_gaps_by_topic, self_gap_topics = _round_gaps(rnd, refl)
    _drop_fact_gaps(rnd, policy, new_gaps_by_topic, warnings)
    resolved_by_topic = _resolved_notes(rnd)
    stops = _round_stops(rnd)

    summary = {}
    number_gaps(state)
    gap_index = {g.get("topic"): g for g in state["gaps"]}
    closures = closure_topics(
        state, rnd.get("learner_closed_gaps") or [], set(by_topic) | set(new_gaps_by_topic), gap_ids
    )
    touched = list(
        dict.fromkeys(
            list(by_topic)
            + list(new_gaps_by_topic)
            + [t for t in resolved_by_topic if t]
            + [t for _, t in closures if t]
            + list(stops)
        )
    )
    before = touched_before(state, touched)
    inputs = _gap_inputs(new_gaps_by_topic)
    item_subs = _items_subtopic(by_topic)
    _warn_unknown_retests(rnd, gap_index, warnings)
    for tid, items in by_topic.items():
        summary[tid] = _schedule_tested_topic(
            state,
            tid,
            items,
            comfort_map.get(tid),
            tid in self_gap_topics,
            stops,
            policy,
            rdate,
            theme,
            block,
            new_gaps_by_topic,
        )
    _schedule_untested_topics(
        state, by_topic, new_gaps_by_topic, self_gap_topics, stops, policy, rdate, summary
    )
    for tid in list(by_topic) + [t for t in new_gaps_by_topic if t not in by_topic]:
        _apply_gap(
            state,
            tid,
            by_topic,
            new_gaps_by_topic.get(tid),
            [n for n in resolved_by_topic.get(tid, []) if n],
            gap_index,
            item_subs,
            gap_ids,
            rdate,
            summary,
            warnings,
            rnd["items"],
            rnd.get("log_id") or rnd.get("id") or state["next_id"],
        )
    changes, closed = _learner_closures(state, rnd, closures, stops, rdate, summary)
    ratings_before = _rate_domains(state, summary)

    started, ended, minutes, timing = _round_time(rnd)
    sid = rnd.get("log_id") or rnd.get("id") or state["next_id"]
    if any(x.get("id") == sid for x in state["sessions"] + state["previous"]):
        die("session id %s is already recorded" % sid)
    entry = _session_entry(
        rnd, refl, by_topic, sid, rdate, started, ended, minutes, timing, comfort_map
    )
    fill_pairs(state, entry)
    errata_ids = _log_errata(state, rnd, sid, rdate, warnings)
    if errata_ids:
        entry["errata"] = errata_ids
    if closed:
        entry["learner_closed_gaps"] = closed
    if stops:
        entry["stops"] = [
            {k: s[k] for k in ("topic", "date", "item") if s.get(k) is not None}
            for s in stops.values()
        ]
    entry["undo"] = undo_record(state, before, by_topic, inputs, resolved_by_topic, ratings_before)

    state["sessions"].append(entry)
    state["next_id"] = "S%04d" % (max(id_num(sid), id_num(state["next_id"]) - 1) + 1)
    state["updated"] = iso(today)
    return entry, summary, warnings, errata_ids, changes


# ---- apply_round's steps, in the order it takes them


def _items_by_topic(rnd):
    """The round's items by topic, each checked for its topic and confidence."""
    by_topic = {}
    for it in rnd["items"]:
        tid = it.get("topic")
        if not tid:
            die("every item needs a 'topic' id")
        conf = it.get("confidence")
        if conf and str(conf).lower() not in CONFIDENCE_LEVELS:
            die("confidence must be one of %s" % (CONFIDENCE_LEVELS,))
        by_topic.setdefault(tid, []).append(it)
    return by_topic


def _round_gaps(rnd, refl):
    """The gaps the round writes (the examiner's, then the learner's own from the reflection),
    by topic, and the topics with a gap the learner reported themselves."""
    gaps_in = list(rnd.get("gaps") or []) + list(refl.get("self_gaps") or [])
    new_gaps_by_topic = {}
    for g in gaps_in:
        if not g.get("topic") or not g.get("gap"):
            die("each gap needs 'topic' and 'gap'")
        new_gaps_by_topic.setdefault(g["topic"], []).append(g)
    self_gap_topics = {g["topic"] for g in gaps_in if g.get("source") == "self"}
    self_gap_topics |= set(
        rnd.get("self_gap_topics") or []
    )  # a round recorded by 5.0 or earlier applied again
    return new_gaps_by_topic, self_gap_topics


CARD_HELD = "card_held"


def keep_gaps_of_held(rnd, topics, policy, warnings):
    """A miss whose facts were to go to cards keeps its gap where one of those cards was held back (#938):
    the gaps of `rnd` on `topics` are marked, for this save and for the close, which applies the round
    again. One that the examiner never wrote is asked for."""
    for tid in sorted(set(topics) & carded_fact_topics(rnd.get("items"), policy)):
        mine = [g for g in rnd.get("gaps") or [] if isinstance(g, dict) and g.get("topic") == tid]
        for g in mine:
            g[CARD_HELD] = True
        if not mine:
            warnings.append(
                "%s: a card of it was held back and it has no gap: if that card was to carry something the "
                "learner missed, write the gap into round.json and run save again" % tid
            )


def _drop_fact_gaps(rnd, policy, new_gaps_by_topic, warnings):
    """Issue #228: with config.spacing.fact_misses_to_cards, a topic whose misses this round are
    fact misses only, the main decision right or wrong (carded_fact_topics), opens no gap: its
    facts go to cards, queued first (a wrong decision also returns sooner, #196). The examiner's
    gaps on it (source `graded`, or none) are dropped with a warning; a transfer gap and the
    learner's own report are kept, and one whose topic has a card that `save` held back (CARD_HELD, #938)."""
    for tid in carded_fact_topics(rnd.get("items"), policy):
        gs = new_gaps_by_topic.get(tid) or []
        kept = [g for g in gs if (g.get("source") or "graded") != "graded" or g.get(CARD_HELD)]
        if len(kept) == len(gs):
            continue
        warnings.append(
            "%s: the misses are facts only, so no gap is opened "
            "(config.spacing.fact_misses_to_cards): the examiner's gap was dropped; the facts go "
            "to cards, queued first" % tid
        )
        if kept:
            new_gaps_by_topic[tid] = kept
        else:
            del new_gaps_by_topic[tid]


def _resolved_notes(rnd):
    """The round's notes of what is now clear, by topic (a topic alone: no note)."""
    resolved_by_topic = {}
    for r in rnd.get("resolved") or []:
        if isinstance(r, str):
            r = {"topic": r, "note": None}
        resolved_by_topic.setdefault(r.get("topic"), []).append(r.get("note"))
    return resolved_by_topic


def _round_stops(rnd):
    """The learner's stops (issue #75), by topic: the topic goes to the longest interval and its
    gaps close."""
    stops = {}
    for s in rnd.get("stops") or []:
        s = {"topic": s} if isinstance(s, str) else dict(s or {})
        if not s.get("topic"):
            die("each stop needs 'topic'")
        stops.setdefault(s["topic"], s)
    return stops


def _gap_inputs(new_gaps_by_topic):
    """The round's own gaps as the undo record keeps them, to apply the round again."""
    return {
        tid: [
            {
                k: (clip(g[k], CLIP_GAP) if k == "gap" else gap_note(g[k]) if k == "note" else g[k])
                for k in (
                    "gap",
                    "source",
                    "auto",
                    "domain",
                    "label",
                    "subtopic",
                    "item",
                    "note",
                    CARD_HELD,
                )
                if g.get(k) is not None
            }
            for g in gs
        ]
        for tid, gs in new_gaps_by_topic.items()
    }


def _items_subtopic(by_topic):
    """The sub-topic a gap is on (issue #81) when it names none: the one this round's items on
    its topic were on, when they were all on one."""
    item_subs = {}
    for tid, items in by_topic.items():
        subs = {i.get("subtopic") for i in items}
        if len(subs) == 1 and None not in subs:
            item_subs[tid] = subs.pop()
    return item_subs


def _warn_unknown_retests(rnd, gap_index, warnings):
    """A warning for each item whose `retests` names no open gap on its topic."""
    for it in rnd["items"]:
        g = gap_index.get(it["topic"])
        if it.get("retests") and (not g or it["retests"] not in (g["id"], it["topic"])):
            warnings.append(
                "%s %s: 'retests' names %s, which is not an open gap on that topic"
                % (it.get("type"), it["topic"], it["retests"])
            )


def _schedule_tested_topic(
    state,
    tid,
    items,
    comfort,
    self_gap,
    stops,
    policy,
    rdate,
    theme,
    block,
    new_gaps_by_topic,
):
    """Schedule a topic the round tested, from its items' scores and the learner's comfort, and
    add the gaps its items open by themselves (a misconception, a missed basis question) to
    `new_gaps_by_topic`. `policy`: the ledger's spacing policy (spacing.py). Returns the topic's
    line of the summary."""
    intervals = list(policy.intervals_days)
    t = ensure_topic(
        state,
        tid,
        items[0].get("domain"),
        next((i.get("label") for i in items if i.get("label")), None),
    )
    adj = [adjusted_item_mastery(i) for i in items]
    mastery = round_half(sum(m for m, _ in adj) / len(adj))
    misconception = any(mc for _, mc in adj)
    try:
        comfort = None if comfort is None else max(1, min(5, int(round(float(comfort)))))
    except (TypeError, ValueError):
        comfort = None
    fact = fact_miss_kind(items) if policy.fact_misses_to_cards else None
    step, due, calibration, interval = schedule_topic(
        t.get("step"), mastery, comfort, misconception, self_gap, intervals, rdate, policy, fact
    )
    pause = policy.drilldown_pause_days
    limited = (
        not answered_well(mastery, calibration)
        and interval < pause
        and drilldown_over(state, tid, theme, block, policy)
    )
    if limited:  # the drill-down on this topic is used up: it comes back later, not next round
        interval, due = pause, rdate + dt.timedelta(days=pause)
    if tid in stops:  # the learner's stop: the longest interval, whatever the rules above said
        limited, step, interval = False, len(intervals) - 1, intervals[-1]
        due = rdate + dt.timedelta(days=interval)
    t.update(
        {
            "last": iso(rdate),
            "attempts": int(t.get("attempts") or 0) + 1,
            "mastery": mastery,
            "step": step,
            "due": iso(due),
            "comfort": comfort,
            "calibration": calibration,
        }
    )
    if tid in stops:
        t["stopped"] = iso(rdate)
    else:
        t.pop("stopped", None)  # tested again: the stop has done its work
    t["history"].append([iso(rdate), mastery, comfort, calibration])
    t["history"] = t["history"][-CAP_HISTORY:]
    _add_automatic_gaps(tid, items, adj, misconception, rdate, new_gaps_by_topic)
    line = {
        "mastery": mastery,
        "step": step,
        "due": iso(due),
        "interval_days": interval,
        "calibration": calibration,
        "comfort": comfort,
        "misconception": misconception,
    }
    if fact and not misconception:  # issue #196: the topic kept its rung, the facts go to cards
        line["fact_miss"] = fact
    if limited:
        line["drilldown_limit"] = True
    if tid in stops:
        line["stopped"] = True
    return line


def _add_automatic_gaps(tid, items, adj, misconception, rdate, new_gaps_by_topic):
    """The gaps a tested topic's items open by themselves: a confident wrong answer (unless the
    examiner wrote a misconception gap), and a basis question missed (rule 14: on the item's own
    clinical topic, unless the examiner wrote a gap there or the misconception did)."""
    if misconception and not any(
        g.get("source") == "misconception" for g in new_gaps_by_topic.get(tid, [])
    ):
        wrong = next(
            (i.get("subtopic") for i, (_, mc) in zip(items, adj) if mc and i.get("subtopic")),
            None,
        )
        new_gaps_by_topic.setdefault(tid, []).append(
            dict(
                {
                    "topic": tid,
                    "source": "misconception",
                    "auto": True,
                    "gap": "Confident but incorrect answer on %s; re-test the same decision point."
                    % iso(rdate),
                },
                **({"subtopic": wrong} if wrong else {}),
            )
        )
    missed = next((i for i in items if i.get("basis") is True and not item_answered_well(i)), None)
    if missed and not any(g.get("source") != "self" for g in new_gaps_by_topic.get(tid, [])):
        new_gaps_by_topic.setdefault(tid, []).append(
            dict(
                {
                    "topic": tid,
                    "source": "graded",
                    "auto": True,
                    "gap": "Missed the basis of a decision on %s (%s); re-test the decision and what it rests on."
                    % (
                        iso(rdate),
                        clip(missed.get("stem_summary") or "the basis question", 90),
                    ),
                },
                **({"subtopic": missed["subtopic"]} if missed.get("subtopic") else {}),
            )
        )


def _schedule_untested_topics(
    state, by_topic, new_gaps_by_topic, self_gap_topics, stops, policy, rdate, summary
):
    """The topics the round writes on without testing them: a gap from the examiner (e.g. a
    transfer gap) only makes sure the topic is in the ledger; a gap the learner reported brings
    the topic back within the policy's self_gap_return_days (a week); a stop sends it to the
    longest interval."""
    intervals = list(policy.intervals_days)
    for tid in [t for t in new_gaps_by_topic if t not in self_gap_topics and t not in by_topic]:
        g0 = new_gaps_by_topic[tid][0]  # e.g. a transfer gap on a topic not tested this round
        ensure_topic(state, tid, g0.get("domain"), g0.get("label"))
    for tid in [t for t in new_gaps_by_topic if t in self_gap_topics and t not in by_topic]:
        g0 = new_gaps_by_topic[tid][0]
        t = ensure_topic(state, tid, g0.get("domain"), g0.get("label"))
        target = rdate + dt.timedelta(days=policy.self_gap_return_days)
        cur = parse_date(t.get("due"))
        if cur is None or cur > target:
            t["due"] = iso(target)
        summary[tid] = {"self_reported_only": True, "due": t["due"]}
    for tid in [t for t in stops if t not in by_topic]:
        # a stop on a topic this round wrote a gap on without testing it (the stop was said on an
        # earlier round's item): the topic goes to the longest interval all the same
        t = ensure_topic(state, tid)
        t.update(
            {
                "step": len(intervals) - 1,
                "due": iso(rdate + dt.timedelta(days=intervals[-1])),
                "stopped": iso(rdate),
            }
        )
        summary.setdefault(tid, {}).update({"due": t["due"], "stopped": True})


def _apply_gap(
    state,
    tid,
    by_topic,
    new,
    notes,
    gap_index,
    item_subs,
    gap_ids,
    rdate,
    summary,
    warnings,
    items,
    sid,
):
    """The open gap on `tid` after the round: written (or written again) from the round's new
    gaps `new`, closed by a retest answered well, or kept; `notes` (what is now clear) are
    resolved as partial."""
    existing = gap_index.get(tid)
    # the items of this round that say they test the open gap (by its id; by its topic for a
    # round planned before the gap had an id)
    retests = [
        i for i in by_topic.get(tid, []) if existing and i.get("retests") in (existing["id"], tid)
    ]
    # a hidden retest (issue #755) was given its own point, so nothing is said of the gap: a
    # warning here, or a gap reported as not retested, would mark it. `retests` on the same item
    # means what it means on any: the item asked the gap's point too, and answered well closes it
    unsaid = not retests and any(i.get("pair") for i in by_topic.get(tid, []))
    if existing and tid in by_topic and not retests and not unsaid:
        warnings.append(
            "%s has open gap %s and no item says it retests it; if an item tested that "
            'point, add "retests": "%s" to it (the gap stays open otherwise)'
            % (tid, existing["id"], existing["id"])
        )
    if new:
        gap_index[tid] = _write_gap(
            state, tid, existing, new, by_topic, retests, item_subs, gap_ids, rdate, items, sid
        )
        _partial_notes(state, tid, notes, rdate)
    elif existing and tid in by_topic:
        calibration = summary.get(tid, {}).get("calibration")
        if not unsaid:
            summary.setdefault(tid, {})["gap_retested"] = bool(retests)
        if _retest_closes(existing, retests, calibration, rdate):
            state["gaps"].remove(existing)
            del gap_index[tid]
            state["resolved"].append(closed_gap(existing, iso(rdate)))
            summary.setdefault(tid, {})["gap_resolved"] = True
        else:
            if retests:
                existing["last_retested"] = iso(rdate)
            _partial_notes(state, tid, notes, rdate)
    elif notes:
        _partial_notes(state, tid, notes, rdate)


def _write_gap(state, tid, existing, new, by_topic, retests, item_subs, gap_ids, rdate, items, sid):
    """Write the open gap on `tid` from the round's new gaps, in place of `existing` (keeping
    its id and the date it opened), at the end of the ledger's gaps. Returns the gap."""
    graded = [g["gap"] for g in new if g.get("source") != "self"]
    selfrep = [g["gap"] for g in new if g.get("source") == "self"]
    sources = sorted({g.get("source") or "graded" for g in new})
    gap_text = "; ".join(graded) if graded else "; ".join(selfrep)
    if existing and all(g.get("auto") for g in new if g.get("source") != "self"):
        gap_text = "%s | %s" % (existing.get("gap"), gap_text) if existing.get("gap") else gap_text
        sources = sorted(set(sources) | set(existing.get("source") or []))
    entry = {
        "topic": tid,
        "gap": clip(gap_text, CLIP_GAP),
        "self": clip("; ".join(selfrep), 200) or None,
        "source": sources,
        "date": iso(rdate),
        "opened": (existing or {}).get("opened") or (existing or {}).get("date") or iso(rdate),
    }
    sub = (
        next(
            (g.get("subtopic") for g in new if g.get("subtopic") and g.get("source") != "self"),
            None,
        )
        or next((g.get("subtopic") for g in new if g.get("subtopic")), None)
        or item_subs.get(tid)
        or (existing or {}).get("subtopic")
    )
    if sub:
        entry["subtopic"] = sub
    if existing:
        entry["id"] = existing["id"]
        # a gap written again after its retest has had its one targeted retest
        if tid in by_topic and (retests or not gap_awaits_retest(existing)):
            entry["last_retested"] = iso(rdate)
        state["gaps"].remove(existing)
    else:
        entry["id"] = gap_id_for(state, tid, gap_ids)
    carry_origin(state, entry, existing, new, items, sid)
    state["gaps"].append(entry)
    return entry


def _retest_closes(existing, retests, calibration, rdate):
    """Whether the round's retests close the open gap `existing`. A gap closes only on an item
    that tested that gap and was answered well. A good score on another point of the same topic
    says nothing about the point that was missed."""
    ex_date = parse_date(existing.get("date"))
    answered = [adjusted_item_mastery(i) for i in retests]
    well = (
        bool(answered)
        and not any(mc for _, mc in answered)
        and round_half(sum(m for m, _ in answered) / len(answered)) >= 4
    )
    return (
        well
        and calibration not in ("overconfident", "confident_error")
        and (ex_date is None or ex_date < rdate)
    )


def _partial_notes(state, tid, notes, rdate):
    """The round's notes of what is now clear on `tid`, resolved as partial."""
    for n in notes:
        state["resolved"].append(
            {"topic": tid, "note": clip(n, 200), "resolved": iso(rdate), "partial": True}
        )


def _learner_closures(state, rnd, closures, stops, rdate, summary):
    """The gaps the learner closes, after the round (a gap it opened can be closed too), and
    every gap still open on a topic the learner stopped. Returns (changes, closed): the
    closures for the log (none for one said again) and for the session entry."""
    changes, closed = [], []
    for req, tid in closures:
        if tid is None:  # closed elsewhere since this round first closed it: kept as it was
            closed.append(
                dict(
                    {"id": req["gap"], "topic": req.get("topic")},
                    **({"stop": True} if req.get("stop") else {}),
                )
            )
            continue
        if (req.get("again") or req.get("had")) and not any(
            req["gap"] in (g.get("id"), g.get("topic")) for g in state["gaps"]
        ):
            continue  # its retest, answered well this time, closed it, or it never opened
        ch = learner_close_gap(
            state,
            req,
            req.get("date") or iso(rdate),
            sid=rnd.get("log_id") or rnd.get("id") or state["next_id"],
        )
        closed.append(
            dict(
                {"id": ch["gap"], "topic": ch["topic"]},
                **({"stop": True} if ch.get("stop") else {}),
            )
        )
        if not req.get("again"):
            summary.setdefault(ch["topic"], {})["gap_closed_by_learner"] = True
            changes.append(ch)
    # a stop closes every gap still open on its topic, the ones this round opened included
    for tid, s in stops.items():
        for g in [g for g in state["gaps"] if g.get("topic") == tid]:
            ch = learner_close_gap(
                state,
                {"gap": g["id"], "stop": True},
                s.get("date") or iso(rdate),
                sid=rnd.get("log_id") or rnd.get("id") or state["next_id"],
            )
            closed.append({"id": ch["gap"], "topic": tid, "stop": True})
            summary.setdefault(tid, {})["gap_closed_by_learner"] = True
            if not s.get("again"):
                changes.append(ch)
    return changes, closed


def _rate_domains(state, summary):
    """The learner's comfort with each topic, folded into their rating of its domain. Returns
    the ratings as they were before."""
    ratings = state["profile"].setdefault("domain_self_ratings", {})
    ratings_before = copy.deepcopy(ratings)
    for tid, s in summary.items():
        c = s.get("comfort")
        if c is None:
            continue
        d = state["topics"][tid]["domain"]
        prev = ratings.get(d)
        prev = prev.get("rating") if isinstance(prev, dict) else prev
        ratings[d] = c if prev is None else round((2 * float(prev) + c) / 3.0, 1)
    return ratings_before


def _round_time(rnd):
    """The round's start, end, minutes and timing. Measured from the round's stamps (`save` and
    `close` put `timing` there from the work folder; a round.json may carry its own `stamps`).
    Without stamps there is only the start and the end: no idle time can be cut from that, so a
    whole session of more than LEGACY_MINUTES_CAP minutes is not recorded as a duration at all,
    and none is `timing`."""
    timing = rnd.get("timing") if isinstance(rnd.get("timing"), dict) else None
    if timing is None and rnd.get("stamps"):
        measured = round_timing(rnd["stamps"])
        if measured:
            timing = measured["timing"]
            rnd.update({k: measured[k] for k in ("started_at", "ended_at", "minutes")})
    started, ended, minutes = rnd.get("started_at"), rnd.get("ended_at"), rnd.get("minutes")
    if minutes is None and started and ended:
        a, b = parse_stamp(str(started)), parse_stamp(str(ended))
        minutes = max(1, int(round((b - a).total_seconds() / 60.0))) if a and b and b >= a else None
        if minutes is not None and minutes > LEGACY_MINUTES_CAP:
            minutes = None
    return started, ended, minutes, timing


def _session_entry(rnd, refl, by_topic, sid, rdate, started, ended, minutes, timing, comfort_map):
    """The round's session entry, before its errata, closures, stops and undo record."""
    mcq_items = [it for it in rnd["items"] if it.get("type") == "mcq"]
    has_case = any(is_case(it) for it in rnd["items"])
    all_m = [adjusted_item_mastery(it)[0] for it in rnd["items"]]
    entry = {
        "id": sid,
        "date": iso(rdate),
        "started_at": started,
        "ended_at": ended,
        "minutes": minutes,
        "reading_minutes": refl.get("reading_minutes", rnd.get("reading_minutes")),
        "title": clip(rnd.get("title"), 120),
        "summary": clip(rnd.get("summary"), 300),
        "tags": rnd.get("tags") or [],
        "topics": list(by_topic.keys()),
        "format": rnd.get("case_format") if has_case else None,
        "mcqs": len(mcq_items),
        "mcq_correct": sum(1 for it in mcq_items if it.get("correct") is True),
        "focused": sum(1 for it in rnd["items"] if it.get("type") == "focused"),
        "score": round(sum(all_m) / len(all_m), 2),
        "items": [compact_item(it) for it in rnd["items"]],
        "why": rnd.get("selection_reasons") or {},
        "self_performance": refl.get("performance"),
        "self_comfort": {k: v for k, v in comfort_map.items()},
        "reflection": {
            "solid": clip(refl.get("solid"), 300),
            "gaps": clip(refl.get("gaps"), 300),
            "skipped": bool(refl.get("skipped")),
        }
        if rnd.get("reflection") is not None
        else None,
        "key_learning": [clip(k, 200) for k in rnd.get("key_learning") or []],
        "case": {
            k: clip(rnd["case"].get(k), 80)
            for k in ("patient", "setting", "presentation", "diagnosis", "twist")
            if rnd["case"].get(k)
        }
        if rnd.get("case") and has_case
        else None,
        "grade_changes": rnd.get("grade_changes") or [],
        "drill": rnd.get("drill"),
    }
    if timing is not None:
        entry["timing"] = {k: timing.get(k) for k in TIMING_PARTS}
        entry["timing"].update({k: timing[k] for k in TIMING_MORE if timing.get(k) is not None})
    # the basis question (rule 14): planned (`why`, from the plan) and whether an item asked it;
    # basis_owed and basis_question_eligible read these records
    asked = any(it.get("basis") is True for it in rnd["items"])
    if asked or isinstance(rnd.get("basis"), dict):
        entry["basis"] = {"why": (rnd.get("basis") or {}).get("why"), "asked": asked}
    if entry["case"] is not None:
        entry["case"]["topic"] = next((it["topic"] for it in rnd["items"] if is_case(it)), None)
        sub = next((it.get("subtopic") for it in rnd["items"] if is_case(it)), None)
        if sub:
            entry["case"]["subtopic"] = sub
    return entry


def _log_errata(state, rnd, sid, rdate, warnings):
    """Log the round's errata, and the pending errata it says it logged. Returns their ids."""
    errata_ids = []
    n = max([id_num(e.get("id")) for e in state["errata"] + state["pending_errata"]] + [0]) + 1
    for e in rnd.get("errata") or []:
        if not e.get("corrects") or not e.get("correction"):
            die("each erratum needs 'corrects' (session id) and 'correction'")
        # an erratum is logged once: the same round applied again finds it logged already
        same = next(
            (
                x
                for x in state["errata"]
                if x.get("logged_in") == sid
                and x.get("corrects") == e["corrects"]
                and x.get("correction") == e["correction"]
            ),
            None,
        )
        if same:
            errata_ids.append(same["id"])
            continue
        e = dict(e, id="E%04d" % n, found=e.get("found") or iso(rdate), logged_in=sid)
        n += 1
        state["errata"].append(e)
        errata_ids.append(e["id"])
    wanted = rnd.get("pending_errata_logged") or []
    if wanted == "all":
        wanted = [e.get("id") for e in state["pending_errata"]]
    for eid in wanted:
        hit = next((e for e in state["pending_errata"] if e.get("id") == eid), None)
        if not hit and any(
            e.get("id") == eid and e.get("logged_in") == sid for e in state["errata"]
        ):
            errata_ids.append(eid)
            continue
        if not hit:
            warnings.append("pending erratum %s not found" % eid)
            continue
        state["pending_errata"].remove(hit)
        state["errata"].append(dict(hit, logged_in=sid))
        errata_ids.append(eid)
    return list(dict.fromkeys(errata_ids))


# ---------------------------------------------------------------- a round in the ledger: record, amend, undo
#
# A round is recorded once (record_round). Every later change to it, whether `save` run again, the
# reflection (`close`), a dispute, a learner-set score or a gap the learner closes, is the same
# step: undo the round (undo_round) and apply it again with the amended input (apply_round_again),
# through the one apply_round. To undo it, each session entry keeps an undo record (`undo`) of only
# what the round changed, and only for the topics on which it is still the latest round: recording
# a later round on a topic takes the topic out of the earlier round's record (claim_topics). So a
# round applied again changes the schedule of the topics it was the last to touch; a topic tested
# since keeps the schedule the later round gave it, and only the record of the round changes.


def touched_before(state, tids):
    """What a round is about to change on topics `tids`: the topic without its history, its
    history, its open gap with the gap's place in the list, the number of its resolved gaps."""
    out = {}
    for tid in tids:
        t = state["topics"].get(tid)
        at = None
        for i, g in enumerate(state["gaps"]):
            if g.get("topic") == tid:
                at = [i, copy.deepcopy(g)]
        out[tid] = {
            "topic": None
            if t is None
            else copy.deepcopy({k: v for k, v in t.items() if k != "history"}),
            "history": list((t or {}).get("history") or []),
            "gap": at,
            "resolved": sum(1 for r in state["resolved"] if r.get("topic") == tid),
        }
    return out


def undo_record(state, before, tested, inputs, notes, ratings_before):
    """The undo record of a round just applied: per topic it touched, the values it changed
    (`was`; `new`: it created the topic), whether it added a history row (`row`, with the rows the
    cap cut, `cut`), the gap before it (`gap`: [place, gap], or null for none) when the round
    changed it, how many resolved entries it added (`resolved`), and the round's own input on the
    topic, so the round can be applied again from its session entry (`in`: its gaps; `notes`:
    its partly resolved notes). `ratings`: the comfort ratings before it, per domain it changed."""
    topics = {}
    for tid, b in before.items():
        t = state["topics"].get(tid)
        rec = {}
        if b["topic"] is None:
            if t is not None:
                rec["new"] = True
        elif t is not None:
            was = {k: v for k, v in b["topic"].items() if t.get(k) != v}
            if was:
                rec["was"] = was
            added = [k for k in t if k != "history" and k not in b["topic"]]
            if added:  # a key the round put on the topic (`stopped`): taken off again
                rec["added"] = added
            if tid in tested:
                rec["row"] = True
                cut = b["history"][: max(0, len(b["history"]) + 1 - len(t.get("history") or []))]
                if cut:
                    rec["cut"] = cut
        now = None
        for g in state["gaps"]:
            if g.get("topic") == tid:
                now = g
        if (b["gap"] or [None, None])[1] != now:
            rec["gap"] = b["gap"]
        n = sum(1 for r in state["resolved"] if r.get("topic") == tid) - b["resolved"]
        if n > 0:
            rec["resolved"] = n
        if inputs.get(tid):
            rec["in"] = inputs[tid]
        kept = [clip(x, 200) for x in notes.get(tid) or [] if x]
        if kept:
            rec["notes"] = kept
        topics[tid] = rec
    out = {"topics": topics}
    ratings = state["profile"]["domain_self_ratings"]
    changed = {d: ratings_before.get(d) for d in ratings if ratings.get(d) != ratings_before.get(d)}
    if changed:
        out["ratings"] = changed
    return out


def gap_id_for(state, tid, gap_ids=None):
    """The id of a gap a round opens on `tid`: the one it had when the round was applied before,
    if it is free, else the next number."""
    want = (gap_ids or {}).get(tid)
    if want and all(g.get("id") != want for g in state["gaps"] + state["resolved"]):
        return want
    # never an id another gap of the round is to have back
    kept = [id_num(i) for i in (gap_ids or {}).values()]
    return "G%04d" % (max([number_gaps(state)] + kept) + 1)


def closure_topics(state, reqs, tested, gap_ids=None):
    """The gaps a round's `learner_closed_gaps` name, each with its topic: [(req, topic)], `req`
    as {"gap": ref, "note", "date", "again"}. A gap counts if it is open or the round may open it
    (on a topic it tests or writes a gap on; by the id it had when the round was applied before,
    marked `had`: with a score changed in the same breath the round may no longer open it).
    `again` marks a closure the round already had: if its gap is no longer there to close (it
    was closed elsewhere), the topic is None and the closure is kept as it was."""
    out = []
    for req in reqs:
        req = {"gap": req} if isinstance(req, str) else dict(req or {})
        ref = req.get("gap") or req.get("id") or req.get("topic")
        req["gap"] = ref
        g = next((x for x in state["gaps"] if ref and ref in (x.get("id"), x.get("topic"))), None)
        tid = (
            g["topic"]
            if g
            else ref
            if ref in tested
            else next((t for t, i in (gap_ids or {}).items() if i == ref and t in tested), None)
        )
        if tid is None and not req.get("again"):
            die(
                "no open gap %s to close (open: %s)"
                % (
                    ref,
                    ", ".join("%s %s" % (x.get("id"), x.get("topic")) for x in state["gaps"])
                    or "none",
                )
            )
        if tid and (gap_ids or {}).get(tid) and ref in (tid, gap_ids[tid]):
            req["had"] = True
        out.append((req, tid))
    return out


def restore(state, snap):
    """Put back the whole tables 5.0 kept for a round still unreflected (`_snapshot`): read once,
    to close such a round. The tables are as that engine wrote them: they go through the fill of
    the load step again."""
    state["topics"], state["gaps"], state["resolved"], state["agg"] = (
        snap["topics"],
        snap["gaps"],
        snap["resolved"],
        snap["agg"],
    )
    state["profile"]["domain_self_ratings"] = snap["ratings"]
    state["errata"], state["pending_errata"], state["next_id"] = (
        snap["errata"],
        snap["pending_errata"],
        snap["next_id"],
    )
    fill_defaults(state)


def legacy_undo(st, sess, later):
    """An undo record for a round recorded by 5.0 or earlier, which keeps none: the topics on which it is
    still the latest round, put back to the step it started from (`steps_before`) and the history
    row before it. Its gaps, resolved gaps and comfort ratings are not known: they stay as they
    are (`partial`)."""
    date, topics = sess.get("date"), {}
    for tid in sess.get("topics") or []:
        t = st["topics"].get(tid)
        hist = (t or {}).get("history") or []
        if tid in later or not t or t.get("last") != date or not hist or hist[-1][0] != date:
            continue
        prev = hist[-2] if len(hist) > 1 else [None, None, None, None]
        topics[tid] = {
            "row": True,
            "was": {
                "step": (sess.get("steps_before") or {}).get(tid, t.get("step")),
                "attempts": max(0, int(t.get("attempts") or 1) - 1),
                "last": prev[0],
                "mastery": prev[1],
                "comfort": prev[2],
                "calibration": prev[3],
            },
        }
    return {"topics": topics, "partial": True}


def later_owned(st, pos):
    """The topics and comfort-rating domains a round after position `pos` owns (it changed them
    last): a round applied again leaves them as they are."""
    tids, doms = set(), set()
    for s in st["sessions"][pos + 1 :]:
        u = s.get("undo")
        if u is not None:
            tids |= set(u.get("topics") or {})
            doms |= set(u.get("ratings") or {})
            continue
        tids |= set(
            s.get("topics") or []
        )  # a round recorded by 5.0 or earlier: what it is known to touch
        tids |= {g.get("topic") for g in st["gaps"] if g.get("date") == s.get("date")}
        tids |= {r.get("topic") for r in st["resolved"] if r.get("resolved") == s.get("date")}
        doms |= {
            (st["topics"].get(t) or {}).get("domain") or domain_of(t)
            for t in s.get("self_comfort") or {}
        }
    return tids, doms


def claim_topics(st, pos):
    """The round at `pos` is now the latest on the topics and ratings its undo record holds:
    earlier rounds give them up."""
    u = st["sessions"][pos].get("undo") or {}
    tids, doms = set(u.get("topics") or {}), set(u.get("ratings") or {})
    for s in st["sessions"][:pos]:
        v = s.get("undo")
        if not v:
            continue
        for tid in tids & set(v.get("topics") or {}):
            del v["topics"][tid]
        for d in doms & set(v.get("ratings") or {}):
            del v["ratings"][d]
        if "ratings" in v and not v["ratings"]:
            del v["ratings"]


def owner_of(st, tid):
    """The round that is the latest on topic `tid` and can apply again on it, or None."""
    return next(
        (s for s in reversed(st["sessions"]) if tid in ((s.get("undo") or {}).get("topics") or {})),
        None,
    )


def undo_round(st, pos, u=None):
    """Take the round at position `pos` out of the ledger: its session entry, what it counts in
    the aggregates, and what its undo record `u` (default: the entry's) says it changed. A round
    saved by 5.0 and still unreflected keeps the whole tables it started from (`_snapshot`)
    instead: they are put back."""
    sess = st["sessions"].pop(pos)
    if st.get("unreflected") == sess.get("id"):
        st["unreflected"] = None
    if sess.get("_snapshot"):
        restore(st, copy.deepcopy(sess["_snapshot"]))
        return sess
    agg_add_session(st["agg"], sess, -1)
    u = u if u is not None else sess.get("undo") or {}
    recs = u.get("topics") or {}
    for tid, rec in recs.items():
        n = int(rec.get("resolved") or 0)
        for i in range(len(st["resolved"]) - 1, -1, -1):
            if n <= 0:
                break
            # a gap the fact-gap pass closed (#205) is not the round's to take back
            if (
                st["resolved"][i].get("topic") == tid
                and st["resolved"][i].get("closed_by") != "cards"
            ):
                del st["resolved"][i]
                n -= 1
    moved = {tid: rec["gap"] for tid, rec in recs.items() if "gap" in rec}
    if moved:
        st["gaps"] = [g for g in st["gaps"] if g.get("topic") not in moved]
        for at, g in sorted((x for x in moved.values() if x), key=lambda x: x[0]):
            st["gaps"].insert(min(int(at), len(st["gaps"])), copy.deepcopy(g))
    for tid, rec in recs.items():
        t = st["topics"].get(tid)
        if t is None:
            continue
        if rec.get("new"):
            del st["topics"][tid]
            continue
        t.update(copy.deepcopy(rec.get("was") or {}))
        for k in rec.get("added") or []:
            t.pop(k, None)
        if rec.get("row"):
            t["history"] = list(rec.get("cut") or []) + (t.get("history") or [])[:-1]
    ratings = st["profile"].setdefault("domain_self_ratings", {})
    for d, v in (u.get("ratings") or {}).items():
        if v is None:
            ratings.pop(d, None)
        else:
            ratings[d] = v
    return sess


def round_from_entry(st, sess):
    """The round input that applied again gives session entry `sess` back: the entry itself (its
    items, scores, comfort, reflection, ...) with the gaps and notes its undo record keeps, and
    the gaps the learner closed in it. For a 5.0 round still unreflected: the round it kept."""
    if sess.get("_round") is not None:
        return copy.deepcopy(sess["_round"])
    recs = (sess.get("undo") or {}).get("topics") or {}
    gaps, self_gaps, notes = [], [], []
    for tid, rec in recs.items():
        for g in rec.get("in") or []:
            (self_gaps if g.get("source") == "self" else gaps).append(dict(g, topic=tid))
        notes += [{"topic": tid, "note": n} for n in rec.get("notes") or []]
    items = []
    for it in sess.get("items") or []:
        it = copy.deepcopy(it)
        if it.get("stem") and not it.get("stem_summary"):
            it["stem_summary"] = it.pop("stem")
        items.append(it)
    rnd = {
        "log_id": sess["id"],
        "date": sess.get("date"),
        "items": items,
        "gaps": gaps,
        "resolved": notes,
        "case_format": sess.get("format"),
        "selection_reasons": copy.deepcopy(sess.get("why") or {}),
        "grade_changes": copy.deepcopy(sess.get("grade_changes") or []),
        "drill": copy.deepcopy(sess.get("drill")),
    }
    if isinstance(sess.get("basis"), dict):
        rnd["basis"] = {"why": sess["basis"].get("why")}
    for k in (
        "started_at",
        "ended_at",
        "minutes",
        "reading_minutes",
        "title",
        "summary",
        "tags",
        "key_learning",
        "case",
        "timing",
    ):
        if sess.get(k) is not None:
            rnd[k] = copy.deepcopy(sess[k])
    if sess.get("reflection") is not None:
        refl = dict(
            copy.deepcopy(sess["reflection"]),
            performance=sess.get("self_performance"),
            topic_comfort=copy.deepcopy(sess.get("self_comfort") or {}),
            self_gaps=self_gaps,
        )
        if sess.get("reading_minutes") is not None:
            refl["reading_minutes"] = sess["reading_minutes"]
        rnd["reflection"] = refl
    if (
        sess.get("undo") is None
    ):  # recorded by 5.0 or earlier: its self-reported gaps are known only from the gaps
        rnd["self_gap_topics"] = sorted(
            g["topic"]
            for g in st["gaps"]
            if g.get("topic") in (sess.get("topics") or [])
            and "self" in (g.get("source") or [])
            and g.get("date") == sess.get("date")
        )
    # the learner's stops are applied again, and close their gaps again with them; a stop made
    # outright (no round of the period was the latest on its topic) stays as it was
    stops = [dict(s, again=True) for s in sess.get("stops") or [] if not s.get("outright")]
    if stops:
        rnd["stops"] = stops
    closed = []
    for c in sess.get("learner_closed_gaps") or []:
        if c.get("stop") and c.get("topic") in {s["topic"] for s in stops}:
            continue
        r = next(
            (
                x
                for x in reversed(st["resolved"])
                if x.get("closed_by") == "learner" and x.get("id") == c.get("id")
            ),
            {},
        )
        closed.append(
            dict(
                {
                    "gap": c.get("id"),
                    "topic": c.get("topic"),
                    "note": r.get("learner_note"),
                    "date": r.get("resolved"),
                    "again": True,
                },
                **({"stop": True} if c.get("stop") else {}),
            )
        )
    if closed:
        rnd["learner_closed_gaps"] = closed
    return rnd


def apply_round_again(st, sess, rnd, today):
    """Undo round `sess` and apply `rnd`, the same round with amended input, in its place. On the
    topics and comfort ratings a later round owns, the later round's values stay (decision 2 of
    issue #74: only the latest round on a topic is applied again). Returns what apply_round does."""
    if (sess.get("undo") or {}).get("frozen"):
        die(
            "round %s was recorded before the blueprint mapping of %s: it can no longer be applied again "
            "(its scores stay as recorded; a gap closed or a stop said on one of its topics applies "
            "outright)" % (sess.get("id"), sess["undo"]["frozen"])
        )
    pos = st["sessions"].index(sess)
    later_t, later_d = later_owned(st, pos)
    u = sess.get("undo")
    legacy = u is None and not sess.get("_snapshot")
    if legacy:
        u = legacy_undo(st, sess, later_t)
    partial = bool((u or {}).get("partial"))
    owned = set((u or {}).get("topics") or {})
    # the topics the amended round may touch that it must leave as they are
    refl = rnd.get("reflection") or {}
    cand = (
        {it.get("topic") for it in rnd.get("items") or []}
        | {g.get("topic") for g in rnd.get("gaps") or []}
        | {g.get("topic") for g in refl.get("self_gaps") or []}
        | {(r if isinstance(r, str) else r.get("topic")) for r in rnd.get("resolved") or []}
    )
    blocked = {t for t in cand if t and (t in later_t or (partial and t not in owned))}
    gaps_kept = (
        {t for t in cand if t} if partial else set()
    )  # a round recorded by 5.0 or earlier: its gaps are not known
    number_gaps(st)
    frozen = {}
    for tid in blocked | gaps_kept:
        gap = None
        for i, g in enumerate(st["gaps"]):
            if g.get("topic") == tid:
                gap = [i, copy.deepcopy(g)]
        frozen[tid] = (copy.deepcopy(st["topics"].get(tid)), gap)
    ratings_now = copy.deepcopy(st["profile"]["domain_self_ratings"])
    # the gaps it opened keep their ids when it opens them again
    gap_ids = {g["topic"]: g["id"] for g in st["gaps"] if g.get("topic") in owned and g.get("id")}
    for r in reversed(st["resolved"]):  # the latest: a topic may have had a gap before this one
        if r.get("topic") in owned and r.get("id"):
            gap_ids.setdefault(r["topic"], r["id"])
    # a stop on a topic a later round owns is only on record: said again here it would close the
    # later round's gap and take the topic out of its schedule
    stops = [{"topic": s} if isinstance(s, str) else s for s in rnd.get("stops") or []]
    held = [s for s in stops if s.get("topic") in later_t]
    if held:
        rnd = dict(rnd, stops=[s for s in stops if s.get("topic") not in later_t])
    old = undo_round(st, pos, u)
    tail, st["sessions"] = st["sessions"][pos:], st["sessions"][:pos]
    try:
        entry, summary, warnings, errata_ids, changes = apply_round(
            st, rnd, today, (old.get("block") or {}).get("theme"), gap_ids, old.get("block")
        )
    finally:
        st["sessions"] += tail
    for k in ("block", "url"):
        if old.get(k):
            entry[k] = old[k]
    if held:
        entry["stops"] = list(entry.get("stops") or []) + [
            {k: s[k] for k in ("topic", "date", "item") if s.get(k) is not None} for s in held
        ]
        shut = [
            c
            for c in old.get("learner_closed_gaps") or []
            if c.get("stop") and c.get("topic") in {s["topic"] for s in held}
        ]
        if shut:
            entry["learner_closed_gaps"] = list(entry.get("learner_closed_gaps") or []) + shut
    outright = [s for s in old.get("stops") or [] if s.get("outright")]
    if outright:
        entry["stops"] = list(entry.get("stops") or []) + outright
    errata = list(dict.fromkeys(list(old.get("errata") or []) + list(entry.get("errata") or [])))
    if errata:
        entry["errata"] = errata
    recs = entry["undo"]["topics"]
    for tid in [t for t in recs if t in blocked or t in gaps_kept]:
        n = int(recs[tid].get("resolved") or 0)
        for i in range(len(st["resolved"]) - 1, -1, -1):
            if n <= 0:
                break
            if (
                st["resolved"][i].get("topic") == tid
                and st["resolved"][i].get("closed_by") != "cards"
            ):
                del st["resolved"][i]
                n -= 1
        t0, g0 = frozen[tid]
        st["gaps"] = [g for g in st["gaps"] if g.get("topic") != tid]
        if g0:
            st["gaps"].insert(min(g0[0], len(st["gaps"])), g0[1])
        if tid not in blocked:
            for k in ("gap", "resolved", "in", "notes"):
                recs[tid].pop(k, None)
            continue
        if t0 is None:
            st["topics"].pop(tid, None)
        else:
            st["topics"][tid] = t0
        del recs[tid]
        summary.setdefault(tid, {})["tested_since"] = True
    ratings = st["profile"].setdefault("domain_self_ratings", {})
    for d in sorted(set(ratings) | set(ratings_now)):  # sorted: a set's order follows the hash seed
        if partial or d in later_d:
            if d in ratings_now:
                ratings[d] = ratings_now[d]
            else:
                ratings.pop(d, None)
            (entry["undo"].get("ratings") or {}).pop(d, None)
    if not entry["undo"].get("ratings"):
        entry["undo"].pop("ratings", None)
    if partial:
        entry["undo"]["partial"] = True
    if rnd.get("reflection") is None:  # still waiting for its reflection
        st["unreflected"] = entry["id"]
    agg_add_session(st["agg"], entry)
    claim_topics(st, pos)
    return entry, summary, warnings, errata_ids, changes


def record_round(st, rnd, today, again=None):
    """Apply the graded round `rnd` to ledger `st` (changed in place; `rnd` may be changed too).
    `again`: the session entry of this same round, recorded before (`save` run again): it is
    undone and `rnd` applied in its place, in the block it was counted in. Returns what record
    and save report about it."""
    if not rnd.get(
        "date"
    ):  # the round is dated when it is recorded; reflecting later keeps that date
        rnd["date"] = iso(today)
    # finalize a still-unreflected earlier session: it stays recorded with the reflection skipped
    if st.get("unreflected") and not again:
        for s in st["sessions"]:
            if s.get("id") == st["unreflected"]:
                s.pop("_snapshot", None)
                s.pop("_round", None)
                if s.get("reflection") is None:
                    agg_add_session(st["agg"], s, -1)
                    s["reflection"] = {"skipped": True}
                    agg_add_session(st["agg"], s)
        st["unreflected"] = None
    if again:
        entry, summary, warnings, errata_ids, changes = apply_round_again(st, again, rnd, today)
    else:
        # The round counts in its block here, once: applying it again keeps the block it was counted in.
        in_block = advance_block(st, parse_date(rnd.get("date")) or today)
        entry, summary, warnings, errata_ids, changes = apply_round(
            st, rnd, today, (in_block or {}).get("theme"), block=in_block
        )
        if in_block:
            entry["block"] = in_block
        agg_add_session(st["agg"], entry)
        claim_topics(st, len(st["sessions"]) - 1)
    if rnd.get("reflection") is None:
        st["unreflected"] = entry["id"]
    count_write(st, today, ROUND, log=True)
    out = {
        "gen": st["gen"],
        "session_id": entry["id"],
        "next_id": st["next_id"],
        "score": entry["score"],
        "topics": summary,
        "errata_ids": errata_ids,
        "errata_to_log": [e for e in st["errata"] if e.get("id") in errata_ids],
        "open_gaps": len(st["gaps"]),
        "reflection_pending": rnd.get("reflection") is None,
        "warnings": warnings,
    }
    if changes:
        out["learner_changes"] = changes
    return out


def report(out, size, result):
    """The printed result of a command that wrote the ledger: ok, out and bytes first."""
    return dict({"ok": True, "out": out, "bytes": size}, **result)


def reflect_round(st, refl, today, session=None, measured=None, base=None, keys=()):
    """Apply the reflection `refl` to the unreflected session of ledger `st` (or to `session`):
    the round is undone and applied again with the reflection (apply_round_again), changing `st`
    in place. `base`: the round as it stood before its reflection (round_from_entry), when `close`
    runs again on a round it closed. Returns what reflect and close report about it. `measured`:
    the round's time now that the reflection has arrived (round_timing), replacing what `save` had.
    `keys`: the key ids of the round's items in the order recorded, where the job knows them, so
    that two items of one type on one topic are told apart by `item`."""
    sid = session or st.get("unreflected")
    sess = next((s for s in st["sessions"] if s.get("id") == sid), None)
    if not sess or (base is None and sid != st.get("unreflected")):
        die(
            "no unreflected session to update (last: %s)"
            % (st["sessions"][-1].get("id") if st["sessions"] else None)
        )
    rnd = copy.deepcopy(base) if base is not None else round_from_entry(st, sess)
    rnd["reflection"] = refl
    if measured:
        rnd.update(measured)
    for k in ("grade_changes", "errata", "key_learning", "resolved"):
        if refl.get(k):
            rnd[k] = list(rnd.get(k) or []) + list(refl[k])
    ambiguous = []
    if refl.get("items"):  # grade changes expressed as new item scores
        if not isinstance(refl["items"], list) or not all(
            isinstance(ch, dict) for ch in refl["items"]
        ):
            die("the reflection's `items` must be a list of objects. Nothing was recorded")
        for ch in refl["items"]:
            hits = [
                i
                for i in rnd["items"]
                if (i.get("type"), i.get("topic")) == (ch.get("type"), ch.get("topic"))
            ]
            it = item_named(rnd["items"], keys, ch) if len(hits) > 1 else (hits or [None])[0]
            if len(hits) > 1 and not it:
                if any(keys):  # the wrong one would be given the score
                    die(
                        "the reflection's `items` names %s %s, and round %s has %d such items: give "
                        "its `item` (%s). Nothing was recorded"
                        % (
                            ch.get("type"),
                            ch.get("topic"),
                            sid,
                            len(hits),
                            ", ".join(
                                k for k, i in zip(keys, rnd["items"]) if any(i is h for h in hits)
                            ),
                        )
                    )
                ambiguous.append(  # a later job, without the key's ids: no score rather than a wrong one
                    "round %s has %d items %s %s and this job cannot tell them apart: neither score "
                    "was changed. Tell the learner, and put the dispute in part B"
                    % (sid, len(hits), ch.get("type"), ch.get("topic"))
                )
                continue
            if not it:  # never dropped: it may be the score a dispute the learner won gave
                die(
                    "the reflection's `items` names %s %s, which round %s does not hold (items: "
                    "%s): correct its type or topic. Nothing was recorded"
                    % (
                        ch.get("type"),
                        ch.get("topic"),
                        sid,
                        ", ".join("%s %s" % (i.get("type"), i.get("topic")) for i in rnd["items"]),
                    )
                )
            it.update({k: v for k, v in ch.items() if k not in ("type", "topic", "item", "key")})
    unscored = ambiguous + unscored_changes(rnd["items"], refl.get("grade_changes"), keys)
    # what the learner set themselves: after any dispute, so `graded` is the examiner's last word
    rdate = iso(parse_date(rnd.get("date")) or today)
    changes = []
    for req in refl.get("learner_scores") or []:
        ch = learner_score(find_item(rnd["items"], req, sid, keys), req, rdate)
        rnd["grade_changes"] = list(rnd.get("grade_changes") or []) + [ch.pop("grade_change")]
        changes.append(ch)
    said = []
    for req in refl.get("learner_stops") or []:
        stop, gc, ch = learner_stop(rnd["items"], req, sid, rdate, keys)
        rnd["grade_changes"] = list(rnd.get("grade_changes") or []) + [gc]
        rnd["stops"] = list(rnd.get("stops") or []) + [stop]
        said.append((req, ch))
    rnd["learner_closed_gaps"] = list(rnd.get("learner_closed_gaps") or []) + [
        dict({"gap": req} if isinstance(req, str) else req, date=rdate)
        for req in refl.get("learner_closed_gaps") or []
    ]
    entry, summary, warnings, errata_ids, closed = apply_round_again(st, sess, rnd, today)
    # the position notes said with the stops: `close` run again puts this round's in afresh
    st["positions"] = [
        p
        for p in st["positions"]
        if not (p.get("session") == sid and p.get("from") == "reflection")
    ]
    changes += stop_changes(st, said, sid, rdate, "reflection") + closed
    lapse_positions(st, today)
    if (
        st.get("unreflected") == sid
    ):  # a later round still waiting for its own reflection keeps waiting
        st["unreflected"] = None
    count_write(st, today, ROUND, log=True)
    warnings += unscored
    out = {
        "gen": st["gen"],
        "session_id": entry["id"],
        "topics": summary,
        "open_gaps": len(st["gaps"]),
        "errata_ids": errata_ids,
        "errata_to_log": [e for e in st["errata"] if e.get("id") in errata_ids],
        "warnings": warnings,
    }
    if changes:
        out["learner_changes"] = changes
    return out


def unscored_changes(items, changes, keys=()):
    """A warning for each dispute settled with a new score (`grade_changes`, the last one on its
    item) that the round does not hold: on no item of its topic, or on a topic the round has no
    item on. The outcome would stand in the log and the old score in the schedule. `items` as
    amended by the disputes, before any score the learner sets; `keys` as in reflect_round."""
    last = {}
    for g in changes or []:
        if isinstance(g, dict):
            one = item_named(items, keys, g)
            last[(g.get("topic"), id(one) if one else None)] = (g, one)
    out = []
    for (tid, _), (g, one) in last.items():
        held = [i.get("mastery") for i in ([one] if one else items) if i.get("topic") == tid]
        to = g.get("to")
        if not isinstance(to, (int, float)) or to == g.get("from") or to in held:
            continue
        name = g.get("item") or tid
        if not held:
            out.append(
                "the dispute on %s was settled at %s on topic %s, which no item of the round is on: "
                "correct its topic, give the new score in the reflection's `items` and close again "
                "(disputes.md)" % (name, to, tid)
            )
            continue
        out.append(
            "the dispute on %s was settled at %s, but the round still scores it %s: give the "
            "new score in the reflection's `items` and close again (disputes.md)"
            % (name, to, ", ".join(str(m) for m in held))
        )
    return out


# ---------------------------------------------------------------- position notes (issue #75)
#
# What the learner holds on one decision point of a topic, in their own words, said with a stop.
# Every later round on the topic carries it to the author (no item is keyed on that point) and to
# the examiner (the learner is not marked down on it). It ends when the learner drops it, when a
# progress review drops it, or when no review has confirmed it for POSITION_LAPSE_DAYS.


def position_input(req):
    """(point, text) of the position note a stop request carries, or None."""
    p = (req or {}).get("position")
    if not p:
        return None
    p = {"text": p} if isinstance(p, str) else p
    point = clip((p.get("point") or "").strip(), 160) if isinstance(p, dict) else ""
    text = (p.get("text") or "").strip() if isinstance(p, dict) else ""
    if not point or not text:
        die(
            "a position note needs 'point' (the one decision point, in a few words) and 'text' "
            "(what the learner holds, in their own words)"
        )
    return point, clip(text, 600)


def set_position(st, tid, point, text, date, sid, source):
    """Keep the learner's position note on topic `tid`; the same note said again is kept once."""
    pos = st["positions"]
    same = next(
        (
            p
            for p in pos
            if p.get("topic") == tid and p.get("point") == point and p.get("text") == text
        ),
        None,
    )
    if same:
        return same
    p = {
        "id": "P%04d" % (max([id_num(x.get("id")) for x in pos] + [0]) + 1),
        "topic": tid,
        "point": point,
        "text": text,
        "set": date,
        "confirmed": date,
        "session": sid,
        "from": source,
    }
    pos.append(p)
    return p


def standing_positions(st, today, tid=None):
    """The position notes in force on `today` (on topic `tid`), oldest first."""
    return [
        p
        for p in st["positions"]
        if (tid is None or p.get("topic") == tid)
        and (position_lapses(p) is None or position_lapses(p) >= today)
    ]


def lapse_positions(st, today):
    """Take the notes no review has confirmed for POSITION_LAPSE_DAYS out of the ledger."""
    keep = standing_positions(st, today)
    gone = [p for p in st["positions"] if p not in keep]
    st["positions"] = keep
    return gone


def position_for_round(p):
    """A note as the author and the examiner get it."""
    out = {k: p[k] for k in ("id", "point", "text", "set") if p.get(k)}
    if p.get("reopened"):
        out["reopened"] = p["reopened"]
    return out


# ---------------------------------------------------------------- what the learner sets themselves


def dispute_won(g):
    """Whether the grade change `g` is a dispute that the learner won, or that left both views standing."""
    return isinstance(g, dict) and g.get("outcome") in DISPUTE_OUTCOMES and g["outcome"] != "upheld"


def dispute_fault(g):
    """What was at fault in a dispute that was won (#942), one of DISPUTE_FAULTS; None where nobody said: a
    round closed before it was asked for."""
    said = g.get("fault")
    return said if said in DISPUTE_FAULTS else None


def item_named(items, keys, req):
    """The item of a round `req` names by its key id (`item`: "Q2"), given the items' `keys` in
    order; None when it names none, or one on another topic."""
    want = str((req or {}).get("item") or "").strip().lower()
    for k, it in zip(keys, items):
        if want and str(k).lower() == want and it.get("topic") == req.get("topic"):
            return it
    return None


def find_item(items, req, sid, keys=()):
    """The item of a round a learner-set score names: by topic, and where the round has more than
    one item on that topic by its key id (item_named) or by type."""
    if not isinstance(req, dict) or not req.get("topic"):
        die(
            "a learner-set score needs 'topic' (and 'type' when the round has two items on it) and 'score'"
        )
    typ = "case" if req.get("type") == "essay" else req.get("type")
    hits = [
        i
        for i in items
        if i.get("topic") == req["topic"]
        and (not typ or ("case" if is_case(i) else i.get("type")) == typ)
    ]
    if len(hits) > 1 and item_named(items, keys, req):
        return item_named(items, keys, req)
    if len(hits) != 1:
        die(
            "learner-set score: %s in round %s (items: %s)"
            % (
                "no item %s%s" % (typ + " " if typ else "", req["topic"])
                if not hits
                else "%d items on %s, name the 'type'" % (len(hits), req["topic"]),
                sid,
                ", ".join("%s %s" % (i.get("type"), i.get("topic")) for i in items),
            )
        )
    return hits[0]


def learner_score(it, req, date):
    """Set the score of item `it` to the learner's own. `mastery` becomes the learner's score
    (the one scheduling uses), `graded` keeps the examiner's, `set_by` says whose `mastery` is.
    Returns the change for the log, with the `grade_change` entry for the ledger."""
    try:
        score = float(req.get("score"))
    except (TypeError, ValueError):
        score = -1.0
    if not 0 <= score <= 5:
        die("learner-set score for %s: 'score' must be a number from 0 to 5" % req.get("topic"))
    score = int(score) if score == int(score) else score
    graded = it.get("graded") if it.get("set_by") == "learner" else it.get("mastery")
    it.update({"mastery": score, "graded": graded, "set_by": "learner"})
    label = req.get("item") or "%s %s" % (
        "case" if is_case(it) else it.get("type"),
        it.get("topic"),
    )
    note = clip(req.get("note"), 200)
    gc = {
        "item": label,
        "topic": it.get("topic"),
        "from": graded,
        "to": score,
        "outcome": LEARNER_SET,
        "examiner": graded,
        "learner": score,
        "date": date,
    }
    if note:
        gc["note"] = note
    return {
        "kind": "score",
        "item": label,
        "topic": it.get("topic"),
        "examiner": graded,
        "learner": score,
        "set_by": "learner",
        "date": date,
        "note": note,
        "grade_change": gc,
    }


def learner_stop(items, req, sid, date, keys=()):
    """ "I know this, stop bringing it back", said of one item of round `sid` (issue #75): the
    learner's score on it (STOP_SCORE when they name none), a learner-set score marked `stop`.
    Returns (stop, grade_change, change): the stop for the round's input (`stops`: apply_round
    closes the topic's gaps and schedules it at the longest interval), the `grade_changes` entry
    and the change for the log."""
    if not isinstance(req, dict) or not req.get("topic"):
        die(
            "a stop needs 'topic' (and 'type' when the round has two items on it); 'score' and "
            "'position' are optional"
        )
    req = dict(req, score=STOP_SCORE if req.get("score") is None else req["score"])
    position_input(req)  # a malformed note stops here, before anything is applied
    ch = learner_score(find_item(items, req, sid, keys), req, date)
    gc = dict(ch.pop("grade_change"), stop=True)
    ch["kind"] = "stop"
    return {"topic": req["topic"], "date": date, "item": ch["item"]}, gc, ch


def stop_changes(st, said, sid, date, source):
    """The changes for the log of the stops `said` ([(request, change)]) once they are applied,
    with the position note each may carry, which goes into the ledger here."""
    out = []
    for req, ch in said:
        note = position_input(req)
        if note:
            p = set_position(st, ch["topic"], note[0], note[1], date, sid, source)
            ch["position"] = {k: p[k] for k in ("id", "point", "text")}
        out.append(ch)
    return out


def learner_close_gap(st, req, date, sess=None, sid=None):
    """Close an open gap because the learner asked: it moves to `resolved` marked
    `closed_by: learner`, and no retest follows (the topic keeps the due date its score gave
    it). `req` names the gap by id or by topic. With `sess`, the closure is listed in that
    session entry (the caller counts it in the aggregates). Returns the change for the log."""
    if isinstance(req, str):
        req = {"gap": req}
    ref = (req or {}).get("gap") or (req or {}).get("id") or (req or {}).get("topic")
    g = next((x for x in st["gaps"] if ref and ref in (x.get("id"), x.get("topic"))), None)
    if not g:
        die(
            "no open gap %s to close (open: %s)"
            % (
                ref,
                ", ".join("%s %s" % (x.get("id"), x.get("topic")) for x in st["gaps"]) or "none",
            )
        )
    st["gaps"].remove(g)
    note = clip(req.get("note"), 200)
    sid = (sess or {}).get("id") or sid
    st["resolved"].append(closed_gap(g, date, closed_by="learner", learner_note=note, session=sid))
    stop = bool(req.get("stop"))
    if stop:  # closed by the learner's stop on the topic, not by a request of its own
        st["resolved"][-1]["stop"] = True
    if sess is not None:
        sess.setdefault("learner_closed_gaps", []).append(
            dict({"id": g.get("id"), "topic": g.get("topic")}, **({"stop": True} if stop else {}))
        )
    ch = {
        "kind": "gap",
        "gap": g.get("id"),
        "topic": g.get("topic"),
        "text": clip(g.get("gap"), 200),
        "closed_by": "learner",
        "date": date,
        "note": note,
    }
    if stop:
        ch["stop"] = True
    return ch


def learner_changes_md(changes, heading):
    """The learner's own changes as they are written into the session document."""
    lines = []
    for c in changes:
        if c["kind"] == "score":
            line = (
                "- %s (%s): the examiner's score %s, the learner's score %s. Recorded and scheduled with "
                "the learner's score, at the learner's request."
                % (c["item"], c["topic"], c["examiner"], c["learner"])
            )
        elif c["kind"] == "stop":
            line = (
                '- %s (%s): stopped by the learner ("I know this, stop bringing it back"). The examiner\'s '
                "score %s, the learner's score %s; the topic's open gaps closed and the topic scheduled at "
                "the longest interval." % (c["item"], c["topic"], c["examiner"], c["learner"])
            )
            if c.get("position"):
                line += ' Position note on %s, in the learner\'s words: "%s"' % (
                    c["position"]["point"],
                    c["position"]["text"],
                )
        elif c.get("stop"):
            line = "- Gap %s (%s) closed with the learner's stop, not by a retest: %s" % (
                c["gap"],
                c["topic"],
                c.get("text") or "",
            )
        else:
            line = "- Gap %s (%s) closed by the learner, not by a retest: %s" % (
                c["gap"],
                c["topic"],
                c.get("text") or "",
            )
        lines.append(line + (" Learner's note: %s" % c["note"] if c.get("note") else ""))
    return "%s\n\n%s\n" % (heading, "\n".join(lines))


def amend_round(st, sid, scores, closes, date, today, stops=()):
    """After the close: the learner sets scores of round `sid` themselves (`scores`, entries of
    `learner_scores`), closes gaps (`closes`, entries of `learner_closed_gaps`) and stops topics
    (`stops`, entries of `learner_stops`), dated `date`. Each is an amended input of a round,
    applied again (apply_round_again), so a score set or a stop said now is scheduled exactly as
    the same said in the reflection. A gap closed, or a stop's schedule and gaps, is an amendment
    of the round that is the latest on its topic; where no round of this period is, the gap is
    closed (the topic stopped) outright and listed in round `sid`. Returns (changes, topics,
    warnings)."""
    sess = next((x for x in st["sessions"] if x.get("id") == sid), None)
    if not sess and (scores or stops):
        die(
            "round %s is %s: its scores can no longer be changed (a note can still be added with addendum)"
            % (
                sid,
                "from before the last progress review"
                if has_session(st, sid)
                else "not in the ledger",
            )
        )
    frozen = (sess.get("undo") or {}).get("frozen") if sess else None
    if frozen and scores:
        die(
            "round %s was recorded before the blueprint mapping of %s: its scores can no longer be changed "
            "(a note can still be added with addendum)" % (sid, frozen)
        )
    changes, topics, warnings, again = [], {}, [], {}
    if scores or stops:
        rnd = round_from_entry(st, sess)
        if not frozen:  # a round frozen by a mapping is not applied again: its stops apply outright
            again[sid] = rnd
        for req in scores:
            ch = learner_score(find_item(rnd["items"], req, sid), req, date)
            rnd["grade_changes"] = list(rnd.get("grade_changes") or []) + [ch.pop("grade_change")]
            changes.append(ch)
    said, outright_stops = [], []
    for req in stops:
        stop, gc, ch = learner_stop(rnd["items"], req, sid, date)
        rnd["grade_changes"] = list(rnd.get("grade_changes") or []) + [gc]
        owner = owner_of(st, stop["topic"])
        if owner is None:
            outright_stops.append(stop)
        else:
            o = again.get(owner["id"]) or again.setdefault(owner["id"], round_from_entry(st, owner))
            o["stops"] = [x for x in o.get("stops") or [] if x.get("topic") != stop["topic"]] + [
                stop
            ]
        said.append((req, ch))
    outright = []
    for req in closes:
        req = {"gap": req} if isinstance(req, str) else dict(req or {})
        ref = req.get("gap") or req.get("id") or req.get("topic")
        g = next((x for x in st["gaps"] if ref and ref in (x.get("id"), x.get("topic"))), None)
        if not g:
            die(
                "no open gap %s to close (open: %s)"
                % (
                    ref,
                    ", ".join("%s %s" % (x.get("id"), x.get("topic")) for x in st["gaps"])
                    or "none",
                )
            )
        owner = owner_of(st, g["topic"])
        if owner is None:
            outright.append(req)
            continue
        rnd = again.get(owner["id"]) or again.setdefault(owner["id"], round_from_entry(st, owner))
        rnd["learner_closed_gaps"] = list(rnd.get("learner_closed_gaps") or []) + [
            dict(req, gap=g["id"], date=date)
        ]
    gap_changes = []
    for oid in [s["id"] for s in st["sessions"] if s["id"] in again]:
        entry, summary, _, _, closed = apply_round_again(
            st, next(s for s in st["sessions"] if s["id"] == oid), again[oid], today
        )
        gap_changes += closed
        for ch in closed:
            topics.setdefault(ch["topic"], {})["gap_closed_by_learner"] = True
        if oid != sid:
            continue
        for req in scores:
            tid = req["topic"]
            if tid in entry["undo"]["topics"]:
                topics.setdefault(tid, {}).update(
                    {
                        k: summary[tid][k]
                        for k in ("mastery", "step", "due", "interval_days", "calibration")
                    }
                )
            else:
                warnings.append(
                    "%s has been tested again since %s: the score is recorded, its schedule is "
                    "left as the later round set it" % (tid, sid)
                )
    sess = next((x for x in st["sessions"] if x.get("id") == sid), None)
    if (outright or outright_stops) and sess is not None:
        agg_add_session(st["agg"], sess, -1)  # counted again below, with what it now lists
    for req in outright:
        ch = learner_close_gap(st, req, date, sess, sid)
        if sess is None:
            agg_overrides(st["agg"])["gaps"] += (
                1  # a round of an earlier period: counted all the same
            )
        topics.setdefault(ch["topic"], {})["gap_closed_by_learner"] = True
        gap_changes.append(ch)
    intervals = list(spacing_policy(st).intervals_days)
    for (
        stop
    ) in outright_stops:  # no round of this period is the latest on the topic: stopped as it stands
        t = ensure_topic(st, stop["topic"])
        t.update(
            {
                "step": len(intervals) - 1,
                "stopped": date,
                "due": iso(parse_date(date) + dt.timedelta(days=intervals[-1])),
            }
        )
        for g in [g for g in st["gaps"] if g.get("topic") == stop["topic"]]:
            gap_changes.append(
                learner_close_gap(st, {"gap": g["id"], "stop": True}, date, sess, sid)
            )
        sess.setdefault("stops", []).append(dict(stop, outright=True))
    if (outright or outright_stops) and sess is not None:
        agg_add_session(st["agg"], sess)
    for _req, ch in said:
        t = st["topics"].get(ch["topic"]) or {}
        topics.setdefault(ch["topic"], {}).update(
            {"stopped": True, "step": t.get("step"), "due": t.get("due")}
        )
    changes += stop_changes(st, said, sid, date, "override") + gap_changes
    lapse_positions(st, today)
    return changes, topics, warnings


def cmd_override(args):
    """After the close: the learner sets a score of a closed round themselves (--scores), closes
    a gap by request (--close-gaps) or stops a topic, "I know this, stop bringing it back"
    (--stops, with an optional position note). The ledger, the session document (its
    `learner_changes` and a line in the addendum) and the page file go into the publish set.
    Before the close they belong in the reflection JSON (`learner_scores`,
    `learner_closed_gaps`, `learner_stops`), which `close` handles the same way."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    scores = (load_json_arg(args.scores) if args.scores else None) or []
    closes = (load_json_arg(args.close_gaps) if args.close_gaps else None) or []
    stops = (load_json_arg(args.stops) if args.stops else None) or []
    scores, closes, stops = (
        [x] if isinstance(x, (dict, str)) else list(x) for x in (scores, closes, stops)
    )
    if not scores and not closes and not stops:
        die(
            'override needs --scores \'[{"topic": …, "score": N}]\', --close-gaps \'[{"gap": "G0007"}]\' '
            "or --stops '[{\"topic\": …}]'"
        )
    if st.get("unreflected"):
        die(
            "round %s is not closed yet: put `learner_scores`, `learner_closed_gaps` and `learner_stops` in its "
            'reflection JSON and run close (`{"skipped": true}` with them when there is no reflection)'
            % st["unreflected"]
        )
    sid = job_session(work, info, st, args.session)
    if (scores or stops) and not any(x.get("id") == sid for x in st["sessions"]):
        die(
            "round %s is %s: its scores can no longer be changed (a note can still be added with addendum)"
            % (
                sid,
                "from before the last progress review"
                if has_session(st, sid)
                else "not in the ledger",
            )
        )
    doc_path = store_file(work, info, session_path(sid))
    if not doc_path:
        die(
            "the session file of %s was not found: read %s from the store into the store copy "
            "(%s) first" % (sid, session_path(sid), info.get("store"))
        )
    doc = load_json(doc_path)
    changes, topics, warnings = amend_round(st, sid, scores, closes, iso(today), today, stops)
    sess = next((x for x in st["sessions"] if x.get("id") == sid), None)
    if scores or stops:
        doc["score"] = sess["score"]
    doc["learner_changes"] = list(doc.get("learner_changes") or []) + changes
    doc["addendum"] = (
        (doc.get("addendum") or "").rstrip()
        + "\n\n"
        + learner_changes_md(changes, "## Set by the learner · %s" % iso(today))
    ).strip() + "\n"

    def report():
        out = {
            "ok": True,
            "gen": st["gen"],
            "session": sid,
            "learner_changes": changes,
            "topics": topics,
            "open_gaps": len(st["gaps"]),
            "warnings": warnings,
        }
        if scores or stops:
            out["score"] = sess["score"]
        return out

    # never content-neutral: a learner-set score moves the topic's step and due date, a closed gap
    # takes its retest out of the plan, so a round prepared before this was planned on other facts
    commit(work, info, report, st, today, ROUND, log=True, session=doc, indent=1)
