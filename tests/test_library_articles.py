# SPDX-License-Identifier: MIT
"""Issue #799: claims from the articles of a library. The real commands on a made-up library and a
made-up bank; the reader's and the checker's files are written as they would write them."""

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess

import pytest

from conftest import load_script
from examples import cme
from test_evidence import ei
from test_library_records import GUIDE, REVIEW, TRIAL, Shelf

la = load_script("library_articles")

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

RUN, DAY = "2031-02-01T010203Z", "2031-02-01"
FACTS = [  # (the point, the statement): our own words
    ("WID-01a#2", "In widget carriers a flange scan shows how far a sprocket has worn."),
    ("GIZ-01a", "Gizmo infusion works by loosening the cog from its bearing."),
    ("WID-01a", "Sprocket wear is seen mostly in carriers past middle age."),
]


BANK_URL = "https://github.com/someone/my-bank.git"
GH = """#!/bin/sh
f="%s/$(echo "$2" | tr / _)"
[ "$1" = api ] && [ -f "$f" ] && cat "$f"
"""


@pytest.fixture(autouse=True)
def github(tmp_path, monkeypatch):
    """A `gh` that says of made-up repositories whether they are private, and nothing of others."""
    tools, answers = tmp_path / "gh-bin", tmp_path / "gh-says"
    tools.mkdir()
    answers.mkdir()
    (tools / "gh").write_text(GH % answers, encoding="utf-8")
    (tools / "gh").chmod(0o755)
    monkeypatch.setenv("PATH", str(tools) + os.pathsep + os.environ["PATH"])

    def says(repository, private):
        (answers / ("repos_" + repository.replace("/", "_"))).write_text(private + "\n")

    says("someone/my-bank", "true")
    return says


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True)


class Bench(Shelf):
    def __init__(self, tmp):
        super().__init__(tmp)
        self.bank, self.b = tmp / "bank", tmp / "batch"
        (self.bank / "claims").mkdir(parents=True)
        git(self.bank, "init", "-q")
        git(self.bank, "remote", "add", "origin", BANK_URL)

    def run(self, command, *args, run=RUN):
        given = {
            "select": [self.dir, "--bank", self.bank, "--out", self.tmp / "documents.json"],
            "gather": [self.dir, self.tmp / "documents.json", "--out", self.b, "--bank", self.bank,
                       "--blueprint", self.blueprint],
            "copytest": [self.b, "--checked", DAY],
            "check": [self.b, "--bank", self.bank, "--run", run],
            "file": [self.b, "--bank", self.bank, "--run", run, "--date", DAY],
        }[command]  # fmt: skip
        with contextlib.redirect_stdout(io.StringIO()) as out:
            la.main([command, *map(str, given), *map(str, args)])
        return json.loads(out.getvalue())

    def ready(self):
        self.build()
        self.run("select")
        self.run("gather")
        return json.loads((self.b / "meta.json").read_text(encoding="utf-8"))

    def write(self, m, facts, **over):
        """A reader's file for a document."""
        lines = []
        for point, statement in facts:
            c = {"id": la.claim_id(point, statement), "point": point, "statement": statement,
                 "kind": "mechanism", "tier": m["tier"], "type": m["type"], "source": m["source"],
                 "url": m["url"], "locator": m["locators"][0], "standing": "checked",
                 "origin": "library", "checked": DAY}  # fmt: skip
            lines.append(json.dumps(dict(c, **over)))
        (self.b / "out" / (m["sha"] + ".jsonl")).write_text(
            "".join(x + "\n" for x in lines), encoding="utf-8"
        )
        return [json.loads(x)["id"] for x in lines]

    def judge(self, ids, verdict="confirmed"):
        """The checker's verdicts on these claims as they now stand."""
        files = sorted((self.b / "out").glob("*.jsonl"))
        lines = [json.loads(x) for p in files for x in p.read_text(encoding="utf-8").splitlines()]
        codes = {c["id"]: la.code_of(c) for c in lines}
        with open(self.b / "verdicts.jsonl", "a", encoding="utf-8") as f:
            f.writelines(
                json.dumps({"id": i, "code": codes[i], "verdict": verdict}) + "\n" for i in ids
            )

    def to_read(self):
        """The ids `check` last asked the checker to read."""
        return [x["id"] for x in json.loads((self.b / "to_read.json").read_text(encoding="utf-8"))]

    def claims(self):
        found = sorted((self.bank / "claims").rglob("*.jsonl"))
        return [
            json.loads(x) for p in found for x in p.read_text(encoding="utf-8").splitlines() if x
        ]

    def passes(self):
        path = self.bank / "passes" / "documents.jsonl"
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def bench(tmp_path):
    b = Bench(tmp_path)
    b.add("WS widgets 2031.txt", GUIDE)
    b.build()
    b.read("r.txt", REVIEW, type="review", points=["WID-01a#2"], subtopics=["GIZ-01a"])
    return b


