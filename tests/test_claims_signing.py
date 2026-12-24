# SPDX-License-Identifier: MIT
"""Issue #427 (spec #420, ADR 0033): the owner's own rounds read his signatures at once. With the
setting `claims_signing` (his signing page's slug), `claims` says where to save the page's
signatures (`W/claims_bank/signed.json`) and `claims --fetched` applies those not yet merged
over the bank's claims before it works out what each may be used for: sign -> signed, withdraw ->
withdrawn, dispute -> an open dispute. Without the setting nothing changes."""

import json
import os

import pytest

from examples import cme
from test_claims_plan import bank_file, claim, claims, learner, plan_subtopics
from test_guideline_tags import Learner
from test_turn_prepare import turn

SLUG = "92b67beb-00bf-4e49-8954-950883a54373"
MERGED = "2026-12-14T02:00:00Z"


def sig(cid, point, action, at="2026-12-14T09:00:00.000Z", note=None):
    return {"point": point, "claim": cid, "action": action, "note": note, "at": at}


def signed_file(w, sigs, merged=MERGED):
    path = cme.claims_signed_file(w.path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(
            sigs
            if isinstance(sigs, str)
            else json.dumps({"merged_through": merged, "signatures": sigs})
        )
    return path


def plan_claims(w):
    doc = w.read_json("next", "claims_plan.json")
    got = {c["id"]: c for i in doc["items"] for c in i["claims"]}
    aside = {c["id"]: c["standing"] for i in doc["items"] for c in i["set_aside"]}
    return got, aside


def test_the_fetch_says_where_to_save_the_signatures_and_removes_an_older_file(tmp_path):
    w = learner(tmp_path, claims_signing=SLUG)
    old = signed_file(w, [])
    out = claims(w)
    assert out["signed"]["page"] == SLUG
    assert out["signed"]["save"] == cme.claims_signed_file(w.path) == old
    assert out["signed"]["save"].endswith(os.path.join("claims_bank", "signed.json"))
    assert "signatures" in out["signed"]["read"] and "merged_through" in out["signed"]["write"]
    assert not os.path.exists(old)
    off = learner(tmp_path / "off")
    assert "signed" not in claims(off)


def test_signatures_not_yet_merged_change_standings_and_uses(tmp_path):
    w = learner(tmp_path, claims_signing=SLUG, signed_only=True)
    sid = plan_subtopics(w)[0][0]
    bank_file(
        w,
        sid,
        [
            claim("d1", sid, "corroborated", kind="dose"),  # signed now: a key and a card
            claim("d2", sid, "checked", kind="threshold"),  # signed now, though only checked
            claim("c3", sid, "contested"),  # signed: back in use
            claim("c4", sid, "corroborated"),  # withdrawn
            claim("c5", sid, "corroborated"),  # disputed: teach only
            claim("c6", sid, "corroborated", kind="dose"),  # signed before the merge: in the bank
            claim("c7", sid, "corroborated", kind="dose"),  # signed, then withdrawn
        ],
    )
    claims(w)
    signed_file(
        w,
        [
            sig("d1", sid, "sign", note="Checked against the label."),
            sig("d2", sid + "#1", "sign"),
            sig("c3", sid, "sign"),
            sig("c4", sid, "withdraw"),
            sig("c5", sid, "dispute", note="The table gives another value."),
            sig("c6", sid, "sign", at="2026-12-13T20:00:00.000Z"),
            sig("c7", sid, "withdraw", at="2026-12-14T10:00:00.000Z"),
            sig("c7", sid, "sign", at="2026-12-14T09:30:00.000Z"),
            sig("nope", sid, "sign"),  # no such claim
            sig("c3", "RHEUM-01b", "withdraw"),  # another sub-topic's claim of that id
            sig("c3", sid, "dispute"),  # a dispute without a note
            {"claim": "c3", "action": "approve"},  # out of form
        ],
    )
    out = claims(w, "--fetched")
    assert out["signed"] == {
        "file": cme.claims_signed_file(w.path),
        "applied": 7,
        "merged": 1,
        "skipped": 4,
        "private_passages": 0,
        "to_bank": 0,  # the weekly task takes those of a separate page
        "by_action": {"sign": 4, "dispute": 1, "withdraw": 2},  # to set against the page (#775)
    }
    got, aside = plan_claims(w)
    assert got["d1"]["standing"] == "signed" and got["d1"]["signed"] == "2026-12-14"
    assert got["d1"]["uses"]["key"] and got["d1"]["uses"]["card"]
    assert got["d2"]["standing"] == "signed" and got["d2"]["uses"]["key"]
    assert got["c3"]["standing"] == "signed"
    assert not got["c5"]["uses"]["key"] and got["c5"]["uses"]["teach"]
    assert "open dispute" in got["c5"]["uses"]["why"]
    assert not got["c6"]["uses"]["key"]  # merged already: the bank's own (corroborated) holds
    assert aside == {"c4": "withdrawn", "c7": "withdrawn"}
    assert out["standing"]["withdrawn"] == 2 and out["standing"]["signed"] == 3


@pytest.mark.parametrize(
    "signed, objected",
    [
        ("2026-12-14T10:00:00Z", "2026-12-14T10:00:00.500Z"),  # "." sorts before "Z"
        ("2026-12-14T12:00:00+02:00", "2026-12-14T11:00:00Z"),  # 10:00 and 11:00 in UTC
        ("2026-12-14T10:00Z", "2026-12-14T10:00:30Z"),
        ("2026-12-14T10:00:00Z", "2026-12-14T10:00:00Z"),  # one moment
        ("2026-12-14T10:00:00Z", "2026-12-14"),  # some time that day
    ],
)
def test_a_later_objection_stands_however_the_two_times_are_written(signed, objected):
    for action, at_last in (("withdraw", "withdrawn"), ("dispute", "signed")):
        bank = cme.bank_from_files([claim("d1", "RHEUM-01b", "checked", kind="dose")])
        sigs = [
            sig("d1", "RHEUM-01b", action, at=objected, note="Another value."),
            sig("d1", "RHEUM-01b", "sign", at=signed),
        ]
        bank, counts = cme.claims_signed_apply(bank, {"merged_through": None, "signatures": sigs})
        assert counts == {"applied": 2, "merged": 0, "skipped": 0}
        assert bank["claims"][0]["standing"] == at_last
        assert not cme.claim_uses(bank, "d1")["key"] and not cme.claim_uses(bank, "d1")["card"]


NOW = "2026-12-22T12:00:00Z"


def test_a_signature_dated_ahead_never_lifts_what_the_bank_holds():
    """The bank's merge refuses a sign or an edit dated more than a day after it, so it is never
    merged and `merged_through` never passes it: over a withdrawn dose it made every round of the
    owner's key on it again. An objection only holds back: it counts whatever its time."""

    def after(standing, *sigs, merged="2026-12-21T02:00:00Z"):
        bank = cme.bank_from_files([claim("d1", "RHEUM-01b", standing, kind="dose")])
        doc = {"merged_through": merged, "signatures": list(sigs)}
        bank, counts = cme.claims_signed_apply(bank, doc, now=NOW)
        return bank["claims"][0]["standing"], counts

    def one(action, at, **more):
        return dict(sig("d1", "RHEUM-01b", action, at=at, note="No."), **more)

    far = "2027-06-01T09:00:00Z"
    out = one("withdraw", "2026-12-20T09:00:00Z")
    was = {"applied": 0, "merged": 1, "skipped": 0, "ahead": 1}
    assert after("withdrawn", out, one("sign", far)) == ("withdrawn", was)
    words = {"edit": {"locator": "Table 3"}, "sign": True}
    assert after("withdrawn", out, one("edit", far, **words)) == ("withdrawn", was)
    assert after("signed", one("withdraw", far))[0] == "withdrawn"
    # a day ahead is another time zone
    assert after("checked", one("sign", "2026-12-23T11:00:00Z"))[0] == "signed"
    assert after("checked", one("sign", "2026-12-24T11:00:00Z"))[0] == "checked"
    # an objection of a day without an hour: not merged until the day is over
    assert after("signed", one("withdraw", "2026-12-21"))[0] == "withdrawn"
    assert after("signed", one("withdraw", "2026-12-20"))[0] == "signed"


def test_a_signature_is_merged_by_the_moment_it_was_made():
    """`merged_through` holds seconds and the page's times milliseconds: one made in the same second,
    after it, was taken for merged and lost to the round; so was one written in another zone."""

    def applied(at, merged):
        bank = cme.bank_from_files([claim("d1", "RHEUM-01b", "corroborated", kind="dose")])
        doc = {"merged_through": merged, "signatures": [sig("d1", "RHEUM-01b", "sign", at=at)]}
        return cme.claims_signed_apply(bank, doc)[1]["applied"]

    assert applied("2026-12-14T02:00:00.500Z", MERGED) == 1
    assert applied("2026-12-14T01:59:59.900Z", MERGED) == 0
    assert applied("2026-12-14T01:00:00-02:00", MERGED) == 1  # 03:00 in UTC
    assert applied("2026-12-14T03:30:00+02:00", MERGED) == 0  # 01:30
    assert applied("2026-12-14T02:00:00.000Z", MERGED) == 0  # the merge's own moment
    assert applied("2026-12-14T09:00:00Z", "yesterday") == 1  # not a time: nothing is merged
    # an hour that is none is no time, as the merge has it
    assert applied("2026-12-14T25:00:00Z", None) == 0


def test_no_file_reads_the_bank_as_merged_and_a_file_not_json_is_refused(tmp_path):
    w = learner(tmp_path, claims_signing=SLUG, signed_only=True)
    sid = plan_subtopics(w)[0][0]
    bank_file(w, sid, [claim("d1", sid, "corroborated", kind="dose")])
    claims(w)
    out = claims(w, "--fetched")
    assert out["signed"] == {
        "file": None,
        "applied": 0,
        "merged": 0,
        "skipped": 0,
        "private_passages": 0,
        "to_bank": 0,  # the weekly task takes those of a separate page
    }
    assert not plan_claims(w)[0]["d1"]["uses"]["key"]
    signed_file(w, "<html>sign in</html>")
    r = claims(w, "--fetched", ok=False)
    assert "signed.json refused: not JSON" in (r.stdout + r.stderr)


def test_without_the_setting_a_saved_file_is_not_read(tmp_path):
    w = learner(tmp_path)
    sid = plan_subtopics(w)[0][0]
    bank_file(w, sid, [claim("d1", sid, "corroborated", kind="dose")])
    claims(w)
    signed_file(w, [sig("d1", sid, "sign")])
    out = claims(w, "--fetched")
    assert "signed" not in out
    assert plan_claims(w)[0]["d1"]["standing"] == "corroborated"


def test_turn_prepare_hands_over_where_to_save_them(tmp_path):
    w = Learner(tmp_path / "w").setup(
        tmp_path, config={"claims_first": True, "claims_signing": SLUG}
    )
    nxt = turn(w, "--store", w.store())["next"]
    assert nxt["fetch"]["signed"]["save"] == cme.claims_signed_file(w.path)
    assert any("signing page" in f for f in nxt["fix"])
    sid = plan_subtopics(w)[0][0]
    bank_file(w, sid, [claim("d1", sid, "corroborated", kind="dose")])
    signed_file(w, "not json")  # refused: removed, and the preparation goes on
    assert turn(w)["next"]["helpers"][0]["role"] == "author"
    assert not os.path.exists(cme.claims_signed_file(w.path))
    assert plan_claims(w)[0]["d1"]["standing"] == "corroborated"


@pytest.mark.parametrize("value", [SLUG, None])
def test_settings_takes_a_slug_or_null_and_keeps_the_prepared_round(value):
    cme.check_setting_changes({"claims_signing": value})
    assert "claims_signing" in cme.CONTENT_NEUTRAL_CONFIG
    assert cme.DEFAULT_CONFIG["claims_signing"] is None


@pytest.mark.parametrize("value", ["https://claude.ai/artifact/x", "", 3, True])
def test_settings_refuses_anything_but_a_slug(value):
    with pytest.raises(cme.CmeError):
        cme.check_setting_changes({"claims_signing": value})


def test_the_owners_private_passages_reach_his_author_and_nothing_else(tmp_path):
    w = learner(tmp_path, claims_signing=SLUG)
    sid = plan_subtopics(w)[0][0]
    bank_file(w, sid, [claim("d1", sid, "corroborated"), claim("d2", sid, "checked")])
    out = claims(w)
    assert out["signed"]["private_save"] == cme.claims_private_file(w.path)
    passage = "Adenosine 6 mg rapid IV bolus; if unsuccessful, 12 mg. <i>Table 5</i>"
    path = cme.claims_private_file(w.path)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(
            {
                "private": [
                    {"claim": "d1", "point": sid, "passage": passage, "comments": []},
                    {"claim": "d2", "point": "RHEUM-01b", "passage": "another sub-topic"},
                    {"claim": "zz", "point": sid, "passage": "no such claim"},
                ]
            },
            fh,
        )
    out = claims(w, "--fetched")
    assert out["signed"]["private_passages"] == 1
    got = plan_claims(w)[0]
    assert got["d1"]["private_passage"] == passage and "private_passage" not in got["d2"]
    assert passage not in json.dumps(out)
    claims(w)  # a new fetch removes the old private file with the signatures
    assert not os.path.exists(path)
    off = learner(tmp_path / "off")  # without the setting, never read
    bank_file(off, sid, [claim("d1", sid, "corroborated")])
    claims(off)
    os.makedirs(os.path.dirname(cme.claims_private_file(off.path)), exist_ok=True)
    with open(cme.claims_private_file(off.path), "w", encoding="utf-8") as fh:
        json.dump({"private": [{"claim": "d1", "point": sid, "passage": passage}]}, fh)
    claims(off, "--fetched")
    assert "private_passage" not in plan_claims(off)[0]["d1"]


def test_the_owners_edit_reaches_his_round_without_history_or_comments(tmp_path):
    """An edit signed at once (claims_reduce's `edit`, issue #426) and a public comment: the
    edited claim is what his round reads; its history and comments never reach the plan."""
    oup = "https://academic.oup.com/eurheartj/article/41/5/655/5556821"
    w = learner(tmp_path, claims_signing=SLUG)
    sid = plan_subtopics(w)[0][0]
    bank_file(w, sid, [claim("d1", sid, "corroborated", kind="dose")])
    claims(w)
    edit = sig("d1", sid, "edit")
    edit.update(edit={"url": oup}, sign=True)
    note = sig("d1", sid, "comment", at="2026-12-14T09:10:00Z", note="Full text, table 5.")
    signed_file(w, [edit, note, dict(sig("d1", sid, "edit"), edit={"url": "http://x.org"})])
    out = claims(w, "--fetched")
    assert (out["signed"]["applied"], out["signed"]["skipped"]) == (2, 1)
    got = plan_claims(w)[0]["d1"]
    assert got["url"] == oup and got["standing"] == "signed" and got["uses"]["key"]
    plan = json.dumps(w.read_json("next", "claims_plan.json"))
    assert "history" not in plan and "comments" not in plan and "table 5" not in plan


def test_open_names_the_page_and_the_comment_review_only_with_a_signing_page(tmp_path):
    """Issue #436: "process my comments" (requests.md §1) follows the bank's procedure on the
    owner's page; `open` names both, and only when the setting is set."""
    w = Learner(tmp_path / "w").setup(tmp_path, config={"claims_signing": SLUG})
    assert w.open()["claims_signing"] == {"page": SLUG, "comment_review": None}
    st = w.read_ledger()  # the procedure lies with the bank's tools in the owner's repository
    st["config"].update(claims_first=True, claims_bank="ann/widget-bank")
    w.write_ledger(st)
    where = "tools/comment_review_prompt.md in ann/widget-bank"
    assert w.open()["claims_signing"] == {"page": SLUG, "comment_review": where}
    off = Learner(tmp_path / "off").setup(tmp_path)
    assert "claims_signing" not in off.open()
