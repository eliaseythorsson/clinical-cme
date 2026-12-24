# SPDX-License-Identifier: MIT
"""Claims that conflict, and twins that are none (#829; `whole_pass/conflicts.py`, `twins.py`): one
limit given in two ways is found and answered for, rows of a table that share only their drugs are
no pair, and no fact is left out for a claim that says less or is not there. Made-up pairs."""

import json

import pytest

from test_evidence import ei
from test_whole_claims import DOSE, batch, wc  # noqa: F401
from test_whole_filing import IN_BANK, bank_file, file, in_bank, judge, made_before, settled
from test_whole_run import finish, run  # noqa: F401
from whole_pass import conflicts, twins

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

LIMIT = "Sprocketol is stopped when the widget count is %s."


@pytest.mark.parametrize(
    "text, found",
    [
        ("at least 30 mg", {("≥", "30", "mg")}),
        ("30 mg or more", {("≥", "30", "mg")}),
        (">30mg", {(">", "30", "mg")}),
        ("below 1,500 mL/day", {("<", "1500", "ml")}),
        ("5 to 10 days", {("=", "5-10", "day")}),
        ("within 12 months", {("≤", "12", "month")}),
        ("6·5%", {("=", "6.5", "%")}),
        ("the 2019 edition; phase-2 trials", set()),
    ],
)
def test_measures_are_read_whatever_way_they_are_printed(text, found):
    assert conflicts.measures(text) == found


@pytest.mark.parametrize(
    "a, b, differ",
    [
        ("at least 30", "above 30", ["sign at 30"]),
        ("30 or more", "≥30", []),
        ("above 30%", "above 40%", ["value: 30 and 40 %"]),
        ("above 30 mg", "above 30 µg", ["unit of 30: mg and µg"]),
    ],
)
def test_one_limit_given_in_two_ways_is_found(a, b, differ):
    assert conflicts.may_conflict(LIMIT % a, LIMIT % b) == differ


def test_another_drug_or_another_subject_is_no_conflict():
    limit = "%s is stopped when the widget count is above %s."
    assert not conflicts.may_conflict(limit % ("Widgolol", 30), limit % ("Sprocketstatin", 40))
    assert conflicts.may_conflict(limit % ("Widgolol", 30), limit % ("Widgolol", 40))
    assert not conflicts.may_conflict(LIMIT % "above 30", "Gears need 40 drops of oil each winter.")


@pytest.fixture
def pair(run, capsys):  # noqa: F811
    lines = [
        dict(DOSE, kind="threshold", statement=LIMIT % "at least 30"),
        dict(DOSE, kind="threshold", statement=LIMIT % "above 30", page=3),
    ]
    run.batch.to_review(*lines)
    for which in "AB":
        run.batch.votes(1, which, *[{"n": n, "v": "ok"} for n in (1, 2)])
    run("advance", "--once")
    assert run.json(capsys, "conflicts", "work", "--set", "k") == {
        "sheets": 1,
        "documents": 1,
        "pairs": 1,
    }
    run.ids = [c["id"] for c in run.batch.finals()]
    return run


def answer(run, capsys, row, *texts):  # noqa: F811
    """The check of one answer, with new texts for the two claims."""
    run.lines("conflict/k/01.jsonl", *([dict(row, p=1)] if row else []))
    fixes = [
        {"batch": "work", "unit": "D000-01", "id": cid, "to": {"statement": t}}
        for cid, t in zip(run.ids, texts)
        if t
    ]
    run.lines("fixes/conflict_k_01.jsonl", *fixes)
    capsys.readouterr()
    code = run("conflicts-check", "--set", "k")
    out = capsys.readouterr().out
    assert code == (0 if out == "0 failing\n" else 1)
    return out


def test_a_sheet_shows_both_claims_with_their_pages(pair, capsys):
    text = pair.text("conflict/k/01.txt")
    assert "1. sign at 30" in text and "p. 2 [threshold]" in text and "p. 3 [threshold]" in text
    assert "no answer to 1" in answer(pair, capsys, None)
    assert "v must be one of" in answer(pair, capsys, {"v": "both"})


def test_a_misreading_is_mended_before_it_is_answered(pair, capsys):
    assert "no correction of either" in answer(pair, capsys, {"v": "misread"})
    still = LIMIT % "above 30 in winter"
    assert "they still differ" in answer(pair, capsys, {"v": "misread"}, None, still)
    assert answer(pair, capsys, {"v": "misread"}, None, LIMIT % "30 or more") == "0 failing\n"


