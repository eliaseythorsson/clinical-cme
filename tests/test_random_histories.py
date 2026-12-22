# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Random histories of a ledger, by fixed seeds: rounds (planned and not), reflections, learner-set
scores, stops, closed gaps, changes of theme and progress reviews. After every step the ledger is
whole, its all-time figures are those of every round played, a later round's topics are as it left
them, and any round of the period applied again changes nothing."""

import copy
import datetime as dt
import json
import random

import pytest

from conftest import BLUEPRINT, on_base
from examples import cme

with open(BLUEPRINT, encoding="utf-8") as fh:
    BP = json.load(fh)


def played(r, st, today):
    """A round on `st` as it may come: the plan's items, or any."""
    if r.random() < 0.7:
        slots = cme.plan_round(st, {"seed": r.randrange(9999)}, today)["items"]
    else:
        slots = [{"slot": r.choice(("mcq", "focused"))} for _ in range(r.randint(1, 5))]
    rnd = {"log_id": st["next_id"], "title": "t", "summary": "s", "tags": ["a"]}
    rnd.update(items=[], gaps=[], selection_reasons={})
    open_gaps = {g["topic"]: g["id"] for g in st["gaps"]}
    for p in slots:
        tid = p.get("topic") or r.choice(list(cme.bp_live_topics(st)))
        m = r.choice((0, 1, 2, 2.5, 3, 3.5, 4, 5))
        errors = [{"category": r.choice(cme.ERROR_CATEGORIES), "severity": "minor"}]
        it = {"type": p["slot"], "topic": tid, "mastery": m, "stem_summary": "x"}
        it["confidence"] = r.choice(("sure", "unsure", "guess"))
        it["coding"] = {"art": {"MGMT": 1}, "errors": errors if m < 4 else []}
        if p["slot"] == "mcq":
            it["correct"] = m >= 3
        elif p["slot"] == "focused":
            it["aspect"] = "management"
        else:
            rnd.update(case={"diagnosis": "d"}, case_format="unfolding")
        if p.get("decision_point"):
            it["pair"] = {"of": p["decision_point"]["of"]}
        elif tid in open_gaps and r.random() < 0.7:
            it["retests"] = open_gaps[tid]
        if m <= 2.5 and r.random() < 0.7:
            rnd["gaps"].append({"topic": tid, "gap": "g%d" % r.randrange(999), "source": "graded"})
        rnd["items"].append(it)
        rnd["selection_reasons"][tid] = p.get("reason_code") or "new"
    if r.random() < 0.3:  # on a topic the round does not test
        tid = r.choice(list(cme.bp_live_topics(st)))
        rnd["gaps"].append({"topic": tid, "gap": "transfer", "source": "transfer"})
    return rnd


def said(r, st, sess):
    """What the learner sets themselves of round `sess`: (scores, gaps to close, stops)."""
    asked = [(i["topic"], i["type"]) for i in sess["items"]]
    once = [{"topic": t, "type": k} for t, k in asked if asked.count((t, k)) == 1]
    scores = (
        [dict(r.choice(once), score=r.choice((0, 2.5, 5)))] if once and r.random() < 0.4 else []
    )
    stops = [r.choice(once)] if once and r.random() < 0.2 else []
    gap = r.choice(st["gaps"]) if st["gaps"] and r.random() < 0.3 else None
    return scores, [{"gap": gap[r.choice(("id", "topic"))]}] if gap else [], stops


def reflection(r, st, sess):
    if r.random() < 0.2:
        return {"skipped": True}
    scores, closes, stops = said(r, st, sess)
    out = {"topic_comfort": {t: r.randint(1, 5) for t in sess["topics"] if r.random() < 0.7}}
    if r.random() < 0.2:
        out["self_gaps"] = [{"topic": r.choice(sess["topics"]), "gap": "mine", "source": "self"}]
    return dict(out, learner_scores=scores, learner_closed_gaps=closes, learner_stops=stops)


def settled(st):
    """The ledger without the count of writes and the order its lists of gaps and stops are in,
    which a round applied again may change, and to the six decimals the sums are kept to."""
    st = json.loads(json.dumps(st), parse_float=lambda x: round(float(x), 3))
    for k in ("gen", "content_gen", "updated"):
        st.pop(k, None)
    st["gaps"].sort(key=lambda g: g["id"])
    st["resolved"].sort(key=lambda g: g["topic"])
    for s in st["sessions"]:
        for k in ("stops", "learner_closed_gaps"):
            s[k] = sorted(s.get(k) or [], key=json.dumps)
        if (s.get("reflection") or {}).get("skipped"):
            s["reflection"] = "skipped"
        for rec in s["undo"]["topics"].values():
            if rec.get("gap"):
                rec["gap"] = rec["gap"][1]
    return st


