# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Issue #943 (spec #936): an MCQ needs two wrong options that would tempt a competent doctor, and no datum
nobody would have. The solver names both before he knows the key, the item checker holds them against the key,
and the question alone goes back, once; found again, the examiner scores it as a flawed one. Each test plays the
helpers by writing their files, runs `turn --prepare`, and reads what is printed, written and published.
Widgets throughout."""

import json
import os
import re

import pytest

from conftest import SKILL
from examples import cme
from test_briefs import USUAL, author
from test_claims_checks import jsonl, read, write
from test_judged_style import in_question
from test_mend_only_faulty import brief_of, edit, finished, named, sent_back, to_check
from test_narrowed_sentence import above, checker, cost, finding, put, shown, written
from test_round_cost import unpacked
from test_turn_prepare import roles, turn

MCQ = "Q2"  # of the example round; its key is B
KINDS = ("weak_options", "unreal_datum")
TEMPTS = [{"option": o, "why": "made up: one can think so"} for o in "AC"]


def reference(name):
    with open(os.path.join(SKILL, "references", name), encoding="utf-8") as fh:
        return fh.read()


def flat(text):
    return " ".join(text.split())


def judge(w, tempting, unrealistic="", others=(), defensible=()):
    """The round's checker at work: what he wrote of the MCQ when he solved it blind, and then his findings,
    read from that and the key by the rule of item_check.md. `defensible`: of what he named, what he judges
    right as well."""
    sealed = read(w.p("next"), "sealed_questions.md")
    right = re.search(r"SEALED KEY %s: (\w)" % MCQ, sealed).group(1)
    wrong = {x["option"] for x in tempting} | set(others)
    found = [finding("second_answer", "Q2 model", item=MCQ) for _ in defensible]
    if len(wrong - {right} - set(defensible)) < 2:
        found.append(finding("weak_options", "Q2 model", item=MCQ))
    if unrealistic:
        found.append(finding("unreal_datum", "Q2 model", item=MCQ))
    checker(w, findings=found)
    name = "solver_questions.jsonl"
    rows = cme.checks_lines(w.p("next", name))
    said = {"other_answers": list(others), "tempting": tempting, "unrealistic": unrealistic}
    write(w.p("next"), name, jsonl([dict(x, **said) if x.get("item") == MCQ else x for x in rows]))


# ---- what goes back, and what does not


def test_a_question_with_three_foolish_options_is_sent_back_once(tmp_path):
    w = written(tmp_path)
    assert turn(w)["phase"] == "prepare_checking"
    judge(w, [])
    o = turn(w)
    assert o["phase"] == "prepare_revising" and roles(o["next"]) == [("author", True, None)]
    assert named(w) == [MCQ] and cost(w)["sent_back"] == {"weak_options": 1}
    in_question(w, 2, "It is cold.")
    o = turn(w)
    assert roles(o["next"]) == [("checker", True, None)] and to_check(w) == [MCQ]
    # the stem that changed is solved blind again, alone
    stems = read(w.p("next"), "stems_questions.md")
    assert "Example stem 2" in stems and "Example stem 1" not in stems and "SEALED" not in stems
    judge(w, [])  # no better
    o = turn(w)
    assert o["phase"] == "prepared" and o["next"]["result"]["stashed"] is True
    assert cost(w)["sent_back"] == {"weak_options": 1}


@pytest.mark.parametrize("others", [(), ("C",)])
def test_a_question_with_two_tempting_options_is_not(tmp_path, others):
    """Nor one whose second is an answer that the solver would defend and the key rules out."""
    w = written(tmp_path)
    turn(w)
    judge(w, TEMPTS[:1] if others else TEMPTS, others=others)
    o = turn(w)
    assert o["phase"] == "prepared" and cost(w)["sent_back"] == {}
    assert above(w, "Q2 model") == []


def test_a_datum_nobody_would_have_sends_the_question_back_under_its_own_kind(tmp_path):
    w = written(tmp_path)
    turn(w)
    judge(w, TEMPTS, unrealistic="made up: the hum was measured last spring, which nobody does")
    o = turn(w)
    assert o["phase"] == "prepare_revising" and cost(w)["sent_back"] == {"unreal_datum": 1}
    assert named(w) == [MCQ] and "`unreal_datum`" in brief_of(o)


def test_an_option_that_is_right_too_stays_a_second_answer_and_is_not_counted_as_tempting(tmp_path):
    w = written(tmp_path)
    turn(w)
    judge(w, TEMPTS, defensible=("C",))
    turn(w)
    assert cost(w)["sent_back"] == {"second_answer": 1, "weak_options": 1}


def test_it_goes_back_alone_and_the_other_items_are_as_they_were(tmp_path):
    w = written(tmp_path)
    sent_back(w, finding("weak_options", "Q2 model", item=MCQ))
    before = read(w.p("next"), "kit_questions.md")
    edit(w, "sealed_questions.md", "stem 2. A) one B) two C) three", "stem 2. A) six B) two C) ten")
    put(w, "Q1.1 teach", "Widgets seldom hum [qc1].")
    turn(w)
    assert to_check(w) == [MCQ] and to_check(w, "case") == []
    assert read(w.p("next"), "kit_questions.md") == before
    finished(w)
    assert "A) six B) two C) ten" in unpacked(w)["files"]["sealed_questions.md"]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("block", ["Q1 model", "case model"])
def test_an_item_without_options_does_not_go_back_for_them(tmp_path, kind, block):
    """A focused question and the case have none: the examiner is shown what was written, as of any kind that
    the engine does not take."""
    w = written(tmp_path)
    turn(w)
    checker(w, findings=[finding(kind, block)])
    o = turn(w)
    assert o["phase"] == "prepared" and cost(w)["sent_back"] == {}
    assert o["next"]["result"]["checks"]["findings"] == {}
    assert sum(o["next"]["result"]["checks"]["unknown_kinds"].values()) == 1


# ---- found again


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("block", ["Q2 model", "Q2 stem", None])
def test_found_again_the_examiner_is_told_to_score_it_as_a_flawed_question(tmp_path, kind, block):
    """Above the block that every MCQ's feedback has, wherever the checker placed it, and in the evidence file,
    which is read before the marks are set."""
    w = written(tmp_path)
    one = finding(kind, block, item=MCQ)
    sent_back(w, one)
    assert "Score it" not in read(w.p("next"), "evidence_questions.md")  # he has it to mend first
    in_question(w, 2, "It is cold.")
    turn(w)
    o = finished(w, [one])
    assert o["next"]["result"]["checks"]["findings"] == {kind: 1}
    (line,) = above(w, "Q2 model")
    assert cme.ITEM_FINDINGS[kind][1] in line and "correct or qualify" not in line
    assert "score it as a flawed question (grading.md §2.4)" in line and "no gap" in line
    assert "**Score it:** as a flawed question" in shown(w)


def test_another_finding_is_corrected_as_before(tmp_path):
    w = written(tmp_path)
    one = finding("second_answer", "Q2 model", item=MCQ)
    sent_back(w, one)
    in_question(w, 2, "It is cold.")
    turn(w)
    finished(w, [one])
    (line,) = above(w, "Q2 model")
    assert "correct or qualify it here" in line and "Score it" not in shown(w)


def test_nothing_printed_says_what_was_found(tmp_path):
    w = written(tmp_path)
    o = sent_back(w, finding("weak_options", "Q2 model", item=MCQ))
    text = json.dumps(o)
    assert not re.search(r"\bQ\d", text) and "made up" not in text


# ---- the briefs


@pytest.mark.parametrize("kind", KINDS)
def test_the_author_who_mends_it_has_the_rules_for_an_mcq(tmp_path, kind):
    w = written(tmp_path)
    brief = flat(brief_of(sent_back(w, finding(kind, "Q2 model", item=MCQ))))
    assert "## 6. MCQs" in brief and "a team would have at that point" in brief
    assert "## 11. Focused questions" not in brief
    other = {"weak_options": "options tempt (", "unreal_datum": "datum nobody would have ("}
    assert [k for k in KINDS if other[k] in brief] == [kind]
    (tmp_path / "other").mkdir()
    w = written(tmp_path / "other")
    brief = brief_of(sent_back(w, finding("second_answer", "Q2 model", item=MCQ)))
    assert "<!-- question_design.md -->" not in brief and "## 6. MCQs" not in brief


@pytest.mark.parametrize("mcqs", [0, 1])
def test_the_author_of_a_round_without_an_mcq_is_not_given_them(tmp_path, mcqs):
    plan = dict(USUAL, counts=dict(USUAL["counts"], mcqs=mcqs))
    brief = author(tmp_path, plan)
    assert ("## 6. MCQs" in brief) is bool(mcqs) and "## 11. Focused questions" in brief


def test_the_solver_is_asked_before_he_knows_the_key_and_not_told_what_a_short_list_does(tmp_path):
    """His brief is the blind step's. That two are needed stands only in the file opened after it."""
    w = written(tmp_path)
    o = turn(w)
    first = flat(brief_of(o))
    assert "**tempting**" in first and "**unrealistic**" in first
    assert "An honest short list is wanted, or an empty one" in first
    assert "goes under other answers, not here" in first  # tempting is not defensible
    after = flat(read(w.p("next"), "brief_checker_after.md"))
    for said in ("weak_options", "unreal_datum", "fewer than two wrong options"):
        assert said not in first and said in after
    stems = read(w.p("next"), "stems_questions.md")
    assert "Example stem 2" in stems and "SEALED" not in stems


def test_the_solver_writes_the_fields_the_item_checker_reads():
    (line,) = re.findall(r'^\{"item".*\}$', reference("solver.md"), re.M)
    row = json.loads(line)
    assert set(row["tempting"][0]) == {"option", "why"} and isinstance(row["unrealistic"], str)
    for field in ("tempting", "unrealistic", "other_answers"):
        assert "`%s`" % field in reference("item_check.md")


def test_the_author_is_asked_for_the_same():
    """Both are in the rules for writing an MCQ, so that fewer come back."""
    mcq = flat(reference("question_design.md").split("## 6.")[1].split("## 11.")[0])
    assert "Each result in the stem is one a team would have at that point" in mcq
    assert "at least two of them tempting" in mcq
