"""Issue #755 (ADR 0041): hidden retests. About one focused question or case in eight asks a decision
point tested at least three weeks earlier again, in a new case, drawn at random whatever its first
score. The author is told what to write, the examiner nothing; nothing the learner can see names it;
`stats` gives the progress review totals, and scores only from HIDDEN_RETEST_MIN of them."""

import copy
import datetime as dt
import json
import os
import re
import shutil
from collections import Counter

import pytest

import examples
import test_turn
from examples import cme
from test_turn import Turns

DAY = dt.date(2026, 11, 20)
OLD, NEW = "2026-10-01", "2026-11-10"
STEM = "ZQX-STEM: warfarin, INR 9, minor gum bleed"


def focused(topic, mastery=2, **more):
    return dict(
        {"type": "focused", "topic": topic, "mastery": mastery, "aspect": "management"},
        stem="%s on %s" % (STEM, topic),
        **more,
    )


def session(sid, date, items, **more):
    topics = [it["topic"] for it in items]
    return dict({"id": sid, "date": date, "items": items, "topics": topics}, **more)


def case_session(sid, date, topic, mastery=3, **more):
    case = {"topic": topic, "presentation": "p", "diagnosis": "ZQX-DIAGNOSIS", "twist": "ZQX-TWIST"}
    item = {"type": "case", "topic": topic, "mastery": mastery}
    return session(sid, date, [item], **dict({"case": case}, **more))


def ledger(*sessions, **config):
    """A new learner's ledger with these sessions, their topics known and not due for a long time."""
    st = examples.load_ledger("fresh")
    st["config"].update(dict({"mcqs": 0, "focused": 2, "case": True}, **config))
    st["sessions"] = list(sessions)
    for s in sessions:
        for it in s["items"]:
            t = cme.ensure_topic(st, it["topic"])
            t.update(last=s["date"], due="2027-06-01", mastery=it["mastery"], attempts=1)
            t["history"] = [[s["date"], it["mastery"], None, "not_rated"]]
    return st


def refs(st, today=DAY):
    return [p["of"] for p in cme.decision_points(st, today)]


def plan(st, seed, **opts):
    return cme.plan_round(st, dict(opts, seed=seed), DAY)


def hidden(p):
    return [c for c in p["items"] if c.get("decision_point")]


def always(monkeypatch):
    monkeypatch.setattr(cme, "HIDDEN_RETEST_SHARE", 1.0)


# ---------------------------------------------------------------- which points may be asked again


def test_a_point_is_old_enough_from_three_weeks_whatever_its_score():
    items = [focused("CARD-03", m) for m in (0, 2, 3.5, 5)]
    st = ledger(session("S0001", "2026-10-30", items))
    assert refs(st) == ["S0001.1", "S0001.2", "S0001.3", "S0001.4"]
    assert refs(st, DAY - dt.timedelta(days=1)) == []  # 20 days


def test_an_earlier_case_and_focused_question_count_an_mcq_does_not():
    mcq = {"type": "mcq", "topic": "GI-02", "mastery": 5, "correct": True, "stem": "x"}
    st = ledger(session("S0001", OLD, [mcq, focused("GI-02")]), case_session("S0002", OLD, "GI-01"))
    points = cme.decision_points(st, DAY)
    assert [(p["of"], p["slot"]) for p in points] == [("S0001.2", "focused"), ("S0002.1", "case")]
    assert points[0]["asked"] == {"stem": "%s on GI-02" % STEM, "aspect": "management"}
    assert points[1]["asked"]["twist"] == "ZQX-TWIST"
    # an MCQ beside a case is not the case, and a case whose diagnosis is not on record says nothing
    st["sessions"][1]["items"].insert(0, mcq)
    assert refs(st) == ["S0001.2", "S0002.2"]
    del st["sessions"][1]["case"]["diagnosis"]
    assert refs(st) == ["S0001.2"]


@pytest.mark.parametrize(
    "more",
    [
        {"retests": "G0001"},
        {"basis": True},
        {"pair": {"of": "S0000.1"}},
        {"stem": None},
        {"aspect": None},
        {"mastery": None},
        {"subtopic": "NO-SUCH-1a"},
        {"topic": "NO-SUCH-1"},
    ],
)
def test_what_does_not_compare_is_left_out(more):
    st = ledger(session("S0001", OLD, [focused("CARD-03")]))
    assert refs(st) == ["S0001.1"]
    st["sessions"][0]["items"][0].update(more)
    assert refs(st) == []


