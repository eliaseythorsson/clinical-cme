# SPDX-License-Identifier: MIT
"""Issue #336 (part of #249): the fixes after the fourth independent gate. A separately graded
part of a statement keeps its number and the statement as its context, rows read from inside a
sentence mended, a summary table's statement cut where it starts, ESC rows run together cut,
NICE sections that fit their recommendations, abbreviations a legend, a definition after the
short form or a regimen's code explain, and the context pass's answers found beside the
library. evidence_rows.py does not ship; every text here is generated, none is a guideline's."""

import importlib.util
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)


def rows_of(*lines):
    return er.graded_rows(["\n".join(lines) + "\n"])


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


# ---------------------------------------------------------------- item 4: ESC rows run together


def test_esc_rows_run_together_where_the_first_is_a_row_of_its_own():
    rows = [
        {
            "page": 7,
            "text": "Modification of widget lifestyle is recommended to reduce gear burden."
            "216,795-802 Attention to good rod control is recommended in gears.",
        },
        {
            "page": 7,
            "text": "Modification of widget lifestyle is recommended to reduce gear burden.",
        },
    ]
    er.esc_run_on(rows)
    assert rows[0]["text"] == "Attention to good rod control is recommended in gears."
    # a rest that is no whole sentence: left as it was
    rows = [
        {"page": 7, "text": "Gears are recommended for rods.681-683 In widgets, gears"},
        {"page": 7, "text": "Gears are recommended for rods always and ever."},
    ]
    er.esc_run_on(rows)
    assert rows[0]["text"].endswith("In widgets, gears")


# ---------------------------------------------------------------- item 5: NICE sections


def test_nice_sections_fit_their_recommendations():
    pages = [
        "Contents\n1.1 Widget care 4\n1.9 Surgery for gears 9\n",
        "Recommendations\n"
        "1.1 Rapid recognition of widgets in\n"
        "gear settings\n"
        "1.1.1\n\nOffer widgets to people with gears. [2019]\n\n"
        "1.1.2\n\nConsider rods for people with gears. [2019]\n",
        "Why the committee made the recommendations\nSome text.\n\n"
        "2 Information and support\n"
        "For information see the section on widgets.\n"
        "2.1.1\n\nProvide widget information to people with gears. [2022]\n",
        "Why the committee made the recommendations\nSome text.\n\n"
        "4 Information for people with WDG,\nGTW overlap and their carers\n"
        "4.1.1\n\nGive information about widgets to people with gears. [2021]\n"
        "4.2 Interventions for people having widget surgery or gear surgery or people with\n"
        "rod injury or a rod widget for\nwhom cogs are used\n"
        "4.2.1\n\nOffer rods to people having widget surgery. [2021]\n",
    ]
    pages.insert(1, "1 List of all recommendations\nKey widget principles\n")
    rows = er.nice_rows(pages)
    assert [(r["number"], r["section"]) for r in rows] == [
        ("1.1.1", "1.1 Rapid recognition of widgets in gear settings"),
        ("1.1.2", "1.1 Rapid recognition of widgets in gear settings"),
        ("2.1.1", "2 Information and support"),
        ("4.1.1", "4 Information for people with WDG, GTW overlap and their carers"),
        (
            "4.2.1",
            "4.2 Interventions for people having widget surgery or gear surgery or people with"
            " rod injury or a rod widget for whom cogs are used",
        ),
    ]


# ---------------------------------------------------------------- item 7: abbreviations


def test_a_legends_short_form_with_brackets_and_a_short_form_spelled_out_after_it():
    page = "Widget levels. ABC, apple bread cake; Lp(a), lipoprotein(a); WDG, widget gear."
    assert er.legends(page)[0][1]["Lp(a)"] == "lipoprotein(a)"
    text = (
        "Gears such as the SNAPP (Symptoms, nutrition on a soft diet, antibiotic use, pancreas,"
        " pain at the end) model predict widgets."
    )
    assert er.spelled_out(text) == {
        "SNAPP": "Symptoms, nutrition on a soft diet, antibiotic use, pancreas, pain at the end"
    }
    assert er.spelled_out("The WDG (widget, gear) and ABC (apple, bread, cog) here.") == {
        "ABC": "apple, bread, cog"
    }


