# SPDX-License-Identifier: MIT
"""The chain of days reviewed (templates/folio/js/chain.js): pure functions, and what the page draws of
them at the end of the day (js/cards.js)."""

import datetime as dt
import json

import pytest

import folio
from test_folio_cards import TODAY, db_of, due, end, new, opened

T = dt.date.fromisoformat(TODAY)


def ago(n):
    return (T - dt.timedelta(days=n)).isoformat()


def days(text):
    """ "rrmr" → the days up to today, the last character today: r reviewed, c nothing waiting, m missed."""
    return {ago(len(text) - 1 - i): k for i, k in enumerate(text) if k != "m"}


FIRST = {"2026-12-10": "r"}  # the review that `due(n)` has had


def doc(text, broke=None):
    return {"schema": 1, "days": days(text), "broke": broke}


def view(tmp_path, text):
    return folio.core(tmp_path, "Chain.view(%s, %s)" % (json.dumps(doc(text)), json.dumps(TODAY)))


@pytest.mark.parametrize(
    "text, count, missed, kinds",
    [
        ("r", 1, 0, "r"),
        ("rrr", 3, 0, "rrr"),
        ("rrmr", 3, 1, "rrmr"),
        ("rrmmr", 3, 2, "rrmmr"),
        ("rrmmmr", 1, 3, "r"),
        ("rrmmmmmmr", 1, 3, "r"),
        ("rmmrmmr", 3, 2, "rmmrmmr"),  # two twice is no break
        ("rrcr", 3, 0, "rrcr"),  # a day with nothing waiting is kept, and not counted
        ("rmcmr", 2, 1, "rmcmr"),  # and it stands between two missed days
        ("rmmmcr", 1, 3, "r"),  # a new chain begins with a review
        ("rc", 1, 0, "rc"),
        ("mmr", 1, 0, "r"),
        ("m", 0, 0, ""),
    ],
)
def test_what_is_drawn(tmp_path, text, count, missed, kinds):
    v = view(tmp_path, text)
    assert (v["count"], v["missedBefore"]) == (count, missed)
    assert "".join(s["kind"] for s in v["segments"]) == kinds


def test_only_the_newest_thirty_days_are_drawn_and_all_are_counted(tmp_path):
    v = view(tmp_path, "r" * 41)
    assert (len(v["segments"]), v["count"], v["segments"][0]["day"]) == (30, 41, ago(29))


def test_a_break_says_how_long_the_last_one_held_and_what_falls(tmp_path):
    v = view(tmp_path, "r" * 43 + "mmmmm" + "r")
    assert (v["broke"], v["held"], len(v["fallen"])) == (TODAY, 43, 30)
    assert "".join(s["kind"] for s in v["fallen"]).endswith("rrmmm")
    v = view(tmp_path, "rrrrmmmrr")
    assert (v["broke"], v["held"], v["fallen"], v["missedBefore"]) == (ago(1), 4, [], 0)


def test_a_mark_changes_one_day_and_never_a_review_back(tmp_path):
    ask = "Chain.mark(%s, %s, %s)"
    one = json.dumps(doc("rrmmmm"))
    got = folio.core(tmp_path, ask % (one, json.dumps(TODAY), '"r"'))
    assert got["days"] == dict(days("rrmmmm"), **{TODAY: "r"})
    assert got["broke"] == {"on": TODAY, "held": 2}
    assert folio.core(tmp_path, ask % (json.dumps(doc("r")), json.dumps(TODAY), '"c"')) == doc("r")
    # what is stored may be anything
    for bad in (None, {}, {"days": "x"}, {"days": {"x": "r", TODAY: "z"}, "broke": 1}):
        got = folio.core(tmp_path, ask % (json.dumps(bad), json.dumps(TODAY), '"c"'))
        assert got == doc("c")


