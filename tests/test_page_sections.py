# SPDX-License-Identifier: MIT
"""Issue #927: the shell reader, given words, prints a page's headings and, whole, each section
that holds them. What these tests guard is a figure seen without the limit, the condition or the
footnote printed elsewhere on the page. They run the reader's own command (`main`) on a made-up
website and read what it prints; every page here is made up.

`tests/fetch_gate_inversions.py "sections:"` inverts the conditions they rest on."""

import io
import json
import os
import random
import re
import time

import pytest

from test_fetch_source import HTML, Web, fs
from test_pdf_text import pages as pdf_of

URL = "https://www.nice.org.uk/made-up"
XML = {"Content-Type": "text/xml"}
PLAIN = {"Content-Type": "text/plain"}


def filler(word, count=90):
    """Lines enough that a page is no short one, which is printed whole."""
    return "".join(
        "<p>%s sentence number %d says nothing at all.</p>" % (word, n) for n in range(count)
    )


def run(body, *argv, kind=HTML, web=None, url=URL):
    """(exit code, first line, the rest) of one run of the reader's command."""
    body = body.encode() if isinstance(body, str) else body
    out = io.StringIO()
    code = fs.main([url, *argv], out, {}, web or Web({url: (200, kind, body)}))
    line, _, text = out.getvalue().partition("\n")
    return code, line, text


def printed(text):
    """What was printed of the page, without the lines at the end on what was not: these quote a
    limit that stands elsewhere, and name each section and sign."""
    return text.rpartition("\n\n")[0]


def said(text):
    """Those lines at the end."""
    return text.rpartition("\n\n")[2]


def sections(text):
    """{heading as named: its text} of what was printed."""
    text = text if "all of it is printed]" in text else printed(text)
    parts = re.split(r"^\[section \d+(?:: (.*))?\]$", text, flags=re.M)
    return {name: body for name, body in zip(parts[1::2], parts[2::2])}


def section(text, title):
    """The text printed for the one section whose heading is `title`."""
    found = [body for name, body in sections(text).items() if (name or "").endswith(title)]
    assert len(found) == 1, (title, list(sections(text)))
    return found[0]


PAGE = (
    "<h1>Widgetol guideline</h1><p>For adults over 40 kg.</p>"
    "<h2>Scope</h2>" + filler("Scope") + "<h2>Dosing</h2><p>With normal kidneys only.</p>"
    "<h3>Usual dose</h3><p>Give 10 mg of widgetol daily.</p>"
    "<table><caption>By weight</caption><tr><th>Weight</th><th>Dose</th></tr>"
    "<tr><td>60 kg</td><td>15 mg</td></tr></table><p>Never above 20 mg.</p>"
    "<h4>Children</h4><p>Not studied.</p>"
    "<h3>Kidney disease</h3><p>Halve it below 30 mL/min.</p>"
    "<h2>Follow-up</h2>" + filler("Follow") + "<h2>References</h2><p>Someone, 2020.</p>"
)


# ---- a section is whole


def test_the_headings_and_the_whole_section_are_printed_and_not_the_rest():
    code, line, text = run(PAGE, "--find", "usual dose")
    assert code == fs.EXIT_READ
    for title in ("Scope", "Dosing", "Usual dose", "Children", "Kidney disease", "Follow-up"):
        assert re.search(r"^ *\[\d+\] %s \(\d+\)$" % title, text, re.M), title
    own = section(text, "Usual dose")
    assert "Give 10 mg" in own and "Weight | Dose\n60 kg | 15 mg" in own
    assert "By weight" in own and "Never above 20 mg." in own  # what follows the table too
    assert "sentence number" not in text and "Someone, 2020." not in text
    assert "A limit" in text and "may stand in another section" in text


def test_words_in_a_table_a_caption_or_a_paragraph_bring_the_same_whole_section():
    whole = section(run(PAGE, "--find", "10 mg widgetol")[2], "Usual dose")
    for words in ("60 kg", "by weight", "never above"):
        assert section(run(PAGE, "--find", words)[2], "Usual dose") == whole


def test_a_short_section_comes_with_those_beside_it_under_the_same_heading():
    """One numbered recommendation is a section of its own on some pages, and its exception is
    the next one."""
    assert "Halve it below" in section(run(PAGE, "--find", "usual dose")[2], "Kidney disease")
    # a section that says much itself is printed alone, and the others are in the headings
    long = PAGE.replace("Never above 20 mg.", "Never above 20 mg. " + "More words. " * 100)
    text = run(long, "--find", "usual dose")[2]
    assert "Halve it below" not in printed(text) and "Halve it below" in said(text)
    # of a heading with much under it, the one before and the one after are printed, and the rest
    # is named: not printed is never the same as not said
    rows = ["<h3>1.%d</h3><p>Advice %d. %s</p>" % (n, n, "More words. " * 60) for n in range(20)]
    many = "<h1>Title</h1><h2>Advice</h2>%s<h2>End</h2>" % "".join(rows)
    text = run(many, "--find", "advice 9.")[2]
    for near in (8, 9, 10):
        assert "Advice %d." % near in text
    assert "Advice 7." not in text and "Advice 11." not in text
    assert "beside it or above it, and not printed: section 3-10, 14-22]" in text
    # a neighbour that is long itself is named too
    long = PAGE.replace("Halve it below", "Halve it. " + "More words. " * 600 + "Halve it below")
    text = run(long, "--find", "usual dose")[2]
    assert "Halve it below" not in printed(text) and "] ... Halve it below" in said(text)
    assert re.search(r"beside it or above it, and not printed: section 6\]", text), text[-900:]


def test_subsections_and_the_lines_under_the_headings_above_come_with_a_section():
    text = run(PAGE, "--find", "usual dose")[2]
    assert "Not studied." in section(text, "Children")
    long = PAGE.replace("Never above 20 mg.", "Never above 20 mg. " + "More words. " * 100)
    assert "Not studied." in section(run(long, "--find", "usual dose")[2], "Children")
    # too long to be printed with it, they are named
    longer = long.replace("Not studied.", "Not studied. " + "More words. " * 1100)
    text_of_longer = run(longer, "--find", "usual dose")[2]
    assert "Not studied." not in printed(text_of_longer)
    assert re.search(r"is NOT printed: section 5(-\d+)?\.", text_of_longer)
    assert "With normal kidneys only." in section(text, "> Dosing")
    assert "For adults over 40 kg." in section(text, "Widgetol guideline")


def test_a_word_may_stand_in_the_headings_above_but_one_in_the_section_itself():
    text = run(PAGE, "--find", "widgetol guideline halve")[2]
    assert "Halve it below" in section(text, "Kidney disease")
    # words that stand in the headings above alone do not bring every section under them
    assert '"guideline": in section 1]' in run(PAGE, "--find", "guideline")[2]
    text = run(PAGE, "--find", "widgetol zebra")[2]
    assert 'NOT FOUND: "widgetol zebra"' in text


def test_a_heading_in_a_cell_of_a_table_parts_no_table():
    body = (
        "<h2>Dosing</h2><table><tr><th><h4>Drug</h4></th><th><h4>Dose</h4></th></tr>"
        "<tr><td><h4>Widgetol</h4></td><td>10 mg</td></tr></table><p>Not in pregnancy.</p>"
        "<h2>Other</h2>" + filler("Other", 150)
    )
    text = run(body, "--find", "widgetol")[2]
    assert "Drug | Dose\nWidgetol | 10 mg\nNot in pregnancy." in section(text, "Dosing")


# ---- what is struck out


@pytest.mark.parametrize(
    "start, end",
    [
        ("<del>", "</del>"),
        ("<s>", "</s>"),
        ('<div style="text-decoration: line-through">', "</div>"),
    ],
)
def test_a_dose_struck_out_from_before_its_heading_is_said_to_be(start, end):
    body = (
        "<h1>Drug</h1><h2>History</h2>%s<p>Gone.</p><h2>Dose</h2><p>Give 500 mg daily.</p>%s"
        "<h2>Now</h2><p>Give 5 mg daily.</p><h2>Else</h2>%s" % (start, end, filler("Else", 150))
    )
    text = run(body, "--find", "give daily")[2]
    own = section(text, "(struck out) Dose")
    assert own.startswith("\n[struck out, goes on:\nDose\nGive 500 mg daily.")
    assert "struck out" not in section(text, "Drug > Now")
    assert "[what is struck out goes on after this]" in section(text, "History")
    assert re.search(r"\(struck out\) Dose \(\d+\)$", text, re.M)  # in the headings too


def test_a_stretch_struck_out_over_several_passages_and_lines_is_said_in_each():
    words = "<h2>Dose</h2><p>Old.</p><p><del>%s</del></p><p>In force.</p>%s"
    for inner in (  # many lines, and one line longer than a passage
        "<br>".join("Give %d mg of widgetol." % n for n in range(1000, 1900)),
        " ".join("Give %d mg of widgetol." % n for n in range(1000, 1900)),
    ):
        text = run(words % (inner, filler("After", 20)), "--find", "1500 mg")[2]
        held = next(part for part in sections(text).values() if "Give 1500 mg" in part)
        assert held.startswith("\n[struck out, goes on:\n")
        first = section(text, "Dose, part 1 of %d" % (int(re.search(r"part 1 of (\d+)", text)[1])))
        assert "[struck out: Give 1000" in first and "goes on:" not in first
        last = re.search(r"\[(\d+)-(\d+)\] Dose", text)[2]
        end = run(words % (inner, filler("After", 20)), "--section", last)[2]
        assert "In force." in end


