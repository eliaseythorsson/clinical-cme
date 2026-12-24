# SPDX-License-Identifier: MIT
"""Issue #798: the documents of a library named and sorted into folders, and put back. The real
commands on a made-up library; only what is printed and what files result is read."""

import contextlib
import hashlib
import io
import json
import os
import shutil
import sqlite3

import pytest

from conftest import load_script
from test_evidence import ei
from test_library_records import GUIDE, REVIEW, TRIAL, Shelf, fake_pdftotext

ln = load_script("library_names")

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

HOME = "Widgets/WS widgets 2031.txt"
NAMED = "Widgets/J Sprock Sprockets 2030.txt"


class Names(Shelf):
    def names(self, command, *args):
        if command != "undo":
            args += ("--blueprint", str(self.blueprint))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            ln.main([command, str(self.dir), *map(str, args)])
        return json.loads(out.getvalue())

    def sort(self):
        """Sorted as the owner's session does it: the plan shown, then its mark given."""
        return self.names("sort", "--shown", self.names("plan")["plan"])

    def tree(self):
        """{path: hash} of every document and kept reading."""
        out = {}
        for base, dirs, files in os.walk(self.dir):
            dirs[:] = [d for d in dirs if d not in ("_index", "_records")]
            for f in files:
                if f != "library.json":
                    path = os.path.join(base, f)
                    with open(path, "rb") as fh:
                        rel = os.path.relpath(path, self.dir).replace(os.sep, "/")
                        out[rel] = hashlib.sha256(fh.read()).hexdigest()
        return out

    def holds(self):
        """What the built index holds, whatever order the documents stand in."""
        db = sqlite3.connect(str(self.dir / "_index" / "library.db"))
        try:
            docs = {n: json.loads(j) for n, j in db.execute("select id, json from documents")}
            shas = {n: d["sha"] for n, d in docs.items()}
            passages = sorted((shas[d], w, t) for d, w, t in db.execute(
                "select doc, locator, text from passages"))  # fmt: skip
            cols = [r[1] for r in db.execute("pragma table_info(rows)")]
            rows = [dict(zip(cols, r)) for r in db.execute("select * from rows")]
        finally:
            db.close()
        for r in rows:
            r["doc"] = shas[r["doc"]]
        cards = (self.dir / "_index" / "cards.jsonl").read_text(encoding="utf-8").splitlines()
        told = [{k: v for k, v in d.items() if k not in ("file", "title")} for d in docs.values()]
        return (
            sorted(json.dumps(d, sort_keys=True) for d in told),
            passages,
            sorted(json.dumps(r, sort_keys=True, default=str) for r in rows),
            sorted(cards),
        )


@pytest.fixture
def shelf(tmp_path):
    s = Names(tmp_path)
    s.add("WS widgets 2031.txt", GUIDE)
    s.build()
    s.update()
    return s


def review(shelf, name="scan0042.TXT", text=REVIEW, **more):
    answer = dict({"type": "review", "short": "Sprockets", "points": ["WID-01a#2"]}, **more)
    return shelf.read(name, text, **answer)


def test_an_article_is_named_and_a_guideline_kept_under_its_name(shelf):
    review(shelf)
    shelf.pubmed["title:Gizmo guideline"] = None
    shelf.read("g.txt", GUIDE + " Gizmos.", type="guideline", tag="XY/ZZ gizmo 2030",
               title="Gizmo guideline", year=2030, specialty="GIZ")  # fmt: skip
    said = shelf.sort()
    assert {m["from"]: m["to"] for m in said["moved"]} == {
        "WS widgets 2031.txt": HOME,
        "scan0042.TXT": NAMED,
        "g.txt": "Gizmos/XY ZZ gizmo 2030.txt",
    }
    assert set(shelf.tree()) == {HOME, NAMED, "Gizmos/XY ZZ gizmo 2030.txt"}
    assert shelf.record("Gizmos/XY ZZ gizmo 2030.txt")["tag"] == "XY/ZZ gizmo 2030"
    assert shelf.names("sort")["moved"] == []  # again: nothing


