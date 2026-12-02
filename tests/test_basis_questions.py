"""Issue #112 (ADR 0017, rule 14): basis questions. About one round in five the plan turns one focused
question into a question on the basis of its decision: drawn with the plan's own seeded generator
(p = 0.2), never in two rounds in a row, unannounced, replacing an item (no extra item, no extra
time). The author may skip it when no item fits; the round then owes one and the next eligible round
has one for certain. Graded like a focused question; a miss is a gap on the item's clinical topic.
A round with a basis question has no Under the hood note; one whose author skips it has no basis
question after all, so it has its note as any round does."""

import copy
import json

import examples
from examples import cme, maintain
from test_forms import answered, fill, finish, form, item
from test_keys import CASE_KEY, Q_KEYS
from test_work_folder import rnd  # noqa: F401  (the fixture)

DAY = examples.dt.date(2026, 11, 20)
MIX = {"mcqs": 1, "focused": 2, "case": True}  # two focused questions to choose from


def ledger():
    st = examples.load_ledger("fresh")
    st["config"].update(MIX)
    return st


def plan(st, seed, **opts):
    return cme.plan_round(st, dict(opts, seed=seed), DAY)


def with_sessions(st, *records):
    """The ledger with one recorded round per `records` entry, each with that `basis` record (or none)."""
    st = copy.deepcopy(st)
    for n, b in enumerate(records, 1):
        s = {"id": "S%04d" % n, "date": "2026-11-%02d" % n, "items": [], "topics": []}
        if b is not None:
            s["basis"] = b
        st["sessions"].append(s)
    return st


CHANCE_SKIPPED = {"why": "chance", "asked": False}
CHANCE_ASKED = {"why": "chance", "asked": True}
MADE_UP = {"why": "make_up", "asked": True}
MAKE_UP_SKIPPED = {"why": "make_up", "asked": False}


# ---------------------------------------------------------------- selection: seeded, p = 0.2


def test_the_draw_is_seeded_and_about_one_round_in_five():
    st = ledger()
    drawn = [s for s in range(1000) if plan(st, s)["basis_question"]]
    assert 0.16 <= len(drawn) / 1000.0 <= 0.24
    # the same seed gives the same plan, basis question included
    for s in drawn[:5] + [s for s in range(20) if s not in drawn][:5]:
        assert plan(st, s) == plan(st, s)
    assert all(plan(st, s)["basis_question"]["why"] == "chance" for s in drawn[:20])


def test_the_draw_comes_last_so_the_rest_of_the_plan_is_unchanged(monkeypatch):
    """The basis question replaces an item: same items, same counts, same minutes as without it."""
    st = ledger()
    s = next(s for s in range(100) if plan(st, s)["basis_question"])
    with_basis = plan(st, s)
    monkeypatch.setattr(cme, "BASIS_CHANCE", 0.0)
    without = plan(st, s)
    assert without["basis_question"] is None
    for k in ("counts", "estimated_minutes", "presentation_order"):
        assert with_basis[k] == without[k]
    strip = lambda p: [{k: v for k, v in c.items() if k != "basis_candidate"} for c in p["items"]]
    assert strip(with_basis) == strip(without)


def test_a_round_with_a_basis_question_has_no_under_the_hood_note_and_marks_its_candidates():
    st = ledger()
    p = plan(st, next(s for s in range(100) if plan(st, s)["basis_question"]))
    assert p["under_the_hood"] is False
    assert set(p["basis_question"]) == {"why", "how"}
    marked = [c for c in p["items"] if c.get("basis_candidate")]
    assert marked and all(
        c["slot"] == "focused" and not c.get("drill") and not c.get("retest_gap") for c in marked
    )
    q = plan(st, next(s for s in range(100) if not plan(st, s)["basis_question"]))
    assert q["under_the_hood"] is True and q["basis_question"] is None
    assert not any(c.get("basis_candidate") for c in q["items"])
    assert cme.under_the_hood_this_round(st, [], None) is True
    assert cme.under_the_hood_this_round(st, [], {"why": "chance"}) is False


def test_a_round_without_a_focused_question_to_turn_has_none_and_draws_nothing():
    st = ledger()
    assert not any(plan(st, s, focused=0)["basis_question"] for s in range(200))
    # an item with a drill or a gap to retest is not a candidate
    items = [
        {"slot": "focused", "drill": {"code": "x"}},
        {"slot": "focused", "retest_gap": {"id": "G0001"}},
        {"slot": "mcq"},
        {"slot": "case"},
    ]
    assert cme.basis_candidates(items) == [] and not cme.basis_question_eligible(st, items)
    assert cme.basis_candidates(items + [{"slot": "focused"}]) == [{"slot": "focused"}]


# ---------------------------------------------------------------- never twice, and the make-up


