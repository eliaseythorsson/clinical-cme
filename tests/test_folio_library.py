# SPDX-License-Identifier: MIT
"""Folio's library: the entries of past feedback, and their done marks in the page's own database, the
same on every device, never lost without a connection. What the engine puts there: test_library.py,
test_figures.py and test_under_the_hood.py."""

import datetime as dt
import json

import pytest

import folio
from test_figures import FIGURES
from test_library import APPLE, KEY, LIBRARY, LINK, LISTEN_KEY

DONE = "cme/library-done"
RECENT = "cme/library-recent"  # the marks of the last six weeks, dated (issue #815)
SYNCED = {"cme-library-done-synced": "1"}
DO, UNDO = "Mark as done", "Done, undo"
SESSIONS = [
    {"id": "S0002", "date": "2020-03-05", "title": "OTHER-PAST-SESSION"},
    {"id": "S0001", "date": "2020-03-04", "title": "PAST-SESSION-TITLE"},
]


def library(n=6):
    return [
        {
            "session": "S0001",
            "date": "2020-01-02",
            "kind": "reading",
            "topic": "AAA-01",
            "label": "Alpha",
            "title": "Entry %d" % i,
            "link": "https://example.org/%d" % i,
            "minutes": 5,
            "section": "1",
        }
        for i in range(n)
    ]


def lib(tmp_path, actions=(), entries=LIBRARY, done=None, **spec):
    page = {"sessions": SESSIONS, "library": entries}
    if entries is None:
        del page["library"]
    if done is not None:
        spec["db"] = {DONE: {"done": done, "updated": "2026-11-30T10:00:00.000Z"}}
    return folio.run(tmp_path, actions, page=page, hash="library", **spec)


def marks(out):
    return [out.seen(k) for k in sorted(out["ids"]) if k.startswith("lib-done-")]


def kept(out, name="cme-library-done"):
    return json.loads(out["storage"][name])


def keys_done(out):
    return sorted(k.split("|")[-1][-1] for k in out["db"][DONE]["done"])


def test_the_entries_stand_by_session_with_what_each_is(tmp_path):
    out = lib(tmp_path)
    seen, html = out["seen"], out.html("library-root")
    for shown in (
        "READ-TITLE <b>",
        "LISTEN-TITLE",
        "OLDER-TITLE",
        "SECTION-NINE",
        "SHOW-NAME",
        "Beta topic",
        "Alpha topic",
        "About 8 minutes",
        "About 42 minutes",
    ):
        assert shown in seen, shown
    web = ' target="_blank" rel="noopener noreferrer">'
    assert '<a href="https://example.org/read?a=1&amp;b=2"' + web in html
    # a podcast pick has its two links (issue #238): Apple Podcasts and any other app
    assert 'href="%s"%sApple Podcasts</a>' % (APPLE, web) in html
    assert 'href="%s"%sOther apps</a>' % (LINK, web) in html
    assert "javascript:" not in html  # only web links become links
    assert seen.index("OTHER-PAST-SESSION") < seen.rindex("PAST-SESSION-TITLE")
    assert 'href="#session-S0002"' in html
    assert "3 of 3 not done yet." in seen and marks(out) == [DO] * 3
    assert out["fetched"] == ["data/page.json"]


def test_figures_are_web_links_and_viewed(tmp_path):
    out = lib(tmp_path, ["lib-done-0"], FIGURES)
    html, seen = out.html("library-root"), out["seen"]
    assert "FIGURE-FINDING <i>" in seen and "SOURCE-NAME (sign-in)" in seen
    assert "Look at: LOOK-HERE" in seen and "Figure." in seen and "BAD-FIGURE" in seen
    assert (
        '<a href="https://radiopaedia.org/cases/x?a=1&amp;b=2" target="_blank" rel="noopener noreferrer">'
        in html
    )
    assert "javascript:" not in html and "<img" not in html
    assert marks(out) == ["Viewed, undo", "Mark as viewed"] and "1 of 2 not done yet" in seen


