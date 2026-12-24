# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Issue #823: a library page's text made whole. The signs kept by their place in the library
folder are put back, a doubtful one is marked and refused as a cut-off, a correction printed
elsewhere stands with the page it changes, and the build names the pages where running text of
the PDF is in no passage. Every text here is invented; none is a guideline's."""

import json
import shutil
import sqlite3
import types

import pytest

from conftest import load_script
from test_evidence import ei

et = ei.text_module()
pc = load_script("passage_common")
LOST = "\ufffd"
SHA = "a" * 16


def sign(before, reads, put, after, sure=True, page=1, **more):
    line = {"sha": SHA, "page": page, "before": before, "reads": reads, "sign": put}
    return dict(line, after=after, sure=sure, how="drawn", **more)


def mend(text, *lines):
    blocks, counts, notes = et.mend_blocks([(1, None, text)], lines)
    return blocks[0][2], counts, notes


# ---------------------------------------------------------------- signs


@pytest.mark.parametrize(
    "text, line, whole",
    [
        (
            "Oil widgets of 65 teeth.",
            ("ilwidgetsof", "", "\u2265", "65teeth."),
            "of \u226565 teeth",
        ),
        (
            "Oil widgets of $ 65 teeth.",
            ("ilwidgetsof", "$", "\u2265", "65teeth."),
            "of \u2265 65 t",
        ),
        (
            "Oil widgets of > _ 65 teeth.",
            ("ilwidgetsof", ">_", "\u2265", "65teeth."),
            "of \u2265 65 t",
        ),
        ("Oil at 5 ml min1 or more.", ("Oilat5mlmin", "", "\u2212", "1ormore."), "min\u22121 or"),
        ("Oil it \ufffd now and then.", ("Oilit", LOST, "", "nowandthen."), "it now and"),
    ],
)
def test_a_sure_sign_is_put_where_the_text_around_it_stands(text, line, whole):
    done, counts, notes = mend(text, sign(*line))
    assert whole in done and counts == {"mended": 1} and notes == []


def test_a_place_that_stands_twice_changes_only_when_the_line_says_so():
    text = "Gears of 65 teeth turn. Gears of 65 teeth turn."
    line = sign("Gearsof", "", "\u2265", "65teethturn.")
    done, counts, notes = mend(text, line)
    assert done == text and counts == {"left": 1}
    assert "65teeth" in notes[0][1] and LOST in notes[0][1]
    done, counts, _ = mend(text, dict(line, times=2))
    assert done.count("\u226565") == 2 and counts == {"mended": 2}


def test_a_page_cut_otherwise_still_finds_the_place():
    """Paragraphs were gained beside it, so only the nearest words are the same."""
    line = sign("wordsofaparagraphoncehereWidgetsaged", "", "\u2265", "65areoiledatnightandmore")
    done, counts, _ = mend("New text. Widgets aged 65 are oiled at night. New text.", line)
    assert "aged \u226565 are" in done and counts == {"mended": 1}


def test_a_sign_that_is_read_already_is_left():
    done, counts, notes = mend(
        "Widgets aged \u226565 are oiled.", sign("Widgetsaged", "", "\u2265", "65areoiled.")
    )
    assert done == "Widgets aged \u226565 are oiled." and counts == {"right": 1} and not notes


def test_a_doubtful_sign_is_marked_never_guessed():
    text = "Widgets aged 65 are oiled at night."
    done, counts, notes = mend(
        text, sign("Widgetsaged", "", "\u2265", "65areoiledatni", sure=False)
    )
    assert done == "Widgets aged %s65 are oiled at night." % LOST
    assert counts == {"marked": 1} and notes == []
    # and where its place is not found, the page gets a note that marks the figure
    done, counts, notes = mend(text, sign("Gearsof", "", "\u2264", "12teeth", sure=False))
    assert done == text and counts == {"noted": 1}
    assert notes[0][0] == 1 and "%s12teeth" % LOST in notes[0][1]


def test_two_signs_of_a_page_are_put_by_the_text_as_it_was_read():
    text = "Between 5 and 9 cogs\u0020are turned daily."
    done, counts, _ = mend(
        text,
        sign("Between", "", "\u2265", "5and9cogsare"),
        sign("Between5and", "", "\u2264", "9cogsareturn"),
    )
    assert done == "Between \u22655 and \u22649 cogs are turned daily." and counts == {"mended": 2}


