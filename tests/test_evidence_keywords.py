# SPDX-License-Identifier: MIT
"""Issue #552: `evidence-match` missed a library passage that a plain text search found. Two
causes, measured on the owner's library and the claims bank (the PR says how): a `--find`
written without `;` ("a b c") was one phrase that no passage holds word for word, and a keyword
in another form than the text's ("widgets" against "widget", "glimmered" against "glimmer")
was dropped by the matching's own check after the database's full-text index (which stems) had
found it. Every text here is made up; none is a guideline's."""

import pytest

from examples import cme
from test_evidence import ei
from test_work_folder import Round

DOC = {"tag": "ZZ zorbulance 2031", "title": "Zorbulance", "year": 2031, "passages": 4}
OTHER = {"tag": "QQ quill 2030", "title": "Quills", "year": 2030, "passages": 1}
LIBRARY = (
    {
        "kind": "evidence_index",
        "built": "2031-01-02",
        "source": "personal",
        "documents": [DOC, OTHER],
    },
    [
        [0, "p. 3", "A zorbulant deficit is looked for when the quillotine count stays low."],
        [0, "p. 4", "Glimmer the flange before the sprocket test; repeat it in plexus cases."],
        [0, "p. 7", "Zentrosine and blorklesome readings are noted with the flange."],
        [0, "p. 9", "An unflorbized gadget is kept apart from the sprocket."],
        [1, "p. 2", "Quill counts are taken weekly; the flange is not glimmered here."],
    ],
)


@pytest.fixture(params=["lines", "database"])
def library(request, tmp_path):
    header, rows = LIBRARY
    if request.param == "lines":
        return [cme.LinesIndex("personal", header, rows)]
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    ei.write_db(str(tmp_path / "library.db"), header, rows)
    db, read = cme.open_db(str(tmp_path))
    return [cme.DbIndex("personal", read, db)]


def pages(found):
    return [(p["tag"], p["locator"]) for p in found]


@pytest.mark.parametrize(
    "words, page",
    [
        (["zorbulants", "quillotine"], "p. 3"),  # -s
        (["zorbulant", "quillotine counts"], "p. 3"),  # the last word of a phrase
        (["glimmering", "sprocket"], "p. 4"),  # -ing
        (["glimmered", "sprocket"], "p. 4"),  # -ed
        (["flanges", "sprockets"], "p. 4"),
        (["unflorbised", "sprocket"], "p. 9"),  # -ed after a British -is-: still either spelling
        (["unflorbising", "gadget"], "p. 9"),
    ],
)
def test_a_keyword_in_another_form_finds_the_text_in_every_reader(library, words, page):
    found, need = cme.match_passages(library, words, tag="ZZ zorbulance 2031")
    assert need == 2 and pages(found)[0] == ("ZZ zorbulance 2031", page)
    assert found[0]["matched"] == words  # the keywords as the checker wrote them


@pytest.mark.parametrize(
    "keyword, root",
    [
        ("zorbulants", "zorbulant"),  # -s
        ("zorbulancies", "zorbulanc"),  # -ies
        ("Glimmering", "glimmer"),  # -ing, in any case
        ("glimmered", "glimmer"),  # -ed
        ("plexuses", "plexus"),  # -es, once
        ("blorked", "blork"),  # five letters left: long enough
        ("trobes", "trobe"),  # "trob" is short for -es: then -s, which leaves enough
        ("cases", "cases"),  # "cas", "case": four or fewer left: kept as written
        ("toked", "toked"),
        ("zentrosis", "zentrosis"),  # -is is no plural: never "zentrosi" (would find "zentrosine")
        ("blorkless", "blorkless"),  # -ss neither: never "blorkles" (would find "blorklesome")
        ("plexus", "plexus"),  # -us neither
        ("quillotines count", "quillotines count"),  # only the last word, and "count" has none
        ("heparin-induced", "heparin induc"),  # hyphens as spaces, as the matching reads them
        ("unflorbised", "unflorbi"),  # not "unflorbis": -is- is read as -is- or -iz- only before
        ("unflorbizing", "unflorbi"),  # a vowel, so the root stops before it
    ],
)
def test_a_keyword_stands_for_its_forms_by_its_last_words_root(keyword, root):
    assert cme.keyword_root(keyword) == root


def test_a_word_that_is_no_inflected_form_finds_no_longer_word(library):
    assert cme.match_passages(library, ["zentrosis", "blorkless"])[0] == []
    assert cme.match_passages(library, ["zentrosine", "blorklesome"])[0] != []


def test_the_rows_of_the_tagged_document_find_another_form_too(tmp_path):
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    header, rows = LIBRARY
    row = {"id": "abc:1", "page": 4, "number": "1", "section": "Flanges", "source": "rule"}
    lines = rows + [[0, "p. 4", "Glimmer the flange before each sprocket test.", row]]
    head = dict(header, documents=[dict(DOC, rows=1), OTHER])
    for form in ("lines", "database"):
        if form == "lines":
            index = [cme.LinesIndex("personal", head, lines)]
        else:
            ei.write_db(str(tmp_path / "library.db"), head, lines)
            db, read = cme.open_db(str(tmp_path))
            index = [cme.DbIndex("personal", read, db)]
        got = cme.match_rows(index, ["glimmering", "flanges"], "ZZ zorbulance 2031")
        assert [r["row"] for r in got] == ["abc:1"], form
        assert got[0]["matched"] == ["glimmering", "flanges"]


# ---------------------------------------------------------------- the command


@pytest.fixture
def work(tmp_path):
    rnd = Round(tmp_path).setup()
    rnd.start()
    return rnd


def test_a_find_without_a_semicolon_is_read_as_words(work):
    """The issue's own call: several words with no `;` between them. It was one phrase, which
    no passage held word for word, so nothing came back; each word is now a keyword."""
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    header, rows = LIBRARY
    ei.write_db(work.p("library.db"), header, rows)
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=zorbulant quillotine sprocket",
        "--find", "2=zorbulant; quillotine count",
        "--find", "3=quillotine count",
    )  # fmt: skip
    one, two, three = out["claims"]
    assert one["need"] == 2 and one["found"][0]["locator"] == "p. 3"
    assert one["found"][0]["matched"] == ["zorbulant", "quillotine"]
    # with a `;` the keywords are as written: a phrase stays a phrase
    assert two["found"][0]["matched"] == ["zorbulant", "quillotine count"]
    # one phrase without a `;`: its words, each a keyword
    assert three["need"] == 2 and three["found"][0]["matched"] == ["quillotine", "count"]
    assert cme.claim_words("a b; c") == ["a b", "c"]
    assert cme.claim_words(" a  b ") == ["a", "b"]
    assert cme.claim_words("heparin-induced  thrombo") == ["heparin-induced", "thrombo"]
