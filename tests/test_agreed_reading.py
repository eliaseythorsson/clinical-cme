# SPDX-License-Identifier: MIT
"""Issue #370 (part of #366, ADR 0030): an agreed reading (the rule and a model read a row alike
when the library was built, source `rule+ai`) is not a confirmed row (a checker read it against
its page). Both settle a claim at the first step of the ladder and both go stale on a newer
edition; `evidence-match` and `topic-cards` name which (`agreed`, `confirmed`), and the checker's
`Settled by:` lines are counted apart. Every text here is generated; none is a guideline's."""

import json
import os

import pytest

from examples import cme
from test_evidence import ei
from test_evidence_cards import BLUEPRINT, index
from test_finish_prepare import DAY, Next
from test_topic_cards import PAGE_4, PREGNANCY, cite, handed, plan, pregnancy_row

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

TAG = "WS widgets 2031"
NEWER = "WS widgets 2034"


def library(work, form="database", **marks):
    """The test library with the pregnancy row's fields set to `marks` (its source, confirmed),
    built into the work folder as `form`, with its topic cards. Returns the row's id."""
    header, lines = index()
    lines = lines[:3] + PAGE_4 + lines[3:]
    for line in lines:
        if len(line) > 3 and line[2] == PREGNANCY:
            line[3].update(marks)
            rid = line[3]["id"]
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
    return rid


AGREED_NOW = {"source": "rule+ai", "confirmed": 0}  # as the build writes it since issue #370
AGREED_BEFORE = {"source": "rule+ai", "confirmed": 1}  # as builds before it wrote it


# ---------------------------------------------------------------- one place decides


@pytest.mark.parametrize(
    "row, cited, status",
    [
        ({"source": "rule+ai", "confirmed": 0}, TAG, "agreed"),
        ({"source": "rule+ai", "confirmed": 1}, TAG, "agreed"),  # an older build's mark
        ({"source": "rule+ai", "confirmed": 0}, NEWER, "stale"),
        ({"source": "page", "confirmed": 1}, TAG, "confirmed"),  # a dispute settled on its page
        ({"source": "page", "confirmed": 1}, NEWER, "stale"),
        ({"source": "rule", "confirmed": 0}, TAG, "unconfirmed"),
        ({"source": "ai", "confirmed": 0}, TAG, "unconfirmed"),
    ],
)
def test_one_function_says_whether_a_row_is_trusted_and_why(row, cited, status):
    rid = "a" * 16 + ":3"
    doc = {"sha": "a" * 16, "tag": TAG}
    got = cme.row_trust(dict(row, id=rid), doc, cited, cme.Confirmations([]))
    assert got == (status, None)


def test_a_checkers_confirmation_outranks_an_agreed_reading():
    rid = "a" * 16 + ":3"
    doc = {"sha": "a" * 16, "tag": TAG}
    seen = cme.Confirmations([{"row": rid, "sha": "a" * 16, "tag": TAG, "date": "2031-02-01"}])
    row = {"id": rid, "source": "rule+ai", "confirmed": 0}
    assert cme.row_trust(row, doc, TAG, seen) == ("confirmed", "2031-02-01")
    assert cme.row_trust(row, doc, NEWER, seen) == ("stale", "2031-02-01")
    assert cme.ROW_SETTLES == ("confirmed", "agreed")


@pytest.mark.parametrize(
    "marks, status",
    [
        ({"source": "page", "confirmed": 1}, "confirmed"),  # settled on its page at this build
        ({"source": "rule+ai", "confirmed": 0}, "agreed"),
        ({"source": "rule+ai", "confirmed": 1}, "agreed"),  # an older build's mark
        ({"source": "rule", "confirmed": 0}, "stale"),  # no mark: the old confirmation is stale
    ],
)
def test_a_confirmation_of_a_replaced_file_leaves_the_builds_own_mark_standing(marks, status):
    # the same row key confirmed in the file this one replaced (another hash, the same tag)
    old = {"row": "b" * 16 + ":3", "sha": "b" * 16, "tag": TAG, "date": "2031-02-01"}
    seen = cme.Confirmations([old])
    row = dict(marks, id="a" * 16 + ":3")
    got = cme.row_trust(row, {"sha": "a" * 16, "tag": TAG}, TAG, seen)
    assert got == ((status, "2031-02-01") if status == "stale" else (status, None))


# ---------------------------------------------------------------- in a round


@pytest.mark.parametrize("form", ["database", "lines"])
def test_an_agreed_reading_settles_a_cited_claim_without_its_page(work, form):
    rid = library(work, form, **AGREED_NOW)
    (row,) = cite(work, rid)["cited"]
    assert (row["status"], row["read_by"], row["confirmed"]) == ("agreed", "rule+ai", False)
    assert "passage" not in row and "confirmed_on" not in row


def test_an_agreed_reading_on_the_cards_is_no_miss(work):
    rid = library(work, **AGREED_NOW)
    os.remove(work.p("library.db"))  # the small files only, as a round starts
    out = work.run_json(
        "evidence-match", "--work", work.path, "--find", "1=sprocket therapy; pregnancy",
        "--tag", "1=" + TAG, "--row", "1=" + rid,
    )  # fmt: skip
    (row,) = out["claims"][0]["cited"]
    assert (row["source"], row["status"]) == ("cards", "agreed")
    assert "misses" not in out


