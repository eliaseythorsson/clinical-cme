# SPDX-License-Identifier: MIT
"""Issues #517, #546 and #561: `passage_editions.py`, the successors on record, the points
written again after a lapse, and the newer editions to confirm (moved from
tests/test_passage_claims.py with the functions).
Every text here is generated in a guideline's shape ("widgets", "sprockets", "gizmos"); none is
a guideline's."""

import json
import os
import subprocess
import sys

import pytest

from conftest import load_script
from test_evidence import ei
from test_passage_claims import (  # noqa: F401 - pytestmark: the same skip
    NEW_SRC,
    NEW_WS,
    OLD_SRC,
    OLD_WS,
    WS_DECISION,
    claim,
    filler,
    lapsed_bank,
    make_library,
    pc,
    pytestmark,
    ws_pages,
)

pe = load_script("passage_editions")


def bank_claim(cid, title, kind="recommendation", standing="checked"):
    return {"id": cid, "point": "ID-01a#1", "kind": kind, "standing": standing, "source": title}


def test_a_family_is_the_tag_without_its_years_and_update_words():
    assert pe.tag_family("Widget Society gears 2019") == ("widget society gears", 2019)
    assert pe.tag_family("Widget-Society gears 2019, focused update 2025") == (
        "widget society gears",
        2025,
    )
    assert pe.tag_family("WS NG12 2015, updated 2026") == ("ws ng12", 2026)
    assert pe.tag_family("WS NG42") == ("ws ng42", None)


def test_a_bank_source_with_a_later_edition_in_the_library_is_listed_to_confirm():
    tags = [
        "Widget Society gears 2025",  # replaced the 2019 file
        "Widget Society levers 2020",
        "Widget Society levers 2024",  # both editions kept
        "Widget Society pulleys 2021",  # current, no other edition
        "Widget Society springs 2018",  # older than the bank's: never a successor
        "WS NG42 2026",
    ]
    claims = [
        bank_claim("a", "Widget Society gears 2019"),
        bank_claim("b", "widget society GEARS 2019", kind="threshold"),
        bank_claim("c", "Widget Society gears 2019", kind="trial_result"),  # never lapses
        bank_claim("d", "Widget Society levers 2020"),
        bank_claim("e", "Widget Society pulleys 2021"),
        bank_claim("f", "Widget Society springs 2022"),
        bank_claim("g", "WS NG42"),
        bank_claim("h", {"title": "Widget Society cogs 2020"}, standing="lapsed"),
    ]
    got = pe.editions(tags, claims)
    assert got["to_confirm"] == [
        {
            "tag": "Widget Society gears 2019",
            "successor": "Widget Society gears 2025",
            "claims": 2,
            "held": False,
        },
        {
            "tag": "Widget Society levers 2020",
            "successor": "Widget Society levers 2024",
            "claims": 1,
            "held": True,
        },
        {"tag": "WS NG42", "successor": "WS NG42 2026", "claims": 1, "held": False},
    ]
    # gone from the library with no later tag of its family: renamed or removed, never guessed
    assert got["not_in_library"] == [{"tag": "Widget Society springs 2022", "claims": 1}]
    # a source with a successor on record is not asked about again
    again = pe.editions(tags, claims, recorded=["widget society gears 2019"])
    assert [x["tag"] for x in again["to_confirm"]] == ["Widget Society levers 2020", "WS NG42"]


def test_an_undated_tag_the_library_still_holds_is_not_listed():
    got = pe.editions(["WS NG42", "WS NG42 2026"], [bank_claim("g", "WS NG42")])
    assert got == {"to_confirm": [], "not_in_library": []}


