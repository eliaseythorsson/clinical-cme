# SPDX-License-Identifier: MIT
"""A figure link on a visual card (issue #206, parent #192; ADR 0016, rule 13): the author marks a
card whose fact is seen (an imaging sign, an ECG pattern, a rash) with `visual: <what the image
must show>`; the checker, which searches, adds `figure: <link> | <source> | look: <…>` by the rule
for feedback figures (evidence_figures.md), or `figure: none found`. The lint only warns about a
figure (and sends the checker back once); `save` carries a verified card's figure in form; the deck
shows it on the card's back only, as a link with what to look at. Links only, never an image."""

import json
import os
from pathlib import Path

import pytest

from conftest import SKILL
from examples import cme
from test_card_check import carded
from test_cards import C_CARDS, Q_CARDS, card, checked, kit_c, kit_q
from test_deck import URL, close, core, page, page_round, round_card, round_files
from test_finish_prepare import Next, edit
from test_keys import CASE_KEY, GRADES, Q_KEYS
from test_requested_cards import ask
from test_work_folder import DAY, Round

VISUAL = "SEALED-VISUAL a CT slice with ground glass inside a ring of consolidation"
LINK = "https://radiopaedia.org/articles/reversed-halo-sign"
FIGURE = "%s | Radiopaedia | look: SEALED-LOOK the ring around the ground glass" % LINK


def files(*cards):
    return {
        "sealed_questions.md": Q_KEYS,
        "sealed_case.md": CASE_KEY,
        "kit_questions.md": kit_q(*cards),
    }


def card_findings(*cards, candidates=True):
    return cme.card_figure_findings(files(*cards), candidates)


# ---- the fields, the lint ---------------------------------------------------------------------------


def test_a_visual_card_with_its_figure_is_a_well_formed_card():
    cards, found = cme.round_cards(files(card("Q1", visual=VISUAL, figure=FIGURE), Q_CARDS[1]))
    assert found == [] and cards[0]["visual"] == VISUAL
    assert card_findings(card("Q1", visual=VISUAL, figure=FIGURE)) == []
    assert card_findings(card("Q1", visual=VISUAL, figure="none found")) == []  # an honest answer
    assert cme.card_figure(cards[0]) == {
        "link": LINK,
        "source": "Radiopaedia",
        "look": "SEALED-LOOK the ring around the ground glass",
    }


def test_an_empty_visual_line_is_a_card_flaw():
    _, found = cme.round_cards(files(card("Q1", visual="")))
    assert len(found) == 1 and "'visual'" in found[0] and "SEALED" not in found[0]


@pytest.mark.parametrize(
    "fields, by, says",
    [
        ({"visual": VISUAL}, "checker", "no figure line"),
        ({"visual": VISUAL, "figure": "Radiopaedia | look: x"}, "checker", "malformed"),
        (
            {"visual": VISUAL, "figure": "javascript:x | Radiopaedia | look: x"},
            "checker",
            "link",
        ),
        ({"visual": VISUAL, "figure": "%s | Radiopaedia | the ring" % LINK}, "checker", "look"),
        ({"figure": FIGURE}, "author", "no 'visual' line"),
    ],
)
def test_a_figure_out_of_form_is_a_warning_naming_no_content(fields, by, says):
    found = card_findings(card("Q1", **fields))
    assert len(found) == 1 and found[0]["by"] == by and says in found[0]["detail"]
    assert found[0]["where"] == "Cards, card 1 (Q1)" and "SEALED" not in json.dumps(found)
    # never a block: the card itself is well formed
    assert cme.round_cards(files(card("Q1", **fields)))[1] == []
    assert cme.card_figure(cme.parse_cards(kit_q(card("Q1", **fields)))[0][0]) is None


def test_before_the_checker_a_visual_card_needs_no_figure_yet():
    assert card_findings(card("Q1", visual=VISUAL), candidates=False) == []
    lint = cme.lint_round(files(card("Q1", visual=VISUAL)), candidates=True)
    assert [r["by"] for r in lint["figures"] if r["where"].startswith("Cards")] == ["checker"]
    assert (
        "kit_questions.md: 1 card marked visual without one verified figure in form "
        "(references/standards_cards.md, rule 13; a warning only)"
    ) in cme.lint_lines(lint)
    off = cme.lint_round(files(card("Q1", visual=VISUAL)), plan={"figures": {"on": False}})
    assert off["figures"] == []  # figures off: no card figure is looked for


