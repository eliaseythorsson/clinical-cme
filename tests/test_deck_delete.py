# SPDX-License-Identifier: MIT
"""Deleting flashcards (issue #758): any card on the deck page, at any time, with Undo and Bring
back; all the old cards with several blanks at once, a copy saved first; a deleted card stays
deleted whatever a round's file brings, unless the learner asked for it; the summary names it by
fact key and the engine then neither lists, rewrites, suspends nor releases it."""

import copy
import csv
import io
import json
import shutil
from pathlib import Path

import pytest

import conftest
from examples import cme, plan_options
from test_cards import GRADES as CARD_GRADES
from test_cards import card, with_cards
from test_deck import DAY, URL, close, core, page, page_round, round_card, round_files, stored_card
from test_deck_comforts import GOOD4, TODAY, db_of, page_with_downloads, reviewed
from test_deck_feedback import ledger, summary
from test_deck_statements import KEY, statement
from test_deck_suggest import DECLINE, prepared_with
from test_requested_cards import ASKED, ask, request_card, session_cards
from test_work_folder import rnd  # noqa: F401  (the fixture)

SPLIT = "gentamicin/endocarditis/dose"  # a single fact split from the statement KEY


def blanks(tmp_path, **more):
    """The old statement's three blanks as the deck stores them, reviewed."""
    cards = core(tmp_path, "DeckCore.siblings(%s)" % json.dumps(statement(**more)))
    return [
        dict(
            dict(stored_card(1), **c),
            state="review",
            s=9.0,
            d=5.0,
            reps=2,
            lapses=1,
            last="2026-11-01",
            due="2026-11-2%d" % c["blank"],
            log=[["2026-11-01", 3, 0, 9]],
        )
        for c in cards
    ]


def cards_of(out):
    return {k[6:]: v for k, v in out["db"].items() if k.startswith("cards/")}


def text(out, *ids):
    got = [out["ids"].get(i, {"text": ""})["text"] for i in ids]  # never touched: empty
    return got[0] if len(got) == 1 else got


# ---- one card ---------------------------------------------------------------------------------------


def test_any_card_is_deleted_in_one_tap_and_undone_as_it_was(tmp_path):
    new, seen = stored_card(1), reviewed(2, GOOD4[:1], due="2026-11-20")
    db = db_of(new, seen)
    out = page(tmp_path, db=db, actions=["show-answer", "delete"])
    got = cards_of(out)[seen["id"]]  # the due card is shown first; one good answer is enough
    assert got["gone"] == TODAY and got["deleted"] == {"on": TODAY, "old": False}
    assert {k: v for k, v in got.items() if k not in ("gone", "deleted")} == seen
    assert cards_of(out)[new["id"]] == new
    assert text(out, "status", "n-total", "n-due", "n-deleted") == ["Deleted.", "1", "0", "1"]
    assert not out["ids"]["undo-bar"]["hidden"] and not out["ids"]["deleted-box"]["hidden"]
    s = out["db"]["deck/summary"]
    assert (s["deleted"], s["no_statements"]) == ([seen["fact"]], False)  # no statement ever
    back = page(tmp_path, db=db, actions=["show-answer", "delete", "undo-delete"])
    assert cards_of(back) == cards_of({"db": db}) and back["ids"]["undo-bar"]["hidden"]
    assert text(back, "n-due", "n-deleted") == ["1", "0"] and back["ids"]["deleted-box"]["hidden"]
    assert back["db"]["deck/summary"]["deleted"] == []


def test_the_front_offers_no_delete_and_the_next_review_ends_the_undo(tmp_path):
    db = db_of(stored_card(1), stored_card(2))
    assert page(tmp_path, db=db, actions=["delete"])["db"]["cards/" + stored_card(1)["id"]] == (
        stored_card(1)
    )
    out = page(tmp_path, db=db, actions=["show-answer", "delete", "show-answer", "rate-3"])
    assert out["ids"]["undo-bar"]["hidden"]
    late = page(tmp_path, db=out["db"], actions=["undo-delete"])
    assert "deleted" in cards_of(late)[stored_card(1)["id"]]


def test_a_deleted_card_is_brought_back_from_the_list_on_a_later_visit(tmp_path):
    c = reviewed(1, GOOD4, retired=True, retired_on="2026-11-01", flag={"on": "x"})
    gone = dict(c, gone=TODAY, deleted={"on": TODAY, "old": False})
    shown = page(tmp_path, db=db_of(gone))
    assert text(shown, "n-retired", "n-deleted") == ["0", "1"]
    assert 'data-id="%s"' % c["id"] in shown["ids"]["deleted-list"]["html"]
    assert c["id"] not in shown["ids"]["retired-list"]["html"]
    assert shown["ids"]["old-restore-row"]["hidden"]
    out = page(tmp_path, db=db_of(gone), actions=[{"click": "deleted-list", "data_id": c["id"]}])
    assert cards_of(out)[c["id"]] == c and text(out, "n-retired") == "1"


