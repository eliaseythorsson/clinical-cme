# SPDX-License-Identifier: MIT
"""Issue #842 (spec #821, ADR 0044): every learner has a claims bank of their own. Setup makes it on
their page; one set up before is moved by their next round, told once at its close, and loses nothing.
So is one who used the shared bank and its inbox (#839), who is told what became of it. The owner, who
has named his bank, is left as he is, his separate signing page too.

The real commands run, on made-up claims (widgets); only what is printed and written is read."""

import json
import os

import pytest

import test_eras
import test_own_bank
from conftest import BLUEPRINT, ROUND
from examples import cme, sealed_files
from test_cards_waiting import entry
from test_claims_submit import PLAYED_DAY, new_session, save, write_round
from test_finish_prepare import DAY, Next
from test_live_findings import close
from test_own_bank import Page, prepare_next, wid
from test_signing_page import SINCE, dose_round, keyed
from test_turn import Turns, play

SLUG = "0b4e1a2c-1111-2222-3333-444455556666"
SAID = "you now have your own claims bank"


def set_up(folder, config=None):
    """A new learner as setup leaves them: only what they answered is passed."""
    w = Next(folder)
    os.makedirs(w.path, exist_ok=True)
    out = w.run_json(
        *("--today", DAY, "init", "--work", w.path, "--blueprint", BLUEPRINT),
        *("--config", json.dumps(config or {"mcqs": 3, "focused": 0, "case": True})),
    )
    w.publish()
    w.forget_job()
    return w, out


def before(tmp_path, **config):
    """A learner set up before #842: nothing says that a bank was ever thought of."""
    w, _ = set_up(tmp_path / "w")
    st = w.read_ledger()
    del st["bank_started"]
    st["config"].update({"claims_first": False, "claims_bank": None}, **config)
    w.write_ledger(st)
    return w


def played(w):
    """A round saved and closed; (the ledger published, what the close printed)."""
    w.forget_job()
    w.save_round(PLAYED_DAY, dict(ROUND, log_id=w.read_ledger()["next_id"]))
    out = w.close_round(PLAYED_DAY)
    w.publish()
    return w.read_ledger(), out


# ---------------------------------------------------------------- a new learner


def test_setup_makes_a_private_bank_on_the_learners_page_that_starts_empty(tmp_path):
    w, out = set_up(tmp_path / "w")
    assert out["claims_bank"] == {"place": "page", "waiting": 0, "claims": 0, "bytes": 0}
    st = w.read_ledger()
    assert (st["config"]["claims_first"], st["config"]["claims_bank"]) == (True, "page")
    assert "claims_inbox" not in st["config"] and st["config"]["claims_signing"] is None
    page = w.read_json("store", "data", "page.json")
    assert page["bank"] == {
        "repo": None, "claims": 0, "full": 0, "waiting": 0, "signing": None, "reminder_days": 7,
        "only_signed": False, "signing_on": False, "can_sign": False, "signing_old": False,
    }  # fmt: skip
    assert page["tools"] is None  # nothing about repositories for one who has set none up
    _, closed = played(w)
    assert "bank_moved" not in closed  # setup has said it


def test_one_who_does_not_want_a_bank_at_setup_has_none_and_is_not_moved_later(tmp_path):
    w, out = set_up(tmp_path / "w", {"claims_first": False})
    assert "claims_bank" not in out
    st, closed = played(w)
    assert st["config"]["claims_bank"] is None and "bank_moved" not in closed


def test_from_an_empty_account_the_bank_grows_over_two_rounds(tmp_path):
    w, _ = set_up(tmp_path / "w")
    page = Page(tmp_path, w)
    page.open()
    _, got = prepare_next(page, DAY, "ALPHA", 0)
    assert got["bank"] == "empty"
    page.publish()
    page.open("start", day=PLAYED_DAY)
    save(w)
    page.publish()
    assert page.json("data/page.json")["bank"]["waiting"] == 1
    page.open(day="2026-11-04")
    _, got = prepare_next(page, "2026-11-04", "BRAVO", 1)
    page.publish()
    assert got["bank"] == "ok"
    shown = page.json("data/page.json")["bank"]
    held = sum(len(rows) for rel, rows in page.bank().items() if rel.startswith("claims/"))
    assert held > 0 and (shown["claims"], shown["waiting"], shown["full"]) == (held, 0, 0)


