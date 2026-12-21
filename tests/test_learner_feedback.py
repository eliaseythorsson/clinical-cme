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
from test_keys import Q_KEYS
from test_prepared_feedback import draft, kits, marked, read
from test_two_level import it, record
from test_work_folder import rnd  # noqa: F401  (the fixture)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCES = os.path.join(ROOT, "plugins", "clinical-cme", "skills", "clinical-cme", "references")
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
    assert cme.learner_record(st, {"topic": "HEME-01"}) is None
    with_history(st)
    assert cme.learner_record(st, {"topic": "CARD-01"}) is None


def test_the_record_states_only_what_the_ledger_holds():
    st = with_history(examples.load_ledger("fresh"))
    rec = cme.learner_record(st, {"topic": "HEME-01", "retests": "G0001"}, "category:synthesis")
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
    other = cme.learner_record(st, {"topic": "HEME-01"})
    assert "retested" not in json.dumps(other)


def test_a_pattern_below_its_threshold_close_comfort_and_no_drill_are_left_out():
    st = with_history(examples.load_ledger("fresh"))
    st["sessions"][-1]["items"][1]["coding"]["errors"] = []  # 2 synthesis errors of 3: below
    st["sessions"][0]["items"][1]["confidence"] = "unsure"  # 1 sure and wrong: below
    st["topics"]["HEME-01"]["comfort"] = 4
    st["reviews"][0]["change_plan"] = ["Cardiology twice a month"]
    # an active drill in the ledger is not this item's: only the plan's drill on it is given
    rec = cme.learner_record(st, {"topic": "HEME-01"})
    assert set(rec) == {"attempts", "history", "gaps", "errors"}


def test_a_knowledge_pattern_counts_by_its_type():
    st = with_history(examples.load_ledger("fresh"))
    for sess in st["sessions"]:
        for one in sess["items"]:
            for e in one["coding"]["errors"]:
                e.update(category="knowledge", knowledge_type="numeric")
    lines = cme.domain_pattern(st, "HEME")
    assert lines[0] == "knowledge:numeric in 4 of the last 4 errors coded in HEME"


@pytest.mark.parametrize(
    "line, named",
    [
        ("Re-test HEME-01 thresholds weekly", True),
        ("Anemia workup (inpatient): say the threshold first", True),  # the topic's label
        ("Haematology twice a month", False),  # not this blueprint's name for the domain
        ("Theme: HEMEX drills", False),  # a code inside a word
        ("Re-test HEME-012 next", False),  # another topic's id that begins with this one's
        ("HEME thresholds weekly", False),  # the bare domain code is not matched
    ],
)
def test_the_review_plan_line_names_the_topic_in_whole_words(line, named):
    st = with_history(examples.load_ledger("fresh"))
    st["reviews"][0]["change_plan"] = [line]
    rec = cme.learner_record(st, {"topic": "HEME-01"})
    assert ("plan" in rec) is named, line


def test_a_short_domain_code_is_not_found_inside_words():
    st = with_history(examples.load_ledger("fresh"))
    for t in st["topics"].values():
        t["domain"] = "ID"  # a two-letter code: "Consider", "Video"
    st["reviews"][0]["change_plan"] = ["Consider a video on ID topics", "Give ID more weight"]
    assert "plan" not in cme.learner_record(st, {"topic": "HEME-01"})


def test_blinding_no_drill_but_the_items_own_and_only_the_retested_gap_before_the_case():
    st = with_history(examples.load_ledger("fresh"))
    assert "drill" not in cme.learner_record(st, {"topic": "HEME-01"})
    on_it = cme.learner_record(st, {"topic": "HEME-01"}, "bias:anchoring")
    assert on_it["drill"] == "bias:anchoring"
    # with a case still to come, an open gap the item does not retest is not listed
    assert "gaps" not in cme.learner_record(st, {"topic": "HEME-01"}, retested_only=True)
    kept = cme.learner_record(st, {"topic": "HEME-01", "retests": "G0001"}, retested_only=True)
    assert [g.split(",")[0] for g in kept["gaps"]] == ["G0001"]
    headers = {
        "Q1": {"type": "mcq", "topic": "HEME-01"},
        "Q2": {"type": "focused", "topic": "NEURO-04"},
        "Q3": {"type": "focused", "topic": "HEME-01"},
    }
    plan = {"items": [{"slot": "focused", "topic": "HEME-01", "drill": {"code": "bias:x"}}]}
    assert cme.plan_drills(plan, headers) == {"Q3": "bias:x"}
    plan["items"][0]["topic"] = "GEN-01"  # no focused item on its topic: the first one
    assert cme.plan_drills(plan, headers) == {"Q2": "bias:x"}
    assert cme.plan_drills({"items": [{"slot": "case", "drill": {"code": "c"}}]}, headers) == {}


