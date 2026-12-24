# SPDX-License-Identifier: MIT
"""Folio's settings: what is chosen goes into cme/prefs as the engine takes it (references/page_state.md
§7.1), one thing at a time, never from a copy or a failed read, and never lost while it waits. The engine's
side is in test_usage.py, test_spacing_presets.py, test_extras.py, test_learner_settings.py,
test_round_turns.py, test_timing.py, test_page.py and test_two_devices.py, on Folio."""

import copy
import json
import re

import pytest

import folio
from conftest import load_engine
from test_learner_settings import AIM, JOURNEY, NEW_AIM, NEW_JOURNEY
from test_page import STATE, store_with

cme = load_engine()
PREFS = "cme/prefs"
WAITS = "From your next round"
MIX = {
    "round": {"mcqs": 2, "focused": 1, "case": True},
    "base": "2020-01-01T10:00:00Z",
    "updated": "2020-03-06T08:00:00.000Z",
}
QUESTIONS = {"mcqs": 0, "focused": 2, "case": False}
CASE = {"mcqs": 0, "focused": 0, "case": True}
SAVE = {"click": "save"}


def settings(tmp_path, actions=(), prefs=None, state=STATE, page=True, db=True, **spec):
    n = len(list(tmp_path.glob("eng-*")))
    if db:
        spec["db"] = {PREFS: prefs} if prefs is not None else {}
    return folio.run(
        tmp_path,
        actions,
        store=store_with(tmp_path / ("eng-%d" % n), state, page),
        hash="preferences",
        **spec,
    )


def state(**config):
    st = copy.deepcopy(STATE)
    st["config"].update(config)
    return st


def learner(**profile):
    return dict(copy.deepcopy(STATE), profile=dict(STATE["profile"], **profile))


def saved(out):
    assert out["writes"] and set(out["writes"]) == {PREFS}
    return out["db"][PREFS]


def on(out, *ids):
    return [out["ids"][i]["checked"] for i in ids]


# ---- one of a few


@pytest.mark.parametrize(
    "key, to, value, engine",
    [
        ("usage", "us-economy", "economy", {"usage": "economy"}),
        ("spacing", "sp-focused", "focused", {"spacing_preset": "focused"}),
    ],
)
def test_a_choice_is_saved_beside_the_mix_and_the_engine_takes_it(tmp_path, key, to, value, engine):
    shown = settings(tmp_path)
    assert on(shown, "us-full", "us-economy", "sp-wide") == [True, False, True]
    assert shown["writes"] == [] and not shown.shown("save-bar")
    out = settings(tmp_path, [to], MIX)
    assert out.seen("save-status") == "Not saved yet." and out["writes"] == []
    out = settings(tmp_path, [to, SAVE], MIX)
    doc = saved(out)
    assert len(out["writes"]) == 1 and doc[key]["value"] == value
    assert cme.parse_stamp(doc[key]["updated"]) and {k: doc[k] for k in MIX} == MIX
    assert on(out, to) == [True] and out.seen(key + "-status") == WAITS
    took = cme.apply_prefs(cme.make_current(copy.deepcopy(STATE)), {key: doc[key]})
    assert engine.items() <= took.items()


def test_a_choice_made_later_in_a_chat_wins_and_an_older_one_does_not(tmp_path):
    usage = {"value": "economy", "updated": "2020-02-01T10:00:00Z"}
    for set_at, wins in (("2020-01-01T10:00:00Z", True), ("2020-03-01T10:00:00Z", False)):
        page = cme.page_doc(cme.make_current(copy.deepcopy(STATE)))
        page["settings"]["usage"]["set_at"] = set_at
        out = settings(tmp_path, prefs={"usage": usage}, page=page)
        assert on(out, "us-economy") == [wins] and bool(out.seen("usage-status")) == wins


def test_the_arrow_keys_choose(tmp_path):
    out = settings(tmp_path, [{"key": "ArrowDown", "on": "sp-wide"}])
    assert out["focus"] == "sp-balanced" and out.seen("save-status") == "Not saved yet."
    out = settings(tmp_path, [{"key": "ArrowUp", "on": "sp-wide"}, SAVE])
    assert saved(out)["spacing"]["value"] == "focused"


