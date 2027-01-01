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
from conftest import BLUEPRINT, SKILL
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


def close_page(w, *more, changes=()):
    w.write("B.md", "## Reflection\n\nSolid.\n")
    return w.run_json(
        *("--today", PLAYED_DAY, "close", "--work", w.path, "--at", "2026-11-03T08:40:00Z"),
        *("--reflection", json.dumps({"comfort": 4, "grade_changes": list(changes)}), *more),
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
    assert "signatures do not count while it is shared" in said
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
        {"claims_first": True, "claims_bank": "ann/widget-bank", "claims_signing": SLUG},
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


def with_a_dose(monkeypatch, tmp_path, twice=True, changes=(), signing=("--signing", SINCE)):
    """A new learner's first round, with a dose on a card, saved and closed."""
    keyed(monkeypatch)
    w, _ = new_learner(tmp_path, *signing)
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
    closed = close_page(w, "--deck", '{"summary": null}', changes=changes)
    page.publish()
    return w, page, saved, closed


def test_a_dose_read_alike_twice_is_used_at_once_and_named_first_for_signing(tmp_path, monkeypatch):
    w, page, _, closed = with_a_dose(monkeypatch, tmp_path)
    st = page.json("data/state.json")
    assert "cards_waiting" not in closed and st.get("cards_waiting") in (None, [])
    (named,) = [x for e in st["cards_unsigned"] for x in e["claims"]]
    assert page.json("cards/index.json")["signing_own"]["use"] is True
    (row,) = page.json("cards/to_sign.json")["use"]
    assert "%s@%s" % (row["id"], row["point"]) == named and (row["cards"], row["answer"]) == (
        1,
        False,
    )
    assert (closed["to_sign"]["in_use"], closed["to_sign"]["waiting"]) == (1, 0)
    line = closed["to_sign"]["line"]
    assert "1 dose" in line and "Signing view" in line and "stop reminding me to sign" in line


def shown(tmp_path, page, day=PLAYED_DAY, db=None):
    import folio

    db = dict({"deck/signing": {"since": SINCE}}, **(db or {}))
    out = folio.run(tmp_path, store=page.folder, db=db, owner=True, hash="signing", today=day)
    return out.seen("signing-root")


def test_reminder_and_view_agree_before_the_card_is_taken_in_and_after_the_next_round(
    tmp_path, monkeypatch
):
    w, page, _, closed = with_a_dose(monkeypatch, tmp_path)
    assert closed["to_sign"]["in_use"] == 1
    seen = shown(tmp_path, page)
    assert USE in seen and "Behind one card. Two helpers read it separately and agreed." in seen
    monkeypatch.undo()
    page.open(day="2026-11-04")
    prepare_next(page, "2026-11-04", "BRAVO", 1)
    page.publish()
    seen = shown(tmp_path, page, "2026-11-04")
    assert "Behind one card. Two helpers" in seen and "An answer rested on it" not in seen


@pytest.mark.parametrize("twice", [True, False])
def test_a_rounds_own_dose_behind_an_answer_is_named_only_when_read_alike_twice(
    tmp_path, monkeypatch, twice
):
    """A key cites the round's own claim by the author's id; the bank and the view know it by another."""
    keyed(monkeypatch)
    w, _ = new_learner(tmp_path, "--signing", SINCE)
    page = Page(tmp_path, w)
    page.open()
    plain = test_own_bank.write_round

    def dosed(nxt, tag, n):
        dose_round(nxt, plain(nxt, tag, n), "widgetol/adults/dose", "5 mg", twice)
        path = os.path.join("next", "sealed_questions.md")
        with open(nxt.p(path), encoding="utf-8") as fh:
            text = fh.read()
        assert "[qc1]" in text
        nxt.write(path, text.replace("[qc1]", "[qc2]"))
        kit = os.path.join("next", "kit_questions.md")  # and no card on it
        with open(nxt.p(kit), encoding="utf-8") as fh:
            nxt.write(kit, fh.read().split("<!-- card:")[0])

    monkeypatch.setattr(test_own_bank, "write_round", dosed)
    prepare_next(page, DAY, "ALPHA", 0)
    page.publish()
    page.open("start", day=PLAYED_DAY)
    save(w)
    page.publish()
    closed = close_page(w, "--deck", '{"summary": null}')
    page.publish()
    rows = page.json("data/state.json")["signing"]["answers"]
    assert any(r["id"].startswith("rnd-") for r in rows)
    assert sum("figure" in r for r in rows) == twice
    if not twice:
        assert "to_sign" not in closed
        assert USE not in shown(tmp_path, page)
        return
    assert closed["to_sign"]["in_use"] == 1
    seen = shown(tmp_path, page)
    assert "An answer rested on it. Two helpers read it separately and agreed." in seen


def test_a_card_that_waits_and_what_is_in_use_share_one_reminder(tmp_path, monkeypatch):
    w, page, _, closed = with_a_dose(monkeypatch, tmp_path, twice=False)
    assert closed["to_sign"]["waiting"] == 1 and "line" not in closed["cards_waiting"]
    assert "rounds do not wait" in closed["to_sign"]["line"]


def state(**more):
    st = cme.make_current(cme.new_state(cme.parse_date(DAY)))
    st["config"].update(claims_first=True, claims_bank="page", claims_signing="page")
    st["deck"] = {"signing": SINCE, "home": "page"}
    st.update(more)
    return st


def used(cid, fact="w/x/y", **more):
    return dict({"fact": fact, "claims": [cid + "@" + POINT], "round": "S0001"}, **more)


def texts(*ids, kind="dose"):
    return {i: {"id": i, "point": POINT, "kind": kind, "statement": "Give 5 mg."} for i in ids}


def answer(cid):
    return {"id": cid, "point": POINT, "figure": True}


def test_in_use_is_what_a_card_or_an_answer_rests_on_and_nobody_signed_or_doubts():
    st = state(
        cards_unsigned=[
            used("a"),
            used("a", "w/x/z"),
            used("b", "w/b/z", signed="2026-11-01"),
            used("c", "w/c/z", doubt="2026-11-01"),
            used("f", "w/f/z"),
            used("g", "w/g/z"),
        ],
        signing={
            "answers": [answer("d"), {"id": "e", "point": POINT}, answer("a"), answer("c")],
            "texts": texts("a", "b", "c", "d", "e", "f"),  # of g nobody kept two readings
        },
    )
    st["deck"]["rewrite"] = [{"fact": "w/f/z", "reason": "flagged"}]  # set aside by the learner
    rows = [(x["id"], x["cards"], x["answer"]) for x in cme.claims_in_use(st)]
    assert rows == [("a", 2, True), ("d", 0, True)]
    st["deck"]["deleted"] = ["w/x/y", "w/x/z"]
    assert [x["id"] for x in cme.claims_in_use(st)] == ["d", "a"]


def test_a_signature_carried_takes_the_dose_off_the_list():
    st = state(signing={"answers": [answer("d")], "texts": texts("d")})
    assert cme.signing_settled(st, ["d"]) and not cme.signing_settled(st, ["d"])
    assert cme.claims_in_use(st) == [] and st["signing"]["answers"] == [{"id": "d", "point": POINT}]
    cme.signing_keep(st, list(texts("d").values()))  # by a round prepared before that
    assert cme.claims_in_use(st) == []
    cme.signing_again(st, ["d"])
    cme.signing_keep(st, list(texts("d").values()))
    assert cme.signing_texts(st)


@pytest.mark.parametrize(
    "now, stays",
    [
        ({}, True),
        ({"standing": "corroborated"}, True),
        ({"standing": "contested"}, False),
        ({"standing": "signed"}, False),
        ({"statement": "Give 9 mg."}, False),
        ({"dispute": {"open": True}}, False),
    ],
)
def test_what_the_bank_doubts_or_changed_is_no_longer_called_in_use(tmp_path, now, stays):
    st = state(signing={"answers": [answer("d")], "texts": texts("d")})
    claim = dict(texts("d")["d"], standing="checked", **now) if "standing" not in now else None
    claim = claim or dict(texts("d")["d"], **now)
    found = cme.in_use_read(str(tmp_path), st, {"claims": [claim]})
    assert found == {"ids": [] if stays else ["d"], "lost": False}


WHEN = " (counted when this round was prepared)"
STOP = "Your rounds do not wait. To stop this reminder, say \u201cstop reminding me to sign\u201d."


@pytest.mark.parametrize(
    "given, says",
    [
        (
            (12, 0),
            "12 doses or thresholds in use have not been signed by a physician"
            + WHEN
            + ". You find them at the "
            "top of your Signing view. ",
        ),
        (
            (1, 2),
            "1 dose or threshold in use has not been signed by a physician"
            + WHEN
            + ". You find it at the top of "
            "your Signing view. 2 cards also wait for a second reading. ",
        ),
        (
            (3, 1, True, False),
            "3 doses, thresholds or other figures in use have not been signed by a physician"
            + WHEN
            + ". You find "
            "them at the top of your Signing view. 1 card also waits for your signature. ",
        ),
        (
            (0, 1, True),
            "1 card waits for your signature"
            + WHEN
            + ". You find it at the top of your Signing view. ",
        ),
    ],
)
def test_the_reminder_in_the_owners_words(given, says):
    assert cme.to_sign_line(*given) == says + STOP


def test_the_reminder_says_doses_only_when_all_are():
    st = state(
        signing={"answers": [answer("d")], "texts": texts("a", "d")}, cards_unsigned=[used("a")]
    )
    assert cme.to_sign_at_close(st)["line"].startswith("2 doses or thresholds in use")
    st["signing"]["answers"].append(answer("r"))
    st["signing"]["texts"].update(texts("r", kind="recommendation"))
    assert cme.to_sign_at_close(st)["line"].startswith("3 doses, thresholds or other figures")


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
        own.update(bank=bank, use=True, waits=True)
        doc = files["cards/to_sign.json"]
        doc["use"] = [c for c in doc["use"] if c["cards"]]
        doc["use"] += [dict(c, cards=0, answer=True) for c in named]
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


def test_a_bank_in_a_repository_shows_all_that_is_in_use_too(tmp_path):
    change = in_use(bank="github")
    out = view(tmp_path, change=change)
    seen = out.seen("signing-root")
    assert order(out)[0] == USE and all(c["locator"] in seen for c in change.named)
    assert "repository" in seen and not [f for f in out["fetched"] if "/bank/" in f]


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
    assert "Check that no condition is missing: who it applies to" in seen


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


# ---------------------------------------------------------------- what the review of #886 found


@pytest.mark.parametrize("standing, aside", [("contested", False), ("checked", True)])
def test_a_dose_in_doubt_or_on_a_card_set_aside_never_stands_as_in_use(tmp_path, standing, aside):
    def change(files, db):
        for k, c in db.items():
            if k.startswith("cards/") and c.get("rests_on"):
                c["suspended"] = "claim_doubt" if aside else False
                for r in c["rests_on"]:
                    r["standing"] = standing

    seen = view(tmp_path, change=change).seen("signing-root")
    top = seen.split("Cards wait for these")[0]
    assert "Behind two cards" not in top and "An answer rested on it" in top


def test_a_dose_on_a_card_that_the_engine_did_not_name_is_not_called_agreed(tmp_path):
    def change(files, db):
        files["cards/to_sign.json"]["use"] = []

    out = view(tmp_path, change=change)
    assert USE not in order(out) and "Behind your cards" in order(out)
    assert "Two helpers" not in out.seen("signing-root")


def test_a_close_run_again_says_the_same(tmp_path):
    from conftest import ROUND

    w = before(tmp_path)
    w.forget_job()
    w.open("--version", "1", today=PLAYED_DAY)
    w.save_round(PLAYED_DAY, dict(ROUND, log_id=w.read_ledger()["next_id"]))
    first, again = w.close_round(PLAYED_DAY), w.close_round(PLAYED_DAY)
    assert first["bank_moved"] == again["bank_moved"] and "signing_setup" in again


def test_signing_refused_before_the_move_stays_refused(tmp_path):
    from conftest import ROUND

    w = before(tmp_path)
    w.forget_job()
    w.open("--version", "1", today=PLAYED_DAY)
    w.run_json("settings", "--work", w.path, "--config", '{"claims_signing": null}')
    w.publish()
    w.forget_job()
    w.open("--version", "2", today=PLAYED_DAY)
    w.save_round(PLAYED_DAY, dict(ROUND, log_id=w.read_ledger()["next_id"]))
    out = w.close_round(PLAYED_DAY)
    w.publish()
    assert SAID in out["bank_moved"] and "Signing view" not in out["bank_moved"]
    assert w.read_ledger()["config"]["claims_signing"] is None


def test_claims_first_turned_on_and_off_again_leaves_a_trace(tmp_path):
    w = before(tmp_path)
    for n, on in enumerate((True, False)):
        w.forget_job()
        w.open("--version", str(n + 1), today=PLAYED_DAY)
        w.run_json("settings", "--work", w.path, "--config", json.dumps({"claims_first": on}))
        w.publish()
    assert "claims_secret" not in w.read_ledger() and not cme.bank_to_move(w.read_ledger())


@pytest.mark.parametrize(
    "since, lost", [(SINCE, False), ("2026-12-01T00:00:00Z", True), (None, True)]
)
def test_a_page_set_up_at_another_time_than_the_ledger_says_is_set_up_again(tmp_path, since, lost):
    st = state()
    path = cme.claims_signed_file(str(tmp_path))
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"deck": {"since": since}}, fh)
    assert cme.in_use_read(str(tmp_path), st, {"claims": []})["lost"] is lost
    assert not cme.signing_lacks(st)
    if lost:
        cme.signing_lost(st)
        assert cme.signing_lacks(st) and st["deck"]["signing_was"] == SINCE


