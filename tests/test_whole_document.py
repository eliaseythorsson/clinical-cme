# SPDX-License-Identifier: MIT
"""Each part of a guideline is read with its whole document at hand (#825): what other pages
recommend and warn of, the claims that exist of it, a search over every page, and a second round
that knows them. Through the real commands on invented material; drug names are real ones only where
the script has to know them."""

import json
import os

import pytest

from conftest import load_script
from test_evidence import ei
from test_passage_claims import make_library
from test_whole_claims import DOSE, TAG, URL, blueprint
from whole_pass import base, context, doctext, fixes, jobs, readings, review, state

wc = load_script("whole_claims")
pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")


def filler(n):
    """Text of page n on nothing in particular, like no other page's."""
    start = ["alder", "birch", "cedar", "dogwood", "elder"][n - 1]
    return " ".join(
        "The %s bench %d was varnished by hand that week." % (start, k) for k in range(6)
    )


CITED = "Smith A et al. On widgets. J Widg 2029;12:33-9. Jones B et al. Rust 2028;4:1-7. "
PAGES = [
    "Executive summary. Give ramipril 5 mg daily to oil the lever. " + filler(1),
    "Ramipril is started at 5 mg daily when the lever is dry. " + filler(2),
    "Cog wear is common. The cogs are counted yearly by the clerk. " + filler(3),
    "Special groups. Ramipril is contraindicated in brass levers. We recommend that the clerk"
    " counts the cogs in autumn. " + filler(4),
    CITED * 12,
]
RAMIPRIL = dict(DOSE, statement="Oil a dry lever with ramipril, at first 5 mg once daily.")
COGS = dict(DOSE, statement="Counting the cogs finds the worn ones.", page=3, kind="recommendation")
WHOLE = "Oil a dry lever, unless of brass, with ramipril, at first 5 mg once daily."


class Doc:
    """One made-up document in a run, a page to each part."""

    def __init__(self, tmp_path):
        self.run, self.folder = tmp_path, tmp_path / "work"
        index = make_library(tmp_path, [(TAG, 2031, PAGES, {})], []) + "/_index"
        (tmp_path / "bank" / "claims" / "WID").mkdir(parents=True)
        source = {"title": TAG, "body": "WS", "year": 2031, "url": URL}
        self.write("sources.json", json.dumps({TAG: source}))
        settings = {"index": index, "bank": "bank", "sources": "sources.json"}
        settings["blueprint"] = os.path.basename(blueprint(tmp_path))
        self.write("run.json", json.dumps(settings))
        self.write("BATCHES", "work\n")

    def write(self, name, text):
        path = self.run / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def lines(self, name, rows):
        self.write("work/" + name, "".join(json.dumps(r) + "\n" for r in rows))

    def __call__(self, cmd, *more):
        return wc.main([cmd, str(self.folder)] + [str(m) for m in more])

    def units(self):
        return self("units", "--sources", self.run / "sources.json", "--words", 60)

    def text(self, n):
        return (self.folder / "in" / ("D000-%02d.txt" % n)).read_text(encoding="utf-8")

    def meta(self):
        return base.read_json(str(self.folder / "meta.json"), {})

    def rows(self, name):
        return base.load(str(self.folder / name))

    def read(self, **by_part):
        """Every part read: {"p2": [lines]}, nothing in the others."""
        for n in range(1, len(PAGES) + 1):
            self.lines("out/D000-%02d.jsonl" % n, by_part.get("p%d" % n, []))
            assert self("check", "D000-%02d" % n) == 0

    def advance(self):
        return wc.main(["advance", str(self.run), "--once"])

    def votes(self, part, n, which, *rows):
        unit = "D000-%02d" % part
        code = base.digest(self.rows("r%d/%s.jsonl" % (n, unit)))
        self.lines("rev/%s.%d.%s.jsonl" % (unit, n, which), [{"sheet": code}] + list(rows))

    def verdicts(self, part, n=1, which="A"):
        return self("verdicts", "--round", n, "--reviewer", which, "D000-%02d" % part)


@pytest.fixture
def doc(tmp_path):
    d = Doc(tmp_path)
    assert d.units() == 0
    assert len(d.meta()["units"]) == len(PAGES)
    return d


def section(text, head):
    return text.split(head)[1].split("\n\n")[0] if head in text else ""


# ---------------------------------------------------------------- what a part comes with


