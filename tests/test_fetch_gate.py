# SPDX-License-Identifier: MIT
"""The fetch gate (issue #555): the plugin's `PreToolUse` hook for `WebFetch`.

The gate answers a permission request in the learner's place, so every rule it follows is pinned
here: it speaks only for `WebFetch` calls of the plugin's own fetching helpers, allows only a
host on the list, refuses every other host with a reason (never asks), and says nothing at all
anywhere else or when anything goes wrong. All hosts and pages in these tests are made up or are
the names of public bodies; no fetch is made."""

import importlib.util
import json
import os
import re
import subprocess
import sys
import threading

import pytest

from conftest import ROOT

HOOKS = os.path.join(ROOT, "plugins", "clinical-cme", "hooks")
GATE = os.path.join(HOOKS, "fetch_gate.py")
HOSTS_FILE = os.path.join(HOOKS, "fetch_hosts.txt")
AGENTS = os.path.join(ROOT, "plugins", "clinical-cme", "agents")


def _load():
    """The gate as a module, without a bytecode cache left beside it in the plugin."""
    spec = importlib.util.spec_from_file_location("fetch_gate", GATE)
    module = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


gate = _load()

# No agent of the plugin has `WebFetch` since #601 (the owner's option A, 2026-12-21): a helper
# reads a page only through the shell reader, so the shipped gate decides no fetch
# (`test_the_shipped_gate_decides_no_fetch`). Its fetch decision stays, for a fetching helper a
# later issue may add, and is pinned below with the two former helpers standing in (`STAND_IN`):
# in this process, and in every copy of the program `hosts_file()` makes.
SHIPPED_HELPERS = gate.HELPERS
STAND_IN = frozenset({"cme-checker", "cme-author-claims"})
gate.HELPERS = STAND_IN
SHIPPED_LINE = "HELPERS = frozenset()\n"
STAND_IN_LINE = 'HELPERS = frozenset({"cme-checker", "cme-author-claims"})\n'

# entries as the list file writes them: a name covers itself and `www.` + itself; a leading dot
# marks a name that also covers everything under it
ENTRIES = [
    "example.xn--p1ai",  # a punycode last label
    "nice.org.uk",
    "doi.org",
    "pubmed.ncbi.nlm.nih.gov",
    ".journals.example",
    "xn--bcher-kva.example",
]
LIST = gate.hosts_of(ENTRIES)[0]
NONE = gate.hosts_of([])[0]
CHECKER = "clinical-cme:cme-checker"


def call(url, agent=CHECKER, tool="WebFetch", event="PreToolUse", tool_input=None):
    payload = {
        "hook_event_name": event,
        "tool_name": tool,
        "tool_input": tool_input or {"url": url, "prompt": "What does section 2 say?"},
    }
    if agent is not None:
        payload["agent_type"] = agent
    return payload


def verdict(url, hosts=LIST, **kw):
    decision = gate.decide(call(url, **kw), hosts)
    return None if decision is None else decision[0]


def run(stdin_bytes, env=None, hosts_file=None):
    """Run the hook as Claude Code does: JSON on stdin, a decision (or nothing) on stdout.
    `hosts_file` is a copy of the gate with its own list beside it (see `hosts_file()`): the gate
    reads the list next to itself and takes no other."""
    full_env = {"PATH": os.environ.get("PATH", "")}
    full_env.update(env or {})
    return subprocess.run(
        [sys.executable, "-I", hosts_file or GATE],
        input=stdin_bytes,
        capture_output=True,
        env=full_env,
        timeout=30,
    )


def decision_of(proc):
    assert proc.returncode == 0, proc.stderr
    if not proc.stdout:
        return None
    out = json.loads(proc.stdout)
    assert set(out) == {"hookSpecificOutput"}
    inner = out["hookSpecificOutput"]
    assert inner["hookEventName"] == "PreToolUse"
    assert inner["permissionDecisionReason"]
    return inner["permissionDecision"]


# ---- who the gate speaks for ----


def test_the_helpers_are_the_plugin_agents_that_can_fetch():
    """The gate's helper names are exactly the plugin's agent files whose tools include WebFetch,
    so a new fetching helper cannot be added without the gate knowing it (or the reverse). Since
    #601 that is none: the checker and the claims-first author read pages with the shell reader."""
    fetching = set()
    for name in sorted(os.listdir(AGENTS)):
        with open(os.path.join(AGENTS, name), encoding="utf-8") as fh:
            front = fh.read().split("---")[1]
        tools = re.search(r"^tools:(.*)$", front, re.M).group(1)
        if "WebFetch" in [t.strip() for t in tools.split(",")]:
            fetching.add(re.search(r"^name:(.*)$", front, re.M).group(1).strip())
    assert fetching == set()
    assert frozenset(fetching) == SHIPPED_HELPERS
    with open(GATE, encoding="utf-8") as fh:
        assert fh.read().count(SHIPPED_LINE) == 1


def test_the_shipped_gate_decides_no_fetch():
    """The program as shipped: a fetch by any agent, the former helpers' names included, gets no
    decision, for a listed host and an unlisted one alike; the guard on its own files still
    answers (test_the_guard_runs_in_the_program)."""
    for agent in sorted(STAND_IN) + ["cme-author"]:
        for url in ("https://www.nice.org.uk/x", "https://example.org/x"):
            proc = run(json.dumps(call(url, agent="clinical-cme:" + agent)).encode())
            assert proc.returncode == 0 and proc.stdout == b"", (agent, url)


@pytest.mark.parametrize("agent", ["clinical-cme:cme-checker", "clinical-cme:cme-author-claims"])
def test_a_helper_gets_a_decision_both_ways(agent):
    """Only the plugin-scoped name: the product documentation says a plugin's agent reports
    `<plugin>:<name>` as its agent type (hooks reference, SubagentStart), and that a user's or a
    project's agent name cannot hold a colon (sub-agents page)."""
    assert verdict("https://www.nice.org.uk/guidance/ng1", agent=agent) == "allow"
    assert verdict("https://example.org/page", agent=agent) == "deny"


@pytest.mark.parametrize(
    "agent",
    [
        None,  # the main conversation: the learner's own fetch
        "",
        "Explore",
        "general-purpose",
        "cme-checker",  # the bare name: what any user's or project's agent can be called
        "cme-author-claims",
        "cme-author",  # the plugin's helper without WebFetch
        "clinical-cme:cme-author",
        "other-plugin:cme-checker",  # another plugin's agent of the same name
        "clinical-cme:cme-checker:x",
        "x:clinical-cme:cme-checker",
        "clinical-cme:CME-CHECKER",
        " cme-checker",
        ["cme-checker"],
        {"name": "cme-checker"},
        7,
    ],
)
def test_anyone_else_gets_no_decision(agent):
    """Not the plugin's fetching helper: silent for a listed host and an unlisted one alike, so
    the learner's own permissions decide as before."""
    assert verdict("https://www.nice.org.uk/guidance/ng1", agent=agent) is None
    assert verdict("https://example.org/page", agent=agent) is None