def test_a_bank_nothing_would_be_added_to_is_not_given_nor_told_of(tmp_path):
    w, out = new_learner(tmp_path, config={"prepare_ahead": False, "mcqs": 3})
    assert "claims_bank" not in out and "signing" not in out
    st = w.read_ledger()
    assert not cme.bank_to_move(st)
    st["config"]["prepare_ahead"] = True  # turned on later: the next close gives it and says so
    assert cme.bank_move_learner(st) and cme.signing_start(st, "page")
    assert SAID in cme.bank_moved_say(st)


def test_a_bank_dose_read_once_is_not_named_though_a_key_cites_it(tmp_path):
    ids = {"a": True, "b": False, "c": True, "s": True}  # what each may do: a key, or not
    claims = {i: wid(i, kind="dose", statement="Give 5 mg.") for i in "abs"}
    claims["c"] = wid("c")  # no figure: nothing to sign
    bank = dict(claims, s=dict(claims["s"], standing="signed"))
    with open(os.path.join(str(tmp_path), "sealed_questions.md"), "w", encoding="utf-8") as fh:
        fh.write("<!-- key: Q1 -->\n\nGive it [a, b, c, s].\n")
    waits = {i: ("%s@%s" % (i, POINT), False, False) for i in ids}
    uses = {i: {"key": k} for i, k in ids.items()}
    rows = cme.keyed_figures(str(tmp_path), "sealed_questions.md", claims, uses, waits, bank)
    assert [r["id"] for r in rows] == ["a"]


