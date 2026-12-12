# SPDX-License-Identifier: MIT
"""Reading a PDF and tidying a row's text, the sections every family reads through
(`evidence_rows.py`): a symbol font's glyphs put right (`font_runs_of`, `font_signs`, `font_keys`;
issues #330, #338, #340), a file's control characters read as the signs they stand for
(`control_signs`), comparison signs (`clean_signs`), a power of ten whose exponent is printed
raised or set on a line of its own (`raised_powers`, `raise_powers`, `lost_powers`, `tidy`;
issues #334, #340) and hyphens a line's end took out (`rehyphenate`, issue #348).
evidence_rows.py does not ship; every text here is generated, none is a guideline's."""

import subprocess
import zlib

from conftest import load_script

er = load_script("evidence_rows")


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


def bbox(*words):
    """`pdftotext -bbox` output of one page: words as (x0, y0, x1, y1, text)."""
    out = ['<doc><page width="595" height="842">']
    out += ['<word xMin="%s" yMin="%s" xMax="%s" yMax="%s">%s</word>' % w for w in words]
    return "\n".join(out + ["</page></doc>"])


RAISED = bbox(
    (100, 100, 130, 112, "30×10"),
    (130.1, 98, 133.5, 105, "9"),
    (136, 100, 150, 112, "per"),
    (60, 200, 70, 212, "(10"),
    (70.1, 198, 73.5, 205, "7"),
    (300, 300, 312, 312, "106"),  # a plain number: not raised
)


def test_raised_powers_finds_a_small_raised_digit_after_ten():
    assert er.raised_powers(RAISED) == [{"9", "7"}]
    # its top hardly above the word's, its foot well above the line: raised
    near = bbox((355.6, 73.7, 391.7, 88.3, "30×10"), (391.7, 72.6, 396.2, 81.3, "9"))
    assert er.raised_powers(near) == [{"9"}]
    # set below the line (a subscript): no exponent
    low = bbox((100, 100, 130, 112, "30×10"), (130.1, 106, 133.5, 114, "9"))
    assert er.raised_powers(low) == [set()]
    # the same digit on the line, as large as the word before it: no exponent
    assert er.raised_powers(bbox((100, 100, 130, 112, "30×10"), (130.1, 100, 137, 112, "9"))) == [
        set()
    ]


def test_raise_powers_writes_the_exponent_raised_where_the_page_printed_it():
    rows = [
        {"page": 1, "text": "Widgets below 30×109 per litre and 0.5 × 109/l count."},
        {"page": 1, "text": "Gadgets over 10 000 copies/mL (107 copies/L) are fine."},
        {"page": 1, "text": "Widgets in 109 people at 106 cells/L and x 100 per litre."},
        {"page": 3, "text": "Widgets below 30×109 per litre."},  # its page printed none
    ]
    rows, changed = er.raise_powers(rows, [{"9", "7"}, set(), set()])
    assert changed == 2
    assert rows[0]["text"] == "Widgets below 30×10⁹ per litre and 0.5 × 10⁹/l count."
    assert rows[1]["text"] == "Gadgets over 10 000 copies/mL (10⁷ copies/L) are fine."
    assert rows[2]["text"] == "Widgets in 109 people at 106 cells/L and x 100 per litre."
    assert rows[3]["text"] == "Widgets below 30×109 per litre."


def test_tidy_reads_the_pages_of_rows_with_a_flattened_power_only(tmp_path):
    path = tmp_path / "Widget 2031.pdf"
    path.write_bytes(b"%PDF")
    asked = []

    def run(args, **kw):
        asked.append(args)
        return subprocess.CompletedProcess(args, 0, RAISED.encode(), b"")

    rows = [
        {"page": 2, "text": "Offer widgets below 30×109 per litre."},
        {"page": 5, "text": "Offer gadgets."},
    ]
    er.tidy(rows, str(path), er.Reading(run))
    assert rows[0]["text"] == "Offer widgets below 30×10⁹ per litre."
    assert sorted(a[a.index("-f") + 1] for a in asked) == ["2", "3"]
    assert er.tidy([{"page": 1, "text": "Offer gadgets."}], str(path), er.Reading(run))
    assert len(asked) == 2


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


# ------------------------------------------------- one file's comparison signs in its fonts


