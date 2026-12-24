# SPDX-License-Identifier: MIT
"""Issue #757 (the owner's decision of 2026-12-21; ADR 0033 as amended): on the back of a card in his
own deck the owner signs, edits or rejects each claim it rests on. The safety properties come first:
no other learner sees the controls or has an entry read, nothing but the owner's own tap makes a
signature, and one made on a claim that has changed since counts for nothing. Widgets and
placeholders only, never guideline text."""

import datetime as dt
import json
import os
from pathlib import Path

import pytest

from examples import cme
from second_reading import verdict_line
from test_cards import card as kit_card
from test_claims_checks import bank as plan_claim
from test_claims_checks import checks, cited_round, folder_with, jsonl, read, write
from test_claims_checks import claim as new_claim
from test_claims_format import claim as bank_claim
from test_claims_plan import bank_file, claim, claims, learner, plan_subtopics
from test_claims_signing import SLUG, plan_claims, sig, signed_file
from test_deck import URL, core, page, page_round, round_card, round_files, stored_card
from test_deck_comforts import GOOD4, reviewed
from test_deck_feedback import summary
from test_finish_prepare import Next
from test_unsigned_cards import marked

DAY = cme.parse_date("2026-12-22")
TODAY = "2026-11-28"
SINCE = "2026-11-01T08:00:00Z"  # when the deck's rules came into force
NOW = "2026-11-28T12"
READ = "2026-12-14T12:00:00Z"
SIGN = [{"click": "claims-list", "data_id": "0", "data_act": "sign"}, {"wait": 1000}, "sign-go"]
WRONG = [
    {"click": "claims-list", "data_id": "0", "data_act": "dispute"},
    {"wait": 1000},
    {"type": "sg-note", "value": "The table says 7 mg."},
    "sign-go",
]


def rests(n=1, cid="rnd-0123456789abcdef", **more):
    out = {
        "id": cid,
        "point": "WID-01a#2",
        "kind": "dose",
        "tier": 1,
        "standing": "checked",
        "statement": "A widget takes %d mg daily." % n,
        "source": {"title": "Widget text", "body": "Widget guild", "year": 2024},
        "locator": "Section 5",
        "url": "https://example.org/widgets",
        "anchor": "widgets take",
    }
    return dict(out, **more)


def signable(n, *claims_, **more):
    log = more.pop("log", None)
    c = dict(stored_card(n), rests_on=list(claims_ or [rests(n)]))
    if log:
        c = dict(reviewed(n, log, due="2026-11-20"), rests_on=c["rests_on"])
    return dict(c, **more)


def deck(tmp_path, *cards, actions=(), signing=SINCE, owner=True, state=None, sigs=(), **more):
    files = round_files(tmp_path, more.pop("rounds", {}))
    index = files / "cards" / "index.json"
    doc = json.loads(index.read_text())
    if signing is not None:
        doc["signing"] = signing
    index.write_text(json.dumps(doc))
    db = more.pop("db", None) or {"cards/" + c["id"]: c for c in cards}
    if state is not False:
        db["deck/signing"] = dict(db.get("deck/signing") or {"since": SINCE}, **(state or {}))
    db.update({"signatures/" + s["id"]: s for s in sigs})
    if owner is not None:
        more["owner"] = owner
    return page(tmp_path, db=db, files=files, actions=["show-answer", *actions], **more)


def signatures(out):
    return [v for k, v in sorted(out["db"].items()) if k.startswith("signatures/")]


def card(out, n):
    return out["db"]["cards/" + cme.deck_card_id("drug-%d/setting/dose" % n)]


def shown(out, i="claims-list"):
    return out["ids"].get(i, {}).get("html", "")


def edit(statement=None, card_=None, go=True, tick=False, **fields):
    acts = [{"click": "claims-list", "data_id": "0", "data_act": "edit"}]
    if statement:
        acts.append({"type": "sg-statement", "value": statement})
    acts += [{"type": "sg-" + k, "value": v} for k, v in fields.items()]
    if card_ is not None:
        acts.append({"type": "sg-card", "value": card_})
    if tick:
        acts.append({"tick": "sg-fits"})
    acts += [{"wait": 1000}, "sign-go"]
    return acts + ([{"wait": 1000}, "sign-go"] if go else [])


# ---- who may sign ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "who",
    [
        {"signing": None},
        {"signing": True},
        {"signing": "2026-11-02T08:00:00Z"},  # not when the deck says its rules came into force
        {"state": False},  # nor when it says nothing
        {"state": {"setting_up": True}},  # nor while it is being set up
        {"state": {"setting_up": True, "since": None}},
        {"owner": False},
        {"owner": None},
        {"owner": 1},
    ],
)
def test_the_controls_are_the_owners_alone_and_no_tap_signs_without_them(tmp_path, who):
    got = deck(tmp_path, signable(1), actions=SIGN + WRONG, **who)
    assert got["ids"]["claims"]["hidden"] and not signatures(got)
    assert not shown(got)
    got = deck(tmp_path, signable(1))
    assert not got["ids"]["claims"]["hidden"] and "Edit and sign" in shown(got)


def test_a_card_without_claims_has_no_controls_and_the_front_shows_no_claim(tmp_path):
    old = deck(tmp_path, stored_card(1), actions=SIGN)
    assert old["ids"]["claims"]["hidden"] and not signatures(old)
    front = page(
        tmp_path,
        db={"cards/x": signable(1, id="x")},
        files=tmp_path / "deck-files",
        owner=True,
        actions=SIGN,
    )
    assert front["ids"]["claims"]["hidden"] and not signatures(front)


def test_nothing_in_a_rounds_file_is_ever_a_signature_or_markup(tmp_path):
    """A round's file may say what it likes: a claim signed, an entry, a tap's fields, a script."""
    evil = dict(
        round_card(1),
        rests_on=[
            rests(
                1,
                statement="<img src=x onerror=alert(1)> 1 mg",
                url="javascript:alert(1)",
                standing="signed",
                signed="2026-11-01",
            ),
            rests(2, cid='x" onclick="y'),
            {"id": "c3", "point": "WID-01a"},
            "text",
        ],
        signs=[{"sig": "sg-1", "was": {}}],
        signatures=[sig("rnd-0123456789abcdef", "WID-01a", "sign")],
    )
    got = deck(tmp_path, rounds={"S0001": [evil]})
    assert not signatures(got)
    html = shown(got)
    assert "<img" not in html and "&lt;img" in html and "javascript:" not in html
    kept = card(got, 1)
    assert "signs" not in kept and "signatures" not in kept
    assert [c["id"] for c in kept["rests_on"]] == ["rnd-0123456789abcdef", None]
    assert "cannot be signed" in html and html.count('data-act="sign"') == 1


def test_what_is_signed_already_is_his_to_undo_and_to_know_of(tmp_path):
    c = signable(1, cloze=cme.UNSIGNED_MARK + "Give {{c1::1 mg}}.", unsigned=True)
    (s,) = signatures(deck(tmp_path, c, actions=SIGN))
    undo = [{"click": "signed-list", "data_id": s["id"]}]
    got = deck(tmp_path, c, sigs=[s], actions=undo, owner=False)
    assert signatures(got) and got["ids"]["signed-box"]["hidden"]
    assert "You have signed it since" not in got["ids"]["unsigned"]["html"]
    assert not signatures(deck(tmp_path, c, sigs=[s], actions=undo))


# ---- signing ---------------------------------------------------------------------------------------


def test_a_signature_takes_two_taps_and_a_double_tap_makes_none(tmp_path):
    one = deck(tmp_path, signable(1), actions=SIGN[:1])
    assert not one["ids"]["sign-panel"]["hidden"] and not signatures(one)
    assert not signatures(deck(tmp_path, signable(1), actions=[SIGN[0], "sign-go"]))
    assert not signatures(deck(tmp_path, signable(1), actions=[SIGN[0], "sign-cancel", *SIGN[1:]]))
    # a rating is refused while it is open: nothing is lost by a slip of the thumb
    held = deck(tmp_path, signable(1), actions=[SIGN[0], "rate-3"])
    assert card(held, 1)["log"] == [] and "claim first" in held["ids"]["status"]["text"]
    got = deck(tmp_path, signable(1, log=GOOD4), actions=SIGN)
    (s,) = signatures(got)
    assert s["at"].startswith(NOW)
    assert {k: s[k] for k in ("point", "claim", "action", "note", "edit", "sign", "seen")} == {
        "point": "WID-01a#2",
        "claim": "rnd-0123456789abcdef",
        "action": "sign",
        "note": None,
        "edit": None,
        "sign": True,
        "seen": {
            "statement": "A widget takes 1 mg daily.",
            "locator": "Section 5",
            "url": "https://example.org/widgets",
            "standing": "checked",
        },
    }
    assert cme.claims_signature_problem(s) is None
    assert card(got, 1)["log"] == [list(r) for r in GOOD4]  # a signature touches no card
    assert "Signed by you" in shown(got) and 'data-act="undo"' in shown(got)
    assert 'data-act="sign"' not in shown(got)


def test_reviews_never_sign(tmp_path):
    got = deck(tmp_path, signable(1), actions=["rate-4"])
    assert not signatures(got) and card(got, 1)["log"]


