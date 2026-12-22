# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Edges of the ledger found in the step-by-step review: a round applied again leaves alone what a
later round or the learner settled since; the first plan after a progress review still knows the
rounds before it; retired topics are neither a backlog nor a theme."""

import copy
import datetime as dt
import json
import os
import shutil

import pytest

from conftest import BLUEPRINT
from examples import cme
from test_store import DAY, PageDevice, pages  # noqa: F401 (pages is a fixture)

with open(BLUEPRINT, encoding="utf-8") as fh:
    BP = json.load(fh)
DAY1 = dt.date(2026, 1, 5)


def day(n):
    return DAY1 + dt.timedelta(days=n)


def ledger():
    st = cme.new_state(DAY1)
    st["blueprint"] = copy.deepcopy(BP)
    return st


def item(topic, mastery, **more):
    return dict(
        {
            "type": "focused",
            "topic": topic,
            "mastery": mastery,
            "aspect": "management",
            "stem_summary": "x",
            "coding": {"art": {}, "errors": []},
        },
        **more,
    )


def play(st, when, items, reflection=None, **more):
    """Record a round and close it."""
    rnd = dict({"items": items, "title": "t", "summary": "s", "tags": ["a"]}, **more)
    out = cme.record_round(st, rnd, when)
    cme.reflect_round(st, reflection or {}, when)
    return out["session_id"]


def gaps_on(st, topic):
    return [g for g in st["gaps"] if g["topic"] == topic]


def reviewed(st):
    """The ledger as a progress review leaves its rounds."""
    st["previous"], st["sessions"] = [cme.to_previous(s) for s in st["sessions"]], []
    return st


# ---- a round applied again


def test_a_stop_is_not_applied_again_over_a_later_round_on_its_topic():
    """The stop is kept on the round that wrote a gap on the topic without testing it. A later
    round tests the topic and misses it: changing a score of the earlier round leaves that alone."""
    st = ledger()
    first = play(st, day(0), [item("CARD-03", 5)])
    gap = {"topic": "CARD-03", "gap": "transfer", "source": "transfer"}
    second = play(st, day(5), [item("CARD-01", 4)], gaps=[gap])
    cme.amend_round(st, first, [], [], cme.iso(day(6)), day(6), [{"topic": "CARD-03"}])
    assert st["sessions"][1]["stops"] and st["topics"]["CARD-03"]["stopped"]
    play(st, day(60), [item("CARD-03", 1, confidence="sure")])
    before, counted = copy.deepcopy(st), copy.deepcopy(st["agg"]["overrides"])
    assert gaps_on(st, "CARD-03")
    score = [{"topic": "CARD-01", "score": 5}]
    cme.amend_round(st, second, score, [], cme.iso(day(61)), day(61))
    assert st["topics"]["CARD-03"] == before["topics"]["CARD-03"]
    assert gaps_on(st, "CARD-03") == gaps_on(before, "CARD-03")
    for k in ("stops", "learner_closed_gaps"):  # the record of what was said stays
        assert st["sessions"][1][k] == before["sessions"][1][k]
    assert st["agg"]["overrides"] == dict(counted, scores=counted["scores"] + 1)


def test_a_gap_the_learner_closed_stays_closed_when_its_topic_had_one_before():
    st = ledger()
    gap = {"topic": "CARD-03", "gap": "g", "source": "graded"}
    play(st, day(0), [item("CARD-01", 4)], {"learner_closed_gaps": ["CARD-03"]}, gaps=[gap])
    sid = play(st, day(30), [item("GI-01", 3)], {"learner_closed_gaps": ["CARD-03"]}, gaps=[gap])
    assert not gaps_on(st, "CARD-03")
    closed = copy.deepcopy(st["sessions"][-1]["learner_closed_gaps"])
    cme.amend_round(st, sid, [{"topic": "GI-01", "score": 4}], [], cme.iso(day(31)), day(31))
    assert not gaps_on(st, "CARD-03")
    assert st["sessions"][-1]["learner_closed_gaps"] == closed
    assert [r["id"] for r in st["resolved"]] == ["G0001", "G0002"]


@pytest.mark.parametrize("said", ["learner_scores", "learner_stops"])
@pytest.mark.parametrize("ref", ["G0001", "CARD-01"])
def test_a_score_and_the_gap_it_undoes_can_be_said_together(said, ref):
    """ "Give me a 5 and close that gap": with the score the round opens no gap at all."""
    st = ledger()
    rnd = {"items": [item("CARD-01", 1, confidence="sure")], "title": "t", "summary": "s"}
    cme.record_round(st, dict(rnd, tags=["a"]), DAY1)
    assert gaps_on(st, "CARD-01")[0]["id"] == "G0001"
    refl = {said: [{"topic": "CARD-01", "score": 5}], "learner_closed_gaps": [{"gap": ref}]}
    cme.reflect_round(st, refl, DAY1)
    assert not gaps_on(st, "CARD-01") and st["topics"]["CARD-01"]["mastery"] == 5


def test_closing_a_gap_that_never_was_still_stops():
    st = ledger()
    rnd = {"items": [item("CARD-01", 5)], "title": "t", "summary": "s", "tags": ["a"]}
    cme.record_round(st, rnd, DAY1)
    for ref in ("G0009", "CARD-01"):
        with pytest.raises(cme.CmeError, match="no open gap"):
            cme.reflect_round(copy.deepcopy(st), {"learner_closed_gaps": [ref]}, DAY1)


def test_a_gap_keeps_its_number_when_an_earlier_one_of_the_round_is_another_rounds_now():
    st = ledger()
    refl = {
        "learner_closed_gaps": ["HEME-04"],
        "self_gaps": [{"topic": "ID-09", "gap": "mine", "source": "self"}],
    }
    sid = play(st, day(0), [item("GI-01", 4), item("HEME-04", 1, confidence="sure")], refl)
    play(st, day(40), [item("HEME-04", 4)])
    before = gaps_on(st, "ID-09")
    assert before[0]["id"] == "G0002"
    cme.amend_round(st, sid, [{"topic": "GI-01", "score": 5}], [], cme.iso(day(41)), day(41))
    assert gaps_on(st, "ID-09") == before


def test_a_round_applied_again_brings_back_the_row_the_cap_had_cut():
    st = ledger()
    for n in range(cme.CAP_HISTORY + 1):
        sid = play(st, day(30 * n), [item("CARD-01", 4), item("GI-01", 3)])
    before, rows = copy.deepcopy(st), st["topics"]["CARD-01"]["history"]
    assert len(rows) == cme.CAP_HISTORY and rows[0][0] == cme.iso(day(30))
    score = [{"topic": "GI-01", "score": 5}]
    cme.amend_round(st, sid, score, [], cme.iso(day(300)), day(300))
    assert st["topics"]["CARD-01"] == before["topics"]["CARD-01"]
    sess = st["sessions"][-1]
    cme.undo_round(st, len(st["sessions"]) - 1, sess["undo"])
    assert st["topics"]["CARD-01"]["history"][0][0] == cme.iso(day(0))


# ---- the first round after a progress review


def test_the_first_plan_after_a_review_knows_the_rounds_before_it():
    st = ledger()
    st["config"].update(case_format="alternate", session_minutes=40)
    case = dict(item("CARD-01", 3), type="case")
    more = {"case": {"diagnosis": "d"}, "selection_reasons": {"CARD-01": "new"}}
    play(st, day(0), [case], case_format="unfolding", **more)
    for ledger_now in (st, reviewed(copy.deepcopy(st))):
        el = cme.Eligible(ledger_now, cme.plan_options(), day(2))
        assert cme.next_case_format(ledger_now) == "discriminate"
        slots = cme._Slots(ledger_now, el, None)
        assert slots.last_case == "CARD-01" and slots.last_session_had_new()
        assert el.recent == {"CARD-01"} and el.recent_domains == ["CARD"]
        assert cme.drilldown_over(ledger_now, "CARD-01", "CARD", {"theme": "GI", "round": 1})
        status = cme.status_dict(ledger_now, BLUEPRINT, day(2))
        assert status["last_session"]["id"] == "S0001" and status["sessions_this_week"] == 1
        assert status["days_since_last_session"] == 2


def test_a_round_is_kept_when_another_device_took_its_id_and_then_did_the_review(pages, tmp_path):  # noqa: F811
    a, b = pages
    b.begin("start", at="2026-11-01T08:05:00Z")
    b.play_to_feedback(start=False).save()
    a.begin("start", at="2026-11-01T08:00:00Z")
    a.play_to_feedback(start=False).save()
    a.reflect()
    assert a.push()
    c = PageDevice(tmp_path / "third", a.page)
    c.begin("open")
    c.run_json("--today", DAY, "review", "--work", c.path, "--review", '{"headline": "h"}')
    assert c.push() and not b.push()
    out = b.reread()
    assert out["rebased"]["renumbered"] == {"from": "S0001", "to": "S0002"}
    assert b.push()
    st = b.ledger()
    assert [s["id"] for s in st["previous"] + st["sessions"]] == ["S0001", "S0002"]


@pytest.mark.parametrize("name", ["state.json", "saved-0"])
def test_a_fresh_read_of_the_page_beside_an_earlier_one_is_the_one_opened(pages, tmp_path, name):  # noqa: F811
    a, b = pages
    old = b.read()[0]
    a.begin("start", at="2026-11-01T08:00:00Z")
    a.play_to_feedback(start=False).save()
    assert a.push()
    store = tmp_path / "both"
    (store / "data").mkdir(parents=True)
    shutil.copy(os.path.join(old, "saved-0"), str(store / "data" / "state.json"))
    shutil.copy(os.path.join(a.page, "data", "state.json"), str(store / name))
    out = b.run_json("open", "--work", b.path, "--store", str(store), "--version", b.version())
    assert out["gen"] == a.ledger()["gen"] and out["next_id"] == "S0002"


# ---- retired topics


def retire(st, topics):
    for area in st["blueprint"].values():
        for tid in area["topics"]:
            if tid in topics:
                area["topics"][tid] += " (retired)"


def test_retired_topics_are_no_backlog():
    st = ledger()
    old = list(cme.bp_topics(st))[:7]
    for tid in old:
        cme.ensure_topic(st, tid).update(last=cme.iso(day(0)), due=cme.iso(day(1)))
    assert cme.Eligible(st, cme.plan_options(), day(90)).backlog
    assert cme.status_dict(st, BLUEPRINT, day(90))["due_count"] == 7
    retire(st, old)
    el = cme.Eligible(st, cme.plan_options(), day(90))
    assert el.due_ids == [] and el.overdue == 0 and not el.backlog
    assert cme.status_dict(st, BLUEPRINT, day(90))["due_count"] == 0


def test_an_area_whose_topics_are_all_retired_is_no_theme():
    st = ledger()
    assert cme.propose_theme(st)["theme"] == "CARD"
    retire(st, set(st["blueprint"]["CARD"]["topics"]))
    assert "CARD" not in cme.propose_theme(st)["ranking"]
    with pytest.raises(cme.CmeError, match="no topics"):
        cme.change_theme(st, "CARD")


# ---- a progress review


def review(work, st, when, doc):
    work.write_ledger(st)
    work.open(today=cme.iso(when))
    given = ["--review", json.dumps(doc)]
    return work.run("--today", cme.iso(when), "review", "--work", work.path, *given, ok=False)


def reviewed_ledger(work):
    st = work.read_json("publish", "data", "state.json")
    work.forget_job()
    return st


def test_a_review_recorded_twice_keeps_the_rounds_of_the_period_it_closed(work):
    st = ledger()
    ids = [play(st, day(n), [item(t, 4)]) for n, t in ((0, "CARD-01"), (3, "GI-01"))]
    for n in (5, 5, 6):
        assert review(work, st, day(n), {"headline": "h"}).returncode == 0
        st = reviewed_ledger(work)
        assert [s["id"] for s in st["previous"]] == ids and st["sessions"] == []
    # the next period closes as any does: its rounds alone are the previous period
    later = play(st, day(6), [item("ID-01", 4)])
    assert review(work, st, day(40), {"headline": "h"}).returncode == 0
    assert [s["id"] for s in reviewed_ledger(work)["previous"]] == [later]


def test_a_review_keeps_the_rounds_a_long_period_had_moved_out_of_its_way(work):
    st = ledger()
    old = play(st, day(0), [item("CARD-01", 4)])
    assert review(work, st, day(1), {"headline": "h"}).returncode == 0
    st = reviewed_ledger(work)
    ids = [play(st, day(2 + n), [item("GI-01", 4)]) for n in range(cme.CAP_SESSIONS + 3)]
    assert len(st["sessions"]) == cme.CAP_SESSIONS and old in [s["id"] for s in st["previous"]]
    assert review(work, st, day(80), {"headline": "h"}).returncode == 0
    assert [s["id"] for s in reviewed_ledger(work)["previous"]] == ids


@pytest.mark.parametrize(
    "changes, said",
    [
        ({"mcqs": 50}, "mcqs must be between"),
        ({"mcqs": 0, "focused": 0, "case": False}, "at least one item"),
        ({"spacing_preset": "widest"}, "spacing_preset must be one of"),
        ({"spacing_preset": ["wide"]}, "spacing_preset must be one of"),
        ({"review_interval_days": 0}, "review_interval_days must be a whole number"),
        ({"review_interval_days": 10000000}, "review_interval_days must be a whole number"),
        ({"review_interval_days": "monthly"}, "review_interval_days must be a whole number"),
        ({"spacing": {"min_return_days": float("inf")}}, "min_return_days must be a whole number"),
    ],
)
def test_a_review_refuses_a_setting_that_settings_refuses(work, changes, said):
    """Stored, a round of 50 MCQs or of none at all stopped every plan after the review."""
    st = ledger()
    play(st, day(0), [item("CARD-01", 4)])
    out = review(work, st, day(5), {"headline": "h", "config_changes": changes})
    assert out.returncode == 2 and said in json.loads(out.stdout)["error"]
    args = ("settings", "--work", work.path, "--config", json.dumps(changes))
    again = work.run(*args, ok=False)
    assert again.returncode == 2 and said in json.loads(again.stdout)["error"]


def test_a_mix_set_at_a_review_is_the_learners_own_also_with_the_economy_preset(work):
    st = ledger()
    play(st, day(0), [item("CARD-01", 4)])
    st["config"]["usage"], st["config"]["set_by_learner"] = "economy", []
    mix = {"mcqs": 4, "focused": 0, "case": False}
    doc = {"headline": "h", "config_changes": mix, "drill_targets": [{"code": "x", "rate": None}]}
    assert review(work, st, day(5), doc).returncode == 0
    st = reviewed_ledger(work)
    assert cme.plan_counts(st) == {"mcqs": 4, "focused": 0, "case": 0}
    assert st["config"]["round_set_at"] and st["drills"][0]["rate"] == 0.33


def stats(work, st, when):
    work.write_ledger(st)
    work.open(today=cme.iso(when))
    return work.run_json("--today", cme.iso(when), "stats", "--work", work.path)


GAP = {"topic": "GI-01", "gap": "g", "source": "graded"}


@pytest.mark.parametrize("topic", ["GI-01", "CARD-01"])
def test_a_round_on_the_day_of_the_review_counts_and_the_one_before_it_does_not(work, topic):
    """Round, review, round, all on one day: also when both rounds are on one topic."""
    st = ledger()
    play(st, day(0), [item("CARD-01", 2)], gaps=[dict(GAP, topic="CARD-01")])
    play(st, day(9), [item("CARD-01", 4, retests="G0001")])
    assert st["resolved"]
    assert review(work, st, day(9), {"headline": "h"}).returncode == 0
    st = reviewed_ledger(work)
    play(
        st,
        day(9),
        [item(topic, 5)],
        {"learner_closed_gaps": ["ID-01"]},
        gaps=[dict(GAP, topic="ID-01")],
    )
    out = stats(work, st, day(12))
    assert out["sessions"] == 1 and list(out["per_domain"]) == [topic.split("-")[0]]
    assert list(out["per_domain"].values())[0]["attempts"] == 1
    assert out["calibration_counts"] == {"not_rated": 1}
    assert out["gaps_resolved"] == [] and len(out["gaps_closed_by_learner"]) == 1
    assert out["period_start"] == cme.iso(day(10))


def test_a_round_dated_before_the_review_brings_no_reviewed_round_back(work):
    """Another device's round of an earlier day, published after the review: it counts, with the
    gap its retest closed, and the reviewed rounds dated after it do not."""
    st = ledger()
    play(st, day(0), [item("GI-01", 2)], gaps=[GAP])
    play(st, day(5), [item("CARD-01", 2)], gaps=[dict(GAP, topic="CARD-01")])
    play(st, day(9), [item("CARD-01", 4, retests="G0002")])
    assert review(work, st, day(12), {"headline": "h"}).returncode == 0
    st = reviewed_ledger(work)
    play(st, day(4), [item("GI-01", 5, retests="G0001")], date=cme.iso(day(4)))
    out = stats(work, st, day(19))
    assert out["sessions"] == 1 and list(out["per_domain"]) == ["GI"]
    assert [g["id"] for g in out["gaps_resolved"]] == ["G0001"]
    assert out["period_start"] == cme.iso(day(13))


def test_a_period_whose_first_round_comes_late_starts_the_day_after_the_review(work):
    st = ledger()
    play(st, day(0), [item("CARD-01", 4)])
    assert review(work, st, day(5), {"headline": "h"}).returncode == 0
    st = reviewed_ledger(work)
    play(st, day(12), [item("GI-01", 4)], gaps=[GAP])
    st["gaps"][0]["opened"] = cme.iso(day(0))
    cme.learner_close_gap(st, "G0001", cme.iso(day(13)))  # named by no round
    out = stats(work, st, day(19))
    assert out["period_start"] == cme.iso(day(6)) and out["sessions_per_week"] == 0.5
    assert [g["id"] for g in out["gaps_closed_by_learner"]] == ["G0001"]
    assert list(out["per_domain"]) == ["GI"]


def test_the_rounds_a_long_period_moved_out_of_its_way_still_count_in_its_trends(work):
    st = ledger()
    for n in range(cme.CAP_SESSIONS + 2):
        play(st, day(n), [item("CARD-01" if n < 2 else "GI-01", 4)])
    assert set(stats(work, st, day(60))["per_domain"]) == {"CARD", "GI"}


def in_job(work, when, doc, ok=True):
    """`review` once more in the job that is open; the ledger it leaves."""
    given = ["--review", json.dumps(doc)]
    out = work.run("--today", cme.iso(when), "review", "--work", work.path, *given, ok=ok)
    return work.read_json("publish", "data", "state.json") if ok else json.loads(out.stdout)


def full_review(sid):
    return {
        "doc": "reviews/x",
        "headline": "h",
        "summary": "s",
        "goals": ["g"],
        "change_plan": ["c"],
        "deep_analysis": True,
        "key_figures": {"sessions": 1},
        "learner_feedback": {"time": "fine"},
        "config_changes": {"session_minutes": 25},
        "drill_targets": [{"code": "bias:x"}],
        "positions": {"drop": ["P0001"]},
        "teaching_point_checks": [
            {"id": sid + ".1", "status": "superseded", "point": "p", "note": "n"}
        ],
    }


def before_a_review():
    st = ledger()
    sid = play(st, day(0), [item("CARD-01", 4)])
    note = {"id": "P0001", "topic": "CARD-01", "point": "p", "text": "t"}
    st["positions"] = [dict(note, confirmed=cme.iso(day(0)))]
    return st, sid


def test_a_review_recorded_again_by_its_job_is_corrected_and_loses_nothing(work):
    st, sid = before_a_review()
    doc = full_review(sid)
    assert review(work, st, day(5), doc).returncode == 0
    first = work.read_json("publish", "data", "state.json")
    # what the second recording leaves out stays as the first had it
    st = in_job(work, day(5), {"headline": "h2", "config_changes": {"target_sessions_per_week": 2}})
    both = {"session_minutes": 25, "target_sessions_per_week": 2}
    entry = dict(first["reviews"][0], headline="h2", config_changes=both)
    assert st["reviews"] == [entry]
    assert st["pending_errata"] == first["pending_errata"] and st["drills"] == first["drills"]
    # a correction is updated under its number
    check = dict(doc["teaching_point_checks"][0], note="n2")
    st = in_job(work, day(5), dict(doc, teaching_point_checks=[check]))
    assert st["pending_errata"] == [dict(first["pending_errata"][0], correction="n2")]
    assert st["teaching_point_checks"][sid + ".1"]["erratum"] == "E0001"
    assert st["reviews"] == [dict(entry, headline="h")]
    # a note it dropped stays dropped
    out = in_job(work, day(5), {"positions": {"keep": ["P0001"]}}, ok=False)
    assert "was dropped" in out["error"]
    st = in_job(work, day(5), {"positions": {"keep": []}, "deep_analysis": False})
    assert st["reviews"][0]["positions"]["dropped"] == ["P0001"]
    assert st["reviews"][0]["deep_analysis"] is False
    # another report or another day is a review of its own
    assert len(in_job(work, day(5), {"doc": "reviews/y"})["reviews"]) == 2
    assert len(in_job(work, day(6), {"doc": "reviews/y"})["reviews"]) == 3


@pytest.mark.parametrize("status", ["current", "uncertain"])
def test_a_correction_taken_back_in_the_second_recording_leaves_the_queue(work, status):
    st, sid = before_a_review()
    assert review(work, st, day(5), full_review(sid)).returncode == 0
    other = {"id": sid + ".2", "status": "changed", "point": "q", "note": "m"}
    st = in_job(work, day(5), {"teaching_point_checks": [other]})
    assert [e["point_id"] for e in st["pending_errata"]] == [sid + ".1", sid + ".2"]
    checks = [{"id": sid + ".1", "status": status}]
    st = in_job(work, day(5), {"teaching_point_checks": checks})
    assert [e["point_id"] for e in st["pending_errata"]] == [sid + ".2"]
    assert st["reviews"][0]["errata_found"] == ["E0002"]
    assert st["teaching_point_checks"][sid + ".1"]["status"] == status
    assert "erratum" not in st["teaching_point_checks"][sid + ".1"]


def test_another_jobs_review_of_the_same_day_is_left_as_it_is(work):
    st, sid = before_a_review()
    assert review(work, st, day(5), full_review(sid)).returncode == 0
    st = reviewed_ledger(work)
    checks = [{"id": sid + ".1", "status": "current"}]
    doc = {"doc": "reviews/x", "headline": "h2", "teaching_point_checks": checks}
    assert review(work, copy.deepcopy(st), day(5), doc).returncode == 0
    now = reviewed_ledger(work)
    assert now["reviews"][0] == st["reviews"][0] and now["reviews"][1]["headline"] == "h2"
    assert now["pending_errata"] == st["pending_errata"] != []
    del st["reviews"][0]["job"]  # recorded by an engine that did not note the job
    work.write_ledger(st)
    work.open(today=cme.iso(day(5)))
    info = work.read_json("work.json")
    del info["job"]  # nor does a job without a name take it for its own
    work.write("work.json", info)
    in_job(work, day(5), doc)
    assert len(reviewed_ledger(work)["reviews"]) == 2


def test_a_review_after_a_round_of_the_same_day_and_job_is_its_own(work):
    st, sid = before_a_review()
    assert review(work, st, day(5), full_review(sid)).returncode == 0
    st = work.read_json("publish", "data", "state.json")
    play(st, day(5), [item("GI-01", 4)])
    work.write(os.path.join("publish", "data", "state.json"), st)
    assert [r["sessions"] for r in in_job(work, day(5), {"headline": "h"})["reviews"]] == [1, 1]


def test_two_devices_that_each_record_a_review_the_same_day_keep_both(pages):  # noqa: F811
    a, b = pages
    b.begin("start", at="2026-11-01T08:05:00Z")
    b.play_to_feedback(start=False).save()
    b.reflect()
    assert b.push()
    given = ("--today", DAY, "review", "--work")
    one = {"headline": "first", "goals": ["g"], "change_plan": ["c"]}
    one["config_changes"] = {"session_minutes": 25}
    for dev, doc in ((a, one), (b, {"headline": "draft"}), (b, {"headline": "second"})):
        if doc["headline"] != "second":
            dev.begin("open")
        dev.run_json(*given, dev.path, "--review", json.dumps(doc))
    assert a.push() and not b.push()
    kept = a.ledger()["reviews"][0]
    b.reread()
    assert b.push()
    st = b.ledger()
    assert st["reviews"][0] == kept and kept["goals"] == ["g"]
    # the second device's own two recordings are one review
    assert [r["headline"] for r in st["reviews"]] == ["first", "second"]
    assert [s["id"] for s in st["previous"]] == ["S0001"]


def test_an_odd_label_in_the_ledger_does_not_stop_a_review_that_leaves_it_alone(work):
    st = ledger()
    play(st, day(0), [item("CARD-01", 4)])
    st["profile"]["journey_label"] = "wizard"
    assert review(work, st, day(5), {"headline": "h"}).returncode == 0
    out = review(work, st, day(5), {"profile_changes": {"aim": "mine"}})
    assert out.returncode == 2 and "journey_label" in json.loads(out.stdout)["error"]


@pytest.mark.parametrize("section", ["config", "profile"])
@pytest.mark.parametrize("given", [[1], []])
def test_changes_given_as_a_list_are_refused_with_a_message(work, section, given):
    st = ledger()
    play(st, day(0), [item("CARD-01", 4)])
    out = review(work, st, day(5), {"headline": "h", section + "_changes": given})
    again = work.run("settings", "--work", work.path, "--" + section, json.dumps(given), ok=False)
    for r in (out, again):
        assert r.returncode == 2 and "must be a JSON object" in json.loads(r.stdout)["error"]


# ---- a ledger edited by hand


@pytest.mark.parametrize(
    "own",
    [
        {"spacing_preset": ["wide"]},
        {"intervals_days": [1, float("inf")]},
        {"spacing": {"min_return_days": float("nan")}},
        {"spacing": {"block_shares": [["theme", 60], [1, 40]]}},
    ],
)
def test_a_spacing_that_does_not_fit_reads_as_the_presets(own):
    st = ledger()
    st["config"].update(own)
    assert cme.spacing_policy(st) == cme.spacing_policy(ledger())
    assert cme.plan_round(st, None, DAY1)["items"]


def test_a_drill_without_a_rate_is_drawn_at_the_usual_one():
    st = ledger()
    st["drills"] = [{"code": "bias:x", "rate": None}]
    plans = [cme.plan_round(st, {"seed": n}, DAY1) for n in range(40)]
    assert 0 < sum(any(i.get("drill") for i in p["items"]) for p in plans) < 40


def test_validate_names_an_offset_that_is_not_a_number():
    st = ledger()
    st["profile"]["utc_offset"] = "2"
    assert cme.shape_problems(st) == ["profile.utc_offset is str, not int or float or null"]
