# SPDX-License-Identifier: MIT
"""Issue #339 (follows #310): the card pass's candidates are matched over more of each row (the
`expanded` wording, the table's `context`, the section's heading), and the rows holding one of
the point's words fill the pool after those holding two, so that a governing row the word rank
missed is shown to the model. A pair whose candidates change is asked again; one whose
candidates are the same keeps its answer. Every text here is generated; none is a guideline's."""

import json
import sqlite3

import pytest

from test_evidence import ei

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

TAG = "WS gizmos 2032"
# (text, section, context, expanded): "widget" is in every row, the guideline's subject
ROWS = [
    (
        "Offer GZ to sprocket carriers with widget loss.",
        "Recommendations for sprockets",
        None,
        "Offer gizmo zapping (GZ) to sprocket carriers with widget loss.",
    ),
    ("Do not offer repair to widget holders.", "Recommendations", "Flange failure", None),
    ("Widget counts are repeated after zapping.", None, None, None),
    ("Sprocket carriers keep a widget diary.", None, None, None),
    ("Widget clinics meet every month.", None, None, None),
    ("Widget clinics keep a register.", None, None, None),
    ("Widget leaflets are given to all.", None, None, None),
    ("Widget records are kept for a year.", None, None, None),
]
GZ, REPAIR, COUNTS, DIARY = (r[0] for r in ROWS[:4])
BLUEPRINT = {
    "GIZ": {
        "name": "Gizmos",
        "weight": 1.0,
        "topics": {"GIZ-01": "Gizmos"},
        "subtopics": {
            "GIZ-01": {
                "GIZ-01a": {
                    "label": "Zapping",
                    "points": [
                        "Whether gizmo zapping suits a sprocket carrier [%s]" % TAG,
                        "Flange repair or none [%s]" % TAG,
                        "Whether a diary helps [%s]" % TAG,
                    ],
                }
            }
        },
    }
}


def lines_of():
    doc = {"tag": TAG, "file": TAG + ".pdf", "passages": 1, "sha": "d" * 16}
    parsed = [
        {"page": n + 1, "text": t, "section": s, "strength": "strong", "level": "B"}
        for n, (t, s, _, _) in enumerate(ROWS)
    ]
    recs = ei.row_lines(0, doc["sha"], parsed, "graded")
    for line, (_, _, context, expanded) in zip(recs, ROWS):
        if context:
            line[3]["context"] = context
        if expanded:
            line[3]["expanded"] = expanded
    doc["rows"], doc["rows_family"] = len(recs), "graded"
    return ei.header_of("personal", "2032-01-01", [doc]), [[0, "p. 1", "Text."]] + recs


@pytest.fixture
def db(tmp_path):
    header, lines = lines_of()
    path = str(tmp_path / "library.db")
    ei.write_db(path, header, lines)
    return path


def candidates(db, point):
    lines, _ = ei.build_cards(db, BLUEPRINT, "2032-01-02", candidates=8)
    return next(c for c in lines[1:] if c["point"] == point)


def texts(card):
    return [r["text"] for r in card["rows"]]


def test_the_written_out_wording_and_the_tables_context_are_matched(db):
    # "gizmo zapping" is only in the expanded wording: the rank by text alone misses the row
    assert ei.build_cards(db, BLUEPRINT, "2032-01-02")[0][1]["rows"][0]["text"] != GZ
    card = candidates(db, 1)
    assert texts(card)[0] == GZ
    assert sorted(card["rows"][0]["matched"]) == ["carrier", "gizmo", "sprocket", "zapping"]
    # "flange" is only in the context the row stands under: it counts, for half
    repair = candidates(db, 2)["rows"][0]
    assert repair["text"] == REPAIR and sorted(repair["matched"]) == ["flange", "repair"]


def test_rows_holding_one_word_fill_the_pool_after_those_holding_two(db):
    card = candidates(db, 1)
    two = [r for r in card["rows"] if len(r["matched"]) >= 2]
    assert texts(card)[: len(two)] == [r["text"] for r in two]  # two words first
    assert set(texts(card)) == {GZ, COUNTS, DIARY}  # "zapping", "sprocket carrier": one each
    ranks = [r["rank"] for r in card["rows"][len(two) :]]
    assert ranks == sorted(ranks, reverse=True)
    lines, _ = ei.build_cards(db, BLUEPRINT, "2032-01-02", candidates=2)
    assert len(next(c for c in lines[1:] if c["point"] == 1)["rows"]) == 2  # up to the most


def test_a_pair_without_an_answer_keeps_the_ranks_card_and_one_word_alone_makes_none(db):
    plain, _ = ei.build_cards(db, BLUEPRINT, "2032-01-02")
    waiting, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, {})
    assert waiting == plain  # no answer yet: the cards as without the pass
    # "a diary helps": one word ("diary"); the pass is shown its row, the rank makes no card
    assert candidates(db, 3)["rows"][0]["text"] == DIARY
    assert all(c["point"] != 3 for c in waiting[1:])
    assert report["pass"]["waiting"] == 3


