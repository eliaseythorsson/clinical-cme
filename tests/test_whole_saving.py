# SPDX-License-Identifier: MIT
"""Running many agents on the whole-guideline pass, and keeping their work (#832;
`whole_pass/jobs.py`, `saving.py`, `watch.py`), through the real commands on invented material. The
private repository is a folder of the test's own."""

import json
import os
import shutil
import subprocess
import time

import pytest

from test_evidence import ei
from test_whole_claims import DOSE, PLAIN, batch, wc  # noqa: F401
from test_whole_run import finish, listed, ok, run  # noqa: F401
from whole_pass import filing, jobs, saving, watch

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")
NOT_PRIVATE = filing.why_not_private


def git(folder, *args):
    done = subprocess.run(["git", "-C", str(folder), *args], check=True, stdout=subprocess.PIPE)
    return done.stdout.decode("utf-8").strip()


@pytest.fixture
def clone(run, tmp_path_factory):  # noqa: F811
    """A clone on a branch of its own, named in run.json; its repository lies outside the run."""
    place = tmp_path_factory.mktemp("private")
    git(place, "init", "-q", "--bare", "there.git")
    git(place, "clone", "-q", "there.git", "clone")
    git(place / "clone", "checkout", "-q", "-b", "run-copy")
    settings = json.loads(run.text("run.json"))
    settings["save"] = str(place / "clone")
    run.write("run.json", json.dumps(settings))
    return place / "clone"


def afresh(clone):
    target = clone.parent / "again"
    shutil.rmtree(str(target), ignore_errors=True)
    git(clone.parent, "clone", "-q", "-b", "run-copy", "there.git", "again")
    return target


# ---------------------------------------------------------------- the copy


def test_a_run_goes_on_from_its_saved_copy_alone(run, clone, tmp_path_factory, capsys):  # noqa: F811
    # an input outside the run folder must come along
    outside = tmp_path_factory.mktemp("elsewhere")
    shutil.copytree(run.batch.index_dir, str(outside / "index"))
    settings = dict(json.loads(run.text("run.json")), index=str(outside / "index"))
    run.write("run.json", json.dumps(settings))
    run.batch.to_review(DOSE, PLAIN)
    old = time.time() - 5000
    os.utime(str(run.batch.folder / "out" / "D000-01.jsonl"), (old, old))
    assert run.json(capsys, "save")["copied"] > 10
    assert run.json(capsys, "save")["copied"] == 0
    copy, back = afresh(clone), clone.parent / "back"
    shutil.rmtree(str(run.folder))  # the container is gone
    shutil.rmtree(str(outside))
    capsys.readouterr()

    assert wc.main(["restore", str(copy), str(back)]) == 0
    assert json.loads(capsys.readouterr().out)["not as saved"] == 0
    assert abs(os.path.getmtime(str(back / "work" / "out" / "D000-01.jsonl")) - old) < 1
    assert (back / "idx" / "D000" / "library.db").is_file()
    assert wc.main(["next", str(back), "w2", "--no-advance"]) == 0
    got = capsys.readouterr().out
    assert "reviewer A, round 1" in got and str(back) in got
    check = got.split("CHECK after each: ")[1].split("whole_claims.py ")[1]
    rev = back / "work" / "rev" / "D000-01.1.A.jsonl"
    code = (back / "work" / "sheets" / "D000-01.1.A.txt").read_text(encoding="utf-8")
    rows = [{"sheet": code.split("sheet ")[1].split()[0]}, *ok(1, 2)]
    rev.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert wc.main(check.strip().replace("<UNIT>", "D000-01").split()) == 0


def test_what_changed_is_saved_and_what_went_is_gone(run, clone, capsys):  # noqa: F811
    run.write("todo/a.jsonl", "one\n")
    run.write("todo/b.jsonl", "two\n")
    run("save")
    run.write("todo/a.jsonl", "three\n")
    (run.folder / "todo" / "b.jsonl").unlink()
    assert run.json(capsys, "save")["copied"] == 1
    copy = afresh(clone)
    assert (copy / "run" / "todo" / "a.jsonl").read_text(encoding="utf-8") == "three\n"
    assert not (copy / "run" / "todo" / "b.jsonl").exists()