# ---- the round


def test_the_round_and_its_estimate_are_the_page_files(tmp_path):
    out = settings(tmp_path)
    assert [out["ids"][i]["value"] for i in ("n-mcq", "n-foc")] == ["2", "1"]
    assert on(out, "sw-case", "sw-two") == [True, False] and not out.shown("mix-b")
    assert (
        out.seen("mix-est") == "About 45 minutes with feedback. Your session length is 30 minutes."
    )
    page = cme.page_doc(cme.make_current(copy.deepcopy(STATE)))
    page["round"]["minutes"] = 77  # the page has no figure of its own
    assert "About 77 minutes" in settings(tmp_path, page=page).seen("mix-est")
    more = settings(tmp_path, [{"type": "n-foc", "value": "2"}])
    assert "About 55 minutes" in more.seen("mix-est")


def test_what_the_estimate_is_based_on_and_the_hint(tmp_path):
    page = cme.page_doc(cme.make_current(copy.deepcopy(STATE)))
    page["round"].update(timed_rounds=6, time_hint="HINT.")
    seen = settings(tmp_path, page=page).seen("mix-est")
    assert "with feedback, based on your last 6 rounds. Your session length" in seen
    assert seen.endswith("HINT.")
    page["round"].update(timed_rounds=1)
    assert "based on your last round." in settings(tmp_path, page=page).seen("mix-est")


def test_a_changed_round_reaches_the_engine_with_the_base_it_was_made_on(tmp_path):
    out = settings(
        tmp_path,
        [{"type": "n-mcq", "value": "3"}, SAVE],
        {"aim": {"text": NEW_AIM, "updated": "2020-03-06T08:00:00.000Z"}},
    )
    doc = saved(out)
    assert doc["round"] == {"mcqs": 3, "focused": 1, "case": True, "other": None}
    assert doc["base"] == "2020-01-01T10:00:00Z" and doc["aim"]["text"] == NEW_AIM
    assert out.seen("mix-status") == WAITS
    st = cme.make_current(copy.deepcopy(STATE))
    cme.apply_prefs(st, doc)
    assert st["config"]["mcqs"] == 3
    # a mix set in a chat since then: the page shows the ledger's
    old = settings(tmp_path, prefs=dict(doc, base="2019-01-01T10:00:00Z"))
    assert old["ids"]["n-mcq"]["value"] == "2" and not old.seen("mix-status")


@pytest.mark.parametrize("value", ["", "11", "-1", "2.5", "x"])
def test_a_number_out_of_range_is_not_saved_and_is_said(tmp_path, value):
    out = settings(tmp_path, [{"type": "n-mcq", "value": value}])
    assert "a whole number from 0 to 10" in out.seen("save-status")
    assert out["ids"]["save"]["disabled"] and out["ids"]["n-mcq"]["attrs"]["aria-invalid"] == "true"
    out = settings(tmp_path, [{"type": "n-mcq", "value": value}, {"type": "n-mcq", "value": "2"}])
    assert not out.shown("save-bar") and "aria-invalid" not in out["ids"]["n-mcq"]["attrs"]


def test_two_rounds_that_take_turns(tmp_path):
    out = settings(tmp_path, state=state(**QUESTIONS, other_round=CASE))
    est = out.seen("mix-est")
    assert "About 20 and 25 minutes with feedback, in turn" in est and "Next round: " in est
    assert out.shown("mix-b") and on(out, "sw-two", "sw-case-b") == [True, True]


def test_the_switch_adds_a_second_round_that_the_engine_takes(tmp_path):
    st = state(**dict(QUESTIONS, case=True))
    steps = ["sw-two", "sw-case", {"type": "n-foc-b", "value": "1"}, SAVE]
    out = settings(tmp_path, steps, state=st)
    other = {"mcqs": 0, "focused": 1, "case": False}  # it began as what the first leaves out
    doc = saved(out)
    assert doc["round"] == dict(QUESTIONS, other=other)
    assert "Next round" not in out.seen("mix-est")  # not known until a round has applied it
    st = cme.make_current(st)
    cme.apply_prefs(st, doc)
    assert cme.round_mixes(st)[1] == other