def test_a_statement_is_deleted_and_undone_with_all_its_blanks(tmp_path):
    db = db_of(*blanks(tmp_path))
    out = page(tmp_path, db=db, actions=["show-answer", "delete"])
    assert all(c["deleted"] for c in cards_of(out).values())
    assert text(out, "status") == "Deleted, with all 3 blanks of this card."
    assert text(out, "n-total", "n-deleted") == ["0", "1"]
    back = page(tmp_path, db=db, actions=["show-answer", "delete", "undo-delete"])
    assert cards_of(back) == cards_of({"db": db})


def test_a_card_deleted_in_a_cram_leaves_it_and_undo_puts_it_back(tmp_path):
    db = db_of(stored_card(1), stored_card(2))
    start = [{"set": "tag-filter", "value": "HEME-01"}, "cram", "show-answer", "delete"]
    out = page(tmp_path, db=db, actions=start)
    assert text(out, "cram-left") == "1"
    assert text(page(tmp_path, db=db, actions=start + ["undo-delete"]), "cram-left") == "2"


def test_a_card_of_another_tag_brought_back_in_a_cram_stays_out_of_it(tmp_path):
    other = dict(stored_card(3), tags=["NEURO-04"], topic="NEURO-04", gone=TODAY)
    other["deleted"] = {"on": TODAY, "old": False}
    same = dict(stored_card(4), gone=TODAY, deleted={"on": TODAY, "old": False})
    db = db_of(stored_card(1), other, same)
    start = [{"set": "tag-filter", "value": "HEME-01"}, "cram"]
    out = page(tmp_path, db=db, actions=start + [{"click": "deleted-list", "data_id": other["id"]}])
    assert text(out, "cram-left", "n-deleted") == ["1", "1"]  # the list as it is now
    assert other["id"] not in out["ids"]["deleted-list"]["html"]
    out = page(tmp_path, db=db, actions=start + [{"click": "deleted-list", "data_id": same["id"]}])
    assert text(out, "cram-left") == "2"


def test_a_deletion_that_failed_half_way_is_not_reversed_by_the_next_rating(tmp_path):
    db = db_of(*blanks(tmp_path))
    first, second = sorted(cards_of({"db": db}))[:2]
    act = ["show-answer", "delete"]
    out = page(tmp_path, db=db, actions=act + ["rate-3"], fail={"cards/" + second: 1})
    assert "deleted" in cards_of(out)[first] and "deleted" not in cards_of(out)[second]
    assert "Only 1 of the 3 blanks" in text(out, "status")
    assert not out["ids"]["undo-bar"]["hidden"] and out["ids"]["back"]["hidden"]  # another card
    back = page(tmp_path, db=db, actions=act + ["undo-delete"], fail={"cards/" + second: 1})
    assert cards_of(back) == cards_of({"db": db})
    # nothing written: the card stays, its answer open, and the next tap deletes it
    out = page(tmp_path, db=db, actions=act, fail={"cards/" + first: 1})
    assert text(out, "status").startswith("Could not delete") and "undo-bar" not in out["ids"]
    out = page(tmp_path, db=db, actions=act + ["delete"], fail={"cards/" + first: 1})
    assert all(c["deleted"] for c in cards_of(out).values())
    # in a cram: the blank that went leaves it
    cram = [{"set": "tag-filter", "value": "HEME-01"}, "cram"]
    out = page(tmp_path, db=db, actions=cram + act, fail={"cards/" + second: 1})
    assert text(out, "cram-left") == "2"


@pytest.mark.parametrize("tag, opens", [("BODY", True), ("BUTTON", False), ("SUMMARY", False)])
@pytest.mark.parametrize("key", ["Enter", " "])
def test_a_key_on_a_focused_button_is_the_buttons_own(tmp_path, tag, opens, key):
    db = db_of(stored_card(1), stored_card(2))
    act = ["show-answer", "delete", {"key": key, "tag": tag}]
    assert page(tmp_path, db=db, actions=act)["ids"]["back"]["hidden"] is not opens


# ---- a deleted card stays deleted -------------------------------------------------------------------


def merged(tmp_path, have, incoming):
    return core(
        tmp_path,
        "DeckCore.mergeAll(new Map(%s.map(c => [c.id, c])), %s, '2026-12-01', 0)"
        % (json.dumps(have), json.dumps(incoming)),
    )


