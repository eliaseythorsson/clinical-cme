# SPDX-License-Identifier: MIT
"""The network log (issue #670, ADR 0038): each fetch of a job is one line of `network.jsonl` in
the work folder (or a folder of it a helper writes into); the steps that end a job's parts take
those lines into the ledger's `network` once each, so the log merges across devices as the
ledger does; the sites the account refused more than once are suggested at the close
(at most once a week) and at a progress review, never during a round. Made-up host names; no
request is made, and no page text is ever read."""

import datetime as dt
import json
import os
import shlex
import shutil
import subprocess
import sys

import pytest

from conftest import SKILL, load_script
from examples import cme
from test_store import Device, ledger
from test_websites import SiteWork, plugin

DAY = "2026-12-01"
TOLD = {"on": "2026-11-01", "session": None, "offered": True}
LISTED = ["www.alpha-society.org", "beta-agency.eu", "*.gamma-journal.com"]


def lines(*objs):
    return "\n".join(o if isinstance(o, str) else json.dumps(o) for o in objs) + "\n"


def asked(host, outcome="approval", who="checker", **extra):
    return dict({"who": who, "tool": "web_fetch", "host": host, "outcome": outcome}, **extra)


def refused_by_account(host, **extra):
    """A fetch the account's Allowed websites refused: the one outcome suggested for (#680)."""
    return asked(host, "not_allowed", **extra)


def rows(st):
    return [dict(zip(cme.NETWORK_ROW, r)) for r in (st.get("network") or {}).get("log") or []]


def add(w, *extra):
    return w.run_json("--today", DAY, "network", "--work", w.path, *extra)


def learner(tmp_path, websites=True, open_=True):
    """A learner whose engine is a copy inside a made-up plugin listing LISTED (test_websites);
    `websites=None`: a plugin with no list at all."""
    script, _ = plugin(tmp_path, *(() if websites else (None,)))
    w = SiteWork(tmp_path / "w", script)
    os.makedirs(w.path)
    w.init()
    # a round closed before, which offered the websites' setup (#599): no site is named until then
    w.write_ledger(dict(w.read_ledger(), websites_told=TOLD))
    if open_:
        w.open(today=DAY)
    return w


@pytest.fixture
def w(tmp_path):
    return learner(tmp_path)


# ---- one line: the host and the outcome, nothing else


def test_a_line_keeps_the_host_alone_never_a_path_or_a_query():
    row = cme.fetch_row(
        {
            "who": "checker",
            "tool": "web_fetch",
            "url": "https://Www.Alpha-Society.org/a/b?q=secret",
            "outcome": "approval",
        },
        "round",
    )
    assert row == ("checker", "round", "web_fetch", "www.alpha-society.org", "approval")


@pytest.mark.parametrize(
    "line, outcome",
    [
        ("read: www.alpha-society.org text/html 12000", "ok"),
        ("not allowed: www.alpha-society.org", "not_allowed"),
        ("refused: www.alpha-society.org not on the list", "refused"),
        ("not reached: www.alpha-society.org status 403", "failed"),
    ],
)
def test_the_readers_first_line_names_host_and_outcome(line, outcome):
    row = cme.fetch_row({"who": "examiner", "line": line}, "prepare")
    assert row == ("examiner", "prepare", "shell", "www.alpha-society.org", outcome)


@pytest.mark.parametrize(
    "obj",
    [
        {"line": "no gate: nothing requested"},  # decided before any request
        {"line": "not written: out"},
        {"line": "refused: pmid form"},  # a paper's form: no host
        {"host": "10.0.0.1", "outcome": "ok"},  # no host name
        {"host": "*.beta-journal.com", "outcome": "ok"},  # a tree is no host
        {"url": "ftp://www.alpha-society.org/x", "outcome": "ok"},
        {"host": "www.alpha-society.org", "outcome": "maybe"},
        {"host": "www.alpha-society.org"},
        ["not", "an object"],
    ],
)
def test_a_line_without_a_host_or_an_outcome_is_skipped(obj):
    assert cme.fetch_row(obj, "round") is None


def test_unknown_who_and_tool_read_as_other_and_a_lines_phase_wins():
    row = cme.fetch_row(asked("beta-agency.eu", who="robot", tool="fax", phase="review"), "round")
    assert row == ("other", "review", "other", "beta-agency.eu", "approval")


