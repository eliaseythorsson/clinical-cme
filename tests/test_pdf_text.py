# SPDX-License-Identifier: MIT
"""Issue #594: `scripts/pdf_text.py` reads the text of a PDF for the shell reader, with the
standard library alone, inside fixed bounds, and without running, opening or following anything
a PDF holds. Every PDF here is built by `build` from made-up text; none is a real document.

`tests/fetch_gate_inversions.py` inverts each condition of the module ("pdf:"); these tests
are what must then fail."""

import importlib.util
import os
import time
import zlib

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(
    HERE, "..", "plugins", "clinical-cme", "skills", "clinical-cme", "scripts", "pdf_text.py"
)
_spec = importlib.util.spec_from_file_location("pdf_text", PATH)
pt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pt)

FONT = b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"
SECONDS = 20  # what a cap-sized hostile input may take here; it takes about one


def stream(data, extra=b"", pack=True):
    body = zlib.compress(data) if pack else data
    kind = b"/Filter/FlateDecode" if pack else b""
    return b"<</Length %d%s%s>>stream\n%s\nendstream" % (len(body), kind, extra, body)


def build(objects, root=1, trailer=True, extra=b""):
    """A PDF of the given objects ({number: bytes of the object}); no cross-reference table,
    as the reader never uses one."""
    parts = [b"%PDF-1.7\n"]
    for num in objects:
        parts.append(b"%d 0 obj\n%s\nendobj\n" % (num, objects[num]))
    if trailer:
        parts.append(b"trailer\n<</Root %d 0 R%s>>\n%%%%EOF\n" % (root, extra))
    return b"".join(parts)


def pages(contents, fonts=None, resources=None, pack=True, **more):
    """A PDF with one page for each content stream given, all sharing the fonts."""
    fonts = fonts or {b"F1": FONT}
    objects = {1: b"<</Type/Catalog/Pages 2 0 R>>"}
    at, kids, named = 10, [], []
    for label in fonts:
        objects[at] = fonts[label]
        named.append(b"/%s %d 0 R" % (label, at))
        at += 1
    shared = resources or b"<</Font<<%s>>>>" % b"".join(named)
    for content in contents:
        objects[at] = b"<</Type/Page/Parent 2 0 R/Contents %d 0 R>>" % (at + 1)
        objects[at + 1] = stream(content, pack=pack)
        kids.append(b"%d 0 R" % at)
        at += 2
    objects[2] = b"<</Type/Pages/Kids[%s]/Count %d/Resources %s>>" % (
        b" ".join(kids),
        len(kids),
        shared,
    )
    return build(objects, **more)


def text(content, **more):
    return pt.text_of(pages([content], **more))[0]


def test_a_page_s_shown_text_is_read():
    raw = pages([b"BT /F1 12 Tf 72 700 Td (A made-up line.) Tj ET"])
    assert pt.text_of(raw) == ("A made-up line.", 1, True)


def test_a_stream_that_is_not_packed_is_read_too():
    assert text(b"BT /F1 12 Tf (plain made-up words) Tj ET", pack=False) == "plain made-up words"


def test_a_form_feed_stands_between_two_pages_and_the_pages_are_counted():
    raw = pages([b"BT /F1 9 Tf (first) Tj ET", b"BT /F1 9 Tf (second) Tj ET"])
    assert pt.text_of(raw) == ("first\n\f\nsecond", 2, True)


def test_a_page_without_text_keeps_its_place_but_the_last_ones_add_nothing():
    raw = pages([b"BT /F1 9 Tf (first) Tj ET", b"0 0 m", b"BT /F1 9 Tf (third) Tj ET", b"q Q"])
    assert pt.text_of(raw) == ("first\n\f\n\n\f\nthird", 4, True)


def test_a_file_whose_pages_show_no_text_gives_none_and_is_whole():
    assert pt.text_of(pages([b"q 100 0 0 100 0 0 cm /Im1 Do Q"])) == ("", 1, True)


# ---- where a line breaks and where a space stands


def test_text_that_moves_down_starts_a_new_line():
    assert text(b"BT /F1 10 Tf 72 700 Td (one) Tj 0 -12 Td (two) Tj ET") == "one\ntwo"


def test_text_that_moves_on_along_the_line_gets_a_space_and_touching_text_none():
    font = {b"F1": b"<</Type/Font/Subtype/Type1/FirstChar 97/Widths[500 500 500]>>"}
    assert text(b"BT /F1 10 Tf (ab) Tj 10 0 Td (c) Tj ET", fonts=font) == "abc"
    assert text(b"BT /F1 10 Tf (ab) Tj 15 0 Td (c) Tj ET", fonts=font) == "ab c"
    assert text(b"BT /F1 10 Tf (ab) Tj 12.5 0 Td (c) Tj ET", fonts=font) == "ab c"
    assert text(b"BT /F1 10 Tf (ab) Tj 11.5 0 Td (c) Tj ET", fonts=font) == "abc"


def test_text_set_far_back_on_its_line_gets_a_space():
    assert text(b"BT /F1 10 Tf 300 0 Td (right) Tj -280 0 Td (left) Tj ET") == "right left"


def test_a_raised_figure_stays_on_its_line():
    assert text(b"BT /F1 10 Tf (m) Tj 0 4 Td (2) Tj ET").replace(" ", "") == "m2"
    assert text(b"BT /F1 10 Tf (m) Tj 0 7 Td (2) Tj ET") == "m\n2"


def test_a_smaller_raised_figure_is_marked_as_one():
    body, small = b"/F1 10 Tf ", b"/F1 6 Tf "
    font = {b"F1": b"<</Type/Font/Subtype/Type1/FirstChar 32/Widths[%s]>>" % (b"500 " * 95)}

    def line(*steps):
        return text(b"BT " + b"".join(steps) + b" ET", fonts=font)

    up, down = b" 0 3.4 Td ", b" 3 -3.4 Td "
    ten = body + b"(x 10) Tj 20 0 Td "
    assert line(ten, up, small, b"(9) Tj", down, body, b"(/L) Tj") == "x 10^9/L"
    # raised by 0.4 of the line, more than 0.6 of the small letters: still on its line
    assert line(ten, b"0 4 Td ", small, b"(9) Tj 3 -4 Td ", body, b"(/L) Tj") == "x 10^9/L"
    assert line(ten, up, small, b"(-) Tj (12) Tj", b" 9 -3.4 Td ", body, b"(/L) Tj") == "x 10^-12/L"
    assert line(ten, small, b"3.4 Ts (9) Tj 0 Ts 3 0 Td ", body, b"(/L) Tj") == "x 10^9/L"
    # one that is not smaller, after a figure: a doubt shown, never the next digit (109)
    assert line(ten, up, b"(9) Tj") == "x 10^9"
    assert line(ten, b"0 7.5 Td ", small, b"(9) Tj") == "x 10^9"
    assert line(ten, b"0 1.2 Td ", small, b"(9) Tj") == "x 10^9"
    assert line(ten, b"2.4 3.4 Td ", small, b"(9) Tj") == "x 10^9"
    assert line(body, b"(5.) Tj 10 3.4 Td ", small, b"(1) Tj") == "5.^1"
    assert line(body, b"(5) Tj (,) Tj 10 3.4 Td ", small, b"(1) Tj") == "5,^1"
    assert line(body, b"(MBq,) Tj 22 3.4 Td ", small, b"(131) Tj") == "MBq, 131"
    # none of these is a power: a letter, a lowered figure, one set apart, one a line up
    assert "^" not in line(ten, up, small, b"(th) Tj")
    assert "^" not in line(ten, b"0 -2 Td ", small, b"(2) Tj", b" 3 2 Td ", body, b"(5) Tj")
    assert "^" not in line(ten, b"9 3.4 Td ", small, b"(9) Tj")
    assert line(ten, b"0 12 Td ", small, b"(9) Tj") == "x 10\n9"


def test_a_raised_figure_is_told_from_a_lowered_one_on_a_page_drawn_from_its_top():
    # a browser turns the page over, then each text back: up is down in the page's numbers
    font = {b"F1": b"<</Type/Font/Subtype/Type1/FirstChar 32/Widths[%s]>>" % (b"500 " * 95)}
    page = b"q 1 0 0 -1 0 792 cm BT /F1 10 Tf 1 0 0 -1 0 90 Tm (10) Tj /F1 6 Tf 1 0 0 -1 10 %s Tm (9) Tj ET Q"
    assert text(page % b"86.6", fonts=font) == "10^9"
    assert text(page % b"92", fonts=font) == "10 9"
    by_steps = (
        b"q 1 0 0 -1 0 792 cm BT 1 0 0 -1 0 90 Tm /F1 10 Tf (10) Tj 10 %s Td /F1 6 Tf (9) Tj ET Q"
    )
    assert text(by_steps % b"3.4", fonts=font) == "10^9"
    assert text(by_steps % b"-2", fonts=font) == "10 9"


EVEN = {b"F1": b"<</Type/Font/Subtype/Type1/FirstChar 32/Widths[%s]>>" % (b"500 " * 95)}
BODY, SMALL = b"/F1 10 Tf ", b"/F1 6 Tf "


def line(*steps):
    """The text of one line whose every character is half as wide as its size."""
    return text(b"BT " + b"".join(steps) + b" ET", fonts=EVEN)


def test_two_figures_that_touch_and_are_not_one_number_are_kept_apart():
    # a note's number before its dose; a lowered figure; a figure of another size
    assert line(SMALL, b"0 3.4 Td (1) Tj 3 -3.4 Td ", BODY, b"(50 mg) Tj") == "1 50 mg"
    assert line(BODY, b"(H) Tj 5 -2 Td ", SMALL, b"(2) Tj 3 2 Td ", BODY, b"(5) Tj") == "H2 5"
    assert line(BODY, b"(5) Tj 5 -1 Td ", SMALL, b"(1) Tj") == "5 1"
    assert line(SMALL, b"(5) Tj 3 -1.5 Td ", BODY, b"(1) Tj") == "5 1"
    # one number set in two sizes on one line, or with its figures drawn close
    assert line(BODY, b"(5) Tj 5 0 Td ", SMALL, b"(0) Tj") == "50"
    assert line(SMALL, b"(1) Tj 3 0 Td ", BODY, b"(5) Tj") == "15"
    assert line(BODY, b"[(1)300(50)] TJ") == "150"
    assert line(BODY, b"(5) Tj 1 0 Td (6) Tj") == "5 6"
    assert line(BODY, b"(5) Tj 5 -2 Td (6) Tj") == "5 6"
    assert line(BODY, b"(5) Tj 5 0 Td (1) Tj 5 0.5 Td (2) Tj") == "512"
    assert line(BODY, b"(V) Tj 1 0 Td (6) Tj") == "V6"


def test_a_fraction_of_small_figures_is_one():
    one = BODY + b"(1) Tj 5 3.4 Td " + SMALL + b"(1) Tj 3 -3.4 Td "
    end = b" 3 0 Td " + BODY + b"( tablets) Tj"
    assert line(one, b"(/) Tj 3 0 Td (2) Tj", end) == "1 1/2 tablets"
    assert line(one, b"(/2) Tj 3 0 Td", end) == "1 1/2 tablets"
    stroke = BODY + b"(/) Tj 5 -1 Td " + SMALL + b"(2) Tj 0 1 Td"
    assert line(one, stroke, end) == "1 1/2 tablets"
    assert line(one, b"(/) Tj 3 0 Td (4) Tj 3 0 Td ", BODY, b"(5) Tj") == "1 1/4 5"
    high = BODY + b"(1) Tj 5 4 Td " + SMALL + b"(1) Tj 3 -4 Td "
    assert line(high, b"(/) Tj 3 0 Td (2) Tj", end) == "1 1/2 tablets"
    # two small figures one above the other are not guessed at, and stay on two lines
    assert line(high, b"-3 -1 Td (2) Tj") == "1^1\n2"
    # a date after a note's number is no fraction
    assert "1/12/2026" in line(one, b"(/12/2026) Tj") and "1 1/" not in line(one, b"(/12/2026) Tj")
    assert line(one, b"(/) Tj 3 0 Td (12) Tj 6 0 Td (/26) Tj") == "1^1/12/26"
    # a power over something of the line's own size is none
    assert line(one, BODY, b"(/2 a) Tj") == "1^1/2 a"
    assert line(one, b"0 -0.2 Td ", BODY, b"(/2 a) Tj") == "1^1/2 a"
    assert line(one, BODY, b"(/L) Tj 10 0 Td ", SMALL, b"(2) Tj") == "1^1/L2"


def test_a_power_that_is_a_fraction_is_never_a_mixed_number():
    def power(base, *parts):
        out = [BODY, b"(%s) Tj %d 3.6 Td " % (base, 5 * len(base)), b"/F1 7 Tf "]
        return line(*out, b" 3.5 0 Td ".join(b"(%s) Tj" % part for part in parts), b" ( mg) Tj")

    assert power(b"3 x 70", b"3", b"/", b"4") == "3 x 70^3/4 mg"
    assert power(b"70", b"3", b"/4") == "70^3/4 mg"
    assert power(b"W", b"3", b"/", b"4") == "W^3/4 mg"
    assert power(b"\\(70/70\\)", b"3", b"/", b"4")[:11] in ("(70/70)^3/4", "(70/70) 3/4")
    # a fraction set as one inside the power: its lower figure is still above the line
    nice = BODY + b"(70) Tj 10 5 Td " + SMALL + b"(3) Tj 3 -1.5 Td (/) Tj 3 -0.5 Td (4) Tj"
    assert line(nice) == "70^3/4"
    # after a letter or a bracket a fraction of small figures is no part of a mixed number
    low = b" 5 3.4 Td " + SMALL + b"(1) Tj 3 -3.4 Td (/) Tj 3 0 Td (2) Tj"
    assert line(BODY, b"(W) Tj", low) == "W^1/2"
    assert line(BODY, b"(W ) Tj 5 0 Td", low) == "W 1/2"


