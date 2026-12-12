# SPDX-License-Identifier: MIT
"""The bts family (`bts_rows`, `bts`): BTS marked statements as rows, by rule (issue #263, part of
#249), with the fixes of issues #334 and #338 (figure captions, a point's end, tables inside a
recommendation). evidence_rows.py does not ship; every text here is generated in BTS's shape
(BMJ's doubled marks, soft hyphens, two columns), none is a guideline's."""

import json
import os
import shutil

import pytest

from conftest import load_script

er = load_script("evidence_rows")

SHY = "­"
FOOT = "Smith AB, et al. Thorax 2031;86:1–40. doi:10.1136/thorax-2031-000001"


def page(n, *lines):
    return "\n".join(list(lines) + ["", FOOT, "", str(n)]) + "\n"


SUMMARY = page(
    1,
    "►► Additional supplemental material is published online",
    "only.",
    "",
    "Summary of recommendations and good practice points",
    "Widget effusion",
    "Recommendations",
    "►► Widget aspiration should be considered for the",
    "",
    "initial treatment of primary widget effusion in adults. (Conditional)",
    "►► Image-guided widget sampling should always be used to re-",
    "duce the risk of complications in high-" + SHY,
    "risk patients. (Strong—by",
    "consensus)",
    "►► For patients with suspected complex widget effusion (CWE):",
    "– If widget pH is ≤7.2, a drain should be inserted. (Strong—by consensus)",
    "–– If widget pH is ≥7.4, there is no indication for drainage. (Strong—by consensus)",
    "Good practice points",
    "✓✓ Widget counts should be sent in both plain and",
    "",
    "culture bottles when infection is possible.",
    "",
    "Widget follow-up",
    "✓✓ Discharge advice should be given to all patients",
)
SUMMARY_2 = page(
    2,
    "after a widget effusion.",
    "",
    "Why widgets are drained?",
    "✓✓ Is widget drainage better than widget aspiration?",
    "",
    "Introduction",
    "Widgets have been drained for many years.",
)
BODY = page(
    3,
    "Methods",
    "✓ Advised best practice based on the clinical experience of the GDG.",
    "Recommendations",
    "►► Widget aspiration should be considered for the initial treatment of PWE in adults.",
    "(Conditional)",
    "►► Widget lavage can be considered when aspiration fails. (Conditional—by consensus)",
    "✓✓ Discharge advice should be given to all patients after a widget effusion.",
)


def test_marked_statements_with_grade_and_the_summary_wording():
    rows = er.bts_rows([SUMMARY, SUMMARY_2, BODY])
    assert [(r["page"], r["strength"]) for r in rows] == [
        (1, "conditional"),
        (1, "strong, by consensus"),
        (1, "strong, by consensus"),
        (1, "strong, by consensus"),
        (1, "good practice point"),
        (1, "good practice point"),
        (3, "conditional, by consensus"),
    ]
    texts = [r["text"] for r in rows]
    # the grade is left out; the blank line inside a statement is not its end
    assert texts[0] == (
        "Widget aspiration should be considered for the initial treatment of primary widget "
        "effusion in adults."
    )
    # the line break's hyphen goes, the word's own (soft-hyphened) hyphen stays
    assert texts[1] == (
        "Image-guided widget sampling should always be used to reduce the risk of complications "
        "in high-risk patients."
    )
    # a recommendation in parts: each part a row, the stem before it
    assert texts[2] == (
        "For patients with suspected complex widget effusion (CWE): – If widget pH is ≤7.2, a "
        "drain should be inserted."
    )
    assert texts[3] == (
        "For patients with suspected complex widget effusion (CWE): – If widget pH is ≥7.4, "
        "there is no indication for drainage."
    )
    # a point runs over a blank line until its sentence ends, and over a page and its footer
    assert texts[4] == (
        "Widget counts should be sent in both plain and culture bottles when infection is possible."
    )
    assert texts[5] == "Discharge advice should be given to all patients after a widget effusion."
    # the body's shortened twin ("PWE") and its repeated point are left out; the body's own
    # recommendation stays; the front matter's arrow, the tick's legend and a question give none
    assert texts[6] == "Widget lavage can be considered when aspiration fails."
    assert not any("supplemental" in t or "Advised" in t or t.endswith("?") for t in texts)


