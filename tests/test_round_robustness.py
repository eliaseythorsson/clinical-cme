"""Issues #708 and #709, both found playing S0049: a round that starts from a store read hours old,
and a plugin update that moves the skill's folder under a round in progress.

#708: `turn --store` with a page store's `--version` refuses a store copy whose files were read
longer ago than STORE_READ_MAX_MINUTES (the copy made with `cp -p`, SKILL.md "Starting a round"),
so the round never starts from a version another device may have replaced; a folder store is read
in place and has no such age.

#709: the work folder never lives inside the plugin's folder (an update replaces that folder), and
`turn` notes the engine's folder and version at the start; a later `turn` from another folder says
so in one line of `next`, keeps a record in work.json, and the round goes on. `next.keep.relocate`
at the start is the one command that runs the engine from wherever the update put it."""

import json
import os
import re
import shutil
import subprocess
import sys
import time

import pytest

from conftest import ROOT, SKILL, run_script
from test_turn import DAY, Turns, load_turn

TURN = load_turn()
PLUGIN = os.path.join(ROOT, "plugins", "clinical-cme")


def age_store(t, minutes):
    """The store copy's files as a `cp -p` copy keeps them: read `minutes` ago."""
    when = time.time() - minutes * 60
    for folder, _, names in os.walk(t.store()):
        for name in names:
            os.utime(os.path.join(folder, name), (when, when))


# ---------------------------------------------------------------- #708: a store read hours old


def test_a_page_store_read_hours_ago_still_starts_with_one_line_to_read_again(tmp_path):
    """Never a stop: the read tool's client writes the files, so their times are only a hint."""
    t = Turns(tmp_path).setup()
    age_store(t, 281)  # S0049: read at 14:50, started at 19:31
    out = t.begin()
    assert out["phase"] == "writing"
    assert re.search(
        r"store copy 28[01] minutes old: read the store again", out["next"]["store_age"]
    )
    assert "store_age" not in json.dumps(out["next"].get("say"))


def test_a_read_a_few_minutes_old_has_no_line(tmp_path):
    t = Turns(tmp_path).setup()
    age_store(t, TURN.STORE_READ_MAX_MINUTES - 2)
    out = t.begin()
    assert out["phase"] == "writing" and "store_age" not in out["next"]


def test_the_newest_file_of_the_copy_is_the_time_of_the_read(tmp_path):
    """A file the read did not refresh does not make a fresh read look old."""
    t = Turns(tmp_path).setup()
    age_store(t, 600)
    os.utime(t.ledger, None)
    assert "store_age" not in t.begin()["next"]


@pytest.mark.parametrize("ahead", [None, 86400], ids=["1980", "future"])
def test_file_times_from_1980_or_the_future_are_not_times_of_reading(tmp_path, ahead):
    t = Turns(tmp_path).setup()
    when = 315532800 if ahead is None else time.time() + ahead
    for folder, _, names in os.walk(t.store()):
        for name in names:
            os.utime(os.path.join(folder, name), (when, when))
    out = t.begin()
    assert out["phase"] == "writing" and "store_age" not in out["next"]


def test_a_file_dated_in_the_future_does_not_hide_an_old_read(tmp_path):
    t = Turns(tmp_path).setup()
    age_store(t, 281)
    ahead = time.time() + 86400
    os.utime(t.ledger, (ahead, ahead))
    assert "store_age" in t.begin()["next"]


def test_a_folder_store_is_read_in_place_and_has_no_age(tmp_path):
    t = Turns(tmp_path).setup()
    t.page = False
    age_store(t, 60 * 24 * 5)  # last saved five days ago
    assert "store_age" not in t.begin()["next"]


def test_skill_md_starts_from_one_read_copied_with_its_times():
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as fh:
        text = " ".join(fh.read().split())
    start = text[text.index("### Starting a round") : text.index("### Every message")]
    assert "cp -p" in start
    assert "read again" in start


