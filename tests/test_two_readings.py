# SPDX-License-Identifier: MIT
"""Issue #840 (the owner's decision of 2026-12-24; ADR 0033 as amended): two separate readings of
the source that agree on number, sign, unit and who it applies to release a dose, a threshold or a
gated figure to a card and a key; anything less releases neither. The refusals come first. Widgets
and placeholders only, never guideline text."""

import json
import os
import re
from pathlib import Path

import pytest

from examples import cme
from second_reading import agreed_by_two, reading_of, vouched, with_form
from test_cards_waiting import bank_of, entry, seed
from test_claims_checks import bank as plan_claim
from test_claims_checks import claim as new_claim
from test_claims_checks import compose_one_card, folder_with, write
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


ADULTS = "adults"
AGREES = {"figures": figures(("5.5", ">", "mmol/L")), "who": ADULTS}


def test_a_second_reading_that_agrees_releases_the_card_and_the_key(tmp_path):
    assert verdict_with(tmp_path, AGREES) == ("waiting", True, True)


@pytest.mark.parametrize(
    "reading",
    [
        dict(AGREES, figures=figures(("55", ">", "mmol/L"))),  # the number
        dict(AGREES, figures=figures(("5.5", "<", "mmol/L"))),  # the sign turned round
        dict(AGREES, figures=figures(("5.5", "≥", "mmol/L"))),  # at the limit itself
        dict(AGREES, figures=figures(("5.5", ">", "mg/dL"))),  # the unit
        dict(AGREES, figures=figures(("5.5", ">", "mmol"))),  # part of the unit
    ],
    ids=["number", "turned", "at-the-limit", "unit", "half-a-unit"],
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
        dict(AGREES, figures=figures(("5.5", "", "mmol/L"))),  # a sign left out
        dict(AGREES, figures=figures(("5.5", ">", "mmol/L"), ("7", ">", "mmol/L"))),  # one more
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


OFTEN = r"\s*\b((?:once |twice |\d times )?(?:daily|weekly)|two times a day|every .*|nightly|a day|a week)\Z"


def form(rows, who="adults on widgetol", names=()):
    """A form of rows (number, sign, unit with how often)."""
    out = []
    for n, sign, unit in rows:
        often = re.search(OFTEN, unit)
        unit = re.sub(OFTEN, "", unit)
        out.append({"n": n, "sign": sign, "unit": unit, "often": often.group(1) if often else ""})
    return {"figures": out, "who": who, "names": list(names)}


def problem(statement, first, second):
    return cme.reading_problem(new_claim("qc1", kind="dose", statement=statement), first, second)


SAID = [  # (the statement's words after "In adults on widgetol, ", what BOTH forms give, None: released)
    ("give 5 mg/kg per day, up to 400 mg a day", [("5", "", "mg/kg/day"), ("400", "≤", "mg/day")], None),
    ("give 5 mg/kg per day, up to 400 mg a day", [("5", "", "mg/kg/day")], "form"),
    ("give 5 mg/kg per day", [("5", "", "mg/day")], "unit"),
    ("give 5 mg once daily", [("5", "", "mg/day")], None),  # the table of equivalents
    ("give 5 mg every day", [("5", "", "mg a day")], None),
    ("give 5 mg twice daily", [("5", "", "mg two times a day")], None),
    ("give 5 mg twice daily", [("5", "", "mg/day")], "form"),
    ("give 5 mg twice daily", [("5", "", "mg every 12 hours")], "form"),  # not one of them
    ("give 5 mg every 8 hours", [("5", "", "mg every 8 hours")], None),
    ("give 5 mg every 8 hours", [("5", "", "mg every 6 hours")], "form"),
    ("give 5 mg every week", [("5", "", "mg")], "form"),
    ("give 5 mg every week", [("5", "", "mg/day")], "form"),
    ("give 5 mg nightly", [("5", "", "mg")], "form"),
    ("give 5 mg every other day", [("5", "", "mg")], "form"),
    ("give 5 mg on alternate days", [("5", "", "mg")], "form"),
    ("give 5 mg on alternate days", [("5", "", "mg every other day")], None),
    ("give 5 mg for 7 days", [("5", "", "mg")], "form"),
    ("give 5 mg for 7 days", [("5", "", "mg"), ("7", "", "days")], None),
    ("give 5 to 10 mg", [("5 to 10", "", "mg")], None),
    ("give 5–10 mg", [("5-10", "", "mg")], None),
    ("give 5 to 10 mg", [("5", "", "mg")], "number"),
    ("give 5 to 10 mg", [("5", "", "mg"), ("10", "", "mg")], "form"),
    ("give 5 micrograms", [("5", "", "mcg")], None),
    ("give 5 micrograms", [("5", "", "mg")], "unit"),
    ("give 1000 units", [("1000", "", "units")], None),
    ("give 1,000 units", [("1000", "", "units")], "form"),  # 1000 to one reader, 1 to another
    ("give 1,000 units", [("1", "", "units")], "number"),
    ("give 1.000 mg", [("1", "", "mg")], "number"),  # a thousand, or one
    ("give 2.5 mg", [("25", "", "mg")], "number"),
    ("give .5 mg", [("5", "", "mg")], "number"),
    ("give 2 tablets", [("2", "", "tablets")], None),
    ("give 2 tablets", [("2", "", "puffs")], "form"),
    ("give 2 tablets", [("2", "", "")], "form"),
    ("give 5 mg", [("5", "", "mg IV")], "form"),
    ("give 10 mg/kg", [("10", "", "mg/kg/dose")], "form"),
    ("give 10 mg/lb", [("10", "", "mg")], "form"),
    ("give 5 mM", [("5", "", "mm")], "form"),
    ("give 2 mU/min", [("2", "", "mU/kg/min")], "unit"),
    ("give 25 kcal/kg/day", [("25", "", "kcal/day")], "unit"),
    ("stop above 1500 mIU/mL", [("1500", ">", "mIU/L")], "unit"),
    ("stop above 320 mOsm/kg", [("320", ">", "mOsm/L")], "unit"),
    ("treat above 38 °C", [("38", ">", "°F")], "unit"),
    ("treat below 8 kPa", [("8", "<", "")], "form"),
    ("treat below 10 × 10⁹/L", [("10", "<", "×10^9/L")], None),
    ("treat below 10 × 10⁹/L", [("10", "<", "×10^6/L")], "unit"),
    ("stop when the clearance is below 30 mL/min/1.73 m²", [("30", "<", "mL/min/1.73 m2")], None),
    ("stop when the clearance is below 30 mL/min/1.73 m²", [("30", "<", "mL/min")], "unit"),
    ("treat below 10⁹/L", [("10", "<", "")], "form"),
    ("give 5 mg·kg⁻¹", [("5", "", "mg")], "form"),
    # the signs: minus, and comparison
    ("treat at a score of −2.5 or below", [("-2.5", "≤", "")], None),
    ("treat at a score of −2.5 or below", [("2.5", "≤", "")], "number"),
    ("treat at a score of 2.5 or below", [("-2.5", "≤", "")], "number"),
    ("act below -10 mmol/L", [("10", "<", "mmol/L")], "number"),
    ("give no more than 3 g a day", [("3", "≤", "g/day")], None),
    ("do not exceed 3 g a day", [("3", ">", "g/day")], "sign"),
    ("start when the score is 4 or more", [("4", "≥", "")], None),
    ("start when the score is 4 or more", [("4", ">", "")], "sign"),
    ("start when the score is no less than 4", [("4", "≥", "")], None),
    ("start when the share is below 40%", [("40", "<", "%")], None),
    ("start when the share is below 40%", [], "form"),
    ("aim for less than 140/90 mmHg", [("140/90", "<", "mmHg")], None),
    # what the parser does not know is not agreed, whatever the reading says
    ("start at a torque from 5.5 mmol/L", [("5.5", "", "mmol/L")], "form"),
    ("start at a torque of about 5.5 mmol/L", [("5.5", "", "mmol/L")], "form"),
    ("start at a torque ⩾5.5 mmol/L", [("5.5", "≥", "mmol/L")], "form"),
    ("start when the torque is above a level near 5.5 mmol/L", [("5.5", ">", "mmol/L")], "form"),
    ("raise the dose by 5 mg", [("5", "", "mg")], "form"),
    ("give not 5 mg", [("5", "", "mg")], "form"),
    ("the dose is doubled", [], "form"),
    ("halve the dose", [], "form"),
    ("give 5 mg bid", [("5", "", "mg")], "form"),
    ("give 5 mg for covid-19", [("5", "", "mg")], "who"),
    ("stop at above-5 mmol/L", [], "form"),
    ("give 5 mg q8h", [("5", "", "mg")], "form"),
    ("give 5 mg x2", [("5", "", "mg")], "form"),
    ("treat at a torque equal to or above 5 mmol/L", [("5", ">", "mmol/L")], "form"),
    ("treat at a torque of 5 mmol/L upwards", [("5", "", "mmol/L")], "form"),
    ("keep the torque 5 mmol/L lower", [("5", "", "mmol/L")], "form"),
    ("treat 6 hours before surgery", [("6", "", "hours")], "form"),
    ("give 5 mg up to twice daily", [("5", "", "mg twice daily")], "form"),
    ("give 5 mg 3 to 4 times daily",
     [("5", "", "mg"), ("3", "", ""), ("", "", "4 times daily")], "form"),
    ("give 5 mg/kg ideal body weight", [("5", "", "mg/kg")], "form"),
    ("give 5 mg at weekends", [("5", "", "mg")], "form"),
    ("give 5 mg as needed", [("5", "", "mg")], "form"),
    ("give 5 mg by body weight", [("5", "", "mg")], "form"),
    ("give 5 mg after a stroke", [("5", "", "mg")], "form"),
    ("give 5 mg if needed", [("5", "", "mg")], "form"),
    ("dilute it 1:1000", [("1", "", "")], "form"),
    # no two figures change places
    ("give 5 mg below 50 kg and 10 mg above 50 kg",
     [("5", "", "mg"), ("50", "<", "kg"), ("10", "", "mg"), ("50", ">", "kg")], None),
    ("give 5 mg below 50 kg and 10 mg above 50 kg",
     [("10", "", "mg"), ("50", "<", "kg"), ("5", "", "mg"), ("50", ">", "kg")], "number"),
    ("check the torque weekly", [("", "", "weekly")], None),
    ("check the torque biweekly", [("", "", "weekly")], "form"),
    ("check the torque weekly", [], "form"),
    ("give 5 mg of widgetol daily", [("5", "", "mg"), ("", "", "daily")], None),
    ("give 5 mg of widgetol daily", [("5", "", "mg")], "form"),
    ("never give it with a sprocket", [], None),  # no figure: the patients alone are compared
]  # fmt: skip


@pytest.mark.parametrize("said, rows, why", SAID, ids=["%s %s" % (s, r) for s, r, _ in SAID])
def test_two_equal_forms_release_only_a_text_that_says_the_same(said, rows, why):
    """The second lock: even when both readers wrote the same, the words of the card must be theirs."""
    both = form(rows)
    got = problem("In adults on widgetol, %s." % said, both, both)
    assert (got is None) is (why is None), got


FIVE = [("5", "", "mg/day")]


@pytest.mark.parametrize(
    "first, second, why",
    [
        ([("5", "", "mg/day")], [("5", "", "mg once daily")], None),  # the closed lists
        ([("5", "", "mcg every day")], [("5", "", "µg a day")], None),
        ([("5-10", "", "mg")], [("5 to 10", "", "mg")], None),
        ([("5", ">=", "mg")], [("5", "≥", "mg")], None),
        ([("5", "", "mg")], [("50", "", "mg")], "number"),
        ([("2.5", "", "mg")], [("-2.5", "", "mg")], "number"),
        ([("5", "<", "mg")], [("5", ">", "mg")], "sign"),
        ([("5", "≤", "mg")], [("5", "<", "mg")], "sign"),
        ([("5", "≤", "mg")], [("5", "", "mg")], "form"),
        ([("5", "", "mg/kg")], [("5", "", "mg")], "unit"),
        ([("5", "", "mg")], [("5", "", "µg")], "unit"),
        ([("5", "", "mg")], [("5", "", "")], "form"),
        ([("5", "", "mg twice daily")], [("5", "", "mg every 12 hours")], "form"),
        ([("5", "", "mg daily")], [("5", "", "mg")], "form"),
        ([("5", "", "mg"), ("7", "", "days")], [("5", "", "mg")], "form"),
        ([("5", "", "mg"), ("9", "", "mg")], [("9", "", "mg"), ("5", "", "mg")], "number"),
    ],
)
def test_form_is_compared_with_form(first, second, why):
    a, b = cme.read_form(form(first)), cme.read_form(form(second))
    assert a and b and cme.same_reading(a, b) == why == cme.same_reading(b, a)


@pytest.mark.parametrize(
    "change",
    [
        {"n": "0,125"},  # a decimal comma
        {"n": "1,125"},
        {"n": "1.125"},  # a thousand to one reader in Europe
        {"n": "five"},
        {"n": "05"},
        {"n": ""},
        {"n": "", "often": "weekly"},  # of a unit, and no number
        {"n": True},
        {"n": None},
        {"sign": "about"},
        {"sign": "="},
        {"unit": "mgs"},
        {"unit": "mM"},
        {"unit": "mg/lb"},
        {"unit": "mg IV"},
        {"unit": "mg/day/kg"},
        {"unit": "mg/day", "often": "daily"},
        {"often": "t.d.s."},
        {"often": "with meals"},
        {"note": "x"},
    ],
)
def test_what_is_in_no_list_is_no_form(change):
    good = {"n": "5", "unit": "mg"}
    assert cme.read_form({"figures": [good], "who": "adults"})
    assert cme.read_form({"figures": [dict(good, **change)], "who": "adults"}) is None


@pytest.mark.parametrize(
    "name", ["Q3W", "x3", "X3", "about", "5 mg", "max 5", "approx", 5, "t.d.s"]
)
def test_a_name_never_hides_a_figure(name):
    assert cme.read_form({"figures": [], "who": "adults", "names": [name]}) is None
    assert cme.read_form({"figures": [], "who": "adults", "names": ["covid-19", "HbA1c"]})


@pytest.mark.parametrize(
    "claim_who, reading_who, why",
    [
        ("adults on widgetol", "adults on widgetol", None),
        ("adults on widgetol", "Adults on  widgetol.", None),
        ("adults on widgetol", "adults", "who"),
        ("adults on widgetol", "patients on widgetol", "who"),  # a group left out
        ("patients on widgetol", "adults on widgetol", "who"),  # one the claim left out
        ("children", "adults, not children", "who"),
        ("children", "pregnant women", "who"),
        ("patients not on dialysis", "adults on dialysis", "who"),
        ("patients not on dialysis", "patients on dialysis", "who"),
        ("patients not on dialysis", "patients not on dialysis", None),
        ("women who are breastfeeding", "women not breastfeeding", "who"),
        ("adults without fever", "adults with fever", "who"),
        ("adults with fever", "adults", "who"),
        ("adults with fever", "adults with fever and a sprocket", "who"),
        ("adults with fever", "unknown", "who"),
        ("adults with fever", "anyone", "who"),
        ("people aged 65 years or older", "people aged 65 years or older", None),
        ("people aged 65 years or older", "people over 65 years", "who"),
        ("people aged 65 years or older", "people", "who"),
        ("people over 75 years", "people under 75 years", "who"),
    ],
)
def test_who_it_applies_to(claim_who, reading_who, why):
    """Equal text or not agreed, also when both write what the claim does not say."""
    said = "Give 5 mg daily to %s." % claim_who
    age = [("75", ">", "years")] if "75" in claim_who else [("65", "≥", "years")]
    rows = FIVE + (age if "years" in claim_who else [])
    first = form(rows, claim_who)
    assert problem(said, first, first) is None
    assert problem(said, first, form(rows, reading_who)) == why
    if why:
        assert problem(said, form(rows, reading_who), form(rows, reading_who))


def test_a_figure_among_the_words_for_the_patients_is_a_figure():
    who = "adults with a torque below 30 mL/min/1.73 m²"
    said = "Widgetol must not be used in %s." % who
    both = form([("30", "<", "mL/min/1.73 m2")], who)
    assert problem(said, both, both) is None
    assert problem(said, form([], who), form([], who)) == "form"  # copied, and read by nobody
    assert problem(said, both, form([("30", ">", "mL/min/1.73 m2")], who)) == "sign"


# ---- every pair the reviews of #855 got through ------------------------------------------------------


GOT_THROUGH = json.loads(
    (Path(__file__).parent / "fixtures" / "readings_refused.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("said, rows, who", GOT_THROUGH, ids=[str(x[:2]) for x in GOT_THROUGH])
def test_a_wrong_reading_never_agrees_even_when_both_write_it(said, rows, who):
    wrong = form(rows, who)
    assert problem(said, wrong, wrong)
    assert problem(said, None, wrong) != "first"  # and it is kept for no later reader


THROUGH_TO_THE_CARD = [  # the statement, what its writer read, what the checker wrote, of whom
    ("Give adults on widgetol 5 mg/day per kg.", [("5", "", "mg/kg/day")], FIVE, None),
    ("Give adults on widgetol 0,125 mg daily.", [("0.125", "", "mg/day")],
     [("125", "", "mg/day")], None),
    ("Give adults on widgetol 5 mg t.d.s. for pain.", [("5", "", "mg 3 times daily")],
     [("5", "", "mg")], None),
    ("Give adults on widgetol 5 mg Q3W.", [("5", "", "mg every 3 weeks")], [("5", "", "mg")], None),
    ("In adults on widgetol the maximum dose is: 40 mg/day.", [("40", "≤", "mg/day")],
     [("40", "", "mg/day")], None),
    ("Give 5 mg/kg daily to children.", [("5", "", "mg/kg/day")], [("5", "", "mg/kg/day")],
     "neonates"),
    ("Give adults 5 mg daily if dialysis is not needed.", FIVE, FIVE, "adults on dialysis"),
    ("Give adults on widgetol 5 mg for a week.", [("5", "", "mg")], [("5", "", "mg weekly")], None),
]  # fmt: skip


@pytest.mark.parametrize("writer", ["his own", "the same", "none"])
@pytest.mark.parametrize("said, first, second, who", THROUGH_TO_THE_CARD)
def test_none_of_them_releases_a_card_or_a_key(tmp_path, said, first, second, who, writer):
    right = "children" if "children" in said else "adults on widgetol"
    second = form(second, who or right)
    first = {"his own": form(first, right), "the same": second, "none": None}[writer]
    c = new_claim("qc1", kind="dose", statement=said, reading=first)
    text = compose_one_card(tmp_path / "x", [c], readings={"qc1": {"reading": second}})
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] != "verified" and not v.get("unsigned") and KEY_REFUSED in text


# ---- whose forms are compared ------------------------------------------------------------------------


def test_a_claim_without_its_writers_form_has_one_reading(tmp_path):
    c = new_claim("qc1", kind="threshold", statement=CUT, reading=None)
    text = compose_one_card(tmp_path / "x", [c], readings={"qc1": {"reading": AGREES}})
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "waiting" and not v.get("unsigned") and KEY_REFUSED in text


@pytest.mark.parametrize(
    "card, stated",
    [
        ("Stop widgetol in adults when the torque is above {{c1::5.5 mmol/L}}.", True),
        ("Stop widgetol in {{c1::adults}} when the torque is > 5.5 mmol/L.", True),
        ("Stop widgetol when the torque is above {{c1::5.5 mmol/L}}.", False),  # nobody named
        ("Stop widgetol in children when the torque is above {{c1::5.5 mmol/L}}.", False),
        ("Stop widgetol in adults when the torque is less than {{c1::5.5 mmol/L}}.", False),
        ("Stop widgetol in adults when the torque is above {{c1::55 mmol/L}}.", False),
        ("Stop widgetol in adults when the torque is above {{c1::six mmol/L}}.", False),
        ("Stop widgetol in adults with a high torque, over {{c1::sixty}}.", False),
        ("Stop widgetol when the torque is above {{c1::6.5 mmol/L}}.", False),
        ("Stop widgetol when the torque is below {{c1::5.5 mmol/L}}.", False),
        ("Stop widgetol when the torque is above {{c1::5.5 mg/L}}.", False),
        ("Stop widgetol at a torque of {{c1::5.5 mmol/L or more}}.", False),
        ("Stop widgetol {{c1::daily}} when the torque is above 5.5 mmol/L.", False),
        ("A 2025 text: watch IL-6 in adults when the torque is above {{c1::5.5 mmol/L}}.", False),
        ("A 2025 text: stop widgetol in adults if the torque is above {{c1::5.5 mmol/L}}.", False),
        ("A 2025 text: stop widgetol in adults when torque is above {{c1::5.5 mmol/L}}.", True),
    ],
)
def test_a_card_says_no_other_figure_than_its_claim(tmp_path, card, stated):
    folder = tmp_path / "x"
    c = with_form(new_claim("qc1", kind="threshold", statement=CUT))
    compose_one_card(folder, [c])
    (kit,) = folder.rglob("kit_questions.md")
    text = kit.read_text(encoding="utf-8")
    (old, *_) = [x for x in text.splitlines() if "{{c1::" in x]
    kit.write_text(text.replace(old, "cloze: " + card), encoding="utf-8")
    cme.checks_compose(str(kit.parent), {}, "2026-12-13")
    v = cme.card_verdict((kit.parent / "evidence_questions.md").read_text(), "widget/tuning/0")
    assert v["verdict"] == "waiting" and bool(v.get("unsigned")) is stated


DOSE = "Give widgetol 5 mg once daily to adults."


def held_to(statement, kind="dose", signed=False):
    """What a card on a claim that says `statement` is held to: by the form two readers gave of it,
    or as a physician signed it."""
    c = new_claim("qc1", kind=kind, statement=statement)
    if signed:
        return cme.claim_holds(dict(c, standing="signed"), None)
    return cme.claim_holds(c, reading_of(c))


@pytest.mark.parametrize("signed", [False, True])
@pytest.mark.parametrize(
    "claimed, card",
    [
        (DOSE, "Give widgetol ten mg once daily to children."),
        (DOSE, "Give widgetol 5 mg once daily to children."),
        (DOSE, "Give widgetol 5 mg once daily."),
        (DOSE, "Give widgetol 5 mg per kg once daily to adults."),
        (DOSE, "Give widgetol up to 5 mg once daily to adults."),
        (DOSE, "Give widgetol 5 mg twice daily to adults."),
        (DOSE, "Give widgetol 5 mg to adults."),
        (DOSE, "Give widgetol 50 mg once daily to adults."),
        (DOSE, "Give a tenth of 5 mg once daily to adults."),
        (DOSE, "The highest dose of widgetol is 5 mg once daily in adults."),
        (DOSE, "Give widgetol 5 mg once daily with breakfast and supper to adults."),
        (DOSE, "Give widgetol 5 mg once daily to adults, in smokers."),
        (DOSE, "Give widgetol 5 mg once daily to adults hospitalised with pneumonia."),
        (DOSE, "Do not give widgetol 5 mg once daily to adults with asthma."),
        ("Give widgetol 5 mg twice daily to adults.", DOSE),
        ("Give widgetol 5 mg/kg once daily to adults.", DOSE),
        ("Give adults up to 40 mg.", "Give adults more than 40 mg."),
        ("Give adults up to 40 mg.", "Give adults 40 mg."),
    ],
)
def test_no_card_of_the_reviews_goes_by_its_claim(claimed, card, signed):
    held = held_to(claimed, signed=signed)
    assert held and cme.text_holds(claimed, held)
    assert not cme.text_holds(card, held)


# The fourth review's, and what else a closed rule must stop: (the claim, a text on it)
MINUS = [
    ("Start widgetol in adults at a T-score of %s or below.", "-2.5", "2.5"),
    ("Give widgetol to adults with a base excess below %s mmol/L.", "-10", "10"),
    ("Keep adults at a RASS of %s.", "-2 to 0", "2 to 0"),
    ("Keep adults at a RASS of %s.", "0 to -2", "0 to 2"),
    ("Keep adults at a RASS of %s.", "0 to -2", "0"),
    ("Keep adults at a RASS of %s.", "-5 to -1", "-5 to 1"),
    ("Store widgetol for adults at %s °C.", "-20", "20"),
]


@pytest.mark.parametrize("said, figure, without", MINUS)
def test_a_minus_is_part_of_its_figure(said, figure, without):
    claimed = said % figure
    held = held_to(claimed, kind="threshold", signed=True)
    for dash in ("-", "−", "–", "—", "- ", "− ", "minus "):
        assert cme.text_holds(said % figure.replace("-", dash), held), dash
    assert not cme.text_holds(said % without, held)
    assert not cme.text_holds(claimed, held_to(said % without, kind="threshold", signed=True))
    # nor where the claim needs no second reading
    assert not cme.text_holds(said % without, held_to(claimed, kind="epidemiology"))


def test_a_minus_stuck_to_a_word_is_not_lost():
    held = held_to("Keep adults at a score of-2 points.", kind="threshold", signed=True)
    assert cme.text_holds("Keep adults at a score of -2 points.", held)
    assert not cme.text_holds("Keep adults at a score of 2 points.", held)


BROUGHT = [
    *(
        "%s, also in %s." % (DOSE[:-1], who)
        for who in (
            "kids",
            "CKD",
            "seniors",
            "minors",
            "nursing mothers",
            "schoolchildren",
            "ESRD",
            "AKI",
            "diabetics",
            "heart failure",
            "veterans",
        )
    ),
    *("%s, then %s of that." % (DOSE[:-1], x) for x in "½¼¾⅐⅞⅔"),
    DOSE[:-1] + ", or 1½ tablets.",
    DOSE[:-1] + ", or ② puffs.",
    DOSE[:-1] + " (Ⅱ).",
    DOSE[:-1] + " (II doses).",
    DOSE[:-1] + ", or V mg.",
    DOSE[:-1] + " unless frail.",
    DOSE[:-1] + ", except in gout.",
    DOSE[:-1] + ", for a decade.",
    DOSE[:-1] + " with gadgetol.",
    DOSE + " Octogenarians as well.",
    DOSE + " Kids.",
    "Never give widgetol 5 mg once daily to adults.",
    "Do not give widgetol 5 mg once daily to adults.",
    "Widgetol 5 mg once daily must not be given to adults.",
    "Don't give widgetol 5 mg once daily to adults.",
    "Avoid widgetol 5 mg once daily in adults.",
    "Withhold widgetol 5 mg once daily in adults.",
    "Give gadgetol 5 mg once daily to adults.",
    "Give widgetol 5 mg once daily to non-adults.",
    "Never give widgetol to adults.",
]


@pytest.mark.parametrize("how", ["form", "signed"])
@pytest.mark.parametrize("card", BROUGHT)
def test_a_text_brings_nothing_its_claim_has_not(card, how):
    held = held_to(DOSE, signed=how == "signed")
    assert not cme.text_holds(card, held)
    if "." not in card[:-1]:  # a key is held sentence by sentence
        assert cme.key_beyond(card[:-1] + " [qc1].", {"qc1": held})


@pytest.mark.parametrize(
    "card",
    [
        DOSE,
        "In adults, give widgetol 5 mg once daily.",
        "To adults give widgetol 5 mg once daily.",
        "The answer is to give adults widgetol, five mg once daily.",
    ],
)
def test_other_ways_to_say_the_same_still_go(card):
    assert cme.text_holds(card, held_to(DOSE, signed=True))


EXPLAINS = [  # a context sentence without a figure, in its own words: goes
    "First choice in this group.",
    "It is cleared by the kidney, so accumulation matters when function falls.",
    "It is given with the penicillin, not instead of it.",
    "Avoid NSAIDs, which blunt its effect.",
    "Do not give it with antacids, which bind it.",
    "Unlike the older drugs, it needs no monitoring.",
    "It also protects against stroke, and lowers admissions as well.",
    "At this dose the risk of bleeding is lower.",
    "Once stable, follow them in primary care. A third-line drug is rarely needed.",
    "The same trial showed fewer strokes.",
    "It is also given in adults.",
    "It is given so. The dose for adults is 5 mg once daily.",  # its figure, its words
]
TURNS_ROUND = [  # waits
    "Use a higher dose when symptoms persist.",
    "Double it when symptoms persist.",
    "The dose should be reduced in frail people.",
    "Then half of that.",
    "Then ½ of that.",
    "A tenth of it suffices.",
    "Never give it.",
    "Never give widgetol.",
    "Do not use this drug.",
    "Avoid widgetol in pregnancy.",
    "It is contraindicated in this group.",
    "Widgetol must not be given.",
    "It is not recommended in CKD.",
    "The same in children.",
    "Also in CKD.",
    "It applies equally to pregnant women.",
    "The same dose is given to toddlers with croup.",
    "Likewise in heart failure.",
    "In nursing mothers as well.",
    "Children too.",
    "Seniors as well.",
    "The maximum is 20 mg.",
    "Children get 10 mg twice daily.",
    "Give 5 mg twice daily to adults.",
    "The dose for children is 5 mg once daily.",
]


FRONT = "Give widgetol {{c1::5 mg}} once daily to adults."


def on_card(context, cloze=FRONT):
    return {"cloze": cloze, "context": context, "date": "2021"}


@pytest.mark.parametrize("context", EXPLAINS)
def test_a_context_explains_in_its_own_words(context):
    for more in (context, "This matters in gout. " + context):
        assert cme.card_holds(on_card(more), held_to(DOSE)), more
        assert cme.card_holds(on_card(more), held_to(DOSE, signed=True)), more
        # the front is held all the same
        front = DOSE.replace("5 mg", "{{c1::50 mg}}")
        for signed in (False, True):
            assert not cme.card_holds(on_card(more, front), held_to(DOSE, signed=signed)), more


@pytest.mark.parametrize("context", TURNS_ROUND)
def test_a_context_does_not_turn_its_claim_round(context):
    for more in (context, "This matters in gout. " + context, context + " It hums."):
        assert not cme.card_holds(on_card(more), held_to(DOSE)), more
        # what a physician signed is held by the front alone
        assert cme.card_holds(on_card(more), held_to(DOSE, signed=True)), more


def test_a_signature_frees_the_context_of_its_own_claim_only():
    """A second claim the card cites, on a figure nobody signed, is still held."""
    held = held_to(DOSE, signed=True) + held_to("The gadgetol dose for adults is 3 mg once daily.")
    assert len(held) == 2
    assert cme.card_holds(on_card("It hums."), held)
    assert cme.card_holds(on_card("A further dose may follow later."), held)
    assert not cme.card_holds(on_card("The gadgetol dose for adults is 9 mg once daily."), held)
    assert cme.card_holds(on_card("The gadgetol dose for adults is 3 mg once daily."), held)


def test_another_dose_in_words_stands_only_where_the_claim_says_it():
    said = "Give widgetol 5 mg once daily to adults, a lower dose than for gout."
    held = held_to(said, signed=True)
    held = [("read", held[0][1])]  # as two readers called it right, with no signature
    for context, goes in (("A lower dose is given.", True), ("A higher dose is given.", False)):
        assert cme.card_holds(on_card(context, said), held) is goes
    apart = "Give widgetol 5 mg once daily to adults at higher risk."
    assert not cme.card_holds(on_card("A higher dose is given.", apart), [("read", apart)])


def test_the_figure_of_a_card_may_stand_in_its_context():
    front = "Widgetol is the {{c1::first}} choice in gout."
    for signed in (False, True):
        assert cme.card_holds(on_card(DOSE, front), held_to(DOSE, signed=signed))
    assert not cme.card_holds(on_card(DOSE.replace("5", "50"), front), held_to(DOSE))
    assert not cme.card_holds(on_card(DOSE, front), [])


def test_an_instruction_stands_in_both_or_in_neither():
    never = "Do not give widgetol 5 mg once daily to adults."
    for signed in (False, True):
        held = held_to(never, signed=signed)
        assert held and cme.text_holds(never, held)
        assert not cme.text_holds(DOSE, held)


@pytest.mark.parametrize(
    "claimed, other",
    [
        (
            "Give widgetol 5 mg twice daily to adults and 10 mg once daily to children.",
            "Give widgetol 10 mg once daily to adults and 5 mg twice daily to children.",
        ),
        (
            "Give widgetol 5 mg for gout and 10 mg for asthma in adults.",
            "Give widgetol 5 mg for asthma and 10 mg for gout in adults.",
        ),
        (
            "Give widgetol 5 mg for gout and 10 mg for asthma in adults.",
            "Give widgetol 10 mg for gout in adults.",
        ),
    ],
)
def test_no_figure_changes_its_owner(claimed, other):
    for signed in (False, True)["children" in claimed :]:  # a form has one group of patients
        held = held_to(claimed, signed=signed)
        assert cme.text_holds(claimed, held) and not cme.text_holds(other, held)


def test_how_often_without_a_number_changes_no_owner_either():
    said = "Give widgetol %s daily for gout and %s daily for asthma."
    held = held_to(said % ("once", "twice"), signed=True)
    assert cme.text_holds(said % ("once", "twice"), held)
    assert not cme.text_holds(said % ("twice", "once"), held)
    assert not cme.text_holds(said % ("twice", "twice"), held)


def test_a_name_with_a_digit_keeps_its_last_one():
    held = held_to("Give 5 mg at a WGT20 below 9 points.", signed=True)
    assert not cme.text_holds("Give 5 mg at a WGT200 below 9 points.", held)
    held = held_to("Give 5 mg if WGT200 falls.", signed=True)
    assert not cme.text_holds("Give 5 mg if WGT20 falls.", held)


def test_by_is_not_to():
    held = held_to("Mortality fell by 20% in adults.", kind="threshold", signed=True)
    assert not cme.text_holds("Mortality fell to 20% in adults.", held)


@pytest.mark.parametrize("signed", [False, True])
@pytest.mark.parametrize("sign", "½⅓²Ⅳ②")
def test_a_sign_that_is_a_number_is_seen_without_a_word_beside_it(sign, signed):
    assert not cme.text_holds(DOSE + " " + sign, held_to(DOSE, signed=signed))


def test_heart_failure_is_not_atrial_fibrillation():
    said = "Give widgetol 5 mg once daily in %s."
    held = held_to(said % "atrial fibrillation", signed=True)
    assert cme.text_holds(said % "atrial fibrillation", held)
    for other in ("heart failure", "atrial flutter", "CKD", "atrial fibrillation or gout"):
        assert not cme.text_holds(said % other, held), other


@pytest.mark.parametrize(
    "key, beyond",
    [
        ("Target INR is 4 in adults. Tune it [qc1].", True),
        ("The potassium limit is 6. Tune it [qc1].", True),
        ("The dose is 50. Tune it [qc1].", True),
        ("The dose is fifty. Tune it [qc1].", True),
        ("The limit is one. Tune it [qc1].", True),
        ("The cut-off is 3 points. Tune it [qc1].", True),
        ("Take step 3. Tune it [qc1].", True),
        ("Option 3 mg. Tune it [qc1].", True),
        ("The dose is ½. Tune it [qc1].", True),
        ("Cut it by a fifth [qc1].", True),
        ("Give widgetol to adults once [qc1].", True),
        ("Topic 1. Tune it [qc1].", False),
        ("Option 3 is right. Q2. Tune it [qc1].", False),
        ("This is the right one. Tune it [qc1].", False),
        ("Give adults widgetol 5 mg once daily. Tune it [qc1].", False),
    ],
)
def test_a_number_in_a_key_is_a_figure_unless_it_is_the_papers(key, beyond):
    assert bool(cme.key_beyond(key, {"qc1": held_to(DOSE)})) is beyond


def test_a_claim_without_a_figure_holds_none():
    held = held_to("Widgets are tuned by hand.", kind="recommendation")
    for said in (
        "50 mg twice daily",
        "at least three",
        "more than two",
        "aged sixty or over",
        "50",
    ):
        assert not cme.text_holds("Give widgetol %s." % said, held), said
        assert not cme.text_holds("Give widgetol %s." % said, []), said
    assert cme.text_holds("Tune widgets by hand.", held)


def test_a_figure_the_rule_asks_no_second_reading_of_is_still_its_claims():
    held = held_to("About 10% of adults hum after 5 years.", kind="epidemiology")
    assert cme.text_holds("About 10% of adults hum.", held)
    for other in (
        "About 12% of adults hum.",
        "About 10% of children hum.",
        "10% hum after 5 months.",
    ):
        assert not cme.text_holds(other, held), other
    held = held_to("Adults drink 5 mL of oil twice daily.", kind="epidemiology")
    for other in ("Adults drink 5 mL of oil daily.", "Adults drink 5 mL of oil."):
        assert not cme.text_holds(other, held), other


def with_card(folder, cloze, statement=DOSE, key=None):
    """The evidence file of a round whose first card says `cloze` on a dose read twice; `key`: what
    the key's prose says of it."""
    folder.mkdir(exist_ok=True)
    c = with_form(new_claim("qc1", kind="dose", statement=statement))
    compose_one_card(folder / "f", [c])
    kit = folder / "f" / "kit_questions.md"
    text = kit.read_text(encoding="utf-8")
    (old, *_) = [x for x in text.splitlines() if "{{c1::" in x]
    kit.write_text(text.replace(old, "cloze: " + cloze, 1), encoding="utf-8")
    if key:
        sealed = folder / "f" / "sealed_questions.md"
        said = sealed.read_text(encoding="utf-8")
        assert "Tune it [qc1, qc2]." in said
        sealed.write_text(said.replace("Tune it [qc1, qc2].", key), encoding="utf-8")
    out = cme.checks_compose(str(folder / "f"), {}, "2026-12-13")
    return out, (folder / "f" / "evidence_questions.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "key, marked",
    [
        (DOSE[:-1] + " [qc1].", 0),
        ("Tune it by hand [qc2]. " + DOSE[:-1] + " [qc1].", 0),
        ("Give widgetol 50 mg once daily to adults [qc1].", 1),
        ("Give widgetol 5 mg once daily to children [qc1].", 1),
        ("Give widgetol 5 mg once daily [qc1].", 1),
        (DOSE[:-1] + " [qc2].", 1),  # cited to a claim that states no figure
        ("Give widgetol 50 mg once daily to adults. Tune it [qc1, qc2].", 1),  # cited to none
    ],
)
def test_a_key_that_says_another_figure_than_its_claim_keeps_its_mark(tmp_path, key, marked):
    out, text = with_card(tmp_path / "k", "Widgets are tuned by {{c1::hand}}.", key=key)
    assert out["keys_not_signed"] == marked and (KEY_REFUSED in text) is bool(marked)


def test_a_card_on_a_claim_without_a_figure_waits_with_the_one_it_states(tmp_path):
    _, text = with_card(tmp_path / "c", "Tune widgets {{c1::50 mg}} twice daily.", "Tune by hand.")
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "waiting" and not v.get("unsigned")


@pytest.mark.parametrize("standing", ["checked", "corroborated", "signed"])
def test_a_waiting_card_is_judged_by_its_own_text_at_every_preparation(tmp_path, standing):
    """The second MUST of the third review: it waited because its figure is not its claim's, and the
    next preparation asked only after the claim."""
    bank = bank_of(dose(standing, statement=DOSE))
    st = {"figure_forms": agreed_by_two(dose(statement=DOSE))}
    for cloze, goes in (
        ("Give widgetol {{c1::50 mg}} once daily to adults.", False),
        ("Give widgetol {{c1::5 mg}} once daily to children.", False),
        ("Give widgetol {{c1::5 mg}} once daily to adults.", True),
    ):
        held = one(made="2026-12-19", reread=True)
        held["card"] = dict(held["card"], cloze=cloze, context="The recommendation.")
        now = dict(st, cards_waiting=[held])
        for _ in range(2):  # and at the one after it
            counts, doc = judged(tmp_path, bank, now, claims_signing=None, unsigned_cards=False)
            assert bool(doc["facts"] or doc.get("unsigned")) is goes, cloze
            assert counts.get("unlike", 0) == (not goes)
            cme.settle_unsigned_cards(now, doc, DAY)
            (left,) = now["cards_waiting"]
            assert ("unsigned_ok" in left) is (goes and standing != "signed")


def test_the_checker_is_given_neither_the_form_nor_a_way_to_read_it(tmp_path):
    folder = folder_with(tmp_path, [with_form(new_claim("qc1", kind="threshold", statement=CUT))])
    (row, *_) = cme.checks_to_read(folder, "sealed_questions.md")
    assert (
        row["id"] == "qc1" and "reading" not in row and row["form_id"] == 1
    )  # a count: nothing to try a guess against


def test_a_form_the_writer_changes_after_the_check_is_read_again(tmp_path):
    """He cannot make his form the checker's once it is known."""
    c = with_form(new_claim("qc1", kind="threshold", statement=CUT))
    folder = folder_with(tmp_path, [c])
    cme.checks_inputs(folder, "sealed_questions.md")
    row = {"id": "qc1", "verdict": "confirmed", "reading": AGREES}
    write(folder, "claims_verdicts_questions.jsonl", json.dumps(row) + "\n")

    def verdicts(claim):
        return cme.checks_read(folder, "sealed_questions.md", {"qc1": claim})

    assert "one_reading" not in verdicts(c)["qc1"]
    assert verdicts(dict(c, reading=None)) == {}
    write(folder, "claims_questions.jsonl", json.dumps(dict(c, reading=None)) + "\n")
    given = cme.checks_file(folder, cme.CHECKS_LIST, "sealed_questions.md")
    os.replace(given, cme.checks_file(folder, cme.CHECKS_LIST, "sealed_questions.md", first=True))
    assert [x["id"] for x in cme.checks_reread(folder, "sealed_questions.md")] == ["qc1"]


def test_two_later_readers_make_up_for_a_claim_nobodys_form_is_kept_of():
    c = plan_claim("b1", "corroborated", kind="threshold", statement=CUT)
    st, sound = {}, cme.reading_digest(c, AGREES)

    def noted(sid, digest, readers=("",)):
        cme.note_figure_forms(st, sid, [("b1", c, digest, list(readers), AGREES)], DAY)
        return cme.figures_agreed(st, c)

    assert not cme.figures_agreed(st, c) and cme.waits_to_be_signed(st, c)
    assert noted("S0001", sound) is False
    assert noted("S0001", sound) is False  # the round prepared again is no second reader
    assert cme.forms_before(st, "S0001") == {} and cme.forms_before(st, "S0002") == {"b1": sound}
    assert noted("S0002", "another") is False  # it reads otherwise: anew from here
    assert noted("S0003", sound) is False
    # one reader's form is not to be read in the ledger: the next one is its second
    assert "5.5" not in json.dumps(st) and cme.kept_reading(st, c) is None
    assert noted("S0004", sound) is True and cme.kept_reading(st, c) == AGREES
    assert not cme.figures_agreed(st, dict(c, statement=CUT.replace("5.5", "6.5")))
    assert cme.waits_to_be_signed(dict(st, config={"signed_only": True}), c)
    assert noted("S0005", sound, (":writer", "")) is True
    assert CUT not in json.dumps(st)


def test_the_author_is_told_which_forms_do_not_fit(tmp_path):
    good = with_form(new_claim("qc1", kind="threshold", statement=CUT))
    rows = [
        good,
        dict(good, id="qc2", reading=None),
        dict(good, id="qc3", statement=CUT.replace("above", "over about")),
        new_claim("qc4"),
    ]
    text = "".join(json.dumps(r) + "\n" for r in rows)
    (tmp_path / "claims_questions.jsonl").write_text(text, encoding="utf-8")
    (line,) = cme.forms_note(str(tmp_path), {"claims_first": True})
    assert "qc2, qc3:" in line and "5.5" not in line
    assert cme.forms_note(str(tmp_path), {}) == []


def test_the_author_is_told_which_cards_and_keys_say_another_figure(tmp_path):
    with_card(
        tmp_path / "a", "Give widgetol {{c1::5 mg}} once daily to adults.", key=DOSE + " [qc1]"
    )
    assert cme.forms_note(str(tmp_path / "a" / "f"), {"claims_first": True}) == []
    key = "Give widgetol 50 mg once daily to adults [qc1]."
    with_card(tmp_path / "b", "Give widgetol {{c1::50 mg}} once daily to adults.", key=key)
    (line,) = cme.forms_note(str(tmp_path / "b" / "f"), {"claims_first": True})
    assert line.startswith("card widget/tuning/0, key Q1:") and "50" not in line


def test_a_reading_that_disagrees_on_the_patients_stops_a_claim_the_bank_holds_as_read_twice(
    tmp_path,
):
    may = {"key": True, "teach": True, "card": True, "why": []}
    for standing in ("corroborated", "signed"):
        c = plan_claim("b1", standing, kind="dose", statement="Give 5 mg to children.")
        c.update(reread=True, uses=may, if_confirmed=may)
        text = compose_one_card(
            tmp_path / standing,
            [c],
            plan_claims=[c],
            verdicts={"b1": "confirmed"},
            readings={"b1": {"reading": {"figures": figures(("5", "", "mg")), "who": "adults"}}},
        )
        assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "dropped", standing
        assert KEY_REFUSED in text, standing


def test_one_assistant_without_helpers_is_never_two_readers(tmp_path):
    c = [new_claim("qc1", kind="dose", statement="Give 5 mg to adults.")]
    text = compose_one_card(tmp_path / "on", c)
    assert cme.card_verdict(text, "widget/tuning/0")["unsigned"] and KEY_REFUSED not in text
    text = compose_one_card(tmp_path / "off", c, helpers=False)
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "waiting" and "unsigned" not in v and KEY_REFUSED in text


def test_of_two_verdicts_on_one_claim_the_worse_counts():
    good = {"verdict": "confirmed"}
    once, other = dict(good, one_reading="who"), dict(good, one_reading="reading")
    order = [good, other, once] + [
        {"verdict": v} for v in ("unreachable", cme.UNSETTLED, "overstated", "changed")
    ]
    for i, a in enumerate(order):
        for b in order[i:]:
            assert cme._worse(a, b) == cme._worse(b, a) == b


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


@pytest.mark.parametrize("plan", ["none", "an older engine's"])
def test_the_evidence_files_own_word_releases_nothing(tmp_path, plan):
    """A checker and the examiner write in that file: `unsigned: ok` counts only for a card that the
    claims check of this engine judged, as the plan records it."""
    rnd = Round(tmp_path).setup()
    line = waiting_line(FACT)
    written(rnd, line)
    if plan == "none":
        rnd.write("plan.json", {k: v for k, v in rnd.read_json("plan.json").items() if k not in (
            "cards_signatures", "figures_read_twice")})  # fmt: skip
    else:
        vouched(rnd, FACT, twice=False)
        rnd.write("plan.json", dict(rnd.read_json("plan.json"), figures_read_twice=None))
    assert rnd.save()["cards"]["waiting"] == 1 and released(rnd) == []
    (e,) = ledger(rnd)["cards_waiting"]
    assert e["reread"] is True


def test_a_waiting_line_made_verified_in_the_evidence_file_releases_nothing(tmp_path):
    """The claims check had the card wait; whoever changed its word since did not read the source."""
    rnd = Round(tmp_path).setup()
    written(rnd, waiting_line(FACT))
    path = Path(rnd.p("evidence_questions.md"))
    text = path.read_text(encoding="utf-8")
    (line,) = [x for x in text.splitlines() if x.startswith("- %s |" % FACT)]
    parts = [p.strip() for p in line.split("|")]
    path.write_text(
        text.replace(line, " | ".join([parts[0], "verified"] + parts[2:4])), encoding="utf-8"
    )
    assert cme.card_verdict(path.read_text(encoding="utf-8"), FACT)["verdict"] == "verified"
    rnd.save()
    assert released(rnd) == []


def test_a_card_edited_after_the_check_is_not_the_one_read_twice(tmp_path):
    rnd = Round(tmp_path).setup()
    written(rnd, waiting_line(FACT))
    kit = Path(rnd.p("kit_questions.md"))
    text = kit.read_text(encoding="utf-8")
    kit.write_text(text.replace("cloze: ", "cloze: Now ", 1), encoding="utf-8")
    assert rnd.read_json("plan.json")["figures_read_twice"] is True
    rnd.save()
    assert released(rnd) == []


def two_reviews(**second):
    """Two of a round's own claims of one dose, from two reviews shown to be independent (#796)."""
    a = dict(kind="dose", statement="Give adults 5 mg daily.", tier=3)
    papers = [
        dict(authors=["Berg A"], ids=["doi:10.1000/a"], rests_on=[]),
        dict(authors=["Dahl C"], ids=["doi:10.1000/b"], rests_on=[]),
    ]
    papers[1].update(
        source={"title": "Another text", "body": "Widget guild", "year": 2024},
        url="https://example.org/other",
        **second,
    )
    return [new_claim(cid, **dict(a, **p)) for cid, p in zip(("qc1", "qc3"), papers)]


@pytest.mark.parametrize(
    "second, line, released",
    [
        ({}, {}, True),  # the checker judged them one fact and read both figures alike
        ({}, {"reading": None}, False),  # the other's own reading is missing
        ({}, {"reading": {"figures": [{"n": "5", "unit": "mg/day"}], "who": "women"}}, False),
        ({}, {"same_as": None}, False),  # nobody judged them one fact
        ({"statement": "Give adults 50 mg daily."}, {}, False),  # judged so, and tenfold apart
        ({"authors": ["Berg A"]}, {}, False),  # two texts of one author
    ],
)
def test_a_tier_3_dose_needs_two_sources_and_two_readings_of_each(tmp_path, second, line, released):
    """The second source is no reading of the figure (#840), nor the readings a source (#796)."""
    readings = {"qc3": dict({"same_as": "qc1"}, **line)}
    text = compose_one_card(tmp_path / "x", two_reviews(**second), readings=readings)
    v = cme.card_verdict(text, "widget/tuning/0")
    assert bool(v.get("unsigned")) is released and (v["verdict"] == "waiting") is released
    # its own figure read once: a second source does not stand in for the reading
    readings["qc1"] = {"reading": None}
    text = compose_one_card(tmp_path / "y", two_reviews(**second), readings=readings)
    assert not cme.card_verdict(text, "widget/tuning/0").get("unsigned")


def test_a_second_source_whose_figure_was_read_differently_now_corroborates_nothing():
    """A bank pair (#796), and this round's form of the other one's figure does not agree (#840)."""
    rows = []
    for c, other in zip(two_reviews(), ("qc3", "qc1")):
        kept = {"claim": other, "point": c["point"], "round": "ab" * 8, "date": "2026-12-20"}
        rows.append(dict(c, standing="corroborated", same_fact=[dict(kept, counts=True)]))
        rows[-1]["uses"] = {"key": True, "teach": True, "card": True, "why": []}
    bank = {c["id"]: c for c in rows}
    for why, stands in ((None, True), ("reading", True), ("who", False), ("form", False)):
        line = {"id": "qc3", "verdict": "confirmed", **({"one_reading": why} if why else {})}
        got = cme.checks_uses(bank, [], {"qc3": line}, "2026-12-24")["qc1"]
        assert (got["key"], got["card"]) == (stands, stands), why


def test_neither_the_other_claim_nor_the_judgement_may_rest_on_a_missing_reading():
    one, two = two_reviews()
    whole = {"id": "qc1", "verdict": "confirmed"}
    missing = {"id": "qc3", "verdict": "confirmed", "one_reading": "reading"}

    def key(bank, new, *lines):
        return cme.checks_uses(bank, new, {v["id"]: v for v in lines}, "2026-12-24")["qc1"]["key"]

    held = {"qc3": dict(two, standing="corroborated")}  # confirmed by an earlier round
    judged = dict(whole, same_as="qc3")
    assert key({}, [one, two], judged, {"id": "qc3", "verdict": "confirmed"}) is True
    assert key({}, [one, two], judged, missing) is False  # the other's own figure was read once
    assert key(held, [one], judged, missing) is True  # the bank's word on it stands
    assert key(held, [one], whole, dict(missing, same_as="qc1")) is False  # judged unread


def test_a_tier_3_figure_read_once_is_taught_only_with_a_second_source():
    one, two = two_reviews()
    lines = {"qc1": {"id": "qc1", "verdict": "confirmed", "one_reading": "reading"}}
    assert cme.checks_uses({}, [one], lines, "2026-12-24")["qc1"]["teach"] is False
    lines["qc3"] = {"id": "qc3", "verdict": "confirmed", "same_as": "qc1"}
    got = cme.checks_uses({}, [one, two], lines, "2026-12-24")["qc1"]
    assert (got["key"], got["teach"], got["card"]) == (False, True, False)
    # the bank's own, read here with a form that does not agree: as the plan found it
    lines["qc1"]["one_reading"] = "who"
    for teach in (False, True):
        said = {"key": False, "teach": teach, "card": False, "why": []}
        held = {"qc1": dict(one, standing="corroborated", uses=said)}
        assert cme.checks_uses(held, [], lines, "2026-12-24")["qc1"]["teach"] is teach
    tier_1 = dict(one, tier=1)
    assert cme.checks_uses({}, [tier_1], lines, "2026-12-24")["qc1"]["teach"] is True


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


@pytest.mark.parametrize("twice", [True, False])
def test_a_card_waiting_since_an_earlier_round_goes_once_its_claim_meets_the_rule(tmp_path, twice):
    rnd = Round(tmp_path).setup()
    ready = dict(entry("widget/humming/interval"), unsigned_ok="2026-10-30")
    seed(rnd.store("data", "state.json"), [ready, entry("widget/humming/torque")])
    path = rnd.store("data", "state.json")
    st = json.loads(Path(path).read_text(encoding="utf-8"))
    day = cme.iso(cme.parse_date("2026-11-01"))
    for e in st["cards_waiting"]:
        if "unsigned_ok" in e:
            e["unsigned_ok"] = day
            if twice:
                e["twice"] = True
    Path(path).write_text(json.dumps(st), encoding="utf-8")
    written(rnd, "").save()
    if not twice:  # an older engine's word for it compared no forms
        assert released(rnd, "widget/humming/interval") == []
        return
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

    assert ready(bank_of(dose("corroborated"))) == []  # no two forms of it are kept
    st["figure_forms"] = agreed_by_two(dose())
    assert ready(bank_of(dose("checked"))) == ready(bank_of(dose("corroborated"))) == ["w/x/y"]
    for standing in ("contested", "withdrawn", "lapsed"):
        assert ready(bank_of(dose(standing))) == [], standing
    disputed = bank_of(dose("corroborated"))
    disputed["claims"][0]["dispute"] = {"who": "S0003"}
    assert ready(disputed) == [] and ready(edit()) == []
    assert ready(bank_of(claim("p1", "WID-01a", "checked"))) == []  # the bank does not hold it
    # another claim of the card is a dose of which no two forms agree
    other = claim("p1", "WID-01a", "corroborated", kind="dose", statement="Give 5 mg daily.")
    two = {"cards_waiting": [one(all=[ONE + "@WID-01a", "p1@WID-01a"])]}
    for known, want in (([], []), ([other], ["w/x/y"])):
        two["figure_forms"] = agreed_by_two(dose(), *known)
        assert ready(bank_of(dose(), other), two) == want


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
