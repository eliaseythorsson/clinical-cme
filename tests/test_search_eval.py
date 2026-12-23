# SPDX-License-Identifier: MIT
"""Issue #801 (ADR 0042): the benchmark of the search over the claims bank (`maintain.py
search-eval`), on a made-up bank; and the shipped cases' form."""

import json
import re

from conftest import MAINTAIN, load_script, run_script
from test_claims_search import SUBJECTS, pack, say

se = load_script("search_eval")


def test_the_shipped_cases_are_in_form():
    cases, floor = se.read_cases()
    assert 25 <= len(cases) <= 60
    assert 0 < floor["first"] <= floor["listed"] <= len(cases)
    for c in cases:
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", c["id"]) and len(c["find"].split()) <= 6
    with open(se.CASES, encoding="utf-8") as f:
        text = f.read()
    assert not re.search(r"\bS00\d\d\b|\b(?:lib|rnd)-", text)  # no round, no claim id


def run(tmp_path, rows, floor):
    bundle = tmp_path / "claims.jsonl.gz"
    bundle.write_bytes(pack(rows))
    subjects = tmp_path / "subjects.json"
    subjects.write_text(json.dumps({"v": 1, "subjects": SUBJECTS}), encoding="utf-8")
    cases = [
        {"id": "jam", "find": "widget jam", "what": "made up", "holds": ["widget", "free"]},
        {"id": "cog", "find": "sprocket repletion", "what": "made up", "holds": ["cog|sprocket"]},
        {"id": "far", "find": "lamp", "what": "made up", "holds": ["bolt"]},
        {"id": "none", "find": "lamp", "what": "made up", "holds": ["lantern"]},
    ]
    doc = {"v": 1, "kind": "claims_search_cases", "floor": floor, "cases": cases}
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    argv = ["search-eval", "--bundle", str(bundle), "--cases", str(path)]
    r = run_script(MAINTAIN, argv + ["--subjects", str(subjects)])
    return r.returncode, json.loads(r.stdout)


def test_the_cases_that_fall_short_are_named_and_a_count_under_the_floor_fails(tmp_path):
    rows = [
        say("a1", "A jammed widget is a nuisance.", "corroborated"),
        say("a2", "A jammed widget is freed by hand."),
        say("a3", "Supplement the cog."),
        say("a4", "Bolts hold."),
    ]
    code, out = run(tmp_path, rows, {"first": 1, "listed": 2})
    assert code == 0 and out["ok"] is True and out["claims"] == 4
    assert (out["cases"], out["first"], out["listed"], out["good"]) == (4, 1, 2, 2)
    assert out["not_first"] == ["jam", "far"] and out["not_listed"] == ["far"]
    assert out["none_held"] == ["none"]
    code, out = run(tmp_path, rows, {"first": 2, "listed": 2})
    assert code == 1 and out["short"] == ["first 1 < 2"]