def test_two_situations_are_named_in_the_claims(pair, capsys):
    said = {"v": "situations", "a": "in men", "b": "in women"}
    assert "name its situation" in answer(pair, capsys, said)
    texts = LIMIT % "at least 30 in men", LIMIT % "above 30 in women"
    assert answer(pair, capsys, said, *texts) == "0 failing\n"
    alike = dict(said, a="sprocketol", b="sprocketol")
    assert "the same situation" in answer(pair, capsys, alike, *texts)


def test_a_guideline_that_disagrees_with_itself_is_told_in_both_claims(pair, capsys):
    a = LIMIT % "at least 30 (its table: above 30)"
    b = LIMIT % "above 30 in the table (at least 30 in the text)"
    assert "claim b does not say" in answer(pair, capsys, {"v": "guideline"}, a)
    assert answer(pair, capsys, {"v": "guideline"}, a, b) == "0 failing\n"


def test_two_that_agree_need_a_reason(pair, capsys):
    assert "why do they agree" in answer(pair, capsys, {"v": "agree"})
    assert answer(pair, capsys, {"v": "agree", "why": "one is the target"}) == "0 failing\n"


# ---------------------------------------------------------------- twins

ROW = "%s was commoner with widgolol, sprocketstatin and gearapril than with placebo."


def test_rows_of_a_table_that_share_only_their_drugs_are_no_pair(batch):  # noqa: F811
    assert twins.only_names_shared(ROW % "Rust", ROW % "Creaking")
    assert not twins.only_names_shared(ROW % "Rust", ROW % "Rust in winter")
    settled(batch, *[dict(DOSE, statement=ROW % x) for x in ("Rust", "Creaking")])
    assert batch.run("twins", "--bank", batch.bank_dir) == 0
    # a batch finished before keeps the pairs it was judged on: none may become unfileable
    made_before(batch)
    assert batch.run("twins", "--bank", batch.bank_dir) == 1


STRONG = "In adults short of widgets, start sprocketol at 5 mg once daily (class I)."
NOBODY = "When short of widgets, start sprocketol at 5 mg once daily."


@pytest.mark.parametrize(
    "kept, gone, why",
    [
        (DOSE["statement"], STRONG, "strength"),
        (NOBODY, IN_BANK, "adult"),
        (NOBODY, STRONG, "strength and adult"),
    ],
)
def test_the_twin_that_stays_names_the_patients_and_the_strength(batch, capsys, kept, gone, why):  # noqa: F811
    settled(batch, dict(DOSE, statement=kept), dict(DOSE, statement=gone))
    judge(batch, {"p": 1, "v": "same", "keep": "a"})
    capsys.readouterr()
    assert file(batch) == 1
    assert "the one kept lacks the other's " + why in capsys.readouterr().out
    judge(batch, {"p": 1, "v": "same", "keep": "b"})
    assert file(batch) == 0 and [c["statement"] for c in in_bank(batch)] == [gone]


def test_where_each_has_something_both_stay(batch):  # noqa: F811
    strong = NOBODY[:-1] + " (class I)."
    settled(batch, dict(DOSE, statement=IN_BANK), dict(DOSE, statement=strong))
    for keep in "ab":
        judge(batch, {"p": 1, "v": "same", "keep": keep})
        assert file(batch) == 1
    judge(batch, {"p": 1, "v": "two"})
    assert file(batch) == 0 and len(in_bank(batch)) == 2


def test_a_claim_set_aside_for_one_the_bank_has_lost_is_named(batch, tmp_path, capsys):  # noqa: F811
    held = {"id": "lib-1-0123456789abcdef", "point": "WID-01a#1", "kind": "dose"}
    held.update(statement=DOSE["statement"], source={"title": "WS widgets 2031"})
    bank_file(batch).write_text(json.dumps(dict(held, standing="checked")) + "\n", encoding="utf-8")
    other = dict(DOSE, statement="Rust on the lever is wiped off once a week.", kind="threshold")
    batch.to_review(other, DOSE)
    for which in "AB":
        batch.votes(1, which, {"n": 1, "v": "ok"})
    assert batch.settle(1) == 0
    assert batch.rows("dups/D000.jsonl")[0]["for"] == held["id"]
    capsys.readouterr()
    assert file(batch) == 0
    assert "set aside" not in capsys.readouterr().out
    bank_file(batch).write_text("", encoding="utf-8")
    assert file(batch) == 0
    assert '"set aside for a claim not in the bank": 1' in capsys.readouterr().out
    assert [r["statement"] for r in batch.rows("filed/D000.jsonl")] == [DOSE["statement"]]
