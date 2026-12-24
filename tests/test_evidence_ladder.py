# SPDX-License-Identifier: MIT
"""Issue #273 (part of #251): the ladder in a round. The small files come first (the library's
topic cards and its confirmed rows), and the library's database only when a claim misses them;
each claim of an evidence file says which step settled it, and `finish-prepare` counts them.
Every text here is generated; none is a guideline's."""

import json
import os
import shutil
import subprocess

import pytest

from examples import cme
from test_evidence import ei
from test_finish_prepare import DAY, Next
from test_topic_cards import PREGNANCY, cite, library

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

TAG = "WS widgets 2031"


def small_files_only(work, confirm=()):
    """The work folder as a round starts it: the library built, the rows `confirm` confirmed by
    an earlier check, then the index and the database taken away (they stay where the library
    is), leaving cards.jsonl and confirmed.jsonl. Returns the cards."""
    cards = library(work)
    for rid in confirm:
        work.run_json(
            "--today", "2031-02-01", "evidence-confirm", "--work", work.path, "--row", rid
        )
    os.remove(work.p("library.db"))
    return cards


def pregnancy_rid(cards):
    return next(r["id"] for c in cards[1:] for r in c["rows"] if r["text"] == PREGNANCY)


def match(work, *finds):
    args = []
    for n, words in enumerate(finds, 1):
        args += ["--find", "%d=%s" % (n, words), "--tag", "%d=%s" % (n, TAG)]
    return work.run_json("evidence-match", "--work", work.path, *args)


def test_a_confirmed_row_on_the_card_settles_without_the_database(work):
    cards = library(work)
    rid = pregnancy_rid(cards)
    small_files_only(work, confirm=[rid])
    claim = cite(work, rid)
    (row,) = claim["cited"]
    assert (row["source"], row["status"], row["text"]) == ("cards", "confirmed", PREGNANCY)
    assert "passage" not in row
    out = work.run_json(
        "evidence-match", "--work", work.path, "--find", "1=sprocket therapy; pregnancy",
        "--tag", "1=" + TAG, "--row", "1=" + rid,
    )  # fmt: skip
    assert out["indexes"][0]["source"] == "cards" and out["indexes"][0]["passages"] == 0
    assert "misses" not in out and "then" not in out


def test_an_unconfirmed_row_is_a_miss_and_the_library_is_asked_for(work):
    cards = small_files_only(work)
    rid = pregnancy_rid(cards)
    out = work.run_json(
        "evidence-match", "--work", work.path, "--find", "1=sprocket therapy; pregnancy",
        "--tag", "1=" + TAG, "--row", "1=" + rid, "--find", "2=zebra; paddock",
    )  # fmt: skip
    (row,) = out["claims"][0]["cited"]
    assert row["status"] == "unconfirmed" and "passage" not in row  # no page to read it against
    assert out["misses"] == ["1", "2"] and out["library"] == "not brought in"
    # rows may come back: the checker is sent to their steps and to rule 16 (issue #483)
    assert "evidence_rows.md" in out["read"] and "standards_evidence.md" in out["read"]
    assert "library.db.gz" in out["then"] and "again" in out["then"]
    # brought in: the same claim gets its passage, and nothing is missed any more
    library(work)
    out = work.run_json(
        "evidence-match", "--work", work.path, "--find", "1=sprocket therapy; pregnancy",
        "--tag", "1=" + TAG, "--row", "1=" + rid,
    )  # fmt: skip
    (row,) = out["claims"][0]["cited"]
    assert row["source"] == "personal" and row["passage"]["locator"].startswith("p. 4")
    assert "misses" not in out and out["indexes"][0]["form"] == "database"


def test_a_confirmed_row_the_cards_hold_is_found_by_the_claims_words_too(work):
    cards = library(work)
    small_files_only(work, confirm=[pregnancy_rid(cards)])
    out = match(work, "sprocket therapy; pregnancy")
    (claim,) = out["claims"]
    assert claim["rows"][0]["text"] == PREGNANCY and claim["rows"][0]["status"] == "confirmed"
    assert claim["found"] == [] and "misses" not in out