def test_a_drilled_item_is_left_out():
    drill = {"code": "bias:anchoring", "result": "avoided"}
    assert refs(ledger(case_session("S0001", OLD, "GI-01", drill=drill))) == []
    assert refs(ledger(session("S0001", OLD, [focused("GI-01")], drill=drill))) == []
    # the drill sat on the case: its focused question is as it was
    st = ledger(case_session("S0001", OLD, "GI-01", drill=drill))
    st["sessions"][0]["items"].append(focused("CARD-03"))
    assert refs(st) == ["S0001.2"]


def test_a_point_is_asked_again_once_and_not_while_its_topic_is_fresh():
    st = ledger(session("S0001", OLD, [focused("CARD-03"), focused("GI-02")]))
    again = session("S0002", NEW, [focused("CARD-03", pair={"of": "S0001.1"})])
    assert refs(dict(st, sessions=st["sessions"] + [again])) == ["S0001.2"]
    much_later = DAY + dt.timedelta(days=60)
    assert "S0001.1" not in refs(dict(st, sessions=st["sessions"] + [again]), much_later)
    # any item on the topic in the last three weeks holds its points out, whatever it was or scored
    later = DAY + dt.timedelta(days=11)
    for more in ({"retests": "G0001"}, {}, {"mastery": 5}):
        other = session("S0002", NEW, [focused("GI-02", **dict({"mastery": 2}, **more))])
        after = dict(st, sessions=st["sessions"] + [other])
        assert refs(after) == ["S0001.1"]
        assert "S0001.2" in refs(after, later)


def test_compacting_a_session_keeps_what_ties_an_item_to_its_point():
    items = [focused("CARD-03"), focused("GI-02", basis=True), focused("GI-01", retests="G0001")]
    st = ledger(session("S0001", OLD, items), case_session("S0002", OLD, "GI-01"))
    before = cme.decision_points(st, DAY)
    st["previous"] = [cme.to_previous(s) for s in st["sessions"]]
    st["sessions"] = []
    assert cme.decision_points(st, DAY) == before and len(before) == 2
    # an item already asked again stays so when both rounds are compacted
    again = session("S0003", NEW, [focused("CARD-03", pair={"of": "S0001.1"})])
    both = dict(st, previous=st["previous"] + [cme.to_previous(again)])
    assert refs(both) == ["S0002.1"]
    # the stem kept also tells the author, after a review, what was asked (`already_used`)
    st["topics"]["CARD-03"]["due"] = NEW
    used = plan(st, 3, no_case=True, focused=1, domain="CARD", no_new=True)["items"][0]
    assert used["topic"] == "CARD-03" and used["already_used"][0]["stem"].startswith(STEM)
    # one compacted by an engine before #755: the case still says what it was, the question not
    del st["previous"][0]["items"][0]["stem"]
    assert refs(st) == ["S0002.1"]


# ---------------------------------------------------------------- the draw


def test_one_item_in_eight_and_every_point_as_likely():
    topics = ("GI-01", "GI-02", "RENAL-02", "HEME-04")
    scores = dict(zip(topics, (1, 5, 3, 0)))
    st = ledger(session("S0001", OLD, [focused(t, scores[t]) for t in topics]))
    drawn = Counter()
    for s in range(3000):
        point = cme.HiddenDraw(st, DAY, s).point("focused", lambda p: True)
        drawn[point and point["topic"]] += 1
    share = 1 - drawn.pop(None) / 3000
    assert 0.11 <= share <= 0.14 and cme.HIDDEN_RETEST_SHARE == 1 / 8
    assert set(drawn) == set(topics)
    assert all(0.2 <= n / (share * 3000) <= 0.3 for n in drawn.values()), drawn
    draw = cme.HiddenDraw(st, DAY, 1)
    assert not any(draw.point("mcq", lambda p: True) for _ in range(100))


def test_a_question_asks_a_question_again_and_a_case_a_case(monkeypatch):
    always(monkeypatch)
    st = ledger(case_session("S0001", OLD, "GI-01"), session("S0002", OLD, [focused("GI-02")]))
    for s in range(10):
        draw = cme.HiddenDraw(st, DAY, s)
        assert draw.point("focused", lambda p: True)["of"] == "S0002.1"
        assert draw.point("case", lambda p: True)["of"] == "S0001.1"
        # an MCQ takes nothing from the draw: the items after it are drawn as without it
        before = draw.rng.getstate()
        assert draw.point("mcq", lambda p: True) is None and draw.rng.getstate() == before


def test_the_plan_draws_at_the_share_and_a_seed_gives_the_same_plan():
    st = ledger(session("S0001", OLD, [focused(t) for t in ("GI-01", "RENAL-02", "HEME-04")]))
    plans = [plan(st, s, no_case=True, focused=1) for s in range(600)]
    share = sum(1 for p in plans if hidden(p)) / 600.0
    assert 0.09 <= share <= 0.16
    s = next(i for i, p in enumerate(plans) if hidden(p))
    assert plan(st, s, no_case=True, focused=1) == plans[s]