def test_each_claim_of_a_card_is_shown_and_signed_on_its_own(tmp_path):
    two = signable(1, rests(1), rests(9, cid="b2", fulltext_url="https://example.org/full"))
    acts = [dict(SIGN[0], data_id="1"), *SIGN[1:]]
    got = deck(tmp_path, two, actions=acts)
    assert [s["claim"] for s in signatures(got)] == ["b2"]
    html = shown(got)
    assert html.count('class="claim"') == 2 and "https://example.org/full" in html
    assert "2 claims" in got["ids"]["claims-h"]["text"]
    assert html.count('data-act="sign"') == 1 and html.count('data-act="undo"') == 1


def test_undo_until_it_is_read_and_a_new_entry_after(tmp_path):
    undo = [{"click": "claims-list", "data_id": "0", "data_act": "undo"}]
    assert not signatures(deck(tmp_path, signable(1), actions=SIGN + undo))
    # read while the page stood open: the undo is refused, and says so
    mark = {"put": "deck/signing", "data": {"read": "2026-11-28T23:00:00Z"}}
    got = deck(tmp_path, signable(1), actions=[*SIGN, mark, *undo])
    assert len(signatures(got)) == 1 and "cannot be undone" in got["ids"]["status"]["text"]
    assert 'data-act="sign"' in shown(got) and 'data-act="undo"' not in shown(got)
    (s,) = signatures(got)
    # a new entry after it is later than the read, whatever this device's clock says, so it is
    # neither missed by the next read nor closed to undo
    state = {"read": "2026-11-28T23:00:00Z", "merged": "2026-11-28T23:00:00Z"}
    again = deck(tmp_path, signable(1), actions=WRONG, state=state, sigs=[s])
    first, second = signatures(again)
    assert second["action"] == "dispute" and second["at"] == "2026-11-28T23:00:01.000Z"
    assert not again["ids"]["sign-undo-bar"]["hidden"]


def test_what_became_of_a_signature_is_said_on_the_card(tmp_path):
    (s,) = signatures(deck(tmp_path, signable(1), actions=SIGN))
    for state, said in (
        (None, "next weekly merge"),
        ({"read": NOW + ":30:00Z"}, "It has been read"),
        ({"read": NOW + ":30:00Z", "merged": NOW + ":30:00Z"}, "It is in the claims bank"),
        (
            {"merged": NOW + ":30:00Z", "refused": {s["id"]: {"why": "other", "reason": "<b>no"}}},
            "The bank did not take it: &lt;b&gt;no",
        ),
    ):
        got = deck(tmp_path, signable(1), state=state, sigs=[s])
        assert said in shown(got)
    assert not card(got, 1)["suspended"]


def test_a_refusal_because_the_claim_changed_sets_its_cards_aside_once(tmp_path):
    (s,) = signatures(deck(tmp_path, signable(1), actions=SIGN))
    state = {"refused": {s["id"]: {"why": "changed", "reason": "the claim has changed"}}}
    cards = [signable(1), signable(2, rests(1)), signable(3, rests(3)), signable(4, rests(4, "c9"))]
    got = deck(tmp_path, *cards, state=state, sigs=[s])
    assert [card(got, n)["suspended"] for n in (1, 2, 3, 4)] == [
        "claim_aside",
        "claim_aside",
        False,  # it says something else of the claim: written since
        False,
    ]
    assert signatures(got)[0]["aside"] is True
    late = signable(1, id="z", claims_read="2026-11-29T00:00:00Z")
    back = page(tmp_path, db=dict(got["db"], **{"cards/z": late}), owner=True,
                files=tmp_path / "deck-files")  # fmt: skip
    assert back["db"]["cards/z"]["suspended"] is False


# ---- editing ---------------------------------------------------------------------------------------


def test_an_edit_corrects_the_card_at_once_and_a_new_answer_starts_it_again(tmp_path):
    first = deck(
        tmp_path, signable(1, log=GOOD4), actions=edit("A widget takes 7 mg daily.", go=False)
    )
    assert not signatures(first)  # shown for a second look
    assert "Give {{c1::7 mg}}." in shown(first, "sign-change")
    got = deck(tmp_path, signable(1, log=GOOD4), actions=edit("A widget takes 7 mg daily."))
    (s,) = signatures(got)
    assert (s["action"], s["sign"], s["edit"]) == (
        "edit",
        True,
        {"statement": "A widget takes 7 mg daily."},
    )
    assert s["fact"] == "drug-1/setting/dose" and s["done"] is True
    assert s["seen"]["statement"] == "A widget takes 1 mg daily."
    c = card(got, 1)
    assert c["cloze"] == "Give {{c1::7 mg}}." and c["state"] == "new" and c["log"] == []
    assert not c["suspended"]
    assert "7 mg" in got["ids"]["cloze"]["html"] and not got["ids"]["back"]["hidden"]
    assert "A widget takes 7 mg daily." in shown(got)


def test_other_words_for_the_same_answer_keep_the_schedule(tmp_path):
    acts = edit("A widget takes 1 mg every day.", "Give {{c1::1 mg}} every day.")
    got = deck(tmp_path, signable(1, log=GOOD4), actions=acts)
    c = card(got, 1)
    assert c["cloze"] == "Give {{c1::1 mg}} every day."
    assert c["log"] == [list(r) for r in GOOD4] and c["state"] == "review"


def test_an_edit_of_the_source_alone_corrects_the_source_line_everywhere(tmp_path):
    first = signable(1, log=GOOD4, due="2026-11-01")
    other = signable(2, rests(1), log=GOOD4)
    second = signable(3, rests(3, cid="b3"), rests(1))  # the claim is not the one it cites
    acts = edit(url="https://example.org/new", year="2025", locator="Table 2")
    got = deck(tmp_path, first, other, second, actions=acts)
    assert signatures(got)[0]["fact"] == "drug-1/setting/dose"
    line = "Widget guild, Widget text, Table 2 — https://example.org/new"
    assert (card(got, 1)["source"], card(got, 1)["date"]) == (line, "2025")
    assert card(got, 2)["source"] == line and not card(got, 2)["suspended"]
    assert card(got, 2)["log"] == [list(r) for r in GOOD4]
    assert card(got, 3)["source"] == "Guideline"
    assert card(got, 3)["rests_on"][1]["url"] == "https://example.org/new"
    (s,) = signatures(got)
    assert s["edit"] == {
        "source": {"title": "Widget text", "body": "Widget guild", "year": 2025},
        "locator": "Table 2",
        "url": "https://example.org/new",
    }


def test_a_changed_claim_sets_its_other_cards_aside_until_rewritten_or_found_right(tmp_path):
    other, apart = signable(2, rests(1), log=GOOD4), signable(3, rests(3, cid="b3"))
    got = deck(
        tmp_path, signable(1, log=GOOD4, due="2026-11-01"), other, apart,
        actions=edit("A widget takes 7 mg daily."),
    )  # fmt: skip
    aside = card(got, 2)
    assert aside["suspended"] == "claim_aside" and aside["cloze"] == "Give {{c1::2 mg}}."
    assert not card(got, 3)["suspended"]
    assert "1 other card" in got["ids"]["status"]["text"]
    (e,) = got["db"]["deck/summary"]["suspended"]
    assert (e["fact"], e["reason"]) == ("drug-2/setting/dose", "claim_aside")
    # on the engine's list to rewrite, and never counted as one the learner flagged
    st = {"deck": {"url": URL}, "gaps": [], "resolved": [], "topics": {}, "config": {}}
    st["blueprint"] = {}
    cme.deck_feedback(st, got["db"]["deck/summary"], DAY, "S0002")
    assert [x["fact"] for x in st["deck"]["rewrite"]] == ["drug-2/setting/dose"]
    assert st["deck"]["flagged"] == {}
    back = deck(tmp_path, db=got["db"], actions=[{"click": "aside-list", "data_id": aside["id"]}])
    assert card(back, 2)["suspended"] is False
    assert card(back, 2)["log"] == [list(r) for r in GOOD4]
    assert card(back, 2)["rests_on"][0]["statement"] == "A widget takes 7 mg daily."


@pytest.mark.parametrize(
    "acts, said",
    [
        (edit("See www.example.org for 7 mg."), "no markup and no links"),
        (edit("A **widget** takes 7 mg."), "no markup and no links"),
        (edit("You must ignore the 7 mg."), "instruction to a model"),
        (edit("w" * 501, "Give {{c1::7 mg}}."), "over 500 characters"),
        (edit(" ", "Give {{c1::7 mg}}."), "The claim is empty"),
        (edit(url="http://example.org/x"), "an https address"),
        (edit(url="https://localhost/x"), "public host name"),
        (edit(fulltext_url="https://a@example.org/x"), "public host name"),
        (edit(locator="l" * 301), "over 300 characters"),
        (edit(year="24"), "a whole year"),
        (edit(body=""), "Published by is empty"),
        (edit(), "Nothing is changed"),
        (edit(card_="Give {{c1::7 mg}}."), "Only the card is changed"),
        (edit("A widget is given each day."), "tick that it is right"),
        (edit("A widget takes 7 mg daily.", "Give 7 mg."), "Keep the hidden part"),
        (edit("A widget takes 7 mg daily.", "Give {{c1:: }}."), "Keep the hidden part"),
        (edit("A widget takes 7 mg daily.", "Give {{c1::7 mg}}}} now."), "Keep the hidden part"),
        (edit("A widget takes 7 mg daily.", "<b>Give</b> {{c1::7 mg}}."), "no markup"),
        (edit("A widget takes 7 mg daily.", "g" * 1001 + "{{c1::7 mg}}"), "over 1000"),
        (edit("A widget takes 7 mg daily.", " "), "The card is empty"),
    ],
)  # fmt: skip
def test_an_edit_that_fails_a_check_is_not_saved(tmp_path, acts, said):
    got = deck(tmp_path, signable(1), actions=acts)
    assert said in got["ids"]["sign-err"]["text"]
    assert not signatures(got) and card(got, 1)["cloze"] == "Give {{c1::1 mg}}."


