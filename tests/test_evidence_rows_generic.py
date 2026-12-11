# SPDX-License-Identifier: MIT
"""Issue #282 (part of #255): the AI pass for a guideline no rule reads. Which pages the model
is given, its answer read as rows in the publisher's own grades, and those rows in the
library's index and database. Every text here is generated; none is a guideline's."""

import json
import os
import sqlite3
import subprocess

from test_evidence import ei
from test_evidence_rows_esc import er

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROSE = "Widgets have been turned since the first lathe.\nA gear is a wheel with teeth."
STATEMENTS = (
    "Recommendations 2.1\n"
    "1. We recommend a widget count in adults with a loose gear.\n"
    "Strong recommendation/Moderate certainty of evidence\n"
    "2. One should oil the axle before the count.\n"
    "Ungraded good practice statement"
)


def line(page, text, strength="strong", **kw):
    return json.dumps(dict({"page": page, "text": text, "strength": strength}, **kw))


# ---------------------------------------------------------------- what the model reads


def test_the_pass_reads_the_pages_with_marks_of_a_recommendation():
    one_mark = PROSE + "\nThe panel made a strong recommendation once."
    plain = [PROSE, STATEMENTS, one_mark, "Statement 4\nA widget is advised (Grade B)."]
    assert er.generic_pass_pages(plain) == [2, 4]
    assert er.generic_pass_pages(plain, least=1) == [2, 3, 4]
    pair = "Oil the axle. Strong, High\nCount the widgets. Weak, very low"  # a grade as a pair
    assert er.generic_pass_pages([PROSE, pair]) == [2]
    text = er.generic_pass_text(plain)
    assert text.count("=== page") == 2 and "=== page 2 · reading order ===" in text
    assert "first lathe" not in text and "oil the axle" in text
    # a table's page is given as -layout has it too, its wide gaps cut
    whole = ["", "A widget count%40s%s" % ("", "Strong"), "", ""]
    both = er.generic_pass_text(plain, whole, [2, 9])
    assert both.count("=== page") == 2 and "A widget count    Strong" in both
    assert er._page_spans([3, 4, 5, 8, 10, 11]) == "3-5,8,10-11"
    # with a window, only the lines near a mark, and a line for what was left out
    long = "\n".join(
        ["Prose line %d." % n for n in range(9)] + [STATEMENTS] + ["Tail %d." % n for n in range(6)]
    )
    cut = er.generic_pass_text([long], pages=[1], window=1).splitlines()
    assert cut[1:4] == [er.GENERIC_CUT, "Prose line 8.", "Recommendations 2.1"]
    assert cut[-4:] == ["Tail 0.", "Tail 1.", "Tail 2.", er.GENERIC_CUT] and len(cut) == 12


def test_read_generic_prints_the_pages_and_their_size(monkeypatch, capsys):
    plain = [PROSE, STATEMENTS, PROSE]
    monkeypatch.setattr(
        er,
        "pdf_pages",
        lambda path, layout=False, **kw: ["L" + p for p in plain] if layout else plain,
    )
    assert er.main(["read", "WGS widgets 2031.pdf", "--generic"]) == 0
    out, err = capsys.readouterr()
    assert out.startswith("=== page 2 · reading order ===") and "whole page" not in out
    assert err.startswith("1 of 3 pages (2), ")
    assert er.main(["read", "WGS widgets 2031.pdf", "--generic", "--layout", "--pages", "1-2"]) == 0
    out, err = capsys.readouterr()
    assert out.count("=== page") == 4 and "=== page 1 · whole page ===\nLWidgets" in out
    assert err.startswith("2 of 3 pages (1-2), ")


# ---------------------------------------------------------------- its answer as rows


