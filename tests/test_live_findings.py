# SPDX-License-Identifier: MIT
"""Issues #713 and #719: what the examiner read on a page while grading, and the claims a dispute
put in doubt, reach the claims bank through the close's own submission. Only a fact from a page
actually read goes in; a finding on a bank claim the round held is a reading of it; every other
finding is an `exm-` candidate, which the bank checks before it becomes a claim; a dispute
settled learner_right or both_defensible on a bank claim lists the claim as `disputed` (its id
and the outcome only). Nothing of the learner leaves the work folder. Plus the one line inviting
a challenge where a key rests on the weakest evidence (#719 part 2), and the order of a dispute's
re-check (part 1). Claim text is synthetic: widgets, never guideline text."""

import json
import os

import pytest

from examples import cme
from test_claims_submit import (
    BANK_C,
    BANK_Q,
    BANK_Q2,
    INBOX,
    PLAYED_DAY,
    new_session,
    prepared,
    save,
    with_claims,
)
from test_claims_submit import submission as save_submission
from test_turn import ANSWERS as TURN_ANSWERS
from test_turn import FEEDBACK as TURN_FEEDBACK
from test_turn import Turns, at, fill, prepared_store

POINT = "RHEUM-01b#1"
LEARNER = "my registrar said otherwise"  # what prompted a finding: never sent


def finding(n, **fields):
    f = {
        "read": True,
        "statement": "Widgets of kind %d are oiled before tuning." % n,
        "url": "https://widgets.example.org/handbook/%d" % n,
        "source": {"title": "Widget handbook", "body": "Widget society", "year": 2025},
        "locator": "Section %d" % n,
        "anchor": "oil the widget first",
        "kind": "recommendation",
        "tier": 1,
        "point": POINT,
        "prompted": LEARNER,
    }
    f.update(fields)
    return f


def played(tmp_path, **config):
    """A claims-first round prepared, played and saved, with the inbox set."""
    (tmp_path / "w").mkdir()
    nxt, _ = prepared(tmp_path / "w", **config)
    new_session(nxt)
    save(nxt)
    return nxt


def close(nxt, findings=None, grade_changes=(), ok=True):
    if findings is not None:
        nxt.write(cme.LIVE_FINDINGS_FILE, {"findings": findings})
    refl = {"comfort": 4, "grade_changes": list(grade_changes)}
    nxt.write("B.md", "## Reflection\n\nSolid on widgets.\n")
    r = nxt.run(
        "--today",
        PLAYED_DAY,
        "close",
        "--work",
        nxt.path,
        "--reflection",
        json.dumps(refl),
        "--at",
        "2026-11-03T08:40:00Z",
        ok=ok,
    )
    return json.loads(r.stdout), r.stdout


def close_doc(nxt):
    path = nxt.p(cme.CLAIMS_CLOSE_FILE)
    if not os.path.isfile(path):
        return None, ""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    return json.loads(text), text


# ---------------------------------------------------------------- the close's submission