def test_a_figure_or_a_dash_of_the_line_s_own_size_set_a_little_high_is_no_power():
    assert line(BODY, b"(5) Tj 7.5 2 Td (10 mg) Tj") == "5 10 mg"
    assert line(BODY, b"(5) Tj 7.4 2.5 Td (10 mg) Tj") == "5 10 mg"
    for dash in (b"-", b"\\226"):
        shown = "5%s10 mg" % ("-" if dash == b"-" else "\u2013")
        for tail in (b" 5 -2 Td (10 mg) Tj", b" (10 mg) Tj"):
            assert line(BODY, b"(5) Tj 5 2 Td (" + dash + b") Tj", tail) == shown
        # a smaller one raised by 0.12, as some fonts set a range
        low = b"(5) Tj 5 1.2 Td /F1 8 Tf (" + dash + b") Tj 4 -1.2 Td "
        assert line(BODY, low, BODY, b"(10 mg) Tj") == shown
    # a smaller text set a little high beside a word or a sign, as in the cell of a table
    for before in (b"(Dose ) Tj 25 1.2 Td ", b"(n) Tj 5 1.2 Td ", b"(=) Tj 5 3 Td "):
        assert "^" not in line(BODY, before, b"/F1 7 Tf (50 mg) Tj")
    # one number whose figures do not stand quite level
    assert line(BODY, b"(1) Tj 5 1.6 Td (5) Tj 5 -1.6 Td (0) Tj") == "150"


def test_a_figure_whose_width_is_not_told_is_still_part_of_its_number():
    cmap = b"1 beginbfrange <0000> <0009> <0030> endbfrange"
    steps = b"<0001> Tj 5.5 0 Td <0005> Tj 5.5 0 Td <0000> Tj"  # taken for ten wide each
    assert pt.text_of(wide(cmap, steps))[0] == "150"


def test_text_after_an_empty_string_is_read():
    assert text(b"BT /F1 10 Tf () Tj (5 mg) Tj 0 -20 Td (6) Tj ET") == "5 mg\n6"


def test_text_drawn_twice_in_its_place_to_look_bold_is_read_once():
    assert line(BODY, b"(5) Tj 0.3 0 Td (5) Tj 8 0 Td (mg) Tj") == "5 mg"
    assert line(BODY, b"(5) Tj 5 0 Td (5) Tj") == "55"
    assert line(BODY, b"(5) Tj 0.3 0 Td (6) Tj") == "5 6"


def test_text_turned_on_its_side_breaks_into_its_own_lines():
    # two lines of a table set sideways lie side by side on the page
    sideways = b"0 1 -1 0 100 50 Tm (10) Tj 0 1 -1 0 111 50 Tm (20) Tj 0 1 -1 0 111 65 Tm (mg) Tj"
    assert line(BODY, sideways) == "10\n20 mg"
    page = b"q 0 1 -1 0 600 0 cm BT /F1 10 Tf (10) Tj 0 -12 Td (20) Tj 15 0 Td (mg) Tj ET Q"
    assert text(page, fonts=EVEN) == "10\n20 mg"
    power = b"0 1 -1 0 100 50 Tm (10) Tj /F1 6 Tf 0 1 -1 0 96.6 60 Tm (9) Tj"
    assert line(BODY, power) == "10^9"
    assert line(BODY, b"(5) Tj 0 1 -1 0 5 0 Tm (6) Tj") == "5\n6"
    # letters drawn upside down by their font are put right by the page: up is theirs
    over = b"1 0 0 -1 0 0 cm BT /F1 10 Tf (10) Tj 10 3.4 Td /F1 6 Tf (9) Tj ET"
    assert text(over, fonts=EVEN) == "10^9"
    # a size below 0 on a page turned half round is upright text
    assert line(b"/F1 -10 Tf -1 0 0 -1 0 0 Tm (10) Tj -10 -3.4 Td /F1 -6 Tf (9) Tj") == "10^9"


def test_the_state_of_the_text_is_kept_and_put_back_and_a_form_takes_it_over():
    six = b"<</Type/Font/Subtype/Type1/Encoding<</Differences[53/six]>>>>"
    both = {b"F1": FONT, b"F2": six}
    assert text(b"/F1 10 Tf q /F2 10 Tf Q BT (5 mg) Tj ET", fonts=both) == "5 mg"
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[3 0 R]>>",
        3: b"<</Type/Page/Contents 4 0 R/Resources<</Font<</F1 9 0 R/F2 8 0 R>>"
        b"/XObject<</X 5 0 R>>>>>>",
        4: stream(b"/F2 10 Tf q /F1 10 Tf /X Do Q BT 0 -40 Td (5) Tj ET"),
        # it puts back what it never kept, and keeps what it never puts back
        5: stream(b"Q BT (5) Tj ET q q /F2 10 Tf", b"/Subtype/Form"),
        8: six,
        9: FONT,
    }
    assert pt.text_of(build(objects))[0] == "5\n6"
    objects[4] = stream(b"/F2 10 Tf /X Do")
    assert pt.text_of(build(objects))[0] == "6"
    # more kept than there is room for: each is still put back in its turn
    deep = b"/F1 10 Tf q /F2 10 Tf " + b"q " * 70 + b"Q " * 70
    deep += b"BT (5) Tj ET Q BT 0 -20 Td (5) Tj ET"
    assert text(deep, fonts=both) == "6\n5"


def test_a_form_s_own_matrix_places_its_text():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[3 0 R]>>",
        3: b"<</Type/Page/Contents 4 0 R/Resources<</Font<</F1 9 0 R>>/XObject<</X 5 0 R>>>>>>",
        4: stream(b"BT /F1 10 Tf (5) Tj ET /X Do"),
        5: stream(b"BT /F1 10 Tf 5 0 Td (6) Tj ET", b"/Subtype/Form/Matrix[1 0 0 1 0 -20]"),
        9: FONT,
    }
    assert pt.text_of(build(objects))[0] == "5\n6"


def test_a_wide_gap_inside_one_step_is_a_space_and_kerning_is_none():
    assert text(b"BT /F1 10 Tf [(made)-300(up)] TJ ET") == "made up"
    assert text(b"BT /F1 10 Tf [(ma)-20(de)15(up)] TJ ET") == "madeup"
    assert text(b"BT /F1 10 Tf [(made)300(up)] TJ ET") == "madeup"


def test_the_width_of_what_was_shown_counts_with_its_spacing():
    font = {b"F1": b"<</Type/Font/Subtype/Type1/FirstChar 32/Widths[250]>>"}
    # a letter is 500 here and a space 250: at size 10, `aa` is 10 wide and `a a` 12.5;
    # character spacing 1 adds 2 to `aa`, word spacing 2 adds 2 to `a a`
    assert text(b"BT /F1 10 Tf 1 Tc (aa) Tj 12.5 0 Td (b) Tj ET", fonts=font) == "aab"
    assert text(b"BT /F1 10 Tf (aa) Tj 12.5 0 Td (b) Tj ET", fonts=font) == "aa b"
    assert text(b"BT /F1 10 Tf 2 Tw (a a) Tj 16 0 Td (b) Tj ET", fonts=font) == "a ab"
    assert text(b"BT /F1 10 Tf (a a) Tj 16 0 Td (b) Tj ET", fonts=font) == "a a b"
    assert text(b"BT /F1 10 Tf 200 Tz (aa) Tj 21 0 Td (b) Tj ET", fonts=font) == "aab"


def test_the_matrix_of_the_text_sets_place_and_scale():
    assert text(b"BT /F1 1 Tf 10 0 0 10 72 700 Tm (one) Tj 10 0 0 10 72 688 Tm (two) Tj ET") == (
        "one\ntwo"
    )
    # at scale 10 a raise of 0.4 is 4 points: the same line, as with a font of size 10
    assert "\n" not in text(b"BT /F1 1 Tf 10 0 0 10 0 0 Tm (m) Tj 0 0.4 Td (2) Tj ET")
    assert text(b"BT /F1 1 Tf 0 10 -10 0 0 0 Tm (turned) Tj ET") == "turned"


@pytest.mark.parametrize(
    "steps",
    [
        b"12 TL (one) Tj T* (two) Tj",
        b"12 TL (one) Tj (two) '",
        b'12 TL (one) Tj 0 0 (two) "',
        b"(one) Tj 0 -12 TD (two) Tj T* (three) Tj",
    ],
)
def test_the_steps_that_start_a_next_line(steps):
    lines = text(b"BT /F1 10 Tf 0 700 Td " + steps + b" ET").split("\n")
    assert lines[:2] == ["one", "two"] and lines[2:] in ([], ["three"])


def test_text_placed_by_the_page_s_own_matrix_breaks_into_lines():
    content = b"q 1 0 0 1 72 700 cm BT /F1 10 Tf (one) Tj ET Q q 1 0 0 1 72 688 cm BT /F1 10 Tf (two) Tj ET Q"
    assert text(content) == "one\ntwo"
    assert text(b"q 2 0 0 2 0 0 cm BT /F1 10 Tf (one) Tj 0 -5 Td (two) Tj ET Q") == "one two"
    assert text(b"q 2 0 0 2 0 0 cm Q BT /F1 10 Tf (one) Tj 0 -7 Td (two) Tj ET") == "one\ntwo"
    assert text(b"Q Q BT /F1 10 Tf (still read) Tj ET") == "still read"


def test_white_space_is_folded_and_what_is_no_character_is_marked_once():
    assert (
        text(b"BT /F1 10 Tf (  made \\t up\\000\\001\\177 words  ) Tj ET") == "made up\ufffd words"
    )
    assert text(b"BT /F1 10 Tf (5\\t10\\0) Tj ET") == "5 10"
    assert text(b"BT /F1 10 Tf (5\\25510) Tj ET") == "5-10"  # the hyphen a page shows


# ---- strings, names and numbers as a PDF writes them


def test_a_string_s_brackets_and_escapes():
    assert (
        text(
            rb"BT /F1 10 Tf (a (nested) b \(c\) \\ \101\1023 d\
e) Tj ET"
        )
        == "a (nested) b (c) \\ AB3 de"
    )
    assert text(b"BT /F1 10 Tf (broken\\\r\nline \\q) Tj ET") == "brokenline q"
    assert text(b"BT /F1 10 Tf (broken\\\rline) Tj ET") == "brokenline"
    assert text(b"BT /F1 10 Tf (never closed") == ""
    assert pt.literal(b"never closed", 0) == (b"never closed", 12)
    assert pt.literal(b"ends in \\", 0) == (b"ends in ", 9)
    assert pt.literal(b"\\7)", 0) == (b"\x07", 3)
    assert pt.literal(b"\\777)", 0) == (b"\xff", 5)


def test_a_string_written_in_hex():
    assert text(b"BT /F1 10 Tf <6D 61\n6465> Tj ET") == "made"
    assert pt.unhex(b"<414>") == b"A@"


def test_a_name_with_a_coded_byte_is_the_same_name():
    assert text(b"BT /F#31 10 Tf (made) Tj ET") == "made"
    assert pt.name(b"/A#20B") == "A B" and pt.name(b"/A#2") == "A#2"


def test_a_number_too_long_is_not_worked_out():
    assert pt.number(b"12") == 12 and pt.number(b"-1.5") == -1.5 and pt.number(b".5") == 0.5
    assert pt.number(b"9" * pt.MAX_DIGITS) == int("9" * pt.MAX_DIGITS)
    assert pt.number(b"9" * (pt.MAX_DIGITS + 1)) == 0


def test_an_image_written_among_the_steps_is_passed_over():
    content = b"BT /F1 10 Tf (before) Tj ET BI /W 1 /H 1 ID (not text) Tj \x00\xff EI BT 0 -20 Td (after) Tj ET"
    assert text(content) == "before\nafter"
    assert text(b"BT /F1 10 Tf (before) Tj ET BI ID (never ended) Tj") == "before"


def test_comments_are_not_text():
    assert text(b"% (a comment) Tj\nBT /F1 10 Tf (made) Tj % (more) Tj\n ET") == "made"


# ---- fonts


def test_a_font_s_own_table_to_unicode_is_used():
    cmap = (
        b"1 begincodespacerange <00> <FF> endcodespacerange\n"
        b"2 beginbfchar <01> <0041> <02> <00660069> endbfchar\n"
        b"2 beginbfrange <10> <12> <0061> <20> <21> [<0058> <0059>] endbfrange\n"
    )
    fonts = {b"F1": b"<</Type/Font/Subtype/TrueType/ToUnicode 30 0 R>>"}
    raw = pages([b"BT /F1 10 Tf <0102101112202130> Tj ET"], fonts=fonts)
    raw = raw.replace(b"trailer", b"30 0 obj\n" + stream(cmap) + b"\nendobj\ntrailer")
    assert pt.text_of(raw) == ("Aficabc"[:3] + "abcXY0", 1, True)


def wide(cmap, codes, below=b"<</Type/Font/Subtype/CIDFontType2/DW 1000>>"):
    fonts = {
        b"F1": b"<</Type/Font/Subtype/Type0/Encoding/Identity-H/DescendantFonts[31 0 R]"
        + (b"/ToUnicode 30 0 R>>" if cmap is not None else b">>")
    }
    raw = pages([b"BT /F1 10 Tf " + codes + b" ET"], fonts=fonts)
    more = b"31 0 obj\n" + below + b"\nendobj\n"
    if cmap is not None:
        more += b"30 0 obj\n" + stream(cmap) + b"\nendobj\n"
    return raw.replace(b"trailer", more + b"trailer")


