# SPDX-License-Identifier: MIT
"""Issue #277: papers worth adding. A claim the evidence check settled on the web from a paper names
it on a `Paper:` line (references/evidence_check.md §4); with a library, `close` keeps the papers in
a running list beside the library's index (`suggested.jsonl`) and names, in one line, those that
meet a criterion (#245), at most five a calendar month. Generated text only: no paper, journal
article or guideline here is real."""

import json
import os
import shutil

from conftest import ROUND, SKILL
from examples import cme
from test_keys import Q_KEYS
from test_turn import Turns, fill_reflection, play

DAY = "2026-11-01"
LIB = "someone/their-library"


def block(n, paper=None, step="web", blocks="Q1 missed"):
    """One claim block of an evidence file, settled by `step`, with a `Paper:` line when given."""
    return (
        "### %d. Widgets settle the widget question\n"
        "**Status:** confirmed\n"
        "**What the source says:** widgets do.\n"
        "**Source:** Widget Society, widget trial, 2024.\n"
        "**Blocks:** %s\n"
        "**Settled by:** %s\n"
        "%s" % (n, blocks, step, "**Paper:** %s\n" % paper if paper else "")
    )


def evidence_file(*blocks):
    return "".join(blocks) + "\nChecked: %s, %d claims, 0 not verified\nKeys contradicted: 0\n" % (
        DAY,
        len(blocks),
    )


TRIAL = (
    "doi:10.9999/widget.0001 | pmid:90000001; kind: RCT; journal: Blood; year: 2024; "
    "author: Gadget; acronym: WIDGET-1; contradicts row: none"
)
REVIEW = "pmid:90000002; kind: review; journal: Widget Reviews; year: 2023; author: Sprocket"


# ---------------------------------------------------------------- the Paper line


def test_the_paper_line_is_read_with_markdown_noise_and_missing_parts():
    text = evidence_file(
        block(
            1,
            "`doi:10.9999/Widget.0001` | PMID: 90000001; kind: *randomised trial*; "
            "journal: _N Engl J Med_; year: 2024.",
            blocks="Q1 missed, Q2.1 missed",
        ).replace("**Paper:**", "- **Paper**:"),
        block(2, "https://doi.org/10.9999/widget.0002"),
        block(3, "kind: RCT; journal: Blood"),  # no id: not read
        block(4, TRIAL, step="passage"),  # not settled on the web: not a suggestion
        block(5),
    )
    notes = cme.paper_notes(text)
    assert notes == [
        {
            "doi": "10.9999/widget.0001",
            "pmid": "90000001",
            "kind": "RCT",
            "journal": "N Engl J Med",
            "year": "2024",
            "author": None,
            "acronym": None,
            "contradicts": None,
            "blocks": ["Q1", "Q2"],
        },
        {
            "doi": "10.9999/widget.0002",
            "pmid": None,
            "kind": None,
            "journal": None,
            "year": None,
            "author": None,
            "acronym": None,
            "contradicts": None,
            "blocks": ["Q1"],
        },
    ]
    assert (
        cme.paper_line("pmid:1; kind: meta analysis; contradicts row: abc123:4.2")["contradicts"]
        == "abc123:4.2"
    )
    assert cme.paper_line("pmid:1; kind: network meta-analysis")["kind"] == "meta-analysis"
    assert cme.paper_line("pmid:1; kind: Systematic review")["kind"] == "systematic review"
    # the ladder's counts are as they were
    assert cme.ladder_steps(text) == {"passage": 1, "web": 4}


def test_the_file_name_the_reference_and_the_link():
    rec = cme.merge_papers(
        [
            {
                "doi": "10.9999/W.1",
                "author": "Gadget",
                "journal": "N Engl J Med",
                "year": "2024",
                "acronym": "WIDGET-1",
            }
        ]
    )[0]
    assert cme.paper_file_name(rec) == "Gadget NEJM 2024 WIDGET-1.pdf"
    assert cme.paper_ref(rec) == "Gadget et al., NEJM 2024 (WIDGET-1)"
    assert cme.paper_link(rec) == "https://doi.org/10.9999/w.1"
    bare = cme.merge_papers([{"pmid": "90000003"}])[0]
    assert cme.paper_file_name(bare) == "pmid 90000003.pdf"
    assert cme.paper_link(bare) == "https://pubmed.ncbi.nlm.nih.gov/90000003/"
    odd = cme.merge_papers([{"pmid": "4", "author": "A/B", "journal": "J. Widg.: Res?"}])[0]
    assert "/" not in cme.paper_file_name(odd) and ":" not in cme.paper_file_name(odd)


