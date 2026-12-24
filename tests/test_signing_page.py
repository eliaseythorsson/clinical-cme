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

import examples
import folio
import test_own_bank
import test_second_source as second
from examples import cme
from second_reading import verdict_line, with_form
from test_cards import card
from test_claims_out import given, verdicts
from test_claims_plan import bank_file, claim, claims, learner, plan_subtopics
from test_claims_signing import SLUG, plan_claims
from test_claims_submit import PLAYED_DAY, save
from test_deck_signing import SINCE, in_ledger, on_card, read_back, set_up
from test_finish_prepare import DAY, Next
from test_live_findings import close
from test_own_bank import (
    OWN,
    POINT_FILE,
    REPO,
    Page,
    bank,
    bank_text,
    bring,
    full_page,
    hub,  # noqa: F401  (a fixture)
    out_doc,
    prepare_next,
    wid,
)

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


def entry(
    cid, action="sign", at="2026-11-04T09:00:00.000Z", standing="checked", shown=((), ()), **more
):
    """`shown`: the readings that disagree and the days of the disputes that were on the screen."""
    base = wid(cid)
    seen = dict({k: base[k] for k in cme.CLAIMS_SEEN}, standing=standing)
    seen["doubt"] = cme.claim_doubt(*shown)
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


def deck_file(nxt, sigs, **more):
    rules = [{"path": p, "read": "owner", "write": "owner"} for p in ("signatures", "deck/signing")]
    doc = {
        "audience": "owner",
        "rules": rules,
        "since": SINCE,
        "merged": None,
        "read": "2026-11-04T10:00:00Z",
    }
    doc.update(dict({"count": cme.signatures_count(sigs)}, **more))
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
    # beside a bank of his own his page is told what to show first, and carries nothing itself (#775)
    assert cme.signing_for_page(slug) == {"signing_list": {"bank": "page"}}
    shared = st(claims_signing=SLUG, claims_bank=None)
    assert cme.deck_signing(shared) and cme.signing_for_page(shared) == {}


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


def row_of(out, text):
    """The number of the row that shows `text`."""
    rows = [k for k, v in out["ids"].items() if k.startswith("sg-row-") and text in v["text"]]
    return rows[0].rsplit("-", 1)[1]


def entries(out):
    return [v for k, v in sorted(out["db"].items()) if k.startswith("signatures/")]


def test_claims_behind_cards_come_first_and_only_the_first_part_is_read(tmp_path):
    out = view(tmp_path)
    assert "Behind your cards" in out.seen("signing-root") and "Behind an answer" not in out.seen(
        "signing-root"
    )
    assert "read the claim against its source" in out.seen("signing-root")
    # what is in use and the cards fill the first screen
    assert not [f for f in out["fetched"] if f.startswith("data/bank/")]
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

    assert "not on yet" in view(tmp_path, change=off).seen("signing-root")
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
        if k.startswith("sg-row-")
        and "In doubt" in v["text"]
        and old["seen"]["locator"] in v["text"]
    )
    n = at.rsplit("-", 1)[1]
    new = [
        s
        for s in entries(view(tmp_path, ["sg-sign-" + n, *YES], change=read))
        if s["action"] == "sign"
    ]
    assert (
        new
        and new[0]["seen"]["standing"] == "contested"
        and cme.signature_settles(new[0], wid("x"))
    )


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


# ---------------------------------------------------------------- what a slow answer or a second try does


def slow(tmp_path, acts, latency, change=None):
    """The deck opened, then the Signing view, on a database that answers after `latency` ms."""
    import sample

    files, db = sample.sample("sign", folio.DAY)
    if change:
        change(files, db)
    acts = [{"go": "#signing"}, {"wait": 20000}, *acts, {"wait": 60000}]
    spec = dict(extra=files, db=db, owner=True, hash="cards", latency=latency, load=20000)
    return folio.run(tmp_path, acts, strict=False, **spec)


def traces(out):
    cards = [c for k, c in out["db"].items() if k.startswith("cards/")]
    return [c["id"] for c in cards if c.get("signs")]


@pytest.mark.parametrize("n", [4, 6, 8, 11, 16])
def test_an_undo_waits_for_the_cards_and_leaves_nothing(tmp_path, n):
    """The deck was opened on this visit, so its script carries the rejection out while Undo is tapped."""
    act = ["sg-withdraw-0", {"wait": 1000}, "sg-go", *[{"wait": 300}] * n, "sg-undo-0"]
    out = slow(tmp_path, act, 300)
    if "sg-undo-0" in out["missed"]:
        assert n == 4  # not offered so soon
        return
    assert not entries(out) and not traces(out)
    assert out["db"]["deck/signatures"]["count"] == 0
    assert out.seen("sg-status") == "Undone."


