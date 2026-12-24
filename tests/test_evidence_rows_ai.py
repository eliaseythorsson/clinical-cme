# SPDX-License-Identifier: MIT
"""Issue #268 (part of #249): the AI pass for ESC guidelines. What the model reads, its answer
read as rows, the merge with the rule's rows (a sub-heading read into a row cut, issue #348), the
model's rows file and its PDF, and the merged rows in the library's index and database. Every
text here is generated in ESC's layout; none is a guideline's."""

import json
import os
import sqlite3
import subprocess

from test_evidence import ei
from test_evidence_rows_esc import PROSE, TABLE, er, page_views, rows_of

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ai_line(page, text, cls, level, **kw):
    return json.dumps(dict({"page": page, "text": text, "class": cls, "level": level}, **kw))


RULE = rows_of(page_views(PROSE, TABLE))  # three rows on page 1: I A, I B1, IIa C


# ---------------------------------------------------------------- what the model reads


def test_the_pass_reads_the_table_pages_whole_and_by_half():
    plain, whole, left, right = page_views(PROSE, TABLE)
    prose = "\n".join(PROSE)
    pages = [prose, whole, prose + "\n" + "%60s%6s%10s" % ("", "IIb", "B")]
    # page 3 has no header row, only a cell: a table continued over the page break
    assert er.esc_pass_pages(pages) == [2, 3]
    text = er.esc_pass_text(
        [prose, whole + "\n© ESC 2031\n    ..\nA  ..  widget    " + " " * 30 + "I    A"],
        ["", left],
        ["", right],
        pages=[2, 9],
    )
    assert "A    widget    I    A" in text.splitlines()  # no rule, gaps of four
    assert text.startswith("=== page 2 · whole page ===\n")
    assert "=== page 2 · left half ===" in text and "=== page 2 · right half ===" in text
    assert "ESC 2031" not in text and "page 9" not in text and "page 1 " not in text


def test_the_pass_reads_a_table_continued_on_a_page_without_its_header_or_an_end_cell():
    """Issue #307: a table carried over onto the next page, its cells beside the other column's
    text (so no cell ends a line), or its class and level on lines of their own a few lines
    apart, or set wider apart than a cell on one line. Such a page is read when it follows a table
    page, or a page read so; a page with a lone "I" and "A" that follows none is not."""
    plain, whole, left, right = page_views(PROSE, TABLE)
    prose = "\n".join(PROSE)
    other = "Widget failure is common in adults with a low widget count, and"
    beside = "%-48s%s%10s%s" % (
        "a low count, to lower the risk of failure.",
        "I",
        "B",
        " " * 8 + other,
    )
    apart = "\n".join(
        [
            "%-50s%s" % ("Widgets may be considered in patients", "IIb"),
            "%-50s%s" % ("with a low count to reduce failure.", ""),
            "%-56s%s%s" % ("", "C", "      " + other),
        ]
    )
    wide = "%-44s%s%20s" % ("A widget inhibitor should be considered.", "IIa", "B")
    figure = "\n".join(["%-20s%s" % ("", "A"), "%-20s%s" % ("Figure 4  class  I", "")])
    pages = [prose, whole, beside, apart, wide, prose, prose + "\n" + figure, prose]
    assert er.esc_pass_pages(pages) == [2, 3, 4, 5]
    # a page that only follows a page read for its own cells, not a table page: not read
    assert er.esc_pass_pages([prose, prose, beside]) == []


def test_the_read_command_prints_the_pages_and_their_size(tmp_path, capsys, monkeypatch):
    plain, whole, left, right = page_views(PROSE, TABLE)
    monkeypatch.setattr(
        er,
        "esc_views",
        lambda p, reading=None: ([plain] * 2, ["x", whole], ["", left], ["", right]),
    )
    assert er.main(["read", str(tmp_path / "ESC AF 2031.pdf"), "--no-halves"]) == 0
    got = capsys.readouterr()
    assert got.out.startswith("=== page 2 · whole page ===") and "half" not in got.out
    assert got.err.startswith("1 of 2 pages,") and "tokens" in got.err
    assert er.main(["read", "x.pdf", "--pages", "1-2"]) == 0
    assert "=== page 1 · whole page ===" in capsys.readouterr().out


# ---------------------------------------------------------------- the model's answer


