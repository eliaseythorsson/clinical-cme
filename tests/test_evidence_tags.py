# SPDX-License-Identifier: MIT
"""Issue #750: a guideline the learner's library held in full was read from the web, cut off. The
claim named five sources on one line; of several `--tag`s only the last was kept, and several in
one were looked for as one name, so the guideline was never searched. "NICE NG9" without its year
matched nothing either, a guideline that holds none of a claim's keywords gave no sign of it, and
a common keyword's best passages (of all documents) could leave out the tagged guideline's. Every
text and tag here is made up; none is a guideline's."""

import json

import pytest

from examples import cme
from test_evidence import ei
from test_evidence_ladder import TAG, library, match, pregnancy_rid, small_files_only
from test_work_folder import Round

HELD = "NICE NG9 2031"
OTHER = "QQ quill 2030"
DOCS = [
    {
        "tag": HELD,
        "title": "Zorbulance",
        "year": 2031,
        "passages": 3,
        "rows": 2,
        "url": "https://z",
    },
    {"tag": OTHER, "title": "Quills", "year": 2030, "passages": 1, "rows": 0},
    {"tag": "NICE NG9 2021", "title": "Zorbulance, old", "year": 2021, "passages": 1, "rows": 0},
    {"tag": "NICE NG12 2015, updated 2026", "title": "Plexus", "year": 2015, "passages": 1},
    {"tag": "ZE-ZM plexus 2019, expedited update 2023", "title": "Z", "year": 2019, "passages": 1},
    {"tag": "NICE NG7", "title": "No year in its tag", "year": 2019, "passages": 1},
    {"tag": "ZC ZR PH 2022", "title": "PH", "year": 2022, "passages": 1},
    {"tag": "ZC flange and sprocket 2025", "title": "F", "year": 2025, "passages": 1},
    {"tag": "QQ quill 2030 and ZF 2031", "title": "Joint", "year": 2031, "passages": 1},
    {"tag": "RR listed 2032", "title": "Listed only", "year": 2032, "url": "https://r"},
]
LINES = [
    [0, "p. 3", "The flange is glimmered before the sprocket is set."],
    [0, "p. 4", "A sprocket is kept with its flange."],
    [0, "p. 6", "Zorbulance is looked for early."],
    [1, "p. 2", "Quills: the flange stands by the sprocket; blorkin on alternate days, tepid."],
    [2, "p. 1", "An old flange and an old sprocket."],
    [3, "p. 1", "The plexus flange and its sprocket."],
    [0, "p. 3", "Glimmer the flange, then the sprocket.", {"id": "z:3:1", "page": 3, "number": "1.1"}],
    [0, "p. 6", "Look for zorbulance.", {"id": "z:6:1", "page": 6, "number": "1.2"}],
]  # fmt: skip
HEAD = {"kind": "evidence_index", "built": "2031-01-02", "source": "personal", "documents": DOCS}
WORDS = "flange; sprocket"
DRUG = "blorkin; alternate days; tepid"  # words the held guideline never uses


@pytest.fixture(params=["lines", "database"])
def folder(request, tmp_path):
    if request.param == "lines":
        (tmp_path / "library.jsonl.gz").write_bytes(ei.pack(HEAD, LINES))
    elif not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    else:
        ei.write_db(str(tmp_path / "library.db"), HEAD, LINES)
    return str(tmp_path)


def ask(folder, capsys, words, *tags, **more):
    args = ["evidence-match", "--work", folder, "--find", "5=" + words]
    for tag in tags:
        args += ["--tag", "5=" + tag]
    for row in more.get("rows", ()):
        args += ["--row", "5=" + row]
    cme.main(args)
    out = json.loads(capsys.readouterr().out)
    return out, out["claims"][0]


def got(claim):
    return [r["row"] for r in claim.get("rows") or []], [
        (p["tag"], p["locator"]) for p in claim["found"]
    ]


