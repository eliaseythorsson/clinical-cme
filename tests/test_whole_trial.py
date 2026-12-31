# SPDX-License-Identifier: MIT
"""The trial filing that ends a batch of the whole-guideline pass (#831; `whole_pass/trial.py`,
`filing.py`), through the real commands on invented material: nothing is filed that was not filed
on trial, nothing goes to a repository that GitHub does not call private, and the reviewers'
agreement goes with the claims."""

import json
import os
import shutil
import subprocess

import pytest

from test_evidence import ei
from test_whole_claims import DOSE, PLAIN, batch, wc  # noqa: F401
from test_whole_filing import (
    BETTER,
    bank_file,
    fix,
    fix_file,
    in_bank,
    judged_against_the_bank,
    one_more_in_the_bank,
    settled,
)
from whole_pass import base, filing, trial

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

NOT_CLOSED, NOT_PRIVATE = filing.not_closed, filing.why_not_private
# a made-up bank's own check: every id once, and no claim that names a forbidden word
CHECK = """import glob, json, sys
bad, seen = [], set()
for p in glob.glob("claims/*/*.jsonl"):
    for x in open(p, encoding="utf-8"):
        c = json.loads(x)
        if c["id"] in seen or "rust" in c["statement"].lower() and "strict" in sys.argv + %r:
            bad.append(p + ": " + c["id"])
        seen.add(c["id"])
print("\\n".join(bad + ["%%d claims read; %%d problems" %% (len(seen), len(bad))]))
sys.exit(1 if bad else 0)
"""
GH = """#!/bin/sh
case "$2" in
  repos/someone/hidden) echo true;;
  repos/someone/open) echo false;;
  *) exit 1;;
esac
"""


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder), *args], check=True, stdout=subprocess.DEVNULL)


@pytest.fixture
def own(batch, tmp_path, monkeypatch):  # noqa: F811
    """The batch with its bank a private clone, as GitHub (a made-up `gh`) says."""
    monkeypatch.setattr(filing, "not_closed", NOT_CLOSED)
    monkeypatch.setattr(filing, "why_not_private", NOT_PRIVATE)
    gh = tmp_path / "bin" / "gh"
    gh.parent.mkdir()
    gh.write_text(GH, encoding="utf-8")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", str(gh.parent) + os.pathsep + os.environ["PATH"])
    (batch.bank_dir / "check.py").write_text(CHECK % [], encoding="utf-8")
    git(batch.bank_dir, "init", "-q")
    git(batch.bank_dir, "remote", "add", "origin", "https://github.com/someone/hidden")
    (tmp_path / "run.json").write_text(json.dumps({"bank": "bank"}), encoding="utf-8")
    (tmp_path / "BATCHES").write_text("work\n", encoding="utf-8")
    return batch


def close(batch, capsys, *more, name="work"):  # noqa: F811
    capsys.readouterr()
    code = wc.main(["close", str(batch.folder.parent), name, *map(str, more)])
    return code, json.loads(capsys.readouterr().out)


def file(batch, *more):  # noqa: F811
    return batch.run("file", "--date", "2031-02-01", *more)


# ---------------------------------------------------------------- the trial


def test_a_batch_is_filed_only_after_a_trial_that_leaves_the_bank_alone(own, tmp_path, capsys):
    settled(own, DOSE, PLAIN)
    with pytest.raises(SystemExit, match="close"):
        file(own)
    code, got = close(own, capsys)
    assert code == 0 and got["closed"] and got["filed"] == 2 and got["problems"] == 0
    assert got["on a changed bank"] == {"filed": 2, "documents refused": 0, "problems": 0}
    assert not bank_file(own).exists() and not os.listdir(str(tmp_path / "trial"))
    assert not (own.folder / "filed").exists()
    assert file(own) == 0 and len(in_bank(own)) == 2


def test_what_the_banks_own_check_finds_keeps_a_batch_open(own, tmp_path, capsys):
    settled(own, DOSE, PLAIN)
    (own.bank_dir / "check.py").write_text(CHECK % ["strict"], encoding="utf-8")
    code, got = close(own, capsys)
    assert code == 1 and not got["closed"] and got["problems"] == 1
    assert "WID" in (tmp_path / "todo" / "close_work.json").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="close"):
        file(own)


def test_a_check_that_breaks_off_is_a_problem(own, capsys):
    settled(own, PLAIN)
    (own.bank_dir / "check.py").write_text("raise SystemExit(0)", encoding="utf-8")
    assert close(own, capsys)[1]["problems"] == 1