def test_the_editions_command_reads_the_library_and_the_banks_record(tmp_path, capsys):
    docs = [("Widget Society gears 2025", 2025, [filler(1)], {})]
    lib = make_library(tmp_path, docs, [])
    bank = tmp_path / "bank"
    (bank / "claims" / "ID").mkdir(parents=True)
    rows = [bank_claim("a", "Widget Society gears 2019")]
    (bank / "claims" / "ID" / "ID-01a.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    assert pc.main(["editions", lib, "--bank", str(bank)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert [(x["tag"], x["successor"]) for x in out["to_confirm"]] == [
        ("Widget Society gears 2019", "Widget Society gears 2025")
    ]
    assert (out["library_tags"], out["bank_claims"]) == (1, 1)
    index = os.path.join(lib, "_index")
    (bank / "successors.json").write_text(
        json.dumps([{"tag": "Widget Society gears 2019", "successor": "Widget Society gears 2025"}])
    )
    assert pc.main(["editions", "--from-index", index, "--bank", str(bank)]) == 0
    assert json.loads(capsys.readouterr().out)["to_confirm"] == []


def test_the_successors_on_record_are_the_checks_every_set_and_the_owners_rows(tmp_path):
    record = lambda tag, new: {  # noqa: E731 - a record
        "tag": tag,
        "status": "superseded" if new else "current",
        "superseded_by": new,
    }
    checks = tmp_path / "guideline_checks.json"
    sets = {
        "International": {"records": [record("WS/widgets 2031", NEW_WS), record("XY 2030", None)]},
        "Europe": {"records": [record("WS/widgets 2031", NEW_WS), record("XY 2030", "EU 2033")]},
    }
    checks.write_text(json.dumps({"sets": sets}), encoding="utf-8")
    bank = tmp_path / "bank"
    bank.mkdir()
    # superseded in one set only: a guideline for that region, not a new edition
    assert pe.successors(str(bank), str(checks)) == {"ws widgets 2031": NEW_WS}
    rows = [{"tag": "XY 2030", "successor": "XY 2034", "confirmed": "2031-02-01"}]
    (bank / "successors.json").write_text(json.dumps(rows), encoding="utf-8")
    assert pe.successors(str(bank), str(checks))["xy 2030"] == "XY 2034"


def test_a_replaced_tag_reads_the_newest_edition_or_nothing(tmp_path):
    docs = [(OLD_WS, 2031, ws_pages(), {}), (NEW_WS, 2036, ws_pages(), {})]
    lib = pc.Library(make_library(tmp_path, docs, []))
    old = lib.doc_of(OLD_WS)
    lib.follow({"ws widgets 2031": "WS widgets 2034", "ws widgets 2034": NEW_WS})
    assert lib.newest(OLD_WS) == NEW_WS and lib.doc_of(OLD_WS) == lib.doc_of(NEW_WS) != old
    # the library holds the old file but not its successor: nothing is read for the tag
    lib.follow({"ws widgets 2031": "WS widgets 2040"})
    assert lib.doc_of(OLD_WS) is None
    # a chain that loops back replaces nothing
    lib.follow({"ws widgets 2031": NEW_WS, "ws widgets 2036": OLD_WS})
    assert lib.doc_of(OLD_WS) == old


def test_successors_that_loop_replace_nothing(tmp_path):
    # #558 item 3: A replaced by B and B by A on record (say an owner's row in successors.json
    # that runs against the checks). Neither is a new edition: no tag is replaced, a lapsed
    # claim of either does not make its point due again, and its input names no new edition.
    docs = [(OLD_WS, 2031, ws_pages(), {}), (NEW_WS, 2036, ws_pages(), {})]
    cards = [("WID-01a#1", WS_DECISION, OLD_WS, [])]
    lib = pc.Library(make_library(tmp_path, docs, cards))
    lib.follow({"ws widgets 2031": NEW_WS, "ws widgets 2036": OLD_WS})
    assert (lib.replaced, lib.newest(OLD_WS), lib.newest(NEW_WS)) == ({}, None, None)
    assert pe.due_again(lib, lapsed_bank()) == set()
    pc.gather(lib, ["WID-01a#1"], str(tmp_path / "batch"), lapsed_bank())
    text = (tmp_path / "batch" / "in" / "WID-01a#1.txt").read_text(encoding="utf-8")
    assert "NEW EDITION" not in text