FIVE = ["Unheld formulary", "NICE NG9 2031", "ZB 2014", "ZG 2019", "Product text"]


@pytest.mark.parametrize(
    "tags",
    [
        FIVE,  # repeated: before, the last one alone was searched
        FIVE[::-1],
        ["; ".join(FIVE)],  # in one: before, looked for as one name
        [", ".join(FIVE)],
        ["Unheld formulary, NICE NG9 (2031)", "ZB 2014; ZG 2019"],
    ],
)
def test_the_held_guideline_is_searched_wherever_the_line_names_it(folder, capsys, tags):
    _, alone = ask(folder, capsys, WORDS, HELD)
    out, claim = ask(folder, capsys, WORDS, *tags)
    assert got(claim) == got(alone) == (["z:3:1"], [(HELD, "p. 4"), (HELD, "p. 3")])
    assert claim["document"] == alone["document"]
    by = {s["tag"].replace("(", "").replace(")", ""): s for s in claim["searched"]}
    held = by.pop(HELD)
    assert (held["in"], held["rows"], held["passages"], held["url"]) == (
        ["personal"], 1, 2, "https://z",
    )  # fmt: skip
    assert by and all((s["in"], s["rows"], s["passages"]) == ([], 0, 0) for s in by.values())
    assert "ask_again" not in out  # it answered, and what no index holds cannot be asked


def test_each_held_guideline_gives_its_own_rows_and_passages(folder, capsys):
    _, claim = ask(folder, capsys, WORDS, OTHER, HELD)
    assert got(claim) == (["z:3:1"], [(OTHER, "p. 2"), (HELD, "p. 4"), (HELD, "p. 3")])
    # one that is silent does not bring other documents in beside one that answers
    _, claim = ask(folder, capsys, DRUG, HELD, OTHER)
    assert got(claim) == ([], [(OTHER, "p. 2")])
    # named twice, in two forms: once
    _, claim = ask(folder, capsys, WORDS, HELD, "NG9")
    assert got(claim) == (["z:3:1"], [(HELD, "p. 4"), (HELD, "p. 3")])


def test_a_held_guideline_without_the_keywords_is_to_be_asked_again(folder, capsys):
    out, claim = ask(folder, capsys, DRUG, *FIVE)
    assert claim["rows"] == [] and [p["tag"] for p in claim["found"]] == [OTHER]
    assert out["ask_again"] == [{"key": "5", "tag": HELD}]
    assert "before any web route" in out["ask_again_how"]
    # rows alone, or passages alone, are an answer
    _, claim = ask(folder, capsys, "zorbulance; early", HELD)
    assert [claim["searched"][0][k] for k in ("rows", "passages")] == [0, 1]
    assert "ask_again" not in ask(folder, capsys, "zorbulance; early", HELD)[0]
    out, claim = ask(folder, capsys, "glimmer; then", HELD)
    assert [claim["searched"][0][k] for k in ("rows", "passages")] == [1, 0]
    assert "ask_again" not in out
    # its own words, in a `--find` of their own beside the drug's
    cme.main(
        ["evidence-match", "--work", folder, "--find", "5=" + DRUG, "--find", "5=zorbulance"]
        + ["--tag", "5=" + HELD]
    )
    out = json.loads(capsys.readouterr().out)
    both = out["claims"]
    assert "ask_again" not in out  # the claim's other `--find` was answered there
    assert [got(c)[0] for c in both] == [[], ["z:6:1"]]