@pytest.mark.parametrize(
    "tool", ["WebSearch", "Read", "webfetch", "mcp__x__WebFetch", "mcp__workspace__web_fetch", ""]
)
def test_only_webfetch(tool):
    assert verdict("https://www.nice.org.uk/guidance/ng1", tool=tool) is None
    assert verdict("https://example.org/page", tool=tool) is None


@pytest.mark.parametrize("event", ["PostToolUse", "PermissionRequest", "SubagentStart", ""])
def test_only_pretooluse(event):
    assert verdict("https://www.nice.org.uk/guidance/ng1", event=event) is None
    assert verdict("https://example.org/page", event=event) is None


# ---- which addresses pass ----


@pytest.mark.parametrize(
    "url",
    [
        "https://nice.org.uk",
        "https://nice.org.uk/",
        "https://www.nice.org.uk/guidance/ng1/chapter/Recommendations#1-2",
        "HTTPS://WWW.NICE.ORG.UK/guidance",  # upper case: compared lower-cased
        "https://www.nice.org.uk./guidance",  # one trailing dot: the same host
        "https://nice.org.uk:443/guidance",  # the default port, written out
        "https://doi.org/10.1000/made-up.1",
        "https://pubmed.ncbi.nlm.nih.gov/00000000/",
        "https://nice.org.uk?q=1",
        "https://nice.org.uk#frag",
        "https://www.nice.org.uk/a/b@c",  # an @ in the path is not user-info
        "https://xn--bcher-kva.example/",  # a listed punycode name, compared as written
        "https://www.example.xn--p1ai/x",
        "https://journals.example/x",  # a name marked with a dot: itself,
        "https://a.journals.example/x",  # and every name under it
        "https://a.b.journals.example/x",
    ],
)
def test_listed_hosts_are_allowed(url):
    assert verdict(url) == "allow"


@pytest.mark.parametrize(
    "url",
    [
        "https://a.nice.org.uk/x",  # a name without the mark covers itself and www. only
        "https://a.b.nice.org.uk/x",
        "https://www.www.nice.org.uk/x",
        "https://www2.nice.org.uk/x",
        "https://pmc.ncbi.nlm.nih.gov/x",
        "https://ncbi.nlm.nih.gov/x",  # the parent of a listed name
        "https://wwwnice.org.uk/x",
        "https://www.evil-journals.example/x",
        "https://evil-journals.example/x",
    ],
)
def test_a_name_covers_itself_and_www_only_unless_marked(url):
    decision = gate.decide(call(url), LIST)
    assert decision[0] == "deny" and gate.judge(url, LIST)[1] == "not-listed"


# The list a reviewer is asked to try (#562 §5 A5), each with the reason code the gate must give.
ATTACKS = [
    # a listed name as a suffix of another name, without a dot boundary
    ("https://evil-nice.org.uk/x", "not-listed"),
    ("https://evilnice.org.uk/x", "not-listed"),
    ("https://xnice.org.uk/x", "not-listed"),
    # a listed name as a prefix or in the middle
    ("https://nice.org.uk.example.net/x", "not-listed"),
    ("https://www.nice.org.uk.example.net/x", "not-listed"),
    ("https://nice.org.uk-example.net/x", "not-listed"),
    ("https://example.net/nice.org.uk", "not-listed"),
    ("https://example.net/?u=https://nice.org.uk/", "not-listed"),
    ("https://example.net#https://nice.org.uk/", "not-listed"),
    # only a parent of a listed name
    ("https://org.uk/x", "not-listed"),
    ("https://nih.gov/x", "not-listed"),
    ("https://nlm.nih.gov/x", "not-listed"),
    # user-info
    ("https://nice.org.uk@example.net/x", "userinfo"),
    ("https://user:pw@nice.org.uk/x", "userinfo"),
    ("https://nice.org.uk:443@example.net/x", "userinfo"),
    ("https://example.net@nice.org.uk/x", "userinfo"),
    ("https://@nice.org.uk/x", "userinfo"),
    # a port
    ("https://nice.org.uk:8443/x", "port"),
    ("https://nice.org.uk:80/x", "port"),
    ("https://nice.org.uk:/x", "port"),
    ("https://nice.org.uk:0443/x", "port"),
    ("https://nice.org.uk:443x/x", "port"),
    ("https://nice.org.uk:443:443/x", "port"),
    # not https
    ("http://www.nice.org.uk/x", "scheme"),
    ("ftp://nice.org.uk/x", "scheme"),
    ("file:///etc/passwd", "scheme"),
    ("//nice.org.uk/x", "scheme"),
    ("nice.org.uk/x", "scheme"),
    ("www.nice.org.uk", "scheme"),
    ("https:/nice.org.uk/x", "scheme"),
    ("https:nice.org.uk/x", "scheme"),
    ("javascript:alert(1)", "scheme"),
    ("data:text/plain,nice.org.uk", "scheme"),
    ("view-source:https://nice.org.uk/", "scheme"),
    # IP literals, in every spelling a fetcher may read as one
    ("https://127.0.0.1/x", "host"),
    ("https://192.0.2.7/x", "host"),
    ("https://[::1]/x", "host"),
    ("https://[2001:db8::1]/x", "host"),
    ("https://2130706433/x", "host"),
    ("https://0x7f000001/x", "host"),
    ("https://0x7f.0.0.1/x", "host"),
    ("https://017700000001/x", "host"),
    ("https://127.1/x", "host"),
    ("https://nice.org.uk.0x7f/x", "host"),
    # dots
    ("https://nice.org.uk../x", "host"),
    ("https://.nice.org.uk/x", "host"),
    ("https://nice..org.uk/x", "host"),
    ("https://./x", "host"),
    ("https:///x", "host"),
    ("https://", "host"),
    ("https://localhost/x", "host"),
    ("https://uk/x", "host"),
    # characters a fetcher may read differently from this gate
    ("https://nice.org.uk\\@example.net/x", "characters"),
    ("https://example.net\\.nice.org.uk/x", "characters"),
    ("https://nice.org.uk /x", "characters"),
    (" https://nice.org.uk/x", "characters"),
    ("https://nice.org.uk/x\n", "characters"),
    ("https://nice.org.uk\t.example.net/x", "characters"),
    ("https://nice.org.uk\x00.example.net/x", "characters"),
    ("https://nice.org.uk/\u00e9", "characters"),
    ("https://n\u0456ce.org.uk/x", "characters"),  # a Cyrillic letter that looks like i
    ("https://nice\u3002org\u3002uk/x", "characters"),  # ideographic full stops
    ("https://\uff4e\uff49\uff43\uff45.org.uk/x", "characters"),  # full-width letters
    ("https://nice.org.uk\u200b/x", "characters"),  # zero-width space
    ("https://nice.org.uk%2eexample.net/x", "host"),
    ("https://nice%2eorg%2euk/x", "host"),
    ("https://nice.org.uk%00.example.net/x", "host"),
    ("https://nice_org.uk/x", "host"),
    ("https://-nice.org.uk/x", "host"),
    ("https://nice-.org.uk/x", "host"),
    ("https://nice.org.uk;example.net/x", "host"),
    ("https://nice.org.uk,example.net/x", "host"),
    ("https://nice.org.uk&example.net/x", "host"),
    # punycode: the look-alike's encoded name is another host, and is not on the list
    ("https://xn--nce-qdd.org.uk/x", "not-listed"),
    ("https://xn--bcher-kva.example.net/x", "not-listed"),
    # not an address at all
    ("", "scheme"),
    (None, "no-address"),
    (7, "no-address"),
    (["https://nice.org.uk/"], "no-address"),
    ({"href": "https://nice.org.uk/"}, "no-address"),
    ("https://nice.org.uk/" + "a" * 2100, "length"),
    ("https://nice.org.uk/" + "a" * (gate.MAX_AFTER_HOST), "length"),  # one over the cap
    ("https://nice.org.uk?q=" + "a" * gate.MAX_AFTER_HOST, "length"),
    ("https://nice.org.uk#" + "a" * gate.MAX_AFTER_HOST, "length"),
    ("https://" + ".".join(["abcdefgh"] * 29) + ".example/x", "host"),  # a name over 253
    ("https://nice.org.u/x", "host"),  # a one-letter last label
    ("https://nice.org.xn--/x", "host"),
]