def test_a_condition_on_another_page_stands_in_the_part_that_needs_it(doc):
    rest = section(doc.text(2), context.REST)
    assert "- p. 4 [contraindicated] Ramipril is contraindicated in brass levers." in rest
    assert "PDF p. 4" not in doc.text(2)
    rest = section(doc.text(3), context.REST)  # a recommendation, by two words few pages have
    assert "p. 4 [recommendation] We recommend that the clerk counts the cogs in autumn." in rest
    assert "Smith" not in doc.text(2)


def test_the_page_itself_is_never_among_the_rest(doc):
    assert "- p. 4" not in section(doc.text(4), context.REST)


def test_what_does_not_fit_is_counted_with_its_pages(doc, monkeypatch):
    monkeypatch.setattr(context, "ROOM", 3)
    monkeypatch.setattr(context, "WARNED", 3)
    doc.units()
    rest = section(doc.text(2), context.REST)
    assert "brass" not in rest and "drug of this unit: ramipril p. 4. Search" in rest
    rest = section(doc.text(3), context.REST)
    assert "autumn" not in rest and "- 1 more, on p. 4: `search` finds them" in rest


def test_a_summary_is_marked_and_a_claim_from_it_noted(doc, capsys):
    assert "- p. 1: an abstract, summary or key points" in section(doc.text(1), context.REPEATS)
    assert context.REPEATS not in doc.text(2)
    doc.lines("out/D000-01.jsonl", [dict(RAMIPRIL, page=1)])
    capsys.readouterr()
    assert doc("check", "D000-01") == 0
    assert "note: p. 1 is a summary or repeats other pages" in capsys.readouterr().out


def test_of_two_pages_that_say_the_same_the_later_is_the_full_text():
    same = " ".join("Rule %d says that part %d of the lever is oiled by hand." % (n, n)
                    for n in range(9))  # fmt: skip
    other = " ".join("Note %d tells how cog %d was once made of plain wood." % (n, n)
                     for n in range(9))  # fmt: skip
    assert context.repeated([same, other, same]) == {1: [3]}
    assert context.repeated([same, other, "Key messages. " + same]) == {3: [1]}


def test_claims_of_the_whole_document_are_listed_from_the_bank_and_the_run(doc):
    old = {"id": "old-1", "point": "WID-01a", "kind": "recommendation", "standing": "checked"}
    old.update(statement="Ramipril is not for brass levers.", locator="p. 4", url=URL, tier=1)
    old["source"] = {"title": TAG, "body": "WS", "year": 2031}
    doc.write("bank/claims/WID/WID-01a.jsonl", json.dumps(old) + "\n")
    done = dict(old, id="whl-1", statement="Ramipril in brass levers cracks the cogs.")
    doc.write("other/meta.json", json.dumps({"docs": {"D000": {"tag": TAG, "units": ["D000-09"]}},
              "units": {"D000-09": {"doc": "D000", "code": "x"}}}))  # fmt: skip
    doc.write("other/log/D000-09.1.jsonl", '{"unit": "x"}\n{"id": "whl-1", "what": "ok"}\n')
    doc.write("other/final/D000-09.1.jsonl", json.dumps(done) + "\n")
    doc.write("BATCHES", "work\nother\n")
    doc.units()
    there = section(doc.text(2), context.ELSEWHERE)
    assert old["statement"] in there and done["statement"] in there
    assert "- none" in section(doc.text(2), context.HELD)
    assert old["statement"] in section(doc.text(4), context.HELD)  # its own page


def test_a_part_already_read_keeps_its_text_when_only_the_rest_changed(doc):
    doc.lines("out/D000-02.jsonl", [RAMIPRIL])
    assert doc("check", "D000-02") == 0
    was, code = doc.text(2), doc.meta()["units"]["D000-02"]["code"]
    old = {"id": "old-1", "point": "WID-01a", "kind": "recommendation", "standing": "checked",
           "statement": "Ramipril is not for brass levers.", "locator": "p. 4", "url": URL,
           "tier": 1, "source": {"title": TAG, "body": "WS", "year": 2031}}  # fmt: skip
    doc.write("bank/claims/WID/WID-01a.jsonl", json.dumps(old) + "\n")
    assert doc.units() == 0
    assert doc.text(2) == was and doc.meta()["units"]["D000-02"]["code"] == code
    assert "brass levers" in section(doc.text(1), context.ELSEWHERE)
    doc.write("notices.jsonl", json.dumps({"doc": "D000", "page": 2, "text": "x"}) + "\n")
    with pytest.raises(SystemExit):  # its own page has another notice
        doc.units()


