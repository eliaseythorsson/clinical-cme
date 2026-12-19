# SPDX-License-Identifier: MIT
"""Issue #271 (part of #250): topic cards, the few recommendation rows of the guideline a
blueprint's decision point cites that govern it, matched ahead by `evidence_index.py library`.
Every text here is generated in a guideline's shape; none is a guideline's."""

import json
import os

import pytest

from conftest import load_script
from test_evidence import ei

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

WIDGETS = [  # (text, section): "widget" is in every row, the guideline's subject
    ("Widget counts should be repeated after a gizmo infusion.", "Recommendations for counts"),
    ("Offer sprocket therapy to adults with widget deficiency.", "Recommendations for sprockets"),
    (
        "Do not offer sprocket therapy to widget carriers in pregnancy.",
        "Recommendations for sprockets",
    ),
    ("Consider a flange scan when widget counts are low.", "Recommendations for imaging"),
    ("Widget clinics should be reviewed every year.", None),
    ("Refer widget carriers with gadget failure to a specialist centre.", "Referral"),
]
GADGETS = [
    ("Gadget work-up should include a cog test.", None),
    ("Gadget levels should be measured twice.", None),
    ("Gadget carriers should be seen yearly.", None),
    ("Gadget failure calls for a specialist.", None),
]


def index():
    docs = [
        {"tag": "WS widgets 2031", "file": "WS widgets 2031.pdf", "passages": 1, "sha": "a" * 16},
        {
            "tag": "ESC EACTS Gadget 2030",
            "also": ["Gadget alias 2030"],
            "file": "g.pdf",
            "passages": 1,
            "sha": "b" * 16,
        },
        {"tag": "XY none 2029", "file": "XY none 2029.pdf", "passages": 1, "sha": "c" * 16},
    ]
    lines = [[n, "p. 1", "Text of document %d." % n] for n in range(3)]
    for n, (rows, family) in enumerate(((WIDGETS, "graded"), (GADGETS, "esc"))):
        parsed = [
            {"page": p + 2, "text": t, "section": s, "strength": "strong", "level": "B"}
            for p, (t, s) in enumerate(rows)
        ]
        recs = ei.rows_module().row_lines(n, docs[n]["sha"], parsed, family)
        docs[n]["rows"], docs[n]["rows_family"] = len(recs), family
        lines += recs
    return ei.header_of("personal", "2031-01-01", docs), lines


BLUEPRINT = {
    "WID": {
        "name": "Widgets",
        "weight": 1.0,
        "topics": {"WID-01": "Widgets"},
        "subtopics": {
            "WID-01": {
                "WID-01a": {
                    "label": "Sprockets",
                    "points": [
                        "Whether sprocket therapy suits a widget carrier in pregnancy [WS widgets 2031]",
                        "Which imaging when counts are low [WS widgets 2031]",
                        "Gadget work-up and its cog test [ESC/EACTS Gadget 2030; Missing 2020]",
                        "Zebra stripes in the paddock [WS widgets 2031]",
                        "Anything at all [XY none 2029]",
                        "A point that cites no guideline",
                    ],
                },
                "WID-01b": {
                    "label": "Old widgets (retired)",
                    "points": ["Sprocket therapy [WS widgets 2031]"],
                },
            }
        },
    }
}


@pytest.fixture
def db(tmp_path):
    header, lines = index()
    path = str(tmp_path / "library.db")
    ei.write_db(path, header, lines)
    return path