def test_one_files_comparison_signs_set_in_a_pi_and_entity_fonts():
    runs = er.font_runs_of(
        _xml(
            [
                ("AdvMinion", "widgets of"),
                ("AdvPi1", "4"),
                ("AdvMinion", "0.3 units and gadgets"),
                ("AdvEls-ent5", "X"),
                ("AdvMinion", "1.5 times, cogs"),
                ("AdvEls-ent4", "o"),
                ("AdvMinion", "0.5 per hour, sprockets"),
                ("AdvEls-ent4", "p"),
                ("AdvMinion", "48 hours, levers"),
                ("AdvEls-ent7", "B"),
                ("AdvMinion", "40 hours; the"),
                ("AdvPi1", "4"),
                ("AdvMinion", "widgets"),  # no figure after it: left as read
            ]
        )
    )
    page = (
        "widgets of 40.3 units and gadgets X1.5 times, cogs o0.5 per hour, sprockets p48 hours,"
        " levers B40 hours; the 4widgets\n"
    )
    keys = er.font_keys(runs, "KDIGO AKI 2012.pdf")
    assert er.font_signs([page], runs, keys) == [
        "widgets of >0.3 units and gadgets ≥1.5 times, cogs <0.5 per hour, sprockets ≤48 hours,"
        " levers ~40 hours; the 4widgets\n"
    ]
    # another file's same fonts set other glyphs: nothing put right
    assert er.font_signs([page], runs, er.font_keys(runs, "Widget guideline 2031.pdf")) == [page]


# ------------------------------------------------- a power of ten whose exponent was set apart


def test_a_lost_exponent_on_a_line_of_its_own_is_put_back_on_a_page():
    page = "gadgets in widgets and\n9\nwidget count <\n150x 10 /L (strong).\n"
    assert er.lost_powers(page, {"9"}, lone=True) == (
        "gadgets in widgets and\nwidget count <\n150x 10⁹ /L (strong).\n"
    )
    # two exponents on the page: which was lost cannot be told
    assert er.lost_powers(page, {"9", "7"}, lone=True) == page
    # on a page, no line of its own with the exponent: left as read
    bare = "gadgets in widgets and\nwidget count <\n150x 10 /L (strong).\n"
    assert er.lost_powers(bare, {"9"}, lone=True) == bare
    # too far above it
    far = "9\n" + "widget\n" * 5 + "150×10 /L\n"
    assert er.lost_powers(far, {"9"}, lone=True) == far
    # a figure that is no power of ten ("x 100/L", "10/L" with no sign): left
    plain = "9\nwidgets x 100/L and 10/L\n"
    assert er.lost_powers(plain, {"9"}, lone=True) == plain


def test_a_rows_lost_exponent_needs_one_exponent_on_its_pages():
    rows = [
        {"page": 1, "text": "Offer widgets when the gadget count is ≤150× 10 /L."},
        {"page": 3, "text": "Offer widgets when the gadget count is ≤150× 10 /L."},
        {"page": 5, "text": "Offer widgets when the gadget count is ≤150× 10 /L."},
    ]
    rows, changed = er.raise_powers(rows, [{"9"}, set(), set(), set(), {"9"}, {"7"}])
    assert changed == 1
    assert rows[0]["text"] == "Offer widgets when the gadget count is ≤150× 10⁹ /L."
    assert rows[1]["text"].endswith("150× 10 /L.")  # its pages printed none
    assert rows[2]["text"].endswith("150× 10 /L.")  # its pages printed two


def test_a_footnotes_double_dagger_before_a_figure_is_no_sign():
    # a whole page holds footnote marks the rows did not: after a word or figure, in a list of
    # marks, or opening a footnote after a sentence
    for text in (
        "widget syndrome‡11,17",
        "16‡ 21 gadgets",
        "widgets†,‡ 1",
        "Studies of widgets. ‡6 trials in 9 records.",
        "Gadgets in Older Adults‡\n1 Widget Lab",
    ):
        assert er.clean_signs(text) == text
    # the sign itself, after a space, a bracket, a line's start or an abbreviation's stop
    assert er.clean_signs("for ‡ 5 days (‡3 cogs) and\n‡70 widgets") == (
        "for ≥5 days (≥3 cogs) and\n≥70 widgets"
    )
    assert er.clean_signs("‡2 gadgets, e.g. ‡4 widgets") == "≥2 gadgets, e.g. ≥4 widgets"
