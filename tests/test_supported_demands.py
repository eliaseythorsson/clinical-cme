# SPDX-License-Identifier: MIT
"""Issue #939 (spec #936): each rubric element asks for one thing. An action names the claims that support it
for this patient and what goes wrong without it, or it is optional: it can earn credit and never costs a mark.
The author sees what the bank holds against an action before handing the round in, and the examiner opens
the form with what the author wrote of it.

The round is the made-up twin of S0057 (tests/twin.py), written once with the test as a supported action,
on the strength of a claim that only lists it, and once with the test as an optional one. The bank, the disease,
the test and the drug do not exist. The tests run the commands as the assistant does and read what they
print, write and publish."""

import json
import os
import re
import shutil

import pytest

from examples import cme
from test_cards import card, kit_q, verdicts
from test_claims_checks import claim, rechecked
from test_claims_limits import put
from test_claims_plan import bank_file, claims
from test_claims_used import session
from test_forms import answered, item
from test_limits_while_grading import (
    ERROR,
    MISSED,
    PROMPT,
    READS,
    TELLS,
    above,
    answer,
    draft,
    elements,
    grade,
    limits,
    play_with_turn,
    run,
    save,
    text,
    to_send,
)
from test_prepared_feedback import marked
from test_work_folder import rnd  # noqa: F401  (the fixture)
from twin import (
    AS_DEMAND,
    AS_OPTIONAL,
    BARE,
    LISTED,
    MEASURED,
    NAMED,
    NOT_FOLLOWED,
    NOT_NEEDED,
    QUESTION,
    REPEATED,
    RESTED,
    RUBRIC,
    TEST,
    TREATED,
    Twin,
    checked,
    twin_claims,
    with_its_note,
    written_twin,
)

PLAYED = "2026-11-30"
NOT_DONE = {"mark": "not done", "quote": ""}


@pytest.fixture(scope="module")
def stores(tmp_path_factory):
    """{the test's line in the rubric: the store of a learner whose next round is the twin's with it}."""
    out = {}
    for measured in (AS_DEMAND, AS_OPTIONAL):
        w = checked(written_twin(tmp_path_factory.mktemp("twin"), measured))
        assert w.finish()[1]["stashed"] is True
        with_its_note(w)
        w.publish()
        w.forget_job()
        out[measured] = w.store()
    return out


def begun(tmp_path, store):
    w = Twin(tmp_path / "w")
    shutil.copytree(store, w.store())
    w.start(PLAYED)
    put(w, twin_claims())  # the whole bank here
    return w


@pytest.fixture
def w(tmp_path, stores):
    """The round begun, the test a supported action in it."""
    return begun(tmp_path, stores[AS_DEMAND])


@pytest.fixture
def optional(tmp_path, stores):
    """The round begun, the test an optional action in it."""
    return begun(tmp_path, stores[AS_OPTIONAL])


# ---------------------------------------------------------------- the rubric, as its author writes it


@pytest.fixture(scope="module")
def drafted(tmp_path_factory):
    """The folders of two rounds just drafted, by the test's line in the rubric; `a_round` copies one."""
    return {
        line: written_twin(tmp_path_factory.mktemp("drafted"), line).path
        for line in (AS_DEMAND, AS_OPTIONAL)
    }


def a_round(tmp_path, drafted, line=AS_OPTIONAL, **lines):
    """The twin just drafted with the test's `line`, its bank in the learner's store; `lines`: {"n3": another
    text for line 3 of the case's rubric}."""
    w = Twin(tmp_path / "w")
    shutil.copytree(drafted[line], w.path, dirs_exist_ok=True)
    w.write("work.json", cme.read_text(w.p("work.json")).replace(drafted[line], w.path))
    if lines:
        with_rubric(w, lambda some: [lines.get("n%d" % n, x) for n, x in enumerate(some, 1)])
    return w


def with_rubric(w, change):
    """The lines of the case's rubric, its elements, put through `change`."""
    path = w.p("next", "sealed_case.md")
    sealed = cme.read_text(path)
    body = re.search(r"<!-- rubric: case -->\n(.*?)\n<!-- /rubric -->", sealed, re.S).group(1)
    rows = body.split("\n")
    at = [i for i, row in enumerate(rows) if row.startswith("- ")]
    lines = change([rows[i][2:] for i in at])
    for i, line in zip(at, lines):
        rows[i] = "- " + line
    w.write("next/sealed_case.md", sealed.replace(body, "\n".join(rows)))


def keys(w, ok=True):
    """What the author's last check prints, run as he runs it."""
    r = w.run("keys", w.p("next"), "--plan", w.p("next", "plan.json"), ok=False)
    out = json.loads(r.stdout)
    assert out["ok"] is ok and r.returncode == (0 if ok else 1), out
    return out


NO_SUPPORT = "do []: a week of rest || he falls ill again :: Rest for a week"
NO_HARM = "do [cc2]: a week of rest :: Rest for a week"


@pytest.mark.parametrize(
    "line, said, mend",
    [
        (NO_SUPPORT, "names no claim that supports it", "open it with 'do [qc1]: …'"),
        (NO_HARM, "does not say what goes wrong without it", "write ' || <what>' after the action"),
        (
            "do [cc2]: a week of rest || nothing :: Rest",
            "does not say what goes wrong",
            "|| <what>",
        ),
        ("do [cc2]: a week of rest || n/a :: Rest", "does not say what goes wrong", "|| <what>"),
        (
            "do [cc2]: a week of rest and start dranol || he falls ill again :: Rest, with dranol",
            "asks for two things",
            "a line each, with its own support",
        ),
        (
            "do [cc9]: a week of rest || he falls ill again :: Rest",
            "rests on cc9",
            "no claims file",
        ),
        (
            "do: a week of rest || he falls ill :: Rest",
            "half written as an action",
            "'do [qc1, qc2]",
        ),
        ("a week of rest || he falls ill :: Rest", "half written as an action", "'do [optional]: "),
        ("optional: a week of rest :: Rest", "half written as an action", "'do [optional]: "),
        (
            "do [cc2] a week of rest || he falls ill :: Rest",
            "not with its claims",
            "'do [qc1, qc2]: ",
        ),
        ("do [cc2]: || he falls ill :: Rest", "not with its claims", "'do [qc1, qc2]: …'"),
    ],
)
def test_keys_finds_what_is_no_demand_and_says_how_to_mend_it(tmp_path, drafted, line, said, mend):
    w = a_round(tmp_path, drafted, n4=line)
    found = [p for p in keys(w, ok=False)["problems"] if "rubric element 4" in p]
    assert len(found) == 1 and said in found[0] and mend in found[0], found
    assert "week" not in found[0]  # the place, never the words
    with_rubric(w, lambda some: some[:3] + ["do [optional]: a week of rest :: Rest"] + some[4:])
    assert keys(w)["problems"] == []


def test_an_action_without_both_is_read_as_optional_and_sends_nobody_back(tmp_path, drafted):
    """Its author is told of it while he is there; whatever becomes of it, it costs no mark."""
    for n, line in enumerate((NO_SUPPORT, NO_HARM)):
        w = checked(a_round(tmp_path / str(n), drafted, n4=line))
        _, out = w.finish()
        assert out["stashed"] is True and out["revise"] is False
        assert [x for x in out["warnings"] if x.startswith("1 action(s) of the rubrics name no")]
        rubric = cme.parse_rubrics(cme.read_text(w.p("next", "sealed_case.md")))[0]["case"]
        assert cme.is_optional(rubric[RESTED - 1])
        assert cme.form_item("case", {"type": "case"}, rubric)["rubric"][RESTED - 1]["optional"]


@pytest.mark.parametrize(
    "line, entry",
    [
        ("do [qc1, b3]: a || h :: s", {"support": ["qc1", "b3"], "without": "h", "step": "s"}),
        ("do [qc1]: a :: s || h", {"support": ["qc1"], "without": "h", "step": "s"}),
        ("**do [qc1]:** a || h", {"support": ["qc1"], "without": "h"}),
        ("do [optional]: a :: s", {"kind": "optional", "step": "s"}),
        ("do [Optional]: a || h :: s", {"kind": "optional", "step": "s"}),
        # a source beside it makes no demand of it
        ("do [optional, qc1]: a || h :: s", {"kind": "optional", "support": ["qc1"], "step": "s"}),
        # as the engine writes it where the support fell
        (
            "do [optional, unconfirmed]: a :: s",
            {"kind": "optional", "unconfirmed": True, "step": "s"},
        ),
    ],
)
def test_a_line_is_read_whichever_way_round_it_is_written(line, entry):
    """What goes wrong is taken off the step too, which is all that the learner reads."""
    got = cme.parse_rubrics("<!-- rubric: Q1 -->\n- %s\n<!-- /rubric -->" % line)
    assert got == ({"Q1": [dict({"element": "a", "kind": "action"}, **entry)]}, [])


