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


def refusal_of_more(batch, capsys):  # noqa: F811
    """What `fixes` says once more corrections have come after it had written."""
    was = batch.rows("amend.jsonl")
    capsys.readouterr()
    assert fix(batch, "--write") == 1 and batch.rows("amend.jsonl") == was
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
    assert batch.rows("amend.jsonl") == [{"id": dose, "to": both["to"], "agreed": ["w2"]}]
    assert "MERGED %s: statement of a.jsonl set aside" % dose in capsys.readouterr().out
    fix_file(batch, "d.jsonl", dict(both, merges=["a.jsonl", "b.jsonl", "c.jsonl"]))
    assert "two lines merge" in refusal_of_more(batch, capsys)


MERGED = {"statement": IN_BANK[:-1] + ", taken with food."}


@pytest.mark.parametrize(
    "a, b, field, value",
    [
        ({"page": 3}, {"page": 1}, "page", 2),
        ({"kind": "threshold"}, {"kind": "recommendation"}, "kind", "dose"),
        ({"point": "WID-01a"}, {"point": "WID-01a#1"}, "point", "WID-01a"),
    ],
)
def test_a_merged_line_decides_everything_the_others_disagree_in(  # noqa: F811
    batch,  # noqa: F811
    dose,
    capsys,
    a,
    b,
    field,
    value,
):
    fix_file(batch, "a.jsonl", {"id": dose, "to": dict(a, statement=BETTER)})
    fix_file(batch, "b.jsonl", {"id": dose, "to": dict(b, statement=IN_BANK)})
    merged = {"id": dose, "to": MERGED, "merges": ["a.jsonl", "b.jsonl"]}
    fix_file(batch, "c.jsonl", merged)
    assert "does not decide what the others disagree in: " + field in refusal(batch, capsys)
    fix_file(batch, "c.jsonl", dict(merged, to=dict(MERGED, **{field: value})))
    assert fix(batch, "--write") == 0
    now = dict(batch.finals()[0], **batch.rows("amend.jsonl")[0]["to"])
    assert now["locator" if field == "page" else field] == ("p. 2" if field == "page" else value)


def test_a_drop_is_undone_only_by_a_merged_line_that_says_so(batch, dose, capsys):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "drop": True})
    fix_file(batch, "b.jsonl", {"id": dose, "to": {"page": 3}})
    merged = {"id": dose, "to": {"page": 3}, "merges": ["a.jsonl", "b.jsonl"]}
    fix_file(batch, "c.jsonl", merged)
    assert "disagree in: drop" in refusal(batch, capsys)
    fix_file(batch, "c.jsonl", dict(merged, drop=False))
    assert fix(batch, "--write") == 0
    assert "MERGED %s: drop of a.jsonl set aside" % dose in capsys.readouterr().out
    assert batch.rows("amend.jsonl")[0]["to"]["locator"] == "p. 3"


def test_a_merged_line_names_what_was_added_to_a_file_later(batch, dose, capsys):  # noqa: F811
    first = {"id": dose, "to": {"statement": MERGED["statement"]}}
    fix_file(batch, "a.jsonl", first)
    fix_file(batch, "c.jsonl", dict(first, merges=["a.jsonl"]))
    assert fix(batch, "--write") == 0 and "MERGED" not in capsys.readouterr().out
    fix_file(batch, "a.jsonl", first, {"id": dose, "to": FOOD})
    assert fix(batch, "--write") == 0
    assert "MERGED %s: statement of a.jsonl set aside" % dose in capsys.readouterr().out


def test_a_claim_that_was_to_stay_beside_its_twin_stays_through_a_merge(batch, dose):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "keep": True})
    fix_file(batch, "b.jsonl", {"id": dose, "to": MERGED, "merges": ["a.jsonl"]})
    assert fix(batch, "--write") == 0
    assert batch.rows("amend.jsonl")[0]["keep"] is True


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


