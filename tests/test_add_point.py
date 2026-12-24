# SPDX-License-Identifier: MIT
"""`maintain.py add-point` (issue #808): one decision point more in the default blueprint, last in its
sub-topic, and nothing else changed, the weights least of all. And a ledger from before the point still
gets the claims filed under it."""

import json
import os
import shutil

import pytest

from conftest import MAINTAIN, SKILL, run_script
from examples import cme

TEMPLATES = os.path.join(SKILL, "templates")
LINE = "Whether a widget needs oil [ESC ACS 2023]"


@pytest.fixture
def folder(tmp_path):
    for name in ("blueprint.md", "blueprint.json"):
        shutil.copy(os.path.join(TEMPLATES, name), str(tmp_path / name))
    return tmp_path


def add(folder, sid, line=LINE):
    argv = ["add-point", "--templates", str(folder), "--subtopic", sid, "--point", line]
    r = run_script(MAINTAIN, argv, cwd=str(folder))
    out = json.loads(r.stdout)
    assert r.returncode == (0 if out["ok"] else 2), r.stderr
    return out


def read(folder):
    return json.loads((folder / "blueprint.json").read_text(encoding="utf-8"))


def subs(bp):
    return cme.bp_subtopics({"blueprint": bp})


@pytest.mark.parametrize("sid", ["CARD-01a", "WH-03b", "WH-04a"])
def test_the_point_comes_last_and_nothing_else_changes(folder, sid):
    old = read(folder)
    lines = (folder / "blueprint.md").read_text(encoding="utf-8").split("\n")
    n = len(subs(old)[sid]["points"])
    assert add(folder, sid) == {"ok": True, "point": "%s#%d" % (sid, n + 1), "text": LINE}
    new = read(folder)
    assert subs(new)[sid]["points"] == subs(old)[sid]["points"] + [LINE]
    text = (folder / "blueprint.md").read_text(encoding="utf-8")
    assert cme.blueprint_from_md(text) == new
    now = text.split("\n")
    now.remove("    - " + LINE)
    assert now == lines
    state = [{"blueprint": bp, "topics": {}} for bp in (old, new)]
    for st in state:
        st["profile"] = {"domain_self_ratings": {}, "domain_emphasis": {}}
    assert cme.new_topic_weights(state[0]) == cme.new_topic_weights(state[1])
    assert [s.get("aspects") for s in subs(old).values()] == [
        s.get("aspects") for s in subs(new).values()
    ]


def test_what_is_refused_writes_nothing(folder):
    before = [(folder / n).read_bytes() for n in ("blueprint.md", "blueprint.json")]
    full = next(s for s, i in subs(read(folder)).items() if len(i["points"]) == 5)
    there = subs(read(folder))["CARD-01a"]["points"][0]
    for sid, line, says in (
        ("CARD-99z", LINE, "no sub-topic"),
        ("CARD-01a", "Whether a widget needs oil", "in brackets"),
        ("CARD-01a", there, "already"),
        (full, LINE, "the most"),
    ):
        assert says in add(folder, sid, line)["error"]
    assert [(folder / n).read_bytes() for n in ("blueprint.md", "blueprint.json")] == before


def test_two_files_that_do_not_agree_are_refused(folder):
    bp = read(folder)
    bp["CARD"]["weight"] = 0.1
    (folder / "blueprint.json").write_text(json.dumps(bp), encoding="utf-8")
    assert "do not agree" in add(folder, "CARD-01a")["error"]
