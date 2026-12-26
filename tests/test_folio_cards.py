# SPDX-License-Identifier: MIT
"""Folio's cards (templates/folio/js/cards.js), what is new in them: undo of a rating, the queue of
ratings that are not saved, who signed a fact, the day that ends at 04:00, the count for home, and the
states before there are cards. What the old deck page did is tested on Folio by test_folio_cards_ported.py,
two devices on a bad connection by test_folio_cards_devices.py, the chain by test_folio_chain.py."""

import json
import re

import pytest

import folio
from conftest import load_script
from test_deck import round_card, round_files, stored_card

move = load_script("move_deck")
TODAY = "2026-12-22"
PAGE = {"schema": 1, "sessions": [], "deck": {"url": "https://claude.ai/deck", "home": "page"}}
RATE = ["c-show-answer", "c-rate-3"]
NOT_SAVED = "One rating is not saved yet. Keep the page open and it tries again by itself."


def new(n, **more):
    return dict(stored_card(n), rests_on=[], **more)


def due(n, **more):
    """A card reviewed on the 10th and due since a few days: the first is asked first."""
    was = {"state": "review", "s": 6.0, "d": 5.0, "last": "2026-12-10", "reps": 1}
    was["due"] = "2026-12-%d" % (15 + n)
    log = more.pop("log", [["2026-12-10", 3, 0, 6]])
    return dict(new(n), log=log, **dict(was, **more))


def db_of(*cards, **docs):
    return dict({"cards/" + c["id"]: c for c in cards}, **docs)


def opened(tmp_path, db, actions=(), page=None, **more):
    return folio.run(
        tmp_path,
        actions,
        page=page or PAGE,
        db=db,
        **dict({"hash": "#cards", "today": TODAY}, **more),
    )


def end(out, card):
    return out["db"]["cards/" + card["id"]]


def key(card):
    return "cards/" + card["id"]


def kept(out):
    """The ratings this browser's storage still has to save."""
    all_ = [json.loads(v) for k, v in out["storage"].items() if k.startswith("cme-rating-")]
    return [e for e in all_ if not e.get("landed")]


# ---- a review's own mark, the fifth part of it in a card's log --------------------------------------


def test_every_reader_of_a_log_takes_a_review_with_its_mark(tmp_path):
    """The exports, the summary, the chain and the tool that moves a deck: each reads it as the four
    parts it always had."""
    out = opened(tmp_path, db_of(due(1)), RATE + [{"wait": 6000}])
    card = end(out, due(1))
    first, second = card["log"]
    assert len(first) == 4 and len(second) == 5 and second[:3] == [TODAY, 3, 12] and second[4]
    assert out["db"]["deck/summary"]["recall_by_topic"] == {"HEME-01": [1, 1]}
    assert move.card_problems(card["id"], card) == [] and move.reviews(card) == 2
    more = opened(
        tmp_path, out["db"], ["c-export-csv", "c-export-anki"], hash="#deck", downloads=True
    )
    csv, anki = (f["data"] for f in more["saved"])
    said = ";".join(":".join(str(x) for x in r[:4]) for r in card["log"])
    assert said in csv and second[4] not in csv + anki
    plain = dict(card, log=[r[:4] for r in card["log"]])
    logs = "[%s, %s].map(c => [Chain.seed([c]).days, DeckComforts.canRetire(c)])"
    marked, bare = folio.core(tmp_path, logs % (json.dumps(card), json.dumps(plain)))
    assert marked == bare and marked[0][TODAY] == "r"


# ---- undo ----------------------------------------------------------------------------------------


def test_a_rating_says_when_the_card_is_back_and_can_be_taken_back(tmp_path):
    a, b = due(1), due(2)
    out = opened(tmp_path, db_of(a, b), RATE)
    assert out.seen("c-rated").replace("\n", " ") == "Last card rated Good. Back in 33 days. Undo"
    log = end(out, a)["log"]
    assert len(log) == 2 and len(log[1]) == 5 and len(log[1][4]) > 10
    out = opened(tmp_path, db_of(a, b), [*RATE, "c-rate-undo"])
    assert end(out, a) == a and not out.shown("c-rated")  # the exact document
    assert out.shown("c-back") and "1 mg" in out.seen("c-cloze") and out["focus"] == "c-bar-rate"
    assert out.seen("c-left") == "2 left"
    out = opened(tmp_path, db_of(a, b), [*RATE, "c-rate-undo", "c-rate-1", *RATE])
    assert [r[1] for r in end(out, a)["log"][1:]] == [1] and len(end(out, b)["log"]) == 2


@pytest.mark.parametrize(
    "g, said",
    [
        (1, "Last card rated Again. Back later today."),
        (2, "Last card rated Hard. Back tomorrow."),
        (4, "Last card rated Easy. Back in 16 days."),
    ],
)
def test_what_a_rating_says(tmp_path, g, said):
    out = opened(tmp_path, db_of(new(1), new(2)), ["c-show-answer", "c-rate-%d" % g])
    assert out.seen("c-rated").startswith(said)


AGAIN = ["c-show-answer", "c-rate-1"]


@pytest.mark.parametrize(
    "others", [(due(2), due(3)), (new(2), dict(new(3), n=1)), (due(2), new(3))]
)
def test_a_card_failed_comes_back_after_every_other_card_of_the_day(tmp_path, others):
    """New cards too: with only those left, the card just failed was the next one."""
    cards = db_of(due(1), *others)
    for n, shown in ((0, "2 mg"), (1, "3 mg"), (2, "1 mg")):
        out = opened(tmp_path, cards, [*AGAIN, *RATE * n, "c-show-answer"])
        assert shown in out.seen("c-cloze"), n


def test_failed_cards_take_turns_and_only_the_last_one_comes_at_once(tmp_path):
    # by id alone, the card just failed could be the next one again
    cards = sorted((due(1), due(2), due(3)), key=lambda c: c["id"], reverse=True)
    cards = [dict(c, due="2026-12-%d" % (15 + n)) for n, c in enumerate(cards)]
    names = [re.search(r"\d+ mg", c["cloze"]).group() for c in cards]
    for n in range(1, 8):
        out = opened(tmp_path, db_of(*cards), [*AGAIN * n, "c-show-answer"])
        assert names[n % 3] in out.seen("c-cloze"), n
    out = opened(tmp_path, db_of(due(1)), [*AGAIN * 2, "c-show-answer"])
    assert "1 mg" in out.seen("c-cloze") and out.seen("c-left") == "1 left"


def test_a_failed_card_waits_its_turn_when_the_page_is_opened_anew(tmp_path):
    out = opened(tmp_path, db_of(due(1), new(2)), AGAIN)
    out = opened(
        tmp_path, {k: v for k, v in out["db"].items() if k.startswith("cards/")}, ["c-show-answer"]
    )
    assert "2 mg" in out.seen("c-cloze")


@pytest.mark.parametrize(
    "then",
    [
        ["c-show-answer", "c-rate-3"],
        [{"go": "#deck"}, {"go": "#cards"}],
        [{"go": "#"}, {"back": True}],
    ],
)
def test_undo_stands_until_the_next_rating_or_leaving(tmp_path, then):
    out = opened(tmp_path, db_of(due(1), due(2), due(3)), [*RATE, "c-show-answer"])
    assert out.shown("c-rate-undo")  # the next card's answer does not end it
    out = opened(tmp_path, db_of(due(1), due(2), due(3)), [*RATE, *then])
    n = sum(len(d["log"]) - 1 for k, d in out["db"].items() if k.startswith("cards/"))
    assert n == (2 if "c-rate-3" in then else 1)
    assert out.shown("c-rate-undo") == ("c-rate-3" in then)
    if "c-rate-3" in then:  # and it is the last one's
        out = opened(tmp_path, db_of(due(1), due(2), due(3)), [*RATE, *then, "c-rate-undo"])
        assert len(end(out, due(1))["log"]) == 2 and end(out, due(2)) == due(2)


def test_the_last_card_can_be_taken_back_from_the_end_of_the_day(tmp_path):
    out = opened(tmp_path, db_of(due(1)), [*RATE, "c-rate-undo"])
    assert end(out, due(1)) == due(1) and out.shown("c-bar-rate") and not out.shown("c-empty")


