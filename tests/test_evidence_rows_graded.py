# SPDX-License-Identifier: MIT
"""The graded family (`graded_rows`, `graded`): statements with a strength marker (GRADE, KDIGO,
EASL/Baveno, ESMO) as rows, by rule (issue #264, part of #249), with the fixes of issues #330,
#334, #336, #338, #348 and #360 (ESGE's statements read by column and their labels, a statement's
parts, summary tables and their copies, a status column, ranges, page furniture) and the summary
pages a document's settings leave unread (after #344). evidence_rows.py does not ship; every
text here is generated in the families' shapes, none is a guideline's."""

import pytest

from conftest import load_script

er = load_script("evidence_rows")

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


MARK = "(Strong recommendation; moderate quality evidence)"


SUMMARY = "Widgets should be polished before every sprocket check. " + MARK


BODY = "Widgets should be polished before each check of the sprockets. " + MARK


def _pages():
    pages = ["Title page of the widget guideline.\n"] * 3
    pages += [SUMMARY + "\n"] + ["Summary goes on.\n"] * 3  # pages 4-7: the summary
    pages += [BODY + "\n"] + ["Body text on gadgets.\n"] * 3  # pages 8-11: the body
    return pages


def test_the_named_files_summary_pages_are_blank_and_keep_their_numbers():
    pages = _pages()
    out = er.without_summary(pages, "IAP 2025.pdf")
    assert len(out) == len(pages)
    assert out[3:7] == [""] * 4
    assert out[:3] == pages[:3] and out[7:] == pages[7:]
    assert er.without_summary(pages, "Other widgets 2025.pdf") == pages


def test_the_rows_of_the_named_file_come_from_the_body(monkeypatch):
    monkeypatch.setattr(er, "pdf_pages", lambda path, *a, **kw: _pages())
    named = er.graded("/library/IAP 2025.pdf")
    assert [(r["page"], r["strength"], r["certainty"]) for r in named] == [
        (8, "strong", "moderate")
    ]
    assert "each check" in named[0]["text"]
    # any other file is read as before: the summary's statement first
    other = er.graded("/library/Other widgets 2025.pdf")
    assert [r["page"] for r in other][0] == 4


def test_a_slice_that_starts_inside_a_line_has_no_bullet_at_its_start():
    page = (
        "Small widgets.—Widgets smaller than 6 mm\n"
        "do not need routine gear checks in owners at low risk (grade 1C; strong recommendation, "
        "low- or very-low-quality\n"
        "evidence). There is little direct\n"
        "evidence about gears in small widgets.\n"
        "Widgets of 6 mm or more should be checked\n"
        "at 12 months (grade 2A; weak recommendation, high-quality evidence.). These\n"
        "notes go on.\n"
    )
    rows = er.graded_rows([page])
    assert [(r["text"][:30], r["strength"]) for r in rows] == [
        ("Small widgets.—Widgets smaller", "strong"),
        ("Widgets of 6 mm or more should", "weak"),
    ]
    # the marker is read whole, its certainty a range printed with a hyphen
    assert rows[0]["text"].endswith("low- or very-low-quality evidence)")
    assert rows[0]["certainty"] == "low- or very-low"
    # the next statement starts at its own sentence, not at the hyphen left after the marker
    assert rows[1]["text"].endswith("high-quality evidence.)")


def test_a_slice_inside_a_line_is_still_no_bullet_when_the_marker_is_cut_short():
    # the guard on its own: a marker the parser reads only in part, then "- " in its line
    page = (
        "Widgets smaller than 6 mm need no gear checks (strong recommendation, low- and\n"
        "some evidence). These notes go on.\n"
        "Widgets of 6 mm or more should be checked at 12 months (weak recommendation, "
        "high-quality evidence).\n"
    )
    rows = er.graded_rows([page])
    assert [r["strength"] for r in rows] == ["strong", "weak"]
    assert rows[1]["text"].startswith("Widgets of 6 mm or more")


def test_a_bullet_at_a_lines_start_still_leads_in():
    rows = er.graded_rows(
        [
            "We suggest widget care that includes:\n"
            "• checking the gears (2D);\n"
            "• oiling the rods (2C).\n"
        ]
    )
    assert [r["text"] for r in rows] == [
        "We suggest widget care that includes: checking the gears (2D)",
        "We suggest widget care that includes: oiling the rods (2C)",
    ]


