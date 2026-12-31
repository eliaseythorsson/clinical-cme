# SPDX-License-Identifier: MIT
"""Issues #775 and #841: the Signing view with the whole of a bank that lies in a private repository,
from the list that the weekly job puts beside the page (signing_list.py, js/signing-list.js). Widgets
only, never a real claim."""

import hashlib
import json
import os
import subprocess
import sys

import pytest

import folio
from examples import cme
from test_claims_signing import SLUG
from test_deck_signing import RULES, SINCE
from test_own_bank import OWN, POINT_FILE, bank_text, out_doc, wid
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
        if rel.startswith("data/signing/") and "claims" in doc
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


DISPUTED = {("WID-03a", "doubt"): ["2026-12-04"]}


def folder(docs):
    """The list's own files, by their names in its folder."""
    at = "data/signing/%s/" % docs[SL.LIST]["list"]
    assert all(p.startswith(at) for p in docs if p != SL.LIST)
    return {p[len(at) :]: d for p, d in docs.items() if p != SL.LIST}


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
    exact = cme.claim_exact(rows[1])  # a mark counts for the words it was made on (#906)
    reads = {
        ("WID-02a", "used"): [{"date": "2026-12-02", "verdict": "agree", "round": "a" * 16}],
        ("WID-02a", "dose"): [{"date": "2026-12-02", "verdict": "agree", "exact": exact}] * 2,
        ("WID-03a", "doubt"): [
            {"date": "2026-12-03", "verdict": "disagree", "says": "7 mg.", "round": "b" * 16},
            {"date": "2026-12-01", "verdict": "agree", "round": "c" * 16},
        ],
    }
    docs = SL.build(rows, reads, DISPUTED, MERGED, "2026-12-20T00:00:00Z")
    head, part = docs[SL.LIST], folder(docs)["c000.json"]["claims"]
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
    assert docs == SL.build(rows, reads, DISPUTED, MERGED, "2026-12-20T00:00:00Z")
    assert by["doubt"]["disputes"] == ["2026-12-04"] and "disputes" not in by["down"]


def test_only_a_reading_of_the_present_words_is_shown_as_agreeing():
    """#906: three agreed, two of them with the wording before it was corrected."""
    was = claim("a", 1, kind="dose")
    before = {"at": "2026-12-14", "statement": was["statement"], "locator": was["locator"]}
    now = dict(was, statement="A widget takes 5 mg.", standing="corroborated", history=[before])
    old = {"date": "2026-12-14", "verdict": "agree", "exact": cme.claim_exact(was)}
    new = {"date": "2026-12-14", "verdict": "agree", "digest": cme.claim_exact(now)}
    against = {"date": "2026-12-10", "verdict": "disagree", "says": "5 mg.", "round": "b" * 16}
    got = SL.entry(now, [old, dict(old), new, against])
    assert got["agree"] == 1 and "digest" not in json.dumps(got)
    assert got["differ"] == [
        {"date": "2026-12-10", "says": "5 mg."}
    ]  # all that a signature settles
    got = SL.entry(dict(now, standing="contested"), [old, new, against])
    assert [r["verdict"] for r in got["readings"]] == ["disagree", "agree"]


def test_a_large_bank_stays_under_what_one_publish_takes(monkeypatch):
    monkeypatch.setattr(SL, "PART_CLAIMS", 2)
    monkeypatch.setattr(SL, "PARTS_MAX", 10)
    rows = [claim("c%03d" % n, n % 30 + 1) for n in range(101)]
    docs = SL.build(rows, {})
    assert docs[SL.LIST]["part"] == 11
    assert len([p for p in folder(docs) if p.startswith("c")]) == 10
    assert SL.WORD_FILES + SL.ID_FILES + 160 + 1 <= SL.CALL_FILES <= 256


