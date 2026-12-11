# SPDX-License-Identifier: MIT
"""Issue #371 (part of #366): the engine's evidence index is three readers behind one interface
(`rows_of`, `row_by_id`, `page_passages`, `candidates`, with the header and its counts): the
library's database, its JSON lines (the fallback for a sqlite3 without FTS5, ADR 0028) and the
rows of its topic cards. The same questions are asked of the same generated library in each, and
each answers the same: the lines as the database, and the topic cards the same for the rows they
hold, with no passage. Every text here is generated; none is a guideline's."""

import os

import pytest

from examples import cme
from test_evidence import ei
from test_evidence_cards import BLUEPRINT, index
from test_topic_cards import PAGE_4, PREGNANCY

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

READERS = ("database", "lines", "cards")
TAG = "WS widgets 2031"
QUESTIONS = [  # a claim's keywords
    ["sprocket therapy", "pregnancy"],
    ["widget", "counts"],
    ["gadget", "cog test"],
    ["flange", "Fridays"],
    ["zebra"],
]


def generated():
    """(header, lines) of the generated library: three documents, two with rows, and a page
    (p. 4) with passages beside its row."""
    header, lines = index()
    return header, lines[:3] + PAGE_4 + lines[3:]


@pytest.fixture
def built(tmp_path):
    """The generated library built as a database, its JSON lines and its topic cards, each in a
    folder of its own: {form: folder}."""
    header, lines = generated()
    folders = {form: tmp_path / form for form in READERS}
    for folder in folders.values():
        folder.mkdir()
    db = str(tmp_path / "built.db")
    ei.write_db(db, header, lines)
    cards, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    ei.write_cards(str(folders["cards"] / "cards.jsonl"), cards)
    os.replace(db, str(folders["database"] / "library.db"))
    with open(str(folders["lines"] / "library.jsonl.gz"), "wb") as f:
        f.write(ei.pack(header, lines))
    return {form: str(folder) for form, folder in folders.items()}


def reader(built, form):
    (one,) = cme.round_evidence(built[form])
    return one


def rungs(words):
    return [(w, cme.Rung([w])) for w in words]


def tag_of(index, document):
    """A document's tag as matched (a card keeps the tag as its point wrote it)."""
    return cme._tag_key(index.header["documents"][document]["tag"])


def as_said(index, found):
    """(row, document, text) as the questions compare it: the document by its tag (each reader
    numbers its documents its own way), the row by the fields every reader keeps."""
    row, document, text = found
    keep = ("id", "page", "number", "section", "strength", "level", "source", "confirmed")
    return tag_of(index, document), text, {k: row.get(k) for k in keep}


def documents_of(index, tag):
    want = cme._tag_key(tag)
    return {n for n, doc in enumerate(index.header["documents"]) if want in cme._tags(doc)}


def every_row_id():
    return [line[3]["id"] for line in generated()[1] if cme.is_row(line)]


def test_the_round_picks_the_database_then_the_lines_then_the_topic_cards(built):
    assert [type(reader(built, f)).__name__ for f in READERS] == [
        "DbIndex",
        "LinesIndex",
        "CardsIndex",
    ]
    assert [reader(built, f).form for f in READERS] == ["database", "lines", "lines"]
    assert [reader(built, f).source for f in READERS] == ["personal", "personal", "cards"]
    header, lines = generated()
    passages = sum(1 for line in lines if not cme.is_row(line))
    rows = len(lines) - passages
    db, plain, cards = (reader(built, f) for f in READERS)
    assert (db.count, db.row_count) == (plain.count, plain.row_count) == (passages, rows)
    assert cards.count == 0 and 0 < cards.row_count < rows
    assert db.header["documents"] == plain.header["documents"] == header["documents"]
    assert all(index.newer is None for index in (db, plain, cards))


@pytest.mark.parametrize("form", READERS)
def test_a_row_by_its_id_is_the_same_in_every_reader(built, form):
    asked, lines = reader(built, form), reader(built, "lines")
    on_cards = {row["id"] for _, _, row in asked.recs} if form == "cards" else None
    assert on_cards is None or on_cards
    for rid in every_row_id() + ["nope:1"]:
        got, want = asked.row_by_id(rid), lines.row_by_id(rid)
        if on_cards is not None and rid not in on_cards:
            assert got is None, rid
            continue
        assert (got is None) == (want is None), rid
        if want is not None:
            assert as_said(asked, got) == as_said(lines, want), rid
            if form == "database":  # the database keeps every field the lines do
                assert got == want


