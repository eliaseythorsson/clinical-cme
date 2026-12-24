# SPDX-License-Identifier: MIT
"""Issue #803 (spec #793, decision 8): the author searches the bank for a case's side problems. A
claim of another branch that the case cites is checked and shown like the item's own, with the
expert-opinion mark where it rests on a review; what was searched for is sealed with the round and
reaches the session document at the save, for the parts played only. The bank and its claims are
made up (sprockets in a round on widgets)."""

import json
import os

import pytest

from examples import cme
from test_claims_checks import checks, cited_round, read, write
from test_claims_plan import claims
from test_claims_search import bundle, ids, say, search
from test_claims_submit import new_session, save
from test_finish_prepare import Next
from test_forms import fill
from test_prepared_feedback import draft

FAR = "RENAL-01a"  # a sub-topic of another domain than the case's
SIDE = "lib-1-00000000000000aa"
UNUSED = "lib-1-00000000000000bb"
MARK = "Expert opinion: Sprocket Quarterly, Sprockets explained, 2025"


def side_round(tmp_path):
    """A round prepared claims first whose case has a side problem, sprockets:
    searched for, one claim of the two found cited in the case's kit. Returns (learner, what
    finish-prepare said)."""
    nxt = Next(tmp_path).setup(config={"claims_first": True})
    folder = nxt.p("next")
    claims(nxt)
    claims(nxt, "--fetched")
    review = {"title": "Sprockets explained", "body": "Sprocket Quarterly", "year": 2025}
    bundle(
        nxt,
        [
            say(SIDE, "Sprockets are oiled yearly.", "contested", FAR, tier=3, source=review),
            say(UNUSED, "Sprockets are painted.", point=FAR),
        ],
    )
    items = nxt.read_json("next", "plan.json")["items"]
    case = [i["slot"] for i in items].index("case") + 1
    assert not any(str(i.get("topic")).startswith("RENAL") for i in items)
    assert set(ids(search(nxt, "sprocket", "ratchet", item=case))) == {SIDE, UNUSED}
    search(nxt, "sprocket", item=case)  # once more: counted once
    cited_round(folder)
    kit = read(folder, "kit_case.md")
    write(folder, "kit_case.md", kit.replace("[cc1]", "[cc1, %s]" % SIDE))
    checks(folder)
    with open(os.path.join(folder, "claims_verdicts_case.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"id": SIDE, "verdict": "confirmed"}) + "\n")
    r, out = nxt.finish()
    assert out["stashed"] is True, out
    return nxt, r.stdout if hasattr(r, "stdout") else json.dumps(out)


def session(nxt, out):
    path = next(f["path"] for f in out["files"] if "/sessions/" in f["as"])
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def test_a_claim_of_another_domain_is_shown_in_the_cases_feedback_as_expert_opinion(tmp_path):
    nxt, _ = side_round(tmp_path)
    new_session(nxt)
    evidence = read(nxt.path, "evidence_case.md")
    assert SIDE in evidence and MARK in evidence
    for part in ("questions", "case", "final"):
        nxt.run("answer", "--work", nxt.path, "--part", part, "--text", "I would oil it")
    nxt.write("round.json", fill(nxt.read_json("round.json")))
    given = draft(nxt, "case")
    blocks = cme.parse_blocks(read(nxt.path, given["file"]), given["file"])[0]
    assert MARK in blocks["case model"] and SIDE not in blocks["case model"]
    _, out = save(nxt)
    assert session(nxt, out)["claims_used"] == {
        "other_branches": 1,
        "side_searches": [{"find": "sprocket", "found": 2}, {"find": "ratchet", "found": 0}],
    }


def test_nothing_of_the_side_problems_shows_before_the_save(tmp_path):
    nxt, said = side_round(tmp_path)
    started = json.dumps(new_session(nxt))
    for text in (said, started):
        assert "sprocket" not in text.lower() and "ratchet" not in text and SIDE not in text
    assert "ratchet" not in json.dumps(nxt.read_ledger())
    page = nxt.p("store", "data", "page.json")
    assert not os.path.isfile(page) or "ratchet" not in read(nxt.p("store", "data"), "page.json")


def test_a_case_set_aside_keeps_its_side_problems_sealed(tmp_path):
    nxt, _ = side_round(tmp_path)
    new_session(nxt)
    r, out = save(nxt, parts=("questions",))
    assert "claims_used" not in session(nxt, out)
    published = "".join(read(*os.path.split(f["path"])) for f in out["files"])
    assert "ratchet" not in r.stdout + published


@pytest.mark.parametrize(
    "damage", ['{"v": 1', '{"v": 1, "key": "x", "parts": {"sealed_case.md": 3}}']
)
def test_a_damaged_file_stops_no_save(tmp_path, damage):
    nxt, _ = side_round(tmp_path)
    new_session(nxt)
    write(nxt.path, "round_claims.json", damage)
    _, out = save(nxt)
    assert "claims_used" not in session(nxt, out)