def test_the_added_words_are_measured(doc, capsys):
    unit = doc.meta()["units"]["D000-02"]
    assert 0 < unit["context_words"] < len(doc.text(2).split())
    capsys.readouterr()
    doc("report")
    each = json.loads(capsys.readouterr().out)["words_a_part"]
    assert each["own"] > 0 and each["added_tokens"] >= each["added"] > 0


def test_a_line_that_says_the_opposite_is_never_left_out_as_said_already():
    has = frozenset({"ramipril", "recommended", "lever"})
    rows = [(2, 1, "for", has, "recommendation"), (1, 2, "against", has, "not recommended")]
    rows += [(1, 3, "again", has, "recommendation")]
    lines, left, twice = context.choose(rows, 10)
    assert (lines, left, twice) == ([(1, "for"), (2, "against")], [], {3: 1})
    dose = "we recommend ramipril at %s mg once daily for a dry lever of the older kind"
    rows = [(2, n, "x", tuple((dose % n).split()), "recommendation") for n in (5, 10)]
    assert len(context.choose(rows, 10)[0]) == 2  # another figure is no repeat


def rest_of(first, *others, **sizes):
    """What a part on `first` is told of the other pages."""
    pages = [t + " " + filler(n) for n, t in enumerate((first,) + others, 1)]
    return context.whole_document(context.Document("D000", TAG, pages, {}, [], []), [1])


NO = "Ramipril is contraindicated in patients with %s."


@pytest.mark.parametrize(
    "one, other",
    [
        ("severe hepatic failure and in pregnancy", "severe renal failure"),
        ("severe renal failure", "renal failure"),  # the wider one is another warning
        ("an eGFR below 15 mL/min", "an eGFR below 30 mL/min"),
        ("a pressure below 90 and a pulse above 50", "a pressure above 90 and a pulse below 50"),
    ],
)
def test_two_warnings_are_one_only_when_they_say_the_same_condition(one, other):
    text = "\n".join(rest_of("Ramipril is started at 5 mg.", NO % one, NO % other))
    assert NO % one in text and NO % other in text


def test_a_warning_said_twice_is_printed_once_with_both_pages():
    lines = rest_of("Ramipril is started at 5 mg.", NO % "renal failure", NO % "renal failure")
    assert [x for x in lines if "renal" in x] == [
        "- p. 2 [contraindicated] %s (also p. 3)" % (NO % "renal failure")
    ]


ADVICE = "We recommend ramipril at 5 mg daily for every lever of the %s kind."


def test_what_contraindicates_a_drug_of_the_part_has_room_of_its_own(monkeypatch):
    advice = " ".join(
        "We recommend ramipril %s." % x
        for x in (
            "each morning before breakfast at home",
            "whenever cogs creak loudly in winter",
            "after every heavy storm that floods",
            "while clerks count spare parts slowly",
        )
    )
    late = "Many who mind levers at home and in the shop must know that " + (NO % "angioedema")
    monkeypatch.setattr(context, "ROOM", 26)  # two of the four
    lines = rest_of("Ramipril is started at 5 mg. Ramipril is good.", advice, late)
    assert late in lines[1] and sum("[recommendation]" in x for x in lines) == 2
    assert "- 2 more, on p. 2" in lines[-1]
    # of a class it belongs to as well, and of a drug that is gone
    for text in (
        "ACE inhibitors are contraindicated in angioedema.",
        "Ramipril was withdrawn.",
    ):
        assert text in rest_of("Ramipril is started at 5 mg. Ramipril is good.", advice, text)[1]
    # another drug's is ranked with the rest
    other = "Metformin is contraindicated in renal failure."
    monkeypatch.setattr(context, "ROOM", 0)
    lines = rest_of("Renal failure of widgets is common.", other, "")
    assert "- 1 more, on p. 2" in lines[-1] and "NOT PRINTED" not in "".join(lines)


def test_a_warning_that_does_not_fit_is_named_with_its_drug_and_page(monkeypatch):
    texts = [NO % x for x in ("renal failure", "angioedema", "pregnancy")]
    monkeypatch.setattr(context, "WARNED", 12)
    monkeypatch.setattr(context, "ROOM", 12)  # one in each
    lines = rest_of("Ramipril is started at 5 mg.", *texts)
    shown = [n for n, t in enumerate(texts, 2) if any(t in x for x in lines)]
    (gone,) = {2, 3, 4} - set(shown)
    assert "NOT PRINTED" in lines[-1] and "unit: ramipril p. %d. Search" % gone in lines[-1]