def test_undo_leaves_a_card_changed_on_another_device_and_says_so(tmp_path):
    theirs = dict(due(1), cloze="Give {{c1::9 mg}} now.", session="S0099", due=TODAY)
    acts = [*RATE, {"put": key(due(1)), "data": theirs}, "c-rate-undo"]
    out = opened(tmp_path, db_of(due(1), due(2)), acts)
    assert end(out, due(1)) == theirs and "changed meanwhile" in out.seen("c-status")
    assert out.shown("c-show-answer") and "9 mg" not in out.seen("c-cloze")  # as it is now, closed
    # reviewed there once more: the rating is under theirs, and stays
    mine = end(opened(tmp_path, db_of(due(1), due(2)), RATE), due(1))
    theirs = dict(mine, log=mine["log"] + [[TODAY, 4, 0, 60, "theirs"]], due="2027-02-20")
    acts = [*RATE, {"put": key(due(1)), "data": theirs}, "c-rate-undo"]
    out = opened(tmp_path, db_of(due(1), due(2)), acts)
    assert end(out, due(1)) == theirs and "so the rating stands" in out.seen("c-status")


def test_undo_is_not_offered_for_what_changed_since(tmp_path):
    again = [
        "c-show-answer",
        "c-rate-1",
        "c-show-answer",
        "c-suggest",
        {"type": "c-suggest-text", "value": "More"},
    ]
    out = opened(tmp_path, db_of(due(1)), [*again, "c-suggest-save"])
    assert not out.shown("c-rated") and end(out, due(1))["suggestion"]["text"] == "More"


@pytest.mark.parametrize("hang", ["get", "set", "answer"])
def test_undo_of_a_rating_on_its_way(tmp_path, hang):
    """Not sent, under way, or saved without an answer: the card ends as it was."""
    acts = [{"hang": hang}, *RATE, "c-rate-undo", {"late": True}, {"hang": None}, {"wait": 30000}]
    out = opened(tmp_path, db_of(due(1), due(2)), acts)
    assert end(out, due(1)) == due(1) and kept(out) == [] and not out.shown("c-unsaved")


def test_undo_of_a_rating_still_waiting_writes_nothing(tmp_path):
    acts = [{"db": "down"}, *RATE, {"stop": True}]
    assert opened(tmp_path, db_of(due(1), due(2)), acts).seen("c-unsaved").startswith(NOT_SAVED)
    acts = [{"db": "down"}, *RATE, "c-rate-undo", {"db": "up"}, {"wait": 6000}]
    out = opened(tmp_path, db_of(due(1), due(2)), acts)
    assert not [w for w in out["writes"] if w.startswith("cards/")] and not out.shown("c-unsaved")


def test_undo_before_the_rating_has_left_writes_nothing(tmp_path):
    acts = [*RATE, "c-rate-undo", {"wait": 3000}]
    out = opened(tmp_path, db_of(due(1), due(2)), acts, latency=100)
    assert not [w for w in out["writes"] if w.startswith("cards/")]


def test_an_undo_that_is_not_saved_waits_and_says_so(tmp_path):
    acts = [*RATE, {"db": "down"}, "c-rate-undo", {"stop": True}]
    out = opened(tmp_path, db_of(due(1), due(2)), acts)
    assert out.seen("c-unsaved").startswith("One rating taken back is not saved yet.")
    acts = [*acts[:-1], "c-rate-4", {"db": "up"}, "c-unsaved-try"]
    out = opened(tmp_path, db_of(due(1), due(2)), acts)
    assert [r[1] for r in end(out, due(1))["log"][1:]] == [4] and not out.shown("c-unsaved")
    # the page closed before it was: put right at the next visit
    acts = [*RATE, {"db": "down"}, "c-rate-undo", {"reload": True}, {"db": "up"}, {"wait": 20000}]
    out = opened(tmp_path, db_of(due(1), due(2)), [*acts, {"press": "Try again"}, {"wait": 500}])
    assert end(out, due(1)) == due(1)


# ---- ratings that are not saved ------------------------------------------------------------------


def test_a_rating_that_is_not_saved_waits_and_the_next_card_comes(tmp_path):
    out = opened(tmp_path, db_of(due(1), due(2)), [*RATE, {"stop": True}], fail={"cards/*": 9})
    assert out.seen("c-unsaved").startswith(NOT_SAVED) and "2 mg" not in out.seen("c-cloze")
    assert out.shown("c-show-answer") and len(kept(out)) == 1
    two = opened(
        tmp_path, db_of(due(1), due(2)), [*RATE, *RATE, {"stop": True}], fail={"cards/*": 9}
    )
    assert two.seen("c-unsaved").startswith("Two ratings are not saved yet.")


def test_it_is_tried_after_5_15_45_and_every_60_seconds(tmp_path):
    n = {}
    for wait in (4, 6, 19, 21, 64, 66, 124, 126, 184, 186):
        out = opened(
            tmp_path,
            db_of(due(1), due(2)),
            [*RATE, {"wait": wait * 1000}, {"stop": True}],
            fail={"cards/*": 99},
            replace=dict(
                folio.filled(),
                **{
                    "js/cards.js": [
                        [
                            "async function settle(e){",
                            "async function settle(e){ document.title = 'n' + (window._n = (window._n || 0) + 1);",
                        ]
                    ]
                },
            ),
        )
        n[wait] = int(out["title"][1:])
    assert n == {4: 1, 6: 2, 19: 2, 21: 3, 64: 3, 66: 4, 124: 4, 126: 5, 184: 5, 186: 6}


@pytest.mark.parametrize(
    "back",
    [
        ["c-unsaved-try"],
        [{"online": False}, {"online": True}],
        [{"visibility": "hidden"}, {"visibility": "visible"}],
    ],
)
def test_it_is_tried_at_once_when_the_learner_or_the_connection_is_back(tmp_path, back):
    out = opened(
        tmp_path, db_of(due(1), due(2)), [*RATE, *back, {"stop": True}], fail={"cards/*": 1}
    )
    assert len(end(out, due(1))["log"]) == 2 and not out.shown("c-unsaved") and kept(out) == []


def test_elsewhere_on_the_page_it_is_said_under_the_header(tmp_path):
    out = opened(
        tmp_path, db_of(due(1), due(2)), [*RATE, {"go": "#"}, {"stop": True}], fail={"cards/*": 9}
    )
    assert NOT_SAVED in out.seen("notice")
    out = opened(
        tmp_path,
        db_of(due(1), due(2)),
        [*RATE, {"go": "#"}, {"press": "Try now"}],
        fail={"cards/*": 1},
    )
    assert out.seen("notice") == "" and len(end(out, due(1))["log"]) == 2


def test_a_page_closed_meanwhile_saves_it_at_the_next_visit_on_its_own_day(tmp_path):
    down = [{"db": "down"}, *RATE, {"clock": 3 * 86400000}, {"db": "up"}, {"reload": True}]
    out = opened(tmp_path, db_of(due(1), due(2)), down)
    (r,) = end(out, due(1))["log"][1:]
    assert r[:4] == [TODAY, 3, 12, 33] and kept(out) == []
    assert end(out, due(1))["due"] == "2027-01-24"
    # also when the cards are not opened, and then no list of cards is read
    out = opened(
        tmp_path,
        db_of(due(1), due(2)),
        [{"db": "down"}, *RATE, {"go": "#"}, {"db": "up"}, {"reload": True}],
    )
    assert len(end(out, due(1))["log"]) == 2 and out["reads"].count("cards") == 1


def test_without_a_storage_a_new_version_of_the_page_takes_it_over(tmp_path):
    acts = [{"db": "down"}, *RATE, "c-show-answer", {"db": "up"}, {"hot": True}]
    out = opened(tmp_path, db_of(due(1), due(2), due(3)), acts, storage=False, hot=True)
    assert len(end(out, due(1))["log"]) == 2
    assert out.shown("c-back") and "2 mg" in out.seen("c-cloze")  # and the card is open as it was
    typed = [
        "c-show-answer",
        "c-suggest",
        {"type": "c-suggest-text", "value": "Half a sen"},
        {"hot": True},
    ]
    out = opened(tmp_path, db_of(due(1)), typed, hot=True)
    assert out["ids"]["c-suggest-text"]["value"] == "Half a sen" and out.shown("c-suggest-text")


def test_with_a_storage_the_new_version_saves_it_once(tmp_path):
    acts = [{"db": "down"}, *RATE, {"db": "up"}, {"hot": True}, {"wait": 70000}]
    out = opened(tmp_path, db_of(due(1), due(2)), acts, hot=True)
    assert len(end(out, due(1))["log"]) == 2 and out["writes"].count(key(due(1))) == 1


