# SPDX-License-Identifier: MIT
"""Issues #517, #546 and #561: `passage_editions.py`, the successors on record, the points
written again after a lapse, and the newer editions to confirm (moved from
tests/test_passage_claims.py with the functions).
Every text here is generated in a guideline's shape ("widgets", "sprockets", "gizmos"); none is
a guideline's."""

import hashlib
import json
import os
import re
import shutil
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
    said = capsys.readouterr().out
    assert "1 written again after a lapse: WID-01a#1" in said
    # its old edition's claims leave the new one without a claim too: it is named once, as
    # lapsed (#581)
    assert "taken again for a named source" not in said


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
    assert pe.successor_rows(str(bank)) == [("A 2030", "A 2034")]  # one a tag, as the lapse
    assert pe.successors(str(bank), str(checks_file(tmp_path, []))) == {"a 2030": "A 2034"}


def test_a_checks_file_named_and_missing_is_refused_not_passed_over(tmp_path):
    # #561: it fell through to the next file (beside the script, then the repository's) unsaid
    with pytest.raises(ValueError, match="no-such.json"):
        pe.successors(None, str(tmp_path / "no-such.json"))


def test_a_blank_successor_in_the_checks_replaces_nothing(tmp_path):
    # as audit.py reads the checks: `superseded` counts only with a successor that is not blank
    checks = checks_file(tmp_path, [("A 2030", " "), ("B 2030", "B 2034")], [("A 2030", " ")])
    assert pe.successors(None, str(checks)) == {"b 2030": "B 2034"}


def test_a_regions_supersession_is_left_out_of_the_every_set_vote(tmp_path):
    """#583: a record superseded by a region's guideline (`why: region`), or by a set's own line
    that may be one (`why: set`), replaces the tag in that set alone: it neither completes nor
    blocks the every-set vote, and its successor is never the one taken. Only the edition's
    answer (`why: edition`, or none: filed before #502) votes."""

    def rec(tag, new=None, why=None):
        r = {"tag": tag, "status": "superseded" if new else "current", "superseded_by": new}
        return dict(r, why=why) if why else r

    checks = tmp_path / "guideline_checks.json"
    sets = {
        "Europe": {
            "records": [
                rec("T 2030", "EUBODY T 2031", "region"),  # the region first, then the edition
                rec("U 2030", "EUBODY U 2031", "region"),  # the region only: nothing to lapse
                rec("V 2030", "V 2034", "set"),  # one set's own line, no other set: maybe regional
                rec("W 2030", "EUBODY W 2031", "region"),
                rec("X 2030", "X 2034"),  # filed before #502, no `why`: votes
                rec("Y/2030", "y 2030", "edition"),  # its own successor by the fold: no lapse
            ]
        },
        "International": {
            "records": [
                rec("T 2030", "T 2034", "edition"),
                rec("U 2030"),
                rec("W 2030", "USBODY W 2031", "region"),  # both regions: still no edition
                rec("X 2030", "X 2034", "edition"),
                rec("Y/2030", "y 2030", "edition"),
            ]
        },
    }
    checks.write_text(json.dumps({"sets": sets}), encoding="utf-8")
    found, listed = pe.read_checks(str(checks))
    assert found == {"t 2030": ("T 2030", "T 2034"), "x 2030": ("X 2030", "X 2034")}
    # for the owner: nothing of them lapses (a tag that is its own successor is neither)
    assert listed == ["U 2030", "V 2030", "W 2030"]
    # an edition answer that is not `superseded` still blocks the vote
    sets["International"]["records"][0] = rec("T 2030")
    checks.write_text(json.dumps({"sets": sets}), encoding="utf-8")
    found, listed = pe.read_checks(str(checks))
    assert "t 2030" not in found and "T 2030" in listed


def test_a_tag_whose_sets_name_different_successors_waits_for_the_owner(tmp_path):
    """#663: every set says superseded, but by two successors: neither is taken (the first set's
    used to be); the tag is listed for the owner. Successors that differ only by the fold agree."""
    checks = checks_file(
        tmp_path,
        [("A 2030", "A 2034"), ("B 2030", "B/2034"), ("C 2030", "C 2034")],
        [("A 2030", "A 2035"), ("B 2030", "b 2034"), ("C 2030", "C 2034")],
    )
    found, listed = pe.read_checks(str(checks))
    assert found == {"b 2030": ("B 2030", "B/2034"), "c 2030": ("C 2030", "C 2034")}
    assert listed == ["A 2030"]
    assert pe.successors(None, str(checks)) == {"b 2030": "B/2034", "c 2030": "C 2034"}


