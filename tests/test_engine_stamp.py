"""The engine stamp and the ledger format (issue #83 step 1, issue #136, ADR 0021): every write
stamps the release and the ledger format; a ledger of a newer format is read but not written, and
one from a newer release of the same format is written as usual."""

import json
import os
import re
import shutil
from pathlib import Path

import pytest

from conftest import ANSWERS, ROUND, SEALED_CASE, SEALED_QUESTIONS, engine_source

_ENGINE = engine_source()
SKILL_VERSION = re.search(r'^SKILL_VERSION = "([^"]+)"', _ENGINE, re.M).group(1)
LEDGER_FORMAT = int(re.search(r"^LEDGER_FORMAT = (\d+)$", _ENGINE, re.M).group(1))

NEWER = "99.0.0"
NEWER_FORMAT = LEDGER_FORMAT + 1
UNSET = object()


def stamp(work, version, fmt=UNSET):
    """Stamp the stored ledger as another engine would have: `version` its release (None: no
    stamp), `fmt` its ledger format (None: none; by default a newer release is of a newer format,
    so that it is refused, and any other keeps the format it has)."""
    st = work.read_ledger()
    if version is None:
        st.pop("skill_version", None)
    else:
        st["skill_version"] = version
    if fmt is UNSET:
        fmt = NEWER_FORMAT if version == NEWER else st.get("ledger_format")
    if fmt is None:
        st.pop("ledger_format", None)
    else:
        st["ledger_format"] = fmt
    work.write_ledger(st)


def error(r):
    assert r.returncode != 0
    return json.loads(r.stdout)["error"]


def test_every_write_stamps_the_engine_version_and_the_ledger_format(work):
    work.init()
    assert work.read_ledger()["skill_version"] == SKILL_VERSION
    assert work.read_ledger()["ledger_format"] == LEDGER_FORMAT == 1  # a new ledger: format 1
    stamp(work, "7.0.0", None)  # a ledger from before the format: older, written as usual
    work.open(today="2026-11-02")
    work.run(
        "--today", "2026-11-02", "settings", "--work", work.path, "--config", '{"lab_units": "SI"}'
    )
    written = work.read_json("publish", "data", "state.json")
    assert written["skill_version"] == SKILL_VERSION and written["ledger_format"] == LEDGER_FORMAT


@pytest.mark.parametrize("older", ["7.0.0", "7.2.0", "8.0"])
def test_an_older_ledger_is_written(work, older):
    """A ledger without a format (every engine before #136) reads as format 0 and is written as 1.
    One from before 7.0 is refused (issue #135, tests/test_eras.py)."""
    work.init()
    stamp(work, older, None)
    work.save_round("2026-11-02")
    written = work.read_json("publish", "data", "state.json")
    assert written["skill_version"] == SKILL_VERSION and written["ledger_format"] == LEDGER_FORMAT


@pytest.mark.parametrize("fmt", [None, 0, "2", 1.5, True, -3])
def test_a_ledger_without_a_whole_number_format_counts_as_format_0(fmt):
    from examples import cme

    st = {} if fmt is None else {"ledger_format": fmt}
    assert cme.ledger_format(st) == 0 and cme.newer_engine(st) is None


def test_a_ledger_from_a_newer_release_of_the_same_format_is_written(work):
    """The release stamp alone no longer locks a device that has not updated yet (ADR 0021)."""
    work.init()
    stamp(work, NEWER, LEDGER_FORMAT)
    status = work.open(today="2026-11-02")
    assert "newer_version" not in status
    out = work.run_json(
        "--today", "2026-11-02", "settings", "--work", work.path, "--config", '{"lab_units": "SI"}'
    )
    assert out["ok"]
    written = work.read_json("publish", "data", "state.json")
    assert written["skill_version"] == SKILL_VERSION and written["ledger_format"] == LEDGER_FORMAT
    assert written["config"]["lab_units"] == "SI"


