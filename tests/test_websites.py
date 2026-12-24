# SPDX-License-Identifier: MIT
"""The ledger knows whether the websites are set up (issue #597, ADR 0038): `websites --result`
stores the record of `scripts/check_sites.py --json`, and `open` and `start` print `websites`
only when there is something to do. The plugin's list of sites a learner enters is
`hooks/allowed_websites.txt` (#593); these tests run the engine of a copy of the skill inside a
made-up plugin that holds one. Made-up host names; no request is made."""

import io
import json
import os
import shutil

import pytest

from conftest import ROUND, SKILL, Work, load_script, run_script
from examples import LEDGERS, LEDGERS_DIR, cme

ERAS_DIR = os.path.join(LEDGERS_DIR, "eras")
LIST = """# the sites a learner enters (made up for the tests)
www.alpha-society.org
beta-agency.eu  # a comment
*.gamma-journal.com  # check: www.gamma-journal.com
"""
ENTRIES = ["www.alpha-society.org", "beta-agency.eu", "*.gamma-journal.com"]
DAY = "2026-12-17"


def plugin(tmp_path, websites=LIST):
    """A plugin folder whose skill's engine is a copy of this one (the rest of the skill linked),
    with `websites` as its `hooks/allowed_websites.txt` (None: none, as the plugin ships today).
    Returns (the copy's cme.py, the list's path)."""
    root = tmp_path / "plugin"
    skill = root / "skills" / "clinical-cme"
    (root / "hooks").mkdir(parents=True)
    skill.mkdir(parents=True)
    for name in os.listdir(SKILL):
        src = os.path.join(SKILL, name)
        if name == "scripts":
            shutil.copytree(src, str(skill / name), ignore=shutil.ignore_patterns("__pycache__"))
        else:
            os.symlink(src, str(skill / name))
    path = root / "hooks" / "allowed_websites.txt"
    if websites is not None:
        path.write_text(websites, encoding="utf-8")
    return str(skill / "scripts" / "cme.py"), str(path)


class SiteWork(Work):
    """A work folder whose commands run the copy's engine."""

    def __init__(self, path, script):
        super().__init__(path)
        self.script = script

    def run(self, *args, ok=True, input=None):
        r = run_script(self.script, args, cwd=self.path, input=input, process=self.process)
        if ok:
            assert r.returncode == 0, r.stderr + r.stdout
        return r

    def refused(self, *args):
        r = self.run(*args, ok=False)
        assert r.returncode != 0
        return json.loads(r.stdout)["error"]

    def played(self, today=DAY):
        """A round played, closed and published; what the close printed."""
        self.save_round(today, dict(ROUND, log_id=self.read_ledger()["next_id"]))
        out = self.close_round(today)
        self.publish()
        self.forget_job()
        return out

    def websites(self, record=None, today=DAY):
        extra = ("--result", json.dumps(record)) if record is not None else ()
        return self.run_json("--today", today, "websites", "--work", self.path, *extra)


def record(
    missing=(), no_answer=(), not_checked=(), proxy=True, listed=3, digest="sha256:0123456789abcdef"
):
    """A record as check_sites.py --json prints it."""
    return {
        "listed": listed,
        "allowed": listed - len(missing) - len(no_answer) - len(not_checked),
        "missing": list(missing),
        "no_answer": list(no_answer),
        "not_checked": list(not_checked),
        "proxy": proxy,
        "list": digest,
    }


@pytest.fixture
def site(tmp_path):
    script, path = plugin(tmp_path)
    w = SiteWork(tmp_path / "w", script)
    os.makedirs(w.path)
    w.init()
    w.list_path = path
    return w


# ---- the three states of `open`


