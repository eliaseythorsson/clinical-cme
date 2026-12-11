# SPDX-License-Identifier: MIT
"""Issue #344 (part of #249): the second (model) reading of the graded and BTS families, merged
with the rule's rows. How two readings' grades and wordings are compared, what the merge keeps,
confirms and lists, and the build's path for it. Every text here is generated; none is a
guideline's."""

import json
import os
import subprocess

from test_evidence import ei
from test_evidence_rows_esc import er

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rule(page, text, strength, certainty=None, **kw):
    return dict({"page": page, "text": text, "strength": strength, "certainty": certainty}, **kw)


def model(page, text, strength="", certainty="", grade="", **kw):
    row = {"page": page, "text": text, "strength": strength, "certainty": certainty}
    return json.dumps(dict(row, grade=grade, **kw))


def answer(*lines):
    rows, problems = er.generic_rows("\n".join(lines))
    assert not problems
    return rows


# ---------------------------------------------------------------- one form for two readings


def test_a_strength_reads_the_same_however_either_reading_printed_it():
    same = (
        ("strong", "Strong recommendation", "1", "Grade 1", "strong recommendation; 97% agreement"),
        ("weak", "2", "Weak recommendation"),
        ("a", "A", "Grade A", "(A)", "grade A"),
        ("good practice point", "GPP", "✓", "Good practice point"),
        ("not graded", "Not Graded", "ungraded"),
        ("conditional, by consensus", "Conditional – by consensus"),
        ("", None, "-", "strong consensus", "100% agreement"),
    )
    for first, *others in same:
        assert er.grade_strength(first) == first
        for said in others:
            assert er.grade_strength(said) == first, said
    assert er.grade_strength("strong") != er.grade_strength("conditional")


def test_a_certainty_reads_the_same_however_either_reading_printed_it():
    assert er.grade_certainty("LoE 2") == er.grade_certainty("2") == "2"
    assert er.grade_certainty("Moderate quality of evidence") == "moderate"
    assert er.grade_certainty("low to very low level of evidence") == "low to very low"
    assert er.grade_certainty("LoE 1–2") == er.grade_certainty("LoE 1-2") == "1-2"
    assert er.grade_certainty("II-2") == "ii-2" and er.grade_certainty("very low ⊕") == "very low"
    assert er.grade_certainty(None) == "" and er.grade_certainty("B") == "b"


def test_a_models_row_is_graded_by_its_whole_marker_as_the_rule_reads_it():
    for grade, said in (
        ("1B", ("strong", "b")),
        ("(2D)", ("weak", "d")),
        ("[IV, A]", ("a", "iv")),
        ("LoE 2; weak recommendation; new; 91% agreement", ("weak", "2")),
        ("LoE 3; new; strong consensus", ("", "3")),
        ("Strong recommendation, high level of evidence", ("strong", "high")),
        ("Not Graded", ("not graded", "")),
    ):
        row = {"source": "ai", "grade": grade, "strength": "", "certainty": ""}
        assert er.second_grade(row, "graded") == said, grade
    # no marker of the family: its strength and certainty as printed
    words = {"source": "ai", "grade": "", "strength": "Conditional", "certainty": "Low"}
    assert er.second_grade(words, "graded") == ("conditional", "low")
    # the rule's own row, and BTS, which prints no certainty
    assert er.second_grade(rule(1, "x", "strong", "LoE 2"), "graded") == ("strong", "2")
    for grade in ("Grade D", "D", "(D)"):
        assert er.second_grade({"source": "ai", "grade": grade}, "bts") == ("d", "")
    assert er.second_grade(rule(1, "x", "grade D"), "bts") == ("d", "")
    assert er.second_grade({"source": "ai", "strength": "GPP"}, "bts") == (
        "good practice point",
        "",
    )


def test_a_graded_rows_marker_is_set_apart_from_its_wording():
    assert er.second_body("Count the widgets daily. (1B )", "graded") == (
        "Count the widgets daily.",
        "(1B )",
    )
    assert er.second_body("Oil the axle [II, B]", "graded") == ("Oil the axle", "[II, B]")
    assert er.second_body("Oil the axle (1B) and the gear.", "graded")[1] == ""
    assert er.second_body("Count the widgets. Grade D", "bts") == ("Count the widgets. Grade D", "")


