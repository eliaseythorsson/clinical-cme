# SPDX-License-Identifier: MIT
"""Issue #340 (part of #245): the passages (the library's full-text index and database) read
through the same sign, unit and power-of-ten fixes as the rows (`passage_pages`, and the index's
`pdf_pages`). evidence_rows.py and evidence_index.py do not ship; every text here is generated,
none is a guideline's."""

import subprocess

from conftest import load_script

er = load_script("evidence_rows")
ei = load_script("evidence_index")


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
