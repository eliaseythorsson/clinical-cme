# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""One page made of several files (ADR 0042): every file of a version is published together or none,
in the page store and in a folder; the page comes before the setup questions; the cards go into the
store's own publish, or to the deck page they still live on, and `settings --deck-home` says which."""

import json
import os
import shutil
from pathlib import Path

import pytest

from conftest import BLUEPRINT, page_names
from examples import cme
from test_deck import DAY, SUMMARY, URL, close, page_round
from test_unsigned_cards import held_by_bank, new_claim, recorded

FILES = page_names()
OLD_PAGE = '<meta name="cme-page-version" content="5.15.0">'


def served(out):
    return [f["as"] for f in out["files"]]


def ledger(rnd):
    return rnd.read_json("publish", "data", "state.json")


def page_file(rnd):
    return rnd.read_json("publish", "data", "page.json")


def save(rnd, deck):
    return rnd.run_json("--today", DAY, "save", "--work", rnd.path, "--deck", json.dumps(deck))


def settings(w, *args):
    return w.run_json("--today", DAY, "settings", "--work", w.path, *args)


# ---- the page's files


def test_setup_publishes_every_file_of_the_page_byte_for_byte_and_index_last_of_them(work):
    out = work.run_json("--today", DAY, "init", "--work", work.path, "--blueprint", BLUEPRINT)
    names = served(out)
    assert set(FILES) < set(names) and len(FILES) > 3
    assert FILES[-1] == "index.html"  # copied last: a copy that stopped leaves no new version
    assert (
        max(names.index(f) for f in FILES)
        == names.index("index.html")
        < names.index("data/state.json")
    )
    for rel, src in cme.page_files():
        got = Path(work.pub(*rel.split("/"))).read_bytes()
        want = Path(src).read_bytes()
        if rel.endswith(".js"):
            want = want.replace(cme.ANKI_SLOT.encode(), json.dumps(cme.ANKI_HEADER).encode())
        assert got == want, rel
        assert b"{{ANKI_HEADER}}" not in got


def test_an_older_page_gets_every_file_once_and_a_current_or_missing_one_none(work):
    work.init()
    st = work.read_ledger()
    work.write("store/index.html", OLD_PAGE)
    work.forget_job()
    work.open(today=DAY)
    out = settings(work, "--config", '{"testing": true}')
    assert out["page_upgraded"] == {"from": "5.15.0", "to": cme.PAGE_VERSION}
    assert set(FILES) <= set(served(out))
    for page in ('<meta name="cme-page-version" content="%s">' % cme.PAGE_VERSION, None):
        work.forget_job()
        work.write_ledger(st)
        if page:
            work.write("store/index.html", page)
        else:
            os.remove(work.store("index.html"))
        work.open(today=DAY)
        out = settings(work, "--config", '{"testing": true}')
        assert "page_upgraded" not in out and not set(FILES) & set(served(out))


def test_a_page_of_the_skill_that_is_not_whole_is_not_published(tmp_path, monkeypatch):
    shutil.copytree(os.path.dirname(dict(cme.page_files())["index.html"]), tmp_path / "page")
    os.remove(tmp_path / "page" / "index.html")
    monkeypatch.setattr(cme, "PAGE_FOLDER", str(tmp_path / "page"))
    with pytest.raises(cme.CmeError):
        cme.publish_page_files(str(tmp_path / "w"))
    assert not (tmp_path / "w").exists()


@pytest.mark.parametrize("text", ["", '"{{ANKI_HEADER}}" "{{ANKI_HEADER}}"'])
def test_a_page_without_exactly_one_place_for_the_anki_header_is_not_published(
    tmp_path, monkeypatch, text
):
    shutil.copytree(os.path.dirname(dict(cme.page_files())["index.html"]), tmp_path / "page")
    (tmp_path / "page" / "js" / "deck-comforts.js").write_text(text, encoding="utf-8")
    monkeypatch.setattr(cme, "PAGE_FOLDER", str(tmp_path / "page"))
    with pytest.raises(cme.CmeError):
        cme.publish_page_files(str(tmp_path / "w"))
    assert not (tmp_path / "w").exists()


