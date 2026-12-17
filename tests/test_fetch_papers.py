# SPDX-License-Identifier: MIT
"""Issue #595: `scripts/fetch_source.py` reads a paper by its PMID, DOI or PMCID, or finds
candidates by title, through the program interfaces of PubMed and Europe PMC; and it is polite
under load (requests spaced, a busy answer waited out a bounded number of times, with spread).
No test touches the network: the web is a table of made-up answers and the clock is made up.
Every record here is made-up text.

`tests/fetch_gate_inversions.py` inverts each condition of these forms; these tests (with
`tests/test_fetch_source.py`) are what must then fail."""

import io
import json
import time
import urllib.parse

import pytest

from test_fetch_gate import gate, shipped_hosts
from test_fetch_source import Web, fs

E = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
P = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
TEXT = {"Content-Type": "text/plain; charset=UTF-8"}
XML = {"Content-Type": "text/xml; charset=UTF-8"}
JSON = {"Content-Type": "application/json;charset=UTF-8"}

RECORD = (
    b"1. Made Up J. 2001;1:1-2.\n\nA made-up title.\n\nA made-up abstract.\n\n"
    b"DOI: 10.1234/made.up-1\nPMID: 123 [Indexed]\n"
)


def efetch(pmid):
    return E + "efetch.fcgi?db=pubmed&id=%s&rettype=abstract&retmode=text&tool=clinical-cme" % pmid


def esearch(doi):
    return (
        E
        + "esearch.fcgi?db=pubmed&retmode=json&tool=clinical-cme&term="
        + urllib.parse.quote(doi + "[doi]", safe="")
    )


def epmc_doi(doi):
    query = urllib.parse.quote('DOI:"%s"' % doi, safe="")
    return P + "search?query=%s&resultType=core&format=json&pageSize=1" % query


def epmc_title(words):
    query = urllib.parse.quote("TITLE:(%s)" % words, safe="")
    return P + "search?resultType=lite&format=json&pageSize=5&query=" + query


def ids(*found):
    return json.dumps({"esearchresult": {"count": str(len(found)), "idlist": list(found)}}).encode()


def hits(*records):
    return json.dumps({"hitCount": len(records), "resultList": {"result": list(records)}}).encode()


HIT = {
    "id": "123",
    "pmid": "123",
    "pmcid": "PMC456",
    "doi": "10.1234/made.up-1",
    "title": "A <i>made-up</i> title.",
    "authorString": "Nobody A.",
    "journalInfo": {"journal": {"title": "Made Up Journal"}},
    "pubYear": "2001",
    "abstractText": "<h4>Aim</h4>A made-up abstract &amp; more.",
    "fullTextUrlList": {"fullTextUrl": [{"url": "https://example.com/x"}]},
}


class Clock:
    """A made-up clock: `nap` moves it on and keeps each wait."""

    def __init__(self, now=1000.0):
        self.now, self.naps = now, []

    def monotonic(self):
        return self.now

    def nap(self, seconds):
        assert seconds >= 0
        self.naps.append(seconds)
        self.now += seconds


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    made_up = Clock()
    monkeypatch.setattr(fs.time, "monotonic", made_up.monotonic)
    monkeypatch.setattr(fs, "nap", made_up.nap)
    monkeypatch.setattr(fs, "jitter", lambda: 0.5)
    return made_up


def find(arg, web, hosts=None):
    return fs.find(arg, gate, hosts or shipped_hosts(), web)


# ---- the forms and their rules


@pytest.mark.parametrize(
    "arg, form",
    [
        ("pmid:123", ("pmid", "123")),
        ("PMID: 123 ", ("pmid", "123")),
        ("pmid:1234567890", ("pmid", None)),
        ("pmid:12a", ("pmid", None)),
        ("pmid:", ("pmid", None)),
        ("pmid:-1", ("pmid", None)),
        ("pmid", None),
        ("pmc:pmc456", ("pmc", "PMC456")),
        ("pmc:456", ("pmc", None)),
        ("pmc:PMC45x", ("pmc", None)),
        ("doi:10.1234/made.up-1", ("doi", "10.1234/made.up-1")),
        ("doi:10.123/x", ("doi", None)),
        ("doi:11.1234/x", ("doi", None)),
        ("doi:10.1234/", ("doi", None)),
        ("doi:10.1234/a b", ("doi", None)),
        ('doi:10.1234/a"b', ("doi", None)),
        ("doi:10.1234/a[doi]", ("doi", None)),
        ("doi:10.1234/a&b", ("doi", None)),
        ("doi:10.1234/" + "a" * 201, ("doi", None)),
        ("title:  A made-up, title! ", ("title", "A made-up title")),
        ('title:"()"', ("title", None)),
        ("https://www.nice.org.uk/x", None),
        ("nice.org.uk", None),
        ("issn:1234", None),
    ],
)
def test_each_form_holds_to_its_rule(arg, form):
    assert fs.short_form(arg) == form