def test_regimen_codes_written_out_or_marked_for_the_model():
    pages = [
        "widgetumab (abbreviated as ‘Wid’ in combinations) and rodamide (abbreviated as ‘R’ in"
        " combinations) and dexwidget (abbreviated as ‘d’\nin combinations) are used."
    ]
    codes = er.regimen_codes(pages)
    assert codes == {"Wid": "widgetumab", "R": "rodamide", "d": "dexwidget"}
    assert er.regimen_drugs("WidRd", codes) == ["widgetumab", "rodamide", "dexwidget"]
    assert er.regimen_drugs("GeaRd", codes) == []  # a regimen with a part not given
    assert er.regimen_drugs("CD38", codes) is None and er.regimen_drugs("WDG", codes) is None
    assert er.regimen_drugs("WRDs", codes) is None  # a short form's plural
    src = {"legends": [[]], "list": {}, "list_pages": [], "text": {}, "bare": [""]}
    src["regimens"] = codes
    row = {"page": 1, "text": "WidRd or GeaRd is used in gears.", "id": "r:1"}
    answers = {"r:1": {"text_sha": er.wording_sha(row["text"]), "abbr": {"GeaRd": "="}}}
    got, _ = er.expand([row], src, answers)
    assert got[0]["abbr"] == [
        ["WidRd", "widgetumab, rodamide and dexwidget", "document"],
        ["GeaRd", None, None, [], "regimen"],
    ]
    assert got[0]["expanded"].startswith("Widgetumab, rodamide and dexwidget (WidRd) or GeaRd")


def test_abbrev_todo_marks_regimens_and_asks_again_after_an_equals(tmp_path):
    import sqlite3

    db = tmp_path / "library.db"
    con = sqlite3.connect(str(db))
    con.executescript(
        "create table documents(id integer primary key, json text);"
        "create table rows(id text, doc integer, page integer, section text, context text, "
        "text text, abbr text);"
    )
    con.execute("insert into documents values(0, ?)", (json.dumps({"tag": "EHA WG 2031"}),))
    abbr = json.dumps([["GeaRd", None, None, [], "regimen"], ["QX", None, None]])
    con.execute("insert into rows values('a:1', 0, 3, null, null, 'GeaRd QX.', ?)", (abbr,))
    con.commit()
    con.close()
    got = er.abbrev_todo(str(db))
    assert got[0]["ask"] == ["GeaRd", "QX"] and got[0]["regimen"] == ["GeaRd"]
    sha = er.wording_sha("GeaRd QX.")
    said = {"a:1": {"text_sha": sha, "abbr": {"GeaRd": "=", "QX": "="}}}
    assert len(er.abbrev_todo(str(db), said)) == 1
    said["a:1"]["abbr"]["GeaRd"] = "gearumab, rodamide and dexwidget"
    assert er.abbrev_todo(str(db), said) == []


# ---------------------------------------------------------------- item 8: the context pass's answers


def test_context_answers_are_found_beside_the_pdf_of_the_library(tmp_path):
    library = tmp_path / "library"
    (library / "_rows").mkdir(parents=True)
    (library / "ESC").mkdir()
    pdf = library / "ESC" / "ESC WG 2031.pdf"
    out = tmp_path / "trial" / "out" / "library.db"
    got = er._beside_index(str(out), er.CONTEXT_FILE, str(pdf))
    assert got == os.path.join(str(library), "_rows", er.CONTEXT_FILE)
    # no _rows/ above the PDF: beside the database's _index/, as before
    got = er._beside_index(str(tmp_path / "x" / "_index" / "library.db"), er.CONTEXT_FILE)
    assert got == os.path.join(str(tmp_path / "x"), "_rows", er.CONTEXT_FILE)