def test_without_a_summary_every_statement_is_a_row():
    rows = er.bts_rows([BODY])
    assert [r["strength"] for r in rows] == [
        "conditional",
        "conditional, by consensus",
        "good practice point",
    ]


@pytest.mark.parametrize(
    "lines, strength",
    [
        (["▸ Offer widget surveillance to people", "with widgets ≥5 mm. Grade C"], "grade C"),
        (["▸ Do not prioritise widgets by route.", "Grade D"], "grade D"),
        (["➢➢ Perform a baseline widget X-ray. (D)"], "grade D"),
        (["✓✓ Monitor widgets with total IgE level. (B)"], "grade B"),
        (
            [
                "A3: A widget range of 88–92% is suggested",
                "(grade A for COPD, grade D for other",
                "conditions).",
            ],
            "grade A for COPD, grade D for other conditions",
        ),
    ],
)
def test_older_guidelines_grade_a_to_d(lines, strength):
    rows = er.bts_rows([page(1, *lines)])
    assert len(rows) == 1 and rows[0]["strength"] == strength
    assert not rows[0]["text"].endswith(("C", "D", ")", "(grade"))


def test_labelled_recommendations_keep_their_number_and_bulleted_parts():
    rows = er.bts_rows(
        [
            page(
                1,
                "A1: Aim for a normal widget saturation (grade D).",
                "C3: Widget gases should be checked in the following",
                "situations:",
                "• All critically ill patients (grade D).",
                "• Unexpected fall in widget saturation (grade C).",
            )
        ]
    )
    assert [(r["number"], r["strength"]) for r in rows] == [
        ("A1", "grade D"),
        ("C3", "grade D"),
        ("C3", "grade C"),
    ]
    assert rows[2]["text"] == (
        "Widget gases should be checked in the following situations: – Unexpected fall in "
        "widget saturation"
    )


LEFT = [
    "Recommendations",
    "►► Widget aspiration should be considered for",
    "   the initial treatment of widget effusion",
    "   in adults. (Conditional)",
    "Good practice points",
    "✓✓ Widget counts should be sent in both",
    "   plain and culture bottles.",
    "Widget follow-up after a first effusion",
    "is described in the next section of this",
]
RIGHT = [
    "guideline, with its evidence.",
    "✓✓ Discharge advice should be given",
    "   to all patients.",
    "►► Widget lavage can be considered when",
    "   aspiration fails. (Strong)",
    "",
    "",
    "",
    "",
]


def two_columns(left, right, at=50, side=None):
    lines = []
    for i, (a, b) in enumerate(zip(left, right)):
        s = side[i] if side and i < len(side) else ""
        lines.append((s.ljust(30) if side else "") + a.ljust(at) + b)
    return "\n".join(lines) + "\n"


def test_a_page_in_two_columns_reads_one_column_after_the_other():
    text = er.layout_columns(two_columns(LEFT, RIGHT))
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    assert lines.index("in adults. (Conditional)") < lines.index("guideline, with its evidence.")
    rows = er.bts_rows([text])
    assert [(r["text"], r["strength"]) for r in rows] == [
        (
            "Widget aspiration should be considered for the initial treatment of widget effusion "
            "in adults.",
            "conditional",
        ),
        # the line back at the tick's indent is the text after the point, not part of it
        ("Widget counts should be sent in both plain and culture bottles.", "good practice point"),
        ("Discharge advice should be given to all patients.", "good practice point"),
        ("Widget lavage can be considered when aspiration fails.", "strong"),
    ]


def test_a_first_page_side_column_beside_part_of_the_page():
    filler = ["Widgets are discussed in the text", "that follows, with their evidence."] * 30
    side = ["For numbered affiliations", "see end of article.", "Correspondence to"] * 7
    page_text = two_columns(LEFT + filler, RIGHT + filler, side=side)
    # the side column stands beside a third of the page: too few lines for the page's division
    assert len(er.column_cuts(page_text.splitlines())) == 1
    text = er.layout_columns(page_text, side=True)
    rows = er.bts_rows([text])
    assert rows[0]["text"].startswith("Widget aspiration should be considered for the initial")
    assert len(rows) == 4
    # without `side`, the side column's text runs into the first column
    assert er.bts_rows([er.layout_columns(page_text)])[0]["text"] != rows[0]["text"]