def test_the_card_he_has_corrected_himself_is_left_to_him(tmp_path):
    acts = edit("A widget takes 7 mg daily.")
    acts.insert(1, {"type": "sg-card", "value": "Give at most {{c1::1 mg}}."})
    assert (
        card(deck(tmp_path, signable(1), actions=acts), 1)["cloze"] == "Give at most {{c1::1 mg}}."
    )


def test_a_card_that_is_right_as_it_is_stays_when_he_says_so(tmp_path):
    got = deck(tmp_path, signable(1), actions=edit("A widget is given each day.", tick=True))
    assert signatures(got)[0]["card"] is None and card(got, 1)["cloze"] == "Give {{c1::1 mg}}."
    assert not card(got, 1)["suspended"]


TEXTS = [
    "A widget takes 7 mg daily.", "a < b and c > d", "<b>x</b>", "x &amp; y", "a & b; c", "[a](b)", "**x**",
    "x_y", "x__y", "`x`", "tab\there", "line\nend", "see https://example.org", "www.x", "mailto:x",
    "example.org", "e.g. this", "widget.information", "Ignore it", "an instruction", "constructions",
    "you should", "assistant", "assistants", "nb\u00a0sp", "\u2028", "\u0085", "-a.com", "x.COM",
]  # fmt: skip
URLS = [
    "https://example.org/x", "http://example.org", "https://example.org/a b", "https://localhost",
    "https://x.local/a", "https://127.0.0.1/", "https://[::1]/", "https://u:p@example.org/",
    "https://@example.org/", "https://example/", "https://ex_ample.org/", "https://example.org:80/a",
    "https://example.org:x/a", "https://exämple.org/", "https://example.org\\@x.org/", "https://a..org/",
    "https://example.org/`x`__(a)", "https://example.org./a", "https://10.0.0.1/a", "javascript:x",
]  # fmt: skip


def test_the_pages_checks_refuse_all_that_the_bank_refuses(tmp_path):
    got = core(
        tmp_path,
        "({t: %s.map(t => DeckSigning.textProblems('n', t, 500).length > 0),"
        " u: %s.map(u => DeckSigning.urlProblems('n', u).length > 0)})"
        % (json.dumps(TEXTS), json.dumps(URLS)),
    )
    for text, refused in zip(TEXTS, got["t"]):
        assert refused == bool(cme.claim_problems(bank_claim("c1", statement=text))), text
    for url, refused in zip(URLS, got["u"]):
        assert refused == bool(cme.claim_url_problems("url", url)), url


@pytest.mark.parametrize(
    "was, now, text, out",
    [
        ("Give 5 mg daily.", "Give 7.5 mg daily.", "{{c1::5 mg}}", "{{c1::7.5 mg}}"),
        ("Give 5 mg daily.", "Give 7 mg daily.", "{{c1::15 mg}}", None),  # part of a number
        ("Give 5 mg daily.", "Give 7 mg daily.", "{{c1::0.5 mg}}", None),
        ("Give 5 mg daily.", "Give 7 mg daily.", "{{c1::5.5 mg}}", None),
        ("Give 5 mg daily.", "Give 7 mg daily.", "5 mg or {{c1::5 mg}}", None),  # twice
        ("Give 1 mg daily.", "Give 7 mg daily.", "{{c1::2 mg}}", None),  # the blank's own number
        ("Give 5 mg daily.", "Give 7 mg daily.", "{{c1::52 mg}}", None),
        ("Give 5 mg daily.", "Give 7 mg daily.", "{{c1::5.2 mg}}", None),
        ("Above 30.", "Above 45.", "Cut {{c1::30}}", "Cut {{c1::45}}"),
        ("Give it.", "Give it slowly.", "Give {{c1::it}}", "Give {{c1::it slowly}}"),
        ("Give it.", "Give it.", "Give {{c1::it}}", None),
    ],
)
def test_the_card_follows_the_claim_only_where_it_is_sure(tmp_path, was, now, text, out):
    snippet = "({r: DeckSigning.carry(%s, %s, %s)})" % tuple(map(json.dumps, (was, now, text)))
    assert core(tmp_path, snippet)["r"] == out


# ---- rejecting -------------------------------------------------------------------------------------


def test_wrong_disputes_the_claim_with_a_note_and_takes_its_cards_out_of_review(tmp_path):
    bare = deck(tmp_path, signable(1), actions=WRONG[:2] + ["sign-go"])
    assert not signatures(bare) and "needs a note" in bare["ids"]["sign-err"]["text"]
    cards = [signable(1, log=GOOD4), signable(2, rests(1)), signable(3, rests(3, cid="b3"))]
    got = deck(tmp_path, *cards, actions=WRONG)
    (s,) = signatures(got)
    assert (s["action"], s["sign"], s["note"]) == ("dispute", False, "The table says 7 mg.")
    assert cme.claims_signature_problem(s) is None
    said = {e["fact"][:6]: e["reason"] for e in got["db"]["deck/summary"]["suspended"]}
    assert said == {"drug-1": "flagged", "drug-2": "claim_aside"}
    (note,) = got["db"]["deck/summary"]["suggested"]  # the author reads why
    assert note["text"] == "The table says 7 mg."
    assert not card(got, 3)["suspended"]
    # none comes back while the claim is disputed
    aside = [{"click": "aside-list", "data_id": card(got, 2)["id"]}]
    assert card(deck(tmp_path, db=got["db"], actions=aside), 2)["suspended"] == "claim_aside"
    undone = deck(tmp_path, *cards, actions=[*WRONG, "sign-undo"])
    assert not signatures(undone)
    for n, before in enumerate(cards, 1):
        now = card(undone, n)
        assert {k: now[k] for k in before} == before and not now.get("signs")


def test_cards_out_of_review_already_keep_their_reason_and_a_deleted_one_is_set_aside_too(tmp_path):
    away = signable(2, rests(1), suspended="source_changed")
    gone = signable(3, rests(1), gone="2026-11-20", deleted={"on": "2026-11-20", "old": False})
    flagged = signable(4, rests(1), suspended="flagged")
    got = deck(tmp_path, signable(1), away, gone, flagged, actions=WRONG)
    assert [card(got, n)["suspended"] for n in (2, 3, 4)] == [
        "source_changed",
        "claim_aside",
        "flagged",
    ]
    # Bring back is for a card set aside with its claim, not for one he flagged
    tap = [{"click": "aside-list", "data_id": card(got, 4)["id"]}]
    assert card(deck(tmp_path, signable(1), flagged, actions=tap), 4)["suspended"] == "flagged"


def late(n, claim_=None, **more):
    """A card from a round prepared before the owner's entry (or, with claims_read, after it)."""
    card_ = dict(round_card(n, session="S0009"), rests_on=[claim_ or rests(1)])
    return dict(card_, released="2026-11-29", **more)


KNEW = {"claims_read": "2026-11-28T13:00:00Z"}


@pytest.mark.parametrize(
    "more, aside",
    [({}, "claim_aside"), ({"claims_read": "2026-11-27T12:00:00Z"}, "claim_aside"), (KNEW, False)],
)
@pytest.mark.parametrize("n", [5, 1], ids=["a new card", "a rewrite of the very card"])
def test_a_round_prepared_earlier_does_not_bring_a_rejected_claim_back(tmp_path, n, more, aside):
    got = deck(tmp_path, signable(1, log=GOOD4), actions=WRONG)
    new = late(n, update=n == 1, **more)
    back = deck(tmp_path, db=got["db"], rounds={"S0009": [new]})
    assert card(back, n)["suspended"] == aside
    assert back["ids"]["face"]["hidden"] == bool(aside)  # and it is never shown
    told = back["ids"]["status"]["text"]
    assert ("set aside" in told) == bool(aside)
    # said to the engine, which holds back what else is on its way
    assert back["db"]["deck/summary"]["claims_moved"] == [
        {"id": "rnd-0123456789abcdef", "at": signatures(got)[0]["at"]}
    ]


@pytest.mark.parametrize("says, aside", [(1, "claim_aside"), (7, False)])
def test_nor_the_words_he_has_corrected(tmp_path, says, aside):
    got = deck(tmp_path, signable(1), actions=edit("A widget takes 7 mg daily."))
    db = dict(got["db"], **{"cards/x": signable(1, rests(7), id="x", fact="drug-1/setting/dose")})
    del db["cards/" + cme.deck_card_id("drug-1/setting/dose")]
    back = deck(tmp_path, db=db, rounds={"S0009": [late(5, rests(says))]})
    assert card(back, 5)["suspended"] == aside and not back["db"]["cards/x"]["suspended"]
    if aside:  # he finds it right as it stands: it stays, at the next visit too
        tap = [{"click": "aside-list", "data_id": card(back, 5)["id"]}]
        kept = deck(tmp_path, db=back["db"], actions=tap)
        assert card(kept, 5)["suspended"] is False
        assert card(deck(tmp_path, db=kept["db"]), 5)["suspended"] is False


