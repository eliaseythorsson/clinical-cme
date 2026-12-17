# SPDX-License-Identifier: MIT
"""A card's source and its tagged guideline (rule 13, issue #132 item 2): the source is the card's
`guideline` where that guideline states the fact; when it does not, another reputable source is
allowed and the card says so openly, `source: X (not in <tag>)`. The lint checks the mark's form
in the author's card (blocking), `card_verdict` in the checker's verified source (out of form:
the checker goes back once), and the released card carries the checker's source, mark included,
to the deck's back and the Anki file. Statement cards are held to it like any card."""

import json
from pathlib import Path

import pytest

from examples import cme
from test_card_check import no_content
from test_cards import Q_CARDS, card, checked, kit_q, problems, with_cards
from test_work_folder import rnd  # noqa: F401  (the fixture)

TAG = "ESC hypertension 2024"
OTHER = "ESH 2023 hypertension guidelines, pregnancy section"
STATEMENT_FACT = "gentamicin/endocarditis/dose"  # one fact, one blank (#664)
STATEMENT = "In streptococcal endocarditis, gentamicin is given at {{c1::3 mg/kg}} IV."


@pytest.mark.parametrize(
    "source, guideline, said",
    [
        (OTHER, TAG, None),  # no mark: the tagged guideline itself, or nothing to say
        ("%s (not in %s)" % (OTHER, TAG), TAG, None),
        ("%s (Not in esc-hypertension-2024) — https://x.org" % OTHER, TAG, None),  # spelling
        ("%s (not in ESC ACS 2023)" % OTHER, TAG, "does not name the card's 'guideline' tag"),
        ("%s (not in %s)" % (OTHER, TAG), None, "names no guideline tag"),
        ("%s (not in %s) (not in %s)" % (OTHER, TAG, TAG), TAG, "more than one"),
        (None, None, None),
    ],
)
def test_the_not_in_mark_names_the_cards_own_tag(source, guideline, said):
    flaw = cme.not_in_flaw(source, guideline)
    assert (flaw is None) if said is None else (said in flaw)
    assert flaw is None or TAG not in flaw  # names no tag: it reaches the conversation


@pytest.mark.parametrize("fact, cloze", [(STATEMENT_FACT, STATEMENT), (None, None)])
def test_the_lint_accepts_a_mark_that_names_the_cards_tag(fact, cloze):
    extra = {"cloze": cloze} if cloze else {}
    c = card("Q1", fact or "ferritin/iron-deficiency/threshold", guideline=TAG, **extra)
    c = c.replace("source: BSG guideline", "source: %s (not in %s) BSG" % (OTHER, TAG))
    cards, found = problems(kq=kit_q(c))
    assert found == [] and "(not in %s)" % TAG in cards[0]["source"]


@pytest.mark.parametrize(
    "fact, cloze, guideline, mark, said",
    [
        (STATEMENT_FACT, STATEMENT, TAG, "ESC ACS 2023", "does not name the card's 'guideline'"),
        (None, None, TAG, "ESC ACS 2023", "does not name the card's 'guideline'"),
        (STATEMENT_FACT, STATEMENT, "none", TAG, "names no guideline tag"),
        (None, None, None, TAG, "names no guideline tag"),  # no guideline line at all
    ],
)
def test_a_mark_out_of_form_is_a_blocking_problem(fact, cloze, guideline, mark, said):
    extra = {"cloze": cloze} if cloze else {}
    c = card("Q1", fact or "ferritin/iron-deficiency/threshold", guideline=guideline, **extra)
    c = c.replace("source: BSG guideline", "source: %s (not in %s) BSG" % (OTHER, mark))
    _, found = problems(kq=kit_q(c))
    assert len(found) == 1 and said in found[0] and "card 1 (Q1)" in found[0]
    assert TAG not in found[0] and "ESC ACS" not in found[0]