def test_esge_labels_number_the_statements():
    pages = [
        "MAIN RECO MMENDAT IONS\n"
        "1 ESGE recommends widget imaging in all patients with\n"
        "a gadget.\n"
        "Strong recommendation, moderate quality evidence.\n"
        "MR10 a ESGE suggests a widget scan after 3 years.\n"
        "Weak recommendation, low quality evidence.\n"
        "b ESGE recommends against routine widget biopsies.\n"
        "Strong recommendation, low quality evidence.\n"
    ]
    rows = er.graded_rows(pages)
    assert [(r["number"], r["text"][:28]) for r in rows] == [
        ("1", "ESGE recommends widget imagi"),
        ("10a", "ESGE suggests a widget scan "),
        (None, "ESGE recommends against rout"),
    ]


def test_headings_and_box_labels_before_a_statement_and_an_older_editions_statement():
    pages = [
        "Some prose about widgets ends here.\n\n"
        "Direct widget agents\n"
        "For low-risk widget procedures we suggest omitting the gadget\n"
        "dose (weak recommendation, low quality evidence).\n\n"
        "6.4 Widget intervals\n"
        "ESGE suggests widget intervals for different lengths.\n"
        "Weak recommendation, low quality evidence.\n\n"
        "RECO MMENDATION\n"
        "2020 statement\n"
        "ESGE recommends a written widget plan for each patient.\n"
        "Strong recommendation, low quality evidence.\n"
        "2013 statement\n"
        "ESGE recommends that the widget doctor writes the plan.\n"
        "Strong recommendation, low quality evidence.\n"
    ]
    rows = er.graded_rows(pages, headings=True)
    assert [(r["number"], r["text"][:26]) for r in rows] == [
        (None, "For low-risk widget proced"),
        (None, "ESGE suggests widget inter"),
        (None, "ESGE recommends a written "),
    ]
    # without the headings rule (a file read whole): a short heading line before an unnumbered
    # statement ends its paragraph (issue #336); a box's labels stay
    plain = er.graded_rows(pages)
    assert plain[0]["text"].startswith("For low-risk")
    assert plain[2]["text"].startswith("RECO MMENDATION")
    assert len(plain) == 4


def test_a_statement_after_a_marker_does_not_start_with_its_full_stop():
    pages = [
        "ESGE recommends widgets for all adults. Strong recommendation, low quality evidence. "
        "ESGE suggests gadgets for adults. Weak recommendation, low quality evidence.\n"
    ]
    rows = er.graded_rows(pages)
    assert rows[1]["text"].startswith("ESGE suggests gadgets")


def bbox(width, height, blocks):
    """`pdftotext -bbox-layout` output of one page: blocks of lines (x0, y0, x1, text), each
    line 8 points high, its words spread over it."""
    out = ['<page width="%s" height="%s">' % (width, height), "<flow>"]
    for lines in blocks:
        out.append('<block xMin="0" yMin="0" xMax="0" yMax="0">')
        for x0, y0, x1, text in lines:
            words = text.split()
            step = (x1 - x0) / len(words)
            out.append('<line xMin="%s" yMin="%s" xMax="%s" yMax="%s">' % (x0, y0, x1, y0 + 8))
            for i, w in enumerate(words):
                a = x0 + i * step
                out.append(
                    '<word xMin="%s" yMin="%s" xMax="%s" yMax="%s">%s</word>'
                    % (a, y0, a + step - 2, y0 + 8, w.replace("&", "&amp;"))
                )
            out.append("</line>")
        out.append("</block>")
    return "\n".join(out + ["</flow>", "</page>"])


def test_a_page_read_by_column():
    page = bbox(
        600,
        800,
        [
            [(40, 100, 280, "Left widgets one"), (40, 112, 280, "and two, broken by a wid-")],
            [(40, 124, 280, "get here.")],  # a block that goes on with no gap
            [(320, 60, 560, "Right gadgets first")],
            [(40, 200, 280, "Left again.")],
            [(40, 770, 560, "Running footer across the page")],  # below the footer line
        ],
    )
    (p,) = er.bbox_pages(page)
    split = er.column_split(p)
    assert 280 < split < 320
    left, right = er.column_text(p, split)
    assert left == "Left widgets one\nand two, broken by a widget here.\n\nLeft again.\n"
    assert right == "Right gadgets first\n"
    # a table across the page: no split, the page is read whole
    wide = bbox(600, 800, [[(40, 100 + 12 * i, 560, "widgetwidewidget")] for i in range(4)])
    (q,) = er.bbox_pages(wide)
    assert er.column_split(q) is None


def test_the_newer_column_of_an_old_against_new_table():
    left = "WSG Guideline 2015\n1. Widgets old (strong recommendation, low quality evidence)\n"
    right = "WSG Guideline 2022 (in bold)\n1. Widgets new.\nStrong recommendation, low quality evidence.\n"
    assert er.newer_column(left, right) == right
    assert er.newer_column(right, left) == right
    assert er.newer_column("a\n", "b\n") == "a\n\n\nb\n"


