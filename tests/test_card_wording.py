# SPDX-License-Identifier: MIT
"""A waiting card whose own text does not say what its claims do (#841, after the reviews of #840 and
#841): no signature releases it, so the close asks for none and says why it waits; the next preparation
gives it back to the author once, to be worded anew from the claim. And, for a claim with one figure, a
sentence that lets two drugs or two verbs change partners is such a text. Widgets only."""

import json
import os

import pytest

import examples
import test_own_bank
from examples import cme
from second_reading import verdict_line
from test_cards import card
from test_cards_waiting import bank_of
from test_claims_submit import PLAYED_DAY, save
from test_deck_signing import SINCE
from test_finish_prepare import DAY, Next
from test_live_findings import close
from test_own_bank import Page, prepare_next
from test_signing_page import DOSE, SIGNING, dose_round
from test_unsigned_cards import ONE, dose, judged, one

FACT = "widgetol/adults/dose"
DAY2 = "2026-11-04"
OFF = "Give widgetol {{c1::50 mg}} once daily to adults."
FITS = "Give widgetol {{c1::5 mg}} once daily to adults."


# ---------------------------------------------------------------- the order of the words

SWITCH = "Stop widgetol and start sprocketol in adults when potassium is above 5.5 mmol/L."
GIVE = "Give widgetol 5 mg once daily by mouth to adults."


@pytest.mark.parametrize("how", ["signed", "read", "said"])
@pytest.mark.parametrize(
    "statement, text, goes",
    [
        (SWITCH, SWITCH, True),
        (SWITCH, "Start widgetol and stop sprocketol" + SWITCH[34:], False),
        (SWITCH, "Stop sprocketol and start widgetol" + SWITCH[34:], False),
        (SWITCH, "Start sprocketol and stop widgetol" + SWITCH[34:], False),
        (SWITCH, "Stop sprocketol" + SWITCH[34:], False),
        (
            SWITCH,
            "When potassium is above 5.5 mmol/L, start widgetol and stop sprocketol in adults.",
            False,
        ),
        (
            SWITCH,
            "When potassium is above 5.5 mmol/L, stop widgetol and start sprocketol in adults.",
            True,
        ),
        (
            SWITCH,
            "In adults, stop widgetol and start sprocketol when potassium is above 5.5 mmol/L.",
            True,
        ),
        (GIVE, "In adults, give widgetol 5 mg once daily.", True),
        (GIVE, "Give adults widgetol 5 mg once daily by mouth.", True),
        (GIVE, "Give widgetol 5 mg once daily to adults.", True),
        (
            "Switch from widgetol to sprocketol above 5.5 mmol/L.",
            "Switch from sprocketol to widgetol above 5.5 mmol/L.",
            False,
        ),
        (
            "Widgetol increases bleeding and reduces stroke by 5%.",
            "Widgetol reduces bleeding and increases stroke by 5%.",
            False,
        ),
        (
            "Widgetol is preferred to sprocketol above 5.5 mmol/L.",
            "Sprocketol is preferred to widgetol above 5.5 mmol/L.",
            False,
        ),
        (
            "Give widgetol to women before sprocketol 5 mg.",
            "Give sprocketol to women before widgetol 5 mg.",
            False,
        ),
    ],
)
def test_with_one_figure_no_two_drugs_or_verbs_change_partners(how, statement, text, goes):
    assert cme.text_holds(text, [(how, statement)]) is goes


BOTH = "Give widgetol for stroke and sprocketol for bleeding at 5 mg."
LEVEL = (
    "Give widgetol in heart failure and sprocketol in asthma when potassium is above 5.5 mmol/L."
)


