# SPDX-License-Identifier: MIT
"""Issue #358 (part of #245): disputed rows settled from a reading of their page, kept as
`_rows/_settled.jsonl` in the library folder and applied by the library's build. Every text here
is generated; none is a guideline's."""

import json
import os
import subprocess

from test_evidence import ei
from test_evidence_rows_esc import er

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

COUNT = "We recommend counting the widgets of every adult with a loose gear each morning."
OIL = "We suggest oiling the axle of a widget before the count rather than after it."
TURN = "We recommend turning each widget twice before it is counted in the workshop."
SPIN = "Spin each sprocket of the widget press for at least %s seconds before use."


def answer(rid, kinds, verdict, **kw):
    return dict({"id": rid, "kinds": kinds, "verdict": verdict, "reader": "disp-01"}, **kw)


def row(rid, text, page=4, strength="strong", level="B", **kw):
    out = {"id": rid, "page": page, "text": text, "strength": strength, "level": level}
    out.update(source="rule", confirmed=0)
    return dict(out, **kw)


def disputed(rid, text, kinds, second, grade=("weak", "B"), page=4, **kw):
    return row(
        rid,
        text,
        page,
        disputed=kinds,
        second_text=second,
        second_strength=grade[0],
        second_level=grade[1],
        **kw,
    )


def by_id(answers):
    return {a["id"]: a for a in answers}


# ---------------------------------------------------------------- the file


def test_the_file_is_read_by_line_a_later_line_winning(tmp_path):
    path = tmp_path / "_settled.jsonl"
    assert er.read_settled(str(path)) == ({}, [])
    lines = [
        answer("a:1", ["words"], "text"),
        answer("a:1", ["words"], "second", fields={"wording": "second"}),
        "not json",
        answer("", ["words"], "text"),
        answer("a:2", ["words"], "maybe"),
        answer("a:3", [], "text"),
        answer("a:4", ["words"], "second", fields={"wording": "theirs"}),
        answer("a:5", ["words"], "neither", correct={"text": 3}),
        answer("a:6", ["twin"], "undecided", note="figure illegible at 110 dpi"),
    ]
    path.write_text(
        "\n".join(x if isinstance(x, str) else json.dumps(x) for x in lines) + "\n\n",
        encoding="utf-8",
    )
    got, problems = er.read_settled(str(path))
    assert sorted(got) == ["a:1", "a:6"] and got["a:1"]["verdict"] == "second"
    assert problems == [
        "line 3: not JSON",
        "line 4: no id",
        "line 5: verdict 'maybe'",
        "line 6: no kinds",
        "line 7: fields",
        "line 8: correct",
    ]
    assert ei.SETTLED_FILE == er.SETTLED_FILE and ei.AI_FOLDER == er.AI_FOLDER


# ---------------------------------------------------------------- each verdict


def test_the_rows_own_reading_settled_is_confirmed_as_it_stands():
    rows = [disputed("d:1", COUNT, ["strength"], OIL), row("d:2", TURN)]
    out, report = er.apply_settled(rows, by_id([answer("d:1", ["strength"], "text")]), "graded")
    assert out[0] == row("d:1", COUNT, confirmed=1)  # dispute, second reading and its grade gone
    assert out[1] == rows[1]
    assert report == {"applied": [4], "dropped": [], "undecided": [], "stale": [], "faulty": []}
    assert rows[0]["disputed"] == ["strength"]  # the rows given are left as they were
    out, _ = er.apply_settled(rows, by_id([answer("d:1", ["strength"], "both")]), "graded")
    assert out[0]["confirmed"] == 1 and out[0]["source"] == "rule" and "disputed" not in out[0]


def test_the_other_reading_settled_takes_its_wording_and_grade():
    rows = [disputed("d:1", COUNT + " (1B)", ["figures"], OIL, ("weak", "C"))]
    out, report = er.apply_settled(rows, by_id([answer("d:1", ["figures"], "second")]), "graded")
    assert out == [row("d:1", OIL, strength="weak", level="C", source="page", confirmed=1)]
    assert report["applied"] == [4]


def test_field_by_field_the_rows_wording_keeps_and_its_marker_goes_with_the_grade():
    rows = [disputed("d:1", COUNT + " (1B)", ["strength"], COUNT, ("weak", "B"))]
    fields = {"wording": "both", "strength": "second", "level": "both"}
    out, _ = er.apply_settled(
        rows, by_id([answer("d:1", ["strength"], "second", fields=fields)]), "graded"
    )
    assert (out[0]["text"], out[0]["strength"], out[0]["level"]) == (COUNT, "weak", "B")
    assert out[0]["source"] == "page"
    # a second reading the same in every field changes nothing but the status
    same = [disputed("d:2", COUNT, ["words"], COUNT, ("strong", "B"))]
    out, _ = er.apply_settled(same, by_id([answer("d:2", ["words"], "second")]), "bts")
    assert out[0] == row("d:2", COUNT, confirmed=1)