def test_a_form_that_breaks_its_rule_is_refused_and_nothing_is_requested():
    web = Web({})
    assert find("pmid:12a", web) == (fs.EXIT_REFUSED, "refused: pmid form", "")
    assert find("doi:10.1234/a b", web)[1] == "refused: doi form"
    assert web.asked == []


def test_a_title_is_cut_to_the_length_the_gate_reads():
    words = " ".join(["word%d" % n for n in range(200)])
    web = Web({})
    web.pages = Answers(lambda url: (200, JSON, hits()))
    find("title:" + words, web)
    (url,) = web.asked
    assert gate.judge(url, shipped_hosts())[0]
    assert len(url) - len("https://www.ebi.ac.uk") <= gate.MAX_AFTER_HOST
    assert len(url) - len("https://www.ebi.ac.uk") > gate.MAX_AFTER_HOST - 20


def test_a_title_of_one_word_too_long_for_the_gate_is_refused_unrequested():
    web = Web({})
    assert find("title:" + "a" * 600, web) == (fs.EXIT_REFUSED, "refused: title form", "")
    assert web.asked == []


class Answers(dict):
    """A web table that answers every address by one function."""

    def __init__(self, answer):
        super().__init__()
        self.answer = answer

    def __getitem__(self, url):
        return self.answer(url)


# ---- pmid


def test_a_pmid_reads_the_record_and_names_it():
    web = Web({efetch("123"): (200, TEXT, RECORD)})
    code, line, text = find("pmid:123", web)
    assert code == fs.EXIT_READ
    assert line == "read: eutils.ncbi.nlm.nih.gov text/plain %d pmid 123" % len(text)
    assert "A made-up abstract." in text
    assert web.asked == [efetch("123")]


def test_an_unknown_pmid_is_no_record():
    web = Web({efetch("9"): (200, TEXT, b"1. ")})
    assert find("pmid:9", web) == (
        fs.EXIT_NOT_REACHED,
        "not reached: eutils.ncbi.nlm.nih.gov no record",
        "",
    )


def test_a_record_of_another_pmid_is_no_record():
    web = Web({efetch("12"): (200, TEXT, RECORD)})  # it names PMID 123
    assert find("pmid:12", web)[1] == "not reached: eutils.ncbi.nlm.nih.gov no record"


def test_a_pmid_that_is_not_reached_says_why():
    web = Web({efetch("123"): (500, TEXT, b"")})
    assert find("pmid:123", web)[1] == "not reached: eutils.ncbi.nlm.nih.gov status 500"


def test_a_redirect_from_a_built_address_is_judged_too():
    web = Web({efetch("123"): (302, {"Location": "https://evil-ncbi.org/x"}, b"")})
    assert find("pmid:123", web)[:2] == (fs.EXIT_REFUSED, "refused: evil-ncbi.org")
    assert web.asked == [efetch("123")]


def test_a_built_address_is_judged_by_the_list():
    hosts, _bad = gate.hosts_of(["nice.org.uk"])
    web = Web({})
    assert find("pmid:123", web, hosts)[:2] == (
        fs.EXIT_REFUSED,
        "refused: eutils.ncbi.nlm.nih.gov",
    )
    assert find("title:made up", web, hosts)[1] == "refused: www.ebi.ac.uk"
    assert web.asked == []


# ---- doi


def test_a_doi_is_found_in_pubmed_and_read_as_its_record():
    doi = "10.1234/made.up-1"
    web = Web({esearch(doi): (200, JSON, ids("123")), efetch("123"): (200, TEXT, RECORD)})
    code, line, text = find("doi:" + doi, web)
    assert code == fs.EXIT_READ and line.endswith(" pmid 123")
    assert web.asked == [esearch(doi), efetch("123")]
    assert "%2F" in web.asked[0] and "%5Bdoi%5D" in web.asked[0]


