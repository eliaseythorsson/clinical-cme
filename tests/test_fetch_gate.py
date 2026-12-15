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
import shutil
import subprocess
import sys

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

LIST = frozenset({"nice.org.uk", "doi.org", "ncbi.nlm.nih.gov", "xn--bcher-kva.example"})
CHECKER = "clinical-cme:cme-checker"


def call(url, agent=CHECKER, tool="WebFetch", event="PreToolUse"):
    payload = {
        "hook_event_name": event,
        "tool_name": tool,
        "tool_input": {"url": url, "prompt": "What does section 2 say?"},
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
    so a new fetching helper cannot be added without the gate knowing it (or the reverse)."""
    fetching = set()
    for name in sorted(os.listdir(AGENTS)):
        with open(os.path.join(AGENTS, name), encoding="utf-8") as fh:
            front = fh.read().split("---")[1]
        tools = re.search(r"^tools:(.*)$", front, re.M).group(1)
        if "WebFetch" in [t.strip() for t in tools.split(",")]:
            fetching.add(re.search(r"^name:(.*)$", front, re.M).group(1).strip())
    assert fetching == {"cme-checker", "cme-author-claims"}
    assert frozenset(fetching) == gate.HELPERS


@pytest.mark.parametrize(
    "agent",
    ["clinical-cme:cme-checker", "clinical-cme:cme-author-claims", "cme-checker"],
)
def test_a_helper_gets_a_decision_both_ways(agent):
    assert verdict("https://www.nice.org.uk/guidance/ng1", agent=agent) == "allow"
    assert verdict("https://example.org/page", agent=agent) == "deny"


@pytest.mark.parametrize(
    "agent",
    [
        None,  # the main conversation: the learner's own fetch
        "",
        "Explore",
        "general-purpose",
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


@pytest.mark.parametrize("tool", ["WebSearch", "Bash", "Read", "webfetch", "mcp__x__WebFetch", ""])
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
        "https://a.b.nice.org.uk/x",
        "HTTPS://WWW.NICE.ORG.UK/guidance",  # upper case: compared lower-cased
        "https://www.nice.org.uk./guidance",  # one trailing dot: the same host
        "https://nice.org.uk:443/guidance",  # the default port, written out
        "https://doi.org/10.1000/made-up.1",
        "https://pubmed.ncbi.nlm.nih.gov/00000000/",
        "https://nice.org.uk?q=1",
        "https://nice.org.uk#frag",
        "https://www.nice.org.uk/a/b@c",  # an @ in the path is not user-info
        "https://xn--bcher-kva.example/",  # a listed punycode name, compared as written
    ],
)
def test_listed_hosts_are_allowed(url):
    assert verdict(url) == "allow"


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
    assert verdict("https://www.nice.org.uk/guidance/ng1") == "allow"


def test_a_query_can_only_go_to_a_listed_host_and_is_capped():
    assert verdict("https://example.net/?d=" + "x" * 50) == "deny"
    assert verdict("https://www.nice.org.uk/search?q=" + "x" * 50) == "allow"
    assert verdict("https://www.nice.org.uk/search?q=" + "x" * 3000) == "deny"


def test_an_empty_list_refuses_everything():
    assert verdict("https://www.nice.org.uk/x", hosts=frozenset()) == "deny"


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
        "nice.org.uk\nhttps://x.example\n",
        encoding="utf-8",
    )
    hosts, bad = gate.read_hosts(str(path))
    assert hosts == frozenset({"nice.org.uk", "doi.org"})
    assert bad == ["*.example.net", "192.0.2.7", "https://x.example"]


def shipped():
    with open(HOSTS_FILE, encoding="utf-8") as fh:
        return [
            line.split("#")[0].strip()
            for line in fh.read().splitlines()
            if line.split("#")[0].strip()
        ]


# Hosts where anyone can publish text: wikis, forums, paste and code hosts, file stores, blogs,
# preprint servers, archives of other sites, generic content networks. None may be on the list,
# as itself, as a parent or as a subdomain. Not complete: the list is also read by a person.
OPEN_HOSTS = [
    "wikipedia.org",
    "wikimedia.org",
    "fandom.com",
    "github.com",
    "github.io",
    "githubusercontent.com",
    "gitlab.com",
    "pastebin.com",
    "google.com",
    "googleusercontent.com",
    "translate.goog",
    "dropbox.com",
    "sharepoint.com",
    "amazonaws.com",
    "cloudfront.net",
    "azureedge.net",
    "windows.net",
    "akamaihd.net",
    "fastly.net",
    "jsdelivr.net",
    "unpkg.com",
    "reddit.com",
    "medium.com",
    "substack.com",
    "wordpress.com",
    "blogspot.com",
    "x.com",
    "twitter.com",
    "facebook.com",
    "youtube.com",
    "archive.org",
    "archive.ph",
    "researchgate.net",
    "academia.edu",
    "zenodo.org",
    "osf.io",
    "figshare.com",
    "arxiv.org",
    "medrxiv.org",
    "biorxiv.org",
    "ssrn.com",
    "researchsquare.com",
    "preprints.org",
    "scribd.com",
    "slideshare.net",
    "quora.com",
    "stackexchange.com",
]

# Names under which many unrelated sites live: an entry must be narrower than any of these.
SHARED_PARENTS = {
    "org.uk",
    "co.uk",
    "ac.uk",
    "gov.uk",
    "nhs.uk",
    "nih.gov",
    "nlm.nih.gov",
    "europa.eu",
    "eu.com",
    "org.au",
    "com.au",
    "org.cy",
    "edu",
    "gov",
    "wiley.com",
    "elsevier.com",
    "springer.com",
    "oup.com",
    "lww.com",
    "sagepub.com",
}


def test_the_shipped_list_is_well_formed():
    entries = shipped()
    assert 30 <= len(entries) <= 120
    assert entries == [gate.normalise_host(e) for e in entries], "an entry is not in plain form"
    assert len(entries) == len(set(entries)), "an entry is listed twice"
    hosts, bad = gate.read_hosts(HOSTS_FILE)
    assert bad == [] and hosts == frozenset(entries)
    for a in entries:
        assert not a.startswith("www."), a + ": list the name without www"
        assert a not in SHARED_PARENTS, a + " is shared by unrelated sites"
        for b in entries:
            assert a == b or not a.endswith("." + b), "%s is already covered by %s" % (a, b)


def test_the_shipped_list_holds_no_host_where_anyone_can_publish():
    entries = shipped()
    for entry in entries:
        for open_host in OPEN_HOSTS:
            assert entry != open_host
            assert not entry.endswith("." + open_host), entry
            assert not open_host.endswith("." + entry), entry
    for open_host in OPEN_HOSTS:
        assert verdict("https://" + open_host + "/x", hosts=frozenset(entries)) == "deny"
        assert verdict("https://www." + open_host + "/x", hosts=frozenset(entries)) == "deny"


def test_the_shipped_list_covers_the_hosts_the_issue_measured():
    hosts = frozenset(shipped())
    for url in [
        "https://doi.org/10.1000/made-up",
        "https://pubmed.ncbi.nlm.nih.gov/00000000/",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC0000000/",
        "https://www.nice.org.uk/guidance/ng1",
        "https://academic.oup.com/journal/article/1/1/1/1",
        "https://www.ema.europa.eu/en/x",
        "https://dailymed.nlm.nih.gov/dailymed/x",
        "https://www.medicines.org.uk/emc/product/1",
        "https://europepmc.org/article/MED/00000000",
    ]:
        assert verdict(url, hosts=hosts) == "allow", url
    for url in [
        "https://evil-nice.org.uk/x",
        "https://www.nih.gov/x",
        "https://europa.eu/x",
        "https://www.nhs.uk/x",
        "https://example.org/x",
    ]:
        assert verdict(url, hosts=hosts) == "deny", url


# ---- the hook as a program ----


def hosts_file(tmp_path, text="nice.org.uk\ndoi.org\n"):
    """A copy of the gate in its own folder with a made-up list beside it; returns the copy."""
    folder = tmp_path / "hooks"
    folder.mkdir()
    shutil.copy(GATE, str(folder / "fetch_gate.py"))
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


def test_program_uses_the_shipped_list_by_default():
    assert decision_of(run(json.dumps(call("https://www.nice.org.uk/x")).encode())) == "allow"
    assert decision_of(run(json.dumps(call("https://example.org/x")).encode())) == "deny"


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
    assert decision_of(run(json.dumps(payload).encode(), env=env)) == "deny"


# ---- the learner's own additions ----


def test_learner_additions_are_read_from_the_plugin_data_folder(tmp_path):
    hosts = hosts_file(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    payload = json.dumps(call("https://guidelines.example.org/x")).encode()
    env = {"CLAUDE_PLUGIN_DATA": str(data)}
    assert decision_of(run(payload, env=env, hosts_file=hosts)) == "deny"
    (data / "fetch_hosts.txt").write_text("# mine\nexample.org\n*.example.net\n", encoding="utf-8")
    assert decision_of(run(payload, env=env, hosts_file=hosts)) == "allow"
    # a line that is not a plain host name adds nothing
    other = json.dumps(call("https://a.example.net/x")).encode()
    assert decision_of(run(other, env=env, hosts_file=hosts)) == "deny"
    # and the shipped list still holds
    listed = json.dumps(call("https://www.nice.org.uk/x")).encode()
    assert decision_of(run(listed, env=env, hosts_file=hosts)) == "allow"


def test_broken_learner_additions_leave_the_shipped_list_in_force(tmp_path):
    hosts = hosts_file(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    (data / "fetch_hosts.txt").write_bytes(b"\xff\xfe\x00example.org\n")
    env = {"CLAUDE_PLUGIN_DATA": str(data)}
    listed = json.dumps(call("https://www.nice.org.uk/x")).encode()
    assert decision_of(run(listed, env=env, hosts_file=hosts)) == "allow"
    other = json.dumps(call("https://example.org/x")).encode()
    assert decision_of(run(other, env=env, hosts_file=hosts)) == "deny"


def test_no_data_folder_means_no_additions(tmp_path):
    hosts = hosts_file(tmp_path)
    payload = json.dumps(call("https://example.org/x")).encode()
    assert decision_of(run(payload, hosts_file=hosts)) == "deny"
    assert decision_of(run(payload, env={"CLAUDE_PLUGIN_DATA": ""}, hosts_file=hosts)) == "deny"
    gone = {"CLAUDE_PLUGIN_DATA": str(tmp_path / "nowhere")}
    assert decision_of(run(payload, env=gone, hosts_file=hosts)) == "deny"


# ---- the log ----


def test_the_log_holds_hosts_and_decisions_only(tmp_path):
    hosts = hosts_file(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    env = {"CLAUDE_PLUGIN_DATA": str(data)}
    run(json.dumps(call("https://www.nice.org.uk/guidance/secret-path?q=1")).encode(), env, hosts)
    run(json.dumps(call("https://example.org/other-path")).encode(), env, hosts)
    run(json.dumps(call("https://nice.org.uk\\@example.net/x")).encode(), env, hosts)
    run(json.dumps(call("https://example.org/x", agent=None)).encode(), env, hosts)
    lines = (data / "fetch_gate.log").read_text(encoding="utf-8").splitlines()
    fields = [line.split("\t")[1:] for line in lines]
    assert fields == [
        ["allow", "listed", "www.nice.org.uk", CHECKER],
        ["deny", "not-listed", "example.org", CHECKER],
        ["deny", "characters", "-", CHECKER],
    ]
    text = "\n".join(lines)
    assert "secret-path" not in text and "other-path" not in text
    for line in lines:
        assert re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\t", line)


def test_a_log_that_cannot_be_written_changes_no_decision(tmp_path):
    hosts = hosts_file(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    (data / "fetch_gate.log").mkdir()  # a folder where the log file should be
    env = {"CLAUDE_PLUGIN_DATA": str(data)}
    allow = run(json.dumps(call("https://www.nice.org.uk/x")).encode(), env, hosts)
    assert decision_of(allow) == "allow"
    deny = run(json.dumps(call("https://example.org/x")).encode(), env, hosts)
    assert decision_of(deny) == "deny"


def test_the_log_stops_growing(tmp_path):
    hosts = hosts_file(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    log = data / "fetch_gate.log"
    log.write_bytes(b"x" * gate.LOG_LIMIT)
    env = {"CLAUDE_PLUGIN_DATA": str(data)}
    assert (
        decision_of(run(json.dumps(call("https://example.org/x")).encode(), env, hosts)) == "deny"
    )
    assert log.stat().st_size == gate.LOG_LIMIT


# ---- the hook's registration ----


def test_hooks_json_registers_the_gate_for_webfetch_only():
    with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as fh:
        config = json.load(fh)
    assert set(config) <= {"description", "hooks"}
    assert set(config["hooks"]) == {"PreToolUse"}
    (entry,) = config["hooks"]["PreToolUse"]
    assert entry["matcher"] == "WebFetch"
    (hook,) = entry["hooks"]
    assert hook["type"] == "command"
    assert hook["command"] == 'python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/fetch_gate.py"'
    assert 1 <= hook["timeout"] <= 30
    # a failure of this hook must never block the call
    assert "onFailure" not in hook and "onFailure" not in entry


def test_nothing_is_left_beside_the_gate():
    """Loading and running the gate writes nothing into the plugin folder."""
    run(json.dumps(call("https://www.nice.org.uk/x")).encode())
    assert sorted(os.listdir(HOOKS)) == ["fetch_gate.py", "fetch_hosts.txt", "hooks.json"]


def test_the_gate_is_standard_library_and_never_blocks():
    with open(GATE, encoding="utf-8") as fh:
        source = fh.read()
    assert source.startswith("# SPDX-License-Identifier: MIT\n")
    imports = set(re.findall(r"^(?:import|from) ([a-z_]+)", source, re.M))
    assert imports <= {"json", "os", "re", "sys", "time"}
    # exit code 2 would block the call for everyone; the gate has one exit, and it is 0
    assert not re.search(r"exit\(\s*[1-9]", source)
    assert "urllib" not in source, "the address is read by the gate's own strict rules"
