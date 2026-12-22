"""Cards the learner asks for in a round (issue #109, ADR 0017, rule 13, requests.md §4): the
examiner writes "make a card for X" as a cloze card in `requested_cards.md` once the item it
comes from is graded; `request-card` checks it as the lint checks a kit's card (form, item, tags,
fact key) and counts the checker's verdicts in `evidence_requests.md`; `save` releases a verified
one with the round's cards and their tags, and `close` one asked for or verified after `save`.
Nothing printed names content, and an item still sealed cannot be carded or tagged."""

import json
import os
from pathlib import Path

import pytest

from examples import cme
from test_cards import CHECKED_SOURCE, card, verdicts, with_cards
from test_deck import DAY, SUMMARY, URL, page_round
from test_deck import close as deck_close
from test_deck import page as deck_page
from test_work_folder import rnd  # noqa: F401  (the fixture)

ASKED = "vancomycin/meningitis/trough"
ASKED2 = "ceftriaxone/meningitis/dose"
KIT_FACT = "ferritin/iron-deficiency/threshold"  # a card of Q1's kit (test_cards.Q_CARDS)


def requested(*cards):
    return "\n".join(cards)


def ask(rnd, *cards, checked=()):
    rnd.write(cme.REQUEST_FILE, requested(*cards))
    if checked:
        rnd.write(cme.REQUEST_EVIDENCE, verdicts(*checked))
    return rnd


def request_card(rnd, ok=True):
    r = rnd.run("request-card", "--work", rnd.path, ok=ok)
    return r, json.loads(r.stdout)


def no_content(text):
    return "CARD-SECRET" not in text and "CARD-CONTEXT" not in text and "vancomycin" not in text


def session_cards(rnd):
    return rnd.read_json("publish", "data", "sessions", "S0001.json")["cards"]


# ---- the same rules as the round's cards -----------------------------------------------------------


def test_requested_cards_go_through_round_cards_so_every_card_rule_applies_to_them():
    """One function checks every card of the round: what it rejects (a later fact-key dedupe
    against the deck included, #105) is rejected for a requested card too."""
    from test_cards import Q_CARDS, kit_q
    from test_keys import Q_KEYS

    files = {
        "sealed_questions.md": Q_KEYS,
        "kit_questions.md": kit_q(*Q_CARDS),
        cme.REQUEST_FILE: card("Q1", ASKED) + card("round", ASKED2, topic="NEURO-04"),
    }
    cards, problems = cme.round_cards(files, graded={"Q1", "Q2"})
    assert problems == []
    asked = [c for c in cards if c.get("requested")]
    assert [(c["item"], c["kit"], c["topic"]) for c in asked] == [
        ("Q1", cme.REQUEST_FILE, "HEME-01"),
        ("round", cme.REQUEST_FILE, "NEURO-04"),
    ]
    # a fact that is also a kit card is no problem: it is released once
    files[cme.REQUEST_FILE] = card("Q1", KIT_FACT)
    assert cme.round_cards(files, graded={"Q1"})[1] == []


def test_a_malformed_requested_card_is_named_by_number_never_by_content():
    from test_keys import Q_KEYS

    files = {
        "sealed_questions.md": Q_KEYS,
        cme.REQUEST_FILE: card("Q1", ASKED, status="verified")
        + card("Q1", "Bad key")
        + card("Q1", ASKED)
        + card("Q7", ASKED2),
    }
    _, problems = cme.requested_cards(files, cme.parse_key_headers(Q_KEYS)[0], {"Q1", "Q2"})
    text = "\n".join(problems)
    assert "requested_cards.md, card 1 (Q1): 'status' is the checker's verdict" in text
    assert "requested_cards.md, card 2 (Q1): 'fact' is not a fact key" in text
    assert "card 4 (Q7): it names Q7, which is not an item of this round" in text
    assert "requested_cards.md: one fact key on cards 1, 3" in text
    assert no_content(text)


