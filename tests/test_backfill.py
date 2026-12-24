"""Cards from past rounds (issue #110): a command any learner can run once. It selects past items
with a stored key and stem (their round's session document holds the part as presented and the
feedback as sent), limited to open gaps and recurring decisions; the author writes cards, the
checker gives the verdicts (evidence_check.md §8), and `finish-backfill` releases the verified
ones under a round's caps and fact-key rules, queued in the deck behind the rounds' new cards.
It reads nothing of a prepared round, and running it twice adds nothing."""

import copy
import json
import os
import shutil
from pathlib import Path

import examples
from conftest import Work
from examples import cme
from test_cards import card, verdicts
from test_deck import core, page, round_card, round_files

LEDGER = "mid_curriculum"
TODAY = "2026-10-28"
DECK = {"url": "https://claude.ai/artifact/deck-1", "summary": None}


def transcript(
    sid, questions="Q1. A stem with its options.", feedback="Feedback as sent, with the key."
):
    return (
        "### Questions — as presented\n\n%s\n\n### Your answers — questions (verbatim)\n\nB\n\n"
        "### Case — as presented\n\nA case for %s.\n\n### Your answers — case (verbatim)\n\nx\n\n"
        "### Feedback (as sent)\n\n%s\n" % (questions, sid, feedback)
    )


def session_doc(sid, **kw):
    return {
        "id": sid,
        "date": "2026-10-01",
        "title": "t",
        "summary": "s",
        "tags": [],
        "topics": [],
        "score": 3,
        "format": "unfolding",
        "drill": None,
        "transcript": transcript(sid, **kw),
        "closing": None,
        "reflected": True,
    }


class Backfill(Work):
    def setup(self, st=None, docs=True, page_store=False, prepared=None):
        st = st or examples.load_ledger(LEDGER)
        os.makedirs(self.store("data", "sessions"), exist_ok=True)
        self.write_ledger(st)
        if docs:
            for s in st["sessions"] + st["previous"]:
                self.write(
                    os.path.join("store", "data", "sessions", "%s.json" % s["id"]),
                    session_doc(s["id"]),
                )
        if prepared is not None:
            self.write(os.path.join("store", "data", "prepared.json"), prepared)
        extra = ("--version", "7") if page_store else ()
        self.run_json(
            "--today", TODAY, "open", "--work", self.path, "--store", self.store(), *extra
        )
        return self

    def backfill(self, *extra):
        return self.run_json("--today", TODAY, "backfill", "--work", self.path, *extra)

    def plan(self):
        return self.read_json("backfill", "plan.json")

    def write_cards(self, cards, evidence=None):
        self.write(os.path.join("backfill", "kit_backfill.md"), "## Cards\n\n" + "\n".join(cards))
        facts = [c.split("\nfact: ")[1].split("\n")[0] for c in cards]
        self.write(
            os.path.join("backfill", "evidence_backfill.md"),
            evidence if evidence is not None else verdicts(*facts),
        )

    def finish(self, *extra, ok=True):
        r = self.run("--today", TODAY, "finish-backfill", "--work", self.path, *extra, ok=ok)
        return json.loads(r.stdout)


def cards_for(plan, per_item=1, start=0):
    """Cards for the plan's items, each with its item's topic among its tags and a new fact key."""
    out = []
    for i in plan["items"]:
        for k in range(per_item):
            out.append(
                card(
                    i["id"], "drug-%s/past/fact-%d" % (i["id"].lower(), start + k), topic=i["topic"]
                )
            )
    return out


# ---- selection: open gaps and recurring decisions, from the ledger alone ----------------------------


def ledger_with(sessions, gaps=(), topics=None):
    st = examples.load_ledger(LEDGER)
    st["sessions"], st["previous"], st["gaps"] = sessions, [], list(gaps)
    if topics:
        st["topics"].update(topics)
    return st


def sess(sid, date, *items):
    return {
        "id": sid,
        "date": date,
        "items": [dict({"mastery": 3, "stem": "stem %s" % sid}, **it) for it in items],
    }


