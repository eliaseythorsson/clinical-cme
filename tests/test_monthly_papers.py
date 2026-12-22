# SPDX-License-Identifier: MIT
"""Issue #278: the monthly job proposes papers newer than the guideline a studied sub-topic cites
(docs/maintaining-guidelines.md, Part C). The maintainer's command `monthly-papers` (maintain.py,
never the engine) lists the sub-topics studied in the last month with their cited guidelines and
years, checks what a session found against #245's criteria 1 to 3, and adds it to the same
`suggested.jsonl` a round's close keeps (#277), under the same cap of five a calendar month.
Generated text only: no paper, journal article or guideline here is real."""

import datetime as dt
import json
import os
import shutil
import subprocess

import pytest

from conftest import MAINTAIN, ROOT, run_script
from examples import cme, maintain

TODAY = dt.date(2026, 11, 20)
MONTH = "2026-11"


def blueprint():
    """A two-level blueprint of widgets: two sub-topics citing generated guideline tags."""
    return {
        "WID": {
            "name": "Widgets",
            "weight": 1.0,
            "topics": {"WID-01": "Widget care", "WID-02": "Widget repair"},
            "subtopics": {
                "WID-01": {
                    "WID-01a": {
                        "label": "Widget dosing",
                        "points": [
                            "Which widget dose suits the large widget [WSG widgets 2020]",
                            "When the widget is stopped [WSG widgets 2020; WWG widget stops 2023]",
                        ],
                        "aspects": {"management": 1.0},
                    },
                    "WID-01b": {
                        "label": "Widget monitoring",
                        "points": ["How often the widget is checked [WSG widgets 2020]"],
                        "aspects": {"testing": 1.0},
                    },
                },
                "WID-02": {
                    "WID-02a": {
                        "label": "Widget mending",
                        "points": ["Glue or screws for a cracked widget [WRS mending 2018]"],
                        "aspects": {"management": 1.0},
                    },
                    "WID-02b": {
                        "label": "Widget history",
                        "points": ["Who first made widgets (no guideline)"],
                        "aspects": {"diagnosis": 1.0},
                    },
                },
            },
        }
    }


def ledger(library="someone/their-library"):
    st = cme.new_state(dt.date(2026, 9, 1))
    st["blueprint"] = blueprint()
    st["profile"]["library"] = library
    st["previous"] = [{"id": "S0001", "date": "2026-09-01", "items": [{"topic": "WID-02"}]}]
    st["sessions"] = [
        {
            "id": "S0002",
            "date": "2026-10-25",
            "items": [{"topic": "WID-01", "subtopic": "WID-01a", "mastery": 2}],
        },
        {
            "id": "S0003",
            "date": "2026-11-10",
            "items": [
                {"topic": "WID-01", "subtopic": "WID-01a", "mastery": 4},
                {"topic": "WID-02", "mastery": 5},
            ],
        },
    ]
    return st


def paper(n, **kw):
    """A found paper on WID-01a, newer than WSG widgets 2020, by criterion 1."""
    out = {
        "doi": "10.0000/widget.%d" % n,
        "kind": "RCT",
        "journal": "N Engl J Med",
        "year": 2024,
        "author": "Widgetson",
        "acronym": "WIDGET-%d" % n,
        "subtopic": "WID-01a",
        "guideline": "WSG widgets 2020",
        "criterion": 1,
    }
    out.update(kw)
    return out


def targets():
    return maintain.monthly_targets(ledger(), TODAY)["targets"]


def test_targets_are_the_subtopics_studied_in_the_month_weakest_first():
    doc = maintain.monthly_targets(ledger(), TODAY)
    assert doc["since"] == "2026-10-20"
    subs = [t["subtopic"] for t in doc["targets"]]
    # WID-01a was recorded as itself (mean 3.0); WID-02's round recorded the topic only, so its
    # sub-topic with a cited guideline stands for it (WID-02b cites none); WID-01b was not studied
    assert subs == ["WID-01a", "WID-02a"]
    first = doc["targets"][0]
    assert first["score"] == 3.0 and first["whole_topic"] is False
    assert first["rounds"] == ["2026-10-25", "2026-11-10"]
    assert first["journals"] == ["NEJM", "Lancet", "JAMA", "BMJ"]
    assert first["points"][1] == {
        "point": "When the widget is stopped",
        "guidelines": [
            {"tag": "WSG widgets 2020", "year": 2020},
            {"tag": "WWG widget stops 2023", "year": 2023},
        ],
    }
    assert doc["targets"][1]["whole_topic"] is True


