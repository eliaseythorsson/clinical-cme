# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The deck and the page beside another device, a slow connection or none (the review of review/ui,
2026-12-22): no write puts an older card or setting back, a copy the device kept proves nothing, a call
never answered does not hold the page, and a search or a backup knows what it has not read."""

import json

import pytest

from examples import cme
from test_deck import page, round_card, round_files
from test_deck_edges import CARD, deck, reviews, rewritten, visit  # noqa: F401  (a fixture)
from test_deck_signing import WRONG, edit, rests, signable, signatures
from test_deck_signing import deck as signing_deck
from test_page_edges import LISTED, PREFS, SESSIONS, keys_done, library, played


def path(n):
    return "cards/" + cme.deck_card_id("drug-%d/setting/dose" % n)


def new_text(card, **more):
    return dict(
        card, cloze="A widget takes {{c1::5 mg}} now.", session="S0099", **dict({"log": []}, **more)
    )


# ---- signing on a card changed elsewhere


@pytest.mark.parametrize("act", ["edit", "wrong"])
def test_signing_never_puts_the_old_text_of_a_rewritten_card_back(tmp_path, act):
    old = signable(1)
    acts = WRONG if act == "wrong" else edit("A widget takes 7 mg daily.")
    got = signing_deck(
        tmp_path, old, actions=[acts[0], {"put": path(1), "data": new_text(old)}, *acts[1:]]
    )
    assert got["db"][path(1)] == new_text(old) and signatures(got) == []
    assert "changed meanwhile" in got["ids"]["status"]["text"]
    if act == "wrong":  # the note typed is there when he begins again
        again = [acts[0], {"put": path(1), "data": new_text(old)}, *acts[1:], acts[0]]
        got = signing_deck(tmp_path, old, actions=again)
        assert got["ids"]["sg-note"]["value"] == "The table says 7 mg."


@pytest.mark.parametrize("act", ["edit", "wrong"])
def test_another_card_on_the_claim_rewritten_elsewhere_is_set_aside_as_it_is_now(tmp_path, act):
    one, two = signable(1), signable(2, rests(1))
    acts = WRONG if act == "wrong" else edit("A widget takes 7 mg daily.")
    got = signing_deck(tmp_path, one, two, actions=[{"put": path(2), "data": new_text(two)}, *acts])
    now = got["db"][path(2)]
    assert "5 mg" in now["cloze"] and now["session"] == "S0099"
    assert now["suspended"] == "claim_aside" and signatures(got)[0]["done"] is True


def test_an_edit_finished_later_leaves_a_card_rewritten_meanwhile_its_text(tmp_path):
    old = signable(1)
    got = signing_deck(tmp_path, old, actions=edit("A widget takes 7 mg daily."), fail={path(1): 1})
    assert signatures(got)[0]["done"] is False
    db = dict(got["db"], **{path(1): new_text(old)})
    now = signing_deck(tmp_path, db=db)["db"][path(1)]
    assert "5 mg" in now["cloze"] and now["suspended"] == "claim_aside"


def test_a_review_keeps_the_claim_corrected_on_another_device(tmp_path):
    old = signable(1)
    theirs = signing_deck(tmp_path, old, actions=edit(locator="table 9"))["db"][path(1)]
    assert theirs["cloze"] == old["cloze"] and theirs["rests_on"] != old["rests_on"]
    got = signing_deck(tmp_path, old, actions=[{"put": path(1), "data": theirs}, "rate-3"])
    now = got["db"][path(1)]
    assert (now["rests_on"], now["signs"]) == (theirs["rests_on"], theirs["signs"])


@pytest.mark.parametrize("field", ["source", "context", "date", "figure", "flag"])
def test_any_field_changed_elsewhere_counts(tmp_path, deck, field):  # noqa: F811
    theirs = dict(deck[1][CARD], **{field: {"on": "2026-11-28"}})
    out = visit(tmp_path, deck, "show-answer", {"put": CARD, "data": theirs}, "rate-3")
    assert out["db"][CARD] == theirs
    # the order of the fields, and an empty one left out, are no change
    same = dict(sorted((k, v) for k, v in deck[1][CARD].items() if v is not None))
    out = visit(tmp_path, deck, "show-answer", {"put": CARD, "data": same}, "rate-3")
    assert reviews(out) == 1


# ---- the ways back


def test_undo_and_bring_back_never_undo_a_rewrite(tmp_path, deck):  # noqa: F811
    theirs = rewritten(deck[1][CARD])
    out = visit(
        tmp_path, deck, "show-answer", "delete", {"put": CARD, "data": theirs}, "undo-delete"
    )
    assert out["db"][CARD] == theirs and out["ids"]["undo-bar"]["hidden"] is True
    for state, where in (({"retired": True}, "retired-list"), ({"gone": "x"}, "deleted-list")):
        mine = dict(deck[1][CARD], **state)
        if "gone" in state:
            mine["deleted"] = {"on": "2026-11-20", "old": False}
        click = {"click": where, "data_id": mine["id"]}
        db = dict(deck[1], **{CARD: mine})
        out = visit(tmp_path, (deck[0], db), {"put": CARD, "data": theirs}, click)
        assert out["db"][CARD] == theirs


def test_a_card_set_aside_is_brought_back_as_it_is_now(tmp_path):
    mine = signable(1, suspended="claim_aside")
    click = {"click": "aside-list", "data_id": mine["id"]}
    got = signing_deck(
        tmp_path, mine, signable(2), actions=[{"put": path(1), "data": new_text(mine)}, click]
    )
    assert got["db"][path(1)] == new_text(mine)


@pytest.mark.parametrize("what", ["delete", "flag"])
def test_no_blank_of_a_statement_is_changed_when_one_was_rewritten(tmp_path, deck, what):  # noqa: F811
    base = dict(deck[1][CARD], fact="drug/setting", statement="st", cloze="{{c1::a}} {{c2::b}}")
    one, two = (dict(base, id="st.c%d" % n, blank=n, n=n) for n in (1, 2))
    db = {k: v for k, v in deck[1].items() if not k.startswith("cards/")}
    db.update({"cards/st.c1": one, "cards/st.c2": two})
    theirs = rewritten(two)
    acts = ["show-answer", {"put": "cards/st.c2", "data": theirs}] + [what] * (1 + (what == "flag"))
    out = visit(tmp_path, (deck[0], db), *acts)
    assert out["db"]["cards/st.c1"] == one and out["db"]["cards/st.c2"] == theirs


def test_retire_reads_the_card_first(tmp_path, deck):  # noqa: F811
    log = [["2026-11-0%d" % n, 3, 5, 30] for n in range(1, 5)]
    mine = dict(deck[1][CARD], state="review", s=30, d=5, last="2026-11-04", due="2026-11-20")
    mine["log"] = log
    db = dict(deck[1], **{CARD: mine})
    assert visit(tmp_path, (deck[0], db), "show-answer", "retire")["db"][CARD]["retired"] is True
    theirs = rewritten(mine)
    out = visit(tmp_path, (deck[0], db), "show-answer", {"put": CARD, "data": theirs}, "retire")
    assert out["db"][CARD] == theirs


def test_a_cram_goes_on_with_the_card_as_it_is_now(tmp_path, deck):  # noqa: F811
    theirs = rewritten(deck[1][CARD])
    tag = deck[1][CARD]["tags"][0]
    acts = [{"set": "tag-filter", "value": tag}, "cram", "show-answer"]
    out = visit(tmp_path, deck, *acts, {"put": CARD, "data": theirs}, "delete")
    assert "After it, give" in out["ids"]["cloze"]["html"] and out["db"][CARD] == theirs
    typing = ["suggest", {"type": "suggest-text", "value": "Add it"}, "suggest-save"]
    out = visit(
        tmp_path,
        deck,
        *acts,
        {"put": CARD, "data": theirs},
        *typing,
        "suggest-cancel",
        "rate-1",
        "show-answer",
        "rate-1",
    )
    assert "After it, give" in out["ids"]["cloze"]["html"]


# ---- no connection, or no answer


def test_a_copy_kept_on_the_device_is_no_reading(tmp_path, deck):  # noqa: F811
    """Offline the runtime answers from its copy: a rating is not saved, and says so."""
    out = visit(tmp_path, deck, "show-answer", {"cached": deck[1]}, "rate-3")
    assert reviews(out) == 0 and "Could not save this review" in out["ids"]["status"]["text"]
    assert out["ids"]["bar-rate"]["hidden"] is False
    back = ["show-answer", {"cached": deck[1]}, "rate-3", {"cached": None}, "rate-3"]
    assert reviews(visit(tmp_path, deck, *back)) == 1


@pytest.mark.parametrize("call", ["get", "set"])
def test_a_call_never_answered_is_given_up(tmp_path, deck, call):  # noqa: F811
    hang = ["show-answer", {"hang": call}, "rate-3", {"late": True}]
    out = visit(tmp_path, deck, *hang)
    assert "Could not save this review" in out["ids"]["status"]["text"]
    out = visit(tmp_path, deck, *hang, {"hang": None}, "rate-3")
    assert reviews(out) == 1


def test_a_rating_that_landed_without_an_answer_counts_as_saved(tmp_path, deck):  # noqa: F811
    lost = ["show-answer", {"hang": "answer"}, "rate-3", {"late": True}, {"hang": None}, "rate-3"]
    out = visit(tmp_path, deck, *lost)
    assert len(out["db"][CARD]["log"]) == 1 and out["ids"]["status"]["text"] == ""
    assert out["writes"].count(CARD) == 1


# ---- the learner's page


USE = [{"click": ["us-economy"]}, {"click": ["usage-save"], "wait": 100}]


def test_a_setting_never_answered_does_not_block_the_next(tmp_path):
    steps = [{"hang": "set"}, *USE, {"wait": 900}, {"hang": None}]
    steps += [{"click": ["sp-focused"]}, {"click": ["spacing-save"], "wait": 200}]
    out = played(tmp_path, steps, prefs={})
    assert out["db_docs"][PREFS]["spacing"]["value"] == "focused"
    assert out["ids"]["usage-status"].startswith("Could not save")


def test_a_kept_copy_of_the_settings_or_the_marks_is_no_reading(tmp_path):
    mine = {"journey": {"text": "I am one", "updated": "2020-03-06T10:00:00Z"}}
    out = played(tmp_path, [{"cached": {}}, *USE], prefs=mine)
    assert out["db_docs"][PREFS] == mine
    steps = [{"cached": {}}, {"click": ["lib-done-1"], "wait": 100}]
    page = {"library": library()}
    out = played(tmp_path, steps, page=page, done={"done": ["S0001|reading|https://example.org/0"]})
    assert keys_done(out) == ["0"]
    out = played(
        tmp_path,
        steps + [{"cached": None}, {"click": ["lib-done-2"]}],
        page=page,
        done={"done": ["S0001|reading|https://example.org/0"]},
    )
    assert keys_done(out) == ["0", "1", "2"]


def extras(tmp_path, theirs, **mine):
    steps = [{"put": PREFS, "data": {"extras": theirs}}]
    steps += [{"set": "extras-input", "value": "20"}, {"click": ["extras-save"], "wait": 100}]
    return played(tmp_path, steps, prefs=mine)["db_docs"][PREFS]["extras"]


def test_an_extra_switched_on_another_device_stays(tmp_path):
    got = extras(tmp_path, {"listening": False, "updated": "2099-01-01T00:00:00Z"})
    assert got["listening"] is False and got["cards_per_round"] == 20


def test_an_extra_already_overtaken_does_not_come_back(tmp_path):
    from test_page import STATE

    config = dict(STATE["config"], extras_set_at="2020-03-01T00:00:00Z")
    page = cme.page_doc(cme.make_current(dict(json.loads(json.dumps(STATE)), config=config)))
    steps = [
        {
            "put": PREFS,
            "data": {"extras": {"listening": False, "updated": "2020-02-01T00:00:00Z"}},
        },
        {"set": "extras-input", "value": "20"},
        {"click": ["extras-save"], "wait": 100},
    ]
    got = played(tmp_path, steps, page={"settings": page["settings"]}, prefs={})
    assert "listening" not in got["db_docs"][PREFS]["extras"]


ASK = [{"click": ["export"]}, {"click": ["export-go"], "wait": 150}]


def test_a_search_begun_before_the_page_is_there_reads_the_sessions(tmp_path):
    first = ["--first", "text-s0001"]
    out = played(tmp_path, ASK, *first, "--downloads", page=LISTED, sessions=SESSIONS)
    assert out["ids"]["s-list"] == ""
    got = json.loads(out["saved"][0]["data"])["sessions"]
    assert sorted(s["transcript"] for s in got) == ["TEXT-S0001", "TEXT-S0002"]


def test_a_damaged_session_file_does_not_stop_the_backup(tmp_path):
    out = played(
        tmp_path,
        [{"damage": "S0001"}, *ASK, {"click": ["s-row-S0001"], "wait": 50}],
        "--downloads",
        page=LISTED,
        sessions=SESSIONS,
    )
    got = {s["id"]: s for s in json.loads(out["saved"][0]["data"])["sessions"]}
    assert got["S0002"]["transcript"] == "TEXT-S0002" and "transcript" not in got["S0001"]
    assert not any(k.startswith("_") for s in got.values() for k in s)
    assert "1 session or review file is damaged" in out["ids"]["export-note"]
    assert "damaged" in out["ids"]["s-detail"]


REVIEWS = [
    {"date": d, "title": "Review", "headline": "H-" + d} for d in ("2020-02-01", "2020-03-01")
]


def test_a_review_file_that_is_not_there_does_not_stop_the_backup(tmp_path):
    page = dict(LISTED, reviews=REVIEWS)
    out = played(tmp_path, ASK, "--downloads", page=page, sessions=SESSIONS)
    assert len(json.loads(out["saved"][0]["data"])["reviews"]) == 2
    down = [{"slow": "data/reviews/", "ms": 80}, *ASK[:1], {"click": ["export-go"], "wait": 60}]
    out = played(
        tmp_path,
        down + [{"files": "down", "wait": 300}],
        "--downloads",
        page=page,
        sessions=SESSIONS,
    )
    assert out["saved"] == []


def test_the_review_opened_last_is_the_one_shown(tmp_path):
    steps = [
        {"slow": "2020-03-01", "ms": 150},
        {"child": ["r-list", 0]},  # the newest, read slowly
        {"click": ["r-back"]},
        {"child": ["r-list", 1], "wait": 300},
    ]
    out = played(tmp_path, steps, page={"reviews": REVIEWS})
    assert "H-2020-02-01" in out["ids"]["r-detail"]


def test_an_open_note_stays_open_when_an_entry_is_marked(tmp_path):
    note = {"session": "S0001", "date": "2020-01-02", "kind": "under_the_hood", "title": "N"}
    page = {"library": library(2) + [dict(note, text="How it works")]}
    steps = [{"open": ["lib-list", "lib-note-2"]}, {"click": ["lib-done-0"], "wait": 100}]
    out = played(tmp_path, steps, page=page, done={"done": []})
    assert 'id="lib-note-2" open' in out["text"]
    assert 'id="lib-note-2" open' not in played(tmp_path, steps[1:], page=page)["text"]


# ---- by keyboard and by ear


def test_the_arrow_keys_choose_in_the_settings(tmp_path):
    steps = [{"key": "ArrowDown", "on": "sp-wide"}]
    out = played(tmp_path, steps, prefs={})
    assert out["focus"] == "sp-balanced" and out["ids"]["spacing-status"] == "Not saved yet"
    out = played(tmp_path, steps + [{"click": ["spacing-save"], "wait": 100}], prefs={})
    assert out["db_docs"][PREFS]["spacing"]["value"] == "balanced"
    out = played(tmp_path, [{"key": "ArrowUp", "on": "sp-wide"}], prefs={})
    assert out["focus"] == "sp-focused"
    tabs = {k: v for k, v in out["tab"].items() if k.startswith(("us-", "sp-"))}
    assert [k for k, v in tabs.items() if v == 0] == ["us-full", "sp-focused"] and len(tabs) == 5


def test_a_transcript_brings_no_second_first_heading(tmp_path):
    one = dict(SESSIONS["S0001"], transcript="# Round\n\n## Item\n\n###### Deep")
    out = played(
        tmp_path,
        [{"click": ["s-row-S0001"], "wait": 50}],
        page=LISTED,
        sessions={"S0001": one},
    )
    html = out["ids"]["s-detail"]
    assert "<h1" not in html and '<h2 class="h1">Round</h2>' in html
    assert '<h3 class="h2">Item</h3>' in html and '<h6 class="h6">Deep</h6>' in html


# ---- the second look (round 2 of the review)


OLD = "drug/setting"


def split_round(tmp_path):
    """(files, db): a statement of two blanks in the deck, and a later round's card that replaces it."""
    files = round_files(tmp_path, {"S0001": []})
    base = dict(
        page(tmp_path, db={}, files=round_files(tmp_path, {"S0001": [round_card(1)]}))["db"][CARD]
    )
    base.update(fact=OLD, statement="st", cloze="{{c1::a}} {{c2::b}}")
    db = {"cards/st.c%d" % n: dict(base, id="st.c%d" % n, blank=n) for n in (1, 2)}
    new = dict(round_card(2, session="S0009", fact=OLD + "/dose"), replaces=OLD)
    files = round_files(tmp_path, {"S0009": [new]})
    return files, db, "cards/" + new["id"]