def only(meta):
    (m,) = meta.values()
    return m


def test_a_review_is_read_whole_for_every_sub_topic_it_is_linked_to(bench):
    m = only(bench.ready())
    assert (m["type"], m["tier"], m["subtopics"]) == ("review", 3, ["GIZ-01a", "WID-01a"])
    text = (bench.b / "in" / (m["sha"] + ".txt")).read_text(encoding="utf-8")
    assert "GIZ-01a#1: When a gizmo infusion helps" in text and "WID-01a#1" in text
    assert "store room" in text and "TIER FOR CLAIMS: 3" in text
    assert m["source"]["title"] == "Sprocket disorders explained"


def test_its_claims_reach_the_bank_with_the_records_type_and_endorsed(bench):
    m = only(bench.ready())
    ids = bench.write(m, FACTS, rests_on=["pmid:12345"])
    assert bench.run("copytest")["ok"]
    said = bench.run("check")
    assert said["every_claim"] and said["to_read"] == 3 and not said["ready"]
    assert bench.run("file")["held"][0]["why"] == "claims the checker has not read"
    assert bench.claims() == []
    bench.judge(ids)
    said = bench.run("file")
    assert said["documents"] == [{"file": "r.txt", "claims": 3, "dropped": 0, "left_out": 0}]
    got = bench.claims()
    assert {c["point"] for c in got} == {p for p, _ in FACTS}
    for c in got:
        assert (c["type"], c["tier"], c["endorsed"], c["rests_on"]) == (
            "review", 3, True, ["pmid:12345"])  # fmt: skip
        assert cme.claim_problems(c) == []
    assert (bench.bank / "claims" / "GIZ" / "GIZ-01a.jsonl").is_file()
    readings = (bench.b / "readings.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(readings) == 3
    assert all(cme.claim_reading_problems(json.loads(r)) == [] for r in readings)
    # once: not chosen again, and filing again writes nothing
    assert bench.run("select")["chosen"] == []
    bench.run("file")
    assert len(bench.claims()) == 3 and len(bench.passes()) == 1


@pytest.mark.parametrize(
    "over",
    [
        {"tier": 1, "type": "guideline"},
        {"tier": 1},
        {"type": "trial", "tier": 2},
        {"endorsed": True},
        {"locator": "p. 99"},
        {"url": "https://example.org/other"},
        {"anchor": "flange scan shows"},
        {"standing": "corroborated"},
        {"origin": "round"},
    ],
)
def test_what_the_reader_may_not_say_is_a_fault(bench, over):
    m = only(bench.ready())
    ids = bench.write(m, FACTS[:1], **over)
    assert not bench.run("copytest")["ok"]
    bench.judge(ids)
    assert bench.run("file")["held"][0]["why"] == "a claim fails the copy test"
    assert bench.claims() == []


@pytest.mark.parametrize("over", [{"standing": "corroborated"}, {"origin": "round"}])
def test_a_reader_gives_its_claims_no_other_standing_or_origin(bench, over):
    m = only(bench.ready())
    bench.write(m, FACTS[:1], **over)
    faults = [x["why"] for x in bench.run("copytest")["faults"]]
    assert "standing must be checked, origin library" in faults


def test_a_claim_outside_the_linked_sub_topics_is_a_fault(bench):
    m = only(bench.ready())
    bench.write(m, [("WID-09a", FACTS[0][1])])
    assert "no sub-topic the document is linked to" in bench.run("copytest")["faults"][0]["why"]


def test_a_run_of_the_documents_own_words_is_a_fault(bench):
    m = only(bench.ready())
    bench.write(m, [("WID-01a", "Stock is ordered in spring after the inventory of the store.")])
    assert "eight words" in bench.run("copytest")["faults"][0]["why"]


def test_at_most_thirty_claims_the_first_ones_and_the_rest_counted(bench):
    m = only(bench.ready())
    facts = many(36)
    ids = bench.write(m, facts)
    assert bench.run("check")["to_read"] == 30
    bench.judge(ids[:30])
    said = bench.run("file")["documents"][0]
    assert (said["claims"], said["left_out"]) == (30, 6)
    assert {c["id"] for c in bench.claims()} == set(ids[:30])


def test_a_claim_found_wrong_is_left_out_and_a_duplicate_holds_the_document(bench):
    m = only(bench.ready())
    ids = bench.write(m, FACTS)
    bench.judge(ids[:2])
    bench.judge(ids[2:], "wrong")
    assert bench.run("check")["to_mend"] == ids[2:]
    assert bench.run("file")["documents"][0]["dropped"] == 1
    assert {c["id"] for c in bench.claims()} == set(ids[:2])
    # the same fact again, from the article reprinted for another sub-topic's sake
    held = [(p, s.replace("shows", "tells")) for p, s in FACTS[:1]]
    ids = bench.write(m, held)
    bench.judge(ids)
    assert bench.run("file", run="other")["held"][0]["why"] == "a duplicate to drop or reword"


def many(n):
    """Statements that share no word: letters of a hash."""
    letters = str.maketrans("0123456789", "ghijklmnop")
    out = []
    for k in range(n):
        h = hashlib.sha256(str(k).encode()).hexdigest().translate(letters)
        out.append(("WID-01a", " ".join(h[i : i + 7] for i in range(0, 42, 7)) + "."))
    return out


def batches_before(bench, n):
    path = bench.bank / "passes" / "documents.jsonl"
    path.parent.mkdir()
    lines = [{"sha": "0" * 16, "run": "r%d" % k, "subtopics": []} for k in range(n)]
    path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")


def test_after_three_batches_a_sample_is_read_and_a_faulty_kind_whole(bench, monkeypatch):
    monkeypatch.setattr(la, "SAMPLE", 10)
    batches_before(bench, 2)
    m = only(bench.ready())
    ids = bench.write(m, many(25))
    assert bench.run("check")["to_read"] == 25  # the third batch: every claim
    (bench.bank / "passes" / "documents.jsonl").unlink()
    (bench.bank / "passes").rmdir()
    batches_before(bench, 3)
    assert bench.run("check")["to_read"] == 10
    sample = bench.to_read()
    bench.judge(sample[1:])
    bench.judge(sample[:1], "not in source")  # one in ten: over 5%
    assert bench.run("check")["to_read"] == 15
    bench.judge(set(ids) - set(sample))
    assert bench.run("check")["ready"]
    # a claim written after the check began is always read
    bench.write(m, [*many(25), FACTS[0]])
    assert bench.run("check")["to_read"] == 1


def test_a_new_link_is_read_for_and_the_rest_is_not_read_again(bench):
    m = only(bench.ready())
    bench.judge(bench.write(m, FACTS[:1]))
    bench.run("file")
    bench.set("--file", "r.txt", "--unlink", "GIZ-01a")
    bench.build()
    assert bench.run("select")["chosen"] == []
    bench.set("--file", "r.txt", "--link", "GIZ-01a")
    bench.passes()
    path = bench.bank / "passes" / "documents.jsonl"
    told = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(dict(told, subtopics=["WID-01a"])) + "\n", encoding="utf-8")
    bench.build()
    assert bench.run("select")["chosen"] == ["r.txt"]
    assert only({"x": json.loads((bench.tmp / "documents.json").read_text())[0]})["subtopics"] == [
        "GIZ-01a"
    ]