def test_two_rounds_alike_are_one_and_an_empty_one_cannot_be_saved(tmp_path):
    st = state(**QUESTIONS, other_round=CASE)
    alike = ["sw-case-b", {"type": "n-foc-b", "value": "2"}]
    assert "so every round is this one" in settings(tmp_path, alike, state=st).seen("mix-est")
    assert saved(settings(tmp_path, alike + [SAVE], state=st))["round"] == dict(
        QUESTIONS, other=None
    )
    out = settings(tmp_path, ["sw-case-b"], state=st)
    assert "for each round" in out.seen("save-status") and out["ids"]["save"]["disabled"]


def test_the_economy_mix_has_its_case_every_other_round(tmp_path):
    out = settings(tmp_path, state=state(usage="economy", set_by_learner=[]))
    assert on(out, "us-economy", "sw-two") == [True, True] and out.shown("mix-b")
    assert [out["ids"]["n-" + i]["value"] for i in ("mcq", "foc", "mcq-b", "foc-b")] == [
        "2",
        "1",
        "2",
        "1",
    ]
    assert sorted(on(out, "sw-case", "sw-case-b")) == [False, True]
    assert "Next round: " in out.seen("mix-est")


# ---- extras


def test_only_the_extras_changed_are_saved(tmp_path):
    st = state(usage="economy", set_by_learner=[])
    shown = settings(tmp_path, state=st)
    assert (
        on(shown, "sw-ex-flashcards", "sw-ex-listening", "sw-ex-hood", "sw-ex-basis") == [True] * 4
    )
    assert shown["ids"]["extras-input"]["value"] == "20"
    seen = shown.seen("extras")
    assert "10 to 15 minutes of review a day" in seen  # each with its cost
    more = shown.html("extras-more")
    assert "up to three episodes for each point you missed" in more
    out = settings(tmp_path, ["sw-ex-flashcards", SAVE], state=st)
    extras = saved(out)["extras"]
    assert set(extras) == {"flashcards", "updated"} and extras["flashcards"] is False
    assert out["ids"]["extras-input"]["disabled"] and out.seen("extras-status") == WAITS
    led = cme.make_current(copy.deepcopy(st))
    assert cme.apply_prefs(led, {"extras": extras}) == {"flashcards": False}
    out = settings(tmp_path, [{"type": "extras-input", "value": "60"}, SAVE], state=st)
    extras = saved(out)["extras"]
    assert set(extras) == {"cards_per_round", "updated"} and extras["cards_per_round"] == 60
    led = cme.make_current(copy.deepcopy(st))
    assert cme.apply_prefs(led, {"extras": extras}) == {"cards_per_round": 60}
    for bad in ("0", "101", "2.5", ""):
        out = settings(tmp_path, [{"type": "extras-input", "value": bad}], state=st)
        assert "from 1 to 100" in out.seen("save-status") and out["ids"]["save"]["disabled"]


def test_a_number_nobody_uses_any_more_does_not_hold_up_the_save(tmp_path):
    steps = [{"type": "extras-input", "value": "999"}, "sw-ex-flashcards", SAVE]
    extras = saved(settings(tmp_path, steps))["extras"]
    assert extras["flashcards"] is False and "cards_per_round" not in extras


def extras_after(tmp_path, theirs, page=True):
    put = {"put": PREFS, "data": {"extras": theirs}}
    steps = [put, {"type": "extras-input", "value": "20"}, SAVE]
    return saved(settings(tmp_path, steps, page=page))["extras"]


def test_an_extra_switched_on_another_device_stays_unless_overtaken(tmp_path):
    got = extras_after(tmp_path, {"listening": False, "updated": "2099-01-01T00:00:00Z"})
    assert got["listening"] is False and got["cards_per_round"] == 20
    page = cme.page_doc(cme.make_current(state(extras_set_at="2020-03-01T00:00:00Z")))
    got = extras_after(tmp_path, {"listening": False, "updated": "2020-02-01T00:00:00Z"}, page)
    assert "listening" not in got