def test_an_entry_undone_in_another_window_is_not_written_again(tmp_path):
    """The entry goes while the cards are changed by it: they are put back, and it stays gone. Only
    between one confirmed reading of it and the write after it is there a gap, one call long."""
    first = view(tmp_path, ["sg-withdraw-0", *YES])
    (old,) = entries(first)
    import sample

    files, db = sample.sample("sign", folio.DAY)
    path = "signatures/" + old["id"]
    db[path] = old
    for wait in (600, 900, 1200, 1500, 1800):  # one card is changed at 1500, both at 2100
        acts = [{"wait": wait}, {"remove": path}, {"wait": 60000}]
        spec = dict(extra=files, db=db, owner=True, hash="cards", latency=300, load=0)
        out = folio.run(tmp_path, acts, strict=False, **spec)
        assert not entries(out) and not traces(out), wait


@pytest.mark.parametrize("act", ["sign", "withdraw"])
def test_a_write_that_lands_after_not_saved_is_taken_out_again(tmp_path, act):
    acts = [f"sg-{act}-0", {"wait": 1000}, {"hang": "late:30000"}, "sg-go", {"wait": 15000}]
    out = view(tmp_path, [*acts, {"hang": None}])
    assert "Not saved" in out.seen("sg-err")
    out = view(tmp_path, [*acts, {"hang": None}, "sg-cancel", {"wait": 120000}])
    assert not entries(out) and out["db"].get("deck/signatures", {"count": 0})["count"] == 0
    # but the one tried again stays, whenever the first lands
    out = view(tmp_path, [*acts, {"hang": None}, "sg-go", {"wait": 120000}])
    assert [s["action"] for s in entries(out)] == [act]
    assert out["db"]["deck/signatures"]["count"] == 1


def test_a_wrong_tried_again_after_a_reading_is_dated_after_it(tmp_path):
    import sample

    read = "2026-12-22T12:06:00.000Z"
    acts = ["sg-dispute-0", {"type": "sg-note", "value": "7 mg"}, {"wait": 1000}]
    acts += [{"hang": "set"}, "sg-go", {"wait": 30000}, {"hang": None}, {"wait": 600000}]
    mark = {"put": "deck/signing", "data": {"since": sample.SIGNING, "read": read}}
    out = view(tmp_path, [*acts, mark, "sg-go", {"wait": 60000}], tz="UTC")
    (s,) = entries(out)
    assert s["at"] > read and s["sum"] == cme.signature_sum(s)
    assert out.seen("sg-status") == "Marked wrong." and out["db"]["deck/signatures"]["count"] == 1


# ---------------------------------------------------------------- cards that wait for a signature


def waiting_ledger(bank="page", **config):
    held = {
        "fact": "w/x/y",
        "rests_on": [dict(wid("w1"), statement="Wait for me."), wid("w2")],
        "claims": ["w1@" + POINT, "w3@" + POINT],
    }
    st = {"config": dict(OWN, claims_bank=bank, claims_signing="page", **config)}
    st.update(claims_out=[], sessions=[], deck={"signing": SINCE, "home": "page"})
    st[cme.CARDS_ON_PAGE] = {"on": "2026-11-01", "url": None, "page_signing": SINCE}
    day = cme.parse_date("2026-11-04")
    cme.note_waiting_cards(st, "S0001", [held, dict(held, fact="w/x/z")], day)
    return st, day


@pytest.mark.parametrize("bank", ["page", "made-up/bank"])
def test_the_claims_cards_wait_for_are_sent_to_the_page_wherever_the_bank_lies(tmp_path, bank):
    st, day = waiting_ledger(bank)

    def send(name, deck=None):
        os.makedirs(tmp_path / name)
        cme.write_deck(str(tmp_path / name), {}, st, "S0001", [], deck, day)
        cards = tmp_path / name / "publish" / "cards"
        return {p.name: json.loads(p.read_text()) for p in cards.glob("*.json")}

    sent = send("a")  # no card was released in this round
    (c,) = sent["to_sign.json"]["claims"]
    assert (c["id"], c["statement"], c["cards"]) == ("w1", "Wait for me.", 2)
    own = sent["index.json"]["signing_own"]
    assert own["waits"] is True and own["answers"] == [{"id": "w3", "point": POINT}]
    assert "to_sign.json" not in send("b")  # nothing new to say
    st["cards_waiting"] = []
    sent = send("c", {"summary": None})
    assert sent["to_sign.json"]["claims"] == [] and "waits" not in sent["index.json"]["signing_own"]


