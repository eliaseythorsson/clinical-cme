# SPDX-License-Identifier: MIT
"""The simulation's blinding check and its two known false positives (issue #132 item 4): a topic
label found only as a component of a standard score that the message names, and the case's own
topic label inside the case's own presented text, are listed to review instead of as leaks.
Everything else still fails. Scripted rounds, as in test_simulation.py: no LLM anywhere."""

import re

import pytest

from test_sim_standards import simulate
from test_simulation import Script

HF = re.compile(r"heart\s+failure", re.I)


@pytest.mark.parametrize(
    "text, want",
    [
        ("CHA2DS2-VASc 3 (congestive heart failure, hypertension, age).", ["CHA2DS2-VASc"]),
        ("Her CHA₂DS₂-VASc score counts stroke or heart failure.", ["CHA2DS2-VASc"]),
        (
            "Glasgow-Blatchford score: urea, pulse, cardiac failure, heart failure.",
            ["Glasgow-Blatchford"],
        ),
        ("She has heart failure.", []),  # no score named
        ("HAS-BLED is 2 (hypertension, alcohol). She has heart failure.", []),  # not its component
        (
            "CHA2DS2-VASc 3 (congestive heart failure). " + "x" * 400 + " Treat her heart failure.",
            [],  # a second hit far from the score
        ),
    ],
)
def test_a_label_only_inside_a_named_scores_components(text, want):
    assert simulate.score_components(text, HF) == want


def test_the_scores_are_listed_in_one_place_with_their_components():
    for name, (_rx, parts) in simulate.SCORE_COMPONENTS.items():
        assert simulate.SCORE_RES[name].search(name.replace("-", "")) or name in ("Wells",)
        assert parts and all(p == p.lower() for p in parts)


@pytest.mark.parametrize(
    "text, want",
    [
        ("A 60-year-old man with heart failure with reduced ejection fraction.", True),
        ("**History:** heart failure with reduced ejection fraction, on bisoprolol.", True),
        ("Your next case is on heart failure.", False),
        ("Heart failure", False),  # a bare heading: not shown in the case's own words
    ],
)
def test_a_label_inside_the_cases_own_presented_text(text, want):
    shown = (
        "Case A 60-year-old man with heart failure with reduced ejection fraction, on bisoprolol. "
        "History: heart failure with reduced ejection fraction, on bisoprolol."
    )
    assert simulate.in_presented_text(text, HF, shown) is want


def blinding(tmp_path, *faults):
    _, rep = Script(tmp_path, faults).play().report()
    return rep["checks"]["blinding"]


def labels(b, part="case"):
    return [
        (f["level"], f.get("why"))
        for f in b["findings"]
        if f["kind"] == "topic label" and f["part"] == part
    ]


def test_a_score_component_in_a_stem_is_listed_to_review(tmp_path):
    b = blinding(tmp_path, "heart_failure_case", "score_in_stem")
    assert b["ok"] is True and b["leaks"] == 0
    assert labels(b) == [("warn", "score component (CHA2DS2-VASc)")]


def test_the_case_naming_its_own_topic_in_its_history_is_listed_to_review(tmp_path):
    b = blinding(tmp_path, "heart_failure_case", "case_names_its_topic")
    assert b["ok"] is True and b["leaks"] == 0
    assert labels(b) == [("warn", "the case's own presented text")]


@pytest.mark.parametrize("fault", ["topic_in_stem", "topic_in_feedback"])
def test_the_cases_topic_anywhere_else_still_leaks(tmp_path, fault):
    b = blinding(tmp_path, "heart_failure_case", fault)
    assert b["ok"] is False and b["leaks"] >= 1
    assert ("fail", None) in labels(b)
