# SPDX-License-Identifier: MIT
"""Filing and corrections of the whole-guideline pass (#822; `whole_pass/filing.py`, `fixes.py`),
through the real commands on invented material: no fact is lost because the bank changed after its
pairs were judged, and no correction skips the check that a new claim passes."""

import io
import json
import os
import shutil

import pytest

from test_evidence import ei
from test_whole_claims import DOSE, PLAIN, URL, batch, wc  # noqa: F401
from whole_pass import base, filing, fixes

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

IN_BANK = "In adults short of widgets, start sprocketol at 5 mg once daily."
BETTER = "In adults short of widgets, start sprocketol with 5 mg once daily, taken with food."


def bank_file(batch):  # noqa: F811
    return batch.bank_dir / "claims" / "WID" / "WID-01a.jsonl"


def in_bank(batch):  # noqa: F811
    return base.load(str(bank_file(batch)))


def settled(batch, *lines):  # noqa: F811
    batch.to_review(*lines)
    ok = [{"n": i, "v": "ok"} for i in range(1, len(lines) + 1)]
    for which in "AB":
        batch.votes(1, which, *ok)
    assert batch.settle(1) == 0


def judged_against_the_bank(batch, tmp_path):  # noqa: F811
    """A settled dose whose twin the bank holds, judged the same; (its id, a copy of the bank)."""
    old = {"id": "lib-1-0123456789abcdef", "point": "WID-01a#1", "statement": IN_BANK}
    old.update(kind="dose", source={"title": "WS widgets 2031"}, standing="checked")
    bank_file(batch).write_text(json.dumps(old) + "\n", encoding="utf-8")
    settled(batch, DOSE)
    assert batch.run("twins", "--bank", batch.bank_dir) == 1
    text = (batch.folder / "sheets" / "D000.T.txt").read_text(encoding="utf-8")
    code = text.split("sheet ")[1].split()[0]
    batch.write("rev/D000.T.jsonl", [{"sheet": code}, {"p": 1, "v": "same", "keep": "bank"}])
    assert batch.run("twins", "--bank", batch.bank_dir) == 0
    then = tmp_path / "bank_then"
    shutil.copytree(batch.bank_dir, then)
    return batch.finals()[0]["id"], then


def judge(batch, *rows):  # noqa: F811
    batch.run("twins", "--bank", batch.bank_dir)
    text = (batch.folder / "sheets" / "D000.T.txt").read_text(encoding="utf-8")
    batch.write("rev/D000.T.jsonl", [{"sheet": text.split("sheet ")[1].split()[0]}, *rows])


def file(batch, *more):  # noqa: F811
    return batch.run("file", "--bank", batch.bank_dir, "--date", "2031-02-01", *more)


def test_a_claim_the_bank_holds_is_left_out(batch, tmp_path):  # noqa: F811
    cid, _ = judged_against_the_bank(batch, tmp_path)
    assert file(batch) == 0
    assert cid not in [c["id"] for c in in_bank(batch)]


def one_more_in_the_bank(batch):  # noqa: F811
    more = dict(in_bank(batch)[0], id="lib-1-0000000000000000", statement=IN_BANK[:-1] + " daily.")
    with open(bank_file(batch), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(more) + "\n")


def test_judged_pairs_are_read_against_the_bank_as_it_was(batch, tmp_path):  # noqa: F811
    cid, then = judged_against_the_bank(batch, tmp_path)
    one_more_in_the_bank(batch)
    assert file(batch) == 1  # the pairs are others now
    assert file(batch, "--judged-on", then) == 0
    assert cid not in [c["id"] for c in in_bank(batch)]


def test_run_json_can_name_that_bank(batch, tmp_path):  # noqa: F811
    judged_against_the_bank(batch, tmp_path)
    one_more_in_the_bank(batch)
    assert file(batch) == 1
    (tmp_path / "run.json").write_text(json.dumps({"judged_on": "bank_then"}), encoding="utf-8")
    assert file(batch) == 0


def test_a_twin_that_is_not_in_the_bank_takes_no_fact_with_it(batch, tmp_path, capsys):  # noqa: F811
    cid, then = judged_against_the_bank(batch, tmp_path)
    bank_file(batch).write_text("", encoding="utf-8")
    capsys.readouterr()
    assert file(batch, "--judged-on", then) == 0
    assert json.loads(capsys.readouterr().out)["filed"]["twin not in the bank"] == 1
    assert [c["id"] for c in in_bank(batch)] == [cid]