def test_the_banks_message_and_the_websites_offer_never_come_at_one_close(tmp_path):
    from conftest import ROUND

    w, said = before(tmp_path), []
    for n in range(3):
        w.forget_job()
        w.open("--version", str(n + 1), today=PLAYED_DAY)
        w.save_round(PLAYED_DAY, dict(ROUND, log_id=w.read_ledger()["next_id"]))
        first, again = w.close_round(PLAYED_DAY), w.close_round(PLAYED_DAY)
        w.publish()
        told = [k for k in ("bank_moved", "websites_offer") if k in first]
        assert told == [k for k in ("bank_moved", "websites_offer") if k in again]
        said.append(told)
    assert said == [["bank_moved"], ["websites_offer"], []]


def many(n=41):
    """A ledger with a dose in use in each of `n` sub-topics."""
    ids = ["rnd-%016x" % i for i in range(1, n + 1)]
    points = {c: "CARD-%02da#1" % (i + 1) for i, c in enumerate(ids)}
    return ids, state(
        cards_unsigned=[
            dict(used(c, "w/%s/x" % c, plain=True), claims=["%s@%s" % (c, points[c])]) for c in ids
        ],
        signing={"texts": {c: dict(texts(c)[c], point=points[c], url="u") for c in ids}},
    )