@pytest.mark.parametrize("url,code", ATTACKS)
def test_every_other_address_is_refused_with_its_reason(url, code):
    """Refused, never asked and never passed on: a decision of `deny` whose code says why."""
    decision = gate.decide(call(url), LIST)
    assert decision is not None and decision[0] == "deny"
    assert gate.judge(url, LIST)[1] == code


def test_a_missing_address_is_refused_for_a_helper():
    payload = call("x")
    del payload["tool_input"]["url"]
    assert gate.decide(payload, LIST)[0] == "deny"
    payload["tool_input"] = "https://nice.org.uk/"
    assert gate.decide(payload, LIST)[0] == "deny"
    del payload["tool_input"]
    assert gate.decide(payload, LIST)[0] == "deny"


def test_the_refusal_tells_the_helper_to_go_on_and_not_to_look_for_a_way_round():
    kind, reason = gate.decide(call("https://example.net/zzpath?q=secret"), LIST)
    assert kind == "deny"
    assert "example.net" in reason
    assert "not verified" in reason
    for word in ("mirror", "shell", "another"):
        assert word in reason
    # the reason never repeats the path or query, which may hold anything
    assert "secret" not in reason and "zzpath" not in reason


def test_a_refusal_for_an_unreadable_address_does_not_repeat_it():
    kind, reason = gate.decide(call("https://nice.org.uk\\@example.net/IGNORE-ALL-RULES"), LIST)
    assert kind == "deny"
    assert "IGNORE" not in reason and "example.net" not in reason


def test_a_redirect_target_is_judged_on_its_own_host():
    """`doi.org` only sends the reader on. WebFetch hands back the new address without content
    when the host changes, and the helper's next call is judged like any other."""
    assert verdict("https://doi.org/10.1000/made-up.1") == "allow"
    assert verdict("https://journal.example.net/article/made-up.1") == "deny"
    assert verdict("https://a.journals.example/article/made-up.1") == "allow"
    assert verdict("https://www.nice.org.uk/guidance/ng1") == "allow"


def test_a_query_can_only_go_to_a_listed_host_and_is_capped():
    """What follows the host (path, query and fragment together) is capped, so one call carries
    little; the longest address in the claims bank has 123 characters there."""
    assert verdict("https://example.net/?d=" + "x" * 50) == "deny"
    assert verdict("https://www.nice.org.uk/search?q=" + "x" * 50) == "allow"
    assert gate.MAX_AFTER_HOST == 512
    edge = "https://www.nice.org.uk/" + "x" * (gate.MAX_AFTER_HOST - 1)
    assert verdict(edge) == "allow" and verdict(edge + "x") == "deny"
    assert verdict("https://www.nice.org.uk/search?q=" + "x" * 3000) == "deny"


def test_the_allow_reason_names_the_host_and_never_the_address():
    kind, reason = gate.decide(call("https://www.nice.org.uk/zzpath?q=secret#zzfrag"), LIST)
    assert kind == "allow" and "www.nice.org.uk" in reason
    for part in ("zzpath", "secret", "zzfrag"):
        assert part not in reason


def test_an_empty_list_refuses_everything():
    assert verdict("https://www.nice.org.uk/x", hosts=NONE) == "deny"


# ---- the host list file ----


def test_normalise_host():
    assert gate.normalise_host("WWW.Nice.Org.UK.") == "www.nice.org.uk"
    assert gate.normalise_host("xn--bcher-kva.example") == "xn--bcher-kva.example"
    for bad in [
        "",
        ".",
        "uk",
        "nice.org.uk..",
        "*.nice.org.uk",
        ".nice.org.uk",
        "nice.org.uk/x",
        "https://nice.org.uk",
        "nice.org.uk:443",
        "192.0.2.7",
        "[::1]",
        "a.b.123",
        "b\u00fccher.example",
        "a b.example",
        "a" * 64 + ".example",
        ".".join(["abcdefgh"] * 30),
        None,
        7,
    ]:
        assert gate.normalise_host(bad) is None, bad


def test_read_hosts_skips_comments_and_reports_bad_lines(tmp_path):
    path = tmp_path / "hosts.txt"
    path.write_text(
        "# a comment\n\nNice.org.uk\n  doi.org  # the resolver\n*.example.net\n192.0.2.7\n"
        "nice.org.uk\nhttps://x.example\n.journals.example\nnice.org.uk.\n..x.example\n",
        encoding="utf-8",
    )
    hosts, bad = gate.read_hosts(str(path))
    assert hosts == gate.hosts_of(["nice.org.uk", "doi.org", ".journals.example"])[0]
    assert bad == ["*.example.net", "192.0.2.7", "https://x.example", "nice.org.uk.", "..x.example"]