def test_the_owner_of_another_page_gets_a_list_of_them_only_with_a_bank_of_his_own(tmp_path):
    st, day = waiting_ledger()
    st["config"].update(claims_signing=SLUG)
    his = json.loads(json.dumps(st))
    his["config"].update(claims_bank=None)  # the shared bank
    os.makedirs(tmp_path / "a")
    cme.write_deck(str(tmp_path / "a"), {}, his, "S0001", [], {"summary": None}, day)
    assert not (tmp_path / "a" / "publish" / "cards" / "to_sign.json").exists()
    # with a bank of his own the view beside his page shows them, and the weekly merge carries (#775)
    os.makedirs(tmp_path / "b")
    cme.write_deck(str(tmp_path / "b"), {}, st, "S0001", [], {"summary": None}, day)
    cards = tmp_path / "b" / "publish" / "cards"
    assert json.loads((cards / "to_sign.json").read_text())["claims"][0]["id"] == "w1"
    index = json.loads((cards / "index.json").read_text())
    assert index["signing_list"]["waits"] is True and "signing_own" not in index


@pytest.mark.parametrize("bank", ["page", "github"])
def test_claims_that_cards_wait_for_come_first_and_can_be_signed(tmp_path, bank):
    def held(files, db):
        files["cards/index.json"]["signing_own"].update(bank=bank, waits=True)
        claims = [dict(wid("w1"), statement="Wait for me.", cards=2)]
        files["cards/to_sign.json"] = {"schema": 1, "claims": claims}

    out = view(tmp_path, change=held)
    seen = out.seen("signing-root")
    assert seen.index("Cards wait for these") < seen.index("Wait for me.")
    assert seen.index("Wait for me.") < seen.index("Behind your cards")
    assert "Two cards wait for it" in seen
    n = row_of(out, "Wait for me.")
    (s,) = entries(view(tmp_path, ["sg-sign-" + n, *YES], change=held))
    assert (s["claim"], s["action"], s["sum"]) == ("w1", "sign", cme.signature_sum(s))
    assert cme.claims_signature_problem(s) is None


@pytest.mark.parametrize("bank", ["page", "github"])
def test_a_claim_changed_since_it_was_signed_is_shown_as_it_is_now(tmp_path, bank):
    def refused(files, db):
        old = entry("w1", at="2026-12-20T09:00:00.000Z", id="sg-old")
        db["signatures/sg-old"] = dict(old, done=True)
        db["deck/signing"]["read"] = "2026-12-21T00:00:00Z"
        now = dict(wid("w1"), statement="New words.")
        row = {"why": "changed", "reason": "the claim has changed", "claim": now}
        own = files["cards/index.json"]["signing_own"]
        own.update(bank=bank, merged="2026-12-21T00:00:00Z", refused={"sg-old": row})

    n = row_of(view(tmp_path, change=refused), "New words.")
    out = view(tmp_path, ["sg-sign-" + n, *YES], change=refused)
    (s,) = [x for x in entries(out) if x["id"] != "sg-old"]
    assert s["claim"] == "w1" and s["seen"]["statement"] == "New words."


# ---------------------------------------------------------------- an entry met twice, and a list that is not whole


def test_an_edit_is_taken_once_and_not_reported_the_second_time():
    e = entry("a", "edit", edit={"statement": "A widget takes 9 mg."})
    files = {POINT_FILE: bank_text(wid("a"))}
    files.update(cme.bank_merge(files, out_doc(signatures=[e]))[0])
    again = entry("a", "edit", at="2026-11-04T09:00:09.000Z", edit=e["edit"], id="sg-again")
    for sig in (e, again):
        out, counts = cme.bank_merge(files, out_doc(signatures=[sig]))
        assert not out and "refused_signatures" not in counts and counts["passed_over"] == 1
    # an edit to other words is still refused, with the claim as it stands
    other = entry("a", "edit", edit={"statement": "A widget takes 8 mg."}, id="sg-other")
    other = summed(other, at="2026-11-05T09:00:00.000Z")
    _, counts = cme.bank_merge(files, out_doc(signatures=[other]))
    row = counts["refused_signatures"]["sg-other"]
    assert row["why"] == "changed" and row["claim"]["statement"] == "A widget takes 9 mg."


def test_a_signature_never_settles_a_reading_its_signer_had_not_seen():
    rows = [{"verdict": "disagree", "date": "2026-11-03", "says": "7 mg."}]
    c = dict(wid("a", standing="contested"), readings=list(rows))
    s = entry("a", standing="contested", shown=(rows, []))
    assert cme.signature_holds(c, s) is None
    for day in ("2026-11-01", "2026-11-04", "2026-11-05"):  # whatever its day (#775)
        more = dict(rows[0], date=day)
        assert cme.signature_holds(dict(c, readings=[*rows, more]), s) == "doubt"
    del s["seen"]["doubt"]  # a page of before that does not say what it showed
    assert cme.signature_holds(c, s) == "doubt"
    assert cme.signature_holds(c, entry("a", "withdraw")) is None


