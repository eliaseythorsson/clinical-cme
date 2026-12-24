"""Issue #51: reading and listening on the page. The examiner lists the feedback's further-reading
pointers in round.json as `reading`, beside the `listening` picks of issue #50; `save` writes both
into the session document; the page file carries them as `library` (newest first, capped, carried
on like the session list), and the page lists them under "Reading & listening" with a done mark.
Since page 5.8.1 the marks are kept in the page's own database (`cme/library-done`), so every
device sees the same ones, with the browser's storage as a copy for when it cannot be reached;
never in the store. The library holds only what saved sessions hold, so it is as
blind as the rest of the page file."""

import copy
import json
import os

from conftest import ROUND, page_names
from examples import cme
from test_listening import APPLE, LINK, PICKS
from test_page import STATE
from test_page_file import assert_blind

READING = [
    {
        "topic": "GEN-11",
        "title": "Example guideline 2024",
        "link": "https://example.org/guideline#s9",
        "section": "section 9 and its table",
        "minutes": 8,
        "why": "the thresholds you were unsure of",
    },
    {
        "topic": "HEME-01",
        "title": "Example review",
        "link": "https://example.org/review",
        "section": "Management",
        "minutes": "12",
        "why": "background for the question you guessed",
    },
]


def session(work, sid="S0001"):
    return work.read_json("publish", "data", "sessions", sid + ".json")


def about_reading(saved):
    return [w for w in saved["warnings"] if "reading" in w]


def library(work):
    return work.read_json("publish", "data", "page.json")["library"]


# ---------------------------------------------------------------- pointers: from round.json into the session document


def test_save_writes_the_pointers_into_the_session_document_and_not_into_the_ledger(work):
    work.init()
    saved = work.save_round("2026-11-02", dict(ROUND, reading=READING))
    assert about_reading(saved) == [] and saved["reading"] == 2
    assert session(work)["reading"] == [READING[0], dict(READING[1], minutes=12)]
    assert "example.org" not in json.dumps(work.read_json("publish", "data", "state.json"))
    assert "reading" not in work.read_json("record.json")
    assert (
        work.save_round("2026-11-02", dict(ROUND, reading=READING))["reading"] == 2
    )  # saving again: the same
    work.close_round("2026-11-03")
    assert session(work)["reading"] == [READING[0], dict(READING[1], minutes=12)]


def test_a_pointer_that_is_not_complete_is_left_out_with_a_warning(work):
    work.init()
    pointers = [
        dict(READING[0], link="example.org/guideline"),
        dict(READING[0], topic="CARD-99"),
        dict(READING[0], section=" ", minutes=0),
        "ESC 2023, section 9",
        READING[0],
        READING[1],
        dict(READING[0], title="A third pointer"),
    ]
    saved = work.save_round("2026-11-02", dict(ROUND, reading=pointers))
    assert [p["title"] for p in session(work)["reading"]] == [
        "Example guideline 2024",
        "Example review",
    ]
    warnings = about_reading(saved)
    assert saved["reading"] == 2 and len(warnings) == 5
    assert warnings[0].startswith(
        "reading pointer 1: left out of the session document; correct link"
    )
    assert "topic (one of this round's:" in warnings[1]
    assert warnings[2].endswith("correct section, minutes")
    assert warnings[3] == "reading pointer 4: not an object; left out"
    assert (
        warnings[4] == "reading pointer 7: left out of the session document; a round has at most 2"
    )


def test_a_round_without_the_list_has_none_and_an_empty_list_is_kept(work):
    work.init()
    assert "reading" not in work.save_round("2026-11-02")
    assert "reading" not in session(work) and library(work) == []
    assert work.save_round("2026-11-02", dict(ROUND, reading=[]))["reading"] == 0
    assert session(work)["reading"] == []
    saved = work.save_round("2026-11-02", dict(ROUND, reading="ESC 2023"))
    assert "reading" not in saved and "round 'reading' must be a list" in about_reading(saved)[0]


# ---------------------------------------------------------------- the page file: library


