# SPDX-License-Identifier: MIT
"""Issue #324: abbreviations written out beside a row's wording (`expanded`), from the row, its
table's legend, the guideline's own list and the rest of the document, then a model's answers;
and the table's sub-heading kept as the row's `context`; with the fixes of issues #334, #336,
#338 and #348 (legends, regimen codes, stop words, list entries, the to-do lists). Every text
here is generated ("WDG, widget drive gear"); none is a guideline's."""

import json
import os
import subprocess

from test_evidence import ei

er = ei.rows_module()


def spans(text, known=()):
    return [x[2] for x in er.abbreviations_in(text, known)]


# ---------------------------------------------------------------- what counts as an abbreviation


def test_abbreviations_in_a_row():
    text = "In WDG and GTW-related widgets (class IIa, NOT in children) WDGs and HDb-WX are used."
    assert spans(text) == ["WDG", "GTW", "WDGs", "HDb-WX"]
    # a compound listed whole stays whole; one that is not is taken by its parts
    assert spans("HDb-WX/QZ is fine", known={"HDb-WX"}) == ["HDb-WX", "QZ"]
    # a dotted form, and a known short form with one capital
    assert spans("Give Wd i.v. twice", known={"Wd"}) == ["Wd", "i.v."]
    # not: Roman numerals, words set in capitals, e.g., a capitalised ordinary word
    assert spans("Class III, IIb and IV; e.g. ALL widgets OR none", known={"Class"}) == []
    assert spans("Give 5 IU/litre of widget") == []  # a unit, not an abbreviation
    assert spans("Widgets are counted (II-2;1).") == []  # a level of evidence and its grade
    # a footnote letter after a listed short form is looked up without it
    assert er.lookup("WDGc", {"WDG": "widget drive gear"}) == ("WDG", "widget drive gear")
    assert er.lookup("WDGs", {"WDG": "widget drive gear"}) == ("WDG", "widget drive gear")
    assert er.lookup("QQ", {"WDG": "widget drive gear"}) is None


# ---------------------------------------------------------------- reading the sources


def test_semicolon_legends_in_three_forms_and_their_guards():
    page = (
        "Widgets should be counted.\n"
        "WDG, widget drive gear; GTW, gear train widget; HDb, heavy duty\nbolt. The text goes on.\n"
        "Next table.\nQZ = quartz zone; RX = rotor axle.\n"
        "XY: x yard; ZQ: zinc quill\n\n"
        "A sentence, with a comma; and a semicolon is not a legend.\n"
        "AB, axle bolt; HDx, high duty. a HDx is set; CD, cog drive, EFx, extra fixings.\n\n"
        "FOO, see Table 3 of the widget guideline of 2019; BAR, bar room\n"
    )
    got = er.legends(page)
    maps = [m for _, m in got]
    assert maps[0] == {
        "WDG": "widget drive gear",
        "GTW": "gear train widget",
        "HDb": "heavy duty bolt",
    }
    assert maps[1] == {"QZ": "quartz zone", "RX": "rotor axle"}
    assert maps[2] == {"XY": "x yard", "ZQ": "zinc quill"}
    # a full stop ends an entry; an entry set apart by a comma does not run on into the next
    assert maps[3] == {"AB": "axle bolt", "HDx": "high duty"}
    assert len(maps) == 4  # the sentence, and the reference with a year and "Table", are not
    assert er.legends("QQ, cog\xad wheel; RR, rim\x02rod.")[0][1] == {
        "QQ": "cogwheel",
        "RR": "rim-rod",
    }
    offsets = [o for o, _ in got]
    assert offsets == sorted(offsets)


def test_a_run_of_lines_is_a_legend():
    page = "Box 2\nWDG: widget drive gear\nGTW: gear train\nwidget\nQZ\tquartz zone\nWidgets.\n"
    assert [m for _, m in er.legends(page)] == [
        {"WDG": "widget drive gear", "GTW": "gear train widget", "QZ": "quartz zone"}
    ]  # a long form wrapped onto the next line goes on there
    # an entry whose capital the reading gave small is not a wrapped long form
    page = "WDG: widget drive gear\nGTW: gear train widget\nQZ: quartz zone\nlg: Inner gear\n"
    assert er.legends(page)[0][1]["QZ"] == "quartz zone"


def two_columns(entries):
    lines = []
    for i in range(0, len(entries), 2):
        (a, b), (c, d) = entries[i], entries[i + 1]
        lines.append("   %-8s%-34s%-8s%s" % (a, b, c, d))
    return "\n".join(lines)


ENTRIES = [("W%sG" % chr(65 + i), "widget %s gear" % chr(97 + i)) for i in range(16)]


