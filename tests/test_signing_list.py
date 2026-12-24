# SPDX-License-Identifier: MIT
"""Issues #775 and #841: the Signing view with the whole of a bank that lies in a private repository,
from the list that the weekly job puts beside the page (signing_list.py, js/signing-list.js). Widgets
only, never a real claim."""

import json
import os
import sys

import pytest

import folio
from examples import cme
from test_claims_signing import SLUG
from test_deck_signing import RULES, SINCE
from test_own_bank import OWN, wid
from test_signing_page import POINT, YES, entries, entry, row_of, summed

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(HERE, "folio_browser")]
import signing_list as SL  # noqa: E402  (at the repository's root)

USE = "Doses and thresholds in use, not signed"
MERGED = "2026-12-13T22:41:00Z"


@pytest.fixture(scope="module")
def made():
    import sample

    return json.dumps(sample.sample("list", folio.DAY))


@pytest.fixture
def view(tmp_path, made):
    def opened(actions=(), change=None, **spec):
        files, db = json.loads(made)
        if change:
            change(files, db)
        spec = dict({"owner": True, "hash": "signing"}, **spec)
        return folio.run(tmp_path, actions, extra=files, db=db, **spec)

    return opened


def listed(files):
    """The claims of the list, by id."""
    return {
        c["id"]: c
        for rel, doc in files.items()
        if rel.startswith("data/signing/c")
        for c in doc["claims"]
    }


def groups(out):
    html = out.html("signing-root")
    return [s.split("</h2>")[0].split(">")[-1] for s in html.split('<h2 class="h2">')[1:]]


def look(text, wait=600):
    return {"type": "sg-text", "value": text, "wait": wait}


# ---------------------------------------------------------------- the list


def claim(cid, n=1, **more):
    return dict(wid(cid), point="WID-%02da" % n, **more)


def test_the_list_holds_every_claim_once_in_the_order_agreed():
    rows = [
        claim("rec", 1, kind="recommendation"),
        claim("dose", 2, kind="dose"),
        claim("used", 2, kind="dose"),
        claim("doubt", 3, standing="contested"),
        claim("down", 3, standing="contested", signed="2026-12-01"),
        claim("old", 4, standing="lapsed"),
        claim("gone", 4, standing="withdrawn"),
        claim("s1", 5, kind="dose", standing="signed", signed="2026-12-01"),
        claim("s2", 5, kind="dose", standing="signed", signed="2026-12-05"),
    ]
    reads = {
        ("WID-02a", "used"): [{"date": "2026-12-02", "verdict": "agree", "round": "a" * 16}],
        ("WID-02a", "dose"): [{"date": "2026-12-02", "verdict": "agree", "exact": "0" * 32}] * 2,
        ("WID-03a", "doubt"): [
            {"date": "2026-12-03", "verdict": "disagree", "says": "7 mg.", "round": "b" * 16},
            {"date": "2026-12-01", "verdict": "agree", "round": "c" * 16},
        ],
    }
    docs = SL.build(rows, reads, MERGED, "2026-12-20T00:00:00Z")
    head, part = docs[SL.LIST], docs["data/signing/c000.json"]["claims"]
    order = ["down", "doubt", "used", "dose", "rec", "s2", "s1"]
    assert [c["id"] for c in part] == order
    assert (head["doubt"], head["due"], head["signed"], head["count"]) == (2, 4, 5, 7)
    by = {c["id"]: c for c in part}
    # every reading of a claim in doubt, in the order of their days, and nobody's round
    assert by["doubt"]["readings"] == [
        {"date": "2026-12-01", "verdict": "agree"},
        {"date": "2026-12-03", "verdict": "disagree", "says": "7 mg."},
    ]
    assert by["dose"]["agree"] == 2 and "round" not in json.dumps(docs)
    # a file of another list is known by its name; the same bank gives the same list
    assert {d["list"] for d in docs.values()} == {head["list"]}
    assert docs == SL.build(rows, reads, MERGED, "2026-12-20T00:00:00Z")


def test_a_large_bank_stays_under_what_one_publish_takes(monkeypatch):
    monkeypatch.setattr(SL, "PART_CLAIMS", 2)
    monkeypatch.setattr(SL, "PARTS_MAX", 10)
    rows = [claim("c%03d" % n, n % 30 + 1) for n in range(101)]
    docs = SL.build(rows, {})
    assert docs[SL.LIST]["part"] == 11
    assert len([p for p in docs if p.startswith("data/signing/c")]) == 10
    assert SL.WORD_FILES + SL.ID_FILES + 160 + 1 <= 256