def picked(st):
    got, skipped = cme.backfill_candidates(st)
    return [(p["why"], p["item"]["session"], p["item"]["topic"]) for p in got], skipped


def test_an_open_gap_takes_the_items_on_its_topic_from_the_day_it_opened_the_two_most_recent():
    st = ledger_with(
        [
            sess("S0001", "2026-10-01", {"type": "mcq", "topic": "HEME-04"}),
            sess("S0002", "2026-10-05", {"type": "mcq", "topic": "HEME-04"}),
            sess("S0003", "2026-10-07", {"type": "focused", "topic": "HEME-04"}),
            sess(
                "S0004",
                "2026-10-09",
                {"type": "case", "topic": "HEME-04"},
                {"type": "mcq", "topic": "GI-02"},
            ),
        ],
        gaps=[
            {"id": "G0001", "topic": "HEME-04", "gap": "the reversal agent", "opened": "2026-10-05"}
        ],
    )
    got, _ = picked(st)
    # three rounds since the gap opened: the two most recent; the round before it does not count
    assert got[:2] == [("gap", "S0004", "HEME-04"), ("gap", "S0003", "HEME-04")]
    assert ("gap", "S0001", "HEME-04") not in got and all(t != "GI-02" for _, _, t in got)
    assert cme.backfill_candidates(st)[0][0]["gap"] == "the reversal agent"


def test_a_gap_on_a_sub_topic_takes_only_items_of_that_sub_topic_or_naming_none():
    st = ledger_with(
        [
            sess(
                "S0001", "2026-10-01", {"type": "mcq", "topic": "HEME-04", "subtopic": "HEME-04a"}
            ),
            sess(
                "S0002", "2026-10-02", {"type": "mcq", "topic": "HEME-04", "subtopic": "HEME-04b"}
            ),
        ],
        gaps=[{"id": "G0001", "topic": "HEME-04", "subtopic": "HEME-04a", "opened": "2026-10-01"}],
    )
    assert picked(st)[0] == [("gap", "S0001", "HEME-04")]


def test_a_recurring_decision_is_one_tested_in_three_rounds_or_more():
    two = ledger_with(
        [sess("S000%d" % n, "2026-10-0%d" % n, {"type": "mcq", "topic": "GI-02"}) for n in (1, 2)]
    )
    assert picked(two)[0] == []
    # twice in one round is still two rounds
    two["sessions"][1]["items"].append({"type": "focused", "topic": "GI-02", "mastery": 3})
    assert picked(two)[0] == []
    three = ledger_with(
        [
            sess("S000%d" % n, "2026-10-0%d" % n, {"type": "mcq", "topic": "GI-02"})
            for n in (1, 2, 3)
        ]
    )
    assert picked(three)[0] == [("recurring", "S0003", "GI-02"), ("recurring", "S0002", "GI-02")]
    # with sub-topics, one decision is one sub-topic: three rounds on the topic split two ways do not recur
    split = copy.deepcopy(three)
    for s, sub in zip(split["sessions"], ("GI-02a", "GI-02a", "GI-02b")):
        s["items"][0]["subtopic"] = sub
    assert picked(split)[0] == []


def test_basis_questions_carded_rounds_stopped_and_retired_topics_are_left_out():
    rounds = [
        sess("S000%d" % n, "2026-10-0%d" % n, {"type": "mcq", "topic": "GI-02"})
        for n in (1, 2, 3, 4)
    ]
    st = ledger_with(copy.deepcopy(rounds))
    st["sessions"][3]["items"][0].update(type="focused", basis=True)
    st["card_facts"] = {"x/y/z": ["S0003"]}  # S0003 released cards already
    got, skipped = picked(st)
    assert got == []  # two rounds left: no longer a recurring decision
    assert skipped["basis"] == 1 and skipped["carded"] == 1
    st = ledger_with(copy.deepcopy(rounds))
    st["topics"]["GI-02"]["stopped"] = "2026-10-05"
    got, skipped = picked(st)
    assert got == [] and skipped["topic"] == 4