def test_the_guidelines_own_list_in_two_columns():
    head = "Contents\nAbbreviations and acronyms\n"
    plain = [head, "the list", "Widget text one.", "1 Introduction\nWidgets."]
    second = two_columns(ENTRIES[8:]).split("\n")
    second.insert(2, " " * 53 + "wrapped name")  # the long form of WLG goes on a line below
    layout = [
        "Contents\n   Abbreviations and acronyms\n" + two_columns(ENTRIES[:8]),
        "\n".join(second),
        "Widget text one.  Some  other  words",
        "1 Introduction",
    ]
    found, pages = er.abbreviation_list(plain, layout)
    assert pages == [1, 2]
    assert len(found) == 16
    assert found["WAG"] == "widget a gear" and found["WPG"] == "widget p gear"
    assert found["WLG"] == "widget l gear wrapped name"
    assert found["WKG"] == "widget k gear"
    # the heading of the next block in the long forms' column does not go on a long form
    page = "   WAG     widget a gear\n           AFFILIATIONS: From the widget works"
    assert er._list_page(page) == {"WAG": "widget a gear"}
    assert er._entry("CD", "cog drive, EFx, extra fixings") == ("CD", "cog drive")
    assert er._entry("CHx", "Cog, Hub, Axle") == ("CHx", "Cog, Hub, Axle")
    # nor does what follows a legend's last entry without a full stop: the next block's heading
    # or a table's footnote
    assert er._entry("WAG", "widget a gear AFFILIATIONS: From the widget works (J") == (
        "WAG",
        "widget a gear",
    )
    assert er._entry("WBG", "widget b gear aClass of recommendation") == ("WBG", "widget b gear")
    # a paragraph list under "Abbreviations:"
    para = "Abbreviations: " + "; ".join("%s, %s" % e for e in ENTRIES[:7]) + ".\n"
    found, pages = er.abbreviation_list(["Widgets.", para], ["Widgets.", para])
    assert len(found) == 7 and pages == [2]


def test_definitions_at_first_use_in_the_text():
    plain = ["Patients with a widget drive gear (WDG) or a gear (QRX) are seen.", "The WDG works."]
    got = er.first_uses(plain)
    assert got["WDG"] == [(1, "widget drive gear")]
    assert "QRX" not in got  # its letters are not in the words before it
    # a long form with words of a box beside it, or a comma, is not taken
    boxed = ["Use widget drive Guided gear (WDG) now.", "A gear, drive widget (GDW) is used."]
    assert er.first_uses(boxed) == {}
    # nor one that holds a sentence's end, or the end of another bracket
    run_on = [
        "Widget-turning and gear-associated zone. Several QX that included widget-turning/"
        "gear-associated zone (WTZ/GAZ) work."
    ]
    assert er.first_uses(run_on) == {}
    assert er.first_uses(["Use widget a gear (WAGQ) and quartz zone (QZ)."])["QZ"] == [
        (1, "quartz zone")
    ]
    assert er.first_uses(["Give WAGQ) and quartz zone (WQZ)."]) == {}
    assert er.first_uses(["Widget vs. gear zone (WGZ) and W. gearia rot (WGR)."]) == {
        "WGZ": [(1, "Widget vs. gear zone")],
        "WGR": [(1, "W. gearia rot")],
    }


def test_same_long():
    assert er.same_long("widget drive gears", "Widget-drive gear")
    assert er.same_long("widget drive gear", "drive gear")  # one holds the other
    assert not er.same_long("widget drive gear", "quartz zone")
    assert er.same_long("post-widget drive disorder", "Postwidget drive disorder")


# ---------------------------------------------------------------- writing out a row


def sources(legends=(), lst=None, text=None, pages=4):
    """`abbreviation_sources` as it would be for a document of generated pages."""
    legs = [[] for _ in range(pages)]
    bare = ["" for _ in range(pages)]
    for page, page_text, offset_text, entries in legends:
        legs[page - 1].append((len(er.bare(offset_text)), dict(entries)))
        bare[page - 1] = er.bare(page_text)
    return {
        "legends": legs,
        "list": dict(lst or {}),
        "list_pages": [],
        "text": {k: list(v) for k, v in (text or {}).items()},
        "bare": bare,
    }


ROW = "WDG is recommended in GTW-related widgets with a QZ check."