def test_practising_and_one_topic_go_on_in_a_new_version(tmp_path):
    acts = [{"go": "#deck"}, "c-cram", *RATE, {"hot": True}]
    out = opened(tmp_path, db_of(due(1), due(2), due(3)), acts, hot=True)
    assert out.shown("c-cram-bar") and out.seen("c-left") == "2 left"
    out = opened(tmp_path, db_of(due(1)), [{"go": "#deck"}, "c-filter", {"hot": True}], hot=True)
    assert out.shown("c-only")


def test_a_rating_that_landed_without_an_answer_is_there_once(tmp_path):
    lost = [{"hang": "answer"}, *RATE, {"hang": None}]
    for then in ([{"reload": True}], [{"late": True}, {"wait": 6000}]):
        out = opened(tmp_path, db_of(due(1), due(2)), lost + then)
        assert len(end(out, due(1))["log"]) == 2 and out["writes"].count(key(due(1))) == 1
        assert out.seen("notice") == out.seen("c-status") == ""  # and nothing is said to be wrong


def test_one_that_waits_is_not_used_on_a_card_that_moved_on_and_says_so(tmp_path):
    theirs = dict(
        due(1), last=TODAY, due="2027-02-01", log=due(1)["log"] + [[TODAY, 4, 12, 41, "theirs"]]
    )
    acts = [
        {"db": "down"},
        *RATE,
        {"put": key(due(1)), "data": theirs},
        {"db": "up"},
        {"reload": True},
    ]
    out = opened(tmp_path, db_of(due(1), due(2)), acts)
    assert end(out, due(1)) == theirs and kept(out) == []
    assert "One rating was not used: the card had been reviewed on another device" in out.seen(
        "notice"
    )
    out = opened(tmp_path, db_of(due(1), due(2)), [*acts, {"press": "Close"}])
    assert out.seen("notice") == ""


def test_a_suggestion_or_a_signature_made_meanwhile_is_kept_under_the_rating(tmp_path):
    for more in ({"suggestion": {"text": "Add", "on": TODAY}}, {"signed": {"on": TODAY}}):
        theirs = dict(due(1), **more)
        out = opened(
            tmp_path,
            db_of(due(1), due(2)),
            ["c-show-answer", {"put": key(due(1)), "data": theirs}, "c-rate-3"],
        )
        now = end(out, due(1))
        assert len(now["log"]) == 2 and {k: now[k] for k in more} == more


def test_a_rating_and_what_follows_on_the_same_card(tmp_path):
    """Again, not saved; the card comes back, is rated, gets a suggestion: everything lands, in order."""
    acts = [
        {"db": "down"},
        "c-show-answer",
        "c-rate-1",
        "c-show-answer",
        "c-rate-3",
        {"stop": True},
    ]
    out = opened(tmp_path, db_of(due(1)), acts)
    assert len(kept(out)) == 2
    out = opened(tmp_path, db_of(due(1)), [*acts[:-1], {"db": "up"}, "c-unsaved-try"])
    assert [r[1] for r in end(out, due(1))["log"][1:]] == [1, 3]
    # the first of them fails once more: the second waits for it
    more = [{"fail": {key(due(1)): 1}}, {"db": "up"}, "c-unsaved-try", {"wait": 60000}]
    out = opened(tmp_path, db_of(due(1)), [*acts[:-1], *more])
    assert [r[1] for r in end(out, due(1))["log"][1:]] == [1, 3] and out.seen("notice") == ""
    acts = ["c-show-answer", "c-rate-1", "c-show-answer", "c-delete", {"wait": 6000}]
    out = opened(tmp_path, db_of(due(1)), acts, fail={"cards/*": 1})
    now = end(out, due(1))
    assert now["gone"] == TODAY and [r[1] for r in now["log"][1:]] == [1] and kept(out) == []


def test_a_card_that_cannot_be_read_holds_up_no_other(tmp_path):
    acts = [{"unreadable": key(due(1))}, *RATE, *RATE]
    out = opened(tmp_path, db_of(due(1), due(2)), [*acts, {"stop": True}])
    assert len(end(out, due(2))["log"]) == 2 and out.seen("c-unsaved").startswith(NOT_SAVED)


def test_a_late_write_over_a_saved_rating_is_put_right_at_the_next_visit(tmp_path):
    out = opened(
        tmp_path,
        db_of(due(1), due(2)),
        [*RATE, {"put": key(due(1)), "data": due(1)}, {"reload": True}],
    )
    assert len(end(out, due(1))["log"]) == 2
    # but a card rewritten since has every right to an empty log
    fresh = dict(new(1), cloze="Give {{c1::7 mg}}.", session="S0009")
    out = opened(
        tmp_path,
        db_of(due(1), due(2)),
        [*RATE, {"put": key(due(1)), "data": fresh}, {"reload": True}],
    )
    assert end(out, due(1)) == fresh and out.seen("notice") == ""


def test_a_storage_with_nonsense_in_it_is_no_harm(tmp_path):
    junk = {
        "cme-rating-1": "{",
        "cme-rating-2": "null",
        "cme-rating-3": '{"k":"3","op":"rate","id":"x","at":1}',
        "cme-rating-4": '{"k":"5"}',
    }
    out = opened(tmp_path, db_of(due(1)), RATE, storage=junk)
    assert len(end(out, due(1))["log"]) == 2


# from test_two_devices.py, with what is new: the rating waits
def test_a_copy_kept_on_the_device_is_no_reading(tmp_path):
    db = db_of(due(1), due(2))
    out = opened(tmp_path, db, [{"online": False}, {"cached": db}, *RATE, {"stop": True}])
    assert end(out, due(1)) == due(1) and out.shown("c-unsaved")
    out = opened(
        tmp_path, db, [{"online": False}, {"cached": db}, *RATE, {"cached": None}, {"online": True}]
    )
    assert len(end(out, due(1))["log"]) == 2 and not out.shown("c-unsaved")


def test_a_view_that_answers_from_its_copy_alone_saves_nothing_and_says_so(tmp_path):
    """A copy may be older than another device's review: the ratings wait for the database itself."""
    db = db_of(due(1), due(2), **{"deck/summary": {"format": 1, "total": 2}})
    two = [{"wait": 1500}, *RATE, {"wait": 1500}, *RATE, {"wait": 4000}]
    for online in (True, False):
        out = opened(tmp_path, db, [*two, {"stop": True}], copy=True, online=online)
        assert [w for w in out["writes"] if not w.startswith("deck-ids/")] == [] and len(
            kept(out)
        ) == 2
        assert out.seen("c-unsaved").startswith("Two ratings are not saved yet.")
    out = opened(tmp_path, db, [*two, {"copy": False}, {"wait": 70000}], copy=True)
    assert [len(end(out, due(n))["log"]) for n in (1, 2)] == [2, 2] and kept(out) == []


@pytest.mark.parametrize("call", ["get", "set"])
def test_a_call_never_answered_is_tried_again(tmp_path, call):
    hang = [{"hang": call}, *RATE, {"late": True}]
    out = opened(tmp_path, db_of(due(1), due(2)), [*hang, {"stop": True}])
    assert out.shown("c-unsaved") and out.shown("c-show-answer")
    out = opened(tmp_path, db_of(due(1), due(2)), [*hang, {"hang": None}, {"wait": 6000}])
    assert len(end(out, due(1))["log"]) == 2 and not out.shown("c-unsaved")


# from test_deck_edges.py
def test_back_without_a_connection_the_card_stays(tmp_path):
    away = [
        {"visibility": "hidden"},
        {"wait": 10 * 60000},
        {"db": "down"},
        {"visibility": "visible"},
    ]
    out = opened(
        tmp_path,
        db_of(due(1), due(2)),
        ["c-show-answer", *away, {"key": "3"}, {"db": "up"}, {"wait": 6000}],
    )
    assert len(end(out, due(1))["log"]) == 2 and out.shown("c-show-answer")


def test_the_focus_goes_on(tmp_path):
    # on the group of ratings, never on one of them: Enter pressed twice must not rate the card
    db = db_of(due(1), due(2))
    assert opened(tmp_path, db, ["c-show-answer"])["focus"] == "c-bar-rate"
    assert opened(tmp_path, db, RATE)["focus"] == "c-show-answer"
    assert opened(tmp_path, db, [*RATE, *RATE])["focus"] == "c-empty-h"
    # opened by a key while the focus was elsewhere: left where it was
    out = opened(tmp_path, db, [{"focus": "brand"}, {"key": " ", "tag": "BODY"}])
    assert out.shown("c-back") and out["focus"] == "brand"