def test_without_a_draw_the_plan_is_what_it_was(monkeypatch):
    st = ledger(session("S0001", OLD, [focused("GI-01"), focused("RENAL-02")]))
    s = next(s for s in range(50) if not hidden(plan(st, s)))
    with_draw = plan(st, s)
    monkeypatch.setattr(cme, "HIDDEN_RETEST_SHARE", 0)
    assert plan(st, s) == with_draw


def test_what_a_kind_is_owed_is_made_up_from_counts_alone():
    def chance(items, had, kind="case"):
        return cme.chance_now({"drawn": {kind: [items, had]}}, "case")

    assert cme.chance_now({}, "case") == chance(0, 0) == chance(50, 0, "focused") == 1 / 8
    assert chance(8, 1) == 1 / 8 and chance(2, 0) == 3 / 8
    assert chance(60, 0) == 1 / 2
    assert chance(8, 3) == 1 / 16


def test_the_count_is_kept_per_kind_and_taken_out_with_its_round():
    agg = {}
    items = [
        focused("GI-01"),
        focused("GI-02", pair={"of": "x"}),
        {"type": "case"},
        {"type": "mcq"},
    ]
    for it in items:
        cme.count_pair(agg, it)
    assert agg == {"drawn": {"focused": [2, 1], "case": [1, 0]}}
    for it in items:
        cme.count_pair(agg, it, -1)
    assert agg == {}


def test_a_round_from_before_the_count_applied_again_leaves_it_alone():
    """Its question was never counted: taken out and put back, it once took the hidden retest
    recorded since with it."""
    agg = {"drawn": {"focused": [1, 1]}}
    old = {"type": "focused", "mastery": 3}
    for sign in (-1, 1):
        cme.count_pair(agg, old, sign)
    assert agg == {"drawn": {"focused": [1, 1]}}
    empty = {}
    for sign in (-1, 1):
        cme.count_pair(empty, old, sign)
    assert empty == {}


def test_the_plan_goes_by_the_count(monkeypatch):
    st = ledger(session("S0001", OLD, [focused("GI-01")]))

    def share():
        return sum(1 for s in range(200) if hidden(plan(st, s, no_case=True, focused=1))) / 200.0

    st["agg"]["drawn"] = {"focused": [40, 0]}
    owed = share()
    st["agg"]["drawn"] = {"focused": [40, 20]}
    assert owed > 0.35 and share() < 0.12


def test_the_limits_on_a_topic_hold(monkeypatch):
    always(monkeypatch)
    st = ledger(session("S0001", OLD, [focused("GI-01")]))
    one = {"no_case": True, "focused": 1}
    assert hidden(plan(st, 1, **one))[0]["decision_point"]["of"] == "S0001.1"

    def none(change, **opts):
        s = copy.deepcopy(st)
        change(s)
        assert not hidden(plan(s, 1, **dict(one, **opts)))

    none(lambda s: s["topics"]["GI-01"].update(last="2026-11-19"))  # it rests
    two = [session("S0002", NEW, [focused("GI-01")]), session("S0003", NEW, [focused("GI-01")])]
    none(lambda s: s["sessions"].extend(two))  # in the last two rounds
    none(lambda s: s["topics"]["GI-01"].update(stopped=NEW))  # the learner's stop
    note = {"id": "P0001", "topic": "GI-01", "point": "x", "text": "y", "set": NEW}
    none(lambda s: s["positions"].append(note))
    none(lambda s: None, domain="CARD")
    (item,) = hidden(plan(st, 1, domain="GI", **one))  # a one-off round fills no share of a block
    assert "share" not in item


def test_a_case_stays_on_the_theme_and_off_the_last_rounds_case(monkeypatch):
    always(monkeypatch)
    st = ledger(case_session("S0001", OLD, "GI-01"), session("S0002", OLD, []), focused=0)
    theme = plan(st, 1)["block"]["theme"]
    on_theme = next(t for t, i in cme.bp_topics(st).items() if i["domain"] == theme)
    assert theme != "GI" and not hidden(plan(st, 1))
    st = ledger(case_session("S0001", OLD, on_theme), session("S0002", OLD, []), focused=0)
    st["block"] = {"theme": theme, "round": 1, "length": 12, "started": OLD}
    (item,) = hidden(plan(st, 1))
    assert (item["slot"], item["domain"], item["share"]) == ("case", theme, "theme")
    st["sessions"].pop()  # its case was the last round's
    assert not hidden(plan(st, 1))


def test_a_question_keeps_apart_from_the_rounds_other_items(monkeypatch):
    always(monkeypatch)
    st = ledger(session("S0001", OLD, [focused("GI-01"), focused("GI-01")]))
    assert len(hidden(plan(st, 1, no_case=True, focused=2))) == 1