def test_a_font_of_two_byte_codes_is_read_by_its_table():
    cmap = b"1 begincodespacerange <0000> <FFFF> endcodespacerange 1 beginbfrange <0003> <0005> <0061> endbfrange"
    assert pt.text_of(wide(cmap, b"<000300040005> Tj")) == ("abc", 1, True)
    assert pt.text_of(wide(cmap, b"<0003000400> Tj"))[0] == "ab"


def test_a_wide_font_whose_table_says_one_byte_is_read_by_one_byte():
    cmap = b"1 begincodespacerange <00> <FF> endcodespacerange 1 beginbfchar <41> <0061> endbfchar"
    assert pt.text_of(wide(cmap, b"<4141> Tj"))[0] == "aa"


def test_a_wide_font_without_a_table_shows_nothing_and_the_file_is_not_whole():
    assert pt.text_of(wide(None, b"<00030004> Tj")) == ("", 1, False)


def test_most_codes_without_a_character_is_not_whole_and_fewer_is():
    cmap = b"1 beginbfchar <0003> <0061> endbfchar"
    assert pt.text_of(wide(cmap, b"<000300030009> Tj")) == ("aa\ufffd", 1, True)
    assert pt.text_of(wide(cmap, b"<00030009> Tj")) == ("a\ufffd", 1, True)
    assert pt.text_of(wide(cmap, b"<000300090009> Tj")) == ("a\ufffd", 1, False)


def test_a_wide_font_s_widths_place_the_next_text():
    below = b"<</Type/Font/Subtype/CIDFontType2/DW 100/W[3 [900 900] 10 12 900]>>"
    cmap = b"1 beginbfrange <0000> <00FF> <0041> endbfrange"
    # codes 3 and 4 are 900 wide: two of them at size 10 end at 18
    assert pt.text_of(wide(cmap, b"<00030004> Tj 18.5 0 Td <0001> Tj", below))[0] == "DEB"
    assert pt.text_of(wide(cmap, b"<000A000C> Tj 18.5 0 Td <0001> Tj", below))[0] == "KMB"
    assert pt.text_of(wide(cmap, b"<00010001> Tj 18.5 0 Td <0001> Tj", below))[0] == "BB B"
    assert pt.text_of(wide(cmap, b"<00010001> Tj 2.5 0 Td <0001> Tj", below))[0] == "BBB"


def test_a_range_of_the_table_ends_where_it_says_and_never_leaves_unicode():
    cmap = (
        b"1 beginbfrange <0010> <0012> <0061> <0030> <0031> <DBFFDFFF> "
        b"<0040> <0041> [<0058> <0059> <005A>] endbfrange"
    )
    assert pt.text_of(wide(cmap, b"<0010001200130041> Tj"))[0] == "ac\ufffdY"
    assert pt.text_of(wide(cmap, b"<00420010> Tj"))[0] == "\ufffda"
    assert pt.text_of(wide(cmap, b"<003000310010> Tj"))[0] == "\U0010ffffa"
    assert pt.text_of(wide(cmap, b"<000F0010> Tj"))[0] == "\ufffda"


def test_a_table_entry_of_one_byte_is_that_character():
    assert pt.text_of(wide(b"1 beginbfchar <0001> <41> endbfchar", b"<0001> Tj"))[0] == "A"


def test_a_table_holds_strings_and_words_that_are_not_entries():
    cmap = b"1 beginbfchar (a <0005> <0041> name) <0001> <0061> endbfchar <0002> <0062>"
    assert pt.text_of(wide(cmap, b"<000100020005> Tj"))[0] == "a\ufffd"


def test_characters_named_by_the_font_instead():
    fonts = {
        b"F1": b"<</Type/Font/Subtype/Type1/Encoding<</Type/Encoding"
        b"/Differences[65/eacute/fi 200/uni00B5/bullet/nosuchname 300/a]>>>>"
    }
    assert (
        text(b"BT /F1 10 Tf (AB\\310\\311\\312C) Tj ET", fonts=fonts)
        == "\u00e9fi\u00b5\u2022\ufffdC"
    )


def test_the_mac_encoding_is_read_as_such_and_any_other_as_windows():
    mac = {b"F1": b"<</Type/Font/Subtype/Type1/Encoding/MacRomanEncoding>>"}
    based = {b"F1": b"<</Type/Font/Subtype/Type1/Encoding<</BaseEncoding/MacRomanEncoding>>>>"}
    assert text(b"BT /F1 10 Tf (caf\\216) Tj ET", fonts=mac) == "caf\u00e9"
    assert text(b"BT /F1 10 Tf (caf\\216) Tj ET", fonts=based) == "caf\u00e9"
    assert text(b"BT /F1 10 Tf (caf\\351 \\201) Tj ET") == "caf\u00e9"
    assert text(b"BT (no font named) Tj ET") == "no font named"


def test_a_font_of_symbols_is_read_by_its_own_encoding():
    codes = b"BT /F1 10 Tf (5 mg \\243 \\263 \\261 \\055 \\264) Tj ET"
    for named in (b"Symbol", b"ABCDEF+SymbolMT", b"Symbol,Bold"):
        for more in (b"", b"/Encoding/WinAnsiEncoding"):
            font = {b"F1": b"<</Type/Font/Subtype/Type1/BaseFont/%s%s>>" % (named, more)}
            assert text(codes, fonts=font) == "5 \u03bc\u03b3 \u2264 \u2265 \u00b1 \u2212 \u00d7"
    named = {b"F1": b"<</Subtype/Type1/BaseFont/Symbol/Encoding<</Differences[109/minus]>>>>"}
    assert text(b"BT /F1 10 Tf (m\\263) Tj ET", fonts=named) == "\u2212\u2265"
    assert set(pt._SYMBOL) >= set(range(32, 127)) | set(range(160, 224))


def test_the_codes_word_gives_a_symbol_are_that_symbol():
    cmap = b"1 beginbfchar <0001> <F0B3> <0002> <F0FF> endbfchar"
    raw = wide(cmap, b"<00010002> Tj")
    assert pt.text_of(raw)[0] == "\uf0b3\uf0ff"
    raw = raw.replace(b"/Subtype/Type0", b"/Subtype/Type0/BaseFont/AAAAAA+Symbol")
    assert pt.text_of(raw)[0] == "\u2265\ufffd"


def test_a_tick_of_a_picture_font_is_not_a_figure():
    font = {b"F1": b"<</Type/Font/Subtype/Type1/BaseFont/ZapfDingbats>>", b"F2": FONT}
    assert text(b"BT /F1 10 Tf (4 ) Tj /F2 10 Tf (5 mg) Tj ET", fonts=font) == "\ufffd 5 mg"


def test_a_font_without_an_encoding_is_read_as_its_kind_is():
    adobe = {b"F1": b"<</Type/Font/Subtype/Type1/BaseFont/Times-Roman>>"}
    assert text(b"BT /F1 10 Tf (5\\26110 \\256) Tj ET", fonts=adobe) == "5\u201310 fi"
    other = {b"F1": b"<</Type/Font/Subtype/TrueType/BaseFont/Arial>>"}
    assert text(b"BT /F1 10 Tf (5\\2611) Tj ET", fonts=other) == "5\u00b11"
    named = {b"F1": b"<</Type/Font/Subtype/Type1/Encoding/WinAnsiEncoding>>"}
    assert text(b"BT /F1 10 Tf (5\\2611) Tj ET", fonts=named) == "5\u00b11"


def test_a_figure_the_font_does_not_name_is_marked_never_left_out():
    font = {b"F1": b"<</Subtype/Type1/Encoding<</Differences[48/g17 65/.notdef]>>>>"}
    assert text(b"BT /F1 10 Tf (5A00 mg) Tj ET", fonts=font) == "5\ufffd mg"
    cmap = b"1 beginbfrange <0001> <0002> <0031> endbfrange 1 beginbfchar <0009> <0002> endbfchar"
    assert pt.text_of(wide(cmap, b"<000100090002> Tj"))[0] == "1\ufffd2"


def test_broken_widths_cost_places_and_not_the_characters():
    font = {b"F1": b"<</Type/Font/Subtype/Type1/FirstChar 65/Widths[null]/ToUnicode 30 0 R>>"}
    cmap = stream(b"1 beginbfrange <41> <42> <0035> endbfrange")
    raw = pages([b"BT /F1 10 Tf (AB) Tj ET"], fonts=font)
    raw = raw.replace(b"trailer", b"30 0 obj\n" + cmap + b"\nendobj\ntrailer")
    assert pt.text_of(raw) == ("56", 1, True)
    none = b"<</Type/Font/Subtype/CIDFontType2/DW null>>"
    assert pt.text_of(wide(b"1 beginbfchar <0001> <0035> endbfchar", b"<0001> Tj", none))[0] == "5"


def test_the_widths_of_a_font_with_a_scale_of_its_own():
    font = b"<</Subtype/Type3/FontMatrix[0.01 0 0 0.01 0 0]/FirstChar 48/Widths[%s]%s>>"
    fonts = {b"F1": font % (b"50 " * 10, b"/Encoding<</Differences[48/zero/one]>>")}
    assert text(b"BT /F1 10 Tf (1) Tj 5 0 Td (0) Tj ET", fonts=fonts) == "10"


@pytest.mark.parametrize(
    "label, shown",
    [
        ("space", " "),
        ("A", "A"),
        ("eacute", "\u00e9"),
        ("Odieresis", "\u00d6"),
        ("uni00E9", "\u00e9"),
        ("u1F600", "\U0001f600"),
        ("uniD800", ""),
        ("u110000", ""),
        ("alpha", "\u03b1"),
        ("Omega", "\u03a9"),
        ("lambda", "\u03bb"),
        ("ninesuperior", "\u2079"),
        ("twoinferior", "\u2082"),
        ("nine.sups", "\u2079"),
        ("one.numr", "\u00b9"),
        ("two.dnom", "\u2082"),
        ("nine.lf", "9"),
        ("greaterorequalslant", "\u2265"),
        ("a.sc", "a"),
        ("thorn", "\u00fe"),
        ("fi", "fi"),
        ("zacutex", ""),
        ("qacute", ""),
        ("1acute", ""),
        ("\u00e9", ""),
        ("aLPHA", ""),
        ("", ""),
    ],
)
def test_a_glyph_s_name(label, shown):
    assert pt.glyph(label) == shown


# ---- where the objects are


def test_pages_come_in_the_order_of_the_tree_not_of_the_file():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        5: b"<</Type/Page/Parent 2 0 R/Contents 6 0 R>>",
        6: stream(b"BT /F1 9 Tf (second) Tj ET"),
        3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R>>",
        4: stream(b"BT /F1 9 Tf (first) Tj ET"),
        2: b"<</Type/Pages/Kids[3 0 R 5 0 R]/Resources<</Font<</F1 9 0 R>>>>>>",
        9: FONT,
    }
    assert pt.text_of(build(objects)) == ("first\n\f\nsecond", 2, True)


def test_a_page_s_own_resources_come_before_those_above_it():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1 8 0 R>>>>>>",
        3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R/Resources<</Font<</F1 9 0 R>>>>>>",
        4: stream(b"BT /F1 9 Tf (A) Tj ET"),
        8: b"<</Type/Font/Subtype/Type1/Encoding<</Differences[65/a]>>>>",
        9: b"<</Type/Font/Subtype/Type1/Encoding<</Differences[65/b]>>>>",
    }
    assert pt.text_of(build(objects))[0] == "b"


def test_a_page_s_steps_may_lie_in_several_streams():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1 9 0 R>>>>>>",
        3: b"<</Type/Page/Parent 2 0 R/Contents[4 0 R 7 0 R 5 0 R]>>",
        4: stream(b"BT /F1 9 Tf 12 TL (ma) Tj"),
        5: stream(b"T* (de) Tj ET"),
        9: FONT,
    }
    assert pt.text_of(build(objects))[0] == "ma\nde"


def test_objects_kept_packed_inside_another_are_found():
    inner = [
        (2, b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1 9 0 R>>>>>>"),
        (3, b"<</Type/Page/Parent 2 0 R/Contents 4 0 R>>"),
        (9, FONT),
    ]
    head, body = b"", b""
    for num, data in inner:
        head += b"%d %d " % (num, len(body))
        body += data + b" "
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        4: stream(b"BT /F1 9 Tf (packed away) Tj ET"),
        7: stream(head + body, b"/Type/ObjStm/N 3/First %d" % len(head)),
    }
    assert pt.text_of(build(objects)) == ("packed away", 1, True)
    again = dict(objects)
    again[7] = stream(head + body, b"/Type/Other/Note(/ObjStm)/N 3/First %d" % len(head))
    assert pt.text_of(build(again))[0] == ""
    outside = dict(objects)
    outside[7] = stream(
        b"2 999999 " + head[4:] + body, b"/Type/ObjStm/N 3/First %d" % (len(head) + 5)
    )
    # the tree's top node lies outside the packed bytes: not known, so the page is found alone
    assert pt.text_of(build(outside)) == ("packed away", 1, False)


def test_the_newer_of_an_object_written_whole_and_one_kept_packed_is_the_one():
    head, body = b"10 0 ", b"<</Type/Font/Subtype/Type1/Encoding<</Differences[65/b]>>>>"
    raw = pages([b"BT /F1 9 Tf (A) Tj ET"])
    packed = b"40 0 obj\n" + stream(head + body, b"/Type/ObjStm/N 1/First 5") + b"\nendobj\n"
    # a later save of a file is added at its end
    assert pt.text_of(raw.replace(b"trailer", packed + b"trailer"))[0] == "b"
    assert pt.text_of(raw.replace(b"10 0 obj", packed + b"10 0 obj"))[0] == "A"
    alone = raw.replace(b"10 0 obj", b"41 0 obj").replace(b"trailer", packed + b"trailer")
    assert pt.text_of(alone)[0] == "b"


