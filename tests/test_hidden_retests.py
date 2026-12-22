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


def test_a_point_is_asked_again_once_and_not_soon_after_its_gaps_retest():
    st = ledger(session("S0001", OLD, [focused("CARD-03"), focused("GI-02")]))
    again = session("S0002", NEW, [focused("CARD-03", pair={"of": "S0001.1"})])
    assert refs(dict(st, sessions=st["sessions"] + [again])) == ["S0001.2"]
    retest = session("S0002", NEW, [focused("GI-02", retests="G0001")])
    assert refs(dict(st, sessions=st["sessions"] + [retest])) == ["S0001.1"]
    # another question on the topic since is no second asking of the point
    other = session("S0002", NEW, [focused("GI-02")])
    assert refs(dict(st, sessions=st["sessions"] + [other])) == ["S0001.1", "S0001.2"]
    later = DAY + dt.timedelta(days=30)
    assert "S0001.2" in refs(dict(st, sessions=st["sessions"] + [retest]), later)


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
    assert item["aspect_hint"] == "prognosis" and item["reason_code"] == "revisit"
    # another point's gap, a drill or a basis question would make it another question
    assert "retest_gap" not in item and "drill" not in item
    assert not any(plan(st, s, no_case=True, focused=1)["basis_question"] for s in range(60))
    said = json.dumps(item).lower()
    for word in ("retest", "hidden", "measure", "benchmark", "2/5", "mastery"):
        assert word not in said, word
    # due by its schedule: that reason, and still nothing of its score
    st["topics"]["GI-01"]["due"] = NEW
    (item,) = plan(st, 1, no_case=True, focused=1)["items"]
    assert item["reason_code"] == "due" and "/5" not in item["reason"]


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


def a_round(root, monkeypatch, mark):
    """A whole round through `turn`, its focused question planned as a hidden retest or not."""
    t = Turns(root).setup()
    st = t.read_ledger()
    st["previous"] = [session("S0000", OLD, [focused("NEURO-04", 2, coding={"errors": []})])]
    t.write_ledger(st)
    begin = t.begin

    def begun(*extra):
        out = begin(*extra)
        p = t.read_json("plan.json")
        item = next(c for c in p["items"] if c["slot"] == "focused")
        item.update(topic="NEURO-04", aspect_hint="testing")
        if mark:
            item["decision_point"] = {"of": "S0000.1", "asked": {"stem": STEM, "aspect": "testing"}}
        t.write("plan.json", p)
        return out

    monkeypatch.setattr(t, "begin", begun)
    outs = test_turn.play(t)
    with open(t.pub("data/state.json"), encoding="utf-8") as fh:
        items = json.load(fh)["sessions"][-1]["items"]
    return everything_seen(root, outs), items, t.read_json("round.json")


def test_a_hidden_retest_reads_like_any_other_item_to_everyone_in_the_round(tmp_path, monkeypatch):
    """The same round twice, once with the mark: every line the engine prints from the first
    message to the close, the grading form, the page file and the session document are the same."""
    root = tmp_path / "round"  # the same folder: the engine names its helpers by their paths
    root.mkdir()
    marked, items, form = a_round(root, monkeypatch, True)
    shutil.rmtree(root)
    root.mkdir()
    plain, others, other_form = a_round(root, monkeypatch, False)
    assert items[1].pop("pair")["of"] == "S0000.1" and items == others
    assert marked == plain
    assert form == other_form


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
