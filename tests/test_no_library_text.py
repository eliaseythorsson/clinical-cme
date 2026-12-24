# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The public repo never holds guideline text (CLAUDE.md, Boundaries; issue #480): no tracked
file is a PDF, a database, the library's rows or answers, the tester export or a card-todo chunk,
and none is large enough to be a dump of them. `.gitignore` keeps the same names out of
`git add`; this test catches a file added past it (`git add -f`) or a name it misses."""

import fnmatch
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The names of `.gitignore`'s "Never committed: guideline text" block, matched against each
# tracked path and its base name (a trailing "/" names a folder anywhere in the path).
FORBIDDEN = (
    "*.pdf",
    "*.db",
    "*.db.gz",
    "*.sqlite",
    "*.sqlite3",
    "library.jsonl",
    "library.jsonl.gz",
    "cards.jsonl",
    "confirmed.jsonl",
    "paraphrases*.jsonl",
    "card-todo-*.jsonl",
    "*_settled.jsonl",
    "*.ai.jsonl",
    "_rows/",
    "_records/",
    "_index/",
)
# No tracked file is larger: the largest today is about 330 KiB (evidence_rows.py); shipped plugin
# files have their own 256 KiB limit (tests/test_plugin_layout.py).
MAX_BYTES = 512 * 1024


def forbidden(path):
    """The FORBIDDEN pattern `path` (a tracked path, "/" separated) matches, or None."""
    parts = path.lower().split("/")
    for pat in FORBIDDEN:
        if pat.endswith("/"):
            if pat[:-1] in parts[:-1]:
                return pat
        elif fnmatch.fnmatchcase(parts[-1], pat):
            return pat
    return None


def tracked_files():
    if not shutil.which("git") or not os.path.isdir(os.path.join(ROOT, ".git")):
        pytest.skip("not a git checkout")
    out = subprocess.run(
        ["git", "-C", ROOT, "ls-files", "-z"], capture_output=True, check=True
    ).stdout
    return [p for p in out.decode("utf-8").split("\0") if p]


def test_no_tracked_file_is_library_text():
    bad = {p: forbidden(p) for p in tracked_files() if forbidden(p)}
    assert not bad, "guideline text must never be committed (CLAUDE.md, Boundaries): %s" % bad


def test_no_tracked_file_is_over_the_size_limit():
    big = {}
    for p in tracked_files():
        full = os.path.join(ROOT, p)
        if os.path.isfile(full) and os.path.getsize(full) > MAX_BYTES:
            big[p] = os.path.getsize(full)
    assert not big, "tracked files over %d bytes (a dump of library text?): %s" % (MAX_BYTES, big)


def test_gitignore_holds_every_forbidden_name():
    with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
        lines = {line.strip() for line in f}
    assert [p for p in FORBIDDEN if p not in lines] == []


@pytest.mark.parametrize(
    "path,hit",
    [
        ("library.db", "*.db"),
        ("x/Guideline 2024.PDF", "*.pdf"),
        ("out/card-todo-03.jsonl", "card-todo-*.jsonl"),
        ("lib/_rows/rows.jsonl", "_rows/"),
        ("_settled.jsonl", "*_settled.jsonl"),
        ("export/library.jsonl.gz", "library.jsonl.gz"),
        ("doc.ai.jsonl", "*.ai.jsonl"),
        ("tests/fixtures/ledger.json", None),
        ("plugins/clinical-cme/skills/clinical-cme/templates/episode_snapshot.jsonl", None),
        ("evidence_index.py", None),
    ],
)
def test_the_patterns_match_what_they_name(path, hit):
    assert forbidden(path) == hit