@pytest.mark.parametrize(
    "written, listed",
    [
        ("NICE NG9", HELD),  # no year: the newest
        ("ng9", HELD),
        ("NG 9 (zorbulance)", HELD),
        ("NICE NG9 2025", HELD),  # an edition the library's is newer than
        ("NICE NG9 2021", "NICE NG9 2021"),  # held as written
        ("NICE NG9 2035", None),  # newer than any held: never settled from an older one
        ("NICE NG99", None),
        ("NICE CG9", None),
        ("NICE", None),
        ("QQ quill", OTHER),
        ("QQ quill 2029", None),  # another edition, and no number to know it by
        ("QQ", None),
        ("NICE NG12 2015, updated 2026", "NICE NG12 2015, updated 2026"),
        ("NICE NG12 2015, updated 2025", "NICE NG12 2015, updated 2026"),  # one tag, not two
        ("...", None),
        # an update later than the edition held is another edition
        ("ZC ZR PH 2022, focused update 2027", None),
        ("ZC ZR PH 2022, new advice 2027", None),
        ("NICE NG9, last updated 2035", None),
        ("NICE NG9 2031, revised 2035", None),
        ("NICE NG9; updated 2035", None),
        ("NICE NG9, March 2035", None),
        ("NICE NG9 and 2035 update", None),
        ("NICE NG9, zorbulance deficiency 2035", None),
        ("NICE NG9 and zorbulance deficiency 2035", None),
        ("NICE NG9 (2035, first 2031)", None),
        ("NICE NG9, March 2031", HELD),
        # initials before a year are no NICE number, nor a series NICE is not named with
        ("ZA PH 2022", None),
        ("NICE PH 2022", None),
        ("ZA PH 12", None),
        ("NICE NG9 or NG7", None),  # two numbers: not known which
        ("NICE NG7 2019", "NICE NG7"),  # the document's own year, where its tag has none
        ("NICE NG7 2018", "NICE NG7"),
        ("NICE NG7 2020", None),
        # one tag that holds a break itself
        ("ZE-ZM plexus 2019, expedited update 2023", "ZE-ZM plexus 2019, expedited update 2023"),
        ("ZC flange and sprocket 2025", "ZC flange and sprocket 2025"),
        ("ZC/ZR PH 2022", "ZC/ZR PH 2022"),
        ("ZC flange and sprocket 2020", None),
        ("QQ quill, zorbulance 2035", None),
        ("QQ quill, ZR 2035", None),  # whose year it is cannot be said
        ("Oral blorkin, with tepid flanges, and quills: a cohort", None),
    ],
)
def test_the_tag_a_line_writes_and_the_one_it_is_listed_under(written, listed):
    index = [cme.LinesIndex("personal", HEAD, LINES)]
    assert cme.held_tag(index, written) == listed
    assert [x for _, x in cme.claim_tags(index, written)] == ([] if written == "..." else [listed])


PLEXUS = "ZE-ZM plexus 2019, expedited update 2023"
FLANGE = "ZC flange and sprocket 2025"