def test_before_the_first_round_is_closed_nothing_is_said_of_websites(site):
    """The owner's decision of 2026-12-24 (#599): a new learner meets the setup after their first
    round. Asked for earlier it works, and `open` still says nothing before that round's close."""
    assert "websites" not in site.open(today=DAY)
    assert "websites" not in site.start(DAY)
    # asked for: the check answers, whatever the round count
    assert site.websites()["websites"] == {"state": "setup", "read": "websites_setup.md"}
    assert site.websites(record(missing=["beta-agency.eu"]))["websites"]["missing"]
    site.publish()
    site.forget_job()
    assert "websites" not in site.open(today=DAY)
    assert "websites" not in site.start(DAY)


# ---- the offer: once, in the close of the first round


def test_the_first_close_offers_the_setup_once_and_open_never_repeats_it(site):
    site.open(today=DAY)
    assert "websites_offer" not in site.save_round(DAY)
    out = site.close_round(DAY)
    line = out["websites_offer"]["line"]
    assert "3 medical websites" in line  # counted from the plugin's list
    assert "six or seven minutes" in line and "set up my websites" in line
    # the same close again, after a correction: the same line
    assert site.close_round(DAY)["websites_offer"] == out["websites_offer"]
    site.publish()
    site.forget_job()
    assert "websites" not in site.open(today="2026-12-18")
    assert "websites" not in site.start("2026-12-18")
    assert "websites_offer" not in site.played("2026-12-18")


def test_a_learner_with_rounds_behind_them_is_offered_it_at_their_next_close(site):
    site.played()
    path = site.p("store", "data", "state.json")
    with open(path, encoding="utf-8") as fh:
        st = json.load(fh)
    assert st["sessions"] and st.pop("websites_told")["offered"] is True  # as before this engine
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    assert "websites" not in site.open(today="2026-12-18")
    site.forget_job()
    assert "websites_offer" in site.played("2026-12-18")


@pytest.mark.parametrize("how", ["declined", "checked", "missing"])
def test_no_offer_to_a_learner_who_declined_or_has_begun(site, how):
    site.open(today=DAY)
    if how == "declined":
        site.run_json(
            "settings", "--work", site.path, "--config", json.dumps({"websites_reminder": False})
        )
    else:
        site.websites(record(missing=["beta-agency.eu"] if how == "missing" else []))
    site.publish()
    site.forget_job()
    assert "websites_offer" not in site.played()
    out = site.open(today="2026-12-18")
    # one site left out: named from here on; nothing else is said
    assert out.get("websites", {}).get("missing") == (
        ["beta-agency.eu"] if how == "missing" else None
    )


def test_declined_after_the_offer_the_same_close_run_again_does_not_repeat_it(site):
    site.open(today=DAY)
    site.save_round(DAY)
    assert "websites_offer" in site.close_round(DAY)
    site.run_json(
        "settings", "--work", site.path, "--config", json.dumps({"websites_reminder": False})
    )
    assert "websites_offer" not in site.close_round(DAY)


def test_the_offer_and_the_weekly_line_never_come_in_one_message(site):
    """The sites the account refused (#670) are named at a later close, not beside the offer."""
    refused = json.dumps(
        {"who": "checker", "tool": "shell", "host": "beta-agency.eu", "outcome": "not_allowed"}
    )
    site.open(today=DAY)
    site.save_round(DAY)
    site.write("network.jsonl", (refused + "\n") * 2)
    out = site.close_round(DAY)
    assert "websites_offer" in out and "network" not in out
    again = site.close_round(DAY)
    assert "websites_offer" in again and "network" not in again
    site.publish()
    site.forget_job()
    assert site.played("2026-12-18")["network"]["sites"] == ["beta-agency.eu"]


def test_the_close_turn_says_the_offer_last_and_how_to_take_the_answer(site, monkeypatch):
    turn = load_script("turn_599", "plugins/clinical-cme/skills/clinical-cme/scripts/turn.py")
    offer = {"line": "The offer."}
    out = {"files": [], "time_hint": "A hint.", "websites_offer": offer}
    monkeypatch.setattr(turn, "call", lambda *a, **k: (0, out))
    monkeypatch.setattr(turn, "publish", lambda *a: {"files": []})
    monkeypatch.setattr(turn, "ledger_flags", lambda *a: {"testing": False})
    monkeypatch.setattr(turn, "trimmed", dict)

    class E:
        read_times = staticmethod(lambda work: {"stamps": []})

    class Args:
        deck = at = None

    say = turn.closed(E, site.path, Args)["say"]
    assert say[-1]["line"] == "The offer."
    assert "websites_setup.md" in say[-1]["as"] and "websites_reminder" in say[-1]["as"]