@pytest.mark.parametrize("how", ["signed", "read", "said"])
@pytest.mark.parametrize(
    "statement, text, goes",
    [
        # a clause left out takes nothing with it that has an owner of its own
        (BOTH, "Give widgetol for bleeding at 5 mg.", False),
        (LEVEL, "Give widgetol in asthma when potassium is above 5.5 mmol/L.", False),
        (BOTH.replace(" and ", " then "), "Give widgetol for bleeding at 5 mg.", False),
        (BOTH.replace(" and ", " – "), "Give widgetol for bleeding at 5 mg.", False),
        (BOTH.replace(" and ", " and for asthma "), "Give widgetol for asthma at 5 mg.", False),
        (BOTH, "Give widgetol and sprocketol for bleeding at 5 mg.", False),
        # nor does a clause that moves
        (BOTH, "For bleeding at 5 mg, give widgetol.", False),
        (LEVEL, "When potassium is above 5.5 mmol/L, give widgetol in asthma.", False),
        (
            "In stroke give widgetol 5 mg, in bleeding give sprocketol.",
            "In bleeding, give widgetol 5 mg.",
            False,
        ),
        (
            "Give widgetol 5 mg and in bleeding, monitor potassium.",
            "In bleeding, give widgetol 5 mg.",
            False,
        ),
        # `and` left out, and the end of a sentence after a clause left out
        (
            "Give widgetol 5 mg and in bleeding give sprocketol.",
            "Give widgetol 5 mg in bleeding.",
            False,
        ),
        (
            "Give widgetol 5 mg for stroke, in bleeding give sprocketol.",
            "Give widgetol 5 mg in bleeding.",
            False,
        ),
        # nor the people
        (
            "Give widgetol for stroke at 5 mg and sprocketol to adults.",
            "Give adults widgetol 5 mg.",
            False,
        ),
        (
            "Give widgetol for stroke at 5 mg and sprocketol to adults.",
            "In adults, give widgetol 5 mg.",
            False,
        ),
        (
            "Stop widgetol in adults and start sprocketol 5 mg.",
            "Stop widgetol and start sprocketol 5 mg in adults.",
            False,
        ),
        (
            "Stop widgetol in adults with food and start sprocketol 5 mg.",
            "In adults, stop widgetol with food and start sprocketol 5 mg.",
            False,
        ),
        (
            "Stop widgetol with food and start sprocketol in adults when potassium is above 5.5 mmol/L.",
            "Stop widgetol in adults with food and start sprocketol when potassium is above 5.5 mmol/L.",
            False,
        ),
        # what is still the claim's own
        (BOTH, BOTH, True),
        (LEVEL, LEVEL, True),
        (BOTH, "Sprocketol for bleeding at 5 mg.", True),
        ("Give widgetol for stroke at 5 mg with food.", "Give widgetol at 5 mg with food.", True),
    ],
)
def test_a_clause_left_out_or_moved_never_gives_a_drug_anothers_patients(
    how, statement, text, goes
):
    assert cme.text_holds(text, [(how, statement)]) is goes


# ---------------------------------------------------------------- the close, and the preparation


def waiting(cloze, **more):
    held = one(FACT, made="2026-12-19", **more)
    held["card"] = dict(held["card"], cloze=cloze, context="The recommendation.")
    return held


def test_the_close_asks_nobody_to_sign_a_claim_he_has_signed(tmp_path):
    """The card names no claim's text (no page to sign on), so only the preparation can tell."""
    st = {"cards_waiting": [waiting(OFF)], "config": {"claims_first": True}}
    counts, doc = judged(tmp_path, bank_of(dose("signed", statement=DOSE)), st)
    assert counts["unlike"] == 1 and doc["unlike"] == {FACT: "S0000"} and doc["reword"] == [FACT]
    cme.settle_unsigned_cards(st, doc, cme.parse_date(DAY))
    assert cme.cards_waiting_at_close(st, "S0000") is None
    said = cme.cards_wording_at_close(st)
    assert (said["count"], said["again"]) == (1, 1)
    assert "its wording does not match the claim" in said["line"]
    assert "words it anew from it, once" in said["line"]
    st["cards_waiting"][0]["reworded"] = "S0001"
    said = cme.cards_wording_at_close(st)
    assert said["again"] == 0 and "still does not match" in said["line"]
    assert "next preparation" not in said["line"]
    assert "reword" not in judged(tmp_path, bank_of(dose("signed", statement=DOSE)), st)[1]


def test_a_card_that_fits_is_still_the_physicians_to_sign(tmp_path):
    st = {"cards_waiting": [waiting(FITS)], "config": {"signed_only": True}}
    doc = judged(tmp_path, bank_of(dose("corroborated", statement=DOSE)), st, signed_only=True)[1]
    assert "unlike" not in doc and "reword" not in doc
    cme.settle_unsigned_cards(st, doc, cme.parse_date(DAY))
    assert cme.cards_waiting_at_close(st, "S0000")["count"] == 1
    assert cme.cards_wording_at_close(st) is None


@pytest.mark.parametrize("standing", ["contested", "withdrawn", "lapsed"])
def test_no_card_is_worded_anew_from_a_claim_in_doubt(tmp_path, standing):
    st = {"cards_waiting": [waiting(OFF)]}
    assert "reword" not in judged(tmp_path, bank_of(dose(standing, statement=DOSE)), st)[1]