def test_a_pair_whose_candidates_changed_is_asked_again_one_whose_did_not_keeps_its_answer(db):
    gz, repair = candidates(db, 1), candidates(db, 2)
    point = BLUEPRINT["GIZ"]["subtopics"]["GIZ-01"]["GIZ-01a"]["points"]
    # an answer given to the narrower candidates of before: no longer current
    old = ei.card_key(point[0], TAG, gz["rows"][:1])
    answers = {
        old: {"key": old, "keep": [{"row": gz["rows"][0]["row"], "paraphrase": "Zap them."}]},
        repair["key"]: {"key": repair["key"], "keep": [], "note": "none"},
    }
    todo = {t["key"] for t in ei.card_todo(db, BLUEPRINT, answers)}
    assert gz["key"] in todo and repair["key"] not in todo
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    assert report["pass"]["emptied"] == 1 and report["pass"]["kept"] == 0
    assert all(c["point"] != 2 for c in lines[1:])  # its answer stands: no card


def test_a_database_built_before_the_written_out_wording_is_matched_by_text_and_section(tmp_path):
    path = str(tmp_path / "old.db")
    db = sqlite3.connect(path)
    db.executescript(
        "create table documents(id integer primary key, json text);"
        "create table rows(id text, doc integer, page integer, number text, section text,"
        " text text, strength text, level text, source text, confirmed integer);"
    )
    db.execute("insert into documents values(0, ?)", (json.dumps({"tag": TAG}),))
    for n, (text, section, _, _) in enumerate(ROWS):
        db.execute(
            "insert into rows(rowid, id, doc, page, section, text) values(?, ?, 0, ?, ?, ?)",
            (n + 1, "r%d" % n, n + 1, section, text),
        )
    db.commit()
    words = ei.point_words("Sprocket carriers and their gizmo zapping [X 2032]")
    found = ei.card_candidates(db, [0], words)
    assert {r for r, _, _ in found[:2]} == {1, 4}
    assert "gizmo" not in dict((r, w) for r, _, w in found)[1]  # no written-out wording here
    assert ei.card_candidates(db, [], words) == [] and ei.card_candidates(db, [0], {}) == []
    db.close()


def first_pass_key(path, point):
    """The key a pair had in #310's pass: its candidates were the rows `card_rows` ranks."""
    db = sqlite3.connect(path)
    try:
        text = BLUEPRINT["GIZ"]["subtopics"]["GIZ-01"]["GIZ-01a"]["points"][point - 1]
        found = ei.card_rows(db, [0], list(ei.point_words(text)), 8, 0)
        rows = [
            dict(
                zip(
                    ("row", "text"),
                    db.execute("select id, text from rows where rowid = ?", (r,)).fetchone(),
                )
            )
            for r, _, _ in found
        ]
    finally:
        db.close()
    return text, ei.card_key(text, TAG, rows), rows


def test_until_asked_again_a_pair_keeps_the_card_its_first_answer_made(db):
    text, old, before = first_pass_key(db, 1)
    assert before and old != candidates(db, 1)["key"]  # the wider match changed its candidates
    answers = {old: {"key": old, "keep": [{"row": before[0]["row"], "paraphrase": "Zap  them."}]}}
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert card["chosen_by"] == "model" and card["awaiting"] is True
    assert [(r["row"], r["paraphrase"]) for r in card["rows"]] == [(before[0]["row"], "Zap them.")]
    assert report["pass"]["carried"] == 1 and report["pass"]["waiting"] == 2
    # it is asked again with its new candidates; that answer then stands alone
    todo = {t["point"]: t for t in ei.card_todo(db, BLUEPRINT, answers)}
    new, last = todo[1]["key"], todo[1]["candidates"][-1]["row"]
    answers[new] = {"key": new, "keep": [{"row": last, "paraphrase": "X."}]}
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert "awaiting" not in card and [r["paraphrase"] for r in card["rows"]] == ["X."]
    assert report["pass"]["carried"] == 0 and report["pass"]["kept"] == 1


def test_until_asked_again_a_pair_its_first_answer_emptied_has_no_card(db):
    _, old, _ = first_pass_key(db, 1)
    answers = {old: {"key": old, "keep": [], "note": "none"}}
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    assert all(c["point"] != 1 for c in lines[1:])  # not the rank's rows the model turned down
    assert report["pass"]["carried"] == 1
    assert any(t["point"] == 1 for t in ei.card_todo(db, BLUEPRINT, answers))


def test_without_fts5_the_card_commands_say_so(db, tmp_path, capsys, monkeypatch):
    bp = tmp_path / "bp.json"
    bp.write_text(json.dumps(BLUEPRINT))
    monkeypatch.setattr(ei, "has_fts5", lambda: False)
    for command in ("cards", "card-todo"):
        assert ei.main([command, db, "--blueprint", str(bp)]) == 1
        said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        assert said["ok"] is False and "FTS5" in said["error"]