def test_a_point_gets_the_rows_its_words_rank_first_and_the_subject_weighs_nothing(db):
    lines, report = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    assert lines[0] == {"v": ei.lf.CARDS_VERSION, "kind": "topic_cards", "built": "2031-01-02"}
    cards = {(c["point"], c["tag"]): c for c in lines[1:]}
    pregnancy = cards[(1, "WS widgets 2031")]
    assert pregnancy["subtopic"] == "WID-01a" and pregnancy["decision"].startswith("Whether")
    first = pregnancy["rows"][0]
    assert first["text"].startswith("Do not offer sprocket therapy")
    assert (first["page"], first["strength"], first["level"], first["source"]) == (
        4,
        "strong",
        "B",
        "rule",
    )
    assert first["id"].startswith("a" * 16 + ":")  # the plain row (issue #369)
    # "widget" is in every row of the guideline: it is held by none, as it tells none apart
    assert sorted(first["matched"]) == ["carrier", "pregnancy", "sprocket", "therapy"]
    assert all("widget" not in r["matched"] for c in lines[1:] for r in c["rows"])
    # the row a heading names counts its words for half: "imaging" is only in a heading
    low = cards[(2, "WS widgets 2031")]["rows"]
    assert low[0]["text"].startswith("Consider a flange scan")
    assert "imaging" in low[0]["matched"]
    # a tag written with a slash finds the file named with a space
    assert cards[(3, "ESC/EACTS Gadget 2030")]["rows"][0]["text"].startswith("Gadget work-up")
    assert (3, "Missing 2020") not in cards


def test_the_report_says_why_a_point_has_no_card(db):
    lines, report = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    assert (
        report
        == {
            "pairs": 6,
            "cards": 3,
            "no_document": 1,
            "no_rows": 1,
            "no_match": 1,
            "points": 5,  # a point citing no guideline, and a retired sub-topic, are not asked
            "points_with_card": 3,
            "rows": sum(len(c["rows"]) for c in lines[1:]),
            "missing_tags": {"Missing 2020": 1},
        }
    )


def test_a_card_keeps_the_rows_near_the_best_up_to_the_most_asked(db):
    lines, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02", top=1)
    assert all(len(c["rows"]) == 1 for c in lines[1:])
    lines, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    for card in lines[1:]:
        ranks = [r["rank"] for r in card["rows"]]
        assert ranks == sorted(ranks, reverse=True) and len(ranks) <= ei.CARD_ROWS
        assert ranks[-1] >= ei.CARD_SHARE * ranks[0]


def test_the_frame_of_the_question_is_not_matched():
    words = ei.point_words("Whether and when to restart the DOAC after a colour change [X 2020]")
    assert list(words.values()) == ["restart", "doac", "colour", "change"]
    assert "color" in words  # folded as the index folds its text


def test_the_library_command_writes_the_cards_beside_the_index(tmp_path, capsys):
    folder = tmp_path / "lib"
    folder.mkdir()
    (folder / "WS widgets 2031.txt").write_text("Widgets\n\nWidget counts are done on Mondays.\n")
    blueprint = tmp_path / "bp.json"
    blueprint.write_text(json.dumps(BLUEPRINT))
    out = tmp_path / "idx" / "library.jsonl.gz"
    out.parent.mkdir()
    argv = ["library", str(folder), "--out", str(out), "--today", "2031-01-02"]
    assert ei.main(argv + ["--blueprint", str(blueprint), "--if-changed"]) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    cards = out.parent / "cards.jsonl"
    assert said["cards"]["out"] == "cards.jsonl" and cards.exists()  # the name alone (#686)
    head = json.loads(cards.read_text().splitlines()[0])
    assert head["kind"] == "topic_cards" and head["blueprint"] == ei.file_sha(str(blueprint))
    # a text file gives no rows: every pair is counted, none gets a card
    assert said["cards"]["cards"] == 0 and said["cards"]["no_rows"] == 3
    # unchanged folder and blueprint: nothing is built; a changed blueprint rebuilds
    assert ei.main(argv + ["--blueprint", str(blueprint), "--if-changed"]) == 0
    assert json.loads(capsys.readouterr().out)["unchanged"] is True
    blueprint.write_text(json.dumps({}))
    assert ei.main(argv + ["--blueprint", str(blueprint), "--if-changed"]) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert said["cards"]["pairs"] == 0
    # without cards, the summary has none and no file is asked for
    assert ei.main(argv + ["--no-cards", "--cards", str(tmp_path / "none.jsonl")]) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert "cards" not in said and not (tmp_path / "none.jsonl").exists()