def test_the_owners_files_move_only_by_the_plan_he_was_shown(shelf):
    before = shelf.tree()
    assert not shelf.names("sort")["ok"]
    old = shelf.names("plan")
    assert old["moves"] == [{"from": "WS widgets 2031.txt", "to": HOME}]
    review(shelf)
    assert not shelf.names("sort", "--shown", old["plan"])["ok"]  # another plan by now
    assert set(before) <= set(shelf.tree())
    assert shelf.sort()["ok"]
    review(shelf, "later.txt", TRIAL, type="trial", short="Gizmo infusion")
    assert [m["from"] for m in shelf.names("sort")["moved"]] == ["later.txt"]  # new: no asking


def test_a_taken_name_is_told_apart_and_nothing_is_overwritten(shelf):
    review(shelf)
    shelf.add("widgets/j sprock sprockets 2030.txt", "Something else that lies there. " * 20)
    held = sorted(shelf.tree().values())
    said = shelf.sort()
    assert "widgets/J Sprock Sprockets 2030 (2).txt" in [m["to"] for m in said["moved"]]
    assert sorted(shelf.tree().values()) == held
    assert shelf.names("sort")["moved"] == []


def test_a_duplicate_stays_where_it_is_and_is_named(shelf):
    review(shelf)
    shelf.add("copy.txt", REVIEW)
    shelf.read("reprint.txt", REVIEW + " Reprinted.", type="review")
    stay = {s["file"]: s["why"] for s in shelf.sort()["stay"]}
    assert "duplicate" in stay["copy.txt"] and "duplicate" in stay["reprint.txt"]
    assert {"copy.txt", "reprint.txt"} <= set(shelf.tree())


def test_one_command_puts_everything_back(shelf):
    review(shelf)
    before = shelf.tree()
    shelf.sort()
    said = shelf.names("undo")
    assert said["undid"] == 1 and said["failed"] == []
    assert shelf.tree() == before and shelf.record("scan0042.TXT")["type"] == "review"
    assert shelf.names("sort")["moved"] == []  # not sorted again behind his back
    shelf.set("--file", "scan0042.TXT", "--specialty", "GIZ")
    moved = shelf.names("sort")["moved"]
    assert [m["to"] for m in moved] == ["Gizmos/J Sprock Sprockets 2030.txt"]
    assert not shelf.names("undo", "--run", "1")["ok"]  # undone already


def test_the_kept_reading_and_the_checked_mark_go_with_the_file(shelf):
    path = shelf.dir / "library.json"
    told = shelf.manifest()
    told["documents"][0]["checked"] = told["documents"][0]["sha"]
    path.write_text(json.dumps(told), encoding="utf-8")
    shelf.add("_rows/WS widgets 2031.ai.jsonl", '{"kept": 1}\n')
    shelf.add("_rows/_settled.jsonl", "")
    shelf.sort()
    assert "_rows/Widgets/WS widgets 2031.ai.jsonl" in shelf.tree()
    assert "_rows/_settled.jsonl" in shelf.tree()
    assert "_rows/WS widgets 2031.ai.jsonl" not in shelf.tree()
    assert shelf.record(HOME)["checked"] == shelf.record(HOME)["sha"]
    assert shelf.build()["checked"] == [HOME]
    shelf.names("undo")
    assert "_rows/WS widgets 2031.ai.jsonl" in shelf.tree()


def test_a_run_cut_off_is_finished_by_the_next(shelf, monkeypatch):
    review(shelf)
    shelf.add("_rows/scan0042.ai.jsonl", "{}\n")
    mark, rename, done = shelf.names("plan")["plan"], os.rename, []

    def cut(a, b):
        if len(done) == 2:
            raise KeyboardInterrupt
        done.append(b)
        rename(a, b)

    monkeypatch.setattr(os, "rename", cut)
    with pytest.raises(KeyboardInterrupt):
        shelf.names("sort", "--shown", mark)
    monkeypatch.setattr(os, "rename", rename)
    assert NAMED in shelf.tree() and "_rows/scan0042.ai.jsonl" in shelf.tree()
    shelf.update()
    shelf.names("sort")
    assert set(shelf.tree()) == {HOME, NAMED, "_rows/" + NAMED.replace(".txt", ".ai.jsonl")}
    assert shelf.record(NAMED)["placed"] == NAMED
    shelf.names("undo")
    assert "scan0042.TXT" in shelf.tree() and "_rows/scan0042.ai.jsonl" in shelf.tree()


