"""Feedback fitted to the learner (issues #715, #716). The grading form gives each item the
learner's record on its topic (`given.record`: attempts, the last scores, open gaps, earlier
errors, a pattern in the domain, comfort against mastery, a drill, the review's plan), built from
the ledger alone, and the draft asks for one line tied to it; a first-time topic has neither.
Each miss gets its cause at the marks (coding_cause.md): the draft refuses without one, its live
line names the cause and what the feedback on it holds, and `save` fills a blank error category
from it, keeping the cause given at the marks beside a record coded otherwise."""

import datetime as dt
import json
import os
import sys

import pytest

import examples
from examples import cme
from test_forms import answered, fill, form, item
from test_prepared_feedback import draft, kits, marked, read
from test_two_level import it, record
from test_work_folder import rnd  # noqa: F401  (the fixture)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCES = os.path.join(ROOT, "plugins", "clinical-cme", "skills", "clinical-cme", "references")
DAY = dt.date(2026, 11, 1)
ELEMENT = "Chose iron before checking ferritin; the reason given was the MCV alone"


def err(category, **extra):
    return dict(
        {"element": ELEMENT, "category": category, "art_domain": "TEST", "severity": "important"},
        **extra,
    )


def with_history(st):
    """A learner who answered HEME-01 twice (a sure synthesis miss, then a numeric one), with
    synthesis errors in two other HEME topics, an open gap on HEME-01, comfort 5, a drill and a
    review plan that names the topic."""
    record(
        st,
        dt.date(2026, 9, 1),
        it(
            "HEME-01",
            mastery=2,
            typ="focused",
            confidence="sure",
            coding={"art": {"TEST": 1}, "errors": [err("synthesis")]},
        ),
        it(
            "HEME-02",
            mastery=1,
            correct=False,
            confidence="sure",
            coding={"errors": [err("synthesis", element="x")]},
        ),
        gaps=[{"topic": "HEME-01", "gap": "Ferritin before iron on a PPI", "source": "graded"}],
    )
    record(
        st,
        dt.date(2026, 10, 1),
        it(
            "HEME-01",
            mastery=3,
            typ="focused",
            coding={
                "art": {"TEST": 1},
                "errors": [
                    err("knowledge", knowledge_type="numeric", element="Ferritin cut-off as 100")
                ],
            },
        ),
        it(
            "HEME-03",
            mastery=4,
            typ="focused",
            coding={"art": {"MGMT": 1}, "errors": [err("synthesis", element="y")]},
        ),
    )
    st["topics"]["HEME-01"]["comfort"] = 5
    st["drills"] = [
        {"code": "category:synthesis", "description": "d", "until": "2027-01-01"},
    ]
    st["reviews"] = [{"date": "2026-10-15", "change_plan": ["Re-test HEME-01 thresholds weekly"]}]
    return st


# ---------------------------------------------------------------- #715: the learner's record


def test_a_topic_never_answered_has_no_record():
    st = examples.load_ledger("fresh")
    assert cme.learner_record(st, {"topic": "HEME-01"}, DAY) is None
    with_history(st)
    assert cme.learner_record(st, {"topic": "CARD-01"}, DAY) is None


def test_the_record_states_only_what_the_ledger_holds():
    st = with_history(examples.load_ledger("fresh"))
    rec = cme.learner_record(st, {"topic": "HEME-01", "retests": "G0001"}, DAY)
    t = st["topics"]["HEME-01"]
    gap = next(g for g in st["gaps"] if g["topic"] == "HEME-01")
    assert rec["attempts"] == t["attempts"] == 2
    assert rec["history"] == ["%s: %s, %s" % (r[0], r[1], r[3]) for r in t["history"]]
    assert rec["gaps"] == ["G0001, opened 2026-09-01, retested by this item: " + gap["gap"]]
    # the last errors coded on this topic, newest first, with their session and date
    assert rec["errors"] == [
        "S0002, 2026-10-01: knowledge:numeric at TEST: Ferritin cut-off as 100",
        "S0001, 2026-09-01: synthesis at TEST: " + ELEMENT,
    ]
    # the domain's pattern: synthesis in 3 of its 4 errors coded (the threshold is 3)
    assert rec["pattern"] == [
        "synthesis in 3 of the last 4 errors coded in HEME",
        "sure and wrong in 2 of the last 4 items in HEME",  # the threshold is 2 of the last 6
    ]
    assert rec["comfort"] == "rated 5, scored %s" % t["mastery"]
    assert (
        rec["drill"] == "category:synthesis" and rec["plan"] == "Re-test HEME-01 thresholds weekly"
    )
    # an item that does not retest the gap is not said to
    other = cme.learner_record(st, {"topic": "HEME-01"}, DAY)
    assert "retested" not in json.dumps(other)