def whole(st, closed):
    """What holds of any ledger; `closed`: the full entries of the rounds of earlier periods."""
    assert cme.shape_problems(st) == []
    ids = [s["id"] for s in st["previous"] + st["sessions"]]
    assert ids == sorted(set(ids)) and st["next_id"] not in ids
    gaps = [g["topic"] for g in st["gaps"]]
    assert len(gaps) == len(set(gaps)) and set(gaps) <= set(st["topics"])
    numbers = [g["id"] for g in st["gaps"] + st["resolved"] if g.get("id")]
    assert len(numbers) == len(set(numbers))
    for t in st["topics"].values():
        rows = [h[0] for h in t["history"]]
        assert rows == sorted(rows) and t["last"] == (rows[-1] if rows else None)
        assert not rows or t["due"] >= t["last"]
    agg = cme.empty_agg()
    for s in closed + st["sessions"]:
        cme.agg_add_session(agg, s)
    kept = json.loads(json.dumps(st["agg"]), parse_float=lambda x: round(float(x), 3))
    count = json.loads(json.dumps(agg), parse_float=lambda x: round(float(x), 3))
    for a in (kept, count):  # a share taken out and counted again may end a last decimal away
        a["errors"] = {k: v for k, v in a["errors"].items() if v}
        for k in ("art", "art_focused", "calibration"):
            a[k] = {x: v for x, v in a[k].items() if any(v)}
    assert flat(kept) == pytest.approx(flat(count), abs=0.01)


def flat(v, at=""):
    if isinstance(v, dict):
        return {k2: x for k, w in v.items() for k2, x in flat(w, "%s/%s" % (at, k)).items()}
    if isinstance(v, list):
        return flat(dict(enumerate(v)), at)
    return {at: v or 0}


@pytest.mark.parametrize("seed", range(12))
def test_a_random_history_keeps_the_ledger_whole(seed):
    r = random.Random(seed)
    today = dt.date(2027, 11, 1) + dt.timedelta(days=r.randrange(120))  # over a leap day
    st = cme.new_state(today)
    st["blueprint"] = copy.deepcopy(BP)
    cme.make_current(st)
    if seed % 2:
        on_base(st)
    closed = []
    for _ in range(18):
        today += dt.timedelta(days=r.choice((0, 1, 2, 3, 7, 20, 40)))
        op = r.random()
        if op < 0.6 or not st["sessions"]:
            rnd = played(r, st, today)
            cme.record_round(st, copy.deepcopy(rnd), today)
            if r.random() < 0.3:  # `save` run again
                once = settled(st)
                cme.record_round(st, copy.deepcopy(rnd), today, again=st["sessions"][-1])
                assert settled(st) == once
            cme.reflect_round(st, reflection(r, st, st["sessions"][-1]), today)
        elif op < 0.88:
            sess = r.choice(st["sessions"])
            scores, closes, stops = said(r, st, sess)
            before = copy.deepcopy(st)
            named = {s["topic"] for s in stops} | {
                g["topic"] for g in st["gaps"] for c in closes if c["gap"] in (g["id"], g["topic"])
            }
            later, _ = cme.later_owned(st, st["sessions"].index(sess))
            cme.amend_round(st, sess["id"], scores, closes, cme.iso(today), today, stops)
            for tid in later - named:
                assert st["topics"].get(tid) == before["topics"].get(tid)
            open_now = {g["topic"]: g for g in st["gaps"]}
            assert not named & set(open_now)
            for g in before["gaps"]:
                if g["topic"] in later - named:
                    assert open_now[g["topic"]] == g
        elif op < 0.94:
            cme.change_theme(st, another=True)
        else:
            closed += copy.deepcopy(st["sessions"])
            st["previous"], st["sessions"] = [cme.to_previous(s) for s in st["sessions"]], []
        whole(st, closed)
        for sess in r.sample(st["sessions"], min(2, len(st["sessions"]))):
            again = copy.deepcopy(st)
            sess = next(s for s in again["sessions"] if s["id"] == sess["id"])
            cme.apply_round_again(again, sess, cme.round_from_entry(again, sess), today)
            assert flat(settled(again)) == pytest.approx(flat(settled(st)), abs=0.01)
