# SPDX-License-Identifier: MIT
"""Issue #801 (ADR 0045): the benchmark of the search over the claims bank (`maintain.py
search-eval`), on a made-up bank; and the shipped cases' form."""

import json
import re

from conftest import MAINTAIN, load_script, run_script
from examples import cme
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


def test_the_shipped_limiting_cases_are_in_form_and_have_a_floor_of_their_own():
    """Issue #937: actions a round may ask for, with what a claim that limits each says."""
    cases, floor = se.read_limits()
    assert 25 <= len(cases) <= 60
    assert 0 < floor["first"] <= floor["listed"] <= len(cases)
    blueprint = cme.cached_json(cme.DEFAULT_BLUEPRINT_PATH)
    for c in cases:
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", c["id"]) and len(c["demand"].split()) <= 12
        assert cme.limit_case(c["subtopic"], blueprint), c["id"]
        assert len(c["holds"]) > 1  # the words that limit are asked of every case
    # the case behind the ticket: a test in a patient whose heart failure is evident
    assert sum(c["subtopic"] == "CARD-02a" for c in cases) >= 4


def run(tmp_path, rows, floor, limits=()):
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
    if limits:
        doc.update(limits=list(limits), limiting="not|avoid")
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


def test_the_limiting_cases_are_counted_apart_against_their_own_floor(tmp_path):
    rows = [
        say("a1", "A jammed widget is freed by hand."),
        say("b1", "A cog is not needed at night.", point="CARD-02b"),
        say("b2", "A cog is counted in the morning.", point="CARD-02b"),
        say("b3", "Avoid widgets in the rain.", point="CARD-02b"),
    ]
    limits = [
        {"id": x, "demand": d, "subtopic": "CARD-02a", "what": "made up", "holds": [h]}
        for x, d, h in (
            ("cog", "Count the cog", "cog"),
            ("wid", "Give a widget", "gadget"),
            ("lamp", "Light a lamp", "lamp"),
        )
    ]
    limits[1]["holds"] = ["rain"]
    floor = {"first": 1, "listed": 1, "limits": {"first": 2, "listed": 2}}
    code, out = run(tmp_path, rows, floor, limits)
    assert code == 0 and "limits" not in str(out.get("short"))
    found = out["limits"]
    assert (found["cases"], found["first"], found["listed"], found["good"]) == (3, 2, 2, 2)
    assert found["none_held"] == ["lamp"] and found["not_listed"] == []
    assert (out["cases"], out["first"]) == (4, 2)  # the searches by words are counted as before
    code, out = run(tmp_path, rows, dict(floor, limits={"first": 3, "listed": 2}), limits)
    assert code == 1 and out["ok"] is False and out["short"] == ["limits first 2 < 3"]
