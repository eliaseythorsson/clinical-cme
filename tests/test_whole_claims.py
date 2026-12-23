# SPDX-License-Identifier: MIT
"""The whole-guideline pass (`whole_claims.py`, `docs/whole-guideline-pass.md`): no claim is filed
that a reviewer who needs to read it has not called right, driven through the real commands on
invented material ("widgets", "sprockets")."""

import json

import pytest

from conftest import load_script
from test_evidence import ei
from test_passage_claims import filler, make_library

wc = load_script("whole_claims")

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

TAG = "WS widgets 2031"
URL = "https://library.example/ws-widgets"
DOSE = {
    "point": "WID-01a#1",
    "statement": "In adults short of widgets, sprocketol is started at 5 mg once daily.",
    "kind": "dose",
    "page": 2,
}
PLAIN = {
    "point": "WID-01a",
    "statement": "Rust on the lever makes widget shortage more likely than bare metal does.",
    "kind": "epidemiology",
    "page": 3,
    "about": ["lever rust"],
}


def blueprint(tmp_path):
    path = tmp_path / "blueprint.json"
    points = ["Which dose of sprocketol to start [%s]" % TAG, "When to stop [Other 2020]"]
    topic = {"label": "Widget shortage", "points": points}
    path.write_text(json.dumps({"WID": {"WID-01": {"WID-01a": topic}}}), encoding="utf-8")
    return str(path)


@pytest.fixture
def batch(tmp_path):
    pages = ["Title page.", "Sprocketol 5 mg daily. " + filler(1), "Lever rust. " + filler(2), ""]
    index = make_library(tmp_path, [(TAG, 2031, pages, {})], []) + "/_index"
    bank = tmp_path / "bank"
    (bank / "claims" / "WID").mkdir(parents=True)
    source = {"title": TAG, "body": "WS", "year": 2031}
    sources = tmp_path / "sources.json"
    sources.write_text(json.dumps({TAG: dict(source, url=URL)}), encoding="utf-8")
    b = tmp_path / "work"

    class Batch:
        folder, index_dir, bank_dir, unit = b, index, bank, "D000-01"

        def run(self, cmd, *more, bp=False, index=False):
            args = [cmd, str(b)] + [str(m) for m in more]
            if index:
                args += ["--from-index", self.index_dir]
            if bp:
                args += ["--blueprint", blueprint(tmp_path)]
            return wc.main(args)

        def units(self, *more):
            return self.run(
                "units", "--bank", bank, "--sources", sources, *more, bp=True, index=True
            )

        def read(self, *lines):
            self.write("out/%s.jsonl" % self.unit, lines)
            return self.run("check", self.unit, bp=True, index=True)

        def write(self, name, lines):
            (b / name).parent.mkdir(parents=True, exist_ok=True)
            (b / name).write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")

        def rows(self, name):
            return wc.load(str(b / name))

        def to_review(self, *lines):
            self.units()
            assert self.read(*lines) == 0
            assert self.run("dedupe", "--bank", bank) == 0
            assert self.run("sheets", "--round", 1) == 0

        def votes(self, n, which, *lines):
            self.write("rev/%s.%d.%s.jsonl" % (self.unit, n, which), lines)

        def settle(self, n):
            return self.run("settle", "--round", n, bp=True, index=True)

        def file(self):
            return self.run("file", "--bank", bank, "--date", "2031-02-01")

    return Batch()


def test_units_hold_every_page_with_text_once():
    pages = ["a " * 40, "b " * 40, "", "c " * 90, "d " * 10]
    assert wc.cut(pages, 100) == [[1, 2], [4, 5]]
    long = ["x " * 300, "y " * 60]
    assert wc.cut(long, 100) == [[1], [2]]


def test_a_unit_holds_its_source_pages_and_the_decision_points_that_name_it(batch):
    assert batch.units() == 0
    text = (batch.folder / "in" / "D000-01.txt").read_text(encoding="utf-8")
    assert "#1 Which dose of sprocketol to start" in text
    assert "---- PDF p. 2" in text and "Lever rust." in text
    assert "---- PDF p. 4" not in text  # a page with no text