def test_a_doi_in_another_case_is_the_same_doi():
    doi = "10.1234/MADE.UP-1"
    web = Web({esearch(doi): (200, JSON, ids("123")), efetch("123"): (200, TEXT, RECORD)})
    assert find("doi:" + doi, web)[0] == fs.EXIT_READ


@pytest.mark.parametrize(
    "answer",
    [
        (200, JSON, ids()),
        (200, JSON, ids("123", "124")),
        (200, JSON, ids("12x")),
        (200, JSON, b"not json"),
        (200, JSON, json.dumps({"esearchresult": {"idlist": "1"}}).encode()),
        (200, JSON, json.dumps({"esearchresult": {"idlist": [None]}}).encode()),
        (500, JSON, b""),
    ],
)
def test_a_doi_pubmed_does_not_name_once_goes_to_europe_pmc(answer):
    doi = "10.1234/made.up-1"
    web = Web({esearch(doi): answer, epmc_doi(doi): (200, JSON, hits(HIT))})
    code, line, text = find("doi:" + doi, web)
    assert code == fs.EXIT_READ
    assert web.asked == [esearch(doi), epmc_doi(doi)]
    assert line == "read: www.ebi.ac.uk text/plain %d pmid 123 pmcid PMC456" % len(text)


def test_a_pubmed_record_without_that_doi_goes_to_europe_pmc():
    doi = "10.1234/other"
    other = dict(HIT, doi=doi)
    web = Web(
        {
            esearch(doi): (200, JSON, ids("123")),
            efetch("123"): (200, TEXT, RECORD),
            epmc_doi(doi): (200, JSON, hits(other)),
        }
    )
    assert find("doi:" + doi, web)[0] == fs.EXIT_READ
    assert web.asked == [esearch(doi), efetch("123"), epmc_doi(doi)]


def test_a_europe_pmc_record_is_the_few_lines_a_helper_needs():
    doi = "10.1234/made.up-1"
    web = Web({esearch(doi): (200, JSON, ids()), epmc_doi(doi): (200, JSON, hits(HIT))})
    text = find("doi:" + doi, web)[2]
    assert text.split("\n") == [
        "Title: A made-up title.",
        "Journal: Made Up Journal",
        "Year: 2001",
        "PMID: 123",
        "DOI: 10.1234/made.up-1",
        "PMCID: PMC456",
        "",
        "Aim",
        "A made-up abstract & more.",
    ]


def test_a_lite_record_names_its_journal_and_odd_values_are_left_out():
    doi = "10.1234/made.up-1"
    odd = {"doi": doi, "journalTitle": "J Made Up", "pubYear": 2001, "pmid": ["1"]}
    web = Web({esearch(doi): (200, JSON, ids()), epmc_doi(doi): (200, JSON, hits(odd))})
    code, line, text = find("doi:" + doi, web)
    assert text == "Journal: J Made Up\nYear: 2001\nDOI: 10.1234/made.up-1"
    assert line.endswith(" doi 10.1234/made.up-1")


def test_numbers_of_another_shape_never_reach_the_line():
    doi = "10.1234/made.up-1"
    odd = dict(HIT, pmid="123 secret", pmcid="PMC4 x")
    web = Web({esearch(doi): (200, JSON, ids()), epmc_doi(doi): (200, JSON, hits(odd))})
    line = find("doi:" + doi, web)[1]
    assert "secret" not in line and " x" not in line and line.endswith(" doi " + doi)


@pytest.mark.parametrize(
    "answer",
    [
        hits(),
        hits(dict(HIT, doi="10.1234/another")),
        hits(dict(HIT, doi=None)),
        hits(dict(HIT, doi=["10.1234/made.up-1"])),
        hits("not a record"),
        json.dumps({"resultList": {"result": {"0": 1}}}).encode(),
        b"[]",
        b"{",
    ],
)
def test_a_doi_europe_pmc_has_no_record_of_is_no_record(answer):
    doi = "10.1234/made.up-1"
    web = Web({esearch(doi): (200, JSON, ids()), epmc_doi(doi): (200, JSON, answer)})
    assert find("doi:" + doi, web) == (
        fs.EXIT_NOT_REACHED,
        "not reached: www.ebi.ac.uk no record",
        "",
    )