def test_the_questions_form_with_a_case_to_come_lists_only_the_retested_gap(rnd):
    rnd.forget_job()
    rnd.write_ledger(with_history(rnd.read_ledger()))
    answered(rnd, "questions", questions=Q_KEYS.replace("retests: G0001\n", ""))
    rec = item(form(rnd), "Q1")["given"]["record"]
    assert "gaps" not in rec and "drill" not in rec and rec["attempts"] == 2


def test_the_record_is_held_to_its_size_dropping_the_least_first(monkeypatch):
    st = with_history(examples.load_ledger("fresh"))
    full = cme.learner_record(st, {"topic": "HEME-01", "retests": "G0001"}, "category:synthesis")
    assert len(json.dumps(full, ensure_ascii=False)) <= cme.RECORD_MAX
    forms = sys.modules[cme.learner_record.__module__]
    monkeypatch.setattr(forms, "RECORD_MAX", 450)
    rec = cme.learner_record(st, {"topic": "HEME-01", "retests": "G0001"}, "category:synthesis")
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
    target["cause"] = "synthesis"  # a synthesis (or slip) says where the knowledge was shown
    rnd.write("round.json", f)
    assert (
        "a `note` quoting where the knowledge was shown"
        in draft(rnd, "questions", ok=False)["error"]
    )
    target["note"] = "named the CT window in Q1"
    rnd.write("round.json", f)
    assert draft(rnd, "questions")["ok"]
    target["cause"] = "data_gathering"  # any other cause needs no note
    target["note"] = ""
    rnd.write("round.json", f)
    assert draft(rnd, "questions")["ok"]


