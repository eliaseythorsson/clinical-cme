# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Hidden retests (issue #755, ADR 0041): whether the teaching sticks."""

import math
import random

from .blueprint import bp_subtopics, bp_topics
from .constants import (
    HIDDEN_RETEST_CHANCE,
    HIDDEN_RETEST_DAYS,
    HIDDEN_RETEST_MIN,
    HIDDEN_RETEST_SHARE,
)
from .scheduling import decision_right
from .utilities import parse_date

# ---------------------------------------------------------------- hidden retests (issue #755)
#
# About one focused question or case in eight asks a decision point tested before again, in a new
# case; the two scores together say whether the teaching sticks. Not a gap's retest (`retests`):
# these are drawn at random, whatever the first score, and close nothing.
#
# Nobody in the round is told. The plan gives the author the point to write on (`decision_point`)
# and not why; `answer` takes it out of the plan before the examiner may open that part's files
# (put_away); no command prints it before `stats`, and that gives totals only. An examiner who
# writes the items itself has read it: the point's `how` says never to tell. `save` carries the
# mark to the item in the ledger, as `pair`: the
# earlier item (`of`: session and place, "S0012.2"), its date, score and whether its main decision
# was right. The page file and the session document never hold it. The totals are kept with the
# all-time aggregates (`agg.pairs`), since a review drops the period before last.

HIDDEN_RETEST_TYPES = ("focused", "case")


def examiner_score(item):
    """The examiner's score of a recorded item, also where the learner set their own; or None."""
    own = item.get("set_by") == "learner" and item.get("graded") is not None
    m = item.get("graded") if own else item.get("mastery")
    return float(m) if isinstance(m, (int, float)) and not isinstance(m, bool) else None


def _what_was_asked(session, item):
    """What ties a recorded item to its decision point, in the author's words from its key
    header; None when the record no longer says (a question compacted before #755)."""
    if item.get("type") == "focused":
        if item.get("stem") and item.get("aspect"):
            return {"stem": item["stem"], "aspect": item["aspect"]}
        return None
    case = session.get("case") or {}
    if not case.get("diagnosis"):
        return None
    return {k: case[k] for k in ("presentation", "diagnosis", "twist") if case.get(k)}


def _drilled(session, item):
    """Whether the item may have carried the round's drill (the case, else a focused question):
    made harder on purpose, so its score does not compare."""
    has_case = any(i.get("type") == "case" for i in session.get("items") or [])
    return bool(session.get("drill")) and (item.get("type") == "case" or not has_case)


def decision_points(st, today):
    """The decision points a hidden retest may ask again, oldest first: each focused question and
    case scored at least HIDDEN_RETEST_DAYS ago, whatever its score. Left out: an item that was
    itself a second test (hidden, or a gap's retest), one already asked again, a basis question
    or one that may have carried a drill (another task, another difficulty), one whose sub-topic
    or topic is gone from the blueprint, and, for now, one on a topic tested since then in the
    last HIDDEN_RETEST_DAYS, whatever its score."""
    topics, subs = bp_topics(st), bp_subtopics(st)
    rounds = [s for s in st["previous"] + st["sessions"] if parse_date(s.get("date"))]
    asked_again, lately = set(), set()
    for s in rounds:
        recent = (today - parse_date(s["date"])).days < HIDDEN_RETEST_DAYS
        for it in s.get("items") or []:
            asked_again.add((it.get("pair") or {}).get("of"))
            if recent:
                lately.add(it.get("topic"))
    out = []
    for s in rounds:
        if (today - parse_date(s["date"])).days < HIDDEN_RETEST_DAYS:
            continue
        for n, it in enumerate(s.get("items") or [], 1):
            ref, sub = "%s.%d" % (s.get("id"), n), it.get("subtopic")
            if (
                it.get("type") not in HIDDEN_RETEST_TYPES
                or examiner_score(it) is None
                or it.get("pair")
                or it.get("retests")
                or it.get("basis")
                or _drilled(s, it)
                or ref in asked_again
                or it.get("topic") in lately
                or it.get("topic") not in topics
                or (sub and (subs.get(sub) or {}).get("topic") != it["topic"])
            ):
                continue
            asked = _what_was_asked(s, it)
            if asked:
                point = {"of": ref, "slot": it["type"], "topic": it["topic"], "asked": asked}
                out.append(dict(point, **({"subtopic": sub} if sub else {})))
    return out