def test_an_extra_put_back_as_the_ledger_has_it_leaves_the_document(tmp_path):
    waits = {"flashcards": False, "listening": False, "updated": "2099-01-01T00:00:00Z"}
    extras = saved(settings(tmp_path, ["sw-ex-flashcards", SAVE], {"extras": waits}))["extras"]
    assert set(extras) == {"listening", "updated"} and extras["listening"] is False


def test_a_switch_put_back_is_no_change_and_is_not_remembered(tmp_path):
    out = settings(tmp_path, ["sw-ex-hood", "sw-ex-hood", "us-economy", "us-full"])
    assert not out.shown("save-bar") and "cme-settings-draft" not in out["storage"]


# ---- the two paragraphs


def test_the_paragraphs_and_their_labels(tmp_path):
    st = learner(
        journey=JOURNEY,
        journey_label="senior attending",
        aim=AIM,
        aim_tags=["keep up to date", "teach"],
    )
    out = settings(tmp_path, state=st)
    assert out["ids"]["lvl-text"]["text"] == JOURNEY and out.seen("aim-text") == AIM
    assert out.seen("lvl-label") == "Read as: senior attending"
    assert out.seen("aim-label") == "Read as: keep up to date, teach"
    assert not out.shown("lvl-box") and not out.shown("aim-box")
    out = settings(tmp_path, ["aim-edit"], state=st)
    assert out.shown("aim-box") and not out.shown("lvl-box") and out["focus"] == "aim-input"
    assert out["ids"]["aim-input"]["value"] == AIM and out["writes"] == []


def test_the_page_asks_the_same_two_questions_as_setup(tmp_path):
    out = settings(tmp_path, ["lvl-edit", "aim-edit"])
    assert out.seen("lvl-q") == cme.JOURNEY_QUESTION and out.seen("aim-q") == cme.AIM_QUESTION


def test_a_new_paragraph_is_saved_and_the_engine_takes_it(tmp_path):
    st = learner(journey=JOURNEY, journey_label="senior attending", aim=AIM, aim_tags=["teach"])
    out = settings(
        tmp_path, ["lvl-edit", {"type": "lvl-input", "value": NEW_JOURNEY + "  "}, SAVE], MIX, st
    )
    doc = saved(out)
    assert doc["journey"]["text"] == NEW_JOURNEY and cme.parse_stamp(doc["journey"]["updated"])
    assert {k: doc[k] for k in MIX} == MIX and "aim" not in doc
    assert out.seen("lvl-text") == NEW_JOURNEY and not out.shown("lvl-box")
    assert out.seen("lvl-label") == "From your next round"
    st = {
        "config": dict(MIX["round"], round_set_at=MIX["base"]),
        "profile": {"journey": JOURNEY, "journey_label": "x"},
    }
    assert cme.apply_prefs(st, doc) == {"journey": "updated"}
    assert st["profile"]["journey"] == NEW_JOURNEY and st["profile"]["journey_label"] is None


def test_an_empty_paragraph_is_not_saved(tmp_path):
    out = settings(
        tmp_path, ["aim-edit", {"type": "aim-input", "value": " "}], state=learner(aim=AIM)
    )
    assert (
        out.seen("save-status") == "Write a few sentences first." and out["ids"]["save"]["disabled"]
    )
    assert settings(tmp_path).seen("aim-text") == "Not described yet."


def test_cancelling_a_paragraph_asks_before_it_throws_words_away(tmp_path):
    write = ["aim-edit", {"type": "aim-input", "value": NEW_AIM}, "aim-edit"]
    st = learner(aim=AIM)
    out = settings(tmp_path, write + ["dialog-no"], state=st)
    assert out["ids"]["aim-input"]["value"] == NEW_AIM and out.shown("aim-box")
    out = settings(tmp_path, write + ["dialog-yes"], state=st)
    assert out.seen("aim-text") == AIM and not out.shown("save-bar")
    assert not settings(tmp_path, ["aim-edit", "aim-edit"], state=st).shown("aim-box")


# ---- saving


MINE = {"journey": {"text": "I am one", "updated": "2020-03-06T10:00:00Z"}}