def resting(db):
    return [bool(db["cards/st.c%d" % n].get("gone")) for n in (1, 2)]


def test_a_blank_reviewed_during_the_load_still_makes_way_for_its_new_card(tmp_path):
    files, db, new = split_round(tmp_path)
    theirs = dict(db["cards/st.c1"], log=[["2026-11-28", 3, 0, 3]], state="review", s=3, d=5)
    out = page(tmp_path, db=db, files=files, meanwhile={new: {"cards/st.c1": theirs}})
    assert new in out["db"] and resting(out["db"]) == [True, True]
    assert out["db"]["cards/st.c1"]["log"] == theirs["log"]


def test_a_load_stopped_after_the_new_card_lays_the_old_text_to_rest_next_time(tmp_path):
    files, db, new = split_round(tmp_path)
    out = page(tmp_path, db=db, files=files, fail={"cards/st.c1": 1})
    assert new in out["db"] and resting(out["db"]) == [False, False]
    out = page(tmp_path, db=out["db"], files=files)
    assert resting(out["db"]) == [True, True]


def test_a_file_read_again_takes_out_nothing_newer(tmp_path):
    files, db, new = split_round(tmp_path)
    db = page(tmp_path, db=db, files=files)["db"]
    db.pop("deck/summary")
    later = dict(db["cards/st.c1"], gone=None, session="S0020", released="2027-01-01")
    out = page(tmp_path, db=dict(db, **{"cards/st.c1": later}), files=files)
    assert resting(out["db"]) == [False, True]


