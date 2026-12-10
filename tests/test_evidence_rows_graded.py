# SPDX-License-Identifier: MIT
"""Issue #264 (part of #249): statements with a strength marker (GRADE, KDIGO, EASL/Baveno,
ESMO) as rows, by rule. evidence_rows.py does not ship; every text here is generated in the
families' shapes, none is a guideline's."""

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)

RUNNING = "Widget Society guideline on widget disease 2031"


def pages(*bodies):
    """Pages as pdftotext gives them without -layout, each with a running title and a page
    number, which are page furniture."""
    return [
        "\n".join([RUNNING, ""] + list(b) + ["", str(i)]) + "\n" for i, b in enumerate(bodies, 1)
    ]


def test_kdigo_labelled_recommendations_with_grade_and_number():
    rows = er.graded_rows(
        pages(
            [
                "Chapter 3. Treatment",
                "Recommendation 3.6.1: In adults with widget disease, we recommend a widget",
                "inhibitor. If the inhibitor is not tolerated, use a widget blocker (1B).",
                "Practice Point 3.6.1: Check the widget count after 4 weeks.",
                "3.6.2: We suggest a lower widget target in children (2C).",
                "3.6.3: Monitor widgets after a change of dose. (Not",
                "Graded)",
            ]
        )
    )
    assert rows[0] == {
        "page": 1,
        "number": "3.6.1",
        "text": "In adults with widget disease, we recommend a widget inhibitor. If the inhibitor "
        "is not tolerated, use a widget blocker (1B)",
        "strength": "strong",
        "certainty": "B",
        "grade": "1B",
    }
    assert [(r["number"], r["strength"], r["certainty"]) for r in rows[1:]] == [
        ("3.6.2", "weak", "C"),
        ("3.6.3", "not graded", None),
    ]
    # a practice point carries no marker, so it is no row; the running title is not in any row
    assert not any("Practice Point" in r["text"] or RUNNING in r["text"] for r in rows)


def test_a_statement_over_a_page_break_keeps_its_start():
    rows = er.graded_rows(
        pages(
            ["4.1. In patients with widget failure, widget transfusion should be offered"],
            ["promptly and repeated when needed (LoE 2; strong recommendation; 98% agreement)."],
            ["Widgets are common."],  # three pages, so the running title is known as furniture
        )
    )
    assert len(rows) == 1
    row = rows[0]
    assert (row["page"], row["number"], row["strength"], row["certainty"]) == (
        1,
        "4.1",
        "strong",
        "LoE 2",
    )
    assert row["text"].startswith("In patients with widget failure") and "\n" not in row["text"]
    assert row["grade"] == "LoE 2; strong recommendation; 98% agreement"


def test_easl_and_baveno_statements_bullets_and_a_statement_without_strength():
    rows = er.graded_rows(
        pages(
            [
                "5.1. Widget bleeding is defined by bleeding from a widget (LoE 4; new; 85%",
                "agreement).",
                "\x02 Widget pumps should be stopped in refractory widget overload (I;1).",
                "• The decision to start widget therapy should be individual (II-2;2).",
            ]
        )
    )
    assert [(r["number"], r["strength"], r["certainty"]) for r in rows] == [
        ("5.1", None, "LoE 4"),
        (None, "strong", "I"),
        (None, "weak", "II-2"),
    ]
    assert rows[1]["text"].startswith("Widget pumps")


@pytest.mark.parametrize(
    "marker, strength, certainty",
    [
        ("(strong recommendation, moderate certainty evidence)", "strong", "moderate"),
        ("[weak recommendation, very low certainty of evidence]", "weak", "very low"),
        ("(Conditional Recommendation, Low Certainty\nof Evidence)", "conditional", "low"),
        ("(Strong recommendation; high-quality evidence)", "strong", "high"),
        ("(moderate quality evidence; weak recommendation)", "weak", "moderate"),
        ("(GRADE 2C, strong agreement)", "weak", "C"),
        ("(Grade 1A)", "strong", "A"),
        ("[II, B]", "B", "II"),
    ],
)
def test_the_markers_of_each_family(marker, strength, certainty):
    rows = er.graded_rows(
        pages(["12. In adults with widget disease, we suggest widgets " + marker])
    )
    assert [(r["strength"], r["certainty"], r["number"]) for r in rows] == [
        (strength, certainty, "12")
    ]
    assert rows[0]["text"].endswith(" ".join(marker.split()))


def test_unlabelled_statement_is_its_last_sentence_not_the_prose_before_it():
    rows = er.graded_rows(
        pages(
            [
                "Widgets were studied in three trials.12,13 The results were consistent.",
                "Widget counts should be measured before",
                "treatment (strong recommendation, low quality evidence).",
            ]
        )
    )
    assert [r["text"] for r in rows] == [
        "Widget counts should be measured before treatment "
        "(strong recommendation, low quality evidence)"
    ]