def test_found_paper_is_checked_against_its_criterion():
    t = targets()
    rec, why = maintain.check_found(paper(1), t)
    assert why is None
    assert rec["criteria"] == [1] and rec["sessions"] == [] and rec["topics"] == ["WID-01a"]
    refusals = {
        "neither": paper(1, doi=None),
        "doi": paper(1, doi="widget"),
        "pmid": paper(1, doi=None, pmid="12a"),
        "kind": paper(1, kind="editorial"),
        "subtopic": paper(1, subtopic="WID-01b"),
        "guideline": paper(1, guideline="WRS mending 2018"),
        "year": paper(1, year=2019),
        "crit": paper(1, criterion=4),
        "leading": paper(1, journal="Widget Quarterly"),
        "leading kind": paper(1, kind="review"),
        "row": paper(1, criterion=2),
        "cites": paper(1, criterion=3),
    }
    for name, found in refusals.items():
        rec, why = maintain.check_found(found, t)
        assert rec is None and why, name
    rec, why = maintain.check_found(
        paper(1, kind="review", journal="Widget Quarterly", criterion=3, cited_by="WSG 2026"), t
    )
    assert why is None and rec["cited_by"] == ["WSG 2026"] and rec["criteria"] == [3]
    rec, why = maintain.check_found(paper(1, criterion=2, contradicts="abc123:4"), t)
    assert why is None and rec["contradicts"] == ["abc123:4"]
    # a URL form of the DOI is read as the DOI; a name field is made one line of plain text
    rec, why = maintain.check_found(
        paper(1, doi="https://doi.org/10.0000/Widget.9", author="Widget\n<b>son"), t
    )
    assert rec["doi"] == "10.0000/widget.9" and "\n" not in rec["author"]
    assert "<b" not in rec["author"]


def test_cap_counts_the_closes_and_the_jobs_together():
    shown = [
        dict(cme._paper_record(dict(paper(90 + i), sessions=["S0002"])), shown=MONTH)
        for i in range(2)
    ]
    found = [paper(i) for i in range(1, 6)]
    found.insert(1, paper(7, criterion=3, cited_by="WSG 2026"))
    found.append(paper(1))  # found twice
    found.append(paper(90))  # already named by a close
    after, named, refused, over = maintain.add_monthly(shown, found, targets(), TODAY)
    # three left this month: criterion 1 before 3 (PAPER_CRITERIA_ORDER), as found within it
    assert [r["acronym"] for r in named] == ["WIDGET-1", "WIDGET-2", "WIDGET-3"]
    assert [r["acronym"] for r in over] == ["WIDGET-4", "WIDGET-5", "WIDGET-7"]
    assert [x["line"] for x in refused] == [7, 8]
    by = {r["acronym"]: r for r in after}
    assert by["WIDGET-1"]["shown"] == MONTH and by["WIDGET-1"]["shown_in"] == "monthly-2026-11"
    assert by["WIDGET-7"]["shown"] is None and by["WIDGET-7"]["criteria"] == [3]
    assert len(after) == 8
    # a close later this month names nothing more: the cap is reached
    assert cme.papers_to_show(after, MONTH, sid="S0004") == []
    # next month a close may name what the job left over the cap
    left = cme.papers_to_show(after, "2026-12", sid="S0005")
    assert {r["acronym"] for r in left} == {"WIDGET-4", "WIDGET-5", "WIDGET-7"}


def test_a_paper_found_by_its_doi_and_by_its_pubmed_id_is_named_once():
    found = [paper(1, pmid="111"), paper(2, doi=None, pmid="111")]
    after, named, refused, over = maintain.add_monthly([], found, targets(), TODAY)
    assert len(after) == 1 and len(named) == 1 and over == []
    assert refused == [{"line": 2, "why": "found twice"}]
    # and one the list holds by its PubMed id only, named before, is not named again
    after, named, refused, _ = maintain.add_monthly(after, [paper(3, pmid="111")], targets(), TODAY)
    assert named == [] and refused[0]["why"].startswith("already named")