# ---- the site a learner adds: as Allowed websites matches (ADR 0038)


def test_the_site_is_the_host_as_written_never_its_domain():
    entries = LISTED
    assert cme.site_of("pmc.ncbi.nlm.nih.gov", entries) == "pmc.ncbi.nlm.nih.gov"
    assert cme.site_of("www.alpha-society.org", entries) == "www.alpha-society.org"
    assert cme.site_of("alpha-society.org", entries) == "alpha-society.org"  # www. is no cover
    assert cme.site_of("www.gamma-journal.com", entries) == "*.gamma-journal.com"
    assert cme.site_of("gamma-journal.com", entries) == "gamma-journal.com"  # not under the tree
    assert cme.site_of("x.notgamma-journal.com", entries) == "x.notgamma-journal.com"
    assert cme.site_of("raw.example-hub.com", None) == "raw.example-hub.com"


# ---- taking the lines into the ledger


def test_network_add_takes_the_work_folders_and_a_helpers_folders_lines(w):
    w.write("network.jsonl", lines(asked("www.alpha-society.org"), "junk"))
    w.write(os.path.join("other", "network.jsonl"), lines(asked("www.alpha-society.org")))
    w.write(os.path.join("next", "network.jsonl"), lines(asked("www.alpha-society.org")))
    w.write(os.path.join("publish", "network.jsonl"), lines(asked("never.taken.org")))
    out = add(w, "--add")
    assert out["network_log"] == {"rows": 2, "skipped": 1}
    got = rows(w.read_json("publish", "data", "state.json"))
    assert [(r["host"], r["outcome"], r["n"], r["phase"]) for r in got] == [
        ("www.alpha-society.org", "approval", 2, "other"),
        ("www.alpha-society.org", "approval", 1, "prepare"),
    ]
    assert not os.path.exists(w.p("network.jsonl"))
    assert not os.path.exists(w.p("next", "network.jsonl"))
    kept = [n for n in os.listdir(w.p("steps")) if n.startswith("network-")]
    assert len(kept) == 3  # the mark, and one a helper's folder


def test_a_line_of_a_helpers_own_folder_is_of_its_round_and_one_for_the_next_is_not(monkeypatch):
    line = lines(asked("www.alpha-society.org"))
    found = [("", line), ("checker", line), ("next", line), ("backfill", line)]
    monkeypatch.setattr(cme.network, "step_lines", lambda work, info, given: ("t.1", found))
    st = {}
    cme.take_network("", {}, st, dt.date(2026, 12, 1), "round", "R-7")
    assert [(r["round"], r["phase"], r["n"]) for r in rows(st)] == [
        ("R-7", "round", 2),
        (None, "prepare", 1),
        (None, "backfill", 1),
    ]


def test_network_add_of_a_file(w, tmp_path):
    path = tmp_path / "mine.jsonl"
    path.write_text(lines(asked("beta-agency.eu", "not_allowed")), encoding="utf-8")
    add(w, "--add", str(path))
    assert [r["host"] for r in rows(w.read_json("publish", "data", "state.json"))] == [
        "beta-agency.eu"
    ]


def test_the_summary_writes_nothing(w):
    w.write(
        "network.jsonl",
        lines(*[refused_by_account("beta-agency.eu")] * 2, asked("www.alpha-society.org", "ok")),
    )
    add(w, "--add")
    out = add(w)
    assert out["rows"] == 2 and out["wanted"] == ["beta-agency.eu"]
    assert out["sites"]["beta-agency.eu"]["not_allowed"] == 2
    assert out["sites"]["www.alpha-society.org"]["ok"] == 1
    assert out["due"]["sites"] == ["beta-agency.eu"] and "files" not in out


def test_save_run_again_takes_its_lines_once_and_leaves_new_ones_for_the_close(tmp_path):
    w = learner(tmp_path)
    w.write("network.jsonl", lines(asked("beta-agency.eu")))
    w.save_round(DAY)
    w.write("network.jsonl", lines(asked("www.alpha-society.org")))
    w.save_round(DAY)  # the same save again: its own lines only, once
    st = w.read_json("publish", "data", "state.json")
    assert [(r["host"], r["n"], r["phase"]) for r in rows(st)] == [("beta-agency.eu", 1, "round")]
    w.close_round(DAY)
    st = w.read_json("publish", "data", "state.json")
    assert [r["host"] for r in rows(st)] == ["beta-agency.eu", "www.alpha-society.org"]
    assert rows(st)[0]["round"] == "S0001"