def test_the_days_not_opened_are_kept_when_nothing_was_waiting(tmp_path):
    cards = [
        # reviewed on the 10th, back on the 15th and reviewed on the 17th; back on the 20th
        dict(
            added=ago(30),
            released=ago(30),
            due="2026-12-20",
            log=[["2026-12-10", 3, 0, 5], ["2026-12-17", 3, 7, 3]],
        ),
    ]
    got = folio.core(
        tmp_path,
        "Chain.fill(Chain.seed(%s), '2026-12-10', '2026-12-21', Chain.waited(%s, true))"
        % (json.dumps(cards), json.dumps(cards)),
    )
    assert "".join(got["days"].get("2026-12-%d" % d, "m") for d in range(10, 22)) == "rccccmmrccmm"
    # a new card waits from the day it came, but not when no new cards are taken
    fresh = json.dumps([dict(added="2026-12-20", released="2026-12-12", log=[], due=None)])
    ask = "['2026-12-11', '2026-12-12', '2026-12-21'].map(Chain.waited(%s, %s))"
    assert folio.core(tmp_path, ask % (fresh, "true")) == [False, True, True]
    assert folio.core(tmp_path, ask % (fresh, "false")) == [False, False, False]
    # one from past rounds came when it was added; one rewritten, with its new text
    past = json.dumps([dict(added="2026-12-20", released="2026-12-12", backfill=True, log=[])])
    assert folio.core(tmp_path, ask % (past, "true")) == [False, False, True]
    again = json.dumps(
        [dict(added="2026-10-01", released="2026-12-12", updated="2026-12-13", log=[])]
    )
    assert folio.core(tmp_path, ask % (again, "true")) == [False, True, True]


# ---- on the page -----------------------------------------------------------------------------------------


def finish(tmp_path, text, actions=(), **more):
    """The last card of today is rated, with these days before it."""
    db = db_of(due(1), **{"deck/days": doc(text)})
    return opened(tmp_path, db, ["c-show-answer", "c-rate-3", *actions], **more)


def drawn(out):
    return out["ids"]["c-chain"]["html"]


SAYS = {
    "rrrrrm": ("The last six days, none missed", "6 days"),
    "rrrmrrm": ("The last seven days, one missed", "6 days"),
    "rrrrrmm": ("The last seven days, yesterday missed", "6 days"),
    "rrrrrmmm": ("The last eight days, the two days before today missed", "6 days"),
    "rrrrrmmmm": (
        "The chain broke after three or more missed days. A new one begins",
        "1 day",
    ),
}


@pytest.mark.parametrize("text", SAYS)
def test_the_end_of_the_day_draws_the_chain(tmp_path, text):
    out = finish(tmp_path, text)
    assert out.seen("c-empty-h") == "That’s all for today." and out.shown("c-chain")
    said, count = SAYS[text]
    assert 'aria-label="%s"' % said in drawn(out) and count in out.seen("c-chain")
    broke = text.endswith("mmmm")
    assert drawn(out).count('class="draw') == 1 and ('class="draw late"' in drawn(out)) == broke
    assert drawn(out).count('class="fall"') == (8 if broke else 0)
    assert ("The last chain held for 5 days." in out.seen("c-chain")) == broke
    assert out["db"]["deck/days"]["days"][TODAY] == "r"


def heights(out):
    """The two ends of each line drawn, but for what falls."""
    import re

    lines = re.findall(r'<path(?: class="(\w+)[^"]*")? [^>]*d="M\S+ (\S+?)L\S+ (\S+?)"', drawn(out))
    return [(float(a), float(b)) for cls, a, b in lines if cls != "fall"]


def test_the_line_dips_and_climbs_back(tmp_path):
    level = heights(finish(tmp_path, "rrrrrm"))
    assert set(level) == {(12.0, 12.0)}
    one, two = (heights(finish(tmp_path, "r" * 13 + m + "m")) for m in ("m", "mm"))
    assert one[0] == two[0] == (12.0, 12.0)
    assert max(b for _, b in one) == 20.0 and max(b for _, b in two) == 33.0  # 8 and 21 low
    for y in (one, two):  # today's climbs back, nearly from the lowest to the level
        assert y[-1][0] > y[-1][1] and y[-1][1] < 16.0


def test_it_is_drawn_once_a_day(tmp_path):
    again = ["c-rate-undo", "c-rate-4"]
    out = finish(tmp_path, "rrrm", again)
    assert out.shown("c-chain") and 'class="draw' not in drawn(out)
    out = finish(tmp_path, "rrrm", [{"reload": True}])
    assert "4 days" in out.seen("c-chain") and 'class="draw' not in drawn(out)
    # the next day's is drawn again
    late = [
        {"wait": 24 * 3600 * 1000},
        {"put": "cards/x", "data": dict(due(2), id="x")},
        {"visibility": "hidden"},
    ]
    late += [{"wait": 6 * 60000}, {"visibility": "visible"}, "c-show-answer", "c-rate-3"]
    out = finish(tmp_path, "rrrm", late)
    assert "5 days" in out.seen("c-chain") and 'class="draw"' in drawn(out)


