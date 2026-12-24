# SPDX-License-Identifier: MIT
"""Issue #840, criterion 6 (the owner's decision of 2026-12-24): a claim finished in the
whole-library run counts with the readings it had there. The run's filing marks the two reviewers'
readings (`exact`); the engine takes two marked readings of exactly the claim as it stands for two
readers. Every other way to a mark is refused, and everything that casts doubt on the claim ends
it. Widgets only, never guideline text."""

import json
import os

import pytest

from examples import cme
from test_claims_checks import compose_one_card
from test_claims_plan import claim, claims, learner, plan_subtopics
from test_claims_search import bundle, search
from test_own_bank import out_doc
from test_unsigned_cards import judged, one

A, B, LATER, SIGNER = "a" * 32, "b" * 32, "c" * 32, "clinician"
SAID = "In adults short of widgets, start sprocketol at 5 mg once daily."
CID = "whl-0123456789abcdef"
MAY = {"key": True, "teach": True, "card": True}


def run_claim(point="WID-01a", standing="corroborated", **more):
    fields = dict({"statement": SAID, "kind": "dose", "origin": "library"}, **more)
    out = claim(CID, point, standing, **fields)
    del out["anchor"]
    return out


def read_by(c, who, mark=True, verdict="agree", date="2031-02-01", **more):
    out = {"claim": c["id"], "point": c["point"], "round": who, "date": date, "verdict": verdict}
    if mark:
        out["exact"] = cme.claim_exact(c) if mark is True else mark
    if verdict == "disagree":
        out["says"] = "The page gives 10 mg."
    return dict(out, **more)


def pair(c):
    return [read_by(c, A), read_by(c, B)]


def uses(c, readings, st=None, bank=None):
    bank = bank or cme.bank_from_files([c], readings)
    (record,) = bank["claims"]
    got = cme.claim_uses(bank, c["id"], None, cme.waits_to_be_signed(st or {}, record))
    return {k: got[k] for k in MAY}


def released(c, readings, **more):
    got = uses(c, readings, **more)
    assert got["key"] == got["card"]
    return got["card"]


# ---- what two marked readings do


def test_two_marked_readings_of_the_claim_as_it_stands_are_two_readers():
    c = run_claim()
    assert uses(c, pair(c)) == MAY
    figure = run_claim(kind="recommendation")
    assert uses(figure, pair(figure)) == MAY


@pytest.mark.parametrize("marks", [(False, False), (True, False), (True, "f" * 32)])
def test_fewer_than_two_marks_of_this_wording_release_nothing(marks):
    c = run_claim()
    assert released(c, [read_by(c, A, marks[0]), read_by(c, B, marks[1])]) is False


def test_one_reader_twice_or_the_writer_is_not_two():
    c = run_claim()
    assert released(c, [read_by(c, A), read_by(c, A, date="2031-02-02")]) is False
    wrote = run_claim(round=B)
    assert released(wrote, pair(wrote)) is False


def test_the_learners_choice_of_signatures_still_rules():
    c = run_claim()
    st = {"config": {"signed_only": True}}
    assert released(c, pair(c), st=st) is False
    assert released(dict(c, standing="signed", signed="2031-03-01"), pair(c), st=st) is True


def test_a_review_still_needs_its_second_source():
    c = run_claim(tier=3)
    assert released(c, pair(c)) is False


def test_the_plan_lets_a_round_use_it_and_a_reading_again_takes_nothing_away(tmp_path):
    for i, config in enumerate(({}, {"signed_only": True})):
        folder = tmp_path / str(i)
        folder.mkdir()
        w = learner(folder, claims_reread=False, **config)
        sid = next(s for s in plan_subtopics(w)[0] if s)
        c = run_claim(sid)
        files = ((cme.claims_bank_file, [c]), (cme.claims_readings_file, pair(c)))
        for name, rows in files:
            path = name(w.path, sid)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("".join(json.dumps(r) + "\n" for r in rows))
        claims(w)
        out = claims(w, "--fetched")
        assert out["readings"] == 2 and out["readings_passed_over"] == 0
        items = w.read_json("next", "claims_plan.json")["items"]
        (got,) = [x for x in items if x["subtopic"] == sid][0]["claims"]
        assert got["uses"]["key"] is got["uses"]["card"] is (not config)
        for may in (got["uses"], got.get("if_confirmed") or got["uses"]):
            assert may["card"] is (not config)
        assert "exact" not in json.dumps(got)


