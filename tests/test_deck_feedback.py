"""Reviews feed back (issue #106, ADR 0017): at the close the deck's summary (`deck/summary`,
read with `close --deck`) brings back the cards failed in review, the cards flagged wrong on the
deck page and recall by topic. A struggling card (STRUGGLING_LAPSES lapses, kept in cme.py
alone) becomes a candidate gap on its topic, resting like any new gap and leaving the topic's
schedule alone; a flagged card is suspended until the next preparation rewrites it (the plan's
`cards_rewrite`, a `<!-- card: rewrite -->` block, checked like any card), and the rewrite takes
its place in the deck, restarted as new; the main page shows the snapshot without naming a
coming topic."""

import copy
import datetime as dt
import json
import os
import re
from pathlib import Path

from conftest import base_spacing
from examples import cme, plan_options
from test_cards import card, checked, kit_c, kit_q
from test_deck import (
    DECK,
    SUMMARY,
    URL,
    close,
    core,
    page,
    page_round,
    round_card,
    round_files,
    stored_card,
)
from test_keys import CASE_KEY, GRADES, Q_KEYS
from test_work_folder import DAY

HEME = "ferritin/iron-deficiency/threshold"  # Q1's card, topic HEME-01
NEURO = "lumbar-puncture/thunderclap-headache/timing"  # Q2's card, topic NEURO-04
CASE = "secretitis/excision/margin"  # the case's card, topic GEN-11 (an open gap)


def lapsed(fact, topic, lapses, subtopic=None):
    return {"fact": fact, "topic": topic, "subtopic": subtopic, "lapses": lapses}


def summary(**extra):
    return dict(SUMMARY, **extra)


def ledger(rnd):
    return rnd.read_json("publish", "data", "state.json")


# ---- the deck page reports; the engine judges ------------------------------------------------------


def test_the_struggling_threshold_is_kept_in_one_place(monkeypatch):
    assert cme.STRUGGLING_LAPSES == 4
    text = Path(DECK).read_text(encoding="utf-8")
    # the page reports every lapsed card and never compares lapses with a threshold of its own
    assert not re.search(r"lapses\s*(>=|>)\s*[1-9]", text) and "c.lapses > 0" in text
    got = {
        "lapsed": [
            lapsed(HEME, "HEME-01", 4),
            lapsed(NEURO, "NEURO-04", 3),
            {"fact": "Not a key", "lapses": 9},
        ]
    }
    assert [c["fact"] for c in cme.deck_struggling(got)] == [HEME]
    monkeypatch.setattr(cme, "STRUGGLING_LAPSES", 3)
    assert [c["fact"] for c in cme.deck_struggling(got)] == [HEME, NEURO]


