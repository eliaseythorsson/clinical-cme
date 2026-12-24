# SPDX-License-Identifier: MIT
"""Issue #841 with #775 (spec #821, ADR 0044): every learner may have a signing page for their own
claims bank, the Signing view of their Clinical CME page (`claims_signing` "page"). Claims behind their
cards come first and only the part on the screen is read; what is signed is carried into their bank by
the engine; and a count and a checksum over the entries catch a slip of whoever types them. Widgets
only, never a real claim."""

import datetime as dt
import json
import os
import sys

import pytest

import folio
from examples import cme
from test_claims_plan import bank_file, claim, claims, learner, plan_subtopics
from test_claims_signing import SLUG, plan_claims
from test_deck_signing import SINCE, in_ledger, on_card, read_back, set_up
from test_finish_prepare import DAY, Next
from test_own_bank import OWN, POINT_FILE, Page, bank_text, out_doc, prepare_next, wid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "folio_browser"))
POINT = wid("x")["point"]


def summed(sig, **more):
    sig = dict(sig, **more)
    return dict(sig, sum=cme.signature_sum(sig))


# ---------------------------------------------------------------- the count and the checksum (#775)


@pytest.fixture
def owner(tmp_path):
    w = learner(tmp_path, claims_signing=SLUG)
    sid = plan_subtopics(w)[0][0]
    bank_file(w, sid, [claim(c, sid, "corroborated", kind="dose") for c in ("d1", "d2", "d3")])
    in_ledger(w, set_up)
    claims(w)
    return w, sid


def two(sid):
    return [
        summed(on_card("d1", sid)),
        summed(on_card("d2", sid, "dispute", at="2026-12-14T09:01:00.000Z", note="7 mg")),
    ]


def test_a_list_as_the_page_counted_it_counts_and_says_how_many_of_each(owner):
    w, sid = owner
    sigs = two(sid)
    got = read_back(w, sigs, count=cme.signatures_count(sigs))
    assert got["applied"] == 2 and got["by_action"] == {"sign": 1, "dispute": 1}
    assert "not_counted" not in got


@pytest.mark.parametrize(
    "slip",
    [
        lambda s: [dict(s[0], claim="d3"), s[1]],  # another claim's id
        lambda s: [s[0], dict(s[1], action="sign")],  # sign typed for a dispute
        lambda s: [dict(s[0], action="edit", edit={"statement": "Another."}), s[1]],
        lambda s: s[:1],  # the objection left out
        lambda s: s[1:],
        lambda s: s + [summed(on_card("d3", s[0]["point"]), id="sg-x")],
    ],
)
def test_a_slip_signs_nothing_and_an_objection_still_holds_a_claim_back(owner, slip):
    w, sid = owner
    sigs = two(sid)
    got = read_back(w, slip(sigs), count=cme.signatures_count(sigs))
    assert "sign" not in got.get("by_action", {}) and "edit" not in got.get("by_action", {})
    assert got["not_counted"] and "once more" in got["note"]
    assert all(c["standing"] != "signed" for c in plan_claims(w)[0].values())


def test_a_page_that_does_not_count_yet_is_read_as_before_and_one_that_does_must(owner):
    w, sid = owner
    assert read_back(w, [on_card("d1", sid)])["applied"] == 1
    assert read_back(w, two(sid))["not_counted"] == "the page's own count of them is missing"


def test_the_page_and_the_engine_sum_alike(tmp_path):
    sig = on_card(
        "x",
        "WID-01a#2",
        "edit",
        edit={"statement": '≥ 5 µg “x” 😀 \x7f\n"\\', "source": {"year": 2024}},
    )
    sig["seen"]["none"] = None
    out = folio.core(
        tmp_path,
        "const s = %s; ({sum: DeckCount.sumOf(s), count: DeckCount.countOf([{sum: 'b'}, {sum: 'a'}, {}])})"
        % json.dumps(sig),
    )
    assert out["sum"] == cme.signature_sum(sig)
    assert out["count"] == cme.signatures_count([{"sum": "b"}, {"sum": "a"}, {}])


# ---------------------------------------------------------------- into the learner's own bank


def entry(cid, action="sign", at="2026-11-04T09:00:00.000Z", standing="checked", **more):
    base = wid(cid)
    seen = dict({k: base[k] for k in cme.CLAIMS_SEEN}, standing=standing)
    out = {
        "id": "sg-%s-%s" % (cid, action),
        "point": POINT,
        "claim": cid,
        "action": action,
        "at": at,
    }
    return summed(
        dict(out, note=None, edit=None, sign=action in ("sign", "edit"), seen=seen, fact=None),
        **more,
    )


