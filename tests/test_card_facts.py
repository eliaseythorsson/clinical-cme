"""No duplicate cards (issue #105, ADR 0017): the fact keys of the cards released so far are kept
in the ledger (`card_facts`) by `save`, so preparation never reads the deck; the plan gives the
author the keys alone, grouped by subject; the lint and `save` refuse a known key unless the card
is marked `update: yes`; an updated card keeps its key and restarts as new in the deck."""

import copy
import json
import os
from pathlib import Path

import examples
from examples import cme
from test_cards import (
    C_CARDS,
    Q_CARDS,
    card,
    checked,
    kit_c,
    kit_q,
    problems,
    with_cards,
)
from test_cards import (
    GRADES as CARD_GRADES,
)
from test_deck import core, page, round_card, round_files
from test_keys import CASE_KEY, GRADES, Q_KEYS
from test_work_folder import DAY, Round

FERRITIN = "ferritin/iron-deficiency/threshold"


def update(c):
    return c.replace("<!-- /card -->", "update: yes\n<!-- /card -->")


# ---- the lint ------------------------------------------------------------------------------------


def test_a_known_fact_key_is_refused_unless_the_card_is_an_update():
    # no index (a plan from before #105): no check
    assert problems(kq=kit_q(*Q_CARDS))[1] == []
    cards, found = cme.round_cards(
        {
            "sealed_questions.md": Q_KEYS,
            "sealed_case.md": CASE_KEY,
            "kit_questions.md": kit_q(*Q_CARDS),
        },
        known={FERRITIN},
    )
    assert len(found) == 1 and found[0].startswith(
        "kit_questions.md, card 1 (Q1): the learner already has"
    )
    assert (
        "update: yes" in found[0]
        and "ferritin" not in found[0].lower()
        and "CARD-SECRET" not in found[0]
    )
    assert [c.get("_repeat") for c in cards] == [True, False]
    # marked as an update: accepted
    _, found = cme.round_cards(
        {
            "sealed_questions.md": Q_KEYS,
            "sealed_case.md": CASE_KEY,
            "kit_questions.md": kit_q(update(Q_CARDS[0]), Q_CARDS[1]),
        },
        known={FERRITIN},
    )
    assert found == []
    # an update of a fact no card has: nothing to update
    _, found = cme.round_cards(
        {
            "sealed_questions.md": Q_KEYS,
            "sealed_case.md": CASE_KEY,
            "kit_questions.md": kit_q(update(Q_CARDS[0])),
        },
        known=set(),
    )
    assert len(found) == 1 and "marked 'update: yes', but no card has this fact key" in found[0]
    # 'update' takes 'yes' only
    _, found = problems(kq=kit_q(card("Q1", update="no")))
    assert len(found) == 1 and "'update' is 'yes' or left out" in found[0]


def test_the_plan_gives_the_author_the_known_keys_grouped_by_subject():
    st = {
        "card_facts": {
            FERRITIN: ["S0001"],
            "ferritin/inflammation/threshold": ["S0002"],
            "levetiracetam/status-epilepticus/dose": ["S0001", "S0003"],
        }
    }
    grouped = cme.card_facts_for_author(st)
    assert grouped == {
        "ferritin": ["inflammation/threshold", "iron-deficiency/threshold"],
        "levetiracetam": ["status-epilepticus/dose"],
    }
    assert cme.plan_fact_keys({"card_facts": grouped}) == set(st["card_facts"])
    assert cme.plan_fact_keys({}) is None
    # a round saved again does not repeat its own cards
    assert cme.card_fact_keys(st, exclude="S0002") == {
        FERRITIN,
        "levetiracetam/status-epilepticus/dose",
    }


def test_the_plan_lists_no_keys_with_flashcards_off():
    st = examples.load_ledger("mid_curriculum")
    st["card_facts"] = {FERRITIN: ["S0001"]}
    today = examples.today_of("mid_curriculum")
    on = cme.plan_round(copy.deepcopy(st), examples.plan_options(), today)
    assert on["card_facts"] == {"ferritin": ["iron-deficiency/threshold"]}
    st["config"].update(
        flashcards=False, set_by_learner=st["config"]["set_by_learner"] + ["flashcards"]
    )
    assert (
        cme.plan_round(st, examples.plan_options(), today)["card_facts"] == {}
    )  # no card is written