def test_the_library_is_fetched_from_where_the_ledger_says(work):
    small_files_only(work)
    state = work.p("state_read.json")
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"profile": {"library": "someone/their-library"}}, f)
    work.write("work.json", {"state": state})
    out = match(work, "zebra; paddock")
    assert out["misses"] == ["1"]
    assert "gh api 'repos/someone/their-library/contents/library.db.gz?ref=index'" in out["then"]
    # issue #386: git when gh fails, into a .part file renamed only when a route succeeded
    assert "fetch -q --depth 1 --filter=blob:none origin index" in out["then"]
    assert "remote add origin https://github.com/someone/their-library" in out["then"]
    assert "$d" not in out["then"] and "mktemp" not in out["then"]  # paths in full (#392)
    target = os.path.join(work.path, "library.db.gz")
    assert "mv %s.part %s" % (target, target) in out["then"]
    # a folder the learner keeps it in
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"profile": {"library": "/Users/someone/library"}}, f)
    assert "from the folder /Users/someone/library" in match(work, "zebra; paddock")["then"]


def test_a_round_prepared_ahead_finds_the_ledger_above_next(work):
    state = work.p("state_read.json")
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"profile": {"library": "someone/their-library"}}, f)
    work.write("work.json", {"state": state})
    os.makedirs(work.p("next"))
    nxt = work.p("next")
    out = work.run_json("evidence-match", "--work", nxt, "--find", "1=zebra; paddock")
    # nothing in next/ yet: the learner keeps a library, so it is to be brought in
    assert out["indexes"] == [] and out["library"] == "not brought in"
    assert os.path.join(nxt, "library.db.gz") in out["then"]


def test_a_learner_without_a_library_has_no_misses(work):
    out = work.run_json("evidence-match", "--work", work.path, "--find", "1=zebra; paddock")
    assert out["indexes"] == [] and "library" not in out and "then" not in out


def test_a_library_brought_in_without_rows_sends_the_checker_to_no_file_about_rows(work):
    """Issue #567: the learner keeps a library (the ledger names it), its passages are in the
    work folder but it has no rows, and no row is cited: no row can come back, so no `read`."""
    from test_evidence import PERSONAL, write

    state = work.p("state_read.json")
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"profile": {"library": "someone/their-library"}}, f)
    work.write("work.json", {"state": state})
    write(work.p("library.jsonl.gz"), PERSONAL)
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=atrial fibrillation; anticoagulation", "--tag", "1=ESC AF 2024",
    )  # fmt: skip
    assert out["indexes"][0]["source"] == "personal" and "rows" not in out["indexes"][0]
    assert out["claims"][0]["found"] and "rows" not in out["claims"][0]
    assert "read" not in out and "misses" not in out and "then" not in out


# Each cause of the `read` line, alone (issue #567): dropping any one of them turns a test red.


def test_a_library_brought_in_with_rows_gives_the_read_line_by_its_rows_alone(work):
    library(work)  # the database with rows; no ledger names a library, nothing is cited
    out = match(work, "zebra; paddock")
    assert out["indexes"][0]["source"] == "personal" and out["indexes"][0]["rows"]
    assert "misses" not in out
    assert "evidence_rows.md" in out["read"]


def test_misses_alone_give_the_read_line(work):
    from test_evidence import OPEN, write

    state = work.p("state_read.json")
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"profile": {"library": "someone/their-library"}}, f)
    work.write("work.json", {"state": state})
    write(work.p("evidence_open.jsonl.gz"), OPEN, plain=True)  # an index without rows
    out = work.run_json("evidence-match", "--work", work.path, "--find", "1=sepsis; fluids")
    assert [i["source"] for i in out["indexes"]] == ["open"] and "rows" not in out["indexes"][0]
    assert out["misses"] == ["1"]
    assert "evidence_rows.md" in out["read"]


def test_a_cited_row_alone_gives_the_read_line(work):
    from test_evidence import OPEN, write

    write(work.p("evidence_open.jsonl.gz"), OPEN, plain=True)  # no rows, no library kept
    out = work.run_json(
        "evidence-match", "--work", work.path, "--find", "1=sepsis; fluids", "--row", "1=r-none"
    )
    assert out["claims"][0]["cited"] == [{"row": "r-none", "found": False}]
    assert "rows" not in out["indexes"][0] and "misses" not in out
    assert "evidence_rows.md" in out["read"]


# ---------------------------------------------------------------- the steps, counted


STEPS = """### 1. one
**Status:** confirmed
**Settled by:** confirmed row
### 2. two
**Status:** confirmed
**Settled by:** card (read against p. 4, then confirmed)
### 3. three
**Status:** changed
**Settled by:** row
### 4. four
**Status:** confirmed
**Settled by:** passage
### 5. five
**Status:** confirmed
**Settled by:** web
### 6. six
**Status:** not verified
**Tried:** PubMed abstract (no figure); Europe PMC (abstract only)
**Settled by:** not settled
### 7. seven
**Status:** confirmed

## Cards

- a/b | verified | SECRET-SOURCE | 2030

Checked: 2031-01-02, 7 claims, 1 not verified
Keys contradicted: 0
"""