def test_the_answer_is_read_as_rows_and_what_is_not_a_row_is_named():
    answer = "\n".join(
        [
            "```json",
            ai_line(4, "  A widget  count is recommended.", "I", "B2", section="Table 2"),
            ai_line(4, "Widgets may be considered.", "IIb", "C", unsure=True),
            ai_line(5, "A widget is recommended.", "IIc", "A"),
            ai_line(5, "A widget is recommended.", "I", "D"),
            ai_line(0, "A widget is recommended.", "I", "A"),
            json.dumps({"page": 6, "class": "I", "level": "A"}),
            "not json",
            "```",
        ]
    )
    rows, problems = er.ai_rows(answer)
    assert rows[0] == {
        "page": 4,
        "section": "Table 2",
        "text": "A widget count is recommended.",
        "class": "I",
        "level": "B2",
        "strength": "I",
        "unsure": False,
    }
    assert rows[1]["unsure"] is True and len(rows) == 2
    assert problems == [
        "line 4: class 'IIc'",
        "line 5: level 'D'",
        "line 6: page 0",
        "line 7: no text",
        "line 8: not a JSON object",
    ]
    # one JSON list does as well
    listed, none = er.ai_rows(json.dumps([{"page": 1, "text": "x y", "class": "I", "level": "A"}]))
    assert len(listed) == 1 and none == []
    assert er.ai_rows("[not json")[1][0].startswith("not JSON")


# ---------------------------------------------------------------- the merge


def test_agreeing_rows_keep_the_rules_wording_and_are_agreed_readings():
    first, second, third = RULE
    ai, _ = er.ai_rows(
        "\n".join(
            [
                # the model's wording is not the page's to the character (reading order)
                ai_line(
                    1,
                    "Strict widget control (widget count above 4 per day) is recommended "
                    "in patients with a low count or stage B widget failure, to reduce "
                    "failure risk.",
                    "I",
                    "A",
                ),
                ai_line(1, second["text"], "I", "B1"),
                ai_line(1, third["text"], "IIa", "C"),
            ]
        )
    )
    rows, report = er.merge(RULE, ai)
    assert [r["source"] for r in rows] == ["rule+ai"] * 3
    assert [r["confirmed"] for r in rows] == [0, 0, 0]  # agreed, not confirmed (issue #370)
    assert rows[0]["text"] == first["text"]  # the rule's wording, not the model's
    assert report == {
        "rule": 3,
        "ai": 3,
        "agree": 3,
        "disagree": [],
        "rule_only": 0,
        "ai_only": 0,
        "ai_unsure": 0,
        "ai_wording": 0,
    }


def test_a_disagreement_is_listed_and_the_rule_row_kept_unconfirmed():
    _, second, third = RULE
    ai, _ = er.ai_rows(
        "\n".join([ai_line(1, second["text"], "IIa", "B1"), ai_line(2, third["text"], "IIa", "C")])
    )
    rows, report = er.merge(RULE, ai)
    assert [(r["source"], r["confirmed"]) for r in rows] == [
        ("rule", 0),
        ("rule", 0),
        ("rule+ai", 0),  # a page apart is still the same recommendation
    ]
    assert rows[1]["class"] == "I"  # not guessed
    assert report["disagree"] == [
        {"page": 1, "text": second["text"], "rule": ["I", "B1"], "ai": ["IIa", "B1"]}
    ]
    assert report["rule_only"] == 1
    out = er.merge_report("ESC AF 2031.pdf", report, ["line 9: class 'X'"])
    assert "1 agree (rule+ai), 1 disagree, 1 rule only, 0 model only" in out
    assert "disagree p. 1: rule I B1, model IIa B1: A widget inhibitor" in out
    assert out.endswith("problem: line 9: class 'X'")


def test_rows_only_the_model_read_are_kept_unconfirmed_in_page_order():
    plain = page_views(PROSE, TABLE)[0]
    extra = "Two widget counts may be considered in patients at moderate risk."
    ai, _ = er.ai_rows(
        "\n".join(
            [
                ai_line(
                    1,
                    "Widget scores should be considered in patients at moderate risk.",
                    "IIa",
                    "C",
                ),
                # the next page's split recommendation, which the rule cannot take
                ai_line(2, extra, "IIb", "B", section="Recommendation Table 1", unsure=True),
                # far from every rule row's words: not paired with any
                ai_line(1, "A widget is not recommended in children.", "III", "C"),
                # the same words three pages away: another recommendation
                ai_line(4, RULE[0]["text"], "I", "A"),
            ]
        )
    )
    rows, report = er.merge(
        RULE, ai, [plain, "Two widget counts may be considered in patients at moderate risk.\n"]
    )
    assert [(r["page"], r["source"]) for r in rows] == [
        (1, "rule"),
        (1, "rule"),
        (1, "rule+ai"),
        (1, "ai"),
        (2, "ai"),
        (4, "ai"),
    ]
    assert rows[4] == {
        "page": 2,
        "section": "Recommendation Table 1",
        "text": extra,
        "class": "IIb",
        "level": "B",
        "strength": "IIb",
        "source": "ai",
        "confirmed": 0,
    }
    assert (report["ai_only"], report["ai_unsure"], report["ai_whole"]) == (3, 1, 1)


