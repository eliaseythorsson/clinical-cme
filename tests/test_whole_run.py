# SPDX-License-Identifier: MIT
"""A run of the whole-guideline pass (#822): the queue that hands out its jobs, the sheets of the
readings that follow a batch, the units of tables, and the cheap checks, through the real commands
on invented material. The run folder is the test's own; its batch is called "work"."""

import json
import os
import sqlite3

import pytest

from test_evidence import ei
from test_passage_claims import filler, make_library
from test_whole_claims import DOSE, PLAIN, TAG, URL, batch, blueprint, wc  # noqa: F401
from whole_pass import base, jobs, layout, lint, pictures, readings

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")


class Run:
    def __init__(self, batch, folder):  # noqa: F811
        self.batch, self.folder = batch, folder

    def __call__(self, cmd, *more):
        return wc.main([cmd, str(self.folder)] + [str(m) for m in more])

    def next(self, worker, capsys):
        capsys.readouterr()
        assert self("next", worker, "--no-advance") == 0
        return capsys.readouterr().out

    def write(self, name, text):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def lines(self, name, *rows):
        self.write(name, "".join(json.dumps(r) + "\n" for r in rows))

    def json(self, capsys, cmd, *more):
        capsys.readouterr()
        self(cmd, *more)
        return json.loads(capsys.readouterr().out)

    def text(self, name):
        return (self.folder / name).read_text(encoding="utf-8")


@pytest.fixture
def run(batch, tmp_path):  # noqa: F811
    r = Run(batch, tmp_path)
    settings = {"index": batch.index_dir, "bank": "bank", "sources": "sources.json"}
    r.write("run.json", json.dumps(dict(settings, blueprint=os.path.basename(blueprint(tmp_path)))))
    r.write("BATCHES", "work\n")
    batch.units()
    return r


def ok(*numbers):
    return [{"n": n, "v": "ok"} for n in numbers]


def finish(run, *lines):
    """The batch read, judged right in one round and closed."""
    run.batch.to_review(*lines)
    for which in "AB":
        run.batch.votes(1, which, *ok(*range(1, len(lines) + 1)))
    assert run("advance", "--once") == 0
    assert run("next", "last", "--no-advance") == 0
    assert (run.batch.folder / "DONE").is_file()


# ---------------------------------------------------------------- the queue


def test_a_unit_goes_from_its_reader_to_two_others_and_is_done(run, capsys):
    got = run.next("w1", capsys)
    assert "ROLE: reader" in got and "D000-01" in got and "reader.md" in got
    assert run.next("w2", capsys) == "WAIT\n"  # it is handed out
    run.batch.read(DOSE, PLAIN)
    assert run.next("w2", capsys) == "WAIT\n"  # its duplicates are not set aside yet
    run("advance", "--once")
    assert run.next("w1", capsys) == "WAIT\n"  # never what one wrote
    a = run.next("w2", capsys)
    assert "reviewer A, round 1" in a and "reader.md" in a and "reviewer.md" in a
    assert run.next("w2", capsys) == "WAIT\n"  # never both reviewers of a unit
    assert "reviewer B, round 1" in run.next("w3", capsys)
    run.batch.votes(1, "A", *ok(1, 2))
    run.batch.votes(1, "B", *ok(1))
    run("advance", "--once")
    assert run.next("w4", capsys) == "FINISHED\n"
    assert (run.batch.folder / "DONE").is_file()
    assert run.json(capsys, "status") == {"parts": 1, "settled": 1}


def test_nothing_new_is_given_while_ones_own_check_fails(run, capsys):
    run.next("w1", capsys)
    run.batch.write("out/D000-01.jsonl", [dict(DOSE, page=9)])
    assert run.next("w1", capsys).startswith("YOURS FIRST\nwork/D000-01: ")
    assert run.next("w2", capsys) == "WAIT\n"  # another is not held up by it
    assert run.batch.read(DOSE) == 0
    run("advance", "--once")
    run.next("w2", capsys)
    run.batch.votes(1, "A", {"n": 1, "v": "fix", "why": "condition"})
    assert run.next("w2", capsys).startswith("YOURS FIRST\nwork/D000-01: ")
    run.batch.votes(1, "A", *ok(1))
    assert run.next("w2", capsys) == "WAIT\n"
    run.write("STOP", "")
    run.batch.votes(1, "A", {"n": 1, "v": "fix", "why": "condition"})
    assert run.next("w2", capsys) == "FINISHED\n"


