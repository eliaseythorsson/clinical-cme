# SPDX-License-Identifier: MIT
"""The learner's spacing presets (issue #200, ADR 0026): Focused, Balanced and Wide, each a whole
spacing configuration equal to a strategy of the simulation (#199: S7, S4, S6), Wide the default
for new and existing learners. The learner's own settings win field by field; a ledger from before
the presets moves to Wide at its next schedule, keeps its due dates and is told once."""

import copy
import datetime as dt
import json
import os
import shutil

import pytest

import examples
from conftest import BLUEPRINT, ROOT, Work
from examples import cme

STRATEGIES = os.path.join(ROOT, "sim", "strategies")
SIM_OF = {"focused": "S7", "balanced": "S4", "wide": "S6"}
LATER = "2099-01-02T21:40:12.512Z"
EARLIER = "2020-01-02T21:40:12.512Z"
DAY = "2026-11-02"


def strategy(name):
    with open(os.path.join(STRATEGIES, name + ".json"), encoding="utf-8") as fh:
        return json.load(fh)


def preset_policy(name):
    return cme.spacing_policy({"config": {"spacing_preset": name}})


# ---- the presets


@pytest.mark.parametrize("preset", sorted(SIM_OF))
def test_each_preset_is_the_simulated_strategy_it_was_chosen_from(preset):
    """One source: the engine's presets equal the strategies' config, field for field."""
    assert cme.SPACING_PRESETS[preset] == strategy(SIM_OF[preset])["config"]


@pytest.mark.parametrize("preset", sorted(SIM_OF))
def test_each_preset_gives_its_whole_configuration_over_the_base(preset):
    p = preset_policy(preset)
    given = cme.SPACING_PRESETS[preset]
    assert list(p.intervals_days) == given["intervals_days"]
    assert cme.spacing_problems(given["spacing"]) == []
    for field, value in given["spacing"].items():
        got = getattr(p, field)
        assert (dict(got) if isinstance(got, tuple) else got) == value, field
    base = cme.spacing_defaults()
    for field in set(cme.SPACING_SETTINGS) - set(given["spacing"]) - {"intervals_days"}:
        assert getattr(p, field) == getattr(base, field), field  # what it does not name: the base
    # #228's rule is part of every preset: a fact-only miss goes to cards and opens no gap
    assert p.fact_misses_to_cards is True


def test_the_presets_run_from_the_closest_spacing_to_the_widest():
    f, b, w = (preset_policy(n) for n in ("focused", "balanced", "wide"))
    assert f.min_return_days < b.min_return_days < w.min_return_days
    assert f.intervals_days[-1] < b.intervals_days[-1] < w.intervals_days[-1]
    assert dict(w.block_shares)["wildcard"] > dict(b.block_shares)["wildcard"]


def test_wide_is_the_default_for_a_ledger_that_sets_nothing():
    assert cme.DEFAULT_CONFIG["spacing_preset"] == cme.SPACING_PRESET_DEFAULT == "wide"
    # the stored default ladder is the one from before the presets, which reads as the preset's
    assert cme.DEFAULT_CONFIG["intervals_days"] == list(cme.INTERVALS_DAYS)
    assert cme.spacing_policy() == cme.spacing_policy({"config": {}}) == preset_policy("wide")
    # a value that is not a preset reads as the default, never stops a round
    assert cme.spacing_policy({"config": {"spacing_preset": "fast"}}) == preset_policy("wide")
    st = cme.make_current(cme.new_state(cme.parse_date(DAY)))
    assert st["config"]["spacing_preset"] == "wide" and cme.spacing_policy(st) == preset_policy(
        "wide"
    )


# ---- the learner's own settings win, field by field


