# SPDX-License-Identifier: MIT
"""The fact-gap pass (issue #205): once per ledger, with flashcards on and fact misses going to
cards (config.spacing.fact_misses_to_cards, #196), the open gaps that are fact-only by their coding
go through the backfill's route (`backfill --gaps`, the author, the checker, `finish-backfill`):
their cards are released and the gaps they carry are closed (`closed_by` cards). An uncoded or
mixed gap stays open. The next `close` lists the gaps closed once, and never again."""

import json
import os
import shutil
from pathlib import Path

import examples
from conftest import ROUND
from examples import cme
from test_backfill import TODAY, Backfill, cards_for, sess

FACT_ONLY = {"G0001", "G0003", "G0006"}


def error(category="knowledge", knowledge_type="missing"):
    e = {"element": "…", "category": category, "severity": "important"}
    if knowledge_type:
        e["knowledge_type"] = knowledge_type
    return e


def coded(*errors):
    return {"coding": {"errors": list(errors)}}


def gap(gid, topic, date, source=("graded",), **more):
    return dict(
        {
            "id": gid,
            "topic": topic,
            "gap": "Gap %s: the point missed" % gid,
            "self": None,
            "source": list(source),
            "date": date,
            "opened": date,
        },
        **more,
    )


def mixed_ledger(switch=True):
    """A ledger with mixed gaps: three fact-only (G0001, G0003, G0006), the others not."""
    st = examples.load_ledger("mid_curriculum")
    st["sessions"] = [
        sess(
            "S0001",
            "2026-10-05",
            # fact miss, decision right: G0001 is fact-only
            dict({"type": "focused", "topic": "HEME-04", "mastery": 3}, **coded(error())),
            # misapplied knowledge: a reasoning miss
            dict(
                {"type": "focused", "topic": "GI-02", "mastery": 3},
                **coded(error(knowledge_type="misapplied")),
            ),
            # a fact miss with the decision wrong: G0003 is fact-only too (#228)
            dict(
                {"type": "mcq", "topic": "CARD-05", "mastery": 1, "correct": False},
                **coded(error(knowledge_type="numeric")),
            ),
            # missed and never coded
            dict({"type": "focused", "topic": "RENAL-03", "mastery": 2}, **coded()),
            # a fact miss and a synthesis error on one item
            dict(
                {"type": "focused", "topic": "ID-09", "mastery": 3},
                **coded(error(), error(category="synthesis", knowledge_type=None)),
            ),
        ),
        sess(
            "S0002",
            "2026-10-07",
            # outdated knowledge, decision right: G0006 is fact-only
            dict(
                {"type": "focused", "topic": "ENDO-06", "mastery": 4},
                **coded(error(knowledge_type="outdated")),
            ),
            # a fact miss, but the gap also holds a confident error
            dict({"type": "focused", "topic": "PULM-04", "mastery": 3}, **coded(error())),
        ),
    ]
    st["previous"] = []
    st["gaps"] = [
        gap("G0001", "HEME-04", "2026-10-05"),
        gap("G0002", "GI-02", "2026-10-05"),
        gap("G0003", "CARD-05", "2026-10-05"),
        gap("G0004", "RENAL-03", "2026-10-05"),
        gap("G0005", "ID-09", "2026-10-05"),
        gap("G0006", "ENDO-06", "2026-10-07"),
        gap("G0007", "PULM-04", "2026-10-07", source=("graded", "misconception")),
        gap("G0008", "NEURO-03", "2026-10-07", source=("self",), self="I am shaky on this"),
    ]
    st["config"]["spacing"] = {"fact_misses_to_cards": switch}
    return st


def open_ids(st):
    return {g["id"] for g in st["gaps"]}


# ---- which gaps are fact-only


def test_only_gaps_coded_with_fact_misses_alone_are_fact_only():
    # the main decision right or wrong (#228): as a round's fact-only miss opens no gap
    found = cme.fact_only_gaps(mixed_ledger())
    assert {g["id"] for g, _ in found} == FACT_ONLY
    assert all(len(missed) == 1 for _, missed in found)