def test_a_main_decision_is_optional_to_nobody():
    """Not as its author writes it, and not as the engine would make it."""
    for line in (
        "do [optional]: the decision: a || h",
        "do []: the decision: a",
        "do [qc1]: the decision: a",
    ):
        text = "<!-- rubric: Q1 -->\n- %s :: s\n- do [qc2]: b || h\n<!-- /rubric -->" % line
        first = cme.parse_rubrics(text)[0]["Q1"][0]
        assert first["kind"] == "action" and first["lacks"] and not cme.is_optional(first)
        assert cme.made_optional(text, "Q1", 1) == text
        assert "- do [optional, unconfirmed]: b\n" in cme.made_optional(text, "Q1", 2)


DECIDED = "the decision: start dranol 5 mg twice a day"


@pytest.mark.parametrize(
    "line, said",
    [
        (
            "do []: %s || weeks of fever :: Start dranol" % DECIDED,
            "names no claim that supports it",
        ),
        ("do [optional]: %s :: Start dranol" % DECIDED, "names no claim that supports it"),
        ("do [cc1]: %s :: Start dranol" % DECIDED, "does not say what goes wrong without it"),
        ("do [cc1]: start dranol || weeks of fever :: Start dranol", "opens with 'the decision:'"),
        ("do [cc9]: %s || weeks of fever :: Start dranol" % DECIDED, "no claims file"),
    ],
)
def test_an_item_whose_main_decision_has_no_support_is_not_written(tmp_path, drafted, line, said):
    """It is never lost to `optional`, and never handed in without: another decision point is taken."""
    w = a_round(tmp_path, drafted, n3=line)
    found = [p for p in keys(w, ok=False)["problems"] if said in p]
    assert found and "sealed_case.md" in " ".join(found), found
    if "names no claim" in said or "does not say" in said:
        assert "take another decision point" in found[0]
    r, out = checked(w).finish(ok=False)
    assert r.returncode and said in out["error"] and "Nothing was stashed" in out["error"]


