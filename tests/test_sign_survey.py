# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Issue #823: `sign_survey.py` finds the signs a PDF prints and its text lacks. The page's
characters and drawings are made up here, as PyMuPDF would give them; the text is invented."""

import json

import pytest

from conftest import load_script

ss = load_script("sign_survey")
et = ss.et
LOST = "\ufffd"
WIDTH = 5.0


def printed(text, base=100.0, glyphs=()):
    """The characters of a line of print; `glyphs`: {place in the text: (glyph's name, font)}."""
    glyphs, out = dict(glyphs), []
    for n, c in enumerate(text):
        glyph, font = glyphs.get(n, (None, "Widget"))
        sign = ss.sign_of(c, glyph, font)
        out.append(ss.Char(c, sign, n * WIDTH, base - 8, (n + 1) * WIDTH, base + 2, base, 10.0))
    return out


def lines(chars, text, drawings=()):
    return ss.lines_of(ss.page_marks(chars, drawings), text, 3, "s" * 16)


def test_a_glyph_s_name_tells_the_sign_the_font_gives_no_character_for():
    got = lines(
        printed("widgets aged %s65 years" % LOST, glyphs={13: ("greaterequal", "Widget")}),
        "Widgets.\nThe widgets aged %s65 years are oiled." % LOST,
    )
    assert len(got) == 1
    line = got[0]
    assert (line["reads"], line["sign"], line["sure"]) == (LOST, "\u2265", True)
    assert line["before"].endswith("widgetsaged") and line["after"].startswith("65years")
    # and the build puts it where it stands
    page = "The widgets aged %s65 years are oiled." % LOST
    done, counts, _ = et.mend_blocks([(3, None, page)], got)
    assert done[0][2] == "The widgets aged \u226565 years are oiled." and counts["mended"] == 1


@pytest.mark.parametrize(
    "char, glyph, font, sign",
    [
        ("\x15", "C21", "AdvP4C4E74", "\u2265"),
        ("\x15", "C21", "Another", None),
        ("$", None, "AdvPS3D56D5", "\u2265"),
        ("$", None, "Another", None),
        ("e", "greater", "Another", None),  # a letter keeps its reading
        ("\u2a7d", None, "Another", "\u2264"),
    ],
)
def test_what_a_character_prints(char, glyph, font, sign):
    assert ss.sign_of(char, glyph, font) == sign


def test_a_strict_sign_with_a_bar_under_it_is_at_least():
    text = "widgets aged >65 years"
    x = 13 * WIDTH
    bar = ("l", x, 100.0, x + WIDTH, 100.4)
    (line,) = lines(printed(text), "The %s." % text, [bar])
    assert (line["reads"], line["sign"], line["how"]) == (">", "\u2265", "composed")
    assert line["sure"]
    # no bar, or one under another word: the sign is as the text has it
    assert lines(printed(text), "The %s." % text) == []
    assert lines(printed(text), "The %s." % text, [("l", 0, 100.0, WIDTH, 100.4)]) == []


def test_a_drawn_sign_and_an_exponent_s_bar_are_found():
    text = "widgets aged  65 years"  # the sign is drawn in the gap
    x = 13 * WIDTH
    shape = ("ccclcclcccllcc", x + 0.5, 94.0, x + 4.5, 99.0)
    (line,) = lines(printed(text), "The widgets aged 65 years.", [shape])
    assert (line["reads"], line["sign"], line["how"], line["sure"]) == ("", "\u2265", "drawn", True)
    chars = printed("oil 5 ml min") + [
        c._replace(x0=c.x0 + 62.5, x1=c.x1 + 62.5) for c in printed("1 daily")
    ]
    (line,) = lines(chars, "oil 5 ml min1 daily", [("l", 60.2, 95.0, 62.2, 95.4)])
    assert (line["sign"], line["after"][:2]) == ("\u2212", "1d")


def test_a_place_that_cannot_be_told_is_not_sure():
    chars = printed("widgets aged %s65 years" % LOST, glyphs={13: ("greaterequal", "Widget")})
    # another strong sign stands there
    (line,) = lines(chars, "The widgets aged <%s65 years." % LOST)
    assert line["sure"] is False
    # the words are not in the page's text at all
    (line,) = lines(chars, "Gears are weighed.")
    assert line["sure"] is False and line["sign"] == "\u2265"
    # printed once, and the text has the place twice
    twice = "The widgets aged %s65 years. The widgets aged %s65 years." % (LOST, LOST)
    assert {x["sure"] for x in lines(chars, twice)} == {False}


def test_a_figure_set_for_a_minus_is_read_by_its_font():
    chars = printed("difference 26 drops", glyphs={11: (None, "AdvPS586B")})
    assert chars[11].text == "2" and chars[11].sign == "\u2212"
    (line,) = lines(chars, "a difference 26 drops")
    assert (line["reads"], line["sign"], line["after"][:2]) == ("2", "\u2212", "6d")


def test_a_sign_the_text_has_gives_no_line():
    text = "widgets aged \u226565 years"
    assert lines(printed(text), "The %s." % text) == []


def test_without_the_two_libraries_it_says_what_to_install(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(ss.sys.modules, "pymupdf", None)
    assert ss.main([str(tmp_path)]) == 1
    assert "pip install pymupdf fonttools" in json.loads(capsys.readouterr().out)["error"]