def test_never_in_two_rounds_in_a_row():
    st = with_sessions(ledger(), CHANCE_ASKED)
    assert not any(plan(st, s)["basis_question"] for s in range(300))
    # also after a make-up asked, and with one still owed
    owed = with_sessions(ledger(), CHANCE_SKIPPED, CHANCE_SKIPPED, MADE_UP)
    assert cme.basis_owed(owed) == 1 and not any(plan(owed, s)["basis_question"] for s in range(50))
    # the round after a round without one may have one again
    st = with_sessions(ledger(), CHANCE_ASKED, None)
    assert any(plan(st, s)["basis_question"] for s in range(50))


def test_a_skipped_basis_question_is_made_up_at_the_next_eligible_round():
    st = with_sessions(ledger(), CHANCE_SKIPPED)
    assert cme.basis_owed(st) == 1
    for s in range(30):
        assert plan(st, s)["basis_question"]["why"] == "make_up"
    # not in a round that cannot have one: the debt waits
    assert not any(plan(st, s, focused=0)["basis_question"] for s in range(30))
    # paid back once asked; a make-up skipped still owes
    assert cme.basis_owed(with_sessions(ledger(), CHANCE_SKIPPED, MADE_UP)) == 0
    assert cme.basis_owed(with_sessions(ledger(), CHANCE_SKIPPED, MAKE_UP_SKIPPED)) == 1
    assert (
        cme.basis_owed(with_sessions(ledger(), CHANCE_SKIPPED, None, MAKE_UP_SKIPPED, MADE_UP)) == 0
    )
    # a round drawn by chance and asked changes nothing; at most two are owed
    assert cme.basis_owed(with_sessions(ledger(), CHANCE_ASKED, None, CHANCE_ASKED)) == 0
    assert cme.basis_owed(with_sessions(ledger(), *[CHANCE_SKIPPED] * 5)) == cme.BASIS_OWED_MAX == 2
    # sessions of an earlier period count too
    st = with_sessions(ledger(), CHANCE_SKIPPED)
    st["previous"], st["sessions"] = st["sessions"], []
    assert cme.basis_owed(st) == 1


# ---------------------------------------------------------------- unannounced

BASIS_KEYS = Q_KEYS.replace("aspect: testing\n", "aspect: testing\nbasis: yes\n")


def basis_plan(rnd, why="chance"):
    """Give the started round's plan a basis question, as the draw would."""
    p = rnd.read_json("plan.json")
    p["basis_question"], p["under_the_hood"] = {"why": why, "how": "…"}, False
    rnd.write("plan.json", p)
    return p


def test_nothing_the_learner_sees_says_basis(rnd):
    st = rnd.read_ledger()
    st["config"].update(MIX)
    rnd.write_ledger(st)
    seed = next(
        s
        for s in range(100)
        if cme.plan_round(cme.make_current(st), {"seed": s}, examples.dt.date(2026, 11, 1))[
            "basis_question"
        ]
    )
    out = rnd.run(
        "--today",
        "2026-11-01",
        "start",
        "--work",
        rnd.path,
        "--store",
        rnd.store(),
        "--seed",
        str(seed),
    ).stdout
    assert rnd.read_json("plan.json")["basis_question"]  # the author's plan has it
    assert "basis_question" not in out and "basis_candidate" not in out
    assert "basis" not in json.dumps(json.loads(out).get("opening") or "").lower()
    assert (
        "basis" not in json.dumps(cme.plan_summary(rnd.read_json("plan.json"), "plan.json")).lower()
    )
    # `present` prints the stem only; the lint refuses a stem that names the kind of question
    rnd.write("sealed_questions.md", BASIS_KEYS)
    shown = rnd.run("present", "--work", rnd.path, "--block", "questions").stdout
    assert "basis" not in shown.lower()
    announced = BASIS_KEYS.replace(
        "Question 2 — focused. stem", "Question 2 — basis question. stem"
    )
    assert any(
        "unannounced" in p
        for p in cme.basis_problems(
            {"sealed_questions.md": announced}, {"basis_question": {"why": "chance"}}
        )
    )
    assert cme.internal_terms("This basis question asked how the analyser counts.") == [
        "basis question"
    ]


# ---------------------------------------------------------------- the lint (rule 14)

PLANNED = {"basis_question": {"why": "chance", "how": "…"}}
SKIP = "## Basis question\n- none: SEALED no item turns on a mechanism\n"


def lint(sealed, kit="## Q1\n## Q2\n", plan=PLANNED):
    files = {"sealed_questions.md": sealed}
    if kit is not None:
        files["kit_questions.md"] = kit
    return cme.basis_problems(files, plan)


