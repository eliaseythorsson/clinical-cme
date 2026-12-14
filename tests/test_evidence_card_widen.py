# SPDX-License-Identifier: MIT
"""Issue #364 (follows #339): a pair whose answer found no governing row, or says in its note
that part of the answer is not among its candidates, is asked again with its candidates
widened: the rest of the point's own match over the whole guideline, and the rows offered to
the other points of its sub-topic that cite the same guideline. Other pairs keep theirs. Every
text here is generated; none is a guideline's."""

import copy

import pytest

from test_evidence import ei
from test_evidence_card_recall import (  # noqa: F401 - `db` is the fixture
    BLUEPRINT,
    COUNTS,
    DIARY,
    GZ,
    REPAIR,
    TAG,
    db,
    row_id,
    sha_of,
)

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")


def own(db, candidates=8, blueprint=BLUEPRINT):
    """{point: card} of each pair's own candidates (no answer: as `card-todo` first asks)."""
    lines, _ = ei.build_cards(db, blueprint, "2032-01-02", candidates=candidates)
    return {c["point"]: c for c in lines[1:]}


def todo(db, answers, candidates=8, blueprint=BLUEPRINT):
    got = ei.card_todo(db, blueprint, answers, candidates)
    return {t["point"]: t for t in got}


def said(key, point, *keep, note=""):
    return {
        "key": key,
        "subtopic": "GIZ-01a",
        "point": point,
        "tag": TAG,
        "keep": [{"row": r, "paraphrase": p} for r, p in keep],
        "note": note,
    }


def texts(rows):
    return [r["text"] for r in rows]


def ids(rows):
    """The ids of a pair's candidates (`row`) or of a card's rows (`id`, issue #369)."""
    return [r.get("row") or r["id"] for r in rows]


def test_an_answer_wants_more_when_it_kept_none_or_its_note_says_part_is_not_there():
    wants = ei.card_answer_wants
    assert wants({"keep": [], "note": ""})
    kept = {"keep": [{"row": "x", "paraphrase": "Zap."}]}
    assert not wants(dict(kept, note=""))
    assert not wants(dict(kept, note="row 3 looks cut off"))
    assert not wants(dict(kept, note="the row for children is the neighbouring population"))
    for note in (
        "the row that answers this is probably elsewhere in the guideline",
        "the point asks two things; only the first is here",
        "first part only; the dose row is not among the candidates",
        "no candidate gives an interval for repeat counts",
        "the sprocket row is among the next point's candidates",
        "no sprocket score among the candidates",
        "the first kept row is cut; its other regimen is not fully present",
    ):
        assert wants(dict(kept, note=note)), note


def test_a_none_widens_the_pairs_candidates_with_its_own_match_and_its_neighbours(db):
    first = own(db)
    repair = first[2]
    assert texts(repair["rows"]) == [REPAIR]  # the only row holding "flange" or "repair"
    answers = {repair["key"]: said(repair["key"], 2)}
    asked = todo(db, answers)
    wider = asked[2]["candidates"]
    # its own first, then the rows offered to points 1 and 3 of the sub-topic
    assert wider[0]["row"] == repair["rows"][0]["id"]
    added = set(ids(wider[1:]))
    assert {row_id(db, t) for t in (GZ, COUNTS, DIARY)} <= added
    assert 1 < len(wider) <= len(repair["rows"]) + ei.CARD_WIDEN
    assert asked[2]["key"] != repair["key"]
    # the other pairs are not answered: asked with their own candidates, not widened
    for n in (1, 3):
        assert [c["row"] for c in asked[n]["candidates"]] == [r["id"] for r in first[n]["rows"]]
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    assert report["pass"]["reopened"] == 1 and report["pass"]["emptied"] == 0
    assert all(c["point"] != 2 for c in lines[1:])  # meanwhile its "none" stands: no card