def test_the_sources_in_order_and_expanded_at_first_use():
    page = "Table 3. " + ROW + " WDG, widget drive gear; QZ, quartz zone."
    src = sources(
        legends=[(1, page, "Table 3. " + ROW, {"WDG": "widget drive gear", "QZ": "quartz zone"})],
        lst={"GTW": "Gear train widget", "QZ": "quiet zone"},
    )
    rows, report = er.expand([{"page": 1, "text": ROW, "id": "s:1"}], src)
    row = rows[0]
    assert row["text"] == ROW  # the page's wording is never touched
    assert row["abbr"] == [
        ["WDG", "widget drive gear", "legend"],
        ["GTW", "Gear train widget", "list"],  # as the source prints it
        ["QZ", "quartz zone", "legend"],  # the table's legend before the guideline's list
    ]
    assert row["expanded"] == (
        "Widget drive gear (WDG) is recommended in gear train widget (GTW)-related widgets "
        "with a quartz zone (QZ) check."
    )
    assert "unexplained" not in row
    assert report["rows_with"] == 1 and report["rows_whole"] == 1 and report["todo"] == 0


def test_the_legend_after_the_row_is_its_own_and_a_continued_table_takes_the_next_page():
    row = "Use QZ in widgets of each kind."
    page = "QZ, quick zip; AB, a b. " + row + " QZ, quartz zone; AB, a b."
    src = sources(
        legends=[
            (2, page, "", {"QZ": "quick zip", "AB": "a b"}),
            (2, page, "QZ, quick zip; AB, a b. " + row, {"QZ": "quartz zone", "AB": "a b"}),
        ]
    )
    got, _ = er.expand([{"page": 2, "text": row, "id": "s:1"}], src)
    assert got[0]["abbr"] == [["QZ", "quartz zone", "legend"]]
    # a row on a page without a legend after it: the next page's first legend (a table continued)
    src = sources(legends=[(3, "Use QZ.", "", {"QZ": "quartz zone", "AB": "a b"})])
    got, _ = er.expand([{"page": 2, "text": row, "id": "s:1"}], src)
    assert got[0]["abbr"] == [["QZ", "quartz zone", "legend"]]


def test_the_row_itself_and_the_rest_of_the_document():
    row = "A widget drive gear (WDG) and an RX are used; the WDG turns."
    src = sources(text={"RX": [(5, "rotor axle"), (9, "rotor axles")]})
    got, _ = er.expand([{"page": 2, "text": row, "id": "s:1"}], src)
    assert got[0]["abbr"] == [["WDG", "widget drive gear", "row"], ["RX", "rotor axle", "document"]]
    assert got[0]["expanded"] == (
        "A widget drive gear (WDG) and an rotor axle (RX) are used; the WDG turns."
    )


def test_of_one_meaning_the_form_given_most_often_else_the_shortest():
    row = "RX widgets."
    src = sources(text={"RX": [(5, "rotor axle widget"), (9, "rotor axle")]})
    got, _ = er.expand([{"page": 2, "text": row, "id": "s:1"}], src)
    assert got[0]["abbr"] == [["RX", "rotor axle", "document"]]
    legend = (3, "", "", {"RX": "rotor axle widget"})
    src = sources(legends=[legend, legend], text={"RX": [(5, "rotor axle")]})
    got, _ = er.expand([{"page": 4, "text": row, "id": "s:1"}], src)  # its table has none
    assert got[0]["abbr"] == [["RX", "rotor axle widget", "document"]]


def test_a_conflict_or_nothing_is_left_open_and_asked_of_the_model():
    row = "RX and ZZ widgets."
    src = sources(text={"RX": [(5, "rotor axle"), (9, "radio xylophone")]})
    got, report = er.expand([{"page": 2, "text": row, "id": "s:1"}], src)
    # in conflict: the document's long forms, for the model to choose from
    assert got[0]["abbr"] == [
        ["RX", None, None, ["rotor axle", "radio xylophone"]],
        ["ZZ", None, None],
    ]
    assert got[0]["unexplained"] == ["RX", "ZZ"]
    assert "expanded" not in got[0]
    assert report["todo"] == 1 and report["rows_unexplained"] == 1


def test_answers_applied_stale_ignored_and_override():
    row = "RX and ZZ widgets in QX7 and NN."
    sha = er.wording_sha(row)
    src = sources(text={"RX": [(5, "rotor axle"), (9, "radio xylophone")]}, lst={"NN": "nut nib"})
    answers = {
        "s:1": {
            "row": "s:1",
            "text_sha": sha,
            "abbr": {"RX": "radio xylophone", "ZZ": "zinc zone", "QX7": "=", "NN": "new nib"},
            "from": {},
        }
    }
    got, report = er.expand([{"page": 2, "text": row, "id": "s:1"}], src, answers)
    assert got[0]["abbr"] == [
        ["RX", "radio xylophone", "model"],
        ["ZZ", "zinc zone", "knowledge"],
        ["QX7", None, "name"],
        ["NN", "nut nib", "list"],  # a rule source wins over an answer
    ]
    assert got[0]["expanded"] == (
        "Radio xylophone (RX) and zinc zone (ZZ) widgets in QX7 and nut nib (NN)."
    )
    assert report["answers"]["used"] == 1 and report["todo"] == 0
    answers["s:1"]["override"] = True
    got, _ = er.expand([{"page": 2, "text": row, "id": "s:1"}], src, answers)
    assert got[0]["abbr"][3] == ["NN", "new nib", "knowledge"]
    # an answer to the row's wording before it changed is stale: the row is asked again
    answers["s:1"]["text_sha"] = "0" * 12
    got, report = er.expand([{"page": 2, "text": row, "id": "s:1"}], src, answers)
    assert got[0]["unexplained"] == ["RX", "ZZ", "QX7"]
    assert report["answers"]["stale"] == 1 and report["todo"] == 1
    # null: read, and left unexplained by the model; the row is not asked again
    answers["s:1"].update(text_sha=sha, abbr={"RX": None, "ZZ": None, "QX7": None})
    answers["s:1"].pop("override")
    got, report = er.expand([{"page": 2, "text": row, "id": "s:1"}], src, answers)
    assert got[0]["unexplained"] == ["RX", "ZZ", "QX7"] and report["todo"] == 0