def test_a_correction_never_finds_its_claim_by_its_own_new_text(batch, dose, capsys):  # noqa: F811
    # meant for the dose, with the id of the other claim
    plain = batch.finals()[1]["id"]
    line = {"id": plain, "old": DOSE["statement"][:40], "to": dict(FOOD, kind="dose", page=2)}
    line["to"]["statement"] = DOSE["statement"][:-1] + ", with food."
    fix_file(batch, "a.jsonl", line)
    assert "another than the one given as old" in refusal(batch, capsys)
    fix_file(batch, "b.jsonl", line)  # nor by that of another line that has no better ground
    assert "another than the one given as old" in refusal(batch, capsys)


def test_a_correction_may_build_on_another(batch, dose):  # noqa: F811
    on_top = {"id": dose, "old": BETTER[:60], "to": MERGED, "merges": ["b.jsonl"]}
    fix_file(batch, "a.jsonl", on_top)
    fix_file(batch, "b.jsonl", {"id": dose, "to": FOOD})
    assert fix(batch, "--write") == 0
    assert batch.rows("amend.jsonl")[0]["to"] == MERGED


@pytest.mark.parametrize(
    "to, why",
    [
        ({"standing": "signed", "signed": "2031-01-01"}, "not signed, standing"),
        ({"url": "https://example.org/x"}, "not url"),
        ({"locator": "p. 3"}, "not locator"),
        ({"page": "3"}, "page must be a page number"),
    ],
)
def test_a_correction_changes_nothing_but_text_point_page_and_kind(batch, dose, capsys, to, why):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "to": to})
    assert why in refusal(batch, capsys)


def test_a_line_whose_batch_does_not_exist_is_named(batch, dose, capsys):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD, "batch": "wrok"})
    fix(batch)
    assert "NO SUCH BATCH wrok (a.jsonl, 1 lines)" in capsys.readouterr().out
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD})
    fix(batch)
    assert "NO SUCH BATCH" not in capsys.readouterr().out


def test_a_batch_is_not_filed_while_a_correction_waits(batch, dose, capsys):  # noqa: F811
    assert file(batch) == 0  # it has none
    bank_file(batch).write_text("", encoding="utf-8")
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD})
    assert file(batch) == 1 and "has not applied" in capsys.readouterr().out
    assert fix(batch, "--write") == 0
    fix_file(batch, "b.jsonl", {"id": dose, "to": {"statement": IN_BANK}})
    assert fix(batch, "--write") == 1
    assert file(batch) == 1 and not in_bank(batch)
    for name in "ab":  # nor while one that was taken back still stands in amend.jsonl
        (batch.folder.parent / "fixes" / (name + ".jsonl")).unlink()
    assert file(batch) == 1 and not in_bank(batch)
    made_before(batch)  # those finished before are filed as they were
    assert file(batch) == 0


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


WIDER = {"statement": DOSE["statement"].replace("adults", "adults and children")}
MOVED = {"page": 3}


def agreed(batch):  # noqa: F811
    return [r.get("agreed") for r in batch.rows("amend.jsonl")]


@pytest.mark.parametrize("files", ["ab", "ba"])
@pytest.mark.parametrize("compared", ["w6", "w1"])
def test_a_page_compared_vouches_for_no_new_text(batch, dose, capsys, files, compared):  # noqa: F811
    text, page = files
    fix_file(batch, text + ".jsonl", {"id": dose, "to": WIDER}, by="w1", compared=None)
    fix_file(batch, page + ".jsonl", {"id": dose, "to": MOVED}, by="w5", compared=compared)
    assert '"to compare": 1' in refusal(batch, capsys)
    assert "written by w1, w5" in compare(batch, by="w1")
    assert "compared by its own writer" in refusal(batch, capsys)
    compare(batch, by="w5")
    assert "compared by its own writer" in refusal(batch, capsys)
    compare(batch, by="w7")
    assert fix(batch, "--write") == 0
    assert agreed(batch) == [["w7"]]  # not w6, who saw a page number


def test_each_part_compared_lets_the_whole_pass_and_nobody_agrees_with_it(batch, dose):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "to": WIDER}, by="w1", compared="w2")
    fix_file(batch, "b.jsonl", {"id": dose, "to": MOVED}, by="w5", compared="w6")
    assert fix(batch, "--write") == 0
    assert agreed(batch) == [None]


