"""Suggest (deck 1.2.0): on the back of any card the learner writes a line of what they think
belongs on it. The card stays in review; the summary lists the suggestion (fact key, tags, the
learner's text, the day); the close keeps it in the ledger; the next plan hands it to the author
on the card's `cards_rewrite` entry (`suggestion`); a saved round that was handed it does not get
it again unless the learner changes it; the rewrite, merged by the deck page, settles it."""

import json
import os
from pathlib import Path

import examples
from examples import cme, plan_options
from test_cards import card, kit_q, verdicts
from test_deck import SUMMARY, URL, close, core, page, page_round, round_card, round_files
from test_deck_feedback import HEME, NEURO, flagged, ledger
from test_finish_prepare import evidence

DAY2 = "2026-11-05"


def suggested(fact, text, topic="HEME-01", on="2026-11-03"):
    return {"fact": fact, "topic": topic, "subtopic": None, "tags": [topic], "text": text, "on": on}


def plan(rnd):
    return cme.plan_round(cme.make_current(ledger(rnd)), plan_options(), cme.parse_date(DAY2))


def test_suggest_on_the_deck_page_keeps_the_card_in_review_and_the_summary_lists_it(tmp_path):
    files = round_files(tmp_path, {"S0001": [round_card(1)]})
    text = "  Add the maximum\n dose​: 4 g a day  "
    out = page(
        tmp_path,
        db={},
        files=files,
        actions=["show-answer", "suggest", {"set": "suggest-text", "value": text}, "suggest-save"],
    )
    card = out["db"]["cards/" + cme.deck_card_id("drug-1/setting/dose")]
    assert card["suggestion"] == {"text": "Add the maximum dose : 4 g a day", "on": "2026-11-28"}
    assert not card["suspended"] and not card["flag"]  # still in review
    sm = out["db"]["deck/summary"]
    assert sm["suggested"] == [
        {
            "fact": "drug-1/setting/dose",
            "topic": "HEME-01",
            "subtopic": None,
            "text": "Add the maximum dose : 4 g a day",
            "on": "2026-11-28",
            "tags": ["HEME-01"],
        }
    ]
    assert (
        "4 g a day" in out["ids"]["suggested"]["text"]
        and out["ids"]["suggest"]["text"] == "Edit suggestion"
    )
    # withdrawn: empty text clears it
    again = page(
        tmp_path, db=out["db"], files=files, actions=["show-answer", "suggest", "suggest-clear"]
    )
    assert again["db"]["cards/" + cme.deck_card_id("drug-1/setting/dose")]["suggestion"] is None
    assert again["db"]["deck/summary"]["suggested"] == []


def test_a_suggestion_is_capped_and_a_rewrite_settles_it(tmp_path):
    out = core(
        tmp_path,
        """
      const c = DeckCore.fromRound(%s, "2026-11-01", 0);
      const s = DeckCore.suggest(c, "x".repeat(500), "2026-11-02");
      const r = DeckCore.merge(
        s, Object.assign({}, %s, {update: true, released: "2026-12-09", session: "S0009"}),
        "2026-11-10", 0);
      [s.suggestion.text.length, c.suggestion, r.suggestion]"""
        % (json.dumps(round_card(1)), json.dumps(round_card(1))),
    )
    assert out == [300, None, None]