def test_setup_does_not_offer_the_websites_and_the_time_is_the_measured_one():
    refs = os.path.join(SKILL, "references")
    texts = {}
    for name in ("onboarding.md", "websites_setup.md"):
        with open(os.path.join(refs, name), encoding="utf-8") as fh:
            texts[name] = fh.read()
    assert "websites_setup.md" not in texts["onboarding.md"]
    assert "six or seven minutes" in texts["websites_setup.md"].lower()
    assert "two or three minutes" not in texts["websites_setup.md"]
    # the number of entries in the words is the list's
    with open(os.path.join(SKILL, "..", "..", "README.md"), encoding="utf-8") as fh:
        readme = fh.read()
    n = len(cme.websites_entries())
    assert "add the %d entries" % n in " ".join(
        texts["websites_setup.md"].replace("> ", "").split()
    )
    assert "%d medical websites" % n in readme and "six or seven minutes" in readme


def test_checked_with_none_missing_and_the_list_unchanged_open_says_nothing(site):
    site.played()
    site.open(today=DAY)
    out = site.websites(record())
    assert out["stored"] == {"checked": DAY, "ok": True, "missing": []}
    assert out["websites"] is None
    site.publish()
    site.forget_job()
    assert "websites" not in site.open(today="2026-12-18")
    assert "websites" not in site.start("2026-12-18")
    stored = site.read_ledger()["config"]["websites"]
    assert stored["entries"] == ENTRIES and stored["passed"] == DAY and stored["ok"] is True
    assert stored["list"] == "sha256:0123456789abcdef"


def test_the_list_grown_since_open_says_changed_with_the_entries_added(site):
    site.played()
    site.open(today=DAY)
    site.websites(record())
    site.publish()
    site.forget_job()
    with open(site.list_path, "a", encoding="utf-8") as fh:
        fh.write("delta-registry.org\n.epsilon-index.net  # check: api.epsilon-index.net\n")
    out = site.open(today="2026-12-18")
    assert out["websites"] == {
        "state": "changed",
        "added": ["delta-registry.org", "*.epsilon-index.net"],
        "read": "websites_setup.md",
    }
    # an entry removed asks nothing of the learner
    with open(site.list_path, "w", encoding="utf-8") as fh:
        fh.write("www.alpha-society.org\nbeta-agency.eu\n")
    site.forget_job()
    assert "websites" not in site.open(today="2026-12-18")


def test_a_site_missing_keeps_setup_and_names_it_and_a_later_pass_clears_it(site):
    site.open(today=DAY)
    out = site.websites(record(missing=["beta-agency.eu"]))
    assert out["stored"] == {"checked": DAY, "ok": False, "missing": ["beta-agency.eu"]}
    assert out["websites"] == {
        "state": "setup",
        "read": "websites_setup.md",
        "missing": ["beta-agency.eu"],
    }
    assert site.websites(record())["websites"] is None
    # a pass, then a site removed from the account: setup again, the last pass's date kept
    out = site.websites(record(missing=["www.alpha-society.org"]), today="2026-12-20")
    assert out["websites"]["state"] == "setup"
    stored = site.websites()["stored"]
    assert stored["checked"] == "2026-12-20" and stored["passed"] == DAY and stored["ok"] is False