def test_the_mark_goes_when_the_claim_now_says_what_the_card_does(tmp_path):
    st = {"cards_waiting": [waiting(FITS, unlike="2026-12-20")]}
    doc = judged(tmp_path, bank_of(dose("signed", statement=DOSE)), st)[1]
    assert doc["facts"] == [FACT] and doc["like"] == {FACT: "S0000"}
    cme.settle_unsigned_cards(st, doc, cme.parse_date(DAY))
    assert "unlike" not in st["cards_waiting"][0]


def test_what_was_judged_of_the_old_text_is_not_said_of_the_new():
    st = {"cards_waiting": [dict(waiting(FITS), round="S0001-rw", reworded="S0001-rw")]}
    cme.settle_unsigned_cards(st, {"unlike": {FACT: "S0000"}}, cme.parse_date(DAY))
    assert "unlike" not in st["cards_waiting"][0]


def test_nothing_is_said_or_worded_with_flashcards_off_or_the_card_deleted():
    st = {"cards_waiting": [waiting(OFF, unlike=DAY)], "config": {"flashcards": False}}
    assert cme.cards_wording_at_close(st) is None
    st = {"cards_waiting": [waiting(OFF, unlike=DAY)], "config": {}, "deck": {"deleted": [FACT]}}
    assert cme.cards_wording_at_close(st) is None and cme.wording_rewrites(st, {FACT}) == []


def test_a_card_that_updates_one_the_learner_has_stays_an_update():
    st = {"cards_waiting": [waiting(OFF)]}
    (new,) = cme.wording_rewrites(st, {FACT})
    assert new["new"] is True and new["claims"] == [ONE] and new["guideline"] == "none"
    st["cards_waiting"][0]["card"]["update"] = True
    st["card_facts"] = {FACT: ["S0000"]}
    old = cme.wording_rewrites(dict(st, card_facts={}), {FACT})
    assert old and "new" in old[0]


