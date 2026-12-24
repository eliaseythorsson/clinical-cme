# SPDX-License-Identifier: MIT
"""What a correction must pass (#830; `whole_pass/corrections.py`): none replaces another in
silence, none lands on another claim, each new text is compared with the old by somebody who did
not write it, a fact said already is not written again, and a signed claim is the owner's. On
invented material, through the real commands."""

import json

import pytest

from test_evidence import ei
from test_whole_claims import DOSE, PLAIN, batch, wc  # noqa: F401
from test_whole_filing import (
    BETTER,
    IN_BANK,
    bank_file,
    compare,
    file,
    fix,
    fix_file,
    in_bank,
    made_before,
    settled,
)
from whole_pass import base

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

FOOD = {"statement": BETTER}


@pytest.fixture
def dose(batch):  # noqa: F811
    settled(batch, DOSE, PLAIN)
    return batch.finals()[0]["id"]


def refusal(batch, capsys):  # noqa: F811
    capsys.readouterr()
    assert fix(batch, "--write") == 1 and not batch.rows("amend.jsonl")
    return capsys.readouterr().out


def test_two_corrections_that_differ_stop_until_a_reader_merges_them(batch, dose, capsys):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD})
    fix_file(batch, "b.jsonl", {"id": dose, "to": {"statement": IN_BANK}})
    out = refusal(batch, capsys)
    assert "corrected twice, differently (statement) in a.jsonl, b.jsonl" in out
    both = {"id": dose, "to": {"statement": IN_BANK[:-1] + ", taken with food."}}
    fix_file(batch, "c.jsonl", dict(both, merges=["a.jsonl"]))
    assert "does not name b.jsonl" in refusal(batch, capsys)
    fix_file(batch, "c.jsonl", dict(both, merges=["a.jsonl", "b.jsonl"]))
    assert fix(batch, "--write") == 0
    assert batch.rows("amend.jsonl") == [{"id": dose, "to": both["to"]}]


def test_corrections_of_different_things_stand_together(batch, dose):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD})
    fix_file(batch, "b.jsonl", {"id": dose, "to": {"point": "WID-01a"}}, by=None, compared=None)
    fix_file(batch, "c.jsonl", {"id": dose, "to": FOOD})  # the same once more
    assert fix(batch, "--write") == 0
    assert batch.rows("amend.jsonl")[0]["to"] == dict(FOOD, point="WID-01a")


def test_a_drop_and_a_rewording_of_one_claim_stop(batch, dose, capsys):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "drop": True})
    fix_file(batch, "b.jsonl", {"id": dose, "to": FOOD})
    assert "differently (drop)" in refusal(batch, capsys)


@pytest.mark.parametrize(
    "old, why",
    [
        (None, '"old" must give'),
        ("In adults", '"old" must give'),
        (PLAIN["statement"][:40], "another than the one given as old"),
    ],
)
def test_a_correction_names_its_claim_by_its_text_too(batch, dose, capsys, old, why):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD, "old": old})
    assert why in refusal(batch, capsys)


def test_a_correction_of_a_claim_that_is_not_there_is_refused(batch, dose, capsys):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": "whl-0000000000000000", "drop": True, "old": "x" * 30})
    assert "no finished claim of this batch" in refusal(batch, capsys)


def test_somebody_else_compares_each_new_text_with_the_old(batch, dose, capsys):  # noqa: F811
    fresh = dict(PLAIN, statement="Bare metal on the lever makes widget shortage less likely.")
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD}, {"new": fresh}, compared=None)
    assert '"to compare": 2' in refusal(batch, capsys)
    text = compare(batch, by="w1")
    assert "old: [dose | p. 2] " + DOSE["statement"] in text and "new: [dose | p. 2]" in text
    assert "gone from the old: started" in text and "old: none" in text
    assert "compared by its own writer" in refusal(batch, capsys)
    refusal_of = [dict(r, v="no", why="food is not on the page", by="w3") for r in answers(batch)]
    batch.write("rev/fixes.C.jsonl", refusal_of)
    assert "says no: food is not on the page" in refusal(batch, capsys)
    batch.write("rev/fixes.C.jsonl", [dict(r, by="w3") for r in answers(batch)])
    assert fix(batch, "--write") == 0
    # a text changed after it was compared is compared again
    fix_file(batch, "a.jsonl", {"id": dose, "to": {"statement": IN_BANK}}, compared=None)
    assert fix(batch, "--write") == 1