def test_the_report_holds_counts_and_no_text(own, capsys):
    settled(own, DOSE, PLAIN)
    dose, plain = own.finals()
    fix_file(own, "a.jsonl", {"id": plain["id"], "drop": True})
    assert fix(own, "--write") == 0
    own.write("left/D000-01.1.jsonl", [dict(PLAIN, why="not settled: condition")])
    code, got = close(own, capsys)
    assert got["corrected"] == {"changed": 0, "dropped": 1, "added": 0}
    assert got["filed"] == 1 and got["left out"] == {"not settled": 1}
    assert "sprocketol" not in json.dumps(got) and dose["id"] not in json.dumps(got)


def test_a_batch_that_changed_after_its_trial_is_closed_again(own, capsys):
    settled(own, DOSE)
    close(own, capsys)
    fix_file(own, "a.jsonl", {"id": own.finals()[0]["id"], "to": {"statement": BETTER}})
    assert fix(own, "--write") == 0
    with pytest.raises(SystemExit, match="changed"):
        file(own)
    assert close(own, capsys)[0] == 0 and file(own) == 0
    with pytest.raises(SystemExit, match="useful"):
        file(own, "--useful-first")


def test_the_trial_on_a_changed_bank_catches_pairs_read_against_the_wrong_one(
    own, tmp_path, monkeypatch, capsys
):
    """What the first full dry run found: the pairs must be read against the bank they were
    judged on, not the one filed into."""
    judged_against_the_bank(own, tmp_path)
    code, got = close(own, capsys)
    assert code == 0 and got["left out"] == {"the bank or the batch says the same": 1}
    shutil.rmtree(str(own.folder / "judged"))
    real = trial.file_claims
    monkeypatch.setattr(
        trial, "file_claims", lambda f, b, n, d, u, j, of: real(f, b, n, d, u, b, of)
    )
    code, got = close(own, capsys)
    assert code == 1 and got["documents refused"] == 0
    assert got["on a changed bank"]["documents refused"] == 1


def test_a_closed_batch_is_filed_though_the_bank_changed_meanwhile(own, tmp_path, capsys):
    cid, _ = judged_against_the_bank(own, tmp_path)
    assert close(own, capsys)[0] == 0
    one_more_in_the_bank(own)
    assert file(own) == 0
    assert cid not in [c["id"] for c in in_bank(own)]


# ---------------------------------------------------------------- text before pictures


def test_tables_wait_for_the_text_of_their_document(own, tmp_path, capsys):
    settled(own, PLAIN)
    shutil.copytree(str(own.folder), str(tmp_path / "pic01"))
    (tmp_path / "BATCHES").write_text("pic01\nwork\n", encoding="utf-8")
    code, got = close(own, capsys, name="pic01")
    assert code == 0 and got["filed"] == 0  # the trial filed the text first
    args = [str(tmp_path), "--date", "2031-02-01"]
    assert wc.main(["file-all", args[0], "pic01", *args[1:]]) == 1
    assert "file work first" in capsys.readouterr().out and not bank_file(own).exists()
    assert close(own, capsys)[0] == 0
    assert wc.main(["file-all", args[0], "pic01", "work", *args[1:]]) == 0
    assert len(in_bank(own)) == 1


# ---------------------------------------------------------------- only a private bank


@pytest.mark.parametrize(
    "way",
    [
        ["remote", "set-url", "origin", "https://github.com/someone/open"],
        ["remote", "set-url", "--push", "origin", "git@github.com:someone/open.git"],
        ["remote", "add", "other", "https://github.com/someone/open"],
        ["remote", "set-url", "origin", "https://github.com/someone/unknown"],
        ["remote", "set-url", "origin", "https://elsewhere.example/someone/hidden"],
        ["remote", "remove", "origin"],
        ["config", "remote.pushDefault", "https://github.com/someone/open"],
        ["config", "branch.main.pushRemote", "https://github.com/someone/open"],
    ],
)
def test_nothing_is_filed_where_github_does_not_say_private(own, capsys, way):
    settled(own, PLAIN)
    assert close(own, capsys)[0] == 0
    git(own.bank_dir, *way)
    for command in (["file", str(own.folder)], ["file-all", str(own.folder.parent), "work"]):
        with pytest.raises(SystemExit, match="private"):
            wc.main(command)
    with pytest.raises(SystemExit, match="private"):
        close(own, capsys)
    assert not bank_file(own).exists()