def test_neither_takes_what_the_page_prints_and_needs_it():
    rows = [
        disputed("d:1", SPIN % 3, ["figures"], SPIN % 4),
        row("d:2", TURN, disputed=["rule only"]),
    ]
    told = [
        answer(
            "d:1",
            ["figures"],
            "neither",
            fields={"wording": "neither", "strength": "text", "level": "neither"},
            correct={"text": "  " + SPIN % 5 + " ", "level": "A"},
        ),
        answer("d:2", ["rule only"], "neither", fields={"wording": "neither"}),
    ]
    out, report = er.apply_settled(rows, by_id(told), "esc")
    assert (out[0]["text"], out[0]["strength"], out[0]["level"]) == (SPIN % 5, "strong", "A")
    assert out[0]["source"] == "page" and out[0]["confirmed"] == 1
    # no correct wording given: faulty, the row stays disputed
    assert out[1] == rows[1]
    assert report["faulty"] == [
        {"id": "d:2", "page": 4, "why": "wording: neither, and no correct text"}
    ]
    # `second` for a row with no second reading is faulty too
    _, report = er.apply_settled(rows[1:], by_id([answer("d:2", ["rule only"], "second")]), "bts")
    assert report["faulty"][0]["why"] == "wording: second, and no second reading"


def test_not_a_row_is_left_out():
    rows = [row("d:1", COUNT), row("d:2", "Widgets", disputed=["rule only"]), row("d:3", OIL)]
    out, report = er.apply_settled(rows, by_id([answer("d:2", ["rule only"], "not_a_row")]))
    assert [r["id"] for r in out] == ["d:1", "d:3"] and report["dropped"] == [4]


# ---------------------------------------------------------------- stale and undecided


def test_an_answer_whose_kinds_or_row_are_gone_is_stale_and_settles_nothing():
    rows = [
        disputed("d:1", COUNT, ["strength", "twin"], OIL),
        disputed("d:2", TURN, ["figures"], OIL, page=7),
        row("d:3", OIL, page=8),
    ]
    told = [
        answer("d:1", ["twin", "strength"], "text"),  # the same kinds in another order: holds
        answer("d:2", ["words"], "text"),  # the row is disputed by other kinds now
        answer("d:3", ["words"], "not_a_row"),  # no longer disputed
        answer("d:9", ["words"], "text"),  # the row is gone (its rule reads it otherwise)
        answer("d:8", ["words"], "undecided"),
    ]
    out, report = er.apply_settled(rows, by_id(told))
    assert out[0]["confirmed"] == 1 and "disputed" not in out[0]
    assert out[1]["disputed"] == ["figures"] and out[1]["second_text"] == OIL
    assert "second_strength" not in out[1]  # the other reading's grade is never written
    assert out[2] == rows[2]
    assert report["applied"] == [4]
    assert report["stale"] == [
        {"id": "d:2", "page": 7, "why": "kinds"},
        {"id": "d:3", "page": 8, "why": "kinds"},
        {"id": "d:9", "page": None, "why": "gone"},
    ]
    assert report["undecided"] == [None]
    out, report = er.apply_settled(rows[1:2], by_id([answer("d:2", ["figures"], "undecided")]))
    assert out[0]["disputed"] == ["figures"] and report["undecided"] == [7]


# ---------------------------------------------------------------- the other reading's grade


def test_the_merge_and_the_twins_keep_the_other_readings_grade_beside_its_wording():
    rules = [
        {"page": 4, "text": COUNT + " (1B)", "strength": "strong", "certainty": "B"},
        {"page": 4, "text": OIL + " (2C)", "strength": "weak", "certainty": "C"},
    ]
    ai, problems = er.generic_rows(
        "\n".join(
            json.dumps(dict(x, grade="", certainty=x["certainty"]))
            for x in (
                {"page": 4, "text": COUNT, "strength": "2", "certainty": "B"},
                {"page": 4, "text": OIL, "strength": "weak", "certainty": "C"},
            )
        )
    )
    assert not problems
    rows, _ = er.second_merge(rules, ai, "graded")
    assert rows[0]["disputed"] == ["strength"] and rows[0]["second_text"] == COUNT
    assert (rows[0]["second_strength"], rows[0]["second_level"]) == ("2", "B")
    assert "second_strength" not in rows[1]  # agreed: nothing beside it
    esc = [
        {"page": 4, "text": SPIN % 3, "strength": "I", "level": "B"},
        {"page": 30, "text": SPIN % 4, "strength": "I", "certainty": "B"},
    ]
    marked, _ = er.mark_twins(esc, "esc")
    assert (marked[0]["second_strength"], marked[0]["second_level"]) == ("I", "B")
    assert (marked[1]["second_strength"], marked[1]["second_level"]) == ("I", "B")
    assert er.reading_grade({"class": "IIa", "level": "C"}, "esc") == ("class IIa", "C")