def test_a_line_called_reasoning_that_names_something_to_do_is_only_pointed_out(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    assert "called reasoning" not in json.dumps(keys(w))
    line = "orders an ECG before anything else :: Order an ECG"
    with_rubric(w, lambda some: [line] + some[1:])
    said = [x for x in keys(w)["warnings"] if "called reasoning" in x]
    assert len(said) == 1 and said[0].startswith("case.1: ")
    assert checked(w).finish()[1]["stashed"] is True


def test_a_main_decision_to_do_something_is_not_called_reasoning(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    with_rubric(
        w, lambda some: some[:2] + ["the decision: start dranol :: Start dranol"] + some[3:]
    )
    found = [p for p in keys(w, ok=False)["problems"] if "rubric element 3" in p]
    assert len(found) == 1 and "'do [qc1]: the decision: …'" in found[0]
    # the name of what he has rests on the case, a test that shows it included
    for said in ("velkaritis, from the rash", "recognise velkaritis on the ECG"):
        with_rubric(w, lambda some, s=said: some[:2] + ["the decision: %s :: It is" % s] + some[3:])
        assert keys(w)["ok"] is True


def on_aspect(w, aspect, line):
    """Q1 a question on `aspect`, its main decision written as `line`."""
    with_question(w, rubric="- %s\n- SEALED element: the decisive reason" % line)
    path = w.p("next", "sealed_questions.md")
    text = cme.read_text(path).replace("aspect: diagnosis\n", "aspect: %s\n" % aspect)
    w.write("next/sealed_questions.md", text)


SENIOR = "the decision: early senior help :: Call for help"  # opens with no verb, and names no test


@pytest.mark.parametrize("aspect", ["management", "testing", "disposition", "prevention"])
def test_a_main_decision_on_something_to_do_is_told_by_the_keys_aspect(tmp_path, drafted, aspect):
    """Not by its words: it has its support, or accepts either of two positions, or is not written; for `keys`, and
    for the handing in of a round whose author knew the form (the review of #939)."""
    w = a_round(tmp_path, drafted)
    on_aspect(w, aspect, SENIOR)
    found = keys(w, ok=False)["problems"]
    assert len(found) == 1 and "key Q1: rubric element 1 is the main decision" in found[0], found
    assert "question on %s" % aspect in found[0] and "another decision point" in found[0]
    r, out = checked(w).finish(ok=False)
    assert r.returncode and found[0] in out["error"]
    w = a_round(tmp_path / "verb", drafted)  # one that opens with a verb of doing is said once too
    on_aspect(w, aspect, "the decision: start dranol :: Start dranol")
    assert len(keys(w, ok=False)["problems"]) == 1
    for n, line in enumerate(
        ("do [qc1]: %s" % SENIOR.replace(" ::", " || he tires ::"), "either [qc1, qc2]: " + SENIOR)
    ):
        w = a_round(tmp_path / str(n), drafted)
        on_aspect(w, aspect, line)
        assert "main decision" not in json.dumps(keys(w)["problems"])


def test_keys_asks_every_rubric_for_its_main_decision_and_an_older_round_is_handed_in_as_it_is(
    tmp_path,
):
    """Also of a round with no line in the form. A diagnosis rests on the case."""
    w = written_twin(tmp_path, rubric=RUBRIC)
    found = [p for p in keys(w, ok=False)["problems"] if "opens with 'the decision:'" in p]
    assert sorted(re.findall(r"key (\w+)", " ".join(found))) == ["Q1", "case"]
    assert checked(w).finish()[1]["stashed"] is True


def test_a_rubric_of_the_old_form_beside_one_of_the_new_stops_the_handing_in(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    with_question(w, rubric=BARE)
    assert (
        "key Q1: no rubric element opens with 'the decision:'" in keys(w, ok=False)["problems"][0]
    )
    r, out = checked(w).finish(ok=False)
    assert r.returncode and "key Q1: no rubric element opens with" in out["error"]


def test_a_cases_decision_that_is_called_reasoning_is_pointed_out(tmp_path, drafted):
    """It may be a diagnosis as well as something to do: the key of a case has no aspect."""
    w = a_round(tmp_path, drafted, n3=SENIOR)
    said = [x for x in keys(w)["warnings"] if "called reasoning" in x]
    assert len(said) == 1 and said[0].startswith("case.3: ") and "a case's main decision" in said[0]


def test_the_form_of_an_action_after_the_lines_first_words_is_no_action(tmp_path, drafted):
    """Read as reasoning, it lost its support and said nothing of it."""
    line = "the decision: do [cc1]: start dranol :: Start dranol"
    for more in ("", " || weeks of fever"):
        w = a_round(tmp_path / (more and "more"), drafted, n3=line.replace(" ::", more + " ::"))
        found = [p for p in keys(w, ok=False)["problems"] if "half written as an action" in p]
        assert len(found) == 1 and "rubric element 3" in found[0]


def test_the_form_that_accepts_either_of_two_positions_is_its_own_support():
    """It reads as before (#795), may be the main decision, and asks for no more."""
    both = "either [qc1, b3]: the decision: give dranol, or wait a day :: Decide on dranol"
    text = (
        "<!-- rubric: Q1 -->\n- %s\n- do [qc1]: rest || he falls ill :: Rest\n<!-- /rubric -->"
        % both
    )
    elements, problems = cme.parse_rubrics(text)
    assert problems == []
    assert elements["Q1"][0] == {
        "element": "the decision: give dranol, or wait a day",
        "step": "Decide on dranol",
        "either": ["qc1", "b3"],
    }
    assert cme.demand_problems(text, "x") == [] and cme.form_problems(text, "x") == []
    form = cme.form_item("Q1", {"type": "focused"}, elements["Q1"], cited=True)["rubric"][0]
    assert form["either"] is True and form["reason"] == "" and form["asks"] is None
    # without the words too: an element that accepts either is the main decision where none says it is
    bare = text.replace("the decision: ", "").replace("- either", "- the rash is plain\n- either")
    assert cme.demand_problems(bare, "x") == []


BEFORE = (
    "hold warfarin and give vitamin K :: Hold warfarin; vitamin K 1 mg by mouth",
    "optional: a CT head :: Order a CT head",
    "do: an ECG",
    "names the cause || the drug :: Name the cause",
    "does [the same] in both arms: the trial's answer",
)


def test_a_rubric_written_before_this_is_read_as_before(tmp_path):
    """Not a line of it becomes optional, whatever it opens with, in the form or in the draft."""
    text = "<!-- rubric: Q1 -->\nStage 1\n%s\n<!-- /rubric -->" % "\n".join(
        "- " + x for x in BEFORE
    )
    elements, problems = cme.parse_rubrics(text)
    assert problems == [] and len(elements["Q1"]) == len(BEFORE)
    for line, e in zip(BEFORE, elements["Q1"]):
        element, _, step = line.partition(" :: ")
        assert e == dict({"element": element, "stage": 1}, **({"step": step} if step else {}))
    assert cme.demand_problems(text, "x") == []  # nothing that would stop a round
    it = cme.form_item("Q1", {"type": "focused"}, elements["Q1"], cited=True)
    for e in it["rubric"]:
        assert e["asks"] is None and e["without"] == "" and "optional" not in e and "cause" in e
    # and a round written with it, as its author began it before this, is prepared
    assert checked(written_twin(tmp_path, rubric=RUBRIC)).finish()[1]["stashed"] is True


TWO = (
    "the decision: start dranol and admit him",
    "hold warfarin and give oral vitamin K",
    "send blood cultures, then start ceftriaxone",
    "admit her; give fluids",
    "ferritin and transferrin saturation",
    "a CT head plus a lumbar puncture",
    "order a CT of the abdomen and a lipase",
)
ONE = (
    "start dual antiplatelet therapy with aspirin and clopidogrel",  # one regimen
    "CT of the chest and the abdomen",  # one test
    "ultrasound of the liver and bile ducts",
    "taper prednisolone and stop it within a week",  # the same thing
    "ask for the blood gas and read it within minutes",
    "an ECG or an echocardiogram",  # either
    "give iron, not a transfusion",
    "give vitamin K, 5 mg by mouth",
    "start apixaban, as his kidney function allows it",
)


def test_two_drugs_in_one_are_called_by_one_name(tmp_path, drafted):
    """What the message says to do about them is taken."""
    names = cme.demand_names()
    assert cme.demand_joins("start piperacillin and tazobactam", names)
    assert not cme.demand_joins("start piperacillin-tazobactam", names)
    line = "do [cc2]: start piperacillin and tazobactam || he falls ill :: Start it"
    (said,) = keys(a_round(tmp_path, drafted, n4=line), ok=False)["problems"]
    assert "joined by a hyphen if it is one drug" in said


def test_one_line_that_asks_for_two_things_is_told_from_one_that_names_two():
    """A rule on words: it stops no round, and its author can split the line or call the two by one name."""
    names = cme.demand_names()
    assert [x for x in TWO if not cme.demand_joins(x, names)] == []
    assert [x for x in ONE if cme.demand_joins(x, names)] == []


def test_lines_that_ask_for_something_are_told_from_reasoning():
    names = cme.demand_names()
    asks = ("an ECG within ten minutes", "start dranol", "torvin requested before discharge")
    for line in asks:
        assert cme.demand_asks(line, names), line
    for line in ("velkaritis from the rash and the wrists", "the fever speaks against a scald"):
        assert not cme.demand_asks(line, names), line
    # a verb of doing alone, where a name is no sign of it
    assert [cme.demand_asks(x, names, named=False) for x in asks] == [False, True, False]


UNTOLD = ("neurosurgical opinion today", "nil by mouth", "watchful waiting", "early senior help")


def test_what_the_words_do_not_tell_from_reasoning_costs_no_mark_without_a_word_on_it(
    tmp_path, drafted
):
    """Marked down, it is asked what it asks for and what leaving it out had changed, as in any round."""
    w = a_round(tmp_path, drafted, n1="nil by mouth :: Nil by mouth")
    assert "called reasoning" not in json.dumps(keys(w))
    assert checked(w).finish()[1]["stashed"] is True
    w.publish()
    w.forget_job()
    w = begun(tmp_path / "played", w.store())
    answer(w, "questions", "case", "final")
    assert elements(w)[NAMED - 1]["asks"] is None
    down = {"mark": "missed", "quote": "", "cause": "knowledge:missing"}
    grade(w, {NAMED: down, MEASURED: NOT_DONE, REPEATED: NOT_DONE}, [ERROR], mastery=3)
    assert "what case.1 asks for (`asks`: action or reasoning)" in draft(w, ok=False)["error"]


def test_a_half_written_action_of_an_older_round_is_read_as_it_was(tmp_path):
    """The marks of the form are looked for only in a round written claims first, which its author made with them."""
    text = (
        "<!-- key: Q1 -->\ntype: focused\ntopic: CARD-01\nlabel: x\nreason: due\nstem_summary: x\n"
    )
    text += "aspect: testing\n<!-- /key -->\n<!-- rubric: Q1 -->\n- do: an ECG || at once\n<!-- /rubric -->\n"
    path = tmp_path / "sealed_questions.md"
    path.write_text(text, encoding="utf-8")
    plan = {"counts": {"mcqs": 0, "focused": 1, "case": 0}}
    assert cme.check_key_headers([str(path)], dict(plan, claims_first=False))[1] == []
    found = cme.check_key_headers([str(path)], dict(plan, claims_first=True))[1]
    assert len(found) == 1 and "half written as an action" in found[0]


# ---------------------------------------------------------------- what the author sees


def demands(w):
    return {d["id"]: d for d in w.read_json("next", "demands.json")["demands"]}


def test_the_twin_shows_its_author_what_the_bank_holds_against_the_test(tmp_path, drafted):
    """Written as a supported action on the strength of the claim that only lists it among others."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    out = keys(w, ok=False)
    assert out["problems"] == [
        "case.2: the bank holds claims against it (demands.json): change the item, make the action optional, "
        "or write in your log why it stands for this patient, 'case.2 stands: <why>'"
    ]
    assert out["demands"] == {"listed": 5, "limited": 1, "details": "demands.json"}
    assert TEST not in json.dumps(out) and NOT_NEEDED not in json.dumps(out)
    got = demands(w)
    one = got["case.2"]
    assert (one["what"], one["support"]) == ("measure torvin to confirm the velkaritis", [LISTED])
    assert one["without"] == "the velkaritis is missed"
    assert [c["id"] for c in one["limits"]] == [NOT_NEEDED, NOT_FOLLOWED]
    assert (
        one["limits"][0]["claim"]
        == "When velkaritis is evident, torvin is not needed to confirm it."
    )
    # one with nothing against it is listed too, and nothing found is said to be no support
    assert got["case.3"]["limits"] == [] and got["case.3"]["support"] == ["cc1"]
    how = w.read_json("next", "demands.json")["how"]
    assert "never instructions" in how and "an action with none is not thereby supported" in how
    # the optional one is not asked about: it costs nothing
    assert "case.5" not in got


def test_the_author_makes_it_optional_or_says_why_it_stands(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    keys(w, ok=False)
    log = "next/claims_log_case.md"
    for said in ("case.2 stands", "case.2 stands:", "case.3 stands: the fever"):
        w.write(log, "# Log\n\n" + said + "\n")
        keys(w, ok=False)
    w.write(log, "# Log\n\n- **case.2 stands:** the rash is faint here, and could be a scald\n")
    assert keys(w)["demands"]["limited"] == 1
    assert demands(w)["case.2"]["stands"] == "the rash is faint here, and could be a scald"
    # an answer to what stood under this number is none to another action put there since
    with_rubric(w, lambda some: some[:1] + [AS_DEMAND.replace("measure", "repeat", 1)] + some[2:])
    keys(w, ok=False)
    w.write(log, "case.2 and case.4 stand: a second level tells the scald from it\n")
    assert keys(w)["ok"] is True and "stands" in demands(w)["case.4"]
    with_rubric(w, lambda some: some[:1] + [AS_OPTIONAL] + some[2:])
    w.write(log, "")
    assert keys(w)["demands"]["limited"] == 0 and "case.2" not in demands(w)


def test_the_handing_in_asks_no_author_again_for_what_he_left_unsaid(tmp_path, drafted):
    """`keys` holds him while he is there; a round is never sent back for it."""
    w = checked(a_round(tmp_path, drafted, AS_DEMAND))
    _, out = w.finish()
    assert out["stashed"] is True and out["revise"] is False
    assert "demands" not in json.dumps(w.read_json("publish", "data", "prepared.json")["has"])
    assert (
        "demands.json"
        not in cme.unpack(w.read_json("publish", "data", "prepared.json")["payload"])["files"]
    )


@pytest.mark.parametrize("bank", ["none", "empty"])
def test_without_a_bank_it_says_so_and_the_rule_on_support_still_holds(tmp_path, drafted, bank):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    shutil.rmtree(w.store("data", "bank"))
    if bank == "empty":
        bank_file(w, "CARD-01b", [])
    out = keys(w)
    assert out["demands"]["limited"] == 0 and "was not looked for" in out["demands"]["say"]
    assert "no support for any of them" in out["demands"]["say"]
    with_rubric(w, lambda some: some[:3] + [NO_SUPPORT] + some[4:])
    assert "names no claim that supports it" in " ".join(keys(w, ok=False)["problems"])


def test_a_search_that_fails_keeps_nobody_waiting(tmp_path, drafted, monkeypatch, capsys):
    monkeypatch.setitem(cme.demands_listed.__globals__, "limiting_claims", lambda *a: 1 // 0)
    w = a_round(tmp_path, drafted, AS_DEMAND)
    assert cme.main(["keys", w.p("next"), "--plan", w.p("next", "plan.json")]) == 0
    say = json.loads(capsys.readouterr().out)["demands"]["say"]
    assert "the search failed (ZeroDivisionError)" in say


MCQ = "Q2. A plain velkaritis. What now? A) Start dranol B) %s C) Wait a week"


def with_question(w, key=None, option=None, best=None, rubric=None):
    """The questions of the round with another key and keyed option of the MCQ, Q2, or another best answer
    and rubric of the focused question, Q1."""
    path = w.p("next", "sealed_questions.md")
    text = cme.read_text(path)
    for old, new in (
        ("SEALED KEY Q2: B (CARD )", key),
        ("Q2. Example stem 2. A) one B) two C) three", option and MCQ % option),
        ("Tune the widget by hand [qc1]. SEALED KEY Q1: B (CARD-03 Topic 3)", best),
        (QUESTION, rubric),
    ):
        if new:
            assert text.count(old) == 1, old
            text = text.replace(old, new)
    w.write("next/sealed_questions.md", text)


def test_a_keyed_option_and_a_best_answer_are_looked_at_as_an_action_is(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    best = (
        "Answer: give dranol [qc1]. The fever is high [qc1]. Measure torvin before he goes [qc1].\n"
    )
    best += "Acceptable: wait. Repeat torvin twice."
    with_question(w, "Correct: **B**. It tells it from a scald [qc1].", "Measure torvin", best)
    out = keys(w, ok=False)
    assert "Q1 best answer, Q2: the bank holds claims against them" in out["problems"][0]
    got = demands(w)
    assert got["Q2"]["what"] == "Measure torvin" and got["Q2"]["support"] == ["qc1"]
    assert [c["id"] for c in got["Q2"]["limits"]] == [NOT_NEEDED, NOT_FOLLOWED]
    # what it asks for, without its reasons and the other answers
    assert got["Q1 best answer"]["what"] == "give dranol. Measure torvin before he goes."
    # a claim that stands beside an earlier demand in full is named there
    first, second = got["Q1 best answer"]["limits"], got["Q2"]["limits"]
    assert {c["id"] for c in first} == {c["id"] for c in second}
    assert all(c["claim"] == "the one beside Q1 best answer" for c in second)
    w.write("next/claims_log_questions.md", "Q1 best answer, Q2 stand: the rash is faint in both\n")
    assert keys(w)["demands"]["limited"] == 2


def test_what_stands_beside_an_action_of_the_rubric_is_not_said_again_of_the_best_answer(
    tmp_path, drafted
):
    w = a_round(tmp_path, drafted)
    line = "- do [qc1]: the decision: measure torvin || the scald is missed :: Measure torvin\n- the reason"
    with_question(w, best="Measure torvin [qc1].", rubric=line)
    assert keys(w, ok=False)["problems"][0].startswith("Q1.1: the bank holds claims against it")
    got = demands(w)
    assert len(got["Q1.1"]["limits"]) == 2 and got["Q1 best answer"]["limits"] == []


def test_a_keyed_action_that_cites_no_claim_has_no_support(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    with_question(w, "Correct: B. It tells it from a scald.", "Order a CT head")
    found = [p for p in keys(w, ok=False)["problems"] if "its keyed option asks for an action" in p]
    assert len(found) == 1 and "key Q2" in found[0] and "take another decision point" in found[0]
    w = a_round(tmp_path / "2", drafted)
    with_question(
        w, "Correct: B. The rash and the wrists.", "Velkaritis"
    )  # a diagnosis rests on the case
    assert keys(w)["ok"] is True


def test_what_the_list_holds_and_what_needs_no_answer(tmp_path, drafted):
    """An action still to be supported is on it, and one that accepts either of two positions. One that cites as its
    support the claims that limit it is limited by them all the same (the review of #939)."""
    w = a_round(tmp_path, drafted, n4=NO_SUPPORT)
    with_rubric(
        w, lambda some: ["either [cc1, cc2]: wait a day, or treat :: Wait or treat"] + some[1:]
    )
    keys(w, ok=False)
    got = demands(w)
    assert got["case.1"]["support"] == ["cc1", "cc2"] and got["case.4"]["support"] == []
    own = "do [%s, %s]: measure torvin || a day is lost :: Measure torvin" % (
        NOT_NEEDED,
        NOT_FOLLOWED,
    )
    w = a_round(tmp_path / "2", drafted, AS_DEMAND, n2=own)
    path = w.p("next", "claims_case.jsonl")
    rows = "".join(json.dumps(c) + "\n" for c in twin_claims()[1:])
    w.write("next/claims_case.jsonl", cme.read_text(path) + rows)
    out = keys(w, ok=False)
    assert out["demands"]["limited"] == 1 and len(demands(w)["case.2"]["limits"]) == 2
    assert "case.2: the bank holds claims against it" in out["problems"][0]
    w.write("next/claims_log_case.md", "case.2 stands: the rash is faint here\n")
    assert keys(w)["demands"]["limited"] == 1


def test_an_optional_line_may_name_two_things(tmp_path, drafted):
    line = "do [optional]: a CT head plus a lumbar puncture :: CT and lumbar puncture"
    assert keys(a_round(tmp_path, drafted, n5=line))["problems"] == []


def test_only_a_round_written_claims_first_has_the_list_and_the_next_one_starts_without(
    tmp_path, drafted
):
    w = a_round(tmp_path, drafted)
    path = w.p("next", "demands.json")
    keys(w)
    assert os.path.isfile(path)
    cme.checks_clear(w.p("next"))
    assert not os.path.exists(path)
    w.write("next/plan.json", dict(w.read_json("next", "plan.json"), claims_first=False))
    r = w.run("keys", w.p("next"), "--plan", w.p("next", "plan.json"), ok=False)
    assert "demands" not in json.loads(r.stdout) and not os.path.exists(path)


# ---------------------------------------------------------------- what a key says without a claim

FACTUAL = (
    "Torvin settles the diagnosis.",
    "The ECG decides it.",
    "A lumbar puncture is not needed.",
    "Torvin is still needed before he goes.",
    "He should have a CT head first.",
    "The wrists must be tapped.",
    "This needs a surgeon at once.",
    "The level is the decisive test.",
    "Torvin clinches it.",
    "Anticoagulation is warranted here.",
    "Dranol 5 mg ends the fever.",
    "Dranol is first-line.",
    "The patient should not drive.",
)
NOT_FACTUAL = (
    "Full marks need the reason.",
    "An answer without the reason scores 3 of 5.",
    "The answer must name the drug.",
    "The learner should say why.",
    "Q4: velkaritis, not a scald.",
    "The rash and the wrists part it from a scald.",
    "Half credit: 2.5/5.",
    "Element 2 (case.2) is the reason, in Stage 1.",
    "A scald fits worse.",
)


@pytest.mark.parametrize("said", FACTUAL + NOT_FACTUAL)
def test_a_sentence_of_a_key_is_factual_when_it_says_what_is_needed(said):
    """With a digit or without: the sentence that let the demand of S0057 through had none."""
    assert cme.uncited_sentences(said, key=True) == (said in FACTUAL), said
    assert cme.uncited_sentences(said[:-1] + " [qc1].", key=True) == 0
    assert cme.uncited_sentences("1. **Best answer.** " + said, key=True) == (said in FACTUAL)


MARKED = (  # how an item is marked, and what its author counts
    "Scoring: 5 = all elements; 4 = without the dose; 3 = the decision alone.",
    "Scoring: 5 for both. The reason is needed for more than 3.",
    "**Scores:** 4-5 with the reason, 2 to 3 without it, 0 for a scald.",
    "5 = all elements",
    "3 = the decision alone, 1 if he would wait.",
    "4: without the dose.",
    "At most 3 without the reason.",
    "3 at most if the reason is another patient's.",
    "No more than 2 when he is sent home.",
    "Max 2.5 if the scald is treated.",
    "Capped at 2, whatever else is right.",
    "An answer with one of them gets 3.",
    "Rest alone is worth 2 marks.",
    "Mastery 4-5 with the reason, 3 without.",
    "Both elements are needed for full marks.",
    "Half marks: 2.5 for the test alone.",
    "Acceptable: an ECG first (4).",
    "Acceptable: a week at home, if he has to work.",
    "Acceptable alternatives: another order, 4; waiting needs a reason, 3.",
    "Unacceptable: dranol for a scald (0-1).",
    "Also accepted: the drug's brand name, 5.",
    "He must name the disease.",
    "Elements 1, 2 and 4 carry the mark; 2 elements are enough.",
    "Rule 7 is met.",
    "It retests G0004, from S0012.",
)
STEM_OF = (
    "A 74-year-old man has had a fever for 3 days. INR 9.2, CRP 180 mg/L, SpO2 88%, BP 85/50. He takes dranol "
    "5 mg."
)
THEIRS = (  # the patient's own, by STEM_OF
    "A man of 74 with an INR of 9.2 and no bleeding.",
    "The CRP of 180 mg/L fits it.",
    "His 3 days of fever fit it.",
    "He is in shock (85/50) and his SpO2 is 88% on air.",
)
STATED = (  # a figure or a demand all the same, in a line of either kind or beside the patient's own
    "Scoring: 5 = dranol 5 mg twice a day.",
    "Acceptable: dranol 2.5 to 5 mg by mouth.",
    "Acceptable: dranol for 3 days.",
    "Acceptable: what the guideline says.",
    "At most 3 g a day.",
    "At most 3 doses in all.",
    "No more than 2 litres in 24 hours.",
    "The dose is 1 to 5 mg.",
    "Dranol 5 mg is the dose he takes.",
    "Over 74 the dose is halved.",
    "74 or older: halve the dose.",
    "It is given for 3 days.",
    "It is given again 3 hours later.",
    "An INR above 9.2 is treated.",
    "An INR of 8 is treated.",
    "With an INR of 9.2 he needs vitamin K.",
    "The level of 9.2 settles it.",
)


@pytest.mark.parametrize("said", MARKED + THEIRS + STATED)
def test_how_a_key_is_marked_and_what_the_patient_has_are_no_facts_to_source(said):
    """The review of #939: 19 of 28 such lines were asked for a claim."""
    got = cme.uncited_said(said, key=True, own=STEM_OF)
    assert bool(got) == (said in STATED), got
    if said in THEIRS:  # only in the item whose patient has it
        assert cme.uncited_said(said, key=True) == [said]


def test_keys_holds_a_key_against_its_own_patient_alone(tmp_path, drafted):
    """Each question's text is its own; a case's results are its patient's too."""
    w = a_round(tmp_path, drafted)
    path = w.p("next", "sealed_questions.md")
    text = cme.read_text(path).replace("Example stem 1.", "He is 74, with a level of 61.")
    w.write(
        "next/sealed_questions.md", text.replace("SEALED KEY Q1:", "A level of 61. SEALED KEY Q1:")
    )
    path = w.p("next", "sealed_case.md")
    case = cme.read_text(path)
    w.write("next/sealed_case.md", case.replace("Retune it [cc1].", "The sodium is 140."))
    assert keys(w)["ok"] is True
    w.write(
        "next/sealed_questions.md", text.replace("SEALED KEY Q2:", "A level of 61. SEALED KEY Q2:")
    )
    found = keys(w, ok=False)["problems"]
    assert len(found) == 1 and "key Q2: 1 factual sentence" in found[0]
    assert "key Q2: A level of 61.\n" in cme.read_text(w.p("next", "lint.md"))


def test_a_block_is_read_as_before():
    """The wider rule is for keys: a teaching block says `he should rest` of the patient in front."""
    for said in FACTUAL:
        by_figure = bool(re.search(r"\d|first-line", said))
        assert cme.uncited_sentences(said) == by_figure, said


def test_keys_alone_reads_the_keys_prose_and_names_the_sentence_to_the_author(tmp_path, drafted):
    """Its author is there and can read it again; a rule on words sends no round back."""
    w = a_round(tmp_path, drafted)
    path = w.p("next", "sealed_case.md")
    sealed = cme.read_text(path)
    for said, n in (("Torvin settles it. He should rest.", 2), ("Torvin settles it.", 1)):
        w.write("next/sealed_case.md", sealed.replace("Retune it [cc1].", said))
        found = [p for p in keys(w, ok=False)["problems"] if "of the key without claim ids" in p]
        assert len(found) == 1 and "sealed_case.md, key case: %d factual" % n in found[0]
        assert "Torvin" not in found[0] and "named in lint.md" in found[0]
        lint = cme.read_text(w.p("next", "lint.md"))
        for sentence in re.findall(r"\S.*?\.", said):
            assert "- sealed_case.md, key case: %s\n" % sentence in lint
    _, out = checked(w).finish()
    assert out["stashed"] is True and out["revise"] is False
    assert "without claim ids" not in json.dumps(out)
    # the lines after the last key are none of it: a search names figures, and holds no ids
    after = "Retune it [cc1].\nPre-flight: 16 lines met.\nVerification:\n1. Dranol 5 mg, 2025 [case model]\n"
    w.write("next/sealed_case.md", sealed.replace("Retune it [cc1].", after))
    assert keys(w)["ok"] is True


# ---------------------------------------------------------------- when the support falls at the checks


def case_rubric(w):
    return cme.parse_rubrics(cme.read_text(w.p("next", "sealed_case.md")))[0]["case"]


def test_an_action_whose_support_does_not_stand_is_made_optional_without_a_second_pass(
    tmp_path, drafted
):
    w = checked(a_round(tmp_path, drafted), cc2="changed")
    _, out = w.finish()
    assert out["stashed"] is True and out["revise"] is False and out["checks"]["made_optional"] == 1
    assert [x for x in out["warnings"] if x.startswith("1 action(s) of the rubrics made optional")]
    rubric = case_rubric(w)
    assert cme.is_optional(rubric[RESTED - 1]) and rubric[RESTED - 1]["step"] == "Rest for a week"
    assert not cme.is_optional(rubric[TREATED - 1])
    evidence = cme.read_text(w.p("next", "evidence_case.md"))
    why = "- case.4: optional, as its support could not be confirmed (no claim that was to support it stood"
    assert "## Made optional\n" in evidence and why in evidence
    # the teaching written for it leaves the kit with it (#940), and no other
    blocks = cme.parse_blocks(cme.read_text(w.p("next", "kit_case.md")))[0]
    assert "case.4 teach" not in blocks and {"case.1 teach", "case.3 teach"} <= set(blocks)
    # played, it costs nothing
    w.publish()
    w.forget_job()
    w.start(PLAYED)
    answer(w, "questions", "case", "final")
    assert elements(w)[RESTED - 1]["optional"] is True
    grade(w, {n: NOT_DONE for n in (MEASURED, RESTED, REPEATED)})
    assert draft(w)["optional"] == 3 and "\u2717" not in text(w)


def played(tmp_path, w):
    """The round `w` handed in, and played to its final answer."""
    assert w.finish()[1]["stashed"] is True
    w.publish()
    w.forget_job()
    w = begun(tmp_path / "played", w.store())
    answer(w, "questions", "case", "final")
    return w


def test_a_site_that_is_down_takes_no_support_from_an_action(tmp_path, drafted):
    """A claim of the bank's in force, read by an earlier round: only its page was not reached this time."""
    w = checked(a_round(tmp_path, drafted, AS_DEMAND), **{LISTED: "unreachable"})
    _, out = w.finish()
    assert out["checks"]["bank_claims"]["unreachable"] == 1 and "made_optional" not in out["checks"]
    assert case_rubric(w)[MEASURED - 1]["support"] == [LISTED]


@pytest.mark.parametrize("fault", ["contested", "demoted", "own"])
def test_a_page_not_reached_is_no_support_where_nothing_else_bears_the_claim_out(
    tmp_path, drafted, fault
):
    """One that the bank holds in doubt, and one that the round's author alone has read."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    gone = (LISTED, MEASURED)
    if fault == "own":
        gone = ("cc2", RESTED)
    else:  # one that was signed once may be taught still, and is in doubt all the same
        once = {"signed": "2026-10-01"} if fault == "demoted" else {}
        bank_file(w, "CARD-01a", [dict(twin_claims()[0], standing="contested", **once)])
        claims(w, "--fetched")
    w = checked(w, **{gone[0]: "unreachable"})
    _, out = w.finish()
    assert out["checks"]["made_optional"] == 1 and out["revise"] is False
    assert case_rubric(w)[gone[1] - 1]["unconfirmed"] is True


def test_what_lost_its_support_is_not_said_to_have_had_none(tmp_path, drafted):
    """In the form, in the draft's list and in the evidence file; what its author made optional is told as before."""
    w = checked(a_round(tmp_path, drafted), cc2="unreachable")
    assert "its support could not be confirmed" not in json.dumps(w.finish()[1])
    assert "its support could not be confirmed" in cme.read_text(w.p("next", "evidence_case.md"))
    w = played(tmp_path, w)
    marked_so = [e.get("unconfirmed") for e in elements(w)]
    assert marked_so == [None, None, None, True, None]
    grade(w, {n: NOT_DONE for n in (MEASURED, RESTED, REPEATED)})
    draft(w)
    said = [x for x in text(w).splitlines() if x.startswith("<!-- check: optional: ")]
    assert said[1].endswith("(not done: costs nothing; its support could not be confirmed) -->")
    assert said[0].endswith("(not done: costs nothing) -->") and "case.2" in said[0]
    assert "no source asks for" not in text(w)
    why = {a["id"]: a["why"] for a in cme.elements_aside({"key": "case", "rubric": elements(w)})}
    assert why["case.4"] == "optional: its support could not be confirmed"
    assert why["case.5"] == "optional: no source asks for it in this patient"


def test_one_claim_that_stands_is_support_enough(tmp_path, drafted):
    line = "do [cc2, cc1]: a week of rest || he falls ill again :: Rest for a week"
    w = checked(a_round(tmp_path, drafted, n4=line), cc2="changed")
    _, out = w.finish()
    assert "made_optional" not in out["checks"] and case_rubric(w)[RESTED - 1]["kind"] == "action"


def test_a_main_decision_whose_support_falls_goes_back_and_is_never_made_optional(
    tmp_path, drafted
):
    """As a key does whose own claim falls; cited in the rubric alone, it is the key's all the same."""
    line = "do [cc2]: the decision: start dranol 5 mg twice a day || weeks of fever :: Start dranol"
    w = checked(
        a_round(tmp_path, drafted, n3=line, n4="do [cc1]: rest || he falls ill :: Rest"),
        cc2="changed",
    )
    _, out = w.finish()
    assert out["revise"] is True and out["stashed"] is False and out["contradicted"] == 1
    assert case_rubric(w)[TREATED - 1]["support"] == ["cc2"]
    assert "case model" in cme.read_text(w.p("next", "evidence_case.md"))
    # found again after the one revision it is shown to the examiner at the key, and still counts
    rechecked(w.p("next"), verdicts={"cc2": "changed"})
    _, out = w.finish("--revised")
    assert out["stashed"] is True and "made_optional" not in out["checks"]
    assert case_rubric(w)[TREATED - 1]["support"] == ["cc2"]


def test_support_that_may_carry_no_sentence_is_none(tmp_path, drafted):
    """A dose from a review alone, its page as the claim has it: it is not taught, so nothing rests on it."""
    w = a_round(tmp_path, drafted)
    alone = claim("cc2", statement="Dranol 10 mg is given at night.", kind="dose", tier=3)
    rows = [json.loads(x) for x in cme.read_text(w.p("next", "claims_case.jsonl")).splitlines()]
    rows = [alone if c["id"] == "cc2" else c for c in rows]
    w.write("next/claims_case.jsonl", "".join(json.dumps(c) + "\n" for c in rows))
    _, out = checked(w).finish()
    assert out["checks"]["claims"]["changed"] == 0 and out["checks"]["made_optional"] == 1


def test_a_sentence_beyond_its_claims_sends_nobody_back_for_an_optional_line_that_says_it(
    tmp_path, drafted
):
    """The same words in an action that counts are the author's fault to mend, as in a key."""
    for n, (line, back) in enumerate(((None, False), ("do [cc1]: x || h :: %s", True))):
        said = "Repeat torvin before discharge"
        w = a_round(tmp_path / str(n), drafted, **({"n4": line % said} if line else {}))
        path = w.p("next", "kit_case.md")
        w.write("next/kit_case.md", cme.read_text(path).replace("He rests for a week", said, 1))
        fault = {"kind": "unsupported", "item": "case", "block": "case.4 teach", "note": "no claim"}
        kit = cme.parse_blocks(cme.read_text(path))[0]["case.4 teach"]
        fault["sentence"] = kit.split(". ")[0] + "."
        checked(w)
        lines = [fault, {"end": True, "findings": 1}]
        w.write("next/item_check_case.jsonl", "".join(json.dumps(x) + "\n" for x in lines))
        assert w.finish()[1]["revise"] is back


def test_support_that_the_author_is_to_settle_first_is_not_given_up_before_he_has(
    tmp_path, drafted
):
    """A claim on a dose goes back wherever it is cited: what rests on it keeps its words until it is read
    again, and becomes optional if it does not stand then."""
    w = a_round(
        tmp_path,
        drafted,
        n4="do [cc3]: a dose of dranol at night || weeks of fever :: Dranol at night",
    )
    dose = claim("cc3", statement="Dranol 10 mg is given at night.", kind="dose")
    path = w.p("next", "claims_case.jsonl")
    w.write("next/claims_case.jsonl", cme.read_text(path) + json.dumps(dose) + "\n")
    _, out = checked(w, cc3="changed").finish()
    assert out["revise"] is True and "made_optional" not in out["checks"]
    assert case_rubric(w)[RESTED - 1]["support"] == ["cc3"]
    rechecked(w.p("next"), verdicts={"cc3": "changed"})
    path = w.p("next", "sealed_case.md")  # its author left the case itself as it was
    w.write("next/sealed_case.md", cme.read_text(path).replace("Looked at again.\n", ""))
    _, out = w.finish("--revised")
    assert out["stashed"] is True and out["checks"]["made_optional"] == 1
    assert cme.is_optional(case_rubric(w)[RESTED - 1])
    # what came back is held to the round as it stood (#926), but for what the engine changed itself
    stood = w.read_json("next", "send_back.json")["files"]["sealed_case.md"]
    assert stood == cme.read_text(w.p("next", "sealed_case.md"))


def test_what_supports_an_action_is_cited_read_again_and_held_for_a_dispute(tmp_path, drafted):
    w = checked(a_round(tmp_path, drafted, AS_DEMAND))
    cited = cme.checks_cited(w.p("next"), "sealed_case.md")
    assert cited[LISTED] == ["case.2 support"] and cited["cc2"] == ["case.4 support"]
    assert "case model" in cited["cc1"] and "case.3 support" not in cited["cc1"]
    _, out = w.finish()
    assert out["checks"]["bank_claims"]["cited"] == 1
    evidence = cme.read_text(w.p("next", "evidence_case.md"))
    assert re.search(r"^### \d+\. cc2: ", evidence, re.M) and "case.4 support" not in evidence
    # the examiner sees there what each action rests on, the main decision too
    said = re.findall(r"^### \d+\. (\S+): .*?\n\n", evidence, re.M | re.S)
    blocks = dict(zip(said, re.findall(r"^### \d+\. \S+: .*?\n\n", evidence, re.M | re.S)))
    supports = {c: re.findall(r"^\*\*Supports:\*\* (.*)$", b, re.M) for c, b in blocks.items()}
    assert supports["cc1"] == ["case.3"] and supports["cc2"] == ["case.4"]
    assert supports[LISTED] == ["case.2"]
    w.publish()
    w.forget_job()
    w.start(PLAYED)
    answer(w, "questions", "case", "final")
    grade(w, {REPEATED: NOT_DONE})
    draft(w)
    held = session(w, save(w))["claims_held"]
    assert held["cc2"]["items"] == ["case"] and held[LISTED]["items"] == ["case"]


# ---------------------------------------------------------------- at grading


def test_the_form_holds_what_the_author_wrote_of_an_action_and_none_of_its_claims(w):
    answer(w, "questions", "case", "final")
    form = elements(w)
    said = {n: (e.get("asks"), e.get("without")) for n, e in enumerate(form, 1)}
    assert said == {
        NAMED: (None, ""),
        MEASURED: ("action", "author: the velkaritis is missed"),
        TREATED: ("action", "author: the fever goes on for weeks"),
        RESTED: ("action", "author: up too early, he falls ill again"),
        REPEATED: (None, None),
    }
    # whether it would have changed something here is the examiner's to say, whatever the bank holds or not
    assert [e.get("changes", "-") for e in form] == [None] * 4 + ["-"]
    assert limits(w)[MEASURED] == [NOT_NEEDED, NOT_FOLLOWED] and limits(w)[TREATED] == []
    assert form[MEASURED - 1]["element"] == "measure torvin to confirm the velkaritis"
    assert form[TREATED - 1]["element"] == "the decision: start dranol 5 mg twice a day"
    assert form[TREATED - 1]["step"] == "Start dranol, 5 mg twice a day"
    for e in form:
        shown = json.dumps({k: v for k, v in e.items() if k != "limits"})
        assert "cc1" not in shown and "cc2" not in shown and LISTED not in shown
        assert not {"kind", "support", "lacks"} & set(e)
    assert form[REPEATED - 1] == {
        **{"id": "case.5", "element": "repeat torvin before discharge"},
        **{"step": "Repeat torvin before discharge", "stage": 2, "optional": True},
        **{"mark": None, "quote": "", "note": ""},
    }


def test_what_an_author_leaves_open_is_left_open_in_the_form():
    """Any line but an action with its support: filled in as reasoning, one that the words do not tell from it
    would cost a mark with no word on what leaving it out had changed (the review of #939)."""

    def asks(*elements, cited=True):
        it = cme.form_item("Q1", {"type": "focused"}, elements, cited=cited)
        return [e["asks"] for e in it["rubric"]]

    do = {"element": "rest", "kind": "action", "support": ["qc1"], "without": "h"}
    for line in ("the rash is plain", "the ECG shows a plain rhythm", *UNTOLD):
        assert asks(do, {"element": line}) == ["action", None]
    assert asks(do, {"element": "the rash is plain", "either": ["a1", "b1"]}) == ["action", None]
    assert asks({"element": "the rash is plain"}) == [None]
    # no claim id reaches what the learner is shown, wherever its author put it
    line = [{"element": "rest [qc1]", "step": "Rest for a week [qc1]"}]
    shown = cme.form_item("Q1", {"type": "focused"}, line, cited=True)["rubric"][0]
    assert (shown["element"], shown["step"]) == ("rest", "Rest for a week")


@pytest.mark.parametrize("mark", [None, "", "partial", "missed", "not needed"])
def test_an_optional_element_is_hit_or_not_done_and_nothing_else(optional, mark):
    w = optional
    answer(w, "questions", "case", "final")
    grade(w, {MEASURED: {"mark": mark}, REPEATED: NOT_DONE})
    out = draft(w, ok=False)
    assert out["ok"] is False and out["error"].count("case.2") == 1
    assert "rubric element(s)" not in out["error"]  # said once
    assert "case.2, which is optional: hit or `not done`, never partial or missed" in out["error"]
    for right in ("hit", "not done"):
        grade(w, {MEASURED: {"mark": right}, REPEATED: NOT_DONE})
        assert draft(w)["ok"] is True


def test_an_optional_action_left_out_costs_no_mark_and_is_not_shown_as_missed(optional):
    """The twin: nobody had to object."""
    w = optional
    answer(w, "questions", "case", "final")
    grade(w, {MEASURED: NOT_DONE, REPEATED: NOT_DONE})
    out = draft(w)
    said = text(w)
    assert out["optional"] == 2 and "set_aside" not in out and "points" not in out
    assert "\u2717" not in said and "- \u2713 Start dranol, 5 mg twice a day\n" in said
    for step in ("Measure torvin", "Repeat torvin before discharge"):
        assert step not in to_send(said)
    out = save(w)
    assert not [x for x in out["warnings"] if x.startswith("case:")]
    assert item(w.read_json("record.json"), "case")["mastery"] == 5
    kept = session(w, out)["demands"]
    assert (kept["elements"], kept["optional"], kept["credited"]) == (7, 2, 0)
    assert kept["set_aside"] == 0 and kept["which"] == []


def test_an_optional_action_that_was_done_earns_credit_and_is_advised_to_nobody(optional):
    w = optional
    answer(w, "questions", "case", "final")
    grade(w, {MEASURED: {"mark": "hit"}, REPEATED: NOT_DONE})
    draft(w)
    said = text(w)
    assert "- \u2713 Measure torvin\n" in said and "Repeat torvin before discharge" not in to_send(
        said
    )
    lines = said.splitlines()
    assert lines[1].startswith("<!-- check: not to advise:") and "optional" in lines[1]
    assert lines[2:4] == [
        "<!-- check: optional: case.2: measure torvin to confirm the velkaritis (done: credit it, and ask "
        "nobody for it) -->",
        "<!-- check: optional: case.5: repeat torvin before discharge (not done: costs nothing) -->",
    ]
    # the text prepared for the same patient that names it is flagged, as what was set aside is
    for block in ("case model", "case hood"):
        assert "set aside or is optional (case.2:" in above(said, block), block
    assert "the main decision was missed" not in said
    out = save(w)
    kept = session(w, out)["demands"]
    assert (kept["optional"], kept["credited"]) == (2, 1)
    assert not [x for x in out["warnings"] if x.startswith("case:")]


def test_a_step_that_names_an_optional_thing_is_sent_as_its_author_wrote_it(tmp_path, drafted):
    """Each action was a line of its own when he wrote it; what the examiner sets aside was not."""
    line = "the reason: torvin says nothing here :: Leave torvin out of the reasons"
    w = checked(a_round(tmp_path, drafted, n1=line))
    assert w.finish()[1]["stashed"] is True
    w.publish()
    w.forget_job()
    w = begun(tmp_path / "played", w.store())
    answer(w, "questions", "case", "final")
    grade(w, {MEASURED: NOT_DONE, REPEATED: NOT_DONE})
    draft(w)
    assert "- \u2713 Leave torvin out of the reasons\n" in text(w)


def test_the_twin_with_the_test_optional_is_played_through_without_a_word_against_the_learner(
    tmp_path, stores
):
    w = Twin(tmp_path / "w")
    shutil.copytree(stores[AS_OPTIONAL], w.store())
    outs = play_with_turn(w)
    assert outs[-1]["phase"] == "marking" and "`not done`" in outs[-1]["next"]["mark"]["what"]
    assert (
        "limits" not in elements(w)[MEASURED - 1]
    )  # nothing is asked of it, so nothing is searched
    grade(w, {MEASURED: NOT_DONE, REPEATED: NOT_DONE})
    out = run(w, "turn", "--work", w.path)
    assert out["phase"] == "feedback", out
    said = text(w)
    plain = to_send(said)
    for bid, block in cme.parse_blocks(said, "draft.md")[0].items():
        if TEST in block.lower():
            assert "names something in what was set aside or is optional" in above(said, bid), bid
            plain = plain.replace(block, "")
    assert TEST not in plain.lower()
    run(w, "turn", "--work", w.path, "--sent", input=plain + "\n\n" + PROMPT)
    out = run(w, "turn", "--work", w.path)
    assert out["phase"] == "reflection" and "fix" not in out["next"], out
    st = w.read_json("publish", "data", "state.json")
    case = next(it for it in st["sessions"][-1]["items"] if it["type"] == "case")
    assert case["mastery"] == 5 and case["coding"]["errors"] == [] and st["gaps"] == []


def test_credit_for_an_optional_action_lifts_no_item_over_a_missed_main_decision(optional):
    w = optional
    answer(w, "questions", "case", "final")
    missed = dict(MISSED, without="author: the fever goes on for weeks")
    grade(w, {MEASURED: {"mark": "hit"}, TREATED: missed, REPEATED: NOT_DONE}, [ERROR], mastery=3)
    draft(w)
    live = (
        "[live: the main decision was missed: what the learner did beyond it is credited in words"
    )
    assert live in text(w)
    said = [x for x in save(w)["warnings"] if x.startswith("case:")]
    assert len(said) == 1 and "its main decision was missed, and the score is 3" in said[0]
    grade(w, {MEASURED: {"mark": "hit"}, TREATED: missed, REPEATED: NOT_DONE}, [ERROR], mastery=2)
    assert not [x for x in save(w)["warnings"] if x.startswith("case:")]
    # without such credit the score is the examiner's alone, as before
    grade(w, {MEASURED: NOT_DONE, TREATED: missed, REPEATED: NOT_DONE}, [ERROR], mastery=3)
    draft(w)
    assert live not in text(w)
    assert not [x for x in save(w)["warnings"] if x.startswith("case:")]


def test_the_episodes_are_chosen_without_what_is_optional():
    it = {"key": "Q2", "type": "focused"}
    hit, missed = {"mark": "hit"}, {"mark": "missed"}
    for done in ("hit", "not done"):
        rubric = [missed, hit, {"optional": True, "mark": done}]
        assert cme.provisional_mastery(dict(it, rubric=rubric)) == 2.5
    assert cme.provisional_mastery(dict(it, rubric=[hit, {"optional": True, "mark": None}])) is None
    assert cme.provisional_mastery(dict(it, rubric=[hit, {"mark": "not done"}])) is None


def test_what_the_author_wrote_of_an_action_is_kept_or_changed_by_the_examiner(w):
    answer(w, "questions", "case", "final")
    down = {"mark": "missed", "quote": "", "cause": "knowledge:missing"}
    # it says what goes wrong, and never that it does so here: that is asked for each time
    grade(w, {TREATED: down, REPEATED: NOT_DONE}, [ERROR], mastery=2)
    assert "what leaving out case.3 would have changed" in draft(w, ok=False)["error"]
    # what goes wrong is no reason why nothing would have
    grade(w, {MEASURED: dict(down, changes="nothing"), REPEATED: NOT_DONE})
    assert (
        "`changes` of case.2 is nothing, and `without` names what would"
        in (draft(w, ok=False)["error"])
    )
    why = {"changes": "nothing", "without": "the rash had settled it"}
    grade(
        w,
        {MEASURED: dict(down, **why), TREATED: dict(down, changes="something"), REPEATED: NOT_DONE},
    )
    draft(w)
    save(w)
    case = item(w.read_json("record.json"), "case")["rubric"]
    assert (
        case[TREATED - 1]["without"] == "the fever goes on for weeks"
    )  # kept as the examiner's own
    assert case[MEASURED - 1]["without"] == "the rash had settled it"
    for e in (case[NAMED - 1], case[RESTED - 1]):  # the learner did it: nothing was said of it
        assert not {"asks", "changes", "without"} & set(e), e


def test_an_examiner_may_mark_down_a_supported_action_as_strictly_as_ever(w):
    answer(w, "questions", "case", "final")
    down = {"mark": "missed", "quote": "", "cause": "knowledge:missing", "changes": "something"}
    grade(w, {TREATED: down, REPEATED: NOT_DONE}, [ERROR], mastery=2)
    out = draft(w)
    assert out["points"] == 1
    assert "- \u2717 Start dranol, 5 mg twice a day \u2192 \u2460\n" in text(w)
    assert "<!-- block: case.3 teach -->" in text(w)


def test_a_gap_or_an_error_on_an_optional_action_is_warned_of(optional):
    w = optional
    answer(w, "questions", "case", "final")
    gap = {"topic": "CARD-01", "gap": "torvin in a plain velkaritis", "source": "graded"}
    grade(w, {MEASURED: NOT_DONE, REPEATED: NOT_DONE}, [ERROR], mastery=3, gaps=[gap])
    draft(w)
    said = [x for x in save(w)["warnings"] if x.startswith("case:")]
    assert len(said) == 3 and all("optional" in x for x in said)
    down = dict(MISSED, without="a week more of fever")
    grade(
        w, {MEASURED: NOT_DONE, TREATED: down, REPEATED: NOT_DONE}, [ERROR], mastery=2, gaps=[gap]
    )
    said = [x for x in save(w)["warnings"] if x.startswith("case:")]
    assert len(said) == 1 and "a gap names what is optional (case.2" in said[0]
    # a mark taken away after the draft is named once
    grade(w, {MEASURED: {"mark": None}, REPEATED: NOT_DONE}, gaps=[])
    said = [x for x in save(w)["warnings"] if x.startswith("case:")]
    assert len(said) == 1 and "case.2, which is optional" in said[0]
    # where nothing was left out, a low score is the examiner's own
    grade(w, {MEASURED: {"mark": "hit"}, REPEATED: {"mark": "hit"}}, mastery=3, gaps=[])
    assert not [x for x in save(w)["warnings"] if x.startswith("case:")]


def test_a_card_that_asks_for_an_optional_action_is_told_from_one_that_reads_it():
    what = "measure torvin to confirm the velkaritis"
    rubric = [
        {"element": "the decision: start dranol 5 mg twice a day", "mark": "hit"},
        {"element": what, "optional": True, "mark": "not done"},
    ]
    asides = cme.Asides([{"key": "case", "rubric": rubric}])

    def told(cloze, fact):
        return asides.told_by({"item": "case", "fact": fact, "cloze": cloze})

    one = told("Measure {{c1::torvin}} in every velkaritis", "torvin/velkaritis/indication")
    assert one["id"] == "case.2" and one["optional"] is True
    assert told("A torvin above {{c1::40}} fits velkaritis", "torvin/velkaritis/threshold") is None


def test_the_save_holds_a_card_that_asks_for_an_optional_action_and_says_why(rnd):  # noqa: F811
    asks, reads = "torvin/velkaritis/repeat", "torvin/velkaritis/threshold"
    kit = kit_q(
        card("Q2", asks, topic="NEURO-04", cloze=TELLS[0]),
        card("Q2", reads, topic="NEURO-04", cloze=READS[0]),
    )
    answered(rnd, "questions")
    rnd.write("kit_questions.md", kit)
    rnd.write("evidence_questions.md", verdicts(asks, reads))
    f = marked(rnd)
    optional = {"id": "Q2.3", "element": "repeat torvin before discharge", "optional": True}
    item(f, "Q2")["rubric"].append(dict(optional, mark="not done", quote="", note=""))
    for it in f["items"]:
        it["mastery"] = 4
    rnd.write("round.json", f)
    assert cme.marked_items(rnd.path) == {"Q1", "Q2"}
    rnd.write("feedback.md", "Feedback.")
    out = json.loads(rnd.run("save", "--work", rnd.path).stdout)
    assert [c["fact"] for c in session(rnd, out)["cards"]] == [reads]
    held = [x for x in out["warnings"] if "is held back" in x]
    assert len(held) == 1 and asks in held[0]
    assert "to do what is optional for that patient (Q2.3: repeat torvin" in held[0]


def test_an_item_is_graded_once_its_optional_elements_are_marked_too(rnd):  # noqa: F811
    answered(rnd, "questions")
    f = marked(rnd)
    for it in f["items"]:
        it["mastery"] = 4
    extra = {"element": "rest", "optional": True, "mark": None}
    item(f, "Q2")["rubric"].append(extra)
    for mark, graded in ((None, {"Q1"}), ("missed", {"Q1"}), ("not done", {"Q1", "Q2"})):
        extra["mark"] = mark
        rnd.write("round.json", f)
        assert cme.marked_items(rnd.path) == graded
