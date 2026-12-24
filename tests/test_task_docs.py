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
    bank = read("README.md").split("## The private bank")[1].split("## Trial runs")[0]
    assert "tools/bank_push.py --main" in bank and "Do not press GitHub's merge button" in bank
    assert "**The way back**" in bank and "makes the\nrepository public again" in bank


def test_no_task_works_on_the_public_bank():
    """#839, #846: named only where a task refuses it, and where the owner hides it."""
    named = [n for n in sorted(os.listdir(TASKS)) if PUBLIC in read(n)]
    assert named == ["README.md", "claims-weekly-private.md"]
    text = read("README.md")
    hide = text.split("## The private bank")[1].split("## From the older")[0]
    assert text.count(PUBLIC) == hide.count(PUBLIC)
    assert "stops at once" in read("claims-weekly.md")  # an old task's prompt still leads there


def test_the_prompt_of_the_weekly_names_the_private_banks_file():
    prompts = read("README.md").split("## The prompts")[1]
    assert not re.search(r"^Read docs/tasks/claims-weekly\.md", prompts, re.M)
    new = re.search(r"on the private bank[^\n]*:\n\n```\n(.*?)```", prompts, re.S).group(1)
    assert "docs/tasks/claims-weekly-private.md" in new and PUBLIC not in new


def test_every_file_the_table_links_is_there():
    linked = re.findall(r"^\| \[[\w-]+\]\(([\w-]+\.md)\)", read("README.md"), re.M)
    assert len(linked) == 4
    assert [x for x in linked if not os.path.isfile(os.path.join(TASKS, x))] == []


def test_the_monthly_watch_is_made_again_with_the_private_bank():
    """#807: without it a retraction is reported and its claims stay in use."""
    text = read("README.md")
    making = text.split("## Making a task")[1].split("## The private bank")[0]
    row = next(x.strip() for x in making.split("\n") if x.strip().startswith("| monthly-watch |"))
    assert "`<private bank>` (push), `cme-library` (push)" in row
    prompt = re.search(r"monthly-watch with the private bank[^\n]*:\n\n```\n(.*?)```", text, re.S)
    assert "The bank is <private bank> (push" in prompt.group(1)
    assert "task-reports" in prompt.group(1)  # else the run leaves no record
    assert "docs/tasks/monthly-watch.md" in prompt.group(1) and PUBLIC not in prompt.group(1)


def test_the_private_weekly_finishes_articles_before_its_audit():
    """#800, with the files its commands load put into the tools folder."""
    text = read("claims-weekly-private.md")
    assert text.index("### 4. Articles first") < text.index("### 5. Audit")
    setup = text.split("### 2. Set up")[1].split("### 3.")[0]
    loaded, todo = set(), ["library_articles.py", "article_watch.py"]
    while todo:
        name = todo.pop()
        loaded.add(name)
        assert "`%s`" % name in setup, name
        with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
            names = re.findall(r"^(?:from|import) (\w+)", fh.read(), re.M)
        here = {n + ".py" for n in names if os.path.isfile(os.path.join(ROOT, n + ".py"))}
        todo += here - loaded
    assert "articles finished, held and still waiting" in " ".join(text.split())


def test_the_monthly_tag_checkers_read_pages_by_the_shell_reader_only():
    """#605: `WebFetch` waits in a scheduled task for an approval nobody is there to give."""
    with open(os.path.join(ROOT, "docs", "maintaining-guidelines.md"), encoding="utf-8") as fh:
        part = fh.read().split("## Part A: the check")[1].split("## Part B")[0]
    step = part.split("3. **Run one checker per list")[1].split("4. **Seal the results**")[0]
    brief = " ".join(x.strip()[2:] for x in step.split("\n") if x.strip().startswith("> "))
    reader = re.search(r"python3 /tmp/cme-repo/(\S+/fetch_source\.py) '<", brief).group(1)
    assert os.path.isfile(os.path.join(ROOT, reader))  # the clone of step 1 holds it
    assert "/clinical-cme /tmp/cme-repo" in part.split("2. **List the tags due**")[0]
    assert "never with `WebFetch`" in brief and "with web search" in brief
    # what it cannot read is `blocked:`, which the filing marks `not_read`, never `current`
    for outcome in ("refused:", "not allowed:", "not reached:", "no gate:"):
        assert "`%s`" % outcome in brief, outcome
    assert "`blocked: <link>` and the tag `uncertain`, never `current`" in brief
    for name in ("monthly-watch.md", "README.md"):
        text = " ".join(read(name).split())
        assert "`fetch_source.py`" in text and "their own tool" not in text, name