def test_keys_blocks_a_repeated_fact_from_the_plans_list(tmp_path):
    rnd = Round(tmp_path).setup()
    rnd.start(DAY, "--version", "5")
    plan = rnd.read_json("plan.json")
    assert plan["card_facts"] == {}  # nothing released yet
    plan["card_facts"] = {"ferritin": ["iron-deficiency/threshold"]}
    rnd.write("plan.json", json.dumps(plan))
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    r = rnd.run("keys", rnd.path, "--plan", os.path.join(rnd.path, "plan.json"), ok=False)
    out = json.loads(r.stdout)
    assert r.returncode == 1 and any(
        "the learner already has a card with this fact key" in p for p in out["problems"]
    )
    assert "CARD-SECRET" not in r.stdout
    rnd.write("kit_questions.md", kit_q(update(Q_CARDS[0]), Q_CARDS[1]))
    out = json.loads(
        rnd.run("keys", rnd.path, "--plan", os.path.join(rnd.path, "plan.json"), ok=False).stdout
    )
    assert not any("fact key" in p for p in out.get("problems") or [])


# ---- save keeps the index; a second round repeats nothing ---------------------------------------


def first_round(tmp_path):
    rnd = Round(tmp_path).setup()
    rnd.start(DAY, "--version", "5")
    rnd.play_to_feedback(GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    checked(rnd)
    return rnd


def second_round(rnd, kq, kc, today="2026-11-03"):
    rnd.publish()
    rnd.forget_job()
    rnd.start(today, "--version", "6")
    rnd.play_to_feedback(GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    rnd.write("kit_questions.md", kq)
    rnd.write("kit_case.md", kc)
    checked(rnd)
    return rnd


def test_save_keeps_the_fact_keys_and_the_next_round_repeats_none(tmp_path):
    rnd = first_round(tmp_path)
    rnd.save()
    ledger = rnd.read_json("publish", "data", "state.json")
    facts = {c.split("\nfact: ")[1].split("\n")[0] for c in Q_CARDS + C_CARDS}
    assert ledger["card_facts"] == {f: ["S0001"] for f in facts}
    assert "CARD-SECRET" not in json.dumps(ledger)  # keys only, never a card's text
    # saved again: the same index, the round's own cards are no repeats
    again = rnd.save()
    assert again["cards"]["released"] == 3 and "repeated" not in again["cards"]
    assert rnd.read_json("publish", "data", "state.json")["card_facts"] == ledger["card_facts"]
    # the next round: the plan lists the keys, grouped; one repeat, one update, one new fact
    second_round(
        rnd,
        kit_q(Q_CARDS[0], update(Q_CARDS[1])),
        kit_c(card("case", "secretitis/excision/depth", topic="GEN-11")),
    )
    plan = rnd.read_json("plan.json")
    assert plan["card_facts"] == {
        "ferritin": ["iron-deficiency/threshold"],
        "lumbar-puncture": ["thunderclap-headache/timing"],
        "secretitis": ["excision/margin"],
    }
    rnd.write(
        "evidence_case.md", "## Cards\n\n- secretitis/excision/depth | verified | Src | 2024\n"
    )
    out = rnd.run_json("--today", "2026-11-03", "save", "--work", rnd.path)
    assert out["cards"] == {
        "released": 2,
        "sealed": 0,
        "dropped": 0,
        "unchecked": 0,
        "repeated": 1,
        "updated": 1,  # and no `deck`: the cards went with the save, to the main page (ADR 0042)
    }
    assert any(
        "1 card(s) of the items graded were not released: the learner already has" in w
        for w in out["warnings"]
    )
    cards = rnd.read_json("publish", "data", "sessions", "S0002.json")["cards"]
    assert {c["fact"]: c["update"] for c in cards} == {
        "lumbar-puncture/thunderclap-headache/timing": True,
        "secretitis/excision/depth": False,
    }
    idx = rnd.read_json("publish", "data", "state.json")["card_facts"]
    assert idx[FERRITIN] == ["S0001"] and idx["lumbar-puncture/thunderclap-headache/timing"] == [
        "S0001",
        "S0002",
    ]
    assert idx["secretitis/excision/depth"] == ["S0002"]
    # the update reaches the deck under the same id as the card it rewrites
    rnd.write("B.md", "Reflection verbatim")
    closed = rnd.run_json(
        "--today",
        "2026-11-03",
        "close",
        "--work",
        rnd.path,
        "--reflection",
        json.dumps({"comfort": 4}),
        "--deck",
        json.dumps({"url": "https://claude.ai/x", "summary": None}),
    )
    sent = json.loads(Path(os.path.join(rnd.path, "publish", "cards", "S0002.json")).read_text())
    lp = next(c for c in sent["cards"] if c["fact"].startswith("lumbar"))
    assert lp["update"] is True and lp["id"] == cme.deck_card_id(
        "lumbar-puncture/thunderclap-headache/timing"
    )
    assert out["deck"]["cards"] >= 2 and "deck" not in closed["cards"]  # sent at the save


def test_start_never_reads_the_deck_for_the_index(tmp_path):
    # the author's list comes from the ledger: no deck file, no deck link needed
    rnd = first_round(tmp_path)
    rnd.save()
    second_round(rnd, kit_q(), kit_c())
    assert "ferritin" in rnd.read_json("plan.json")["card_facts"]
    assert not os.path.exists(os.path.join(rnd.path, "deck"))


def test_a_stopped_round_indexes_only_the_cards_it_released(tmp_path):
    # the case was never reached: its card stays sealed, so its fact is not the learner's yet
    rnd = Round(tmp_path).setup()
    stopped = dict(CARD_GRADES, items=CARD_GRADES["items"][:2], gaps=[])
    out = with_cards(rnd, grades=stopped).save()
    assert out["cards"]["sealed"] == 1
    idx = rnd.read_json("publish", "data", "state.json")["card_facts"]
    assert "secretitis/excision/margin" not in idx and idx[FERRITIN] == ["S0001"]


# ---- the deck: an update keeps its key and restarts as new --------------------------------------


def test_an_update_restarts_the_card_as_new_under_the_same_key(tmp_path):
    old = dict(round_card(1, session="S0001"), released="2026-11-01")
    upd = dict(
        round_card(1, session="S0004"),
        released="2026-11-20",
        cloze="Give {{c1::NEW mg}}.",
        update=True,
    )
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      let c = DeckCore.fromRound(%s, "2026-11-01", 0);
      c = DeckCore.review(c, 3, "2026-11-01", set);
      c = DeckCore.review(c, 3, "2026-11-04", set);
      const flagged = Object.assign({}, c, {flag: "wrong", suspended: "source_changed", retired: true});
      const upd = %s;
      const u = DeckCore.merge(flagged, upd, "2026-11-28", 2);
      const twice = DeckCore.merge(u, upd, "2026-11-29", 2);
      const older = DeckCore.merge(
        u, Object.assign({}, upd, {session: "S0002", released: "2026-11-10"}), "2026-11-29", 0);
      const plain = DeckCore.merge(c, Object.assign({}, upd, {update: false}), "2026-11-28", 0);
      const fresh = DeckCore.merge(null, upd, "2026-11-28", 0);
      [c, u, twice, older, plain, fresh.state]"""
        % (json.dumps(old), json.dumps(upd)),
    )
    before, u, twice, older, plain, fresh_state = out
    assert before["reps"] == 2 and before["state"] == "review"
    assert u["id"] == before["id"] and u["fact"] == before["fact"]  # same key, same id
    assert u["cloze"] == "Give {{c1::NEW mg}}." and u["session"] == "S0004"
    assert (u["state"], u["due"], u["reps"], u["lapses"], u["log"], u["s"]) == (
        "new",
        None,
        0,
        0,
        [],
        None,
    )
    assert (u["added"], u["updated"]) == ("2026-11-01", "2026-11-28")
    # retired on the old text, back in review with the new one; flag and suspension settled
    assert u["retired"] is False and u["flag"] is None and u["suspended"] is False
    assert twice is None and older is None and plain is None  # idempotent; never backwards
    assert fresh_state == "new"


def test_the_page_replaces_a_reviewed_card_with_its_update(tmp_path):
    first = round_files(tmp_path, {"S0001": [round_card(1)]})
    out = page(tmp_path, db={}, files=first, today="2026-11-20", actions=["show-answer", "rate-3"])
    cid = "cards/" + cme.deck_card_id("drug-1/setting/dose")
    assert out["db"][cid]["state"] == "review"
    upd = dict(
        round_card(1, session="S0002"),
        released="2026-11-27",
        cloze="Give {{c1::NEW mg}}.",
        update=True,
    )
    files = round_files(
        tmp_path, {"S0001": [round_card(1)], "S0002": [upd, round_card(2, session="S0002")]}
    )
    again = page(tmp_path, db=out["db"], files=files, today="2026-11-28")
    card = again["db"][cid]
    assert card["cloze"] == "Give {{c1::NEW mg}}." and card["state"] == "new" and card["log"] == []
    assert len([k for k in again["db"] if k.startswith("cards/")]) == 2  # replaced, not added
    assert again["ids"]["n-total"]["text"] == "2"
    # opened again, its summary lost (another device): the update is not applied twice
    db = dict(again["db"], **{"deck/summary": dict(again["db"]["deck/summary"], merged=[])})
    third = page(tmp_path, db=db, files=files, today="2026-11-28")
    assert not [w for w in third["writes"] if w.startswith("cards/")]