def test_the_cards_of_the_owner_of_another_page_settle_no_doubt():
    rules = [{"path": p, "read": "owner", "write": "owner"} for p in ("signatures", "deck/signing")]
    s = entry("a", standing="contested")
    row = {"updatedAt": "2026-11-04T09:30:00Z", "data": s}
    deck = {"audience": "owner", "rules": rules, "since": SINCE, "read": "2026-11-04T10:00:00Z"}
    deck.update(merged=None, count=cme.signatures_count([s]), signatures=[row])
    for to, standing in (("page", "signed"), (SLUG, "contested")):
        st = {"config": dict(OWN, claims_signing=to), "deck": {"signing": SINCE}, "claims_out": []}
        st[cme.CARDS_ON_PAGE] = {"on": "2026-11-01", "url": None, "page_signing": SINCE}
        bank = cme.bank_from_files([wid("a", standing="contested")], [])
        bank, counts = cme.claims_signed_apply(bank, {"deck": deck}, st)
        assert bank["claims"][0]["standing"] == standing, (to, counts)


class Folder:
    def __init__(self, path):
        self.path = str(path)
        os.makedirs(path / "claims_bank")
        os.makedirs(path / "publish")


def test_a_list_that_is_not_the_one_counted_is_not_carried(tmp_path):
    st, _ = waiting_ledger()
    w = Folder(tmp_path)
    deck_file(w, [entry("a"), entry("b", "dispute", note="No.")])
    assert len(cme.signatures_to_carry(w.path, st)["signatures"]) == 2
    path = cme.claims_signed_file(w.path)
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["deck"]["signatures"].pop(0)  # the objection left would hold a claim back, not travel
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    assert cme.signatures_to_carry(w.path, st) is None


def test_signatures_on_their_way_are_not_called_merged_also_when_left_twice(tmp_path):
    st, _ = waiting_ledger()
    w, info = Folder(tmp_path), {}
    deck_file(w, [entry("a")])
    st["signing"] = {"carried": "2026-11-02T00:00:00Z"}
    assert cme.signatures_noted(w.path, info, st) == 1
    for _ in range(2):  # finish-prepare run again in the same job
        assert cme.signatures_leave(w.path, info, st, "8")
        (row,) = st["claims_out"]
        assert row["from"] == cme.signing_merged(st) == "2026-11-02T00:00:00Z"
    assert st["signing"]["carried"] == "2026-11-04T10:00:00Z"


@pytest.mark.parametrize("days, said", [(None, True), (0, False)])
def test_the_close_keeps_to_the_setting(tmp_path, days, said):
    from test_cards_waiting import Round, closed, with_waiting

    rnd = Round(tmp_path).setup(config={"signing_reminder_days": days})
    with_waiting(rnd).save()
    assert ("cards_waiting" in closed(rnd)) is said


def test_the_claims_an_answer_rested_on_are_those_of_the_bank_too(monkeypatch):
    rc = sys.modules[cme._round_points.__module__]
    part = {"claims": [wid("own")], "readings": [{"claim": "read", "point": POINT}]}
    monkeypatch.setattr(rc, "round_claims", lambda work: {"q": dict(part, held={"held": POINT})})
    assert [x["id"] for x in rc._round_points("w")] == ["own", "read", "held"]


# ---------------------------------------------------------------- a whole round, with the engine's commands


DOSE = "Give widgetol 5 mg once daily to adults."


def dose_round(nxt, read_again, fact, figure, twice=False):
    """write_round's round with a card on a dose that its writer gave no form of: one reading, so
    the card waits (#840); `twice`: he gave one, and the checker's is the same."""
    folder = nxt.p("next")
    dose = wid("qc2", kind="dose", statement=DOSE)
    if twice:
        dose = with_form(dose)
    given(
        folder, [wid("qc1", statement="ALPHA widgets are tuned once a week."), dose], [wid("cc1")]
    )
    for part, new in (("questions", [wid("qc1"), dose]), ("case", [wid("cc1")])):
        verdicts(folder, part, [verdict_line(c) for c in new + [wid(x) for x in read_again[part]]])
    with open(nxt.p("next", "sealed_questions.md"), encoding="utf-8") as fh:
        topic = fh.read().split("topic: ", 1)[1].split()[0]
    cloze = "Give widgetol {{c1::%s}} once daily to adults." % figure
    said = card("Q1", fact, topic=topic, claims="qc2", cloze=cloze)
    with open(nxt.p("next", "kit_questions.md"), encoding="utf-8") as fh:
        kit = fh.read()
    nxt.write(os.path.join("next", "kit_questions.md"), kit.rstrip("\n") + "\n\n" + said)