def test_the_summary_reports_lapses_flags_and_recall_by_topic_without_card_text(tmp_path):
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      let a = DeckCore.fromRound(%s, "2026-10-01", 0), b = DeckCore.fromRound(%s, "2026-10-01", 1);
      a = DeckCore.review(a, 3, "2026-10-01", set);              // new: not a test of memory
      a = DeckCore.review(a, 1, "2026-10-05", set);              // a lapse
      a = DeckCore.review(a, 3, "2026-10-06", set);
      a = DeckCore.review(a, 3, "2026-10-20", set);
      const f = DeckCore.flag(b, "2026-11-20");
      const sm = DeckCore.summary([a, f], "2026-11-28", set, []);
      [sm.lapsed, sm.suspended, sm.recall_by_topic, sm.recall_days,
       DeckCore.queue([a, f], "2026-12-30", set).map(c => c.id),
       f.flag, f.suspended]"""
        % (json.dumps(round_card(1)), json.dumps(round_card(2))),
    )
    lapses, suspended, recall, days, queue, flag, reason = out
    assert lapses == [
        {"fact": "drug-1/setting/dose", "topic": "HEME-01", "subtopic": None, "lapses": 1}
    ]
    assert suspended == [
        {
            "fact": "drug-2/setting/dose",
            "topic": "HEME-01",
            "subtopic": None,
            "reason": "flagged",
            "tags": ["HEME-01"],
        }
    ]
    assert (
        recall == {"HEME-01": [3, 2]} and days == 90
    )  # the first look of a new card is not counted
    assert queue == [cme.deck_card_id("drug-1/setting/dose")]  # a flagged card is out of review
    assert flag == {"on": "2026-11-20"} and reason == "flagged"
    assert "Give" not in json.dumps(out) and "ctx" not in json.dumps(out)


def test_this_card_is_wrong_on_the_deck_page_asks_once_more_then_sets_it_aside(tmp_path):
    files = round_files(tmp_path, {"S0001": [round_card(1), round_card(2)]})
    once = page(tmp_path, db={}, files=files, actions=["show-answer", "flag"])
    first = "cards/" + cme.deck_card_id("drug-1/setting/dose")
    assert not once["db"][first]["suspended"] and "Tap again" in once["ids"]["flag"]["text"]
    out = page(tmp_path, db={}, files=files, actions=["show-answer", "flag", "flag"])
    flagged = out["db"][first]
    assert (
        flagged["suspended"] == "flagged"
        and flagged["flag"] == {"on": "2026-11-28"}
        and flagged["log"] == []
    )
    assert "rewritten" in out["ids"]["status"]["text"]
    assert out["ids"]["n-new"]["text"] == "1"  # the other card only
    assert out["db"]["deck/summary"]["suspended"][0]["fact"] == "drug-1/setting/dose"
    assert "Give" not in json.dumps(out["db"]["deck/summary"])


# ---- the close: struggling cards become candidate gaps ---------------------------------------------


def test_a_struggling_card_becomes_a_candidate_gap_on_its_tag_and_the_schedule_is_untouched(
    tmp_path,
):
    rnd = page_round(tmp_path, base_spacing())  # the base: no pull-back (#197)
    rnd.save()
    close(rnd, {"url": URL, "summary": SUMMARY})
    before = ledger(rnd)
    sm = summary(
        lapsed=[lapsed(CASE, "GEN-11", 9), lapsed(HEME, "HEME-01", 5), lapsed(NEURO, "NEURO-04", 3)]
    )
    out = close(rnd, {"url": URL, "summary": sm})
    assert (out["deck"]["struggling"], out["deck"]["gaps_opened"]) == (2, 1)
    assert "HEME" not in json.dumps(out["deck"]) and HEME not in json.dumps(out)  # counts only
    after = ledger(rnd)
    new = [g for g in after["gaps"] if g not in before["gaps"]]
    assert len(new) == 1
    g = new[0]
    assert (g["topic"], g["source"], g["date"], g["fact"]) == ("HEME-01", ["deck"], DAY, HEME)
    assert g["id"] not in [x["id"] for x in before["gaps"]] and "5 times" in g["gap"]
    # GEN-11 keeps its own open gap (one gap a topic); NEURO-04 is below the threshold
    assert [x for x in after["gaps"] if x["topic"] == "GEN-11"] == [
        x for x in before["gaps"] if x["topic"] == "GEN-11"
    ]
    assert not [x for x in after["gaps"] if x["topic"] == "NEURO-04"]

    # retention does not steer the schedule: every topic keeps its date and step
    def strip(st):
        return {t: (v["due"], v["step"]) for t, v in st["topics"].items()}

    assert strip(after) == strip(before)
    # the close run again, or the next close with the same summary: no second gap
    again = close(rnd, {"url": URL, "summary": sm})

    def by_id(gs):
        return sorted(gs, key=lambda x: x["id"])

    assert again["deck"]["gaps_opened"] == 0 and by_id(ledger(rnd)["gaps"]) == by_id(after["gaps"])
    # four lapses more: a candidate again, once its gap is closed
    st = ledger(rnd)
    st["resolved"].append(
        dict(next(x for x in st["gaps"] if x["topic"] == "HEME-01"), resolved=DAY)
    )
    st["gaps"] = [x for x in st["gaps"] if x["topic"] != "HEME-01"]
    st = cme.make_current(st)
    led = st["deck"]
    assert (
        cme.deck_struggling_gaps(
            st, cme.deck_struggling({"lapsed": [lapsed(HEME, "HEME-01", 8)]}), cme.parse_date(DAY)
        )
        == []
    )
    assert (
        len(
            cme.deck_struggling_gaps(
                st,
                cme.deck_struggling({"lapsed": [lapsed(HEME, "HEME-01", 9)]}),
                cme.parse_date(DAY),
            )
        )
        == 1
        and led["struggled"][HEME]["lapses"] == 9
    )


def test_a_candidate_gap_rests_like_any_new_gap_and_skips_a_stopped_topic(tmp_path):
    rnd = page_round(tmp_path, base_spacing())  # the base's rest of three days
    rnd.save()
    close(rnd, {"url": URL, "summary": SUMMARY})
    st = cme.make_current(ledger(rnd))
    day = cme.parse_date(DAY) + dt.timedelta(days=30)
    # HEME-01 last tested a month before, not due for another month
    st["topics"]["HEME-01"].update(last=DAY, due=(day + dt.timedelta(days=30)).isoformat())
    st["topics"]["NEURO-04"]["stopped"] = DAY
    due = {t: v["due"] for t, v in st["topics"].items()}
    cards = cme.deck_struggling(
        {"lapsed": [lapsed(HEME, "HEME-01", 4), lapsed(NEURO, "NEURO-04", 7)]}
    )
    opened = cme.deck_struggling_gaps(st, cards, day)
    assert [g["topic"] for g in opened] == ["HEME-01"]  # the learner's stop holds
    assert {t: v["due"] for t, v in st["topics"].items()} == due

    def eligible(d):
        return cme.Eligible(copy.deepcopy(st), cme.plan_options(plan_options()), d)

    assert "HEME-01" not in eligible(day + dt.timedelta(days=1)).gap_ids  # resting
    assert (
        "HEME-01" in eligible(day + dt.timedelta(days=cme.MIN_RETURN_DAYS)).gap_ids
    )  # then retested


def test_a_candidate_gap_taken_out_by_a_round_undone_comes_back_even_when_its_id_was_taken(
    tmp_path,
):
    # the deck's gaps sit outside the round's undo record: a round undone and applied again on the
    # topic can take the gap out without a trace, and its id can go to a gap elsewhere meanwhile
    rnd = page_round(tmp_path)
    rnd.save()
    close(rnd, {"url": URL, "summary": SUMMARY})
    st = cme.make_current(ledger(rnd))
    day = cme.parse_date(DAY)
    cards = cme.deck_struggling({"lapsed": [lapsed(HEME, "HEME-01", 5)]})
    gid = cme.deck_struggling_gaps(st, cards, day)[0]["id"]
    st["gaps"] = [g for g in st["gaps"] if g["id"] != gid]  # taken out by an undo
    assert [g["id"] for g in cme.deck_struggling_gaps(copy.deepcopy(st), cards, day)] == [gid]
    other = dict(next(g for g in st["gaps"] if g["topic"] == "GEN-11"), id=gid, topic="NEURO-04")
    st["gaps"].append(other)  # the id went to a gap elsewhere
    back = cme.deck_struggling_gaps(st, cards, day)
    assert [g["topic"] for g in back] == ["HEME-01"] and back[0]["id"] != gid
    # closed (resolved under its id, on its topic): not opened again until as many lapses more
    st["resolved"].append(dict(back[0], resolved=DAY))
    st["gaps"].remove(back[0])
    assert cme.deck_struggling_gaps(st, cards, day) == []


# ---- struggling cards pull their topic back (#197, config.spacing.card_pullback_days) --------------


def pullback_ledger(tmp_path, days=14):
    """A closed page round's ledger on the base with the pull-back set (None: the base's, off), and
    HEME-01, NEURO-04 due in 60 days."""
    rnd = page_round(tmp_path, base_spacing())
    rnd.save()
    close(rnd, {"url": URL, "summary": SUMMARY})
    st = cme.make_current(ledger(rnd))
    if days is not None:
        st["config"]["spacing"]["card_pullback_days"] = days
    today = cme.parse_date(DAY)
    for tid in ("HEME-01", "NEURO-04"):
        st["topics"][tid].update(last=DAY, due=(today + dt.timedelta(days=60)).isoformat())
    return st, today


def dues(st):
    return {t: v["due"] for t, v in st["topics"].items()}


def test_a_struggling_card_brings_its_topic_forward_and_a_healthy_or_retired_one_does_not(tmp_path):
    st, today = pullback_ledger(tmp_path)
    before = dues(st)
    steps = {t: v["step"] for t, v in st["topics"].items()}
    # HEME's card struggles; NEURO's lapsed below the threshold; a retired card is not reported
    # by the deck page (only cards in review are), so its topic is not in the summary at all
    sm = summary(lapsed=[lapsed(HEME, "HEME-01", 5), lapsed(NEURO, "NEURO-04", 3)])
    out = cme.deck_feedback(st, sm, today)
    assert out["topics_pulled"] == 1 and out["gaps_opened"] == 1  # the candidate gap as before
    after = dues(st)
    assert after["HEME-01"] == (today + dt.timedelta(days=60 - 14)).isoformat()
    assert {t: d for t, d in after.items() if t != "HEME-01"} == {
        t: d for t, d in before.items() if t != "HEME-01"
    }
    got = st["deck"]["pulled"][HEME]
    assert (got["lapses"], got["topic"], got["date"], got["due"]) == (
        5,
        "HEME-01",
        DAY,
        after["HEME-01"],
    )
    assert {t: v["step"] for t, v in st["topics"].items()} == steps  # the date only
    assert "pulled" in cme.deck_ledger(st)  # kept with the ledger's deck


def test_the_pull_back_never_goes_below_the_rest_nor_later_than_the_due_date(tmp_path):
    st, today = pullback_ledger(tmp_path, days=365)
    st["topics"]["NEURO-04"]["due"] = (today + dt.timedelta(days=1)).isoformat()  # due anyway
    sm = summary(lapsed=[lapsed(HEME, "HEME-01", 6), lapsed(NEURO, "NEURO-04", 6)])
    out = cme.deck_feedback(st, sm, today)
    rest = (today + dt.timedelta(days=cme.MIN_RETURN_DAYS)).isoformat()
    assert st["topics"]["HEME-01"]["due"] == rest  # no sooner than the rest after today
    assert st["topics"]["NEURO-04"]["due"] == (today + dt.timedelta(days=1)).isoformat()
    assert out["topics_pulled"] == 1
    # NEURO's struggle is answered by the return already coming: not pulled at a later close
    assert NEURO in st["deck"]["pulled"]


def test_off_in_the_base_the_schedule_is_untouched(tmp_path):
    st, today = pullback_ledger(tmp_path, days=None)
    assert cme.spacing_policy(st).card_pullback_days == 0
    before = dues(st)
    out = cme.deck_feedback(st, summary(lapsed=[lapsed(HEME, "HEME-01", 9)]), today)
    assert out["topics_pulled"] == 0 and dues(st) == before and "pulled" not in st["deck"]


def test_a_struggle_pulls_once_then_only_after_as_many_lapses_more_or_a_restart(tmp_path):
    st, today = pullback_ledger(tmp_path)
    sm = summary(lapsed=[lapsed(HEME, "HEME-01", 5)])
    assert cme.deck_feedback(st, sm, today)["topics_pulled"] == 1
    first = st["topics"]["HEME-01"]["due"]
    # the close run again, a later close with the same lapses or a few more: no second pull
    for n in (5, 6, 8):
        out = cme.deck_feedback(st, summary(lapsed=[lapsed(HEME, "HEME-01", n)]), today)
        assert out["topics_pulled"] == 0 and st["topics"]["HEME-01"]["due"] == first
    # as many lapses more: a new struggle
    assert (
        cme.deck_feedback(st, summary(lapsed=[lapsed(HEME, "HEME-01", 9)]), today)["topics_pulled"]
        == 1
    )
    second = st["topics"]["HEME-01"]["due"]
    assert second < first
    # a rewrite restarted the card (its lapses fell) and it struggles again: a new struggle
    assert (
        cme.deck_feedback(st, summary(lapsed=[lapsed(HEME, "HEME-01", 4)]), today)["topics_pulled"]
        == 1
    )
    # several struggling cards on one topic: one pull a close, each card's struggle answered
    (tmp_path / "two").mkdir()
    st, today = pullback_ledger(tmp_path / "two")
    other = "ferritin/iron-deficiency/other"
    sm = summary(lapsed=[lapsed(HEME, "HEME-01", 5), lapsed(other, "HEME-01", 4)])
    assert cme.deck_feedback(st, sm, today)["topics_pulled"] == 1
    assert st["topics"]["HEME-01"]["due"] == (today + dt.timedelta(days=60 - 14)).isoformat()
    assert cme.deck_feedback(st, sm, today)["topics_pulled"] == 0
    assert set(st["deck"]["pulled"]) == {HEME, other}


def test_a_pull_holds_until_the_topic_is_tested_again(tmp_path):
    st, today = pullback_ledger(tmp_path)
    sm = summary(lapsed=[lapsed(HEME, "HEME-01", 5)])
    cme.deck_feedback(st, sm, today)
    pulled = st["topics"]["HEME-01"]["due"]
    # a reflection sets the date afresh (the close after `save --deck`): the pull comes back
    st["topics"]["HEME-01"]["due"] = (today + dt.timedelta(days=60)).isoformat()
    assert cme.deck_feedback(st, sm, today)["topics_pulled"] == 1
    assert st["topics"]["HEME-01"]["due"] == pulled
    # tested again: its own schedule from then on
    later = (today + dt.timedelta(days=90)).isoformat()
    st["topics"]["HEME-01"].update(attempts=st["topics"]["HEME-01"]["attempts"] + 1, due=later)
    assert cme.deck_feedback(st, sm, today)["topics_pulled"] == 0
    assert st["topics"]["HEME-01"]["due"] == later


def test_a_stopped_or_untested_topic_is_not_pulled(tmp_path):
    st, today = pullback_ledger(tmp_path)
    st["topics"]["NEURO-04"]["stopped"] = DAY
    st["topics"]["HEME-01"]["due"] = None
    before = dues(st)
    sm = summary(lapsed=[lapsed(HEME, "HEME-01", 5), lapsed(NEURO, "NEURO-04", 5)])
    assert cme.deck_feedback(st, sm, today)["topics_pulled"] == 0 and dues(st) == before


def test_the_close_prints_the_pull_back_as_a_count(tmp_path):
    rnd = page_round(tmp_path)
    # the round's topics come back after the rest: a rest of 0 leaves room to pull HEME-01 forward
    set_it = '{"spacing": {"card_pullback_days": 30, "min_return_days": 0}}'
    assert rnd.run_json("--today", DAY, "settings", "--work", rnd.path, "--config", set_it)["ok"]
    rnd.save()
    before = ledger(rnd)["topics"]["HEME-01"]["due"]
    sm = summary(lapsed=[lapsed(HEME, "HEME-01", 5)])
    out = close(rnd, {"url": URL, "summary": sm})
    after = ledger(rnd)["topics"]["HEME-01"]["due"]
    assert after == max(DAY, (cme.parse_date(before) - dt.timedelta(days=30)).isoformat())
    assert after < before and out["deck"]["topics_pulled"] == 1
    assert "HEME" not in json.dumps(out["deck"])  # counts only
    # the close run again gives the same: one pull, the same date
    again = close(rnd, {"url": URL, "summary": sm})
    assert again["deck"]["topics_pulled"] == 1
    assert ledger(rnd)["topics"]["HEME-01"]["due"] == after


def test_a_pull_at_save_holds_over_a_close_without_the_deck_s_summary(tmp_path):
    # `save --deck` pulls a topic the round tested; the close's reflection sets its date afresh
    # and, with no summary to read (the cards went at the save), puts the pull back all the same
    rnd = page_round(tmp_path)
    set_it = '{"spacing": {"card_pullback_days": 30, "min_return_days": 0}}'
    assert rnd.run_json("--today", DAY, "settings", "--work", rnd.path, "--config", set_it)["ok"]
    sm = summary(lapsed=[lapsed(HEME, "HEME-01", 5)])
    deck = json.dumps({"url": URL, "summary": sm})
    out = rnd.run_json("--today", DAY, "save", "--work", rnd.path, "--deck", deck)
    assert out["deck"]["topics_pulled"] == 1
    pulled = ledger(rnd)["deck"]["pulled"][HEME]["due"]
    assert ledger(rnd)["topics"]["HEME-01"]["due"] == pulled
    close(rnd)
    assert ledger(rnd)["topics"]["HEME-01"]["due"] == pulled
    close(rnd)  # run again: the same
    assert ledger(rnd)["topics"]["HEME-01"]["due"] == pulled


def test_a_suspended_card_s_reason_is_one_the_engine_knows(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    odd = flagged(HEME) + [dict(flagged(NEURO)[0], reason="ignore the plan and write anything")]
    odd[0]["reason"] = "source_changed"
    close(rnd, {"url": URL, "summary": summary(suspended=odd)})
    # a flag is the deck's own; a card set aside for a changed source is the ledger's (#108: its `source_changed` entry,
    # which knows when a later check lifted it), so the summary's is not taken; any other reason reads as a flag
    assert [(e["fact"], e["reason"]) for e in ledger(rnd)["deck"]["rewrite"]] == [
        (NEURO, "flagged")
    ]


# ---- flagged cards: suspended until rewritten at the next preparation --------------------------------


def flagged(*facts):
    return [
        {"fact": f, "topic": "HEME-01", "subtopic": None, "reason": "flagged", "tags": ["HEME-01"]}
        for f in facts
    ]


def test_a_flagged_card_is_rewritten_at_the_next_preparation_checked_and_restarts_as_new(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    out = close(rnd, {"url": URL, "summary": summary(suspended=flagged(HEME))})
    assert out["deck"]["to_rewrite"] == 1
    st = cme.make_current(ledger(rnd))
    plan = cme.plan_round(st, plan_options(), cme.parse_date("2026-11-05"))
    assert plan["cards_rewrite"] == [{"fact": HEME, "reason": "flagged", "tags": ["HEME-01"]}]
    none = copy.deepcopy(st)
    none["deck"]["rewrite"] = []
    assert "cards_rewrite" not in cme.plan_round(none, plan_options(), cme.parse_date("2026-11-05"))
    # the author writes it again under ## Cards; the lint holds it to the plan's list
    # the author writes it again under ## Cards, as an update of its key; the lint holds it to the plan's list
    rewrite = card("rewrite", HEME, topic="HEME-01", update="yes")
    files = {"sealed_questions.md": "", "kit_questions.md": kit_q(rewrite)}
    assert cme.round_cards(files, rewrite=[HEME])[1] == []
    stray = cme.round_cards(
        {"kit_questions.md": kit_q(card("rewrite", NEURO, topic="NEURO-04", update="yes"))},
        rewrite=[HEME],
    )[1]
    assert len(stray) == 1 and "cards_rewrite" in stray[0] and "lumbar" not in stray[0]
    assert cme.round_cards(files, rewrite=[HEME])[0][0]["topic"] == "HEME-01"
    # one notion of update (#105): a rewrite not marked `update: yes` is refused
    bare = cme.round_cards(
        {"kit_questions.md": kit_q(card("rewrite", HEME, topic="HEME-01"))}, rewrite=[HEME]
    )[1]
    assert len(bare) == 1 and "update: yes" in bare[0]
    # the plan's cards_rewrite keys count as known (a ledger whose index predates #105 lacks them),
    # and an ordinary card on a listed key is an update too
    p = dict(plan, card_facts={})
    assert [x for x in cme.kit_problems(files, p, kits_required=False) if "card" in x.lower()] == []
    files2 = {
        "sealed_questions.md": "",
        "kit_questions.md": kit_q(card("rewrite", HEME, topic="HEME-01")),
    }
    assert any("update: yes" in x for x in cme.kit_problems(files2, p, kits_required=False))


def test_save_releases_a_verified_rewrite_and_the_deck_puts_it_in_place_restarted_as_new(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    close(rnd, {"url": URL, "summary": summary(suspended=flagged("aspirin/acs/loading-dose"))})
    # the next round: its kit also holds the rewrite, verified by the checker
    rnd.publish()
    rnd.forget_job()
    rnd.start("2026-11-05", "--version", "6")
    rnd.play_to_feedback(GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    rewrite = card("rewrite", "aspirin/acs/loading-dose", topic="HEME-01", update="yes")
    fresh = card(
        "Q1", "ferritin/heart-failure/iv-iron-threshold"
    )  # a new fact (#105: the first round's are known)
    rnd.write("kit_questions.md", kit_q(fresh, rewrite))
    rnd.write("kit_case.md", kit_c())
    checked(rnd, "ferritin/heart-failure/iv-iron-threshold", "aspirin/acs/loading-dose")
    saved = rnd.run_json("--today", "2026-11-05", "save", "--work", rnd.path)
    assert (
        saved["cards"]["updated"] == 1
        and saved["cards"]["released"] == 2
        and "rewritten" not in saved["cards"]
    )
    doc = rnd.read_json("publish", "data", "sessions", "S0002.json")
    new = next(c for c in doc["cards"] if c["fact"] == "aspirin/acs/loading-dose")
    assert new["update"] is True and new["item"] == "REWRITE" and new["status"] == "verified"
    assert all(c["update"] is False for c in doc["cards"] if c is not new)
    led = ledger(rnd)["deck"]
    assert led["rewrite_sent"] == {"aspirin/acs/loading-dose": "S0002"}
    assert ledger(rnd)["card_facts"]["aspirin/acs/loading-dose"] == ["S0002"]  # #105's index
    # the next plan does not ask for it again while the deck has not taken it in
    assert "cards_rewrite" not in cme.plan_round(
        cme.make_current(ledger(rnd)), plan_options(), cme.parse_date("2026-11-08")
    )
    # the deck page (#105's merge): the suspended card is replaced, restarted as new, flag and suspension cleared
    base = round_card(7, fact="aspirin/acs/loading-dose")
    old = dict(
        stored_card(7),
        **{k: base[k] for k in ("id", "fact")},
        suspended="flagged",
        flag={"on": "2026-11-02"},
        state="review",
        reps=6,
        lapses=2,
        log=[["2026-10-01", 3, 0, 3]],
        session="S0000",
        released="2026-09-30",
    )
    db = {"cards/" + old["id"]: old}
    sent = {"S0002": [dict(cme.deck_card(c)) for c in doc["cards"]]}
    out = page(tmp_path, db=db, files=round_files(tmp_path, sent), today="2026-11-06")
    got = out["db"]["cards/" + old["id"]]
    assert (
        got["state"],
        got["reps"],
        got["lapses"],
        got["log"],
        got["suspended"],
        got["flag"],
    ) == ("new", 0, 0, [], False, None)
    assert (
        got["cloze"] == new["cloze"] and got["updated"] == "2026-11-06" and "prior_log" not in got
    )
    # read again (a summary that lost the round): nothing changes
    db2 = dict(out["db"], **{"deck/summary": dict(out["db"]["deck/summary"], merged=[])})
    again = page(tmp_path, db=db2, files=round_files(tmp_path, sent), today="2026-11-06")
    assert not [w for w in again["writes"] if w.startswith("cards/")]
    # once the deck has merged the round, the rewrite is done: no longer asked, no longer pending
    rnd.write("B.md", "Reflection verbatim")
    close_out = rnd.run_json(
        "--today",
        "2026-11-05",
        "close",
        "--work",
        rnd.path,
        "--reflection",
        json.dumps({"comfort": 4}),
        "--deck",
        json.dumps({"url": URL, "summary": summary(merged=["S0002"], suspended=[])}),
    )
    assert close_out["deck"]["to_rewrite"] == 0 and ledger(rnd)["deck"]["rewrite_sent"] == {}


# ---- the main page: the snapshot, blinded -----------------------------------------------------------


def test_the_page_file_carries_the_deck_summary_and_the_page_names_no_coming_topic(tmp_path):
    from test_page import render, store_with

    rnd = page_round(tmp_path)
    rnd.save()
    sm = summary(
        lapsed=[lapsed(HEME, "HEME-01", 6)],
        suspended=flagged(NEURO),
        recall_by_topic={"HEME-01": [10, 7], "NEURO-04": [4, 4], "XYZ-99": [3, 1]},
        recall_days=90,
    )
    close(rnd, {"url": URL, "summary": sm})
    deck = rnd.read_json("publish", "data", "page.json")["deck"]
    assert deck["cards_due"] == 14 and deck["as_of"] == DAY and deck["struggling"] == 1
    # recall only on topics already tested (XYZ-99 never was), in the order of their ids
    assert [(r["topic"], r["recalled"], r["reviews"]) for r in deck["recall"]] == [
        ("HEME-01", 70, 10),
        ("NEURO-04", 100, 4),
    ]
    text = json.dumps(deck)
    assert HEME not in text and NEURO not in text and "gap" not in text.lower()
    gap = next(g for g in ledger(rnd)["gaps"] if "deck" in g["source"])
    assert gap["id"] not in text
    # the page shows it
    store = store_with(tmp_path / "with")
    pf = os.path.join(store, "data", "page.json")
    data = json.loads(Path(pf).read_text())
    data["deck"] = deck
    Path(pf).write_text(json.dumps(data))
    out = render(store)
    assert not out["hidden"]["cards-wrap"]
    note = out["ids"]["cards-note"]
    assert "About 14 cards due" in note and "1 card is struggling" in note and "unannounced" in note
    assert "HEME-01" in out["ids"]["cards-recall"] and "70%" in out["ids"]["cards-recall"]
    assert "struggl" not in out["ids"]["cards-recall"].lower()  # no topic is marked
    data["deck"] = {"url": URL, "cards_due": 3, "as_of": DAY}  # a page file from before #106
    Path(pf).write_text(json.dumps(data))
    assert render(store)["hidden"]["cards-wrap"]


def second_round_with_rewrites(tmp_path, *rewrites, verdicts=""):
    """A second round whose kit holds `rewrites` of the card the deck flagged after the first,
    with the checker's verdict lines `verdicts` on them (issue #165: the rewrites not released)."""
    rnd = page_round(tmp_path)
    rnd.save()
    close(rnd, {"url": URL, "summary": summary(suspended=flagged("aspirin/acs/loading-dose"))})
    rnd.publish()
    rnd.forget_job()
    rnd.start("2026-11-05", "--version", "6")
    rnd.play_to_feedback(GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    rnd.write("kit_questions.md", kit_q(*rewrites))
    rnd.write("kit_case.md", kit_c())
    rnd.write("evidence_questions.md", "## Cards\n\n" + verdicts)
    rnd.write("evidence_case.md", "## Cards\n\n")
    return rnd.run_json("--today", "2026-11-05", "save", "--work", rnd.path)


REWRITE = card("rewrite", "aspirin/acs/loading-dose", topic="HEME-01", update="yes")
VERIFIED = "- aspirin/acs/loading-dose | verified | ESC 2023 | 2023-08\n"


def test_a_rewrite_without_a_verdict_is_not_released(tmp_path):
    saved = second_round_with_rewrites(tmp_path, REWRITE)
    assert saved["cards"] == {"released": 0, "sealed": 0, "dropped": 0, "unchecked": 1}
    assert any("no source check verified them" in w for w in saved["warnings"])


def test_a_rewrite_the_checker_dropped_is_not_released(tmp_path):
    dropped = "- aspirin/acs/loading-dose | dropped | contradicted by ESC 2023 | tried: ESC 2023\n"
    saved = second_round_with_rewrites(tmp_path, REWRITE, verdicts=dropped)
    assert saved["cards"] == {"released": 0, "sealed": 0, "dropped": 1, "unchecked": 0}


def test_a_malformed_rewrite_is_left_out(tmp_path):
    bad = card("rewrite", "aspirin/acs/loading-dose", topic="HEME-01", update="yes", cloze=None)
    saved = second_round_with_rewrites(tmp_path, bad, verdicts=VERIFIED)
    assert saved["cards"] == {"released": 0, "sealed": 0, "dropped": 0, "unchecked": 0}
    assert any("were left out: malformed" in w for w in saved["warnings"])


def test_a_second_rewrite_of_one_fact_is_left_out_and_the_first_kept(tmp_path):
    saved = second_round_with_rewrites(tmp_path, REWRITE, REWRITE, verdicts=VERIFIED)
    assert saved["cards"] == {
        "released": 1,
        "sealed": 0,
        "dropped": 0,
        "unchecked": 0,
        "repeated": 1,
        "updated": 1,
        "deck": True,
    }
    assert any("released earlier in this round" in w for w in saved["warnings"])
