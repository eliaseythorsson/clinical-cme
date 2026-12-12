# SPDX-License-Identifier: MIT
"""Issue #266 (part of #249): the recommendation rows of evidence_rows.py in the library's index
and database, and `evidence-match` giving the tagged document's rows before its passages. Every
text here is generated in a guideline's shape; none is a guideline's."""

import os
import sqlite3
import subprocess

import pytest

from examples import cme
from test_evidence import ei, work  # noqa: F401 - `work` is the fixture the command tests use
from test_evidence_rows_nice import BODY, INTRO, pages

ER = ei.rows_module()
NICE_TAG = "NICE NG999 2031"


def fake_run(cmd, **kw):
    """pdftotext for the passages: every PDF reads as the generated NICE guideline."""
    return subprocess.CompletedProcess(cmd, 0, "\f".join(pages(INTRO, BODY)).encode(), b"")


@pytest.fixture
def nice_pdf(monkeypatch):
    """The rows parser reads the generated guideline too (it runs pdftotext on its own)."""
    monkeypatch.setattr(ER, "pdf_pages", lambda path, **kw: pages(INTRO, BODY))


def library(tmp_path):
    folder = tmp_path / "lib"
    folder.mkdir()
    (folder / (NICE_TAG + ".pdf")).write_bytes(b"%PDF nice")
    (folder / "ESC AF 2024.pdf").write_bytes(b"%PDF esc")
    (folder / "notes 2023.txt").write_text("Local notes\n\nWidget counts are done on Mondays.\n")
    return str(folder)


# ---------------------------------------------------------------- which parser reads a document


def test_the_family_the_tag_names_then_its_files_then_the_fallback_order():
    parsers = {"nice": 1, "bts": 2, "graded": 3, "esc": 4}
    files = {"nice": "NICE *.pdf", "bts": ["BTS *.pdf", "British Thoracic *.pdf"]}

    def families(name, tag, fallback=()):
        return ER.row_families(name, tag, parsers, files, fallback)

    assert families("NICE NG250 2025.pdf", "NICE NG250 2025") == ["nice"]
    assert families("british thoracic pleural 2023.pdf", None) == ["bts"]
    # the tag names the family even when the file is named otherwise ("ESC/EACTS VHD 2025")
    assert families("vhd.pdf", "ESC/EACTS VHD 2025", ("graded",)) == ["esc", "graded"]
    # no family named: the fallback order, and only families that are there
    assert families("SSC 2021.pdf", "SSC 2021", ("graded", "ai")) == ["graded"]
    assert families("SSC 2021.pdf", "SSC 2021") == []
    # a fallback family takes its place among those the file's name points to
    assert families("BTS x 2023.pdf", "KDIGO x 2023", ("graded",)) == ["bts", "graded"]
    assert families("BTS x 2023.pdf", "KDIGO x 2023", ("nice",)) == ["nice", "bts"]


def test_the_families_are_tried_in_the_order_they_were_before_issue_372():
    """Graded matched every PDF by its files ("*.pdf") until FALLBACK said so: the order is
    the same, graded before ESC and BTS where the tag names neither."""
    assert ER.row_families("ESC AF 2024.pdf", "ESC AF 2024") == ["esc", "graded"]
    assert ER.row_families("ESC AF 2024.pdf", "KDIGO AF 2024") == ["graded", "esc"]
    assert ER.row_families("BTS pleural 2023.pdf", None) == ["graded", "bts"]
    assert ER.row_families("NICE NG1 2020.pdf", "NICE NG1 2020") == ["nice", "graded"]
    assert ER.row_families("KDIGO AKI 2012.pdf", "KDIGO AKI 2012") == ["graded"]
    assert ER.row_families("x.pdf", "BTS x 2020") == ["bts", "graded"]


