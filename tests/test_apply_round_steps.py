"""What applying a round does in the cases the example rounds do not reach (issue #165): written
before apply_round was broken into named steps, so that each step keeps what the whole did. Each
test applies a scripted round of an example ledger with one thing added."""

import copy
import datetime as dt

import pytest

import examples
from conftest import on_base
from examples import cme

NAME = "mid_curriculum"
DAY = examples.today_of(NAME)


def scripted():
    """The example ledger and the scripted round for its plan, not yet applied."""
    st = on_base(examples.load_ledger(NAME))
    rnd = examples.round_for(st, cme.plan_round(st, examples.plan_options(), DAY))
    return st, rnd


def applied(st, rnd, **kw):
    return cme.apply_round(st, copy.deepcopy(rnd), DAY, **kw)


def untested(st, rnd):
    """A topic of the ledger the round does not test."""
    tested = {it["topic"] for it in rnd["items"]}
    return next(t for t in st["topics"] if t not in tested)


# ---- what the round says, read before anything is applied


def test_a_resolved_note_given_as_a_topic_alone_touches_the_topic_and_resolves_nothing():
    st, rnd = scripted()
    tid = untested(st, rnd)
    rnd["resolved"] = [tid]
    before = [r for r in st["resolved"] if r.get("topic") == tid]
    entry, *_ = applied(st, rnd)
    assert entry["undo"]["topics"][tid] == {}
    assert [r for r in st["resolved"] if r.get("topic") == tid] == before


def test_a_note_on_a_tested_topic_without_a_gap_is_resolved_as_partial():
    st, rnd = scripted()
    tid = rnd["items"][-1]["topic"]
    rnd["resolved"] = [{"topic": tid, "note": "now clear on the dose"}]
    applied(st, rnd)
    assert st["resolved"][-1] == {
        "topic": tid,
        "note": "now clear on the dose",
        "resolved": cme.iso(DAY),
        "partial": True,
    }


def test_a_stop_needs_a_topic():
    st, rnd = scripted()
    rnd["stops"] = [{"item": "Case"}]
    with pytest.raises(cme.CmeError, match="each stop needs 'topic'"):
        applied(st, rnd)


def test_a_stop_given_as_a_topic_alone_sends_it_to_the_longest_interval():
    st, rnd = scripted()
    tid = rnd["items"][-1]["topic"]
    rnd["stops"] = [tid]
    _, summary, *_ = applied(st, rnd)
    intervals = list(cme.spacing_policy(st).intervals_days)
    assert summary[tid]["stopped"] is True and summary[tid]["interval_days"] == intervals[-1]
    assert st["topics"][tid]["stopped"] == cme.iso(DAY)
    assert st["sessions"][-1]["stops"] == [{"topic": tid}]


def test_a_comfort_that_is_not_a_number_is_not_recorded():
    st, rnd = scripted()
    tid = rnd["items"][0]["topic"]
    rnd["reflection"] = {"topic_comfort": {tid: "fairly"}}
    _, summary, *_ = applied(st, rnd)
    assert summary[tid]["comfort"] is None and st["topics"][tid]["comfort"] is None


# ---- topics the round writes on without testing them


def test_a_self_reported_gap_on_an_untested_topic_brings_it_back_within_a_week():
    st, rnd = scripted()
    tid = untested(st, rnd)
    st["topics"][tid]["due"] = cme.iso(DAY + dt.timedelta(days=60))
    rnd["reflection"] = {
        "self_gaps": [{"topic": tid, "gap": "unsure of the work-up", "source": "self"}]
    }
    _, summary, *_ = applied(st, rnd)
    week = cme.iso(DAY + dt.timedelta(days=7))
    assert summary[tid] == {"self_reported_only": True, "due": week}
    assert st["topics"][tid]["due"] == week
    g = next(g for g in st["gaps"] if g["topic"] == tid)
    assert g["self"] == "unsure of the work-up" and g["source"] == ["self"]