def test_a_europe_pmc_that_is_not_reached_says_why():
    doi = "10.1234/made.up-1"
    web = Web({esearch(doi): (200, JSON, ids()), epmc_doi(doi): (500, JSON, b"")})
    assert find("doi:" + doi, web)[1] == "not reached: www.ebi.ac.uk status 500"


# ---- pmc


def pmc_efetch(number):
    return E + "efetch.fcgi?db=pmc&id=%s&tool=clinical-cme" % number


FRONT = b"<pmc-articleset><article><front><article-title>A made-up title</article-title></front>"
ARTICLE = FRONT + b"<body><p>Made-up full text.</p></body></article></pmc-articleset>"
FRONT += b"</article></pmc-articleset>"


def test_an_open_pmc_article_is_read_from_pubmed_central():
    web = Web({pmc_efetch("456"): (200, XML, ARTICLE)})
    code, line, text = find("pmc:PMC456", web)
    assert code == fs.EXIT_READ and "Made-up full text." in text
    assert line == "read: eutils.ncbi.nlm.nih.gov text/xml %d pmcid PMC456" % len(text)


@pytest.mark.parametrize("answer", [(200, XML, FRONT), (500, XML, b"")])
def test_an_article_without_its_body_there_is_read_from_europe_pmc(answer):
    web = Web({pmc_efetch("456"): answer, P + "PMC456/fullTextXML": (200, XML, ARTICLE)})
    code, line, _text = find("pmc:PMC456", web)
    assert code == fs.EXIT_READ and line.startswith("read: www.ebi.ac.uk text/xml ")
    assert line.endswith(" pmcid PMC456")


def test_an_article_open_nowhere_is_no_open_text():
    web = Web({pmc_efetch("456"): (200, XML, FRONT), P + "PMC456/fullTextXML": (404, XML, b"")})
    assert find("pmc:PMC456", web)[1] == "not reached: www.ebi.ac.uk no open text"
    web = Web({pmc_efetch("456"): (200, XML, FRONT), P + "PMC456/fullTextXML": (500, XML, b"")})
    assert find("pmc:PMC456", web)[1] == "not reached: www.ebi.ac.uk status 500"


# ---- title


def test_a_title_gives_its_first_candidates_one_line_each():
    many = [dict(HIT, pmid=str(n)) for n in range(1, 8)]
    web = Web({epmc_title("A made-up title"): (200, JSON, hits(*many))})
    code, line, text = find("title:A made-up title", web)
    rows = text.split("\n")
    assert code == fs.EXIT_READ
    assert line == "read: www.ebi.ac.uk text/plain %d (5 found)" % len(text)
    assert rows[0] == "PMID | DOI | PMCID | year | title"
    assert rows[1] == "1 | 10.1234/made.up-1 | PMC456 | 2001 | A made-up title."
    assert len(rows) == 6 and "Nobody" not in text


def test_a_title_with_no_hit_is_no_record():
    web = Web({epmc_title("made up"): (200, JSON, hits())})
    assert find("title:made up", web)[1] == "not reached: www.ebi.ac.uk no record"
    web = Web({epmc_title("made up"): (200, JSON, b"{}")})
    assert find("title:made up", web)[1] == "not reached: www.ebi.ac.uk no record"
    web = Web({epmc_title("made up"): (200, JSON, b'{"resultList": {"result": {"a": 1}}}')})
    assert find("title:made up", web)[1] == "not reached: www.ebi.ac.uk no record"
    web = Web({epmc_title("made up"): (200, JSON, hits({"pmid": "1"}))})
    assert find("title:made up", web)[2].endswith("\n1 | - | - | - | -")


# ---- JSON


def test_a_long_number_in_json_is_never_worked_out():
    start = time.process_time()
    value = fs.json_of('{"a": %s, "b": %s.5, "c": NaN}' % ("7" * 300000, "1" * 300000))
    assert isinstance(value["a"], str) and isinstance(value["b"], str)
    assert value["c"] == "NaN"
    assert time.process_time() - start < 2


def test_json_nested_too_deep_is_no_value():
    assert fs.json_of("[" * 200000) is None
    assert fs.json_of("{") is None


# ---- polite under load


def test_ncbi_requests_of_one_run_are_spaced(clock):
    doi = "10.1234/made.up-1"
    web = Web({esearch(doi): (200, JSON, ids("123")), efetch("123"): (200, TEXT, RECORD)})
    assert find("doi:" + doi, web)[0] == fs.EXIT_READ
    assert clock.naps == [pytest.approx(0.34)]