def test_a_row_without_abbreviations_gets_no_new_key():
    got, report = er.expand([{"page": 1, "text": "Widgets are counted.", "id": "s:1"}], sources())
    assert got == [{"page": 1, "text": "Widgets are counted.", "id": "s:1"}]
    assert report["rows_with"] == 0


def test_capitals_of_the_long_form():
    assert er.cased("Widget Drive Gear", False) == "Widget Drive Gear"  # a proper name
    assert er.cased("Widget drive gear", False) == "widget drive gear"
    assert er.cased("mRNA widget", True) == "MRNA widget"
    assert er.cased("WIdget", False) == "WIdget"  # its second letter is a capital


def test_reading_answers_and_their_problems(tmp_path):
    path = tmp_path / "_abbrev.ai.jsonl"
    path.write_text(
        "\n".join(
            [
                json.dumps({"row": "s:1", "text_sha": "a" * 12, "abbr": {"RX": "rotor"}}),
                "not json",
                json.dumps({"row": "s:2", "abbr": {}}),
                json.dumps({"row": "s:3", "text_sha": "b" * 12, "abbr": {"RX": "RX"}}),
                json.dumps({"row": "s:1", "text_sha": "c" * 12, "abbr": {"RX": "rotor axle"}}),
            ]
        ),
        encoding="utf-8",
    )
    got, problems = er.read_answers(str(path))
    assert set(got) == {"s:1"} and got["s:1"]["text_sha"] == "c" * 12  # a later line wins
    assert len(problems) == 3
    assert er.read_answers(str(tmp_path / "none.jsonl")) == ({}, [])


# ---------------------------------------------------------------- the table's sub-heading


def test_the_rule_keeps_the_heading_it_took_off_a_groups_first_row():
    from test_evidence_rows_esc import PROSE, cell, page_views, rows_of

    lines, dropped = er._esc_drop_heading(["Widgets in children", "Gear counts are recommended."])
    assert (lines, dropped) == (["Gear counts are recommended."], ["Widgets in children"])
    table = [
        "Recommendations for widget care",
        "Recommendations                                   Classa    Levelb",
        "Suspected widget failure with instability",
        "In suspected high-risk widget failure, a",
        cell("bedside widget count is recommended for", "I", "C"),
        "diagnosis.169",
        "A second widget count should be",
        cell("considered in the same patients.", "IIa", "C"),
    ]
    rows = rows_of(page_views(PROSE, table))
    assert [r.get("heading") for r in rows] == ["Suspected widget failure with instability", None]


def test_the_models_context_and_the_heading_cut_off_its_wording():
    assert (
        er.ai_heading(
            "Widget disease Widget ablation should be considered in widget pauses.",
            "Widget ablation should be considered in widget pauses.",
        )
        == "Widget disease"
    )
    assert er.ai_heading("Widget ablation is good.", "Widget ablation is good.") is None
    line = json.dumps(
        {
            "page": 2,
            "section": "S",
            "context": " Widgets  in children ",
            "text": "A widget.",
            "class": "I",
            "level": "C",
        }
    )
    old = json.dumps({"page": 2, "text": "B widget.", "class": "I", "level": "C"})
    rows, problems = er.ai_rows(line + "\n" + old)
    assert not problems
    assert rows[0]["context"] == "Widgets in children" and "context" not in rows[1]
    # merge: onto the matched rule row, and kept on a row only the model read
    rule = [
        {
            "page": 2,
            "section": "S",
            "text": "Widgets in children A widget is recommended now.",
            "class": "I",
            "level": "C",
            "strength": "I",
        }
    ]
    ai = [
        {
            "page": 2,
            "section": "S",
            "text": "A widget is recommended now.",
            "class": "I",
            "level": "C",
            "strength": "I",
            "unsure": False,
            "context": "Widgets in children",
        },
        {
            "page": 3,
            "section": "S",
            "text": "Gears are counted in all widgets.",
            "class": "I",
            "level": "C",
            "strength": "I",
            "unsure": False,
            "context": "",
        },
    ]
    merged, _ = er.merge(rule, ai, rule_only=False)
    assert [(r["source"], r.get("context"), r.get("heading")) for r in merged] == [
        ("rule+ai", "Widgets in children", "Widgets in children"),
        ("ai", "", None),
    ]