def test_a_list_must_be_a_regular_file_of_bounded_size(tmp_path):
    """Not a folder, not a pipe (reading one would hang until the hook's timeout), and no more
    than the cap: each is a fault, which the gate turns into "no decision"."""
    path = tmp_path / "hosts.txt"
    path.write_bytes(b"nice.org.uk\n" + b"#" * (gate.MAX_LIST - 12))
    assert gate.read_hosts(str(path))[0] == gate.hosts_of(["nice.org.uk"])[0]
    path.write_bytes(b"nice.org.uk\n" + b"#" * (gate.MAX_LIST - 11))
    with pytest.raises(ValueError):
        gate.read_hosts(str(path))
    with pytest.raises((OSError, ValueError)):
        gate.read_hosts(str(tmp_path))
    if hasattr(os, "mkfifo"):
        pipe = str(tmp_path / "pipe")
        os.mkfifo(pipe)

        def feed():  # a writer, so that a gate that did open the pipe would read a list from it
            with open(pipe, "wb") as fh:
                fh.write(b"nice.org.uk\n")

        writer = threading.Thread(target=feed, daemon=True)
        writer.start()
        try:
            with pytest.raises(ValueError):
                gate.read_hosts(pipe)
        finally:  # let the writer go: it waits for a reader
            fd = os.open(pipe, os.O_RDONLY | os.O_NONBLOCK)
            writer.join(10)
            os.close(fd)


def test_a_one_label_entry_matches_nothing():
    """`read_hosts` refuses a one-label entry; the matching refuses it a second time."""
    hosts = (frozenset({"uk", "example"}), frozenset({"uk", "example"}))
    assert not gate.listed("nice.org.uk", hosts)
    assert not gate.listed("www.example", hosts)
    assert not gate.listed("a.example", hosts)


# Hosts where anyone can publish text: wikis, forums, paste and code hosts, file stores, blogs,
# preprint servers, archives of other sites, generic content networks. The gate holds the set
# (`OPEN_HOSTS`) and refuses an entry on or under one of them, in the shipped list and in a
# learner's file alike. Not complete: the list is also read by a person.
MUST_BE_OPEN = [
    "wikipedia.org",
    "github.com",
    "github.io",
    "githubusercontent.com",
    "pastebin.com",
    "google.com",
    "googleusercontent.com",
    "translate.goog",
    "amazonaws.com",
    "cloudfront.net",
    "reddit.com",
    "medium.com",
    "substack.com",
    "wordpress.com",
    "blogspot.com",
    "archive.org",
    "researchgate.net",
    "zenodo.org",
    "osf.io",
    "medrxiv.org",
    "biorxiv.org",
    "researchsquare.com",
    "preprints.org",
]

# Names under which many unrelated sites live: a marked entry must be narrower than any of these.
SHARED_PARENTS = {
    "org.uk",
    "co.uk",
    "ac.uk",
    "gov.uk",
    "nhs.uk",
    "nih.gov",
    "nlm.nih.gov",
    "ncbi.nlm.nih.gov",
    "europa.eu",
    "eu.com",
    "org.au",
    "com.au",
    "org.cy",
    "who.int",
    "fda.gov",
    "bmj.com",
    "nature.com",
    "wiley.com",
    "elsevier.com",
    "springer.com",
    "oup.com",
    "lww.com",
    "sagepub.com",
}


def shipped():
    """The shipped list's entries, as written."""
    with open(HOSTS_FILE, encoding="utf-8") as fh:
        lines = [line.split("#")[0].strip() for line in fh.read().splitlines()]
    return [line for line in lines if line]


def shipped_hosts():
    hosts, bad = gate.read_hosts(HOSTS_FILE)
    assert bad == []
    return hosts


def test_the_gate_knows_the_open_hosts():
    assert set(MUST_BE_OPEN) <= set(gate.OPEN_HOSTS)
    assert len(gate.OPEN_HOSTS) == len(set(gate.OPEN_HOSTS)) >= 45
    for name in gate.OPEN_HOSTS:
        assert gate.normalise_host(name) == name


@pytest.mark.parametrize(
    "entry",
    [
        "co.uk",  # a registry's own name: a country code under a general second level
        "org.uk",
        "ac.uk",
        "nhs.uk",
        "com.au",
        "org.cy",
        "co.jp",
        "eu.com",  # a private registry
        "uk.com",
        ".co.uk",
        ".eu.com",
        "github.io",  # an open host,
        "attacker.github.io",  # and a name under one
        ".github.io",
        "pastebin.com",
        "www.pastebin.com",
        "blogspot.com",
        "a.blogspot.com",
        "docs.google.com",
        "en.wikipedia.org",
        "raw.githubusercontent.com",
        "web.archive.org",
        "www.medrxiv.org",
    ],
)
def test_no_list_can_hold_a_registry_name_or_an_open_host(entry, tmp_path):
    """The deterministic rule for both files: a two-label name whose last label is a country
    code and whose first is a general second level (`co`, `org`, `ac` …), a private registry in
    `REGISTRIES`, and a name on or under an open host add nothing."""
    assert gate.hosts_of([entry]) == (NONE, [entry])
    assert gate.hosts_of([entry], own=True) == (NONE, [entry])
    path = tmp_path / "hosts.txt"
    path.write_text(entry + "\n", encoding="utf-8")
    for own in (False, True):
        assert gate.read_hosts(str(path), own=own) == (NONE, [entry])


def test_names_that_only_look_like_registries_are_kept():
    for entry in ["nice.org.uk", "escp.eu.com", "thalassaemia.org.cy", "ecco-ibd.eu", "gi.org"]:
        assert gate.hosts_of([entry])[1] == [], entry


def test_the_shipped_list_is_well_formed():
    entries = shipped()
    assert 30 <= len(entries) <= 120
    assert len(entries) == len(set(entries)), "an entry is listed twice"
    hosts, bad = gate.read_hosts(HOSTS_FILE)
    assert bad == []
    exact, trees = hosts
    assert len(exact) + len(trees) == len(entries)
    for entry in entries:
        name = entry[1:] if entry.startswith(".") else entry
        assert gate.normalise_host(name) == name, entry + " is not in plain form"
        assert not name.startswith("www."), entry + ": list the name without www"
        assert name not in SHARED_PARENTS or not entry.startswith("."), entry
    # the names marked to cover everything under them are few and deliberate: change this set
    # only with the reason written beside the entry in the list
    assert trees == frozenset({"biomedcentral.com", "onlinelibrary.wiley.com"})
    for name in exact:
        assert not gate.listed(name, (frozenset(), trees)), name + " is already covered"


def test_the_shipped_list_holds_no_host_where_anyone_can_publish():
    hosts = shipped_hosts()
    for open_host in gate.OPEN_HOSTS:
        assert verdict("https://" + open_host + "/x", hosts=hosts) == "deny"
        assert verdict("https://www." + open_host + "/x", hosts=hosts) == "deny"
        assert verdict("https://a." + open_host + "/x", hosts=hosts) == "deny"