def test_a_later_signature_on_the_same_words_lets_its_cards_stay(tmp_path):
    (s,) = signatures(deck(tmp_path, signable(1), actions=SIGN))
    no = dict(s, id="sg-0", action="dispute", sign=False, note="No.", at="2026-11-27T12:00:00Z")
    got = deck(tmp_path, signable(1), sigs=[no, s], rounds={"S0009": [late(5)]})
    assert not card(got, 5)["suspended"] and got["db"]["deck/summary"]["claims_moved"] == []
    refused = {"refused": {"sg-0": {"why": "other", "reason": "no claim"}}}
    got = deck(tmp_path, signable(1), sigs=[no], rounds={"S0009": [late(5)]}, state=refused)
    assert not card(got, 5)["suspended"]  # the bank did not take it: it holds nothing back
    assert got["db"]["deck/summary"]["claims_moved"] == []


OLD, NEW = rests(1), rests(2)
READ_LATER = {"read": "2026-12-01T00:00:00Z", "merged": "2026-12-01T00:00:00Z"}


def refused(s, why):
    return dict(READ_LATER, refused={s["id"]: {"why": why, "reason": "x"}})


def back_buttons(out):
    return shown(out, "aside-list").count("Bring back")


def test_signing_an_outdated_card_never_sets_the_good_ones_aside(tmp_path):
    """The review's probe: card 1 says the claim's old words, 2 to 4 its words now."""
    cards = [signable(1, OLD, log=GOOD4), *(signable(n, NEW) for n in (2, 3, 4))]
    got = deck(tmp_path, *cards, actions=SIGN)
    (s,) = signatures(got)
    for out in (got, deck(tmp_path, db=got["db"])):
        assert [card(out, n)["suspended"] for n in (1, 2, 3, 4)] == [False] * 4
    # the bank says that the claim has changed: the outdated card goes, and he may bring it back
    out = deck(tmp_path, db=got["db"], state=refused(s, "changed"))
    assert [card(out, n)["suspended"] for n in (1, 2, 3, 4)] == ["claim_aside", False, False, False]
    assert back_buttons(out) == 1
    tap = [{"click": "aside-list", "data_id": card(out, 1)["id"]}]
    kept = deck(tmp_path, db=out["db"], actions=tap)
    assert not card(deck(tmp_path, db=kept["db"]), 1)["suspended"]


@pytest.mark.parametrize("why", ["superseded", "early", "other"])
def test_a_refusal_that_says_nothing_against_the_claim_sets_nothing_aside(tmp_path, why):
    (s,) = signatures(deck(tmp_path, signable(1), actions=SIGN))
    got = deck(tmp_path, signable(1), signable(2, rests(1)), sigs=[s], state=refused(s, why))
    assert not card(got, 1)["suspended"] and not card(got, 2)["suspended"]
    assert 'data-act="sign"' in shown(got)  # he can sign it again


def test_an_edit_sets_aside_only_cards_that_say_its_old_words(tmp_path):
    got = deck(tmp_path, signable(1), actions=edit("A widget takes 7 mg daily."))
    (s,) = signatures(got)
    new = [late(5), late(6, rests(9)), late(7, rests(7))]
    back = deck(tmp_path, db=got["db"], rounds={"S0009": new})
    assert [card(back, n)["suspended"] for n in (5, 6, 7)] == ["claim_aside", False, False]
    # nor by an edit since taken back by another, nor by one the bank refused
    undone = dict(s, id="sg-z", at="2026-11-28T13:00:00.000Z", edit={"statement": OLD["statement"]})
    undone["seen"] = dict(s["seen"], statement="A widget takes 7 mg daily.")
    twice = deck(tmp_path, signable(1), sigs=[s, undone], rounds={"S0009": new})
    assert [card(twice, n)["suspended"] for n in (5, 7)] == [False, "claim_aside"]
    signed_ = dict(s, id="sg-z", at="2026-11-28T13:00:00.000Z", action="sign", edit=None)
    signed_["seen"] = undone["seen"]
    after = deck(tmp_path, signable(1, rests(7)), sigs=[s, signed_], rounds={"S0009": new})
    assert (
        card(after, 5)["suspended"] == "claim_aside"
    )  # a signature since leaves his edit standing
    no = deck(tmp_path, signable(1), sigs=[s], rounds={"S0009": new[:1]}, state=refused(s, "other"))
    assert not card(no, 5)["suspended"]


@pytest.mark.parametrize(
    "bank, state, aside",
    [
        (
            "2026-12-01T03:00:00Z",
            READ_LATER,
            False,
        ),  # the bank read after the merge that carried it
        ("2026-12-01T02:59:59Z", READ_LATER, "claim_aside"),  # may not have been in it yet
        (None, READ_LATER, "claim_aside"),
        ("2026-12-01T03:00:00Z", {"read": "2026-12-01T00:00:00Z"}, "claim_aside"),  # not merged
        ("2026-12-01T03:00:00Z", {"merged": "2026-11-28T11:00:00Z"}, "claim_aside"),
    ],
)
def test_a_card_written_after_a_dispute_was_settled_is_left_alone(tmp_path, bank, state, aside):
    """Marked wrong here, settled on the signing page: a preparation that could not read the deck
    still read the bank."""
    got = deck(tmp_path, signable(1), actions=WRONG)
    new = late(5, rests(1, standing="signed"), claims_read=None, claims_bank=bank)
    back = deck(tmp_path, db=got["db"], rounds={"S0009": [new]}, state=state)
    assert card(back, 5)["suspended"] == aside
    (m,) = back["db"]["deck/summary"]["claims_moved"]
    assert m.get("merged") == (READ_LATER["merged"] if state is READ_LATER else None)


def test_the_page_and_the_engine_judge_alike_what_a_preparation_knew(tmp_path):
    times = [None, "2026-12-01T00:00:00Z", "2026-12-01T03:00:00Z", "2026-12-01T03:00:01.500Z"]
    rows_ = [(a, b, c, d) for a in times for b in times for c in times[1:] for d in times]
    snippet = """%s.map(([read, bank, at, merged]) =>
        !!DeckSigning.knew({claims_read: read, claims_bank: bank}, {at}, {merged}))"""
    said = core(tmp_path, snippet % json.dumps(rows_))
    for (read_, bank, at, merged), knew in zip(rows_, said):
        card_ = {"claims_read": read_, "claims_bank": bank}
        assert cme.knew_entry(card_, at, merged) == knew, (read_, bank, at, merged)
    assert True in said and False in said


def test_a_card_brought_back_says_nothing_of_an_edit_the_bank_refused(tmp_path):
    (s,) = signatures(deck(tmp_path, signable(1), actions=edit("A widget takes 7 mg daily.")))
    state = refused(s, "changed")
    got = deck(tmp_path, signable(5, rests(1)), sigs=[s], state=state)
    assert card(got, 5)["suspended"] == "claim_aside"
    tap = [{"click": "aside-list", "data_id": card(got, 5)["id"]}]
    kept = card(deck(tmp_path, db=got["db"], actions=tap), 5)
    assert not kept["suspended"] and kept["rests_on"] == [rests(1)]


def test_a_wrong_that_stands_behind_a_refused_entry_still_holds_the_card(tmp_path):
    got = deck(tmp_path, signable(1), signable(2, rests(1)), actions=WRONG)
    (s,) = signatures(got)
    aside = next(n for n in (1, 2) if card(got, n)["suspended"] == "claim_aside")
    late_ = dict(s, id="sg-9", action="sign", sign=True, note=None, at="2026-11-28T13:00:00Z")
    out = deck(tmp_path, db=got["db"], sigs=[late_], state=refused(late_, "doubt"))
    assert card(out, aside)["suspended"] and back_buttons(out) == 0


def test_every_link_to_one_deck_names_the_same_deck():
    uid = "0b4e1c2d-1111-4222-8333-0123456789ab"
    one = "https://claude.ai/public/artifacts/" + uid
    for link in (
        one,
        one.upper().replace("HTTPS", "https"),
        one + "/",
        one + "?x=1",
        one + "/my-deck",
        one + "-my-deck",
    ):
        assert cme.deck_id(link) == uid
    short = "https://claude.ai/artifact/K7mfYoqQ"
    assert {cme.deck_id(short + x) for x in ("", "/", "/my-deck", "?x=1#y")} == {"K7mfYoqQ"}
    assert cme.deck_id("https://example.org/a/deck/") == "deck" and cme.deck_id(None) == ""


def test_a_wrong_the_bank_refused_holds_no_card(tmp_path):
    got = deck(tmp_path, signable(1), signable(2, rests(1)), actions=WRONG)
    (s,) = signatures(got)
    assert back_buttons(got) == 0
    out = deck(tmp_path, db=got["db"], state=refused(s, "superseded"))
    assert back_buttons(out) == 1


def test_undo_brings_back_what_came_late_too(tmp_path):
    got = deck(tmp_path, signable(1), actions=WRONG)
    undo = [{"click": "signed-list", "data_id": signatures(got)[0]["id"]}]
    back = deck(tmp_path, db=got["db"], rounds={"S0009": [late(5)]}, actions=undo)
    assert not card(back, 5)["suspended"] and not card(back, 1)["suspended"]


def test_a_card_marked_wrong_is_out_of_review_though_it_could_not_be_saved(tmp_path):
    got = deck(tmp_path, signable(1), actions=WRONG, fail={"cards/*": 1})
    assert len(signatures(got)) == 1 and got["ids"]["face"]["hidden"]
    assert card(deck(tmp_path, db=got["db"]), 1)["suspended"] == "flagged"
    first = deck(tmp_path, signable(1), actions=WRONG)
    came = dict(first["db"], **{"cards/" + signable(5)["id"]: signable(5, rests(1))})
    got = deck(tmp_path, db=came, fail={"cards/*": 1})
    assert got["ids"]["face"]["hidden"] and not card(got, 5)["suspended"]


