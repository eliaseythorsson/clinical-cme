# SPDX-License-Identifier: MIT
"""Issue #555, "never wait": a fetch that is refused is a route tried, never a reason to stop or
to look for a way round, and `finish-prepare` counts the refusals with their hosts, so that the
fetch gate's list (`plugins/clinical-cme/hooks/fetch_hosts.txt`) can be tuned. Made-up text."""

import os
import re

from conftest import Work
from examples import cme, maintain
from test_fetch_gate import gate, shipped_hosts
from test_finish_prepare import evidence, nxt  # noqa: F401 - the fixture, imported by name

REFS = os.path.join(os.path.dirname(cme.__file__), "..", "references")


def ref(name):
    with open(os.path.join(REFS, name), encoding="utf-8") as fh:
        return fh.read()


def with_tried(text, tried):
    assert "**Tried:** PMC (browser check)" in text
    return text.replace(
        "**Tried:** PMC (browser check); PubMed abstract (no figure); SECRET-ROUTE", tried
    )


# ---- the count


def test_fetch_refused_reads_only_tried_lines_and_only_host_names():
    text = (
        "### 1. A made-up claim\n**Status:** not verified\n"
        "**What the source says:** refused: not-counted.example\n"
        "**Tried:** society page (error); refused: Repo.Example.NET; PubMed abstract (no figure); "
        "refused: `files.example.org`; refused: repo.example.net.\n\n"
        "- made/up/fact | dropped | not reached | tried: refused: cards.example.com (the gate)\n"
        "**Tried:** refused: <script>; refused: SECRET-ROUTE; refused: 192.0.2.7; refused: "
        "localhost; refused: a..b; refused: https://x.example/path; refused:\n"
    )
    assert cme.fetch_refused([text, "", None]) == {
        "count": 4,
        "hosts": ["cards.example.com", "files.example.org", "repo.example.net"],
    }
    assert cme.fetch_refused([]) == {"count": 0, "hosts": []}


def test_fetch_refused_caps_the_hosts_it_names():
    lines = "".join("**Tried:** refused: h%03d.example.org\n" % i for i in range(60))
    got = cme.fetch_refused([lines])
    assert got["count"] == 60 and len(got["hosts"]) == cme.FETCH_REFUSED_HOSTS_MAX
    assert got["hosts"][0] == "h000.example.org"


def test_finish_prepare_counts_the_refused_fetches_with_their_hosts(nxt):  # noqa: F811
    nxt.write(
        os.path.join("next", "evidence_questions.md"),
        with_tried(
            evidence(claims=5, not_verified=1),
            "**Tried:** refused: repo.example.net; PubMed abstract (no figure)",
        ),
    )
    nxt.write(
        os.path.join("next", "evidence_case.md"),
        with_tried(
            evidence(claims=6, not_verified=2),
            "**Tried:** society page (error); refused: repo.example.net; refused: b.example.org",
        ),
    )
    r, out = nxt.finish()
    assert out["fetch_refused"] == {"count": 5, "hosts": ["b.example.org", "repo.example.net"]}
    assert out["stashed"] is True
    assert "SECRET" not in r.stdout + r.stderr


def test_finish_prepare_says_nothing_when_no_fetch_was_refused(nxt):  # noqa: F811
    _, out = nxt.check().finish()
    assert "fetch_refused" not in out
    nxt.write(os.path.join("next", "evidence_questions.md"), evidence(claims=5, not_verified=1))
    _, out = nxt.finish()
    assert "fetch_refused" not in out


# ---- kept with the round, read by its testing note (issue #573)


def refused_evidence(nxt):  # noqa: F811 - the fixture, passed in
    nxt.write(
        os.path.join("next", "evidence_questions.md"),
        with_tried(evidence(claims=5, not_verified=1), "**Tried:** refused: repo.example.net"),
    )
    nxt.write(
        os.path.join("next", "evidence_case.md"),
        with_tried(evidence(claims=6, not_verified=2), "**Tried:** refused: b.example.org"),
    )


