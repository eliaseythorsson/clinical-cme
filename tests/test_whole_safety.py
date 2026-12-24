# SPDX-License-Identifier: MIT
"""The reading for warnings, one drug at a time (#827; `whole_pass/safety.py`, `subjects.py`): no
claim on a drug is left without its guideline's warning unseen, no warning is taken that its page
does not print, and no condition goes to make room. On invented material: the drugs' names are
made up, with the endings that real ones have."""

import json

import pytest

from test_evidence import ei
from test_passage_claims import filler, make_library
from test_whole_claims import TAG, batch, wc  # noqa: F401
from test_whole_run import Run, finish, run  # noqa: F401
from whole_pass import alike, doctext, safety, state, subjects

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

TEXT = [
    "Key points. Widgolol is contraindicated in rusty levers.",
    "Widgolol 5 mg daily. " + filler(1),
    "Widgolol is contraindicated in rusty levers and in wet gears. " + filler(2),
    "Sprocketstatin was withdrawn in 2030. " + filler(3),
]
START = {
    "point": "WID-01a#1",
    "statement": "In adults short of widgets, widgolol is started at 5 mg once daily.",
    "kind": "dose",
    "page": 2,
}
TABLE = dict(START, statement="For a widget count under 30, widgolol 10 mg once daily is the dose.")
OTHER = {
    "point": "WID-01a",
    "statement": "Sprocketstatin is offered to adults whose lever has bent.",
    "kind": "recommendation",
    "page": 4,
}
NAMELESS = dict(OTHER, statement="Adults short of widgets are weighed at each visit.", page=2)
SAFE = "In adults short of widgets, widgolol is started at 5 mg once daily, never with wet gears."


@pytest.fixture
def pages(monkeypatch):
    """The document of the `batch` fixture, with this file's pages."""

    def library(tmp_path, docs, rows):
        return make_library(tmp_path, [(TAG, 2031, TEXT, {})], rows)

    monkeypatch.setattr("test_whole_claims.make_library", library)


@pytest.fixture
def drugs(pages, run, capsys):  # noqa: F811
    finish(run, START, TABLE, OTHER, NAMELESS)
    got = run.json(capsys, "safety-drugs", "work", "--set", "s1")
    assert got["sheets"] == 1
    ids = {c["statement"]: c["id"] for c in state.finals(str(run.batch.folder), "D000-01")}
    groups = json.loads(run.text("safe/s1/groups.json"))["01"]
    run.group = {g["about"]: n for n, g in enumerate(groups, 1)}
    run.id = lambda line: ids[line["statement"]]
    return run


def check(run, capsys, *rows, second=()):  # noqa: F811
    run.lines("todo/safe_s1_01.jsonl", *rows)
    capsys.readouterr()
    code = run("safety-check", "--set", "s1", *(["--second"] if second else []))
    out = capsys.readouterr().out
    assert code == (0 if out.endswith("\n0 failing\n") or out == "0 failing\n" else 1)
    return out


def answers(run, warning, *changes):  # noqa: F811
    """A full answer to the sheet: the warning on widgolol, nothing on the others."""
    n = run.group["beta-blocker"]
    rest = [{"group": g, "none": True, "why": "x"} for g in run.group.values() if g != n]
    return rest + [dict({"group": n, "about": "widgolol", "warning": 1}, **warning)] + list(changes)


def change(run, line, statement, **more):  # noqa: F811
    row = {"batch": "work", "unit": "D000-01", "id": run.id(line), "warning": 1}
    return dict(row, to={"statement": statement}, why="warning on p. 3", **more)


FOUND = {"pages": [1, 3], "strength": "contraindicated", "says": "not with wet gears"}


def test_a_sheet_holds_all_claims_on_a_drug_beside_every_warning_on_it(drugs):
    text = drugs.text("safe/s1/01.txt")
    mine = next(x for x in text.split("\n===") if "beta-blocker" in x)
    assert drugs.id(START) in mine and drugs.id(TABLE) in mine and drugs.id(OTHER) not in mine
    assert "p. 1 (summary) [widgolol: contraindicated]" in mine
    assert "p. 3 [widgolol: contraindicated]" in mine
    last = text.split("\n===")[-1]
    assert "no warning found by script" in last and drugs.id(NAMELESS) in last