def merged(standing, *sigs):
    text = bank_text(wid("a", standing=standing))
    out, counts = cme.bank_merge({POINT_FILE: text}, out_doc(signatures=list(sigs)))
    return json.loads(out.get(POINT_FILE, text).splitlines()[0]), counts


def test_what_was_signed_changes_the_claim_in_the_bank():
    got, counts = merged("checked", entry("a"))
    assert (got["standing"], got["signed"], counts["signatures"]) == ("signed", "2026-11-04", 1)
    assert merged("checked", entry("a", "withdraw"))[0]["standing"] == "withdrawn"
    got = merged("checked", entry("a", "dispute", note="No."))[0]
    assert got["standing"] == "contested" and "signed" not in got
    got = merged("checked", entry("a", "edit", edit={"statement": "A widget takes 9 mg."}))[0]
    assert (
        got["statement"] == "A widget takes 9 mg."
        and got["standing"] == "signed"
        and got["history"]
    )


def test_a_signature_on_other_words_or_on_a_doubt_not_shown_is_refused_by_name():
    changed = entry("a", seen={"statement": "Something else.", "locator": "p. 1", "url": "x"})
    got, counts = merged("checked", changed)
    assert (
        got["standing"] == "checked"
        and counts["refused_signatures"]["sg-a-sign"]["why"] == "changed"
    )
    got, counts = merged("contested", entry("a"))
    assert (
        got["standing"] == "contested"
        and counts["refused_signatures"]["sg-a-sign"]["why"] == "doubt"
    )
    assert merged("contested", entry("a", standing="contested"))[0]["standing"] == "signed"


def test_an_older_document_keeps_its_sum_and_one_changed_on_the_way_waits():
    assert "signatures" not in out_doc(claims=[wid("x")])
    doc = out_doc(signatures=[entry("a")])
    with pytest.raises(cme.BankFileRefused):
        cme.bank_merge({}, dict(doc, signatures=[entry("a", "withdraw")]))


SIGNING = dict(OWN, claims_signing="page")


def deck_file(nxt, sigs):
    rules = [{"path": p, "read": "owner", "write": "owner"} for p in ("signatures", "deck/signing")]
    doc = {
        "audience": "owner",
        "rules": rules,
        "since": SINCE,
        "merged": None,
        "read": "2026-11-04T10:00:00Z",
    }
    doc.update(count=cme.signatures_count(sigs))
    doc["signatures"] = [{"updatedAt": "2026-11-04T09:30:00Z", "data": s} for s in sigs]
    with open(cme.claims_signed_file(nxt.path), "w", encoding="utf-8") as fh:
        json.dump({"deck": doc}, fh)