def test_nothing_due_on_arrival_shows_it_without_drawing(tmp_path):
    db = db_of(due(1, due="2026-12-25"), **{"deck/days": doc("rrrm")})
    out = opened(tmp_path, db)
    assert out.seen("c-empty-h") == "That’s all for today." and "3 days" in out.seen("c-chain")
    assert 'class="draw' not in drawn(out)
    assert out["db"]["deck/days"]["days"] == dict(FIRST, **dict(days("rrrm"), **{TODAY: "c"}))


def test_nothing_of_the_chain_is_seen_before_the_cards_are_done(tmp_path):
    out = opened(
        tmp_path,
        db_of(due(1), due(2), **{"deck/days": doc("rrrmmmm")}),
        ["c-show-answer", "c-rate-3"],
    )
    assert not out.shown("c-chain") and "day" not in out.seen("c-face")


def test_the_first_chain_comes_from_the_reviews_the_cards_hold(tmp_path):
    log = [[ago(n), 3, 1, 1] for n in (4, 3, 2)]
    out = opened(
        tmp_path, db_of(due(1, log=log, last=ago(2), due=ago(1))), ["c-show-answer", "c-rate-3"]
    )
    assert out["db"]["deck/days"] == {"schema": 1, "days": days("rrrmr"), "broke": None}
    assert "4 days" in out.seen("c-chain")


def test_a_rating_taken_back_takes_its_day_with_it(tmp_path):
    out = opened(tmp_path, db_of(due(1), due(2)), ["c-show-answer", "c-rate-3", "c-rate-undo"])
    assert TODAY not in out["db"]["deck/days"]["days"]
    more = ["c-show-answer", "c-rate-3", "c-show-answer", "c-rate-3", "c-rate-undo"]
    out = opened(tmp_path, db_of(due(1), due(2)), more)
    assert out["db"]["deck/days"]["days"][TODAY] == "r"


def test_the_days_of_another_device_stay(tmp_path):
    acts = [{"put": "deck/days", "data": doc("rrcrm")}, "c-show-answer", "c-rate-3"]
    out = opened(tmp_path, db_of(due(1), **{"deck/days": doc("rm")}), acts)
    assert out["db"]["deck/days"]["days"] == dict(FIRST, **dict(days("rrcrm"), **{TODAY: "r"}))


def test_days_that_cannot_be_read_draw_nothing_and_write_nothing(tmp_path):
    acts = ["c-show-answer", "c-rate-3"]
    out = opened(
        tmp_path,
        db_of(due(1), **{"deck/days": doc("rrrm")}),
        acts,
        early=[{"unreadable": "deck/days"}],
    )
    assert out.seen("c-empty-h") == "That’s all for today." and not out.shown("c-chain")
    assert out["db"]["deck/days"] == doc("rrrm")


@pytest.mark.parametrize(
    "night, tz",
    [
        ("2026-10-25", "Europe/London"),
        ("2026-03-29", "Europe/London"),
        ("2026-11-01", "America/New_York"),
        ("2026-03-08", "America/New_York"),
    ],
)
def test_the_day_ends_at_four_also_when_the_clocks_change(tmp_path, night, tz):
    before = (dt.date.fromisoformat(night) - dt.timedelta(days=1)).isoformat()
    card = due(1, due=before, last="2026-01-01", log=[["2026-01-01", 3, 0, 6]])
    for time, day in (("00:30", before), ("03:59", before), ("04:00", night)):
        out = opened(
            tmp_path, db_of(card), ["c-show-answer", "c-rate-3"], today=night, time=time, tz=tz
        )
        assert end(out, card)["log"][-1][0] == day and out["db"]["deck/days"]["days"][day] == "r"


def test_an_empty_deck_has_no_chain(tmp_path):
    out = opened(tmp_path, {})
    assert "deck/days" not in out["db"] and not out.shown("c-chain")
    out = opened(tmp_path, db_of(new(1)), ["c-show-answer", "c-rate-3"])
    assert "1 day" in out.seen("c-chain")