def test_confirmed_once_more_it_may_do_what_it_did():
    c = run_claim()
    bank = cme.bank_from_files([c], pair(c))
    (record,) = bank["claims"]
    for st, waits in (({}, False), ({"config": {"signed_only": True}}, True)):
        assert cme.once_more_waits(st, record, {}) is waits
    (plain,) = cme.bank_from_files([c], [read_by(c, A, False)])["claims"]
    assert cme.once_more_waits({}, plain, {}) is True
    assert cme.once_more_waits({}, plain, {CID: "0" * 16}) is False


def test_a_search_of_the_whole_bank_honours_it(tmp_path):
    w = learner(tmp_path)
    c = run_claim("GI-01a")
    bundle(w, [c], pair(c))
    (got,) = search(w, "widgets sprocketol")["searches"][0]["claims"]
    assert got["uses"]["key"] is got["uses"]["card"] is True
    other = dict(c, statement=SAID.replace("5 mg", "50 mg"))
    bundle(w, [other], pair(c))
    (got,) = search(w, "widgets sprocketol")["searches"][0]["claims"]
    assert got["uses"]["key"] is got["uses"]["card"] is False


@pytest.mark.parametrize(
    "cloze, goes",
    [
        ("In adults short of widgets, start sprocketol at {{c1::5 mg}} once daily.", True),
        ("In adults short of widgets, start sprocketol at {{c1::50 mg}} once daily.", False),
        ("In children short of widgets, start sprocketol at {{c1::5 mg}} once daily.", False),
        ("Start sprocketol at {{c1::5 mg}} twice daily in adults.", False),
    ],
)
def test_a_card_on_it_says_what_the_two_reviewers_read(tmp_path, cloze, goes):
    """There is no form: the card is held to the very statement they called right (#855)."""
    c = dict(run_claim(), uses=dict(MAY, why=[]))
    text = compose_one_card(tmp_path / "x", [c], plan_claims=[c], kept={}, forms={})
    assert cme.card_verdict(text, "widget/tuning/0")["unsigned"] is True  # the control
    (kit,) = (tmp_path / "x").rglob("kit_questions.md")
    old = next(x for x in kit.read_text(encoding="utf-8").splitlines() if "{{c1::" in x)
    said = kit.read_text(encoding="utf-8").replace(old, "cloze: " + cloze, 1)
    kit.write_text(said, encoding="utf-8")
    cme.checks_compose(str(kit.parent), {}, "2026-12-13")
    text = (kit.parent / "evidence_questions.md").read_text(encoding="utf-8")
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "waiting" and bool(v.get("unsigned")) is goes
    bank = cme.bank_from_files([run_claim(checked="2026-12-01")], pair(run_claim()))
    waits = one(made="2026-12-19", all=[CID + "@WID-01a"])
    waits["claims"], waits["card"] = (
        [CID + "@WID-01a"],
        dict(waits["card"], cloze=cloze, context="Adults."),
    )
    st, none = {"cards_waiting": [waits]}, dict(claims_signing=None, unsigned_cards=False)
    assert bool(judged(tmp_path, bank, st, **none)[1].get("unsigned")) is goes


@pytest.mark.parametrize(
    "said, text, goes",
    [
        ("Start sprocketol in adults at a T-score of -2.5 or below.", None, True),
        (
            "Start sprocketol in adults at a T-score of -2.5 or below.",
            "Start sprocketol in adults at a T-score of 2.5 or below.",
            False,
        ),
        ("Keep adults at a RASS of 0 to -2.", "Keep adults at a RASS of 0 to 2.", False),
        (SAID, "Never " + SAID[0].lower() + SAID[1:], False),
        (SAID, SAID[:-1] + ", also in CKD.", False),
        (SAID, SAID[:-1] + ", then ½ of that.", False),
    ],
)
def test_a_text_on_it_brings_nothing_and_keeps_the_minus(said, text, goes):
    """The fourth review of #855: 41 marked claims of the run hold a minus."""
    c = run_claim(statement=said)
    bank = cme.bank_from_files([c], pair(c))
    held = cme.claim_holds(c, None, cme.claim_read_in_run(bank["claims"][0]))
    assert held and cme.text_holds([text or said], held) is goes