def test_a_lapsed_point_is_due_again_until_it_has_a_claim_of_the_new_edition(tmp_path):
    docs = [(NEW_WS, 2036, ws_pages(), {})]
    lib = pc.Library(make_library(tmp_path, docs, []))
    bank = lapsed_bank()
    assert pe.due_again(lib, bank) == set()  # no successor on record: never guessed
    lib.follow({"ws widgets 2031": NEW_WS})
    assert pe.due_again(lib, bank) == {"WID-01a#1"}
    points = {"WID-01a#1": WS_DECISION, "WID-02a#1": "x", "WID-03a#1": "y"}
    assert pc.select(points, bank, 9) == ["WID-02a#1", "WID-03a#1"]
    assert pc.select(points, bank, 1, again={"WID-01a#1"}) == ["WID-01a#1"]  # taken first
    # a lapsed claim of the row pass (`lib-`), on a point whose passage claims never lapse
    rows = [dict(lapsed_bank()[0], id="lib-1-0123456789abcdef", point="WID-04a#1")]
    rows.append(claim("WID-04a#1", "Sprockets slow wear.", 3, OLD_SRC, "u1", "mechanism"))
    assert pe.due_again(lib, rows) == {"WID-04a#1"}
    bank.append(claim("WID-01a#1", "Sprockets are offered to adults.", 2, NEW_SRC, "u2"))
    assert pe.due_again(lib, bank) == set()
    # the successor is not in the library: nothing to write from
    lib.follow({"ws widgets 2031": "WS widgets 2040"})
    assert pe.due_again(lib, lapsed_bank()) == set()


def test_select_takes_a_lapsed_point_whose_card_went_with_the_old_file(tmp_path, capsys):
    lib = make_library(tmp_path, [(NEW_WS, 2036, ws_pages(), {})], [])
    blueprint = {
        "WID": {"subtopics": {"t": {"WID-01a": {"label": "Widgets", "points": [WS_DECISION]}}}}
    }
    bank = tmp_path / "bank"
    (bank / "claims" / "WID").mkdir(parents=True)
    (bank / "claims" / "WID" / "WID-01a.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in lapsed_bank()), encoding="utf-8"
    )
    rows = [{"tag": OLD_WS, "successor": NEW_WS, "confirmed": "2031-02-01"}]
    (bank / "successors.json").write_text(json.dumps(rows), encoding="utf-8")
    out = tmp_path / "points.json"
    real = pc.ei().blueprint_path
    pc.ei().blueprint_path = lambda given=None: str(tmp_path / "blueprint.json")
    (tmp_path / "blueprint.json").write_text(json.dumps(blueprint), encoding="utf-8")
    try:
        assert pc.main(["select", lib, "--bank", str(bank), "--out", str(out)]) == 0
    finally:
        pc.ei().blueprint_path = real
    assert json.loads(out.read_text()) == ["WID-01a#1"]
    assert "1 written again after a lapse: WID-01a#1" in capsys.readouterr().out


# ---------------------------------------------------------------- #561: the pass and the lapse agree

MALFORMED = [  # (the bank's successors.json, the words its refusal names), as audit.py refuses
    ({"tag": "A 2030", "successor": "A 2034"}, "not a list"),
    (["A 2030"], "entry 1"),
    ([{"tag": "A 2030"}], "entry 1"),
    ([{"tag": "A 2030", "successor": "A 2034", "by": "me"}], "entry 1"),
    ([{"tag": "A 2030", "successor": " "}], "entry 1"),
    ([{"tag": "A 2030", "successor": "A 2034", "confirmed": "soon"}], "entry 1"),
    ([{"tag": "A 2030", "successor": "a/2030"}], "its own successor"),
    ([{"tag": "A 2030", "successor": "A 2034"}, {"tag": "A 2030", "successor": "A 2035"}], "two"),
]


