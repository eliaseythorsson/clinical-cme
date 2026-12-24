# SPDX-License-Identifier: MIT
"""Issue #598: a host on the plugin's list that the learner's account does not allow ("Allowed
websites", ADR 0038) is the learner's to fix. The shell reader says `not allowed: <host>`, the
checkers write it among the routes tried, `finish-prepare` counts it beside `fetch_refused`
(`fetch_not_allowed`), and the prepared round names those sites to the learner once, at `start`.
`not reached: <host> …` (the site's own refusal) is not counted. Made-up text."""

import json
import os

import pytest

from examples import cme
from test_fetch_refused import ref, with_tried
from test_finish_prepare import evidence, nxt  # noqa: F401 - the fixture, imported by name
from test_turn import load_turn

# hosts on the list a learner enters (hooks/allowed_websites.txt, #593)
LISTED = ("pmc.ncbi.nlm.nih.gov", "www.who.int")


# ---- the count


def test_fetch_not_allowed_reads_only_tried_lines_and_only_host_names():
    text = (
        "### 1. A made-up claim\n**Status:** not verified\n"
        "**What the source says:** not allowed: not-counted.example\n"
        "**Tried:** society page (error); not allowed: Repo.Example.NET; PubMed abstract; "
        "not allowed: `files.example.org`; not allowed: repo.example.net.\n\n"
        "- made/up/fact | dropped | not reached | tried: not allowed: cards.example.com\n"
        "**Tried:** not reached: site.example.org browser check; refused: other.example.org; "
        "not reached: x.example.org (no answer)\n"
    )
    assert cme.fetch_not_allowed([text, "", None]) == {
        "count": 4,
        "hosts": ["cards.example.com", "files.example.org", "repo.example.net"],
    }
    # each reading counts only its own kind
    assert cme.fetch_refused([text]) == {"count": 1, "hosts": ["other.example.org"]}
    assert cme.fetch_not_allowed([]) == {"count": 0, "hosts": []}


def test_nothing_but_a_host_name_is_read_after_not_allowed():
    """A path, a port, a user, markup or an address is never taken, nor any part of it."""
    smuggled = [
        "not allowed: evil.example.org/steal?q=1",
        "not allowed: evil.example.org:8080",
        "not allowed: user@evil.example.org",
        "not allowed: https://evil.example.org/path",
        "not allowed: <script>alert(1)</script>",
        "not allowed: <a href=x>evil.example.org</a>",
        "not allowed: SECRET-ROUTE",
        "not allowed: 192.0.2.7",
        "not allowed: localhost",
        "not allowed: a..b",
        "not allowed: evil.example.org\\path",
        "not allowed:",
    ]
    text = "".join("**Tried:** %s\n" % s for s in smuggled)
    assert cme.fetch_not_allowed([text]) == {"count": 0, "hosts": []}


def test_a_host_that_runs_on_into_anything_is_refused_whole():
    """The end of a host is what may follow it (the line's end, a space, a backtick, `,;)`), so
    text that runs on is refused, never cut down to a shorter host."""
    for tail in ("?x", "#x", "%2f", "\\x", "_x", "~x", "\u0445", "\u200b.org", "*x", "!", "/"):
        line = "**Tried:** not allowed: evil.example.org%s\n" % tail
        assert cme.fetch_not_allowed([line]) == {"count": 0, "hosts": []}, tail
    line = "**Tried:** not allowed: who.int\u0445; next route\n"
    assert cme.fetch_not_allowed([line])["count"] == 0
    for end in ("", " (proxy)", "`", ",", ";", ")", ".", ". Next"):
        line = "**Tried:** not allowed: `good.example.org%s\n" % end
        assert cme.fetch_not_allowed([line])["hosts"] == ["good.example.org"], end


def test_fetch_not_allowed_caps_the_hosts_it_names():
    lines = "".join("**Tried:** not allowed: h%03d.example.org\n" % i for i in range(60))
    got = cme.fetch_not_allowed([lines])
    assert got["count"] == 60 and len(got["hosts"]) == cme.FETCH_REFUSED_HOSTS_MAX
    assert got["hosts"][0] == "h000.example.org"