def test_a_save_keeps_what_another_device_saved_meanwhile(tmp_path):
    theirs = dict(MINE, **MIX)
    out = settings(tmp_path, [{"put": PREFS, "data": theirs}, "us-economy", SAVE], MINE)
    doc = saved(out)
    assert doc["round"] == MIX["round"] and doc["journey"] == MINE["journey"]
    assert doc["usage"]["value"] == "economy"


def test_one_button_saves_all_one_thing_after_another(tmp_path):
    steps = ["us-economy", "sp-focused", "sw-ex-hood", {"type": "n-mcq", "value": "4"}]
    out = settings(tmp_path, steps + [{"click": "save", "wait": 300}], latency=20)
    doc = saved(out)
    assert len(out["writes"]) == 4 and doc["round"]["mcqs"] == 4
    assert (doc["usage"]["value"], doc["spacing"]["value"]) == ("economy", "focused")
    assert doc["extras"]["under_the_hood"] is False
    assert out["storage"].get("cme-settings-draft") is None and not out.shown("save-acts")


def test_two_taps_on_save_write_once(tmp_path):
    out = settings(
        tmp_path, ["us-economy", {"click": ["save", "save"], "wait": 200}], latency=20, strict=False
    )
    assert out["writes"] == [PREFS]


def test_what_is_changed_while_a_save_runs_is_not_taken_for_saved(tmp_path):
    steps = [
        {"type": "n-mcq", "value": "3"},
        {"click": "save", "wait": 25},
        {"type": "n-mcq", "value": "5"},
        {"wait": 200},
    ]
    out = settings(tmp_path, steps, latency=20)
    assert out["db"][PREFS]["round"]["mcqs"] == 3
    assert out["ids"]["n-mcq"]["value"] == "5" and out.seen("save-status") == "Not saved yet."


@pytest.mark.parametrize("broken", [{"db": "down"}, {"unreadable": PREFS}])
def test_a_save_that_cannot_read_the_settings_first_changes_nothing(tmp_path, broken):
    well = {"db": "up"} if "db" in broken else {"readable": PREFS}
    steps = ["us-economy", broken, SAVE]
    out = settings(tmp_path, steps, MINE)
    assert out["db"][PREFS] == MINE and out.seen("save-status").startswith("Could not save.")
    assert on(out, "us-economy") == [True]  # what was chosen is still there
    doc = saved(settings(tmp_path, steps + [well, SAVE], MINE))
    assert doc["journey"] == MINE["journey"] and doc["usage"]["value"] == "economy"


def test_a_save_never_answered_is_given_up_and_blocks_nothing(tmp_path):
    steps = [{"hang": "set"}, "us-economy", {"click": "save", "wait": 11000}]
    assert settings(tmp_path, steps).seen("save-status").startswith("Could not save.")
    out = settings(tmp_path, steps + [{"hang": None}, "sp-focused", SAVE])
    assert saved(out)["spacing"]["value"] == "focused" and out["db"][PREFS]["usage"]


def test_a_kept_copy_of_the_settings_is_no_reading(tmp_path):
    steps = [{"online": False}, {"cached": {}}, "us-economy", {"click": "save", "wait": 2000}]
    out = settings(tmp_path, steps, MINE)
    assert out["db"][PREFS] == MINE and out.seen("save-status").startswith("Could not save.")


def test_where_every_answer_is_a_copy_a_save_still_goes_through(tmp_path):
    steps = [{"cached": {}}, "us-economy", {"click": "save", "wait": 2000}]
    assert saved(settings(tmp_path, steps, {}))["usage"]["value"] == "economy"


# ---- an edit is never lost


def test_an_edit_waits_when_the_learner_leaves_the_view(tmp_path):
    leave = ["us-economy", {"go": "#reviews"}]
    out = settings(tmp_path, leave)
    assert "changes that are not saved yet" in out.seen("notice")
    out = settings(tmp_path, leave + [{"press": "Open settings"}])
    assert on(out, "us-economy") == [True] and out.seen("save-status") == "Not saved yet."
    assert not out.seen("notice") and out["writes"] == []
    assert not settings(tmp_path, [{"go": "#reviews"}]).seen("notice")