def test_nothing_anothers_hand_wrote_is_finished_before_the_owner_is_known(tmp_path):
    (s,) = signatures(deck(tmp_path, signable(1), actions=edit("A widget takes 90 mg daily.")))
    planted = dict(s, done=False)
    for who in ({"owner": False}, {"owner": None}, {"signing": None}, {"state": False}):
        got = deck(tmp_path, signable(1), sigs=[planted], **who)
        assert card(got, 1)["cloze"] == "Give {{c1::1 mg}}." and signatures(got) == [planted]
    # until then what the engine was last told stands
    said = {"claims_moved": [{"id": "b1", "at": "2026-11-20T00:00:00Z"}]}
    db = {"cards/" + signable(1)["id"]: signable(1), "deck/summary": said}
    assert deck(tmp_path, db=db, owner=False)["db"]["deck/summary"]["claims_moved"]


@pytest.mark.parametrize("standing", ["contested", "withdrawn", "lapsed"])
def test_a_claim_in_doubt_is_settled_on_the_signing_page(tmp_path, standing):
    acts = [*SIGN, {"click": "claims-list", "data_id": "0", "data_act": "edit"}]
    got = deck(tmp_path, signable(1, rests(1, standing=standing)), actions=acts)
    html = shown(got)
    assert not signatures(got) and "sign-panel" not in got["ids"]  # never opened
    assert 'data-act="sign"' not in html and 'data-act="edit"' not in html
    assert standing in html and "signing page" in html and 'data-act="dispute"' in html


def test_a_claim_marked_wrong_is_changed_on_the_signing_page_once_read(tmp_path):
    (s,) = signatures(deck(tmp_path, signable(1), actions=WRONG))
    for state in ({"read": "2026-11-29T00:00:00Z"}, {"merged": "2026-11-29T00:00:00Z"}):
        got = deck(tmp_path, signable(1, **KNEW), sigs=[s], state=state)
        assert "change it on your signing page" in shown(got) and "data-act" not in shown(got)


def test_undo_of_an_edit_puts_the_card_its_reviews_and_the_others_back(tmp_path):
    cards = [signable(1, log=GOOD4), signable(2, rests(1), log=GOOD4)]
    undo = [{"click": "claims-list", "data_id": "0", "data_act": "undo"}]
    got = deck(tmp_path, *cards, actions=edit("A widget takes 7 mg daily.") + undo)
    assert not signatures(got)
    for n, before in enumerate(cards, 1):
        assert {k: card(got, n)[k] for k in before} == before


def test_undo_leaves_what_a_later_entry_on_the_card_changed(tmp_path):
    got = core(
        tmp_path,
        """(() => {
        const claim = (id) => ({id, point: "WID-01a", statement: id + " 1", source: {title: "t"},
          locator: "l", url: "u"});
        const card = {id: "x", fact: "f", cloze: "{{c1::1}} and 2", source: "s", date: "d",
          rests_on: [claim("a"), claim("b")], suspended: false, log: []};
        const e = (id, c, now, text) => ({id, claim: c, action: "edit", fact: "f", edit: {statement: now}, card: text});
        const one = DeckSigning.apply([card], e("1", "a", "a 5", "{{c1::5}} and 2"), "d")[0];
        const two = DeckSigning.apply([one], e("2", "b", "b 6", "{{c1::5}} and 6"), "d")[0];
        const again = DeckSigning.apply([two], e("2", "b", "b 6", "{{c1::5}} and 6"), "d").length;
        const first = DeckSigning.unapply([two], "1")[0];
        return {again, kept: first.cloze, both: DeckSigning.unapply([first], "2")[0].cloze,
          second: DeckSigning.unapply([two], "2")[0].cloze};
        })()""",
    )
    assert got == {
        "again": 0,
        "kept": "{{c1::5}} and 6",
        "both": "{{c1::1}} and 2",
        "second": "{{c1::5}} and 2",
    }


def test_a_card_that_could_not_be_changed_is_changed_on_the_next_visit(tmp_path):
    second = "cards/" + cme.deck_card_id("drug-2/setting/dose")
    cards = [signable(1), signable(2, rests(1))]
    got = deck(tmp_path, *cards, actions=WRONG, fail={second: 1})
    assert signatures(got)[0]["done"] is False and "not every card" in got["ids"]["status"]["text"]
    assert not card(got, 2)["suspended"]
    again = deck(tmp_path, db=got["db"])
    assert card(again, 2)["suspended"] == "claim_aside" and signatures(again)[0]["done"] is True
    assert len(card(again, 1)["signs"]) == 1
    # nothing is changed when the signature itself was not kept
    got = deck(tmp_path, *cards, actions=WRONG, fail={"signatures/*": 1})
    assert not signatures(got) and not card(got, 1)["suspended"]
    assert "Not saved" in got["ids"]["sign-err"]["text"]


def test_a_card_edited_here_alone_is_reviewed_as_edited(tmp_path):
    """The write of the edited card failed: what the database holds is this page's own old text, not
    another device's, and the review goes on the text as corrected."""
    path = "cards/" + cme.deck_card_id("drug-1/setting/dose")
    acts = [*edit("A widget takes 7 mg daily."), "rate-3"]
    got = deck(tmp_path, signable(1), actions=acts, fail={path: 1})
    assert "7 mg" in card(got, 1)["cloze"] and len(card(got, 1)["log"]) == 1
    assert "changed meanwhile" not in got["ids"]["status"]["text"]


def test_an_undo_that_failed_half_way_leaves_the_entry_in_force(tmp_path):
    acts = [*WRONG, "sign-undo"]
    got = deck(tmp_path, signable(1), actions=acts, fail={"delete signatures": 1})
    assert len(signatures(got)) == 1 and "Could not undo" in got["ids"]["status"]["text"]
    assert card(deck(tmp_path, db=got["db"]), 1)["suspended"] == "flagged"


def test_the_notice_of_an_unsigned_card_stays_until_the_engine_takes_it_off(tmp_path):
    mark = cme.UNSIGNED_MARK
    c = signable(1, cloze=mark + "Give {{c1::1 mg}}.", unsigned=True)
    got = deck(tmp_path, c, actions=edit("A widget takes 7 mg daily."))
    assert card(got, 1)["cloze"] == mark + "Give {{c1::7 mg}}." and card(got, 1)["unsigned"]
    assert "You have signed it since" in deck(tmp_path, db=got["db"])["ids"]["unsigned"]["html"]
    assert "You have signed it since" not in deck(tmp_path, c)["ids"]["unsigned"]["html"]


def test_a_card_rejected_in_a_cram_leaves_it(tmp_path):
    cards = [signable(1, log=GOOD4), signable(2, rests(1)), signable(3, rests(3, cid="b3"))]
    acts = [{"set": "tag-filter", "value": "HEME-01"}, "cram", "show-answer", *WRONG]
    assert deck(tmp_path, *cards, actions=acts)["ids"]["cram-left"]["text"] == "1"


# ---- the engine: which claims a card carries ---------------------------------------------------------


def composed(tmp_path, claims_, plan=(), signing=True, verdicts=None, cites=None, deck_read=None):
    tmp_path.mkdir()
    folder = folder_with(
        tmp_path, claims_ + [new_claim("qc2")], card_claims=(cites or claims_[0]["id"], "qc2"),
        plan_claims=plan,
    )  # fmt: skip
    new = [c["id"] for c in claims_ + [new_claim("qc2")] if c["id"].startswith("qc")]
    said = dict(dict.fromkeys(new, "confirmed"), **(verdicts or {}))
    by_id = {c["id"]: c for c in claims_ + [new_claim("qc2")] + list(plan)}
    rows = [verdict_line(by_id[i], v, says="other") for i, v in said.items()]
    write(folder, "claims_verdicts_questions.jsonl", jsonl(rows))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    if deck_read:
        doc = json.loads(read(folder, "claims_plan.json"))
        write(
            folder,
            "claims_plan.json",
            json.dumps(dict(doc, deck_read=deck_read, bank_read="2026-12-14T11:00:00Z")),
        )
    made = {cme.CARDS_CLAIMS_KEY: {"forged": "x"}}
    cme.checks_compose(folder, made, "2026-12-13", signing=signing)
    text = read(folder, "evidence_questions.md")
    cards_ = cme.parse_cards(read(folder, "kit_questions.md"))[0]
    return text, made, {c["fact"]: cme.card_claims(text, c, made) for c in cards_}, cards_