def test_an_entry_listed_twice_or_no_host_name_is_never_stored_or_added(site):
    """A list with an entry twice and a line that is no host name: the check names the latter
    "an entry that is no host name" (not checked); the engine accepts that record, stores only
    host names, and names an entry added since once."""
    site.played()
    with open(site.list_path, "a", encoding="utf-8") as fh:
        fh.write("not a host\nbeta-agency.eu\n")
    site.open(today=DAY)
    out = site.websites(record(not_checked=["an entry that is no host name"], listed=5))
    assert out["stored"]["ok"] is True and out["websites"] is None
    stored = site.read_json("publish", "data", "state.json")["config"]["websites"]
    assert stored["entries"] == ENTRIES + ["beta-agency.eu"] and stored["not_checked"] == []
    site.publish()
    site.forget_job()
    with open(site.list_path, "a", encoding="utf-8") as fh:
        fh.write("delta-registry.org\nalso not a host\ndelta-registry.org\n")
    added = site.open(today="2026-12-18")["websites"]["added"]
    assert added == ["delta-registry.org"]


def test_no_answer_is_not_missing(site):
    site.open(today=DAY)
    assert site.websites(record(no_answer=["beta-agency.eu"]))["stored"]["ok"] is True


# ---- what is refused, and when nothing is said


def test_declined_for_good_open_says_nothing_and_settings_guards_the_record(site):
    site.open(today=DAY)
    out = site.run_json(
        "settings", "--work", site.path, "--config", json.dumps({"websites_reminder": False})
    )
    assert out["prepared"]["kept"] is True
    site.publish()
    site.forget_job()
    assert "websites" not in site.open(today=DAY)
    assert site.websites()["reminder"] is False
    assert "true or false" in site.refused(
        "settings", "--work", site.path, "--config", '{"websites_reminder": "no"}'
    )
    assert "websites --result" in site.refused(
        "settings", "--work", site.path, "--config", '{"websites": {"ok": true}}'
    )


@pytest.mark.parametrize(
    "bad, why",
    [
        (dict(record(), listed=4, allowed=4), "run the check of this plugin again"),
        (record(missing=["www.elsewhere.org"]), "not on this plugin's list"),
        (record(proxy=False), "no proxy"),
        (dict(record(), list="abc"), "hash"),
        (dict(record(), listed=True, allowed=True), "whole number"),
        (dict(record(), allowed=1), "do not add up"),
        (dict(record(), missing="beta-agency.eu"), "list of host names"),
        ([], "JSON record"),
    ],
)
def test_a_record_not_of_this_list_is_refused_and_nothing_is_written(site, bad, why):
    site.open(today=DAY)
    err = site.refused("--today", DAY, "websites", "--work", site.path, "--result", json.dumps(bad))
    assert why in err
    assert not os.path.exists(site.pub("data", "state.json"))


def test_no_list_shipped_open_says_nothing_and_a_result_is_refused(tmp_path):
    script, _ = plugin(tmp_path, websites=None)
    w = SiteWork(tmp_path / "w", script)
    os.makedirs(w.path)
    w.init()
    assert "websites" not in w.open(today=DAY)
    assert w.websites()["list"] is False
    w.save_round(DAY)
    assert "websites_offer" not in w.close_round(DAY)
    assert "ships no list" in w.refused(
        "--today", DAY, "websites", "--work", w.path, "--result", json.dumps(record())
    )


def test_this_repository_ships_the_list_so_the_first_close_offers_the_setup(work):
    """#593 ships `allowed_websites.txt`: a learner who never ran the check is offered the setup
    once, with the number of entries of the list as it ships."""
    work.init()
    assert "websites" not in work.open(today=DAY)
    work.save_round(DAY)
    line = work.close_round(DAY)["websites_offer"]["line"]
    assert "%d medical websites" % len(cme.websites_entries()) in line


# ---- the record the check prints, through the engine


GATE_LISTED = """www.nice.org.uk
kdigo.org
*.biomedcentral.com  # check: bmcmedicine.biomedcentral.com
"""


