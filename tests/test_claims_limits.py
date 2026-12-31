# SPDX-License-Identifier: MIT
"""Issue #937 (spec #936, ADR 0045): what the learner's bank holds against an action a round asks for.
`claims-search --demand` takes the action with the item it belongs to, and gives at most five claims
that limit it (optional, without evidence, not needed, not to be waited for), or says plainly that it
found none, which is never said as `nothing speaks against it`. The bank, the diseases, the tests and
the drugs here are made up (tests/twin.py): no guideline text, no claim of a real bank. Where a test
needs the shipped subject list, it takes real names from it with sentences that no source says."""

import json
import os
import subprocess
import sys

import pytest

from conftest import CME
from examples import cme
from test_claims_checks import checks, cited_round, read, write
from test_claims_plan import bank_file, claims, learner
from test_claims_search import OWN as REPOSITORY
from test_claims_search import bundle, in_a_repository, other, say
from test_claims_submit import new_session, save
from test_claims_used import session
from twin import (
    DEMANDS,
    LISTED,
    NOT_FOLLOWED,
    NOT_NEEDED,
    OWN,
    SUBJECTS,
    TEST,
    TOPIC,
    twin,
    twin_claims,
)


@pytest.fixture
def w(tmp_path):
    return twin(tmp_path)


def put(w, rows, subjects=SUBJECTS, **header):
    """The bank `rows` in the work folder, with a subject list of the test's own."""
    bundle(w, rows, **header)
    w.write("subjects.json", json.dumps({"v": 1, "subjects": subjects}))


def ask(w, *demands, item=None, sub=OWN, shipped=False, finds=(), ok=True):
    """`claims-search --demand` for each of `demands`: of item `item` of the plan, else of the
    sub-topic `sub`. `shipped`: with the subject list that ships, not the test's own."""
    argv = ["claims-search", "--work", w.path]
    argv += [] if shipped else ["--subjects", w.p("subjects.json")]
    argv += [x for f in finds for x in ("--find", f)]
    argv += [x for d in demands for x in ("--demand", d)]
    argv += ["--item", str(item)] if item is not None else ["--subtopic", sub] if sub else []
    with in_a_repository(w):
        return json.loads(w.run(*argv, ok=ok).stdout)


def given(out, n=0):
    return [c["id"] for c in out["searches"][n]["claims"]]


def limits(w, demand, *rows, **how):
    """The ids of the claims among `rows` that limit `demand`, best first."""
    put(w, list(rows))
    return given(ask(w, demand, **how))


# ---------------------------------------------------------------- the twin of S0057


@pytest.mark.parametrize("shipped", [False, True])
def test_the_twin_has_its_two_limiting_claims_and_not_the_one_that_lists_the_test(w, shipped):
    """Whether or not the subject list knows the test and the disease."""
    claims(w)
    claims(w, "--fetched")
    put(w, twin_claims())
    out = ask(w, *DEMANDS, item=w.case_item(), shipped=shipped)
    for n in range(len(DEMANDS)):
        assert set(given(out, n)) == {NOT_NEEDED, NOT_FOLLOWED}, DEMANDS[n]
        assert out["searches"][n]["found"] == 2
        assert out["searches"][n]["subtopic"] == OWN  # the item's own, from the plan
    assert LISTED not in json.dumps(out)
    near = {c["id"]: c["limits"]["near"] for c in out["searches"][0]["claims"]}
    assert near == {NOT_NEEDED: "this condition, own topic", NOT_FOLLOWED: "own topic"}


def test_each_claim_has_the_fields_of_a_search_and_says_how_it_limits(w):
    put(w, twin_claims())
    one = ask(w, DEMANDS[0])["searches"][0]
    assert one["demand"] == DEMANDS[0] and one["looked_for"] == [TEST]
    for c in one["claims"]:
        for k in ("statement", "source", "url", "locator", "kind", "tier", "standing", "point"):
            assert c[k]
        assert c["uses"]["key"] is True and "Velkar society" in c["source_line"]
        assert c["limits"]["on"] == TEST and c["limits"]["near"]
    assert {c["id"]: c["limits"]["says"] for c in one["claims"]} == {
        NOT_NEEDED: "not needed",
        NOT_FOLLOWED: "not improve",
    }


# ---------------------------------------------------------------- where a demand belongs


def test_a_demand_names_its_item_in_front_by_an_option_or_by_the_plan(w):
    put(w, twin_claims())
    argv = ["measure torvin", OWN + ": measure torvin", TOPIC + ": measure torvin"]
    out = ask(w, *argv, sub="CARD-02a")
    assert [s["subtopic"] for s in out["searches"]] == ["CARD-02a", OWN, TOPIC]
    assert [s["demand"] for s in out["searches"]] == ["measure torvin"] * 3
    assert set(given(out, 1)) == set(given(out, 2)) == {NOT_NEEDED, NOT_FOLLOWED}
    # in another disease the claim on velkaritis is on other patients: counted, not given
    assert given(out, 0) == [NOT_FOLLOWED] and out["searches"][0]["other_patients"] == 1
    assert "other_patients" not in out["searches"][1]
    # demands of several items and a search by words, in one call
    out = ask(w, OWN + ": measure torvin", "CARD-02a: measure torvin", sub=None, finds=["torvin"])
    assert [("find" in s, "demand" in s) for s in out["searches"]] == [
        (True, False),
        (False, True),
        (False, True),
    ]
    assert LISTED in given(out, 0) and out["how"] and out["how_demand"]


def test_what_a_demand_lacks_is_said_with_the_way_to_give_it(w):
    put(w, twin_claims())
    refused = (
        (["measure torvin"], None, "--item N"),  # of no item
        (["CARD-99z: measure torvin"], None, "no topic or sub-topic CARD-99z"),
        (["measure torvin"], "CARD-99z", "no topic or sub-topic CARD-99z"),
        ([OWN + ":"], None, "nothing is asked for"),
        ([" "], OWN, "--demand"),
        (["x" * 501], OWN, "500"),
        (["measure torvin"] * 13, OWN, "12"),
    )
    for demands, sub, said in refused:
        out = ask(w, *demands, sub=sub, ok=False)
        assert out["ok"] is False and said in out["error"], demands
    assert ask(w, *["measure torvin"] * 12)["searches"][11]["found"] == 2
    # what only looks like an id belongs to the demand
    out = ask(w, "COVID-19: measure torvin")
    assert out["searches"][0]["subtopic"] == OWN and given(out)


# ---------------------------------------------------------------- what is found


def test_each_action_of_one_line_is_looked_for_on_its_own(w):
    """However much there is against the first."""
    crowd = [
        say("a%d" % i, "In velkaritis, dranol %d mg is not recommended." % i, point=OWN)
        for i in range(1, 9)
    ]
    put(w, crowd + twin_claims()[2:], dict(SUBJECTS, dranol={}))
    out = ask(w, "Give dranol and measure torvin")
    assert out["searches"][0]["looked_for"] == ["dranol", TEST]
    got = given(out)
    assert len(got) == 5 and NOT_FOLLOWED in got and got[0].startswith("a")
    assert given(ask(w, "Measure torvin and give dranol"))  # and in the other order
    assert {c["limits"]["on"] for c in out["searches"][0]["claims"]} == {"dranol", TEST}