def test_a_deletion_that_is_never_closed_ends_with_what_it_stands_in():
    body = "<h2>Old</h2><p>Was <del>50 mg</p><h2>Dose</h2><p>Give 5 mg.</p>" + filler("Else", 160)
    assert "struck out, goes on" not in run(body, "--find", "give 5 mg")[2]


def test_a_note_and_a_table_s_head_that_are_struck_out_are_said_to_be():
    body = (
        '<h2>Dose</h2><p>Give 5 mg<a href="#n">a</a>.</p><h2>Else</h2>%s<h2>End</h2><del><p>x</p>'
        '<p id="n">With food.</p></del>' % filler("Else", 160)
    )
    text = run(body, "--find", "give 5 mg")[2]
    assert "[struck out, goes on:\nWith food." in section(text, "Dose")


# ---- a section in passages


def test_the_first_passage_of_a_long_section_is_printed_and_every_other_is_named():
    body = "<h2>Dosing</h2><p>Doses are micrograms per kg.</p>%s<p>Zebra 5.</p>%s<p>Never in %s" % (
        filler("Before", 250),
        filler("After", 250),
        "kidney failure.</p>",
    )
    text = run(body, "--find", "zebra")[2]
    assert "Zebra 5." in text and "Doses are micrograms per kg." in text
    printed = [int(n) for n in re.findall(r"^\[section (\d+)", text, re.M)]
    count = int(re.search(r"part \d+ of (\d+)", text)[1])
    left = re.search(r"is NOT printed: section ([\d, -]+)\.", text)[1]
    named = []
    for span in left.split(", "):
        ends = [int(n) for n in span.split("-")]
        named += range(ends[0], ends[-1] + 1)
    assert sorted(printed + named) == list(range(1, count + 1))
    assert "Never in kidney failure." in run(body, "--section", str(count))[2]


def test_a_passage_of_a_table_opens_with_its_caption_its_whole_head_and_its_group():
    head = (
        "<thead><tr><th rowspan=2>Who</th><th colspan=2>Dose</th></tr>"
        "<tr><th>mg per kg</th><th>Most</th></tr><tr><th>of lean weight</th><th>a day</th><th>x</th>"
        "</tr></thead>"
    )
    rows = "".join(
        "<tr><td>Group %d of a made-up trial with many words in it</td><td>%d</td><td>9</td></tr>"
        % (n, n)
        for n in range(500)
    )
    rows = rows.replace(
        "<tr><td>Group 200 ", "<tr><th colspan=3>In kidney failure</th></tr><tr><td>Group 200 "
    )
    body = (
        "<h2>Doses</h2><p>By mouth only.</p><table><caption>Micrograms, never mg</caption>%s%s"
        "</table><p>Not for children.</p>" % (head, rows)
    )
    text = run(body, "--find", "group 300 of")[2]
    held = next(part for part in sections(text).values() if "Group 300 of" in part)
    lead = held.split("[and further down:]")[0]
    for words in ("By mouth only.", "Micrograms, never mg", "mg per kg", "of lean weight", "a day"):
        assert words in lead, words
    assert lead.rstrip().endswith("In kidney failure") and "Group 0 of" not in lead
    assert "[the table goes on in section " in held
    assert "is NOT printed: section " in text  # the passages between, and the note after the table
    assert "Not for children." in run(body, "--section", re.search(r"-(\d+)\] Doses", text)[1])[2]


def test_a_cell_that_stretches_over_a_passage_s_first_row_is_given_with_it():
    rows = "".join(
        "<tr><td>%d of some made-up words that take room</td></tr>" % n for n in range(1, 400)
    )
    body = (
        "<h2>Doses</h2><table><tr><th>Drug</th><th>mg</th></tr><tr><td rowspan=400>Widgetol, only "
        "with food</td><td>0</td></tr>%s</table>" % rows
    )
    text = run(body, "--find", "300 of some")[2]
    held = next(part for part in sections(text).values() if "300 of some" in part)
    assert "Widgetol, only with food | 0" in held.split("[and further down:]")[0]


# ---- a box in a section


BOX = (
    "<h2>Dosing</h2><p>Give 10 mg daily.</p><aside><h2>Did you know</h2><p>It is made up.</p></aside>"
    "<p>Never in kidney failure.</p><h3>Children</h3><p>Not studied.</p><h2>Else</h2>"
)


def test_a_section_goes_on_after_a_box_with_a_heading_in_it():
    text = run(BOX + filler("Else", 160), "--find", "give 10 mg")[2]
    assert "Never in kidney failure." in section(text, "Dosing, going on from section 1")
    assert "Never in" not in section(text, "Dosing > Did you know")
    assert "Not studied." in section(text, "Dosing > Children")
    assert "going on" in text.split("[section")[0]  # in the headings too
    long = BOX.replace("daily.", "daily. " + "More words. " * 100) + filler("Else", 160)
    text = run(long, "--find", "give 10 mg")[2]  # not short: it brings none of those beside it
    assert "Never in kidney failure." in section(text, "Dosing, going on from section 1")
    # and from the other side of the box
    text = run(BOX + filler("Else", 160), "--find", "never in kidney")[2]
    assert "Give 10 mg daily." in text


def test_the_rest_of_a_section_after_a_box_is_named_when_it_is_long():
    body = BOX.replace("Never in", "More words. " * 1500 + "Never in") + filler("Else", 160)
    text = run(body, "--find", "give 10 mg")[2]
    assert "Never in" not in printed(text) and "Never in" in said(text)
    assert re.search(r"is NOT printed: section 3-\d", text)


def test_a_section_that_may_hold_the_rest_of_another_is_named():
    """A frame of the page (a `div`) may be a box or a column: which is not told."""
    body = BOX.replace("aside>", "div>").replace("daily.", "daily. " + "More words. " * 100)
    text = run(body + filler("Else", 160), "--find", "give 10 mg")[2]
    assert "Never in" not in printed(text) and "Never in" in said(text)
    assert re.search(r"beside it or above it, and not printed: section 2[,\]]", text)


def test_a_heading_alone_in_its_section_element_keeps_the_text_after_it():
    body = "<section><h2>Dosing</h2></section><p>Give 10 mg.</p><h2>Else</h2>" + filler("Else", 160)
    assert "Give 10 mg." in section(run(body, "--find", "dosing")[2], "Dosing")


# ---- footnotes and what else a section points to


@pytest.mark.parametrize(
    "link, note",
    [
        ('<sup><a href="#n1">1</a></sup>', '<li id="n1">Not with lithium.</li>'),
        ('<a href="/made-up#n1">a</a>', '<p><a name="n1"></a>Not with lithium.</p>'),
        ('<a href="#n1">*</a>', '<p><a id="n1">*</a></p><p>Not with lithium.</p>'),
        ('<a href="#n1">a</a>', '<div id="n1"><p>a</p><p>Not with lithium.</p></div>'),
        ("<sup>b</sup>", "<p><sup>b</sup> Not with lithium.</p>"),
        ("\u2020", "<p>\u2020Not with lithium.</p>"),
        ("\u2020", "<p>\u2020</p><p>Not with lithium.</p>"),
    ],
)
def test_a_note_at_the_end_of_the_page_is_printed_with_the_figure_that_points_to_it(link, note):
    body = "<h2>Dosing</h2><p>Give 10 mg%s daily.</p><h2>Else</h2>%s<h2>End</h2><p>x</p>%s" % (
        link,
        filler("Else", 150),
        note + "<p>Another line.</p>",
    )
    text = run(body, "--find", "give daily")[2]
    assert "Not with lithium." in section(text, "Dosing")
    assert "Another line." not in text and "NO NOTE FOUND" not in text


NOTES = {"a": "Not with lithium.", "b": "Halve in the old.", "c": "Not at night."}


@pytest.mark.parametrize(
    "raised, noted",
    [
        ("<sup>a,b</sup>", "ab"),
        ("<sup>a, b</sup>", "ab"),
        ("<sup>a</sup><sup>b</sup>", "ab"),
        ("<sup>ab</sup>", "ab"),
        ("<sup>(a)</sup>", "a"),
        ("<sup>[a,c]</sup>", "ac"),
        ("<sup>a-c</sup>", "abc"),
        ("<sup>a</sup>, <sup>c</sup>", "ac"),
    ],
)
@pytest.mark.parametrize(
    "form", ["<sup>%s</sup> %s", "(%s) %s", "<sup>(%s)</sup> %s", "%s) %s", "%s %s"]
)
def test_every_sign_of_a_figure_brings_its_note(raised, noted, form):
    body = "<h2>Dosing</h2><p>Give 10 mg%s daily.</p><h2>Else</h2>%s<h2>End</h2><p>x</p>%s" % (
        raised,
        filler("Else", 160),
        "".join("<p>%s</p>" % (form % note) for note in sorted(NOTES.items())) + "<p>y</p>" * 1000,
    )
    text = run(body, "--find", "give daily")[2]
    for sign, words in NOTES.items():
        assert (words in section(text, "Dosing")) == (sign in noted), (sign, text[-900:])
    assert "NO NOTE FOUND" not in text


