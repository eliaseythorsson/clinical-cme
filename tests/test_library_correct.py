# SPDX-License-Identifier: MIT
"""Issue #800: a document corrected by the owner, and its claims with it. The real commands on a
made-up library and a made-up bank."""

import contextlib
import io
import json

import pytest

from conftest import load_script
from examples import cme
from test_article_watch import Watch
from test_evidence import ei
from test_library_articles import DAY, la

lc = load_script("library_correct")

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")


class Desk(Watch):
    """The review's three claims in the bank, each read by the checker; the first is signed."""

    def __init__(self, tmp):
        super().__init__(tmp)
        for path in sorted((self.bank / "claims").rglob("*.jsonl")):
            cs = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
            for c in cs:
                if c["id"] == self.mine[0]:
                    c.update(standing="signed", signed=DAY)
            path.write_text("".join(json.dumps(c) + "\n" for c in cs), encoding="utf-8")
        for r in (self.b / "readings.jsonl").read_text(encoding="utf-8").splitlines():
            point = json.loads(r)["point"].split("#")[0]
            path = self.bank / "readings" / point.split("-")[0] / (point + ".jsonl")
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(r + "\n")

    def say(self, *args, now="2031-02-10T10:00:00Z", name="r.txt"):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            lc.main([name, "--index", str(self.dir / "_index"), "--bank", str(self.bank),
                     "--blueprint", str(self.blueprint), "--now", now, *args])  # fmt: skip
        return json.loads(out.getvalue())

    def by_id(self):
        return {c["id"]: c for c in self.claims()}


@pytest.fixture
def desk(tmp_path):
    return Desk(tmp_path)


def test_a_type_corrected_changes_type_tier_and_mark_and_nothing_else(desk):
    before = desk.by_id()
    said = desk.say("--type", "guideline")
    assert said["line"] == "r.txt: guideline, was review: 3 claims changed; 3 to be read again"
    after = desk.by_id()
    for i in desk.mine:
        assert (after[i]["type"], after[i]["tier"]) == ("guideline", 1)
        assert "endorsed" not in after[i] and cme.claim_problems(after[i]) == []
        same = {k: v for k, v in before[i].items() if k not in ("type", "tier", "endorsed")}
        assert same == {k: v for k, v in after[i].items() if k not in ("type", "tier")}
    assert after[desk.mine[0]]["signed"] == DAY
    assert after["web-1"] == before["web-1"]
    assert {x["id"] for x in desk.watch("due")["claims"]} == set(desk.mine)


def test_corrected_to_less_trust_it_carries_no_more_than_that_at_once(desk):
    desk.say("--type", "trial")
    ids = desk.mine[1:]

    def uses():
        bank = cme.new_bank([cme.claim_record(dict(c, standing="corroborated")) for c in
                             desk.claims() if c["id"] in ids])  # fmt: skip
        return [cme.claim_uses(bank, i)["key"] for i in ids]

    assert uses() == [True, True]
    said = desk.say("--type", "review", now="2031-02-11T10:00:00Z")
    assert said["to_read_again"] == [] and len(said["changed"]) == 3
    assert {desk.by_id()[i]["tier"] for i in desk.mine} == {3}
    assert all(desk.by_id()[i]["endorsed"] for i in desk.mine)
    assert all(cme.claim_expert(desk.by_id()[i]) for i in desk.mine)


def test_a_place_corrected_moves_its_claims_and_their_readings(desk):
    before = desk.by_id()
    said = desk.say("--move", "WID-01a", "GIZ-01a#1", "--specialty", "GIZ")
    assert "2 claims moved from WID-01a to GIZ-01a#1" in said["line"]
    after = desk.by_id()
    assert set(after) == set(before)
    assert {after[i]["point"] for i in desk.mine} == {"GIZ-01a", "GIZ-01a#1"}
    assert after["web-1"]["point"].startswith("WID-01a")  # not of this document
    for i in said["moved"]:
        assert dict(after[i], point="") == dict(before[i], point="")
    readings = (desk.bank / "readings" / "GIZ" / "GIZ-01a.jsonl").read_text(encoding="utf-8")
    assert {json.loads(r)["claim"] for r in readings.splitlines()} == set(desk.mine)
    left = (desk.bank / "claims" / "WID" / "WID-01a.jsonl").read_text(encoding="utf-8")
    assert [json.loads(x)["id"] for x in left.splitlines()] == ["web-1"]


def test_the_passes_and_the_next_update_take_his_word(desk):
    assert desk.run("select")["chosen"] == []
    desk.say("--link", "WID-01b")  # refused: a retired sub-topic
    desk.say("--type", "guideline", "--link", "GIZ-01a#1")
    said = desk.run("select")
    assert said["points"] == ["GIZ-01a#1", "WID-01a#2"]  # over the index as it was built
    with contextlib.redirect_stdout(io.StringIO()) as out:  # and from the index alone
        la.main(["select", "--from-index", str(desk.dir / "_index"), "--bank", str(desk.bank),
                 "--out", str(desk.tmp / "d.json")])  # fmt: skip
    assert json.loads(out.getvalue())["points"] == said["points"]
    assert desk.update("--bank", str(desk.bank))["new"][0]["type"] == "guideline"
    rec = desk.record("r.txt")
    assert rec["decided"]["by"] == "owner" and "GIZ-01a#1" in rec["points"]
    desk.set("--file", "r.txt", "--type", "teaching")  # said later, at the folder itself
    assert desk.update("--bank", str(desk.bank))["new"] == []
    assert desk.record("r.txt")["type"] == "teaching"


@pytest.mark.parametrize(
    "args",
    [(), ("--link", "WID-01b"), ("--move", "WID-09a", "GIZ-01a"), ("--specialty", "XX")],
)
def test_what_cannot_be_done_changes_nothing(desk, args):
    before = desk.by_id()
    assert not desk.say(*args)["ok"] and desk.by_id() == before
    assert not desk.say("--type", "trial", name="other.txt")["ok"]
    assert not (desk.bank / "passes" / "corrections.jsonl").exists()
