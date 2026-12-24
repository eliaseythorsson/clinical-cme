# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Edges of the flashcards found in the step-by-step review: a rewrite always reaches the deck, and
an outdated card never comes back before it; a card waiting for a signature may be an update; a card
asked for at the close and one split from a statement count for a changed source; a rewritten card
may struggle again; a deck left open takes in what another device did."""

import copy
import json
import os
from pathlib import Path

from examples import cme
from test_cards import card
from test_cards_waiting import FACT, entry, seed, with_waiting
from test_changed_sources import NEW, OLD
from test_changed_sources import ledger as citing
from test_deck import SUMMARY, URL, close, core, page, page_round, round_card, round_files
from test_deck_feedback import HEME, NEURO, flagged, lapsed, ledger
from test_deck_suggest import prepared_with
from test_requested_cards import ASKED, ask, with_cards
from test_work_folder import rnd  # noqa: F401  (the fixture)

TODAY = cme.parse_date("2026-12-22")


def with_deck(**deck):
    st = cme.make_current(cme.new_state(cme.parse_date("2026-11-01")))
    st["deck"] = dict({"url": URL, "sessions": [], "owed": []}, **deck)
    return st


def released(fact, **more):
    return dict(
        {"fact": fact, "session": "S0002", "topic": "HEME-01", "tags": ["HEME-01"]},
        **dict({"update": True, "item": cme.REWRITE_ITEM, "guideline": None}, **more),
    )


# ---- the rewrites sent when a round is prepared


def rewrite_files(out):
    return {f["as"]: f["path"] for f in out["deck"]["files"] if "-rw" in f["as"]}


def test_a_round_prepared_twice_sends_its_second_rewrites_in_a_file_of_their_own(tmp_path):
    """The deck reads each file once: under the first one's name the second is never read."""
    rnd = page_round(tmp_path)
    rnd.save()
    deck = {"url": URL, "summary": dict(SUMMARY, suspended=flagged(HEME))}
    close(rnd, deck)
    first = prepared_with(rnd, card("rewrite", HEME, update="yes"), [HEME], deck)[1]
    assert list(rewrite_files(first)) == ["cards/S0002-rw.json"]
    again = rnd.run_json(
        "--today", "2026-11-05", "finish-prepare", "--work", rnd.path, "--deck", json.dumps(deck)
    )
    assert list(rewrite_files(again)) == ["cards/S0002-rw.json"]  # run again: the same file
    # set aside, and prepared anew under the same round id, with another card to rewrite
    st = ledger(rnd)
    st["deck"]["rewrite"] = [{"fact": NEURO, "reason": "flagged", "tags": ["NEURO-04"]}]
    rnd.write(os.path.join("publish", "data", "state.json"), st)
    other = card("rewrite", NEURO, topic="NEURO-04", update="yes")
    second = prepared_with(rnd, other, [NEURO], deck)[1]
    files = rewrite_files(second)
    assert list(files) == ["cards/S0002-rw2.json"]
    sent = json.loads(Path(files["cards/S0002-rw2.json"]).read_text())
    assert [(c["fact"], c["session"]) for c in sent["cards"]] == [(NEURO, "S0002-rw2")]
    led = ledger(rnd)["deck"]
    assert led["rewrite_sent"] == {HEME: "S0002-rw", NEURO: "S0002-rw2"}
    assert led["sessions"][-2:] == ["S0002-rw", "S0002-rw2"]


# ---- an outdated card stays aside until its rewrite is in


def test_the_deck_keeps_an_outdated_card_aside_until_its_rewrite_is_in(tmp_path):
    st = with_deck(rewrite=[], suspended=["x@S0001"])
    cme.deck_rewritten(st, "S0002", [released(HEME)])
    assert cme.deck_rewrites_sent(st) == [
        {"id": cme.deck_card_id(HEME), "fact": HEME, "session": "S0002"}
    ]
    old = dict(round_card(1, fact=HEME), session="S0001")
    new = dict(old, session="S0002", update=True, released="2026-12-22")
    out = core(
        tmp_path,
        """
      const old = Object.assign(DeckCore.fromRound(%s, "2026-11-20", 0), {suspended: "source_changed"});
      const sent = %s, now = DeckCore.merge(old, %s, "2026-12-22", 0);
      [DeckCore.applySuspensions([old], [], sent).length, DeckCore.applySuspensions([old], []).length,
       now.suspended, DeckCore.applySuspensions([now], [], sent).length]"""
        % (json.dumps(old), json.dumps(cme.deck_rewrites_sent(st)), json.dumps(new)),
    )
    assert out == [0, 1, False, 0]