def test_notes_written_in_one_line_are_found_by_each_of_their_signs():
    body = "<h2>Dosing</h2><p>Give 10 mg%s daily.</p><h2>Else</h2>%s<h2>End</h2><p>x</p><p>%s</p>"
    for raised, line in (
        ("<sup>b</sup>", "<sup>a</sup> Not at night. <sup>b</sup> Halve in the old."),
        ("\u2020", "*Not at night. \u2020Halve in the old."),
    ):
        text = run(body % (raised, filler("Else", 160), line), "--find", "give daily")[2]
        assert "Halve in the old." in section(text, "Dosing") and "NO NOTE" not in text


def test_a_sign_with_several_notes_brings_all_and_says_so():
    body = (
        "<h2>Betadrug</h2><p>Give 7 mg* daily.</p><h2>Else</h2>%s<h2>Alphadrug</h2><p>x</p>"
        "<p>* Not in children.</p>%s<h2>Betadrug, more</h2><p>x</p><p>* Not in pregnancy.</p>"
    ) % (filler("Else", 160), filler("A", 160))
    text = run(body, "--find", "give 7 mg")[2]
    assert "Not in children." in text and "Not in pregnancy." in text
    assert text.count("one of 2 lines with its sign: which is meant is not told]") == 2
    many = body.replace("daily.", "daily. " + "More words. " * 100)  # not short: none beside it
    many += "".join("<h2>N%d</h2><p>* Note %d.</p>" % (n, n) for n in range(9))
    text = run(many, "--find", "give 7 mg")[2]
    assert "* Note 3." not in text and "above it, and not printed: section 3-13]" in text


def test_a_sign_without_a_note_is_said_to_have_none():
    body = (
        "<h2>Dosing</h2><p>Give 10 mg<sup>c</sup> daily, 5 m<sup>2</sup>, the 1<sup>st</sup>.</p>"
    )
    text = run(body + "<h2>Else</h2>" + filler("Else", 160), "--find", "give daily")[2]
    assert "[NO NOTE FOUND on this page for the sign c (section 1): " in text


def test_a_section_printed_beside_the_match_brings_its_own_notes_and_links():
    body = (
        "<h2>Drug</h2><h3>Dose</h3><p>Give 10 mg.</p><h3>Kidney</h3><p>Give 5 mg<sup>k</sup>, see "
        '<a href="#t">the table</a> and <a href="#l">liver</a>.</p><h2>Else</h2>%s<h2>End</h2>'
        "<p><sup>k</sup> Not below 15 mL/min.</p>%s"
        '<h2 id="t">Table 1</h2><p>Most: 20 mg.</p><h2 id="l">Liver</h2><p>Avoid.</p>'
        % (filler("Else", 160), filler("End", 160))
    )
    text = run(body, "--find", "give 10 mg")[2]
    assert "Not below 15 mL/min." in section(text, "Kidney")
    assert "Most: 20 mg." in section(text, "Table 1")
    assert re.search(r"beside it or above it, and not printed: section .*7\]", text)


def test_a_section_headed_as_footnotes_comes_with_the_one_before_it():
    body = (
        "<h2>Dosing</h2><p>Give 10 mg.</p><h2>Footnotes</h2><p>By mouth only.</p>"
        "<h2>Other drug</h2><h3>Dose</h3><p>5 mg.</p><h3>Notes</h3><p>With food.</p><h2>End</h2>"
    ) + filler("End", 150)
    text = run(body, "--find", "give 10 mg")[2]
    assert "By mouth only." in printed(text) and "With food." not in text
    # with a section that is not short too, which brings none of those beside it
    long = body.replace("Give 10 mg.", "Give 10 mg. " + "More words. " * 100)
    text = run(long, "--find", "give 10 mg")[2]
    assert "By mouth only." in printed(text) and "With food." not in text
    # the notes of another section are not taken for this one's
    text = run(body.replace("<h2>Footnotes</h2>", "<h2>Route</h2>"), "--find", "give 10 mg")[2]
    assert "With food." not in text


def test_a_table_linked_from_a_section_is_printed_and_another_section_is_named():
    body = (
        '<h2>Dosing</h2><p>Give 10 mg, see <a href="#t2">Table 2</a> and <a href="#k">kidneys</a>.'
        "</p><h2>Else</h2>" + filler("Else", 150) + '<h2 id="t2">Table 2</h2><table><tr><th>Who'
        '</th><th>Most</th></tr><tr><td>Adults</td><td>20 mg</td></tr></table><h2 id="k">Kidney'
        "</h2><p>Halve it.</p>"
    )
    text = run(body, "--find", "give 10 mg")[2]
    assert "Adults | 20 mg" in section(text, "Table 2")
    assert "Halve it" not in printed(text) and "Kidney] Halve it." in said(text)
    assert "beside it or above it, and not printed: section 2, 4]" in text


def ends(dose, end, title="End", *argv):
    """What is printed of a page with a dose in its first section and its note in the last."""
    body = "<h2>Dosing</h2>%s<h2>Else</h2>%s<h2>%s</h2><p>x</p>%s" % (
        dose,
        filler("Else", 160),
        title,
        end,
    )
    return run(body, "--find", "give 10 mg", *argv)[2]


@pytest.mark.parametrize(
    "dose",
    [
        "<p>(a) Widgetol, give 10 mg<sup>a</sup></p><p>(b) Betadrug 5 mg</p>",
        "<p>a. Widgetol, give 10 mg<sup>a</sup></p><p>b. Betadrug 5 mg</p>",
        "<p>[a] Widgetol, give 10 mg<sup>a</sup></p><p>[b] Betadrug 5 mg</p>",
        "<p>Give 10 mg<sup>a</sup> of:</p><p>(a) Widgetol</p><p>(b) Betadrug</p>",
        "<p>* Widgetol, give 10 mg*</p><p>* Betadrug 5 mg</p>",
        "<table><tr><th>Drug</th><th>Dose</th></tr><tr><td>*Widgetol</td><td>give 10 mg</td></tr>"
        "<tr><td>Betadrug</td><td>5 mg</td></tr></table>",
        "<p>*Widgetol: give 10 mg</p><p>Betadrug: 5 mg</p>",
        "<p>* Of the line above.</p><p>Then give 10 mg*</p>",
    ],
)
def test_a_line_of_a_list_in_the_section_itself_is_not_taken_for_the_note(dose):
    note = "<p>%s Not with lithium.</p>" % ("*" if "*" in dose else "<sup>a</sup>")
    text = ends(dose, note)
    assert "Not with lithium." in section(text, "Dosing"), text
    # and with no such note, that line is not said to be one
    if "<sup>" in dose:
        assert re.search(
            r"(NO NOTE FOUND|NOTE NOT CERTAIN).* a \(section 1\)", said(ends(dose, ""))
        )


def test_a_row_of_another_table_that_begins_with_the_sign_is_no_note():
    row = (
        "<table><tr><th>Drug</th><th>Dose</th></tr><tr><td>*Betadrug</td><td>5 mg</td></tr></table>"
    )
    text = ends("<p>Give 10 mg* daily.</p>", row)
    assert "Betadrug" not in printed(text) and "NO NOTE FOUND on this page for the sign *" in text


def test_the_note_under_a_section_s_own_table_is_its_note():
    dose = (
        "<table><tr><th>Drug</th><th>Dose</th></tr><tr><td>Widgetol*</td><td>give 10 mg<sup>a</sup>"
        "</td></tr></table><p>* With food.</p><p><sup>a</sup> By mouth.</p>"
    )
    text = ends(dose, "<p>* Of another table.</p><p><sup>a</sup> Of another table too.</p>")
    assert "Of another table" not in text and "NOT CERTAIN" not in text and "NO NOTE" not in text


@pytest.mark.parametrize("unit", ["12 h", "30 mL/min", "2 L", "10 mg", "5 kg", "Give 10", "5 m"])
def test_a_figure_raised_after_a_unit_is_a_sign_and_no_power(unit):
    for sign in ("1", "4") if unit in ("Give 10", "5 m") else ("1", "2", "4"):
        dose = "<p>Give 10 mg every %s<sup>%s</sup></p>" % (unit, sign)
        note = "<p><sup>%s</sup> Not with lithium.</p>" % sign
        assert "Not with lithium." in section(ends(dose, note), "Dosing"), (unit, sign)
        assert "NO NOTE FOUND on this page for the sign %s (" % sign in said(ends(dose, "")), unit


@pytest.mark.parametrize(
    "power",
    [
        "5 m<sup>2</sup>",
        "30 kg/m<sup>2</sup>",
        "9 cm<sup>3</sup>",
        "min<sup>-1</sup>",
        "kg<sup>\u22121</sup>",
        "5 \u00d7 10<sup>9</sup>/L",
        "10<sup>6</sup> cells",
        "R<sup>2</sup>",
        "the 1<sup>st</sup>",
        "Ca<sup>2+</sup>",
        "Na<sup>+</sup>",
        "Brand<sup>\u00ae</sup>",
        "5 m\u00b2",
        "10\u2079/L",
        "1<sup>1</sup>/<sub>2</sub> tablets",
    ],
)
def test_a_power_a_charge_and_an_ordinal_are_no_signs(power):
    text = said(ends("<p>Give 10 mg, %s</p>" % power, ""))
    assert "NO NOTE" not in text and "NOT CERTAIN" not in text


