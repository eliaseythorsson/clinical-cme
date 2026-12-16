# SPDX-License-Identifier: MIT
"""Issue #561: `passage_common.py`, the words and the decision line the passage-claims pass
matches pages by (moved from tests/test_passage_claims.py with the functions).
Every text here is generated in a guideline's shape ("widgets", "sprockets", "gizmos"); none is
a guideline's."""

import ast
import os

from conftest import load_script
from test_passage_claims import pc, pytestmark  # noqa: F401 - the same skip

pw = load_script("passage_common")


def test_a_two_part_decision_is_split_and_a_short_lead_stays_with_its_part():
    two = pw.decision_parts(
        "Whether repeat widget cultures and a gizmo consultation are required [X 2031]"
    )
    assert two == ["Whether repeat widget cultures", "a gizmo consultation are required"]
    assert (
        len(
            pw.decision_parts("Timing and need of follow-up flange imaging after recovery [X 2031]")
        )
        == 1
    )
    assert (
        len(
            pw.decision_parts(
                "Whether the widget count means sprocket failure, and the gizmo dose [X]"
            )
        )
        == 2
    )


def test_the_decision_and_the_page_fold_a_word_alike_in_either_number():
    # folding turns "culture" into "cultuer" but not "cultures", and "care" into "caer", which a
    # second fold made "cer": a decision's word must still find the page's
    terms = pw.part_terms("Whether repeat widget culture and routine care")
    page = pw.page_stems("Repeat widget cultures are part of the routine care of widgets.")
    assert set(terms) <= page
    assert set(pw.part_terms("Failure scores")) <= pw.page_stems("failures and score")


def test_the_modules_of_the_pass_import_only_from_those_above_them():
    # #561: passage_common, then the three parts, then passage_claims; no part loads another
    order = ["passage_common", "passage_pages", "passage_misfiled", "passage_editions"]
    order.append("passage_claims")
    root = os.path.dirname(os.path.abspath(pw.__file__))
    for n, name in enumerate(order):
        with open(os.path.join(root, name + ".py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        loads = {
            x.module
            for x in ast.walk(tree)
            if isinstance(x, ast.ImportFrom) and (x.module or "").startswith("passage_")
        }
        allowed = {"passage_common"} if 0 < n < 4 else set(order[:n])
        assert loads <= allowed, name
    assert sorted(f for f in os.listdir(root) if f.startswith("passage_")) == sorted(
        x + ".py" for x in order
    )
