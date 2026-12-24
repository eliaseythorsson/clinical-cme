# SPDX-License-Identifier: MIT
"""Issue #807: corrections, retractions and old reviews. The real commands on a made-up library and
a made-up bank, PubMed's answers from a file; one test reads PubMed's own form, made up."""

import contextlib
import io
import json

import pytest

from conftest import load_script
from examples import cme
from test_evidence import ei
from test_library_articles import DAY, FACTS, Bench, only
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
        web = dict(self.claims()[0], id="web-1", origin="round", anchor="a few words",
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
