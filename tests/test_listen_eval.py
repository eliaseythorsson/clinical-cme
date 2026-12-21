# SPDX-License-Identifier: MIT
"""Issue #751: the listening benchmark (`maintain.py listen-eval`). Thirty points that rounds
taught, each a focus with the episodes worth giving for it named by their titles; the tool
matches them against an episode index as a round does and counts how many get a good episode
first, and how many get one at all. The weekly index job runs it on every build."""

import json
import os
import re

import pytest

from conftest import ROOT, load_script
from examples import cme, maintain
from test_listen_match import E_751, SHOWS_751, case, index, write_index

le = load_script("listen_eval")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "episode-index.yml")


def test_the_shipped_cases_are_in_form():
    cases = le.read_cases()
    assert len(cases) == 30 and len({c["id"] for c in cases}) == 30
    for c in cases:
        assert 1 <= len(c["core"]) <= 4 and len(c["points"]) <= 4 and len(c["what"]) > 20, c["id"]
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", c["id"])
    # the owner's three of S0052 (issue #751), by the episodes he named
    by_id = {c["id"]: c for c in cases}
    assert le.good_episode(by_id["transfusion-mi"], E_751[12][3])  # Core IM #161, the MINT trial
    assert not le.good_episode(by_id["transfusion-mi"], E_751[11][3])  # the news digest
    assert le.good_episode(by_id["checkpoint-myocarditis"], E_751[9][3])  # The Curbsiders #545
    assert not le.good_episode(by_id["checkpoint-myocarditis"], E_751[7][3])  # "Unmasking Myositis"
    assert le.good_episode(by_id["sickle-pain"], E_751[1][3])  # The Curbsiders #422
    assert not le.good_episode(by_id["sickle-pain"], E_751[0][3])  # "Opioid Misuse"
    # a title that `good` finds and `not` rules out: the digest that names the disease
    assert re.search(by_id["sickle-pain"]["good"], E_751[6][3], re.I)
    assert not le.good_episode(by_id["sickle-pain"], E_751[6][3])
    # nothing of a learner in it: a focus and titles only
    with open(le.CASES, encoding="utf-8") as f:
        text = f.read()
    assert not re.search(r"\bS00\d\d\b|mastery|verdict", text)


def test_the_owners_three_get_a_good_episode_first_on_the_episodes_of_issue_751():
    header, rows = index(E_751, SHOWS_751, "2026-12-21")
    header["shows"][5]["kind"] = "digest"  # JAMA Editors' Summary
    cases = [
        c
        for c in le.read_cases()
        if c["id"] in ("sickle-pain", "checkpoint-myocarditis", "transfusion-mi")
    ]
    got = le.evaluate(cme, cme.Episodes(header, rows), cases)
    assert got == {"cases": 3, "first": 3, "listed": 3, "not_first": [], "not_listed": []}


def test_a_case_that_falls_short_is_named_and_a_count_under_its_least_fails(tmp_path, capsys):
    path = tmp_path / "episodes.jsonl.gz"
    write_index(str(path), *index())
    cases = tmp_path / "cases.json"

    def a_case(cid, core, good):
        return {
            "id": cid,
            "what": "a point",
            "core": core,
            "points": [],
            "broad": [],
            "good": good,
            "not": None,
        }

    doc = {
        "kind": "listening_cases",
        "cases": [
            a_case("first", ["cauda equina"], "^Cauda equina syndrome$"),
            a_case("listed", ["cauda equina"], "Low Back Pain"),
            a_case("neither", ["cauda equina"], "no such title"),
            a_case("nothing-listed", ["zzz"], "anything"),
        ],
    }
    cases.write_text(json.dumps(doc), encoding="utf-8")
    args = ["listen-eval", "--index", str(path), "--cases", str(cases)]
    assert maintain.main(args) == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert (out["cases"], out["first"], out["listed"]) == (4, 1, 2) and out["ok"] is True
    assert out["not_first"] == ["listed", "neither", "nothing-listed"]
    assert out["not_listed"] == ["neither", "nothing-listed"]
    assert out["index"] == {"source": "index", "built": "2026-12-07", "episodes": 14}
    assert maintain.main(args + ["--min-first", "1", "--min-listed", "2"]) == 0
    capsys.readouterr()
    assert maintain.main(args + ["--min-first", "2", "--min-listed", "3"]) == 1
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["ok"] is False and out["short"] == ["first 1 < 2", "listed 2 < 3"]
    for bad in (
        {"kind": "other", "cases": []},
        {"kind": "listening_cases", "cases": [dict(doc["cases"][0], extra=1)]},
        {"kind": "listening_cases", "cases": doc["cases"][:1] * 2},
        {"kind": "listening_cases", "cases": [dict(doc["cases"][0], core=[])]},
        {"kind": "listening_cases", "cases": [dict(doc["cases"][0], good="(")]},
    ):
        cases.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises((ValueError, re.error)):
            le.read_cases(str(cases))


def test_a_learners_verdicts_against_an_index(tmp_path, capsys):
    path = tmp_path / "episodes.jsonl.gz"
    write_index(str(path), *index())
    syphilis = "What Clinicians Should Know About Syphilis"
    ledger = tmp_path / "state.json"
    given = [
        case("JAMA Clinical Reviews", syphilis, verdict="good"),
        case("Febrile", "104: StAR: Neurosyphilis", verdict="wrong", n=2),
        case("Febrile", "not judged yet", n=3),
    ]
    ledger.write_text(json.dumps({"listening": {"cases": given}}), encoding="utf-8")
    assert maintain.main(["listen-eval", "--index", str(path), "--ledger", str(ledger)]) == 0
    printed = capsys.readouterr().out
    out = json.loads(printed.strip().splitlines()[-1])
    assert (out["given"], out["judged"], out["bar"]) == (3, 2, None)
    assert out["standing"] == {"jama clinical reviews": 1.038, "febrile": 0.912}
    assert out["replay"]["good_first"] == 1 and out["replay"]["poor_first"] == 0
    assert syphilis not in printed and "pod.link" not in printed  # counts and shows only


def test_the_weekly_job_keeps_the_earlier_build_and_runs_the_benchmark():
    with open(WORKFLOW, encoding="utf-8") as f:
        job = f.read()
    assert "--previous previous.jsonl.gz" in job and "episode-index/episodes.jsonl.gz" in job
    run = job[job.index("maintain.py listen-eval --index out/episodes.jsonl.gz") :]
    run = run[: run.index("tee out/listen_eval.json")]
    least = dict(re.findall(r"--(min-first|min-listed) (\d+)", run))
    assert "github.event_name != 'pull_request'" in run  # a short build only reports
    # under what the benchmark gave when it was written (28 first, 30 listed of 30), with room
    # for a week's drift in the feeds: a real loss still fails the build
    assert 20 <= int(least["min-first"]) <= 26 and 26 <= int(least["min-listed"]) <= 29
    assert "listen_eval.json" in job and "listen_eval.py" in job and "listen_cases.json" in job