def keyed(monkeypatch):
    """Each item of a graded round names its key, as the grading form has it."""
    unkeyed = examples.round_for

    def round_for(st, plan):
        rnd = unkeyed(st, plan)
        shorts = [it for it in rnd["items"] if it["type"] != "case"]
        for n, it in enumerate(shorts):
            it["key"] = "Q%d" % (n + 1)
        return rnd

    monkeypatch.setattr(examples, "round_for", round_for)


@pytest.mark.parametrize("figure, frees", [("5 mg", True), ("50 mg", False)])
def test_a_dose_card_waits_is_signed_in_the_view_and_goes_out_with_the_next_round(
    tmp_path, monkeypatch, figure, frees
):
    """Every step by the engine's own commands on a page's files; the view is the page's own script in
    node on what the engine published. A card that says another figure than its claim waits signed or
    not, so nobody is asked to sign for it."""
    fact = "widgetol/adults/dose"
    keyed(monkeypatch)
    nxt = Next(tmp_path / "w")
    os.makedirs(nxt.path)
    nxt.init(today=DAY, config=SIGNING)
    page = Page(tmp_path, nxt)
    ledger = page.folder / "data" / "state.json"
    st = json.loads(ledger.read_text())
    st[cme.CARDS_ON_PAGE] = {"on": DAY, "url": None, "page_signing": SINCE}
    st["deck"] = {"signing": SINCE}
    ledger.write_text(json.dumps(st))

    # the first round: prepared, played, closed
    page.open()
    with monkeypatch.context() as m:
        plain = test_own_bank.write_round

        def with_a_dose(nxt, tag, n):
            dose_round(nxt, plain(nxt, tag, n), fact, figure)

        m.setattr(test_own_bank, "write_round", with_a_dose)
        prepare_next(page, DAY, "ALPHA", 0)
    page.publish()
    page.open("start", day=PLAYED_DAY)
    save(nxt)
    page.publish()
    (held,) = page.json("data/state.json")["cards_waiting"]
    assert held["card"]["fact"] == fact and not held.get("signed")
    shut = close(nxt)[0]
    said = shut.get("cards_waiting")
    page.publish()
    listed = page.folder / "cards" / "to_sign.json"
    if not frees:
        assert said is None and not (listed.is_file() and json.loads(listed.read_text())["claims"])
        return
    assert said["count"] == 1 and "Signing view" in shut["to_sign"]["line"]

    # signed in the view
    db = {"deck/signing": {"since": SINCE}}
    out = folio.run(
        tmp_path,
        ["sg-sign-0", *YES],
        store=page.folder,
        db=db,
        owner=True,
        hash="signing",
        today=PLAYED_DAY,
    )
    assert "One card waits for it" in folio.run(
        tmp_path, store=page.folder, db=db, owner=True, hash="signing", today=PLAYED_DAY
    ).seen("signing-root")
    (sig,) = entries(out)
    assert sig["seen"]["statement"] == DOSE

    # the next preparation merges the round's claims, reads the signature and carries it
    page.open(day="2026-11-04")
    real = nxt.run_json

    def run(*args):
        if args[:1] == ("claims",) and "--fetched" in args:
            read = "2026-11-04T10:00:00Z"
            deck_file(nxt, [dict(sig)], read=read, count=out["db"]["deck/signatures"])
            got = real(*args)
            own.update(nxt.read_json("work.json")["engine_files"])
            return got
        return real(*args)

    own, finish = {}, nxt.finish

    def finished(*args, **how):  # prepare_next forgets which files are the engine's: not this one
        info = nxt.read_json("work.json")
        name = cme.CARDS_SIGNED_FILE
        nxt.write("work.json", dict(info, engine_files={name: own[name]}))
        return finish(*args, **how)

    monkeypatch.setattr(nxt, "run_json", run)
    monkeypatch.setattr(nxt, "finish", finished)
    _, got = prepare_next(page, "2026-11-04", "BRAVO", 1)
    assert got["bank"] == "ok" and got["signed"]["by_action"] == {"sign": 1}
    assert got["signed"]["to_bank"] == 1 and got["cards_waiting"] == {"waiting": 1, "signed": 1}
    page.publish()

    # and the round it prepared releases the card
    page.open("start", day="2026-11-04")
    assert save(nxt)[1]["cards"]["signed"] == 1
    page.publish()
    st = page.json("data/state.json")
    session = st["sessions"][-1]["id"]
    sent = {c["fact"]: c for c in page.json("cards/%s.json" % session)["cards"]}
    assert "5 mg" in sent[fact]["cloze"] and sent[fact].get("signed") is not False
    assert json.loads(listed.read_text())["claims"] == []
    assert [x["id"][:5] for x in st["claims_out"]][0] == "sign-"


