"""Issue #113: the extras, each one switch, decided by the usage preset unless the learner set it
(ADR 0015). Flashcards (Full caps 3/6/10, Economy 2/3/5), podcast picks (`listening`: Full on,
Economy off), Under the hood and basis questions (on in both). Changeable in a chat (`settings`)
and on the page (cme/prefs `extras`, applied once against config.extras_set_at). Flashcards off:
the plan's caps are 0, the author writes no cards and the lint asks for none, `save` releases
none (a round prepared with cards keeps them sealed), and nothing of the deck is touched."""

import copy
import json
import os

import pytest

import examples
from conftest import SKILL
from examples import cme
from test_basis_questions import CHANCE_SKIPPED, with_sessions
from test_basis_questions import DAY as BASIS_DAY
from test_basis_questions import MIX as BASIS_MIX
from test_cards import C_CARDS, Q_CARDS, closed, kit_c, kit_q, problems, with_cards
from test_work_folder import rnd  # noqa: F401  (the fixture)

LATER = "2099-01-02T21:40:12.512Z"
EARLIER = "2020-01-02T21:40:12.512Z"
ON = {"flashcards": True, "listening": True, "under_the_hood": True, "basis_questions": True}


def ledger(**config):
    st = cme.new_state(cme.parse_date("2026-11-01"))
    st["config"].update(config)
    return cme.make_current(st)


def switches(st):
    return {k: v for k, v in cme.extras_status(st).items() if k in cme.EXTRAS}


# ---------------------------------------------------------------- the presets


def test_the_presets_follow_the_issues_table():
    full = ledger()
    assert switches(full) == ON and cme.cards_per_round(full) == 40
    eco = ledger(usage="economy")
    # Economy keeps the podcast picks since 8.5.1: they cost no search (issue #238)
    assert switches(eco) == ON and cme.cards_per_round(eco) == 20
    # in USAGE_PRESETS, and among the settings the learner can make their own
    assert {
        k: cme.USAGE_PRESETS["economy"][k]
        for k in ("flashcards", "under_the_hood", "basis_questions", "cards_per_round")
    } == {
        "flashcards": True,
        "under_the_hood": True,
        "basis_questions": True,
        "cards_per_round": 20,
    }
    assert set(cme.EXTRAS) | {"cards_per_round"} <= set(cme.PRESET_KEYS)
    assert cme.extras_status(eco)["card_caps"] == cme.card_caps(eco)
    assert cme.extras_status(eco)["cards_per_round"] == 20


def test_cards_per_round_is_the_learners_own_and_off_means_none():
    # issue #203: set by the learner it is kept whatever the usage; flashcards off still means 0
    st = ledger(usage="economy", cards_per_round=60, set_by_learner=["cards_per_round"])
    assert cme.cards_per_round(st) == 60
    st["config"]["usage"] = "full"
    assert cme.cards_per_round(st) == 60
    st["config"].update(flashcards=False, set_by_learner=["cards_per_round", "flashcards"])
    assert cme.cards_per_round(st) == 0 and cme.caps_off(cme.card_caps(st))
    assert cme.cards_per_round_setting(st) == 60  # what the page shows, whatever the switch


@pytest.mark.parametrize("value", [0, 101, 2.5, True, "40", None])
def test_cards_per_round_out_of_range_is_refused(value):
    with pytest.raises(cme.CmeError):
        cme.check_setting_changes({"cards_per_round": value})


def test_cards_per_round_from_the_page_is_applied_once():
    st = ledger()
    doc = {"extras": {"cards_per_round": 60, "updated": LATER}}
    assert cme.apply_prefs(st, doc) == {"cards_per_round": 60}
    assert cme.cards_per_round(st) == 60 and "cards_per_round" in st["config"]["set_by_learner"]
    assert cme.apply_prefs(st, doc) == {}  # applied before
    warnings = []
    bad = {"extras": {"cards_per_round": 500, "updated": "2099-01-01T00:00:00Z"}}
    assert cme.apply_prefs(st, bad, warnings) == {} and cme.cards_per_round(st) == 60
    assert "cards_per_round: 1 to 100" in warnings[0]