def test_a_models_row_stands_on_its_page_with_the_cell_and_references_among_its_words():
    page = (
        "Widgets are not recommended in patients with wid-\nget failure that is asympto-\nIII\nC\n"
        "matic.33 Next text.\n"
    )
    text = "Widgets are not recommended in patients with widget failure that is asymptomatic."
    assert er.on_page(text, page)
    assert not er.on_page(text.replace("asymptomatic", "symptomatic"), page)
    assert not er.on_page("Widgets that is asymptomatic.", page)
    assert not er.on_page("", page)


def test_each_row_is_paired_once_the_most_alike_first():
    rule = [{"page": 1, "text": "Widgets are recommended in adults.", "class": "I", "level": "A"}]
    ai, _ = er.ai_rows(
        "\n".join(
            [
                ai_line(1, "Widgets are recommended in all adults.", "I", "A"),
                ai_line(1, "Widgets are recommended in adults.", "I", "C"),
            ]
        )
    )
    rows, report = er.merge(rule, ai)
    assert len(report["disagree"]) == 1 and report["ai_only"] == 1 and report["agree"] == 0


def test_the_merge_command(tmp_path, capsys, monkeypatch):
    views = page_views(PROSE, TABLE)
    monkeypatch.setattr(er, "esc_views", lambda p, reading=None: tuple([v] for v in views))
    answer = tmp_path / "a.ai.jsonl"
    answer.write_text(ai_line(1, RULE[2]["text"], "IIa", "C") + "\nnope\n", encoding="utf-8")
    out = tmp_path / "merged.json"
    assert er.main(["merge", "ESC AF 2031.pdf", str(answer), "--json", str(out)]) == 0
    said = capsys.readouterr().out
    assert said.startswith("ESC AF 2031.pdf: 3 rule rows, 1 read by the model; 1 agree")
    assert "problem: line 2: not a JSON object" in said
    kept = json.loads(out.read_text(encoding="utf-8"))
    assert kept["report"]["problems"] == 1 and len(kept["rows"]) == 3
    assert er.main(["merge", "ESC AF 2031.pdf", str(answer), "--pages", "2"]) == 0
    assert "0 rule rows, 1 read by the model; 0 agree" in capsys.readouterr().out


# ---------------------------------------------------------------- in the library's index


def test_the_models_rows_are_kept_beside_the_documents():
    assert er.ai_file("/lib", "ESC AF 2031.pdf") == os.path.join(
        "/lib", "_rows", "ESC AF 2031.ai.jsonl"
    )
    assert er.ai_file("/lib", "cardio/ESC HF 2031.pdf") == os.path.join(
        "/lib", "_rows", "cardio", "ESC HF 2031.ai.jsonl"
    )
    assert er.with_ai(RULE, "/nowhere/x.ai.jsonl") == (RULE, None)


def fake_run(cmd, **kw):
    return subprocess.CompletedProcess(cmd, 0, b"Widget passage one.\n\nWidget passage two.\n", b"")