@pytest.mark.parametrize(
    "line, named",
    [
        ("NG9 and NG12", [("NG9", HELD), ("NG12", DOCS[3]["tag"])]),
        ("NICE NG9 2031/NG12", [(HELD, HELD), ("NG12", DOCS[3]["tag"])]),
        ("NG9 + QQ quill 2030", [("NG9", HELD), (OTHER, OTHER)]),
        ("NG9 & the QQ quill 2030", [("NG9", HELD), (OTHER, OTHER)]),
        ("Formulary and NICE NG9", [("Formulary", None), ("NICE NG9", HELD)]),
        ("ZA/ZB plexus 2020 and QQ quill 2030", [("ZA/ZB plexus 2020", None), (OTHER, OTHER)]),
        (f"Formulary, {PLEXUS}, NG9", [("Formulary", None), (PLEXUS, PLEXUS), ("NG9", HELD)]),
        (f"{PLEXUS}, and NG9", [(PLEXUS, PLEXUS), ("NG9", HELD)]),
        (f"NG9; {FLANGE}", [("NG9", HELD), (FLANGE, FLANGE)]),
        (f"{FLANGE} and NG9", [(FLANGE, FLANGE), ("NG9", HELD)]),
        (f"Formulary, {FLANGE}", [("Formulary", None), (FLANGE, FLANGE)]),
        ("Formulary, QQ quill", [("Formulary", None), ("QQ quill", OTHER)]),
        ("QQ quill, ZB", [("QQ quill", OTHER), ("ZB", None)]),
        ("NG9,  QQ quill 2030 ", [("NG9", HELD), (OTHER, OTHER)]),  # no space kept
        ("  NICE NG9 2031", [(HELD, HELD)]),
        ("QQ quill 2030, product text 2029", [(OTHER, OTHER), ("product text 2029", None)]),
        ("QQ quill 2030, product text", [(OTHER, OTHER), ("product text", None)]),
        ("ZC ZR PH 2022, focused update 2027, NG9",
         [("ZC ZR PH 2022, focused update 2027", None), ("NG9", HELD)]),
        ("QQ quill 2030 and ZF 2031, NG9",
         [("QQ quill 2030 and ZF 2031", "QQ quill 2030 and ZF 2031"), ("NG9", HELD)]),
        ("Formulary; product text", [("Formulary", None), ("product text", None)]),
        ("NG9, zorbulance", [("NG9, zorbulance", HELD)]),
        ("ZA/plexus NG9", [("ZA/plexus NG9", HELD)]),
        # what follows is no guideline of its own: looked for whole, and said to be
        ("NG9 and product text", [("NG9 and product text", HELD)]),
        ("ZA/QQ quill 2030", [("ZA/QQ quill 2030", None)]),
    ],
)  # fmt: skip
def test_a_line_is_cut_only_where_two_guidelines_are_named(line, named):
    assert cme.claim_tags([cme.LinesIndex("personal", HEAD, LINES)], line) == named


@pytest.mark.parametrize(
    "tag, number",
    [("NICE PH 2022", None), ("ZA PH 12", None), ("NICE PH 12", "ph12"), ("ng 9", "ng9"),
     ("NICE TA1026", "ta1026"), ("NG9 NG7", None), ("NG9, NG9", "ng9")],
)  # fmt: skip
def test_the_nice_number_of_a_tag(tag, number):
    assert cme._nice_number(tag) == number


def test_searched_names_the_listed_tag_and_a_document_without_text(folder, capsys):
    _, claim = ask(folder, capsys, WORDS, "NG9", "RR listed 2032")
    assert claim["searched"] == [
        {"tag": "NG9", "as": HELD, "in": ["personal"], "rows": 1, "passages": 2, "url": "https://z"},
        {"tag": "RR listed 2032", "in": [], "rows": 0, "passages": 0, "url": "https://r"},
    ]  # fmt: skip
    _, claim = ask(folder, capsys, WORDS, OTHER)
    assert "url" not in claim["searched"][0]  # none listed
    out, claim = ask(folder, capsys, WORDS, "RR listed 2032")
    assert "ask_again" not in out and claim["document"]["indexed"] is False
    _, claim = ask(folder, capsys, WORDS)
    assert "searched" not in claim


def test_a_cited_row_is_of_any_guideline_the_line_names(folder, capsys):
    _, claim = ask(folder, capsys, WORDS, *FIVE, rows=["z:6:1"])
    assert claim["cited"][0]["tag_cited"] is True
    _, claim = ask(folder, capsys, WORDS, "ZB 2014", OTHER, rows=["z:6:1"])
    assert claim["cited"][0]["tag_cited"] is False


def test_a_cited_row_is_stale_for_a_later_edition_wherever_the_line_names_it():
    index = [cme.LinesIndex("personal", HEAD, LINES)]
    seen = cme.Confirmations([{"row": "z:3:1", "sha": "z", "tag": HELD, "date": "2031-02-01"}])

    def status(*tags):
        return cme.cited_row(index, "z:3:1", ["flange"], list(tags), seen)["status"]

    assert status("ZB 2014", HELD) == "confirmed"
    assert status("ZB 2014", "NICE NG9 2035") == "stale"
    for later in ("NICE NG9 2031, revised 2035", "NG9 (zorbulance), March 2035"):
        assert status(later) == "stale"
    assert status("NICE NG9 2031, revised 2031") == "confirmed"
    assert cme.newer_edition("ZC ZR PH 2022, focused update 2027", "ZC ZR PH 2022")
    assert cme.newer_edition("NICE NG7 2020", "NICE NG7", 2019)
    assert not cme.newer_edition("NICE NG7 2019", "NICE NG7", 2019)
    assert not cme.newer_edition("updated 2027", "2022")