def test_a_row_gets_the_sign_and_keeps_its_id():
    row = [0, "p. 2", "Oil widgets of \x02 65 teeth at night.", {"id": "x:t1", "page": 2}]
    row[3]["expanded"] = "Oil widgets of \x02 65 teeth at night."
    other = [0, "p. 9", "Oil widgets by hand.", {"id": "x:t2", "page": 9}]
    line = sign("Oilwidgetsof", LOST, "\u2265", "65teethatnig", page=1)
    assert et.mend_rows([row, other], [line]) == 1
    assert row[2] == "Oil widgets of \u2265 65 teeth at night." == row[3]["expanded"]
    assert row[3]["id"] == "x:t1" and other[2] == "Oil widgets by hand."
    assert et.mend_rows([row], [dict(line, sure=False)]) == 0


AGED = ("getsthatareaged", "", "\u2265", "65yearsrestat")


@pytest.mark.parametrize(
    "text",
    [
        "Widgets that are aged 60 with rust get oil.",  # another figure behind the same words
        "Widgets that are aged 655 years rest.",
        "Widgets that are aged 65.5 years rest.",
        "Widgets that are aged 6 or older rest.",
    ],
)
def test_a_sign_is_never_put_on_another_figure(text):
    done, counts, notes = mend(text, sign(*AGED))
    assert done == text and counts == {"left": 1} and notes
    row = [0, "p. 1", text, {"id": "x:t1", "page": 1}]
    assert et.mend_rows([row], [sign(*AGED)]) == 0 and row[2] == text


def test_a_figure_before_the_sign_is_the_line_s_own_too():
    line = sign("onceatnightmin15", "", "\u2212", "1ormoreoil", page=1)
    done, counts, _ = mend("Then turn it at 215 1 or more oil.", line)
    assert "215 1 or" in done and counts == {"left": 1}


def test_a_row_gets_the_sign_only_where_its_own_figure_stands():
    text = "Widgets that are aged 65 years rest. Widgets that are aged 60 get oil."
    whole = "Widgets that are aged \u226565 years rest. Widgets that are aged 60 get oil."
    for page in (1, 2):  # the line's page, and the next one's row by its whole context
        row = [0, "p. 1", text, {"id": "x:t1", "page": page}]
        line = sign("getsthatareaged", "", "\u2265", "65yearsrest")
        assert et.mend_rows([row], [line]) == 1 and row[2] == whole
    # by a shorter context, a place that stands more than once in the row changes nothing
    twice = "Widgets that are aged 65 years. Widgets that are aged 65 years."
    row = [0, "p. 1", twice, {"id": "x:t1", "page": 1}]
    assert et.mend_rows([row], [sign(*AGED)]) == 0
    # and a row of the page beside it gets nothing by one
    row = [0, "p. 2", "Widgets that are aged 65 years.", {"id": "x:t1", "page": 2}]
    assert et.mend_rows([row], [sign(*AGED)]) == 0
    # but a mark misread there is mended by it
    row[2] = "Widgets that are aged > _ 65 years."
    assert et.mend_rows([row], [sign("getsthatareaged", ">_", "\u2265", "65yearsrestat")]) == 1
    assert row[2] == "Widgets that are aged \u2265 65 years."


def test_a_misread_mark_is_mended_by_a_shorter_context_with_its_whole_figure():
    line = sign("getsthatareaged", ">_", "\u2265", "65b.p.m.")
    done, counts, _ = mend("Hubs that are aged > _ 65 beats.", line)
    assert "aged \u2265 65 beats" in done and counts == {"mended": 1}
    for text in ("Hubs that are aged > _ 60 beats.", "Hubs that are aged 65 beats."):
        assert mend(text, line)[0] == text


def test_a_removed_mark_alone_in_its_paragraph_moves_no_other():
    blocks = [
        (1, "H1", "Cogs are oiled weekly."),
        (1, "H2", "X"),
        (1, "H3", "Widgets aged 65 are rested."),
        (1, "H4", "The last paragraph stands."),
    ]
    lines = [
        sign("oiledweekly.", "X", "", "Widgetsaged6"),
        sign("Widgetsaged", "", "\u2265", "65arerested."),
    ]
    done, counts, _ = et.mend_blocks(blocks, lines)
    assert done == [
        blocks[0],
        (1, "H3", "Widgets aged \u226565 are rested."),
        blocks[3],
    ]
    assert counts == {"mended": 2}