def test_an_established_learner_gets_a_few_dozen_cards_at_most():
    st = examples.load_ledger(LEDGER)
    got, _ = cme.backfill_candidates(st)
    assert len(got) >= 10 and got[0]["why"] == "gap"
    assert cme.BACKFILL_CARDS_MAX == {"full": 40, "economy": 20} and cme.BACKFILL_ITEMS_MAX == 20


def test_a_stored_key_and_stem_is_the_part_as_presented_and_the_feedback_as_sent():
    assert cme.stored_key_and_stem(session_doc("S1"), "mcq") and cme.stored_key_and_stem(
        session_doc("S1"), "case"
    )
    assert not cme.stored_key_and_stem(session_doc("S1", feedback="None."), "mcq")
    assert not cme.stored_key_and_stem(session_doc("S1", questions="None."), "focused")
    assert not cme.stored_key_and_stem(
        session_doc("S1", feedback="[Not reproduced verbatim — summary: …]"), "case"
    )
    assert not cme.stored_key_and_stem({"id": "S1", "transcript": ""}, "mcq")
    # the short questions' own feedback is enough for them, not for the case
    doc = {
        "transcript": "### Questions — as presented\n\nQ\n\n### Feedback — questions (as sent)\n\nkey\n"
    }
    assert cme.stored_key_and_stem(doc, "mcq") and not cme.stored_key_and_stem(doc, "case")


# ---- the job --------------------------------------------------------------------------------------


def test_the_session_documents_are_read_first_and_items_without_a_stored_key_are_skipped(tmp_path):
    w = Backfill(tmp_path).setup(docs=False)
    out = w.backfill()
    assert (
        out["ready"] is False
        and out["read"]
        and all(p.startswith("data/sessions/S") for p in out["read"])
    )
    assert not os.path.exists(w.p("backfill"))
    # read: S0010 without its feedback, S0008 not in the store; the rest as stored
    for s in examples.load_ledger(LEDGER)["sessions"]:
        if s["id"] == "S0008":
            continue
        doc = session_doc(s["id"], feedback="None." if s["id"] == "S0010" else "Key as sent.")
        w.write(os.path.join("store", "data", "sessions", "%s.json" % s["id"]), doc)
    out = w.backfill("--read")
    assert (
        out["ready"] is True
        and out["skipped"]["no_key"] >= 1
        and out["skipped"]["no_document"] >= 1
    )
    plan = w.plan()
    assert {"S0008", "S0010"}.isdisjoint({i["session"] for i in plan["items"]})
    assert out["items"] == len(plan["items"]) <= cme.BACKFILL_ITEMS_MAX
    assert all(os.path.isfile(w.p("backfill", i["source"])) for i in plan["items"])
    assert plan["max_cards"] == 40 and plan["card_caps"] == {"mcq": 8, "focused": 15, "case": 25}


def test_the_output_names_no_topic(tmp_path):
    w = Backfill(tmp_path).setup()
    text = w.run("--today", TODAY, "backfill", "--work", w.path).stdout
    topics = {i["topic"] for i in w.plan()["items"]}
    assert topics and not any(t in text for t in topics) and "gap" not in text.lower()


def test_a_prepared_round_is_neither_read_nor_changed(tmp_path):
    secret = {"v": 1, "gen": 3, "payload": "HEME-04 CARD-SECRET", "plan": {"topics": ["TOX-03"]}}
    a = Backfill(tmp_path / "a").setup()
    b = Backfill(tmp_path / "b").setup(prepared=secret)
    a.backfill()
    b.backfill()

    def strip(p):
        return dict(p, work=None, write=None, evidence=None)

    assert strip(a.plan()) == strip(b.plan())
    b.write_cards(cards_for(b.plan()))
    out = b.finish()
    assert "data/prepared.json" not in [f["as"] for f in out["files"]]


def test_flashcards_off_refuses(tmp_path):
    st = examples.load_ledger(LEDGER)
    st["config"].update(
        flashcards=False, set_by_learner=list(st["config"]["set_by_learner"]) + ["flashcards"]
    )
    w = Backfill(tmp_path).setup(st=st)
    out = w.backfill()
    assert (
        out["backfill"] is False
        and out["why"] == "flashcards_off"
        and not os.path.exists(w.p("backfill"))
    )