def not_allowed_evidence(nxt):  # noqa: F811 - the fixture, passed in
    nxt.write(
        os.path.join("next", "evidence_questions.md"),
        with_tried(
            evidence(claims=5, not_verified=1),
            "**Tried:** not allowed: %s; refused: repo.example.net; "
            "not reached: b.example.org browser check" % LISTED[0],
        ),
    )
    nxt.write(
        os.path.join("next", "evidence_case.md"),
        with_tried(
            evidence(claims=6, not_verified=2),
            "**Tried:** not allowed: %s; not allowed: unlisted.example.org; "
            "not allowed: %s/SECRET" % (LISTED[1], LISTED[0]),
        ),
    )


def test_finish_prepare_counts_the_sites_the_account_lacks(nxt):  # noqa: F811
    not_allowed_evidence(nxt)
    r, out = nxt.finish()
    assert out["stashed"] is True
    # two `not verified` blocks in the case's file, each with the line: 1 + 2 * 2
    assert out["fetch_not_allowed"] == {
        "count": 5,
        "hosts": sorted([LISTED[0], LISTED[1], "unlisted.example.org"]),
    }
    assert out["fetch_refused"] == {"count": 1, "hosts": ["repo.example.net"]}
    assert "SECRET" not in r.stdout + r.stderr
    kept = nxt.payload()["plan"]["prepared"]["fetch_not_allowed"]
    assert kept == out["fetch_not_allowed"]


def test_finish_prepare_says_nothing_when_every_site_was_allowed(nxt):  # noqa: F811
    _, out = nxt.check().finish()
    assert "fetch_not_allowed" not in out
    assert "fetch_not_allowed" not in nxt.payload()["plan"]["prepared"]
    nxt.write(
        os.path.join("next", "evidence_questions.md"),
        with_tried(
            evidence(claims=5, not_verified=1),
            "**Tried:** not reached: %s browser check" % LISTED[0],
        ),
    )
    _, out = nxt.finish()
    assert "fetch_not_allowed" not in out


# ---- the learner's line, at the start of the prepared round


def test_the_line_names_only_hosts_on_the_plugins_list():
    kept = {"count": 9, "hosts": [LISTED[0], "unlisted.example.org", "<b>", 7, "x.example/p"]}
    got = cme.not_allowed_line(kept)
    assert got["entries"] == [LISTED[0]]
    assert LISTED[0] in got["say"] and "unlisted" not in got["say"]
    assert cme.not_allowed_line({"count": 1, "hosts": ["unlisted.example.org"]}) is None
    for bad in (None, {}, {"hosts": "pmc.ncbi.nlm.nih.gov"}, [LISTED[0]]):
        assert cme.not_allowed_line(bad) is None, bad
    # never `evil` + a listed name, nor a name under one that is not a tree
    assert cme.not_allowed_line({"hosts": ["evilpmc.ncbi.nlm.nih.gov"]}) is None
    assert cme.not_allowed_line({"hosts": ["x.pmc.ncbi.nlm.nih.gov"]}) is None


def test_the_line_reads_the_list_as_the_gate_does(tmp_path):
    path = tmp_path / "list.txt"
    path.write_text("plain.example.org  # one host\n.tree.example.net\n", encoding="utf-8")
    hosts = [
        "plain.example.org",
        "www.plain.example.org",
        "a.plain.example.org",
        "tree.example.net",
        "deep.journal.tree.example.net",
        "nottree.example.net",
    ]
    got = cme.not_allowed_line({"hosts": hosts}, path=str(path))
    # named as the learner adds them: an account's entry opens exactly the host written (ADR
    # 0038), so each host as it failed, and `*.name` only for one strictly under a tree
    assert got["entries"] == [
        "plain.example.org",
        "www.plain.example.org",
        "tree.example.net",
        "*.tree.example.net",
    ]
    # the bare name of a tree is never named as the tree, which does not open it
    assert cme.not_allowed_line({"hosts": ["tree.example.net"]}, path=str(path))["entries"] == [
        "tree.example.net"
    ]
    # two hosts under one tree: the tree once
    two = {"hosts": ["a.tree.example.net", "b.tree.example.net"]}
    assert cme.not_allowed_line(two, path=str(path))["entries"] == ["*.tree.example.net"]
    # what is no host name is never taken, even where a tree would cover it
    for bad in ("<b>x</b>.tree.example.net", "a b.tree.example.net", "x/y.tree.example.net"):
        assert cme.not_allowed_line({"hosts": [bad]}, path=str(path)) is None, bad


