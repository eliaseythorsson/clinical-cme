# SPDX-License-Identifier: MIT
"""Issue #797: one record for each document of the library. The real commands on made-up
documents (widgets, sprockets), a made-up blueprint and PubMed's answers from a file; only what
is printed and written is read."""

import contextlib
import glob
import io
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import ROOT, load_script
from test_evidence import ei

lr = load_script("library_records")

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

FILL = "Lever stock is ordered in spring after the inventory of the store room. " * 8
GUIDE = "Widget Society guideline: recommendations for widget deficiency.\n\n" + FILL
REVIEW = (
    "Review\n\nSprocket disorders explained\n\ndoi: 10.1234/spr.2030.7\n\n"
    "Sprocket therapy and the flange scan in widget carriers.\n\n" + FILL
)
TRIAL = "Gizmo infusion against sham: a randomised trial\n\ndoi: 10.1234/giz.9\n\n" + FILL
BLUEPRINT = {
    "WID": {
        "name": "Widgets",
        "weight": 1.0,
        "topics": {"WID-01": "Widgets"},
        "subtopics": {
            "WID-01": {
                "WID-01a": {
                    "label": "Sprockets",
                    "points": [
                        "Whether sprocket therapy suits a widget carrier [WS widgets 2031]",
                        "Which flange scan when counts are low [expert review]",
                    ],
                },
                "WID-01b": {"label": "Old (retired)", "points": ["Old question"]},
            }
        },
    },
    "GIZ": {
        "name": "Gizmos",
        "weight": 1.0,
        "topics": {"GIZ-01": "Gizmos"},
        "subtopics": {
            "GIZ-01": {
                "GIZ-01a": {"label": "Gizmo infusion", "points": ["When a gizmo infusion helps"]}
            }
        },
    },
}


def esummary(title, types, doi, uid="777", year=2030):
    return {
        "uid": uid,
        "title": title + ".",
        "authors": [{"name": "Smith J"}, {"name": "Jones K"}],
        "fulljournalname": "Journal of Sprockets",
        "source": "J Sprock",
        "pubdate": "%d Mar" % year,
        "pubtype": types,
        "articleids": [{"idtype": "doi", "value": doi}],
    }


PUBMED = {
    "doi:10.1234/spr.2030.7": esummary(
        "Sprocket disorders explained", ["Journal Article", "Review"], "10.1234/spr.2030.7"
    ),
    "doi:10.1234/giz.9": esummary(
        "Gizmo infusion against sham: a randomised trial",
        ["Randomized Controlled Trial"],
        "10.1234/giz.9",
        "778",
    ),
}


