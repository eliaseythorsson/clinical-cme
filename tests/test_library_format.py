# SPDX-License-Identifier: MIT
"""Issue #369 (ADR 0029): one module owns the evidence library's format,
`cme_engine/library_format.py`. A row made by the builder reads the same in every form (the
line, the database's columns, the engine's row); a database or cards file of an older version is
read by its version, one of a newer version for what this engine knows, with one line saying to
update the plugin; the builder finds the module beside itself before the plugin's. Every text
here is generated; none is a guideline's."""

import gzip
import json
import os
import shutil
import sqlite3

import pytest

from conftest import ENGINE
from examples import cme
from test_evidence import ei
from test_evidence_cards import BLUEPRINT, index

lf = ei.lf
fts5 = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

# a parser's dicts, family by family, with every field each family gives (evidence_rows.py)
PARSED = {
    "nice": {
        "page": 3,
        "text": "Offer a widget count to adults with sprocket pain.",
        "number": "1.2.3",
        "section": "1.2 Counting widgets",
        "dated": "2031",
        "strength": "offer",
    },
    "graded": {
        "page": 4,
        "text": "We recommend a gizmo infusion for widget carriers.",
        "strength": "strong",
        "certainty": "B",
        "grade": "1B",
        "number": "4.1",
        "disputed": ["certainty"],
        "second_text": "We suggest a gizmo infusion for widget carriers.",
    },
    "esc": {
        "page": 7,
        "text": "A flange scan is recommended when widget counts are low.",
        "class": "I",
        "level": "B",
        "section": "Recommendations for imaging",
        "source": "rule+ai",
        "confirmed": True,
    },
    "bts": {
        "page": 9,
        "text": "Consider a cog test in gadget failure.",
        "strength": "conditional",
        "grade": "C",
    },
    "ai": {
        "page": 11,
        "text": "Widget clinics should see carriers yearly.",
        "strength": "LoE 2; weak recommendation",
        "grade": "LoE 2; weak recommendation; 100% agreement",
        "source": "ai",
    },
}
# what the abbreviation and context passes write beside a row (issue #324)
ABBREV = {
    "context": "Adults",
    "expanded": "Offer a widget count (WC) to adults with sprocket pain.",
    "abbr": [["WC", "widget count", "legend"]],
    "unexplained": ["QQ", "ZZ"],
}


def lines_of_every_family():
    lines = []
    for n, (family, parsed) in enumerate(sorted(PARSED.items())):
        (line,) = ei.rows_module().row_lines(n, "%016x" % n, [parsed], family)
        if family == "nice":
            line[3].update(ABBREV)
        lines.append(line)
    return lines


def test_a_row_reads_the_same_as_a_line_as_columns_and_as_the_engines_row(tmp_path):
    lines = lines_of_every_family()
    graded = next(line[3] for line in lines if line[3]["family"] == "graded")
    assert (graded["level"], graded["grade"]) == ("B", "1B")  # the marker as printed, kept
    assert "grade" not in next(line[3] for line in lines if line[3]["family"] == "nice")
    for line in lines:
        assert lf.is_row(line) and lf.read_line(line)[3] is line[3]
        document, text, fields = lf.row_from_columns(lf.db_columns(), lf.row_to_columns(line))
        assert (document, text, fields) == (line[0], line[2], line[3]), line[3]["family"]
    assert not lf.is_row([0, "p. 1", "A passage."])
    # the same through a database the engine opens
    if not ei.has_fts5():
        return
    docs = [{"tag": "T%d 2031" % n, "sha": "%016x" % n, "rows": 1} for n in range(len(lines))]
    work = tmp_path / "w"
    work.mkdir()
    ei.write_db(str(work / lf.DB_FILE), ei.header_of("personal", "2031-01-01", docs), lines)
    db, header = cme.open_db(str(work))
    try:
        index = cme.DbIndex("personal", header, db)
        for line in lines:
            assert index.row_by_id(line[3]["id"]) == (line[3], line[0], line[2])
    finally:
        db.close()
    lines_index = cme.LinesIndex("personal", header, lines)
    assert lines_index.row_by_id(lines[0][3]["id"]) == (lines[0][3], lines[0][0], lines[0][2])


def test_the_row_id_is_made_and_split():
    key = lf.row_key(None, "A row without a number.")
    assert key.startswith("t") and len(key) == 11 and lf.row_key("1.2", "x") == "1.2"
    assert lf.make_row_id("abc", "1.2") == "abc:1.2"
    assert lf.make_row_id("abc", "1.2", 2) == "abc:1.2~2"
    assert lf.split_row_id("abc:1.2~2") == ("abc", "1.2~2")


def test_each_database_version_has_its_columns():
    assert lf.db_columns(1) == ()
    assert lf.db_columns(2)[-1] == "confirmed" and "context" not in lf.db_columns(2)
    assert "abbr" in lf.db_columns(3) and "disputed" not in lf.db_columns(3)
    assert "second_text" in lf.db_columns(4) and "grade" not in lf.db_columns(4)
    assert lf.db_columns(lf.DB_VERSION) == lf.db_columns(lf.DB_VERSION + 7)
    assert lf.db_version({"v": "4"}) == 4 and lf.db_version({}) == 1


