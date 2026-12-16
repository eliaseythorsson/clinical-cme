# SPDX-License-Identifier: MIT
"""Issue #272 (part of #250): the author writes from the topic card, the checker confirms its rows.
`topic-cards` hands the author the cards of the plan's sub-topics, each row with its status;
`evidence-match --row` gives the checker a cited row by its id, with the passage of its page to
read it against until it is confirmed. Every text here is generated; none is a guideline's."""

import copy
import json
import os

import pytest

from test_evidence import ei
from test_evidence_cards import BLUEPRINT, NEW_GADGET, OLD_GADGET, index, replaced_index

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

POINTS = BLUEPRINT["WID"]["subtopics"]["WID-01"]["WID-01a"]["points"]
PREGNANCY = "Do not offer sprocket therapy to widget carriers in pregnancy."
PAGE_4 = [  # the page the pregnancy row stands on: the passage that holds it, and another
    [0, "p. 4 · Recommendations for sprockets", "Flange scans are read by two people on Fridays."],
    [
        0,
        "p. 4 · Recommendations for sprockets",
        "Sprocket therapy is not offered to widget carriers in pregnancy (strong, B), as the "
        "gizmo trial found harm to the cog.",
    ],
    [0, "p. 40", "Sprocket therapy in pregnancy is on page forty, not four."],
]


def plan(points=POINTS):
    return {
        "items": [
            {"slot": "mcq", "topic": "WID-02"},  # no sub-topic: nothing to hand over
            {
                "slot": "focused",
                "topic": "WID-01",
                "subtopic": {"id": "WID-01a", "label": "Sprockets", "points": list(points)},
            },
        ]
    }


def library(work, form="database"):
    header, lines = index()
    lines = lines[:3] + PAGE_4 + lines[3:]
    db = work.p("built.db")
    ei.write_db(db, header, lines)
    cards, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    ei.write_cards(work.p("cards.jsonl"), cards)
    if form == "database":
        os.replace(db, work.p("library.db"))
    else:
        os.remove(db)
        with open(work.p("library.jsonl.gz"), "wb") as f:
            f.write(ei.pack(header, lines))
    return cards


def handed(work, *more):
    r = work.run("topic-cards", "--work", work.path, *more)
    said = json.loads(r.stdout)
    return said, r.stdout, work.read_json("topic_cards.json")


def pregnancy_row(got):
    card = next(c for c in got["items"][0]["cards"] if c["point"] == 1)
    return card["rows"][0]


def test_the_author_gets_the_cards_of_the_plans_sub_topics_and_the_round_sees_counts(work):
    work.write("plan.json", plan())
    library(work)
    said, out, got = handed(work)
    # counts only: no topic, sub-topic, point or row text where the examiner reads it
    for word in ("WID", "sprocket", "Sprocket", "pregnancy", "widget"):
        assert word not in out
    assert (said["items"], said["cards"]) == (1, 3)
    assert said["status"] == {"unconfirmed": said["rows"]} and said["left_out"] == {}
    (item,) = got["items"]
    assert (item["item"], item["slot"], item["subtopic"]) == (2, "focused", "WID-01a")
    assert [c["point"] for c in item["cards"]] == [1, 2, 3]
    assert "candidates, not answers" in got["how"] and "rule 16" in got["how"]
    row = pregnancy_row(got)
    assert row["text"] == PREGNANCY and row["status"] == "unconfirmed"
    assert set(row) >= {"row", "page", "number", "section", "strength", "level", "read_by"}
    assert "rank" not in row and "matched" not in row


def test_a_row_confirmed_by_a_checker_is_handed_over_confirmed(work):
    work.write("plan.json", plan())
    library(work)
    rid = pregnancy_row(handed(work)[2])["row"]
    work.run_json("--today", "2031-02-01", "evidence-confirm", "--work", work.path, "--row", rid)
    said, _, got = handed(work)
    row = pregnancy_row(got)
    assert (row["status"], row["confirmed_on"]) == ("confirmed", "2031-02-01")
    assert said["status"]["confirmed"] == 1