def chance_now(agg, kind):
    """The chance that the next item of `kind` is a hidden retest: what brings the share of all
    those recorded since the measure began (`agg.drawn`) to HIDDEN_RETEST_SHARE, within
    HIDDEN_RETEST_CHANCE. A round whose topics or theme had no point to ask, most often for the
    case, is so made up for later. Counts only, never scores."""
    items, hidden = (agg.get("drawn") or {}).get(kind) or (0, 0)
    low, high = (HIDDEN_RETEST_SHARE * x for x in HIDDEN_RETEST_CHANCE)
    return max(low, min(high, HIDDEN_RETEST_SHARE * (items + 1) - hidden))


class HiddenDraw:
    """The draw for one round: its own random generator, from the plan's `seed`, so a seed gives
    the same plan and the rest of the plan's draws are what they were without it."""

    def __init__(self, st, today, seed):
        self.rng = random.Random("%s hidden retests" % seed)
        self.points = decision_points(st, today)
        self.chance = {kind: chance_now(st["agg"], kind) for kind in HIDDEN_RETEST_TYPES}

    def point(self, slot, fits):
        """The point the item in `slot` asks again, or None: with chance_now, one of
        the points of that kind which `fits` the round, each as likely as the next."""
        if slot not in HIDDEN_RETEST_TYPES or self.rng.random() >= self.chance[slot]:
            return None
        pool = [p for p in self.points if p["slot"] == slot and fits(p)]
        return pool[self.rng.randrange(len(pool))] if pool else None


def point_for_author(p):
    """A drawn point as the plan gives it to the author: what to write, never what for."""
    return dict(
        {"of": p["of"], "asked": p["asked"]},
        **({"subtopic": p["subtopic"]} if p.get("subtopic") else {}),
        how="Write this item on the decision `asked` describes and on no other, in a new case: "
        "another patient, setting and presentation, the same decision to make; never the earlier "
        "item reworded. Neither the item, its key nor its kit says that this point was asked before: "
        "a reveal says of it what its `reason` says, as of any topic tested before. Whoever reads "
        "this never says it to the learner, in the round, its feedback or later.",
    )


def put_away(plan, kinds):
    """Take out of `plan` what would tell a hidden retest from the other items, for the items of
    `kinds`, once they are written and answered: the examiner may open the plan from then on. What
    only the writing needed goes from every one of them alike. Returns the marks, {place in the
    plan: decision_point with its item's kind and topic}, for the round's note (`points` in
    times.json); None when nothing changed."""
    marks, changed = {}, False
    for n, c in enumerate(plan.get("items") or []):
        if not isinstance(c, dict) or c.get("slot") not in kinds:
            continue
        for k in ("decision_point", "retest_gap", "aspect_note"):
            if k in c:
                changed, value = True, c.pop(k)
                if k == "decision_point":
                    marks[str(n)] = dict(value, slot=c.get("slot"), topic=c.get("topic"))
        if isinstance(c.get("subtopic"), dict):
            changed = bool(
                [c["subtopic"].pop(k) for k in ("why", "how") if k in c["subtopic"]]
            ) or (changed)
    return marks if changed else None


def brought_back(plan, times, session):
    """`plan` with the marks put_away took out, for `save`: a copy, never written. `times` is the
    round's times.json, which `start` begins anew, a fresh read of the store keeps and a round set
    aside takes along; a mark counts only for the round `session` it was made in and for the item
    of its own kind and topic."""
    marks = times.get("points") if times.get("session") == session else None
    if not plan or not marks:
        return plan
    items = []
    for n, c in enumerate(plan.get("items") or []):
        m = marks.get(str(n)) or {}
        own = m and (m.get("slot"), m.get("topic")) == (c.get("slot"), c.get("topic"))
        items.append(dict(c, decision_point=m) if own else c)
    return dict(plan, items=items)


def mark_pair(it, plan):
    """At `save`: the plan's mark on the item written for it, matched by kind and topic, and only
    if it asks what was planned (the sub-topic; a focused question's aspect)."""
    it.pop("pair", None)
    for c in (plan or {}).get("items") or []:
        p = c.get("decision_point") if isinstance(c, dict) else None
        if not p or (c.get("slot"), c.get("topic")) != (it.get("type"), it.get("topic")):
            continue
        aspect = (p.get("asked") or {}).get("aspect")
        if it.get("subtopic") == p.get("subtopic") and (not aspect or it.get("aspect") == aspect):
            it["pair"] = {"of": p.get("of")}