def test_a_sign_in_source_is_marked():
    c = cme.parse_cards(
        kit_q(card("Q1", visual=VISUAL, figure=FIGURE.replace("Radiopaedia", "NEJM (sign-in)")))
    )[0][0]
    assert cme.card_figure(c)["sign_in"] is True


# ---- finish-prepare: the checker goes back once for a visual card without a figure -------------------


def test_a_visual_card_without_a_figure_sends_the_checker_back_once(tmp_path):
    nxt = Next(tmp_path).setup()
    carded(nxt)
    edit(nxt, "kit_case.md", "date: 2021\n", "date: 2021\nvisual: %s\n" % VISUAL)
    _, out = nxt.finish()
    assert out["stashed"] is False and out["recheck"] == ["evidence_case.md"]
    assert out["revise"] is False and "SEALED" not in json.dumps(out)
    edit(nxt, "kit_case.md", "visual: %s\n" % VISUAL, "visual: %s\nfigure: %s\n" % (VISUAL, FIGURE))
    _, out = nxt.finish()
    assert out["stashed"] is True and out["recheck"] == [] and "warnings" not in out


# ---- save and close carry it; the deck shows it on the back only -----------------------------------------


def visual_round(tmp_path, figure=FIGURE):
    rnd = page_round(tmp_path)
    fields = {"visual": VISUAL} if figure is None else {"visual": VISUAL, "figure": figure}
    q1 = card("Q1", "ferritin/iron-deficiency/threshold", **fields)
    rnd.write("kit_questions.md", kit_q(q1, Q_CARDS[1]))
    return rnd


def test_save_carries_a_verified_visual_cards_figure_and_close_sends_it_to_the_deck(tmp_path):
    rnd = visual_round(tmp_path)
    assert rnd.save()["cards"]["released"] == 3
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    by = {c["fact"]: c for c in doc["cards"]}
    fig = by["ferritin/iron-deficiency/threshold"]["figure"]
    assert fig == {
        "link": LINK,
        "source": "Radiopaedia",
        "look": "SEALED-LOOK the ring around the ground glass",
    }
    # the others are as they were: CARD_SHAPE, no figure
    assert all(tuple(c) == cme.CARD_SHAPE for f, c in by.items() if "ferritin" not in f)
    out = close(rnd, {"url": URL, "summary": {}})
    sent = json.loads(
        Path({f["as"]: f["path"] for f in out["deck"]["files"]}["cards/S0001.json"]).read_text()
    )["cards"]
    assert [c.get("figure") for c in sent if c["fact"].startswith("ferritin")] == [fig]
    assert all("figure" not in c for c in sent if not c["fact"].startswith("ferritin"))


@pytest.mark.parametrize("figure", [None, "none found", "not a figure line"])
def test_a_visual_card_without_a_figure_in_form_is_released_without_one(tmp_path, figure):
    rnd = visual_round(tmp_path, figure)
    assert rnd.save()["cards"]["released"] == 3
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert all(tuple(c) == cme.CARD_SHAPE for c in doc["cards"])


def test_the_deck_keeps_a_figure_in_form_and_drops_anything_else(tmp_path):
    good = {"link": LINK, "source": "Radiopaedia", "look": "the ring", "sign_in": False}
    kept, bad, http, html = core(
        tmp_path,
        """[DeckCore.fromRound(%s, "2026-11-28", 0).figure,
            DeckCore.fromRound(%s, "2026-11-28", 0).figure,
            DeckCore.figureHTML({link: "http://x.org/a", source: "S", look: "l"}),
            DeckCore.figureHTML({link: "https://x.org/a?b=1&c=<2>", source: "<b>S</b>", look: "l"})]"""
        % (
            json.dumps(dict(round_card(1), figure=good)),
            json.dumps(
                dict(
                    round_card(1),
                    figure={"link": "javascript:alert(1)", "source": "S", "look": "l"},
                )
            ),
        ),
    )
    assert kept == {"link": LINK, "source": "Radiopaedia", "look": "the ring"}
    assert bad is None
    assert "<a " not in http and "http://x.org/a" in http  # https alone is a link
    assert 'href="https://x.org/a?b=1&amp;c=&lt;2&gt;"' in html and "&lt;b&gt;S" in html


