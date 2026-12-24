# SPDX-License-Identifier: MIT
"""Issue #807: corrections, retractions and old reviews. The real commands on a made-up library and
a made-up bank, PubMed's answers from a file; one test reads PubMed's own form, made up."""

import contextlib
import http.client
import io
import json
import urllib.parse

import pytest

from conftest import load_script
from examples import cme
from test_evidence import ei
from test_library_articles import (
    DAY,
    FACTS,
    Bench,
    github,  # noqa: F401 - an autouse fixture
    la,
    only,
)
from test_library_records import GUIDE, REVIEW

aw = load_script("article_watch")

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

PAPER = {"pmid": "777", "doi": "10.1234/spr.2030.7", "types": ["Review"], "notices": []}
WEB = {"pmid": "900", "doi": "10.5555/web.1", "types": [], "notices": []}


class Watch(Bench):
    """The library's review with three claims in the bank, and one claim a round read on the web."""

    def __init__(self, tmp):
        super().__init__(tmp)
        self.add("WS widgets 2031.txt", GUIDE)
        self.build()
        self.read("r.txt", REVIEW, type="review", points=["WID-01a#2"], subtopics=["GIZ-01a"])
        m = only(self.ready())
        self.mine = self.write(m, FACTS)
        self.judge(self.mine)
        self.run("file")
        web = dict(self.claims()[0], id="web-1", point="WID-01a", origin="round", anchor="a b",
                   url="https://journal.example/doi/full/10.5555/web.1", type="trial", tier=2,
                   rests_on=["pmid:777"], kind="dose", standing="signed", signed=DAY,
                   source={"title": "A web trial", "body": "J", "year": 2029})  # fmt: skip
        web.pop("endorsed")
        path = self.bank / "claims" / "WID" / "WID-01a.jsonl"
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(web) + "\n")
        self.answers = {
            "pmid:777": PAPER,
            "doi:10.1234/spr.2030.7": PAPER,
            "doi:10.5555/web.1": WEB,
        }

    def watch(self, command, *args, day="2031-03-03"):
        given, out = self.tmp / "answers.json", self.tmp / "results.json"
        given.write_text(json.dumps(self.answers), encoding="utf-8")
        args = {
            "check": ["--index", self.dir / "_index", "--bank", self.bank, "--out", out,
                      "--today", day, "--pubmed", given],
            "looks": ["--index", self.dir / "_index", "--bank", self.bank, "--out", out,
                      "--today", day, "--pubmed", given],
            "file": [out, "--bank", self.bank, "--date", day],
            "file-looks": [out, "--bank", self.bank, "--date", day],
            "due": [self.bank],
        }[command] + list(args)  # fmt: skip
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            aw.main([command, *map(str, args)])
        return json.loads(printed.getvalue())

    def notice(self, key, paper, kind, pmid):
        told = dict(paper, notices=[{"kind": kind, "notice": pmid}])
        for k, v in self.answers.items():
            if v is paper or (v or {}).get("pmid") == paper["pmid"]:
                self.answers[k] = told
        assert key in self.answers

    def standing(self):
        return {c["id"]: c["standing"] for c in self.claims()}


@pytest.fixture
def watch(tmp_path):
    return Watch(tmp_path)


def test_every_paper_is_asked_about_and_a_clean_one_changes_nothing(watch):
    before = watch.standing()
    said = watch.watch("check")
    assert (said["papers"], said["answered"], said["no_answer"]) == (2, 2, 0)
    assert said["retracted"] == said["corrected"] == []
    assert watch.watch("file")["lapsed"] == [] and watch.standing() == before