@pytest.mark.parametrize(
    "context, goes",
    [
        ("It is cleared by the kidney, so accumulation matters.", True),
        ("First choice, not a last resort.", True),
        ("The same in children.", False),
        ("Never give it.", False),
        ("The maximum is 20 mg.", False),
    ],
)
def test_a_cards_context_explains_freely_but_does_not_turn_the_claim_round(context, goes):
    """The two marks are no physician's signature, which alone frees the whole context."""
    c = run_claim()
    card = {"cloze": SAID, "context": context, "date": "2024"}
    assert cme.card_holds(card, cme.claim_holds(c, None, True)) is goes
    assert cme.card_holds(card, cme.claim_holds(dict(c, standing="signed"), None, True))


def test_a_waiting_card_goes_once_its_claim_was_read_in_the_run(tmp_path):
    c = run_claim(checked="2026-12-01")
    card = one(made="2026-12-19", all=[CID + "@WID-01a"])
    card["claims"] = [CID + "@WID-01a"]
    st = {"cards_waiting": [card]}
    none = dict(claims_signing=None, unsigned_cards=False)
    for readings, want in ((pair(c), ["w/x/y"]), ([read_by(c, A)], [])):
        bank = cme.bank_from_files([c], readings)
        assert judged(tmp_path, bank, st, **none)[1].get("unsigned", []) == want
    bank = cme.bank_from_files([c], pair(c))
    signed_only = judged(tmp_path, bank, st, **dict(none, signed_only=True))[1]
    assert "unsigned" not in signed_only


# ---- what ends it


@pytest.mark.parametrize(
    "change",
    [
        {"statement": SAID.replace("5 mg", "50 mg")},
        {"statement": SAID + " "},
        {"kind": "threshold"},
        {"locator": "p. 9"},
        {"url": "https://example.org/other"},
        {"fulltext_url": "https://example.org/full"},
        {"source": {"title": "Another", "body": "A regulator", "year": 2025}},
    ],
    ids=lambda x: list(x)[0],
)
def test_a_claim_that_changed_in_the_file_has_no_marked_reading(change):
    c = run_claim()
    assert released(c, pair(c)) is True
    assert released(dict(c, **change), pair(c)) is False


def after(c, *actions):
    bank = cme.bank_from_files([c], pair(c))
    for a in actions:
        bank = cme.claims_reduce(bank, a, clinicians={SIGNER})
        assert bank["changed"], bank["log"][0]["text"]
    return bank


def edit(at="2031-03-01", **fields):
    return {"type": "edit", "who": SIGNER, "id": CID, "fields": fields, "at": at}


AGAIN = {"type": "corroborate", "id": CID, "who": LATER}
ENDS = {
    "a reading that disagrees": [{"type": "contradict", "id": CID, "who": LATER, "says": "10 mg."}],
    "a dispute": [{"type": "dispute", "id": CID, "who": LATER}],
    "a new edition": [{"type": "new_edition", "source": "A product text"}],
    "a withdrawal": [{"type": "review", "id": CID, "who": SIGNER, "agree": False}],
    "an edit": [edit(statement=SAID.replace("5 mg", "10 mg"))],
    "an edit, read again": [edit(statement=SAID.replace("5 mg", "10 mg")), AGAIN],
    "an edit taken back, read again": [
        edit(statement=SAID.replace("5 mg", "10 mg")),
        edit("2031-03-02", statement=SAID),
        AGAIN,
    ],
}


@pytest.mark.parametrize("how", list(ENDS))
def test_what_casts_doubt_on_the_claim_ends_it(how):
    c = run_claim()
    assert released(c, (), bank=after(c)) is True
    bank = after(c, *ENDS[how])
    assert released(c, (), bank=bank) is False
    assert not cme.claim_read_in_run(bank["claims"][0])


@pytest.mark.parametrize("standing", ["checked", "contested", "withdrawn", "lapsed"])
def test_a_standing_that_is_not_in_use_ends_it(standing):
    c = run_claim(standing=standing)
    assert released(c, pair(c)) is False


def test_a_reading_in_the_file_that_disagrees_ends_it_whatever_the_standing_says():
    c = run_claim()
    against = read_by(c, LATER, False, "disagree", "2031-02-03")
    assert released(c, pair(c) + [against]) is False


def test_what_was_agreed_later_does_not_end_it():
    c = run_claim()
    assert released(c, (), bank=after(c, AGAIN)) is True


# ---- the doors where a mark is refused