def test_overlapping_lines_are_counted_and_only_one_is_done():
    text = "Widgets that are aged #$ 65 years rest."
    longer = sign("getsthatareaged", "#$", "\u2265", "65yearsrest.")
    shorter = sign("getsthatareaged#", "$", "\u2212", "65yearsrest.")
    beside = sign("getsthatareaged#$", "", "\u2212", "65yearsrest.")
    for lines in ([longer, shorter, beside], [beside, shorter, longer]):
        done, counts, _ = mend(text, *lines)
        assert done == "Widgets that are aged \u2265 65 years rest."
        assert counts == {"mended": 1, "overlapped": 2}


def test_lines_that_differ_on_one_place_put_no_sign():
    text = "Widgets that are aged 65 years rest."
    one, other = (sign("getsthatareaged", "", s, "65yearsrest.") for s in "\u2265<")
    done, counts, notes = mend(text, one, other)
    assert done == text and counts == {"clashed": 2}
    assert "perhaps \u2265" in notes[0][1] and "perhaps <" in notes[0][1]
    row = [0, "p. 1", text, {"id": "x:t1", "page": 1}]
    assert et.mend_rows([row], [one, other]) == 1 and "aged %s65" % LOST in row[2]


def test_a_doubtful_sign_is_marked_in_a_row_too():
    row = [0, "p. 1", "Widgets that are aged 65 years rest.", {"id": "x:t1", "page": 1}]
    line = sign("getsthatareaged", "", "\u2265", "65yearsrest.", sure=False)
    assert et.mend_rows([row], [line]) == 1
    assert row[2] == "Widgets that are aged %s65 years rest." % LOST and row[3]["id"] == "x:t1"
    assert et.mend_rows([row], [line]) == 0  # once
    word = sign("getsthatareaged", "", "\u2265", "yearsofrest.", sure=False)  # no figure: no limit
    row = [0, "p. 1", "Widgets that are aged years of rest.", {"id": "x:t1", "page": 1}]
    assert et.mend_rows([row], [word]) == 0


def test_a_faulty_line_is_counted_by_its_number_never_by_its_words(tmp_path):
    good = sign("Widgetsaged", "", "\u2265", "65are")
    (tmp_path / "_signs.jsonl").write_text(
        '%s\n{"sha": "secret words"}\nnot json\n%s\n'
        % (json.dumps(good), json.dumps({"sha": SHA, "surveyed": 1})),
        encoding="utf-8",
    )
    kept, problems = et.kept_lines(str(tmp_path))
    assert kept["signs"] == {SHA: [good]} and kept["surveyed"] == {SHA}
    assert [p.split(" is ")[0] for p in problems] == ["_signs.jsonl line 2", "_signs.jsonl line 3"]
    assert "secret" not in "".join(problems)


@pytest.mark.parametrize(
    "statement, refused",
    [
        ("Widgets are oiled from at least 65 teeth.", ["65"]),
        ("Widgets of 65 teeth or more are oiled.", ["65"]),
        ("Gears \u2265 12 are weighed.", []),  # the page shows that sign elsewhere
        ("Widgets have 65 teeth.", []),  # no cut-off
        ("Cogs over 7 are cleaned.", []),
    ],
)
def test_no_cut_off_is_written_from_a_doubtful_sign(statement, refused):
    page = "Widgets of %s65 teeth. Gears %s 12, that is \u226512. Cogs over 7." % (LOST, LOST)
    assert pc.doubtful_cutoffs(statement, page) == refused


def test_a_bullet_before_a_figure_and_another_limit_s_sign_do_not_mislead():
    page = "%s 5 Gears. Rest the stalled widget from 5 to 7 days." % LOST
    assert pc.doubtful_cutoffs("Rest a stalled widget from 5 to 7 days.", page) == []
    page = "Hubs \u2265 65 teeth are weighed. " + "Then wait. " * 20
    page += "Stalled widgets with %s65 teeth are oiled." % LOST
    assert pc.doubtful_cutoffs("Stalled widgets of at least 65 teeth are oiled.", page) == ["65"]
    assert pc.doubtful_cutoffs("Hubs of at least 65 teeth are weighed.", page) == []


# ---------------------------------------------------------------- corrections