def test_a_requested_card_on_an_item_not_graded_yet_is_refused_so_nothing_sealed_is_carded():
    from test_keys import CASE_KEY, Q_KEYS

    headers = dict(
        cme.parse_key_headers(Q_KEYS)[0], **cme.parse_key_headers(CASE_KEY, "sealed_case.md")[0]
    )
    files = {cme.REQUEST_FILE: card("case", ASKED, topic="GEN-11")}
    _, problems = cme.requested_cards(files, headers, {"Q1", "Q2"})
    assert problems == [
        "requested_cards.md, card 1 (case): 'tags' hold the topic of an item not graded yet: "
        "tag it with graded items' topics only (requests.md §4); it names case, which is not "
        "graded yet: write it once its grading is done (requests.md §4)"
    ]
    # a `round` card may not carry the topic of a sealed item either
    files = {cme.REQUEST_FILE: card("round", ASKED, topic="GEN-11")}
    _, problems = cme.requested_cards(files, headers, {"Q1", "Q2"})
    assert problems == [
        "requested_cards.md, card 1 (round): 'tags' hold the topic of an item not graded yet: "
        "tag it with graded items' topics only (requests.md §4); 'tags' hold no topic of an "
        "item graded in this round"
    ]
    assert cme.requested_cards(files, headers, {"Q1", "Q2", "case"})[1] == []


def test_no_requested_card_carries_a_sealed_items_topic_among_its_tags():
    """A graded item's topic among the tags is not enough: no tag may be the topic only an item
    still sealed carries, so neither the card nor its tags in the deck point at a coming item."""
    from test_keys import CASE_KEY, Q_KEYS

    headers = dict(
        cme.parse_key_headers(Q_KEYS)[0], **cme.parse_key_headers(CASE_KEY, "sealed_case.md")[0]
    )
    for item in ("round", "Q1"):
        files = {
            cme.REQUEST_FILE: card(item, ASKED, topic="HEME-01").replace(
                "tags: HEME-01, extra-tag", "tags: HEME-01, GEN-11"
            )
        }
        assert "GEN-11" in files[cme.REQUEST_FILE]
        _, problems = cme.requested_cards(files, headers, {"Q1", "Q2"})
        assert problems == [
            "requested_cards.md, card 1 (%s): 'tags' hold the topic of an item not graded "
            "yet: tag it with graded items' topics only (requests.md §4)" % item
        ]
        assert cme.requested_cards(files, headers, {"Q1", "Q2", "case"})[1] == []


def test_a_requested_fact_that_is_a_sealed_items_card_never_releases_that_card(rnd):
    """The requested card is released as the learner's own; the kit card of an item never
    reached stays sealed, and nothing printed says that the two share a fact."""
    with_cards(rnd)
    form = rnd.read_json("round.json")
    form["items"] = [
        it for it in form["items"] if it["key"] != "Q2"
    ]  # Q2 never reached: its cards stay sealed
    rnd.write("round.json", json.dumps(form))
    fact = "lumbar-puncture/thunderclap-headache/timing"  # Q2's kit card (test_cards.Q_CARDS)
    ask(rnd, card("Q1", fact), checked=(fact,))
    out = rnd.save()
    released = session_cards(rnd)
    assert [c for c in released if c["fact"] == fact] and all(
        c["requested"] for c in released if c["fact"] == fact
    )
    assert all(c["item"] != "Q2" for c in released)
    assert out["cards"]["sealed"] >= 1 and no_content(json.dumps(out))


def test_at_most_ten_requested_cards_a_round():
    from test_keys import Q_KEYS

    many = "".join(card("Q1", "drug/setting/fact-%d" % n) for n in range(cme.REQUESTED_MAX + 1))
    _, problems = cme.requested_cards(
        {cme.REQUEST_FILE: many}, cme.parse_key_headers(Q_KEYS)[0], None
    )
    assert problems == [
        "requested_cards.md, card 11 (Q1): beyond the 10 requested cards a round allows"
    ]


# ---- request-card: the examiner's check in the round ------------------------------------------------


