# SPDX-License-Identifier: MIT
"""Issues #517, #546 and #561: `passage_editions.py`, the successors on record, the points
written again after a lapse, and the newer editions to confirm (moved from
tests/test_passage_claims.py with the functions).
Every text here is generated in a guideline's shape ("widgets", "sprockets", "gizmos"); none is
a guideline's."""

import json
import os

from conftest import load_script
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