RECORD = {"tag": "A 2030", "status": "superseded", "superseded_by": "A 2034"}
MALFORMED_CHECKS = [  # (a guideline_checks.json the lapse refuses, the words the refusal names)
    ("{", "JSONDecodeError"),
    ("[]", '"sets" object'),
    ("{}", '"sets" object'),
    ('{"sets": null}', '"sets" object'),
    ('{"sets": {"International": {}}}', '"records" list'),
    ('{"sets": {"International": {"records": null}}}', '"records" list'),
    ('{"sets": {"I": {"records": {}}}}', '"records" list'),  # the review's inversions (#635)
    ('{"sets": {"I": {"records": [{"tag": 5}]}}}', "record 1 has no tag"),
    ('{"sets": {"International": [%s]}}' % json.dumps(RECORD), '"records" list'),
    ('{"sets": {"International": {"records": ["A 2030"]}}}', "record 1 has no tag"),
    ('{"sets": {"International": {"records": [{"status": "current"}]}}}', "record 1 has no tag"),
    ('{"sets": {"I": {"records": [{"tag": " "}]}}}', "record 1 has no tag"),
    # a good set beside a broken one: the good one's successor was followed, unsaid (#569)
    ('{"sets": {"I": {"records": [%s]}, "E": {}}}' % json.dumps(RECORD), "set 'E'"),
]


@pytest.mark.parametrize("text,said", MALFORMED_CHECKS + [('{"sets": []}', '"sets" object')])
def test_a_checks_file_the_lapse_refuses_the_pass_refuses_too(tmp_path, capsys, text, said):
    # #569: the pass read a malformed checks file as one with fewer records (or stopped on a
    # traceback), where the bank's lapse refuses it and lapses nothing
    checks = tmp_path / "checks.json"
    checks.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=r"checks\.json.*" + re.escape(said)):
        pe.successors(None, str(checks))


