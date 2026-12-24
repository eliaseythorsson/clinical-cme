# SPDX-License-Identifier: MIT
"""The whole-guideline pass (`whole_claims.py`, `docs/whole-guideline-pass.md`): no claim is filed
that a reviewer who needs to read it has not called right, driven through the real commands on
invented material ("widgets", "sprockets")."""

import json

import pytest

from conftest import load_script
from test_evidence import ei
from test_passage_claims import filler, make_library
from whole_pass import alike, base, filing, sorting, state, units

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
def batch(tmp_path, monkeypatch):
    # who may be filed into, and the trial that must come first, are test_whole_trial.py's
    monkeypatch.setattr(filing, "why_not_private", lambda bank: None)
    monkeypatch.setattr(filing, "not_closed", lambda folder, useful_first: None)
    pages = ["Title page.", "Sprocketol 5 mg daily. " + filler(1), "Lever rust. " + filler(2), ""]
    index = make_library(tmp_path, [(TAG, 2031, pages, {})], []) + "/_index"
    bank = tmp_path / "bank"
    (bank / "claims" / "WID").mkdir(parents=True)
    (bank / "check.py").write_text("", encoding="utf-8")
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
            return base.load(str(b / name))

        def to_review(self, *lines):
            self.units()
            assert self.read(*lines) == 0
            assert self.run("dedupe", "--bank", bank) == 0
            assert self.run("sheets", "--round", 1) == 0

        def votes(self, n, which, *lines, sheet=True):
            code = [{"sheet": base.digest(self.rows("r%d/%s.jsonl" % (n, self.unit)))}]
            name = "rev/%s.%d.%s.jsonl" % (self.unit, n, which)
            self.write(name, (code if sheet else []) + list(lines))

        def finals(self):
            return state.finals(str(b), self.unit)

        def problems(self, n, capsys):
            capsys.readouterr()
            assert self.settle(n) == 1
            return " | ".join(json.loads(capsys.readouterr().out)["problems"][self.unit])

        def settle(self, n):
            return self.run("settle", "--round", n, bp=True, index=True)

        def file(self):
            return self.run("file", "--bank", bank, "--date", "2031-02-01")

    return Batch()


def test_units_hold_every_page_with_text_once():
    pages = ["a " * 40, "b " * 40, "", "c " * 90, "d " * 10]
    assert units.cut(pages, 100) == [[1, 2], [4, 5]]
    long = ["x " * 300, "y " * 60]
    assert units.cut(long, 100) == [[1], [2]]


def test_a_unit_holds_its_source_pages_and_the_decision_points_that_name_it(batch):
    assert batch.units() == 0
    text = (batch.folder / "in" / "D000-01.txt").read_text(encoding="utf-8")
    assert "#1 Which dose of sprocketol to start" in text
    assert "---- PDF p. 2" in text and "Lever rust." in text
    assert "---- PDF p. 4" not in text  # a page with no text


def test_a_file_of_two_papers_gives_each_page_its_own_address():
    doc = {"url": URL, "parts": [{"from_page": 5, "url": URL + "/2"}]}
    assert [units.page_url(doc, p) for p in (4, 5, 9)] == [URL, URL + "/2", URL + "/2"]
    assert units.page_url({"url": URL}, 9) == URL


def test_a_replaced_chapter_is_not_read(batch, tmp_path):
    skip = tmp_path / "skip.json"
    skip.write_text(json.dumps({TAG: {"why": "newer", "pages": [[2, 2]]}}), encoding="utf-8")
    batch.units("--skip", skip)
    text = (batch.folder / "in" / "D000-01.txt").read_text(encoding="utf-8")
    assert "---- PDF p. 3" in text and "---- PDF p. 2" not in text
    assert batch.read(DOSE) == 1  # page 2 cannot be cited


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


def test_a_cut_off_whose_sign_is_lost_on_its_page_fails(batch, capsys, monkeypatch):
    batch.units()
    lib = base.pc.Library
    whole = lib.pages
    line = dict(DOSE, statement="Halve sprocketol where the widget count is under 30.")
    for sign, code in (("\ufffd", 1), ("<", 0)):
        page = "The dose is cut at a count %s 30 of them." % sign
        monkeypatch.setattr(lib, "pages", lambda self, doc, p=page: [whole(self, doc)[0], p])
        capsys.readouterr()
        assert batch.read(line) == code
        assert ("the sign before 30 on page 2" in capsys.readouterr().out) is bool(code)