def test_a_later_reasoning_miss_on_the_topic_takes_the_gap_out():
    st = mixed_ledger()
    st["sessions"].append(
        sess(
            "S0003",
            "2026-10-09",
            dict(
                {"type": "focused", "topic": "HEME-04", "mastery": 2}, **coded(error("synthesis"))
            ),
        )
    )
    st["gaps"][0]["date"] = "2026-10-09"  # the gap was written again by that round
    assert {g["id"] for g, _ in cme.fact_only_gaps(st)} == {"G0003", "G0006"}


def test_the_pass_waits_only_with_flashcards_on_the_switch_on_and_not_yet_run():
    assert cme.fact_gap_pass_waiting(mixed_ledger()) == 3
    assert cme.fact_gap_pass_waiting(mixed_ledger(switch=False)) == 0
    off = mixed_ledger()
    off["config"].update(
        flashcards=False, set_by_learner=list(off["config"]["set_by_learner"]) + ["flashcards"]
    )
    assert cme.fact_gap_pass_waiting(off) == 0
    done = dict(mixed_ledger(), fact_gap_pass={"date": TODAY, "closed": []})
    assert cme.fact_gap_pass_waiting(done) == 0


# ---- the pass, end to end


def test_the_pass_closes_only_the_fact_only_gaps_and_runs_once(tmp_path):
    w = Backfill(tmp_path).setup(st=mixed_ledger())
    out = w.backfill("--gaps")
    assert out["ready"] is True and out["gaps"] == 3 and out["items"] == 3 and out["author"]
    plan = w.plan()
    assert plan["kind"] == "fact_gaps"
    assert {i["gap_id"] for i in plan["items"]} == FACT_ONLY
    assert {(i["session"], i["topic"]) for i in plan["items"]} == {
        ("S0001", "HEME-04"),
        ("S0001", "CARD-05"),
        ("S0002", "ENDO-06"),
    }
    w.write_cards(cards_for(plan))
    lint = w.run("--today", TODAY, "backfill", "--work", w.path, "--lint")
    assert json.loads(lint.stdout)["ok"] is True
    out = w.finish()
    assert out["gaps_closed"] == 3 and out["cards"]["released"] == 3
    ledger = w.read_json("publish", "data", "state.json")
    assert open_ids(ledger) == {"G0002", "G0004", "G0005", "G0007", "G0008"}
    closed = [r for r in ledger["resolved"] if r.get("closed_by") == "cards"]
    assert {r["id"] for r in closed} == FACT_ONLY
    assert all(r["reason"] == "carried by cards" and r["resolved"] == TODAY for r in closed)
    made = ledger["fact_gap_pass"]
    assert {g["id"] for g in made["closed"]} == FACT_ONLY and made["shown"] is None
    assert made["cards"] == 3 and made["kept"] == 0
    assert all(sids == ["backfill-gaps"] for sids in ledger["card_facts"].values())
    anki = Path(out["anki"]).read_text(encoding="utf-8")
    assert out["anki"].endswith("clinical-cme-cards-backfill-gaps.txt")
    assert anki.count("clinical-cme::gap") == 3
    # the progress review lists them apart: carried by cards, not learned by a retest
    s = w.run_json("--today", TODAY, "stats", "--work", w.path)
    assert {g["id"] for g in s["gaps_closed_by_cards"]} == FACT_ONLY
    assert not FACT_ONLY & {g.get("id") for g in s["gaps_resolved"]}
    # run again in the same job: the same result
    again = w.finish()
    assert again["gaps_closed"] == 3
    ledger2 = w.read_json("publish", "data", "state.json")
    assert open_ids(ledger2) == open_ids(ledger) and ledger2["resolved"] == ledger["resolved"]
    assert {g["id"] for g in ledger2["fact_gap_pass"]["closed"]} == FACT_ONLY
    # a new job on the store as saved: never again
    w.publish()
    shutil.rmtree(w.p("backfill"))
    w.run_json("--today", TODAY, "open", "--work", w.path, "--store", w.store())
    out = w.backfill("--gaps")
    assert out["backfill"] is False and out["why"] == "done"
    w.write("backfill/plan.json", plan)
    w.write_cards(cards_for(plan, start=5))
    r = w.run("--today", TODAY, "finish-backfill", "--work", w.path, ok=False)
    assert r.returncode == 2 and "adds nothing" in r.stdout
    # the ordinary backfill is a pass of its own: it may still run
    assert w.backfill()["backfill"] is True


