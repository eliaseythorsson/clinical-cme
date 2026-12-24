# SPDX-License-Identifier: MIT
"""The parts of the whole-guideline pass (#822): each can be changed by itself, because it imports
only from the parts above it and the map names them all; every brief the queue sends an agent to is
there; and the tool works from a copy of its files alone, as a scheduled task runs it."""

import ast
import os
import re
import shutil
import subprocess
import sys

import whole_pass
from conftest import ROOT, load_script

wc = load_script("whole_claims")
PARTS = os.path.join(ROOT, "whole_pass")
BRIEFS = os.path.join(ROOT, "docs", "whole-pass")


def read(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as fh:
        return fh.read()


def test_each_part_imports_only_from_those_above_it():
    order = whole_pass.MODULES
    assert sorted([m + ".py" for m in order] + ["__init__.py"]) == sorted(
        f for f in os.listdir(PARTS) if f.endswith(".py")
    )
    for n, name in enumerate(order):
        loads = set()
        for x in ast.walk(ast.parse(read("whole_pass", name + ".py"))):
            if isinstance(x, ast.ImportFrom) and x.level:
                loads |= {x.module} if x.module else {a.name for a in x.names}
        assert loads <= set(order[:n]), name


def test_the_map_names_every_part_with_its_commands_in_order():
    text = read("whole_pass", "__init__.py").split("# Module map")[1].split("MODULES")[0]
    rows = re.split(r"\n#   (?=\w+\.py)", text)[1:]
    assert [r.split(".py")[0] for r in rows] == list(whole_pass.MODULES)
    for row in rows:
        name, _, said = row.partition(" -> ")
        said = re.findall(r"[a-z]+(?:-[a-z]+)*", said)
        part = __import__("whole_pass." + name.split(".py")[0], fromlist=["x"])
        assert said == list(getattr(part, "COMMANDS", {})), name


def test_every_command_says_what_it_is(capsys):
    for name, (_, _, line) in wc.commands().items():
        assert line and name in read("whole_claims.py") + read("whole_pass", "__init__.py")


def test_every_brief_is_listed_and_every_link_to_one_leads_somewhere():
    files = {f for f in os.listdir(BRIEFS) if f != "README.md"}
    index = read("docs", "whole-pass", "README.md")
    assert files == set(re.findall(r"^\| \[(\S+?)\]", index, re.M))
    for path in ["docs/whole-guideline-pass.md"] + ["docs/whole-pass/" + f for f in files]:
        for link in re.findall(r"\]\(([^)#:]+\.md)\)", read(path)):
            assert os.path.isfile(os.path.join(ROOT, os.path.dirname(path), link)), (path, link)
    named = set(re.findall(r'"(\w[\w-]*\.md)"', read("whole_pass", "jobs.py")))
    assert named and named <= files


def test_the_briefs_name_only_commands_that_exist():
    known = set(wc.commands())
    for path in os.listdir(BRIEFS):
        for command in re.findall(r"\$TOOL ([a-z][a-z-]*)", read("docs", "whole-pass", path)):
            assert command in known, (path, command)
    for command in re.findall(r"\$TOOL ([a-z][a-z-]*)", read("docs", "whole-guideline-pass.md")):
        assert command in known, command


def test_the_tool_runs_from_a_copy_of_its_files_alone(tmp_path):
    # as docs/tasks/claims-weekly-private.md copies them
    text = read("docs", "tasks", "claims-weekly-private.md")
    line = next(x for x in text.split("\n- ") if x.startswith("`B=$W/_weekly`"))
    names = re.findall(r"`(\w+\.py|whole_pass/)`", line)
    assert "whole_claims.py" in names and "whole_pass/" in names
    engine = os.path.join(
        "plugins", "clinical-cme", "skills", "clinical-cme", "scripts", "cme_engine"
    )
    for name in names:
        if name.endswith("/"):
            shutil.copytree(os.path.join(ROOT, name), tmp_path / name.rstrip("/"))
            continue
        here = os.path.join(ROOT, name)
        shutil.copy(here if os.path.isfile(here) else os.path.join(ROOT, engine, name), tmp_path)
    got = subprocess.run(
        [sys.executable, "-B", str(tmp_path / "whole_claims.py"), "unread", "--help"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert got.returncode == 0, got.stderr


def test_the_two_long_briefs_stay_short_and_name_the_same_faults():
    # #826: a brief that grows too long loses its force. A new rule makes room for itself
    reader, reviewer = (read("docs", "whole-pass", f) for f in ("reader.md", "reviewer.md"))
    assert len(reader.split()) <= 1283 and len(reviewer.split()) <= 638
    numbers = [re.findall(r"^(\d+)\. ", text, re.M) for text in (reader, reviewer)]
    assert numbers[0] == numbers[1] == [str(n) for n in range(1, 13)]
    items = re.split(r"^\d+\. ", reader.split("**Twelve faults")[1], flags=re.M)[1:]
    # an example with each: in italics, or for fault 8 the wordings themselves
    assert all("*" in x.replace("**", "") for n, x in enumerate(items, 1) if n != 8)
    assert items[7].count('"') >= 6