def test_a_checked_line_becomes_a_full_claim(batch):
    batch.to_review(DOSE, PLAIN)
    first = batch.rows("r1/D000-01.jsonl")[0]
    assert first["id"].startswith("whl-") and first["url"] == URL
    assert first["locator"] == "p. 2" and first["tier"] == 1 and first["standing"] == "checked"


def test_a_fact_said_twice_stays_once():
    a = "In adults short of widgets, sprocketol is started at 5 mg once daily."
    assert alike.same_fact(a, "Sprocketol is started at 5mg once daily in adults short of widgets.")
    assert alike.same_fact(a, a.replace("daily", "daily with breakfast"))


@pytest.mark.parametrize(
    "a, b",
    [
        ("Give it at a widget count ≥30.", "Give it at a widget count <30."),
        ("Stop sprocketol before surgery.", "Stop sprocketol after surgery."),
        ("Sprocketol should be given.", "Sprocketol may be given."),
        ("Use 5 mg if mild and 10 mg if severe.", "Use 10 mg if mild and 5 mg if severe."),
        ("Start sprocketol at 5 mg.", "Start sprocketol at 5 µg."),
        ("Start sprocketol at 5 mg.", "Start cogamide at 5 mg."),
        ("Rust raises the widget count.", "Rust lowers the widget count."),
        ("Sprocketol is safe in men.", "Sprocketol is safe in women."),
        ("Stop sprocketol above 5.5.", "Stop sprocketol below 5.5."),
        ("Sprocketol is started.", "Sprocketol is not started."),
        ("Offer it to adults.", "Offer it to adults only if rust is seen."),
    ],
)
def test_facts_that_differ_in_one_word_that_matters_both_stay(a, b):
    assert not alike.same_fact(a, b) and not alike.same_fact(b, a)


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
    assert len(base.load(str(batch.bank_dir / "claims" / "WID" / "WID-01a.jsonl"))) == 2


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
    fix = {"n": 1, "v": "fix", "why": "condition", "to": {"statement": fixed}, "from": 2}
    batch.votes(1, "B", fix)
    assert batch.settle(1) == 0
    assert not batch.finals()
    assert [c["statement"] for c in batch.rows("r2/D000-01.jsonl")] == [fixed]
    assert batch.file() == 1  # round 2 is open
    batch.run("sheets", "--round", 2)
    batch.votes(2, "A", {"n": 1, "v": "ok"})
    batch.votes(2, "B", {"n": 1, "v": "ok"})
    assert batch.settle(2) == 0 and batch.file() == 0
    assert [c["statement"] for c in batch.finals()] == [fixed]


def test_a_missing_fact_is_read_by_another_before_it_counts(batch):
    batch.to_review(PLAIN)
    batch.votes(1, "A", {"n": 1, "v": "ok"}, {"new": DOSE})
    assert batch.settle(1) == 0
    assert len(batch.finals()) == 1
    assert batch.rows("r2/D000-01.jsonl")[0]["kind"] == "dose"


def test_what_is_dropped_or_never_settled_is_listed_not_filed(batch):
    batch.to_review(DOSE, PLAIN)
    batch.votes(1, "A", {"n": 1, "v": "drop", "why": "unreadable"}, {"n": 2, "v": "ok"})
    batch.votes(1, "B", {"n": 1, "v": "ok"})
    assert batch.settle(1) == 0 and batch.file() == 0
    assert [x["why"] for x in batch.rows("left/D000-01.1.jsonl")] == ["unreadable"]
    assert [c["kind"] for c in batch.finals()] == ["epidemiology"]


@pytest.mark.parametrize("first", [[], [{"sheet": "0123456789ab"}]])
def test_verdicts_without_this_sheets_code_are_refused(batch, capsys, first):
    batch.to_review(PLAIN)
    batch.votes(1, "A", *first, {"n": 1, "v": "ok"}, sheet=False)
    assert "sheet" in batch.problems(1, capsys)