def test_the_check_an_assignment_names_runs_as_it_stands(run, capsys):
    got = run.next("w1", capsys)
    run.batch.write("out/D000-01.jsonl", [DOSE])
    check = got.split("CHECK after each: ")[1].split("\n")[0].replace("<UNIT>", "D000-01")
    assert wc.main(check.split("whole_claims.py ")[1].split()) == 0


def test_close_pairs_are_handed_out_before_the_batch_is_done(run, capsys):
    near = dict(DOSE, statement="In adults short of widgets, start sprocketol at 5 mg once daily.")
    run.batch.to_review(DOSE, near)
    for which in "AB":
        run.batch.votes(1, which, *ok(1, 2))
    run("advance", "--once")
    got = run.next("w1", capsys)
    assert "ROLE: twins" in got and "DOCUMENTS: D000" in got and "reader.md" not in got
    assert not (run.batch.folder / "DONE").exists()


def test_a_job_nobody_did_is_handed_out_again(run, capsys):
    run.next("w1", capsys)
    path = run.batch.folder / "assigned.json"
    given = json.loads(path.read_text(encoding="utf-8"))
    given["R D000-01"]["t"] -= jobs.STALE + 1
    path.write_text(json.dumps(given), encoding="utf-8")
    assert "ROLE: reader" in run.next("w2", capsys)


def test_an_assignment_is_no_longer_than_an_agent_has_room_for(run, monkeypatch):
    units = ["D000-%02d" % i for i in range(1, 6)]
    meta = {"docs": {"D000": {"tag": TAG, "units": units, "pages": 5}}}
    meta["units"] = {u: {"doc": "D000", "words": 9000, "code": "x", "pages": [1]} for u in units}
    run.write("work/meta.json", json.dumps(meta))
    assert jobs.take(str(run.folder), "w1")[2] == units[:2]  # 18,000 of 20,000 words
    monkeypatch.setattr(jobs, "CAP", 100)
    assert jobs.take(str(run.folder), "w2")[2] == units[2:3]  # one unit at least


def test_a_sheet_of_other_claims_is_printed_again(run):
    run.batch.to_review(DOSE, PLAIN)
    path = run.batch.folder / "sheets" / "D000-01.1.A.txt"
    right = path.read_text(encoding="utf-8")
    path.write_text(right.replace(right.split("sheet ")[1][:12], "0" * 12), encoding="utf-8")
    run("advance", "--once")
    assert path.read_text(encoding="utf-8") == right


def test_stop_and_limit_hold_the_queue(run, capsys):
    run("stop")
    assert run.next("w1", capsys) == "FINISHED\n"
    run("stop", "--clear")
    assert run.json(capsys, "limit", "work", "--docs", "D009") == {"parts": 0}
    assert run.next("w1", capsys) == "FINISHED\n"
    assert run.json(capsys, "limit", "work", "--parts", 5) == {"parts": 1}
    assert "ROLE: reader" in run.next("w1", capsys)
    run("limit", "--clear")
    assert not (run.folder / "LIMIT.json").exists()


def test_a_verdict_file_with_a_fault_goes_back_to_the_queue(run, capsys):
    run.batch.to_review(PLAIN)
    run.batch.votes(1, "A", {"n": 1, "v": "perhaps"})
    run("advance", "--once")
    assert not (run.batch.folder / "rev" / "D000-01.1.A.jsonl").exists()
    assert len(list((run.batch.folder / "bad").iterdir())) == 1
    assert "reviewer A, round 1" in run.next("w2", capsys)


def test_a_fresh_verdict_file_with_a_fault_is_left_to_its_reviewer(run, capsys):
    run.batch.to_review(PLAIN)
    assert "reviewer A" in run.next("w2", capsys)
    run.batch.votes(1, "A", {"n": 1, "v": "perhaps"})
    run("advance", "--once")
    assert (run.batch.folder / "rev" / "D000-01.1.A.jsonl").exists()


def test_trouble_in_one_batch_is_written_down(run):
    run.write("BATCHES", "work\nother\n")
    run.write("other/meta.json", json.dumps({"docs": {"D001": {}}, "units": {}}))
    assert run("advance", "--once") == 1
    assert "other" in run.text("errors.log")