def test_the_last_object_of_a_number_is_the_one():
    raw = pages([b"BT /F1 9 Tf (made) Tj ET"])
    newer = b"11 0 obj\n<</Type/Page/Parent 2 0 R/Contents 50 0 R>>\nendobj\n50 0 obj\n"
    newer += stream(b"BT /F1 9 Tf (newer) Tj ET") + b"\nendobj\n"
    assert pt.text_of(raw.replace(b"trailer", newer + b"trailer"))[0] == "newer"


def test_a_file_cut_short_gives_its_pages_in_file_order_and_is_not_whole():
    raw = pages([b"BT /F1 9 Tf (first) Tj ET", b"BT /F1 9 Tf (second) Tj ET"], trailer=False)
    cut = raw[: raw.rindex(b"2 0 obj")]  # the tree's top node is gone with the end of the file
    assert pt.text_of(cut) == ("first\n\f\nsecond", 2, False)


def test_a_cut_file_s_pages_kept_packed_are_found_too():
    inner = [
        (3, b"<</Type/Page/Contents 4 0 R/Resources<</Font<</F1 9 0 R>>>>>>"),
        (5, b"<</Type/Pages>>"),
        (6, b"<</Type/Page/Contents 8 0 R/Resources<</Font<</F1 9 0 R>>>>>>"),
    ]
    head, body = b"", b""
    for num, data in inner:
        head += b"%d %d " % (num, len(body))
        body += data + b" "
    objects = {
        4: stream(b"BT /F1 9 Tf (packed one) Tj ET"),
        8: stream(b"BT /F1 9 Tf (packed two) Tj ET"),
        9: FONT,
        7: stream(head + body, b"/Type/ObjStm/N 3/First %d" % len(head)),
        12: b"<</Type/Page/Contents 4 0 R/Resources<</Font<</F1 9 0 R>>>>>>",
    }
    assert pt.text_of(build(objects, trailer=False)) == (
        "packed one\n\f\npacked one\n\f\npacked two",
        3,
        False,
    )


def test_a_stream_cut_off_by_the_end_of_the_file_is_read_as_far_as_it_goes():
    raw = pages([b"BT /F1 9 Tf (made-up words) Tj ET " * 50], trailer=False)
    cut = raw[: raw.rindex(b"endstream") - 12]
    found, count, whole = pt.text_of(cut[: cut.rindex(b"2 0 obj")] + cut[cut.rindex(b"endobj") :])
    assert found.startswith("made-up words") and count == 1 and not whole


def test_a_stream_s_length_is_believed_only_where_the_stream_ends_there():
    content = zlib.compress(b"BT /F1 9 Tf (made) Tj ET")
    for claimed in (len(content), 3, 99999, -1, 10**30, -(10**30)):
        body = b"<</Length %d/Filter/FlateDecode>>stream\r\n%s\r\nendstream" % (claimed, content)
        raw = pages([b""]).replace(stream(b""), body)
        assert pt.text_of(raw)[0] == "made", claimed
    inside = b"BT /F1 9 Tf (the word endstream inside) Tj ET"
    body = b"<</Length %d>>stream\n%s\nendstream" % (len(inside), inside)
    assert pt.text_of(pages([b""]).replace(stream(b""), body))[0] == "the word endstream inside"


def test_a_reference_names_an_object_of_the_file():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids 20 0 R/Resources<</Font<</F1 9 0 R>>>>>>",
        3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R>>",
        4: stream(b"BT /F1 9 Tf (made) Tj ET"),
        9: FONT,
        20: b"[3 0 R]",
    }
    assert pt.text_of(build(objects))[0] == "made"
    doc = pt._Document(b"1 0 obj [2 0 R] endobj 2 0 obj 7 endobj", lambda: None)
    assert doc.get(pt.Ref(2)) == 7 and doc.get(pt.Ref(3)) is None and doc.get(5) == 5
    assert isinstance(doc.get(pt.Ref(1))[0], pt.Ref)


# ---- what is never read


def test_a_locked_file_is_not_opened():
    raw = pages([b"BT /F1 9 Tf (made) Tj ET"], extra=b"/Encrypt 99 0 R")
    with pytest.raises(pt.Locked):
        pt.text_of(raw)
    assert pt.text_of(raw.replace(b"/Encrypt 99", b"/Encrypted 99"))[0] == "made"


def test_a_form_or_a_table_to_unicode_that_cannot_be_unpacked_is_said():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[3 0 R]>>",
        3: b"<</Type/Page/Contents 4 0 R/Resources<</Font<</F1 9 0 R>>/XObject<</X 5 0 R>>>>>>",
        4: stream(b"BT /F1 9 Tf (made) Tj ET /X Do"),
        9: FONT,
    }
    for kind in (b"LZWDecode", b"FlateDecode"):  # packed another way; bytes that do not unpack
        objects[5] = b"<</Subtype/Form/Filter/%s>>stream\nno such bytes\nendstream" % kind
        assert pt.text_of(build(objects)) == ("made", 1, False)
    objects[4], objects[5] = stream(b"BT /F1 9 Tf (made) Tj ET"), objects[5]
    assert pt.text_of(build(objects)) == ("made", 1, True)
    objects[9] = FONT[:-2] + b"/ToUnicode 5 0 R>>"
    assert pt.text_of(build(objects)) == ("made", 1, False)


def test_a_part_that_is_missing_or_ends_too_early_is_said():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[3 0 R]>>",
        3: b"<</Type/Page/Contents[4 0 R 99 0 R]/Resources<</Font<</F1 9 0 R>>>>>>",
        4: stream(b"BT /F1 9 Tf (made) Tj ET"),
        9: FONT,
    }
    assert pt.text_of(build(objects)) == ("made", 1, False)
    objects[3] = objects[3].replace(b" 99 0 R", b"")
    assert pt.text_of(build(objects)) == ("made", 1, True)
    body = zlib.compress(b"BT /F1 9 Tf (made) Tj " + bytes(range(40, 200)) + b" (up) Tj ET")
    objects[4] = b"<</Filter/FlateDecode>>stream\n" + body[:60] + b"\nendstream"
    assert pt.text_of(build(objects)) == ("made", 1, False)
    empty = {1: objects[1], 2: objects[2], 3: b"<</Type/Page>>"}
    assert pt.text_of(build(empty)) == ("", 1, True)


def test_a_stream_kept_in_another_file_is_never_opened(tmp_path):
    other = tmp_path / "other.txt"
    other.write_bytes(b"BT /F1 9 Tf (from another file) Tj ET")
    outside = b"<</Length 0/F (%s)>>stream\n\nendstream" % str(other).encode()
    raw = pages([b""]).replace(stream(b""), outside)
    assert pt.text_of(raw) == ("", 1, False)
    inline = b"<</Length 30/F (x)>>stream\nBT /F1 9 Tf (its own bytes) Tj ET\nendstream"
    assert pt.text_of(pages([b""]).replace(stream(b""), inline))[0] == ""


def test_scripts_actions_links_and_attachments_are_never_looked_at(tmp_path):
    seen = tmp_path / "seen"
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R/OpenAction 20 0 R/AA<</WC 20 0 R>>"
        b"/Names<</JavaScript<</Names[(a) 20 0 R]>>/EmbeddedFiles<</Names[(b) 22 0 R]>>>>"
        b"/AcroForm<</Fields[23 0 R]>>>>",
        2: b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1 9 0 R>>>>>>",
        3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R/Annots[21 0 R]/AA<</O 20 0 R>>>>",
        4: stream(b"BT /F1 9 Tf (only the page) Tj ET"),
        9: FONT,
        20: b"<</S/JavaScript/JS (app.launchURL\\('https://example.com/hidden'\\))>>",
        21: b"<</Type/Annot/Subtype/Link/A<</S/URI/URI (https://example.com/link)>>"
        b"/Contents (a hidden comment)>>",
        22: b"<</Type/Filespec/F (%s)/EF<</F 24 0 R>>>>" % str(seen).encode(),
        23: b"<</FT/Tx/T (field)/V (a hidden value)/A<</S/Launch/F (%s)>>>>" % str(seen).encode(),
        24: stream(b"an attached file"),
    }
    asked = []

    class Watching(pt._Document):
        def one(self, num):
            asked.append(num)
            return super().one(num)

    real, pt._Document = pt._Document, Watching
    try:
        assert pt.text_of(build(objects)) == ("only the page", 1, True)
    finally:
        pt._Document = real
    assert not set(asked) & {20, 21, 22, 23, 24} and not seen.exists()


@pytest.mark.parametrize(
    "extra",
    [
        b"/Filter/LZWDecode",
        b"/Filter[/ASCIIHexDecode]",
        b"/Filter[/ASCII85Decode/FlateDecode]",
        b"/Filter/FlateDecode/DecodeParms<</Predictor 12/Columns 4>>",
        b"/Filter[/FlateDecode]/DecodeParms[<</Predictor 2>>]",
    ],
)
def test_a_part_packed_another_way_is_passed_over_and_the_file_is_not_whole(extra):
    body = zlib.compress(b"BT /F1 9 Tf (made) Tj ET")
    packed = b"<</Length %d%s>>stream\n%s\nendstream" % (len(body), extra, body)
    raw = pages([b"", b"BT /F1 9 Tf (the next page) Tj ET"]).replace(stream(b""), packed, 1)
    assert pt.text_of(raw) == ("\n\f\nthe next page", 2, False)


@pytest.mark.parametrize(
    "extra",
    [
        b"/Filter/Fl",
        b"/Filter[/FlateDecode]",
        b"/Filter/FlateDecode/DecodeParms<</Predictor 1>>",
        b"/Filter[/FlateDecode]/DecodeParms[null]",
        b"/Filter 60 0 R/DecodeParms 61 0 R",
        b"/Filter[/FlateDecode/FlateDecode]/DecodeParms[<</Predictor 1>>]",
    ],
)
def test_the_one_packing_that_is_undone_in_its_spellings(extra):
    body = zlib.compress(b"BT /F1 9 Tf (made) Tj ET")
    if extra.count(b"FlateDecode") == 2:
        body = zlib.compress(body)
    packed = b"<</Length %d%s>>stream\n%s\nendstream" % (len(body), extra, body)
    more = b"60 0 obj /FlateDecode endobj 61 0 obj <</Predictor 1>> endobj trailer"
    raw = pages([b""]).replace(stream(b""), packed).replace(b"trailer", more)
    assert pt.text_of(raw) == ("made", 1, True)


def test_bytes_that_do_not_unpack_cost_their_page_and_the_file_is_not_whole():
    broken = b"<</Length 9/Filter/FlateDecode>>stream\nnot zlib!\nendstream"
    raw = pages([b"", b"BT /F1 9 Tf (the next page) Tj ET"]).replace(stream(b""), broken, 1)
    assert pt.text_of(raw) == ("\n\f\nthe next page", 2, False)


# ---- bounds


def test_one_part_unpacks_to_its_cap_and_no_further(monkeypatch):
    monkeypatch.setattr(pt, "MAX_STREAM", 4000)
    line = b"BT /F1 9 Tf (made) Tj ET\n"
    found, _count, whole = pt.text_of(pages([line * 1000]))
    assert not whole and 0 < found.count("made") <= 4000 // len(line)
    doc = pt._Document(b"", lambda: None)
    assert len(doc.inflate(zlib.compress(b"x" * 100000))) == 4000 and not doc.whole
    doc = pt._Document(b"", lambda: None)
    assert len(doc.inflate(zlib.compress(b"x" * 4000))) == 4000 and doc.whole
    found, _count, whole = pt.text_of(
        pages([b" " * 3990 + b"BT (plain) Tj ET" + b" " * 9], pack=False)
    )
    assert (found, whole) == ("", False)


def test_all_parts_together_unpack_to_the_run_s_cap_and_no_further(monkeypatch):
    # five parts of 1,000 bytes, and 762 bytes of the objects that name them (#643)
    monkeypatch.setattr(pt, "MAX_INFLATED", 3000)
    content = b" " * 976 + b"BT /F1 9 Tf (made) Tj ET"
    found, count, whole = pt.text_of(pages([content] * 5))
    assert (found.count("made"), count, whole) == (2, 5, False)
    monkeypatch.setattr(pt, "MAX_INFLATED", 5761)
    assert pt.text_of(pages([content] * 5))[2] is False
    monkeypatch.setattr(pt, "MAX_INFLATED", 5762)
    assert pt.text_of(pages([content] * 5))[::2] == ("made\n\f\n" * 4 + "made", True)
    monkeypatch.setattr(pt, "MAX_INFLATED", 2500)
    doc = pt._Document(b"", lambda: None)
    assert len(doc.inflate(zlib.compress(b"x" * 2500))) == 2500 and doc.whole
    assert doc.inflate(zlib.compress(b"x")) == b"" and not doc.whole