def test_the_page_file_lists_reading_and_listening_of_the_saved_session(work):
    work.init()
    work.save_round("2026-11-02", dict(ROUND, reading=READING, listening=PICKS))
    st = work.read_json("publish", "data", "state.json")

    def label(tid):
        return st["topics"][tid]["label"]

    assert library(work) == [
        {
            "session": "S0001",
            "date": "2026-11-02",
            "kind": "reading",
            "topic": "GEN-11",
            "label": label("GEN-11"),
            "title": "Example guideline 2024",
            "link": "https://example.org/guideline#s9",
            "minutes": 8,
            "section": "section 9 and its table",
        },
        {
            "session": "S0001",
            "date": "2026-11-02",
            "kind": "reading",
            "topic": "HEME-01",
            "label": label("HEME-01"),
            "title": "Example review",
            "link": "https://example.org/review",
            "minutes": 12,
            "section": "Management",
        },
        {
            "session": "S0001",
            "date": "2026-11-02",
            "kind": "listening",
            "topic": "GEN-11",
            "label": label("GEN-11"),
            "title": "Episode one",
            "link": LINK,
            "minutes": 42,
            "show": "Example Show",
            "apple": APPLE,
        },
        {
            "session": "S0001",
            "date": "2026-11-02",
            "kind": "listening",
            "topic": "PULM-04",
            "label": label("PULM-04"),
            "title": "Episode two",
            "link": PICKS[1]["link"],
            "minutes": 31,
            "show": "Other Show",
            "apple": None,
        },
    ]
    assert all(label(t) for t in ("GEN-11", "HEME-01", "PULM-04"))
    # saving again with one pointer fewer replaces the session's entries; the close keeps them
    work.save_round("2026-11-02", dict(ROUND, reading=READING[:1], listening=PICKS))
    assert [e["title"] for e in library(work)] == [
        "Example guideline 2024",
        "Episode one",
        "Episode two",
    ]
    work.close_round("2026-11-03")
    assert [e["title"] for e in library(work)] == [
        "Example guideline 2024",
        "Episode one",
        "Episode two",
    ]


def test_the_library_is_carried_forward_newest_session_first(work):
    work.init()
    work.save_round("2026-11-02", dict(ROUND, reading=READING, listening=PICKS))
    work.close_round("2026-11-03")
    work.publish()
    work.forget_job()
    # a second round in a later job: the page file read from the store supplies the first round's entries
    second = dict(ROUND, log_id="S0002", reading=[dict(READING[0], title="Second round reading")])
    work.save_round("2026-11-08", second)
    assert [(e["session"], e["title"]) for e in library(work)] == [
        ("S0002", "Second round reading"),
        ("S0001", "Example guideline 2024"),
        ("S0001", "Example review"),
        ("S0001", "Episode one"),
        ("S0001", "Episode two"),
    ]
    work.close_round("2026-11-09")
    work.publish()
    # the ledger no longer lists the sessions (as after many periods), and a settings change writes the page file
    st = work.read_ledger()
    st["sessions"], st["unreflected"] = [], None
    work.write_ledger(st)
    work.forget_job()
    work.open(today="2026-11-20")
    work.run_json(
        "--today", "2026-11-20", "settings", "--work", work.path, "--config", '{"reminders": true}'
    )
    assert [e["session"] for e in library(work)] == ["S0002"] + ["S0001"] * 4