@pytest.mark.parametrize(
    "more, comes",
    [
        ({}, 0),  # the same fact again
        ({"update": True}, 0),  # its rewrite
        ({"requested": True}, 0),  # asked for, but no update of it
        ({"update": True, "requested": True}, 1),  # asked for: a new card in its place
    ],
)
def test_no_rounds_file_brings_a_deleted_card_back_unless_asked_for(tmp_path, more, comes):
    gone = dict(reviewed(1, GOOD4), gone=TODAY, deleted={"on": TODAY, "old": False})
    later = dict(round_card(1, session="S0009"), released="2026-12-01", **more)
    got = merged(tmp_path, [gone], later)
    assert len(got) == comes
    if comes:
        assert not got[0].get("gone") and not got[0].get("deleted") and got[0]["log"] == []
    # the same card not deleted takes the rewrite, asked for or not
    assert len(merged(tmp_path, [reviewed(1, GOOD4)], later)) == bool(more.get("update"))


def test_a_deleted_statement_is_neither_rewritten_nor_split(tmp_path):
    live = blanks(tmp_path)
    gone = [dict(c, gone=TODAY, deleted={"on": TODAY, "old": True}) for c in live]
    rewrite = dict(statement(session="S0009"), released="2026-12-01", update=True)
    split = dict(round_card(9, session="S0009", fact=SPLIT), replaces=KEY)
    single = round_card(9, session="S0009", fact=SPLIT)
    assert merged(tmp_path, gone, rewrite) == [] and merged(tmp_path, gone, split) == []
    assert len(merged(tmp_path, live, rewrite)) == 3 and len(merged(tmp_path, live, split)) == 4
    # a later round's own card on one of its facts is a new card
    assert [c["fact"] for c in merged(tmp_path, gone, single)] == [SPLIT]


def test_the_page_leaves_a_deleted_card_alone_when_a_rounds_file_updates_it(tmp_path):
    gone = dict(reviewed(1, GOOD4), gone=TODAY, deleted={"on": TODAY, "old": False})
    later = dict(round_card(1, session="S0009"), released="2026-12-01", update=True)
    files = round_files(tmp_path, {"S0009": [later]})
    out = page(tmp_path, db=db_of(gone), files=files)
    assert cards_of(out)[gone["id"]] == gone and out["db"]["deck/summary"]["merged"] == ["S0009"]


def test_a_card_brought_back_keeps_its_place_when_a_new_one_was_asked_for_meanwhile(tmp_path):
    live = reviewed(1, GOOD4)
    gone = dict(live, gone=TODAY, deleted={"on": TODAY, "old": False})
    again = dict(round_card(1, session="S0009"), released="2026-12-01", update=True, requested=True)
    again["again"] = True
    assert merged(tmp_path, [live], again) == []  # its text and its reviews stay
    assert [c["log"] for c in merged(tmp_path, [gone], again)] == [[]]
    assert len(merged(tmp_path, [], again)) == 1  # a deck that never had it
    laid = dict(live, gone=TODAY)  # laid to rest by a rewrite: not in the deck either
    assert len(merged(tmp_path, [laid], again)) == 1
    again.pop("again")  # a real update of the fact goes through
    assert len(merged(tmp_path, [live], again)) == 1


def test_a_deleted_card_is_set_aside_for_a_changed_source_and_stays_so_until_it_is_back(tmp_path):
    def applied(c, *listed):
        rows = [{"id": c["id"], "session": c["session"], "reason": "source_changed"}] * len(listed)
        return core(tmp_path, "DeckCore.applySuspensions(%s, %s)" % (json.dumps([c]), rows))

    gone = dict(reviewed(1, GOOD4), gone=TODAY, deleted={"on": TODAY, "old": False})
    aside = dict(gone, suspended="source_changed")
    assert applied(gone, 1) == [aside] and applied(aside) == []
    assert applied(dict(reviewed(1, GOOD4), suspended="source_changed"))[0]["suspended"] is False
    files = round_files(tmp_path, {})
    row = {"id": gone["id"], "session": gone["session"], "reason": "source_changed"}
    (Path(files) / "cards" / "suspended.json").write_text(json.dumps({"cards": [row]}))
    out = page(
        tmp_path,
        db=db_of(gone),
        files=files,
        actions=[{"click": "deleted-list", "data_id": gone["id"]}],
    )
    assert cards_of(out)[gone["id"]] == dict(reviewed(1, GOOD4), suspended="source_changed")
    assert "set aside" not in text(page(tmp_path, db=db_of(gone), files=files), "status")


# ---- all the old cards at once ----------------------------------------------------------------------