def test_a_folder_store_gets_the_same_files_and_none_is_taken_for_a_document(work):
    work.init()  # published into the folder store/
    for rel in FILES:
        assert os.path.isfile(work.store(*rel.split("/"))), rel
    # a card file named as a session is no session document, whatever a read tool leaves
    work.write("store/cards/S0001.json", {"schema": 1, "session": "S0001", "cards": []})
    work.write("store/cards/index.json", {"schema": 1, "sessions": ["S0001"]})
    found, by_content = cme.store_documents(work.store())
    assert set(found) == {
        "data/state.json",
        "data/page.json",
        "data/prepared.json",
        "index.html",
    }
    assert by_content == {}


# ---- the page before the questions


def test_the_page_comes_first_and_the_ledger_joins_it_in_the_same_artifact(work):
    first = work.run_json("init", "--work", work.path, "--page-first", "--blueprint", BLUEPRINT)
    assert set(served(first)) == set(FILES) | {"data/blueprint.json"}
    assert "data/page.json" not in served(first)  # by which the page knows that setup goes on
    areas = work.read_json("publish", "data", "blueprint.json")["areas"]
    assert areas and all(a["topics"] for a in areas)
    again = work.run_json("init", "--work", work.path, "--page-first", "--blueprint", BLUEPRINT)
    assert served(again) == served(first)  # a setup taken up again: the same files, no other page
    out = work.run_json("--today", DAY, "init", "--work", work.path, "--blueprint", BLUEPRINT)
    assert set(served(out)) == set(served(first)) | {
        "data/page.json",
        "data/prepared.json",
        "data/state.json",
    }
    # the round that follows in the same folder is a page store's
    assert work.read_json("work.json")["kind"] == "page"


def test_page_first_refuses_a_store_that_holds_a_ledger(work):
    work.init()
    work.forget_job()
    work.open(today=DAY)
    r = work.run("init", "--work", work.path, "--page-first", "--blueprint", BLUEPRINT, ok=False)
    assert r.returncode and "already holds a ledger" in r.stdout


# ---- the blueprint file


def test_the_blueprint_file_goes_when_it_changed_or_was_never_written_and_never_else(work):
    work.init()
    work.open("--version", "3", today=DAY)  # a page store: never asked whether the file is there
    out = settings(work, "--config", '{"reminders": true}')
    assert "data/blueprint.json" not in served(out)
    bp = work.write("bp.md", "## Cardiology (weight: high)\n- CARD-01 Chest pain\n")
    out = settings(work, "--blueprint", bp)
    assert "data/blueprint.json" in served(out)
    doc = work.read_json("publish", "data", "blueprint.json")
    assert [t["label"] for a in doc["areas"] for t in a["topics"]] == ["Chest pain"]
    st = work.read_ledger()
    st.pop("blueprint_file")  # a ledger from before
    work.write_ledger(st)
    work.forget_job()
    work.open("--version", "3", today=DAY)
    assert "data/blueprint.json" in served(settings(work, "--config", '{"reminders": true}'))


def test_a_round_starts_without_the_blueprint_file_and_a_folder_gets_it_back(work):
    work.init()
    os.remove(work.store("data", "blueprint.json"))
    work.forget_job()
    out = work.start(DAY)
    assert "blueprint.json" not in json.dumps(out)
    out = settings(work, "--config", '{"reminders": true}')
    assert "data/blueprint.json" in served(out)


# ---- cards on the page