def test_a_ledger_from_before_has_them_on_as_its_preset_does():
    old = examples.load_ledger("mid_curriculum", raw=True)
    assert not set(cme.EXTRAS) - {"listening"} & set(old["config"])
    st = cme.make_current(copy.deepcopy(old))
    assert switches(st) == ON and st["config"]["extras_set_at"] is None
    assert not {"flashcards", "under_the_hood", "basis_questions"} & set(
        st["config"]["set_by_learner"]
    )
    # a ledger from before the presets with an extra off: the learner's own, kept in Economy
    pre = copy.deepcopy(old)
    pre["config"].pop("set_by_learner", None)
    pre["config"]["flashcards"] = False
    st = cme.make_current(pre)
    assert "flashcards" in st["config"]["set_by_learner"]
    st["config"]["usage"] = "economy"
    assert cme.flashcards_on(st) is False and cme.card_caps(st) == {
        "mcq": 0,
        "focused": 0,
        "case": 0,
    }


def test_the_learners_own_setting_wins_and_can_be_handed_back():
    st = ledger(
        usage="economy",
        listening=False,
        flashcards=False,
        set_by_learner=["listening", "flashcards"],
    )
    assert switches(st) == dict(ON, flashcards=False, listening=False)
    assert cme.usage_status(st)["kept"] == ["flashcards"]  # no preset decides the podcast picks
    cme.note_set_by_learner(st["config"], {"set_by_learner": []})
    # the flashcards are the preset's again; the podcast picks stay as stored (no preset's)
    assert switches(st) == dict(ON, listening=False) and cme.usage_status(st)["kept"] == []
    st["config"]["usage"] = "full"
    # the stored values, Full deciding nothing
    assert switches(st) == dict(ON, flashcards=False, listening=False)


@pytest.mark.parametrize(
    "change", [{"flashcards": None}, {"under_the_hood": "no"}, {"basis_questions": 0}]
)
def test_a_switch_that_is_not_true_or_false_is_refused(change):
    with pytest.raises(cme.CmeError):
        cme.check_setting_changes(change)


def test_a_null_reads_as_on():
    st = cme.new_state(cme.parse_date("2026-11-01"))
    for k in cme.EXTRAS:
        st["config"][k] = None
    assert switches(cme.make_current(st)) == ON


# ---------------------------------------------------------------- what the plan tells the author


def test_flashcards_off_gives_the_author_caps_of_zero():
    st = examples.load_ledger("mid_curriculum")
    today = examples.today_of("mid_curriculum")
    on = cme.plan_round(copy.deepcopy(st), examples.plan_options(), today)
    st["config"].update(
        flashcards=False, set_by_learner=st["config"]["set_by_learner"] + ["flashcards"]
    )
    off = cme.plan_round(copy.deepcopy(st), examples.plan_options(), today)
    assert not cme.caps_off(on["card_caps"])
    assert (on["cards_per_round"], off["cards_per_round"]) == (40, 0)
    assert off["card_caps"] == {"mcq": 0, "focused": 0, "case": 0}
    budget = ("card_caps", "cards_per_round")
    assert {k: v for k, v in off.items() if k not in budget} == {
        k: v for k, v in on.items() if k not in budget
    }
    st["config"].update(flashcards=True, usage="economy")
    eco = cme.plan_round(st, examples.plan_options(), today)
    assert eco["cards_per_round"] == 20 and eco["card_caps"] == cme.card_caps(st)


def basis_ledger(**config):
    st = examples.load_ledger("fresh")
    st["config"].update(BASIS_MIX, **config)
    st["config"]["set_by_learner"] = list(st["config"]["set_by_learner"]) + list(config)
    return st


def test_under_the_hood_off_plans_no_note():
    st = basis_ledger(under_the_hood=False)
    seeds = range(40)
    plans = [cme.plan_round(copy.deepcopy(st), {"seed": s}, BASIS_DAY) for s in seeds]
    assert all(p["under_the_hood"] is False for p in plans)
    on = [cme.plan_round(copy.deepcopy(basis_ledger()), {"seed": s}, BASIS_DAY) for s in seeds]
    assert any(p["under_the_hood"] is True for p in on)
    # a basis question drawn with the notes off: no note even if the author skips it
    drawn = next(p for p in plans if p["basis_question"])
    assert drawn["basis_question"]["note_if_skipped"] is False
    assert "even if you skip" in drawn["basis_question"]["how"]
    skip = "## Basis question\n- none: no item turns on a mechanism\n"
    assert cme.under_the_hood_expected(drawn, skip) is False
    with_notes = next(p for p in on if p["basis_question"])
    assert "note_if_skipped" not in with_notes["basis_question"]
    assert cme.under_the_hood_expected(with_notes, skip) is True