def test_a_folder_inside_a_private_clone_is_no_bank(own, capsys):
    settled(own, PLAIN)
    (own.bank_dir / "inner").mkdir()
    with pytest.raises(SystemExit, match="no clone"):
        close(own, capsys, "--bank", own.bank_dir / "inner")


def test_git_answers_for_the_folder_it_is_asked_about(own, tmp_path, monkeypatch, capsys):
    git(tmp_path, "init", "-q", "other")
    git(tmp_path / "other", "remote", "add", "origin", "https://github.com/someone/hidden")
    git(own.bank_dir, "remote", "set-url", "origin", "https://github.com/someone/open")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "other" / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(own.bank_dir))
    settled(own, PLAIN)
    with pytest.raises(SystemExit, match="private"):
        close(own, capsys)


def test_claims_that_lie_in_another_place_are_not_written_to(own, tmp_path, capsys):
    settled(own, PLAIN)
    shutil.move(str(own.bank_dir / "claims"), str(tmp_path / "elsewhere"))
    (own.bank_dir / "claims").symlink_to(tmp_path / "elsewhere")
    with pytest.raises(SystemExit, match="another place"):
        close(own, capsys)
    (own.bank_dir / "claims").unlink()
    shutil.move(str(tmp_path / "elsewhere"), str(own.bank_dir / "claims"))
    git(own.bank_dir / "claims", "init", "-q")
    with pytest.raises(SystemExit, match="another place"):
        close(own, capsys)


def test_a_private_repository_that_is_no_bank_is_refused(own, capsys):
    settled(own, PLAIN)
    assert close(own, capsys)[0] == 0
    (own.bank_dir / "check.py").unlink()
    with pytest.raises(SystemExit, match="no claims bank"):
        file(own)


# ---------------------------------------------------------------- the reviewers' readings


def readings(batch):  # noqa: F811
    return base.load(str(batch.bank_dir / "readings" / "WID" / "WID-01a.jsonl"))


def test_the_reviewers_agreement_goes_with_a_dose_and_not_with_a_plain_fact(own, capsys):
    settled(own, DOSE, PLAIN)
    assert close(own, capsys)[1]["readings"] == 2
    assert file(own) == 0
    standing = {c["kind"]: c["standing"] for c in in_bank(own)}
    assert standing == {"dose": "corroborated", "epidemiology": "checked"}
    a, b = readings(own)
    assert a["claim"] == b["claim"] and a["verdict"] == b["verdict"] == "agree"
    assert a["round"] != b["round"] and len(a["round"]) == 32
    assert "work" not in json.dumps([a, b]) and "D000" not in json.dumps([a, b])


def marked(batch):  # noqa: F811
    return [r for r in readings(batch) if "exact" in r]


def test_the_two_reviewers_readings_of_the_final_wording_are_marked(own, capsys):
    """#840: the engine takes them for two readers (tests/test_run_readings.py)."""
    settled(own, DOSE, PLAIN)
    assert close(own, capsys)[0] == 0
    capsys.readouterr()
    assert file(own) == 0
    assert json.loads(capsys.readouterr().out)["filed"]["read by both"] == 1
    (dose,) = [c for c in in_bank(own) if c["kind"] == "dose"]
    assert [r["exact"] for r in marked(own)] == [base.cf().claim_exact(dose)] * 2
    (record,) = base.cf().bank_from_files([dose], readings(own))["claims"]
    assert base.cf().claim_read_in_run(record)


@pytest.mark.parametrize(
    "how", ["one reviewer", "reworded", "reworded, agreed by two", "kind", "page", "by hand"]
)
def test_no_mark_without_both_reviewers_of_the_final_wording(own, capsys, how):
    settled(own, DOSE)
    cid = own.finals()[0]["id"]
    to = {"kind": {"kind": "threshold"}, "page": {"locator": "p. 1"}}
    if how == "one reviewer":
        own.votes(1, "B", {"n": 1, "v": "fix", "why": "condition", "to": {"statement": BETTER}})
    elif how == "by hand":
        path = "final/D000-01.1.jsonl"
        row = own.rows(path)[0]
        own.write(path, [dict(row, statement=row["statement"].replace("5 mg", "50 mg"))])
    else:
        row = {"id": cid, "to": to.get(how, {"statement": BETTER})}
        if "agreed" in how:
            row["agreed"] = ["w7", "w8"]
        own.write("amend.jsonl", [row])
    assert close(own, capsys)[0] == 0 and file(own) == 0
    assert marked(own) == []
    # each says all the same which words it was made on (#906)
    (dose,) = in_bank(own)
    assert {r["digest"] for r in readings(own)} <= {base.cf().claim_exact(dose)}


