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


# ---------------------------------------------------------------- a sentence taken for a heading


@pytest.mark.parametrize(
    "first, second",
    [
        ("3. In workshops with a stalled widget in the", "ABC class, oiling is advised."),
        ("2. Widgets that stall should be oiled within", "24 hours of the count."),
        ("4 In workshops with fewer than ten gears and a load", "≥5 kg the axle is oiled."),
    ],
)
def test_a_numbered_sentence_is_text_and_no_heading(first, second):
    page = "2.1 Oiling\n\nA rule.\n\n%s\n%s\n\nWhat follows.\n" % (first, second)
    assert read(page) == [
        ("p. 1 · 2.1 Oiling", "A rule. %s %s What follows." % (first, second)),
    ]


def test_a_title_stays_a_heading_and_what_may_be_none_stands_in_the_text_too():
    # a section's number before a title, the text right under it: the locator names it
    assert read("4.2 Oiling\nThe axle is oiled.\n") == [("p. 1 · 4.2 Oiling", "The axle is oiled.")]
    # a longer one may be the first line of its sentence
    longer = "5 Oiling of stalled widgets and gears\nABC cogs too.\n"
    assert read(longer) == [
        (
            "p. 1 · 5 Oiling of stalled widgets and gears",
            "5 Oiling of stalled widgets and gears ABC cogs too.",
        )
    ]
    title = "1.6 Widgets that may be oiled at night"  # a verb, but a section's number
    assert read(title + "\nABC cogs.\n")[0][0] == "p. 1 · " + title


def test_a_list_of_short_numbered_lines_is_kept():
    """Each was taken for the heading of the next, and only the last was left."""
    page = "1. Stop the axle\n\n2. Count the gears\n\n3. Oil the widget\n\nThen wait a day.\n"
    assert read(page) == [
        ("p. 1 · 3. Oil the widget", "1. Stop the axle 2. Count the gears Then wait a day.")
    ]
    # at a page's end the last heading is the next page's; those before it stood for nothing
    assert ei.paragraphs("1. Stop the axle\n\n2. Count the gears\n", numbered_only=True) == [
        ("1. Stop the axle", "1. Stop the axle")
    ]


# ---------------------------------------------------------------- unmapped text beside good text

GOOD = "Widgets are oiled before the count, and gears of over \x03 5 kg are weighed on Mondays."


def test_the_readable_part_of_a_passage_with_a_figure_s_unmapped_text_is_kept():
    figure = " ".join("\x01" * n for n in (4, 9, 2, 7, 1, 12))
    assert ei.is_unreadable(figure + " " + GOOD)
    kept, counts = ei.screen_passages([("p. 1", figure + " " + GOOD), ("p. 2", GOOD + figure)])
    good = GOOD.replace("\x03", LOST)
    assert kept == [("p. 1", LOST + " " + good), ("p. 2", good + LOST)]
    assert counts["unreadable_cut"] == 2 and "unreadable_dropped" not in counts


def test_words_of_a_shifted_font_are_cut_and_lost_signs_and_bullets_stay():
    shifted = " ".join("\x02k\x03\x04z\x05" for _ in range(6))
    signs = " ".join(
        "\x06 Workshop%s counts \x07%d gears." % (c, 60 + n) for n, c in enumerate("abcde")
    )
    kept, counts = ei.screen_passages([("p. 1", shifted + " " + signs)])
    assert kept == [
        ("p. 1", LOST + " " + signs.replace("\x06 ", "", 1).translate({6: LOST, 7: LOST}))
    ]
    assert counts["lost"]["before_number"] == 5


def test_an_unmapped_figure_with_a_few_words_is_left_out():
    text = "\x01" * 30 + " Widget count " + "\x01" * 30
    assert ei.screen_passages([("p. 1", text)]) == ([], {"unreadable_dropped": 1})


def test_the_summary_counts_the_passages_kept_in_part():
    docs = [{"file": "WIDGET guide 2031.pdf", "year": 2031, "screen": {"unreadable_cut": 2}}]
    screen, check, _ = ei.screen_summary(docs, [])
    assert screen["unreadable_cut"] == 2
    assert "2 passages kept without their unreadable part" in check[0]["why"]
    assert "unreadable_cut" not in ei.screen_summary([], [])[0]