def test_an_answer_is_read_as_rows_in_the_publishers_own_grades():
    answer = "\n".join(
        [
            "```json",
            line(
                4,
                "We recommend a widget\n count in adults.",
                number="2.1-1",
                section="Recommendations 2.1",
                context="Adults with a loose gear",
                certainty="moderate",
                grade="Strong recommendation/Moderate certainty of evidence",
            ),
            line(
                4, "One should oil the axle.", "", context="", unsure=True, note="cut at the foot"
            ),
            line(0, "No page."),
            line(5, "  "),
            json.dumps({"page": 5, "text": "An ESC line.", "class": "I", "level": "A"}),
            json.dumps({"page": 5, "text": "No strength named."}),
            "not json",
            "```",
        ]
    )
    assert er.is_generic(answer)
    rows, problems = er.generic_rows(answer)
    assert rows == [
        {
            "page": 4,
            "section": "Recommendations 2.1",
            "text": "We recommend a widget count in adults.",
            "strength": "strong",
            "level": "moderate",
            "source": "ai",
            "confirmed": 0,
            "unsure": False,
            "number": "2.1-1",
            "certainty": "moderate",
            "grade": "Strong recommendation/Moderate certainty of evidence",
            "context": "Adults with a loose gear",
        },
        {
            "page": 4,
            "section": None,
            "text": "One should oil the axle.",
            "strength": None,
            "level": None,
            "source": "ai",
            "confirmed": 0,
            "unsure": True,
            "context": "",
        },
    ]
    assert [p.split(": ")[1] for p in problems] == [
        "page 0",
        "no text",
        "not a line of the generic brief",
        "not a line of the generic brief",
        "not a JSON object",
    ]
    # an ESC answer is not a generic one, and neither is an empty file
    esc = json.dumps({"page": 1, "text": "x", "class": "I", "level": "A", "strength": "I"})
    assert not er.is_generic(esc) and not er.is_generic("") and not er.is_generic("[1]")


def test_the_answer_gives_the_rows_of_a_document_no_rule_reads(tmp_path):
    path = tmp_path / "WGS widgets 2031.ai.jsonl"
    path.write_text(
        "\n".join(
            [
                line(7, "We suggest a spare gear at >_20 turns.", "weak", certainty="low"),
                line(3, "We recommend a widget count.", number="1"),
                line(3, "We recommend a  widget count.", number="1"),  # said twice
                line(3, "We recommend a widget count.", number="1", context="Children"),
                "not json",
            ]
        ),
        encoding="utf-8",
    )
    rows, report = er.with_ai([], str(path))
    assert [(r["page"], r["source"], r["confirmed"]) for r in rows] == [(3, "ai", 0)] * 2 + [
        (7, "ai", 0)
    ]
    assert rows[2]["text"] == "We suggest a spare gear at ≥20 turns."  # its signs put right
    assert report == {
        "rule": 0,
        "ai": 4,
        "agree": 0,
        "disagree": [],
        "rule_only": 0,
        "ai_only": 3,
        "ai_unsure": 0,
        "problems": 1,
    }


def test_a_document_that_sets_out_no_recommendations_gives_no_rows(tmp_path):
    path = tmp_path / "WGS review 2031.ai.jsonl"
    path.write_text(json.dumps({"none": "a review: no statements of its own"}), encoding="utf-8")
    rows, report = er.with_ai([], str(path))
    assert rows == [] and (report["ai"], report["ai_only"], report["problems"]) == (0, 0, 0)


def test_a_rules_rows_stand_and_the_answer_is_held(tmp_path):
    """Two readings in unlike grades are not compared: the rule's rows are not lost to an
    answer under the generic brief (an ESC answer leaves out what the model did not read)."""
    rule = [{"page": 1, "text": "Offer a widget count.", "strength": "offer"}]
    path = tmp_path / "x.ai.jsonl"
    path.write_text(line(1, "We recommend a widget count."), encoding="utf-8")
    rows, report = er.with_ai(rule, str(path))
    assert rows == rule and report["held"] is True
    assert (report["ai"], report["rule_only"], report["ai_only"]) == (1, 1, 0)


def test_a_compound_mark_not_parted_is_kept_as_the_strength():
    answer = line(2, "Turn the widget twice.", "", grade="3c/X; LoA 9.1")
    rows, problems = er.generic_rows(answer)
    assert problems == [] and (rows[0]["strength"], rows[0]["level"]) == ("3c/X; LoA 9.1", None)
    parted = line(2, "Turn the widget twice.", "3", certainty="c", grade="3c/X")
    assert [(r["strength"], r["level"]) for r in er.generic_rows(parted)[0]] == [("3", "c")]