def test_a_retraction_lapses_every_claim_of_the_document_and_no_other(watch):
    watch.notice("pmid:777", PAPER, "retraction", "801")
    said = watch.watch("check")
    assert said["retracted"] == [{"source": ["r.txt"], "claims": 3}]
    said = watch.watch("file")
    assert said["lapsed"] == sorted(watch.mine) and said["to_read_again"] == ["web-1"]
    assert watch.standing() == dict({i: "lapsed" for i in watch.mine}, **{"web-1": "signed"})
    for c in watch.claims():
        assert cme.claim_problems(c) == []
    bank = cme.new_bank([cme.claim_record(c) for c in watch.claims()])
    uses = cme.claim_uses(bank, watch.mine[0])
    assert not (uses["key"] or uses["card"] or uses["teach"])
    # and the article gives no new ones, though a sub-topic of it were still to be read
    (watch.bank / "passes" / "documents.jsonl").unlink()
    said = watch.run("select")
    assert said["chosen"] == [] and {"file": "r.txt", "why": "retracted"} in said["wait"]


def test_a_retracted_web_paper_loses_its_signature_with_its_claim(watch):
    watch.notice("doi:10.5555/web.1", WEB, "retraction", "802")
    watch.watch("check")
    assert watch.watch("file")["lapsed"] == ["web-1"]
    (web,) = [c for c in watch.claims() if c["id"] == "web-1"]
    assert "signed" not in web and cme.claim_problems(web) == []


def test_a_correction_makes_the_claims_due_once_until_they_are_read(watch):
    watch.notice("pmid:777", PAPER, "correction", "803")
    before = watch.standing()
    assert watch.watch("check")["corrected"] == [{"source": ["r.txt"], "claims": 3}]
    assert watch.watch("file")["to_read_again"] == sorted(watch.mine)
    assert watch.standing() == before  # they stay in use meanwhile
    listed = watch.watch("due")["claims"]
    assert [x["id"] for x in listed] == sorted(watch.mine) and listed[0]["notice"] == "803"
    # next month the same notice is no news
    watch.watch("check", day="2031-04-03")
    assert watch.watch("file", day="2031-04-03")["to_read_again"] == []
    path = watch.bank / "readings" / "WID" / "WID-01a.jsonl"
    path.parent.mkdir(parents=True)
    reading = {"claim": watch.mine[0], "point": FACTS[0][0], "round": "a" * 16}
    reading.update(date="2031-03-09", verdict="agree")
    path.write_text(json.dumps(reading) + "\n", encoding="utf-8")
    assert [x["id"] for x in watch.watch("due")["claims"]] == sorted(watch.mine[1:])


def test_no_answer_is_said_and_never_read_as_nothing_found(watch):
    watch.answers = {"doi:10.5555/web.1": None}
    said = watch.watch("check")
    assert (said["no_answer"], said["not_in_pubmed"]) == (1, 1)
    states = {p["state"] for p in json.loads((watch.tmp / "results.json").read_text())["papers"]}
    assert states == {"no answer", "not in PubMed"}


def test_what_could_not_be_reached_is_named(watch):
    given, out = watch.tmp / "a.json", watch.tmp / "o.json"
    given.write_text(json.dumps(watch.answers), encoding="utf-8")
    args = ["--index", str(watch.dir / "_index"), "--out", str(out), "--pubmed", str(given)]
    with contextlib.redirect_stdout(io.StringIO()) as printed:
        aw.main(["check", *args])
    said = json.loads(printed.getvalue())
    assert said["not_read"] == ["the private bank"] and said["papers"] == 1


def test_an_old_review_is_looked_at_once_a_year_and_its_claims_stay(watch):
    assert watch.watch("looks")["to_look_at"] == []  # of 2030: not old
    sha = watch.record("r.txt")["sha"]
    watch.answers = {sha: [{"pmid": "850", "title": "Newer", "year": "2035", "type": "review"}]}
    before = watch.standing()
    assert watch.watch("looks", day="2036-03-03")["to_look_at"] == ["r.txt"]
    assert watch.watch("file-looks", day="2036-03-03")["not_answered"] == ["r.txt"]
    out = watch.tmp / "results.json"
    told = json.loads(out.read_text(encoding="utf-8"))
    told[0].update(answer="newer", chosen=["850"])
    out.write_text(json.dumps(told), encoding="utf-8")
    assert watch.watch("file-looks", day="2036-03-03")["newer"] == 1
    assert watch.watch("looks", day="2036-12-03")["to_look_at"] == []
    assert watch.watch("looks", day="2037-03-04")["to_look_at"] == ["r.txt"]
    watch.answers = {}
    assert watch.watch("looks", day="2037-03-04")["no_answer"] == ["r.txt"]
    assert watch.standing() == before


