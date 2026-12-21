"""Issue #111 (ADR 0017): the Under the hood note. One short note per round on the mechanism behind
a decision the round tested, written by the author at preparation in the kit of the round's last
part as the block `<key id> hood` (rule 8, standards_kits_hood.md), source-checked with the round and
sealed with it; skipped with a `none:` line when no mechanism changes a decision. The lint checks
its place and form; the final draft offers it last before the reflection prompt; `save` keeps it
in the session document as `under_the_hood`; the page file lists it in the library beside reading
and listening, with the same done mark."""

import copy
import json

import examples
from examples import cme
from test_forms import answered, fill, form
from test_keys import CASE_KEY, Q_KEYS
from test_page import STATE, render, store_with
from test_prepared_feedback import KIT_CASE, KIT_QUESTIONS, draft, read
from test_work_folder import rnd  # noqa: F401  (the fixture)

NOTE = (
    "**Under the hood: HOOD-TITLE how the breakpoint is set**\n\n"
    "HOODMECH the breakpoint sits where exposure at the usual dose covers the organism (verify).\n\n"
    "**How this changes what you do:** HOODPRACTICE give it as an extended infusion."
)


def hood(kid="Q2", note=NOTE):
    return "## Under the hood\n<!-- block: %s hood -->\n%s\n<!-- /block -->\n" % (kid, note)


PLAN = {"under_the_hood": True, "counts": {"mcqs": 1, "focused": 1, "case": 1}}
FILES = {
    "sealed_questions.md": Q_KEYS,
    "sealed_case.md": CASE_KEY,
    "kit_questions.md": KIT_QUESTIONS,
    "kit_case.md": KIT_CASE + hood(),
}


def problems(plan=PLAN, **files):
    return cme.hood_problems(dict(FILES, **files), plan)


# ---------------------------------------------------------------- the plan: one place decides


def test_the_plan_says_whether_the_note_is_expected(rnd):
    rnd.start()
    assert rnd.read_json("plan.json")["under_the_hood"] is True
    assert cme.under_the_hood_this_round(copy.deepcopy(STATE), []) is True
    assert cme.under_the_hood_expected({"under_the_hood": True})
    # a round planned before the note (no key), or one with the note turned off, expects none
    assert not cme.under_the_hood_expected({}) and not cme.under_the_hood_expected(
        {"under_the_hood": False}
    )
    assert not cme.under_the_hood_expected(None)


# ---------------------------------------------------------------- the lint (rule 8)


def test_a_note_in_form_in_the_last_kit_passes():
    assert problems() == []
    assert cme.kit_problems(FILES, dict(PLAN, items=[], listening=False)) == []
    # the questions written first (Parts: questions): the last kit is not there yet, nothing to say
    assert (
        cme.hood_problems({"sealed_questions.md": Q_KEYS, "kit_questions.md": KIT_QUESTIONS}, PLAN)
        == []
    )


def test_a_round_without_a_case_keeps_its_note_in_the_questions_kit():
    plan = dict(PLAN, counts={"mcqs": 1, "focused": 1, "case": 0})
    files = {"sealed_questions.md": Q_KEYS, "kit_questions.md": KIT_QUESTIONS + hood("Q1")}
    assert cme.hood_problems(files, plan) == []
    files["kit_questions.md"] = KIT_QUESTIONS
    assert any(
        "kit_questions.md: section 'Under the hood' missing" in p
        for p in cme.hood_problems(files, plan)
    )


def test_the_note_may_be_skipped_with_a_none_line_but_not_left_out():
    assert (
        problems(
            **{
                "kit_case.md": KIT_CASE
                + "## Under the hood\n- none: SEALED nothing changes a decision\n"
            }
        )
        == []
    )
    empty = problems(**{"kit_case.md": KIT_CASE + "## Under the hood\n\n"})
    assert len(empty) == 1 and "holds no note" in empty[0]
    missing = problems(**{"kit_case.md": KIT_CASE})
    assert len(missing) == 1 and "section 'Under the hood' missing" in missing[0]


def test_one_note_per_round_in_the_last_kit_for_an_item_of_the_round():
    two = problems(
        **{
            "kit_case.md": KIT_CASE
            + hood()
            + "<!-- block: case hood -->\n%s\n<!-- /block -->\n" % NOTE
        }
    )
    assert any("2 Under the hood notes, one per round" in p for p in two)
    wrong_kit = problems(**{"kit_questions.md": KIT_QUESTIONS + hood("Q1")})
    assert any(
        "kit_questions.md: the Under the hood note goes in kit_case.md" in p for p in wrong_kit
    )
    stranger = problems(**{"kit_case.md": KIT_CASE + hood("Q7")})
    assert any("Q7 hood names no item of this round" in p for p in stranger)
    # the block_problems of the case kit do not count the note as a stray block
    assert (
        cme.block_problems("sealed_case.md", "kit_case.md", CASE_KEY, KIT_CASE + hood(), None) == []
    )