def test_the_lint_wants_the_basis_question_or_the_skip_never_both():
    assert lint(BASIS_KEYS) == []
    assert lint(Q_KEYS, "## Q1\n## Q2\n" + SKIP) == []
    neither = lint(Q_KEYS)
    assert len(neither) == 1 and "the plan asks for a basis question" in neither[0]
    both = lint(BASIS_KEYS, "## Q1\n## Q2\n" + SKIP)
    assert len(both) == 1 and "keep one of the two" in both[0]
    # the questions written first (Parts: questions): the kit may still bring the skip
    assert lint(Q_KEYS, kit=None) == []
    two = BASIS_KEYS.replace("stem_summary: Microcytic", "basis: yes\nstem_summary: Microcytic")
    assert any("not a field of a mcq header" in p for p in cme.parse_key_headers(two)[1])
    retest = BASIS_KEYS.replace("aspect: testing\n", "aspect: testing\nretests: G0002\n")
    assert any("does not retest a gap" in p for p in lint(retest))
    for p in neither + both:  # names no content
        assert "SEALED" not in p and "RUBRIC" not in p


def test_no_basis_question_where_the_plan_has_none():
    for plan in ({"basis_question": None}, {}, None):
        assert any("this round has no basis question" in p for p in lint(BASIS_KEYS, plan=plan))
        assert any(
            "section 'Basis question' in a round without one" in p
            for p in lint(Q_KEYS, "## Q1\n## Q2\n" + SKIP, plan=plan)
        )
        assert lint(Q_KEYS, plan=plan) == []
    bad = Q_KEYS.replace("aspect: testing\n", "aspect: testing\nbasis: maybe\n")
    assert any("'basis' is 'yes'" in p for p in cme.parse_key_headers(bad)[1])
    # the header field is in the rule 9 table, for focused questions only
    assert "| `basis` | – | optional | – |" in maintain.key_header_table()


def test_finish_prepare_lints_a_whole_round_with_a_basis_question():
    st = ledger()
    p = plan(st, next(s for s in range(100) if plan(st, s)["basis_question"]))
    files = examples.sealed_files(st, p)
    assert cme.kit_problems(files, p) == []
    assert "basis: yes" in files["sealed_questions.md"] and "## Under the hood" not in json.dumps(
        files
    )
    files["sealed_questions.md"] = files["sealed_questions.md"].replace("basis: yes\n", "")
    assert any("the plan asks for a basis question" in x for x in cme.kit_problems(files, p))


# ---------------------------------------------------------------- grading: a miss is a gap on the clinical tag


def missed(f, kid):
    it = item(f, kid)
    for e in it["rubric"]:
        e["mark"], e["quote"] = "missed", ""
    it["mastery"], it["confidence"] = 2, "unsure"
    it["coding"]["errors"] = [
        {
            "element": "the basis",
            "category": "knowledge",
            "knowledge_type": "missing",
            "severity": "important",
        }
    ] * len(it["rubric"])
    return f


def saved_ledger(rnd):
    rnd.publish()
    return rnd.read_ledger()


def test_a_missed_basis_question_is_graded_like_a_focused_question_and_opens_a_gap_on_its_topic(
    rnd,
):
    answered(rnd, "questions", "case", "final", questions=BASIS_KEYS)
    basis_plan(rnd)
    f = form(rnd)
    q2 = item(f, "Q2")
    assert q2["type"] == "focused" and q2["rubric"] and "basis question" in q2["given"]["basis"]
    assert "basis" not in item(f, "Q1").get("given", {})
    r = finish(rnd, missed(fill(f), "Q2"))
    assert r.returncode == 0, r.stdout + r.stderr
    rec = rnd.read_json("record.json")
    assert (
        item(rec, "Q2")["basis"] is True
        and "basis" not in item(rec, "Q1")
        and rec["basis"] == {"why": "chance"}
    )
    st = saved_ledger(rnd)
    s = st["sessions"][-1]
    assert s["basis"] == {"why": "chance", "asked": True}
    assert next(i for i in s["items"] if i["topic"] == "NEURO-04")["basis"] is True
    gap = next(g for g in st["gaps"] if g["topic"] == "NEURO-04")  # the clinical tag of the item
    assert "basis of a decision" in gap["gap"] and gap["source"] == ["graded"]
    # the next round may not have one
    assert cme.basis_question_eligible(cme.make_current(st), [{"slot": "focused"}]) is False


def test_the_examiners_own_gap_on_the_topic_is_kept(rnd):
    answered(rnd, "questions", "case", "final", questions=BASIS_KEYS)
    basis_plan(rnd)
    f = missed(fill(form(rnd)), "Q2")
    f["gaps"] = [
        {"topic": "NEURO-04", "gap": "EXAMINER: what CT sensitivity rests on", "source": "graded"}
    ]
    assert finish(rnd, f).returncode == 0
    gap = next(g for g in saved_ledger(rnd)["gaps"] if g["topic"] == "NEURO-04")
    assert gap["gap"] == "EXAMINER: what CT sensitivity rests on"


