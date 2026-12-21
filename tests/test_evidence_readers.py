# SPDX-License-Identifier: MIT
"""Issue #371 (part of #366): the engine's evidence index is three readers behind one interface
(`rows_of`, `row_by_id`, `page_passages`, `candidates`, with the header and its counts): the
library's database, its JSON lines (the fallback for a sqlite3 without FTS5, ADR 0028) and the
rows of its topic cards. The same questions are asked of the same generated library in each, and
each answers the same: the lines as the database, and the topic cards the same for the rows they
hold, with no passage. Every text here is generated; none is a guideline's."""

import os
import random
import sqlite3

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
    ["group A", "stage 3"],  # a short last word, a number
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


# ---------------------------------------------------------------- the words both readers match
#
# Issue #379: the JSON lines are asked as the database's full-text index asks its text (SQLite's
# unicode61 words, porter stems, a keyword a phrase with its last word a prefix, the best
# CANDIDATES by bm25), so the two find the same over a vocabulary with hyphens, British and
# American spellings, inflections, prefixes, short words, digits, accents and Greek letters.

FAMILIES = [
    "beta-blocker; beta blockers; β-blocker; betablocker",
    "non-invasive; noninvasive; follow-up; follow up; followed; following",
    "haemorrhage; hemorrhage; haemorrhagic; anaemia; anemia; oesophageal; esophageal",
    "randomised; randomized; randomisation; randomly; centre; center; centred; centered",
    "tumour; tumours; tumoral; sulphate; sulfate; sulphonylurea; titre; titrated; titration",
    "behaviour; behavioural; organisation; organised; organ; analyse; analysed; analyses",
    "diabetes; diabetic; cardiac; cardiology; cardiomyopathy; cardiovascular",
    "valve; valves; valvular; study; studies; studied; refer; referred; referral; reference",
    "generalise; generalisation; general; generally; monitor; monitoring; monitored",
    "dose; doses; dosing; dosage; treat; treatment; treating; relate; relation; relative",
    "fibrosis; fibrillation; fibrin; abscess; abscesses; body; bodies; antibodies; agreed",
    "AF; INR; CKD; BP; HbA1c; eGFR; ≥65; 2.5 mg; 24-hour; 10 mg/kg; x-ray",
    "Sjögren; Sjogren; Ménière; naïve; naive; café-au-lait; α-glucosidase; µg; mcg",
]
VOCABULARY = [w for family in FAMILIES for w in family.split("; ")]
FILLER = [
    "the",
    "a",
    "in",
    "of",
    "with",
    "and",
    "or",
    "for",
    "to",
    "is",
    "be",
    "should",
    "may",
    "not",
    "at",
    "least",
    "than",
]


def made_up(rng, n):
    return " ".join(
        rng.choice(VOCABULARY) if rng.random() < 0.45 else rng.choice(FILLER) for _ in range(n)
    )


def larger_library(seed):
    """(header, lines) of six made-up documents: passages and rows of the vocabulary."""
    rng = random.Random(seed)
    docs = [
        {"tag": "Made up %d 2030" % d, "file": "m%d.pdf" % d, "sha": "%x" % (d + 10) * 16}
        for d in range(6)
    ]
    lines = [
        [rng.randrange(6), "p. %d" % rng.randint(1, 30), made_up(rng, rng.randint(4, 30))]
        for _ in range(150)
    ] + [[0, "p. 2", "— / —"]]  # a passage without a word
    for d, doc in enumerate(docs):
        parsed = [
            {"page": p, "text": made_up(rng, rng.randint(6, 20)), "section": "S"}
            for p in range(1, 9)
        ]
        recs = ei.rows_module().row_lines(d, doc["sha"], parsed, "graded")
        doc.update(rows=len(recs), rows_family="graded")
        doc["passages"] = sum(1 for line in lines if line[0] == d)
        lines += recs
    return ei.header_of("personal", "2031-01-01", docs), lines


def keyword(rng):
    w, r = rng.choice(VOCABULARY), rng.random()
    if r < 0.15 and len(w) > 6:
        return w[: rng.randint(4, len(w) - 1)]  # the start of a word
    if r < 0.3:
        return w.upper() if r < 0.22 else w.capitalize()
    return w + " " + rng.choice(VOCABULARY) if r < 0.45 else w  # a phrase


def fts5_words(texts):
    """Each text's words as SQLite's own full-text index holds them (fts5vocab)."""
    db = sqlite3.connect(":memory:")
    db.execute("create virtual table t using fts5(x, tokenize='%s')" % cme.FTS_TOKENIZE)
    db.execute("create virtual table v using fts5vocab(t, instance)")
    db.executemany("insert into t(rowid, x) values(?, ?)", list(enumerate(texts, 1)))
    out = {n: [] for n in range(1, len(texts) + 1)}
    for term, doc, _, at in db.execute("select term, doc, col, offset from v"):
        out[doc].append((at, term))
    db.close()
    return [[t for _, t in sorted(out[n])] for n in range(1, len(texts) + 1)]