def test_the_note_keeps_its_form_heading_length_and_closing_line():
    long = NOTE.replace("HOODMECH", "word " * 150)
    flawed = problems(**{"kit_case.md": KIT_CASE + hood(note=long)})
    assert len(flawed) == 1 and "words, at most 150" in flawed[0]
    no_heading = problems(**{"kit_case.md": KIT_CASE + hood(note=NOTE.split("\n\n", 1)[1])})
    assert "its first line is not its heading" in no_heading[0]
    no_close = problems(**{"kit_case.md": KIT_CASE + hood(note=NOTE.rsplit("\n\n", 1)[0])})
    assert "its last paragraph does not start 'How this changes what you do'" in no_close[0]
    hashed = problems(
        **{"kit_case.md": KIT_CASE + hood(note=NOTE.replace("HOODMECH", "### HOODMECH"))}
    )
    assert len(hashed) == 1 and "a Markdown heading ('#') inside it" in hashed[0]
    for p in flawed + no_heading + no_close + hashed:  # names no content
        assert "HOOD" not in p and "SEALED" not in p


def test_no_note_where_the_plan_has_none_and_none_required_of_an_older_plan():
    off = problems(plan=dict(PLAN, under_the_hood=False))
    assert len(off) == 1 and "this round has no Under the hood note" in off[0]
    assert problems(plan=dict(PLAN, under_the_hood=False), **{"kit_case.md": KIT_CASE}) == []
    older = dict(PLAN)
    del older["under_the_hood"]
    assert problems(plan=older, **{"kit_case.md": KIT_CASE}) == []


def test_finish_prepare_and_keys_block_on_a_missing_note(tmp_path):
    """The lint of a whole written round: the example kits carry the note; without it nothing is kept."""
    st = examples.load_ledger("fresh")
    plan = dict(
        cme.plan_round(cme.make_current(st), None, examples.dt.date(2026, 11, 20)),
        under_the_hood=True,
    )
    files = examples.sealed_files(st, plan)
    assert not any("Under the hood" in p for p in cme.kit_problems(files, plan))
    last = "kit_case.md" if "kit_case.md" in files else "kit_questions.md"
    files[last] = files[last].split("## Under the hood")[0]
    assert any("section 'Under the hood' missing" in p for p in cme.kit_problems(files, plan))


# ---------------------------------------------------------------- blinding: sealed until the final feedback


def test_present_and_the_questions_draft_never_show_the_note(rnd):
    answered(rnd, "questions")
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


def test_a_card_in_the_note_is_refused():
    card = "<!-- card: Q2 -->\nfact: a/b/c\ncloze: SEALED {{c1::x}}\n<!-- /card -->\n"
    found = problems(**{"kit_case.md": KIT_CASE + hood() + card})
    assert (
        len(found) == 1 and "the note never becomes cards" in found[0] and "SEALED" not in found[0]
    )


def test_only_a_none_line_skips_the_note():
    loose = problems(
        **{"kit_case.md": KIT_CASE + "## Under the hood\nNonetheless SEALED a thought.\n"}
    )
    assert len(loose) == 1 and "holds no note" in loose[0]
    assert (
        problems(
            **{"kit_case.md": KIT_CASE + "## Under the hood\n**None:** SEALED nothing changes\n"}
        )
        == []
    )


# ---------------------------------------------------------------- the final draft and the session document


def final_round(rnd, note=True):
    answered(rnd, "questions", "case", "final")
    rnd.write("kit_questions.md", KIT_QUESTIONS)
    rnd.write("kit_case.md", KIT_CASE + (hood() if note else ""))
    rnd.write("round.json", fill(form(rnd)))
    draft(rnd, "questions")
    return draft(rnd, "case")


def test_the_final_draft_ends_with_the_note_before_the_reflection_prompt(rnd):
    out = final_round(rnd)
    text = read(rnd, "draft.md")
    assert "<!-- block: Q2 hood -->" in text and "HOODPRACTICE" in text and "(verify)" not in text
    assert (
        text.index("READING-POINTER") < text.index("Q2 hood") < text.index("the reflection prompt")
    )
    # the case's reveal, answer line and differential, and the note: every element was answered
    # well, so none has a block, and the case has no pearls (#749)
    assert out["blocks"] == 4


def test_a_claim_of_the_note_the_check_did_not_confirm_is_flagged(rnd):
    answered(rnd, "questions", "case", "final")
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


def test_the_page_shows_the_note_as_safe_text_with_a_done_mark(tmp_path):
    page = cme.page_doc(cme.make_current(copy.deepcopy(STATE)))
    page["library"] = [
        {
            "session": "S0002",
            "date": "2020-03-05",
            "kind": "under_the_hood",
            "topic": "BBB-02",
            "label": "Beta topic",
            "title": "HOOD-NOTE-TITLE <b>",
            "text": "**HOOD-BOLD** <img src=x onerror=alert(1)> [x](javascript:alert(1))",
        }
    ]
    out = render(store_with(tmp_path / "store", page=page))
    view = out["text"]
    assert "Under the hood" in view and "HOOD-NOTE-TITLE &lt;b&gt;" in view
    assert "<strong>HOOD-BOLD</strong>" in view and "<img" not in view and "javascript:" not in view
    assert out["ids"]["lib-done-0"] == "Mark done" and out["ids"]["lib-count"] == "1 of 1 to do"
    done = render(store_with(tmp_path / "store2", page=page), "--click", "lib-done-0")
    assert done["ids"]["lib-done-0"] == "✓ Done"
    assert json.loads(done["storage"]["cme-library-done"]) == {"S0002|under_the_hood|": 1}
