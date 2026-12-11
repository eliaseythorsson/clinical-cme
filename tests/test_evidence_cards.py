# SPDX-License-Identifier: MIT
"""Issue #271 (part of #250): topic cards, the few recommendation rows of the guideline a
blueprint's decision point cites that govern it, matched ahead by `evidence_index.py library`.
Every text here is generated in a guideline's shape; none is a guideline's."""

import json

import pytest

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
    assert said["cards"]["out"] == str(cards) and cards.exists()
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