def test_a_bullet_that_goes_on_its_lead_in_and_a_list_after_the_marker():
    rows = er.graded_rows(
        pages(
            [
                "4.1.1: We suggest strategies that may reduce widget costs include:",
                "• limiting widget induction to high-risk patients (2C);",
                "• using generic",
                "widgets (2D);",
                "Recommendation 3.7.2: We recommend a widget inhibitor for the following (1A):",
                " a widget count above 20, or",
                " widget failure, irrespective",
                "of the count.",
                "Practice Point 3.7.3: Widget inhibitors need no extra monitoring.",
            ]
        )
    )
    assert [(r["number"], r["text"]) for r in rows] == [
        (
            "4.1.1",
            "We suggest strategies that may reduce widget costs include: limiting widget "
            "induction to high-risk patients (2C)",
        ),
        (
            "4.1.1",
            "We suggest strategies that may reduce widget costs include: using generic "
            "widgets (2D)",
        ),
        (
            "3.7.2",
            "We recommend a widget inhibitor for the following (1A): a widget count above "
            "20, or widget failure, irrespective of the count.",
        ),
    ]


def test_a_second_marker_in_the_same_clause_extends_the_row():
    rows = er.graded_rows(
        pages(
            [
                "3.3.1: We suggest widgets in the perioperative setting (2C) or in patients",
                "with widget shock (2B).",
                "3.3.2: We recommend a widget target of 6 to 8 (1C).",
            ]
        )
    )
    assert [(r["number"], r["grade"]) for r in rows] == [("3.3.1", "2C; 2B"), ("3.3.2", "1C")]
    assert rows[0]["text"].endswith("or in patients with widget shock (2B)")
    assert rows[0]["strength"] == "weak"  # the first marker's


def test_sentences_about_the_grading_system_are_left_out():
    rows = er.graded_rows(
        pages(
            [
                "A strong recommendation indicates that most patients would want the widget",
                "(strong recommendation, high quality evidence).",
                "",
                "Recommendations were graded as 1 or 2 and evidence as A to D (1A).",
                "",
                "We recommend widgets for adults with widget disease (1A).",
            ]
        )
    )
    assert [r["text"] for r in rows] == ["We recommend widgets for adults with widget disease (1A)"]


def test_a_summary_before_the_body_gives_one_row():
    statement = ["Recommendation 2.1.1: We recommend widgets for adults with widget disease (1A)."]
    rows = er.graded_rows(pages(["Summary"] + statement, ["Body"] + statement))
    assert [(r["page"], r["number"]) for r in rows] == [(1, "2.1.1")]


def test_numbers_inside_a_statement_are_not_its_start():
    rows = er.graded_rows(
        pages(
            [
                "7. In adults with widget disease, we suggest a widget dose of",
                "2.5 mg/kg, repeated after",
                "3 days if the count stays low (2B).",
            ]
        )
    )
    assert [(r["number"], r["text"][:20]) for r in rows] == [("7", "In adults with widge")]


def test_no_rows_from_a_document_without_markers():
    assert er.graded_rows(pages(["We recommend widgets.", "Widgets are fine (Table 1)."])) == []


def test_graded_is_a_family_of_the_command_line(tmp_path, capsys, monkeypatch):
    (tmp_path / "KDIGO widgets 2031.pdf").write_text("x")
    fake = pages(["2.2.1: We recommend widgets for adults with widget disease (1B)."])
    monkeypatch.setitem(er.PARSERS, "graded", lambda p: er.graded_rows(fake))
    assert er.main(["graded", str(tmp_path)]) == 0
    assert "| KDIGO widgets 2031.pdf | 1 | 1 | strong 1 | 0 |" in capsys.readouterr().out


def test_lettered_items_take_their_lead_in_and_number():
    rows = er.graded_rows(
        pages(
            [
                "7.5. Evidence of widget cure exists for the following causes:",
                "a. Widget excess: sustained widget abstinence (LoE 1; new;",
                "94% agreement).",
                "b. Widget infection: lasting suppression (LoE 2; new; 90% agreement).",
            ]
        )
    )
    assert [(r["number"], r["text"][:60]) for r in rows] == [
        ("7.5a", "Evidence of widget cure exists for the following causes: Wid"),
        ("7.5b", "Evidence of widget cure exists for the following causes: Wid"),
    ]


def test_a_bullet_cut_by_a_column_break_reads_whole():
    rows = er.graded_rows(
        pages(
            [
                "Recommendations:",
                "• All patients with painful widget lesions should be offered",
                "",
                "Widget therapy and the dose should be 8 units [I, A].",
            ]
        )
    )
    assert [r["text"] for r in rows] == [
        "All patients with painful widget lesions should be offered Widget therapy and the dose "
        "should be 8 units [I, A]"
    ]