def test_economy_caps_the_items_and_the_total(tmp_path):
    st = examples.load_ledger(LEDGER)
    st["config"]["usage"] = "economy"
    w = Backfill(tmp_path).setup(st=st)
    w.backfill()
    assert w.plan()["max_cards"] == 20 and w.plan()["card_caps"] == {
        "mcq": 5,
        "focused": 8,
        "case": 13,
    }


def test_a_round_under_way_in_the_work_folder_is_refused(tmp_path):
    w = Backfill(tmp_path).setup()
    w.write("plan.json", {"x": 1})
    r = w.run("--today", TODAY, "backfill", "--work", w.path, ok=False)
    assert r.returncode == 2 and "a round is under way" in r.stdout


def test_the_cards_are_checked_deduped_capped_and_released_once(tmp_path):
    st = examples.load_ledger(LEDGER)
    st["card_facts"] = {"known/past/fact": ["S0099"], "old/statement": ["S0099"]}
    st["deck"] = {"deleted": ["old/statement"]}  # #758: its facts are not remade from past rounds
    w = Backfill(tmp_path).setup(st=st)
    w.backfill()
    plan = w.plan()
    assert plan["card_facts"] == {"known": ["past/fact"], "old": ["statement"]}
    first, second = plan["items"][0], plan["items"][1]
    cards = cards_for(plan)
    cards.append(
        card(first["id"], "known/past/fact", topic=first["topic"])
    )  # a fact the learner has
    cards.append(card(second["id"], "drug-x/past/other", topic="NOT-ITS-TOPIC"))  # malformed
    cards.append(
        card(first["id"], "drug-dropped/past/fact", topic=first["topic"])
    )  # dropped by the checker
    facts = [c.split("\nfact: ")[1].split("\n")[0] for c in cards_for(plan)]
    evidence = (
        verdicts(*facts)
        + "- drug-dropped/past/fact | dropped | contradicted: x | tried: y (reached)\n"
    )
    w.write_cards(cards, evidence=evidence)
    lint = w.run("--today", TODAY, "backfill", "--work", w.path, "--lint", ok=False)
    found = json.loads(lint.stdout)["problems"]
    assert lint.returncode == 1 and any("already has a card" in p for p in found)
    assert (
        any("'tags' does not hold its item's topic id" in p for p in found)
        and "CARD-SECRET" not in lint.stdout
    )
    out = w.finish()
    assert out["cards"] == {
        "released": len(plan["items"]),
        "dropped": 1,
        "unchecked": 0,
        "repeated": 1,
        "left_out": 1,
    }
    ledger = w.read_json("publish", "data", "state.json")
    assert dict(ledger["card_backfill"], job=None) == {
        "date": TODAY,
        "items": len(plan["items"]),
        "cards": len(plan["items"]),
        "job": None,
    }
    assert set(facts) <= set(ledger["card_facts"]) and all(
        ledger["card_facts"][f] == ["backfill"] for f in facts
    )
    assert ledger["card_facts"]["known/past/fact"] == ["S0099"]
    anki = Path(out["anki"]).read_text(encoding="utf-8")
    assert anki.count("\n") - 6 == len(plan["items"]) and "clinical-cme::gap" not in anki
    # run again in the same job: the same result
    again = w.finish()
    assert (
        again["cards"] == out["cards"]
        and w.read_json("publish", "data", "state.json")["card_facts"] == ledger["card_facts"]
    )
    # a new job on the store as saved: nothing more
    w.publish()
    shutil.rmtree(w.p("backfill"))
    w.run_json("--today", TODAY, "open", "--work", w.path, "--store", w.store())
    out = w.backfill()
    assert out["backfill"] is False and out["why"] == "done" and not os.path.exists(w.p("backfill"))
    w.write("backfill/plan.json", plan)
    w.write_cards(cards_for(plan, start=5))
    r = w.run("--today", TODAY, "finish-backfill", "--work", w.path, ok=False)
    assert r.returncode == 2 and "adds nothing" in r.stdout