def test_wordings_are_one_but_for_a_figure_a_sign_or_a_word():
    same = er.wording_differs
    assert same("Count the low-ﬁbre widg- ets.", "Count the lowfibre widgets") is None
    # reference numbers and a footnote letter only the rule's row has
    assert (
        same(
            "Oil the gear,12 then the axle.3,5–7 Turn ita once.",
            "Oil the gear, then the axle. Turn it once.",
        )
        is None
    )
    assert same("Count at 5 µg/l.", "Count at 5 μg/l.") is None
    # a dose or a threshold may be wrong
    assert same("Give 5001000 mg of oil.", "Give 500-1000 mg of oil.") == "figures"
    assert same("Give 10 mg of oil.", "Give 1 mg of oil.") == "figures"
    assert same("Count when %30 widgets turn.", "Count when ≤30 widgets turn.") == "figures"
    assert same("Count at 5 lg/l.", "Count at 5 µg/l.") == "figures"
    # a running head inside the sentence, a word lost
    assert same("Count the Journal of Gears widgets.", "Count the widgets.") == "words"
    assert same("the widgets daily.", "Count widgets weekly.") == "words"
    # a graded statement's markers are no part of its wording
    assert same("Oil (1B) the axle. (2C)", "Oil the axle.", "graded") is None


# ---------------------------------------------------------------- the merge

COUNT = "We recommend counting the widgets of every adult with a loose gear each morning."
OIL = "We suggest oiling the axle of a widget before the count rather than after it."
TURN = "We recommend turning each widget twice before it is counted in the workshop."


def test_two_readings_that_agree_are_one_agreed_reading():
    rules = [
        rule(4, COUNT + " (1B)", "strong", "B", number="2.1", grade="1B"),
        rule(4, OIL + " (2C)", "weak", "C", number="2.2", grade="2C"),
    ]
    ai = answer(
        model(9, COUNT, "1", "B", "(1B)", context="Adults"),  # read in the body, not the summary
        model(9, OIL, "2", "C", "(2C)"),
    )
    rows, report = er.second_merge(rules, ai, "graded")
    assert [(r["source"], r["confirmed"], r["text"]) for r in rows] == [
        ("rule+ai", 0, COUNT + " (1B)"),  # agreed, not confirmed (issue #370)
        ("rule+ai", 0, OIL + " (2C)"),
    ]
    assert rows[0]["context"] == "Adults" and "context" not in rows[1]
    assert rows[0]["number"] == "2.1" and rows[0]["page"] == 4
    assert report["agree"] == 2 and report["disagree"] == [] and report["family"] == "graded"
    assert (report["rule_only"], report["ai_only"], report["ai_wording"]) == (0, 0, 0)


def test_a_different_grade_or_wording_is_listed_and_the_rules_row_stays_unconfirmed():
    rules = [
        rule(4, COUNT + " (1B)", "strong", "B"),
        rule(5, OIL + " (2C)", "weak", "C"),
        rule(6, TURN.replace("twice", "2-3 times").replace("2-3", "23") + " (1A)", "strong", "A"),
        rule(
            7,
            "Grease the Journal of Gears 2031 spindle of each widget monthly. (1A)",
            "strong",
            "A",
        ),
    ]
    ai = answer(
        model(4, COUNT, "2", "B", "(2B)"),
        model(5, OIL, "2", "D", "(2D)"),
        model(6, TURN.replace("twice", "2-3 times"), "1", "A", "(1A)"),
        model(7, "Grease the spindle of each widget monthly.", "1", "A", "(1A)"),
    )
    rows, report = er.second_merge(rules, ai, "graded")
    assert [(r["source"], r["confirmed"]) for r in rows] == [("rule", 0)] * 4
    assert [r["text"] for r in rows] == [r["text"] for r in rules]
    assert [(d["page"], d["kinds"]) for d in report["disagree"]] == [
        (4, ["strength"]),
        (5, ["certainty"]),
        (6, ["figures"]),
        (7, ["figures"]),
    ]
    assert report["disagree"][0]["rule"] == ["strong", "b"]
    assert report["disagree"][0]["ai"] == ["weak", "b"]
    assert report["agree"] == 0 and report["ai_only"] == 0


