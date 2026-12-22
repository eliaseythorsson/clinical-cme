"""Two rounds that take turns (issue #759): each with its own numbers of MCQs and focused questions
and with or without the case, set in a chat or on the page. Which is next goes by what was played;
the round prepared ahead is for that one; one mix for every round, and the ledgers that have it,
are as before."""

import copy
import json
import shutil
import sys

import pytest

import examples
from conftest import Work
from examples import cme
from test_page import STATE, render, store_with

DAY, NEXT_DAY = "2026-11-01", "2026-11-02"
QUESTIONS = {"mcqs": 0, "focused": 2, "case": False}
CASE = {"mcqs": 0, "focused": 0, "case": True}
LATER = "2099-01-02T21:40:12.512Z"


def played(mcqs=0, focused=0, case=False, **more):
    return dict(
        {"mcqs": mcqs, "focused": focused, "case": {"topic": "CARD-01"} if case else None}, **more
    )


def turns(first=None, other=None, log=(), **config):
    """A ledger with these two rounds whose recorded rounds are `log`."""
    st = cme.make_current(cme.new_state(cme.parse_date(DAY)))
    st["config"].update(first or QUESTIONS, other_round=other or CASE, **config)
    st["sessions"] = list(log)
    return st


def next_mix(st):
    return {k: bool(v) if k == "case" else v for k, v in cme.plan_counts(st).items()}


# ---------------------------------------------------------------- whose turn it is


def test_the_two_rounds_take_turns_and_the_first_starts():
    st, got = turns(), []
    for _ in range(4):
        mix = next_mix(st)
        got.append(mix)
        st["sessions"].append(played(**mix))
    assert got == [QUESTIONS, CASE, QUESTIONS, CASE]


def test_a_stopped_round_comes_again():
    a, b = played(focused=2), played(case=True)
    assert next_mix(turns(log=[a, b, played(focused=1)])) == QUESTIONS
    # stopped before the case, which alone made it the round it was: the case is still due
    both = {"mcqs": 0, "focused": 2, "case": True}
    st = turns(first=QUESTIONS, other=both, log=[a, played(focused=2)])
    assert next_mix(st) == both
    # and with nothing recorded of it, nothing has changed
    assert next_mix(turns(log=[a])) == CASE


def test_a_one_off_round_counts_as_a_turn_only_when_it_is_one_of_the_two():
    log = [played(focused=2), played(case=True)]
    assert next_mix(turns(log=log + [played(mcqs=5)])) == QUESTIONS  # neither: the turn stays
    assert next_mix(turns(log=log + [played(case=True)])) == QUESTIONS  # "just the case today"
    assert next_mix(turns(log=log + [played(focused=2)])) == CASE
    assert next_mix(turns(log=log[:1] + [played(mcqs=5)] * 2)) == CASE


def test_a_round_is_told_by_what_the_two_differ_in():
    first, other = {"mcqs": 2, "focused": 1, "case": False}, {"mcqs": 2, "focused": 0, "case": True}
    # one MCQ fewer than the mix asks for, and still the first round
    assert next_mix(turns(first, other, [played(mcqs=1, focused=1)])) == other


def test_a_blueprint_too_small_for_a_mix_does_not_ask_for_it_for_ever():
    short = played(focused=1)
    assert next_mix(turns(log=[played(case=True), short])) == QUESTIONS
    assert next_mix(turns(log=[played(case=True), short, short])) == CASE
    assert next_mix(turns(log=[played(case=True), short, short, played(case=True)])) == QUESTIONS


def test_the_archived_rounds_count_too():
    st = turns()
    st["previous"] = [played(focused=2)]
    assert next_mix(st) == CASE


@pytest.mark.parametrize(
    "bad",
    [None, {}, [], {"focused": 99}, {"focused": "x"}, {"case": "yes"}, {"mcqs": -1}, QUESTIONS],
)
def test_no_second_round_or_one_that_is_not_a_mix_is_one_mix_for_every_round(bad):
    st = turns(log=[played(focused=2)])
    st["config"]["other_round"] = bad
    assert cme.round_mixes(st) == (QUESTIONS, None) and next_mix(st) == QUESTIONS


def test_an_existing_ledger_keeps_its_one_mix():
    for name in examples.LEDGERS:
        st = examples.load_ledger(name)
        assert "other_round" not in st["config"]
        first, other = cme.round_mixes(st)
        assert other is None and next_mix(st) == first


