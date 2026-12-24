# SPDX-License-Identifier: MIT
"""Issue #840 (the owner's decision of 2026-12-24; ADR 0033 as amended): two separate readings of
the source that agree on number, sign, unit and who it applies to release a dose, a threshold or a
gated figure to a card and a key; anything less releases neither. The refusals come first. Widgets
and placeholders only, never guideline text."""

import json
from pathlib import Path

import pytest

from examples import cme
from second_reading import reading_of
from test_cards_waiting import bank_of, entry, seed
from test_claims_checks import bank as plan_claim
from test_claims_checks import claim as new_claim
from test_claims_checks import compose_one_card
from test_claims_plan import claim
from test_unsigned_cards import (
    CLAIM,
    FACT,
    ONE,
    OTHER,
    cards_of,
    dose,
    edit,
    judged,
    ledger,
    one,
    waiting_line,
    written,
)
from test_work_folder import Round

DAY = cme.parse_date("2026-12-22")
CUT = "Stop widgetol in adults when the torque is above 5.5 mmol/L."
KEY_REFUSED = "expert opinion, not yet signed"


def figures(*rows):
    return [dict(zip(("n", "sign", "unit"), r)) for r in rows]


def verdict_with(tmp_path, reading, statement=CUT, kind="threshold", **more):
    """(the card's verdict, whether two readings release it, whether the key may decide) of a claim
    whose checker wrote `confirmed` with `reading`."""
    text = compose_one_card(
        tmp_path / "x",
        [new_claim("qc1", kind=kind, statement=statement)],
        readings={"qc1": {"reading": reading}},
        **more,
    )
    v = cme.card_verdict(text, "widget/tuning/0")
    return v["verdict"], bool(v.get("unsigned")), KEY_REFUSED not in text


# ---- what is no second reading ----------------------------------------------------------------------


ADULTS = "adults on widgetol"
AGREES = {"figures": figures(("5.5", ">", "mmol/L")), "who": ADULTS}


def test_a_second_reading_that_agrees_releases_the_card_and_the_key(tmp_path):
    assert verdict_with(tmp_path, AGREES) == ("waiting", True, True)


@pytest.mark.parametrize(
    "reading",
    [
        dict(AGREES, figures=figures(("55", ">", "mmol/L"))),  # the number
        dict(AGREES, figures=figures(("5.5", "<", "mmol/L"))),  # the sign turned round
        dict(AGREES, figures=figures(("5.5", "≥", "mmol/L"))),  # at the limit itself
        dict(AGREES, figures=figures(("5.5", "", "mmol/L"))),  # a sign left out
        dict(AGREES, figures=figures(("5.5", ">", "mg/dL"))),  # the unit
        dict(AGREES, figures=figures(("5.5", ">", "mmol"))),  # part of the unit
        dict(AGREES, figures=figures(("5.5", ">", "mmol/L"), ("7", ">", "mmol/L"))),  # one more
    ],
    ids=["number", "turned", "at-the-limit", "no-sign", "unit", "half-a-unit", "one-more"],
)
def test_a_reading_of_another_figure_releases_nothing_and_is_shown(tmp_path, reading):
    """The checker wrote `confirmed`, and its own reading says otherwise: neither card nor key, no
    word of the figure as settled, and no reading for the bank."""
    assert verdict_with(tmp_path, reading) == ("dropped", False, False)
    (folder,) = (tmp_path / "x").rglob("evidence_questions.md")
    text = folder.read_text(encoding="utf-8")
    assert "**Status:** not verified" in text and "read a second time with another" in text