def test_the_answer_to_the_wider_candidates_stands_and_is_not_asked_again(db):
    repair = own(db)[2]
    answers = {repair["key"]: said(repair["key"], 2)}
    wider = todo(db, answers)[2]
    gz = row_id(db, GZ)
    assert gz in ids(wider["candidates"])
    answers[wider["key"]] = said(wider["key"], 2, (gz, "Zap them."))
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 2)
    assert card["chosen_by"] == "model" and "awaiting" not in card
    assert [(r["text"], r["paraphrase"]) for r in card["rows"]] == [(GZ, "Zap them.")]
    assert report["pass"]["widened"] == 1 and report["pass"]["reopened"] == 0
    assert report["pass"]["pruned"] == len(wider["candidates"]) - 1
    assert 2 not in todo(db, answers)
    # a "none" to the wider candidates stands too: it is not widened again
    answers[wider["key"]] = said(wider["key"], 2)
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    assert report["pass"]["emptied"] == 1 and report["pass"]["widened"] == 1
    assert all(c["point"] != 2 for c in lines[1:]) and 2 not in todo(db, answers)


def test_a_partial_answer_is_carried_while_its_pair_is_asked_again(db):
    gz = own(db)[1]
    first = gz["rows"][0]["id"]
    answers = {
        gz["key"]: said(gz["key"], 1, (first, "Zap them."), note="the dose is probably elsewhere")
    }
    answers[gz["key"]]["keep"][0]["row_sha"] = sha_of(db, first)  # as card-todo gave it
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert card["awaiting"] is True and [r["id"] for r in card["rows"]] == [first]
    assert report["pass"]["reopened"] == 1 and report["pass"]["carried"] == 1
    assert ids(todo(db, answers)[1]["candidates"])[:1] == [first]
    # a note that does not say part is missing: the answer stands as it is
    answers[gz["key"]]["note"] = "row 3 looks cut off"
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    assert report["pass"]["kept"] == 1 and report["pass"]["reopened"] == 0
    assert 1 not in todo(db, answers)


def test_the_wider_match_reaches_past_the_first_candidates_and_nothing_to_add_leaves_it(db):
    # one candidate a pair: widening brings in the rest of the point's own match
    one = own(db, 1)[1]
    assert texts(one["rows"]) == [GZ]
    answers = {one["key"]: said(one["key"], 1)}
    wider = ids(todo(db, answers, 1)[1]["candidates"])
    assert wider[0] == row_id(db, GZ) and {row_id(db, COUNTS), row_id(db, DIARY)} <= set(wider[1:])
    # a point alone in its sub-topic whose match holds one row: nothing to add, "none" stands
    alone = copy.deepcopy(BLUEPRINT)
    sub = alone["GIZ"]["subtopics"]["GIZ-01"]["GIZ-01a"]
    sub["points"] = sub["points"][1:2]
    repair = own(db, blueprint=alone)[1]
    answers = {repair["key"]: dict(said(repair["key"], 1))}
    lines, report = ei.build_cards(db, alone, "2032-01-02", 3, 8, answers)
    assert report["pass"]["emptied"] == 1 and report["pass"]["reopened"] == 0
    assert todo(db, answers, blueprint=alone) == {}


# rows of one recommendation table and one outside it: the table's last row answers the point
# but holds none of its words ("sprocket", "dose")
TABLE = "Recommendation Table 4 - Sprockets"
BESIDE = [
    ("Sprocket dose is set by weight.", TABLE, 9),
    ("Widget loss is checked at each visit.", TABLE, 9),
    ("Twice daily for those under fifty kilos.", TABLE, 9),
    ("Gadget leaflets are given at discharge.", "Discharge", 12),
]


def beside_db(tmp_path):
    doc = {"tag": TAG, "file": TAG + ".pdf", "passages": 1, "sha": "e" * 16}
    parsed = [
        {"page": p, "text": t, "section": s, "strength": "strong", "level": "B"}
        for t, s, p in BESIDE
    ]
    recs = ei.rows_module().row_lines(0, doc["sha"], parsed, "graded")
    doc["rows"], doc["rows_family"] = len(recs), "graded"
    path = str(tmp_path / "beside.db")
    header = ei.header_of("personal", "2032-01-01", [doc])
    ei.write_db(path, header, [[0, "p. 9", "Text."]] + recs)
    return path


