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
from whole_pass import alike, conflicts, twins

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
        ("above 30 mg", "above 30", []),  # a unit left out is not another one
        ("5 mg, at most 20 mg", "5 mg, at most 40 mg", ["value: 20 and 40 mg"]),
        ("5 mg, at most 20 mg", "5 mg", []),  # one says more, not otherwise
    ],
)
def test_one_limit_given_in_two_ways_is_found(a, b, differ):
    assert conflicts.may_conflict(LIMIT % a, LIMIT % b) == differ


@pytest.mark.parametrize(
    "a, b, differ",
    [
        ("at most 1 g", "at most 500 mg", ["value: 1 g and 500 mg"]),
        ("within 3 months", "within 12 weeks", ["value: 3 month and 12 week"]),
        ("above 2 L", "above 1500 mL", ["value: 2 l and 1500 ml"]),
        ("10 to 14 days", "2-3 weeks", ["value: 10-14 day and 2-3 week"]),
        ("5 mg, at most 0.02 g", "5 mg, at most 40 mg", ["value: 0.02 g and 40 mg"]),
        ("at least 1 g", "above 1000 mg", ["sign at 1 g"]),
        ("2000 mg", "2 µg", ["value: 2000 mg and 2 µg"]),
        ("5 mg for 5 days", "5 mg for 5 weeks", ["value: 5 day and 5 week"]),
        # one amount in two units
        ("1 g", "1,000 mg", []),
        ("1 g or 250 mg", "1000 mg or 0.25 g", []),
        ("0.5 mg", "500 micrograms", []),
        ("1.5 L", "1500 ml", []),
        ("1 to 2 weeks", "7-14 days", []),
        ("within 48 hours", "within 2 days", []),
        ("above 60 min", "above 1 hour", []),
        ("12 months", "1 year", []),
        ("90 days", "3 months", []),
        ("52 weeks", "1 year", []),
        ("at least 1 g (1000 mg)", "at least 1 g", []),
        # no family holds both units, or one says more
        ("1 g", "30 days", []),
        ("7 g/dl", "80 g/l", []),
        ("5 mg/kg", "1 g", []),
        ("1 g, at most 3000 mg", "1000 mg", []),
        ("1.2.3 g", "500 mg", []),
        ("1.2.3 to 5 g", "500 mg", []),
    ],
)
def test_units_of_one_family_are_turned_into_each_other_first(a, b, differ):
    assert conflicts.may_conflict(LIMIT % a, LIMIT % b) == differ
    assert bool(conflicts.may_conflict(LIMIT % b, LIMIT % a)) == bool(differ)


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
    code = {"sheet": run.text("conflict/k/01.txt").splitlines()[0].split("sheet ")[1]}
    run.lines("conflict/k/01.jsonl", code, *([dict(row, p=1)] if row else []))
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


def test_an_answer_holds_only_for_the_sheet_it_was_given_on(run, capsys):  # noqa: F811
    lever = "Gearapril is halved when the lever score is %s."
    texts = [LIMIT % "at least 30", LIMIT % "above 30", lever % "at least 8", lever % "above 9"]
    run.batch.to_review(*[dict(DOSE, kind="threshold", statement=t) for t in texts])
    for which in "AB":
        run.batch.votes(1, which, *[{"n": n, "v": "ok"} for n in range(1, 5)])
    run("advance", "--once")
    run("conflicts", "work", "--set", "k")
    first = run.text("conflict/k/01.txt")
    assert "2. value: 8 and 9" in first
    answers = [{"p": n, "v": "agree", "why": "one is the target"} for n in (1, 2)]
    code = {"sheet": first.splitlines()[0].split("sheet ")[1]}
    run.lines("conflict/k/01.jsonl", code, *answers)
    assert run("conflicts-check", "--set", "k") == 0
    # the first pair is mended and the set made anew: the second pair is now the first
    ids = [c["id"] for c in run.batch.finals()]
    run.batch.write("amend.jsonl", [{"id": ids[1], "to": {"statement": texts[0]}}])
    run("conflicts", "work", "--set", "k")
    assert "1. value: 8 and 9" in run.text("conflict/k/01.txt")
    run.lines("conflict/k/01.jsonl", code, answers[0])
    capsys.readouterr()
    assert run("conflicts-check", "--set", "k") == 1
    assert "the code of this sheet" in capsys.readouterr().out
    run.lines("conflict/k/01.jsonl", answers[0])
    assert run("conflicts-check", "--set", "k") == 1


def test_what_a_correction_says_is_read_as_a_reader_merged_it(pair, capsys):
    still, mended = LIMIT % "above 30 in winter", LIMIT % "30 or more"
    told = {"batch": "work", "unit": "D000-01", "id": pair.ids[1]}
    pair.lines("fixes/b.jsonl", dict(told, to={"statement": still}))
    merges = ["b.jsonl", "conflict_k_01.jsonl"]
    pair.lines("fixes/a.jsonl", dict(told, to={"statement": mended}, merges=merges))
    assert answer(pair, capsys, {"v": "misread"}, None, still) == "0 failing\n"
    pair.lines("fixes/a.jsonl", dict(told, drop=True))
    assert answer(pair, capsys, {"v": "misread"}, None, still) == "0 failing\n"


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
    two = "%s was commoner with widgolol and sprocketstatin than with placebo."
    assert not twins.only_names_shared(two % "Rust", two % "Creaking")  # no list yet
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


@pytest.mark.parametrize(
    "kept, gone, less",
    [
        ("(class I)", "(class IIb)", ["strength"]),
        ("(class IIb)", "(class 2b, level B)", []),
        ("(strong recommendation)", "(class I)", []),  # graded in another way
        ("(conditional)", "(weak)", []),
        ("(strong)", "(weak)", ["strength"]),
        ("(1A)", "(2C)", ["strength"]),
        ("in class III obesity", "in class III obesity (strong)", ["strength"]),
        ("", "in class III obesity", []),
        ("", "in NYHA class II", []),
    ],
)
def test_another_strength_is_a_missing_one(kept, gone, less):
    assert alike.lacks("Give sprocketol %s." % kept, "Give sprocketol %s." % gone) == less


def test_a_batch_finished_before_keeps_its_verdicts_on_pairs(batch):  # noqa: F811
    settled(batch, dict(DOSE, statement=NOBODY), dict(DOSE, statement=STRONG))
    made_before(batch)
    judge(batch, {"p": 1, "v": "same", "keep": "a"})
    assert file(batch) == 0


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
