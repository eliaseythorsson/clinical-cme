# SPDX-License-Identifier: MIT
"""Issue #424 (part of #420): one recommendation printed once, read as rows that each repeat
its lead-in with one of its parts (an exception, an alternative). The rule reads an exception
labelled as a list's item with the statement before it (`graded_rows`); the merge does not call
the model's wording agreed where it reads on past the rule's marker with an exception
(`second_merge`); and what is left is disputed "parts", with the whole statement as its context
(`mark_parts`, in `read_guideline`). Every text here is generated; none is a guideline's."""

import json

from test_evidence_read_guideline import library, pdftotext
from test_evidence_rows_esc import er
from test_evidence_rows_graded import pages

LEAD = (
    "We recommend standard widget therapy for adults with widget disease who are treated in a "
    "workshop with a loose gear"
)
PART_1 = "1) In adults with a recent widget infection, add a double gear"
PART_2 = "2) In adults with severe widget failure, add a triple gear"
PAGE = [
    LEAD.rsplit(" who ", 1)[0],
    "who " + LEAD.rsplit(" who ", 1)[1] + " (1B), except",
    PART_1 + " (2C), or",
    PART_2 + " (2C).",
    "",
    "We suggest a widget count in every adult before treatment (2D).",
]
WHOLE = "%s (1B), except %s (2C), or %s (2C)" % (LEAD, PART_1, PART_2)


# ---------------------------------------------------------------- the rule


def test_an_exception_labelled_as_a_list_item_extends_the_statement_before_it():
    rows = er.graded_rows(pages(PAGE))
    assert len(rows) == 2
    one = rows[0]
    assert one["grade"] == "1B; 2C; 2C" and (one["strength"], one["certainty"]) == ("strong", "B")
    for words in (LEAD, ", except " + PART_1, ", or " + PART_2):
        assert words in one["text"].replace(" ,", ",")


def test_an_exception_set_apart_by_a_blank_line_with_a_small_lettered_item_is_joined_too():
    body = [
        LEAD + " (1B), except",
        "",
        "1. in adults with a recent widget infection, who add a double gear (2C); or",
        "",
        "2. in adults with severe widget failure, who add a triple gear (2C).",
    ]
    rows = er.graded_rows(pages(body))
    assert len(rows) == 1 and rows[0]["grade"] == "1B; 2C; 2C"
    assert "except 1. in adults with a recent" in rows[0]["text"].replace(" ,", ",")


def test_a_list_after_a_statement_without_such_a_word_still_starts_rows_of_its_own():
    body = [
        LEAD + " (1B):",
        "1) In adults with a recent widget infection, add a double gear (2C).",
        "2) In adults with severe widget failure, add a triple gear (2C).",
    ]
    rows = er.graded_rows(pages(body))
    assert [r["grade"] for r in rows] == ["1B", "2C", "2C"]


def test_the_joining_word_must_stand_straight_before_the_label():
    assert er._graded_joined_item(", except\n1) In adults with widgets") > 0
    assert er._graded_joined_item(" unless\na) The widget count is low") > 0
    assert er._graded_joined_item(", except\n\n1. in adults with widgets") > 0
    assert er._graded_joined_item(", and\n1) In adults with widgets") == 0
    assert er._graded_joined_item(", except in children.\n1) In adults") == 0
    assert er._graded_joined_item(", or\n1) In adults\n2) In children") == 0


# ---------------------------------------------------------------- the merge


def rule(page, text, strength, certainty=None, **kw):
    return dict({"page": page, "text": text, "strength": strength, "certainty": certainty}, **kw)


def answer(*rows):
    found, problems = er.generic_rows("\n".join(json.dumps(r) for r in rows))
    assert not problems
    return found


def test_the_models_wording_past_the_rules_marker_with_an_exception_is_disputed():
    rules = [rule(4, LEAD + " (1B)", "strong", "B", grade="1B")]
    model = LEAD + ", except in adults with severe widget failure"
    ai = answer({"page": 4, "text": model, "strength": "1", "certainty": "B", "grade": "1B"})
    rows, report = er.second_merge(rules, ai, "graded")
    assert len(rows) == 1 and rows[0]["source"] == "rule"
    assert rows[0]["text"] == LEAD + " (1B)" and rows[0]["second_text"] == model
    assert rows[0]["disputed"] == ["words"]
    assert report["ai_past_marker"] == 1 and report["ai_wording"] == 0 and report["agree"] == 0


def test_the_models_wording_of_a_lead_in_and_its_list_is_still_the_rows():
    rules = [rule(4, LEAD + " (1B)", "strong", "B", grade="1B")]
    model = LEAD + ": the widgets should be counted before the gear is oiled"
    ai = answer({"page": 4, "text": model, "strength": "1", "certainty": "B", "grade": "1B"})
    rows, report = er.second_merge(rules, ai, "graded")
    assert rows[0]["source"] == "rule+ai" and rows[0]["text"] == model + " (1B)"
    assert report["ai_wording"] == 1 and report["ai_past_marker"] == 0