def test_a_self_reported_gap_keeps_a_due_date_already_sooner_than_a_week():
    st, rnd = scripted()
    tid = untested(st, rnd)
    soon = cme.iso(DAY + dt.timedelta(days=2))
    st["topics"][tid]["due"] = soon
    rnd["reflection"] = {"self_gaps": [{"topic": tid, "gap": "unsure", "source": "self"}]}
    _, summary, *_ = applied(st, rnd)
    assert summary[tid]["due"] == soon and st["topics"][tid]["due"] == soon


def test_a_stop_on_a_topic_the_round_only_writes_a_gap_on_goes_to_the_longest_interval():
    st, rnd = scripted()
    tid = untested(st, rnd)
    rnd["gaps"] = [{"topic": tid, "gap": "a transfer gap", "source": "transfer"}]
    rnd["stops"] = [{"topic": tid, "date": cme.iso(DAY), "item": "Case"}]
    entry, summary, _, _, changes = applied(st, rnd)
    intervals = list(cme.spacing_policy(st).intervals_days)
    t = st["topics"][tid]
    assert t["step"] == len(intervals) - 1 and t["stopped"] == cme.iso(DAY)
    assert t["due"] == cme.iso(DAY + dt.timedelta(days=intervals[-1]))
    assert summary[tid]["stopped"] is True and summary[tid]["gap_closed_by_learner"] is True
    # the gap the round opened is closed by the stop at once
    assert not any(g["topic"] == tid for g in st["gaps"])
    assert entry["learner_closed_gaps"][-1]["topic"] == tid and changes[-1]["stop"] is True


# ---- gaps


def test_a_note_with_a_new_gap_is_resolved_as_partial():
    st, rnd = scripted()
    tid = rnd["items"][1]["topic"]
    rnd["gaps"] = [{"topic": tid, "gap": "missed the threshold"}]
    rnd["resolved"] = [{"topic": tid, "note": "the rest is clear"}]
    applied(st, rnd)
    assert st["resolved"][-1] == {
        "topic": tid,
        "note": "the rest is clear",
        "resolved": cme.iso(DAY),
        "partial": True,
    }


def test_an_open_gap_retested_and_missed_stays_open_and_its_note_is_partial():
    st, rnd = scripted()
    case = next(it for it in rnd["items"] if it.get("retests"))
    case["mastery"] = 2
    rnd["resolved"] = [{"topic": case["topic"], "note": "partly clearer"}]
    _, summary, *_ = applied(st, rnd)
    g = next(g for g in st["gaps"] if g["topic"] == case["topic"])
    assert g["last_retested"] == cme.iso(DAY)
    assert summary[case["topic"]]["gap_retested"] is True
    assert "gap_resolved" not in summary[case["topic"]]
    assert st["resolved"][-1] == {
        "topic": case["topic"],
        "note": "partly clearer",
        "resolved": cme.iso(DAY),
        "partial": True,
    }


def test_a_closure_already_made_elsewhere_is_kept_as_it_was():
    st, rnd = scripted()
    rnd["learner_closed_gaps"] = [{"gap": "G0099", "topic": "GONE-01", "again": True, "stop": True}]
    entry, _, _, _, changes = applied(st, rnd)
    assert entry["learner_closed_gaps"] == [{"id": "G0099", "topic": "GONE-01", "stop": True}]
    assert changes == []


def test_a_closure_again_on_a_gap_its_retest_closed_is_dropped():
    st, rnd = scripted()
    case = next(it for it in rnd["items"] if it.get("retests"))
    case.update(mastery=5, confidence="sure")
    gid = cme.number_gaps(st) and next(g["id"] for g in st["gaps"] if g["topic"] == case["topic"])
    rnd["learner_closed_gaps"] = [{"gap": gid, "again": True}]
    entry, summary, _, _, changes = applied(st, rnd)
    assert summary[case["topic"]].get("gap_resolved") is True
    assert "learner_closed_gaps" not in entry and changes == []