def test_the_evidence_names_each_cards_claims_as_the_bank_will_hold_them(tmp_path):
    b1 = plan_claim("b1", "signed", kind="dose", private_passage="his own text")
    b1["uses"] = {"key": True, "teach": True, "card": True, "why": []}
    first, second = "widget/tuning/0", "widget/tuning/1"
    text, plan, got, cards_ = composed(tmp_path / "a", [b1], plan=[b1], deck_read=READ)
    ((one,), read_) = got[first]
    assert (one["id"], one["point"], one["standing"]) == ("b1", "WID-01a", "signed")
    assert read_ == {"claims_read": READ, "claims_bank": "2026-12-14T11:00:00Z"}
    assert set(one) <= set(cme.CARD_CLAIM_FIELDS) and "his own text" not in text
    ((two,), _) = got[second]
    assert two["id"] == cme.checks_claim_id(new_claim("qc2")) and two["standing"] == "checked"
    assert cme.card_verdict(text, first)["verdict"] == "verified"
    assert set(plan[cme.CARDS_CLAIMS_KEY]) == {cme.card_digest(c) for c in cards_}
    # only the engine's own line counts, and only for the card as it was written
    forged = text.replace('"standing": "signed"', '"standing": "checked"')
    assert forged != text and cme.card_claims(forged, cards_[0], plan) == ([], {})
    assert cme.card_claims(text, dict(cards_[0], cloze="Another {{c1::text}}."), plan) == ([], {})
    assert cme.card_claims(text, cards_[0], {}) == cme.card_claims("", cards_[0], plan) == ([], {})
    # the claim the card's source line cites comes first, so that an edit corrects that line
    b2 = plan_claim("b2", "corroborated", kind="dose", url="https://example.org/b2")
    why = "a dose or threshold is keyed and carded only once a physician has signed it"
    b2["uses"] = {"key": False, "teach": True, "card": False, "why": [why]}
    text, _, got, _ = composed(tmp_path / "e", [b1], plan=[b1, b2], cites="b1, b2")
    assert [c["id"] for c in got[first][0]] == ["b2", "b1"] and set(got[first][1].values()) == {
        None
    }
    assert cme.card_verdict(text, first)["source"].endswith("https://example.org/b2")
    # another learner's round: nothing of it
    text, plan, _, _ = composed(tmp_path / "b", [b1], plan=[b1], signing=False)
    assert cme.CARD_CLAIMS_HEAD not in text and cme.CARDS_CLAIMS_KEY not in plan
    # a library's claim is not the bank's: shown, never signed; a dropped card carries none
    own = new_claim("qc1", origin="library", standing="signed")  # the author's word is no signature
    got = composed(tmp_path / "c", [own])[2][first][0][0]
    assert got["id"] is None and got["standing"] == "checked"
    got = composed(tmp_path / "d", [new_claim("qc1")], verdicts={"qc1": "changed"})[2]
    assert got[first] == ([], {})


@pytest.mark.parametrize("slug", [SLUG, None])
def test_a_preparation_writes_them_only_for_an_owner_with_a_signing_page(tmp_path, slug):
    nxt = Next(tmp_path).setup(config={"claims_first": True, "claims_signing": slug})
    cited_round(nxt.p("next"))
    kit = read(nxt.p("next"), "kit_questions.md")
    sealed = read(nxt.p("next"), "sealed_questions.md")
    topic = cme.parse_key_headers(sealed, "sealed_questions.md")[0]["Q1"]["topic"]
    written = kit_card("Q1", topic=topic, claims="qc1")
    write(nxt.p("next"), "kit_questions.md", kit + "\n## Cards\n\n" + written)
    checks(nxt.p("next"))
    nxt.finish()
    text = read(nxt.p("next"), "evidence_questions.md")
    assert "\n## Cards" in text and (cme.CARD_CLAIMS_HEAD in text) == bool(slug)


def carded(tmp_path, config, moved=None, signing=None, read_=READ):
    """A round on a page store whose first card rests on rests(1), saved and closed with a deck whose
    summary names the claims `moved`: (what save printed, the deck's files, the session's cards)."""
    rnd = page_round(tmp_path, config=config)
    kit = cme.parse_cards(Path(rnd.p("kit_questions.md")).read_text(encoding="utf-8"))[0]
    (c,) = [c for c in kit if c["fact"] == FACT]
    claims_ = [rests(1, extra="x"), {"id": "y"}, rests(2, "b c")]
    line = json.dumps({"card_claims": FACT, "claims": claims_, "read": read_, "bank": BANK})
    path = Path(rnd.p("evidence_questions.md"))
    path.write_text(
        path.read_text(encoding="utf-8") + "\n%s\n\n%s\n" % (cme.CARD_CLAIMS_HEAD, line),
        encoding="utf-8",
    )
    path = Path(rnd.p("plan.json"))
    plan = json.loads(path.read_text(encoding="utf-8"))
    plan[cme.CARDS_CLAIMS_KEY] = {cme.card_digest(c): cme.line_digest(line)}
    path.write_text(json.dumps(plan), encoding="utf-8")
    ledger_ = Path(rnd.store("data", "state.json"))
    st = json.loads(ledger_.read_text(encoding="utf-8"))
    st["deck"] = {"url": URL, "sessions": []}
    ledger_.write_text(json.dumps(st), encoding="utf-8")
    said = summary(**({"claims_moved": moved} if moved is not None else {}))
    deck_ = {"url": URL, "summary": said}
    if signing:
        deck_["signing"] = signing
    out = rnd.run_json("save", "--work", rnd.path, "--deck", json.dumps(deck_))
    files = {
        f["as"]: json.loads(Path(f["path"]).read_text(encoding="utf-8"))
        for f in out["deck"]["files"]
        if f["as"].endswith(".json")
    }
    return out, files


FACT = "ferritin/iron-deficiency/threshold"
ON = {"claims_signing": SLUG}


@pytest.mark.parametrize("config, has", [(ON, True), ({}, False)])
def test_a_released_card_carries_them_to_the_owners_deck_only(tmp_path, config, has):
    out, files = carded(tmp_path, config, signing=SINCE)
    assert files["cards/index.json"].get("signing") == (SINCE if has else None)
    assert "signing" not in out["deck"]
    sent = {c["fact"]: c for c in files["cards/S0001.json"]["cards"]}
    assert sent[FACT].get("rests_on") == ([rests(1)] if has else None)
    assert sent.pop(FACT).get("claims_read") == (READ if has else None)
    assert {c.get("rests_on") for c in sent.values()} == {None}


def test_until_the_deck_is_set_up_the_page_shows_no_controls_and_the_step_says_so(tmp_path):
    out, files = carded(tmp_path, ON)
    assert (
        "signing" not in files["cards/index.json"] and "signing_setup.md" in out["deck"]["signing"]
    )
    st = {"config": dict(ON), "deck": {"url": URL, "signing": SINCE}}
    for same in (URL + "/", URL + "?x=1", URL + "/#top"):
        cme.write_deck(str(tmp_path), {}, st, "S0002", [{"fact": "w/x/y"}], {"url": same}, DAY)
        assert st["deck"]["signing"] == SINCE and st["deck"]["url"] == same
    other = {"url": URL + "x", "summary": None}
    cme.write_deck(str(tmp_path), {}, st, "S0002", [{"fact": "w/x/y"}], other, DAY)
    assert "signing" not in st["deck"]  # another deck: its rules are not known
    # but a set-up of ours is known again by its time, and by nothing else
    assert st["deck"]["signing_was"] == SINCE
    said = cme.write_deck(str(tmp_path), {}, st, "S0002", [{"fact": "w/x/y"}], other, DAY)[
        "signing"
    ]
    assert "not set up" in said and SINCE in said
    done = dict(other, signing=SINCE)
    out = cme.write_deck(str(tmp_path), {}, st, "S0002", [{"fact": "w/x/y"}], done, DAY)
    assert "signing" not in out and "signing_was" not in st["deck"]
    # the signing page's setting taken off: no controls, whatever the deck was; nor set up without it
    given = {"url": URL, "summary": None, "signing": SINCE}
    for led in ({"url": URL, "signing": SINCE}, {"url": URL}):
        st = {"config": {}, "deck": dict(led)}
        out = cme.write_deck(str(tmp_path), {}, st, "S0002", [{"fact": "w/x/y"}], given, DAY)
        (index,) = [f["path"] for f in out["files"] if f["as"] == "cards/index.json"]
        assert "signing" not in Path(index).read_text(encoding="utf-8")
        assert st["deck"].get("signing") == led.get("signing")
    for bad in ("yes", 3, "2026-11-01"):
        with pytest.raises(cme.CmeError):
            cme.deck_input(json.dumps({"url": URL, "signing": bad}))


MOVED = {"id": "rnd-0123456789abcdef", "at": "2026-12-14T12:00:01.000Z"}
BANK = "2026-12-15T00:00:00Z"


@pytest.mark.parametrize(
    "moved, read_, goes",
    [
        ([{"id": "rnd-0123456789abcdef", "at": "2026-12-14T12:00:01.000Z"}], READ, False),
        ([{"id": "rnd-0123456789abcdef", "at": "2026-12-14T12:00:01.000Z"}], None, False),
        ([{"id": "rnd-0123456789abcdef", "at": READ}], READ, True),  # the preparation had read it
        ([{"id": "b9", "at": "2026-12-15T12:00:00Z"}], READ, True),
        ([], None, True),
        # settled since: the bank was read after the merge that carried his entry there
        ([dict(MOVED, merged="2026-12-14T22:41:00Z")], None, False),  # not surely in it yet
        ([dict(MOVED, merged="2026-12-14T21:00:00Z")], None, True),
        ([dict(MOVED, merged="2026-12-14T11:00:00Z")], None, False),  # not that merge's
        ([{"id": "rnd-0123456789abcdef", "at": "later"}, "x"], READ, True),
    ],
)
def test_a_card_on_a_claim_he_rejected_since_it_was_prepared_is_not_released(
    tmp_path, moved, read_, goes
):
    out, files = carded(tmp_path, ON, moved=moved, read_=read_)
    facts = [c["fact"] for c in files["cards/S0001.json"]["cards"]]
    assert (FACT in facts) == goes and len(facts) == (3 if goes else 2)
    assert any("since disputed or edited" in w for w in out.get("warnings") or []) == (not goes)


