# SPDX-License-Identifier: MIT
"""The scheduler simulation (sim/schedule_sim.py, issue #195): the engine's own planning and
recording over many rounds with a scripted learner, no LLM. A tiny run here: deterministic under a
seed, the four measures in the record, S0 with no card pull-backs, a replay from a synthetic
example ledger, and a strategy's config reaching the engine's spacing policy."""

import importlib.util
import json
import os

import pytest

from conftest import ROOT

LEDGER = os.path.join(ROOT, "tests", "fixtures", "ledgers", "mid_curriculum", "ledger.json")


@pytest.fixture(scope="module")
def sim():
    spec = importlib.util.spec_from_file_location(
        "schedule_sim", os.path.join(ROOT, "sim", "schedule_sim.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tiny_run_is_deterministic_and_has_the_measures(sim, tmp_path):
    argv = ["--seeds", "1-2", "--weeks", "6", "--learner", "synthetic", "--learner", "replay"]
    argv += ["--ledger", LEDGER]
    first = sim.main(argv + ["--out", str(tmp_path / "a")])
    second = sim.main(argv + ["--out", str(tmp_path / "b")])
    assert (tmp_path / "a" / "results.json").read_bytes() == (
        tmp_path / "b" / "results.json"
    ).read_bytes()
    assert (tmp_path / "a" / "summary.md").read_text().startswith("# Scheduler simulation")
    assert first == second
    assert [(r["strategy"], r["learner"]) for r in first["records"]] == [
        ("S0", "synthetic"),
        ("S0", "replay"),
    ]
    for rec in first["records"]:
        m = rec["measures"]
        assert rec["seeds"] == [1, 2] and len(rec["runs"]) == 2
        assert 0 <= m["same_subtopic_8w_share"] <= 1
        assert m["subtopics_tested"] > 0
        assert m["blueprint_touched_3_months"] is None  # six weeks: not reached
        assert m["cards_per_week"] > 0
        assert m["card_pullbacks"] == 0  # today's rules never pull a topic forward
        for run in rec["runs"]:
            assert run["rounds"] == 6 and run["items"] > 0
    json.loads((tmp_path / "a" / "results.json").read_text())


def test_seeds_differ(sim):
    s0 = sim.load_strategy("S0")
    a = sim.run_one(s0, "synthetic", 1, 8)
    b = sim.run_one(s0, "synthetic", 2, 8)
    assert a != b


def test_blueprint_touched_by_three_months(sim):
    run = sim.run_one(sim.load_strategy("S0"), "synthetic", 3, 13)
    share = run["blueprint_touched"]["3_months"]
    assert 0 < share < 1 and run["blueprint_touched"]["12_months"] is None


def test_strategy_config_reaches_the_spacing_policy(sim, tmp_path):
    path = tmp_path / "long.json"
    path.write_text(
        json.dumps(
            {
                "name": "LONG",
                "config": {
                    "intervals_days": [14, 30, 60, 120, 240, 365],
                    "spacing": {"min_return_days": 14, "block_length": 6},
                },
            }
        )
    )
    strategy = sim.load_strategy(str(path))
    st, _ = sim.synthetic_ledger()
    sim.apply_strategy(st, strategy)
    policy = sim.cme.spacing_policy(st)
    assert policy.intervals_days[0] == 14 and policy.min_return_days == 14
    assert policy.block_length == 6
    long_run = sim.run_one(strategy, "synthetic", 1, 12)
    base = sim.run_one(sim.load_strategy("S0"), "synthetic", 1, 12)
    assert long_run["same_subtopic_8w"]["returns"] <= base["same_subtopic_8w"]["returns"]


def test_a_strategy_with_a_bad_spacing_field_is_refused(sim, tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"name": "BAD", "config": {"spacing": {"no_such": 1}}}))
    with pytest.raises(SystemExit):
        sim.load_strategy(str(path))


def test_a_round_keeps_to_its_card_budget(sim):
    played = [
        ("A", "A-1", 4, 0.8, None, 4),
        ("B", "B-1", 2, 0.3, "missing", 3),
        ("C", "C-1", 3, 0.5, None, 2),
    ]
    held = sim.within_budget(played, 4)
    assert [p[5] for p in held] == [1, 3, 0]  # the gap item first
    assert sim.within_budget(played, None) == played
    strategy = {"name": "FEW", "label": "FEW", "note": "", "config": {"cards_per_round": 2}}
    run = sim.run_one(strategy, "synthetic", 1, 8)
    assert run["cards_per_round"] == 2 and run["cards_released"] <= 2 * 8


def test_same_disease_back_is_measured_beside_the_subtopic(sim):
    run = sim.run_one(sim.load_strategy("S0"), "synthetic", 1, 20)
    sub, dis = run["same_subtopic_8w"], run["same_disease_8w"]
    assert dis["diseases_tested"] <= sub["subtopics_tested"]
    assert dis["returns"] >= sub["returns"]  # a sub-topic's return is its disease's return too


STRATEGY_FILES = sorted(
    f[:-5] for f in os.listdir(os.path.join(ROOT, "sim", "strategies")) if f.endswith(".json")
)


def test_the_nine_strategies_of_191_are_there():
    assert ["S%d" % i for i in range(9)] == STRATEGY_FILES


@pytest.mark.parametrize("name", STRATEGY_FILES)
def test_each_strategy_file_validates_and_runs_four_weeks(sim, name):
    strategy = sim.load_strategy(name)
    assert strategy["name"] == name and strategy["label"] and strategy["note"]
    st, _ = sim.synthetic_ledger()
    sim.apply_strategy(st, strategy)
    assert sim.cme.spacing_problems(st["config"].get("spacing") or {}) == []
    policy = sim.cme.spacing_policy(st)
    if "intervals_days" in strategy["config"]:
        assert list(policy.intervals_days) == strategy["config"]["intervals_days"]
    for field, value in (strategy["config"].get("spacing") or {}).items():
        got = getattr(policy, field)
        want = tuple(value.items()) if isinstance(value, dict) else value
        assert got == want, field  # every field the file names reaches the policy
    run = sim.run_one(strategy, "synthetic", 1, 4)
    assert run["rounds"] == 4 and run["items"] > 0
    assert run["retention"]["known_tested"] is not None


def test_a_fact_only_miss_opens_no_gap_when_the_strategy_says_so(sim):
    s1 = sim.load_strategy("S1")
    assert s1["sim"] == {"fact_only_gaps": False}
    assert sim.load_strategy("S0")["sim"] == {}
    with_gaps = sim.run_one(dict(s1, sim={}), "synthetic", 1, 16)
    without = sim.run_one(s1, "synthetic", 1, 16)
    assert with_gaps != without


def test_a_strategy_with_an_unknown_sim_key_is_refused(sim, tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"name": "BAD", "config": {}, "sim": {"no_such": 1}}))
    with pytest.raises(SystemExit):
        sim.load_strategy(str(path))
