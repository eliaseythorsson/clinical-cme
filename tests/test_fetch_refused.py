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
        for word in ("mirror", "cached copy", "other shell command"):
            assert word in text, (name, word)
        # #601: a fetch is the reader the brief names (turn.py's network_log), and nothing else
        assert "the reader your brief names" in text, name
    for name in ("checker_rules.md", "author_claims.md"):
        text = " ".join(ref(name).split())
        assert "**Fetch** means the reader your brief names" in text, name
        assert "other command that reaches the network" in text, name
    rules = " ".join(ref("checker_rules.md").split())
    assert "`refused: <host>` and `not allowed: <host>` are routes tried" in rules
    assert "written in **Tried** as they are" in rules and "take the next route" in rules
    # a refusal is a route tried: it does not end the ladder, and it is not "untried"
    assert cme.checked_counts(
        with_tried(evidence(claims=3, not_verified=1), "**Tried:** refused: repo.example.net")
    ) == {"claims": 3, "not_verified": 1, "untried": 0}


def test_every_fetching_brief_reads_by_section_and_reads_on():
    """#927: what a helper must not do is take a figure without the limit or the condition that
    stands elsewhere on the page, nor a missed search for a missing fact."""
    for name in ("checker_rules.md", "claims_check.md", "author_claims.md"):
        text = " ".join(ref(name).split())
        assert "`--find`" in text, name
        assert "limits or conditions" in text and "not printed" in text, name
        assert "other words" in text and "the whole page" in text, name
    claims = " ".join(ref("claims_check.md").split())
    assert "**Choose the words yourself**" in claims and "never the statement's figure" in claims
    assert "not only the `locator`'s or the `anchor`'s words" in claims
    line = claims[claims.index("- `unreachable`:") : claims.index("Before writing this")]
    assert "could not be found: only after a search with other words, or the whole page" in line
    assert "words of your own" in " ".join(ref("checker_rules.md").split())


def test_no_checker_takes_a_preprint_as_evidence_or_is_sent_to_a_repository():
    """#573, points 5 and 7: PubMed and PubMed Central, both on the list, also index preprints;
    the claims checker does not read checker_rules.md, so each brief says it. A university
    repository or HAL is never on the list, so no route names one (dropped in #736)."""
    rules = " ".join(ref("checker_rules.md").split())
    assert "A preprint's record, on PubMed too, is never evidence." in rules
    claims = " ".join(ref("claims_check.md").split())
    line = claims[claims.index("- `unreachable`:") : claims.index("Before writing this")]
    assert "a preprint" in line
    for text in (rules, claims):
        assert "repository" not in text and "HAL" not in text


def test_the_routes_the_briefs_name_are_on_the_gates_list():
    """A brief must not send a helper to a host the gate refuses: every host name written in the
    route rules is allowed. Since #601 a paper is named by the reader's short forms, and no route
    names a page that did not read from the shell (#591's table): no PubMed or PubMed Central
    page, no `?term=`, no publisher's address, no `doi.org` of its own."""
    hosts = shipped_hosts()
    named = set()
    for name in ("checker_rules.md", "claims_check.md"):
        named.update(re.findall(r"`((?:[a-z0-9-]+\.)+[a-z]{2,})(?:/[^`]*)?`", ref(name)))
    named = {n for n in named if not n.endswith(".md")}
    assert "medicines.org.uk" in named
    for host in sorted(named):
        assert gate.judge("https://%s/x" % host, hosts)[0], host
    rules = ref("checker_rules.md") + ref("claims_check.md") + " ".join(maintain.BLOCKED_ROUTES)
    for gone in ("pubmed.ncbi", "pmc.ncbi", "?term=", "sciencedirect", "doi.org", "europepmc"):
        assert gone not in rules, gone
    for form in ("`pmid:<PMID>`", "`doi:<DOI>`", "`pmc:<PMCID>`", "`title:<words>`"):
        assert form in ref("checker_rules.md"), form


def test_a_title_search_is_the_readers_form():
    """#607 wrote Europe PMC's title search with its spaces as %20, for the gate reads no space.
    Since #601 both places that give the route (checker_rules.md §2 and the tag lists' blocked
    routes) name it by the reader's `title:` form, which sends only letters, digits and dashes
    (test_fetch_papers.py), so no helper writes that address by hand."""
    for name, text in (
        ("checker_rules.md", " ".join(ref("checker_rules.md").split())),
        ("BLOCKED_ROUTES", " ".join(maintain.BLOCKED_ROUTES)),
    ):
        assert "title:<words>" in text, name
        assert "%20" not in text and "query=" not in text, name