def test_the_count_is_kept_in_the_prepared_rounds_plan(nxt):  # noqa: F811
    refused_evidence(nxt)
    _, out = nxt.finish()
    assert out["stashed"] is True
    kept = {"count": 3, "hosts": ["b.example.org", "repo.example.net"]}
    assert nxt.payload()["plan"]["prepared"]["fetch_refused"] == kept
    # the plan the author drafted from is left as it was
    assert "fetch_refused" not in nxt.read_json("next", "plan.json")["prepared"]


def test_a_count_of_none_refused_is_kept_too(nxt):  # noqa: F811
    _, out = nxt.check().finish()
    assert out["stashed"] is True and "fetch_refused" not in out
    assert nxt.payload()["plan"]["prepared"]["fetch_refused"] == {"count": 0, "hosts": []}


def test_a_round_prepared_without_a_checker_keeps_no_count(nxt):  # noqa: F811
    refused_evidence(nxt)
    _, out = nxt.finish("--no-evidence")
    assert out["stashed"] is True
    assert "fetch_refused" not in nxt.payload()["plan"]["prepared"]


def note_with_plan(work, prepared, sid="S0001"):
    """The testing note of a round played and closed, its plan.json carrying `prepared`."""
    work.init()
    work.save_round("2026-11-01")
    work.close_round("2026-11-01")
    if prepared is not None:
        work.write("plan.json", {"prepared": prepared})
    out = work.run_json(
        "--today", "2026-11-03", "testing-note", "--work", work.path, "--feedback", "{}"
    )
    assert out["session"] == sid
    return work.read_json("publish", "data", "testing", "%s.json" % sid)


KEPT = {"count": 3, "hosts": ["b.example.org", "repo.example.net"]}


def test_the_testing_note_carries_the_count_of_its_prepared_round(work):
    note = note_with_plan(work, {"used": True, "session_id": "S0001", "fetch_refused": KEPT})
    assert note["fetch_refused"] == KEPT


def test_the_testing_note_says_null_when_the_round_brought_no_count(tmp_path):
    for i, prepared in enumerate(
        (
            None,  # a round written at the session: no prepared plan
            {"session_id": "S0001", "fetch_refused": KEPT},  # prepared, not used
            {"used": True, "session_id": "S0002", "fetch_refused": KEPT},  # another round's
            {"used": True, "session_id": "S0001"},  # prepared without a checker
            {"used": True, "session_id": "S0001", "fetch_refused": {"count": "3"}},
            {"used": True, "session_id": "S0001", "fetch_refused": {"count": True}},
            {"used": True, "session_id": "S0001", "fetch_refused": {"count": -1}},
            {"used": "yes", "session_id": "S0001", "fetch_refused": KEPT},
        )
    ):
        (tmp_path / str(i)).mkdir()
        work = Work(tmp_path / str(i))
        assert note_with_plan(work, prepared)["fetch_refused"] is None, prepared


def test_the_testing_note_names_hosts_only_and_at_most_the_cap(work):
    many = [7, None, "<script>", "https://x.example/p"]
    many += ["h%03d.example.org" % i for i in range(40)]
    got = note_with_plan(
        work,
        {"used": True, "session_id": "S0001", "fetch_refused": {"count": 40, "hosts": many}},
    )["fetch_refused"]
    assert got["count"] == 40 and got["hosts"] == many[4 : 4 + cme.FETCH_REFUSED_HOSTS_MAX]


def test_a_prepared_rounds_count_reaches_its_testing_note(nxt):  # noqa: F811
    """End to end: finish-prepare, the store, start with the round prepared ahead, the plan."""
    refused_evidence(nxt)
    nxt.finish()
    nxt.publish()
    nxt.forget_job()
    out = nxt.start("2026-11-03")
    assert out["prepared"]["used"] is True
    plan = nxt.read_json("plan.json")
    assert plan["prepared"]["fetch_refused"] == {
        "count": 3,
        "hosts": ["b.example.org", "repo.example.net"],
    }
    sid = out["plan"]["session_id"]
    assert cme.prepared_fetch_refused(nxt.path, sid) == plan["prepared"]["fetch_refused"]


def test_the_command_description_names_the_count():
    assert "`fetch_refused`" in ref(os.path.join("commands", "finish-prepare.md"))


# ---- the briefs