def ctx_rows():
    return [
        {"id": "s:1", "page": 4, "text": "One widget.", "heading": "Widgets in children"},
        {"id": "s:2", "page": 4, "text": "Two widgets."},
        {"id": "s:3", "page": 5, "text": "Three widgets.", "heading": "Gears"},
    ]


def test_apply_context():
    # no pass at all: the rule's heading on the group's first row only, nothing carried
    rows, report = er.apply_context(ctx_rows())
    assert [r.get("context") for r in rows] == ["Widgets in children", None, "Gears"]
    assert all("heading" not in r for r in rows)
    assert report == {"rows": 2, "by": {"rule": 2}, "differ": [], "without_pass": True}
    # the model's context; an answer of the context pass wins, "" respected; unlike: differ
    given = ctx_rows()
    for r, c in zip(given, ("Widgets in children", "Widgets in children", "")):
        r["context"] = c
    answers = {
        "s:2": {"row": "s:2", "text_sha": er.wording_sha("Two widgets."), "context": ""},
        "s:3": {"row": "s:3", "text_sha": er.wording_sha("Three widgets."), "context": "Bolts"},
    }
    rows, report = er.apply_context(given, answers)
    assert [r.get("context") for r in rows] == ["Widgets in children", None, "Bolts"]
    assert report["by"] == {"ai": 1, "pass": 1} and report["differ"] == [5]
    assert report["without_pass"] is False


def test_the_two_todo_commands(tmp_path, capsys, monkeypatch):
    import sqlite3

    db = tmp_path / "_index" / "library.db"
    db.parent.mkdir()
    con = sqlite3.connect(str(db))
    con.executescript(
        "create table documents(id integer primary key, json text);"
        "create table rows(id text, doc integer, page integer, section text, context text, "
        "text text, abbr text);"
    )
    con.executemany(
        "insert into documents values(?, ?)",
        [
            (0, json.dumps({"tag": "ESC WG 2031", "file": "ESC WG 2031.pdf"})),
            (1, json.dumps({"tag": "NICE NG1 2031", "file": "NICE NG1 2031.pdf"})),
        ],
    )
    rows = [
        (
            "a:1",
            0,
            3,
            "S",
            "Gears",
            "WDG and RX here.",
            json.dumps(
                [["WDG", "widget drive gear", "legend"], ["RX", None, None, ["r a", "r b"]]]
            ),
        ),
        ("a:2", 0, 4, "S", None, "All WDG.", json.dumps([["WDG", "widget drive gear", "legend"]])),
        ("b:1", 1, 2, None, None, "ZZ now.", json.dumps([["ZZ", None, None]])),
        ("b:2", 1, 2, None, None, "Nothing.", None),
    ]
    con.executemany("insert into rows values(?, ?, ?, ?, ?, ?, ?)", rows)
    con.commit()
    con.close()
    got = er.abbrev_todo(str(db))
    assert [(x["row"], x["ask"]) for x in got] == [("a:1", ["RX"]), ("b:1", ["ZZ"])]
    assert got[0]["seen"] == {"RX": ["r a", "r b"]} and got[0]["context"] == "Gears"
    assert (
        got[0]["text_sha"] == er.wording_sha("WDG and RX here.") and got[0]["tag"] == "ESC WG 2031"
    )
    # an answer for the row's wording covers it; the command reads _rows/ beside _index/
    (tmp_path / "_rows").mkdir()
    (tmp_path / "_rows" / er.ABBREV_FILE).write_text(
        json.dumps(
            {"row": "a:1", "text_sha": er.wording_sha("WDG and RX here."), "abbr": {"RX": None}}
        )
        + "\n",
        encoding="utf-8",
    )
    assert er.main(["abbrev-todo", str(db)]) == 0
    out = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert [x["row"] for x in out] == ["b:1"]
    er.main(["abbrev-todo", str(db), "--tag", "esc wg 2031"])
    assert capsys.readouterr().out == ""