# ---------------------------------------------------------------- a dispute, and a move, meanwhile


@pytest.mark.parametrize("day", ["2026-11-03", "2026-11-04"])
@pytest.mark.parametrize("shown, after", [(True, "signed"), (False, "contested")])
def test_a_signature_settles_no_dispute_that_was_not_shown(tmp_path, day, shown, after):
    """A dose shown to be wrong is never keyed or carded on an earlier word (#839, #775): not when the
    entry is used at once, nor when it is merged."""
    dispute = {"claim": "a", "point": POINT, "round": "0123456789abcdef", "date": day}
    dispute["outcome"] = "learner_right"
    text = bank_text(wid("a", kind="dose", statement=DOSE))
    files, _ = cme.bank_merge({POINT_FILE: text}, out_doc(disputed=[dispute]))
    assert json.loads(files[POINT_FILE])["standing"] == "contested"
    days = ((), [day] if shown else [])
    sig = entry("a", at="2026-11-04T09:00:00.000Z", standing="contested", shown=days)
    sig = summed(dict(sig, seen=dict(sig["seen"], statement=DOSE)))
    doc = out_doc(signatures=[sig])
    assert cme.BANK_DISPUTED in cme.bank_rels(doc)
    out, counts = cme.bank_merge(files, doc)
    assert json.loads(out.get(POINT_FILE, files[POINT_FILE]))["standing"] == after
    assert ("refused_signatures" in counts) is (after == "contested")
    both = cme.bank_merge({POINT_FILE: text}, out_doc(disputed=[dispute], signatures=[sig]))[0]
    assert json.loads(both[POINT_FILE])["standing"] == after  # in one document too
    # used at once, from the files as the engine lays them out
    nxt = Next(tmp_path / "w")
    os.makedirs(nxt.p("claims_bank", "candidates"))
    nxt.write(os.path.join("claims_bank", cme.BANK_DISPUTED), files[cme.BANK_DISPUTED])
    deck_file(nxt, [sig])
    st = {"config": SIGNING, "deck": {"signing": SINCE, "home": "page"}}
    held, _ = cme.read_bank_file(files[POINT_FILE], point=cme.claim_subtopic(POINT))
    bank, said = cme.claims_signed_read(nxt.path, st, cme.bank_from_files(held, []))
    assert bank["claims"][0]["standing"] == after and said["applied"] == (after == "signed")


def test_a_bank_moved_while_signatures_wait_takes_them_in_the_repository(tmp_path, hub):
    page, nxt, sids = full_page(tmp_path)
    ledger = page.folder / "data" / "state.json"
    st = json.loads(ledger.read_text())
    st["config"]["claims_signing"] = "page"
    row = claim("c-" + sids[0], sids[0], "checked", statement="Widgets of %s are oiled." % sids[0])
    seen = {k: row[k] for k in cme.CLAIMS_SEEN}
    sig = dict(entry(row["id"]), point=row["point"], seen=dict(seen, standing="checked"))
    info = {cme.SIGNING_JOB: {"read": "2026-11-04T10:00:00Z", "signatures": [summed(sig)]}}
    assert cme.signatures_leave(nxt.path, info, st, "x")
    (waits,) = st["claims_out"]
    rel = cme.bank_out_path(waits["id"])
    (page.folder / rel).parent.mkdir(parents=True, exist_ok=True)
    (page.folder / rel).write_text(json.dumps(nxt.read_json("publish", *rel.split("/"))))
    ledger.write_text(json.dumps(st))
    page.open()
    hub.push({"README.md": "mine\n"})
    assert hub.script("check", nxt.path)[0] == 0
    bring(page, bank(nxt, "--bring")["read"])
    code, said, _ = hub.sh(bank(nxt, "--copy-to", REPO)["run"])
    assert code == 0, said
    bank(nxt, "--switch", REPO)
    page.publish()
    assert [x["id"] for x in page.json("data/state.json")["claims_out"]] == [waits["id"]]
    page.open(day="2026-11-05")
    asked = cme.bank_send(nxt.path, nxt.read_json("work.json"), nxt.read_ledger())
    bring(page, asked["read"])
    assert hub.sh(asked["run"])[0] == 0
    st = nxt.read_ledger()
    assert cme.bank_settle(nxt.path, st, cme.parse_date("2026-11-05")) and st["claims_out"] == []
    assert cme.signing_merged(st) == "2026-11-04T10:00:00Z"
    held = hub.rows(cme.bank_path(sids[0]))[0]
    assert held["standing"] == "signed"