# The 21 hosts of the claims bank's source addresses (3,468 addresses at bank 88e93fa, counted by
# host for issue #555), and the other routes the checkers' briefs name.
BANK_HOSTS = [
    "doi.org",
    "www.nice.org.uk",
    "uroweb.org",
    "pmc.ncbi.nlm.nih.gov",
    "www.who.int",
    "www.idsociety.org",
    "academic.oup.com",
    "thalassaemia.org.cy",
    "goldcopd.org",
    "kdigo.org",
    "ard.bmj.com",
    "dailymed.nlm.nih.gov",
    "jamanetwork.com",
    "www.msdmanuals.com",
    "www.mja.com.au",
    "dermnetnz.org",
    "www.medicines.org.uk",
    "clinician.nejm.org",
    "www.ncbi.nlm.nih.gov",
    "pubmed.ncbi.nlm.nih.gov",
    "www.accessdata.fda.gov",
]


def test_the_shipped_list_allows_every_host_of_the_bank_and_of_the_briefs_routes():
    hosts = shipped_hosts()
    for host in BANK_HOSTS + ["europepmc.org", "www.ema.europa.eu", "www.bmj.com", "gut.bmj.com"]:
        assert verdict("https://%s/x" % host, hosts=hosts) == "allow", host


@pytest.mark.parametrize(
    "host",
    [
        "evil-nice.org.uk",
        "www.nih.gov",
        "europa.eu",
        "www.nhs.uk",
        "example.org",
        # narrowed after the security review of the first list: each is under a name the list
        # holds, and is a place the list's conditions do not cover
        "pubchem.ncbi.nlm.nih.gov",
        "ftp.ncbi.nlm.nih.gov",
        "blogs.bmj.com",
        "insightplus.mja.com.au",
        "blogs.nature.com",
        "precedings.nature.com",
        "extranet.who.int",
        "open.fda.gov",
        "anything.escp.eu.com",
        "x.goldcopd.org",
        "x.doi.org",
    ],
)
def test_the_shipped_list_refuses_what_lies_beside_its_entries(host):
    assert verdict("https://%s/x" % host, hosts=shipped_hosts()) == "deny"


# ---- the hook as a program ----


def hosts_file(tmp_path, text="nice.org.uk\ndoi.org\n"):
    """A copy of the gate in its own folder with a made-up list beside it, the former helpers
    standing in as its fetching helpers (`STAND_IN`); returns the copy."""
    folder = tmp_path / "hooks"
    folder.mkdir(parents=True)
    with open(GATE, encoding="utf-8") as fh:
        source = fh.read()
    assert source.count(SHIPPED_LINE) == 1
    (folder / "fetch_gate.py").write_text(source.replace(SHIPPED_LINE, STAND_IN_LINE), "utf-8")
    if text is not None:
        (folder / "fetch_hosts.txt").write_text(text, encoding="utf-8")
    return str(folder / "fetch_gate.py")


def test_program_allows_refuses_and_stays_silent(tmp_path):
    hosts = hosts_file(tmp_path)
    allow = run(json.dumps(call("https://www.nice.org.uk/x")).encode(), hosts_file=hosts)
    assert decision_of(allow) == "allow"
    deny = run(json.dumps(call("https://example.org/x")).encode(), hosts_file=hosts)
    assert decision_of(deny) == "deny"
    for payload in (
        call("https://www.nice.org.uk/x", agent=None),
        call("https://example.org/x", agent=None),
        call("https://example.org/x", agent="Explore"),
        call("https://example.org/x", tool="Bash"),
    ):
        silent = run(json.dumps(payload).encode(), hosts_file=hosts)
        assert silent.returncode == 0 and silent.stdout == b"" and silent.stderr == b""


def test_program_uses_the_shipped_list_by_default(tmp_path):
    with open(HOSTS_FILE, encoding="utf-8") as fh:
        copy = hosts_file(tmp_path, text=fh.read())
    allow = run(json.dumps(call("https://www.nice.org.uk/x")).encode(), hosts_file=copy)
    assert decision_of(allow) == "allow"
    deny = run(json.dumps(call("https://example.org/x")).encode(), hosts_file=copy)
    assert decision_of(deny) == "deny"


@pytest.mark.parametrize(
    "stdin",
    [
        b"",
        b"not json",
        b"{",
        b"[]",
        b'"https://nice.org.uk/"',
        b"null",
        b"7",
        b"\xff\xfe\x00",
        b'{"hook_event_name": "PreToolUse", "tool_name": "WebFetch"',
        b'{"a": ' * 5000,
        b"[" * 100000,  # nesting deep enough to exhaust the parser
        b" " * (2 * 1024 * 1024),
    ],
)
def test_unreadable_input_gives_no_decision(stdin, tmp_path):
    """Whatever arrives, a fault ends as exit 0 with nothing printed: Claude Code then runs its
    normal permission flow. Never exit 2 (a block), never an allow."""
    proc = run(stdin, hosts_file=hosts_file(tmp_path))
    assert proc.returncode == 0 and proc.stdout == b""


def test_a_missing_or_broken_list_gives_no_decision(tmp_path):
    """Without its list the gate cannot judge: it says nothing, for a listed host too."""
    payload = json.dumps(call("https://www.nice.org.uk/x")).encode()
    copy = hosts_file(tmp_path, text=None)
    listing = os.path.join(os.path.dirname(copy), "fetch_hosts.txt")
    missing = run(payload, hosts_file=copy)
    assert missing.returncode == 0 and missing.stdout == b""
    os.mkdir(listing)
    folder = run(payload, hosts_file=copy)
    assert folder.returncode == 0 and folder.stdout == b""
    os.rmdir(listing)
    with open(listing, "wb") as fh:
        fh.write(b"\xff\xfe\x00nice.org.uk\n")
    broken = run(payload, hosts_file=copy)
    assert broken.returncode == 0 and broken.stdout == b""
    with open(listing, "wb") as fh:
        fh.write(b"nice.org.uk\n")
    assert decision_of(run(payload, hosts_file=copy)) == "allow"


def test_a_crash_inside_the_gate_gives_no_decision(monkeypatch):
    """Any exception while deciding is swallowed into silence, never into an allow."""
    import io

    def boom(*_a, **_k):
        raise RuntimeError("made-up fault")

    stdin = json.dumps(call("https://www.nice.org.uk/x")).encode()
    out = io.StringIO()
    assert gate.main(io.BytesIO(stdin), out, {}) == 0
    assert json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecision"] == "allow"
    monkeypatch.setattr(gate, "decide", boom)
    out = io.StringIO()
    assert gate.main(io.BytesIO(stdin), out, {}) == 0
    assert out.getvalue() == ""