def test_a_family_added_to_the_parsers_flows_into_the_index_without_other_changes(
    tmp_path, monkeypatch
):
    folder = tmp_path / "lib"
    folder.mkdir()
    for name in ("BTS pleural 2031.pdf", "KDIGO widgets 2031.pdf", "ESC AF 2024.pdf"):
        (folder / name).write_bytes(b"%PDF " + name.encode())  # three files, not one

    def bts(path, reading):
        return [{"page": 4, "text": "Widgets should be drained when large.", "strength": "strong"}]

    def graded(path, reading):
        if "ESC" in path:
            raise ValueError("a table it cannot read")
        return [
            {"page": 2, "text": "We recommend widgets (1B).", "strength": "strong", "level": "B"}
        ]

    monkeypatch.setattr(ER, "PARSERS", {"bts": bts, "graded": graded})
    monkeypatch.setattr(ER, "FAMILY_FILES", {"bts": "BTS *.pdf"})
    monkeypatch.setattr(ER, "FALLBACK", ("graded",))
    header, lines = ei.build_library(str(folder), "2026-12-08", fake_run, rows=ER)
    by = {d["file"]: d for d in header["documents"]}
    assert by["BTS pleural 2031.pdf"]["rows_family"] == "bts"
    assert by["KDIGO widgets 2031.pdf"]["rows_family"] == "graded"
    # a parser that fails costs the document its rows, never its passages
    esc = by["ESC AF 2024.pdf"]
    assert "rows" not in esc and esc["passages"] and esc["rows_error"].startswith("graded: a table")
    _, recs = ei.split_lines(lines)
    level = [r[3] for r in recs if r[3]["family"] == "graded"][0]
    assert (level["strength"], level["level"], level["source"], level["confirmed"]) == (
        "strong",
        "B",
        "rule",
        0,
    )
    said = ei.summary(header, lines, "x", b"")
    assert said["rows"] == 2 and said["rows_by_family"] == {
        "bts": {"documents": 1, "rows": 1},
        "graded": {"documents": 1, "rows": 1},
    }
    assert said["rows_failed"] == [{"document": "ESC AF 2024.pdf", "why": esc["rows_error"]}]
    assert said["rows_open_ended"] == []


def test_the_summary_names_the_documents_with_rows_that_stop_at_a_colon(tmp_path, monkeypatch):
    """Issue #323: a recommendation read without the doses or the list it leads into."""
    folder = tmp_path / "lib"
    folder.mkdir()
    for name in ("BTS pleural 2031.pdf", "KDIGO widgets 2031.pdf"):
        (folder / name).write_bytes(b"%PDF " + name.encode())

    def bts(path, reading):
        return [
            {"page": 4, "text": "Widgetillin is recommended using the following doses:"},
            {"page": 5, "text": "Widgets may be given as follows: "},
            {"page": 6, "text": "Widgets should be drained: when large, at once."},
        ]

    def graded(path, reading):
        return [{"page": 2, "text": "We recommend widgets (1B).", "strength": "strong"}]

    monkeypatch.setattr(ER, "PARSERS", {"bts": bts, "graded": graded})
    monkeypatch.setattr(ER, "FAMILY_FILES", {"bts": "BTS *.pdf"})
    monkeypatch.setattr(ER, "FALLBACK", ("graded",))
    header, lines = ei.build_library(str(folder), "2026-12-08", fake_run, rows=ER)
    said = ei.summary(header, lines, "x", b"")
    assert said["rows_open_ended"] == [{"document": "BTS pleural 2031.pdf", "rows": 2}]
    assert "Widgetillin" not in str(said["rows_open_ended"])  # no wording in the summary


# ---------------------------------------------------------------- the index and the database


def test_rows_follow_the_passages_with_an_id_that_holds_across_rebuilds(tmp_path, nice_pdf):
    folder = library(tmp_path)
    header, lines = ei.build_library(folder, "2026-12-08", fake_run)
    passages, recs = ei.split_lines(lines)
    assert lines == passages + recs and passages and all(len(p) == 3 for p in passages)
    nice = header["documents"][[d["file"] for d in header["documents"]].index(NICE_TAG + ".pdf")]
    assert (nice["rows"], nice["rows_family"]) == (3, "nice")
    assert "rows" not in header["documents"][0]  # ESC AF 2024: no family reads it yet
    doc, locator, text, row = recs[1]
    assert header["documents"][doc] is nice
    assert locator == "p. 2 · 1.1 Recognising widget deficiency · 1.1.2"
    assert text.startswith("Consider a repeat widget count")
    assert row == {
        "id": nice["sha"] + ":1.1.2",
        "page": 2,
        "number": "1.1.2",
        "section": "1.1 Recognising widget deficiency",
        "strength": "consider",
        "level": None,
        "family": "nice",
        "source": "rule",
        "confirmed": 0,
    }
    again = ei.build_library(folder, "2026-12-09", fake_run)[1]
    assert [r[3]["id"] for r in ei.split_lines(again)[1]] == [r[3]["id"] for r in recs]
    # a row without a number of its own is known by its text
    by_text = ER.row_lines(0, "abc", [{"page": 1, "text": "Offer  widgets."}] * 2, "x")
    assert by_text[0][3]["id"].startswith("abc:t") and by_text[1][3]["id"].endswith("~2")