def test_the_repositorys_default_blueprint_is_found_from_a_copy_of_the_repository():
    path = ei.blueprint_path()
    assert path and path.endswith(ei.REPO_BLUEPRINT)
    with open(path, encoding="utf-8") as f:
        points = ei.blueprint_points(json.load(f))
    assert len(points) > 500 and all(tags for _, _, _, tags in points)


# ---- issue #548: a successor's document gets the cards of the points that cite the old tag

OLD_GADGET, NEW_GADGET = "ESC/EACTS Gadget 2030", "ESC EACTS Gadget 2035"


def replaced_index():
    """The index with the gadget guideline's file replaced by its newer edition: the old tag
    is gone from the library, the blueprint still cites it (ADR 0011)."""
    header, lines = index()
    gadget = header["documents"][1]
    gadget.pop("also")
    gadget.update(tag=NEW_GADGET, file="g2035.pdf")
    return header, lines


@pytest.fixture
def replaced(tmp_path):
    header, lines = replaced_index()
    path = str(tmp_path / "_index" / "library.db")
    os.makedirs(os.path.dirname(path))
    ei.write_db(path, header, lines)
    return path


def gadget_card(lines):
    return next((c for c in lines[1:] if c["point"] == 3 and c["tag"] == OLD_GADGET), None)


def test_a_pair_whose_tag_was_replaced_takes_the_newest_editions_rows(replaced):
    lines, report = ei.build_cards(replaced, BLUEPRINT, "2031-01-02")
    assert gadget_card(lines) is None and report["no_document"] == 2
    assert "followed" not in report  # nothing followed, the report as before
    chain = {ei.tag_key(OLD_GADGET): NEW_GADGET}
    lines, report = ei.build_cards(replaced, BLUEPRINT, "2031-01-02", editions=chain)
    card = gadget_card(lines)
    # the blueprint's tag, the edition its rows are read from, and that edition's rows
    assert (card["tag"], card["edition"]) == (OLD_GADGET, NEW_GADGET)
    assert card["rows"][0]["text"].startswith("Gadget work-up")
    assert all(r["id"].startswith("b" * 16 + ":") for r in card["rows"])
    assert (report["followed"], report["no_document"]) == (1, 1)
    assert all("edition" not in c for c in lines[1:] if c is not card)
    # a successor the library does not hold: no card, the newest tag is the one missing
    chain = {ei.tag_key(OLD_GADGET): "Gadget 2040"}
    lines, report = ei.build_cards(replaced, BLUEPRINT, "2031-01-02", editions=chain)
    assert gadget_card(lines) is None and report["followed"] == 0
    assert report["missing_tags"] == {"Gadget 2040": 1, "Missing 2020": 1}


def test_the_card_pass_asks_a_replaced_pair_under_the_blueprints_tag(replaced):
    chain = {ei.tag_key(OLD_GADGET): NEW_GADGET}
    todo = ei.card_todo(replaced, BLUEPRINT, {}, editions=chain)
    (pair,) = [x for x in todo if x["point"] == 3]
    assert pair["tag"] == OLD_GADGET and pair["candidates"][0]["text"].startswith("Gadget work")


def bank_with(tmp_path, rows):
    bank = tmp_path / "bank"
    bank.mkdir(exist_ok=True)
    (bank / "successors.json").write_text(json.dumps(rows))
    return str(bank)