def test_only_the_twin_it_was_judged_the_same_as_can_hold_a_fact(batch, tmp_path):  # noqa: F811
    # another close claim of the bank, judged a different fact, does not stand in for the twin (#810)
    base_row = {"point": "WID-01a#1", "kind": "dose", "standing": "checked"}
    base_row["source"] = {"title": "WS widgets 2031"}
    same = dict(base_row, id="lib-1-aaaaaaaaaaaaaaaa", statement=IN_BANK)
    two = dict(base_row, id="lib-1-bbbbbbbbbbbbbbbb", statement=IN_BANK.replace("5 mg", "50 mg"))
    bank_file(batch).write_text(json.dumps(same) + "\n" + json.dumps(two) + "\n", encoding="utf-8")
    settled(batch, DOSE)
    judge(batch, {"p": 1, "v": "same", "keep": "bank"}, {"p": 2, "v": "two"})
    then = tmp_path / "bank_then"
    shutil.copytree(batch.bank_dir, then)
    bank_file(batch).write_text(json.dumps(two) + "\n", encoding="utf-8")
    assert file(batch, "--judged-on", then) == 0
    assert batch.finals()[0]["id"] in [c["id"] for c in in_bank(batch)]


@pytest.mark.parametrize(
    "out, same, in_bank, stay",
    [
        ("ab", "a>b b>c", "", "ab"),  # a chain that ends in one that stands
        ("ab", "a>b b>O", "", "a"),  # its end is not there: the last claim comes back, and says it
        ("ab", "a>b b>O", "O", "ab"),
        ("ab", "a>O b>O", "", ""),  # each may hold another part of what O said
        ("a", "a>O a>P", "P", "a"),
        ("a", "a>a", "", ""),  # written alike in two units: a claim gives way to no copy of itself
        ("ab", "a>b b>a", "", "b"),
    ],
)
def test_what_is_left_out_is_said_by_one_that_stands(out, same, in_bank, stay):
    pairs = [x.split(">") for x in same.split()]
    pairs = [({"id": g}, {"id": s}, "bank" if s.isupper() else "b") for g, s in pairs]
    assert filing.left_out(set(out), pairs, set(in_bank)) == (set(stay), set(out) - set(stay))


def test_a_batchs_own_bank_goes_before_the_runs(batch, tmp_path):  # noqa: F811
    _, then = judged_against_the_bank(batch, tmp_path)
    one_more_in_the_bank(batch)
    shutil.copytree(then, batch.folder / "bank")
    (tmp_path / "run.json").write_text(json.dumps({"judged_on": "bank"}), encoding="utf-8")
    assert file(batch) == 0
    args = ["file-all", str(tmp_path), "work", "--date", "2031-02-01", "--bank"]
    assert wc.main(args + [str(batch.bank_dir), "--judged-on", str(batch.bank_dir)]) == 0


def test_text_batches_are_filed_before_picture_batches(batch, tmp_path, capsys):  # noqa: F811
    settled(batch, PLAIN)
    shutil.copytree(batch.folder, tmp_path / "pic01")
    shutil.copytree(batch.folder, tmp_path / "b01")
    args = ("--bank", str(batch.bank_dir), "--date", "2031-02-01")
    capsys.readouterr()

    assert wc.main(["file-all", str(tmp_path), "pic01", "b01", *args]) == 0
    rows = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert [r["batch"] for r in rows] == ["b01", "pic01"]
    assert [r["filed"].get("claims", 0) for r in rows] == [1, 0]


# ---------------------------------------------------------------- corrections


def fix_file(batch, name, *rows, **more):  # noqa: F811
    """Corrections with all that a line must give; `more` changes that, None leaves it out."""
    folder = batch.folder.parent / "fixes"
    folder.mkdir(exist_ok=True)
    texts = {c["id"]: c["statement"] for c in batch.finals()}
    told = {"batch": "work", "unit": batch.unit, "by": "w1", "compared": "w2"}
    rows = [dict(dict(told, old=texts.get(r.get("id"), "")[:40], **more), **r) for r in rows]
    rows = [{k: v for k, v in r.items() if v is not None} for r in rows]
    text = "".join(json.dumps(r) + "\n" for r in rows)
    (folder / name).write_text(text, encoding="utf-8")


def fix(batch, *more):  # noqa: F811
    return batch.run("fixes", "--bank", batch.bank_dir, *more, bp=True, index=True)


def compare(batch, v="ok", by="w3"):  # noqa: F811
    """Everything on the comparison sheet judged by one reader."""
    text = (batch.folder / "sheets" / "fixes.C.txt").read_text(encoding="utf-8")
    heads = [x[4:].split(" | ") for x in text.splitlines() if x.startswith("=== ")]
    rows = [{"id": h[0], "text": h[2].split()[1], "v": v, "by": by} for h in heads]
    batch.write("rev/fixes.C.jsonl", rows)
    return text