def test_a_round_on_a_ledger_from_a_newer_release_of_the_same_format_is_saved(work):
    work.init()
    play(work, "2026-11-02")
    stamp(work, NEWER, LEDGER_FORMAT)  # the other device, on a newer release, saved meanwhile
    work.open("--reread", today="2026-11-02")
    out = work.run_json("--today", "2026-11-02", "save", "--work", work.path)
    assert (
        out["ok"]
        and work.read_json("publish", "data", "state.json")["sessions"][-1]["id"] == "S0001"
    )


def test_settings_and_fields_from_a_newer_release_of_the_same_format_are_kept(work):
    """Why the snapshot leaves settings and profile fields out (ADR 0021): an engine writing a
    ledger from a newer release of its format keeps what it does not know, as it was."""
    work.init()
    st = work.read_ledger()
    st["skill_version"] = NEWER
    st["config"]["a_setting_from_a_newer_release"] = {"on": True}
    st["profile"]["a_profile_field_from_a_newer_release"] = "kept"
    work.write_ledger(st)
    work.open(today="2026-11-02")
    work.run(
        "--today", "2026-11-02", "settings", "--work", work.path, "--config", '{"lab_units": "SI"}'
    )
    written = work.read_json("publish", "data", "state.json")
    assert written["config"]["a_setting_from_a_newer_release"] == {"on": True}
    assert written["profile"]["a_profile_field_from_a_newer_release"] == "kept"
    assert written["config"]["lab_units"] == "SI"


def test_turn_on_a_ledger_of_a_newer_format_starts_nothing_and_writes_nothing(work):
    """`turn` writes the ledger only through the engine's own commands (#138), so the format check holds."""
    work.init()
    stamp(work, NEWER)
    before = work.read_ledger()
    msg = error(
        work.run(
            "--today", "2026-11-02", "turn", "--work", work.path, "--store", work.store(), ok=False
        )
    )
    assert "update the plugin" in msg and "Nothing was written" in msg
    assert not os.path.exists(work.pub("data", "state.json"))
    assert work.read_ledger() == before


def test_a_newer_ledger_is_read_but_not_written(work):
    work.init()
    stamp(work, NEWER)
    before = work.read_ledger()
    status = work.open(today="2026-11-02")
    assert status["newer_version"]["ledger"] == NEWER
    assert status["newer_version"]["format"] == NEWER_FORMAT
    assert status["newer_version"]["this_format"] == LEDGER_FORMAT
    assert "update the plugin" in status["newer_version"]["say"]
    # read-only requests still work
    work.run_json("stats", "--work", work.path)
    work.run_json("position", "--work", work.path)
    for args in (
        ("settings", "--work", work.path, "--config", '{"lab_units": "SI"}'),
        ("snooze", "--work", work.path),
        ("prepare", "--work", work.path),
        (
            "init",
            "--work",
            work.path,
            "--start-over",
            "--blueprint",
            "x",
            "--config",
            "{}",
            "--profile",
            "{}",
        ),
    ):
        msg = error(work.run("--today", "2026-11-02", *args, ok=False))
        assert (
            "newer version of the skill (%s, ledger format %d; this one is %s, format %d)"
            % (NEWER, NEWER_FORMAT, SKILL_VERSION, LEDGER_FORMAT)
            in msg
        )
        assert "update the plugin" in msg and "Nothing was written" in msg
        assert not os.path.exists(work.pub("data", "state.json"))
    assert work.read_ledger() == before


def test_a_round_is_not_begun_on_a_newer_ledger(work):
    work.init()
    stamp(work, NEWER)
    msg = error(
        work.run(
            "--today", "2026-11-02", "start", "--work", work.path, "--store", work.store(), ok=False
        )
    )
    assert "update the plugin" in msg
    assert not os.path.exists(work.p("plan.json")) and not os.path.exists(work.p("times.json"))