# ---------------------------------------------------------------- the author's brief


def test_the_author_is_told_what_to_write_and_not_what_for(monkeypatch):
    always(monkeypatch)
    st = ledger(session("S0001", OLD, [focused("GI-01", aspect="prognosis")]))
    st["gaps"] = [{"id": "G0001", "topic": "GI-01", "gap": "another point", "date": OLD}]
    st["drills"] = [{"code": "bias:premature_closure", "rate": 1.0}]
    p = plan(st, 1, no_case=True, focused=1)
    (item,) = p["items"]
    assert item["decision_point"]["asked"]["stem"].startswith(STEM)
    assert item["aspect_hint"] == "prognosis" and item["reason_code"] == "repeat"
    # another point's gap, a drill or a basis question would make it another question
    assert "retest_gap" not in item and "drill" not in item
    assert "never says it to the learner" in item["decision_point"]["how"]
    assert not any(plan(st, s, no_case=True, focused=1)["basis_question"] for s in range(60))
    said = json.dumps(item).lower()
    for word in ("retest", "hidden", "measure", "benchmark"):
        assert word not in said, word
    # due by its schedule or not: the same words, and the words an ordinary item on it gets
    reason = item["reason"]
    assert reason == "tested before; last 2/5 on %s; open gap: another point" % OLD
    st["topics"]["GI-01"]["due"] = NEW
    (item,) = plan(st, 1, no_case=True, focused=1)["items"]
    assert (item["reason_code"], item["reason"]) == ("repeat", reason) and hidden({"items": [item]})
    monkeypatch.setattr(cme, "HIDDEN_RETEST_SHARE", 0)
    (item,) = plan(st, 1, no_case=True, focused=1, domain="GI")["items"]
    assert (item["reason_code"], item["reason"]) == ("repeat", reason)
    assert not hidden({"items": [item]})


def test_no_reason_stands_out_over_many_plans(monkeypatch):
    """The reason reaches the learner (feedback_guide.md section 2 A): over many plans of ledgers
    with topics due and not due, on the theme and off it, a hidden retest has the reason and the
    share an ordinary item on a topic tested before has there."""
    monkeypatch.setattr(cme, "HIDDEN_RETEST_SHARE", 0.4)
    topics = [t for t in sorted(cme.bp_topics(examples.load_ledger("fresh")))][::3]
    rounds = [session("S%04d" % n, OLD, [focused(t, n % 6)]) for n, t in enumerate(topics, 1)]
    st = ledger(*rounds, focused=3, case=False)
    for n, t in enumerate(topics):
        if n % 2:
            st["topics"][t]["due"] = NEW
    seen = {True: Counter(), False: Counter()}
    for s in range(300):
        st["block"] = {"theme": "CARD", "round": s % 6, "length": 6, "started": OLD}
        p = plan(st, s)
        for c in p["items"]:
            if c.get("topic") in st["topics"]:
                on = c["domain"] == p["block"]["theme"]
                seen[bool(c.get("decision_point"))][(on, c["share"], c["reason_code"])] += 1
    assert sum(seen[True].values()) > 60 and sum(seen[False].values()) > 60
    off = (False, "repeat", "repeat")
    assert set(seen[True]) <= set(seen[False]) and off in seen[True], seen
    assert {k[2] for k in seen[False]} == {"repeat"}


def test_the_points_own_sub_topic_is_planned(monkeypatch):
    always(monkeypatch)
    from test_two_level import fresh_two_level

    st = fresh_two_level()
    old = ledger(session("S0001", OLD, [focused("CARD-03", subtopic="CARD-03b")]))
    st.update({k: old[k] for k in ("sessions", "topics")})
    (item,) = plan(st, 1, no_case=True, mcqs=0, focused=1)["items"]
    assert item["subtopic"]["id"] == "CARD-03b" and "own decision_point" in item["subtopic"]["how"]


# ---------------------------------------------------------------- the mark, and the totals


def planned(of="S0001.1", aspect="management", **more):
    point = dict({"of": of, "asked": {"stem": STEM, "aspect": aspect}}, **more)
    return {"items": [{"slot": "focused", "topic": "GI-01", "decision_point": point}]}


def test_the_mark_goes_to_the_item_that_asks_what_was_planned():
    def marked(p, **more):
        it = focused("GI-01", pair={"of": "examiner's"}, **more)
        cme.mark_pair(it, p)
        return it.get("pair")

    assert marked(planned()) == {"of": "S0001.1"}
    assert marked(planned(aspect="testing")) is None
    assert marked(planned(subtopic="GI-01a")) is None
    assert marked({"items": [dict(planned()["items"][0], slot="case")]}) is None
    assert marked({"items": [dict(planned()["items"][0], topic="GI-02")]}) is None
    assert marked(None) is None