def test_a_file_the_owner_moved_since_is_left_there(shelf):
    shelf.sort()
    shutil.move(str(shelf.dir / HOME), str(shelf.dir / "mine.txt"))
    shelf.update()
    said = shelf.names("sort")
    assert said["moved"] == [] and said["stay"][0]["file"] == "mine.txt"
    assert [f["file"] for f in shelf.names("undo")["failed"]] == [HOME]
    assert "mine.txt" in shelf.tree()


def test_an_article_pubmed_has_not_answered_for_waits_with_its_name(shelf):
    shelf.pubmed = {}
    review(shelf)
    stay = {s["file"]: s["why"] for s in shelf.sort()["stay"]}
    assert "PubMed" in stay["scan0042.TXT"] and "scan0042.TXT" in shelf.tree()


def test_the_index_holds_the_same_before_and_after_sorting(tmp_path, monkeypatch):
    tools = fake_pdftotext(tmp_path)
    monkeypatch.setenv("PATH", tools + os.pathsep + os.environ["PATH"])

    def parser(path, reading):
        texts = ["Sprocket therapy suits a carrier.", "Levers need a yearly audit."]
        texts += ["Pulleys are graded by depth.", "Boilers are lagged in autumn."]
        return [{"page": 1, "text": t, "level": "B"} for t in texts]

    monkeypatch.setattr(ei.rows_module(), "PARSERS", {"ws": parser})
    shelf = Names(tmp_path)
    shelf.add("WS widgets 2031.pdf", GUIDE)
    shelf.add("deep/XY gizmo 2030.txt", GUIDE + " Gizmos.")
    shelf.add("_rows/WS widgets 2031.ai.jsonl", "{}\n")
    shelf.build()
    shelf.pubmed["title:Gizmo guideline"] = None
    shelf.update()
    shelf.answer("deep/XY gizmo 2030.txt", type="guideline", title="Gizmo guideline",
                 tag="XY gizmo 2030", points=["GIZ-01a#1"])  # fmt: skip
    review(shelf)
    shelf.add("copy.txt", REVIEW)
    shelf.update()
    shelf.build()
    before = shelf.holds()
    copy = Names.__new__(Names)  # on a copy of the folder, as before the first real run
    copy.tmp, copy.blueprint, copy.pubmed = shelf.tmp, shelf.blueprint, shelf.pubmed
    copy.dir = shelf.tmp / "copy"
    shutil.copytree(str(shelf.dir), str(copy.dir))
    moved = [m["to"] for m in copy.sort()["moved"]]
    assert sorted(moved) == ["Gizmos/XY gizmo 2030.txt", NAMED, HOME.replace(".txt", ".pdf")]
    copy.build()

    def bare(held):  # `same_file` names a path of its own
        return [json.dumps({k: v for k, v in json.loads(d).items() if k != "same_file"})
                for d in held[0]], held[1:]  # fmt: skip

    assert bare(copy.holds()) == bare(before)
    assert all(before) and len(before[2]) == 4 and len(before[3]) > 1


def test_with_no_index_every_file_is_the_owners_and_waits_for_his_yes(tmp_path):
    shelf = Names(tmp_path)
    shelf.add("old guideline scan.txt", GUIDE)
    shelf.pubmed["title:Widget guideline"] = None
    shelf.update()
    shelf.answer("old guideline scan.txt", type="guideline", title="Widget guideline",
                 tag="WS widgets 2031", specialty="WID")  # fmt: skip
    shelf.update()
    assert not shelf.names("sort")["ok"] and "old guideline scan.txt" in shelf.tree()
    assert [m["to"] for m in shelf.sort()["moved"]] == ["Widgets/old guideline scan.txt"]


def test_an_article_added_since_the_last_build_is_named_but_by_the_plan(tmp_path):
    shelf = Names(tmp_path)
    shelf.add("WS widgets 2031.txt", GUIDE)
    shelf.build()
    review(shelf)
    assert not shelf.names("sort")["ok"]
    assert NAMED in [m["to"] for m in shelf.sort()["moved"]]