def test_corrections_reach_the_bank_and_only_when_written(batch):  # noqa: F811
    settled(batch, DOSE, PLAIN)
    dose, plain = batch.finals()
    fresh = dict(PLAIN, statement="Bare metal on the lever makes widget shortage less likely.")
    fix_file(
        batch,
        "a.jsonl",
        {"id": dose["id"], "to": {"statement": BETTER}},
        {"id": plain["id"], "drop": True},
        {"new": fresh},
        {"batch": "another", "id": "whl-0000000000000000", "drop": True},
    )
    assert fix(batch) == 0 and not batch.rows("amend.jsonl")
    assert fix(batch, "--write") == 0 and file(batch) == 0
    assert sorted(c["statement"] for c in in_bank(batch)) == sorted([BETTER, fresh["statement"]])


@pytest.mark.parametrize(
    "to",
    [
        {"statement": DOSE["statement"][:-1] + " or so" * 90 + "."},
        {"statement": "Lever stock is ordered in spring after the inventory of the store room."},
        {"point": "WID-09z"},
        {"page": 9},
    ],
)
def test_a_correction_that_breaks_a_rule_is_refused_and_nothing_written(batch, capsys, to):  # noqa: F811
    settled(batch, DOSE)
    cid = batch.finals()[0]["id"]
    fix_file(batch, "a.jsonl", {"id": cid, "to": to})
    assert fix(batch, "--write") == 1
    assert "REFUSED " + cid in capsys.readouterr().out
    assert not batch.rows("amend.jsonl")
    assert base.load(str(batch.folder.parent / "todo" / "refused_work.jsonl"))[0]["id"] == cid


def made_before(batch):  # noqa: F811
    """The batch as one made before the rules of #830 and #829."""
    path = batch.folder / "meta.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    del meta["rules"]
    path.write_text(json.dumps(meta), encoding="utf-8")


def test_two_files_that_reword_one_claim_are_named(batch, capsys):  # noqa: F811
    settled(batch, DOSE)
    made_before(batch)  # a finished batch stays as it was corrected
    cid = batch.finals()[0]["id"]
    fix_file(batch, "a.jsonl", {"id": cid, "to": {"statement": BETTER}})
    fix_file(batch, "b.jsonl", {"id": cid, "to": {"statement": IN_BANK}})
    assert fix(batch) == 0
    assert "OVERWRITTEN %s: a.jsonl by b.jsonl" % cid in capsys.readouterr().out


def test_a_moved_page_takes_its_own_papers_address(batch):  # noqa: F811
    settled(batch, PLAIN)
    path = batch.folder / "meta.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    meta["docs"]["D000"]["parts"] = [
        {"from_page": 1, "url": URL},
        {"from_page": 2, "url": URL + "/2"},
    ]
    path.write_text(json.dumps(meta), encoding="utf-8")
    cid = batch.finals()[0]["id"]
    fix_file(batch, "a.jsonl", {"id": cid, "to": {"page": 2}})
    assert fix(batch, "--write") == 0
    (row,) = batch.rows("amend.jsonl")
    assert row["to"] == {"locator": "p. 2", "url": URL + "/2"}


def test_the_claim_that_stays_takes_over_the_strength_of_its_twin(batch):  # noqa: F811
    other = "In adults short of widgets, start sprocketol at 5 mg once daily (class I)."
    settled(batch, DOSE, dict(DOSE, statement=other))
    batch.run("twins", "--bank", batch.bank_dir)
    text = (batch.folder / "sheets" / "D000.T.txt").read_text(encoding="utf-8")
    code = text.split("sheet ")[1].split()[0]
    batch.write("rev/D000.T.jsonl", [{"sheet": code}, {"p": 1, "v": "same", "keep": "a"}])
    assert fix(batch, "--write") == 0 and not batch.rows("amend.jsonl")  # the judge sees to it
    made_before(batch)
    assert fix(batch, "--write") == 0
    (row,) = batch.rows("amend.jsonl")
    assert row["to"]["statement"] == DOSE["statement"][:-1] + " (class I)."
    batch.write("rev/D000.T.jsonl", [{"sheet": "0" * 12}, {"p": 1, "v": "same", "keep": "a"}])
    assert fix(batch, "--write") == 0 and not batch.rows("amend.jsonl")  # judged on other pairs


def test_a_claim_once_dropped_stays_dropped(batch, capsys):  # noqa: F811
    # a placing move is written from sheets made before the drop, and its file sorts last (#810)
    settled(batch, DOSE, PLAIN)
    dose = batch.finals()[0]["id"]
    fix_file(batch, "audit.jsonl", {"id": dose, "drop": True})
    fix_file(batch, "zplace_p1.jsonl", {"id": dose, "to": {"point": "WID-01a"}})
    assert fix(batch, "--write") == 0
    assert "DROPPED BEFORE " + dose in capsys.readouterr().out
    assert file(batch) == 0 and dose not in [c["id"] for c in in_bank(batch)]


