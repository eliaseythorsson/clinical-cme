# SPDX-License-Identifier: MIT
"""Issue #507: a scheduled task's report gives its times from `date -u` lines and its token use
as the helpers' measured `subagent_tokens`, never an estimate of the session's own tokens, which
the session cannot read. Each scheduled task file names its parts' time lines, starting with
`preflight` and ending with `end`, and its report asks for the times."""

import os
import re

import pytest

TASKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "tasks")
SCHEDULED = ("overnight-prep.md", "claims-weekly.md", "monthly-watch.md")


def read(name):
    with open(os.path.join(TASKS, name), encoding="utf-8") as fh:
        return fh.read()


def test_readme_says_how_times_and_tokens_are_reported():
    text = read("README.md")
    assert "## Times" in text
    assert 'date -u +%FT%TZ)" > /tmp/task-times.txt' in text  # the first line starts the file
    assert 'date -u +%FT%TZ)" >> /tmp/task-times.txt' in text
    assert "`subagent_tokens`" in text and "Never an estimate of the session's own tokens" in text


@pytest.mark.parametrize("name", SCHEDULED)
def test_each_scheduled_task_times_its_parts_and_reports_measured_tokens(name):
    text = read(name)
    times = re.search(r'\*\*Times\*\* \(README "Times", #507\): (.*?)\n\n', text, re.S)
    assert times, name
    parts = re.findall(r"`([a-z-]+)`", times.group(1))
    assert parts[0] == "preflight" and parts[-1] == "end" and len(parts) == len(set(parts)), parts
    assert "subagent_tokens" in text, name
    assert "times" in text.split("**Report", 1)[-1].split("### 7. Finish", 1)[-1], name
    assert not re.search(r"token use \(session", text), name