def test_request_card_checks_the_file_and_counts_the_verdicts_without_content(rnd):
    with_cards(rnd)
    ask(rnd, card("Q1", ASKED), card("round", ASKED2, topic="NEURO-04"))
    _, out = request_card(rnd)
    assert out["ok"] and out["cards"] == 2 and out["problems"] == []
    assert out["verdicts"] == {"verified": 0, "dropped": 0, "waiting": 2}
    assert out["check"] == {
        "list": os.path.join(rnd.path, cme.REQUEST_FILE),
        "write": os.path.join(rnd.path, cme.REQUEST_EVIDENCE),
    }
    assert out["released_at"] == "save"
    rnd.write(
        cme.REQUEST_EVIDENCE,
        verdicts(ASKED) + "- %s | dropped | contradicted: x | tried: y\n" % ASKED2,
    )
    _, out = request_card(rnd)
    assert out["verdicts"] == {"verified": 1, "dropped": 1, "waiting": 0}
    r, out = request_card(ask(rnd, card("Q1", "Not a key")), ok=False)
    assert r.returncode == 1 and not out["ok"] and no_content(r.stdout)


def test_request_card_follows_the_grading_form_mid_round(rnd):
    """Before `save`, an item counts as graded once its marks are in the grading form."""
    with_cards(rnd)
    form = rnd.read_json("round.json")
    form["items"][0].update(type="mcq", correct=None)  # Q1 not marked yet
    form["items"][1]["rubric"] = [{"id": "Q2.1", "mark": None}]  # nor Q2
    rnd.write("round.json", json.dumps(form))
    ask(rnd, card("Q1", ASKED), card("Q2", ASKED2, topic="NEURO-04"))
    r, out = request_card(rnd, ok=False)
    assert [p.split(":")[0] for p in out["problems"]] == [
        "requested_cards.md, card 1 (Q1)",
        "requested_cards.md, card 2 (Q2)",
    ]
    assert all("not graded yet" in p for p in out["problems"])
    form["items"][0]["correct"] = True
    form["items"][1]["rubric"][0]["mark"] = "hit"
    rnd.write("round.json", json.dumps(form))
    assert request_card(rnd)[1]["ok"]
    form["items"][0]["mastery"] = None  # its mastery still blank: not graded yet
    rnd.write("round.json", json.dumps(form))
    assert "not graded yet" in request_card(rnd, ok=False)[1]["problems"][0]


def test_request_card_needs_a_requested_card(rnd):
    with_cards(rnd)
    r, out = request_card(rnd, ok=False)
    assert "no requested card" in out["error"]


# ---- released with the round's cards ----------------------------------------------------------------


def test_save_releases_a_verified_requested_card_with_its_tags_and_never_an_unchecked_one(rnd):
    with_cards(rnd)
    ask(rnd, card("Q1", ASKED), card("round", ASKED2, topic="NEURO-04"), checked=(ASKED,))
    out = rnd.save()
    assert out["cards"] == {
        "released": 4,
        "sealed": 0,
        "dropped": 0,
        "unchecked": 1,
        "requested": 1,
    }
    cards = {c["fact"]: c for c in session_cards(rnd)}
    mine = cards[ASKED]
    assert tuple(mine) == cme.CARD_SHAPE
    assert (mine["requested"], mine["item"], mine["topic"], mine["tags"]) == (
        True,
        "Q1",
        "HEME-01",
        ["HEME-01", "extra-tag"],
    )
    assert (mine["status"], mine["source"], mine["date"], mine["session"]) == (
        "verified",
        CHECKED_SOURCE,
        "2021-05",
        "S0001",
    )
    assert ASKED2 not in cards and cards[KIT_FACT]["requested"] is False
    assert no_content(json.dumps(out))


def test_a_requested_fact_already_on_a_round_card_is_released_once(rnd):
    with_cards(rnd)
    ask(rnd, card("Q1", KIT_FACT), checked=(KIT_FACT,))
    out = rnd.save()
    assert out["cards"]["released"] == 3 and out["cards"]["requested"] == 0
    assert [c["fact"] for c in session_cards(rnd)].count(KIT_FACT) == 1