def test_a_row_the_rule_cut_takes_the_models_wording_with_the_rules_marker():
    stem = "In a workshop with a loose gear [IV, B]"
    whole = (
        "In a workshop with a loose gear: The widgets should be counted. The axle should be "
        "oiled before the count."
    )
    tail = "each morning before the workshop opens to the gear makers."
    rules = [
        rule(4, stem, "B", "IV", grade="IV, B"),
        rule(5, tail + " [II, A]", "A", "II", grade="II, A"),  # its start cut off
    ]
    ai = answer(
        model(4, whole, "B", "IV", "[IV, B]"),
        model(5, "The widgets should be turned " + tail, "A", "II", "[II, A]"),
    )
    rows, report = er.second_merge(rules, ai, "graded")
    assert [(r["source"], r["confirmed"]) for r in rows] == [("rule+ai", 0)] * 2
    assert rows[0]["text"] == whole + " [IV, B]"
    assert rows[1]["text"] == "The widgets should be turned " + tail + " [II, A]"
    assert report["ai_wording"] == 2 and report["disagree"] == []
    # with another grade the two are not one recommendation
    other = answer(model(4, whole, "A", "IV", "[IV, A]"))
    rows, report = er.second_merge(rules[:1], other, "graded")
    assert [r["source"] for r in rows] == ["rule", "ai"] and report["agree"] == 0


def test_a_statement_of_several_grades_agrees_when_each_is_read_alike():
    text = "We recommend that a loose gear be oiled (1B) with a light oil until it turns. (1D)"
    rules = [rule(4, text, "strong", "B", grade="1B")]
    ai = answer(model(4, text, "", "", "(1B); (1D)"))
    rows, report = er.second_merge(rules, ai, "graded")
    assert rows[0]["source"] == "rule+ai" and report["disagree"] == []
    # the grades left out of the model's text and given in `grade` alone
    bare = text.replace(" (1B)", "").replace(" (1D)", "")
    rows, report = er.second_merge(rules, answer(model(4, bare, "", "", "(1B); (1D)")), "graded")
    assert rows[0]["source"] == "rule+ai"
    other = text.replace("(1D)", "(2D)")
    rows, report = er.second_merge(rules, answer(model(4, other, "", "", "(1B); (2D)")), "graded")
    assert rows[0]["source"] == "rule" and report["disagree"][0]["kinds"] == [
        "strength",
        "certainty",
    ]


def test_a_row_only_one_reading_has():
    rules = [
        rule(4, COUNT + " (1B)", "strong", "B"),
        rule(4, "Gears 2031 before it is counted in the workshop. (1A)", "strong", "A"),
        rule(8, OIL + " (2C)", "weak", "C"),  # a page the model did not read
    ]
    lines = (
        model(4, COUNT, "1", "B", "(1B)"),
        model(4, TURN, "1", "A", "(1A)", number="2.3", unsure=True),
        model(5, TURN, "1", "A", "(1A)"),  # said again
    )
    rows, report = er.second_merge(rules, answer(*lines), "graded")
    assert [(r["page"], r["source"]) for r in rows] == [
        (4, "rule+ai"),
        (4, "rule"),
        (4, "ai"),
        (8, "rule"),
    ]
    only = rows[2]
    assert only["text"] == TURN and only["strength"] == "strong" and only["level"] == "A"
    assert only["confirmed"] == 0 and only["number"] == "2.3" and "unsure" not in only
    assert (report["rule_only"], report["rule_only_out"]) == (2, 0)
    assert (report["ai_only"], report["ai_repeats"], report["ai_unsure"]) == (1, 1, 1)
    # never dropped unseen: on a page the model read, with nothing like it, kept and disputed
    rows, report = er.second_merge(rules, answer(*lines), "graded", rule_only=False)
    assert [(r["page"], r["source"]) for r in rows] == [
        (4, "rule+ai"),
        (4, "rule"),
        (4, "ai"),
        (8, "rule"),
    ]
    assert rows[1]["disputed"] == [er.SECOND_ALONE] and "second_text" not in rows[1]
    assert "disputed" not in rows[3] and report["rule_only_out"] == 0
    assert [(d["page"], d["kinds"]) for d in report["disagree"]] == [(4, [er.SECOND_ALONE])]