def test_a_pattern_below_its_threshold_a_drill_ended_and_close_comfort_are_left_out():
    st = with_history(examples.load_ledger("fresh"))
    st["sessions"][-1]["items"][1]["coding"]["errors"] = []  # 2 synthesis errors of 3: below
    st["sessions"][0]["items"][1]["confidence"] = "unsure"  # 1 sure and wrong: below
    st["drills"][0]["until"] = "2026-10-31"
    st["topics"]["HEME-01"]["comfort"] = 4
    st["reviews"][0]["change_plan"] = ["Cardiology twice a month"]
    rec = cme.learner_record(st, {"topic": "HEME-01"}, DAY)
    assert set(rec) == {"attempts", "history", "gaps", "errors"}


def test_the_record_is_held_to_its_size_dropping_the_least_first(monkeypatch):
    st = with_history(examples.load_ledger("fresh"))
    full = cme.learner_record(st, {"topic": "HEME-01", "retests": "G0001"}, DAY)
    assert len(json.dumps(full, ensure_ascii=False)) <= cme.RECORD_MAX
    forms = sys.modules[cme.learner_record.__module__]
    monkeypatch.setattr(forms, "RECORD_MAX", 450)
    rec = cme.learner_record(st, {"topic": "HEME-01", "retests": "G0001"}, DAY)
    assert len(json.dumps(rec, ensure_ascii=False)) <= 450
    assert not {"plan", "drill", "comfort"} & set(rec) and rec["gaps"] == full["gaps"]


def test_the_form_and_the_draft_carry_the_record_and_a_first_topic_has_neither(rnd):
    rnd.forget_job()
    rnd.write_ledger(with_history(rnd.read_ledger()))
    answered(rnd, "questions")
    f = form(rnd)
    q1, q2 = item(f, "Q1"), item(f, "Q2")
    assert q1["given"]["record"]["attempts"] == 2  # HEME-01
    assert "record" not in (q2.get("given") or {})  # NEURO-04: never answered
    kits(rnd)
    marked(rnd)
    draft(rnd, "questions")
    text = read(rnd, "draft_questions.md")
    assert text.count("[live: the record line") == 1
    notes = text.split("<!-- notes: record, Q1 -->\n")[1].split("\n")[0]
    assert json.loads(notes) == q1["given"]["record"]
    assert text.index("<!-- notes: record, Q1 -->") < text.index("**Q2 (focused)**")
    # `save` takes it off with the rest of `given`
    rnd.write("round.json", fill(form(rnd)))
    rnd.write("feedback.md", "Feedback, as sent")
    assert rnd.run_json("--today", "2026-11-01", "save", "--work", rnd.path)["ok"]
    assert "given" not in json.dumps(rnd.read_json("record.json"))


# ---------------------------------------------------------------- #716: the cause at the marks


def test_the_form_asks_for_a_cause_with_each_mark(rnd):
    answered(rnd, "questions")
    f = form(rnd)
    assert f["_form"]["codes"]["cause"] == list(cme.CAUSES)
    assert cme.CAUSES[:4] == tuple("knowledge:" + t for t in cme.KNOWLEDGE_TYPES)
    assert set(cme.CAUSES[4:]) == set(cme.ERROR_CATEGORIES) - {"knowledge"}
    assert item(f, "Q1")["cause"] is None and all(
        e["cause"] is None for e in item(f, "Q2")["rubric"]
    )
    assert any("`cause`" in line for line in f["_form"]["how"])


@pytest.mark.parametrize("where", ["element", "mcq"])
def test_the_draft_refuses_a_miss_without_its_cause(rnd, where):
    answered(rnd, "questions")
    kits(rnd)
    f = marked(rnd, q1=(False, "sure") if where == "mcq" else (True, "sure"))
    target = item(f, "Q1") if where == "mcq" else item(f, "Q2")["rubric"][1]
    target["cause"] = None
    rnd.write("round.json", f)
    out = draft(rnd, "questions", ok=False)
    assert "the `cause` of %s" % ("Q1" if where == "mcq" else "Q2.2") in out["error"]
    target["cause"] = "a guess"  # not a cause
    rnd.write("round.json", f)
    assert "the `cause` of" in draft(rnd, "questions", ok=False)["error"]
    target["cause"] = "synthesis"
    rnd.write("round.json", f)
    assert draft(rnd, "questions")["ok"]


