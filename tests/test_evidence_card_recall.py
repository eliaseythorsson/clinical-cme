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
    recs = ei.rows_module().row_lines(0, doc["sha"], parsed, "graded")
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
        old: {"key": old, "keep": [{"row": gz["rows"][0]["id"], "paraphrase": "Zap them."}]},
        repair["key"]: {"key": repair["key"], "keep": [], "note": "none"},
    }
    todo = {t["key"]: t for t in ei.card_todo(db, BLUEPRINT, answers)}
    assert gz["key"] in todo and repair["key"] not in todo
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    assert report["pass"]["kept"] == 0
    assert all(c["point"] != 2 for c in lines[1:])  # its answer stands: no card
    # its "none" asks it again with candidates widened (issue #364): its own stay first
    assert report["pass"]["reopened"] == 1
    wider = next(t for t in todo.values() if t["point"] == 2)["candidates"]
    assert [c["row"] for c in wider[: len(repair["rows"])]] == [r["id"] for r in repair["rows"]]
    assert len(wider) > len(repair["rows"])


def test_a_database_built_before_the_written_out_wording_is_matched_by_text_and_section(tmp_path):
    path = str(tmp_path / "old.db")
    db = sqlite3.connect(path)
    db.executescript(  # DB_VERSION 2: its columns are known from its version (issue #369)
        "create table meta(key text primary key, value text);"
        "insert into meta values('v', '2');"
        "create table documents(id integer primary key, json text);"
        "create table rows(id text, doc integer, page integer, number text, section text,"
        " text text, strength text, level text, family text, source text, confirmed integer);"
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
                    ("id", "text"),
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
    answers = {old: {"key": old, "keep": [{"row": before[0]["id"], "paraphrase": "Zap  them."}]}}
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert card["chosen_by"] == "model" and card["awaiting"] is True
    assert [(r["id"], r["paraphrase"]) for r in card["rows"]] == [(before[0]["id"], "Zap them.")]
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


# ---------------------------------------------------------------- kept rows stay candidates
# The owner's decision of 2026-12-11 (#339): a row an earlier answer kept for a pair stays among
# its candidates, so asking it again can keep it; the pair's key changes once.

CLINICS = ROWS[4][0]  # "Widget clinics meet every month.": none of point 1's words


def row_id(path, text):
    db = sqlite3.connect(path)
    try:
        return db.execute("select id from rows where text = ?", (text,)).fetchone()[0]
    finally:
        db.close()


def sha_of(path, row):
    """The `row_sha` card-todo gives a row, from its wording in the database now."""
    db = sqlite3.connect(path)
    try:
        return ei.rows_module().wording_sha(
            db.execute("select text from rows where id = ?", (row,)).fetchone()[0]
        )
    finally:
        db.close()


def named(key, point, *keep):
    """An answer line as the brief now asks for it: it names its pair, and each kept row its
    `row_sha` (where the tuple gives one)."""
    return {
        "key": key,
        "subtopic": "GIZ-01a",
        "point": point,
        "tag": TAG,
        "keep": [dict(zip(("row", "paraphrase", "row_sha"), k)) for k in keep],
        "note": "",
    }


def todo_of(db, answers, candidates=8):
    return {t["point"]: t for t in ei.card_todo(db, BLUEPRINT, answers, candidates)}


def test_a_row_an_earlier_answer_kept_joins_the_pairs_candidates_and_its_key_changes_once(db):
    clinics, base = row_id(db, CLINICS), candidates(db, 1)
    assert clinics not in {r["id"] for r in base["rows"]}  # the match does not find it
    # an answer that names its pair, under a key its candidates no longer have
    sha = sha_of(db, clinics)
    answers = {
        "feedfeedfeedfeed": named("feedfeedfeedfeed", 1, (clinics, "Monthly  clinics.", sha))
    }
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert card["awaiting"] is True and card["chosen_by"] == "model"
    assert [(r["id"], r["paraphrase"]) for r in card["rows"]] == [(clinics, "Monthly clinics.")]
    assert report["pass"]["carried"] == 1
    asked = todo_of(db, answers)[1]
    ids = [r["row"] for r in asked["candidates"]]
    assert ids == [r["id"] for r in base["rows"]] + [clinics]  # after the pair's own
    assert asked["key"] != base["key"]
    # the answer to those candidates stands, may keep the joined row, and is not asked again
    new = asked["key"]
    answers[new] = named(new, 1, (clinics, "Clinics monthly."), (ids[0], "Zap them."))
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert "awaiting" not in card and [r["id"] for r in card["rows"]] == [clinics, ids[0]]
    assert report["pass"]["kept"] == 1 and report["pass"]["carried"] == 0
    assert report["pass"]["pruned"] == len(ids) - 2
    assert 1 not in todo_of(db, answers)
    # still so when the answer kept fewer than the earlier one: no key change again
    answers[new] = named(new, 1, (ids[0], "Zap them."))
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert [r["id"] for r in card["rows"]] == [ids[0]] and report["pass"]["kept"] == 1
    assert 1 not in todo_of(db, answers)


def test_a_kept_row_already_a_candidate_leaves_the_key_as_it_is(db):
    base = candidates(db, 1)
    first = base["rows"][0]["id"]
    answers = {"feedfeedfeedfeed": named("feedfeedfeedfeed", 1, (first, "Zap them."))}
    assert todo_of(db, answers)[1]["key"] == base["key"]
    answers[base["key"]] = named(base["key"], 1, (first, "Zap."))
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    assert report["pass"]["kept"] == 1 and 1 not in todo_of(db, answers)


def test_a_kept_row_the_guideline_no_longer_has_is_not_joined(db):
    base = candidates(db, 1)
    gone = named("feedfeedfeedfeed", 1, ("dddddddddddddddd:t0000000000", "Gone."))
    answers = {gone["key"]: gone}
    assert todo_of(db, answers)[1]["key"] == base["key"]
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    assert report["pass"]["carried"] == 0 and report["pass"]["waiting"] == 3
    # one of two kept rows still there: that one is carried, and joined
    clinics = row_id(db, CLINICS)
    gone["keep"].append({"row": clinics, "paraphrase": "Monthly.", "row_sha": sha_of(db, clinics)})
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert [r["id"] for r in card["rows"]] == [clinics] and card["awaiting"] is True
    assert todo_of(db, answers)[1]["candidates"][-1]["row"] == clinics


def test_a_first_pass_answer_that_names_no_pair_is_found_by_its_old_key_and_its_rows_join(db):
    # one candidate a pair: the row #310's rank found second is no longer among them
    base = todo_of(db, {}, 1)[1]
    text = BLUEPRINT["GIZ"]["subtopics"]["GIZ-01"]["GIZ-01a"]["points"][0]
    conn = sqlite3.connect(db)
    try:
        found = ei.card_rows(conn, [0], list(ei.point_words(text)), 3, 0)
        before = [
            dict(
                zip(
                    ("id", "text"),
                    conn.execute("select id, text from rows where rowid = ?", (r,)).fetchone(),
                )
            )
            for r, _, _ in found
        ]
    finally:
        conn.close()
    old = ei.card_key(text, TAG, before)
    dropped = next(r["id"] for r in before if r["id"] not in {c["row"] for c in base["candidates"]})
    answers = {old: {"key": old, "keep": [{"row": dropped, "paraphrase": "Keep a diary."}]}}
    asked = todo_of(db, {old: dict(answers[old], keep=[])}, 1)[1]  # one that kept none: as is
    assert [r["row"] for r in asked["candidates"]] == [base["candidates"][0]["row"]]
    # its kept row joins: the candidates are then the ones it was asked with, so it stands
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 1, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert "awaiting" not in card and [r["id"] for r in card["rows"]] == [dropped]
    assert report["pass"]["kept"] == 1 and report["pass"]["pruned"] == 1
    assert 1 not in todo_of(db, answers, 1)


def test_answer_lines_old_and_new_are_read_and_the_latest_line_comes_last(tmp_path):
    path = tmp_path / "answers.jsonl"
    lines = [
        {"key": "a" * 16, "keep": []},  # the first pass's: its key alone
        named("b" * 16, 2),
        dict(named("c" * 16, 3), point=True),  # not a point: read, but names no pair
        {"key": "a" * 16, "keep": [], "note": "again"},
    ]
    path.write_text("".join(json.dumps(x) + "\n" for x in lines))
    answers, problems = ei.rows_module().read_card_answers(str(path))
    assert problems == [] and list(answers) == ["b" * 16, "c" * 16, "a" * 16]
    assert answers["a" * 16]["note"] == "again"
    assert ei.answer_pair(answers["a" * 16]) is None and ei.answer_pair(answers["c" * 16]) is None
    assert ei.answers_by_pair(answers) == {("GIZ-01a", 2, ei.tag_key(TAG)): [answers["b" * 16]]}


def test_a_carried_card_leaves_out_a_kept_row_whose_wording_changed_since_its_answer(db):
    # an answer that names its pair is found by the pair, not by its candidates' wording: a kept
    # row read again since (its row_sha no longer the copied one) keeps no stale paraphrase
    clinics, base = row_id(db, CLINICS), candidates(db, 1)
    first = base["rows"][0]["id"]
    stale = named(
        "feedfeedfeedfeed",
        1,
        (clinics, "Monthly clinics.", "000000000000"),
        (first, "Zap them.", sha_of(db, first)),
    )
    answers = {stale["key"]: stale}
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert card["awaiting"] is True and [r["id"] for r in card["rows"]] == [first]
    assert report["pass"]["carried"] == 1
    # the row still joins the candidates, so asking the pair again can keep it
    assert todo_of(db, answers)[1]["candidates"][-1]["row"] == clinics
    # none left (or no row_sha copied at all): the rank's rows, as without the answer
    stale["keep"] = [{"row": clinics, "paraphrase": "Monthly clinics."}]
    lines, report = ei.build_cards(db, BLUEPRINT, "2032-01-02", 3, 8, answers)
    card = next(c for c in lines[1:] if c["point"] == 1)
    assert "awaiting" not in card and "chosen_by" not in card
    assert all("paraphrase" not in r for r in card["rows"])
    assert report["pass"]["carried"] == 0 and report["pass"]["waiting"] == 3


def test_card_todo_names_each_candidates_wording_by_its_row_sha(db):
    asked = todo_of(db, {})[1]
    assert all(c["row_sha"] == sha_of(db, c["row"]) for c in asked["candidates"])
    assert all(len(c["row_sha"]) == 12 for c in asked["candidates"])