def test_an_arrow_against_its_words_marks_the_row_unsure(tmp_path):
    assert er.arrows_disagree("Strong against widgets ↑↑")
    assert er.arrows_disagree("Weak for widgets ⇓")
    assert not er.arrows_disagree("Strong against widgets ↓↓")
    assert not er.arrows_disagree("Strong for widgets ↑↑") and not er.arrows_disagree(None)
    path = tmp_path / "x.ai.jsonl"
    path.write_text(
        "\n".join(
            [
                line(3, "Do not turn the widget.", "Strong against turning ↑↑"),
                line(5, "Turn the widget.", "Strong for turning ↑↑"),
                line(6, "Oil the gear.", "", grade="Weak for oiling ↓"),
            ]
        ),
        encoding="utf-8",
    )
    rows, report = er.with_ai([], str(path))
    assert [(r["page"], r["unsure"], r.get("arrows", False)) for r in rows] == [
        (3, True, True),
        (5, False, False),
        (6, True, True),
    ]
    assert report["arrows"] == [3, 6] and report["ai_unsure"] == 2


def test_an_answer_is_told_generic_by_any_line_and_as_a_list():
    first_bare = "\n".join(
        [json.dumps({"page": 1, "text": "Oil the axle."}), line(2, "We recommend a count.")]
    )
    assert er.is_generic(first_bare)
    assert er.is_generic(json.dumps([{"page": 2, "text": "Count.", "strength": "weak"}]))
    rows, _ = er.generic_rows(json.dumps([{"page": 2, "text": "Count.", "strength": "weak"}]))
    assert [r["strength"] for r in rows] == ["weak"]
    esc_first = "\n".join(
        [json.dumps({"page": 1, "text": "x", "class": "I", "level": "A"}), line(1, "Count.")]
    )
    assert not er.is_generic(esc_first)


def test_an_answer_that_gives_no_row_leaves_a_rules_rows(tmp_path):
    """Neither an empty or broken answer nor a generic answer the build does not take as one
    costs a rule its rows (an ESC answer that reads rows still leaves out the unread ones)."""
    rule = [{"page": 1, "text": "Offer a widget count.", "strength": "offer"}]
    path = tmp_path / "x.ai.jsonl"
    for text in ("", "not json\n", json.dumps({"page": 1, "text": "Count the widgets."})):
        path.write_text(text, encoding="utf-8")
        rows, report = er.with_ai(rule, str(path))
        assert [r["text"] for r in rows] == ["Offer a widget count."], text
        assert report["rule_only"] == 1 and report["ai_only"] == 0
    path.write_text(json.dumps({"none": "a review"}), encoding="utf-8")
    rows, report = er.with_ai(rule, str(path))
    assert rows == rule and report["held"] is True


# ---------------------------------------------------------------- in the library


def fake_run(cmd, **kw):
    return subprocess.CompletedProcess(cmd, 0, b"Widget passage one.\n\nWidget passage two.\n", b"")


