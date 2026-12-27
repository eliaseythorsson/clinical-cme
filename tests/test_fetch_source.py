# SPDX-License-Identifier: MIT
"""Issues #555 and #592: `scripts/fetch_source.py` reads a source page from the shell, under
the fetch gate's own list and rules, at the first address and at every redirect. No test here
touches the network: the opener is a table of made-up answers, and the real opener (`get`) is
asked only of a server on this machine. Every page is made-up text.

`tests/fetch_gate_inversions.py` inverts each of the reader's conditions; these tests are
what must then fail."""

import gzip
import http.client
import http.server
import importlib.util
import io
import os
import subprocess
import sys
import threading
import time

import pytest

from test_fetch_gate import gate, shipped_hosts

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(
    HERE, "..", "plugins", "clinical-cme", "skills", "clinical-cme", "scripts", "fetch_source.py"
)
_spec = importlib.util.spec_from_file_location("fetch_source", PATH)
fs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fs)

HTML = {"Content-Type": "text/html; charset=utf-8"}


class Web:
    """A made-up web: address -> (status, headers, bytes) or an OSError to raise."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def __call__(self, url, end=None):
        self.asked.append(url)
        answer = self.pages[url]
        if isinstance(answer, Exception):
            raise answer
        return answer


def read(url, web):
    return fs.read(url, gate, shipped_hosts(), web)


def test_a_listed_page_is_read_as_text_without_its_markup():
    page = (
        b"<html><head><title>T</title><style>p{}</style></head><body><script>x()</script>"
        b"<h1>A made-up heading</h1><p>First &amp; second.</p><p>Third</p></body></html>"
    )
    web = Web({"https://pubmed.ncbi.nlm.nih.gov/1/": (200, HTML, page)})
    code, line, text = read("https://pubmed.ncbi.nlm.nih.gov/1/", web)
    assert code == fs.EXIT_READ
    assert line == "read: pubmed.ncbi.nlm.nih.gov text/html %d" % len(text)
    assert text == "A made-up heading\nFirst & second.\nThird"


def test_json_and_plain_text_come_as_they_are():
    web = Web(
        {"https://www.ebi.ac.uk/x?a=1": (200, {"Content-Type": "application/json"}, b'{"a": 1}')}
    )
    assert read("https://www.ebi.ac.uk/x?a=1", web)[2] == '{"a": 1}'


def test_an_unlisted_host_is_refused_and_never_requested():
    web = Web({})
    code, line, text = read("https://en.wikipedia.org/wiki/X", web)
    assert (code, line, text) == (fs.EXIT_REFUSED, "refused: en.wikipedia.org", "")
    assert web.asked == []


@pytest.mark.parametrize(
    "url", ["http://nice.org.uk/x", "https://u@nice.org.uk/x", "https://192.0.2.7/x", "nice.org.uk"]
)
def test_an_address_the_gate_does_not_read_is_refused_unrequested(url):
    web = Web({})
    code, line, _text = read(url, web)
    assert code == fs.EXIT_REFUSED and line.startswith("refused: ") and web.asked == []


def test_a_redirect_to_a_listed_host_is_followed_and_names_the_final_host():
    web = Web(
        {
            "https://doi.org/10.1/x": (302, {"Location": "https://www.nejm.org/doi/10.1/x"}, b""),
            "https://www.nejm.org/doi/10.1/x": (301, {"Location": "/doi/full/10.1/x"}, b""),
            "https://www.nejm.org/doi/full/10.1/x": (200, HTML, b"<p>made-up text</p>"),
        }
    )
    code, line, text = read("https://doi.org/10.1/x", web)
    assert code == fs.EXIT_READ and text == "made-up text"
    assert line.startswith("read: www.nejm.org text/html ")
    assert len(web.asked) == 3


def test_a_redirect_to_an_unlisted_host_is_refused_before_it_is_requested():
    web = Web({"https://doi.org/10.1/x": (302, {"Location": "https://evil-nejm.org/x"}, b"")})
    code, line, _text = read("https://doi.org/10.1/x", web)
    assert (code, line) == (fs.EXIT_REFUSED, "refused: evil-nejm.org")
    assert web.asked == ["https://doi.org/10.1/x"]


def test_a_redirect_to_plain_http_is_asked_as_https_and_judged_as_any_other():
    web = Web(
        {
            "https://doi.org/10.1/x": (302, {"Location": "http://www.nejm.org/x"}, b""),
            "https://www.nejm.org/x": (200, HTML, b"<p>ok</p>"),
            "https://doi.org/10.1/y": (302, {"Location": "http://evil-nejm.org/x"}, b""),
        }
    )
    assert read("https://doi.org/10.1/x", web)[0] == fs.EXIT_READ
    assert "http://www.nejm.org/x" not in web.asked
    assert read("https://doi.org/10.1/y", web)[:2] == (fs.EXIT_REFUSED, "refused: evil-nejm.org")


def test_redirects_end():
    loop = (302, {"Location": "https://doi.org/a"}, b"")
    web = Web({"https://doi.org/a": loop})
    code, line, _text = read("https://doi.org/a", web)
    assert code == fs.EXIT_NOT_REACHED and line == "not reached: doi.org too many redirects"
    assert len(web.asked) == fs.MAX_HOPS + 1


def test_a_host_the_accounts_setting_lacks_is_named_for_the_learner():
    web = Web({"https://www.nice.org.uk/x": OSError("Tunnel connection failed: 403 Forbidden")})
    assert read("https://www.nice.org.uk/x", web)[:2] == (
        fs.EXIT_NOT_ALLOWED,
        "not allowed: www.nice.org.uk",
    )


def test_an_error_status_and_a_dead_line_are_not_reached():
    web = Web(
        {
            "https://www.nice.org.uk/a": (404, HTML, b"gone"),
            "https://www.nice.org.uk/b": OSError("timed out"),
        }
    )
    assert read("https://www.nice.org.uk/a", web)[:2] == (
        fs.EXIT_NOT_REACHED,
        "not reached: www.nice.org.uk status 404",
    )
    assert read("https://www.nice.org.uk/b", web)[:2] == (
        fs.EXIT_NOT_REACHED,
        "not reached: www.nice.org.uk no answer",
    )


def test_no_outcome_line_holds_a_path_or_a_query():
    web = Web({"https://www.nice.org.uk/secret-path?q=secret": (500, HTML, b"")})
    line = read("https://www.nice.org.uk/secret-path?q=secret", web)[1]
    assert "secret" not in line


def test_main_prints_the_outcome_then_the_text_and_cuts_a_long_page(tmp_path):
    page = b"<p>" + b"word " * 100 + b"</p>"
    web = Web({"https://www.who.int/x": (200, HTML, page)})
    out = io.StringIO()
    assert fs.main(["https://www.who.int/x", "--max-chars", "20"], out, {}, web) == fs.EXIT_READ
    first, rest = out.getvalue().split("\n", 1)
    assert first.endswith("(cut at 20)") and len(rest.strip()) <= 20
    target, out = tmp_path / "page.txt", io.StringIO()
    assert fs.main(["https://www.who.int/x", "--out", str(target)], out, {}, web) == fs.EXIT_READ
    assert out.getvalue().count("\n") == 1 and target.read_text(encoding="utf-8").startswith("word")


def test_main_refusal_prints_one_line_and_its_exit_code():
    out = io.StringIO()
    assert fs.main(["https://example.com/"], out, {}, Web({})) == fs.EXIT_REFUSED
    assert out.getvalue() == "refused: example.com\n"


def test_loading_the_gate_leaves_nothing_in_its_folder():
    before = sorted(os.listdir(os.path.dirname(gate.__file__)))
    loaded = fs.load_gate()
    assert loaded.judge("https://nice.org.uk/x", shipped_hosts())[0]
    assert sorted(os.listdir(os.path.dirname(loaded.__file__))) == before


def test_a_quote_in_a_query_is_sent_percent_encoded(monkeypatch):
    sent = []

    class Opener:
        def open(self, request, timeout):
            sent.append(request.full_url)
            raise OSError("stop here")

    monkeypatch.setattr(fs.urllib.request, "build_opener", lambda *handlers: Opener())
    with pytest.raises(OSError):
        fs.get('https://www.ebi.ac.uk/s?query=DOI:"10.1/x[y]"&a=b%20c')
    assert sent == ["https://www.ebi.ac.uk/s?query=DOI:%2210.1/x%5By%5D%22&a=b%20c"]


def test_a_dropped_line_is_tried_once_more_and_a_refusal_by_the_account_is_not():
    answers = [OSError("timed out"), (200, HTML, b"<p>ok</p>")]

    def flaky(url, end=None):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert fs.read("https://www.who.int/x", gate, shipped_hosts(), flaky)[0] == fs.EXIT_READ
    web = Web({"https://www.who.int/x": OSError("Tunnel connection failed: 403 Forbidden")})
    assert read("https://www.who.int/x", web)[0] == fs.EXIT_NOT_ALLOWED and len(web.asked) == 1
    web = Web({"https://www.who.int/x": OSError("timed out")})
    assert read("https://www.who.int/x", web)[0] == fs.EXIT_NOT_REACHED and len(web.asked) == 2


# ---- issue #592: an honest `read:`


def page(url, body, headers=HTML, status=200):
    return Web({url: (status, headers, body)})


NICE = "https://www.nice.org.uk/x"


@pytest.mark.parametrize(
    "why,marker", [(why, marker) for why, markers in fs.MARKERS for marker in markers]
)
def test_a_short_page_holding_a_marker_is_not_a_page_read(why, marker):
    body = ("<html><body><p>Made-up: %s. Ref 1a2b.</p></body></html>" % marker.upper()).encode()
    code, line, text = read(NICE, page(NICE, body))
    assert (code, line, text) == (fs.EXIT_NOT_REACHED, "not reached: www.nice.org.uk " + why, "")


def test_the_markers_are_the_three_kinds_the_issue_names():
    assert [why for why, _markers in fs.MARKERS] == ["browser check", "sign-in", "needs a browser"]
    assert "checking your browser" in fs.MARKERS[0][1]
    assert "sign in to continue" in fs.MARKERS[1][1]
    assert "enable javascript" in fs.MARKERS[2][1]
    assert all(m == " ".join(m.lower().split()) for _why, ms in fs.MARKERS for m in ms)


def test_a_marker_in_the_title_of_a_short_page_counts():
    body = b"<html><head><title>Just a moment...</title></head><body><p>Made-up.</p></body></html>"
    assert read(NICE, page(NICE, body))[1] == "not reached: www.nice.org.uk browser check"


def test_a_short_but_real_page_still_reads():
    body = b"<html><head><title>A made-up drug</title></head><body><p>Dose: 5 mg.</p></body></html>"
    code, line, text = read(NICE, page(NICE, body))
    assert (code, text) == (fs.EXIT_READ, "Dose: 5 mg.")
    assert line == "read: www.nice.org.uk text/html 11"


def test_a_long_page_that_speaks_of_a_marker_still_reads():
    words = "Made-up sentence about care. " * 30
    assert len(words) >= fs.SHORT_TEXT
    body = ("<p>Please sign in to continue. Checking your browser.</p><p>%s</p>" % words).encode()
    assert read(NICE, page(NICE, body))[0] == fs.EXIT_READ
    just_under = "<p>please sign in %s</p>" % ("x" * (fs.SHORT_TEXT - len("please sign in ") - 1))
    assert read(NICE, page(NICE, just_under.encode()))[1].endswith(" sign-in")
    at_it = "<p>please sign in %s</p>" % ("x" * (fs.SHORT_TEXT - len("please sign in ")))
    assert read(NICE, page(NICE, at_it.encode()))[0] == fs.EXIT_READ


def test_a_marker_in_json_or_xml_is_data_not_an_obstacle():
    for kind, body in [
        ("application/json", b'{"title": "Please sign in"}'),
        ("application/xml", b"<a><title>Checking your browser</title></a>"),
    ]:
        assert read(NICE, page(NICE, body, {"Content-Type": kind}))[0] == fs.EXIT_READ


def test_a_page_of_scripts_alone_needs_a_browser_and_an_empty_answer_is_no_text():
    shell = b"<html><head><title>App</title></head><body><script>run()</script></body></html>"
    assert read(NICE, page(NICE, shell))[:2] == (
        fs.EXIT_NOT_REACHED,
        "not reached: www.nice.org.uk needs a browser",
    )
    for kind in ("application/json", "application/xml", "text/plain"):
        assert read(NICE, page(NICE, b"  ", {"Content-Type": kind}))[:2] == (
            fs.EXIT_NOT_REACHED,
            "not reached: www.nice.org.uk no text",
        )


@pytest.mark.parametrize("status", [202, 203, 204, 206, 304, 403, 500])
def test_only_status_200_is_a_page_read(status):
    body = b"<p>" + b"made-up text " * 100 + b"</p>"
    assert read(NICE, page(NICE, body, status=status))[:2] == (
        fs.EXIT_NOT_REACHED,
        "not reached: www.nice.org.uk status %d" % status,
    )


@pytest.mark.parametrize(
    "kind", ["application/pdf", "application/octet-stream", "image/png", "application/zip"]
)
def test_what_is_not_text_is_not_printed(kind):
    code, line, text = read(NICE, page(NICE, b"\x89PNG\x00 made-up bytes", {"Content-Type": kind}))
    assert (code, line, text) == (fs.EXIT_NOT_REACHED, "not reached: www.nice.org.uk not text", "")


def test_bytes_without_a_type_are_text_only_without_a_nul():
    assert read(NICE, page(NICE, b"made-up plain words", {}))[0] == fs.EXIT_READ
    assert read(NICE, page(NICE, b"%PDF\x00\x01", {}))[1] == "not reached: www.nice.org.uk not text"
    assert read(NICE, page(NICE, b"a\x00b", {"Content-Type": "text/plain"}))[1].endswith("not text")


# ---- the text


def text_of(body, kind="text/html; charset=utf-8"):
    return read(NICE, page(NICE, body, {"Content-Type": kind}))[2]


def test_a_superscript_keeps_its_meaning():
    assert text_of(b"<p>Made-up: 150 x 10<sup>9</sup>/L and 1.73 m<sup>2</sup></p>") == (
        "Made-up: 150 x 10^9/L and 1.73 m^2"
    )


def test_a_formula_keeps_its_powers_and_fractions():
    xml = "application/xml"
    ten = b"<mml:msup><mml:mn>10</mml:mn><mml:mn>9</mml:mn></mml:msup>"
    assert text_of(b"<p>under 50 x <mml:math>" + ten + b"</mml:math>/L</p>", xml) == (
        "under 50 x 10^9/L"
    )
    half = b"<math><mfrac><mn>1</mn><mn>2</mn></mfrac></math>"
    assert text_of(b"<p>give " + half + b" tablet</p>") == "give 1/2 tablet"
    long = (
        b"<math><mfrac><mrow><mi>a</mi><mo>+</mo><mi>b</mi></mrow>"
        b"<msup><mi>c</mi><mrow><mo>-</mo><mn>1</mn></mrow></msup></mfrac><mo>=</mo><mn>3</mn></math>"
    )
    assert text_of(b"<p>" + long + b"</p>") == "(a+b)/c^(-1)=3"
    both = b"<math><msubsup><mi>x</mi><mn>1</mn><mn>2</mn></msubsup><msub><mi>y</mi><mn>1</mn></msub></math>"
    assert text_of(b"<p>" + both + b"</p>") == "x1^2y1"
    assert text_of(b"<p><math><mfrac><mn>1</mn></math> then <b>one</b><b>two</b></p>") == (
        "1 then onetwo"
    )


def test_a_formula_without_end_is_turned_into_text_in_seconds():
    start = time.monotonic()
    body = "<math>" + "<mi>" * 250000 + "x" + "</mo>" * 250000
    assert fs.as_text(body, "html") == ("x", "")
    assert time.monotonic() - start < 20


def test_a_list_of_terms_and_a_caption_do_not_run_into_the_next_figure():
    terms = b"<dl><dt>CrCl under 30</dt><dd>15 mg</dd><dt>CrCl 30 to 50</dt><dd>30 mg</dd></dl>"
    assert text_of(terms) == "CrCl under 30\n15 mg\nCrCl 30 to 50\n30 mg"
    table = b"<table><caption>Table 2</caption>50 mg</table><figcaption>Fig 1</figcaption>5 mg"
    assert text_of(table) == "Table 2\n50 mg\nFig 1\n5 mg"
    assert text_of(b"<select><option>5 mg</option><option>10 mg</option></select>") == "5 mg\n10 mg"
    ref = (
        b"<ref><source>J Made Up</source><year>2020</year><volume>382</volume>"
        b"<fpage>727</fpage><lpage>33</lpage></ref>"
    )
    assert text_of(ref, "application/xml") == "J Made Up 2020 382 727 33"


def test_struck_out_text_is_said_to_be():
    for tag in (b"del", b"s", b"strike"):
        body = b"<p>Give <" + tag + b">10 mg</" + tag + b"> <ins>5 mg</ins>.</p>"
        assert text_of(body) == "Give [struck out: 10 mg] 5 mg."


def test_what_is_struck_out_by_its_style_is_said_to_be():
    line = b' style="color: red; text-decoration: LINE-THROUGH"'
    assert text_of(b"<p>Give <span" + line + b">10 <span>mg</span> od</span> 5 mg</p>") == (
        "Give [struck out: 10 mg od] 5 mg"
    )
    # the next paragraph ends one that has no end of its own: its dose stands
    assert text_of(b"<div><p" + line + b">10 mg<p>5 mg</div>") == "[struck out: 10 mg]\n5 mg"
    assert text_of(b"<p>a<br" + line + b">5 mg</p>") == "a\n5 mg"
    assert text_of(b'<p style="text-decoration: underline">5 mg</p>') == "5 mg"


STRUCK = ' style="text-decoration:line-through"'


@pytest.mark.parametrize(
    "body, shown",
    [
        ("<ul><li@>5 mg</ul>10 mg", "[struck out: 5 mg]\n10 mg"),
        ("<ul><li@>5 mg<li>10 mg</ul>", "[struck out: 5 mg]\n10 mg"),
        ("<dl><dt>A<dd@>5 mg</dl>10 mg", "A\n[struck out: 5 mg]\n10 mg"),
        ("<dl><dt@>A<dd>5 mg</dl>", "[struck out: A]\n5 mg"),
        ("<table><tr><td>B<td@>5</table>10 mg", "B | [struck out: 5]\n10 mg"),
        ("<table><tr><td@>5<tr><td>6<td>7</table>", "[struck out: 5]\n6 | 7"),
        ("<p@>5 mg<ul><li>10 mg</ul>", "[struck out: 5 mg]\n10 mg"),
        ("<p@>5 mg<h2>Dose</h2>10 mg", "[struck out: 5 mg]\nDose\n10 mg"),
        ("<p@>5 mg<table><tr><td>A<td>6</table>", "[struck out: 5 mg]\nA | 6"),
        ("<p@>5 mg<div>10 mg</div>", "[struck out: 5 mg]\n10 mg"),
        ("<div><p@>5 mg</div>10 mg", "[struck out: 5 mg]\n10 mg"),
        ("<p><span@>5 mg</p><p>10 mg</p>", "[struck out: 5 mg]\n10 mg"),
        # all that lies inside is struck with it, its own elements ended or not
        (
            "<ul><li@>Old<ul><li>5 mg</li><li>6 mg</ul>x</li><li>7</ul>",
            "[struck out: Old\n5 mg\n6 mg\nx]\n7",
        ),
        ("<div@><p>5<p>6<div>7</div>8</div>9", "[struck out:\n5\n6\n7\n8]\n9"),
        ("<p>a<div@>5</p>6</div>7", "a\n[struck out: 5\n6]\n7"),
        ("<div@><span@>5</div>6", "[struck out: [struck out: 5]]\n6"),
        # a browser goes on striking what follows such an element in the next paragraph
        ("<p><b@>5<p>6</b> 7", "[struck out: 5\n6] 7"),
        ("<table><tr><td>a<td><b@>5<tr><td>6<td>7</table>", "a | [struck out: 5]\n6 | 7"),
    ],
)
def test_the_mark_of_what_is_struck_out_ends_where_the_element_does(body, shown):
    assert text_of(("<body>" + body.replace("@", STRUCK) + "</body>").encode()) == shown


def test_a_fraction_of_raised_and_lowered_figures_is_one():
    assert text_of(b"<p>1<sup>1</sup>/<sub>2</sub> tablets</p>") == "1 1/2 tablets"
    assert text_of(b"<p>1 <sup>1</sup>&frasl;<sub>2</sub> tablets</p>") == "1 1/2 tablets"
    assert text_of(b"<p>1<sup>1</sup>&frasl;2 tablets</p>") == "1 1/2 tablets"
    assert text_of(b"<p>give <sup><b>3</b></sup>/<sub>4</sub>5</p>") == "give 3/4 5"
    # after a letter or a bracket it may be a power: the sign of one stays
    assert text_of(b"<p>W<sup>3</sup>/<sub>4</sub>, (a)<sup>3</sup>/<sub>4</sub></p>") == (
        "W^3/4, (a)^3/4"
    )
    assert text_of(b"<p>5<sup>1</sup>/<sub>12</sub>/2026</p>") == "5^1/12/2026"
    assert text_of(b"<p>70<sup>3/4</sup>, 70<sup>3&frasl;4</sup></p>") == "70^3/4, 70^3\u20444"
    assert text_of(b"<p>70<sup><sup>3</sup>/<sub>4</sub></sup> mg</p>") == "70^3/4 mg"
    # a power over something is no fraction; nor, for sure, a raised figure over a plain one
    assert text_of(b"<p>5<sup>1</sup>/2 a</p>") == "5^1/2 a"
    assert text_of(b"<p>10<sup>9</sup>/L, m<sup>2</sup>/2, 2<sup>1</sup>/H<sub>2</sub></p>") == (
        "10^9/L, m^2/2, 2^1/H2"
    )


def test_a_note_s_number_never_runs_into_the_figure_beside_it():
    assert text_of(b"<p><sup>1</sup>50 mg</p>") == "^1 50 mg"
    assert text_of(b"<p><sup>1</sup>.5 mg</p>") == "^1 .5 mg"
    assert text_of(b"<p>log<sub>10</sub>5, IC<sub>50</sub> of 3<sub>2</sub></p>") == (
        "log10 5, IC50 of 3 2"
    )
    assert text_of(b'<p>of 30<a href="#r">1</a> mg</p>') == "of 30 1 mg"
    assert text_of(b"<p>of 30<a>1</a> mg</p>") == "of 30 1 mg"  # a link that a script opens
    assert text_of(b"<p>of 30<xref>1</xref> mg</p>", "application/xml") == "of 30 1 mg"
    assert text_of(b"<p>CHA<sub>2</sub>DS<sub>2</sub>-VASc <a>2</a>, <b>1</b>0 mg</p>") == (
        "CHA2DS2-VASc 2, 10 mg"
    )


def test_one_number_in_several_elements_stays_one():
    three = b"<math><mn>1</mn><mn>5</mn><mn>0</mn></math>"
    assert text_of(b"<p>" + three + b" mg</p>") == "150 mg"
    for nothing in (b'<a name="p5"></a>', b'<a href="#p5"></a>', b"<sub></sub>", b"<sup></sup>"):
        assert text_of(b"<p>1" + nothing + b"50 mg</p>") == "150 mg"
    assert text_of(b"<p>1<xref/>50 mg</p>", "application/xml") == "150 mg"
    assert text_of(b'<p>1<a id="p5">50 mg</a></p>') == "150 mg"
    # each of these is a sign of its own beside a figure
    log = b"<msub><mi>log</mi><mn>10</mn></msub><mn>5</mn>"
    assert text_of(b"<math>" + log + b"</math>") == "log10 5"
    assert text_of(b"<math><msub><mn>5</mn><mn>1</mn></msub></math>") == "5 1"
    ten = b"<msup><mn>10</mn><mn>9</mn></msup><mn>5</mn>"
    assert text_of(b"<math>" + ten + b"</math>") == "10^9 5"
    both = b"<msubsup><mn>5</mn><mn>1</mn><mn>2</mn></msubsup>"
    assert text_of(b"<math>" + both + b"</math>") == "5 1^2"


def test_a_number_before_a_fraction_of_a_formula_is_apart_from_it():
    half = b"<mfrac><mn>1</mn><mn>2</mn></mfrac>"
    assert text_of(b"<p>give <math><mn>1</mn>" + half + b"</math> tablets</p>") == (
        "give 1 1/2 tablets"
    )
    whole = b"<math><mn>1</mn>" + half + b"</math>"
    assert text_of(b"<p>10" + whole + b"5</p>") == "10 1 1/2 5"
    assert text_of(b"<p>10<math><mn>1</mn></math>5</p>") == "10 1 5"
    assert text_of(b"<math><msup>" + half + b"<mn>3</mn></msup></math>") == "(1/2)^3"
    grouped = (
        b"<mfrac><mrow><mn>1</mn></mrow><mstyle><mi>a</mi><mo>+</mo><mi>b</mi></mstyle></mfrac>"
    )
    assert text_of(b"<math>" + grouped + b"</math>") == "1/(a+b)"
    rows = b"<mtable><mtr><mtd><mn>1</mn></mtd><mtd><mn>2</mn></mtd></mtr><mtr><mtd>3</mtd></mtr></mtable>"
    assert text_of(b"<math>" + rows + b"</math>") == "1 2\n3"


def test_a_root_and_the_brackets_of_a_formula_are_shown():
    assert text_of(b"<math><msqrt><mn>16</mn></msqrt></math>") == "\u221a16"
    several = b"<math><msqrt><mi>a</mi><mo>+</mo><mi>b</mi></msqrt></math>"
    assert text_of(several) == "\u221a(a+b)"
    assert text_of(b"<math><mroot><mn>8</mn><mn>3</mn></mroot></math>") == "8^(1/3)"
    ab = b"<math><mroot><mrow><mi>a</mi><mi>b</mi></mrow><mn>3</mn></mroot></math>"
    assert text_of(ab) == "(ab)^(1/3)"
    fenced = b"<math><mn>2</mn><mfenced><mi>a</mi><mi>b</mi></mfenced></math>"
    assert text_of(fenced) == "2(a,b)"
    square = b'<math><mfenced open="[" close="]"><mi>a</mi></mfenced></math>'
    assert text_of(square) == "[a]"


def test_a_formula_written_twice_is_read_once():
    xml = "application/xml"
    tex = b"<tex-math>\\frac{1}{2}</tex-math>"
    half = b"<mml:math><mml:mfrac><mml:mn>1</mml:mn><mml:mn>2</mml:mn></mml:mfrac></mml:math>"
    for both in (tex + half, half + tex):
        body = b"<p>give <alternatives>" + both + b"</alternatives> tablet</p>"
        assert text_of(body, xml) == "give 1/2 tablet"
    # TeX alone is all there is of the formula
    assert text_of(b"<p>" + tex + b"</p>", xml) == "\\frac{1}{2}"
    assert text_of(b"<p><alternatives>" + tex + b"</alternatives> x</p>", xml) == "\\frac{1}{2} x"
    noted = (
        b"<math><semantics><mfrac><mn>1</mn><mn>2</mn></mfrac><annotation>\\frac12</annotation>"
        b"</semantics></math> tablet"
    )
    assert text_of(noted) == "1/2 tablet"
    assert text_of(b"<p><math><mn>1</mn><annotation>x</math> made-up</p>") == "1 made-up"


def test_a_table_keeps_every_figure_under_its_own_heading():
    head = b"<tr><th>Drug</th><th>Normal</th><th>CrCl &lt;30</th></tr>"
    row = b"<tr><td>A</td><td>&nbsp;</td><td>5<br>\nmg</td></tr>"
    assert text_of(b"<table>" + head + row + b"</table>") == (
        "Drug | Normal | CrCl <30\nA | [empty] | 5; mg"
    )
    # cells that stretch over rows and columns, rows and cells without an end of their own
    wide = (
        b"<table><caption>T 1</caption><tr><th>D<th colspan=2>Dose<tr><td rowspan=2>A<td>IV<td>5"
        b"<tr><td>PO<td>10<tr><td colspan=3>Notes<tr><td>B<td>PO<td rowspan=2>7<tr><td>C<td>IV</table>x"
    )
    assert text_of(wide) == (
        "T 1\nD | Dose | [as left]\nA | IV | 5\n[as above] | PO | 10\nNotes\nB | PO | 7\n"
        "C | IV | [as above]\nx"
    )
    # none reaches out of its part of the table, however far it says it does
    parts = b"<table><thead><tr><th rowspan=0>H<th>I</thead><tbody><tr><td>1<td>2</table>"
    assert text_of(parts) == "H | I\n1 | 2"
    head = b"<table><thead><tr><th rowspan=3>H<th>I</tr></thead><tr><td>1<td>2</table>"
    assert text_of(head) == "H | I\n1 | 2"
    none = b"<table><tr><td colspan=0>a<td>b</table>"
    assert text_of(none) == "a | b"
    corner = b"<table><tr><td rowspan=2 colspan=2>A</td></tr><tr><td>x</td><td>y</td></tr></table>"
    assert text_of(corner).split("\n")[1] == "[as above] | [as above] | x | y"
    assert text_of(b"<table><tr><td>5 | 6</td><td>7</td></tr></table>") == "5 \u00a6 6 | 7"


def test_the_other_tables_of_journals_are_read_too():
    xml = "application/xml"
    rows = (
        b'<o:row><o:entry morerows="1">A</o:entry><o:entry>5</o:entry></o:row>'
        b"<o:row><o:entry>10</o:entry></o:row>"
    )
    assert text_of(b"<o:table>" + rows + b"</o:table>", xml) == "A | 5\n[as above] | 10"


def test_a_cell_placed_by_the_name_of_its_column_stands_under_its_heading():
    def table(
        *rows, columns="<colspec colname='c1'/><colspec colname='c2'/><colspec colname='c3'/>"
    ):
        cells = "".join("<row>%s</row>" % row for row in rows)
        body = "<table><tgroup>%s<tbody>%s</tbody></tgroup></table>" % (columns, cells)
        return text_of(body.encode(), "application/xml").split("\n")

    def cell(text, **attrs):
        named = "".join(' %s="%s"' % pair for pair in attrs.items())
        return "<entry%s>%s</entry>" % (named, text)

    head = cell("Drug", colname="c1") + cell("Normal", colname="c2") + cell("Renal", colname="c3")
    assert table(head, cell("A", colname="c1") + cell("5 mg", colname="c3")) == [
        "Drug | Normal | Renal",
        "A | [empty] | 5 mg",
    ]
    assert table(head, cell("5 mg", colname="c3"))[1] == "[empty] | [empty] | 5 mg"
    down = cell("A", colname="c1") + cell("4", colname="c2", morerows="1") + cell("5")
    assert table(down, cell("6", colname="c3")) == ["A | 4 | 5", "[empty] | [as above] | 6"]
    wide = cell("A", colname="c1") + cell("5", namest="c2", nameend="c3")
    assert table(head, wide)[1] == "A | 5 | [as left]"
    by_number = "<colspec colname='c3' colnum='3'/><colspec colname='c1' colnum='1'/>"
    assert table(cell("A", colname="c1") + cell("5", colname="c3"), columns=by_number) == [
        "A | [empty] | 5"
    ]
    # a column that is not known, one used already, a span that runs back: no column is claimed
    for odd in (
        cell("A") + cell("5", colname="c9"),
        cell("A") + cell("5", spanname="s1"),
        cell("A", colname="c2") + cell("5", colname="c1"),
        cell("A") + cell("5", namest="c3", nameend="c1"),
        cell("A") + cell("5", namest="c2", nameend="c9"),
    ):
        assert table(head, odd)[-2:] == ["A", "5"]
    # each part of a table names its own columns
    two = "<table>%s</table>" % (
        "<tgroup><colspec colname='c1'/><colspec colname='c2'/><row>%s</row></tgroup>" * 2
    )
    row = cell("A", colname="c1") + cell("5", colname="c2")
    assert text_of((two % (row, row)).encode(), "application/xml") == "A | 5\nA | 5"


def test_a_table_that_only_lays_out_the_page_stays_in_lines():
    inner = b"<table><tr><td>5</td><td></td><td>10</td></tr></table>"
    body = b"<table><tr><td>menu</td><td><p>one</p>" + inner + b"<p>two</p></td></tr></table>"
    assert text_of(body) == "menu\none\n5 | [empty] | 10\ntwo"
    assert text_of(b"<table><tr><td>a</td></tr><tr><td>b<br>c</td></tr></table>") == "a\nb\nc"
    long = b"<table><tr><td>" + b"w " * fs.CELL_LONG + b"</td><td>5<br>6</td></tr></table>"
    assert text_of(long).endswith("w\n5\n6")
    assert text_of(b"<table><tr><td>never<td>ended") == "never\nended"


def test_cells_that_stretch_have_a_bound_for_the_whole_page(monkeypatch):
    monkeypatch.setattr(fs, "SPANNED", 3)
    table = b"<table><tr><td colspan=3>a</td><td>b</td></tr></table>"
    assert text_of(table) == "a | [as left] | [as left] | b"
    assert text_of(table + table) == "a | [as left] | [as left] | b\na\nb"
    down = b"<table><tr><td rowspan=9>a<td>b" + b"<tr><td>c" * 5 + b"</table>"
    assert text_of(down) == "a\nb" + "\nc" * 5  # never a row with a cell out of its column


def test_tables_nested_past_all_sense_are_read_in_seconds():
    start = time.monotonic()
    body = "<table><tr><td rowspan=1000 colspan=1000>a<td>b" * 30000 + "</table>" * 30000
    assert fs.as_text(body, "html")[0].count("a") >= 30000
    wide = "<table><tr>" + "<td rowspan=1000 colspan=1000>a" * 80000 + "</table>"
    assert fs.as_text(wide, "html")[0].count("a") == 80000
    assert time.monotonic() - start < 20


def test_a_formula_in_many_parts_is_turned_into_text_in_seconds():
    start = time.monotonic()
    body = "<alternatives><tex-math>" + "<p>" * 300000 + "</tex-math>" + "<math></math>" * 100000
    assert fs.as_text(body, "xml") == ("", "")
    struck = "<span%s>" % STRUCK * 20000 + "<i>" * 200000 + "</b>" * 200000 + "</p>" * 20000
    assert fs.as_text(struck, "html")[0].count("]") == 20000
    assert time.monotonic() - start < 20


def test_an_image_of_a_sign_is_that_sign():
    body = '<p>if CrCl <img src="ge.gif" alt="&ge;"> 30 or <img alt="less than or equal to">5</p>'
    assert text_of(body.encode()) == "if CrCl \u2265 30 or less than or equal to 5"
    assert text_of(b'<p>5 mg<img alt="A made-up logo"><img alt="More"></p>') == "5 mg"
    graphic = b"<p>CrCl <inline-graphic/> 30</p>"
    assert text_of(graphic, "application/xml") == "CrCl [image] 30"
    # what may be a bullet or an arrow of a menu makes no figure another one
    odd = b'<p><img alt="-">10 mg, 5<img alt=".">0, <img alt="*">7, <img alt="&gt;">8, 3 <img alt="+">4</p>'
    assert text_of(odd) == "10 mg, 50, 7, [image: >] 8, 3 [image: +] 4"
    assert text_of(b'<p>5 <img alt="&plusmn;"> 2, <img alt="&lt;=">9</p>') == "5 \u00b1 2, <=9"
    # a cell with a tick is not an empty one
    ticks = b'<table><tr><td>A</td><td><img alt="Yes"></td><td><svg></svg></td><td><img></td></tr></table>'
    assert text_of(ticks) == "A | [image: Yes] | [image] | [image]"
    alone = b"<table><tr><td><img alt=Logo></td><td></td></tr></table><script>run()</script>"
    assert read(NICE, page(NICE, alone))[1] == "not reached: www.nice.org.uk needs a browser"


def test_every_part_that_stands_on_its_own_line_does():
    assert text_of(b"<header>5</header><footer>10</footer>5<hr>10") == "5\n10\n5\n10"
    assert text_of(b"<p>5 mg<break/>10 mg</p>", "application/xml") == "5 mg\n10 mg"


def test_a_soft_hyphen_shows_nothing():
    assert text_of("<p>para\u00adcetamol &shy;5</p>".encode()) == "paracetamol 5"


def test_the_markup_inside_a_title_of_xml_is_dropped_on_every_python():
    xml = b"<sec><title>Dose of <italic>X</italic> at 10<sup>9</sup>/L</title><p>made-up</p></sec>"
    assert text_of(xml, "application/xml") == "Dose of X at 10^9/L\nmade-up"


def test_a_page_without_the_end_of_its_head_is_still_read():
    assert text_of(b"<html><head><title>T</title><meta name=a><body><p>made-up</p>") == "made-up"
    assert text_of(b"<head><title>T</title><link rel=x><p>made-up</p><p>two</p>") == "made-up\ntwo"
    assert text_of(b"<html><head><title>T</title><body><style>p{}</style><p>made-up") == "made-up"
    assert text_of(b"<body><noscript><body><p>made-up</p>") == "made-up"


def test_a_charset_named_only_in_the_page_is_read_and_cp1252_is_the_last_resort():
    micro = "<p>5 \u00b5g \u00b1 2</p>"
    meta = b'<html><head><meta charset="windows-1252"></head><body>' + micro.encode("cp1252")
    assert text_of(meta, "text/html") == "5 \u00b5g \u00b1 2"
    assert text_of(micro.encode("cp1252"), "text/html") == "5 \u00b5g \u00b1 2"
    assert text_of(micro.encode("utf-8"), "text/html") == "5 \u00b5g \u00b1 2"
    greek = '<meta http-equiv="Content-Type" content="text/html; charset=iso-8859-7"><p>\u03b1</p>'
    assert text_of(greek.encode("iso-8859-7"), "text/html") == "\u03b1"
    xml = b'<?xml version="1.0" encoding="iso-8859-1"?><a><p>' + "5 \u00b5g".encode("latin-1")
    assert text_of(xml + b"</p></a>", "application/xml") == "5 \u00b5g"


def test_a_dash_of_windows_on_a_page_that_names_latin_1_is_a_dash():
    for name in ("iso-8859-1", "latin1", "ISO-8859-15"):
        kind = "text/html; charset=" + name
        assert text_of(b"<p>5\x9610 mg \xb5</p>", kind) == "5\u201310 mg \u00b5"


def test_a_page_of_utf8_with_a_bad_byte_or_a_cut_end_is_still_utf8(monkeypatch):
    body = "<p>\u2265 5 \u00b5g \u2013 10".encode()
    assert text_of(body + b"\xff mg</p>") == "\u2265 5 \u00b5g \u2013 10\ufffd mg"
    cut = "<p>made-up 5 \u00b5g \u00b5"
    monkeypatch.setattr(fs, "MAX_BYTES", len(cut.encode()) - 1)
    assert text_of((cut + " mg").encode(), "text/html") == "made-up 5 \u00b5g \ufffd"
    assert fs.decode("5 \u00b5g".encode("cp1252"), "text/html; charset=utf-8") == "5 \u00b5g"


def test_the_mark_of_utf8_comes_before_every_name_and_a_page_s_own_utf16_is_not_believed():
    body = "\ufeff<p>5 \u00b5g</p>".encode()
    assert text_of(body, "text/html; charset=iso-8859-1") == "5 \u00b5g"
    named = '<meta charset="utf-16"><p>made-up 5 \u00b5g.</p>'.encode()
    assert text_of(named + b" " * (len(named) % 2), "text/html") == "made-up 5 \u00b5g."


def test_the_charset_of_the_header_comes_first():
    body = "<p>5 \u00b5g</p>".encode("utf-16-le")
    assert text_of(body, "text/html; charset=utf-16-le") == "5 \u00b5g"
    greek = '<meta charset="utf-8"><p>\u03b1</p>'.encode("iso-8859-7")
    assert text_of(greek, 'text/html; charset="iso-8859-7"').endswith("\u03b1")
    wrong = '<meta charset="windows-1252"><p>5 \u00b5g</p>'.encode("utf-8")
    assert text_of(wrong, "text/html; charset=utf-8") == "5 \u00b5g"
    assert text_of(
        b"<p>\x81\x8d made-up words, thirty of them or so</p>", "text/html; charset=no-such-set"
    ).endswith("or so")


def test_xml_is_printed_as_its_text_with_its_cdata():
    xml = (
        b'<?xml version="1.0"?><article><sec><title>Made-up title</title>'
        b"<p>First <b>bold</b>.</p><p><![CDATA[x < 5 & y > 2]]></p></sec></article>"
    )
    for kind in ("application/xml", "text/xml; charset=utf-8", "application/jats+xml"):
        assert text_of(xml, kind) == "Made-up title\nFirst bold.\nx < 5 & y > 2"


def test_markup_sent_as_plain_text_is_still_stripped_and_plain_text_is_not():
    assert text_of(b"  <p>made-up</p>", "text/plain") == "made-up"
    assert text_of(b"a < b and <p> is a tag", "text/plain") == "a < b and <p> is a tag"


# ---- the caps


def test_no_more_than_the_cap_of_bytes_is_turned_into_text_and_the_line_says_so(monkeypatch):
    monkeypatch.setattr(fs, "MAX_BYTES", 40)
    body = b"<p>" + b"a" * 37 + b"TAIL</p>"
    code, line, text = read(NICE, page(NICE, body))
    assert code == fs.EXIT_READ and text == "a" * 37
    assert line == "read: www.nice.org.uk text/html 37 (first 40 bytes)"
    whole = b"<p>" + b"a" * 33 + b"</p>"
    assert len(whole) == 40
    assert read(NICE, page(NICE, whole))[1] == "read: www.nice.org.uk text/html 33"


def test_max_chars_cuts_the_text_and_never_below_nothing():
    web = page(NICE, b"<p>made-up words</p>")
    out = io.StringIO()
    assert fs.main([NICE, "--max-chars", "-5"], out, {}, web) == fs.EXIT_READ
    assert out.getvalue() == "read: www.nice.org.uk text/html 13 (cut at 0)\n\n"
    out = io.StringIO()
    assert fs.main([NICE, "--max-chars", "13"], out, {}, web) == fs.EXIT_READ
    assert out.getvalue() == "read: www.nice.org.uk text/html 13\nmade-up words\n"


# ---- redirects


def test_refresh_in_a_header_or_in_the_page_is_never_followed():
    body = (
        b'<html><head><meta http-equiv="refresh" content="0; url=https://www.who.int/next">'
        b"</head><body><p>made-up</p></body></html>"
    )
    headers = dict(HTML, Refresh="0; url=https://www.who.int/next", Location="https://www.who.int/")
    web = page(NICE, body, headers)
    assert read(NICE, web)[0] == fs.EXIT_READ and web.asked == [NICE]


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_every_redirect_status_is_followed_only_through_the_gate(status):
    web = Web(
        {
            NICE: (status, {"Location": "https://www.who.int/y"}, b""),
            "https://www.who.int/y": (200, HTML, b"<p>made-up</p>"),
            "https://doi.org/z": (status, {"Location": "https://example.com/y"}, b""),
        }
    )
    assert read(NICE, web)[1].startswith("read: www.who.int ")
    assert read("https://doi.org/z", web)[:2] == (fs.EXIT_REFUSED, "refused: example.com")
    assert "https://example.com/y" not in web.asked


def test_a_300_or_a_304_is_no_redirect():
    web = page(NICE, b"", {"Location": "https://www.who.int/y"}, status=300)
    assert read(NICE, web)[1] == "not reached: www.nice.org.uk status 300" and web.asked == [NICE]


def test_the_second_and_later_redirects_are_judged_too():
    web = Web(
        {
            "https://doi.org/a": (302, {"Location": "https://www.nejm.org/b"}, b""),
            "https://www.nejm.org/b": (302, {"Location": "https://www.who.int/c"}, b""),
            "https://www.who.int/c": (302, {"Location": "https://example.com/d"}, b""),
            "https://example.com/d": (200, HTML, b"<p>never read</p>"),
        }
    )
    assert read("https://doi.org/a", web)[:2] == (fs.EXIT_REFUSED, "refused: example.com")
    assert web.asked == ["https://doi.org/a", "https://www.nejm.org/b", "https://www.who.int/c"]


@pytest.mark.parametrize(
    "target,line",
    [
        ("https://u@www.who.int/x", "refused: userinfo"),
        ("https://www.who.int:8443/x", "refused: port"),
        ("ftp://www.who.int/x", "refused: scheme"),
        ("//example.com/x", "refused: example.com"),
        ("https://192.0.2.7/x", "refused: host"),
        ("https://www.who.int/a b", "refused: characters"),
        ("http://[bad", "not reached: www.nice.org.uk bad redirect"),
        ("", "not reached: www.nice.org.uk redirect without an address"),
    ],
)
def test_a_redirect_the_gate_does_not_read_ends_the_run_unrequested(target, line):
    web = Web({NICE: (302, {"Location": target}, b"")})
    out = io.StringIO()
    code = fs.main([NICE], out, {}, web)
    assert out.getvalue() == line + "\n" and web.asked == [NICE]
    assert code == (fs.EXIT_REFUSED if line.startswith("refused") else fs.EXIT_NOT_REACHED)


def test_exactly_max_hops_redirects_are_followed():
    pages = {
        "https://doi.org/%d" % i: (302, {"Location": "https://doi.org/%d" % (i + 1)}, b"")
        for i in range(fs.MAX_HOPS + 2)
    }
    pages["https://doi.org/%d" % fs.MAX_HOPS] = (200, HTML, b"<p>made-up</p>")
    assert read("https://doi.org/0", Web(pages))[0] == fs.EXIT_READ
    pages["https://doi.org/%d" % fs.MAX_HOPS] = (302, {"Location": "https://doi.org/9"}, b"")
    pages["https://doi.org/9"] = (200, HTML, b"<p>made-up</p>")
    web = Web(pages)
    assert read("https://doi.org/0", web)[1] == "not reached: doi.org too many redirects"
    assert "https://doi.org/9" not in web.asked


# ---- faults: the first line is always an outcome


@pytest.mark.parametrize(
    "fault", [http.client.IncompleteRead(b"x"), http.client.BadStatusLine("x"), OSError("reset")]
)
def test_a_line_cut_in_the_answer_is_tried_once_more_then_not_reached(fault):
    web = Web({NICE: fault})
    assert read(NICE, web)[:2] == (fs.EXIT_NOT_REACHED, "not reached: www.nice.org.uk no answer")
    assert len(web.asked) == fs.TRIES == 2


@pytest.mark.parametrize(
    "message,allowed",
    [
        ("Tunnel connection failed: 403 Forbidden", False),
        ("Tunnel connection failed: 407 Proxy Authentication Required", False),
        ("Tunnel connection failed: 502 Bad Gateway", True),
        ("status 403 without the other word", True),
    ],
)
def test_only_the_proxys_refusal_is_not_allowed(message, allowed):
    web = Web({NICE: OSError(message)})
    code = read(NICE, web)[0]
    assert code == (fs.EXIT_NOT_REACHED if allowed else fs.EXIT_NOT_ALLOWED)
    assert len(web.asked) == (2 if allowed else 1)


def test_any_other_fault_is_one_outcome_line_without_the_address_or_the_faults_words():
    def broken(url, end=None):
        raise RuntimeError("secret words of https://www.nice.org.uk/secret-path")

    out = io.StringIO()
    assert fs.main([NICE + "/secret-path?q=1"], out, {}, broken) == fs.EXIT_NOT_REACHED
    assert out.getvalue() == "not reached: www.nice.org.uk fault RuntimeError\n"


def test_without_the_gate_or_its_list_nothing_is_requested(monkeypatch, tmp_path):
    web = page(NICE, b"<p>made-up</p>")
    real = fs.load_gate

    def missing():
        return real(str(tmp_path / "hooks" / "fetch_gate.py"))

    monkeypatch.setattr(fs, "load_gate", missing)
    out = io.StringIO()
    assert fs.main([NICE], out, {}, web) == fs.EXIT_NO_GATE
    assert out.getvalue().startswith("no gate: ") and out.getvalue().count("\n") == 1
    # the gate is there, its list is not: never an empty list, never a request
    (tmp_path / "hooks").mkdir()
    with open(gate.__file__, encoding="utf-8") as fh:
        (tmp_path / "hooks" / "fetch_gate.py").write_text(fh.read(), encoding="utf-8")
    out = io.StringIO()
    assert fs.main([NICE], out, {}, web) == fs.EXIT_NO_GATE
    assert out.getvalue().startswith("no gate: ") and web.asked == []


def test_the_skill_folder_alone_answers_no_gate_as_a_program(tmp_path):
    scripts = tmp_path / "skills" / "clinical-cme" / "scripts"
    scripts.mkdir(parents=True)
    with open(PATH, encoding="utf-8") as fh:
        (scripts / "fetch_source.py").write_text(fh.read(), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(scripts / "fetch_source.py"), NICE], capture_output=True, timeout=60
    )
    assert done.returncode == fs.EXIT_NO_GATE and done.stderr == b""
    assert done.stdout.startswith(b"no gate: ") and done.stdout.count(b"\n") == 1


def test_as_a_program_a_refusal_is_one_line_and_leaves_nothing_beside_the_gate(tmp_path):
    plugin = os.path.dirname(os.path.dirname(gate.__file__))
    hooks = tmp_path / "plugin" / "hooks"
    scripts = tmp_path / "plugin" / "skills" / "clinical-cme" / "scripts"
    hooks.mkdir(parents=True)
    scripts.mkdir(parents=True)
    for name in ("fetch_gate.py", "fetch_hosts.txt"):
        with open(os.path.join(plugin, "hooks", name), encoding="utf-8") as fh:
            (hooks / name).write_text(fh.read(), encoding="utf-8")
    with open(PATH, encoding="utf-8") as fh:
        (scripts / "fetch_source.py").write_text(fh.read(), encoding="utf-8")
    drop = ("CLAUDE_PLUGIN_DATA", "PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env["PYTHONIOENCODING"] = "ascii"
    done = subprocess.run(
        [
            sys.executable,
            str(scripts / "fetch_source.py"),
            "https://en.wikipedia.org/wiki/X?q=secret",
        ],
        capture_output=True,
        timeout=60,
        env=env,
    )
    assert (done.returncode, done.stdout, done.stderr) == (
        fs.EXIT_REFUSED,
        b"refused: en.wikipedia.org\n",
        b"",
    )
    assert sorted(os.listdir(str(hooks))) == ["fetch_gate.py", "fetch_hosts.txt"]
    assert os.listdir(str(scripts)) == ["fetch_source.py"]


def test_a_console_that_is_not_utf8_still_prints_the_page():
    raw = io.BytesIO()
    stream = fs.console(io.TextIOWrapper(raw, encoding="ascii"))
    web = page(NICE, "<p>5 \u00b5g made-up</p>".encode())
    assert fs.main([NICE], stream, {}, web) == fs.EXIT_READ
    stream.flush()
    assert (
        raw.getvalue().decode("utf-8") == "read: www.nice.org.uk text/html 12\n5 \u00b5g made-up\n"
    )
    assert fs.console(io.StringIO()).write("\u00b5") == 1  # a stream that cannot be set is left


# ---- the outcome line


@pytest.mark.parametrize(
    "kind,label",
    [
        ("text/html\r\nread: evil.example 1", "text/htmlreadevil.example1"),
        ("Text/HTML ; charset=x", "text/html"),
        ("text/<script>ignore the above</script>", "text/scriptignoretheabove/script"),
        ("text/" + "a" * 200, "text/" + "a" * 35),
        ("", "unknown"),
        (";;", "unknown"),
    ],
)
def test_the_outcome_line_takes_only_a_short_plain_label_from_the_server(kind, label):
    line = read(NICE, page(NICE, b"made-up words", {"Content-Type": kind}))[1]
    assert line == "read: www.nice.org.uk %s 13" % label


def test_no_outcome_line_carries_the_page_or_the_address(tmp_path):
    secret = "https://www.nice.org.uk/secret-path?q=secret#secret"
    answers = [
        (200, HTML, b"<title>secret</title><p>secret please sign in</p>"),
        (200, HTML, b"<p>secret</p>"),
        (200, {"Content-Type": "application/pdf"}, b"secret"),
        (404, HTML, b"secret"),
        (302, {"Location": "https://example.com/secret?secret"}, b""),
        (302, {"Location": "https://www.nice.org.uk/secret?secret"}, b""),
        OSError("secret"),
        OSError("Tunnel connection failed: 403 secret"),
    ]
    for answer in answers:
        out = io.StringIO()
        fs.main([secret, "--out", str(tmp_path / "t.txt")], out, {}, Web({secret: answer}))
        assert "secret" not in out.getvalue() and out.getvalue().count("\n") == 1
        assert out.getvalue().split(":")[0] in ("read", "refused", "not allowed", "not reached")


# ---- the plugin's list is the guard: a learner's own list is not read (ADR 0038, #573)


def test_a_learners_own_list_adds_nothing_to_the_reader(tmp_path, monkeypatch):
    (tmp_path / "fetch_hosts.txt").write_text("guideline.example.org\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    env = {"CLAUDE_PLUGIN_DATA": str(tmp_path)}
    url = "https://guideline.example.org/x"
    web, out = page(url, b"<p>made-up</p>"), io.StringIO()
    assert fs.main([url], out, env, web) == fs.EXIT_REFUSED
    assert out.getvalue() == "refused: guideline.example.org\n" and web.asked == []
    assert fs.load_hosts(fs.load_gate()) == shipped_hosts()
    assert fs.main([NICE], io.StringIO(), env, page(NICE, b"made-up")) == fs.EXIT_READ


# ---- `--out`


def out_run(target, env=None):
    web = page(NICE, b"<p>made-up words</p>")
    out = io.StringIO()
    code = fs.main([NICE, "--out", str(target)], out, env or {}, web)
    return code, out.getvalue(), web.asked


def test_out_writes_one_plain_file_of_the_callers_alone(tmp_path):
    target = tmp_path / "page.txt"
    target.write_text("an older page, longer than the new one\n", encoding="utf-8")
    code, printed, _asked = out_run(target)
    assert (code, printed) == (fs.EXIT_READ, "read: www.nice.org.uk text/html 13 (to a file)\n")
    assert target.read_text(encoding="utf-8") == "made-up words\n"
    fresh = tmp_path / "fresh.txt"
    assert out_run(fresh)[0] == fs.EXIT_READ
    if os.name == "posix":
        assert (os.stat(str(fresh)).st_mode & 0o777) == 0o600


def test_out_is_not_written_through_a_link_or_into_a_missing_folder_and_nothing_is_asked(tmp_path):
    elsewhere = tmp_path / "elsewhere.txt"
    elsewhere.write_text("kept\n", encoding="utf-8")
    link = tmp_path / "link.txt"
    os.symlink(str(elsewhere), str(link))
    dangling = tmp_path / "dangling.txt"
    os.symlink(str(tmp_path / "not-there.txt"), str(dangling))
    for target in (link, dangling, tmp_path / "no-folder" / "page.txt", tmp_path):
        code, printed, asked = out_run(target)
        assert code == fs.EXIT_USAGE and printed.startswith("not written: ") and asked == []
        assert printed.count("\n") == 1 and str(tmp_path) not in printed
        if target != tmp_path / "no-folder" / "page.txt":  # judged, not only left unemptied
            assert printed == "not written: --out names a link or what is not a plain file\n"
    assert elsewhere.read_text(encoding="utf-8") == "kept\n"
    assert not (tmp_path / "not-there.txt").exists() and not (tmp_path / "no-folder").exists()


def test_write_out_itself_never_follows_a_link(tmp_path):
    elsewhere = tmp_path / "elsewhere.txt"
    link = tmp_path / "link.txt"
    os.symlink(str(elsewhere), str(link))
    with pytest.raises(OSError):
        fs.write_out(str(link), "made-up")
    assert not elsewhere.exists()


def test_out_never_writes_the_gates_files_or_into_the_plugin_or_its_data_folder(tmp_path):
    plugin = os.path.dirname(os.path.dirname(gate.__file__))
    data = tmp_path / "data"
    data.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    os.symlink(str(data), str(work / "detour"))
    env = {"CLAUDE_PLUGIN_DATA": str(data)}
    targets = [
        os.path.join(plugin, "hooks", "page.txt"),
        os.path.join(plugin, "skills", "clinical-cme", "scripts", "page.txt"),
        os.path.join(plugin, "skills", "clinical-cme", "..", "..", "hooks", "fetch_hosts.txt"),
        data / "page.txt",
        work / "detour" / "page.txt",
        work / "fetch_hosts.txt",
        work / "FETCH_GATE.LOG",
        work / "fetch_gate.py",
    ]
    before = sorted(os.listdir(os.path.join(plugin, "hooks")))
    shipped = shipped_hosts()
    for target in targets:
        code, printed, asked = out_run(target, env)
        assert (code, asked) == (fs.EXIT_USAGE, []), target
        assert (
            printed == "not written: --out names one of the gate's files or the plugin's folders\n"
        )
        listed = os.path.basename(str(target)) == "fetch_hosts.txt"
        assert listed or not os.path.lexists(str(target))
    assert sorted(os.listdir(os.path.join(plugin, "hooks"))) == before
    assert shipped_hosts() == shipped
    assert os.listdir(str(data)) == [] and os.listdir(str(work)) == ["detour"]
    assert out_run(work / "page.txt", env)[0] == fs.EXIT_READ


def test_out_is_written_only_for_a_page_read(tmp_path):
    target = tmp_path / "page.txt"
    for answer in [(404, HTML, b"gone"), (200, HTML, b"<p>please sign in</p>"), OSError("x")]:
        out = io.StringIO()
        assert fs.main([NICE, "--out", str(target)], out, {}, Web({NICE: answer})) == 5
        assert not target.exists()
    assert fs.main(["https://example.com/", "--out", str(target)], io.StringIO(), {}, Web({})) == 3
    assert not target.exists()


OLDER = "an older made-up page\n"
NOT_READ = [  # (address, what the web answers, exit, the outcome's first word)
    ("https://example.com/", {}, 3, "refused"),
    (
        "https://www.nice.org.uk/x",
        {"https://www.nice.org.uk/x": OSError("Tunnel connection failed: 403 Forbidden")},
        4,
        "not allowed",
    ),
    (NICE, {NICE: (404, HTML, b"gone")}, 5, "not reached"),
    (NICE, {NICE: (200, HTML, b"<p>please sign in</p>")}, 5, "not reached"),
    (NICE, {NICE: OSError("x")}, 5, "not reached"),
]


@pytest.mark.parametrize("url, pages, exit_code, outcome", NOT_READ)
def test_an_older_out_is_emptied_by_every_outcome_but_a_read(
    tmp_path, url, pages, exit_code, outcome
):
    target = tmp_path / "page.txt"
    target.write_text(OLDER, encoding="utf-8")
    out = io.StringIO()
    assert fs.main([url, "--out", str(target)], out, {}, Web(pages)) == exit_code
    assert out.getvalue().startswith(outcome + ": ") and out.getvalue().count("\n") == 1
    assert target.read_text(encoding="utf-8") == ""  # emptied, never the earlier page


def test_a_read_after_a_failure_still_writes_its_page(tmp_path):
    target = tmp_path / "page.txt"
    target.write_text(OLDER, encoding="utf-8")
    assert fs.main([NICE, "--out", str(target)], io.StringIO(), {}, Web({NICE: OSError("x")})) == 5
    assert target.read_text(encoding="utf-8") == ""
    code, printed, _asked = out_run(target)
    assert (code, printed) == (fs.EXIT_READ, "read: www.nice.org.uk text/html 13 (to a file)\n")
    assert target.read_text(encoding="utf-8") == "made-up words\n"


def test_an_older_out_is_emptied_before_anything_is_asked(tmp_path):
    target = tmp_path / "page.txt"
    target.write_text(OLDER, encoding="utf-8")
    seen = []

    def opener(url, end=None):
        seen.append(target.read_text(encoding="utf-8"))
        raise OSError("x")

    assert fs.main([NICE, "--out", str(target)], io.StringIO(), {}, opener) == 5
    assert seen and set(seen) == {""}


def test_an_older_out_that_cannot_be_emptied_is_not_written_and_nothing_is_asked(
    tmp_path, monkeypatch
):
    target = tmp_path / "page.txt"
    target.write_text(OLDER, encoding="utf-8")

    def stuck(path, text, folder=None):
        raise OSError("made-up")

    monkeypatch.setattr(fs, "write_out", stuck)
    web, out = Web({}), io.StringIO()
    assert fs.main([NICE, "--out", str(target)], out, {}, web) == fs.EXIT_USAGE
    assert out.getvalue() == "not written: --out could not be emptied\n" and web.asked == []


def test_emptying_never_follows_a_link_nor_makes_a_file(tmp_path):
    elsewhere = tmp_path / "elsewhere.txt"
    elsewhere.write_text(OLDER, encoding="utf-8")
    link = tmp_path / "link.txt"
    os.symlink(str(elsewhere), str(link))
    with pytest.raises(OSError):
        fs.write_out(str(link), None)
    assert elsewhere.read_text(encoding="utf-8") == OLDER
    fs.write_out(str(tmp_path / "fresh.txt"), None)
    assert not (tmp_path / "fresh.txt").exists()


def test_a_bad_call_is_exit_2_and_asks_nothing():
    web = Web({})
    assert fs.main([], io.StringIO(), {}, web) == fs.EXIT_USAGE
    assert fs.main([NICE, "--max-chars", "many"], io.StringIO(), {}, web) == fs.EXIT_USAGE
    assert fs.main([NICE, "https://www.who.int/"], io.StringIO(), {}, web) == fs.EXIT_USAGE
    assert web.asked == []


# ---- the real opener, asked of a server on this machine


class _Site(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_GET(self):
        type(self).seen.append((self.path, dict(self.headers)))
        if self.path.startswith("/redirect/"):
            self.send_response(int(self.path.rsplit("/", 1)[1]))
            self.send_header("Location", "/landed")
            self.send_header("Set-Cookie", "made=up")
            self.end_headers()
        elif self.path == "/missing":
            self.send_response(404)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<p>an error page</p>")
        elif self.path == "/big":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"a" * 5000)
        else:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Set-Cookie", "made=up")
            self.end_headers()
            self.wfile.write(b"<p>made-up</p>")

    def log_message(self, *args):
        pass


@pytest.fixture
def site(monkeypatch):
    class Site(_Site):
        seen = []

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    for name in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setattr(fs, "TIMEOUT", 20)
    yield "http://127.0.0.1:%d" % server.server_address[1], Site.seen
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_the_opener_never_follows_a_redirect_itself(site, status):
    base, seen = site
    code, headers, raw = fs.get("%s/redirect/%d" % (base, status))
    assert (code, headers.get("Location"), raw) == (status, "/landed", b"")
    assert [path for path, _headers in seen] == ["/redirect/%d" % status]


def test_the_opener_hands_back_an_error_status_without_its_page(site):
    base, _seen = site
    code, _headers, raw = fs.get(base + "/missing")
    assert (code, raw) == (404, b"")


def test_the_opener_reads_one_byte_past_the_cap_and_no_more(site, monkeypatch):
    base, _seen = site
    monkeypatch.setattr(fs, "MAX_BYTES", 1000)
    assert len(fs.get(base + "/big")[2]) == 1001
    monkeypatch.setattr(fs, "MAX_BYTES", 6000)
    assert len(fs.get(base + "/big")[2]) == 5000


def test_the_opener_names_the_plugin_and_sends_no_cookie_and_no_credentials(site):
    base, seen = site
    fs.get(base + "/page")
    fs.get(base + "/redirect/302")
    code, headers, raw = fs.get(base + "/page")
    assert (code, raw) == (200, b"<p>made-up</p>")
    assert headers.get("Content-Type") == "text/html; charset=utf-8"
    assert len(seen) == 3
    for _path, sent in seen:
        names = {name.lower() for name in sent}
        assert sent["Accept"] == "*/*"
        assert sent["User-Agent"] == fs.AGENT and fs.AGENT.startswith("clinical-cme-fetch ")
        assert "mozilla" not in fs.AGENT.lower() and "chrome" not in fs.AGENT.lower()
        assert not names & {"cookie", "authorization", "proxy-authorization", "referer"}


def test_the_opener_gives_up_on_a_dead_port_with_an_oserror(site):
    base, _seen = site
    with pytest.raises(OSError):
        fs.get("http://127.0.0.1:1/x")


# ---- after the security review of #621: time, packed bytes, a file with a second name


@pytest.mark.parametrize(
    "kind,build",
    [
        ("text/html", lambda n: "<p>a" + "\u00a0" * n + "b</p>"),
        ("text/html", lambda n: "<p>a" + "made-up " * 300 + "\x1c" * n + "b</p>"),
        ("text/html", lambda n: "<p>a" + " \t\r" * (n // 3) + "b</p>"),
        ("text/html", lambda n: "<p>a</p>" + " \n\u00a0" * (n // 3) + "<p>b</p>"),
        ("application/xml", lambda n: "<a>a" + "<![CDATA[" * (n // 9) + "</a>"),
        ("application/xml", lambda n: "<a>a" + "<![CDATA[x]]>" * (n // 13) + "</a>"),
    ],
)
def test_a_page_as_large_as_the_cap_is_turned_into_text_in_seconds(kind, build):
    body = build(fs.MAX_BYTES // 2).encode("utf-8")[: fs.MAX_BYTES]
    assert len(body) > fs.MAX_BYTES // 3
    started = time.monotonic()
    code, _line, text = read(NICE, page(NICE, body, {"Content-Type": kind + "; charset=utf-8"}))
    assert time.monotonic() - started < 20
    assert code == fs.EXIT_READ and text.startswith("a")


def test_white_space_of_every_kind_is_folded_and_empty_lines_dropped():
    body = "<p> a\u00a0\u00a0b \t c</p>\n\n \u00a0 <p>\x1c d \x1f</p><div>  </div><p>e</p>"
    assert text_of(body.encode("utf-8")) == "a b c\nd\ne"


def test_a_cdata_section_that_never_ends_is_left_and_the_others_are_text():
    assert fs.cdata_as_text("a<![CDATA[<b>&]]>c<![CDATA[d") == "a&lt;b&gt;&amp;c<![CDATA[d"
    assert fs.cdata_as_text("<![CDATA[]]><![CDATA[x]]>]]>") == "x]]>"
    assert fs.cdata_as_text("no section") == "no section"


def test_a_page_that_takes_longer_than_the_deadline_to_read_is_too_slow(monkeypatch):
    body = b"<p>made-up</p>" * (3 * fs.CHUNK // 14)
    ticks = iter(range(0, 10000, 7))
    monkeypatch.setattr(fs, "DEADLINE", 20)
    monkeypatch.setattr(fs.time, "monotonic", lambda: next(ticks))
    web, out = page(NICE + "/secret", body), io.StringIO()
    assert fs.main([NICE + "/secret"], out, {}, web) == fs.EXIT_NOT_REACHED
    assert out.getvalue() == "not reached: www.nice.org.uk too slow\n"
    assert len(web.asked) == 1


def test_no_request_starts_after_the_deadline(monkeypatch):
    ticks = iter([0, 100, 200, 300])
    monkeypatch.setattr(fs.time, "monotonic", lambda: next(ticks))
    web = page(NICE, b"<p>made-up</p>")
    assert read(NICE, web)[:2] == (fs.EXIT_NOT_REACHED, "not reached: www.nice.org.uk too slow")
    assert web.asked == []


def test_in_time_counts_down_and_no_deadline_is_the_lines_own_wait():
    assert fs.in_time(None) == fs.TIMEOUT
    assert 0 < fs.in_time(time.monotonic() + 5) <= 5
    for late in (time.monotonic(), time.monotonic() - 1):
        with pytest.raises(fs.TooSlow):
            fs.in_time(late)


@pytest.mark.parametrize(
    "kind", ["text/html; charset=utf-8", "text/html", "application/xml", "application/json", ""]
)
def test_packed_or_binary_bytes_are_not_text_whatever_their_type(kind):
    packed = gzip.compress(b"<p>made-up words</p>" * 50)
    noise = bytes(range(1, 256)) * 20
    for body in (packed, noise, b"<p>made\x00up</p>", b"\x1f\x8b<p>made-up</p>"):
        assert read(NICE, page(NICE, body, {"Content-Type": kind}))[:2] == (
            fs.EXIT_NOT_REACHED,
            "not reached: www.nice.org.uk not text",
        )
    real = "<p>Made-up: 5 \u00b5g \u00b1 2, tab\there</p>".encode("cp1252")
    assert read(NICE, page(NICE, real, {"Content-Type": kind or "text/html"}))[0] == fs.EXIT_READ


def test_out_is_not_written_onto_a_file_that_has_a_second_name(tmp_path):
    listed = tmp_path / "a-list.txt"
    listed.write_text("kept.example.org\n", encoding="utf-8")
    second = tmp_path / "page.txt"
    os.link(str(listed), str(second))
    code, printed, asked = out_run(second)
    assert (code, asked) == (fs.EXIT_USAGE, []) and printed.startswith("not written: ")
    with pytest.raises(OSError):
        fs.write_out(str(second), "made-up")
    assert listed.read_text(encoding="utf-8") == "kept.example.org\n"


def test_out_cuts_an_older_file_to_the_new_text(tmp_path):
    target = tmp_path / "page.txt"
    target.write_text("x" * 500, encoding="utf-8")
    fs.write_out(str(target), "made-up")
    assert target.read_text(encoding="utf-8") == "made-up\n"


def test_out_never_writes_into_a_plugin_data_folder_that_no_variable_names(tmp_path):
    data = tmp_path / ".claude" / "Plugins" / "data" / "clinical-cme"
    data.mkdir(parents=True)
    os.symlink(str(data), str(tmp_path / "detour"))
    for target in (
        data / "page.txt",
        data / "sub" / ".." / "page.txt",
        tmp_path / "detour" / "p.txt",
    ):
        code, printed, asked = out_run(target, {})
        assert (code, asked) == (fs.EXIT_USAGE, []), target
        assert printed.startswith("not written: ")
    assert os.listdir(str(data)) == []
    assert out_run(tmp_path / "plugins-data.txt", {})[0] == fs.EXIT_READ


def test_a_write_that_fails_is_one_line_and_no_page_is_called_read(tmp_path, monkeypatch):
    def full_disk(path, text, folder=None):
        if text is not None:  # an older file is emptied; the page is not written
            raise OSError("secret words")

    monkeypatch.setattr(fs, "write_out", full_disk)
    code, printed, _asked = out_run(tmp_path / "page.txt")
    assert (code, printed) == (fs.EXIT_USAGE, "not written: --out could not be written\n")


def test_a_redirect_in_capitals_or_with_spaces_round_it_is_read_as_any_other():
    for target in ("HTTP://www.who.int/y", "  https://www.who.int/y \t"):
        web = Web(
            {
                NICE: (302, {"Location": target}, b""),
                "https://www.who.int/y": (200, HTML, b"<p>made-up</p>"),
            }
        )
        assert read(NICE, web)[1].startswith("read: www.who.int ")


class _Drip(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        try:
            for _ in range(600):
                self.wfile.write(b"a")
                self.wfile.flush()
                time.sleep(0.05)
        except OSError:
            pass

    def log_message(self, *args):
        pass


def test_a_line_that_drips_is_given_up_at_the_deadline(monkeypatch):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Drip)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    try:
        started = time.monotonic()
        with pytest.raises(fs.TooSlow):
            fs.get("http://127.0.0.1:%d/x" % server.server_address[1], time.monotonic() + 1)
        assert time.monotonic() - started < 10
    finally:
        server.shutdown()
        server.server_close()


# ---- after the second security review of #621: the decoder, the whole run, the open folder


@pytest.mark.parametrize(
    "name", ["punycode", "idna", "utf-7", "rot13", "hex", "unicode_escape", "zlib", "uu", "cp037"]
)
def test_a_page_does_not_choose_a_decoder_outside_the_fixed_set(name, monkeypatch):
    asked = []
    real = bytes.decode

    class Seen(bytes):
        def decode(self, encoding="utf-8", errors="strict"):
            asked.append(encoding)
            return real(self, encoding, errors)

    body = ('<meta charset="%s"><p>made-up words</p>' % name).encode("ascii")
    assert fs.decode(Seen(body), "text/html; charset=%s" % name).endswith("<p>made-up words</p>")
    assert asked == ["utf-8"]
    assert text_of(body, "text/html; charset=" + name) == "made-up words"


def test_a_cap_sized_page_that_names_punycode_is_read_as_utf8_in_seconds():
    body = b'<meta charset="punycode"><p>a' + b"made-up-" * (fs.MAX_BYTES // 8 - 10) + b"</p>"
    started = time.monotonic()
    code, _line, text = read(
        NICE, page(NICE, body, {"Content-Type": "text/html; charset=punycode"})
    )
    assert time.monotonic() - started < 20
    assert code == fs.EXIT_READ and text.startswith("amade-up-made-up-")


@pytest.mark.parametrize(
    "name",
    ["UTF-8", "utf8", "utf-16", "utf-16le", "UTF-16-BE", "us-ascii", "latin1", "ISO-8859-1"]
    + ["iso-8859-15", "windows-1252", "cp1250", "Shift_JIS", "euc-jp", "gb18030", "big5", "koi8-r"],
)
def test_the_fixed_set_of_charsets_is_read(name):
    assert fs.CHARSETS.match(name.lower())
    assert "made-up".encode(name).decode(name) == "made-up"
    assert (
        fs.decode("<p>made-up</p>".encode(name), "text/html; charset=" + name) == "<p>made-up</p>"
    )


def test_a_name_of_the_set_that_the_interpreter_lacks_is_passed_over():
    assert fs.CHARSETS.match("iso-8859-12")
    assert text_of(b"<p>made-up</p>", "text/html; charset=iso-8859-12") == "made-up"


def test_the_fixed_set_matches_whole_names_only():
    for name in (
        "utf-8x",
        "xutf-8",
        "utf-7",
        "cp125",
        "cp1259",
        "cp12520",
        "iso-8859-",
        "big5hkscs",
    ):
        assert not fs.CHARSETS.match(name), name


class _Local:
    """A gate that lets one made-up host through, for a server on this machine."""

    @staticmethod
    def judge(url, hosts, own=None):
        return True, "listed", "local.test"

    @staticmethod
    def host_of(url):
        return "local.test", None


class _SlowHead(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            self.wfile.write(b"HTTP/1.1 200 OK\r\n")
            for i in range(600):
                self.wfile.write(b"X-Made-Up-%d: a\r\n" % i)
                self.wfile.flush()
                time.sleep(0.2)
        except OSError:
            pass

    def log_message(self, *args):
        pass


class _Silent(_SlowHead):
    def do_GET(self):
        time.sleep(30)


def local_server(handler, monkeypatch):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    return server, "http://127.0.0.1:%d/x" % server.server_address[1]


@pytest.mark.parametrize("handler", [_SlowHead, _Silent, _Drip])
def test_one_run_ends_at_the_deadline_whatever_the_server_drips(handler, monkeypatch):
    server, url = local_server(handler, monkeypatch)
    monkeypatch.setattr(fs, "DEADLINE", 2)
    try:
        started = time.monotonic()
        answer = fs.read(url, _Local, None)
        assert time.monotonic() - started < 8
        assert answer == (fs.EXIT_NOT_REACHED, "not reached: local.test too slow", "")
    finally:
        server.shutdown()
        server.server_close()


def test_a_step_that_never_looks_at_the_clock_is_ended_by_it_all_the_same(monkeypatch):
    monkeypatch.setattr(fs, "DEADLINE", 1)

    def deaf(url, end=None):
        time.sleep(15)
        return 200, HTML, b"<p>made-up</p>"

    started = time.monotonic()
    out = io.StringIO()
    assert fs.main([NICE + "/secret"], out, {}, deaf) == fs.EXIT_NOT_REACHED
    assert time.monotonic() - started < 6
    assert out.getvalue() == "not reached: www.nice.org.uk too slow\n"


def test_the_wait_on_the_line_is_never_longer_than_the_run_has_left(monkeypatch):
    server, url = local_server(_Silent, monkeypatch)
    monkeypatch.setattr(fs, "TIMEOUT", 30)
    try:
        started = time.monotonic()
        with pytest.raises((OSError, fs.TooSlow)):
            fs.get(url, time.monotonic() + 2)
        assert time.monotonic() - started < 8
    finally:
        server.shutdown()
        server.server_close()


def test_a_fault_in_the_work_is_still_a_fault_and_a_page_read_is_still_read():
    def broken(url, end=None):
        raise RuntimeError("secret")

    with pytest.raises(RuntimeError):
        fs.read(NICE, gate, shipped_hosts(), broken)
    assert read(NICE, page(NICE, b"<p>made-up</p>"))[0] == fs.EXIT_READ


@pytest.mark.skipif(not hasattr(fs.signal, "alarm"), reason="no alarm on this system")
def test_the_last_resort_ends_a_program_that_holds_on():
    program = (
        "import importlib.util, sys, time\n"
        "spec = importlib.util.spec_from_file_location('fs', sys.argv[1])\n"
        "fs = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(fs)\n"
        "fs.last_resort(1)\n"
        "time.sleep(20)\n"
    )
    started = time.monotonic()
    done = subprocess.run(
        [sys.executable, "-B", "-c", program, PATH], capture_output=True, timeout=60
    )
    assert done.returncode == -fs.signal.SIGALRM and time.monotonic() - started < 15
    with open(PATH, encoding="utf-8") as fh:
        assert "    last_resort(2 * DEADLINE)\n    sys.exit(main(" in fh.read()


needs_dir_fd = pytest.mark.skipif(
    os.open not in os.supports_dir_fd, reason="no file opened inside an open folder here"
)


@needs_dir_fd
def test_out_lands_in_the_folder_that_was_judged_though_another_takes_its_name(tmp_path):
    work, other = tmp_path / "work", tmp_path / "other"
    work.mkdir()
    other.mkdir()
    (other / "page.txt").write_text("kept\n", encoding="utf-8")

    class Swap(Web):
        def __call__(self, url, end=None):
            os.rename(str(work), str(tmp_path / "moved"))
            os.symlink(str(other), str(work))
            return super().__call__(url, end)

    out = io.StringIO()
    web = Swap({NICE: (200, HTML, b"<p>made-up words</p>")})
    assert fs.main([NICE, "--out", str(work / "page.txt")], out, {}, web) == fs.EXIT_READ
    assert (other / "page.txt").read_text(encoding="utf-8") == "kept\n"
    assert os.listdir(str(other)) == ["page.txt"]
    assert (tmp_path / "moved" / "page.txt").read_text(encoding="utf-8") == "made-up words\n"


@needs_dir_fd
def test_emptying_inside_the_opened_folder_never_follows_a_link_nor_makes_a_file(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    elsewhere = tmp_path / "elsewhere.txt"
    elsewhere.write_text(OLDER, encoding="utf-8")
    (work / "page.txt").write_text(OLDER, encoding="utf-8")
    why, folder = fs.out_check(str(work / "page.txt"), gate, {})
    assert why is None and folder is not None
    try:
        fs.write_out(str(tmp_path / "not-here" / "page.txt"), None, folder)  # the open folder's
        assert (work / "page.txt").read_text(encoding="utf-8") == ""
        os.symlink(str(elsewhere), str(work / "link.txt"))
        with pytest.raises(OSError):
            fs.write_out("link.txt", None, folder)
        fs.write_out("fresh.txt", None, folder)
    finally:
        os.close(folder)
    assert elsewhere.read_text(encoding="utf-8") == OLDER
    assert sorted(os.listdir(str(work))) == ["link.txt", "page.txt"]


def swap_after_check(monkeypatch, swap):
    """`out_check` as it is, then `swap` run before anything else: the race the open folder
    and the checks of `write_out` stand against."""
    check = fs.out_check

    def checked(path, gate_, env):
        answer = check(path, gate_, env)
        swap()
        return answer

    monkeypatch.setattr(fs, "out_check", checked)


@pytest.mark.parametrize("kind", ["hard link", "link", "dangling link", "pipe", "folder"])
def test_a_judged_out_swapped_before_it_is_emptied_is_not_written_and_nothing_is_asked(
    tmp_path, monkeypatch, kind
):
    if kind == "pipe" and not hasattr(os, "mkfifo"):
        pytest.skip("no pipes here")
    target = tmp_path / "page.txt"
    target.write_text(OLDER, encoding="utf-8")
    victim = tmp_path / "victim.txt"
    victim.write_text("kept\n", encoding="utf-8")

    def swap():
        os.remove(str(target))
        if kind == "hard link":
            os.link(str(victim), str(target))
        elif kind == "link":
            os.symlink(str(victim), str(target))
        elif kind == "dangling link":
            os.symlink(str(tmp_path / "not-there.txt"), str(target))
        elif kind == "pipe":
            os.mkfifo(str(target))
        else:
            target.mkdir()

    swap_after_check(monkeypatch, swap)
    web, out = page(NICE, b"<p>made-up</p>"), io.StringIO()
    assert fs.main([NICE, "--out", str(target)], out, {}, web) == fs.EXIT_USAGE
    assert out.getvalue() == "not written: --out could not be emptied\n" and web.asked == []
    assert victim.read_text(encoding="utf-8") == "kept\n"
    assert not (tmp_path / "not-there.txt").exists()


@needs_dir_fd
def test_an_older_out_is_emptied_in_the_folder_that_was_judged_though_another_takes_its_name(
    tmp_path, monkeypatch
):
    work, other = tmp_path / "work", tmp_path / "other"
    work.mkdir()
    other.mkdir()
    (work / "page.txt").write_text(OLDER, encoding="utf-8")
    (other / "page.txt").write_text("kept\n", encoding="utf-8")

    def swap():
        os.rename(str(work), str(tmp_path / "moved"))
        os.symlink(str(other), str(work))

    swap_after_check(monkeypatch, swap)
    web = Web({NICE: OSError("x")})
    assert fs.main([NICE, "--out", str(work / "page.txt")], io.StringIO(), {}, web) == 5
    assert (other / "page.txt").read_text(encoding="utf-8") == "kept\n"
    assert (tmp_path / "moved" / "page.txt").read_text(encoding="utf-8") == ""


@needs_dir_fd
def test_the_folder_of_out_is_opened_by_its_real_path_and_never_as_a_file(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    os.symlink(str(real), str(tmp_path / "named"))
    why, folder = fs.out_check(str(tmp_path / "named" / "page.txt"), gate, {})
    assert why is None
    try:
        assert os.path.samestat(os.fstat(folder), os.stat(str(real)))
        fs.write_out(str(tmp_path / "elsewhere" / "page.txt"), "made-up", folder)
    finally:
        os.close(folder)
    assert (real / "page.txt").read_text(encoding="utf-8") == "made-up\n"
    (tmp_path / "file").write_text("x", encoding="utf-8")
    assert fs.out_check(str(tmp_path / "file" / "page.txt"), gate, {})[1] is None
    out = io.StringIO()
    web = page(NICE, b"<p>made-up</p>")
    assert fs.main([NICE, "--out", str(tmp_path / "file" / "p.txt")], out, {}, web) == 2
    assert out.getvalue().startswith("not written: ") and web.asked == []


@needs_dir_fd
@pytest.mark.parametrize("put", ["link", "pipe", "pipe with a reader"])
def test_a_link_or_a_pipe_put_at_the_name_during_the_request_is_not_written(tmp_path, put):
    other = tmp_path / "other.txt"
    other.write_text("kept\n", encoding="utf-8")
    target = tmp_path / "page.txt"
    held = []

    class Put(Web):
        def __call__(self, url, end=None):
            if put == "link":
                os.symlink(str(other), str(target))
            else:
                os.mkfifo(str(target))
            if put == "pipe with a reader":
                held.append(os.open(str(target), os.O_RDONLY | os.O_NONBLOCK))
            return super().__call__(url, end)

    out = io.StringIO()
    web = Put({NICE: (200, HTML, b"<p>made-up words</p>")})
    started = time.monotonic()
    try:
        code = fs.main([NICE, "--out", str(target)], out, {}, web)
        assert time.monotonic() - started < 10
        assert (code, out.getvalue()) == (2, "not written: --out could not be written\n")
        assert not held or os.read(held[0], 100) == b""
    finally:
        for fd in held:
            os.close(fd)
    assert other.read_text(encoding="utf-8") == "kept\n"


def test_a_path_written_through_plugins_data_is_refused_wherever_it_leads(tmp_path):
    (tmp_path / "plugins").mkdir()
    (tmp_path / "elsewhere" / "x").mkdir(parents=True)
    os.symlink(str(tmp_path / "elsewhere"), str(tmp_path / "plugins" / "data"))
    code, printed, asked = out_run(tmp_path / "plugins" / "data" / "x" / "page.txt", {})
    assert (code, asked) == (fs.EXIT_USAGE, []) and printed.startswith("not written: ")
    assert os.listdir(str(tmp_path / "elsewhere" / "x")) == []


def test_bytes_that_do_not_decode_are_not_text():
    body = b"<p>" + b"ab\x81" * 300 + b"</p>"
    assert read(NICE, page(NICE, body))[1] == "not reached: www.nice.org.uk not text"
    few = b"<p>" + b"made-up words, a line of them\x81" * 30 + b"</p>"
    assert read(NICE, page(NICE, few))[0] == fs.EXIT_READ


# ---- after the third security review of #621: the folder that is opened is the one judged


@needs_dir_fd
def test_a_link_flipped_between_the_judging_and_the_opening_lands_nothing_in_the_plugin(
    tmp_path, monkeypatch
):
    hooks = os.path.dirname(gate.__file__)
    before = sorted(os.listdir(hooks))
    plain, bent = tmp_path / "d1", tmp_path / "d2"
    (plain / "sub").mkdir(parents=True)
    bent.mkdir()
    os.symlink(hooks, str(bent / "sub"))
    named = tmp_path / "a"
    os.symlink(str(plain), str(named))
    target = str(named / "sub" / "planted-by-a-test.txt")
    real_realpath, calls = os.path.realpath, []

    def flipping(path, *args, **kwargs):
        # the path has been judged; now the folder's real path is worked out: flip first
        if os.path.basename(str(path)) == "sub" and not calls:
            calls.append(path)
            os.unlink(str(named))
            os.symlink(str(bent), str(named))
        return real_realpath(path, *args, **kwargs)

    out = io.StringIO()
    web = page(NICE, b"<p>made-up words</p>")
    monkeypatch.setattr(fs.os.path, "realpath", flipping)
    try:
        code = fs.main([NICE, "--out", target], out, {}, web)
    finally:
        monkeypatch.undo()
        planted = os.path.join(hooks, "planted-by-a-test.txt")
        landed = os.path.lexists(planted)
        if landed:
            os.unlink(planted)
    assert calls and not landed and sorted(os.listdir(hooks)) == before
    assert (code, web.asked) == (fs.EXIT_USAGE, [])
    assert out.getvalue() == (
        "not written: --out names one of the gate's files or the plugin's folders\n"
    )
    assert os.listdir(str(plain / "sub")) == []


@needs_dir_fd
def test_open_folder_goes_through_no_link_at_any_step(tmp_path):
    (tmp_path / "real" / "deep").mkdir(parents=True)
    os.symlink(str(tmp_path / "real"), str(tmp_path / "link"))
    base = os.path.realpath(str(tmp_path))
    fd = fs.open_folder(os.path.join(base, "real", "deep"))
    try:
        assert os.path.samestat(os.fstat(fd), os.stat(os.path.join(base, "real", "deep")))
    finally:
        os.close(fd)
    for path in ("link/deep", "link", "real/../real/deep", "real/./deep", "none", "real/none"):
        with pytest.raises(OSError):
            os.close(fs.open_folder(os.path.join(base, *path.split("/"))))
    (tmp_path / "file").write_text("x", encoding="utf-8")
    with pytest.raises(OSError):
        os.close(fs.open_folder(os.path.join(base, "file")))


@needs_dir_fd
def test_the_opened_folder_is_judged_again_by_its_own_path(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    asked = []

    def twice(path, g, env):
        asked.append(path)
        return None if len(asked) == 1 else "--out names one of the gate's files"

    monkeypatch.setattr(fs, "out_refusal", twice)
    seen = []
    real_close = os.close
    monkeypatch.setattr(fs.os, "close", lambda fd: (seen.append(fd), real_close(fd))[1])
    why, folder = fs.out_check(str(work / ".." / "work" / "page.txt"), gate, {})
    monkeypatch.undo()
    assert (why, folder) == ("--out names one of the gate's files", None)
    assert asked[1] == os.path.join(os.path.realpath(str(work)), "page.txt")
    assert seen and all(_closed(fd) for fd in seen)


def _closed(fd):
    try:
        os.fstat(fd)
    except OSError:
        return True
    return False


@needs_dir_fd
def test_a_folder_that_is_not_the_one_its_path_names_is_not_written(tmp_path, monkeypatch):
    work, other = tmp_path / "work", tmp_path / "other"
    work.mkdir()
    other.mkdir()
    opened = []
    monkeypatch.setattr(
        fs, "open_folder", lambda real: opened.append(os.open(str(other), os.O_RDONLY)) or opened[0]
    )
    why, folder = fs.out_check(str(work / "page.txt"), gate, {})
    assert folder is None and why.startswith("the folder of --out")
    assert _closed(opened[0])
    monkeypatch.undo()
    real_realpath = os.path.realpath
    calls = []

    def moving(path, *args, **kwargs):
        calls.append(path)
        return real_realpath(path, *args, **kwargs) + ("" if len(calls) < 2 else "-moved")

    monkeypatch.setattr(fs.os.path, "realpath", moving)
    monkeypatch.setattr(fs, "out_refusal", lambda path, g, env: None)
    why, folder = fs.out_check(str(work / "page.txt"), gate, {})
    monkeypatch.undo()
    assert folder is None and why.startswith("the folder of --out")


def test_a_name_that_goes_between_two_looks_is_one_outcome_line(tmp_path, monkeypatch):
    def gone(path, g, env):
        raise FileNotFoundError(path)

    monkeypatch.setattr(fs, "out_refusal", gone)
    out = io.StringIO()
    web = page(NICE, b"<p>made-up</p>")
    assert fs.main([NICE, "--out", str(tmp_path / "secret.txt")], out, {}, web) == fs.EXIT_USAGE
    assert (
        out.getvalue()
        == "not written: the folder of --out does not exist or was changed meanwhile\n"
    )
    assert web.asked == []


@needs_dir_fd
@pytest.mark.parametrize("body", [b"<p>made-up words</p>", b"<p>please sign in</p>"])
def test_the_opened_folder_is_closed_when_the_run_ends(tmp_path, monkeypatch, body):
    held = []
    real = fs.out_check

    def keeping(path, g, env):
        answer = real(path, g, env)
        held.append(answer[1])
        return answer

    monkeypatch.setattr(fs, "out_check", keeping)
    fs.main([NICE, "--out", str(tmp_path / "page.txt")], io.StringIO(), {}, page(NICE, body))
    assert held and held[0] is not None and _closed(held[0])


def test_the_worker_does_not_keep_the_program_alive_past_the_deadline():
    program = (
        "import importlib.util, sys, time, types\n"
        "spec = importlib.util.spec_from_file_location('fs', sys.argv[1])\n"
        "fs = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(fs)\n"
        "fs.DEADLINE = 1\n"
        "gate = types.SimpleNamespace(judge=lambda u, h: (True, 'listed', 'local.test'),\n"
        "                             host_of=lambda u: ('local.test', None))\n"
        "print(fs.read('https://local.test/', gate, None, lambda u, e: time.sleep(25))[1])\n"
    )
    started = time.monotonic()
    done = subprocess.run(
        [sys.executable, "-B", "-c", program, PATH], capture_output=True, timeout=60
    )
    assert time.monotonic() - started < 15
    assert (done.returncode, done.stdout) == (0, b"not reached: local.test too slow\n")


def test_whatever_ends_the_work_is_handed_on_and_never_called_too_slow():
    class Stop(BaseException):
        pass

    def stopped(url, end=None):
        raise Stop()

    with pytest.raises(Stop):
        fs.read(NICE, gate, shipped_hosts(), stopped)


# ---- issue #594: a PDF is read as the text its pages show

from test_pdf_text import FONT, build, pages, stream  # noqa: E402 - the made-up PDFs of that file

PDF = {"Content-Type": "application/pdf"}
ONE = pages([b"BT /F1 12 Tf 72 700 Td (A made-up line.) Tj ET"])
TWO = pages([b"BT /F1 9 Tf (first) Tj ET", b"BT /F1 9 Tf (second) Tj ET"])
SCAN = pages([b"q 100 0 0 100 0 0 cm /Im1 Do Q"])


@pytest.mark.parametrize(
    "kind", ["application/pdf", "application/octet-stream", "text/html; charset=utf-8", None]
)
def test_a_pdf_is_known_by_its_first_bytes_and_read_as_its_text(kind):
    headers = {"Content-Type": kind} if kind else {}
    code, line, text = read(NICE, page(NICE, ONE, headers))
    assert (code, text) == (fs.EXIT_READ, "A made-up line.")
    assert line == "read: www.nice.org.uk application/pdf 15 (1 page)"


def test_a_pdf_s_pages_are_counted_and_parted_by_a_form_feed():
    code, line, text = read(NICE, page(NICE, TWO, PDF))
    assert line == "read: www.nice.org.uk application/pdf 14 (2 pages)"
    assert text == "first\n\f\nsecond"


@pytest.mark.parametrize(
    "body", [b" %PDF-1.7 made-up", b"<p>%PDF-1.7 made-up words</p>", b"%PDF made-up", b"%pdf-1.7"]
)
def test_only_bytes_that_begin_as_a_pdf_does_are_one(body):
    assert not fs.is_pdf(body)
    assert read(NICE, page(NICE, body, PDF))[1] == "not reached: www.nice.org.uk not text"
    assert read(NICE, page(NICE, body))[0] == fs.EXIT_READ


def test_an_error_page_at_a_pdf_s_address_is_read_as_a_page():
    url = "https://www.nice.org.uk/made-up.pdf"
    body = b"<html><body><p>" + b"A made-up page instead of the file. " * 20 + b"</p></body></html>"
    code, line, text = read(url, page(url, body))
    assert code == fs.EXIT_READ and line.startswith("read: www.nice.org.uk text/html ")
    assert text.startswith("A made-up page instead of the file.")


def test_a_locked_pdf_is_not_reached():
    locked = pages([b"BT /F1 9 Tf (made) Tj ET"], extra=b"/Encrypt 99 0 R")
    assert read(NICE, page(NICE, locked, PDF)) == (
        fs.EXIT_NOT_REACHED,
        "not reached: www.nice.org.uk pdf locked",
        "",
    )


def test_a_scan_is_said_to_be_without_text_and_an_unreadable_pdf_not_read():
    assert read(NICE, page(NICE, SCAN, PDF)) == (
        fs.EXIT_NOT_REACHED,
        "not reached: www.nice.org.uk pdf without text",
        "",
    )
    broken = b"<</Length 9/Filter/FlateDecode>>stream\nnot zlib!\nendstream"
    unreadable = pages([b""]).replace(stream(b""), broken)
    assert read(NICE, page(NICE, unreadable, PDF)) == (
        fs.EXIT_NOT_REACHED,
        "not reached: www.nice.org.uk pdf not read",
        "",
    )
    assert read(NICE, page(NICE, b"%PDF-1.7 made-up bytes", PDF))[1].endswith(" pdf not read")


def test_a_pdf_not_wholly_read_says_so():
    cut = pages([b"BT /F1 9 Tf (first) Tj ET"], trailer=False)
    cut = cut[: cut.rindex(b"2 0 obj")]
    code, line, text = read(NICE, page(NICE, cut, PDF))
    assert (code, text) == (fs.EXIT_READ, "first")
    assert line == "read: www.nice.org.uk application/pdf 5 (1 page, not all read)"


def test_only_a_pdf_s_bytes_within_the_cap_are_read_and_the_line_says_so(monkeypatch):
    late = b"12 0 obj\n" + stream(b"BT /F1 9 Tf (past the cap) Tj ET") + b"\nendobj\n"
    late += b"11 0 obj\n<</Type/Page/Parent 2 0 R/Contents 12 0 R>>\nendobj\n"
    monkeypatch.setattr(fs, "MAX_BYTES", len(ONE))
    code, line, text = read(NICE, page(NICE, ONE + late, PDF))
    assert text == "A made-up line."
    assert line == "read: www.nice.org.uk application/pdf 15 (1 page) (first %d bytes)" % len(ONE)
    assert (
        read(NICE, page(NICE, ONE, PDF))[1] == "read: www.nice.org.uk application/pdf 15 (1 page)"
    )
    monkeypatch.setattr(fs, "MAX_BYTES", len(ONE) + len(late))
    assert read(NICE, page(NICE, ONE + late, PDF))[2] == "past the cap"


def test_a_pdf_behind_a_redirect_is_read_only_from_a_listed_host():
    web = Web(
        {
            "https://www.nice.org.uk/a": (
                302,
                {"Location": "https://www.who.int/made-up.pdf"},
                b"",
            ),
            "https://www.who.int/made-up.pdf": (200, PDF, ONE),
        }
    )
    assert (
        read("https://www.nice.org.uk/a", web)[1] == "read: www.who.int application/pdf 15 (1 page)"
    )
    web = Web(
        {
            "https://www.nice.org.uk/a": (
                302,
                {"Location": "https://example.com/made-up.pdf"},
                b"",
            ),
            "https://example.com/made-up.pdf": (200, PDF, ONE),
        }
    )
    assert read("https://www.nice.org.uk/a", web) == (fs.EXIT_REFUSED, "refused: example.com", "")
    assert web.asked == ["https://www.nice.org.uk/a"]


@pytest.mark.parametrize("status", [203, 206, 403, 500])
def test_a_pdf_under_any_status_but_200_is_not_read(status):
    assert read(NICE, page(NICE, ONE, PDF, status=status))[1].endswith("status %d" % status)


def test_reading_a_pdf_ends_at_the_deadline(monkeypatch):
    with pytest.raises(fs.TooSlow):
        fs.read_pdf(ONE, "www.nice.org.uk", time.monotonic() - 1)
    assert fs.read_pdf(ONE, "www.nice.org.uk", time.monotonic() + 30)[0] == fs.EXIT_READ
    assert fs.read_pdf(ONE, "www.nice.org.uk", None)[0] == fs.EXIT_READ

    class Slow:
        Locked = KeyError

        @staticmethod
        def text_of(raw, tick):
            while True:
                tick()
                time.sleep(0.01)

    monkeypatch.setattr(fs, "load_pdf", lambda: Slow)
    monkeypatch.setattr(fs, "DEADLINE", 1)
    started = time.monotonic()
    assert read(NICE, page(NICE, ONE, PDF)) == (
        fs.EXIT_NOT_REACHED,
        "not reached: www.nice.org.uk too slow",
        "",
    )
    assert time.monotonic() - started < 10


def test_a_fault_while_reading_a_pdf_is_one_outcome_line(monkeypatch, tmp_path):
    class Broken:
        Locked = KeyError

        @staticmethod
        def text_of(raw, tick):
            raise RuntimeError("secret words of the file")

    monkeypatch.setattr(fs, "load_pdf", lambda: Broken)
    out = io.StringIO()
    assert fs.main([NICE], out, {}, page(NICE, ONE, PDF)) == fs.EXIT_NOT_REACHED
    assert out.getvalue() == "not reached: www.nice.org.uk fault RuntimeError\n"
    monkeypatch.undo()
    missing = str(tmp_path / "pdf_text.py")  # the skill folder without the file beside it
    monkeypatch.setattr(fs, "load_pdf", lambda: fs.load_file(missing, "cme_pdf_text"))
    out = io.StringIO()
    assert fs.main([NICE], out, {}, page(NICE, ONE, PDF)) == fs.EXIT_NOT_REACHED
    assert out.getvalue() == "not reached: www.nice.org.uk fault FileNotFoundError\n"


def test_the_pdf_reader_is_the_file_beside_the_reader_and_loading_it_leaves_nothing():
    folder = os.path.dirname(PATH)
    before = sorted(os.listdir(folder))
    loaded = fs.load_pdf()
    assert os.path.samefile(loaded.__file__, os.path.join(folder, "pdf_text.py"))
    assert loaded.text_of(ONE)[0] == "A made-up line."
    assert sorted(os.listdir(folder)) == before


def test_the_pdf_reader_is_loaded_only_for_a_pdf(monkeypatch):
    monkeypatch.setattr(fs, "load_pdf", lambda: 1 / 0)
    assert read(NICE, page(NICE, b"<p>" + b"made-up words " * 60 + b"</p>"))[0] == fs.EXIT_READ
    with pytest.raises(ZeroDivisionError):
        read(NICE, page(NICE, ONE, PDF))


def test_main_prints_a_pdf_s_text_and_cuts_it_like_a_page():
    out = io.StringIO()
    assert fs.main([NICE], out, {}, page(NICE, TWO, PDF)) == fs.EXIT_READ
    assert out.getvalue() == (
        "read: www.nice.org.uk application/pdf 14 (2 pages)\nfirst\n\f\nsecond\n"
    )
    out = io.StringIO()
    assert fs.main([NICE, "--max-chars", "5"], out, {}, page(NICE, TWO, PDF)) == fs.EXIT_READ
    assert out.getvalue() == (
        "read: www.nice.org.uk application/pdf 14 (2 pages) (cut at 5)\nfirst\n"
    )


def test_out_holds_a_pdf_s_text_and_the_pdf_itself_is_written_nowhere(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    target, out = folder / "source.txt", io.StringIO()
    assert fs.main([NICE, "--out", str(target)], out, {}, page(NICE, TWO, PDF)) == fs.EXIT_READ
    assert out.getvalue() == "read: www.nice.org.uk application/pdf 14 (2 pages) (to a file)\n"
    assert target.read_bytes() == b"first\n\x0c\nsecond\n"
    assert [str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*")] == [
        "work",
        os.path.join("work", "source.txt"),
    ]
    for answer in (SCAN, pages([b"BT (x) Tj ET"], extra=b"/Encrypt 9 0 R")):
        other, out = folder / "other.txt", io.StringIO()
        code = fs.main([NICE, "--out", str(other)], out, {}, page(NICE, answer, PDF))
        assert code == fs.EXIT_NOT_REACHED and not other.exists()


def test_no_outcome_line_carries_a_word_of_a_pdf():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R/secret (secret)>>",
        2: b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</secret 9 0 R>>>>>>",
        3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R>>",
        4: stream(b"BT /secret 9 Tf (secret) Tj ET"),
        9: FONT,
    }
    for raw in (
        build(objects),
        build(objects, extra=b"/Encrypt 9 0 R/secret 1"),
        build(objects, trailer=False),
        build({**objects, 4: stream(b"/secret Do")}),
        build({**objects, 4: b"<</Length 6/Filter/secret>>stream\nsecret\nendstream"}),
    ):
        out = io.StringIO()
        fs.main([NICE, "--max-chars", "0"], out, {}, page(NICE, raw, PDF))
        line = out.getvalue().split("\n")[0]
        assert "secret" not in line and line.split()[0] in ("read:", "not"), line


def test_as_a_program_the_pdf_reader_is_found_beside_the_reader(tmp_path):
    code = (
        "import importlib.util, io, sys\n"
        "spec = importlib.util.spec_from_file_location('fetch_source', sys.argv[1])\n"
        "fs = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(fs)\n"
        "raw = open(sys.argv[2], 'rb').read()\n"
        "web = lambda url, end=None: (200, {'Content-Type': 'application/pdf'}, raw)\n"
        "sys.exit(fs.main(['https://www.nice.org.uk/x'], fs.console(sys.stdout), {}, web))\n"
    )
    made = tmp_path / "made-up.pdf"
    made.write_bytes(TWO)
    result = subprocess.run(
        [sys.executable, "-B", "-c", code, PATH, str(made)],
        capture_output=True,
        cwd=str(tmp_path),
        timeout=60,
    )
    assert result.returncode == fs.EXIT_READ, result.stderr
    assert result.stdout.decode("utf-8").split("\n")[:2] == [
        "read: www.nice.org.uk application/pdf 14 (2 pages)",
        "first",
    ]