# ---------------------------------------------------------------- versions the engine reads


def graded_library(work, version=None, more=None):
    """A library database in the work folder with one graded row of grade "1B", written as
    `version` would have it (the columns that version has; `more` columns a newer one adds)."""
    header, lines = index()
    for line in lines:
        if lf.is_row(line) and line[0] == 0:
            line[3]["grade"] = "1B"
    path = work.p(lf.DB_FILE)
    ei.write_db(path, header, lines)
    if version is None:
        return
    db = sqlite3.connect(path)
    keep = lf.db_columns(version)
    if not keep:  # DB_VERSION 1: passages alone (issue #247)
        db.executescript("drop table rows; drop table rows_fts;")
        db.execute("update meta set value = ? where key = 'v'", (str(version),))
        db.commit()
        db.close()
        return
    kinds = ", ".join("%s %s" % (n, k) for n, k, _ in lf.ROW_COLUMNS if n in keep)
    kinds += "".join(", %s text" % c for c in more or ())
    db.executescript(
        "create table old as select rowid as n, %s from rows order by rowid; drop table rows;"
        "create table rows(%s); insert into rows(rowid, %s) select n, %s from old; drop table old;"
        % (", ".join(keep), kinds, ", ".join(keep), ", ".join(keep))
    )
    db.execute("update meta set value = ? where key = 'v'", (str(version),))
    db.commit()
    db.close()


def match(work):
    return work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=sprocket therapy; pregnancy", "--tag", "1=WS widgets 2031",
    )  # fmt: skip


@fts5
def test_the_engine_gives_a_rows_grade_as_printed(work):
    graded_library(work)
    out = match(work)
    row = out["claims"][0]["rows"][0]
    assert row["grade"] == "1B" and row["level"] == "B" and "say" not in out
    assert list(row).index("grade") == list(row).index("level") + 1


@fts5
@pytest.mark.parametrize("version", [1, 2, 3, 4])
def test_an_older_database_is_read_by_its_version(work, version):
    graded_library(work, version=version)
    out = match(work)
    (said,) = out["indexes"]
    assert said["form"] == "database" and "say" not in out
    claim = out["claims"][0]
    if version == 1:  # no rows: the claim gets passages alone
        assert "rows" not in said and "rows" not in claim
        return
    assert said["rows"] == 10
    row = claim["rows"][0]
    assert "grade" not in row and row["level"] == "B" and row["read_by"] == "rule"
    assert row["text"].startswith("Do not offer sprocket therapy")
    # the fields of a later version are not there; those of its own are read
    assert not {"context", "expanded", "unexplained", "disputed", "second_text"} & set(row)


@fts5
def test_a_newer_database_is_read_for_what_the_engine_knows_and_says_so(work):
    graded_library(work, version=lf.DB_VERSION, more=["tomorrow"])
    db = sqlite3.connect(work.p(lf.DB_FILE))
    db.execute("update meta set value = ? where key = 'v'", (str(lf.DB_VERSION + 1),))
    db.commit()
    db.close()
    out = match(work)
    row = out["claims"][0]["rows"][0]
    assert row["grade"] == "1B" and "tomorrow" not in row
    assert "update the plugin" in out["say"] and "\n" not in out["say"]
    assert out["indexes"][0]["form"] == "database"


def cards_of(work, shape):
    """The library's topic cards in the work folder, in the shape of CARDS_VERSION 1 (`row`
    and `read_by`) or as built now; and a plan for its sub-topic."""
    header, lines = index()
    db = work.p("built.db")
    ei.write_db(db, header, lines)
    cards, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    os.remove(db)
    if shape == "old":
        cards[0]["v"] = 1
        for card in cards[1:]:
            for row in card["rows"]:
                row["row"], row["read_by"] = row.pop("id"), row.pop("source")
                row.pop("family")
                row["confirmed"] = bool(row["confirmed"])
    ei.write_cards(work.p(lf.CARDS_FILE), cards)
    points = BLUEPRINT["WID"]["subtopics"]["WID-01"]["WID-01a"]["points"]
    item = {"slot": "focused", "topic": "WID-01", "subtopic": {"id": "WID-01a", "points": points}}
    work.write("plan.json", {"items": [item]})
    return cards


@fts5
def test_cards_hold_the_plain_row(tmp_path):
    header, lines = index()
    rows = {line[3]["id"]: line[3] for line in lines if lf.is_row(line)}
    db = str(tmp_path / "l.db")
    ei.write_db(db, header, lines)
    cards, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    assert cards[0] == lf.cards_header("2031-01-02") and cards[0]["v"] == lf.CARDS_VERSION
    for card in cards[1:]:
        for row in card["rows"]:
            assert "row" not in row and "read_by" not in row
            fields = {k: v for k, v in row.items() if k not in ("rank", "matched", "text")}
            assert fields == rows[row["id"]]