def test_the_leading_journals_are_the_four_and_the_section_s_own():
    assert cme.leading_journal("The Lancet", "TOX") == "Lancet"
    assert cme.leading_journal("new england journal of medicine", None) == "NEJM"
    assert cme.leading_journal("Blood", "HEME") == "Blood"
    assert cme.leading_journal("Blood", "CARD") is None
    assert cme.leading_journal("Lancet Widgetology", "HEME") is None
    assert cme.leading_journal("", "HEME") is None


# ---------------------------------------------------------------- the close


def library_round(work, evidence, today=DAY, sid="S0001", library=LIB):
    """A saved round of this job with Q_KEYS as its sealed questions and `evidence` as their
    evidence file, the ledger naming `library`."""
    if not os.path.exists(work.p("work.json")):
        work.open(today=today)
    if library:
        work.run_json(
            "settings", "--work", work.path, "--profile", json.dumps({"library": library})
        )
    work.save_round(today, dict(ROUND, log_id=sid))
    work.write("sealed_questions.md", Q_KEYS)
    if evidence is not None:
        work.write("evidence_questions.md", evidence)


def put_back(work, folder):
    """The list goes back beside the library's index (here a folder), merged with its copy."""
    os.makedirs(folder, exist_ok=True)
    there = os.path.join(folder, "suggested.jsonl")
    if os.path.exists(there):
        work.run_json("evidence-confirm", "--work", work.path, "--merge-papers", there)
    shutil.copy(work.p("suggested.jsonl"), there)


def next_round(work, folder, today, sid, evidence):
    """A new session: the round before published, the job forgotten, the list brought in."""
    work.publish()
    work.forget_job()
    work.open(today=today)
    if os.path.exists(os.path.join(folder, "suggested.jsonl")):
        shutil.copy(os.path.join(folder, "suggested.jsonl"), work.p("suggested.jsonl"))
    library_round(work, evidence, today=today, sid=sid, library=None)


def test_a_trial_settled_on_the_web_is_named_at_the_close_with_its_criterion(work):
    work.init()
    library_round(work, evidence_file(block(1, TRIAL), block(2)))
    out = work.close_round(DAY)
    papers = out["papers"]
    assert papers["noted"] == 1 and papers["records"] == 1 and papers["changed"] is True
    assert papers["shown"] == [
        {
            "ref": "Gadget et al., Blood 2024 (WIDGET-1)",
            "criterion": "a trial or meta-analysis in a leading journal",
            "link": "https://doi.org/10.9999/widget.0001",
            "save_as": "Gadget Blood 2024 WIDGET-1.pdf",
        }
    ]
    assert papers["line"] == (
        "1 paper worth adding: Gadget et al., Blood 2024 (WIDGET-1) (a trial or meta-analysis in "
        "a leading journal), https://doi.org/10.9999/widget.0001, save as "
        "`Gadget Blood 2024 WIDGET-1.pdf`"
    )
    (rec,) = cme.read_papers(work.p("suggested.jsonl"))
    assert rec["sessions"] == ["S0001"] and rec["count"] == 1 and rec["criteria"] == [1]
    assert rec["topics"] == ["HEME-01"] and rec["shown"] == DAY[:7]
    assert rec["first_seen"] == rec["last_seen"] == DAY and rec["cited_by"] == []
    # never in the publish set
    assert not any("suggested" in f["as"] for f in out["files"])


def test_a_paper_that_contradicts_a_row_is_named_for_that(work):
    work.init()
    paper = REVIEW + "; contradicts row: abc123:7"
    library_round(work, evidence_file(block(1, paper)))
    papers = work.close_round(DAY)["papers"]
    assert [s["criterion"] for s in papers["shown"]] == ["it contradicts a row of your library"]
    assert cme.read_papers(work.p("suggested.jsonl"))[0]["contradicts"] == ["abc123:7"]