def test_rows_age_out_and_are_capped(tmp_path):
    w = learner(tmp_path, open_=False)
    st = w.read_ledger()
    old = ["x.0", "2026-01-01", None, "checker", "round", "web_fetch", "old.example.org", "ok", 1]
    recent = [
        [
            "x.%d" % i,
            "2026-11-30",
            None,
            "checker",
            "round",
            "shell",
            "h%d.example.org" % i,
            "ok",
            1,
        ]
        for i in range(1, cme.NETWORK_ROWS_MAX + 5)
    ]
    st["network"] = {"log": [old] + recent, "declined": []}
    w.write_ledger(st)
    w.open(today=DAY)
    w.write("network.jsonl", lines(asked("new.example.org")))
    add(w, "--add")
    got = rows(w.read_json("publish", "data", "state.json"))
    assert len(got) == cme.NETWORK_ROWS_MAX
    assert got[-1]["host"] == "new.example.org"
    assert "old.example.org" not in [r["host"] for r in got]


# ---- the suggestion: when, and when never


def ledger_with(*objs, today=DAY, suggested=None, declined=(), reminder=True):
    st = {
        "config": {"websites_reminder": reminder},
        "network": {"log": [], "declined": list(declined)},
        "websites_told": TOLD,
    }
    if suggested:
        st["network"]["suggested"] = suggested
    counts, _ = cme.read_lines([(lines(*objs), "round", None)])
    for i, ((who, ph, tool, host, outcome, rid), n) in enumerate(counts.items()):
        st["network"]["log"].append(["j.%d" % i, today, rid, who, ph, tool, host, outcome, n])
    return st


def due(st, today=DAY, review=False):
    return cme.network_due(st, dt.date.fromisoformat(today), review=review, entries=LISTED)


def test_suggested_once_the_account_refused_it_twice():
    assert due(ledger_with(refused_by_account("beta-agency.eu"))) is None
    got = due(ledger_with(*[refused_by_account("beta-agency.eu")] * 2))
    assert got["sites"] == ["beta-agency.eu"] and "refused this site" in got["line"]
    both = [refused_by_account(h) for h in ("beta-agency.eu", "www.alpha-society.org")] * 2
    assert "refused these 2 sites" in due(ledger_with(*both))["line"]


def test_an_approval_is_counted_and_never_suggested_for():
    """Issue #680: `WebFetch`'s prompt for a site is not silenced by Allowed websites (ADR 0038's
    table), so a site that only asked approvals is never suggested, however often, and an
    approval adds nothing to a refusal; the line claims nothing for approvals."""
    st = ledger_with(*[asked("beta-agency.eu")] * 5)
    assert due(st) is None and cme.network_wanted(st, LISTED) == []
    sites = cme.network_sites(st, LISTED)["beta-agency.eu"]
    assert (sites["approval"], sites["waits"]) == (5, 0)
    one_each = ledger_with(asked("beta-agency.eu"), refused_by_account("beta-agency.eu"))
    assert due(one_each) is None
    mixed = ledger_with(*[asked("beta-agency.eu")] * 3, *[refused_by_account("beta-agency.eu")] * 2)
    assert due(mixed)["sites"] == ["beta-agency.eu"]
    assert "approval" not in cme.suggestion_line(["a"]) + cme.suggestion_line(["a", "b"])


def test_a_site_that_answers_since_is_dropped():
    st = ledger_with(*[refused_by_account("beta-agency.eu")] * 2)
    st["network"]["log"].append(
        ["k.1", DAY, None, "checker", "round", "shell", "beta-agency.eu", "ok", 1]
    )
    assert due(st) is None


def test_refused_by_the_plugins_list_or_failed_is_never_suggested():
    st = ledger_with(
        *[asked("beta-agency.eu", "refused")] * 3, *[asked("www.alpha-society.org", "failed")] * 3
    )
    assert due(st) is None


def test_a_declined_site_is_not_suggested_again():
    st = ledger_with(*[refused_by_account("beta-agency.eu")] * 2, declined=["beta-agency.eu"])
    assert due(st) is None


def test_nothing_while_the_learner_declined_the_websites_setup():
    assert due(ledger_with(*[refused_by_account("beta-agency.eu")] * 2, reminder=False)) is None