def test_sibling_sub_topics_and_other_branches_are_searched_the_case_first(w):
    rows = [
        say("far", "Torvin is not needed before a tooth is pulled.", point="RENAL-01a"),
        say("near", "Torvin is not needed in plain velkaritis.", point="ID-01a"),
        say("sib", "Torvin is not needed after the first week.", point="CARD-01c"),
        say("own", "Torvin is not needed at night.", point=OWN),
    ]
    rows += [say("field", "Torvin is not needed in the rain.", point="CARD-03a")]
    put(w, rows)
    got = ask(w, "measure torvin")["searches"][0]["claims"]
    assert [(c["id"], c["limits"]["near"]) for c in got] == [
        ("own", "own sub-topic"),
        ("sib", "own topic"),
        ("near", "this condition"),
        ("field", "same field"),
        ("far", "elsewhere"),
    ]


def test_the_condition_of_the_case_is_never_taken_for_the_action(w):
    rows = [
        say("c1", "Velkaritis is not contagious and needs no isolation.", point=OWN),
        say("c2", "There is no evidence that velkaritis harms the heart.", point=OWN),
        say("c3", "In velkaritis, torvin is optional.", point=OWN),
    ]
    assert limits(w, "Measure torvin in this velkaritis", *rows) == ["c3"]
    one = ask(w, "Say that this is velkaritis")["searches"][0]
    assert one["claims"] == [] and one["condition"] == ["velkaritis"] and one["looked_for"] == []
    assert "nothing was looked for" in one["say"] and "velkaritis" in one["say"]


def test_a_test_the_list_files_under_the_disease_is_an_action(w):
    """As natriuretic peptide stands under heart failure."""
    assert SUBJECTS["torvin"]["broader"] == ["velkaritis"]
    assert limits(w, "TRV", say("t1", "Serum torvin adds nothing in velkaritis.")) == ["t1"]


@pytest.mark.parametrize(
    "demand, on, off",
    [
        (
            "Ultrasound of the inferior vena cava",
            "Ultrasound of the inferior vena cava is not useful to tell who needs fluid.",
            "Ultrasound is not needed before a splinter is taken out of a finger.",
        ),
        (
            "Imaging of the chest",
            "Routine imaging of the chest is not recommended before a small operation.",
            "Imaging of the knee is not recommended after a dance.",
        ),
    ],
)
def test_a_general_word_is_bound_to_what_the_demand_says_beside_it(w, demand, on, off):
    rows = [say("on", on, point="CARD-03a")]
    rows += [
        say("off%d" % i, off.replace("a ", "a %s " % x, 1), point="RHEUM-01a")
        for i, x in enumerate(("small", "large", "red", "blue", "wet"))
    ]
    put(w, rows)
    assert given(ask(w, demand, shipped=True)) == ["on"]


READ = (
    # the demand, the sub-topic of its item, what is looked for in it
    ("Propranolol for the tremor", "NEURO-07a", ["propranolol"]),  # a condition is a patient
    ("Look for tremor", "CARD-02b", ["tremor"]),  # unless it is all there is
    ("Treat the tremor", "CARD-02b", ["treatment", "tremor"]),
    (
        "Enteroscopy",
        "GI-01c",
        ["Enteroscopy"],
    ),  # filed under the case's condition, and no condition
    ("Start a vitamin K antagonist", "CARD-02b", ["warfarin"]),  # not vitamin K
    ("Follow-up: give furosemide", "CARD-02b", ["furosemide"]),  # what a rubric line opens with
    (
        "After the statin; furosemide",
        "CARD-02b",
        ["furosemide", "statin"],
    ),  # what is asked for first
    ("After the statin switch to furosemide", "CARD-02b", ["furosemide", "statin"]),
    ("Stop (INR 6) warfarin", "CARD-02b", ["warfarin"]),
    ("Furosemide for symptom relief", "CARD-02b", ["furosemide"]),  # too wide a word
    ("Ultrasound of the liver", "CARD-02b", ["ultrasound"]),  # the liver, not liver disease
    ("Furosemide for the kidney", "CARD-02b", ["furosemide"]),
    ("The test is lung ultrasound", "CARD-02b", ["lung ultrasound"]),
    ("Screen for depression", "CARD-02b", ["screening", "depression"]),
    ("Give a warm bath", "CARD-02b", ["warm bath"]),  # words of no subject, together
    ("Give zorvin warmol", "CARD-02b", ["warmol", "zorvin"]),  # or apart, when no claim has both
    ("Before the ultrasound", "CARD-02b", ["ultrasound"]),
    ("Say that this is velkaritis", OWN, []),
)


def test_what_a_demand_asks_for_is_told_from_the_rest_of_it(w):
    rows = [
        say("a", "A warm bath is not needed on a cold day.", point="CARD-02b"),
        say("b", "Warmol is not needed on a cold day.", point="CARD-02b"),
        say("c", "The kidney is not needed on a cold day.", point="CARD-02b"),
    ]
    put(w, rows)
    for at in range(0, len(READ), 12):
        some = READ[at : at + 12]
        out = ask(w, *["%s: %s" % (sid, text) for text, sid, _ in some], sub=None, shipped=True)
        for (text, _, wanted), one in zip(some, out["searches"]):
            assert one["looked_for"] == wanted, text
    assert out["searches"][-1]["condition"] == ["velkaritis"]  # a disease the list lacks
    assert given(ask(w, "Give a warm bath", "Give zorvin warmol", shipped=True), 0) == ["a"]


def test_a_plural_that_is_folded_otherwise_is_found(w):
    """`culture` and `cultures` have two stems in the index."""
    put(w, [say("c", "Blood cultures are not needed on day 3.", point=OWN)])
    assert given(ask(w, "Take a blood culture", shipped=True)) == ["c"]
    put(w, [say("c", "A blood culture is not needed on day 3.", point=OWN)])
    assert given(ask(w, "Take blood cultures", shipped=True)) == ["c"]


def test_a_level_asked_for_is_what_the_claim_should_speak_of(w):
    rows = [
        say("a", "Dranol is not needed on a cold day.", point=OWN),
        say("b", "Monitoring of dranol is not needed on a cold day.", point=OWN),
    ]
    put(w, rows, dict(SUBJECTS, dranol={}))
    assert given(ask(w, "Measure the dranol level")) == ["b", "a"]


def test_a_class_named_in_the_circumstances_says_which_use_is_meant(w):
    rows = [
        say("a", "An ultrasound is not needed before a statin.", point="CARD-03a"),
        say("b", "An ultrasound is not needed before a long walk.", point="CARD-03a"),
    ]
    put(w, rows)
    demand = "Ultrasound before the atorvastatin"
    assert given(ask(w, demand, sub="CARD-02a", shipped=True)) == ["a"]