def test_with_no_list_to_read_nothing_is_named(tmp_path, monkeypatch):
    """Failing closed: no list, or a list that is there but cannot be read, names nothing, and the
    gate's list is read only while nothing at all is at the place of the plugin's own."""
    kept = {"count": 2, "hosts": [LISTED[0], "unlisted.example.org"]}
    assert cme.not_allowed_line(kept, path=str(tmp_path / "missing.txt")) is None
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    own = hooks / cme.WEBSITES_LIST
    monkeypatch.setattr(cme, "websites_list_path", lambda: str(own))
    assert cme.not_allowed_line(kept) is None  # neither list there
    (hooks / cme.GATE_LIST).write_text(LISTED[0] + "\n", encoding="utf-8")
    assert cme.not_allowed_line(kept)["entries"] == [LISTED[0]]  # only the gate's list there
    for unreadable in (
        b"\xff\xfe not utf-8\n",
        b"a.example.org\n" * (cme.WEBSITES_LIST_MAX // 14 + 1),
    ):
        own.write_bytes(unreadable)
        assert cme.not_allowed_line(kept) is None, unreadable[:12]
    own.unlink()
    own.mkdir()  # not a file: no list, and never the gate's instead
    assert cme.not_allowed_line(kept) is None


def test_on_the_shipped_list_each_host_is_named_as_it_failed():
    """`www.ebi.ac.uk` is not opened by `ebi.ac.uk` (measured, ADR 0038), so each is named as
    it failed. A host the survey left out of the learner's list (#593: the journals, whose
    pages answer no program) is not named: adding it would read nothing."""
    for host in ("www.ebi.ac.uk", "ebi.ac.uk", "kdigo.org", "www.nice.org.uk"):
        assert cme.not_allowed_line({"hosts": [host]})["entries"] == [host], host
    for host in ("www.nejm.org", "nejm.org", "bmcmedicine.biomedcentral.com", "doi.org"):
        assert cme.not_allowed_line({"hosts": [host]}) is None, host


def test_the_line_is_capped(tmp_path):
    path = tmp_path / "list.txt"
    path.write_text("".join("h%03d.example.org\n" % i for i in range(40)), encoding="utf-8")
    hosts = ["h%03d.example.org" % i for i in range(40)]
    got = cme.not_allowed_line({"hosts": hosts}, path=str(path))
    assert got["entries"] == hosts[: cme.FETCH_REFUSED_HOSTS_MAX]


def set_in_store(nxt, **changes):  # noqa: F811
    """The published ledger with `websites_told` (null: none) and the learner's word changed."""
    path = nxt.p("store", "data", "state.json")
    with open(path, encoding="utf-8") as fh:
        st = json.load(fh)
    st["config"]["websites_reminder"] = changes.get("reminder", True)
    st.pop("websites_told", None)
    if changes.get("told"):
        st["websites_told"] = {"on": "2026-11-01", "session": None, "offered": True}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)


@pytest.mark.parametrize("changes", [{}, {"told": True, "reminder": False}])
def test_nothing_before_the_first_close_and_nothing_once_declined(nxt, changes):  # noqa: F811
    """#599, the owner's decision of 2026-12-24."""
    not_allowed_evidence(nxt)
    nxt.finish()
    nxt.publish()
    nxt.forget_job()
    set_in_store(nxt, **changes)
    out = nxt.start("2026-11-03")
    assert out["prepared"]["used"] is True and "fetch_not_allowed" not in out


def test_a_prepared_round_tells_the_learner_once_at_start(nxt):  # noqa: F811
    not_allowed_evidence(nxt)
    nxt.finish()
    nxt.publish()
    nxt.forget_job()
    set_in_store(nxt, told=True)
    out = nxt.start("2026-11-03")
    assert out["prepared"]["used"] is True
    line = out["fetch_not_allowed"]
    # each as it failed, both on the learner's list
    assert line["entries"] == sorted(LISTED)
    assert "unlisted" not in line["say"] and "SECRET" not in line["say"]
    say = load_turn().started(None, None, out)["say"]
    assert [s["line"] for s in say].count(line["say"]) == 1


def test_a_round_whose_sites_were_all_allowed_says_nothing_at_start(nxt):  # noqa: F811
    nxt.check().finish()
    nxt.publish()
    nxt.forget_job()
    out = nxt.start("2026-11-03")
    assert out["prepared"]["used"] is True and "fetch_not_allowed" not in out


def test_the_command_descriptions_name_the_count_and_the_line():
    assert "`fetch_not_allowed`" in ref(os.path.join("commands", "finish-prepare.md"))
    assert "`not allowed: <host>`" in ref(os.path.join("commands", "finish-prepare.md"))
    assert "`fetch_not_allowed`" in ref(os.path.join("commands", "start.md"))
