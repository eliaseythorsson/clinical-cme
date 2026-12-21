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
import time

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


def test_a_page_store_read_hours_ago_is_refused_and_nothing_starts(tmp_path):
    t = Turns(tmp_path).setup()
    age_store(t, 281)  # S0049: read at 14:50, started at 19:31
    r = t.turn("--store", t.store(), "--version", "3", ok=False, today=DAY)
    assert r.returncode == 2
    msg = r.stderr + r.stdout
    assert re.search(r"read 28[01] minutes ago", msg) and "read the store again" in msg
    assert not os.path.exists(t.p("work.json")) and not os.path.exists(t.p("plan.json"))
    age_store(t, 0)  # read again: the round starts
    assert t.begin()["ok"]


def test_a_read_a_few_minutes_old_starts(tmp_path):
    t = Turns(tmp_path).setup()
    age_store(t, TURN.STORE_READ_MAX_MINUTES - 2)
    assert t.begin()["phase"] == "writing"


def test_the_newest_file_of_the_copy_is_the_time_of_the_read(tmp_path):
    """A file the read did not refresh (a missing one, an older copy left beside it) does not make a
    fresh read look old: the newest file says when the store was read."""
    t = Turns(tmp_path).setup()
    age_store(t, 600)
    os.utime(t.ledger, None)
    assert t.begin()["ok"]


def test_a_folder_store_is_read_in_place_and_has_no_age(tmp_path):
    t = Turns(tmp_path).setup()
    t.page = False
    age_store(t, 60 * 24 * 5)  # last saved five days ago
    assert t.begin()["ok"]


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