# ---------------------------------------------------------------- one-off requests


def test_the_one_off_options_take_the_one_of_the_two_they_name():
    st = turns()  # the questions are next
    size = lambda **o: cme.round_size(st, cme.plan_options(o))  # noqa: E731 - (case, mcqs, focused)
    assert size() == (0, 0, 2)
    assert size(case=True) == (1, 0, 0)  # the case today: the round that has it
    assert size(case=True, focused=1) == (1, 0, 1)
    st["sessions"] = [played(focused=2)]  # the case is next
    assert size() == (1, 0, 0) and size(no_case=True) == (0, 0, 2)
    # where neither of the two has it, the option changes the one that is next
    st = turns(other={"mcqs": 3})
    assert size(case=True) == (1, 0, 2)


# ---------------------------------------------------------------- the block's shares


def test_the_shares_are_met_over_the_questions_of_a_block_of_alternating_rounds():
    policy = cme.spacing_policy()
    st, total = turns(), dict.fromkeys(("theme", "repeat", "wildcard"), 0)
    for n in range(1, policy.block_length + 1):
        block = {"theme": "CARD", "round": n}
        mix = next_mix(st)
        shorts = mix["mcqs"] + mix["focused"]
        before = cme.block_questions(st, block)
        assert before == 2 * (n // 2)
        for k, v in cme.block_mix(shorts, n, policy=policy, before=before).items():
            total[k] += v
        st["sessions"].append(played(**mix, block=block))
    # six questions at 30 / 20 / 50: by the round's number alone no repeat would ever come
    assert total == {"theme": 2, "repeat": 1, "wildcard": 3}


def test_block_questions_are_counted_only_for_two_rounds_with_different_numbers():
    block = {"theme": "CARD", "round": 2}
    log = [played(focused=2, block={"theme": "CARD", "round": 1})]
    assert cme.block_questions(turns(log=log), block) == 2
    assert cme.block_questions(turns(other=dict(QUESTIONS, case=True), log=log), block) is None
    other_block = [played(focused=2, block={"theme": "GI", "round": 1})]
    assert cme.block_questions(turns(log=other_block), block) == 0


def test_the_plan_passes_the_blocks_questions_on(monkeypatch):
    seen = []
    real = cme.block_mix
    monkeypatch.setattr(
        sys.modules[cme.plan_round.__module__],
        "block_mix",
        lambda *a: seen.append(a[4]) or real(*a),
    )
    st = examples.load_ledger("mid_curriculum")
    cme.plan_round(copy.deepcopy(st), examples.plan_options(), examples.today_of("mid_curriculum"))
    st["config"].update(QUESTIONS, other_round=dict(CASE))
    cme.plan_round(copy.deepcopy(st), examples.plan_options(), examples.today_of("mid_curriculum"))
    assert seen[0] is None and isinstance(seen[1], int)


# ---------------------------------------------------------------- estimates and cards


def test_each_round_has_its_estimate_and_the_settings_say_which_is_next():
    st = turns()
    assert cme.round_estimate(st) == {
        "mix": "2 focused questions, then the case, taking turns",
        "estimated_minutes": 20,
        "next_round": "2 focused questions",
        "each": [
            {"mix": "2 focused questions", "estimated_minutes": 20},
            {"mix": "the case", "estimated_minutes": 25},
        ],
    }
    st["sessions"] = [played(focused=2)]
    out = cme.round_estimate(st)
    assert (out["estimated_minutes"], out["next_round"]) == (25, "the case")


def test_the_time_hint_goes_by_the_longer_of_the_two():
    st = turns(session_minutes=15)
    timing = {"answering": 20, "waiting": 1, "reading": 5, "idle_cut": 0}
    for i in range(cme.HINT_MIN_ROUNDS):
        mix = CASE if i % 2 else QUESTIONS
        st["sessions"].append(
            played(**mix, minutes=30, timing=timing, format="unfolding" if i % 2 else None)
        )
    hints = {cme.time_hint(st)["drop"]}
    st["sessions"].append(st["sessions"][-2])  # the other turn: the same advice
    hints.add(cme.time_hint(st)["drop"])
    assert hints == {"a one-step case instead of an unfolding one"}


def test_the_card_caps_do_not_change_when_the_turn_passes():
    st = turns(first={"mcqs": 10, "focused": 0, "case": False})
    before = cme.card_caps(st)
    st["sessions"] = [played(mcqs=10)]
    assert cme.card_caps(st) == before
    alone = turns(first=CASE, other=None)
    alone["config"].pop("other_round")
    assert before["case"] == cme.card_caps(alone)["case"]


# ---------------------------------------------------------------- set in a chat


def settings(w, config, day=NEXT_DAY):
    return w.run_json("--today", day, "settings", "--work", w.path, "--config", json.dumps(config))


def test_the_second_round_is_set_changed_and_dropped_in_a_chat(work):
    work.init(mix=QUESTIONS)  # a mix named at setup, and no second: one mix for every round
    assert "other_round" not in work.read_ledger()["config"]
    work.open(today=NEXT_DAY)
    out = settings(work, {"other_round": {"case": True}})
    assert out["config"]["other_round"] == CASE and out["round"]["next_round"]
    assert out["config"]["round_set_at"]
    out = settings(work, {"other_round": {"mcqs": 1}})  # what it does not name stays
    assert out["config"]["other_round"] == dict(CASE, mcqs=1)
    out = settings(work, {"other_round": None})
    assert "other_round" not in out["config"] and "next_round" not in out["round"]
    out = settings(work, {"other_round": QUESTIONS})  # the same as the first: no second round
    assert "other_round" not in out["config"]


@pytest.mark.parametrize(
    "bad", [{"mcqs": 11}, {"case": False}, {"case": True, "cards": 2}, {"case": "yes"}, [1], "case"]
)
def test_a_second_round_that_is_not_one_is_refused(work, bad):
    work.init(mix=QUESTIONS)
    work.open(today=NEXT_DAY)
    r = work.run(
        "--today", NEXT_DAY, "settings", "--work", work.path,
        "--config", json.dumps({"other_round": bad}), ok=False,
    )  # fmt: skip
    assert r.returncode != 0


def test_a_mix_named_at_setup_replaces_the_default_whole(work):
    work.init(mix={"other_round": {"mcqs": 4}})
    cfg = work.read_ledger()["config"]
    assert (cfg["focused"], cfg["case"]) == (2, False)
    assert cfg["other_round"] == {"mcqs": 4, "focused": 0, "case": False}
    assert set(cme.MIX_KEYS) <= set(cfg["set_by_learner"])


# ---------------------------------------------------------------- Economy


def test_economy_keeps_its_own_mix_until_the_learner_names_one(work):
    work.init(config={"usage": "economy"}, mix=None)
    st = cme.make_current(work.read_ledger())
    own = {"mcqs": 2, "focused": 1, "case": True}
    assert cme.round_mixes(st) == (own, dict(own, case=False))
    # Full again: the rounds of a new learner
    st["config"]["usage"] = "full"
    assert cme.round_mixes(st) == (QUESTIONS, CASE)
    stored = copy.deepcopy(st)
    stored["config"]["usage"] = "economy"
    alone = copy.deepcopy(stored)
    alone["config"].pop("other_round")
    assert cme.card_caps(stored) == cme.card_caps(alone)  # what is not in force changes nothing
    # a single mix named under Economy is for every round: the stored second one is not brought in
    work.open(today=NEXT_DAY)
    out = settings(work, {"mcqs": 0, "focused": 2, "case": False})
    assert "other_round" not in out["config"] and "next_round" not in out["round"]
    out = settings(work, {"other_round": CASE})
    assert out["usage"]["case_every"] == 1 and out["round"]["next_round"] == "2 focused questions"


ECO = {"mcqs": 2, "focused": 1, "case": True}


@pytest.mark.parametrize(
    "change, first, other",
    [
        # what is not named stays as Economy has it, its case every other round included
        ({"mcqs": 0}, dict(ECO, mcqs=0), dict(ECO, mcqs=0, case=False)),
        ({"mcqs": 3}, dict(ECO, mcqs=3), dict(ECO, mcqs=3, case=False)),
        ({"focused": 2}, dict(ECO, focused=2), dict(ECO, focused=2, case=False)),
        ({"mcqs": None}, dict(ECO, mcqs=0), dict(ECO, mcqs=0, case=False)),
        # the case named is for every round, and so is the case left alone
        ({"case": True}, ECO, None),
        ({"case": False}, dict(ECO, case=False), None),
        ({"mcqs": 0, "focused": 0}, CASE, None),
        ({"mcqs": 0, "other_round": None}, dict(ECO, mcqs=0), None),
        ({"other_round": {"mcqs": 4}}, ECO, {"mcqs": 4, "focused": 0, "case": False}),
        # the mix in force is that of the usage named in the same change
        ({"usage": "full", "focused": 3}, dict(QUESTIONS, focused=3), CASE),
    ],
)
def test_a_part_of_the_mix_named_under_economy_is_laid_over_economys(work, change, first, other):
    work.init(config={"usage": "economy"}, mix=None)
    work.open(today=NEXT_DAY)
    settings(work, change)
    st = cme.make_current(work.read_json("publish", "data", "state.json"))
    assert cme.round_mixes(st) == (first, other)


def test_moving_to_economy_with_a_part_of_the_mix_named_starts_from_economys(work):
    work.init(mix=None)
    work.open(today=NEXT_DAY)
    settings(work, {"usage": "economy", "mcqs": 0})
    st = cme.make_current(work.read_json("publish", "data", "state.json"))
    assert cme.round_mixes(st) == (dict(ECO, mcqs=0), dict(ECO, mcqs=0, case=False))


def test_an_infinite_number_is_no_mix(work):
    assert cme.read_mix({"mcqs": float("inf")}) is None
    with pytest.raises(cme.CmeError):
        cme.check_round_mix({"mcqs": float("inf"), "focused": 0, "case": True})


# ---------------------------------------------------------------- the round prepared ahead


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    """A store of a new learner with the first of the two rounds prepared."""
    from test_prepared_kept import Next

    w = Next(tmp_path_factory.mktemp("turns")).setup(config=cme.NEW_LEARNER_ROUNDS)
    w.check().finish()
    w.publish()
    w.forget_job()
    return w


@pytest.fixture
def ready(prepared, tmp_path):
    w = Work(tmp_path / "w")
    shutil.copytree(prepared.store(), w.store(), dirs_exist_ok=True)
    return w


def test_a_change_to_the_round_that_is_not_next_keeps_the_prepared_round(ready):
    ready.open(today=NEXT_DAY)
    out = settings(ready, {"other_round": {"focused": 1}})
    assert out["prepared"] == {"kept": True, "why": "kept: the next round's mix is as it was"}
    other = settings(ready, {"reminders": True})["prepared"]
    assert other["kept"] and "next round's mix" not in other["why"]
    ready.publish()
    ready.forget_job()
    r = ready.start(NEXT_DAY)
    assert r["prepared"]["used"] is True and r["plan"]["focused"] == 2
    assert r["round"]["other_round"] == {"mcqs": 0, "focused": 1, "case": True}


def test_a_change_to_the_second_round_on_the_page_is_named_as_the_pages(ready):
    st = ready.read_ledger()
    st["sessions"] = [played(focused=2, id="S0001", date=DAY)]  # the second round is next
    path = ready.p("store", "data", "state.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    doc = {
        "round": dict(QUESTIONS, other=dict(CASE, mcqs=2)),
        "base": st["config"]["round_set_at"],
        "updated": LATER,
    }
    r = ready.start(NEXT_DAY, "--prefs", json.dumps(doc))
    assert r["round_mix"]["say"].startswith("Using the mix you set on your page: 2 MCQs + the case")


def test_another_device_changing_the_second_round_changed_the_round_mix():
    base, fresh = turns(), turns(other=dict(CASE, mcqs=2))
    line = cme.rebase_line(base, fresh, fresh, None, ["save"])
    assert line.startswith("Your other device changed the round mix meanwhile; this round kept")
    line = cme.rebase_line(base, fresh, turns(other=dict(CASE, mcqs=3)), None, ["settings"])
    assert line.startswith("Your other device changed the round mix meanwhile; the change made")


def test_a_change_to_the_round_that_is_next_sets_it_aside(ready):
    ready.open(today=NEXT_DAY)
    out = settings(ready, {"focused": 3})
    assert out["prepared"]["kept"] is False and out["prepared"]["changed"] == ["focused"]


@pytest.mark.parametrize("focused, used", [(2, True), (3, False)])
def test_a_page_change_keeps_the_prepared_round_while_it_fits(ready, focused, used):
    doc = {
        "round": {"mcqs": 0, "focused": focused, "case": False, "other": dict(CASE, mcqs=2)},
        "base": ready.read_ledger()["config"]["round_set_at"],
        "updated": LATER,
    }
    r = ready.start(NEXT_DAY, "--prefs", json.dumps(doc))
    assert r["prepared"]["used"] is used
    assert r["page_settings_applied"]["other_round"] == dict(CASE, mcqs=2)


# ---------------------------------------------------------------- the page


def apply(st, mix, **doc):
    warnings = []
    base = st["config"]["round_set_at"]
    done = cme.apply_prefs(
        st, dict({"round": mix, "base": base, "updated": LATER}, **doc), warnings
    )
    return done, warnings


def test_the_page_sets_the_second_round_and_an_older_page_sets_one_mix():
    st = turns(first=CASE, other=None)
    st["config"].pop("other_round")
    done, _ = apply(st, dict(QUESTIONS, other=CASE))
    assert done["other_round"] == CASE and cme.round_mixes(st) == (QUESTIONS, CASE)
    done, _ = apply(st, {"mcqs": 2, "focused": 0, "case": True}, base=LATER)
    assert done["other_round"] is None and cme.round_mixes(st)[1] is None
    apply(st, dict(QUESTIONS, other=QUESTIONS), base=LATER)
    assert "other_round" not in st["config"]  # alike: one mix, and nothing else is stored
    for bad in ({}, {"focused": 9}, "case"):
        before = copy.deepcopy(st)
        done, warnings = apply(st, dict(QUESTIONS, other=bad), base=LATER)
        assert not done and warnings and st == before


def test_the_page_file_says_which_round_is_next():
    st = turns()
    r = cme.page_doc(st)["round"]
    assert (r["mix"], r["other"], r["next"], r["minutes"]) == (QUESTIONS, CASE, "mix", 20)
    st["sessions"] = [played(focused=2, id="S0001", date=DAY)]
    r = cme.page_doc(st)["round"]
    assert (r["mix"], r["next"], r["minutes"]) == (QUESTIONS, "other", 20)


def page_state(**config):
    st = copy.deepcopy(STATE)
    st["config"].update(config)
    return st


def test_the_page_shows_the_two_rounds_and_the_next_one(tmp_path):
    out = render(store_with(tmp_path, page_state(**QUESTIONS, other_round=CASE)), "--db")
    ids = out["ids"]
    assert "2 focused questions, then 1 case, taking turns; next: " in ids["settings"]
    assert "About 20 and 25 minutes with feedback, in turn" in ids["mix-est"]
    assert "Next round: " in ids["mix-est"] and ids["mix-a-h"] == "One round"
    assert out["hidden"]["mix-b"] is False
    plain = render(store_with(tmp_path / "2", page_state(**QUESTIONS, other_round=CASE)))
    assert "taking turns; next: " in plain["ids"]["mix-lead"]


def test_the_switch_adds_a_second_round_and_saving_it_reaches_the_engine(tmp_path):
    st = page_state(**dict(QUESTIONS, case=True))
    store = store_with(tmp_path, st)
    assert render(store, "--db")["hidden"]["mix-b"] is True
    out = render(store, "--db", "--toggle", "sw-two,sw-case", "--click", "dn-foc-b,mix-save")
    doc = out["db"][0]["data"]
    assert doc["round"] == dict(QUESTIONS, other={"mcqs": 0, "focused": 1, "case": False})
    assert "taking turns (from your next round)" in out["ids"]["settings"]
    assert "Next round" not in out["ids"]["mix-est"]  # not known until a round has applied it
    st = cme.make_current(st)
    cme.apply_prefs(st, doc)
    assert cme.round_mixes(st)[1] == {"mcqs": 0, "focused": 1, "case": False}


def test_two_rounds_alike_are_one_and_an_empty_one_cannot_be_saved(tmp_path):
    store = store_with(tmp_path, page_state(**QUESTIONS, other_round=CASE))
    # the other round's case off and its two focused questions on: the same as the first
    out = render(store, "--db", "--toggle", "sw-case-b,sw-foc-b", "--click", "mix-save")
    assert out["db"][0]["data"]["round"] == dict(QUESTIONS, other=None)
    out = render(store, "--db", "--toggle", "sw-case-b", "--click", "mix-save")
    assert out["db"] == [] and "for each round" in out["ids"]["mix-est"]
