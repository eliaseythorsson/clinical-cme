# SPDX-License-Identifier: MIT
"""The scheduled tasks' files (docs/tasks) as the tasks read them: what the move to a private claims
bank (#843) must hold."""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASKS = os.path.join(ROOT, "docs", "tasks")
PUBLIC = "clinical-cme-claims"


def read(name):
    with open(os.path.join(TASKS, name), encoding="utf-8") as fh:
        return fh.read()


def test_the_private_weekly_names_the_public_bank_only_to_refuse_it():
    text = read("claims-weekly-private.md")
    lines = [x for x in text.split("\n") if PUBLIC in x]
    assert len(lines) == 1 and "it is not" in lines[0]
    # asked of GitHub before anything is cloned or written
    assert text.index("--jq .private` prints `true`") < text.index("git clone")
    assert "bd302120" not in text  # the inbox page


def test_the_private_weekly_lands_only_through_the_banks_own_checks():
    text = read("claims-weekly-private.md")
    assert "tools/bank_push.py --main" in text
    assert "ccr/auto_merge" not in text and "allow_auto_merge" not in text
    assert not re.search(r"^\s*(?:- )?`?git push", text, re.M)


def test_nothing_of_the_bank_goes_to_a_page_others_can_open():
    text = read("claims-weekly-private.md")
    assert "only when it is `owner` may anything of the bank go there" in text


def test_the_owner_is_told_how_to_land_a_run_and_how_to_go_back():
    move = read("README.md").split("## The move to the private bank")[1].split("## Trial runs")[0]
    assert "tools/bank_push.py --main" in move and "Do not press GitHub's merge button" in move
    assert "deck_before.json" in move


def test_the_task_that_runs_today_keeps_its_own_file_and_prompt():
    prompts = read("README.md").split("## The prompts")[1]
    today = re.search(r"claims-weekly:\n\n```\n(.*?)```", prompts, re.S).group(1)
    assert "eliaseythorsson/clinical-cme-claims (push)" in today
    assert "docs/tasks/claims-weekly.md" in today
    new = re.search(r"on the private bank[^\n]*:\n\n```\n(.*?)```", prompts, re.S).group(1)
    assert "docs/tasks/claims-weekly-private.md" in new and PUBLIC not in new


def test_every_file_the_table_links_is_there():
    linked = re.findall(r"^\| \[[\w-]+\]\(([\w-]+\.md)\)", read("README.md"), re.M)
    assert len(linked) == 5
    assert [x for x in linked if not os.path.isfile(os.path.join(TASKS, x))] == []
