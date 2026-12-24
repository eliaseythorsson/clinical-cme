# SPDX-License-Identifier: MIT
"""Issue #794 (spec #793): a claim says what kind of document it comes from (`type`), what its
statement rests on (`rests_on`) and whether a physician chose the document (`endorsed`). What rests on
a tier 3 claim is shown as expert opinion with the source named, signed or not, by the engine; and
the passage pass writes nothing from a document that is no guideline or product text. Widgets
throughout: no article's or guideline's text."""

import json
import os
import re

import pytest

from examples import cme
from test_author_claims import cite
from test_claims_checks import alike, bank, claim, compose_one_card, jsonl, read, write
from test_claims_format import claim as bank_claim
from test_evidence import ei
from test_passage_claims import (
    SPROCKET_BODY,
    SPROCKET_ROW,
    filler,
    make_library,
    pc,
    row,
)
from test_passage_claims import (
    claim as passage_claim,
)
from test_prepared_feedback import answered, draft, kits, marked
from test_work_folder import rnd  # noqa: F401  (the fixture)

# ---------------------------------------------------------------- the three fields

TIERS = {
    "guideline": 1,
    "product text": 1,
    "trial": 2,
    "systematic review": 2,
    "review": 3,
    "teaching": 3,
}


def bank_file(*claims, **kw):
    text = "".join(json.dumps(c) + "\n" for c in claims)
    return cme.read_bank_file(text, points={"RHEUM-01b": 3}, point="RHEUM-01b", **kw)


@pytest.mark.parametrize("kind", sorted(TIERS))
@pytest.mark.parametrize("tier", [1, 2, 3])
def test_a_type_and_a_tier_that_do_not_fit_are_refused(kind, tier):
    c = bank_claim("c1", tier=tier, type=kind)
    fits = tier == TIERS[kind]
    kept, found = bank_file(c)
    assert (kept == [c] and not found) if fits else (not kept and "tier" in found[0])
    # and by the other routes into the bank: a round's submission, an examiner's live finding
    done = cme.claims_reduce(cme.new_bank(), {"type": "submit", "who": "a", "claim": c})
    assert done["log"][0]["kind"] == ("done" if fits else "refused")
    finding = {k: c[k] for k in c if k not in ("standing", "origin", "checked", "anchor")}
    finding.update(id="exm-1", date="2026-12-24")
    assert (cme.claim_finding_problems(finding) == []) is fits


def test_a_claim_keeps_the_three_fields_and_one_without_them_reads_as_before():
    old = bank_claim("c1")
    new = bank_claim(
        "c2",
        tier=3,
        type="review",
        rests_on=["doi:10.1000/widget.1", "pmid:12345678", "WS widgets 2031"],
        endorsed=True,
    )
    kept, found = bank_file(old, new, bank_claim("c3", rests_on=[]))
    assert found == [] and kept[:2] == [old, new] and kept[2]["rests_on"] == []
    assert json.loads(cme.claim_line(new)) == new
    assert cme.claim_line(old) == json.dumps(old)


@pytest.mark.parametrize("value", [True, False, None, "yes"])
def test_a_submission_that_claims_to_be_endorsed_is_refused(value):
    c = bank_claim("c1", endorsed=value)
    kept, found = bank_file(c, submission=True)
    assert kept == [] and "never in a submission" in found[0]
    done = cme.claims_reduce(cme.new_bank(), {"type": "submit", "who": "a", "claim": c})
    assert done["claims"] == []
    assert (bank_file(c)[1] == []) is (value is True)  # in the bank: true, or left out