def test_the_close_sends_read_findings_as_candidates_and_readings_and_disputed_claims(tmp_path):
    nxt = played(tmp_path)
    saved, _ = save_submission(nxt)
    already = {r["claim"] for r in saved["readings"]}
    assert BANK_Q in already  # the questions' checker read it: the round reads it once
    # as if the case's checker had not reached its bank claim: the examiner's reading is the round's
    saved["readings"] = [r for r in saved["readings"] if r["claim"] != BANK_C]
    nxt.write(cme.CLAIMS_SUBMISSION_FILE, saved)
    out, stdout = close(
        nxt,
        [
            finding(1),  # a new fact, read on its page: a candidate
            finding(2, read=False),  # a snippet or a refused fetch: left out
            finding(3, claim=BANK_C, verdict="agree"),  # a bank claim the case held: a reading
            finding(4, claim=BANK_Q, verdict="disagree"),  # read already in the save's document
            finding(5, claim="lib-1-00000000000000ff", verdict="agree"),  # not this round's
            finding(6, kind="rumour"),  # out of the bank's form
            finding(1),  # the same fact twice: once
        ],
        grade_changes=[
            {
                "item": "Q1",
                "topic": "RHEUM-01",
                "from": 2,
                "to": 4,
                "outcome": "learner_right",
                "claim": BANK_Q2,
            },
            {
                "item": "Q2",
                "topic": "RHEUM-01",
                "from": 3,
                "to": 3,
                "outcome": "upheld",
                "claim": BANK_Q,
            },
            {"item": "Q3", "topic": "RHEUM-01", "from": 2, "to": 3, "outcome": "both_defensible"},
        ],
    )
    doc, text = close_doc(nxt)
    assert doc is not None, out
    rnd = saved["round"]
    assert doc["round"] == rnd and doc["claims"] == []
    assert doc["checksum"] == cme.submission_checksum(doc)
    assert [f["id"] for f in doc["findings"]] == [doc["findings"][0]["id"]]
    f = doc["findings"][0]
    assert f["id"].startswith("exm-") and f["round"] == rnd and f["date"] == PLAYED_DAY
    assert not cme.claim_finding_problems(f, points=cme.checks_bank_points())
    assert [(r["claim"], r["verdict"]) for r in doc["readings"]] == [(BANK_C, "agree")]
    assert doc["disputed"] == [
        {
            "claim": BANK_Q2,
            "point": POINT,
            "round": rnd,
            "date": PLAYED_DAY,
            "outcome": "learner_right",
        }
    ]
    # the learner's words and what prompted a finding never leave the work folder
    assert LEARNER not in text and "prompted" not in text and "read" not in doc["findings"][0]
    assert "anchor" not in doc["findings"][0] and finding(1)["anchor"] not in text  # never sent
    sub = out["submit"]
    assert sub["file"] == nxt.p(cme.CLAIMS_CLOSE_FILE) and sub["inbox"] == INBOX
    assert (sub["findings"], sub["readings"], sub["disputed"]) == (1, 1, 1)
    assert sub["left_out"] == {
        "not_read": 1,
        "read_already": 1,
        "not_this_rounds": 1,
        "out_of_form": 1,
    }
    assert "oiled" not in stdout  # counts and ids only
    assert sub["path"].endswith("/" + sub["id"])  # its own document, beside the save's
    assert doc["created"] != saved["created"]


def test_a_disagreeing_finding_says_what_was_read_and_a_rounds_own_claim_is_no_reading(tmp_path):
    nxt = played(tmp_path)
    saved, _ = save_submission(nxt)
    saved["readings"] = [r for r in saved["readings"] if r["claim"] != BANK_C]
    nxt.write(cme.CLAIMS_SUBMISSION_FILE, saved)
    own = saved["claims"][0]["id"]  # written by this round's author: not a bank claim it held
    held = nxt.read_json(cme.ROUND_CLAIMS_FILE)
    assert all(own not in (part.get("held") or {}) for part in held["parts"].values())
    out, _ = close(
        nxt,
        [
            finding(3, claim=BANK_C, verdict="disagree"),
            finding(4, claim=own, verdict="agree"),
        ],
    )
    doc, _ = close_doc(nxt)
    (reading,) = doc["readings"]
    assert reading["verdict"] == "disagree" and reading["says"] == finding(3)["statement"]
    assert out["submit"]["left_out"] == {"not_this_rounds": 1}


def test_a_close_run_again_writes_the_same_document(tmp_path):
    nxt = played(tmp_path)
    close(nxt, [finding(1)])
    first, _ = close_doc(nxt)
    close(nxt, [finding(1)])
    again, _ = close_doc(nxt)
    assert first == again


def test_a_late_reflection_sends_nothing_from_this_folder(tmp_path):
    nxt = played(tmp_path)
    info = nxt.read_json("work.json")
    info["saved"]["session"] = "S9999"  # the folder's saved round is another session's
    nxt.write("work.json", info)
    out, _ = close(nxt, [finding(1)], ok=False)
    assert "submit" not in out and close_doc(nxt)[0] is None