def test_basis_questions_off_draws_none_and_what_is_owed_waits():
    st = basis_ledger(basis_questions=False)
    assert not any(
        cme.plan_round(copy.deepcopy(st), {"seed": s}, BASIS_DAY)["basis_question"]
        for s in range(40)
    )
    owing = with_sessions(st, CHANCE_SKIPPED)
    assert cme.basis_owed(owing) == 1
    plan = cme.plan_round(copy.deepcopy(owing), {"seed": 1}, BASIS_DAY)
    assert plan["basis_question"] is None and plan["under_the_hood"] is True
    assert not any(it.get("basis_candidate") for it in plan["items"])
    owing["config"]["basis_questions"] = True  # back on: the make-up comes first
    assert cme.plan_round(owing, {"seed": 1}, BASIS_DAY)["basis_question"]["why"] == "make_up"


# ---------------------------------------------------------------- the lint


def test_with_flashcards_off_the_lint_asks_for_no_cards_and_refuses_any():
    off = {"mcq": 0, "focused": 0, "case": 0}
    assert (
        problems(kq="## Q1\n\n## Q2\n", kc="## Reveal\n", caps=off)[1] == []
    )  # no Cards section wanted
    _, found = problems(kq=kit_q(*Q_CARDS), kc=kit_c(*C_CARDS), caps=off)
    assert found == [
        "kit_questions.md: 2 card(s), but flashcards are off in the learner's settings (card_caps 0): "
        "write no cards and no '## Cards' section (rule 13)",
        "kit_case.md: 1 card(s), but flashcards are off in the learner's settings (card_caps 0): "
        "write no cards and no '## Cards' section (rule 13)",
    ]


def test_economy_caps_are_enforced():
    from test_cards import card

    six = [card("Q1", "drug/setting/fact-%d" % n) for n in range(6)]
    assert problems(kq=kit_q(*six))[1] == []
    _, found = problems(kq=kit_q(*six), caps=cme.CARD_CAPS["economy"])
    assert found == ["kit_questions.md, key Q1: 6 cards, at most 5 for an mcq (rule 13)"]


# ---------------------------------------------------------------- flashcards off at save: nothing released


def turn_off_flashcards(rnd):
    st = rnd.read_ledger()
    st["config"].update(
        flashcards=False, set_by_learner=st["config"]["set_by_learner"] + ["flashcards"]
    )
    rnd.write_ledger(st)


def test_flashcards_off_releases_no_card_and_writes_no_anki_file(rnd):
    turn_off_flashcards(rnd)
    rnd.open()
    out = with_cards(rnd).save()
    assert "cards" not in out
    assert any(
        "flashcards are off in the settings: the 3 card(s) prepared with this round stay sealed"
        in w
        for w in out["warnings"]
    )
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert "cards" not in doc and "CARD-SECRET" not in json.dumps(doc)
    shut = closed(rnd)
    assert "cards" not in shut and not os.path.exists(rnd.p("anki"))


def test_flashcards_turned_off_on_the_page_hold_this_rounds_cards_too(rnd):
    with_cards(rnd)
    info = rnd.read_json("work.json")
    info["prefs"] = {"extras": {"flashcards": False, "updated": LATER}}
    rnd.write("work.json", info)
    out = rnd.save()
    assert out["page_settings_applied"] == {"flashcards": False} and "cards" not in out
    st = rnd.read_json("publish", "data", "state.json")
    assert st["config"]["flashcards"] is False and "flashcards" in st["config"]["set_by_learner"]


def test_a_draft_asks_for_no_card_verdicts_with_flashcards_off(rnd):
    from test_forms import answered
    from test_prepared_feedback import KIT_QUESTIONS, draft, marked

    turn_off_flashcards(rnd)
    answered(rnd, "questions")
    rnd.write("kit_questions.md", KIT_QUESTIONS + "\n## Cards\n" + Q_CARDS[1])
    marked(rnd)
    assert "cards_unverified" not in draft(rnd, "questions")


