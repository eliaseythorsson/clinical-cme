# SPDX-License-Identifier: MIT
"""The chain of days reviewed (templates/folio/js/chain.js): pure functions, and what the page draws of
them at the end of the day (js/cards.js)."""

import datetime as dt
import json

import pytest

import folio
from test_folio_cards import PAGE, TODAY, db_of, due, end, new, opened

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


def test_a_break_says_how_long_the_last_one_held(tmp_path):
    v = view(tmp_path, "r" * 43 + "mmmmm" + "r")
    assert (v["broke"], v["held"]) == (TODAY, 43)
    v = view(tmp_path, "rrrrmmmrr")
    assert (v["broke"], v["held"], v["missedBefore"]) == (ago(1), 4, 0)


@pytest.mark.parametrize(
    "text, kinds, heights",
    [
        ("rrr", "rrr", [1, 2, 3]),
        ("rrmr", "rrmr", [1, 2, 2, 3]),  # a dip costs nothing
        ("rrcr", "rrcr", [1, 2, 2, 3]),
        ("rrrrrmmmr", "rrrrrxxxr", [1, 2, 3, 4, 5, 4, 3, 2, 3]),  # a break costs its days
        ("rmmmmr", "rxxxxr", [1, 0, 0, 0, 0, 1]),  # and never more than there is
        ("rrrmmmcr", "rrrxxxxr", [1, 2, 3, 2, 1, 0, 0, 1]),  # a new chain begins with a review
        ("rrrrmmmm", "rrrrxxx", [1, 2, 3, 4, 3, 2, 1]),  # today is not missed yet
        ("m", "", []),
    ],
)
def test_the_whole_way_climbs_and_breaks(tmp_path, text, kinds, heights):
    got = folio.core(tmp_path, "Chain.path(%s, %s)" % (json.dumps(doc(text)), json.dumps(TODAY)))
    assert "".join(s["kind"] for s in got) == kinds and [s["alt"] for s in got] == heights


def test_a_long_absence_is_drawn_as_two_weeks(tmp_path):
    text = "r" * 20 + "m" * 60 + "rr"
    got = folio.core(tmp_path, "Chain.path(%s, %s)" % (json.dumps(doc(text)), json.dumps(TODAY)))
    assert "".join(s["kind"] for s in got) == "r" * 20 + "x" * 14 + "rr" and got[-1]["alt"] == 8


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


def within(text):
    """A card whose one review was on the first of these days and which has waited since."""
    first = min(days(text))
    after = (dt.date.fromisoformat(first) + dt.timedelta(days=1)).isoformat()
    return due(1, last=first, due=after, log=[[first, 3, 0, 1]])


def finish(tmp_path, text, actions=(), **more):
    """The last card of today is rated, with these days before it."""
    db = db_of(within(text), **{"deck/days": doc(text)})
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
    # the old end snaps, and hangs in the wind
    assert drawn(out).count('class="snap"') == broke and ('class="sway"' in drawn(out)) == broke
    assert ("The last chain held for 5 days." in out.seen("c-chain")) == broke
    assert out["db"]["deck/days"]["days"][TODAY] == "r"


def ends(out):
    """The two ends of each line drawn: how high they stand over the first one's beginning."""
    import re

    lines = re.findall(
        r'<path(?: class="\w+[^"]*")? pathLength="1" d="M\S+ (\S+?)L\S+ (\S+?)"', drawn(out)
    )
    base = float(lines[0][0])
    return [(base - float(a), base - float(b)) for a, b in lines]


def test_the_line_climbs_dips_and_climbs_back(tmp_path):
    level = ends(finish(tmp_path, "rrrrrm"))
    assert all(a < b for a, b in level) and level[-1][1] > 10
    one, two = (ends(finish(tmp_path, "r" * 13 + m + "m")) for m in ("m", "mm"))
    assert min(b for _, b in two[5:]) < min(b for _, b in one[8:]) < one[10][0]  # two: deeper
    for y in (one, two):  # today's climbs back over all that was before
        assert y[-1][1] == max(b for _, b in y)


def test_one_looks_back_to_the_first_day(tmp_path):
    short = finish(tmp_path, "r" * 12 + "m")
    assert "chain-zoom" not in short["ids"]  # nothing further back
    acts = [{"type": "chain-zoom", "value": "100"}]
    near, far = (finish(tmp_path, "r" * 40 + "mmmm" + "r" * 15 + "m", a) for a in ((), acts))
    assert near.seen("chain-span") == "The last 21 days"
    assert far.seen("chain-span").startswith("Since you began, ")
    assert drawn(far).count("<path") > drawn(near).count("<path")
    assert 'class="hill"' in drawn(far) and 'class="hill"' not in drawn(near)
    assert "one break" in drawn(near) and 'class="draw' not in drawn(far)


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