def test_a_requested_card_left_out_at_save_gets_a_warning(rnd):
    with_cards(rnd)
    ask(rnd, card("Q1", "Not a key"))
    out = rnd.save()
    assert any("1 requested card(s) were left out" in w for w in out["warnings"])


def test_a_card_asked_for_after_save_is_released_at_the_close(rnd):
    """The reflection turn comes after `save`: a card asked for then joins at `close`, once."""
    with_cards(rnd).save()
    ask(
        rnd,
        card("case", ASKED, topic="GEN-11"),
        card("Q2", ASKED2, topic="NEURO-04"),
        checked=(ASKED,),
    )
    assert request_card(rnd)[1]["released_at"] == "close"
    rnd.write("B.md", "Reflection verbatim")
    out = rnd.close()
    assert (out["cards"]["count"], out["cards"]["requested"], out["cards"]["requested_now"]) == (
        4,
        1,
        1,
    )
    assert any("1 requested card(s) not released" in w for w in out["warnings"])
    assert "CARD-SECRET-%s" % ASKED.replace("/", "-") in Path(out["cards"]["anki"]).read_text(
        encoding="utf-8"
    )
    doc = [c for c in session_cards(rnd) if c["requested"]]
    assert [(c["fact"], c["item"], c["topic"]) for c in doc] == [(ASKED, "case", "GEN-11")]
    again = rnd.close()  # run again: nothing twice
    assert again["cards"]["count"] == 4 and again["cards"]["requested_now"] == 0


def test_a_requested_card_reaches_the_deck_of_a_page_store(tmp_path):
    rnd = page_round(tmp_path)
    ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    _, out = request_card(rnd)
    assert out["deck"] is True
    rnd.save()
    out = deck_close(rnd, {"url": URL, "summary": SUMMARY})
    assert out["deck"]["cards"] == 4
    sent = json.loads(
        Path({f["as"]: f["path"] for f in out["deck"]["files"]}["cards/S0001.json"]).read_text()
    )
    asked = [c for c in sent["cards"] if c["fact"] == ASKED]
    assert (
        len(asked) == 1
        and asked[0]["id"] == cme.deck_card_id(ASKED)
        and asked[0]["requested"] is True
    )


def deck_files(out):
    return {f["as"]: f["path"] for f in (out.get("deck") or {}).get("files") or []}


@pytest.mark.parametrize("kit", [True, False])
def test_a_card_asked_for_after_the_save_sent_the_cards_goes_to_the_deck_at_the_close(
    tmp_path, kit
):
    """#767: the save sent the round's cards (`save --deck`, or had none to send): the close sends
    the one added since, alone, in a file of its own: the deck may have read the round's already."""
    rnd = page_round(tmp_path)
    if not kit:
        for name in ("kit_questions.md", "kit_case.md"):
            path = Path(rnd.path) / name
            path.write_text(path.read_text(encoding="utf-8").split("## Cards")[0])
    deck = json.dumps({"url": URL, "summary": SUMMARY})
    saved = rnd.run_json("--today", DAY, "save", "--work", rnd.path, "--deck", deck)
    assert ("cards/S0001.json" in deck_files(saved)) is kit
    if kit:
        assert "deck" not in deck_close(rnd)  # nothing added since: nothing sent
    ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    first = deck_close(rnd)
    assert first["cards"]["requested_now"] == 1
    for out in (first, deck_close(rnd)):  # the close run again writes the same
        files = deck_files(out)
        # the save's file with it, in case its publish failed: a deck that read it skips it
        assert out["deck"]["cards"] == (4 if kit else 1) and ("cards/S0001.json" in files) is kit
        sent = json.loads(Path(files["cards/S0001-rq.json"]).read_text())
        assert sent["session"] == "S0001-rq"
        assert [(c["fact"], c["session"]) for c in sent["cards"]] == [(ASKED, "S0001")]
        index = json.loads(Path(files["cards/index.json"]).read_text())["sessions"]
        assert index == (["S0001"] if kit else []) + ["S0001-rq"]
    # a deck opened since the save has read the round's file: it adds the card all the same
    page = deck_page(tmp_path, db={}, files=Path(rnd.path) / "deck")
    assert page["db"]["deck/summary"]["merged"] == index
    before = {"deck/summary": dict(page["db"]["deck/summary"], merged=["S0001"])}
    page = deck_page(tmp_path, db=before, files=Path(rnd.path) / "deck")
    assert "cards/" + cme.deck_card_id(ASKED) in page["db"]


