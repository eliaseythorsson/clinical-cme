# SPDX-License-Identifier: MIT
"""Issue #348: row faults the model passes saw. evidence_rows.py does not ship; every text here
is generated, none is a guideline's."""

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)


def row(text, page=1, strength="I", level="B", number=None):
    out = {"text": text, "page": page, "strength": strength, "level": level}
    if number:
        out["number"] = number
    return out


BASE = "Widget alignment is recommended in patients with loose gears for at least %s weeks."


# ------------------------------------------------- item 7: one recommendation printed twice


def test_twin_copies_that_differ_in_a_figure_are_both_disputed():
    rows = [row(BASE % 3, page=4), row("Rods are cut.", page=5), row(BASE % 4, page=30)]
    out, twins = er.mark_twins(rows, "esc")
    assert twins == [{"pages": [4, 30], "kinds": ["figures"]}]
    assert out[0]["disputed"] == ["twin"] and out[2]["disputed"] == ["twin"]
    assert out[0]["second_text"] == rows[2]["text"] and out[2]["second_text"] == rows[0]["text"]
    assert "disputed" not in out[1]
    assert [r["text"] for r in out] == [r["text"] for r in rows]  # nothing lost or changed
    assert "disputed" not in rows[0]  # the rows given are left as they were


def test_twin_copies_that_differ_in_strength_or_an_added_word():
    a = row(BASE % 3, strength="I")
    b = row(BASE % 3, strength="IIa", page=9)
    assert er.twin_kinds(a, b, "esc") == ["strength"]
    c = row(BASE.replace("alignment", "alignment with sprockets") % 3, page=9)
    assert er.twin_kinds(a, c, "esc") == ["words"]


def test_twin_copies_the_same_in_what_matters_are_listed_not_disputed():
    tail = " should be treated with sprockets in all adults with loose rods and slow gears at home."
    a = row("Gear widget disease (GWD)" + tail)
    b = row("GWD" + tail, page=12)
    out, twins = er.mark_twins([a, b], "esc")
    assert twins == [{"pages": [1, 12], "kinds": []}]
    assert all("disputed" not in r for r in out)
    # a genus by its initial
    a = row("Sprockets are recommended where Widgetia rods grow in loose gears of adults.")
    b = row("Sprockets are recommended where W. rods grow in loose gears of adults.", page=3)
    assert er.twin_kinds(a, b, "esc") == []


def test_two_recommendations_alike_in_words_are_not_twins():
    # another subject
    a = row("Widget alignment is recommended in patients with loose gears and blue rods.")
    b = row("Widget alignment is recommended in patients with loose gears and red rods.")
    assert er.twin_kinds(a, b, "esc") is None
    # a threshold and its converse
    a = row("Widget alignment is recommended in patients with gears ≥2 and rods ≥500.")
    b = row("Widget alignment is recommended in patients with gears <2 and rods <500.")
    assert er.twin_kinds(a, b, "esc") is None
    # two kinds at once (a risk's word and a target): two recommendations, as for two risks
    a = row("In patients at very high risk a widget target of <1.4 units is recommended.")
    b = row("In patients at high risk a widget target of <1.8 units is recommended.")
    assert er.twin_kinds(a, b, "esc") is None
    # each has words the other has not
    a = row("Widget alignment is recommended in early immunocompromised patients with gears.")
    b = row("Widget alignment is recommended in post-operative patients with gears.")
    assert er.twin_kinds(a, b, "esc") is None
    # NICE numbers each recommendation once
    a = row(BASE % 3, number="1.2.3", strength=None, level=None)
    b = row(BASE % 4, number="1.4.1", strength=None, level=None)
    assert er.twin_kinds(a, b, "nice") is None
    # words far apart
    assert er.twin_kinds(row(BASE % 3), row("Rods are cut short in all gears."), "esc") is None


def test_a_graded_grade_word_is_soft_but_a_risk_word_is_not_elsewhere():
    a = row("We suggest widgets for loose gears (low certainty of evidence).", strength="weak")
    b = row("We suggest widgets for loose gears (moderate certainty of evidence).", strength="weak")
    assert er.twin_kinds(a, b, "graded") == []  # the grade's words alone: the marker decides
    a = row("Widgets are recommended for loose gears at high risk.")
    b = row("Widgets are recommended for loose gears at low risk.")
    assert er.twin_kinds(a, b, "esc") is None
    a = row("It is recommended to re-tighten widgets with type I gear loss after rod work.")
    b = row("It is recommended to re-tighten widgets with type III gear loss after rod work.")
    assert er.twin_kinds(a, b, "esc") is None  # a type is no grade outside a graded statement