def test_more_cards_than_an_items_cap_or_the_total_are_left_out(tmp_path):
    w = Backfill(tmp_path).setup()
    w.backfill()
    plan = w.plan()
    mcq = next(i for i in plan["items"] if i["type"] == "mcq")
    cards = [card(mcq["id"], "drug-cap/past/fact-%d" % k, topic=mcq["topic"]) for k in range(9)]
    w.write_cards(cards)
    out = w.finish()
    assert out["cards"]["released"] == 8 and out["cards"]["left_out"] == 1
    plan["max_cards"] = 2
    w.write("backfill/plan.json", plan)
    assert w.finish()["cards"]["released"] == 2


def test_a_card_without_a_verdict_sends_the_checker_back_once(tmp_path):
    w = Backfill(tmp_path).setup()
    w.backfill()
    cards = cards_for(w.plan())
    w.write_cards(cards, evidence="## Cards\n\n")
    out = w.finish()
    assert (
        out["released"] is False
        and out["recheck"] == ["evidence_backfill.md"]
        and "files" not in out
    )
    out = w.finish("--revised")
    assert out["cards"]["released"] == 0 and out["cards"]["unchecked"] == len(cards)


def test_a_page_store_sends_them_to_the_deck_marked_backfill(tmp_path):
    w = Backfill(tmp_path).setup(
        dict(examples.load_ledger(LEDGER), deck={"home": "own"}), page_store=True
    )
    w.backfill()
    plan = w.plan()
    w.write_cards(cards_for(plan))
    r = w.run("--today", TODAY, "finish-backfill", "--work", w.path, ok=False)
    assert r.returncode == 2 and "--deck" in r.stdout
    out = w.finish("--deck", json.dumps(DECK))
    sent = {f["as"]: f["path"] for f in out["deck"]["files"]}
    assert set(sent) == {"index.html", "cards/index.json", "cards/backfill.json"}
    assert json.loads(Path(sent["cards/index.json"]).read_text())["sessions"] == ["backfill"]
    got = json.loads(Path(sent["cards/backfill.json"]).read_text())["cards"]
    assert len(got) == len(plan["items"]) and all(
        c["backfill"] is True and c["from_gap"] is False for c in got
    )
    assert all(c["session"] in {i["session"] for i in plan["items"]} for c in got)
    # ordered by the round they come from, never by why the item was chosen
    assert [c["session"] for c in got] == sorted(c["session"] for c in got)
    assert out["deck"]["cards"] == len(got)
    ledger = w.read_json("publish", "data", "state.json")
    assert "backfill" in ledger["deck"]["sessions"] and ledger["deck"]["url"] == DECK["url"]


# ---- the deck: behind the rounds' new cards -------------------------------------------------------


