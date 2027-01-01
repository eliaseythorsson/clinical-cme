"""Issue #111 (ADR 0017): the Under the hood note, as rounds had it until #930 gave each an explanation in the
Library in its place (test_concept_explanation.py). One short note a round on the mechanism behind a
decision it tested, in the kit of its last part as the block `<key id> hood`. No round is written with one any
more, but one prepared before is played as it was written: the final draft offers the note last before
the reflection prompt, `save` keeps it in the session document as `under_the_hood`, and the page lists it. And
the notes kept so far still show."""

import json

from examples import cme
from test_forms import answered, fill, form
from test_keys import CASE_KEY, Q_KEYS
from test_prepared_feedback import KIT_CASE, KIT_QUESTIONS, draft, read
from test_work_folder import rnd  # noqa: F401  (the fixture)

NOTE = (
    "**Under the hood: HOOD-TITLE how the breakpoint is set**\n\n"
    "HOODMECH the breakpoint sits where exposure at the usual dose covers the organism (verify).\n\n"
    "**How this changes what you do:** HOODPRACTICE give it as an extended infusion."
)


def hood(kid="Q2", note=NOTE):
    return "## Under the hood\n<!-- block: %s hood -->\n%s\n<!-- /block -->\n" % (kid, note)


FILES = {
    "sealed_questions.md": Q_KEYS,
    "sealed_case.md": CASE_KEY,
    "kit_questions.md": KIT_QUESTIONS,
    "kit_case.md": KIT_CASE + hood(),
}


def older(rnd):
    """The round in the work folder as one prepared while there were notes: its plan says so."""
    rnd.write("plan.json", dict(rnd.read_json("plan.json"), under_the_hood=True))


# ---------------------------------------------------------------- which older round had one


def test_an_older_plan_says_whether_its_round_had_a_note():
    assert cme.under_the_hood_expected({"under_the_hood": True})
    # a round planned before the note (no key), or one with the note turned off, had none
    assert not cme.under_the_hood_expected({}) and not cme.under_the_hood_expected(
        {"under_the_hood": False}
    )
    assert not cme.under_the_hood_expected(None)


def test_no_kit_is_written_with_a_note_any_more():
    """The lint refuses it where it stood (rule 17), and does not take its block for a stray one."""
    plan = {"under_the_hood": True, "claims_first": True, "counts": {"mcqs": 1, "focused": 1}}
    (line,) = [p for p in cme.concept_problems(FILES, plan) if "kit_case.md" in p]
    assert "the explanation is in sealed_concept.md alone" in line and "HOOD" not in line
    assert (
        cme.block_problems("sealed_case.md", "kit_case.md", CASE_KEY, KIT_CASE + hood(), None) == []
    )


# ---------------------------------------------------------------- blinding: sealed until the final feedback


def test_present_and_the_questions_draft_never_show_the_note(rnd):
    answered(rnd, "questions")
    older(rnd)
    rnd.write("kit_questions.md", KIT_QUESTIONS)
    rnd.write("kit_case.md", KIT_CASE + hood())
    shown = rnd.run("present", "--work", rnd.path, "--part", "questions", ok=False).stdout
    shown += rnd.run("present", "--work", rnd.path, "--part", "case", ok=False).stdout
    assert "HOOD" not in shown
    f = form(rnd)
    for it in f["items"]:
        for e in it.get("rubric") or []:
            e["mark"], e["quote"] = "hit", "words"
        if it["type"] == "mcq":
            it["correct"] = True
    rnd.write("round.json", f)
    draft(rnd, "questions")
    assert "HOOD" not in read(rnd, "draft_questions.md") and "hood" not in read(
        rnd, "draft_questions.md"
    )


def test_a_round_stopped_before_its_case_shows_no_note_on_the_case(rnd):
    """The learner stops after the questions: the final feedback (`draft --part all`) is written
    without the case, which comes back in a later round. A note on the case would give it away."""
    answered(rnd, "questions")
    older(rnd)
    rnd.write("kit_questions.md", KIT_QUESTIONS)
    rnd.write("kit_case.md", KIT_CASE + hood("case"))
    rnd.write("round.json", fill(form(rnd)))
    out = draft(rnd, "all")
    assert (
        out["final"] and "HOOD" not in read(rnd, "draft.md") and "hood" not in read(rnd, "draft.md")
    )
    rnd.write("feedback.md", "Questions feedback. " + NOTE)
    assert "under_the_hood" not in rnd.run_json("--today", "2026-11-01", "save", "--work", rnd.path)


def test_a_round_stopped_before_its_case_still_offers_a_note_on_a_question_answered(rnd):
    answered(rnd, "questions")
    older(rnd)
    rnd.write("kit_questions.md", KIT_QUESTIONS)
    rnd.write("kit_case.md", KIT_CASE + hood("Q2"))
    rnd.write("round.json", fill(form(rnd)))
    draft(rnd, "all")
    assert "<!-- block: Q2 hood -->" in read(rnd, "draft.md")


def test_a_plan_without_the_note_gets_none_in_the_draft(rnd):
    answered(rnd, "questions", "case", "final")
    plan = rnd.read_json("plan.json")
    del plan["under_the_hood"]  # a round prepared before the note
    rnd.write("plan.json", plan)
    rnd.write("kit_questions.md", KIT_QUESTIONS)
    rnd.write("kit_case.md", KIT_CASE + hood())
    rnd.write("round.json", fill(form(rnd)))
    draft(rnd, "questions")
    draft(rnd, "case")
    assert "hood" not in read(rnd, "draft.md")


