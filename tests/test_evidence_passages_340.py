# SPDX-License-Identifier: MIT
"""Issue #340 (part of #245): the passages (the library's full-text index and database) read
through the same sign, unit and power-of-ten fixes as the rows, a font's comparison signs of one
file, and a power of ten whose exponent pdftotext set on a line of its own. evidence_rows.py and
evidence_index.py do not ship; every text here is generated, none is a guideline's."""

import importlib.util
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


er = _load("evidence_rows")
ei = _load("evidence_index")


def _xml(runs):
    fonts = sorted({f for f, _ in runs})
    ids = {f: str(i) for i, f in enumerate(fonts)}
    out = ['<?xml version="1.0"?>', "<pdf2xml>", '<page number="1" position="absolute">']
    out += ['<fontspec id="%s" size="9" family="ABCDEF+%s"/>' % (ids[f], f) for f in fonts]
    out += ['<text top="1" left="1" font="%s">%s</text>' % (ids[f], t) for f, t in runs]
    return "\n".join(out + ["</page>", "</pdf2xml>"])


def bbox(*pages):
    """`pdftotext -bbox` output: each page's words as (x0, y0, x1, y1, text)."""
    out = ["<doc>"]
    for words in pages:
        out.append('<page width="595" height="842">')
        out += ['<word xMin="%s" yMin="%s" xMax="%s" yMax="%s">%s</word>' % w for w in words]
        out.append("</page>")
    return "\n".join(out + ["</doc>"])


NINE = [(100, 100, 130, 112, "30×10"), (130.1, 98, 133.5, 105, "9")]  # a raised 9 after "10"
SEVEN = [(60, 200, 70, 212, "(10"), (70.1, 198, 73.5, 205, "7")]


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


# ------------------------------------------------- the passages' pages


def _runner(text, raised, asked):
    def run(args, **kw):
        asked.append(args)
        if "-bbox" in args:
            n = int(args[args.index("-f") + 1])
            return subprocess.CompletedProcess(args, 0, bbox(raised.get(n, [])).encode(), b"")
        return subprocess.CompletedProcess(args, 0, text.encode(), b"")

    return run


def test_passage_pages_put_signs_and_powers_right_reading_only_pages_with_a_power(tmp_path):
    path = tmp_path / "Widget guideline 2031.pdf"
    path.write_bytes(b"%PDF")
    text = (
        "widgets >_3 a day\f"
        "gadgets below 30×109 per litre\f"
        "no figures here\f"
        "widget count\n9\n≤150× 10 /L\f"
    )
    asked = []
    pages = er.passage_pages(str(path), er.Reading(_runner(text, {2: NINE, 4: NINE}, asked)))
    assert pages == [
        "widgets ≥3 a day",
        "gadgets below 30×10⁹ per litre",
        "no figures here",
        "widget count\n≤150× 10⁹ /L",
        "",  # pdftotext's output ends in a form feed, as evidence_index's split has it
    ]
    assert sorted(a[a.index("-f") + 1] for a in asked if "-bbox" in a) == ["2", "4"]


def test_passage_pages_leave_a_power_the_page_did_not_print_raised(tmp_path):
    path = tmp_path / "Widget guideline 2031.pdf"
    path.write_bytes(b"%PDF")
    text = "gadgets below 30×109 per litre\f(107 copies/L)\f"
    pages = er.passage_pages(str(path), er.Reading(_runner(text, {2: SEVEN}, [])))
    assert pages == ["gadgets below 30×109 per litre", "(10⁷ copies/L)", ""]


def test_the_index_reads_its_passages_through_the_rows_fixes(tmp_path):
    path = tmp_path / "Widget guideline 2031.pdf"
    path.write_bytes(b"%PDF")
    text = "Widgets\n\nGive widgets >_3 a day to gadget users below 30×109 per litre.\f"
    run = _runner(text, {1: NINE}, [])
    fixed = ei.document_blocks(str(path), run, er)
    assert fixed[-1][2].endswith("≥3 a day to gadget users below 30×10⁹ per litre.")
    # without the rows module the passages are pdftotext's reading, as before
    plain = ei.document_blocks(str(path), run)
    assert plain[-1][2].endswith(">_3 a day to gadget users below 30×109 per litre.")
    # and the same pages, one for one (the empty one after the last form feed too)
    assert len(ei.pdf_pages(str(path), run, er)) == len(ei.pdf_pages(str(path), run)) == 2


def test_a_fault_in_the_fixes_costs_them_not_the_passages(tmp_path):
    path = tmp_path / "Widget guideline 2031.pdf"
    path.write_bytes(b"%PDF")

    class Broken:
        Reading = er.Reading

        @staticmethod
        def passage_pages(path, reading):
            raise KeyError("widget")

    run = _runner("widgets >_3\f", {}, [])
    assert ei.pdf_pages(str(path), run, Broken) == ["widgets >_3", ""]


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
