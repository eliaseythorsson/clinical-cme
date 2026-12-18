# SPDX-License-Identifier: MIT
"""The network log (issue #670, ADR 0038): each fetch of a job is one line of `network.jsonl` in
the work folder (or a folder of it a helper writes into); the steps that end a job's parts take
those lines into the ledger's `network` once each, so the log merges across devices as the
ledger does; the sites refused or asked approval for more than once are suggested at the close
(at most once a week) and at a progress review, never during a round. Made-up host names; no
request is made, and no page text is ever read."""

import datetime as dt
import json
import os

import pytest

from conftest import Work, load_script
from examples import cme
from test_store import Device, ledger

DAY = "2026-12-01"


def lines(*objs):
    return "\n".join(o if isinstance(o, str) else json.dumps(o) for o in objs) + "\n"


def asked(host, outcome="approval", who="checker", **extra):
    return dict({"who": who, "tool": "web_fetch", "host": host, "outcome": outcome}, **extra)


def rows(st):
    return [dict(zip(cme.NETWORK_ROW, r)) for r in (st.get("network") or {}).get("log") or []]


def add(w, *extra):
    return w.run_json("--today", DAY, "network", "--work", w.path, *extra)


@pytest.fixture
def w(tmp_path):
    w = Work(tmp_path / "w")
    os.makedirs(w.path)
    w.init()
    w.open(today=DAY)
    return w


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
    entries = ["www.alpha-society.org", "*.gamma-journal.com"]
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
    w.write(os.path.join("next", "network.jsonl"), lines(asked("www.alpha-society.org")))
    w.write(os.path.join("publish", "network.jsonl"), lines(asked("never.taken.org")))
    out = add(w, "--add")
    assert out["network_log"] == {"rows": 1, "skipped": 1}
    got = rows(w.read_json("publish", "data", "state.json"))
    assert [(r["host"], r["outcome"], r["n"], r["phase"]) for r in got] == [
        ("www.alpha-society.org", "approval", 2, "other")
    ]
    assert not os.path.exists(w.p("network.jsonl"))
    assert not os.path.exists(w.p("next", "network.jsonl"))
    kept = [n for n in os.listdir(w.p("steps")) if n.startswith("network-")]
    assert len(kept) == 1


def test_network_add_of_a_file(w, tmp_path):
    path = tmp_path / "mine.jsonl"
    path.write_text(lines(asked("beta-agency.eu", "not_allowed")), encoding="utf-8")
    add(w, "--add", str(path))
    assert [r["host"] for r in rows(w.read_json("publish", "data", "state.json"))] == [
        "beta-agency.eu"
    ]


def test_the_summary_writes_nothing(w):
    w.write(
        "network.jsonl", lines(*[asked("beta-agency.eu")] * 2, asked("www.alpha-society.org", "ok"))
    )
    add(w, "--add")
    out = add(w)
    assert out["rows"] == 2 and out["wanted"] == ["beta-agency.eu"]
    assert out["sites"]["beta-agency.eu"]["approval"] == 2
    assert out["sites"]["www.alpha-society.org"]["ok"] == 1
    assert out["due"]["sites"] == ["beta-agency.eu"] and "files" not in out


def test_save_run_again_takes_its_lines_once_and_leaves_new_ones_for_the_close(tmp_path):
    w = Work(tmp_path / "w")
    os.makedirs(w.path)
    w.init()
    w.open(today=DAY)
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
    w = Work(tmp_path / "w")
    os.makedirs(w.path)
    w.init()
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
    }
    if suggested:
        st["network"]["suggested"] = suggested
    counts, _ = cme.read_lines([lines(*objs)], "round")
    for i, ((who, ph, tool, host, outcome), n) in enumerate(counts.items()):
        st["network"]["log"].append(["j.%d" % i, today, None, who, ph, tool, host, outcome, n])
    return st


def due(st, today=DAY, review=False):
    return cme.network_due(st, dt.date.fromisoformat(today), review=review, entries=[])


def test_suggested_once_refused_or_asked_twice():
    assert due(ledger_with(asked("beta-agency.eu"))) is None
    got = due(ledger_with(asked("beta-agency.eu"), asked("beta-agency.eu", "not_allowed")))
    assert got["sites"] == ["beta-agency.eu"] and got["line"].startswith("This site")


def test_a_site_that_answers_without_an_approval_since_is_dropped():
    st = ledger_with(*[asked("beta-agency.eu")] * 2)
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
    st = ledger_with(*[asked("beta-agency.eu")] * 2, declined=["beta-agency.eu"])
    assert due(st) is None


def test_nothing_while_the_learner_declined_the_websites_setup():
    assert due(ledger_with(*[asked("beta-agency.eu")] * 2, reminder=False)) is None


def test_at_most_once_a_week_at_a_close_and_only_with_a_new_site():
    two = [asked("beta-agency.eu")] * 2
    told = {"on": DAY, "sites": ["beta-agency.eu"]}
    assert due(ledger_with(*two, suggested=told), "2026-12-20") is None  # nothing new
    more = two + [asked("www.alpha-society.org")] * 2
    assert due(ledger_with(*more, suggested=told), "2026-12-05") is None  # within the week
    got = due(ledger_with(*more, suggested=told), "2026-12-08")
    assert got["sites"] == ["beta-agency.eu", "www.alpha-society.org"]  # the whole list
    assert due(ledger_with(*more, suggested=told), "2026-12-02", review=True)["sites"]
    assert due(ledger_with(*more, suggested=told), DAY, review=True) is None  # once a day


def test_the_close_says_it_once_then_not_again_that_week(tmp_path):
    w = Work(tmp_path / "w")
    os.makedirs(w.path)
    w.init()
    w.open(today=DAY)
    w.write("network.jsonl", lines(*[asked("beta-agency.eu")] * 2))
    assert "network" not in w.save_round(DAY)  # never during a round
    out = w.close_round(DAY)
    assert out["network"]["sites"] == ["beta-agency.eu"]
    st = w.read_json("publish", "data", "state.json")
    assert st["network"]["suggested"] == {"on": DAY, "sites": ["beta-agency.eu"]}
    assert "network" not in w.close_round(DAY)  # the same close again: suggested already


def test_the_close_turn_says_the_line_and_the_sites():
    turn = load_script("turn_670", "plugins/clinical-cme/skills/clinical-cme/scripts/turn.py")
    clause = turn.network_log("/w/next", "checker")
    assert "/w/next/network.jsonl" in clause and '"who": "checker"' in clause
    assert "host only" in clause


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
    a.write("network.jsonl", lines(asked("beta-agency.eu")))
    b.write("network.jsonl", lines(asked("www.alpha-society.org"), asked("www.alpha-society.org")))
    add(a, "--add")
    add(b, "--add")
    b.push()
    out = a.push()  # refused at first: the phone wrote; applied again on the fresh ledger
    assert out.get("rebased")
    got = sorted((r["host"], r["n"]) for r in rows(ledger(a)))
    assert got == [("beta-agency.eu", 1), ("www.alpha-society.org", 2)]
    a.push()  # nothing is counted twice
    assert sorted((r["host"], r["n"]) for r in rows(ledger(a))) == got