def test_each_claims_step_is_read_from_its_settled_by_line():
    assert cme.ladder_steps(STEPS) == {
        "confirmed row": 1,
        "card": 1,
        "row": 1,
        "passage": 1,
        "web": 1,
        "not settled": 1,
        "unrecorded": 1,
    }
    assert cme.ladder_steps("") == {}
    assert cme.LADDER_STEPS[:6] == (
        "confirmed row",
        "agreed reading",  # counted apart from a confirmed row (issue #370)
        "card",
        "row",
        "passage",
        "web",
    )


def test_finish_prepare_counts_the_steps_per_file_and_in_all(tmp_path):
    nxt = Next(tmp_path).setup()
    nxt.write(os.path.join("next", "evidence_questions.md"), STEPS)
    nxt.write(
        os.path.join("next", "evidence_case.md"),
        "### 1. x\n**Status:** confirmed\n**Settled by:** confirmed row\n\n"
        "Checked: %s, 1 claims, 0 not verified\nKeys contradicted: 0\n" % DAY,
    )
    r = nxt.run("finish-prepare", "--work", nxt.path)
    out = json.loads(r.stdout)
    assert out["steps"]["evidence_case.md"] == {"confirmed row": 1}
    assert out["steps_total"]["confirmed row"] == 2 and out["steps_total"]["unrecorded"] == 1
    assert "SECRET" not in r.stdout


def test_the_briefs_name_the_steps_and_the_order():
    here = os.path.join(os.path.dirname(cme.__file__), "..", "references")
    with open(os.path.join(here, "evidence_check.md"), encoding="utf-8") as fh:
        check = fh.read()
    with open(os.path.join(here, "evidence_library.md"), encoding="utf-8") as fh:
        lib = fh.read()
    assert "**Settled by:**" in check and "`misses`" in check
    assert "`read`" in check and "evidence_rows.md" in check  # where the rows' steps are (#483)
    for step in cme.LADDER_STEPS:
        assert "`%s`" % step in check, step
    assert "only when a claim misses" in lib and "Economy" in lib


def test_the_simulation_report_gives_each_claims_step_by_number(tmp_path):
    from test_sim_standards import simulate

    work = tmp_path / "work"
    (work / "next").mkdir(parents=True)
    (work / "evidence_questions.md").write_text(STEPS, encoding="utf-8")
    (work / "next" / "evidence_case.md").write_text(
        "### 1. SECRET\n**Settled by:** passage\nChecked: x, 1 claims, 0 not verified\n"
        "Keys contradicted: 0\n",
        encoding="utf-8",
    )
    ladder = simulate.check_ladder(str(work))
    assert [c["step"] for c in ladder["files"]["evidence_questions.md"]][:2] == [
        "confirmed row",
        "card",
    ]
    assert ladder["files"][os.path.join("next", "evidence_case.md")] == [
        {"claim": 1, "step": "passage"}
    ]
    assert ladder["totals"]["passage"] == 2 and ladder["totals"]["unrecorded"] == 1
    text = "\n".join(simulate.ladder_markdown(ladder))
    assert "## Check ladder" in text and "SECRET" not in text and "Totals: confirmed row 1" in text


