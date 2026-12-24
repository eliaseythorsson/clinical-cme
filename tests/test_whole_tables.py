# SPDX-License-Identifier: MIT
"""Tables and figures of the whole-guideline pass (#824; `whole_pass/pictures.py`,
`units_check.py`): a page is transcribed before its text is read, a row reaches the reader with all
that belongs to it, and a misprint becomes no claim. Through the real commands on invented
material."""

import json

import pytest

from test_evidence import ei
from test_passage_claims import filler
from test_whole_claims import DOSE, PLAIN, batch, wc  # noqa: F401
from test_whole_run import finish, listed, run  # noqa: F401
from whole_pass import pictures, units_check

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

BODY = " ".join(["sprocketol 5 mg with food, not in lever failure;"] * 10)


# ---------------------------------------------------------------- pages that lost their table


@pytest.mark.parametrize(
    "text, lost",
    [
        ("Table 3. Doses of sprocketol by weight.\n", ["table"]),
        ("Table 3. Doses of sprocketol by weight. " + BODY, []),
        ("Figure 2. When to oil the lever. " + BODY, ["figure"]),
        ("Algorithm 1: Which widget first", ["algorithm"]),
        ("Table 3 lists the doses.\nFigure 2, below, shows the lever.", []),
        ("As said in Table 3. Oil comes first.", []),
        ("Table S4. GRADE evidence profile for question 2", []),
        ("Figure 5. Forest plot of rust", []),
    ],
)
def test_a_caption_without_its_table_or_figure_is_seen(text, lost):
    assert pictures.missing_content(text) == lost


def pages_text(run, page, text):  # noqa: F811
    """`book` for a document one page of which reads `text`."""
    pages = ["Title page.", filler(1), filler(2), ""]
    pages[page - 1] = text
    return lambda doc: pages


def test_such_a_page_is_put_on_the_list_once_and_never_again_when_judged(run):  # noqa: F811
    pages = pages_text(run, 2, "Table 1. Doses of sprocketol")
    folder = str(run.batch.folder)
    assert pictures.list_captions(str(run.folder), folder, pages) == 1
    assert pictures.list_captions(str(run.folder), folder, pages) == 0
    (row,) = pictures.wanted_pages(str(run.folder))
    assert (row["doc"], row["page"], row["worth"]) == ("D000", 2, 1)
    run.lines("pics/list.jsonl")
    run.lines("pics/leftjudged.jsonl", {"doc": "D000", "page": 2, "verdict": "no"})
    assert pictures.list_captions(str(run.folder), folder, pages) == 0


def test_the_command_reads_the_pages_from_the_index(run, capsys):  # noqa: F811
    assert run.json(capsys, "pictures-captions", "work") == {"put on the list": {"work": 0}}


# ---------------------------------------------------------------- a part waits for its pages


def test_a_part_is_read_only_after_its_tables_are_transcribed_and_checked(run, capsys):  # noqa: F811
    listed(run, 2)
    got = run.next("w1", capsys)
    assert got == "WAIT\nnot transcribed yet: D000 p. 2\n"
    run.write("pics/D000/p2.w.md", "Table 1")
    assert run.next("w1", capsys).startswith("WAIT")  # nobody has checked it
    run.write("pics/D000/p2.v.md", "Table 1")
    got = run.next("w1", capsys)
    assert "ROLE: reader" in got and "TABLES of D000-01, checked: p2.v.md" in got


def test_the_queue_names_a_picture_that_is_missing(run, capsys):  # noqa: F811
    listed(run, 2)
    (run.folder / "pics" / "D000" / "p2.jpg").unlink()
    assert "no picture: D000 p. 2" in run.next("w1", capsys)
    status = run.json(capsys, "status")
    assert status["page"] == 1 and status["free"] == 0
    assert status["parts wait for"] == ["no picture: D000 p. 2"]
    gone = run.json(capsys, "pictures-next", "--status")["pages without a picture"]
    assert gone == ["D000 p. 2"]


def test_a_part_in_review_goes_on(run, capsys):  # noqa: F811
    run.batch.to_review(PLAIN)
    listed(run, 2)
    assert "reviewer A" in run.next("w2", capsys)


def test_a_part_of_tables_waits_for_its_pictures_in_every_role(run, capsys):  # noqa: F811
    finish(run, DOSE)
    listed(run, 2)
    run.write("pics/D000/p2.v.md", "Table 1\nsprocketol: dose = 5 mg")
    run("pictures-units", "pic01")
    picture = run.folder / "pics" / "D000" / "p2.jpg"
    picture.unlink()
    assert "no picture: D000 p. 2" in run.next("w5", capsys)
    picture.write_text("a picture", encoding="utf-8")
    assert "ROLE: reader" in run.next("w5", capsys)


# ---------------------------------------------------------------- what stands on a row