XML = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>777</PMID><Article>
<PublicationTypeList><PublicationType>Review</PublicationType></PublicationTypeList></Article>
<CommentsCorrectionsList><CommentsCorrections RefType="ErratumIn"><PMID>803</PMID>
</CommentsCorrections><CommentsCorrections RefType="CommentIn"><PMID>1</PMID></CommentsCorrections>
<CommentsCorrections RefType="RetractionIn"><RefSource>J. 2031</RefSource></CommentsCorrections>
</CommentsCorrectionsList></MedlineCitation><PubmedData><ArticleIdList>
<ArticleId IdType="doi">10.1234/SPR.2030.7</ArticleId></ArticleIdList><ReferenceList><Reference>
<ArticleIdList><ArticleId IdType="doi">10.9/cited</ArticleId></ArticleIdList></Reference>
</ReferenceList></PubmedData></PubmedArticle></PubmedArticleSet>"""


def test_pubmeds_own_answer_is_read_and_a_broken_one_is_none(monkeypatch):
    monkeypatch.setattr(aw, "PAUSE", 0)

    def get(url):
        if "esearch" in url:
            return json.dumps({"esearchresult": {"idlist": ["777"]}}).encode()
        return XML.encode()

    got = aw.Asked(get=get).ask(["doi:10.1234/spr.2030.7", "pmid:5"])
    assert got["pmid:5"] is None
    assert got["doi:10.1234/spr.2030.7"]["notices"] == [
        {"kind": "correction", "notice": "803"},
        {"kind": "retraction", "notice": None},
    ]
    assert aw.Asked(get=lambda url: XML.encode()[:200]).ask(["pmid:777"]) == {}


class PubMed:
    """Made-up answers in PubMed's own form. `held` are PubMed ids an efetch leaves out, the first
    `times` times each is asked for."""

    def __init__(self, papers, held=(), times=99, central=None):
        self.papers, self.held, self.central = papers, dict.fromkeys(held, times), central or {}
        self.asked = []

    def __call__(self, url):
        tool = url.split("?")[0].rsplit("/", 1)[1]
        q = dict(urllib.parse.parse_qsl(url.split("?")[1]))
        self.asked.append(tool)
        if tool == "esummary.fcgi":
            assert q["db"] == "pmc"
            return json.dumps(
                {"result": {n: self.central[n] for n in q["id"].split(",") if n in self.central}}
            ).encode()
        if tool == "esearch.fcgi":
            if "bad" in q["term"]:
                return json.dumps({"esearchresult": {"ERROR": "no", "idlist": []}}).encode()
            ids = [i for i, doi in self.papers.items() if '"%s"' % doi in q["term"]]
            return json.dumps({"esearchresult": {"count": str(len(ids)), "idlist": ids}}).encode()
        out = ""
        for i in q["id"].split(","):
            if self.held.get(i, 0) > 0:
                self.held[i] -= 1
            elif i in self.papers:
                one = XML.replace("777", i).replace("10.1234/SPR.2030.7", self.papers[i])
                out += one[len("<PubmedArticleSet>") : -len("</PubmedArticleSet>")]
        return ("<PubmedArticleSet>%s</PubmedArticleSet>" % out).encode()


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(aw, "PAUSE", 0)


def test_what_an_answer_lacks_is_asked_for_once_more(quick):
    world = {"777": "10.1/a", "778": "10.1/b"}
    got = aw.Asked(get=PubMed(world, held=["777"], times=1)).ask(["pmid:777", "pmid:778"])
    assert got["pmid:777"]["notices"] and got["pmid:778"]
    got = aw.Asked(get=PubMed(world)).ask(["pmid:5", "pmid:778"])
    assert got["pmid:5"] is None  # asked twice, beside a paper it has


@pytest.mark.parametrize("keys", [["pmid:777"], ["doi:10.1/a"], ["pmc:pmc12"]])
def test_an_empty_or_short_answer_is_no_answer(quick, keys):
    central = {"12": {"articleids": [{"idtype": "pmid", "value": "777"}]}}
    world = {"777": "10.1/a"}
    assert aw.Asked(get=PubMed(world, central=central)).ask(keys)[keys[0]]["pmid"] == "777"
    assert aw.Asked(get=PubMed(world, ["777"], central=central)).ask(keys) == {}
    empty = json.dumps({"esearchresult": {"count": "3", "idlist": []}, "result": {}}).encode()
    assert aw.Asked(get=lambda url: empty).ask(keys) == {}


def test_a_known_paper_left_out_too_means_the_answer_was_cut_short(quick):
    world = {"777": "10.1/a", "778": "10.1/b"}
    pubmed = PubMed(world, held=["777"])
    real = pubmed.__call__

    def cut(url):
        return b"<PubmedArticleSet/>" if pubmed.asked.count("efetch.fcgi") else real(url)

    got = aw.Asked(get=cut).ask(["pmid:777", "pmid:778"])
    assert "pmid:777" not in got and got["pmid:778"]


def test_an_identifier_pubmed_cannot_read_silences_no_other(quick):
    got = aw.Asked(get=PubMed({"777": "10.1/a"})).ask(["doi:10.1/a", "doi:10.1/bad", "doi:10.1/c"])
    assert got["doi:10.1/a"]["pmid"] == "777" and got["doi:10.1/c"] is None
    assert "doi:10.1/bad" not in got


def test_a_paper_at_pubmed_central_that_pubmed_has_not(quick):
    central = {
        "12": {"articleids": [{"idtype": "pmid", "value": "0"}]},
        "13": {"uid": "13", "error": "cannot get document summary"},
    }
    got = aw.Asked(get=PubMed({}, central=central)).ask(["pmc:pmc12", "pmc:pmc13", "pmc:pmc14"])
    assert got == {"pmc:pmc12": None}


def test_a_line_cut_off_is_no_answer(quick):
    def get(url):
        raise http.client.IncompleteRead(b"")

    assert aw.Asked(get=get).ask(["pmid:777", "doi:10.1/a", "pmc:pmc1"]) == {}


def test_a_book_of_pubmed_is_an_article_like_any_other(quick):
    book = """<PubmedArticleSet><PubmedBookArticle><BookDocument><PMID>42</PMID><ArticleIdList>