def test_a_statement_the_model_missed_on_a_page_it_read_is_kept():
    # the model read page 4 but gave only the first statement; the second differs from it
    # by a "not", a dose, a population or a threshold: each is kept, disputed
    for missed in (
        COUNT.replace("We recommend", "We recommend not"),
        COUNT.replace("every adult", "every child"),
        COUNT + " Count 5 mg of them.",
        COUNT.replace("each morning", "when more than 30 turn"),
    ):
        rules = [rule(4, COUNT + " (1B)", "strong", "B"), rule(4, missed + " (1B)", "strong", "B")]
        rows, report = er.second_merge(
            rules, answer(model(4, COUNT, "1", "B", "(1B)")), "graded", rule_only=False
        )
        assert [r["source"] for r in rows] == ["rule+ai", "rule"], missed
        assert rows[1]["text"] == missed + " (1B)" and rows[1]["disputed"]
        assert report["rule_only_out"] == 0


def test_a_rule_row_that_is_the_models_rows_cut_up_is_left_out():
    stem = "In a workshop with a loose gear and a worn spindle the following should be done:"
    one = "the widgets should be counted each morning before the gear makers arrive"
    two = "the axle should be oiled weekly with a light oil from the store"
    rules = [
        rule(4, "%s %s (1B)" % (stem, one), "strong", "B"),
        rule(4, "%s %s (1B)" % (stem, two), "strong", "B"),
        rule(4, "be done: the widgets should be counted (1B)", "strong", "B"),  # overlapping
        rule(4, two + " (1B)", "strong", "B"),  # an item as a row of its own
    ]
    ai = answer(
        model(4, "%s %s" % (stem, one), "1", "B", "(1B)"),
        model(4, "%s %s" % (stem, two), "1", "B", "(1B)"),
    )
    rows, report = er.second_merge(rules, ai, "graded", rule_only=False)
    assert report["rule_only_out"] == 2 and report["disagree"] == []
    assert [r["source"] for r in rows] == ["rule+ai", "rule+ai"]
    # kept with rule_only (nothing left out)
    rows, report = er.second_merge(rules, ai, "graded")
    assert report["rule_only_out"] == 0 and len(rows) == 4


def test_a_second_copy_worded_otherwise_is_kept_disputed_with_the_confirmed_wording():
    body = COUNT.replace("each morning", "every morning")
    rules = [rule(3, COUNT + " (1B)", "strong", "B"), rule(20, body + " (1B)", "strong", "B")]
    ai = answer(model(3, COUNT, "1", "B", "(1B)"))
    rows, report = er.second_merge(rules, ai, "graded", rule_only=False)
    assert [(r["page"], r["source"]) for r in rows] == [(3, "rule+ai"), (20, "rule")]
    assert rows[1]["disputed"] == ["words"] and rows[1]["second_text"] == COUNT + " (1B)"
    # the same wording twice: the copy is left out, the confirmed one stands
    rules[1] = rule(20, COUNT + " (1B)", "strong", "B")
    rows, report = er.second_merge(rules, ai, "graded", rule_only=False)
    assert [(r["page"], r["source"]) for r in rows] == [(3, "rule+ai")]
    assert report["rule_only_out"] == 1


def test_two_statements_that_differ_in_one_figure_or_word_never_confirm_each_other():
    for first, second in (
        (
            "Give 2.5 mg of oil to each widget before the count.",
            "Give 25 mg of oil to each widget before the count.",
        ),
        (
            "Count when the widget's T-gear is -2.5 or less, each morning.",
            "Count when the widget's T-gear is 2.5 or less, each morning.",
        ),
        (
            "Count the HER2+ widgets of every adult each morning.",
            "Count the HER2 widgets of every adult each morning.",
        ),
        (
            "Give 2 doses of oil to the widget each morning.",
            "Give doses of oil to the widget each morning.",
        ),
        (
            "Count the widgets of each adult 12 with a loose gear.",
            "Count the widgets of each adult with a loose gear.",
        ),
        (
            "Oil the widgets of adults with a loose gear each morning.",
            "Oil the widgets of children with a loose gear each morning.",
        ),
    ):
        # the rule read the first, the model the second (or the other way round): never one
        for mine, its in ((first, second), (second, first)):
            rows, report = er.second_merge(
                [rule(4, mine + " (1B)", "strong", "B")],
                answer(model(9, its, "1", "B", "(1B)")),
                "graded",
                rule_only=False,
            )
            assert rows[0]["source"] == "rule" and rows[0]["disputed"], (mine, its)
            assert rows[0]["second_text"] == its and report["agree"] == 0
    # reference numbers and footnote letters set where they stand still pass
    same = er.wording_differs
    assert same("Oil the gear [12] then the axle.", "Oil the gear then the axle.") is None
    assert same("Give 2·5 mg, or 2,5 mg.", "Give 2.5 mg, or 2.5 mg.") is None
    assert same("Count at −2.5.", "Count at -2.5.") is None
    assert same("Count 1,000 widgets.", "Count 1000 widgets.") == "figures"