def test_the_page_holds_the_card_when_the_file_of_its_rewrite_is_missing(tmp_path):
    files = round_files(tmp_path, {"S0001": [dict(round_card(1, fact=HEME), session="S0001")]})
    path = os.path.join(str(files), "cards", "suspended.json")
    cid = cme.deck_card_id(HEME)

    def put(**doc):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(dict({"schema": 1}, **doc), fh)

    put(cards=[{"id": cid, "fact": HEME, "session": "S0001", "reason": "source_changed"}])
    db = page(tmp_path, db={}, files=files)["db"]
    assert db["cards/" + cid]["suspended"] == "source_changed"
    put(cards=[], rewritten=[{"id": cid, "fact": HEME, "session": "S0002"}])
    db = page(tmp_path, db=db, files=files)["db"]
    assert db["cards/" + cid]["suspended"] == "source_changed"
    put(cards=[])  # the finding was taken back
    assert page(tmp_path, db=db, files=files)["db"]["cards/" + cid]["suspended"] is False


def test_write_deck_lists_the_rewrites_on_their_way_beside_the_suspensions(tmp_path):
    st = with_deck(rewrite=[], suspended=["x@S0001"])
    cards = [released(HEME)]
    cme.deck_rewritten(st, "S0002", cards)
    out = cme.write_deck(str(tmp_path), {}, st, "S0002", cards, None, TODAY)
    doc = json.loads(
        Path({f["as"]: f["path"] for f in out["files"]}["cards/suspended.json"]).read_text()
    )
    assert doc["cards"] == [] and [r["fact"] for r in doc["rewritten"]] == [HEME]


# ---- a file the deck never got


def feed(st, **summary):
    return cme.deck_feedback(st, dict(SUMMARY, **summary), TODAY, "S0004")


def test_a_round_whose_file_never_reached_the_deck_is_owed_again_once():
    st = with_deck(sessions=["S0001", "S0002", "S0003"])
    feed(st, merged=["S0001", "S0003"])  # the deck reads them in order: S0002 was not there
    assert st["deck"]["owed"] == ["S0002"]
    st["deck"]["owed"] = []  # sent again
    feed(st, merged=["S0001", "S0003"])
    assert st["deck"]["owed"] == []
    # one after the last read is only not read yet, and a new deck has none of the old rounds
    for merged in (["S0001", "S0002"], ["S0003"], []):
        st = with_deck(sessions=["S0001", "S0002", "S0003"])
        feed(st, merged=merged)
        assert st["deck"]["owed"] == []


def test_cards_asked_for_whose_file_never_reached_the_deck_are_sent_again(tmp_path):
    """They go in a file of their own (`-rq`): lost, only the round's own file was looked for."""
    st = with_deck(sessions=["S0001", "S0002", "S0002-rq", "S0003"])
    feed(st, merged=["S0001", "S0002", "S0003"])
    assert st["deck"]["owed"] == ["S0002-rq"]
    assert cme.deck_owed(st, "S0004") == ["S0002"]  # the session document that holds them
    # not read: still owed, by the name of the document to read
    out = cme.write_deck(
        str(tmp_path), {}, copy.deepcopy(st), "S0004", [released(NEURO)], None, TODAY
    )
    assert out["owed"] == ["S0002"]
    docs = tmp_path / "publish" / "data" / "sessions"
    docs.mkdir(parents=True)
    cards = [released(HEME, requested=False), released(NEURO, requested=True)]
    (docs / "S0002.json").write_text(json.dumps({"id": "S0002", "cards": cards}))
    out = cme.write_deck(str(tmp_path), {}, st, "S0004", [], None, TODAY)
    files = {f["as"]: f["path"] for f in out["files"]}
    sent = json.loads(Path(files["cards/S0002-rq.json"]).read_text())
    assert [c["fact"] for c in sent["cards"]] == [NEURO] and "cards/S0002.json" not in files
    assert st["deck"]["owed"] == []
    feed(st, merged=["S0001", "S0002", "S0003"])
    assert st["deck"]["owed"] == []  # once