<ArticleId IdType="doi">10.1/Book</ArticleId></ArticleIdList><PublicationType>Review
</PublicationType></BookDocument></PubmedBookArticle></PubmedArticleSet>"""
    got = aw.Asked(get=lambda url: book.encode()).ask(["pmid:42"])["pmid:42"]
    assert (got["pmid"], got["doi"], got["notices"]) == ("42", "10.1/book", [])


@pytest.mark.parametrize(
    ("url", "key"),
    [
        ("https://pmc.ncbi.nlm.nih.gov/articles/PMC123/", "pmc:pmc123"),
        ("https://www.ncbi.nlm.nih.gov/pmc/articles/PMC123/?report=reader", "pmc:pmc123"),
        ("https://europepmc.org/article/PMC/PMC123", "pmc:pmc123"),
        ("https://europepmc.org/article/MED/7", "pmid:7"),
        ("https://pubmed.ncbi.nlm.nih.gov/7/", "pmid:7"),
        ("https://academic.oup.com/a/article/doi/10.1093/a/b12/6123456", "doi:10.1093/a/b12"),
        ("https://doi.org/10.1016/S0140-6736(20)31180-6", "doi:10.1016/s0140-6736(20)31180-6"),
        ("https://www.example.org/doi/10.1056/X1.pdf?query=x", "doi:10.1056/x1"),
        ("https://example.org/articles/PMC123", None),
    ],
)
def test_the_paper_an_address_names(url, key):
    assert aw.keys_of_url(url) == ([key] if key else [])


ARTICLE = {"type": "review", "tag": "J sprockets 2030", "title": "Sprockets", "journal": "J",
           "year": 2030, "url": "https://doi.org/10.1234/a", "doi": "10.1234/a"}  # fmt: skip
SAID = {"title": "Sprockets", "body": "J", "year": 2030}


@pytest.mark.parametrize(
    ("claim", "doc", "same"),
    [
        ({"url": "https://x.example/a", "source": {"title": "?"}}, {"url": "https://x.example/a"}, True),
        ({"url": "https://x.example/doi/10.1234/a/full", "source": {"title": "?"}}, {}, True),
        ({"url": "https://old.example/a", "source": SAID}, {}, True),  # an older address
        ({"url": "https://old.example/a", "source": {"title": "J sprockets 2030"}}, {}, True),
        ({"url": "https://old.example/a", "source": dict(SAID, year=2020)}, {}, False),
        ({"url": "https://old.example/a", "source": dict(SAID, body="K")}, {}, False),
        ({"url": "https://old.example/a", "source": SAID}, {"journal": None}, False),
        ({"url": "https://doi.org/10.1234/other", "source": SAID}, {}, False),
        ({"url": "https://doi.org/10.1234/other", "source": {"title": "J sprockets 2030"}}, {}, False),
        ({"url": "https://doi.org/10.1234/other", "source": {"title": "J sprockets 2030"}},
         {"type": "guideline"}, True),
    ],
)  # fmt: skip
def test_whether_a_claim_is_of_a_document(claim, doc, same):
    assert aw.is_of(claim, dict(ARTICLE, **doc)) is same


def add(watch, **over):
    """One more claim in the bank, like the document's own."""
    path = watch.bank / "claims" / "WID" / "WID-01a.jsonl"
    (base,) = [c for c in watch.claims() if c["id"] == watch.mine[2]]
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(base, point="WID-01a", **over)) + "\n")


