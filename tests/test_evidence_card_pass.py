# SPDX-License-Identifier: MIT
"""Issue #310 (part of #250): the card pass. Each pair of decision point and tag is matched to a
wider list of candidate rows, a model keeps only those that govern the point (each with a
one-line paraphrase) or none, and its answers, kept in the library folder, are merged at each
build. Every text here is generated in a guideline's shape; none is a guideline's."""

import json
import os

import pytest

from test_evidence import ei, work  # noqa: F401 - `work` is the fixture the command tests use
from test_evidence_cards import BLUEPRINT, WIDGETS, index
from test_evidence_export import ex, run_export
from test_topic_cards import handed, plan

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

PREGNANCY = WIDGETS[2][0]  # "Do not offer sprocket therapy to widget carriers in pregnancy."
ADULTS = WIDGETS[1][0]  # "Offer sprocket therapy to adults with widget deficiency."
REFER = WIDGETS[5][0]  # "Refer widget carriers with …": one of the point's words (#339)
SAID = "Sprocket treatment is avoided for pregnant people who carry widgets."


@pytest.fixture
def folder(tmp_path):
    """A library folder as the owner keeps it: _index/ with the database, _rows/ for answers."""
    header, lines = index()
    (tmp_path / "_index").mkdir()
    (tmp_path / "_rows").mkdir()
    ei.write_db(str(tmp_path / "_index" / "library.db"), header, lines)
    (tmp_path / "bp.json").write_text(json.dumps(BLUEPRINT))
    return tmp_path


def db_of(folder):
    return str(folder / "_index" / "library.db")


def pairs(folder):
    lines, _ = ei.build_cards(db_of(folder), BLUEPRINT, "2031-01-02", candidates=8)
    return {(c["point"], c["tag"]): c for c in lines[1:]}


def answer(key, *keep, note=""):
    return {"key": key, "keep": [{"row": r, "paraphrase": p} for r, p in keep], "note": note}


def write_answers(folder, *answers):
    path = folder / "_rows" / ei.lf.CARD_ANSWERS
    with open(str(path), "a", encoding="utf-8") as f:
        for a in answers:
            f.write((a if isinstance(a, str) else json.dumps(a)) + "\n")
    return str(path)


def by_text(card):
    return {r["text"]: r for r in card["rows"]}


# ---------------------------------------------------------------- the candidates and the key


def test_the_pass_sees_more_candidates_than_a_card_keeps_and_unanswered_cards_stay_as_before(
    folder,
):
    found = pairs(folder)
    pregnancy = found[(1, "WS widgets 2031")]
    # the rank keeps one row for this point; the pass is shown the row ranked below it too, and
    # after them a row that holds one of the point's words (issue #339)
    assert [r["text"] for r in pregnancy["rows"]] == [PREGNANCY, ADULTS, REFER]
    assert len(pregnancy["key"]) == 16
    before, _ = ei.build_cards(db_of(folder), BLUEPRINT, "2031-01-02")
    after, report = ei.build_cards(db_of(folder), BLUEPRINT, "2031-01-02", 3, 8, {})
    assert after == before  # no answer yet: the cards are the rank's, as without the pass
    assert report["pass"] == dict(dict.fromkeys(ei.CARD_PASS_COUNTS, 0), waiting=3)


def test_a_pair_is_asked_again_when_its_point_or_its_candidates_change(folder):
    rows = pairs(folder)[(1, "WS widgets 2031")]["rows"]
    point = BLUEPRINT["WID"]["subtopics"]["WID-01"]["WID-01a"]["points"][0]
    key = ei.card_key(point, "WS widgets 2031", rows)
    assert key == ei.card_key(point, "WS widgets 2031", list(reversed(rows)))  # any order
    assert key == ei.card_key("  " + point.upper(), "WS  widgets 2031", rows)  # case, spaces
    assert key != ei.card_key(point.replace("pregnancy", "lactation"), "WS widgets 2031", rows)
    assert key != ei.card_key(point, "WS widgets 2032", rows)
    assert key != ei.card_key(point, "WS widgets 2031", rows[:1])  # a candidate fewer
    reworded = [dict(rows[0], text=rows[0]["text"] + " Again.")] + rows[1:]
    assert key != ei.card_key(point, "WS widgets 2031", reworded)  # the same id, new wording