def test_a_new_batch_takes_what_no_batch_holds(tmp_path, capsys):
    pages = ["Sprocketol 5 mg daily. " + filler(1)]
    lost = ["The widget count is \ufffd 30. " + filler(2)]
    docs = [
        ("Other widgets 2030", 2030, pages, {}),
        (TAG, 2031, pages, {}),
        ("Lost 2030", 2030, lost, {}),
    ]
    index = make_library(tmp_path, docs, []) + "/_index"
    record = {"body": "WS", "year": 2031, "url": URL}
    run = Run(None, tmp_path)
    run.write("sources.json", json.dumps({t: dict(record, title=t) for t, *_ in docs}))
    (tmp_path / "bank" / "claims").mkdir(parents=True)
    settings = {"index": index, "bank": "bank", "sources": "sources.json"}
    run.write("run.json", json.dumps(dict(settings, blueprint=blueprint(tmp_path))))
    assert run.json(capsys, "batch", "b01", "--size", 1)["documents"] == 1
    # the one a decision point names comes first; the one that lost a sign waits
    assert [d["tag"] for d in json.loads(run.text("b01/meta.json"))["docs"].values()] == [TAG]
    assert run.json(capsys, "batch", "b02")["documents"] == 1
    assert run.json(capsys, "batch", "b03")["documents"] == 0
    assert run.json(capsys, "batch", "b03", "--with-lost-signs")["documents"] == 1
    assert layout.batches(str(tmp_path)) == ["b01", "b02", "b03"]


def test_each_documents_own_index_answers_as_the_whole_does(run, capsys):
    assert run.json(capsys, "split-index") == {"written": 1}
    assert run.json(capsys, "split-index") == {"written": 0}
    assert layout.index_for(str(run.batch.folder), None, "D000") == str(run.folder / "idx" / "D000")
    run.batch.write("out/D000-01.jsonl", [DOSE])
    assert wc.main(["check", str(run.batch.folder), "D000-01"]) == 0
    db = sqlite3.connect(os.path.join(run.batch.index_dir, "library.db"))
    db.execute("update passages set text='Another text.' where locator='p. 2'")
    db.commit()
    db.close()
    assert run.json(capsys, "split-index") == {"written": 1}


def test_a_split_index_opens_whatever_the_documents_number_is(tmp_path):
    docs = [("WS bolts 2030", 2030, ["Bolts."], {}), (TAG, 2031, ["Widgets."], {})]
    index = make_library(tmp_path, docs, []) + "/_index"
    layout.split_index(str(tmp_path), index)
    lib = base.pc.Library(str(tmp_path / "idx" / "D001"), from_index=True)
    assert lib.doc_of(TAG) == 1 and lib.is_guideline(1) and lib.pages(1) == ["Widgets."]
    assert lib.doc_of("WS bolts 2030") is None


# ---------------------------------------------------------------- units


def test_a_correction_printed_elsewhere_stands_with_the_unit_it_changes(run):
    run.lines("notices.jsonl", {"doc": "D000", "page": 2, "text": "p. 90 corrects the dose."})
    run.batch.units()
    text = run.text("work/in/D000-01.txt")
    assert text.index("NOTICES ON THESE PAGES") > text.index("Lever rust.")
    assert "- p. 2: p. 90 corrects the dose." in text


def test_a_unit_already_read_stops_the_cutting_and_nothing_is_written(run):
    run.batch.read(DOSE)
    before = run.text("work/in/D000-01.txt"), run.text("work/meta.json")
    run.lines("notices.jsonl", {"doc": "D000", "page": 2, "text": "p. 90 corrects the dose."})
    with pytest.raises(SystemExit):
        run.batch.units()
    assert (run.text("work/in/D000-01.txt"), run.text("work/meta.json")) == before


# ---------------------------------------------------------------- readings after a batch


def test_claims_are_moved_from_a_point_they_do_not_answer(run, capsys):
    finish(run, DOSE, PLAIN)
    dose = next(c for c in run.batch.finals() if c["kind"] == "dose")
    assert run.json(capsys, "place-sheets", "work", "--set", "p1") == {"sheets": 1, "claims": 1}
    text = run.text("place/p1/01.txt")
    assert "--- WID-01a#1 Which dose of sprocketol to start (1 claims)" in text
    assert dose["id"] in text and "Rust on the lever" not in text  # it stands under no point
    run.lines("place/p1/01.moves.jsonl", {"id": dose["id"], "to": "WID-01a", "why": "no choice"})
    assert run("place-apply", "--set", "p1") == 0
    assert wc.main(["fixes", str(run.batch.folder), "--write"]) == 0
    assert run.batch.rows("amend.jsonl") == [{"id": dose["id"], "to": {"point": "WID-01a"}}]
    run.lines("place/p1/01.moves.jsonl", {"id": dose["id"], "to": "WID-77"})
    assert run("place-apply", "--set", "p1") == 1


