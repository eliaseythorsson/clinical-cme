# SPDX-License-Identifier: MIT
"""The esc family (`esc_rows`, `esc`): ESC class and level tables as rows, by rule (issue #265,
part of #249), with the fixes of issues #334, #336 and #348 (rows run together, reference numbers
and raised marks taken out, rows that end without a full stop). evidence_rows.py does not ship;
every text here is generated in ESC's layout, none is a guideline's."""

import shutil
import subprocess

import pytest

from conftest import load_script

er = load_script("evidence_rows")

WIDTH = 64  # characters of one column in a -layout reading


def cell(text, cls=None, level=None):
    """A table line as -layout gives it: the text, then the class and level far to the right."""
    if cls is None:
        return text
    return "%-48s%6s%10s" % (text, cls, level)


def side_by_side(left, right):
    """The whole page in -layout: the two columns' lines next to each other."""
    n = max(len(left), len(right))
    left, right = left + [""] * (n - len(left)), right + [""] * (n - len(right))
    return "\n".join(("%-*s %s" % (WIDTH, a, b)).rstrip() for a, b in zip(left, right))


PROSE = [
    "4.1. Patients at risk of widget failure",
    "Widget failure is common in adults with a low widget count,",
    "and its risk rises with age and with how long the count has",
    "been low. Treating the count early lowers the risk of failure.12",
    "Several scores estimate that risk, and they may be considered",
    "when a decision about treatment is close.13,14",
]

TABLE = [
    "Recommendation Table 1 — Recommendations for preven-",
    "tion of widget failure (see Evidence Tables 1–4)",
    "",
    "Recommendations                                   Classa    Levelb",
    "",
    "Strict widget control (widget count above",
    "4 per day) is recommended in patients with",
    cell("", "I", "A"),
    "a low count or stage B widget failure to",
    "reduce the risk of failure.63–69,102",
    "A widget inhibitor is recommended in patients",
    cell("with diabetes and CKDc to reduce the risk of", "I", "B1"),
    "failure or death.e 104",
    "Widget scores should be considered in",
    cell("patients at moderate risk.105–108", "IIa", "C"),
    "                                                         Continued",
]


def page_views(left, right):
    """(plain, whole, left, right) of one two-column page. `plain`, the reading without -layout,
    gives each column's lines in turn and the table's cells after its text, scrambled the way
    pdftotext gives some guidelines' tables (ESC HF 2026)."""
    strip = [er.ESC_CELL_END.sub("", line).rstrip() for line in right]
    text = [line for line in strip if line.strip() and not er.ESC_CELL_ONLY.match(line)]
    cells = [
        "%s\n%s" % m.groups()
        for line in right
        for m in [er.ESC_CELL_END.search(line) or er.ESC_CELL_ONLY.match(line)]
        if m
    ]
    plain = "\n".join(left + text[:9] + cells + text[9:]) + "\n"
    return plain, side_by_side(left, right), "\n".join(left), "\n".join(right)


def rows_of(*pages, **kw):
    plain, whole, left, right = zip(*pages)
    return er.esc_rows(list(plain), list(whole), list(left), list(right))


def test_a_table_in_one_column_with_its_class_and_level():
    rows = rows_of(page_views(PROSE, TABLE))
    assert [(r["class"], r["level"]) for r in rows] == [("I", "A"), ("I", "B1"), ("IIa", "C")]
    first, second, third = rows
    assert first == {
        "page": 1,
        "section": "Recommendation Table 1 — Recommendations for prevention of widget failure",
        "text": "Strict widget control (widget count above 4 per day) is recommended in patients "
        "with a low count or stage B widget failure to reduce the risk of failure.",
        "class": "I",
        "level": "A",
        "strength": "I",
    }
    # the cell on a line of the text, a footnote letter and references after the full stop
    assert second["text"] == (
        "A widget inhibitor is recommended in patients with diabetes and CKDc to reduce the risk "
        "of failure or death."
    )
    assert third["text"] == "Widget scores should be considered in patients at moderate risk."