@pytest.mark.parametrize(
    "reading",
    [
        None,
        {},
        "5.5",
        dict(AGREES, figures=[]),
        dict(AGREES, figures="5.5"),
        dict(AGREES, figures=[{"n": None}]),
        {"figures": AGREES["figures"]},
        dict(AGREES, who=""),
        dict(AGREES, who="children on widgetol"),
        dict(AGREES, who="adults on widgetol who are pregnant"),
        dict(AGREES, who="adults on widgetol and on dialysis"),
    ],
)
def test_one_reading_or_another_group_of_patients_releases_nothing(tmp_path, reading):
    got = verdict_with(tmp_path, reading)
    assert got[1:] == (False, False) and got[0] in ("waiting", "dropped")


@pytest.mark.parametrize("verdict", ["changed", "overstated", "unreachable"])
def test_a_source_not_opened_or_read_otherwise_releases_nothing(tmp_path, verdict):
    folder = tmp_path / "x"
    text = compose_one_card(
        folder,
        [new_claim("qc1", kind="dose", statement="Give widgetol 5 mg daily.")],
        verdicts={"qc1": verdict},
        readings={"qc1": {"reading": AGREES}},
    )
    assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "dropped"


def test_a_figure_under_another_kind_needs_the_second_reading_too(tmp_path):
    say = dict(statement=CUT, kind="recommendation")
    assert verdict_with(tmp_path / "a", AGREES, **say)[1:] == (True, True)
    assert verdict_with(tmp_path / "b", None, **say)[1:] == (False, False)
    # no figure, nothing to agree on: the word `confirmed` is enough, as before
    plain = dict(statement="Widgets are tuned by hand.", kind="recommendation")
    assert verdict_with(tmp_path / "c", None, **plain) == ("verified", False, True)


@pytest.fixture(autouse=True)
def folders(tmp_path):
    for name in "abc":
        (tmp_path / name).mkdir(exist_ok=True)


def test_a_bank_claim_read_differently_before_waits_for_a_physician(tmp_path):
    """Contested, then read again and confirmed in this round: still neither card nor key."""
    c = plan_claim("b1", "contested", kind="threshold", statement=CUT)
    c.update(reread=True, if_confirmed={"key": True, "teach": True, "card": True, "why": []})
    text = compose_one_card(tmp_path / "x", [c], plan_claims=[c], verdicts={"b1": "confirmed"})
    v = cme.card_verdict(text, "widget/tuning/0")
    assert not v.get("unsigned") and v["verdict"] != "verified" and KEY_REFUSED in text


def test_a_bank_claim_read_once_more_without_a_reading_stays_as_the_bank_holds_it(tmp_path):
    may = {"key": True, "teach": True, "card": True, "why": []}
    for standing, before, releases in (
        ("checked", {"key": False, "teach": True, "card": False, "why": ["checked in one"]}, False),
        ("corroborated", may, True),
    ):
        c = plan_claim("b1", standing, kind="threshold", statement=CUT)
        c.update(reread=True, uses=before, if_confirmed=may)
        for reading, ok in ((None, releases), (reading_of(c), True)):
            name = "%s-%s" % (standing, bool(reading))
            text = compose_one_card(
                tmp_path / name,
                [c],
                plan_claims=[c],
                verdicts={"b1": "confirmed"},
                readings={"b1": {"reading": reading}},
            )
            v = cme.card_verdict(text, "widget/tuning/0")
            assert bool(v.get("unsigned")) is ok, name
            assert (KEY_REFUSED not in text) is ok, name


def test_a_confirmed_figure_without_its_reading_is_no_reading_for_the_bank(tmp_path):
    c = plan_claim("b1", "checked", kind="threshold", statement=CUT)
    c.update(reread=True, point="RHEUM-01b")
    c["if_confirmed"] = c["uses"]
    for i, reading in enumerate((None, dict(AGREES, figures=figures(("5.5", "<", "mmol/L"))))):
        compose_one_card(
            tmp_path / str(i),
            [c],
            plan_claims=[c],
            verdicts={"b1": "confirmed"},
            readings={"b1": {"reading": reading}},
        )
        (kit,) = (tmp_path / str(i)).rglob("kit_questions.md")
        rows, counts = cme.checks_readings(str(kit.parent), DAY, "a" * 32, {})
        assert rows == [] and counts["agree"] == counts["disagree"] == 0


