# SPDX-License-Identifier: MIT
"""Issue #262 (part of #249): NICE numbered recommendations as rows, by rule. evidence_rows.py
does not ship; every text here is generated in NICE's shape, none is a guideline's."""

import importlib.util
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)

TITLE = "Widget deficiency: diagnosis and management (NG999)"


def page(n, total, body, split_total=False):
    """A page as pdftotext gives it without -layout: the body, then NICE's footer."""
    footer = [
        TITLE,
        "© NICE 2031. All rights reserved. Subject to Notice of rights (https://www.nice.org.uk/terms-and-",
        "conditions#notice-of-rights).",
    ]
    footer += ["Page %d of" % n, "", str(total)] if split_total else ["Page %d of %d" % (n, total)]
    return "\n".join(body + [""] + footer) + "\n"


def pages(*bodies, split_total=False):
    return [page(i, len(bodies), b, split_total) for i, b in enumerate(bodies, 1)]


INTRO = [
    "Widget deficiency: diagnosis and management",
    "NICE guideline",
    "Published: 1 January 2031",
    "Overview",
    "This guideline covers widget deficiency in adults. Recommendations 1.1.1 and 1.2.1 are new.",
]

BODY = [
    "1 Recommendations",
    "1.1 Recognising widget deficiency",
    "1.1.1 Offer a widget count to adults with tiredness and pallor. [2019]",
    "1.1.2",
    "",
    "Consider a repeat widget count after 3 months if the first is borderline.",
    "[2019, amended 2031]",
    "For a short explanation of why the committee made these recommendations, see the",
    "rationale section on recognition.",
    "Widget counts in pregnancy",
    "1.1.3 Do not use a widget count alone to diagnose deficiency in pregnancy, because",
    "the normal range differs. [2031]",
]


def test_numbered_recommendations_with_strength_date_and_section():
    rows = er.nice_rows(pages(INTRO, BODY))
    assert [r["number"] for r in rows] == ["1.1.1", "1.1.2", "1.1.3"]
    one, two, three = rows
    assert one == {
        "page": 2,
        "number": "1.1.1",
        "section": "1.1 Recognising widget deficiency",
        "text": "Offer a widget count to adults with tiredness and pallor. [2019]",
        "strength": "offer",
        "dated": "2019",
    }
    # the number alone on its line; the date on a line of its own; the rationale link left out
    assert two["text"] == (
        "Consider a repeat widget count after 3 months if the first is borderline. "
        "[2019, amended 2031]"
    )
    assert (two["strength"], two["dated"]) == ("consider", "2019, amended 2031")
    # the sub-heading before it is not part of 1.1.2
    assert three["strength"] == "do not" and three["text"].startswith("Do not use")
    assert three["text"].endswith("the normal range differs. [2031]")


def test_a_recommendation_over_a_page_break_and_its_date_split_by_the_footer():
    rows = er.nice_rows(
        pages(
            INTRO,
            [
                "1.2 Treating widget deficiency",
                "1.2.1 Offer oral widgets to adults with confirmed deficiency and",
                "review the response after 4 weeks [2019,",
            ],
            [
                "amended 2031]",
                "1.2.2 Consider intravenous widgets if oral widgets are not",
                "tolerated. [2031]",
            ],
            split_total=True,
        )
    )
    first, second = rows
    assert first["page"] == 2 and first["section"] == "1.2 Treating widget deficiency"
    assert first["text"] == (
        "Offer oral widgets to adults with confirmed deficiency and review the response after "
        "4 weeks [2019, amended 2031]"
    )
    assert first["dated"] == "2019, amended 2031"
    assert "Page" not in first["text"] and "NICE" not in first["text"]
    assert second["page"] == 3 and second["number"] == "1.2.2"


