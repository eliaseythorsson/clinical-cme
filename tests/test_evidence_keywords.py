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

DOC = {"tag": "ZZ zorbulance 2031", "title": "Zorbulance", "year": 2031, "passages": 5}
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
        [0, "p. 11", "Each zorpy reading is set against the center gauge."],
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
        (["zorpies", "gauges"], "p. 11"),  # -ies: the -y form too, where the root is short
        (["zorpy", "centres"], "p. 11"),  # a British -re: its e kept, so either spelling counts
    ],
)
def test_a_keyword_in_another_form_finds_the_text_in_every_reader(library, words, page):
    found, need = cme.match_passages(library, words, tag="ZZ zorbulance 2031")
    assert need == 2 and pages(found)[0] == ("ZZ zorbulance 2031", page)
    assert found[0]["matched"] == words  # the keywords as the checker wrote them


@pytest.mark.parametrize(
    "keyword, forms",
    [
        ("zorbulants", ["zorbulant"]),  # -s
        ("zorbulancies", ["zorbulanci", "zorbulancy"]),  # -ies: "-i-" as in "-ied", and "-y"
        ("zorpies", ["zorpi", "zorpy"]),  # never "zorpi" alone, which would not find "zorpy"
        ("zopies", ["zopie", "zopy"]),  # "zopi" is short: then -s; "zopy" a whole word
        ("ties", ["ties"]),  # no -y form of one letter
        ("Glimmering", ["glimmer"]),  # -ing, in any case
        ("glimmered", ["glimmer"]),  # -ed
        ("plexuses", ["plexus"]),  # -es, once
        ("blorked", ["blork"]),  # five letters left: long enough
        ("trobes", ["trobe"]),  # "trob" is short for -es: then -s, which leaves enough
        ("zentres", ["zentre"]),  # -res after a consonant: only -s, so "zenter" counts too
        ("zentred", ["zentre"]),  # and only -d
        ("blorkers", ["blorker"]),  # -ers: no British -re, the plain -s
        ("blorkured", ["blorkur"]),  # a vowel before the r: -ed as any other
        ("zoferred", ["zoferr"]),  # a doubled r is no British -re: -ed as any other ("zoferral")
        ("zoferres", ["zoferr"]),  # nor before -es: the root, which still finds "zoferre"
        ("cases", ["cases"]),  # "cas", "case": four or fewer left: kept as written
        ("toked", ["toked"]),
        ("zentrosis", ["zentrosis"]),  # -is is no plural: never "zentrosi" (finds "zentrosine")
        ("blorkless", ["blorkless"]),  # -ss neither: never "blorkles" (finds "blorklesome")
        ("plexus", ["plexus"]),  # -us neither
        ("quillotines count", ["quillotines count"]),  # only the last word; "count" has none
        ("sprocket cases", ["sprocket cases"]),  # and its own length, not the phrase's
        ("quillotine counts", ["quillotine count"]),
        ("heparin-induced", ["heparin induc"]),  # hyphens as spaces, as the matching reads them
        ("unflorbised", ["unflorbi"]),  # not "unflorbis": -is- is read as -is- or -iz- only
        ("unflorbizing", ["unflorbi"]),  # before a vowel, so the root stops before it
    ],
)
def test_a_keyword_stands_for_its_forms_by_its_last_words_root(keyword, forms):
    assert cme.keyword_forms(keyword) == forms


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