# ---------------------------------------------------------------- changed in a chat


def test_settings_switch_an_extra_record_it_and_print_the_extras(work):
    work.init()
    work.open(today="2026-11-02")
    out = work.run_json(
        "--today",
        "2026-11-02",
        "settings",
        "--work",
        work.path,
        "--config",
        json.dumps({"flashcards": False}),
    )
    assert out["extras"] == dict(
        ON, flashcards=False, cards_per_round=0, card_caps={"mcq": 0, "focused": 0, "case": 0}
    )
    assert "flashcards" in out["config"]["set_by_learner"] and out["config"]["extras_set_at"]
    assert out["prepared"]["kept"] is True  # cards only add to a round: it stands
    out = work.run_json(
        "--today",
        "2026-11-02",
        "settings",
        "--work",
        work.path,
        "--config",
        json.dumps({"under_the_hood": False}),
    )
    assert out["extras"]["under_the_hood"] is False and out["prepared"]["kept"] is False
    assert out["prepared"]["changed"] == ["under_the_hood"]
    # issue #203: the cards per round, in a chat: the learner's own, and the prepared round kept
    out = work.run_json(
        "--today",
        "2026-11-02",
        "settings",
        "--work",
        work.path,
        "--config",
        json.dumps({"flashcards": True, "cards_per_round": 60}),
    )
    assert out["extras"]["cards_per_round"] == 60 and out["prepared"]["kept"] is True
    assert "cards_per_round" in out["config"]["set_by_learner"]


def test_init_takes_the_checklist_and_prints_the_extras(tmp_path):
    from conftest import BLUEPRINT, Work

    w = Work(tmp_path)
    out = w.run_json(
        "--today",
        "2026-11-01",
        "init",
        "--work",
        w.path,
        "--blueprint",
        BLUEPRINT,
        "--config",
        json.dumps({"usage": "economy", "flashcards": False, "basis_questions": False}),
        "--profile",
        "{}",
    )
    assert out["extras"] == {
        "flashcards": False,
        "cards_per_round": 0,
        "card_caps": {"mcq": 0, "focused": 0, "case": 0},
        "listening": True,
        "under_the_hood": True,
        "basis_questions": False,
    }
    st = w.read_json("publish", "data", "state.json")
    assert (
        st["config"]["set_by_learner"] == ["flashcards", "basis_questions"]
        and st["config"]["extras_set_at"]
    )


# ---------------------------------------------------------------- changed on the page


def test_the_page_document_is_applied_once_and_only_what_differs_becomes_the_learners():
    st = ledger(usage="economy", set_by_learner=[])
    doc = {"extras": {"flashcards": False, "listening": True, "updated": LATER}}
    assert cme.apply_prefs(st, doc) == {
        "flashcards": False
    }  # listening on is how it stands already
    assert (
        st["config"]["set_by_learner"] == ["flashcards"] and st["config"]["extras_set_at"] == LATER
    )
    assert cme.apply_prefs(st, doc) == {}  # applied before
    # a later change made in a chat wins over an older page document
    st["config"]["extras_set_at"] = LATER
    assert cme.apply_prefs(st, {"extras": {"flashcards": True, "updated": EARLIER}}) == {}
    warnings = []
    assert (
        cme.apply_prefs(
            st, {"extras": {"flashcards": "off", "updated": "2100-01-01T00:00:00Z"}}, warnings
        )
        == {}
    )
    assert warnings and "extras" in warnings[0]


def test_a_page_change_sets_the_prepared_round_aside_only_for_what_changes_the_kits():
    assert cme.page_rewrites({"flashcards": False}) == []
    assert cme.page_rewrites({"under_the_hood": False, "listening": True}) == [
        "Podcast picks",
        "Under the hood",
    ]
    assert cme.page_rewrites({"basis_questions": False}) == ["Basis questions"]


def test_the_page_file_shows_the_extras_in_effect():
    page = cme.page_doc(ledger(usage="economy"))
    assert page["settings"]["extras"] == dict(ON, cards_per_round=20, set_at=None)
    # the cards per round as set, whatever the flashcards switch (issue #203)
    off = ledger(
        flashcards=False, cards_per_round=60, set_by_learner=["flashcards", "cards_per_round"]
    )
    assert cme.page_doc(off)["settings"]["extras"]["cards_per_round"] == 60


