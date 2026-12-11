# SPDX-License-Identifier: MIT
"""Issue #330 (part of #249): the fixes after the independent gate of wave B. A symbol font's
glyphs put right (micro sign, dash, tilde, ESC's "<" and ">"), a file's control characters read
as the signs they stand for, ESGE's statements read by column with their labels, and the status
label "Revisited". evidence_rows.py does not ship; every text here is generated, none is a
guideline's."""

import importlib.util
import os
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)


def xml(*pages):
    """`pdftohtml -xml` output: pages of (font, text) runs, fonts named as a subset is."""
    fonts = sorted({f for runs in pages for f, _ in runs})
    ids = {f: str(i) for i, f in enumerate(fonts)}
    out = ['<?xml version="1.0"?>', "<pdf2xml>"]
    for n, runs in enumerate(pages, 1):
        out.append('<page number="%d" position="absolute" top="0" left="0">' % n)
        if n == 1:
            out += [
                '\t<fontspec id="%s" size="14" family="ABCDEF+%s" color="#000000"/>' % (ids[f], f)
                for f in fonts
            ]
        for font, text in runs:
            text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            out.append(
                '<text top="1" left="1" width="9" height="9" font="%s">%s</text>'
                % (ids[font], text)
            )
        out.append("</page>")
    return "\n".join(out + ["</pdf2xml>"])


TEXT_FONT = "AdvTT0widget"


def test_font_runs_of_reads_each_run_with_its_font():
    raw = xml([(TEXT_FONT, "a widget dose 5 &"), ("AdvPi1", "m")]).replace("dose", "<b>dose</b>")
    assert er.font_runs_of(raw) == [[(TEXT_FONT, "a widget dose 5 &"), ("AdvPi1", "m")]]
    assert er._font_family("ABCDEF+AdvPS3F4C13+fb") == "AdvPS3F4C13"
    assert er._font_family("AdvPi1") == "AdvPi1"


def test_a_greek_fonts_m_before_a_unit_is_the_micro_sign():
    runs = er.font_runs_of(
        xml(
            [
                (TEXT_FONT, "give widgetin 50-100"),
                ("AdvPS3F4C13", "m"),
                (TEXT_FONT, "g/day and 2 mg of gadget, then 300"),
                ("AdvPi1", "m"),
                (TEXT_FONT, "mol/L"),
            ]
        )
    )
    page = "give widgetin 50-100 mg/day and 2 mg of gadget,\nthen 300 mmol/L\n"
    assert er.font_signs([page], runs) == [
        "give widgetin 50-100 µg/day and 2 mg of gadget,\nthen 300 µmol/L\n"
    ]
    # a font's "m" with no unit after it is left as read
    runs = er.font_runs_of(xml([(TEXT_FONT, "the widget"), ("AdvPi1", "m"), (TEXT_FONT, "odel")]))
    assert er.font_signs(["the widget model"], runs) == ["the widget model"]


def test_dash_and_tilde_glyphs_and_a_place_that_cannot_be_told():
    runs = er.font_runs_of(
        xml(
            [
                (TEXT_FONT, "widget"),
                ("AdvPS44A44B", "e"),
                (TEXT_FONT, "gadget scans in"),
                ("AdvPS3FDD77", "w"),
                (TEXT_FONT, "30% of cases"),
            ]
        )
    )
    page = "widgetegadget scans in w30% of cases"
    assert er.font_signs([page], runs) == ["widget–gadget scans in ~30% of cases"]
    # the glyph's text around it not found in the reading: left as read
    runs = er.font_runs_of(xml([(TEXT_FONT, "ab"), ("AdvPS44A44B", "e"), (TEXT_FONT, "cd")]))
    assert er.font_signs(["cd then abxecd"], runs) == ["cd then abxecd"]
    # a page with no such glyph, and no runs at all, come back as read
    assert er.font_signs(["plain widgets"], []) == ["plain widgets"]


def test_the_esc_fonts_comparison_signs_read_beside_a_table_column():
    runs = er.font_runs_of(
        xml(
            [
                (TEXT_FONT, "a widget elevation"),
                ("AdvPS7DA6", "."),
                (TEXT_FONT, "ULN and LVEF"),
                ("AdvPS7DA6", ","),
                (TEXT_FONT, "40% today"),
            ]
        )
    )
    # -layout sets the next column's cells after the glyph on its line
    page = "a widget elevation .     I    C\nULN and LVEF , 40% today\n"
    assert er.font_signs([page], runs) == [
        "a widget elevation >     I    C\nULN and LVEF < 40% today\n"
    ]
    assert er.clean_signs("LVEF < 40% and > 2 widgets", "ESC VA 2022.pdf") == (
        "LVEF <40% and >2 widgets"
    )


