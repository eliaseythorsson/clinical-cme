# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Issue #940 (spec #936, ADR 0053): the round's one checker rules on each action that a round asks for, and
the engine carries it out. An action that is not said to stand becomes optional at once, without a second pass,
and its teaching leaves the kit; a main decision that does not stand sends the round back once, as other faults of
a key do. It can only take away. Each test plays the helpers by writing their files, runs `turn --prepare`, and
reads what is printed, written and published.

The case is the made-up twin of S0057 (tests/twin.py), with the test written as a supported action on the strength of
a claim that only lists it. The disease, the test, the drug and the bank do not exist."""

import json
import os
import re
import shutil

import pytest

from conftest import SKILL
from examples import cme
from test_author_claims import decided
from test_claims_checks import claim, jsonl, mended, read, ruled, write
from test_claims_plan import bank_file
from test_helper_record import later
from test_limits_while_grading import (
    PROMPT,
    above,
    answer,
    draft,
    elements,
    grade,
    play_with_turn,
    run,
    save,
    text,
    to_send,
)
from test_mend_only_faulty import brief_of, named, to_check
from test_narrowed_sentence import checker, cost, finding, put, written
from test_round_cost import unpacked
from test_supported_demands import (
    NOT_DONE,
    a_round,
    begun,
    case_rubric,
    drafted,  # noqa: F401  (the fixture)
    with_question,
    with_rubric,
)
from test_turn import fill_reflection
from test_turn_prepare import roles, turn
from twin import (
    AS_DEMAND,
    LISTED,
    MEASURED,
    NOT_FOLLOWED,
    NOT_NEEDED,
    REPEATED,
    RESTED,
    TEST,
    TREATED,
    Twin,
    checked,
    twin_claims,
)

ASKED = "demands_to_check_%s.jsonl"
NOT_STANDING = ("optional", "wrong")
DOWN = {  # what he may write of an action, or leave out, and what is then said of it
    "optional": ("optional", "optional. made up: why it is so"),
    "wrong": ("wrong", "wrong for this patient. made up: why it is so"),
    "no line": (None, "optional, as the checker does not say that it stands."),
    "no ruling": ({"ruling": "perhaps", "item": "case.2"}, "the checker does not say"),
    "no text": ({"ruling": ["stands"], "item": "case.2"}, "the checker does not say"),
    "another name": ({"ruling": "stands", "item": "case.22"}, "the checker does not say"),
}


def asked(w, part="case"):
    """{its id: what the checker was given of it to rule on} of a part."""
    return {x["id"]: x for x in cme.checks_lines(w.p("next", ASKED % part)) if "id" in x}


def actions(w, part="case"):
    """Of that the actions; the rest is advice that the kit gives (#941, tests/test_advice.py)."""
    return {k: x for k, x in asked(w, part).items() if "asks" in x}


def begin(w):
    """The round handed in: the checker is started."""
    if not os.path.isfile(w.p("next", cme.PREP_COST_FILE)):
        cme.note_prep_cost(w.path, begin=True)  # as `prepare` does
    o = turn(w)
    assert o["phase"] == "prepare_checking" and roles(o["next"]) == [("checker", True, None)]
    return o


def judged(w, rulings=None, **verdicts):
    """The checker started and done: the call after it."""
    begin(w)
    checked(w, rulings, **verdicts)
    return turn(w)


def ruled_by_him(w, part="questions"):
    """The checker's rulings that are left in his file of a part."""
    return [x for x in cme.checks_lines(w.p("next", "item_check_%s.jsonl" % part)) if "ruling" in x]


def fates(w):
    """What the usage record counts of what the round asks for."""
    return cost(w)["demands"]


def stashed(o):
    assert o["phase"] == "prepared" and o["next"]["result"]["stashed"] is True, o
    return o["next"]["result"]


def went_back(w, o, *items):
    """The round is with its author again, for these items."""
    assert o["phase"] == "prepare_revising" and roles(o["next"]) == [("author", True, None)], o
    assert named(w) == list(items)
    return o


def blocks(w, kit="kit_case.md"):
    return cme.parse_blocks(read(w.p("next"), kit))[0]


def made_optional(w, part="case"):
    """The lines of a part's evidence file on what was made optional."""
    said = read(w.p("next"), "evidence_%s.md" % part).split("\n## Made optional\n")[1:]
    return [x[2:] for x in "".join(said).splitlines() if x.startswith("- ")]


# ---------------------------------------------------------------- what he is given


def test_he_is_given_each_action_with_its_support_and_what_limits_it(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    with_question(w, "Correct: **B**. It tells it from a scald [qc1].", "Measure torvin")
    o = begin(w)
    got = actions(w)
    one = got["case.2"]
    assert one["asks"] == "measure torvin to confirm the velkaritis"
    assert one["without"] == "the velkaritis is missed"
    # a claim's words beside its id: that it only lists the test is to be seen
    assert one["support"] == [{"id": LISTED, "says": twin_claims()[0]["statement"]}]
    assert one["limits"][0] == {
        "id": NOT_NEEDED,
        "says": twin_claims()[1]["statement"],
        "near": "this condition, own topic",
        "from": "Velkar society, 2025, tier 1",
    }
    assert [c["id"] for c in one["limits"]] == [NOT_NEEDED, NOT_FOLLOWED]
    assert "limits" not in got["case.4"] and got["case.4"]["support"][0]["id"] == "cc2"
    # the main decision is told from the rest; reasoning and what is optional already are not asked about
    assert got["case.3"]["main"] is True and "main" not in one
    assert set(got) == {"case.2", "case.3", "case.4"}
    # an MCQ's keyed option in its own words, and a focused question's best answer, which its rubric has not
    got = asked(w, "questions")
    assert (got["Q2"]["asks"], got["Q2"]["main"]) == ("Measure torvin", True)
    assert {c["id"] for c in got["Q2"]["limits"]} == {NOT_NEEDED, NOT_FOLLOWED}
    assert got["Q1 best answer"]["asks"] == "Tune the widget by hand."
    assert "main" not in got["Q1 best answer"]  # its rubric names the decision, a diagnosis
    # nothing of it is printed
    said = json.dumps(o)
    assert TEST not in said and "case.2" not in said and NOT_NEEDED not in said


def test_an_action_written_without_what_goes_wrong_is_optional_already_and_not_on_the_list(
    tmp_path, drafted
):
    w = a_round(tmp_path, drafted, AS_DEMAND, n4="do [cc2]: a week of rest :: Rest for a week")
    begin(w)
    assert set(actions(w)) == {"case.2", "case.3"}


def test_he_is_given_at_most_five_claims_that_limit_an_action_and_a_short_list(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    many = [
        dict(
            twin_claims()[1],
            id="lib-1-%016x" % (64 + n),
            statement="When velkaritis is evident, torvin is not needed on day %d of it." % n,
        )
        for n in range(7)
    ]
    bank_file(w, many[0]["point"], many)
    begin(w)
    limits = asked(w)["case.2"]["limits"]
    assert len(limits) == cme.LIMITS_TOP == 5
    whole = "".join(read(w.p("next"), ASKED % p) for p in ("questions", "case"))
    assert len(whole) < 3000


def test_the_claims_that_limit_share_a_room_that_is_bounded(tmp_path, drafted):
    """However much the bank holds against each: the list is carried by the checker to his end."""
    names = {"n1": "torvin", "n2": "marzin", "n4": "boltex", "n5": "quindol"}
    line = "do [%s]: measure %s today || the velkaritis is missed :: Measure it"
    lines = {n: line % (LISTED, name) for n, name in names.items()}
    w = a_round(tmp_path, drafted, AS_DEMAND, **lines)
    said = (
        "When velkaritis is evident, %s is not needed on day %d of it"
        + ", nor in a ward" * 28
        + "."
    )
    against = [
        dict(twin_claims()[1], id="lib-1-%016x" % (64 + 9 * i + n), statement=said % (name, n))
        for i, name in enumerate(names.values())
        for n in range(5)
    ]
    bank_file(w, against[0]["point"], against)
    begin(w)
    limits = [asked(w)["case.%s" % n[1]].get("limits", []) for n in names]
    assert 4 < sum(map(len, limits)) < 20 and all(len(x) <= 5 for x in limits)
    assert len(json.dumps(limits)) < cme.CHECK_ROOM == 6000


def test_a_claim_is_written_out_once_and_his_authors_reason_stands_beside_it(tmp_path, drafted):
    line = "do [%s, cc2]: repeat torvin before discharge || he falls ill again :: Repeat torvin"
    w = a_round(tmp_path, drafted, AS_DEMAND, n4=line % LISTED)
    w.write("next/claims_log_case.md", "case.2 stands: the rash is faint here\n")
    w.run("keys", w.p("next"), "--plan", w.p("next", "plan.json"), ok=False)
    begin(w)
    got = asked(w)
    assert got["case.2"]["author"] == "stands: the rash is faint here"
    assert "author" not in got["case.4"]
    assert [x["says"] for x in got["case.4"]["support"]] == [
        "the one beside case.2",
        "A week of rest after velkaritis halves the relapses.",
    ]
    assert {c["says"] for c in got["case.4"]["limits"]} == {"the one beside case.2"}


def test_without_a_bank_he_rules_on_the_rounds_own_claims(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    shutil.rmtree(w.store("data", "bank"))
    begin(w)
    lines = cme.checks_lines(w.p("next", ASKED % "case"))
    assert "was not looked for" in lines[0]["note"] and "no support for any" in lines[0]["note"]
    assert "limits" not in asked(w)["case.2"] and asked(w)["case.4"]["support"]
    checked(w, {"case.2": "optional"})
    stashed(turn(w))
    assert cme.is_optional(case_rubric(w)[MEASURED - 1])


def test_the_list_is_named_only_in_the_brief_opened_after_the_blind_solve(tmp_path, drafted):
    """ADR 0034: and no new helper is started, and he looks for nothing."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    o = begin(w)
    (helper,) = o["next"]["helpers"]
    first, after = brief_of(o), read(w.p("next"), "brief_checker_after.md")
    for said in (helper["brief"], first, read(w.p("next"), "stems_case.md")):
        assert "demands_to_check" not in said and "ruling" not in said and TEST not in said.lower()
    assert "brief_checker_after.md" in helper["brief"].split("solver file is written")[1]
    flat = " ".join(after.split())
    assert "`demands_to_check_<part>.jsonl`" in flat and "Search for nothing. Rule on each" in flat


def test_the_brief_says_how_to_judge():
    with open(os.path.join(SKILL, "references", "item_check.md"), encoding="utf-8") as fh:
        brief = " ".join(fh.read().split())
    rule = brief.split("## What to rule on")[1].split("## What to write")[0]
    assert "for **this** patient" in rule and "**In doubt, optional**" in rule
    # a recommendation whose patients include this one is enough, and a limit counts only if it is on him: on a large
    # bank nearly every sound recommendation has claims that limit it in somebody
    assert (
        "should be done in patients who include this one (a plain recommendation is enough)" in rule
    )
    assert "or that it helps in this situation; not only that it exists" in rule
    assert "is about **this** action in **this** patient" in rule
    assert "a doubt about this patient that you can name" in rule
    assert "On a `main` line `optional` and `wrong` send the round back" in rule
    assert all("- `%s`:" % x in rule for x in cme.RULINGS)
    # what an action looks like in a rubric, as the engine reads it
    line = re.search(r"In a rubric, `(do \[.*?)` is an action", brief).group(1)
    (e,) = cme.parse_rubrics("<!-- rubric: Q1 -->\n- %s\n<!-- /rubric -->" % line)[0]["Q1"]
    assert (e["kind"], e["support"]) == (cme.ACTION, ["qc3", "cc1"])
    assert (e["element"], e["without"], e["step"]) == (
        *("<action>", "<what goes wrong without it>"),
        "<step>",
    )
    assert "`do [optional]` costs no mark: pass it over." in brief
    example = json.loads(re.search(r'\{"ruling".*?\}', brief).group(0))
    assert set(example) == {"ruling", "item", "note"} and example["ruling"] in cme.RULINGS


# ---------------------------------------------------------------- an action that does not stand


@pytest.mark.parametrize("how", DOWN)
def test_an_action_that_is_not_said_to_stand_is_made_optional_at_once(tmp_path, drafted, how):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    ruling, said = DOWN[how]
    kit = read(w.p("next"), "kit_case.md")
    result = stashed(judged(w, {"case.2": ruling}))  # no second pass
    assert result["revise"] is False and result["checks"]["made_optional"] == 1
    rubric = case_rubric(w)
    assert (
        cme.is_optional(rubric[MEASURED - 1]) and rubric[MEASURED - 1]["step"] == "Measure torvin"
    )
    assert [cme.is_optional(e) for e in rubric] == [False, True, False, False, True]
    assert "unconfirmed" not in rubric[MEASURED - 1]  # its source was not in doubt (#939)
    (line,) = made_optional(w)
    assert line.startswith("case.2: ") and said in line
    # its teaching has left the kit, and every other block is as it was
    was = cme.parse_blocks(kit)[0]
    assert was.pop("case.2 teach") and blocks(w) == was
    assert "case.2 teach" not in unpacked(w)["files"]["kit_case.md"]


def test_an_action_that_stands_is_asked_for_as_before(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    before = [read(w.p("next"), n) for n in ("sealed_case.md", "kit_case.md")]
    result = stashed(judged(w))
    assert [read(w.p("next"), n) for n in ("sealed_case.md", "kit_case.md")] == before
    assert "made_optional" not in result["checks"] and made_optional(w) == []
    assert fates(w) == {"demands": 4, "actions": 2, "optional": 0, "wrong": 0, "sent_back": 0}


def test_what_is_printed_counts_and_names_nothing(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    o = judged(w, {"case.2": "wrong", "case.4": "optional"})
    assert stashed(o)["checks"]["made_optional"] == 2
    assert fates(w) == {"demands": 4, "actions": 2, "optional": 1, "wrong": 1, "sent_back": 0}
    said = json.dumps(o)
    assert "demands" not in said and "sent_back" not in said  # the record's, as the rest of it is
    assert "case.2" not in said and "made up" not in said and TEST not in said
    assert [
        x for x in o["next"]["result"]["warnings"] if x.startswith("2 action(s) of the rubrics")
    ]


def test_a_word_of_his_on_what_is_not_on_the_list_counts_for_nothing(tmp_path, drafted):
    """He can neither add a demand nor bring an optional one back, nor say a thing of reasoning."""
    w = a_round(tmp_path, drafted)  # the test optional by its author
    begin(w)
    checked(w)
    more = [
        {"ruling": "stands", "item": x, "note": "made up"}
        for x in ("case.1", "case.2", "case.5", "case.9", "Q7", "")
    ]
    more += [{"ruling": "wrong", "item": "case.1", "note": "made up"}, {"ruling": "stands"}]
    mine = ruled(w.p("next"), "case")
    lines = mine + more + [{"end": True, "findings": 0}]
    write(w.p("next"), "item_check_case.jsonl", jsonl(lines))
    before = read(w.p("next"), "sealed_case.md")
    result = stashed(turn(w))
    assert read(w.p("next"), "sealed_case.md") == before
    assert fates(w)["demands"] == 3 and result["checks"]["findings"] == {"teach_only_key": 1}
    assert [cme.is_optional(e) for e in case_rubric(w)] == [False, True, False, False, True]


def test_of_two_rulings_on_one_action_the_last_that_can_be_read_counts(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    begin(w)
    checked(w)
    said = [("case.2", "perhaps"), ("case.4", "optional"), ("CASE.4 ", " Wrong"), ("case.4", 3)]
    more = [{"ruling": ruling, "item": item, "note": "made up"} for item, ruling in said]
    lines = ruled(w.p("next"), "case") + more + [{"end": True, "findings": 0}]
    write(w.p("next"), "item_check_case.jsonl", jsonl(lines))
    stashed(turn(w))
    assert made_optional(w) == ["case.4: wrong for this patient. made up"]


def test_an_element_that_accepts_either_of_two_positions_is_ruled_on_too(tmp_path, drafted):
    """Beside a main decision it becomes optional like another action; as the main decision it never does."""
    both = "either [cc1, cc2]: %sgive dranol, or wait a day :: Decide on dranol"
    w = a_round(tmp_path / "1", drafted, n4=both % "")
    stashed(judged(w, {"case.4": "optional"}))
    got = case_rubric(w)[RESTED - 1]
    assert cme.is_optional(got) and "either" not in got
    assert (got["element"], got["step"]) == ("give dranol, or wait a day", "Decide on dranol")
    w = a_round(tmp_path / "2", drafted, n3=both % "the decision: ")
    begin(w)
    assert asked(w)["case.3"]["main"] is True
    checked(w, {"case.3": "optional"})
    went_back(w, turn(w), "case")
    assert case_rubric(w)[TREATED - 1]["either"] == ["cc1", "cc2"]


def test_a_claim_that_only_what_is_optional_now_rested_on_sends_nothing_back(tmp_path, drafted):
    """A dose that its page gives otherwise goes back wherever it is cited (#925); here nobody asks for it."""
    line = "do [cc3]: a dose of dranol at night || weeks of fever :: Dranol at night"
    for n, (ruling, back) in enumerate((("optional", False), ("stands", True))):
        w = a_round(tmp_path / str(n), drafted, n4=line)
        dose = claim("cc3", statement="Dranol 10 mg is given at night.", kind="dose")
        path = w.p("next", "claims_case.jsonl")
        w.write("next/claims_case.jsonl", cme.read_text(path) + json.dumps(dose) + "\n")
        put_case(w, "case.4 teach", "He takes 10 mg at night [cc3].")
        o = judged(w, {"case.4": ruling}, cc3="changed")
        assert o["phase"] == ("prepare_revising" if back else "prepared")


def put_case(w, block, body):
    kit = read(w.p("next"), "kit_case.md")
    new = "<!-- block: %s -->\n%s\n<!-- /block -->" % (block, body)
    rx = r"<!-- block: %s -->\n.*?<!-- /block -->" % re.escape(block)
    kit, n = re.subn(rx, lambda _: new, kit, flags=re.S)
    assert n == 1
    write(w.p("next"), "kit_case.md", kit)


def test_a_finding_in_teaching_that_is_gone_is_settled_by_that_and_one_in_a_key_is_not(
    tmp_path, drafted
):
    said = "Torvin settles it every time [cc1]."
    for n, key in enumerate((False, True)):
        w = a_round(tmp_path / str(n), drafted, AS_DEMAND)
        put_case(w, "case.2 teach", said)
        if key:
            sealed = read(w.p("next"), "sealed_case.md")
            w.write("next/sealed_case.md", sealed.replace("Retune it [cc1].", said))
        begin(w)
        checked(w, {"case.2": "optional"})
        one = finding("overstated", "case.2 teach", said, item="case")
        path = w.p("next", "item_check_case.jsonl")
        write(w.p("next"), "item_check_case.jsonl", json.dumps(one) + "\n" + cme.read_text(path))
        o = turn(w)
        assert o["phase"] == ("prepare_revising" if key else "prepared")
        if not key:
            found = {"teach_only_key": 1, "advice": 1}  # the model answer names the test too (#941)
            assert o["next"]["result"]["checks"]["findings"] == found


# ---------------------------------------------------------------- a main decision


def a_best_answer(w):
    """Q1's rubric with its main decision as an action of its own, beside the best answer."""
    line = "- do [qc1]: the decision: tune the widget by hand || it hums :: Tune it\n- the reason"
    with_question(w, rubric=line)


@pytest.mark.parametrize("ruling", NOT_STANDING)
@pytest.mark.parametrize("what, item", [("case.3", "case"), ("Q2", "Q2"), ("Q1.1", "Q1")])
def test_a_main_decision_that_does_not_stand_goes_back_once_and_is_then_the_examiners(
    tmp_path, drafted, ruling, what, item
):
    w = a_round(tmp_path, drafted)
    a_best_answer(w)
    sealed = [read(w.p("next"), n) for n in cme.SEALED_FILES]
    o = went_back(w, judged(w, {what: ruling}), item)
    assert o["next"]["result"]["checks"]["findings"]["main_decision"] == 1
    assert o["next"]["result"]["contradicted"] == 1
    # it is never made optional, and its author is told what was said of it and what to do
    assert [read(w.p("next"), n) for n in cme.SEALED_FILES] == sealed
    brief = " ".join(brief_of(o).split())
    assert "The main decision does not stand for this patient** (`main_decision`)" in brief
    how = "wrong for this patient" if ruling == "wrong" else "not shown to be needed here"
    assert "%s: %s. made up: why it is so" % (what, how) in brief
    assert "write it on a decision that a claim says to take in such a patient" in brief
    # found again after the one revision, it is shown to the examiner as a key to correct
    mended(w.p("next"))
    o = turn(w)
    assert roles(o["next"]) == [("checker", True, None)]
    assert to_check(w, "case" if item == "case" else "questions") == [item]
    checked_again(w, {what: ruling})
    result = stashed(turn(w))
    assert result["contradicted"] == 1
    part = "case" if item == "case" else "questions"
    evidence = unpacked(w)["files"]["evidence_%s.md" % part]
    assert "**Status:** the main decision does not stand for this patient" in evidence
    assert (
        "**Score it:** by what its claims support for this patient, the key corrected" in evidence
    )
    assert "Keys contradicted: 1" in evidence
    (line,) = [x for x in cme.checks_flags(evidence)["%s model" % item] if "main decision" in x]
    assert "score it by what its claims support" in line and "grading.md §2.4" in line
    # each thing that the round asks for is counted once, whichever part was given him again
    assert fates(w) == {"demands": 4, "actions": 1, "optional": 0, "wrong": 0, "sent_back": 1}


def checked_again(w, rulings=None):
    """The re-check's checker, as `checked`: he is given claims, stems and items only where they changed."""
    for part in ("questions", "case"):
        rows = cme.checks_lines(w.p("next", "claims_to_check_%s.jsonl" % part))
        rows = [{"id": c["id"], "verdict": "confirmed"} for c in rows]
        write(w.p("next"), "claims_verdicts_%s.jsonl" % part, jsonl(rows))
        if not os.path.isfile(w.p("next", "solver_%s.jsonl" % part)):
            write(w.p("next"), "solver_%s.jsonl" % part, jsonl([{"end": True, "items": 0}]))
        said = ruled(w.p("next"), part, rulings) + [{"end": True, "findings": 0}]
        write(w.p("next"), "item_check_%s.jsonl" % part, jsonl(said))


@pytest.mark.parametrize("what", ["case.3", "Q2", "Q1.1"])
@pytest.mark.parametrize("line", [None, {"ruling": "yes"}])
def test_a_main_decision_without_a_ruling_is_a_fault_of_the_check(tmp_path, drafted, what, line):
    """Nothing is stashed and nothing goes back to the author: the check is not whole, and the checker is
    started again on that part's items."""
    w = a_round(tmp_path, drafted)
    a_best_answer(w)
    begin(w)
    checked(w, {what: line and dict(line, item=what)})
    r, out = w.finish(ok=False)
    assert r.returncode and cme.STOP_CHECKS in out["error"] and "item_check_" in out["error"]
    o = turn(w)
    assert o["phase"] == "prepare_checking" and roles(o["next"]) == [("checker", True, None)]
    (helper,) = o["next"]["helpers"]
    part = "case" if what.startswith("case") else "questions"
    steps = helper["brief"].split("Part ")[1:]
    assert [s.split(":")[0] for s in steps] == [part]
    assert "item (folder" in steps[0] and "claims " not in steps[0] and "solve " not in steps[0]
    checked(w)
    stashed(turn(w))


def test_a_best_answer_that_asks_for_more_than_the_decision_is_shown_to_the_examiner(
    tmp_path, drafted
):
    """Where the rubric has the decision as an action, that is ruled on by itself: what the best answer asks for
    beside it costs no mark, so the round does not go back for it."""
    w = a_round(tmp_path, drafted)
    a_best_answer(w)
    begin(w)
    got = asked(w, "questions")
    assert got["Q1.1"]["main"] is True and "main" not in got["Q1 best answer"]
    checked(w, {"Q1 best answer": "optional"})
    result = stashed(turn(w))
    assert result["contradicted"] == 0 and result["checks"]["findings"]["best_answer"] == 1
    flags = cme.checks_flags(unpacked(w)["files"]["evidence_questions.md"])["Q1 model"]
    assert any("the best answer asks for more than stands" in x for x in flags)
    # nor does it count as a demand of its own, or need a line: Q1.1, Q2 and the case's two do
    assert fates(w) == {"demands": 4, "actions": 1, "optional": 0, "wrong": 0, "sent_back": 0}
    w = a_round(tmp_path / "2", drafted)
    a_best_answer(w)
    result = stashed(judged(w, {"Q1 best answer": None}))
    assert "best_answer" not in result["checks"]["findings"]
    # and one that says the decision that fell in more words is no second fault
    w = a_round(tmp_path / "3", drafted)
    a_best_answer(w)
    o = went_back(w, judged(w, {"Q1.1": "wrong", "Q1 best answer": "wrong"}), "Q1")
    assert o["next"]["result"]["checks"]["findings"]["main_decision"] == 1
    assert "best_answer" not in o["next"]["result"]["checks"]["findings"]


def test_each_main_decision_of_a_case_is_named(tmp_path, drafted):
    w = a_round(
        tmp_path, drafted, n4="do [cc2]: the decision: a week of rest || he falls ill :: Rest"
    )
    o = went_back(w, judged(w, {"case.3": "wrong", "case.4": "optional"}), "case")
    assert fates(w)["sent_back"] == 2
    brief = brief_of(o)
    assert "case.3: wrong for this patient" in brief and "case.4: not shown to be needed" in brief


# ---------------------------------------------------------------- an item left without an action


DIAGNOSIS = "the decision: velkaritis, from the rash and the wrists :: Call it velkaritis"


def test_an_item_that_never_asked_for_an_action_does_not(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    with_rubric(
        w, lambda some: [DIAGNOSIS, "the fever :: F", "the wrists :: W", "why :: Y"] + some[4:]
    )
    begin(w)
    assert actions(w) == {}
    checked(w)
    stashed(turn(w))


# ---------------------------------------------------------------- with the one revision


def test_his_rulings_on_the_items_that_are_as_they_were_stand(tmp_path, drafted):
    """Q1 comes back: he is given what it asks for again, and nothing of the case, whose test stays optional; that
    the engine changed the case is no change of its author's."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    a_best_answer(w)
    begin(w)
    checked(w, {"case.2": "wrong", "Q1.1": "optional"})
    path = w.p("next", "item_check_questions.jsonl")
    nothing = {"ruling": "stands", "item": "Q9.1", "note": "made up: of no item that is there"}
    write(w.p("next"), "item_check_questions.jsonl", jsonl([nothing]) + cme.read_text(path))
    went_back(w, turn(w), "Q1")
    case = [read(w.p("next"), n) for n in ("sealed_case.md", "kit_case.md")]
    mended(w.p("next"), "Q1")
    o = turn(w)
    assert to_check(w) == ["Q1"] and to_check(w, "case") == []
    assert set(asked(w, "questions")) == {"Q1.1", "Q1 best answer"} and asked(w) == {}
    checked_again(w)
    stashed(turn(w))
    assert [read(w.p("next"), n) for n in ("sealed_case.md", "kit_case.md")] == case
    # what was made optional at the first check is still said, and counted once
    assert made_optional(w) == ["case.2: wrong for this patient. made up: why it is so"]
    assert fates(w) == {"demands": 5, "actions": 2, "optional": 0, "wrong": 1, "sent_back": 1}
    assert "put back" not in json.dumps(o)


def test_what_its_author_had_no_leave_to_change_keeps_its_ruling(tmp_path, drafted):
    """Q1 came back; he moved a word in the case too. It is put back (#926), and stands as it was ruled on."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    a_best_answer(w)
    went_back(w, judged(w, {"Q1.1": "optional"}), "Q1")
    mended(w.p("next"), "Q1")
    with_rubric(
        w, lambda some: some[:3] + [some[3].replace("a week of", "two weeks of")] + some[4:]
    )
    turn(w)
    checked_again(w)
    stashed(turn(w))
    assert [cme.is_optional(e) for e in case_rubric(w)] == [False, False, False, False, True]


def test_a_case_that_is_gone_since_is_its_authors_to_bring_back(tmp_path, drafted):
    """What was asked for in it is on the list; the step says what is missing, and does not fail on that."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    begin(w)
    checked(w)
    os.remove(w.p("next", "sealed_case.md"))
    o = turn(w)
    assert o["phase"] == "prepare_finishing" and roles(o["next"]) == [("author", True, None)]


def test_an_action_made_optional_is_not_brought_back_by_asking_for_it_again(tmp_path, drafted):
    """Its author may mend the item it stands in; the same action on the same support stays optional though the
    checker now lets it stand, and on other support it is ruled on anew."""
    for n, (support, counts) in enumerate(((LISTED, False), ("cc1", True))):
        w = a_round(tmp_path / str(n), drafted, AS_DEMAND)
        went_back(w, judged(w, {"case.2": "optional", "case.3": "optional"}), "case")
        put_back = AS_DEMAND.replace(LISTED, support)
        with_rubric(w, lambda some, x=put_back: some[:1] + [x] + some[2:])
        teach = "<!-- block: case.2 teach -->\nTorvin rises [cc1].\n<!-- /block -->\n"
        kit = read(w.p("next"), "kit_case.md")
        w.write("next/kit_case.md", kit.replace("## Blocks\n", "## Blocks\n" + teach))
        turn(w)
        assert "case.2" in asked(w)
        checked_again(w)
        result = stashed(turn(w))
        assert cme.is_optional(case_rubric(w)[MEASURED - 1]) is not counts
        assert ("case.2 teach" in blocks(w)) is counts
        assert result["checks"].get("made_optional", 0) == (0 if counts else 1)
        assert (
            fates(w)["optional"] == 1 and fates(w)["demands"] == 4
        )  # asked for twice, counted once


def test_a_finding_in_a_block_written_anew_is_read(tmp_path, drafted):
    """The name of a block that left the kit may be another's after the revision."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    went_back(w, judged(w, {"case.2": "optional", "case.3": "optional"}), "case")
    line = "do [cc1]: call the surgeon || the wrists stiffen :: Call the surgeon"
    with_rubric(w, lambda some: some[:1] + [line] + some[2:])
    said = "The surgeon always comes, 24 hours a day [cc1]."
    kit = read(w.p("next"), "kit_case.md")
    teach = "## Blocks\n<!-- block: case.2 teach -->\n%s\n<!-- /block -->\n" % said
    w.write("next/kit_case.md", kit.replace("## Blocks\n", teach))
    turn(w)
    checked_again(w)
    path = w.p("next", "item_check_case.jsonl")
    one = finding("overstated", "case.2 teach", said, item="case")
    write(w.p("next"), "item_check_case.jsonl", json.dumps(one) + "\n" + cme.read_text(path))
    assert stashed(turn(w))["checks"]["findings"]["overstated"] == 1


@pytest.mark.parametrize("step", ["turn", "finish-prepare"])
@pytest.mark.parametrize("what", ["its words", "its support"])
def test_an_action_that_is_another_by_now_is_not_covered_by_its_number(
    tmp_path, drafted, what, step
):
    """Between the check and the packing its author corrected what the lint stopped on, and moved a line, or named
    another claim for it."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    begin(w)
    checked(w)  # each stands
    was = "do [cc2]: a week of rest || "
    other = "do [cc2]: torvin again in a week || " if what == "its words" else was.replace("2", "1")
    with_rubric(w, lambda some: some[:3] + [some[3].replace(was, other)] + some[4:])
    assert other in read(w.p("next"), "sealed_case.md")
    if step == "turn":
        stashed(turn(w))
    else:
        assert w.finish()[1]["stashed"] is True
    assert [cme.is_optional(e) for e in case_rubric(w)] == [False, False, False, True, True]


def test_a_main_decision_that_is_another_by_now_is_ruled_on_as_it_stands(tmp_path, drafted):
    """What he said of it in other words settles nothing: he is asked again, and for nothing else twice."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    a_best_answer(w)
    begin(w)
    checked(w, {"case.2": "optional"})
    other = "do [cc1]: the decision: start dranol at night || weeks of fever :: Start dranol"
    with_rubric(w, lambda some: some[:2] + [other] + some[3:])
    o = turn(w)
    assert o["phase"] == "prepare_checking" and roles(o["next"]) == [("checker", True, None)]
    assert asked(w)["case.3"]["asks"].endswith("at night")
    assert {x["item"] for x in ruled_by_him(w, "case")} == {"case.2", "case.4", "case.4 teach 2"}
    turn(w)  # once more while he works: the same
    assert asked(w)["case.3"]["asks"].endswith("at night")
    checked(w, {"case.2": "optional", "Q1.1": "wrong"})
    went_back(w, turn(w), "Q1")
    # the case was checked as it now stands: with the revision of another item it is not given him again
    mended(w.p("next"), "Q1")
    turn(w)
    assert to_check(w) == ["Q1"] and to_check(w, "case") == []
    checked_again(w)
    stashed(turn(w))
    assert fates(w)["optional"] == 1


@pytest.mark.parametrize("what", ["Q2", "Q1 best answer"])
def test_a_keyed_option_or_best_answer_that_is_another_by_now_is_ruled_on_anew(
    tmp_path, drafted, what
):
    """A best answer is the main decision in a round whose author began before the form of #939: his rubric names
    none."""
    w = a_round(tmp_path, drafted) if what == "Q2" else written(tmp_path)
    if what == "Q2":
        with_question(w, "Correct: **B**. It tells it from a scald [qc1].", "Give dranol")
    begin(w)
    checked(w)
    sealed, was = read(w.p("next"), "sealed_questions.md"), "Give dranol"
    was = was if what == "Q2" else "Tune the widget by hand"
    w.write("next/sealed_questions.md", sealed.replace(was, "Send him home"))
    o = turn(w)
    assert o["phase"] == "prepare_checking" and roles(o["next"]) == [("checker", True, None)]
    assert asked(w, "questions")[what]["asks"].startswith("Send him home")
    assert what not in json.dumps(ruled_by_him(w))
    checked(w, {what: "wrong"})
    went_back(w, turn(w), what[:2])


def test_a_best_answer_beside_a_decision_that_is_another_by_now_starts_nobody(tmp_path, drafted):
    """It costs no mark, and what was said of the older one is not said of it."""
    w = a_round(tmp_path, drafted)
    a_best_answer(w)
    begin(w)
    checked(w, {"Q1 best answer": "optional"})
    sealed = read(w.p("next"), "sealed_questions.md")
    w.write("next/sealed_questions.md", sealed.replace("Tune the widget by hand", "Tune it"))
    assert "best_answer" not in stashed(turn(w))["checks"]["findings"]


def test_one_that_is_changed_after_the_re_check_is_given_him_as_it_stands(tmp_path, drafted):
    """Its author corrected what the lint stopped on. One start: of the item as it is now, and not of the older one."""
    w = a_round(tmp_path, drafted)
    a_best_answer(w)
    went_back(w, judged(w, {"Q1.1": "optional"}), "Q1")
    mended(w.p("next"), "Q1")
    turn(w)
    checked_again(w)
    sealed = read(w.p("next"), "sealed_questions.md")
    w.write(
        "next/sealed_questions.md", sealed.replace("tune the widget by hand", "tune it at dusk")
    )
    o = turn(w)
    assert o["phase"] == "prepare_revising" and roles(o["next"]) == [("checker", True, None)]
    assert asked(w, "questions")["Q1.1"]["asks"] == "the decision: tune it at dusk"
    assert "tune it at dusk" in read(w.p("next"), "items_to_check_questions.md")
    checked_again(w)
    stashed(turn(w))


def test_a_call_repeated_while_he_works_gives_him_the_same_list(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    begin(w)
    path = w.p("next", ASKED % "case")
    before = read(w.p("next"), ASKED % "case")
    os.utime(path, (1, 1))
    shutil.rmtree(w.store("data", "bank"))
    begin(w)
    assert read(w.p("next"), ASKED % "case") == before and os.path.getmtime(path) == 1


def test_the_packing_repeated_changes_nothing_more(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    begin(w)
    checked(w, {"case.2": "wrong"})
    w.finish()
    files = ["sealed_case.md", "kit_case.md", "evidence_case.md", "made_optional_case.jsonl"]
    files += [ASKED % "case", "item_check_case.jsonl"]
    once = [read(w.p("next"), n) for n in files]
    w.finish()
    turn(w)
    assert [read(w.p("next"), n) for n in files] == once
    assert fates(w) == {"demands": 4, "actions": 2, "optional": 0, "wrong": 1, "sent_back": 0}


def test_a_round_checked_before_there_were_rulings_is_packed_as_it_was(tmp_path, drafted):
    """The plugin was updated after the checker was done: nobody asked him, so nothing is taken away."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    checked(w)
    cme.note_prep_cost(w.path, begin=True)
    before = read(w.p("next"), "sealed_case.md")
    stashed(turn(w))
    assert not os.path.exists(w.p("next", ASKED % "case"))
    assert "demands" not in cost(w) and read(w.p("next"), "sealed_case.md") == before


def test_the_next_plans_round_starts_without_them(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    stashed(judged(w, {"case.2": "optional"}))
    names = [ASKED % "case", "made_optional_case.jsonl", "unruled_case.jsonl"]
    write(w.p("next"), names[-1], jsonl([{"id": "case.3", "asks": "made up"}]))
    assert all(os.path.isfile(w.p("next", n)) for n in names)
    cme.checks_clear(w.p("next"))
    assert not any(os.path.exists(w.p("next", n)) for n in names)


def test_a_lab_value_in_his_reason_sends_nothing_back(tmp_path, drafted):
    """The lint reads the evidence file too (rule 3); what he gives as a reason is no text of the round's."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    why = "a D-dimer of 0.8 mg/L is above its limit already"
    line = {"ruling": "optional", "item": "case.2", "note": why}
    put_case(w, "case.2 teach", "A D-dimer of 0.9 mg/L rises with it [cc1].")
    w.run("keys", w.p("next"), "--plan", w.p("next", "plan.json"), ok=False)  # he saw it there
    stashed(judged(w, {"case.2": line}))
    assert why in made_optional(w)[0]


# ---------------------------------------------------------------- what is kept


def asks_twice(w):
    """Q1 of a round of `written` with a main decision and two actions more, each with its teaching."""
    decided(w)
    sealed = read(w.p("next"), "sealed_questions.md")
    old = re.search(r"<!-- rubric: Q1 -->\n(.*?)\n<!-- /rubric -->", sealed, re.S).group(1)
    lines = (
        "do [qc1]: the decision: tune the widget by hand || it hums on :: Tune it by hand",
        "do [qc1]: oil the widget || it rusts :: Oil it",
        "do [qc1]: turn the widget || it sticks :: Turn it",
    )
    new = "\n".join("- " + x for x in lines)
    write(w.p("next"), "sealed_questions.md", sealed.replace(old, new))
    for n in (1, 2, 3):
        put(w, "Q1.%d teach" % n, "Widgets hum when cold [qc1].")


def test_the_usage_record_counts_what_became_of_what_a_round_asks_for(tmp_path):
    w = written(tmp_path)
    asks_twice(w)
    later(w, 1)
    begin(w)
    checker(w, rulings={"Q1.2": "optional", "Q1.3": "wrong", "Q2": "wrong"})
    went_back(w, turn(w), "Q2")
    assert cost(w)["sent_back"] == {"main_decision": 1}
    first = {"demands": 4, "actions": 2, "optional": 1, "wrong": 1, "sent_back": 1}
    assert cost(w)["demands"] == first  # Q1's three and Q2's keyed option
    mended(w.p("next"), "Q2")
    turn(w)
    checker(w)
    stashed(turn(w))
    assert cost(w)["demands"] == first  # what sent it back is kept, and nothing is counted twice
    kept = unpacked(w)["plan"]["prepared"]["cost"]
    assert kept["demands"] == first
    said = json.dumps(kept)
    assert not re.search(r"\bQ\d|widget|hum|made up", said)


def test_the_statistics_show_it_by_round_and_as_medians(tmp_path):
    counts = [
        {"demands": 12, "actions": 8, "optional": 2, "wrong": 0, "sent_back": 0},
        {"demands": 16, "actions": 12, "optional": 4, "wrong": 1, "sent_back": 1},
        {"demands": 14, "actions": 9, "optional": 6, "wrong": 0, "sent_back": 0},
    ]
    got = cme._prepared_medians([{"demands": c} for c in counts] + [{"minutes": 3}])
    assert got["prepared_demands"] == {
        **{"rounds": 3, "demands": 14, "actions": 9, "optional": 4},
        **{"wrong": 0, "sent_back": 0},
    }
    assert cme.prep_cost_problems({"demands": counts[0]}, "x") == []
    for bad in ({"demands": {"asked": 1}}, {"demands": {"optional": "two"}}, {"demands": 3}):
        assert len(cme.prep_cost_problems(bad, "x")) == 1, bad


# ---------------------------------------------------------------- the twin, played


@pytest.fixture(scope="module")
def stores(tmp_path_factory, drafted):  # noqa: F811
    """{the checker's ruling on the test: the store of a learner whose next round is the twin's with it}."""
    out = {}
    for ruling in NOT_STANDING:
        w = a_round(tmp_path_factory.mktemp("twin"), drafted, AS_DEMAND)
        stashed(judged(w, {"case.2": ruling}))
        w.publish()
        w.forget_job()
        out[ruling] = w.store()
    return out


def test_the_twin_reaches_the_learner_with_the_test_optional_and_it_costs_him_nothing(
    tmp_path, stores
):
    """Written as a supported action, on the strength of the claim that only lists it. Nobody had to object."""
    w = Twin(tmp_path / "w")
    shutil.copytree(stores["optional"], w.store())
    assert "demands" not in json.dumps(w.read_ledger())
    play_with_turn(w)
    form = elements(w)
    assert form[MEASURED - 1]["optional"] is True and "wrong" not in form[MEASURED - 1]
    assert "made up" not in json.dumps(form)  # why is the examiner's to read in the evidence file
    grade(w, {MEASURED: NOT_DONE, REPEATED: NOT_DONE})
    assert run(w, "turn", "--work", w.path)["phase"] == "feedback"
    said, plain = text(w), to_send(text(w))
    assert (
        "<!-- check: optional: case.2: measure torvin to confirm the velkaritis (not done" in said
    )
    assert "<!-- block: case.2 teach -->" not in said and "\u2717" not in said
    for bid, block in cme.parse_blocks(said, "draft.md")[0].items():
        if TEST in block.lower():
            assert "names something in what was set aside or is optional" in above(said, bid), bid
            plain = plain.replace(block, "")
    assert TEST not in plain.lower()
    run(w, "turn", "--work", w.path, "--sent", input=plain + "\n\n" + PROMPT)
    assert run(w, "turn", "--work", w.path)["phase"] == "reflection"
    w.publish()
    st = w.read_ledger()
    case = next(it for it in st["sessions"][-1]["items"] if it["type"] == "case")
    assert case["mastery"] == 5 and case["coding"]["errors"] == [] and st["gaps"] == []
    # what became of it is counted in his ledger now that the round is played, and names nothing
    run(w, "turn", "--work", w.path, "--label", "reflection", input="Nothing to add.")
    fill_reflection(w)
    assert run(w, "turn", "--work", w.path)["phase"] == "closed"
    w.publish()
    counts = {"demands": 4, "actions": 2, "optional": 1, "wrong": 0, "sent_back": 0}
    assert w.read_ledger()["sessions"][-1]["usage"]["prepared"]["demands"] == counts
    usage = json.loads(w.run("stats", "--work", w.path).stdout)["usage"]
    assert usage["last"][-1]["prepared"]["demands"] == counts
    (only,) = usage["by_settings"].values()
    assert only["prepared_demands"] == dict(counts, rounds=1)
    assert w.run_json("validate", w.store("data", "state.json"))["ok"] is True


@pytest.mark.parametrize("mark", ["hit", "not done"])
def test_an_action_found_wrong_for_the_patient_is_told_to_the_examiner_and_earns_nothing(
    tmp_path, stores, mark
):
    w = begun(tmp_path, stores["wrong"])
    answer(w, "questions", "case", "final")
    one = elements(w)[MEASURED - 1]
    assert one["optional"] is True and one["wrong"] == "made up: why it is so"
    assert all("wrong" not in e for n, e in enumerate(elements(w), 1) if n != MEASURED)
    grade(w, {MEASURED: {"mark": mark}, REPEATED: {"mark": "hit"}})
    out = draft(w)
    said = text(w)
    (line,) = [x for x in said.splitlines() if x.startswith("<!-- check: wrong for this patient: ")]
    assert "case.2: measure torvin" in line and "made up: why it is so; " in line
    assert ("no credit, and say in a line why not here" in line) is (mark == "hit")
    assert (out["wrong"], out["optional"]) == (1, 1)
    # done or not, it is no step of his answer that the message ticks off
    assert "Measure torvin" not in to_send(said)
    assert "- \u2713 Repeat torvin before discharge\n" in said  # as one that is only optional is
    save(w)
    kept = w.read_json("publish", "data", "sessions", "S0001.json")["demands"]
    assert (kept["optional"], kept["credited"]) == (2, 1)


def test_credit_for_what_is_wrong_lifts_no_item():
    it = {"key": "case", "rubric": [{"element": "the decision: x", "mark": "missed"}]}
    it["rubric"][0].update(asks="action", changes="something", without="y")
    extra = {"element": "z", "optional": True, "mark": "hit"}
    for wrong in ({}, {"wrong": "made up"}):
        some = dict(it, rubric=it["rubric"] + [dict(extra, **wrong)])
        assert cme.credit_lifts(some) is not bool(wrong)
        assert len(cme.elements_shown(some["rubric"])) == (1 if wrong else 2)


# ---------------------------------------------------------------- what the review of #940 found


def test_a_question_on_a_diagnosis_is_decided_by_it_and_its_best_answer_is_only_shown(
    tmp_path, drafted
):
    """`the decision: it hums`: no action, and the item's main decision all the same. A test that the best answer
    names beside it costs no mark, and sends nobody back."""
    w = a_round(tmp_path, drafted)
    begin(w)
    assert "main" not in asked(w, "questions")["Q1 best answer"]
    checked(w, {"Q1 best answer": "optional"})
    result = stashed(turn(w))
    assert result["checks"]["findings"]["best_answer"] == 1 and result["contradicted"] == 0
    flags = cme.checks_flags(unpacked(w)["files"]["evidence_questions.md"])["Q1 model"]
    assert any("the best answer asks for more than stands" in x for x in flags)


def an_older_check(w):
    """The checks of an engine that had no list: nobody was asked to rule on anything."""
    begin(w)
    checked(w)
    for part in ("questions", "case"):
        os.remove(w.p("next", ASKED % part))
        rows = cme.checks_lines(w.p("next", "item_check_%s.jsonl" % part))
        write(
            w.p("next"),
            "item_check_%s.jsonl" % part,
            jsonl([x for x in rows if "ruling" not in x]),
        )


def test_an_update_between_the_send_back_and_the_re_check_takes_nothing_and_starts_nobody_twice(
    tmp_path, drafted
):
    """Only what came back is on a list. The rest was checked by an engine that asked for no ruling."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    an_older_check(w)
    path = w.p("next", "item_check_questions.jsonl")
    one = {"kind": "second_answer", "item": "Q1", "block": "Q1 model", "note": "made up"}
    write(w.p("next"), "item_check_questions.jsonl", jsonl([one]) + cme.read_text(path))
    went_back(w, turn(w), "Q1")
    before = read(w.p("next"), "sealed_case.md"), read(w.p("next"), "kit_case.md")
    mended(w.p("next"), "Q1")
    turn(w)
    assert asked(w) == {} and set(asked(w, "questions")) == {"Q1 best answer"}
    checked_again(w)
    stashed(turn(w))
    assert (read(w.p("next"), "sealed_case.md"), read(w.p("next"), "kit_case.md")) == before
    assert fates(w) == {"demands": 0, "actions": 0, "optional": 0, "wrong": 0, "sent_back": 0}


def test_an_item_of_which_he_was_given_nothing_is_not_asked_about():
    """Two questions of one part, of which the re-check listed one: the other has no fate, and needs no ruling."""
    line = "<!-- rubric: Q%d -->\n- do [qc1]: the decision: oil it || it rusts :: Oil it\n<!-- /rubric -->\n"
    asks = "the decision: oil it"
    row = {"id": "Q1.1", "asks": asks, "support": [{"id": "qc1"}]}
    got = cme.demands_ruled(line % 1 + line % 2, [row], [])
    assert [d["id"] for d in got] == ["Q1.1"] == [d["id"] for d in cme.unruled(got)]


def test_a_checker_who_gives_no_ruling_is_started_once_more_and_no_third_time(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    begin(w)
    checked(w, {"case.3": None})
    for _ in range(2):  # asked again while he works: the same start, and no new fault
        o = turn(w)
        assert o["phase"] == "prepare_checking" and roles(o["next"]) == [("checker", True, None)]
    checked(w, {"case.3": None})
    sealed = read(w.p("next"), "sealed_case.md")
    result = stashed(turn(w))
    # as its author wrote it, and the examiner knows
    assert read(w.p("next"), "sealed_case.md") == sealed and result["revise"] is False
    assert result["checks"]["findings"]["unruled"] == 1 and result["contradicted"] == 0
    flags = cme.checks_flags(unpacked(w)["files"]["evidence_case.md"])["case model"]
    assert any("did not say whether the main decision stands" in x for x in flags)


def test_one_started_before_the_list_was_there_is_asked_once_more_before_anything_is_taken(
    tmp_path, drafted
):
    """The plugin was updated while he worked: no ruling at all in his file is no word on any action."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    with_rubric(w, lambda some: [DIAGNOSIS] + some[1:2] + ["the fever :: F"] + some[3:])
    begin(w)
    checked(w, {"case.2": None, "case.4": None})
    o = turn(w)
    assert o["phase"] == "prepare_checking" and roles(o["next"]) == [("checker", True, None)]
    checked(w)
    stashed(turn(w))
    assert made_optional(w) == []


@pytest.mark.parametrize(
    "name", ["case.2: measure torvin", "`case.2`", "case.2.", "case.2 - measure torvin"]
)
def test_a_name_that_says_more_than_the_id_is_read(tmp_path, drafted, name):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    line = {"ruling": "stands", "item": name, "note": "made up"}
    stashed(judged(w, {"case.2": line}))
    assert made_optional(w) == []


def test_an_item_named_alone_is_read_only_where_it_has_one_line():
    ids = ["q1 best answer", "q2", "case.2", "case.22"]
    assert cme.ruling_on("Q1", ids) == "q1 best answer" and cme.ruling_on("Q2", ids) == "q2"
    assert cme.ruling_on("case.22: x", ids) == "case.22"
    assert cme.ruling_on("Q1 best answer: x", ["q1", *ids]) == "q1 best answer"
    assert [cme.ruling_on(x, ids) for x in ("case", "case.3", "case.222", "", "Q")] == [None] * 5


def test_a_line_that_is_a_finding_and_a_ruling_is_read_as_both(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    one = finding("second_answer", "case model", "x", item="case.3")
    line = dict(one, ruling="stands", item="case.3")
    o = judged(w, {"case.3": line})
    went_back(w, o, "case")
    assert o["next"]["result"]["checks"]["findings"]["second_answer"] == 1


def test_an_item_whose_named_diagnosis_stands_is_sound_without_an_action(tmp_path, drafted):
    """Every action of it became optional. The diagnosis is its main decision, and nothing is wrong with it."""
    w = a_round(tmp_path, drafted, AS_DEMAND)
    with_rubric(w, lambda some: [DIAGNOSIS] + some[1:2] + ["the fever :: F"] + some[3:])
    result = stashed(judged(w, {"case.2": "optional", "case.4": "wrong"}))
    assert result["revise"] is False and "no_action" not in result["checks"]["findings"]
    assert result["checks"]["made_optional"] == 2


def test_a_name_in_quotes_is_read_after_the_revision_of_another_item_too(tmp_path, drafted):
    w = a_round(tmp_path, drafted, AS_DEMAND)
    a_best_answer(w)
    line = {"ruling": "stands", "item": "`case.2`", "note": "made up"}
    went_back(w, judged(w, {"case.2": line, "Q1.1": "wrong"}), "Q1")
    mended(w.p("next"), "Q1")
    turn(w)
    checked_again(w)
    stashed(turn(w))
    assert made_optional(w) == []


def test_a_ruling_that_came_with_a_finding_is_on_its_words_as_well(tmp_path, drafted):
    """The finding stays when the decision is another by now; the ruling on the older words does not."""
    w = a_round(tmp_path, drafted)
    begin(w)
    one = {"kind": "teach_only_key", "block": "case model", "item": "case.3", "note": "made up"}
    checked(w, {"case.3": dict(one, ruling="stands")})
    other = "do [cc1]: the decision: start dranol at night || weeks of fever :: Start dranol"
    with_rubric(w, lambda some: some[:2] + [other] + some[3:])
    assert turn(w)["phase"] == "prepare_checking"
    assert [x for x in cme.checks_lines(w.p("next", "item_check_case.jsonl")) if "kind" in x] == [
        one
    ]


def test_at_the_re_check_too_he_is_started_once_more_for_a_ruling(tmp_path, drafted):
    w = a_round(tmp_path, drafted)
    a_best_answer(w)
    went_back(w, judged(w, {"Q1.1": "optional"}), "Q1")
    mended(w.p("next"), "Q1")
    turn(w)
    for n in range(2):
        checked_again(w, {"Q1.1": None})
        o = turn(w)
        assert o["phase"] == ("prepared" if n else "prepare_revising")
    assert stashed(o)["checks"]["findings"]["unruled"] == 1