def test_a_card_whose_point_or_guideline_changed_since_the_build_is_left_out(work):
    points = list(POINTS)
    points[0] = "Whether a widget carrier may fly [WS widgets 2031]"  # a new point in its place
    points[2] = points[2].replace("ESC/EACTS Gadget 2030", "ESC/EACTS Gadget 2035")  # superseded
    points.insert(1, "A point added above the others [WS widgets 2031]")  # the rest move down
    work.write("plan.json", plan(points))
    library(work)
    said, _, got = handed(work)
    assert said["left_out"] == {"point_changed": 1, "tag_changed": 1}
    (card,) = got["items"][0]["cards"]
    assert card["decision"] == points[2] and card["point"] == 3  # found by its words


def test_a_sub_topic_the_author_chose_is_asked_by_its_id_and_kept(work):
    work.write("plan.json", {"items": [{"slot": "mcq", "domain": "WID"}]})
    library(work)
    said, _, got = handed(work, "--subtopic", "WID-01a")
    assert said["items"] == 0 and said["subtopics"] == {"asked": 1, "with_cards": 1}
    assert len(got["subtopics"]["WID-01a"]) == 3
    said, _, got = handed(work, "--subtopic", "NONE-01x")
    assert said["subtopics"] == {"asked": 2, "with_cards": 1}
    assert got["subtopics"]["NONE-01x"] == [] and "WID-01a" in got["subtopics"]


def test_a_testers_paraphrased_row_is_handed_over_marked_as_such(work):
    work.write("plan.json", plan())
    cards = library(work)
    for card in cards[1:]:
        for row in card["rows"]:
            row.update(text="A paraphrase.", wording="paraphrase")
    ei.write_cards(work.p("cards.jsonl"), cards)
    row = pregnancy_row(handed(work)[2])
    assert (row["text"], row["wording"]) == ("A paraphrase.", "paraphrase")


def test_without_the_librarys_cards_nothing_is_handed_over(work):
    work.write("plan.json", plan())
    work.write("topic_cards.json", {"items": ["from another library"]})
    said = work.run_json("topic-cards", "--work", work.path)
    assert said["cards"] == 0 and "note" in said
    assert not os.path.exists(work.p("topic_cards.json"))


def test_the_builder_says_whether_a_cards_row_was_read_by_two(tmp_path):
    header, lines = index()
    for line in lines:
        if len(line) > 3 and line[2] == PREGNANCY:
            line[3].update(source="rule+ai", confirmed=1)
    db = str(tmp_path / "l.db")
    ei.write_db(db, header, lines)
    cards, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    rows = [r for c in cards[1:] for r in c["rows"]]
    assert all(r["confirmed"] in (0, 1) for r in rows)  # the plain row's (issue #369)
    assert [r["text"] for r in rows if r["confirmed"]] == [PREGNANCY]


# ---------------------------------------------------------------- the checker reads a cited row


def cite(work, *rids, tag="WS widgets 2031", words="sprocket therapy; pregnancy"):
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=" + words, "--tag", "1=" + tag, "--row", "1=" + "; ".join(rids),
    )  # fmt: skip
    return out["claims"][0]


@pytest.mark.parametrize("form", ["database", "lines"])
def test_a_cited_row_comes_first_with_its_page_until_it_is_confirmed(work, form):
    cards = library(work, form)
    rid = next(c for c in cards[1:] if c["point"] == 1)["rows"][0][
        "id"
    ]  # the plain row (issue #369)
    claim = cite(work, rid)
    assert list(claim)[:3] == ["key", "need", "cited"]
    (row,) = claim["cited"]
    assert (row["row"], row["found"], row["status"], row["tag_cited"]) == (
        rid,
        True,
        "unconfirmed",
        True,
    )
    assert row["text"] == PREGNANCY and row["page"] == 4
    # the passage of its own page that shares most of its words, not page 40's
    assert row["passage"]["locator"] == "p. 4 · Recommendations for sprockets"
    assert row["passage"]["text"].startswith("Sprocket therapy is not offered")
    work.run_json("evidence-confirm", "--work", work.path, "--row", rid)
    (row,) = cite(work, rid)["cited"]
    assert row["status"] == "confirmed" and "passage" not in row