def test_a_small_file_that_unpacks_to_very_much_is_cut_not_held():
    bomb = zlib.compress(b"(made) Tj " * (40 * 1024 * 1024 // 10), 9)
    assert len(bomb) < 512 * 1024
    packed = b"<</Length %d/Filter/FlateDecode>>stream\n%s\nendstream" % (len(bomb), bomb)
    raw = pages([b""] * 8).replace(stream(b""), packed)
    started = time.monotonic()
    doc = pt._Document(raw, lambda: None)
    sizes = [len(doc.contents(node)) for node in doc.pages()]
    full = pt.MAX_INFLATED // pt.MAX_STREAM  # the last of them less the objects' own bytes
    assert sizes[: full - 1] == [pt.MAX_STREAM] * (full - 1) and sizes[full:] == [0] * (8 - full)
    assert pt.MAX_STREAM - 2000 < sizes[full - 1] < pt.MAX_STREAM
    assert doc.inflated == pt.MAX_INFLATED
    assert not doc.whole and time.monotonic() - started < SECONDS


def test_several_streams_of_one_page_stay_within_one_part_s_cap(monkeypatch):
    monkeypatch.setattr(pt, "MAX_STREAM", 60)
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1 9 0 R>>>>>>",
        3: b"<</Type/Page/Parent 2 0 R/Contents[4 0 R 5 0 R 6 0 R]>>",
        4: stream(b"BT /F1 9 Tf (one) Tj ET" + b" " * 6),
        5: stream(b"BT /F1 9 Tf (two) Tj ET" + b" " * 7),
        6: stream(b"BT /F1 9 Tf (three) Tj ET"),
        9: FONT,
    }
    assert pt.text_of(build(objects)) == ("one two", 1, False)
    objects[5] = stream(b"BT /F1 9 Tf (two) Tj ET" + b" " * 6)
    objects[6] = stream(b"")
    assert pt.text_of(build(objects))[2] is True


def test_the_text_is_cut_at_its_cap(monkeypatch):
    monkeypatch.setattr(pt, "MAX_TEXT", 50)
    found, count, whole = pt.text_of(pages([b"BT /F1 9 Tf (made-up) Tj ET " * 40] * 3))
    assert len(found) <= 50 and count == 3 and not whole and found.count("\f") == 0
    monkeypatch.setattr(pt, "MAX_TEXT", 7)
    assert pt.text_of(pages([b"BT /F1 9 Tf (made-u) Tj ET"])) == ("made-u", 1, True)
    assert pt.text_of(pages([b"BT /F1 9 Tf (made-up) Tj ET"])) == ("made-up", 1, False)
    two = pt.text_of(pages([b"BT /F1 9 Tf (made-u) Tj ET", b"BT /F1 9 Tf (x) Tj ET"]))
    assert two == ("made-u\n", 2, False)


def test_at_most_so_many_pages(monkeypatch):
    monkeypatch.setattr(pt, "MAX_PAGES", 3)
    assert pt.text_of(pages([b"BT /F1 9 Tf (p) Tj ET"] * 3))[1:] == (3, True)
    assert pt.text_of(pages([b"BT /F1 9 Tf (p) Tj ET"] * 4))[1:] == (3, False)
    assert pt.text_of(pages([b"BT /F1 9 Tf (p) Tj ET"] * 5, trailer=False))[1:] == (3, False)


def test_at_most_so_many_objects(monkeypatch):
    raw = pages([b"BT /F1 9 Tf (made) Tj ET"])
    monkeypatch.setattr(pt, "MAX_OBJECTS", 5)
    assert pt.text_of(raw) == ("made", 1, True)
    assert pt._Document(raw + b"99 0 obj 7 endobj", lambda: None).whole is False
    monkeypatch.setattr(pt, "MAX_OBJECTS", 4)
    assert pt.text_of(raw)[2] is False


def test_objects_kept_packed_count_among_the_objects(monkeypatch):
    head, body = b"", b""
    for num in range(20, 30):
        head += b"%d %d " % (num, len(body))
        body += b"7 "
    raw = build({7: stream(head + body, b"/Type/ObjStm/N 10/First %d" % len(head))})
    monkeypatch.setattr(pt, "MAX_OBJECTS", 11)
    doc = pt._Document(raw, lambda: None)
    assert len(doc.packed) == 10 and doc.whole
    monkeypatch.setattr(pt, "MAX_OBJECTS", 6)
    doc = pt._Document(raw, lambda: None)
    assert len(doc.packed) == 5 and not doc.whole
    monkeypatch.setattr(pt, "MAX_OBJECTS", 200000)
    lying = build({7: stream(head + body, b"/Type/ObjStm/N 999999999/First %d" % len(head))})
    assert len(pt._Document(lying, lambda: None).packed) == 11  # with the sevens after them


def test_an_object_holds_at_most_so_many_values_and_is_nested_only_so_deep(monkeypatch):
    assert pt.parse(b"[" * pt.MAX_DEPTH + b"]" * pt.MAX_DEPTH, 0)[2] == pt.MAX_DEPTH
    with pytest.raises(pt.Malformed):
        pt.parse(b"[" * (pt.MAX_DEPTH + 1) + b"]" * (pt.MAX_DEPTH + 1), 0)
    monkeypatch.setattr(pt, "MAX_ITEMS", 5)
    assert pt.parse(b"[1 2 3 4 5]", 0)[0] == [1, 2, 3, 4, 5]
    with pytest.raises(pt.Malformed):
        pt.parse(b"[1 2 3 4 5 6]", 0)
    with pytest.raises(pt.Malformed):
        pt.parse(b"[[1 2] [3 4] [5]]", 0)


@pytest.mark.parametrize(
    "written, value",
    [
        (b"<</A 1/B[2 3.5 (s) <41> /N true false null]>>", None),
        (b"[1 0 R 2 3 R]", None),
        (b"% a comment\n 7", 7),
        (b"true", True),
        (b"null", None),
        (b"<</A 1 /B>>", {"A": 1}),
        (b"<<1 2 /A 3 4>>", {"A": 3}),
        (b"[R 1 R 1.5 0 R]", [None, 1, None, 1.5, 0, None]),
    ],
)
def test_an_object_as_it_is_written(written, value):
    found = pt.parse(written, 0)[0]
    if written.startswith(b"<</A 1/B["):
        assert found == {"A": 1, "B": [2, 3.5, b"s", b"A", "N", True, False, None]}
        assert isinstance(found["B"][4], pt.Name)
    elif written.startswith(b"[1 0 R"):
        assert [ref.num for ref in found] == [1, 2]
    else:
        assert found == value


@pytest.mark.parametrize(
    "written", [b"", b"   ", b"]", b"[1 2>>", b"<<1 2]", b"endobj", b"R", b"}"]
)
def test_what_is_no_object_is_refused(written):
    with pytest.raises(pt.Malformed):
        pt.parse(written, 0)


def test_values_before_a_step_are_dropped_past_their_cap(monkeypatch):
    monkeypatch.setattr(pt, "MAX_OPERANDS", 6)
    assert text(b"BT /F1 9 Tf [(a) (b) (c) (d)] TJ ET") == "abcd"
    assert text(b"BT /F1 9 Tf [(a) (b) (c) (d) (e)] TJ (next) Tj ET") == "next"
    assert text(b"BT /F1 9 Tf 1 2 3 4 5 6 7 8 [ 9 (a) ] TJ (next) Tj ET") == "next"


def test_a_form_placed_on_a_page_is_read_and_one_inside_another_only_so_deep():
    def nest(depth):
        objects = {
            1: b"<</Type/Catalog/Pages 2 0 R>>",
            2: b"<</Type/Pages/Kids[3 0 R]>>",
            3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R"
            b"/Resources<</Font<</F1 9 0 R>>/XObject<</X0 100 0 R/Im 8 0 R>>>>>>",
            4: stream(b"BT /F1 9 Tf (page) Tj ET /Im Do /X0 Do /None Do"),
            8: stream(b"BT /F1 9 Tf (an image) Tj ET", b"/Type/XObject/Subtype/Image"),
            9: FONT,
        }
        for level in range(depth):
            inner = b"BT /F1 9 Tf 0 -%d Td (level %d) Tj ET /X1 Do" % (20 * level + 20, level)
            extra = (
                b"/Type/XObject/Subtype/Form/Resources<</Font<</F1 9 0 R>>/XObject<</X1 %d 0 R>>>>"
            )
            objects[100 + level] = stream(inner, extra % (101 + level))
        return build(objects)

    assert pt.text_of(nest(2)) == ("page\nlevel 0\nlevel 1", 1, True)
    found, _count, whole = pt.text_of(nest(pt.MAX_FORMS))
    assert whole and found.endswith("level %d" % (pt.MAX_FORMS - 1))
    found, _count, whole = pt.text_of(nest(pt.MAX_FORMS + 1))
    assert not whole and found.endswith("level %d" % (pt.MAX_FORMS - 1))


def test_a_form_without_resources_uses_the_page_s_and_leaves_the_page_s_place_alone():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[3 0 R]>>",
        3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R"
        b"/Resources<</Font<</F1 9 0 R>>/XObject<</X0 5 0 R>>>>>>",
        4: stream(b"BT /F1 9 Tf (one) Tj ET /X0 Do BT /F1 9 Tf 0 -12 Td (three) Tj ET"),
        5: stream(b"1 0 0 1 0 -500 cm BT /F1 9 Tf (two) Tj ET", b"/Subtype/Form"),
        9: FONT,
    }
    assert pt.text_of(build(objects))[0] == "one\ntwo\nthree"
    objects[4] = stream(b"/X0 Do BT /F1 9 Tf 0 -500 Td (same line) Tj ET")
    assert pt.text_of(build(objects))[0] == "two same line"


def test_a_form_that_places_itself_ends():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[3 0 R]>>",
        3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R/Resources<</Font<</F1 9 0 R>>/XObject<</X 5 0 R>>>>>>",
        4: stream(b"/X Do"),
        5: stream(b"BT /F1 9 Tf (again) Tj ET 1 0 0 1 0 -9 cm /X Do", b"/Subtype/Form"),
        9: FONT,
    }
    found, _count, whole = pt.text_of(build(objects))
    assert found.split() == ["again"] * pt.MAX_FORMS and not whole


def test_the_entries_kept_for_fonts_have_a_budget(monkeypatch):
    cmap = b"3 beginbfchar <0001> <0061> <0002> <0062> <0003> <0063> endbfchar"
    monkeypatch.setattr(pt, "MAX_CODES", 3)
    assert pt.text_of(wide(cmap, b"<000100020003> Tj")) == ("abc", 1, True)
    monkeypatch.setattr(pt, "MAX_CODES", 2)
    assert pt.text_of(wide(cmap, b"<000100020003> Tj")) == ("ab\ufffd", 1, False)
    ranges = (
        b"3 beginbfrange <0001> <0001> <0061> <0002> <0002> <0062> <0003> <0003> <0063> endbfrange"
    )
    assert pt.text_of(wide(ranges, b"<000100020003> Tj")) == ("ab\ufffd", 1, False)
    listed = b"1 beginbfrange <0001> <0003> [<0061> <0062> <0063>] endbfrange"
    assert pt.text_of(wide(listed, b"<000100020003> Tj")) == ("", 1, False)
    long_list = b"1 beginbfrange <0001> <0002> [<0061> <0062> <0063> <0064>] endbfrange"
    assert pt.text_of(wide(long_list, b"<00010002> Tj")) == ("ab", 1, True)


def test_widths_and_named_characters_count_in_that_budget_too(monkeypatch):
    monkeypatch.setattr(pt, "MAX_CODES", 300)
    simple = {b"F1": b"<</Type/Font/Subtype/Type1/FirstChar 97/Widths[%s]>>" % (b"900 " * 301)}
    assert pt.text_of(pages([b"BT /F1 10 Tf (ab) Tj 18.5 0 Td (c) Tj ET"], fonts=simple)) == (
        "ab c",
        1,
        False,
    )
    named = {b"F1": b"<</Type/Font/Subtype/Type1/Encoding<</Differences[65/b]>>>>"}
    assert pt.text_of(pages([b"BT /F1 10 Tf (A) Tj ET"], fonts=named)) == ("b", 1, True)
    monkeypatch.setattr(pt, "MAX_CODES", 255)
    assert pt.text_of(pages([b"BT /F1 10 Tf (A) Tj ET"], fonts=named)) == ("A", 1, False)
    below = b"<</Type/Font/Subtype/CIDFontType2/DW 100/W[1 [%s]]>>" % (b"900 " * 256)
    cmap = b"1 beginbfrange <0000> <00FF> <0041> endbfrange"
    assert pt.text_of(wide(cmap, b"<00010001> Tj 18.5 0 Td <0001> Tj", below)) == ("BB B", 1, False)
    below = b"<</Type/Font/Subtype/CIDFontType2/DW 100/W[1 60000 900]>>"
    assert pt.text_of(wide(cmap, b"<00010001> Tj 18.5 0 Td <0001> Tj", below)) == ("BB B", 1, False)
    monkeypatch.setattr(pt, "MAX_CODES", 257)
    doc_text = pt.text_of(
        wide(cmap, b"<00010001> Tj 18.5 0 Td <0001> Tj 0 -20 Td <0200> Tj", below)
    )
    assert doc_text == ("BBB\n\ufffd", 1, True)


def test_what_is_kept_of_objects_and_fonts_has_a_bound(monkeypatch):
    raw = pages([b"BT /F1 9 Tf (a) Tj /F2 9 Tf (b) Tj /F3 9 Tf (c) Tj /F1 9 Tf (d) Tj ET"],
                fonts={b"F1": FONT, b"F2": FONT, b"F3": FONT})  # fmt: skip
    monkeypatch.setattr(pt, "MAX_FONTS", 2)
    monkeypatch.setattr(pt, "MAX_CACHED", 30)
    kept, made = [], []

    class Watching(pt._Document):
        def one(self, num):
            made.append(self)
            value = super().one(num)
            kept.append((len(self.cache), self.cached, len(self.fonts)))
            return value

    real, pt._Document = pt._Document, Watching
    try:
        assert pt.text_of(raw)[0] == "abcd"
    finally:
        pt._Document = real
    assert max(k[1] for k in kept) <= 30 and len(made[0].fonts) == 2
    assert min(k[0] for k in kept[3:]) == 1 and max(k[0] for k in kept) > 1


def test_an_object_read_once_is_kept():
    doc = pt._Document(b"1 0 obj [1 2 3] endobj", lambda: None)
    assert doc.get(pt.Ref(1)) is doc.get(pt.Ref(1)) and doc.cached == 4