@pytest.mark.parametrize("bank", ["page", "ann/widget-bank"])
@pytest.mark.parametrize("how", ["disputed", "readings"])
def test_a_dose_put_in_doubt_leaves_the_list_at_once_whatever_is_read_later(bank, how):
    ids, st = many()
    st["config"]["claims_bank"] = bank
    bad = ids[30]
    line = {"claim": bad, "point": "CARD-31a#1", "date": "2026-11-03"}
    line.update({"verdict": "disagree", "says": "7 mg."} if how == "readings" else {"why": "won"})
    other = {"claim": ids[3], "point": "CARD-04a#1", "date": "2026-11-03", "verdict": "agree"}
    doc = {"id": "x", "created": "2026-11-03T08:00:00Z", "round": None, "engine": "8.16.0"}
    doc["readings"] = [other]
    doc[how] = doc.get(how, []) + [line]
    assert len(cme.claims_in_use(st)) == 41 > len(cme.waiting_subtopics(st))
    cme.bank_leave(st, doc)
    left = [c["id"] for c in cme.claims_in_use(st)]
    assert bad not in left and len(left) == 40


def test_a_dispute_the_bank_lists_and_a_part_only_merged_settle_too(tmp_path):
    ids, st = many()
    folder = os.path.join(str(tmp_path), "claims_bank", "candidates")
    os.makedirs(folder)
    path = os.path.join(str(tmp_path), "claims_bank", *cme.BANK_DISPUTED.split("/"))
    entry = {
        "claim": ids[20],
        "point": "CARD-21a#1",
        "outcome": "learner_right",
        "date": "2026-11-03",
    }
    entry["round"] = "0" * 16
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    if not cme.disputes_before(json.dumps(entry)):
        pytest.fail(str(cme.claim_disputed_problems(entry)))
    got = cme.in_use_read(str(tmp_path), st, {"claims": []}, [ids[9]])
    assert set(got["ids"]) == {ids[9], ids[20]}