def test_the_lint_command_blocks_a_mark_out_of_form(rnd):
    from test_keys import Q_KEYS

    c = card("Q1", STATEMENT_FACT, cloze=STATEMENT, guideline=TAG)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("kit_questions.md", kit_q(c.replace("BSG guideline", "BSG (not in ESC ACS 2023)")))
    r = rnd.run("keys", rnd.path, ok=False)
    assert r.returncode == 1
    assert any("(not in …)" in p for p in json.loads(r.stdout)["problems"])


# ---- the checker's verified source ----------------------------------------------------------------


@pytest.mark.parametrize(
    "source, guideline, want",
    [
        ("%s (not in %s)" % (OTHER, TAG), TAG, "verified"),
        (TAG + ", recommendation 4.2", TAG, "verified"),  # the tagged guideline states it
        ("%s (not in ESC ACS 2023)" % OTHER, TAG, None),
        ("%s (not in %s)" % (OTHER, TAG), "none", None),
    ],
)
def test_a_verified_source_whose_mark_names_another_tag_is_out_of_form(source, guideline, want):
    line = "## Cards\n\n- %s | verified | %s | 2023-06\n" % (STATEMENT_FACT, source)
    c = {"fact": STATEMENT_FACT, "guideline": guideline}
    v = cme.card_verdict(line, STATEMENT_FACT, c)
    assert v["verdict"] == want
    if want:
        assert v["source"] == source
    else:
        assert v["problem"] == "out of form"
        assert cme.card_checks([c], line)["out_of_form"] == 1  # the checker goes back once
        # without the card (the form of the line alone), it reads as verified
        assert cme.card_verdict(line, STATEMENT_FACT)["verdict"] == "verified"


def test_a_released_card_shows_the_checkers_source_with_its_mark_on_the_back(rnd):
    with_cards(rnd)
    rnd.write(
        "kit_questions.md",
        kit_q(card("Q1", "ferritin/iron-deficiency/threshold", guideline=TAG), Q_CARDS[1]),
    )
    marked = "%s (not in %s)" % (OTHER, TAG)
    checked(rnd)
    text = Path(rnd.p("evidence_questions.md")).read_text(encoding="utf-8")
    rnd.write(
        "evidence_questions.md",
        text
        + "- ferritin/iron-deficiency/threshold | verified | %s | 2023-06\n" % marked,  # the last
    )
    out = rnd.save()
    assert out["cards"]["released"] == 3 and no_content(json.dumps(out))
    cards = {
        c["fact"]: c for c in rnd.read_json("publish", "data", "sessions", "S0001.json")["cards"]
    }
    ferritin = cards["ferritin/iron-deficiency/threshold"]
    assert (ferritin["source"], ferritin["guideline"]) == (marked, TAG)
    rnd.write("B.md", "Reflection verbatim")
    anki = Path(rnd.close()["cards"]["anki"]).read_text(encoding="utf-8")
    assert "Source: %s (2023-06)" % marked in anki


def test_a_released_card_is_held_back_when_the_checkers_mark_names_another_tag(rnd):
    with_cards(rnd)
    rnd.write(
        "kit_questions.md",
        kit_q(card("Q1", "ferritin/iron-deficiency/threshold", guideline=TAG), Q_CARDS[1]),
    )
    checked(rnd)
    text = Path(rnd.p("evidence_questions.md")).read_text(encoding="utf-8")
    rnd.write(
        "evidence_questions.md",
        text
        + "- ferritin/iron-deficiency/threshold | verified | %s (not in ESC ACS 2023) | 2023\n"
        % OTHER,
    )
    out = rnd.save()
    assert out["cards"] == {"released": 2, "sealed": 0, "dropped": 0, "unchecked": 1}


def test_the_rule_and_the_checker_brief_say_so():
    from conftest import SKILL

    refs = Path(SKILL) / "references"
    rule = (refs / "standards_cards.md").read_text(encoding="utf-8")
    brief = (refs / "evidence_check.md").read_text(encoding="utf-8")
    assert "(not in <tag>)" in rule and "(not in <tag>)" in brief
    assert "The tagged guideline first" in brief