def test_a_card_had_from_another_round_takes_nothing_out(tmp_path):
    files, db, new = split_round(tmp_path)
    mine = dict(db["cards/st.c1"], id=new.split("/")[1], fact=OLD + "/dose", statement=None)
    out = page(tmp_path, db=dict(db, **{new: dict(mine, session="S0002")}), files=files)
    assert out["db"][new]["session"] == "S0002" and resting(out["db"]) == [False, False]


def test_a_card_changed_under_the_answer_is_not_rated_as_it_was(tmp_path):
    """The owner is known late, and his "Wrong" from another device is still being applied."""
    one, two = signable(1), signable(2, rests(1))
    made = signing_deck(tmp_path, one, two, actions=WRONG)
    late = dict(signatures(made)[0], done=False)
    out = signing_deck(
        tmp_path,
        one,
        two,
        sigs=[late],
        ownerLate=True,
        hangs=[path(2)],
        actions=[{"late": 4000}, "show-answer", {"lists": "answer"}, "rate-3", {"stop": True}],
    )
    now = out["db"][path(1)]
    assert now["suspended"] == "flagged" and now["log"] == one["log"]


def statement(deck, **more):  # noqa: F811
    base = dict(deck[1][CARD], fact=OLD, statement="st", cloze="{{c1::a}} {{c2::b}}", **more)
    return {"cards/st.c%d" % n: dict(base, id="st.c%d" % n, blank=n, n=n) for n in (1, 2)}


