# SPDX-License-Identifier: MIT
"""Issues #511 and #561: `passage_misfiled.py`, a claim more like a neighbouring point than
like its own (moved from tests/test_passage_claims.py with the functions).
Every text here is generated in a guideline's shape ("widgets", "sprockets", "gizmos"); none is
a guideline's."""

import json

from conftest import load_script
from test_passage_claims import claim, pc, pytestmark  # noqa: F401 - the same skip

pm = load_script("passage_misfiled")
pw = load_script("passage_common")


def misfiled_batch(tmp_path, decisions, claims):
    """A batch folder with the given decisions' points (each the others' neighbour) and claims."""
    out = tmp_path / "batch"
    (out / "out").mkdir(parents=True)
    meta = {
        p: {
            "point": p,
            "decision": d,
            "docs": [],
            "neighbours": {q: e for q, e in decisions.items() if q != p},
        }
        for p, d in decisions.items()
    }
    (out / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    for p in decisions:
        mine = [c for c in claims if c["point"] == p]
        if mine:
            (out / "out" / (p + ".jsonl")).write_text(
                "".join(json.dumps(c) + "\n" for c in mine), encoding="utf-8"
            )
    return out


PANCREAS = {
    "WID-02a#1": "Whether the criteria for acute widget pancreatitis are met [WS widgets 2031]",
    "WID-02a#2": "Rate and type of intravenous fluid [WS widgets 2031]",
    "WID-02a#3": "When to start oral feeding [WS widgets 2031]",
}


def test_a_claim_naming_its_sub_topics_condition_is_not_sent_to_the_sibling_that_names_it(tmp_path):
    # #511: the fluid point's claims name acute widget pancreatitis, which only the first
    # sibling's decision holds; by decision words alone every one went to WID-02a#1
    src, url = {"title": "WS widgets 2031", "body": "WS", "year": 2031}, "https://ws.example/w"
    fluid = [
        "In acute widget pancreatitis, give moderate intravenous fluid rather than aggressive.",
        "Lactated sprocket solution is the intravenous fluid of choice in acute widget pancreatitis.",
        "Reassess the fluid rate in acute widget pancreatitis every few hours against urine output.",
    ]
    claims = [claim("WID-02a#2", t, 3, src, url, "recommendation") for t in fluid]
    first = set(pw.part_terms(pw.decision_text(PANCREAS["WID-02a#1"])))
    own = set(pw.part_terms(pw.decision_text(PANCREAS["WID-02a#2"])))
    stems = pw.page_stems(fluid[0])
    assert len(first & stems) > len(own & stems)  # the old rule's trap
    assert pc.report(str(misfiled_batch(tmp_path, PANCREAS, claims)))["misfiled"] == []


def test_the_banks_claims_of_a_neighbour_find_a_claim_its_decision_words_miss(tmp_path):
    src, url = {"title": "WS widgets 2031", "body": "WS", "year": 2031}, "https://ws.example/w"
    banked = [
        claim("WID-02a#3", t, 4, src, url, "recommendation")
        for t in (
            "Start a low-fat solid diet within 24 hours once abdominal pain eases.",
            "A low-fat solid diet is preferred to clear liquids when eating restarts.",
        )
    ]
    batch = [
        claim("WID-02a#2", t, 3, src, url, "recommendation")
        for t in (
            "Give moderate intravenous fluid rather than aggressive resuscitation.",
            "Reassess the intravenous fluid rate every few hours against urine output.",
            # about feeding, which the third point's decision words ("oral feeding") never say
            "A low-fat solid diet can begin within 24 hours as abdominal pain eases.",
        )
    ]
    folder = misfiled_batch(tmp_path, PANCREAS, batch)
    assert pc.report(str(folder))["misfiled"] == []
    want = [{"id": batch[2]["id"], "point": "WID-02a#2", "better": "WID-02a#3"}]
    assert pc.report(str(folder), bank=banked)["misfiled"] == want
    # the command line takes the bank as a checkout; a batch claim already there counts once
    bank = tmp_path / "bank" / "claims" / "WID"
    bank.mkdir(parents=True)
    (bank / "WID-02a.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in banked + batch), encoding="utf-8"
    )
    assert pc.report(str(folder), bank=pc.bank_claims(str(tmp_path / "bank")))["misfiled"] == want


def test_a_claim_only_a_little_more_like_a_neighbour_stays_with_its_own_point():
    # #558 item 5: a neighbour must match better by MISFILED_MARGIN (0.10, measured in #511),
    # not by any amount. Here the three claims on gizmo surgery in widget deficiency are about
    # 0.05 more like the flange point than their own; the flange imaging claim about 0.42.
    decisions = {
        "WID-03a#1": "Sprocket dose in widget deficiency [WS widgets 2031]",
        "WID-03a#2": "Flange imaging after gizmo surgery [WS widgets 2031]",
    }
    statements = [
        "Sprocket dose for widget deficiency is 5 mg daily.",
        "Flange imaging after gizmo surgery is done at two days.",
        "After gizmo surgery in widget deficiency, flange swelling is rechecked.",
        "After gizmo surgery, widget deficiency needs flange care.",
        "Gizmo surgery in widget deficiency is followed by a flange scan.",
    ]
    claims = [
        {"id": "c%d" % i, "point": "WID-03a#1", "statement": s} for i, s in enumerate(statements)
    ]
    assert pm.misfiled(claims, decisions) == [("c1", "WID-03a#1", "WID-03a#2")]
