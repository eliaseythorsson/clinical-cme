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


def with_teaching(kit):
    """The kit as a claims-first author writes it (issue #452): one teaching block per rubric
    element of Q2 in place of its `missed`, `partial` and `hit` blocks, and one per MCQ."""
    for bid in ("Q1 hit", "Q1 missed") + tuple(
        "Q2.%d %s" % (n, m) for n in (1, 2) for m in ("missed", "partial", "hit")
    ):
        kit = kit.replace("<!-- block: %s -->\n%s\n<!-- /block -->\n" % (bid, text_of(bid)), "")
    teach = "".join(
        "<!-- block: %s teach -->\nThe facts for %s [qc1].\n<!-- /block -->\n" % (k, k)
        for k in ("Q2.1", "Q2.2")
    )
    kit = kit.replace("## Q2\n", "## Q2\n" + teach, 1)
    return kit.replace(
        "## Q1\n", "## Q1\n<!-- block: Q1 teach -->\nThe facts [qc1].\n<!-- /block -->\n", 1
    )


def test_the_lint_asks_for_teaching_blocks_only_with_the_setting_on():
    kit = with_teaching(KIT_QUESTIONS)
    # off: the per-mark blocks are asked for, and the teaching blocks are strays
    off = lint(kit=kit, plan={})
    assert any("no prepared block" in p and "Q2.1 partial" in p for p in off)
    assert any("no prepared block" in p and "Q1 missed" in p for p in off)
    assert any("for no item" in p and "Q2.1 teach" in p for p in off)
    assert lint(kit=kit, plan={"claims_first": True}) == []
    # per-mark blocks written all the same are no stray, but the teaching blocks are required
    gone = kit.replace("<!-- block: Q2.2 teach -->", "<!-- block: Q2.2 gone -->")
    assert any(
        "no prepared block Q2.2 teach" in p for p in lint(kit=gone, plan={"claims_first": True})
    )
    long = kit.replace("The facts for Q2.1 [qc1].", " ".join(["word"] * 95))
    assert any("at most 90" in p for p in lint(kit=long, plan={"claims_first": True}))
    # the limit is on the facts: the claim ids, which nobody reads, are not words of the block
    for words, fits in ((90, True), (91, False)):
        text = " ".join(["word"] * (words - 1)) + " 5 [qc1, qc2]."
        flagged = lint(
            kit=kit.replace("The facts for Q2.1 [qc1].", text), plan={"claims_first": True}
        )
        assert bool(flagged) is not fits, flagged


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
    assert "- ◐ [live: this step" in text and '"RUBRIC-DECISION: lumbar puncture"] → ①' in text
    assert "<!-- block: Q2.2 hit -->" not in text  # answered well: its step line (#749)
    if not on:  # as today: the prepared partial block, no line to cut
        assert "<!-- block: Q2.1 partial -->" in text and text_of("Q2.1 partial") in text
        assert "<!-- block: Q2.1 missed -->" not in text and CUT not in text
        assert "no_prepared_text" not in out
    else:  # the missed block, headed by the live line
        line = "[live: %s]" % (cme.PARTIAL_FROM_MISSED % ("Q2", 1, "Q2.1 missed"))
        assert line.startswith("[live: partial mark on Q2.1: ") and CUT in line and line in text
        assert text.index(line) < text.index("<!-- block: Q2.1 missed -->")
        assert text_of("Q2.1 missed") in text and "<!-- block: Q2.1 partial -->" not in text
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