def test_a_warning_reaches_every_claim_on_the_drug_or_says_why_not(drugs, capsys):
    mended = change(drugs, START, SAFE)
    out = check(drugs, capsys, *answers(drugs, FOUND, mended))
    assert "neither changed nor in stays: " + drugs.id(TABLE) in out
    # a dose is answered for by itself, whatever is said of the rest
    out = check(drugs, capsys, *answers(drugs, dict(FOUND, stays={"rest": "others"}), mended))
    assert drugs.id(TABLE) in out
    stays = {drugs.id(TABLE): "says it already"}
    assert check(drugs, capsys, *answers(drugs, dict(FOUND, stays=stays), mended)) == "0 failing\n"


def test_a_group_nobody_answered_for_is_named(drugs, capsys):
    out = check(drugs, capsys, {"group": drugs.group["beta-blocker"], "none": True})
    assert out.count("no answer") == len(drugs.group) - 1


@pytest.mark.parametrize(
    "warning, why",
    [
        ({"pages": [2]}, "p. 2 does not say contraindicated of it"),
        ({"pages": [4]}, "p. 4 does not say contraindicated of it"),
        ({"strength": "withdrawn"}, "p. 3 does not say withdrawn of it"),
        ({"strength": "be careful"}, "strength must be one of"),
        ({"pages": [1]}, "only a summary is cited"),
        ({"about": "sprocketstatin"}, "is not of this group"),
    ],
)
def test_a_warning_its_page_does_not_print_is_refused(drugs, capsys, warning, why):
    stays = {"stays": {drugs.id(START): "x", drugs.id(TABLE): "x"}}
    assert why in check(drugs, capsys, *answers(drugs, dict(FOUND, **dict(stays, **warning))))


def test_a_warning_printed_twice_is_noted_until_both_pages_are_named(drugs, capsys):
    stays = {"stays": {drugs.id(START): "x", drugs.id(TABLE): "x"}}
    assert "also p. 1" in check(drugs, capsys, *answers(drugs, dict(FOUND, pages=[3], **stays)))
    assert "also" not in check(drugs, capsys, *answers(drugs, dict(FOUND, **stays)))


def test_no_condition_goes_to_make_room(drugs, capsys):
    stays = {"stays": {drugs.id(START): "says it already"}}
    short = "Widgolol 10 mg once daily is the dose, never with wet gears."
    lost = change(drugs, TABLE, short)
    out = check(drugs, capsys, *answers(drugs, dict(FOUND, **stays), lost))
    assert "gone from the old text" in out and "30" in out and "under" in out
    # the half split off holds it, or the reader says why it went
    new = dict(TABLE, statement="Widgolol 10 mg is for adults with a widget count under 30.")
    half = {"batch": "work", "unit": "D000-01", "new": new, "rest_of": drugs.id(TABLE)}
    assert "0 failing" in check(drugs, capsys, *answers(drugs, dict(FOUND, **stays), lost, half))
    said = dict(lost, gone=dict.fromkeys(["under", "30", "widget", "count"], "p. 3 withdraws it"))
    assert "0 failing" in check(drugs, capsys, *answers(drugs, dict(FOUND, **stays), said))
    long = change(drugs, TABLE, TABLE["statement"][:-1] + " with care" * 50 + ".")
    assert "split it" in check(drugs, capsys, *answers(drugs, dict(FOUND, **stays), long))


def test_the_second_reader_decides_on_each_change(drugs, capsys):
    proposed = [change(drugs, START, SAFE), change(drugs, TABLE, TABLE["statement"] + " No.")]
    drugs.lines("fixes/safe_s1_01.jsonl", change(drugs, START, SAFE.replace("5 mg ", "")))
    out = check(drugs, capsys, *proposed, second=True)
    assert drugs.id(TABLE) + ": not decided" in out and "gone from the old text: 5mg" in out
    no = {"batch": "work", "unit": "D000-01", "id": drugs.id(TABLE), "v": "no", "why": "known"}
    drugs.lines("fixes/safe_s1_01.jsonl", change(drugs, START, SAFE), no)
    assert check(drugs, capsys, *proposed, second=True) == "0 failing\n"


def test_what_a_figure_offers_is_looked_for_as_withdrawn(drugs, capsys):
    drugs.write(
        "pics/D000/p2.v.md", "Table 1\nsprocketstatin: dose = 20 mg\nwidgetumab: dose = 2 g"
    )
    drugs.json(capsys, "safety-drugs", "work", "--set", "s1")
    line = "IN A TABLE OR FIGURE: %s, p. 2; withdrawn, contraindicated or not recommended: p. %s"
    text = drugs.text("safe/s1/01.txt")
    assert line % ("sprocketstatin", "4") in text