def test_the_library_build_merges_them_and_the_summary_counts_them(tmp_path):
    folder = tmp_path / "lib"
    (folder / "_rows").mkdir(parents=True)
    (folder / "ESC AF 2031.pdf").write_bytes(b"%PDF af")
    (folder / "ESC PH 2031.pdf").write_bytes(b"%PDF ph")
    module = ei.rows_module()
    real = module.PARSERS["esc"]
    try:
        module.PARSERS["esc"] = lambda path, reading: (
            [dict(r) for r in RULE] if "AF" in path else []
        )
        before = ei.library_fingerprint(str(folder))
        (folder / "_rows" / "ESC AF 2031.ai.jsonl").write_text(
            "\n".join(
                [
                    ai_line(1, RULE[0]["text"], "I", "A"),
                    ai_line(1, RULE[1]["text"], "IIa", "B1"),
                    ai_line(3, "A widget is not recommended in children.", "III", "C"),
                ]
            ),
            encoding="utf-8",
        )
        # the rule reads nothing of this one: the model's rows alone
        (folder / "_rows" / "ESC PH 2031.ai.jsonl").write_text(
            ai_line(2, "Widget pressure should be measured.", "I", "C"), encoding="utf-8"
        )
        assert ei.library_fingerprint(str(folder)) != before
        header, lines = ei.build_library(str(folder), "2026-12-08", fake_run, rows=module)
    finally:
        module.PARSERS["esc"] = real
    by = {d["file"]: d for d in header["documents"]}
    assert "_rows" not in " ".join(by)  # the model's rows are not read as documents
    af, ph = by["ESC AF 2031.pdf"], by["ESC PH 2031.pdf"]
    assert (af["rows"], af["rows_family"], ph["rows"], ph["rows_family"]) == (3, "esc", 1, "ai")
    assert af["rows_ai"] == {
        "ai": 3,
        "agree": 1,
        "rule_only": 1,
        "ai_only": 1,
        "problems": 0,
        "disagree": [{"page": 1, "rule": ["I", "B1"], "ai": ["IIa", "B1"]}],
    }
    _, recs = ei.split_lines(lines)
    marks = [(r[3]["source"], r[3]["confirmed"], r[3]["strength"]) for r in recs]
    assert marks == [
        ("rule+ai", 0, "I"),  # an agreed reading, not confirmed (issue #370)
        ("rule", 0, "I"),  # the two disagree: kept for the owner to settle
        ("ai", 0, "III"),  # the rule row the model did not read is left out (issue #321)
        ("ai", 0, "I"),
    ]
    said = ei.summary(header, lines, "x", b"")
    assert said["rows_by_source"] == {"rule": 1, "ai": 2, "rule+ai": 1}
    assert [d["document"] for d in said["rows_ai"]] == ["ESC AF 2031.pdf", "ESC PH 2031.pdf"]
    assert "text" not in json.dumps(said["rows_ai"])  # no wording in the summary
    db = tmp_path / "library.db"
    ei.write_db(str(db), header, lines)
    with sqlite3.connect(str(db)) as con:
        got = con.execute("select source, confirmed from rows order by rowid").fetchall()
    assert got == [(s, c) for s, c, _ in marks]


def test_the_brief_names_what_the_merge_reads():
    with open(os.path.join(ROOT, "docs", "esc-ai-pass.md"), encoding="utf-8") as f:
        brief = f.read()
    for field in er.AI_FIELDS:
        assert '"%s"' % field in brief, field
    for word in ("evidence_rows.py read", "evidence_rows.py merge", er.AI_FOLDER, er.AI_SUFFIX):
        assert word in brief, word


def test_a_library_leaves_out_the_rule_rows_the_model_did_not_read(tmp_path):
    """Issue #321: where a model read a guideline's tables, a row only the rule read was found
    to be a misreading; the merge command still shows them."""
    ai = [dict(page=1, section="", text=RULE[0]["text"], level="A", strength="I")]
    ai[0]["class"] = "I"
    kept, report = er.merge(RULE, ai)
    assert [r["source"] for r in kept] == ["rule+ai", "rule", "rule"]
    left, report = er.merge(RULE, ai, rule_only=False)
    assert [r["source"] for r in left] == ["rule+ai"]
    assert report["rule_only"] == 2  # counted all the same
    path = tmp_path / "x.ai.jsonl"
    path.write_text(ai_line(1, RULE[0]["text"], "I", "A"), encoding="utf-8")
    rows, _ = er.with_ai(RULE, str(path))
    assert [r["source"] for r in rows] == ["rule+ai"]
    # a row only the model read has its garbled signs put right too
    path.write_text(ai_line(2, "A widget is recommended at >_20 mmHg.", "I", "C"), encoding="utf-8")
    rows, _ = er.with_ai([], str(path))
    assert [r["text"] for r in rows] == ["A widget is recommended at ≥20 mmHg."]


def test_a_rule_row_cut_at_its_start_takes_the_models_wording():
    """Issue #321: the rule read the end of a row, the model all of it, with one class and
    level: the model's wording is the row's."""
    whole = "In adults with a managed widget, regular contact between the teams is recommended."
    cut = dict(page=4, section="", strength="I", level="B")
    cut["text"] = "Managed widget, regular contact between the teams is recommended."
    cut["class"] = "I"
    ai = [dict(page=4, section="", text=whole, level="B", strength="I")]
    ai[0]["class"] = "I"
    rows, report = er.merge([cut], ai)
    assert rows[0]["text"] == whole and rows[0]["source"] == "rule+ai"
    assert report["ai_wording"] == 1