def test_what_must_wait_is_named_and_a_guideline_goes_the_other_way(bench):
    bench.pubmed["title:Gizmo guideline"] = None
    bench.read("g.txt", GUIDE + " Gizmos.", type="guideline", title="Gizmo guideline",
               tag="XY gizmo 2030", points=["GIZ-01a#1"])  # fmt: skip
    bench.pubmed["title:No link"] = None
    bench.read("n.txt", "No link\n\n" + REVIEW.split("\n\n", 3)[3], type="review", title="No link",
               points=["WID-01a#2"])  # fmt: skip
    bench.read("t.txt", TRIAL, type="trial")
    bench.build()
    said = bench.run("select")
    assert said["chosen"] == ["r.txt"] and said["points"] == ["GIZ-01a#1"]
    assert {w["file"]: w["why"].split(":")[0] for w in said["wait"]} == {
        "n.txt": "no https link",
        "t.txt": "linked to no sub-topic",
    }


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/someone/clinical-cme-claims.git",
        "git@github.com:someone/Clinical-CME-Claims.git",
        "https://github.com/someone/a-fork-of-another-name/",
        "https://github.com/someone/github-did-not-answer",
        "https://example.org/someone/my-bank.git",
        None,
    ],
)
def test_no_claim_goes_where_github_does_not_say_it_is_private(bench, github, url):
    for name in ("clinical-cme-claims", "Clinical-CME-Claims", "a-fork-of-another-name"):
        github("someone/" + name, "false")
    m = only(bench.ready())
    bench.judge(bench.write(m, FACTS[:1]))
    git(bench.bank, *(["remote", "set-url", "origin", url] if url else ["remote", "rm", "origin"]))
    said = bench.run("file")
    assert not said["ok"] and "private bank only" in said["error"] and bench.claims() == []