def old_and_new(tmp_path):
    single = reviewed(5, GOOD4, fact="a/b/c")
    aside = [
        dict(
            c,
            id=c["id"].replace("cme-", "cme-x"),
            statement="cme-x",
            fact="old/two",
            suspended="flagged",
            flag={"on": "2026-11-02"},
        )
        for c in blanks(tmp_path)
    ]
    return blanks(tmp_path) + aside, single


def test_all_old_cards_go_at_once_after_two_taps_with_a_copy_first(tmp_path):
    old, single = old_and_new(tmp_path)
    before = dict(stored_card(7), gone="2026-11-01", deleted={"on": "2026-11-01", "old": False})
    db = db_of(*old, single, before)  # one deleted by itself earlier: not brought back with them
    asked = page_with_downloads(tmp_path, db, ["old-delete"])
    assert cards_of(asked) == cards_of({"db": db}) and asked["saved"] == []
    assert text(asked, "n-old", "old-delete") == ["2", "Delete 2 cards? Tap again"]
    out = page_with_downloads(tmp_path, db, ["old-delete", "old-delete"])
    got = cards_of(out)
    assert all(got[c["id"]]["deleted"] == {"on": TODAY, "old": True} for c in old)
    assert got[single["id"]] == single
    (saved,) = out["saved"]
    rows = list(csv.DictReader(io.StringIO(saved["data"].lstrip("\ufeff"))))
    assert saved["filename"] == "clinical-cme-old-cards-%s.csv" % TODAY
    assert sorted(r["fact"] for r in rows) == [KEY, "old/two"] and rows[0]["reviews"]
    assert out["ids"]["old-box"]["hidden"] and text(out, "n-total", "n-deleted") == ["1", "3"]
    s = out["db"]["deck/summary"]
    assert (s["deleted"], s["no_statements"], s["suspended"]) == (["drug-7/setting/dose"], True, [])
    back = page_with_downloads(tmp_path, out["db"], ["old-restore"])
    assert cards_of(back) == cards_of({"db": db}) and text(back, "n-old") == "2"


def test_a_view_that_cannot_save_files_deletes_without_a_copy(tmp_path):
    old, single = old_and_new(tmp_path)
    out = page(tmp_path, db=db_of(*old, single), actions=["old-delete", "old-delete"])
    assert sum(1 for c in cards_of(out).values() if c.get("deleted")) == 6


def test_a_copy_that_fails_stops_it_and_one_more_tap_goes_on_without(tmp_path):
    old, single = old_and_new(tmp_path)
    db = db_of(*old, single)
    out = page_with_downloads(tmp_path, db, ["old-delete"] * 2, downloads="rejected")
    assert cards_of(out) == cards_of({"db": db}) and "nothing was deleted" in text(out, "status")
    out = page_with_downloads(tmp_path, db, ["old-delete"] * 3, downloads="rejected")
    assert sum(1 for c in cards_of(out).values() if c.get("deleted")) == 6


def test_the_last_old_card_deleted_while_the_copy_waits_keeps_its_undo(tmp_path):
    db = db_of(*blanks(tmp_path))
    tap = ["old-delete", "old-delete", "show-answer", "delete", {"answer": True}]
    out = page_with_downloads(tmp_path, db, tap, downloads="waits")
    assert text(out, "status").startswith("No old cards were left")
    assert not out["ids"]["undo-bar"]["hidden"]
    back = page_with_downloads(tmp_path, db, tap + ["undo-delete"], downloads="waits")
    assert cards_of(back) == cards_of({"db": db})


def test_a_suggestion_being_typed_is_kept_when_the_old_cards_go(tmp_path):
    db = db_of(*blanks(tmp_path))
    typed = ["show-answer", "suggest", {"set": "suggest-text", "value": "Say why"}]
    tap = ["more-open", "old-delete", "old-delete"]
    wait = tap + typed + [{"answer": True}]
    # it waits for the box; a tap meanwhile says so and does not start over without a copy
    act = wait + ["old-delete", "suggest-save"]
    out = page_with_downloads(tmp_path, db, act, downloads="waits")
    got = cards_of(out).values()
    assert all(c["deleted"] for c in got) and len(out["saved"]) == 1
    assert [c["suggestion"]["text"] for c in got if c.get("suggestion")] == ["Say why"]
    held = page_with_downloads(tmp_path, db, wait + ["old-delete", {"stop": True}], "waits")
    assert text(held, "old-status").startswith("The old cards are deleted once you send")
    assert text(held, "old-delete") == "Waiting for your suggestion"
    # Cancel, or Suggest tapped again, closes the box and leaves the old cards: asked anew
    for close_box in ("suggest-cancel", "suggest"):
        out = page_with_downloads(tmp_path, db, wait + [close_box], downloads="waits")
        assert cards_of(out) == cards_of({"db": db})
        assert text(out, "old-delete") == "Delete them all"
        assert text(out, "old-status").startswith("The old cards are still here")
    out = page_with_downloads(tmp_path, db, wait + ["suggest-cancel", "old-delete"], "waits")
    assert text(out, "old-delete") == "Delete 1 card? Tap again"
    # cancelled before the copy is saved: the box had nothing to do with it
    act = tap + typed + ["suggest-cancel", {"answer": True}]
    out = page_with_downloads(tmp_path, db, act, downloads="waits")
    assert all(c["deleted"] for c in cards_of(out).values())
    # a view that saves no files: the same
    out = page(tmp_path, db=db, actions=typed + tap + ["suggest-save"])
    got = cards_of(out).values()
    assert all(c["deleted"] for c in got)
    assert [c["suggestion"]["text"] for c in got if c.get("suggestion")] == ["Say why"]