@pytest.mark.parametrize(
    "sign, note",
    [
        ("<sup>\u2217</sup>", "\u2217 "),
        ("\u2217", "* "),
        ("<sup>\u2016</sup>", "\u2016 "),
        ("<sup>||</sup>", "|| "),
        ("<sup>iii</sup>", "iii. "),
        ("<sup>iii</sup>", "(iii) "),
        ("<sup>abc</sup>", "<sup>abc</sup> "),
        ("<sup>2a</sup>", "2a) "),
        ("<sup>\u0394</sup>", "\u2206 "),
        ("<sup>note 1</sup>", "Note 1. "),
        ("<sup>#</sup>", "# "),
        ("#", "# "),
        ("\u00b9", "\u00b9 "),
        ("\u00b9", "<sup>1</sup> "),
        ("\u1d43", "\u1d43"),
        ("<sup><a href='#gone'>k</a></sup>", "<sup>k</sup> "),
        ("<sup><a href='/refs/7'>k</a></sup>", "<sup>k</sup> "),
        ("<sup><a href='#gone'>k</a></sup>", "<sup><a href='#back'>k</a></sup> "),
        ("<sup>(<a href='#gone'>k</a>)</sup>", "<sup>k</sup> "),
        ("<a href='#'>k</a>", "k. "),
        ("<a href='#'>iv</a>", "<sup>iv</sup> "),
        ("<a href='#gone'>k,m</a>", "k. "),
    ],
)
def test_a_sign_of_any_kind_brings_its_note_and_is_said_when_it_has_none(sign, note):
    dose = "<p>Give 10 mg%s daily.</p>" % sign
    text = ends(dose, "<p>%sNot with lithium.</p>" % note)
    assert "Not with lithium." in section(text, "Dosing")
    # surely its note, or said to be perhaps no more than a line of a list
    sure = note[0] in "<\u2217*\u2016|\u2206#\u00b9\u1d43"
    assert ("NOT CERTAIN" in text) != sure and ("perhaps a note" in text) != sure, text
    assert "NO NOTE" not in text or "k,m" in sign
    text = ends(dose, "<p>Not with lithium.</p>")
    assert "NO NOTE FOUND" in said(text) and "Not with lithium." in said(text), text


@pytest.mark.parametrize("sign", ["*", "<sup>*</sup>"])
def test_a_sign_with_a_link_does_not_settle_the_same_sign_without_one(sign):
    dose = '<p>Give 10 mg<a href="#n">%s</a>, or 5 mg* at night.</p>' % sign
    text = ends(dose, '<p id="n">With food.</p><p>* With water.</p>')
    assert "With food." in section(text, "Dosing") and "With water." in section(text, "Dosing")


def test_a_link_to_another_page_is_no_sign():
    text = ends('<p>Give 10 mg. <a href="/made-up/2">2</a> <a href="/x">b</a></p>', "")
    assert "NO NOTE" not in text and "taken for references" not in text


def test_headings_there_is_no_room_for_are_named_by_their_numbers():
    body = "".join("<h2>A made-up heading %d</h2><p>x</p>" % n for n in range(400))
    text = run(body, "--find", "heading 7")[2]
    found = re.search(r"\[(\d+) more headings are not listed here: section (\d+)-400\]", text)
    assert int(found[1]) == 401 - int(found[2]) and "[%d] A made" % (int(found[2]) - 1) in text


def test_a_sign_nothing_is_known_of_is_said_as_it_is_written():
    text = ends("<p>Give 10 mg<sup>see the leaflet below</sup> or 5<sup>\u2660</sup></p>", "")
    assert "for the sign see the leaflet belo (section 1), \u2660 (section 1)" in said(text)
    lines = "Give 10 mg^iii daily, or 10^-3 g.\n" + "Nothing is said here.\n" * 900
    text = run(lines, "--find", "give 10 mg", kind=PLAIN)[2]
    assert "NO NOTE FOUND on this page for the sign iii (section 1): " in text
    short = "<h2>Dose</h2><p>Give 10 mg<sup>q</sup>.</p>"  # a page printed whole says so too
    assert "NO NOTE FOUND on this page for the sign q" in run(short, "--find", "give")[2]


def test_the_sign_of_a_heading_above_is_followed_though_that_section_is_not_printed():
    long = "Betadrug in adults " * 8 + "and never with lithium"
    body = "<h2>Betadrug<sup>*</sup></h2><h3>%s</h3><h4>Dose</h4><p>Give 10 mg.</p><h2>Else</h2>%s"
    find = ("--find", "give 10 mg")
    end = "<h2>End</h2><p>* Not at night.</p>"
    text = run(body % (long, filler("Else", 160)) + end, *find)[2]
    assert "Not at night." in section(text, "Dose")
    assert "and never with lithium > Dose]" in text  # the heading above, whole
    assert re.search(r"^ *\[2\] Betadrug in .*\.\.\. \(\d+\)$", text, re.M)  # cut, and said to be
    # the section's own note is not taken for that of the heading above
    own = "<h2>Betadrug*</h2><h3>Dose</h3><p>Give 10 mg*.</p><p>* With food.</p><h2>Else</h2>%s"
    text = run(own % filler("Else", 160) + end, *find)[2]
    assert "Not at night." in section(text, "Dose") and "NOT CERTAIN for the sign *" in said(text)
    body = body % (long * 3, filler("Else", 160))
    text = run(body, "--find", "give 10 mg")[2]
    assert "... > Dose]" in text and re.search(r"it, and not printed: section 2\]", text)
    deep = "".join("<h%d>Level %d</h%d>" % (n, n, n) for n in range(1, 7))
    text = run(deep + "<p>Give 10 mg.</p>" + filler("Else", 160), "--find", "give 10 mg")[2]
    assert "[section 6: ... > Level 2 > Level 3 > " in text


@pytest.mark.parametrize(
    "note",
    [
        "<p><sup>a</sup> Halve it in:</p><ul><li>kidney failure</li><li>the old</li></ul>",
        "<p><sup>a</sup> Halve it in:<br>kidney failure<br>the old</p>",
        "<p>(a) Halve it in:<br>(i) kidney failure<br>(ii) the old<br>(b) Not this one.</p>",
        "<ul><li>a. Halve it in:<ol><li>kidney failure</li><li>the old</li></ol></li></ul>",
        "<ul><li><p><sup>a</sup> Halve it in:</p><p>kidney failure</p><p>the old</p></li></ul>",
    ],
)
def test_a_note_is_printed_to_the_end_of_its_paragraph_and_its_list(note):
    dose = "<p>Give 10 mg<sup>a</sup>.%s</p>" % (" More words." * 100)  # none beside it comes along
    text = ends(dose, note + "<p>Not this one.</p>", "Small print")
    own = section(text, "Dosing")
    assert re.search(r"Halve it in:\n(\(i\) )?kidney failure\n(\(ii\) )?the old\Z", own), own
    assert "note to section 1, from section 3 (Small print)]" in own
    assert re.search(r"it, and not printed: section 3\]", text)  # what else its section says
    linked = note.replace("<p>", '<p id="n">', 1).replace("<li>", '<li id="n">', 1)
    text = ends('<p>Give 10 mg<a href="#n">a</a>.</p>', linked + "<p>Not this one.</p>")
    assert "the old" in section(text, "Dosing")


def test_a_note_too_long_to_be_printed_says_that_it_goes_on():
    note = "<p>(a) Halve it in:%s</p>" % "".join("<br>%s" % ("illness " * 9) for _ in range(40))
    text = ends("<p>Give 10 mg<sup>a</sup>.</p>", note)
    assert "[the note goes on, not printed, in section 3]" in section(text, "Dosing")
    lines = "Give 10 mg^a daily.\n%s^a Not with\nlithium.\n^b Other.\n%s" % (
        "Nothing is said here.\n" * 900,
        "Nothing is said here.\n" * 900,
    )
    text = run(lines, "--find", "give 10 mg", kind=PLAIN)[2]  # a text whose lines are broken
    assert "^a Not with\nlithium." in text and "^b Other." not in text


def run_section(dose, number):
    body = "<h2>Dosing</h2>%s<h2>Else</h2>%s" % (dose, filler("Else", 160))
    return run(body, "--section", str(number))[2]