def test_a_cited_rows_page_is_cut_round_a_keyword_in_another_form(tmp_path):
    """`cited_row` gives the passage of the row's page round the claim's keywords: by their
    forms too, as the matching finds them (a survivor of the review of #587)."""
    header, rows = LIBRARY
    row = {"id": "abc:1", "page": 4, "number": "1", "section": "Flanges", "source": "rule"}
    filler = "Zentrosine readings are noted on the blorkle card. " * 60  # past EVIDENCE_PASSAGE
    lines = rows + [
        [0, "p. 4", filler + "Glimmer the flange twice before the sprocket test."],
        [0, "p. 4", "Glimmer the flange twice.", row],
    ]
    head = dict(header, documents=[dict(DOC, rows=1), OTHER])
    forms = ["lines"] + (["database"] if ei.has_fts5() else [])
    for form in forms:
        if form == "lines":
            index = [cme.LinesIndex("personal", head, lines)]
        else:
            ei.write_db(str(tmp_path / "library.db"), head, lines)
            db, read = cme.open_db(str(tmp_path))
            index = [cme.DbIndex("personal", read, db)]
        got = cme.cited_row(
            index, "abc:1", ["glimmering", "flanges"], DOC["tag"], cme.Confirmations([])
        )
        text = got["passage"]["text"]
        assert text.startswith("… ") and "Glimmer the flange twice before" in text, form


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


@pytest.mark.parametrize(
    "text, words",
    [
        ("a b c", ["a", "b", "c"]),  # no `;`: each word a keyword
        (" a  b ", ["a", "b"]),
        ("heparin-induced  thrombo", ["heparin-induced", "thrombo"]),
        ("a b; c", ["a b", "c"]),  # a `;`: keywords and phrases as written
        ("a b;", ["a b"]),  # a trailing `;`: one exact phrase, the documented way to ask one
        (";a b", ["a b"]),  # nor is a separator ever part of a keyword
        ("one;", ["one"]),
        ("a  b ;  ", ["a b"]),
        ("a; ;b;;", ["a", "b"]),  # empty keywords dropped
        ("a b\nc", ["a b", "c"]),  # a new line separates as a `;` does (as `split_words` reads)
        (";", []),  # no keyword: the command stops
        ("", []),
    ],
)
def test_a_find_is_words_without_a_semicolon_and_phrases_with_one(text, words):
    assert cme.claim_words(text) == words


def test_a_trailing_semicolon_asks_for_one_exact_phrase(work):
    """M1 of the review of #587: `'k=a b;'` was split on its spaces, leaving "b;" a keyword no
    text holds, so nothing came back where main answered. A trailing `;` now asks for the one
    phrase, word for word."""
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    header, rows = LIBRARY
    ei.write_db(work.p("library.db"), header, rows)
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=quillotine count;",
        "--find", "2=count quillotine;",
    )  # fmt: skip
    one, two = out["claims"]
    assert one["need"] == 1 and one["found"][0]["locator"] == "p. 3"
    assert one["found"][0]["matched"] == ["quillotine count"]
    assert two["need"] == 1 and two["found"] == []  # the words, but not side by side


def test_a_short_last_word_or_a_number_finds_no_longer_one_in_any_reader(tmp_path):
    header = dict(LIBRARY[0], documents=[OTHER])
    rows = [
        [0, "p. 1", "The group and the panel met on quillotine use."],
        [0, "p. 2", "Group A quillotine is given in stage 3a only."],
        [0, "p. 3", "In stage 30 of the quillotine the grouping ends."],
    ]
    indexes = [cme.LinesIndex("personal", header, rows)]
    if ei.has_fts5():
        ei.write_db(str(tmp_path / "library.db"), header, rows)
        db, read = cme.open_db(str(tmp_path))
        indexes.append(cme.DbIndex("personal", read, db))
    for index in indexes:
        for words in (["group A", "quillotine"], ["stage 3", "quillotine"]):
            found, _ = cme.match_passages([index], words, tag=None)
            assert [p["locator"] for p in found] == ["p. 2"], (index.form, words)


@pytest.mark.parametrize(
    "keyword, phrase",
    [
        ("quillotine", '"quillotine" *'),
        ("stage 3", '"stage 3" *'),  # 3a is found; 30, fetched too, is dropped by the check
        ("group A", '"group a"'),  # not every "group and …" among the best candidates
        ("class II", '"class ii"'),
        ("TB", '"tb"'),
    ],
)
def test_the_full_text_search_asks_for_what_the_check_after_it_keeps(keyword, phrase):
    assert cme._phrase(keyword) == phrase