def test_the_save_puts_the_cards_into_the_stores_own_publish(tmp_path):
    rnd = page_round(tmp_path, home=None)
    saved = save(rnd, {"summary": SUMMARY})
    names = served(saved)
    assert {"cards/index.json", "cards/S0001.json"} <= set(names)
    assert names.index("cards/S0001.json") < names.index("data/state.json")
    assert saved["deck"]["home"] == "page" and saved["deck"]["files"] == []
    assert not {"title", "url", "create"} & set(saved["deck"])
    assert not os.path.exists(rnd.p("deck"))  # no second artifact, and no deck page
    assert not [n for n in names if n.endswith("deck.html")]
    led = ledger(rnd)
    assert led["deck"]["home"] == "page" and led["deck"]["url"] is None
    assert led["deck"]["sessions"] == ["S0001"] and led["deck"]["owed"] == []
    assert not cme.shape_problems(led)
    deck = page_file(rnd)["deck"]
    assert deck["home"] == "page" and deck["url"] is None and deck["as_of"] == DAY
    assert deck["cards_due"] == led["deck"]["due"] == 14
    sent = rnd.read_json("publish", "cards", "S0001.json")["cards"]
    assert len(sent) == 3 and all("signed" not in c for c in sent)  # nothing known of their claims
    closed = close(rnd)
    assert {"cards/index.json", "cards/S0001.json"} <= set(served(closed))
    assert "deck_owed" not in closed and "deck" not in closed["cards"]


def test_a_save_without_the_summary_sends_the_cards_and_keeps_the_count_read_last(tmp_path):
    deck = {"home": "page", "sessions": ["S0000"], "due": 9, "as_of": "2026-10-30"}
    rnd = page_round(tmp_path, home=None, deck=deck)
    saved = rnd.save()
    assert "cards/S0001.json" in served(saved)
    assert rnd.read_json("publish", "cards", "index.json")["sessions"] == ["S0000", "S0001"]
    led = ledger(rnd)["deck"]
    assert (led["due"], led["as_of"]) == (9, "2026-10-30")


def test_a_save_applied_again_after_another_device_saved_first_sends_the_cards_again(tmp_path):
    rnd = page_round(tmp_path, home=None)
    save(rnd, {"summary": None})
    fresh = tmp_path / "fresh"
    shutil.copytree(rnd.store(), fresh)
    st = json.loads((fresh / "data" / "state.json").read_text(encoding="utf-8"))
    st.update(gen=st["gen"] + 1, deck={"home": "page", "sessions": ["S0000"]})
    (fresh / "data" / "state.json").write_text(json.dumps(st), encoding="utf-8")
    out = rnd.run_json(
        "open", "--work", rnd.path, "--store", str(fresh), "--version", "6", "--reread"
    )
    assert {"cards/index.json", "cards/S0001.json"} <= set(served(out))
    assert rnd.read_json("publish", "cards", "index.json")["sessions"] == ["S0000", "S0001"]
    assert not set(FILES) & set(served(out))  # the fresh page is current


def test_a_folder_store_still_has_no_deck(tmp_path):
    rnd = page_round(tmp_path, home=None)
    info = rnd.read_json("work.json")
    rnd.write("work.json", dict(info, kind="folder", version=None))
    saved = rnd.save()
    assert not [n for n in served(saved) if n.startswith("cards/")] and "deck" not in saved


@pytest.mark.parametrize(
    "deck, home",
    [
        (None, "page"),
        ({}, "page"),
        ({"owed": ["S0001"]}, "page"),
        ({"url": URL}, "own"),
        ({"url": URL, "home": "page"}, "page"),
        ({"home": "own"}, "own"),
        ({"url": URL, "home": "elsewhere"}, "own"),
    ],
)
def test_where_a_learners_cards_live(deck, home):
    assert cme.deck_home({} if deck is None else {"deck": deck}) == home


def test_with_a_deck_page_of_its_own_nothing_goes_into_the_stores_publish(tmp_path):
    rnd = page_round(tmp_path, home=None, deck={"url": URL})
    saved = save(rnd, {"url": URL, "summary": SUMMARY})
    assert not [n for n in served(saved) if n.startswith("cards/")]
    assert {f["as"] for f in saved["deck"]["files"]} == {
        "index.html",
        "cards/index.json",
        "cards/S0001.json",
    }
    old = Path(next(f["path"] for f in saved["deck"]["files"] if f["as"] == "index.html"))
    assert 'name="cme-deck-version"' in old.read_text(encoding="utf-8")
    deck = page_file(rnd)["deck"]
    assert deck["home"] == "own" and deck["url"] == URL