def test_the_keys_of_a_whole_session(tmp_path):
    keys = [{"key": k} for k in (" ", "3", "Enter", "1", "x", "3", " ", " ", "4", " ", "2")]
    out = opened(tmp_path, db_of(due(1), due(2)), [{"focus": "c-show-answer"}, *keys])
    assert [r[1] for n in (1, 2) for r in end(out, due(n))["log"][1:]] == [3, 1, 4]
    for held in ("ctrl", "meta", "alt"):
        out = opened(tmp_path, db_of(due(1)), ["c-show-answer", {"key": "3", held: True}])
        assert end(out, due(1)) == due(1)
        assert not opened(tmp_path, db_of(due(1)), [{"key": " ", "tag": "BODY", held: True}]).shown(
            "c-back"
        )
    # a digit rates nothing in Deck options, in a field, or under the menu
    for where in (
        [{"go": "#deck"}, {"key": "3", "tag": "BODY"}],
        ["c-suggest", {"key": "3", "on": "c-suggest-text"}],
    ):
        out = opened(tmp_path, db_of(due(1)), ["c-show-answer", *where])
        assert end(out, due(1)) == due(1)
    out = opened(
        tmp_path,
        db_of(due(1)),
        ["c-show-answer", "menu-button", {"key": "3", "tag": "BODY"}],
        width=390,
    )
    assert end(out, due(1)) == due(1)


# ---- the text of a card --------------------------------------------------------------------------


def test_the_blank_is_a_line_that_is_read_as_blank(tmp_path):
    out = opened(tmp_path, db_of(due(1)))
    html = out.html("c-cloze")
    assert (
        '<span class="blank" role="img" aria-label="blank">' in html
        and "…" not in html
        and "[" not in html
    )
    out = opened(tmp_path, db_of(due(1, cloze="Give {{c1::1 mg::how &much}}.")))
    assert '<span class="sr">blank: </span>how &amp;much</span>' in out.html(
        "c-cloze"
    ) and "[" not in out.html("c-cloze")
    # each old blank, too, and brackets of the text itself stay
    out = opened(tmp_path, db_of(due(1, cloze="[a] {{c1::x}} {{c2::y::[z]}}")))
    assert (
        out.html("c-cloze").count('class="blank"') == 2
        and out.seen("c-cloze").startswith("[a]")
        and "[z]" in out.seen("c-cloze")
    )


CLAIM = {
    "id": "k1",
    "point": "W-1",
    "standing": "checked",
    "statement": "Give 1 mg.",
    "source": {"title": "G", "body": "B", "year": 2024},
    "locator": "2",
    "url": "https://example.org/x",
}


@pytest.mark.parametrize(
    "signed, said",
    [
        ({"on": "2026-12-14"}, "Guideline (2024). Signed by a physician, 14 December 2026."),
        ({"on": "2025-12-14"}, "Guideline (2024). Signed by a physician, 14 December 2025."),
        (
            "2026-12-14",
            "Guideline (2024). Signed by a physician, 14 December 2026.",
        ),  # deck-core.js applySigned
        (False, "Guideline (2024). No physician has signed this fact."),
        (None, "Guideline (2024). No signature is recorded for this fact."),
    ],
)
def test_the_source_line_says_who_signed(tmp_path, signed, said):
    assert (
        opened(tmp_path, db_of(due(1, signed=signed)), ["c-show-answer"]).seen("c-source") == said
    )


def test_an_unsigned_card_is_never_said_to_be_signed(tmp_path):
    mark = "[UNSIGNED: no physician has signed this figure] Give {{c1::1 mg}}."
    out = opened(
        tmp_path, db_of(due(1, signed={"on": TODAY}, unsigned=True, cloze=mark)), ["c-show-answer"]
    )
    assert "No physician has signed this fact." in out.seen("c-source")
    assert "UNSIGNED" in out.seen("c-unsigned")
    out = owner(tmp_path, due(1, unsigned=True, cloze=mark), SIGN[:1])
    assert "You have signed" not in out.seen("c-unsigned")  # he has signed nothing on it


def owner(tmp_path, card, actions=(), **more):
    store = more.pop("store", None) or {"schema": 1, "sessions": [], "signing": "since-1"}
    docs = {"deck/signing": {"since": "since-1"}}
    docs.update(more.pop("docs", {}))
    return opened(
        tmp_path,
        dict(db_of(card, due(2)), **docs),
        actions,
        owner=True,
        extra={"cards/index.json": store},
        **more,
    )


SIGN = ["c-show-answer", {"press": "Sign", "wait": 700}, "c-sign-go"]


def test_a_signature_made_on_the_card_counts_at_once(tmp_path):
    card = due(1, rests_on=[CLAIM], signed=False)
    out = owner(tmp_path, card, SIGN[:1])
    assert "No physician has signed this fact." in out.seen("c-source")
    out = owner(tmp_path, card, SIGN)
    assert "Signed by a physician, 22 December 2026." in out.seen("c-source")
    # a card that names no claim is not signed by the owner's having signed nothing
    out = owner(tmp_path, due(1, signed=False), SIGN[:1])
    assert "No physician has signed this fact." in out.seen("c-source")


def test_the_signed_field_of_a_round_reaches_the_card(tmp_path):
    files = round_files(
        tmp_path,
        {
            "S0001": [
                dict(round_card(1), signed={"on": "2026-12-01"}),
                dict(round_card(2), signed=False),
                round_card(3),
            ]
        },
    )
    out = opened(tmp_path, {}, files=str(files))
    got = {k: v.get("signed", "absent") for k, v in out["db"].items() if k.startswith("cards/")}
    assert list(got.values()) == [{"on": "2026-12-01"}, False, "absent"]


# ---- the move from the old deck ------------------------------------------------------------------


MOVED = [{"id": "k9", "at": "2026-12-01T08:00:00Z"}]


@pytest.mark.parametrize("signing", ["not set up", "no page", "set up"])
def test_what_the_summary_says_of_rejected_claims_is_never_dropped(tmp_path, signing):
    """An entry left behind in the old deck still holds a card back from a round prepared before it."""
    docs = {"deck/summary": {"format": 1, "claims_moved": MOVED, "merged": ["S0007"]}}
    acts = [{"wait": 5000}, *RATE, {"wait": 3000}]
    if signing == "no page":
        out = opened(tmp_path, dict(db_of(due(1), due(2)), **docs), acts)
    else:
        if signing == "not set up":
            docs["deck/signing"] = None
        out = owner(tmp_path, due(1), acts, docs=docs)
    sm = out["db"]["deck/summary"]
    assert sm["claims_moved"] == MOVED and sm["total"] == 2 and sm["merged"] == ["S0007"]


def test_a_round_another_device_added_stays_in_the_summary(tmp_path):
    theirs = {"format": 1, "merged": ["S0008", "S0009"]}
    docs = {"deck/summary": {"format": 1, "merged": ["S0008"]}}
    acts = [{"wait": 5000}, {"put": "deck/summary", "data": theirs}, *RATE, {"wait": 3000}]
    out = opened(tmp_path, dict(db_of(due(1), due(2)), **docs), acts)
    assert sorted(out["db"]["deck/summary"]["merged"]) == ["S0008", "S0009"]


def test_an_entry_made_here_is_added_and_one_undone_here_goes(tmp_path):
    card = due(1, rests_on=[CLAIM])
    docs = {"deck/summary": {"format": 1, "claims_moved": MOVED}}
    wrong = [
        "c-show-answer",
        {"press": "Wrong"},
        {"type": "c-sg-note", "value": "It says 2.", "wait": 700},
        "c-sign-go",
        {"wait": 3000},
    ]
    out = owner(tmp_path, card, wrong, docs=docs)
    assert [x["id"] for x in out["db"]["deck/summary"]["claims_moved"]] == ["k1", "k9"]
    out = owner(tmp_path, card, [*wrong, "c-sign-undo", {"wait": 3000}], docs=docs)
    assert [x["id"] for x in out["db"]["deck/summary"]["claims_moved"]] == ["k9"]