def test_command_writes_the_list_the_engine_reads(tmp_path):
    work = str(tmp_path)
    state = os.path.join(work, "state.json")
    with open(state, "w") as fh:
        json.dump(ledger(), fh)
    papers = os.path.join(work, "suggested.jsonl")
    tfile = os.path.join(work, "t", "targets.json")
    r = run_script(
        MAINTAIN,
        ["monthly-papers", "--ledger", state, "--papers", papers, "--targets", tfile]
        + ["--today", TODAY.isoformat()],
    )
    out = json.loads(r.stdout)
    assert out["targets"] == 2 and out["left"] == 5 and out["then"] == "search"
    assert out["search"] == 2
    assert out["library"] == "someone/their-library"
    found = os.path.join(work, "found.jsonl")
    with open(found, "w") as fh:
        fh.write("\n".join(json.dumps(paper(i)) for i in range(1, 7)) + "\nnot json\n")
    args = ["monthly-papers", "--found", found, "--targets", tfile, "--papers", papers]
    args += ["--today", TODAY.isoformat(), "--searched", "2"]
    r = run_script(MAINTAIN, args + ["--dry-run"])
    out = json.loads(r.stdout)
    assert out["dry_run"] and out["changed"] and not os.path.exists(papers)
    r = run_script(MAINTAIN, args)
    out = json.loads(r.stdout)
    assert len(out["named"]) == 5 and len(out["over_cap"]) == 1
    assert out["refused"] == [{"line": 7, "why": "not a JSON object"}]
    assert out["named"][0] == {
        "ref": "Widgetson et al., NEJM 2024 (WIDGET-1)",
        "criterion": "a trial or meta-analysis in a leading journal",
        "link": "https://doi.org/10.0000/widget.1",
        "save_as": "Widgetson NEJM 2024 WIDGET-1.pdf",
    }
    assert out["line"].startswith("5 papers worth adding: Widgetson et al., NEJM 2024 (WIDGET-1)")
    assert out["searched_line"] == "searched 2 of 2 targets" and out["searches_refused"] == 0
    records = cme.read_papers(papers)
    assert len(records) == 6 and sum(1 for r in records if r["shown"] == MONTH) == 5
    # run again, nothing changes: the papers were named
    out = json.loads(run_script(MAINTAIN, args).stdout)
    assert not out["changed"] and out["named"] == [] and len(out["refused"]) == 6
    r = run_script(
        MAINTAIN,
        ["monthly-papers", "--ledger", state, "--papers", papers, "--targets", tfile]
        + ["--today", TODAY.isoformat()],
    )
    out = json.loads(r.stdout)
    assert out["left"] == 0 and out["then"].startswith("nothing to search")


def test_a_search_that_was_refused_is_not_a_search_that_found_nothing(tmp_path):
    """#500: when the turn's web searches were used up, Part C found nothing because it did not
    look. The command is told how the search went and says so in words; without that it refuses."""
    work = str(tmp_path)
    state, papers = os.path.join(work, "state.json"), os.path.join(work, "suggested.jsonl")
    tfile, found = os.path.join(work, "targets.json"), os.path.join(work, "found.jsonl")
    with open(state, "w") as fh:
        json.dump(ledger(), fh)
    run_script(
        MAINTAIN,
        ["monthly-papers", "--ledger", state, "--papers", papers, "--targets", tfile]
        + ["--today", TODAY.isoformat()],
    )
    open(found, "w").close()
    args = ["monthly-papers", "--found", found, "--targets", tfile, "--papers", papers]
    args += ["--today", TODAY.isoformat()]

    def line(*more):
        out = json.loads(run_script(MAINTAIN, args + list(more)).stdout)
        assert out["named"] == [] and out["line"] is None and not out["changed"]
        return out["searched_line"]

    assert line("--searched", "0", "--refused", "3") == (
        "not searched: every web search was refused (3)"
    )
    assert line("--searched", "0") == "not searched"
    assert line("--searched", "1", "--refused", "2") == (
        "searched 1 of 2 targets, 2 web searches refused"
    )
    assert line("--searched", "2") == "searched 2 of 2 targets"
    for bad in (
        [],
        ["--searched", "3"],
        ["--searched", "-1"],
        ["--searched", "1", "--refused", "-1"],
    ):
        r = run_script(MAINTAIN, args + bad)
        assert r.returncode == 2 and "--searched" in json.loads(r.stdout)["error"]
    assert not os.path.exists(papers)
    assert maintain.searched_line(0, 0, 0) == "no target to search"


def test_command_refuses_without_its_files(tmp_path):
    r = run_script(MAINTAIN, ["monthly-papers", "--found", str(tmp_path / "f.jsonl")])
    assert r.returncode == 2 and json.loads(r.stdout)["ok"] is False


