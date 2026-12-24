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
from conftest import SKILL
from examples import cme
from second_reading import verdict_line, with_form
from test_cards import card
from test_cards_waiting import bank_of
from test_claims_out import wid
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
            "Stop widgetol in adults by mouth and start sprocketol 5 mg.",
            "In adults, stop widgetol by mouth and start sprocketol 5 mg.",
            False,
        ),
        (
            "Stop widgetol by mouth and start sprocketol in adults when potassium is above 5.5 mmol/L.",
            "Stop widgetol in adults by mouth and start sprocketol when potassium is above 5.5 mmol/L.",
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
    assert "words it anew from it, at most 12 in one round" in said["line"]
    st["cards_waiting"][0].update(reworded="S0001", reword_turns=3)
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
    "signed_only, cloze, end, rests",
    [
        (False, FITS, "released", "bank"),
        (True, FITS, "to sign", "bank"),
        (False, OFF, "kept", "bank"),
        (False, None, "kept", "bank"),
        (False, FITS, "kept", "unread"),
        (False, FITS, "released", "own"),
        (False, OFF, "kept", "own"),
    ],
)
def test_the_next_preparation_has_the_card_worded_anew_once(
    tmp_path, monkeypatch, signed_only, cloze, end, rests, ahead
):
    """By the engine's own commands on a page's files. The first round's card says 50 mg on a claim of
    5 mg; the second round's author gets it back with the claim. `cloze`: what he writes (None: nothing);
    `rests`: on the `bank`'s claim, whose first reader left a form; on the same `unread` (a claim from
    before #840, of which no form is kept: this round's is the first, so the card is lost); or on a
    claim of his `own`, new, of the card's one figure, as the entry's `how` asks: read twice at once."""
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
    if rests != "bank":
        put(figure_forms={})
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
        if rests == "own":
            new = with_form(wid("qc9", kind="dose", statement=DOSE))
            for name, line in (("claims", new), ("claims_verdicts", verdict_line(new))):
                with open(w.p("next", "%s_questions.jsonl" % name), "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(line) + "\n")
            os.remove(w.p("next", cme.CHECKS_LIST % "questions"))  # the list once given is kept
        cme.checks_inputs(w.p("next"), "sealed_questions.md")
        if cloze:
            rest = "qc9" if rests == "own" else cid
            how = dict(topic=seen["entry"]["tags"][0], update="yes", claims=rest, cloze=cloze)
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
    assert (
        "write a new claim, with its `reading`, of this card's one figure" in seen["entry"]["how"]
    )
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
        assert "cards_waiting" not in said and said["cards_wording"]["again"] == 1
        assert held["reword_turns"] == 1  # nothing came of it: two more


def test_a_failed_or_skipped_turn_is_given_back_twice():
    st = {"cards_waiting": [waiting(OFF)]}
    plan = {"cards_rewrite": [{"fact": FACT, "reason": "wording"}]}
    for n in range(1, cme.CARDS_REWORD_TURNS + 1):
        assert [e["fact"] for e in cme.wording_rewrites(st, {FACT})] == [FACT]
        sid = "S%04d" % n
        if (
            n == 2
        ):  # worded anew, and still unlike: its text takes the old one's place, turns and all
            new = dict(waiting(OFF)["card"], kit="questions", _flaws=[])
            line = "- %s | waiting | Widget guideline 2026 | 2026-11-04 | signature: %s\n"
            evidence = {"questions": line % (FACT, HELD)}
            got = cme._reworded_waits(new, evidence, sid, cme.parse_date(DAY2), st, plan)
            cme._put_reworded(st, sid, [got], plan, cme.parse_date(DAY2))
        for _ in range(2):  # a save run again counts it once
            cme.note_reworded(st, sid, plan)
        assert cme.cards_waiting(st)[0]["reword_turns"] == n
    assert cme.wording_rewrites(st, {FACT}) == []
    # a mark from before turns were counted is one turn
    st["cards_waiting"][0].pop("reword_turns")
    assert len(cme.wording_rewrites(st, {FACT})) == 1


def test_seventeen_held_cards_take_two_preparations_beside_the_suspended_ones(tmp_path):
    st, facts = {"cards_waiting": [], "config": {}}, []
    for n in range(17):
        e = waiting(OFF)
        e["card"] = dict(e["card"], fact="widgetol/adults/dose-%d" % n)
        st["cards_waiting"].append(e)
        facts.append(e["card"]["fact"])
    signed, plan_path = tmp_path / "signed.json", tmp_path / "plan.json"
    signed.write_text(json.dumps({"reword": facts}))
    suspended = [{"fact": "a/b/%d" % n, "reason": "flagged"} for n in range(cme.CARDS_REWRITE_MAX)]
    assert (cme.CARDS_REWRITE_MAX, cme.CARDS_REWORD_MAX) == (6, 12)
    given = []
    for sid in ("S0001", "S0002"):
        plan = {"cards_rewrite": list(suspended)}
        ask = cme._ask_rewording(st, plan, str(plan_path), str(signed))
        assert plan["cards_rewrite"] == suspended + ask
        given.append([e["fact"] for e in ask])
        cme.note_reworded(st, sid, plan)
    # every card once, and only then one that failed again
    assert given[0] == facts[:12] and given[1] == facts[12:] + facts[:7]


def test_cards_the_bank_cannot_serve_take_no_place_from_those_worded_anew(tmp_path):
    """#839 beside #908: fourteen held cards whose claim the bank holds, five whose claim it lacks (once
    in the shared bank), and one worded anew for the round still to be played, whose new claim only that
    round's save brings."""
    st = {"cards_waiting": [], "config": {}, "next_id": "S0007"}
    cid, point = waiting(OFF)["claims"][0].split("@")

    def put(name, claims=None, rnd=None):
        e = json.loads(json.dumps(waiting(OFF)))
        e["card"]["fact"] = name
        if claims:
            e.update(claims=[claims], all=[claims])
        st["cards_waiting"].append(dict(e, round=rnd or e["round"]))

    for n in range(5):
        put("lost/%d" % n, "lib-lost@" + point)
    for n in range(14):
        put("held/%d" % n)
    put("anew/0", "rnd-new@" + point, "S0007-rw")
    bank = {"claims": [wid(cid, point=point, kind="dose", standing="checked", readings=[])]}
    bank["claims"][0]["statement"] = "Give widgetol 5 mg once daily to adults."
    signed, plan_path, plan = tmp_path / "signed.json", tmp_path / "plan.json", {}
    cme.claims_cards_signed(bank, st, str(signed), others=set())
    doc = json.loads(signed.read_text())
    assert sorted(doc["not_held"]) == ["lost/%d" % n for n in range(5)]
    assert sorted(doc["reword"]) == sorted("held/%d" % n for n in range(14))
    cme.settle_unsigned_cards(st, doc, cme.parse_date(DAY2))
    marked = [e["card"]["fact"] for e in st["cards_waiting"] if e.get("not_held")]
    assert marked == ["lost/%d" % n for n in range(5)]
    ask = cme._ask_rewording(st, plan, str(plan_path), str(signed))
    assert len(ask) == 12 and all(e["fact"].startswith("held/") for e in ask)
    assert cme.cards_wording_at_close(st)["count"] == 14  # what the close says of rewording
    # the round is played, and its claim is not in the bank after all
    assert "anew/0" in cme.cards_without_claims(dict(st, next_id="S0008"), {cid})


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


# ---------------------------------------------------------------- one figure a claim

TWO = "Give widgetol 5 mg once daily to adults, 3 mg once daily below 30 kg."


def held(statement, who, *figures):
    c = dict(kind="dose", standing="checked", statement=statement)
    rows = [dict(zip(("n", "sign", "unit", "often"), f)) for f in figures]
    return cme.claim_holds(c, {"figures": rows, "who": who, "names": ["widgetol"]})


@pytest.mark.parametrize(
    "said, who, figures, altered",
    [
        (
            "In adults with a clearance of 35 mL/min, widgetol is given at 0.7 g every 5 hours.",
            "adults with a clearance of 35 mL/min",
            [("35", "", "mL/min"), ("0.7", "", "g", "every 5 hours")],
            [
                ("0.7 g", "0.4 g"),
                ("0.7 g", "0.7 mg"),
                ("0.7 g", "up to 0.7 g"),
                ("every 5 hours", "every 7 hours"),
                ("of 35", "below 40"),
                (" with a clearance of 35 mL/min", ""),
                ("adults", "children"),
                ("is given", "is not given"),
                ("widgetol", "sprocketol"),
            ],
        ),
        (
            "In adults without symptoms, a widget can be justified by a volume above 750 mL.",
            "adults without symptoms",
            [("750", ">", "mL")],
            [
                ("750", "250"),
                ("above", "below"),
                ("above", "at least"),
                ("mL", "L"),
                ("without", "with"),
                (" without symptoms", ""),
                ("can be", "cannot be"),
            ],
        ),
        (
            "Gout in adults is treated with widgetol for at least 4 to 9 months.",
            "adults",
            [("4 to 9", "≥", "months")],
            [
                ("4 to 9", "2 to 5"),
                ("at least", "at most"),
                ("at least ", ""),
                ("months", "weeks"),
                (" in adults", ""),
                ("Gout", "Croup"),
            ],
        ),
    ],
)
def test_a_claim_of_one_figure_carries_its_card_and_none_that_was_altered(
    said, who, figures, altered
):
    """The shapes of the cards held back in a live round (2026-12-24): each goes on a claim of its own."""
    claims = held(said, who, *figures)
    assert cme.text_holds(said, claims)
    for old, new in altered:
        assert old in said and not cme.text_holds(said.replace(old, new), claims), (old, new)


def test_a_claim_of_two_figures_carries_no_card_of_one():
    """Hence the author's brief: one figure a claim (author_claims.md §2.3)."""
    claims = held(TWO, "adults", ("5", "", "mg", "once daily"), ("3", "", "mg", "once daily"))
    assert not cme.text_holds("Give widgetol 5 mg once daily to adults.", claims)
    assert cme.text_holds(
        "Give widgetol 5 mg once daily to adults.",
        held("Give widgetol 5 mg once daily to adults.", "adults", ("5", "", "mg", "once daily")),
    )


# ---------------------------------------------------------------- what makes a dose safe


REFERENCES = os.path.join(SKILL, "references")


def test_the_author_and_the_checker_keep_what_the_page_ties_to_a_figure():
    """Two equal forms of a claim that left out the dose's adjustment let a card go without it."""

    def brief(name):
        with open(os.path.join(REFERENCES, name), encoding="utf-8") as fh:
            return " ".join(fh.read().split())

    tied = "(maximum, adjustment, route, companion drug, duration)"
    assert (
        "one figure with its patients and what the page ties to it** %s, as a further figure or in the "
        "patients' words" % tied
    ) in brief("author_claims.md")
    (line,) = [x for x in brief("claims_check.md").split("- `") if x.startswith("overstated`:")]
    assert "or leaves out what the page ties to its figure %s" % tied in line
    (new,) = cme.wording_rewrites({"cards_waiting": [waiting(OFF)]}, {FACT})
    assert "what the page ties to it %s" % tied in new["how"]
    assert (
        "any claim that a warning in its `context` rests on, the warning in that claim's words, its drug "
        "named"
    ) in new["how"]


ADJUST = "Reduce the widgetol dose in kidney impairment."
NEVER = "Never give widgetol in pregnancy."


@pytest.mark.parametrize(
    "warned, context, goes",
    [
        (ADJUST, ADJUST, True),
        (ADJUST, "In kidney impairment, reduce the widgetol dose.", True),
        (NEVER, NEVER, True),
        # the drug left out: `the dose` and `it` are read as the front's, whoever's they are
        (ADJUST, "Reduce the dose in kidney impairment.", False),
        (NEVER, "Never give it in pregnancy.", False),
        # nothing cited says it, or it says something else
        (None, "Reduce the dose in kidney impairment.", False),
        (ADJUST, "Increase the dose in kidney impairment.", False),
        (ADJUST, "Do not reduce the dose in kidney impairment.", False),
        (ADJUST, "Reduce the dose in liver impairment.", False),
        (ADJUST, "Reduce the dose.", False),  # whose
        (NEVER, "Never give it.", False),
        # a warning on another drug, its name left out
        (ADJUST.replace("widgetol", "sprocketol"), "Reduce the dose in kidney impairment.", False),
        (NEVER.replace("widgetol", "sprocketol"), "Never give it in pregnancy.", False),
    ],
)
def test_a_warning_that_a_cited_claim_carries_does_not_hold_the_card(warned, context, goes):
    dosed = held(DOSE, "adults", ("5", "", "mg", "once daily"))
    more = [("said", warned)] if warned else []
    on = {"cloze": FITS, "context": context, "date": "2026"}
    assert cme.card_holds(on, dosed + more) is goes
    assert not cme.card_holds(dict(on, cloze=OFF), dosed + more)  # its front is held all the same


TWO_DRUGS = "Adults are given widgetol 5 mg twice daily with sprocketol."
IN_ASTHMA = "In acute asthma, adults are given widgetol 5 mg twice daily."
MORE = "Increase the sprocketol dose in kidney impairment."


@pytest.mark.parametrize(
    "front, warned, context",
    [
        # a word that the front's claim has too is a second drug, or a condition: never left out
        (TWO_DRUGS, MORE, "Increase the dose in kidney impairment."),
        (TWO_DRUGS, "Never give sprocketol in pregnancy.", "Never give it in pregnancy."),
        (IN_ASTHMA, "Increase the dose in acute infection.", "Increase the dose in infection."),
        (TWO_DRUGS, "Reduce the dose in adults with croup.", "Reduce the dose in croup."),
        (TWO_DRUGS, "Reduce the dose twice daily in croup.", "Reduce the dose in croup."),
        (TWO_DRUGS, "Avoid sprocketol with widgetol in croup.", "Avoid widgetol in croup."),
    ],
)
def test_a_warning_leaves_out_no_word_that_the_front_has_too(front, warned, context):
    claims = held(front, "adults", ("5", "", "mg", "twice daily"))
    card_on = {"cloze": front.replace("5 mg", "{{c1::5 mg}}"), "date": "2026"}
    said = claims + [("said", warned)]
    assert cme.card_holds(dict(card_on, context=""), said)
    assert cme.card_holds(dict(card_on, context=warned), said)
    assert not cme.card_holds(dict(card_on, context=context), said)


# ---------------------------------------------------------------- a front keeps its claim's conditions


CONDITIONS = [
    (
        "In suspected gout, adults are given widgetol 5 mg once daily by mouth with folic acid.",
        ["In suspected gout, ", " by mouth", " with folic acid", "suspected "],
    ),
    ("Widgetol 5 mg is given to adults by slow infusion.", [" by slow infusion", " slow"]),
    (
        "Widgetol 5 mg is given to adults by slow infusion over 30 minutes.",
        [" by slow infusion over 30 minutes"],
    ),
    (
        "Give intravenous widgetol 5 mg once daily to adults after dialysis.",
        [" intravenous", " after dialysis"],
    ),
    ("In adults with gout and croup, widgetol 5 mg is given.", [" and croup"]),
    ("In suspected gout, give widgetol 5 mg, then 3 mg in croup.", ["In suspected gout, "]),
]


@pytest.mark.parametrize("how", ["signed", "read", "said"])
@pytest.mark.parametrize(
    "statement, left_out", [(s, x) for s, some in CONDITIONS for x in some], ids=str
)
def test_a_cards_front_leaves_out_no_condition_of_its_claim(how, statement, left_out):
    """Each of these is all in the claim's words and order, and states another dose without them."""
    assert left_out in statement

    def goes(text):
        blank = text.replace("5 mg", "{{c1::5 mg}}", 1)
        return cme.card_holds({"cloze": blank, "context": "", "date": "2026"}, [(how, statement)])

    assert goes(statement)
    assert not goes(statement.replace(left_out, ""))


def test_a_condition_left_out_by_two_equal_forms_holds_the_card():
    said = "In suspected gout, adults are given widgetol 5 mg once daily by mouth."
    claims = held(said, "adults", ("5", "", "mg", "once daily"))
    front = {"context": "", "date": "2026"}
    blank = said.replace("5 mg", "{{c1::5 mg}}")
    assert cme.card_holds(dict(front, cloze=blank), claims)
    moved = "Adults are given widgetol {{c1::5 mg}} once daily by mouth in suspected gout."
    assert cme.card_holds(dict(front, cloze=moved), claims)
    for left_out in ("In suspected gout, ", " by mouth"):
        assert not cme.card_holds(dict(front, cloze=blank.replace(left_out, "")), claims)
    # a key is of a patient whose conditions the question gives
    assert cme.text_holds("Adults are given widgetol 5 mg once daily by mouth.", claims)


GIVEN = "In adults, widgetol 5 mg is given once daily."


@pytest.mark.parametrize("how", ["form", "signed", "read", "said"])
@pytest.mark.parametrize(
    "statement, text, goes",
    [
        (GIVEN, GIVEN, True),
        (GIVEN, GIVEN.replace("is given", "should be given"), True),
        (GIVEN, GIVEN.replace("is given", "may be given"), False),
        (GIVEN, GIVEN.replace("is given", "can be given"), False),
        (GIVEN, GIVEN.replace("is given", "must be given"), False),
        (GIVEN.replace("is given", "may be given"), GIVEN, False),
        (GIVEN.replace("is given", "may be given"), GIVEN.replace("is", "must be"), False),
        (GIVEN.replace("is given", "may be given"), GIVEN.replace("is", "may be"), True),
        (GIVEN.replace("is given", "must be given"), GIVEN.replace("is", "must be"), True),
    ],
)
def test_a_cards_front_gives_its_advice_as_strongly_as_its_claim(how, statement, text, goes):
    claims = [(how, statement)]
    if how == "form":
        claims = held(statement, "adults", ("5", "", "mg", "once daily"))
        claims = claims or held(statement, "adults", ("5", "", "mg"), ("", "", "", "once daily"))
        assert claims
    on = {"cloze": text.replace("5 mg", "{{c1::5 mg}}"), "context": "", "date": "2026"}
    assert cme.card_holds(on, claims) is goes


def test_a_may_of_another_verb_is_not_the_advices():
    """`because it can cause gout`, left out of the front."""
    said = "Widgetol 5 mg is given to adults, because it can cause gout."
    on = {"cloze": "Widgetol {{c1::5 mg}} is given to adults.", "context": "", "date": "2026"}
    assert cme.card_holds(on, [("said", said)])


@pytest.mark.parametrize(
    "context, goes",
    [
        ("Increase the dose in croup.", False),
        ("Increase the widgetol dose in croup.", False),
        ("Increase widgetol dose in croup.", False),
        ("Reduce the daily widgetol dose in croup.", False),
        ("Reduce the low molecular weight widgetol dose in croup.", False),
        ("The widgetol dose is reduced in croup.", False),
        ("Reduce the dose of widgetol in croup.", False),
        ("Widgetol reduces bleeding at any dose.", True),
        ("Widgetol lowers the risk of a stroke.", True),
        ("Widgetol reduces bleeding dose-dependently.", True),
    ],
)
def test_another_dose_is_seen_with_the_drug_named_too(context, goes):
    dosed = held(DOSE, "adults", ("5", "", "mg", "once daily"))
    on = {"cloze": FITS, "context": context, "date": "2026"}
    assert cme.card_holds(on, dosed) is goes
    assert cme.card_holds(on, dosed + [("said", context)])  # a claim it cites says it


def on_front(text):
    return {"cloze": text.replace("5 mg", "{{c1::5 mg}}", 1), "context": "", "date": "2026"}


ONCE = ("5", "", "mg", "once daily")
WEEK = ("7", "", "days")


@pytest.mark.parametrize(
    "said, left_out, who, figures",
    [
        (
            "Adults are given widgetol 5 mg once daily, up to 20 mg, with folic acid.",
            ", with folic acid",
            "adults",
            [ONCE, ("20", "≤", "mg")],
        ),
        (
            "Adults are given widgetol 5 mg once daily for 7 days in suspected gout.",
            " in suspected gout",
            "adults",
            [ONCE, WEEK],
        ),
        (
            "Adults are given widgetol 5 mg once daily for 7 days with cardiac telemetry.",
            " with cardiac telemetry",
            "adults",
            [ONCE, WEEK],
        ),
        (
            "Adults are given widgetol 5 mg once daily for 7 days by central line.",
            " by central line",
            "adults",
            [ONCE, WEEK],
        ),
        (
            "Adults with a clearance above 30 mL/min are given widgetol 5 mg once daily with folic acid.",
            " with folic acid",
            "adults with a clearance above 30 mL/min",
            [("30", ">", "mL/min"), ONCE],
        ),
    ],
)
def test_a_claim_held_by_its_form_keeps_every_clause_whatever_its_figures(
    said, left_out, who, figures
):
    """A dose claim often has its maximum, its duration or a limit of its patients beside the dose."""
    claims = held(said, who, *figures)
    assert cme.card_holds(on_front(said), claims)
    assert left_out in said
    assert not cme.card_holds(on_front(said.replace(left_out, "")), claims)


@pytest.mark.parametrize("how", ["signed", "read", "said"])
@pytest.mark.parametrize(
    "said, cut",
    [
        ("Widgetol 5 mg is given to adults alongside sprocketol.", " alongside sprocketol"),
        (
            "Widgetol 5 mg is given to adults with gout alongside sprocketol.",
            " alongside sprocketol",
        ),
        ("Widgetol 5 mg plus sprocketol is given to adults.", " plus sprocketol"),
        ("Give adults widgetol 5 mg plus sprocketol.", " plus sprocketol"),
        ("Give adults widgetol 5 mg and sprocketol.", " and sprocketol"),
        ("Give adults widgetol 5 mg, alongside sprocketol.", ", alongside sprocketol"),
        ("Widgetol 5 mg and sprocketol are given to adults.", " and sprocketol"),
        ("Intrathecal widgetol 5 mg is given to adults.", "Intrathecal "),
        ("Widgetol 5 mg is given intrathecally to adults.", " intrathecally"),
        ("Widgetol 5 mg should be considered in adults.", " should be considered"),
    ],
)
def test_a_front_leaves_out_no_companion_route_or_doubt(how, said, cut):
    assert cme.card_holds(on_front(said), [(how, said)])
    assert not cme.card_holds(on_front(said.replace(cut, "")), [(how, said)])


def test_has_to_be_given_is_must():
    for text in ("has to be given", "have to be given"):
        front = on_front(GIVEN.replace("is given", text))
        assert not cme.card_holds(front, [("said", GIVEN)])


NOT_BELOW = "Widgetol is contraindicated in adults with a clearance below 30 mL/min."


@pytest.mark.parametrize("how", ["signed", "read", "said"])
def test_a_limited_contraindication_is_not_cut_to_an_absolute_one(how):
    def goes(cloze, *more):
        on = {"cloze": cloze, "context": "", "date": "2026"}
        return cme.card_holds(on, [(how, NOT_BELOW), *more])

    assert goes(NOT_BELOW)
    assert not goes("Widgetol is contraindicated in {{c1::adults}}.")
    assert not goes("In adults, widgetol is {{c1::contraindicated}}.")
    # a claim it cites says it of all of them; and a front on something else is no part of this one
    assert goes(
        "Widgetol is contraindicated in {{c1::adults}}.",
        ("said", "Widgetol is contraindicated in adults."),
    )
    assert goes("Widgetol is cleared by the {{c1::kidney}}.")