# ---------------------------------------------------------------- the answers merged


def test_a_card_keeps_only_the_rows_the_model_kept_in_its_order_with_its_paraphrase(folder):
    found = pairs(folder)
    pregnancy = by_text(found[(1, "WS widgets 2031")])
    low = found[(2, "WS widgets 2031")]
    answers, problems = ei.rows_module().read_card_answers(
        write_answers(
            folder,
            answer(found[(1, "WS widgets 2031")]["key"], (pregnancy[PREGNANCY]["id"], SAID)),
            answer(low["key"]),  # "none": no candidate governs the point
        )
    )
    assert problems == [] and len(answers) == 2
    lines, report = ei.build_cards(db_of(folder), BLUEPRINT, "2031-01-02", 3, 8, answers)
    cards = {(c["point"], c["tag"]): c for c in lines[1:]}
    card = cards[(1, "WS widgets 2031")]
    assert card["chosen_by"] == "model" and "key" not in card
    assert [(r["text"], r["paraphrase"]) for r in card["rows"]] == [(PREGNANCY, SAID)]
    # "none": no card; the pair is asked again with its candidates widened (issue #364)
    assert (2, "WS widgets 2031") not in cards
    assert "chosen_by" not in cards[(3, "ESC/EACTS Gadget 2030")]  # waiting: the rank's rows
    assert report["pass"] == {
        "kept": 1,
        "rows_kept": 1,
        "pruned": 2,
        "emptied": 0,
        "carried": 1,
        "waiting": 1,
        "faulty": 0,
        "widened": 0,
        "reopened": 1,
    }
    assert report["cards"] == 2 and report["rows"] == 2


def test_the_models_order_is_kept_and_a_later_line_wins(folder):
    card = pairs(folder)[(1, "WS widgets 2031")]
    rows = by_text(card)
    write_answers(folder, answer(card["key"], (rows[PREGNANCY]["id"], SAID)))
    write_answers(
        folder,
        answer(
            card["key"],
            (rows[ADULTS]["id"], "Adults short of widgets get sprocket treatment."),
            (rows[PREGNANCY]["id"], SAID),
        ),
    )
    answers, _ = ei.rows_module().read_card_answers(str(folder / "_rows" / ei.lf.CARD_ANSWERS))
    lines, _ = ei.build_cards(db_of(folder), BLUEPRINT, "2031-01-02", 3, 8, answers)
    kept = next(c for c in lines[1:] if c["point"] == 1)["rows"]
    assert [r["text"] for r in kept] == [ADULTS, PREGNANCY]


def test_a_faulty_answer_is_a_problem_and_its_pair_waits(folder):
    card = pairs(folder)[(1, "WS widgets 2031")]
    rid = card["rows"][0]["id"]
    path = write_answers(
        folder,
        "not json",
        {"keep": []},
        {"key": "a", "keep": "none"},
        answer("b", (rid, "")),
        answer("c", (rid, "Line one.\nLine two.")),
        answer("d", (rid, " ".join(["widget"] * (ei.rows_module().CARD_PARAPHRASE_WORDS + 1)))),
        answer("e", (rid, SAID), (rid, SAID)),
        answer("g", (["not", "an", "id"], SAID)),
        answer("h", (7, SAID)),
        answer(card["key"], ("f" * 16 + ":t000000", SAID)),  # a row not among the candidates
    )
    answers, problems = ei.rows_module().read_card_answers(path)
    assert len(problems) == 9 and list(answers) == [card["key"]]
    assert all("line" in p for p in problems)
    lines, report = ei.build_cards(db_of(folder), BLUEPRINT, "2031-01-02", 3, 8, answers)
    assert report["pass"]["faulty"] == 1 and report["pass"]["waiting"] == 2
    assert all("chosen_by" not in c for c in lines[1:])
    # a faulty answer is asked again by card-todo
    todo = ei.card_todo(db_of(folder), BLUEPRINT, answers)
    assert card["key"] in {t["key"] for t in todo} and len(todo) == 3
    assert ei.rows_module().read_card_answers(str(folder / "none.jsonl")) == ({}, [])