def test_the_whole_page_alone_gives_no_row_mixed_with_the_other_column():
    plain, whole, _, _ = page_views(PROSE, TABLE)
    rows = er.esc_rows([plain], [whole])
    for r in rows:  # every row it keeps is the table's own text
        assert "Treating" not in r["text"] and "Several scores" not in r["text"]
    assert len(rows) <= 3


def test_the_summary_tables_are_left_out_and_the_body_kept():
    summary = [
        "2.4. What is new",
        "Table 3 New recommendations",
        "Recommendations                                   Classa    Levelb",
        cell("Widget scores should be considered in patients.", "IIa", "C"),
        "Section 5 — Treatment",
        cell("A widget inhibitor is recommended in adults.", "I", "A"),
    ]
    rows = rows_of(page_views(summary, []), page_views(PROSE, TABLE))
    assert [r["page"] for r in rows] == [2, 2, 2]
    what_to_do = [
        "13. ‘What to do’ and ‘what not to do’ messages from the guidelines",
        "Recommendations                                   Classa    Levelb",
        cell("Strict widget control is recommended in adults.", "I", "A"),
    ]
    assert len(rows_of(page_views(PROSE, TABLE), page_views(what_to_do, []))) == 3


def test_a_heading_row_and_the_abbreviations_under_the_table():
    table = [
        "Recommendations for diagnosis",
        "Recommendations                                   Classa    Levelb",
        "Suspected widget failure with instability",
        "In suspected high-risk widget failure, a",
        cell("bedside widget count is recommended for", "I", "C"),
        "diagnosis.169",
        "CKD, chronic kidney disease; HF, heart failure;",
        "a",
        "Class of recommendation.",
    ]
    (row,) = rows_of(page_views(PROSE, table))
    assert row["section"] == "Recommendations for diagnosis"
    assert row["text"] == (
        "In suspected high-risk widget failure, a bedside widget count is recommended for "
        "diagnosis."
    )


def test_a_full_width_table_cut_by_the_halves_reads_from_the_whole_page():
    lines = [
        "Recommendation Table 8 — Recommendations for discharge",
        "Recommendations" + " " * 100 + "Classa    Levelb",
        "Careful evaluation before discharge is recommended in patients hospitalized for widget "
        "failure to exclude",
        cell("persistent signs of congestion.", "I", "C"),
    ]
    whole = "\n".join(lines)
    plain = "\n".join(er.ESC_CELL_END.sub("", x) for x in lines) + "\nI\nC\n"
    cut_left = "\n".join(x[:60] for x in lines)  # a half cuts the long line mid-word
    cut_right = "\n".join(x[56:] for x in lines)
    (row,) = er.esc_rows([plain], [whole], [cut_left], [cut_right])
    assert row["text"].startswith("Careful evaluation before discharge")
    assert row["text"].endswith("persistent signs of congestion.")


def test_a_row_the_page_cuts_off_is_not_kept():
    table = TABLE[:6] + ["4 per day) is recommended in patients with", cell("", "I", "A")]
    assert rows_of(page_views(PROSE, table)) == []


def test_furniture_margin_marks_and_the_column_rule_are_left_out():
    table = [
        "h     Recommendation Table 2 — Recommendations for",
        "e     treatment",
        "      Recommendations                                   Classa    Levelb",
        "d     A widget inhibitor is recommended in all",
        "                                                                    © ESC 2031",
        cell("   ..  adults with widget failure.12", "I", "A"),
        "n",
    ]
    (row,) = rows_of(page_views(PROSE, table))
    assert row["text"] == "A widget inhibitor is recommended in all adults with widget failure."
    assert row["section"] == "Recommendation Table 2 — Recommendations for treatment"