def test_the_library_build_takes_the_answer_as_the_documents_rows(tmp_path):
    folder = tmp_path / "lib"
    (folder / "_rows").mkdir(parents=True)
    (folder / "WGS widgets 2031.pdf").write_bytes(b"%PDF w")
    (folder / "WGS gears 2031.pdf").write_bytes(b"%PDF g")
    module = ei.rows_module()
    real, pdf_pages = dict(module.PARSERS), module.pdf_pages
    try:
        module.pdf_pages = lambda path, **kw: [PROSE, STATEMENTS]  # read for the abbreviations
        for family in real:  # no rule reads either document
            module.PARSERS[family] = lambda path, reading: []
        before = ei.library_fingerprint(str(folder))
        (folder / "_rows" / "WGS widgets 2031.ai.jsonl").write_text(
            "\n".join(
                [
                    line(
                        2,
                        "We recommend a WDG count in adults.",
                        number="1.1",
                        section="Counting",
                        context="Adults with a loose gear",
                        certainty="moderate",
                    ),
                    line(2, "One should oil the axle.", "", section="Counting", context=""),
                ]
            ),
            encoding="utf-8",
        )
        assert ei.library_fingerprint(str(folder)) != before
        header, lines = ei.build_library(str(folder), "2026-12-10", fake_run, rows=module)
    finally:
        module.PARSERS.update(real)
        module.pdf_pages = pdf_pages
    by = {d["file"]: d for d in header["documents"]}
    read, unread = by["WGS widgets 2031.pdf"], by["WGS gears 2031.pdf"]
    assert (read["rows"], read["rows_family"]) == (2, "ai") and "rows" not in unread
    assert read["rows_ai"] == {
        "ai": 2,
        "agree": 0,
        "rule_only": 0,
        "ai_only": 2,
        "problems": 0,
        "disagree": [],
    }
    _, recs = ei.split_lines(lines)
    one, two = [r[3] for r in recs]
    assert (one["source"], one["confirmed"], one["strength"], one["level"]) == (
        "ai",
        0,
        "strong",
        "moderate",
    )
    assert one["number"] == "1.1" and one["id"].endswith(":1.1")
    assert one["context"] == "Adults with a loose gear" and "context" not in two
    assert (two["strength"], two["level"], two["number"]) == (None, None, None)
    assert recs[0][1] == "p. 2 · Counting · 1.1"
    said = ei.summary(header, lines, "x", b"")
    assert said["rows_by_source"] == {"ai": 2}
    assert said["rows_by_family"] == {"ai": {"documents": 1, "rows": 2}}
    assert "widget" not in json.dumps(said["rows_ai"]).lower().replace("wgs widgets", "")
    if not ei.has_fts5():
        return
    db = tmp_path / "library.db"
    ei.write_db(str(db), header, lines)
    with sqlite3.connect(str(db)) as con:
        got = con.execute(
            "select page, number, strength, level, family, source, confirmed, context from rows"
        ).fetchall()
    assert got == [
        (2, "1.1", "strong", "moderate", "ai", "ai", 0, "Adults with a loose gear"),
        (2, None, None, None, "ai", "ai", 0, None),
    ]
    # the abbreviation pass reaches these rows: the one no source explained is asked about
    todo = er.abbrev_todo(str(db))
    assert [(t["row"], t["ask"]) for t in todo] == [(one["id"], ["WDG"])]


def test_the_build_says_a_generic_answer_was_held(tmp_path):
    # a NICE file: a graded or BTS one has the answer merged (issue #344)
    folder = tmp_path / "lib"
    (folder / "_rows").mkdir(parents=True)
    (folder / "NICE widgets 2031.pdf").write_bytes(b"%PDF w")
    (folder / "_rows" / "NICE widgets 2031.ai.jsonl").write_text(
        line(1, "We recommend a widget count."), encoding="utf-8"
    )
    module = ei.rows_module()
    real, pdf_pages = dict(module.PARSERS), module.pdf_pages
    try:
        module.pdf_pages = lambda path, **kw: [PROSE]
        for family in real:  # a rule reads the document
            module.PARSERS[family] = lambda path, reading: [
                {"page": 1, "text": "Offer a widget count.", "strength": "offer"}
            ]
        header, lines = ei.build_library(str(folder), "2026-12-10", fake_run, rows=module)
    finally:
        module.PARSERS.clear()
        module.PARSERS.update(real)
        module.pdf_pages = pdf_pages
    doc = header["documents"][0]
    assert doc["rows"] == 1 and doc["rows_family"] != "ai"
    assert doc["rows_ai"]["held"] is True and doc["rows_ai"]["rule_only"] == 1
    assert "arrows" not in doc["rows_ai"]
    _, recs = ei.split_lines(lines)
    assert [(r[2], r[3]["source"]) for r in recs] == [("Offer a widget count.", "rule")]


def test_the_brief_names_what_the_build_reads():
    with open(os.path.join(ROOT, "docs", "guideline-ai-pass.md"), encoding="utf-8") as f:
        brief = f.read()
    for field in er.GENERIC_FIELDS:
        assert '"%s"' % field in brief, field
    for word in ("evidence_rows.py read", "--generic", er.AI_FOLDER, er.AI_SUFFIX):
        assert word in brief, word
    assert '"class"' not in brief.split("## The brief")[1]  # what tells it from an ESC answer