NOTE = {
    "session": "S0002",
    "date": "2020-03-05",
    "kind": "under_the_hood",
    "label": "Beta topic",
    "title": "NOTE <b>",
}


def test_a_note_is_safe_text_with_a_done_mark(tmp_path):
    text = "**HOOD-BOLD** <img src=x onerror=alert(1)> [x](javascript:alert(1))"
    out = lib(tmp_path, ["lib-done-0"], [dict(NOTE, text=text)])
    assert "Under the hood" in out["seen"] and "NOTE <b>" in out["seen"]
    html = out.html("library-root")
    assert "<strong>HOOD-BOLD</strong>" in html and "HOOD-BOLD" not in out["seen"]
    assert "<img" not in html and "javascript:" not in html
    assert kept(out) == {"S0002|under_the_hood|": 1} and "It is done." in out["seen"]
    assert marks(out) == ["Read, undo"] and "Read the note" in out["seen"]
    assert "About a minute to read" in out["seen"]


# ---- what a round explained (rule 17): as long as a page, so it comes when it is opened

EXPLAINED = dict(NOTE, title="HOOD <i>", text="", minutes=4)
HOOD = {
    "item": "case",
    "topic": "AAA-02",
    "title": "HOOD <i>",
    "text": "The case turns on it.\n\n### Inside\n\nA **wheel** turns <img src=x onerror=alert(1)>.",
    "sources": [
        {"title": "BOOK <b>", "by": "GUILD", "year": 2024, "link": "https://example.org/b?a=1&b=2", "expert": True},
        {"title": "GUIDE", "by": None, "year": 2025, "link": None},
        {"title": "BAD", "by": "X", "year": None, "link": "javascript:alert(1)"},
        "not a source",
    ],
}  # fmt: skip
OPEN = {"click": "#lib-note-0 summary", "wait": 500}


def explained(tmp_path, actions=(), entries=(EXPLAINED,), hood=HOOD, **spec):
    sessions = {"S0002": dict(SESSIONS[0], under_the_hood=hood)} if hood is not None else {}
    return lib(tmp_path, actions, list(entries), sessions=sessions, **spec)


def test_an_explanation_comes_from_its_session_when_it_is_opened_and_not_before(tmp_path):
    shut = explained(tmp_path)
    assert shut["fetched"] == ["data/page.json"]
    assert "About 4 minutes to read" in shut["seen"] and "Read the explanation" in shut["seen"]
    out = explained(tmp_path, [OPEN])
    assert out["fetched"] == ["data/page.json", "data/sessions/S0002.json"]
    html, seen = out.html("library-root"), out["seen"]
    assert (
        "HOOD <i>" in seen and "The case turns on it." in seen and "<strong>wheel</strong>" in html
    )
    assert "<h3" in html.split("Inside")[0][-40:]  # under the day's h2
    assert "<img" not in html and "javascript:" not in html
    web = ' target="_blank" rel="noopener noreferrer">'
    assert 'href="https://example.org/b?a=1&amp;b=2"%sBOOK &lt;b&gt;</a>' % web in html
    assert "BOOK <b>. GUILD. 2024. Expert opinion." in " ".join(seen.split())
    assert "GUIDE. 2025." in seen and "BAD. X." in seen and "Sources" in seen
    # shut and opened again it is not asked for a second time
    again = explained(tmp_path, [OPEN, OPEN, OPEN])
    assert again["fetched"] == out["fetched"] and "The case turns on it." in again["seen"]


def test_an_explanation_is_marked_as_read_above_or_below_its_text(tmp_path):
    for button in ("lib-done-0", "lib-read-0"):
        out = explained(tmp_path, [OPEN, button], done=[])
        assert out.seen("lib-done-0") == out.seen("lib-read-0") == "Read, undo"
        assert kept(out) == {"S0002|under_the_hood|": 1} and "It is done." in out["seen"]
        assert out["db"][DONE]["done"] == ["S0002|under_the_hood|"]
        assert "The case turns on it." in out["seen"]  # it stays open
        out = explained(tmp_path, [OPEN, button, button], done=[])
        assert out.seen("lib-done-0") == out.seen("lib-read-0") == "Mark as read"
        assert out["db"][DONE]["done"] == []