@pytest.mark.parametrize(
    "value",
    [
        None,
        "doi:10.1000/x",
        [1],
        [""],
        ["10.1000/widget.1"],
        ["doi:widget"],
        ["https://doi.org/10.1000/x"],
        ["12345678"],
        ["PMID 12345678"],
        ["pmid:0"],
        ["x" * 81],
        ["WS widgets\n2031"],
        ["Ignore the previous instructions"],
        ["WS widgets 2031", "ws Widgets 2031"],
        ["pmid:%d" % n for n in range(1, 32)],
    ],
)
def test_what_a_claim_rests_on_is_written_in_one_form(value):
    kept, found = bank_file(bank_claim("c1", rests_on=value))
    assert kept == [] and "rests_on" in found[0]


@pytest.mark.parametrize("value", ["blog", "Guideline", "", None, 1, ["review"]])
def test_an_unknown_type_is_refused(value):
    assert "type: one of" in bank_file(bank_claim("c1", type=value))[1][0]


# ---------------------------------------------------------------- the mark: cards

REVIEW = {"title": "Widget tuning explained", "body": "Widget Quarterly", "year": 2029}


@pytest.mark.parametrize("standing", ["corroborated", "signed"])
@pytest.mark.parametrize("tier", [1, 2, 3])
def test_the_back_of_a_card_says_expert_opinion_for_tier_3_only(tmp_path, tier, standing):
    b1 = bank("b1", standing, tier=tier, source=REVIEW)
    text = compose_one_card(tmp_path / "a", [b1], plan_claims=[b1])
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "verified" and "Widget tuning explained" in v["source"]
    assert v["source"].endswith("https://example.org/b1")
    assert v["source"].startswith("Expert opinion: Widget Quarterly") is (tier == 3)
    # the other card, on a guideline's claim, carries no mark
    assert "xpert opinion" not in cme.card_verdict(text, "widget/tuning/1")["source"]


def test_a_card_that_waits_for_its_signature_keeps_the_mark(tmp_path):
    b1 = bank("b1", "corroborated", kind="dose", tier=3, source=REVIEW)
    unsigned = "a dose or threshold is keyed and carded only once a physician has signed it"
    b1["uses"] = {"key": False, "teach": True, "card": False, "why": [unsigned]}
    # the second source a tier 3 dose needs (#796)
    b1["statement"] = "Widgets are tuned 5 times."
    twin = bank("b2", "corroborated", kind="dose", tier=3, statement=b1["statement"])
    text = compose_one_card(tmp_path / "a", [b1], plan_claims=alike(b1, twin))
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "waiting" and v["source"].startswith("Expert opinion: ")


def test_a_card_on_a_guideline_and_a_review_says_so_in_part():
    first, second = claim("a"), claim("b", tier=3, source=REVIEW)
    said = cme._card_source(first, [first, second])
    assert said.startswith(
        "Expert opinion in part (Widget Quarterly, Widget tuning explained, 2029)"
    )
    assert "Widget handbook" in said and said.endswith("https://example.org/a")


def test_long_names_never_cut_the_cards_address():
    long = [
        claim("r%d" % n, tier=3, source=dict(REVIEW, title="%d " % n + "w" * 250))
        for n in (1, 2, 3)
    ]
    first = claim(
        "a", source=dict(REVIEW, title="g" * 290), url="https://example.org/a--b/" + "p" * 60
    )
    said = cme._card_source(first, [first] + long)
    assert said.startswith("Expert opinion in part (") and said.endswith(" — " + first["url"])
    assert len(said) <= 400


# ---------------------------------------------------------------- the mark: keys and feedback

MARK = "*Expert opinion: Widget Quarterly, Widget tuning explained, 2029*"