def test_the_readings_of_the_last_pdf_are_kept(tmp_path):
    calls = []

    def run(cmd, **kw):  # pdftotext
        calls.append((os.path.basename(cmd[-2]), "-layout" in cmd))
        return subprocess.CompletedProcess(cmd, 0, b"page of %s" % cmd[-2][-7:].encode(), b"")

    reading = er.Reading(run, keep=True)
    one, two = tmp_path / "one.pdf", tmp_path / "two.pdf"
    one.write_bytes(b"%PDF one")
    two.write_bytes(b"%PDF two")
    once = er.pdf_pages(str(one), reading=reading)
    assert once == er.pdf_pages(str(one), reading=reading) == ["page of one.pdf"]
    er.pdf_pages(str(one), layout=True, reading=reading)
    er.pdf_pages(str(two), reading=reading)
    er.pdf_pages(str(one), reading=reading)  # only the last file's are kept
    assert calls == [("one.pdf", False), ("one.pdf", True), ("two.pdf", False), ("one.pdf", False)]
    # a reading of its own for each caller that gives none, and none kept with a test's run
    calls[:] = []
    er.pdf_pages(str(one), reading=er.Reading(run))
    er.pdf_pages(str(one), reading=er.Reading(run))
    assert len(calls) == 2
    # no list's heading in the plain reading: no -layout reading, for the list
    calls[:] = []
    er.abbreviation_sources(str(one), reading=er.Reading(run, keep=True))
    assert calls == [("one.pdf", False)]


def test_context_todo_reads_the_rows_by_every_view_and_lists_the_pages_rows(tmp_path, monkeypatch):
    import sqlite3

    views = (["p1", "p2", "p3", "p4"], ["w1", "w2", "w3", "w4"], ["l1"] * 4, ["r1"] * 4)
    monkeypatch.setattr(er, "esc_views", lambda pdf, reading=None: views)
    got = []

    def rows(plain, whole, left, right):
        got.append((left, right))  # the halves are read even when they are not printed
        return [{"page": 2, "text": "A widget.", "heading": "Widgets in children"}]

    monkeypatch.setattr(er, "esc_rows", rows)
    db = tmp_path / "library.db"
    con = sqlite3.connect(str(db))
    con.executescript(
        "create table documents(id integer primary key, json text);"
        "create table rows(id text, doc integer, page integer, text text);"
    )
    con.execute("insert into documents values(0, ?)", (json.dumps({"file": "ESC WG 2031.pdf"}),))
    con.executemany(
        "insert into rows values(?, 0, ?, ?)",
        [("a:1", 2, "A widget is counted."), ("a:2", 3, "Gears are kept."), ("a:3", 4, "No.")],
    )
    con.commit()
    con.close()
    answers = {"a:2": {"row": "a:2", "text_sha": er.wording_sha("Gears are kept."), "context": ""}}
    text, listed = er.context_todo(str(db), "/x/ESC WG 2031.pdf", answers=answers)
    assert got == [(["l1"] * 4, ["r1"] * 4)]
    assert "=== page 2 · whole page ===" in text and "=== page 3 · whole page ===" in text
    assert "left half" not in text and "page 4" not in text
    assert listed == [
        {
            "row": "a:1",
            "text_sha": er.wording_sha("A widget is counted."),
            "page": 2,
            "start": "A widget is counted.",
        }
    ]  # the row answered already is left out


def test_context_todo_also_lists_the_pages_of_rows_the_model_alone_read(tmp_path, monkeypatch):
    import json
    import sqlite3

    views = (["p1"] * 6, ["w1", "w2", "w3", "w4", "w5", "w6"], ["l"] * 6, ["r"] * 6)
    monkeypatch.setattr(er, "esc_views", lambda pdf, reading=None: views)
    monkeypatch.setattr(
        er, "esc_rows", lambda *a: [{"page": 2, "text": "A widget.", "heading": "Widgets"}]
    )
    db = tmp_path / "library.db"
    con = sqlite3.connect(str(db))
    con.executescript(
        "create table documents(id integer primary key, json text);"
        "create table rows(id text, doc integer, page integer, text text, source text);"
    )
    con.execute("insert into documents values(0, ?)", (json.dumps({"file": "ESC WG 2031.pdf"}),))
    con.executemany(
        "insert into rows values(?, 0, ?, ?, ?)",
        [
            ("a:1", 2, "A widget is counted.", "rule+ai"),
            ("a:2", 5, "Gadgets are kept.", "ai"),
            ("a:3", 6, "Sprockets are oiled.", "rule"),
        ],
    )
    con.commit()
    con.close()
    text, listed = er.context_todo(str(db), "/x/ESC WG 2031.pdf")
    assert [r["row"] for r in listed] == ["a:1", "a:2"]
    assert "=== page 5 · whole page ===" in text and "page 6" not in text


def test_a_long_form_that_holds_its_short_form_is_none():
    assert er._in_row("Patients with severe WDF (WDF-2 or -3) are many.", 21, "WDF") is None
    assert er._in_row("Absence of non-GB-related gadgets (GB) is rare.", 0, "GB") is None
    assert er._in_row("Widget drive failure (WDF) is rare.", 0, "WDF") == "Widget drive failure"