# ---- how a figure is compared ------------------------------------------------------------------------


SAID = [  # (the claim, what the reading gives, whether they agree)
    ("Give 5 mg/kg per day, up to 400 mg a day.", [("5", "", "mg/kg/day"), ("400", "≤", "mg/day")], None),
    ("Give 5 mg/kg per day, up to 400 mg a day.", [("5", "", "mg/day"), ("400", "≤", "mg/day")], "unit"),
    ("Give 5 mg/kg per day, up to 400 mg a day.", [("5", "", "mg/kg/day")], "number"),
    ("Give 5 to 10 mg twice daily.", [("5", "", "mg"), ("10", "", "mg"), ("2", "", "daily")], None),
    ("Give 5 to 10 mg twice daily.", [("5", "", "mg"), ("10", "", "mg")], "number"),
    ("Give 5 micrograms.", [("5", "", "mcg")], None),
    ("Give 5 micrograms.", [("5", "", "mg")], "unit"),
    ("Give 1,000 units.", [("1000", "", "units")], None),
    ("Give 1,000 units.", [("1", "", "units")], "number"),
    ("Give 2.5 mg.", [("25", "", "mg")], "number"),
    ("Give one tablet.", [("1", "", "tablet")], None),
    ("Give 2 tablets.", [("2", "", "puffs")], "unit"),
    ("Do not exceed 3 g a day.", [("3", "≤", "g/day")], None),
    ("Do not exceed 3 g a day.", [("3", ">", "g/day")], "sign"),
    ("Start when the score is 4 or more.", [("4", "≥", "")], None),
    ("Start when the score is 4 or more.", [("4", ">", "")], "sign"),
    ("Start when the score is no less than 4.", [("4", "at least", "")], None),
    ("Start when the share is below 40%.", [("40", "<", "%")], None),
    ("Start when the share is below 40%.", [], "number"),
    ("Aim for less than 140/90 mmHg.", [("140", "<", "mmHg"), ("90", "", "mmHg")], None),
    ("Treat below 10 × 10⁹/L.", [("10", "<", "×10^9/L")], None),
    ("Treat below 10 × 10⁹/L.", [("10", "<", "×10^6/L")], "unit"),
    ("Never give widgetol with a sprocket.", [], None),  # no figure: only who it applies to
]  # fmt: skip


@pytest.mark.parametrize("statement, rows, why", SAID, ids=["%s %s" % (s, r) for s, r, _ in SAID])
def test_the_comparison(statement, rows, why):
    c = new_claim("qc1", kind="dose", statement=statement)
    assert cme.reading_problem(c, {"figures": figures(*rows), "who": "adults"}) == why


def test_a_figure_of_the_patients_is_read_with_them():
    c = new_claim("qc1", kind="dose", statement="Give 5 mg to people aged 65 years or older.")
    said = {"figures": figures(("5", "", "mg"))}
    assert cme.reading_problem(c, dict(said, who="people aged 65 years or older")) is None
    assert cme.reading_problem(c, dict(said, who="people over 65 years")) == "sign"
    assert cme.reading_problem(c, dict(said, who="people aged 75 years or older")) == "who"
    assert cme.reading_problem(c, dict(said, who="people")) == "number"


# ---- the release -------------------------------------------------------------------------------------


def released(rnd, fact=FACT):
    return [c for c in cards_of(rnd) if c["fact"] == fact]