def test_a_twin_already_disputed_keeps_its_second_reading():
    a = dict(row(BASE % 3), disputed=["words"], second_text="the model's reading")
    out, _ = er.mark_twins([a, row(BASE % 5, page=8)], "esc")
    assert out[0]["disputed"] == ["words", "twin"]
    assert out[0]["second_text"] == "the model's reading"


# ------------------------------------------------- items 1-4: NICE


def nice(*lines):
    return {r["number"]: r for r in er.nice_rows(["\n".join(lines) + "\n"])}


def test_nice_a_table_after_a_recommendation_is_not_read_into_it():
    rows = nice(
        "1 Recommendations",
        "1.2 Choice of widget",
        "1.2.1",
        "When choosing a widget, follow:",
        "• table 1 for adults",
        "• table 2 for children.",
        "Table 1 Widgets for adults aged 18 years and over",
        "Treatment",
        "Widget, dose and course length",
        "Gearol (5 to 7 days):",
        "500 mg four times a day",
        "1.2.2",
        "Offer a rod to people with loose gears. [2019]",
    )
    assert rows["1.2.1"]["text"].endswith("• table 2 for children.")
    assert rows["1.2.2"]["text"].startswith("Offer a rod")
    rows = nice(
        "1.3.1",
        "Hospitals should have a widget lead, responsible for training and audit.",
        "Diagram of ongoing widget losses",
        "See the downloadable version of the diagram of ongoing widget losses.",
        "Box 1 Signs of gear wear",
        "• loose rods",
    )
    assert rows["1.3.1"]["text"].endswith("training and audit.")


def test_nice_a_page_total_below_the_footer_is_left_out():
    rows = nice(
        "1.4.1",
        "Offer widgets to people with gears who have",
        "© NICE 2026. All rights reserved. Subject to Notice of rights (https://www.example) Page 12 of",
        "conditions#notice-of-rights).",
        "76",
        "loose rods. [2022]",
    )
    assert rows["1.4.1"]["text"] == "Offer widgets to people with gears who have loose rods. [2022]"


def test_nice_a_list_goes_on_after_an_items_date():
    rows = nice(
        "1.6.2",
        "When prescribing a widget, see the following tables:",
        "• table 1 for adults [2019]",
        "• table 2 for children and young people. [2025]",
        "1.6.3",
        "Stop widgets after 5 days unless the gears are loose. [2019]",
    )
    assert rows["1.6.2"]["text"].endswith("• table 2 for children and young people. [2025]")
    assert rows["1.6.3"]["text"].startswith("Stop widgets")


def test_nice_numbers_one_under_another_take_their_texts_in_turn():
    rows = nice(
        "1.2.8",
        "1.2.9",
        "1.2.10",
        "Deleted.",
        "Do not carry out gear testing for people with widgets. [2007]",
        "Do not carry out rod testing for people with widgets unless other signs",
        "and symptoms of rod disease are present. [2007]",
    )
    assert "1.2.8" not in rows  # deleted: no row
    assert rows["1.2.9"]["text"].startswith("Do not carry out gear testing")
    assert rows["1.2.10"]["text"].startswith("Do not carry out rod testing")
    assert rows["1.2.10"]["strength"] == "do not"


def test_nice_sub_headings_after_the_last_sentence_are_left_out():
    rows = nice(
        "1.3.11",
        "Review widget use at least once a week. If not used, consider stopping it.",
        "De-widgeting",
        "Gear training",
        "1.3.12",
        "Give staff training in de-widgeting. [2015]",
    )
    assert rows["1.3.11"]["text"].endswith("consider stopping it.")
    rows = nice(
        "2.3.3",
        "Offer widgets to people with loose gears.",
        "Diagnosing the presence of widget disease or nocturnal",
        "gear loss in people with rods",
        "2.3.4",
        "Offer rods to people with gears.",
    )
    assert rows["2.3.3"]["text"] == "Offer widgets to people with loose gears."


def test_nice_a_recommendation_that_only_points_elsewhere_is_see():
    assert (
        er.nice_strength("For guidance on widgets, see NICE's guideline on gears. [2018]") == "see"
    )
    assert er.nice_strength("If gears are loose, see the NICE guideline on rods. [2007]") == "see"
    assert (
        er.nice_strength("For people with widgets, follow the recommendations on rods in gears.")
        == "see"
    )
    assert (
        er.nice_strength("For widgets, follow recommendations 1.2.1 to 1.2.4, but involve gears.")
        == "offer"
    )
    assert er.nice_strength(
        "If rods are loose, follow the recommendations on gears, and check rods."
    ) == ("offer")
    assert (
        er.nice_strength("For widgets, see the guideline on gears, and the decision aid on rods.")
        == "see"
    )
    assert er.nice_strength("See a widget specialist within 24 hours.") == "offer"
    assert er.nice_strength("Offer widgets. See the recommendations on rods.") == "offer"
    assert er.nice_strength("Be aware that widgets may be loose (see the guideline on gears).") == (
        "offer"
    )