def test_a_graded_rows_certainty_is_its_level_in_the_index():
    """The graded family calls the evidence's grade `certainty` ("B" of "1B"); the index's
    field for it is `level`, as for ESC's. It was dropped before."""
    pages = ["2.1 We recommend offering widget therapy to adults with widget disease (1B).\n"]
    parsed = ER.graded_rows(pages)
    assert parsed[0]["certainty"] == "B"
    row = ER.row_lines(0, "abc", parsed, "graded")[0][3]
    assert (row["strength"], row["level"]) == ("strong", "B")
    # ESC's own level is kept as it was
    esc = ER.row_lines(0, "abc", [{"page": 1, "text": "Widgets.", "level": "C"}], "esc")[0][3]
    assert esc["level"] == "C"


def test_without_evidence_rows_beside_it_the_builder_writes_passages_and_says_so(tmp_path):
    folder = library(tmp_path)
    header, lines = ei.build_library(folder, "2026-12-08", fake_run, rows=None)
    assert ei.split_lines(lines)[1] == [] and "not beside" in header["rows_note"]
    assert "not beside" in ei.summary(header, lines, "x", b"")["rows_note"]


def test_the_database_holds_the_rows_with_their_own_full_text_index(tmp_path, nice_pdf):
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    header, lines = ei.build_library(library(tmp_path), "2026-12-08", fake_run)
    out = tmp_path / "out"
    out.mkdir()
    ei.write_db(str(out / "library.db"), header, lines)
    db, read = cme.open_db(str(out))
    assert read["passages"] == len(ei.split_lines(lines)[0]) and read["rows"] == 3
    got = db.execute("select id, number, strength, source, confirmed from rows").fetchall()
    assert [g[1:] for g in got] == [
        ("1.1.1", "offer", "rule", 0),
        ("1.1.2", "consider", "rule", 0),
        ("1.1.3", "do not", "rule", 0),
    ]
    hits = db.execute("select rowid from rows_fts where rows_fts match ?", ('"pregnancy"',))
    assert [h[0] for h in hits] == [3]
    assert dict(db.execute("select key, value from meta"))["v"] == str(ei.lf.DB_VERSION)


# ---------------------------------------------------------------- evidence-match


def place(work, tmp_path, form):
    header, lines = ei.build_library(library(tmp_path), "2026-12-08", fake_run)
    if form == "lines":
        with open(work.p("library.jsonl.gz"), "wb") as f:
            f.write(ei.pack(header, lines))
    else:
        if not ei.has_fts5():
            pytest.skip("this Python's sqlite3 has no FTS5")
        ei.write_db(work.p("library.db"), header, lines)


@pytest.mark.parametrize("form", ["lines", "database"])
def test_a_claim_citing_the_guideline_gets_its_numbered_recommendation_as_a_row(
    work, tmp_path, nice_pdf, form
):
    place(work, tmp_path, form)
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=widget count; repeat; borderline", "--tag", "1=" + NICE_TAG,
        "--find", "2=widget count; repeat; borderline",
        "--find", "3=widget counts; Mondays", "--tag", "3=notes 2023",
    )  # fmt: skip
    assert out["indexes"][0]["rows"] == 3 and out["indexes"][0]["form"] == form
    one, two, three = out["claims"]
    assert list(one)[:4] == ["key", "need", "rows", "found"]  # the rows first, then the passages
    row = one["rows"][0]
    assert (row["number"], row["page"], row["strength"], row["tag"]) == (
        "1.1.2",
        2,
        "consider",
        NICE_TAG,
    )
    assert row["read_by"] == "rule" and row["confirmed"] is False
    assert row["section"] == "1.1 Recognising widget deficiency" and row["level"] is None
    assert row["text"].startswith("Consider a repeat widget count after 3 months")
    assert row["matched"] == ["widget count", "repeat", "borderline"]
    assert len(one["rows"]) <= 3 and one["found"]
    # no tag, or a tagged document without rows: the passages alone, as before
    assert "rows" not in two and two["found"]
    assert "rows" not in three and three["found"][0]["title"] == "notes 2023"