def test_a_second_address_and_a_folder_that_is_no_clone_are_refused(bench, github):
    github("someone/open", "false")
    assert la.private_bank(str(bench.bank)) == str(bench.bank)
    git(bench.bank, "remote", "set-url", "--push", "origin", "https://github.com/someone/open")
    with pytest.raises(ValueError, match="every remote"):
        la.private_bank(str(bench.bank))
    git(bench.bank, "remote", "set-url", "--push", "origin", BANK_URL)
    git(bench.bank, "config", "remote.pushDefault", "https://github.com/someone/open")
    with pytest.raises(ValueError, match="none of its remotes"):
        la.private_bank(str(bench.bank))
    git(bench.bank, "config", "--unset", "remote.pushDefault")
    (bench.bank / "claims" / ".git").mkdir()
    with pytest.raises(ValueError, match="belongs to another place"):
        la.private_bank(str(bench.bank))
    shutil.rmtree(str(bench.bank / "claims" / ".git"))
    (bench.bank / ".git").rename(bench.tmp / "git-away")
    with pytest.raises(ValueError, match="no clone"):
        la.private_bank(str(bench.bank))


@pytest.mark.parametrize("sampled", [False, True])
@pytest.mark.parametrize("field", ["kind", "locator", "rests_on"])
def test_a_claim_changed_after_its_verdict_is_read_again(bench, monkeypatch, sampled, field):
    bench.add("r.txt", REVIEW)
    if sampled:
        batches_before(bench, 3)
        monkeypatch.setattr(la, "SAMPLE", 0)
        monkeypatch.setattr(la, "PER_KIND", 0)
    m = only(bench.ready())
    ids = bench.write(m, FACTS[:1])
    bench.run("check")
    bench.judge(ids)
    assert bench.run("check")["ready"]
    over = {"kind": "recommendation", "locator": m["locators"][-1], "rests_on": ["pmid:999"]}
    if field == "locator":
        m["locators"].append("section 9")
        (bench.b / "meta.json").write_text(json.dumps({m["sha"]: m}), encoding="utf-8")
        with open(bench.b / "in" / (m["sha"] + ".txt"), "a", encoding="utf-8") as f:
            f.write("\n---- section 9\nMore.\n")
        over["locator"] = "section 9"
    bench.write(m, FACTS[:1], **{field: over[field]})
    assert bench.run("check")["to_read"] == 1 and bench.to_read() == ids
    assert bench.run("file")["held"][0]["why"] == "claims the checker has not read"
    assert bench.claims() == []
    bench.judge(ids)
    assert bench.run("file")["readings"] == 1
    assert bench.claims()[0][field] == over[field]