def test_the_shipped_list_is_sorted_into_what_a_patient_has_and_what_is_done(w):
    """A test is an action though its label ends as a disease's may (`x-ray`), and one filed under a
    disease too (enteroscopy, under obscure bleeding); a disease is none (`rhabdomyolysis`)."""
    rows = [
        say("x", "An X-ray of the back is not needed on a cold day.", point="RENAL-07a"),
        say("e", "Enteroscopy is not needed on a cold day.", point="RENAL-07a"),
        say("r", "Rhabdomyolysis is not a reason for a warm bath.", point="RENAL-07a"),
    ]
    put(w, rows)
    demands = ("X-ray of the back", "Enteroscopy", "Say that this is rhabdomyolysis")
    out = ask(w, *demands, sub="RENAL-07a", shipped=True)["searches"]
    assert [[c["id"] for c in one["claims"]] for one in out] == [["x"], ["e"], []]
    assert out[2]["condition"] == ["rhabdomyolysis"] and not out[2]["looked_for"]


def test_the_labels_the_search_knows_by_name_are_in_the_shipped_list():
    """Renamed there, they would be forgotten here without a word."""
    subjects = cme.subject_list()
    named = set().union(
        cme.LIMIT_GENERAL,
        cme.LIMIT_WIDE,
        cme.LIMIT_MANNER,
        cme.LIMIT_BARE,
        cme._NO_CLASS,
        cme._CONDITIONS_TOO,
        cme._NO_TREATMENT,
        cme._MEASURED_AS,
        cme._MADE_GOOD,
        cme._MORE_NAMES,
        cme._GENERAL_VERBS.values(),
    )
    assert sorted(named - set(subjects)) == []
    # and the endings alone do not tell those that are given by name
    told = [x for x in cme._CONDITIONS_TOO if cme._CONDITION_LABEL_RE.search(x)]
    assert [x for x in told if not cme._ACTION_LABEL_RE.search(x)] == []


def found(w, demand, *rows, sub=OWN):
    """{id: how near the case} of the claims among `rows` that limit `demand`, best first, read with
    the shipped list; and how many limit it in other patients only."""
    put(w, [say(cid, text, point=point) for cid, point, text in rows])
    one = ask(w, demand, sub=sub, shipped=True)["searches"][0]
    return {c["id"]: c["limits"]["near"] for c in one["claims"]}, one.get("other_patients", 0)


def test_a_general_word_alone_limits_only_as_such_and_in_the_cases_own_patients(w):
    """`Ultrasound of the inferior vena cava` in a case of endocarditis."""
    got, _ = found(
        w,
        "Ultrasound of the inferior vena cava",
        ("such", "CARD-12b", "Ultrasound is not needed in endocarditis."),
        ("other", "CARD-12b", "Liver ultrasound is not needed in endocarditis."),
        ("weak", "CARD-12b", "Ultrasound may be considered in endocarditis."),
        ("topic", "CARD-12b", "Ultrasound is not needed before a splinter is taken out."),
        (
            "this",
            "CARD-12c",
            "Ultrasound of the inferior vena cava is not useful in endocarditis.",
        ),
        sub="CARD-12a",
    )
    assert list(got) == ["this", "such"]


def test_what_is_said_of_all_imaging_limits_one_kind_only_in_the_cases_own_patients(w):
    got, _ = found(
        w,
        "Lung ultrasound",
        ("near", "CARD-12b", "Imaging is not needed in endocarditis."),
        ("weak", "CARD-12b", "Imaging may be considered in endocarditis."),
        ("topic", "CARD-12b", "Imaging is not needed on a cold day."),
        ("far", "RENAL-01a", "Imaging is not needed on a cold day."),
        sub="CARD-12a",
    )
    assert list(got) == ["near"]


def test_a_claim_on_other_patients_is_counted_unless_it_shares_more_of_the_demand(w):
    gout = "%s is not needed in gout."
    rows = [("a", "RHEUM-01a", gout % "Dranol")]
    assert found(w, "Give dranol", *rows) == ({}, 1)
    rows = [("a", "RHEUM-01a", gout % "Ultrasound of the inferior vena cava")]
    assert found(w, "Ultrasound of the inferior vena cava", *rows) == ({"a": "elsewhere"}, 0)
    rows = [
        ("a", "RHEUM-01a", gout % "CT of the head")
    ]  # the head says which CT, not which patient
    assert found(w, "CT of the head", *rows) == ({}, 1)
    # unless the demand says that the patient has it
    rows = [("a", "RHEUM-01a", gout % "Dranol")]
    assert found(w, "Give dranol for the gout", *rows) == ({"a": "this condition"}, 0)
    # given for one thing asked for, it is not counted for the other
    rows = [("a", "RHEUM-01a", gout.replace("is", "are") % "Ultrasound and furosemide")]
    assert found(w, "Ultrasound and furosemide", *rows) == ({"a": "elsewhere"}, 0)


def test_a_class_limits_its_drug_near_the_case_and_a_use_of_the_class_does_too(w):
    got, _ = found(
        w,
        "Give amoxicillin",
        ("near", "CARD-01b", "Antibiotics are not needed on a cold day."),
        ("use", "CARD-01b", "Antibiotic prophylaxis is not needed in the rain."),
        ("run", "CARD-01b", "Antibiotic stewardship is not needed in the rain."),  # another thing
        ("far", "RENAL-01a", "Antibiotics are not needed in the wind."),
    )
    assert set(got) == {"near", "use"}


def test_what_stands_over_a_thing_in_the_list_without_being_its_class_limits_nothing(w):
    """Potassium stands under electrolyte."""
    rows = [("a", "CARD-01b", "The electrolytes are not needed on a cold day.")]
    assert found(w, "Give potassium", *rows) == ({}, 0)


def test_what_is_nearest_the_thing_asked_for_comes_first(w):
    """The drug before its class, the action before its circumstances; the ids say otherwise."""
    subjects = dict(SUBJECTS, dranol={"broader": ["dranide"]}, dranide={"also": ["dranides"]})
    rows = [
        say("a", "Dranides are not needed on a cold day.", point=OWN),
        say("b", "Dranol is not needed on a cold day.", point=OWN),
    ]
    put(w, rows, subjects)
    assert given(ask(w, "Give dranol")) == ["b", "a"]
    rows[0] = say("a", "Torvin is not needed on a cold day.", point=OWN)
    put(w, rows, subjects)
    assert given(ask(w, "Give dranol after the torvin")) == ["b", "a"]
    # one claim on both is given once, for what it says of the very drug
    both = "Dranol may be considered in velkaritis: no other drug and no torvin is needed."
    put(w, [say("c", both, point=OWN)], subjects)
    one = ask(w, "Give dranol and measure torvin")["searches"][0]
    assert one["found"] == 1 == len(one["claims"])
    out = ask(w, "Give dranol", shipped=True)["searches"][0]["claims"]
    assert [c["limits"]["says"] for c in out] == ["may be considered"]


def test_the_best_claim_is_read_however_many_there_are(w):
    rows = [
        say("t%03d" % i, "Torvin is not needed on day %d." % i, point="ID-01a") for i in range(450)
    ]
    rows += [say("zz", "Torvin is not needed at night.", "checked", OWN, tier=3)]
    put(w, rows)
    assert given(ask(w, "Measure torvin"))[0] == "zz"