def test_elseviers_comparison_signs_set_as_dollar_hash_and_stops():
    runs = er.font_runs_of(
        xml(
            [
                (TEXT_FONT, "stop widgets for"),
                ("AdvOT8817665d", "#"),
                (TEXT_FONT, "7 days when gadgets reach"),
                ("AdvOT8817665d", "$"),
                (TEXT_FONT, "20% (index"),
                ("AdvOT8817665d", "."),
                (TEXT_FONT, "35, count"),
                ("AdvOT8817665d", ","),
                (TEXT_FONT, "25 000/"),
                ("AdvOT8817665d", "m"),
                (TEXT_FONT, "L). Widgets end."),
            ]
        )
    )
    page = (
        "stop widgets for # 7 days when gadgets reach\n$ 20% (index . 35, count , 25 000/mL)."
        " Widgets end.\n"
    )
    assert er.font_signs([page], runs) == [
        "stop widgets for ≤ 7 days when gadgets reach\n≥ 20% (index > 35, count < 25 000/µL)."
        " Widgets end.\n"
    ]
    runs = er.font_runs_of(
        xml(
            [
                (TEXT_FONT, "resume widgets"),
                ("AdvPS_SSYB", "£"),
                (TEXT_FONT, "24 hours, or after a"),
                ("AdvPS_SSYB", "‡"),
                (TEXT_FONT, "40% fall in gadgets"),
            ]
        )
    )
    page = "resume widgets £ 24 hours, or after a ‡ 40% fall in gadgets\n"
    assert er.font_signs([page], runs) == [
        "resume widgets ≤ 24 hours, or after a ≥ 40% fall in gadgets\n"
    ]


def test_a_files_control_characters_are_the_signs_seen_on_its_pages():
    page = "\x03 Give widgets for grade \x022 events at \x0410 mg, \x05 gadgets, 3 \x06 30 mg\n"
    assert er.control_signs([page], "ESMO irAE 2022.pdf") == [
        "\x03 Give widgets for grade ≥2 events at ≤10 mg, ± gadgets, 3 × 30 mg\n"
    ]
    assert er.control_signs([page], "ESMO widgets 2031.pdf") == [page]
    assert er.control_signs(["a score <\x052"], "ESMO bone health in cancer 2020.pdf") == [
        "a score <−2"
    ]
    # a sign at a line's start is not taken for a bullet any more
    rows = er.graded_rows(
        [
            er.control_signs(
                ["Widget care\n\n\x03 In grade \x022 widgets, stop the gadget [IV, A].\n"],
                "ESMO irAE 2022.pdf",
            )[0]
        ]
    )
    assert [r["text"] for r in rows] == ["In grade ≥2 widgets, stop the gadget [IV, A]"]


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


def test_font_runs_asks_pdftohtml_only_for_a_file_with_one_of_the_fonts(tmp_path):
    pdf = tmp_path / "widgets.pdf"
    calls = []

    class Done:
        stdout, returncode = xml([(TEXT_FONT, "5"), ("AdvPi1", "m"), (TEXT_FONT, "g")]).encode(), 0

    def run(cmd, **kw):
        calls.append(cmd[0])
        return Done()

    def objstm(text):
        return b"<< /Type /ObjStm /N 1 >>\nstream\n" + zlib.compress(text) + b"\nendstream"

    want = [[(TEXT_FONT, "5"), ("AdvPi1", "m"), (TEXT_FONT, "g")]]
    for data, asked, runs in (
        (b"%PDF-1.4 widgets", [], []),
        (b"%PDF-1.5 " + objstm(b"/BaseFont /ABCDEF+AdvTT0widget"), [], []),
        (b"%PDF-1.5 " + objstm(b"/BaseFont /ABCDEF+AdvPi1"), ["pdftohtml"], want),
        (b"%PDF-1.4 /FontName /ABCDEF+AdvPi1", ["pdftohtml"], want),
    ):
        reading = er.Reading(run)
        calls[:] = []
        pdf.write_bytes(data)
        got, keys = er.font_runs(str(pdf), reading)
        assert (got, calls) == (runs, asked)
    er.font_runs(str(pdf), reading)
    assert calls == ["pdftohtml"]  # kept for the file, in its reading