def test_a_card_set_aside_by_a_wrong_left_behind_is_not_brought_back(tmp_path):
    aside = {"suspended": "claim_aside", "rests_on": [CLAIM]}
    wrong = due(1, signs=[{"sig": "sg-old", "was": {"suspended": False}}], **aside)
    edit = due(
        3, signs=[{"sig": "sg-old2", "was": {"suspended": False, "rests_on": [CLAIM]}}], **aside
    )
    bank = due(4, **aside)  # set aside because the bank did not take an entry: no trace of one
    docs = db_of(edit, bank)
    out = owner(tmp_path, wrong, [{"go": "#deck"}, "c-aside-open"], docs=docs)
    ids = out.html("c-aside-list")
    assert out.seen("c-n-aside") == "3" and [
        ('data-id="%s"' % c["id"]) in ids for c in (wrong, edit, bank)
    ] == [False, True, True]


def test_without_an_index_nothing_is_added_and_nothing_goes(tmp_path):
    """Right after the move the page may open before its round files are there."""
    old = due(5, deleted={"on": "2026-12-01", "old": False}, gone="2026-12-01")
    aside = due(6, suspended="flagged", flag={"on": "2026-12-01"})
    db = db_of(
        due(1, due="2026-12-30"),
        new(2),
        old,
        aside,
        **{"deck/summary": {"format": 1, "merged": ["S0001"]}},
    )
    cards = {k: v for k, v in db.items() if k.startswith("cards/")}
    down = {"actions": [{"files": "error"}, {"go": "#cards"}, {"wait": 3000}], "hash": ""}
    for more in ({}, down):  # not there, or not to be had
        out = opened(tmp_path, db, **more)
        assert {k: v for k, v in out["db"].items() if k.startswith("cards/")} == cards
        assert out["db"]["deck/summary"]["merged"] == ["S0001"] and out.shown("c-show-answer")


# ---- days ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "time, day", [("23:59", "2026-12-22"), ("03:59", "2026-12-21"), ("04:00", "2026-12-22")]
)
def test_the_day_of_a_review_ends_at_four(tmp_path, time, day):
    card = due(1)
    out = opened(tmp_path, db_of(card, due(2, due=TODAY)), RATE, time=time)
    assert end(out, card)["log"][1][0] == end(out, card)["last"] == day
    # what is due on the 22nd is not due before four that night
    assert (
        out.seen("c-left") == "1 left"
        if day == TODAY
        else out.seen("c-empty-h") == "That’s all for today."
    )
    assert out["db"]["deck/summary"]["due_from"] == day


def test_a_card_reviewed_after_midnight_by_the_old_deck_keeps_its_dates_in_order(tmp_path):
    """The old deck dated a review at 00:30 with the new date; at 01:00 the day is still the evening before."""
    done = due(
        1,
        last="2026-12-22",
        due="2026-12-21",
        log=[["2026-12-10", 3, 0, 6], ["2026-12-22", 1, 12, 0]],
    )
    out = opened(tmp_path, db_of(done), RATE, time="01:00")
    now = end(out, done)
    assert [r[0] for r in now["log"]] == ["2026-12-10", "2026-12-22", "2026-12-22"]
    assert now["log"][2][2] == 0 and now["last"] == "2026-12-22" and now["due"] > "2026-12-22"
    # it is today's review for the chain; a clock that is days off is not followed
    assert out["db"]["deck/days"]["days"]["2026-12-21"] == "r"
    far = due(1, last="2027-06-01", due="2026-12-21")
    out = opened(tmp_path, db_of(far), RATE, time="01:00")
    assert end(out, far)["last"] == "2026-12-21"


def test_a_page_left_open_over_the_end_of_the_day(tmp_path):
    db = db_of(due(1), due(2, due="2026-12-23"))
    out = opened(tmp_path, db, [*RATE, {"wait": 3 * 3600 * 1000}], time="23:30")
    assert out.shown("c-empty")  # 02:30: still the same day
    out = opened(tmp_path, db, [*RATE, {"wait": 5 * 3600 * 1000}], time="23:30")
    assert out.shown("c-show-answer") and out["db"]["deck/summary"]["due_from"] == "2026-12-23"
    # an answer being read is not taken away, and is rated on the new day
    out = opened(tmp_path, db, ["c-show-answer", {"wait": 5 * 3600 * 1000}], time="23:30")
    assert out.shown("c-back")
    out = opened(
        tmp_path, db, ["c-show-answer", {"wait": 5 * 3600 * 1000}, "c-rate-3"], time="23:30"
    )
    assert end(out, due(1))["last"] == "2026-12-23"


def test_the_summary_carries_the_days_own_number_for_home(tmp_path):
    db = db_of(due(1), due(2), new(3), due(4, due="2026-12-23"))
    out = opened(tmp_path, db, RATE)
    assert out["db"]["deck/summary"]["queue"] == {"day": TODAY, "n": 2}
    out = opened(
        tmp_path,
        db,
        [*RATE, {"go": "#"}],
        page=dict(PAGE, sessions=[{"id": "S0001", "date": TODAY, "title": "T"}]),
    )
    assert "Two cards are due today." in out.seen("home-line")
    # it is there as soon as the cards are left, not a moment later
    out = opened(tmp_path, db, [*RATE, {"go": "#"}, {"stop": True}])
    assert out["db"]["deck/summary"]["queue"]["n"] == 2


@pytest.mark.parametrize("n", [1, 2])
def test_ratings_left_waiting_are_not_saved_under_a_list_being_read(tmp_path, n):
    """The list is slow and was made before they landed: the cards would be due again. (The receipts,
    where there is a storage, would put that right too: here they are not looked at.)"""
    db = db_of(due(1), due(2), due(3))
    first = opened(tmp_path, db, [{"db": "down"}, *RATE * n, {"stop": True}])
    acts = [{"wait": 5000}, {"lists": "answer"}, {"wait": 5000}]
    more = {"storage": first["storage"], "listHangs": True, "latency": 150}
    blind = [["if (complete) checkReceipts();", ""]]
    more["replace"] = dict(folio.filled(), **{"js/cards.js": blind})
    out = opened(tmp_path, first["db"], acts, **more)
    assert out.seen("c-left") == "%d left" % (3 - n) and not kept(out)
    assert [len(end(out, due(k))["log"]) for k in (1, 2)] == [2, n]


def test_the_cards_read_again_while_a_rating_waits(tmp_path):
    """A list read before the rating landed must not bring the card back for a second one."""
    away = [{"visibility": "hidden"}, {"wait": 6 * 60000}, {"db": "up"}, {"visibility": "visible"}]
    acts = [{"db": "down"}, *RATE, *away, {"wait": 5000}]
    out = opened(tmp_path, db_of(due(1), due(2)), acts, latency=150)
    assert len(end(out, due(1))["log"]) == 2 and out.seen("c-left") == "1 left"
    # nor one that is still being saved when the page comes back
    acts = [{"visibility": "hidden"}, {"clock": 6 * 60000}, *RATE, {"visibility": "visible"}]
    out = opened(tmp_path, db_of(due(1), due(2)), [*acts, {"wait": 5000}], latency=150)
    assert len(end(out, due(1))["log"]) == 2 and out.seen("c-left") == "1 left"


# ---- before there are cards ----------------------------------------------------------------------


@pytest.mark.parametrize("deck", [None, "no page"])
@pytest.mark.parametrize("view", ["#cards", "#deck"])
def test_before_there_are_cards(tmp_path, deck, view):
    page = None if deck else dict(PAGE, deck=None)
    out = folio.run(tmp_path, page=page or {"sessions": []}, db=db_of(due(1)), hash=view)
    assert out["h1"] == ["Your cards come from your rounds."] and out["reads"] == []


@pytest.mark.parametrize("home", ["own", None])
def test_while_the_cards_live_on_the_older_page(tmp_path, home):
    deck = {"url": "https://claude.ai/deck", "home": home}
    waiting = {
        "cme-rating-1": json.dumps(
            {
                "k": "1",
                "op": "rate",
                "id": due(1)["id"],
                "g": 3,
                "day": TODAY,
                "keep": 0.9,
                "base": "x",
                "at": 1,
            }
        )
    }
    out = opened(tmp_path, db_of(due(1)), page=dict(PAGE, deck=deck), storage=waiting)
    assert "older deck page" in out["h1"][0] and 'href="https://claude.ai/deck"' in out.html(
        "cards-root"
    )
    assert out["reads"] == [] and out["writes"] == [] and "cme-rating-1" in out["storage"]
    out = opened(tmp_path, {}, page=dict(PAGE, deck=dict(deck, url="javascript:alert(1)")))
    assert "href" not in out.html("cards-root")


