# SPDX-License-Identifier: MIT
"""Issue #924: a style finding that the author's last check (`keys`) showed, on text not changed
since, does not send the round back; it is accepted and counted. On changed text, or never shown, it
goes back as before, and so do the lint's blocking problems. The tests run what the author and the
assistant run and read what is printed, written and published. All text is made up."""

import os

import pytest

from test_author_claims import decided
from test_claims_checks import FAULTS, checks, drafted
from test_finish_prepare import edit
from test_guideline_tags import Learner, lines
from test_helper_record import a_judgement_in_a_blank, cost, in_the_case, ledger_with
from test_turn_prepare import turn

LEFT = "accepted as the author left it: "


@pytest.fixture
def learner(tmp_path):
    w = Learner(tmp_path / "w").setup(tmp_path)
    turn(w, "--store", w.store())
    w.draft(lines(w.listed()))
    return w


def last_check(w):
    """The author's last step, as author.md §4 says it."""
    return w.run_json("keys", w.p("next"), "--plan", w.p("next", "plan.json"))


def left_alone(out):
    return [x for x in out["next"]["result"].get("warnings") or [] if x.startswith(LEFT)]


def a_unit(w):
    in_the_case(w, "D-dimer 0.8 mg/L.")


def an_abbreviation(w):
    in_the_case(w, "The QXZ was high.")


def two_time_anchors(w):
    in_the_case(w, "It began 6 hours ago, on day 3 of the stay.")


def two_time_anchors_in_a_question(w):
    in_question(w, 2, "It began 6 hours ago, on day 3 of the stay.")


def in_question(w, n, text):
    edit(w, "sealed_questions.md", "\nQ%d. " % n, "\nQ%d. %s " % (n, text))


FINDINGS = [a_unit, an_abbreviation, two_time_anchors, a_judgement_in_a_blank]


@pytest.mark.parametrize("plant", FINDINGS + [two_time_anchors_in_a_question])
def test_a_finding_seen_and_left_alone_is_accepted_and_counted(learner, plant):
    plant(learner)
    assert len(last_check(learner)["review"]) == 1
    out = turn(learner)
    assert out["phase"] == "prepared" and len(left_alone(out)) == 1
    assert cost(learner)["accepted"] == 1 and cost(learner)["sent_back"] == {}
    assert not os.path.exists(learner.p("next", "lint.md"))  # nothing left for the author


@pytest.mark.parametrize("plant", FINDINGS)
def test_a_finding_never_shown_goes_back(learner, plant):
    last_check(learner)  # before the fault was written
    plant(learner)
    assert turn(learner)["phase"] == "prepare_revising"
    turn(learner)
    assert "accepted" not in cost(learner) and sum(cost(learner)["sent_back"].values()) == 1


@pytest.mark.parametrize(
    "plant, file, old, new",
    [
        (a_unit, "sealed_case.md", "0.8 mg/L.", "0.8 mg/L. A line more."),
        (an_abbreviation, "sealed_case.md", "The QXZ was", "The QXZ then was"),
        (two_time_anchors, "sealed_case.md", "It began", "It all began"),
        (a_judgement_in_a_blank, "kit_case.md", "{{c1::", "Now {{c1::"),
    ],
)
def test_the_same_finding_on_text_changed_after_the_check_is_new(learner, plant, file, old, new):
    plant(learner)
    last_check(learner)
    edit(learner, file, old, new)
    out = turn(learner)
    assert out["phase"] == "prepare_revising" and not left_alone(out)
    assert os.path.exists(learner.p("next", "lint.md"))


def test_a_change_in_another_question_leaves_the_finding_accepted(learner):
    in_question(learner, 1, "The QXZ was high 6 hours ago, on day 3 of the stay.")
    last_check(learner)
    in_question(learner, 2, "A line more.")
    an_abbreviation(learner)  # already met in question 1: no finding of its own
    assert turn(learner)["phase"] == "prepared" and cost(learner)["accepted"] == 2