def test_revisited_is_a_status_label():
    lines = [
        "Recommendations",
        "Revisited",
        "New",
        "Carryover",
        "1. For adults with widgets Revisited",
        "and gadgets, we suggest a widget test. (conditional recommendation, low certainty",
        "evidence)",
    ]
    rows = er.graded_rows(["\n".join(lines) + "\n"])
    assert rows[0]["text"].startswith("For adults with widgets and gadgets")


@pytest.mark.parametrize(
    "marker, strength",
    [
        ("(LoE 2, strong consensus)", None),
        ("(LoE 3, consensus)", None),
        ("(LoE 2; new; 100% agreement)", None),
        ("(LoE 1, strong recommendation, strong consensus)", "strong"),
        ("(LoE 3, weak recommendation, strong consensus)", "weak"),
        ("(LoE 4, open recommendation, strong consensus)", "open"),
        ("(LoE 2; strong recommendation; modified; 95% agreement)", "strong"),
        ("(LoE 3; strong; new; 100% agreement)", "strong"),
        ("(LoE 4, weak consensus)", None),
    ],
)
def test_easl_panel_agreement_is_not_the_strength(marker, strength):
    rows = er.graded_rows(
        ["Widget pumps should be checked yearly in gadget disease %s." % marker, "", ""]
    )
    assert len(rows) == 1
    assert rows[0]["strength"] == strength
    assert rows[0]["certainty"].startswith("LoE")


def test_a_closing_summarys_partial_copies_are_left_out():
    body = [
        {
            "page": p,
            "text": "Widget statement %d says gadgets. It goes on with sprockets %d." % (p, p),
        }
        for p in (3, 5, 7, 9)
    ]
    copies = [{"page": 12, "text": "It goes on with sprockets %d." % p} for p in (3, 5, 7, 9)]
    whole = {"page": 12, "text": "A closing statement of its own about widgets."}
    assert er.graded_summary_copies(body + copies + [whole]) == body + [whole]
    # a summary at the start that holds the body's statements: the body is kept
    front = [{"page": 1, "text": " ".join(r["text"] for r in body)}]
    assert er.graded_summary_copies(front + copies) == front + copies
    assert er.graded_summary_copies(body + copies[:3]) == body + copies[:3]
    # a row inside another's letters but not its words is no copy
    parts = [{"page": 12, "text": "goes on with sprockets %d" % p} for p in (3, 5, 7, 9)]
    near = [
        dict(r, text=r["text"].replace("sprockets %d" % p, "sprockets %d0" % p))
        for r, p in zip(body, (3, 5, 7, 9))
    ]
    assert er.graded_summary_copies(near + parts) == near + parts


def test_a_supplement_footer_inside_a_word_is_taken_out_and_the_word_joined():
    page = (
        "21.5: In widget users, we suggest measurWidget Journal of Gadgets 2031; 9 (Suppl 3): "
        "S93–S96\n\ning gadgets in the first 3 months (2D)\n"
        "Widget Journal of Gadgets 2031; 9 (Suppl 3): S93–S96\nNext"
    )
    assert er.supplement_footer(page) == (
        "21.5: In widget users, we suggest measuring gadgets in the first 3 months (2D)\nNext"
    )


def rows_of(*lines, **kw):
    return er.graded_rows(["\n".join(lines) + "\n"], **kw)


# ---------------------------------------------------------------- item 1: a statement's parts


def test_a_graded_part_keeps_the_number_and_has_the_statement_as_heading():
    rows = rows_of(
        "5.8.3: We recommend a widget dose of 3 units per week in gears. (1A)",
        "5.8.4: We recommend delivering 20 units of widget for rods in gears (1A). This will",
        "usually require a higher widget prescription. (Not Graded)",
    )
    assert [(r["number"], r["strength"]) for r in rows] == [
        ("5.8.3", "strong"),
        ("5.8.4", "strong"),
        ("5.8.4", "not graded"),
    ]
    assert rows[2]["text"] == "This will usually require a higher widget prescription. (Not Graded)"
    assert rows[2]["heading"] == "We recommend delivering 20 units of widget for rods in gears"
    assert "heading" not in rows[1]


def test_a_list_numeral_the_labels_do_not_read_is_no_part():
    rows = rows_of(
        "b. Widgets are used",
        "i. In gears with widgets, we recommend rods if the gap is > 50 (strong recommendation,",
        "very low-quality evidence)",
        "ii. In gears with widgets, we suggest rods if the gap is 20 to 50 (weak recommendation,",
        "very low-quality evidence)",
    )
    assert [r["number"] for r in rows] == ["b", None]
    assert "heading" not in rows[1]
    # a statement's number the labels do not read, straight after the marker's full stop
    rows = rows_of(
        "3.3. Widgets are the first sign of gear failure (LoE 2;",
        "modified; 99% agreement).",
        "3.4. a) Small widgets seen only by imaging (LoE",
        "3) are no sign of gear failure.",
    )
    assert [r["number"] for r in rows] == ["3.3", None]
    assert "heading" not in rows[1]


