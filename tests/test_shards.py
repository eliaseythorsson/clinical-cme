"""CI runs the suite in parts, a machine a part (`--shard K/N`, conftest.py): no test may fall
between them, and the checks the ruleset of `main` requires must not pass without every part."""

import os
import re

import pytest

from conftest import ROOT, _shard, in_shard

with open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8") as fh:
    CI = fh.read()


def job(name):
    """A job's text in tests.yml, without the comments."""
    text = re.search(r"^  %s:\n((?:    .*\n|\s*#.*\n|\n)+)" % name, CI, re.M).group(1)
    return re.sub(r"^\s*#.*\n", "", text, flags=re.M)


@pytest.mark.parametrize("n", [1, 3, 4])
def test_every_test_falls_in_exactly_one_part(request, n):
    ids = [item.nodeid for item in request.session.items] + [
        "tests/test_é.py::t[%d]" % i for i in range(500)
    ]
    for nodeid in ids:
        assert [in_shard(nodeid, k, n) for k in range(1, n + 1)].count(True) == 1, nodeid
    assert all(any(in_shard(i, k, n) for i in ids) for k in range(1, n + 1))


@pytest.mark.parametrize("text", ["0/3", "4/3", "3", "a/3", "1/", "/3", "-1/3", ""])
def test_a_part_that_does_not_exist_is_refused(text):
    with pytest.raises(pytest.UsageError):
        _shard(text)


@pytest.mark.parametrize("name", ["suite", "subprocess"])
def test_ci_runs_every_part(name):
    text = job(name)
    parts = [_shard(p) for p in re.findall(r'"(\d+/\d+)"', text)]
    n = len(parts)
    assert parts == [(k, n) for k in range(1, n + 1)] and n > 1
    assert "-n auto --shard ${{ matrix.shard }} tests\n" in text
    assert "fail-fast: false" in text  # one part's failure hides no other's


def test_the_required_checks_keep_their_names_and_fail_with_any_part():
    text = job("test")
    versions = 'python-version: ["3.12", "3.8"]\n'  # "test (3.12)" and "test (3.8)" in the ruleset
    assert versions in text and versions in job("suite")
    # a job skipped because a part failed would count as passed
    assert "    if: always()\n    needs: suite\n" in text
    assert 'run: test "$RESULT" = success\n' in text
    assert "RESULT: ${{ needs.suite.result }}\n" in text


def test_only_a_pull_requests_older_run_is_stopped():
    assert "group: tests-${{ github.event.pull_request.number || github.run_id }}\n" in CI
