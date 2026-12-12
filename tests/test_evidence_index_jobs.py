# SPDX-License-Identifier: MIT
"""Issue #330: the library's build reads its documents several at once (`--jobs`), each in a
process of its own, and writes the same index and database as read one at a time. Every text
here is generated; none is a guideline's."""

import gzip
import shutil
import sqlite3
import sys

import pytest

from test_evidence import ei
from test_evidence_rows_nice import BODY, INTRO, TITLE, tiny_pdf

pytestmark = [
    pytest.mark.skipif(shutil.which("pdftotext") is None, reason="needs pdftotext"),
    # a test process may hold threads (pytest-xdist): fork is safe here, the workers run no
    # thread of it
    pytest.mark.filterwarnings("ignore:.*fork.*:DeprecationWarning"),
]


def library(tmp_path):
    """Five generated guidelines (one twice, under two tags), a text file and a file that
    pdftotext cannot read."""
    folder = tmp_path / "lib"
    folder.mkdir()
    for n in range(5):
        body = [line.replace("widget", "widget%d" % n) for line in BODY]
        tiny_pdf(
            folder / ("NICE NG99%d 2031.pdf" % n),
            [INTRO + ["Page 1 of 3"], body[:7] + [TITLE, "Page 2 of 3"], body[7:] + [TITLE]],
        )
    shutil.copy(folder / "NICE NG990 2031.pdf", folder / "NICE NG990 copy 2032.pdf")
    (folder / "notes 2023.txt").write_text("Local notes\n\nWidget counts are done on Mondays.\n")
    (folder / "broken 2030.pdf").write_bytes(b"%PDF-1.4 not a pdf")
    return str(folder)


def build(folder, out, jobs):
    assert ei.main(["library", folder, "--out", out, "--no-cards", "--jobs", str(jobs)]) == 0
    with gzip.open(out, "rb") as f:
        index = f.read()
    db = sqlite3.connect(out.replace(".jsonl.gz", ".db"))
    tables = {
        t: db.execute("select * from %s order by rowid" % t).fetchall()
        for (t,) in db.execute("select name from sqlite_master where type = 'table'")
        if not t.startswith("passages_fts") and not t.startswith("rows_fts")
    }
    db.close()
    return index, tables


def test_documents_read_at_once_give_the_same_index_as_read_in_turn(tmp_path, monkeypatch):
    # the worker processes find the job's function by its module's name
    monkeypatch.setitem(sys.modules, "evidence_index", ei)
    pools, made = [], ei._forked_pool
    monkeypatch.setattr(ei, "_forked_pool", lambda jobs: pools.append(jobs) or made(jobs))
    folder = library(tmp_path)
    one = build(folder, str(tmp_path / "one.jsonl.gz"), 1)
    three = build(folder, str(tmp_path / "three.jsonl.gz"), 3)
    assert pools == [3]  # read in three processes, the second time only
    assert one[0] == three[0]
    assert one[1] == three[1]
    assert b'"rows_family":"nice"' in one[0] and b'"same_file":' in one[0]
    assert b"pdftotext failed" in one[0]


def test_a_test_run_or_other_rows_module_reads_in_turn(tmp_path):
    """With a `run` of its own (a test's) the build reads in this process, as before."""
    folder = library(tmp_path)
    calls = []

    def run(cmd, **kw):
        calls.append(cmd[0])
        return ei.subprocess.run(cmd, **kw)

    header, lines = ei.build_library(folder, "2026-12-11", run, rows=None, jobs=4)
    assert calls and header["documents"][0]["passages"]