def test_a_long_warning_is_cut_round_its_word():
    long = "In those with %s of the lever ramipril is contraindicated, and %s." % (
        " and ".join("fault%d" % n for n in range(80)),
        " or ".join("rust%d" % n for n in range(80)),
    )
    (line,) = [x for x in rest_of("Ramipril is started at 5 mg.", long) if "fault" in x]
    assert "ramipril is contraindicated, and rust0" in line and "] ... " in line
    assert line.endswith(" ...") and len(line.split()) < context.SHOWN_WARNING + 10
    far = "Ramipril, %s, is contraindicated." % " ".join("fault%d" % n for n in range(150))
    (line,) = [x for x in rest_of("Ramipril is started at 5 mg.", far) if "fault" in x]
    assert line.startswith("- p. 2 (ramipril) [contraindicated] ... ")
    assert context.short(" ".join("w%d" % n for n in range(80))).startswith("w0 ")


def test_a_list_after_a_colon_belongs_to_its_warning():
    text = "Ramipril is contraindicated in: \u2022 pregnancy \u2022 angioedema."
    lines = rest_of("Ramipril is started at 5 mg.", text)
    assert (
        "- p. 2 [contraindicated] Ramipril is contraindicated in: pregnancy; angioedema." in lines
    )


def test_a_warning_goes_before_advice_and_a_summary_after_the_full_text():
    lines = rest_of(
        "Ramipril is started at 5 mg.",
        "We recommend ramipril for the dry lever.",
        "We never give ramipril for the wet lever.",
        "We recommend ramipril for the old lever.",
    )
    assert "[not recommended]" in lines[1]
    pages = ["Ramipril is started at 5 mg.", "Key messages. " + ADVICE % "dry"]
    pages.append("We recommend ramipril at 9 mg weekly in every season for cogs.")
    lines = rest_of(*pages)
    assert "p. 3 [rec" in lines[1] and "p. 2 (summary) [rec" in lines[2]


# ---------------------------------------------------------------- the search


def test_every_page_and_claim_can_be_searched(doc, capsys):
    doc.write("pics/D000/p3.v.md", "| ramipril | brass: 0 mg |\n")
    capsys.readouterr()
    assert doc("search", "D000-02", "ramipril", "brass") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "2 places, p. 3, 4"
    assert out[1].startswith("p. 3 [table]") and "contraindicated" in out[2]
    assert doc("search", "D000-02", "ACE", "inhibitors", "brass") == 0  # its class
    assert "contraindicated" in capsys.readouterr().out
    doc("search", "D000-02", "ramipril", "dry", "zebra")
    assert "none holds all the words" in capsys.readouterr().out
    doc("search", "D000-02", "zebra")
    assert capsys.readouterr().out == "0 places, p. none\n"


def test_not_in_source_needs_a_search_and_says_where_to_look(doc, capsys):
    doc.read(p2=[dict(RAMIPRIL, statement=WHOLE)])
    doc.advance()
    drop = {"n": 1, "v": "drop", "why": "not_in_source"}
    doc.votes(2, 1, "A", drop)
    capsys.readouterr()
    assert doc.verdicts(2) == 1
    assert "holds for the whole document" in capsys.readouterr().out
    doc.votes(2, 1, "A", dict(drop, searched="ramipril brass"))
    assert doc.verdicts(2) == 1  # said, not done
    doc("search", "D000-02", "the")  # nor by a word that says nothing of the claim
    doc.votes(2, 1, "A", dict(drop, searched="the"))
    assert doc.verdicts(2) == 1
    doc.votes(2, 1, "A", dict(drop, searched="ramipril brass"))
    doc("search", "D000-02", "ramipril")  # its drug is enough, though many pages name it
    doc.votes(2, 1, "A", dict(drop, searched="ramipril"))
    assert doc.verdicts(2) == 0
    doc.votes(2, 1, "A", dict(drop, searched="ramipril brass"))
    doc("search", "D000-02", "Ramipril", "brass")
    assert doc.verdicts(2) == 0