def test_nothing_before_a_round_is_closed():
    """#599: until a close has offered the websites' setup (or found it begun), no site is named."""
    st = ledger_with(*[refused_by_account("beta-agency.eu")] * 2)
    del st["websites_told"]
    assert due(st) is None and due(st, review=True) is None


def test_at_most_once_a_week_at_a_close_and_only_with_a_new_site():
    two = [refused_by_account("beta-agency.eu")] * 2
    told = {"on": DAY, "sites": ["beta-agency.eu"]}
    assert due(ledger_with(*two, suggested=told), "2026-12-20") is None  # nothing new
    more = two + [refused_by_account("www.alpha-society.org")] * 2
    assert due(ledger_with(*more, suggested=told), "2026-12-05") is None  # within the week
    got = due(ledger_with(*more, suggested=told), "2026-12-08")
    assert got["sites"] == ["beta-agency.eu", "www.alpha-society.org"]  # the whole list
    assert due(ledger_with(*more, suggested=told), "2026-12-02", review=True)["sites"]
    assert due(ledger_with(*more, suggested=told), DAY, review=True) is None  # once a day


def test_the_close_says_it_once_then_not_again_that_week(tmp_path):
    w = learner(tmp_path)
    w.write("network.jsonl", lines(*[refused_by_account("beta-agency.eu")] * 2))
    assert "network" not in w.save_round(DAY)  # never during a round
    out = w.close_round(DAY)
    assert out["network"]["sites"] == ["beta-agency.eu"]
    st = w.read_json("publish", "data", "state.json")
    told = st["network"]["suggested"]
    assert (told["on"], told["sites"]) == (DAY, ["beta-agency.eu"]) and told["step"]
    again = w.close_round(DAY)  # the same close again, after a correction: the same line
    assert again["network"] == out["network"]


def test_the_close_turn_says_the_line_and_the_sites():
    turn = load_script("turn_670", "plugins/clinical-cme/skills/clinical-cme/scripts/turn.py")
    clause = turn.network_log("/w/next", "checker")
    assert "/w/next/network.jsonl" in clause and '"who": "checker"' in clause
    # #601: the helpers have no WebFetch; the clause names the reader by its full path, the only
    # way a helper reads a page, with its short forms, and logs its first line
    reader = os.path.join(turn.SKILL, "scripts", "fetch_source.py")
    assert "`python3 %s '<https address" % turn.shell_quote(reader) in clause
    assert os.path.isfile(reader) and "the address in single quotes" in clause
    for form in ("pmid:", "doi:", "pmc:", "title:"):
        assert form in clause, form
    assert "only with" in clause and "first line" in clause
    # a skill folder copied without its plugin has no gate: the reader prints `no gate:` and
    # reads nothing, so there, and only there, the helper reads with WebFetch as before
    head, _, tail = clause.partition("Its `no gate:` means the skill runs outside its plugin")
    assert tail.startswith(": then read with WebFetch as before.")
    assert "WebFetch" not in head and tail.count("WebFetch") == 2
    assert '(by WebFetch: {"who": "checker", "tool": "web_fetch"' in tail
    # #927: it reads by section, keeps the page beside its own files and reads on from there; a
    # checker's pages are its own, so it never reads the copy the author kept (ADR 0031)
    keep = " --keep %s --find '<words>'`"
    assert keep % turn.shell_quote("/w/next/pages_checker") in clause
    author = turn.network_log("/w/next", "author")
    assert keep % turn.shell_quote("/w/next/pages_author") in author
    assert "with no new request" in clause and "--section <N>" in clause
    assert "no --find at all: then the whole page" in clause
    # the path is quoted for the shell, as shlex.quote would
    assert turn.shell_quote("/a b/it's") == shlex.quote("/a b/it's")


def test_the_reader_says_no_gate_outside_its_plugin(tmp_path):
    """The no-gate branch the clause above relies on: a copy of the skill folder alone (no
    hooks/ beside it) prints `no gate:` and reads nothing."""
    skill = os.path.join(os.path.dirname(cme.__file__), "..")
    copy = tmp_path / "skills" / "clinical-cme" / "scripts"
    copy.mkdir(parents=True)
    for name in ("fetch_source.py", "pdf_text.py", "page_sections.py"):
        shutil.copy(os.path.join(skill, "scripts", name), str(copy / name))
    proc = subprocess.run(
        [sys.executable, str(copy / "fetch_source.py"), "https://www.nice.org.uk/x"],
        capture_output=True,
        timeout=60,
    )
    assert proc.stdout.decode().startswith("no gate:"), proc.stdout