def test_the_rows_beside_a_kept_row_under_its_heading_join_and_others_do_not(tmp_path):
    path = beside_db(tmp_path)
    alone = copy.deepcopy(BLUEPRINT)
    alone["GIZ"]["subtopics"]["GIZ-01"]["GIZ-01a"]["points"] = [
        "Which sprocket dose to give [%s]" % TAG
    ]
    base = own(path, blueprint=alone)[1]
    assert texts(base["rows"]) == [BESIDE[0][0]]
    kept = base["rows"][0]
    answers = {base["key"]: said(base["key"], 1, (kept["id"], "Dose by weight."), note="only part")}
    answers[base["key"]]["keep"][0]["row_sha"] = ei.rows_module().wording_sha(kept["text"])
    wider = todo(path, answers, blueprint=alone)[1]["candidates"]
    assert ids(wider)[0] == kept["id"]
    added = {row_id(path, t) for t, _, _ in BESIDE[1:3]}
    assert set(ids(wider[1:])) == added  # the table's other rows; not the discharge row


def test_a_wider_answer_stands_when_its_wider_candidates_change_until_asked_again(db):
    # the wider candidates hold the neighbours' rows: a point added beside it changes them
    repair = own(db)[2]
    answers = {repair["key"]: said(repair["key"], 2)}
    wider = todo(db, answers)[2]
    gz = row_id(db, GZ)
    answers[wider["key"]] = said(wider["key"], 2, (gz, "Zap them."))
    answers[wider["key"]]["keep"][0]["row_sha"] = sha_of(db, gz)
    more = copy.deepcopy(BLUEPRINT)
    more["GIZ"]["subtopics"]["GIZ-01"]["GIZ-01a"]["points"].append(
        "Whether widget clinics keep a register [%s]" % TAG
    )
    again = todo(db, answers, blueprint=more)[2]
    assert again["key"] != wider["key"] and gz in ids(again["candidates"])
    # meanwhile the wider answer's card stands, awaiting; not the earlier "none"
    lines, report = ei.build_cards(db, more, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 2)
    assert card["awaiting"] is True and ids(card["rows"]) == [gz]
    assert report["pass"]["reopened"] == 1 and report["pass"]["carried"] == 1
    # answered again, keeping fewer: it stands, and the pair is not asked again
    answers[again["key"]] = said(again["key"], 2)
    lines, report = ei.build_cards(db, more, "2032-01-02", 3, 8, answers)
    assert report["pass"]["widened"] == 1 and report["pass"]["emptied"] == 1
    assert 2 not in todo(db, answers, blueprint=more)
    assert all(c["point"] != 2 for c in lines[1:])


def test_a_later_correction_of_the_own_candidates_is_carried_and_asks_the_wider_ones_again(db):
    # issue #448: a line written later for the pair's own candidates (a correction, as
    # docs/card-pass.md's step 4 writes it) whose note still wants more widens the pair again;
    # the older answer to the wider candidates was to an earlier question and does not stand
    repair = own(db)[2]
    answers = {repair["key"]: said(repair["key"], 2)}
    wider = todo(db, answers)[2]
    gz, mine = row_id(db, GZ), repair["rows"][0]["id"]
    answers[wider["key"]] = said(wider["key"], 2, (gz, "Zap them."))
    lines, _ = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    assert ids(next(c for c in lines[1:] if c["point"] == 2)["rows"]) == [gz]
    fix = said(repair["key"], 2, (mine, "Mend the flange."), note="the rest is not among them")
    fix["keep"][0]["row_sha"] = sha_of(db, mine)
    answers.pop(repair["key"])  # a later line for a key stands last (read_card_answers)
    answers[repair["key"]] = fix
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 2)
    assert card["awaiting"] is True
    assert [(r["id"], r["paraphrase"]) for r in card["rows"]] == [(mine, "Mend the flange.")]
    assert report["pass"]["reopened"] == 1 and report["pass"]["widened"] == 0
    again = todo(db, answers)[2]
    assert again["key"] == wider["key"] and {mine, gz} <= set(ids(again["candidates"]))
    # answered after the correction: that answer stands, and the pair is not asked again
    answers.pop(wider["key"])
    answers[wider["key"]] = said(wider["key"], 2, (mine, "Mend it."), (gz, "Zap them."))
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 2)
    assert "awaiting" not in card and ids(card["rows"]) == [mine, gz]
    assert report["pass"]["widened"] == 1 and 2 not in todo(db, answers)