# ---------------------------------------------------------------- the commands


def test_card_todo_lists_the_pairs_without_a_current_answer_in_chunks(folder, capsys):
    db = db_of(folder)
    bp = str(folder / "bp.json")
    assert ei.main(["card-todo", db, "--blueprint", bp]) == 0
    out, err = capsys.readouterr()
    todo = [json.loads(x) for x in out.splitlines()]
    assert len(todo) == 3
    one = next(t for t in todo if t["point"] == 1)
    assert set(one) == {"key", "subtopic", "point", "decision", "tag", "candidates"}
    assert "[" not in one["decision"]  # the point without the tags it cites
    assert [c["text"] for c in one["candidates"]] == [PREGNANCY, ADULTS, REFER]
    assert set(one["candidates"][0]) >= {
        "row",
        "row_sha",
        "page",
        "section",
        "strength",
        "level",
        "text",
    }
    assert all("expanded" not in c for t in todo for c in t["candidates"])
    told = json.loads(err)
    assert told["pairs"] == 3 and told["candidates"] == 6
    assert told["tokens_about"] == told["characters"] // 4 == len(out) // 4
    # a guideline's pairs together
    assert [t["tag"] for t in todo] == sorted((t["tag"] for t in todo), key=ei.tag_key)
    # an answered pair is not asked again; --tag and --chunk
    write_answers(folder, answer(one["key"], (one["candidates"][0]["row"], SAID)))
    assert ei.main(["card-todo", db, "--blueprint", bp, "--tag", "WS widgets 2031"]) == 0
    out, _ = capsys.readouterr()
    assert [json.loads(x)["point"] for x in out.splitlines()] == [2]
    chunks = folder / "chunks"
    argv = ["card-todo", db, "--blueprint", bp, "--chunk", "1", "--out-dir", str(chunks)]
    assert ei.main(argv) == 0
    out, err = capsys.readouterr()
    assert out == "" and sorted(os.listdir(str(chunks))) == [
        "card-todo-01.jsonl",
        "card-todo-02.jsonl",
    ]
    assert len(json.loads(err)["files"]) == 2