def test_the_card_on_the_screen_is_shown_anew_when_the_old_ones_go(tmp_path, deck):  # noqa: F811
    """Deleting the old cards takes over a version rewritten elsewhere; the one on the screen stayed
    the old text, and the next rating wrote it back."""
    db = {k: v for k, v in deck[1].items() if not k.startswith("cards/")}
    db.update(statement(deck))
    theirs = dict(rewritten(db["cards/st.c1"]), statement=None, blank=None)
    put = {"put": "cards/st.c1", "data": theirs}
    acts = ["show-answer", "more-open", "old-delete", put, "old-delete"]
    out = visit(tmp_path, (deck[0], db), *acts)
    assert "After it, give" in out["ids"]["cloze"]["html"] and out["ids"]["back"]["hidden"] is True
    out = visit(tmp_path, (deck[0], db), *acts, "show-answer", "rate-3")
    now = out["db"]["cards/st.c1"]
    assert now["cloze"] == theirs["cloze"] and len(now["log"]) == 1


def test_a_flag_that_failed_half_way_is_not_rated_away(tmp_path, deck):  # noqa: F811
    db = {k: v for k, v in deck[1].items() if not k.startswith("cards/")}
    db.update(statement(deck))
    acts = ["show-answer", "flag", "flag", "rate-3"]
    out = visit(tmp_path, (deck[0], db), *acts, fail={"cards/st.c2": 1})
    assert out["db"]["cards/st.c1"]["suspended"] == "flagged" and reviews(out) == 0
    assert "Could not set the card aside" in out["ids"]["status"]["text"]