def test_entries_of_an_earlier_set_up_stop_the_asking_and_are_told_of(tmp_path):
    w, _ = new_learner(tmp_path)
    page = Page(tmp_path, w)
    page.open(day=PLAYED_DAY)
    out = w.run_json("settings", "--work", w.path, "--signing", "entries")
    assert out["signing"]["on"] is False
    assert "delete my old signatures and set up signing" in out["signing"]["say"]
    page.publish()
    assert page.json("data/page.json")["bank"]["signing_old"] is True
    page.open(day=PLAYED_DAY)
    w.save_round(PLAYED_DAY)
    assert "signing_setup" not in w.close_round(PLAYED_DAY)
    page.publish()
    page.open(day=PLAYED_DAY)
    out = w.run_json("settings", "--work", w.path, "--signing", SINCE)
    assert out["signing"] == {"on": True}
    page.publish()
    assert page.json("data/page.json")["bank"]["signing_old"] is False


@pytest.mark.parametrize("old", [True, False])
def test_a_close_that_sends_the_deck_asks_for_no_set_up_while_old_entries_stand_there(
    tmp_path, monkeypatch, old
):
    """#905: only the learner's word goes on from there, so neither line of the close may ask."""
    if old:
        plain = Page.__init__

        def with_old_entries(self, folder, w):
            plain(self, folder, w)
            self.open(day=DAY)
            w.run_json("settings", "--work", w.path, "--signing", "entries")
            self.publish()

        monkeypatch.setattr(Page, "__init__", with_old_entries)
    _, page, _, closed = with_a_dose(monkeypatch, tmp_path, signing=())
    assert page.json("data/state.json")["deck"]["sessions"] == ["S0001"]  # the deck is there
    assert ("signing" in closed["deck"]) is ("signing_setup" in closed) is (not old)
    assert "signing" not in page.json("cards/index.json")


def test_before_old_signatures_are_deleted_a_copy_is_offered_and_what_the_bank_took_is_told():
    path = os.path.join(SKILL, "references", "signing_setup.md")
    with open(path, encoding="utf-8") as fh:
        text = " ".join(fh.read().split())
    asked = text.index('When they say "delete my old signatures and set up signing"')
    told = text[asked : text.index("After their yes delete every document", asked)]
    assert "what their bank has taken stays signed" in told
    assert "cannot be brought back" in told and "offer to save a copy first" in told


def test_the_view_says_why_signing_is_off_when_old_entries_stand_there(tmp_path):
    def old(files, db):
        files["cards/index.json"].pop("signing")
        files["data/page.json"]["bank"]["signing_old"] = True

    seen = view(tmp_path, change=old).seen("signing-root")
    assert "earlier set-up" in seen and "by itself" not in seen


def test_a_dispute_won_on_the_rounds_own_dose_takes_it_out_of_use_at_that_close(
    tmp_path, monkeypatch
):
    won = {
        "item": 1,
        "from": 3,
        "to": 4,
        "why": "widgets",
        "claim": "qc2",
        "outcome": "learner_right",
        "fault": "claim",
    }
    _, page, _, closed = with_a_dose(monkeypatch, tmp_path, changes=[won])
    assert "to_sign" not in closed
    assert USE not in shown(tmp_path, page)