def test_a_review_in_a_journal_not_listed_waits_for_a_second_round(work, tmp_path_factory):
    folder = str(tmp_path_factory.mktemp("library"))  # outside the work folder
    work.init()
    library_round(work, evidence_file(block(1, REVIEW)))
    first = work.close_round(DAY)["papers"]
    assert first["noted"] == 1 and first["shown"] == [] and first["line"] is None
    put_back(work, folder)
    next_round(work, folder, "2026-11-03", "S0002", evidence_file(block(1, REVIEW)))
    second = work.close_round("2026-11-03")["papers"]
    assert [s["criterion"] for s in second["shown"]] == ["it settled claims in 2 rounds"]
    (rec,) = cme.read_papers(work.p("suggested.jsonl"))
    assert rec["count"] == 2 and rec["sessions"] == ["S0001", "S0002"]
    assert rec["first_seen"] == DAY and rec["last_seen"] == "2026-11-03"
    # named once: a third round settling a claim from it does not name it again
    put_back(work, folder)
    next_round(work, folder, "2026-11-05", "S0003", evidence_file(block(1, REVIEW)))
    third = work.close_round("2026-11-05")["papers"]
    assert third["shown"] == [] and third["line"] is None
    assert cme.read_papers(work.p("suggested.jsonl"))[0]["count"] == 3


def test_the_close_run_again_counts_the_round_once(work):
    work.init()
    library_round(work, evidence_file(block(1, REVIEW)))
    work.close_round(DAY)
    again = work.close_round(DAY)["papers"]
    assert again["changed"] is False
    assert cme.read_papers(work.p("suggested.jsonl"))[0]["count"] == 1


def test_the_close_run_again_names_this_round_s_papers_again(work):
    work.init()
    library_round(work, evidence_file(block(1, TRIAL)))
    first = work.close_round(DAY)["papers"]
    again = work.close_round(DAY)["papers"]
    assert first["line"] and again["line"] == first["line"] and again["changed"] is False
    (rec,) = cme.read_papers(work.p("suggested.jsonl"))
    assert rec["shown"] == DAY[:7] and rec["shown_in"] == "S0001"


def trial(n, year="2024"):
    return "pmid:9100%04d; kind: RCT; journal: The Lancet; year: %s; author: Cog%d" % (n, year, n)


def test_at_most_five_a_calendar_month(work, tmp_path_factory):
    folder = str(tmp_path_factory.mktemp("library"))
    work.init()
    library_round(work, evidence_file(*[block(i, trial(i)) for i in range(1, 8)]))
    first = work.close_round(DAY)["papers"]
    assert first["noted"] == 7 and len(first["shown"]) == 5
    assert first["line"].startswith("5 papers worth adding: ")
    put_back(work, folder)
    # the same month: nothing more is named, even with a new paper
    next_round(work, folder, "2026-11-20", "S0002", evidence_file(block(1, trial(8))))
    same = work.close_round("2026-11-20")["papers"]
    assert same["shown"] == [] and same["records"] == 8
    put_back(work, folder)
    # the next month: the three left, this round's first
    next_round(work, folder, "2026-12-02", "S0003", evidence_file(block(1, trial(9))))
    later = work.close_round("2026-12-02")["papers"]
    assert len(later["shown"]) == 4 and later["shown"][0]["ref"].startswith("Cog9 et al.")
    recs = cme.read_papers(work.p("suggested.jsonl"))
    assert sorted(r["shown"] for r in recs) == ["2026-11"] * 5 + ["2026-12"] * 4