def test_the_cards_are_asked_for_only_when_they_are_opened(tmp_path):
    out = opened(tmp_path, db_of(due(1)), hash="")
    assert "cards" not in out["reads"]
    out = opened(
        tmp_path, db_of(due(1)), [{"go": "#cards"}, {"go": "#deck"}, {"go": "#cards"}], hash=""
    )
    assert out["reads"].count("cards") == 1 and out.shown("c-show-answer")


def test_a_slow_opening_can_be_tried_again(tmp_path):
    acts = [{"wait": 11000}, {"lists": "answer"}, {"wait": 100}]
    out = opened(tmp_path, db_of(due(1)), acts, listHangs=True)
    assert out.shown("c-show-answer")  # what comes late is still shown
    acts = [{"wait": 11000}, {"hang": None}, {"press": "Try again"}, {"wait": 500}, *RATE]
    out = opened(tmp_path, db_of(due(1)), acts, early=[{"hang": "get"}])
    assert len(end(out, due(1))["log"]) == 2


# ---- deck options --------------------------------------------------------------------------------


def test_one_topic_alone_or_practised(tmp_path):
    a, b = due(1, tags=["HEME-01"]), due(2, tags=["CARD-02"])
    later = due(3, tags=["HEME-01"], due="2027-02-01")
    page = dict(PAGE, topics=[{"id": "HEME-01", "label": "Red cells"}])
    pick = [{"go": "#deck"}, {"set": "c-tag-filter", "value": "HEME-01"}]
    out = opened(tmp_path, db_of(a, b, later), pick, page=page)
    assert "Red cells (2)" in out.html("c-tag-filter") and "CARD-02 (1)" in out.html("c-tag-filter")
    assert out.seen("c-counts") == "3 cards, 2 due and 0 new today."
    out = opened(tmp_path, db_of(a, b, later), [*pick, "c-filter", "c-show-answer"], page=page)
    assert (
        out["hash"] == "#cards"
        and "Only Red cells." in out.seen("c-only")
        and out.seen("c-left") == "1 left"
    )
    assert out.seen("c-tags") == "Topic: Red cells."
    out = opened(tmp_path, db_of(a, b, later), [*pick, "c-filter", *RATE], page=page)
    assert out.seen("c-empty-h") == "That’s all on Red cells today." and not out.shown("c-chain")
    out = opened(tmp_path, db_of(a, b, later), [*pick, "c-filter", *RATE, "c-only-all"], page=page)
    assert out.seen("c-left") == "1 left"
    out = opened(
        tmp_path,
        db_of(a, b, later),
        [*pick, "c-cram", *RATE, *RATE, {"press": "Back to your cards"}],
        page=page,
    )
    assert out["hash"] == "#cards" and end(out, a) == a and out.seen("c-left") == "2 left"


def test_the_lists_open_under_their_rows(tmp_path):
    out = opened(
        tmp_path,
        db_of(due(1), due(2, retired=True, retired_on=TODAY)),
        [{"go": "#deck"}, "c-retired-open"],
    )
    row = out["ids"]["c-retired-open"]
    assert row["attrs"]["aria-expanded"] == "true" and "Bring back" in out.seen("c-retired")
    assert (
        not out.shown("c-deleted-box")
        and not out.shown("c-old-box")
        and not out.shown("c-figs-row")
    )


def test_deck_options_can_be_opened_first(tmp_path):
    out = opened(tmp_path, db_of(due(1)), hash="#deck")
    assert (
        out["h1"] == ["Deck options"] and out.seen("c-counts") == "1 card, 1 due and 0 new today."
    )
    out = opened(tmp_path, db_of(due(1)), [{"press": "Back to cards"}, *RATE], hash="#deck")
    assert len(end(out, due(1))["log"]) == 2


def test_a_rating_left_behind_is_saved_also_when_the_cards_script_comes_late(tmp_path):
    """js/cards.js comes after home is drawn: it hears then that the page's file has been read."""
    left = opened(tmp_path, db_of(due(1)), [{"db": "down"}, *RATE, {"stop": True}])
    assert len(kept(left)) == 1
    out = opened(tmp_path, left["db"], hash="", rest=3000, storage=left["storage"])
    assert len(end(out, due(1))["log"]) == 2 and not kept(out)


# ---- what is not confirmed proves nothing (the review of 2026-12-23) ---------------------------------


NAME = {"deck-ids/one": {"id": "one"}}  # the database has its name


def left_waiting(tmp_path, db, n=2):
    """What the browser holds after ratings given without a connection, the page then closed."""
    out = opened(tmp_path, db, [{"db": "down"}, *RATE * n, {"stop": True}])
    assert len(kept(out)) == n
    return out["storage"]


@pytest.mark.parametrize("hash_", ["", "#cards"])
@pytest.mark.parametrize("copy", ["empty", "old", "pending"])
def test_waiting_ratings_are_not_judged_by_a_copy(tmp_path, hash_, copy):
    db = dict(db_of(due(1), due(2), due(3)), **NAME)
    storage = left_waiting(tmp_path, db)
    old = {k: dict(v, log=[]) for k, v in db.items() if k.startswith("cards/")}
    more = (
        {"pending": True}
        if copy == "pending"
        else {"early": [{"cached": {"empty": {}, "old": old}[copy]}]}
    )
    wait = [{"wait": 30000}, {"stop": True}]
    out = opened(tmp_path, db, wait, storage=storage, hash=hash_, **more)
    assert (
        len(kept(out)) == 2
        and "was not used" not in out["seen"]
        and "were not used" not in out["seen"]
    )
    assert not [w for w in out["writes"] if w.startswith("cards/")]
    if copy != "pending":  # the database answers again
        then = [{"wait": 9000}, {"cached": None}, {"wait": 130000}]
        out = opened(
            tmp_path,
            db,
            then,
            storage=storage,
            hash=hash_,
            **more,
        )
        assert [len(end(out, due(n))["log"]) for n in (1, 2)] == [2, 2] and kept(out) == []


def test_a_card_that_is_not_there_keeps_its_rating_waiting(tmp_path):
    db = dict(db_of(due(1), due(2), due(3)), **NAME)
    storage = left_waiting(tmp_path, db, 1)
    gone = {k: v for k, v in db.items() if k != key(due(1))}
    out = opened(tmp_path, gone, [{"wait": 9000}, {"stop": True}], storage=storage)
    assert len(kept(out)) == 1 and out.seen("c-unsaved").startswith(NOT_SAVED)


@pytest.mark.parametrize("why", ["copy", "summary", "memory"])
def test_half_a_deck_is_no_deck_to_work_from(tmp_path, why):
    """An empty list, or one far too short: nothing is added, written or thrown away, and it can be tried again."""
    files = str(round_files(tmp_path, {"S0001": [round_card(n) for n in range(1, 7)]}))
    db = {key(new(n)): dict(due(1), id=new(n)["id"]) for n in range(1, 7)}
    few = {k: db[k] for k in list(db)[:2]}
    more = {"files": files, "today": TODAY}
    if why == "copy":
        more["early"] = [{"cached": {}}]
        stored = db
    elif why == "summary":
        stored = dict(few, **NAME, **{"deck/summary": {"format": 1, "total": 6, "merged": []}})
    else:
        stored = dict(few, **NAME)
        more["storage"] = {"cme-deck": json.dumps({"n": 6})}
    out = opened(tmp_path, stored, [{"wait": 5000}, {"stop": True}], **more)
    assert out["h1"] == ["Your cards could not all be read."] and out["writes"] == []
    back = [{"put": k, "data": v} for k, v in db.items()] + [
        {"cached": None},
        {"press": "Try again", "wait": 5000},
    ]
    out = opened(tmp_path, stored, [{"wait": 5000}, *back], **more)
    assert all(out["db"][k]["log"] == db[k]["log"] for k in db) and out.shown("c-show-answer")


def test_from_a_copy_the_cards_are_shown_and_nothing_is_added_until_the_database_answers(tmp_path):
    files = str(round_files(tmp_path, {"S0002": [round_card(5, session="S0002")]}))
    db = dict(
        db_of(due(1), due(2)), **{"deck/summary": {"format": 1, "total": 2, "merged": ["S0001"]}}
    )
    out = opened(
        tmp_path, db, [{"wait": 5000}, {"stop": True}], files=files, early=[{"cached": db}]
    )
    assert (
        out.seen("c-left") == "2 left"
        and out["writes"] == []
        and "this device had last" in out.seen("c-status")
    )
    out = opened(
        tmp_path,
        db,
        [{"wait": 5000}, {"cached": None}, {"wait": 30000}],
        files=files,
        early=[{"cached": db}],
    )
    assert key(new(5)) in out["db"] and out["db"]["deck/summary"]["merged"] == ["S0001", "S0002"]