def test_another_host_is_not_spaced(clock):
    web = Web(
        {
            "https://www.nice.org.uk/a": (302, {"Location": "/b"}, b""),
            "https://www.nice.org.uk/b": (200, TEXT, b"ok"),
        }
    )
    assert find("https://www.nice.org.uk/a", web)[0] == fs.EXIT_READ
    assert clock.naps == []


def busy_then(answers):
    """A web whose one address answers in turn from `answers`, the last one for ever."""
    turn = []

    def answer(url):
        turn.append(url)
        return answers[min(len(turn), len(answers)) - 1]

    web = Web({})
    web.pages = Answers(answer)
    return web


@pytest.mark.parametrize("status", [429, 503])
def test_a_busy_service_is_waited_out_and_asked_again(clock, status):
    web = busy_then([(status, JSON, b""), (status, JSON, b""), (200, TEXT, RECORD)])
    code, line, _text = find("pmid:123", web)
    assert code == fs.EXIT_READ and len(web.asked) == 3
    assert clock.naps == [1.0, 2.0]  # 1 then 2 seconds, each times 0.5 + 0.5


def test_the_waits_spread_by_jitter(clock, monkeypatch):
    spread = iter([0.0, 1.0])
    monkeypatch.setattr(fs, "jitter", lambda: next(spread))
    web = busy_then([(429, JSON, b""), (429, JSON, b""), (200, TEXT, RECORD)])
    assert find("pmid:123", web)[0] == fs.EXIT_READ
    assert clock.naps == [0.5, 3.0]


def test_a_service_busy_for_ever_ends_as_busy_within_the_bounds(clock, monkeypatch):
    monkeypatch.setattr(fs, "jitter", lambda: 1.0)  # the longest waits: 1.5, 3, 6, 12
    web = busy_then([(503, JSON, b"")])
    start = clock.now
    assert find("pmid:123", web) == (
        fs.EXIT_NOT_REACHED,
        "not reached: eutils.ncbi.nlm.nih.gov busy",
        "",
    )
    assert clock.naps == [1.5, 3.0, 6.0]  # 12 more would pass the 20 seconds of waiting
    assert sum(clock.naps) <= fs.BUSY_WAIT and len(web.asked) == 4
    assert clock.now - start < fs.DEADLINE


def test_no_more_than_the_tries_are_waited(clock, monkeypatch):
    monkeypatch.setattr(fs, "jitter", lambda: 0.0)  # the shortest waits: 0.5, 1, 2, 4, 8
    web = busy_then([(429, JSON, b"")])
    assert find("pmid:123", web)[1] == "not reached: eutils.ncbi.nlm.nih.gov busy"
    assert clock.naps == [0.5, 1.0, 2.0, 4.0] and len(web.asked) == fs.BUSY_TRIES + 1


def test_a_retry_after_is_kept_to(clock):
    web = busy_then([(429, {"Retry-After": "7"}, b""), (200, TEXT, RECORD)])
    assert find("pmid:123", web)[0] == fs.EXIT_READ
    assert clock.naps == [7.0]


@pytest.mark.parametrize(
    "after", ["Wed, 21 Oct 2026 07:28:00 GMT", "1e9", "9999", "99999", "1" * 500, "-5", "3.5", "21"]
)
def test_a_retry_after_past_the_budget_or_of_another_form_is_busy_at_once(clock, after):
    web = busy_then([(429, {"Retry-After": after}, b""), (200, TEXT, RECORD)])
    assert find("pmid:123", web)[1] == "not reached: eutils.ncbi.nlm.nih.gov busy"
    assert clock.naps == [] and len(web.asked) == 1


@pytest.mark.parametrize("after", ["", " "])
def test_an_empty_retry_after_is_no_retry_after(clock, after):
    web = busy_then([(429, {"Retry-After": after}, b""), (200, TEXT, RECORD)])
    assert find("pmid:123", web)[0] == fs.EXIT_READ
    assert clock.naps == [1.0]


def test_a_retry_after_past_the_waiting_allowed_is_busy_at_once(clock):
    web = busy_then([(429, {"Retry-After": "30"}, b""), (200, TEXT, RECORD)])
    assert find("pmid:123", web)[1] == "not reached: eutils.ncbi.nlm.nih.gov busy"
    assert clock.naps == [] and len(web.asked) == 1


