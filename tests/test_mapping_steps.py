"""Applying a blueprint mapping in the cases the mapping tests do not reach (issue #165): written
before apply_mapping was broken into named steps, so that each step keeps what the whole did."""

import copy

import pytest

import examples
from examples import cme, maintain
from test_two_level import DAY, two_level


def ledger():
    st = examples.load_ledger("mid_curriculum")
    st["blueprint"] = two_level()
    return st


def mapping(items=(), gaps=(), topics=()):
    return {
        "items": list(items),
        "gaps": list(gaps),
        "topics": list(topics),
        "name": "t",
        "text": "x",
    }


def session(st, sid):
    return next(s for s in st["sessions"] if s["id"] == sid)


def test_every_problem_is_named_before_anything_changes():
    st = ledger()
    cme.number_gaps(st)  # the one change made before the mapping is read: gaps named by id
    before = copy.deepcopy(st)
    item = {"session": "S0001", "type": "mcq", "topic": "GEN-01", "to": "GI-02a"}
    m = mapping(
        items=[
            dict(item, stem="no such words"),
            dict(item, n=5),
            dict(item, n="x"),
            item,
            dict(item),
        ],
        gaps=[
            {"topic": "ENDO-06", "to": "NOPE-01"},
            {"topic": "ENDO-06", "to": "ENDO-06a"},
            {"gap": "ENDO-06", "to": "ENDO-06b"},
        ],
        topics=[{"topic": "NOPE-09", "to": "GI-02"}, {"to": "GI-02"}],
    )
    with pytest.raises(maintain.cme.CmeError) as e:
        maintain.apply_mapping(st, m, DAY)
    msg = str(e.value)
    for part in (
        "items[1] (S0001 mcq GEN-01): no such item",
        "items[2] (S0001 mcq GEN-01): no such item",
        "items[3] (S0001 mcq GEN-01): no such item",
        "items[5] (S0001 mcq GEN-01): the same item as items[4]",
        "gaps[1] (ENDO-06): 'to' NOPE-01 is neither a sub-topic nor a topic",
        "gaps[3] (ENDO-06): that gap is mapped twice",
        "topics[1] (NOPE-09): no topic NOPE-09 in the ledger",
        "topics[2] (None): no topic None in the ledger",
        "Nothing was changed",
    ):
        assert part in msg, part
    assert st == before


def test_several_items_on_one_topic_are_told_apart_by_stem_words_or_by_number():
    st = ledger()
    s = session(st, "S0001")
    s["items"].append(dict(s["items"][2], stem="Second stem on the same topic"))
    s["items"][2]["stem"] = "First stem"
    item = {"session": "S0001", "type": "mcq", "topic": "GEN-01"}
    with pytest.raises(maintain.cme.CmeError, match='2 items match: add "stem"'):
        maintain.apply_mapping(copy.deepcopy(st), mapping(items=[dict(item, to="GI-02a")]), DAY)
    out = maintain.apply_mapping(
        st,
        mapping(items=[dict(item, stem="SECOND stem", to="GI-02a"), dict(item, n=1, to="GI-02b")]),
        DAY,
    )
    assert [(x["topic"], x["subtopic"]) for x in out["items"]] == [
        ("GI-02", "GI-02a"),
        ("GI-02", "GI-02b"),
    ]
    assert s["items"][-1]["subtopic"] == "GI-02a" and s["items"][2]["subtopic"] == "GI-02b"
    assert s["items"][2]["recorded_under"] == "GEN-01"


def test_a_retired_topic_takes_its_positions_and_its_record_to_the_topic_it_folds_into():
    st = ledger()
    st["positions"] = [{"id": "P0001", "topic": "NEURO-03", "point": "p", "text": "t"}]
    rec = dict(st["topics"]["NEURO-03"])
    assert "NEURO-01" not in st["topics"]
    out = maintain.apply_mapping(st, mapping(topics=[{"topic": "NEURO-03", "to": "NEURO-01"}]), DAY)
    assert out["retired"] == [{"topic": "NEURO-03", "into": "NEURO-01"}]
    assert st["positions"][0]["topic"] == "NEURO-01"
    assert "NEURO-03" not in st["topics"]
    assert st["topics"]["NEURO-01"]["mastery"] == rec["mastery"]
    assert st["topics"]["NEURO-01"]["domain"] == "NEURO"
    assert all(
        it["topic"] != "NEURO-03" for s in st["sessions"] + st["previous"] for it in s["items"]
    )


def test_a_gap_mapped_to_a_topic_alone_drops_its_sub_topic_only_when_it_moves():
    st = ledger()
    cme.number_gaps(st)
    st["gaps"][0]["subtopic"] = "ENDO-06a"
    st["gaps"].append(
        {"id": "G0099", "topic": "GI-02", "gap": "g", "subtopic": "GI-02a", "date": "2026-10-20"}
    )
    out = maintain.apply_mapping(
        st,
        mapping(gaps=[{"topic": "ENDO-06", "to": "ENDO-06"}, {"gap": "G0099", "to": "CARD-05"}]),
        DAY,
    )
    endo = next(g for g in st["gaps"] if g["topic"] == "ENDO-06")
    card = next(g for g in st["gaps"] if g["id"] == "G0099")
    assert endo["subtopic"] == "ENDO-06a" and "recorded_under" not in endo
    assert "subtopic" not in card and card["recorded_under"] == "GI-02"
    assert [(g["from"], g["topic"], g["subtopic"]) for g in out["gaps"]] == [
        ("ENDO-06", "ENDO-06", None),
        ("GI-02", "CARD-05", None),
    ]


def test_items_without_a_score_make_no_record_and_a_session_without_reasons_is_kept():
    st = ledger()
    s = session(st, "S0001")
    s["why"] = None
    s["items"][2]["mastery"] = None
    out = maintain.apply_mapping(
        st,
        mapping(items=[{"session": "S0001", "type": "mcq", "topic": "GEN-01", "to": "GI-03"}]),
        DAY,
    )
    assert out["new_records"] == [] and "GI-03" not in st["topics"]
    assert s["why"] is None and "GI-03" in s["topics"]


def test_an_open_gap_on_a_topic_without_a_record_gets_one():
    st = ledger()
    st["gaps"].append({"topic": "GI-05", "gap": "g", "date": "2026-10-20"})
    maintain.apply_mapping(st, mapping(gaps=[{"topic": "ENDO-06", "to": "ENDO-06a"}]), DAY)
    assert "GI-05" in st["topics"] and st["topics"]["GI-05"]["domain"] == "GI"