@pytest.mark.parametrize("inbox", [None, ""])
def test_without_an_inbox_the_close_sends_nothing(tmp_path, inbox):
    nxt = played(tmp_path)
    st = nxt.read_json("publish", "data", "state.json")
    st["config"]["claims_inbox"] = inbox
    nxt.write(os.path.join("publish", "data", "state.json"), st)
    out, _ = close(nxt, [finding(1)])
    assert "submit" not in out and close_doc(nxt)[0] is None


def test_nothing_read_and_no_disputed_claim_sends_nothing(tmp_path):
    nxt = played(tmp_path)
    out, _ = close(
        nxt,
        [finding(1, read=False)],
        grade_changes=[
            {
                "item": "Q1",
                "topic": "RHEUM-01",
                "from": 2,
                "to": 2,
                "outcome": "upheld",
                "claim": BANK_Q2,
            }
        ],
    )
    assert "submit" not in out and close_doc(nxt)[0] is None


def test_a_damaged_findings_file_never_stops_the_close(tmp_path):
    nxt = played(tmp_path)
    with open(nxt.p(cme.LIVE_FINDINGS_FILE), "w", encoding="utf-8") as fh:
        fh.write("{not json")
    out, _ = close(nxt)
    assert out.get("ok") is not False and "submit" not in out


def test_a_new_round_drops_the_last_rounds_findings(tmp_path):
    nxt = played(tmp_path)
    close(nxt, [finding(1)])
    assert os.path.isfile(nxt.p(cme.CLAIMS_CLOSE_FILE))
    cme.drop_round_claims(nxt.path)
    assert not os.path.exists(nxt.p(cme.CLAIMS_CLOSE_FILE))
    assert not os.path.exists(nxt.p(cme.LIVE_FINDINGS_FILE))


# ---------------------------------------------------------------- the format and the checksum


def test_a_finding_keeps_the_claim_format_and_its_prefix():
    f = {k: v for k, v in finding(1).items() if k not in ("read", "prompted", "anchor")}
    f.update(id="exm-0123456789abcdef", date="2026-11-03")
    points = cme.checks_bank_points()
    assert cme.claim_finding_problems(f, points=points) == []
    # words of a page never travel with a finding: the weekly reader gives the anchor (#406)
    assert any("anchor" in p for p in cme.claim_finding_problems(dict(f, anchor="x y"), points))
    assert any("exm-" in p for p in cme.claim_finding_problems(dict(f, id="rnd-1"), points))
    assert any(
        "missing" in p
        for p in cme.claim_finding_problems({k: v for k, v in f.items() if k != "url"}, points)
    )
    assert any("prompted" in p for p in cme.claim_finding_problems(dict(f, prompted="x"), points))
    assert any("standing" in p for p in cme.claim_finding_problems(dict(f, standing="signed")))
    assert cme.claim_finding_problems(dict(f, point="RHEUM-01b"), points) == []  # no point: owner
    claim = cme.claim_from_finding(f, checked="2026-11-08", anchor="oil the widget first")
    assert claim["standing"] == "checked" and claim["checked"] == "2026-11-08"
    assert claim["origin"] == "round" and claim["anchor"] == "oil the widget first"
    assert "date" not in claim and cme.claim_problems(claim, points, submission=True) == []
    lib = cme.claim_from_finding(f, checked="2026-11-08", library=True)  # a library page
    assert lib["origin"] == "library" and "anchor" not in lib
    assert cme.claim_problems(lib, points, submission=True) == []
    # neither guessed: a web claim without its anchor fails, a library one with one is refused
    bare = cme.claim_from_finding(f, checked="2026-11-08")
    assert bare["origin"] == "round" and any(
        "anchor" in p for p in cme.claim_problems(bare, points, submission=True)
    )
    with pytest.raises(ValueError):
        cme.claim_from_finding(f, anchor="x", library=True)


def test_a_disputed_entry_names_a_claim_and_an_outcome_only():
    e = {
        "claim": BANK_Q,
        "point": POINT,
        "round": "ab" * 8,
        "date": "2026-11-03",
        "outcome": "learner_right",
    }
    assert cme.claim_disputed_problems(e) == []
    assert cme.claim_disputed_problems(dict(e, outcome="upheld"))
    assert cme.claim_disputed_problems(dict(e, says="the debate"))
    assert cme.claim_disputed_problems({k: v for k, v in e.items() if k != "round"})