@pytest.mark.parametrize("signs", [False, True])
def test_a_dose_read_once_waits_and_the_close_says_what_a_new_learner_can_do(
    tmp_path, monkeypatch, signs
):
    """Signing set up after the save has sent the round's cards: the close's publish opens the view."""
    keyed(monkeypatch)
    w, _ = set_up(tmp_path / "w")
    page = Page(tmp_path, w)
    if signs:
        page.open()
        w.run_json("settings", "--work", w.path, "--config", '{"claims_signing": "page"}')
        page.publish()
    page.open()
    plain = test_own_bank.write_round

    def with_a_dose(nxt, tag, n):
        dose_round(nxt, plain(nxt, tag, n), "widgetol/adults/dose", "5 mg")

    monkeypatch.setattr(test_own_bank, "write_round", with_a_dose)
    prepare_next(page, DAY, "ALPHA", 0)
    page.publish()
    page.open("start", day=PLAYED_DAY)
    save(w)
    page.publish()
    w.write("B.md", "## Reflection\n\nSolid.\n")
    deck = ["--deck", json.dumps({"signing": SINCE})] if signs else []
    out = w.run_json(
        *("--today", PLAYED_DAY, "close", "--work", w.path, "--at", "2026-11-03T08:40:00Z"),
        *("--reflection", '{"comfort": 4, "grade_changes": []}', *deck),
    )
    page.publish()
    said = out["cards_waiting"]
    assert said["count"] == 1
    if signs:
        assert "Signing view" in out["to_sign"]["line"]
        assert page.json("cards/index.json")["signing"] == SINCE
        assert len(page.json("cards/to_sign.json")["claims"]) == 1
    else:
        assert "nothing for you to do" in said["line"] and "physician" not in said["line"]
        assert "set up signing on my page" in said["line"]


# ---------------------------------------------------------------- one set up before


def test_signing_asked_for_on_the_page_is_no_reason_to_leave_a_learner_without_a_bank(tmp_path):
    st, closed = played(before(tmp_path, claims_signing="page"))
    assert st["config"]["claims_bank"] == "page" and SAID in closed["bank_moved"]


def test_an_existing_learner_is_moved_at_the_close_told_once_and_loses_nothing(tmp_path):
    w = before(tmp_path)
    was = w.read_ledger()
    w.save_round(PLAYED_DAY)
    kept = w.read_json("publish", "data", "state.json")
    assert kept["config"] == was["config"]  # a round begun without claims ends without them
    closed = w.close_round(PLAYED_DAY)
    w.publish()
    st = w.read_ledger()
    assert SAID in closed["bank_moved"] and "claims first off" in closed["bank_moved"]
    changed = {k for k in st["config"] if st["config"][k] != was["config"].get(k)}
    assert changed == {"claims_first", "claims_bank"}
    assert (st["config"]["claims_first"], st["config"]["claims_bank"]) == (True, "page")
    rated = st["profile"].pop("domain_self_ratings")  # the round's own reflection sets these
    assert (
        rated
        and st["profile"].items() <= was["profile"].items()
        and len(st["sessions"]) == len(was["sessions"]) + 1
    )
    _, again = played(w)
    assert "bank_moved" not in again


def test_turn_says_it_word_for_word_in_the_closing_message(tmp_path):
    w = Turns(tmp_path).setup()
    st = w.read_ledger()
    del st["bank_started"]
    w.write_ledger(st)
    said = [x for x in play(w)["close"]["next"]["say"] if SAID in str(x["line"])]
    assert len(said) == 1 and said[0]["as"] == "word for word"


def test_claims_of_a_round_written_from_the_shared_bank_go_into_the_learners_own(tmp_path):
    (tmp_path / "w").mkdir()
    w = Next(tmp_path / "w").setup(config={"claims_first": True})
    st = w.read_ledger()
    st.pop("bank_started", None)
    w.write_ledger(st)
    write_round(w, "ALPHA")
    assert w.finish()[1]["stashed"] is True
    new_session(w)
    save(w)
    st = w.read_json("publish", "data", "state.json")
    assert st["config"]["claims_bank"] == "page" and len(st["claims_out"]) == 1
    doc = w.read_json("publish", "data", "claims", "%s.out.json" % st["claims_out"][0]["id"])
    assert any("ALPHA" in c["statement"] for c in doc["claims"])
    assert SAID in close(w)[0]["bank_moved"]  # told at the close, not in the feedback