def test_the_deck_shows_the_figure_on_the_back_only(tmp_path):
    fig = {"link": LINK, "source": "Radiopaedia", "look": "SEALED-LOOK the ring"}
    deck = round_files(tmp_path, {"S0001": [dict(round_card(1), figure=fig)]})
    front = page(tmp_path, db={}, files=deck)
    assert front["ids"]["back"]["hidden"] is True
    assert "SEALED-LOOK" not in json.dumps(front["ids"]["cloze"])
    assert not front["ids"].get("figure", {}).get("html")  # nothing filled in before the answer
    back = page(tmp_path, db={}, files=deck, actions=["show-answer"])
    shown = back["ids"]["figure"]
    assert shown["hidden"] is False and "SEALED-LOOK the ring" in shown["html"]
    assert (
        '<a href="%s" target="_blank" rel="noopener noreferrer">Radiopaedia</a>' % LINK
        in shown["html"]
    )
    stored = back["db"]["cards/" + cme.deck_card_id("drug-1/setting/dose")]
    assert stored["figure"] == fig
    # a card without a figure shows none
    plain = page(
        tmp_path,
        db={},
        files=round_files(tmp_path, {"S0002": [round_card(2)]}),
        actions=["show-answer"],
    )
    assert plain["ids"]["figure"]["hidden"] is True


# ---- Economy: card figures share the round's one figure (#232) -------------------------------------

ECONOMY = {"figures": {"on": True, "prepared": 1, "round": 1}}
FULL = {"figures": {"on": True, "prepared": 3, "round": None}}
SECOND = card("Q2", "lumbar-puncture/thunderclap-headache/timing", topic="NEURO-04", visual=VISUAL)


def figure_lint(plan, *cards):
    lint = cme.lint_round(files(*cards), plan=plan, candidates=True)
    asked = [r["where"] for r in lint["figures"] if r["by"] == "checker"]
    capped = [r["detail"] for r in lint["figures"] if "in the round" in r["detail"]]
    return asked, capped


def test_economy_asks_a_figure_for_the_first_visual_card_only_and_warns_beyond_the_cap():
    asked, capped = figure_lint(ECONOMY, card("Q1", visual=VISUAL), SECOND)
    assert asked == ["Cards, card 1 (Q1)"]  # the checker searches for the first only
    assert capped == [
        "0 findings and 2 visual cards in the round, at most 1 figure in all with this usage "
        "(a finding first, then the first visual card)"
    ]
    asked, capped = figure_lint(ECONOMY, card("Q1", visual=VISUAL), Q_CARDS[1])
    assert asked == ["Cards, card 1 (Q1)"] and capped == []  # one visual card: the round's figure


def test_with_a_finding_in_economy_no_visual_card_gets_a_figure():
    fs = files(card("Q1", visual=VISUAL))
    fs["kit_questions.md"] += "\n## Figures\nQ1 decisive | must show: SEALED an ECG\n- none found\n"
    lint = cme.lint_round(fs, plan=ECONOMY, candidates=True)
    assert not [r for r in lint["figures"] if r["by"] == "checker"]  # the finding had it
    assert [r["detail"] for r in lint["figures"] if "in the round" in r["detail"]] == [
        "1 findings and 1 visual cards in the round, at most 1 figure in all with this usage "
        "(a finding first, then the first visual card)"
    ]
    full = cme.lint_round(fs, plan=FULL, candidates=True)
    assert [r["where"] for r in full["figures"] if r["by"] == "checker"] == ["Cards, card 1 (Q1)"]