def test_the_same_part_after_two_statements_is_two_rows():
    rows = rows_of(
        "Recommendation 6.3",
        "We recommend against long widget manoeuvres in gears.",
        "Strong recommendation; moderate level of evidence against.",
        "This recommendation applies also to widgets from rods.",
        "Strong recommendation; low level of evidence against.",
        "",
        "Recommendation 7.1",
        "We recommend a prone widget in gears with low output.",
        "Strong recommendation, high level of evidence in favor.",
        "This recommendation applies also to widgets from rods.",
        "Strong recommendation; low level of evidence against.",
    )
    parts = [r for r in rows if r["text"].startswith("This recommendation")]
    assert [(r["number"], r["heading"][:22]) for r in parts] == [
        ("6.3", "We recommend against l"),
        ("7.1", "We recommend a prone w"),
    ]


def test_a_sentence_that_refers_back_has_the_sentence_before_as_heading():
    rows = rows_of(
        "Widget stimulation is used for refractory gear pain. No trial is available in rods.",
        "It may be discussed for selected patients with refractory gear pain [V, C].",
        "",
        "Gears are common. It is suggested to test widgets every 12 months (2C).",
    )
    assert rows[0]["heading"] == "No trial is available in rods."
    assert "heading" not in rows[1]  # "It is suggested to": no reference back


def test_the_same_words_under_another_grade_are_a_row_of_their_own():
    rows = rows_of(
        "Grade 2",
        "• Start widget drugs if not already given [II, B].",
        "Grade 3",
        "• Start widget drugs if not already given [panel consensus; III, C].",
        "• Start widget drugs if not already given [II, B].",
    )
    assert [(r["strength"], r["certainty"]) for r in rows] == [("B", "II"), ("C", "III")]
    # on the next page, the same words under another grade are no row of their own
    pages = [
        "We suggest that thin widgets be watched.\nAll gears should be checked in a meeting.\n"
        "Weak recommendation, very low level of evidence.\n",
        "We suggest that thick widgets be watched. All gears should be checked in a meeting.\n"
        "Strong recommendation, low quality of evidence.\n",
    ]
    rows = er.graded_rows(pages)
    assert [(r["page"], r["strength"]) for r in rows] == [(1, "weak")]


# ---------------------------------------------------------------- item 2: rows from inside a sentence


def test_a_drop_capital_and_a_clause_across_a_column_break():
    rows = rows_of(
        "38. F",
        "• or adults with widgets, we “suggest against” using gear markers.",
        "(conditional recommendation, low certainty evidence)",
    )
    assert rows[0]["number"] == "38"
    assert rows[0]["text"].startswith("For adults with widgets")
    rows = rows_of(
        "• Widget prophylaxis is recommended for in-patients with gears (1C) and should be"
        " considered in",
        "",
        "",
        "ambulatory widgets during severe gear episodes (2C)",
    )
    assert len(rows) == 1 and rows[0]["grade"] == "1C; 2C"


def test_a_row_from_inside_a_sentence_is_mended():
    # a heading in small letters before the statement
    rows = rows_of(
        "Widgets help in gears with rods and cogs [I, A].",
        "",
        "duration of widgets",
        "If the gear is stable and the rod is dry, widgets can be stopped [II, A].",
    )
    assert rows[1]["text"].startswith("If the gear is stable")
    # the end of the sentence before, read with it
    text = "with gears. If the widgets are not available, rods can be used [II, B]."
    assert er._graded_mend(text, 0, text.index("[II"), len(text)) == (12, "")
    # the first word set apart behind a bullet after the statement
    rows = rows_of(
        "Recommendation:",
        "of widget behaviours is indicated in gears to assess rods [V, C].",
        "",
        "• Observation",
        "",
        "Other widgets are common.",
    )
    assert rows[0]["text"].startswith("Observation of widget behaviours")


def test_bullets_that_go_on_one_sentence_without_a_colon():
    rows = rows_of(
        "Gears are tailored to widgets.",
        "",
        "low-risk widgets",
        "A review found oral widgets safe in some low-risk gears, namely those who",
        "",
        "• are stable,",
        "• do not have rods and",
        "• do not have cogs [I, A].",
    )
    assert rows[0]["text"] == (
        "A review found oral widgets safe in some low-risk gears, namely those who are stable,"
        " do not have rods and do not have cogs [I, A]"
    )