def test_a_rewrite_that_never_reached_the_deck_is_asked_for_again():
    sent = {HEME: "S0002-rw", NEURO: "S0002-rw"}
    st = with_deck(sessions=["S0001", "S0002-rw", "S0003"], rewrite_sent=sent)
    st["deck"]["suggest_done"] = {NEURO: "Add the limit"}
    changed = dict(flagged(HEME)[0], reason="source_changed")
    more = {"fact": NEURO, "text": "Add the limit", "tags": ["NEURO-04"], "on": "2026-12-01"}
    feed(st, merged=["S0001", "S0003"], suspended=[changed], suggested=[more])
    asked = cme.cards_rewrite(st)
    assert [(e["fact"], e["reason"]) for e in asked] == [(HEME, "flagged"), (NEURO, "suggested")]
    # still held aside in the deck; and once written again, on its way again
    assert [r["fact"] for r in cme.deck_rewrites_sent(st)] == [HEME]
    cme.deck_rewritten(st, "S0004-rw", [released(HEME)])
    assert HEME not in [e["fact"] for e in cme.cards_rewrite(st)]


# ---- a waiting card may be an update


def waiting(**card_):
    st = with_deck()
    st["card_facts"] = {FACT: ["S0001"]}
    st["cards_waiting"] = [entry(FACT, "S0002", signed="2026-12-20", **card_)]
    return st


def test_an_update_that_waited_for_its_signature_is_released_over_the_card_it_updates():
    st = waiting(update=True)
    assert cme.release_signed_cards(copy.deepcopy(st), "S0003", TODAY)[0]["update"] is True
    cme.note_waiting_cards(st, "S0003", [], TODAY)
    assert len(st["cards_waiting"]) == 1
    del st["cards_waiting"][0]["signed"]
    assert len(cme.cards_still_waiting(st)) == 1
    # a card on the fact from its own round or a later one has taken its place
    for later in ("S0002", "S0003-rw", "S0009"):
        st = waiting(update=True)
        st["card_facts"][FACT].append(later)
        assert cme.release_signed_cards(st, "S0010", TODAY) == []
    assert cme.release_signed_cards(waiting(), "S0003", TODAY) == []  # not an update: as before


# ---- what a card cites


def test_a_card_asked_for_at_the_close_is_known_by_the_guideline_it_cites(rnd):  # noqa: F811
    with_cards(rnd).save()
    ask(rnd, card("case", ASKED, topic="GEN-11", guideline=OLD), checked=(ASKED,))
    rnd.write("B.md", "Reflection verbatim")
    rnd.close()
    cited = ledger(rnd)["cards"]["cites"][ASKED]
    assert cited["guideline"] == OLD and cited["session"] == "S0001"


def test_a_card_that_waited_counts_as_checked_when_its_own_round_was_prepared():
    """Its guideline changed while it waited for a signature: dated by the round that releases it, the
    card (a dose or threshold) went out on the outdated text and was never set aside."""
    st = with_deck()
    held = dict(entry(FACT, "S0001", signed="2026-12-20", guideline=OLD), made="2026-11-01")
    st["cards_waiting"] = [held]
    out = cme.release_signed_cards(st, "S0009", TODAY)
    plan = {"prepared": {"made": "2026-12-21"}}
    cme.note_card_sources(st, out, plan, TODAY)
    assert st["cards"]["cites"][FACT]["checked"] == "2026-11-01"
    moved = {OLD: {"status": "changed", "since": "2026-12-01"}}
    assert list(cme.changed_card_sources(st, moved)) == [FACT]
    # its rewrite, sent when the next round is prepared, was checked then
    cme.note_card_sources(st, [released(FACT, session="S0010-rw", guideline=OLD)], plan, TODAY)
    assert st["cards"]["cites"][FACT]["checked"] == "2026-12-21"
    # an entry from before `made` was kept: the day it began to wait
    st = with_deck()
    st["cards_waiting"] = [entry(FACT, "S0001", signed="2026-12-20", guideline=OLD)]
    cme.note_card_sources(st, cme.release_signed_cards(st, "S0009", TODAY), plan, TODAY)
    assert st["cards"]["cites"][FACT]["checked"] == "2026-12-01"


def test_a_statement_split_into_cards_is_no_longer_set_aside():
    old = "drug/setting"
    st = citing(**{old: (OLD, "2026-11-01")})
    st["deck"] = {
        "url": URL,
        "rewrite": [{"fact": old, "reason": "source_changed", "session": "S0001"}],
    }
    part = released(old + "/dose", update=False, replaces=old, guideline=NEW)
    cme.note_card_sources(st, [part], None, TODAY)
    cme.deck_rewritten(st, "S0002", [part])
    assert list(st["cards"]["cites"]) == [old + "/dose"] and st["deck"]["rewrite"] == []
    assert st["deck"]["rewrite_sent"] == {old: "S0002"}