TABLE = """Table 1. Sprocketol and its kin
FOR EVERY ROW: not in lever failure
- sprocketol: dose = 5 mg; contraindications = rust
- cogazole: dose = 9 mg
- note: oil comes first

Figure 1. Oil
- first: step = oil"""


def test_each_row_carries_what_the_table_says_once():
    rows = pictures.every_row(TABLE).split("\n")
    assert rows[2].endswith("contraindications = rust [every row: not in lever failure]")
    assert "[every row: not in lever failure]" in rows[3]
    assert "contraindications not transcribed" in rows[3] and rows[4] == "- note: oil comes first"
    assert rows[7] == "- first: step = oil"  # another figure


def test_the_transcribers_check_names_a_row_without_its_contraindications(run, capsys):  # noqa: F811
    run.write("pics/D000/p2.w.md", TABLE)
    assert run("pictures-check", "D000/2", "D000/3") == 1
    out = capsys.readouterr().out
    assert "D000/2 FAIL: line 4" in out and "D000/3 FAIL: not written yet" in out
    whole = TABLE.replace("dose = 9 mg", "dose = 9 mg; contraindications = none printed")
    run.write("pics/D000/p2.w.md", whole + "\n- cog: seen in 3 of 30 (40%)\n")
    assert run("pictures-check", "D000/2") == 0
    assert "LOOK AGAIN: line 9: 3 of 30 is 10.0%, not 40%" in capsys.readouterr().out
    run.write("pics/D000/p2.v.md", whole + "\n- cog: dose = as above\n")
    assert run("pictures-check", "D000/2") == 1  # the checked one is what counts


def test_a_unit_of_tables_holds_the_text_beside_them(run, capsys):  # noqa: F811
    finish(run, DOSE, PLAIN)
    listed(run, 2)
    run.write("pics/D000/p2.v.md", TABLE + "\n- cog: seen in 3 of 30 (40%)")
    assert run.json(capsys, "pictures-units", "pic01")["units"] == 1
    text = run.text("pic01/in/D000-61.txt")
    table = text.index("Table 1. Sprocketol")
    before, after = (text.index("running text of p. %d" % p) for p in (1, 3))
    assert before < table < after and "Lever rust." in text[after:]
    assert "Sprocketol 5 mg daily." in text[table:after]  # the page's own running text
    assert "[CHECK: 3 of 30 is 10.0%, not 40%]" in text
    meta = json.loads(run.text("pic01/meta.json"))["units"]["D000-61"]
    assert meta["pages"] == [2] and meta["words"] == len(text.split())
    # the pages beside it are read, not cited
    run.lines("pic01/out/D000-61.jsonl", dict(PLAIN, page=3))
    assert wc.main(["check", str(run.folder / "pic01"), "D000-61"]) == 1


# ---------------------------------------------------------------- lines that cannot be right


@pytest.mark.parametrize(
    "line, why",
    [
        ("Stop when neutrophils are below 500/mL", "per mL"),
        ("platelets <50 000 per mL", "per mL"),
        ("neutrophils 0.5 × 10^6/mL", None),
        ("5 IU/mL of red cells", None),
        ("viral load 2000 copies/mL", None),
        ("start at 5 mg/dL per day", "per day"),
        ("sodium should not rise by more than 8 mmol/L per day", None),
        ("5 mg/kg/day", None),
        ("39/1889 (2.1%)", None),
        ("39 of 1,889 = 4.1%", "2.1%"),
        ("9.8% (198/2083)", "9.5%"),
        ("sprocketol (N = 258) = 28 (10.9)", None),
        ("sprocketol (N = 258) = 28 (19.9)", "10.9%"),
        ("blood pressure 140/90 (30% of them)", None),
        ("1/3 (33%)", None),
    ],
)
def test_a_line_that_cannot_be_right_is_marked(line, why):
    got = units_check.marked(line)
    assert (why in got) if why else (got == line)
    assert units_check.marked(got) == got


def test_no_claim_takes_its_figure_from_a_marked_line_alone(run, capsys):  # noqa: F811
    row = "Table 1\n- stop: neutrophils = %s/mL\n- start: dose = 7 mg"
    claim = "In adults short of widgets, sprocketol is stopped at neutrophils under %s."
    run.write("pics/D000/p2.v.md", row % 480)
    run.batch.write("out/D000-01.jsonl", [dict(DOSE, statement=claim % 480, kind="threshold")])
    capsys.readouterr()
    assert wc.main(["check", str(run.batch.folder), "D000-01"]) == 1
    assert "480 stands only in a line that cannot be right" in capsys.readouterr().out
    # another line of the transcription gives it too
    run.write("pics/D000/p2.v.md", row % 480 + "\n- wait: below = 480 per microlitre")
    assert wc.main(["check", str(run.batch.folder), "D000-01"]) == 0