def test_frames_one_after_another_keep_the_chain_of_what_may_go_on():
    box = "<div><h3>Box %d</h3><p>Made up. " + "More words. " * 900 + "</p></div>"
    dose = "<p>Give 10 mg.</p>" + box % 1 + box % 2 + box % 3 + "<p>With food.</p>"
    text = ends(dose, "")
    assert "With food." not in printed(text)
    assert re.search(r"is NOT printed: section 2-4\.", text), said(text)
    # boxes that are no part of the section above, which is not short: it brings none beside it
    deep = dose.replace("<h3>", "<h2>").replace("</h3>", "</h2>")
    deep = deep.replace("Give 10 mg.", "Give 10 mg. " + "More words. " * 100)
    text = ends(deep, "")
    assert re.search(r"beside it or above it, and not printed: section 4\]", text), said(text)
    # and when the last of them surely is a box
    aside = "</aside>".join(deep.rsplit("</div>", 1)).replace("<div><h2>Box 3", "<aside><h2>Box 3")
    text = ends(aside, "")
    assert "With food." in section(run_section(aside, 5), "going on from section 3"), said(text)
    assert re.search(r"beside it or above it, and not printed: section 5\]", text), said(text)


# ---- references


def test_a_place_in_a_list_of_references_that_is_none_is_printed():
    dose = '<p>Give 10 mg<a href="#r1">1</a><a href="#r2">2</a><a href="#r3">3</a><sup>8</sup>.</p>'
    end = (
        '<p id="r1">With food, as of 2015.</p><ul><li id="r2">Never with lithium since 2015.</li>'
        '<li id="r3">A leaflet, 2015.</li><li>Smith AB. A trial. J Made Up 2019;3:12.</li></ul>'
    )
    text = ends(dose, end, "References")
    own = section(text, "Dosing")
    assert "With food, as of 2015." in own and "Never with lithium since 2015." in own
    assert "A leaflet" not in own and "Smith AB" not in own
    # the others are taken for references, and that is said to be no more than likely
    assert "taken for references, though one may be a footnote: 3, 8]" in said(text)
    assert "[Its references are not printed: section 3]" in said(text)


def test_a_note_beside_a_list_of_references_is_found_by_its_raised_number():
    dose = "<p>Give 10 mg<sup>1</sup> daily<sup>2,3</sup>.</p>"
    end = "<p><sup>1</sup> Halve it.</p><h2>References</h2><p>1. Smith AB. J Made Up 2019;3:1.</p>"
    text = ends("<p><sup>1</sup> A made-up institute</p>" + dose, end)
    assert "Halve it." in section(text, "Dosing")
    assert "may be a footnote: 2-3]" in said(text)


def test_a_list_of_references_is_not_followed():
    body = (
        '<h2>Dosing</h2><p>Give 10 mg<a href="#r1">1</a><a href="#cite_note-2">2</a>.</p><h2>Else</h2>'
        + filler("Else", 150)
        + '<p id="cite_note-2">Cited AB, et al. Two. 2019.</p><h2>7. References</h2>'
        + '<p id="r1">Cited CD. One. A Journal 2020;3:12.</p>'
    )
    text = run(body, "--find", "give 10 mg")[2]
    assert "Give 10 mg" in text and "Cited" not in text
    assert "[Its references are not printed: section 2, 3]" in text or (
        "[Its references are not printed: section 2-3]" in text
    )


@pytest.mark.parametrize("title", ["Reference values and limits", "References and notes", "Key"])
def test_a_heading_that_only_begins_as_references_do_is_no_list_of_them(title):
    body = (
        '<h2>Dosing</h2><p>Give 10 mg<a href="#r1">1</a><sup>b</sup>.</p><h2>Else</h2>%s<h2>%s</h2>'
        '<p id="r1">Never above 20 mg.</p><p><sup>b</sup> With food.</p>'
        % (filler("Else", 160), title)
    )
    text = printed(run(body, "--find", "give 10 mg")[2])
    assert "Never above 20 mg." in text and "With food." in text


def test_a_journals_xml_gives_its_sections_its_floating_tables_and_their_notes():
    body = (
        "<article><front><article-title>Widgetol trial</article-title><abstract><p>In short.</p>"
        "</abstract></front><body><p>Opening.</p><sec><title>Methods</title>"
        + filler("Methods", 150)
        + "</sec><sec><title>Results</title><p>Stroke fell by 5% "
        '(<xref ref-type="table" rid="T1">Table 1</xref>)<xref ref-type="fn" rid="F1">a</xref>'
        '<xref ref-type="bibr" rid="B1">9</xref>.</p></sec></body><back><fn-group><fn id="F1"><p>'
        'Per protocol.</p></fn></fn-group><ref-list><ref id="B1">A paper.</ref></ref-list></back>'
        '<floats-group><table-wrap id="T1"><label>Table 1</label><caption><title>Events</title>'
        "</caption><table><tr><td>Stroke</td><td>12</td></tr></table><table-wrap-foot><p>Women "
        "only.</p></table-wrap-foot></table-wrap></floats-group></article>"
    )
    text = run(body, "--find", "stroke fell", kind=XML)[2]
    assert "Stroke fell by 5%" in section(text, "Results")
    assert "Per protocol." in text and "A paper." not in text
    assert "Stroke | 12\nWomen only." in text
    assert re.search(r"^ *\[\d+\] Abstract \(\d+\)$", text, re.M)
    assert "Stroke | 12\nWomen only." in run(body, "--find", "women", kind=XML)[2]


# ---- nothing is left out in silence


def spans_of(text):
    """The numbers of `3, 7, 9-12`."""
    out = set()
    for span in re.findall(r"\d+(?:-\d+)?", text):
        first, _, last = span.partition("-")
        out.update(range(int(first), int(last or first) + 1))
    return out


LIMITS = [
    "Never above 20 mg.",
    "Not in the last three months.",
    "The maximum is 20 mg.",
    "It is contraindicated in porphyria.",
    "Kidney disease: 5 mg.",
    "With renal failure, 5 mg.",
    "Pregnant women: ask first.",
    "Halve it in the old.",
    "Do not exceed 20 mg.",
    "Use with caution in asthma.",
    "Only if lithium is stopped.",
    "Avoid it at night.",
    "By mouth only.",
    "Up to 20 mg a day.",
    "Reduce the dose by a third.",
    "Under 12 years: ask first.",
    "eGFR below 30: 5 mg.",
    "Adults \u2265 60 kg.",
    "Stop it if a rash comes.",
    "All but children.",
]


@pytest.mark.parametrize("limit", LIMITS)
def test_a_line_on_a_limit_is_quoted_from_wherever_it_stands(limit):
    where = [
        "<p>%s</p>" % limit,
        "<ul><li>%s</li></ul>" % limit,
        "<table><tr><td>Widgetol</td><td>%s</td></tr><tr><td>x</td><td>y</td></tr></table>" % limit,
        "<div>x<br>%s</div>" % limit,
        "<h3>%s</h3><p>x</p>" % limit,
    ]
    for body in where:
        text = ends("<p>Give 10 mg.</p>", body, "Small print")
        assert limit not in printed(text).replace(limit + " (", "")  # but for the headings' list
        there = r"^\[[34] Small print( > .*)?\] .*|^\[4 Small print > "  # or a heading itself
        assert re.search("(%s)%s" % (there, re.escape(limit)), said(text), re.M), said(text)
    lines = "Give 10 mg.\n%sSmall print\n%s\n%s" % ("Nothing.\n" * 1500, limit, "Nothing.\n" * 1500)
    text = run(lines, "--find", "give 10 mg", kind=PLAIN)[2]
    assert limit in said(text) and limit not in printed(text)


def test_a_line_that_is_no_limit_is_not_quoted_and_that_is_said():
    text = said(ends("<p>Give 10 mg.</p>", "<p>It did well (p<0.05).</p><p>Works at night.</p>"))
    assert "[No line that is not printed reads like a limit on use, as far as words tell]" in text
    assert "] It did" not in text and "] Works" not in text


def test_what_stands_under_a_heading_on_limits_is_quoted_whatever_its_words():
    body = (
        "<h2>Contraindications</h2><p>Porphyria.</p><h3>Relative</h3><p>Gout.</p>"
        "<h2>Betadrug</h2><h3>Dose</h3><p>Never above 7 mg.</p><h2>Storage</h2><p>In a box.</p>"
    )
    text = said(ends("<p>Give 10 mg.</p>", body))
    assert "[4 Contraindications] Porphyria." in text
    assert "[5 Contraindications > Relative] Gout." in text
    assert "[7 Betadrug > Dose] Never above 7 mg." in text  # whose limit it is
    assert "In a box" not in text


def test_a_heading_that_is_a_limit_itself_is_quoted():
    text = said(ends("<p>Give 10 mg.</p>", "<h3>Never above 20 mg</h3><h3>Else</h3><p>x</p>"))
    assert "] Never above 20 mg\n" in text
    # over a long section, whose lines are not all taken for limits
    text = said(ends("<p>Give 10 mg.</p>", "<h2>Not at night</h2>" + filler("So", 150)))
    assert "[4 Not at night] Not at night\n" in text and "So sentence" not in text


def test_of_a_long_line_the_sentences_on_limits_are_quoted_and_the_cut_is_said():
    words = "It was made up for this test alone and says nothing. " * 5
    line = "<p>%sNever above 20 mg.  %sNever at night. %s</p>" % (words, words, words)
    text = said(ends("<p>Give 10 mg.</p>", line))
    assert "[3 End] ... Never above 20 mg. ... Never at night. ...\n" in text
    many = "<p>%s</p>" % " ".join("Never with drug number %d." % n for n in range(20))
    text = said(ends("<p>Give 10 mg.</p>", many))
    assert re.search(
        r"^\[3 End\] Never with drug number 0\. .* \.\.\. \(14 more in this line\)$", text, re.M
    )
    # a sentence without an end: the words round the limit
    long = "<p>%s never above 20 mg %s</p>" % ("so " * 200, "and so " * 200)
    text = said(ends("<p>Give 10 mg.</p>", long))
    assert re.search(r"^\[3 End\] \.\.\. so .* never above 20 mg and so .* \.\.\.$", text, re.M)
    assert max(map(len, text.split("\n")[1:2])) < 200