def test_two_copies_of_the_list_merge(tmp_path):
    a = [
        {
            "pmid": "1",
            "sessions": ["S0001"],
            "topics": ["HEME-01"],
            "first_seen": "2026-11-01",
            "last_seen": "2026-11-01",
            "criteria": [1],
            "journal": "Blood",
        },
        {"doi": "10.9999/x", "sessions": ["S0002"], "shown": "2026-11", "last_seen": "2026-11-02"},
    ]
    b = [
        # the same paper, now with its DOI too, from another device's round
        {
            "pmid": "1",
            "doi": "10.9999/Y",
            "sessions": ["S0003"],
            "topics": ["NEURO-04"],
            "first_seen": "2026-11-04",
            "last_seen": "2026-11-04",
            "contradicts": ["r:1"],
            "journal": "Blood",
            "year": "2024",
        },
        {
            "doi": "10.9999/x",
            "sessions": ["S0002"],
            "shown": "2026-12",
            "dismissed": True,
            "last_seen": "2026-11-02",
        },
    ]
    work = tmp_path / "w"
    work.mkdir()
    cme.write_papers(str(work / "suggested.jsonl"), cme.merge_papers(a))
    other = tmp_path / "theirs.jsonl"
    cme.write_papers(str(other), cme.merge_papers(b))
    from conftest import CME, run_script

    r = run_script(CME, ["evidence-confirm", "--work", str(work), "--merge-papers", str(other)])
    assert r.returncode == 0, r.stderr + r.stdout
    out = json.loads(r.stdout)
    assert out["records"] == 2 and out["changed"] is True
    merged = {p["paper"]: p for p in cme.read_papers(str(work / "suggested.jsonl"))}
    one = merged["doi:10.9999/y"]
    assert one["pmid"] == "1" and one["sessions"] == ["S0001", "S0003"] and one["count"] == 2
    assert one["topics"] == ["HEME-01", "NEURO-04"] and one["contradicts"] == ["r:1"]
    assert one["first_seen"] == "2026-11-01" and one["last_seen"] == "2026-11-04"
    assert one["criteria"] == [1] and one["year"] == "2024"
    x = merged["doi:10.9999/x"]
    assert x["shown"] == "2026-11" and x["dismissed"] is True and x["count"] == 1
    # merged again: nothing changes
    r = run_script(CME, ["evidence-confirm", "--work", str(work), "--merge-papers", str(other)])
    assert json.loads(r.stdout)["changed"] is False
    # a dismissed paper is never named
    recs = cme.merge_papers([dict(x, shown=None)])
    assert cme.papers_to_show(recs, "2027-01") == []


def test_no_line_without_a_library_or_without_a_paper(work):
    work.init()
    library_round(work, evidence_file(block(1, TRIAL)), library=None)
    assert "papers" not in work.close_round(DAY)
    assert not os.path.exists(work.p("suggested.jsonl"))


def test_no_line_with_a_library_and_no_paper(work):
    work.init()
    library_round(work, evidence_file(block(1), block(2, step="passage")))
    assert "papers" not in work.close_round(DAY)
    assert not os.path.exists(work.p("suggested.jsonl"))


def test_the_economy_preset_closes_as_before(work):
    """Economy (`Scope: keys`) writes the same blocks: a round without a Paper line closes with no
    `papers`, as before."""
    work.init(config={"usage": "economy"})
    library_round(work, evidence_file(block(1)))
    assert "papers" not in work.close_round(DAY)


def test_the_economy_preset_notes_a_paper_as_full_does(work):
    """The Paper line costs no search, so Economy notes it as Full does."""
    work.init(config={"usage": "economy"})
    library_round(work, evidence_file(block(1, TRIAL)))
    assert work.close_round(DAY)["papers"]["noted"] == 1


# ---------------------------------------------------------------- through `turn` (the issue's "done when")


def test_a_round_that_settles_a_claim_from_a_trial_lists_it_at_the_close(tmp_path):
    t = Turns(tmp_path)
    t.init(today=DAY, config={"mcqs": 1, "focused": 1, "case": False}, profile={"library": LIB})
    o = play(t, until="asked")
    assert o["sent_first"]["phase"] == "asked"
    # the checker's file, with the claim settled on the web from a trial
    t.write("evidence_questions.md", evidence_file(block(1, TRIAL)))
    from test_forms import fill
    from test_turn import ANSWERS, FEEDBACK, REFLECTION, at

    t.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
    t.turn()
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    t.turn("--sent", "--at", at("08:14"), input=FEEDBACK)
    t.turn("--at", at("08:15"))
    reflection = t.turn("--label", "reflection", "--at", at("08:20"), input=REFLECTION)
    assert {
        "file": os.path.join(SKILL, "references", "evidence_library.md"),
        "why": "this round settled claims from papers: bring in the library's papers list "
        "before the close",
        "section": "Papers worth adding",
    } in reflection["next"]["read"]
    fill_reflection(t)
    close = t.turn("--at", at("08:21"))
    lines = [s["line"] for s in close["next"]["say"]]
    assert any(
        line.startswith(
            "1 paper worth adding: Gadget et al., Blood 2024 (WIDGET-1) (a trial "
            "or meta-analysis in a leading journal)"
        )
        for line in lines
    )
    assert "Papers worth adding" in [r.get("section") for r in close["next"]["read"]]