def test_a_verdict_without_its_code_is_refused(bench):
    m = only(bench.ready())
    (one,) = bench.write(m, FACTS[:1])
    (bench.b / "verdicts.jsonl").write_text(json.dumps({"id": one, "verdict": "confirmed"}) + "\n")
    assert "without the code" in bench.run("check")["error"]


@pytest.mark.parametrize("inside", ["bank", "worktree"])
def test_the_articles_text_is_written_into_no_repository(bench, inside):
    bench.build()
    bench.run("select")
    tree = bench.tmp / "tree"
    tree.mkdir()
    (tree / ".git").write_text("gitdir: elsewhere\n")  # as git leaves it in a worktree
    out = (bench.bank if inside == "bank" else tree) / "deep" / "batch"
    said = bench.run("gather", "--out", out)
    assert "outside every repository" in said["error"] and not out.exists()


def test_a_run_of_words_over_a_pages_end_is_a_fault(bench):
    m = only(bench.ready())
    path = bench.b / "in" / (m["sha"] + ".txt")
    text = path.read_text(encoding="utf-8")
    text += (
        "\n---- p. 8\nEvery sprocket is turned by hand\n---- p. 9\nbefore the lever goes home.\n"
    )
    path.write_text(text, encoding="utf-8")
    bench.write(m, [("WID-01a", "A sprocket is turned by hand before the lever moves.")])
    assert "eight words" in bench.run("copytest")["faults"][0]["why"]


@pytest.mark.parametrize("standing", ["lapsed", "withdrawn"])
def test_a_claim_in_the_words_of_one_out_of_use_is_not_counted_as_filed(bench, standing):
    m = only(bench.ready())
    ids = bench.write(m, FACTS[:1])
    bench.judge(ids)
    bench.run("file")
    path = bench.bank / "claims" / "WID" / "WID-01a.jsonl"
    path.write_text(json.dumps(dict(bench.claims()[0], standing=standing)) + "\n")
    said = bench.run("file", run="next")
    assert said["claims"] == 0 and said["held"][0]["why"] == "a duplicate to drop or reword"
    assert "reword" in bench.run("check")["duplicates"][0]["where"]


def test_the_same_claim_of_another_source_or_of_two_documents_is_not_filed_twice(bench):
    m = only(bench.ready())
    ids = bench.write(m, FACTS[:1])
    bench.judge(ids)
    two = dict(m, sha="f" * 16, file="s.txt")
    (bench.b / "meta.json").write_text(json.dumps({m["sha"]: m, two["sha"]: two}))
    for part, end in (("in", ".txt"), ("out", ".jsonl")):
        shutil.copy(str(bench.b / part / (m["sha"] + end)), str(bench.b / part / ("f" * 16 + end)))
    assert len(bench.run("file")["held"]) == 2 and bench.claims() == []
    (bench.b / "meta.json").write_text(json.dumps({m["sha"]: m}))
    path = bench.bank / "claims" / "WID" / "WID-01a.jsonl"
    path.parent.mkdir()
    other = json.loads((bench.b / "out" / (m["sha"] + ".jsonl")).read_text())
    path.write_text(json.dumps(dict(other, url="https://example.org/other")) + "\n")
    assert bench.run("file")["held"][0]["why"] == "a duplicate to drop or reword"


def test_nothing_of_an_articles_text_is_printed(bench):
    m = only(bench.ready())
    ids = bench.write(m, FACTS)
    said = json.dumps([bench.run(x) for x in ("select", "gather", "copytest", "check")])
    bench.judge(ids)
    said += json.dumps(bench.run("file"))
    assert "Lever stock" not in said and "Sprocket" not in said