def test_an_agreed_reading_goes_stale_on_a_newer_edition(work):
    rid = library(work, **AGREED_NOW)
    (row,) = cite(work, rid, tag=NEWER)["cited"]
    assert row["status"] == "stale" and row["passage"]["locator"].startswith("p. 4")
    os.remove(work.p("library.db"))
    out = work.run_json(
        "evidence-match", "--work", work.path, "--find", "1=sprocket therapy; pregnancy",
        "--tag", "1=" + NEWER, "--row", "1=" + rid,
    )  # fmt: skip
    assert out["claims"][0]["cited"][0]["status"] == "stale" and out["misses"] == ["1"]


@pytest.mark.parametrize("form", ["database", "lines"])
def test_an_older_library_with_confirmed_on_its_agreed_readings_reads_them_as_agreed(work, form):
    rid = library(work, form, **AGREED_BEFORE)
    (row,) = cite(work, rid)["cited"]
    assert (row["status"], row["confirmed"]) == ("agreed", False)
    work.write("plan.json", plan())
    said, _, got = handed(work)
    assert pregnancy_row(got)["status"] == "agreed" and said["status"]["agreed"] == 1
    assert "confirmed" not in said["status"]


def test_version_1_cards_from_an_older_build_read_an_agreed_reading_as_agreed(work):
    """Cards built before #369 name the row's id `row` and its source `read_by`, and builds
    before #370 wrote `confirmed` on an agreed reading: the cards' index still says `agreed`."""
    rid = library(work, **AGREED_BEFORE)
    os.remove(work.p("library.db"))  # the small files only, as a round starts
    with open(work.p("cards.jsonl"), encoding="utf-8") as f:
        cards = [json.loads(line) for line in f if line.strip()]
    cards[0]["v"] = 1
    for card in cards[1:]:
        for row in card["rows"]:
            row["row"], row["read_by"] = row.pop("id"), row.pop("source")
            row["confirmed"] = bool(row["confirmed"])  # as version 1 wrote it, for fidelity
    ei.write_cards(work.p("cards.jsonl"), cards)
    out = work.run_json(
        "evidence-match", "--work", work.path, "--find", "1=sprocket therapy; pregnancy",
        "--tag", "1=" + TAG, "--row", "1=" + rid,
    )  # fmt: skip
    (row,) = out["claims"][0]["cited"]
    assert (row["source"], row["read_by"], row["status"]) == ("cards", "rule+ai", "agreed")


def test_a_row_the_checker_confirms_is_confirmed_whatever_the_build_read(work):
    rid = library(work, **AGREED_NOW)
    done = work.run_json(
        "--today", "2031-02-01", "evidence-confirm", "--work", work.path, "--row", rid
    )
    assert done["confirmed"] == [rid]
    (row,) = cite(work, rid)["cited"]
    assert (row["status"], row["confirmed"], row["confirmed_on"]) == (
        "confirmed",
        True,
        "2031-02-01",
    )


def test_topic_cards_give_an_agreed_reading_its_own_status(work):
    library(work, **AGREED_NOW)
    work.write("plan.json", plan())
    said, _, got = handed(work)
    assert pregnancy_row(got)["status"] == "agreed"
    assert said["status"]["agreed"] == 1 and "confirmed" not in said["status"]


def test_the_build_no_longer_marks_an_agreed_reading_confirmed():
    from test_evidence_rows_ai import RULE, ai_line, er

    first = RULE[0]
    ai, _ = er.ai_rows(ai_line(1, first["text"], first["class"], first["level"]))
    rows, _ = er.merge(RULE[:1], ai)
    assert [(r["source"], r["confirmed"]) for r in rows] == [("rule+ai", 0)]


# ---------------------------------------------------------------- counted apart

STEPS = """### 1. one
**Status:** confirmed
**Settled by:** confirmed row
### 2. two
**Status:** confirmed
**Settled by:** agreed reading
### 3. three
**Status:** confirmed
**Settled by:** agreed reading (row 4.1)

Checked: %s, 3 claims, 0 not verified
Keys contradicted: 0
"""


def test_finish_prepare_counts_confirmed_rows_and_agreed_readings_apart(tmp_path):
    nxt = Next(tmp_path).setup()
    nxt.write(os.path.join("next", "evidence_questions.md"), STEPS % DAY)
    nxt.write(
        os.path.join("next", "evidence_case.md"),
        "### 1. x\n**Status:** confirmed\n**Settled by:** confirmed row\n\n"
        "Checked: %s, 1 claims, 0 not verified\nKeys contradicted: 0\n" % DAY,
    )
    out = json.loads(nxt.run("finish-prepare", "--work", nxt.path).stdout)
    assert out["steps"]["evidence_questions.md"] == {"confirmed row": 1, "agreed reading": 2}
    assert out["steps_total"]["confirmed row"] == 2 and out["steps_total"]["agreed reading"] == 2


def test_the_simulation_report_counts_agreed_readings_apart(tmp_path):
    from test_sim_standards import simulate

    work = tmp_path / "work"
    work.mkdir()
    (work / "evidence_questions.md").write_text(STEPS % DAY, encoding="utf-8")
    ladder = simulate.check_ladder(str(work))
    assert ladder["totals"] == {"confirmed row": 1, "agreed reading": 2}
    assert simulate.LADDER == cme.LADDER_STEPS
    text = "\n".join(simulate.ladder_markdown(ladder))
    assert "Totals: confirmed row 1, agreed reading 2." in text