@fts5
@pytest.mark.parametrize("shape", ["old", "new"])
def test_the_engine_reads_cards_of_either_shape_alike(work, shape):
    cards_of(work, shape)
    said = work.run_json("topic-cards", "--work", work.path)
    assert said["cards"] == 3 and "say" not in said
    got = work.read_json("topic_cards.json")["items"][0]["cards"]
    row = got[0]["rows"][0]
    assert row["row"].startswith("a" * 16 + ":") and row["read_by"] == "rule"
    assert row["status"] == "unconfirmed"
    # the cards' index of the ladder reads them alike
    out = match(work)
    (index_said,) = out["indexes"]
    assert index_said["source"] == "cards" and out["claims"][0]["rows"][0]["row"] == row["row"]
    assert "say" not in out


@fts5
def test_newer_cards_are_read_for_what_the_engine_knows_and_say_so(work):
    cards = cards_of(work, "new")
    cards[0]["v"] = lf.CARDS_VERSION + 1
    for card in cards[1:]:
        for row in card["rows"]:
            row["tomorrow"] = "a field of a later version"
    ei.write_cards(work.p(lf.CARDS_FILE), cards)
    said = work.run_json("topic-cards", "--work", work.path)
    assert said["cards"] == 3 and "update the plugin" in said["say"]
    row = work.read_json("topic_cards.json")["items"][0]["cards"][0]["rows"][0]
    assert "tomorrow" not in row
    out = match(work)
    assert "update the plugin" in out["say"]


def test_a_cards_file_damaged_inside_its_stream_reads_as_a_value_error(tmp_path):
    """Issue #384: zlib's own error from a damaged cards.jsonl.gz comes out as the ValueError
    read_cards_file promises, so the engine and the export say so instead of a traceback."""
    header = {"kind": lf.CARDS_KIND, "v": lf.CARDS_VERSION}
    card = {"point": "X-01a", "tag": "WS widgets 2031", "rows": [{"id": "a1:2.1", "text": "W."}]}
    lines = [header] + [dict(card, point="X-%02da" % n) for n in range(200)]
    plain = "".join(json.dumps(x) + "\n" for x in lines).encode("utf-8")
    packed = gzip.compress(plain)
    middle = len(packed) // 2
    flipped = bytes(b ^ 0xFF for b in packed[middle : middle + 32])
    path = tmp_path / "cards.jsonl.gz"
    path.write_bytes(packed[:middle] + flipped + packed[middle + 32 :])
    with pytest.raises(ValueError):
        lf.read_cards_file(str(path))


def test_a_row_confirmed_twice_in_one_file_keeps_its_latest_confirmation(tmp_path):
    """Two copies of confirmed.jsonl joined by hand (two devices) can name a row twice: the
    later date wins whichever line comes first; a line that is not a confirmation is passed over."""
    path = tmp_path / lf.CONFIRMED_FILE
    lines = [
        {"row": "a1:2.1", "sha": "a1", "tag": "WS widgets 2031", "date": "2031-03-01"},
        "not json",
        {"row": "a1:2.1", "sha": "a1", "tag": "WS widgets 2031", "date": "2031-01-01"},
        {"sha": "a1", "date": "2031-04-01"},  # no row
        {"row": "a1:1.4", "sha": "a1", "tag": "WS widgets 2031", "date": "2031-02-01"},
    ]
    path.write_text(
        "".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in lines),
        encoding="utf-8",
    )
    got = lf.read_confirmed_file(str(path))
    assert [(r["row"], r["date"]) for r in got] == [
        ("a1:1.4", "2031-02-01"),
        ("a1:2.1", "2031-03-01"),
    ]


# ---------------------------------------------------------------- where the builder finds it


def test_the_builder_finds_the_format_beside_itself_before_the_plugins(tmp_path):
    shutil.copy(os.path.join(ENGINE, "library_format.py"), str(tmp_path / "library_format.py"))
    beside = ei.load_format(str(tmp_path))
    assert os.path.dirname(beside.__file__) == str(tmp_path)
    assert not (tmp_path / "__pycache__").exists()  # no bytecode written beside it
    assert os.path.dirname(ei.lf.__file__) == ENGINE  # in the repository: the plugin's
    with pytest.raises(ImportError) as told:  # an old library workflow: what to add, exactly
        ei.load_format(str(tmp_path / "nowhere"))
    assert "curl -fsSL -o /tmp/library_format.py " + ei.FORMAT_URL in str(told.value)


def test_the_library_workflow_downloads_the_format_beside_the_scripts():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "docs", "library-template", ".github", "workflows", "index.yml")
    with open(path, encoding="utf-8") as f:
        workflow = f.read()
    rel = os.path.relpath(os.path.join(ENGINE, "library_format.py"), root).replace(os.sep, "/")
    assert "-o /tmp/library_format.py" in workflow and "/main/" + rel in workflow
    assert ei.FORMAT_URL in workflow


def test_a_library_document_and_a_claim_have_the_same_types_and_tiers():
    assert cme.LIBRARY_TYPES == cme.CLAIM_TYPES