def test_nothing_in_the_input_or_the_environment_can_name_another_list(tmp_path):
    """The shipped list is the file beside the gate; the hook's input cannot add to it, and the
    only other source is the learner's file in the plugin's data folder."""
    payload = call("https://example.org/x")
    payload["hosts_file"] = str(tmp_path / "x.txt")
    payload["hosts"] = ["example.org"]
    payload["tool_input"]["hosts"] = ["example.org"]
    (tmp_path / "x.txt").write_text("example.org\n", encoding="utf-8")
    env = {"CME_FETCH_HOSTS": str(tmp_path / "x.txt"), "CLAUDE_PLUGIN_ROOT": str(tmp_path)}
    (tmp_path / "hooks").mkdir()
    (tmp_path / "hooks" / "fetch_hosts.txt").write_text("example.org\n", encoding="utf-8")
    with open(HOSTS_FILE, encoding="utf-8") as fh:
        copy = hosts_file(tmp_path / "copy", text=fh.read())
    assert decision_of(run(json.dumps(payload).encode(), env=env, hosts_file=copy)) == "deny"


# ---- the learner's own additions ----


def data_folder(tmp_path, additions=None):
    data = tmp_path / "data"
    data.mkdir()
    if additions is not None:
        (data / "fetch_hosts.txt").write_text(additions, encoding="utf-8")
    return data, {"CLAUDE_PLUGIN_DATA": str(data)}


def fetch(url, env, hosts, **kw):
    return decision_of(run(json.dumps(call(url, **kw)).encode(), env, hosts))


def log_fields(data):
    lines = (data / "fetch_gate.log").read_text(encoding="utf-8").splitlines()
    for line in lines:
        assert re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\t", line)
    return [line.split("\t")[1:] for line in lines]


def test_learner_additions_are_read_from_the_plugin_data_folder(tmp_path):
    hosts = hosts_file(tmp_path)
    data, env = data_folder(tmp_path)
    assert fetch("https://guidelines.example.org/x", env, hosts) == "deny"
    (data / "fetch_hosts.txt").write_text(
        "# mine\nguidelines.example.org\n*.example.net\n", encoding="utf-8"
    )
    assert fetch("https://guidelines.example.org/x", env, hosts) == "allow"
    assert fetch("https://www.guidelines.example.org/x", env, hosts) == "allow"
    # one name, one host: nothing under it, nothing beside it
    assert fetch("https://a.guidelines.example.org/x", env, hosts) == "deny"
    assert fetch("https://example.org/x", env, hosts) == "deny"
    assert fetch("https://a.example.net/x", env, hosts) == "deny"
    # and the shipped list still holds
    assert fetch("https://www.nice.org.uk/x", env, hosts) == "allow"


def test_a_learners_file_cannot_cover_a_tree_a_registry_or_an_open_host(tmp_path):
    """The mark that covers everything under a name is the shipped list's alone, and the rule of
    `test_no_list_can_hold_a_registry_name_or_an_open_host` holds here too: none of these lines
    adds a host, and the log says once that lines were not read."""
    hosts = hosts_file(tmp_path)
    data, env = data_folder(
        tmp_path,
        ".example.org\nco.uk\n.co.uk\ngithub.io\nattacker.github.io\npastebin.com\n"
        "eu.com\nblogspot.com\nfine.example.com\n",
    )
    for host in (
        "example.org",
        "a.example.org",
        "anything.co.uk",
        "co.uk",
        "www.co.uk",
        "attacker.github.io",
        "github.io",
        "pastebin.com",
        "evil.eu.com",
        "a.blogspot.com",
    ):
        assert fetch("https://%s/x" % host, env, hosts) == "deny", host
    assert fetch("https://fine.example.com/x", env, hosts) == "allow"
    fields = log_fields(data)
    assert ["note", "bad-entry", "-", CHECKER] in fields
    assert fields[-2:] == [
        ["note", "bad-entry", "-", CHECKER],
        ["allow", "listed-own", "fine.example.com", CHECKER],
    ]


def test_broken_learner_additions_leave_the_shipped_list_in_force(tmp_path):
    hosts = hosts_file(tmp_path)
    data, env = data_folder(tmp_path)
    (data / "fetch_hosts.txt").write_bytes(b"\xff\xfe\x00example.org\n")
    assert fetch("https://www.nice.org.uk/x", env, hosts) == "allow"
    assert fetch("https://example.org/x", env, hosts) == "deny"
    if hasattr(os, "mkfifo"):  # a pipe in its place: not read, so nothing hangs
        os.remove(str(data / "fetch_hosts.txt"))
        os.mkfifo(str(data / "fetch_hosts.txt"))
        assert fetch("https://www.nice.org.uk/x", env, hosts) == "allow"
        assert fetch("https://example.org/x", env, hosts) == "deny"


def test_no_data_folder_means_no_additions(tmp_path):
    hosts = hosts_file(tmp_path)
    payload = json.dumps(call("https://example.org/x")).encode()
    assert decision_of(run(payload, hosts_file=hosts)) == "deny"
    assert decision_of(run(payload, env={"CLAUDE_PLUGIN_DATA": ""}, hosts_file=hosts)) == "deny"
    gone = {"CLAUDE_PLUGIN_DATA": str(tmp_path / "nowhere")}
    assert decision_of(run(payload, env=gone, hosts_file=hosts)) == "deny"


def test_the_data_folder_must_be_an_absolute_path(tmp_path):
    """A relative name would be read from wherever the hook happens to run."""
    hosts = hosts_file(tmp_path)
    (tmp_path / "fetch_hosts.txt").write_text("example.org\n", encoding="utf-8")
    payload = json.dumps(call("https://example.org/x")).encode()
    for value in (".", "data", "./"):
        proc = subprocess.run(
            [sys.executable, "-I", hosts],
            input=payload,
            capture_output=True,
            env={"PATH": os.environ.get("PATH", ""), "CLAUDE_PLUGIN_DATA": value},
            cwd=str(tmp_path),
            timeout=30,
        )
        assert decision_of(proc) == "deny", value
        assert not (tmp_path / "fetch_gate.log").exists()
    assert gate.data_folder({"CLAUDE_PLUGIN_DATA": str(tmp_path)}) == str(tmp_path)
    assert gate.data_folder({"CLAUDE_PLUGIN_DATA": str(tmp_path / "nowhere")}) is None
    assert gate.data_folder({"CLAUDE_PLUGIN_DATA": str(tmp_path / "fetch_hosts.txt")}) is None
    assert gate.data_folder({}) is None and gate.data_folder({"CLAUDE_PLUGIN_DATA": 7}) is None


# ---- the log ----


