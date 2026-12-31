# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Past misconceptions (ADR 0042): a gap keeps where it came from and what the learner believed;
the page shows it whether the gap is open or closed and never says which; nothing of the deck, of a
hidden retest, or of what the learner overruled; notes for the gaps from before."""

import copy
import json
import os
import random
import re

import pytest

import examples
from examples import LEDGERS, cme

D1, D2, D3 = (cme.parse_date(d) for d in ("2026-10-01", "2026-10-29", "2026-11-26"))
NOTE = {"had": "You took a sodium of 118 for a lab error.", "right": "It is treated as real."}
TOPIC, OTHER = "RENAL-02", "CARD-03"


def ledger():
    st = cme.new_state(D1)
    st["blueprint"] = cme.read_blueprint(cme.DEFAULT_BLUEPRINT_PATH)
    return cme.make_current(st)


def item(key="Q1", topic=TOPIC, mastery=2, **more):
    kind = "case" if key == "case" else "focused"
    base = {"key": key, "type": kind, "topic": topic, "mastery": mastery, "confidence": "unsure"}
    if kind == "focused":
        base.update(aspect="management", stem_summary="stem %s" % key)
    return dict(base, coding={"errors": []}, **more)


def play(st, day, items, gaps=(), **more):
    """A round recorded on `day`, its reflection skipped, and the ledger as a save leaves it."""
    rnd = dict({"date": cme.iso(day), "items": items, "gaps": list(gaps)}, **more)
    out = cme.record_round(st, copy.deepcopy(rnd), day)
    cme.reflect_round(st, {"skipped": True}, day)
    cme.drop_overruled(st)
    return out["session_id"]


def gap(topic=TOPIC, note=NOTE, **more):
    return dict({"topic": topic, "gap": "GAP-TEXT", "source": "graded", "note": note}, **more)


def shown(st):
    return cme.page_doc(st)["misconceptions"]


# ---- where a gap came from


def test_a_gap_keeps_its_round_item_and_note_and_so_does_the_closed_one():
    st = ledger()
    sid = play(
        st,
        D1,
        [item("Q1", OTHER, 5), item("Q2", subtopic="RENAL-02b")],
        [gap(note=dict(NOTE, point="②"))],
    )
    (g,) = st["gaps"]
    assert g["origin"] == dict(NOTE, session=sid, item="Q2", subtopic="RENAL-02b", point="②")
    (e,) = shown(st)
    assert e == dict(
        NOTE,
        id="M-" + g["id"],
        topic=TOPIC,
        subtopic="RENAL-02b",
        session=sid,
        item="Q2",
        point="②",
    )
    play(st, D2, [item("Q1", mastery=5, retests=g["id"])])
    assert not st["gaps"]
    (r,) = st["resolved"]
    assert r["origin"] == g["origin"] and r["subtopic"] == "RENAL-02b" and r["note"] == "GAP-TEXT"
    assert shown(st) == [e]  # closed: the page says nothing else


def test_the_item_is_the_one_answered_worst_on_the_topic_or_the_one_the_gap_names():
    st = ledger()
    play(st, D1, [item("Q1", mastery=3), item("case", mastery=1)], [gap()])
    assert st["gaps"][0]["origin"]["item"] == "case"
    st = ledger()  # a transfer gap on a topic no item was on
    play(st, D1, [item("Q1", OTHER)], [gap(source="transfer", item="q1")])
    assert st["gaps"][0]["origin"]["item"] == "Q1"
    assert shown(st) == []  # and its topic was never tested: it could only be open
    st = ledger()
    play(st, D1, [item("Q1", OTHER)], [gap(source="transfer")])
    assert "origin" not in st["gaps"][0]


@pytest.mark.parametrize(
    "note",
    [None, "text", {}, {"had": "only"}, {"had": " ", "right": "x"}, {"had": 3, "right": "x"}],
)
def test_a_gap_without_a_note_is_saved_and_not_shown(note):
    st = ledger()
    play(st, D1, [item()], [gap(note=note)])
    assert st["gaps"][0]["origin"]["item"] == "Q1" and shown(st) == []


def test_a_note_is_one_plain_line_of_bounded_length():
    n = cme.gap_note({"had": "a\n\tb\u202e c", "right": "x" * 900, "point": "2"})
    assert n["had"] == "a b c" and len(n["right"]) == cme.GAP_NOTE_MAX and "point" not in n


def test_the_form_asks_for_the_note_and_the_save_warns_once_when_it_is_missing():
    guide = cme.grading_guide(False)
    assert set(guide["shapes"]["gap"]["note"]) == {"had", "right", "point"}
    rnd = {"items": [item()], "gaps": [gap(note=None), gap(OTHER, note=None), gap()]}
    warned = [w for w in cme.round_from_form(copy.deepcopy(rnd)) if "without a `note`" in w]
    assert len(warned) == 1 and warned[0].startswith("2 gap(s)")
    assert TOPIC not in warned[0] and "GAP-TEXT" not in warned[0]
    rnd["gaps"] = [gap(), dict(gap(note=None), source="self")]
    assert not [w for w in cme.round_from_form(rnd) if "without a `note`" in w]


def test_missed_again_the_newer_note_stands_and_without_one_the_older_stays():
    st = ledger()
    first = play(st, D1, [item(subtopic="RENAL-02b")], [gap()])
    gid = st["gaps"][0]["id"]
    play(st, D2, [item(subtopic="RENAL-02b", retests=gid)], [gap(note=None)])
    assert [e["session"] for e in shown(st)] == [first]
    newer = {"had": "You waited.", "right": "Treat at once."}
    last = play(st, D3, [item(subtopic="RENAL-02b", retests=gid)], [gap(note=newer)])
    assert [(e["session"], e["had"]) for e in shown(st)] == [(last, "You waited.")]


def test_missed_on_another_sub_topic_both_are_kept():
    st = ledger()
    a = play(st, D1, [item(subtopic="RENAL-02a")], [gap()])
    b = play(st, D2, [item(subtopic="RENAL-02b")], [gap(note={"had": "h", "right": "r"})])
    assert [(e["subtopic"], e["session"]) for e in shown(st)] == [
        ("RENAL-02a", a),
        ("RENAL-02b", b),
    ]
    assert len({e["id"] for e in shown(st)}) == 2


def test_the_notes_of_closed_gaps_outlive_the_list_of_closed_gaps():
    st = ledger()
    play(st, D1, [item()], [gap()])
    before = shown(st)
    play(st, D2, [item(mastery=5, retests=st["gaps"][0]["id"])])
    st["resolved"] += [
        {"id": "G%04d" % n, "topic": OTHER, "note": "x", "resolved": "2026-11-01", "partial": False}
        for n in range(100, 100 + cme.CAP_RESOLVED)
    ]
    cme.compact(st)
    assert len(st["resolved"]) == cme.CAP_RESOLVED and shown(st) == before
    assert not cme.shape_problems(st)


# ---- what is never shown


def test_a_hidden_retest_leaves_no_trace():
    st = ledger()
    play(st, D1, [item(subtopic="RENAL-02a")], [])
    of = "%s.1" % st["sessions"][0]["id"]
    play(st, D2, [item(subtopic="RENAL-02a", pair={"of": of})], [gap()])
    assert len(st["gaps"]) == 1 and "origin" not in st["gaps"][0] and shown(st) == []
    # a miss on one leaves the entry of the earlier round as it was
    st = ledger()
    play(st, D1, [item(subtopic="RENAL-02a")], [gap()])
    was = shown(st)
    play(
        st,
        D2,
        [item(subtopic="RENAL-02a", pair={"of": of})],
        [gap(note={"had": "h", "right": "r"})],
    )
    assert shown(st) == was


def test_a_gap_from_the_deck_is_never_shown_and_nor_is_one_without_its_document():
    st = ledger()
    play(st, D1, [item()], [gap()])
    st["gaps"][0]["source"] = ["deck", "graded"]
    assert shown(st) == []
    st["gaps"][0]["source"] = ["graded"]
    assert shown(st)
    lists = {"sessions": [dict(cme.page_session(st["sessions"][0]), url="https://x")]}
    doc = cme.page_doc(st, dict(lists, reviews=[], library=[]))
    assert doc["misconceptions"] == []  # its transcript is kept elsewhere: nothing to open


@pytest.mark.parametrize("say", ["close", "stop", "score", "dispute", "both", "teaching"])
def test_where_the_learners_version_stands_nothing_is_shown(say):
    st = ledger()
    sid = play(st, D1, [item("Q1", OTHER), item("Q2")], [gap(), gap(OTHER)])
    gid = next(g["id"] for g in st["gaps"] if g["topic"] == TOPIC)
    one = {"item": "Q2", "type": "focused", "topic": TOPIC}
    if say == "close":
        cme.amend_round(st, sid, [], [gid], "2026-10-02", D1)
    elif say == "stop":
        cme.amend_round(st, sid, [], [], "2026-10-02", D1, [one])
    elif say == "score":
        cme.amend_round(st, sid, [dict(one, score=4)], [], "2026-10-02", D1)
    else:
        out = {"dispute": "learner_right", "both": "both_defensible", "teaching": "learner_right"}
        to = 2 if say == "teaching" else 4
        change = dict(one, outcome=out[say], **{"from": 2, "to": to})
        st["sessions"][-1]["grade_changes"].append(change)
    cme.drop_overruled(st)
    assert [e["topic"] for e in shown(st)] == [OTHER]
    # for good: also once the round that says so has left the ledger, and applied again
    kept = copy.deepcopy(st)
    kept["sessions"][-1]["grade_changes"] = []
    assert [e["topic"] for e in shown(kept)] == [OTHER]
    entry = st["sessions"][-1]
    cme.apply_round_again(st, entry, cme.round_from_entry(st, entry), D1)
    cme.drop_overruled(st)
    assert [e["topic"] for e in shown(st)] == [OTHER]


@pytest.mark.parametrize("say", ["upheld", "lower"])
def test_an_upheld_grade_or_a_lower_score_of_the_learners_leaves_the_note(say):
    st = ledger()
    sid = play(st, D1, [item()], [gap()])
    if say == "lower":
        one = {"item": "Q1", "type": "focused", "topic": TOPIC, "score": 1}
        cme.amend_round(st, sid, [one], [], "2026-10-02", D1)
    else:
        st["sessions"][-1]["grade_changes"].append(
            {"item": "Q1", "topic": TOPIC, "from": 2, "to": 2, "outcome": "upheld"}
        )
    cme.drop_overruled(st)
    assert len(shown(st)) == 1


def test_a_round_applied_again_gives_the_same_origins():
    st = ledger()
    sid = play(st, D1, [item("Q1", OTHER), item("Q2")], [gap(note=dict(NOTE, point="①"))])
    before = shown(st)
    cme.amend_round(
        st,
        sid,
        [{"item": "Q1", "type": "focused", "topic": OTHER, "score": 4}],
        [],
        "2026-10-02",
        D1,
    )
    assert shown(st) == before


def test_a_score_the_learner_sets_takes_the_note_off_the_page_with_that_write(work):
    work.init()
    st = ledger()
    sid = play(st, D1, [item()], [gap()])
    work.write_ledger(st)
    work.write("store/data/sessions/%s.json" % sid, {"id": sid, "date": cme.iso(D1)})
    work.forget_job()
    work.open(today="2026-10-02")
    out = work.run_json("settings", "--work", work.path, "--config", '{"testing": true}')
    assert out["ok"] and work.read_json("publish", "data", "page.json")["misconceptions"]
    one = {"item": "Q1", "type": "focused", "topic": TOPIC, "score": 4}
    work.run_json("override", "--work", work.path, "--scores", json.dumps([one]))
    assert work.read_json("publish", "data", "page.json")["misconceptions"] == []
    (g,) = work.read_json("publish", "data", "state.json")["gaps"]
    assert g["origin"]["overruled"] is True and "had" not in g["origin"]


def test_of_two_notes_on_one_item_the_same_is_shown_whichever_gap_is_open():
    st = ledger()
    play(st, D1, [item(subtopic="RENAL-02a")], [gap()])
    one = st["gaps"][0]
    play(st, D2, [item(mastery=5, subtopic="RENAL-02a", retests=one["id"])])
    two = dict(copy.deepcopy(one), id="G0002", date=cme.iso(D2), opened=cme.iso(D2))
    two["origin"] = dict(one["origin"], had="SECOND")
    st["gaps"].append(two)
    before = shown(st)
    play(st, D3, [item(mastery=5, subtopic="RENAL-02a", retests="G0002")])
    assert not st["gaps"] and shown(st) == before and len(before) == 1


def test_a_stopped_topic_shows_none_of_its_notes_open_or_closed():
    st = ledger()
    play(st, D1, [item(subtopic="RENAL-02a")], [gap()])
    play(st, D2, [item(mastery=5, subtopic="RENAL-02a", retests=st["gaps"][0]["id"])])
    b = play(st, D3, [item(subtopic="RENAL-02b")], [gap(note={"had": "h", "right": "r"})])
    assert len(shown(st)) == 2
    stop = {"item": "Q1", "type": "focused", "topic": TOPIC}
    cme.amend_round(st, b, [], [], "2026-11-27", D3, [stop])
    cme.drop_overruled(st)
    assert shown(st) == []
    st["topics"][TOPIC].pop("stopped")  # tested again later: they stay away
    assert shown(st) == []


def test_a_gap_the_learner_closed_takes_its_earlier_sub_topics_note_along():
    st = ledger()
    play(st, D1, [item(subtopic="RENAL-02a")], [gap()])
    b = play(st, D2, [item(subtopic="RENAL-02b")], [gap(note={"had": "h", "right": "r"})])
    assert len(shown(st)) == 2
    cme.amend_round(st, b, [], [st["gaps"][0]["id"]], "2026-10-30", D2)
    cme.drop_overruled(st)
    assert shown(st) == [] and st["past_notes"] == []


def test_a_gap_the_learner_only_reported_has_no_origin_and_keeps_an_older_one():
    mine = [dict(gap(), source="self")]
    assert cme.new_origin(TOPIC, mine, [item()], "S0001", None) is None
    assert cme.new_origin(TOPIC, mine + [gap()], [item()], "S0001", None)["had"] == NOTE["had"]
    was = dict(NOTE, session="S0001", item="Q1")
    entry = {"topic": TOPIC}
    cme.carry_origin(ledger(), entry, {"origin": was}, mine, [item()], "S0002")
    assert entry["origin"] == was


def test_without_a_new_note_a_miss_on_another_sub_topic_keeps_the_old_note():
    st = ledger()
    play(st, D1, [item(subtopic="RENAL-02a")], [gap()])
    was = shown(st)
    play(st, D2, [item(subtopic="RENAL-02b")], [gap(note=None)])
    assert [e["had"] for e in shown(st)] == [was[0]["had"]] and shown(st)[0]["subtopic"] == (
        "RENAL-02a"
    )
    assert st["gaps"][0]["origin"]["subtopic"] == "RENAL-02b"  # the new miss, still to be noted


def test_of_several_gaps_on_a_topic_the_noted_one_gives_the_origin():
    st = ledger()
    play(st, D1, [item("Q1"), item("case")], [gap(note=None), gap(item="case")])
    assert st["gaps"][0]["origin"]["item"] == "case" and shown(st)


def test_the_kept_notes_are_bounded_and_the_latest_stay(monkeypatch):
    monkeypatch.setattr(cme, "PAST_NOTES_MAX", 3)
    st = ledger()
    for n in range(5):
        cme.keep_past(
            st, {"id": "G%d" % n, "topic": TOPIC, "origin": dict(NOTE, session=str(n))}, n
        )
    assert [e["session"] for e in st["past_notes"]] == ["2", "3", "4"]


def test_a_dispute_won_without_naming_the_item_takes_the_kept_notes_of_that_round_too():
    st = ledger()
    a = play(st, D1, [item(subtopic="RENAL-02a")], [gap()])
    play(st, D2, [item(subtopic="RENAL-02b")], [gap(note={"had": "h", "right": "r"})])
    assert [e["session"] for e in st["past_notes"]] == [a]
    st["sessions"][0]["grade_changes"] = [
        {"topic": TOPIC, "from": 2, "to": 4, "outcome": "learner_right", "fault": "claim"}
    ]
    cme.drop_overruled(st)
    assert st["past_notes"] == [] and [e["had"] for e in shown(st)] == ["h"]


def test_an_origin_without_a_sub_topic_is_no_other_sub_topic_and_takes_its_gaps():
    st = ledger()
    play(st, D1, [item()], [gap()])
    newer = {"had": "h", "right": "r"}
    play(st, D2, [item(subtopic="RENAL-02b")], [gap(note=newer)])
    assert [(e["had"], e["subtopic"]) for e in shown(st)] == [("h", "RENAL-02b")]
    st["gaps"][0]["origin"].pop("subtopic")
    assert shown(st)[0]["subtopic"] == "RENAL-02b"
    cme.keep_past(st, st["gaps"][0], "G0099")
    assert st["past_notes"][0]["subtopic"] == "RENAL-02b"


def test_a_note_the_learner_closed_is_not_kept_when_its_gap_leaves_the_ledger():
    st = ledger()
    st["resolved"] = [
        {"id": "G0001", "topic": TOPIC, "closed_by": "learner", "origin": dict(NOTE, session="S")}
    ]
    cme.keep_past(st, st["resolved"][0], "G0001")
    assert not st.get("past_notes")


def test_the_learners_own_score_as_high_as_the_examiners_overrules_nothing():
    st = ledger()
    sid = play(st, D1, [item()], [gap()])
    one = {"item": "Q1", "type": "focused", "topic": TOPIC, "score": 2}
    cme.amend_round(st, sid, [one], [], "2026-10-02", D1)
    cme.drop_overruled(st)
    assert len(shown(st)) == 1


# ---- blinding, over the example ledgers and random histories


def noted_everywhere(st, rng):
    """`st` with an origin and a note on every gap, open or closed, and gaps from the deck."""
    st = copy.deepcopy(st)
    log = [s["id"] for s in st["previous"] + st["sessions"]] or ["S0001"]
    for n, g in enumerate(st["gaps"] + st["resolved"]):
        g.setdefault("id", "G8%03d" % n)
        g["origin"] = dict(NOTE, session=rng.choice(log), item=rng.choice(["Q1", "case"]))
    return st


ALLOWED = {"id", "topic", "subtopic", "had", "right", "session", "item", "point"}


@pytest.mark.parametrize("name", list(LEDGERS))
def test_the_page_never_says_that_a_gap_is_open(name):
    rng = random.Random(name)
    st = noted_everywhere(examples.play(name)["ledger"], rng)
    found = shown(st)
    assert all(set(e) == ALLOWED for e in found)
    assert [e["topic"] for e in found] == sorted(e["topic"] for e in found)
    assert not re.search(r"\d{4}-\d{2}-\d{2}", json.dumps(found))
    tested = {t for t, v in st["topics"].items() if v.get("last")}
    assert {e["topic"] for e in found} <= tested
    if st["gaps"]:
        # the same page file whichever of them is closed: every gap moved to the other list
        turned = copy.deepcopy(st)
        turned["gaps"], turned["resolved"] = (
            [
                dict(g, gap="x", source=["graded"], date="2026-10-01")
                for g in st["resolved"]
                if not g.get("closed_by") and not g.get("partial")
            ],
            [cme.closed_gap(g, "2026-11-30") for g in st["gaps"]],
        )
        st["resolved"] = [
            g for g in st["resolved"] if not g.get("closed_by") and not g.get("partial")
        ]
        assert shown(turned) == shown(st)
    text = json.dumps(cme.page_doc(st), ensure_ascii=False)
    for t in st["topics"].values():
        if t.get("due") and t["due"] not in (st["review"].get("next_due"), t.get("last")):
            assert '"due"' not in text
    assert "last_retested" not in text and "origin" not in text and "overruled" not in text


@pytest.mark.parametrize("name", list(LEDGERS))
def test_the_blueprint_file_holds_the_blueprint_and_nothing_of_the_learner(name):
    st = examples.load_ledger(name)
    doc = cme.page_blueprint(st)
    bare = cme.new_state(D1)
    bare["blueprint"] = st["blueprint"]
    assert doc == cme.page_blueprint(bare)  # the ledger's history changes nothing in it
    live = cme.bp_live_topics(st)
    topics = [t for a in doc["areas"] for t in a["topics"]]
    assert [t["id"] for t in topics] == list(live)
    assert set(doc) == {"schema", "areas"} and set(doc["areas"][0]) == {"id", "name", "topics"}
    assert "weight" not in json.dumps(doc)


def test_the_blueprint_file_leaves_out_what_is_retired_and_keeps_the_guideline_tags():
    doc = cme.page_blueprint(ledger())
    text = json.dumps(doc, ensure_ascii=False)
    assert "retired" not in text
    sub = next(s for a in doc["areas"] for t in a["topics"] for s in t["subtopics"] if s["points"])
    assert sub["points"][0].endswith("[ESC ACS 2023]")
    assert set(sub) == {"id", "label", "points"} and all(p == p.strip() for p in sub["points"])


def test_the_blueprint_file_leaves_out_a_retired_sub_topic():
    st = ledger()
    subs = next(v["subtopics"][TOPIC] for v in st["blueprint"].values() if TOPIC in v["topics"])
    subs["RENAL-02a"]["label"] += " (retired)"
    ids = [x["id"] for a in cme.page_blueprint(st)["areas"] for t in a["topics"]
           if t["id"] == TOPIC for x in t["subtopics"]]  # fmt: skip
    assert "RENAL-02a" not in ids and "RENAL-02b" in ids


# ---- notes for the gaps from before


@pytest.fixture
def old(work):
    """A store with a ledger from before origins: two open gaps, one closed, one of the deck."""
    work.init()
    st = ledger()
    a = play(st, D1, [item("Q1"), item("Q2", OTHER)], [gap(note=None), gap(OTHER, note=None)])
    b = play(st, D2, [item("Q1", mastery=5, retests=st["gaps"][0]["id"]), item("case", "GI-06")])
    st["gaps"].append(
        {
            "id": "G0090",
            "topic": "GI-06",
            "gap": "A flashcard on this topic failed 4 times",
            "source": ["deck"],
            "date": cme.iso(D2),
            "opened": cme.iso(D2),
        }
    )
    for g in st["gaps"] + st["resolved"]:
        g.pop("origin", None)
    for s in st["sessions"]:
        for i in s["items"]:
            i.pop("key", None)
    work.write_ledger(st)
    for sid in (a, b):
        s = next(x for x in st["sessions"] if x["id"] == sid)
        doc = {"id": sid, "date": s["date"], "topics": s["topics"], "transcript": "Q1 … Q2"}
        work.write("store/data/sessions/%s.json" % sid, doc)
    work.forget_job()
    work.open(today="2026-12-01")
    work.a, work.b = a, b
    return work


def listed(old, *more):
    out = old.run_json("misconceptions", "--work", old.path, "--list", old.p("old.json"), *more)
    return out, old.read_json("old.json")


def test_old_gaps_are_listed_with_their_round_and_the_conversation_sees_counts_only(old):
    out, doc = listed(old)
    assert out == {
        "ok": True,
        "file": old.p("old.json"),
        "to_note": 2,
        "sure": 2,
        "without_a_match": 0,
        "sessions_not_read": 0,
    }
    assert [(g["topic"], g["session"], g["item"]) for g in doc["gaps"]] == [
        (OTHER, old.a, "Q2"),
        (TOPIC, old.a, "Q1"),
    ]
    assert not old.pub("data", "state.json") or "flashcard" not in json.dumps(doc)


def test_a_filled_list_is_stored_and_an_entry_that_does_not_match_is_refused(old):
    _, doc = listed(old)
    doc["gaps"][0].update(NOTE, point="①")
    doc["gaps"][1].update(NOTE, session=old.b)
    old.write("old.json", doc)
    r = old.run("misconceptions", "--work", old.path, "--notes", old.p("old.json"))
    out = json.loads(r.stdout)
    assert out["stored"] == 1 and out["ok"] is False
    assert out["refused"] == [
        {"why": "the session and item are not among its candidates", "entries": [2]}
    ]
    assert not re.search(
        r"G0\d{3}|[A-Z]+-\d\d", json.dumps({k: v for k, v in out.items() if k != "files"})
    )
    st = old.read_json("publish", "data", "state.json")
    page = old.read_json("publish", "data", "page.json")
    assert [e["topic"] for e in page["misconceptions"]] == [OTHER]
    assert page["misconceptions"][0]["point"] == "①"
    assert sum("origin" in g for g in st["gaps"] + st["resolved"]) == 1
    # listed again, only what is still without a note; blank entries store nothing
    out, doc = listed(old)
    assert out["to_note"] == 1
    gen = st["gen"]
    blank = old.run_json("misconceptions", "--work", old.path, "--notes", old.p("old.json"))
    assert blank == {"ok": True, "stored": 0, "left_blank": 1}
    assert old.read_json("publish", "data", "state.json")["gen"] == gen


def test_a_hidden_retest_is_no_candidate_and_nothing_says_so(old):
    st = old.read_ledger()
    st["sessions"][0]["items"][0]["pair"] = {"of": "S0000.1"}
    old.write_ledger(st)
    old.open(today="2026-12-01")
    out, doc = listed(old)
    assert out["to_note"] == 1 and out["without_a_match"] == 1
    assert set(out) == {
        "ok",
        "file",
        "to_note",
        "sure",
        "without_a_match",
        "sessions_not_read",
    }
    said = [doc["how"]] + [{k: v for k, v in g.items() if k != "candidates"} for g in doc["gaps"]]
    assert not re.search("hidden|pair", json.dumps(said))


def odd(old, **changes):
    """The first old gap of the store with `changes`, and what the list then says of it."""
    st = old.read_ledger()
    g = next(x for x in st["gaps"] if x["topic"] == OTHER)
    g.update(changes)
    old.write_ledger(st)
    old.open(today="2026-12-01")
    out, doc = listed(old)
    return [x["topic"] for x in doc["gaps"]], out


@pytest.mark.parametrize(
    "changes",
    [
        {"source": ["self"]},
        {"source": ["graded"], "gap": "A flashcard on this topic failed 5 times in review"},
        {"origin": {"session": "S0001", "item": "Q2", "overruled": True}},
    ],
)
def test_a_gap_that_may_have_no_note_is_not_listed_and_not_counted(old, changes):
    topics, out = odd(old, **changes)
    assert OTHER not in topics and out["without_a_match"] == 0 and out["to_note"] == 1


def test_a_gap_the_learner_closed_or_an_item_they_won_is_not_listed(old):
    st = old.read_ledger()
    st["resolved"][0]["closed_by"] = "learner"
    st["sessions"][0]["grade_changes"] = [
        {
            "item": "Q2",
            "topic": OTHER,
            "from": 2,
            "to": 4,
            "outcome": "learner_right",
            "fault": "claim",
        }
    ]
    old.write_ledger(st)
    old.open(today="2026-12-01")
    out, doc = listed(old)
    assert doc["gaps"] == [] and out["without_a_match"] == 1


def test_a_round_whose_document_lives_elsewhere_is_no_candidate(old):
    page = old.read_json("store", "data", "page.json")
    page["sessions"] = [{"id": old.a, "date": cme.iso(D1), "url": "https://example.org/x"}]
    old.write("store/data/page.json", page)
    out, doc = listed(old)
    assert doc["gaps"] == [] and out["without_a_match"] == 2


def test_a_note_from_a_round_that_was_not_read_or_an_item_already_used_is_refused(old):
    _, doc = listed(old)
    for g in doc["gaps"]:
        g.update(NOTE)
    st = old.read_ledger()
    twin = dict(next(g for g in st["gaps"] if g["topic"] == OTHER), id="G0091")
    st["resolved"].append(dict(twin, resolved=twin["date"]))
    old.write_ledger(st)
    old.open(today="2026-12-01")
    first = next(g for g in doc["gaps"] if g["topic"] == OTHER)
    old.write("old.json", dict(doc, gaps=[first, dict(first, gap="G0091")]))
    r = old.run("misconceptions", "--work", old.path, "--notes", old.p("old.json"))
    assert json.loads(r.stdout)["refused"] == [
        {"why": "another gap has a note from that item already", "entries": [2]}
    ]
    old.forget_job()
    os.remove(old.store("data", "sessions", "%s.json" % old.a))
    old.open(today="2026-12-01")
    old.write("old.json", dict(doc, gaps=[first]))
    r = old.run("misconceptions", "--work", old.path, "--notes", old.p("old.json"), ok=False)
    assert "was not read" in r.stdout and json.loads(r.stdout)["stored"] == 0
