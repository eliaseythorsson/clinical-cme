"""Issue #403 (spec #394): with `claims_first` on, a kit holds `missed` and `hit` per rubric
element and no `partial`; the lint accepts it, and the draft gives a partial mark the `missed`
block, headed by a live line to cut it to what the answer lacked. Off, nothing changes."""

import pytest

from examples import cme
from test_forms import answered, item
from test_prepared_feedback import KIT_QUESTIONS, draft, kits, lint, marked, read, text_of
from test_work_folder import Round

CUT = "cut it to what the answer lacked"


def without_partial(kit):
    """The kit with every `partial` block taken out, as a claims-first author writes it."""
    for n in (1, 2):
        bid = "Q2.%d partial" % n
        kit = kit.replace("<!-- block: %s -->\n%s\n<!-- /block -->\n" % (bid, text_of(bid)), "")
    assert "partial" not in kit
    return kit


def test_the_lint_asks_for_partial_blocks_only_with_the_setting_off():
    kit = without_partial(KIT_QUESTIONS)
    assert any("no prepared block Q2.1 partial" in p for p in lint(kit=kit))
    assert any("no prepared block Q2.1 partial" in p for p in lint(kit=kit, plan={}))
    assert lint(kit=kit, plan={"claims_first": True}) == []
    # a partial block written all the same is no stray, and missed and hit are still required
    assert lint(plan={"claims_first": True}) == []
    gone = kit.replace("<!-- block: Q2.2 missed -->", "<!-- block: Q2.2 gone -->")
    assert any(
        "no prepared block Q2.2 missed" in p for p in lint(kit=gone, plan={"claims_first": True})
    )


@pytest.mark.parametrize("on", [False, True])
def test_a_round_written_at_the_session_keeps_todays_path(tmp_path, on):
    # spec #394: only a round prepared ahead is written claims first (prepare puts the field in
    # its plan, test_author_claims); a session round's plan never carries it
    rnd = Round(tmp_path).setup(config={"claims_first": on})
    rnd.start()
    assert "claims_first" not in rnd.read_json("plan.json")


def prepared_claims_first(rnd):
    """The round's plan as a round prepared ahead with the setting on carries it."""
    plan = rnd.read_json("plan.json")
    plan["claims_first"] = True
    rnd.write("plan.json", plan)


@pytest.mark.parametrize("on", [False, True])
def test_a_partial_mark_drafts_under_both_values_of_the_setting(tmp_path, on):
    rnd = Round(tmp_path).setup(config={"claims_first": on})
    answered(rnd, "questions")
    kits(rnd)
    if on:
        prepared_claims_first(rnd)
        rnd.write("kit_questions.md", without_partial(KIT_QUESTIONS))
    marked(rnd, q2=("partial", "hit"))
    out = draft(rnd, "questions")
    text = read(rnd, "draft_questions.md")
    assert "- ◐ RUBRIC-DECISION: lumbar puncture" in text
    assert "<!-- block: Q2.2 hit -->" in text
    if not on:  # as today: the prepared partial block, no line to cut
        assert "<!-- block: Q2.1 partial -->" in text and text_of("Q2.1 partial") in text
        assert "<!-- block: Q2.1 missed -->" not in text and CUT not in text
        assert "no_prepared_text" not in out
    else:  # the missed block, headed by the live line
        line = "[live: %s]" % (cme.PARTIAL_FROM_MISSED % ("Q2", 1, "Q2.1 missed"))
        assert line.startswith("[live: partial mark on Q2.1: ") and CUT in line and line in text
        assert text.index(line) < text.index("<!-- block: Q2.1 missed -->")
        assert text_of("Q2.1 missed") in text and "Q2.1 partial" not in text
        assert "no_prepared_text" not in out


def test_with_the_setting_on_a_prepared_partial_block_is_still_used(tmp_path):
    rnd = Round(tmp_path).setup(config={"claims_first": True})
    answered(rnd, "questions")
    prepared_claims_first(rnd)
    kits(rnd)
    f = marked(rnd, q2=("partial", "hit"))
    assert item(f, "Q2")["rubric"][0]["mark"] == "partial"
    draft(rnd, "questions")
    text = read(rnd, "draft_questions.md")
    assert "<!-- block: Q2.1 partial -->" in text and CUT not in text