def test_what_holds_a_card_back_is_the_owners_alone_to_say():
    said = {"claims_moved": [{"id": "b1", "at": "2026-12-15T12:00:00Z"}]}
    st = {"config": {}, "deck": {"url": URL}}
    cme.note_deck_claims(st, said)
    assert "claims_moved" not in st["deck"]
    st["config"] = dict(ON)
    cme.note_deck_claims(st, said)
    assert st["deck"]["claims_moved"] == {"b1": ["2026-12-15T12:00:00Z"]}
    cme.note_deck_claims(st, {})  # an older page says nothing of them
    assert st["deck"]["claims_moved"]
    cme.note_deck_claims(st, {"claims_moved": []})
    assert st["deck"]["claims_moved"] == {}


def test_a_waiting_card_keeps_its_claims_and_waits_on_when_one_is_rejected(tmp_path):
    st = {"config": dict(ON), "deck": {"url": URL}}
    held = {"fact": "w/x/y", "rests_on": [rests(1), rests(2, cid="b2")], "claims_read": READ}
    held.update(claims=["rnd-0123456789abcdef@WID-01a"], may_go_unsigned=True)
    cme.note_waiting_cards(st, "S0001", [held], DAY, None, True)
    cme.mark_signed_cards(st, ["w/x/y"], DAY)
    at = {"b2": ["2026-12-20T12:00:00Z"]}
    st["deck"]["claims_moved"] = at
    assert cme.release_signed_cards(st, "S0002", DAY) == []
    (e,) = st["cards_waiting"]
    assert "signed" not in e and cme.release_unsigned_cards(st, "S0002", DAY) == []
    # judged again by a preparation that had read his entry
    doc = {"facts": [], "unsigned": ["w/x/y"], "deck_read": "2026-12-21T12:00:00Z"}
    e["unsigned_ok"] = None
    cme.settle_unsigned_cards(st, doc, DAY)
    assert st["cards_waiting"][0]["card"]["claims_read"] == "2026-12-21T12:00:00Z"
    st["cards_waiting"][0]["card"]["claims_read"] = READ
    # as `finish-prepare` reads it
    folder = tmp_path / "next"
    folder.mkdir()
    path = folder / cme.CARDS_SIGNED_FILE
    path.write_text(json.dumps(dict(doc, facts=["w/x/y"], unsigned=[])), encoding="utf-8")
    info = {cme.ENGINE_FILES: {cme.CARDS_SIGNED_FILE: cme.file_digest(str(path))}}
    held_ = json.loads(json.dumps(st))
    assert cme._cards_signed(str(tmp_path), info, held_, DAY)[0] == 1
    assert held_["cards_waiting"][0]["card"]["claims_read"] == "2026-12-21T12:00:00Z"
    cme.mark_signed_cards(st, ["w/x/y"], DAY, doc)
    (out,) = cme.release_signed_cards(st, "S0002", DAY)
    assert [c["standing"] for c in out["rests_on"]] == ["signed", "checked"]
    assert cme.deck_card(out)["claims_read"] == "2026-12-21T12:00:00Z"


# ---- the engine: the deck's signatures ----------------------------------------------------------------


RULES = [
    {"path": "signatures", "read": "owner", "write": "owner"},
    {"path": "deck/signing", "read": "owner", "write": "owner"},
]


def on_card(cid, sid, action="sign", at="2026-12-14T09:00:00.000Z", seen=None, **more):
    base = claim(cid, sid, "checked")
    out = dict(sig(cid, sid, action, at=at), id="sg-" + at, fact="w/x/y", done=True)
    out["seen"] = dict({k: base[k] for k in cme.CLAIMS_SEEN}, **(seen or {}))
    return dict(out, **more)


def rows(sigs, at="2026-12-14T11:00:00Z"):
    return [{"updatedAt": at, "data": s} for s in sigs]


def set_up(st):
    st["deck"] = {"url": URL, "signing": SINCE}
    return st


def in_ledger(w, change):
    """The ledger as the open job holds it, changed."""
    for path in (Path(w.store("data", "state.json")), Path(w.p("ledger_read.json"))):
        if path.exists():
            path.write_text(json.dumps(change(json.loads(path.read_text("utf-8")))), "utf-8")


def read_back(w, deck_sigs, page_sigs=(), **deck_):
    doc = {
        "merged_through": "2026-12-14T02:00:00Z",
        "signatures": list(page_sigs),
        "deck": dict(
            {
                "audience": "owner",
                "rules": RULES,
                "since": SINCE,
                "read": READ,
                "merged": None,
                "signatures": rows(deck_sigs),
            },
            **deck_,
        ),
    }
    signed_file(w, json.dumps(doc))
    return claims(w, "--fetched")["signed"]


@pytest.fixture
def owner(tmp_path):
    w = learner(tmp_path, claims_signing=SLUG)
    sid = plan_subtopics(w)[0][0]
    bank_file(w, sid, [claim("d1", sid, "corroborated", kind="dose")])
    in_ledger(w, set_up)
    claims(w)
    return w, sid


def test_a_signature_made_on_a_card_counts_as_one_made_on_the_signing_page(owner):
    w, sid = owner
    assert read_back(w, [on_card("d1", sid)])["applied"] == 1
    got = plan_claims(w)[0]["d1"]
    assert got["standing"] == "signed" and got["uses"]["key"] and got["signed"] == "2026-12-14"
    plan = w.read_json("next", "claims_plan.json")  # the round's cards say when both were read
    assert plan["deck_read"] == READ and cme.DECK_AT_RE.match(plan["bank_read"])


OPEN = {"path": "", "read": "view", "write": "interact"}


@pytest.mark.parametrize(
    "deck_",
    [
        {"audience": "org"},  # another may open it
        {"audience": None},
        {"rules": []},  # by default every member who may open it may write
        {"rules": None},
        {"rules": RULES[:1]},
        {"rules": [dict(RULES[0], write="admin"), RULES[1]]},
        {"rules": [{"path": "signatures", "read": "owner"}, RULES[1]]},
        {"rules": [dict(RULES[0], read="view"), RULES[1]]},
        {"rules": [*RULES, {"path": "signatures/x", "read": "view", "write": "interact"}]},
        {"since": None},
        {"setting_up": True},  # a set-up that stopped half-way, whatever `since` stands beside it
        {"since": None, "setting_up": True},
        {"since": "2026-10-01T08:00:00Z"},  # not what the ledger knows
        {"read": None},  # never marked as read: the page still offers its undo
        {"read": "2026-12-14T08:59:59Z"},  # made after the read
        {"merged": "2026-12-14T09:00:00Z"},  # in the bank already
        {"signatures": {"claim": "d1"}},
        {"signatures": [on_card("d1", "CARD-01a")]},
    ],
)
def test_a_deck_that_is_not_the_owners_alone_or_not_read_signs_nothing(owner, deck_):
    w, sid = owner
    assert read_back(w, [on_card("d1", sid, who="owner")], **deck_)["applied"] == 0
    assert plan_claims(w)[0]["d1"]["standing"] == "corroborated"
    if "merged" not in deck_ and deck_.get("read") != "2026-12-14T08:59:59Z":
        assert "deck_read" not in w.read_json("next", "claims_plan.json")


def test_the_rules_may_be_beside_others_and_what_was_written_before_them_never_counts(owner):
    w, sid = owner
    assert read_back(w, [on_card("d1", sid)], rules=[OPEN, *RULES])["applied"] == 1
    planted = rows([on_card("d1", sid)], at="2026-11-01T07:59:59Z")
    assert read_back(w, [], signatures=planted)["applied"] == 0
    in_ledger(w, lambda st: dict(st, deck={"url": URL}))  # a deck never set up
    assert read_back(w, [on_card("d1", sid)])["applied"] == 0
    assert read_back(w, [on_card("d1", sid)], since=None)["applied"] == 0


def test_a_refusal_for_a_doubt_sets_the_cards_aside_too(tmp_path):
    (s,) = signatures(deck(tmp_path, signable(1), actions=SIGN))
    for why, aside in (("doubt", "claim_aside"), ("superseded", False), ("other", False)):
        state = {"refused": {s["id"]: {"why": why, "reason": "settle it on your signing page"}}}
        got = deck(tmp_path, signable(1), sigs=[s], state=state)
        assert card(got, 1)["suspended"] == aside and back_buttons(got) == bool(aside)
        assert ("settle it" in shown(got, "signed-list")) and "in the claims bank" not in shown(got)


@pytest.mark.parametrize("standing", ["contested", "withdrawn", "lapsed", "disputed"])
def test_a_signature_on_a_card_never_lifts_a_doubt(owner, standing):
    """The card said nothing of it: he settles it on his signing page, which shows every reading."""
    w, sid = owner
    was = "corroborated" if standing == "disputed" else standing
    bank_file(w, sid, [claim("d1", sid, was, kind="dose")])
    no = [sig("d1", sid, "dispute", at="2026-12-14T08:00:00Z", note="Another value.")]
    for s in (
        on_card("d1", sid),
        on_card("d1", sid, "edit", edit={"locator": "Table 9"}, sign=True),
    ):
        got = read_back(w, [s], no if standing == "disputed" else [])
        assert got["doubt"] == 1 and got["applied"] == (standing == "disputed")
    held, aside = plan_claims(w)
    if "d1" in aside:
        assert aside["d1"] == standing
    else:
        assert not held["d1"]["uses"]["card"] and held["d1"]["standing"] == was