@pytest.mark.parametrize("rows,said", MALFORMED)
def test_a_successors_file_the_lapse_refuses_the_pass_refuses_too(tmp_path, capsys, rows, said):
    # #561: successors() passed over a row audit.py lapse refuses, so the pass could follow an
    # edition the lapse did not apply in the same run
    bank = tmp_path / "bank"
    (bank / "claims").mkdir(parents=True)
    (bank / "successors.json").write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError, match=said):
        pe.successors(str(bank), str(checks_file(tmp_path, [])))
    with pytest.raises(ValueError, match=said):
        pe.successor_rows(str(bank))
    lib = make_library(tmp_path, [(NEW_WS, 2036, ws_pages(), {})], [])
    gather = ["gather", lib, str(tmp_path / "points.json"), "--out", str(tmp_path / "batch")]
    for cmd in (["select", lib], ["editions", lib], gather):
        assert pc.main(cmd + ["--bank", str(bank)]) == 2
        out = capsys.readouterr().out
        assert "successors.json" in out and said in out and "Traceback" not in out


def test_a_repeated_row_of_the_same_successor_is_no_fault(tmp_path):
    bank = tmp_path / "bank"
    bank.mkdir()
    row = {"tag": "A 2030", "successor": "A 2034", "confirmed": "2031-02-01"}
    (bank / "successors.json").write_text(json.dumps([row, dict(row)]), encoding="utf-8")
    assert pe.successor_rows(str(bank)) == [("A 2030", "A 2034")] * 2
    assert pe.successors(str(bank), str(checks_file(tmp_path, []))) == {"a 2030": "A 2034"}


def test_a_checks_file_named_and_missing_is_refused_not_passed_over(tmp_path):
    # #561: it fell through to the next file (beside the script, then the repository's) unsaid
    with pytest.raises(ValueError, match="no-such.json"):
        pe.successors(None, str(tmp_path / "no-such.json"))


def test_a_blank_successor_in_the_checks_replaces_nothing(tmp_path):
    # as audit.py reads the checks: `superseded` counts only with a successor that is not blank
    checks = checks_file(tmp_path, [("A 2030", " "), ("B 2030", "B 2034")], [("A 2030", " ")])
    assert pe.successors(None, str(checks)) == {"b 2030": "B 2034"}


def test_a_title_is_folded_as_the_engine_folds_it():
    # tag_family and editions fold a tag with evidence_index's tag_key, not the private
    # claims_format._claim_title: the two must stay the same fold
    for tag in (
        "AB/CD widgets 2025",
        "  Widget-Society  gears 2019, focused update 2025 ",
        "",
        None,
    ):
        assert pc.ei().tag_key(tag) == pc.cf()._claim_title({"source": tag})


def checks_file(tmp_path, first, second=()):
    """guideline_checks.json of two sets, each [(tag, successor or None)]; a tag of no set is
    in neither."""
    record = lambda tag, new: {  # noqa: E731 - a record
        "tag": tag,
        "status": "superseded" if new is not None else "current",
        "superseded_by": new,
    }
    sets = {
        "International": {"records": [record(t, n) for t, n in first]},
        "Europe": {"records": [record(t, n) for t, n in second]},
    }
    path = tmp_path / ("checks-%d.json" % len(list(tmp_path.glob("checks-*.json"))))
    path.write_text(json.dumps({"sets": sets}), encoding="utf-8")
    return path