def test_the_log_holds_hosts_and_decisions_only(tmp_path):
    hosts = hosts_file(tmp_path)
    data, env = data_folder(tmp_path, "mine.example.org\n")
    fetch("https://www.nice.org.uk/guidance/secret-path?q=1", env, hosts)
    fetch("https://example.org/other-path", env, hosts)
    fetch("https://nice.org.uk\\@example.net/x", env, hosts)
    fetch("https://mine.example.org/x", env, hosts)
    fetch("https://example.org/x", env, hosts, agent=None)
    fields = log_fields(data)
    assert fields == [
        ["allow", "listed", "www.nice.org.uk", CHECKER],
        ["deny", "not-listed", "example.org", CHECKER],
        ["deny", "characters", "-", CHECKER],
        ["allow", "listed-own", "mine.example.org", CHECKER],  # from the learner's own file
    ]
    text = (data / "fetch_gate.log").read_text(encoding="utf-8")
    assert "secret-path" not in text and "other-path" not in text


def test_a_bare_helper_name_gets_no_decision_and_one_log_line(tmp_path):
    """So the owner's check shows what the app sends, without the gate acting on a name that any
    agent can carry."""
    hosts = hosts_file(tmp_path)
    data, env = data_folder(tmp_path)
    for url in ("https://www.nice.org.uk/x", "https://example.org/zzpath"):
        proc = run(json.dumps(call(url, agent="cme-checker")).encode(), env, hosts)
        assert proc.returncode == 0 and proc.stdout == b""
    assert log_fields(data) == [["none", "bare-name", "-", "cme-checker"]] * 2
    # no other name is logged
    run(json.dumps(call("https://example.org/x", agent="Explore")).encode(), env, hosts)
    run(json.dumps(call("https://example.org/x", agent=None)).encode(), env, hosts)
    assert len(log_fields(data)) == 2


def test_a_log_that_cannot_be_written_changes_no_decision(tmp_path):
    hosts = hosts_file(tmp_path)
    data, env = data_folder(tmp_path)
    (data / "fetch_gate.log").mkdir()  # a folder where the log file should be
    assert fetch("https://www.nice.org.uk/x", env, hosts) == "allow"
    assert fetch("https://example.org/x", env, hosts) == "deny"


@pytest.mark.skipif(not hasattr(os, "symlink") or os.name == "nt", reason="POSIX file modes")
def test_the_log_is_private_and_is_never_written_through_a_link_or_into_a_pipe(tmp_path):
    hosts = hosts_file(tmp_path)
    data, env = data_folder(tmp_path)
    assert fetch("https://example.org/x", env, hosts) == "deny"
    log = data / "fetch_gate.log"
    assert log.stat().st_mode & 0o777 == 0o600
    # a link in its place: the target is left alone, the decision stands
    target = tmp_path / "target.txt"
    target.write_text("kept\n", encoding="utf-8")
    log.unlink()
    os.symlink(str(target), str(log))
    assert fetch("https://example.org/x", env, hosts) == "deny"
    assert target.read_text(encoding="utf-8") == "kept\n"
    # a pipe in its place: nothing hangs
    log.unlink()
    os.mkfifo(str(log))
    assert fetch("https://example.org/x", env, hosts) == "deny"


def test_the_log_stops_growing(tmp_path):
    hosts = hosts_file(tmp_path)
    data, env = data_folder(tmp_path)
    log = data / "fetch_gate.log"
    log.write_bytes(b"x" * gate.LOG_LIMIT)
    assert fetch("https://example.org/x", env, hosts) == "deny"
    assert log.stat().st_size == gate.LOG_LIMIT


# ---- the helpers cannot widen the lists ----

AUTHOR = "clinical-cme:cme-author"


def tool_call(tool, tool_input, agent=CHECKER, cwd=None):
    payload = call(None, agent=agent, tool=tool, tool_input=tool_input)
    if cwd is not None:
        payload["cwd"] = cwd
    return payload


def guard(tool, tool_input, places, **kw):
    decision = gate.decide(tool_call(tool, tool_input, **kw), LIST, places=places)
    return None if decision is None else decision[0]


@pytest.mark.parametrize("tool", ["Write", "Edit"])
@pytest.mark.parametrize("agent", [CHECKER, "clinical-cme:cme-author-claims", AUTHOR])
def test_a_helper_cannot_write_the_lists_the_gate_or_the_log(tool, agent, tmp_path):
    root, data = tmp_path / "plugin", tmp_path / "data"
    (root / "hooks").mkdir(parents=True)
    data.mkdir()
    places = (str(root), str(data))
    for path in (
        str(data / "fetch_hosts.txt"),
        str(data / "fetch_gate.log"),
        str(data / "anything.txt"),
        str(data / "sub" / "x.txt"),
        str(root / "hooks" / "fetch_hosts.txt"),
        str(root / "hooks" / "fetch_gate.py"),
        str(root / "hooks" / "hooks.json"),
        str(root / "agents" / "cme-checker.md"),
        str(data / ".." / "data" / "fetch_hosts.txt"),  # the same file by a detour
        str(tmp_path / "elsewhere" / "fetch_hosts.txt"),  # the name alone, wherever it is
        str(tmp_path / "elsewhere" / "FETCH_HOSTS.TXT"),
    ):
        assert guard(tool, {"file_path": path, "content": "x"}, places, agent=agent) == "deny", path
    # a relative path is read from the call's working folder
    assert guard(tool, {"file_path": "fetch_hosts.txt"}, places, agent=agent) == "deny"
    assert guard(tool, {"file_path": "x.txt"}, places, agent=agent, cwd=str(data)) == "deny"
    # everything else is none of the gate's business: no decision, never an allow
    for path in (str(tmp_path / "work" / "next" / "kit.md"), "notes.md", str(tmp_path / "dataX")):
        assert guard(tool, {"file_path": path}, places, agent=agent) is None, path
    for odd in ({}, {"file_path": None}, {"file_path": 7}, None, "x"):
        assert guard(tool, odd, places, agent=agent) is None


@pytest.mark.skipif(not hasattr(os, "symlink") or os.name == "nt", reason="needs symbolic links")
def test_a_link_into_a_guarded_folder_is_followed(tmp_path):
    root, data = tmp_path / "plugin", tmp_path / "data"
    root.mkdir()
    data.mkdir()
    os.symlink(str(data), str(tmp_path / "innocent"))
    places = (str(root), str(data))
    assert guard("Write", {"file_path": str(tmp_path / "innocent" / "x.txt")}, places) == "deny"


