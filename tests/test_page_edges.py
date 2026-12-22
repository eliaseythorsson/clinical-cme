# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Edges of the learner's page found in the quality pass of 2026-12-22 (page 5.15.0): a save changes
its own setting only; a mark of done is never lost; a session or a backup that could not be read says
so; the session opened last is the one shown; no field is ever live HTML; the focus keeps its place."""

import json
import re

import pytest

from test_page import page_text, render, store_with

PREFS = "cme/prefs"
DONE = "cme/library-done"
MIX = {"mcqs": 5, "focused": 1, "case": True}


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


def played(tmp_path, steps, *opts, page=None, sessions=None, **docs):
    store = store_with(tmp_path)
    file = tmp_path / "data" / "page.json"
    file.write_text(json.dumps(dict(json.loads(file.read_text()), **(page or {}))))
    for sid, doc in (sessions or {}).items():
        folder = tmp_path / "data" / "sessions"
        folder.mkdir(exist_ok=True)
        (folder / (sid + ".json")).write_text(json.dumps(doc))
    path = tmp_path / "play.json"
    path.write_text(json.dumps(steps), encoding="utf-8")
    more = []
    for name, doc in docs.items():
        f = tmp_path / (name + ".json")
        f.write_text(json.dumps(doc), encoding="utf-8")
        more += [{"prefs": "--db", "done": "--db-done"}[name], str(f)]
    return render(
        store, *(more if "prefs" in docs else ["--db"] + more), *opts, "--play", str(path)
    )


def keys_done(out):
    return sorted(k.split("|")[-1][-1] for k in out["db_docs"][DONE]["done"])


# ---- settings


ECONOMY = {"click": ["us-economy"]}, {"click": ["usage-save"], "wait": 100}


def test_a_save_keeps_what_another_device_saved_meanwhile(tmp_path):
    mine = {"journey": {"text": "I am one", "updated": "2020-03-06T10:00:00Z"}}
    theirs = dict(mine, round=MIX, base=None)
    out = played(tmp_path, [{"put": PREFS, "data": theirs}, *ECONOMY], prefs=mine)
    doc = out["db_docs"][PREFS]
    assert doc["round"] == MIX and doc["journey"] == mine["journey"]
    assert doc["usage"]["value"] == "economy"


def test_two_saves_at_once_both_stay(tmp_path):
    steps = [
        {"click": ["us-economy", "sp-focused"]},
        {"click": ["usage-save", "spacing-save"], "wait": 200},
    ]
    doc = played(tmp_path, steps, prefs={})["db_docs"][PREFS]
    assert (doc["usage"]["value"], doc["spacing"]["value"]) == ("economy", "focused")


def test_a_save_that_cannot_read_the_settings_first_changes_nothing(tmp_path):
    mine = {"journey": {"text": "I am one", "updated": "2020-03-06T10:00:00Z"}}
    out = played(tmp_path, [ECONOMY[0], {"db": "down"}, ECONOMY[1], {"db": "up"}], prefs=mine)
    assert out["db_docs"][PREFS] == mine
    assert out["ids"]["usage-status"].startswith("Could not save")
    # and tapping Save again does it
    again = [ECONOMY[0], {"db": "down"}, ECONOMY[1], {"db": "up"}, ECONOMY[1]]
    doc = played(tmp_path, again, prefs=mine)["db_docs"][PREFS]
    assert doc["journey"] == mine["journey"] and doc["usage"]["value"] == "economy"


# ---- marks of done


def test_two_marks_made_at_once_both_stay(tmp_path):
    page = {"library": library()}
    steps = [{"click": ["lib-done-0", "lib-done-1"], "wait": 300}]
    assert keys_done(played(tmp_path, steps, page=page, done={"done": []})) == ["0", "1"]
    # the second while the first is being written
    steps = [{"click": ["lib-done-0"], "wait": 30}, {"click": ["lib-done-1"], "wait": 300}]
    assert keys_done(played(tmp_path, steps, page=page, done={"done": []})) == ["0", "1"]


def test_a_mark_made_without_a_connection_goes_with_the_next(tmp_path):
    offline = [{"db": "down"}, {"click": ["lib-done-0"], "wait": 100}, {"db": "up"}]
    page = {"library": library()}
    out = played(tmp_path, offline, page=page, done={"done": []})
    assert DONE in out["db_docs"] and out["db_docs"][DONE]["done"] == []
    assert out["ids"]["lib-done-0"].startswith("✓")
    waiting = json.loads(out["storage"]["cme-library-done-waits"])
    assert list(waiting.values()) == [True]
    out = played(tmp_path, offline + [{"click": ["lib-done-3"]}], page=page, done={"done": []})
    assert keys_done(out) == ["0", "3"]
    assert json.loads(out["storage"]["cme-library-done-waits"]) == {}
    # the next visit sends what the last one could not
    kept = tmp_path / "kept.json"
    kept.write_text(
        json.dumps(
            {
                "cme-library-done-synced": "1",
                "cme-library-done-waits": json.dumps({"S0001|reading|https://example.org/4": True}),
            }
        ),
        encoding="utf-8",
    )
    out = played(tmp_path, [], "--storage", str(kept), page=page, done={"done": []})
    assert keys_done(out) == ["4"]


# ---- sessions and the backup


SESSIONS = {
    i: {"id": i, "date": "2020-0%d-01" % n, "title": "Round " + i, "transcript": "TEXT-" + i}
    for n, i in enumerate(("S0001", "S0002"), 1)
}
LISTED = {
    "sessions": [{k: v for k, v in d.items() if k != "transcript"} for d in SESSIONS.values()]
}


@pytest.mark.parametrize("how", ["down", "error"])
def test_a_session_that_could_not_be_read_is_asked_for_again(tmp_path, how):
    down = [{"files": how}, {"click": ["s-row-S0002"], "wait": 50}]
    out = played(tmp_path, down, page=LISTED, sessions=SESSIONS)
    assert "could not be read" in out["ids"]["s-detail"]
    up = down + [{"files": "up"}, {"click": ["back"]}, {"click": ["s-row-S0002"], "wait": 50}]
    assert "TEXT-S0002" in played(tmp_path, up, page=LISTED, sessions=SESSIONS)["ids"]["s-detail"]


def test_the_session_opened_last_is_the_one_shown(tmp_path):
    steps = [
        {"slow": "S0001", "ms": 150},
        {"click": ["s-row-S0001"]},
        {"click": ["back"]},
        {"click": ["s-row-S0002"], "wait": 250},
    ]
    out = played(tmp_path, steps, page=LISTED, sessions=SESSIONS)
    assert "TEXT-S0002" in out["ids"]["s-detail"]


def test_a_search_says_when_it_could_not_read_everything(tmp_path):
    look = {"set": "q", "value": "text-s0001", "wait": 100}
    out = played(tmp_path, [{"files": "down"}, look], page=LISTED, sessions=SESSIONS)
    assert "some could not be read" in out["ids"]["s-list"]
    assert len(out["fetched"]) < 20  # it does not ask again by itself
    again = [{"files": "down"}, look, {"files": "up"}, look]
    out = played(tmp_path, again, page=LISTED, sessions=SESSIONS)
    assert out["ids"]["s-list"] == ""  # its row stands there: the text is searched once it is read
    out = played(tmp_path, [dict(look, value="nowhere")], page=LISTED, sessions=SESSIONS)
    assert "No session matches that search." in out["ids"]["s-list"]


def test_a_backup_that_lacks_a_session_is_not_saved(tmp_path):
    ask = [{"click": ["export"]}, {"click": ["export-go"], "wait": 100}]
    # the ledger is read, then the connection goes
    steps = [
        {"slow": "data/sessions/S0001", "ms": 60},
        ask[0],
        {"click": ["export-go"], "wait": 30},
    ]
    out = played(
        tmp_path,
        steps + [{"files": "down", "wait": 150}],
        "--downloads",
        page=LISTED,
        sessions=SESSIONS,
    )
    assert out["saved"] == [] and out["ids"]["export-note"].startswith("No backup was saved")
    assert out["hidden"]["export-warn"] is False
    out = played(tmp_path, ask, "--downloads", page=LISTED, sessions=SESSIONS)
    got = json.loads(out["saved"][0]["data"])["sessions"]
    assert sorted(s["transcript"] for s in got) == ["TEXT-S0001", "TEXT-S0002"]
    assert out["hidden"]["export-warn"] is True


# ---- what is shown is text


@pytest.mark.parametrize("where", ["s-detail", "topics", "positions"])
def test_a_date_is_text_whatever_it_holds(tmp_path, where):
    """A date that is none is shown as it came: it was put into the page as HTML."""
    bad = "<img src=x onerror=alert(1)>"
    page = {
        "sessions": [{"id": "S0001", "date": bad, "title": "T"}],
        "topics": [
            {
                "id": "AAA-01",
                "label": "Alpha",
                "last": bad,
                "mastery": 2,
                "subtopics": [{"id": "AAA-01a", "last": bad, "mastery": 2}],
            }
        ],
        "positions": [{"topic": "AAA-01", "text": "mine", "set": bad}],
    }
    steps = [{"click": ["s-row-S0001"], "wait": 50}]
    out = played(tmp_path, steps, page=page, sessions={"S0001": {"id": "S0001", "date": bad}})
    assert "<img" not in out["ids"][where] and "&lt;img" in out["ids"][where]


def test_no_date_goes_into_the_page_unescaped():
    bare = r"<[a-z][^>`]*>\$\{(?:[^}`]*\? )?(?:fmt|short)Date"
    assert not re.findall(bare, page_text())


# ---- the focus


def test_opening_and_closing_a_session_keeps_the_place(tmp_path):
    go = [{"click": ["s-row-S0002"], "wait": 50}]
    assert played(tmp_path, go, page=LISTED, sessions=SESSIONS)["focus"] == "back"
    out = played(tmp_path, go + [{"click": ["back"]}], page=LISTED, sessions=SESSIONS)
    assert out["focus"] == "s-row-S0002"