# ---- a rewritten card struggles again


def test_a_card_rewritten_since_opens_a_gap_when_it_struggles_again():
    st = with_deck(sessions=["S0001", "S0002-rw"], rewrite_sent={HEME: "S0002-rw"})
    cme.ensure_topic(st, "HEME-01").update(last="2026-11-01", due="2027-03-01", attempts=1)
    st["deck"]["struggled"] = {HEME: {"lapses": 4, "gap": "G0001", "date": "2026-11-20"}}
    st["resolved"] = [{"id": "G0001", "topic": "HEME-01", "resolved": "2026-12-01"}]
    fed = feed(copy.deepcopy(st), lapsed=[lapsed(HEME, "HEME-01", 4)], merged=["S0001"])
    assert fed["gaps_opened"] == 0  # the old card's failures: answered already
    feed(st, merged=["S0001", "S0002-rw"])
    assert feed(st, lapsed=[lapsed(HEME, "HEME-01", 4)])["gaps_opened"] == 1


# ---- the deck page left open


def test_a_deck_left_open_takes_in_what_another_device_did(tmp_path):
    files = round_files(tmp_path, {"S0001": [round_card(1)]})
    path = "cards/" + round_card(1)["id"]
    db = page(tmp_path, db={}, files=files)["db"]
    theirs = page(tmp_path, db=db, files=files, actions=["show-answer", "rate-3"])["db"][path]
    away = [{"visibility": "hidden"}, {"wait": 10 * 60000}, {"put": path, "data": theirs}]
    back = [{"visibility": "visible"}, "show-answer", "rate-1"]
    out = page(tmp_path, db=db, files=files, actions=away + back)
    assert out["db"][path]["log"] == theirs["log"]  # reviewed today already: not shown again
    # a moment away changes nothing: the answer stays open
    short = [
        "show-answer",
        {"visibility": "hidden"},
        {"wait": 20000},
        {"visibility": "visible"},
        "rate-3",
    ]
    out = page(tmp_path, db=db, files=files, actions=short)
    assert len(out["db"][path]["log"]) == 1


def test_a_deck_left_open_gets_the_cards_of_a_round_played_meanwhile(tmp_path):
    files = round_files(tmp_path, {"S0001": [round_card(1)]})
    db = page(tmp_path, db={}, files=files)["db"]
    round_files(tmp_path, {"S0001": [round_card(1)], "S0002": [round_card(2, session="S0002")]})
    away = [{"visibility": "hidden"}, {"wait": 10 * 60000}, {"visibility": "visible"}]
    # (the file is there from the start here: what counts is that coming back reads the index again)
    out = page(tmp_path, db=db, files=files, actions=away)
    assert out["fetched"].count("cards/index.json") == 2
    assert "cards/" + round_card(2)["id"] in out["db"]


# ---- a card asked for on a fact that waits for a signature


def test_asking_for_a_card_does_not_get_round_the_signature_it_waits_for(rnd):  # noqa: F811
    """The round's card on a threshold was held back for a physician's signature (ADR 0033); asked
    for in the round and checked against a page, the same threshold went out as a verified card."""
    with_waiting(rnd)
    ask(rnd, card("Q1", FACT, topic="HEME-01"), checked=(FACT,))
    out = rnd.save()
    facts = [c["fact"] for c in rnd.read_json("publish", "data", "sessions", "S0001.json")["cards"]]
    assert FACT not in facts and facts
    assert [e["card"]["fact"] for e in ledger(rnd)["cards_waiting"]] == [FACT]
    assert any("1 requested card(s) were not released" in w for w in out["warnings"])
    # nor at the close
    rnd.write("B.md", "Reflection verbatim")
    rnd.close()
    facts = [c["fact"] for c in rnd.read_json("publish", "data", "sessions", "S0001.json")["cards"]]
    assert FACT not in facts


def test_nor_in_a_later_round_while_the_card_still_waits(rnd):  # noqa: F811
    seed(rnd.store("data", "state.json"), [entry(ASKED), entry(FACT)])
    ask(with_cards(rnd), card("case", ASKED, topic="GEN-11"), checked=(ASKED,)).save()
    facts = [c["fact"] for c in rnd.read_json("publish", "data", "sessions", "S0001.json")["cards"]]
    assert ASKED not in facts and FACT in facts  # the round's own card, verified, takes its place
    assert ASKED in [e["card"]["fact"] for e in ledger(rnd)["cards_waiting"]]
