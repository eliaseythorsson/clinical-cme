# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""A round an older engine saves after the cards moved to the main page (ADR 0042): that engine knows
no `deck.home`, sends the cards to the old deck and calls them sent. The next engine that knows the home
owes them to the page again. One test plays the older engine itself, where git has it."""

import copy
import io
import json
import os
import shutil
import subprocess
import tarfile

import pytest

import conftest
from conftest import ROOT
from examples import cme
from test_deck import DAY, SUMMARY, URL, close, page_round

OLDER = "4301f42"  # the last engine without `deck.home`


def moved(**deck):
    """A ledger whose cards were moved to the page with S0001 and S0002 sent."""
    st = cme.new_state(cme.parse_date(DAY))
    st["deck"] = dict({"url": URL, "sessions": ["S0001", "S0002"], "owed": []}, **deck)
    cme.set_deck_home(st, "page", None, cme.parse_date(DAY))
    return st


def by_an_older_engine(st, sent, **deck):
    """What an engine without a home leaves of `deck`: rebuilt from the keys it knows, its own
    round files noted as sent, the link of the page it used."""
    st = copy.deepcopy(st)
    led = {k: v for k, v in st["deck"].items() if k != "home"}
    led.update(url=URL, sessions=led["sessions"] + list(sent), **deck)
    st["deck"] = led
    return st


def test_a_round_it_saved_is_owed_to_the_page_again_and_said_once():
    st = cme.make_current(by_an_older_engine(moved(), ["S0003", "S0003-rq"]))
    led = st["deck"]
    assert cme.deck_home(st) == led["home"] == "page" and led["url"] is None
    assert led["sessions"] == ["S0001", "S0002"] and led["owed"] == ["S0003", "S0003-rq"]
    assert cme.deck_owed(st, None) == ["S0003"]
    again = cme.make_current(copy.deepcopy(st))
    assert again == st and not cme.shape_problems(st)


def test_nothing_is_owed_again_when_this_engine_wrote_last_or_the_round_was_sent():
    st = moved()
    assert cme.make_current(copy.deepcopy(st))["deck"] == st["deck"]
    st = cme.make_current(by_an_older_engine(moved(), []))  # a setting changed there: no round
    assert st["deck"]["owed"] == [] and st["deck"]["sessions"] == ["S0001", "S0002"]
    own = cme.new_state(cme.parse_date(DAY))
    own["deck"] = {"url": URL, "sessions": ["S0001"], "owed": []}  # never moved
    assert cme.make_current(copy.deepcopy(own))["deck"] == own["deck"]


def test_the_lists_it_sent_elsewhere_are_owed_again_and_the_pages_signing_stands():
    st = moved()
    st["cards_on_page"]["page_signing"] = "2026-12-01T00:00:00.000Z"
    old = by_an_older_engine(st, [], suspended=["x@S0001"], replies_sent=["y"], signing_was="z")
    led = cme.make_current(old)["deck"]
    assert led["signing"] == "2026-12-01T00:00:00.000Z"
    assert not {"suspended", "replies_sent", "signing_was", "signed_sent"} & set(led)


def test_a_rewrite_it_sent_overnight_is_asked_for_again_with_its_card_aside():
    fact = "a/b/c"
    st = by_an_older_engine(
        moved(), ["S0003-rw"], rewrite_sent={fact: "S0003-rw"}, suggest_done={fact: "text"}
    )
    st = cme.make_current(st)
    led = st["deck"]
    assert "S0003-rw" not in led["sessions"] + led["owed"]  # no document holds it
    assert [e["fact"] for e in cme.cards_rewrite(st)] == [fact]
    assert cme.deck_rewrites_sent(st)  # aside until its rewrite comes, never the outdated text
    assert led["suggest_done"] == {}
    # the page's next summary, which never heard of the file, changes nothing of that
    summary = dict(SUMMARY, merged=["S0001"], suspended=[{"fact": fact, "reason": "flagged"}])
    cme.deck_feedback(st, summary, cme.parse_date(DAY))
    assert [e["fact"] for e in cme.cards_rewrite(st)] == [fact]
    # written again in a round of this engine: no longer asked for
    st["deck"]["rewrite_sent"][fact] = "S0004-rw"
    cme.deck_feedback(st, summary, cme.parse_date(DAY))
    assert cme.cards_rewrite(st) == [] and st["cards_on_page"]["lost"] == []


def test_cards_from_past_rounds_it_made_may_be_made_again():
    st = moved()
    gap = {"id": "G0004", "topic": "CARD-03", "gap": "g", "source": ["graded"]}
    st.update(
        card_backfill={"date": DAY},
        fact_gap_pass={"date": DAY, "closed": [dict(gap, label="x")]},
        card_facts={"a/b/c": ["backfill"], "a/b/d": ["S0001", "backfill-gaps"]},
        resolved=[{"id": "G0004", "topic": "CARD-03", "closed_by": "cards"}],
    )
    st = cme.make_current(by_an_older_engine(st, ["backfill", "backfill-gaps"]))
    assert "card_backfill" not in st and "fact_gap_pass" not in st
    assert st["card_facts"] == {"a/b/d": ["S0001"]}
    assert st["gaps"] == [gap] and st["resolved"] == []


def test_what_the_page_was_sent_is_noted_with_every_round_of_a_new_learner_too(tmp_path):
    rnd = page_round(tmp_path, home=None)
    rnd.save()
    st = rnd.read_json("publish", "data", "state.json")
    assert st["cards_on_page"]["sent"] == st["deck"]["sessions"] == ["S0001"]
    st = cme.make_current(by_an_older_engine(st, ["S0002"]))
    assert st["deck"]["owed"] == ["S0002"] and cme.deck_home(st) == "page"


def older_engine(tmp_path):
    tar = subprocess.run(
        ["git", "-C", ROOT, "archive", OLDER, "plugins/clinical-cme/skills/clinical-cme/scripts",
         "plugins/clinical-cme/skills/clinical-cme/templates", "plugins/clinical-cme/hooks"],
        capture_output=True,
    )  # fmt: skip
    if tar.returncode:
        pytest.skip("git has no %s here (a shallow clone)" % OLDER)
    with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as fh:
        fh.extractall(tmp_path / "older", filter="data")
    return str(tmp_path / "older" / "plugins/clinical-cme/skills/clinical-cme/scripts/cme.py")


def test_the_older_engine_itself_saves_a_round_and_the_next_close_brings_its_cards(
    tmp_path, monkeypatch
):
    cme_py = older_engine(tmp_path)
    home = tmp_path / "w"
    home.mkdir()
    rnd = page_round(home, home=None, deck={"url": URL, "sessions": ["S0000"]})
    rnd.run_json("--today", DAY, "settings", "--work", rnd.path, "--deck-home", "page")
    with monkeypatch.context() as m:
        m.setattr(conftest, "CME", cme_py)
        out = rnd.run_json(
            "--today", DAY, "save", "--work", rnd.path,
            "--deck", json.dumps({"url": URL, "summary": SUMMARY}),
        )  # fmt: skip
        assert "cards/S0001.json" in [f["as"] for f in out["deck"]["files"]]  # to the old deck
        close(rnd)
    shutil.copytree(rnd.pub(), rnd.store(), dirs_exist_ok=True)
    st = rnd.read_ledger()
    assert st["deck"]["owed"] == [] and "home" not in st["deck"]
    # the next device has this engine: its next save brings the cards, from the session document
    rnd.forget_job()
    rnd.open("--version", "9", today=DAY)
    assert cme.deck_owed(cme.make_current(rnd.read_ledger()), None) == ["S0001"]
    rnd.start("2026-11-20", "--version", "9")
    info = rnd.read_json("work.json")
    led = cme.make_current(rnd.read_ledger())
    cme.write_deck(rnd.path, info, led, "S0002", [], None, cme.parse_date(DAY))
    sent = rnd.read_json("publish", "cards", "S0001.json")["cards"]
    assert len(sent) == 3 and led["deck"]["owed"] == []
    assert rnd.read_json("publish", "cards", "index.json")["sessions"] == ["S0000", "S0001"]
    assert not os.path.exists(rnd.p("deck", "cards", "S0002.json"))