def test_a_change_in_another_paragraph_of_a_kit_leaves_a_lab_value_accepted(learner):
    path = os.path.join("next", "kit_case.md")
    with open(learner.p(path), encoding="utf-8") as fh:
        kit = fh.read()
    learner.write(path, kit + "\n\nThe D-dimer was 0.8 mg/L.\n\nWidgets rattle.\n")
    last_check(learner)
    edit(learner, "kit_case.md", "Widgets rattle.", "Widgets seldom rattle.")
    assert turn(learner)["phase"] == "prepared" and cost(learner)["accepted"] == 1


def test_a_round_planned_anew_starts_with_nothing_shown(learner):
    an_abbreviation(learner)
    last_check(learner)
    os.remove(learner.p("next", "plan.json"))
    assert turn(learner)["phase"] == "prepare_writing"
    assert not os.path.exists(learner.p("next", "lint_seen.json"))


def test_only_the_new_finding_goes_to_the_author(learner):
    in_question(learner, 1, "The QXZ was high.")
    last_check(learner)
    in_the_case(learner, "The WVJ was low.")
    assert turn(learner)["phase"] == "prepare_revising"
    with open(learner.p("next", "lint.md"), encoding="utf-8") as fh:
        text = fh.read()
    assert "WVJ" in text and "QXZ" not in text
    turn(learner)
    got = cost(learner)
    assert got["accepted"] == 1 and got["sent_back"] == {"abbreviation": 1}


def test_the_last_check_counts_not_an_earlier_one(learner):
    an_abbreviation(learner)
    last_check(learner)
    edit(learner, "sealed_case.md", "The QXZ was high.", "It was high.")
    assert last_check(learner)["review"] == []
    edit(learner, "sealed_case.md", "It was high.", "The QXZ was high.")
    assert turn(learner)["phase"] == "prepare_revising"


def test_a_blocking_problem_the_check_showed_still_stops_the_round(learner):
    a_unit(learner)
    edit(learner, "sealed_case.md", "D-dimer 0.8 mg/L.", "D-dimer 0.8 mg/L. D-dimer units.")
    r = learner.run("keys", learner.p("next"), "--plan", learner.p("next", "plan.json"), ok=False)
    assert r.returncode == 1
    out = turn(learner)
    assert out["phase"] == "prepare_finishing" and out["next"]["helpers"][0]["role"] == "author"
    assert not os.path.exists(learner.p("publish", "data", "prepared.json"))


def test_a_note_that_cannot_be_read_has_shown_nothing(learner):
    an_abbreviation(learner)
    last_check(learner)
    learner.write(os.path.join("next", "lint_seen.json"), "{")
    assert turn(learner)["phase"] == "prepare_revising"


def test_what_the_check_showed_is_noted_without_its_content(learner):
    an_abbreviation(learner)
    last_check(learner)
    with open(learner.p("next", "lint_seen.json"), encoding="utf-8") as fh:
        text = fh.read()
    assert "QXZ" not in text and "sealed" not in text


def test_with_claims_first_another_fault_sends_back_and_the_accepted_one_stays_counted(tmp_path):
    w = drafted(tmp_path)
    decided(w)
    an_abbreviation(w)
    last_check(w)
    turn(w)
    checks(w.p("next"), **FAULTS)
    assert turn(w)["phase"] == "prepare_revising"
    got = w.read_json("next", "prep_cost.json")
    assert got["accepted"] == 1 and "abbreviation" not in got["sent_back"]


def test_the_ledger_takes_the_count_and_stats_shows_it(tmp_path):
    w = ledger_with(
        tmp_path,
        {"minutes": 9, "sent_back": {}, "accepted": 2},
        {"minutes": 9, "sent_back": {}},
        {"minutes": 9, "sent_back": {"unit": 1}, "accepted": 1},
    )
    assert w.run_json("validate", w.store("data", "state.json"))["ok"] is True
    med = next(iter(w.run_json("stats", "--work", w.path)["usage"]["by_settings"].values()))
    assert med["prepared_sent_back"]["accepted"] == 3
    bad = ledger_with(tmp_path / "bad", {"accepted": "two"})
    r = bad.run("validate", bad.store("data", "state.json"), ok=False)
    assert r.returncode != 0 and "accepted is not" in r.stdout + r.stderr