def test_no_wait_leaves_less_than_the_reserve(clock, monkeypatch):
    monkeypatch.setattr(fs, "DEADLINE", 12.5)  # a wait of 1 leaves 11.5; the next, of 2, 9.5
    web = busy_then([(429, JSON, b"")])
    assert find("pmid:123", web)[1] == "not reached: eutils.ncbi.nlm.nih.gov busy"
    assert clock.naps == [1.0]


def test_the_waits_of_one_run_are_counted_together(clock, monkeypatch):
    monkeypatch.setattr(fs, "jitter", lambda: 1.0)  # 1.5, 3 and 6 at NCBI: 10.5 of 20
    doi = "10.1234/made.up-1"
    busy = (503, JSON, b"")
    web = Web({})
    web.pages = Answers(lambda url: busy)
    assert find("doi:" + doi, web)[1] == "not reached: www.ebi.ac.uk busy"
    # NCBI's three waits leave Europe PMC none: the next would pass the 20 seconds
    assert clock.naps == [1.5, 3.0, 6.0]
    assert web.asked[-1] == epmc_doi(doi) and len(web.asked) == 5


def test_a_busy_answer_from_another_host_is_its_status_and_not_waited(clock):
    web = busy_then([(503, TEXT, b"")])
    assert find("https://www.nice.org.uk/x", web)[1] == "not reached: www.nice.org.uk status 503"
    assert clock.naps == [] and len(web.asked) == 1


@pytest.mark.parametrize("status", [500, 502, 504])
def test_another_fault_of_a_paced_service_is_not_waited(clock, status):
    web = busy_then([(status, TEXT, b"")])
    assert find("pmid:123", web)[1] == "not reached: eutils.ncbi.nlm.nih.gov status %d" % status
    assert clock.naps == [] and len(web.asked) == 1


def test_a_run_ends_at_its_deadline_whatever_the_waits(monkeypatch):
    monkeypatch.setattr(fs, "DEADLINE", 1)
    monkeypatch.setattr(fs.time, "monotonic", time.monotonic)
    monkeypatch.setattr(fs, "nap", time.sleep)
    monkeypatch.setattr(fs, "RESERVE", -100)  # the waits alone would pass the deadline
    monkeypatch.setattr(fs, "BUSY_FIRST", 5.0)
    web = busy_then([(429, JSON, b"")])
    start = time.monotonic()
    assert find("pmid:123", web)[1] == "not reached: eutils.ncbi.nlm.nih.gov too slow"
    assert time.monotonic() - start < 3


# ---- the command line


def test_the_command_line_takes_a_form_and_cuts_its_text():
    web = Web({efetch("123"): (200, TEXT, RECORD)})
    out = io.StringIO()
    assert fs.main(["pmid:123", "--max-chars", "5"], out, {}, web) == fs.EXIT_READ
    first, text = out.getvalue().split("\n")[:2]
    assert first.startswith("read: eutils.ncbi.nlm.nih.gov text/plain ")
    assert first.endswith(" pmid 123 (cut at 5)") and text == "1. Ma"


def test_a_fault_in_a_form_is_one_outcome_line(monkeypatch):
    def broken(url, end=None):
        raise ValueError("secret")

    out = io.StringIO()
    assert fs.main(["pmid:123"], out, {}, broken) == fs.EXIT_NOT_REACHED
    assert out.getvalue() == "not reached: - fault ValueError\n"


def test_the_help_names_the_forms(capsys):
    for form in ("pmid:", "doi:", "pmc:", "title:", "busy", "no record", "no open text"):
        assert form in fs.__doc__
    assert fs.main(["--help"], io.StringIO(), {}, Web({})) == fs.EXIT_USAGE
    shown = capsys.readouterr().out
    assert "pmid:<digits>" in shown and "Polite under load" in shown and "429" in shown


def test_a_record_with_odd_hits_among_the_first_skips_them():
    web = Web({epmc_title("made up"): (200, JSON, hits("odd", None, HIT))})
    code, line, text = find("title:made up", web)
    assert line.endswith(" (1 found)") and text.split("\n")[1].startswith("123 | ")