@pytest.mark.skipif(not shutil.which("git"), reason="no git")
def test_the_fetch_falls_back_to_git_when_gh_fails(tmp_path):
    """Issue #386: the command `then` gives, run by a shell where `gh` fails, brings the
    database in with git (a bare repository stands in for GitHub); a repository that has no
    such file leaves nothing behind and fails."""
    origin = tmp_path / "github" / "someone" / "their-library"
    seed = tmp_path / "seed"
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    subprocess.run(
        ["git", "-C", str(origin), "config", "uploadpack.allowFilter", "true"], check=True
    )
    subprocess.run(["git", "init", "-q", "-b", "index", str(seed)], check=True)
    (seed / "library.db.gz").write_bytes(b"the database")
    subprocess.run(git + ["-C", str(seed), "add", "."], check=True)
    subprocess.run(git + ["-C", str(seed), "commit", "-q", "-m", "index"], check=True)
    subprocess.run(["git", "-C", str(seed), "push", "-q", str(origin), "index"], check=True)
    stub = tmp_path / "bin"
    stub.mkdir()
    (stub / "gh").write_text(  # gh writes its error body to the file it was pointed at
        "#!/bin/sh\necho '{\"message\": \"Bad credentials\"}'\necho 'gh: not logged in' >&2\nexit 1\n"
    )
    (stub / "gh").chmod(0o755)
    env = dict(
        os.environ,
        PATH="%s%s%s" % (stub, os.pathsep, os.environ.get("PATH", "")),
        GIT_CONFIG_COUNT="1",
        GIT_CONFIG_KEY_0="url.%s/.insteadOf" % (tmp_path / "github").as_uri(),
        GIT_CONFIG_VALUE_0="https://github.com/",
        GIT_ALLOW_PROTOCOL="file",
        TMPDIR=str(tmp_path / "tmp"),
    )
    (tmp_path / "tmp").mkdir()
    work = tmp_path / "my work"  # a space in the path
    work.mkdir()
    command = cme.library_fetch(str(work), "someone/their-library")
    run = subprocess.run(["sh", "-c", command], env=env, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert (work / "library.db.gz").read_bytes() == b"the database"
    assert sorted(os.listdir(work)) == ["library.db.gz"]
    assert os.listdir(str(tmp_path / "tmp")) == []  # no copy of the library left behind
    command = cme.library_fetch(str(work), "someone/no-such-library")
    run = subprocess.run(["sh", "-c", command], env=env, capture_output=True, text=True)
    assert run.returncode != 0
    assert sorted(os.listdir(work)) == ["library.db.gz"]  # gh's error body did not replace it
    assert (work / "library.db.gz").read_bytes() == b"the database"
    assert os.listdir(str(tmp_path / "tmp")) == []


@pytest.mark.skipif(not shutil.which("git"), reason="no git")
def test_the_library_is_written_back_with_git_first_and_the_line_works(tmp_path):
    """#606 (S0052): a cloud session's proxy refused the write by `gh`, and git's push worked, so
    evidence_library.md gives git first. Its line, run as written, changes that one file only,
    leaves no copy behind, and fails when the repository is out of reach."""
    here = os.path.join(os.path.dirname(cme.__file__), "..", "references")
    with open(os.path.join(here, "evidence_library.md"), encoding="utf-8") as fh:
        text = fh.read()
    back = text[text.index("- **Put it back** once the checkers are done") :]
    assert back.index("**with git first**") < back.index(".library-push") < back.index("-X PUT")
    papers = " ".join(text[text.index("- **Put it back** after the close") :].split())
    assert papers.index("git first") < papers.index("then `gh`")
    command = back.split("```\n")[1]
    github = tmp_path / "github"
    origin = github / "someone" / "their-library"
    seed = tmp_path / "seed"
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(
        ["git", "-C", str(origin), "config", "uploadpack.allowFilter", "true"], check=True
    )
    subprocess.run(["git", "init", "-q", "-b", "main", str(seed)], check=True)
    (seed / "confirmed.jsonl").write_text("OLD\n")
    (seed / "suggested.jsonl").write_text("PAPERS\n")
    subprocess.run(git + ["-C", str(seed), "add", "."], check=True)
    subprocess.run(git + ["-C", str(seed), "commit", "-q", "-m", "seed"], check=True)
    subprocess.run(["git", "-C", str(seed), "push", "-q", str(origin), "main"], check=True)
    env = dict(
        os.environ,
        GIT_CONFIG_COUNT="1",
        GIT_CONFIG_KEY_0="url.%s/.insteadOf" % github.as_uri(),
        GIT_CONFIG_VALUE_0="https://github.com/",
        GIT_ALLOW_PROTOCOL="file",
    )
    work = tmp_path / "my work"
    work.mkdir()
    (work / "confirmed.jsonl").write_text("NEW\n")

    def write_back(repo):
        line = command.replace("<work>", str(work)).replace("<owner>/<repo>", repo)
        return subprocess.run(["sh", "-c", line], env=env, capture_output=True, text=True)

    def held(name):
        show = ["git", "-C", str(origin), "show", "main:" + name]
        return subprocess.run(show, check=True, capture_output=True, text=True).stdout

    run = write_back("someone/their-library")
    assert run.returncode == 0, run.stderr
    assert held("confirmed.jsonl") == "NEW\n" and held("suggested.jsonl") == "PAPERS\n"
    assert write_back("someone/no-such-library").returncode != 0
    assert os.listdir(work) == ["confirmed.jsonl"]


def test_a_played_rounds_claims_are_counted_with_the_banks_apart():
    text = "".join(
        "### %d. a made-up claim\n**Status:** confirmed\n**Settled by:** %s\n\n" % (n, by)
        for n, by in enumerate(("bank", "web", "bank", "confirmed row"), 1)
    )
    text += "Checked: 2026-12-09, 4 claims, 0 not verified\nKeys contradicted: 0\n"
    assert cme.settled_by([text, text]) == {"bank": 4, "confirmed row": 2, "web": 2}
    assert cme.settled_by([]) == {}