def test_a_font_read_once_is_kept():
    raw = pages([b""])
    doc = pt._Document(raw, lambda: None)
    resources = doc.resources(doc.pages()[0])
    assert doc.font(resources, "F1") is doc.font(resources, "F1")
    assert doc.font(resources, "F9") is not doc.font(resources, "F1")


# ---- a file that breaks its own rules


HOSTILE = [
    b"<</Type/Pages/Kids 7>>",
    b"<</Type/Pages/Kids[2 0 R 2 0 R 7 (x) null]>>",
    b"<</Type/Pages/Kids[3 0 R]/Resources 7>>",
    b"7",
    b"[",
    b"<</Type/Pages/Kids[3 0 R]/Resources<</Font 7>>>>",
    b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1 7>>>>>>",
    b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1<</Subtype/Type0>>>>>>>>",
    b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1<</Subtype/Type0/DescendantFonts[<</W[1 (x)]>>]>>>>>>>>",
    b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1<</Subtype/Type0/DescendantFonts[<</W[1 2]/DW (x)>>]>>>>>>>>",
    b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1<</Widths[(x)]/FirstChar (y)>>>>>>>>",
    b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1<</Encoding<</Differences[/a (x) 9999 /b -5 /c]>>>>>>>>>>",
    b"<</Type/Pages/Kids[3 0 R]/Resources<</Font<</F1<</ToUnicode 4 0 R>>>>>>>>",
    b"<</Type/Pages/Kids[3 0 R]/Resources<</XObject 7>>>>",
]


@pytest.mark.parametrize("top", HOSTILE)
def test_a_broken_tree_or_font_is_no_fault(top):
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: top,
        3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R>>",
        4: stream(b"BT /F1 9 Tf (made) Tj [(up) (x) /N [1]] TJ /X Do ET"),
    }
    found, count, _whole = pt.text_of(build(objects))
    assert found in ("", "madeupx", "made upx", "made") and count <= 1


@pytest.mark.parametrize(
    "steps",
    [
        b"Tj TJ Td TD Tm Tf Tc Tw Tz TL cm Do ' \"",
        b"(x) Td /N Tm (a) (b) Tf [1] Tc /N Tw (x) Tz [] TL (a) (b) (c) (d) (e) (f) cm 7 Do",
        b"/F1 (size) Tf (x) Tj",
        b"7 TJ [7 [8] /N] TJ << /A 1 >> Tj ] ] >> Tj",
        b"1 2 3 4 5 (f) Tm (a) 2 3 4 5 6 cm",
    ],
)
def test_steps_with_the_wrong_values_cost_only_themselves(steps):
    assert text(steps + b" BT /F1 9 Tf 0 -50 Td (still read) Tj ET").endswith("still read")


def test_a_broken_page_costs_that_page_and_the_file_is_not_whole(monkeypatch):
    raw = pages([b"BT /F1 9 Tf (one) Tj ET", b"BT /F1 9 Tf (two) Tj ET"])
    real = pt._Page.run

    def run(self, data, resources, depth=0):
        if b"one" in data:
            raise ValueError("a made-up fault")
        return real(self, data, resources, depth)

    monkeypatch.setattr(pt._Page, "run", run)
    assert pt.text_of(raw) == ("\n\f\ntwo", 2, False)


def test_a_tree_that_names_itself_ends():
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[2 0 R 3 0 R 3 0 R]/Parent 2 0 R>>",
        3: b"<</Type/Page/Parent 3 0 R/Contents 4 0 R>>",
        4: stream(b"BT (made) Tj ET"),
    }
    assert pt.text_of(build(objects)) == ("made", 1, True)


def test_the_last_root_named_is_the_root():
    raw = pages([b"BT /F1 9 Tf (made) Tj ET"], extra=b"/Info 9 0 R")
    assert pt.text_of(b"%PDF-1.7\ntrailer <</Root 99 0 R>>\n" + raw[9:]) == ("made", 1, True)
    assert pt.text_of(raw.replace(b"/Root 1 0 R", b"/Root\n1\n0\nR"))[0] == "made"


# ---- time


def test_the_caller_s_clock_is_asked_at_every_part_and_among_the_steps():
    class Late(Exception):
        pass

    def late():
        raise Late()

    raw = pages([b"BT /F1 9 Tf (made) Tj ET"])
    with pytest.raises(Late):
        pt.text_of(raw, late)
    calls = []
    pt.text_of(pages([b"q Q " * (pt.TICK * 3)]), lambda: calls.append(1))
    parts = len(calls)
    calls.clear()
    pt.text_of(pages([b"q Q "]), lambda: calls.append(1))
    assert parts - len(calls) == 6

    doc = pt._Document(raw, lambda: None)
    page = doc.pages()[0]
    doc.tick = late
    with pytest.raises(Late):
        doc.contents(page)
    with pytest.raises(Late):
        doc.one(9999 if 9999 in doc.where else 10)
    doc.cache.clear()
    with pytest.raises(Late):
        doc.one(1)


CAP = 3 * 1024 * 1024