def test_a_verdict_changed_afterwards_is_no_agreement(own, capsys):
    settled(own, DOSE)
    own.votes(1, "B", {"n": 1, "v": "fix", "why": "condition", "to": {"statement": BETTER}})
    assert close(own, capsys)[1]["readings"] == 1


@pytest.mark.parametrize(
    "to, agreed, n",
    [
        ({"statement": BETTER}, None, 0),
        ({"statement": BETTER}, ["w7", "w7"], 1),
        ({"point": "WID-01a"}, None, 2),
        ({"kind": "threshold"}, None, 0),
        ({"page": 1}, None, 0),
    ],
)
def test_a_corrected_claim_counts_only_who_agreed_with_it_as_it_stands(own, capsys, to, agreed, n):
    settled(own, DOSE)
    if "page" in to:
        row = {"id": own.finals()[0]["id"], "to": {"locator": "p. 1"}}
    else:
        row = {"id": own.finals()[0]["id"], "to": to}
    own.write("amend.jsonl", [dict(row, **({"agreed": agreed} if agreed else {}))])
    assert close(own, capsys)[1]["readings"] == n
    assert file(own) == 0
    (claim,) = in_bank(own)
    assert claim["standing"] == ("corroborated" if n else "checked")


def test_a_dose_changed_by_hand_after_its_review_was_read_by_nobody(own, capsys):
    settled(own, DOSE)
    path = "final/D000-01.1.jsonl"
    row = own.rows(path)[0]
    own.write(path, [dict(row, statement=row["statement"].replace("5 mg", "50 mg"))])
    assert close(own, capsys)[1]["readings"] == 0
    assert file(own) == 0 and in_bank(own)[0]["standing"] == "checked"


@pytest.mark.parametrize("agreed, n", [(None, 0), (["w7"], 1)])
def test_an_added_dose_counts_only_who_agreed_with_it(own, capsys, agreed, n):
    settled(own, PLAIN)
    new = dict(own.finals()[0], id="whl-0123456789abcdef", kind="dose", statement=BETTER)
    own.write("amend.jsonl", [dict({"doc": "D000", "new": new}, agreed=agreed)])
    assert close(own, capsys)[1]["readings"] == n


@pytest.mark.parametrize("what", ["agreed", "keep", "A", "T", "S"])
def test_every_change_of_what_is_filed_opens_a_closed_batch(own, capsys, what):
    settled(own, DOSE)
    cid = own.finals()[0]["id"]
    own.write("amend.jsonl", [{"id": cid, "to": {"statement": BETTER}}])
    assert close(own, capsys)[0] == 0
    if what in ("agreed", "keep"):
        value = ["w7"] if what == "agreed" else True
        own.write("amend.jsonl", [{"id": cid, "to": {"statement": BETTER}, what: value}])
    elif what == "A":
        own.votes(1, "A", {"n": 1, "v": "fix", "why": "condition", "to": {"statement": BETTER}})
    else:
        own.write("rev/D000.%s.jsonl" % what, [{"sheet": "0" * 12}])
    with pytest.raises(SystemExit, match="changed"):
        file(own)


def test_a_trial_that_files_fewer_on_a_changed_bank_stays_open(own, monkeypatch, capsys):
    settled(own, DOSE)
    real, seen = trial.once, []

    def once(*args, **more):
        n, *rest = real(*args, **more)
        seen.append(1)
        return (dict(n, claims=n["claims"] - (len(seen) == 2)), *rest)

    monkeypatch.setattr(trial, "once", once)
    code, got = close(own, capsys)
    assert code == 1 and not got["closed"] and got["problems"] == 0


def test_a_shortest_claim_that_says_unless_does_not_keep_a_batch_open(own, capsys):
    short = dict(PLAIN, statement="Rust makes widget shortage likely unless oiled.")
    settled(own, short, PLAIN)
    code, got = close(own, capsys)
    assert code == 0 and got["closed"] and got["on a changed bank"]["filed"] == got["filed"] == 2


def test_the_readings_of_a_claim_written_in_two_parts_are_those_of_its_page(own, monkeypatch):
    claim = dict(DOSE, id="whl-0123456789abcdef", locator="p. 2")
    read = {"u1": [(claim, "a" * 32)], "u2": [(dict(claim, locator="p. 9"), "b" * 32)]}
    monkeypatch.setattr(filing, "readers", lambda folder, unit: read[unit])
    got = filing.readings_of(str(own.folder), ["u1", "u2"], [claim], {}, [])
    assert got == {claim["id"]: {"a" * 32: False}}