# ---------------------------------------------------------------- item 3: summary tables


def test_a_summary_tables_statement_starts_after_a_footnote_a_short_line_and_a_list():
    wide = "x" * 60
    rows = rows_of(
        "Widgets should be stopped in selected gears if rods are low (LoE 1, weak recommendation)",
        "*Although evidence for stopping widgets is strong, the panel did not reach agreement. ",
        "Concerns remain about flares if stopping is used broadly rather than in expert gears",
        "In addition to rod level, cog level can be used to improve the selection of gears " + wide,
        "before stopping (LoE 3, weak recommendation)",
    )
    assert rows[1]["text"].startswith("In addition to rod level")
    rows = rows_of(
        "• Prevention of widget relapse",
        "In principle, all gears with rods are candidates for widgets. The indication is "
        + wide
        + ".",
        "Gears with rods and high cogs should receive widget therapy " + wide,
        "in time (LoE 1, strong recommendation).",
    )
    assert rows[0]["text"].startswith("Gears with rods and high cogs")
    rows = rows_of(
        "Untreated gears should receive widgets in these cases (LoE 1, strong recommendation):",
        "• Chronic widgets.",
        "• Positive rods, in areas where cogs are not tested, to prevent spread.",
        "Treatment should be started before the last stage. Rods should be used in all",
        "(LoE 2, strong recommendation).",
    )
    assert rows[1]["text"].startswith("Treatment should be started before")
    # an item of the list read with the statement after it
    rows = rows_of(
        "Gears should be vaccinated against widgets (LoE 1, strong recommendation):",
        "• gears with an increased risk of widget exposure.",
        "• gears with increased occupational widget exposure, including staff and rods.",
        "In addition, widget vaccination is suggested for (LoE 4, weak recommendation):",
        "• all other gears who seek protection.",
    )
    assert rows[1]["text"].startswith("In addition, widget vaccination")


def test_a_footnotes_end_as_wide_as_the_column_is_cut_too():
    # the footnote's last line is as wide as the statement's lines: only the footnote tells
    wide = "x" * 60
    rows = rows_of(
        "Widgets can be added in selected gears with low rods (LoE 2, weak recommendation).",
        "*Although the evidence for added widgets is limited, we kept this option " + wide,
        "open for gears in expert centres. As expected, agreement was not reached " + wide,
        "During and after widget therapy, regular rod tests should be carried out " + wide,
        "in all gears (LoE 1, strong recommendation).",
    )
    assert rows[1]["text"].startswith("During and after widget therapy")


def test_a_list_item_goes_on_after_a_line_cut_at_a_sign():
    rows = rows_of(
        "Untreated gears should receive widgets in these cases (LoE 1, strong recommendation):",
        "\u2022 Chronic widgets.",
        "\u2022 Rod levels >",
        "\u2212200 units, to prevent spread.",
        "\u2022 Positive rods, in areas where cogs are not tested, to prevent",
        "spread.",
        "Treatment should be started before the last stage of all gears",
        "(LoE 2, strong recommendation).",
    )
    assert rows[0]["text"].endswith(
        "Rod levels > \u2212200 units, to prevent spread. Positive rods, in areas where cogs are"
        " not tested, to prevent spread."
    )


# ---------------------------------------------------------------- labels and markers


def test_lettered_and_colon_numbers_and_the_panels_consensus():
    rows = rows_of(
        "29a. In gears receiving widgets, we suggest continuing widgets (Conditional",
        "Recommendation, Moderate Certainty of Evidence).",
        "29b. In gears that need a pause, we suggest a short pause (Conditional",
        "Recommendation, Very Low Certainty of Evidence).",
        "32: In gears receiving rods, we suggest stopping rods 7 days before (Conditional",
        "Recommendation, Very Low Certainty of Evidence).",
    )
    assert [r["number"] for r in rows] == ["29a", "29b", "32"]
    m = er.GRADED_MARK.search("Widgets can be swapped [panel consensus; V, B].")
    assert er.graded_grade(m)["strength"] == "B"
    m = er.GRADED_MARK.search("Widgets can be swapped [panel consensus, IV, C].")
    assert (er.graded_grade(m)["strength"], er.graded_grade(m)["certainty"]) == ("C", "IV")


# ------------------------------------------------- item 1: the verb after the items' markers