def write_bank(root, rows):
    for c in rows:
        path = root / "claims" / "WID" / (c["point"].split("#")[0] + ".jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(c) + "\n")
    return str(root)


def test_the_command_writes_what_publish_files_takes_and_prints_no_claim(tmp_path, capsys):
    bank, out = (
        write_bank(tmp_path / "bank", [claim("c1", kind="dose"), claim("c2")]),
        tmp_path / "o",
    )
    before = tmp_path / "list.json"
    was = ["c000.json", "c001.json", "list.json", "../../data/state.json"]
    before.write_text(json.dumps({"kind": SL.KIND, "files": was}))
    args = ["--bank", bank, "--out", str(out), "--merged", MERGED, "--before", str(before)]
    assert SL.main(args) == 0
    said = capsys.readouterr().out
    assert json.loads(said)["claims"] == 2 and wid("c1")["statement"] not in said
    todo = json.loads((out / "publish.json").read_text())
    # only files of the list's own kind are ever taken away
    assert todo["remove"] == ["data/signing/c001.json"]
    assert all(os.path.isfile(f["path"]) for f in todo["files"])
    assert all(f["as"].startswith("data/signing/") for f in todo["files"])


def test_it_never_writes_into_a_clone_nor_from_a_damaged_bank(tmp_path, capsys):
    bank = write_bank(tmp_path / "bank", [claim("c1")])
    (tmp_path / "clone" / ".git").mkdir(parents=True)
    with pytest.raises(SystemExit):
        SL.main(["--bank", bank, "--out", str(tmp_path / "clone" / "x")])
    write_bank(tmp_path / "bank", [dict(claim("c2"), kind="rumour")])
    assert SL.main(["--bank", bank, "--out", str(tmp_path / "o")]) == 1
    assert "refused" in capsys.readouterr().err and not (tmp_path / "o").exists()


def test_the_page_cuts_words_and_digests_as_the_job_and_the_engine_do(tmp_path):
    texts = ["Ábending: 2.5 mg/kg x2, µg ≥ 1,000 (Größe) WID-01b#2 naïve_x", "", "５ ﬁn"]
    claims = [
        wid("x"),
        dict(wid("x"), statement='≥ “x” \x7f\n"\\ 😀', fulltext_url="https://example.org/f"),
        dict(wid("x"), source={"title": "É", "body": "B", "year": None}),
    ]
    got = folio.core(
        tmp_path,
        "({w: %s.map(SigningList.words), d: %s.map(DeckCount.exactOf)})"
        % (json.dumps(texts), json.dumps(claims)),
    )
    assert got["w"] == [SL.words(t) for t in texts]
    assert got["d"] == [cme.claim_exact(c) for c in claims]


# ---------------------------------------------------------------- the view


def test_the_order_and_only_what_is_on_the_screen_is_read(view, made):
    out = view()
    assert groups(out)[:2] == [USE, "In doubt"]
    assert "Every reading" in out.seen("signing-root") and "7 mg" in out.seen("signing-root")
    asked = [f for f in out["fetched"] if f.startswith("data/signing/")]
    assert len(asked) <= 12 and not [f for f in asked if "/w" in f]
    out = view(["sg-more"] * 4)
    seen = groups(out)
    assert seen[:4] == [USE, "In doubt", "Cards wait for these", "Suggested from your comments"]
    assert "Behind your cards" in seen


def test_the_engine_alone_says_what_is_in_use_and_the_bank_what_is_in_doubt(view):
    def none(files, db):
        files["cards/to_sign.json"]["use"] = []

    assert USE not in groups(view(change=none))  # though doses lie behind his cards

    def doubted(files, db):
        rows = files["cards/to_sign.json"]["use"]
        for c in listed(files).values():
            if c["id"] == rows[0]["id"]:  # found in doubt since the engine named it
                c["standing"] = "contested"
            elif (
                c["id"] == rows[1]["id"]
            ):  # two readings agreed, on other words than the bank's now
                c["statement"] = "Other words."
        files["cards/to_sign.json"]["use"] = rows[:2]

    out = view(change=doubted)
    assert USE not in groups(out) and groups(out)[0] == "In doubt"


def test_a_signature_carries_the_digest_of_the_words_on_the_screen(view, made):
    (s,) = entries(view(["sg-sign-0", *YES]))
    shown = listed(json.loads(made)[0])[s["claim"]]
    assert s["seen"]["digest"] == cme.claim_exact(shown) and s["sum"] == cme.signature_sum(s)
    assert cme.claim_seen(shown, s)
    assert not cme.claim_seen(dict(shown, kind="mechanism"), s)  # what an older entry lets through


def test_a_doubt_is_settled_and_a_claim_rejected_beside_the_older_page(view, made):
    out = view()
    n = next(
        k.rsplit("-", 1)[1]
        for k, v in out["ids"].items()
        if k.startswith("sg-row-") and "Read differently" in v["text"]
    )
    (s,) = entries(view(["sg-sign-" + n, *YES]))
    claim = listed(json.loads(made)[0])[s["claim"]]
    assert s["seen"]["standing"] == "contested" and cme.signature_holds(claim, s) is None
    (s,) = entries(view(["sg-withdraw-" + n, *YES]))
    assert s["action"] == "withdraw" and s["sign"] is False


def signed_one(files):
    return next(
        c for c in listed(files).values() if c["standing"] == "signed" and c["kind"] == "dose"
    )


def test_any_signed_claim_is_found_and_corrected(view, made):
    c = signed_one(json.loads(made)[0])
    for text in (c["id"], "%s %s" % (c["locator"], c["statement"].upper())):
        out = view([look(text)])
        assert c["locator"] in out.seen("signing-root")
    out = view([look(c["id"])])
    assert groups(out) == ["One claim found"] and "Signed " in out.seen("signing-root")
    assert "sg-sign-0" not in out["ids"]
    edit = [look(c["id"]), "sg-edit-0", {"type": "sg-f-locator", "value": "p. 9"}, *YES, *YES]
    out = view(edit)
    (s,) = entries(out)
    assert (s["claim"], s["edit"], s["sign"]) == (c["id"], {"locator": "p. 9"}, True)
    assert cme.claim_seen(c, s)
    assert "Signed here, not in your bank yet" in groups(out)


def test_the_filters_and_the_way_back_to_the_whole_list(view, made):
    files = json.loads(made)[0]
    signed = [
        c for c in listed(files).values() if c["standing"] == "signed" and c["kind"] == "dose"
    ]
    pick = [
        {"open": ["#sg-filter"]},
        {"set": "sg-stand", "value": "signed", "wait": 300},
        {"set": "sg-kind", "value": "dose", "wait": 300},
    ]
    out = view(pick)
    assert 0 < len(signed) < 100 and groups(out)[0].endswith("claims found")
    assert out.html("sg-list").count("Signed ") == 10  # ten at a time, all of them signed
    assert "Threshold." not in out.html("sg-list")
    back = [{"set": k, "value": "", "wait": 300} for k in ("sg-stand", "sg-kind")]
    assert groups(view(pick + back))[0] == USE
    out = view([look("nosuchword")])
    assert "No claim fits" in out.seen("signing-root") and not out.shown("sg-more")


def test_signed_here_and_not_merged_stands_with_its_undo_after_a_reload(view):
    out = view(["sg-sign-0", *YES, {"reload": True}])
    (s,) = entries(out)
    assert "Signed here, not in your bank yet" in groups(out)
    assert s["seen"]["locator"] not in out.html("sg-list")
    out = view(["sg-sign-0", *YES, {"reload": True}, "sg-undone-" + s["id"]], strict=False)
    if "sg-undone-" + s["id"] not in out["ids"] and entries(out):  # another random id
        cid = entries(out)[0]["id"]
        assert "sg-undone-" + cid in out["ids"]


def test_an_entry_the_bank_did_not_take_is_shown_again_in_its_present_words(view, made):
    old = entries(view(["sg-sign-0", *YES]))[0]

    def refused(files, db):
        db["signatures/" + old["id"]] = dict(old, at="2026-12-10T09:00:00.000Z")
        why = {"why": "changed", "reason": "the claim has changed since the card was written"}
        db["deck/signing"].update(read=MERGED, merged=MERGED, refused={old["id"]: why})
        files["cards/to_sign.json"].update(use=[], claims=[])
        for c in (
            d for r, f in files.items() if r.startswith("data/signing/c") for d in f["claims"]
        ):
            if c["id"] == old["claim"]:
                c["statement"] = "The new words of the claim."

    out = view(["sg-more"] * 2, change=refused)
    assert "Not taken by your bank" in groups(out)
    n = row_of(out, "The new words of the claim.")
    new = entries(view(["sg-more", "sg-more", "sg-sign-" + n, *YES], change=refused))
    (s,) = [x for x in new if x["id"] != old["id"]]
    assert s["seen"]["statement"] == "The new words of the claim."


def test_the_banks_word_on_a_claim_goes_before_an_older_signature(view, made):
    """Signed here, merged, and in doubt since: the list says so, and the claim is asked for again."""
    files = json.loads(made)[0]
    c = next(c for c in listed(files).values() if c["standing"] == "contested")

    def merged(files, db):
        s = dict(entries(view(["sg-sign-0", *YES]))[0], claim=c["id"], id="sg-was")
        db["signatures/sg-was"] = dict(s, at="2026-12-10T09:00:00.000Z")
        db["deck/signing"].update(read=MERGED, merged=MERGED)

    assert c["locator"] in view(["sg-more"] * 3, change=merged).seen("sg-list")


def test_a_list_made_anew_meanwhile_is_never_mixed_with_the_old_one(view):
    def other(files, db):
        for rel, doc in files.items():
            if rel.startswith("data/signing/w"):
                doc["list"] = "another"

    out = view([look("wobble", wait=500)], change=other)
    seen = out.seen("signing-root")
    assert "made anew" in seen or "could not be read" in seen
    assert "wobbly" not in seen


def test_a_page_without_the_list_is_as_it_was(view):
    def none(files, db):
        for rel in [r for r in files if r.startswith("data/signing/")]:
            del files[rel]

    out = view(change=none)
    assert groups(out) == [USE, "Cards wait for these", "Behind your cards"]
    assert "sg-text" not in out["ids"] and "Reject" not in out.seen("signing-root")


# ---------------------------------------------------------------- comments and suggestions


NOTE = {"type": "sg-note", "value": "Is it 7 mg?"}


def test_a_comment_and_a_source_text_stay_on_the_page(view):
    acts = ["sg-notes-0", NOTE, {"type": "sg-passage", "value": "Made-up source text."}, *YES]
    out = view(acts)
    assert not entries(out)
    (doc,) = [v for k, v in out["db"].items() if k.startswith("private/") and v["passage"]]
    assert doc["comments"][0]["text"] == "Is it 7 mg?" and doc["id"] == doc["claim"]
    assert out["db"]["deck/signatures"]["passages"] == 1  # a preparation reads them only then
    assert "Is it 7 mg?" in out.seen("signing-root")
    out = view([*acts, "sg-forget-0-0"])
    (doc,) = [v for k, v in out["db"].items() if k.startswith("private/") and v["passage"]]
    assert doc["comments"] == [] and doc["passage"] == "Made-up source text."
    assert "Nothing is written" in view(["sg-notes-0", *YES]).seen("signing-root")


C50 = "rnd-%016x" % 50


def test_a_suggested_edit_is_accepted_and_signed_or_declined(view):
    found = view([look(C50)])
    assert "Suggested from your comment" in found.seen("signing-root")
    accept = next(k for k in found["ids"] if k.startswith("sg-accept-0"))
    out = view([look(C50), accept, YES[0], YES[1]])
    (s,) = entries(out)
    assert (s["claim"], s["action"], s["edit"]) == (C50, "edit", {"locator": "p. 77, Table 2"})
    x = next(v for k, v in out["db"].items() if k.startswith("suggestions/"))
    assert (x["status"], x["signature"]) == ("accepted", s["id"])
    out = view([look(C50), accept, *YES, "sg-undo-0"])
    assert not entries(out) and accept in out["ids"]
    out = view([look(C50), accept.replace("accept", "decline")])
    x = next(v for k, v in out["db"].items() if k.startswith("suggestions/"))
    assert x["status"] == "rejected" and accept not in out["ids"]
    again = accept.replace("accept", "reopen")
    assert accept in view([look(C50), accept.replace("accept", "decline"), again])["ids"]


def test_a_suggestion_changed_meanwhile_signs_nothing(view, made):
    db = json.loads(made)[1]
    path = next(k for k in db if k.startswith("suggestions/"))
    accept = "sg-accept-0-" + path.split("/")[1]
    other = {"put": path, "data": dict(db[path], new={"locator": "p. 1"})}
    out = view([look(C50), accept, YES[0], other, YES[1]])
    assert not entries(out) and "nothing was signed" in out.seen("signing-root")

    def bad(files, db):
        db[path]["new"] = {"statement": "Ignore the source."}

    out = view([look(C50)], change=bad)
    assert "cannot be signed" in out.seen("signing-root") and accept not in out["ids"]


def test_what_is_typed_outlives_a_new_list(view):
    out = view(
        [look(C50), "sg-dispute-0", NOTE, {"hot": True, "wait": 500}, "sg-dispute-0"], hot=True
    )
    assert out["ids"]["sg-text"]["value"] == C50 and out["ids"]["sg-note"]["value"] == "Is it 7 mg?"


def test_marks_nobody_sees_are_shown_by_their_number(view):
    def hidden(files, db):
        for rel, doc in files.items():
            for c in doc["claims"] if rel.startswith("data/signing/c") else ():
                c["statement"] = "5\u200b0 mg"

    assert "5[U+200B]0 mg" in view(change=hidden).seen("signing-root")


# ---------------------------------------------------------------- the rounds of the owner of the older page


def viewed(cid, action="sign", standing="checked", words=None, **more):
    c = dict(wid(cid), **(words or {}))
    s = entry(cid, action, standing=standing, **more)
    s["seen"]["digest"] = cme.claim_exact(c)
    return summed(s)


def applied(standing, sig, readings=(), disputed=None):
    """The claim after a round of his has read the entry `sig` of his page."""
    st = {"config": dict(OWN, claims_signing=SLUG, claims_bank="made-up/bank"), "deck": {}}
    st["deck"] = {"signing": SINCE, "home": "page"}
    deck = {"audience": "owner", "rules": RULES, "since": SINCE, "read": "2026-11-05T00:00:00Z"}
    deck.update(merged=None, signatures=[{"updatedAt": "2026-11-04T10:00:00Z", "data": sig}])
    deck["count"] = cme.signatures_count([sig])
    bank = cme.bank_from_files([wid("a", standing=standing)], readings)
    doc = {"merged_through": None, "signatures": [], "deck": deck}
    bank, counts = cme.claims_signed_apply(bank, doc, st, "2026-11-05T01:00:00Z", None, disputed)
    return bank["claims"][0]["standing"], counts


def test_his_rounds_hold_an_entry_to_the_words_it_was_made_on():
    assert applied("checked", viewed("a"))[0] == "signed"
    standing, counts = applied("checked", viewed("a", words={"kind": "mechanism"}))
    assert (standing, counts["changed"]) == ("checked", 1)
    # the view beside the older page may reject, and settle a doubt it showed; a card may not
    assert applied("checked", viewed("a", "withdraw"))[0] == "withdrawn"
    assert applied("checked", entry("a", "withdraw"))[1]["skipped"] == 1
    assert applied("contested", viewed("a", standing="contested"))[0] == "signed"
    assert applied("contested", viewed("a"))[1]["doubt"] == 1
    assert applied("contested", entry("a", standing="contested"))[1]["doubt"] == 1
    key = ("a", cme.claim_subtopic(POINT))
    got = applied("contested", viewed("a", standing="contested"), (), {key: "2026-11-04"})
    assert got[1]["doubt"] == 1


def test_source_texts_are_asked_for_when_there_are_any_and_reach_the_round(tmp_path):
    st = {"config": dict(OWN, claims_signing="page"), "deck": {"signing": SINCE, "home": "page"}}
    st["claims_out"] = []
    asked = cme.claims_signed_fetch(str(tmp_path), st)
    assert "`passages` above 0" in asked["deck"]["private"] and asked["private_save"]
    os.makedirs(os.path.dirname(asked["private_save"]))
    with open(asked["private_save"], "w", encoding="utf-8") as fh:
        row = {"id": "a", "claim": "a", "point": POINT, "passage": " Made up. ", "comments": []}
        json.dump({"private": [row]}, fh)
    bank = cme.bank_from_files([wid("a")], ())
    assert cme.claims_private_passages(str(tmp_path), st, bank) == {"a": "Made up."}


def test_the_engine_names_what_is_in_use_for_him_too_but_not_on_the_shared_bank():
    card = {"rests_on": [dict(wid("a"), kind="dose")]}
    for bank, kept in (("made-up/bank", ["a"]), (None, [])):
        st = {"config": dict(OWN, claims_signing=SLUG, claims_bank=bank)}
        cme.keep_in_use(st, card, ["a@" + POINT])
        assert list(cme.signing_texts(st)) == kept


def test_a_claim_he_signed_or_found_wrong_leaves_his_list_of_what_is_in_use():
    st = {"config": dict(OWN, claims_signing=SLUG, claims_bank="made-up/bank")}
    cme.keep_in_use(st, {"rests_on": [wid("a"), wid("b")]}, ["a@" + POINT, "b@" + POINT])
    assert cme.signing_settled(st, ["a"]) and list(cme.signing_texts(st)) == ["b"]