# ---- small, in the header (js/chain-line.js) --------------------------------------------------------------


def played(*ns):
    """The page's file with a round on each of these days ago."""
    rounds = [{"id": "S%04d" % (99 - n), "date": ago(n), "title": "T", "score": 3} for n in ns]
    return dict(PAGE, sessions=rounds)


def home(tmp_path, text, rounds=(0,), actions=(), **more):
    db = db_of(due(1), **{"deck/days": doc(text), **more.pop("docs", {})})
    return opened(tmp_path, db, actions, page=played(*rounds), hash="", **more)


def strokes(html):
    import re

    return re.findall(r'stroke="var\(--(\w+)\)"', html)


def test_home_shows_the_chain_and_the_rounds_in_it(tmp_path):
    out = home(tmp_path, "rrmrr", rounds=(0, 2, 4, 4, 9))
    assert out.shown("thread") and "4 days" in out.html("thread").replace('<span class="wide">', "")
    # a round on a missed day is seen in the colour; the dip stays
    assert strokes(out.html("thread")) == ["acc", "link", "acc", "link", "acc"]
    said = out["ids"]["thread"]["attrs"]["aria-label"]
    assert (
        said == "4 days of cards in this chain. The last five days, one missed, a round on three."
    )


@pytest.mark.parametrize(
    "view", ["#cards", "#progress", "#blueprint", "#library", "#reviews", "#preferences"]
)
def test_every_view_has_it_at_the_top(tmp_path, view):
    assert home(tmp_path, "rrr", actions=[{"go": view}]).shown("thread")
    db = db_of(within("rrrr"), **{"deck/days": doc("rrrr")})
    out = opened(tmp_path, db, page=played(0), hash=view)
    assert out.shown("thread") and "4<span" in out.html("thread")
    assert not out.shown("chain-zoom")  # one looks back only at the end of the day


def test_a_broken_chain_hangs_open_at_home_until_a_new_one_begins(tmp_path):
    out = home(tmp_path, "rrrmmm", rounds=())  # today may still be done: two are missed
    assert 'class="sway"' not in out.html("thread") and "3<span" in out.html("thread")
    out = home(tmp_path, "rrrmmmm", rounds=())
    assert 'class="sway"' in out.html("thread") and "<span" not in out.html("thread")
    said = out["ids"]["thread"]["attrs"]["aria-label"]
    assert said.startswith("The chain has broken after 3 days.")
    out = home(tmp_path, "rrrmmmr", rounds=())
    assert 'class="sway"' in out.html("thread") and "1<span" in out.html("thread")


def test_no_chain_is_shown_at_home_where_there_is_none(tmp_path):
    assert not home(tmp_path, "").shown("thread")
    assert not opened(tmp_path, {}, page=played(0), hash="").shown("thread")
    # nor on the page of a learner whose cards live elsewhere
    page = dict(played(0), deck=dict(PAGE["deck"], home="own"))
    out = opened(tmp_path, {"deck/days": doc("rrr")}, page=page, hash="")
    assert not out.shown("thread")


def test_a_day_with_nothing_due_is_not_shown_as_missed_before_the_cards_are_opened(tmp_path):
    ahead = {"updated": ago(3), "queue_ahead": {"from": ago(3), "n": [0, 0, 5, 9]}}
    out = home(tmp_path, "rrmmm", rounds=(), docs={"deck/summary": ahead})
    assert strokes(out.html("thread")) == ["link", "link", "link", "rule"]
    assert out["db"]["deck/days"] == doc("rrmmm")  # home writes nothing


def test_home_has_the_day_just_finished(tmp_path):
    out = opened(
        tmp_path,
        db_of(within("rrm"), **{"deck/days": doc("rrm")}),
        ["c-show-answer", "c-rate-3", {"go": "#"}],
        page=played(0),
    )
    assert strokes(out.html("thread")) == ["link", "link", "acc"]


def test_the_end_of_the_day_marks_rounds_too(tmp_path):
    out = finish(tmp_path, "rrrm", page=played(1))
    assert strokes(drawn(out)) == ["link", "link", "acc", "link"]
    assert "none missed, a round on one" in drawn(out)