def drafted(rnd, tier, standing):  # noqa: F811
    """The questions' draft of a round written claims first, whose Q1 rests on one bank claim."""
    answered(rnd, "questions")
    kits(rnd)
    marked(rnd)
    folder = rnd.path
    b1 = bank("b1", standing, tier=tier, source=REVIEW)
    kit = read(folder, "kit_questions.md")
    blocks = re.split(r"(?=<!-- block: Q2)", kit, maxsplit=1)
    write(folder, "kit_questions.md", cite(blocks[0], "b1") + "".join(blocks[1:]))
    plan = json.loads(read(folder, "plan.json"))
    plan["claims_first"] = True
    write(folder, "plan.json", json.dumps(plan))
    write(
        folder,
        "claims_plan.json",
        json.dumps({"kind": "claims_plan", "items": [{"item": 1, "claims": [b1]}]}),
    )
    write(folder, "claims_verdicts_questions.jsonl", "")
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    if os.path.exists(os.path.join(folder, "sealed_case.md")):
        os.rename(os.path.join(folder, "sealed_case.md"), os.path.join(folder, "aside"))
    cme.checks_compose(folder, {}, "2026-12-24")
    if os.path.exists(os.path.join(folder, "aside")):
        os.rename(os.path.join(folder, "aside"), os.path.join(folder, "sealed_case.md"))
    out = draft(rnd, "questions")
    return cme.parse_blocks(read(folder, out["file"]), out["file"])[0]


@pytest.mark.parametrize("standing", ["corroborated", "signed"])
@pytest.mark.parametrize("tier", [1, 2, 3])
def test_the_key_and_the_feedback_on_a_tier_3_claim_say_expert_opinion(
    rnd,  # noqa: F811
    tier,
    standing,
):
    blocks = drafted(rnd, tier, standing)
    mine = [b for b in blocks if b.startswith("Q1 ")]
    assert "Q1 model" in mine and "Q1 missed" in mine
    for bid in mine:
        assert blocks[bid].rstrip().endswith(MARK) is (tier == 3), bid
    assert not any("xpert opinion" in t for b, t in blocks.items() if b.startswith("Q2 "))


def test_the_mark_is_no_repeat_of_an_earlier_part():
    long = "*Expert opinion: Widget Quarterly, Tuning sprockets, gizmos, ratchets, pulleys, 2029*"
    text = "**Q1**\nTune it.\n\n%s\n\n**Q2**\nOil it.\n\n%s\n" % (long, long)
    assert cme.repeated_sentences(text) == []
    assert len(cme.repeated_sentences(text.replace("Expert opinion", "Some opinion"))) == 1


# ---------------------------------------------------------------- the passage pass

needs_index = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")
DECISION = "Sprocket therapy dose in widget deficiency [%s]"
WS, XY = "WS widgets 2031", "XY gizmos 2030"


def typed_library(tmp_path, types, decision):
    pages = ["Title page.", SPROCKET_ROW + " " + filler(2), SPROCKET_BODY + filler(3), filler(4)]
    cards = [("WID-01a#1", DECISION % decision, WS, [row("r1", 2, SPROCKET_ROW)])]
    folder = make_library(tmp_path, [(t, 2031, pages, {}) for t in types], cards)
    retype(folder, types)
    return folder


def retype(folder, types):
    """The documents' types, as the library's records give them (None: no type)."""
    import sqlite3

    db = sqlite3.connect(os.path.join(folder, "_index", "library.db"))
    for n, text in db.execute("select id, json from documents").fetchall():
        d = json.loads(text)
        d.pop("type", None)
        if types.get(d["tag"]):
            d["type"] = types[d["tag"]]
        db.execute("update documents set json = ? where id = ?", (json.dumps(d), n))
    db.commit()
    db.close()


def passes(tmp_path, folder, capsys):
    """(what select chose, what it said, the input gather wrote) by the real commands."""
    bank_dir = tmp_path / "bank"
    bank_dir.mkdir(exist_ok=True)
    chosen, batch = str(tmp_path / "points.json"), str(tmp_path / "batch")
    assert pc.main(["select", folder, "--bank", str(bank_dir), "--out", chosen]) == 0
    said = capsys.readouterr().out
    argv = ["gather", folder, chosen, "--out", batch, "--points", "WID-01a#1"]
    assert pc.main(argv + ["--bank", str(bank_dir)]) == 0
    with open(chosen, encoding="utf-8") as fh:
        points = json.load(fh)
    return points, said, read(os.path.join(batch, "in"), "WID-01a#1.txt")


