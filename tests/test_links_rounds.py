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
    assert in_use(r.state()) == []
    assert closed["cards_lost"] == {
        "count": 1,
        "line": "1 card from this round is held back until written anew: the fact stands, but the round asked "
        "for more than it supports.",
    }
    (card,) = r.state()["cards_unsigned"]
    assert card["doubt"] == card["limited"] == PLAYED_DAY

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
        assert cme.cards_unsigned(st) == [was] and was["doubt"] == was["limited"] == PLAYED_DAY
        # as for a card in doubt because its claim is: that one the signature lets go
        (plain,) = st["cards_unsigned"]
        plain.pop("limited")
        cme.settle_unsigned_cards(st, doc, datetime.date.fromisoformat(SECOND_DAY))
        assert bool(cme.cards_unsigned(st)[0].get("doubt")) is (settled == "doubt")


@pytest.mark.parametrize("found", ["signed", "open"])
def test_a_card_held_back_stays_so_with_an_older_install_in_between(
    tmp_path, monkeypatch, hub, found
):
    """One from before links lets it go when it finds the claim sound, and does not know why it was held."""
    r = Rounds(tmp_path, monkeypatch, "folder", hub)
    r.prepare(DAY, dose_brought)
    r.play(PLAYED_DAY, dispute())
    st = r.state()
    (held,) = [dict(e) for e in st["cards_unsigned"]]
    (e,) = st["cards_unsigned"]  # what settle_unsigned_cards did before #942
    del e["doubt"]
    if found == "signed":
        e["signed"] = SECOND_DAY
    path = r.w.store("data", "state.json")
    cme.save_json(st, path)
    r.at.open(day=SECOND_DAY)
    assert r.w.run_json("--today", SECOND_DAY, "prepare", "--work", r.w.path)["ok"]
    plan = r.w.read_json("next", "plan.json")
    assert [x["fact"] for x in plan["cards_rewrite"]] == [held["fact"]]
    st = cme.make_current(st)
    assert st["cards_unsigned"] == [held]
    # and with its claim contested later it is in doubt as any other
    cme.settle_unsigned_cards(
        st, {"settled": {held["fact"]: "doubt"}}, datetime.date.fromisoformat(SECOND_DAY)
    )
    assert st["cards_unsigned"][0]["doubt"]


@pytest.mark.parametrize("place", PLACES)
def test_a_dispute_corrected_after_its_link_was_filed_takes_the_link_back(
    tmp_path, monkeypatch, hub, place
):
    r = Rounds(tmp_path, monkeypatch, place, hub)
    r.prepare(DAY, dose_brought)
    _, closed = r.play(PLAYED_DAY, dispute())
    assert closed["for_bank"]["links"] == 1
    if (
        place != "repository"
    ):  # the page takes it in at the next preparation: until then it is not in the bank
        out = r.close(dispute(outcome="upheld"))
        assert "links_undone" not in out.get("for_bank", {})
        assert "claims_links" not in r.state()
        assert not [e for e in r.state().get("cards_unsigned") or [] if e.get("limited")]
        return
    (link,) = hub.rows(cme.BANK_LINKS)
    out = r.close(dispute(outcome="upheld"))
    assert out["for_bank"]["links_undone"] == 1 and "links" not in out["for_bank"]
    assert hub.rows(cme.BANK_LINKS) == [dict(link, undone=PLAYED_DAY)]
    (card,) = r.state()["cards_unsigned"]  # and its card comes back with it
    assert "doubt" not in card and "limited" not in card and "cards_lost" not in out
    again = r.close(dispute(outcome="upheld"))  # run once more: nothing new
    assert hub.rows(cme.BANK_LINKS) == [dict(link, undone=PLAYED_DAY)] and again["for_bank"]
    out = r.close(dispute())  # and corrected back: the bank keeps what was taken back
    assert [x for x in out["warnings"] if "does not count" in x]
    assert hub.rows(cme.BANK_LINKS) == [dict(link, undone=PLAYED_DAY)]
