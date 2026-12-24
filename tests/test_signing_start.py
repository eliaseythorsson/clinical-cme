# SPDX-License-Identifier: MIT
"""The owner's decision of 2026-12-24 (#842, ADR 0044): every learner with a page has the Signing view
from the start. Setup turns it on, one moved to a bank of their own gets it with the bank, a page that
could not be set up is tried again and stops nothing, and a dose or threshold in use that no physician
has signed stands first in the view. A folder has no page, so nothing to sign on.

The real commands run, on made-up claims (widgets); only what is printed and written is read."""

import json
import os

import pytest

import test_own_bank
from conftest import BLUEPRINT
from examples import cme
from test_bank_start import SAID, before
from test_claims_submit import PLAYED_DAY, save
from test_deck_signing import SINCE
from test_finish_prepare import DAY, Next
from test_own_bank import Page, prepare_next, wid
from test_signing_page import YES, dose_round, entries, keyed, view

POINT = wid("x")["point"]


def new_learner(tmp_path, *more, config=None, page=True):
    """Setup as onboarding.md and store.md section 5 run it, the page first."""
    w = Next(tmp_path / "w")
    os.makedirs(w.path, exist_ok=True)
    if page:
        w.run_json("init", "--work", w.path, "--page-first", "--blueprint", BLUEPRINT)
    out = w.run_json(
        *("--today", DAY, "init", "--work", w.path, "--blueprint", BLUEPRINT, *more),
        *("--config", json.dumps(config or {"mcqs": 3, "focused": 0, "case": True})),
    )
    w.publish()
    return w, out


def close_page(w, *more):
    w.write("B.md", "## Reflection\n\nSolid.\n")
    return w.run_json(
        *("--today", PLAYED_DAY, "close", "--work", w.path, "--at", "2026-11-03T08:40:00Z"),
        *("--reflection", '{"comfort": 4, "grade_changes": []}', *more),
    )


# ---------------------------------------------------------------- setup


def test_setup_turns_signing_on_before_there_is_a_card(tmp_path):
    w, out = new_learner(tmp_path, "--signing", SINCE)
    assert out["signing"] == {"on": True}
    st = w.read_ledger()
    assert st["config"]["claims_signing"] == "page" and st["deck"]["signing"] == SINCE
    index = w.read_json("store", "cards", "index.json")
    assert index["signing"] == SINCE and index["sessions"] == []
    assert index["signing_own"]["bank"] == "page"
    shown = w.read_json("store", "data", "page.json")
    assert shown["signing_view"] is True and shown["deck"] is None  # no card is spoken of
    assert (shown["bank"]["signing"], shown["bank"]["signing_on"]) == ("page", True)


def test_a_refused_step_stops_nothing_and_is_tried_again_after_a_round(tmp_path):
    w, out = new_learner(tmp_path)
    assert out["signing"]["on"] is False and "not on yet" in out["signing"]["say"]
    st = w.read_ledger()
    assert st["config"]["claims_signing"] == "page" and out["claims_bank"]["place"] == "page"
    assert w.read_json("store", "data", "page.json")["bank"]["signing_on"] is False
    page = Page(tmp_path, w)
    page.open()
    prepare_next(page, DAY, "ALPHA", 0)
    page.publish()
    page.open("start", day=PLAYED_DAY)
    save(w)
    page.publish()
    closed = close_page(w)
    assert "signing_setup.md" in closed["signing_setup"] and "to_sign" not in closed
    # refused again: one line, no oftener than a reminder; setup said it the day before
    for day, says in ((PLAYED_DAY, False), ("2026-11-20", True), ("2026-11-21", False)):
        got = w.run_json("--today", day, "settings", "--work", w.path, "--signing", "refused")
        assert got["signing"]["on"] is False and ("say" in got["signing"]) == says
    # taken: the view opens at once, with no round and no card in between
    got = w.run_json("--today", PLAYED_DAY, "settings", "--work", w.path, "--signing", SINCE)
    assert got["signing"] == {"on": True} and got["prepared"]["kept"]
    page.publish()
    assert page.json("cards/index.json")["signing"] == SINCE
    assert page.json("data/page.json")["bank"]["signing_on"] is True


def test_a_learner_with_a_folder_has_a_bank_and_no_signing(tmp_path):
    w, out = new_learner(tmp_path, page=False)
    assert out["claims_bank"]["place"] == "page" and out["signing"] == {"on": False, "folder": True}
    assert w.read_ledger()["config"]["claims_signing"] is None
    assert w.read_json("store", "data", "page.json")["bank"]["can_sign"] is False
    w.forget_job()
    w.open(today=DAY)
    no = w.run("settings", "--work", w.path, "--config", '{"claims_signing": "page"}', ok=False)
    assert "folder" in no.stdout + no.stderr