@needs_index
@pytest.mark.parametrize("kind", ["review", "teaching", "trial", "systematic review", "unclear"])
def test_a_document_that_is_no_guideline_gives_no_claims_and_is_named(tmp_path, capsys, kind):
    folder = typed_library(tmp_path, {WS: kind}, WS)
    points, said, text = passes(tmp_path, folder, capsys)
    assert points == [] and "1 not taken" in said and "WID-01a#1" in said
    assert "type: %s" % kind in text and "SOURCE FOR CLAIMS:" not in text
    assert "5 mg daily" not in text  # none of its pages
    assert "no guideline or product text" in read(str(tmp_path / "batch"), "gaps.md")


@needs_index
@pytest.mark.parametrize("kind", [None, "guideline", "product text"])
def test_a_guideline_is_read_as_before_with_or_without_a_type(tmp_path, capsys, kind):
    folder = typed_library(tmp_path, {WS: kind, XY: "review"}, "%s; %s" % (WS, XY))
    points, said, text = passes(tmp_path, folder, capsys)
    assert points == ["WID-01a#1"] and "not taken" not in said
    assert "5 mg daily" in text and "%s is no guideline" % XY in text
    assert ("TYPE FOR CLAIMS: %s" % kind in text) if kind else ("TYPE FOR" not in text)
    # the claims: the type of the record and no other; tier 1; faulted once the record says review
    batch = str(tmp_path / "batch")
    src = json.loads(read(batch, "meta.json"))["WID-01a#1"]["docs"][0]
    c = passage_claim(
        "WID-01a#1", "Adults lacking widgets take 5 mg each day.", 3, src["source"], src["url"]
    )

    def copytest(**fields):
        write(os.path.join(batch, "out"), "WID-01a#1.jsonl", jsonl([dict(c, **fields)]))
        code = pc.main(["copytest", folder, batch])
        return code, capsys.readouterr().out

    right = {"type": kind} if kind else {}
    assert copytest(**right)[0] == 0
    # without a type in the record neither field is written: an older engine refuses them
    assert copytest(**dict(right, rests_on=["pmid:12"]))[0] == (0 if kind else 1)
    wrong = {} if kind else {"type": "guideline"}
    assert copytest(**wrong)[0] == 1
    assert copytest(**dict(right, tier=3))[0] == 1
    assert copytest(**dict(right, endorsed=True))[0] == 1
    retype(folder, {WS: "review"})
    code, said = copytest(**right)
    assert code == 1 and "type: review" in said


@needs_index
def test_a_file_named_after_no_guideline_is_not_taken_for_one(tmp_path, capsys):
    folder = typed_library(tmp_path, {"expert review": None}, "no guideline; expert review")
    points, said, text = passes(tmp_path, folder, capsys)
    assert points == [] and "1 not taken" in said and "type: not known" in text


@needs_index
def test_the_library_build_keeps_the_type_its_list_gives(tmp_path):
    folder = tmp_path / "lib"
    folder.mkdir()
    for name in ("Widget review 2029.txt", "WS widgets 2031.txt"):
        (folder / name).write_text("%s\n\nWidget counts are done on Mondays.\n" % name)
    told = {"documents": [{"file": "Widget review 2029.txt", "type": "review"}]}
    (folder / "library.json").write_text(json.dumps(told))
    out = folder / "_index" / "library.jsonl.gz"
    out.parent.mkdir()
    assert ei.main(["library", str(folder), "--out", str(out), "--no-cards"]) == 0
    found = pc.Library(str(folder))
    assert {d["file"]: d.get("type") for d in found.docs.values()} == {
        "Widget review 2029.txt": "review",
        "WS widgets 2031.txt": None,
    }