def test_a_claim_read_at_pubmed_central_or_an_older_address_lapses_with_its_paper(watch):
    add(watch, id="web-pmc", url="https://pmc.ncbi.nlm.nih.gov/articles/PMC123/",
        source={"title": "Another name", "body": "?", "year": 2030})  # fmt: skip
    add(watch, id="art-old", url="https://journal.example/sprockets/7")
    watch.answers["pmc:pmc123"] = PAPER
    watch.notice("pmid:777", PAPER, "retraction", "801")
    said = watch.watch("check")
    assert said["retracted"] == [{"source": ["r.txt"], "claims": 5}] and said["papers"] == 2
    assert watch.watch("file")["lapsed"] == sorted([*watch.mine, "web-pmc", "art-old"])


def test_a_claim_of_two_papers_joins_their_documents_to_neither(watch, monkeypatch):
    other = {"pmid": "778", "doi": "10.1234/b", "types": [], "notices": []}
    docs = [{"file": "a.txt", "pmid": "777"}, {"file": "b.txt", "doi": "10.1234/b"}]
    monkeypatch.setattr(aw, "documents", lambda folder: docs)
    claim = {"id": "c", "url": "https://pubmed.ncbi.nlm.nih.gov/777/",
             "fulltext_url": "https://doi.org/10.1234/b", "standing": "checked"}  # fmt: skip
    monkeypatch.setattr(aw.pc, "bank_claims", lambda bank: [claim])
    given = {"pmid:777": PAPER, "doi:10.1234/b": other}
    got = aw.check("x", "y", "2031-01-01", given=given)[0]["papers"]
    assert sorted(([d["file"] for d in p["documents"]], p["claims"]) for p in got) == [
        (["a.txt"], ["c"]), (["b.txt"], ["c"])]  # fmt: skip
    got = aw.check("x", "y", "2031-01-01", given={})[0]["papers"]
    assert [sorted(d["file"] for d in p["documents"]) for p in got] == [["a.txt", "b.txt"]]