def test_references_to_numbers_are_not_recommendations():
    body = [
        "1.3 Follow-up",
        "1.3.1 Offer follow-up as in recommendations",
        "1.1.1 to 1.1.3 for adults whose count stays low. [2031]",
        "1.3.2 Advise people about diet, and see recommendation",
        "1.2.2",
        "for intravenous widgets. [2031]",
        "1.10.2 to 1.10.4",
        "1.3.3 If symptoms persist after treatment, consider referral to a specialist. [2031]",
    ]
    rows = er.nice_rows(pages(INTRO, body, ["Context", "Widgets are common."]))
    assert [r["number"] for r in rows] == ["1.3.1", "1.3.2", "1.3.3"]
    assert rows[0]["text"].startswith("Offer follow-up as in recommendations 1.1.1 to 1.1.3")
    assert "see recommendation 1.2.2 for intravenous widgets" in rows[1]["text"]
    # a leading clause does not hide the verb of the main clause
    assert rows[2]["strength"] == "consider"


def test_the_recommendations_end_at_research_rationale_and_update_information():
    body = BODY + [
        "Recommendations for research",
        "1 Widget thresholds",
        "What is the best widget threshold?",
        "Rationale and impact",
        "Recommendations 1.1.1 to",
        "1.1.3",
        "Why the committee made the recommendations",
        "Update information",
        "1.1.4 Offer something that the 2019 version said. [2019]",
    ]
    assert [r["number"] for r in er.nice_rows(pages(INTRO, body))] == ["1.1.1", "1.1.2", "1.1.3"]


def test_an_older_guideline_numbered_four_deep():
    body = [
        "1.1 Care",
        "1.1.1 Assessment",
        "1.1.1.1 Offer an assessment of widget levels at the first visit. [2009]",
        "1.1.1.2 Consider repeating it when symptoms change.",
        "1.1.2 Treatment",
        "1.1.2.1 Avoid widget supplements in people with widget excess.",
    ]
    rows = er.nice_rows(pages(INTRO, body))
    assert [(r["number"], r["section"], r["strength"]) for r in rows] == [
        ("1.1.1.1", "1.1.1 Assessment", "offer"),
        ("1.1.1.2", "1.1.1 Assessment", "consider"),
        ("1.1.2.1", "1.1.2 Treatment", "do not"),
    ]
    assert rows[1]["dated"] is None


def test_a_summary_before_the_body_gives_one_row_per_number():
    summary = ["Key priorities", "1.1.3 Do not use a widget count alone in pregnancy. [2031]"]
    rows = er.nice_rows(pages(INTRO, summary, BODY))
    assert [r["number"] for r in rows] == ["1.1.1", "1.1.2", "1.1.3"]
    assert rows[2]["page"] == 3 and "normal range" in rows[2]["text"]


def test_no_rows_from_a_document_without_numbered_recommendations():
    assert er.nice_rows(pages(INTRO, ["We recommend widgets (1B).", "Widgets are fine."])) == []


@pytest.mark.parametrize(
    "text, strength",
    [
        ("Offer widgets.", "offer"),
        ("Measure the widget count.", "offer"),
        ("For adults over 65, consider widgets.", "consider"),
        ("When widgets fail, do not repeat them.", "do not"),
        ("Think about widgets in children.", "consider"),
        ("Stop widgets after 6 months. Consider restarting later.", "do not"),
    ],
)
def test_strength_is_the_wording_of_the_main_clause(text, strength):
    assert er.nice_strength(text) == strength