def test_the_deck_queues_cards_from_past_rounds_behind_the_rounds_new_cards(tmp_path):
    old = [
        dict(round_card(n, session="S0003"), backfill=True, released="2026-11-01") for n in range(3)
    ]
    new = [dict(round_card(10 + n, session="S0012"), released="2026-11-20") for n in range(2)]
    gap = [dict(round_card(20, session="S0012", gap=True), released="2026-11-20")]
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      const cards = %s.map((c, n) => DeckCore.fromRound(c, "2026-11-20", n));
      DeckCore.queue(cards, "2026-11-28", set).map(c => [c.id, c.backfill])"""
        % json.dumps(old + new + gap),
    )
    ids = [i for i, _ in out]
    assert ids[0] == gap[0]["id"] and ids[1:3] == [c["id"] for c in new]
    assert ids[3:] == [c["id"] for c in old] and [b for _, b in out] == [
        False,
        False,
        False,
        True,
        True,
        True,
    ]


def test_the_deck_page_merges_the_backfill_file_once(tmp_path):
    files = round_files(tmp_path, {"backfill": [dict(round_card(1), backfill=True)]})
    first = page(tmp_path, db={}, files=files)
    stored = [v for k, v in first["db"].items() if k.startswith("cards/")]
    assert len(stored) == 1 and stored[0]["backfill"] is True
    assert first["db"]["deck/summary"]["merged"] == ["backfill"]
    again = page(tmp_path, db=first["db"], files=files)
    assert not [x for x in again["writes"] if x.startswith("cards/")]


# ---- one fact key, one card; caps in force; once across jobs (review of #129) ---------------------


def test_two_cards_on_one_fact_key_release_the_first_only(tmp_path):
    w = Backfill(tmp_path).setup()
    w.backfill()
    plan = w.plan()
    a, b = plan["items"][0], plan["items"][1]
    w.write_cards(
        [
            card(a["id"], "drug-twin/past/fact", topic=a["topic"]),
            card(b["id"], "drug-twin/past/fact", topic=b["topic"]),
        ]
    )
    lint = w.run("--today", TODAY, "backfill", "--work", w.path, "--lint", ok=False)
    assert lint.returncode == 1 and "one fact key, one card" in lint.stdout
    out = w.finish()
    assert out["cards"]["released"] == 1 and out["cards"]["repeated"] == 1
    assert any("released earlier in this backfill" in x for x in out["warnings"])
    anki = Path(out["anki"]).read_text(encoding="utf-8")
    assert anki.count("\n") - 6 == 1
    assert w.read_json("publish", "data", "state.json")["card_facts"]["drug-twin/past/fact"] == [
        "backfill"
    ]


def test_economy_set_after_the_selection_caps_the_release(tmp_path):
    w = Backfill(tmp_path).setup()
    w.backfill()
    plan = w.plan()
    assert plan["max_cards"] == 40
    w.run_json("--today", TODAY, "settings", "--work", w.path, "--config", '{"usage": "economy"}')
    mcq = next(i for i in plan["items"] if i["type"] == "mcq")
    w.write_cards(
        [card(mcq["id"], "drug-eco/past/fact-%d" % k, topic=mcq["topic"]) for k in range(6)]
    )
    out = w.finish()
    assert out["cards"]["released"] == 5 and out["cards"]["left_out"] == 1  # Economy: 5 per MCQ


def test_a_second_job_on_an_older_read_adds_nothing_when_applied_again(tmp_path):
    """Two jobs ran the backfill on the same read of the store; the first published. The second's
    publish applies it again on the store as saved, where the cards were made: refused."""
    a = Backfill(tmp_path / "a").setup()
    b = Backfill(tmp_path / "b")
    os.makedirs(b.path)
    b.run_json("--today", TODAY, "open", "--work", b.path, "--store", a.store())
    for w in (a, b):
        w.backfill()
        w.write_cards(cards_for(w.plan()))
        w.finish()
    a.publish()
    made = json.loads(Path(a.store("data", "state.json")).read_text())["card_backfill"]
    r = b.run("publish", "--work", b.path, "--to", a.store(), ok=False)
    assert r.returncode != 0 and "adds nothing" in r.stdout + r.stderr
    assert json.loads(Path(a.store("data", "state.json")).read_text())["card_backfill"] == made


def test_a_feedback_that_opens_with_a_heading_of_its_own_still_counts_as_stored():
    """The feedback's own `### ` heading ended its section before it began: the round's items were
    passed over as if the log did not hold their key."""

    doc = {
        "transcript": "### Questions — as presented\n\nQ1.\n\n### Your answers — questions (verbatim)\n\n"
        "### Feedback (as sent)\nmy words\n\n### Case - as presented\n\nA patient.\n\n"
        "### Feedback (as sent)\n\n### Case\n\nThe key.\n\n### Notes\n"
    }
    assert cme.stored_key_and_stem(doc, "mcq") and cme.stored_key_and_stem(doc, "case")
    parts = cme.transcript_parts(doc["transcript"])
    assert parts["feedback (as sent)"].endswith("### Case\n\nThe key.") and parts["notes"] == ""
    assert parts["feedback (as sent)"].startswith("my words")  # a heading met twice: both kept
    doc["transcript"] = doc["transcript"].replace("Q1.", "None.").replace("The key.", "")
    assert not cme.stored_key_and_stem(doc, "mcq")