def test_a_save_that_never_answers_leaves_the_deck_in_use(tmp_path):
    old, single = old_and_new(tmp_path)
    new = stored_card(3)
    db = db_of(*old, single, new)
    tap = ["more-open", "old-delete", "old-delete"]
    review = ["show-answer", "rate-3"]
    out = page_with_downloads(tmp_path, db, tap + review, downloads="waits")
    assert len([1 for k, c in cards_of(out).items() if c != db["cards/" + k]]) == 1  # the review
    assert not any(c.get("deleted") for c in cards_of(out).values())
    assert text(out, "old-status").startswith("Waiting for the copy")  # and it still waits
    # the copy saved after all: the old cards go as they are now, the review just made kept
    seen = [k for k, c in cards_of(out).items() if c != db["cards/" + k]][0]
    late = page_with_downloads(
        tmp_path, db, tap + review + ["show-answer", {"answer": True}], downloads="waits"
    )
    got = cards_of(late)
    assert all(got[c["id"]]["deleted"] for c in old) and len(late["saved"]) == 1
    assert len(got[seen]["log"]) == len(db["cards/" + seen]["log"]) + 1
    # refused: nothing deleted, and one more tap goes on without
    no = page_with_downloads(tmp_path, db, tap + [{"answer": False}], downloads="waits")
    assert cards_of(no) == cards_of({"db": db})
    # tapped while it waits: one more tap goes on without a copy, and a late answer changes nothing
    act = tap + ["old-delete"]
    asked = page_with_downloads(tmp_path, db, act, downloads="waits")
    assert cards_of(asked) == cards_of({"db": db})
    assert text(asked, "old-delete") == "Delete without a copy? Tap again"
    asked = page_with_downloads(tmp_path, db, act + [{"answer": True}], downloads="waits")
    assert cards_of(asked) == cards_of({"db": db})
    out = page_with_downloads(
        tmp_path, db, act + ["old-delete", {"answer": False}], downloads="waits"
    )
    assert sum(1 for c in cards_of(out).values() if c.get("deleted")) == 6
    assert text(out, "status").startswith("Deleted 2 old cards")  # not "nothing was deleted"


def test_the_card_on_screen_stays_open_when_the_old_cards_go(tmp_path):
    old, _ = old_and_new(tmp_path)
    due = dict(stored_card(1), state="review", s=9.0, d=5.0, last="2026-01-01", due="2026-01-02")
    act = ["show-answer", "old-delete", "old-delete"]
    out = page(tmp_path, db=db_of(due, *old), actions=act)
    assert not out["ids"]["back"]["hidden"] and text(out, "n-total") == "1"


def test_what_the_bulk_deletion_says_stands_under_its_button(tmp_path):
    old, single = old_and_new(tmp_path)
    act = ["more-open", "old-delete", "old-delete"]
    out = page_with_downloads(tmp_path, db_of(*old, single), act, downloads="rejected")
    assert "nothing was deleted" in text(out, "old-status") and not text(out, "status")
    out = page_with_downloads(tmp_path, db_of(*old, single), act + ["old-delete"], "rejected")
    assert text(out, "status").startswith("Deleted 2 old cards")  # its button is gone


def test_a_deck_without_old_cards_offers_nothing(tmp_path):
    out = page(tmp_path, db=db_of(stored_card(1)), actions=["old-delete", "old-delete"])
    assert out["ids"]["old-box"]["hidden"] and "deleted" not in cards_of(out)[stored_card(1)["id"]]


