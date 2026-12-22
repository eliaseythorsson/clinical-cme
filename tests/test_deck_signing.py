# SPDX-License-Identifier: MIT
"""Issue #757 (the owner's decision of 2026-12-21; ADR 0033 as amended): on the back of a card in his
own deck the owner signs, edits or rejects each claim it rests on. The safety properties come first:
no other learner sees the controls or has an entry read, nothing but the owner's own tap makes a
signature, and one made on a claim that has changed since counts for nothing. Widgets and
placeholders only, never guideline text."""

import json
import os
from pathlib import Path

import pytest

from examples import cme
from test_cards import card as kit_card
from test_claims_checks import bank as plan_claim
from test_claims_checks import checks, cited_round, folder_with, jsonl, read, write
from test_claims_checks import claim as new_claim
from test_claims_format import claim as bank_claim
from test_claims_plan import bank_file, claim, claims, learner, plan_subtopics
from test_claims_signing import SLUG, plan_claims, sig, signed_file
from test_deck import URL, close, core, page, page_round, round_card, round_files, stored_card
from test_deck_comforts import GOOD4, reviewed
from test_finish_prepare import Next
from test_unsigned_cards import marked

DAY = cme.parse_date("2026-12-22")
TODAY = "2026-11-28"
NOW = "2026-11-28T12"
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


