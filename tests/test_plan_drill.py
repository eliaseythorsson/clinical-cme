"""The drill in a plan (issue #165: the branch no example round reached, written before
`briefed` was broken into named steps): an active drill goes on the case, or on the first
focused question when the round has no case, and only a drill that suits a focused question goes
there."""

import examples
from examples import cme

NAME = "mid_curriculum"
DAY = examples.today_of(NAME)
DRILL = {"code": "bias:anchoring", "description": "anchoring on the first finding", "rate": 0}


def plan(drills, **options):
    st = examples.load_ledger(NAME)
    st["drills"] = drills
    return cme.plan_round(st, examples.plan_options(**options), DAY)


def test_a_forced_drill_goes_on_the_case():
    p = plan([DRILL], force_drill=True)
    (case,) = [c for c in p["items"] if c["slot"] == "case"]
    assert case["drill"]["code"] == "bias:anchoring"
    assert case["drill"]["pattern"] == "anchoring on the first finding"
    assert case["drill"]["how"].startswith("Build the case")
    assert [c for c in p["items"] if c.get("drill")] == [case]


def test_without_a_case_the_drill_goes_on_the_first_focused_question():
    drill = dict(DRILL, code="bias:premature_closure", description=None)
    p = plan([drill], force_drill=True, no_case=True, focused=2)
    drilled = [c for c in p["items"] if c.get("drill")]
    assert drilled == [next(c for c in p["items"] if c["slot"] == "focused")]
    assert drilled[0]["drill"]["pattern"] == "bias:premature_closure"
    assert drilled[0]["drill"]["how"].startswith("Build this focused question")


def test_a_drill_left_to_its_rate_is_not_drawn_at_rate_zero_nor_when_expired_or_turned_off():
    assert not any(c.get("drill") for c in plan([DRILL])["items"])
    expired = dict(DRILL, until=cme.iso(DAY.replace(year=DAY.year - 1)))
    assert not any(c.get("drill") for c in plan([expired], force_drill=True)["items"])
    assert not any(c.get("drill") for c in plan([DRILL], force_drill=True, no_drill=True)["items"])


def test_a_drill_that_does_not_suit_a_focused_question_is_left_out_without_a_case():
    code = sorted(cme.FOCUSED_DRILLS_EXCLUDED)[0]
    p = plan([dict(DRILL, code=code)], force_drill=True, no_case=True, focused=2)
    assert not any(c.get("drill") for c in p["items"])