def test_the_pass_stops_on_a_checks_file_it_refuses(tmp_path, capsys, monkeypatch):
    checks = tmp_path / "checks.json"
    checks.write_text('{"sets": {"I": {"records": [{"status": "current"}]}}}', encoding="utf-8")
    lib = make_library(tmp_path, [(NEW_WS, 2036, ws_pages(), {})], [])
    # select, gather and empty read the successors as one: each stops with the reason
    monkeypatch.setattr(pc, "successors", lambda bank=None: pe.successors(bank, str(checks)))
    gather = ["gather", lib, str(tmp_path / "points.json"), "--out", str(tmp_path / "batch")]
    (tmp_path / "bank").mkdir()
    for cmd in (["select", lib], gather):
        assert pc.main(cmd + ["--bank", str(tmp_path / "bank")]) == 2
        out = capsys.readouterr().out
        assert "refused" in out and "record 1 has no tag" in out and "Traceback" not in out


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
# owner's rows). Tags are made up; the sets must agree on the successor, and the owner's row holds.
PARITY = [
    ([("A 2030", "A 2034")], [("A 2030", "A 2034")], []),  # every set: lapses
    ([("A 2030", "A 2034")], [("A 2030", None)], []),  # one set only: waits for the owner
    ([("A 2030", "A 2034")], [], []),  # the one set that holds it
    (
        [("A 2030", "A 2034")],
        [("A 2030", "A 2035")],
        [],
    ),  # two successors: waits for the owner (#663)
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
# CLAIMS_BANK is set by the bank's own check (its tools/bank_push.py, ADR 0049), which runs the tests
# named `banks_lapse` and `banks_check` from here before it pushes: this repository's CI fetches no
# bank. There, a skip would pass unseen (#568's review)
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
    # (`lapse`); CLAIMS_BANK names a checkout of the bank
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


def copied_section(path, begin, end):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if begin not in text:
        return None
    return text[text.index(begin) + len(begin) : text.index(end)].rstrip() + "\n"


COPY_HERE = "# ==== COPY to clinical-cme-claims tools/audit.py: %s ===="
COPY_THERE = "# ==== COPY from clinical-cme passage_editions.py: %s ===="


@pytest.mark.skipif(not os.path.isfile(AUDIT), reason="CLAIMS_BANK names no checkout of the bank")
def test_the_banks_lapse_holds_the_readers_word_for_word():
    # #569: one text for both readers, as check.py holds claims_format.py's sections; the cases
    # above run both, this keeps them one
    there = copied_section(AUDIT, COPY_THERE % "begin" + "\n", COPY_THERE % "end")
    if there is None:
        pytest.skip("the bank's audit.py holds no copy of the readers yet")
    here = copied_section(pe.__file__, COPY_HERE % "begin" + "\n", COPY_HERE % "end")
    assert here == there, "paste passage_editions.py's section into the bank's tools/audit.py"


SHARED = "d8f2d88f4690dcc73b7148af5c540874b3fa3665d0015d72946338038685489d"  # the sha256


def test_a_change_to_the_text_shared_with_the_bank_is_seen_here():
    # CI has no bank to compare with (ADR 0049): whoever changes the section is told of the copy
    here = copied_section(pe.__file__, COPY_HERE % "begin" + "\n", COPY_HERE % "end")
    assert hashlib.sha256(here.encode("utf-8")).hexdigest() == SHARED, (
        "the section the bank's tools/audit.py copies has changed: paste it there too, and set "
        "SHARED to its new sha256"
    )


def test_a_successors_file_that_is_not_json_is_refused_by_its_name(tmp_path):
    # the refusal names the file, as every refusal of the record does (#568's review)
    bank = tmp_path / "bank"
    bank.mkdir()
    (bank / "successors.json").write_text("[{", encoding="utf-8")
    with pytest.raises(ValueError, match=r"cannot read .*successors\.json: JSONDecodeError"):
        pe.successor_rows(str(bank))


# ---------------------------------------------------------------- #549: points a pass left empty

DAY = "2031-03-02"  # a Sunday
EMPTY_DECISION = "Gizmo stop rules in widget deficiency [%s; XY gizmos 2030]" % OLD_WS


def empty_library(tmp_path, docs=None):
    docs = docs or [(OLD_WS, 2031, ws_pages(), {})]
    cards = [("WID-01a#3", EMPTY_DECISION, OLD_WS, [])]
    return make_library(tmp_path, docs, cards)


def entry(lib, date=DAY, tries=1, point="WID-01a#3", decision=EMPTY_DECISION):
    return {
        "point": point,
        "date": date,
        "tries": tries,
        "sources": pe.fingerprint(lib, decision),
    }


def test_a_point_left_empty_is_known_by_its_sources_documents(tmp_path):
    lib = pc.Library(empty_library(tmp_path))
    doc = lib.doc_of(OLD_WS)
    # the file's hash for a source the library holds, None for one it does not
    assert pe.fingerprint(lib, EMPTY_DECISION) == {
        OLD_WS: lib.docs[doc]["sha"],
        "XY gizmos 2030": None,
    }


def test_a_point_left_empty_is_held_eight_weeks_then_taken_again(tmp_path):
    lib = pc.Library(empty_library(tmp_path))
    record = {"WID-01a#3": entry(lib)}
    decisions = {"WID-01a#3": EMPTY_DECISION, "WID-01a#1": WS_DECISION}
    held = lambda day: pe.held(lib, decisions, record, day)  # noqa: E731 - a probe
    assert held("2031-03-02") == {"WID-01a#3"}
    assert held("2031-04-26") == {"WID-01a#3"}  # 55 days on
    assert held("2031-04-27") == set()  # 56 days: eight weeks
    # an entry dated after the run holds nothing: it would hold the point with nothing to stop
    # it (#575's review; the bank's check refuses one dated after today)
    assert held("2031-03-01") == set()
    # a point the record does not name, or a decision the record holds no entry for
    assert pe.held(lib, {"WID-01a#1": WS_DECISION}, record, DAY) == set()


def test_a_held_point_comes_back_when_a_document_of_its_sources_changes(tmp_path):
    folder = empty_library(tmp_path)
    lib = pc.Library(folder)
    record = {"WID-01a#3": entry(lib)}
    decisions = {"WID-01a#3": EMPTY_DECISION}
    # the file replaced under the same tag (a corrected or full document): another hash
    record["WID-01a#3"]["sources"][OLD_WS] = "0" * 16
    assert pe.held(lib, decisions, record, DAY) == set()
    # a source the library lacked is added
    record = {"WID-01a#3": entry(lib)}
    record["WID-01a#3"]["sources"]["XY gizmos 2030"] = "1" * 16
    assert pe.held(lib, decisions, record, DAY) == set()
    # a new edition on record: the tag reads another document
    docs = [(OLD_WS, 2031, ws_pages(), {}), (NEW_WS, 2036, ws_pages() + ["More."], {})]
    lib = pc.Library(empty_library(tmp_path / "two", docs))
    record = {"WID-01a#3": entry(lib)}
    assert pe.held(lib, decisions, record, DAY) == {"WID-01a#3"}
    lib.follow({"ws widgets 2031": NEW_WS})
    assert pe.held(lib, decisions, record, DAY) == set()
    # a decision that now names another source
    lib = pc.Library(folder)
    record = {"WID-01a#3": entry(lib)}
    other = {"WID-01a#3": EMPTY_DECISION.replace("; XY gizmos 2030", "")}
    assert pe.held(lib, other, record, DAY) == set()


def bank_with_record(tmp_path, entries, claims=()):
    bank = tmp_path / "bank"
    (bank / "claims" / "WID").mkdir(parents=True)
    (bank / "claims" / "WID" / "WID-01a.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in claims), encoding="utf-8"
    )
    if entries:
        (bank / "empty" / "WID").mkdir(parents=True)
        (bank / "empty" / "WID" / "WID-01a.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8"
        )
    return bank


def test_select_leaves_a_held_point_even_one_due_again_after_a_lapse(tmp_path, capsys):
    # #549: a point the new edition gave no claim was taken again, first, every week
    folder = make_library(
        tmp_path,
        [(NEW_WS, 2036, ws_pages(), {})],
        [("WID-01a#1", WS_DECISION, OLD_WS, []), ("WID-01a#3", EMPTY_DECISION, OLD_WS, [])],
    )
    lib = pc.Library(folder)
    lib.follow({"ws widgets 2031": NEW_WS})
    rows = [{"tag": OLD_WS, "successor": NEW_WS, "confirmed": "2031-02-01"}]
    record = [entry(lib, point=p, decision=d) for p, d in (("WID-01a#1", WS_DECISION),)]
    bank = bank_with_record(tmp_path, record, lapsed_bank())
    (bank / "successors.json").write_text(json.dumps(rows), encoding="utf-8")
    out = tmp_path / "points.json"
    args = ["select", folder, "--bank", str(bank), "--out", str(out)]
    assert pc.main(args + ["--date", DAY]) == 0
    assert json.loads(out.read_text()) == ["WID-01a#3"]
    said = capsys.readouterr().out
    assert "1 held back, left empty by a pass: WID-01a#1" in said
    assert "written again after a lapse" not in said
    # eight weeks on, it is due again, first
    assert pc.main(args + ["--date", "2031-04-27", "-n", "1"]) == 0
    assert json.loads(out.read_text()) == ["WID-01a#1"]
    assert "1 written again after a lapse: WID-01a#1" in capsys.readouterr().out


def empty_batch(tmp_path, lib):
    """A batch of four points as the readers leave it: WID-01a#1 with claims, WID-01a#2 with a
    claim for a neighbour only, WID-01a#3 with no file, all three finished; WID-02a#1 not done."""
    decisions = {
        "WID-01a#1": WS_DECISION,
        "WID-01a#2": "Flange checks in widget deficiency [%s]" % OLD_WS,
        "WID-01a#3": EMPTY_DECISION,
        "WID-02a#1": "Lever stock in widget deficiency [%s]" % OLD_WS,
    }
    folder = tmp_path / "batch"
    for sub in ("out", "log"):
        (folder / sub).mkdir(parents=True)
    meta = {
        p: {"point": p, "decision": d, "docs": [], "neighbours": {}} for p, d in decisions.items()
    }
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    src = {"title": OLD_WS, "body": "WS", "year": 2031}
    own = claim("WID-01a#1", "Sprockets slow the wear of widgets.", 2, src, "u1", "mechanism")
    nbr = dict(own, id=pc.claim_id("WID-01a#1", "Flanges.", neighbour=True), statement="Flanges.")
    (folder / "out" / "WID-01a#1.jsonl").write_text(json.dumps(own) + "\n", encoding="utf-8")
    (folder / "out" / "WID-01a#2.jsonl").write_text(json.dumps(nbr) + "\n", encoding="utf-8")
    for p, lines in (
        ("WID-01a#1", ["2031-03-01T10:00:00Z", "2031-03-01T10:20:00Z", "1"]),
        ("WID-01a#2", ["2031-03-01T10:00:00Z", "2031-03-01T10:20:00Z", "1 (a neighbour's)"]),
        ("WID-01a#3", ["2031-03-01T10:00:00Z", "2031-03-01T10:20:00Z", "0 carried over"]),
        ("WID-02a#1", ["2031-03-01T10:00:00Z"]),  # the reader ran out of room
    ):
        (folder / "log" / (p + ".txt")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder, decisions


def test_the_report_names_the_points_a_reader_finished_with_no_claim_of_their_own(tmp_path):
    lib = pc.Library(empty_library(tmp_path))
    folder, _ = empty_batch(tmp_path, lib)
    rep = pc.report(str(folder))
    assert (rep["empty"], rep["empty_again"]) == (["WID-01a#2", "WID-01a#3"], [])
    # one the bank's record already holds: a second empty pass goes on the owner's list
    rep = pc.report(str(folder), record={"WID-01a#3": entry(lib)})
    assert (rep["empty"], rep["empty_again"]) == (["WID-01a#2", "WID-01a#3"], ["WID-01a#3"])


def test_the_empty_command_writes_the_banks_record_for_the_domains_prs(tmp_path, capsys):
    folder = empty_library(tmp_path)
    lib = pc.Library(folder)
    batch, _ = empty_batch(tmp_path, lib)
    old = entry(lib, date="2031-01-04")
    gone = entry(lib, date="2031-01-04", point="WID-01a#1", decision=WS_DECISION)
    kept = entry(lib, date="2031-01-04", point="WID-01a#4", decision=WS_DECISION)
    # a point of the record that has a passage claim in the bank now (#575's review: the bank's
    # half of "taken out"), and one that has only a neighbour's claim there (still empty)
    banked = entry(lib, date="2031-01-04", point="WID-01a#5", decision=WS_DECISION)
    src = {"title": OLD_WS, "body": "WS", "year": 2031}
    claims = [
        claim("WID-01a#5", "Sprockets are stored dry.", 2, src, "u1", "mechanism"),
        dict(
            claim("WID-01a#4", "Levers are oiled.", 2, src, "u1", "mechanism"),
            id=pc.claim_id("WID-01a#4", "Levers are oiled.", neighbour=True),
        ),
    ]
    bank = bank_with_record(tmp_path, [old, gone, kept, banked], claims)
    root = tmp_path / "clone"
    args = ["empty", folder, str(batch), "--bank", str(bank), "--date", DAY, "--write", str(root)]
    assert pc.main(args) == 0
    said = json.loads(capsys.readouterr().out)
    assert said == {
        "recorded": ["WID-01a#2", "WID-01a#3"],
        "again": ["WID-01a#3"],
        "removed": ["WID-01a#1", "WID-01a#5"],
        "short": [],
        "files": ["empty/WID/WID-01a.jsonl"],
    }
    lines = (root / "empty" / "WID" / "WID-01a.jsonl").read_text(encoding="utf-8").splitlines()
    got = [json.loads(x) for x in lines]
    assert [e["point"] for e in got] == ["WID-01a#2", "WID-01a#3", "WID-01a#4"]  # in order
    assert got[1] == dict(entry(lib), tries=2)  # today, the second try
    assert got[0]["tries"] == 1 and got[0]["date"] == DAY
    assert got[2] == kept  # another point's entry is left as it was
    assert list(got[1]) == ["point", "date", "tries", "sources"]
    # written into the bank's clone itself: the record held only the point that now has
    # claims, so its file goes
    bank = bank_with_record(tmp_path / "b2", [gone])
    args[4] = args[-1] = str(bank)
    os.remove(batch / "log" / "WID-01a#2.txt")
    os.remove(batch / "log" / "WID-01a#3.txt")
    assert pc.main(args) == 0
    said = json.loads(capsys.readouterr().out)
    assert (said["removed"], said["files"]) == (["WID-01a#1"], ["empty/WID/WID-01a.jsonl"])
    assert not (bank / "empty" / "WID" / "WID-01a.jsonl").exists()


CHECK = os.path.join(BANK, "check.py")


@pytest.mark.skipif(not os.path.isfile(AUDIT), reason="CLAIMS_BANK names no checkout of the bank")
def test_the_record_the_pass_writes_passes_the_banks_check(tmp_path, capsys):
    # #549: the bank's check.py validates the record this tool writes; a copy of it runs over
    # a bank of made-up points
    folder = empty_library(tmp_path)
    batch, _ = empty_batch(tmp_path, pc.Library(folder))
    root = tmp_path / "bank"
    root.mkdir()
    shutil.copy(CHECK, root / "check.py")
    (root / "decision_points.txt").write_text("WID-01a 4\nWID-02a 1\n", encoding="utf-8")
    # a day the bank's check takes: it refuses a date after today
    day = "2026-12-14"
    args = ["empty", folder, str(batch), "--bank", str(root), "--date", day, "--write", str(root)]
    assert pc.main(args) == 0
    capsys.readouterr()
    got = subprocess.run(
        [sys.executable, str(root / "check.py"), str(root / "empty")],
        capture_output=True,
        text=True,
    )
    assert got.returncode == 0 and got.stdout.endswith("; 0 problems\n"), got.stdout
    assert got.stdout.splitlines()[-1].startswith("2 claims")  # both entries were read


def test_a_date_not_written_as_yyyy_mm_dd_is_refused(tmp_path, capsys):
    # #575's review: a malformed --date held nothing back, silently, and `20310302` read
    # differently on Python 3.8 and 3.11+; one form is taken, as the bank's check takes it
    folder = empty_library(tmp_path)
    batch, _ = empty_batch(tmp_path, pc.Library(folder))
    bank = bank_with_record(tmp_path, [])
    for day in ("2031-3-2", "20310302", "garbage", "2031-02-30", " 2031-03-02"):
        for cmd in (
            ["select", folder, "--bank", str(bank)],
            ["empty", folder, str(batch), "--bank", str(bank), "--write", str(tmp_path / "w")],
        ):
            with pytest.raises(SystemExit) as told:
                pc.main(cmd + ["--date", day])
            assert told.value.code == 2
            assert "--date" in capsys.readouterr().err
    assert not (tmp_path / "w").exists()
    assert pc.main(["select", folder, "--bank", str(bank), "--date", DAY]) == 0


def test_select_says_which_entries_are_dated_after_the_run(tmp_path, capsys):
    folder = empty_library(tmp_path)
    lib = pc.Library(folder)
    bank = bank_with_record(tmp_path, [entry(lib, date="2031-03-09")])
    assert pc.main(["select", folder, "--bank", str(bank), "--date", DAY]) == 0
    said = capsys.readouterr().out
    assert "held back" not in said
    assert "1 entry of the record dated after 2031-03-02, not held: WID-01a#3" in said


def test_the_record_is_read_only_from_a_bank_and_a_bad_line_names_its_file(tmp_path, monkeypatch):
    # #575's review: without a bank the record was read from the working folder; a line that
    # is not JSON raised without naming its file
    (tmp_path / "empty" / "WID").mkdir(parents=True)
    bad = tmp_path / "empty" / "WID" / "WID-01a.jsonl"
    bad.write_text("{\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert pe.empty_record(None) == {} and pe.empty_record("") == {}
    with pytest.raises(ValueError, match=r"WID-01a\.jsonl: line 1 is not JSON"):
        pe.empty_record(str(tmp_path))
    bad.write_text('{"date": "2031-03-02"}\n[1]\n', encoding="utf-8")  # no point: not an entry
    assert pe.empty_record(str(tmp_path)) == {}


def test_the_record_is_in_the_points_order():
    prints = {"WID-01a#10": {}, "WID-01a#2": {}}
    new, said = pe.update_record({}, ["WID-01a#10", "WID-01a#2"], set(), prints, DAY)
    assert said["recorded"] == ["WID-01a#2", "WID-01a#10"]


# ---------------------------------------------------------------- a named source left unread (#581)
#
# `select` took only points with no passage claim, so a point whose pass (or a claim added by
# hand under a `pas-` id) drew claims from one named source and none from another was never
# taken again for the other.

GIZMO = "XY gizmos 2030"
TWO_DECISION = "Sprocket therapy dose in widget deficiency [%s; %s]" % (OLD_WS, GIZMO)
GIZMO_SRC = {"title": GIZMO, "body": "XY", "year": 2030}


def gizmo_pages():
    return ["Gizmo title page.", "Gizmos are checked weekly in widget deficiency. " + filler(4)]


def two_source_library(tmp_path, gizmo=True):
    docs = [(OLD_WS, 2031, ws_pages(), {})] + ([(GIZMO, 2030, gizmo_pages(), {})] if gizmo else [])
    return make_library(tmp_path, docs, [("WID-01a#1", TWO_DECISION, OLD_WS, [])])


def ws_claim(point="WID-01a#1", text="Sprockets slow the wear of widgets.", src=OLD_SRC):
    return claim(point, text, 2, src, "u1", "mechanism")


def test_a_named_source_the_library_holds_and_no_passage_claim_came_from_is_uncovered(tmp_path):
    lib = pc.Library(two_source_library(tmp_path))
    tags = [OLD_WS, GIZMO]
    mine = ws_claim()
    assert pe.uncovered(lib, "WID-01a#1", tags, [mine]) == [GIZMO]
    # a claim of another point, a row-pass claim, a neighbour's claim, a withdrawn or lapsed
    # passage claim: none is a claim of this point's own pass from the source
    gizmo = ws_claim(text="Gizmos are checked weekly.", src=GIZMO_SRC)
    others = [
        dict(gizmo, point="WID-01a#2"),
        dict(gizmo, id="lib-1-0123456789abcdef"),
        dict(gizmo, id=pc.claim_id("WID-01a#1", gizmo["statement"], neighbour=True)),
        dict(gizmo, standing="withdrawn"),
        dict(gizmo, standing="lapsed"),
    ]
    assert pe.uncovered(lib, "WID-01a#1", tags, [mine] + others) == [GIZMO]
    assert pe.uncovered(lib, "WID-01a#1", tags, [mine, gizmo]) == []
    # the title folded as the bank compares titles; a bare string source too
    assert pe.uncovered(lib, "WID-01a#1", tags, [mine, dict(gizmo, source="xy-gizmos 2030")]) == []
    # a source the library does not hold is the gaps report's, not this list's
    lib = pc.Library(two_source_library(tmp_path / "one", gizmo=False))
    assert pe.uncovered(lib, "WID-01a#1", tags, [mine]) == []


def bank_of(tmp_path, claims, entries=()):
    return bank_with_record(tmp_path, list(entries), claims)


def test_select_takes_a_passed_point_again_for_a_named_source_that_gave_it_no_claim(
    tmp_path, capsys
):
    folder = two_source_library(tmp_path)
    out = tmp_path / "points.json"
    bank = bank_of(tmp_path, [ws_claim()])
    args = ["select", folder, "--bank", str(bank), "--out", str(out), "--date", DAY]
    assert pc.main(args) == 0
    assert json.loads(out.read_text()) == ["WID-01a#1"]
    said = capsys.readouterr().out
    assert "1 taken again for a named source with no claim: WID-01a#1 (%s)" % GIZMO in said
    # once the source gave a claim, the point is done
    gizmo = ws_claim(text="Gizmos are checked weekly.", src=GIZMO_SRC)
    bank = bank_of(tmp_path / "b2", [ws_claim(), gizmo])
    args[3] = str(bank)
    assert pc.main(args) == 0
    assert json.loads(out.read_text()) == []
    assert "taken again" not in capsys.readouterr().out
    # a source the library lacks gives no reason to take it again
    folder = two_source_library(tmp_path / "one", gizmo=False)
    args[1], args[3] = folder, str(bank_of(tmp_path / "b3", [ws_claim()]))
    assert pc.main(args) == 0
    assert json.loads(out.read_text()) == []


def test_select_leaves_a_point_a_pass_left_short_of_a_source_for_eight_weeks(tmp_path, capsys):
    folder = two_source_library(tmp_path)
    lib = pc.Library(folder)
    record = [entry(lib, point="WID-01a#1", decision=TWO_DECISION)]
    bank = bank_of(tmp_path, [ws_claim()], record)
    out = tmp_path / "points.json"
    args = ["select", folder, "--bank", str(bank), "--out", str(out)]
    assert pc.main(args + ["--date", DAY]) == 0
    assert json.loads(out.read_text()) == []
    said = capsys.readouterr().out
    assert "1 held back, left empty by a pass: WID-01a#1" in said and "taken again" not in said
    assert pc.main(args + ["--date", "2031-04-27"]) == 0
    assert json.loads(out.read_text()) == ["WID-01a#1"]


def test_the_input_of_a_point_taken_again_names_the_source_to_read_and_its_room(tmp_path):
    lib = pc.Library(two_source_library(tmp_path))
    out = tmp_path / "batch"
    have = [ws_claim(text="Sprocket fact number %d." % k) for k in range(3)]
    pc.gather(lib, ["WID-01a#1"], str(out), claims=have, decisions={"WID-01a#1": TWO_DECISION})
    text = (out / "in" / "WID-01a#1.txt").read_text(encoding="utf-8")
    assert "SOURCES WITHOUT A CLAIM: %s" % GIZMO in text
    assert "ROOM: the bank already holds 3 passage claim(s)" in text and "at most 7 here" in text
    meta = json.loads((out / "meta.json").read_text())["WID-01a#1"]
    assert meta["uncovered"] == [GIZMO]
    assert [d["names"] for d in meta["docs"]] == [[OLD_WS], [GIZMO]]
    # a point with no passage claim yet: every source is to be read, nothing to say
    pc.gather(lib, ["WID-01a#1"], str(out), claims=[], decisions={"WID-01a#1": TWO_DECISION})
    text = (out / "in" / "WID-01a#1.txt").read_text(encoding="utf-8")
    assert "SOURCES WITHOUT A CLAIM" not in text and "ROOM:" not in text


DOCS = [
    {"tag": OLD_WS, "named": OLD_WS, "names": [OLD_WS]},
    {"tag": GIZMO, "named": GIZMO, "names": [GIZMO]},
]


def short_batch(tmp_path, claims, log="t0\nt1\n1\n", docs=DOCS):
    """A batch of one point, WID-01a#1 (two named sources), with `claims` written; finished
    unless `log` holds only its start line."""
    folder = tmp_path / "batch"
    for sub in ("out", "log"):
        (folder / sub).mkdir(parents=True)
    meta = {"WID-01a#1": {"point": "WID-01a#1", "decision": TWO_DECISION, "docs": docs}}
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (folder / "out" / "WID-01a#1.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in claims), encoding="utf-8"
    )
    (folder / "log" / "WID-01a#1.txt").write_text(log, encoding="utf-8")
    return folder


def test_a_pass_that_left_a_source_without_a_claim_is_reported_and_recorded(tmp_path, capsys):
    folder = two_source_library(tmp_path)
    lib = pc.Library(folder)
    batch = short_batch(tmp_path, [ws_claim()])
    rep = pc.report(str(batch))
    assert rep["short"] == {"WID-01a#1": [GIZMO]} and rep["empty"] == []
    # the bank's claim from the other source covers it
    gizmo = ws_claim(text="Gizmos are checked weekly.", src=GIZMO_SRC)
    assert pc.report(str(batch), bank=[gizmo])["short"] == {}
    bank = bank_of(tmp_path, [])
    root = tmp_path / "clone"
    args = ["empty", folder, str(batch), "--bank", str(bank), "--date", DAY, "--write", str(root)]
    assert pc.main(args) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["recorded"] == ["WID-01a#1"] and said["short"] == ["WID-01a#1"]
    got = json.loads((root / "empty" / "WID" / "WID-01a.jsonl").read_text(encoding="utf-8"))
    assert got == entry(lib, point="WID-01a#1", decision=TWO_DECISION)
    # a later pass of the record's point (or another way in) gives the source a claim: it is
    # taken out; a passage claim from the first source alone does not take it out
    bank = bank_of(tmp_path / "b2", [ws_claim()], [got])
    batch2 = tmp_path / "b2" / "batch"
    batch2.mkdir()
    (batch2 / "meta.json").write_text("{}", encoding="utf-8")
    args[2], args[4] = str(batch2), str(bank)
    assert pc.main(args) == 0
    assert json.loads(capsys.readouterr().out)["removed"] == []
    bank = bank_of(tmp_path / "b3", [ws_claim(), gizmo], [got])
    args[4] = str(bank)
    assert pc.main(args) == 0
    assert json.loads(capsys.readouterr().out)["removed"] == ["WID-01a#1"]


def test_lapsed_points_come_first_then_points_short_of_a_source_then_the_preferred():
    # #617's review: lapsed (#546) and short (#581) points were shuffled in one group, so with a
    # small -n a lapsed point could lose its place
    decisions = {p: "x" for p in ("WID-01a#1", "WID-01a#2", "ID-01a#1", "WID-02a#1")}
    bank = [ws_claim(p) for p in ("WID-01a#1", "WID-01a#2")]
    for seed in range(20):
        pick = lambda n, seed=seed: pc.select(  # noqa: E731 - a probe
            decisions, bank, n, {"ID"}, seed=seed, again={"WID-01a#1"}, short={"WID-01a#2"}
        )
        assert pick(1) == ["WID-01a#1"]
        assert pick(2) == ["WID-01a#1", "WID-01a#2"]
        assert pick(3) == ["ID-01a#1", "WID-01a#1", "WID-01a#2"]
    # a point both lapsed and short is taken once; a passed point neither is not taken
    both = pc.select(decisions, bank, 4, again={"WID-01a#2"}, short={"WID-01a#2"})
    assert both == ["ID-01a#1", "WID-01a#2", "WID-02a#1"]


def test_a_point_never_passed_is_not_short_and_stays_behind_the_preferred(tmp_path, capsys):
    # #617's review: without the rule that a short point has had a pass, every unread point
    # would join the short group, ahead of --prefer
    cards = [
        ("WID-01a#1", TWO_DECISION, OLD_WS, []),
        ("WID-01a#2", TWO_DECISION, OLD_WS, []),
        ("ID-01a#1", TWO_DECISION, OLD_WS, []),
    ]
    docs = [(OLD_WS, 2031, ws_pages(), {}), (GIZMO, 2030, gizmo_pages(), {})]
    folder = make_library(tmp_path, docs, cards)
    out = tmp_path / "points.json"
    bank = bank_of(tmp_path, [ws_claim()])
    for seed in ("1", "2", "3", "4"):
        args = ["select", folder, "--bank", str(bank), "--out", str(out), "-n", "2"]
        assert pc.main(args + ["--prefer", "ID", "--seed", seed, "--date", DAY]) == 0
        assert json.loads(out.read_text()) == ["ID-01a#1", "WID-01a#1"]
        said = capsys.readouterr().out
        assert "1 taken again for a named source with no claim: WID-01a#1 (%s)" % GIZMO in said


def test_a_point_the_reader_did_not_finish_is_not_short(tmp_path, capsys):
    folder = two_source_library(tmp_path)
    batch = short_batch(tmp_path, [ws_claim()], log="t0\n")
    assert pc.report(str(batch))["short"] == {}
    bank = bank_of(tmp_path, [])
    root = tmp_path / "clone"
    args = ["empty", folder, str(batch), "--bank", str(bank), "--date", DAY, "--write", str(root)]
    assert pc.main(args) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["recorded"] == said["short"] == [] and said["files"] == []


def test_short_is_known_by_the_library_in_empty_and_by_the_gathered_sources_in_report(
    tmp_path, capsys
):
    # a meta.json from before #581 has no `names`: the tag and the named tag stand for them
    old_docs = [{k: d[k] for k in ("tag", "named")} for d in DOCS]
    batch = short_batch(tmp_path, [ws_claim()], docs=old_docs)
    assert pc.report(str(batch))["short"] == {"WID-01a#1": [GIZMO]}
    # `empty` reads the sources from the library, not from what the batch gathered
    batch = short_batch(tmp_path / "b", [ws_claim()], docs=[])
    assert pc.report(str(batch))["short"] == {}
    folder = two_source_library(tmp_path)
    bank = bank_of(tmp_path, [])
    root = tmp_path / "clone"
    args = ["empty", folder, str(batch), "--bank", str(bank), "--date", DAY, "--write", str(root)]
    assert pc.main(args) == 0
    assert json.loads(capsys.readouterr().out)["short"] == ["WID-01a#1"]


def test_one_document_named_twice_is_one_source_without_a_claim(tmp_path):
    lib = pc.Library(two_source_library(tmp_path))
    doc = lib.doc_of(GIZMO)
    lib.docs[doc]["also"] = ["XY gizmo guide 2030"]
    lib.by_tag[pc.ei().tag_key("XY gizmo guide 2030")] = doc
    tags = [OLD_WS, GIZMO, "XY gizmo guide 2030"]
    assert pe.library_names(lib, tags) == {OLD_WS: [OLD_WS], GIZMO: [GIZMO, "XY gizmo guide 2030"]}
    assert pe.uncovered(lib, "WID-01a#1", tags, [ws_claim()]) == [GIZMO]
    alias = ws_claim(text="Gizmos are checked weekly.", src=dict(GIZMO_SRC, title=tags[2]))
    assert pe.uncovered(lib, "WID-01a#1", tags, [ws_claim(), alias]) == []


def test_a_point_with_only_a_neighbours_claim_is_told_no_source_to_read_first(tmp_path):
    lib = pc.Library(two_source_library(tmp_path))
    out = tmp_path / "batch"
    nbr = ws_claim()
    nbr["id"] = pc.claim_id("WID-01a#1", nbr["statement"], neighbour=True)
    pc.gather(lib, ["WID-01a#1"], str(out), claims=[nbr], decisions={"WID-01a#1": TWO_DECISION})
    text = (out / "in" / "WID-01a#1.txt").read_text(encoding="utf-8")
    assert "SOURCES WITHOUT A CLAIM" not in text and "ROOM: the bank already holds 1" in text
    assert json.loads((out / "meta.json").read_text())["WID-01a#1"]["uncovered"] == []


def test_the_record_keeps_a_point_left_empty_again_and_one_whose_sources_are_gone(tmp_path, capsys):
    folder = two_source_library(tmp_path)
    lib = pc.Library(folder)
    gizmo = ws_claim(text="Gizmos are checked weekly.", src=GIZMO_SRC)
    # a point of the record read again, its reader writing nothing although the bank holds a
    # claim from each source: recorded once more (one more try), not also taken out
    mine = entry(lib, point="WID-01a#1", decision=TWO_DECISION, date="2031-01-04")
    # a point of the record whose named source the library no longer holds and that has no
    # claim: nothing covers it, so it stays
    gone = {"point": "WID-01a#7", "date": "2031-01-04", "tries": 1, "sources": {"ZZ 2020": None}}
    bank = bank_of(tmp_path, [ws_claim(), gizmo], [mine, gone])
    batch = short_batch(tmp_path, [])
    root = tmp_path / "clone"
    args = ["empty", folder, str(batch), "--bank", str(bank), "--date", DAY, "--write", str(root)]
    assert pc.main(args) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["recorded"] == ["WID-01a#1"] and said["removed"] == []
    got = [
        json.loads(x)
        for x in (root / "empty" / "WID" / "WID-01a.jsonl").read_text().split("\n")
        if x
    ]
    assert [(e["point"], e["tries"]) for e in got] == [("WID-01a#1", 2), ("WID-01a#7", 1)]