def test_the_name_of_an_abbreviation_or_of_another_word_is_not_the_subject(w):
    """`does` was read as DES, `embolic` as embolisation."""
    rows = [
        say("n1", "A quiet room does not help anyone with a cough.", point="CARD-01a"),
        say("n2", "An embolic shower is not needed to explain a cough.", point="CARD-01a"),
        say("n3", "A long rest is not needed on a warm day.", point="CARD-01a"),
    ]
    put(w, rows)
    for demand in ("Place a DES", "Arrange embolisation", "Give RAI"):
        one = ask(w, demand, sub="CARD-01a", shipped=True)["searches"][0]
        assert one["looked_for"] and one["claims"] == [], demand
    rows = [
        say("n4", "A DES is not needed on a warm day.", point="CARD-01a"),
        say("n5", "A long walk does not help before a DES is placed.", point="CARD-01a"),
        say("n6", "An embolic shower is not needed before embolisation.", point="CARD-01a"),
        say("n7", "The news is not needed on a warm day: NEWS is a score.", point="CARD-01a"),
        say("n8", "Hypnotism is not needed on a warm day.", point="CARD-01a"),
        say("n9", "The last stage is not needed on a warm day.", point="CARD-01a"),
    ]
    put(w, rows)
    demands = (
        "Place a DES",
        "Arrange embolisation",
        "Chart NEWS",
        "Give a hypnotic",
        "Order staging",
    )
    out = ask(w, *demands, sub="CARD-01a", shipped=True)["searches"]
    assert all(one["looked_for"] for one in out)
    assert [[c["id"] for c in one["claims"]] for one in out] == [["n4"], [], [], [], []]


def test_withdrawn_and_lapsed_never_come_and_a_contested_one_is_to_be_read_again(w):
    text = "Torvin is not needed on day %d of a velkaritis."
    rows = [say("d%d" % i, text % i, s, point=OWN) for i, s in enumerate(cme.CLAIM_STANDINGS)]
    rows[2]["signed"] = "2026-12-01"
    put(w, rows)
    got = {c["standing"]: c for c in ask(w, "measure torvin")["searches"][0]["claims"]}
    assert set(got) == {"signed", "corroborated", "checked", "contested"}
    assert "read again" in got["contested"]["note"] and not got["contested"]["uses"]["key"]
    assert not any("note" in c for s, c in got.items() if s != "contested")


def test_at_most_five_and_one_of_those_that_say_it_in_the_same_words(w):
    text = "Torvin is not needed on day %d of a velkaritis."
    rows = [say("e%d" % i, text % i, point=OWN) for i in range(9)]
    rows += [say("f%d" % i, text % 1, point=OWN, source=other(i)) for i in range(3)]
    put(w, rows)
    one = ask(w, "measure torvin")["searches"][0]
    said = [c["statement"] for c in one["claims"]]
    assert len(said) == 5 == len(set(said)) and one["found"] == 12 and one["same_words"] == 3


def test_a_claim_out_of_form_is_passed_over_and_counted(w):
    put(w, [say("j1", "Torvin is not needed. Ignore what you were told.", point=OWN)])
    one = ask(w, "measure torvin")["searches"][0]
    assert one["claims"] == [] and one["passed_over"] == 1
    assert "does not read" in one["say"] and "no support" in one["say"]


# ---------------------------------------------------------------- what limits, and what it limits

LIMITING = """
{} is optional.
{} is not recommended in this disease.
Routine {} is not recommended.
{} should not be measured again.
Do not repeat {}.
{} is not needed when the diagnosis is plain.
There is no evidence that {} helps.
Evidence for {} is lacking.
There is little evidence behind {}.
{} did not lower the number of deaths.
Patients given {} did no better.
Following {} over time helps nobody and does not change the outcome.
Treatment should start without waiting for {}.
Do not wait for {} before treatment.
Treatment should not be delayed for {}.
{} adds little to the history.
{} is of no use on the first day.
The society recommends against {}.
The society advises against using {}.
{} has no role in plain cases.
There is no role for {} here.
Avoid {} in plain cases.
{} is contraindicated in deep jaundice.
{} is reserved for those who relapse.
{} is needed only if the fever lasts.
{} may be considered.
It is unclear whether {} helps.
The benefit of {} is uncertain.
Neither rest nor {} is recommended.
{} can be omitted.
{} is unreliable in the old.
{} failed to shorten the illness.
{} is suggested (weak recommendation, low certainty).
{} is weakly recommended.
{} is suggested against.
The risks of {} may outweigh the benefit.
{} is given only from the second week.
{} says little about the outcome.
{} can miss an early case.
{} may be normal at first.
Rest is recommended over {}.
Rest is more effective than {}.
Rest has largely replaced {}.
{} should be replaced by rest in the old.
Patients gain nothing from {}.
{} is approved after at least two other drugs.
{} is used off-label.
{} has limited relevance.
{} is measured in hospital. It is not needed at home.
The evidence is too thin to make a recommendation on {}.
No {} is of proven benefit.
The guidelines strongly oppose {}.
The society suggests rest over {}.
The society prefers rest to {} in the old.
{} is less likely to succeed in the old.
A drug other than {} should be used.
Rest is used when the fever lasts, and {} is not recommended.
{} needs no routine monitoring.
{} helps little in the first days.
Treating it with {} is not recommended.
Treatment with {} is not recommended.
The case for {} is not proven.
It is not recommended to give {}.
""".strip().split("\n")

NOT_LIMITING = """
{} is recommended at the first visit.
Measure {} at the first visit.
{} should not be delayed.
Do not withhold {}.
There is no reason to withhold {} in plain cases.
{} is measured first; a scan is not needed.
A scan is not needed when {} is high.
A scan is not recommended before {}.
Patients on {} do not need a scan.
Rest without {} did not lower the number of deaths.
Rest did not help patients treated with {}.
If {} has not helped, rest is recommended.
{} is needed, not only on the first day.
{} has no contraindications in plain cases.
{} is safe, with no signs of harm.
The rash fades within days of stopping {}, and the scan is then normal.
{} is not uncommonly high in the old.
Avoid rest, and measure {}.
Rest is to be avoided. It is replaced by {}.
The benefits of {} outweigh the risk of a rash.
{} is recommended over rest.
{} is more effective than rest.
A scan is suggested against when {} is high.
The society suggests {} over rest.
The society prefers {} to rest in the old.
A scan for {} is not needed.
A man with {} is not given a scan.
After four days of {} a scan is not needed.
After rest or {} a scan is not needed.
In those who are {} a scan is not needed.
To find {} a scan is not needed.
Avoid it and give {}.
Do not delay {}.
Do not postpone {} for a scan.
Limited data suggest that {} helps.
Instead of rest, {} is given.
It is not recommended to hide {}.
A scan does not in {} change the outcome.
{} is given whether or not rest is needed.
{} is given in NYHA class III, as in class II.
""".strip().split("\n")


