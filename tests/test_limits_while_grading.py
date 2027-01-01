# SPDX-License-Identifier: MIT
"""Issue #938 (spec #936): the examiner sees what the bank holds against an action before marking it
down, and marks down only what would have changed something for this patient. The grading form shows the
limiting claims beside each rubric element; an element marked partial or missed says what it asks for
and what leaving it out would have changed; `nothing` there sets it aside: no score, cause, error, gap,
point or step, and a list for the examiner of what not to advise.

The round is the made-up twin of S0057 (tests/twin.py), prepared as an engine before #936 prepares it: the
bank, the disease, the test and the drug do not exist, and no text of a source is here. The tests run the
commands as the assistant does and read what they print, write and publish."""

import contextlib
import json
import os
import shutil

import pytest

from conftest import SKILL
from examples import cme
from test_claims_limits import given as ids_given
from test_claims_limits import put
from test_claims_plan import bank_file
from test_claims_search import in_a_repository, say
from test_claims_used import session
from test_forms import answered, fill, form, item
from test_prepared_feedback import draft as draft_of
from test_prepared_feedback import kits, marked
from test_turn_case import FEEDBACK_Q
from test_work_folder import rnd  # noqa: F401  (the fixture)
from twin import (
    DISCHARGED,
    LISTED,
    MEASURED,
    NAMED,
    NAMING,
    NOT_FOLLOWED,
    NOT_NEEDED,
    OWN,
    TEST,
    TOPIC,
    TREATED,
    Twin,
    prepared_twin,
    twin_blueprint,
    twin_claims,
)

PLAYED = "2026-11-30"
WHY = "the rash had settled it"
ASIDE = {"mark": "missed", "quote": "", "asks": "action", "changes": "nothing", "without": WHY}
PART = "repeat torvin before discharge: following it helps nobody"
PROMPT = "**Quick reflection** (about a minute)\n1. **Comfort** with each area, 1\u20135: _\n"
MISSED = {
    "mark": "missed",
    "quote": "",
    "asks": "action",
    "changes": "something",
    "without": "days more of fever",
    "cause": "knowledge:missing",
}
ERROR = {
    "element": "no dranol",
    "category": "knowledge",
    "knowledge_type": "missing",
    "art_domain": "MGMT",
    "severity": "important",
}


# ---------------------------------------------------------------- the twin, played


@pytest.fixture(scope="module")
def stashed(tmp_path_factory):
    """The store of a learner whose next round is the twin's, prepared once: each test plays a copy."""
    w = prepared_twin(tmp_path_factory.mktemp("twin"))
    w.publish()
    w.forget_job()
    return w.store()


def another(tmp_path, stashed):
    w = Twin(tmp_path / "w")
    shutil.copytree(stashed, w.store())
    return w


@pytest.fixture
def w(tmp_path, stashed):
    """The round begun, and the whole bank here."""
    w = another(tmp_path, stashed)
    w.start(PLAYED)
    put(w, twin_claims())
    return w


def run(w, *argv, ok=True, input=None):
    """A command, as for a learner whose bank is the bundle in the work folder; before the round is
    open there is no ledger to say so in."""
    here = in_a_repository(w) if os.path.exists(w.p("work.json")) else contextlib.nullcontext()
    with here:
        return json.loads(w.run("--today", PLAYED, *argv, ok=ok, input=input).stdout)


def answer(w, *parts):
    said = {"questions": "Q1: both. Q2 B", "case": "A plain velkaritis.", "final": "Rest."}
    outs = [run(w, "answer", "--work", w.path, "--part", p, "--text", said[p]) for p in parts]
    return outs[-1]


def elements(w):
    return item(w.read_json("round.json"), "case")["rubric"]


def limits(w):
    """{the element's number: the ids of the claims beside it} of the case."""
    return {n: [c["id"] for c in e.get("limits") or []] for n, e in enumerate(elements(w), 1)}


def grade(w, marks, errors=(), mastery=5, **more):
    """Every item graded well, but the case's elements as `marks` has them: {number: fields}."""
    f = fill(w.read_json("round.json"))
    case = item(f, "case")
    for n, fields in marks.items():
        case["rubric"][n - 1].update(fields)
    case["mastery"], case["coding"]["errors"] = mastery, list(errors)
    f.update(more)
    w.write("round.json", f)
    return f


def draft(w, part="case", ok=True, **how):
    argv = [x for k, v in how.items() for x in ("--" + k, v)]
    return run(w, "draft", "--work", w.path, "--part", part, *argv, ok=ok)


def text(w, name="draft.md"):
    with open(w.p(*name.split("/")), encoding="utf-8") as fh:
        return fh.read()


def to_send(draft_text):
    """A draft without what the examiner never sends: the comment lines, the notes and the live parts."""
    lines, notes = [], False
    for line in draft_text.splitlines():
        notes = (notes or line.startswith("<!-- notes:")) and line != "<!-- /notes -->"
        if not notes and not line.startswith(("<!--", "[live:")):
            lines.append(line.split("[live:")[0])
    return "\n".join(lines)


def above(draft_text, block):
    """The comment and live lines straight above a block of a draft."""
    lines = draft_text.split("<!-- block: %s -->" % block)[0].splitlines()
    out = []
    while lines and (
        not lines[-1] or lines[-1].startswith(("<!-- check", "<!-- repeat", "[live:"))
    ):
        out.append(lines.pop())
    return "\n".join(reversed(out))


def save(w, feedback="Feedback, as sent.", ok=True):
    w.write("feedback_questions.md", FEEDBACK_Q)
    w.write("stage2.md", "Stage 2")
    w.write("feedback.md", feedback)
    return run(w, "save", "--work", w.path, ok=ok)


# ---------------------------------------------------------------- in the form


def test_each_element_has_what_limits_it_beside_it_when_the_form_is_opened(w):
    out = answer(w, "questions", "case", "final")
    assert out["form"] == {"file": "round.json", "added": ["case"], "draft": "case"}
    assert limits(w) == {
        NAMED: [],
        MEASURED: [NOT_NEEDED, NOT_FOLLOWED],
        TREATED: [],
        DISCHARGED: [NOT_NEEDED, NOT_FOLLOWED],
    }
    assert LISTED not in json.dumps(w.read_json("round.json"))  # that it is listed limits nothing
    measured, discharged = elements(w)[MEASURED - 1], elements(w)[DISCHARGED - 1]
    assert measured["limits"][0] == {
        "id": NOT_NEEDED,
        "on": TEST,
        "near": "this condition, own topic",
        "claim": twin_claims()[1]["statement"],
        "source_line": "Velkar society, Velkaritis in adults, 2025, Section 4.5 — "
        "https://example.org/" + NOT_NEEDED,
    }
    # read before the marks are set, so they stand before them
    assert list(measured).index("limits") < list(measured).index("mark")
    # of two actions in one element the form says which has none, and a claim is there in full once
    assert discharged["nothing_for"] == ["rest"] and "nothing_for" not in measured
    assert [c["claim"] for c in discharged["limits"]] == ["the one beside case.2"] * 2
    # nothing is said of a search that was made: an element without claims says it in the form's own words
    assert "limits" not in item(w.read_json("round.json"), "case")["given"]
    how = " ".join(w.read_json("round.json")["_form"]["how"])
    assert "an element without any is not thereby supported" in how and "no verdict" in how
    assert w.read_json("round.json")["_form"]["codes"]["asks"] == ["action", "reasoning"]


