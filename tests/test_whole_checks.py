# SPDX-License-Identifier: MIT
"""The checks of the whole-guideline pass before an agent reads (#828; `whole_pass/lint.py`,
`checker.py`): a failure can be acted on without counting lines, and a script's doubt is a note
that stops nothing. Through the real commands on invented material."""

import json
import sqlite3

import pytest

from test_evidence import ei
from test_whole_claims import DOSE, PLAIN, batch  # noqa: F401
from test_whole_filing import bank_file, fix, fix_file, settled
from whole_pass import base, checker, lint

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

ELSEWHERE = dict(DOSE, statement="In adults short of widgets, sprocketol is stopped after 60 days.")


def test_a_failure_names_the_claim_the_words_and_the_page(batch, capsys):  # noqa: F811
    batch.units()
    copied = "Remember that pulley wear is graded by the depth of grooves along the outer rim."
    assert batch.read(DOSE, dict(DOSE, statement=copied)) == 1
    (line,) = [x for x in capsys.readouterr().out.splitlines() if "FAIL" in x]
    assert 'line 2 "Remember that pulley wear is graded by t..." p. 2 FAIL' in line
    assert '"pulley wear is graded by the depth of grooves along the outer rim"' in line
    assert "from p. 2 of the guideline" in line or "from p. 3 of the guideline" in line


def test_a_figure_with_its_interval_is_one_word():
    one = checker.own_words("a ratio of 0.80 (95% CI 0.70 to 0.91) for jams")
    assert one == checker.own_words("a ratio of 0·80, 95% confidence interval 0·70-0·91 for jams")
    assert len(one) == 6
    assert one != checker.own_words("a ratio of 0.80 (95% CI 0.70 to 0.92) for jams")
    assert "80" not in one and checker.own_words("5 to 10 days") == ["5", "to", "10", "days"]


@pytest.mark.parametrize(
    "statement, fails",
    [
        ("Rust doubled jams: ratio 2.00 (95% CI 1.50 to 2.60), whatever the lever.", False),
        ("In the trial rust doubled jams in brass levers, ratio 2.00 (95% CI 1.50 to 2.60).", True),
    ],
)
def test_an_interval_alone_is_no_copied_sentence(batch, tmp_path, statement, fails):  # noqa: F811

    page = "In the trial rust doubled jams in brass levers, ratio 2.00 (95% CI 1.50 to 2.60)."
    db = sqlite3.connect(batch.index_dir + "/library.db")
    db.execute("update passages set text=? where locator='p. 2'", (page,))
    db.commit()
    db.close()
    batch.units()
    line = dict(DOSE, statement=statement, kind="trial_result")
    assert batch.read(line) == (1 if fails else 0)


def test_a_copied_run_over_the_end_of_a_page_is_found(batch, capsys):  # noqa: F811
    batch.units()
    of = checker.checkers(str(batch.folder), batch.index_dir, "2031-01-01")("D000")
    end = " ".join(checker.own_words(of.lib.pages(0)[1])[-4:])
    begin = " ".join(checker.own_words(of.lib.pages(0)[2])[:4])
    assert of.shared("D000", end + " " + begin) == [(end + " " + begin, 2)]


def test_a_doubt_of_a_script_is_a_note_with_the_page_that_holds_the_figure(batch, capsys):  # noqa: F811
    (batch.folder.parent / "pics" / "D000").mkdir(parents=True)
    page = batch.folder.parent / "pics" / "D000" / "p3.v.md"
    page.write_text("duration = 60 days", encoding="utf-8")
    batch.units()
    vague = "In adults short of widgets, sprocketol is stopped when rust is seen."
    assert batch.read(ELSEWHERE, dict(DOSE, statement=vague, kind="threshold")) == 0
    out = capsys.readouterr().out
    assert "note: 60 is not on p. 2; it stands on p. 3." in out
    assert "names no figure" in out and len(batch.rows("r1/D000-01.jsonl")) == 2
    page.unlink()
    batch.read(ELSEWHERE)
    assert "60 is not on p. 2; it stands nowhere in the document." in capsys.readouterr().out


def test_the_question_stands_beside_each_claim_under_a_point(batch, capsys):  # noqa: F811
    batch.to_review(DOSE, PLAIN)
    out = capsys.readouterr().out
    asked = out.index("WID-01a#1 Which dose of sprocketol to start")
    assert out.index('"In adults short of widgets, sprocketol i..."', asked) > asked
    assert "Rust on the lever" not in out[asked:]  # it stands under no point
    sheet = (batch.folder / "sheets" / "D000-01.1.A.txt").read_text(encoding="utf-8")
    assert sheet.count("the point asks: Which dose of sprocketol to start") == 1


def test_a_reviewers_own_claims_are_looked_at_too(batch, capsys):  # noqa: F811
    batch.to_review(DOSE)
    batch.votes(1, "A", {"n": 1, "v": "ok"}, {"new": ELSEWHERE})
    args = ("--round", 1, "--reviewer", "A", batch.unit)
    capsys.readouterr()
    assert batch.run("verdicts", *args, bp=True, index=True) == 0
    assert (
        '"In adults short of widgets, sprocketol i...": 60 is not on p. 2'
        in capsys.readouterr().out
    )
    long = dict(ELSEWHERE, page=9)
    batch.votes(1, "A", {"n": 1, "v": "ok"}, {"new": long})
    assert batch.run("verdicts", *args, bp=True, index=True) == 1
    assert 'added fact 1 "In adults short of widgets' in capsys.readouterr().out