def test_the_cards_command_writes_the_cards_again_from_the_database_and_the_answers(folder, capsys):
    card = pairs(folder)[(1, "WS widgets 2031")]
    write_answers(folder, answer(card["key"], (by_text(card)[PREGNANCY]["id"], SAID)))
    db = db_of(folder)
    assert ei.main(["cards", db, "--blueprint", str(folder / "bp.json"), "--today", "x"]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["ok"] and said["out"] == str(folder / "_index" / ei.lf.CARDS_FILE)
    assert said["pass"]["kept"] == 1 and said["pass"]["answers"] == 1
    header, cards = ex.lf().read_cards_file(said["out"])
    assert header["blueprint"] == ei.file_sha(str(folder / "bp.json"))
    assert [c.get("chosen_by") for c in cards] == ["model", None, None]


def test_the_library_build_merges_the_answers_and_a_new_answer_rebuilds(tmp_path, capsys):
    lib = tmp_path / "lib"
    (lib / "_rows").mkdir(parents=True)
    (lib / "WS widgets 2031.txt").write_text("Widgets\n\nWidget counts are done on Mondays.\n")
    bp = tmp_path / "bp.json"
    bp.write_text(json.dumps(BLUEPRINT))
    out = tmp_path / "idx" / "library.jsonl.gz"
    out.parent.mkdir()
    argv = ["library", str(lib), "--out", str(out), "--today", "x", "--blueprint", str(bp)]
    assert ei.main(argv + ["--if-changed"]) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert said["cards"]["pass"]["answers"] == 0  # a text file gives no rows: nothing to ask
    write_answers(lib, answer("0" * 16))
    assert ei.main(argv + ["--if-changed"]) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert "unchanged" not in said and said["cards"]["pass"]["answers"] == 1
    assert ei.main(argv + ["--card-candidates", "0"]) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert "pass" not in said["cards"]


# ---------------------------------------------------------------- the round and the export


def test_the_author_gets_the_models_paraphrase_and_who_chose_the_rows(work):  # noqa: F811
    work.write("plan.json", plan())
    header, lines = index()
    db = work.p("built.db")
    ei.write_db(db, header, lines)
    first, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02", candidates=8)
    card = next(c for c in first[1:] if c["point"] == 1)
    answers = {card["key"]: answer(card["key"], (by_text(card)[PREGNANCY]["id"], SAID))}
    cards, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02", 3, 8, answers)
    ei.write_cards(work.p("cards.jsonl"), cards)
    got = handed(work)[2]["items"][0]["cards"]
    chosen = {c["point"]: c for c in got}
    assert chosen[1]["chosen_by"] == "model"
    assert [(r["text"], r["paraphrase"]) for r in chosen[1]["rows"]] == [(PREGNANCY, SAID)]
    assert chosen[2]["chosen_by"] == "words" and "paraphrase" not in chosen[2]["rows"][0]
    # cards built before the pass are read as before
    old, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    ei.write_cards(work.p("cards.jsonl"), old)
    got = handed(work)[2]["items"][0]["cards"]
    assert {c["chosen_by"] for c in got} == {"words"}
    assert all("paraphrase" not in r for c in got for r in c["rows"])


def test_the_tester_export_uses_the_card_pass_paraphrase_for_the_card(tmp_path, capsys):
    header, lines = index()
    lib = tmp_path / "lib"
    (lib / "_index").mkdir(parents=True)
    (lib / "_rows").mkdir()
    db = str(lib / "_index" / "library.db")
    ei.write_db(db, header, lines)
    first, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02", candidates=8)
    card = next(c for c in first[1:] if c["point"] == 1)
    rows = by_text(card)
    answers = {
        card["key"]: answer(
            card["key"],
            (rows[PREGNANCY]["id"], SAID),
            (rows[ADULTS]["id"], "Offer sprocket therapy to adults with widget deficiency."),
        )
    }
    cards, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02", 3, 8, answers)
    ei.write_cards(str(lib / "_index" / "cards.jsonl"), cards)
    (lib / "_rows" / ex.lf().PARAPHRASES).write_text("")  # no paraphrase of any row yet
    # a card's row with a usable paraphrase of its own is not asked for the cards; one whose
    # paraphrase copies its wording is
    assert ex.main(["todo", db, "--cards-only"]) == 0
    asked = {json.loads(x)["row"] for x in capsys.readouterr()[0].splitlines()}
    assert rows[PREGNANCY]["id"] not in asked and rows[ADULTS]["id"] in asked
    said = run_export(lib, tmp_path / "out")
    assert said["cards"]["card_paraphrases"] == 1  # the copy of its row is not used
    _, out_cards = ex.lf().read_cards_file(str(tmp_path / "out" / "cards.jsonl"))
    kept = next(c for c in out_cards if c["point"] == 1)
    assert [(r["text"], r["wording"]) for r in kept["rows"]] == [(SAID, "paraphrase")]
    assert all("paraphrase" not in r for c in out_cards for r in c["rows"])
    assert said["cards"]["rows_dropped"] >= 1
