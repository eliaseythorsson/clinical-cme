"""The load step (issue #83): one ledger per era an older engine wrote goes in, a current ledger
comes out. The era ledgers in tests/fixtures/ledgers/eras/ are synthetic and frozen (tests/fixtures/ledgers/build.py
--era made them from the `new_state` of the engine of each era); the current ledger each becomes
is saved in eras/expected/. Only the eras the engine still reads have one: a ledger from before
7.0 is refused (issue #135), as the tests at the end show. To accept a deliberate change to the
load step:

    CME_UPDATE_EXPECTED=1 python3 -m pytest -q tests/test_eras.py

and review the diff of tests/fixtures/ledgers/eras/expected/ like any other change."""

import copy
import json
import os

import pytest

from conftest import Work
from examples import cme

ERAS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "ledgers", "eras")
ERAS = ("7_0", "newer")
UPDATE = os.environ.get("CME_UPDATE_EXPECTED") == "1"
TODAY = "2026-01-27"


def raw(era):
    with open(os.path.join(ERAS_DIR, era + ".json"), encoding="utf-8") as fh:
        return json.load(fh)


def expected_path(era):
    return os.path.join(ERAS_DIR, "expected", era + ".json")


eras = pytest.mark.parametrize("era", ERAS)


@eras
def test_old_ledger_in_current_ledger_out(era):
    st = cme.make_current(raw(era))
    if UPDATE:
        os.makedirs(os.path.dirname(expected_path(era)), exist_ok=True)
        with open(expected_path(era), "w", encoding="utf-8") as fh:
            json.dump(st, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
    with open(expected_path(era), encoding="utf-8") as fh:
        assert st == json.load(fh), (
            "%s: see tests/test_eras.py for how to accept a deliberate change" % era
        )
    # the declared shape, all of it, and nothing that does not fit it
    assert [k for k, _, _ in cme.LEDGER_SHAPE if k not in st] == []
    assert set(cme.DEFAULT_CONFIG) <= set(st["config"]) and set(cme.DEFAULT_PROFILE) <= set(
        st["profile"]
    )
    assert set(cme.empty_agg()) <= set(st["agg"])
    assert cme.shape_problems(st) == []
    # reading is not a write; the step is a no-op on what it gives
    assert st["gen"] == raw(era)["gen"]
    assert cme.make_current(copy.deepcopy(st)) == st
    assert cme.upgrades_needed(st) == []


@eras
def test_every_era_is_read_by_the_commands(era, tmp_path):
    w = Work(tmp_path)
    w.write_ledger(raw(era))
    status = w.open(today=TODAY)
    assert status["ok"] is True and status["round"]["minutes"]
    assert w.run_json("validate", "--work", w.path)["problems"] == []
    r = w.run("--today", TODAY, "start", "--work", w.path, ok=False)
    if era == "newer":
        assert r.returncode != 0 and "update the plugin" in json.loads(r.stdout)["error"]
        assert status["newer_version"]["ledger"] == "99.0.0"
        return
    out = json.loads(r.stdout)
    assert out["plan"]["case"] in (0, 1) and out["plan"]["estimated_minutes"] > 0
    assert out["speed_settings_new"] is False
    # every era is from before the spacing presets (#200): told once what its spacing now is
    assert out["spacing_new"].startswith("Spacing is now Wide: ")
    assert out["spacing"]["preset"] == "wide" and out["spacing"]["own"] == []
    # the first write stores the current ledger, stamped
    w.run("--today", TODAY, "settings", "--work", w.path, "--config", '{"reminders": false}')
    written = w.read_json("publish", "data", "state.json")
    assert written["skill_version"] == cme.SKILL_VERSION and cme.upgrades_needed(written) == []
    assert written["ledger_format"] == cme.LEDGER_FORMAT  # format 0 (none) is written as 1
    assert cme.shape_problems(written) == []


def test_a_7_0_ledger_is_left_as_it_is_but_for_what_came_after_it():
    old = raw("7_0")
    old["profile"]["library"] = None  # where a library of their own is kept (issue #245): none
    old["profile"]["tools"] = None  # the scheduled tasks the page lists (issue #439): none
    old["config"]["guideline_sweeps"] = (
        "custom"  # which guideline tags are swept per learner (issue #91)
    )
    # the usage setting (issue #93): full, and the mix the learner chose at setup is theirs
    old["config"].update(
        usage="full", usage_set_at=None, set_by_learner=["mcqs", "focused", "case"]
    )
    old["config"]["figures"] = True  # links to figures of visual findings (issue #95): on
    # the extras (issue #113): missing, so on, as the usage preset has them; never set by the learner
    old["config"].update(
        flashcards=True, under_the_hood=True, basis_questions=True, extras_set_at=None
    )
    old["config"]["cards_per_round"] = 40  # the round's card budget (issue #203): the default
    old["config"]["claims_inbox"] = None  # the claims inbox (issue #426): none
    # the spacing presets (issue #200): the default preset, Wide; the old default ladder it holds
    # stays as stored and reads as the preset's (no upgrade step, ADR 0026)
    old["config"].update(spacing_preset="wide", spacing_preset_set_at=None)
    old["config"]["claims_first"] = False  # claims first (issue #398): off
    old["config"]["claims_reread"] = True  # bank claims read again (issue #422): on
    old["config"]["claims_signing"] = None  # the owner's signing page (issue #427): none
    old["config"]["signing_reminder_days"] = None  # reminders to sign (issue #841): the default
    old["config"]["signed_only"] = False  # signatures required (issue #840): no
    old["config"]["unsigned_cards"] = False  # unsigned cards in the deck (issue #756): off
    old["config"]["claims_bank"] = None  # a claims bank of one's own (issue #837): none named
    old["config"]["spotify"] = False  # episodes saved to Spotify (issue #817): off
    # the websites (issue #597): never checked, and the reminder not declined
    old["config"].update(websites=None, websites_reminder=True)
    assert cme.upgrades_needed(raw("7_0")) == ["set_by_learner"]
    assert cme.make_current(raw("7_0")) == dict(
        old,
        skill_version=cme.SKILL_VERSION,
        ledger_format=cme.LEDGER_FORMAT,
    )


def test_a_newer_ledger_is_filled_for_reading_and_nothing_else():
    old = raw("newer")
    st = cme.make_current(copy.deepcopy(old))
    assert (
        st["skill_version"] == "99.0.0" and st["ledger_format"] == 2 and cme.newer_engine(st) == 2
    )
    assert st["config"]["a_setting_from_the_future"] is True
    assert st["profile"].pop("utc_offset") is None  # filled for reading (issue #84)
    assert st["profile"].pop("library") is None  # filled for reading (issue #245)
    assert st["profile"].pop("tools") is None  # filled for reading (issue #439)
    assert st["config"].pop("guideline_sweeps") == "custom"  # filled for reading (issue #91)
    assert [st["config"].pop(k) for k in ("usage", "usage_set_at", "set_by_learner")] == [
        "full",
        None,
        [],
    ]
    assert st["config"].pop("figures") is True  # filled for reading (issue #95)
    assert [
        st["config"].pop(k)
        for k in ("flashcards", "under_the_hood", "basis_questions", "extras_set_at")
    ] == [True, True, True, None]  # filled for reading (issue #113)
    assert st["config"].pop("cards_per_round") == 40  # filled for reading (issue #203)
    assert st["config"].pop("claims_inbox") is None  # filled for reading (issue #426)
    assert [st["config"].pop(k) for k in ("spacing_preset", "spacing_preset_set_at")] == [
        "wide",
        None,
    ]  # filled for reading (issue #200); the ladder it holds stays, no upgrade step runs
    assert st["config"].pop("claims_first") is False  # filled for reading (issue #398)
    assert st["config"].pop("claims_reread") is True  # filled for reading (issue #422)
    assert st["config"].pop("claims_signing") is None  # filled for reading (issue #427)
    assert st["config"].pop("signing_reminder_days") is None  # filled for reading (issue #841)
    assert st["config"].pop("signed_only") is False  # filled for reading (issue #840)
    assert st["config"].pop("unsigned_cards") is False  # filled for reading (issue #756)
    assert st["config"].pop("claims_bank") is None  # filled for reading (issue #837)
    assert st["config"].pop("spotify") is False  # filled for reading (issue #817)
    assert [st["config"].pop(k) for k in ("websites", "websites_reminder")] == [
        None,
        True,
    ]  # filled for reading (issue #597): never checked
    assert {k: v for k, v in st.items() if k not in ("positions", "mappings")} == old


def test_a_null_setting_reads_as_the_engine_has_always_read_it():
    st = raw("7_0")  # stamped 7.0.0; a load would stamp it with this engine's version
    for k in cme.DEFAULT_CONFIG:
        st["config"][k] = None
    st["profile"]["specialty"] = "  "
    st["config"]["review_interval_days"] = 0
    cme.make_current(st)
    cfg = st["config"]
    assert (cfg["mcqs"], cfg["focused"], cfg["case"], cfg["new_topics_per_round"]) == (
        0,
        0,
        False,
        0,
    )
    assert cfg["listening"] is True and cfg["figures"] is True and cfg["helpers"] is False
    assert (
        cfg["flashcards"] is True
        and cfg["under_the_hood"] is True
        and cfg["basis_questions"] is True
    )
    assert cfg["extras_set_at"] is None and cfg["evidence_ladder"] is False
    assert (
        cfg["session_minutes"] == 20
        and cfg["review_interval_days"] == 42
        and cfg["round_set_at"] is None
    )
    assert cfg["guideline_region"] == cme.DEFAULT_CONFIG["guideline_region"]
    assert st["profile"]["specialty"] == cme.DEFAULT_PROFILE["specialty"]


def test_validate_reports_what_does_not_fit_the_declared_shape(tmp_path, capsys):
    st = raw("7_0")
    st["config"]["mcqs"] = "three"
    st["config"]["helpers"] = 1
    st["profile"]["aim_tags"] = "exam"
    st["blocks"] = {}
    st["unreflected"] = "S0042"
    path = str(tmp_path / "state.json")
    cme.save_json(st, path)
    assert cme.main(["validate", path]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and out["upgrades"] == ["set_by_learner"]
    for part in (
        "config.mcqs is str",
        "config.helpers is int, not bool",
        "profile.aim_tags is str",
        "blocks is dict, not list",
        "unreflected names session S0042",
    ):
        assert any(p.startswith(part) for p in out["problems"]), part


def test_new_state_is_the_declared_shape():
    st = cme.new_state(cme.parse_date("2026-01-05"))
    assert [k for k, _, _ in cme.LEDGER_SHAPE] == list(st)
    assert cme.shape_problems(st) == [] and st["review"]["period_start"] == "2026-01-05"
    assert cme.make_current(copy.deepcopy(st)) == st


def test_settings_read_a_null_length_as_the_load_step_does_and_refuse_zero(work):
    work.init()
    work.open(today="2026-11-02")
    out = work.run_json(
        "--today",
        "2026-11-02",
        "settings",
        "--work",
        work.path,
        "--config",
        '{"session_minutes": null}',
    )
    assert out["config"]["session_minutes"] == 20
    assert work.read_json("publish", "data", "state.json")["config"]["session_minutes"] == 20
    for bad in ("0", "-5", '""', "true"):
        r = work.run(
            "--today",
            "2026-11-02",
            "settings",
            "--work",
            work.path,
            "--config",
            '{"session_minutes": %s}' % bad,
            ok=False,
        )
        assert (
            r.returncode != 0
            and "session_minutes must be a positive number" in json.loads(r.stdout)["error"]
        )
    assert work.read_json("publish", "data", "state.json")["config"]["session_minutes"] == 20


@pytest.mark.parametrize("key", ["listening", "evidence_ladder"])
def test_settings_refuse_a_null_on_off_setting(work, key):
    work.init()
    work.open(today="2026-11-02")
    r = work.run(
        "--today",
        "2026-11-02",
        "settings",
        "--work",
        work.path,
        "--config",
        '{"%s": null}' % key,
        ok=False,
    )
    assert r.returncode != 0 and "must be true or false" in json.loads(r.stdout)["error"]


# ---------------------------------------------------------------- a ledger from before 7.0 (issue #135)


def before_7_0(stamp):
    """The 7.0 era ledger as an engine from before 7.0 left it: stamped `stamp` (None: no stamp,
    as before 6.0), with no ledger format."""
    st = raw("7_0")
    if stamp is None:
        st.pop("skill_version")
    else:
        st["skill_version"] = stamp
    return st


@pytest.mark.parametrize("stamp", [None, "4.3.0", "6.0.0", "6.9.9", "not a version", " "])
def test_a_ledger_from_before_7_0_is_refused_in_one_line(stamp):
    with pytest.raises(cme.CmeError) as e:
        cme.make_current(before_7_0(stamp))
    line = str(e.value)
    assert "\n" not in line and "from before 7.0" in line and "no longer reads" in line
    assert "Nothing was written" in line
    if stamp in ("4.3.0", "6.0.0", "6.9.9"):
        assert "version %s of the skill" % stamp in line


@pytest.mark.parametrize("stamp", ["7.0.0", "7.0", "7.2.0", "8.0.0", cme.SKILL_VERSION])
def test_a_ledger_from_7_0_on_is_read(stamp):
    assert cme.make_current(before_7_0(stamp))["skill_version"] == cme.SKILL_VERSION


def test_a_ledger_with_a_format_is_never_too_old():
    """The ledger format came with 8.0 (issue #136): a ledger that has one is read, whatever its stamp."""
    st = before_7_0(None)
    st["ledger_format"] = cme.LEDGER_FORMAT
    assert cme.make_current(st)["ledger_format"] == cme.LEDGER_FORMAT


@pytest.mark.parametrize("stamp", [None, "6.0.0"])
def test_every_command_refuses_a_ledger_from_before_7_0_and_writes_nothing(stamp, tmp_path):
    w = Work(tmp_path)
    w.write_ledger(before_7_0(stamp))
    stored = w.read_ledger()
    for args in (
        ("--today", TODAY, "open", "--work", w.path, "--store", w.store()),
        ("--today", TODAY, "start", "--work", w.path, "--store", w.store()),
        ("validate", w.ledger),
    ):
        r = w.run(*args, ok=False)
        assert r.returncode != 0, args
        assert "from before 7.0" in json.loads(r.stdout)["error"], args
    assert w.read_ledger() == stored
    assert not os.path.exists(w.pub("data", "state.json"))
