# SPDX-License-Identifier: MIT
"""Deleting flashcards (issue #758): any card on the deck page, at any time, with Undo and Bring
back; all the old cards with several blanks at once, a copy saved first; a deleted card stays
deleted whatever a round's file brings, unless the learner asked for it; the summary names it by
fact key and the engine then neither lists, rewrites, suspends nor releases it."""

import copy
import csv
import io
import json
from pathlib import Path

import pytest

from examples import cme, plan_options
from test_cards import GRADES as CARD_GRADES
from test_cards import card, with_cards
from test_deck import URL, close, core, page, page_round, round_card, round_files, stored_card
from test_deck_comforts import GOOD4, TODAY, db_of, page_with_downloads, reviewed
from test_deck_feedback import ledger, summary
from test_deck_statements import KEY, statement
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
    got = [out["ids"][i]["text"] for i in ids]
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
    assert cme.deck_deleted({}) == set() and "deleted" in cme.deck_ledger(had)


def test_the_author_keeps_a_deleted_fact_but_not_a_deleted_statement():
    st = with_facts(deleted=["a/b/c", KEY])
    assert cme.card_facts_for_author(st) == {"a": ["b/c"], "d": ["e/f"], "old": ["two"]}
    assert cme.card_facts_for_author(st, past=True)["gentamicin"] == ["endocarditis"]
    assert KEY in cme.card_fact_keys(st)


def test_a_close_that_reads_a_deletion_asks_for_no_rewrite_and_sets_nothing_aside(tmp_path):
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
    assert set(cme.changed_card_sources(st, moved)) == {"x/y/z"}
    cme.record_card_suspensions(st, moved)
    st["deck"]["suggested"] = {fact: {"text": "say more"}}
    plan = cme.plan_round(st, plan_options(), cme.parse_date("2026-11-05"))
    assert [e["fact"] for e in plan["cards_rewrite"]] == ["x/y/z"]
    st["deck"].pop("deleted")  # brought back: both again
    plan = cme.plan_round(st, plan_options(), cme.parse_date("2026-11-05"))
    assert {e["fact"] for e in plan["cards_rewrite"]} == {"x/y/z", fact}


def learner_deleted(r, *facts):
    """The ledger as a close leaves it that read these deletions, their cards from an earlier round."""
    st = r.read_ledger()
    st["card_facts"] = {f: ["S0000"] for f in facts}
    st["deck"] = {"url": URL, "sessions": ["S0000"], "deleted": list(facts)}
    r.write_ledger(st)
    r.open()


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