@pytest.mark.parametrize("bank", ["page", REPO])
def test_the_disputes_come_with_the_bank_whenever_its_claims_are_signed(tmp_path, hub, bank):
    """Nothing waits to be merged, so only the signing asks for the list of disputes: without it a
    signature older than a dispute would count at once, and nothing would say so."""
    page, nxt, sids = full_page(tmp_path)
    cid, point = "c-" + sids[0], sids[0]
    row = claim(cid, point, "contested", statement="Widgets of %s are oiled." % point)
    dispute = {"claim": cid, "point": row["point"], "round": "0123456789abcdef"}
    dispute.update(date="2026-11-04", outcome="learner_right")
    files = {cme.bank_path(point): bank_text(row), cme.BANK_DISPUTED: json.dumps(dispute) + "\n"}
    ledger = page.folder / "data" / "state.json"
    st = json.loads(ledger.read_text())
    assert not st.get("claims_out")
    st["config"].update(claims_signing="page", claims_bank=bank)
    st["deck"] = {"signing": SINCE, "home": "page"}
    if bank == REPO:
        hub.push(files)
    else:
        for part in (cme.bank_part(point), cme.bank_part(cme.BANK_CANDIDATES)):
            held = {k: v for k, v in files.items() if cme.bank_part(k.split("/")[-1][:-6]) == part}
            held = held or {cme.BANK_DISPUTED: files[cme.BANK_DISPUTED]}
            doc = json.dumps(cme.bank_part_doc(part, held))
            (page.folder / "data" / "bank" / (part + ".json")).write_text(doc)
            st["claims_page"]["parts"][part] = cme.bank_part_size(held)
    info = nxt.read_json("work.json")
    asked = cme.bank_fetch(nxt.path, info, st, [point])
    bring(page, asked["read"])
    if asked["run"]:
        assert hub.sh(asked["run"])[0] == 0
    assert cme.bank_read(nxt.path, info, st, [point])["state"] == "ok"
    seen = dict({k: row[k] for k in cme.CLAIMS_SEEN}, standing="contested")
    for days, counts in (([], {"doubt": 1, "applied": 0}), (["2026-11-04"], {"applied": 1})):
        seen["doubt"] = cme.claim_doubt([], days)
        sig = summed(entry(cid), point=row["point"], seen=dict(seen), at="2026-11-05T09:00:00.000Z")
        deck_file(nxt, [sig], read="2026-11-06T10:00:00Z")
        with open(cme.claims_bank_file(nxt.path, point), encoding="utf-8") as fh:
            rows, _ = cme.read_bank_file(fh.read(), point=point)
        said = cme.claims_signed_read(nxt.path, st, cme.bank_from_files(rows, []))[1]
        assert {k: said.get(k) for k in counts} == counts


# ---------------------------------------------------------------- signatures and a second source (#796)


def two_sources():
    """({path: text}, the claims) of a bank whose claims A and B corroborate each other."""
    claims_ = {c["id"]: c for c in second.both(second.pair())["claims"]}
    files = {
        cme.bank_path(cme.claim_subtopic(c["point"])): cme.claim_line(c) + "\n"
        for c in claims_.values()
    }
    return files, claims_


def on(c, action, day="2026-12-26", **more):
    seen = dict({k: c[k] for k in cme.CLAIMS_SEEN}, standing=c["standing"])
    at = day + "T09:00:00.000Z"
    return summed(entry(c["id"], action, at=at), point=c["point"], seen=seen, **more)


def standing_now(files):
    rows = [json.loads(x) for rel in files for x in files[rel].splitlines() if "claims/" in rel]
    return cme.new_bank([cme.claim_record(c) for c in rows])


@pytest.mark.parametrize("at_hand", [True, False])
@pytest.mark.parametrize("action", ["dispute", "withdraw", "edit"])
def test_a_claim_objected_to_or_edited_is_no_second_source_any_more(action, at_hand):
    files, held = two_sources()
    assert second.uses(standing_now(files)) == "AKTC BKTC"
    more = {"note": "Not so."} if action == "dispute" else {}
    if action == "edit":
        more["edit"] = {"statement": held["A"]["statement"] + " Always."}
    late = dict(on(held["B"], "sign"), seen=dict(held["B"], statement="Other words."))
    sigs = [on(held["A"], action, **more)] + ([summed(late)] if at_hand else [])
    doc = out_doc(signatures=sigs)
    need = {rel: files[rel] for rel in cme.bank_rels(doc) if rel in files}
    assert len(need) == (2 if at_hand else 1)
    out, counts = cme.bank_merge(need, doc)
    assert counts["signatures"] == 1 and counts["refused"] == int(at_hand)
    assert list(counts.get("refused_signatures") or {}) == ([late["id"]] if at_hand else [])
    after = standing_now({**files, **out})
    b = next(c for c in after["claims"] if c["id"] == "B")
    assert not cme.claim_uses(after, "B")["key"]  # judged from the claims, whatever B's note says
    if at_hand:
        assert not any(e["counts"] for e in b.get("same_fact") or [])