def test_a_condition_names_its_page_in_any_part(doc, capsys):
    doc.read(p2=[RAMIPRIL])
    doc.advance()
    fix = {"n": 1, "v": "fix", "why": "condition", "to": {"statement": WHOLE}}
    for given in ({}, {"from": 99}, {"from": "4"}):
        doc.votes(2, 1, "A", dict(fix, **given))
        assert doc.verdicts(2) == 1
    assert '"from": 31' in capsys.readouterr().out
    doc.votes(2, 1, "A", dict(fix, why="population"))
    assert doc.verdicts(2) == 1
    doc.votes(2, 1, "A", dict(fix, **{"from": 4}))
    assert doc.verdicts(2) == 0
    assert "not on the page named" not in capsys.readouterr().out
    doc.votes(2, 1, "A", dict(fix, **{"from": 5}))
    assert doc.verdicts(2) == 0
    assert "note 1: not on the page named: " in capsys.readouterr().out


def test_batches_made_before_keep_their_rules(doc):
    doc.read(p2=[RAMIPRIL])
    doc.advance()
    meta = doc.meta()
    del meta["rules"]
    doc.write("work/meta.json", json.dumps(meta))
    fix = {"n": 1, "v": "fix", "why": "condition", "to": {"statement": WHOLE}}
    doc.votes(2, 1, "A", fix)
    assert doc.verdicts(2) == 0


def test_an_older_batch_cut_again_takes_the_new_rules_only_while_nobody_has_read_it(doc):
    def old():
        meta = doc.meta()
        del meta["rules"]
        doc.write("work/meta.json", json.dumps(meta))

    old()
    doc.units()
    assert doc.meta()["rules"] == base.RULES
    doc.lines("out/D000-02.jsonl", [RAMIPRIL])
    assert doc("check", "D000-02") == 0
    old()
    doc.units()
    assert "rules" not in doc.meta()


# ---------------------------------------------------------------- the second round


def first_round(doc, fixed=WHOLE):
    """Page 2's dose rewritten; pages 1 and 4 hold nothing; page 3 has a claim of its own."""
    doc.read(p2=[RAMIPRIL], p3=[COGS])
    doc.advance()
    fix = {"n": 1, "v": "fix", "why": "condition", "from": 4, "to": {"statement": fixed}}
    for which in "AB":
        doc.votes(2, 1, which, fix)
    for part in (1, 4):
        doc.votes(part, 1, "A")


def test_round_two_waits_for_the_whole_document_and_shows_close_claims(doc):
    first_round(doc)
    doc.advance()
    assert len(doc.rows("r2/D000-02.jsonl")) == 1
    assert not (doc.folder / "sheets" / "D000-02.2.A.txt").exists()  # page 3 is still open
    meta = doc.meta()
    assert ("wait", "D000-02") in jobs.open_jobs(str(doc.folder), meta)
    twin = dict(COGS, statement="A brass lever is never oiled with ramipril 5 mg, dry or not.")
    doc.votes(3, 1, "A", {"n": 1, "v": "ok"}, {"new": twin})
    doc.advance()
    sheet = (doc.folder / "sheets" / "D000-02.2.A.txt").read_text(encoding="utf-8")
    assert "CLOSE TO IT (p. 3, a claim): " + twin["statement"] in sheet
    assert COGS["statement"] not in sheet


def test_round_two_waits_only_for_the_parts_in_hand(doc):
    first_round(doc)
    doc.write("LIMIT.json", json.dumps([["work", "D000-02"]]))
    doc.advance()
    assert (doc.folder / "sheets" / "D000-02.2.A.txt").exists()


def test_what_a_finished_claim_says_in_the_same_words_is_not_judged_again(doc, capsys, monkeypatch):
    doc.read(p2=[RAMIPRIL], p3=[COGS])
    doc.advance()
    for which in "AB":
        doc.votes(2, 1, which, {"n": 1, "v": "ok"})
    again = dict(RAMIPRIL, statement=RAMIPRIL["statement"].replace("Oil a", "Oil the"), page=3)
    doc.votes(3, 1, "A", {"n": 1, "v": "ok"}, {"new": again})
    for part in (1, 4):
        doc.votes(part, 1, "A")
    doc.advance()
    assert doc.rows("r2/D000-03.jsonl") == []
    (gone,) = doc.rows("dups/D000-03.2.jsonl")
    assert gone["for"] == state.finals(str(doc.folder), "D000-02")[0]["id"]
    assert jobs.all_settled(str(doc.folder), doc.meta())
    # and is not lost with the one it was set aside for
    drop = {"batch": "work", "unit": "D000-02", "id": gone["for"], "drop": True}
    drop.update(old=RAMIPRIL["statement"], by="w1", compared="w2")
    monkeypatch.setattr(fixes, "clone_for", lambda run, bank: str(bank))
    doc.write("fixes/a.jsonl", json.dumps(drop) + "\n")
    capsys.readouterr()
    doc("fixes", "--bank", doc.run / "bank")
    assert "TWIN GONE %s" % gone["for"] in capsys.readouterr().out