def test_the_learner_s_own_settings_override_the_preset_per_field():
    cfg = {
        "spacing_preset": "focused",
        "intervals_days": [2, 4, 8],
        "spacing": {"min_return_days": 10, "block_length": 9},
    }
    p = cme.spacing_policy({"config": cfg})
    focused = preset_policy("focused")
    assert p.intervals_days == (2, 4, 8)
    assert (p.min_return_days, p.block_length) == (10, 9)
    assert p.block_shares == focused.block_shares and p.nearness_disease == 0.6  # the preset's
    assert cme.spacing_status({"config": cfg}) == {
        "preset": "focused",
        "name": "Focused",
        "line": cme.SPACING_PRESET_LINES["focused"],
        "own": ["block_length", "intervals_days", "min_return_days"],
    }
    # another preset changes what the learner did not set, and nothing they did
    other = cme.spacing_policy({"config": dict(cfg, spacing_preset="wide")})
    assert other.intervals_days == (2, 4, 8) and other.min_return_days == 10
    assert other.block_shares == preset_policy("wide").block_shares
    # an own value that does not fit, a null ladder or the stored default ladder reads as the
    # preset gives it
    for ladder in (None, list(cme.INTERVALS_DAYS), [3, 0]):
        bad = {
            "spacing_preset": "balanced",
            "intervals_days": ladder,
            "spacing": {"block_length": 0},
        }
        assert cme.spacing_policy({"config": bad}) == preset_policy("balanced")
        assert cme.spacing_status({"config": bad})["own"] == []


def test_the_old_default_ladder_is_kept_as_one_s_own_in_config_spacing():
    """The stored default (the ladder before the presets) reads as the preset's; a learner who wants
    that very ladder names it in config.spacing, and a ladder in config.intervals_days that is not
    the stored default wins over it (ADR 0026)."""
    old = list(cme.INTERVALS_DAYS)
    cfg = {"spacing_preset": "wide", "intervals_days": old, "spacing": {"intervals_days": old}}
    assert cme.spacing_policy({"config": cfg}).intervals_days == cme.INTERVALS_DAYS
    assert cme.spacing_status({"config": cfg})["own"] == ["intervals_days"]
    assert cme.spacing_problems({"intervals_days": old}) == []
    assert cme.spacing_problems({"intervals_days": [1, 0]}) != []
    cfg["intervals_days"] = [2, 4, 8]
    assert cme.spacing_policy({"config": cfg}).intervals_days == (2, 4, 8)


# ---- changing it: a chat, setup, the page


def test_settings_change_the_preset_and_refuse_what_is_not_one(work):
    work.init()
    work.open(today=DAY)
    out = work.run_json(
        "--today", DAY, "settings", "--work", work.path, "--config", '{"spacing_preset": "focused"}'
    )
    assert out["spacing"]["preset"] == "focused" and out["spacing"]["own"] == []
    assert out["prepared"]["kept"] is False and "spacing_preset" in out["prepared"]["changed"]
    st = work.read_json("publish", "data", "state.json")
    assert st["config"]["spacing_preset"] == "focused" and st["config"]["spacing_preset_set_at"]
    assert cme.spacing_policy(st) == preset_policy("focused")
    for bad in (
        '{"spacing_preset": "fast"}',
        '{"intervals_days": [3, 0]}',
        '{"intervals_days": 5}',
    ):
        r = work.run("--today", DAY, "settings", "--work", work.path, "--config", bad, ok=False)
        assert r.returncode != 0, bad
    # the ladder handed back to the preset (null: the stored default) is accepted
    out = work.run_json(
        "--today", DAY, "settings", "--work", work.path, "--config", '{"intervals_days": null}'
    )
    assert out["spacing"]["own"] == []


