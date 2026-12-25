# SPDX-License-Identifier: MIT
"""The learner's private repositories are attached by default, in every kind of job, and a claims
bank that does not come says so at once: in round S0055 nobody knew until the save."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from examples import cme
from test_turn import Turns, play

BANK, LIBRARY = "ann/widget-bank", "ann/widget-library"


def ledger(t, bank=BANK, library=LIBRARY, first=True):
    path = Path(t.store()) / "data" / "state.json"
    st = json.loads(path.read_text(encoding="utf-8"))
    st["config"]["claims_first"] = first
    st["config"]["claims_bank"] = bank
    st["profile"]["library"] = library
    path.write_text(json.dumps(st), encoding="utf-8")
    return t


@pytest.mark.parametrize(
    "bank, library, first, want",
    [
        (BANK, LIBRARY, True, [(BANK, "write"), (LIBRARY, "read")]),
        (BANK, None, True, [(BANK, "write")]),
        ("page", LIBRARY, True, [(LIBRARY, "read")]),
        (BANK, None, False, None),  # rounds not written claims first read no bank
        ("page", "/Users/ann/library", True, None),  # a folder is no repository
        ("page", None, True, None),
    ],
)
def test_quiz_me_names_the_repositories_once_the_first_message_is_out(
    tmp_path, bank, library, first, want
):
    t = ledger(Turns(tmp_path).setup(config={"claims_first": True}), bank, library, first)
    nxt = play(t, until="asked")["sent_first"]["next"]
    got = nxt.get("repositories")
    assert (got and [(x["repo"], x["access"]) for x in got["add"]]) == want
    if want:
        assert "clone nothing" in got["how"] and "go on without" in got["how"]


def test_they_come_before_the_line_that_needs_them(tmp_path):
    t = ledger(Turns(tmp_path).setup(config={"claims_first": True}))
    nxt = play(t, until="asked")["sent_first"]["next"]
    assert list(nxt).index("repositories") < list(nxt).index("fetch")
    assert "after `repositories`" in nxt["fetch"]["why"]


def test_a_job_that_is_not_a_round_names_them_at_its_start(tmp_path):
    t = ledger(Turns(tmp_path).setup(config={"claims_first": True}))
    work = tmp_path / "job"
    code, out = cme_run(["open", "--work", str(work), "--store", t.store()])
    assert code == 0
    assert [x["repo"] for x in out["repositories"]["add"]] == [BANK, LIBRARY]


def cme_run(argv):
    done = subprocess.run(
        ["python3", os.path.join(os.path.dirname(cme.BANK_SCRIPT), "cme.py")] + argv,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    )
    return done.returncode, json.loads(done.stdout)


@pytest.mark.parametrize("comes", [True, False])
def test_a_bank_that_does_not_come_says_so_in_one_line(tmp_path, monkeypatch, comes):
    """The line never fails; it is silent only when the bank came."""
    st = {"config": {"claims_first": True, "claims_bank": BANK}}
    monkeypatch.setattr(cme.bank_own, "bank_script", lambda *a: "true" if comes else "false")
    line = cme.bank_bundle_line(str(tmp_path), st)
    line = line.replace(line[line.index("&& ") : line.index("; }")], "&& true")
    done = subprocess.run(["sh", "-c", line], stdout=subprocess.PIPE, encoding="utf-8")
    assert done.returncode == 0
    if comes:
        assert done.stdout == ""
    else:
        assert json.loads(done.stdout) == {"ok": False, "say": cme.BANK_NOT_BROUGHT}
    # a preparation says itself what the bank gave: its line stays silent
    assert "echo" not in cme.bank_bundle_line(str(tmp_path), st, note=False)