@pytest.mark.parametrize("mark", [{"source": "rule+ai"}, {"confirmed": True}, {}])
def test_a_row_of_a_tag_without_its_year_is_stale_by_its_documents_year(mark):
    doc = {"tag": "NICE NG7", "year": 2019, "sha": "s"}
    row = dict({"id": "s:1:1"}, **mark)
    seen = [] if mark else [{"row": "s:1:1", "sha": "s", "tag": "NICE NG7", "date": "2031-02-01"}]
    trust = cme.Confirmations(seen).status
    head = dict(HEAD, documents=[dict(doc, rows=1)])
    index = [cme.LinesIndex("personal", head, [[0, "p. 1", "Flange.", dict(row, page=1)]])]
    tags = ["ZB 2014", "NICE NG7 2020"]
    got = cme.cited_row(index, "s:1:1", ["flange"], tags, cme.Confirmations(seen))
    assert (got["status"], got["tag_cited"]) == ("stale", False)
    assert trust(row, doc, "NICE NG7 2020")[0] == "stale"
    assert trust(row, doc, "NICE NG7 2019")[0] in ("agreed", "confirmed")


def test_the_tagged_guideline_is_weighed_whole_whatever_the_other_documents_hold(tmp_path):
    """Common keywords: more passages of other documents than a claim's candidates outrank the
    tagged guideline's one."""
    many = [[1, "p. %d" % n, "Flange sprocket."] for n in range(1, cme.CANDIDATES + 5)]
    lines = many + [[0, "p. 8", "The flange " + "of the long casing " * 30 + "and its sprocket."]]
    indexes = [cme.LinesIndex("personal", HEAD, lines)]
    if ei.has_fts5():
        ei.write_db(str(tmp_path / "library.db"), HEAD, lines)
        db, read = cme.open_db(str(tmp_path))
        indexes.append(cme.DbIndex("personal", read, db))
    for index in indexes:
        found, _ = cme.match_passages([index], ["flange", "sprocket"], HELD)
        assert [(p["tag"], p["locator"]) for p in found] == [(HELD, "p. 8")]
        assert len(index.candidates(cme._rungs(["flange"]))[0]) == cme.CANDIDATES


@pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")
def test_of_several_guidelines_one_the_small_files_lack_is_a_miss(tmp_path):
    """A confirmed row of one guideline does not settle what the claim takes from another, which
    the library may hold though its topic cards do not."""
    work = Round(tmp_path)
    rid = pregnancy_rid(library(work))
    small_files_only(work, confirm=[rid])
    assert "misses" not in match(work, "sprocket therapy; pregnancy")
    out = work.run_json(
        "evidence-match", "--work", work.path, "--find", "1=sprocket therapy; pregnancy",
        "--tag", "1=" + TAG, "--tag", "1=ZB 2014",
    )  # fmt: skip
    assert out["misses"] == ["1"] and out["library"] == "not brought in"
    # a claim that names one guideline is settled by its confirmed row, as before
    out_one = work.run_json(
        "evidence-match", "--work", work.path, "--find", "1=sprocket therapy; pregnancy",
        "--tag", "1=ZB 2014", "--row", "1=" + rid,
    )  # fmt: skip
    assert out_one["claims"][0]["cited"][0]["status"] == "confirmed" and "misses" not in out_one
    silent = match(work, "zebra; paddock")
    assert silent["claims"][0]["searched"][0]["in"] == ["cards"]
    assert silent["misses"] == ["1"] and "ask_again" not in silent
    assert "ask_again" not in out  # the cards are a part of the library: no silence to act on