@pytest.mark.parametrize("hood", [None, {}, {"title": "T", "text": ""}, "a text", []])
def test_an_explanation_that_cannot_be_had_says_so(tmp_path, hood):
    out = explained(tmp_path, [OPEN], hood=hood)
    assert "This explanation could not be read." in out["seen"] and "Try again" in out["seen"]
    assert marks(out) == ["Mark as read"]


def test_an_explanation_without_a_connection_is_read_once_it_is_back(tmp_path):
    steps = [{"files": "down"}, dict(OPEN, wait=12000)]
    assert "could not be read" in explained(tmp_path, steps)["seen"]
    steps += [{"files": "up"}, {"press": "Try again", "in": "#lib-note-0", "wait": 500}]
    assert "The case turns on it." in explained(tmp_path, steps)["seen"]


def test_an_open_note_and_the_focus_stay_when_an_entry_is_marked(tmp_path):
    entries = library(2) + [dict(NOTE, text="How it works")]
    steps = [{"click": "#lib-note-2 summary"}, {"click": "lib-done-0", "wait": 100}]
    out = lib(tmp_path, steps, entries, done=[])
    assert "How it works" in out["seen"] and out["focus"] == "lib-done-0"
    assert out["fetched"] == ["data/page.json"]  # an older round's note has its text there
    assert "How it works" not in lib(tmp_path, steps[1:], entries, done=[])["seen"]


def test_a_store_without_the_field_says_when_it_fills(tmp_path):
    out = lib(tmp_path, entries=None)
    assert "after your next round" in out["seen"]
    assert "after your next round" not in lib(tmp_path, entries=[])["seen"]


# ---- finding an entry


def test_the_library_is_searched_and_what_is_done_can_be_left_out(tmp_path):
    def titles(actions, **more):
        seen = lib(tmp_path, actions, **more)["seen"]
        return [t for t in ("READ-TITLE", "LISTEN-TITLE", "OLDER-TITLE") if t in seen]

    for q, hits in (
        ("section-nine", ["READ-TITLE"]),
        ("podcast beta", ["LISTEN-TITLE"]),
        ("past-session-title 4 march", ["OLDER-TITLE"]),
        ("nowhere", []),
    ):
        assert titles([{"type": "lib-q", "value": q}]) == hits, q
    out = lib(tmp_path, [{"type": "lib-q", "value": "older"}])
    assert out.seen("lib-found") == "One entry" and "OTHER-PAST-SESSION" not in out["seen"]
    assert "Nothing here matches" in lib(tmp_path, [{"type": "lib-q", "value": "nowhere"}])["seen"]
    left = titles(["lib-done-0", "lib-left"], db={})
    assert left == ["LISTEN-TITLE", "OLDER-TITLE"]
    # an entry marked while they are left out stays under the thumb until the next choice
    out = lib(tmp_path, ["lib-left", "lib-done-0"])
    assert "READ-TITLE" in out["seen"] and out["focus"] == "lib-done-0"
    assert titles(["lib-left", "lib-done-0", "lib-all", "lib-left"]) == left
    # and the way back finds the search as it was
    out = lib(tmp_path, [{"type": "lib-q", "value": "older"}, {"go": "#reviews"}, {"back": True}])
    assert out["ids"]["lib-q"]["value"] == "older" and "READ-TITLE" not in out["seen"]


# ---- this browser alone


def test_without_a_database_the_marks_are_kept_in_the_browser(tmp_path):
    out = lib(tmp_path, ["lib-done-0"])
    assert marks(out) == [UNDO, DO, DO] and "2 of 3 not done yet." in out["seen"]
    assert kept(out) == {KEY: 1} and "kept in this browser" in out.seen("lib-status")
    again = lib(tmp_path, storage=out["storage"])
    assert marks(again) == [UNDO, DO, DO]
    undone = lib(tmp_path, ["lib-done-0", "lib-done-1", "lib-done-2"], storage=out["storage"])
    assert marks(undone) == [DO, UNDO, UNDO]
    assert set(kept(undone)) == {LISTEN_KEY, "S0001|reading|javascript:alert(1)"}
    every = lib(tmp_path, ["lib-done-0", "lib-done-1", "lib-done-2"])
    assert "All 3 are done." in every["seen"]