@pytest.mark.parametrize("config", [{"claims_first": False}, {"claims_signing": None}])
def test_one_who_says_no_at_setup_is_left_so(tmp_path, config):
    w, out = new_learner(tmp_path, config=dict(config, mcqs=3))
    assert w.read_ledger()["config"]["claims_signing"] is None and "say" not in (
        out.get("signing") or {}
    )


@pytest.mark.parametrize("bad", ["yesterday", "2026-11-01"])
def test_a_time_out_of_form_is_refused(tmp_path, bad):
    w = Next(tmp_path / "w")
    os.makedirs(w.path)
    w.run_json("init", "--work", w.path, "--page-first", "--blueprint", BLUEPRINT)
    r = w.run(
        "init", "--work", w.path, "--blueprint", BLUEPRINT, "--config", "{}", "--signing", bad,
        ok=False,
    )  # fmt: skip
    assert "deck/signing" in r.stdout + r.stderr


# ---------------------------------------------------------------- one set up before


def moved(tmp_path, page=True, change=None, **config):
    w = before(tmp_path, **config)
    if change:
        w.write_ledger(change(w.read_ledger()))
    more = ("--version", "1") if page else ()
    w.forget_job()
    w.open(*more, today=PLAYED_DAY)
    from conftest import ROUND

    w.save_round(PLAYED_DAY, dict(ROUND, log_id=w.read_ledger()["next_id"]))
    out = w.close_round(PLAYED_DAY)
    w.publish()
    return w, out


def test_the_move_turns_signing_on_and_says_so_once(tmp_path):
    w, out = moved(tmp_path)
    said = out["bank_moved"]
    assert SAID in said and "Signing view" in said and "turn signing off" in said
    st = w.read_ledger()
    assert st["config"]["claims_signing"] == "page" and "signing_setup" in out


def test_the_move_of_a_learner_with_a_folder_says_that_there_is_nothing_to_sign_on(tmp_path):
    w, out = moved(tmp_path, page=False)
    said = out["bank_moved"]
    assert SAID in said and "folder" in said and "set up signing" not in said
    assert w.read_ledger()["config"]["claims_signing"] is None and "signing_setup" not in out


def test_cards_on_a_deck_page_of_its_own_come_first_and_signing_after_them(tmp_path):
    def own(st):
        return dict(st, deck={"url": "https://claude.ai/artifact/x", "home": "own", "sessions": []})

    w, out = moved(tmp_path, change=own)
    assert SAID in out["bank_moved"] and "Signing view" not in out["bank_moved"]
    assert w.read_ledger()["config"]["claims_signing"] is None
    st = w.read_ledger()
    st["deck"].update(home="page", url=None)
    assert cme.signing_start(st, "page") and st["config"]["claims_signing"] == "page"
    assert "Signing view" in cme.bank_moved_say(st, "page")
    assert cme.bank_moved_say(st, "page") is None


SLUG = "0b4e1a2c-1111-2222-3333-444455556666"


@pytest.mark.parametrize(
    "config",
    [
        {"claims_first": True, "claims_inbox": SLUG, "claims_signing": SLUG},
        {"claims_first": True, "claims_signing": SLUG},
        {"claims_first": True, "claims_inbox": SLUG},
        {"claims_first": True, "claims_bank": "ann/widget-bank"},
    ],
)
def test_the_owner_and_whoever_is_not_moved_get_no_signing_either(tmp_path, config):
    w, out = moved(tmp_path, **config)
    st = w.read_ledger()
    assert st["config"]["claims_signing"] == config.get("claims_signing")
    assert "bank_moved" not in out and "signing_setup" not in out


def test_signing_turned_off_stays_off_and_comes_back_on_a_word(tmp_path):
    w, _ = new_learner(tmp_path, "--signing", SINCE)
    page = Page(tmp_path, w)

    def change(config):
        page.open(day=PLAYED_DAY)
        out = w.run_json("settings", "--work", w.path, "--config", json.dumps(config))
        page.publish()
        return out

    change({"claims_signing": None})
    assert "signing" not in page.json("cards/index.json")  # no button on a card either
    assert "signing_view" not in page.json("data/page.json")
    change({"claims_first": False})
    change({"claims_first": True})
    assert page.json("data/state.json")["config"]["claims_signing"] is None
    page.open(day=PLAYED_DAY)
    save_and_close = w.save_round(PLAYED_DAY), w.close_round(PLAYED_DAY)
    page.publish()
    assert "signing_setup" not in save_and_close[1]
    assert page.json("data/state.json")["config"]["claims_signing"] is None
    out = change({"claims_signing": "page"})
    assert out["signing"] == {"on": True} and page.json("cards/index.json")["signing"] == SINCE


