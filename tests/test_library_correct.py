# SPDX-License-Identifier: MIT
"""Issue #800: a document corrected by the owner, and its claims with it. The real commands on a
made-up library and a made-up bank."""

import contextlib
import io
import json

import pytest

from conftest import load_script
from examples import cme
from test_article_watch import Watch, github  # noqa: F401 - an autouse fixture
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


def add(desk, **over):
    """One more claim in the bank, like the document's own."""
    (base,) = [c for c in desk.claims() if c["id"] == desk.mine[2]]
    with open(desk.bank / "claims" / "WID" / "WID-01a.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(base, point="WID-01a", **over)) + "\n")


def test_another_paper_of_the_same_title_is_left_alone(desk):
    mine = desk.by_id()[desk.mine[2]]
    add(desk, id="art-other", url="https://doi.org/10.9999/another",
        source=dict(mine["source"], body="Other Journal", year=2020))  # fmt: skip
    add(desk, id="art-old", url="https://journal.example/sprockets/7")
    before = desk.by_id()
    said = desk.say("--type", "guideline", "--move", "WID-01a", "GIZ-01a")
    assert sorted(said["changed"]) == sorted([*desk.mine, "art-old"])
    assert desk.by_id()["art-other"] == before["art-other"]


@pytest.mark.parametrize(
    "over", [{"standing": "lapsed"}, {"standing": "withdrawn"}, {"origin": "round", "anchor": "x"}]
)
def test_a_claim_out_of_use_or_read_by_a_round_is_not_changed(desk, over):
    add(desk, id="art-one", **over)
    before = desk.by_id()["art-one"]
    assert before["url"] == desk.by_id()[desk.mine[0]]["url"]
    desk.say("--type", "guideline")
    assert desk.by_id()["art-one"] == before


def test_nothing_is_changed_when_a_claim_would_not_stand(desk):
    add(desk, id="art-one", locator="")
    before = desk.by_id()
    said = desk.say("--type", "guideline")
    assert "claim art-one would not stand" in said["error"] and desk.by_id() == before
    assert not (desk.bank / "passes" / "corrections.jsonl").exists()


def test_a_bank_that_is_not_private_is_refused(desk, github):  # noqa: F811
    github("someone/my-bank", "false")
    before = desk.by_id()
    assert "private bank only" in desk.say("--type", "guideline")["error"]
    assert desk.by_id() == before


def test_raised_on_the_day_it_was_read_it_is_due_all_the_same(desk):
    said = desk.say("--type", "guideline", now=DAY + "T20:00:00Z")
    assert len(said["to_read_again"]) == len(desk.watch("due")["claims"]) == 3


def seen_by_the_passes(desk):
    lib = la.pc.open_library(
        type("A", (), {"from_index": str(desk.dir / "_index"), "bank": str(desk.bank)})
    )
    (doc,) = [d for d in lib.docs.values() if d["file"] == "r.txt"]
    return doc


def test_a_later_word_at_the_folder_holds_for_the_passes_too(desk):
    desk.say("--type", "guideline", "--link", "GIZ-01a#1")
    desk.update("--bank", str(desk.bank))
    desk.set("--file", "r.txt", "--type", "review", "--unlink", "GIZ-01a#1")
    desk.build()
    doc = seen_by_the_passes(desk)
    assert (doc["type"], doc["points"]) == ("review", ["WID-01a#2"])
    assert desk.run("select")["points"] == []
    # and what he says in a chat after that holds again, though the Mac's clock was ahead
    desk.say("--type", "guideline", now="2031-01-01T00:00:00Z")
    assert seen_by_the_passes(desk)["type"] == "guideline"
    desk.update("--bank", str(desk.bank))
    assert desk.record("r.txt")["type"] == "guideline"


def test_an_earlier_word_in_the_bank_loses_only_where_he_said_another_since(desk):
    desk.say("--type", "guideline", "--specialty", "GIZ", "--link", "GIZ-01a#1",
             now="2020-01-01T10:00:00Z")  # fmt: skip
    desk.set("--file", "r.txt", "--type", "teaching")  # before any update took the bank's word
    desk.update("--bank", str(desk.bank))
    rec = desk.record("r.txt")
    assert (rec["type"], rec["specialty"]) == ("teaching", "GIZ") and "GIZ-01a#1" in rec["points"]
    assert desk.update("--bank", str(desk.bank))["new"] == []


T1, T2 = "2031-01-01T00:00:00Z", "2031-01-02T00:00:00Z"


@pytest.mark.parametrize(
    ("later", "earlier", "points", "subtopics"),
    [
        ({"unlink": ["A"]}, {"link": ["A#1"]}, [], ["B"]),
        ({"unlink": ["A"]}, {"link": ["A"]}, [], ["B"]),
        ({"link": ["A#1"]}, {"unlink": ["A"]}, ["A#1"], ["A", "B"]),
        ({"link": ["A"]}, {"unlink": ["A"]}, [], ["A", "B"]),
        ({"link": ["A"]}, {"link": ["A#1"]}, ["A#1", "A#2"], ["A", "B"]),
        ({"unlink": ["A#1"]}, {"link": ["A#1"]}, ["A#2"], ["A", "B"]),
        ({"unlink": ["B"]}, {"unlink": ["A"]}, [], []),
    ],
)
def test_of_two_words_on_the_same_place_the_later_one_holds(later, earlier, points, subtopics):
    lf = ei.lf
    for lines in ([(later, T2), (earlier, T1)], [(earlier, T1), (later, T2)]):
        doc = {"sha": "s", "subtopics": ["A", "B"], "points": ["A#2"]}
        for x, at in lines:  # one line at a time: as two runs would take them
            lf.correct_onto(doc, [dict(x, sha="s", at=at)])
        assert (doc.get("points", []), doc.get("subtopics", [])) == (points, subtopics)
        again = json.loads(json.dumps(doc))
        lf.correct_onto(again, [dict(x, sha="s", at=at) for x, at in lines])
        assert again == doc


def test_a_place_the_blueprint_has_dropped_is_named_and_stops_nothing(desk):
    desk.say("--type", "teaching", "--link", "GIZ-01a#1")
    bp = json.loads(desk.blueprint.read_text(encoding="utf-8"))
    bp["GIZ"]["subtopics"]["GIZ-01"]["GIZ-01a"]["label"] = "Old (retired)"
    desk.blueprint.write_text(json.dumps(bp), encoding="utf-8")
    said = desk.update("--bank", str(desk.bank))
    assert "r.txt: corrected to GIZ-01a#1, which the blueprint has not" in said["problems"]
    assert desk.record("r.txt")["type"] == "teaching"
    assert "GIZ-01a#1" not in desk.record("r.txt")["points"]
    assert desk.update("--bank", str(desk.bank))["problems"] == said["problems"][:-1]


@pytest.mark.parametrize("nth", [1, 2, 3, 4])
def test_a_move_cut_off_loses_no_claim_and_saying_it_again_ends_it(desk, monkeypatch, nth):
    before, args = desk.by_id(), ("--move", "GIZ-01a", "WID-01a#1", "--type", "guideline")
    n = [0]

    def put(path, text):
        n[0] += 1
        if n[0] == nth:
            raise OSError("disk full")
        real(path, text)

    real = lc.put
    with monkeypatch.context() as m, pytest.raises(OSError, match="disk full"):
        m.setattr(lc, "put", put)
        desk.say(*args)
    assert set(desk.by_id()) == set(before)
    assert desk.say(*args)["ok"]
    ids = [c["id"] for c in desk.claims()]
    assert sorted(ids) == sorted(before)
    assert desk.by_id()[desk.mine[1]]["point"] == "WID-01a#1"
    readings = [x for p in (desk.bank / "readings").rglob("*.jsonl")
                for x in p.read_text(encoding="utf-8").splitlines()]  # fmt: skip
    assert len(readings) == 3
    assert {x["id"] for x in desk.watch("due")["claims"]} == set(desk.mine)