def test_a_sentence_over_several_lines_is_quoted_as_one():
    lines = "Give 10 mg.\n%sPatients must\nnot have any disease of the\nkidneys.\nNothing.\n%s"
    lines %= ("Nothing.\n" * 1500, "Nothing.\n" * 1500)
    text = said(run(lines, "--find", "give 10 mg", kind=PLAIN)[2])
    assert "] Patients must not have any disease of the kidneys.\n" in text
    assert len(re.findall(r"^\[\d+\]", text, re.M)) == 1


def test_a_struck_line_and_a_repeated_one():
    body = "<del><p>x</p><p>Never above 20 mg.</p><p>x</p></del>" + "<p>Avoid it at night.</p>" * 9
    text = said(ends("<p>Give 10 mg.</p>", body))
    assert "(struck out) Never above 20 mg." in text and text.count("Avoid it at night.") == 1


def test_a_reference_is_no_limit_but_what_only_stands_among_them_is():
    end = "<p>Smith AB. Renal failure: never too late. J 2019;3:12.</p><p>Never above 20 mg.</p>"
    text = said(ends("<p>Give 10 mg.</p>", end, "References"))
    assert "[3 References] Never above 20 mg." in text and "Smith" not in text


def test_the_lines_on_the_drug_looked_for_are_quoted_first_and_the_others_are_named():
    drugs = ["Drug%s" % letter for letter in "ABCDEFGHIJKLMNOPQRS"] + ["Widgetol"]
    body = "<h1>Made-up drugs</h1><h2>Doses</h2><p>Give Widgetol 10 mg daily.</p>" + filler("D", 40)
    for drug in drugs:
        body += "<h2>%s</h2><h3>Trials</h3>%s<h3>Safety</h3>" % (drug, filler("Trial", 25))
        body += "<p>Never above %d mg.</p><p>Halve it in kidney failure.</p>" % len(drug)
        body += "<p>Do not give it at night.</p><p>Avoid it in the old.</p>"
    text = run(body, "--find", "widgetol 10 mg")[2]
    quotes = re.findall(r"^\[(\d+)(?: (.*?))?\] (.*)$", said(text), re.M)
    assert quotes and sum(len(" ".join(row)) for row in quotes) < 2000
    own = [row for row in said(text).split("\n") if "Widgetol > Safety" in row]
    assert own == ["[62 Widgetol > Safety] Never above 8 mg."]
    there = [int(number) for number, _title, _line in quotes]
    assert there.count(62) == 4 and there == sorted(there)  # the farthest, and all of its lines
    full = re.search(r"is full: (\d+) more are NOT quoted, in section (.*)\]", said(text))
    assert int(full[1]) + len(quotes) == 4 * len(drugs)
    assert spans_of(full[2]) | set(there) == set(range(5, 5 + 3 * len(drugs), 3))


def made_up_page(r):
    """A page of sections, notes, lists, tables and links in any order, some long; and its lines."""
    signs = ["<sup>a</sup>", "*", "<sup>1</sup>", "\u2020", "", "", "", "<sup>iv</sup>", "\u00b9"]
    top, long = r.choice([1, 3]), " More words." * r.choice([0, 100])
    body = ["<h%d>Page</h%d><p>Give 10 mg%s daily.%s</p>" % (top, top, r.choice(signs), long)]
    lines = []
    for number in range(r.randrange(5, 45)):
        words = r.choice(["Nothing here", "Never so", "Maximum", "Renal case", "A dose"])
        lines.append("%s %d of the page%s." % (words, number, r.choice(["", " more" * 40])))
        line = lines[-1][:-1] + r.choice(signs) + "."
        body.append(
            r.choice(
                [
                    "<h%d>Part %d</h%d><p>%s</p>" % (number % 3 + 2, number, number % 3 + 2, line),
                    "<p>%s</p>" % line,
                    "<div><h3>Box</h3><p>%s</p></div>" % line,
                    "<ul><li>%s</li></ul>" % line,
                    "<p>* %s</p>" % line,
                    "<table><tr><td>%s</td><td>5 mg</td></tr><tr><td>1</td><td>2</td></tr></table>"
                    % line,
                    "<h2>References</h2><p>%s</p>" % line,
                ]
            )
        )
        body.append(r.choice(["", "", filler("Filler", 60)]))
    return "".join(body) + filler("End", 90), lines


def test_every_section_and_every_limit_is_printed_or_named():
    for seed in range(60):
        body, lines = made_up_page(random.Random(seed))
        text = run(body, "--find", "give 10 mg")[2]
        end = said(text)
        if "all of it is printed]" in text or "[All of the page is printed]" in text:
            continue
        for sign, written in (("a", "^a"), ("iv", "^iv"), ("\u2020", "\u2020"), ("1", "\u00b9")):
            if written in printed(text):  # none of them has a note on these pages
                row = r"^\[(?:NO NOTE|Raised signs).*(?<!\w)%s(?!\w)" % sign
                assert re.search(row, end, re.M), (seed, sign)
        there = {int(n) for n in re.findall(r"^\[section (\d+)", printed(text), re.M)}
        rows = [row for row in end.split("\n") if "ection " in row]
        named = set()
        for row in rows:
            for found in re.findall(r"section ((?:\d+(?:-\d+)?(?:, )?)+)", row):
                named |= spans_of(found)
        count = int(re.search(r"\d+ of its (\d+) sections", end)[1])
        assert there | named >= set(range(1, count + 1)), seed
        unquoted = re.search(r"NOT quoted, in section (.*)\]", end)
        unquoted = spans_of(unquoted[1]) if unquoted else set()
        for line in lines:
            words = re.match(r".*? of the page", line)[0]
            if line.startswith(("Never", "Maximum", "Renal")) and words not in printed(text):
                assert words in end or unquoted, (seed, line)


# ---- words


@pytest.mark.parametrize(
    "words, there",
    [
        ("BETA-BLOCKER", "a beta blocker"),
        ("beta blocker", "a beta-blocker"),
        ("betablocker", "a beta-blocker"),
        ("hypotension", "hypo-<br>tension"),
        ("doses", "the dose is"),
        ("allergies", "an allergy to it"),
        ("cafe", "caf\u00e9"),
        ("5-10 mg", "5\u201310 mg"),
        ('"renal", (failure)', "failure, renal"),
        ("0.5 mg", "0.5 mg."),
        ("\u2265 30", "\u2265 30 kg"),
    ],
)
def test_words_are_found_in_any_form_of_the_same_word(words, there):
    body = "<h2>Here</h2><p>%s</p><h2>Else</h2>%s" % (there, filler("Else", 150))
    text = run(body, "--find", words)[2]
    assert "NOT FOUND" not in text and section(text, "Here"), text


@pytest.mark.parametrize(
    "words, there", [("30", "300 mg"), ("30", "30.5 mg"), ("5", "0.5 mg"), ("ace", "a place")]
)
def test_a_number_is_found_only_whole_and_a_word_only_by_its_beginning(words, there):
    body = "<h2>Here</h2><p>%s</p><h2>Else</h2>%s" % (there, "<p>else</p>" * 2000)
    assert "NOT FOUND" in run(body, "--find", words)[2]


def test_words_not_found_are_no_word_on_the_page_and_the_headings_are_given():
    code, line, text = run(PAGE, "--find", "widgetol overdose", "--find", "usual dose")
    assert code == fs.EXIT_READ and line.startswith("read: ")
    said = next(row for row in text.split("\n") if row.startswith("[NOT FOUND"))
    assert '"widgetol overdose"' in said
    # where each stands alone, for the next search
    assert re.search(r"widgetol: \d.*; overdose: nowhere", said)
    assert "does not show that the page lacks the fact" in said
    assert "Search again with other words, or read the whole page" in said
    assert "] Kidney disease (" in text
    assert '"usual dose": in section' in text  # the other words' section all the same
    # the outcome line, which the network log keeps, holds none of the words
    assert "widgetol" not in line and "dose" not in line


def test_a_page_read_only_in_part_says_so_beside_words_not_found(monkeypatch):
    said = "Only a part of this page could be read"
    assert said not in run(PAGE, "--find", "zebra")[2]
    monkeypatch.setattr(fs, "MAX_BYTES", len(PAGE) - 60)
    text = run(PAGE, "--find", "zebra")[2]
    assert said in text and "NOT FOUND" in text


def test_a_short_page_is_printed_whole_whatever_the_words():
    body = "<h2>Dosing</h2><p>Give 10 mg.</p><h2>Kidney disease</h2><p>Halve it.</p>"
    for words in ("give", "zebra"):
        text = run(body, "--find", words)[2]
        assert "Give 10 mg." in text and "Halve it." in text and "all of it is printed" in text
    assert 'NOT FOUND: "zebra"' in text and "Search again" not in text