def test_review_takes_the_lines_and_prints_the_suggestion(w):
    w.write("network.jsonl", lines(*[asked("beta-agency.eu", "not_allowed")] * 2))
    review = w.write("review.json", {"positions": {"keep": [], "drop": []}})
    out = w.run_json("--today", DAY, "review", "--work", w.path, "--review", review)
    assert out["network"]["sites"] == ["beta-agency.eu"]
    assert rows(w.read_json("publish", "data", "state.json"))[0]["phase"] == "review"


def test_decline(w):
    out = add(w, "--decline", "beta-agency.eu, *.gamma-journal.com")
    assert out["declined"] == ["beta-agency.eu", "*.gamma-journal.com"]
    r = w.run("--today", DAY, "network", "--work", w.path, "--decline", "not a host", ok=False)
    assert r.returncode != 0


# ---- across devices: the log merges as the ledger does


def test_two_devices_both_rows_kept_after_a_rebase(tmp_path):
    shared = tmp_path / "store"
    a = Device(tmp_path / "laptop", shared).setup()
    b = Device(tmp_path / "phone", shared)
    a.open(today=DAY)
    b.open(today=DAY)
    a.write("network.jsonl", lines(refused_by_account("beta-agency.eu")))
    b.write(
        "network.jsonl",
        lines(
            refused_by_account("www.alpha-society.org"), refused_by_account("www.alpha-society.org")
        ),
    )
    add(a, "--add")
    add(b, "--add")
    b.push()
    out = a.push()  # refused at first: the phone wrote; applied again on the fresh ledger
    assert out.get("rebased")
    got = sorted((r["host"], r["n"]) for r in rows(ledger(a)))
    assert got == [("beta-agency.eu", 1), ("www.alpha-society.org", 2)]
    a.push()  # nothing is counted twice
    assert sorted((r["host"], r["n"]) for r in rows(ledger(a))) == got


# ---- review of PR #674: a bad line never blocks a step; only listed sites are named


DEEP = "[" * 200000  # nests deeper than the JSON reader can go: RecursionError
DEEP_SHORT = "[" * 2000  # within the length cap, still too deep: RecursionError when parsed
HUGE = json.dumps(asked("beta-agency.eu", note="x" * 10000))


@pytest.mark.parametrize("bad", [DEEP, DEEP_SHORT, HUGE, "{", '"text"', "\x00\xff"])
def test_a_bad_line_in_a_helpers_folder_never_blocks_save_and_save_again(tmp_path, bad):
    w = learner(tmp_path)
    w.write(
        os.path.join("next", "network.jsonl"),
        bad + "\n" + lines(refused_by_account("beta-agency.eu")),
    )
    w.save_round(DAY)
    w.save_round(DAY)  # run again: it reads the same kept lines, and goes on
    got = rows(w.read_json("publish", "data", "state.json"))
    assert [(r["host"], r["n"]) for r in got] == [("beta-agency.eu", 1)]


@pytest.mark.parametrize("cmd", ["network --add", "review", "close"])
def test_a_deeply_nested_line_never_blocks_the_other_steps(tmp_path, cmd):
    w = learner(tmp_path)
    if cmd == "close":
        w.save_round(DAY)
    w.write("network.jsonl", DEEP + "\n")
    if cmd == "network --add":
        out = add(w, "--add")
        assert out["network_log"] == {"rows": 0, "skipped": 1}
        add(w, "--add")  # a new step: nothing left to take
    elif cmd == "review":
        review = w.write("review.json", {"positions": {"keep": [], "drop": []}})
        w.run_json("--today", DAY, "review", "--work", w.path, "--review", review)
    else:
        w.close_round(DAY)
        w.close_round(DAY)


def test_a_bad_line_never_blocks_finish_prepare():
    text = "\n".join((DEEP, DEEP_SHORT, HUGE)) + "\n" + lines(refused_by_account("beta-agency.eu"))
    counts, skipped = cme.read_lines([(text, "prepare", None)])
    assert skipped == 3 and list(counts.values()) == [1]