# ------------------------------------------------- items 5-6: ESC

XML = """<page number="1">
<text top="100" left="64" width="100" height="14" font="1">Widgets above 20 mmHg</text>
<text top="97" left="164" width="5" height="9" font="2">c</text>
<text top="100" left="170" width="100" height="14" font="1">are recommended,</text>
<text top="97" left="270" width="15" height="9" font="2">504</text>
<text top="97" left="285" width="2" height="9" font="2">,</text>
<text top="97" left="287" width="15" height="9" font="2">505 </text>
<text top="100" left="303" width="100" height="14" font="1">in gears of 3 m</text>
<text top="97" left="403" width="5" height="9" font="2">2</text>
<text top="100" left="409" width="100" height="14" font="1">and rods.</text>
<text top="120" left="64" width="100" height="14" font="1">Rods H</text>
<text top="125" left="164" width="5" height="9" font="2">2</text>
<text top="120" left="170" width="100" height="14" font="1">O are cut by treatment</text>
<text top="117" left="270" width="5" height="9" font="2">a</text>
<text top="120" left="276" width="60" height="14" font="1">alone.</text>
</page>"""


def test_raised_marks_are_taken_out_of_esc_rows_by_their_place_and_height():
    pages = er.raised_marks_of(XML)
    rows = [
        {
            "page": 1,
            "text": "Widgets above 20 mmHgc are recommended,504,505 in gears of 3 m2 and rods.",
        },
        {"page": 1, "text": "Rods H2O are cut by treatmenta alone."},
        {"page": 1, "text": "Rods H2O are cut by treatment according to gears."},
        {"page": 2, "text": "Widgets above 20 mmHgc are recommended."},
    ]
    rows, changed = er.drop_marks(rows, pages)
    assert changed == 2
    assert rows[0]["text"] == "Widgets above 20 mmHg are recommended, in gears of 3 m2 and rods."
    assert rows[1]["text"] == "Rods H2O are cut by treatment alone."  # a subscript is kept
    assert rows[2]["text"] == "Rods H2O are cut by treatment according to gears."  # a word's "a"
    assert rows[3]["text"] == "Widgets above 20 mmHgc are recommended."  # another page


XML_RUN_ON = """<page number="1">
<text top="100" left="64" width="200" height="14" font="1">Widgets are recommended for gears.</text>
<text top="97" left="264" width="13" height="9" font="2">375</text>
<text top="97" left="277" width="7" height="9" font="3"></text>
<text top="97" left="285" width="13" height="9" font="2">377</text>
<text top="120" left="64" width="200" height="14" font="1">Rods should be considered in</text>
<text top="117" left="264" width="13" height="9" font="2">412</text>
<text top="117" left="277" width="7" height="9" font="3"></text>
<text top="117" left="285" width="13" height="9" font="2">414</text>
<text top="120" left="300" width="100" height="14" font="1">widget care.</text>
</page>"""


def test_reference_numbers_before_the_next_row_read_on_are_left_for_esc_run_on():
    # review of #348: a dash without text between two raised numbers leaves no half of the
    # range behind, and numbers where the next row was read on stay for `esc_run_on` to cut
    pages = er.raised_marks_of(XML_RUN_ON)
    rows = [
        {
            "page": 1,
            "text": "Widgets are recommended for gears.375-377 Rods should be considered for widget gear tension.",
        },
        {"page": 1, "text": "Rods should be considered in412-414 widget care."},
    ]
    rows, changed = er.drop_marks(rows, pages)
    assert changed == 0
    assert rows[0]["text"] == (
        "Widgets are recommended for gears.375-377 Rods should be considered for widget gear tension."
    )
    assert rows[1]["text"] == "Rods should be considered in412-414 widget care."
    rows = er.esc_run_on(
        rows + [{"page": 1, "text": "Rods should be considered for widget gear tension."}]
    )
    assert rows[0]["text"] == "Widgets are recommended for gears."