def test_signatures_travel_from_the_page_into_the_bank_with_the_next_rounds(tmp_path, monkeypatch):
    nxt = Next(tmp_path / "w")
    os.makedirs(nxt.path)
    nxt.init(today=DAY, config=SIGNING)
    page = Page(tmp_path, nxt)
    # a bank with one claim, and signing set up on the page
    part = cme.bank_part(cme.claim_subtopic(POINT))
    parts = {part: {"claims": 1, "bytes": 1}}
    for rel, doc in {
        "data/bank/%s.json" % part: cme.bank_part_doc(part, {POINT_FILE: bank_text(wid("a"))}),
        "data/bank/bank.json": {"kind": "claims_bank_index", "v": 1, "parts": parts},
    }.items():
        (page.folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (page.folder / rel).write_text(json.dumps(doc))
    ledger = page.folder / "data" / "state.json"
    st = json.loads(ledger.read_text())
    st[cme.CARDS_ON_PAGE] = {"on": DAY, "url": None, "page_signing": SINCE}
    st["deck"] = {"signing": SINCE}
    st["claims_page"] = {"parts": parts}
    ledger.write_text(json.dumps(st))

    page.open()
    real = nxt.run_json

    def run(*args):
        if args[:1] == ("claims",) and "--fetched" in args:
            deck_file(nxt, [entry("a")])
        return real(*args)

    monkeypatch.setattr(nxt, "run_json", run)
    _, got = prepare_next(page, DAY, "ALPHA", 0)
    assert got["signed"]["to_bank"] == 1
    page.publish()
    st = page.json("data/state.json")
    (row,) = st["claims_out"]
    assert row["id"].startswith("sign-") and st["signing"]["carried"] == "2026-11-04T10:00:00Z"
    assert cme.signing_merged(st) is None  # on its way, not there
    # the next preparation merges it; the entry read again is not carried twice
    page.open(day="2026-11-04")
    info = nxt.read_json("work.json")
    for rel in ("data/claims/%s.out.json" % row["id"], "data/bank/%s.json" % part):
        os.makedirs(nxt.p("claims_bank", "read"), exist_ok=True)
        page.read(rel, nxt.p("claims_bank", "read", rel.replace("/", "-")))
    info[cme.BANK_ASKED] = True
    assert cme.bank_read(nxt.path, info, st, [])["state"] == "ok"
    assert cme.bank_publish(nxt.path, info, st, cme.parse_date("2026-11-04"))
    assert st["claims_out"] == [] and cme.signing_merged(st) == "2026-11-04T10:00:00Z"
    held = nxt.read_json("publish", "data", "bank", part + ".json")["files"][POINT_FILE]
    assert json.loads(held)["standing"] == "signed"
    deck_file(nxt, [entry("a")])
    assert cme.signatures_to_carry(nxt.path, st) is None


def test_a_page_of_ones_own_needs_a_bank_of_ones_own_and_the_owners_page_is_as_it_was():
    def st(**config):
        return {"config": dict(OWN, **config), "claims_out": []}

    page = st(claims_signing="page")
    assert cme.own_signing(page) and cme.claims_signing(page) is None
    assert not cme.own_signing(st(claims_signing="page", claims_bank=None))
    assert not cme.deck_signing(st(claims_signing="page", claims_bank=None))
    slug = st(claims_signing=SLUG)
    assert cme.claims_signing(slug) == SLUG and not cme.own_signing(slug)
    assert cme.signing_for_page(slug) == {}


def test_the_close_speaks_of_signing_no_oftener_than_the_setting(tmp_path):
    day, st = dt.date(2026, 12, 1), {"config": {}}
    assert cme.signing_reminder_due(st, day)
    cme.signing_reminded(st, day)
    assert cme.signing_reminder_due(st, day)  # the same close run again says the same
    assert not cme.signing_reminder_due(st, day + dt.timedelta(days=6))
    assert cme.signing_reminder_due(st, day + dt.timedelta(days=7))
    st["config"]["signing_reminder_days"] = 0
    assert not cme.signing_reminder_due(st, day + dt.timedelta(days=400))


# ---------------------------------------------------------------- the view


def view(tmp_path, actions=(), change=None, **spec):
    import sample

    files, db = sample.sample("sign", folio.DAY)
    if change:
        change(files, db)
    out = folio.run(tmp_path, actions, extra=files, db=db, owner=True, hash="signing", **spec)
    return out


def entries(out):
    return [v for k, v in sorted(out["db"].items()) if k.startswith("signatures/")]


def test_claims_behind_cards_come_first_and_only_the_first_part_is_read(tmp_path):
    out = view(tmp_path)
    assert "Behind your cards" in out.seen("signing-root") and "Behind an answer" not in out.seen(
        "signing-root"
    )
    assert "read the claim against its source" in out.seen("signing-root")
    assert not [
        f for f in out["fetched"] if f.startswith("data/bank/")
    ]  # the cards fill the first screen
    more = view(tmp_path, ["sg-more"])
    seen = more.seen("signing-root")
    assert (
        seen.index("Behind your cards")
        < seen.index("Behind an answer")
        < seen.index("Everything else")
    )
    assert len([f for f in more["fetched"] if f.startswith("data/bank/")]) <= 5  # of 64 parts


YES = [{"wait": 1000}, "sg-go"]


def test_a_signature_takes_two_taps_is_summed_and_counted(tmp_path):
    assert not entries(view(tmp_path, ["sg-sign-0", "sg-go"]))  # a double tap signs nothing
    out = view(tmp_path, ["sg-sign-0", *YES])
    (s,) = entries(out)
    assert s["action"] == "sign" and s["sum"] == cme.signature_sum(s)
    count = out["db"]["deck/signatures"]
    assert {k: count[k] for k in ("count", "sum")} == cme.signatures_count([s])
    assert cme.claims_signature_problem(s) is None
    undone = view(tmp_path, ["sg-sign-0", *YES, "sg-undo-0"])
    assert not entries(undone) and undone["db"]["deck/signatures"]["count"] == 0


def test_edit_wrong_and_reject_work_there_and_the_cards_follow(tmp_path):
    (s,) = entries(
        view(tmp_path, ["sg-edit-0", {"type": "sg-f-locator", "value": "p. 9"}, *YES, *YES])
    )
    assert s["action"] == "edit" and s["edit"] == {"locator": "p. 9"} and s["sign"] is True
    assert not entries(view(tmp_path, ["sg-dispute-0", *YES]))  # a note is needed
    note = {"type": "sg-note", "value": "It says 7 mg."}
    (s,) = entries(view(tmp_path, ["sg-dispute-0", note, *YES]))
    assert s["action"] == "dispute" and s["note"] == "It says 7 mg."
    out = view(tmp_path, ["sg-withdraw-0", *YES, {"go": "#cards"}, {"wait": 5000}])
    (s,) = entries(out)
    assert s["action"] == "withdraw" and s["done"] is True
    cards = [c for k, c in out["db"].items() if k.startswith("cards/")]
    held = [c for c in cards if s["claim"] in [r["id"] for r in c.get("rests_on") or []]]
    assert held and all(c["suspended"] for c in held)


def test_nobody_else_signs_and_a_page_not_set_up_says_so(tmp_path):
    def off(files, db):
        db["deck/signing"] = {"setting_up": True}

    assert "not set up" in view(tmp_path, change=off).seen("signing-root")
    import sample

    files, db = sample.sample("sign", folio.DAY)
    out = folio.run(tmp_path, extra=files, db=db, owner=False, hash="signing")
    assert "Only the owner" in out.seen("signing-root")


def test_the_owner_of_a_signing_page_keeps_it_and_sees_here_the_claims_behind_his_cards(tmp_path):
    slug = "https://claude.ai/artifact/00000000-0000-4000-8000-000000000002"

    def his(files, db):
        del files["cards/index.json"]["signing_own"]
        files["data/page.json"].pop("signing_view")
        files["data/page.json"]["maintainer"] = {"signing": slug, "inbox": None}

    out = view(tmp_path, change=his)
    seen = out.seen("signing-root")
    assert "Behind your cards" in seen and "Reject" not in seen and "your signing page" in seen
    assert slug in out.html("corner") and "#signing" not in out.html("corner")


def test_a_wrong_that_has_been_read_is_settled_here_by_a_new_signature(tmp_path):
    first = view(tmp_path, ["sg-dispute-0", {"type": "sg-note", "value": "No."}, *YES])
    (old,) = entries(first)

    def read(files, db):
        db["signatures/" + old["id"]] = old
        db["deck/signing"]["read"] = "2026-12-23T00:00:00Z"

    out = view(tmp_path, change=read)
    at = next(
        k
        for k, v in out["ids"].items()
        if k.startswith("sg-row-") and old["seen"]["statement"] in v["text"]
    )
    n = at.rsplit("-", 1)[1]
    new = [
        s
        for s in entries(view(tmp_path, ["sg-sign-" + n, *YES], change=read))
        if s["action"] == "sign"
    ]
    assert new and new[0]["seen"]["standing"] == "contested" and cme.signature_settles(new[0])


def test_a_claim_is_rejected_on_the_back_of_a_card_too_but_not_by_the_owner_of_another_page(
    tmp_path,
):
    import sample

    def on_a_card(own):
        files, db = sample.sample("sign", folio.DAY)
        if not own:
            del files["cards/index.json"]["signing_own"]
        keep = next(k for k, c in db.items() if k.startswith("cards/") and c.get("rests_on"))
        for k, c in db.items():  # this one alone is due
            if k.startswith("cards/"):
                c.update(state="review", s=5.0, d=5.0, last="2026-12-01")
                c.update(due=folio.DAY if k == keep else "2027-06-01", suspended=False)
        acts = ["c-show-answer", {"wait": 500}]
        acts += [
            {"click": "c-claims-list", "data_id": "0", "data_act": "withdraw"},
            {"wait": 1000},
            "c-sign-go",
        ]
        out = folio.run(tmp_path, acts, extra=files, db=db, owner=True, hash="cards", strict=False)
        return entries(out), out["db"][keep]

    (s,), card = on_a_card(True)
    assert s["action"] == "withdraw" and s["sum"] == cme.signature_sum(s) and card["suspended"]
    assert on_a_card(False)[0] == []


def test_what_happens_next_is_said_as_it_is_for_a_bank_of_ones_own(tmp_path):
    seen = view(tmp_path, ["sg-sign-0", *YES]).seen("signing-root")
    assert "your claims bank with the rounds you prepare next" in seen and "weekly" not in seen