def test_a_library_claim_that_nothing_identifies_is_counted(watch):
    add(watch, id="art-x", url="https://journal.example/gone",
        source={"title": "Gone", "body": "J", "year": 2020})  # fmt: skip
    assert watch.watch("check")["no_identifier"]["claims_of_the_library"] == 1


def test_each_identifier_of_a_paper_has_to_be_answered(watch):
    watch.answers = {"pmid:777": None, "doi:10.5555/web.1": WEB}
    said = watch.watch("check")
    assert (said["no_answer"], said["not_in_pubmed"], said["answered"]) == (1, 0, 1)


def test_a_paper_marked_retracted_without_a_notice_lapses_too(watch):
    marked = dict(WEB, types=["Retracted Publication"])
    watch.answers["doi:10.5555/web.1"] = marked
    assert watch.watch("check")["retracted"]
    assert watch.watch("file")["lapsed"] == ["web-1"]


def test_a_lapsed_claim_is_not_due_to_be_read_again(watch):
    path = watch.bank / "claims" / "WID" / "WID-01a.jsonl"
    text = path.read_text(encoding="utf-8").replace('["pmid:777"]', '["doi:10.5555/web.1"]')
    path.write_text(text, encoding="utf-8")
    watch.notice("doi:10.5555/web.1", WEB, "retraction", "802")
    watch.watch("check")
    said = watch.watch("file")
    assert said["lapsed"] == ["web-1"] and said["to_read_again"] == []


def test_a_reading_of_the_same_day_settles_nothing(watch):
    watch.notice("pmid:777", PAPER, "correction", "803")
    watch.watch("check")
    watch.watch("file")
    path = watch.bank / "readings" / "WID" / "WID-01a.jsonl"
    path.parent.mkdir(parents=True)
    reading = {"claim": watch.mine[0], "point": FACTS[0][0], "round": "a" * 16, "verdict": "agree"}
    path.write_text(json.dumps(dict(reading, date="2031-03-03")) + "\n", encoding="utf-8")
    assert len(watch.watch("due")["claims"]) == 3
    path.write_text(json.dumps(dict(reading, date="2031-03-04")) + "\n", encoding="utf-8")
    assert len(watch.watch("due")["claims"]) == 2


@pytest.mark.parametrize("step", ["append", "rewrite"])
def test_a_run_cut_off_is_done_whole_by_the_next(watch, monkeypatch, step):
    watch.notice("pmid:777", PAPER, "retraction", "801")
    watch.watch("check")

    def broken(*args):
        raise OSError("disk full")

    with monkeypatch.context() as m, pytest.raises(OSError, match="disk full"):
        m.setattr(aw, step, broken)
        watch.watch("file")
    said = watch.watch("file")
    assert said["lapsed"] == sorted(watch.mine) and said["to_read_again"] == ["web-1"]
    assert [x["id"] for x in watch.watch("due")["claims"]] == ["web-1"]


def test_a_retracted_article_known_by_its_address_alone_is_not_read_again(watch):
    rec = {"sha": "s", "type": "review", "subtopics": ["WID-01a"], "file": "p.txt", "passages": 1,
           "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC123/"}  # fmt: skip

    class Lib:
        docs = {0: rec}  # noqa: RUF012 - a stand-in

    assert la.due(Lib, str(watch.bank))[0]
    aw.append(str(watch.bank), aw.NOTICES, [{"kind": "retraction", "keys": ["pmc:pmc123"]}])
    assert la.due(Lib, str(watch.bank))[1] == [{"file": "p.txt", "why": "retracted"}]


def test_nothing_is_filed_into_a_bank_that_is_not_private(watch, github):  # noqa: F811
    github("someone/my-bank", "false")
    watch.watch("check")
    assert "private bank only" in watch.watch("file")["error"]
    watch.watch("looks")
    assert "private bank only" in watch.watch("file-looks")["error"]
