# SPDX-License-Identifier: MIT
"""Issues #913 and #914: what a round cost to prepare, how its messages were filed and whether the
claims bank was there while grading go into its usage; what the web was read for is counted by page;
and a fact is looked for in the whole bank before a page is read for it. All text is made up."""

import json
import os

import pytest

from examples import cme
from test_claims_plan import learner
from test_claims_search import OWN, bundle, in_a_repository, say
from test_turn_prepare import Learner, lines, turn
from test_usage_record import entry, played


def unpacked(w):
    with open(w.p("publish", "data", "prepared.json"), encoding="utf-8") as fh:
        return cme.unpack(json.load(fh)["payload"])


# ---- what a preparation cost


def test_a_preparation_alone_carries_its_helpers_tokens_and_minutes(tmp_path):
    """An overnight preparation has no round's times: its cost went only into its report."""
    w = Learner(tmp_path / "w").setup(tmp_path)
    turn(w, "--store", w.store())
    path = w.p("next", cme.PREP_COST_FILE)
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["began"] = "2020-01-01T00:00:00Z"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    w.draft(lines(w.listed()))
    # the author's figure given twice (a call run again) counts once; the last checker's comes with
    # the call that packs the round
    kept = w.p("next", "evidence_case.md")
    os.rename(kept, w.p("aside.md"))
    for _ in range(2):
        turn(w, "--helper-tokens", "preparation:author:a1=400000")
    os.rename(w.p("aside.md"), kept)
    out = turn(w, "--helper-tokens", "preparation:checker:b2=50000")
    assert out["phase"] == "prepared"
    cost = unpacked(w)["plan"]["prepared"]["cost"]
    assert (cost["helpers"], cost["tokens"]) == (2, 450000) and cost["minutes"] > 1000000
    assert "450000" not in json.dumps(out)


def test_a_new_plan_starts_its_cost_anew(tmp_path):
    (tmp_path / "next").mkdir()
    cme.note_prep_cost(str(tmp_path), begin=True)
    cme.note_prep_cost(str(tmp_path), [("a", 5)])
    assert cme.prep_cost(str(tmp_path / "next")) == {
        "minutes": 0,
        "helpers": 1,
        "tokens": 5,
        "by_helper": [{"tokens": 5}],
        "sent_back": {},
    }
    cme.note_prep_cost(str(tmp_path), begin=True)
    assert cme.prep_cost(str(tmp_path / "next")) == {"minutes": 0, "sent_back": {}}


@pytest.mark.parametrize("text", [None, "not json", "[]", '{"began": "soon", "helpers": {}}'])
def test_a_cost_not_noted_or_damaged_is_no_cost_and_stops_nothing(tmp_path, text):
    (tmp_path / "next").mkdir()
    if text is not None:
        (tmp_path / "next" / cme.PREP_COST_FILE).write_text(text, encoding="utf-8")
    cme.note_prep_cost(str(tmp_path), [("a", 5)])
    assert cme.prep_cost(str(tmp_path / "next")) is None


def plan(work, sid="S0001", used=True, cost=None):
    made = {"used": used, "cost": cost or {"minutes": 32, "helpers": 3, "tokens": 700000}}
    path = os.path.join(work, cme.PLAN_FILE)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"session_id": sid, "prepared": made}, fh)


@pytest.mark.parametrize(
    "more, want",
    [
        ({}, True),
        ({"sid": "S0002"}, False),  # another round's plan
        ({"used": False}, False),  # set aside: this round was written at the session
        ({"cost": {"minutes": "many"}}, False),
    ],
)
def test_only_the_round_played_takes_the_cost(tmp_path, more, want):
    plan(str(tmp_path), **more)
    assert bool(cme.round_prep_cost(str(tmp_path), "S0001")) is want


# ---- in the round's usage and the statistics


def test_the_usage_holds_the_cost_the_copies_and_the_bank_and_stats_compares_them(tmp_path):
    t, _ = played(tmp_path)
    times = t.read_json("times.json")
    times.update(copies={"as_sent": 7, "typed": 4, "same": ["sent"]}, bank="came")
    t.write("times.json", json.dumps(times))
    plan(t.path)
    t.run_json("usage-note", "--work", t.path)
    t.publish()
    u = entry(t)["usage"]
    assert u["prepared"] == {"minutes": 32, "helpers": 3, "tokens": 700000}
    assert u["engine"]["copies"] == {"as_sent": 7, "typed": 4}
    assert u["engine"]["bank"] == "came"
    assert "host" not in u  # the round's own preparation is not what the app said of this chat
    assert cme.usage_problems(u) == []
    got = t.run_json("stats", "--work", t.path)["usage"]
    assert got["last"][-1]["prepared"]["tokens"] == 700000 and got["last"][-1]["bank"] == "came"
    med = next(iter(got["by_settings"].values()))
    assert med["prepared_tokens"] == 700000 and med["prepared_minutes"] == 32
    assert med["messages_copied"] == 7 and med["bank_came"] == "1 of 1"