def test_a_large_file_goes_in_pieces_and_comes_back_whole(run, clone, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(saving, "LARGE", 2000)
    data = os.urandom(9000)
    (run.folder / "pics").mkdir()
    (run.folder / "pics" / "big.jpg").write_bytes(data)
    run("save")
    copy, back = afresh(clone), clone.parent / "back"
    pieces = sorted((copy / "big" / "run" / "pics").iterdir())
    assert pieces and not (copy / "run" / "pics" / "big.jpg").exists()
    assert wc.main(["restore", str(copy), str(back)]) == 0
    assert (back / "pics" / "big.jpg").read_bytes() == data
    # a damaged copy is said to be one
    pieces[-1].unlink()
    shutil.rmtree(str(back))
    capsys.readouterr()
    assert wc.main(["restore", str(copy), str(back)]) == 1
    assert "NOT AS SAVED run/pics/big.jpg" in capsys.readouterr().out.replace(os.sep, "/")


def test_a_copy_goes_to_no_public_repository_and_not_to_main(run, clone, monkeypatch):  # noqa: F811
    git(clone, "checkout", "-q", "-b", "main")
    with pytest.raises(SystemExit, match="main"):
        run("save")
    git(clone, "checkout", "-q", "-b", "other")
    monkeypatch.setattr(filing, "why_not_private", NOT_PRIVATE)
    with pytest.raises(SystemExit, match="private"):
        run("save")
    assert not (clone / "run").exists()


def test_the_queue_saves_every_hour_from_the_start(run, clone, monkeypatch, capsys):  # noqa: F811
    begun = []
    monkeypatch.setattr(jobs, "start", lambda command, folder: begun.append(command))
    run("next", "w1")
    assert begun == ["advance", "save"]
    run("save")
    assert run.json(capsys, "status")["minutes since saved"] == 0
    run("next", "w1")
    assert begun == ["advance", "save", "advance"]
    saved = json.loads(run.text("saved.json"))
    run.write("saved.json", json.dumps(dict(saved, at=saved["at"] - 3700)))
    run("next", "w1")
    assert begun[-1] == "save"


# ---------------------------------------------------------------- the queue


def test_workers_kept_back_start_when_everything_is_read(run, capsys):  # noqa: F811
    run("keep", "w9")
    assert run.next("w9", capsys) == "TOO EARLY\n"
    kept = run.json(capsys, "status")["kept back"]
    assert kept == {"workers": ["w9"], "start them now": False}
    assert "ROLE: reader" in run.next("w1", capsys)
    run.batch.to_review(DOSE)
    assert run.json(capsys, "status")["kept back"]["start them now"] is True
    assert "reviewer A" in run.next("w9", capsys)


def test_a_limit_holds_the_transcribers_too(run, capsys):  # noqa: F811
    listed(run, 2)
    run("limit", "work", "--docs", "D009")
    capsys.readouterr()
    run("pictures-next", "t1")
    assert capsys.readouterr().out == "FINISHED\n"
    run("limit", "--clear")
    run("pictures-next", "t1")
    assert "ROLE: transcriber" in capsys.readouterr().out


def test_an_assignment_counts_its_pictures(run):  # noqa: F811
    meta = jobs.meta_of(str(run.batch.folder))
    folder = str(run.batch.folder)
    plain = jobs.weight(folder, meta, "R", "D000-01")
    run.write("pics/D000/p2.v.md", "word " * 300)
    assert jobs.weight(folder, meta, "R", "D000-01") == plain + 300
    tables = dict(meta, pictures=True)
    assert jobs.weight(folder, tables, "R", "D000-01") >= plain + 3 * jobs.PICTURE


def test_a_job_that_shows_no_file_is_named(run, capsys):  # noqa: F811
    run.next("w1", capsys)
    assert "no file yet" not in run.json(capsys, "status")
    given = json.loads(run.text("work/assigned.json"))
    given["R D000-01"]["t"] -= jobs.SILENT + 60
    run.write("work/assigned.json", json.dumps(given))
    assert run.json(capsys, "status")["no file yet"] == ["w1: R work/D000-01, 21 min"]
    run.batch.write("out/D000-01.jsonl", [DOSE])
    assert "no file yet" not in run.json(capsys, "status")


# ---------------------------------------------------------------- what the lead watches


def test_tokens_are_shared_among_the_jobs_an_agent_had(run, capsys):  # noqa: F811
    run.next("w1", capsys)
    finish(run, DOSE)
    capsys.readouterr()
    run.lines(
        "handed.jsonl",
        {"w": "w1", "batch": "work", "role": "R", "name": "D000-01", "words": 300},
        {"w": "w2", "batch": "work", "role": "A1", "name": "D000-01", "words": 100},
        {"w": "w2", "batch": "pics", "role": "W", "name": "D000/2", "words": 300},
        {"w": "w3", "batch": "work", "role": "T", "name": "D000", "words": 10},
    )
    got = run.json(capsys, "tokens", "--add", "w1=50,000", "w2=40000")
    assert got["agents without a number"] == ["w3"] and got["settled parts known"] == 0
    got = run.json(capsys, "tokens", "--add", "w3=5000")
    assert got["tokens by step"] == {
        "reading": 50000,
        "review, round 1": 10000,
        "transcribing": 30000,
        "twins": 5000,
    }
    assert got["tokens a part"] == 65000 and got["settled parts known"] == 1
    got = run.json(capsys, "tokens", "--add", "a1=700", "--step", "audit")
    assert got["tokens by step"]["audit"] == 700


def test_a_part_that_costs_too_much_stops_the_queue(run, monkeypatch, capsys):  # noqa: F811
    run.next("w1", capsys)
    finish(run, PLAIN)
    monkeypatch.setattr(watch, "ENOUGH", 1)
    assert run("tokens", "--add", "w1=180001", "last=5", "w2=5") == 1
    assert (run.folder / "STOP").exists() and "Show the owner" in capsys.readouterr().out
    run("stop", "--clear")
    assert run("tokens", "--limit", 200000) == 0 and not (run.folder / "STOP").exists()


def test_the_problem_logs_are_added_up(run, capsys):  # noqa: F811
    row = {"where": "work/D000-01 p. 2", "problem": "A footnote was cut off", "did": "looked"}
    run.lines("problems/w1.jsonl", dict(row, seen=2), dict(row, where="b9/D001-01", seen=9))
    run.lines("problems/w2.jsonl", row, dict(row, problem="Other", seen=1))
    assert run("problems", "work") == 0
    rows = [json.loads(x) for x in capsys.readouterr().out.splitlines()[-2:]]
    assert [(r["problem"], r["seen"]) for r in rows] == [
        ("A footnote was cut off", 3),
        ("Other", 1),
    ]
    run.write("problems/w3.jsonl", "the queue hung\n")
    assert run("problems") == 1
    assert "NOT IN THE FORMAT w3.jsonl line 1" in capsys.readouterr().out


def test_files_that_lie_elsewhere_are_named(run, tmp_path_factory):  # noqa: F811
    temporary = tmp_path_factory.mktemp("temporary")
    for name in ("bank", "bp.json", "library"):  # the test's own, not the run's
        path = run.folder / name
        if path.is_file():
            path.unlink()
    before = set(watch.strays(str(run.folder), elsewhere=str(temporary)))
    run.write("work/work/w1/count.py", "")
    run.write("work/out/D000-01.jsonl", "")
    run.write("problems/w1.jsonl", "")
    assert set(watch.strays(str(run.folder), elsewhere=str(temporary))) == before
    run.write("work/work/count.py", "")
    run.write("work/out/extract.txt", "")
    run.write("notes.md", "")
    (temporary / "fix.py").write_text("", encoding="utf-8")
    (temporary / "old.py").write_text("", encoding="utf-8")
    os.utime(str(temporary / "old.py"), (1, 1))
    found = set(watch.strays(str(run.folder), elsewhere=str(temporary))) - before
    assert {os.path.basename(p) for p in found} == {
        "count.py",
        "extract.txt",
        "notes.md",
        "fix.py",
    }