def save_to_deck(rnd, deck=True):
    more = ["--deck", json.dumps({"url": URL, "summary": SUMMARY})] if deck else []
    return rnd.run_json("--today", DAY, "save", "--work", rnd.path, *more)


def read_by_the_deck(tmp_path, rnd, db):
    """The deck page opened on the files as published so far."""
    return deck_page(tmp_path, db=db, files=Path(rnd.path) / "deck")["db"]


@pytest.mark.parametrize("deck_again", [True, False])
@pytest.mark.parametrize("asked_before", [True, False])
def test_a_round_saved_again_still_sends_a_card_added_since_in_a_file_of_its_own(
    tmp_path, deck_again, asked_before
):
    """`turn` saves again after a correction, with or without `--deck`: the facts first sent stay
    known, so the close never puts a new card in the file the deck has read."""
    rnd = page_round(tmp_path)
    save_to_deck(rnd)
    db = read_by_the_deck(tmp_path, rnd, {})
    if asked_before:
        ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    again = save_to_deck(rnd, deck_again)
    assert ("cards/S0001.json" in deck_files(again)) is deck_again
    if not asked_before:
        ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    closed = deck_close(rnd)
    sent = deck_files(again) if asked_before and deck_again else deck_files(closed)
    assert "cards/S0001-rq.json" in sent
    assert "cards/" + cme.deck_card_id(ASKED) in read_by_the_deck(tmp_path, rnd, db)


@pytest.mark.parametrize("asked", [True, False])
@pytest.mark.parametrize("saved_again", [True, False])
def test_a_close_repairs_a_publish_that_failed_at_the_save(tmp_path, saved_again, asked):
    """The save's deck files never reached the deck: those the close writes hold them all. A round
    saved again without the deck has them sent again by the close even with nothing added."""
    rnd = page_round(tmp_path)
    save_to_deck(rnd)
    if saved_again:
        save_to_deck(rnd, deck=False)
    if asked:
        ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    for _ in range(2):
        out = deck_close(rnd)
        cards = [
            c["fact"]
            for name, path in deck_files(out).items()
            if name.startswith("cards/S")
            for c in json.loads(Path(path).read_text())["cards"]
        ]
        assert len(cards) == len(set(cards)) == (3 + asked if saved_again or asked else 0)
        assert (ASKED in cards) is asked


def test_a_close_that_only_refreshes_the_count_writes_no_file(tmp_path):
    rnd = page_round(tmp_path)
    save_to_deck(rnd)
    out = deck_close(rnd, {"url": URL, "summary": SUMMARY})
    assert out["deck"]["files"] == [] and out["deck"]["cards"] == 0


def test_a_save_with_the_deck_sends_all_again_after_one_without_it(tmp_path):
    rnd = page_round(tmp_path)
    save_to_deck(rnd)
    save_to_deck(rnd, deck=False)
    assert "cards/S0001.json" in deck_files(save_to_deck(rnd))
    assert "deck" not in deck_close(rnd)  # sent at the save: nothing left for the close


def test_a_close_that_sends_only_a_list_takes_the_saves_cards_with_it(tmp_path):
    rnd = page_round(tmp_path)
    save_to_deck(rnd)
    st = rnd.read_json("publish", "data", "state.json")
    aside = {"fact": KIT_FACT, "reason": "source_changed", "session": "S0001"}
    st["deck"]["rewrite"] = [aside]
    rnd.write("publish/data/state.json", json.dumps(st))
    files = deck_files(deck_close(rnd))
    assert {"cards/suspended.json", "cards/S0001.json"} <= set(files)