def test_a_card_another_device_adds_at_the_same_time_keeps_its_review(tmp_path):
    files = str(round_files(tmp_path, {"S0001": [round_card(n) for n in range(1, 10)]}))
    theirs = dict(due(9), log=[[TODAY, 3, 0, 3, "theirs"]])
    out = opened(tmp_path, {}, files=files, meanwhile={key(new(1)): {key(theirs): theirs}})
    assert end(out, theirs) == theirs and len([k for k in out["db"] if k.startswith("cards/")]) == 9


def test_a_later_file_of_a_round_is_added(tmp_path):
    files = str(round_files(tmp_path, {"S0001": [round_card(1)], "S0001-rq": [round_card(2)]}))
    db = dict(db_of(due(1)), **{"deck/summary": {"format": 1, "total": 1, "merged": ["S0001"]}})
    assert key(new(2)) in opened(tmp_path, db, files=files)["db"]


# ---- thrown away on proof alone, and said ------------------------------------------------------------


@pytest.mark.parametrize(
    "theirs, said",
    [
        (
            {"log": [["2026-12-10", 3, 0, 6], [TODAY, 1, 12, 0, "x"]]},
            "the card had been reviewed on another device meanwhile.",
        ),
        ({"cloze": "Give {{c1::7 mg}}.", "log": []}, "the card had been rewritten meanwhile."),
        ({"context": "other"}, None),
        ({"suspended": "source_changed"}, None),
        ({"unsigned": False, "signed": TODAY, "cloze": "Give {{c1::1 mg}}."}, None),
    ],
)
def test_a_waiting_rating_goes_only_when_the_card_has_another_review_or_text(
    tmp_path, theirs, said
):
    mark = "[UNSIGNED: no physician has signed this figure] Give {{c1::1 mg}}."
    mine = due(1, unsigned=True, cloze=mark)
    db = dict(db_of(mine, due(2), due(3)), **NAME)
    storage = left_waiting(tmp_path, db, 1)
    now = dict(mine, **theirs)
    out = opened(tmp_path, dict(db, **{key(mine): now}), [{"wait": 3000}], storage=storage)
    if said:
        assert (
            out.seen("notice").startswith("One rating was not used: " + said)
            and end(out, mine) == now
        )
    else:
        assert len(end(out, mine)["log"]) == 2 and {k: end(out, mine)[k] for k in theirs} == theirs
        assert out.seen("notice") == ""


# ---- taken back stays taken back -----------------------------------------------------------------------


def test_a_gravestone_keeps_a_rating_away_and_holds_no_text(tmp_path):
    db = db_of(due(1), due(2))
    rated = opened(tmp_path, db, RATE)
    late = {
        "put": key(due(1)),
        "data": end(rated, due(1)),
    }  # the same mark: the clock and the marks are fixed
    undone = [*RATE, "c-rate-undo", {"wait": 3000}]
    out = opened(tmp_path, db, [*undone, late, {"reload": True}, {"wait": 3000}])
    assert end(out, due(1)) == due(1)
    stone = [v for k, v in out["storage"].items() if k.startswith("cme-rating-u-")]
    assert len(stone) == 1 and "cloze" not in stone[0] and "mg" not in stone[0]
    # one that lands just after the page was opened again is found without another opening
    out = opened(tmp_path, db, [*undone, {"reload": True}, {"wait": 2000}, late, {"wait": 40000}])
    assert end(out, due(1)) == due(1)
    # the right rating goes on the card as it was before, also when the wrong one has landed again
    out = opened(tmp_path, db, [*undone, late, "c-rate-4"])
    assert [r[1] for r in end(out, due(1))["log"][1:]] == [4]
    # and it goes after its time, also when the cards are not opened
    for days, left in ((29, 1), (31, 0)):
        out = opened(
            tmp_path,
            db,
            [*undone, {"go": "#"}, {"clock": days * 86400000}, {"reload": True}, {"stop": True}],
        )
        assert len([k for k in out["storage"] if k.startswith("cme-rating-u-")]) == left


# ---- taps and keys ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("apart, opens, rates", [(0, False, 1), (200, False, 1), (400, True, 1)])
def test_a_second_tap_at_the_same_place_is_not_for_what_took_its_place(
    tmp_path, apart, opens, rates
):
    db = db_of(due(1), due(2), due(3))
    tap = [
        {"click": "c-rate-3", "finger": True, "wait": apart},
        {"click": "c-show-answer", "finger": True},
    ]
    out = opened(tmp_path, db, ["c-show-answer", {"wait": 1000}, *tap], strict=False)
    assert out.shown("c-back") == opens and len(end(out, due(1))["log"]) == 1 + rates
    # a finger that has moved on to another place means it, however quick it is
    moved = [dict(tap[0], x=30), dict(tap[1], x=200)]
    assert opened(tmp_path, db, ["c-show-answer", {"wait": 1000}, *moved]).shown("c-back")
    # nor does the tap that opened the answer rate it
    tap = [
        {"click": "c-show-answer", "finger": True, "wait": apart},
        {"click": "c-rate-3", "finger": True},
    ]
    out = opened(tmp_path, db, [{"wait": 1000}, *tap])
    assert len(end(out, due(1))["log"]) == (2 if apart > 350 else 1)


# ---- one browser, two pages ------------------------------------------------------------------------------------


def test_what_waits_belongs_to_one_database(tmp_path):
    db = dict(db_of(due(1), due(2), due(3)), **NAME)
    for n, storage in enumerate(
        (left_waiting(tmp_path, db, 1), opened(tmp_path, db, RATE)["storage"])
    ):
        assert all(
            json.loads(v)["deck"] == "one" for k, v in storage.items() if k.startswith("cme-rating")
        )
        other = dict(db_of(due(1), due(2), due(3)), **{"deck-ids/two": {"id": "two"}})
        for db_ in (other, db_of(due(1), due(2), due(3))):  # another name, or none yet
            out = opened(tmp_path, db_, [{"wait": 9000}], storage=storage)
            assert end(out, due(1)) == due(1) and len(kept(out)) == 1 - n  # left where it is
        assert len(end(opened(tmp_path, db, [{"wait": 9000}], storage=storage), due(1))["log"]) == 2


def test_two_names_given_at_once_are_both_right(tmp_path):
    db = dict(db_of(due(1), due(2)), **{"deck-ids/a": {"id": "a"}, "deck-ids/b": {"id": "b"}})
    storage = left_waiting(tmp_path, db, 1)
    for name in ("a", "b"):
        tagged = {
            k: json.dumps(dict(json.loads(v), deck=name)) if "rating" in k else v
            for k, v in storage.items()
        }
        assert len(end(opened(tmp_path, db, storage=tagged), due(1))["log"]) == 2


# ---- what does not pass by itself ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "code, storage, said",
    [
        ("quota_exceeded", {}, "The storage of this page is full. Remove some pictures"),
        (
            "revoked",
            {},
            "no longer connected to your cards. Close it and open it again: it is kept in this browser",
        ),
        ("revoked", False, "no longer connected to your cards. Try again before you close it."),
    ],
)
def test_full_or_cut_off_is_said_in_words(tmp_path, code, storage, said):
    more = {"fail": {"cards/*": 99}, "failCode": code, "storage": storage}
    out = opened(tmp_path, db_of(due(1), due(2)), [*RATE, {"stop": True}], **more)
    assert out.seen("c-unsaved").startswith("One rating is not saved yet. ") and said in out.seen(
        "c-unsaved"
    )
    assert "by itself" not in out.seen("c-unsaved")


def test_a_pace_given_up_does_not_land_over_the_next(tmp_path):
    save = lambda n: [{"set": "c-set-new", "value": n}, "c-settings-save"]  # noqa: E731
    acts = [{"go": "#deck"}, {"hang": "late:30000"}, *save("5"), {"wait": 11000}, {"hang": None}]
    out = opened(tmp_path, db_of(due(1)), [*acts, *save("20"), {"wait": 40000}])
    assert out["db"]["deck/settings"]["new_per_day"] == 20