class Shelf:
    """A made-up library folder, and the commands run on it."""

    def __init__(self, tmp):
        self.dir = tmp / "library"
        (self.dir / "_index").mkdir(parents=True)
        self.tmp = tmp
        self.blueprint = tmp / "bp.json"
        self.blueprint.write_text(json.dumps(BLUEPRINT), encoding="utf-8")
        self.pubmed = dict(PUBMED)

    def add(self, name, text):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def script(self, name, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            {"library_records.py": lr, "evidence_index.py": ei}[name].main([str(a) for a in args])
        return json.loads(out.getvalue())

    def build(self):
        out = self.dir / "_index" / "library.jsonl.gz"
        return self.script(
            "evidence_index.py", "library", self.dir, "--out", out, "--blueprint", self.blueprint,
            "--today", "2031-01-01", "--jobs", "1", "--if-changed",
        )  # fmt: skip

    def update(self, *args):
        given = self.tmp / "pubmed.json"
        given.write_text(json.dumps(self.pubmed), encoding="utf-8")
        return self.script(
            "library_records.py", "update", self.dir, "--blueprint", self.blueprint,
            "--pubmed", given, "--today", "2031-01-02", *args,
        )  # fmt: skip

    def set(self, *args):
        return self.script(
            "library_records.py", "set", self.dir, "--blueprint", self.blueprint, *args
        )

    def ask(self):
        path = self.dir / "_records" / "ask.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return {a["file"]: a for a in map(json.loads, lines)}

    def answer(self, name, **answer):
        line = dict({"sha": self.ask()[name]["sha"], "type": None}, **answer)
        with open(self.dir / "_records" / "answers.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")

    def manifest(self):
        return json.loads((self.dir / "library.json").read_text(encoding="utf-8"))

    def record(self, name):
        (rec,) = [d for d in self.manifest()["documents"] if d["file"] == name]
        return rec

    def header(self):
        header, _ = ei.read_index((self.dir / "_index" / "library.jsonl.gz").read_bytes())
        return {d["file"]: d for d in header["documents"]}

    def read(self, name, text, **answer):
        """A new file, recognised with this answer of the reader."""
        self.add(name, text)
        self.update()
        self.answer(name, **answer)
        said = self.update()
        assert said["to_read"] == 0 and said["problems"] == []
        return self.record(name)


@pytest.fixture
def shelf(tmp_path):
    s = Shelf(tmp_path)
    s.add("WS widgets 2031.txt", GUIDE)
    s.build()
    return s


def test_a_document_the_blueprint_cites_is_a_guideline_and_is_not_asked_about(shelf):
    said = shelf.update()
    assert said["to_read"] == 0 and said["by_type"] == {"guideline": 1}
    rec = shelf.record("WS widgets 2031.txt")
    assert rec["decided"] == {"by": "the blueprint's tag"} and rec["added"] == "2031-01-02"
    assert (rec["tag"], rec["specialty"]) == ("WS widgets 2031", "WID")
    assert rec["cited_points"] == ["WID-01a#1"] and "points" not in rec


def test_a_new_review_gets_its_whole_record_and_a_line_in_the_list(shelf):
    shelf.add("scan0042.txt", REVIEW)
    first = shelf.update()
    assert first["to_read"] == 1 and "scan0042.txt" not in json.dumps(shelf.manifest())
    ask = shelf.ask()["scan0042.txt"]
    assert ask["candidates"][0]["subtopic"] == "WID-01a"
    assert "WID-01b" not in json.dumps(ask["candidates"])  # retired
    shelf.answer(
        "scan0042.txt", type="teaching", short="Sprockets", points=["WID-01a#2"], specialty="WID"
    )
    (line,) = shelf.update()["new"]
    assert line == {
        "file": "scan0042.txt", "type": "teaching", "tier": 3, "specialty": "WID",
        "subtopics": ["WID-01a"], "points": ["WID-01a#2"],
    }  # fmt: skip
    rec = shelf.record("scan0042.txt")
    assert rec["title"] == "Sprocket disorders explained" and rec["authors"][0] == "Smith J"
    assert (rec["year"], rec["journal"]) == (2030, "Journal of Sprockets")
    assert (rec["doi"], rec["pmid"]) == ("10.1234/spr.2030.7", "777")
    assert rec["url"] == "https://doi.org/10.1234/spr.2030.7"
    assert rec["tag"] == "J Sprock Sprockets 2030"
    assert rec["decided"]["by"] == "first pages and PubMed"


@pytest.mark.parametrize(
    "said, types, kind",
    [
        ("guideline", ["Review"], "review"),
        ("review", ["Practice Guideline"], "review"),
        ("trial", ["Review"], "review"),
        ("guideline", ["Meta-Analysis"], "systematic review"),
        (None, ["Journal Article"], "review"),
    ],
)
def test_disagreement_or_silence_gives_the_lower_trust_and_unclear(shelf, said, types, kind):
    shelf.pubmed["doi:10.1234/spr.2030.7"]["pubtype"] = types
    rec = shelf.read("a.txt", REVIEW + " guideline recommendations", type=said)
    assert rec["type"] == kind and rec["unclear"]
    assert shelf.update()["ask_owner"] == ["a.txt"]


def test_a_review_read_as_a_guideline_is_not_one_when_pubmed_is_silent(shelf):
    text = REVIEW.replace("doi: 10.1234/spr.2030.7", "")
    shelf.pubmed["title:Sprocket disorders explained"] = None
    title = "Sprocket disorders explained"
    assert shelf.read("a.txt", text, type="guideline", title=title)["type"] == "review"
    rec = shelf.read("b.txt", text + " Our recommendations.", type="guideline", title=title)
    assert rec["type"] == "review" and "headed as an article" in rec["unclear"]


def test_a_review_named_after_a_cited_tag_never_stands_as_that_guideline(shelf):
    shelf.update()
    os.remove(shelf.dir / "WS widgets 2031.txt")
    rec = shelf.read("sub/WS widgets 2031.txt", REVIEW, type="review", points=["WID-01a#1"])
    assert ei.tag_key(rec["tag"]) != ei.tag_key("WS widgets 2031")
    shelf.build()
    assert shelf.header()["sub/WS widgets 2031.txt"]["type"] == "review"


def test_a_copy_that_sorts_first_does_not_take_the_place_of_the_recorded_file(shelf):
    shelf.read("m.txt", REVIEW, type="review", points=["WID-01a#2"])
    shelf.add("a 2029.txt", REVIEW)
    shelf.update()
    shelf.build()
    doc = shelf.header()["m.txt"]
    assert doc["type"] == "review" and doc["same_file"] == ["a 2029.txt"]


def test_a_file_added_without_an_update_has_no_type_in_the_index(shelf):
    shelf.update()
    shelf.add("WS widgets 2031 b.txt", REVIEW)
    shelf.build()
    assert shelf.header()["WS widgets 2031 b.txt"]["unrecorded"] is True
    assert shelf.header()["WS widgets 2031.txt"]["type"] == "guideline"


def test_pubmed_not_answering_is_not_silence_and_is_asked_again(shelf):
    kept, shelf.pubmed = shelf.pubmed, {}
    rec = shelf.read("a.txt", TRIAL, type="trial")
    assert rec["type"] == "review" and rec["unclear"] == "PubMed did not answer"
    said = shelf.update()
    assert said["pubmed_waiting"] == 1 and said["ask_owner"] == []
    todo = json.loads((shelf.dir / "_records" / "pubmed_todo.json").read_text())
    assert todo == ["doi:10.1234/giz.9"]
    shelf.pubmed = kept
    assert [x["type"] for x in shelf.update()["new"]] == ["trial"]
    assert "unclear" not in shelf.record("a.txt")


def test_the_owners_word_stands_above_both_and_stays(shelf):
    shelf.read("a.txt", REVIEW, type="trial")
    line = shelf.set("--file", "a.txt", "--type", "trial", "--link", "GIZ-01a#1")["record"]
    assert (line["type"], line["points"]) == ("trial", ["GIZ-01a#1"]) and "unclear" not in line
    said = shelf.update()
    assert said["new"] == [] and said["ask_owner"] == []
    assert shelf.record("a.txt")["type"] == "trial"
    assert not shelf.set("--file", "a.txt", "--link", "WID-01b#1")["ok"]  # a retired sub-topic


def test_a_doi_of_another_article_on_the_page_is_not_taken(shelf):
    text = "Letters on boilers\n\nSee doi: 10.1234/giz.9 for more.\n\n" + FILL
    shelf.pubmed["title:Letters on boilers"] = None
    rec = shelf.read("a.txt", text, type="review", title="Letters on boilers")
    assert "doi" not in rec and rec["title"] == "Letters on boilers"


def test_a_scan_is_named_and_not_asked_about(shelf):
    shelf.add("scan.txt", "\n")
    said = shelf.update()
    assert said["no_text"] == ["scan.txt"] and said["to_read"] == 0 and said["ask_owner"] == []
    assert shelf.record("scan.txt")["type"] == "review"


def test_duplicates_are_named_and_give_no_second_source(shelf):
    shelf.read("a.txt", REVIEW, type="review", points=["WID-01a#2"])
    shelf.add("copy.txt", REVIEW)
    assert shelf.update()["duplicates"] == [{"file": "copy.txt", "same_as": "a.txt"}]
    shelf.read("reprint.txt", REVIEW + " Reprinted.", type="review", points=["WID-01a#2"])
    shown = shelf.script("library_records.py", "list", shelf.dir)["records"]
    assert [r.get("same_article_as") for r in shown if r["file"] == "reprint.txt"] == ["a.txt"]


def test_an_update_goes_on_where_it_stopped_and_a_second_run_changes_nothing(shelf):
    shelf.add("a.txt", REVIEW)
    shelf.add("b.txt", TRIAL)
    assert shelf.update("--seconds", "-1")["left"] == 3
    shelf.update()
    shelf.answer("a.txt", type="review")
    said = shelf.update()
    assert said["to_read"] == 1 and [x["file"] for x in said["new"]] == ["a.txt"]
    shelf.answer("b.txt", type="trial")
    assert [x["file"] for x in shelf.update()["new"]] == ["b.txt"]
    shelf.build()
    path = shelf.dir / "library.json"
    before, at = path.read_bytes(), path.stat().st_mtime_ns
    said = shelf.update()
    assert said["new"] == [] and said["to_read"] == 0
    assert (path.read_bytes(), path.stat().st_mtime_ns) == (before, at)
    assert shelf.build()["unchanged"] is True


def test_a_wrong_answer_is_named_and_the_document_waits(shelf):
    shelf.add("a.txt", REVIEW)
    shelf.update()
    shelf.answer("a.txt", type="blog")
    shelf.answer("a.txt", type="review", points=["WID-09z#1"])
    said = shelf.update()
    assert len(said["problems"]) == 2 and said["to_read"] == 1


def test_what_the_owner_wrote_in_the_list_is_kept(shelf):
    entry = {"file": "a.txt", "tag": "Mine 2030", "title": "My title", "note": "kept"}
    told = {"ignore": ["notes*"], "documents": [entry]}
    (shelf.dir / "library.json").write_text(json.dumps(told), encoding="utf-8")
    rec = shelf.read("a.txt", REVIEW, type="review")
    assert (rec["tag"], rec["title"], rec["note"]) == ("Mine 2030", "My title", "kept")
    assert shelf.manifest()["ignore"] == ["notes*"]


def test_a_type_the_owner_wrote_in_the_list_is_his_word(shelf):
    told = {"documents": [{"file": "a.txt", "type": "trial"}]}
    (shelf.dir / "library.json").write_text(json.dumps(told), encoding="utf-8")
    rec = shelf.read("a.txt", REVIEW, type="review")
    assert rec["type"] == "trial" and rec["decided"]["by"] == "owner" and "unclear" not in rec


def test_a_cited_name_does_not_undo_the_type_the_owner_wrote(shelf):
    told = {"documents": [{"file": "WS widgets 2031.txt", "type": "review"}]}
    (shelf.dir / "library.json").write_text(json.dumps(told), encoding="utf-8")
    assert shelf.update()["to_read"] == 1
    shelf.answer("WS widgets 2031.txt", type="guideline")
    shelf.update()
    assert shelf.record("WS widgets 2031.txt")["type"] == "review"


def test_a_file_moved_by_hand_keeps_its_record_and_a_replaced_one_is_recognised_anew(shelf):
    shelf.read("a.txt", REVIEW, type="review", points=["WID-01a#2"])
    (shelf.dir / "deep").mkdir()
    shutil.move(str(shelf.dir / "a.txt"), str(shelf.dir / "deep" / "b.txt"))
    assert shelf.update()["to_read"] == 0
    assert shelf.record("deep/b.txt")["points"] == ["WID-01a#2"]
    shelf.add("deep/b.txt", TRIAL)
    shelf.build()
    assert "type" not in shelf.header()["deep/b.txt"]  # the record is the old file's
    assert shelf.update()["to_read"] == 1


def test_a_linked_guideline_is_a_source_of_the_point_and_a_linked_review_is_not_yet_read(shelf):
    shelf.read(
        "new.txt", GUIDE + " Flange scan.", type="guideline", tag="XY flange 2030", year=2030,
        title="Flange guideline", points=["WID-01a#2"],
    )  # fmt: skip
    shelf.pubmed["title:Flange guideline"] = None
    shelf.update()
    shelf.read("r.txt", REVIEW, type="review", points=["WID-01a#2"])
    before = shelf.blueprint.read_bytes()
    said = shelf.build()
    assert said["cards"]["points"] == 2  # the point with no guideline has one now
    tools, bank = shelf.tmp / "tools", shelf.tmp / "bank"  # as a run of the pass lays them
    tools.mkdir()
    bank.mkdir()
    for name in glob.glob(os.path.join(ROOT, "passage_*.py")):
        shutil.copy(name, str(tools))
    shutil.copy(os.path.join(ROOT, "evidence_index.py"), str(tools))
    engine = os.path.dirname(ei.lf.__file__)
    for name in ("library_format.py", "claims_format.py"):
        shutil.copy(os.path.join(engine, name), str(tools))
    shutil.copy(str(shelf.blueprint), str(tools / "blueprint.json"))
    points = shelf.tmp / "points.json"
    args = ["select", shelf.dir, "--bank", bank, "--out", points]
    subprocess.run([sys.executable, tools / "passage_claims.py", *args], check=True)
    assert "WID-01a#2" in json.loads(points.read_text())
    batch = shelf.tmp / "batch"
    args = ["gather", shelf.dir, points, "--out", batch]
    subprocess.run([sys.executable, tools / "passage_claims.py", *args], check=True)
    meta = json.loads((batch / "meta.json").read_text())
    assert [d["tag"] for d in meta["WID-01a#2"]["docs"]] == ["XY flange 2030"]
    lib = {d["file"]: d for d in shelf.header().values()}
    sources = ei.lf.PointSources(list(lib.values())).of("WID-01a#2", ["expert review"])
    assert [(s["tag"], s["tier"], s["linked"]) for s in sources] == [
        ("expert review", None, False),
        ("XY flange 2030", 1, True),
        (lib["r.txt"]["tag"], 3, True),
    ]
    assert shelf.blueprint.read_bytes() == before


def test_a_library_with_no_records_builds_as_before(shelf):
    header = shelf.header()["WS widgets 2031.txt"]
    assert not set(header) & (set(ei.lf.RECORD_FIELDS) | {"unrecorded"})


def test_nothing_of_a_documents_text_is_printed(shelf):
    shelf.add("a.txt", REVIEW)
    said = json.dumps(shelf.update())
    shelf.answer("a.txt", type="review")
    said += json.dumps(shelf.update())
    assert "Lever stock" not in said and "Sprocket disorders" not in said


def test_pubmed_is_asked_by_doi_then_title_and_a_fault_is_no_answer(shelf, monkeypatch):
    monkeypatch.setattr(lr, "PAUSE", 0)
    asked = []

    def get(url):
        asked.append(url)
        if "esearch" in url:
            return json.dumps({"esearchresult": {"idlist": ["777"] if "doi" in url else []}})
        return json.dumps({"result": {"uids": ["777"], "777": PUBMED["doi:10.1234/spr.2030.7"]}})

    folder = lr.Folder(str(shelf.dir))
    pubmed = lr.PubMed(folder, get=get)
    assert pubmed.ask("doi:10.1234/spr.2030.7")[1]["pmid"] == "777" and len(asked) == 2
    assert pubmed.ask("title:No such title") == (True, None)

    def down(url):
        asked.append(url)
        raise OSError("no network")

    asked.clear()
    pubmed = lr.PubMed(folder, get=down)
    assert [pubmed.ask("doi:10.1/%d" % n) for n in range(6)] == [(False, None)] * 6
    assert len(asked) == lr.SILENT and len(pubmed.waiting) == 6