def test_the_words_of_the_lines_are_the_database_words():
    rng = random.Random(379)
    texts = [
        "".join(rng.choice("aeiouyybcdlmnrstwxzgvéö") for _ in range(rng.randint(1, 14)))
        for _ in range(20000)
    ]
    texts += [made_up(rng, 30) for _ in range(300)] + VOCABULARY
    texts += ["q%sq q%sing" % (chr(c), chr(c)) for c in range(0x80, 0x530)]  # Latin to Cyrillic
    texts += ["sses ies eed yyed yying ational bli logi"]  # Porter's edge cases as SQLite has them
    # each word below tells one rule apart (#632's review): a private-use letter is a letter; a
    # word over 64 bytes is not stemmed; bytes outside ASCII are consonants (þ, æ, ö before é);
    # a doubled vowel stays doubled; -ousli, the measure of 1 with cvc
    texts += ["seeing callously émyþed suæing x biþé diiéd wtgeöbawiced q\ue000q"]
    texts += ["ab" * 31 + "ing"]
    folded = [cme.fold_text(t) for t in texts]
    assert [cme.fts_words(t) for t in folded] == fts5_words(folded)


@pytest.mark.parametrize("seed", [1, 2])
def test_the_lines_find_what_the_database_finds(tmp_path, monkeypatch, seed):
    """rows_of, candidates (with their cut at CANDIDATES), and the matching above them."""
    monkeypatch.setattr(cme, "CANDIDATES", 25)  # so that the cut by rank is met often
    header, lines = larger_library(seed)
    for form in ("db", "lines"):
        (tmp_path / form).mkdir()
    ei.write_db(str(tmp_path / "db" / "library.db"), header, lines)
    (tmp_path / "lines" / "library.jsonl.gz").write_bytes(ei.pack(header, lines))
    (db,), (plain,) = (cme.round_evidence(str(tmp_path / f)) for f in ("db", "lines"))
    assert (type(db).__name__, type(plain).__name__) == ("DbIndex", "LinesIndex")
    rng, every, cut = random.Random(seed + 100), set(range(6)), 0
    for _ in range(150):
        words = [keyword(rng) for _ in range(rng.randint(1, 4))]
        rungs = cme._rungs(words)
        ids = [[r[0]["id"] for r in ix.rows_of(every, rungs)] for ix in (db, plain)]
        assert ids[0] == ids[1], words
        (found, held), (want, want_held) = db.candidates(rungs), plain.candidates(rungs)
        assert held == want_held, words
        assert sorted(f[1:] for f in found) == sorted(f[1:] for f in want), words
        cut += len(found) == 25
        tag = header["documents"][rng.randrange(6)]["tag"]
        assert cme.match_passages([db], words, tag) == cme.match_passages([plain], words, tag)
        assert cme.match_rows([db], words, tag) == cme.match_rows([plain], words, tag), words
    assert cut > 10  # the cut was met


def test_a_keyword_in_most_passages_weighs_as_little_as_in_the_database(tmp_path, monkeypatch):
    """bm25's idf has a floor (1e-6) for a keyword in more than half the passages: the best
    CANDIDATES are then those of the rarer keyword, in the lines as in the database."""
    monkeypatch.setattr(cme, "CANDIDATES", 5)
    rng = random.Random(7)
    lines = []
    for n in range(40):
        words = [rng.choice(FILLER) for _ in range(rng.randint(3, 25))]
        words += ["sprocket"] * (n % 4 != 0) + ["flange"] * (n % 5 == 0) * rng.randint(1, 3)
        rng.shuffle(words)
        lines.append([n % 3, "p. %d" % (n + 1), " ".join(words)])
    docs = [{"tag": "Made up %d 2030" % d, "file": "m%d.pdf" % d, "passages": 1} for d in range(3)]
    header = ei.header_of("personal", "2031-01-01", docs)
    for form in ("db", "lines"):
        (tmp_path / form).mkdir()
    ei.write_db(str(tmp_path / "db" / "library.db"), header, lines)
    (tmp_path / "lines" / "library.jsonl.gz").write_bytes(ei.pack(header, lines))
    (db,), (plain,) = (cme.round_evidence(str(tmp_path / f)) for f in ("db", "lines"))
    rungs = cme._rungs(["sprocket", "flange"])
    (found, held), (want, want_held) = db.candidates(rungs), plain.candidates(rungs)
    assert held == want_held and held["sprocket"] > 20 and len(found) == 5
    assert sorted(f[1:] for f in found) == sorted(f[1:] for f in want)
    assert all("flange" in f[3] for f in want)  # the rarer keyword ranks them