def test_the_library_keeps_the_last_four_hundred(work):
    work.init()
    st = work.read_ledger()
    lists = {
        "sessions": [],
        "reviews": [],
        "library": [
            {
                "session": "S%04d" % n,
                "date": "20%02d-%02d-%02d" % (10 + n // 336, 1 + n % 336 // 28, 1 + n % 28),
                "kind": "reading",
                "topic": "GEN-11",
                "label": None,
                "title": "T%d" % n,
                "link": "https://example.org/%d" % n,
                "minutes": 5,
                "section": "s",
            }
            for n in range(1, 431)
        ],
    }
    page = cme.page_doc(st, copy.deepcopy(lists))
    assert len(page["library"]) == cme.PAGE_LIBRARY_MAX == 400
    assert [e["title"] for e in page["library"][:2]] == ["T430", "T429"] and page["library"][-1][
        "title"
    ] == "T31"
    # and a page file written that way is read back as it is, less anything that is not an entry
    path = work.p("page.json")
    page["library"] += [
        {"kind": "video", "session": "S0001", "title": "x", "link": "y"},
        "text",
        {"kind": "reading"},
    ]
    work.write("page.json", page)
    assert len(cme.page_lists(path)["library"]) == 400


def test_rebuild_page_reads_the_library_from_the_session_files(work):
    work.init()
    work.save_round("2026-11-02", dict(ROUND, reading=READING, listening=PICKS))
    work.close_round("2026-11-03")
    work.publish()
    wanted = work.read_json("store", "data", "page.json")
    os.remove(work.store("data", "page.json"))
    work.run_json("rebuild-page", work.store())
    assert work.read_json("store", "data", "page.json") == wanted and len(wanted["library"]) == 4


def test_a_page_file_from_before_the_library_is_carried_on_without_one(work):
    work.init()
    page = work.read_json("store", "data", "page.json")
    del page["library"]  # as a 5.3 engine wrote it
    work.write(os.path.join("store", "data", "page.json"), page)
    work.save_round("2026-11-02", dict(ROUND, reading=READING))
    assert [e["title"] for e in library(work)] == ["Example guideline 2024", "Example review"]


# ---------------------------------------------------------------- blinding


def test_the_library_gives_nothing_away_about_a_coming_round(work):
    """The reasons are written after the round and may name the gap the learner showed, which
    then stays open: they stay in the session document. The library names only what a saved
    session holds: its topics (tested by then), titles and links."""
    work.init()
    rnd = dict(
        ROUND,
        gaps=[{"topic": "GEN-11", "gap": "MARKER-GAP when to start", "source": "graded"}],
        reading=[dict(READING[0], why="MARKER-GAP when to start: the step you missed")],
        listening=[dict(PICKS[0], why="MARKER-GAP when to start, discussed at length")],
    )
    work.save_round("2026-11-02", rnd)
    for step in ("save", "close"):
        if step == "close":
            work.close_round("2026-11-03")
        st = work.read_json("publish", "data", "state.json")
        page = work.read_json("publish", "data", "page.json")
        assert any(
            g["gap"].startswith("MARKER-GAP when to start") for g in st["gaps"]
        )  # open, and to be retested
        assert (
            len(page["library"]) == 2
            and "MARKER" not in json.dumps(page)
            and "why" not in json.dumps(page["library"])
        )
        assert_blind(page, st)
        tested = {tid for tid, t in st["topics"].items() if t.get("last")}
        assert {e["topic"] for e in page["library"]} <= tested
        assert {e["session"] for e in page["library"]} <= {s["id"] for s in page["sessions"]}
    assert "MARKER-GAP" in session(work)["reading"][0]["why"]  # where the learner reads it


def test_nothing_of_a_round_not_yet_saved_reaches_the_library(work):
    """Only `save` feeds the library: a plan, a round being played and its round.json do not."""
    work.init()
    work.start("2026-11-02")
    work.write("round.json", dict(ROUND, reading=READING, listening=PICKS))
    work.run_json(
        "--today", "2026-11-02", "settings", "--work", work.path, "--config", '{"reminders": true}'
    )
    page = work.read_json("publish", "data", "page.json")
    assert page["library"] == [] and "example.org" not in json.dumps(page)


def test_a_carried_entry_is_labelled_only_from_tested_topics():
    st = copy.deepcopy(STATE)
    entry = {
        "session": "S0001",
        "date": "2020-03-04",
        "kind": "reading",
        "topic": "DDD-04",
        "label": None,
        "title": "T",
        "link": "https://example.org/t",
        "minutes": 5,
        "section": "s",
    }
    page = cme.page_doc(
        cme.make_current(st),
        {"sessions": [], "reviews": [], "library": [entry, dict(entry, topic="AAA-01")]},
    )
    assert [e["label"] for e in page["library"]] == [None, "Alpha topic"]
    assert "UNTESTED-GAP-TOPIC" not in json.dumps(page)


# ---------------------------------------------------------------- the page: Reading & listening

LIBRARY = [
    {
        "session": "S0002",
        "date": "2020-03-05",
        "kind": "reading",
        "topic": "BBB-02",
        "label": "Beta topic",
        "title": "READ-TITLE <b>",
        "link": "https://example.org/read?a=1&b=2",
        "minutes": 8,
        "section": "SECTION-NINE",
    },
    {
        "session": "S0002",
        "date": "2020-03-05",
        "kind": "listening",
        "topic": "BBB-02",
        "label": "Beta topic",
        "title": "LISTEN-TITLE",
        "link": LINK,
        "minutes": 42,
        "show": "SHOW-NAME",
        "apple": APPLE,
    },
    {
        "session": "S0001",
        "date": "2020-03-04",
        "kind": "reading",
        "topic": "AAA-01",
        "label": "Alpha topic",
        "title": "OLDER-TITLE",
        "link": "javascript:alert(1)",
        "minutes": 5,
        "section": "s",
    },
]
KEY = "S0002|reading|https://example.org/read?a=1&b=2"


def test_a_page_from_the_last_version_is_replaced_with_the_first_save(work):
    """The update path: a store whose page is 5.3.0 gets the new page in the same publish set as
    the page file that carries the library."""
    work.init()
    work.write(
        os.path.join("store", "index.html"),
        '<meta name="cme-page-version" content="5.3.0">old page',
    )
    saved = work.save_round("2026-11-02", dict(ROUND, reading=READING))
    names = [f["as"] for f in saved["files"]]
    assert saved["page_upgraded"] == {"from": "5.3.0", "to": cme.PAGE_VERSION}
    assert (
        names.index("data/page.json") < names.index("index.html") < names.index("data/state.json")
    )
    assert set(page_names()) <= set(names)
    assert len(library(work)) == 2
    # once published, the next job leaves the page alone
    work.close_round("2026-11-03")
    work.publish()
    work.forget_job()
    work.open(today="2026-11-20")
    later = work.run_json(
        "--today", "2026-11-20", "settings", "--work", work.path, "--config", '{"reminders": true}'
    )
    assert "index.html" not in [f["as"] for f in later["files"]] and "page_upgraded" not in later


# ---------------------------------------------------------------- done marks shared across devices (page 5.8.1)


LISTEN_KEY = "S0002|listening|" + LINK