@pytest.mark.parametrize(
    "storage", [False, {"cme-library-done": "{not json"}, {"cme-library-done": "[1]"}]
)
def test_a_browser_that_refuses_or_holds_damage_still_shows_the_list(tmp_path, storage):
    out = lib(tmp_path, ["lib-done-1"], storage=storage)
    assert "LISTEN-TITLE" in out["seen"] and marks(out) == [DO, UNDO, DO]


# ---- every device


def test_a_mark_made_on_one_device_shows_on_another(tmp_path):
    phone = lib(tmp_path, ["lib-done-1"], db={}, storage=False)
    assert phone["writes"] == [DONE, RECENT] and phone["db"][DONE]["done"] == [LISTEN_KEY]
    computer = lib(tmp_path, db=phone["db"])
    assert marks(computer) == [DO, UNDO, DO] and computer["writes"] == []
    assert kept(computer) == {LISTEN_KEY: 1}  # a copy for use offline
    # and one made while this one is open, once the learner comes back to it
    theirs = {"put": DONE, "data": {"done": [KEY]}}
    out = lib(tmp_path, [theirs, {"visibility": "hidden"}, {"visibility": "visible"}], db={})
    assert marks(out) == [UNDO, DO, DO]


def test_undoing_on_one_device_undoes_everywhere_and_keeps_other_marks(tmp_path):
    # this browser's copy is old (only KEY) but already synced: the database wins
    mine = dict(SYNCED, **{"cme-library-done": json.dumps({KEY: 1})})
    out = lib(tmp_path, ["lib-done-0"], done=[KEY, LISTEN_KEY], storage=mine)
    assert marks(out) == [DO, UNDO, DO] and out["db"][DONE]["done"] == [LISTEN_KEY]
    assert kept(out) == {LISTEN_KEY: 1}


def test_marks_a_browser_kept_before_5_8_1_are_added_to_the_database_once(tmp_path):
    old = {"cme-library-done": json.dumps({KEY: 1})}
    out = lib(tmp_path, done=[LISTEN_KEY], storage=old)
    assert sorted(out["db"][DONE]["done"]) == sorted([LISTEN_KEY, KEY])
    assert out["writes"] == [DONE, RECENT] and out["storage"]["cme-library-done-synced"] == "1"
    # once synced, a mark this browser still holds is not pushed back after another device undid it
    mine = dict(SYNCED, **{"cme-library-done": json.dumps({KEY: 1, LISTEN_KEY: 1})})
    db = {DONE: {"done": [LISTEN_KEY]}, RECENT: {"done": {}}}
    again = lib(tmp_path, db=db, storage=mine)
    assert again["writes"] == [] and marks(again)[0] == DO


def test_nothing_is_written_when_there_are_no_marks(tmp_path):
    out = lib(tmp_path, db={})
    assert out["writes"] == [] and out["storage"]["cme-library-done-synced"] == "1"


def test_a_damaged_done_document_reads_as_empty(tmp_path):
    out = lib(tmp_path, ["lib-done-0"], db={DONE: {"done": "not a list"}})
    assert marks(out)[0] == UNDO and out["db"][DONE]["done"] == [KEY]


def test_two_marks_made_at_once_both_stay(tmp_path):
    slow = dict(entries=library(), done=[], latency=20)
    both = [{"click": ["lib-done-0", "lib-done-1"], "wait": 300}]
    assert keys_done(lib(tmp_path, both, **slow)) == ["0", "1"]
    # the second while the first is being written
    steps = [{"click": "lib-done-0", "wait": 30}, {"click": "lib-done-1", "wait": 300}]
    assert keys_done(lib(tmp_path, steps, **slow)) == ["0", "1"]