@pytest.mark.parametrize("how", ["reload", "hot"])
def test_an_edit_outlives_the_page(tmp_path, how):
    write = ["aim-edit", {"type": "aim-input", "value": NEW_AIM}, "sw-two", {how: True}]
    out = settings(tmp_path, write, hot=True, storage=False if how == "hot" else {})
    assert out["ids"]["aim-input"]["value"] == NEW_AIM and out.shown("aim-box")
    assert on(out, "sw-two") == [True] and out.seen("save-status") == "Not saved yet."


def test_an_old_or_damaged_draft_is_let_go(tmp_path):
    draft = {"usage": "economy"}
    old = json.dumps({"at": 1577836800000, "draft": draft})
    for text in (old, "[", json.dumps({"at": 4e12, "draft": {"usage": "x", "mix": 3, "aim": 7}})):
        out = settings(tmp_path, storage={"cme-settings-draft": text})
        assert not out.shown("save-bar") and on(out, "us-full") == [True]


def test_undo_puts_everything_back(tmp_path):
    out = settings(tmp_path, ["us-economy", {"type": "n-mcq", "value": "9"}, "save-undo"])
    assert on(out, "us-full") == [True] and out["ids"]["n-mcq"]["value"] == "2"
    assert not out.shown("save-bar") and out["writes"] == []
    write = ["aim-edit", {"type": "aim-input", "value": NEW_AIM}, "save-undo", "dialog-no"]
    assert settings(tmp_path, write)["ids"]["aim-input"]["value"] == NEW_AIM


def test_a_newer_page_file_leaves_what_is_being_typed(tmp_path):
    page = cme.page_doc(cme.make_current(copy.deepcopy(STATE)))
    page["round"].update(mix={"mcqs": 7, "focused": 1, "case": True}, set_at="2026-12-22T09:00:00Z")
    write = ["aim-edit", {"type": "aim-input", "value": NEW_AIM}]
    away = [
        {"visibility": "hidden", "wait": 40000},
        {"publish": "data/page.json", "data": page},
        {"visibility": "visible"},
    ]
    out = settings(tmp_path, write + away)
    assert out["ids"]["aim-input"]["value"] == NEW_AIM and out["focus"] == "aim-input"
    assert out["ids"]["n-mcq"]["value"] == "7"


# ---- a view that cannot save


def test_without_a_database_the_settings_are_shown_and_a_chat_changes_them(tmp_path):
    out = settings(tmp_path, db=False, state=learner(journey=JOURNEY, journey_label="fellow"))
    assert "ask your assistant" in out.seen("set-lead") and not out.shown("save-bar")
    assert out["ids"]["lvl-text"]["text"] == JOURNEY and "fellow" in out.seen("lvl-label")
    assert not out.shown("lvl-edit") and not out.shown("aim-edit")
    for i in ("n-mcq", "sw-case", "us-economy", "sp-focused", "sw-ex-hood", "extras-input"):
        assert out["ids"][i]["disabled"], i
    assert not out["ids"]["look-night"]["disabled"]


def test_a_database_that_answers_late_still_takes_a_change(tmp_path):
    late = [{"wait": 11000}]
    out = settings(tmp_path, late, dbLate=20000)
    assert "cannot save settings" in out.seen("set-lead")
    out = settings(tmp_path, late + [{"wait": 10000}, "us-economy", SAVE], dbLate=20000)
    assert saved(out)["usage"]["value"] == "economy"


# ---- the rest of the view


def test_what_is_changed_in_a_chat_is_listed(tmp_path):
    seen = settings(tmp_path).seen("settings")
    for shown in (
        "30 minutes",
        "3 sessions a week",
        "UK",
        "SI, gases in kPa",
        "Geriatrics",
        "Dr Example",
    ):
        assert shown in seen, shown
    assert "generation" not in seen and "S0004" not in seen


def test_the_look_is_chosen_at_once_and_kept_here(tmp_path):
    out = settings(tmp_path, ["look-night"])
    assert out["storage"]["cme-look"] == '"night"' and not out.shown("save-bar")
    assert out["writes"] == [] and 'data-look="night"' in out["text"]
    out = settings(tmp_path, ["look-device"], storage={"cme-look": '"night"'})
    assert "cme-look" not in out["storage"] and 'data-look="night"' not in out["text"]