def test_a_cited_row_is_given_by_its_id_even_without_the_claims_words(work):
    cards = library(work)
    rid = next(c for c in cards[1:] if c["point"] == 1)["rows"][0][
        "id"
    ]  # the plain row (issue #369)
    claim = cite(work, rid, "nosuch:1", words="zebra; paddock")
    assert claim["rows"] == []  # by its words the row is not found
    found, missing = claim["cited"]
    assert found["row"] == rid and found["found"] is True
    assert missing == {"row": "nosuch:1", "found": False}
    # a claim citing another guideline than the row's document is told so
    (other,) = cite(work, rid, tag="ESC EACTS Gadget 2030")["cited"]
    assert other["tag_cited"] is False


def test_a_row_cited_for_a_claim_no_find_names_is_refused(work):
    library(work)
    r = work.run(
        "evidence-match", "--work", work.path, "--find", "1=a; b", "--row", "2=x:1", ok=False
    )
    assert r.returncode != 0 and "--row names 2" in (r.stderr + r.stdout)


def test_the_cards_handed_over_never_change_the_plan(work):
    work.write("plan.json", plan())
    before = copy.deepcopy(work.read_json("plan.json"))
    library(work)
    handed(work)
    assert work.read_json("plan.json") == before


def test_the_cards_carry_a_rows_context_and_expanded_wording(work, monkeypatch):
    """Issue #324: a card's row holds the build's `context`, `expanded` and `unexplained`;
    `topic-cards` hands them to the author, and the cards' index gives them to the checker."""
    real = index

    def with_extras():
        header, lines = real()
        for line in lines:
            if len(line) > 3 and line[2] == PREGNANCY:
                line[3].update(
                    context="Widget carriers",
                    expanded="Do not offer sprocket therapy (ST) to widget carriers in pregnancy.",
                    abbr=[["ST", "sprocket therapy", "legend"]],
                    unexplained=["QQ"],
                )
        return header, lines

    monkeypatch.setitem(globals(), "index", with_extras)
    work.write("plan.json", plan())
    cards = library(work)
    _, _, got = handed(work)
    row = pregnancy_row(got)
    assert list(row)[-4:] == ["context", "text", "expanded", "unexplained"]
    assert row["context"] == "Widget carriers" and row["unexplained"] == ["QQ"]
    assert "abbr" not in row and "unexplained" in got["how"]
    rid = row["row"]
    # the cards' index, before the library's database is brought in
    os.remove(work.p("library.db"))
    claim = cite(work, rid)
    (cited,) = claim["cited"]
    assert cited["source"] == "cards" and cited["expanded"].startswith("Do not offer sprocket")
    assert cited["context"] == "Widget carriers" and cited["unexplained"] == ["QQ"]
    assert any(r.get("expanded") for c in cards[1:] for r in c["rows"])


def test_a_card_read_from_a_newer_edition_serves_the_point_before_and_after_the_overlay(work):
    # issue #548: the build gave the card the newer edition's rows under the blueprint's tag
    header, lines = replaced_index()
    lines = lines[:3] + PAGE_4 + lines[3:]
    ei.write_db(work.p("library.db"), header, lines)
    chain = {ei.tag_key(OLD_GADGET): NEW_GADGET}
    cards, _ = ei.build_cards(work.p("library.db"), BLUEPRINT, "2031-01-02", editions=chain)
    ei.write_cards(work.p("cards.jsonl"), cards)

    def gadget(points):
        work.write("plan.json", plan(points))
        said, _, got = handed(work)
        card = next((c for c in got["items"][0]["cards"] if c["point"] == 3), None)
        return said, card

    # the plan cites the old tag (an edition the owner confirmed, no central record yet)
    said, card = gadget(POINTS)
    assert (card["tag"], card["edition"]) == (OLD_GADGET, NEW_GADGET)
    assert card["rows"][0]["text"].startswith("Gadget work-up") and said["left_out"] == {}
    # the central records overlaid the point with the newer tag: the same card, under it
    points = list(POINTS)
    points[2] = points[2].replace(OLD_GADGET, NEW_GADGET)
    said, card = gadget(points)
    assert card["tag"] == NEW_GADGET and "edition" not in card and said["left_out"] == {}
    assert "`edition`" in work.read_json("topic_cards.json")["how"]
    # an edition newer still is cited: the card settles nothing
    points[2] = points[2].replace(NEW_GADGET, "ESC/EACTS Gadget 2040")
    said, card = gadget(points)
    assert card is None and said["left_out"] == {"tag_changed": 1}