# ---------------------------------------------------------------- what is in use and unsigned


def with_a_dose(monkeypatch, tmp_path, twice=True):
    """A new learner's first round, with a dose on a card, saved and closed."""
    keyed(monkeypatch)
    w, _ = new_learner(tmp_path, "--signing", SINCE)
    page = Page(tmp_path, w)
    page.open()
    plain = test_own_bank.write_round

    def dosed(nxt, tag, n):
        dose_round(nxt, plain(nxt, tag, n), "widgetol/adults/dose", "5 mg", twice)

    monkeypatch.setattr(test_own_bank, "write_round", dosed)
    prepare_next(page, DAY, "ALPHA", 0)
    page.publish()
    page.open("start", day=PLAYED_DAY)
    _, saved = save(w)
    page.publish()
    closed = close_page(w, "--deck", '{"summary": null}')
    page.publish()
    return w, page, saved, closed


def test_a_dose_read_alike_twice_is_used_at_once_and_named_first_for_signing(tmp_path, monkeypatch):
    w, page, _, closed = with_a_dose(monkeypatch, tmp_path)
    st = page.json("data/state.json")
    assert "cards_waiting" not in closed and st.get("cards_waiting") in (None, [])
    (named,) = [x for e in st["cards_unsigned"] for x in e["claims"]]
    index = page.json("cards/index.json")
    assert index["signing_own"]["use"] == [dict(zip(("id", "point"), named.split("@")))]
    assert (closed["to_sign"]["in_use"], closed["to_sign"]["waiting"]) == (1, 0)
    line = closed["to_sign"]["line"]
    assert "1 dose" in line and "Signing view" in line and "stop reminding me to sign" in line


def test_a_card_that_waits_and_what_is_in_use_share_one_reminder(tmp_path, monkeypatch):
    w, page, _, closed = with_a_dose(monkeypatch, tmp_path, twice=False)
    assert closed["to_sign"]["waiting"] == 1 and "line" not in closed["cards_waiting"]
    assert "do not wait" in closed["to_sign"]["line"]


def state(**more):
    st = cme.make_current(cme.new_state(cme.parse_date(DAY)))
    st["config"].update(claims_first=True, claims_bank="page", claims_signing="page")
    st["deck"] = {"signing": SINCE, "home": "page"}
    st.update(more)
    return st


def used(cid, fact="w/x/y", **more):
    return dict({"fact": fact, "claims": [cid + "@" + POINT], "round": "S0001"}, **more)


def test_in_use_is_what_a_card_or_an_answer_rests_on_and_nobody_signed_or_doubts():
    st = state(
        cards_unsigned=[
            used("a"),
            used("a", "w/x/z"),
            used("b", "w/b/z", signed="2026-11-01"),
            used("c", "w/c/z", doubt="2026-11-01"),
        ],
        signing={
            "answers": [
                {"id": "d", "point": POINT, "figure": True},
                {"id": "e", "point": POINT},
                {"id": "a", "point": POINT, "figure": True},
            ]
        },
    )
    assert [x["id"] for x in cme.claims_in_use(st)] == ["a", "d"]
    st["deck"]["deleted"] = ["w/x/y", "w/x/z"]
    assert [x["id"] for x in cme.claims_in_use(st)] == ["d", "a"]


@pytest.mark.parametrize("bank", ["page", "ann/widget-bank"])
def test_a_figure_that_decided_an_answer_is_noted_whatever_its_kind(tmp_path, bank):
    """A cut-off in a recommendation needs a signature as a dose does (#513)."""
    limit = wid("r", kind="recommendation", statement="Stop widgetol above 90 mmHg.")
    parts = {
        "sealed_questions.md": {
            "claims": [limit, wid("s"), wid("t", kind="dose", statement="Give 5 mg.")],
            "readings": [],
            "held": {"h": POINT, "k": POINT},
            "figures": ["h"],
        }
    }
    assert cme.claims_with_figures(parts) == {"r", "t", "h"}


def test_a_signature_carried_takes_the_dose_off_the_list():
    st = state(signing={"answers": [{"id": "d", "point": POINT, "figure": True}]})
    cme.signing_settled(st, [{"claim": "d", "action": "sign"}])
    assert cme.claims_in_use(st) == [] and st["signing"]["answers"] == [{"id": "d", "point": POINT}]


@pytest.mark.parametrize(
    "n, waits, only", [(1, 0, False), (12, 2, False), (0, 1, False), (0, 2, True)]
)
def test_the_reminder_fits_what_there_is(n, waits, only):
    line = cme.to_sign_line(n, waits, only)
    assert ("in use" in line) == bool(n) and ("wait" in line)
    assert ("only signed doses" in line) == only
    assert "must" not in line and "stop reminding me to sign" in line