def test_a_europe_pmc_doi_in_another_case_is_the_same_doi():
    doi = "10.1234/MADE.UP-1"
    web = Web({esearch(doi): (200, JSON, ids()), epmc_doi(doi): (200, JSON, hits(HIT))})
    assert find("doi:" + doi, web)[0] == fs.EXIT_READ


def test_a_long_value_of_a_record_is_cut():
    doi = "10.1234/made.up-1"
    long = dict(HIT, title="word " * 600)
    web = Web({esearch(doi): (200, JSON, ids()), epmc_doi(doi): (200, JSON, hits(long))})
    first = find("doi:" + doi, web)[2].split("\n")[0]
    assert first == "Title: " + ("word " * 200)[:1000]


def test_a_huge_title_is_cut_before_it_is_fitted():
    web = Web({})
    web.pages = Answers(lambda url: (200, JSON, hits()))
    start = time.process_time()
    find("title:" + "a " * 20000, web)
    assert time.process_time() - start < 1
    assert len(web.asked) == 1


def base_path():
    return epmc_title("")[len("https://www.ebi.ac.uk") :].split("query=")[0] + "query="


def test_a_title_that_fits_exactly_is_sent_whole():
    size = gate.MAX_AFTER_HOST - len(base_path()) - len(urllib.parse.quote("TITLE:()", safe=""))
    web = Web({})
    web.pages = Answers(lambda url: (200, JSON, hits()))
    find("title:" + "a" * size, web)
    assert len(web.asked[0]) - len("https://www.ebi.ac.uk") == gate.MAX_AFTER_HOST
    assert find("title:" + "a" * (size + 1), web)[1] == "refused: title form"
    assert len(web.asked) == 1


def test_europe_pmc_requests_of_one_run_are_spaced(clock):
    web = Web(
        {
            pmc_efetch("456"): (200, XML, FRONT),
            P + "PMC456/fullTextXML": (301, {"Location": "/europepmc/x"}, b""),
            "https://www.ebi.ac.uk/europepmc/x": (200, XML, ARTICLE),
        }
    )
    assert find("pmc:PMC456", web)[0] == fs.EXIT_READ
    assert clock.naps == [pytest.approx(0.12)]


def test_a_spacing_wait_never_passes_the_deadline(clock, monkeypatch):
    monkeypatch.setattr(fs, "DEADLINE", 0.3)
    doi = "10.1234/made.up-1"

    def late(url):
        if "esearch" in url:
            clock.now += 0.2  # the next request is due in 0.14 s, but only 0.1 s are left
            return (200, JSON, ids("123"))
        return (200, TEXT, RECORD)

    web = Web({})
    web.pages = Answers(late)
    assert find("doi:" + doi, web)[1] == "not reached: eutils.ncbi.nlm.nih.gov too slow"
    assert clock.naps == [pytest.approx(0.1)] and len(web.asked) == 1


def test_a_wait_that_leaves_just_the_reserve_is_waited(clock, monkeypatch):
    monkeypatch.setattr(fs, "DEADLINE", 13)  # a wait of 1 leaves 12; the next, of 2, just 10
    web = busy_then([(429, JSON, b"")])
    assert find("pmid:123", web)[1] == "not reached: eutils.ncbi.nlm.nih.gov busy"
    assert clock.naps == [1.0, 2.0]


def test_a_retry_after_of_just_the_waiting_allowed_is_waited(clock):
    web = busy_then([(429, {"Retry-After": "20"}, b""), (200, TEXT, RECORD)])
    assert find("pmid:123", web)[0] == fs.EXIT_READ
    assert clock.naps == [20.0]


def test_a_retry_after_of_nought_is_still_a_wait(clock):
    web = busy_then([(429, {"Retry-After": "0"}, b""), (200, TEXT, RECORD)])
    assert find("pmid:123", web)[0] == fs.EXIT_READ
    assert clock.naps == [1.0]


def test_a_busy_answer_without_headers_is_waited_out(clock):
    web = busy_then([(503, None, b""), (200, TEXT, RECORD)])
    assert find("pmid:123", web)[0] == fs.EXIT_READ
    assert clock.naps == [1.0]


def test_a_title_search_too_slow_names_europe_pmc(monkeypatch):
    monkeypatch.setattr(fs, "DEADLINE", 1)
    monkeypatch.setattr(fs.time, "monotonic", time.monotonic)

    def slow(url, end=None):
        time.sleep(3)

    assert find("title:made up", slow)[1] == "not reached: www.ebi.ac.uk too slow"