def test_full_asks_a_figure_for_every_visual_card_and_caps_none():
    asked, capped = figure_lint(FULL, card("Q1", visual=VISUAL), SECOND)
    assert asked == ["Cards, card 1 (Q1)", "Cards, card 2 (Q2)"] and capped == []


def capped_round(tmp_path, usage, feedback_figures, visual=True):
    rnd = Round(tmp_path).setup(config={"usage": usage})
    rnd.start(DAY, "--version", "5")
    rnd.play_to_feedback(GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    q2 = card(
        "Q2",
        "lumbar-puncture/thunderclap-headache/timing",
        topic="NEURO-04",
        visual=VISUAL,
        figure=FIGURE.replace(LINK, LINK + "-2"),
    )
    q1 = card("Q1", "ferritin/iron-deficiency/threshold", visual=VISUAL, figure=FIGURE)
    rnd.write("kit_questions.md", kit_q(q1, q2) if visual else kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    checked(rnd)
    data = rnd.read_json("round.json")
    data["figures"] = [
        {
            "topic": "HEME-01",
            "finding": "SEALED-FINDING a sign",
            "link": "https://example.org/figure/%d" % n,
            "source": "Radiopaedia",
            "look": "SEALED-LOOK x",
            "found": "search",
        }
        for n in range(feedback_figures)
    ]
    rnd.write("round.json", data)
    saved = rnd.save()
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    capped_round.rnd = rnd
    return saved, doc


def card_figure_links(doc):
    return sorted(c["figure"]["link"] for c in doc["cards"] if "figure" in c)


def test_economy_keeps_the_feedbacks_figure_and_releases_the_cards_without_theirs(tmp_path):
    saved, doc = capped_round(tmp_path, "economy", 1)
    assert len(doc["figures"]) == 1 and card_figure_links(doc) == []
    assert saved["cards"]["released"] == 3  # the cards go, without their figures
    assert any(w.startswith("2 card figure(s) left out") for w in saved["warnings"])


def test_economy_without_a_feedback_figure_keeps_one_card_figure(tmp_path):
    saved, doc = capped_round(tmp_path, "economy", 0)
    assert card_figure_links(doc) == [LINK] and not doc.get("figures")  # the first in release order
    assert any(w.startswith("1 card figure(s) left out") for w in saved["warnings"])
    assert "SEALED" not in json.dumps(saved["warnings"])


def test_a_card_asked_for_at_the_close_keeps_no_figure_beyond_economys_cap(tmp_path):
    """`close` releases a requested card (#109) by the same cap: the feedback's figure came first."""
    capped_round(tmp_path, "economy", 1, visual=False)
    rnd = capped_round.rnd
    asked = "vancomycin/meningitis/trough"
    ask(rnd, card("case", asked, topic="GEN-11", visual=VISUAL, figure=FIGURE), checked=(asked,))
    rnd.write("B.md", "Reflection verbatim")
    assert rnd.close()["cards"]["requested_now"] == 1
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert [c["fact"] for c in doc["cards"] if c["requested"]] == [asked]
    assert card_figure_links(doc) == []


def test_full_keeps_every_card_figure_beside_the_feedbacks(tmp_path):
    saved, doc = capped_round(tmp_path, "full", 1)
    assert len(doc["figures"]) == 1 and card_figure_links(doc) == [LINK, LINK + "-2"]
    assert not any("card figure(s) left out" in w for w in saved["warnings"])


# ---- the briefs ---------------------------------------------------------------------------------------


def test_the_rule_and_the_checker_brief_describe_card_figures():
    rule = Path(os.path.join(SKILL, "references", "standards_cards.md")).read_text(encoding="utf-8")
    assert "`visual`" in rule and "`figure`" in rule
    section = Path(os.path.join(SKILL, "references", "evidence_figures.md")).read_text(
        encoding="utf-8"
    )
    for words in ("`visual:`", "figure: none found", "(sign-in)", "back", "With Economy"):
        assert words in section, words
    rule = Path(os.path.join(SKILL, "references", "standards_cards_writing.md")).read_text(
        encoding="utf-8"
    )
    assert (
        "One figure with Economy" in rule and "A finding\nthe feedback teaches comes first" in rule
    )