@pytest.mark.parametrize(
    "rec",
    [
        {"prepared": []},
        {"prepared": {"minutes": -1}},
        {"prepared": {"colour": 1}},
        {"engine": {"bank": "perhaps"}},
        {"engine": {"copies": {"as_sent": "7"}}},
        {"engine": {"copies": 7}},
    ],
)
def test_a_record_out_of_shape_is_named(rec):
    assert cme.usage_problems(rec)


def test_whether_the_bank_came_is_noted_once_it_is_here_and_never_taken_back(tmp_path):
    w = learner(tmp_path)

    def note():
        with in_a_repository(w):
            cme.note_grading_bank(w.path)
        return w.read_json("times.json").get("bank")

    w.write("times.json", json.dumps({"session": "S0001", "stamps": []}))
    cme.note_grading_bank(w.path)
    assert "bank" not in w.read_json("times.json")  # a bank on the page: nothing to bring
    assert note() == "missing"
    bundle(w, [say("lib-1", "A sprocket turns.")], place="ann/another")
    assert note() == "missing"
    bundle(w, [say("lib-1", "A sprocket turns.")], place=OWN)
    assert note() == "came"
    os.remove(cme.claims_bundle_path(w.path))
    assert note() == "came"


# ---- what the web was read for


def block(n, cid, by, url="https://a.example/p"):
    return (
        "### %d. %s: A sprocket turns.\n**Status:** confirmed\n**Source:** Body, Title — %s\n"
        "**Settled by:** %s\n" % (n, cid, url, by)
    )


def test_pages_are_counted_once_and_a_bank_claim_read_again_apart():
    text = "\n".join(
        [
            block(1, "qc1", "web"),
            block(2, "qc2", "web", "https://a.example/p#s2"),
            block(3, "cc1", "web", "https://b.example/q"),
            block(4, "whl-1a2b", "web", "https://b.example/q"),
            block(5, "whl-3c4d", "bank", "https://c.example/r"),
            "Checked: 2026-01-01, 5 claims, 0 not verified\nKeys contradicted: 0\n",
        ]
    )
    assert cme.settled_web([text]) == {"new": 3, "bank_again": 1, "pages": 2}
    assert cme.settled_web(["", None]) is None


# ---- a fact looked for in the bank


BANK = [
    say("lib-1", "In widget jam, the sprocket torque should be checked hourly at first."),
    say("lib-2", "In widget jam, oil is given at 5 ml/h.", point="GI-02a"),
    say("lib-3", "In gadget failure, the sprocket torque should be checked hourly at first."),
    say("lib-4", "In widget jam, the sprocket torque is checked hourly.", "withdrawn"),
] + [say("pad-%d" % n, "Unrelated thing number %d is painted blue." % n) for n in range(60)]


def facts(w, *texts, ok=True, finds=()):
    argv = ["claims-search", "--work", w.path, "--subjects", w.p("subjects.json")]
    for f in finds:
        argv += ["--find", f]
    for f in texts:
        argv += ["--fact", f]
    with in_a_repository(w):
        r = w.run(*argv, ok=ok)
    return json.loads(r.stdout)


def test_a_fact_finds_the_claim_that_says_it_and_names_what_others_lack(tmp_path):
    w = learner(tmp_path)
    bundle(w, BANK)
    out = facts(w, "In widget jam the sprocket torque is checked hourly at first.")["searches"][0]
    got = [c["id"] for c in out["claims"]]
    assert got[0] == "lib-1" and "lacks" not in out["claims"][0]
    assert "lib-4" not in got  # withdrawn: never given
    third = next(c for c in out["claims"] if c["id"] == "lib-3")
    assert {"widget", "jam"} <= set(third["lacks"])
    assert "read no page" in out["say"] and "subjects" not in out


def test_a_fact_the_bank_lacks_sends_the_author_on(tmp_path):
    w = learner(tmp_path)
    bundle(w, BANK)
    out = facts(w, "Moonlight tarnishes copper kettles overnight.")["searches"][0]
    assert out["claims"] == [] and out["found"] == 0 and "web" in out["say"]


def test_facts_and_searches_go_in_one_call_and_each_keeps_its_answer(tmp_path):
    w = learner(tmp_path)
    bundle(w, BANK)
    out = facts(w, "In widget jam oil is given at 5 ml/h.", finds=["widget jam"])["searches"]
    assert out[0]["find"] == "widget jam" and out[1]["fact"].startswith("In widget jam oil")
    assert out[1]["claims"][0]["id"] == "lib-2"


def test_a_fact_may_be_a_sentence_but_not_a_page(tmp_path):
    w = learner(tmp_path)
    bundle(w, BANK)
    assert facts(w, "a widget jam " * 30)["ok"] is True
    assert facts(w, "a widget jam " * 60, ok=False)["ok"] is False