def test_the_first_request_of_a_run_is_not_held_back(clock):
    clock.now = 0.0  # a clock that has only just started
    web = Web({efetch("123"): (200, TEXT, RECORD)})
    assert find("pmid:123", web)[0] == fs.EXIT_READ
    assert clock.naps == []


def test_a_retry_after_with_spaces_is_kept_to(clock):
    web = busy_then([(429, {"Retry-After": " 7 "}, b""), (200, TEXT, RECORD)])
    assert find("pmid:123", web)[0] == fs.EXIT_READ
    assert clock.naps == [7.0]


@pytest.mark.parametrize("asked", ["10.1234/made.up-", "10.1234/made.up", "10.1234/made"])
def test_a_pubmed_record_of_a_longer_doi_is_not_the_doi_asked(asked):
    other = dict(HIT, doi=asked)
    web = Web(
        {
            esearch(asked): (200, JSON, ids("123")),  # its record names 10.1234/made.up-1
            efetch("123"): (200, TEXT, RECORD),
            epmc_doi(asked): (200, JSON, hits(other)),
        }
    )
    code, line, _text = find("doi:" + asked, web)
    assert line.startswith("read: www.ebi.ac.uk ")
    assert web.asked == [esearch(asked), efetch("123"), epmc_doi(asked)]


def test_a_pubmed_record_naming_the_doi_inside_a_line_is_not_taken():
    doi = "10.1234/made.up-1"
    record = RECORD.replace(b"DOI: 10.1234/made.up-1\n", b"Erratum for DOI: 10.1234/made.up-1\n")
    web = Web(
        {
            esearch(doi): (200, JSON, ids("123")),
            efetch("123"): (200, TEXT, record),
            epmc_doi(doi): (200, JSON, hits()),
        }
    )
    assert find("doi:" + doi, web)[1] == "not reached: www.ebi.ac.uk no record"


@pytest.mark.parametrize("tail", ["(" * 150, "/" * 180, ":" * 200])
def test_a_doi_whose_address_the_gate_would_cut_is_refused_as_a_form(tail):
    web = Web({})
    assert find("doi:10.1234/" + tail, web) == (fs.EXIT_REFUSED, "refused: doi form", "")
    assert web.asked == []


def test_the_longest_doi_of_plain_characters_is_asked():
    doi = "10.123456789/" + "a" * 200
    web = Web({esearch(doi): (200, JSON, ids()), epmc_doi(doi): (200, JSON, hits())})
    assert find("doi:" + doi, web)[1] == "not reached: www.ebi.ac.uk no record"
    assert all(gate.judge(url, shipped_hosts())[0] for url in web.asked)


def test_a_refusal_of_the_pubmed_step_is_the_outcome():
    doi = "10.1234/made.up-1"
    web = Web({esearch(doi): (302, {"Location": "https://evil-ncbi.org/x"}, b"")})
    assert find("doi:" + doi, web)[:2] == (fs.EXIT_REFUSED, "refused: evil-ncbi.org")
    assert web.asked == [esearch(doi)]


def test_a_doi_is_matched_as_written_and_not_as_a_pattern():
    doi = "10.1234/made.up-1"
    record = RECORD.replace(b"DOI: 10.1234/made.up-1\n", b"DOI: 10.1234/madeXup-1\n")
    web = Web(
        {
            esearch(doi): (200, JSON, ids("123")),
            efetch("123"): (200, TEXT, record),
            epmc_doi(doi): (200, JSON, hits()),
        }
    )
    assert find("doi:" + doi, web)[1] == "not reached: www.ebi.ac.uk no record"


def test_a_doi_whose_address_is_just_what_the_gate_reads_is_asked():
    longest = "10.1234/" + "(" * 105 + "a" * 95  # its Europe PMC address: 512 after the host
    assert len(epmc_doi(longest)) - len("https://www.ebi.ac.uk") == gate.MAX_AFTER_HOST
    web = Web({esearch(longest): (200, JSON, ids()), epmc_doi(longest): (200, JSON, hits())})
    assert find("doi:" + longest, web)[1] == "not reached: www.ebi.ac.uk no record"
    over = "10.1234/" + "(" * 106 + "a" * 93  # 513
    assert find("doi:" + over, web)[1] == "refused: doi form"
    assert len(web.asked) == 2