def test_setup_takes_the_preset_the_learner_chose(work):
    out = work.run_json(
        "--today",
        "2026-11-01",
        "init",
        "--work",
        work.path,
        "--blueprint",
        BLUEPRINT,
        "--config",
        json.dumps({"spacing_preset": "balanced"}),
        "--profile",
        "{}",
    )
    assert out["spacing"]["preset"] == "balanced" and out["spacing"]["name"] == "Balanced"
    st = work.read_json("publish", "data", "state.json")
    assert st["config"]["spacing_preset"] == "balanced" and st["config"]["spacing_preset_set_at"]
    assert st["config"]["intervals_days"] == list(cme.INTERVALS_DAYS)  # reads as the preset's
    assert cme.spacing_policy(st) == preset_policy("balanced")


def test_the_page_sets_the_preset_once_and_a_later_chat_change_wins(work):
    work.init()
    page = work.read_json("store", "data", "page.json")
    assert page["settings"]["spacing"] == {"value": "wide", "set_at": None}
    doc = json.dumps({"spacing": {"value": "focused", "updated": LATER}})
    r = work.start(DAY, "--prefs", doc)
    assert r["page_settings_applied"] == {"spacing_preset": "focused"}
    assert r["spacing"]["preset"] == "focused"
    assert r["opening"].endswith(
        "This round is written now, for the spacing you set on your page: Focused."
    )
    st = work.read_json("publish", "data", "state.json")  # kept in the ledger at once
    assert st["config"]["spacing_preset"] == "focused"
    assert st["config"]["spacing_preset_set_at"] == LATER
    # a page document older than the last change made in a chat is ignored
    st = cme.make_current(copy.deepcopy(st))
    assert cme.apply_prefs(st, {"spacing": {"value": "wide", "updated": EARLIER}}) == {}
    assert st["config"]["spacing_preset"] == "focused"
    warnings = []
    assert cme.apply_prefs(st, {"spacing": {"value": "fast", "updated": LATER}}, warnings) == {}
    assert warnings and "spacing needs" in warnings[0]


# ---- a ledger from before the presets


def test_an_existing_ledger_moves_to_wide_and_keeps_its_due_dates():
    raw = examples.load_ledger("mid_curriculum", raw=True)
    assert raw["config"]["intervals_days"] == list(cme.INTERVALS_DAYS)  # the old default
    assert "spacing_preset" not in raw["config"]
    st = cme.make_current(copy.deepcopy(raw))
    # no upgrade step (no ledger-format bump, ADR 0026): the old default ladder stays as stored
    # and reads as the preset's
    assert "spacing_preset" not in cme.upgrades_needed(raw)
    assert st["config"]["intervals_days"] == list(cme.INTERVALS_DAYS)
    assert st["config"]["spacing_preset"] == "wide"
    assert cme.spacing_policy(st) == preset_policy("wide")
    # no mass rescheduling: every topic keeps its date and step until it is next scheduled
    assert {t: (v["due"], v["step"]) for t, v in st["topics"].items()} == {
        t: (v["due"], v["step"]) for t, v in raw["topics"].items()
    }


def test_an_existing_ledger_with_a_ladder_of_its_own_keeps_it():
    raw = examples.load_ledger("mid_curriculum", raw=True)
    raw["config"]["intervals_days"] = [2, 6, 14, 30]
    st = cme.make_current(raw)
    assert st["config"]["intervals_days"] == [2, 6, 14, 30]
    p = cme.spacing_policy(st)
    assert p.intervals_days == (2, 6, 14, 30) and p.min_return_days == 21  # the rest is Wide's
    assert cme.spacing_status(st)["own"] == ["intervals_days"]


def test_a_learner_from_before_the_presets_is_told_once(tmp_path):
    w = Work(tmp_path)
    os.makedirs(w.store("data"))
    shutil.copy(examples.ledger_path("mid_curriculum"), w.ledger)
    today = examples.LEDGERS["mid_curriculum"]
    first = w.start(today, "--no-prepared")
    assert first["spacing_new"] == (
        "Spacing is now Wide: "
        + cme.SPACING_PRESET_LINES["wide"][0].lower()
        + cme.SPACING_PRESET_LINES["wide"][1:]
        + " Say 'spacing focused' or 'spacing balanced' to change it."
    )
    assert first["spacing"] == {
        "preset": "wide",
        "name": "Wide",
        "line": cme.SPACING_PRESET_LINES["wide"],
        "own": [],
    }
    # the first write stores the preset: the next start says nothing
    w.run("--today", today, "settings", "--work", w.path, "--config", '{"reminders": false}')
    w.publish()
    w.forget_job()
    assert w.start(today, "--no-prepared")["spacing_new"] is None