def test_each_cause_gets_its_line_and_only_a_rule_not_known_is_taught_again(rnd):
    answered(rnd, "questions")
    kits(rnd)
    f = marked(rnd, q1=(False, "sure"), q2=("partial", "missed"))
    item(f, "Q1")["cause"] = "slip"
    item(f, "Q2")["rubric"][0]["cause"] = "knowledge:missing"
    item(f, "Q2")["rubric"][1]["cause"] = "synthesis"
    rnd.write("round.json", f)
    draft(rnd, "questions")
    text = read(rnd, "draft_questions.md")
    assert (
        "[live: Q1 (wrong), cause slip: the feedback on it holds one line naming the slip" in text
    )
    assert (
        "[live: Q2.1 (partial), cause knowledge:missing: the feedback on it holds what the "
        "answer lacked]" in text
    )
    line = (
        "[live: Q2.2 (missed), cause synthesis: the feedback on it holds %s; the block"
        % (cme.CAUSE_FEEDBACK["synthesis"])
    )
    assert line in text and text.index(line) < text.index("<!-- block: Q2.2 missed -->")
    assert "cause" not in text.split("**Q2 (focused)**")[0].split("**Q1**")[0]  # not in the reveal


def test_the_cause_table_the_draft_follows_is_the_examiners():
    with open(os.path.join(REFERENCES, "feedback_live.md"), encoding="utf-8") as fh:
        live = fh.read()
    table = live.split("| Cause | The feedback holds |")[1].split("\n\n")[0]
    assert set(cme.CAUSE_FEEDBACK) == set(cme.CAUSES)
    for cause, holds in cme.CAUSE_FEEDBACK.items():
        row = next(r for r in table.splitlines() if "`%s`" % cause in r)
        assert holds in row, cause
    with open(os.path.join(REFERENCES, "coding_cause.md"), encoding="utf-8") as fh:
        rules = fh.read()
    assert all("`%s`" % c in rules for c in cme.ERROR_CATEGORIES + cme.KNOWLEDGE_TYPES)
    with open(os.path.join(REFERENCES, "coding.md"), encoding="utf-8") as fh:
        assert "Synthesis needs evidence" not in fh.read()  # moved, not copied


def test_save_fills_a_blank_category_from_the_cause_and_keeps_a_changed_mind(rnd):
    answered(rnd, "questions", "case", "final")
    f = fill(form(rnd))
    q2 = item(f, "Q2")
    q2["rubric"][0].update(mark="missed", cause="knowledge:numeric")
    q2["rubric"][1].update(mark="partial", cause="synthesis")
    q2["coding"]["errors"] = [
        {"element": "threshold", "art_domain": "TEST", "severity": "important"},
        {
            "element": "the turn",
            "category": "knowledge",
            "knowledge_type": "missing",
            "art_domain": "TEST",
            "severity": "minor",
        },
    ]
    q1 = item(f, "Q1")
    q1.update(correct=False, mastery=1, cause="data_gathering")
    q1["coding"]["errors"] = [{"element": "letter", "severity": "minor"}]
    rnd.write("round.json", f)
    rnd.write("feedback_questions.md", "Feedback on the questions, as sent")
    rnd.write("stage2.md", "Stage 2")
    rnd.write("feedback.md", "Final feedback, as sent")
    out = rnd.run_json("--today", "2026-11-01", "save", "--work", rnd.path)
    assert not [w for w in out["warnings"] if "category" in w or "knowledge_type" in w]
    rec = rnd.read_json("record.json")
    e1, e2 = item(rec, "Q2")["coding"]["errors"]
    assert (e1["category"], e1["knowledge_type"]) == ("knowledge", "numeric")
    assert (e2["category"], e2["knowledge_type"]) == ("knowledge", "missing")  # the record wins
    assert item(rec, "Q2")["rubric"][1]["cause"] == "synthesis"  # and the mark's cause is kept
    assert "cause" not in item(rec, "case")["rubric"][0]  # a hit's null cause is taken off
    assert item(rec, "Q1")["coding"]["errors"][0]["category"] == "data_gathering"


def test_an_unknown_cause_is_warned_at_the_save(rnd):
    answered(rnd, "questions", "case", "final")
    f = fill(form(rnd))
    item(f, "Q2")["rubric"][0].update(mark="missed", cause="bad luck")
    item(f, "Q2")["coding"]["errors"] = [err("knowledge", knowledge_type="missing")]
    rnd.write("round.json", f)
    rnd.write("feedback_questions.md", "Feedback on the questions, as sent")
    rnd.write("stage2.md", "Stage 2")
    rnd.write("feedback.md", "Final feedback, as sent")
    out = rnd.run_json("--today", "2026-11-01", "save", "--work", rnd.path)
    assert any(w.startswith("Q2: cause 'bad luck' unknown") for w in out["warnings"])