# ---------------------------------------------------------------- item 7: abbreviations


def test_a_legends_short_form_with_brackets_and_a_short_form_spelled_out_after_it():
    page = "Widget levels. ABC, apple bread cake; Lp(a), lipoprotein(a); WDG, widget gear."
    assert er.legends(page)[0][1]["Lp(a)"] == "lipoprotein(a)"
    text = (
        "Gears such as the SNAPP (Symptoms, nutrition on a soft diet, antibiotic use, pancreas,"
        " pain at the end) model predict widgets."
    )
    assert er.spelled_out(text) == {
        "SNAPP": "Symptoms, nutrition on a soft diet, antibiotic use, pancreas, pain at the end"
    }
    assert er.spelled_out("The WDG (widget, gear) and ABC (apple, bread, cog) here.") == {
        "ABC": "apple, bread, cog"
    }


def test_regimen_codes_written_out_or_marked_for_the_model():
    pages = [
        "widgetumab (abbreviated as ‘Wid’ in combinations) and rodamide (abbreviated as ‘R’ in"
        " combinations) and dexwidget (abbreviated as ‘d’\nin combinations) are used."
    ]
    codes = er.regimen_codes(pages)
    assert codes == {"Wid": "widgetumab", "R": "rodamide", "d": "dexwidget"}
    assert er.regimen_drugs("WidRd", codes) == ["widgetumab", "rodamide", "dexwidget"]
    assert er.regimen_drugs("GeaRd", codes) == []  # a regimen with a part not given
    assert er.regimen_drugs("CD38", codes) is None and er.regimen_drugs("WDG", codes) is None
    assert er.regimen_drugs("WRDs", codes) is None  # a short form's plural
    src = {"legends": [[]], "list": {}, "list_pages": [], "text": {}, "bare": [""]}
    src["regimens"] = codes
    row = {"page": 1, "text": "WidRd or GeaRd is used in gears.", "id": "r:1"}
    answers = {"r:1": {"text_sha": er.wording_sha(row["text"]), "abbr": {"GeaRd": "="}}}
    got, _ = er.expand([row], src, answers)
    assert got[0]["abbr"] == [
        ["WidRd", "widgetumab, rodamide and dexwidget", "document"],
        ["GeaRd", None, None, [], "regimen"],
    ]
    assert got[0]["expanded"].startswith("Widgetumab, rodamide and dexwidget (WidRd) or GeaRd")


def test_abbrev_todo_marks_regimens_and_asks_again_after_an_equals(tmp_path):
    import sqlite3

    db = tmp_path / "library.db"
    con = sqlite3.connect(str(db))
    con.executescript(
        "create table documents(id integer primary key, json text);"
        "create table rows(id text, doc integer, page integer, section text, context text, "
        "text text, abbr text);"
    )
    con.execute("insert into documents values(0, ?)", (json.dumps({"tag": "EHA WG 2031"}),))
    abbr = json.dumps([["GeaRd", None, None, [], "regimen"], ["QX", None, None]])
    con.execute("insert into rows values('a:1', 0, 3, null, null, 'GeaRd QX.', ?)", (abbr,))
    con.commit()
    con.close()
    got = er.abbrev_todo(str(db))
    assert got[0]["ask"] == ["GeaRd", "QX"] and got[0]["regimen"] == ["GeaRd"]
    sha = er.wording_sha("GeaRd QX.")
    said = {"a:1": {"text_sha": sha, "abbr": {"GeaRd": "=", "QX": "="}}}
    assert len(er.abbrev_todo(str(db), said)) == 1
    said["a:1"]["abbr"]["GeaRd"] = "gearumab, rodamide and dexwidget"
    assert er.abbrev_todo(str(db), said) == []


# ------------------------------------------- item 9: a short form that is also an English word


def test_a_stop_word_the_legend_defines_is_written_out_where_upper_case():
    row = "Widget repair is recommended in severe AS as soon as gears fail."
    page = "Table 3. " + row + " AS, axle slip; WDG, widget gear."
    legs = [[] for _ in range(2)]
    legs[0].append((len(er.bare("Table 3. " + row)), {"AS": "axle slip", "WDG": "widget gear"}))
    src = {"legends": legs, "list": {}, "list_pages": [], "text": {}, "bare": [er.bare(page), ""]}
    got, _ = er.expand([{"page": 1, "text": row, "id": "s:1"}], src)
    assert got[0]["abbr"] == [["AS", "axle slip", "legend"]]
    assert got[0]["expanded"].startswith("Widget repair is recommended in severe axle slip (AS) as")
    # not defined by a legend: left as a word
    src["legends"] = [[], []]
    got, _ = er.expand([{"page": 1, "text": row, "id": "s:1"}], src)
    assert "abbr" not in got[0]