def test_a_file_of_two_papers_gives_each_page_its_own_address():
    doc = {"url": URL, "parts": [{"from_page": 5, "url": URL + "/2"}]}
    assert [wc.page_url(doc, p) for p in (4, 5, 9)] == [URL, URL + "/2", URL + "/2"]
    assert wc.page_url({"url": URL}, 9) == URL


def test_a_replaced_chapter_is_not_read(batch, tmp_path):
    skip = tmp_path / "skip.json"
    skip.write_text(json.dumps({TAG: {"why": "newer", "pages": [[2, 2]]}}), encoding="utf-8")
    batch.units("--skip", skip)
    text = (batch.folder / "in" / "D000-01.txt").read_text(encoding="utf-8")
    assert "---- PDF p. 3" in text and "---- PDF p. 2" not in text


def test_a_document_without_an_https_address_is_named_and_not_read(batch, tmp_path, capsys):
    (tmp_path / "sources.json").write_text(json.dumps({TAG: {"url": None}}), encoding="utf-8")
    batch.units()
    assert json.loads(capsys.readouterr().out)["no_address"] == [TAG]


@pytest.mark.parametrize(
    "change, why",
    [
        ({"point": "WID-09z"}, "no such sub-topic"),
        ({"point": "WID-01a#3"}, "no such sub-topic"),
        ({"page": 9}, "page number of the document"),
        ({"statement": "Give \ufffd 5 mg of sprocketol daily."}, "unreadable character"),
        ({"statement": filler(1)[:200]}, "eight words in a row"),
        ({"kind": "advice"}, "the bank refuses it"),
        ({"note": "x"}, "not a field"),
    ],
)
def test_a_line_the_bank_or_the_pass_would_refuse_fails(batch, capsys, change, why):
    batch.units()
    assert batch.read(dict(DOSE, **change)) == 1
    assert why in capsys.readouterr().out
    assert not batch.rows("r1/D000-01.jsonl")


def test_a_checked_line_becomes_a_full_claim(batch):
    batch.to_review(DOSE, PLAIN)
    first = batch.rows("r1/D000-01.jsonl")[0]
    assert first["id"].startswith("whl-") and first["url"] == URL
    assert first["locator"] == "p. 2" and first["tier"] == 1 and first["standing"] == "checked"


def test_a_fact_said_twice_stays_once_but_another_figure_or_a_negation_is_another_fact():
    a = "In adults short of widgets, sprocketol is started at 5 mg once daily."
    assert wc.same_fact(a, "Sprocketol is started at 5 mg once daily in adults short of widgets.")
    assert not wc.same_fact(a, a.replace("5 mg", "10 mg"))
    assert not wc.same_fact(a, a.replace("is started", "is not started"))


def test_a_dose_needs_both_reviewers_and_a_plain_fact_one(batch, capsys):
    batch.to_review(DOSE, PLAIN)
    b_sheet = (batch.folder / "sheets" / "D000-01.1.B.txt").read_text(encoding="utf-8")
    assert "1. " in b_sheet and "2. " not in b_sheet
    batch.votes(1, "A", {"n": 1, "v": "ok"}, {"n": 2, "v": "ok"})
    assert batch.settle(1) == 1
    assert "no verdicts of reviewer B" in capsys.readouterr().out
    assert batch.file() == 1  # not settled: refused whole
    assert not list((batch.bank_dir / "claims" / "WID").iterdir())
    batch.votes(1, "B", {"n": 1, "v": "ok"})
    assert batch.settle(1) == 0
    assert batch.file() == 0
    assert len(wc.load(str(batch.bank_dir / "claims" / "WID" / "WID-01a.jsonl"))) == 2