def test_the_main_chat_reads_sources_with_the_reader():
    """#603: where the examiner checks a source itself (a part without an evidence file, a
    requested card, a dispute, the review's guideline check), it reads the page with the shell
    reader by checker_rules.md §2's routes, as the helpers do (#601). Its tool cannot be taken
    away, so SKILL.md's tools table, loaded in every round, says it once with the reason, and
    `WebFetch` is named only to rule it out for a source."""
    with open(os.path.join(REFS, "..", "SKILL.md"), encoding="utf-8") as fh:
        skill = fh.read()
    row = next(line for line in skill.splitlines() if "scripts/fetch_source.py" in line)
    assert row.startswith(
        "| Web search, and pages read with `python3 <skill>/scripts/fetch_source.py '<address>'`"
        " (the address in single quotes;"
    )
    for form in ("`pmid:`", "`doi:`", "`pmc:`", "`title:`", "`--out`"):
        assert form in row, form
    assert "by the routes of `checker_rules.md` §2" in row
    assert "Never `WebFetch` for a source, since a website prompt would stop the round" in row
    assert "only for a link the learner gives" in row
    # without the setup the round goes on, and the setup is offered after it, never during
    assert "`not allowed:` leaves the claim not verified and the round goes on" in row
    assert "some sources could not be checked" in row  # true with the setup done too
    assert "offer the websites setup after the round, never during" in row
    # WebFetch: ruled out for a source, and the one way back outside the plugin (`no gate:`)
    assert skill.count("WebFetch") == 2 and skill.count("fetch_source.py") == 2
    assert row.count("WebFetch") == 2 and "means the skill runs outside its plugin" in row
    for name, pointer in (
        ("grading_verify.md", "SKILL.md's tools table"),
        ("evidence_self_check.md", "SKILL.md's tools table"),
        ("review_guideline_check.md", "SKILL.md's tools row"),
        ("disputes.md", "SKILL.md's tools row"),
    ):
        text = " ".join(ref(name).split())
        assert pointer in text, name
        # `WebFetch` appears only in "never `WebFetch`", never as a route
        assert text.count("WebFetch") == text.count("never `WebFetch`"), name
        if name.startswith(("grading", "evidence")):  # the others: the pointer alone
            assert "never `WebFetch`" in text, name
    assert "with the reader by the routes of `checker_rules.md` §2" in " ".join(
        ref("grading_verify.md").split()
    )


AGENTS = os.path.join(REFS, "..", "..", "..", "agents")
AGENT_RULE = (
    "A web page is read only with the skill's `fetch_source.py`, as your brief names it; never "
    "with another command that reaches the network."
)


def test_the_fetching_agents_read_only_with_the_reader():
    """#601: the two agents that read sources carry the rule in their own text, beside a tools
    line without WebFetch; the default author reads no page at all."""
    for name in ("cme-checker", "cme-author-claims"):
        with open(os.path.join(AGENTS, name + ".md"), encoding="utf-8") as fh:
            text = fh.read()
        front, body = text.split("---")[1], " ".join(text.split("---", 2)[2].split())
        assert AGENT_RULE in body, name
        tools = re.search(r"^tools:(.*)$", front, re.M).group(1)
        assert "WebFetch" not in tools and "WebSearch" in tools, name


# The one place `WebFetch` may be named in a reference: ruled out ("never `WebFetch`").
WEBFETCH_ALLOWED = re.compile(r"never\s+`WebFetch`")


def test_no_reference_names_webfetch_as_a_route():
    """#601, #603: no file under references/ (the generated command files included) names
    `WebFetch` but to rule it out, so it cannot creep back as a route; the one way back, a skill
    folder outside its plugin (`no gate:`), is SKILL.md's and the brief's alone."""
    found = []
    for folder, _, files in os.walk(REFS):
        for name in sorted(files):
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                text = " ".join(fh.read().split())
            if text.count("WebFetch") != len(WEBFETCH_ALLOWED.findall(text)):
                found.append(name)
    assert found == []


def test_skill_md_reads_with_webfetch_only_outside_the_plugin():
    """A skill folder copied without its plugin has no gate: the reader prints `no gate:` and
    reads nothing, so SKILL.md's tools row says that then, and only then, WebFetch reads."""
    with open(os.path.join(REFS, "..", "SKILL.md"), encoding="utf-8") as fh:
        skill = fh.read()
    clause = (
        "`fetch_source.py`'s `no gate:` means the skill runs outside its plugin: read with "
        "`WebFetch` as before"
    )
    rows = [line for line in skill.splitlines() if clause in line]
    assert len(rows) == 1 and rows[0].startswith("| Web search")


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