def test_a_correction_a_second_reader_said_no_to_is_not_made(batch):  # noqa: F811
    settled(batch, DOSE)
    fix_file(batch, "a.jsonl", {"id": batch.finals()[0]["id"], "drop": True, "v": "no"})
    assert fix(batch, "--write") == 0 and not batch.rows("amend.jsonl")


def test_a_fact_whose_twin_is_dropped_later_is_named_and_can_come_back(batch, capsys):  # noqa: F811
    settled(batch, DOSE, dict(DOSE, statement=IN_BANK))
    judge(batch, {"p": 1, "v": "same", "keep": "a"})
    kept, gone = (c["id"] for c in batch.finals())
    fix_file(batch, "a.jsonl", {"id": kept, "drop": True})
    assert fix(batch) == 0
    assert "TWIN GONE %s: dropped, and %s was left out" % (kept, gone) in capsys.readouterr().out
    fix_file(batch, "b.jsonl", {"id": gone, "keep": True})
    assert fix(batch, "--write") == 0 and "TWIN GONE" not in capsys.readouterr().out
    assert file(batch) == 0 and [c["id"] for c in in_bank(batch)] == [gone]


@pytest.mark.parametrize(
    "a, b",
    [
        ({"statement": DOSE["statement"][:-1] + " (class II)."}, {}),
        ({}, {"kind": "threshold"}),
    ],
)
def test_no_strength_is_copied_over_another_or_across_kinds(batch, a, b):  # noqa: F811
    other = "In adults short of widgets, start sprocketol at 5 mg once daily (class I)."
    settled(batch, dict(DOSE, **a), dict(DOSE, statement=other, **b))
    judge(batch, {"p": 1, "v": "same", "keep": "a"})
    assert fix(batch, "--write") == 0 and not batch.rows("amend.jsonl")


# ---------------------------------------------------------------- lines found by their text


@pytest.fixture
def pipe(batch, monkeypatch):  # noqa: F811
    def run(name, *edits):
        text = "".join(json.dumps(e) + "\n" for e in edits)
        monkeypatch.setattr(fixes.sys, "stdin", io.StringIO(text))

        return wc.main(["mend", str(batch.folder / name)])

    return run


def test_a_line_is_mended_by_its_old_text(batch, pipe):  # noqa: F811
    batch.write("out/x.jsonl", [DOSE, PLAIN])
    edit = {"old": DOSE["statement"][:40], "new": BETTER}
    assert pipe("out/x.jsonl", edit) == 0
    assert [r["statement"] for r in batch.rows("out/x.jsonl")] == [BETTER, PLAIN["statement"]]
    batch.write("rev/x.jsonl", [{"n": 1, "v": "fix", "to": {"statement": DOSE["statement"]}}])
    assert pipe("rev/x.jsonl", dict(edit, to={"kind": "threshold"})) == 0
    assert batch.rows("rev/x.jsonl")[0]["to"] == {"statement": BETTER, "kind": "threshold"}


@pytest.mark.parametrize(
    "old", ["In adults", "No line of the file begins like this at all", DOSE["statement"]]
)
def test_nothing_is_mended_where_the_line_is_not_certain(batch, pipe, old):  # noqa: F811
    batch.write("out/x.jsonl", [DOSE, dict(DOSE, page=3), PLAIN])
    good = {"old": PLAIN["statement"][:40], "new": BETTER}
    before = batch.rows("out/x.jsonl")
    assert pipe("out/x.jsonl", good, {"old": old, "new": BETTER}) == 1
    assert batch.rows("out/x.jsonl") == before


def test_a_verdict_changed_after_its_round_closed_is_named(batch, capsys):  # noqa: F811

    settled(batch, DOSE)
    run = str(batch.folder.parent)
    assert wc.main(["late", run, "work"]) == 0
    batch.votes(1, "B", {"n": 1, "v": "fix", "why": "condition", "to": {"statement": BETTER}})
    path = batch.folder / "rev" / "D000-01.1.B.jsonl"
    later = (batch.folder / "log" / "D000-01.1.jsonl").stat().st_mtime + 60
    os.utime(str(path), (later, later))
    capsys.readouterr()
    assert wc.main(["late", run, "work"]) == 1
    got = json.loads(capsys.readouterr().out)
    assert (got["reviewer"], got["n"], got["id"]) == ("B", 1, batch.finals()[0]["id"])