def test_a_slow_list_is_waited_for(tmp_path, deck):  # noqa: F811
    slow = [{"late": True}, {"lists": "answer"}]
    out = visit(tmp_path, deck, *slow, "show-answer", listHangs=True)
    assert out["ids"]["face"]["hidden"] is False
    out = visit(tmp_path, deck, {"late": 60000}, listHangs=True)
    assert out["ids"]["empty-h"]["text"] == "Your cards could not be loaded"


def test_a_view_that_answers_from_its_copy_alone_still_saves(tmp_path, deck):  # noqa: F811
    more = {"copy": True, "online": True}
    out = visit(tmp_path, deck, "show-answer", "rate-3", {"late": 1500}, **more)
    assert reviews(out) == 1 and out["ids"]["status"]["text"] == ""
    # the second rating waits for nothing; without a connection none is saved
    two = ["show-answer", "rate-3", {"late": 1500}, "show-answer", "rate-3", {"stop": True}]
    assert reviews(visit(tmp_path, deck, *two, **more)) == 2
    out = visit(tmp_path, deck, *two, copy=True, online=False)
    assert reviews(out) == 0 and "Could not save" in out["ids"]["status"]["text"]


def test_a_copy_answered_once_is_asked_again(tmp_path, deck):  # noqa: F811
    theirs = rewritten(deck[1][CARD])
    acts = [{"online": True}, {"put": CARD, "data": theirs}, "show-answer", {"cached": deck[1]}]
    out = visit(tmp_path, deck, *acts, "rate-3", {"cached": None}, {"late": 1500})
    assert out["db"][CARD] == theirs and "changed meanwhile" in out["ids"]["status"]["text"]