def test_the_build_follows_the_central_checks_and_the_owners_rows_down_the_chain(tmp_path):
    assert ei.followed_editions()[1] is None  # passage_editions.py is beside it
    bank = bank_with(
        tmp_path,
        [
            {"tag": OLD_GADGET, "successor": "Gadget 2033", "confirmed": "2031-01-01"},
            {"tag": "Gadget 2033", "successor": NEW_GADGET},
        ],
    )
    found, note = ei.followed_editions(bank)
    assert found[ei.tag_key(OLD_GADGET)] == NEW_GADGET and note is None
    bank_with(tmp_path, [{"tag": OLD_GADGET, "successor": OLD_GADGET}])
    with pytest.raises(ValueError, match="its own successor"):
        ei.followed_editions(bank)


def test_the_cards_command_follows_the_banks_rows_and_refuses_what_the_lapse_refuses(
    replaced, tmp_path, capsys
):
    blueprint = tmp_path / "bp.json"
    blueprint.write_text(json.dumps(BLUEPRINT))
    out = tmp_path / "cards.jsonl"
    argv = ["cards", replaced, "--blueprint", str(blueprint), "--out", str(out)]
    bank = bank_with(tmp_path, [{"tag": OLD_GADGET, "successor": NEW_GADGET}])
    assert ei.main(argv + ["--bank", bank, "--today", "2031-01-02"]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["followed"] == 1
    cards = [json.loads(x) for x in out.read_text().splitlines()[1:]]
    assert gadget_card([None] + cards)["edition"] == NEW_GADGET
    bank_with(tmp_path, [{"tag": OLD_GADGET}])
    assert ei.main(argv + ["--bank", bank]) == 1
    said = json.loads(capsys.readouterr().out)
    assert said["ok"] is False and "refused" in said["error"]


def test_a_newly_followed_edition_rebuilds_an_unchanged_library(tmp_path, capsys):
    folder = tmp_path / "lib"
    folder.mkdir()
    (folder / "WS widgets 2031.txt").write_text("Widgets\n\nWidget counts are done on Mondays.\n")
    blueprint = tmp_path / "bp.json"
    blueprint.write_text(json.dumps(BLUEPRINT))
    out = tmp_path / "idx" / "library.jsonl.gz"
    out.parent.mkdir()
    bank = bank_with(tmp_path, [])
    argv = ["library", str(folder), "--out", str(out), "--blueprint", str(blueprint)]
    argv += ["--bank", bank, "--if-changed", "--jobs", "1"]
    assert ei.main(argv) == 0
    capsys.readouterr()
    assert ei.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["unchanged"] is True
    bank_with(tmp_path, [{"tag": OLD_GADGET, "successor": NEW_GADGET}])
    assert ei.main(argv) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert "unchanged" not in said and said["cards"]["followed"] == 0
    assert ei.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["unchanged"] is True
    # a refused file stops the build before anything is read
    bank_with(tmp_path, [{"tag": OLD_GADGET, "successor": NEW_GADGET}, {"tag": OLD_GADGET}])
    assert ei.main(argv) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_the_passage_pass_reads_the_followed_card_under_the_blueprints_tag(replaced):
    pc = load_script("passage_claims")
    chain = {ei.tag_key(OLD_GADGET): NEW_GADGET}
    lines, _ = ei.build_cards(replaced, BLUEPRINT, "2031-01-02", editions=chain)
    folder = os.path.dirname(os.path.dirname(replaced))
    ei.write_cards(os.path.join(folder, "_index", "cards.jsonl"), lines)
    lib = pc.Library(folder)
    lib.follow(chain)
    rows = lib.card_rows("WID-01a#3", OLD_GADGET)
    assert rows and rows[0]["text"].startswith("Gadget work-up")


def test_a_bank_that_is_not_a_folder_or_cannot_be_followed_stops_with_a_message(
    tmp_path, monkeypatch
):
    with pytest.raises(ValueError, match="is not a folder"):
        ei.followed_editions(str(tmp_path / "no-bank"))
    bank = bank_with(tmp_path, [])
    # passage_editions.py not beside the script: with a bank, an error; without, a note
    monkeypatch.setattr(ei, "EDITIONS_FILE", "no_such_editions_548.py")
    with pytest.raises(ValueError, match="--bank needs no_such_editions_548.py"):
        ei.followed_editions(bank)
    found, note = ei.followed_editions()
    assert found == {} and "no successor followed" in note
    # beside it, but what it loads is not (passage_common.py): an error, not a traceback
    stub = tmp_path / "stub_editions_548.py"
    stub.write_text("import no_such_module_548  # noqa\n")
    monkeypatch.setattr(ei, "EDITIONS_FILE", str(stub))
    with pytest.raises(ValueError, match="copy passage_common.py beside it"):
        ei.followed_editions()


def library_argv(tmp_path, *more):
    folder = tmp_path / "lib"
    folder.mkdir(exist_ok=True)
    (folder / "WS widgets 2031.txt").write_text("Widgets\n\nWidget counts are done on Mondays.\n")
    blueprint = tmp_path / "bp.json"
    blueprint.write_text(json.dumps(BLUEPRINT))
    out = tmp_path / "idx" / "library.jsonl.gz"
    out.parent.mkdir(exist_ok=True)
    argv = ["library", str(folder), "--out", str(out), "--blueprint", str(blueprint)]
    return argv + ["--jobs", "1"] + list(more), folder, blueprint, out


def test_the_library_command_stops_on_a_missing_bank_and_keeps_mains_fingerprint(tmp_path, capsys):
    argv, folder, blueprint, out = library_argv(tmp_path, "--if-changed")
    assert ei.main(argv + ["--bank", str(tmp_path / "no-bank")]) == 1
    said = json.loads(capsys.readouterr().out)
    assert said["ok"] is False and "not a folder" in said["error"] and not out.exists()
    # nothing followed: the fingerprint is the one a build before #548 wrote
    assert ei.main(argv + ["--bank", bank_with(tmp_path, [])]) == 0
    capsys.readouterr()
    mark = (tmp_path / "idx" / "library.jsonl.gz.fingerprint").read_text().strip()
    assert mark == ei.library_fingerprint(str(folder)) + " cards:%s" % ei.file_sha(str(blueprint))


def test_without_passage_editions_the_summaries_say_nothing_was_followed(
    tmp_path, capsys, monkeypatch, replaced
):
    monkeypatch.setattr(ei, "EDITIONS_FILE", "no_such_editions_548.py")
    argv, _, blueprint, _ = library_argv(tmp_path)
    assert ei.main(argv) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert "no successor followed" in said["cards"]["editions_note"]
    out = tmp_path / "cards.jsonl"
    assert ei.main(["cards", replaced, "--blueprint", str(blueprint), "--out", str(out)]) == 0
    said = json.loads(capsys.readouterr().out)
    assert "no successor followed" in said["editions_note"] and "followed" not in said
    # and with it there, no note
    monkeypatch.undo()
    assert ei.main(["cards", replaced, "--blueprint", str(blueprint), "--out", str(out)]) == 0
    assert "editions_note" not in json.loads(capsys.readouterr().out)


def test_card_todo_asks_a_followed_pair_only_with_the_bank(replaced, tmp_path, capsys):
    blueprint = tmp_path / "bp.json"
    blueprint.write_text(json.dumps(BLUEPRINT))
    argv = ["card-todo", replaced, "--blueprint", str(blueprint)]

    def gadget_pairs(*more):
        assert ei.main(argv + list(more)) == 0
        lines = capsys.readouterr().out.splitlines()
        return [json.loads(x) for x in lines if json.loads(x)["point"] == 3]

    assert gadget_pairs() == []
    (pair,) = gadget_pairs(
        "--bank", bank_with(tmp_path, [{"tag": OLD_GADGET, "successor": NEW_GADGET}])
    )
    assert pair["tag"] == OLD_GADGET and pair["candidates"][0]["text"].startswith("Gadget work")