@pytest.mark.parametrize("first, second", [("", " in the hot shop"), (" in the hot shop", "")])
def test_a_wider_or_narrower_claim_is_judged_beside_the_finished_one(doc, first, second):
    # "in renal failure" is no repeat of "in renal failure with a raised potassium"
    says = RAMIPRIL["statement"][:-1]
    doc.read(p2=[dict(RAMIPRIL, statement=says + first + ".")], p3=[COGS])
    doc.advance()
    for which in "AB":
        doc.votes(2, 1, which, {"n": 1, "v": "ok"})
    again = dict(RAMIPRIL, statement=says + second + ".", page=3)
    doc.votes(3, 1, "A", {"n": 1, "v": "ok"}, {"new": again})
    for part in (1, 4):
        doc.votes(part, 1, "A")
    doc.advance()
    assert [c["statement"] for c in doc.rows("r2/D000-03.jsonl")] == [again["statement"]]
    assert "CLOSE TO IT" in (doc.folder / "sheets" / "D000-03.2.A.txt").read_text(encoding="utf-8")


def test_a_claim_may_be_cut_to_its_new_half(doc):
    doc.read(p2=[RAMIPRIL])
    doc.advance()
    half = {"n": 1, "v": "fix", "why": "duplicate", "to": {"statement": "Levers are oiled dry."}}
    doc.votes(2, 1, "A", half)
    assert doc.verdicts(2) == 0


# ---------------------------------------------------------------- references


def test_a_part_of_references_closes_without_reviewers(doc):
    assert [u for u, x in doc.meta()["units"].items() if x.get("references")] == ["D000-05"]
    doc.read(p2=[RAMIPRIL])
    doc.advance()
    assert doc.rows("log/D000-05.1.jsonl")[0]["closed"] == "references"
    assert not doc.rows("log/D000-04.1.jsonl")  # a page of text with no claim is still read
    assert not (doc.folder / "sheets" / "D000-05.1.A.txt").exists()
    assert (doc.folder / "sheets" / "D000-04.1.A.txt").exists()


def test_a_claim_written_from_a_part_of_references_is_reviewed(doc):
    line = dict(COGS, statement="A trial of the year 2029 counted the widgets.", page=5)
    doc.read(p5=[line])
    doc.advance()
    assert not doc.rows("log/D000-05.1.jsonl")
    assert (doc.folder / "sheets" / "D000-05.1.A.txt").exists()


def test_references_with_one_page_of_text_are_no_references():
    assert doctext.only_references([CITED * 5, ""])
    assert not doctext.only_references([CITED * 5, "Give it daily. " * 20])
    assert not doctext.only_references(["", "One line."])


# ---------------------------------------------------------------- what the trial of #833 showed


def test_a_drug_belongs_to_the_class_that_a_page_names():
    class_page = "An ACE inhibitor may oil the lever; so may an antibiotic. " + filler(1)
    warned = "Ramipril is contraindicated in brass levers. Amoxicillin is contraindicated in rust."
    d = context.Document("D000", TAG, [class_page, warned + " " + filler(2)], {}, [], [])
    assert "ramipril" in d.drugs([1])
    assert "amoxicillin" not in d.drugs([1])  # a wide class is no near relation
    assert "ramipril" not in context.Document(
        "D000", TAG, [filler(1), warned + " " + filler(2)], {}, [], []
    ).drugs([1])


def test_a_third_round_never_shows_a_claim_its_own_old_wording(doc):
    first_round(doc)
    doc.votes(3, 1, "A", {"n": 1, "v": "ok"})
    doc.advance()
    assert "CLOSE TO IT" not in (doc.folder / "sheets/D000-02.2.A.txt").read_text(encoding="utf-8")
    newer = WHOLE.replace("at first 5 mg", "at first 5 mg by mouth")
    fix = {"n": 1, "v": "fix", "why": "unclear", "to": {"statement": newer}}
    for which in "AB":
        doc.votes(2, 2, which, fix)
    doc.advance()
    for which in "AB":
        sheet = (doc.folder / ("sheets/D000-02.3.%s.txt" % which)).read_text(encoding="utf-8")
        assert newer in sheet and WHOLE not in sheet and "CLOSE TO IT" not in sheet