def test_the_move_is_a_setting_and_so_is_the_way_back(work):
    work.init()
    st = work.read_ledger()
    st["deck"] = {
        "url": URL,
        "sessions": ["S0001"],
        "owed": ["S0002"],
        "signing": "2026-11-01T10:00:00.000Z",
        "suspended": ["cme-x@S0001"],
        "due": 3,
        "as_of": DAY,
    }
    work.write_ledger(st)
    ref = {"id": REF.split("@")[0], "point": REF.split("@")[1], "standing": "checked"}
    old = [dict(CARD, rests_on=[ref], released=DAY), dict(CARD, fact="a/b/d"), None]
    work.write("store/data/sessions/S0001.json", {"id": "S0001", "date": DAY, "cards": old})
    work.forget_job()
    work.open("--version", "3", today=DAY)
    out = settings(work, "--deck-home", "page")
    assert out["deck"] == {
        "was": "own",
        "home": "page",
        "url": None,
        "owed": 1,
        "cards_to_sign": 1,
    }
    (wait,) = ledger(work)["cards_to_sign"]
    assert wait == {"fact": "a/b/c", "claims": [REF], "round": "S0001", "made": DAY}
    assert cme.waiting_subtopics(ledger(work)) == ["CARD-03a"]
    assert out["prepared"]["kept"]
    led = ledger(work)
    assert led["deck"]["sessions"] == ["S0001"] and "signing" not in led["deck"]
    assert "suspended" not in led["deck"]  # owed again to the new home
    assert led["cards_on_page"]["url"] == URL and not cme.shape_problems(led)
    assert page_file(work)["deck"]["home"] == "page"
    # an engine that knows no home rebuilds `deck` without it: the cards stay where they are
    older = {k: led["deck"][k] for k in ("url", "sessions", "owed", "due", "as_of")}
    assert cme.deck_home(dict(led, deck=older)) == "page"
    assert cme.deck_home(dict(led, deck=dict(older, url=URL))) == "page"
    settings(work, "--deck-home", "page")  # said twice: the old link is kept
    out = settings(work, "--deck-home", "own")
    assert out["deck"]["url"] == URL and ledger(work)["deck"]["signing"] == st["deck"]["signing"]
    assert page_file(work)["deck"]["home"] == "own"


def test_after_the_move_no_save_writes_the_old_deck_page_whatever_link_it_is_given(tmp_path):
    rnd = page_round(tmp_path, home=None, deck={"url": URL, "sessions": ["S0000"]})
    settings(rnd, "--deck-home", "page")
    for out in (save(rnd, {"url": URL, "summary": SUMMARY}), close(rnd, {"url": URL})):
        assert out.get("deck", {}).get("files", []) == []
        assert not os.path.exists(rnd.p("deck")) and "cards/S0001.json" in served(out)
    led = ledger(rnd)
    assert led["deck"]["url"] is None and led["cards_on_page"]["url"] == URL


@pytest.mark.parametrize(
    "args",
    [
        ("--deck-home", "own"),  # no deck page is known
        ("--deck-home", "own", "--deck-url", "http://x"),
        ("--deck-url", URL),
        ("--deck-home", "page", "--deck-url", URL),
    ],
)
def test_a_move_that_makes_no_sense_is_refused(work, args):
    work.init()
    work.forget_job()
    work.open("--version", "3", today=DAY)
    r = work.run("settings", "--work", work.path, *args, ok=False)
    assert r.returncode and not os.path.exists(work.pub("data", "state.json"))


# ---- the owner's pages


SLUG = "0123abcd-0000-4000-8000-0123456789ab"


@pytest.mark.parametrize(
    "config, links",
    [
        ({}, None),
        ({"claims_inbox": SLUG}, None),  # invited to send claims: no owner
        ({"claims_signing": SLUG}, ("signing",)),
        ({"claims_signing": SLUG, "claims_inbox": SLUG}, ("signing", "inbox")),
    ],
)
def test_only_the_owner_of_a_signing_page_sees_the_maintainers_links(config, links):
    st = cme.new_state(cme.parse_date(DAY))
    st["config"].update(config)
    got = cme.page_doc(st)["maintainer"]
    if links is None:
        assert got is None
    else:
        assert got == {
            k: "https://claude.ai/artifact/" + SLUG if k in links else None
            for k in ("signing", "inbox")
        }