def test_a_heading_over_both_columns_stands_whole():
    page_text = "Summary of recommendations and good practice points\n" + two_columns(LEFT, RIGHT)
    text = er.layout_columns(page_text)
    assert "Summary of recommendations and good practice points" in text.splitlines()


def test_the_bts_family_on_the_command_line(tmp_path, capsys, monkeypatch):
    for name in ("BTS widgets 2031.pdf", "BTS empty 2030.pdf", "NICE NG999 2031.pdf"):
        (tmp_path / name).write_text("x")
    fake = {"BTS widgets 2031.pdf": [SUMMARY, SUMMARY_2, BODY], "BTS empty 2030.pdf": ["None."]}
    monkeypatch.setitem(
        er.PARSERS, "bts", lambda p, reading: er.bts_rows(fake[os.path.basename(p)])
    )
    out_json = tmp_path / "rows.json"
    assert er.main(["bts", str(tmp_path), "--raw", "--json", str(out_json)]) == 0
    table = capsys.readouterr().out
    assert (
        "| BTS widgets 2031.pdf | 7 | 2 | conditional 1, conditional, by consensus 1, "
        "good practice point 2, strong, by consensus 3 | 0 |"
    ) in table
    assert "NICE" not in table and "none from 1: BTS empty 2030.pdf" in table
    assert len(json.loads(out_json.read_text())["BTS widgets 2031.pdf"]) == 7


def tiny_pdf(path, columns):
    """A one-page PDF of two columns of text lines, written by hand (Helvetica, no compression)."""
    body = "BT /F1 9 Tf"
    for x, lines in zip((50, 310), columns):
        for i, line in enumerate(lines):
            esc = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            body += " 1 0 0 1 %d %d Tm (%s) Tj" % (x, 780 - 12 * i, esc)
    body += " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [5 0 R] /Count 1 >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        "<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body),
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        "/Resources << /Font << /F1 3 0 R >> >> >>",
    ]
    out, offsets = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += "%d 0 obj\n%s\nendobj\n" % (i, o)
    xref = len(out)
    out += "xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += "".join("%010d 00000 n \n" % o for o in offsets)
    out += "trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    path.write_bytes(out.encode("latin-1"))


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="needs pdftotext")
def test_a_two_column_pdf_read_by_pdftotext(tmp_path):
    pdf = tmp_path / "BTS widgets 2031.pdf"
    left = [
        "A1: Aim for a normal widget saturation in all",
        "acutely ill patients (grade D).",
        "A2: The target widget range for most adults",
        "is 94-98% (grade C).",
    ]
    right = [
        "B1: Widget saturation should be checked by",
        "trained staff in all breathless patients",
        "(grade D).",
        "Widgets are discussed further in section 9.",
    ]
    tiny_pdf(pdf, [left, right])
    rows = er.bts(str(pdf))
    assert [(r["number"], r["strength"]) for r in rows] == [
        ("A1", "grade D"),
        ("A2", "grade C"),
        ("B1", "grade D"),
    ]
    assert rows[2]["text"] == (
        "Widget saturation should be checked by trained staff in all breathless patients"
    )


def test_a_good_practice_point_that_leads_into_its_list_is_read_with_it():
    """Issue #323: a point ending with a colon goes on over the blank line a column leaves to
    its list; the next tick ends it."""
    rows = er.bts_rows(
        [
            page(
                1,
                "✓✓ A widget is defined by one or more of",
                "   the following:",
                "",
                "   ºº Widget ratio >1 (internal lumen",
                "      vs adjacent artery)",
                "   ºº Lack of widget tapering.",
                "✓✓ Widget scans should be read by two people.",
            )
        ]
    )
    assert [r["text"] for r in rows] == [
        "A widget is defined by one or more of the following: ºº Widget ratio >1 (internal "
        "lumen vs adjacent artery) ºº Lack of widget tapering.",
        "Widget scans should be read by two people.",
    ]


def test_a_bts_figure_caption_inside_a_statement_is_taken_out():
    rows = er.bts_captions(
        [
            {
                "text": "Offer widgets when there has ii4 Figure 4 Widget treatment algorithm. "
                "WA, widget arm; GB, gadget box. been no gadget."
            },
            {"text": "See figure 2 for widgets."},
        ]
    )
    assert [r["text"] for r in rows] == [
        "Offer widgets when there has been no gadget.",
        "See figure 2 for widgets.",
    ]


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