def test_the_site_checks_own_record_is_stored_as_it_printed_it(tmp_path):
    """check_sites.py itself (beside a copy of the gate, made-up answers) prints the record that
    the engine of a plugin with the same list stores."""
    import test_check_sites

    check, _scripts = test_check_sites.plugin_copy(tmp_path / "check", websites=GATE_LISTED)
    out = io.StringIO()
    code = check.main(
        ["--json"],
        out,
        proxies={"https": "http://127.0.0.1:9"},
        asker=lambda url, timeout: check.MISSING if "kdigo" in url else check.ALLOWED,
    )
    printed = json.loads(out.getvalue())
    assert code == check.EXIT_MISSING and printed["missing"] == ["kdigo.org"]
    script, _ = plugin(tmp_path, websites=GATE_LISTED)
    w = SiteWork(tmp_path / "w", script)
    os.makedirs(w.path)
    w.init()
    w.open(today=DAY)
    assert w.websites(printed)["websites"]["missing"] == ["kdigo.org"]
    stored = w.read_json("publish", "data", "state.json")["config"]["websites"]
    assert stored["list"] == printed["list"]
    assert stored["entries"] == ["www.nice.org.uk", "kdigo.org", "*.biomedcentral.com"]


# ---- the stores: a folder and the page


def test_a_page_store_carries_the_record_in_the_ledger_and_keeps_the_prepared_round(site):
    site.run_json(
        "--today", DAY, "open", "--work", site.path, "--store", site.store(), "--version", "4"
    )
    before = site.read_ledger()["gen"]
    out = site.websites(record())
    names = [f["as"] for f in out["files"]]
    # a change that cannot alter a round: the content generation stays (prepared_round.md §8)
    st = site.read_json("publish", "data", "state.json")
    assert st["gen"] == before + 1 and st["content_gen"] == before
    assert names[-1] == "data/state.json" and "data/prepared.json" not in names
    assert site.read_json("publish", "data", "state.json")["config"]["websites"]["ok"] is True


# ---- older ledgers: never checked, not an error


@pytest.mark.parametrize("name", sorted(LEDGERS))
def test_an_older_ledger_reads_as_never_checked(name, tmp_path):
    with open(os.path.join(LEDGERS_DIR, name, "ledger.json"), encoding="utf-8") as fh:
        st = cme.make_current(json.load(fh))
    _never_checked(st, tmp_path)


@pytest.mark.parametrize("era", ["7_0", "newer"])
def test_an_era_ledger_reads_as_never_checked(era, tmp_path):
    with open(os.path.join(ERAS_DIR, era + ".json"), encoding="utf-8") as fh:
        st = cme.make_current(json.load(fh))
    _never_checked(st, tmp_path)


def _never_checked(st, tmp_path):
    assert st["config"]["websites"] is None and st["config"]["websites_reminder"] is True
    assert cme.shape_problems(st) == []
    path = tmp_path / "allowed_websites.txt"
    path.write_text(LIST, encoding="utf-8")
    assert cme.websites_status(st, str(path)) == {"state": "setup", "read": "websites_setup.md"}
    assert cme.websites_status(st, str(tmp_path / "none.txt")) is None


def test_the_engine_reads_the_entries_as_the_check_names_them(tmp_path):
    path = tmp_path / "list.txt"
    path.write_text(LIST + "Upper.Case.ORG\nnot a host\nlocalhost\n.dotted.org\n", encoding="utf-8")
    assert cme.websites_entries(str(path)) == ENTRIES + [
        "upper.case.org",
        None,
        None,
        "*.dotted.org",
    ]
    path.write_text("www.alpha-society.org\nfoo.123\n", encoding="utf-8")
    assert cme.websites_entries(str(path)) == ["www.alpha-society.org", None]
    path.write_bytes(b"\xff\xfe")
    assert cme.websites_entries(str(path)) is None
    # larger than the gate and the check read: no list, as the check refuses it
    path.write_bytes(b"a.org\n" * (cme.WEBSITES_LIST_MAX // 6 + 1))
    assert cme.websites_entries(str(path)) is None
