"""Suggest (deck 1.2.0): on the back of any card the learner writes a line of what they think
belongs on it. The card stays in review; the summary lists the suggestion (fact key, tags, the
learner's text, the day); the close keeps it in the ledger; the next plan hands it to the author
on the card's `cards_rewrite` entry (`suggestion`); a saved round that was handed it does not get
it again unless the learner changes it; the rewrite, merged by the deck page, settles it."""
import json

from examples import cme, plan_options
from test_deck import SUMMARY, URL, close, core, page, page_round, round_card, round_files
from test_deck_feedback import HEME, flagged, ledger

DAY2 = "2026-11-05"


def suggested(fact, text, topic="HEME-01", on="2026-11-03"):
    return {"fact": fact, "topic": topic, "subtopic": None, "tags": [topic], "text": text, "on": on}


def plan(rnd):
    return cme.plan_round(cme.make_current(ledger(rnd)), plan_options(), cme.parse_date(DAY2))


def test_suggest_on_the_deck_page_keeps_the_card_in_review_and_the_summary_lists_it(tmp_path):
    files = round_files(tmp_path, {"S0001": [round_card(1)]})
    text = "  Add the maximum\n dose​: 4 g a day  "
    out = page(tmp_path, db={}, files=files,
               actions=["show-answer", "suggest", {"set": "suggest-text", "value": text}, "suggest-save"])
    card = out["db"]["cards/" + cme.deck_card_id("drug-1/setting/dose")]
    assert card["suggestion"] == {"text": "Add the maximum dose : 4 g a day", "on": "2026-11-28"}
    assert not card["suspended"] and not card["flag"]           # still in review
    sm = out["db"]["deck/summary"]
    assert sm["suggested"] == [{"fact": "drug-1/setting/dose", "topic": "HEME-01", "subtopic": None,
                                "text": "Add the maximum dose : 4 g a day", "on": "2026-11-28", "tags": ["HEME-01"]}]
    assert "4 g a day" in out["ids"]["suggested"]["text"] and out["ids"]["suggest"]["text"] == "Edit suggestion"
    # withdrawn: empty text clears it
    again = page(tmp_path, db=out["db"], files=files, actions=["show-answer", "suggest", "suggest-clear"])
    assert again["db"]["cards/" + cme.deck_card_id("drug-1/setting/dose")]["suggestion"] is None
    assert again["db"]["deck/summary"]["suggested"] == []


def test_a_suggestion_is_capped_and_a_rewrite_settles_it(tmp_path):
    out = core(tmp_path, """
      const c = DeckCore.fromRound(%s, "2026-11-01", 0);
      const s = DeckCore.suggest(c, "x".repeat(500), "2026-11-02");
      const r = DeckCore.merge(s, Object.assign({}, %s, {update: true, released: "2026-12-09", session: "S0009"}), "2026-11-10", 0);
      [s.suggestion.text.length, c.suggestion, r.suggestion]""" % (json.dumps(round_card(1)), json.dumps(round_card(1))))
    assert out == [300, None, None]


def test_the_close_hands_a_suggestion_to_the_next_plan_once(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    sm = dict(SUMMARY, suggested=[suggested(HEME, "Add: <b>only</b> in adults\x07"), {"fact": "Not a key", "text": "x"}],
              suspended=[])
    out = close(rnd, {"url": URL, "summary": sm})
    assert out["deck"]["suggestions"] == 1
    got = ledger(rnd)["deck"]["suggested"]
    assert list(got) == [HEME] and "<b>" not in got[HEME]["text"] and "\x07" not in got[HEME]["text"]
    p = plan(rnd)
    assert p["cards_rewrite"] == [{"fact": HEME, "reason": "suggested", "tags": ["HEME-01"], "topic": "HEME-01",
                                   "suggestion": got[HEME]["text"]}]
    # a rewrite of it is a known fact key and passes the lint like any rewrite
    st = cme.make_current(ledger(rnd))
    cme.deck_rewritten(st, "S0002", [], p)          # a saved round was handed it
    assert st["deck"]["suggested"] == {} and st["deck"]["suggest_done"] == {HEME: got[HEME]["text"]}
    assert "cards_rewrite" not in cme.plan_round(st, plan_options(), cme.parse_date(DAY2))
    # the next summary still lists the same text (the author let it be): not handed again
    cme.deck_feedback(st, sm, cme.parse_date(DAY2), "S0002")
    assert st["deck"]["suggested"] == {} and HEME in st["deck"]["suggest_done"]
    # changed by the learner: handed again
    cme.deck_feedback(st, dict(sm, suggested=[suggested(HEME, "Also the paediatric dose")]), cme.parse_date(DAY2), "S0003")
    assert st["deck"]["suggested"][HEME]["text"] == "Also the paediatric dose" and st["deck"]["suggest_done"] == {}
    # settled (the summary no longer lists it): nothing kept
    cme.deck_feedback(st, dict(sm, suggested=[]), cme.parse_date(DAY2), "S0004")
    assert st["deck"]["suggested"] == {} and st["deck"]["suggest_done"] == {}


def test_a_flagged_card_s_entry_carries_the_learner_s_suggestion(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    close(rnd, {"url": URL, "summary": dict(SUMMARY, suspended=flagged(HEME), suggested=[suggested(HEME, "Wrong unit")])})
    assert plan(rnd)["cards_rewrite"] == [{"fact": HEME, "reason": "flagged", "tags": ["HEME-01"], "suggestion": "Wrong unit"}]


def test_a_suggestion_whose_rewrite_is_on_its_way_is_not_asked_again(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    st = cme.make_current(ledger(rnd))
    st["deck"]["rewrite_sent"] = {HEME: "S0002"}
    cme.deck_feedback(st, dict(SUMMARY, suggested=[suggested(HEME, "x")]), cme.parse_date(DAY2), "S0002")
    assert st["deck"]["suggested"] == {}
