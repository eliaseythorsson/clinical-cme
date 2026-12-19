# SPDX-License-Identifier: MIT
"""Issue #668: feedback teaches the point for this patient, a recommendation's grade at most once a
point (feedback_guide.md §3). The lint warns on a prepared block that states more than one graded
recommendation, and `save` on a paragraph of the feedback as sent that does; never a stop.
Text here is made up: widgets, never guideline text."""

import pytest

from examples import cme

COUNTS = [
    ("Tune widgets weekly (strong recommendation, moderate-quality evidence).", 1),
    ("Tune widgets weekly (Class I, LOE A) and oil them (Class IIa, LOE B-R).", 2),
    ("Tune widgets (strong, low) [qc1]. Oil them (conditional, very low) [qc2].", 2),
    ("Widget rule 4.2 (level of evidence B) says tune weekly.", 1),
    ("Tune weekly, a strong recommendation on very low-quality evidence.", 1),
    ("Tune (grade 1B). Oil (2C).", 2),
    ("Spanners (A-II) and oil (BIII).", 2),
    ("Tune weekly (COR 1). Oil monthly (COR 2a).", 2),
    # no grade: a class of widget or of drug, a figure's panel, a source line
    ("A class II widget hums. NYHA class III. Class I spanners.", 0),
    ("See panel (1a) and panel (2b).", 0),
    ("Source: Widget Society 2024, Class I, level A, strong recommendation.", 0),
    # ordinary words around a grade's (#673 review): quality of care, a sign, a class of thing
    ("Start high-quality widget care. Continue high-quality spanner work.", 0),
    ("Hum (weak) on the left. Grip (weak bilaterally).", 0),
    ("Widget obesity (class III, BMI 42).", 0),
    ("Widget shock (class II shock).", 0),
    ("Spanners (Class III agents such as oil).", 0),
    # a class followed by a level that is not one of evidence (#682): a class of drug
    ("Spanners are Class III, level of care differs. Oil (class II, level of care 2).", 0),
    ("Tune weekly: Class I, level B. Oil (class IIa, level of evidence C).", 2),
]


@pytest.mark.parametrize("text, n", COUNTS)
def test_graded_recommendations_are_counted_by_the_simple_rule(text, n):
    assert cme.graded_recommendations(text) == n


def kit(block):
    return {
        "kit_questions.md": "## Q1\n<!-- block: Q1 missed -->\n%s\n<!-- /block -->\n"
        "<!-- block: Q1 reveal -->\n(Class I) and (Class IIa).\n<!-- /block -->\n" % block
    }


def test_the_lint_warns_on_two_grades_in_one_block_and_names_no_content():
    two = "Tune widgets weekly (Class I, level A).\nOil them monthly (strong recommendation)."
    notes = cme.grade_problems(kit(two))
    assert notes == [
        "kit_questions.md, block Q1 missed: 2 graded recommendations; teach the point and give a "
        "grade at most once, where it changes how firmly to hold it "
        "(references/feedback_guide.md §3; a warning only)"
    ]
    # one grade is what §3 allows; a reveal is not checked
    assert (
        cme.grade_problems(kit("Tune widgets weekly (strong, though on low-quality evidence)."))
        == []
    )
    lint = cme.lint_round(kit(two), {}, kits_required=False)
    assert any("2 graded recommendations" in n for n in lint["notes"])
    assert not any("graded" in b for b in lint["blocking"])


def test_save_warns_on_a_paragraph_with_two_grades_in_the_feedback_as_sent(tmp_path):
    sent = tmp_path / "feedback.md"
    sent.write_text(
        "Tune the widget weekly (Class I, LOE A); oil it (Class IIb, LOE C).\n\n"
        "Spanners loosen it (strong recommendation).\n\nSource: Widget Society 2024.\n",
        encoding="utf-8",
    )
    stage2 = tmp_path / "stage2.md"
    stage2.write_text("(Class I) and (Class IIa).\n", encoding="utf-8")
    warnings = []
    cme._sent_text_warnings(None, str(sent), str(stage2), warnings)
    assert warnings == [
        "the final feedback as sent has 1 paragraph with more than one graded recommendation: "
        "teach the point, a grade at most once (feedback_guide.md section 3)"
    ]