@pytest.mark.parametrize(
    "lines, why",
    [
        ([{"n": 1, "v": "drop", "why": "duplicate"}, {"n": 1, "v": "ok"}], "two verdicts"),
        ([{"n": 1, "v": "fix", "why": "figure", "to": {"statment": "x"}}], "and no other"),
        ([{"n": 1, "v": "fix", "why": "figure", "to": {}}], "and no other"),
        ([{"n": 1, "v": "fix", "why": "page", "to": {"page": 3}}], "changes nothing"),
        ([{"n": 1, "v": "ok"}, {"new": "text"}], "each an object"),
        ([["ok"]], "not a verdict"),
        ([{"n": 1, "v": "ok"}, {"new": dict(DOSE, page=9)}], "added fact 1"),
    ],
)
def test_a_verdict_file_with_a_fault_settles_nothing(batch, capsys, lines, why):
    batch.to_review(PLAIN)
    batch.votes(1, "A", *lines)
    assert why in batch.problems(1, capsys)
    assert not (batch.folder / "log" / "D000-01.1.jsonl").exists()


def test_both_reviewers_faults_count_and_a_relabelled_dose_keeps_two_readers(batch):
    # A calls the kind wrong, B the figure: both changes are made, both are logged, and the
    # claim still needs B although its new kind is one that signing does not gate
    batch.to_review(DOSE)
    right = "In adults short of widgets, start sprocketol with 50 mg once daily."
    batch.votes(1, "A", {"n": 1, "v": "fix", "why": "kind", "to": {"kind": "trial_result"}})
    batch.votes(1, "B", {"n": 1, "v": "fix", "why": "figure", "to": {"statement": right}})
    assert batch.settle(1) == 0
    (c,) = batch.rows("r2/D000-01.jsonl")
    assert (c["statement"], c["kind"], c["gate"]) == (right, "trial_result", True)
    assert batch.rows("log/D000-01.1.jsonl")[1]["why"] == ["figure", "kind"]
    batch.votes(2, "A", {"n": 1, "v": "ok"})
    assert batch.settle(2) == 1  # B has not read it


def test_an_amount_under_an_ungated_kind_is_read_twice():
    st = "Sprocketol was started at 5 mg once daily."
    assert base.gated({"statement": st, "kind": "trial_result", "tier": 1, "source": {}})


def test_a_unit_with_nothing_written_is_still_read_by_reviewer_a(batch, capsys):
    batch.to_review()
    assert "no verdicts of reviewer A" in batch.problems(1, capsys)
    batch.votes(1, "A", {"new": PLAIN})
    assert batch.settle(1) == 0
    assert len(batch.rows("r2/D000-01.jsonl")) == 1


def test_a_round_cut_short_before_its_log_is_settled_again(batch):
    batch.to_review(DOSE, PLAIN)
    fix = {"statement": DOSE["statement"].replace("5 mg", "6 mg")}
    batch.votes(1, "A", {"n": 1, "v": "ok"}, {"n": 2, "v": "ok"})
    batch.votes(1, "B", {"n": 1, "v": "fix", "why": "figure", "to": fix})
    assert batch.settle(1) == 0
    (batch.folder / "log" / "D000-01.1.jsonl").unlink()
    assert batch.file() == 1 and not batch.finals()
    assert batch.settle(1) == 0
    (batch.folder / "r2" / "D000-01.jsonl").unlink()
    assert batch.file() == 1  # the rewritten claim is not lost without a word


def test_a_unit_already_reviewed_is_neither_read_again_nor_cut_again(batch):
    batch.to_review(PLAIN)
    batch.votes(1, "A", {"n": 1, "v": "ok"})
    batch.settle(1)
    assert batch.read(PLAIN, DOSE) == 2
    with pytest.raises(SystemExit):
        batch.units("--words", 65)


def test_a_recommendation_row_is_no_ones_own_words(batch, monkeypatch):
    row = "Offer sprocket therapy twice a week to every adult short of widgets this winter."
    monkeypatch.setattr(units, "doc_rows", lambda *a, **k: {2: [row]})
    batch.units()
    assert batch.read(dict(DOSE, statement=row)) == 1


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