def deck(tmp_path, *cards, actions=(), signing=True, owner=True, state=None, sigs=(), **more):
    files = round_files(tmp_path, more.pop("rounds", {}))
    index = files / "cards" / "index.json"
    doc = json.loads(index.read_text())
    if signing is not None:
        doc["signing"] = signing
    index.write_text(json.dumps(doc))
    db = more.pop("db", None) or {"cards/" + c["id"]: c for c in cards}
    if state:
        db["deck/signing"] = state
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
    "who", [{"signing": None}, {"signing": "yes"}, {"owner": False}, {"owner": None}, {"owner": 1}]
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
        (None, "next nightly merge"),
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
    back = page(tmp_path, db=dict(got["db"], **{"cards/z": signable(1, id="z")}), owner=True,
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


def composed(tmp_path, claims_, plan=(), signing=True, verdicts=None, cites=None):
    tmp_path.mkdir()
    folder = folder_with(
        tmp_path, claims_ + [new_claim("qc2")], card_claims=(cites or claims_[0]["id"], "qc2"),
        plan_claims=plan,
    )  # fmt: skip
    new = [c["id"] for c in claims_ + [new_claim("qc2")] if c["id"].startswith("qc")]
    said = dict(dict.fromkeys(new, "confirmed"), **(verdicts or {}))
    rows = [dict({"id": i, "verdict": v}, says="other") for i, v in said.items()]
    write(folder, "claims_verdicts_questions.jsonl", jsonl(rows))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    cme.checks_compose(folder, {}, "2026-12-13", signing=signing)
    return read(folder, "evidence_questions.md")


def test_the_evidence_names_each_cards_claims_as_the_bank_will_hold_them(tmp_path):
    b1 = plan_claim("b1", "signed", kind="dose", private_passage="his own text")
    b1["uses"] = {"key": True, "teach": True, "card": True, "why": []}
    text = composed(tmp_path / "a", [b1], plan=[b1])
    (one,) = cme.card_claims(text, "widget/tuning/0")
    assert (one["id"], one["point"], one["standing"]) == ("b1", "WID-01a", "signed")
    assert set(one) <= set(cme.CARD_CLAIM_FIELDS) and "his own text" not in text
    (two,) = cme.card_claims(text, "widget/tuning/1")
    assert two["id"] == cme.checks_claim_id(new_claim("qc2")) and two["standing"] == "checked"
    assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "verified"
    assert cme.card_claims(text, "widget/other/0") == []
    # the claim the card's source line cites comes first, so that an edit corrects that line
    b2 = plan_claim("b2", "corroborated", kind="dose", url="https://example.org/b2")
    why = "a dose or threshold is keyed and carded only once a physician has signed it"
    b2["uses"] = {"key": False, "teach": True, "card": False, "why": [why]}
    two = composed(tmp_path / "e", [b1], plan=[b1, b2], cites="b1, b2")
    assert [c["id"] for c in cme.card_claims(two, "widget/tuning/0")] == ["b2", "b1"]
    assert cme.card_verdict(two, "widget/tuning/0")["source"].endswith("https://example.org/b2")
    # another learner's round: nothing of it
    assert cme.CARD_CLAIMS_HEAD not in composed(tmp_path / "b", [b1], plan=[b1], signing=False)
    # a library's claim is not the bank's: shown, never signed; a dropped card carries none
    text = composed(tmp_path / "c", [new_claim("qc1", origin="library")])
    assert cme.card_claims(text, "widget/tuning/0")[0]["id"] is None
    text = composed(tmp_path / "d", [new_claim("qc1")], verdicts={"qc1": "changed"})
    assert cme.card_claims(text, "widget/tuning/0") == []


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


@pytest.mark.parametrize("config, has", [({"claims_signing": SLUG}, True), ({}, False)])
def test_a_released_card_carries_them_to_the_owners_deck_only(tmp_path, config, has):
    rnd = page_round(tmp_path, config=config)
    fact = "ferritin/iron-deficiency/threshold"
    line = json.dumps(
        {"card_claims": fact, "claims": [rests(1, extra="x"), {"id": "y"}, rests(2, "b c")]}
    )
    path = Path(rnd.p("evidence_questions.md"))
    path.write_text(
        path.read_text(encoding="utf-8") + "\n%s\n\n%s\n" % (cme.CARD_CLAIMS_HEAD, line),
        encoding="utf-8",
    )
    rnd.save()
    out = close(rnd, {"url": URL, "summary": None})
    files = {f["as"]: json.loads(Path(f["path"]).read_text(encoding="utf-8"))
             for f in out["deck"]["files"] if f["as"].endswith(".json")}  # fmt: skip
    assert files["cards/index.json"].get("signing") == (True if has else None)
    sent = {c["fact"]: c.get("rests_on") for c in files["cards/S0001.json"]["cards"]}
    assert sent.pop(fact) == ([rests(1)] if has else None)
    assert set(sent.values()) == {None}


def test_a_waiting_card_keeps_its_claims_and_they_are_signed_when_it_is_released():
    st = {"config": {"claims_signing": SLUG}}
    text = "\n%s\n%s\n" % (
        cme.CARD_CLAIMS_HEAD,
        json.dumps({"card_claims": "w/x/y", "claims": [rests(1), rests(2, cid="b2")]}),
    )
    held = cme.with_claims({"fact": "w/x/y"}, text, st)
    held["claims"] = ["rnd-0123456789abcdef@WID-01a"]
    cme.note_waiting_cards(st, "S0001", [held], DAY)
    cme.mark_signed_cards(st, ["w/x/y"], DAY)
    (out,) = cme.release_signed_cards(st, "S0002", DAY)
    assert [c["standing"] for c in out["rests_on"]] == ["signed", "checked"]


# ---- the engine: the deck's signatures ----------------------------------------------------------------


def on_card(cid, sid, action="sign", at="2026-12-14T09:00:00.000Z", seen=None, **more):
    base = claim(cid, sid, "checked")
    out = dict(sig(cid, sid, action, at=at), id="sg-" + at, fact="w/x/y", done=True)
    out["seen"] = dict({k: base[k] for k in cme.CLAIMS_SEEN}, **(seen or {}))
    return dict(out, **more)


def read_back(w, deck_sigs, page_sigs=(), **deck_):
    doc = {
        "merged_through": "2026-12-14T02:00:00Z",
        "signatures": list(page_sigs),
        "deck": dict(
            {
                "audience": "owner",
                "read": "2026-12-14T12:00:00Z",
                "merged": None,
                "signatures": deck_sigs,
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
    claims(w)
    return w, sid


def test_a_signature_made_on_a_card_counts_as_one_made_on_the_signing_page(owner):
    w, sid = owner
    assert read_back(w, [on_card("d1", sid)])["applied"] == 1
    got = plan_claims(w)[0]["d1"]
    assert got["standing"] == "signed" and got["uses"]["key"] and got["signed"] == "2026-12-14"


@pytest.mark.parametrize(
    "deck_",
    [
        {"audience": "org"},  # another may open it, so another may have written the entry
        {"audience": "users"},
        {"audience": None},
        {"read": None},  # never marked as read: the page still offers its undo
        {"read": "2026-12-14T08:59:59Z"},  # made after the read
        {"merged": "2026-12-14T09:00:00Z"},  # in the bank already
        {"signatures": {"claim": "d1"}},
    ],
)
def test_a_deck_that_is_not_the_owners_alone_or_not_read_signs_nothing(owner, deck_):
    w, sid = owner
    sigs = deck_.get("signatures") or [on_card("d1", sid, who="owner")]
    assert read_back(w, sigs, **dict({}, **{k: v for k, v in deck_.items() if k != "signatures"}))[
        "applied"
    ] == 0  # fmt: skip
    assert plan_claims(w)[0]["d1"]["standing"] == "corroborated"


def test_without_a_signing_page_no_deck_is_read(tmp_path):
    w = learner(tmp_path)
    sid = plan_subtopics(w)[0][0]
    bank_file(w, sid, [claim("d1", sid, "corroborated", kind="dose")])
    claims(w)
    doc = {"deck": {"audience": "owner", "read": "2027", "signatures": [on_card("d1", sid)]}}
    signed_file(w, json.dumps(doc))
    assert "signed" not in claims(w, "--fetched")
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
    read_back(w, [on_card("d1", sid, at=late)], [sig("d1", sid, "dispute", at=early, **no)])
    assert plan_claims(w)[0]["d1"]["uses"]["card"]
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


def test_the_fetch_says_how_to_read_the_deck_only_when_there_is_one(tmp_path):
    w = learner(tmp_path, claims_signing=SLUG)
    assert "deck" not in claims(w)["signed"]
    path = w.store("data", "state.json")
    st = json.loads(Path(path).read_text(encoding="utf-8"))
    st["deck"] = {"url": URL}
    out = cme.claims_signed_fetch(w.path, st)["deck"]
    assert out["url"] == URL and "deck/signing" in out["mark"] and "owner" in out["audience"]
    read_at = json.loads(out["mark"].split("merge ")[1].split(" into")[0])["read"]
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
        cme.claims_cards_signed(bank, st, str(tmp_path / "s.json"), corrected)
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

    st = {"config": {"claims_signing": SLUG}}
    assert cme.claims_corrected_cards(W.path, st) == {}
    sigs = [
        on_card("d1", "WID-01a", "edit", edit={"statement": "Two."}, at="2026-12-14T10:00:00Z"),
        on_card("d1", "WID-01a", "edit", edit={"statement": "One."}),
        on_card("d2", "WID-01a", "edit", edit={"url": "https://example.org/x"}),
        on_card("d3", "WID-01a", "sign"),
        on_card("d4", "WID-01a", "edit", edit={}),
    ]
    os.makedirs(os.path.dirname(cme.claims_signed_file(W.path)), exist_ok=True)
    deck_ = {"audience": "owner", "read": "2026-12-15", "signatures": sigs, "merged": "2026-12-15"}
    signed_file(W, json.dumps({"deck": deck_}))
    assert cme.claims_corrected_cards(W.path, st) == {
        ("w/x/y", "d1"): {"statement": "Two.", "url": "https://example.org/d1"},
        ("w/x/y", "d2"): {
            "statement": claim("d2", "WID-01a", "checked")["statement"],
            "url": "https://example.org/x",
        },
    }
    assert cme.claims_corrected_cards(W.path, {"config": {}}) == {}