def answers(batch):  # noqa: F811
    return [dict(r, v="ok") for r in batch.rows("rev/fixes.C.jsonl")]


def test_a_writer_does_not_compare_his_own_and_names_himself(batch, dose, capsys):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD}, compared="w1")
    assert "compared by its own writer" in refusal(batch, capsys)
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD}, by=None)
    assert '"by" must say who wrote it' in refusal(batch, capsys)


def test_a_claim_said_already_is_not_written_again(batch, dose, capsys):  # noqa: F811
    again = "Sprocketol is started at 5 mg once daily in adults short of widgets."
    fix_file(batch, "a.jsonl", {"new": dict(DOSE, statement=again)})
    assert "said already: work " + dose in refusal(batch, capsys)
    # by a waiting correction
    fresh = dict(PLAIN, statement="Bare metal on the lever makes widget shortage less likely.")
    fix_file(batch, "a.jsonl", {"new": fresh})
    fix_file(batch, "b.jsonl", {"new": dict(fresh, point="WID-01a#1")})
    assert "said already: b.jsonl" in refusal(batch, capsys)
    # or by the bank
    (batch.folder.parent / "fixes" / "b.jsonl").unlink()
    held = dict(
        id="lib-1-0123456789abcdef", standing="checked", source={"title": "WS widgets 2031"}
    )
    held.update(point="WID-01a", kind="epidemiology", statement=fresh["statement"])
    bank_file(batch).write_text(json.dumps(held) + "\n", encoding="utf-8")
    assert "said already: bank lib-1-" in refusal(batch, capsys)
    bank_file(batch).write_text("", encoding="utf-8")
    assert fix(batch, "--write") == 0
    assert fix(batch, "--write") == 0  # and written once more, it is not its own double


def test_a_claim_given_anew_can_itself_be_corrected(batch, dose):  # noqa: F811
    fresh = dict(PLAIN, statement="Bare metal on the lever makes widget shortage less likely.")
    cid = base.claim_id(fresh["point"], fresh["statement"])
    better = "Bare metal on the lever makes widget shortage less likely than rust does."
    fix_file(batch, "a.jsonl", {"new": fresh})
    fix_file(batch, "b.jsonl", {"id": cid, "old": fresh["statement"], "to": {"statement": better}})
    assert fix(batch, "--write") == 0 and file(batch) == 0
    assert better in [c["statement"] for c in in_bank(batch)]


@pytest.mark.parametrize("before", [False, True])
def test_a_signed_claim_goes_on_the_owners_list(batch, dose, before):  # noqa: F811
    if before:
        made_before(batch)
    signed = dict(batch.finals()[0], standing="signed", signed="2031-01-05")
    bank_file(batch).write_text(json.dumps(signed) + "\n", encoding="utf-8")
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD, "why": "food"})
    for _ in range(2):
        assert fix(batch, "--write") == 0 and not batch.rows("amend.jsonl")
    (row,) = base.load(str(batch.folder.parent / "todo" / "owner_signed.jsonl"))
    assert (row["id"], row["to"], row["file"]) == (dose, FOOD, "a.jsonl")


def test_a_lost_claim_stands_beside_what_is_said_already(batch, dose, capsys):  # noqa: F811
    left = dict(DOSE, statement=IN_BANK, why="not settled: condition", round=3)
    other = dict(PLAIN, statement="Gears turn in winter.", why="not settled: unclear", round=3)
    batch.write("left/D000-01.3.jsonl", [left, other, dict(PLAIN, why="duplicate", round=3)])
    batch.write("r3/D000-01.jsonl", [{"statement": IN_BANK}])
    batch.write("rev/D000-01.3.A.jsonl", [{"sheet": "x"}, {"n": 1, "v": "fix", "to": FOOD}])
    batch.write("rev/D000-01.3.B.jsonl", [])
    capsys.readouterr()
    assert batch.run("lost", "--bank", batch.bank_dir) == 0
    assert json.loads(capsys.readouterr().out) == {
        "lost": 2,
        "said already": 0,
        "something close": 1,
    }
    text = (batch.folder.parent / "todo" / "lost_work.txt").read_text(encoding="utf-8")
    assert (
        "last text: " + BETTER in text and "near (work %s): %s" % (dose, DOSE["statement"]) in text
    )
    assert "nothing near it in the run" in text