def test_a_save_again_without_the_deck_keeps_what_its_summary_fed_back(tmp_path):
    rnd = page_round(tmp_path)
    save_to_deck(rnd)
    fed = rnd.read_json("work.json")["deck_fed"]
    save_to_deck(rnd, deck=False)
    assert rnd.read_json("work.json")["deck_fed"] == fed


@pytest.mark.parametrize("sent_at_save", [True, False])
def test_each_card_added_after_a_close_goes_in_a_new_file(tmp_path, sent_at_save):
    rnd = page_round(tmp_path)
    save_to_deck(rnd, sent_at_save)
    ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    first = deck_files(deck_close(rnd))
    assert "cards/S0001.json" in first and ("cards/S0001-rq.json" in first) is sent_at_save
    db = read_by_the_deck(tmp_path, rnd, {})
    assert "cards/" + cme.deck_card_id(ASKED) in db
    ask(rnd, card("Q1", ASKED), card("Q2", ASKED2, topic="NEURO-04"), checked=(ASKED, ASKED2))
    new = "cards/S0001-rq%s.json" % ("2" if sent_at_save else "")
    for _ in range(2):  # and the close run again writes the same
        files = deck_files(deck_close(rnd))
        assert set(files) - {"index.html", "cards/index.json"} == set(first) - {
            "index.html",
            "cards/index.json",
        } | {new}
        cards = json.loads(Path(files[new]).read_text())["cards"]
        assert [c["fact"] for c in cards] == [ASKED2]
    db = read_by_the_deck(tmp_path, rnd, db)
    assert "cards/" + cme.deck_card_id(ASKED2) in db
    assert db["deck/summary"]["merged"][-1] == new[6:-5]


def test_what_another_round_sent_is_not_taken_for_this_ones():
    facts = [{"fact": "a/b/c"}]
    other = {
        "deck_sent": "S0001",
        "deck_files": [{"id": "S0001", "facts": ["a/b/c"], "by": "save", "round": "S0001"}],
    }
    (part,) = cme.deck_parts(other, "S0002", facts, "save")
    assert (part["id"], part["facts"]) == ("S0002", ["a/b/c"])


def test_a_job_saved_by_an_older_engine_closes_as_it_did(tmp_path):
    rnd = page_round(tmp_path)
    deck = json.dumps({"url": URL, "summary": SUMMARY})
    rnd.run_json("--today", DAY, "save", "--work", rnd.path, "--deck", deck)
    info = rnd.read_json("work.json")
    assert [len(p["facts"]) for p in info.pop("deck_files")] == [3]
    rnd.write("work.json", json.dumps(info))
    assert "deck" not in deck_close(rnd)


def test_a_round_without_requests_is_unchanged(rnd):
    out = with_cards(rnd).save()
    assert out["cards"] == {"released": 3, "sealed": 0, "dropped": 0, "unchecked": 0}
    assert all(c["requested"] is False for c in session_cards(rnd))


# ---- flashcards off (#113): no requested card is written or released ------------------------------


def test_request_card_refuses_with_flashcards_off(rnd):
    from test_extras import turn_off_flashcards

    turn_off_flashcards(rnd)
    rnd.open()
    with_cards(rnd)
    ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    _, out = request_card(rnd, ok=False)
    assert "flashcards are off" in out["error"]


def test_save_releases_no_requested_card_with_flashcards_off(rnd):
    from test_extras import turn_off_flashcards

    turn_off_flashcards(rnd)
    rnd.open()
    with_cards(rnd)
    ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    out = rnd.save()
    assert "cards" not in out
    assert any("the 1 requested card(s) are not released" in w for w in out["warnings"])
    assert "cards" not in rnd.read_json("publish", "data", "sessions", "S0001.json")


# ---- the fact-key rule (#105): one function for every card -----------------------------------------


