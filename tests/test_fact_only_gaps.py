# SPDX-License-Identifier: MIT
"""A fact-only miss opens no gap (issue #228, behind config.spacing.fact_misses_to_cards).

With the switch on, a topic whose misses this round are all facts (knowledge: missing, numeric,
outdated), the main decision right or wrong, opens no gap: `save` drops the examiner's gap on it
with a warning, and its items' cards are released as gap cards, queued first (a wrong decision
also returns sooner, #196). A basis question, a confident error, a transfer gap and the
learner's own report keep their gaps; switch off, nothing changes."""

import copy

from examples import cme, load_ledger
from test_cards import C_CARDS, Q_CARDS, checked, kit_c, kit_q
from test_keys import GRADES, play
from test_work_folder import Round

DAY = cme.parse_date("2026-11-01")
TOPIC = "ENDO-05"
SWITCH = {"fact_misses_to_cards": True}


def fact_error(knowledge_type="numeric"):
    return {
        "element": "…",
        "category": "knowledge",
        "knowledge_type": knowledge_type,
        "severity": "important",
    }


def focused(mastery, *errors, **extra):
    return dict(
        {
            "type": "focused",
            "topic": TOPIC,
            "mastery": mastery,
            "confidence": "unsure",
            "aspect": "management",
            "coding": {"art": {"MGMT": 1}, "errors": list(errors)},
        },
        **extra,
    )


def ledger(on):
    st = load_ledger("mid_curriculum")
    st["gaps"] = [g for g in st["gaps"] if g.get("topic") != TOPIC]
    # every preset has the switch on: off is the learner's own setting
    st["config"].setdefault("spacing", {}).update(fact_misses_to_cards=bool(on))
    return st


def record(items, gaps, on=True, reflection=None):
    st = ledger(on)
    rnd = {"date": "2026-11-01", "items": items, "gaps": gaps}
    if reflection:
        rnd["reflection"] = reflection
    _, summary, warnings, _, _ = cme.apply_round(st, rnd, DAY)
    return [g for g in st["gaps"] if g.get("topic") == TOPIC], warnings, summary


GRADED = {"topic": TOPIC, "gap": "the dose", "source": "graded"}


def test_a_fact_only_miss_with_the_decision_right_opens_no_gap():
    for kind in ("missing", "numeric", "outdated"):
        gaps, warnings, summary = record([focused(3, fact_error(kind))], [GRADED])
        assert gaps == [] and summary[TOPIC]["fact_miss"] == "decision_right"
        assert [w for w in warnings if w.startswith(TOPIC + ": the misses are facts only")]
    # a gap written without a source is the examiner's too
    gaps, _, _ = record([focused(3, fact_error())], [dict(GRADED, source=None)])
    assert gaps == []


def test_switch_off_opens_the_gap_as_before():
    gaps, warnings, _ = record([focused(3, fact_error())], [GRADED], on=False)
    assert [g["gap"] for g in gaps] == ["the dose"]
    assert not [w for w in warnings if "facts only" in w]


def test_a_fact_miss_with_the_decision_wrong_opens_no_gap_either():
    gaps, warnings, summary = record([focused(2, fact_error())], [GRADED])
    assert gaps == [] and summary[TOPIC]["fact_miss"] == "decision_wrong"
    assert [w for w in warnings if w.startswith(TOPIC + ": the misses are facts only")]
    mcq = {"type": "mcq", "topic": TOPIC, "mastery": 1, "correct": False, "confidence": "unsure"}
    mcq["coding"] = {"errors": [fact_error("missing")]}
    gaps, _, summary = record([mcq], [GRADED])
    assert gaps == [] and summary[TOPIC]["fact_miss"] == "decision_wrong"


def test_a_confident_error_keeps_its_gap():
    gaps, warnings, summary = record([focused(2, fact_error(), confidence="sure")], [GRADED])
    assert [sorted(g["source"]) for g in gaps] == [["graded", "misconception"]]
    assert summary[TOPIC]["misconception"] is True
    assert not [w for w in warnings if "facts only" in w]


def test_a_reasoning_miss_or_a_mixed_one_keeps_its_gap():
    synthesis = dict(fact_error(), category="synthesis", knowledge_type=None)
    misapplied = fact_error("misapplied")
    for errors in ([synthesis], [misapplied], [fact_error(), synthesis]):
        gaps, _, _ = record([focused(3, *errors)], [GRADED])
        assert len(gaps) == 1


def test_a_basis_question_keeps_its_gap():
    gaps, _, _ = record([focused(3, fact_error(), basis=True)], [])
    assert len(gaps) == 1 and gaps[0]["source"] == ["graded"]  # rule 14's automatic gap


def test_a_transfer_gap_and_the_learner_s_own_report_are_kept():
    transfer = {"topic": TOPIC, "gap": "not carried across", "source": "transfer"}
    gaps, warnings, _ = record([focused(3, fact_error())], [GRADED, transfer])
    assert [(g["gap"], g["source"]) for g in gaps] == [("not carried across", ["transfer"])]
    assert [w for w in warnings if "facts only" in w]
    own = {"topic": TOPIC, "gap": "unsure of the dose", "source": "self"}
    gaps, _, _ = record([focused(3, fact_error())], [], reflection={"self_gaps": [own]})
    assert len(gaps) == 1 and gaps[0]["source"] == ["self"]


def test_an_open_gap_on_the_topic_stays_open():
    st = ledger(True)
    st["gaps"].append({"id": "G0900", "topic": TOPIC, "gap": "older", "source": ["graded"]})
    item = focused(3, fact_error(), retests="G0900")
    rnd = {"date": "2026-11-01", "items": [item], "gaps": [dict(GRADED, gap="older; the dose")]}
    cme.apply_round(st, rnd, DAY)
    assert [(g["id"], g["gap"]) for g in st["gaps"] if g.get("topic") == TOPIC] == [
        ("G0900", "older")
    ]


def test_carded_fact_topics():
    on = cme.spacing_policy({"config": {"spacing": SWITCH}})
    items = [
        focused(3, fact_error()),
        dict(focused(2, fact_error()), topic="CARD-01"),
        dict(focused(2, fact_error(), confidence="sure"), topic="PULM-01"),
        dict(focused(3, fact_error(), basis=True), topic="GI-01"),
        dict(focused(4), topic="RENAL-02"),
    ]
    assert cme.carded_fact_topics(items, on) == {TOPIC, "CARD-01"}
    assert cme.carded_fact_topics(items, cme.spacing_defaults()) == set()  # the base: off


# ---- the cards: released as gap cards, queued first


def numeric_q2():
    grades = copy.deepcopy(GRADES)
    q2 = grades["items"][1]
    q2["mastery"] = 3
    q2["coding"]["errors"] = [fact_error()]
    return grades


def released(tmp_path, on):
    rnd = Round(tmp_path).setup(config={"spacing": {"fact_misses_to_cards": on}})
    play(rnd, grades=numeric_q2())
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    checked(rnd).save()
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    return {c["item"]: c["from_gap"] for c in doc["cards"]}


def test_the_fact_only_item_s_cards_are_gap_cards(tmp_path_factory):
    assert released(tmp_path_factory.mktemp("off"), False)["Q2"] is False
    assert released(tmp_path_factory.mktemp("on"), True) == {"Q1": True, "case": True, "Q2": True}