def test_each_cause_gets_its_line_and_only_a_rule_not_known_is_taught_again(rnd):
    answered(rnd, "questions")
    kits(rnd)
    f = marked(rnd, q1=(False, "sure"), q2=("partial", "missed"))
    item(f, "Q1").update(cause="slip", note="gave the right dose in Q2")
    item(f, "Q2")["rubric"][0]["cause"] = "knowledge:missing"
    item(f, "Q2")["rubric"][1].update(cause="synthesis", note="stated the CT window")
    rnd.write("round.json", f)
    draft(rnd, "questions")
    text = read(rnd, "draft_questions.md")
    assert (
        "[live: Q1 (wrong), cause slip: the feedback on it holds one line naming the slip and "
        "stating the right value or step, the block dropped]" in text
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
    reveal = text.split("**Q1**")[0].split("-->", 1)[1]  # after the draft's own first line
    assert "cause" not in reveal
    # a miss before a partial: Q2.2 is point ①, and each step sends to its point (#749)
    assert (
        "[live: point ① of Q2 (Q2.2 missed)" in text
        and "[live: point ② of Q2 (Q2.1 partial)" in text
    )
    assert text.index("[live: point ① of Q2") < text.index("[live: point ② of Q2")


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
    assert "Synthesis and slip need evidence the knowledge was there" in rules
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


def saved_q2(rnd, rubric, errors):
    """Save a round whose Q2 has these marks and causes and these error records; its record."""
    answered(rnd, "questions", "case", "final")
    f = fill(form(rnd))
    q2 = item(f, "Q2")
    for e, (mark, cause) in zip(q2["rubric"], rubric):
        e.update(mark=mark, cause=cause)
    q2["coding"]["errors"] = errors
    rnd.write("round.json", f)
    rnd.write("feedback_questions.md", "Feedback on the questions, as sent")
    rnd.write("stage2.md", "Stage 2")
    rnd.write("feedback.md", "Final feedback, as sent")
    rnd.run_json("--today", "2026-11-01", "save", "--work", rnd.path)
    return item(rnd.read_json("record.json"), "Q2")


def bare(element):
    return {"element": element, "art_domain": "TEST", "severity": "minor"}


def test_mismatched_counts_fill_nothing(rnd):
    q2 = saved_q2(
        rnd,
        [("missed", "knowledge:numeric"), ("partial", "data_gathering")],
        [bare("a"), bare("b"), bare("c")],  # three records for two short elements
    )
    assert all("category" not in e for e in q2["coding"]["errors"])


def test_a_hits_stray_cause_shifts_nothing_and_a_knowledge_record_takes_its_type(rnd):
    q2 = saved_q2(
        rnd,
        [("hit", "slip"), ("missed", "knowledge:outdated")],  # a stray cause on the hit
        [dict(bare("b"), category="knowledge")],  # coded knowledge, its type left blank
    )
    (e,) = q2["coding"]["errors"]
    assert (e["category"], e["knowledge_type"]) == ("knowledge", "outdated")


def test_claims_first_the_teaching_line_defers_to_the_cause(tmp_path):
    from test_claims_partial import prepared_claims_first, with_teaching
    from test_prepared_feedback import KIT_CASE, KIT_QUESTIONS
    from test_work_folder import Round

    w = Round(tmp_path).setup(config={"claims_first": True})
    answered(w, "questions")
    w.write("kit_questions.md", with_teaching(KIT_QUESTIONS))
    w.write("kit_case.md", KIT_CASE)
    prepared_claims_first(w)
    f = marked(w, q1=(False, "sure"), q2=("hit", "missed"))
    item(f, "Q1").update(cause="slip", note="the right value in Q2")
    item(f, "Q2")["rubric"][1].update(cause="synthesis", note="stated the CT window")
    w.write("round.json", f)
    draft(w, "questions")
    text = read(w, "draft_questions.md")
    for where, mark in (("Q1", "missed"), ("Q2.2", "missed")):
        line = cme.TEACH_LIVE % (mark, where, cme.TEACH_BY_CAUSE)
        assert "[live: %s]" % line in text, where
    # an element answered well has its step line: no teaching block, no line to write from (#749)
    assert "<!-- block: Q2.1 teach -->" not in text and "on Q2.1:" not in text
    assert "for a miss the full briefing" not in text


DRILL_KEYS = """<!-- key: Q1 -->
type: mcq
topic: HEME-01
label: Iron deficiency anaemia
reason: due
stem_summary: Microcytic anaemia, which test first
<!-- /key -->
Correct: B.

<!-- key: Q2 -->
type: focused
topic: HEME-01
label: Iron deficiency anaemia
reason: due
aspect: testing
stem_summary: Ferritin borderline, what next
<!-- /key -->
Best answer: iron studies.
<!-- rubric: Q2 -->
- RUBRIC-A: iron studies
<!-- /rubric -->

<!-- key: Q3 -->
type: focused
topic: HEME-03
label: Haemolysis
reason: due
aspect: management
stem_summary: Haemolysis on a new drug, what now
<!-- /key -->
Best answer: stop the drug.
<!-- rubric: Q3 -->
- RUBRIC-B: stop the drug
<!-- /rubric -->

<!-- present: questions -->
Q1. stem ... A B C
Question 2 — focused. stem
Question 3 — focused. stem
<!-- /present -->
"""


def test_the_form_gives_the_plans_drill_on_its_own_item_only(rnd):
    """Blinding, end to end: the plan's drill sits on Q3, so Q2's record (same domain, its own
    record) has no `drill`; giving every item the round's drill fails here."""
    rnd.forget_job()
    rnd.write_ledger(with_history(rnd.read_ledger()))
    rnd.start()
    plan = rnd.read_json("plan.json")
    plan["items"] = [{"slot": "focused", "topic": "HEME-03", "drill": {"code": "bias:anchoring"}}]
    rnd.write("plan.json", plan)
    rnd.write("sealed_questions.md", DRILL_KEYS)
    rnd.answer("questions", "Q1 B sure\nQ2: iron studies\nQ3: stop it")
    f = form(rnd)
    q1, q2, q3 = (item(f, k)["given"]["record"] for k in ("Q1", "Q2", "Q3"))
    assert q3["drill"] == "bias:anchoring"
    assert "drill" not in q1 and "drill" not in q2 and q2["attempts"] == 2
    assert f["drill"] == {"code": "bias:anchoring", "result": None}