@pytest.mark.parametrize(
    "config",
    [
        {"claims_first": True, "claims_bank": "ann/widget-bank"},
        {"claims_first": True, "claims_bank": "ann/widget-bank", "claims_signing": SLUG},
        {"prepare_ahead": False},
    ],
)
def test_the_owner_and_whoever_a_bank_would_not_serve_are_left_as_they_are(tmp_path, config):
    w = before(tmp_path, **config)
    was = w.read_ledger()["config"]
    st, closed = played(w)
    assert st["config"] == was and "bank_moved" not in closed and "bank_started" not in st


OLD_SHARED = "The shared claims bank has ended"
NOT_HELD = (
    "1 card that waited rests on a fact your claims bank does not hold, so it will not come by itself. "
    "It is kept in your record. When a later round writes a card on the same fact, that one comes instead."
)


@pytest.mark.parametrize("how", ["not ahead", "named"])
def test_whoever_is_not_moved_still_hears_once_that_the_shared_bank_ended(tmp_path, how):
    w = before(tmp_path, claims_first=True, claims_inbox=SLUG, prepare_ahead=how == "named")
    w.write_ledger(dict(w.read_ledger(), cards_waiting=[entry("widgetol/clearance")]))
    if how == "named":
        w.open(today=PLAYED_DAY)
        w.run_json("settings", "--work", w.path, "--config", '{"claims_bank": "page"}')
        w.publish()
    _, closed = played(w)
    assert OLD_SHARED in closed["bank_moved"] and SAID not in closed["bank_moved"]
    assert closed["cards_not_held"]["line"] == NOT_HELD and "cards_waiting" not in closed
    _, again = played(w)
    assert not {"bank_moved", "cards_not_held", "cards_waiting"} & set(again)


def test_a_card_is_judged_anew_and_only_by_a_bank_read_whole(tmp_path):
    """Its claim in the bank after all: it waits as before. A bank not read says nothing of it."""
    one, other = entry("widgetol/clearance"), dict(entry("widgetol/colour"), claims=["zz@WID-01a"])
    st = {"config": {"claims_first": True, "claims_bank": "page"}, "cards_waiting": [one, other]}
    day = cme.parse_date(DAY)
    lib = one["claims"][0].partition("@")[0]
    path = tmp_path / "cards_signed.json"
    empty, held = {"claims": []}, {"claims": [dict(wid(lib), standing="checked", readings=[])]}
    for bank, whole, waits in (
        (empty, False, 2),
        (empty, True, 0),
        (held, False, 0),
        (held, True, 1),
        (empty, True, 0),
    ):
        cme.claims_cards_signed(bank, st, str(path), whole=whole)
        cme.settle_unsigned_cards(st, json.loads(path.read_text()), day)
        assert len(cme.cards_to_free(st)) == waits
        assert bool(cme.cards_waiting_at_close(st, "S0009")) == bool(waits)
        assert bool(cme.signing_waits(cme.cards_to_free(st))[0]) == bool(waits)
    said = cme.not_held_at_close(st, "S0009")
    assert said["count"] == 2 and "2 cards that waited" in said["line"]
    assert cme.not_held_at_close(st, "S0009") == said  # a close run again
    assert cme.not_held_at_close(st, "S0010") is None and len(st["cards_waiting"]) == 2


def test_turn_says_the_true_line_word_for_word_and_not_that_the_card_will_come(tmp_path):
    w = Turns(tmp_path).setup(config={"claims_first": True})
    st = w.read_ledger()
    st.pop("bank_started", None)
    st["config"].update(claims_bank=None, claims_inbox=SLUG)
    w.write_ledger(dict(st, cards_waiting=[entry("widgetol/clearance")]))
    said = [str(x["line"]) for x in play(w)["close"]["next"]["say"]]
    assert NOT_HELD in said and any(OLD_SHARED in x for x in said)
    assert not [x for x in said if "nothing for you to do" in x or "set up signing" in x]