def test_the_exports_leave_a_deleted_card_out_of_anki_and_mark_it_in_the_csv(tmp_path):
    gone = dict(reviewed(1, GOOD4), gone=TODAY, deleted={"on": TODAY, "old": False})
    both = json.dumps([gone, reviewed(2, GOOD4)])
    assert gone["id"] not in core(tmp_path, "DeckComforts.anki(%s)" % both)
    rows = list(csv.DictReader(io.StringIO(core(tmp_path, "DeckComforts.csv(%s)" % both))))
    assert {r["id"]: r["deleted"] for r in rows}[gone["id"]] == TODAY
    assert [r["deleted"] for r in rows if r["id"] != gone["id"]] == [""]
    first, *rest = blanks(tmp_path)  # a deletion stopped part-way: the card is still in the deck
    part = json.dumps([dict(first, gone=TODAY, deleted={"on": TODAY})] + rest)
    (row,) = csv.DictReader(io.StringIO(core(tmp_path, "DeckComforts.csv(%s)" % part)))
    assert row["deleted"] == ""


def test_the_summary_names_a_deleted_statement_while_another_is_left(tmp_path):
    old, single = old_and_new(tmp_path)
    cards = [dict(c, gone=TODAY, deleted={"on": TODAY}) if c["fact"] == KEY else c for c in old]
    cards.append(dict(single, gone=TODAY, deleted={"on": TODAY}))
    laid = dict(stored_card(8), fact="x/y/z", gone=TODAY)  # laid to rest by a rewrite, not deleted
    twice = dict(stored_card(9), fact="d/e/f")  # a fact still on a card in the deck
    cards += [twice, dict(twice, id="cme-other", gone=TODAY, deleted={"on": TODAY})]
    got = core(tmp_path, "DeckCore.deletions(%s)" % json.dumps(cards + [laid]))
    assert got == {"deleted": ["a/b/c", KEY], "no_statements": False}


# ---- the engine -------------------------------------------------------------------------------------


def with_facts(**deck):
    facts = {"a/b/c": ["S0001"], "d/e/f": ["S0001"], KEY: ["S0001"], "old/two": ["S0002"]}
    return {"card_facts": facts, "deck": dict({"url": URL, "sessions": ["S0001"]}, **deck)}


def note(st, **said):
    st = copy.deepcopy(st)
    cme.note_deck_deleted(st, said)
    return cme.deck_deleted(st)


def test_the_ledger_follows_the_summarys_deleted_cards():
    st = with_facts()
    assert note(st, deleted=["a/b/c", "Not a key", 7]) == {"a/b/c"}
    assert note(st, deleted=["a/b/c"], no_statements=True) == {"a/b/c", KEY, "old/two"}
    had = with_facts(deleted=["a/b/c"])
    assert note(had, deleted=[]) == set()  # brought back
    assert note(had) == {"a/b/c"}  # a deck page from before 1.5.0 says nothing of it
    assert note({}, deleted=["a/b/c"]) == set()  # no deck in the ledger yet
    assert cme.deck_deleted({}) == set() and "deleted" in cme.deck_ledger(had)


def test_the_author_keeps_a_deleted_fact_but_not_a_deleted_statement():
    st = with_facts(deleted=["a/b/c", KEY])
    assert cme.card_facts_for_author(st) == {"a": ["b/c"], "d": ["e/f"], "old": ["two"]}
    assert cme.card_facts_for_author(st, past=True)["gentamicin"] == ["endocarditis"]
    assert KEY in cme.card_fact_keys(st)


def test_a_close_that_reads_a_deletion_asks_for_no_rewrite(tmp_path):
    r = page_round(tmp_path)
    r.save()
    fact = "ferritin/iron-deficiency/threshold"
    close(r, {"url": URL, "summary": summary(deleted=[fact])})
    st = cme.make_current(ledger(r))
    assert st["deck"]["deleted"] == [fact]
    tag = "WS widgets 2020"
    st["cards"] = {
        "cites": {f: {"guideline": tag, "checked": "2026-01-01"} for f in (fact, "x/y/z")}
    }
    moved = {tag: {"status": "superseded", "superseded_by": "WS widgets 2025"}}
    cme.record_card_suspensions(st, moved)
    # not counted: nothing of it comes back rewritten; nor lifted when it was set aside before
    was = cme.record_card_suspensions(copy.deepcopy(st), moved)
    assert was == {"suspended": 1, "new": 0, "lifted": 0}
    assert cme.record_card_suspensions(copy.deepcopy(st), {})["lifted"] == 1
    # the deleted card is on the deck's list too: brought back, it is set aside, not in review (#108)
    assert {x["fact"] for x in cme.deck_suspensions(st)} == {fact, "x/y/z"}
    assert cme.deck_feedback(st, summary(deleted=[fact]), cme.parse_date(TODAY))["to_rewrite"] == 1
    st["deck"]["suggested"] = {fact: {"text": "say more"}}
    plan = cme.plan_round(st, plan_options(), cme.parse_date("2026-11-05"))
    assert [e["fact"] for e in plan["cards_rewrite"]] == ["x/y/z"]
    st["deck"].pop("deleted")  # brought back: both again
    plan = cme.plan_round(st, plan_options(), cme.parse_date("2026-11-05"))
    assert {e["fact"] for e in plan["cards_rewrite"]} == {"x/y/z", fact}