def test_a_close_pair_is_judged_before_the_document_is_filed(batch):
    near = dict(DOSE, statement="In adults short of widgets, start sprocketol at 5 mg once daily.")
    batch.to_review(DOSE, near)
    for which in "AB":
        batch.votes(1, which, {"n": 1, "v": "ok"}, {"n": 2, "v": "ok"})
    assert batch.settle(1) == 0
    assert batch.file() == 1  # the pair is not judged
    # nobody has judged it: a problem, never finished (#822)
    assert batch.run("twins", "--bank", batch.bank_dir) == 1
    text = (batch.folder / "sheets" / "D000.T.txt").read_text(encoding="utf-8")
    code = text.split("sheet ")[1].split()[0]
    batch.write("rev/D000.T.jsonl", [{"sheet": code}, {"p": 1, "v": "same", "keep": "c"}])
    assert batch.run("twins", "--bank", batch.bank_dir) == 1 and batch.file() == 1
    batch.write("rev/D000.T.jsonl", [{"sheet": code}, {"p": 1, "v": "same", "keep": "b"}])
    assert batch.run("twins", "--bank", batch.bank_dir) == 0 and batch.file() == 0
    (kept,) = base.load(str(batch.bank_dir / "claims" / "WID" / "WID-01a.jsonl"))
    assert kept["statement"] == batch.finals()[1]["statement"]


def test_a_rewrite_that_landed_on_another_claims_line_is_caught(batch, capsys):
    batch.units()
    assert batch.read(DOSE, dict(DOSE, point="WID-01a", page=3)) == 1
    assert "wrong line" in capsys.readouterr().out


def test_with_useful_first_the_rest_waits_until_it_is_sorted(batch, capsys):
    batch.to_review(DOSE, dict(PLAIN, kind="epidemiology"))
    batch.votes(1, "A", {"n": 1, "v": "ok"}, {"n": 2, "v": "ok"})
    batch.votes(1, "B", {"n": 1, "v": "ok"})
    assert batch.settle(1) == 0 and batch.run("sort") == 0
    rest = [c["id"] for c in batch.finals() if c["kind"] == "epidemiology"]
    text = (batch.folder / "sorting" / "D000.txt").read_text(encoding="utf-8")
    assert rest[0] in text and "5 mg" not in text
    first = ("file", "--useful-first", "--bank", batch.bank_dir, "--date", "2031-02-01")
    assert batch.run(*first) == 1 and "not sorted" in capsys.readouterr().out
    batch.write("rev/D000.S.jsonl", [{"id": rest[0], "v": "perhaps"}])
    assert batch.run(*first) == 1 and "bank or hold" in capsys.readouterr().out
    batch.write("rev/D000.S.jsonl", [{"id": rest[0], "v": "hold"}])
    assert batch.run(*first) == 0
    bank = base.load(str(batch.bank_dir / "claims" / "WID" / "WID-01a.jsonl"))
    assert [c["kind"] for c in bank] == ["dose"]
    assert [c["id"] for c in batch.rows("filed/D000.held.jsonl")] == rest
    batch.write("rev/D000.S.jsonl", [{"id": rest[0], "v": "bank"}])
    assert batch.run(*first) == 0
    assert not batch.rows("filed/D000.held.jsonl")


def test_every_claim_of_another_kind_needs_an_answer():
    rows = [dict(PLAIN, id="x1", kind="mechanism"), dict(DOSE, id="x2")]
    assert [c["id"] for c in sorting.to_sort(rows)] == ["x1"]
    assert sorting.sorted_out("/nowhere", rows)[1] == ["not sorted"]
    assert sorting.sorted_out("/nowhere", rows[1:]) == (set(), [])


def test_an_audits_correction_is_applied_as_the_claim_is_written(batch):
    batch.to_review(DOSE, PLAIN)
    batch.votes(1, "A", {"n": 1, "v": "ok"}, {"n": 2, "v": "ok"})
    batch.votes(1, "B", {"n": 1, "v": "ok"})
    assert batch.settle(1) == 0
    dose, plain = batch.finals()
    better = "In adults short of widgets, start sprocketol with 5 mg once daily, taken with food."
    batch.write(
        "amend.jsonl",
        [
            {"id": dose["id"], "to": {"statement": better}},
            {"id": plain["id"], "drop": True},
            {"doc": "D000", "new": dict(plain, id="whl-0123456789abcdef")},
        ],
    )
    assert batch.file() == 0
    bank = base.load(str(batch.bank_dir / "claims" / "WID" / "WID-01a.jsonl"))
    assert sorted(c["statement"] for c in bank) == sorted([better, plain["statement"]])
    assert plain["id"] not in [c["id"] for c in bank]