BODY = [
    (1, None, "Widgets are oiled at night by two workers."),
    (2, None, "Table 1. Oil by the size of the widget. Small 5 ml, large 10 ml."),
    (3, "4 Gears", "Gears are weighed as in Table 1 and Table 2."),
    (4, None, "Statement 7 Weigh each gear."),
]


def notice(text, page=5):
    return BODY + [(page, None, text)]


def test_a_correction_stands_with_the_page_it_changes():
    said = (
        "Corrigendum to the guideline on widgets. In Table 1 the oil for a large widget should "
        "read 1 ml, not 10 ml. Statement 7 now reads: weigh each gear twice."
    )
    out, told = et.correction_passages(notice(said), [])
    assert [(p, loc) for p, loc, _ in out] == [
        (2, "p. 2 \u00b7 Correction printed on p. 5"),
        (4, "p. 4 \u00b7 Correction printed on p. 5"),
    ]
    assert "1 ml, not 10 ml" in out[0][2] and "twice" in out[1][2]
    assert told == {"shown": [[2, 5], [4, 5]]}


def test_a_page_number_the_journal_printed_is_the_pdf_s():
    pages = ["%d\nWidgets are oiled.\n" % (860 + n) for n in range(1, 6)]
    said = "Erratum. The article gave a wrong dose on page 863: read 1 ml."
    out, _ = et.correction_passages(notice(said), [], pages)
    assert [p for p, _, _ in out] == [3]


def test_a_notice_that_names_no_page_is_listed_and_a_reference_is_none():
    out, told = et.correction_passages(
        notice("Correction notice This article has been corrected."), []
    )
    assert out == [] and told == {"unplaced": [5]}
    for text in (
        "Cogman A. Oiling. J Widgets 2019;3:4. Erratum in: J Widgets 2020;4:5.",
        "Correction: 1 ml for each 5 turns above the goal.",  # a table's column
        "The fault was corrected after a day.",
    ):
        assert et.correction_passages(notice(text), []) == ([], {})


def test_a_notice_under_the_bare_heading_is_listed():
    said = "Cogman A, Gear B. Widget guidelines. J Widgets 2015;70:1-54. Reference 7 is wrong."
    for blocks in (
        notice("Correction " + said),
        BODY + [(5, "Correction", said)],
        BODY + [(5, None, "Correction"), (5, None, said)],
    ):
        assert et.correction_passages(blocks, []) == ([], {"unplaced": [5]})
    for text in (
        "Correction of the wrong oil by the guideline.",
        "Correction factor wrong in the guideline.",
        "Correction Phase 5 ml Gear 10 ml, study of the widget guideline.",  # a table's cell
    ):
        assert et.correction_passages(notice(text), []) == ([], {})


def test_a_person_s_lines_on_a_notice_stand_for_it():
    lines = [
        {"sha": SHA, "from_page": 5, "page": 3, "what": "Gears are weighed twice."},
        {"sha": SHA, "from_page": 5, "page": None, "what": "A name."},
    ]
    out, told = et.correction_passages(
        notice("Corrigendum to the guideline. Table 1 is wrong."), lines
    )
    assert [p for p, _, _ in out] == [3] and told == {"shown": [[3, 5]]}


# ---------------------------------------------------------------- missing text

PROSE = (
    "Widgets that stall at night are oiled by two workers before the count begins and are then "
    "weighed again in the morning by the same workers with the same scales."
)


def missing(page, kept):
    return et.missing_text(et.raw_blocks([page], ei.join_hyphens), [(1, k) for k in kept])


def test_running_text_in_no_passage_is_named_with_its_page():
    assert missing(PROSE, []) and missing(PROSE, [PROSE]) == {}
    # its first line alone, which was taken for a heading
    first, rest = PROSE[:60], PROSE[60:]
    assert list(missing(first + "\n" + rest, [rest])) == [1]


def test_what_is_no_running_text_is_not_named():
    entries = " ".join(
        "%d. Cogman A, Gear B. Oiling of the stalled widget at night. J Widgets 2019;%d:38-39."
        % (n, n)
        for n in range(1, 9)
    )
    assert missing(entries, []) == {}
    assert (
        missing("Widget 5 ml Gear 10 ml Cog 15 ml Axle 20 ml Hub 25 ml Rim 30 ml Nut 5 ml", [])
        == {}
    )
    # printed twice, indexed once
    pages = et.raw_blocks([PROSE, "x", "y", PROSE])
    assert et.missing_text(pages, [(1, PROSE)]) == {}