def test_a_claim_with_no_verdict_holds_the_unit(batch, capsys):
    batch.to_review(DOSE, PLAIN)
    batch.votes(1, "A", {"n": 1, "v": "ok"})
    batch.votes(1, "B", {"n": 1, "v": "ok"})
    assert batch.settle(1) == 1
    assert "no verdict on 2" in capsys.readouterr().out


def test_one_reviewers_fault_sends_the_claim_to_new_reviewers_as_rewritten(batch):
    batch.to_review(DOSE)
    fixed = "In adults short of widgets, start sprocketol with 5 mg once daily, taken with food."
    batch.votes(1, "A", {"n": 1, "v": "ok"})
    batch.votes(1, "B", {"n": 1, "v": "fix", "why": "condition", "to": {"statement": fixed}})
    assert batch.settle(1) == 0
    assert not batch.rows("final/D000-01.jsonl")
    assert [c["statement"] for c in batch.rows("r2/D000-01.jsonl")] == [fixed]
    assert batch.file() == 1  # round 2 is open
    batch.run("sheets", "--round", 2)
    batch.votes(2, "A", {"n": 1, "v": "ok"})
    batch.votes(2, "B", {"n": 1, "v": "ok"})
    assert batch.settle(2) == 0 and batch.file() == 0
    assert [c["statement"] for c in batch.rows("final/D000-01.jsonl")] == [fixed]


def test_a_missing_fact_is_read_by_another_before_it_counts(batch):
    batch.to_review(PLAIN)
    batch.votes(1, "A", {"n": 1, "v": "ok"}, {"new": DOSE})
    assert batch.settle(1) == 0
    assert len(batch.rows("final/D000-01.jsonl")) == 1
    assert batch.rows("r2/D000-01.jsonl")[0]["kind"] == "dose"


def test_what_is_dropped_or_never_settled_is_listed_not_filed(batch):
    batch.to_review(DOSE, PLAIN)
    batch.votes(1, "A", {"n": 1, "v": "drop", "why": "unreadable"}, {"n": 2, "v": "ok"})
    batch.votes(1, "B", {"n": 1, "v": "ok"})
    assert batch.settle(1) == 0 and batch.file() == 0
    assert [x["why"] for x in batch.rows("left/D000-01.1.jsonl")] == ["unreadable"]
    assert [c["kind"] for c in batch.rows("final/D000-01.jsonl")] == ["epidemiology"]


def test_verdicts_made_for_another_version_of_the_sheet_are_refused(batch, capsys):
    batch.to_review(PLAIN)
    batch.votes(1, "A", {"sheet": "0123456789ab"}, {"n": 1, "v": "ok"})
    assert batch.settle(1) == 1
    assert "another version" in capsys.readouterr().out


def test_filing_twice_adds_nothing_and_a_fact_the_bank_holds_is_not_written(batch):
    batch.to_review(PLAIN)
    batch.votes(1, "A", {"n": 1, "v": "ok"})
    batch.settle(1)
    batch.file()
    path = batch.bank_dir / "claims" / "WID" / "WID-01a.jsonl"
    before = path.read_text(encoding="utf-8")
    batch.file()
    assert path.read_text(encoding="utf-8") == before
    assert "about" not in json.loads(before)


def test_the_report_tells_faults_from_labels(batch, capsys):
    batch.to_review(DOSE, PLAIN)
    batch.votes(
        1,
        "A",
        {"n": 1, "v": "fix", "why": "figure", "to": {"statement": "Start sprocketol at 6 mg."}},
        {"n": 2, "v": "fix", "why": "point", "to": {"point": "WID-01a#2"}},
    )
    batch.votes(1, "B", {"n": 1, "v": "ok"})
    assert batch.settle(1) == 0
    capsys.readouterr()
    batch.run("report")
    got = json.loads(capsys.readouterr().out)["round_1"]
    assert (got["judged"], got["faults"], got["labels"]) == (2, 1, 1)
    assert got["fault_rate_percent"] == 50.0