# ---- signed or not


def claim(cid="rnd-0123456789abcdef", standing="checked", signed=None, kind="dose"):
    c = {"id": cid, "kind": kind, "standing": standing, "statement": "x", "point": "CARD-03a#1"}
    return dict(c, signed=signed) if signed else c


def test_a_card_is_signed_when_every_claim_that_needs_it_is():
    on = cme.claims_signed_on
    assert on([claim(standing="signed", signed="2026-12-14")]) == "2026-12-14"
    assert on([claim()]) is None and on([]) is None
    dose = claim(standing="signed", signed="2026-12-14")
    plain = claim("lib-1", kind="recommendation")
    assert on([dose, plain]) == "2026-12-14"  # the dose is what needs a signature
    assert on([plain]) is None
    trial = dict(claim("x", "corroborated", kind="trial_result"), statement="It cut deaths by 12%.")
    assert on([dose, trial]) is None  # it states a figure of its own
    assert on([dose, claim("x", "signed", "2026-12-20")]) == "2026-12-20"
    assert on([dose, claim("x", "contested", "2026-12-01")]) is None
    assert on([claim(standing="signed", signed="2026-99-99")]) is None


CARD = {"fact": "a/b/c", "cloze": "x {{c1::y}}", "context": "z", "session": "S0001"}
REF = "rnd-0123456789abcdef@CARD-03a#1"


def planned(on=None, claims=(REF,), prepared=True):
    note = {cme.card_digest(CARD): {"on": on, "claims": list(claims)}}
    return dict(
        {cme.CARDS_SIGNATURES_KEY: note}, **({"prepared": {"made": DAY}} if prepared else {})
    )


def test_the_claims_check_notes_whether_a_card_is_signed_for_every_learner(tmp_path):
    amount = "Give widgetol 40 mg once daily."
    blank = "Give widgetol {{c1::40 mg}} once daily."

    def noted(name, *claims_):
        folder = tmp_path / name
        recorded(folder, list(claims_), blank)  # no signing page: `signing` is false
        (kit,) = folder.rglob("kit_questions.md")
        plan = {cme.CARDS_SIGNATURES_KEY: {"f" * 16: {"on": "2020-01-01"}}}
        cme.checks_compose(str(kit.parent), plan, "2026-12-13")
        assert "f" * 16 not in plan[cme.CARDS_SIGNATURES_KEY]  # nothing handed in is trusted
        (card, *_) = cme.parse_cards(kit.read_text(encoding="utf-8"))[0]
        return plan[cme.CARDS_SIGNATURES_KEY].get(cme.card_digest(card))

    dose = held_by_bank("b1", "signed", kind="dose", signed="2026-12-01")
    assert noted("signed", dose)["on"] == "2026-12-01"
    trial = held_by_bank("b2", "corroborated", kind="trial_result")
    assert noted("both", dose, trial)["on"] is None  # it states the figure too, unsigned
    typed = new_claim("qc1", kind="dose", statement=amount, standing="signed", signed="2026-12-01")
    got = noted("typed", typed)  # the author's word is no signature
    assert got is None or got["on"] is None


def test_a_released_card_says_whether_a_physician_signed_it_or_nothing():
    st = cme.new_state(cme.parse_date(DAY))  # no signing page: every learner's cards say it

    def signed(plan):
        return cme.with_claims(dict(CARD), "", st, CARD, plan).get("signed", "absent")

    assert signed(planned(on="2026-12-14")) == {"on": "2026-12-14"}
    assert signed(planned()) is False
    assert signed({}) == signed(None) == signed(planned(prepared=False)) == "absent"
    other = dict(CARD, cloze="another {{c1::text}}")
    assert "signed" not in cme.with_claims(dict(other), "", st, other, planned())
    assert cme.deck_card(dict(CARD, signed=False))["signed"] is False
    assert "signed" not in cme.deck_card(CARD)