def test_rows_that_hold_too_few_keywords_give_an_empty_list(work, tmp_path, nice_pdf):
    place(work, tmp_path, "lines")
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=allopurinol; gout", "--tag", "1=" + NICE_TAG,
    )  # fmt: skip
    assert out["claims"][0]["rows"] == []


def test_an_index_from_before_the_rows_reads_as_before(work, tmp_path, nice_pdf):
    header, lines = ei.build_library(library(tmp_path), "2026-12-08", fake_run)
    passages, _ = ei.split_lines(lines)
    with open(work.p("library.jsonl.gz"), "wb") as f:
        f.write(ei.pack(header, passages))
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=widget count; repeat", "--tag", "1=" + NICE_TAG,
    )  # fmt: skip
    assert "rows" not in out["indexes"][0] and "rows" not in out["claims"][0]
    if ei.has_fts5():  # a database without the rows table
        os.remove(work.p("library.jsonl.gz"))
        ei.write_db(work.p("library.db"), header, passages)
        db = sqlite3.connect(work.p("library.db"))
        db.executescript("drop table rows; drop table rows_fts;")
        db.close()
        again = work.run_json(
            "evidence-match", "--work", work.path,
            "--find", "1=widget count; repeat", "--tag", "1=" + NICE_TAG,
        )  # fmt: skip
        assert again["indexes"][0]["form"] == "database" and "rows" not in again["claims"][0]


# ---------------------------------------------------------------- confirmed rows (issue #267)


def ask(work, tag=NICE_TAG):
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=widget count; repeat; borderline", "--tag", "1=" + tag,
    )  # fmt: skip
    return out["claims"][0]["rows"][0]


def confirmed_lines(work):
    import json

    with open(work.p("confirmed.jsonl"), encoding="utf-8") as f:
        return [json.loads(line) for line in f]


@pytest.mark.parametrize("form", ["lines", "database"])
def test_a_row_confirmed_once_says_so_at_the_next_lookup(work, tmp_path, nice_pdf, form):
    place(work, tmp_path, form)
    row = ask(work)
    assert (row["status"], row["confirmed"]) == ("unconfirmed", False)
    assert "confirmed_on" not in row
    out = work.run_json(
        "--today", "2026-12-08", "evidence-confirm", "--work", work.path, "--row", row["row"]
    )
    assert out["confirmed"] == [row["row"]] and out["changed"] and out["records"] == 1
    (line,) = confirmed_lines(work)
    sha = row["row"].split(":")[0]
    assert line == {"row": row["row"], "sha": sha, "tag": NICE_TAG, "date": "2026-12-08"}
    again = ask(work)
    assert (again["status"], again["confirmed"], again["confirmed_on"]) == (
        "confirmed",
        True,
        "2026-12-08",
    )
    # confirming it again changes nothing but the date
    same = work.run_json(
        "--today", "2026-12-08", "evidence-confirm", "--work", work.path, "--row", row["row"]
    )
    assert not same["changed"] and same["then"] is None


def test_replacing_the_document_makes_its_confirmed_rows_stale(work, tmp_path, nice_pdf):
    folder = library(tmp_path)
    header, lines = ei.build_library(folder, "2026-12-08", fake_run)
    with open(work.p("library.jsonl.gz"), "wb") as f:
        f.write(ei.pack(header, lines))
    row = ask(work)
    work.run_json("evidence-confirm", "--work", work.path, "--row", row["row"])
    assert ask(work)["status"] == "confirmed"
    # a corrected file under the same name: a new hash, so new row ids, the same numbers
    with open(os.path.join(folder, NICE_TAG + ".pdf"), "wb") as f:
        f.write(b"%PDF nice, corrected")
    header, lines = ei.build_library(folder, "2026-12-09", fake_run)
    with open(work.p("library.jsonl.gz"), "wb") as f:
        f.write(ei.pack(header, lines))
    stale = ask(work)
    assert stale["row"] != row["row"] and stale["number"] == row["number"]
    assert (stale["status"], stale["confirmed"]) == ("stale", False) and stale["confirmed_on"]
    # read again against its page and confirmed: confirmed for the new file
    work.run_json("evidence-confirm", "--work", work.path, "--row", stale["row"])
    assert ask(work)["status"] == "confirmed"
    assert len(confirmed_lines(work)) == 2  # the old file's line is kept, harmless