def graded(topic, mastery, of):
    it = focused(topic, mastery, confidence="unsure", pair={"of": of})
    it["stem_summary"] = it.pop("stem")
    return dict(it, coding={"errors": [], "art": {"MGMT": 1}})


def test_the_round_records_both_scores_and_can_be_taken_out_again():
    first = focused("GI-01", 4, set_by="learner", graded=2)
    st = ledger(session("S0001", OLD, [first]), session("S0002", OLD, []))
    st["next_id"] = "S0003"
    agg = copy.deepcopy(st["agg"])
    rnd = {"items": [graded("GI-01", 3.5, "S0001.1")], "title": "t", "summary": "s", "tags": ["x"]}
    out = cme.record_round(st, copy.deepcopy(rnd), DAY)
    assert "S0001" not in json.dumps(out)
    pair = st["sessions"][-1]["items"][0]["pair"]
    assert pair == {"of": "S0001.1", "date": OLD, "mastery": 2.0, "right": False}
    want = {"n": 1, "first": 2, "second": 3.5, "change_squared": 2.25}
    assert st["agg"]["pairs"] == dict(want, first_right=0, second_right=1)
    # the reflection applies the round again: counted once, by the copy, whatever the earlier round
    # has become since
    st["sessions"][0]["items"] = []
    cme.reflect_round(st, {"topic_comfort": {"GI-01": 3}, "performance": 3}, DAY)
    assert st["agg"]["pairs"]["n"] == 1 and st["sessions"][-1]["items"][0]["pair"] == pair
    cme.undo_round(st, -1)
    assert "pairs" not in st["agg"] and st["agg"] == agg
    # an earlier item that is gone: an ordinary item
    rnd["items"][0]["pair"] = {"of": "S0009.1"}
    cme.record_round(st, copy.deepcopy(rnd), DAY)
    assert "pair" not in st["sessions"][-1]["items"][0] and "pairs" not in st["agg"]


def with_open_gap():
    """A ledger whose topic was missed, with the gap open, and the round on it, a hidden retest."""
    st = ledger(session("S0001", OLD, [focused("GI-01", 2)]), session("S0002", OLD, []))
    st["next_id"] = "S0003"
    st["gaps"] = [{"id": "G0001", "topic": "GI-01", "gap": "ZQX-GAP", "date": OLD, "opened": OLD}]
    item = graded("GI-01", 4, "S0001.1")
    return st, {"items": [item], "title": "t", "summary": "s", "tags": ["x"]}


def test_nothing_is_said_of_the_open_gap_a_hidden_retest_was_not_given():
    st, rnd = with_open_gap()
    said = json.dumps(cme.record_round(copy.deepcopy(st), copy.deepcopy(rnd), DAY))
    assert "G0001" not in said and "gap_retested" not in said and "retests" not in said
    # the item without the mark is warned of, as before
    del rnd["items"][0]["pair"]
    said = json.dumps(cme.record_round(st, rnd, DAY))
    assert "no item says it retests it" in said and '"gap_retested": false' in said


def test_a_hidden_retest_that_asked_the_gaps_point_too_closes_it_and_counts():
    st, rnd = with_open_gap()
    rnd["items"][0]["retests"] = "G0001"
    said = json.dumps(cme.record_round(st, rnd, DAY))
    assert st["gaps"] == [] and st["agg"]["pairs"]["n"] == 1 and '"gap_resolved": true' in said
    assert '"gap_retested": true' in said


def totals(pairs):
    agg = {}
    for first, second in pairs:
        pair = {"of": "S0001.1", "mastery": first, "right": first >= 3}
        cme.count_pair(agg, {"type": "focused", "mastery": second, "pair": pair})
    return cme.hidden_retest_stats(agg)


def test_too_few_show_only_how_many():
    assert totals([])["n"] == 0
    out = totals([(2, 4)] * 19)
    assert (out["n"], out["minimum"], out["enough"]) == (19, 20, False)
    assert set(out) == {"n", "minimum", "enough", "line", "note"}
    assert out["line"].startswith("19 decision points") and "too few to read" in out["line"]
    assert "from 20" in out["line"]
    assert "1 decision point asked" in totals([(1, 1)])["line"]


def test_enough_show_both_means_the_change_with_its_range_and_the_main_decisions():
    out = totals([(2, 4)] * 10 + [(4, 3)] * 6 + [(3, 2)] * 4)
    assert (out["n"], out["enough"]) == (20, True)
    assert (out["first_mean"], out["second_mean"], out["change"]) == (2.8, 3.3, 0.5)
    assert out["change_range"] == [-0.19, 1.19]  # 2 x 1.539 / sqrt(20)
    assert (out["first_right"], out["second_right"]) == (10, 16)
    for part in ("2.80", "3.30", "+0.50", "-0.19", "+1.19", "right 10 times, then 16"):
        assert part in out["line"], part