def test_bts_rows_agree_by_their_grade_alone():
    rules = [
        rule(1, "Count the widgets of every adult with a loose gear.", "grade D"),
        rule(1, "Oil the axle of a widget ii2 before the count each morning.", "grade C"),
        rule(2, "Turn each widget twice before it is counted.", "good practice point"),
        rule(2, "Grease the spindle of each widget monthly.", "conditional, by consensus"),
    ]
    ai = answer(
        model(1, "Count the widgets of every adult with a loose gear.", "D", "", "Grade D"),
        model(1, "Oil the axle of a widget before the count each morning.", "C", "", "Grade C"),
        model(2, "Turn each widget twice before it is counted.", "good practice point", "", "✓"),
        model(
            2, "Grease the spindle of each widget monthly.", "", "", "Conditional – by consensus"
        ),
    )
    rows, report = er.second_merge(rules, ai, "bts")
    assert [r["source"] for r in rows] == ["rule+ai", "rule", "rule+ai", "rule+ai"]
    assert [(d["page"], d["kinds"]) for d in report["disagree"]] == [(1, ["figures"])]
    assert rows[0]["strength"] == "grade D"  # the rule's own words are kept


# ---------------------------------------------------------------- the answer's file and the build


def test_an_answer_is_merged_for_these_families_and_held_for_the_others(tmp_path):
    path = tmp_path / "WGS widgets 2031.ai.jsonl"
    path.write_text(model(4, COUNT, "1", "B", "(1B)") + "\n", encoding="utf-8")
    rules = [rule(4, COUNT + " (1B)", "strong", "B")]
    rows, report = er.with_ai([dict(r) for r in rules], str(path), "graded")
    assert "held" not in report and report["agree"] == 1 and report["problems"] == 0
    assert rows[0]["source"] == "rule+ai"
    rows, report = er.with_ai([rule(4, COUNT, "strong")], str(path), "bts")
    assert "held" not in report and rows[0]["source"] == "rule+ai"
    for family in ("nice", "esc", None):
        rows, report = er.with_ai([dict(r) for r in rules], str(path), family)
        assert report["held"] is True and rows == rules
    # an answer with no row leaves the rule's rows as they were
    path.write_text('{"none": "no statements"}\n', encoding="utf-8")
    rows, report = er.with_ai([dict(r) for r in rules], str(path), "graded")
    assert rows == rules and report["held"] is True


def test_the_pages_given_include_those_with_the_families_markers():
    prose = "Widgets have been turned since the first lathe."
    esmo = prose + "\nCount the widgets [IV, A].\nOil the axle [II, B]."
    bts = prose + "\n▸ Count the widgets. Grade D\n▸ Oil the axle. Grade C"
    assert er.generic_pass_pages([prose, esmo, bts]) == [2, 3]
    cut = er.generic_pass_text([esmo + "\n" + "\n".join(["Prose."] * 9)], pages=[1], window=0)
    assert "[IV, A]" in cut and er.GENERIC_CUT in cut


def test_the_merge_command_reads_a_second_reading(tmp_path, monkeypatch, capsys):
    path = tmp_path / "a.jsonl"
    path.write_text(
        model(4, COUNT, "1", "B", "(1B)") + "\n" + model(4, OIL, "2", "D", "(2D)") + "\nnot json\n",
        encoding="utf-8",
    )
    seen = []
    rows = [rule(4, COUNT + " (1B)", "strong", "B"), rule(4, OIL + " (2C)", "weak", "C")]
    monkeypatch.setitem(er.PARSERS, "graded", lambda p, reading: seen.append("graded") or rows)
    monkeypatch.setitem(er.PARSERS, "bts", lambda p, reading: seen.append("bts") or [])
    monkeypatch.setattr(er, "tidy", lambda found, p, reading=None: found)
    out = tmp_path / "out.json"
    assert er.main(["merge", "WGS widgets 2031.pdf", str(path), "--json", str(out)]) == 0
    said = capsys.readouterr().out
    assert "WGS widgets 2031.pdf (graded): 2 rule rows, 2 read by the model; 1 agree" in said
    assert "disputed p. 4 (certainty): rule weak / c, model weak / d" in said
    assert "problem: line 3" in said and seen == ["graded"]
    assert json.loads(out.read_text(encoding="utf-8"))["report"]["agree"] == 1
    assert er.main(["merge", "BTS widgets 2031.pdf", str(path)]) == 0 and seen[-1] == "bts"
    assert er.second_family("BTS widgets 2031.pdf") == "bts"
    assert er.second_family("NICE NG1 2031.pdf") is None is er.second_family("ESC W 2031.pdf")
    assert er.main(["merge", "NICE NG1 2031.pdf", str(path)]) == 1 and seen[-1] == "bts"