def test_only_the_banks_own_file_may_hold_a_mark():
    c = run_claim()
    r = read_by(c, A)
    assert cme.claim_reading_problems(r, claim=c, own=True) == []
    (why,) = cme.claim_reading_problems(r, claim=c)
    assert why.startswith("exact: the bank's own")
    line = cme.claim_reading_line(r)
    assert cme.read_readings_file(line, own=True) == ([r], [])
    assert cme.read_readings_file(line)[0] == []


@pytest.mark.parametrize(
    "more, says",
    [
        ({"exact": "yes"}, "32 hex"),
        ({"exact": "A" * 32}, "32 hex"),
        ({"exact": "a" * 32 + "\n"}, "32 hex"),
        ({"exact": None}, "32 hex"),
        ({"exact": True}, "32 hex"),
        ({"verdict": "disagree", "says": "10 mg."}, "that agrees"),
    ],
)
def test_a_mark_out_of_form_is_refused_in_the_banks_file_too(more, says):
    r = dict(read_by(run_claim(), A), **more)
    assert any(says in p for p in cme.claim_reading_problems(r, own=True))


def test_a_claim_a_round_wrote_takes_no_mark():
    c = dict(run_claim(), origin="round", anchor="five")
    (why,) = cme.claim_reading_problems(read_by(c, A), claim=c, own=True)
    assert "from the library" in why


def test_the_reducer_counts_no_marked_reading():
    c = run_claim(standing="checked")
    bank = cme.claims_reduce(cme.bank_from_files([c]), {"type": "read", "reading": read_by(c, A)})
    assert bank["changed"] == [] and bank["log"][0]["kind"] == "refused"
    assert bank["claims"][0]["readings"] == []


def test_a_rounds_document_brings_no_mark_into_the_bank_and_leaves_those_it_has():
    c = run_claim()
    files = {
        cme.bank_path(c["point"]): cme.claim_line(c) + "\n",
        cme.bank_readings_path(c["point"]): "".join(
            cme.claim_reading_line(r) + "\n" for r in pair(c)
        ),
    }
    texts, counts = cme.bank_merge(files, out_doc(readings=[read_by(c, LATER)]))
    assert texts == {} and counts["refused"] == 1 and counts["readings"] == 0
    texts, counts = cme.bank_merge(files, out_doc(readings=[read_by(c, LATER, False)]))
    path = cme.bank_readings_path(c["point"])
    assert counts["readings"] == 1 and texts[path].startswith(files[path])
    assert texts[path].count('"exact"') == 2


def test_a_finding_a_disputed_entry_and_a_claim_take_no_mark():
    c = run_claim()
    finding = {k: c[k] for k in cme.CLAIM_FINDING_FIELDS if k in c}
    finding.update(id="exm-1", date="2031-02-01")
    assert cme.claim_finding_problems(finding) == []
    assert cme.claim_finding_problems(dict(finding, exact="a" * 32))
    entry = {k: v for k, v in read_by(c, A, False).items() if k != "verdict"}
    entry["outcome"] = "learner_right"
    assert cme.claim_disputed_problems(entry) == []
    assert cme.claim_disputed_problems(dict(entry, exact="a" * 32))
    assert cme.claim_problems(dict(c, exact="a" * 32))


def test_what_a_checker_writes_never_becomes_a_mark(tmp_path):
    """The round's own readings are built field by field: a mark on a verdict line goes nowhere."""
    c = run_claim("RHEUM-01b", kind="recommendation", statement="Widgets are tuned by hand.")
    c.update(reread=True, uses=MAY, if_confirmed=MAY)
    compose_one_card(
        tmp_path / "x",
        [c],
        plan_claims=[c],
        verdicts={CID: "confirmed"},
        readings={CID: {"exact": cme.claim_exact(c)}},
    )
    (kit,) = tmp_path.rglob("kit_questions.md")
    day = cme.parse_date("2031-02-01")
    cme.checks_inputs(str(kit.parent), "sealed_questions.md")
    rows, _ = cme.checks_readings(str(kit.parent), day, LATER, {})
    assert [r["verdict"] for r in rows] == ["agree"] and "exact" not in rows[0]


def test_an_engine_that_does_not_know_the_mark_reads_an_ordinary_reading():
    """What an engine from before this keeps of the line (claim_reading_known, bank_text_known):
    one more that agrees. It releases nothing: the figure waits for forms or a signature."""
    c = run_claim()
    old = [{k: v for k, v in r.items() if k != "exact"} for r in pair(c)]
    assert all(cme.claim_reading_problems(r, claim=c) == [] for r in old)
    assert uses(c, old) == dict(MAY, key=False, card=False)
