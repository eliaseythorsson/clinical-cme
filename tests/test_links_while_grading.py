# SPDX-License-Identifier: MIT
"""Issues #942 and #938 together (spec #936): the grading form shows what a link says limits an element, also a
claim with no limiting word of its own, and a dispute may rest on a claim that the form alone has shown. The
round is the made-up twin of S0057 (tests/twin.py), played by the commands."""

import json
import os

from examples import cme
from test_claims_search import in_a_repository
from test_limits_while_grading import PLAYED, answer, elements, grade, run, save
from test_limits_while_grading import stashed as stashed  # a fixture
from test_limits_while_grading import w as w  # a fixture
from test_links_offered import bank_of, link
from twin import LISTED, MEASURED, NOT_FOLLOWED, NOT_NEEDED, twin_claims

PLAIN = "lib-1-00000000000000d9"


def shown(w, n=MEASURED):
    return {c["id"]: c for c in elements(w)[n - 1].get("limits") or []}


def test_the_form_shows_a_claim_that_is_there_only_because_it_limits_another(w):
    rows = twin_claims()
    rows.append(
        dict(rows[1], id=PLAIN, statement="Velkaritis is plain from its rash and the wrists.")
    )
    known = {c["id"]: c for c in rows}
    bank_of(w, [link(PLAIN, NOT_NEEDED, known, subjects=None)], rows)
    answer(w, "questions", "case", "final")
    got = shown(w)
    assert list(got)[0] == PLAIN and NOT_NEEDED in got
    assert got[PLAIN]["linked"]["limits"] == [NOT_NEEDED]
    assert "near" not in got[PLAIN] and got[PLAIN]["claim"] == known[PLAIN]["statement"]


def test_a_dispute_rests_on_a_claim_that_the_grading_form_alone_has_shown(w):
    bank_of(w, [])
    answer(w, "questions", "case", "final")
    assert NOT_NEEDED in shown(w)
    grade(w, {MEASURED: {"mark": "met", "quote": "A plain velkaritis."}})
    save(w)
    change = {"item": "case", "topic": "CARD-01", "from": 4, "to": 5, "outcome": "learner_right"}
    change.update(fault="demand", demand="Give furosemide", limited_by=NOT_NEEDED)
    w.write("B.md", "## Reflection\n\nSolid.\n")
    out = run(
        w,
        *("close", "--work", w.path, "--at", PLAYED + "T10:00:00Z"),
        *("--reflection", json.dumps({"comfort": 4, "grade_changes": [change]})),
    )
    assert not [x for x in out.get("warnings") or [] if "no link is kept" in x], out
    folder = w.p("publish", "data", "claims")
    (name,) = [x for x in os.listdir(folder) if x.startswith("link-")]
    (made,) = json.loads(cme.read_text(os.path.join(folder, name)))["links"]
    said = {c["id"]: c for c in twin_claims()}[NOT_NEEDED]
    assert (made["claim"], made["point"]) == (NOT_NEEDED, said["point"])
    assert made["words"] == {"claim": cme.claim_exact(said)}


def test_a_search_while_grading_prints_no_digest(w):
    bank_of(w, [link(NOT_FOLLOWED)])
    with in_a_repository(w):
        argv = ["claims-search", "--work", w.path, "--subjects", w.p("subjects.json")]
        out = json.loads(w.run(*argv, "--find", "work-up of a suspected velkaritis").stdout)
    rows = out["searches"][0]["claims"]
    assert LISTED in [c["id"] for c in rows] and not [c for c in rows if "words" in c]
