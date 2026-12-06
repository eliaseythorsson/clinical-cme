"""The builder of the example ledgers (tests/fixtures/ledgers/build.py, issue #161) still runs on
today's engine: it builds every example the same way each time, and without names it leaves the
frozen ledgers alone. The era ledgers (`--era`) need the git history of old commits, which a
shallow clone lacks, and are not built here."""

import filecmp
import os
import shutil

import examples
from conftest import on_base, run_script
from examples import cme

BUILD = os.path.join(examples.LEDGERS_DIR, "build.py")
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def build(*args):
    r = run_script(BUILD, args, env=ENV)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def files(root):
    return sorted(
        os.path.relpath(os.path.join(d, f), root) for d, _, fs in os.walk(root) for f in fs
    )


def assert_same_tree(a, b):
    assert files(a) == files(b)
    _, mismatch, errors = filecmp.cmpfiles(a, b, files(a), shallow=False)
    assert mismatch == [] and errors == []


def test_every_example_is_built_the_same_way_twice(tmp_path, capsys):
    first, second = str(tmp_path / "first"), str(tmp_path / "second")
    out = build("--out", first)
    build("--out", second)
    assert [line.split(":")[0] for line in out.splitlines()] == [
        "built %s" % n for n in examples.LEDGERS
    ]
    assert_same_tree(first, second)
    assert files(first) == sorted(
        [os.path.join(n, "ledger.json") for n in examples.LEDGERS]
        + [os.path.join("stale_prepared", "prepared.json")]
    )
    for name in examples.LEDGERS:
        ledger = os.path.join(first, name, "ledger.json")
        assert cme.main(["validate", ledger]) == 0, capsys.readouterr().out
        st = cme.load_json(ledger)
        assert st["profile"]["display_name"] == "Example learner"
        # a rebuilt ledger differs from the frozen one, so its expected output would too; but its
        # scripted round must still be one the engine takes without warnings, as tests/test_examples.py
        # checks for the committed ledgers. Not for `unreflected`: examples.play reflects its waiting
        # round from the `_round` that the frozen (5.0) ledger keeps and today's engine no longer writes
        if st["unreflected"] is not None:
            assert (
                st["unreflected"] == st["sessions"][-1]["id"]
                and st["sessions"][-1]["reflection"] is None
            )
            continue
        # played on the base spacing it was built on (build.py): under Wide the rebuilt
        # mid_curriculum's case asks for an untested CARD topic, which the scripted author lacks
        applied = examples.play(name, on_base(cme.make_current(st)))["applied"]
        assert applied["record"]["warnings"] == [] and applied["reflect"]["warnings"] == [], name
    st = cme.load_json(os.path.join(first, "stale_prepared", "ledger.json"))
    prepared = cme.load_json(os.path.join(first, "stale_prepared", "prepared.json"))
    assert prepared["made"] == examples.PREPARED_MADE
    assert prepared["gen"] == st["gen"] and prepared["session_id"] == st["next_id"]


def test_without_names_the_frozen_ledgers_are_left_alone(tmp_path):
    copy = str(tmp_path / "ledgers")
    shutil.copytree(
        examples.LEDGERS_DIR, copy, ignore=shutil.ignore_patterns("__pycache__", "*.py")
    )
    out = build("--out", copy)
    assert out.strip() == "every example ledger is built already; name one to build it again"
    # nothing was written: the copy holds the same files, and each ledger is still the committed one
    assert files(copy) == [
        f for f in files(examples.LEDGERS_DIR) if not f.endswith(".py") and "__pycache__" not in f
    ]
    for name in examples.LEDGERS:
        for f in ("ledger.json", "prepared.json"):
            committed = os.path.join(examples.LEDGERS_DIR, name, f)
            if os.path.exists(committed):
                assert filecmp.cmp(committed, os.path.join(copy, name, f), shallow=False)