# ---- the limit


def test_what_finds_no_room_is_named_and_can_be_read_by_its_number():
    body = "".join("<h2>Part %d</h2><p>word</p>%s" % (n, filler("Long", 200)) for n in range(6))
    _code, line, text = run(body, "--find", "word")
    assert len(text) <= 24000 and "at most 24000 characters" in text
    printed = [int(n) for n in re.findall(r"^\[section (\d+)", text, re.M)]
    assert printed and len(printed) < 6
    left = [n for n in range(1, 7) if n not in printed]
    span = "%d-%d" % (left[0], left[-1])
    assert "NOT printed, for want of room: %s]" % span in text
    assert "is NOT printed: section %s." % span in text
    for body_ in sections(text).values():  # none cut
        assert "number 199 says nothing at all." in body_
    text = run(body, "--section", str(left[0]))[2]
    assert list(sections(text)) == ["Part %d" % (left[0] - 1)]


def test_no_page_makes_the_reader_print_past_its_limit():
    words = ["dose", "renal", "10", "mg", "note", "of", "a", "widgetol"]
    for seed in range(12):
        r = random.Random(seed)
        body = []
        for _ in range(r.randrange(40, 900)):
            text = " ".join(r.choice(words) for _ in range(r.choice((3, 30, 300))))
            level = r.randrange(1, 7)
            body.append(
                r.choice(
                    [
                        "<h%d id=i%d>%s</h%d>" % (level, r.randrange(30), text[:150], level),
                        "<p id=i%d>%s*</p>" % (r.randrange(30), text),
                        "<p>%s <a href='#i%d'>x</a></p>" % (text, r.randrange(30)),
                        "<table><tr><td>%s<td>1</table>" % text,
                    ]
                )
            )
        finds = ["--find", "renal dose", "--find", "zebra", "--find", "widgetol 10 mg"]
        text = run("".join(body), *finds)[2]
        assert len(text) <= 24000 + 1, seed  # and the last line's end


def test_max_chars_sets_the_limit_that_is_said():
    text = run(PAGE, "--find", "sentence", "--max-chars", "8000")[2]
    assert len(text) <= 8000 and "at most 8000 characters" in text


def test_a_long_section_is_in_passages_that_part_no_table_and_say_what_goes_on():
    table = (
        "<table><tr><th>Who</th><th>Most</th></tr>"
        + "".join("<tr><td>Group %d</td><td>%d mg</td></tr>" % (n, n) for n in range(200))
        + "</table>"
    )
    body = "<h2>Dosing</h2>%s%s<p>Zebra line.</p>%s" % (
        filler("Before", 100),
        table,
        filler("After", 300),
    )
    text = run(body, "--find", "group 150")[2]
    held = next(part for part in sections(text).values() if "Group 150 | 150 mg" in part)
    assert "Who | Most" in held and "Group 199 | 199 mg" in held
    assert "Zebra line." in text  # the passage after it
    assert re.search(r"\[section \d+: Dosing, part \d of \d", text)
    # a table past all length is cut, and each part opens with its first rows
    long = table.replace("mg", "mg of widgetol by mouth, with a glass of water and with food")
    text = run("<h2>Dosing</h2>" + long * 1, "--find", "group 150")[2]
    held = next(part for part in sections(text).values() if "Group 150 | " in part)
    lead = (
        "[the table goes on; its caption and first rows:]\nDosing\nWho | Most\n[and further down:]"
    )
    assert held.strip().startswith(lead)


# ---- a page without headings, and a PDF


def test_a_page_without_headings_gives_the_passage_and_those_beside_it():
    lines = ["<p>Line %d of a page without headings.</p>" % n for n in range(1000)]
    text = run("".join(lines), "--find", "line 500")[2]
    assert "The page has no headings that can be told: it is read as" in text
    assert "Line 500 of" in text and "Line 430 of" in text and "Line 570 of" in text
    assert "Line 150 of" not in text and len(text) < 20000
    # what holds for all of a page is said where it begins; the other passages are named
    assert "Line 0 of" in text
    assert re.search(r"not printed: section 2-\d+, \d+-\d+\]", text)
    assert "NOT FOUND" in run("".join(lines), "--find", "zebra")[2]


def test_plain_text_gives_passages_too():
    lines = "\n".join("Line %d of plain text." % n for n in range(1000))
    text = run(lines, "--find", "line 500", kind=PLAIN)[2]
    assert "Line 500 of" in text and "Line 900 of" not in text
    # one line without end is cut between two words
    text = run("word " * 5000 + "zebra " + "word " * 5000, "--find", "zebra", kind=PLAIN)[2]
    assert "zebra" in text.split("[section", 1)[1] and len(text) < 20000


def made_pdf(pages):
    """A made-up PDF of these pages, each its lines."""
    return pdf_of(
        [
            b"BT /F1 9 Tf 50 700 Td %s ET"
            % b"".join(b"(%s) Tj 0 -12 Td " % line.encode() for line in lines)
            for lines in pages
        ]
    )


def test_a_pdf_gives_the_page_that_holds_the_words_and_the_two_beside_it():
    pages = [["Page %d line %d." % (p, n) for n in range(60)] for p in range(1, 13)]
    pages[6].append("Give 10 mg of widgetol.")
    pages[7].insert(0, "Not above 20 mg.")  # the limit on the next page
    pages[2] = []
    code, line, text = run(
        made_pdf(pages), "--find", "give widgetol", kind={"Content-Type": "application/pdf"}
    )
    assert code == fs.EXIT_READ and "application/pdf" in line and "(12 pages)" in line
    assert re.findall(r"^\[section (\d+): page (\d+)\]", text, re.M) == [
        ("6", "6"),
        ("7", "7"),
        ("8", "8"),
    ]
    assert "Give 10 mg" in text and "Not above 20 mg." in text
    assert "read as 12 pages, 1-12" in text
    text = run(made_pdf(pages), "--section", "3", kind={"Content-Type": "application/pdf"})[2]
    assert "[page 3 shows no text]" in section(text, "page 3")  # a picture, perhaps: said


# ---- what is not changed


def test_without_the_options_the_reader_prints_what_it_printed():
    code, line, text = run(PAGE)
    whole = fs.as_text(PAGE, "html")[0]
    assert (code, line, text) == (
        fs.EXIT_READ,
        "read: www.nice.org.uk text/html %d" % len(whole),
        whole + "\n",
    )


TAGS = "p div h1 h2 h3 ul li table tr td th sup sub a span b del img section caption math mfrac mn"


def made_up_markup(r, count):
    """Markup of every kind in no order, closed or not."""
    out, tags = [], TAGS.split()
    for _ in range(count):
        if r.random() < 0.5:
            tag, given = r.choice(tags), ""
            if r.random() < 0.4:
                given += ' id="i%d"' % r.randrange(9)
            if tag == "a":
                given += ' href="#i%d"' % r.randrange(9)
            out.append("<%s%s>" % (tag, given))
        elif r.random() < 0.5:
            out.append("</%s>" % r.choice(tags))
        else:
            out.append(r.choice(["5", "10", " mg ", "1", "/", "dose", "\n", " renal ", "2", "*"]))
    return "".join(out)


@pytest.mark.parametrize("kind", ["html", "xml"])
def test_the_sections_hold_the_page_s_own_text_and_no_figure_is_changed(kind):
    """The signs that mark a heading, a place and a link never part a number nor join two: what
    the sections hold is the text the reader prints without them, line by line."""
    module = fs.load_sections()
    for seed in range(600):
        r = random.Random(seed)
        body = made_up_markup(r, r.randrange(5, 80))
        text = fs.as_text(body, kind)[0]
        if text:
            page = module.model(fs.page_text(text, body, kind))
            assert "".join("".join(page["lines"]).split()) == "".join(text.split()), seed
            joined = "\n".join(page["lines"])
            assert re.findall(r"[\d./^]+", joined) == re.findall(r"[\d./^]+", text), seed
            firsts = [unit[2] for unit in page["units"]]
            assert firsts == [0] + [unit[3] + 1 for unit in page["units"]][:-1]
            assert page["units"][-1][3] == len(page["lines"]) - 1  # no line is in no section


def test_a_link_in_a_long_paragraph_belongs_to_the_passage_it_stands_in():
    words = " ".join("word%d of a long paragraph" % n for n in range(600))
    body = (
        '<h2>Dosing</h2><p>%s Give 10 mg<a href="#n">a</a> daily. %s</p>%s<p id="n">With food.</p>'
        % (
            words,
            words,
            "<h2>Else</h2>" + filler("Else", 160) + "<h2>End</h2>",
        )
    )
    text = run(body, "--find", "give 10 mg")[2]
    held = next(part for part in sections(text).values() if "Give 10 mg" in part)
    assert "[a note to section" in held and "With food." in held


def test_a_dose_with_a_named_place_inside_it_stays_one_number():
    body = '<h2>Dosing</h2><p>Give 1<span id="x">0</span> mg<sup id="y">2</sup>, 5<a href="#x">1</a>.</p>'
    body += "<h2>Else</h2>" + filler("Else", 150)
    text = run(body, "--find", "give")[2]
    assert "Give 10 mg^2, 5 1." in text