def test_drugs_with_claims_from_tables_come_first(pages, run, capsys):  # noqa: F811
    finish(run, START, OTHER)
    groups = json.loads(json.dumps(safety.groups_of(str(run.folder), ["work"])))
    assert [g["about"] for g in groups] == ["beta-blocker", "statin"]
    meta = json.loads(run.text("work/meta.json"))
    # the same document's tables, in a batch of their own, hold the claim on the statin
    drawn = run.folder / "pic01"
    (drawn / "final").mkdir(parents=True)
    (drawn / "log").mkdir()
    for name in ("final", "log"):
        rows = run.batch.rows("%s/D000-01.1.jsonl" % name)
        keep = [r for r in rows if "id" not in r or r["kind"] == "recommendation"]
        run.lines("pic01/%s/D000-01.1.jsonl" % name, *keep)
    run.write("pic01/meta.json", json.dumps(dict(meta, pictures=True)))
    groups = safety.groups_of(str(run.folder), ["work", "pic01"])
    assert [g["about"] for g in groups] == ["statin", "beta-blocker"]


def test_claims_that_repeat_a_corrected_misreading_are_named(drugs, capsys):
    row = change(drugs, START, START["statement"].replace("once daily", "once a week"))
    drugs.lines("fixes/a.jsonl", row)
    assert drugs.json(capsys, "sisters", "work") == {"corrections": 1, "sisters": 0}
    under = "For a widget count of 30 or over, widgolol 10 mg once daily is the dose."
    drugs.lines("fixes/a.jsonl", change(drugs, TABLE, under))
    same = dict(state.finals(str(drugs.batch.folder), "D000-01")[0], id="whl-0123456789abcdef")
    same["statement"] = "Widgolol 10 mg once daily is the dose for widget counts under 30 in men."
    drugs.lines("work/amend.jsonl", {"doc": "D000", "new": same})
    assert drugs.json(capsys, "sisters", "work")["sisters"] == 1
    got = json.loads(drugs.text("todo/sisters.jsonl"))
    assert (got["of"], got["id"], got["still"]) == (drugs.id(TABLE), same["id"], ["under"])


def test_two_warnings_on_one_claim_go_into_one_line(drugs, capsys):
    # the later of two lines would win in silence, and one warning be lost
    one = change(drugs, START, SAFE)
    two = change(drugs, START, SAFE.replace("wet gears", "rusty levers"), warning=2)
    warning = dict(FOUND, stays={drugs.id(TABLE): "says it already"})
    assert "2 lines for one claim" in check(drugs, capsys, *answers(drugs, warning, one, two))
    drugs.lines("fixes/safe_s1_01.jsonl", one, two)
    assert "2 lines for one claim" in check(drugs, capsys, one, second=True)


def test_a_new_text_without_a_warning_is_noted(drugs, capsys):
    warning = dict(FOUND, stays={drugs.id(TABLE): "says it already"})
    plain = change(drugs, START, START["statement"][:-1] + ", by day.")
    note = drugs.id(START) + ": no warning seen in the new text"
    assert note in check(drugs, capsys, *answers(drugs, warning, plain))
    safe = change(drugs, START, SAFE)
    assert note not in check(drugs, capsys, *answers(drugs, warning, safe))
    drugs.lines("fixes/safe_s1_01.jsonl", plain)
    assert note in check(drugs, capsys, plain, second=True)


def test_a_grave_warning_is_not_waved_through(drugs, capsys):
    none = [{"group": g, "none": True} for g in drugs.group.values()]
    out = check(drugs, capsys, *none)
    assert "beta-blocker: p. 1, 3 says withdrawn or contraindicated" in out
    assert check(drugs, capsys, *[dict(r, why="all say it") for r in none]) == "0 failing\n"


def test_a_change_names_its_own_batch_and_unit(drugs, capsys):
    warning = dict(FOUND, stays={drugs.id(TABLE): "says it already"})
    wrong = dict(change(drugs, START, SAFE), unit="D000-02")
    assert "stands in work D000-01" in check(drugs, capsys, *answers(drugs, warning, wrong))


def warned(tmp_path, *pages):
    (tmp_path / "b01" / "in").mkdir(parents=True)
    text = "".join("---- PDF p. %d\n%s\n" % (n, t) for n, t in enumerate(pages, 1))
    (tmp_path / "b01" / "in" / "D001-01.txt").write_text(text, encoding="utf-8")
    return safety.Warnings(str(tmp_path), "D001")