@pytest.mark.parametrize(
    "fill",
    [
        b"(",
        b"<",
        b"<<",
        b"[",
        b"1 0 obj ",
        b"1 0 obj<<>>stream\n",
        b"9",
        b"/",
        b"%",
        b"\\",
        b" ",
        b"/ObjStm ",
        b"/Type/Page ",
        b"/Root 1 0 ",
        b"1 0 obj [2 0 R] endobj 2 0 obj [1 0 R] endobj ",
        b"<a",
        b"BI ID ",
    ],
)
def test_a_cap_sized_file_of_one_thing_is_read_in_seconds(fill):
    raw = b"%PDF-1.7\n" + fill * (CAP // len(fill))
    started = time.monotonic()
    found, _count, _whole = pt.text_of(raw)
    assert found == "" and time.monotonic() - started < SECONDS
    started = time.monotonic()
    packed = pages([fill * (CAP // len(fill))])
    pt.text_of(packed)
    assert time.monotonic() - started < SECONDS


def test_a_cap_sized_table_of_a_font_is_read_in_seconds():
    cmap = b"1 beginbfrange " + b"<0000> <FFFF> <0041> " * (CAP // 21) + b"endbfrange"
    started = time.monotonic()
    found, _count, whole = pt.text_of(wide(cmap, b"<0001> Tj " * 20000))
    assert found == "B" * 20000 and whole and time.monotonic() - started < SECONDS


# ---- more of the same, each for one condition


def test_a_nul_inside_a_hex_string_is_passed_over():
    assert text(b"BT /F1 10 Tf <6D61\x006465> Tj (still read) Tj ET") == "madestill read"


def test_an_escape_at_the_very_end_and_a_line_broken_in_a_string():
    assert pt.literal(b"\\7", 0) == (b"\x07", 2)
    assert pt.literal(b"a\\\r\nb)", 0) == (b"ab", 6)
    assert pt.literal(b"a\\\rb)", 0) == (b"ab", 5)
    assert pt.literal(b"a\\\nb)", 0) == (b"ab", 5)


def test_one_number_before_an_r_is_no_reference():
    assert pt.parse(b"[1 R]", 0)[0] == [1, None]


def test_a_range_of_a_table_without_characters_costs_only_its_codes():
    cmap = b"1 beginbfrange <0010> <0011> <> endbfrange 1 beginbfchar <0001> <0061> endbfchar"
    assert pt.text_of(wide(cmap, b"<000100100001> Tj")) == ("a\ufffda", 1, True)


def test_the_ranges_of_a_table_come_in_any_order():
    cmap = b"2 beginbfrange <0030> <0031> <0041> <0010> <0011> <0061> endbfrange"
    assert pt.text_of(wide(cmap, b"<001000310011> Tj"))[0] == "aBb"


def test_a_simple_font_s_codes_are_one_byte_whatever_its_table_says():
    cmap = b"1 begincodespacerange <0000> <FFFF> endcodespacerange 1 beginbfchar <0041> <0061> endbfchar"
    fonts = {b"F1": b"<</Type/Font/Subtype/TrueType/ToUnicode 30 0 R>>"}
    raw = pages([b"BT /F1 10 Tf (AA) Tj ET"], fonts=fonts)
    raw = raw.replace(b"trailer", b"30 0 obj\n" + stream(cmap) + b"\nendobj\ntrailer")
    assert pt.text_of(raw)[0] == "aa"


def test_the_clock_is_asked_at_a_stream():
    class Late(Exception):
        pass

    def late():
        raise Late()

    doc = pt._Document(b"4 0 obj\n" + stream(b"made-up") + b"\nendobj\n", late)
    with pytest.raises(Late):
        doc.stream(pt.Ref(4))


def test_in_a_cut_file_only_a_page_object_is_a_page_and_only_once():
    objects = {
        3: b"<</Type/Page/Note(/Type/Page)/Contents 4 0 R/Resources<</Font<</F1 9 0 R>>>>>>",
        4: stream(b"BT /F1 9 Tf (once) Tj ET"),
        5: b"<</Type/Annot/T(/Type /Page)/Contents 4 0 R/Resources<</Font<</F1 9 0 R>>>>>>",
        9: FONT,
    }
    assert pt.text_of(build(objects, trailer=False)) == ("once", 1, False)


def test_the_scale_of_the_text_counts_in_its_moves_and_its_widths():
    assert text(b"BT /F1 1 Tf 10 0 0 10 0 700 Tm (one) Tj 0 -1.2 Td (two) Tj ET") == "one\ntwo"
    font = {b"F1": b"<</Type/Font/Subtype/Type1/FirstChar 97/Widths[500 500 500]>>"}
    steps = b"BT /F1 1 Tf 10 0 0 10 0 0 Tm (ab) Tj 10 0 0 10 %s 0 Tm (c) Tj ET"
    assert text(steps % b"10.5", fonts=font) == "abc"
    assert text(steps % b"13", fonts=font) == "ab c"
    assert text(b"BT /F1 1 Tf 0 10 -10 0 0 0 Tm (ab) Tj 11 0 Td (c) Tj ET", fonts=font) == "ab c"


def test_the_page_s_matrix_counts_and_is_put_back():
    scaled = (
        b"q 2 0 0 2 0 0 cm BT /F1 10 Tf 0 50 Td (one) Tj ET Q BT /F1 10 Tf 0 100 Td (two) Tj ET"
    )
    assert text(scaled) == "one two"
    moved = b"BT /F1 10 Tf (one) Tj ET q 1 0 0 1 0 -500 cm Q BT /F1 10 Tf (two) Tj ET"
    assert text(moved) == "one two"


def test_a_step_does_not_see_the_values_of_the_one_before():
    assert text(b"BT /F1 9 Tf (once) Tj Tj ET") == "once"


def test_a_page_stops_adding_text_past_the_cap(monkeypatch):
    monkeypatch.setattr(pt, "MAX_TEXT", 50)
    doc = pt._Document(pages([b""]), lambda: None)
    page = pt._Page(doc)
    page.run(b"BT /F1 9 Tf (made-up) Tj ET " * 400, {})
    assert 50 < page.length <= 50 + 8


def test_a_line_that_begins_with_a_space_is_still_a_new_line_and_empty_lines_go():
    assert text(b"BT /F1 10 Tf (one) Tj 0 -12 Td ( two) Tj ET") == "one\ntwo"
    assert text(b"BT /F1 10 Tf (one) Tj 0 -12 Td ( ) Tj 0 -12 Td (three) Tj ET") == "one\nthree"


def test_a_tree_that_names_far_more_than_the_file_holds_is_not_walked_on(monkeypatch):
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[%s]/Resources<</Font<</F1 9 0 R>>>>>>" % (b"3 0 R " * 20),
        3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R>>",
        4: stream(b"BT /F1 9 Tf (made) Tj ET"),
        9: FONT,
    }
    assert pt.text_of(build(objects)) == ("made", 1, True)
    monkeypatch.setattr(pt, "MAX_OBJECTS", 19)
    assert pt.text_of(build(objects)) == ("made", 1, False)
    monkeypatch.setattr(pt, "MAX_OBJECTS", 20)
    assert pt.text_of(build(objects)) == ("made", 1, True)


def test_bytes_used_as_they_lie_in_the_file_count_in_the_run_s_budget(monkeypatch):
    monkeypatch.setattr(pt, "MAX_INFLATED", 2500)
    content = b" " * 976 + b"BT /F1 9 Tf (made) Tj ET"
    found, count, whole = pt.text_of(pages([content] * 5, pack=False))
    assert (found.count("made"), count, whole) == (2, 5, False)
    monkeypatch.setattr(pt, "MAX_INFLATED", 5591)  # 5,000 of the parts, 592 of the objects
    assert pt.text_of(pages([content] * 5, pack=False))[2] is False
    monkeypatch.setattr(pt, "MAX_INFLATED", 5592)
    assert pt.text_of(pages([content] * 5, pack=False))[2] is True


def test_a_code_with_many_characters_does_not_fill_the_memory(monkeypatch):
    font = pt.Font()
    font.chars = {1: "x" * 10}
    assert len(font.read(b"\x01" * 1000, 25)[0]) == 30
    assert len(font.read(b"\x01" * 1000, 20000)[0]) == 10000
    monkeypatch.setattr(pt, "MAX_TEXT", 50)
    cmap = b"1 beginbfchar <0001> <%s> endbfchar" % (b"0078" * 10)
    doc = pt._Document(wide(cmap, b""), lambda: None)
    page = pt._Page(doc)
    page.run(b"BT /F1 9 Tf <%s> Tj ET" % (b"0001" * 1000), doc.resources(doc.pages()[0]))
    assert page.length == 61


def test_a_font_written_in_place_is_read_and_kept_as_long_as_its_dict():
    named = b"<</Type/Font/Subtype/Type1/Encoding<</Differences[65/%s]>>>>"
    resources = b"<</Font<</F1 %s/F2 %s>>>>" % (named % b"b", named % b"c")
    raw = pages([b"BT /F1 9 Tf (A) Tj /F2 9 Tf (A) Tj /F1 9 Tf (A) Tj ET"], resources=resources)
    assert pt.text_of(raw)[0] == "bcb"
    doc = pt._Document(raw, lambda: None)
    found = doc.resources(doc.pages()[0])
    assert doc.font(found, "F1") is doc.font(found, "F1")
    assert doc.font(found, "F1") is not doc.font(found, "F2")
    assert all(
        held is found["Font"][label]
        for label in ("F1", "F2")
        for _f, held in [doc.fonts[(False, id(found["Font"][label]))]]
    )


def test_many_packed_pages_of_a_cut_file_are_found_in_seconds():
    head, body = b"", b""
    for num in range(100, 20100):
        head += b"%d %d " % (num, len(body))
        body += b"<</Type/Page>> "
    raw = build(
        {7: stream(head + body, b"/Type/ObjStm/N 20000/First %d" % len(head))}, trailer=False
    )
    started = time.monotonic()
    assert pt.text_of(raw) == ("", pt.MAX_PAGES, False)
    assert time.monotonic() - started < SECONDS


def test_a_string_is_read_only_as_far_as_the_text_still_has_room(monkeypatch):
    monkeypatch.setattr(pt, "MAX_TEXT", 50)
    cmap = b"1 beginbfchar <0001> <%s> <0002> <0079> endbfchar" % (b"0078" * 10)
    doc = pt._Document(wide(cmap, b""), lambda: None)
    page = pt._Page(doc)
    steps = b"BT /F1 9 Tf [<%s> <%s>] TJ ET" % (b"0002" * 45, b"0001" * 1000)
    page.run(steps, doc.resources(doc.pages()[0]))
    assert page.length == 46 + 11


def test_packed_pages_of_a_cut_file_come_in_the_order_of_their_bytes():
    one = b"<</Type/Page/Contents 4 0 R/Resources<</Font<</F1 9 0 R>>>>>> "
    two = b"<</Type/Page/Contents 8 0 R/Resources<</Font<</F1 9 0 R>>>>>> "
    head = b"6 %d 3 0 " % len(one)
    objects = {
        4: stream(b"BT /F1 9 Tf (packed one) Tj ET"),
        8: stream(b"BT /F1 9 Tf (packed two) Tj ET"),
        9: FONT,
        7: stream(head + one + two, b"/Type/ObjStm/N 2/First %d" % len(head)),
    }
    assert pt.text_of(build(objects, trailer=False)) == ("packed one\n\f\npacked two", 2, False)
    marked = dict(objects)
    marked[20] = b"(/Type/Page)"
    marked[7] = stream(
        head + b"(/Type/Page) " + one + two, b"/Type/ObjStm/N 2/First %d" % (len(head) + 13)
    )
    assert pt.text_of(build(marked, trailer=False))[1] == 2


# ---- #643: the memory bound is held in bytes, not in values (made-up files, scaled down)


def _peak(run):
    """The most memory `run` held at once, in bytes, and what it gave."""
    import tracemalloc

    tracemalloc.start()
    try:
        got = run()
        return tracemalloc.get_traced_memory()[1], got
    finally:
        tracemalloc.stop()


def test_objects_that_share_the_bytes_of_one_long_string_spend_the_run_s_budget(monkeypatch):
    monkeypatch.setattr(pt, "MAX_INFLATED", 200000)
    pairs = b"".join(b"%d 0 " % (100 + at) for at in range(200))
    body = pairs + b"(" + b"A" * 50000 + b")"
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[%s]>>" % b" ".join(b"%d 0 R" % (100 + at) for at in range(200)),
        5: stream(body, b"/Type/ObjStm/N 200/First %d" % len(pairs)),
    }
    raw = build(objects)
    doc = pt._Document(raw, lambda: None)
    peak, _got = _peak(lambda: [doc.get(pt.Ref(100 + at)) for at in range(200)])
    assert doc.inflated <= pt.MAX_INFLATED and not doc.whole
    assert sum(isinstance(doc.cache.get(100 + at), bytes) for at in range(200)) <= 4
    assert peak < 1000000  # each value held whole would be 10 MB
    assert pt.text_of(raw) == ("", 0, False)


def test_objects_whose_strings_run_to_the_end_of_the_file_spend_the_run_s_budget(monkeypatch):
    monkeypatch.setattr(pt, "MAX_INFLATED", 50000)
    kids = b" ".join(b"%d 0 R" % (100 + at) for at in range(400))
    raw = build({1: b"<</Type/Catalog/Pages 2 0 R>>", 2: b"<</Type/Pages/Kids[%s]>>" % kids})
    raw += b"".join(b"%d 0 obj(" % (100 + at) + b"A" * 130 for at in range(400))
    peak, got = _peak(lambda: pt.text_of(raw))
    assert got == ("", 0, False) and peak < 1500000  # each held whole: about 11 MB


def test_a_stream_s_own_dict_counts_in_the_run_s_budget(monkeypatch):
    content = b"BT /F1 9 Tf (made) Tj ET"
    raw = pages([content], pack=False)
    doc = pt._Document(raw, lambda: None)
    num = doc.pages()[0]["Contents"].num
    before = doc.inflated
    doc.stream(pt.Ref(num))
    held = raw[doc.where[num] :]
    assert doc.inflated - before == len(content) + held.index(b">>") + 2
    monkeypatch.setattr(pt, "MAX_INFLATED", 10**6)
    doc = pt._Document(raw, lambda: None)
    doc.inflated = pt.MAX_INFLATED
    with pytest.raises(pt.Malformed):
        doc.stream(pt.Ref(num))
    assert not doc.whole


def test_a_shared_list_of_named_characters_counts_its_length_for_every_font(monkeypatch):
    named = {b"F1": b"<</Type/Font/Subtype/Type1/Encoding<</Differences[65/b]>>>>"}
    monkeypatch.setattr(pt, "MAX_CODES", 257)  # 256 and the list's two entries
    assert pt.text_of(pages([b"BT /F1 10 Tf (A) Tj ET"], fonts=named)) == ("A", 1, False)
    monkeypatch.setattr(pt, "MAX_CODES", 258)
    assert pt.text_of(pages([b"BT /F1 10 Tf (A) Tj ET"], fonts=named)) == ("b", 1, True)
    monkeypatch.setattr(pt, "MAX_CODES", 10000)
    shared = b"<</Type/Font/Subtype/Type1/Encoding 8 0 R>>"
    fonts = {b"F%d" % at: shared.replace(b"8 0 R", b"%d 0 R" % 8) for at in range(20)}
    raw = pages([b"BT " + b"".join(b"/F%d 9 Tf (x) Tj " % at for at in range(20)) + b"ET"],
                fonts=fonts)  # fmt: skip
    raw = raw.replace(
        b"trailer",
        b"8 0 obj\n<</Differences[100000 " + b"/a " * 2000 + b"]>>\nendobj\ntrailer",
    )
    doc = pt._Document(raw, lambda: None)
    for node in doc.pages():
        pt._Page(doc).run(doc.contents(node), doc.resources(node))
    kept = sum(len(f.table) for f, _ref in doc.fonts.values() if f.table is not pt._STANDARD)
    assert kept <= pt.MAX_CODES and doc.codes <= pt.MAX_CODES and not doc.whole


def test_one_tj_step_stops_once_the_text_has_no_room(monkeypatch):
    monkeypatch.setattr(pt, "MAX_TEXT", 50)
    cmap = b"1 beginbfchar <0001> <%s> endbfchar" % (b"0078" * 10)
    doc = pt._Document(wide(cmap, b""), lambda: None)
    page = pt._Page(doc)
    page.run(b"BT /F1 9 Tf [%s] TJ ET" % (b"<0001> " * 1000), doc.resources(doc.pages()[0]))
    assert page.length == 55  # five strings of eleven: the step stops past fifty
    ranged = b"1 beginbfrange <0001> <0002> <%s> endbfrange" % (b"0078" * 10)
    doc = pt._Document(wide(ranged, b""), lambda: None)
    page = pt._Page(doc)
    page.run(b"BT /F1 9 Tf [%s] TJ ET" % (b"<0001> " * 1000), doc.resources(doc.pages()[0]))
    assert page.length == 55


def test_an_inline_node_whose_kids_name_it_again_ends_at_once():
    objects = {1: b"<</Type/Catalog/Pages <</Kids 9 0 R>> >>", 9: b"[<</Kids 9 0 R>>]"}
    asked = []

    def tick():
        asked.append(1)
        if len(asked) > 100:
            raise TimeoutError("the clock, not a bound, ended the walk")

    started = time.monotonic()
    assert pt.text_of(build(objects), tick) == ("", 0, False)
    assert time.monotonic() - started < SECONDS


def test_inline_nodes_visited_count_against_the_objects(monkeypatch):
    nested = b"3 0 R"
    for _level in range(7):
        nested = b"<</Kids[%s]>>" % nested
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Kids[%s]/Resources<</Font<</F1 9 0 R>>>>>>" % nested,
        3: b"<</Type/Page/Contents 4 0 R>>",
        4: stream(b"BT /F1 9 Tf (made) Tj ET"),
        9: FONT,
    }
    monkeypatch.setattr(pt, "MAX_OBJECTS", 9)  # five objects; nine nodes visited
    assert pt.text_of(build(objects)) == ("made", 1, True)
    monkeypatch.setattr(pt, "MAX_OBJECTS", 8)
    assert pt.text_of(build(objects))[2] is False
    empty = b""
    for _level in range(7):
        empty = b"<</Kids[%s]>>" % empty
    objects[2] = b"<</Kids[3 0 R %s]/Resources<</Font<</F1 9 0 R>>>>>>" % empty
    monkeypatch.setattr(pt, "MAX_OBJECTS", 9)  # the page comes first, then seven nodes
    assert pt.text_of(build(objects)) == ("made", 1, True)
    monkeypatch.setattr(pt, "MAX_OBJECTS", 8)  # the page is read; the cut is still said
    assert pt.text_of(build(objects)) == ("made", 1, False)


def test_the_count_of_an_object_stream_is_taken_only_as_a_number():
    head, body = b"6 0 ", b"<</Type/Page/Contents 4 0 R/Resources<</Font<</F1 9 0 R>>>>>> "
    objects = {4: stream(b"BT /F1 9 Tf (packed) Tj ET"), 9: FONT}
    objects[7] = stream(head + body, b"/Type/ObjStm/N 1/First %d" % len(head))
    assert pt.text_of(build(objects, trailer=False)) == ("packed", 1, False)
    for count in (b"(1)", b"<31>", b"1.0", b"/1"):
        objects[7] = stream(head + body, b"/Type/ObjStm/N %s/First %d" % (count, len(head)))
        doc = pt._Document(build(objects, trailer=False), lambda: None)
        assert doc.packed == {}
    digits = b"(" + b"9" * 400000 + b")"
    objects[7] = stream(head + body, b"/Type/ObjStm/N %s/First %d" % (digits, len(head)))
    started = time.monotonic()
    assert pt._Document(build(objects, trailer=False), lambda: None).packed == {}
    assert time.monotonic() - started < SECONDS


def test_the_saved_states_of_a_page_have_a_bound():
    page = pt._Page(pt._Document(b"", lambda: None))
    page.run(b"q " * 100, {})
    assert len(page.saved) == 64
    page.run(b"Q " * 100, {})
    assert page.saved == []


def test_what_does_not_fit_spends_the_budget_and_nothing_more_is_read(monkeypatch):
    monkeypatch.setattr(pt, "MAX_INFLATED", 1000)
    doc = pt._Document(b"1 0 obj (" + b"A" * 2000 + b") endobj 2 0 obj 7 endobj", lambda: None)
    assert doc.spend(10) and doc.inflated == 10 and doc.whole
    assert doc.one(1) is None and doc.inflated == pt.MAX_INFLATED and not doc.whole
    assert doc.one(2) is None  # small enough, but the budget is spent
    parsed = []
    real = pt.parse

    def watched(data, pos):
        parsed.append(pos)
        return real(data, pos)

    monkeypatch.setattr(pt, "parse", watched)
    doc = pt._Document(pages([b"BT /F1 9 Tf (made) Tj ET"], pack=False), lambda: None)
    node = doc.pages()[0]
    doc.inflated = pt.MAX_INFLATED
    del parsed[:]
    with pytest.raises(pt.Malformed):
        doc.stream(node["Contents"])
    assert doc.one(1) is not None  # read before: kept
    doc.cache.clear()
    assert doc.one(1) is None and parsed == []  # the spent budget is asked before any parse


def test_a_page_runs_no_further_step_once_its_text_is_past_the_cap(monkeypatch):
    monkeypatch.setattr(pt, "MAX_TEXT", 5)
    page = pt._Page(pt._Document(b"", lambda: None))
    page.run(b"BT (made-up) Tj ET 2 0 0 2 7 7 cm", {})
    assert page.length == 7 and page.ctm == (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


# ---- #643, second review: values are held at far more than their bytes


def test_a_string_of_many_brackets_or_escapes_is_built_in_one_buffer():
    for data, shown in ((b"()" * 200000, b"()" * 200000), (b"\\n" * 200000, b"\n" * 200000)):
        written = data + b") tail"
        peak, (value, end) = _peak(lambda written=written: pt.literal(written, 0))
        assert (value, end) == (shown, len(data) + 1)
        assert peak < 4 * len(data)  # a part for each bracket held 70 MB here


def test_the_codes_of_a_long_string_are_not_all_held_at_once():
    font = pt.Font()
    font.size, font.table = 2, None
    peak, got = _peak(lambda: font.read(b"\x01\x02" * 500000, 10**9))
    assert got[2:] == (500000, 0, 500000) and peak < 10 * 1024 * 1024  # a list of them: 25 MB
    font.chars = {0x0102: "x" * 10}
    assert font.read(b"\x01\x02" * 1000, 25)[2] == 1000  # all its codes, though three were read
    font.size = 1
    assert font.read(b"\x01" * 1000, 25)[2] == 1000


def test_the_values_of_all_objects_read_have_a_budget(monkeypatch):
    doc = pt._Document(b"1 0 obj [1 2 3] endobj 2 0 obj [4] endobj", lambda: None)
    assert doc.get(pt.Ref(1)) == [1, 2, 3] and doc.values == 4 and doc.whole
    monkeypatch.setattr(pt, "MAX_VALUES", 5)
    assert doc.get(pt.Ref(2)) is None and doc.inflated == pt.MAX_INFLATED and not doc.whole
    monkeypatch.setattr(pt, "MAX_VALUES", 6)
    doc = pt._Document(b"1 0 obj [1 2 3] endobj 2 0 obj [4] endobj", lambda: None)
    assert doc.get(pt.Ref(1)) is not None and doc.get(pt.Ref(2)) == [4] and doc.values == 6
    monkeypatch.setattr(pt, "MAX_VALUES", 10**6)
    raw = pages([b"BT /F1 9 Tf (made) Tj ET"], pack=False)
    doc = pt._Document(raw, lambda: None)
    num = doc.pages()[0]["Contents"].num
    before = doc.values
    doc.stream(pt.Ref(num))
    assert doc.values - before == 3  # the stream's own dict: /Length and its number, and itself


def test_page_dicts_of_one_byte_names_are_held_within_the_values_budget(monkeypatch):
    monkeypatch.setattr(pt, "MAX_VALUES", 20000)
    nums = range(100, 300)
    head = b"".join(b"%d 0 " % num for num in nums)
    body = head + b"<</Type/Page/X[" + b"/" * 2000 + b"]>>"
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[%s]>>" % b" ".join(b"%d 0 R" % num for num in nums),
        5: stream(body, b"/Type/ObjStm/N 200/First %d" % len(head)),
    }
    raw = build(objects)
    peak, got = _peak(lambda: pt.text_of(raw))
    assert got[1] < 12 and got[2] is False
    assert peak < 6 * 1024 * 1024  # every page held: 200 x 2,000 names, about 42 MB


# ---- #653: an object that cannot be read is read once, and what was read of it is spent


def _parses(monkeypatch):
    """The places `parse` was asked to read, in order."""
    asked, parse = [], pt.parse

    def counted(data, pos):
        asked.append(pos)
        return parse(data, pos)

    monkeypatch.setattr(pt, "parse", counted)
    return asked


def test_a_broken_object_named_by_many_pages_is_read_once(monkeypatch):
    monkeypatch.setattr(pt, "MAX_ITEMS", 100)
    broken = b"[" + b"1 " * 110 + b"]"
    nums = range(100, 140)
    kids = b" ".join(b"%d 0 R" % num for num in nums)
    objects = {1: b"<</Type/Catalog/Pages 2 0 R>>", 2: b"<</Type/Pages/Kids[%s]>>" % kids}
    for num in nums:
        objects[num] = b"<</Type/Page/Resources 9 0 R/Contents 9 0 R>>"
    objects[9] = broken
    raw = build(objects)
    doc = pt._Document(raw, lambda: None)
    asked = _parses(monkeypatch)
    assert len(doc.pages()) == 40
    place = doc.where[9]
    for node in doc.pages():
        assert doc.resources(node) == {} and doc.contents(node) == b""
    assert asked.count(place) == 1 and doc.broken == {(None, place)}


def test_a_broken_stream_named_many_times_is_read_once(monkeypatch):
    monkeypatch.setattr(pt, "MAX_ITEMS", 100)
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[3 0 R]>>",
        3: b"<</Type/Page/Contents[%s]>>" % (b"9 0 R " * 40),
        9: b"<</Length 1/X[" + b"1 " * 110 + b"]>>stream\nq\nendstream",
    }
    doc = pt._Document(build(objects), lambda: None)
    asked = _parses(monkeypatch)
    assert doc.contents(doc.pages()[0]) == b""
    assert asked.count(doc.where[9]) == 1


def test_objects_that_share_broken_bytes_are_read_once(monkeypatch):
    monkeypatch.setattr(pt, "MAX_ITEMS", 100)
    nums = range(100, 140)
    head = b"".join(b"%d 0 " % num for num in nums)
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[%s]>>" % b" ".join(b"%d 0 R" % num for num in nums),
        5: stream(
            head + b"<</Type/Page/X[" + b"1 0 R " * 60 + b"]>>",
            b"/Type/ObjStm/N 40/First %d" % len(head),
        ),
    }
    raw = build(objects)
    doc = pt._Document(raw, lambda: None)
    asked = _parses(monkeypatch)
    assert doc.pages() == [] and len(doc.broken) == 1
    assert len(asked) < 10  # the root, the tree's top, its kids: the shared bytes once