def test_recommendations_without_a_full_stop_are_read_by_sentence():
    table = ["Recommendation Table 3 — Recommendations for testing", TABLE[3]]
    for n in range(4):
        table += [
            "A widget count number %d is recommended in" % n,
            cell("patients with suspected widget failure", "I", "C"),
            "and in their relatives2%d,3%d" % (n, n),
        ]
    rows = rows_of(page_views(PROSE, table))
    assert len(rows) == 4
    assert rows[0]["text"] == (
        "A widget count number 0 is recommended in patients with suspected widget failure and "
        "in their relatives"
    )


def test_pdf_halves_split_at_the_middle_of_the_crop_box():
    def run(args, **kw):
        out = b"MediaBox:  0.00  0.00  664.21  862.64\nCropBox:  32.58  34.00  634.58  828.64\n"
        return subprocess.CompletedProcess(args, 0, out, b"")

    assert er.pdf_halves("x.pdf", er.Reading(run)) == ((0, 339), (327, 343))

    def fail(args, **kw):
        raise OSError("no pdfinfo")

    assert er.pdf_halves("x.pdf", er.Reading(fail)) == ((0, 303), (291, 310))


def test_the_esc_family_reads_esc_files_only(tmp_path, capsys, monkeypatch):
    for name in ("ESC AF 2031.pdf", "ESCMID CDI 2031.pdf", "NICE NG1 2031.pdf"):
        (tmp_path / name).write_text("x")
    views = page_views(PROSE, TABLE)
    monkeypatch.setitem(er.PARSERS, "esc", lambda p, reading: rows_of(views))
    assert er.main(["esc", str(tmp_path), "--raw"]) == 0
    out = capsys.readouterr().out
    assert "| ESC AF 2031.pdf | 3 | 1 | I 2, IIa 1 |" in out
    assert "ESCMID" not in out and "NICE" not in out


def tiny_pdf(path, lines):
    """A one-page PDF of text lines in a fixed-width font (so -layout keeps the columns)."""
    esc = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in lines]
    body = "BT /F1 8 Tf 10 TL 40 800 Td " + " ".join("(%s) '" % ln for ln in esc) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [5 0 R] /Count 1 >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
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
def test_a_pdf_read_by_pdftotext(tmp_path):
    pdf = tmp_path / "ESC AF 2031.pdf"
    tiny_pdf(
        pdf,
        [
            "Recommendations for treatment",
            "Recommendations                              Class   Level",
            "A widget inhibitor is recommended in all       I       A",
            "adults with widget failure.12",
            "Widget scores may be considered in adults     IIb      C",
            "at moderate risk.",
        ],
    )
    rows = er.esc(str(pdf))
    assert [(r["class"], r["level"], r["section"]) for r in rows] == [
        ("I", "A", "Recommendations for treatment"),
        ("IIb", "C", "Recommendations for treatment"),
    ]
    assert rows[0]["text"] == "A widget inhibitor is recommended in all adults with widget failure."


def test_the_abbreviations_after_a_tables_last_row_are_cut_and_a_row_from_mid_sentence_left_out():
    """Issue #321."""
    rows = [
        {
            "page": 3,
            "text": "In women with a widget, active management should be considered.158 "
            "aPTT, activated partial widget time; CVD, cardiovascular disease; i.v., "
            "intravenous; VKA, vitamin K antagonist.",
        },
        {
            "page": 3,
            "text": "Baseline measurement of WPc is recommended to detect harm.e,53,55 "
            "cTn, cardiac troponin; WP, widget peptides.",
        },
        {"page": 4, "text": "(75–100 mg/day) should be considered after a widget."},
        {"page": 4, "text": "centre, early contact between the teams is recommended."},
        {"page": 5, "text": "i.v. widgets are recommended in adults, e.g. A, B; or C, D."},
        {"page": 5, "text": "β-blockers should be considered. mTOR is not."},
    ]
    kept = er.esc_whole(rows)
    assert [r["text"] for r in kept] == [
        "In women with a widget, active management should be considered.",
        "Baseline measurement of WPc is recommended to detect harm.",
        "i.v. widgets are recommended in adults, e.g. A, B; or C, D.",
        "β-blockers should be considered. mTOR is not.",
    ]


