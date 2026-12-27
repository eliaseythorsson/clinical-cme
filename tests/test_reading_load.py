# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The reading-load guard (docs/reading-load.md): each role's reference text stays under its
ceiling, the table in the doc is the one `maintain.py reading-load` prints, and every helper
brief the engine starts is counted in some role. Growth is then a decision made in review."""

import os
import re

from conftest import SKILL
from examples import maintain

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "docs", "reading-load.md")


def test_every_role_reads_no_more_than_its_ceiling():
    over = [
        "%s: %d characters, ceiling %d" % (role, n, ceiling)
        for role, _, n, ceiling in maintain.reading_load()
        if n > ceiling
    ]
    assert not over, (
        "a role reads more reference text than its ceiling (maintain.py READING_LOAD); cut the "
        "reference, or raise the ceiling with the reason in the PR: " + "; ".join(over)
    )


def test_the_table_in_the_doc_is_the_one_maintain_py_prints():
    with open(DOC, encoding="utf-8") as fh:
        text = fh.read()
    opening, closing = maintain.READING_LOAD_OPEN, maintain.READING_LOAD_CLOSE
    assert text.count(opening) == 1 and text.count(closing) == 1
    assert text.split(opening)[1].split(closing)[0].strip() == maintain.reading_load_table(), (
        "run `python3 maintain.py reading-load` and paste its output into docs/reading-load.md"
    )


def test_every_file_a_role_reads_exists():
    for role, files, _, _ in maintain.reading_load():
        for f in files:
            assert os.path.isfile(os.path.join(SKILL, "references", f)), (role, f)


def test_the_one_command_row_names_the_largest_command_file():
    """The row stands for any one command's file, so it shows the largest of them as they are
    now (the first by name of two as large), never a file named by hand: after #498
    `finish-prepare.md` shrank below `turn.md` and the row still showed the smaller."""
    folder = os.path.join(SKILL, "references", "commands")
    sizes = {}
    for name in os.listdir(folder):
        with open(os.path.join(folder, name), encoding="utf-8") as fh:
            sizes[name] = len(fh.read())
    largest = min(sizes, key=lambda name: (-sizes[name], name))
    rows = [
        (files, n, ceiling)
        for role, files, n, ceiling in maintain.reading_load()
        if role.startswith("Lookup: one command")
    ]
    assert rows == [(("commands/" + largest,), sizes[largest], maintain.COMMAND_FILE_CEILING)]
    assert all(n <= sizes[largest] for n in sizes.values()) and len(sizes) > 10


def helper_briefs():
    """The reference files turn.py names in a helper's "brief", and the author's brief names."""
    with open(os.path.join(SKILL, "scripts", "turn.py"), encoding="utf-8") as fh:
        turn = fh.read()
    found = set()
    for m in re.finditer(r'"brief":', turn):
        found |= set(re.findall(r'"references", "([a-z_]+\.md)"', turn[m.end() : m.end() + 400]))
    found |= set(re.findall(r'"(author(?:_[a-z]+)?\.md)"', turn))
    found |= set(
        re.findall(r'follow\(\s*"([a-z_]+\.md)"', turn)
    )  # composed for the round (ADR 0050)
    return found


def test_every_helper_brief_the_engine_starts_is_in_a_role():
    briefs = helper_briefs()
    assert {"author.md", "evidence_check.md", "tag_check.md", "round_check.md"} <= briefs
    counted = {f for _, files, _, _ in maintain.reading_load() for f in files}
    assert briefs <= counted, "a helper brief is in no role of READING_LOAD: %s" % sorted(
        briefs - counted
    )
    assert set(maintain.HELPER_BRIEFS) == briefs, "update maintain.HELPER_BRIEFS: %s" % sorted(
        briefs
    )