def test_websites_to_add_are_listed_each_with_its_own_copy(tmp_path):
    assert "sites" not in settings(tmp_path)["ids"]
    page = cme.page_doc(cme.make_current(copy.deepcopy(STATE)))
    page["websites"] = ["www.alpha-society.org", "*.gamma-journal.com", "<img src=x>", 7]
    out = settings(tmp_path, ["site-copy-1"], page=page)
    assert out["copied"] == ["*.gamma-journal.com"]
    html = out.html("sites")
    assert html.count("<code") == 2 and "<img" not in html and "&lt;img" not in html
    assert 'aria-label="Copy www.alpha-society.org"' in html and "Allowed websites" in html
    out = settings(tmp_path, ["site-copy-1"], page=page, clipboard="refuse")
    assert out["selected"] == "*.gamma-journal.com"


def test_your_tools_are_there_for_those_who_have_them(tmp_path):
    assert "tools" not in settings(tmp_path)["ids"]
    slug = "0b4e1a2c-1111-2222-3333-444455556666"
    st = state(claims_first=True, claims_signing=slug)
    st["profile"].update(
        library="learner/cme-library",
        tools={
            "tasks": [{"name": "Overnight <b>prep</b>", "when": "daily 03:10", "needs_mac": True}]
        },
    )
    out = settings(tmp_path, [{"click": "#tools summary"}], state=st)
    pages, repos = out.html("tl-pages"), out.html("tl-repos")
    assert 'href="https://claude.ai/artifact/%s"' % slug in pages and "This page" in pages
    assert 'href="https://github.com/learner/cme-library"' in repos
    assert re.search(r"Claims first\s+On", out.seen("tl-settings"))
    tasks = out.seen("tl-tasks")
    assert (
        "Overnight <b>prep</b>" in tasks
        and "daily 03:10" in tasks
        and "Needs your computer on" in tasks
    )
    assert "quiz me" in out.seen("tl-say") and "no re-reading" in out.seen("tl-say")


def test_your_tools_link_only_https(tmp_path):
    page = cme.page_doc(cme.make_current(copy.deepcopy(STATE)))
    page["tools"] = {
        "pages": [{"name": "Bad", "what": "x", "link": "javascript:alert(1)", "where": "w"}],
        "repos": [],
        "settings": [],
        "tasks": [],
        "say": [],
    }
    out = settings(tmp_path, [{"click": "#tools summary"}], page=page)
    assert "Bad" in out["seen"] and "javascript:" not in out.html("tools")
    assert "None noted yet" in out.seen("tools")


def test_the_icon_on_a_phone(tmp_path):
    out = settings(tmp_path, [{"click": "#phone-ios summary"}])
    seen = out.seen("phone")
    assert "Shortcuts" in seen and "Copy the request" in seen and "Copy the page's link" not in seen
    page = cme.page_doc(cme.make_current(copy.deepcopy(STATE)))
    page["link"] = "https://claude.ai/artifact/x"
    out = settings(
        tmp_path,
        [{"press": "Copy the page's link"}, {"press": "Copy the link to your cards"}],
        page=page,
    )
    assert out["copied"] == ["https://claude.ai/artifact/x", "https://claude.ai/artifact/x#cards"]


def test_an_app_on_this_computer_only_where_it_is_offered(tmp_path):
    assert not settings(tmp_path).shown("desktop")
    assert not settings(tmp_path, desktop="unavailable").shown("desktop")
    out = settings(tmp_path, desktop="available")
    assert out.seen("desktop") == "Install as an app on this computer"
    out = settings(tmp_path, ["desktop-install"], desktop="available")
    assert "installed as an app" in out.seen("desktop")


def test_a_store_from_before_the_page_file_has_the_settings_it_can(tmp_path):
    out = folio.run(
        tmp_path, extra={"data/index.json": {"sessions": []}}, hash="preferences", db={}
    )
    assert out["h1"] == ["Settings"] and out.shown("look") and "mix" not in out["ids"]


# ---- finding one's way, and names