def test_stats_prints_the_totals_and_no_item(tmp_path):
    t = Turns(tmp_path).setup()
    st = t.read_ledger()
    st["agg"]["pairs"] = dict.fromkeys(cme.PAIR_TOTALS, 0)
    st["agg"]["pairs"]["n"] = 3
    st["sessions"] = [session("S0001", OLD, [focused("GI-01", pair={"of": "S0000.7"})])]
    t.write_ledger(st)
    t.open(today="2026-11-20")
    out = t.run_json("stats", "--work", t.path)
    assert out["hidden_retests"]["n"] == 3 and "S0000.7" not in json.dumps(out)


# ---------------------------------------------------------------- blinding


def everything_seen(root, outs):
    """What the session prints, and every published file but the ledger, as one text."""
    seen = [json.dumps(outs, sort_keys=True)]
    for folder, _, names in os.walk(os.path.join(root, "publish")):
        for name in sorted(names):
            if name != "state.json":
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    seen.append("%s\n%s" % (name, fh.read()))
    assert any(s.startswith("page.json") for s in seen) and any("S0001" in s for s in seen)
    # two runs differ by the wall clock alone: when the mix was set, and the idle time cut
    # from a stamp the test does not give a time
    seen = re.sub(r'"set_at": "[^"]*"', "SET-AT", "\n".join(seen))
    return re.sub(r'idle_cut(\\?"): [\d.]+', "IDLE", seen)


def a_learner(root, monkeypatch, mark, gap=False):
    """A learner whose next round has its focused question planned as a hidden retest, or not."""
    t = Turns(root).setup()
    st = t.read_ledger()
    st["previous"] = [session("S0000", OLD, [focused("NEURO-04", 2, coding={"errors": []})])]
    if gap:
        st["gaps"] = [{"id": "G0007", "topic": "NEURO-04", "gap": "ZQX-GAP", "date": OLD}]
        st["gaps"][0].update(opened=OLD, source=["graded"])
    t.write_ledger(st)
    begin = t.begin

    def begun(*extra):
        out = begin(*extra)
        p = t.read_json("plan.json")
        item = next(c for c in p["items"] if c["slot"] == "focused")
        item.update(topic="NEURO-04", aspect_hint="testing")
        item.pop("aspect_note", None) if mark else item.setdefault("aspect_note", "x")
        if mark:
            item["decision_point"] = {"of": "S0000.1", "asked": {"stem": STEM, "aspect": "testing"}}
        t.write("plan.json", p)
        return out

    monkeypatch.setattr(t, "begin", begun)
    return t


def a_round(root, monkeypatch, mark, gap=False):
    """A whole round of that learner through `turn`."""
    t = a_learner(root, monkeypatch, mark, gap)
    outs = test_turn.play(t)
    with open(t.pub("data/state.json"), encoding="utf-8") as fh:
        items = json.load(fh)["sessions"][-1]["items"]
    return everything_seen(root, outs), items, (t.read_json("round.json"), t.read_json("plan.json"))


def test_a_hidden_retest_reads_like_any_other_item_to_everyone_in_the_round(tmp_path, monkeypatch):
    """The same round twice, once with the mark: every line the engine prints from the first
    message to the close, the grading form, the page file and the session document are the same, and
    so is the plan an examiner may open once the part is answered."""
    root = tmp_path / "round"  # the same folder: the engine names its helpers by their paths
    root.mkdir()
    marked, items, form = a_round(root, monkeypatch, True)
    shutil.rmtree(root)
    root.mkdir()
    plain, others, other_form = a_round(root, monkeypatch, False)
    assert items[1].pop("pair")["of"] == "S0000.1" and items == others
    assert marked == plain
    assert form == other_form


def test_with_an_open_gap_on_its_topic_no_line_points_at_the_item(tmp_path, monkeypatch):
    (tmp_path / "round").mkdir()
    seen, items, _ = a_round(tmp_path / "round", monkeypatch, True, gap=True)
    assert items[1]["pair"]["of"] == "S0000.1"
    for word in ("G0007", "ZQX-GAP", "gap_retested", "no item says it retests"):
        assert word not in seen, word


def to_feedback(t):
    """The round up to the feedback as sent: the point is out of the plan, nothing is saved."""
    at = test_turn.at
    first = t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", test_turn.Q_KEYS)
    shown = t.turn("--at", at("08:01"))
    t.turn("--sent", "--at", at("08:02"), input=test_turn.sent_first(first, shown))
    t.turn("--label", "answer", "--at", at("08:10"), input=test_turn.ANSWERS)
    t.write("round.json", test_turn.fill(t.read_json("round.json")))
    t.turn()
    t.turn("--sent", "--at", at("08:14"), input=test_turn.FEEDBACK)