# ---------------------------------------------------------------- the final draft and the session document


def final_round(rnd, note=True):
    answered(rnd, "questions", "case", "final")
    older(rnd)
    rnd.write("kit_questions.md", KIT_QUESTIONS)
    rnd.write("kit_case.md", KIT_CASE + (hood() if note else ""))
    rnd.write("round.json", fill(form(rnd)))
    draft(rnd, "questions")
    return draft(rnd, "case")


def test_the_final_draft_ends_with_the_note_before_the_reflection_prompt(rnd):
    out = final_round(rnd)
    text = read(rnd, "draft.md")
    assert "<!-- block: Q2 hood -->" in text and "HOODPRACTICE" in text and "(verify)" not in text
    assert cme.HOOD_LINE + "\n" in text and "as it stands" in cme.HOOD_LINE  # no reference says so
    assert (
        text.index("READING-POINTER") < text.index("Q2 hood") < text.index("the reflection prompt")
    )
    # the case's reveal, answer line and differential, and the note: every element was answered
    # well, so none has a block, and the case has no pearls (#749)
    assert out["blocks"] == 4


def test_a_claim_of_the_note_the_check_did_not_confirm_is_flagged(rnd):
    answered(rnd, "questions", "case", "final")
    older(rnd)
    rnd.write("kit_questions.md", KIT_QUESTIONS)
    rnd.write("kit_case.md", KIT_CASE + hood())
    rnd.write(
        "evidence_case.md",
        "### 1. a claim\n**Status:** changed\n**Blocks:** Q2 hood\n\n"
        "Checked: 2026-11-01, 1 claims, 0 not verified\nKeys contradicted: 0\n",
    )
    rnd.write("round.json", fill(form(rnd)))
    out = draft(rnd, "case")
    text = read(rnd, "draft.md")
    assert out["checks"] == 1 and text.index(
        "claim 1 of the evidence file is changed"
    ) < text.index("Q2 hood")


def save(rnd, feedback):
    rnd.write("feedback_questions.md", "Questions feedback")
    rnd.write("stage2.md", "Stage 2")
    rnd.write("feedback.md", feedback)
    return rnd.run_json("--today", "2026-11-01", "save", "--work", rnd.path)


def test_save_keeps_the_note_in_the_session_document_and_the_page_lists_it(rnd):
    final_round(rnd)
    title, body = cme.hood_parts(NOTE)
    out = save(
        rnd, "Case feedback.\n\n" + NOTE.replace(" (verify)", "") + "\n\nHow did this round go?"
    )
    assert out["under_the_hood"] is True
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert doc["under_the_hood"] == {
        "item": "Q2",
        "topic": "NEURO-04",
        "title": "HOOD-TITLE how the breakpoint is set",
        "text": body,
    }
    assert (
        body.startswith("HOODMECH")
        and body.endswith("extended infusion.")
        and "(verify)" not in body
    )
    assert "HOOD" not in json.dumps(
        rnd.read_json("publish", "data", "state.json")
    )  # never in the ledger
    lib = rnd.read_json("publish", "data", "page.json")["library"]
    assert lib == [
        {
            "session": "S0001",
            "date": "2026-11-01",
            "kind": "under_the_hood",
            "topic": "NEURO-04",
            "label": "Headache (thunderclap)",
            "title": title,
            "text": body,
        }
    ]
    rnd.write("B.md", "## Reflection\nNone.")
    rnd.close("2026-11-02")  # the reflection keeps it
    assert (
        rnd.read_json("publish", "data", "sessions", "S0001.json")["under_the_hood"]
        == doc["under_the_hood"]
    )
    assert [e["kind"] for e in rnd.read_json("publish", "data", "page.json")["library"]] == [
        "under_the_hood"
    ]


def test_a_note_left_out_of_the_feedback_or_skipped_is_not_kept(rnd):
    final_round(rnd)
    out = save(rnd, "Case feedback written live, nothing of the note. How did this round go?")
    assert "under_the_hood" not in out
    assert "under_the_hood" not in rnd.read_json("publish", "data", "sessions", "S0001.json")


def test_a_round_whose_author_skipped_the_note_has_none(rnd):
    final_round(rnd, note=False)
    assert "Q2 hood" not in read(rnd, "draft.md")
    assert "under_the_hood" not in save(rnd, "Case feedback. How did this round go?")


# ---------------------------------------------------------------- the page


def test_the_page_file_entry_and_the_library_carry_the_note():
    doc = {
        "id": "S0003",
        "date": "2026-11-02",
        "under_the_hood": {"item": "case", "topic": "AAA-01", "title": "T", "text": "Body"},
    }
    assert cme.page_library_of(doc) == [
        {
            "session": "S0003",
            "date": "2026-11-02",
            "kind": "under_the_hood",
            "topic": "AAA-01",
            "label": None,
            "title": "T",
            "text": "Body",
        }
    ]
    assert (
        cme.page_library_entry({"session": "S1", "kind": "under_the_hood", "title": "T"}) is None
    )  # no text
    assert cme.page_library_of({"id": "S1", "under_the_hood": None}) == []
