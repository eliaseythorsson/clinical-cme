# SPDX-License-Identifier: MIT
"""How maintain.py's commands refuse: one JSON line and exit 2, as the engine's (its docstring),
never a traceback or an `ok` for nothing done. The monthly job runs unattended on these."""

import json
import os

import pytest

from conftest import MAINTAIN, run_script


def refused(tmp_path, *args):
    r = run_script(MAINTAIN, list(args), cwd=str(tmp_path))
    assert r.returncode == 2, r.stdout + r.stderr
    out = json.loads(r.stdout)
    assert out["ok"] is False
    return out["error"]


@pytest.fixture
def files(tmp_path):
    (tmp_path / "bad.json").write_text("{bad")
    (tmp_path / "list.json").write_text("[1]")
    (tmp_path / "empty.jsonl").write_text("")
    return tmp_path


@pytest.mark.parametrize("name", ["none.json", "bad.json", "list.json"])
def test_monthly_papers_names_a_file_it_cannot_read(files, name):
    p = str(files / name)
    assert name in refused(files, "monthly-papers", "--ledger", p, "--targets", str(files / "t"))
    assert not (files / "t").exists()
    papers = ("--papers", str(files / "p"), "--searched", "0")
    found = ("--found", str(files / "empty.jsonl"))
    assert name in refused(files, "monthly-papers", *found, "--targets", p, *papers)


def test_a_file_that_cannot_be_read_or_written_is_named(files):
    out = str(files / "nowhere" / "x.json")
    assert "none.md" in refused(files, "blueprint-md", str(files / "none.md"), "--out", out)
    (files / "ok.md").write_text("## A. Hearts (weight: high)\n\n- CARD-01  Widgets\n")
    assert "nowhere" in refused(files, "blueprint-md", str(files / "ok.md"), "--out", out)


def test_a_markdown_file_with_no_area_is_no_blueprint(files):
    """A file of another shape was written out as an empty blueprint, `ok`."""
    out = files / "out.json"
    out.write_text("kept")
    (files / "notes.md").write_text("# Notes\n\n- a line\n")
    said = refused(files, "blueprint-md", str(files / "notes.md"), "--out", str(out))
    assert "notes.md" in said and out.read_text() == "kept"


def test_a_records_file_that_is_no_object_is_refused(files):
    p = str(files / "list.json")
    for args in (
        ["--validate"],
        ["--list", str(files / "l")],
        ["--results", "editions_results_1.md"],
    ):
        assert "list.json" in refused(files, "central-checks", "--file", p, *args)
    assert not os.path.exists(files / "l")


def test_a_bank_that_is_not_there_is_refused_before_the_survey(files):
    """The survey read no bank and said its addresses came from it too."""
    bank = str(files / "bank")
    assert bank in refused(files, "fetch-survey", "--out", str(files / "o"), "--bank", bank)
    assert not (files / "o").exists()


def test_one_run_of_central_checks_does_one_thing(files):
    """`--list` beside `--results` filed nothing and said `ok`."""
    said = refused(files, "central-checks", "--list", str(files / "l"), "--results", "x")
    assert "one of" in said and not (files / "l").exists()
