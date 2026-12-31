# SPDX-License-Identifier: MIT
"""Issue #942, the whole path by the real commands: a round is closed with a dispute in which the demand was at
fault, and the next round on that sub-topic is given the claim with what limits it, first. The claim stands as it
did, the card that may teach the demand is held back until it is written anew, and the owner of the bank takes
the link back with one command. The bank lies on the page, in a folder, in a repository.

The rounds, the learner and the widgets are those of test_dispute_own_dose.py."""

import datetime
import json

import pytest

from examples import cme
from test_claims_submit import PLAYED_DAY
from test_dispute_own_dose import (
    DOSE_ID,
    SECOND_DAY,
    SID,
    Rounds,
    dose_again,
    dose_brought,
    in_use,
)
from test_dispute_own_dose import dispute as claim_at_fault
from test_finish_prepare import DAY
from test_own_bank import bring
from test_own_bank import hub as hub  # a fixture

PLACES = ("page", "folder", "repository")


def dispute(**fields):
    more = {"fault": "demand", "demand": "Repeat the electrocardiogram", "limited_by": "qc1"}
    return dict(claim_at_fault(), **dict(more, **fields))


def offered(r, day):
    """The same once the bank was read for the next round."""
    r.fetch(day)
    return plan_claims(r)


def plan_claims(r):
    """The claims of the plan's items on the sub-topic, and the file."""
    doc = r.w.read_json("next", "claims_plan.json")
    return [i["claims"] for i in doc["items"] if i["subtopic"] == SID], doc


def bank_command(r, *argv):
    """`bank` with what it asks for brought first, as the assistant does."""
    out = r.w.run_json("bank", "--work", r.w.path, *argv)
    if out.get("then"):
        bring(r.at, out.get("read") or [])
        if out.get("run"):
            assert r.hub.sh(out["run"])[0] == 0
        out = r.w.run_json("bank", "--work", r.w.path, *argv)
    return out


@pytest.mark.parametrize("place", PLACES)
def test_the_next_round_is_given_the_claim_with_what_limits_it(tmp_path, monkeypatch, hub, place):
    r = Rounds(tmp_path, monkeypatch, place, hub)
    r.prepare(DAY, dose_brought)
    saved, closed = r.play(PLAYED_DAY, dispute())
    assert saved["cards"]["released"] == 1
    assert closed["for_bank"]["links"] == 1 and closed["for_bank"]["disputed"] == 0
    # this round's card on it is not handed over, and no other card uses it
    assert in_use(r.state()) == [] and closed["cards_lost"]
    (card,) = r.state()["cards_unsigned"]
    assert card["doubt"] and card["limited"] is True

    seen = bank_command(r, "--links")  # filed by the next preparation, or by the hub at once
    assert ("waiting" in seen, len(seen["links"])) == (
        (False, 1) if place == "repository" else (True, 0)
    )
    r.prepare(SECOND_DAY, dose_again(False))
    items, doc = plan_claims(r)
    assert items and "`linked`" in doc["note"]
    for claims in items:
        by = {c["id"]: c for c in claims}
        (limiting,) = by[DOSE_ID]["limited_by"]
        assert list(by)[0] == limiting != DOSE_ID
        assert by[limiting]["linked"]["limits"] == [DOSE_ID]
        assert by[DOSE_ID]["standing"] != "contested"
    plan = r.w.read_json("next", "plan.json")
    (anew,) = [e for e in plan["cards_rewrite"] if e["fact"] == card["fact"]]
    assert anew["claims"] == [DOSE_ID] and "limits them" in anew["how"]

    # what the bank has: one link, no dispute, and the owner's way back
    (row,) = bank_command(r, "--links")["links"]
    assert row["limits"].startswith(DOSE_ID) and row["claim"] == limiting and "undone" not in row
    out = bank_command(r, "--unlink", row["id"])
    assert out["unlinked"] == row["id"]
    r.published(out)
    items, doc = offered(r, "2026-12-05")
    assert not [c for claims in items for c in claims if "linked" in c or "limited_by" in c]
    (row,) = bank_command(r, "--links")["links"]
    assert row["undone"].startswith("2026" if place == "repository" else "on its way")
    if place == "repository":
        argv = ("bank", "--work", r.w.path, "--unlink", row["id"])
        assert "taken back already" in json.loads(r.w.run(*argv, ok=False).stdout)["error"]


@pytest.mark.parametrize("place", ["page", "repository"])
def test_a_reflection_given_in_another_conversation_makes_the_link_as_well(
    tmp_path, monkeypatch, hub, place
):
    r = Rounds(tmp_path, monkeypatch, place, hub)
    r.prepare(DAY, dose_brought)
    r.save(PLAYED_DAY)
    sid = r.state()["sessions"][-1]["id"]
    doc = r.later(sid)
    names = [row["claim"].partition("@")[0] for row in doc["claims_held"].values()]
    other = next(x for x in names if x != DOSE_ID)
    closed = r.close(dispute(limited_by=other))
    assert closed["for_bank"]["links"] == 1
    items, _ = offered(r, SECOND_DAY)
    assert items and all(c[0]["id"] == other for c in items)


def test_a_card_held_back_is_let_go_by_a_card_written_anew_and_by_no_signature(
    tmp_path, monkeypatch, hub
):
    r = Rounds(tmp_path, monkeypatch, "folder", hub)
    r.prepare(DAY, dose_brought)
    r.play(PLAYED_DAY, dispute())
    for settled in ("signed", "open", "doubt"):  # whatever the next preparation finds of its claim
        st = r.state()
        (was,) = [dict(e) for e in cme.cards_unsigned(st)]
        doc = {"settled": {was["fact"]: settled}}
        cme.settle_unsigned_cards(st, doc, datetime.date.fromisoformat(SECOND_DAY))
        assert cme.cards_unsigned(st) == [was] and was["doubt"] and was["limited"] is True
        # as for a card in doubt because its claim is: that one the signature lets go
        (plain,) = st["cards_unsigned"]
        plain.pop("limited")
        cme.settle_unsigned_cards(st, doc, datetime.date.fromisoformat(SECOND_DAY))
        assert bool(cme.cards_unsigned(st)[0].get("doubt")) is (settled == "doubt")