def test_what_was_read_of_a_broken_object_is_spent(monkeypatch):
    monkeypatch.setattr(pt, "MAX_ITEMS", 50)
    doc = pt._Document(b"9 0 obj [" + b"1 " * 60 + b"] endobj", lambda: None)
    assert doc.get(pt.Ref(9)) is None and doc.whole
    assert doc.values == 52 and doc.inflated == len(b" [" + b"1 " * 50 + b"1")
    doc = pt._Document(b"9 0 obj ]", lambda: None)
    assert doc.get(pt.Ref(9)) is None and (doc.values, doc.inflated) == (1, 2)
    doc = pt._Document(b"9 0 obj [1 2 {", lambda: None)
    assert doc.get(pt.Ref(9)) is None and (doc.values, doc.inflated) == (3, len(b" [1 2 {"))


def _broken_places(blocks, items):
    """An object stream of 31 objects in each of `blocks` blocks, each at its own place and
    each broken past `items` values, sharing the bytes of its block; a page tree naming them."""
    block = b"[" * 31 + b"1 " * (items + 1) + b"]" * 31
    places = [b * len(block) + at for b in range(blocks) for at in range(31)]
    nums = range(100, 100 + len(places))
    head = b"".join(b"%d %d " % (num, place) for num, place in zip(nums, places))
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[%s]>>" % b" ".join(b"%d 0 R" % num for num in nums),
        5: stream(head + block * blocks, b"/Type/ObjStm/N %d/First %d" % (len(places), len(head))),
    }
    return build(objects), nums


def test_many_broken_places_spend_the_run_s_budget(monkeypatch):
    monkeypatch.setattr(pt, "MAX_ITEMS", 200)
    monkeypatch.setattr(pt, "MAX_VALUES", 2000)
    raw, nums = _broken_places(40, 200)
    doc = pt._Document(raw, lambda: None)
    asked = _parses(monkeypatch)
    assert [doc.get(pt.Ref(num)) for num in nums] == [None] * len(nums)
    assert not doc.whole and doc.inflated == pt.MAX_INFLATED
    assert len(asked) == 2000 // 201 + 1  # each broken place spent its values: then none read


def test_a_small_file_of_many_broken_places_is_read_in_seconds():
    # about 2,000 pages, each broken at MAX_ITEMS at its own place: once 38 s, now under one
    raw, _nums = _broken_places(64, pt.MAX_ITEMS)
    assert len(raw) < 64 * 1024
    started = time.monotonic()
    assert pt.text_of(raw) == ("", 0, False)
    assert time.monotonic() - started < SECONDS


def test_an_object_stream_s_index_ends_at_its_first_entry_that_is_not_two_numbers():
    head = b"20 0 /x 0 21 0 "
    raw = build({7: stream(head + b"<<>>", b"/Type/ObjStm/N 3/First %d" % len(head))})
    doc = pt._Document(raw, lambda: None)
    assert doc.packed == {20: (7, len(head))} and not doc.whole
    ticks = []
    lying = build({7: stream(b"/x " * 5000, b"/Type/ObjStm/N 999999999/First 0")})
    doc = pt._Document(lying, lambda: ticks.append(1))
    assert doc.packed == {} and not doc.whole


def test_an_object_stream_s_index_asks_the_clock(monkeypatch):
    head = b"".join(b"%d 0 " % num for num in range(100, 100 + 3 * pt.TICK))
    raw = build(
        {7: stream(head + b"<<>>", b"/Type/ObjStm/N %d/First %d" % (3 * pt.TICK, len(head)))}
    )
    ticks = []
    pt._Document(raw, lambda: ticks.append(1))
    assert len(ticks) >= 4  # the stream, then once in every TICK entries


def test_one_drawing_step_of_many_values_asks_the_clock():
    doc = pt._Document(pages([b""]), lambda: None)
    ticks = []
    doc.tick = lambda: ticks.append(1)
    page = pt._Page(doc)
    page.run(b"BT [" + b"1 " * (5 * pt.TICK) + b"] TJ ET", {})
    assert len(ticks) >= 5


def test_an_empty_string_is_not_read_by_its_font(monkeypatch):
    read = []
    original = pt.Font.read
    monkeypatch.setattr(
        pt.Font, "read", lambda self, data, room: read.append(data) or original(self, data, room)
    )
    raw = pages([b"BT /F1 9 Tf 10 10 Td (made) Tj [() -900 ()] TJ 90 0 Td (up) Tj ET"])
    assert pt.text_of(raw)[0] == "made up" and read == [b"made", b"up"]


def test_no_form_is_looked_up_once_the_budget_is_spent(monkeypatch):
    raw = pages([b"/X Do"], resources=b"<</XObject<</X 9 0 R>>>>")
    doc = pt._Document(raw, lambda: None)
    doc.inflated = pt.MAX_INFLATED
    looked = []
    monkeypatch.setattr(doc, "get", lambda value: looked.append(value))
    pt._Page(doc).form({"XObject": pt.Ref(9)}, pt.Name("X"), 0)
    assert looked == [] and not doc.whole


def test_a_plain_string_and_one_with_brackets_or_escapes_read_the_same_way():
    assert pt.literal(b"(made up) rest", 1) == (b"made up", 9)
    assert pt.literal(b"() rest", 1) == (b"", 2)
    assert pt.literal(b"(a(b)c) rest", 1) == (b"a(b)c", 7)
    assert pt.literal(b"(a\\)b) rest", 1) == (b"a)b", 6)
    assert pt.literal(b"(open", 1) == (b"open", 5)


def test_a_broken_place_is_one_of_its_own_bytes_not_of_a_packed_object_s(monkeypatch):
    raw = build({9: b"]"})
    place = pt._Document(raw, lambda: None).where[9]
    head = b"20 %d " % (place - 6)  # the packed object lies at the same offset of its own bytes
    body = head + b" " * (place - len(head)) + b"(packed)"
    raw = build({9: b"]", 7: stream(body, b"/Type/ObjStm/N 1/First 6")})
    doc = pt._Document(raw, lambda: None)
    assert doc.packed[20] == (7, place)
    assert doc.get(pt.Ref(9)) is None and doc.get(pt.Ref(20)) == b"packed"


def test_a_fault_costs_no_more_to_raise_than_any_exception():
    # every refused stream raises one: an `__init__` of its own made 80 M of them 70% slower
    assert "__init__" not in pt.Malformed.__dict__
    assert (pt.Malformed("x").at, pt.Malformed("x").values) == (None, 0)
    with pytest.raises(pt.Unparsed) as fault:
        pt.parse(b"[1 2 >>", 0)
    assert (fault.value.at, fault.value.values) == (7, 2) and isinstance(fault.value, pt.Malformed)


# ---- #656: a list of parts shared by many pages is walked within the run's budget and clock


def _shared_list(entries, extra=None):
    nums = range(100, 5100)
    head = b"".join(b"%d 0 " % num for num in nums)
    objects = {
        1: b"<</Type/Catalog/Pages 2 0 R>>",
        2: b"<</Type/Pages/Kids[%s]>>" % b" ".join(b"%d 0 R" % num for num in nums),
        5: stream(
            head + b"<</Type/Page/Contents 6 0 R>>", b"/Type/ObjStm/N 5000/First %d" % len(head)
        ),
        6: b"[" + entries + b"]",
    }
    objects.update(extra or {})
    return build(objects)


def test_each_entry_of_a_page_s_parts_counts_in_the_values_budget(monkeypatch):
    raw = pages([b"BT /F1 9 Tf (made) Tj ET"])
    doc = pt._Document(raw, lambda: None)
    node = doc.pages()[0]
    node = dict(node, Contents=[0, 0, 0, node["Contents"]])
    before = doc.values
    assert (
        doc.contents(node) == b"BT /F1 9 Tf (made) Tj ET" and doc.values - before == 4 + 5
    )  # and the stream's own dict
    monkeypatch.setattr(pt, "MAX_VALUES", doc.values + 2)
    assert doc.contents(node) == b"" and not doc.whole


def test_a_page_s_parts_ask_the_clock_though_none_is_a_part():
    doc = pt._Document(pages([b""]), lambda: None)
    ticks = []
    doc.tick = lambda: ticks.append(1)
    assert doc.contents({"Contents": [0] * (3 * pt.TICK)}) == b""
    assert len(ticks) == 3


def test_a_list_of_parts_shared_by_many_pages_is_read_in_seconds():
    # 5,000 pages, one list of 49,990 entries that are no parts: once 79 s without a tick
    raw = _shared_list(b"0 " * 49990)
    ticks = []
    started = time.monotonic()
    assert pt.text_of(raw, lambda: ticks.append(1)) == ("", 5000, False)
    assert time.monotonic() - started < SECONDS and len(ticks) > 5000
    empty = _shared_list(b"7 0 R " * 16000, {7: b"<<>>stream\n\nendstream"})
    started = time.monotonic()
    assert pt.text_of(empty) == ("", 5000, False) and time.monotonic() - started < SECONDS