def test_a_new_learner_is_not_told(work):
    work.init()
    assert work.start(DAY)["spacing_new"] is None


def test_the_page_offers_the_three_presets_and_saves_the_choice(tmp_path):
    from test_page import STATE, render, store_with

    had = tmp_path / "prefs.json"
    mix = {
        "round": {"mcqs": 2, "focused": 1, "case": True},
        "base": "2020-01-01T10:00:00Z",
        "updated": "2020-03-06T08:00:00.000Z",
    }
    had.write_text(json.dumps(mix))
    store = store_with(tmp_path / "store")
    shown = render(store, "--db")
    assert shown["hidden"]["spacing"] is False and "Spacing" in shown["ids"]["settings"]
    assert "Wide" in shown["ids"]["settings"] and shown["db"] == []
    out = render(store, "--db", str(had), "--click", "sp-focused,spacing-save")
    assert len(out["db"]) == 1 and out["db"][0]["path"] == "cme/prefs"
    doc = out["db"][0]["data"]
    assert doc["spacing"]["value"] == "focused" and cme.parse_stamp(doc["spacing"]["updated"])
    assert {k: doc[k] for k in mix} == mix  # the mix saved earlier is kept
    assert "Focused (from your next round)" in out["ids"]["settings"]
    # and the engine takes that document as it is
    st = cme.make_current(copy.deepcopy(STATE))
    assert cme.apply_prefs(st, {"spacing": doc["spacing"]}) == {"spacing_preset": "focused"}
    # without its database the page shows the setting and says how to change it
    plain = render(store)
    assert (
        plain["hidden"]["spacing-save"] is True
        and "ask your assistant" in plain["ids"]["spacing-lead"]
    )


# ---- a theme tested through: the case revisits rather than asking for what is not there


def theme_tested_through():
    """mid_curriculum under Wide, its block's theme (ENDO) wholly tested in the last ten days:
    every topic resting (Wide's 21 days), none due, the oldest ENDO-01."""
    st = cme.make_current(examples.load_ledger("mid_curriculum"))
    today = examples.today_of("mid_curriculum")
    theme = [t for t, i in cme.bp_live_topics(st).items() if i["domain"] == "ENDO"]
    for k, tid in enumerate(sorted(theme)):
        cme.ensure_topic(st, tid)
        st["topics"][tid].update(
            last=(today - dt.timedelta(days=10 - k)).isoformat(),
            due=(today + dt.timedelta(days=30)).isoformat(),
            mastery=2,
            attempts=1,
        )
    return st, today


def test_a_case_on_a_theme_tested_through_revisits_its_topic_tested_longest_ago():
    st, today = theme_tested_through()
    plan = cme.plan_round(st, examples.plan_options(), today)
    assert plan["block"]["theme"] == "ENDO"
    case = [it for it in plan["items"] if it["slot"] == "case"][0]
    assert (case["topic"], case["reason_code"], case["share"]) == ("ENDO-01", "revisit", "theme")
    # never a slot left to the author for an untested topic the theme no longer has
    assert not any(it["topic"] is None and it["domain"] == "ENDO" for it in plan["items"])
    # not the last round's case while another theme topic is there
    st["sessions"][-1]["case"] = {"topic": "ENDO-01"}
    case = [it for it in cme.plan_round(st, examples.plan_options(), today)["items"]][0]
    assert (case["slot"], case["topic"], case["reason_code"]) == ("case", "ENDO-02", "revisit")