def test_an_old_copy_never_replaces_what_the_page_read_itself(tmp_path, deck):  # noqa: F811
    # online, yet every answer comes from a copy older than the card on the screen
    old = rewritten(deck[1][CARD])
    acts = [{"online": True}, "show-answer", {"cached": dict(deck[1], **{CARD: old})}]
    out = visit(tmp_path, deck, *acts, "rate-3", {"late": 1500})
    assert reviews(out) == 1 and out["ids"]["status"]["text"] == ""
    assert out["db"][CARD]["cloze"] == deck[1][CARD]["cloze"] != old["cloze"]


def test_a_new_card_is_not_read_before_it_is_added(tmp_path):
    files = round_files(tmp_path, {"S0001": [round_card(n) for n in range(1, 9)]})
    out = page(tmp_path, db={}, files=files)
    assert not [p for p in out["reads"] if p.startswith("cards/")]
    # from a copy kept on the device the list proves nothing
    out = page(tmp_path, db={}, files=files, copy=True, online=False)
    assert not [p for p in out["db"] if p.startswith("cards/")]


def test_the_page_too_saves_where_every_answer_is_a_copy(tmp_path):
    steps = [{"online": True}, {"cached": {}}, USE[0], dict(USE[1], wait=1900)]
    assert played(tmp_path, steps, prefs={})["db_docs"][PREFS]["usage"]["value"] == "economy"
