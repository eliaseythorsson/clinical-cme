# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Issue #941 (spec #936, ADR 0053): a card or a prepared sentence that tells the learner to do something gets the
same look as an action of a rubric. In S0057 the advice to repeat a test before discharge stood in the teaching of
another element than the one marked down, on a claim that only lists the test. The round's one checker is given each
such sentence and card, with what the bank holds against it, and the engine carries out what he rules: a sentence
that does not stand is narrowed, taken out or left to the examiner, and never sends the round back; a card is held.

The case is the made-up twin of S0057 (tests/twin.py), its test optional. Each test plays the helpers by writing
their files, runs the steps, and reads what is printed, written and published. Nothing in it exists."""

import json
import os
import re
import shutil

import pytest

from conftest import SKILL
from examples import cme
from test_cards import card
from test_claims_checks import claim, mended, read, write
from test_claims_plan import bank_file
from test_limits_while_grading import (
    PLAYED,
    PROMPT,
    above,
    another,
    grade,
    play_with_turn,
    run,
    text,
    to_send,
)
from test_mend_only_faulty import to_check
from test_narrowed_sentence import finding, put
from test_round_cost import unpacked
from test_rulings import (
    a_best_answer,
    asked,
    begin,
    blocks,
    checked_again,
    cost,
    fates,
    judged,
    put_case,
    stashed,
    went_back,
)
from test_supported_demands import (  # noqa: F401  (the fixture)
    NOT_DONE,
    a_round,
    case_rubric,
    drafted,
    with_question,
    with_rubric,
)
from test_turn_prepare import turn
from twin import (
    AS_DEMAND,
    LISTED,
    MEASURED,
    NOT_NEEDED,
    REPEATED,
    checked,
    twin_claims,
)

NAMES = cme.demand_names()
TEACH = (
    "case.4 teach"  # of the week's rest: in S0057 too the advice stood in another element's block
)
REST = "He rests for a week [cc2]."
AGAIN = "A TORVIN level before discharge shows that it falls [%s]." % LISTED


def teaches(w, *sentences, block=TEACH):
    put_case(w, block, " ".join(sentences))


def advice(w, part="case"):
    """{its id: the line of the checker's list} of what the part's kit advises."""
    return {k: x for k, x in asked(w, part).items() if "says" in x}


def body(w, block=TEACH):
    return blocks(w)[block]


def flags(w, block=TEACH):
    """What the examiner is told above a block of the published round."""
    return cme.checks_flags(unpacked(w)["files"]["evidence_case.md"]).get(block, [])


# ---------------------------------------------------------------- what is listed: a rule on words

ADVISES = (
    "Repeat torvin before discharge.",
    "Then repeat torvin.",
    "He rests for a week, and torvin is repeated at follow-up.",
    "A torvin level before discharge shows that it falls.",
    "On discharge, a torvin level.",
    "Torvin should be measured in every patient.",
    "He must have a torvin level.",
    "Torvin is indicated in such a patient.",
    "Torvin is the first test.",
    "Torvin is part of the work-up.",
    "Confirm it with torvin.",
    "If it fails, give marzin.",
    "The fever lasts for weeks, so start dranol.",
    "Dranol is given twice a day.",
    "Ask about a tick bite.",
    "Rest him for a week.",
    "Stop dranol after a week.",
    "Dranol is stopped after the fever.",
    "Torvin is used to follow it.",
    "He is referred to a surgeon.",
    "Guidelines recommend torvin.",
    "The guideline suggests torvin first.",
    "He needs a torvin level.",
    "Such a patient requires torvin.",
    "First-line treatment is dranol.",
    "Dranol is first-line.",
    "The standard therapy is dranol.",
    "Torvin is the investigation of choice.",
    "Dranol is the drug of choice.",
    "Get a torvin level.",
    "Ensure that he rests.",
    "Do not forget to repeat torvin.",
    "Never let him go home without a new torvin.",
    "In velkaritis look for a tick bite.",
    "Dranol is the cornerstone.",
    "Dranol is still recommended.",
    "The work-up of velkaritis includes torvin.",
    "Dranol can be added at night.",
    "Torvin should be given only to those with a rash.",  # a limit, and advice all the same
    "Dranol is started if there is no rash.",  # the no is the condition's
)
STATES = (
    "Torvin above 5 means velkaritis.",  # a threshold
    "Torvin swells the ring, and a late one reads low.",  # a mechanism
    "Dranol 5 mg twice a day ends the fever.",  # a dose
    "The dose of dranol is 5 mg twice a day.",
    "Torvin has a sensitivity of 90%.",
    "Torvin peaks on day 3.",
    "Torvin is raised in velkaritis.",
    "Mortality is reduced by dranol.",
    "Test results come late.",
    "Rest comes first.",
    "Lower doses work as well.",
    "Use of dranol shortens the fever.",
    "Relapse within three months is rare.",
    "The rash and the wrists part it from other rashes.",
    "Torvin is not needed when it is evident.",  # it limits
    "Torvin should not be repeated.",
    "Torvin is not recommended, and never repeated.",
    "He has no need of torvin.",
    "There is no need for torvin.",
    "The need for dranol falls with age.",
    "The need falls with age.",
    "Torvin is rarely needed.",
    "Torvin is optional.",
    "Torvin is not needed before discharge.",
    "Torvin peaks on day three.",
)


@pytest.mark.parametrize("said", ADVISES + STATES)
def test_what_tells_to_do_something_is_told_from_what_states_a_fact(said):
    assert cme.text_advises(said, NAMES) is (said in ADVISES)


def test_in_a_model_answer_or_under_a_plan_it_is_enough_that_a_test_or_a_drug_is_named():
    said = "Ferritin and a chest X-ray."
    assert not cme.text_advises(said, NAMES) and cme.text_advises(said, NAMES, plan=True)
    assert not cme.text_advises("The rash makes it.", NAMES, plan=True)
    # what it states of a test that it names is no advice, and what it names it for is
    for said in (
        "Ferritin peaks on day three.",
        "Ferritin is raised.",
        "A ferritin of 9 means rust.",
    ):
        assert not cme.text_advises(said, NAMES, plan=True), said
    assert cme.text_advises("Ferritin confirms it.", NAMES, plan=True)
    plans = ("**Plan:**", "## Treatment", "The work-up:", "What to do", "At discharge:")
    assert all(map(cme.announces_plan, plans))
    assert not any(
        map(cme.announces_plan, (None, "Signs of rust:", "What decides it", "Mechanism"))
    )


MORE = (
    ("repeat torvin before discharge", ["measure torvin"]),
    ("torvin is measured again", ["measure torvin"]),
    ("stop dranol after a week", ["start dranol 5 mg twice a day"]),
    ("raise dranol after a day", ["start dranol"]),
    ("give marzin with dranol", ["start dranol"]),
    ("aspirin is given with a statin", ["start aspirin"]),
    ("measure torvin", []),
    ("repeat torvin", ["repeat dranol", "measure torvin"]),
)
SAME = (
    ("dranol is given twice a day", ["start dranol"]),
    ("start dranol early, since the fever lasts for weeks", ["the decision: start dranol 5 mg"]),
    ("torvin confirms it, and dranol is given", ["measure torvin", "start dranol"]),
    ("torvin is repeated before discharge", ["repeat torvin before discharge"]),
    ("treat early", ["start dranol"]),  # names nothing to do
    ("torvin should be measured in such a patient", ["order torvin"]),
    ("a level of torvin is taken", ["measure torvin"]),
)


@pytest.mark.parametrize("said, demands", MORE + SAME)
def test_only_what_the_item_does_not_ask_for_is_listed(said, demands):
    """The rest stands or falls with the ruling on the item's own action, and would be listed twice."""
    finder = cme.DemandNames(cme.SubjectIndex(cme.subject_list()))
    assert cme.asks_for_more(said, demands, finder, None) is ((said, demands) in MORE)


# ---------------------------------------------------------------- the list


def test_he_is_given_each_sentence_and_card_that_advises_more_than_its_item_asks_for(
    tmp_path, drafted
):
    w = a_round(tmp_path, drafted)
    teaches(
        w, REST, AGAIN, "Torvin above the limit means velkaritis [cc1].", "Give him marzin [cc1]."
    )
    teaches(w, "Dranol is given twice a day [cc1].", block="case.3 teach")
    begin(w)
    got = advice(w)
    assert set(got) == {"case model 1", TEACH + " 2", TEACH + " 4"}
    one = got[TEACH + " 2"]
    # its words, and those of the claim beside them: that it only lists the test is to be seen
    assert one["says"] == "A TORVIN level before discharge shows that it falls."
    assert one["support"] == [{"id": LISTED, "says": twin_claims()[0]["statement"]}]
    assert [c["id"] for c in got["case model 1"]["limits"]][0] == NOT_NEEDED
    assert "main" not in one and "without" not in one
    # the actions of the rubric come first, and are as they were (#940)
    assert list(asked(w))[:2] == ["case.3", "case.4"]
    assert advice(w, "questions") == {}


def test_a_sentence_that_makes_of_one_among_several_the_one_to_use_is_found(tmp_path, drafted):
    """Accurate, and cited: the item check has nothing to say of it, and the claim beside it shows what it holds."""
    w = a_round(tmp_path, drafted)
    teaches(w, REST, "Confirm it with torvin [%s]." % LISTED)
    begin(w)
    one = advice(w)[TEACH + " 2"]
    assert one["says"] == "Confirm it with torvin." and "an ECG, a urine test and torvin" in str(
        one
    )
    with open(os.path.join(SKILL, "references", "item_check.md"), encoding="utf-8") as fh:
        brief = " ".join(fh.read().split())
    assert "One that makes of one among several the one to use does not stand." in brief


@pytest.mark.parametrize(
    "block, said",
    [
        ("case model", "Dranol ends the fever. Repeat torvin [cc1]."),
        ("case distractors", "B: it is a scald. Repeat torvin to tell them apart [cc1]."),
        ("case differential", "The rash makes it. Repeat torvin if in doubt [cc1]."),
        (TEACH, "He rests. Repeat torvin before he goes [cc1]."),
    ],
)
def test_the_model_answer_the_other_options_and_the_discharge_plan_are_covered(
    tmp_path, drafted, block, said
):
    w = a_round(tmp_path, drafted)
    if block == "case distractors":
        kit = read(w.p("next"), "kit_case.md")
        new = "## Blocks\n<!-- block: case distractors -->\n.\n<!-- /block -->\n"
        write(w.p("next"), "kit_case.md", kit.replace("## Blocks\n", new))
    teaches(w, said, block=block)
    begin(w)
    (number,) = [k for k, x in advice(w).items() if "epeat torvin" in x["says"]]
    assert number == block + " 2"


def test_a_plan_written_as_a_list_is_covered(tmp_path, drafted):
    """Its lines have no verb. Known names here: a made-up one in a list is told from a sign by nothing."""
    w = a_round(tmp_path, drafted)
    teaches(
        w,
        "He rests [cc2].\n\nPlan:\n- ferritin [cc1]\n- an ECG [cc1]\n\nSigns:\n- ferritin is low [cc1]",
    )
    begin(w)
    assert [x["says"] for k, x in advice(w).items() if k.startswith(TEACH)] == [
        "ferritin",
        "an ECG",
    ]


def test_the_list_is_short_and_says_a_claim_once(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    teaches(w, *["Repeat torvin on day %d [cc2]." % n for n in range(1, 9)])
    begin(w)
    (first, *rest) = [x for k, x in advice(w).items() if k.startswith(TEACH)]
    assert len(rest) == 7
    assert all(x["support"][0]["says"].startswith("the one beside ") for x in rest)
    limits = [x.get("limits", []) for x in asked(w).values() if "says" in x]
    assert len(json.dumps(limits)) < cme.ADVICE_ROOM == 3000


def test_without_a_bank_it_is_listed_all_the_same(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    teaches(w, REST, AGAIN)
    shutil.rmtree(w.store("data", "bank"))
    begin(w)
    assert TEACH + " 2" in advice(w) and "limits" not in advice(w)[TEACH + " 2"]


def test_the_explanation_is_no_advice_to_this_learner(tmp_path, drafted):
    """It is on no patient; what it says to do is no demand of the round (#930)."""
    w = a_round(tmp_path, drafted)
    path = w.p("next", "sealed_concept.md")
    concept = "<!-- block: case concept -->\n**How torvin is measured**\n\nRepeat torvin [cc1].\n<!-- /block -->\n"
    w.write("next/sealed_concept.md", concept)
    assert cme.demands_to_check(w.p("next"), "sealed_concept.md") == 0 and os.path.isfile(path)
    assert not os.path.exists(w.p("next", "demands_to_check_concept.jsonl"))


# ---------------------------------------------------------------- a sentence that does not stand

NOT_STANDING = {
    "optional": ("optional", "made up: why it is so"),
    "wrong": ("wrong", "made up: why it is so"),
    "no line": (None, "the checker does not say that it stands"),
    "no reason": ({"ruling": "wrong", "item": TEACH + " 2"}, "wrong for this patient"),
}


def ruled_out(w, ruling="optional", *more, **verdicts):
    """The round with the sentence on the repeated test ruled out; `more`: other lines of advice as well."""
    some = {TEACH + " 2": ruling, **dict.fromkeys(more, ruling)}
    return judged(w, some, **verdicts)


@pytest.mark.parametrize("how", NOT_STANDING)
def test_advice_that_does_not_stand_is_taken_out_and_sends_nobody_back(tmp_path, drafted, how):
    w = a_round(tmp_path, drafted)
    teaches(w, REST, AGAIN)
    ruling, why = NOT_STANDING[how]
    result = stashed(ruled_out(w, ruling, "case model 1"))
    assert body(w) == REST and result["revise"] is False and result["checks"]["cut"] == 1
    (line,) = flags(w)
    assert line.startswith("<!-- check: taken out: advice that does not stand for this patient: ")
    assert AGAIN[:-1] in line and why in line and "do not advise it, here or anywhere" in line
    assert twin_claims()[0]["statement"][:-1] in line  # what the claim does say
    # counted with what is settled without the author; what the round asks for is counted apart (#940)
    assert cost(w)["settled"] == 1 and cost(w)["sent_back"] == {}
    assert fates(w) == {"demands": 3, "actions": 1, "optional": 0, "wrong": 0, "sent_back": 0}


def test_advice_that_stands_is_taught(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    teaches(w, REST, AGAIN)
    before = read(w.p("next"), "kit_case.md")
    result = stashed(judged(w))
    assert read(w.p("next"), "kit_case.md") == before and flags(w) == []
    assert "advice" not in result["checks"]["findings"]


@pytest.mark.parametrize(
    "said, why",
    [
        # a limit, or a dose, that would go with it
        (
            "Repeat torvin before discharge, but never with oil [%s]." % LISTED,
            "more than that advice",
        ),
        ("Repeat torvin 5 mg before discharge [%s]." % LISTED, "more than that advice"),
        # something to stop or to change may be what keeps him safe
        ("Stop marzin before he goes home [%s]." % LISTED, "more than that advice"),
        # it names what is given: it may be what makes that safe
        ("Repeat torvin before he takes dranol at home [%s]." % LISTED, "more than that advice"),
    ],
)
def test_what_says_more_than_the_advice_stays_and_the_examiner_is_told(
    tmp_path, drafted, said, why
):
    w = a_round(tmp_path, drafted)
    teaches(w, REST, said)
    result = stashed(ruled_out(w, "optional", "case model 1"))
    assert body(w) == "%s %s" % (REST, said) and result["checks"]["cut"] == 0
    (line,) = flags(w)
    assert "advice that does not stand for this patient" in line and why in line
    assert "do not advise it, and say here only what stands for this patient" in line


def test_it_stays_where_something_leans_on_it_or_brings_it_in_or_it_is_all_there_is(
    tmp_path, drafted
):
    for n, (text_, why) in enumerate(
        (
            (AGAIN, "it is all the block says"),
            ("Two things come next:\n- repeat torvin [cc1]\n- rest [cc2]", "brings it in"),
            ("Repeat torvin before discharge [cc1]. It tells who is well [cc2].", "may lean on it"),
        )
    ):
        w = a_round(tmp_path / str(n), drafted)
        teaches(w, text_)
        begin(w)
        mine = [k for k in advice(w) if k.startswith(TEACH)]
        checked(w, dict.fromkeys(mine + ["case model 1"], "optional"))
        stashed(turn(w))
        assert body(w) == text_ and any(why in x for x in flags(w)), why


def test_it_goes_though_another_sentence_on_the_same_thing_was_ruled_out_too(tmp_path, drafted):
    """In the model answer the test is named with the drug, so that sentence stays; but it stands for nothing."""
    for n, other in enumerate(("optional", "stands")):
        w = a_round(tmp_path / str(n), drafted)
        teaches(w, REST, AGAIN)
        stashed(judged(w, {TEACH + " 2": "optional", "case model 1": other}))
        assert (body(w) == REST) is (other == "optional")
        told = [x for x in flags(w, "case model") if "advice that does not stand" in x]
        assert len(told) == (1 if other == "optional" else 0)


def test_it_is_narrowed_where_saying_less_saves_it(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    always = "Torvin is always repeated before discharge [%s]." % LISTED
    teaches(w, REST, always)
    less = always.replace("always ", "")
    line = {"ruling": "optional", "item": TEACH + " 2", "narrowed": less, "note": "made up"}
    result = stashed(ruled_out(w, line, "case model 1"))
    assert body(w) == "%s %s" % (REST, less) and result["checks"]["narrowed"] == 1
    # his own words are not put to him again, nor do they fall for want of a ruling
    names = ("kit_case.md", "demands_to_check_case.jsonl", "item_check_case.jsonl")
    once = [read(w.p("next"), n) for n in names]
    turn(w)
    w.finish()
    assert [read(w.p("next"), n) for n in names] == once


def test_a_sentence_that_says_too_much_and_advises_what_does_not_stand_is_not_only_narrowed(
    tmp_path, drafted
):
    w = a_round(tmp_path, drafted)
    always = "Torvin is always repeated before discharge [%s]." % LISTED
    teaches(w, REST, always)
    begin(w)
    checked(w, {TEACH + " 2": "optional", "case model 1": "optional"})
    less = always.replace("always ", "")
    one = finding("overstated", TEACH, always, less, item="case")
    path = w.p("next", "item_check_case.jsonl")
    write(w.p("next"), "item_check_case.jsonl", json.dumps(one) + "\n" + cme.read_text(path))
    stashed(turn(w))
    assert body(w) == REST


def test_it_sends_nothing_back_wherever_it_stands_and_whatever_it_rests_on(tmp_path, drafted):
    """In the model answer a sentence beyond its claims is the author's; advice there is not."""
    for n, block in enumerate(("case model", "case reveal", TEACH)):
        w = a_round(tmp_path / str(n), drafted)
        teaches(w, "It is a velkaritis [cc1].", AGAIN, block=block)
        begin(w)
        checked(w, {k: "wrong" for k in advice(w)})
        assert block + " 2" in advice(w)
        result = stashed(turn(w))
        # taken out of it, or in the reveal, which is no teaching block, shown to the examiner
        assert AGAIN not in body(w, block) or result["checks"]["findings"]["advice"] >= 1
        assert result["revise"] is False and cost(w)["sent_back"] == {}


def test_what_rests_on_a_claim_that_goes_back_is_sent_back_for_that_alone(tmp_path, drafted):
    """The dose of the main decision is another on its page. That the advice fell too is no fault of its own."""
    w = a_round(tmp_path, drafted)
    teaches(w, REST, "Repeat torvin before discharge [cc1].")
    went_back(w, ruled_out(w, "optional", "case model 1", cc1="changed"), "case")
    assert cost(w)["sent_back"] == {"claim_changed": 1}


def test_the_teaching_of_an_action_made_optional_goes_with_it_and_nothing_is_said_twice(
    tmp_path, drafted
):
    w = a_round(tmp_path, drafted)
    teaches(w, REST, AGAIN)
    stashed(judged(w, {"case.4": "optional", TEACH + " 2": "optional"}))
    assert TEACH not in blocks(w) and flags(w) == []


def test_the_packing_repeated_takes_nothing_more(tmp_path, drafted):
    """The sentences after one that went keep their rulings: each is known by its words."""
    w = a_round(tmp_path, drafted)
    more = "Dranol is repeated after a week [cc1]. Dranol is stopped after the fever [cc1]."
    teaches(w, REST, AGAIN, more)
    begin(w)
    assert {TEACH + " 3", TEACH + " 4"} <= set(advice(w))
    checked(w, {TEACH + " 2": "optional", "case model 1": "optional"})
    w.finish()
    once = [read(w.p("next"), n) for n in ("kit_case.md", "evidence_case.md")]
    assert body(w) == "%s %s" % (REST, more)
    turn(w)
    w.finish()
    assert [read(w.p("next"), n) for n in ("kit_case.md", "evidence_case.md")] == once


def test_one_written_anew_since_has_no_ruling_and_falls(tmp_path, drafted):
    """Its author mended what the packing stopped on. Nobody is started for it."""
    w = a_round(tmp_path, drafted)
    teaches(w, REST, AGAIN)
    begin(w)
    checked(w)
    teaches(w, REST, "Repeat torvin twice before discharge [%s]." % LISTED)
    o = turn(w)
    stashed(o)
    assert body(w) in (REST, "%s Repeat torvin twice before discharge [%s]." % (REST, LISTED))
    assert any("the checker does not say that it stands" in x for x in flags(w))


def test_after_a_revision_only_what_changed_is_put_to_him_again(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    a_best_answer(w)
    teaches(w, REST, AGAIN)
    some = {TEACH + " 2": "optional", "case model 1": "optional", "Q1.1": "wrong"}
    went_back(w, judged(w, some), "Q1")
    assert body(w) == REST
    mended(w.p("next"), "Q1")
    turn(w)
    assert to_check(w, "case") == [] and advice(w) == {}
    checked_again(w)
    stashed(turn(w))
    assert body(w) == REST and len(flags(w)) == 1


# ---------------------------------------------------------------- cards

REPEAT = dict(
    fact="velkaritis/torvin/repeat",
    topic="CARD-01",
    cloze="In velkaritis, {{c1::torvin}} is measured before he goes home.",
    context="Rest comes first.",
    claims="cc2",
)
READS = dict(
    fact="velkaritis/torvin/threshold",
    topic="CARD-01",
    cloze="A torvin above {{c1::the upper limit}} points to velkaritis.",
    context="It is read with the rash.",
    claims="cc2",
)


def with_cards(w, *some, kit="kit_case.md"):
    had = read(w.p("next"), kit)
    write(w.p("next"), kit, had.rstrip() + "\n\n## Cards\n\n" + "\n".join(some))


def card_lines(w, part="case"):
    """{fact key: its verdict} by the published round's evidence file."""
    said = unpacked(w)["files"]["evidence_%s.md" % part]
    return {
        f: cme.card_verdict(said, f) for f in re.findall(r"^- ([\w-]+(?:/[\w-]+)+) \|", said, re.M)
    }


@pytest.mark.parametrize("ruling", ["optional", "wrong", None])
def test_a_card_that_tells_to_repeat_the_test_is_held_and_one_on_reading_it_is_not(
    tmp_path, drafted, ruling
):
    w = a_round(tmp_path, drafted)
    with_cards(w, card("case", **REPEAT), card("case", **READS))
    begin(w)
    (name,) = [k for k in advice(w) if " card " in k]
    assert name == "case card velkaritis/torvin/repeat"
    one = advice(w)[name]
    assert one["says"] == "In velkaritis, torvin is measured before he goes home."
    assert one["support"][0]["id"] == "cc2"
    checked(w, {name: ruling, "case model 1": "optional", TEACH + " 2": "optional"})
    result = stashed(turn(w))
    got = card_lines(w)
    assert got["velkaritis/torvin/repeat"]["verdict"] == "dropped"
    assert "not shown to be needed" in got["velkaritis/torvin/repeat"]["reason"]
    assert got["velkaritis/torvin/threshold"]["verdict"] == "verified"
    # held with the others: counted as they are, and what the checker wrote of it is in no list
    assert result["evidence"]["evidence_case.md"] == 0 and result["revise"] is False


def test_a_card_that_stands_goes_out(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    with_cards(w, card("case", **REPEAT))
    stashed(judged(w))
    assert card_lines(w)["velkaritis/torvin/repeat"]["verdict"] == "verified"


def test_what_a_card_says_in_its_context_or_by_its_fact_key_is_advice_too(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    context = dict(READS, fact="velkaritis/torvin/reading", context="Repeat torvin before he goes.")
    key = dict(
        READS,
        fact="velkaritis/torvin/first-line",
        cloze="In velkaritis, {{c1::torvin}} comes first.",
    )
    with_cards(w, card("case", **context), card("case", **key), card("case", **READS))
    begin(w)
    got = {k.split(" card ")[1]: x["says"] for k, x in advice(w).items() if " card " in k}
    assert set(got) == {"velkaritis/torvin/reading", "velkaritis/torvin/first-line"}
    assert got["velkaritis/torvin/reading"].endswith("(Repeat torvin before he goes.)")


def test_a_card_that_says_what_its_item_asks_for_is_not_listed_twice(tmp_path, drafted):
    """It stands or falls with the action: once that is optional, `save` holds the card back (#938)."""
    w = a_round(tmp_path, drafted)
    same = dict(
        READS, fact="velkaritis/dranol/choice", cloze="Velkaritis is treated: start {{c1::dranol}}."
    )
    with_cards(w, card("case", **same))
    begin(w)
    assert not any(" card " in k for k in advice(w))


def test_a_card_rewritten_later_gets_the_same_look(tmp_path, drafted):
    """`<!-- card: rewrite -->`: of no item of the round, so nothing that the round asks for covers it."""
    w = a_round(tmp_path, drafted)
    again = card("rewrite", update="yes", **REPEAT)
    with_cards(w, again)
    begin(w)
    (name,) = [k for k in advice(w) if " card " in k]
    assert name == "REWRITE card velkaritis/torvin/repeat"
    checked(w, {name: "optional"})
    turn(w)
    evidence = read(w.p("next"), "evidence_case.md")
    assert cme.card_verdict(evidence, "velkaritis/torvin/repeat")["verdict"] == "dropped"


def test_a_ruling_on_a_rewritten_card_outlives_the_revision_of_an_item(tmp_path, drafted):
    """It is of no item that could come back, so nobody is asked about it again."""
    for n, (ruling, verdict) in enumerate((("stands", "verified"), ("optional", "dropped"))):
        w = a_round(tmp_path / str(n), drafted)
        a_best_answer(w)
        plan = w.read_json("next", "plan.json")
        w.write("next/plan.json", dict(plan, cards_rewrite=[{"fact": REPEAT["fact"]}]))
        with_cards(w, card("rewrite", update="yes", **REPEAT))
        name = "REWRITE card velkaritis/torvin/repeat"
        line = {"ruling": ruling, "item": name, "note": "made up: his reason"}
        went_back(w, judged(w, {name: line, "Q1.1": "wrong"}), "Q1")
        mended(w.p("next"), "Q1")
        turn(w)
        assert to_check(w, "case") == []
        checked_again(w)
        stashed(turn(w))
        got = card_lines(w)["velkaritis/torvin/repeat"]
        assert got["verdict"] == verdict


# ---------------------------------------------------------------- what says no more than an action that fell

SAME_THING = "Torvin should be measured in such a patient [%s]." % LISTED


@pytest.mark.parametrize("ruling", ["stands", "optional", "wrong", None])
def test_what_says_no_more_than_an_action_falls_with_it(tmp_path, drafted, ruling):
    """In another element's teaching, in the model answer and on a card: not listed twice, and never left as it was."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    teaches(w, REST, SAME_THING)
    same = dict(READS, fact="velkaritis/torvin/choice", cloze="Velkaritis: measure {{c1::torvin}}.")
    with_cards(w, card("case", **same), card("case", **READS))
    begin(w)
    assert advice(w) == {}
    checked(w, {"case.2": ruling})
    stashed(turn(w))
    got = {f: x["verdict"] for f, x in card_lines(w).items()}

    def told(block):
        return [x for x in flags(w, block) if "advice that does not stand" in x]

    assert got["velkaritis/torvin/threshold"] == "verified"
    if ruling == "stands":
        assert body(w) == "%s %s" % (REST, SAME_THING) and flags(w) == []
        assert got["velkaritis/torvin/choice"] == "verified" and told("case model") == []
        return
    assert body(w) == REST and got["velkaritis/torvin/choice"] == "dropped"
    (line,) = flags(w)
    assert "as case.2, which it advises, does not stand" in line
    # the answer names it with the drug: that sentence stays, and the examiner is told
    (line,) = told("case model")
    assert "torvin confirms it" in blocks(w)["case model"] and "do not advise it" in line

    def packed():  # the day of the packing aside
        some = (read(w.p("next"), n) for n in ("kit_case.md", "evidence_case.md"))
        return [re.sub(r"(?m)^Checked: [\d-]+", "", x) for x in some]

    once, counts = packed(), w.finish()[1]["checks"]["findings"]
    assert counts["advice"] == 2  # (the third was taken out)
    turn(w)
    assert w.finish()[1]["checks"]["findings"] == counts and packed() == once


def test_what_rests_on_another_action_too_stays(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    said = "He should rest for a week [cc2]."
    teaches(w, said)
    stashed(judged(w, {"case.2": "optional"}))
    assert body(w) == said and flags(w) == []


# ---------------------------------------------------------------- a claim that gives the advice itself

MARZIN = "Marzin should be given in velkaritis."


def holds(w, said, cid="cc4"):
    path = w.p("next", "claims_case.jsonl")
    row = claim(cid, statement=said, kind="recommendation")
    w.write("next/claims_case.jsonl", cme.read_text(path) + json.dumps(row) + "\n")


def against(w, *names, n=1, more=""):
    said = "When velkaritis is evident, %s is not needed on day %d of it%s."
    some = [
        dict(
            twin_claims()[1],
            id="lib-1-%016x" % (64 + 9 * i + k),
            statement=said % (name, k, more),
        )
        for i, name in enumerate(names)
        for k in range(n)
    ]
    bank_file(w, some[0]["point"], some)


@pytest.mark.parametrize(
    "says, limited, listed",
    [
        (MARZIN, False, False),  # its claim says just that, and nothing speaks against it
        (MARZIN, True, True),  # something does
        ("In velkaritis an ECG, a scan and marzin should be given.", False, True),  # one of several
        ("Marzin and dranol should be given in velkaritis.", False, True),
        ("Marzin ends the fever of velkaritis.", False, True),  # a fact, made into an instruction
        ("Dranol should be given in velkaritis.", False, True),
    ],
)
def test_a_sentence_whose_claim_gives_just_that_advice_is_listed_only_with_what_limits_it(
    tmp_path, drafted, says, limited, listed
):
    w = a_round(tmp_path, drafted)
    holds(w, says)
    if limited:
        against(w, "marzin")
    teaches(w, REST, "Give him marzin [cc4].")
    begin(w)
    got = advice(w)
    assert (TEACH + " 2" in got) is listed
    if limited:
        assert "marzin is not needed" in got[TEACH + " 2"]["limits"][0]["says"]
    checked(w)
    stashed(turn(w))
    assert "marzin" in body(w)


def test_that_a_claim_limits_more_than_there_is_room_for_is_said(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    holds(w, "Marzin ends the fever of velkaritis.")
    against(w, "marzin", "quindol", n=5, more=", nor in a ward" * 25)
    teaches(w, REST, "Give him marzin [cc4].", "Give him quindol [cc4].")
    begin(w)
    mine = [x for k, x in advice(w).items() if k.startswith(TEACH)]
    assert len(mine) == 2
    assert any(x.get("limits_left_out") for x in mine)
    limits = [x.get("limits", []) for x in advice(w).values()]
    assert len(json.dumps(limits)) < 1.2 * cme.ADVICE_ROOM


# ---------------------------------------------------------------- a card that the learner asks for


def played(tmp_path, w):
    """The stashed round played through `turn`, each step marked, up to its final draft."""
    w.publish()
    w.forget_job()
    w = another(tmp_path / "play", w.store())
    play_with_turn(w)
    grade(w, {MEASURED: NOT_DONE, REPEATED: NOT_DONE})
    assert run(w, "turn", "--work", w.path)["phase"] == "feedback"
    return w


def ask_for(w, *some):
    w.write(cme.REQUEST_FILE, "\n".join(some))
    return run(w, "turn", "--work", w.path)["next"]


def test_a_requested_card_gets_the_same_look(tmp_path, drafted):
    w = played(tmp_path, judged_twin(tmp_path, drafted))
    (helper,) = ask_for(w, card("case", **REPEAT), card("case", **READS))["helpers"]
    path = re.search(r"Against them: (\S+)\. ", helper["brief"]).group(1)
    (one,) = cme.checks_lines(path)  # the card on reading the result tells to do nothing
    assert one["card"] == REPEAT["fact"] and "measured before he goes home" in one["says"]
    assert [c["id"] for c in one["limits"]][0] == NOT_NEEDED
    with open(os.path.join(SKILL, "references", "evidence_scope.md"), encoding="utf-8") as fh:
        brief = " ".join(fh.read().split())
    assert "**`Against them:`**" in brief and "In doubt, drop it." in brief


def test_a_requested_card_that_tells_to_do_nothing_is_checked_as_before(tmp_path, drafted):
    w = played(tmp_path, judged_twin(tmp_path, drafted))
    (helper,) = ask_for(w, card("case", **READS))["helpers"]
    assert "Against them" not in helper["brief"]
    assert not os.path.exists(w.p("requested_limits.jsonl"))


def test_without_a_bank_a_requested_card_is_listed_and_the_checker_told_so(tmp_path, drafted):
    w = played(tmp_path, judged_twin(tmp_path, drafted))
    os.remove(cme.claims_bundle_path(w.path))
    ask_for(w, card("case", **REPEAT))
    note, one = cme.checks_lines(w.p("requested_limits.jsonl"))
    assert "was not looked for" in note["note"] and "limits" not in one


# ---------------------------------------------------------------- the twin of S0057, to its end


def judged_twin(tmp_path, drafted):
    """The advice to repeat the test taught in another element's block and on a card, and ruled out."""
    w = a_round(tmp_path, drafted)
    teaches(w, REST, AGAIN)
    with_cards(w, card("case", **REPEAT), card("case", **READS))
    begin(w)
    checked(w, dict.fromkeys(advice(w), "optional"))
    stashed(turn(w))
    return w


def test_the_twin_neither_advises_the_test_again_nor_cards_it_and_cards_its_reading(
    tmp_path, drafted
):
    w = played(tmp_path, judged_twin(tmp_path, drafted))
    said = text(w)
    assert AGAIN[:-1] not in said.replace("<!--", "\n<!--").split("-->")[-1]
    plain = to_send(said)
    for name, block in cme.parse_blocks(said, "draft.md")[0].items():
        if "torvin" in block.lower():  # the model answer, which names it with the drug
            assert "advice that does not stand" in above(said, name), name
            plain = plain.replace(block, "")
    assert "torvin" not in plain.lower()
    run(w, "turn", "--work", w.path, "--sent", input=plain + "\n\n" + PROMPT)
    out = run(w, "turn", "--work", w.path)
    assert out["phase"] == "reflection" and "fix" not in out["next"], out
    st = w.read_json("publish", "data", "state.json")
    doc = w.read_json("publish", "data", "sessions", "%s.json" % st["sessions"][-1]["id"])
    facts = [c["fact"] for c in doc["cards"]]
    assert READS["fact"] in facts and REPEAT["fact"] not in facts
    # counted with the others that the check held, and nothing is asked of the examiner for it
    cards = out["next"]["result"]["cards"]
    assert (cards["released"], cards["dropped"]) == (1, 1) and "set_aside" not in cards


def test_a_card_that_the_learner_has_is_not_touched(tmp_path, drafted):
    """What is ruled on is the round's own kit. His deck, and what earlier rounds filed, is read by nobody here."""
    w = a_round(tmp_path, drafted)
    with_cards(w, card("case", **REPEAT))

    def there():
        found = {}
        for folder, _, names in os.walk(w.store("data")):
            for n in names:
                with open(os.path.join(folder, n), "rb") as fh:
                    found[os.path.relpath(os.path.join(folder, n), w.store("data"))] = fh.read()
        return found

    os.makedirs(w.store("data", "sessions"))
    with open(w.store("data", "sessions", "S0000.json"), "w", encoding="utf-8") as fh:
        json.dump({"id": "S0000", "cards": [REPEAT]}, fh)
    before = there()
    begin(w)
    checked(w, dict.fromkeys(advice(w), "optional"))
    stashed(turn(w))
    w.publish()
    after = there()
    assert after["prepared.json"] != before.get("prepared.json")  # the round was filed
    assert [k for k in before if "sessions" in k] and not [
        k for k in before if k.startswith(("sessions", "cards")) and after[k] != before[k]
    ]
    assert not [k for k in after if k.startswith("cards")]


@pytest.mark.parametrize("line, said", [("torvin; with: a scan", True), ("a scan", False)])
def test_the_examiner_is_told_where_the_results_bank_still_offers_what_fell(
    tmp_path, drafted, line, said
):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    sealed = read(w.p("next"), "sealed_case.md")
    sealed += "<!-- bank -->\nTorvin: 9.\nAdd if not ordered: %s\n<!-- /bank -->\n" % line
    w.write("next/sealed_case.md", sealed)
    stashed(judged(w, {"case.2": "optional"}))
    evidence = unpacked(w)["files"]["evidence_case.md"].split("## Made optional")[1]
    assert ("`Add if not ordered`" in evidence) is said
    assert ("`Add if not ordered`: case.2." in evidence) is said


def test_a_ruling_on_a_sentence_that_is_not_listed_is_none_on_the_action_of_its_element():
    ids = ["case.4", "case.4 teach 2"]
    assert cme.ruling_on("case.4 teach 2: x", ids) == "case.4 teach 2"
    assert cme.ruling_on("case.4 teach 9", ids) is None and cme.ruling_on("case.4: x", ids)
    assert cme.ruling_on("case", ids) is None or cme.ruling_on("case", ids) == "case.4"


def test_a_round_whose_checker_had_no_list_loses_no_advice(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    teaches(w, REST, AGAIN)
    begin(w)
    checked(w)
    os.remove(w.p("next", "demands_to_check_case.jsonl"))
    os.remove(w.p("next", "demands_to_check_questions.jsonl"))
    w.finish()
    assert AGAIN in body(w)


SETTLES = (
    ("Give him marzin.", True),
    ("Marzin is given.", True),
    ("Repeat marzin.", False),  # another act than its claim's
    ("Give him marzin and quindol.", False),  # one thing more
)


@pytest.mark.parametrize("said, settled", SETTLES)
def test_a_claim_settles_only_the_act_and_the_thing_it_names(said, settled):
    finder = cme.DemandNames(cme.SubjectIndex(cme.subject_list()))
    assert cme.said_by_its_claim(said, [MARZIN], finder, None) is settled


def test_an_older_kits_note_on_a_mechanism_is_not_read_for_advice():
    finder = cme.DemandNames(cme.SubjectIndex(cme.subject_list()))
    kit = "<!-- block: %s -->\nRepeat torvin.\n<!-- /block -->\n"
    assert cme.kit_advice(kit % "case hood", {}, finder) == []
    assert len(cme.kit_advice(kit % "case model", {}, finder)) == 1


def test_an_action_that_fell_in_one_question_says_nothing_of_another():
    """Another item is on another patient."""
    finder = cme.DemandNames(cme.SubjectIndex(cme.subject_list()))
    fell = [{"item": "Q1", "asks": "measure torvin"}]
    rows = [
        {"item": kid, "says": "Torvin should be measured.", "sid": None} for kid in ("Q1", "Q2")
    ]
    assert [x["item"] for x, _ in cme.advice_fallen(rows, [], fell, finder)] == ["Q1"]


def test_what_says_no_more_than_a_best_answer_that_fell_goes_with_it(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    with_question(w, best="Give marzin [qc1].")
    put(w, "Q1.1 teach", "It hums when cold [qc1]. Marzin is given [qc1].")
    begin(w)
    assert advice(w, "questions") == {}
    checked(w, {"Q1 best answer": "optional"})
    stashed(turn(w))
    assert blocks(w, "kit_questions.md")["Q1.1 teach"] == "It hums when cold [qc1]."


def test_without_a_list_what_lost_its_support_takes_no_other_advice_with_it(tmp_path, drafted):
    """An engine before the rulings checked the round: nobody was asked, and nothing but the action is touched."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    with_rubric(w, lambda some: [x.replace(LISTED, "cc4") for x in some])
    holds(w, "Torvin is measured.")
    teaches(w, REST, "Torvin should be measured in such a patient [cc2].")
    begin(w)
    checked(w, cc4="overstated")
    for part in ("questions", "case"):
        os.remove(w.p("next", "demands_to_check_%s.jsonl" % part))
    w.finish()
    assert cme.is_optional(case_rubric(w)[MEASURED - 1]) and "Torvin should" in body(w)


def test_a_card_on_when_something_happens_is_no_advice_by_its_key_alone(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    when = dict(READS, fact="velkaritis/torvin/timing", cloze="Torvin peaks on day {{c1::three}}.")
    again = dict(
        READS, fact="velkaritis/torvin/when", cloze="Repeat torvin on day {{c1::three}} of it."
    )
    with_cards(w, card("case", **when), card("case", **again))
    begin(w)
    got = [k.split(" card ")[1] for k in advice(w) if " card " in k]
    assert got == ["velkaritis/torvin/when"]


# ---------------------------------------------------------------- advice for other patients


def test_advice_for_other_patients_is_judged_for_them_and_falls_with_no_action(tmp_path, drafted):
    """A line on a wrong option says when it would be right. That the action does not stand for this patient says
    nothing of it."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    said = "It is no scald. Order torvin if the rash is missing [%s]." % LISTED
    teaches(w, said)
    begin(w)
    assert TEACH + " 2" in advice(w)  # he rules on it though the rubric has the same action
    checked(w, {"case.2": "wrong"})
    stashed(turn(w))
    assert body(w) == said
    with open(os.path.join(SKILL, "references", "item_check.md"), encoding="utf-8") as fh:
        brief = " ".join(fh.read().split())
    assert "what it says of other patients or a later event" in brief
    assert "**for those**, not for this patient" in brief


def test_whom_a_sentence_is_for():
    for said in (
        "Right when he has no rash",
        "Give oil if he bleeds.",
        "It is used in patients with gout.",
    ):
        assert cme.for_others(said), said
    assert not any(map(cme.for_others, (AGAIN, SAME_THING, "Give him marzin.")))


def test_what_the_list_had_no_room_for_is_counted_on_it(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    names = ["marzin", "quindol", "boltex", "dorvin", "falzin", "gerbol", "hextan", "jolvex"]
    for n, name in enumerate(names):
        holds(w, "%s should be given in velkaritis." % name.capitalize(), "cc%d" % (4 + n))
    against(w, *names, n=5, more=", nor in a ward" * 25)
    teaches(w, REST, *["Give him %s [cc%d]." % (x, 4 + n) for n, x in enumerate(names)])
    begin(w)
    shown = len([k for k in advice(w) if k.startswith(TEACH)])
    notes = [
        x["note"]
        for x in cme.checks_lines(w.p("next", "demands_to_check_case.jsonl"))
        if "note" in x
    ]
    assert 0 < shown < 8 and notes == [cme.ADVICE_UNSAID % (8 - shown)]


# ---------------------------------------------------------------- an older install on the same store (#936)


def start(w):
    return json.loads(w.run("--today", PLAYED, "start", "--work", w.path).stdout)["prepared"]


def reopened(tmp_path, w, name, change=None):
    """The round stashed by `w`, its file put through `change`, opened by the learner's next session."""
    if os.path.exists(w.p("work.json")):
        w.publish()
        w.forget_job()
    path = w.store("data", "prepared.json")
    if change:
        doc = change(cme.load_json(path))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
    nxt = another(tmp_path / name, w.store())
    nxt.open(today=PLAYED)
    return start(nxt)


def test_an_older_engine_takes_a_round_prepared_here_for_none_and_this_one_reads_both_forms(
    tmp_path, drafted
):
    """An engine before #936 reads `do [optional]: …` as an element that costs a mark. It never reads `v`, and asks for
    a `payload`: without one it says that there is no prepared round, and leaves the file where it is."""
    w = a_round(tmp_path, drafted)
    begin(w)
    checked(w)
    stashed(turn(w))
    doc = w.read_json("publish", "data", "prepared.json")
    assert doc["v"] == 3 and doc["payload"] == "" and doc["packed"]
    assert reopened(tmp_path, w, "new")["used"] is True

    def older(doc):
        return dict({k: v for k, v in doc.items() if k != "packed"}, v=2, payload=doc["packed"])

    assert reopened(tmp_path, w, "older", older)["used"] is True
    later_ = reopened(tmp_path, w, "later", lambda d: dict(d, v=4))
    assert later_ == {"used": False, "why": "no prepared round"}


def test_a_save_of_an_older_engine_in_between_is_noticed(tmp_path, drafted):
    """It records a round of its own and puts the empty document in place of the file."""
    w = a_round(tmp_path, drafted)
    begin(w)
    checked(w)
    stashed(turn(w))
    emptied = reopened(tmp_path, w, "a", lambda d: {"v": 1, "empty": True, "claims": d["claims"]})
    assert emptied == {"used": False, "why": "no prepared round"}


def test_a_round_whose_ledger_moved_on_is_not_used(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    begin(w)
    checked(w)
    stashed(turn(w))
    got = reopened(tmp_path, w, "a", lambda d: dict(d, gen=d["gen"] - 1))
    assert got == {"used": False, "why": "the ledger changed since it was prepared"}