def learner_has(rnd, *facts):
    st = rnd.read_ledger()
    st["card_facts"] = {f: ["S0000"] for f in facts}
    rnd.write_ledger(st)
    rnd.open()


def test_a_requested_card_on_a_known_fact_key_goes_through_card_repeat():
    from test_keys import Q_KEYS

    headers = cme.parse_key_headers(Q_KEYS)[0]
    files = {cme.REQUEST_FILE: card("Q1", ASKED)}
    cards, problems = cme.requested_cards(files, headers, {"Q1"}, known={ASKED})
    assert cards[0]["_repeat"] and problems == [
        "requested_cards.md, card 1 (Q1): the learner already has a card with this fact key (the plan's "
        "`card_facts`): write only new facts, or mark it 'update: yes' when the checked source now says "
        "something different (rule 13)"
    ]
    files = {cme.REQUEST_FILE: card("Q1", ASKED, update="yes")}
    assert cme.requested_cards(files, headers, {"Q1"}, known={ASKED})[1] == []
    _, problems = cme.requested_cards(files, headers, {"Q1"}, known=set())
    assert "marked 'update: yes', but no card has this fact key" in problems[0]
    # the same through round_cards, the path save and the lint take
    files = {"sealed_questions.md": Q_KEYS, cme.REQUEST_FILE: card("Q1", ASKED)}
    assert any(
        "already has a card" in p for p in cme.round_cards(files, graded={"Q1"}, known={ASKED})[1]
    )


def test_save_never_releases_a_requested_repeat_and_releases_its_update(rnd):
    learner_has(rnd, ASKED, ASKED2)
    with_cards(rnd)
    ask(rnd, card("Q1", ASKED), card("Q1", ASKED2, update="yes"), checked=(ASKED, ASKED2))
    r, out = request_card(rnd, ok=False)
    assert ["already has a card" in p for p in out["problems"]] == [True] and no_content(r.stdout)
    out = rnd.save()
    assert (
        out["cards"]["repeated"] == 1
        and out["cards"]["requested"] == 1
        and out["cards"]["updated"] == 1
    )
    mine = [c for c in session_cards(rnd) if c["requested"]]
    assert [(c["fact"], c["update"]) for c in mine] == [(ASKED2, True)]
    idx = rnd.read_json("publish", "data", "state.json")["card_facts"]
    assert idx[ASKED2] == ["S0000", "S0001"] and idx[ASKED] == ["S0000"]


def test_a_card_on_the_plans_rewrite_list_is_known_too(rnd):
    with_cards(rnd)
    plan = rnd.read_json("plan.json")
    plan["cards_rewrite"] = [{"fact": ASKED}]
    rnd.write("plan.json", json.dumps(plan))
    ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    _, out = request_card(rnd, ok=False)
    assert "already has a card" in out["problems"][0]
    assert rnd.save()["cards"]["repeated"] == 1


def test_a_card_released_at_the_close_joins_the_fact_key_index(rnd):
    with_cards(rnd).save()
    ask(rnd, card("Q1", ASKED), checked=(ASKED,))
    rnd.write("B.md", "Reflection verbatim")
    assert rnd.close()["cards"]["requested_now"] == 1
    idx = rnd.read_json("publish", "data", "state.json")["card_facts"]
    assert idx[ASKED] == ["S0001"]
    again = rnd.close()  # run again: still once
    assert again["cards"]["requested_now"] == 0
    assert rnd.read_json("publish", "data", "state.json")["card_facts"][ASKED] == ["S0001"]


def test_two_requested_cards_on_one_fact_key_release_one(rnd):
    # the in-round rule of `release_cards` holds for requests too: one fact key, one card
    with_cards(rnd)
    ask(rnd, card("Q1", ASKED), card("Q1", ASKED), checked=(ASKED,))
    out = rnd.save()
    assert out["cards"]["released"] == 4 and out["cards"]["requested"] == 1
    assert [c["fact"] for c in session_cards(rnd)].count(ASKED) == 1
