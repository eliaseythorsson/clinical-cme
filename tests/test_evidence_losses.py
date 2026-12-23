# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Text the library build lost or changed between a PDF's reading and its passages: running text
that cites author and year taken for a reference list, a sentence taken for a heading, a good
passage left out with the unmapped figure beside it, and a range joined into one figure. Every
text here is invented; none is a guideline's."""

import pytest

from test_evidence import ei

LOST = "\ufffd"


def read(page):
    """The passages of one page as the build reads a PDF's."""
    return ei.passages([(1, h, p) for h, p in ei.paragraphs(page, numbered_only=True)])


# ---------------------------------------------------------------- a hyphen at a line's end


@pytest.mark.parametrize(
    "lines, whole",
    [
        ("Give 75-\n100 widgets daily.", "Give 75-100 widgets daily."),
        ("Give 1.2-\n2.0 g of widget.", "Give 1.2-2.0 g of widget."),
        ("Cut to 0.3-\n0.5 or 4-\n6-\n8 cogs.", "Cut to 0.3-0.5 or 4-6-8 cogs."),
        ("A 5-\nyear count of SPROCKET2-\nblockers.", "A 5-year count of SPROCKET2-blockers."),
        ("The WIDG-\n19 count.", "The WIDG-19 count."),
        ("Oiling of the cog-\nwheel.", "Oiling of the cogwheel."),
        (
            "A 10- to 20-day count, pre- and post-\noiling.",
            "A 10- to 20-day count, pre- and postoiling.",
        ),
        ("Counted 10-\nto 20 times.", "Counted 10- to 20 times."),
    ],
)
def test_a_hyphen_beside_a_figure_stays_and_a_broken_word_is_joined(lines, whole):
    assert ei.paragraphs(lines) == [(None, whole)]