def missed_retest(rnd):
    """The round with its retest of the open gap missed: the gap stays open."""
    next(it for it in rnd["items"] if it.get("retests"))["mastery"] = 2
    return rnd


def test_a_closure_again_still_open_is_closed_without_a_new_change():
    st, rnd = scripted()
    rnd = missed_retest(rnd)
    tid = next(g["topic"] for g in st["gaps"])
    rnd["learner_closed_gaps"] = [{"gap": tid, "again": True}]
    entry, summary, _, _, changes = applied(st, rnd)
    assert entry["learner_closed_gaps"][0]["topic"] == tid
    assert "gap_closed_by_learner" not in summary.get(tid, {}) and changes == []


def test_a_stop_said_again_closes_its_gaps_without_a_new_change():
    st, rnd = scripted()
    rnd = missed_retest(rnd)
    tid = next(g["topic"] for g in st["gaps"])
    rnd["stops"] = [{"topic": tid, "again": True}]
    entry, _, _, _, changes = applied(st, rnd)
    assert entry["learner_closed_gaps"][0] == {
        "id": entry["learner_closed_gaps"][0]["id"],
        "topic": tid,
        "stop": True,
    }
    assert changes == []


# ---- time


def test_stamps_that_measure_nothing_leave_the_round_s_own_times():
    st, rnd = scripted()
    rnd.pop("minutes", None)
    rnd["stamps"] = [{"what": "nothing to measure"}]
    rnd["started_at"], rnd["ended_at"] = "2026-10-28T10:00:00Z", "2026-10-28T10:40:00Z"
    entry, *_ = applied(st, rnd)
    assert entry["minutes"] == 40 and "timing" not in entry


# ---- errata


def test_an_erratum_needs_what_it_corrects_and_the_correction():
    st, rnd = scripted()
    rnd["errata"] = [{"corrects": "S0003"}]
    with pytest.raises(cme.CmeError, match="each erratum needs"):
        applied(st, rnd)


def test_an_erratum_is_numbered_and_logged_once_when_the_round_is_applied_again():
    st, rnd = scripted()
    st["errata"] = [{"id": "E0004", "corrects": "S0001", "correction": "old", "logged_in": "S0002"}]
    err = {"corrects": "S0003", "correction": "the dose was wrong"}
    rnd["errata"] = [err, dict(err, correction="and the interval")]
    entry, _, _, ids, _ = applied(st, rnd)
    assert ids == ["E0005", "E0006"] and entry["errata"] == ids
    e = st["errata"][1]
    assert (e["found"], e["logged_in"]) == (cme.iso(DAY), entry["id"])
    # applied again (the session taken out first): the same errata are found, not logged twice
    st["sessions"].pop()
    rnd2 = dict(rnd, log_id=entry["id"])
    _, _, _, ids2, _ = applied(st, rnd2)
    assert ids2 == ids and len(st["errata"]) == 3


def test_pending_errata_logged_all_moves_every_one_and_names_a_missing_one():
    st, rnd = scripted()
    st["pending_errata"] = [{"id": "E0001", "note": "a"}, {"id": "E0002", "note": "b"}]
    rnd["pending_errata_logged"] = "all"
    entry, _, warnings, ids, _ = applied(st, rnd)
    assert ids == ["E0001", "E0002"] and st["pending_errata"] == []
    assert [e["logged_in"] for e in st["errata"]] == [entry["id"]] * 2
    assert not any("pending erratum" in w for w in warnings)


def test_a_pending_erratum_already_logged_by_this_round_counts_and_an_unknown_one_warns():
    st, rnd = scripted()
    sid = rnd["log_id"]
    st["errata"] = [{"id": "E0001", "corrects": "S0001", "correction": "x", "logged_in": sid}]
    rnd["pending_errata_logged"] = ["E0001", "E0009"]
    entry, _, warnings, ids, _ = applied(st, rnd)
    assert ids == ["E0001"] and entry["errata"] == ["E0001"]
    assert "pending erratum E0009 not found" in warnings