def test_one_moved_before_hears_it_after_the_preparation_that_read_the_bank(tmp_path):
    """Moved by the version before this one (no mark): the card's claim is looked for in the bank."""
    w = before(tmp_path, claims_first=True, claims_bank="page")
    w.write_ledger(dict(w.read_ledger(), cards_waiting=[entry("widgetol/clearance")]))
    w.open(today=DAY)
    w.run("--today", DAY, "prepare", "--work", w.path, "--allow-unreflected")
    w.run_json("claims", "--work", w.path)
    w.run_json("claims", "--work", w.path, "--fetched")
    assert w.read_json("next", "cards_signed.json")["not_held"] == {"widgetol/clearance": "S0000"}
    for name, text in sealed_files(w.read_ledger(), w.read_json("next", "plan.json")).items():
        w.write(os.path.join("next", name), text)
    engine_files = w.read_json("work.json")["engine_files"]
    write_round(w, "ALPHA")
    plan = cme.file_digest(
        w.p("next", "claims_plan.json")
    )  # write_round has made a plan's claims of its own
    info = w.read_json("work.json")
    w.write("work.json", dict(info, engine_files=dict(engine_files, **{"claims_plan.json": plan})))
    assert w.finish()[1]["stashed"] is True
    w.publish()
    (held,) = w.read_ledger()["cards_waiting"]
    assert held["not_held"] == DAY
    w.forget_job()
    w.start(PLAYED_DAY)
    save(w)
    closed = close(w)[0]
    assert closed["cards_not_held"]["line"] == NOT_HELD and "cards_waiting" not in closed


@pytest.mark.parametrize("signing", [None, SLUG])
def test_one_who_used_the_shared_bank_is_moved_and_told_what_became_of_it_once(tmp_path, signing):
    """#839: the ledger an engine before this one left, with the inbox set. A separate signing page
    stays as it is."""
    w = before(tmp_path, claims_first=True, claims_inbox=SLUG, claims_signing=signing)
    was = w.read_ledger()
    st, closed = played(w)
    assert (st["config"]["claims_first"], st["config"]["claims_bank"]) == (True, "page")
    assert "claims_inbox" not in st["config"] and st["config"]["claims_signing"] == signing
    assert closed["bank_moved"].count(SAID) == closed["bank_moved"].count(OLD_SHARED) == 1
    assert "shared" not in st["bank_started"]
    assert [s["id"] for s in was["sessions"]] == [s["id"] for s in st["sessions"]][:-1]
    _, again = played(w)
    assert "bank_moved" not in again


def test_a_round_left_ready_from_the_shared_bank_is_played_and_nothing_of_it_is_lost(tmp_path):
    """The page as an older plugin left it: the inbox set, no bank named, a prepared round whose
    readings are of claims the learner's own bank does not hold, and a card that waits."""
    w = Next(tmp_path / "w")
    os.makedirs(w.path)
    w.init(today=DAY, config={"claims_first": True, "claims_bank": None})
    page = Page(tmp_path, w)
    page.open()
    prepare_next(page, DAY, "ALPHA", 0)
    page.publish()
    st = page.json("data/state.json")
    st["config"]["claims_inbox"] = SLUG
    st.pop("bank_started", None)
    st["cards_waiting"] = [entry("widgetol/clearance")]
    (page.folder / "data" / "state.json").write_text(json.dumps(st), encoding="utf-8")
    assert page.open("start", day=PLAYED_DAY)["prepared"]["used"] is True
    save(w)
    page.publish()
    closed = close(w)[0]
    page.publish()
    assert SAID in closed["bank_moved"] and OLD_SHARED in closed["bank_moved"]
    assert closed["cards_not_held"] == {"count": 1, "line": NOT_HELD}
    assert "cards_waiting" not in closed and "to_sign" not in closed
    st = page.json("data/state.json")
    assert [e["card"]["fact"] for e in st["cards_waiting"]] == ["widgetol/clearance"]
    page.open(day="2026-11-04")
    prepare_next(page, "2026-11-04", "BRAVO", 1)
    page.publish()
    assert page.json("data/state.json")["claims_out"] == []
    page.open("start", day=PLAYED_DAY)
    save(w)
    page.publish()
    again = close(w)[0]  # said once
    assert not {"cards_not_held", "cards_waiting", "to_sign", "bank_moved"} & set(again)
    (rows,) = [r for rel, r in page.bank().items() if rel.startswith("claims/")]
    assert len(rows) == 3 and all("ALPHA" in c["statement"] for c in rows)