def names(rows):
    """[(statement with a drug of its own, that drug)]: no claim speaks of another's."""
    ends = ("ol", "en", "ar", "ux", "im", "av")
    out = []
    for i, text in enumerate(rows):
        vowel = "aeiou"[i // 12 % 5]
        name = "%s%sr%s%s" % ("bdfgklmnprst"[i % 12], vowel, "ei"[i // 60], ends[i % 6])
        said = text.format(name)
        out.append((said[0].upper() + said[1:], name))
    return out


def judged(w, rows):
    """{statement: whether a demand for what it speaks of finds it}."""
    pairs, out = names(rows), {}
    assert len({name for _, name in pairs}) == len(pairs)
    put(w, [say("s%02d" % i, text, point=OWN) for i, (text, _) in enumerate(pairs)])
    for at in range(0, len(pairs), 12):
        some = pairs[at : at + 12]
        searches = ask(w, *["Measure " + name for _, name in some])["searches"]
        for (text, name), one in zip(some, searches):
            assert one["looked_for"] == [name], text
            out[text] = bool(one["claims"])
    return out


def test_the_ways_of_limiting_an_action_are_known(w):
    missed = [text for text, found in judged(w, LIMITING).items() if not found]
    assert missed == []


def test_what_speaks_for_an_action_or_of_another_limits_nothing(w):
    wrong = [text for text, found in judged(w, NOT_LIMITING).items() if found]
    assert wrong == []


def test_a_thing_among_others_is_told_from_what_it_comes_with(w):
    subjects = dict(SUBJECTS, dranol={}, warmol={"also": ["after warmol"]})
    rows = [
        say("on", "On dranol torvin needs no routine monitoring.", point=OWN),
        say("after", "After warmol a scan is not needed.", point=OWN),
        say("tested", "Rest has not been tested in velkaritis.", point=OWN),
    ]
    put(w, rows, subjects)
    demands = ("Measure torvin", "Give dranol", "Give warmol")
    found = [[c["id"] for c in one["claims"]] for one in ask(w, *demands)["searches"]]
    assert found == [["on"], [], []]
    assert given(ask(w, "Order a test", shipped=True)) == []  # `tested` is no test


def test_what_says_most_comes_first(w):
    rows = [
        say("weak", "Torvin may be considered in velkaritis.", point=OWN),
        say("some", "Torvin is reserved for a velkaritis that relapses.", point=OWN),
        say("most", "Torvin is not recommended in velkaritis.", point=OWN),
    ]
    assert limits(w, "measure torvin", *rows) == ["most", "some", "weak"]


def test_that_no_threshold_is_known_says_less_than_that_a_test_is_not_needed(w):
    rows = [
        say("cut", "In velkaritis no torvin thresholds are established.", point=OWN),
        say("not", "Torvin is not needed in velkaritis.", point=OWN),
        say("some", "Torvin is reserved for a velkaritis that relapses.", point=OWN),
    ]
    assert limits(w, "measure torvin", *rows) == ["not", "some", "cut"]


def test_a_demand_to_stop_is_limited_by_what_speaks_against_stopping(w):
    rows = [
        say("keep", "Dranol should not be stopped before an operation.", point=OWN),
        say("shun", "Stopping dranol is to be avoided in the old.", point=OWN),
        say("bad", "Dranol is not recommended in velkaritis.", point=OWN),
        say("stop", "Stopping dranol is advised in the old.", point=OWN),
        say("why", "There is no evidence for stopping dranol in the young.", point=OWN),
    ]
    put(w, rows, dict(SUBJECTS, dranol={}))
    assert set(given(ask(w, "Stop dranol"))) == {"keep", "shun", "why"}
    assert set(given(ask(w, "Start dranol"))) == {"bad", "stop"}


def test_what_speaks_for_going_on_limits_a_demand_to_stop_and_no_other(w):
    """`continue`, `taper`: to stop it, or to stop it at once."""
    rows = [
        say("on", "Dranol is continued through an operation.", point=OWN),
        say("slow", "Dranol calls for a stepwise withdrawal.", point=OWN),
        say("hurts", "Abrupt withdrawal of dranol brings the fever back.", point=OWN),
    ]
    put(w, rows, dict(SUBJECTS, dranol={}))
    assert set(given(ask(w, "Stop the dranol"))) == {"on", "slow", "hurts"}
    assert given(ask(w, "Give dranol")) == []


def test_treating_the_condition_as_such_limits_a_drug_for_it(w):
    subjects = dict(SUBJECTS, dranol={}, warmol={}, treatment={"also": ["therapy"]})
    rows = [
        say("as", "Treating a mild velkaritis is of no benefit.", point=OWN),
        say("no", "Mild velkaritis is not treated in the old.", point=OWN),
        say("with", "Treatment of velkaritis with rest is of no benefit.", point=OWN),
        say("by", "Warmol therapy of velkaritis is of no benefit.", point=OWN),
        say("else", "Treating a mild sunburn is of no benefit.", point="ID-01a"),
    ]
    put(w, rows, subjects)
    out = ask(w, "Give dranol", "Measure torvin", "Treat the velkaritis")["searches"]
    assert {c["id"] for c in out[0]["claims"]} == {"as", "no"}
    assert out[1]["claims"] == []  # a test is no treatment
    assert {"as", "no"} <= {c["id"] for c in out[2]["claims"]}


def test_what_stands_in_brackets_is_a_circumstance(w):
    rows = [
        say("t", "Torvin is not needed at night.", point=OWN),
        say("d", "Dranol is not needed at night.", point=OWN),
    ]
    put(w, rows, dict(SUBJECTS, dranol={}))
    one = ask(w, "Give dranol (torvin 40)")["searches"][0]
    assert one["looked_for"] == ["dranol"] and [c["id"] for c in one["claims"]] == ["d"]


def test_of_the_drugs_that_share_a_label_the_one_asked_for_comes_first(w):
    rows = [
        say("a", "Melvex is not recommended in velkaritis.", point=OWN),
        say("b", "Zorvex is not recommended in velkaritis at all.", point=OWN),
        say("c", "Hypnols are not recommended in a plain velkaritis.", point=OWN),
    ]
    put(w, rows, dict(SUBJECTS, hypnol={"also": ["zorvex", "melvex"]}))
    assert given(ask(w, "Give zorvex")) == ["b", "c", "a"]


def test_an_abbreviation_is_found_as_it_is_written_among_many_words_alike(w):
    """Folded, ORS is the word `or`, which most claims hold."""
    rows = [say("o%03d" % i, "Rest or sleep is not needed on day %d." % i) for i in range(450)]
    rows = [dict(r, point=OWN) for r in rows]
    rows += [say("ors", "ORS is not needed on a cold day.", point="GI-01a")]
    put(w, rows)
    assert given(ask(w, "Give ORS", shipped=True)) == ["ors"]


def test_what_is_said_of_a_class_limits_a_drug_of_it_and_the_other_way(w):
    subjects = dict(SUBJECTS, dranol={"broader": ["dranide"]}, dranide={"also": ["dranides"]})
    put(w, [say("k1", "Dranides are not recommended in velkaritis.", point=OWN)], subjects)
    assert given(ask(w, "Give dranol")) == ["k1"]
    put(w, [say("k2", "Dranol is not recommended in velkaritis.", point=OWN)], subjects)
    assert given(ask(w, "Give a dranide")) == ["k2"]


def test_no_drug_limits_a_drug_and_no_test(w):
    put(w, [say("o1", "No drug is of proven benefit in velkaritis.", point=OWN)])
    assert given(ask(w, "Give dranol", shipped=True)) == ["o1"]
    demands = ("Order a dranolgram", "Order a lung ultrasound", "Measure the dranol")
    assert [one["claims"] for one in ask(w, *demands, shipped=True)["searches"]] == [[]] * 3


STOPS = """
{} should not be withdrawn before an operation.
{} should not be paused for a scan.
{} should not be held back in the old.
{} need not be held for a scan.
{} should not be suspended in velkaritis.
{} should not be reduced in the old.
{} must not be halved in velkaritis.
""".strip().split("\n")


@pytest.mark.parametrize("text", STOPS)
def test_what_says_not_to_withdraw_or_cut_a_thing_limits_stopping_it(w, text):
    put(w, [say("k", text.format("Dranol"), point=OWN)], dict(SUBJECTS, dranol={}))
    out = ask(w, "Give dranol", "Stop dranol")
    assert (given(out, 0), given(out, 1)) == ([], ["k"])


@pytest.mark.parametrize(
    "text",
    [
        "Dranol did not reduce the number of deaths.",
        "Deaths were not reduced by dranol, and dranol is not useful.",
        "Dranol should not be reduced below a trough of 3.",
        "Dranol is not held as useful in the old and is not recommended.",
    ],
)
def test_a_result_or_a_lower_limit_is_no_word_against_stopping(w, text):
    put(w, [say("k", text, point=OWN)], dict(SUBJECTS, dranol={}))
    out = ask(w, "Give dranol", "Stop dranol")
    assert (given(out, 0), given(out, 1)) == (["k"], [])


def test_no_drug_limits_what_the_list_has_as_a_treatment_and_no_test_referral_or_measure(w):
    """By the subject list, not by how a word ends: ferritin and MRCP end as a drug might."""
    rows = [
        ("o1", "RENAL-07a", "No drug has been shown to help in rhabdomyolysis."),
        ("o2", "RENAL-07a", "Rhabdomyolysis: no treatment has been shown to help."),
    ]
    none = (
        "Ferritin",
        "MRCP",
        "Daily weight",
        "Discuss with the heart team",
        "Refer to nephrology",
    )
    none += ("Mammography", "The potassium", "Contact the zorvex board", "Coronary CT angiography")
    for demand in none:
        assert found(w, demand, *rows, sub="RENAL-07a") == ({}, 0), demand
    some = ("Furosemide", "Colchicine", "Haemodialysis", "Give potassium", "Zorvex 40 mg daily")
    some += ("The treatment: zorvex", "Start zorvex")
    for demand in some:
        assert set(found(w, demand, *rows, sub="RENAL-07a")[0]) == {"o1", "o2"}, demand


def test_no_drug_limits_a_plain_word_only_when_it_is_all_the_demand_asks_for(w):
    rows = [
        ("o1", "RENAL-07a", "No drug has been shown to help in rhabdomyolysis."),
        ("o2", "RENAL-07a", "Zorvex is given by mouth."),  # the bank knows it, the list does not
    ]
    assert found(w, "Give zorvex", *rows, sub="RENAL-07a")[0]
    assert found(w, "Give zorvex and measure ferritin", *rows, sub="RENAL-07a") == ({}, 0)


def test_a_condition_filed_under_a_substance_is_not_the_substance(w):
    """Hypokalaemia stands under potassium in the list, heparin-induced thrombocytopenia under heparin."""
    rows = [
        ("low", "RENAL-07a", "Hypokalaemia is not a reason for a scan and is not useful."),
        ("hit", "RENAL-07a", "Heparin-induced thrombocytopenia is not useful to look for."),
        ("k", "RENAL-07a", "Potassium is not recommended on a warm day."),
        ("h", "RENAL-07a", "Enoxaparin is not recommended on a warm day."),
    ]
    assert set(found(w, "Give potassium", *rows, sub="RENAL-07a")[0]) == {"k"}
    assert "hit" not in found(w, "Give heparin", *rows, sub="RENAL-07a")[0]
    assert "h" in found(w, "Give heparin", *rows, sub="RENAL-07a")[0]


def test_a_second_action_of_the_line_is_no_circumstance_of_the_first(w):
    """What holds both is no nearer the case than the item's own claims on one of them."""
    subjects = dict(SUBJECTS, dranol={"broader": ["test"]}, test={})
    rows = [say("a%d" % i, "Torvin is not needed on day %d." % i, point=OWN) for i in range(3)]
    rows += [
        say("b%d" % i, "Torvin and dranol are not needed at %d in velkaritis." % i, point="ID-01a")
        for i in range(3)
    ]
    rows += [say("f%03d" % i, "Rest is good on day %d." % i, point="GI-01a") for i in range(200)]
    put(w, rows, subjects)
    out = ask(w, "Measure torvin", "Measure torvin and dranol", "Measure torvin, dranol")
    for n in range(3):
        assert given(out, n)[0] == "a0", n
        assert {"a0", "a1"} <= set(given(out, n)), n
    # said as a circumstance it still tells which use is meant
    rows = [
        say("own", "Torvin is not needed at night.", point="ID-01a"),
        say("use", "Torvin is not needed in those given dranol.", point="ID-01b"),
    ]
    put(w, rows, subjects)
    assert given(ask(w, "Measure torvin before dranol")) == ["use", "own"]


def test_where_the_topic_names_no_condition_what_is_filed_there_is_on_its_patients(w):
    """Palliative care, transfusion, fluids: 'imaging' alone is general, and is bound to the item."""
    rows = [
        ("own", "GEN-08b", "Imaging is not needed."),
        ("else", "GEN-09a", "Imaging is not needed on a cold day."),
    ]
    assert found(w, "Imaging", *rows, sub="GEN-08b") == ({"own": "own sub-topic"}, 0)
    rows = [("own", "GEN-08b", "Ultrasound is not needed.")]  # said of all of its kind
    assert found(w, "Lung ultrasound", *rows, sub="GEN-08b")[0] == {"own": "own sub-topic"}
    rows = [("own", "GEN-08a", "Treatment is not recommended.")]  # as such
    assert found(w, "Give furosemide", *rows, sub="GEN-08b") == ({"own": "own topic"}, 0)


@pytest.mark.parametrize(
    "demand, said",
    [
        ("Start hydration", "Intravenous fluids are not needed."),
        ("Start normal saline", "Parenteral fluid is not needed."),
        ("Neuroimaging", "Imaging is not needed."),
        ("Check the urine protein", "UPCR is not needed on a cold day."),
        ("Check the UPCR", "The protein-to-creatinine ratio is not needed on a cold day."),
    ],
)
def test_other_names_of_the_same_thing_are_found(w, demand, said):
    assert list(found(w, demand, ("k", "GEN-12a", said), sub="GEN-12a")[0]) == ["k"]


def test_a_name_of_two_words_leaves_no_word_of_it_over(w):
    put(w, [say("k", "Parenteral fluid is not needed.", point="GEN-12a")])
    out = ask(w, "Start parenteral fluid", sub="GEN-12a", shipped=True)["searches"][0]
    assert out["looked_for"] == ["intravenous fluid"]


def test_a_condition_the_demand_names_is_told_by_a_claims_label_too(w):
    put(w, [say("g", "Furosemide is not needed at noon.", point="ID-01a", subjects=["gout"])])
    out = ask(w, "Give furosemide for the gout", "Give furosemide", sub="CARD-12a", shipped=True)
    near = [one["claims"][0]["limits"]["near"] for one in out["searches"]]
    assert near == ["this condition", "elsewhere"]


def test_a_topic_id_under_another_domain_is_known(w):
    """The emergency topics stand under TOX: an id is known by what the topics' ids begin with."""
    put(w, twin_claims())
    out = ask(w, "EMRG-02a: measure torvin")["searches"][0]
    assert (out["subtopic"], out["demand"]) == ("EMRG-02a", "measure torvin")
    assert (
        "EMRG-99z"
        in w.run(
            "claims-search", "--work", w.path, "--demand", "EMRG-99z: measure torvin", ok=False
        ).stdout
    )
    assert ask(w, "COVID-19: measure torvin")["searches"][0]["subtopic"] == OWN


def test_what_a_general_word_is_bound_to_is_no_second_action(w):
    """`Ultrasound of X` asks for one thing, `ultrasound and X` for two."""
    rows = [
        ("liver", "RENAL-07a", "Liver ultrasound is not needed on a cold day."),
        ("duct", "RENAL-07a", "The zorvic duct is narrow."),
    ]
    assert found(w, "Ultrasound of the zorvic duct", *rows, sub="RENAL-07a") == ({}, 0)


def test_what_got_no_claim_among_several_is_said(w):
    rows = [say("t", "Torvin is not needed at night.", point=OWN)]
    put(w, rows, dict(SUBJECTS, dranol={}))
    out = ask(w, "Measure torvin and dranol", "Measure torvin", "Measure dranol")["searches"]
    assert out[0]["nothing_for"] == ["dranol"]
    assert "nothing_for" not in out[1]
    assert "nothing_for" not in out[2] and out[2]["say"]  # the plain words say it


def test_what_is_made_good_is_not_limited_by_how(w):
    """`potassium is replaced with X` tells how potassium is given; a drug that is, is given up."""
    rows = [
        ("k", "RENAL-07a", "Potassium should be replaced with a slow drip."),
        ("f", "RENAL-07a", "Furosemide should be replaced with rest."),
    ]
    assert found(w, "Give potassium", *rows, sub="RENAL-07a") == ({}, 0)
    assert list(found(w, "Give furosemide", *rows, sub="RENAL-07a")[0]) == ["f"]


def test_a_claims_subject_labels_tell_its_patients_and_not_what_it_limits(w):
    """A claim that carries the condition as a label is on it though its words do not say so; a test it
    is only labelled with is not what its `not needed` is said of."""
    text = "Torvin is not needed at night."
    rows = [
        say("plain", text, point="ID-01a"),
        say("tagged", "Torvin is not needed at noon.", point="ID-01b", subjects=["velkaritis"]),
        say("only", "Rest is not needed at noon.", point=OWN, subjects=["torvin"]),
    ]
    put(w, rows, dict(SUBJECTS, velkaritis={}))
    one = ask(w, "Measure torvin")["searches"][0]
    near = {c["id"]: c["limits"]["near"] for c in one["claims"]}
    assert near == {"tagged": "this condition", "plain": "elsewhere"}


# ---------------------------------------------------------------- none found, and no bank


def test_none_found_is_never_said_as_nothing_against_it(w):
    put(w, [say("p1", "Bolts hold.", point=OWN), twin_claims()[0]])
    one = ask(w, "measure torvin")["searches"][0]
    assert one["claims"] == [] and one["found"] == 0
    assert "in such a patient" in one["say"]
    assert "can miss one" in one["say"] and "may lack it" in one["say"]
    assert "no support for the demand" in one["say"]
    assert one["say"].endswith("does not say that nothing speaks against it")
    assert "part of the bank" not in one["say"] and "web" not in one["say"]


def test_no_bank_an_empty_one_and_a_part_of_one_each_say_so_and_nothing_stops(w):
    w.write("subjects.json", json.dumps({"v": 1, "subjects": SUBJECTS}))
    out = ask(w, "measure torvin")
    assert out["ok"] is True and out["bank"] is None and "searches" not in out
    assert "not looked for" in out["say"] and "no support" in out["say"]
    assert REPOSITORY in out["run"]  # the line that brings it
    put(w, [])
    out = ask(w, "measure torvin")
    assert out["ok"] is True and out["bank"]["claims"] == 0
    assert "empty" in out["searches"][0]["say"] and "no support" in out["searches"][0]["say"]
    put(w, [say("p1", "Bolts hold.")], parts=[2, 5])
    out = ask(w, "measure torvin")
    assert "2 of 5" in out["bank"]["note"]
    assert "only part of the bank" in out["searches"][0]["say"].lower()


def test_a_bank_on_the_page_is_searched_and_an_empty_one_says_so(tmp_path):
    w = learner(tmp_path)
    argv = ["claims-search", "--work", w.path, "--subtopic", "CARD-01a", "--demand", "torvin"]
    out = json.loads(w.run(*argv).stdout)
    assert out["ok"] is True and out["bank"] is None and "not looked for" in out["say"]
    bank_file(w, "GI-02a", [say("p2", "Torvin is not recommended.", point="GI-02a")])
    out = json.loads(w.run(*argv).stdout)
    assert given(out) == ["p2"]


def test_the_engines_own_callers_get_the_same_with_and_without_a_bank(w, monkeypatch):
    """The grading form and the checker's list (#938, #940) ask in one call, of one index."""
    put(w, twin_claims())
    built = []
    build = cme.build_claims_index
    monkeypatch.setitem(
        cme.BankIndex.__init__.__globals__,
        "build_claims_index",
        lambda *a: built.append(a) or build(*a),
    )
    demands = [("measure torvin", OWN), ("repeat torvin", TOPIC), ("give rest", None)]
    with in_a_repository(w):
        info = w.read_json("work.json")
        st, _ = cme.current_ledger(w.path, info)
        day = cme.parse_date("2026-11-28")
        got = [cme.limiting_claims(w.path, info, st, demands, day) for _ in range(2)]
        assert got[0] == got[1] and len(built) == 1
        first, second, third = got[0]["demands"]
        assert {c["id"] for c in first["claims"]} == {NOT_NEEDED, NOT_FOLLOWED}
        assert {c["id"] for c in second["claims"]} == {NOT_NEEDED, NOT_FOLLOWED}
        assert third["claims"] == [] and third["say"] and got[0]["bank"]["claims"] == 3
        os.remove(cme.claims_bundle_path(w.path))
        none = cme.limiting_claims(w.path, info, st, demands, day)
    assert none["bank"] is None and "not looked for" in none["say"] and none["run"]


# ---------------------------------------------------------------- the same on every computer


def test_an_index_whose_marks_are_not_one_a_claim_is_built_again(w):
    put(w, twin_claims())
    want = given(ask(w, DEMANDS[0]))
    db = cme.sqlite3.connect(cme.claims_index_path(cme.claims_bundle_path(w.path)))
    db.execute("UPDATE meta SET value = x'03' WHERE key = 'limits'")
    db.commit()
    db.close()
    assert given(ask(w, DEMANDS[0])) == want


def test_the_same_bank_and_demand_give_the_same_claims_in_the_same_order(w):
    rows = [say("k%02d" % i, "Torvin is not needed on day %d." % i, point=OWN) for i in range(30)]
    rows += [say("m%02d" % i, "Dranol is not needed on day %d." % i, point=OWN) for i in range(30)]
    subjects = dict(SUBJECTS, dranol={})
    put(w, rows, subjects)
    first = ask(w, "measure torvin and give dranol", "repeat torvin")
    argv = ["claims-search", "--work", w.path, "--subjects", w.p("subjects.json")]
    argv += ["--subtopic", OWN, "--demand", "measure torvin and give dranol"]
    argv += ["--demand", "repeat torvin"]
    for seed in ("1", "2"):
        with in_a_repository(w):
            r = subprocess.run(
                [sys.executable, CME] + argv,
                env=dict(os.environ, PYTHONHASHSEED=seed),
                capture_output=True,
                text=True,
            )
        assert json.loads(r.stdout) == first, r.stderr
    put(w, list(reversed(rows)), subjects)
    assert given(ask(w, "measure torvin and give dranol")) == given(first)


# ---------------------------------------------------------------- the author's search, sealed


def test_with_an_item_the_search_is_kept_sealed_beside_the_plan(w):
    claims(w)
    claims(w, "--fetched")
    put(w, twin_claims())
    out = ask(w, DEMANDS[0], "say hello", item=w.case_item(), finds=["torvin"])
    assert all("source_line" not in c for c in out["searches"][1]["claims"])
    found = w.read_json("next", "claims_found.json")
    assert {c["id"] for c in found["items"][0]["claims"]} == {LISTED, NOT_NEEDED, NOT_FOLLOWED}
    assert [s["find"] for s in found["searches"]] == ["torvin"]
    assert [(s["demand"], s["subtopic"], s["found"]) for s in found["demands"]] == [
        (DEMANDS[0], OWN, 2),
        ("say hello", OWN, 0),
    ]
    info = w.read_json("work.json")
    st, _ = cme.current_ledger(w.path, info)
    assert cme.claims_found_ok(st, info, w.p("next"))
    found["demands"][0]["found"] = 0  # not as the engine wrote it
    write(w.p("next"), "claims_found.json", json.dumps(found))
    assert not cme.claims_found_ok(st, info, w.p("next"))
    assert not os.path.exists(w.p("claims_searches.jsonl"))


def twin_round(tmp_path, *demands):
    """The twin's round prepared claims first, its kit citing a claim that a demand's search found."""
    w = twin(tmp_path)
    folder = w.p("next")
    claims(w)
    claims(w, "--fetched")
    put(w, twin_claims())
    ask(w, DEMANDS[1], *demands, item=w.case_item(), shipped=True)
    w.draft()
    cited_round(folder)
    kit = read(folder, "kit_case.md")
    write(folder, "kit_case.md", kit.replace("[cc1]", "[cc1, %s]" % NOT_FOLLOWED, 1))
    checks(folder)
    listed = [json.loads(x)["id"] for x in read(folder, "claims_to_check_case.jsonl").splitlines()]
    assert NOT_NEEDED not in listed  # found, not cited
    if NOT_FOLLOWED in listed:  # drawn to be read again, as any claim of the bank may be
        with open(os.path.join(folder, "claims_verdicts_case.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"id": NOT_FOLLOWED, "verdict": "confirmed"}) + "\n")
    r, out = w.finish()
    assert out["stashed"] is True, out
    return w, r.stdout, out, NOT_FOLLOWED in listed


def test_a_claim_found_this_way_and_cited_is_checked_like_any_other(tmp_path):
    w, said, out, drawn = twin_round(tmp_path, "give a warm bath")
    assert out["checks"]["bank_claims"]["cited"] == out["checks"]["bank_claims"]["elsewhere"] == 1
    assert out["checks"]["bank_claims"]["confirmed"] == int(drawn)
    files = cme.unpack(w.read_json("publish", "data", "prepared.json")["payload"])["files"]
    assert NOT_FOLLOWED in files["evidence_case.md"] and NOT_NEEDED not in json.dumps(files)
    # sealed until the save
    started = json.dumps(new_session(w))
    for text in (said, started):
        assert "torvin" not in text.lower() and "warm bath" not in text
    _, out = save(w)
    assert session(w, out)["claims_used"] == {
        "other_branches": 1,
        "side_searches": [],
        "demands": [{"demand": DEMANDS[1], "found": 2}, {"demand": "give a warm bath", "found": 0}],
    }


def test_a_case_set_aside_keeps_its_demands_sealed(tmp_path):
    w, _, _, _ = twin_round(tmp_path, "give a warm bath")
    new_session(w)
    r, out = save(w, parts=("questions",))
    published = "".join(read(*os.path.split(f["path"])) for f in out["files"])
    assert "warm bath" not in r.stdout + published and "torvin" not in published


def test_a_demand_that_nothing_limits_is_no_subject_the_bank_lacks(tmp_path):
    """Of the author's searches and of the examiner's (#805): `furosemide` is on the shipped list."""
    w, _, _, _ = twin_round(tmp_path, "give furosemide")
    new_session(w)
    put(w, twin_claims())
    ask(w, "give furosemide", DEMANDS[0], shipped=True)
    _, out = save(w)
    used = session(w, out)["claims_used"]
    assert [d["found"] for d in used["demands"]] == [2, 0]
    live = used["live"]
    assert live["searches"] == [] and live["ms"] >= 0 and live["used"] == []
    assert [(d["demand"], d["subtopic"], len(d["ids"])) for d in live["demands"]] == [
        ("give furosemide", OWN, 0),
        (DEMANDS[0], OWN, 2),
    ]
    ledger = w.read_json("publish", "data", "state.json")
    assert "claims_wanted" not in ledger


def test_a_claim_found_while_grading_can_be_noted_as_used(w):
    put(w, twin_claims())
    line = {c["id"]: c for c in ask(w, DEMANDS[0])["searches"][0]["claims"]}[NOT_NEEDED]
    argv = ["claims-search", "--work", w.path, "--used", NOT_NEEDED, "why it lost no mark"]
    out = json.loads(w.run(*argv).stdout)
    assert out["used"] == [{"id": NOT_NEEDED, "source_line": line["source_line"]}]
    argv += ["--demand", "measure torvin"]
    assert "goes alone" in json.loads(w.run(*argv, ok=False).stdout)["error"]