def agreeing(page, text, cls="I", level="B"):
    row = dict(page=page, section="", text=text, level=level, strength=cls)
    row["class"] = cls
    return row


def test_a_rule_row_cut_at_its_end_takes_the_models_wording():
    """The rule stopped at a list's first item (or a page's end), the model read the row whole,
    with one class and level: the model's wording, even where their words are not alike enough
    to be paired otherwise. A footnote letter of the rule's ("mmHgc") is passed over."""
    cut = agreeing(
        5,
        "Widget repair is recommended when one of the following is present (≥40 mmHgc):  Widget pain.",
    )
    whole = (
        "Widget repair is recommended when one of the following is present (≥40 mmHg): • Widget "
        "pain. • Widget swelling on exertion. • Widget failure at rest. • A widget count above "
        "twenty in two readings. • A fall of the widget count by half within one year of follow-up."
    )
    assert er._alike(cut["text"], whole) < er.AI_MATCH
    rows, report = er.merge([cut], [agreeing(5, whole)], rule_only=False)
    assert [(r["text"], r["source"]) for r in rows] == [(whole, "rule+ai")]
    assert report["ai_wording"] == 1
    # with another class or level they are not one row
    rows, _ = er.merge([cut], [agreeing(5, whole, "IIa")], rule_only=False)
    assert [r["source"] for r in rows] == ["ai"]


def test_a_table_sub_heading_the_rule_read_into_a_row_is_left_to_the_model():
    """The rule read a table's sub-heading before the row's sentence; the model read the
    sentence alone: the model's wording. A lead that is a sentence or has a recommendation's
    verb is not a sub-heading."""
    headed = agreeing(
        7, "Tests in all patients with suspected widget failure 12-lead widget ECG is recommended."
    )
    alone = agreeing(7, "12-lead widget ECG is recommended.")
    rows, report = er.merge([headed], [alone], rule_only=False)
    assert [(r["text"], r["source"]) for r in rows] == [(alone["text"], "rule+ai")]
    assert report["ai_wording"] == 1
    assert (
        er.ai_wording(
            "Widget disease/widget syndrome Widget ablation should be considered in widget pauses.",
            "Widget ablation should be considered in widget pauses.",
        )
        == "heading"
    )
    for lead in ("Widgets are recommended.", "Widgets should be used in", "Widget disease:"):
        text = lead + " Widget ablation should be considered in widget pauses."
        assert er.ai_wording(text, "Widget ablation should be considered in widget pauses.") is None
    same = "Widget ablation should be considered in widget pauses."
    assert er.ai_wording(same, same) is None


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


# ---------------------------------------------------------------- one grade, other figures


def test_a_reference_number_or_a_footnote_letter_is_no_figure_of_the_recommendation():
    """The rule's wording may hold the page's reference numbers and footnote letters, which the
    model was told to leave out: no difference in figures, however they were set."""
    model = "A widget of ≥2.5 mm is recommended in patients with worn gears and loose axles."
    for marked in (
        "A widget of ≥2.5 mm is recommended in patients with worn gears and loose axles.314,315",
        "A widget of ≥2.5 mm is recommended in patients with worn gears and c 314–318 loose axles.",
        "A widget of ≥2.5 mm is recommended in patients with worn gears and d,429,498,499 loose axles.",
        "A widget of ≥2.5 mm is recommended in patients with worn gearsd [252] and loose axles.",
        "A widget of ≥2.5 mm is recommended in patients with worn gearsc,12,22 and loose axles.",
        "A widget of ≥2.5 mm is recommended in patients with worn gears and loose axles419a",
        "A widget of ≥2.5 mm is recommended in patients with worn gears and loose axles..86",
        "A widget of ≥2.5 mm is recommended in patients with worn gears and loose axles.401,402,402a",
        "A widget of ≥2·5 mm is recommended in patients with worn gears and loose axles.",
    ):
        assert not er.figures_differ(marked, model), marked
    assert not er.figures_differ(
        "Give 10,000 units for 3–5 days.", "Give 10000 units for 3 to 5 days."
    )