@pytest.mark.parametrize("era", test_eras.ERAS)
@pytest.mark.parametrize("bank", [None, "ann/widget-bank"])
def test_an_old_eras_ledger_loses_the_inbox_and_nothing_else(era, bank):
    more = {"claims_first": True, "claims_signing": SLUG, "claims_bank": bank}
    old, plain = test_eras.raw(era), test_eras.raw(era)
    old["config"].update(more, claims_inbox=SLUG)
    plain["config"].update(more)
    got, want = cme.make_current(old), cme.make_current(plain)
    if era == "newer":  # a newer engine's ledger is read and never written: left as it is
        assert got["config"].pop("claims_inbox") == SLUG
    elif not bank:
        assert got.pop("bank_started") == {"shared": True}
        want.pop("bank_started", None)
    assert got == want


def test_the_owners_ledger_drops_the_inbox_alone(tmp_path):
    config = {"claims_first": True, "claims_bank": "ann/widget-bank", "claims_signing": SLUG}
    w = before(tmp_path, claims_inbox=SLUG, **config)
    was = w.read_ledger()["config"]
    st, closed = played(w)
    assert "bank_moved" not in closed and "bank_started" not in st
    assert st["config"] == {k: v for k, v in was.items() if k != "claims_inbox"}
    page = w.read_json("store", "data", "page.json")
    assert page["maintainer"]["signing"].endswith(SLUG)


def test_one_with_an_inbox_who_turned_claims_first_off_is_left_so(tmp_path):
    w = before(tmp_path, claims_inbox=SLUG)
    w.write_ledger(dict(w.read_ledger(), claims_secret="ab" * 32))
    st, closed = played(w)
    assert st["config"]["claims_first"] is False and "claims_inbox" not in st["config"]
    assert "bank_moved" not in closed and "bank_started" not in st


def test_one_who_turned_claims_first_off_before_is_not_moved(tmp_path):
    w = before(tmp_path)
    w.write_ledger(dict(w.read_ledger(), claims_secret="ab" * 32))
    st, closed = played(w)
    assert st["config"]["claims_first"] is False and "bank_moved" not in closed


def test_turning_it_off_after_the_move_is_kept_and_on_again_finds_the_same_bank(tmp_path):
    w = before(tmp_path)
    played(w)

    def change(config):
        w.forget_job()
        w.open(today=PLAYED_DAY)
        w.run_json("settings", "--work", w.path, "--config", json.dumps(config))
        w.publish()

    change({"claims_first": False})
    st, closed = played(w)
    assert st["config"]["claims_first"] is False and "bank_moved" not in closed
    assert "bank" not in w.read_json("store", "data", "page.json")
    change({"claims_first": True})
    assert cme.own_bank(w.read_ledger()).kind == "page"


# ---------------------------------------------------------------- what Settings show


def ledger(**config):
    st = cme.make_current(cme.new_state(cme.parse_date(DAY)))
    st["config"].update({"claims_first": True, "claims_bank": "page"}, **config)
    return st


def test_settings_count_the_bank_and_name_no_claim_or_topic():
    st = ledger()
    st["claims_page"] = {"parts": {"0a": {"claims": 700, "bytes": 2000000}, "1b": {"claims": 41}}}
    st["claims_out"] = [{"id": "x", "sum": "s", "parts": ["0a"]}]
    shown = cme.page_doc(st)["bank"]
    assert (shown["claims"], shown["full"], shown["waiting"]) == (741, 10, 1)


def test_a_bank_in_a_repository_is_named_and_not_counted():
    shown = cme.page_doc(ledger(claims_bank="ann/widget-bank"))["bank"]
    assert (shown["repo"], shown["claims"], shown["full"]) == ("ann/widget-bank", None, None)


def test_a_page_says_nothing_of_a_bank_only_with_claims_first_off():
    assert cme.page_doc(ledger(claims_bank=None))["bank"]["repo"] is None  # not chosen: the page
    assert "bank" not in cme.page_doc(ledger(claims_first=False))