def test_the_verb_after_the_markers_of_a_sentences_items_is_kept():
    rows = rows_of(
        "3.3. Widgets are the first sign of gear failure (LoE 2; modified; 99% agreement).",
        "3.4. a) Small widgets seen only by imaging (LoE",
        "3), loose gears (LoE 3) and slow rods (LoE 5) cannot be counted as gear failure.",
        "b) Small widgets seen only by imaging may come with shorter gear life (LoE 3; new).",
    )
    assert rows[1]["text"].endswith("slow rods (LoE 5) cannot be counted as gear failure.")
    assert rows[1]["grade"] == "LoE 3; LoE 3; LoE 5"
    assert rows[2]["text"].startswith("Small widgets seen only by imaging may come")
    # one marker in words: what follows it is the grade's own words, left as it was
    rows = rows_of(
        "We suggest widgets for gears with rods. Weak recommendation; low level of evidence",
        "in favor of widgets.",
    )
    assert rows[0]["text"].endswith("low level of evidence")
    # a single bracketed marker: the row ends at it, as before
    rows = rows_of("Old widgets in bent gears (LoE 2) should be oiled before use.")
    assert rows[0]["text"] == "Old widgets in bent gears (LoE 2)"


# ------------------------------------------------- item 2: a box's statement of two sentences


def test_a_boxs_statement_of_two_sentences_is_read_from_the_box_label():
    rows = rows_of(
        "Gears with widgets were studied in three trials [12].",
        "",
        "RECOMMENDATION 17",
        "ESGE suggests that gears with loose (rod) widgets and/or bent",
        "sprockets should be considered as high risk.",
        "Close checks and further repairs (oil and/or grease and/or welding) should be done case by case in a team.",
        "Weak recommendation, very low level of evidence.",
        "",
        "RECO MMENDATION",
        "ESGE suggests not removing widgets in gears with minor self-limited wear",
        "(i. e. wear score ≤ 8).",
        "Weak recommendation, low quality evidence.",
        "",
        "RECOMMENDATION",
        "2020 statement",
        "ESGE suggests checking old widgets every second year in all gears.",
        "Weak recommendation, low quality evidence.",
        "2013 statement",
        "Gears with old widgets should be checked yearly. In the low wear group repeat checks.",
        "Weak recommendation, low quality evidence.",
        headings=True,
    )
    assert [r["text"][:40] for r in rows] == [
        "ESGE suggests that gears with loose (rod",
        "ESGE suggests not removing widgets in ge",
        "ESGE suggests checking old widgets every",
    ]
    assert "Close checks and further repairs" in rows[0]["text"]
    assert rows[1]["text"].endswith(
        "(i. e. wear score ≤ 8). Weak recommendation, low quality evidence"
    )
    # a box whose statement has its label ("a ESGE ...") is read from the label, as before
    rows = rows_of(
        "RECOMMENDATION 1",
        "a ESGE suggests widgets for gears. Weak recommendation, low quality evidence.",
        headings=True,
    )
    assert rows[0]["text"].startswith("ESGE suggests widgets")


# ------------------------------------------- item 3: a summary table's statement of sentences


WIDE = " in gears that turn with rods and sprockets in every widget-holding machine of the hall"


def test_a_summary_tables_statement_is_read_from_the_line_after_the_marker_before():
    rows = rows_of(
        "Widgets should be oiled every week" + WIDE + " (LoE 2, strong recommendation).",
        "Gears with bent rods should be fitted with new widgets, whatever their age"
        + WIDE
        + ". Old",
        "widgets should not be used in bent rods (LoE 1, strong recommendation).",
        "The rules for widgets are the same as those for gears. However, in"
        + WIDE
        + " there is more.",
        "Rods with widgets should be checked yearly" + WIDE + " (LoE 2, strong recommendation).",
    )
    assert rows[1]["text"].startswith("Gears with bent rods should be fitted")
    # a sentence before that ends at its line's end may be a statement of its own: not taken
    assert rows[2]["text"].startswith("Rods with widgets should be checked yearly")
    # in a column (short lines) the statement is its last sentence, as before
    rows = rows_of(
        "Widgets should be oiled in all gears (LoE 2).",
        "Gears were studied. Old widgets should",
        "not be used in bent rods (LoE 1).",
    )
    assert rows[1]["text"].startswith("Old widgets should")


def test_a_closing_summarys_whole_repeats_count_towards_its_partial_copies():
    body = [
        {
            "page": p,
            "text": "Widget statement %d says gadgets. It goes on with sprockets %d." % (p, p),
        }
        for p in (3, 5, 7)
    ]
    copies = [{"page": 12, "text": "It goes on with sprockets %d." % p} for p in (3, 5)]
    assert er.graded_summary_copies(body + copies) == body + copies
    repeats = [(12, 9), (13, 10)]  # two statements of the summary that came again whole
    assert er.graded_summary_copies(body + copies, repeats) == body
    # repeats spread over the body (a summary at the start) do not count
    assert er.graded_summary_copies(body + copies, [(15, 9), (20, 10)]) == body + copies