def test_the_checksum_sums_findings_and_disputed_only_when_held():
    base = {"round": "ab" * 8, "created": "2026-11-03T08:40:00Z", "claims": [], "readings": []}
    plain = cme.submission_checksum(base)
    assert cme.submission_checksum(dict(base, findings=[{"id": "exm-1"}])) != plain
    assert cme.submission_checksum(dict(base, disputed=[{"claim": "x"}])) != plain
    a = cme.submission_checksum(dict(base, findings=[{"id": "exm-1"}]))
    b = cme.submission_checksum(dict(base, findings=[{"id": "exm-2"}]))
    assert a != b


# ---------------------------------------------------------------- through `turn`


def test_turn_names_the_findings_after_the_save_and_posts_the_close(tmp_path):
    t = Turns(tmp_path).setup(config={"claims_inbox": INBOX})
    prepared_store(t)
    with_claims(t)
    out = t.begin("--at", at("08:00"))
    first = "\n\n".join([s["line"] for s in out["next"]["say"]] + [out["next"]["present"]])
    t.turn("--sent", "--at", at("08:02"), input=first)
    t.turn("--label", "answer", "--at", at("08:10"), input=TURN_ANSWERS)
    t.turn()
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    t.turn("--sent", "--at", at("08:14"), input=TURN_FEEDBACK)
    saved = t.turn("--at", at("08:15"), "--deck", "{}")["next"]
    assert saved["findings"] == t.p(cme.LIVE_FINDINGS_FILE)
    assert "live_findings.md" in [os.path.basename(x["file"]) for x in saved["read"]]
    t.write(cme.LIVE_FINDINGS_FILE, {"findings": [finding(1)]})
    t.turn("--label", "reflection", "--at", at("08:30"), input="4, 4 · solid")
    closed = None
    for _ in range(3):
        nxt = t.turn("--at", at("08:31"))["next"]
        if "submit" in nxt or "send" in nxt:
            closed = nxt
            break
        if "mark" in nxt:
            form = t.read_json("reflection.json")
            form.update(comfort=form.get("comfort") or 4)
            t.write("reflection.json", form)
    assert closed is not None and closed["submit"]["findings"] == 1, closed
    assert "claims_submit.md" in [os.path.basename(x["file"]) for x in closed["read"]]
    assert "oiled" not in json.dumps(closed)


def test_turn_does_not_name_the_findings_without_an_inbox(tmp_path):
    t = Turns(tmp_path).setup()
    prepared_store(t)
    out = t.begin("--at", at("08:00"))
    first = "\n\n".join([s["line"] for s in out["next"]["say"]] + [out["next"]["present"]])
    t.turn("--sent", "--at", at("08:02"), input=first)
    t.turn("--label", "answer", "--at", at("08:10"), input=TURN_ANSWERS)
    t.turn()
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    t.turn("--sent", "--at", at("08:14"), input=TURN_FEEDBACK)
    saved = t.turn("--at", at("08:15"), "--deck", "{}")["next"]
    assert "findings" not in saved
    assert "live_findings.md" not in json.dumps(saved)


def test_a_disputes_reply_names_the_order_of_the_recheck():
    refs = os.path.join(os.path.dirname(cme.__file__), "..", "references")
    with open(os.path.join(refs, "disputes.md"), encoding="utf-8") as fh:
        disputes = " ".join(fh.read().split())
    for phrase in (
        "**The record**",
        "`cme.py evidence-match`",
        "**The web**",
        "never answered from the record alone",
        '"claim":',
    ):
        assert phrase in disputes, phrase
    assert (
        disputes.index("**The record**")
        < disputes.index("evidence-match")
        < disputes.index("**The web**")
    )


# ---------------------------------------------------------------- the invitation (#719 part 2)

WEAK = "<!-- check: key: expert opinion, not yet signed (Q1): rests on claim x — correct it -->"