def test_the_safety_sheet_holds_all_claims_as_corrected(run, capsys):
    finish(run, DOSE, PLAIN)
    dose, plain = sorted(run.batch.finals(), key=lambda c: c["locator"])
    new = dict(plain, id="whl-0123456789abcdef", statement="Added afterwards.", locator="p. 1")
    run.lines(
        "work/amend.jsonl",
        {"id": dose["id"], "to": {"statement": "As corrected."}},
        {"id": plain["id"], "drop": True},
        {"doc": "D000", "new": new},
    )
    assert run.json(capsys, "safety-sheets", "work", "--set", "s1")["claims"] == 2
    lines = run.text("safe/s1/01.txt").splitlines()
    assert lines[-2:] == [new["id"] + " p1 - Added afterwards.", dose["id"] + " p2 * As corrected."]
    assert json.loads(run.text("safe/s1/where.json"))[dose["id"]] == ["work", "D000-01"]


def test_sheets_never_split_a_group():
    assert readings.in_sheets([("a", 5), ("b", 5), ("c", 30), ("d", 1)], 10) == [
        ["a", "b"],
        ["c"],
        ["d"],
    ]


def test_an_audit_draws_the_same_claims_for_the_same_seed(run, capsys):
    finish(run, DOSE, PLAIN)
    args = ("audit-sample", "work", "--name", "a", "--claims", 2, "--seed", 4)
    assert run.json(capsys, *args) == {"claims": 2, "read_by_two": 1}
    first = run.text("audit/a.txt")
    assert "in/D000-01.txt p. 2 | WID-01a#1 | dose | " in first.replace(os.sep, "/")
    run(*args)
    assert run.text("audit/a.txt") == first


def test_an_audit_draws_claims_with_their_corrections(run, capsys):
    finish(run, DOSE, PLAIN)
    dose, plain = [c["id"] for c in run.batch.finals()]
    new = "In dry levers start sprocketol at 5 mg once daily."
    run.lines(
        "work/amend.jsonl",
        {"id": dose, "to": {"statement": new}},
        {"id": plain, "drop": True},
    )
    run("audit-sample", "work", "--name", "a", "--claims", 9, "--seed", 4)
    text = run.text("audit/a.txt")
    assert new in text and len(text.splitlines()) == 1
    assert DOSE["statement"] not in text and PLAIN["statement"] not in text


# ---------------------------------------------------------------- checks by script


@pytest.mark.parametrize(
    "text, figures",
    [
        ("1,500 mg and 2 000 mL", {"1500", "2000"}),
        ("6·5 mmol, .80 and 7.0", {"6.5", "0.8", "7"}),
        ("two hundred, twelve", {"200", "12"}),
        ("10-20 000 units", {"10", "10000", "20000"}),
    ],
)
def test_figures_are_read_as_a_page_may_print_them(text, figures):
    assert lint.figures(text) == figures


def test_a_figure_that_is_not_on_the_cited_page_is_named(run, capsys):
    wrong = "In adults short of widgets, sprocketol is stopped after 60 days."
    bare = "In adults short of widgets, sprocketol is stopped when rust is seen."
    advice = "In adults short of widgets, weigh the lever before 50 mg of sprocketol."
    finish(
        run,
        dict(DOSE, statement=wrong),
        dict(DOSE, statement=bare, kind="threshold"),
        dict(DOSE, statement=advice, kind="recommendation"),
    )
    run.write("pics/D000/p3.v.md", "duration = 60 days")
    assert run.json(capsys, "lint", "work")["hits"] == {"number": 1, "no_figure": 1, "amount": 1}
    hit = next(
        r for r in base.load(str(run.folder / "todo" / "lint.jsonl")) if r["check"] == "number"
    )
    assert (hit["page"], hit["missing"], hit["elsewhere"]) == (2, ["60"], {"60": [3]})
    run.write("pics/D000/p2.v.md", "duration = 60 days")
    assert "number" not in run.json(capsys, "lint", "work")["hits"]