def test_nothing_of_the_case_is_searched_for_or_shown_while_it_is_sealed(w):
    asked = []
    for part in ("questions", "case"):  # the short questions, then Stage 1 alone
        asked.append(json.dumps(answer(w, part)))
        asked.append(json.dumps(dict(w.read_json("round.json"), _form=None)))
        asked.append(text(w, "claims_searches.jsonl"))
    for said in asked:
        assert "case." not in said and "torvin" not in said and "dranol" not in said
    searched = [json.loads(x) for x in text(w, "claims_searches.jsonl").splitlines()]
    assert [[e["id"] for e in x["form"]] for x in searched] == [["Q1.1", "Q1.2"]]
    answer(w, "final")
    searched = [json.loads(x) for x in text(w, "claims_searches.jsonl").splitlines()]
    assert [e["id"] for e in searched[1]["form"]] == ["case.1", "case.2", "case.3", "case.4"]
    assert "torvin" not in text(w, "claims_searches.jsonl").replace("https://", "")  # ids alone


@pytest.mark.parametrize(
    "bank, said",
    [
        ("late", "the claims bank has not come"),
        ("none", "the claims bank is not here"),
        ("empty", "the claims bank is empty"),
        ("damaged", "the claims bank has not come"),
        ("fails", "the search failed (ZeroDivisionError)"),
    ],
)
def test_without_a_bank_the_form_says_so_and_marking_goes_on(w, monkeypatch, bank, said):
    if bank in ("late", "none"):
        os.remove(cme.claims_bundle_path(w.path))
    elif bank == "empty":
        put(w, [])
    elif bank == "damaged":
        w.write(os.path.relpath(cme.claims_bundle_path(w.path), w.path), "not a bundle")
    if bank == "none":  # a bank on the page of which nothing is here
        out = w.run_json("answer", "--work", w.path, "--part", "questions", "--text", "Q1 B")
    elif bank == "fails":
        monkeypatch.setitem(cme.limits_beside.__globals__, "limiting_claims", lambda *a: 1 // 0)
        with in_a_repository(w):
            argv = ("--today", PLAYED, "answer", "--work", w.path, "--part", "questions")
            assert cme.main([*argv, "--text", "Q1 B"]) in (0, None)
        out = {"ok": True}
    else:
        out = answer(w, "questions")
    assert out["ok"] is True
    f = w.read_json("round.json")
    line = item(f, "Q1")["given"]["limits"]
    assert line["searched"] is False and said in line["say"]
    assert "no support for any of them" in line["say"] and "mark all the same" in line["say"]
    assert "limits" not in (item(f, "Q2").get("given") or {})  # an MCQ has no element
    assert not os.path.exists(w.p("claims_searches.jsonl"))
    # what a mark down has to say does not hang on the bank
    f = fill(f)
    item(f, "Q1")["rubric"][0].update(mark="missed", cause="knowledge:missing")
    w.write("round.json", f)
    assert "what Q1.1 asks for" in draft(w, "questions", ok=False)["error"]
    item(f, "Q1")["rubric"][0].update(
        asks="action", changes="something", without="the wrong drug for a week"
    )
    w.write("round.json", f)
    assert draft(w, "questions")["points"] == 1


def test_a_bank_held_in_part_is_searched_and_said_to_be(w):
    put(w, twin_claims(), parts=[2, 5])
    answer(w, "questions", "case", "final")
    line = item(w.read_json("round.json"), "case")["given"]["limits"]
    assert line["searched"] is True and "only part of the claims bank" in line["say"]
    assert limits(w)[MEASURED] == [NOT_NEEDED, NOT_FOLLOWED]


def test_a_bank_on_the_page_is_searched_too(tmp_path, stashed):
    w = another(tmp_path, stashed)
    bank_file(w, "CARD-01b", twin_claims()[1:2])
    st = cme.load_json(w.store("data", "state.json"))
    del st[cme.BANK_PAGE_KEY]  # the ledger still has the empty bank of the preparation
    cme.save_json(st, w.store("data", "state.json"))
    w.start(PLAYED)
    for part in ("questions", "case", "final"):
        w.run("answer", "--work", w.path, "--part", part, "--text", "Rest.")
    assert limits(w)[MEASURED] == [NOT_NEEDED]


def test_a_bank_that_comes_later_is_asked_while_the_item_is_still_unmarked(w):
    """As with the case first: the short questions are marked after its last answer."""
    bundle = cme.claims_bundle_path(w.path)
    os.replace(bundle, bundle + ".late")
    answer(w, "questions")
    f = w.read_json("round.json")
    item(f, "Q1")["rubric"][0]["element"] = "measure torvin"  # as if a question asked for it
    w.write("round.json", f)
    os.replace(bundle + ".late", bundle)
    answer(w, "case", "final")
    q1 = item(w.read_json("round.json"), "Q1")
    assert {c["id"] for c in q1["rubric"][0]["limits"]} == {NOT_NEEDED, NOT_FOLLOWED}
    assert "limits" not in q1["given"]
    # one marked by then stays as it was marked
    for x in q1["rubric"]:
        x.pop("limits", None)
    q1["given"]["limits"] = {"searched": False, "say": "x"}
    q1["rubric"][0]["mark"] = "hit"
    w.write("round.json", dict(w.read_json("round.json"), items=[q1]))
    answer(w, "final")
    again = item(w.read_json("round.json"), "Q1")
    assert "limits" not in again["rubric"][0] and again["given"]["limits"]["say"] == "x"


def size_of_limits(w):
    """The characters that the claims take in the file the examiner opens."""
    f = w.read_json("round.json")
    whole = len(json.dumps(f, ensure_ascii=False, indent=1))
    for it in f["items"]:
        for e in it.get("rubric") or []:
            e.pop("limits", None)
    return whole - len(json.dumps(f, ensure_ascii=False, indent=1))


def test_the_claims_are_held_to_a_size_and_the_closest_come_first(w, monkeypatch):
    long = " and no one has found a use for it" * 10
    rows = [
        say("own%d" % i, "In velkaritis, torvin is not needed on day %d%s." % (i, long), point=OWN)
        for i in range(1, 6)
    ]
    rows += [
        say("far%d" % i, "Dranol is not recommended on boat %d%s." % (i, long), point="RENAL-01a")
        for i in range(1, 6)
    ]
    rows += [
        say("rest%d" % i, "Rest is not needed after dive %d%s." % (i, long), point="ID-01a")
        for i in range(1, 6)
    ]
    put(w, rows)
    answer(w, "questions", "case", "final")
    assert {n: len(some) for n, some in limits(w).items()} == {1: 0, 2: 5, 3: 5, 4: 5}
    whole = size_of_limits(w)
    assert whole < cme.LIMITS_MAX
    # the same with less room: the nearest claims of every element before any far one, and never more
    os.remove(w.p("round.json"))
    monkeypatch.setitem(cme.limits_beside.__globals__, "LIMITS_MAX", 6000)
    with in_a_repository(w):
        st = cme.current_ledger(w.path, w.read_json("work.json"))[0]
        assert cme.write_grading_form(w.path, "final", cme.parse_date(PLAYED)) and st
    shown = limits(w)
    assert size_of_limits(w) <= 6000 < whole
    assert shown[MEASURED] == ["own%d" % i for i in range(1, 6)] == shown[DISCHARGED][:5]
    assert len(shown[TREATED]) < 5
    treated = elements(w)[TREATED - 1]
    assert treated["limits_left_out"] == 5 - len(shown[TREATED])
    assert "limits_left_out" not in elements(w)[MEASURED - 1]


def test_the_questions_leave_half_the_room_to_a_case_still_to_come(w, monkeypatch):
    monkeypatch.setitem(cme.limits_beside.__globals__, "LIMITS_MAX", 900)
    rows = [
        say("q%d" % i, "In velkaritis, torvin is not needed on day %d." % i, point=OWN)
        for i in range(1, 6)
    ]
    put(w, rows)
    f = {"items": []}
    for follows, most in ((True, 450), (False, 900)):
        it = {
            "key": "Q1",
            "subtopic": OWN,
            "rubric": [{"id": "Q1.1", "element": "measure torvin"}],
        }
        with in_a_repository(w):
            st = cme.current_ledger(w.path, w.read_json("work.json"))[0]
            cme.limits_beside(w.path, st, [it], ["Q1"], cme.parse_date(PLAYED), follows)
        f["items"] = [it]
        w.write("round.json", f)
        assert 0 < size_of_limits(w) <= most
        assert it["rubric"][0]["limits_left_out"]


def test_what_the_questions_took_is_not_given_again_to_the_case(w, monkeypatch):
    rows = [say("q%d" % i, "Torvin is not needed on day %d." % i, point=OWN) for i in range(1, 6)]
    put(w, rows)
    monkeypatch.setitem(cme.limits_beside.__globals__, "LIMITS_MAX", 1400)

    def one(key):
        rubric = [{"id": key + ".1", "element": "measure torvin"}]
        return {"key": key, "subtopic": OWN, "rubric": rubric}

    items = []
    for key in ("Q1", "case"):
        items.append(one(key))
        with in_a_repository(w):
            st = cme.current_ledger(w.path, w.read_json("work.json"))[0]
            cme.limits_beside(w.path, st, items, [key], cme.parse_date(PLAYED), key == "Q1")
        w.write("round.json", {"items": items})
        assert 0 < size_of_limits(w) <= 1400


def test_a_claim_found_by_a_link_stands_first_and_needs_no_words_of_its_own():
    """What #942 hands over: `linked`, and no `limits` where the claim limits another given one."""
    c = {"statement": "s", "source_line": "l", "uses": {"teach": True}}
    near = {"on": "torvin", "near": "this condition, own topic"}
    found = [
        {"claims": [dict(c, id="a", limits=near), dict(c, id="b", linked={"action": ["torvin"]})]},
        {"claims": [dict(c, id="d", limits=near), dict(c, id="e")]},
    ]
    assert [[x["id"] for x in some] for some in cme._limits_with_room(found, 5000)] == [
        ["b", "a"],
        ["d", "e"],
    ]
    shown = cme._limits_with_room(found, 300)
    assert [x["id"] for some in shown for x in some] == ["b"]
    entry = cme._limit_entry(shown[0][0])
    assert entry["linked"] == {"action": ["torvin"]} and "near" not in entry
    got = cme._may_be_used([{"claims": [dict(c, id="a", point="CARD-01a.1", words="w")]}])
    assert (got["a"]["point"], got["a"]["words"]) == ("CARD-01a.1", "w")


def test_a_claim_that_may_carry_no_sentence_is_marked_so(w):
    rows = [
        say("doubt", "In velkaritis, torvin is not needed at night.", "contested", OWN),
        say("firm", "In velkaritis, torvin is optional.", "corroborated", OWN),
    ]
    put(w, rows)
    answer(w, "questions", "case", "final")
    notes = {c["id"]: c.get("note") for c in elements(w)[MEASURED - 1]["limits"]}
    assert "read again" in notes["doubt"] and notes["firm"] is None
    c = {"id": "x", "limits": {"on": "a", "near": "b"}, "statement": "s", "source_line": "l"}
    said = [cme._limit_entry(dict(c, uses={"teach": may})).get("note") for may in (True, False)]
    assert said[0] is None and "no sentence of the feedback may rest on it" in said[1]


# ---------------------------------------------------------------- in marking


SAYS = {"asks": "action", "changes": "something", "without": "days more of fever"}


@pytest.mark.parametrize(
    "number, fields, asked",
    [
        (TREATED, {}, "what case.3 asks for (`asks`: action or reasoning)"),
        (TREATED, {"asks": "a drug", "without": "x"}, "what case.3 asks for"),
        (TREATED, {"asks": "action"}, "what leaving out case.3 would have changed"),
        # an element with limiting claims, whatever it is called
        (MEASURED, {"asks": "action"}, "what leaving out case.2 would have changed"),
        (MEASURED, {"asks": "reasoning"}, "what leaving out case.2 would have changed"),
        (MEASURED, {"asks": "action", "without": "a day"}, "what leaving out case.2 would"),
        (
            MEASURED,
            {"asks": "action", "changes": "yes", "without": "a day"},
            "what leaving out case.2",
        ),
        # nothing, without a reason to keep in the log
        (MEASURED, {"asks": "action", "changes": "nothing"}, "or why nothing"),
        # as the examiner of S0057 wrote beside the mark that was kept
        (
            MEASURED,
            dict(SAYS, without="the result would not have changed treatment"),
            "`changes` of case.2 is something, and `without` reads as if nothing would have changed",
        ),
        (
            TREATED,
            dict(
                ASIDE, without="Nothing would have changed, but he would have had a stroke in weeks"
            ),
            "`changes` of case.3 is nothing, and `without` names what would have gone differently",
        ),
        (
            NAMED,
            {"asks": "reasoning", "changes": "nothing", "without": "he knew"},
            "though it asks for reasoning",
        ),
        (DISCHARGED, dict(SAYS, aside="torvin"), "`aside` of case.4 as `<the action>: <why"),
    ],
)
def test_the_draft_refuses_while_a_mark_down_does_not_say_what_it_has_to(w, number, fields, asked):
    answer(w, "questions", "case", "final")
    grade(w, {number: dict({"mark": "partial", "cause": "knowledge:missing"}, **fields)})
    out = draft(w, ok=False)
    assert out["ok"] is False and out["error"].startswith("marks before text")
    assert asked in out["error"], out["error"]
    assert not os.path.exists(w.p("draft.md"))
    grade(w, {number: dict({"mark": "partial", "cause": "knowledge:missing"}, **SAYS, aside="")})
    assert draft(w)["ok"] is True
    # reasoning that nothing limits says no more than that it is
    grade(w, {NAMED: {"mark": "partial", "cause": "unclassified", "asks": "reasoning"}})
    assert draft(w)["ok"] is True


SAME = (
    "no difference",
    "it wouldn't have altered the plan",
    "Same treatment",
    "none",
    "n/a",
    "-",
    "the plan is unchanged",
    "It adds nothing",
    "no effect on treatment",
    "not needed for this patient",
    "the plan stays the same",
    "It was not really necessary here",
    "treatment would not have changed, but the guideline lists it",
)
CHANGED = (
    "treatment would not have changed, but he would have stayed a day longer",
    "the bleed would have been found a day later",
    "he should have had nothing by mouth before the scan",
    "no anticoagulation for a week",
    "a stroke within weeks",
)
WHY_NOTHING = (
    "he was treated already",
    "Nothing would have changed: he was treated already",
    "the rash would have settled it anyway",
    "listed in the guideline, but it would not have changed his treatment",
)
WHY_NOT_NOTHING = (
    "Nothing would have changed, but he would have had a stroke within weeks",
    "the plan is the same; he could have bled",
)


def test_the_choice_decides_and_words_that_say_the_opposite_are_asked_again():
    def asked(changes, without):
        e = {"mark": "missed", "asks": "action", "changes": changes, "without": without}
        return e, cme.unsaid({"key": "Q1", "rubric": [e]})

    for said in SAME + CHANGED:
        e, left = asked("something", said)
        assert cme.element_costs(e), said  # no words take a mark away
        assert bool(left) == (said in SAME), said
    for said in WHY_NOTHING + WHY_NOT_NOTHING:
        e, left = asked("nothing", said)
        assert not cme.element_costs(e), said
        assert bool(left) == (said in WHY_NOT_NOTHING), said


def test_what_would_have_changed_nothing_is_out_of_the_count(w):
    """No cause is asked for it, and it has no point, no block and no line among the steps."""
    answer(w, "questions", "case", "final")
    grade(w, {MEASURED: ASIDE})
    out = draft(w)
    assert "points" not in out and out["set_aside"] == 1
    said = text(w)
    assert "case.2 teach" not in said and "Measure torvin" not in said and "\u2717" not in said
    assert "- \u2713 Start dranol, 5 mg twice a day\n" in said
    # the item was answered well on what counts
    f = w.read_json("round.json")
    item(f, "case")["given"]["depth"]["level"] = 2
    item(f, "case")["mastery"] = None
    w.write("round.json", f)
    draft(w)
    assert "[live: no prepared text for case deeper" in text(w)


def test_what_is_set_aside_and_what_is_not():
    e = {"mark": "missed", "asks": "reasoning", "changes": "nothing", "without": "he knew"}
    assert cme.element_costs(e)  # nothing limits it: reasoning is no action that could be left out
    for limited in ({"limits": [{"id": "x"}]}, {"limits_left_out": 2}):
        assert not cme.element_costs(dict(e, **limited))
        assert "without" in cme.unsaid({"key": "Q1", "rubric": [dict(e, without="", **limited)]})[0]
    assert not cme.element_costs(dict(e, asks="action"))
    # all of an element set aside, and one of its actions too: once, as the whole
    both = dict(e, asks="action", element="rest and torvin", aside="torvin: helps nobody")
    aside = cme.elements_aside({"key": "Q1", "rubric": [both]})
    assert [(a["what"], a["part"]) for a in aside] == [("rest and torvin", False)]


def test_a_cause_left_on_what_was_set_aside_codes_no_error():
    it = {"key": "case", "type": "case", "coding": {"errors": [{"element": "x"}]}}
    it["rubric"] = [dict(ASIDE, cause="slip"), dict(MISSED)]
    cme.causes_to_errors(it, "case")
    assert "cause" not in it["rubric"][0]
    assert it["coding"]["errors"][0]["category"] == "knowledge"


def test_the_episodes_are_chosen_by_what_counts():
    e = {"mark": "missed", "asks": "action", "changes": "nothing", "without": "settled"}
    hit, it = {"mark": "hit"}, {"key": "Q2", "type": "focused"}
    assert cme.provisional_mastery(dict(it, rubric=[hit, e])) == 5.0
    assert cme.provisional_mastery(dict(it, rubric=[e])) == 5.0
    assert (
        cme.provisional_mastery(
            dict(it, rubric=[hit, dict(e, changes="something", without="a lost day")])
        )
        == 2.5
    )


def test_of_two_actions_in_one_element_only_the_supported_one_is_marked(w):
    answer(w, "questions", "case", "final")
    grade(w, {DISCHARGED: {"mark": "hit", "aside": PART}})
    out = draft(w)
    said = text(w)
    assert "points" not in out and out["set_aside"] == 1
    listed = "case.4: repeat torvin before discharge (following it helps nobody)"
    assert "<!-- check: set aside: %s -->" % listed in said
    # credited for the rest, in a line written anew without the other action
    assert (
        "- \u2713 [live: this step as an action, in at most 20 words, without what was set aside"
        in said
    )
    assert "- \u2713 Rest for a week; repeat torvin" not in said
    # missed both: the mark is for the rest alone
    grade(
        w,
        {DISCHARGED: dict(MISSED, without="up too early, he fell ill again", aside=PART)},
        errors=[ERROR],
    )
    assert draft(w)["points"] == 1 and "point \u2460 of case (case.4 missed)" in text(w)
    assert "case.4 teach (" not in text(
        w
    ) and '(case.4: "repeat torvin before discharge")' in above(text(w), "case.4 teach")


def test_a_limiting_claim_does_not_decide_and_a_mark_kept_costs_as_any_other(w):
    """The same marks on the element with limiting claims and on the one without give the same draft."""
    answer(w, "questions", "case", "final")
    out = []
    for n in (MEASURED, TREATED):
        grade(w, {n: MISSED}, errors=[ERROR], mastery=3)
        got = draft(w)
        said = text(w)
        assert "set aside" not in said and "set_aside" not in got
        assert "[live: point \u2460 of case (case.%d missed)" % n in said
        assert "[live: case.%d (missed), cause knowledge:missing" % n in said
        assert "<!-- block: case.%d teach -->" % n in said
        out.append({k: v for k, v in got.items() if k != "live"})
    assert out[0] == out[1]
    assert "- \u2717 Start dranol, 5 mg twice a day \u2192 \u2460\n" in said
    res = save(w)
    assert not [x for x in res["warnings"] if "set aside" in x or "not said" in x]
    rec = item(w.read_json("record.json"), "case")
    assert rec["mastery"] == 3 and len(rec["coding"]["errors"]) == 1
    assert rec["rubric"][TREATED - 1]["without"] == "days more of fever"


# ---------------------------------------------------------------- in the feedback


def test_the_draft_opens_with_what_is_not_to_be_advised_and_it_is_never_sent(w):
    answer(w, "questions", "case", "final")
    grade(w, {MEASURED: ASIDE})
    draft(w)
    lines = text(w).splitlines()
    assert lines[0].startswith("<!-- draft:") and lines[1].startswith("<!-- check: not to advise:")
    for later in ("now", "before discharge", "at follow-up"):
        assert later in lines[1]
    assert lines[2] == (
        "<!-- check: set aside: case.2: measure torvin to confirm the velkaritis (%s) -->" % WHY
    )
    assert lines[3].startswith("[live: the glossary line")
    # should it go out all the same, the save says so
    out = save(w, feedback="\n".join(lines[1:3]) + "\nFeedback.")
    assert any("still holds the draft's comment lines" in x for x in out["warnings"])


def test_a_round_with_nothing_set_aside_has_no_such_list(w):
    answer(w, "questions", "case", "final")
    grade(w, {TREATED: MISSED}, errors=[ERROR])
    assert "set_aside" not in draft(w) and "<!-- check:" not in text(w)


def test_prepared_text_that_names_what_was_set_aside_is_flagged_in_the_same_patient_only(w):
    kit = text(w, "kit_questions.md")
    kit = kit.replace("SEALED prepared text for Q1 model,", "Torvin settles it here,")
    w.write("kit_questions.md", kit)
    case = text(w, "kit_case.md")
    assert case.count("Velkaritis, a new topic") == 1
    w.write("kit_case.md", case.replace("a new topic", "a new topic, and torvin"))
    answer(w, "questions", "case", "final")
    grade(w, {MEASURED: ASIDE, DISCHARGED: dict(MISSED, aside="", without="a relapse")}, [ERROR])
    out = draft(w)
    said = text(w)
    assert out["checks"] == 3
    for block in NAMING:
        line = above(said, block)
        assert '(case.2: "measure torvin to confirm the velkaritis")' in line, block
        assert "now or later" in line and "another use of the same thing stays" in line
    assert "set aside" not in above(said, "case differential")
    assert "Velkaritis, a new topic, and torvin" in said  # where the topic came from: no advice
    assert "this text names" not in above(said, "case reveal")
    draft(w, "all")
    said = text(w)
    assert "Torvin settles it here" in said and "set aside" not in above(said, "Q1 model")


def test_other_text_is_found_by_what_the_demand_names():
    finder = cme.DemandNames(cme.SubjectIndex(cme.subject_list()), twin_blueprint(), {})

    def found(demand, text):
        return finder.found(finder.asked(demand, OWN), text)

    assert found("measure torvin", "A TORVIN level.") == ["torvin"]
    # the disease of the case is never the action; a bare `treatment` needs what stands beside it
    assert found("treat velkaritis", "Velkaritis fades.") == []
    assert found("start treatment of the wrists", "Treatment ends the fever.") == []
    assert found("start treatment of the wrists", "Treatment of the wrists helps.")
    # a test named after an organ or a fluid is a test, the organ alone is not
    assert found("arrange a blood test", "Another blood test.") == ["blood test"]
    assert found("listen to the heart", "The heart is large.") == []


def test_the_reading_notes_are_looked_through_too(w):
    kit = text(w, "kit_case.md")
    at = kit.index("\n", kit.index("## Reading")) + 1
    w.write("kit_case.md", kit[:at] + "The chapter on torvin, for when to repeat it.\n" + kit[at:])
    answer(w, "questions", "case", "final")
    for marks, there in (({MEASURED: ASIDE}, True), ({}, False)):
        grade(w, marks)
        draft(w)
        before = text(w).split("<!-- notes: Reading -->")[0].rstrip().splitlines()[-1]
        assert ("names something in what was set aside" in before) == there


def test_an_action_the_list_has_no_name_for_is_found_by_its_words_or_said_not_to_be():
    asides = asides_of("follow-up chest X-ray at six weeks")
    a = asides.of["case"][0]
    assert a["known"] is True
    assert asides.named("case", "A chest X-ray at six weeks shows that it has cleared.") == [a]
    assert asides.named("case", "The chest is clear.") == []
    nothing = asides_of("do it early")
    assert nothing.of["case"][0]["known"] is False and nothing.named("case", "Do it early.") == []
    assert "no prepared text could be searched for it" in cme._not_advised(nothing.of["case"])[1]
    assert "searched" not in cme._not_advised(asides.of["case"])[1]


def test_the_pieces_of_the_questions_feedback_each_open_with_their_own_list(rnd):  # noqa: F811
    answered(rnd, "questions")
    kits(rnd)
    f = marked(rnd, q2=("hit", "missed"))
    e = item(f, "Q2")["rubric"][1]
    e.update(asks="action", changes="nothing", without="-- a dash --> and more", cause=None)
    rnd.write("round.json", f)
    for key, there in (("Q1", False), ("Q2", True)):
        rnd.run("draft", "--work", rnd.path, "--part", "questions", "--item", key)
        with open(rnd.p("draft_items", key + ".md"), encoding="utf-8") as fh:
            said = fh.read()
        assert ("not to advise" in said) == there, key
    # the words of a form never close the comment that holds them
    line = next(x for x in said.splitlines() if "set aside: Q2.2" in x)
    assert line.count("-->") == 1 and line.endswith(" -->")


def test_an_item_with_everything_set_aside_is_said_to_have_asked_for_nothing(w):
    answer(w, "questions", "case", "final")
    grade(w, {n: ASIDE for n in (NAMED, MEASURED, TREATED, DISCHARGED)})
    draft(w)
    said = text(w)
    assert "[live: every element of case was set aside" in said and "open no gap" in said


def test_a_figure_of_what_was_set_aside_is_not_offered(w):
    kit = text(w, "kit_case.md")
    start = kit.index("none: SEALED no visual")
    kit = (
        kit[:start]
        + (
            "case.2 | a torvin curve | must show: a peak\nhttps://example.org/c | A site | look: the peak\n"
            "case.3 | a pill | must show: a line\nhttps://example.org/p | A site | look: the line\n"
        )
        + kit[kit.index("\n", start) + 1 :]
    )
    w.write("kit_case.md", kit)
    answer(w, "questions", "case", "final")
    grade(w, {MEASURED: ASIDE})
    draft(w)
    said = text(w)
    assert "a pill" in said and "torvin curve" not in said
    grade(w, {MEASURED: dict(MISSED, without="a lost day")}, [ERROR])
    draft(w)
    assert "torvin curve" in text(w)


def play_with_turn(w):
    """The twin through `turn` alone, up to its final draft: the learner leaves the test out."""
    store = ("--store", w.store())
    out = run(w, "turn", "--work", w.path, *store)
    put(w, twin_claims())
    outs = [out]
    said = (
        (("--sent", "--printed"), None),
        (("--label", "answer"), "Q1: both. Q2 B"),
    )
    for argv, message in said:
        outs.append(run(w, "turn", "--work", w.path, *argv, input=message))
    w.write("round.json", fill(w.read_json("round.json")))
    outs.append(run(w, "turn", "--work", w.path))
    for argv, message in (
        (("--sent",), FEEDBACK_Q),
        (("--label", "answer"), "A plain velkaritis, clear from the rash."),
        (("--sent",), "Stage 2."),
        (("--label", "answer"), "Dranol 5 mg twice a day, and a week of rest."),
    ):
        outs.append(run(w, "turn", "--work", w.path, *argv, input=message))
    return outs


def test_the_twin_loses_no_mark_and_the_test_is_neither_advised_nor_repeated(tmp_path, stashed):
    w = another(tmp_path, stashed)
    outs = play_with_turn(w)
    # no call and no step of its own: the answer's turn asks for the marks as it always has
    assert [o["phase"] for o in outs][-1] == "marking" and outs[-1]["next"]["then"] == "turn"
    assert "helpers" not in outs[-1]["next"]
    assert "`asks`" in outs[-1]["next"]["mark"]["what"]
    assert limits(w)[MEASURED] == [NOT_NEEDED, NOT_FOLLOWED]
    grade(w, {MEASURED: ASIDE, DISCHARGED: {"mark": "hit", "aside": PART}})
    out = run(w, "turn", "--work", w.path)
    assert out["phase"] == "feedback" and out["next"]["draft"] == w.p("draft.md")
    said = text(w)
    # every text that names the test stands under a line that says it was set aside, and what is
    # printed to be sent as it stands names it nowhere else
    plain = to_send(said)
    for block in cme.parse_blocks(said, "draft.md")[0].items():
        if TEST in block[1].lower():
            assert "names something in what was set aside" in above(said, block[0]), block[0]
            plain = plain.replace(block[1], "")
    assert TEST not in plain.lower() and "dranol treats it" not in plain
    assert "case.2: measure torvin" in said and "case.4: repeat torvin" in said
    run(w, "turn", "--work", w.path, "--sent", input=plain + "\n\n" + PROMPT)
    out = run(w, "turn", "--work", w.path)
    assert out["phase"] == "reflection" and "fix" not in out["next"], out
    st = w.read_json("publish", "data", "state.json")
    entry = st["sessions"][-1]
    case = next(it for it in entry["items"] if it["type"] == "case")
    assert case["mastery"] == 5 and case["coding"]["errors"] == [] and st["gaps"] == []


# ---------------------------------------------------------------- the record


def test_the_session_document_counts_what_was_set_aside_and_keeps_why(w):
    answer(w, "questions", "case", "final")
    grade(w, {MEASURED: ASIDE, DISCHARGED: {"mark": "hit", "aside": PART}})
    draft(w)
    out = save(w)
    kept = session(w, out)["demands"]
    assert kept.pop("search_ms") >= 0
    assert kept == {
        "elements": 6,
        "limited": 2,
        "kept": 0,
        "set_aside": 2,
        "which": [
            {
                "id": "case.2",
                "what": "measure torvin to confirm the velkaritis",
                "why": WHY,
                "limits": [NOT_NEEDED, NOT_FOLLOWED],
            },
            {
                "id": "case.4",
                "what": "repeat torvin before discharge",
                "why": "following it helps nobody",
                "limits": [NOT_NEEDED, NOT_FOLLOWED],
            },
        ],
    }
    # the log alone: neither the ledger nor the page
    for name in ("state.json", "page.json"):
        assert "torvin" not in text(w, "publish/data/" + name)
    # and the examiner's own searches are none of it
    assert "live" not in (session(w, out).get("claims_used") or {})
    rec = item(w.read_json("record.json"), "case")["rubric"]
    assert rec[MEASURED - 1]["limits"] == [NOT_NEEDED, NOT_FOLLOWED]  # ids, no text of a claim
    assert "asks" not in rec[NAMED - 1] and "aside" not in rec[NAMED - 1]


def test_the_time_is_left_out_without_a_search_and_a_kept_mark_is_counted(w):
    os.remove(cme.claims_bundle_path(w.path))
    answer(w, "questions")
    put(w, twin_claims())
    answer(w, "case", "final")
    grade(w, {MEASURED: MISSED}, errors=[ERROR], mastery=3)
    draft(w)
    kept = session(w, save(w))["demands"]
    assert (kept["elements"], kept["limited"], kept["kept"], kept["set_aside"]) == (6, 2, 1, 0)
    assert kept["search_ms"] >= 0 and kept["which"] == []
    os.remove(w.p("claims_searches.jsonl"))
    assert "search_ms" not in session(w, save(w))["demands"]


def test_the_save_warns_when_what_was_set_aside_still_costs_something(w):
    answer(w, "questions", "case", "final")
    gap = {"topic": "CARD-01", "gap": "torvin in a plain velkaritis", "source": "graded"}
    grade(w, {MEASURED: ASIDE}, errors=[ERROR], mastery=3, gaps=[gap])
    draft(w)
    said = [x for x in save(w)["warnings"] if x.startswith("case:")]
    assert len(said) == 3
    assert "1 error record(s) for 0 element(s) marked down" in said[0]
    assert "every element that counts was met, and the score is 3" in said[1]
    assert "a gap is written on its topic" in said[2]
    # beside another miss a score, an error and a gap are that one's
    grade(w, {MEASURED: ASIDE, TREATED: MISSED}, errors=[ERROR], mastery=3, gaps=[gap])
    said = [x for x in save(w)["warnings"] if x.startswith("case:")]
    assert len(said) == 1 and "a gap names what was set aside (case.2" in said[0]
    gap["gap"] = "dranol ends the fever, and was left out"
    grade(w, {MEASURED: ASIDE, TREATED: MISSED}, errors=[ERROR], mastery=3, gaps=[gap])
    assert not [x for x in save(w)["warnings"] if x.startswith("case:")]


def test_a_mark_lowered_after_the_draft_is_warned_of_and_stops_no_save(w):
    """As a form begun before this: the round is graded, so it is saved."""
    answer(w, "questions", "case", "final")
    grade(w, {})
    draft(w)
    grade(w, {TREATED: {"mark": "missed", "cause": "knowledge:missing"}}, errors=[ERROR])
    out = save(w)
    assert any("not said in its marks: what case.3 asks for" in x for x in out["warnings"])


def test_a_claim_the_form_shows_can_carry_a_sentence_and_be_noted(w):
    """Without another search: a learner who argued for leaving it out is told that a source says so."""
    answer(w, "questions", "case", "final")
    line = elements(w)[MEASURED - 1]["limits"][0]["source_line"]
    argv = ("claims-search", "--work", w.path, "--used", NOT_NEEDED, "argued for leaving it out")
    assert run(w, *argv)["used"] == [{"id": NOT_NEEDED, "source_line": line}]
    grade(w, {MEASURED: ASIDE})
    draft(w)
    out = save(w, feedback="Right to leave it out. Source: " + line)
    live = session(w, out)["claims_used"]["live"]
    assert [c["id"] for c in live["used"]] == [NOT_NEEDED] and live["searches"] == []
    assert live["ms"] == 0  # the form's own search is counted apart
    assert not [x for x in out["warnings"] if "used while grading" in x]


def test_an_action_added_live_is_searched_for_in_the_call_of_the_other_searches(w):
    answer(w, "questions", "case", "final")
    argv = ["claims-search", "--work", w.path, "--find", "dranol"]
    out = run(w, *argv, "--demand", OWN + ": measure torvin again in a month")
    assert set(ids_given(out, 1)) == {NOT_NEEDED, NOT_FOLLOWED}


# ---------------------------------------------------------------- what the save passes on: the page, the deck


def asides_of(what, *counted, key="case"):
    """Asides of one item in which `what` was set aside beside the elements `counted`."""
    rubric = [dict(ASIDE, element=what)] + [dict(mark="hit", element=x) for x in counted]
    return cme.Asides([{"key": key, "topic": TOPIC, "subtopic": OWN, "rubric": rubric}])


def a_card(cloze, fact="torvin/velkaritis/threshold"):
    return {"item": "case", "fact": fact, "cloze": cloze}


TELLS = (
    "Before discharge, repeat {{c1::torvin}}.",
    "In velkaritis, the first test to order is {{c1::torvin}}.",
    "{{c1::Torvin}} should be measured again before he goes home.",
    "Torvin is {{c1::indicated}} in every velkaritis.",
    "In velkaritis, torvin is measured {{c1::at discharge}}.",
    "The first blood tests include {{c1::torvin}}.",
)
READS = (
    "A torvin above {{c1::SECRET}} speaks for velkaritis.",
    "When torvin is high, give {{c1::dranol}}.",
    "A level of torvin drawn late reads {{c1::low}}.",
    "Torvin is measured in {{c1::units}}.",
    "Torvin is {{c1::not needed}} when velkaritis is evident.",
    "Give {{c1::dranol}} for the fever.",
    "Give {{c1::dranol}} when torvin is high.",
    "Do not repeat {{c1::torvin}} before discharge.",
)


def test_a_card_that_tells_to_do_what_was_set_aside_is_told_from_one_that_reads_it():
    asides = asides_of("repeat torvin before discharge")
    for cloze in TELLS:
        assert asides.told_by(a_card(cloze)), cloze
    for cloze in READS:
        assert asides.told_by(a_card(cloze)) is None, cloze
    # the fact key says what a card is on where its words do not
    assert asides.told_by(a_card("Torvin: {{c1::at discharge}}.", "torvin/velkaritis/timing"))
    filled = (
        "In velkaritis {{c1::torvin}} is high."  # a key on another thing says nothing of this one
    )
    assert asides.told_by(a_card(filled, "velkaritis/fever/timing")) is None
    assert asides.told_by(dict(a_card(TELLS[0]), item="Q1")) is None  # another patient's


def test_a_card_on_the_use_that_counts_goes_out():
    asides = asides_of(
        "repeat the echocardiogram before discharge", "order an echocardiogram on admission"
    )
    fact = "echocardiography/heart/%s"
    first = a_card("On admission, order an {{c1::echocardiogram}}.", fact % "timing")
    again = a_card("Before discharge, repeat the {{c1::echocardiogram}}.", fact % "repeat")
    assert asides.told_by(first) is None and asides.told_by(again)["id"] == "case.1"
    # the element that joined both is no other use of it
    rubric = [{"element": "a week of rest, and repeat torvin before discharge", "mark": "hit"}]
    rubric[0]["aside"] = "repeat torvin before discharge: helps nobody"
    joined = cme.Asides([{"key": "case", "subtopic": OWN, "rubric": rubric}])
    assert joined.told_by(a_card("After a week of rest, repeat {{c1::torvin}}."))
    # near neither: held, as nobody reads it before the deck
    assert asides.told_by(a_card("Request an {{c1::echocardiogram}}.", fact % "choice"))


def test_the_save_holds_such_a_card_and_names_it(rnd):  # noqa: F811
    from test_cards import card, kit_q, verdicts

    told, reads = "torvin/velkaritis/repeat", "torvin/velkaritis/threshold"
    kit = kit_q(
        card("Q2", told, topic="NEURO-04", cloze=TELLS[0]),
        card("Q2", reads, topic="NEURO-04", cloze=READS[0]),
    )
    answered(rnd, "questions")
    rnd.write("kit_questions.md", kit)
    rnd.write("evidence_questions.md", verdicts(told, reads))
    f = marked(rnd)
    item(f, "Q2")["rubric"][1].update(mark="hit", quote="x", cause=None, aside=PART)
    f["gaps"] = [{"topic": item(f, "Q2")["topic"], "gap": "something else", "source": "graded"}]
    for it in f["items"]:
        it["mastery"] = 4
    rnd.write("round.json", f)
    rnd.write("feedback.md", "Feedback.")
    out = json.loads(rnd.run("save", "--work", rnd.path).stdout)
    doc = session(rnd, out)
    assert [c["fact"] for c in doc["cards"]] == [reads]
    held = [x for x in out["warnings"] if "is held back" in x]
    assert len(held) == 1 and told in held[0] and "repeat torvin before discharge" in held[0]


# an embolism: two actions set aside, two supported ones missed, each with its card. No source says this.
DIMER, AGAIN = "measure D-dimer to confirm the embolism", "repeat CT angiography before discharge"
APIXABAN, FIRST = "start apixaban", "order CT angiography as the first test"
EMBOLISM = {
    "apixaban/embolism/first-line": "When D-dimer is high and CT angiography shows it, the first drug to "
    "give is {{c1::apixaban}}.",
    "apixaban/d-dimer/timing": "Start apixaban {{c1::at once}}, and do CT angiography after it.",
    "embolism/likely/first-test": "The first test to order is {{c1::CT angiography}}.",
    "ct-angiography/embolism/repeat": "Before discharge, repeat {{c1::CT angiography}}.",
    "embolism/evident/workup": "To confirm it, order {{c1::D-dimer}}.",
}
HELD = ["ct-angiography/embolism/repeat", "embolism/evident/workup"]


def embolism(rnd, *facts):  # noqa: F811
    """The round graded with both supported actions missed as facts, and the cards `facts` in its kit."""
    from test_cards import card, kit_q, verdicts

    answered(rnd, "questions")
    cards = [card("Q2", f, topic="NEURO-04", cloze=EMBOLISM[f]) for f in facts]
    rnd.write("kit_questions.md", kit_q(*cards))
    rnd.write("evidence_questions.md", verdicts(*facts))
    f = marked(rnd)
    q2 = item(f, "Q2")
    blank = dict(q2["rubric"][1], cause=None)
    asides = [dict(blank, **dict(ASIDE, element=x)) for x in (DIMER, AGAIN)]
    q2["rubric"] = asides + [dict(blank, **dict(MISSED, element=x)) for x in (APIXABAN, FIRST)]
    error = {"element": "x", "category": "knowledge", "knowledge_type": "missing"}
    error.update(art_domain="MGMT", severity="important")
    q2["coding"]["errors"] = [dict(error), dict(error)]
    for it in f["items"]:
        it["mastery"] = 4 if it is not q2 else 2
    f["gaps"] = [
        {"topic": q2["topic"], "gap": "apixaban first, and CT angiography", "source": "graded"}
    ]
    rnd.write("round.json", f)
    rnd.write("feedback.md", "Feedback.")
    return q2["topic"]


def saved(rnd):  # noqa: F811
    out = json.loads(rnd.run("save", "--work", rnd.path).stdout)
    gaps = rnd.read_json("publish", "data", "state.json")["gaps"]
    return (
        out,
        [c["fact"] for c in session(rnd, out).get("cards") or []],
        [g["topic"] for g in gaps],
    )


def test_the_cards_on_what_was_missed_go_out_beside_what_was_set_aside(rnd):  # noqa: F811
    topic = embolism(rnd, *EMBOLISM)
    out, facts, gaps = saved(rnd)
    assert sorted(facts) == sorted(set(EMBOLISM) - set(HELD))
    held = [x for x in out["warnings"] if "is held back" in x]
    assert len(held) == 2 and all(any(f in x for x in held) for f in HELD)
    # a card of the topic was held, so its gap is kept, and nothing says that the facts go to cards
    assert gaps == [topic] and not [x for x in out["warnings"] if "the facts go" in x]
    # also when the close applies the round again
    rnd.run("answer", "--work", rnd.path, "--part", "reflection", "--text", "skip")
    rnd.write("reflection.json", {"skipped": True})
    rnd.run("close", "--work", rnd.path)
    assert [g["topic"] for g in rnd.read_json("publish", "data", "state.json")["gaps"]] == [topic]


def test_a_gap_goes_to_the_cards_as_before_where_none_was_held(rnd):  # noqa: F811
    embolism(rnd, *sorted(set(EMBOLISM) - set(HELD)))
    out, facts, gaps = saved(rnd)
    assert len(facts) == 3 and gaps == [] and [x for x in out["warnings"] if "the facts go" in x]


def test_a_held_card_without_a_gap_is_said_to_leave_the_learner_with_neither(rnd):  # noqa: F811
    embolism(rnd, *EMBOLISM)
    f = dict(rnd.read_json("round.json"), gaps=[])
    rnd.write("round.json", f)
    assert [x for x in saved(rnd)[0]["warnings"] if "held back and it has no gap" in x]


def test_a_card_as_near_to_what_was_missed_goes_out_with_a_warning(rnd):  # noqa: F811
    fact = "ct-angiography/embolism/choice"
    EMBOLISM_TOO = dict(EMBOLISM, **{fact: "In an embolism, order {{c1::CT angiography}}."})
    rubric = [
        dict(ASIDE, element="CT angiography at discharge"),
        dict(MISSED, element="CT angiography"),
    ]
    said = {"item": "case", "fact": fact, "cloze": EMBOLISM_TOO[fact]}

    def told(mark):
        rows = [rubric[0], dict(rubric[1], **mark)]
        return cme.Asides([{"key": "case", "topic": "RESP-01", "rubric": rows}]).told_by(said)

    assert told({})["doubt"] is True and "doubt" not in told({"mark": "hit"})
    from test_cards import card, kit_q, verdicts

    topic = embolism(rnd, *EMBOLISM)
    f = rnd.read_json("round.json")
    item(f, "Q2")["rubric"] = [dict(r, id="Q2.%d" % n) for n, r in enumerate(rubric, 1)]
    item(f, "Q2")["coding"]["errors"].pop()
    rnd.write("round.json", f)
    rnd.write("kit_questions.md", kit_q(card("Q2", fact, topic=topic, cloze=said["cloze"])))
    rnd.write("evidence_questions.md", verdicts(fact))
    out, facts, _ = saved(rnd)
    assert facts == [fact] and [x for x in out["warnings"] if "is released, as it fits" in x]


def test_a_requested_card_takes_the_place_of_one_held_under_the_same_fact_key(rnd):  # noqa: F811
    from test_cards import card, verdicts

    held = HELD[0]
    embolism(rnd, held)
    assert saved(rnd)[1] == []
    words = "On admission, order {{c1::CT angiography}} as the first test."
    for cloze, there in ((EMBOLISM[held], []), (words, [held])):
        rnd.write(cme.REQUEST_FILE, card("Q2", held, topic="NEURO-04", cloze=cloze))
        rnd.write(cme.REQUEST_EVIDENCE, verdicts(held))
        said, facts, _ = saved(rnd)
        assert facts == there
        assert bool([x for x in said["warnings"] if "the requested card" in x]) == (not there)
    # and after the save, at the close
    os.remove(rnd.p(cme.REQUEST_FILE))
    assert saved(rnd)[1] == []
    rnd.run("answer", "--work", rnd.path, "--part", "reflection", "--text", "skip")
    rnd.write("reflection.json", {"skipped": True})
    rnd.write(cme.REQUEST_FILE, card("Q2", held, topic="NEURO-04", cloze=EMBOLISM[held]))
    out = json.loads(rnd.run("close", "--work", rnd.path).stdout)
    assert [x for x in out["warnings"] if "the requested card" in x and held in x]
    assert not session(rnd, out).get("cards")
    rnd.write(cme.REQUEST_FILE, card("Q2", held, topic="NEURO-04", cloze=words))
    out = json.loads(rnd.run("close", "--work", rnd.path).stdout)
    cards = session(rnd, out)["cards"]
    assert [(c["fact"], c["cloze"]) for c in cards] == [(held, words)]


def test_the_page_shows_no_note_the_examiner_changed(w):
    answer(w, "questions", "case", "final")
    grade(w, {MEASURED: ASIDE})
    draft(w)
    note = cme.parse_blocks(text(w), "draft.md")[0]["case hood"]
    out = save(w, feedback="Feedback.\n\n" + note)
    assert session(w, out)["under_the_hood"]["text"].endswith("a level drawn late reads low.")
    assert any("sent as prepared though it names" in x for x in out["warnings"])
    # a few words changed are enough: most of it is as prepared, and the advice is not
    out = save(w, feedback="Feedback.\n\n" + note.replace("drawn late", "taken late"))
    assert "under_the_hood" not in session(w, out)
    assert any("left out of the page's list" in x for x in out["warnings"])
    assert not any("sent as prepared though it names" in x for x in out["warnings"])
    # with nothing set aside and no `check` line, as before
    grade(w, {})
    draft(w)
    out = save(w, feedback="Feedback.\n\n" + note.replace("drawn late", "taken late"))
    assert "under_the_hood" in session(w, out)


# ---------------------------------------------------------------- rounds and records from before


def test_a_round_prepared_the_older_way_is_marked_and_drafted_alike(rnd):  # noqa: F811
    """A rubric without steps, a block for every mark, no claims first and no bank."""
    answered(rnd, "questions")
    kits(rnd)
    q2 = item(form(rnd), "Q2")
    assert "is not here" in q2["given"]["limits"]["say"]
    f = marked(rnd, q2=("partial", "missed"))
    e = item(f, "Q2")["rubric"][1]
    e.update(asks="action", changes="nothing", without="seen on the scan", cause=None)
    rnd.write("round.json", f)
    out = draft_of(rnd, "questions")
    assert out["points"] == 1 and out["set_aside"] == 1
    with open(rnd.p("draft_questions.md"), encoding="utf-8") as fh:
        said = fh.read()
    assert "Q2.2 missed -->" not in said and "RUBRIC-REASON: CT sensitivity" in said.splitlines()[2]
    assert said.count("RUBRIC-REASON") == 1  # in the list alone


def test_a_form_written_out_before_this_is_saved_without_a_word_on_demands(rnd):  # noqa: F811
    rnd.play_to_feedback()
    out = rnd.save()
    path = next(f["path"] for f in out["files"] if "/sessions/" in f["as"])
    with open(path, encoding="utf-8") as fh:
        assert "demands" not in json.load(fh)


# ---------------------------------------------------------------- the rules, each written once


def reference(name):
    with open(os.path.join(SKILL, "references", name), encoding="utf-8") as fh:
        return " ".join(fh.read().split())


def test_the_examiners_brief_holds_the_rules_once_each():
    every = " ".join(reference(n) for n in ("grading.md", "feedback_live.md", "feedback_guide.md"))
    for rule in ("`changes`", "`--demand`", "`aside`"):
        assert every.count(rule) == 1, rule
    grading, live = reference("grading.md"), reference("feedback_live.md")
    assert "`asks`" in grading and "`without`" in grading and "decides nothing" in grading
    assert "searched for first" in live and "limits for this patient" in live