def saved_pair(t):
    st = t.read_json("publish", "data", "state.json")
    return next(it for it in st["sessions"][-1]["items"] if it["type"] == "focused").get("pair")


@pytest.mark.parametrize("saved_first", [False, True])
def test_a_reread_of_the_store_keeps_the_mark(tmp_path, monkeypatch, saved_first):
    t = a_learner(tmp_path, monkeypatch, True, gap=True)
    to_feedback(t)
    said = json.dumps(t.turn("--at", test_turn.at("08:15"))) if saved_first else ""
    again = ("open", "--work", t.path, "--store", t.store(), "--version", "4", "--reread")
    said += json.dumps(t.run_json(*again))
    if not saved_first:
        said += json.dumps(t.turn("--at", test_turn.at("08:15")))
    assert saved_pair(t)["of"] == "S0000.1"
    assert "G0007" not in said and "gap_retested" not in said


def test_the_next_round_of_the_job_has_none_of_the_last_ones_marks(tmp_path, monkeypatch):
    t = a_learner(tmp_path, monkeypatch, True)
    to_feedback(t)
    assert t.read_json("times.json")["points"], "a round given up before its save"
    t.run_json("--today", test_turn.DAY, "start", "--work", t.path)
    assert "points" not in t.read_json("times.json") and "points" not in t.read_json("work.json")


def test_an_earlier_round_renumbered_while_set_aside_keeps_its_mark(tmp_path, monkeypatch):
    """The round is closed, the next one started, and the publish refused because another device
    recorded a round under the same id: the earlier round is applied again under the next id."""
    t = a_learner(tmp_path, monkeypatch, True)
    test_turn.play(t)
    t.run_json("--today", test_turn.DAY, "start", "--work", t.path)
    fresh = t.p("fresh")
    shutil.copytree(t.store(), fresh)
    path = os.path.join(fresh, "data", "state.json")
    with open(path, encoding="utf-8") as fh:
        st = json.load(fh)
    other = graded("CARD-03", 3, None)
    del other["pair"]
    rnd = {"items": [other], "title": "t", "summary": "s", "tags": ["x"]}
    cme.record_round(st, dict(rnd, reflection={"skipped": True}), dt.date(2026, 11, 1))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    again = ("open", "--work", t.path, "--store", fresh, "--version", "4", "--reread")
    out = t.run_json(*again)
    assert out["rebased"]["renumbered"] == {"from": "S0001", "to": "S0002"}
    ids = [s["id"] for s in t.read_json("publish", "data", "state.json")["sessions"]]
    assert ids == ["S0001", "S0002"] and saved_pair(t)["of"] == "S0000.1"


@pytest.mark.parametrize("damage", ["missing", "broken"])
def test_without_a_round_in_times_json_the_point_stays_in_the_plan(tmp_path, monkeypatch, damage):
    t = a_learner(tmp_path, monkeypatch, True)
    t.begin()
    t.write("sealed_questions.md", test_turn.Q_KEYS)
    os.remove(t.p("times.json")) if damage == "missing" else t.write("times.json", "{bro")
    t.run("answer", "--work", t.path, "--part", "questions", input=test_turn.ANSWERS)
    assert "decision_point" in json.dumps(t.read_json("plan.json"))
    t.write("round.json", test_turn.fill(t.read_json("round.json")))
    t.write("feedback.md", test_turn.FEEDBACK)
    t.run("save", "--work", t.path)
    assert saved_pair(t)["of"] == "S0000.1"


def test_a_mark_is_only_for_its_own_round_and_item():
    """The next round's plan holds, at the same place, the same topic again or another one."""
    p = {"items": [{"slot": "focused", "topic": "GI-01"}]}
    mark = {"of": "S0001.1", "slot": "focused", "topic": "GI-01"}
    times = {"session": "S0002", "points": {"0": mark}}
    assert cme.brought_back(p, times, "S0002")["items"][0]["decision_point"] == mark
    assert cme.brought_back(p, times, "S0003") is p
    for other in ({"topic": "GI-02"}, {"slot": "case"}):
        q = {"items": [dict(p["items"][0], **other)]}
        assert "decision_point" not in cme.brought_back(q, times, "S0002")["items"][0]
    assert cme.brought_back(p, {"session": "S0002"}, "S0002") is p
    assert cme.brought_back(None, times, "S0002") is None