# The cases both readers of the successors on record are run on: (the checks' two sets, the
# owner's rows). Tags are made up; the successor is the first set's, and the owner's row holds.
PARITY = [
    ([("A 2030", "A 2034")], [("A 2030", "A 2034")], []),  # every set: lapses
    ([("A 2030", "A 2034")], [("A 2030", None)], []),  # one set only: waits for the owner
    ([("A 2030", "A 2034")], [], []),  # the one set that holds it
    ([("A 2030", "A 2034")], [("A 2030", "A 2035")], []),  # two successors: the first set's
    ([("A/2030", "a 2030")], [], []),  # its own successor, by the fold
    ([("A 2030", "")], [("A 2030", "A 2034")], []),  # a blank successor
    ([("A 2030", " ")], [("A 2030", " ")], []),
    ([("A 2030", "A 2034"), ("A 2034", "A 2038")], [], []),  # a chain: each its own row
    ([("A 2030", "A 2034")], [("A 2030", None)], [("a 2030", "A 2036")]),  # the owner confirms
    ([("A 2030", "A 2034")], [("A 2030", "A 2034")], [("A 2030", "A 2039")]),  # the owner holds
    ([], [], [("B 2020", "B 2024"), ("B 2024", "B 2020")]),  # a loop on record
]
BANK = os.environ.get("CLAIMS_BANK", "")
AUDIT = os.path.join(BANK, "tools", "audit.py")
# A run that names a bank is the parity job: there, a skip would pass it unseen (#568's review)
if BANK and not (os.path.isfile(AUDIT) and ei.has_fts5()):
    raise RuntimeError(
        "CLAIMS_BANK is set, but %s is missing or this sqlite3 has no FTS5: "
        "the parity tests would all be skipped" % AUDIT
    )
READ = """import json, sys
sys.path.insert(0, sys.argv[1])
import audit
try:
    found, _, _ = audit.gather_successors(sys.argv[2], checks=sys.argv[3])
    print(json.dumps({k: v[1] for k, v in found.items()}))
except ValueError as e:
    print(json.dumps({"refused": str(e)}))
"""


def both_readers(tmp_path, first, second, text):
    """(the pass's successors, the bank's lapse's) of one bank whose successors.json is `text`,
    each {tag key: successor} or {"refused": why}."""
    bank = tmp_path / "bank"
    bank.mkdir()
    (bank / "successors.json").write_text(text, encoding="utf-8")
    checks = checks_file(tmp_path, first, second)
    got = subprocess.run(
        [sys.executable, "-c", READ, os.path.dirname(AUDIT), str(bank), str(checks)],
        capture_output=True,
        text=True,
        check=True,
    )
    theirs = json.loads(got.stdout)
    try:
        mine = pe.successors(str(bank), str(checks))
    except ValueError as e:
        mine = {"refused": str(e)}
    return mine, theirs


@pytest.mark.skipif(not os.path.isfile(AUDIT), reason="CLAIMS_BANK names no checkout of the bank")
@pytest.mark.parametrize("first,second,rows", PARITY + [([], [], [("C 2020", "c/2020")])])
def test_the_pass_follows_the_successors_the_banks_lapse_reads(tmp_path, first, second, rows):
    # #561: the rule "superseded in every set" is held here and in the bank's tools/audit.py
    # (`lapse`); CLAIMS_BANK names a checkout of the bank (the parity job sets it)
    text = json.dumps([{"tag": t, "successor": s} for t, s in rows])
    mine, theirs = both_readers(tmp_path, first, second, text)
    assert ("refused" in mine) == ("refused" in theirs), (mine, theirs)
    if "refused" not in theirs:
        assert mine == theirs


@pytest.mark.skipif(not os.path.isfile(AUDIT), reason="CLAIMS_BANK names no checkout of the bank")
@pytest.mark.parametrize("text", [json.dumps(rows) for rows, _ in MALFORMED] + ["[{", "{}"])
def test_a_successors_file_the_banks_lapse_refuses_the_pass_refuses(tmp_path, text):
    # #568's review: MALFORMED above is a hand copy of audit.read_successors's rules; here each
    # case, and a file that is not JSON, goes through both readers
    mine, theirs = both_readers(tmp_path, [("A 2030", "A 2034")], [], text)
    assert "refused" in mine and "refused" in theirs, (mine, theirs)


def test_a_successors_file_that_is_not_json_is_refused_by_its_name(tmp_path):
    # the refusal names the file, as every refusal of the record does (#568's review)
    bank = tmp_path / "bank"
    bank.mkdir()
    (bank / "successors.json").write_text("[{", encoding="utf-8")
    with pytest.raises(ValueError, match=r"cannot read .*successors\.json: JSONDecodeError"):
        pe.successor_rows(str(bank))