def test_corrections_and_filing_look_again(batch, capsys):  # noqa: F811
    settled(batch, DOSE)
    cid = batch.finals()[0]["id"]
    fix_file(batch, "a.jsonl", {"id": cid, "to": {"statement": ELSEWHERE["statement"]}})
    capsys.readouterr()
    assert fix(batch, "--write") == 0
    assert "NOTE %s: 60 is not on p. 2" % cid in capsys.readouterr().out
    assert batch.file() == 0 and len(base.load(str(bank_file(batch)))) == 1
    assert json.loads(capsys.readouterr().out)["filed"]["with a note"] == 1
    assert batch.rows("filed/D000.notes.jsonl")[0]["id"] == cid


class NoPages:
    def of(self, doc):
        return {2: {"5"}}


@pytest.mark.parametrize(
    "statement, kind, hit",
    [
        ("Follow WS 4711 and give 5 mg.", "dose", None),  # a figure of the guideline's name
        ("Give 5 mg since 2031.", "dose", None),  # a year
        ("Give 50 mg.", "dose", "number"),
        ("Give 8 mg.", "dose", "number"),  # one digit, with a unit
        ("Give 8 to 5 mg.", "dose", "number"),
        ("Give 5 mg by route 8.", "dose", None),
        ("Act from 8% rust.", "threshold", "number"),
        ("Give 2000 mg.", "dose", "number"),  # with a unit it is no year
        ("Offer it for two weeks.", "recommendation", "amount"),
        ("Offer 3 drops.", "recommendation", "amount"),
        ("Give 50 mg.", "epidemiology", None),
        ("Offer it for 7 days.", "recommendation", "amount"),
        ("Offer it when 7% are rusty.", "recommendation", None),
        ("Check the lever yearly.", "threshold", None),
        ("Act from stage II rust.", "threshold", None),
        ("Act when rust is seen.", "threshold", "no_figure"),
    ],
)
def test_what_each_check_names(statement, kind, hit):
    claim = {
        "statement": statement,
        "kind": kind,
        "locator": "p. 2",
        "source": {"title": "WS 4711"},
    }
    assert [n for n, _, _ in lint.notes("D000", claim, NoPages())] == ([hit] if hit else [])


@pytest.mark.parametrize(
    "text, figures",
    [
        ("for fourteen days", {"14"}),
        ("twenty-five or forty units", {"25", "40"}),
        ("two hundred, sixteen thousand", {"200", "16000"}),
        ("2.50 and 3.0 mg", {"2.5", "3"}),
        ("10-20 000", {"10", "10000", "20000"}),
    ],
)
def test_figures_are_read_in_one_form(text, figures):
    assert lint.figures(text) == figures


def test_a_page_is_read_both_ways_where_a_space_may_join_or_part():
    assert lint.on_page("Table 2 100 mg") == {"2", "100", "2100"}


def test_only_the_page_itself_counts_as_the_page(tmp_path):
    (tmp_path / "b01" / "in").mkdir(parents=True)
    text = "---- PDF p. 2\nGive 5 mg.\n-- recommendations of p. 2 as read by the index\n* 60 mg\n"
    text += "---- PDF p. 3\nGive 7 mg.\n---- NOTICES ON THESE PAGES\n- p. 3: 80 mg\n"
    (tmp_path / "b01" / "in" / "D000-01.txt").write_text(text, encoding="utf-8")
    assert lint.Pages(str(tmp_path)).of("D000") == {2: {"5"}, 3: {"7"}}


def test_one_figure_gets_one_note(batch):  # noqa: F811
    batch.units()
    of = checker.checkers(str(batch.folder), batch.index_dir, "2031-01-01")("D000")
    found = {}
    for kind in ("recommendation", "background"):
        claim = {"statement": "Offer sprocketol 30 mg.", "kind": kind, "locator": "p. 2"}
        found[kind] = of.notes("D000-01", claim)
    assert ["dose or a threshold" in x for x in found["recommendation"]] == [True]
    assert ["dose or a threshold" in x for x in found["background"]] == [True]


COPIED = "Remember that pulley wear is graded by the depth of grooves along the outer rim."


def test_only_the_writers_own_check_repeats_the_guidelines_words(batch, capsys):  # noqa: F811
    words = "pulley wear is graded by the depth"
    batch.to_review(DOSE)
    cid = batch.rows("r1/D000-01.jsonl")[0]["id"]
    batch.votes(1, "A", {"n": 1, "v": "fix", "why": "figure", "to": {"statement": COPIED}})
    batch.votes(1, "B", {"n": 1, "v": "ok"})
    capsys.readouterr()
    args = ("--round", 1, "--reviewer", "A", batch.unit)
    assert batch.run("verdicts", *args, bp=True, index=True) == 1
    assert words in capsys.readouterr().out
    assert batch.run("settle", "--round", 1, bp=True, index=True) == 1
    out = capsys.readouterr().out
    assert words not in out and "Remember" not in out
    assert "A: 1 %s p. 2: eight words in a row from p." % cid in out


def test_a_refused_correction_keeps_the_guidelines_words_in_the_run(batch, capsys):  # noqa: F811
    words = "pulley wear is graded by the depth"
    settled(batch, DOSE)
    cid = batch.finals()[0]["id"]
    new = dict(DOSE, statement=COPIED)
    out, kept = "", []
    refused = str(batch.folder.parent / "todo" / ("refused_%s.jsonl" % batch.folder.name))
    # one after the other: together the second is refused for saying what the first does (#830)
    for row in ({"id": cid, "to": {"statement": COPIED}}, {"new": new}):
        fix_file(batch, "a.jsonl", row)
        capsys.readouterr()
        assert fix(batch, "--write") == 1
        out += capsys.readouterr().out
        kept += base.load(refused)
    assert words not in out
    assert "REFUSED %s p. 2: eight words in a row from p." % cid in out
    assert "REFUSED a new claim of D000-01 p. 2: eight" in out
    assert len(kept) == 2 and all(words in " ".join(r["why"]) for r in kept)