def test_a_sub_heading_read_into_a_rows_start_is_cut_and_the_models_section_taken():
    text = "Management of widgets β-Blockers should be considered in patients with gears."
    assert er.context_cut(text, "Management of widgets") == (
        "β-Blockers should be considered in patients with gears."
    )
    text = "Management of widgets is recommended in patients with gears."
    assert er.context_cut(text, "Management of widgets") == text  # the sentence's own words
    assert er.context_cut(text, None) == text
    rule, model = "Recommendation Table 2 — Widgets", "Recommendation Table 3 — Gears"
    assert er.better_section(rule, model) == model
    assert er.better_section("Recommendation Table 22 — Widgets", "Recommendation Table 22A") == (
        "Recommendation Table 22 — Widgets"
    )
    assert er.better_section("Recommendation Table 4 — Widgets", "Table 4 — Widgets for gears") == (
        "Recommendation Table 4 — Widgets"
    )
    assert er.better_section(None, "Widget care in gears") == "Widget care in gears"


def test_merge_cuts_the_sub_heading_and_takes_the_models_table():
    rule = [
        {
            "page": 3,
            "section": "Recommendation Table 2 — Widgets",
            "text": "Widget care Gears are recommended in all patients with loose widgets.",
            "class": "I",
            "level": "B",
        }
    ]
    ai = [
        {
            "page": 3,
            "section": "Recommendation Table 3 — Gears",
            "context": "Widget care",
            "text": "Gears are recommended in all patients with loose widgets.",
            "class": "I",
            "level": "B",
        }
    ]
    rows, _ = er.merge(rule, ai)
    assert rows[0]["text"] == "Gears are recommended in all patients with loose widgets."
    assert rows[0]["section"] == "Recommendation Table 3 — Gears"
    assert rows[0]["source"] == "rule+ai"


# ------------------------------------------------- items 8-9: abbreviations, legends


def test_a_list_entry_in_small_letters_ends_the_long_form_beside_it():
    page = (
        "DIAL           Widget lifetime prediction                       NA              Not applicable\n"
        "DM             Widget mellitus                                  NAFLD           Non-alcoholic gear disease\n"
        "e-widgets      Electronic widgets\n"
        "                                                                NRT             Nut-replacement therapy\n"
    )
    got = er._list_page(page)
    assert got["DM"] == "Widget mellitus"
    assert got["NRT"] == "Nut-replacement therapy"
    page = "VKA            Vitamin W antagonist\nVmax           Peak widget velocity\nWG             Widget gear\n"
    got = er._list_page(page)
    assert got["VKA"] == "Vitamin W antagonist" and got["Vmax"] == "Peak widget velocity"


def test_a_long_form_going_on_is_not_read_as_an_entry():
    page = (
        "COMPLETE         Complete vs. partial widgets to                  HOST-WIDGET-P-    Harmonizing widget\n"
        "                 Treat Gears After Early PCI for                                    Strategy for Gears\n"
        "                 STEMI                                                              Dose & Widget TECH\n"
        "CR               Cardiac rehabilitation                                             HR"
        "                Hazard ratio\n"
    )
    got = er._list_page(page)
    assert "STEMI" not in got


def test_a_short_form_is_not_looked_up_without_its_last_capital():
    sources = {"legends": [], "list": {}, "text": {"WD": [(1, "widget-dose")]}}
    assert er._document_longs(sources, "WDM")[0] == []
    assert er._document_longs(sources, "WDs")[0] == ["widget-dose"]


def test_dotted_joined_and_subscripted_short_forms_are_found():
    found = [x[2] for x in er.abbreviations_in("Give 5 mg b.i.d if Qp:Qs >1.5, Vmax ≥4 or A&E.")]
    assert found == ["b.i.d", "Qp:Qs", "Vmax", "A&E"]
    assert [x[2] for x in er.abbreviations_in("Give widgets i.v. daily.")] == ["i.v."]


def test_a_long_form_the_row_gives_is_not_written_again():
    sources = {"legends": [[(1, {"WDU": "widget dependency unit", "GT": "gear tension"})]]}
    sources.update(list={}, text={})
    rows, _ = er.expand(
        [
            {
                "id": "a",
                "page": 1,
                "text": "Move to the widget dependency unit (WDU-level 2) if GT falls.",
            }
        ],
        sources,
    )
    assert rows[0]["expanded"] == (
        "Move to the widget dependency unit (WDU-level 2) if gear tension (GT) falls."
    )


def test_a_small_word_does_not_open_a_long_form():
    assert er.sh_long("ALT", "normalisation and/or improvement of liver parameters") is None
    assert er.sh_long("WG", "the use of widget gears") == "widget gears"


def test_first_uses_leave_the_reference_list_out():
    plain = [
        "Body of the widget guideline by the European Society of Widget Gears (ESWG).",
        "More body.",
        "References\n1. Gear guideline of the European Society of Wheels (ESWG). 2012.",
    ]
    assert [x[1] for x in er.first_uses(plain)["ESWG"]] == ["European Society of Widget Gears"]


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
