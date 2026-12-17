# SPDX-License-Identifier: MIT
"""One fact, one blank (issue #664, ADR 0039, rule 13): a card is one fact with one blank and an
optional `extra` on its back; the cards of one subject in one setting form a group, of which the
deck shows one a day; a statement listed for a rewrite comes back as single cards that lay it to
rest. A learner's older statements stay as they are."""

import json

from examples import cme
from test_cards import Q_KEYS, card, kit_q
from test_deck import core, round_card

STATEMENT = "In endocarditis, gentamicin {{c1::3 mg/kg}} {{c2::once daily}}."
REWRITE = [{"fact": "gentamicin/endocarditis", "topic": "HEME-01", "reason": "flagged"}]


def kit(*cards):
    return {"sealed_questions.md": Q_KEYS, "kit_questions.md": kit_q(*cards)}


# ---- the engine ---------------------------------------------------------------------------------


def test_a_statement_listed_for_a_rewrite_comes_back_as_single_new_cards():
    files = kit(
        card("rewrite", "gentamicin/endocarditis/dose"),
        card("rewrite", "gentamicin/endocarditis/trough"),
    )
    cards, found = cme.round_cards(files, rewrite=REWRITE)
    assert found == []
    assert [c["_replaces"] for c in cards] == ["gentamicin/endocarditis"] * 2
    # marked as an update, a split card is refused: it is a new card, not the statement's
    _, found = cme.round_cards(
        kit(card("rewrite", "gentamicin/endocarditis/dose", update="yes")), rewrite=REWRITE
    )
    assert len(found) == 1 and "split from a statement is a new card" in found[0]
    # a key under a statement the plan does not list is no rewrite
    _, found = cme.round_cards(kit(card("rewrite", "other/setting/dose")), rewrite=REWRITE)
    assert "not in the plan's cards_rewrite" in found[0]


def test_a_released_card_carries_its_extra_and_the_statement_it_replaces():
    c = {"extra": "  Why   it matters. ", "_replaces": "gentamicin/endocarditis"}
    out = cme.with_extra({"fact": "gentamicin/endocarditis/dose"}, c)
    assert out["extra"] == "Why it matters." and out["replaces"] == "gentamicin/endocarditis"
    assert "extra" not in cme.with_extra({}, {"extra": ""}) and "replaces" not in cme.with_extra(
        {}, {}
    )
    deck = cme.deck_card(dict(out, fact="gentamicin/endocarditis/dose"))
    assert deck["extra"] == "Why it matters." and deck["replaces"] == "gentamicin/endocarditis"
    assert "extra" not in cme.CARD_SHAPE and "replaces" not in cme.CARD_SHAPE


def test_the_anki_file_puts_extra_on_back_extra_before_the_source():
    row = cme.anki_text(
        [
            {
                "fact": "a/b/c",
                "cloze": "Give {{c1::x}}.",
                "context": "Ctx.",
                "extra": "Because y.",
                "source": "S",
                "date": "2024",
            }
        ]
    ).splitlines()[-1]
    assert row.split("\t")[1] == "Ctx. — Because y. — Source: S (2024)"


# ---- the deck page ------------------------------------------------------------------------------


def test_the_deck_shows_one_card_of_a_group_a_day(tmp_path):
    dose = round_card(1, fact="gentamicin/endocarditis/dose")
    trough = round_card(2, fact="gentamicin/endocarditis/trough")
    other = round_card(3, fact="vancomycin/meningitis/dose")
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      let cards = [%s, %s, %s].map((c, n) => DeckCore.fromRound(c, "2026-12-17", n));
      const day1 = DeckCore.queue(cards, "2026-12-17", set).map(c => c.fact);
      cards[0] = DeckCore.review(cards[0], 3, "2026-12-17", set);
      const after = DeckCore.queue(cards, "2026-12-17", set).map(c => c.fact);
      const day2 = DeckCore.queue(cards, "2026-12-18", set).map(c => c.fact);
      [day1, after, day2, cards.map(c => DeckCore.groupOf(c))]"""
        % (json.dumps(dose), json.dumps(trough), json.dumps(other)),
    )
    day1, after, day2, groups = out
    assert day1 == ["gentamicin/endocarditis/dose", "vancomycin/meningitis/dose"]
    assert after == ["vancomycin/meningitis/dose"]  # the trough waits for another day
    assert day2 == ["gentamicin/endocarditis/trough", "vancomycin/meningitis/dose"]
    assert groups == ["gentamicin/endocarditis"] * 2 + ["vancomycin/meningitis"]


def test_an_older_statement_and_a_new_card_share_their_group(tmp_path):
    old = dict(round_card(1, fact="gentamicin/endocarditis"), cloze=STATEMENT)
    new = round_card(2, fact="gentamicin/endocarditis/trough")
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      const cards = DeckCore.siblings(%s).concat([%s]).map((c, n) => DeckCore.fromRound(c, "2026-12-17", n));
      DeckCore.queue(cards, "2026-12-17", set).map(c => c.id)"""
        % (json.dumps(old), json.dumps(new)),
    )
    assert out == [cme.deck_card_id("gentamicin/endocarditis") + ".c1"]


def test_a_card_split_from_a_statement_lays_the_statement_to_rest(tmp_path):
    old = dict(round_card(1, fact="gentamicin/endocarditis"), cloze=STATEMENT)
    split = dict(
        round_card(2, session="S0002", fact="gentamicin/endocarditis/dose"),
        replaces="gentamicin/endocarditis",
        extra="Given with the penicillin.",
    )
    out = core(
        tmp_path,
        """
      const have = new Map(DeckCore.siblings(%s).map((c, n) => [c.id, DeckCore.fromRound(c, "2026-12-01", n)]));
      const first = DeckCore.mergeAll(have, %s, "2026-12-17", 0);
      for (const c of first) have.set(c.id, c);
      const again = DeckCore.mergeAll(have, %s, "2026-12-18", 0);
      [first.map(c => [c.fact, c.gone || null, c.extra]), again.length]"""
        % (json.dumps(old), json.dumps(split), json.dumps(split)),
    )
    first, again = out
    assert first[0] == ["gentamicin/endocarditis/dose", None, "Given with the penicillin."]
    assert sorted(f[1] for f in first[1:]) == ["2026-12-17", "2026-12-17"]  # both blanks gone
    assert again == 0  # read again, nothing changes