@pytest.mark.parametrize("form", READERS)
@pytest.mark.parametrize("words", QUESTIONS)
def test_the_rows_of_a_document_are_the_same_in_every_reader(built, form, words):
    asked, lines = reader(built, form), reader(built, "lines")
    for tag in (TAG, "ESC EACTS Gadget 2030", "XY none 2029"):
        got = [as_said(asked, f) for f in asked.rows_of(documents_of(asked, tag), rungs(words))]
        want = [as_said(lines, f) for f in lines.rows_of(documents_of(lines, tag), rungs(words))]
        if form == "cards":  # the rows the cards hold, the same; no other
            on_cards = {row["id"] for _, _, row in asked.recs}
            want = [w for w in want if w[2]["id"] in on_cards]
        assert got == want, (tag, words)
    assert asked.rows_of(set(), rungs(words)) == []


@pytest.mark.parametrize("form", READERS)
def test_the_passages_of_a_page_are_the_same_and_the_cards_have_none(built, form):
    asked, lines = reader(built, form), reader(built, "lines")
    for page in (1, 4, 40, 99, None, "4"):
        for document in range(3):
            got = [tuple(p) for p in asked.page_passages(document, page)]
            want = (
                [] if form == "cards" else [tuple(p) for p in lines.page_passages(document, page)]
            )
            assert got == want, (document, page)
    if form != "cards":
        assert len(asked.page_passages(0, 4)) == 2  # "p. 4 · …" counts, "p. 40" does not


@pytest.mark.parametrize("form", READERS)
@pytest.mark.parametrize("words", QUESTIONS)
def test_the_candidates_of_a_claim_are_the_same_and_the_cards_have_none(built, form, words):
    asked, lines = reader(built, form), reader(built, "lines")
    found, held = asked.candidates(rungs(words))
    if form == "cards":
        assert (found, held) == ([], {w: 0 for w in words})
        return
    want, want_held = lines.candidates(rungs(words))
    assert held == want_held
    assert sorted(f[1:] for f in found) == sorted(f[1:] for f in want)


@pytest.mark.parametrize("form", READERS)
@pytest.mark.parametrize("words", QUESTIONS)
def test_what_evidence_match_makes_of_them_is_the_same(built, form, words):
    """The matching above the readers gives the same passages, rows and cited rows."""
    asked, lines = [reader(built, form)], [reader(built, "lines")]
    confirmed = cme.Confirmations([])
    passages = cme.match_passages(asked, words, TAG)
    if form == "cards":
        assert passages[0] == []
    else:
        assert passages == cme.match_passages(lines, words, TAG)
        assert cme.match_rows(asked, words, TAG, 5, confirmed) == cme.match_rows(
            lines, words, TAG, 5, confirmed
        )
    keep = ("row", "page", "number", "section", "strength", "level", "read_by", "status")
    keep += ("text", "found", "tag_cited")
    for rid in every_row_id():
        got = cme.cited_row(asked, rid, words, TAG, confirmed)
        want = cme.cited_row(lines, rid, words, TAG, confirmed)
        if form != "cards":
            assert got == want, rid
        elif got["found"]:
            assert {k: got.get(k) for k in keep} == {k: want.get(k) for k in keep}, rid
            assert cme._tag_key(got["tag"]) == cme._tag_key(want["tag"]), rid
            assert "passage" not in got and got["source"] == "cards"
        found = cme.find_row(asked, rid)
        assert (found is not None) == got["found"]
        if found:
            assert cme._tag_key(found[1]["tag"]) == cme._tag_key(cme.find_row(lines, rid)[1]["tag"])


def test_the_pregnancy_row_is_read_alike_from_its_page_in_the_database_and_the_lines(built):
    """A cited row unconfirmed comes with the passage of its page that shares most of its words:
    from the database and the lines alike; the cards have the row and no page."""
    rid = next(
        rid for rid in every_row_id() if reader(built, "lines").row_by_id(rid)[2] == PREGNANCY
    )
    said = [
        cme.cited_row(
            [reader(built, f)], rid, ["sprocket", "pregnancy"], TAG, cme.Confirmations([])
        )
        for f in READERS
    ]
    assert (
        said[0] == said[1]
        and said[0]["passage"]["locator"] == "p. 4 · Recommendations for sprockets"
    )
    assert said[2]["text"] == PREGNANCY and "passage" not in said[2]
