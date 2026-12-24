# SPDX-License-Identifier: MIT
"""Issue #593: `maintain.py fetch-survey` asks every host of the fetch gate's list through the
shell reader and writes down what came back. No test touches the network: the answers are made
up (an `opener` of the tests' own, handed to the real reader), and the pages are made-up text."""

import importlib.util
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
PLUGIN = os.path.join(ROOT, "plugins", "clinical-cme")
SKILL = os.path.join(PLUGIN, "skills", "clinical-cme")


def load():
    spec = importlib.util.spec_from_file_location(
        "fetch_survey", os.path.join(ROOT, "fetch_survey.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fs = load()
reader = fs.load_file(os.path.join(SKILL, "scripts", "fetch_source.py"), "cme_fetch_source")
gate = reader.load_gate()
hosts = reader.load_hosts(gate)

LIST = """\
# a made-up list
# -- public bodies
doi.org        # resolver; check: not.a.tree.org
nice.org.uk
# -- publishers
.biomedcentral.com   # tree; check: bmcmedicine.biomedcentral.com
nejm.org
thoracic.org
"""
PAGE = (
    "<html><body><p>" + "Made-up words about ascites and nothing else. " * 30 + "</p></body></html>"
)


def entries():
    return fs.entries_of(LIST.splitlines())


class Web:
    """Made-up answers by host: a page, a redirect (`-> address`), a status, or a refusal of
    the account's proxy (`tunnel`). Every address asked is kept."""

    def __init__(self, by_host):
        self.by_host, self.asked = by_host, []

    def __call__(self, url, end=None):
        self.asked.append(url)
        answer = self.by_host.get(gate.host_of(url)[0], 404)
        if answer == "tunnel":
            raise OSError("Tunnel connection failed: 403 Forbidden")
        if isinstance(answer, int):
            return answer, {}, b""
        if answer.startswith("-> "):
            return 302, {"Location": answer[3:]}, b""
        return 200, {"Content-Type": "text/html; charset=utf-8"}, answer.encode("utf-8")


def run(asks, web):
    return fs.survey(asks, reader, gate, hosts, pause=0, opener=web, sleep=lambda s: None)


def ask(address, entry=None, kind="checks", marker=None):
    return fs.Ask(address, fs.host_of(address), kind, marker, entry, fs.host_of(address))


def test_entries_keep_order_trees_check_hosts_and_headings():
    found = entries()
    assert [e.written for e in found] == [
        "doi.org",
        "nice.org.uk",
        ".biomedcentral.com",
        "nejm.org",
        "thoracic.org",
    ]
    tree = found[2]
    assert (tree.name, tree.tree, tree.check) == (
        "biomedcentral.com",
        True,
        "bmcmedicine.biomedcentral.com",
    )
    assert found[1].group == "public bodies" and found[3].group == "publishers"
    assert found[0].check is None  # a plain entry has no check host, whatever its comment


def test_the_real_list_is_read_whole():
    with open(os.path.join(PLUGIN, "hooks", "fetch_hosts.txt"), encoding="utf-8") as fh:
        found = fs.entries_of(fh.read().splitlines())
    assert len(found) == len(set(e.written for e in found)) >= 60
    for entry in found:  # every entry is one the gate reads, a tree through its check host
        host = entry.check if entry.tree else entry.name
        assert host and gate.judge("https://%s/x" % host, hosts)[0], entry.written
        assert entry.group


def test_marker_is_the_longest_word_of_the_last_part_that_has_one():
    assert fs.marker_of("https://a.org/practice-guidelines/management-ascites-2021") == "management"
    assert fs.marker_of("https://a.org/guidance/CG113/") == "cg113"
    assert fs.marker_of("https://a.org/articles/12345/") == "articles"
    assert fs.marker_of("https://a.org/file.pdf") == "file"
    assert fs.marker_of("https://a.org/") is None
    assert fs.marker_of("https://a.org/123/45") is None


def test_doi_group_is_prefix_and_leading_letters():
    assert fs.doi_group("10.1016/j.jhep.2017.03.022") == "10.1016/j.jhep."
    assert fs.doi_group("10.1136/gutjnl-2021-1") == "10.1136/gutjnl"
    assert fs.doi_group("10.1001/2016.0287") == "10.1001/"


def test_addresses_come_from_the_data_only_each_once(tmp_path):
    skill = tmp_path / "skill"
    (skill / "templates").mkdir(parents=True)
    (skill / "templates" / "guideline_checks.json").write_text(
        json.dumps(
            {"s": "see https://www.nice.org.uk/guidance/ng1. And https://doi.org/10.1/j.x.1"}
        ),
        encoding="utf-8",
    )
    (skill / "templates" / "resource_library.md").write_text(
        "[n](https://www.nice.org.uk/guidance/ng1) (https://kdigo.org/guidelines/ckd/)",
        encoding="utf-8",
    )
    bank = tmp_path / "bank"
    (bank / "claims" / "CARD").mkdir(parents=True)
    (bank / "claims" / "CARD" / "a.jsonl").write_text(
        '{"url": "https://uroweb.org/guidelines/x"}\n', encoding="utf-8"
    )
    (bank / "claims" / "README.md").write_text("https://example.com/not-a-claim", encoding="utf-8")
    assert fs.addresses_of(str(skill)) == [
        ("https://doi.org/10.1/j.x.1", "checks"),
        ("https://www.nice.org.uk/guidance/ng1", "checks"),
        ("https://kdigo.org/guidelines/ckd/", "resources"),
    ]
    with_bank = fs.addresses_of(str(skill), str(bank))
    assert with_bank[3:] == [("https://uroweb.org/guidelines/x", "bank")]  # claims files only


def test_plan_asks_both_forms_a_tree_through_its_hosts_and_one_doi_a_group():
    addresses = [
        ("https://www.nice.org.uk/guidance/ng1", "checks"),
        ("https://www.nice.org.uk/guidance/ng2", "checks"),
        ("https://www.nice.org.uk/guidance/ng3", "checks"),
        ("https://resp.biomedcentral.com/articles/a", "bank"),
        ("https://pubmed.ncbi.nlm.nih.gov/12345/", "checks"),
        ("https://doi.org/10.1016/j.jhep.2017.1", "bank"),
        ("https://doi.org/10.1016/j.jhep.2018.2", "bank"),
        ("https://doi.org/10.1136/gut.1", "checks"),
    ]
    asks = fs.plan(entries(), addresses, reader)
    listed = [(a.host, a.kind) for a in asks if a.entry is not None]
    assert listed == [
        ("nice.org.uk", "front page"),  # the data names only the other form
        ("www.nice.org.uk", "checks"),
        ("www.nice.org.uk", "checks"),  # two of the data at most,
        ("www.nice.org.uk", "front page"),  # then the host's own front page
        ("resp.biomedcentral.com", "bank"),
        ("resp.biomedcentral.com", "front page"),
        ("bmcmedicine.biomedcentral.com", "front page"),
        ("nejm.org", "front page"),
        ("www.nejm.org", "front page"),
        ("thoracic.org", "front page"),
        ("www.thoracic.org", "front page"),
    ]
    assert all(a.host != "doi.org" for a in asks if a.entry is not None)
    forms = [a for a in asks if a.kind == "reader's form"]
    assert [a.address for a in forms][0] == "pmid:12345"
    assert forms[-1].address.startswith(reader.EPMC) and forms[-1].marker == "10.1016/j.jhep.2017.1"
    dois = [a for a in asks if a.kind.startswith("doi")]
    assert [a.label for a in dois] == ["10.1016/j.jhep.", "10.1136/gut."]  # one a group
    assert dois[0].address == "https://doi.org/10.1016/j.jhep.2017.1"
    assert dois[0].marker == "10.1016/j.jhep.2017.1"
    assert (
        len([a for a in fs.plan(entries(), addresses, reader, dois=1) if a.kind[:3] == "doi"]) == 1
    )


def test_survey_records_the_hosts_requested_and_the_marker():
    nice = entries()[1]
    web = Web(
        {"nice.org.uk": "-> https://www.nice.org.uk/guidance/ascites", "www.nice.org.uk": PAGE}
    )
    rows = run([ask("https://nice.org.uk/guidance/ascites", nice, marker="ascites")], web)
    (row,) = rows
    assert row["read"] and row["passed"] == ["nice.org.uk", "www.nice.org.uk"]
    assert row["line"].startswith("read: www.nice.org.uk text/html ")
    assert row["chars"] > 600 and row["marker"] is True
    (row,) = run([ask("https://www.nice.org.uk/x", nice, marker="nowhere")], web)
    assert row["read"] and row["marker"] is False
    (row,) = run([ask("https://www.nice.org.uk/", nice)], web)
    assert row["marker"] is None


def test_survey_names_a_refusal_a_missing_host_and_a_status():
    found = entries()
    web = Web(
        {
            "nice.org.uk": "tunnel",
            "nejm.org": "-> https://www.nejm.org/",
            "www.nejm.org": 403,
            "thoracic.org": "-> https://site.thoracic.org/",
        }
    )
    rows = run(
        [
            ask("https://nice.org.uk/", found[1], "front page"),
            ask("https://www.nice.org.uk/", found[1], "front page"),
            ask("https://nejm.org/", found[3], "front page"),
            ask("https://www.nejm.org/", found[3], "front page"),
            ask("https://thoracic.org/", found[4], "front page"),
            ask("https://www.thoracic.org/", found[4], "front page"),
        ],
        web,
    )
    assert [r["line"] for r in rows] == [
        "not allowed: nice.org.uk",  # and its `www.` form is not asked: nobody is sent there
        "not reached: www.nejm.org status 403",
        "not reached: www.nejm.org status 403",  # asked: the reader was sent there
        "refused: site.thoracic.org",
    ]
    assert not any(r["read"] or r["content"] or r["chars"] or r["marker"] for r in rows)
    assert fs.unlisted(rows) == {"site.thoracic.org": ["thoracic.org"]}
    assert not any("site.thoracic.org" in url for url in web.asked)  # refused, never requested
    assert fs.earned(rows) == {}


def test_the_www_form_is_asked_when_the_list_names_it():
    """A host no data names (#606): the list's own `asked: <host>` is why its `www.` form is
    asked, where the bare name is not allowed and sends nobody there."""
    lines = ["# -- public bodies", "nice.org.uk  # a round asked; asked: www.nice.org.uk"]
    (entry,) = fs.entries_of(lines)
    assert entry.asked == "www.nice.org.uk" and entry.check is None
    web = Web({"nice.org.uk": "tunnel", "www.nice.org.uk": PAGE})
    rows = run(fs.plan([entry], [], reader), web)
    assert [r["passed"] for r in rows] == [["nice.org.uk"], ["www.nice.org.uk"]]
    assert [w for _e, w, _c in fs.learner_entries([entry], rows)] == ["www.nice.org.uk"]
    # without the words nobody asks it
    (plain,) = fs.entries_of(["nice.org.uk"])
    assert plain.asked is None and len(run(fs.plan([plain], [], reader), web)) == 1


def test_the_www_form_is_asked_when_the_data_names_it():
    nice = entries()[1]
    web = Web({"nice.org.uk": "tunnel", "www.nice.org.uk": 404})
    rows = run(
        [
            ask("https://nice.org.uk/", nice, "front page"),
            ask("https://www.nice.org.uk/a", nice, "checks", marker="word"),
            ask("https://www.nice.org.uk/", nice, "front page"),
        ],
        web,
    )
    assert [r["line"] for r in rows] == [
        "not allowed: nice.org.uk",
        "not reached: www.nice.org.uk status 404",
        "not reached: www.nice.org.uk status 404",  # its front page too: the data names the host
    ]
    assert rows[1]["marker"] is None  # no page, no marker looked for


def test_a_host_is_named_once_however_often_it_passes_the_reader_on():
    nice = entries()[1]
    web = Web({"nice.org.uk": "-> https://www.nice.org.uk/a", "www.nice.org.uk": "-> /b"})
    web.by_host["www.nice.org.uk"] = "-> https://www.nice.org.uk/b"
    (row,) = run([ask("https://nice.org.uk/", nice, "front page")], web)
    assert row["passed"] == ["nice.org.uk", "www.nice.org.uk"]
    assert row["line"] == "not reached: www.nice.org.uk too many redirects"


def test_a_trees_own_name_is_entered_beside_the_tree_when_it_was_read():
    found = entries()
    web = Web(
        {
            "doi.org": "-> https://biomedcentral.com/a",
            "biomedcentral.com": PAGE,
            "x.biomedcentral.com": PAGE,
        }
    )
    rows = run(
        [
            ask("https://x.biomedcentral.com/a", found[2]),
            fs.Ask("https://doi.org/10.1186/s1", "doi.org", "doi, bank", "10.1186/s1", None, "g"),
        ],
        web,
    )
    learner = [(written, check) for _entry, written, check in fs.learner_entries(found, rows)]
    assert learner == [
        ("doi.org", None),
        ("*.biomedcentral.com", "x.biomedcentral.com"),
        ("biomedcentral.com", None),  # an account's `*.name` does not open the name itself
    ]


def test_a_short_page_is_read_but_earns_nothing_and_the_next_address_is_asked():
    found = entries()
    door = "<html><body><p>" + "A made-up front door. " * 10 + "</p></body></html>"
    web = Web({"www.nejm.org": door, "doi.org": "-> https://www.nejm.org/doi/x"})
    rows = run(
        [
            ask("https://www.nejm.org/a", found[3]),
            ask("https://www.nejm.org/b", found[3]),
            fs.Ask("https://doi.org/10.1056/x", "doi.org", "doi, bank", "10.1056/x", None, "g"),
        ],
        web,
    )
    assert len(rows) == 3 and all(r["read"] and not r["content"] for r in rows)
    assert all(0 < r["chars"] < reader.SHORT_TEXT for r in rows) and rows[2]["marker"] is False
    assert fs.earned(rows) == {} and fs.learner_entries(found, rows) == []
    text = fs.report(found, rows, "2026-12-19")
    left = text[text.index("## Left out") : text.index("## Hosts the reader")]
    assert "| `nejm.org` | `www.nejm.org` | `read: www.nejm.org text/html " in left
    assert "| `doi.org` | `doi.org` |" in left  # it passed the reader on to no content


def test_an_address_keeps_its_own_brackets_and_loses_the_sentences():
    assert fs.clean("https://doi.org/10.1016/S0140-6736(21)00001-1).") == (
        "https://doi.org/10.1016/S0140-6736(21)00001-1"
    )
    assert fs.clean("https://a.org/x),") == "https://a.org/x"
    found = fs.URL_RE.findall("[t](https://doi.org/10.1016/S0140-6736(21)00001-1) and more")
    assert [fs.clean(u) for u in found] == ["https://doi.org/10.1016/S0140-6736(21)00001-1"]


def test_the_second_address_of_a_host_is_asked_only_when_the_first_was_not_read():
    nice = entries()[1]
    two = [ask("https://www.nice.org.uk/a", nice), ask("https://www.nice.org.uk/b", nice)]
    web = Web({"www.nice.org.uk": PAGE})
    assert len(run(two, web)) == 1 and len(web.asked) == 1
    web = Web({"www.nice.org.uk": 404})
    assert len(run(two, web)) == 2 and len(web.asked) == 2


def test_a_host_earns_its_place_only_in_a_run_that_was_read():
    found = entries()
    web = Web(
        {
            "doi.org": "-> https://resp.biomedcentral.com/articles/a",
            "resp.biomedcentral.com": PAGE,
            "www.nice.org.uk": PAGE,
            "nice.org.uk": "-> https://www.nice.org.uk/",
            "nejm.org": "-> https://www.nejm.org/",
            "www.nejm.org": 403,
        }
    )
    rows = run(
        [
            ask("https://nice.org.uk/", found[1], "front page"),
            ask("https://nejm.org/", found[3], "front page"),
            fs.Ask(
                "https://doi.org/10.1186/s1-2", "doi.org", "doi, bank", "10.1186/s1-2", None, "g"
            ),
        ],
        web,
    )
    assert list(fs.earned(rows)) == [
        "nice.org.uk",
        "www.nice.org.uk",
        "doi.org",
        "resp.biomedcentral.com",
    ]
    learner = [(written, check) for _entry, written, check in fs.learner_entries(found, rows)]
    assert learner == [  # the gate's order; the tree once, through a host that was read
        ("doi.org", None),
        ("nice.org.uk", None),
        ("www.nice.org.uk", None),
        ("*.biomedcentral.com", "resp.biomedcentral.com"),
    ]
    text = fs.websites_text(found, rows, "2026-12-19")
    body = [line for line in text.splitlines() if line and not line.startswith("#")]
    assert body == [
        "doi.org",
        "nice.org.uk",
        "www.nice.org.uk",
        "*.biomedcentral.com  # check: resp.biomedcentral.com",
    ]
    assert "# -- public bodies" in text and "# -- publishers" in text
    assert "nejm" not in text


def test_the_report_holds_hosts_outcomes_and_counts_never_a_path_or_a_doi():
    found = entries()
    web = Web(
        {
            "doi.org": "-> https://resp.biomedcentral.com/articles/secret-path?q=1",
            "resp.biomedcentral.com": PAGE,
            "www.nice.org.uk": PAGE,
            "thoracic.org": "-> https://site.thoracic.org/",
        }
    )
    rows = run(
        [
            ask("https://www.nice.org.uk/guidance/ascites-topic", found[1], marker="ascites"),
            ask("https://thoracic.org/", found[4], "front page"),
            fs.Ask(
                "https://doi.org/10.1186/s1-2",
                "doi.org",
                "doi, bank",
                "10.1186/s1-2",
                None,
                "10.1186/s",
            ),
        ],
        web,
    )
    text = fs.report(found, rows, "2026-12-19", bank=True)
    for hidden in ("secret-path", "q=1", "ascites", "s1-2", "Made-up", "guidance/"):
        assert hidden not in text, hidden
    assert "| `nice.org.uk` | `www.nice.org.uk` | checks | www.nice.org.uk |" in text
    assert "| yes |" in text and "2026-12-19" in text
    assert "- Where:" not in text
    noted = fs.report(found, rows, "2026-12-19", note="a made-up session | here.")
    assert "\n- Where: a made-up session / here.\n- Addresses asked: 3 (2 read).\n" in noted
    assert "`*.biomedcentral.com`" in text  # what a learner enters
    assert "| `site.thoracic.org` | `thoracic.org` |" in text  # sent to an unlisted host
    left = text[text.index("## Left out") : text.index("## Hosts the reader")]
    assert "| `nejm.org` | `nejm.org` | `not asked` |" in left
    assert "| `thoracic.org` | `thoracic.org` | `refused: site.thoracic.org` |" in left
    assert "biomedcentral" not in left and "`www.nice.org.uk`" not in left
    assert "| `nice.org.uk` | `nice.org.uk` |" not in left  # a form nobody asked has no row


def test_a_fault_of_the_reader_is_a_row_not_a_traceback():
    def broken(url, end=None):
        raise ValueError("made-up fault with a /path")

    (row,) = run([ask("https://www.nice.org.uk/a", entries()[1])], broken)
    assert (
        not row["read"] and row["line"].startswith("not reached: ") and "/path" not in row["line"]
    )


def test_the_command_is_the_maintainers_and_never_ships():
    for folder, _dirs, files in os.walk(PLUGIN):
        assert "fetch_survey.py" not in files, folder
    with open(os.path.join(ROOT, "maintain.py"), encoding="utf-8") as fh:
        assert '"fetch-survey"' in fh.read()


def test_where_the_data_names_addresses_a_front_page_alone_earns_nothing():
    found = entries()
    web = Web({"www.nice.org.uk": PAGE, "nice.org.uk": "-> https://www.nice.org.uk/"})
    records_fail = [
        ask("https://nice.org.uk/", found[1], "front page"),
        ask("https://www.nice.org.uk/a", found[1], "checks"),
        ask("https://www.nice.org.uk/", found[1], "front page"),
    ]
    web.by_host["www.nice.org.uk"] = PAGE
    rows = run(records_fail, web)
    assert list(fs.earned(rows)) == ["nice.org.uk", "www.nice.org.uk"]  # the data's address read

    class Records(Web):  # the front page reads, a record does not
        def __call__(self, url, end=None):
            self.asked.append(url)
            if url.endswith("/a"):
                return 203, {}, b""
            return super().__call__(url, end)

    rows = run(
        records_fail,
        Records({"www.nice.org.uk": PAGE, "nice.org.uk": "-> https://www.nice.org.uk/"}),
    )
    assert [r["content"] for r in rows] == [True, False, True]
    assert fs.earned(rows) == {}
    only_front = run([ask("https://nejm.org/", found[3], "front page")], Web({"nejm.org": PAGE}))
    assert list(fs.earned(only_front)) == ["nejm.org"]  # the data names no address of it
    both = Records({"www.nice.org.uk": PAGE, "nice.org.uk": "tunnel", "nejm.org": PAGE})
    rows = run(records_fail + [ask("https://nejm.org/", found[3], "front page")], both)
    assert list(fs.earned(rows)) == ["nejm.org"]  # another entry's records decide nothing of it


def test_a_host_with_many_outcomes_is_summed_up_in_the_left_out_table():
    found = entries()

    class Varied(Web):  # the resolver sends the reader on; each landing fails in its own way
        def __call__(self, url, end=None):
            self.asked.append(url)
            if "doi.org" in url:
                return 302, {"Location": "https://www.nejm.org/x"}, b""
            return 400 + len(self.asked), {}, b""

    def dois(count):
        return [
            fs.Ask("https://doi.org/10.1/%d" % n, "doi.org", "doi, bank", "m", None, "g")
            for n in range(count)
        ]

    text = fs.report(found, run(dois(fs.MANY), Varied({})), "2026-12-19")
    assert "runs through it" not in text and "status 402; not reached" in text
    text = fs.report(found, run(dois(fs.MANY + 1), Varied({})), "2026-12-19")
    assert "| `doi.org` | `doi.org` | `5 runs through it, none with content` |" in text


def test_the_committed_survey_has_a_line_for_every_listed_host_and_no_address():
    with open(os.path.join(PLUGIN, "hooks", "fetch_hosts.txt"), encoding="utf-8") as fh:
        listed = fs.entries_of(fh.read().splitlines())
    with open(os.path.join(ROOT, "docs", "fetch-survey.md"), encoding="utf-8") as fh:
        text = fh.read()
    for entry in listed:
        assert "| `%s` | `" % entry.written in text, entry.written
    assert "://" not in text and "?" not in text  # hosts, outcome lines and counts only
    assert text.startswith("# Fetch survey") and " on 20" in text.splitlines()[2]