def test_a_third_round_shows_what_another_part_still_has_to_judge(doc):
    first_round(doc)
    twin = dict(COGS, statement="A brass lever is never oiled with ramipril 5 mg, dry or not.")
    doc.votes(3, 1, "A", {"n": 1, "v": "ok"}, {"new": twin})
    doc.advance()
    newer = WHOLE.replace("at first 5 mg", "at first 5 mg by mouth")
    fix = {"n": 1, "v": "fix", "why": "unclear", "to": {"statement": newer}}
    for which in "AB":
        doc.votes(2, 2, which, fix)
    doc.advance()
    sheet = (doc.folder / "sheets/D000-02.3.A.txt").read_text(encoding="utf-8")
    assert "CLOSE TO IT (p. 3, a claim): " + twin["statement"] in sheet


def test_a_numbered_claim_is_not_listed_as_said_elsewhere(doc):
    again = dict(
        RAMIPRIL, statement="Oil a dry lever with ramipril, at first 5 mg once daily, too."
    )
    doc.read(p2=[RAMIPRIL])
    doc.advance()
    sheet = review.sheet(doc.rows("r1/D000-02.jsonl"), "A", "D000-02", 1, [RAMIPRIL["statement"]])
    assert "SAID ELSEWHERE" not in sheet
    also = [RAMIPRIL["statement"], again["statement"], again["statement"]]
    sheet = review.sheet(doc.rows("r1/D000-02.jsonl"), "A", "D000-02", 1, also)
    assert sheet.count(again["statement"]) == 1 and sheet.count(RAMIPRIL["statement"]) == 1


def short(doc):
    settings = base.read_json(str(doc.run / "run.json"), {})
    doc.write("run.json", json.dumps(dict(settings, short_rounds=True)))


def test_a_short_round_holds_the_cited_page_and_the_edges_of_its_neighbours(doc, monkeypatch):
    monkeypatch.setattr(review, "EDGE", 5)
    short(doc)
    first_round(doc)
    doc.votes(3, 1, "A", {"n": 1, "v": "ok"})
    doc.advance()
    first = (doc.folder / "sheets/D000-02.1.A.txt").read_text(encoding="utf-8")
    assert review.SHEET_PAGES not in first  # the first round reads the whole part
    sheet = (doc.folder / "sheets/D000-02.2.B.txt").read_text(encoding="utf-8")
    held = sheet.split(review.SHEET_PAGES)[1]
    assert PAGES[1].strip() in held
    assert "---- PDF p. 1, its end\n... " + " ".join(PAGES[0].split()[-5:]) in held
    assert "---- PDF p. 3, its beginning\nCog wear is common. The ..." in held
    assert "p. 4" not in held and "SUB-TOPICS" not in held
    meta, folder = doc.meta(), str(doc.folder)
    assert jobs.weight(folder, meta, "B2", "D000-02") == len(sheet.split())
    told = jobs.assignment("B2", folder, ["D000-02"])
    assert "READ: the sheets alone" in told and "SEARCH: " in told
    assert "READ: " not in jobs.assignment("B1", folder, ["D000-02"])


def test_short_rounds_switched_on_in_a_run_under_way(doc):
    """A sheet printed before the switch holds no page: until it is printed again its reviewer is
    told to read the whole part, and one already judged stays as it was."""
    first_round(doc)
    doc.votes(3, 1, "A", {"n": 1, "v": "ok"})
    doc.advance()
    folder = str(doc.folder)
    a, b = [doc.folder / ("sheets/D000-02.2.%s.txt" % which) for which in "AB"]
    old = jobs.weight(folder, doc.meta(), "B2", "D000-02")
    short(doc)
    assert "READ: " not in jobs.assignment("B2", folder, ["D000-02"])
    assert jobs.weight(folder, doc.meta(), "B2", "D000-02") == old
    doc.advance()
    for which, path in zip("AB", (a, b)):
        assert review.SHEET_PAGES in path.read_text(encoding="utf-8")
        assert "READ: the sheets alone;" in jobs.assignment(which + "2", folder, ["D000-02"])
    # of two parts, one with its pages: the other is still read whole
    told = jobs.assignment("B2", folder, ["D000-02", "D000-03"])
    assert "READ: the sheets alone of D000-02;" in told