# ---------------------------------------------------------------- what is left


def row(page, text, **kw):
    return dict({"page": page, "text": text, "strength": "weak"}, **kw)


def split():
    return [
        row(1, LEAD + ", except " + PART_1, source="ai"),
        row(1, LEAD + ", except " + PART_2, source="rule+ai"),
        row(1, "We suggest a widget count in every adult before treatment (2D)"),
    ]


def test_rows_that_repeat_a_lead_in_the_page_prints_once_are_disputed_parts():
    rows, report = er.mark_parts(split(), pages(PAGE))
    assert [r.get("disputed") for r in rows] == [["parts"], ["parts"], None]
    assert rows[0]["whole"] == rows[1]["whole"] == WHOLE
    assert "whole" not in rows[2]
    assert report == {"groups": 1, "rows": 2, "context": 2, "pages": [1]}


def test_a_dispute_the_row_has_is_kept_beside_parts():
    rows = split()
    rows[1]["disputed"] = ["words"]
    rows, _ = er.mark_parts(rows, pages(PAGE))
    assert rows[1]["disputed"] == ["words", "parts"]


def test_an_opening_the_guideline_prints_for_each_row_is_left_alone():
    body = [LEAD + ", except " + PART_1 + " (2C).", "", LEAD + ", except " + PART_2 + " (2C)."]
    rows, report = er.mark_parts(split(), pages(body))
    assert report == {} and not any(r.get("disputed") for r in rows)


def test_parts_whose_ends_are_not_on_the_page_are_disputed_without_a_context():
    rows = split()
    rows[1]["text"] = LEAD + ", except in adults whom no page names at all here"
    rows, report = er.mark_parts(rows, pages(PAGE))
    assert [r.get("disputed") for r in rows[:2]] == [["parts"], ["parts"]]
    assert not any("whole" in r for r in rows)
    assert report["context"] == 0


def test_the_whole_statement_is_no_reading_of_the_documents_sub_headings():
    rows, _ = er.mark_parts(split(), pages(PAGE))
    rows[2]["heading"] = "Widgets in adults"
    for i, r in enumerate(rows):
        r["id"] = "r%d" % i
        r.pop("disputed", None)  # as the library's build gives apply_context its rows
    out, report = er.apply_context(rows)
    assert out[2]["context"] == "Widgets in adults" and report["without_pass"]
    assert out[0]["context"] == WHOLE and "whole" not in out[0]
    assert report["by"] == {"parts": 2, "rule": 1} and not report["differ"]


def test_the_whole_statement_comes_after_a_rows_sub_heading_not_in_its_place():
    rows, _ = er.mark_parts(split(), pages(PAGE))
    rows[0]["context"] = "Widgets in adults"
    rows[1]["context"] = LEAD  # a sub-heading the whole statement holds: once
    for i, r in enumerate(rows):
        r["id"] = "r%d" % i
    out, report = er.apply_context(rows)
    assert out[0]["context"] == "Widgets in adults: " + WHOLE
    assert out[1]["context"] == WHOLE
    assert report["by"] == {"ai": 2}


# ---------------------------------------------------------------- the library's build


def test_the_library_disputes_the_parts_a_models_reading_split(tmp_path):
    name = "KDIGO widgets 2031"
    ai = [
        {
            "page": 1,
            "text": LEAD + ", except " + p,
            "strength": "2",
            "certainty": "C",
            "grade": "2C",
            "note": "part %d" % n,
        }
        for n, p in ((1, PART_1), (2, PART_2))
    ]
    folder, path = library(tmp_path, **{name + ".ai.jsonl": ai})
    kept, problems = er.kept_answers(folder)
    assert not any(problems.values())
    text = pages(PAGE)[0]
    lines, report = er.read_guideline(path, name, kept, er.Reading(pdftotext(text)))
    parted = [line[3] for line in lines if "parts" in (line[3].get("disputed") or ())]
    assert len(parted) >= 2 and all(r["context"] == WHOLE for r in parted)
    assert report["rows_parts"]["groups"] >= 1
    assert list(report).index("rows_parts") < list(report).index("rows")


def test_no_context_where_the_span_holds_far_more_than_the_parts():
    filler = ["The widget panel met in a workshop on each of the following days to talk."] * 12
    body = PAGE[:3] + filler + PAGE[3:]
    rows, report = er.mark_parts(split(), pages(body))
    assert [r.get("disputed") for r in rows[:2]] == [["parts"], ["parts"]]
    assert report["context"] == 0
