# SPDX-License-Identifier: MIT
"""Issue #555: `scripts/fetch_source.py` reads a source page from the shell, under the fetch
gate's own list and rules, at the first address and at every redirect. No test here touches
the network: the opener is a table of made-up answers."""

import importlib.util
import io
import os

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

    def __call__(self, url):
        self.asked.append(url)
        answer = self.pages[url]
        if isinstance(answer, Exception):
            raise answer
        return answer


def read(url, web):
    return fs.read(url, gate, shipped_hosts(), None, web)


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


def test_the_learners_own_list_is_read_from_the_data_folder(tmp_path):
    (tmp_path / "fetch_hosts.txt").write_text("guideline.example.org\n", encoding="utf-8")
    hosts, own = fs.load_lists(fs.load_gate(), {"CLAUDE_PLUGIN_DATA": str(tmp_path)})
    web = Web({"https://guideline.example.org/x": (200, HTML, b"<p>ok</p>")})
    assert fs.read("https://guideline.example.org/x", gate, hosts, own, web)[0] == fs.EXIT_READ
    assert fs.read("https://guideline.example.org/x", gate, hosts, None, web)[0] == fs.EXIT_REFUSED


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

    def flaky(url):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert fs.read("https://www.who.int/x", gate, shipped_hosts(), None, flaky)[0] == fs.EXIT_READ
    web = Web({"https://www.who.int/x": OSError("Tunnel connection failed: 403 Forbidden")})
    assert read("https://www.who.int/x", web)[0] == fs.EXIT_NOT_ALLOWED and len(web.asked) == 1
    web = Web({"https://www.who.int/x": OSError("timed out")})
    assert read("https://www.who.int/x", web)[0] == fs.EXIT_NOT_REACHED and len(web.asked) == 2