def test_a_gap_whose_item_got_no_verified_card_stays_open(tmp_path):
    w = Backfill(tmp_path).setup(st=mixed_ledger())
    w.backfill("--gaps")
    plan = w.plan()
    heme = next(i for i in plan["items"] if i["gap_id"] == "G0001")
    w.write_cards(cards_for(dict(plan, items=[heme])))
    out = w.finish()
    assert out["gaps_closed"] == 1 and any("stay open" in x for x in out["warnings"])
    ledger = w.read_json("publish", "data", "state.json")
    assert "G0006" in open_ids(ledger) and "G0001" not in open_ids(ledger)
    assert ledger["fact_gap_pass"]["kept"] == 2


def test_a_gap_carried_by_a_card_its_round_released_closes_without_the_author(tmp_path):
    w = Backfill(tmp_path).setup(st=mixed_ledger())
    for sid, topic in (("S0001", ("HEME-04", "CARD-05")), ("S0002", ("ENDO-06",))):
        path = w.store("data", "sessions", "%s.json" % sid)
        doc = json.loads(Path(path).read_text())
        doc["cards"] = [
            {"fact": "x-%s-%s/y" % (sid.lower(), t.lower()), "topic": t, "from_gap": True}
            for t in topic
        ]
        Path(path).write_text(json.dumps(doc))
    out = w.backfill("--gaps")
    assert out["author"] is False and out["items"] == 0 and out["gaps"] == 3
    out = w.finish()
    assert out["gaps_closed"] == 3 and out["cards"]["released"] == 0
    assert open_ids(w.read_json("publish", "data", "state.json")).isdisjoint(FACT_ONLY)


def test_not_with_the_switch_off_or_flashcards_off(tmp_path):
    w = Backfill(tmp_path / "a").setup(st=mixed_ledger(switch=False))
    out = w.backfill("--gaps")
    assert out["backfill"] is False and out["why"] == "fact_misses_off"
    assert not os.path.exists(w.p("backfill"))
    st = mixed_ledger()
    st["config"].update(
        flashcards=False, set_by_learner=list(st["config"]["set_by_learner"]) + ["flashcards"]
    )
    w = Backfill(tmp_path / "b").setup(st=st)
    assert w.backfill("--gaps")["why"] == "flashcards_off"


def test_with_no_session_document_the_gaps_stay_open_and_the_pass_is_over(tmp_path):
    w = Backfill(tmp_path).setup(st=mixed_ledger(), docs=False)
    out = w.backfill("--gaps")
    assert out["ready"] is False and len(out["read"]) == 2
    out = w.backfill("--gaps", "--read")
    assert out["backfill"] is False and out["why"] == "nothing_eligible"
    ledger = w.read_json("publish", "data", "state.json")
    assert open_ids(ledger) >= FACT_ONLY
    assert ledger["fact_gap_pass"]["closed"] == [] and ledger["fact_gap_pass"]["kept"] == 3


# ---- the list, shown once at the next close


def test_the_gaps_closed_are_listed_at_the_next_close_once(tmp_path):
    w = Backfill(tmp_path)
    w.init(today="2026-11-01")
    st = w.read_ledger()
    st["fact_gap_pass"] = {
        "date": "2026-11-01",
        "job": "j",
        "cards": 1,
        "closed": [dict(gap("G0001", "HEME-04", "2026-10-05"), label="Anaemia")],
        "kept": 0,
        "shown": None,
    }
    w.write_ledger(st)
    w.save_round("2026-11-02")
    out = w.close_round("2026-11-02")
    shown = out["fact_gaps_closed"]
    assert shown["gaps"] == [
        {
            "id": "G0001",
            "topic": "HEME-04",
            "label": "Anaemia",
            "gap": "Gap G0001: the point missed",
        }
    ]
    assert "1 open gap" in shown["say"]
    # the same close run again (after a correction) says it again
    assert w.close_round("2026-11-02")["fact_gaps_closed"] == shown
    w.publish()
    assert w.read_ledger()["fact_gap_pass"]["shown"] == "S0001"
    # the next round: never again
    w.forget_job()
    w.save_round("2026-11-05", dict(ROUND, log_id="S0002"))
    assert "fact_gaps_closed" not in w.close_round("2026-11-05")
    assert w.read_ledger()["fact_gap_pass"]["shown"] == "S0001"