# ------------------------------------------------- item 6: an evidence level printed as a range


def test_an_evidence_level_printed_as_a_range_is_read_whole():
    rows = rows_of(
        "ESGE does not recommend routine widgets in gears with no rods. Weak recommendation, low",
        "to very low level of evidence.",
    )
    assert rows[0]["text"].endswith("Weak recommendation, low to very low level of evidence")
    assert rows[0]["certainty"] == "low to very low"


# ------------------------------------- item 10: a list's stem graded as a range, its own items


def test_a_stem_graded_as_a_range_and_its_items_with_their_own_markers():
    bullet = ""
    rows = rows_of(
        "Widgets should be checked once in the first instance" + WIDE + " (LoE 1, strong",
        "recommendation).",
        "In the event of a partial widget response" + WIDE + ", the following adjustments are",
        "recommended (LoE 1-2, strong recommendation):",
        bullet + " Switch to rods if a sprocket was previously used (LoE 1).",
        bullet + " Switch to or add-on gears if rods were previously used (LoE 2).",
        "In case of low-level widget wear"
        + WIDE
        + ", gears need no change when rust is excluded. Causes,",
        "such as poor oil, should be considered (LoE 4, weak recommendation).",
    )
    stem = rows[1]
    assert stem["certainty"] == "LoE 1-2" and stem["strength"] == "strong"
    assert stem["text"].endswith(
        "(LoE 1-2, strong recommendation): Switch to rods if a sprocket "
        "was previously used (LoE 1). Switch to or add-on gears if rods "
        "were previously used (LoE 2)."
    )
    for item in rows[2:4]:
        assert item["text"].startswith("Switch to")
        assert item["heading"].endswith("the following adjustments are recommended")
        assert item["strength"] == "strong"
    assert rows[4]["text"].startswith("In case of low-level widget wear")


# ------------------------------------------- item 8: a running title on every other page


def test_a_running_title_on_every_other_page_is_furniture():
    head = "Widget Gazette Journal 5(2)"
    pages = []
    for n in range(8):
        lines = ["Widget text of page %d goes on here." % n]
        if n % 2:
            lines = [head] + lines
        lines.append("Strong recommendation, low quality evidence.")
        pages.append("\n".join(lines))
    skip = er.furniture(pages, alternate=True)
    assert head in skip
    assert "Strong recommendation, low quality evidence." in er.furniture(pages)
    assert head not in er.furniture(pages)
    # a grade on every other page is no title
    pages = [
        "Widget %d" % n + ("\nWeak recommendation, low quality evidence." if n % 2 else "")
        for n in range(8)
    ]
    assert er.furniture(pages, alternate=True) == set()
    rows = er.graded_rows(
        [
            "Gears were read.",
            head,
            "In order to find worn widgets early, the",
            head + "\nshape of gears should be checked yearly. (GRADE 1B, strong agreement)",
            "Gears.",
            head,
            "Rods.",
            head,
        ]
    )
    assert rows[0]["text"] == (
        "In order to find worn widgets early, the shape of gears should be checked yearly. "
        "(GRADE 1B, strong agreement)"
    )


# ------------------------------------------- the end of a marker on most pages is no furniture


def test_a_markers_end_on_most_pages_is_not_page_furniture():
    pages = [
        "1.1. Widgets turn gears when oiled and kept in a dry place (LoE 2; new; 99%\n"
        "agreement).\n",
        "2.1. Rods bend under heavy loads unless they are made of steel (LoE 3; modified; 98%\n"
        "agreement).\n"
        "2.2. a) Bent rods should be replaced before the gears are run again (LoE 2).\n"
        "b) Steel rods are preferred in gears that carry heavy loads (LoE 4).\n",
        "3.1. Sprockets wear out faster in wet weather than in dry weather (LoE 1; new; 97%\n"
        "agreement).\n",
        "4.1. Chains should be cleaned after every long ride in the rain (LoE 2; new; 96%\n"
        "agreement).\n",
    ]
    rows = er.graded_rows(pages)
    assert [r["grade"] for r in rows][:3] == [
        "LoE 2; new; 99% agreement",
        "LoE 3; modified; 98% agreement",
        "LoE 2",
    ]
    assert rows[1]["text"].endswith("made of steel (LoE 3; modified; 98% agreement)")
    assert rows[2]["text"].endswith("before the gears are run again (LoE 2)")
    assert "heading" not in rows[2]