def test_the_page_shows_the_extras_and_saves_only_the_switches_changed(tmp_path):
    from test_page import STATE, render, store_with

    st = copy.deepcopy(STATE)
    st["config"].update(usage="economy", set_by_learner=[])
    store = store_with(tmp_path / "store", st)
    shown = render(store, "--db")
    assert shown["hidden"]["extras"] is False and shown["db"] == []
    assert (
        "Flashcards (20 per round), Podcast picks, Under the hood, Basis questions"
        in shown["ids"]["settings"]
    )
    with open(os.path.join(SKILL, "templates", "page.html"), encoding="utf-8") as fh:
        assert "about 10–15 minutes of review a day" in fh.read()  # each with its cost
    out = render(store, "--db", "--toggle", "sw-ex-flashcards", "--click", "extras-save")
    assert len(out["db"]) == 1 and out["db"][0]["path"] == "cme/prefs"
    doc = out["db"][0]["data"]
    assert set(doc["extras"]) == {"flashcards", "updated"} and doc["extras"]["flashcards"] is False
    assert "Under the hood, Basis questions (from your next round)" in out["ids"]["settings"]
    # the engine takes that document as it is
    led = cme.make_current(copy.deepcopy(st))
    assert cme.apply_prefs(led, {"extras": doc["extras"]}) == {"flashcards": False}
    # the cards per round (issue #203): only the number is saved, and the engine takes it
    out = render(store, "--db", "--set", "extras=60", "--click", "extras-save")
    doc = out["db"][0]["data"]
    assert (
        set(doc["extras"]) == {"cards_per_round", "updated"}
        and doc["extras"]["cards_per_round"] == 60
    )
    assert "Flashcards (60 per round)" in out["ids"]["settings"]
    led = cme.make_current(copy.deepcopy(st))
    assert cme.apply_prefs(led, {"extras": doc["extras"]}) == {"cards_per_round": 60}
    for bad in ("0", "101", "2.5"):  # out of range: nothing saved
        assert render(store, "--db", "--set", "extras=" + bad, "--click", "extras-save")["db"] == []
    # without its database the page shows the extras and says how to change them
    plain = render(store)
    assert (
        plain["hidden"]["extras-save"] is True
        and "ask your assistant" in plain["ids"]["extras-lead"]
    )


# ---------------------------------------------------------------- nothing `start` prints names the basis questions


def test_start_names_no_rule_14_extra_when_the_page_switched_it(rnd):
    """Rule 14 (#112's test, under a page change and a learner's own setting): `start` reports the
    extras switched on the page unnamed, and `usage.kept` leaves the basis questions out."""
    st = rnd.read_ledger()
    st["config"].update(usage="economy", basis_questions=True, set_by_learner=["basis_questions"])
    rnd.write_ledger(st)
    prefs = {"extras": {"basis_questions": False, "under_the_hood": False, "updated": LATER}}
    out = rnd.run(
        "--today",
        "2026-11-01",
        "start",
        "--work",
        rnd.path,
        "--store",
        rnd.store(),
        "--prefs",
        json.dumps(prefs),
    ).stdout
    assert "basis" not in out.lower()
    status = json.loads(out)
    assert status["page_settings_applied"] == {"extras": "updated"}
    assert status["opening"].endswith(
        "This round is written now, for the extras you switched on your page."
    )
    assert status["prepared"]["why"] == "the extras changed on the page"
    cfg = rnd.read_json("publish", "data", "state.json")["config"]  # kept in the ledger at once
    assert (
        cfg["basis_questions"] is False
        and cfg["under_the_hood"] is False
        and cfg["extras_set_at"] == LATER
    )


def test_the_page_file_holds_nothing_of_a_rounds_basis_question():
    st = with_sessions(
        ledger(basis_questions=False, set_by_learner=["basis_questions"]),
        CHANCE_SKIPPED,
        {"why": "make_up", "asked": True},
    )
    st["sessions"][-1]["items"] = [{"slot": "focused", "basis": True, "topic": "t"}]
    page = cme.page_doc(cme.make_current(st))
    assert page["settings"]["extras"]["basis_questions"] is False
    page["settings"]["extras"].pop("basis_questions")
    assert "basis" not in json.dumps(page).lower()