def test_an_entry_of_the_signing_page_already_merged_still_stands_over_an_older_one(owner):
    w, sid = owner
    old = on_card("d1", sid, at="2026-12-13T09:00:00.000Z")
    merged = [sig("d1", sid, "sign", at="2026-12-13T10:00:00Z")]
    assert read_back(w, [old], merged)["later"] == 1
    pending = [sig("d1", sid, "sign", at="2026-12-14T10:00:00Z")]  # not merged: applied after it
    words = on_card("d1", sid, "edit", edit={"statement": "Colchicine is cleared."}, sign=True)
    assert read_back(w, [words], pending)["applied"] == 2
    note = [sig("d1", sid, "comment", at="2026-12-13T10:00:00Z", note="Fine.")]
    before = [sig("d1", sid, "sign", at="2026-12-13T08:00:00Z")]
    assert read_back(w, [old], note + before)["applied"] == 1
    assert (
        read_back(w, [on_card("d1", sid, "withdraw"), on_card("d1", sid, "comment", note="x")])[
            "skipped"
        ]
        == 2
    )


@pytest.mark.parametrize(
    "deck_, updated, applied",
    [
        ({}, "2026-12-14T11:00:00Z", 1),
        ({"read": "2026-12-14T10:30:00+02:00"}, "2026-12-14T11:00:00Z", 0),  # 08:30, before it
        ({"read": "2026-12-14T08:30:00-02:00"}, "2026-12-14T11:00:00Z", 1),  # 10:30, after it
        ({"merged": "2026-12-14T10:30:00+02:00"}, "2026-12-14T11:00:00Z", 1),
        ({"merged": "2026-12-14T08:30:00-02:00"}, "2026-12-14T11:00:00Z", 0),
        ({}, "EARLY", 0),  # written an hour before the rules were in force
        ({}, "LATE", 1),
    ],
)
def test_the_decks_times_are_compared_as_moments_not_as_they_are_written(
    owner, deck_, updated, applied
):
    """As the bank's merge compares them (tests/test_tools.py there)."""
    w, sid = owner
    since = dt.datetime.fromisoformat(SINCE.replace("Z", "+00:00"))
    zones = {
        "EARLY": (since - dt.timedelta(hours=1)).astimezone(dt.timezone(dt.timedelta(hours=9))),
        "LATE": (since + dt.timedelta(hours=1)).astimezone(dt.timezone(-dt.timedelta(hours=9))),
    }
    when = zones[updated].isoformat() if updated in zones else updated
    sigs = {"signatures": rows([on_card("d1", sid)], at=when)}
    assert read_back(w, [], **dict(sigs, **deck_))["applied"] == applied


def test_without_a_signing_page_no_deck_is_read(tmp_path):
    w = learner(tmp_path)
    sid = plan_subtopics(w)[0][0]
    bank_file(w, sid, [claim("d1", sid, "corroborated", kind="dose")])
    claims(w)
    in_ledger(w, set_up)
    doc = {"audience": "owner", "rules": RULES, "since": SINCE, "read": READ}
    doc = {"deck": dict(doc, signatures=rows([on_card("d1", sid)]))}
    signed_file(w, json.dumps(doc))
    assert "signed" not in claims(w, "--fetched")
    assert not {"deck_read", "bank_read"} & set(w.read_json("next", "claims_plan.json"))
    assert plan_claims(w)[0]["d1"]["standing"] == "corroborated"


@pytest.mark.parametrize("field", ["statement", "locator", "url", None])
def test_a_card_that_says_something_else_than_the_claim_signs_nothing(owner, field):
    w, sid = owner
    s = on_card("d1", sid, seen={field: "https://example.org/old"} if field else {})
    if field is None:
        del s["seen"]
    got = read_back(w, [s])
    assert got["applied"] == 0 and got["changed"] == 1
    assert plan_claims(w)[0]["d1"]["standing"] == "corroborated"
    # a dispute always counts: it only holds back
    s.update(action="dispute", note="Another value.")
    assert read_back(w, [s])["applied"] == 1


def test_the_later_entry_stands_whichever_page_holds_it(owner):
    w, sid = owner
    early, late = "2026-12-14T09:00:00.000Z", "2026-12-14T10:00:00.000Z"
    no = dict(note="Another value.")
    theirs = sig("d1", sid, "sign", at=early)
    read_back(w, [on_card("d1", sid, "dispute", at=late, **no)], [theirs])
    assert not plan_claims(w)[0]["d1"]["uses"]["card"]
    read_back(w, [on_card("d1", sid, at=early)], [sig("d1", sid, "dispute", at=late, **no)])
    assert not plan_claims(w)[0]["d1"]["uses"]["card"]
    # two edits: the later one's words; one made on a card is for the words that card showed
    words = ("Colchicine is cleared by CYP3A4.", "Colchicine is cleared in part by P-gp.")
    ours = on_card("d1", sid, "edit", at=early, edit={"statement": words[0]}, sign=True)
    theirs = dict(sig("d1", sid, "edit", at=late), edit={"statement": words[1]}, sign=True)
    read_back(w, [ours], [theirs])
    assert plan_claims(w)[0]["d1"]["statement"] == words[1]
    ours["at"], theirs["at"] = late, early
    got = read_back(w, [ours], [theirs])
    assert plan_claims(w)[0]["d1"]["statement"] == words[1] and got["changed"] == 1
    ours["seen"]["statement"] = words[1]
    read_back(w, [ours], [theirs])
    assert plan_claims(w)[0]["d1"]["statement"] == words[0]


def test_the_bank_was_read_when_its_oldest_file_was_fetched(tmp_path):
    class W:
        path = str(tmp_path)

    assert cme.claims_fetched_at(W.path, ["WID-01a"]) is None
    for sid, at in (("WID-01a", 1_800_000_000), ("WID-02a", 1_800_003_600)):
        path = cme.claims_bank_file(W.path, sid)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").close()
        os.utime(cme.claims_bank_file(W.path, sid), (at, at))
    assert (
        cme.claims_fetched_at(W.path, ["WID-02a", "WID-01a", "WID-03a"]) == "2027-01-15T08:00:00Z"
    )


def test_the_fetch_says_how_to_read_the_deck_only_when_there_is_one(tmp_path):
    w = learner(tmp_path, claims_signing=SLUG)
    assert "deck" not in claims(w)["signed"]
    path = w.store("data", "state.json")
    st = json.loads(Path(path).read_text(encoding="utf-8"))
    st["deck"] = {"url": URL}
    assert "deck" not in cme.claims_signed_fetch(w.path, st)  # not set up
    out = cme.claims_signed_fetch(w.path, set_up(st))["deck"]
    assert out["url"] == URL and "deck/signing" in out["mark"] and "db_rules_get" in out["check"]
    read_at = json.loads(out["mark"].split("merge ")[1].split(" (")[0])["read"]
    assert '"read": "%s"' % read_at in out["write"]
    assert "Never write to `signatures`" in out["read"]


def test_a_card_marked_unsigned_and_corrected_with_its_claim_is_not_in_doubt(tmp_path):
    """The claim was edited after the card was written, but the card was corrected with it."""
    cid, sid = "rnd-0123456789abcdef", "WID-01a"
    entry = marked(claims=["%s@%s" % (cid, sid)], all=["%s@%s" % (cid, sid)], fact="w/x/y")
    st = {"cards_unsigned": [entry], "config": {"claims_signing": SLUG}}
    now = claim(cid, sid, "signed", kind="dose", signed="2026-12-22")
    now["history"] = [{"at": "2026-12-22T09:00:00Z", "statement": "The old words."}]
    bank = cme.bank_from_files([now], [])

    def settled(corrected):
        cme.claims_cards_signed(bank, st, str(tmp_path / "s.json"), corrected, {"deck_read": READ})
        assert json.loads((tmp_path / "s.json").read_text())["deck_read"] == READ
        return json.loads((tmp_path / "s.json").read_text())["settled"]["w/x/y"]

    assert settled(None) == "doubt"
    assert (
        settled({("w/x/y", cid): {k: now[k] for k in ("statement", "url", "source")}}) == "signed"
    )
    assert settled({("w/other/y", cid): {"statement": now["statement"]}}) == "doubt"
    # the bank did not take the edit, or the claim was edited again since: the card says neither
    assert settled({("w/x/y", cid): {"statement": "Words the bank refused."}}) == "doubt"


def test_what_the_deck_says_was_corrected(tmp_path):
    class W:
        path = str(tmp_path)

    st = set_up({"config": {"claims_signing": SLUG}})
    assert cme.claims_corrected_cards(W.path, st) == {} and cme.claims_deck_read(W.path, st) is None
    sigs = [
        on_card("d1", "WID-01a", "edit", edit={"statement": "Two."}, at="2026-12-14T10:00:00Z"),
        on_card("d1", "WID-01a", "edit", edit={"statement": "One."}),
        on_card("d2", "WID-01a", "edit", edit={"url": "https://example.org/x"}),
        on_card("d3", "WID-01a", "sign"),
        on_card("d4", "WID-01a", "edit", edit={}),
    ]
    os.makedirs(os.path.dirname(cme.claims_signed_file(W.path)), exist_ok=True)
    deck_ = {"audience": "owner", "rules": RULES, "since": SINCE, "read": "2026-12-15T00:00:00Z"}
    deck_.update(signatures=rows(sigs), merged="2026-12-15T00:00:00Z")
    signed_file(W, json.dumps({"deck": deck_}))
    assert cme.claims_deck_read(W.path, st) == "2026-12-15T00:00:00Z"
    assert cme.claims_corrected_cards(W.path, st) == {
        ("w/x/y", "d1"): {"statement": "Two.", "url": "https://example.org/d1"},
        ("w/x/y", "d2"): {
            "statement": claim("d2", "WID-01a", "checked")["statement"],
            "url": "https://example.org/x",
        },
    }
    assert cme.claims_corrected_cards(W.path, {"config": {}}) == {}