def write_bank(root, rows):
    for c in rows:
        path = root / "claims" / "WID" / (c["point"].split("#")[0] + ".jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(c) + "\n")
    return str(root)


def served(paths):
    return json.dumps({"note": "x", "files": [{"path": p, "size": 1} for p in paths]})


def publish(page, todo):
    """The page after one publish_files: {path: document}."""
    assert len(todo["files"]) <= 256 and len(todo["remove"]) <= 256
    page = {k: v for k, v in page.items() if k not in todo["remove"]}
    for f in todo["files"]:
        with open(f["path"], encoding="utf-8") as fh:
            page[f["as"]] = json.load(fh)
    return page


def whole(page):
    """Whether the page has every file of the list that its list.json names."""
    head = page[SL.LIST]
    names = ["c%03d.json" % n for n in range(-(-head["count"] // head["part"]))]
    names += ["w%02d.json" % n for n in range(SL.WORD_FILES)]
    names += ["i%02d.json" % n for n in range(SL.ID_FILES)]
    return all("data/signing/%s/%s" % (head["list"], n) in page for n in names)


@pytest.mark.parametrize("size", [250, 40])
def test_the_page_has_a_whole_list_after_every_publish_however_many_it_takes(
    tmp_path, capsys, monkeypatch, size
):
    monkeypatch.setattr(SL, "CALL_FILES", size)
    bank = write_bank(tmp_path / "bank", [claim("c1", kind="dose"), claim("c2")])
    page = {"index.html": {}, "data/state.json": {}, "data/signing/left-over/c000.json": {}}
    for run in range(2):
        out, there = tmp_path / ("o%d" % run), tmp_path / ("files%d.json" % run)
        there.write_text(served(page))
        args = ["--bank", bank, "--out", str(out), "--merged", MERGED, "--page", str(there)]
        assert SL.main([*args, "--at", "2026-12-2%dT00:00:00Z" % run]) == 0
        said = capsys.readouterr().out
        assert json.loads(said)["claims"] == 2 and wid("c1")["statement"] not in said
        todo = json.loads((out / "publish.json").read_text())["calls"]
        assert (len(todo) == 1) == (size == 250)
        for one in todo:
            page = publish(page, one)
            assert SL.LIST not in page or whole(page)
        assert page[SL.LIST]["generated"] == "2026-12-2%dT00:00:00Z" % run
        # only the list's own files ever go, and nothing of an earlier list or of a broken run stays
        name = page[SL.LIST]["list"]
        assert {"index.html", "data/state.json"} <= set(page)
        old = [p for p in page if p.startswith("data/signing/") and p != SL.LIST and name not in p]
        assert not old


def test_a_bank_that_has_not_changed_is_not_published_again(tmp_path, capsys):
    bank = tmp_path / "bank"
    write_bank(bank, [claim("c1")])

    def git(*args):
        who = ["-c", "user.name=x", "-c", "user.email=x@example.org"]
        subprocess.run(["git", "-C", str(bank), *who, *args], check=True, capture_output=True)

    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "x")
    assert SL.main(["--bank", str(bank), "--out", str(tmp_path / "a")]) == 0
    before = ["--before", str(tmp_path / "a" / "data" / "signing" / "list.json")]
    assert SL.main(["--bank", str(bank), "--out", str(tmp_path / "b"), *before]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1]) == {"unchanged": True}
    assert not (tmp_path / "b").exists()
    write_bank(bank, [claim("c2")])  # not committed: no commit speaks for it
    assert SL.main(["--bank", str(bank), "--out", str(tmp_path / "c"), *before]) == 0
    git("add", "-A")
    git("commit", "-qm", "y")
    assert SL.main(["--bank", str(bank), "--out", str(tmp_path / "d"), *before]) == 0
    assert (tmp_path / "c" / "publish.json").exists() and (tmp_path / "d" / "publish.json").exists()


def test_the_list_is_taken_off_a_page_that_others_can_open(tmp_path, capsys):
    paths = ["index.html", "data/state.json", SL.LIST]
    paths += ["data/signing/%016x/c%03d.json" % (n % 3, n) for n in range(600)]
    there = tmp_path / "files.json"
    there.write_text(served(paths))
    assert SL.main(["--take-off", str(there)]) == 0
    page = dict.fromkeys(paths)
    for one in json.loads(capsys.readouterr().out)["calls"]:
        page = publish(page, one)
    assert sorted(page) == ["data/state.json", "index.html"]
    there.write_text("[]")
    assert SL.main(["--take-off", str(there)]) == 1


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


FROM = [
    ({"type": "guideline", "tier": 1}, "Guideline", False),
    ({"type": "product text", "tier": 1}, "Product text", False),
    ({"type": "trial", "tier": 2}, "Trial", False),
    ({"type": "systematic review", "tier": 2}, "Systematic review", False),
    ({"type": "review", "tier": 3}, "Review article", True),
    ({"type": "teaching", "tier": 3}, "Teaching article", True),
    ({"tier": 1}, "Guideline or product text", False),  # a claim from before there were types
    ({"tier": 3}, "Review, textbook or society page", True),
    ({"type": "guideline", "tier": 3}, "Review, textbook or society page", True),  # no such claim
]


@pytest.mark.parametrize("standing", ["checked", "signed"])
@pytest.mark.parametrize("about,name,expert", FROM)
def test_each_claim_says_what_kind_of_document_it_comes_from(view, about, name, expert, standing):
    """#800, ADR 0046: and that it is expert opinion where claim_expert says so, signed or not."""

    def typed(files, db):
        for c in listed(files).values():
            if c["id"] == C50:
                c.pop("type", None)
                c.update(about, standing=standing, signed="2026-12-01")

    assert cme.claim_expert(about) == expert
    html = view([look(C50)], change=typed).html("sg-row-0")
    said = html.split('<p class="from">')[1].split("</p>")[0]
    assert said == name + (" · <b>Expert opinion</b>" if expert else "")


def test_the_list_and_the_engines_own_lists_carry_the_type():
    rows = [claim("a", type="review", tier=3), claim("b", 2)]
    part = folder(SL.build(rows, {}))["c000.json"]["claims"]
    assert {c["id"]: c.get("type") for c in part} == {"a": "review", "b": None}
    (row,) = cme.claim_rows(["a"], {"a": rows[0]}, {"a": ("a@WID-01a", True)}, {})
    assert (row["type"], row["tier"]) == ("review", 3)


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
    held = dict(claim, readings=claim["readings"] + [differs("2026-12-19")])
    assert cme.signature_holds(held, s) == "doubt"  # one that was not on the screen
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
            d
            for r, f in files.items()
            if r.startswith("data/signing/")
            for d in f.get("claims", ())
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
            if rel.startswith("data/signing/") and "/w" in rel:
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
            for c in doc["claims"] if "claims" in doc and "signing" in rel else ():
                c["statement"] = "5\u200b0 mg"

    assert "5[U+200B]0 mg" in view(change=hidden).seen("signing-root")


# ---------------------------------------------------------------- the rounds of the owner of the older page


def viewed(cid, action="sign", standing="checked", words=None, shown=((), ()), **more):
    c = dict(wid(cid), **(words or {}))
    s = entry(cid, action, standing=standing, **more)
    s["seen"].update(digest=cme.claim_exact(c), doubt=cme.claim_doubt(*shown))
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


def differs(date, says="7 mg."):
    row = {"claim": "a", "point": POINT, "round": hashlib.md5((date + says).encode()).hexdigest()}
    return dict(row, date=date, verdict="disagree", says=says)


def test_only_the_doubt_that_was_on_the_screen_is_settled():
    """The review of #904: a list of 20 October, a reading or a dispute of the 25th, signed on 4 November."""
    first, later = differs("2026-10-19"), differs("2026-10-25", "9 mg.")
    key = "a", cme.claim_subtopic(POINT)

    def after(held, shown, disputes=(), days=()):
        sig = viewed("a", standing="contested", shown=(shown, days))
        st, counts = applied("contested", sig, held, {key: list(disputes)})
        # and the same where the engine itself carries it into a bank of one's own
        files = {POINT_FILE: bank_text(wid("a", standing="contested"))}
        files[cme.bank_readings_path(key[1])] = "".join(json.dumps(r) + "\n" for r in held)
        rows = [
            {"claim": "a", "point": POINT, "round": "%016x" % n, "date": d}
            for n, d in enumerate(disputes)
        ]
        rows = [json.dumps(dict(x, outcome="learner_right")) + "\n" for x in rows]
        files[cme.BANK_DISPUTED] = "".join(rows)
        out, told = cme.bank_merge(files, out_doc(signatures=[sig]))
        now = json.loads(out[POINT_FILE])["standing"] if out else "contested"
        assert now == st
        return st, told.get("refused_signatures", {}).get(sig["id"], {}).get("claim")

    assert after([first], [first])[0] == "signed"
    assert after([first, later], [later, first])[0] == "signed"
    st, again = after([first, later], [first])
    # refused with all that puts it in doubt, so that the page can show it and he can settle it
    assert st == "contested" and [r["date"] for r in again["differ"]] == [
        "2026-10-19",
        "2026-10-25",
    ]
    assert (
        after(again["differ"] and [first, later], again["differ"] and [first, later])[0] == "signed"
    )
    again = [dict(r, verdict="disagree") for r in again["differ"]]
    assert after([first, later], again)[0] == "signed"
    st, again = after([first], [first], ["2026-10-25"])
    assert (st, again["disputes"]) == ("contested", ["2026-10-25"])
    assert after([first], [first], ["2026-10-25"], again["disputes"])[0] == "signed"
    assert (
        after([], [], ["2026-10-25", "2026-10-25"], ["2026-10-25"])[0] == "contested"
    )  # two of a day


def on_the_older_page(at, change, *lists, **more):
    """His round's reading of a signature made at `at` on the older page, whose claim was changed at
    `change`; `lists`: those the page has had."""
    st = {"config": dict(OWN, claims_signing=SLUG, claims_bank="made-up/bank"), "deck": {}}
    was = {k: wid("a")[k] for k in ("statement", "source", "locator", "url")}
    c = wid("a", history=[dict(was, at=change)]) if change else wid("a", **more)
    sig = {"point": POINT, "claim": "a", "action": "sign", "note": None, "edit": None, "at": at}
    doc = {"merged_through": None, "signatures": [dict(sig, sign=True)]}
    if lists:
        doc["lists"] = [x for x in lists if x]
    bank, counts = cme.claims_signed_apply(
        cme.bank_from_files([c], []), doc, st, "2026-11-20T00:00:00Z"
    )
    return bank["claims"][0]["standing"], counts.get("changed", 0)


def test_his_rounds_ask_again_for_what_was_signed_on_the_older_page_on_other_words():
    new, old = "2026-11-08T22:41:00Z", "2026-11-01T22:41:00Z"
    signed, asked = ("signed", 0), ("checked", 1)
    at = "2026-11-04T09:00:00Z"
    assert on_the_older_page(at, "2026-10-30T09:00:00Z", new, old) == signed
    assert on_the_older_page(at, "2026-11-02T09:00:00Z", new, old) == asked
    assert on_the_older_page(at, "2026-11-01", new, old) == asked  # the day of the list
    assert on_the_older_page(at, None, new) == asked  # older than every list known
    assert (
        on_the_older_page("2026-11-08T23:00:00Z", "2026-11-05", new, old) == asked
    )  # just put there
    assert on_the_older_page(at, None, None) == asked  # the page's times could not be read
    assert on_the_older_page(at, None, old, standing="withdrawn")[0] == "withdrawn"
    # a file that says nothing of the lists: a change since the entry itself still counts
    assert on_the_older_page(at, "2026-11-02T09:00:00Z") == signed
    assert on_the_older_page(at, "2026-11-05T09:00:00Z") == asked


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


def test_the_engine_names_what_is_in_use_for_him_too_but_not_without_a_bank():
    card = {"rests_on": [dict(wid("a"), kind="dose")]}
    for first, kept in ((True, ["a"]), (False, [])):
        st = {"config": dict(OWN, claims_signing=SLUG, claims_first=first)}
        cme.keep_in_use(st, card, ["a@" + POINT])
        assert list(cme.signing_texts(st)) == kept


def test_a_claim_he_signed_or_found_wrong_leaves_his_list_of_what_is_in_use():
    st = {"config": dict(OWN, claims_signing=SLUG, claims_bank="made-up/bank")}
    cme.keep_in_use(st, {"rests_on": [wid("a"), wid("b")]}, ["a@" + POINT, "b@" + POINT])
    assert cme.signing_settled(st, ["a"]) and list(cme.signing_texts(st)) == ["b"]


def test_no_document_is_lost_where_two_pages_of_a_list_meet(view):
    """Two suggestions of one claim, the 500th and the 501st in the order of their claims."""

    def many(files, db):
        for k in [k for k in db if k.startswith("suggestions/")]:
            del db[k]
        point = next(iter(listed(files).values()))["point"]
        base = {"point": point, "status": "open", "old": {}, "why": "x"}
        for n in range(499):
            db["suggestions/a%03d" % n] = dict(base, claim="a%03d" % n, new={"locator": "p. 1"})
        for n in range(2):
            row = dict(base, claim=C50, new={"locator": "p. %d" % (90 + n)})
            db["suggestions/b%d" % n] = dict(row, point=listed(files)[C50]["point"])

    seen = view([look(C50)], change=many).seen("signing-root")
    assert "p. 90" in seen and "p. 91" in seen


def test_the_view_says_what_sharing_the_page_would_show(view):
    seen = view().seen("signing-root")
    assert "whoever can open the page can read it" in seen and "earlier versions" in seen


@pytest.mark.parametrize("first_in", ["the older page", "the view"])
@pytest.mark.parametrize("merged", [False, True])
def test_his_later_edit_stands_over_his_own_and_not_over_one_he_has_not_seen(first_in, merged):
    """The second review of #904: "50 mg", then ten minutes later "5 mg" on the older page."""
    t1, t2 = "2026-11-04T09:00:00.250Z", "2026-11-04T09:10:00Z"
    says = {n: {"statement": "Widgets take %d mg." % n} for n in (50, 5)}
    was = {k: wid("a")[k] for k in ("statement", "source", "locator", "url")}
    old = {"point": POINT, "claim": "a", "action": "edit", "note": None, "sign": True}
    pages, deck = [dict(old, at=t2, edit=says[5])], []
    if first_in == "the view":
        deck = [viewed("a", "edit", at=t1, edit=says[50])]
    else:
        pages.insert(0, dict(old, at=t1, edit=says[50]))

    def after(claim):
        st = {"config": dict(OWN, claims_signing=SLUG, claims_bank="made-up/bank")}
        st["deck"] = {"signing": SINCE, "home": "page"}
        rows = [{"updatedAt": "2026-11-04T10:00:00Z", "data": s} for s in deck]
        read = {"audience": "owner", "rules": RULES, "since": SINCE, "read": "2026-11-05T00:00:00Z"}
        read.update(merged="2026-11-04T09:05:00Z" if merged else None, signatures=rows)
        read["count"] = cme.signatures_count(deck)
        doc = {"merged_through": read["merged"], "lists": ["2026-11-01T22:41:00Z"]}
        doc.update(signatures=pages, deck=read)
        bank = cme.bank_from_files([claim], [])
        bank, _ = cme.claims_signed_apply(bank, doc, st, "2026-11-05T01:00:00Z")
        return bank["claims"][0]["statement"]

    now = wid("a", standing="signed", signed="2026-11-04", history=[dict(was, at=t1)], **says[50])
    assert after(now if merged else wid("a")) == says[5]["statement"]
    agents = dict(was, at="2026-11-04T09:05:00Z")
    now = wid("a", history=[dict(was, at=t1), agents], statement="Widgets take 7 mg.")
    if merged:
        assert after(now) == "Widgets take 7 mg."


# ---------------------------------------------------------------- proposed decision points (#808)

PP = "pp-0a1b2c3d"
LINE = "Whether a widget with a thin note is taken out of use"


def proposal(**more):
    p = {"id": PP, "subtopic": "WID-01a", "subject": "thin note", "text": LINE, "uncited": 0}
    p.update(
        tag="Widget Guild 2024", claims=["c1", "c2", "c3"], proposed="2026-12-06", state="open"
    )
    return dict(p, **more)


def write_proposals(root, *rows):
    (root / "proposals").mkdir(parents=True, exist_ok=True)
    text = "".join(x if isinstance(x, str) else json.dumps(x) + "\n" for x in rows)
    (root / "proposals" / "points.jsonl").write_text(text, encoding="utf-8")


def list_of(tmp_path, capsys, name="o"):
    assert SL.main(["--bank", str(tmp_path / "bank"), "--out", str(tmp_path / name)]) == 0
    said = json.loads(capsys.readouterr().out)
    return json.loads((tmp_path / name / "data" / "signing" / "list.json").read_text()), said


def test_the_list_names_the_proposals_that_wait_and_no_others(tmp_path, capsys):
    write_bank(tmp_path / "bank", [claim("c%d" % n) for n in (1, 2, 3)])
    head, said = list_of(tmp_path, capsys)
    assert "points" not in head and said["points"] == 0  # as a list was before there were any
    others = [proposal(id="pp-0000000%d" % n, state=s) for n, s in enumerate(("rejected", "filed"))]
    waits = proposal(id="pp-00000009", state="approved", tag="")
    write_proposals(tmp_path / "bank", proposal(), *others, waits)
    head, said = list_of(tmp_path, capsys, "p")
    assert [p["id"] for p in head["points"]] == [PP, "pp-00000009"] and said["points"] == 2
    assert head["points"][0] == {k: proposal()[k] for k in SL.POINT_KEPT}
    # a damaged line may be a rejection: then none is shown, and the claims are listed all the same
    write_proposals(tmp_path / "bank", proposal(), "{no\n")
    head, said = list_of(tmp_path, capsys, "q")
    assert "points" not in head and said["points"] is None and head["count"] == 3


def proposed(**more):
    def change(files, db):
        ids = list(listed(files))[:3]
        files[SL.LIST]["points"] = [proposal(claims=ids + ["not-listed"], **more)]

    return change


def answered(out):
    return (out["db"] or {}).get("proposals/" + PP)


def test_a_proposal_is_one_line_with_the_claims_behind_it(view, made):
    out = view(change=proposed())
    seen = out.seen("sg-points")
    assert LINE in seen and "Widget Guild 2024" in seen
    behind = [
        listed(json.loads(made)[0])[c]["locator"] for c in list(listed(json.loads(made)[0]))[:3]
    ]
    assert not any(x in seen for x in behind)
    out = view(["sg-pp-claims-0"], change=proposed())
    assert all(x in out.seen("sg-points") for x in behind)
    assert out.html("sg-pp-behind-0").count("<li>") == 3
    # one that is looked for stands alone
    assert LINE not in view([look(C50)], change=proposed()).seen("signing-root")


def test_a_proposal_is_approved_reworded_or_rejected_with_an_undo(view):
    doc = answered(view(["sg-pp-approve-0"], change=proposed()))
    assert (doc["id"], doc["action"], doc["text"]) == (PP, "approve", LINE)
    out = view(["sg-pp-reject-0"], change=proposed())
    assert answered(out)["action"] == "reject" and "Rejected by you" in out.seen("sg-points")
    out = view(["sg-pp-reject-0", {"reload": True}, "sg-pp-undo-0"], change=proposed())
    assert answered(out)["action"] is None and "sg-pp-approve-0" in out["ids"]
    word = {"type": "sg-pp-text", "value": "  Which widget is\ntaken out of use "}
    out = view(["sg-pp-reword-0", word, "sg-pp-save"], change=proposed())
    assert answered(out)["text"] == "Which widget is taken out of use"
    assert "Which widget is taken out of use" in out.seen("sg-points")
    out = view(["sg-pp-reword-0", word, {"hot": True, "wait": 500}], change=proposed(), hot=True)
    assert out["ids"]["sg-pp-text"]["value"].strip().startswith("Which widget is")
    for bad in ("", "See [this]", "x" * 161, "Whether www.example.org is right"):
        out = view(
            ["sg-pp-reword-0", {"type": "sg-pp-text", "value": bad}, "sg-pp-save"],
            change=proposed(),
        )
        assert not answered(out) and out.seen("sg-pp-err")


def test_an_answer_that_was_read_stands_and_one_refused_is_asked_again(view):
    def answer(**more):
        def change(files, db):
            proposed()(files, db)
            row = {"id": PP, "action": "approve", "text": "Mine", "at": "2026-12-20T09:00:00.000Z"}
            db["proposals/" + PP] = dict(row, **more)

        return change

    read = {"read": "2026-12-20T22:41:00Z"}
    out = view(change=answer(**read))
    assert "sg-pp-undo-0" not in out["ids"] and "sg-pp-approve-0" not in out["ids"]
    out = view(change=answer(refused="a number of claim x", **read))
    assert "a number of claim x" in out.seen("sg-points") and "sg-pp-approve-0" in out["ids"]
    doc = answered(view(["sg-pp-approve-0"], change=answer(refused="no", **read)))
    assert doc["text"] == LINE and "refused" not in doc and "read" not in doc
    # read while the page stood open: neither undone nor overwritten
    late = {"put": "proposals/" + PP, "data": dict(id=PP, action="approve", text="Mine", **read)}
    out = view([late, "sg-pp-undo-0"], change=answer())
    assert answered(out)["action"] == "approve" and "has been read" in out.seen("signing-root")


def test_a_proposal_without_a_public_source_and_one_approved_go_on_in_a_chat(view):
    out = view(change=proposed(tag="", uncited=3))
    assert "sg-pp-approve-0" not in out["ids"] and "sg-pp-reject-0" in out["ids"]
    assert "approve " + PP in out.html("sg-points")
    out = view(change=proposed(state="approved"))
    assert not {"sg-pp-approve-0", "sg-pp-reject-0"} & set(out["ids"])
    assert "open the pull request for " + PP in out.html("sg-points")


def test_nobody_but_the_owner_sees_a_proposal_and_an_older_list_has_none(view):
    assert LINE not in view(change=proposed(), owner=False)["text"]
    out = view()
    assert not out.html("sg-points") and "proposals/" not in " ".join(out["reads"])


ALONE = [{"path": "", "read": "owner", "write": "owner"}]
SINCE_RULES, RUN = "2026-11-01T08:00:00Z", "2026-12-20T22:41:00Z"
TOOL = """import json, os, sys
with open("asked.jsonl", "a") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\\n")
said = " ".join(sys.argv)
if "CRASH" in said:
    open("proposals/points.jsonl", "w").close()
    raise SystemExit("broken")
why = "the text: a number" if "5 mg" in said else "GitHub did not say" if "OFFLINE" in said else ""
print(json.dumps({"ok": False, "error": why} if why else {"ok": True}))
sys.exit(bool(why))
"""


class Job:
    """The weekly task's step on a page whose database holds `docs`, {id: (when written, data)}: every
    write renews a document's time, as the database does."""

    def __init__(self, tmp_path, capsys, docs, **more):
        self.bank, self.at, self.capsys = tmp_path / "bank", tmp_path / "answers.json", capsys
        (self.bank / "tools").mkdir(parents=True, exist_ok=True)
        (self.bank / "tools" / "point_proposals.py").write_text(TOOL)
        (self.bank / "asked.jsonl").write_text("")
        self.db = {k: (at, dict(data)) for k, (at, data) in docs.items()}
        self.doc = {"audience": "owner", "rules": ALONE, "since": SINCE_RULES, "run": RUN}
        self.doc.update(dict({"answers": self.listing()}, **more))

    def listing(self):
        return [{"id": k, "updatedAt": at, "data": dict(d)} for k, (at, d) in self.db.items()]

    def merge(self, cid, now=RUN, **fields):
        self.db[cid] = (now, dict(self.db[cid][1], **fields))

    def script(self, **more):
        self.at.write_text(json.dumps(dict(self.doc, **more)))
        code = SL.main(["--answers", str(self.at), "--bank", str(self.bank)])
        said = self.capsys.readouterr()
        return code, json.loads(said.out) if code == 0 else said.err

    def run(self):
        """Both calls with the writes between and after them: (the first's answer, the second's)."""
        code, first = self.script()
        assert code == 0 and not self.asked()
        for cid in first["mark"]:
            self.merge(cid, read=RUN)
        for cid, why in first["again"].items():
            self.merge(cid, refused=why)
        code, second = self.script(marked=self.listing())
        assert code == 0
        for cid, why in second["refused"].items():
            self.merge(cid, refused=why)
        return first, second

    def asked(self):
        return [json.loads(x) for x in (self.bank / "asked.jsonl").read_text().splitlines()]


def reply(action="approve", text=LINE, **more):
    return dict({"id": PP, "action": action, "text": text, "at": "2026-12-19T09:00:00Z"}, **more)


ON = "2026-12-19T09:00:01Z"  # after the rules came into force
P2, P3 = "pp-00000002", "pp-00000003"


def test_the_answers_are_carried_into_the_bank_by_its_own_tool(tmp_path, capsys):
    write_proposals(tmp_path / "bank", proposal())
    nasty = '--cme $(touch x) "; rm -rf .'
    job = Job(tmp_path, capsys, {PP: (ON, reply(text=nasty))})
    first, second = job.run()
    assert first == {"mark": [PP], "again": {}}
    assert second == {"done": {PP: "approve"}, "refused": {}, "failed": {}}
    assert job.asked() == [["approve", PP, "--text=" + nasty]]
    job = Job(tmp_path, capsys, {PP: (ON, reply("reject", None))})
    assert job.run()[1]["done"] == {PP: "reject"} and job.asked() == [["reject", PP]]
    # marked in a run before, whose work was not landed: carried without another mark
    job = Job(tmp_path, capsys, {PP: ("2026-12-13T22:41:00Z", reply(read="2026-12-13T22:41:00Z"))})
    first, second = job.run()
    assert (first["mark"], second["done"]) == ([], {PP: "approve"})


@pytest.mark.parametrize("planted", [{}, {"read": "2026-10-02T00:00:00Z"}, {"action": "file"}])
def test_an_answer_planted_before_the_rules_is_never_carried_and_blocks_nobody(
    tmp_path, capsys, view, planted
):
    """The mark renews the time of a document, so only the listing before it can tell (review of #947)."""
    write_proposals(tmp_path / "bank", proposal())
    job = Job(tmp_path, capsys, {PP: ("2026-10-02T00:00:00Z", reply(text="Planted", **planted))})
    first, second = job.run()
    assert first["mark"] == [] and PP in first["again"]
    assert not any(second.values()) and not job.asked()
    # nor in the next run, when the document has a new time
    job = Job(tmp_path, capsys, job.db)
    assert job.run() == ({"mark": [], "again": {}}, {"done": {}, "refused": {}, "failed": {}})

    def there(files, db):
        proposed()(files, db)
        db["proposals/" + PP] = job.db[PP][1]

    out = view(["sg-pp-approve-0"], change=there)
    assert "Planted" not in view(change=there).seen("sg-points")
    assert answered(out) == {"id": PP, "action": "approve", "text": LINE, "at": answered(out)["at"]}


def test_the_listing_after_the_mark_does_not_pass_for_the_one_before(tmp_path, capsys):
    write_proposals(tmp_path / "bank", proposal())
    job = Job(tmp_path, capsys, {PP: ("2026-10-02T00:00:00Z", reply())})
    job.merge(PP, read=RUN)  # marked though the script did not say so
    code, said = job.script(marked=job.listing())
    assert code == 0 and not said["done"]
    code, said = job.script(answers=job.listing(), marked=job.listing())
    assert code == 1 and "before" in said and not job.asked()


def test_only_an_open_proposal_and_an_answer_nobody_can_take_back_are_carried(tmp_path, capsys):
    write_proposals(tmp_path / "bank", proposal(), proposal(id=P2, state="rejected"))
    for row in (
        reply(action=None),
        reply(refused="the text: a number"),
        reply(id=P2),
        reply(id="pp-0000000f"),
    ):
        job = Job(tmp_path, capsys, {row["id"]: (ON, row)})
        first, second = job.run()
        assert not job.asked() and not any([*first.values(), *second.values()]), row
    job = Job(tmp_path, capsys, {PP: (ON, reply())})
    code, said = job.script(marked=job.listing())  # not marked: it can still be undone on the page
    assert code == 0 and not said["done"] and not job.asked()
    now = [{"id": PP, "updatedAt": RUN, "data": reply(text="Other words", read=RUN)}]
    assert not job.script(marked=now)[1]["done"]  # changed between the listing and the mark
    for row in (reply(text=None), reply("file"), reply(id=P3)):  # none that the page writes
        job = Job(tmp_path, capsys, {PP: (ON, row)})
        assert PP in job.run()[0]["again"] and not job.asked()


def test_one_answer_that_fails_hides_no_other_and_leaves_the_bank_as_it_was(tmp_path, capsys):
    write_proposals(tmp_path / "bank", *(proposal(id=x) for x in (PP, P2, P3)))
    held = (tmp_path / "bank" / "proposals" / "points.jsonl").read_text()
    docs = {PP: (ON, reply()), P2: (ON, reply(id=P2, text="CRASH")), P3: (ON, reply(id=P3))}
    job = Job(tmp_path, capsys, docs)
    said = job.run()[1]
    assert said["done"] == {PP: "approve", P3: "approve"} and list(said["failed"]) == [P2]
    assert (tmp_path / "bank" / "proposals" / "points.jsonl").read_text() == held
    # what he can mend goes back to him; what he cannot is tried again
    docs = {PP: (ON, reply(text="Whether 5 mg is given")), P2: (ON, reply(id=P2, text="OFFLINE"))}
    job = Job(tmp_path, capsys, docs)
    said = job.run()[1]
    assert said["refused"] == {PP: "the text: a number"} and list(said["failed"]) == [P2]
    later = Job(tmp_path, capsys, job.db, run="2026-12-27T22:41:00Z")
    assert list(later.run()[1]["failed"]) == [P2]


@pytest.mark.parametrize(
    "more",
    [
        {"audience": "org"},
        {"rules": []},
        {"rules": [{"path": "proposals", "read": "owner", "write": "viewer"}]},
        {"rules": [*ALONE, {"path": "proposals/x", "read": "owner", "write": "viewer"}]},
        {"since": None},
        {"run": None},
    ],
)
def test_no_answer_counts_that_another_could_have_written(tmp_path, capsys, more):
    write_proposals(tmp_path / "bank", proposal())
    job = Job(tmp_path, capsys, {PP: (ON, reply())}, **more)
    assert job.script()[0] == 1 and job.script(marked=job.listing())[0] == 1 and not job.asked()


def test_a_count_that_is_no_number_never_reaches_the_page(tmp_path, capsys, view):
    write_bank(tmp_path / "bank", [claim("c1")])
    for n, bad in enumerate(("<img src=x onerror=1>", True, -1, 1.5, None)):
        write_proposals(tmp_path / "bank", proposal(uncited=bad))
        head, said = list_of(tmp_path, capsys, "u%d" % n)
        assert "points" not in head and said["points"] is None
    html = view(change=proposed(uncited="<img src=x>")).html("sg-points")
    assert LINE in html and "<img" not in html and "does not cite" not in html
    assert "Two of the claims rest" in view(change=proposed(uncited=2)).seen("sg-points")