def test_take_network_is_best_effort(monkeypatch, tmp_path):
    def broken(*a, **k):
        raise RecursionError("deep")

    monkeypatch.setattr(cme, "step_lines", broken)
    st = {"network": {"log": [], "declined": []}}
    assert cme.take_network(str(tmp_path), {}, st, dt.date(2026, 12, 1), "round") is None
    assert st["network"]["log"] == []


def test_a_site_off_the_plugins_list_is_counted_never_named(w):
    w.write(
        "network.jsonl",
        lines(
            *[asked("anything.example", "not_allowed")] * 3,
            *[refused_by_account("beta-agency.eu")] * 2,
        ),
    )
    add(w, "--add")
    out = add(w)
    assert out["sites"]["anything.example"]["not_allowed"] == 3
    assert out["sites"]["anything.example"]["listed"] is False
    assert out["wanted"] == ["beta-agency.eu"] and out["due"]["sites"] == ["beta-agency.eu"]


def test_a_www_host_is_named_as_itself_never_as_its_bare_name(tmp_path):
    script, _ = plugin(
        tmp_path, "delta-society.org\n*.epsilon-journal.com  # check: www.epsilon-journal.com\n"
    )
    w = SiteWork(tmp_path / "w", script)
    os.makedirs(w.path)
    w.init()
    w.open(today=DAY)
    w.write(
        "network.jsonl",
        lines(
            *[refused_by_account("www.delta-society.org")] * 2,
            *[refused_by_account("epsilon-journal.com")] * 2,
        ),
    )
    add(w, "--add")
    assert add(w)["wanted"] == ["epsilon-journal.com", "www.delta-society.org"]
    assert cme.site_of("www.delta-society.org", ["delta-society.org"]) == "www.delta-society.org"


def test_a_host_under_a_listed_tree_is_named_by_the_tree(w):
    w.write("network.jsonl", lines(*[refused_by_account("www.gamma-journal.com")] * 2))
    add(w, "--add")
    assert add(w)["wanted"] == ["*.gamma-journal.com"]


def test_no_list_at_all_names_nothing(tmp_path):
    w = learner(tmp_path, websites=None)
    w.write("network.jsonl", lines(*[asked("beta-agency.eu", "not_allowed")] * 3))
    add(w, "--add")
    out = add(w)
    assert out["wanted"] == [] and out["due"] is None
    assert out["sites"]["beta-agency.eu"]["not_allowed"] == 3


def test_the_plugins_own_list_is_the_one_start_reads():
    assert cme.network_wanted.__globals__["plugin_sites"] is cme.plugin_sites


def test_bad_inner_types_do_not_crash_the_close(tmp_path):
    w = learner(tmp_path, open_=False)
    st = w.read_ledger()
    st["network"] = {
        "log": [
            ["t.1", DAY, None, "checker", "round", "web_fetch", "beta-agency.eu", "not_allowed", 2],
            ["t.2", 5, None, "x", "y", "z", 7, None, "n"],
            "junk",
        ],
        "declined": "beta-agency.eu",
        "suggested": {"on": 3, "sites": "beta-agency.eu"},
    }
    st["websites_told"] = {"on": 7, "session": ["x"], "offered": "no"}
    w.write_ledger(st)
    w.open(today=DAY)
    w.save_round(DAY)
    out = w.close_round(DAY)
    assert out["network"]["sites"] == ["beta-agency.eu"]
    st = {"websites_told": {}, "network": {"declined": {"a": 1}, "suggested": ["x"], "log": "no"}}
    assert cme.network_wanted(st, LISTED) == []
    assert cme.network_due(st, dt.date(2026, 12, 1), entries=LISTED) is None


def test_save_files_the_next_rounds_preparation_lines_as_preparation(tmp_path):
    w = learner(tmp_path)
    w.write("network.jsonl", lines(refused_by_account("beta-agency.eu")))
    w.write(
        os.path.join("next", "network.jsonl"), lines(refused_by_account("www.alpha-society.org"))
    )
    w.save_round(DAY)
    got = {r["host"]: r for r in rows(w.read_json("publish", "data", "state.json"))}
    assert (got["beta-agency.eu"]["phase"], got["beta-agency.eu"]["round"]) == ("round", "S0001")
    assert (got["www.alpha-society.org"]["phase"], got["www.alpha-society.org"]["round"]) == (
        "prepare",
        None,
    )