def test_a_regimens_code_of_one_capital_is_written_out():
    codes = {"Wid": "widgetumab", "R": "rodamide", "d": "dexwidget"}
    src = {"legends": [[]], "list": {}, "list_pages": [], "text": {}, "bare": [""]}
    src["regimens"] = codes
    row = {"page": 1, "text": "WidRd or Rd is used in gears.", "id": "r:1"}
    got, _ = er.expand([row], src)
    assert got[0]["abbr"] == [
        ["WidRd", "widgetumab, rodamide and dexwidget", "document"],
        ["Rd", "rodamide and dexwidget", "document"],
    ]
    # without the guideline's codes "Rd" is no short form
    src["regimens"] = {}
    got, _ = er.expand([dict(row, text="Rd is used in gears.")], src)
    assert "abbr" not in got[0]


def test_a_name_or_marker_a_legend_defines_stays_a_stop_word():
    row = "Widget repair (LoE 2) is recommended in AS."
    legs = [[(0, {"AS": "axle slip", "LoE": "level of evidence"})]]
    src = {"legends": legs, "list": {}, "list_pages": [], "text": {}, "bare": [er.bare(row)]}
    got, _ = er.expand([{"page": 1, "text": row, "id": "s:1"}], src)
    assert [a[0] for a in got[0]["abbr"]] == ["AS"]


# ------------------------------------------------- items 8-9: abbreviations, legends


def test_a_list_entry_in_small_letters_ends_the_long_form_beside_it():
    page = (
        "DIAL           Widget lifetime prediction                       NA              Not applicable\n"
        "DM             Widget mellitus                                  NAFLD           Non-alcoholic gear disease\n"
        "e-widgets      Electronic widgets\n"
        "                                                                NRT             Nut-replacement therapy\n"
    )
    got = er._list_page(page)
    assert got["DM"] == "Widget mellitus"
    assert got["NRT"] == "Nut-replacement therapy"
    page = "VKA            Vitamin W antagonist\nVmax           Peak widget velocity\nWG             Widget gear\n"
    got = er._list_page(page)
    assert got["VKA"] == "Vitamin W antagonist" and got["Vmax"] == "Peak widget velocity"


def test_a_long_form_going_on_is_not_read_as_an_entry():
    page = (
        "COMPLETE         Complete vs. partial widgets to                  HOST-WIDGET-P-    Harmonizing widget\n"
        "                 Treat Gears After Early PCI for                                    Strategy for Gears\n"
        "                 STEMI                                                              Dose & Widget TECH\n"
        "CR               Cardiac rehabilitation                                             HR"
        "                Hazard ratio\n"
    )
    got = er._list_page(page)
    assert "STEMI" not in got


def test_a_short_form_is_not_looked_up_without_its_last_capital():
    sources = {"legends": [], "list": {}, "text": {"WD": [(1, "widget-dose")]}}
    assert er._document_longs(sources, "WDM")[0] == []
    assert er._document_longs(sources, "WDs")[0] == ["widget-dose"]


def test_dotted_joined_and_subscripted_short_forms_are_found():
    found = [x[2] for x in er.abbreviations_in("Give 5 mg b.i.d if Qp:Qs >1.5, Vmax ≥4 or A&E.")]
    assert found == ["b.i.d", "Qp:Qs", "Vmax", "A&E"]
    assert [x[2] for x in er.abbreviations_in("Give widgets i.v. daily.")] == ["i.v."]


def test_a_long_form_the_row_gives_is_not_written_again():
    sources = {"legends": [[(1, {"WDU": "widget dependency unit", "GT": "gear tension"})]]}
    sources.update(list={}, text={})
    rows, _ = er.expand(
        [
            {
                "id": "a",
                "page": 1,
                "text": "Move to the widget dependency unit (WDU-level 2) if GT falls.",
            }
        ],
        sources,
    )
    assert rows[0]["expanded"] == (
        "Move to the widget dependency unit (WDU-level 2) if gear tension (GT) falls."
    )


def test_a_small_word_does_not_open_a_long_form():
    assert er.sh_long("ALT", "normalisation and/or improvement of liver parameters") is None
    assert er.sh_long("WG", "the use of widget gears") == "widget gears"


def test_first_uses_leave_the_reference_list_out():
    plain = [
        "Body of the widget guideline by the European Society of Widget Gears (ESWG).",
        "More body.",
        "References\n1. Gear guideline of the European Society of Wheels (ESWG). 2012.",
    ]
    assert [x[1] for x in er.first_uses(plain)["ESWG"]] == ["European Society of Widget Gears"]
