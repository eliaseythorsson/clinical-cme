# SPDX-License-Identifier: MIT
"""Issue #348, the follow-up of PR #349: a statement box's status column (SSC 2026), ESC rows
that end without a full stop before an abbreviation, ESGE's statement numbers before a sentence
of their own, hyphens a line's end took out, and twins whose copies differ by an added run of
words. evidence_rows.py does not ship; every text here is generated, none is a guideline's."""

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)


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


# ------------------------------------------------- ESC: rows read by sentence (ERS PH)


def _cell(cls, level):
    return " " * 70 + "%-4s     %s" % (cls, level)


def _esc(lines):
    whole = "\n".join(lines) + "\n"
    plain = "\n".join(x for x in lines if x.strip() and not er.ESC_CELL_ONLY.match(x)) + "\n"
    return er.esc_rows([plain], [whole])


def test_a_row_without_a_full_stop_ends_before_an_abbreviation_after_its_cell():
    rows = _esc(
        [
            "Recommendation Table 9 — Recommendations for widgets",
            "Recommendations" + " " * 55 + "Classa   Levelb",
            "Widgets are recommended in all patients with loose gears",
            _cell("I", "C"),
            "",
            # the cell beside the middle of a row: no recommendation's verb before it
            "In patients with a loose gear who are at low risk while receiving",
            _cell("IIa", "B"),
            "WDG/GRS therapy, the addition of a sprocket should be considered",
            "",
            "In patients with a loose gear and a cut rod, a widget or a sprocket may be considered",
            _cell("IIb", "C"),
            "",
            "WDG may be considered for patients with a high share of loose gears and a bad ratio",
            _cell("IIb", "C"),
            "",
            "Gears without rods",
            "In patients with gears without rods, gadget therapy should be considered on the whole",
            _cell("IIa", "C"),
            "",
            "GRS or WDG should be considered in selected patients with gears without rods",
            _cell("IIa", "C"),
        ]
    )
    assert [(r["class"], r["level"], r["text"][:30]) for r in rows] == [
        ("I", "C", "Widgets are recommended in all"),
        ("IIa", "B", "In patients with a loose gear "),
        ("IIb", "C", "In patients with a loose gear "),
        ("IIb", "C", "WDG may be considered for pati"),
        ("IIa", "C", "In patients with gears without"),
        ("IIa", "C", "GRS or WDG should be considere"),
    ]
    assert rows[1]["text"].endswith(
        "while receiving WDG/GRS therapy, the addition of a sprocket should be considered"
    )
    assert rows[3]["text"].endswith("a bad ratio")  # the sub-heading after it is not its own
    assert rows[4]["heading"] == "Gears without rods"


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


# ------------------------------------------------- hyphens a line's end took out


def test_a_word_printed_with_its_hyphen_gets_it_back_and_no_other_does():
    pages = [
        "The WDG-related gear and anti-GT widgets with the Gear-Wheel score in non-wid-get\n"
        "cases, 1-2 rods of type-2, and small-gear or smallgear parts; a widget-\n"
        "based count.\n",
        "Rods: gear-wheel\n",
    ]
    forms = er.hyphen_forms(pages)
    assert forms["WDGrelated"] == "WDG-related"
    assert forms["antiGT"] == "anti-GT"
    assert forms["GearWheel"] == "Gear-Wheel"
    assert forms["gearwheel"] == "gear-wheel"
    assert forms["nonwid-get"] == forms["non-widget"] == "non-wid-get"
    for joined in ("12", "type2", "smallgear", "widgetbased"):
        assert joined not in forms  # figures, a word printed whole, a hyphen only a break made
    rows = [
        {"text": "Offer WDGrelated gears and antiGT widgets (GearWheel), 12 type2 smallgear."},
        {"text": "Widgetbased rods.", "second_text": "Check WDGrelated rods"},
    ]
    er.rehyphenate(rows, forms)
    assert rows[0]["text"] == (
        "Offer WDG-related gears and anti-GT widgets (Gear-Wheel), 12 type2 smallgear."
    )
    assert rows[1] == {"text": "Widgetbased rods.", "second_text": "Check WDG-related rods"}
    assert er.rehyphenate(rows, {}) is rows


# ------------------------------------------------- twins: one run of words added


def _row(text, page, number=None):
    out = {"text": text, "page": page, "strength": "A", "certainty": "I"}
    if number:
        out["number"] = number
    return out


def test_twin_copies_one_adding_a_drug_to_a_regimen_are_disputed():
    a = _row(
        "Gadget-based regimens remain the basis of the care of WDG-related rod failure [I, A]", 4
    )
    b = _row(
        "Gadget-based regimens with the addition of sprocketmab is the basis of the care of "
        "WDG-related rod failure [I, A]",
        9,
    )
    assert er.twin_kinds(a, b, "graded") == ["words"]
    rows, found = er.mark_twins([a, b], "graded")
    assert found == [{"pages": [4, 9], "kinds": ["words"]}]
    assert all("twin" in r["disputed"] for r in rows)
    # two numbered statements, the one for a population of its own: not one printed twice
    a2, b2 = dict(a, number="7.1"), dict(b, number="7.2")
    assert er.twin_kinds(a2, b2, "graded") is None
    # an abbreviated unit of time is the same recommendation, not a difference
    c = _row("We recommend widget checks 14 d before rod insertion for at least 6 mo in adults", 3)
    d = _row(
        "We recommend widget checks 14 days before rod insertion for at least 6 months in adults",
        20,
    )
    assert er.twin_kinds(c, d, "graded") == []


def test_an_added_word_where_the_other_has_a_small_one_in_two_numbered_statements():
    a = _row("Transfer to a young widget unit or a gear centre may be considered.", 9, "6")
    b = _row("Transfer to an widget unit or a gear centre may be considered.", 9, "7")
    assert er.twin_kinds(a, b, "ai") is None
    a.pop("number"), b.pop("number")
    assert er.twin_kinds(a, b, "ai") == ["words"]


def test_the_model_rows_file_leads_to_its_pdf(tmp_path):
    (tmp_path / "_rows" / "sub").mkdir(parents=True)
    (tmp_path / "sub").mkdir()
    pdf = tmp_path / "sub" / "Widget 2031.pdf"
    pdf.write_bytes(b"%PDF")
    ai = str(tmp_path / "_rows" / "sub" / "Widget 2031.ai.jsonl")
    assert er.ai_file(str(tmp_path), "sub/Widget 2031.pdf") == ai
    assert er.pdf_of(ai) == str(pdf)
    assert er.pdf_of(str(pdf)) == str(pdf)
    gone = str(tmp_path / "_rows" / "Gadget 2031.ai.jsonl")
    assert er.pdf_of(gone) == gone
