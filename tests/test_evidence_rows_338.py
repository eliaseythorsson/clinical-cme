# SPDX-License-Identifier: MIT
"""Issue #338 (follows #336): faults of the graded family left after #337's review, and those
the fifth gate found. evidence_rows.py does not ship; every text here is generated, none is a
guideline's."""

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)


def rows_of(*lines, **kw):
    return er.graded_rows(["\n".join(lines) + "\n"], **kw)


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


# ------------------------------------------------- item 4: a Greek font's micro sign as "l"


def _xml(runs):
    fonts = sorted({f for f, _ in runs})
    ids = {f: str(i) for i, f in enumerate(fonts)}
    out = ['<?xml version="1.0"?>', "<pdf2xml>", '<page number="1" position="absolute">']
    out += ['<fontspec id="%s" size="9" family="ABCDEF+%s"/>' % (ids[f], f) for f in fonts]
    out += ['<text top="1" left="1" font="%s">%s</text>' % (ids[f], t) for f, t in runs]
    return "\n".join(out + ["</page>", "</pdf2xml>"])


def test_the_micro_sign_a_greek_font_sets_as_l():
    runs = er.font_runs_of(
        _xml(
            [
                ("AdvTT0widget", "widget ferritin >200"),
                ("AdvPSMP13", "l"),
                ("AdvTT0widget", "g/L and gadgets 26.5"),
                ("AdvPSMP13", "l"),
                ("AdvTT0widget", "mol/L, both"),
                ("AdvPSMP13", "a"),
                ("AdvTT0widget", " widgets of all kinds"),
            ]
        )
    )
    page = "widget ferritin >200 lg/L and gadgets 26.5 lmol/L, both a widgets of all kinds\n"
    assert er.font_signs([page], runs) == [
        "widget ferritin >200 µg/L and gadgets 26.5 µmol/L, both a widgets of all kinds\n"
    ]


# ------------------------------------------------- item 5: a font's comparison signs, one file


def test_comparison_signs_of_a_font_that_holds_for_one_file_only():
    runs = er.font_runs_of(
        _xml(
            [
                ("AdvTT0widget", "If widget count is"),
                ("AdvPS4731B1", "%"),
                ("AdvTT0widget", "30 units, and gadgets"),
                ("AdvPS4731B1", "O"),
                ("AdvTT0widget", "100 units or"),
                ("AdvPS4731B1", "R"),
                ("AdvTT0widget", "48 h, oil them"),
            ]
        )
    )
    page = "If widget count is %30 units, and gadgets O100 units or R48 h, oil them\n"
    keys = er.font_keys(runs, "ESE ESICM ERA hyponatraemia 2014.pdf")
    assert er.font_signs([page], runs, keys) == [
        "If widget count is ≤30 units, and gadgets >100 units or ≥48 h, oil them\n"
    ]
    assert er.font_signs([page], runs, er.font_keys(runs, "Widget guideline 2020.pdf")) == [page]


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


# ------------------------------------------- item 7: BTS, a point's end and a table inside


def test_a_bts_point_ends_where_the_text_after_it_is_less_indented():
    page = "\n".join(
        [
            "   Good practice points",
            "   ✓ Widgets should be set to a target range",
            "       rather than a fixed gear (see recommendations A1 and",
            "       A2).",
            "      It is recommended that all widgets admitted to the hall",
            "   should have a target range set at the time of entry.",
            "",
        ]
    )
    rows = er.bts_rows([page])
    assert [r["text"] for r in rows] == [
        "Widgets should be set to a target range rather than a fixed gear (see recommendations "
        "A1 and A2)."
    ]


def test_a_table_set_inside_a_bts_recommendation_is_left_out():
    page = "\n".join(
        [
            "▸ Consider widgets that are unfit for gears for treatment with",
            "  stereotactic widget oiling",
            "",
            "",
            "  Table 1 Definition and terms relating to widgets (see",
            "  also figure 5)",
            "",
            "  Widget                   Focal, rounded gear ≤3 cm diameter",
            "  Sprocket                 The part of a widget that turns",
            "   SW, small widget.",
            "",
            "Widget M, et al. Gazette 2015;70:1-54.",
            "                         Widget guidelines",
            "",
            "",
            "       (SWO) or rod ablation (RA) if technically suit-",
            "       able. Grade C",
        ]
    )
    rows = er.bts_rows([page])
    assert rows[0]["text"] == (
        "Consider widgets that are unfit for gears for treatment with stereotactic widget oiling "
        "(SWO) or rod ablation (RA) if technically suitable."
    )


# ------------------------------------------- item 9: a short form that is also an English word


def test_a_stop_word_the_legend_defines_is_written_out_where_upper_case():
    row = "Widget repair is recommended in severe AS as soon as gears fail."
    page = "Table 3. " + row + " AS, axle slip; WDG, widget gear."
    legs = [[] for _ in range(2)]
    legs[0].append((len(er.bare("Table 3. " + row)), {"AS": "axle slip", "WDG": "widget gear"}))
    src = {"legends": legs, "list": {}, "list_pages": [], "text": {}, "bare": [er.bare(page), ""]}
    got, _ = er.expand([{"page": 1, "text": row, "id": "s:1"}], src)
    assert got[0]["abbr"] == [["AS", "axle slip", "legend"]]
    assert got[0]["expanded"].startswith("Widget repair is recommended in severe axle slip (AS) as")
    # not defined by a legend: left as a word
    src["legends"] = [[], []]
    got, _ = er.expand([{"page": 1, "text": row, "id": "s:1"}], src)
    assert "abbr" not in got[0]


def test_a_regimens_code_of_one_capital_is_written_out():
    codes = {"Wid": "widgetumab", "R": "rodamide", "d": "dexwidget"}
    src = {"legends": [[]], "list": {}, "list_pages": [], "text": {}, "bare": [""]}
    src["regimens"] = codes
    row = {"page": 1, "text": "WidRd or Rd is used in gears.", "id": "r:1"}
    got, _ = er.expand([row], src)
    assert got[0]["abbr"] == [
        ["WidRd", "widgetumab, rodamide and dexwidget", "document"],
        ["Rd", "rodamide and dexwidget", "document"],
    ]
    # without the guideline's codes "Rd" is no short form
    src["regimens"] = {}
    got, _ = er.expand([dict(row, text="Rd is used in gears.")], src)
    assert "abbr" not in got[0]


def test_a_name_or_marker_a_legend_defines_stays_a_stop_word():
    row = "Widget repair (LoE 2) is recommended in AS."
    legs = [[(0, {"AS": "axle slip", "LoE": "level of evidence"})]]
    src = {"legends": legs, "list": {}, "list_pages": [], "text": {}, "bare": [er.bare(row)]}
    got, _ = er.expand([{"page": 1, "text": row, "id": "s:1"}], src)
    assert [a[0] for a in got[0]["abbr"]] == ["AS"]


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