def test_a_claim_citing_a_newer_edition_finds_the_confirmation_stale(work, tmp_path, nice_pdf):
    header, lines = ei.build_library(library(tmp_path), "2026-12-08", fake_run)
    nice = [d for d in header["documents"] if d.get("tag") == NICE_TAG][0]
    nice["also"] = ["NICE NG999 2033"]  # the same file now also stands for a later edition
    with open(work.p("library.jsonl.gz"), "wb") as f:
        f.write(ei.pack(header, lines))
    row = ask(work)
    work.run_json("evidence-confirm", "--work", work.path, "--row", row["row"])
    assert ask(work)["status"] == "confirmed"
    assert ask(work, "NICE NG999 2033")["status"] == "stale"
    assert cme.newer_edition("ESC AF 2028", "ESC AF 2024")
    assert not cme.newer_edition("ESC AF 2024", "ESC AF 2024")
    assert not cme.newer_edition("ESC HF 2028", "ESC AF 2024")


def test_merge_takes_the_other_copy_and_an_unknown_row_is_refused(work, tmp_path, nice_pdf):
    import json

    place(work, tmp_path, "lines")
    row = ask(work)
    other = tmp_path / "theirs.jsonl"
    rec = {"row": "abc:1.2.3", "sha": "abc", "tag": "NICE NG1 2030", "date": "2026-11-01"}
    other.write_text(json.dumps(rec) + "\nnot a line\n")
    out = work.run_json(
        "--today", "2026-12-08", "evidence-confirm", "--work", work.path,
        "--row", row["row"], "--merge", str(other),
    )  # fmt: skip
    assert out["merged"] == 1 and out["records"] == 2
    assert [r["row"] for r in confirmed_lines(work)] == sorted([row["row"], "abc:1.2.3"])
    bad = work.run("evidence-confirm", "--work", work.path, "--row", "nope:1", ok=False)
    assert bad.returncode != 0 and "nope:1" in bad.stdout
    assert work.run("evidence-confirm", "--work", work.path, ok=False).returncode != 0


# ---------------------------------------------------------------- abbreviations (issue #324)

ABBREV_BODY = [
    "1 Recommendations",
    "WDG, widget drive gear; RX, rotor axle.",
    "1.1 Recognising widget deficiency",
    "1.1.1 Offer a WDG count to adults with RX and pallor. [2019]",
    "1.1.2 Consider a ZZ check after 3 months if the first WDG count is borderline. [2031]",
]


@pytest.fixture
def abbrev_pdf(monkeypatch):
    monkeypatch.setattr(ER, "pdf_pages", lambda path, **kw: pages(INTRO, ABBREV_BODY))