# ---- signatures ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        "he did, twice",
        {"on": "soon"},
        {"on": 5},
        "2026-13-40",
        ["2026-12-01"],
        True,
        7,
        {"on": "2026-12-01 by <b>him</b>"},
    ],
)
def test_a_signature_that_is_no_date_is_none(tmp_path, bad):
    out = opened(tmp_path, db_of(due(1, signed=bad)), ["c-show-answer"])
    assert out.seen("c-source") == "Guideline (2024). No signature is recorded for this fact."


def signatures(out):
    return [v for k, v in out["db"].items() if k.startswith("signatures/")]


@pytest.mark.parametrize(
    "state", [{"setting_up": True}, {"since": "another"}, {"since": "since-1", "setting_up": True}]
)
def test_signing_taken_back_while_the_page_is_open_signs_nothing(tmp_path, state):
    card = due(1, rests_on=[CLAIM], signed=False)
    taken = {"put": "deck/signing", "data": state}
    out = owner(tmp_path, card, [SIGN[0], SIGN[1], taken, SIGN[2]])
    assert (
        signatures(out) == []
        and "nothing was signed" in out.seen("c-status")
        and not out.shown("c-claims")
    )
    # nor is an earlier one counted, or undone, once it is known
    away = [{"visibility": "hidden"}, {"clock": 400000}, {"visibility": "visible"}, {"wait": 5000}]
    out = owner(tmp_path, card, [*SIGN, taken, *away, "c-show-answer"], strict=False)
    assert "Signed by" not in out.seen("c-source") and not out.shown("c-claims")
    out = owner(tmp_path, card, [*SIGN, taken, {"press": "Undo", "in": "c-claims"}])
    assert len(signatures(out)) == 1 and "nothing was changed" in out.seen("c-status")


def test_a_signature_said_not_to_be_saved_is_not_carried_out_later(tmp_path):
    card = due(1, rests_on=[CLAIM], signed=False)
    lost = [*SIGN[:2], {"hang": "answer"}, SIGN[2], {"late": True}, {"hang": None}]
    out = owner(tmp_path, card, lost)
    assert out.seen("c-sign-err").startswith("Not saved.") and len(signatures(out)) == 1
    out = owner(tmp_path, card, [*lost, {"wait": 700}, "c-sign-go"])  # tapped again: the same entry
    assert (
        len(signatures(out)) == 1
        and signatures(out)[0]["done"]
        and "Signed." in out.seen("c-status")
    )
    out = owner(tmp_path, card, [*lost, {"reload": True}, {"wait": 5000}])
    assert signatures(out) == []
    # one that lands after it was given up is taken out while the page is open
    late = [
        *SIGN[:2],
        {"hang": "late:20000"},
        SIGN[2],
        {"wait": 11000},
        {"hang": None},
        {"wait": 20000},
    ]
    assert signatures(owner(tmp_path, card, late)) == []


def test_a_signature_undone_does_not_come_back(tmp_path):
    card = due(1, rests_on=[CLAIM], signed=False)
    signed = signatures(owner(tmp_path, card, SIGN))[0]
    undo = [*SIGN, {"press": "Undo", "in": "c-claims"}]
    probe = owner(tmp_path, card, undo)
    assert signatures(probe) == []
    (name,) = [k for k in probe["storage"] if k.startswith("cme-no-signature-")]
    back = dict(signed, id=name[len("cme-no-signature-") :])
    docs = {"signatures/" + back["id"]: back}
    out = owner(tmp_path, card, docs=docs, storage=probe["storage"])
    assert signatures(out) == []


# ---- the look of a card, and the numbers (the last round of 2026-12-23) ----------------------------------


def test_the_number_is_the_same_on_home_and_in_the_deck(tmp_path):
    """A group shows one card a day (#664): on home, too, and on the mornings to come."""
    group = [due(n, fact="widget/oil/dose-%d" % n) for n in range(1, 5)]
    later = [new(5), due(6, due="2026-12-24"), due(7, due="2026-12-24", fact="widget/oil/dose-7")]
    page = dict(PAGE, sessions=[{"id": "S0001", "date": TODAY, "title": "T"}])
    out = opened(tmp_path, db_of(*group, *later), [{"wait": 3000}])
    sm = out["db"]["deck/summary"]
    assert out.seen("c-left") == "2 left" and sm["due_cum"][0] == 4
    assert sm["queue_ahead"]["from"] == TODAY and sm["queue_ahead"]["n"][:3] == [2, 2, 3]
    assert len(sm["queue_ahead"]["n"]) == 14 and sm["queue"] == {"day": TODAY, "n": 2}
    for day, said in (
        (TODAY, "Two cards"),
        ("2026-12-23", "Two cards"),
        ("2026-12-24", "Three cards"),
    ):
        home = opened(tmp_path, out["db"], hash="", today=day, page=page)
        assert home.seen("home-line").startswith(said + " are due today.")
        left = opened(tmp_path, out["db"], today=day).seen("c-left")
        assert left == {"Two cards": "2 left", "Three cards": "3 left"}[said]
    # what the end of the day says of tomorrow is what home says then
    done = opened(tmp_path, out["db"], [*RATE, *RATE, {"wait": 3000}])
    n = done["db"]["deck/summary"]["queue_ahead"]["n"][1]
    assert n == 1 and "One card is due tomorrow." in done.seen("c-empty-p")


def test_a_signature_from_the_file_reaches_a_card_that_never_carried_the_mark(tmp_path):
    mark = "[UNSIGNED: no physician has signed this figure] Give {{c1::3 mg}}."
    cards = [
        due(1, signed=False),
        due(2),
        due(3, unsigned=True, cloze=mark),
        due(4),
        due(5, signed={"on": "2026-12-20"}),
    ]
    listed = [{"id": c["id"], "session": "S0001", "signed": "2026-12-18"} for c in cards]
    listed[3]["session"] = "S0002"  # of another round
    listed.append({"id": "cme-none", "session": "S0001", "signed": "2026-12-18"})
    extra = {"cards/signed.json": {"schema": 1, "cards": listed}}
    out = opened(tmp_path, db_of(*cards), ["c-show-answer"], extra=extra)
    got = [end(out, c).get("signed") for c in cards]
    assert got == [
        {"on": "2026-12-18"},
        {"on": "2026-12-18"},
        {"on": "2026-12-18"},
        None,
        {"on": "2026-12-20"},
    ]
    assert (
        end(out, cards[2])["cloze"] == "Give {{c1::3 mg}}."
        and end(out, cards[0])["log"] == cards[0]["log"]
    )
    assert out.seen("c-source").endswith("Signed by a physician, 18 December 2026.")
    said = out.seen("c-status")
    assert (
        "2 cards now have a physician’s signature." in said
        and "1 card is no longer marked unsigned" in said
    )
    again = opened(tmp_path, out["db"], extra=extra)
    assert (
        not [w for w in again["writes"] if w.startswith("cards/")] and again.seen("c-status") == ""
    )
    listed[0]["signed"] = "soon"
    out = opened(tmp_path, db_of(cards[0]), extra=extra)
    assert end(out, cards[0])["signed"] is False


def test_a_topic_without_a_result_has_its_name_from_the_blueprint(tmp_path):
    card = due(1, tags=["GI-01", "sepsis"])
    names = {"areas": [{"id": "GI", "topics": [{"id": "GI-01", "label": "Bleeding"}]}]}
    out = opened(tmp_path, db_of(card), ["c-show-answer"], blueprint=names)
    assert out.seen("c-tags") == "Topic: Bleeding and sepsis." and "Bleeding (1)" in out.html(
        "c-tag-filter"
    )
    out = opened(tmp_path, db_of(card), ["c-show-answer"])
    assert out.seen("c-tags") == "Topic: sepsis."
    out = opened(tmp_path, db_of(due(1, tags=["GI-01"])), ["c-show-answer"])
    assert not out.shown("c-tags")


def test_a_database_that_never_answers_is_not_told_as_the_wrong_place(tmp_path):
    out = opened(tmp_path, {}, [{"wait": 11000}, {"stop": True}], dbLate="never")
    assert out["h1"] == ["Your cards are taking a long time."] and "Try again" in out["seen"]
    out = opened(tmp_path, None)
    assert (
        out["h1"] == ["Your cards could not be reached."] and "Claude app, signed in" in out["seen"]
    )


def test_with_flashcards_off_the_cards_say_so(tmp_path):
    page = {"sessions": [], "deck": None, "settings": {"extras": {"flashcards": False}}}
    out = opened(tmp_path, {}, page=page)
    assert out["h1"] == ["Flashcards are off."] and 'href="#preferences"' in out.html("cards-root")