def items():
    return [
        {
            "key": "Q1",
            "type": "mcq",
            "correct": False,
            "confidence": "sure",
            "cause": "knowledge:missing",
        },
        {"key": "Q2", "type": "mcq", "correct": True, "confidence": "sure"},
        {
            "key": "Q4",
            "type": "focused",
            "rubric": [
                {"element": "e", "mark": "partial", "quote": "x", "cause": "knowledge:missing"}
            ],
        },
    ]


def drafted(tmp_path, its, flags):
    lines = cme._draft_feedback(str(tmp_path), {"items": its}, {}, "questions", its, {}, flags, [])
    return [x for x in lines if "reasoned disagreement is welcome" in x]


def test_one_invitation_where_a_marked_down_key_rests_on_expert_opinion(tmp_path):
    got = drafted(tmp_path, items(), {"Q1 model": [WEAK]})
    assert len(got) == 1 and "Q1" in got[0] and "expert opinion" in got[0]


def test_no_invitation_on_a_key_answered_right_or_on_firm_keys(tmp_path):
    assert drafted(tmp_path, items(), {"Q2 model": [WEAK]}) == []  # answered right
    assert drafted(tmp_path, items(), {}) == []  # every key firm
    other = "<!-- check: overstated (Q1): the page says less — correct it -->"
    assert drafted(tmp_path, items(), {"Q1 model": [other]}) == []


def test_at_most_one_invitation_a_message(tmp_path):
    flags = {"Q1 model": [WEAK], "Q4 model": [(3, "not verified")]}
    got = drafted(tmp_path, items(), flags)
    assert len(got) == 1 and "Q1" in got[0]
    got = drafted(tmp_path, items()[1:], flags)  # Q1 gone: the focused item's partial
    assert len(got) == 1 and "Q4" in got[0] and "not yet confirmed" in got[0]


# ---------------------------------------------------------------- claims first turned off


def switch(t, on):
    t.run("settings", "--work", t.path, "--config", json.dumps({"claims_first": on}))


def test_claims_first_turned_off_after_the_save_sends_nothing_at_the_close(tmp_path):
    """The inbox setting stayed when claims first was turned off, and the close went on sending."""
    nxt = played(tmp_path)
    switch(nxt, False)
    dispute = {"item": "Q1", "topic": "RHEUM-01", "from": 3, "to": 3, "outcome": "learner_right"}
    out, _ = close(nxt, [finding(1)], grade_changes=[dict(dispute, claim=BANK_C)])
    assert "submit" not in out and close_doc(nxt) == (None, "")


def test_claims_of_a_round_saved_with_claims_first_off_are_not_sent_then_or_later(tmp_path):
    """Prepared with it on, played with it off: the save sends nothing, and the next round, played
    with it on again, holds nothing of the one before."""
    (tmp_path / "w").mkdir()
    nxt, _ = prepared(tmp_path / "w")
    new_session(nxt)
    switch(nxt, False)
    assert "submit" not in save(nxt)[1]
    assert not os.path.isfile(nxt.p(cme.CLAIMS_SUBMISSION_FILE))
    close(nxt, [finding(1)])
    nxt.publish()
    nxt.forget_job()
    nxt.open(today=PLAYED_DAY)
    switch(nxt, True)
    nxt.run("--today", PLAYED_DAY, "start", "--work", nxt.path)
    for name in (cme.LIVE_FINDINGS_FILE, cme.ROUND_CLAIMS_FILE, cme.CLAIMS_CLOSE_FILE):
        assert not os.path.isfile(nxt.p(name))


@pytest.mark.parametrize(
    "config, sends",
    [
        ({"claims_first": True, "claims_inbox": "box"}, "box"),
        ({"claims_first": False, "claims_inbox": "box"}, None),
        ({"claims_inbox": "box"}, None),
        ({"claims_first": True, "claims_inbox": None}, None),
        ({"claims_first": True, "claims_inbox": ""}, None),
    ],
)
def test_the_inbox_is_posted_to_only_while_claims_first_is_on(config, sends):
    st = {"config": dict(config)}
    assert cme.claims_inbox(st) == sends
