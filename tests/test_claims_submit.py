# SPDX-License-Identifier: MIT
"""Issue #426 (spec #420, ADR 0033): with `claims_first` on and the setting `claims_inbox` naming
the claims inbox page, a stashed preparation prints a `submit` hint: the document to post to the
inbox page's database (written to next/claims_submission.json from the round's claims and
readings files in the publish set), its id and path, and how. The engine never posts. Without an
inbox, with the setting off, or with nothing written, there is no hint. Claim text here is
synthetic: widgets, never guideline text."""

import json
import os

import pytest

from examples import cme
from test_claims_checks import checks, cited_round, jsonl, write
from test_claims_out import given, verdicts, wid
from test_finish_prepare import Next

INBOX = "bd302120-ead9-426f-a613-81c1eed0bf7d"


def prepared(tmp_path, **config):
    nxt = Next(tmp_path).setup(config=config)
    folder = nxt.p("next")
    if config.get("claims_first"):
        cited_round(folder)
        checks(folder)
    return nxt


def confirmed(nxt):
    folder = nxt.p("next")
    given(folder, [wid("qc1"), wid("qc2", statement="Widgets are oiled monthly.")], [wid("cc1")])
    verdicts(folder, "questions", [{"id": i, "verdict": "confirmed"} for i in ("qc1", "qc2")])
    verdicts(folder, "case", [{"id": "cc1", "verdict": "confirmed"}])


def test_with_an_inbox_the_submission_is_written_and_the_hint_printed(tmp_path):
    nxt = prepared(tmp_path, claims_first=True, claims_inbox=INBOX)
    confirmed(nxt)
    _, out = nxt.finish()
    assert out["stashed"] is True
    submit = out["submit"]
    assert submit["inbox"] == INBOX and submit["claims"] == 3 and submit["readings"] == 0
    assert submit["path"] == "inbox/<your id>/submissions/" + submit["id"]
    assert cme.CLAIM_ID_RE.match(submit["id"])
    assert "widget" not in json.dumps(submit).lower()  # counts, paths and ids only
    with open(submit["file"], encoding="utf-8") as fh:
        doc = json.load(fh)
    assert set(doc) == {"round", "created", "claims", "readings", "engine"}
    assert doc["engine"] == cme.SKILL_VERSION and doc["readings"] == []
    rel = out["claims_out"]["file"]
    with open(nxt.p("publish", *rel.split("/")), encoding="utf-8") as fh:
        assert doc["claims"] == [json.loads(x) for x in fh.read().splitlines()]


@pytest.mark.parametrize(
    "config",
    [
        {"claims_first": True},  # no inbox
        {"claims_first": True, "claims_inbox": None},
        {"claims_inbox": INBOX},  # claims first off
    ],
)
def test_no_hint_without_claims_first_and_an_inbox(tmp_path, config):
    nxt = prepared(tmp_path, **config)
    if config.get("claims_first"):
        confirmed(nxt)
        _, out = nxt.finish()
    else:
        _, out = nxt.check().finish()
    assert out["stashed"] is True and "submit" not in out
    assert not os.path.exists(nxt.p("next", cme.CLAIMS_SUBMISSION_FILE))


def test_no_hint_when_nothing_was_written(tmp_path):
    nxt = prepared(tmp_path, claims_first=True, claims_inbox=INBOX)
    folder = nxt.p("next")
    given(folder, [wid("qc1"), wid("qc2")], [wid("cc1")])
    verdicts(folder, "questions", [{"id": i, "verdict": "unreachable"} for i in ("qc1", "qc2")])
    verdicts(folder, "case", [{"id": "cc1", "verdict": "unreachable"}])
    _, out = nxt.finish()
    assert out["stashed"] is True and "submit" not in out


def test_the_submission_takes_the_readings_and_their_round(tmp_path):
    """Once the round writes its readings beside its claims (issue #422), they go in too, and
    the round's anonymous hash names the submission."""
    work = tmp_path / "w"
    (work / "next").mkdir(parents=True)
    rnd = "ab" * 8
    claim = dict(wid("x1"), standing="checked")
    reading = {"claim": "y", "point": "RHEUM-01b", "round": rnd, "date": "2026-11-02"}
    reading["verdict"] = "agree"
    (work / "publish" / "data" / "claims").mkdir(parents=True)
    write(str(work / "publish" / "data" / "claims"), "S1.jsonl", jsonl([claim]))
    write(str(work / "publish" / "data" / "claims"), "S1.readings.jsonl", jsonl([reading]))
    claims_out = {
        "file": "data/claims/S1.jsonl",
        "readings": {"file": "data/claims/S1.readings.jsonl"},
    }
    st = {"config": {"claims_inbox": INBOX}}
    hint = cme.claims_submission(str(work), st, claims_out, created="2026-11-02T08:00:00Z")
    assert hint["id"] == rnd + "-20261102T080000Z"
    with open(hint["file"], encoding="utf-8") as fh:
        doc = json.load(fh)
    assert doc["round"] == rnd and doc["readings"] == [reading] and len(doc["claims"]) == 1
    assert cme.claims_submission(str(work), {"config": {}}, claims_out) is None


@pytest.mark.parametrize("value", ["not a slug", "http://claude.ai/x", 3, True])
def test_settings_refuses_an_inbox_that_is_not_a_slug_or_link(value):
    with pytest.raises(cme.CmeError):
        cme.check_setting_changes({"claims_inbox": value})


@pytest.mark.parametrize(
    "value", [INBOX, "https://claude.ai/artifact/QMyu6uru3EurfeL3FnUYBN", None]
)
def test_settings_takes_a_slug_a_link_or_null(value):
    cme.check_setting_changes({"claims_inbox": value})