def test_the_plan_loses_the_point_when_its_part_is_answered_and_save_still_finds_it():
    sub = {"id": "GI-01a", "label": "x", "why": "decision_point", "how": "h"}
    case = {"slot": "case", "topic": "GI-02", "decision_point": {"of": "S0001.2"}}
    question = {"slot": "focused", "topic": "GI-01", "decision_point": {"of": "S0001.1"}}
    question.update(subtopic=dict(sub))
    other = {"slot": "focused", "topic": "ID-01", "aspect_note": "n", "retest_gap": {"id": "G1"}}
    p = {"items": [question, other, case]}
    whole = copy.deepcopy(p)
    marks = cme.put_away(p, {"focused"})
    assert marks == {"0": {"of": "S0001.1", "slot": "focused", "topic": "GI-01"}}
    assert p["items"][:2] == [
        {"slot": "focused", "topic": "GI-01", "subtopic": {"id": "GI-01a", "label": "x"}},
        {"slot": "focused", "topic": "ID-01"},
    ]
    assert p["items"][2] == whole["items"][2], "the case may still be being written"
    assert cme.put_away(p, {"focused"}) is None  # nothing left: a later message changes nothing
    back = cme.brought_back(p, {"session": "S0002", "points": marks}, "S0002")
    assert (
        back["items"][0]["decision_point"]["of"] == "S0001.1"
        and "decision_point" not in p["items"][0]
    )


def test_the_cases_mark_joins_the_questions_one(tmp_path):
    def item(slot, topic, of):
        return {"slot": slot, "topic": topic, "decision_point": {"of": of}}

    plan_file, times_file = tmp_path / "plan.json", tmp_path / "times.json"
    p = {"items": [item("focused", "GI-01", "S0001.1"), item("case", "GI-02", "S0001.2")]}
    plan_file.write_text(json.dumps(p), encoding="utf-8")
    times_file.write_text(json.dumps({"session": "S0002", "stamps": []}), encoding="utf-8")
    cme._put_points_away(str(tmp_path), {"focused"})
    cme._put_points_away(str(tmp_path), {"case"})
    left, times = (json.loads(f.read_text(encoding="utf-8")) for f in (plan_file, times_file))
    assert "decision_point" not in json.dumps(left) and times["session"] == "S0002"
    back = cme.brought_back(left, times, "S0002")
    assert [c["decision_point"]["of"] for c in back["items"]] == ["S0001.1", "S0001.2"]


def test_a_case_copied_from_the_earlier_one_is_refused_before_the_round():
    old = "Warfarin, INR 9, minor gum bleeding, what now"

    def problems(new, kind="focused", used=None):
        kid = "case" if kind == "case" else "Q1"
        line = "presentation" if kind == "case" else "stem_summary"
        h = {kid: {"type": kind, "topic": "GI-01", line: new}}
        used = used or {"presentation" if kind == "case" else "stem": old}
        return cme._stems_again(
            h, {"items": [{"slot": kind, "topic": "GI-01", "already_used": [used]}]}
        )

    for kind in ("focused", "case"):
        (said,) = problems(old.upper() + "?", kind)
        assert "new case" in said and "arfarin" not in said and "ARFARIN" not in said
        assert problems("Apixaban, minor head injury in a nursing home, what now", kind) == []
    # only against the plan's own item of that topic and kind
    h = {"Q1": {"type": "focused", "topic": "GI-01", "stem_summary": old}}
    for other in ({"slot": "mcq"}, {"topic": "GI-02"}):
        c = dict({"slot": "focused", "topic": "GI-01", "already_used": [{"stem": old}]}, **other)
        assert cme._stems_again(h, {"items": [c]}) == []
    assert problems("AF, what now", used={"stem": "AF, what now"}) == []  # too short to tell


def test_the_start_and_the_preparation_print_nothing_of_it(tmp_path):
    t = Turns(tmp_path).setup({"mcqs": 0, "focused": 1})
    st = t.read_ledger()
    old = ledger(session("S0001", "2026-09-01", [focused("GI-01", coding={"errors": []})]))
    st.update({k: old[k] for k in ("sessions", "topics")}, next_id="S0002")
    t.write_ledger(st)
    seed = next(
        s for s in range(200) if hidden(cme.plan_round(st, {"seed": s}, dt.date(2026, 11, 1)))
    )
    out = t.begin("--seed", str(seed))
    assert hidden(t.read_json("plan.json")), "the round started has one"
    said = json.dumps(out)
    day = next(
        d
        for d in range(1, 200)
        if hidden(cme.plan_round(st, None, dt.date(2026, 11, 1) + dt.timedelta(days=d + 1)))
    )
    today = cme.iso(dt.date(2026, 11, 1) + dt.timedelta(days=day))
    said += json.dumps(t.run_json("--today", today, "prepare", "--work", t.path))
    assert hidden(t.read_json("next", "plan.json")), "the round prepared has one"
    for word in ("decision_point", "S0001.1", STEM, "retest", "GI-01", "revisit"):
        assert word not in said, word