def test_a_mark_taken_back_while_it_is_being_saved_stays_taken_back(tmp_path):
    steps = [{"click": "lib-done-0", "wait": 25}, {"click": "lib-done-0", "wait": 300}]
    out = lib(tmp_path, steps, library(), done=[], latency=20)
    assert keys_done(out) == [] and out.seen("lib-done-0") == DO


def test_a_mark_made_without_a_connection_goes_with_the_next(tmp_path):
    offline = [{"db": "down"}, "lib-done-0", {"db": "up"}]
    out = lib(tmp_path, offline, library(), done=[])
    assert out["db"][DONE]["done"] == [] and out.seen("lib-done-0") == UNDO
    assert list(kept(out, "cme-library-done-waits").values()) == [True]
    assert "saved when the connection is back" in out.seen("lib-status")
    out = lib(tmp_path, offline + ["lib-done-3"], library(), done=[])
    assert keys_done(out) == ["0", "3"] and kept(out, "cme-library-done-waits") == {}
    assert not out.seen("lib-status")
    # by itself when the device is online again, also from another view
    back = [{"online": False}, *offline, {"go": "#reviews"}, {"online": True}]
    assert keys_done(lib(tmp_path, back, library(), done=[])) == ["0"]
    # the next visit sends what the last one could not
    mine = dict(
        SYNCED,
        **{"cme-library-done-waits": json.dumps({"S0001|reading|https://example.org/4": True})},
    )
    assert keys_done(lib(tmp_path, [], library(), done=[], storage=mine)) == ["4"]


def test_a_kept_copy_of_the_marks_is_no_reading(tmp_path):
    steps = [{"online": False}, {"cached": {}}, {"click": "lib-done-1", "wait": 2000}]
    zero = ["S0001|reading|https://example.org/0"]
    assert keys_done(lib(tmp_path, steps, library(), done=zero)) == ["0"]
    steps += [{"cached": None}, {"online": True}, "lib-done-2"]
    assert keys_done(lib(tmp_path, steps, library(), done=zero)) == ["0", "1", "2"]


# ---- the dated marks a round reads (issue #815)


def recent(out):
    return out["db"].get(RECENT, {}).get("done")


def test_a_mark_is_dated_under_the_code_the_engine_reads(tmp_path):
    out = lib(tmp_path, ["lib-done-1"], library(), done=[])
    ((day, codes),) = recent(out).items()
    assert codes == "4a789926"  # test_listen_match.py: mark_code gives the same
    odd = [dict(library(1)[0], kind="listening", link="https://example.org/\u00e9\U0001f600")]
    assert list(recent(lib(tmp_path, ["lib-done-0"], odd, done=[])).values()) == ["56196b6e"]
    # taken back: gone; marked again: there
    assert recent(lib(tmp_path, ["lib-done-1", "lib-done-1"], library(), done=[])) == {}
    again = lib(tmp_path, ["lib-done-1"] * 3, library(), done=[])
    assert recent(again) == {day: "4a789926"}


def test_marks_from_before_count_from_the_first_day_and_older_ones_leave(tmp_path):
    old = ["S0001|reading|https://example.org/1"]
    out = lib(tmp_path, [], library(), done=old)
    ((day, codes),) = recent(out).items()
    assert codes == "4a789926" and out["writes"] == [RECENT]
    # the next visit writes nothing
    assert lib(tmp_path, [], library(), db=out["db"])["writes"] == []
    today = dt.date.fromisoformat(day)
    kept, gone = (str(today - dt.timedelta(days=n)) for n in (42, 43))
    db = dict(out["db"], **{RECENT: {"done": {kept: "4a789926", gone: "0badc0de"}}})
    out = lib(tmp_path, ["lib-done-0"], library(), db=db)
    assert set(recent(out)) == {kept, day} and recent(out)[kept] == "4a789926"


def test_a_mark_made_offline_is_dated_when_it_is_sent(tmp_path):
    steps = [{"db": "down"}, "lib-done-1", {"db": "up"}, "lib-done-0"]
    out = lib(tmp_path, steps, library(), done=[])
    (codes,) = recent(out).values()
    assert len(codes.split()) == 2 and "4a789926" in codes
