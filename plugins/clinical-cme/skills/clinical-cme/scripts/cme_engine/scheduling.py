# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Scheduling: when a topic returns; sub-topics (issue #81); the review's status; nearness in
the blueprint (issue #198)."""

import datetime as dt

from .blueprint import bp_live_topics, bp_subtopics, bp_topics, subtopics_of
from .constants import (
    EVIDENCE_DEPTHS,
    FACT_KNOWLEDGE_TYPES,
    MIN_SESSIONS_FOR_REVIEW,
    REVIEW_GRACE_DAYS,
)
from .spacing import spacing_defaults, spacing_policy
from .usage import effective_config
from .utilities import domain_of, id_num, iso, parse_date, round_half

# ---------------------------------------------------------------- scheduling


def schedule_topic(
    prev_step,
    mastery,
    comfort,
    misconception,
    self_gap,
    intervals,
    today,
    policy=None,
    fact_miss=None,
):
    """(step, due date, calibration, interval) of a topic answered on `today`. `intervals` is the
    ladder; `policy` (the ledger's spacing policy, spacing.py; None: the base, spacing_defaults) gives the
    other numbers. `fact_miss` (fact_miss_kind; heeded only with the policy's
    fact_misses_to_cards, issue #196): "decision_right", the topic keeps its rung and returns
    after that rung's interval; "decision_wrong", it keeps its rung but returns after the
    interval of the rung below: sooner, without the few-day repeat a reset brings. A
    misconception schedules as before."""
    policy = policy or spacing_defaults()
    n = len(intervals)
    k = max(0, min(int(prev_step or 0), n - 1))
    calibration = "not_rated" if comfort is None else "aligned"
    if misconception:
        k_new, interval, calibration = 0, intervals[0], "confident_error"
    else:
        fact = fact_miss if policy.fact_misses_to_cards else None
        if fact:  # the fact goes to cards: no advance, no reset
            k_new = k
        elif mastery >= 4:
            k_new = min(k + 1, n - 1)
        elif mastery <= 2:
            k_new = 0
        else:
            k_new = k
        interval = intervals[max(k_new - 1, 0) if fact == "decision_wrong" else k_new]
        if comfort is not None:
            delta = comfort - mastery
            if delta >= 2:
                calibration = "overconfident"
                k_new = min(k_new, k)
                interval = min(intervals[k_new], policy.overconfident_return_days)
            elif delta <= -2 and mastery >= 4:
                calibration = "underconfident"
                interval = max(intervals[0], int(round(interval * 0.5)))
    if self_gap:
        interval = min(interval, policy.self_gap_return_days)
    # Whatever the answer, the topic rests a few days: a re-test the next day is answered from the
    # feedback just read, so it neither measures nor builds what the learner will keep.
    interval = max(policy.min_return_days, int(interval))
    return k_new, today + dt.timedelta(days=interval), calibration, interval


def decision_right(item):
    """Was the item's main decision right? An MCQ: its `correct`. A focused question or the case:
    the examiner's score is 3 or more, which the grading tables give only to the right decision
    (feedback_live.md §2 B2: 2 and below is a wrong decision, or a right one with an important
    unsafe element). The examiner's score where the learner set their own (`graded`)."""
    if item.get("type") == "mcq":
        return item.get("correct") is True
    m = item.get("graded") if item.get("set_by") == "learner" else item.get("mastery")
    if m is None:
        m = item.get("mastery")
    try:
        return float(m) >= 3
    except (TypeError, ValueError):
        return False


def _is_fact_miss(error):
    return error.get("category") == "knowledge" and error.get("knowledge_type") in (
        FACT_KNOWLEDGE_TYPES
    )


def fact_miss_kind(items):
    """Whether the misses on a topic's items are fact misses only (issue #196): None when they are
    not (or when there is no miss); otherwise "decision_right" when every item's main decision
    was right (decision_right), "decision_wrong" when one was not. Every error record of every
    item must be a fact miss (`category` knowledge, `knowledge_type` missing, numeric or
    outdated), at least one must be there, and an item without an error record must have been
    answered well: a miss nobody coded is not known to be a fact."""
    errors, right = [], True
    for it in items:
        own = list(((it.get("coding") or {}).get("errors")) or [])
        if not own and not item_answered_well(it):
            return None
        errors += own
        right = right and decision_right(it)
    if not errors or not all(isinstance(e, dict) and _is_fact_miss(e) for e in errors):
        return None
    return "decision_right" if right else "decision_wrong"


def carded_fact_topics(items, policy):
    """The topics of a round's `items` whose misses go to cards and open no gap (issue #228): with
    the policy's fact_misses_to_cards, those whose items' misses are fact misses only
    (fact_miss_kind, the main decision right or wrong: a wrong one returns sooner by #196), with no
    basis question among them (a basis miss opens its gap by rule 14) and no confident error (a
    misconception opens its gap). Empty with the switch off."""
    if not policy.fact_misses_to_cards:
        return set()
    by_topic = {}
    for it in items or []:
        if isinstance(it, dict) and it.get("topic"):
            by_topic.setdefault(it["topic"], []).append(it)
    return {
        tid
        for tid, its in by_topic.items()
        if not any(i.get("basis") is True for i in its)
        and fact_miss_kind(its) is not None
        and not any(_confident_error(i) for i in its)
    }


def _confident_error(item):
    try:
        return adjusted_item_mastery(item)[1]
    except (TypeError, ValueError):
        return False


def adjusted_item_mastery(item):
    m = float(item.get("mastery", 0))
    conf = (item.get("confidence") or "").lower() or None
    correct = item.get("correct")
    misconception = False
    if item.get("set_by") == "learner":
        # the learner's own score is taken as given: no confidence rule is laid over it
        return m, False
    if item.get("type") == "mcq":
        if correct is True and conf == "guess":
            m = min(m, 3.0)
        if correct is False and conf == "sure":
            misconception = True
    elif m <= 2 and conf == "sure":
        misconception = True
    return m, misconception


def item_outcome(it):
    if it.get("type") == "mcq":
        return None if it.get("correct") is None else (1.0 if it.get("correct") else 0.0)
    # calibration compares the confidence with what the examiner graded, also where the learner
    # set the recorded score
    m = (
        it.get("graded")
        if it.get("set_by") == "learner" and it.get("graded") is not None
        else it.get("mastery")
    )
    return None if m is None else max(0.0, min(1.0, float(m) / 5.0))


def gap_ref(g):
    """How an item names the gap it retests: the gap's id; its topic for a gap not yet numbered."""
    return g.get("id") or g.get("topic")


def number_gaps(state):
    """Give every open gap an id (G0001, …). Ledgers written before gaps had ids get them here."""
    n = max([id_num(g.get("id")) for g in state["gaps"] + state["resolved"] if g.get("id")] + [0])
    for g in state["gaps"]:
        if not g.get("id"):
            n += 1
            g["id"] = "G%04d" % n
    return n


def gap_awaits_retest(g):
    """True until an item has tested this gap since it was last written."""
    retested, written = parse_date(g.get("last_retested")), parse_date(g.get("date"))
    return retested is None or written is None or retested < written


def answered_well(mastery, calibration):
    """The bar a retest must clear to close a gap; below it the topic counts as missed."""
    return (
        mastery is not None
        and mastery >= 4
        and calibration not in ("overconfident", "confident_error")
    )


def item_answered_well(it):
    """One recorded item cleared the bar: scored 4 or more as the schedule counts it (a guessed
    MCQ does not), with no misconception."""
    if it.get("mastery") is None:
        return False
    m, misconception = adjusted_item_mastery(it)
    return m >= 4 and not misconception


def answered_in_a_row(st, tid, aspect=None, subtopic=None):
    """How many times in a row, counting back from the last round, the items on topic `tid`
    were answered well; with `aspect`, only its focused questions on that aspect; with
    `subtopic`, only the items recorded on that sub-topic (issue #81)."""
    n = 0
    for s in reversed(st["previous"] + st["sessions"]):
        for it in reversed(s.get("items") or []):
            if (
                it.get("topic") != tid
                or (aspect and it.get("aspect") != aspect)
                or (subtopic and it.get("subtopic") != subtopic)
            ):
                continue
            if not item_answered_well(it):
                return n
            n += 1
    return n


def depth_level(in_a_row):
    return max(i for i, (_, need) in enumerate(EVIDENCE_DEPTHS, 1) if in_a_row >= need)


def gap_on(g, tid, subtopic=None):
    """Is open gap `g` one on topic `tid` that bears on `subtopic`? A gap recorded without a
    sub-topic bears on the whole topic; one with a sub-topic only on that sub-topic."""
    return g.get("topic") == tid and (
        not subtopic or not g.get("subtopic") or g["subtopic"] == subtopic
    )


def evidence_depth(st, tid, aspect=None, retests=False, subtopic=None):
    """The evidence depth an item on topic `tid` earns if it is answered well in the round to
    come: {"level": 1–4, "name", "in_a_row"}. None with the ladder turned off. Counted on the
    item's sub-topic where it has one (issue #81), else on the topic. A focused question goes at
    most one depth beyond what its own aspect has earned; an item on an open gap (`retests`, or
    a gap open on the topic that bears on its sub-topic) stays at the first depth."""
    if not effective_config(st["config"])["evidence_ladder"]:
        return None
    run = answered_in_a_row(st, tid, subtopic=subtopic) if tid else 0
    level = depth_level(run)
    if aspect and level > 1:
        level = min(level, depth_level(answered_in_a_row(st, tid, aspect, subtopic)) + 1)
    if retests or any(gap_on(g, tid, subtopic) for g in st["gaps"]):
        level = 1
    return {"level": level, "name": EVIDENCE_DEPTHS[level - 1][0], "in_a_row": run}


# ---------------------------------------------------------------- sub-topics (issue #81)
#
# The disease (the blueprint topic) returns on schedule; the sub-topic rotates and is recorded.
# Nothing is stored per sub-topic: what it has had (rounds, the last date, the last score) is
# counted from the recorded items that name it, as the evidence depth is.


def subtopic_status(st, tid):
    """What each sub-topic of topic `tid` has had, from the recorded items: {sub-topic id:
    {"rounds", "last", "mastery", "session"}}, `mastery` the mean score (as the schedule counts
    it) of its items in the last round that had it. A sub-topic never tested is absent."""
    out = {}
    for s in st["previous"] + st["sessions"]:
        here = {}
        for it in s.get("items") or []:
            if it.get("topic") == tid and it.get("subtopic") and it.get("mastery") is not None:
                here.setdefault(it["subtopic"], []).append(adjusted_item_mastery(it)[0])
        for sid, ms in here.items():
            prev = out.get(sid) or {"rounds": 0}
            out[sid] = {
                "rounds": prev["rounds"] + 1,
                "last": s.get("date"),
                "session": s.get("id"),
                "mastery": round_half(sum(ms) / len(ms)),
            }
    return out


def last_round_subtopics(st, tid):
    """The sub-topics of the last recorded round that had an item on topic `tid`."""
    for s in reversed(st["previous"] + st["sessions"]):
        items = [it for it in s.get("items") or [] if it.get("topic") == tid]
        if items:
            return {it.get("subtopic") for it in items if it.get("subtopic")}
    return set()


def choose_subtopic(st, tid, gap=None, today=None):
    """The sub-topic an item on topic `tid` is written to: (id, why) or (None, None) for a topic
    without sub-topics. A gap's own sub-topic first (`gap`: the open gap the item retests: the
    exact point comes back); else one not yet tested, in blueprint order; else the weakest
    (lowest last score, then tested longest ago). Never the sub-topic of the last round on the
    topic while it has another. With nearness on (issue #198) and `today` given, a tested
    sub-topic held back by recent tests (its own at `nearness_subtopic`, its siblings' at
    `nearness_disease`) comes after one that is not: the least held back first, then the
    weakest."""
    subs = subtopics_of(st, tid)
    if not subs:
        return None, None
    if gap and gap.get("subtopic") in subs:
        return gap["subtopic"], "gap"
    status = subtopic_status(st, tid)
    last = last_round_subtopics(st, tid)
    pool = [x for x in subs if x not in last] or subs
    untested = [x for x in pool if x not in status]
    if untested:
        return untested[0], "untested"
    policy = spacing_policy(st)
    held = {}
    if today is not None and nearness_on(policy):
        paths = blueprint_paths(st)
        tested = {sid: parse_date(v.get("last")) for sid, v in status.items()}
        held = {x: round(nearness_pull(x, tested, today, policy, paths), 6) for x in pool}
    return min(
        pool,
        key=lambda x: (
            held.get(x, 0.0),
            status[x]["mastery"],
            status[x]["last"] or "",
            subs.index(x),
        ),
    ), "weakest"


def subtopic_label(st, sid):
    return (bp_subtopics(st).get(sid) or {}).get("label")


def sibling_of(st, tid, subtopic):
    """The sibling sub-topic answered last time (issue #81): the latest recorded item on topic
    `tid` on another sub-topic than `subtopic`, as {"subtopic", "label", "date", "session",
    "mastery"}; None when there is none."""
    if not tid or not subtopic:
        return None
    for s in reversed(st["previous"] + st["sessions"]):
        for it in reversed(s.get("items") or []):
            if it.get("topic") == tid and it.get("subtopic") and it["subtopic"] != subtopic:
                return {
                    "subtopic": it["subtopic"],
                    "label": subtopic_label(st, it["subtopic"]),
                    "date": s.get("date"),
                    "session": s.get("id"),
                    "mastery": it.get("mastery"),
                }
    return None


def subtopic_problems(st, items):
    """The items of a round whose `subtopic` is not a sub-topic of their topic in the ledger's
    blueprint: one line each, naming the item, never its content."""
    subs = bp_subtopics(st)
    out = []
    for n, it in enumerate(items or [], 1):
        sid = it.get("subtopic") if isinstance(it, dict) else None
        if not sid:
            continue
        where = "key %s" % it["key"] if it.get("key") else "item %d" % n
        if sid not in subs:
            out.append("%s: subtopic %s is not in the blueprint" % (where, sid))
        elif subs[sid]["topic"] != it.get("topic"):
            out.append(
                "%s: subtopic %s belongs to topic %s, not %s"
                % (where, sid, subs[sid]["topic"], it.get("topic"))
            )
    return out


def block_rounds_on(st, tid, block):
    """How many earlier rounds of the block `block` (its `theme`, and `round`: the number of the
    round being planned or applied) were on topic `tid`, counting back through the rounds
    recorded with that block (each session keeps its `block`)."""
    if not block or not block.get("theme"):
        return 0
    want, n = int(block.get("round") or 0) - 1, 0
    for s in reversed(st["previous"] + st["sessions"]):
        b = s.get("block") or {}
        if want < 1 or b.get("theme") != block["theme"] or int(b.get("round") or 0) != want:
            break
        n += tid in (s.get("topics") or [])
        want -= 1
    return n


def drilldown_over(state, tid, theme, block=None, policy=None):
    """True when a miss on topic `tid` in the round being applied should not bring it straight
    back. In the block's theme a topic may be drilled twice in the block (issue #79): over when
    an earlier round of the block (`block`: theme and this round's number) was on it, or the
    round before was. Outside the theme a miss gets one targeted retest: over when the topic
    already had an open gap or was missed the last time it was tested."""
    t = state["topics"].get(tid) or {}
    if theme and t.get("domain") == theme:
        return (
            tid in ((state["previous"] + state["sessions"] or [{}])[-1].get("topics") or [])
        ) or block_rounds_on(state, tid, block) + 1 >= (
            policy or spacing_policy(state)
        ).drilldown_block_rounds
    prev = (t.get("history") or [None])[-1]
    return any(g.get("topic") == tid for g in state["gaps"]) or bool(
        prev and not answered_well(prev[1], prev[3])
    )


def topics_due(st, today):
    """The topic records whose date has come. A topic retired from the blueprint is left out: it is
    never planned, so its date would stay past for good."""
    retired = set(bp_topics(st)) - set(bp_live_topics(st))
    return [
        t
        for tid, t in st["topics"].items()
        if tid not in retired and parse_date(t.get("due")) and parse_date(t["due"]) <= today
    ]


def ensure_topic(state, tid, domain=None, label=None):
    t = state["topics"].get(tid)
    if not t:
        bpt = bp_topics(state).get(tid) or {}
        t = {
            "domain": (bpt.get("domain") or domain or domain_of(tid)).upper(),
            "label": label or bpt.get("label") or tid,
            "last": None,
            "attempts": 0,
            "mastery": None,
            "step": 0,
            "due": None,
            "comfort": None,
            "calibration": None,
            "history": [],
        }
        state["topics"][tid] = t
    else:
        if label and not t.get("label"):
            t["label"] = label
        t.setdefault("history", [])
    return t


# ---------------------------------------------------------------- status


def review_status(state, today):
    rv = state["review"]
    due = parse_date(rv["next_due"])
    n = len(state["sessions"])
    if due is None:
        return False, None
    if today >= due and n >= MIN_SESSIONS_FOR_REVIEW:
        return True, iso(due)
    if today >= due + dt.timedelta(days=REVIEW_GRACE_DAYS):
        return True, iso(due)
    return False, iso(due)


# ---------------------------------------------------------------- nearness in the blueprint (issue #198)


def blueprint_paths(st):
    """Where each id of the blueprint sits in its tree: {id: (domain, topic, sub-topic)}, with
    None below the id's own level (a domain is (domain, None, None), a topic (domain, topic,
    None)). The topic is the blueprint's disease (CARD-03), the sub-topic one point of it
    (CARD-03c)."""
    out = {d: (d, None, None) for d in st.get("blueprint") or {}}
    for tid, info in bp_topics(st).items():
        out[tid] = (info["domain"], tid, None)
    for sid, info in bp_subtopics(st).items():
        out[sid] = (info["domain"], info["topic"], sid)
    return out


def nearness(a, b, policy, paths=None):
    """How near blueprint ids `a` and `b` are (0 to 1), by the policy's weights: the same
    sub-topic `nearness_subtopic`, the same disease (topic) `nearness_disease`, the same domain
    `nearness_domain`, else 0. `paths`: blueprint_paths of the ledger; an id it does not hold is
    read as a topic of the domain its id prefix names."""
    paths = paths or {}
    da, ta, sa = paths.get(a) or (domain_of(a), a, None)
    db, tb, sb = paths.get(b) or (domain_of(b), b, None)
    if sa is not None and sa == sb:
        return policy.nearness_subtopic
    if ta is not None and ta == tb:
        return policy.nearness_disease
    if da == db:
        return policy.nearness_domain
    return 0.0


def nearness_on(policy):
    """Whether nearness acts at all: some weight above zero."""
    return policy.nearness_subtopic > 0 or policy.nearness_disease > 0 or policy.nearness_domain > 0


def nearness_pull(tid, tested, today, policy, paths=None):
    """How strongly recent tests hold id `tid` back (0 to 1): the most, over the ids in `tested`
    ({id: date last tested}), of their nearness to `tid` times how recent the test is (1 the same
    day, fading evenly to 0 after `nearness_window_days`). The id's own test counts at its own
    level: a topic's (a disease's) at `nearness_disease`, since its next item is on another of its
    sub-topics (AF treatment tested lately holds AF back), a sub-topic's at `nearness_subtopic`."""
    window = max(1, policy.nearness_window_days)
    pull = 0.0
    for other, last in tested.items():
        if last is None:
            continue
        recency = 1.0 - max(0, (today - last).days) / float(window)
        if recency <= 0:
            continue
        pull = max(pull, nearness(tid, other, policy, paths) * recency)
    return pull


def nearness_delay(pull, policy):
    """The days a due date is pushed back for a pull (nearness_pull): up to
    `nearness_delay_days`, in proportion."""
    return int(round(policy.nearness_delay_days * pull))