def test_a_deleted_card_whose_guideline_moved_on_is_filed_without_being_counted(
    tmp_path, tmp_path_factory, monkeypatch
):
    skill = (
        tmp_path_factory.mktemp("copy") / "skill"
    )  # a copy whose shipped records say one guideline was superseded
    shutil.copytree(Path(conftest.CME).parents[1], skill)
    seed = skill / "templates" / "guideline_checks.json"
    doc = json.loads(seed.read_text(encoding="utf-8"))
    region, records = next((k, s["records"]) for k, s in doc["sets"].items() if s["records"])
    records[0].update(status="superseded", superseded_by="WS widgets 2025", since="2026-01-01")
    seed.write_text(json.dumps(doc))
    monkeypatch.setattr(conftest, "CME", str(skill / "scripts" / "cme.py"))
    fact = "a/b/c"
    r = page_round(tmp_path)
    r.save()
    deck = {"url": URL, "summary": summary(deleted=[fact])}
    close(r, deck)
    st = ledger(r)
    st["config"]["guideline_region"] = region
    cite = {"guideline": records[0]["tag"], "checked": "2025-01-01", "session": "S0001"}
    st["cards"] = {"cites": {fact: cite}}
    r.write("publish/data/state.json", json.dumps(st))
    plan, out = prepared_with(r, "", [])
    assert "cards_rewrite" not in plan and "cards_suspended" not in out
    assert [x["fact"] for x in cme.deck_suspensions(ledger(r))] == [fact]
    again = close(r, deck)["deck"]  # the deck gets it, and the learner is told of none
    (sent,) = [f["path"] for f in again["files"] if f["as"] == "cards/suspended.json"]
    assert [x["fact"] for x in json.loads(Path(sent).read_text())["cards"]] == [fact]
    assert again["suspended"] == 0


def learner_deleted(r, *facts):
    """The ledger as a close leaves it that read these deletions, their cards from an earlier round."""
    r.write_ledger(dict(r.read_ledger(), **as_deleted(*facts)))
    r.open()


def as_deleted(*facts):
    deck = {"url": URL, "sessions": ["S0000"], "deleted": list(facts)}
    return {"card_facts": {f: ["S0000"] for f in facts}, "deck": deck}


def test_save_releases_no_card_on_a_deleted_fact_even_marked_an_update(rnd):  # noqa: F811
    fact = "ferritin/iron-deficiency/threshold"  # a card of Q1's kit
    learner_deleted(rnd, fact)
    with_cards(rnd)
    kit = (Path(rnd.path) / "kit_questions.md").read_text(encoding="utf-8")
    rnd.write(
        "kit_questions.md", kit.replace("fact: %s\n" % fact, "fact: %s\nupdate: yes\n" % fact)
    )
    out = rnd.save()
    assert fact not in {c["fact"] for c in session_cards(rnd)} and out["cards"]["released"] == 2
    assert any("1 card(s) were not released: the learner deleted" in w for w in out["warnings"])


def test_a_deleted_card_of_an_item_never_reached_is_counted_as_sealed(rnd):  # noqa: F811
    learner_deleted(rnd, "secretitis/excision/margin")  # the case's card
    out = with_cards(rnd, grades=dict(CARD_GRADES, items=CARD_GRADES["items"][:2], gaps=[])).save()
    assert out["cards"]["sealed"] == 1 and not any("deleted" in w for w in out["warnings"])


def test_a_card_asked_for_on_a_deleted_fact_is_released_in_its_place(rnd):  # noqa: F811
    learner_deleted(rnd, ASKED)
    with_cards(rnd)
    ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    assert request_card(rnd)[1]["ok"]  # as a new card: no `update` to write
    rnd.save()
    (mine,) = [c for c in session_cards(rnd) if c["requested"]]
    assert (mine["fact"], mine["update"]) == (ASKED, True)  # the deck lets it take the place
    assert mine["again"] is True and cme.deck_card(mine)["again"] is True  # of a deleted card only


def test_an_update_asked_for_on_a_deleted_fact_is_not_bound_to_the_deletion(rnd):  # noqa: F811
    learner_deleted(rnd, ASKED)
    with_cards(rnd)
    ask(rnd, card("Q1", ASKED, update="yes"), checked=(ASKED,))
    rnd.save()  # the examiner marked it: the source says something new, whatever became of the card
    (mine,) = [c for c in session_cards(rnd) if c["requested"]]
    assert mine["update"] is True and "again" not in mine and "again" not in cme.deck_card(mine)