def test_a_dose_a_threshold_or_a_sign_that_only_one_reading_has_is_a_difference():
    base = "A widget of 15 mg daily is recommended at a gear count <40% for 3–6 months."
    assert not er.figures_differ(base, base)
    for other in (
        base.replace("15 mg", "20 mg"),
        base.replace("15 mg", "1.5 mg"),
        base.replace("<40", "≤40"),
        base.replace("<40", "40"),
        base.replace("40%", "40"),
        base.replace("3–6", "36"),
        base.replace(" of 15 mg daily", ""),
        base + " A gear of 5 mm may be considered.",
    ):
        assert er.figures_differ(base, other) and er.figures_differ(other, base), other
    # set close after a word as a reference is, but with a unit: a dose, not a reference
    assert er.figures_differ("Give widgets,15 mg daily.", "Give widgets daily.")
    # the model's own figure is never passed over: it was told to leave references out
    assert er.figures_differ("Widgets are recommended.", "Widgets are recommended.12")
    assert er.figures_differ("Assess gears (volume ± rate).", "Assess gears (volume + rate).")


def test_an_esc_row_with_one_class_and_level_but_other_figures_is_disputed(tmp_path):
    """Owner, 2026-12-24: such a row counted as an agreed reading."""
    words = "In patients with loose gears a widget of %s mg daily should be considered for a month."
    rule = [
        dict(agreeing(4, words % "15"), section="Table 2"),
        dict(agreeing(5, "Oiling is recommended in worn gears.12,13 after each use."), section=""),
    ]
    path = tmp_path / "Widget 2031.ai.jsonl"
    path.write_text(
        "\n".join(
            [
                ai_line(4, words % "110", "I", "B"),
                ai_line(5, "Oiling is recommended in worn gears after each use.", "I", "B"),
            ]
        ),
        encoding="utf-8",
    )
    rows, report = er.with_ai([dict(r) for r in rule], str(path), "esc")
    first, second = rows
    assert first["text"] == words % "15"  # the rule's, as it was: never guessed
    assert (first["source"], first["confirmed"]) == ("rule", 0)
    assert first["disputed"] == ["figures"] and first["second_text"] == words % "110"
    assert (first["second_strength"], first["second_level"]) == ("I", "B")
    assert second["source"] == "rule+ai" and "disputed" not in second
    assert report["agree"] == 1
    assert report["disagree"] == [
        {
            "page": 4,
            "kinds": ["figures"],
            "text": words % "15",
            "rule": ["I", "B"],
            "ai": ["I", "B"],
        }
    ]
    assert "disagree p. 4: figures (I B): In patients" in er.merge_report("x", dict(report))


def test_the_figures_are_compared_once_both_wordings_are_put_right(tmp_path):
    """A sign the font garbled, a row read on into this one and a heading read into it are
    cleared first: none of them is a difference between the readings."""
    rule = [
        agreeing(6, "A widget is recommended at ≥20 mmHg in all adults with worn gears."),
        agreeing(
            6,
            "Oiling after each use, by a trained member of the team who keeps a written log, is"
            " recommended in adults with worn gears.12 A gear of 5 mm is recommended in"
            " adults with loose axles.",
        ),
        agreeing(6, "A gear of 5 mm is recommended in adults with loose axles."),
    ]
    path = tmp_path / "Widget 2031.ai.jsonl"
    path.write_text(
        "\n".join(
            [
                ai_line(6, rule[0]["text"].replace("≥", ">_"), "I", "B"),
                ai_line(6, rule[1]["text"].split("12 ")[0], "I", "B"),
                ai_line(6, rule[2]["text"], "I", "B"),
            ]
        ),
        encoding="utf-8",
    )
    rows, report = er.with_ai(rule, str(path), "esc")
    assert [r["source"] for r in rows] == ["rule+ai"] * 3 and report["disagree"] == []


def test_a_figures_dispute_is_settled_as_any_other():
    row = dict(id="x", page=4, text="A widget of 15 mg.", strength="I", level="B", source="rule")
    row.update(confirmed=0, disputed=["figures"], second_text="A widget of 110 mg.")
    row.update(second_strength="I", second_level="B")
    answer = {"id": "x", "kinds": ["figures"], "verdict": "second"}
    rows, _ = er.apply_settled([row], {"x": answer}, "esc")
    assert rows[0]["text"] == "A widget of 110 mg." and rows[0]["confirmed"] == 1
    assert (rows[0]["strength"], rows[0]["level"]) == ("I", "B") and "disputed" not in rows[0]