def test_the_top_leads_to_every_part_that_is_there(tmp_path):
    out = settings(tmp_path, downloads=True)
    links = re.findall(r'data-place="(\w+)">([^<]+)<', out.html("places"))
    assert ("data", "Backup") in links and ("phone", "Phone icon") in links
    assert not {"sites", "tools"} & {k for k, _ in links}  # not for this learner
    for part, name in links:
        got = settings(tmp_path, [{"press": name, "in": "places"}], downloads=True)
        assert got["focus"] == part + "-h", part
    assert '"data"' not in settings(tmp_path).html("places")  # this view cannot save files


def test_a_hint_is_one_line_and_the_rest_is_there_when_asked_for(tmp_path):
    out = settings(tmp_path)
    hints = re.findall(r'<span class="hint">(.*?)</span>', out.html("preferences-root"))
    assert len(hints) >= 12 and all(len(h) < 42 for h in hints), [h for h in hints if len(h) > 41]
    assert "Claude Opus 5.5" not in out["seen"]
    out = settings(tmp_path, [{"click": "#usage-more summary"}])
    assert "Claude Opus 5.5 or above" in out.seen("usage-more")


def test_after_a_save_the_focus_stays_with_what_was_changed(tmp_path):
    out = settings(tmp_path, ["us-economy", SAVE])
    assert out["focus"] == "usage-h"
    out = settings(tmp_path, ["us-economy", "sw-ex-hood", {"db": "down"}, SAVE])
    assert out["focus"] == "save"  # nothing was saved: the button is still there


def test_areas_are_named_and_never_coded(tmp_path):
    page = cme.page_doc(cme.make_current(copy.deepcopy(STATE)))
    page["settings"].update(emphasis={"RENAL": 1.5, "ZZZ": 2}, self_ratings={"CARD": 3})
    names = {
        "areas": [
            {"id": "RENAL", "name": "Nephrology & Electrolytes", "topics": []},
            {"id": "CARD", "name": "Cardiology"},
        ]
    }
    out = folio.run(tmp_path, page=page, blueprint=names, hash="preferences")
    seen = out.seen("settings")
    assert "Nephrology and electrolytes ×1.5" in seen and "Cardiology 3" in seen
    for code in ("RENAL", "ZZZ", "CARD"):
        assert code not in seen
    seen = folio.run(tmp_path, page=page, hash="preferences").seen("settings")
    assert "Some areas" in seen and "RENAL" not in seen


def test_the_claims_bank_says_where_it_is_how_full_and_what_was_chosen_on_signing(tmp_path):
    assert "bank" not in settings(tmp_path)["ids"]
    st = state(claims_first=True, claims_bank="page")
    out = settings(tmp_path, state=st)
    seen = re.sub(r"\s+", " ", out.seen("bank"))
    assert "Where it is On this page" in seen and "None yet: it starts empty" in seen
    assert "How full Less than 1%" in seen and "Signing Off" in seen and "Waiting" not in seen
    assert "not checked by a physician" in seen and "GitHub" not in seen
    assert "Set%20up%20signing%20on%20my%20page" in out.html("bank")
    page = cme.page_doc(cme.make_current(st))
    page["bank"].update(claims=26000, full=104, waiting=2, signing="page", reminder_days=7)
    page["bank"].update(signing_on=True)
    seen = re.sub(r"\s+", " ", settings(tmp_path, page=page).seen("bank"))
    assert "26,000" in seen and "can move to GitHub" in seen and "New claims go in when" in seen
    assert "On, in the Signing view" in seen and "At most every 7 days" in seen
    assert "No physician has checked one unless you signed it" in seen
    page["bank"].update(signing_on=False)
    assert "Not on yet" in settings(tmp_path, page=page).seen("bank")
    page["bank"].update(signing=None, can_sign=False)  # a folder: nothing to sign on, none offered
    assert "Set%20up%20signing" not in settings(tmp_path, page=page).html("bank")
    page["bank"].update(signing="page", signing_on=True)
    page["bank"].update(repo="ann/<b>bank</b>", claims=None, full=None, reminder_days=0)
    out = settings(tmp_path, page=page)
    assert "<b>bank" not in out.html("bank") and "Counted in the repository" in out.seen("bank")
    assert re.search(r"Reminders to sign\s+Never", out.seen("bank"))