def test_a_target_whose_guideline_has_no_year_is_named(tmp_path):
    """#503: a cited guideline without a year (a product text, a law) leaves Part C no year to
    search after: the targets output names it, among the targets the run searches."""
    st = ledger()
    st["blueprint"]["WID"]["subtopics"]["WID-02"]["WID-02a"]["points"] = [
        "Glue or screws for a cracked widget [WRS mending text]"
    ]
    state = tmp_path / "state.json"
    state.write_text(json.dumps(st))
    args = ["monthly-papers", "--ledger", str(state), "--papers", str(tmp_path / "s.jsonl")]
    args += ["--targets", str(tmp_path / "t.json"), "--today", TODAY.isoformat()]
    out = json.loads(run_script(MAINTAIN, args).stdout)
    assert out["no_year"] == [{"subtopic": "WID-02a", "tag": "WRS mending text"}]
    doc = json.loads((tmp_path / "t.json").read_text())
    assert doc["targets"][1]["points"][0]["guidelines"] == [
        {"tag": "WRS mending text", "year": None}
    ]
    # a ledger whose guidelines all have years names none
    state.write_text(json.dumps(ledger()))
    assert json.loads(run_script(MAINTAIN, args).stdout)["no_year"] == []


@pytest.mark.skipif(not shutil.which("git"), reason="no git")
@pytest.mark.parametrize("held", ["OLD", None])
@pytest.mark.parametrize("reachable", [True, False])
def test_the_list_goes_back_with_git_first(tmp_path, held, reachable):
    write_back(tmp_path, held, held, True, reachable)


@pytest.mark.skipif(not shutil.which("git"), reason="no git")
@pytest.mark.parametrize("held, read", [("NEWER", "OLD"), ("NEWER", None), (None, "OLD")])
def test_git_never_writes_over_a_list_changed_since_it_was_read(tmp_path, held, read):
    write_back(tmp_path, held, read, False, True)


def write_back(tmp_path, held, read, wrote, reachable):
    """Part C step 7's block, run as written: git writes the list only over the copy step 3 read
    (its sha), and `gh`, a stub here, is asked only when git did not write."""
    with open(os.path.join(ROOT, "docs", "maintaining-guidelines.md"), encoding="utf-8") as fh:
        text = fh.read()
    block = text[text.index("7. **Put it back** when `changed`") :].split("```\n")[1]
    github, seed, papers = tmp_path / "github", tmp_path / "seed", tmp_path / "papers"
    origin, stub = github / "someone" / "library", tmp_path / "bin"
    papers.mkdir()
    stub.mkdir()
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    out = {"check": True, "capture_output": True, "text": True}
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(
        ["git", "-C", str(origin), "config", "uploadpack.allowFilter", "true"], check=True
    )
    subprocess.run(["git", "init", "-q", "-b", "main", str(seed)], check=True)
    (seed / "confirmed.jsonl").write_text("ROWS\n")
    if held:
        (seed / "suggested.jsonl").write_text(held + "\n")
    subprocess.run(git + ["-C", str(seed), "add", "."], check=True)
    subprocess.run(git + ["-C", str(seed), "commit", "-q", "-m", "seed"], check=True)
    subprocess.run(["git", "-C", str(seed), "push", "-q", str(origin), "main"], **out)
    sha = ""
    if read:
        hashed = ["git", "hash-object", "--stdin"]
        sha = subprocess.run(hashed, input=read + "\n", **out).stdout
    (papers / "sha.txt").write_text(sha)
    (papers / "suggested.jsonl").write_text("ADDED\n")
    (stub / "gh").write_text('#!/bin/sh\necho "$@" > "%s"\n' % (tmp_path / "gh_asked"))
    (stub / "gh").chmod(0o755)
    env = dict(
        os.environ,
        PATH="%s%s%s" % (stub, os.pathsep, os.environ.get("PATH", "")),
        GIT_CONFIG_COUNT="1",
        GIT_CONFIG_KEY_0="url.%s/.insteadOf" % github.as_uri(),
        GIT_CONFIG_VALUE_0="https://github.com/",
        GIT_ALLOW_PROTOCOL="file",
    )
    env.pop("LIB", None)  # the block names the library itself: a fresh shell holds no LIB
    library = "someone/library" if reachable else "someone/no-such-library"
    block = block.replace("<profile.library>", library).replace("/tmp/papers", str(papers))
    subprocess.run(["bash", "-c", block], env=env, check=True)
    by_git = wrote and reachable
    tree = subprocess.run(["git", "-C", str(origin), "ls-tree", "--name-only", "main"], **out)
    names = tree.stdout.split()
    assert "confirmed.jsonl" in names and ("suggested.jsonl" in names) is bool(held or by_git)
    if "suggested.jsonl" in names:
        show = subprocess.run(["git", "-C", str(origin), "show", "main:suggested.jsonl"], **out)
        assert show.stdout == ("ADDED" if by_git else held) + "\n"
    asked = tmp_path / "gh_asked"
    assert asked.exists() is not by_git
    if not by_git:
        assert ("sha=" + sha.strip() in asked.read_text()) is bool(read)
