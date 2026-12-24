# SPDX-License-Identifier: MIT
"""`maintain.py add-point` (issue #808): one decision point more in the default blueprint, last in its
sub-topic, and nothing else changed, the weights least of all. And a ledger from before the point still
gets the claims filed under it."""

import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from conftest import MAINTAIN, ROOT, SKILL, run_script
from examples import cme

PIN = "tests/test_default_blueprint.py"
TEMPLATES = os.path.join(SKILL, "templates")
LINE = "Whether a widget needs oil [ESC ACS 2023]"


@pytest.fixture
def folder(tmp_path):
    """The blueprint's folder in a checkout that holds it and its tests, and nothing else."""
    out = tmp_path / os.path.relpath(TEMPLATES, ROOT)
    out.mkdir(parents=True)
    for name in ("blueprint.md", "blueprint.json"):
        shutil.copy(os.path.join(TEMPLATES, name), str(out / name))
    (tmp_path / "tests").mkdir()
    shutil.copy(os.path.join(ROOT, PIN), str(tmp_path / PIN))
    return out


def checkout(folder):
    return folder.parents[len(os.path.relpath(TEMPLATES, ROOT).split(os.sep)) - 1]


def add(folder, sid, line=LINE):
    root = str(checkout(folder))
    argv = ["add-point", "--root", root, "--subtopic", sid, "--point", line]
    r = run_script(MAINTAIN, argv, cwd=root)
    out = json.loads(r.stdout)
    assert r.returncode == (0 if out["ok"] else 2), r.stderr
    return out


def read(folder):
    return json.loads((folder / "blueprint.json").read_text(encoding="utf-8"))


def subs(bp):
    return cme.bp_subtopics({"blueprint": bp})


def with_room(bp, ends=None):
    """The sub-topics that can take a point, in the blueprint's order; `ends`: only those that also
    end their "topic" or "domain", so that another heading follows. Which these are changes with
    every point added, so no test names one."""
    all_, most = subs(bp), max(len(i["points"]) for i in subs(bp).values())
    ids = list(all_)
    return [
        s
        for s, after in zip(ids, ids[1:] + [None])
        if len(all_[s]["points"]) < most
        and (ends is None or after is None or all_[s][ends] != all_[after][ends])
    ]


@pytest.mark.parametrize("ends", [None, "topic", "domain"])
def test_the_point_comes_last_and_nothing_else_changes(folder, ends):
    old = read(folder)
    sid = with_room(old, ends)[-1 if ends else 0]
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
    files = [folder / "blueprint.md", folder / "blueprint.json", checkout(folder) / PIN]
    before = [p.read_bytes() for p in files]
    full = next(s for s, i in subs(read(folder)).items() if len(i["points"]) == 5)
    room = with_room(read(folder))[0]
    there = subs(read(folder))[room]["points"][0]
    for sid, line, says in (
        ("CARD-99z", LINE, "no sub-topic"),
        (room, "Whether a widget needs oil", "in brackets"),
        (room, there, "already"),
        (full, LINE, "the most"),
    ):
        assert says in add(folder, sid, line)["error"]
    assert [p.read_bytes() for p in files] == before


def test_the_tests_the_procedure_names_pass_after_a_point(tmp_path):
    """The chain of docs/tasks/point-proposals.md: `add-point` in a clone, then its pytest line."""
    with open(os.path.join(ROOT, "docs", "tasks", "point-proposals.md"), encoding="utf-8") as fh:
        named = re.search(r"`python3 -m pytest -q ([^`]+)`", fh.read()).group(1).split()
    assert PIN in named
    root = tmp_path / "clone"
    skip = shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".ruff_cache")
    shutil.copytree(ROOT, str(root), ignore=skip)
    folder = root / os.path.relpath(TEMPLATES, ROOT)
    sid = with_room(read(folder))[0]
    tag = subs(read(folder))[sid]["points"][0].rpartition("[")[2]
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    def run(*argv):
        argv = [sys.executable] + list(argv)
        return subprocess.run(argv, cwd=str(root), env=env, capture_output=True, text=True)

    line = "Whether a widget needs oil [" + tag
    done = run("maintain.py", "add-point", "--subtopic", sid, "--point", line)
    assert json.loads(done.stdout)["ok"], done.stdout + done.stderr
    assert subs(read(folder))[sid]["points"][-1] == line
    done = run("-m", "pytest", "-q", "-p", "no:cacheprovider", *named)
    assert done.returncode == 0, done.stdout[-3000:]


def test_a_total_that_is_not_the_blueprints_is_refused(folder):
    pin = checkout(folder) / PIN
    text = re.sub(r"(?m)^POINTS = \d+", "POINTS = 7", pin.read_text(encoding="utf-8"))
    pin.write_text(text, encoding="utf-8")
    before = (folder / "blueprint.md").read_bytes()
    assert "does not hold POINTS" in add(folder, with_room(read(folder))[0])["error"]
    assert (folder / "blueprint.md").read_bytes() == before


def test_two_files_that_do_not_agree_are_refused(folder):
    bp = read(folder)
    sid = with_room(bp)[0]
    bp["CARD"]["weight"] = 0.1
    (folder / "blueprint.json").write_text(json.dumps(bp), encoding="utf-8")
    assert "do not agree" in add(folder, sid)["error"]