def test_the_card_goes_out_with_its_round_and_says_that_nobody_signed_it(tmp_path):
    rnd = Round(tmp_path).setup()
    out = written(rnd, waiting_line(FACT)).save()
    assert out["cards"] == {"released": 3, "sealed": 0, "dropped": 0, "unchecked": 0}
    (card,) = released(rnd)
    assert card["signed"] is False and card["status"] == "verified"
    assert "unsigned" not in card and "UNSIGNED" not in card["cloze"] and "_held" not in card
    st = ledger(rnd)
    (held,) = st["cards_unsigned"]
    assert held["plain"] is True and held["claims"] == [CLAIM] and held["round"] == "S0001"
    assert not st.get("cards_waiting") and not st.get("cards_to_sign")
    again = rnd.save()
    assert again["cards"] == out["cards"] and ledger(rnd)["cards_unsigned"] == [held]


def test_a_learner_who_requires_signatures_gets_none_whenever_the_setting_came(tmp_path):
    rnd = Round(tmp_path).setup(config={"signed_only": True})
    out = written(rnd, waiting_line(FACT)).save()
    assert out["cards"]["waiting"] == 1 and released(rnd) == []
    st = ledger(rnd)
    assert "cards_unsigned" not in st and [e["card"]["fact"] for e in st["cards_waiting"]] == [FACT]
    with pytest.raises(cme.CmeError):
        cme.check_setting_changes({"signed_only": "yes"})
    assert cme.DEFAULT_CONFIG["signed_only"] is False
    assert "signed_only" not in cme.CONTENT_NEUTRAL_CONFIG  # a key may rest on other claims


def test_a_check_older_than_a_week_is_judged_again_first(tmp_path):
    """A claim can be contested after the round was prepared, and a save reads no bank."""
    st = {"config": {}}
    for made, ok in (("2026-12-15", True), ("2026-12-14", False), ("2026-12-23", False)):
        assert cme.unsigned_plain(st, {"prepared": {"made": made}}, DAY) is ok, made
    assert cme.unsigned_plain(st, {}, DAY) is True  # the check of this very session


def test_the_rounds_card_budget_counts_them(tmp_path):
    rnd = Round(tmp_path).setup(config={"cards_per_round": 2})
    out = written(rnd, waiting_line(FACT)).save()
    assert out["cards"]["released"] == 2 == len(cards_of(rnd))


def test_a_card_waiting_since_an_earlier_round_goes_once_its_claim_meets_the_rule(tmp_path):
    rnd = Round(tmp_path).setup()
    ready = dict(entry("widget/humming/interval"), unsigned_ok="2026-10-30")
    seed(rnd.store("data", "state.json"), [ready, entry("widget/humming/torque")])
    path = rnd.store("data", "state.json")
    st = json.loads(Path(path).read_text(encoding="utf-8"))
    day = cme.iso(cme.parse_date("2026-11-01"))
    for e in st["cards_waiting"]:
        if "unsigned_ok" in e:
            e["unsigned_ok"] = day
    Path(path).write_text(json.dumps(st), encoding="utf-8")
    written(rnd, "").save()
    (card,) = released(rnd, "widget/humming/interval")
    assert card["signed"] is False and "UNSIGNED" not in card["cloze"]
    assert released(rnd, "widget/humming/torque") == []
    (held,) = [e for e in ledger(rnd)["cards_unsigned"]]
    assert held["fact"] == "widget/humming/interval" and held["plain"] is True


def test_the_preparation_finds_which_waiting_cards_meet_the_rule(tmp_path):
    """No signing page and no setting: any learner."""
    none = dict(claims_signing=None, unsigned_cards=False)
    st = {"cards_waiting": [one(made="2026-12-19")]}

    def ready(bank, st=st):
        return judged(tmp_path, bank, st, **none)[1].get("unsigned", [])

    assert ready(bank_of(dose("checked"))) == ready(bank_of(dose("corroborated"))) == ["w/x/y"]
    for standing in ("contested", "withdrawn", "lapsed"):
        assert ready(bank_of(dose(standing))) == [], standing
    disputed = bank_of(dose("corroborated"))
    disputed["claims"][0]["dispute"] = {"who": "S0003"}
    assert ready(disputed) == [] and ready(edit()) == []
    assert ready(bank_of(claim("p1", "WID-01a", "checked"))) == []  # the bank does not hold it
    # another claim of the card is a dose that only one session has read
    two = {"cards_waiting": [one(all=[ONE + "@WID-01a", "p1@WID-01a"])]}
    for standing, want in (("checked", []), ("corroborated", ["w/x/y"])):
        both = bank_of(dose(), claim("p1", "WID-01a", standing, kind="dose"))
        assert ready(both, two) == want