@pytest.mark.parametrize("compared, page, n", [("w2", None, 1), ("w2", "w6", 0)])
def test_only_who_read_the_final_text_is_filed_as_a_reading(batch, dose, compared, page, n):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD}, by="w1", compared=compared)
    if page:
        fix_file(batch, "b.jsonl", {"id": dose, "to": MOVED}, by="w5", compared=page)
    assert fix(batch, "--write") == 0 and file(batch) == 0
    path = batch.bank_dir / "readings" / "WID" / "WID-01a.jsonl"
    assert len([r for r in base.load(str(path)) if r["claim"] == dose]) == n


def test_who_agreed_goes_when_the_text_changes(batch, dose):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD})
    assert fix(batch, "--write") == 0 and agreed(batch) == [["w2"]]
    fix_file(batch, "a.jsonl", {"id": dose, "to": {"statement": IN_BANK}}, compared=None)
    fix(batch)
    compare(batch, by="w4")
    assert fix(batch, "--write") == 0 and agreed(batch) == [["w4"]]
    fix_file(batch, "a.jsonl", {"id": dose, "to": {"kind": "threshold"}}, compared=None)
    assert fix(batch, "--write") == 1  # another kind is compared too


def test_who_compared_a_claim_given_anew_agreed_with_it_until_it_is_corrected(batch, dose):  # noqa: F811
    fresh = dict(PLAIN, statement="Bare metal on the lever makes widget shortage less likely.")
    cid = base.claim_id(fresh["point"], fresh["statement"])
    fix_file(batch, "a.jsonl", {"new": fresh})
    assert fix(batch, "--write") == 0 and agreed(batch) == [["w2"]]
    change = {"id": cid, "old": fresh["statement"], "to": {"page": 2}}
    fix_file(batch, "b.jsonl", change, by="w5", compared="w1")  # w1 wrote the words
    assert fix(batch, "--write") == 1
    fix_file(batch, "b.jsonl", change, by="w5", compared="w6")
    assert fix(batch, "--write") == 0 and agreed(batch) == [["w6"]]


def test_a_no_on_the_sheet_goes_before_what_a_line_says(batch, dose, capsys):  # noqa: F811
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD}, compared=None)
    fix(batch)
    compare(batch, v="no")
    fix_file(batch, "a.jsonl", {"id": dose, "to": FOOD})
    assert "says no" in refusal(batch, capsys)


def test_drops_and_moves_to_another_point_carry_no_agreement(batch, dose):  # noqa: F811
    plain = batch.finals()[1]["id"]
    fix_file(
        batch, "a.jsonl", {"id": dose, "drop": True}, {"id": plain, "to": {"point": "WID-01a#1"}}
    )
    assert fix(batch, "--write") == 0 and agreed(batch) == [None, None]


def test_a_claim_said_already_is_not_written_again(batch, dose, capsys):  # noqa: F811
    again = "Sprocketol is started at 5 mg once daily in adults short of widgets."
    fix_file(batch, "a.jsonl", {"new": dict(DOSE, statement=again)})
    assert "said already: work " + dose in refusal(batch, capsys)
    # by a waiting correction
    fresh = dict(PLAIN, statement="Bare metal on the lever makes widget shortage less likely.")
    fix_file(batch, "a.jsonl", {"new": fresh})
    fix_file(batch, "b.jsonl", {"new": dict(fresh, point="WID-01a#1")})
    out = refusal(batch, capsys)
    assert "said already: b.jsonl" in out and "one of the two lines must go" in out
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


@pytest.mark.parametrize("standing", ["signed", "contested"])
@pytest.mark.parametrize("before", [False, True])
def test_a_signed_claim_goes_on_the_owners_list(batch, dose, before, standing):  # noqa: F811
    if before:
        made_before(batch)
    signed = dict(batch.finals()[0], standing=standing, signed="2031-01-05")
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