def test_counts_per_file_and_the_files_with_none(tmp_path, capsys, monkeypatch):
    for name in ("NICE NG999 2031.pdf", "NICE CG1 2009.pdf", "ESC AF 2024.pdf"):
        (tmp_path / name).write_text("x")
    fake = {
        "NICE NG999 2031.pdf": pages(INTRO, BODY),
        "NICE CG1 2009.pdf": pages(INTRO, ["No numbers here."]),
    }
    monkeypatch.setitem(
        er.PARSERS, "nice", lambda p, reading: er.nice_rows(fake[os.path.basename(p)])
    )
    out_json = tmp_path / "rows.json"
    # --raw: the rule's reading alone
    assert er.main(["nice", str(tmp_path), "--raw", "--json", str(out_json)]) == 0
    table = capsys.readouterr().out
    assert "| NICE NG999 2031.pdf | 3 | 1 | consider 1, do not 1, offer 1 | 3 |" in table
    assert "| NICE CG1 2009.pdf | 0 |" in table and "ESC" not in table
    assert "3 rows from 2 files; none from 1: NICE CG1 2009.pdf" in table
    assert len(json.loads(out_json.read_text())["NICE NG999 2031.pdf"]) == 3
    # by default: what the library would hold, the rows with their ids
    monkeypatch.setitem(er.PARSERS, "graded", lambda p, reading: [])
    assert er.main(["nice", str(tmp_path), "--json", str(out_json)]) == 0
    table = capsys.readouterr().out
    assert (
        "| NICE NG999 2031.pdf | nice | 3 | 1 | consider 1, do not 1, offer 1 | rule 3 | 0 |"
        in (table)
    )
    assert "| NICE CG1 2009.pdf |  | 0 |" in table and "ESC" not in table
    assert "3 rows from 2 files; none from 1: NICE CG1 2009.pdf" in table
    held = json.loads(out_json.read_text())["NICE NG999 2031.pdf"]
    assert [r["number"] for r in held] == ["1.1.1", "1.1.2", "1.1.3"]
    assert held[0]["id"] == er.file_sha(str(tmp_path / "NICE NG999 2031.pdf")) + ":1.1.1"


def test_a_file_pdftotext_cannot_read_is_reported(tmp_path, capsys):
    bad = tmp_path / "NICE NG1 2020.pdf"
    bad.write_text("not a pdf")
    if shutil.which("pdftotext") is None:

        def run(*a, **k):
            return subprocess.CompletedProcess(a, 1, b"", b"no pdftotext")

        with pytest.raises(OSError):
            er.pdf_pages(str(bad), reading=er.Reading(run))
        return
    er.main(["nice", str(bad), "--raw"])
    assert "| NICE NG1 2020.pdf | error: pdftotext failed" in capsys.readouterr().out
    er.main(["nice", str(bad)])  # every family that would read it failed
    assert "| NICE NG1 2020.pdf | error: graded: pdftotext failed" in capsys.readouterr().out


def tiny_pdf(path, page_lines):
    """A PDF of text lines, one list per page, written by hand (Helvetica, no compression)."""
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        None,
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    kids = []
    for lines in page_lines:
        esc = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in lines]
        body = "BT /F1 10 Tf 14 TL 50 800 Td " + " ".join("(%s) '" % ln for ln in esc) + " ET"
        objs.append("<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body))
        objs.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>" % (len(objs))
        )
        kids.append("%d 0 R" % len(objs))
    objs[1] = "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(kids), len(kids))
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
    footer = ["Widget deficiency (NG999)", "Page 1 of 3"]
    pdf = tmp_path / "NICE NG999 2031.pdf"
    tiny_pdf(
        pdf,
        [
            INTRO + footer,
            BODY[:7] + [TITLE, "Page 2 of 3"],
            BODY[7:] + [TITLE, "Page 3 of 3"],
        ],
    )
    rows = er.nice(str(pdf))
    assert [(r["number"], r["page"], r["strength"]) for r in rows] == [
        ("1.1.1", 2, "offer"),
        ("1.1.2", 2, "consider"),
        ("1.1.3", 3, "do not"),
    ]
    assert rows[1]["dated"] == "2019, amended 2031"


def test_a_page_number_apart_from_its_total_is_page_furniture():
    """Issue #321: "Page 15" on its line and "of 61" on the next, inside a recommendation that
    runs over the page."""
    body = [
        "1 Recommendations",
        "1.2 Treating widget deficiency",
        "1.2.1 Offer oral widgets to adults with confirmed deficiency and",
    ]
    first = page(2, 3, body).replace("Page 2 of 3", "Page 2\nof 3")
    second = page(3, 3, ["review the response after 4 weeks. [2031]"]).replace(
        "Page 3 of 3", "Page 3\n\nof 3"
    )
    rows = er.nice_rows([page(1, 3, INTRO), first, second])
    assert [r["text"] for r in rows] == [
        "Offer oral widgets to adults with confirmed deficiency and review the response after "
        "4 weeks. [2031]"
    ]