def test_a_strength_said_of_another_drug_is_only_a_note(tmp_path):
    got = warned(
        tmp_path,
        "Widgolol is started low. Many pages follow. Sprocketstatin is contraindicated in rust.",
        "Rust is contraindicated here. It is wet.",
    )
    row = {"strength": "contraindicated", "pages": [1]}
    note = ["p. 1 says contraindicated, perhaps of something else"]
    assert safety.printed(got, row, ["widgolol"]) == ([], note)
    assert safety.printed(got, row, ["sprocketstatin"]) == ([], [])
    # the word alone, with no name of it on the page, is no warning on it
    assert safety.printed(got, dict(row, pages=[2]), ["widgolol"])[0]


def test_a_sentence_speaks_of_what_the_one_before_named_also_over_a_page(tmp_path):
    got = warned(
        tmp_path,
        "Widgolol is started low. It is contraindicated in rust. Sprocketstatin must",
        "never be given to wet gears. Then it is oiled.",
    )
    assert [p[0] for p in got.of(["widgolol"], ["contraindicated"])] == [1]
    assert [p[0] for p in got.of(["sprocketstatin"], ["not recommended"])] == [1]


def test_a_claim_on_a_class_sees_what_is_grave_for_one_of_its_drugs(pages, run, capsys):  # noqa: F811
    # a dose, so that both reviewers of `finish` have something to judge
    finish(run, dict(START, statement="In adults short of widgets, a beta-blocker is given daily."))
    (got,) = safety.groups_of(str(run.folder), ["work"])
    assert {(p[0], p[1]) for p in got["places"]} == {(1, "widgolol"), (3, "widgolol")}


# ---------------------------------------------------------------- names


@pytest.mark.parametrize(
    "text, names",
    [
        ("Avoid beta blockers and an ACE inhibitor.", {"beta-blocker", "ace inhibitor"}),
        ("LMWH, DOACs; NOAC", {"low-molecular-weight heparin", "direct oral anticoagulant"}),
        ("In heart disease ACE inhibitors help.", {"ace inhibitor"}),
        ("beta-blockers, calcium-channel blockers", {"beta-blocker", "calcium channel blocker"}),
        ("CT with contrast agent, in contrast to MRI", {"ct", "contrast medium", "mri"}),
        ("Methicillin-resistant germs; the concept; cholesterol", set()),
        ("Cystatin C is measured.", set()),
        ("SGLT2 inhibitors and widgetase inhibitors", {"sglt2 inhibitor", "widgetase inhibitor"}),
        ("sacubitril/valsartan, carvedilol", {"sacubitril", "valsartan", "carvedilol"}),
        ("naltrexone-bupropion; an aspirin-like drug", {"naltrexone", "bupropion", "aspirin"}),
        ("A pacemaker and a stent", {"pacemaker", "stent"}),
    ],
)
def test_names_are_known_by_their_endings_and_other_names(text, names):
    assert subjects.names_in(text) == names


def test_a_drug_is_read_with_its_class_unless_the_class_is_too_wide():
    assert subjects.family("enoxaparin")[:2] == ("enoxaparin", "low-molecular-weight heparin")
    assert "anticoagulant" in subjects.family("enoxaparin")
    assert subjects.group("metoprolol") == "beta-blocker"
    assert subjects.group("vancomycin") == "vancomycin"  # not with every antibiotic


def test_what_a_rewrite_lost_is_told_apart():
    old = "If the count is ≥30, give 5 mg of sprocketol with food."
    assert alike.dropped(old, "Give sprocketol 5mg with a meal.") == (
        ["≥", "30"],
        ["if"],
        ["count", "food"],
    )
    assert alike.dropped(old, old) == ([], [], [])


def test_the_whole_text_of_a_document_comes_from_every_batch(tmp_path):
    for name, page, more in (("b01", 1, ""), ("b02", 2, "-- recommendations of p. 2 as\n* x\n")):
        (tmp_path / name / "in").mkdir(parents=True)
        body = "held claims\n---- PDF p. %d\nPage %d.\n%s" % (page, page, more)
        end = "---- NOTICES ON THESE PAGES (they)\n- p. 1: y\n"
        (tmp_path / name / "in" / ("D001-0%d.txt" % page)).write_text(body + end, encoding="utf-8")
    assert doctext.running_text(str(tmp_path), "D001") == {1: "Page 1.\n", 2: "Page 2.\n"}