def fake_run(cmd, **kw):
    return subprocess.CompletedProcess(cmd, 0, b"Widget passage one.\n\nWidget passage two.\n", b"")


def test_the_build_merges_the_answer_and_says_what_it_found(tmp_path):
    folder = tmp_path / "lib"
    (folder / "_rows").mkdir(parents=True)
    (folder / "WGS widgets 2031.pdf").write_bytes(b"%PDF w")
    (folder / "_rows" / "WGS widgets 2031.ai.jsonl").write_text(
        "\n".join(
            (
                model(1, COUNT, "1", "B", "(1B)", context="Adults"),
                model(1, OIL, "2", "D", "(2D)"),
                model(1, TURN, "1", "A", "(1A)"),
            )
        ),
        encoding="utf-8",
    )
    module = ei.rows_module()
    real, pdf_pages = dict(module.PARSERS), module.pdf_pages
    try:
        module.pdf_pages = lambda path, **kw: ["Widgets."]
        module.PARSERS["nice"] = module.PARSERS["esc"] = module.PARSERS["bts"] = (
            lambda path, reading: []
        )
        module.PARSERS["graded"] = lambda path, reading: [
            rule(1, COUNT + " (1B)", "strong", "B"),
            rule(1, OIL + " (2C)", "weak", "C"),
            rule(1, "Gears 2031 before it is counted. (1A)", "strong", "A"),
        ]
        header, lines = ei.build_library(str(folder), "2026-12-11", fake_run, rows=module)
    finally:
        module.PARSERS.clear()
        module.PARSERS.update(real)
        module.pdf_pages = pdf_pages
    doc = header["documents"][0]
    assert doc["rows_family"] == "graded" and doc["rows"] == 4
    said = doc["rows_ai"]
    assert (said["ai"], said["agree"], said["rule_only"], said["ai_only"]) == (3, 1, 1, 1)
    assert "rule_only_out" not in said and "held" not in said
    assert said["disagree"] == [
        {"page": 1, "kinds": ["certainty"], "rule": ["weak", "c"], "ai": ["weak", "d"]},
        {"page": 1, "kinds": [er.SECOND_ALONE], "rule": ["strong", "a"], "ai": ["", ""]},
    ]
    _, recs = ei.split_lines(lines)
    assert [(r[3]["source"], r[3]["confirmed"], r[3]["family"]) for r in recs] == [
        ("rule+ai", 0, "graded"),
        ("rule", 0, "graded"),
        ("rule", 0, "graded"),
        ("ai", 0, "graded"),
    ]
    # the disputed rows carry their kinds and the model's wording into the index and database
    assert recs[1][3]["disputed"] == ["certainty"] and recs[1][3]["second_text"] == OIL
    assert recs[2][3]["disputed"] == [er.SECOND_ALONE] and "second_text" not in recs[2][3]
    assert "disputed" not in recs[0][3] and "second_text" not in recs[0][3]
    record = dict(zip(ei.lf.db_columns(), ei.lf.row_to_columns(recs[1])))
    assert record["disputed"] == "certainty" and record["second_text"] == OIL
    assert recs[0][3].get("context") in ("Adults", None)  # written with the abbreviation pass


def test_the_brief_for_these_families_names_what_the_build_does():
    with open(os.path.join(ROOT, "docs", "graded-ai-pass.md"), encoding="utf-8") as f:
        brief = f.read()
    for word in (
        "guideline-ai-pass.md",
        "evidence_rows.py read",
        "--generic",
        "evidence_rows.py merge",
    ):
        assert word in brief, word
    for word in er.SECOND_KINDS + ("rule+ai", "rule_only_out", "ai_wording", er.AI_FOLDER):
        assert word in brief, word