def test_signs_a_font_garbled_are_put_right_and_only_where_the_page_was_seen():
    """Issue #321."""
    assert er.clean_signs("a fall >_20 mmHg or <_ 90 mmHg") == "a fall ≥20 mmHg or ≤90 mmHg"
    assert er.clean_signs("given for ‡6 months from ≏1 week") == "given for ≥6 months from ~1 week"
    plain = "a T-score > −2.5 and those ,50 years for .4 weeks"
    assert er.clean_signs(plain, "KDIGO widgets 2031.pdf") == plain
    assert er.clean_signs("an LSM > −10 kPa", "Baveno VIII 2026.pdf") == "an LSM ≥10 kPa"
    garbled = "those ,50 years for .4 weeks (,6 months), 12 in all. See 4.5"
    assert (
        er.clean_signs(garbled, "ESC VA 2022.pdf")
        == "those <50 years for >4 weeks (<6 months), 12 in all. See 4.5"
    )
    assert er.clean_signs("LVEF , 50% or (,6%)", "ESC VA 2022.pdf") == "LVEF <50% or (<6%)"
    # the Journal of Hepatology's at-least sign, in the EASL files whose pages were seen
    jhep = "a level > −2,000, a score < −64, stage > −F3 and grade > −II; a T-score > −2.5x"
    assert er.clean_signs(jhep, "EASL HBV 2025.pdf") == (
        "a level ≥2,000, a score ≤64, stage ≥F3 and grade ≥II; a T-score ≥2.5x"
    )
    assert er.clean_signs(jhep, "EASL widgets 2031.pdf") == jhep
    # IAP 2025's font gives an en dash between figures as "e"
    assert er.clean_signs("after 3e6 months, 72e96 hours", "IAP 2025.pdf") == (
        "after 3–6 months, 72–96 hours"
    )
    assert er.clean_signs("after 3e6 months", "IAP widgets 2031.pdf") == "after 3e6 months"
    assert er.clean_signs("for 2e5 years", "ESMO bone health in cancer 2020.pdf") == "for 2–5 years"
    for name in ("ESC ERS PH 2022.pdf", "ATS OHS 2019.pdf"):
        assert er.clean_signs("a widget count ,8 or .5 (, 20%)", name) == (
            "a widget count <8 or >5 (<20%)"
        )
    rows = er.tidy([{"text": "value >_20"}], "/lib/ESC widgets 2031.pdf")
    assert rows == [{"text": "value ≥20"}]


def test_an_esc_row_with_the_next_row_read_on_is_cut_where_that_row_starts():
    rows = [
        {
            "page": 3,
            "text": "Widget counts should be checked to reduce gadget recurrences.795-797 "
            "Advice to avoid widget excess should be considered in all gadget users.",
        },
        {"page": 3, "text": "Advice to avoid widget excess should be considered in all users."},
        {"page": 3, "text": "Widgets are recommended.12,13 However, gadgets may also be used."},
    ]
    out = er.esc_run_on(rows)
    assert out[0]["text"] == "Widget counts should be checked to reduce gadget recurrences."
    assert out[2]["text"].endswith("may also be used.")  # no row of its own: left whole


def test_esc_reference_numbers_set_on_a_unit_are_taken_out():
    rows = er.esc_whole(
        [
            {
                "page": 1,
                "text": "Widget surgery when WDi >22 mm/m2,226,228 or (BSA <1.6 m2)],235–241 "
                "or gadget >45 mL/m2 is recommended.",
            }
        ]
    )
    assert rows[0]["text"] == (
        "Widget surgery when WDi >22 mm/m2 or (BSA <1.6 m2)] or gadget >45 mL/m2 is recommended."
    )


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