def test_the_build_writes_abbreviations_out_beside_the_wording(tmp_path, abbrev_pdf, monkeypatch):
    import json

    folder = library(tmp_path)
    kept = []
    header, lines = ei.build_library(folder, "2026-12-08", fake_run, abbreviations_out=kept)
    _, recs = ei.split_lines(lines)
    one, two = [r[3] for r in recs]
    assert recs[0][2] == "Offer a WDG count to adults with RX and pallor. [2019]"
    assert one["expanded"] == (
        "Offer a widget drive gear (WDG) count to adults with rotor axle (RX) and pallor. [2019]"
    )
    assert one["abbr"] == [["WDG", "widget drive gear", "legend"], ["RX", "rotor axle", "legend"]]
    assert "unexplained" not in one and "context" not in one
    # the generated page's footer, which the NICE reader takes into its last row, names "NG999"
    assert two["unexplained"] == ["ZZ", "NG999"]
    # the ids and the wording are those of a build without abbreviations (the pass failed),
    # which says so
    with monkeypatch.context() as m:
        m.setattr(ER, "abbreviation_sources", lambda *a, **k: 1 / 0)
        before_header, before = ei.build_library(folder, "2026-12-08", fake_run)
    _, old = ei.split_lines(before)
    assert [(r[2], r[3]["id"]) for r in old] == [(r[2], r[3]["id"]) for r in recs]
    assert all(set(r[3]) == set(ei.lf.ROW_FIELDS) for r in old)
    nice = [d for d in before_header["documents"] if d.get("rows")][0]
    assert nice["abbrev_error"] == "division by zero" and "rows_abbrev" not in nice
    # the same input gives the same bytes
    again = ei.build_library(folder, "2026-12-08", fake_run)
    assert ei.pack(*again) == ei.pack(header, lines)
    said = ei.summary(header, lines, "x", b"")
    assert said["rows_abbrev"]["rows_with"] == 2 and said["rows_abbrev"]["rows_whole"] == 1
    assert said["rows_abbrev"]["todo"] == 1
    assert said["rows_abbrev"]["by_family"] == {
        "nice": {"rows_with": 2, "rows_whole": 1, "todo": 1}
    }
    assert said["rows_abbrev"]["by_source"] == {"legend": 3, "unexplained": 2}
    assert "widget drive" not in json.dumps(said)  # counts, never wording
    nice = [d for d in header["documents"] if d.get("rows")][0]
    assert nice["abbrev"] == {"legends": 2, "list": 0, "text": 0}
    if not ei.has_fts5():
        return
    db = tmp_path / "library.db"
    ei.write_db(str(db), header, lines, kept)
    with sqlite3.connect(str(db)) as con:
        got = con.execute("select context, expanded, unexplained, abbr from rows").fetchall()
        table = con.execute("select page, source, short, long from abbreviations").fetchall()
    assert got[0][:3] == (None, one["expanded"], None) and json.loads(got[0][3]) == one["abbr"]
    assert got[1][2] == "ZZ; NG999"
    assert table == [(2, "legend", "WDG", "widget drive gear"), (2, "legend", "RX", "rotor axle")]
    # the model's work: the row with ZZ
    assert [x["ask"] for x in ER.abbrev_todo(str(db))] == [["ZZ", "NG999"]]


def test_an_answer_kept_in_the_library_folder_is_applied(tmp_path, abbrev_pdf):
    import json

    folder = library(tmp_path)
    _, lines = ei.build_library(folder, "2026-12-08", fake_run)
    row = ei.split_lines(lines)[1][1]
    os.makedirs(os.path.join(folder, "_rows"))
    before = ei.library_fingerprint(folder)
    with open(os.path.join(folder, "_rows", ER.ABBREV_FILE), "w", encoding="utf-8") as f:
        f.write(
            json.dumps(
                {
                    "row": row[3]["id"],
                    "text_sha": ER.wording_sha(row[2]),
                    "abbr": {"ZZ": "zinc zone", "NG999": "="},
                }
            )
            + "\nnot json\n"
        )
    assert ei.library_fingerprint(folder) != before  # a new answer rebuilds
    header, lines = ei.build_library(folder, "2026-12-08", fake_run)
    two = ei.split_lines(lines)[1][1][3]
    assert two["abbr"] == [
        ["ZZ", "zinc zone", "knowledge"],
        ["WDG", "widget drive gear", "legend"],
        ["NG999", None, "name"],
    ]
    assert "unexplained" not in two and two["expanded"].startswith("Consider a zinc zone (ZZ)")
    said = ei.summary(header, lines, "x", b"")["rows_abbrev"]
    assert said["answers"] == {"read": 1, "used": 1, "stale": 0, "problems": 1}
    assert said["todo"] == 0


