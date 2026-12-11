# SPDX-License-Identifier: MIT
"""Issue #360: a graded guideline whose marker the parser reads only in part, so the next
statement's search starts inside a line, failed with a NoneType match (a hyphen at the start of
that slice taken for a bullet). evidence_rows.py does not ship; every text here is generated,
none is a guideline's."""

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)


def test_a_slice_that_starts_inside_a_line_has_no_bullet_at_its_start():
    page = (
        "Small widgets.—Widgets smaller than 6 mm\n"
        "do not need routine gear checks in owners at low risk (grade 1C; strong recommendation, "
        "low- or very-low-quality\n"
        "evidence). There is little direct\n"
        "evidence about gears in small widgets.\n"
        "Widgets of 6 mm or more should be checked\n"
        "at 12 months (grade 2A; weak recommendation, high-quality evidence.). These\n"
        "notes go on.\n"
    )
    rows = er.graded_rows([page])
    assert [(r["text"][:30], r["strength"]) for r in rows] == [
        ("Small widgets.—Widgets smaller", "strong"),
        ("Widgets of 6 mm or more should", "weak"),
    ]
    # the marker is read whole, its certainty a range printed with a hyphen
    assert rows[0]["text"].endswith("low- or very-low-quality evidence)")
    assert rows[0]["certainty"] == "low- or very-low"
    # the next statement starts at its own sentence, not at the hyphen left after the marker
    assert rows[1]["text"].endswith("high-quality evidence.)")


def test_a_slice_inside_a_line_is_still_no_bullet_when_the_marker_is_cut_short():
    # the guard on its own: a marker the parser reads only in part, then "- " in its line
    page = (
        "Widgets smaller than 6 mm need no gear checks (strong recommendation, low- and\n"
        "some evidence). These notes go on.\n"
        "Widgets of 6 mm or more should be checked at 12 months (weak recommendation, "
        "high-quality evidence).\n"
    )
    rows = er.graded_rows([page])
    assert [r["strength"] for r in rows] == ["strong", "weak"]
    assert rows[1]["text"].startswith("Widgets of 6 mm or more")


def test_a_bullet_at_a_lines_start_still_leads_in():
    rows = er.graded_rows(
        [
            "We suggest widget care that includes:\n"
            "• checking the gears (2D);\n"
            "• oiling the rods (2C).\n"
        ]
    )
    assert [r["text"] for r in rows] == [
        "We suggest widget care that includes: checking the gears (2D)",
        "We suggest widget care that includes: oiling the rods (2C)",
    ]