# ---------------------------------------------------------------- the build


def stand_in(pages):
    def run(cmd, **kw):
        return types.SimpleNamespace(returncode=0, stdout="\f".join(pages).encode(), stderr=b"")

    return run


PAGES = [
    "Widgets aged 65 are oiled at night by two workers.\n",
    "Table 1. Oil by the size of the widget: small ones get five drops.\n",
    PROSE + "\n",
    "Corrigendum to the guideline on widgets. In Table 1 read six drops.\n",
]


def library(tmp_path, *signs):
    folder = tmp_path / "library"
    (folder / "_rows").mkdir(parents=True)
    (folder / "WIDGET 2031.pdf").write_bytes(b"%PDF-1.4 made up")
    sha = ei.file_sha(str(folder / "WIDGET 2031.pdf"))
    (folder / "_rows" / "_signs.jsonl").write_text(
        "".join(json.dumps(dict(s, sha=sha)) + "\n" for s in signs), encoding="utf-8"
    )
    return folder


def test_the_build_mends_a_document_and_says_so_without_its_words(tmp_path):
    folder = library(
        tmp_path,
        sign("Widgetsaged", "", "\u2265", "65areoiled"),
        sign("Gearsof", "", "\u2264", "12teeth", sure=False, page=3),
        {"surveyed": 1},
    )
    header, lines = ei.build_library(str(folder), "2031-01-01", stand_in(PAGES), rows=None)
    said = [(loc, text) for _, loc, text in lines]
    assert said[0] == ("p. 1", "Widgets aged \u226565 are oiled at night by two workers.")
    assert said[2][0] == "p. 2 \u00b7 Correction printed on p. 4" and "six drops" in said[2][1]
    assert said[4][0] == "p. 3 \u00b7 " + et.SIGNS_NOTE
    told = ei.summary(header, lines, "library.jsonl.gz", b"")["text"]
    assert told["signs"] == {"mended": 1, "noted": 1}
    assert told["corrections"] == [{"document": "WIDGET 2031.pdf", "pages": [[2, 4]]}]
    assert told["missing"] == [] and told["unsurveyed"] == 0
    assert "oiled" not in json.dumps(told)


def test_a_note_on_signs_answers_no_search_and_a_correction_does(tmp_path):
    if not ei.has_fts5():
        return
    folder = library(tmp_path, sign("Gearsof", "", "\u2264", "12teeth", sure=False, page=3))
    header, lines = ei.build_library(str(folder), "2031-01-01", stand_in(PAGES), rows=None)
    ei.write_db(str(tmp_path / "library.db"), header, lines)
    db = sqlite3.connect(str(tmp_path / "library.db"))
    ask = "select p.locator from passages_fts f join passages p on p.id = f.rowid where passages_fts match ?"
    assert db.execute(ask, ("cut",)).fetchall() == []
    assert ("p. 2 \u00b7 Correction printed on p. 4",) in db.execute(ask, ("drops",)).fetchall()
    db.close()


def test_changed_signs_rebuild_the_library(tmp_path):
    folder = library(tmp_path)
    before = ei.library_fingerprint(str(folder))
    (folder / "_rows" / "_corrections.jsonl").write_text("{}\n", encoding="utf-8")
    after = ei.library_fingerprint(str(folder))
    (folder / "_rows" / "_signs.jsonl").write_text("{}\n", encoding="utf-8")
    assert len({before, after, ei.library_fingerprint(str(folder))}) == 3


def test_without_the_module_beside_it_the_build_goes_on(tmp_path, monkeypatch):
    folder = library(tmp_path, sign("Widgetsaged", "", "\u2265", "65areoiled"))
    monkeypatch.setattr(ei, "text_module", lambda: None)
    header, lines = ei.build_library(str(folder), "2031-01-01", stand_in(PAGES), rows=None)
    assert lines[0][2].startswith("Widgets aged 65")
    assert "evidence_text.py" in ei.summary(header, lines, "x", b"")["text_note"]


def test_the_build_s_module_is_the_file_beside_it():
    assert et.KEPT_FILES == ei.TEXT_KEPT and shutil.os.path.basename(et.__file__) == ei.TEXT_FILE
