# SPDX-License-Identifier: MIT
"""A round prepared before one fact, one blank (ADR 0039) and played after it keeps its cards:
its kits passed the lint of the engine that prepared them, in #201's statement form, so `save`
releases a statement as a statement (several blanks under one key) instead of leaving it out as
malformed. A round prepared since carries the engine's version and is held to the new form, and
so is a round written at the session. Made-up text only."""

import pytest

from examples import cme
from test_cards import card, checked, kit_q, with_cards
from test_finish_prepare import Next
from test_keys import Q_KEYS
from test_work_folder import rnd  # noqa: F401  (the fixture)

STATEMENT_KEY = "examplomycin/secretitis"
STATEMENT = (
    "In secretitis, examplomycin is given at {{c1::OLD-DOSE}} {{c2::OLD-INTERVAL}}, "
    "for {{c3::OLD-DAYS}}."
)
SINGLE = "lumbar-puncture/thunderclap-headache/timing"


def old_kit(rnd, prepared):
    """A round played to `save` whose question kit holds a statement (Q1) and a single card (Q2),
    with the plan's `prepared` as `start` leaves it (None: a round written at the session)."""
    with_cards(rnd)
    rnd.write(
        "kit_questions.md",
        kit_q(
            card("Q1", STATEMENT_KEY, cloze=STATEMENT),
            card("Q2", SINGLE, topic="NEURO-04"),
        ),
    )
    checked(rnd, STATEMENT_KEY, SINGLE, "secretitis/excision/margin")
    plan = rnd.read_json(cme.PLAN_FILE)
    plan.pop("prepared", None)
    if prepared is not None:
        plan["prepared"] = prepared
    rnd.write(cme.PLAN_FILE, cme.json.dumps(plan))
    return rnd


@pytest.mark.parametrize(
    "prepared",
    [
        {"used": True, "made": "2026-11-27"},  # linted before the version was recorded
        {"used": True, "made": "2026-11-27", "engine": "8.15.3"},
    ],
)
def test_a_statement_of_a_round_prepared_before_one_blank_is_released_as_one(rnd, prepared):
    out = old_kit(rnd, prepared).save()
    assert out["cards"]["released"] == 3 and out["cards"]["unchecked"] == 0
    assert not any("were left out" in w for w in out["warnings"])
    assert any("1 card(s) released as statements" in w for w in out["warnings"])
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    statement = next(c for c in doc["cards"] if c["fact"] == STATEMENT_KEY)
    assert statement["cloze"] == STATEMENT and tuple(statement) == cme.CARD_SHAPE
    # the key goes into card_facts as any card's, so a later round sees it as known
    assert STATEMENT_KEY in rnd.read_json("publish", "data", "state.json")["card_facts"]
    assert "OLD-DOSE" not in " ".join(out["warnings"])


@pytest.mark.parametrize(
    "prepared",
    [None, {"used": True, "made": "2026-12-17", "engine": cme.ONE_BLANK_SINCE}],
)
def test_a_round_written_or_prepared_since_is_held_to_one_blank(rnd, prepared):
    out = old_kit(rnd, prepared).save()
    assert out["cards"]["released"] == 2
    assert any("1 card(s) of the items graded were left out" in w for w in out["warnings"])
    assert not any("released as statements" in w for w in out["warnings"])


def test_the_statement_form_is_checked_as_it_was():
    flaws = lambda key, cloze: cme.card_flaws(  # noqa: E731  (a table of cases)
        {
            "fact": key,
            "cloze": cloze,
            "context": "C.",
            "tags": ["T"],
            "source": "S",
            "date": "2024",
        },
        statements=True,
    )
    assert flaws(STATEMENT_KEY, STATEMENT) == []
    assert flaws("a/b/c", "One {{c1::x}}.") == []
    assert flaws("a/b/c", "Two {{c1::x}} {{c2::y}}.")  # several blanks only under a statement key
    assert flaws(STATEMENT_KEY, "Gap {{c1::x}} {{c3::y}}.")  # numbered from 1, each once
    assert flaws(STATEMENT_KEY, " ".join("{{c%d::x}}" % n for n in range(1, 8)))  # at most six
    assert flaws(STATEMENT_KEY, "A {{c1::x}}. B. C. D.")  # at most three sentences
    assert flaws("Not A Key", "One {{c1::x}}.")
    # without it, the new form
    assert cme.card_flaws({"fact": STATEMENT_KEY, "cloze": STATEMENT})


def test_kits_in_statement_form_go_by_the_engine_that_prepared_them():
    assert cme.kits_in_statement_form(None) is False
    assert cme.kits_in_statement_form({}) is False
    assert cme.kits_in_statement_form({"prepared": {"made": "2026-12-01"}}) is False  # not taken
    assert cme.kits_in_statement_form({"prepared": {"used": True}}) is True
    assert cme.kits_in_statement_form({"prepared": {"used": True, "engine": "8.9.0"}}) is True
    assert cme.kits_in_statement_form({"prepared": {"used": True, "engine": "8.16.0"}}) is False
    assert cme.kits_in_statement_form({"prepared": {"used": True, "engine": "9.0.0"}}) is False


def test_finish_prepare_records_the_engine_that_linted_the_kits(tmp_path):
    nxt = Next(tmp_path).setup()
    _, out = nxt.check().finish()
    assert out["stashed"] is True
    assert nxt.payload()["plan"]["prepared"]["engine"] == cme.SKILL_VERSION
    nxt.publish()
    nxt.start("2026-11-03")
    plan = nxt.read_json(cme.PLAN_FILE)
    assert plan["prepared"]["used"] is True
    assert cme.kits_in_statement_form(plan) is False


def test_the_request_file_is_never_read_in_the_statement_form():
    # cards the learner asks for are written at the session, in the new form, whatever the kits
    files = {
        "sealed_questions.md": Q_KEYS,
        cme.REQUEST_FILE: card("round", STATEMENT_KEY, cloze=STATEMENT, tags="HEME-01"),
    }
    cards, found = cme.round_cards(files, graded={"Q1"}, statements=True)
    asked = [c for c in cards if c.get("requested")]
    assert asked and asked[0]["_flaws"] and found