def test_a_learner_without_signing_is_told_of_it_only_where_there_is_a_page(tmp_path):
    from test_cards_waiting import entry

    st = state(cards_waiting=[entry("w/x/y")])
    st["config"]["claims_signing"] = None
    assert "set up signing" in cme.cards_waiting_at_close(st, "S0002", "page")["line"]
    assert "sign" not in cme.cards_waiting_at_close(st, "S0002", "folder")["line"]
    st["config"]["signed_only"] = True
    line = cme.cards_waiting_at_close(st, "S0002", "folder")["line"]
    assert "folder" in line and "set up signing" not in line


# ---------------------------------------------------------------- the view

USE = "Doses and thresholds in use, not signed"


def in_use(bank="page"):
    """The sample's bank with three claims in use that no card holds: 40 a dose, 41, and 46, a
    recommendation the engine says holds a figure; and one card that waits."""

    def change(files, db):
        own = files["cards/index.json"]["signing_own"]
        claims = {}
        for rel, doc in files.items():
            if rel.startswith("data/bank/") and "files" in doc:
                for text in doc["files"].values():
                    for line in text.splitlines():
                        c = json.loads(line)
                        claims[c["id"]] = c
        named = [claims["rnd-%016x" % n] for n in (40, 41, 46)]
        own.update(bank=bank, use=[{k: c[k] for k in ("id", "point")} for c in named], waits=True)
        files["cards/to_sign.json"] = {
            "schema": 1, "claims": [dict(claims["rnd-%016x" % 60], cards=1)],
        }  # fmt: skip
        change.named = named

    return change


def order(out):
    """The groups with the claims under each, as they stand."""
    html = out.html("signing-root")
    return [s.split("</h2>")[0].split(">")[-1] for s in html.split('<h2 class="h2">')[1:]]


def test_what_is_in_use_and_unsigned_stands_first_then_the_cards_that_wait(tmp_path):
    change = in_use()
    out = view(tmp_path, ["sg-more"], change=change)
    seen = out.seen("signing-root")
    assert order(out)[:3] == [USE, "Cards wait for these", "Behind your cards"]
    top = seen.split("Cards wait for these")[0]
    assert all(c["locator"] in top for c in change.named)  # the recommendation's figure too
    assert "Dose." in top or "Threshold." in top
    assert "Behind an answer" not in top


def test_a_bank_in_a_repository_has_the_doses_on_cards_first_and_says_where_the_rest_are(tmp_path):
    change = in_use(bank="github")
    out = view(tmp_path, change=change)
    seen = out.seen("signing-root")
    assert order(out)[0] == USE and change.named[0]["locator"] not in seen
    assert "repository" in seen


def test_the_owners_view_keeps_its_order(tmp_path):
    def his(files, db):
        del files["cards/index.json"]["signing_own"]

    assert order(view(tmp_path, change=his)) == ["Behind your cards"]


def test_a_dose_signed_in_the_view_does_not_come_back(tmp_path):
    change = in_use()
    first = view(tmp_path, ["sg-sign-0", *YES], change=change)
    (s,) = entries(first)

    def again(files, db):
        change(files, db)
        db["signatures/" + s["id"]] = s

    seen = view(tmp_path, change=again).seen("signing-root")
    assert s["seen"]["locator"] not in seen.split("Cards wait for these")[0]


def test_the_view_says_whose_it_is_to_sign_and_that_rounds_go_on(tmp_path):
    seen = view(tmp_path).seen("signing-root")
    assert "your responsibility" in seen and "never wait" in seen


def test_a_view_not_set_up_yet_says_that_it_comes_by_itself(tmp_path):
    def off(files, db):
        files["cards/index.json"].pop("signing")

    assert "by itself" in view(tmp_path, change=off).seen("signing-root")


def test_through_turn_the_page_is_set_up_after_the_close_and_before_the_next_round(tmp_path):
    from test_turn import Turns, files, play

    w = Turns(tmp_path).setup()
    st = w.read_ledger()
    del st["bank_started"]
    w.write_ledger(st)
    o = play(w)
    shut = o["close"]["next"]
    assert "signing_setup.md" in files(shut) and shut["then"] == "turn --sent"
    assert any("Signing view" in str(x["line"]) for x in shut["say"])
    out = w.run_json("--today", DAY, "settings", "--work", w.path, "--signing", SINCE)
    assert out["signing"] == {"on": True}
    assert "cards/index.json" in [f["as"] for f in out["files"]]
    assert "data/sessions/S0001.json" in [f["as"] for f in out["files"]]  # the close's go with it
    assert w.turn("--prepare")["ok"] is True