def test_a_judgement_made_on_the_words_before_an_edit_does_not_come_back_with_it():
    """One document with a reading that names a second source and an edit of an earlier day."""
    bank = second.steps(second.pair(), second.read("A"))
    held = {c["id"]: c for c in bank["claims"]}
    files = {
        cme.bank_path(cme.claim_subtopic(c["point"])): cme.claim_line(c) + "\n"
        for c in held.values()
    }
    reading = second.read("B", same_as="A@RHEUM-01b")["reading"]
    out, counts = cme.bank_merge(files, out_doc(readings=[reading]))
    assert counts["readings"] == 1 and "same_fact" in out[cme.bank_path("RHEUM-01b")]
    words = {"statement": held["A"]["statement"] + " Always."}
    sig = on(held["A"], "edit", day="2026-12-20", edit=words)
    out, counts = cme.bank_merge(files, out_doc(readings=[reading], signatures=[sig]))
    assert counts["readings"] == counts["signatures"] == 1
    after = standing_now({**files, **out})
    assert not any("same_fact" in c for c in after["claims"])


def test_a_signed_claim_keeps_its_second_source():
    files, held = two_sources()
    out, _ = cme.bank_merge(files, out_doc(signatures=[on(held["A"], "sign")]))
    after = standing_now({**files, **out})
    assert after["claims"][0]["standing"] == "signed" and second.uses(after) == "AKTC BKTC"


# ---------------------------------------------------------------- who is asked to sign


@pytest.mark.parametrize(
    "context, asked",
    [("", True), ("It eases widgets slowly.", True), ("Take 7 mg of widgetol.", False)],
)
def test_a_card_held_for_its_own_text_is_nobodys_to_sign(context, asked):
    """Two claims, one waiting for a signature. The other, read alike twice, frees no context of its
    own when the first is signed, as a claim signed itself would."""
    first = dict(wid("a", kind="dose", statement=DOSE), standing="checked")
    other = dict(wid("b", kind="dose", statement="Give gadgetol 9 mg once daily to adults."))
    other["standing"] = "corroborated"
    said = {"cloze": DOSE.replace("5 mg", "{{c1::5 mg}}"), "context": context, "rests_on": []}
    said["rests_on"] = [first, other]
    names = ["%s@%s" % (c["id"], c["point"]) for c in (first, other)]
    e = {"card": said, "claims": names[:1], "all": names}
    assert cme.signing_frees({}, e) is asked
    assert cme.signing_frees({}, dict(e, claims=names)) is True  # both signed: the context is free


def test_a_bank_on_the_page_shows_what_puts_a_claim_in_doubt_and_the_entry_says_so(tmp_path):
    """Both in the claims of the bank's parts and in one behind a card, which does not hold them (#775)."""

    def doubt(files, db):
        rests = {
            r["id"]: r
            for k, c in db.items()
            if k.startswith("cards/")
            for r in c.get("rests_on") or []
            if r["standing"] == "contested"
        }
        (cid,) = rests
        for c in db.values():  # on both its cards
            for r in c.get("rests_on") or []:
                r["standing"] = "contested" if r["id"] == cid else r["standing"]
        sub = rests[cid]["point"].split("#")[0]
        part = files["data/bank/%s.json" % cme.bank_part(sub)]["files"]
        rows = [
            {"claim": cid, "date": "2026-12-0%d" % n, "verdict": v, "says": "It says %d mg." % n}
            for n, v in ((1, "agree"), (2, "disagree"))
        ]
        lines = [json.loads(x) for x in part["claims/WID/%s.jsonl" % sub].splitlines()]
        lines = [dict(c, standing="contested") if c["id"] == cid else c for c in lines]
        part["claims/WID/%s.jsonl" % sub] = "".join(json.dumps(c) + "\n" for c in lines)
        part["readings/WID/%s.jsonl" % sub] = "".join(json.dumps(r) + "\n" for r in rows)
        at = "data/bank/%s.json" % cme.bank_part(cme.BANK_CANDIDATES)
        held = files.setdefault(at, {"files": {}})["files"]
        held[cme.BANK_DISPUTED] = json.dumps({"claim": cid, "date": "2026-12-03"}) + "\n"
        doubt.said = cme.claim_doubt(rows, ["2026-12-03"])

    out = view(tmp_path, ["sg-more"], change=doubt)
    n = row_of(out, "It says 2 mg.")
    assert "by your dispute" in out.seen("sg-row-" + n)
    (s,) = entries(view(tmp_path, ["sg-more", "sg-sign-" + n, *YES], change=doubt))
    assert s["seen"]["standing"] == "contested" and s["seen"]["doubt"] == doubt.said