def play(work, today):
    """A round up to its feedback, in a work folder opened on the store."""
    work.open(today=today)
    work.write("round.json", ROUND)
    work.write("sealed_case.md", SEALED_CASE)
    work.write("sealed_questions.md", SEALED_QUESTIONS)
    work.write("answers.md", ANSWERS)
    work.write("feedback.md", "Feedback text")


ROUND_NAMES = ("round.json", "sealed_case.md", "sealed_questions.md", "answers.md", "feedback.md")


def test_save_refused_mid_round_keeps_the_round_and_saves_after_the_update(work):
    """The other device, with a newer plugin, saved while this round was played: the publish
    is refused, the store is read again (--reread), and `save` stops before writing anything.
    After the update the same work folder saves the round."""
    work.init()
    play(work, "2026-11-02")
    stamp(work, NEWER)  # the store as read again
    work.open("--reread", today="2026-11-02")
    kept = {n: Path(work.p(n)).read_text(encoding="utf-8") for n in ROUND_NAMES}
    msg = error(work.run("--today", "2026-11-02", "save", "--work", work.path, ok=False))
    assert "update the plugin" in msg and "not lost" in msg and "--reread" in msg
    assert "store.md section 6" in msg and os.path.abspath(work.path) in msg
    assert {n: Path(work.p(n)).read_text(encoding="utf-8") for n in ROUND_NAMES} == kept
    assert not os.path.exists(work.p("record.json"))
    assert not os.path.exists(work.pub("data", "state.json"))
    assert "saved" not in work.read_json("work.json")
    # the plugin is updated: the engine now writes the ledger's format
    stamp(work, SKILL_VERSION, LEDGER_FORMAT)
    work.open("--reread", today="2026-11-02")
    out = work.run_json("--today", "2026-11-02", "save", "--work", work.path)
    assert (
        out["ok"]
        and work.read_json("publish", "data", "state.json")["sessions"][-1]["id"] == "S0001"
    )


def test_the_round_files_carried_to_a_new_work_folder_are_saved(work, tmp_path_factory):
    """The conversation ended before the update: the learner kept the round's files; at the next
    session they go into a new work folder opened on the store, and `save` records the round."""
    work.init()
    play(work, "2026-11-02")
    stamp(work, NEWER)  # another device, with a newer plugin, saved to the folder meanwhile
    before = work.read_ledger()
    assert work.run_json("--today", "2026-11-02", "save", "--work", work.path)[
        "ok"
    ]  # on the ledger as read
    msg = error(
        work.run("publish", "--work", work.path, ok=False)
    )  # the folder moved: applied again, refused
    assert "update the plugin" in msg and "Nothing was written" in msg
    assert work.read_ledger() == before
    kept = tmp_path_factory.mktemp("kept")  # downloads: outside the work folder
    for n in os.listdir(
        work.path
    ):  # every file but work.json, publish.json, ledger_read.json (store.md §6)
        if os.path.isfile(work.p(n)) and n not in ("work.json", "publish.json", "ledger_read.json"):
            shutil.copy(work.p(n), kept / n)
    stamp(work, SKILL_VERSION, LEDGER_FORMAT)  # updated
    work.forget_job()
    work.open(today="2026-11-03")
    for n in os.listdir(kept):
        shutil.copy(kept / n, work.p(n))
    out = work.run_json("--today", "2026-11-03", "save", "--work", work.path)
    assert out["ok"]


def test_close_refused_on_a_newer_ledger(work):
    work.init()
    work.save_round("2026-11-02")
    work.publish()
    work.forget_job()
    stamp(work, NEWER)
    work.open(today="2026-11-03")
    work.write("answers.md", ANSWERS)
    work.write(
        "reflection.json", {"topic_comfort": {}, "performance": 3, "solid": "a", "gaps": "b"}
    )
    work.write("B.md", "Reflection")
    msg = error(work.run("--today", "2026-11-03", "close", "--work", work.path, ok=False))
    assert "update the plugin" in msg and "not lost" in msg
    assert not os.path.exists(work.pub("data", "state.json"))