def test_a_claim_signed_later_reaches_the_card_with_its_day(tmp_path):
    today = cme.parse_date("2026-12-20")
    st = cme.new_state(cme.parse_date(DAY))
    card = dict(CARD, signed=False)
    cme.note_cards_to_sign(st, "S0001", [card], planned(), cme.parse_date(DAY))
    assert [e["fact"] for e in cme.cards_to_sign(st)] == ["a/b/c"] and cme.deck_signed(st) == []
    path = str(tmp_path / "signed.json")
    # the bank as a later preparation reads it: not signed yet, then signed
    assert cme.claims_cards_signed({"claims": [claim()]}, st, path) is None
    bank = {"claims": [claim(standing="signed", signed="2026-12-14")]}
    assert cme.claims_cards_signed(bank, st, path)["signed_later"] == 1
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    assert doc["later"] == {"a/b/c": "2026-12-14"}
    assert cme.settle_signed_later(st, doc, today) == 1
    assert cme.deck_signed(st) == [
        {"id": cme.deck_card_id("a/b/c"), "session": "S0001", "signed": "2026-12-14"}
    ]
    assert cme.deck_suspend_owed(st) == 1 and not cme.shape_problems(st)
    assert cme.claims_cards_signed(bank, st, path) is None  # said once
    # it stops travelling after some months; a card released again takes the entry with it
    later = cme.parse_date("2027-06-01")
    kept = json.loads(json.dumps(st))
    cme.settle_signed_later(kept, {}, later)
    assert cme.deck_signed(kept) == []
    cme.note_cards_to_sign(st, "S0009", [dict(card, signed={"on": "2026-12-14"})], planned(), later)
    assert cme.cards_to_sign(st) == []
    # a claim edited since the card was written says something else: the card stays as it is, but for
    # the one the owner corrected with its claim (Edit and sign)
    cme.note_cards_to_sign(st, "S0001", [card], planned(), cme.parse_date(DAY))
    edit = dict(bank["claims"][0], history=[{"at": "2026-12-01T00:00:00Z", "statement": "old"}])
    assert cme.claims_cards_signed({"claims": [edit]}, st, path) is None
    fixed = {("a/b/c", edit["id"]): {"statement": edit["statement"]}}
    assert cme.claims_cards_signed({"claims": [edit]}, st, path, fixed)["signed_later"] == 1
    disputed = dict(bank["claims"][0], dispute={"at": "2026-12-15"})
    assert cme.claims_cards_signed({"claims": [disputed]}, st, path) is None


# ---- the page's own address, and what a round was made of


LINK = "https://claude.ai/artifact/" + SLUG


def test_the_page_knows_its_own_address_once_it_is_given(work):
    out = ("init", "--work", work.path, "--blueprint", BLUEPRINT)
    assert work.run(*out, "--page-link", "http://x", ok=False).returncode
    work.run_json("--today", DAY, *out, "--page-link", SLUG)
    assert page_file(work)["link"] == LINK and not cme.shape_problems(ledger(work))
    other = LINK.replace("0123abcd", "4567abcd")
    settings(work, "--page-link", other, "--config", json.dumps({"claims_first": True}))
    page = page_file(work)
    assert page["link"] == other and page["tools"]["pages"][0]["link"] == other
    assert work.run("settings", "--work", work.path, "--page-link", "x y", ok=False).returncode


def test_a_session_says_what_the_round_was_made_of(tmp_path):
    rnd = page_round(tmp_path, home=None)
    rnd.save()
    (e,) = page_file(rnd)["sessions"]
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    items = ledger(rnd)["sessions"][0]["items"]
    kinds = [i["type"] for i in items]
    want = {
        "mcqs": kinds.count("mcq"),
        "focused": kinds.count("focused"),
        "case": "case" in kinds,
    }
    assert e["mix"] == doc["mix"] == want
    # an old round: from the ledger when it holds it, else what its document says, else nothing
    st = ledger(rnd)
    assert cme.page_doc(st)["sessions"][0]["mix"] == want
    lists = {"sessions": [{"id": "S0000", "date": "2026-01-01"}], "reviews": [], "library": []}
    assert cme.page_doc(st, lists)["sessions"][1].get("mix") is None
    assert cme.page_session(doc)["mix"] == want
