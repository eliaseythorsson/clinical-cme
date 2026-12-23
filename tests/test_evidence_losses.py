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


# ---------------------------------------------------------------- running text that cites (reference lists)

CITING = (
    "Widgets that stall are oiled first (Cogman et al., 2019; Sprocket et al., 2021). In a count "
    "of gears, oiling was better than waiting (Ratchet et al., 2014), and two reviews found the "
    "same in small workshops (Pinion et al., 2010; Lever and Spring, 2016). Cogman et al. (2019) "
    "advise against a hammer when the axle is warm."
)
ENTRIES = (
    "%d. Cogman A, Sprocket BC, et al. Oiling of the stalled widget: a count. J Widgets "
    "2019;%d:383-392. ",
    "Ratchet, C.D., et al. Gears and hammers in small workshops. Widget Rev, 20%d. %d: 443. "
    "https://widgets.example/%d ",
    "E. F. Pinion, G. Lever, et al., \u201cWarm axles,\u201d Annals of Gears 20%d, no. %d (2016): 12\u201319. ",
)


def test_running_text_that_cites_author_and_year_is_kept():
    assert len(ei.REFERENCE_RE.findall(CITING)) >= 4  # as dense as a list by the count alone
    assert ei.passages([(3, "2 Oiling", CITING)]) == [("p. 3 · 2 Oiling", CITING)]


@pytest.mark.parametrize("entry", ENTRIES)
def test_a_reference_list_is_left_out_in_each_style(entry):
    n = entry.count("%d")
    text = "".join(entry % tuple(range(10 + k, 10 + k + n)) for k in range(6)).strip()
    assert ei.passages([(9, None, text)]) == []


def test_a_column_of_study_names_is_left_out():
    names = "Cogman et al. (2019),12 Sprocket et al. (2021),13 van Gear et al. (2014),15 Pinion et al.16"
    assert ei.passages([(9, None, names)]) == []


def test_the_text_a_reference_list_runs_on_from_is_kept():
    entries = "".join(ENTRIES[0] % (k, 40 + k) for k in range(1, 7))
    text = "The axle is oiled again after a week. References " + entries
    assert ei.passages([(9, "4 Axles", text)]) == [
        ("p. 9 · 4 Axles", "The axle is oiled again after a week.")
    ]
    assert ei.passages([(9, "8. References", text)]) == []