def test_twins_settle_each_copy_by_its_own_answer():
    esc = [
        {"page": 4, "text": SPIN % 3, "strength": "I", "level": "B", "number": "4.1"},
        {"page": 30, "text": SPIN % 4, "strength": "I", "level": "B", "number": "9.2"},
    ]
    marked, _ = er.mark_twins(esc, "esc")  # the marking runs first, at every build
    lines = ei.row_lines(0, "abc", marked, "esc")
    rows = [dict(line[3], text=line[2]) for line in lines]
    for r, m in zip(rows, marked):
        r.update({k: m[k] for k in ("second_strength", "second_level")})
    # the page prints 3 at both: the first copy is faithful, the second was misread
    told = [answer("abc:4.1", ["twin"], "text"), answer("abc:9.2", ["twin"], "second")]
    out, report = er.apply_settled(rows, by_id(told), "esc")
    assert [(r["text"], r["confirmed"], r["source"]) for r in out] == [
        (SPIN % 3, 1, "rule"),
        (SPIN % 3, 1, "page"),
    ]
    assert not any("disputed" in r or "second_text" in r for r in out)
    assert report["applied"] == [4, 30]
    # one copy answered: the other stays disputed until it is read too
    out, _ = er.apply_settled(rows, by_id(told[:1]), "esc")
    assert "disputed" not in out[0] and out[1]["disputed"] == ["twin"]
    # a guideline that prints the two differently: each copy confirmed as read
    both = [answer("abc:4.1", ["twin"], "both"), answer("abc:9.2", ["twin"], "both")]
    out, _ = er.apply_settled(rows, by_id(both), "esc")
    assert [(r["text"], r["confirmed"]) for r in out] == [(SPIN % 3, 1), (SPIN % 4, 1)]


# ---------------------------------------------------------------- the build


def fake_run(cmd, **kw):
    return subprocess.CompletedProcess(cmd, 0, b"Widget passage one.\n\nWidget passage two.\n", b"")


def model(page, text, strength, certainty, grade):
    return json.dumps(
        {"page": page, "text": text, "strength": strength, "certainty": certainty, "grade": grade}
    )


def build(folder):
    module = ei.rows_module()
    real, pdf_pages = dict(module.PARSERS), module.pdf_pages
    try:
        module.pdf_pages = lambda path, **kw: ["Widgets."]
        module.PARSERS["nice"] = module.PARSERS["esc"] = module.PARSERS["bts"] = lambda path: []
        module.PARSERS["graded"] = lambda path: [
            {"page": 1, "text": COUNT + " (1B)", "strength": "strong", "certainty": "B"},
            {"page": 1, "text": OIL + " (2C)", "strength": "weak", "certainty": "C"},
            {"page": 2, "text": "Gears 2031 before it is counted. (1A)", "strength": "strong"},
        ]
        return ei.build_library(str(folder), "2026-12-11", fake_run, rows=module)
    finally:
        module.PARSERS.clear()
        module.PARSERS.update(real)
        module.pdf_pages = pdf_pages


