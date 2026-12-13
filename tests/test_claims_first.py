# SPDX-License-Identifier: MIT
"""The setting `claims_first` (issue #398, spec #394): off by default, read through one
accessor, settable by `settings`, accepted by `validate` either way, and with it off every
example ledger plans as before."""

import json

import pytest

import examples
from examples import LEDGERS, cme
from test_evidence_depth import DAY, Played


def test_a_ledger_without_the_key_loads_as_false():
    st = examples.load_ledger("mid_curriculum", raw=True)
    assert "claims_first" not in st["config"]
    st = cme.make_current(st)
    assert st["config"]["claims_first"] is False and cme.claims_first(st) is False
    assert cme.DEFAULT_CONFIG["claims_first"] is False


@pytest.mark.parametrize("value,on", [(None, False), (False, False), (True, True)])
def test_the_accessor_reads_null_and_false_as_off(value, on):
    st = examples.load_ledger("mid_curriculum", raw=True)
    st["config"]["claims_first"] = value
    assert cme.claims_first(cme.make_current(st)) is on


@pytest.mark.parametrize("value", [True, False])
def test_validate_accepts_both_values(value, tmp_path, capsys):
    st = examples.load_ledger("mid_curriculum", raw=True)
    st["config"]["claims_first"] = value
    path = tmp_path / "state.json"
    path.write_text(json.dumps(st), encoding="utf-8")
    assert cme.main(["validate", str(path)]) == 0, capsys.readouterr().out


def test_validate_refuses_a_value_that_is_not_true_or_false(tmp_path, capsys):
    st = examples.load_ledger("mid_curriculum", raw=True)
    st["config"]["claims_first"] = "yes"
    path = tmp_path / "state.json"
    path.write_text(json.dumps(st), encoding="utf-8")
    assert cme.main(["validate", str(path)]) != 0
    assert "config.claims_first" in capsys.readouterr().out


@pytest.mark.parametrize("name", list(LEDGERS))
def test_with_it_false_every_example_ledgers_plan_is_unchanged(name):
    st = examples.load_ledger(name)
    st["config"]["claims_first"] = False
    with open(examples.expected_path(name, "plan"), encoding="utf-8") as fh:
        assert examples.play(name, st)["plan"] == json.load(fh)


def test_settings_sets_it_and_refuses_anything_but_true_or_false(tmp_path):
    w = Played(tmp_path).setup()
    w.check().finish()
    w.publish()
    w.forget_job()
    w.open(today=DAY)
    out = w.run_json(
        "--today", DAY, "settings", "--work", w.path, "--config", '{"claims_first": true}'
    )
    assert out["config"]["claims_first"] is True
    assert out["prepared"]["kept"] is False and out["prepared"]["changed"] == ["claims_first"]
    assert w.read_json("publish", "data", "state.json")["config"]["claims_first"] is True
    r = w.run("settings", "--work", w.path, "--config", '{"claims_first": "yes"}', ok=False)
    assert "config.claims_first must be true or false" in r.stdout