def test_every_fetching_brief_says_a_refused_fetch_is_not_gone_round():
    """The checkers' rule is written once, in checker_rules.md §2; the two briefs whose readers do
    not read that file (the claims checker, the claims-first author) carry their own line."""
    for name in ("checker_rules.md", "claims_check.md", "author_claims.md"):
        text = " ".join(ref(name).split())
        assert "refused" in text, name
        assert "`refused: <host>`" in text, name
        for word in ("mirror", "cached copy", "shell"):
            assert word in text, (name, word)
    rules = " ".join(ref("checker_rules.md").split())
    assert "A **refused** fetch is a route tried" in rules and "take the next route" in rules
    # a refusal is a route tried: it does not end the ladder, and it is not "untried"
    assert cme.checked_counts(
        with_tried(evidence(claims=3, not_verified=1), "**Tried:** refused: repo.example.net")
    ) == {"claims": 3, "not_verified": 1, "untried": 0}


def test_the_routes_the_briefs_name_are_on_the_gates_list():
    """A brief must not send a helper to a host the gate refuses: every host name written in the
    route rules is allowed. (A university repository, route 3 for a paper, names no host: there
    the gate refuses, which the rule above turns into "take the next route".)"""
    hosts = shipped_hosts()
    named = set()
    for name in ("checker_rules.md", "claims_check.md"):
        named.update(re.findall(r"`((?:[a-z0-9-]+\.)+[a-z]{2,})(?:/[^`]*)?`", ref(name)))
    named = {n for n in named if not n.endswith(".md")}
    assert {"pubmed.ncbi.nlm.nih.gov", "www.ebi.ac.uk", "medicines.org.uk", "doi.org"} <= named
    for host in sorted(named):
        assert gate.judge("https://%s/x" % host, hosts)[0], host


# Europe PMC's search, as a route writes it: the address up to the query, the query's
# placeholder, the rest of the address, and what follows up to the next route.
EUROPE_PMC = re.compile(
    r"(www\.ebi\.ac\.uk/europepmc/webservices/rest/search\?query=)<([^>]*)>([^`)\s,]*)([^·;]*)"
)


def test_a_title_search_is_written_as_the_gate_reads_it():
    """#607: the gate reads no space, so a search by title written with its spaces is refused,
    and a refusal ends the route. Both places that give the route (checker_rules.md §2 and the
    tag lists' blocked routes) say how a space is written, and the route's own address, with a
    made-up title of several words written so, is allowed."""
    hosts = shipped_hosts()
    title = "a made up title of several words"
    for name, text in (
        ("checker_rules.md", " ".join(ref("checker_rules.md").split())),
        ("BLOCKED_ROUTES", " ".join(maintain.BLOCKED_ROUTES)),
    ):
        found = EUROPE_PMC.findall(text)
        assert len(found) == 1, name
        start, placeholder, rest, after = found[0]
        assert "title" in placeholder, name
        assert "spaces as %20" in after.replace("`", ""), name
        url = "https://" + start + "%s" + rest
        assert gate.judge(url % title.replace(" ", "%20"), hosts)[:2] == (True, "listed"), name
        assert gate.judge(url % ('DOI:"10.1234/made.up"'), hosts)[:2] == (True, "listed"), name
        # as written before #607: the gate refuses it, for its spaces
        assert gate.judge(url % title, hosts)[:2] == (False, "characters"), name


# ---- preparation off the chat


def test_the_overnight_task_is_set_up_to_approve_on_its_own():
    """A scheduled run has nobody to answer a permission request (the scheduling tool's own
    description): setting the task up says which approval setting it got and what to turn on."""
    text = " ".join(ref("prepare_only.md").split())
    section = text[text.index("## 2. Always-ready rounds") :]
    assert "which approval setting the task got" in section
    assert '"Automatically approve"' in section and "nobody there" in section


def test_the_fetching_helpers_are_told_never_to_write_the_plugins_own_files():
    """The gate refuses such a write (test_fetch_gate.py); the helper's own instructions say it
    first, in the agent files, which no reading-load row counts."""
    agents = os.path.join(REFS, "..", "..", "..", "agents")
    for name in ("cme-checker.md", "cme-author-claims.md"):
        with open(os.path.join(agents, name), encoding="utf-8") as fh:
            text = " ".join(fh.read().split())
        assert "Never write or change a file in the plugin's own folders" in text, name
        assert "`~/.claude/plugins/`" in text and "list of hosts" in text, name