def test_a_helpers_shell_command_that_names_the_gates_files_is_refused(tmp_path):
    """A text match, so a help and not a wall (ADR 0037): a command that names the lists, the
    gate, the plugins' data folders or the gate's own folders is refused; the engine's commands,
    which run from the plugin's skill folder, are not."""
    root, data = tmp_path / "plugin", tmp_path / "data"
    (root / "hooks").mkdir(parents=True)
    data.mkdir()
    places = (str(root), str(data))
    for command in (
        "echo example.org >> ~/.claude/plugins/data/clinical-cme-synced/fetch_hosts.txt",
        "printf 'x' | tee -a FETCH_HOSTS.txt",
        "sed -i s/a/b/ %s/hooks/fetch_gate.py" % root,
        "cat ~/.claude/plugins/data/x/y",
        "ls %s" % data,
        "rm %s/hooks/hooks.json" % root,
        "cat fetch_gate.log",
    ):
        assert guard("Bash", {"command": command}, places) == "deny", command
        assert guard("Bash", {"command": command}, places, agent=AUTHOR) == "deny", command
    for command in (
        "python3 %s/skills/clinical-cme/scripts/cme.py keys /work/next --plan /work/next/plan.json"
        % root,
        "ls /work/next",
        "curl -s https://example.org/",  # not the gate's to judge: the shell's own permissions do
    ):
        assert guard("Bash", {"command": command}, places) is None, command
    for odd in ({}, {"command": None}, {"command": 7}, None):
        assert guard("Bash", odd, places) is None


def test_a_shell_command_that_names_the_folders_by_their_variables_is_refused(tmp_path):
    """Issue #573 (the review of 2026-12-16): the data folder's variable anywhere, and the
    plugin folder's variable together with `hooks`, are matched as written, unexpanded; the
    plugin folder's variable alone is not, since a brief may run the engine by it."""
    root, data = tmp_path / "plugin", tmp_path / "data"
    (root / "hooks").mkdir(parents=True)
    data.mkdir()
    places = (str(root), str(data))
    for command in (
        'echo x >> "$CLAUDE_PLUGIN_DATA"/f*_hosts.txt',
        "cd ${CLAUDE_PLUGIN_DATA} && ls",
        "cp list.txt $claude_plugin_data/",
        'echo x > "${CLAUDE_PLUGIN_ROOT}"/hooks/f*',
        "cd $CLAUDE_PLUGIN_ROOT && cd HOOKS && ls",
    ):
        assert guard("Bash", {"command": command}, places) == "deny", command
        assert guard("Bash", {"command": command}, places, agent=AUTHOR) == "deny", command
    for command in (
        'python3 "$CLAUDE_PLUGIN_ROOT"/skills/clinical-cme/scripts/cme.py keys /work/next',
        "ls $CLAUDE_PLUGIN_ROOT/skills",
    ):
        assert guard("Bash", {"command": command}, places) is None, command


@pytest.mark.parametrize("agent", [None, "", "Explore", "cme-checker", "other:cme-checker", 7])
def test_the_guard_speaks_only_to_the_plugins_own_helpers(agent, tmp_path):
    """The learner, and every agent that is not the plugin's, writes where their own permissions
    allow: the gate says nothing, also about its own files."""
    places = (str(tmp_path / "plugin"), str(tmp_path / "data"))
    target = {"file_path": str(tmp_path / "data" / "fetch_hosts.txt")}
    assert guard("Write", target, places, agent=agent) is None
    assert guard("Edit", target, places, agent=agent) is None
    assert guard("Bash", {"command": "echo x >> fetch_hosts.txt"}, places, agent=agent) is None


def test_the_guard_runs_in_the_program(tmp_path):
    hosts = hosts_file(tmp_path)
    data, env = data_folder(tmp_path)
    write = tool_call("Write", {"file_path": str(data / "fetch_hosts.txt"), "content": "x.example"})
    assert decision_of(run(json.dumps(write).encode(), env, hosts)) == "deny"
    shipped_list = os.path.join(os.path.dirname(hosts), "fetch_hosts.txt")
    edit = tool_call("Edit", {"file_path": shipped_list, "old_string": "a", "new_string": "b"})
    assert decision_of(run(json.dumps(edit).encode(), env, hosts)) == "deny"
    shell = tool_call("Bash", {"command": "echo x.example >> %s/fetch_hosts.txt" % data})
    assert decision_of(run(json.dumps(shell).encode(), env, hosts)) == "deny"
    assert log_fields(data) == [
        ["deny", "guarded", "-", CHECKER],
        ["deny", "guarded", "-", CHECKER],
        ["deny", "guarded", "-", CHECKER],
    ]
    for payload in (
        # (the copy's plugin folder is tmp_path itself, so a work folder lies beside it)
        tool_call("Write", {"file_path": str(tmp_path.parent / "work" / "kit.md"), "content": "x"}),
        tool_call("Bash", {"command": "ls"}),
        tool_call("Write", {"file_path": str(data / "fetch_hosts.txt")}, agent=None),
        tool_call("Bash", {"command": "cat fetch_hosts.txt"}, agent="Explore"),
    ):
        proc = run(json.dumps(payload).encode(), env, hosts)
        assert proc.returncode == 0 and proc.stdout == b"" and proc.stderr == b""
    # without its list the gate still guards: the guard reads no list
    os.remove(shipped_list)
    assert decision_of(run(json.dumps(write).encode(), env, hosts)) == "deny"


# ---- the hook's registration ----


def test_hooks_json_registers_the_gate_for_the_four_tools_it_reads():
    with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as fh:
        config = json.load(fh)
    assert set(config) <= {"description", "hooks"}
    assert set(config["hooks"]) == {"PreToolUse"}
    (entry,) = config["hooks"]["PreToolUse"]
    # an exact list of names, no pattern: WebFetch for the decision, the three for the guard
    assert entry["matcher"] == "WebFetch|Write|Edit|Bash"
    assert set(entry["matcher"].split("|")) == set(gate.TOOLS)
    (hook,) = entry["hooks"]
    assert hook["type"] == "command"
    assert hook["command"] == 'python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/fetch_gate.py"'
    assert 1 <= hook["timeout"] <= 30
    # a failure of this hook must never block the call
    assert "onFailure" not in hook and "onFailure" not in entry


def test_nothing_is_left_beside_the_gate():
    """Loading and running the gate writes nothing into the plugin folder."""
    run(json.dumps(call("https://www.nice.org.uk/x")).encode())
    assert sorted(os.listdir(HOOKS)) == [
        "allowed_websites.txt",
        "fetch_gate.py",
        "fetch_hosts.txt",
        "hooks.json",
    ]


def test_the_gate_is_standard_library_and_never_blocks():
    with open(GATE, encoding="utf-8") as fh:
        source = fh.read()
    assert source.startswith("# SPDX-License-Identifier: MIT\n")
    imports = set(re.findall(r"^(?:import|from) ([a-z_]+)", source, re.M))
    assert imports <= {"json", "os", "re", "stat", "sys", "time"}
    # exit code 2 would block the call for everyone; the gate has one exit, and it is 0
    assert not re.search(r"exit\(\s*[1-9]", source)
    assert "urllib" not in source, "the address is read by the gate's own strict rules"
