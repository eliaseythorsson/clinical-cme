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
    monkeypatch.setitem(er.PARSERS, "graded", lambda p, reading: er.graded_rows(fake))
    assert er.main(["graded", str(tmp_path), "--raw"]) == 0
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


def test_a_column_break_after_a_word_that_goes_on_is_inside_the_statement():
    """Issue #321: "in patients with", a blank, then a capitalised name in the next column."""
    rows = er.graded_rows(
        pages(
            [
                "Evidence-based Recommendations",
                "for Diagnosis of Widgets",
                "",
                "We suggest that WBLC be regarded as an",
                "acceptable alternative to SLB in patients with",
                "",
                "WLD of undetermined type in medical",
                "centers with experience (conditional",
                "recommendation, very low quality",
                "evidence).",
            ]
        )
    )
    assert [r["text"] for r in rows] == [
        "We suggest that WBLC be regarded as an acceptable alternative to SLB in patients with "
        "WLD of undetermined type in medical centers with experience (conditional "
        "recommendation, very low quality evidence)"
    ]


def test_a_sentence_reporting_another_guidelines_recommendation_is_not_a_row():
    """Issue #321: its grade is the other guideline's."""
    rows = er.graded_rows(
        pages(
            [
                "Telewidgets can be an alternative. Clinical practice guidelines recommend that",
                "adults with widget disease should be offered the choice of either (strong",
                "recommendation, moderate quality evidence).(796) A recent viewpoint agrees.",
                "",
                "A clinical practice guideline reported that telewidgets do as well, and",
                "recommended that adults be offered them (strong recommendation, moderate",
                "quality evidence).(797)",
                "",
                "We recommend that this guideline be read whole (strong recommendation, low",
                "quality evidence).",
            ]
        )
    )
    assert [r["text"][:30] for r in rows] == ["We recommend that this guideli"]


def test_the_status_labels_beside_a_tables_statements_are_left_out():
    """Issue #321: "Carryover", "Revised" and "New" beside each statement, on their own lines
    or at a line's end, in a document that has them."""
    body = [
        "114. For adult survivors of widgets, clinicians should give information.",
        "(good practice statement)",
        "",
        "Carryover",
        "",
        "115. For adults with widgets or widget shock",
        "Carryover",
        "who developed new impairments, we suggest follow-up. (conditional recommendation,",
        "low certainty evidence)",
        "118. We suggest that widgets be counted.",
        "Carryover.",
        "(conditional recommendation, low certainty evidence)",
        "119. For adults with widgets and widget shock Carryover",
        "and their families, we suggest offering written education before discharge.",
        "(conditional recommendation, very low certainty evidence)",
        "120. For adults in New",
        "Widgetshire, in a town that is New",
        "we suggest a new widget. (conditional recommendation, low certainty",
        "evidence)",
    ]
    rows = er.graded_rows(pages(body))
    by = {r["number"]: r["text"] for r in rows}
    assert by["119"].startswith("For adults with widgets and widget shock and their families,")
    assert by["115"].startswith("For adults with widgets or widget shock who developed")
    assert "Carryover" not in " ".join(by.values())
    assert by["120"].startswith("For adults in Widgetshire")  # the cost: a first line's last word
    assert "a town that is New we suggest" in by["120"]  # a later line keeps its last word
    # without such labels on lines of their own, a line's last word is the sentence's
    plain = er.graded_rows(pages(body[-4:]))
    assert plain[0]["text"].startswith("For adults in New Widgetshire")


def test_a_list_whose_bullets_stand_on_lines_of_their_own_is_read_after_the_marker():
    """Issue #323: the marker leads into a list set with each bullet on a line of its own and
    each item after a blank line; the list ends at a line after a blank that is not its
    bullet, and the next statement's bullet is not one of its items."""
    rows = er.graded_rows(
        pages(
            [
                "• Work-up for widget disease should include, depending on the",
                "context (LoE 4, strong recommendation):",
                "○",
                "",
                "History of widget use",
                "",
                "○",
                "",
                "Screening for widget tumours,",
                "including small ones",
                "",
                "○",
                "",
                "Testing for widget infection",
                "",
                "The natural history of widget disease is unknown.",
                "• Widgets should not be stopped in stable disease (LoE 3, weak recommendation).",
            ]
        )
    )
    assert [r["text"] for r in rows] == [
        "Work-up for widget disease should include, depending on the context (LoE 4, strong "
        "recommendation): History of widget use Screening for widget tumours, including small "
        "ones Testing for widget infection",
        "Widgets should not be stopped in stable disease (LoE 3, weak recommendation)",
    ]


def test_a_statement_whose_sign_came_apart_from_its_bar_is_left_out():
    """Issue #321: the at-least sign of the Journal of Hepatology's font is ">" with a bar
    under it; pdftotext can read the bar on a line of its own and the words around it out of
    order. Such a statement is left out (its first, whole reading is kept), never kept
    scrambled; one where the bar follows the sign on the next line is whole."""
    widgets = pages(
        [
            "• In adults with a widget count >",
            "−200 per ml, widget therapy is recommended (LoE 1, strong recommendation).",
            "• In children with a widget level >",
            "−20, widget therapy should be given (LoE 2, strong recommendation).",
        ],
        [
            "In adults with a widget count >",
            "−200 per ml, widget therapy is recommended (LoE 1, strong recommendation).",
            ">20, widget therapy should be given",
            "In children with a widget level −",
            "(LoE 2, strong recommendation).",
            "Widget counts are measured yearly (LoE 5, weak recommendation).",
            "−30% of widgets, and a fall by >",
            "Widget scores fall in responders (LoE 3).",
        ],
    )
    rows = er.graded_rows(widgets, bar_signs=True)
    texts = [(r["page"], r["text"]) for r in rows]
    assert texts == [
        (
            1,
            "In adults with a widget count > −200 per ml, widget therapy is recommended (LoE 1, "
            "strong recommendation)",
        ),
        (
            1,
            "In children with a widget level > −20, widget therapy should be given (LoE 2, "
            "strong recommendation)",
        ),
    ]
    assert er.clean_signs(texts[0][1], "EASL HBV 2025.pdf").startswith(
        "In adults with a widget count ≥200 per ml"
    )
    assert er.graded_scrambled("a\nwith a level −\nb") == [(0, 18)]
    # elsewhere a line may start with a negative figure: nothing is left out for it
    loose = [r["text"] for r in er.graded_rows(widgets)]
    assert len(loose) > len(rows)
    assert any(t.startswith("Widget counts are measured yearly") for t in loose)
    assert er.graded_scrambled("a count >\n−20 per ml") == []