# ---------------------------------------------------------------- #709: the work folder


def test_a_work_folder_inside_the_plugin_folder_is_refused():
    inside = os.path.join(PLUGIN, "work-S0049")
    assert TURN.inside_plugin(inside) and TURN.inside_plugin(os.path.join(SKILL, "w"))
    assert not TURN.inside_plugin(os.path.join(os.path.dirname(PLUGIN), "clinical-cme-work"))
    assert not TURN.inside_plugin("/tmp/cme-work")


def test_turn_refuses_to_start_a_round_in_the_plugin_folder(tmp_path):
    plugin = copy_plugin(tmp_path, "clinical-cme")
    os.makedirs(str(tmp_path / "learner"))
    t = Turns(tmp_path / "learner").setup()
    work = os.path.join(plugin, "work")
    r = run_in(plugin, "--today", DAY, "turn", "--work", work, "--store", t.store())
    assert r.returncode == 2 and "inside the plugin's folder" in r.stderr + r.stdout
    assert not os.path.exists(work)


# ---------------------------------------------------------------- #709: the folder moved mid-round


def copy_plugin(tmp_path, name):
    """The plugin as the app installs it: its manifest and the skill's folder."""
    dest = os.path.join(str(tmp_path), "cache", name)
    shutil.copytree(os.path.join(PLUGIN, ".claude-plugin"), os.path.join(dest, ".claude-plugin"))
    shutil.copytree(
        SKILL,
        os.path.join(dest, "skills", "clinical-cme"),
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    return dest


def run_in(plugin, *args, input=None):
    cme = os.path.join(plugin, "skills", "clinical-cme", "scripts", "cme.py")
    return run_script(cme, args, input=input, process=True)


def test_a_round_survives_the_plugin_folder_moving_under_it(tmp_path):
    old = copy_plugin(tmp_path, "clinical-cme")
    os.makedirs(str(tmp_path / "learner"))
    t = Turns(tmp_path / "learner").setup()
    r = run_in(
        old, "--today", DAY, "turn", "--work", t.path, "--store", t.store(), "--version", "3"
    )
    assert r.returncode == 0, r.stderr
    start = json.loads(r.stdout)
    assert t.read_json("work.json")["engine"]["dir"] == os.path.join(old, "skills", "clinical-cme")
    relocate = start["next"]["keep"]["relocate"]

    new = old + "~g2"  # S0049: the update renames the folder and moves the old one away
    os.rename(old, new)
    # the command the round runs next, from wherever the update put the engine: one call
    found = subprocess.run(
        ["bash", "-c", relocate + " turn --work '%s'" % t.path], capture_output=True, text=True
    )
    assert found.returncode == 0, found.stderr
    out = json.loads(found.stdout)
    line = out["next"]["engine"]
    assert new in line and "same version" in line
    moves = t.read_json("work.json")["engine_moves"]
    assert [m["to"] for m in moves] == [os.path.join(new, "skills", "clinical-cme")]
    assert t.read_json("work.json")["engine"]["dir"] == moves[0]["to"]
    # said once: the next call from the same folder says nothing
    again = json.loads(run_in(new, "turn", "--work", t.path).stdout)
    assert "engine" not in again["next"]


def test_a_new_engine_version_mid_round_is_recorded_and_said(tmp_path):
    t = Turns(tmp_path).setup()
    t.begin()
    info = t.read_json("work.json")
    info["engine"] = {"version": "8.15.0", "dir": "/gone/clinical-cme/skills/clinical-cme"}
    t.write("work.json", info)
    out = t.turn()
    line = out["next"]["engine"]
    assert "8.15.0" in line and "/gone/" in line
    move = t.read_json("work.json")["engine_moves"][0]
    assert move["version_from"] == "8.15.0" and move["from"].startswith("/gone/")


def test_skill_md_says_how_a_vanished_engine_path_is_found_again():
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as fh:
        text = " ".join(fh.read().split())
    assert "keep.relocate" in text and "next.engine" in text


def test_the_record_lives_in_the_work_folder_not_the_learners_store(tmp_path):
    t = Turns(tmp_path).setup()
    t.begin()
    assert t.read_json("work.json")["engine"]["version"]
    with open(t.ledger, encoding="utf-8") as fh:
        assert '"engine"' not in fh.read()


def relocated(relocate):
    """The path `keep.relocate` runs, without running it."""
    found = subprocess.run(
        ["bash", "-c", relocate.replace("python3 ", "echo ", 1)], capture_output=True, text=True
    )
    assert found.returncode == 0, found.stderr
    return found.stdout.strip()


def sync_layout(tmp_path, manifest=True, in_use=True):
    """The app's plugin sync after an update (seen live): the old folder left in place and listed in
    manifest.json's `staleDirs`, the new one marked `.in_use`, every file of both at 1980, so the
    stale one sorts first by name and ties on time."""
    old = copy_plugin(tmp_path, "clinical-cme")
    new = copy_plugin(tmp_path, "clinical-cme~g2")
    cache = os.path.dirname(old)
    if manifest:
        with open(os.path.join(cache, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump({"plugins": [], "staleDirs": ["clinical-cme"]}, fh)
    if in_use:
        os.makedirs(os.path.join(new, ".in_use"))
    for root in (old, new):
        for folder, _, names in os.walk(root):
            for name in names:
                os.utime(os.path.join(folder, name), (315532800, 315532800))
    return old, new


def relocate_from(plugin):
    """`keep.relocate` as a round started from `plugin`'s engine prints it."""
    code = (
        "import runpy,sys;sys.argv=['x'];g=runpy.run_path(%r);print(g['relocate_command']())"
        % os.path.join(plugin, "skills", "clinical-cme", "scripts", "turn.py")
    )
    return subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.mark.parametrize(
    "manifest,in_use", [(True, True), (True, False), (False, True)], ids=["both", "stale", "in_use"]
)
def test_relocate_skips_the_stale_folder_when_times_tie_and_names_favour_it(
    tmp_path, manifest, in_use
):
    old, new = sync_layout(tmp_path, manifest, in_use)
    if not in_use:  # the manifest alone: the stale folder is skipped whatever its time
        os.utime(os.path.join(old, ".claude-plugin"), None)
    path = relocated(relocate_from(old))
    assert path == os.path.join(new, "skills", "clinical-cme", "scripts", "cme.py")


def test_relocate_without_marks_takes_the_newest_plugin_folder(tmp_path):
    old, new = sync_layout(tmp_path, manifest=False, in_use=False)
    os.utime(os.path.join(old, ".claude-plugin"), (time.time() - 3600,) * 2)
    os.utime(os.path.join(new, ".claude-plugin"), None)
    assert relocated(relocate_from(old)).startswith(new + os.sep)


def test_an_engine_older_than_the_rounds_is_refused_and_nothing_is_filed(tmp_path):
    t = Turns(tmp_path).setup()
    t.begin()
    info = t.read_json("work.json")
    info["engine"] = dict(info["engine"], version="99.0.0")
    t.write("work.json", info)
    before = sorted(os.listdir(t.path))
    r = t.turn("--label", "notes", input="a remark", ok=False)
    assert r.returncode == 2 and "older than the one this round started with" in r.stderr + r.stdout
    assert sorted(os.listdir(t.path)) == before
    assert "engine_moves" not in t.read_json("work.json")


def test_only_the_version_changed_in_the_same_folder(tmp_path):
    t = Turns(tmp_path).setup()
    t.begin()
    info = t.read_json("work.json")
    info["engine"] = dict(info["engine"], version="8.0.0")
    t.write("work.json", info)
    line = t.turn()["next"]["engine"]
    assert "was 8.0.0" in line
    move = t.read_json("work.json")["engine_moves"][0]
    assert move["from"] == move["to"] and move["version_from"] == "8.0.0"