# ---- the deck's summary is read before a card is released ---------------------------------------------


def to_deck(rnd, command, deck, *more):  # noqa: F811
    return rnd.run_json(
        "--today", "2026-11-05", command, "--work", rnd.path, *more, "--deck", json.dumps(deck)
    )


def test_a_save_that_sends_the_cards_reads_the_deletions_first(tmp_path):
    fact = "ferritin/iron-deficiency/threshold"
    r = page_round(tmp_path, deck={"url": URL, "sessions": ["S0000"]})  # it knows of no deletion
    out = to_deck(r, "save", {"url": URL, "summary": summary(deleted=[fact])})
    assert any("the learner deleted the card" in w for w in out["warnings"])
    assert fact not in {c["fact"] for c in session_cards(r)}
    assert fact not in cme.card_fact_keys(ledger(r))
    assert ledger(r)["deck"]["deleted"] == [fact]


def test_a_card_brought_back_before_a_save_is_not_taken_for_deleted(tmp_path):
    r = page_round(tmp_path, **as_deleted(ASKED))
    ask(r, card("Q1", ASKED), checked=(ASKED,))
    assert request_card(r)[1]["ok"]  # the ledger still has it deleted
    to_deck(r, "save", {"url": URL, "summary": summary(deleted=[])})
    assert not [c for c in session_cards(r) if c["requested"]]


def test_a_close_reads_the_deletions_before_it_releases_a_card_asked_for(tmp_path):
    r = page_round(tmp_path, **as_deleted(ASKED))
    r.save()
    ask(r, card("Q1", ASKED), checked=(ASKED,))
    r.write("B.md", "Reflection verbatim")
    out = to_deck(
        r, "close", {"url": URL, "summary": summary(deleted=[])}, "--reflection", '{"comfort": 4}'
    )
    assert out["cards"]["requested_now"] == 0


def test_finish_prepare_sends_no_split_of_a_statement_deleted_since(tmp_path):
    r = page_round(tmp_path)
    r.save()
    st = ledger(r)
    st["card_facts"][KEY] = ["S0000"]
    r.write("publish/data/state.json", json.dumps(st))
    flag = {"fact": KEY, "topic": "HEME-01", "subtopic": None, "reason": "flagged", "tags": []}
    said = {"fact": KEY, "topic": "HEME-01", "subtopic": None, "text": "Shorter", "on": DAY}
    close(r, {"url": URL, "summary": summary(suspended=[flag], suggested=[said])})
    split = card("rewrite", SPLIT) + DECLINE % (KEY, "No shorter form.")
    gone = {"url": URL, "summary": summary(deleted=[], no_statements=True)}
    plan, out = prepared_with(r, split, [SPLIT], deck=gone)
    assert [e["fact"] for e in plan["cards_rewrite"]] == [KEY] and out["stashed"] is True
    assert (out["deck"]["rewrites"], out["deck"]["deleted"]) == (0, 1)
    assert not [f for f in out["deck"]["files"] if f["as"].endswith("-rw.json")]
    led = ledger(r)
    assert SPLIT not in cme.card_fact_keys(led)  # a later round may card it
    assert KEY in led["deck"]["deleted"] and not led["deck"].get("suggest_replies")


def test_a_rewrite_of_a_deleted_card_and_a_split_of_a_deleted_statement_are_told_apart():
    gone = {"a/b/c", KEY}
    assert cme.is_deleted_card({"fact": "a/b/c"}, gone)
    assert cme.is_deleted_card({"fact": SPLIT, "_replaces": KEY}, gone)
    assert not cme.is_deleted_card({"fact": SPLIT, "_replaces": None}, gone)
    assert not cme.is_deleted_card({"fact": "a/b/c", "requested": True}, gone)


def test_a_waiting_card_on_a_deleted_fact_is_not_released_when_signed():
    def st(**deck):
        entry = {
            "card": {"fact": "a/b/c", "cloze": "{{c1::x}}"},
            "claims": ["rnd-0123456789abcdef@NEURO-04b#2"],
            "round": "S0001",
        }
        entry.update(since="2026-11-01", signed="2026-11-02")
        return {"cards_waiting": [entry], "deck": deck}

    free, deleted = st(), st(deleted=["a/b/c"])
    assert len(cme.release_signed_cards(free, "S0002", cme.parse_date(TODAY))) == 1
    assert cme.release_signed_cards(deleted, "S0002", cme.parse_date(TODAY)) == []
    assert deleted["cards_waiting"] == []