def test_the_close_hands_a_suggestion_to_the_next_plan_once(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    sm = dict(
        SUMMARY,
        suggested=[
            suggested(HEME, "Add: <b>only</b> in adults\x07"),
            {"fact": "Not a key", "text": "x"},
        ],
        suspended=[],
    )
    out = close(rnd, {"url": URL, "summary": sm})
    assert out["deck"]["suggestions"] == 1
    got = ledger(rnd)["deck"]["suggested"]
    assert (
        list(got) == [HEME] and "<b>" not in got[HEME]["text"] and "\x07" not in got[HEME]["text"]
    )
    p = plan(rnd)
    assert p["cards_rewrite"] == [
        {
            "fact": HEME,
            "reason": "suggested",
            "tags": ["HEME-01"],
            "topic": "HEME-01",
            "suggestion": got[HEME]["text"],
            "suggestion_on": "2026-11-03",
        }
    ]
    # a rewrite of it is a known fact key and passes the lint like any rewrite
    st = cme.make_current(ledger(rnd))
    cme.deck_rewritten(st, "S0002", [], p)  # a saved round was handed it
    assert st["deck"]["suggested"] == {} and st["deck"]["suggest_done"] == {HEME: got[HEME]["text"]}
    assert "cards_rewrite" not in cme.plan_round(st, plan_options(), cme.parse_date(DAY2))
    # the next summary still lists the same text (the author let it be): not handed again
    cme.deck_feedback(st, sm, cme.parse_date(DAY2), "S0002")
    assert st["deck"]["suggested"] == {} and HEME in st["deck"]["suggest_done"]
    # changed by the learner: handed again
    cme.deck_feedback(
        st,
        dict(sm, suggested=[suggested(HEME, "Also the paediatric dose")]),
        cme.parse_date(DAY2),
        "S0003",
    )
    assert (
        st["deck"]["suggested"][HEME]["text"] == "Also the paediatric dose"
        and st["deck"]["suggest_done"] == {}
    )
    # settled (the summary no longer lists it): nothing kept
    cme.deck_feedback(st, dict(sm, suggested=[]), cme.parse_date(DAY2), "S0004")
    assert st["deck"]["suggested"] == {} and st["deck"]["suggest_done"] == {}


def test_a_flagged_card_s_entry_carries_the_learner_s_suggestion(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    close(
        rnd,
        {
            "url": URL,
            "summary": dict(
                SUMMARY, suspended=flagged(HEME), suggested=[suggested(HEME, "Wrong unit")]
            ),
        },
    )
    assert plan(rnd)["cards_rewrite"] == [
        {
            "fact": HEME,
            "reason": "flagged",
            "tags": ["HEME-01"],
            "suggestion": "Wrong unit",
            "suggestion_on": "2026-11-03",
        }
    ]


def test_a_suggestion_whose_rewrite_is_on_its_way_is_not_asked_again(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    st = cme.make_current(ledger(rnd))
    st["deck"]["rewrite_sent"] = {HEME: "S0002"}
    cme.deck_feedback(
        st, dict(SUMMARY, suggested=[suggested(HEME, "x")]), cme.parse_date(DAY2), "S0002"
    )
    assert st["deck"]["suggested"] == {}


# ---- a suggestion not taken up is answered, and the deck shows the answer once ----------------------

DECLINE = "<!-- suggestion: declined -->\nfact: %s\nreason: %s\n<!-- /suggestion -->\n"


def handed(*facts, reason="suggested"):
    return {
        "cards_rewrite": [
            {
                "fact": f,
                "reason": reason,
                "tags": ["HEME-01"],
                "topic": "HEME-01",
                "suggestion": "Add the max dose",
                "suggestion_on": "2026-11-03",
            }
            for f in facts
        ]
    }


def test_the_lint_holds_the_author_to_answer_every_suggestion():
    files = {"sealed_questions.md": "", "kit_questions.md": kit_q()}
    got = cme.suggestion_problems(files, handed(HEME))
    assert (
        len(got) == 1
        and "neither written into a rewrite nor declined" in got[0]
        and "max dose" not in got[0]
    )
    declined = {
        "kit_questions.md": kit_q() + DECLINE % (HEME, "The SmPC gives no maximum for this setting")
    }
    assert cme.suggestion_problems(declined, handed(HEME)) == []
    rewrite = {"kit_questions.md": kit_q(card("rewrite", HEME, topic="HEME-01", update="yes"))}
    assert cme.suggestion_problems(rewrite, handed(HEME)) == []
    both = {"kit_questions.md": rewrite["kit_questions.md"] + DECLINE % (HEME, "x")}
    assert any("both" in x for x in cme.suggestion_problems(both, handed(HEME)))
    # a flagged card is rewritten anyway: its suggestion may be declined beside the rewrite
    assert cme.suggestion_problems(both, handed(HEME, reason="flagged")) == []
    stray = {"kit_questions.md": kit_q() + DECLINE % (NEURO, "x")}
    assert any("hands no suggestion" in x for x in cme.suggestion_problems(stray, handed()))
    bad = {
        "kit_questions.md": kit_q()
        + "<!-- suggestion: declined -->\nfact: %s\n<!-- /suggestion -->\n" % HEME
    }
    assert any("'reason' missing" in x for x in cme.suggestion_problems(bad, handed(HEME)))


def test_save_answers_each_suggestion_no_released_rewrite_carries():
    files = {
        "kit_questions.md": kit_q(card("rewrite", NEURO, topic="HEME-01", update="yes"))
        + DECLINE % (HEME, "Not in the <b>ESC</b> guideline")
    }
    third = "aspirin/acs/loading-dose"
    got = cme.suggestion_replies(handed(HEME, NEURO, third), files, [], "S0002")
    assert got[HEME]["reason"] == "Not in the \u2039b>ESC\u2039/b> guideline"
    assert got[NEURO]["reason"] == cme.REPLY_UNVERIFIED  # written, not verified
    assert got[third]["reason"] == cme.REPLY_NONE
    assert got[HEME]["text"] == "Add the max dose" and got[HEME]["on"] == "2026-11-03"
    released = [{"fact": NEURO, "update": True}]
    assert NEURO not in cme.suggestion_replies(handed(NEURO), files, released, "S0002")


def test_the_close_sends_the_replies_and_the_deck_shows_one_once(tmp_path):
    st = {
        "deck": {
            "url": URL,
            "sessions": [],
            "owed": [],
            "suggest_replies": {
                "drug-1/setting/dose": {
                    "text": "Add the max dose",
                    "on": "2026-11-03",
                    "reason": "No source gives one.",
                    "session": "S0002",
                }
            },
        }
    }
    assert cme.deck_suspend_owed(st) == 1  # the close has a deck step
    work = tmp_path / "work"
    work.mkdir()
    out = cme.write_deck(
        str(work), {}, st, "S0003", [], {"url": URL, "summary": None}, cme.parse_date(DAY2)
    )
    assert out["replies"] == 1 and [f["as"] for f in out["files"]][-1] == "cards/suggestions.json"
    assert cme.deck_suspend_owed(st) == 0  # sent
    sent = json.loads((work / "deck" / "cards" / "suggestions.json").read_text())
    # the deck page: the card holding that suggestion lets it go and shows the answer with its answer
    files = round_files(tmp_path, {"S0001": [round_card(1)]})
    (files / "cards" / "suggestions.json").write_text(json.dumps(sent))
    cid = "cards/" + cme.deck_card_id("drug-1/setting/dose")
    first = page(
        tmp_path,
        db={},
        files=files,
        actions=[
            "show-answer",
            "suggest",
            {"set": "suggest-text", "value": "Add the max dose"},
            "suggest-save",
        ],
    )
    out = page(tmp_path, db=first["db"], files=files, actions=["show-answer"])
    c = out["db"][cid]
    assert c["suggestion"] is None and c["reply"]["reason"] == "No source gives one."
    assert (
        "Not added" in out["ids"]["suggested"]["text"]
        and "No source gives one." in out["ids"]["suggested"]["text"]
    )
    assert "answered 1" in out["ids"]["status"]["text"]
    assert out["db"]["deck/summary"]["suggested"] == []  # the next close prunes the reply
    rated = page(tmp_path, db=out["db"], files=files, actions=["show-answer", "rate-3"])
    assert rated["db"][cid]["reply"] is None  # shown once
    # a suggestion changed since is not answered by the old reply
    changed = json.loads(json.dumps(first["db"]))
    changed[cid]["suggestion"] = {"text": "Something else", "on": "2026-11-04"}
    again = page(tmp_path, db=changed, files=files)
    assert again["db"][cid]["suggestion"]["text"] == "Something else" and not again["db"][cid].get(
        "reply"
    )
    # the ledger lets the reply go once the summary no longer lists that suggestion
    cme.deck_suggestions(st["deck"], dict(SUMMARY, suggested=[]), {})
    assert st["deck"]["suggest_replies"] == {} and "replies_sent" not in st["deck"]


def test_a_round_that_declines_a_suggestion_answers_it_at_save_and_the_close_sends_it(tmp_path):
    from test_cards import checked, kit_c
    from test_keys import CASE_KEY, GRADES, Q_KEYS

    rnd = page_round(tmp_path)
    rnd.save()
    close(
        rnd, {"url": URL, "summary": dict(SUMMARY, suggested=[suggested(HEME, "Add the max dose")])}
    )
    rnd.publish()
    rnd.forget_job()
    rnd.start(DAY2, "--version", "6")
    rnd.play_to_feedback(GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    fresh = card("Q1", "ferritin/heart-failure/iv-iron-threshold")
    rnd.write(
        "kit_questions.md", kit_q(fresh) + DECLINE % (HEME, "No maximum is set for this use.")
    )
    rnd.write("kit_case.md", kit_c())
    checked(rnd, "ferritin/heart-failure/iv-iron-threshold")
    saved = rnd.run_json("--today", DAY2, "save", "--work", rnd.path)
    assert saved["cards"]["released"] == 1
    led = ledger(rnd)["deck"]
    assert led["suggest_replies"][HEME]["reason"] == "No maximum is set for this use."
    assert led["suggest_done"] == {HEME: "Add the max dose"} and led["suggested"] == {}
    rnd.write("B.md", "Reflection verbatim")
    out = rnd.run_json(
        "--today",
        DAY2,
        "close",
        "--work",
        rnd.path,
        "--reflection",
        json.dumps({"comfort": 4}),
        "--deck",
        json.dumps(
            {"url": URL, "summary": dict(SUMMARY, suggested=[suggested(HEME, "Add the max dose")])}
        ),
    )
    assert out["deck"]["replies"] == 1 and any(
        f["as"] == "cards/suggestions.json" for f in out["deck"]["files"]
    )
    assert out["deck"]["suggestions"] == 0  # handed once: not handed again


# ---- the rewrites go to the deck when the next round is prepared, not when it is played ----------


def prepared_with(rnd, kit_extra, facts, deck=None):
    """Prepare the next round in the close's job (preparing.md §2), the author adding `kit_extra`
    under the first kit's `## Cards` and the checker verifying `facts`; finish-prepare (with
    `--deck` when given)."""
    rnd.run("--today", DAY2, "prepare", "--work", rnd.path)
    st = rnd.read_json("publish", "data", "state.json")
    p = rnd.read_json("next", "plan.json")
    for name, text in examples.sealed_files(st, p).items():
        if name == "kit_questions.md":
            text = text.rstrip("\n") + "\n\n## Cards\n\n" + kit_extra
        rnd.write(os.path.join("next", name), text)
    for part in ("questions", "case"):
        rnd.write(
            os.path.join("next", "evidence_%s.md" % part),
            evidence() + "\n" + (verdicts(*facts) if part == "questions" else ""),
        )
    args = ["--today", DAY2, "finish-prepare", "--work", rnd.path]
    if deck is not None:
        args += ["--deck", json.dumps(deck)]
    return p, rnd.run_json(*args)


def test_finish_prepare_with_the_deck_sends_the_rewrite_and_the_answer_at_once(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    sm = dict(
        SUMMARY,
        suggested=[suggested(HEME, "Add the max dose"), suggested(NEURO, "Say it is for adults")],
    )
    close(rnd, {"url": URL, "summary": sm})
    rewrite = card("rewrite", HEME, update="yes", cloze="Ferritin below {{c1::CARD-SECRET-RW}}.")
    plan_, out = prepared_with(
        rnd,
        rewrite + "\n" + DECLINE % (NEURO, "The guideline gives no age limit."),
        [HEME],
        deck={"url": URL, "summary": sm},
    )
    assert [e["fact"] for e in plan_["cards_rewrite"]] == [HEME, NEURO]
    assert out["stashed"] is True
    d = out["deck"]
    assert (d["rewrites"], d["replies"], d["not_sent"]) == (1, 1, 0)
    files = {f["as"]: f["path"] for f in d["files"]}
    rid = "S0002-rw"
    assert set(files) >= {"cards/index.json", "cards/%s.json" % rid, "cards/suggestions.json"}
    sent = json.loads(Path(files["cards/%s.json" % rid]).read_text())["cards"]
    assert [(c["fact"], c["update"], c["session"]) for c in sent] == [(HEME, True, rid)]
    assert "CARD-SECRET-RW" in sent[0]["cloze"]
    replies = json.loads(Path(files["cards/suggestions.json"]).read_text())["replies"]
    assert [r["reason"] for r in replies] == ["The guideline gives no age limit."]
    # the ledger as a save would leave it: rewrite on its way, both suggestions handed
    led = ledger(rnd)["deck"]
    assert led["rewrite_sent"] == {HEME: rid} and led["suggested"] == {}
    assert led["suggest_done"] == {HEME: "Add the max dose", NEURO: "Say it is for adults"}
    assert rid in led["sessions"]
    # the stash keeps neither: the save of that round has nothing to send or answer again
    inner = cme.unpack(rnd.read_json("publish", "data", "prepared.json")["payload"])
    assert "cards_rewrite" not in inner["plan"] and inner["plan"]["cards_rewrite_sent"] == rid
    kit = inner["files"]["kit_questions.md"]
    assert "card: rewrite" not in kit and "suggestion" not in kit
    # the next plan asks for neither while the deck has not merged the rewrite
    st = cme.make_current(ledger(rnd))
    assert "cards_rewrite" not in cme.plan_round(st, plan_options(), cme.parse_date(DAY2))


def test_finish_prepare_without_the_deck_leaves_the_rewrites_to_the_save(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    close(rnd, {"url": URL, "summary": dict(SUMMARY, suggested=[suggested(HEME, "Add it")])})
    rewrite = card("rewrite", HEME, update="yes")
    _, out = prepared_with(rnd, rewrite, [HEME])
    assert out["stashed"] is True and "deck" not in out
    inner = cme.unpack(rnd.read_json("publish", "data", "prepared.json")["payload"])
    assert [e["fact"] for e in inner["plan"]["cards_rewrite"]] == [HEME]
    assert "card: rewrite" in inner["files"]["kit_questions.md"]
    assert ledger(rnd)["deck"]["suggested"][HEME]["text"] == "Add it"