def test_the_build_applies_the_settled_rows_and_says_what_they_did(tmp_path):
    folder = tmp_path / "lib"
    (folder / "_rows").mkdir(parents=True)
    (folder / "WGS widgets 2031.pdf").write_bytes(b"%PDF w")
    (folder / "_rows" / "WGS widgets 2031.ai.jsonl").write_text(
        "\n".join(
            (
                model(1, COUNT, "1", "B", "(1B)"),
                model(1, OIL, "2", "D", "(2D)"),
                model(2, TURN, "1", "A", "(1A)"),
            )
        ),
        encoding="utf-8",
    )
    header, lines = build(folder)
    assert "rows_settled" not in header
    _, recs = ei.split_lines(lines)
    disputes = {r[3]["id"]: r[3]["disputed"] for r in recs if r[3].get("disputed")}
    assert sorted(disputes.values()) == [["certainty"], [er.SECOND_ALONE]]
    oil = next(r[3]["id"] for r in recs if r[3].get("disputed") == ["certainty"])
    alone = next(r[3]["id"] for r in recs if r[3].get("disputed") == [er.SECOND_ALONE])
    before = ei.library_fingerprint(str(folder))
    told = [
        answer(oil, ["certainty"], "second", fields={"wording": "both", "level": "second"}),
        answer(alone, [er.SECOND_ALONE], "not_a_row"),
        answer("0123456789abcdef:7", ["words"], "text"),  # a file no longer in the folder
    ]
    (folder / "_rows" / ei.SETTLED_FILE).write_text(
        "\n".join(json.dumps(a) for a in told) + "\nnot json\n", encoding="utf-8"
    )
    assert ei.library_fingerprint(str(folder)) != before  # a new answer rebuilds
    header, lines = build(folder)
    _, recs = ei.split_lines(lines)
    assert [r[3]["id"] for r in recs if r[3]["id"] == alone] == []
    settled = next(r for r in recs if r[3]["id"] == oil)
    assert settled[2] == OIL  # the rule's marker went with its grade
    assert (settled[3]["strength"], settled[3]["level"]) == ("weak", "D")
    assert (settled[3]["source"], settled[3]["confirmed"]) == ("page", 1)
    assert "disputed" not in settled[3] and "second_text" not in settled[3]
    assert not any("second_strength" in r[3] for r in recs)
    record = dict(zip((c.split()[0] for c in ei.ROW_COLUMNS), ei.row_record(settled)))
    assert record["source"] == "page" and record["disputed"] is None
    doc = header["documents"][0]
    assert doc["rows"] == len(recs) == 3
    assert doc["rows_settled"] == {"applied": [1], "dropped": [2]}
    said = ei.summary(header, lines, "out", b"")["rows_settled"]
    assert said == {
        "read": 3,
        "problems": ["line 4: not JSON"],
        "applied": 1,
        "dropped": 1,
        "undecided": 0,
        "stale": 1,
        "faulty": 0,
        "documents": [{"document": "WGS widgets 2031.pdf", "applied": [1], "dropped": [2]}],
        "no_document": ["0123456789abcdef:7"],
    }
    assert OIL not in json.dumps(said) and COUNT not in json.dumps(said)  # never wording


def test_the_docs_name_the_file_and_the_page_source():
    def read(*parts):
        with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
            return f.read()

    for doc in (read("docs", "personal-library.md"), read("docs", "graded-ai-pass.md")):
        assert er.SETTLED_FILE in doc
    skill = ("plugins", "clinical-cme", "skills", "clinical-cme")
    assert "`page`" in read(*skill, "references", "evidence_check.md")
    assert "`page`" in read(*skill, "scripts", "cme_engine", "tables.py")


# ---------------------------------------------------------------- bound to the other reading


def test_an_answer_bound_to_the_other_reading_is_stale_once_that_reading_changes(tmp_path):
    assert er.second_sha(" %s \n" % OIL) == er.second_sha(OIL) != er.second_sha(TURN)
    assert len(er.second_sha(OIL)) == 12 and er.second_sha(None) == er.second_sha("")
    rows = [disputed("s:1", COUNT, ["words"], OIL), disputed("s:2", TURN, ["words"], OIL, page=7)]
    told = [
        answer("s:1", ["words"], "second", second_sha=er.second_sha(OIL)),
        # read against another model answer, the kinds the same: the reading was redone
        answer("s:2", ["words"], "second", second_sha=er.second_sha(SPIN % 3)),
    ]
    out, report = er.apply_settled(rows, by_id(told))
    assert (out[0]["text"], out[0]["source"], out[0]["confirmed"]) == (OIL, "page", 1)
    assert out[1]["text"] == TURN and out[1]["disputed"] == ["words"]
    assert report["applied"] == [4]
    assert report["stale"] == [{"id": "s:2", "page": 7, "why": "second"}]
    # without second_sha the answer is held by its id and kinds alone
    out, report = er.apply_settled(rows[1:], by_id([answer("s:2", ["words"], "second")]))
    assert out[0]["text"] == OIL and report["applied"] == [7]
    # a second_sha that is not text is a fault of its line, which takes back the earlier one
    path = tmp_path / "_settled.jsonl"
    path.write_text(
        json.dumps(told[0]) + "\n" + json.dumps(dict(told[0], second_sha=12)) + "\n",
        encoding="utf-8",
    )
    assert er.read_settled(str(path)) == ({}, ["line 2: second_sha"])