def test_a_round_judged_before_the_switch_is_settled_as_it_stands(doc):
    first_round(doc)
    doc.votes(3, 1, "A", {"n": 1, "v": "ok"})
    doc.advance()
    path = doc.folder / "sheets/D000-02.2.A.txt"
    before = path.read_text(encoding="utf-8")
    for which in "AB":
        doc.votes(2, 2, which, {"n": 1, "v": "ok"})
    short(doc)
    doc.advance()
    assert path.read_text(encoding="utf-8") == before
    assert doc.rows("log/D000-02.2.jsonl")


def test_rounds_are_as_they_were_unless_the_run_asks_for_short_ones(doc):
    first_round(doc)
    doc.votes(3, 1, "A", {"n": 1, "v": "ok"})
    doc.advance()
    sheet = (doc.folder / "sheets/D000-02.2.A.txt").read_text(encoding="utf-8")
    assert review.SHEET_PAGES not in sheet
    assert "READ: " not in jobs.assignment("A2", str(doc.folder), ["D000-02"])


def test_a_run_may_ask_for_fewer_words_of_the_rest(doc):
    advice = "We recommend that the clerk counts the cogs in autumn."
    assert advice in section(doc.text(3), context.REST)
    settings = base.read_json(str(doc.run / "run.json"), {})
    doc.write("run.json", json.dumps(dict(settings, rest_words=0)))
    assert doc.units() == 0
    rest = section(doc.text(3), context.REST)
    assert advice not in rest and "more, on p. 4" in rest
    # what contraindicates a drug of the part has room of its own
    assert "contraindicated in brass levers" in section(doc.text(2), context.REST)


def test_a_notice_on_a_page_stays_on_the_short_sheet():
    lines = review.with_pages({2: "Oil it."}, ["- p. 2: a sign may be lost"], [{"locator": "p. 2"}])
    assert lines[-2:] == [context.NOTICES, "- p. 2: a sign may be lost"]


def test_an_assignment_says_how_to_search_and_counts_what_came_with_a_part(doc):
    told = jobs.assignment("A1", str(doc.folder), ["D000-02"])
    assert "SEARCH: " in told and "search %s <UNIT> WORDS" % os.path.abspath(doc.folder) in told
    assert "SEARCH: " not in jobs.assignment("T", str(doc.folder), ["D000"])
    meta = doc.meta()
    x = meta["units"]["D000-02"]
    assert x["context_words"] > 0
    assert jobs.weight(str(doc.folder), meta, "A1", "D000-02") == x["words"] + x["context_words"]


def test_a_settled_round_and_a_job_long_gone_hold_no_worker_up(doc):
    first_round(doc)
    doc.advance()
    assert doc.rows("log/D000-02.1.jsonl") and not doc.rows("log/D000-03.1.jsonl")
    for part in (2, 3):  # a fix that names no page: the check refuses it
        fix = {"n": 1, "v": "fix", "why": "condition", "to": {"statement": WHOLE}}
        doc.votes(part, 1, "A", fix)
    given = {"A1 D000-0%d" % part: {"w": "w1", "t": 1000} for part in (2, 3)}
    doc.write("work/assigned.json", json.dumps(given))
    run = str(doc.run)
    assert jobs.not_right(run, "w1", 1000 + jobs.STALE - 1) == ["work/D000-03"]
    assert jobs.not_right(run, "w1", 1000 + jobs.STALE) == []


def test_an_audit_names_the_part_a_correction_moved_a_claim_to(doc):
    first_round(doc)
    doc.votes(3, 1, "A", {"n": 1, "v": "ok"})
    doc.advance()
    for which in "AB":
        doc.votes(2, 2, which, {"n": 1, "v": "ok"})
    doc.advance()
    folder = str(doc.folder)
    (moved,) = state.finals(folder, "D000-02")
    doc.lines("amend.jsonl", [{"id": moved["id"], "to": {"locator": "p. 3"}}])
    drawn = {c["id"]: unit for _, unit, c in readings.audit_sample(str(doc.run), ["work"], 9, 1)}
    assert len(drawn) == 2 and drawn[moved["id"]] == "D000-03"
