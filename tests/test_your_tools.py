# SPDX-License-Identifier: MIT
"""Issue #439: the page's "Your tools" tab. The page file's `tools` lists the learner's pages,
repositories, the settings that bear on them, their scheduled tasks (`profile.tools.tasks`, which
the page cannot see for itself) and what to say in a chat; it is null for a learner who has set
none of them up, so the tab stays hidden and the page is unchanged for them. The profile field is
set with `settings --profile`, checked for its shape, and keeps a prepared round."""

import json

import pytest

from conftest import BLUEPRINT
from examples import cme

SLUG = "0b4e1a2c-1111-2222-3333-444455556666"
TASK = {
    "name": "Overnight preparation",
    "when": "daily 03:10",
    "what": "prepares",
    "needs_mac": True,
}


def ledger(config=None, profile=None):
    st = cme.new_state(cme.parse_date("2026-12-01"))
    st["config"].update(config or {})
    st["profile"].update(profile or {})
    return cme.make_current(st)


def test_a_learner_with_none_of_them_has_no_tools_and_the_page_file_says_so():
    st = ledger()
    assert cme.page_tools(st) is None
    assert cme.page_doc(st)["tools"] is None
    # what is on by default (preparing ahead, helpers, evidence depth) does not show the tab
    assert cme.page_tools(ledger({"prepare_ahead": True, "helpers": True})) is None


@pytest.mark.parametrize(
    "config, profile",
    [
        ({"claims_first": True, "claims_bank": "ann/widget-bank"}, {}),
        ({"claims_signing": SLUG}, {}),
        ({}, {"library": "learner/cme-library"}),
        ({}, {"tools": {"tasks": [TASK]}}),
    ],
)
def test_any_one_of_them_shows_the_tools(config, profile):
    t = cme.page_tools(ledger(config, profile))
    assert t is not None and t["pages"][0]["name"] == "This page"
    assert t["repos"][-1]["link"] == cme.SKILL_REPO
    # the learner's own bank, named only while rounds are written from it; no shared one (#839)
    bank = [r for r in t["repos"] if r["name"] == "Claims bank"]
    assert len(bank) == bool(config.get("claims_first"))
    assert all("Private" in r["what"] and r["where"] == "ann/widget-bank" for r in bank)
    assert (
        cme.page_tools(ledger({"claims_first": True})) is None
    )  # one on the page: Settings show it


def test_pages_repositories_settings_tasks_and_phrases():
    st = ledger(
        {"claims_first": True, "claims_signing": SLUG, "claims_bank": "ann/widget-bank"},
        {"library": "learner/cme-library", "tools": {"tasks": [TASK]}},
    )
    t = cme.page_tools(st)
    pages = {p["name"]: p["link"] for p in t["pages"]}
    assert pages == {
        "This page": None,
        "Signing page": "https://claude.ai/artifact/" + SLUG,
    }
    assert t["repos"][0] == {
        "name": "Your library",
        "what": t["repos"][0]["what"],
        "where": "learner/cme-library",
        "link": "https://github.com/learner/cme-library",
    }
    bank = next(r for r in t["repos"] if r["name"] == "Claims bank")
    assert bank["link"] == "https://github.com/ann/widget-bank"
    settings = {s["name"]: s["value"] for s in t["settings"]}
    assert settings == {
        "Claims first": "On",
        "Reading bank claims again": "On",
        "Signing page": "Set",
        "Preparing ahead": "On",
        "Helpers": "On",
        "Evidence depth": "On",
        "Library": "learner/cme-library",
    }
    assert t["tasks"] == [
        {"name": "Overnight preparation", "when": "daily 03:10", "what": "prepares", "mac": True}
    ]
    phrases = [s["phrase"] for s in t["say"]]
    assert phrases[0] == "quiz me" and "give me my data" in phrases
    assert "no re-reading" in phrases and "forget my library" in phrases
    assert "process my comments" in phrases  # the signing page's own (issue #436)
    # the claims and library phrases only when those are set; a folder library has no link
    t = cme.page_tools(ledger(profile={"library": "/Users/learner/library"}))
    phrases = [s["phrase"] for s in t["say"]]
    assert "no re-reading" not in phrases and "forget my library" in phrases
    assert "process my comments" not in phrases
    assert t["repos"][0]["link"] is None and t["repos"][0]["where"] == "/Users/learner/library"
    assert [p["name"] for p in t["pages"]] == ["This page"]


