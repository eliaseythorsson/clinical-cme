# SPDX-License-Identifier: MIT
"""The day's cards come in one random order: reviews, overdue and new cards mixed, the same all day
and another the next. The other tests of the deck get the cards unshuffled (`unshuffled` in the two
harnesses), so that they may name the first card; these set CME_SHUFFLE and see the real order.
Each runs on Folio and on the older deck page."""

import json

import pytest

import folio
import test_deck
from test_deck import round_card

MAKE = """
  const set = DeckCore.settings(null), day = "2026-12-28";
  const ids = (list) => list.map(c => c.id);
  const card = (id, more) =>
    Object.assign({id, state: "new", cloze: "a {{c1::b}}", released: "2026-12-27", session: "S0001"}, more);
  const many = (k, p, more) => Array.from({length: k}, (_, n) => card(p + n, Object.assign({n}, more)));
  const seen = (due) => ({state: "review", due, last: "2026-12-01", log: [["2026-12-01", 3, 0, 9]]});
"""


@pytest.fixture(params=["folio", "deck"])
def value(request, tmp_path, monkeypatch):
    monkeypatch.setenv("CME_SHUFFLE", "1")
    core = folio.core if request.param == "folio" else test_deck.core
    return lambda snippet: core(tmp_path, MAKE + snippet)


def test_reviews_overdue_and_new_cards_are_mixed(value):
    out = value("""
      const cards = many(10, "late", seen("2026-12-20")).concat(many(10, "due", seen(day)), many(10, "new"));
      ids(DeckCore.queue(cards, day, set))""")
    assert len(set(out)) == 30
    kinds = [i.rstrip("0123456789") for i in out]
    # three blocks would change kind twice
    assert sum(a != b for a, b in zip(kinds, kinds[1:])) > 8
    for kind in ("late", "due", "new"):
        mine = [i for i in out if i.startswith(kind)]
        assert mine != sorted(mine)


def test_the_order_stays_all_day_whatever_is_reviewed_and_changes_the_next(value):
    left, whole, other, next_day = value("""
      let cards = many(6, "due", seen(day)).concat(many(30, "new"));     // twice the day's allowance
      const whole = ids(DeckCore.queue(cards, day, set)), left = [];
      const other = ids(DeckCore.queue(cards.slice().reverse(), day, set));   // read in another order
      const next = ids(DeckCore.queue(cards, "2026-12-29", set));
      for (let q; (q = DeckCore.queue(cards, day, set)).length;) {
        left.push(q[0].id);
        cards = cards.map(c => c.id === q[0].id ? DeckCore.review(c, 3, day, set) : c);
      }
      [left, whole, other, next]""")
    assert left == whole == other and len(whole) == 6 + 15
    today, tomorrow = ([i for i in q if i.startswith("due")] for q in (whole, next_day))
    assert sorted(today) == sorted(tomorrow) and today != tomorrow


def test_a_card_rated_again_still_comes_last(value):
    first, after = value("""
      let cards = many(6, "due", seen(day)).concat(many(6, "new"));
      const first = DeckCore.queue(cards, day, set)[0].id;
      cards = cards.map(c => c.id === first ? DeckCore.review(c, 1, day, set) : c);
      [first, ids(DeckCore.queue(cards, day, set))]""")
    assert len(after) == 12 and after[-1] == first


def test_the_allowance_takes_gap_cards_then_older_ones_and_chance_within_a_day(value):
    out = value("""
      const cards = many(20, "old", {released: "2026-12-26"}).concat(
        many(20, "young"), many(3, "gap", {from_gap: true}),
        many(5, "past", {backfill: true, released: "2026-11-01"}));
      ids(DeckCore.queue(cards, day, set))""")
    assert len(out) == 15 and {"gap0", "gap1", "gap2"} < set(out)
    old = {i for i in out if i.startswith("old")}
    assert len(old) == 12 and old != {"old%d" % n for n in range(12)}
    assert set(out[:3]) != {"gap0", "gap1", "gap2"}  # taken first, not shown first


def test_the_first_card_differs_from_day_to_day(value):
    firsts = value("""
      const cards = many(8, "due", seen("2026-12-01"));
      Array.from({length: 200}, (_, k) => DeckCore.queue(cards, FSRS.addDays(day, k), set)[0].id)""")
    # each of eight about 25 times in 200 days
    assert len(set(firsts)) == 8 and max(map(firsts.count, set(firsts))) < 50


def test_only_the_harness_leaves_the_cards_unshuffled(tmp_path, monkeypatch):
    snippet = """
      const cards = %s.map((c, n) => DeckCore.fromRound(c, "2026-12-28", n));
      DeckCore.queue(cards, "2026-12-28", DeckCore.settings(null)).map(c => c.id)""" % json.dumps(
        [round_card(n) for n in range(9)]
    )
    written = [round_card(n)["id"] for n in range(9)]
    for core in (folio.core, test_deck.core):
        monkeypatch.delenv("CME_SHUFFLE", raising=False)
        assert core(tmp_path, snippet) == written
        monkeypatch.setenv("CME_SHUFFLE", "1")
        shuffled = core(tmp_path, snippet)
        assert shuffled != written and sorted(shuffled) == sorted(written)