@pytest.mark.parametrize(
    "ahead", [False, True]
)  # the rewrites go when the round is stashed (`--deck`)
@pytest.mark.parametrize(
    "signed_only, cloze, end",
    [
        (False, FITS, "released"),
        (True, FITS, "to sign"),
        (False, OFF, "kept"),
        (False, None, "kept"),
    ],
)
def test_the_next_preparation_has_the_card_worded_anew_once(
    tmp_path, monkeypatch, signed_only, cloze, end, ahead
):
    """By the engine's own commands on a page's files. The first round's card says 50 mg on a claim of
    5 mg; the second round's author gets it back with the claim. `cloze`: what he writes (None: nothing)."""
    unkeyed = examples.round_for

    def round_for(st, plan):
        rnd = unkeyed(st, plan)
        for n, it in enumerate(it for it in rnd["items"] if it["type"] != "case"):
            it["key"] = "Q%d" % (n + 1)
        return rnd

    monkeypatch.setattr(examples, "round_for", round_for)
    plain = test_own_bank.write_round
    nxt = Next(tmp_path / "w")
    os.makedirs(nxt.path)
    nxt.init(today=DAY, config=dict(SIGNING, signed_only=signed_only))
    page = Page(tmp_path, nxt)
    ledger = page.folder / "data" / "state.json"

    def put(**more):
        ledger.write_text(json.dumps(dict(json.loads(ledger.read_text()), **more)))

    put(**{cme.CARDS_ON_PAGE: {"on": DAY, "url": None, "page_signing": SINCE}})
    put(deck={"signing": SINCE})
    page.open()
    with monkeypatch.context() as m:
        m.setattr(
            test_own_bank,
            "write_round",
            lambda w, tag, n: dose_round(w, plain(w, tag, n), FACT, "50 mg"),
        )
        prepare_next(page, DAY, "ALPHA", 0)
    page.publish()
    page.open("start", day=PLAYED_DAY)
    save(nxt)
    page.publish()
    assert page.json("data/state.json")["cards_waiting"][0][
        "unlike"
    ]  # its own round's check says it
    said = close(nxt)[0]
    assert "cards_waiting" not in said and said["cards_wording"]["again"] == 1
    page.publish()

    # the next round: the plan holds the card, and claims_plan.json its claim
    st = page.json("data/state.json")
    out_file = "data/claims/%s.out.json" % st["claims_out"][0]["id"]
    (cid,) = [c["id"] for c in page.json(out_file)["claims"] if c["statement"] == DOSE]
    page.open(day=DAY2)
    seen = {}

    def second(w, tag, n):
        (seen["entry"],) = w.read_json("next", "plan.json")["cards_rewrite"]
        items = w.read_json("next", cme.CLAIMS_PLAN_FILE)["items"]
        (extra,) = [i for i in items if i.get("for") == "cards_rewrite"]
        plain(w, tag, n)  # writes a plan's claims of its own: the engine's entry is put back
        doc = w.read_json("next", cme.CLAIMS_PLAN_FILE)
        doc["items"].append(extra)
        w.write(os.path.join("next", cme.CLAIMS_PLAN_FILE), json.dumps(doc))
        seen["claims"] = [c["id"] for c in extra["claims"]]
        assert all(c["reread"] for c in extra["claims"])  # checked in one session only
        with open(w.p("next", "claims_verdicts_questions.jsonl"), "a", encoding="utf-8") as fh:
            fh.write("".join(json.dumps(verdict_line(c)) + "\n" for c in extra["claims"]))
        cme.checks_inputs(w.p("next"), "sealed_questions.md")
        if cloze:
            how = dict(topic=seen["entry"]["tags"][0], update="yes", claims=cid, cloze=cloze)
            how.update(context="The recommendation.", tags=", ".join(seen["entry"]["tags"]))
            with open(w.p("next", "kit_questions.md"), encoding="utf-8") as fh:
                kit = fh.read()
            w.write(
                os.path.join("next", "kit_questions.md"),
                kit.rstrip("\n") + "\n\n" + card("rewrite", FACT, **how),
            )

    monkeypatch.setattr(test_own_bank, "write_round", second)
    if ahead:
        finish = nxt.finish
        monkeypatch.setattr(nxt, "finish", lambda: finish("--deck", "{}"))
    prepare_next(page, DAY2, "BRAVO", 1)
    assert seen["entry"]["reason"] == "wording" and seen["claims"] == [cid]
    assert seen["entry"]["claims"] == [cid] and "worded" not in json.dumps(seen["entry"]["tags"])
    page.publish()
    page.open("start", day=DAY2)
    save(nxt)
    page.publish()
    st = page.json("data/state.json")
    rid = st["sessions"][-1]["id"] + ("-rw" if ahead else "")
    path = page.folder / "cards" / ("%s.json" % rid)
    sent = {c["fact"]: c for c in json.loads(path.read_text())["cards"]} if path.is_file() else {}
    said = close(nxt)[0]
    if end == "released":
        assert "5 mg" in sent[FACT]["cloze"] and "50" not in sent[FACT]["cloze"]
        assert sent[FACT].get("update") is not True and sent[FACT]["signed"] is False
        assert FACT not in st["deck"].get("rewrite_sent", {})
        assert [e["fact"] for e in st["cards_unsigned"]] == [FACT]
        assert "cards_waiting" not in said and "cards_wording" not in said
        return
    assert FACT not in sent
    (held,) = st["cards_waiting"]
    assert held["reworded"] == rid
    if end == "to sign":  # it says its claim's figure now, and lacks only what every such card does
        assert "5 mg" in cme.card_statement(held["card"]) and "unlike" not in held
        assert said["cards_waiting"]["count"] == 1 and "cards_wording" not in said
    else:
        assert "50 mg" in cme.card_statement(held["card"])
        assert "cards_waiting" not in said and said["cards_wording"]["again"] == 0


def test_a_card_that_has_had_its_turn_is_not_put_on_the_plan_again():
    st = {"cards_waiting": [waiting(OFF)]}
    assert [e["fact"] for e in cme.wording_rewrites(st, {FACT})] == [FACT]
    st["cards_waiting"][0]["reworded"] = "S0001"
    assert cme.wording_rewrites(st, {FACT}) == []


HELD = waiting(FITS)["claims"][0]


@pytest.mark.parametrize(
    "line, flaws, takes",
    [
        ("waiting | Widget guideline 2026 | 2026-11-04 | signature: %s" % HELD, [], True),
        (
            "waiting | Widget guideline 2026 | 2026-11-04 | signature: %s" % HELD,
            ["x"],
            False,
        ),
        ("verified | Widget guideline 2026 | 2026-11-04", [], False),
        ("dropped | not on the page | tried: the page", [], False),
    ],
)
def test_only_a_sound_card_that_waits_takes_the_old_ones_place(line, flaws, takes):
    new = dict(waiting(FITS)["card"], kit="questions", _flaws=flaws)
    plan = {"cards_rewrite": [{"fact": FACT, "reason": "wording"}]}
    evidence = {"questions": "- %s | %s\n" % (FACT, line)}
    got = cme._reworded_waits(new, evidence, "S0001", cme.parse_date(DAY2), {}, plan)
    assert bool(got) is takes
    if takes:
        assert got["reworded"] == "S0001" and "5 mg" in got["cloze"]