# ---------------------------------------------------------------- tables and figures


def listed(run, *pages, **more):
    rows = [dict({"doc": "D000", "page": p, "tag": TAG, "worth": 1}, **more) for p in pages]
    run.lines("pics/list.jsonl", *rows)
    for p in pages:
        run.write("pics/D000/p%d.jpg" % p, "a picture")


def test_a_page_is_transcribed_by_one_and_checked_by_another(run, capsys):
    listed(run, 2)
    assert run("pictures-next", "t1") == 0
    got = capsys.readouterr().out
    assert "ROLE: transcriber" in got and "p2.jpg" in got
    run.write("pics/D000/p2.w.md", "Table 1")
    run("pictures-next", "t1")
    assert "WAIT" in capsys.readouterr().out
    run("pictures-next", "t2")
    assert "ROLE: verifier" in capsys.readouterr().out
    run.write("pics/D000/p2.v.md", "Table 1")
    run("pictures-next", "t1")
    assert "FINISHED" in capsys.readouterr().out
    assert run.json(capsys, "pictures-next", "--status") == {"done": 1}


def test_a_page_without_its_picture_is_counted_and_not_handed_out(run, capsys):
    listed(run, 2)
    (run.folder / "pics" / "D000" / "p2.jpg").unlink()
    run("pictures-next", "t1")
    assert "WAIT" in capsys.readouterr().out
    assert run.json(capsys, "pictures-next", "--status")["no picture"] == 1


def test_checked_tables_become_units_that_show_what_was_written_from_them(run, capsys):
    finish(run, DOSE, PLAIN)
    listed(run, 2)
    assert run.json(capsys, "pictures-units", "pic01")["waiting"] == 1  # nobody has checked it
    assert layout.batches(str(run.folder)) == ["work"]
    row = "Table 1. sprocketol: dose = 5 mg; limit = not in pregnancy, whatever the widget count is"
    run.write("pics/D000/p2.v.md", row)
    run.lines("prose/list.jsonl", {"doc": "D000", "page": 3})
    run.write("prose/D000/p3.md", "A paragraph the text had lost.")
    assert run.json(capsys, "pictures-units", "pic01") == {"documents": 1, "units": 1, "waiting": 0}
    text = run.text("pic01/in/D000-61.txt")
    assert "#1 Which dose of sprocketol to start" in text and row in text
    assert "- p. 2 " in text and DOSE["statement"] in text and pictures.LOST_TEXT in text
    assert layout.batches(str(run.folder)) == ["work", "pic01"]
    # what is read there may not copy the transcription, and is not written twice
    copied = dict(DOSE, statement="Sprocketol is " + row.split("limit = ")[1] + ".")
    run.lines("pic01/out/D000-61.jsonl", copied)
    assert wc.main(["check", str(run.folder / "pic01"), "D000-61"]) == 1
    assert "eight words" in capsys.readouterr().out
    assert "pictures.md" in run.next("w5", capsys)
    assert run.json(capsys, "pictures-units", "pic02")["units"] == 0


def test_figures_a_transcription_has_and_the_page_not_are_named(run, capsys):
    listed(run, 2, 3, layer=True)
    run.write("pics/D000/p2.txt", "5 mg, 30 days")
    run.write("pics/D000/p2.v.md", "5 mg, 80 days")
    run.write("pics/D000/p3.txt", "10 mg")
    run.write("pics/D000/p3.v.md", "10 mg")
    capsys.readouterr()
    run("pictures-figures")
    assert capsys.readouterr().out.splitlines()[0] == "D000 p. 2: 80"


def test_pages_readers_named_are_found_until_somebody_judges_them(run):
    listed(run, 5)
    run.write("LEFTOUT.md", "- D000-01 pp. 2-6: scrambled\n- D001 p. 12, table lost\n- no page\n")
    run.lines("pics/leftjudged.jsonl", {"doc": "D001", "page": 12, "verdict": "no"})
    # the document has four pages, so 5 and 6 are none
    assert pictures.left_pages(str(run.folder)) == [("D000", 2), ("D000", 3), ("D000", 4)]
    run.write("LEFTOUT.md", "- %s, page 3: the figure is missing\n" % TAG)
    assert pictures.left_pages(str(run.folder)) == [("D000", 3)]