def test_an_abbreviation_list_read_into_a_graded_row_is_taken_out():
    rows = [
        {
            "text": "If widget scans are not available, gear biopsy should be considered to confirm "
            "the Figure 9. Management of widgets. Purple: general; white: other. WDG, widget "
            "gear; GT, gear tension; RB, rod bend; PET, positron widget tomography. diagnosis "
            "in suspected cases [V, A]"
        },
        {"text": "WDG, widget gear; GT, gear tension; RB, rod bend; PET, positron tomography."},
    ]
    out = er.without_legends(rows)
    assert out[0]["text"] == (
        "If widget scans are not available, gear biopsy should be considered to confirm the "
        "diagnosis in suspected cases [V, A]"
    )
    assert out[1]["text"].startswith(
        "WDG, widget gear"
    )  # nothing else: left for the second reading


# ------------------------------------------------- a statement box's status column (SSC)


def line(x0, y0, x1, text, block=0):
    return (x0, y0, x1, y0 + 9, block, text)


def test_the_status_column_beside_a_statement_is_found_with_its_next_lines():
    page = {
        "width": 585.0,
        "height": 783.0,
        "lines": [
            line(40, 100, 186, "7. For adults with loose gears, we"),
            line(242, 100, 281, "Carryover"),
            line(56, 111, 235, "“suggest” widget alignment within 6"),
            line(252, 111, 268, "with"),
            line(56, 122, 172, "hr over later alignment."),
            line(252, 122, 268, "new"),
            line(40, 133, 219, "(weak recommendation, low certainty"),
            line(252, 133, 279, "remark"),
            line(50, 144, 90, "evidence)"),
            # prose below, and a word that opens a status but stands alone in its line
            line(36, 200, 285, "New widgets were studied in two trials of loose gears", 1),
            line(300, 300, 483, "8. For adults with cut rods, we “suggest”", 2),
            line(504, 300, 533, "Revisit", 2),
            line(304, 311, 481, "gadgets over no gadgets.", 2),
        ],
    }
    assert er.status_lines(page) == ["Carryover", "with", "new", "remark", "Revisit"]


def test_the_status_lines_are_taken_out_where_pdftotext_put_them():
    text = (
        "Widget Alignment\n"
        "7. For adults with loose gears, we\n"
        "Carryover\n"
        "“suggest” widget alignment within 6\n"
        "with\n"
        "hr over later alignment.\n"
        "new\n"
        "(weak recommendation, low certainty\n"
        "remark\n"
        "evidence)\n"
        "8. For adults with cut rods and persisRevisit\n"
        "tent gear failure, we “suggest” gadgets.\n"
        "(weak recommendation, low certainty evidence)\n"
        "9. For adults with cut rods, we “suggest” rods New\n"
    )
    out = er.without_status(text, ["Carryover", "with", "new", "remark", "Revisit", "New"])
    assert out == (
        "Widget Alignment\n"
        "7. For adults with loose gears, we\n"
        "“suggest” widget alignment within 6\n"
        "hr over later alignment.\n"
        "(weak recommendation, low certainty\n"
        "evidence)\n"
        "8. For adults with cut rods and persistent gear failure, we “suggest” gadgets.\n"
        "(weak recommendation, low certainty evidence)\n"
        "9. For adults with cut rods, we “suggest” rods\n"
    )
    rows = er.graded_rows([out])
    assert rows[0]["text"].startswith("For adults with loose gears, we “suggest” widget")
    assert "persistent gear failure" in rows[1]["text"]
    # a status line not where the page's text has it leaves the text as it is
    assert er.without_status("Widgets.\n", ["Revisit"]) == "Widgets.\n"


def test_status_pages_leaves_the_pages_when_pdftotext_gives_no_places():
    import subprocess

    def run(args, **kw):
        return subprocess.CompletedProcess(args, 1, b"", b"no")

    assert er.status_pages("/x/SSC widgets 2031.pdf", ["a\n"], er.Reading(run)) == ["a\n"]


# ------------------------------------------------- ESGE: a statement's number, no "ESGE" after it


def test_an_esge_statement_number_before_a_sentence_of_its_own_is_its_number():
    pages = [
        "3 ESGE recommends widget checks every year.\n"
        "Strong recommendation, low quality evidence.\n\n"
        "4 If no widgets are found at the first check, ESGE suggests a second check\n"
        "after 5 years.\n"
        "Weak recommendation, low quality evidence.\n"
    ]
    rows = er.graded_rows(pages, headings=True)
    assert [(r["number"], r["text"][:20]) for r in rows] == [
        ("3", "ESGE recommends widg"),
        ("4", "If no widgets are fo"),
    ]
    # without the headings rule (a file read whole) the line is read as it was
    plain = er.graded_rows(pages)
    assert plain[1]["number"] is None and plain[1]["text"].startswith("4 If no widgets")