def fill_pairs(state, entry):
    """The earlier item's date, score and main decision, copied into each mark of session `entry`
    (the earlier round leaves the ledger in time); a mark whose earlier item is gone is dropped."""
    for it in entry["items"]:
        pair = it.get("pair")
        if not pair or "mastery" in pair:
            continue
        sid, _, n = str(pair.get("of")).rpartition(".")
        first = next((s for s in state["previous"] + state["sessions"] if s.get("id") == sid), {})
        items = first.get("items") or []
        src = items[int(n) - 1] if n.isdigit() and 0 < int(n) <= len(items) else {}
        score = examiner_score(src)
        if score is None:
            del it["pair"]
            continue
        pair.update(date=first.get("date"), mastery=score, right=decision_right(src))


PAIR_TOTALS = ("n", "first", "second", "change_squared", "first_right", "second_right")


def count_pair(agg, it, sign=1):
    """Count item `it` in the aggregates `agg`: among the items of its kind (`drawn`: how many,
    and how many of them hidden retests), and in the totals when it is a pair's second half.
    `sign=-1` takes it out again."""
    if it.get("type") in HIDDEN_RETEST_TYPES:
        drawn = agg.setdefault("drawn", {})
        items, hidden = drawn.get(it["type"]) or (0, 0)
        drawn[it["type"]] = [items + sign, hidden + sign * bool(it.get("pair"))]
        # both: a round from before the count, taken out to be applied again, can bring the items
        # alone to none on the way
        if not any(drawn[it["type"]]):
            del drawn[it["type"]]
        if not drawn:
            del agg["drawn"]
    pair, second = it.get("pair") or {}, examiner_score(it)
    if pair.get("mastery") is None or second is None:
        return
    first = float(pair["mastery"])
    totals = agg.setdefault("pairs", dict.fromkeys(PAIR_TOTALS, 0))
    one = (1, first, second, (second - first) ** 2, bool(pair.get("right")), decision_right(it))
    for k, v in zip(PAIR_TOTALS, one):
        totals[k] = round(totals[k] + sign * v, 6)
    if totals["n"] == 0:
        del agg["pairs"]  # taken out again: no trace of it


def hidden_retest_stats(agg):
    """What `stats` prints as `hidden_retests`, for the progress review: how many points were
    asked again and, from HIDDEN_RETEST_MIN of them, the mean score and the main decisions right
    each time, with the range the change may lie in (two standard errors each way).
    Totals only: never which items."""
    t = agg.get("pairs") or dict.fromkeys(PAIR_TOTALS, 0)
    n = t["n"]
    out = {"n": n, "minimum": HIDDEN_RETEST_MIN, "enough": n >= HIDDEN_RETEST_MIN}
    lead = "%d decision point%s asked again in a new case, at least %d days later" % (
        n,
        "" if n == 1 else "s",
        HIDDEN_RETEST_DAYS,
    )
    if not out["enough"]:
        out["line"] = "%s: too few to read (scores are shown from %d)." % (lead, HIDDEN_RETEST_MIN)
    else:
        change = (t["second"] - t["first"]) / n
        spread = max(0.0, t["change_squared"] - n * change**2) / (n - 1)
        margin = 2 * math.sqrt(spread / n)
        out.update(
            first_mean=round(t["first"] / n, 2),
            second_mean=round(t["second"] / n, 2),
            change=round(change, 2),
            change_range=[round(change - margin, 2), round(change + margin, 2)],
            first_right=t["first_right"],
            second_right=t["second_right"],
        )
        out["line"] = (
            "%s: mean score %.2f the first time, %.2f the second (change %+.2f, likely "
            "between %+.2f and %+.2f); main decision right %d times, then %d."
        ) % (
            lead,
            out["first_mean"],
            out["second_mean"],
            out["change"],
            out["change_range"][0],
            out["change_range"][1],
            t["first_right"],
            t["second_right"],
        )
    out["note"] = (
        "For the progress review only, as this total: never said in or around a round, and never "
        "which items they were. All time, both scores the examiner's. It judges the teaching, not "
        "the learner: other rounds, cards and practice between the two count too."
    )
    return out