# ---- after the release -------------------------------------------------------------------------------


def plain(fact="w/x/y", **more):
    return dict(
        {
            "fact": fact,
            "claims": [ONE + "@WID-01a"],
            "all": [ONE + "@WID-01a"],
            "made": "2026-12-19",
            "round": "S0001",
            "tags": ["WID-01"],
            "topic": "WID-01",
            "subtopic": "WID-01a",
            "plain": True,
        },
        **more,
    )


def test_a_claim_found_wrong_later_sets_its_card_aside(tmp_path):
    st = {"cards_unsigned": [plain()], "card_facts": {"w/x/y": ["S0001"]}, "deck": {}}
    assert cme.waiting_subtopics(st) == ["WID-01a"]
    counts, doc = judged(tmp_path, bank_of(dose("contested")), st)
    assert doc["settled"] == {"w/x/y": "doubt"}
    assert cme.settle_unsigned_cards(st, doc, DAY) == 1
    (aside,) = cme.deck_suspensions(st)
    assert (aside["fact"], aside["session"], aside["reason"]) == ("w/x/y", "S0001", "claim_doubt")
    # its rewrite takes its place: no mark stands in the way of a card two readings agree on
    assert [e["fact"] for e in cme.cards_rewrite(st, gated=False)] == ["w/x/y"]
    assert cme.marked_unsigned(st) == set()
    cme.note_card_facts(st, "S0002", [{"fact": "w/x/y", "session": "S0002"}])
    assert st["cards_unsigned"] == []


def test_a_signature_later_reaches_the_source_line(tmp_path):
    st = {"cards_unsigned": [plain()], "deck": {"sessions": ["S0001"]}}
    signed = bank_of(dose("signed", signed="2026-12-20"))
    cme.settle_unsigned_cards(st, judged(tmp_path, signed, st)[1], DAY)
    want = [{"id": cme.deck_card_id("w/x/y"), "session": "S0001", "signed": "2026-12-20"}]
    assert cme.deck_signed(st) == want
    # sent for a while: the page keeps no list of these to tell when it has read it
    said = {"unsigned": [], "merged": ["S0001"]}
    cme.note_deck_signed(st, said, DAY)
    assert cme.deck_signed(st) == want
    cme.note_deck_signed(st, said, cme.parse_date("2027-06-01"))
    assert st["cards_unsigned"] == []


def test_the_claims_of_released_cards_are_read_in_turn_and_every_one_in_time():
    refs = ["rnd-0123456789abcdef@CARD-%02da#1" % n for n in range(1, 31)]
    st = {"cards_unsigned": [plain("a/b/c%d" % n, claims=[r], all=[r]) for n, r in enumerate(refs)]}
    seen = set()
    for n in range(1, 6):
        st["next_id"] = "S%04d" % n
        got = cme.waiting_subtopics(st)
        assert len(got) == cme.PLAIN_READ
        seen |= set(got)
    assert len(seen) == 30


def test_the_close_asks_nobody_to_sign_them(tmp_path):
    assert cme.cards_unsigned_at_close({"cards_unsigned": [plain()]}, "S0001") is None


def test_other_cards_of_the_round_are_untouched(tmp_path):
    rnd = Round(tmp_path).setup()
    written(rnd, waiting_line(FACT)).save()
    assert "signed" not in released(rnd, OTHER)[0]