def test_a_basis_question_answered_well_opens_no_gap(rnd):
    answered(rnd, "questions", "case", "final", questions=BASIS_KEYS)
    basis_plan(rnd)
    assert finish(rnd, fill(form(rnd))).returncode == 0
    st = saved_ledger(rnd)
    assert not any(g["topic"] == "NEURO-04" for g in st["gaps"])
    assert st["sessions"][-1]["basis"] == {"why": "chance", "asked": True}


def test_a_skipped_basis_question_is_recorded_as_owed(rnd):
    answered(rnd, "questions", "case", "final")
    basis_plan(rnd, why="chance")
    assert finish(rnd, fill(form(rnd))).returncode == 0
    st = saved_ledger(rnd)
    assert st["sessions"][-1]["basis"] == {"why": "chance", "asked": False}
    cur = cme.make_current(st)
    assert cme.basis_owed(cur) == 1 and cme.basis_question_eligible(cur, [{"slot": "focused"}])


def test_the_record_survives_the_round_applied_again():
    """The reflection applies the round again (round_from_entry): its basis record and the gap stay."""
    st = ledger()
    p = plan(st, next(s for s in range(100) if plan(st, s)["basis_question"]))
    r = examples.round_for(st, p)
    b = next(i for i in r["items"] if i.get("basis"))
    b.update(mastery=1, confidence="unsure")
    r["gaps"] = [g for g in r["gaps"] if g["topic"] != b["topic"]]
    cme.record_round(st, copy.deepcopy(r), DAY)
    assert st["sessions"][-1]["basis"] == {"why": "chance", "asked": True}
    before = [g for g in st["gaps"] if g["topic"] == b["topic"]]
    assert len(before) == 1 and "basis of a decision" in before[0]["gap"]
    cme.reflect_round(st, examples.reflection_for(r), DAY + examples.dt.timedelta(days=1))
    assert st["sessions"][-1]["basis"] == {"why": "chance", "asked": True}
    assert [g["gap"] for g in st["gaps"] if g["topic"] == b["topic"]] == [before[0]["gap"]]


# ---------------------------------------------------------------- a skipped basis question and the Under the hood note


def test_a_round_that_skips_its_basis_question_has_its_under_the_hood_note():
    from test_under_the_hood import FILES, hood
    from test_prepared_feedback import KIT_CASE, KIT_QUESTIONS

    planned = {
        "under_the_hood": False,
        "basis_question": {"why": "chance", "how": "…"},
        "counts": {"mcqs": 1, "focused": 1, "case": 1},
    }
    skipped = dict(FILES, **{"kit_questions.md": KIT_QUESTIONS + SKIP})
    # skipped: the note is expected as in any round (and may itself be a `none:` line)
    assert cme.under_the_hood_expected(planned, skipped["kit_questions.md"])
    assert cme.hood_problems(skipped, planned) == []
    assert cme.basis_problems(skipped, planned) == []
    missing = cme.hood_problems(dict(skipped, **{"kit_case.md": KIT_CASE}), planned)
    assert len(missing) == 1 and "section 'Under the hood' missing" in missing[0]
    assert (
        cme.hood_problems(
            dict(
                skipped, **{"kit_case.md": KIT_CASE + "## Under the hood\n- none: no mechanism\n"}
            ),
            planned,
        )
        == []
    )
    # asked: no note, as before
    asked = dict(FILES, **{"sealed_questions.md": BASIS_KEYS})
    assert not cme.under_the_hood_expected(planned, asked["kit_questions.md"])
    assert any(
        "this round has no Under the hood note" in p for p in cme.hood_problems(asked, planned)
    )
    assert cme.hood_problems(dict(asked, **{"kit_case.md": KIT_CASE}), planned) == []
    # the skip line counts only where the plan had a basis question
    assert not cme.under_the_hood_expected({"under_the_hood": False}, skipped["kit_questions.md"])


def test_the_final_draft_offers_the_note_of_a_round_that_skipped_its_basis_question(rnd):
    from test_under_the_hood import hood
    from test_prepared_feedback import KIT_CASE, KIT_QUESTIONS, draft, read

    answered(rnd, "questions", "case", "final")
    basis_plan(rnd, why="chance")
    rnd.write("kit_questions.md", KIT_QUESTIONS + SKIP)
    rnd.write("kit_case.md", KIT_CASE + hood("Q2"))
    rnd.write("round.json", fill(form(rnd)))
    draft(rnd, "all")
    assert "<!-- block: Q2 hood -->" in read(rnd, "draft.md")