@pytest.mark.parametrize("form", ["lines", "database"])
def test_evidence_match_gives_the_rows_context_and_expanded_wording(
    work, tmp_path, abbrev_pdf, form
):
    header, lines = ei.build_library(library(tmp_path), "2026-12-08", fake_run)
    _, recs = ei.split_lines(lines)
    recs[1][3]["context"] = "Widgets in adults"
    if form == "lines":
        with open(work.p("library.jsonl.gz"), "wb") as f:
            f.write(ei.pack(header, lines))
    else:
        if not ei.has_fts5():
            pytest.skip("this Python's sqlite3 has no FTS5")
        ei.write_db(work.p("library.db"), header, lines)
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=ZZ check; borderline; months", "--tag", "1=" + NICE_TAG,
        "--row", "1=" + recs[0][3]["id"],
    )  # fmt: skip
    claim = out["claims"][0]
    row = claim["rows"][0]
    assert list(row)[-4:] == ["context", "text", "expanded", "unexplained"]
    assert row["context"] == "Widgets in adults" and row["unexplained"] == ["ZZ", "NG999"]
    assert (
        row["expanded"].startswith("Consider a ZZ check")
        and "widget drive gear (WDG)" in row["expanded"]
    )
    assert "abbr" not in row
    cited = claim["cited"][0]
    assert cited["expanded"] == recs[0][3]["expanded"] and "context" not in cited
    assert "unexplained" not in cited


@pytest.mark.parametrize("form", ["lines", "database"])
def test_evidence_match_says_a_row_is_disputed_with_the_other_reading(
    work, tmp_path, abbrev_pdf, form
):
    """Issue #344: a row two readings disagree on comes with its kinds and the other's wording,
    from the lines and from the database alike."""
    header, lines = ei.build_library(library(tmp_path), "2026-12-08", fake_run)
    _, recs = ei.split_lines(lines)
    recs[0][3]["disputed"] = ["figures", "words"]
    recs[0][3]["second_text"] = "Consider a widget count at 5-10 turns."
    if form == "lines":
        with open(work.p("library.jsonl.gz"), "wb") as f:
            f.write(ei.pack(header, lines))
    else:
        if not ei.has_fts5():
            pytest.skip("this Python's sqlite3 has no FTS5")
        ei.write_db(work.p("library.db"), header, lines)
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=ZZ check; borderline; months", "--tag", "1=" + NICE_TAG,
        "--row", "1=" + recs[0][3]["id"],
    )  # fmt: skip
    claim = out["claims"][0]
    for row in (claim["cited"][0],) + tuple(
        r for r in claim["rows"] if r["row"] == recs[0][3]["id"]
    ):
        assert row["disputed"] == ["figures", "words"]
        assert row["second_text"] == "Consider a widget count at 5-10 turns."
        assert row["status"] != "confirmed"
    others = [r for r in claim["rows"] if r["row"] != recs[0][3]["id"]]
    assert all("disputed" not in r and "second_text" not in r for r in others)


def test_a_database_from_before_the_new_columns_reads_as_before(work, tmp_path, abbrev_pdf):
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    header, lines = ei.build_library(library(tmp_path), "2026-12-08", fake_run)
    ei.write_db(work.p("library.db"), header, lines)
    db = sqlite3.connect(work.p("library.db"))
    old = ", ".join(ei.lf.db_columns(2))  # the columns of DB_VERSION 2 (c2d89c1)
    kinds = ", ".join("%s %s" % (n, k) for n, k, v in ei.lf.ROW_COLUMNS if v <= 2)
    db.executescript(
        "create table old as select rowid as n, %s from rows order by rowid; drop table rows;"
        "create table rows(%s); insert into rows(rowid, %s) select n, %s from old; drop table old;"
        "update meta set value = '2' where key = 'v';" % (old, kinds, old, old)
    )
    db.commit()
    assert "expanded" not in {r[1] for r in db.execute("pragma table_info(rows)")}
    db.close()
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=ZZ check; borderline; months", "--tag", "1=" + NICE_TAG,
    )  # fmt: skip
    row = out["claims"][0]["rows"][0]
    assert not {"context", "expanded", "unexplained"} & set(row) and row["text"]


def test_a_paraphrased_row_never_carries_the_wording_written_out():
    row = {"context": "Widgets", "expanded": "Widget drive gear (WDG).", "unexplained": "A1; B2"}
    assert cme._row_extras(row, {"wording": "paraphrase"}) == {}
    told = dict(row, disputed="figures", second_text="A widget reading.")
    assert cme._row_extras(dict(told, wording="paraphrase"), None) == {}
    assert cme._row_extras(told, {})["disputed"] == ["figures"]
    assert cme._row_extras(dict(row, wording="paraphrase"), None) == {}
    assert cme._row_extras(row, {}) == {
        "context": "Widgets",
        "expanded": "Widget drive gear (WDG).",
        "unexplained": ["A1", "B2"],
    }