def test_a_fault_in_the_markup_costs_the_headings_and_not_the_page(monkeypatch):
    monkeypatch.setattr(fs, "marked", None)  # calling it is a fault
    text = run(PAGE, "--find", "halve it")[2]
    assert "Halve it below 30 mL/min." in text and "no headings that can be told" in text


@pytest.mark.parametrize(
    "body",
    [
        "<h2>word dose</h2><p>x</p>" * 25000,
        "<div id=a>" * 60000 + "word",
        "<a href='#a'>1</a><p id=a>word dose* 5</p>" * 15000,
        "<h2>word</h2><p>a</p><h3>Notes</h3><p>b</p>" * 12000,
    ],
    ids=["headings", "places inside places", "links", "notes"],
)
def test_a_large_page_is_told_apart_in_seconds(body):
    start = time.monotonic()
    code, _line, text = run(body, "--find", "dose zebra", "--find", "word")
    assert code == fs.EXIT_READ and len(text) < 24001
    assert time.monotonic() - start < 40


# ---- a page kept


def test_a_second_look_asks_nothing_though_the_website_is_gone(tmp_path):
    keep = str(tmp_path / "pages")
    web = Web({URL: (200, HTML, PAGE.encode())})
    first = run(PAGE, "--keep", keep, "--find", "usual dose", web=web)
    assert web.asked == [URL] and "(kept)" not in first[1]
    gone = Web({})  # any request is a KeyError
    again = run("", "--keep", keep, "--find", "usual dose", web=gone)
    assert again[2] == first[2] and " (kept) (printed " in again[1]
    assert "Halve it" in run("", "--keep", keep, "--find", "kidney", web=gone)[2]
    number = re.search(r"\[(\d+)\] Follow-up", first[2])[1]
    assert "Follow sentence number 89" in run("", "--keep", keep, "--section", number, web=gone)[2]
    whole = run("", "--keep", keep, web=gone)  # the whole page, as a first look prints it
    assert whole[2] == run(PAGE)[2] and whole[1] == run(PAGE)[1] + " (kept)"
    out = tmp_path / "page.txt"
    assert run("", "--keep", keep, "--out", str(out), web=gone)[0] == fs.EXIT_READ
    assert out.read_text(encoding="utf-8") == whole[2]
    assert gone.asked == []


def test_the_kept_file_s_name_tells_nothing_and_it_is_the_callers_alone(tmp_path):
    keep = tmp_path / "pages"
    run(PAGE, "--keep", str(keep))
    (name,) = os.listdir(str(keep))
    assert re.match(r"page-[0-9a-f]{32}\.json\Z", name)
    if os.name == "posix":
        assert os.stat(str(keep / name)).st_mode & 0o077 == 0
        assert os.stat(str(keep)).st_mode & 0o077 == 0


def test_another_address_an_old_copy_and_a_broken_one_are_asked_for(tmp_path):
    keep = tmp_path / "pages"
    web = Web({URL: (200, HTML, PAGE.encode()), URL + "2": (200, HTML, b"<p>Two.</p>")})
    run("", "--keep", str(keep), web=web)
    assert run("", "--keep", str(keep), web=web, url=URL + "2")[2] == "Two.\n"
    assert web.asked == [URL, URL + "2"]
    path = keep / fs.kept_name(URL)
    kept = json.loads(path.read_text(encoding="utf-8"))
    odd = dict(kept, line="read: www.nice.org.uk text/html 1\nmore")
    broken = [
        "",
        "[]",
        json.dumps(kept)[:500],
        json.dumps(dict(kept, asked="x")),
        json.dumps(dict(kept, form=0)),
        json.dumps(dict(kept, at=kept["at"] - 13 * 3600)),
        json.dumps(dict(kept, at=kept["at"] + 3600)),
        json.dumps(dict(odd, sum=fs.kept_sum(odd))),
        json.dumps(dict(kept, page={"lines": ["x"]})),
        json.dumps(dict(kept, page=dict(kept["page"], units=[["x", 1, 0, "0"]]))),
        json.dumps(dict(kept, page=dict(kept["page"], tables=None))),
        json.dumps(dict(kept, text=kept["text"][:-9])),
        json.dumps({key: kept[key] for key in kept if key != "sum"}),
    ]
    for text in broken:
        path.write_text(text, encoding="utf-8")
        before = len(web.asked)
        _code, line, shown = run("", "--keep", str(keep), "--find", "usual dose", web=web)
        assert "(kept)" not in line and "Give 10 mg" in shown, text[:80]
        assert len(web.asked) == before + 1, text[:80]
    path.write_text(json.dumps(dict(kept, at=kept["at"] - 3600)), encoding="utf-8")
    assert "(kept)" in run("", "--keep", str(keep), web=Web({}))[1]


def test_a_kept_page_of_a_refused_address_is_not_shown(tmp_path):
    keep, bad = tmp_path / "pages", "https://en.wikipedia.org/wiki/X"
    run(PAGE, "--keep", str(keep))
    kept = json.loads((keep / fs.kept_name(URL)).read_text(encoding="utf-8"))
    (keep / fs.kept_name(bad)).write_text(json.dumps(dict(kept, asked=bad)), encoding="utf-8")
    web = Web({})
    assert run("", "--keep", str(keep), "--find", "dose", web=web, url=bad) == (
        fs.EXIT_REFUSED,
        "refused: en.wikipedia.org",
        "",
    )
    assert web.asked == []


def test_the_host_a_kept_page_came_from_is_judged_again(tmp_path):
    keep, final = tmp_path / "pages", "https://www.who.int/made-up"
    web = Web({URL: (302, {"Location": final}, b""), final: (200, HTML, PAGE.encode())})
    assert "read: www.who.int " in run("", "--keep", str(keep), web=web)[1]
    path = keep / fs.kept_name(URL)
    kept = json.loads(path.read_text(encoding="utf-8"))
    kept["line"] = kept["line"].replace("www.who.int", "en.wikipedia.org")
    path.write_text(json.dumps(dict(kept, sum=fs.kept_sum(kept))), encoding="utf-8")
    code, line, _text = run("", "--keep", str(keep), web=web)
    assert "wikipedia" not in line and "(kept)" not in line and len(web.asked) == 4


def test_only_a_page_read_is_kept_and_only_where_out_may_write(tmp_path):
    keep = tmp_path / "pages"
    run("", "--keep", str(keep), web=Web({URL: (404, HTML, b"")}))
    assert os.listdir(str(keep)) == []
    web = Web({URL: (200, HTML, PAGE.encode())})
    hooks = os.path.join(os.path.dirname(fs.load_gate().__file__), "pages")
    for folder in (hooks, str(tmp_path / "no" / "such")):
        code, line, _text = run("", "--keep", folder, web=web)
        assert code == fs.EXIT_USAGE and line.startswith("not written: ") and "--keep" in line
        assert not os.path.exists(folder)
    if hasattr(os, "symlink"):
        os.symlink(str(tmp_path / "secret"), str(keep / fs.kept_name(URL)))
        assert run("", "--keep", str(keep), web=web)[0] == fs.EXIT_USAGE
        assert not (tmp_path / "secret").exists()
    assert web.asked == []


def test_a_paper_by_its_number_is_kept_and_searched_as_any_page(tmp_path):
    keep = str(tmp_path / "pages")
    record = "1. A made-up journal.\n\nWidgetol in adults.\n\nPMID: 123\n"
    url = fs.EUTILS + "efetch.fcgi?db=pubmed&id=123&rettype=abstract&retmode=text&tool=" + fs.TOOL
    web = Web({url: (200, PLAIN, record.encode())})
    first = run("", "--keep", keep, "--find", "widgetol", web=web, url="pmid:123")
    assert first[1].endswith(" pmid 123 (printed %d)" % (len(first[2]) - 1))
    again = run("", "--keep", keep, "--find", "widgetol", web=Web({}), url="pmid:123")
    assert " pmid 123 (kept) (printed " in again[1] and again[2] == first[2]


# ---- the call, and the line the network log keeps


def test_the_line_says_how_much_was_printed():
    _code, line, text = run(PAGE, "--find", "usual dose")
    held = len(fs.as_text(PAGE, "html")[0])
    assert line == "read: www.nice.org.uk text/html %d (printed %d)" % (held, len(text) - 1)


@pytest.mark.parametrize(
    "argv",
    [
        ["--find", "..."],
        ["--find", "x" * 121],
        ["--find", "a"] * 7,
        ["--section", "0"],
        ["--section", "9-7"],
        ["--section", "one"],
        ["--find", "dose", "--out", "page.txt"],
        ["--section", "1", "--out", "page.txt"],
    ],
)
def test_a_call_that_cannot_be_right_asks_nothing(argv):
    web = Web({})
    code, line, text = run("", *argv, web=web)
    assert (code, line, text) == (fs.EXIT_USAGE, "", "") and web.asked == []


def test_a_section_that_is_not_there_is_said_not_to_be():
    text = run(PAGE, "--section", "2,99")[2]
    assert re.search(r"\[No section 99: the page has 1-\d+\]", text)
    assert "Scope sentence number 3 " in text
