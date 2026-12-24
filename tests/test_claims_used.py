# SPDX-License-Identifier: MIT
"""Issues #803 and #804 (spec #793, decisions 8 and 9): the author searches the bank for a case's side problems. A
claim of another branch that the case cites is checked and shown like the item's own, with the
expert-opinion mark where it rests on a review; what was searched for is sealed with the round and
reaches the session document at the save, for the parts played only. The bank and its claims are
made up (sprockets in a round on widgets)."""

import json
import os

import pytest

from examples import cme
from test_claims_checks import checks, cited_round, read, write
from test_claims_plan import claims, learner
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


# ---------------------------------------------------------------- the examiner, while grading (#804)

GUIDE = "lib-1-00000000000000cc"
WHY = "asked whether gizmos may be used"
SOURCE = "Gizmo Quarterly, Gizmos explained, 2025, Section 4"


def gizmos():
    review = {"title": "Gizmos explained", "body": "Gizmo Quarterly", "year": 2025}
    fields = dict(source=review, tier=3, locator="Section 4", url="https://example.org/gizmo")
    return [
        say(SIDE, "Gizmos hum.", "corroborated", FAR, **fields),
        say(GUIDE, "Gizmos and bolts buzz.", "corroborated", FAR),
        say(UNUSED, "Gizmos rattle.", "contested", FAR),
    ]


def used(w, *pairs, ok=True):
    argv = ["claims-search", "--work", w.path]
    for pair in pairs:
        argv += ["--used", *pair]
    return json.loads(w.run(*argv, ok=ok).stdout)


@pytest.fixture
def graded(tmp_path):
    """A prepared round played up to its feedback, the bank here."""
    nxt = Next(tmp_path).setup(config={"claims_first": True})
    cited_round(nxt.p("next"))
    checks(nxt.p("next"))
    assert nxt.finish()[1]["stashed"] is True
    new_session(nxt)
    bundle(nxt, gizmos())
    return nxt


def test_a_claim_found_while_grading_carries_its_source_line_with_the_mark(graded):
    got = {c["id"]: c for c in search(graded, "gizmo")["searches"][0]["claims"]}
    assert got[SIDE]["source_line"] == "Expert opinion: %s — https://example.org/gizmo" % SOURCE
    assert "xpert opinion" not in got[GUIDE]["source_line"]
    assert got[GUIDE]["source_line"].endswith(" — " + got[GUIDE]["url"])


def test_what_was_found_and_used_while_grading_and_why_is_in_the_record_with_the_time(graded):
    line = {c["id"]: c for c in search(graded, "gizmo")["searches"][0]["claims"]}[SIDE]
    out = used(graded, (SIDE, "first thought"))
    assert out["used"] == [{"id": SIDE, "source_line": line["source_line"]}]
    used(graded, (SIDE, WHY))  # noted again: as last said
    r, out = save(graded)
    live = session(graded, out)["claims_used"]["live"]
    assert live["used"] == [{"id": SIDE, "why": WHY, "source_line": line["source_line"]}]
    assert [s["find"] for s in live["searches"]] == ["gizmo"] and live["ms"] >= 0
    assert set(live["searches"][0]["ids"]) == {SIDE, GUIDE, UNUSED}
    # the feedback of `save` here names no source: said, never which
    assert "1 claim(s) used while grading" in r.stdout and SIDE not in r.stdout


def test_a_claim_that_may_not_be_used_or_was_not_found_is_not_noted(graded):
    search(graded, "gizmo")
    for cid, why, said in (
        (UNUSED, WHY, "may not be used"),
        ("lib-1-00000000000000dd", WHY, "no search"),
        (SIDE, " ", "say why"),
        (SIDE, "x" * 201, "say why"),
    ):
        assert said in used(graded, (SIDE, WHY), (cid, why), ok=False)["error"]
    assert '"used"' not in read(graded.path, "claims_searches.jsonl")  # none of a refused call


@pytest.mark.parametrize(
    "sent, lost",
    [
        ("Why. Source: Expert opinion: %s — https://example.org/gizmo" % SOURCE, 0),
        ("Why. Source: %s — https://example.org/gizmo" % SOURCE, 1),
        ("Expert opinion: Gizmo Quarterly", 1),
    ],
)
def test_the_save_says_when_a_used_claims_source_or_mark_was_left_out(sent, lost):
    line = "Expert opinion: %s — https://example.org/gizmo" % SOURCE
    live = {"used": [{"id": SIDE, "why": WHY, "source_line": line}]}
    assert cme.unnamed_sources(live, sent) == lost


def test_a_search_while_grading_says_nothing_of_the_sealed_round(tmp_path):
    """The case still sealed cites a claim: a search on the questions gives it as it would to
    anyone, whether or not a round holds it, and leaves the sealed files as they were."""
    nxt, _ = side_round(tmp_path)
    new_session(nxt)
    bundle(nxt, [say(SIDE, "Sprockets are oiled.", point=FAR), say(UNUSED, "Sprockets hum.")])
    before = {n: read(nxt.path, n) for n in ("round_claims.json", "sealed_case.md")}
    held = search(nxt, "sprocket")
    assert before == {n: read(nxt.path, n) for n in before}
    os.remove(nxt.p("round_claims.json"))
    assert search(nxt, "sprocket") == held


def test_the_next_round_starts_without_the_searches_of_the_last(graded):
    search(graded, "gizmo")
    save(graded)
    graded.publish()
    graded.start("2026-11-05")
    assert not os.path.exists(graded.p("claims_searches.jsonl"))


def test_a_search_for_a_dispute_joins_the_record_at_the_close(graded):
    save(graded)
    search(graded, "gizmo")
    used(graded, (GUIDE, "a dispute"))
    graded.write("B.md", "## Reflection\n\nSolid.\n")
    argv = ["--today", "2026-11-03", "close", "--work", graded.path, "--reflection"]
    out = json.loads(graded.run(*argv, '{"comfort": 4}', "--at", "2026-11-03T08:40:00Z").stdout)
    assert [c["id"] for c in session(graded, out)["claims_used"]["live"]["used"]] == [GUIDE]


@pytest.mark.parametrize("line", ["{", "[]", '{"used": "x"}', '{"at": "x"}'])
def test_a_damaged_line_of_the_searches_stops_no_save(graded, line):
    write(graded.path, "claims_searches.jsonl", line + "\n")
    r, out = save(graded)
    assert out["ok"] is True and "claims_used" not in session(graded, out)


def test_the_bank_is_fetched_for_grading_from_the_learners_own_place(tmp_path):
    """Before the answers are in: their own repository, never the public bank in its place; a bank
    on the page is searched as it is here, so there is nothing to fetch."""
    for n, (config, want) in enumerate(
        (
            ({}, "clinical-cme-claims/bundle"),
            ({"claims_bank": "someone/own-bank"}, "someone/own-bank"),
            ({"claims_bank": "page"}, None),
        )
    ):
        (tmp_path / str(n)).mkdir()
        w = learner(tmp_path / str(n))
        st = w.read_ledger()
        st["config"].update(config)
        info = w.read_json("work.json")
        with open(cme.current_ledger(w.path, info)[1], "w", encoding="utf-8") as fh:
            json.dump(st, fh)
        run = cme.bank_fetch_line(w.path)
        assert run is None if want is None else want in run
        assert not run or want in (None, "clinical-cme-claims/bundle") or "curl" not in run