def test_on_a_disk_blind_to_capitals_the_record_has_the_path_the_disk_gives(shelf, monkeypatch):
    path = ln.real

    def real(folder, rel):  # a Mac: "Widgets/x" is a file of the folder that is there
        return path(folder, "/".join("widgets" if p == "Widgets" else p for p in rel.split("/")))

    monkeypatch.setattr(ln, "real", real)
    shelf.add("widgets/.keep", "")
    told = shelf.manifest()
    told["documents"][0]["checked"] = told["documents"][0]["sha"]
    (shelf.dir / "library.json").write_text(json.dumps(told), encoding="utf-8")
    shelf.sort()
    assert "widgets/WS widgets 2031.txt" in shelf.tree()
    assert shelf.build()["checked"] == ["widgets/WS widgets 2031.txt"]
    assert shelf.update()["to_read"] == 0 and shelf.names("sort")["stay"] == []


@pytest.mark.parametrize("owner", ["a", "b"])
def test_two_files_of_one_name_never_come_to_share_a_reading(tmp_path, owner):
    shelf = Names(tmp_path)
    shelf.add("a/WS widgets 2031.txt", GUIDE)
    shelf.add("b/WS widgets 2031.md", GUIDE + " two")
    shelf.add("_rows/%s/WS widgets 2031.ai.jsonl" % owner, "{}\n")
    shelf.build()
    shelf.update()
    before = shelf.tree()
    said = shelf.sort()
    assert [m["from"] for m in said["moved"]] == ["a/WS widgets 2031.txt"]
    assert "taken" in said["stay"][0]["why"]
    kept = "Widgets" if owner == "a" else "b"
    assert "_rows/%s/WS widgets 2031.ai.jsonl" % kept in shelf.tree()
    shelf.names("undo")
    assert shelf.tree() == before


def test_a_document_whose_reading_cannot_follow_goes_back(shelf, monkeypatch):
    shelf.add("_rows/WS widgets 2031.ai.jsonl", "{}\n")
    before, rename = shelf.tree(), os.rename

    def refuse(a, b):
        if str(a).endswith(".ai.jsonl"):
            raise PermissionError(1, "Operation not permitted")
        rename(a, b)

    monkeypatch.setattr(os, "rename", refuse)
    said = shelf.sort()
    assert said["moved"] == [] and "refused" in said["failed"][0]["why"]
    assert shelf.tree() == before
    monkeypatch.setattr(os, "rename", rename)
    assert len(shelf.sort()["moved"]) == 1
    monkeypatch.setattr(os, "rename", refuse)
    assert len(shelf.names("undo")["failed"]) == 1
    monkeypatch.setattr(os, "rename", rename)
    assert shelf.names("undo")["undid"] == 2 and shelf.tree() == before


def test_what_is_only_in_icloud_is_named_and_its_place_is_taken(shelf):
    review(shelf)
    shelf.add("Widgets/.J Sprock Sprockets 2030.txt.icloud", "a placeholder")
    shelf.add("_rows/.WS widgets 2031.ai.jsonl.icloud", "a placeholder")
    assert shelf.update()["not_downloaded"] == [NAMED]
    said = shelf.sort()
    assert [m["to"] for m in said["moved"]] == [NAMED.replace(".txt", " (2).txt")]
    stay = {s["file"]: s["why"] for s in said["stay"]}
    assert "iCloud" in stay[NAMED] and "iCloud" in stay["WS widgets 2031.txt"]


def test_a_broken_run_file_is_read_from_the_copy_beside_it(shelf):
    before = shelf.tree()
    shelf.sort()
    for path in (shelf.dir / "_records" / "moves" / "0001.json", shelf.dir / "library.json"):
        whole = path.read_text(encoding="utf-8")
        path.with_name(path.name + ".new").write_text(whole, encoding="utf-8")
        path.write_text(whole[:60], encoding="utf-8")
    shelf.update()  # nothing new, and the list is whole again: the build reads it alone
    assert shelf.manifest()["documents"][0]["placed"] == HOME
    assert shelf.names("undo")["undid"] == 1 and shelf.tree() == before


def test_a_file_changed_since_the_run_was_written_is_not_moved(shelf):
    shelf.sort()
    shelf.add(HOME, GUIDE + " Another edition.")
    assert "changed" in shelf.names("undo")["failed"][0]["why"] and HOME in shelf.tree()
