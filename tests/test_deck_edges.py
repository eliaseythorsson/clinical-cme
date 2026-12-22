# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Edges of the deck page found in the quality pass of 2026-12-22 (deck 1.7.2): nothing is rated by a
key that was not meant for the card, nor on a card that is not on the screen; a card changed in
another window or on another device is never written over by the one read here before; a suggestion
half typed is not lost; the focus goes on to what comes next; an address in a source ends where the
address ends; the colours used for text can be read."""

import os
import re

import pytest

from conftest import SKILL
from test_deck import core, page, round_card, round_files

DECK = os.path.join(SKILL, "templates", "deck.html")
CARD = "cards/" + round_card(1)["id"]


@pytest.fixture
def deck(tmp_path):
    """(the round files, the deck's database after its first visit) with two cards waiting."""
    files = round_files(tmp_path, {"S0001": [round_card(1), round_card(2)]})
    return files, page(tmp_path, db={}, files=files)["db"]


def visit(tmp_path, deck, *actions, **more):
    return page(tmp_path, db=deck[1], files=deck[0], actions=list(actions), **more)


def reviews(out):
    return sum(len(d.get("log") or []) for k, d in out["db"].items() if k.startswith("cards/"))


# ---- keys


@pytest.mark.parametrize("held", ["ctrl", "meta", "alt"])
def test_a_digit_with_a_modifier_is_another_tab_never_a_rating(tmp_path, deck, held):
    out = visit(tmp_path, deck, "show-answer", {"key": "3", "tag": "BODY", held: True})
    assert reviews(out) == 0
    assert reviews(visit(tmp_path, deck, "show-answer", {"key": "3", "tag": "BODY"})) == 1


def test_no_key_rates_a_card_that_left_the_screen(tmp_path, deck):
    """Back after a while without a connection: the deck says so, and the card it showed before,
    answer open, was still rated by a key."""
    gone = [
        "show-answer",
        {"visibility": "hidden"},
        {"wait": 10 * 60000},
        {"unreadable": "deck/settings"},
        {"visibility": "visible"},
    ]
    out = visit(tmp_path, deck, *gone, {"key": "1", "tag": "BODY"})
    assert out["ids"]["empty-h"]["text"] == "Your cards could not be loaded"
    assert reviews(out) == 0


def test_the_focus_goes_on_with_the_review(tmp_path, deck):
    # on the group of ratings, never on one of them: Enter pressed twice must not rate the card
    assert visit(tmp_path, deck, "show-answer")["focus"] == "bar-rate"
    assert visit(tmp_path, deck, "show-answer", "rate-3")["focus"] == "show-answer"
    two = ["show-answer", "rate-3"] * 2
    assert visit(tmp_path, deck, *two)["focus"] == "empty-h"
    # opened by a key while the focus was elsewhere: left where it was
    out = visit(tmp_path, deck, "more-open", {"key": " ", "tag": "BODY"})
    assert out["ids"]["back"]["hidden"] is False and out["focus"] == "more-open"


# ---- two windows or devices at once


def rewritten(old):
    return dict(old, cloze="After it, give {{c1::5 units}}.", session="S0009", state="new", log=[])


@pytest.mark.parametrize("what", ["rate-3", "delete", "suggest", "flag"])
def test_a_card_rewritten_on_another_device_is_not_written_over(tmp_path, deck, what):
    """The page read the card before the rewrite: writing it put the outdated text back, for good
    (the deck reads each round's file once)."""
    theirs = rewritten(deck[1][CARD])
    act = {
        "suggest": [
            "suggest",
            {"type": "suggest-text", "value": "Add the maximum"},
            "suggest-save",
        ],
        "flag": ["flag", "flag"],
    }.get(what, [what])
    out = visit(tmp_path, deck, "show-answer", {"put": CARD, "data": theirs}, *act)
    assert out["db"][CARD] == theirs
    assert "changed meanwhile" in out["ids"]["status"]["text"]
    assert "5 units" in out["ids"]["cloze"]["html"] or what != "suggest"
    if what == "suggest":  # what was typed is still there, to send on the card as it is now
        assert out["ids"]["suggest-box"]["hidden"] is False
        assert out["ids"]["suggest-text"]["value"] == "Add the maximum"
        again = act[2:]
        out = visit(tmp_path, deck, "show-answer", {"put": CARD, "data": theirs}, *act, *again)
        assert out["db"][CARD]["suggestion"]["text"] == "Add the maximum"
        assert out["db"][CARD]["session"] == "S0009"


def test_a_card_nobody_else_changed_is_rated_at_the_first_tap(tmp_path, deck):
    same = dict(deck[1][CARD])
    out = visit(tmp_path, deck, "show-answer", {"put": CARD, "data": same}, "rate-3")
    assert len(out["db"][CARD]["log"]) == 1


# ---- a suggestion half typed


def test_a_rating_waits_for_the_suggestion_being_typed(tmp_path, deck):
    typing = ["show-answer", "suggest", {"type": "suggest-text", "value": "Add the maximum"}]
    out = visit(tmp_path, deck, *typing, "rate-3")
    assert reviews(out) == 0 and out["ids"]["suggest-box"]["hidden"] is False
    assert "suggestion" in out["ids"]["status"]["text"]
    assert reviews(visit(tmp_path, deck, *typing, "suggest-cancel", "rate-3")) == 1
    # an empty box holds nothing up
    assert reviews(visit(tmp_path, deck, "show-answer", "suggest", "rate-3")) == 1


# ---- links


@pytest.mark.parametrize(
    "text, href, after",
    [
        ("Widget handbook (https://example.org/w/1).", "https://example.org/w/1", ")."),
        ("See https://example.org/w/1, table 2", "https://example.org/w/1", ", table 2"),
        ("https://doi.org/10.1/S01(97)11096-0", "https://doi.org/10.1/S01(97)11096-0", ""),
        ("https://doi.org/10.1/S01(97)", "https://doi.org/10.1/S01(97)", ""),
        ("(https://doi.org/10.1/S01(97))", "https://doi.org/10.1/S01(97)", ")"),
    ],
)
def test_an_address_ends_before_the_punctuation_of_its_sentence(tmp_path, text, href, after):
    import json

    got = core(tmp_path, "DeckCore.sourceHTML(%s)" % json.dumps(text))
    assert 'href="%s"' % href in got and got.endswith("</a>" + after)
    bar = core(
        tmp_path,
        "DeckCore.unsignedHTML({unsigned: true, cloze: '', source: %s})" % json.dumps(text),
    )
    assert 'href="%s"' % href in bar


# ---- colours (WCAG 2.2, 1.4.3: 4.5 to 1)


def luminance(hexa):
    parts = [int(hexa[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def palettes(path):
    """The page's colours, light and dark: [{name: hex}]."""
    with open(path, encoding="utf-8") as fh:
        css = fh.read().split("<body>")[0]
    blocks = re.findall(r":root[^{]*\{([^}]*--bg:[^}]*)\}", css)
    return [dict(re.findall(r"--([a-z-]+):(#[0-9a-f]{6})", b)) for b in blocks]


@pytest.mark.parametrize("page_file", ["deck.html", "page.html"])
def test_every_colour_used_for_text_can_be_read(page_file):
    found = palettes(os.path.join(SKILL, "templates", page_file))
    assert len(found) >= 2
    text = ("ink", "muted", "faint", "accent", "again", "hard", "good", "easy", "warn", "crit")
    for p in found:
        pairs = [(n, on) for n in text if n in p for on in ("bg", "panel", "soft")]
        pairs += [(n, n + "-bg") for n in ("good", "warn", "crit") if n + "-bg" in p]
        pairs.append(("accent-ink", "accent"))
        low = {k: round(contrast(p[k[0]], p[k[1]]), 2) for k in pairs}
        assert {k: v for k, v in low.items() if v < 4.5} == {}


def test_the_ratings_wrap_when_the_text_is_large():
    """At text twice the size (WCAG 1.4.4) Easy stood outside a phone's screen."""
    with open(DECK, encoding="utf-8") as fh:
        bar = re.search(r"\.bar\{([^}]*)\}", fh.read()).group(1)
    assert "flex-wrap:wrap" in bar