def test_the_page_names_no_ledger_field():
    t = cme.page_tools(
        ledger({"claims_first": True}, {"library": "a/b", "tools": {"tasks": [TASK]}})
    )
    names = {k for k in list(cme.DEFAULT_CONFIG) + list(cme.DEFAULT_PROFILE) if "_" in k}
    assert not names & set(json.dumps(t).replace('"', " ").split())


def test_a_hand_edited_task_out_of_form_is_left_off_the_page():
    st = ledger(profile={"tools": {"tasks": [TASK, "x", {"when": "daily"}, {"name": 5}]}})
    assert [x["name"] for x in cme.page_tools(st)["tasks"]] == ["Overnight preparation"]


def test_the_shape_of_the_field():
    assert cme.tools_profile(None) is None
    assert cme.tools_profile({}) == {"tasks": []}
    assert cme.tools_profile({"tasks": [{"name": " A ", "when": "weekly"}]}) == {
        "tasks": [{"name": "A", "when": "weekly", "what": "", "needs_mac": False}]
    }
    for bad in (
        [],
        "tasks",
        {"tasks": {}},
        {"jobs": []},
        {"tasks": [dict(TASK, extra=1)]},
        {"tasks": [dict(TASK, name="")]},
        {"tasks": [dict(TASK, when=None)]},
        {"tasks": [dict(TASK, what="two\nlines")]},
        {"tasks": [dict(TASK, what="two\rlines")]},
        {"tasks": [dict(TASK, when="daily\t03:10")]},
        {"tasks": [dict(TASK, name="a\u2028b")]},
        {"tasks": [dict(TASK, needs_mac="yes")]},
        {"tasks": [dict(TASK, name="x" * 81)]},
        {"tasks": [TASK] * (cme.TOOLS_TASKS_MAX + 1)},
    ):
        with pytest.raises(cme.CmeError):
            cme.tools_profile(bad)


def test_settings_sets_it_replaces_it_and_keeps_the_prepared_round(work):
    work.init()
    work.open(today="2026-11-02")
    set_ = json.dumps({"tools": {"tasks": [TASK, dict(TASK, name="Weekly sweep")]}})
    out = work.run_json("settings", "--work", work.path, "--profile", set_)
    assert out["prepared"]["kept"] is True
    st = work.read_json("publish", "data", "state.json")
    assert [x["name"] for x in st["profile"]["tools"]["tasks"]] == [
        "Overnight preparation",
        "Weekly sweep",
    ]
    page = work.read_json("publish", "data", "page.json")
    assert [x["name"] for x in page["tools"]["tasks"]] == ["Overnight preparation", "Weekly sweep"]
    # a new list replaces the one before; null clears it
    work.run_json(
        "settings", "--work", work.path, "--profile", json.dumps({"tools": {"tasks": [TASK]}})
    )
    st = work.read_json("publish", "data", "state.json")
    assert [x["name"] for x in st["profile"]["tools"]["tasks"]] == ["Overnight preparation"]
    work.run_json("settings", "--work", work.path, "--profile", '{"tools": null}')
    assert work.read_json("publish", "data", "state.json")["profile"]["tools"] is None
    assert work.read_json("publish", "data", "page.json")["tools"] is None
    r = work.run(
        "settings", "--work", work.path, "--profile", '{"tools": {"tasks": [{"name": "x"}]}}',
        ok=False,
    )  # fmt: skip
    assert r.returncode != 0 and "profile.tools.tasks[0].when" in r.stdout
    assert "tools" in cme.CONTENT_NEUTRAL_PROFILE


def test_init_checks_it_too(work):
    r = work.run(
        "init", "--work", work.path, "--blueprint", BLUEPRINT,
        "--profile", '{"tools": {"tasks": "x"}}', ok=False,
    )  # fmt: skip
    assert r.returncode != 0 and "profile.tools.tasks" in r.stdout