def test_a_rebase_takes_no_new_lines_for_a_step_applied_again(tmp_path):
    shared = tmp_path / "store"
    a = Device(tmp_path / "laptop", shared).setup()
    b = Device(tmp_path / "phone", shared)
    a.open(today=DAY)
    b.open(today=DAY)
    a.write("network.jsonl", lines(refused_by_account("beta-agency.eu")))
    add(a, "--add")
    for name in os.listdir(a.p("steps")):  # as if the step had kept nothing
        if name.startswith("network-"):
            os.remove(a.p("steps", name))
    a.write(
        "network.jsonl", lines(refused_by_account("www.alpha-society.org"))
    )  # written after the step
    add(b, "--decline", "x.example.org")
    b.push()
    assert a.push().get("rebased")
    assert "www.alpha-society.org" not in [r["host"] for r in rows(ledger(a))]
    assert os.path.isfile(a.p("network.jsonl"))  # left for the job's next step


def test_any_failure_on_one_line_skips_that_line(monkeypatch):
    real = cme.fetch_row

    def deep(obj, phase):
        if obj.get("host") == "deep.example.org":
            raise RecursionError("too deep")
        return real(obj, phase)

    monkeypatch.setattr(cme, "fetch_row", deep)
    text = lines(refused_by_account("deep.example.org"), refused_by_account("beta-agency.eu"))
    counts, skipped = cme.read_lines([(text, "round", None)])
    assert skipped == 1 and [k[3] for k in counts] == ["beta-agency.eu"]


# ---- websites to add, found later (issue #733): the page and a chat, by the close's bar


def test_the_sites_to_add_reach_the_page_file_and_leave_once_read_or_declined(w):
    w.write(
        "network.jsonl",
        lines(
            *[refused_by_account("beta-agency.eu")] * 2,
            *[refused_by_account("www.alpha-society.org")] * 2,
            refused_by_account("www.gamma-journal.com"),  # once: not yet
            *[asked("anything.example", "not_allowed")] * 3,  # off the plugin's list: never named
            *[asked("www.alpha-society.org")] * 3,  # an approval: never (#680)
        ),
    )
    add(w, "--add")
    st = w.read_json("publish", "data", "state.json")
    page = w.read_json("publish", "data", "page.json")
    assert st["network"]["wanted"] == ["beta-agency.eu", "www.alpha-society.org"]
    assert page["websites"] == st["network"]["wanted"] == add(w)["wanted"]
    w.write("network.jsonl", lines(asked("beta-agency.eu", "ok")))  # read since: it leaves
    add(w, "--add")
    assert w.read_json("publish", "data", "page.json")["websites"] == ["www.alpha-society.org"]
    add(w, "--decline", "www.alpha-society.org")  # declined: it leaves
    assert w.read_json("publish", "data", "page.json")["websites"] == []


def test_the_page_lists_the_sites_whatever_the_reminder(tmp_path):
    """The close's hint stays silent while the learner declined the websites' setup; the page
    only lists, so the list is there for when they look."""
    w = learner(tmp_path)
    w.run_json("--today", DAY, "settings", "--work", w.path, "--config",
               json.dumps({"websites_reminder": False}))  # fmt: skip
    w.write("network.jsonl", lines(*[refused_by_account("beta-agency.eu")] * 2))
    w.save_round(DAY)
    assert "network" not in w.close_round(DAY)
    assert w.read_json("publish", "data", "page.json")["websites"] == ["beta-agency.eu"]


def test_the_page_file_takes_only_site_names_from_the_ledger():
    st = cme.make_current(cme.new_state(cme.parse_date(DAY)))
    st["network"] = {"wanted": ["beta-agency.eu", "*.gamma-journal.com", "beta-agency.eu",
                                "<b>x</b>", "javascript:alert(1)", 7, None]}  # fmt: skip
    assert cme.page_doc(st)["websites"] == ["beta-agency.eu", "*.gamma-journal.com"]
    st["network"] = "junk"
    assert cme.page_doc(st)["websites"] == []


def test_a_chat_asking_which_websites_to_add_is_answered_by_the_same_list():
    path = os.path.join(SKILL, "references", "requests.md")
    with open(path, encoding="utf-8") as fh:
        row = [r for r in fh if r.startswith("| **Websites to add**")]
    assert len(row) == 1
    assert "which websites should I add?" in row[0] and "`network --work <work>`" in row[0]
    assert "`wanted`" in row[0] and "`network --decline" in row[0]
