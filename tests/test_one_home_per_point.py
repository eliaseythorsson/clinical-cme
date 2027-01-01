# SPDX-License-Identifier: MIT
"""Issue #749: a feedback message teaches each point once. A rule is explained in one part, its
home: an element answered well has its step line, an element marked down is a numbered teaching
point, and its step line sends there ("→ ①"). The draft plans it (steps, points, a `repeat` line
where a block's claims are already carried); `save` reads the message as sent for what a part
says again, records the words per part, and no longer measures it against a word target (#704).
All text here is made up."""

import os

import pytest

from conftest import ROOT, SKILL
from examples import cme
from test_claims_partial import prepared_claims_first
from test_forms import answered, fill, form, item
from test_keys import CASE_KEY, Q_KEYS
from test_prepared_feedback import KIT_CASE, KIT_QUESTIONS, draft, kits, lint, marked, read, text_of
from test_work_folder import Round, rnd  # noqa: F401  (the fixture)

STEPPED = Q_KEYS.replace(
    "- RUBRIC-DECISION: lumbar puncture\n- RUBRIC-REASON: CT sensitivity falls after six hours\n",
    "- RUBRIC-DECISION: lumbar puncture :: STEP-ONE do the puncture\n"
    "- RUBRIC-REASON: CT sensitivity falls after six hours :: STEP-TWO name the window\n",
)
assert STEPPED != Q_KEYS


# ---------------------------------------------------------------- the step beside the element (rule 9)


def test_an_element_carries_its_step_after_the_separator():
    rubrics, problems = cme.parse_rubrics(STEPPED, "sealed_questions.md")
    assert problems == []
    assert rubrics["Q2"] == [
        {"element": "RUBRIC-DECISION: lumbar puncture", "step": "STEP-ONE do the puncture"},
        {
            "element": "RUBRIC-REASON: CT sensitivity falls after six hours",
            "step": "STEP-TWO name the window",
        },
    ]


@pytest.mark.parametrize(
    "line",
    ["- an element with no step", "- an element that ends in the separator ::", "- :: all step"],
)
def test_a_line_without_both_halves_is_an_element_as_before(line):
    rubrics, problems = cme.parse_rubrics("<!-- rubric: Q2 -->\n%s\n<!-- /rubric -->" % line)
    assert problems == [] and rubrics["Q2"] == [{"element": line[2:]}]


def test_the_step_is_what_follows_the_last_separator():
    rubrics, problems = cme.parse_rubrics(
        "<!-- rubric: Q2 -->\n- give A :: or B, as the patient prefers :: Offer A or B\n<!-- /rubric -->"
    )
    assert problems == [] and rubrics["Q2"] == [
        {"element": "give A :: or B, as the patient prefers", "step": "Offer A or B"}
    ]


def test_a_step_over_the_limit_is_named_by_its_number_never_its_words():
    assert cme.RUBRIC_STEP_MAX_WORDS == 20
    at = "- SECRET element :: %s" % " ".join(["SECRETWORD"] * 20)
    over = at + " more"
    ok = cme.parse_rubrics("<!-- rubric: Q2 -->\n- first\n%s\n<!-- /rubric -->" % at, "f.md")
    assert ok[1] == []
    rubrics, problems = cme.parse_rubrics(
        "<!-- rubric: Q2 -->\n- first\n%s\n<!-- /rubric -->" % over, "f.md"
    )
    assert problems == [
        "f.md, key Q2: the step of rubric element 2 is 21 words: an action in at most 20 "
        "(references/standards.md rule 9)"
    ]
    assert "SECRET" not in problems[0] and rubrics["Q2"][1]["step"].endswith("more")


def test_the_step_reaches_the_grading_form_beside_its_element(rnd):
    answered(rnd, "questions", questions=STEPPED)
    q2 = item(form(rnd), "Q2")["rubric"]
    assert [e["step"] for e in q2] == ["STEP-ONE do the puncture", "STEP-TWO name the window"]
    assert q2[0]["element"] == "RUBRIC-DECISION: lumbar puncture" and q2[0]["mark"] is None


# ---------------------------------------------------------------- the draft: steps and numbered points


def test_the_draft_prints_the_step_and_never_the_element_or_the_learners_words(rnd):
    answered(rnd, "questions", questions=STEPPED)
    kits(rnd)
    marked(rnd)  # Q2.1 hit, Q2.2 missed
    draft(rnd, "questions")
    text = read(rnd, "draft_questions.md")
    assert "- \u2713 STEP-ONE do the puncture\n" in text
    assert "- \u2717 STEP-TWO name the window \u2192 \u2460\n" in text
    assert "RUBRIC-" not in text and "LP now" not in text and "not in your answer" not in text
    assert "[live: this step" not in text


def test_a_slip_has_its_line_on_its_step_and_is_no_point(rnd):
    answered(rnd, "questions", questions=STEPPED)
    kits(rnd)
    f = marked(rnd, q2=("partial", "missed"))
    item(f, "Q2")["rubric"][0].update(cause="slip", note="gave the right value in Q1")
    rnd.write("round.json", f)
    out = draft(rnd, "questions")
    text = read(rnd, "draft_questions.md")
    assert (
        "- \u25d0 STEP-ONE do the puncture \u2014 [live: the slip in one line: name it and state "
        "the right value or step]\n" in text
    )
    assert "- \u2717 STEP-TWO name the window \u2192 \u2460\n" in text
    assert out["points"] == 1 and "Q2.1 partial" not in text  # no point, no block for the slip
    assert "[live: the points most important first" not in text  # one point: nothing to order


def test_an_item_answered_well_has_no_points_section(rnd):
    answered(rnd, "questions", questions=STEPPED)
    kits(rnd)
    marked(rnd, q2=("hit", "hit"))
    out = draft(rnd, "questions")
    text = read(rnd, "draft_questions.md")
    assert "points" not in out and cme.POINTS_TITLE not in text and "\u2192" not in text
    assert "<!-- block: Q2 decisive -->" in text  # the decisive point is still the home of its rule


def rubric_item(*elements):
    """A focused item of the grading form with the given (mark, cause) elements."""
    return {
        "key": "Q2",
        "type": "focused",
        "rubric": [{"mark": m, "cause": c} for m, c in elements],
    }


def test_the_points_come_a_miss_before_a_partial_and_a_wrong_belief_before_a_gap():
    it = rubric_item(
        ("partial", "knowledge:misapplied"),  # 1
        ("missed", "knowledge:numeric"),  # 2
        ("hit", None),  # 3
        ("missed", "knowledge:missing"),  # 4
        ("missed", "knowledge:outdated"),  # 5
        ("partial", "slip"),  # 6: no point
        ("missed", "synthesis"),  # 7
        ("missed", "data_gathering"),  # 8
        ("missed", "unclassified"),  # 9
    )
    assert cme.teaching_points(it) == [[5], [7], [4], [9], [8], [2], [1]]
    assert set(cme.CAUSE_RANK) == set(cme.CAUSES) - {"slip"}


def test_elements_whose_teaching_blocks_share_their_claims_are_one_point():
    it = rubric_item(
        ("partial", "knowledge:missing"),
        ("missed", "knowledge:missing"),
        ("missed", "knowledge:missing"),
        ("missed", "knowledge:missing"),
    )

    def cites(*ids):
        return [("a sentence", list(ids))]

    shared = {
        "Q2.1 teach": cites("c1", "c2"),
        "Q2.2 teach": cites("c9"),
        "Q2.3 teach": cites("c2", "c3", "c4"),  # half of Q2.1's claims: one point with it
        "Q2.4 teach": cites("c4", "c5", "c6", "c7"),  # a third of Q2.3's: its own point
    }
    # a point is ranked by its worst element: the miss Q2.3 brings the partial Q2.1 up with it
    assert cme.teaching_points(it, shared) == [[2], [1, 3], [4]]
    lone = dict(shared, **{"Q2.2 teach": cites("c8"), "Q2.3 teach": cites("c9")})
    assert cme.teaching_points(it, lone) == [[2], [3], [4], [1]]
    assert cme.teaching_points(it) == [[2], [3], [4], [1]]  # no claims known: one point each
    assert cme.teaching_points(it, {"Q2.1 teach": [], "Q2.2 teach": []}) == [[2], [3], [4], [1]]
    # a block without claims shares none, whichever of the two comes first
    assert cme.teaching_points(it, {"Q2.1 teach": cites("c1")}) == [[2], [3], [4], [1]]
    assert cme.teaching_points(it, {"Q2.4 teach": cites("c1")}) == [[2], [3], [4], [1]]


def claims_first_round(tmp_path, teach):
    """A claims-first round up to its questions' draft, Q2's teaching blocks as given."""
    w = Round(tmp_path).setup(config={"claims_first": True})
    answered(w, "questions", questions=STEPPED)
    kit = KIT_QUESTIONS
    for bid in ("Q1 hit", "Q1 missed") + tuple(
        "Q2.%d %s" % (n, m) for n in (1, 2) for m in ("missed", "partial", "hit")
    ):
        kit = kit.replace("<!-- block: %s -->\n%s\n<!-- /block -->\n" % (bid, text_of(bid)), "")
    blocks = "".join(
        "<!-- block: %s teach -->\n%s\n<!-- /block -->\n" % (k, t) for k, t in teach.items()
    )
    w.write("kit_questions.md", kit.replace("## Q2\n", "## Q2\n" + blocks, 1))
    w.write("kit_case.md", KIT_CASE)
    prepared_claims_first(w)
    return w


def test_claims_first_two_elements_on_one_rule_are_one_point_and_the_second_is_flagged(tmp_path):
    w = claims_first_round(
        tmp_path,
        {
            "Q1": "The MCQ's facts [qc0].",
            "Q2.1": "WIDGETS are tightened by hand [qc1]. The torque is 40 units [qc2].",
            "Q2.2": "The torque is 40 units, never more [qc2]. A NEWFACT stands here [qc3].",
        },
    )
    marked(w, q2=("partial", "missed"))
    out = draft(w, "questions")
    text = read(w, "draft_questions.md")
    assert out["points"] == 1 and out["repeats"] == 1
    assert (
        "[live: point \u2460 of Q2 (Q2.1 partial, Q2.2 missed): its heading is the rule in one "
        "sentence"
        in text
        and "these elements rest on the same claims, so they are one point" in text
    )
    assert text.count("\u2192 \u2460") == 2  # both steps send to the one point
    repeat = (
        "<!-- repeat: 1 of this block's 2 cited sentences rest on claims already stated in "
        'Q2.1 teach ("The torque is 40 units,\u2026"): say here only what is new -->'
    )
    assert repeat in text and text.index(repeat) < text.index("<!-- block: Q2.2 teach -->")
    assert "[qc" not in text  # the markers never reach the examiner's draft
    assert cme.LEFTOVER_RE.search(repeat)  # sent on by mistake, `save` and the simulation see it


def test_claims_first_a_block_on_claims_of_its_own_gets_no_repeat_line(tmp_path):
    w = claims_first_round(
        tmp_path,
        {
            "Q1": "The MCQ's facts [qc0].",
            "Q2.1": "WIDGETS are tightened by hand [qc1].",
            "Q2.2": "A NEWFACT stands here [qc3].",
        },
    )
    marked(w, q2=("partial", "missed"))
    out = draft(w, "questions")
    text = read(w, "draft_questions.md")
    assert out["points"] == 2 and "repeats" not in out and "<!-- repeat" not in text
    assert "[live: the points most important first" in text
    assert text.index("[live: point \u2460 of Q2 (Q2.2 missed)") < text.index(
        "[live: point \u2461 of Q2 (Q2.1 partial)"
    )


def test_the_repeat_line_reads_only_sentences_all_of_whose_claims_are_carried():
    carried = {}
    cites = {
        "a": [("First fact.", ["c1"]), ("No claim here.", [])],
        "b": [("First again and more.", ["c1", "c2"]), ("First once more.", ["c1"])],
        "c": [("Second fact.", ["c2"]), ("Third.", ["c3"])],
    }
    assert cme.repeat_line("a", cites, carried) is None and carried == {"c1": "a"}
    line = cme.repeat_line("b", cites, carried)  # c2 is new: only the last sentence repeats
    assert (
        line.startswith("<!-- repeat: 1 of this block's 2 cited sentences")
        and "stated in a (" in line
    )
    assert carried == {"c1": "a", "c2": "b"}
    line = cme.repeat_line("c", cites, carried)
    assert '"Second fact.\u2026"' in line and "already stated in b (" in line
    assert cme.repeat_line("none", cites, carried) is None


def test_a_block_prepared_as_a_full_model_answer_is_cut_to_the_answer_line(rnd):
    answered(rnd, "questions", "case", "final")
    kits(rnd)
    assert cme.MODEL_ANSWER_WORDS == 60
    long = "<!-- block: case model -->\n%s\n<!-- /block -->" % " ".join(["planword"] * 61)
    at = "<!-- block: case model -->\n%s\n<!-- /block -->" % " ".join(["planword"] * 60)
    short = "<!-- block: case model -->\n%s\n<!-- /block -->" % text_of("case model")
    rnd.write("round.json", fill(form(rnd)))
    draft(rnd, "case")
    assert "prepared as a full model answer" not in read(rnd, "draft.md")
    rnd.write("kit_case.md", KIT_CASE.replace(short, at))
    draft(rnd, "case")
    assert "prepared as a full model answer" not in read(rnd, "draft.md")  # 60 words: as it stands
    rnd.write("kit_case.md", KIT_CASE.replace(short, long))
    draft(rnd, "case")
    text = read(rnd, "draft.md")
    line = (
        "[live: the block below was prepared as a full model answer: send only the final diagnosis"
    )
    assert line in text and text.index(line) < text.index("<!-- block: case model -->")


def test_the_under_the_hood_note_is_flagged_when_a_point_already_states_its_claims(tmp_path):
    from test_under_the_hood import NOTE, hood, older

    w = Round(tmp_path).setup(config={"claims_first": True})
    answered(w, "questions", "case", "final")
    w.write("kit_questions.md", KIT_QUESTIONS)
    teach = "".join(
        "<!-- block: case.%d teach -->\nA made-up fact number %d [c%d].\n<!-- /block -->\n"
        % (n, n, n)
        for n in (1, 2, 3)
    )
    note = NOTE.replace("covers the organism (verify).", "covers the organism [c2] (verify).")
    assert note != NOTE
    briefing = KIT_CASE.replace("## Briefing\n", "## Briefing\n" + teach)
    w.write("kit_case.md", briefing + hood("case", note))
    prepared_claims_first(w)
    older(w)
    f = fill(form(w))
    item(f, "case")["rubric"][1].update(
        mark="missed",
        cause="knowledge:missing",
        asks="action",
        changes="something",
        without="a day lost",
    )
    w.write("round.json", f)
    out = draft(w, "case")
    text = read(w, "draft.md")
    assert "<!-- block: case hood -->" in text and out["repeats"] == 1
    line = "<!-- repeat: 1 of this block's 1 cited sentences rest on claims already stated in case.2 teach ("
    assert line in text and text.index(line) < text.index("<!-- block: case hood -->")
    # answered well, case.2 has no block in the message: the note's claim is then its own
    w.write("round.json", fill(form(w)))
    out = draft(w, "case")
    assert "repeats" not in out and "<!-- block: case hood -->" in read(w, "draft.md")


# ---------------------------------------------------------------- the kit: no block for a hit, no pearls


def without(kit, *bids):
    for bid in bids:
        block = "<!-- block: %s -->\n%s\n<!-- /block -->\n" % (bid, text_of(bid))
        assert block in kit, bid
        kit = kit.replace(block, "")
    return kit


def test_a_kit_needs_no_block_for_an_element_answered_well_and_no_pearls():
    assert cme.kit_marks({}) == ("partial", "missed")
    assert lint(kit=without(KIT_QUESTIONS, "Q2.1 hit", "Q2.2 hit")) == []
    assert lint() == []  # a kit written before, with them: allowed, never asked for
    case = lambda kit: cme.block_problems("sealed_case.md", "kit_case.md", CASE_KEY, kit, None)  # noqa: E731
    new = without(KIT_CASE, "case pearls", "case.1 hit", "case.2 hit", "case.3 hit")
    assert case(new) == [] and case(KIT_CASE) == []
    gone = without(KIT_CASE, "case.2 missed")
    assert any("no prepared block case.2 missed" in p for p in case(gone))
    assert "case pearls" not in cme.required_blocks("case", "case", [{}])
    # an MCQ has no steps: its line for an answer given well stays
    assert any("no prepared block Q1 hit" in p for p in lint(kit=without(KIT_QUESTIONS, "Q1 hit")))


# ---------------------------------------------------------------- the feedback as sent: parts, repeats, points

RULE = "Tighten every flange bolt to forty units of torque before the regulator is opened"
# the old shape: the same rule in the rubric row, the model answer, its block, a pearl and the
# gap summary, each time in full
VENTS = "an open regulator on loose bolts vents the whole manifold within seconds"
OLD_SHAPE = "\n".join(
    [
        "**Rubric**",
        "- \u2717 %s, because %s \u2014 not in your answer" % (RULE, VENTS),
        "- \u2713 Read the gauge twice with the pump stopped and the bypass valve shut \u2014 "
        '"gauge read twice"',
        "",
        "**Model answer.** %s. Read the gauge twice with the pump stopped and the bypass valve "
        "shut." % RULE,
        "",
        "**The bolts.** You opened the regulator first. %s: %s." % (RULE, VENTS),
        "",
        "**Pearls**",
        "- Forty units of torque on every flange bolt, and only then is the regulator opened.",
        "- The gauge is read twice with the pump stopped and the bypass valve shut, never once.",
        "",
        "**Gap summary**",
        "- Manifold service: tighten every flange bolt to forty units of torque before opening "
        "the regulator; you opened it first.",
        "",
    ]
)
# the new shape: each rule once, a step line and a line to remember naming it
NEW_SHAPE = "\n".join(
    [
        '**3/5.** "Opened the regulator": the gauge was read well; the order of the work cost '
        "the marks (\u2460).",
        "",
        "**The answer, step by step**",
        "- \u2717 Tighten the flange bolts before opening the regulator \u2192 \u2460",
        "- \u2713 Read the gauge twice with the pump stopped",
        "",
        "**What to take from it**",
        "**\u2460 %s.** You opened the regulator first, which is right on a closed line and wrong "
        "on this one. On loose bolts %s." % (RULE, VENTS),
        "",
        "**Round summary**",
        "**Remember**",
        "- Flange bolts to forty units of torque before the regulator is opened.",
        "Scores: manifold service 3.",
        "",
    ]
)


def test_a_part_opens_at_a_heading_or_at_a_line_that_starts_in_bold():
    text = "opening words\n\n## A heading\nfour words in it\n**Bold part.** three more words\n- **not a part:** x\n"
    assert cme.feedback_parts(text) == [("(opening)", 2), ("A heading", 6), ("Bold part", 10)]
    assert cme.feedback_parts("") == [] and cme.feedback_parts(None) == []
    # a point's heading is its rule in one sentence: long, and still a part of its own
    rule = "\u2460 " + " ".join(["word"] * 30)
    assert len(rule) > 150 and cme.feedback_parts("**%s.** two more\n" % rule) == [(rule, 33)]
    # "Remember" opens its part however it is marked up
    assert [h for h, _ in cme.feedback_parts("**Round summary**\nRemember:\n- a line\n")] == [
        "Round summary",
        "Remember",
    ]


def test_the_old_shape_repeats_itself_and_the_new_shape_does_not():
    old = cme.repeated_sentences(OLD_SHAPE)
    assert len(old) >= cme.REPEATS_WARNED
    parts = [h for h, _ in cme.feedback_parts(OLD_SHAPE)]
    assert {parts[r["part"]] for r in old} >= {"Model answer", "The bolts", "Pearls", "Gap summary"}
    assert all(r["of"] < r["part"] for r in old)  # a part repeats an earlier one, never itself
    assert cme.repeated_sentences(NEW_SHAPE) == []
    assert cme.unresolved_points(NEW_SHAPE) == []


def test_a_step_line_and_a_line_to_remember_are_the_repeat_a_message_is_allowed():
    long_step = NEW_SHAPE.replace(
        "- \u2717 Tighten the flange bolts before opening the regulator \u2192 \u2460",
        "- \u2717 %s, because %s \u2192 \u2460" % (RULE, VENTS),
    )
    assert cme.SHORT_FORM_WORDS == 20 and len(long_step.splitlines()[3].split()) > 24
    assert [r["text"] for r in cme.repeated_sentences(long_step)]  # over the short form: compared
    # the marks are no words: a step of exactly 20 words with its mark and its arrow is short
    twenty = " ".join(RULE.split()[:14] + ["on", "the", "manifold", "of", "this", "line"])
    assert len(twenty.split()) == 20
    row = "- \u2717 %s \u2192 \u2460" % twenty
    later = "\n\n**\u2460 Point.** %s on the manifold of this line, said in full here.\n" % RULE
    assert cme.repeated_sentences("**Steps**\n" + row + later) == []
    assert cme.repeated_sentences("**Steps**\n" + row.replace("line", "line today") + later)
    remember = NEW_SHAPE.replace("**Remember**", "**Keep**")
    assert cme.repeated_sentences(remember)  # the same line outside Remember is a repeat


def test_sentences_of_one_part_and_source_lines_are_never_repeats():
    twice = "**The bolts.** %s. %s.\n" % (RULE, RULE)
    assert cme.repeated_sentences(twice) == []
    source = (
        "Widget Society torque guideline 2020, section four, https://example.org/torque-flange-bolt"
    )
    text = "**One.** Body. %s\n\n**Two.** Other body. %s\n" % (source, source)
    assert cme.repeated_sentences(text) == []
    plain = text.replace("https://example.org/", "")
    assert len(cme.repeated_sentences(plain)) == 1


def test_a_short_sentence_or_one_that_shares_too_little_is_no_repeat():
    a = "**One.** Tighten every flange bolt before the regulator opens today.\n"
    assert cme.REPEAT_MIN_WORDS == 6 and cme.REPEAT_MIN_SHARED == 5 and cme.REPEAT_SHARE == 0.5
    same = a + "**Two.** Tighten every flange bolt before the regulator opens today.\n"
    assert len(cme.repeated_sentences(same)) == 1
    short = "**One.** Tighten flange bolt regulator opens.\n**Two.** Tighten flange bolt regulator opens.\n"
    assert cme.repeated_sentences(short) == []  # five words that carry meaning: not compared
    four = a + "**Two.** Tighten every flange bolt while the gauge settles overnight instead.\n"
    assert cme.repeated_sentences(four) == []  # four words shared
    # by their first letters: "tightened" and "tightening" are one word, "regulators" too
    stems = a + "**Two.** Tightening every flange before the regulators open today works.\n"
    assert len(cme.repeated_sentences(stems)) == 1


def numbered(prefix, n):
    """n made-up words that carry meaning, each its own."""
    return " ".join("%s%s" % (prefix, w) for w in "abcdefghijklmnop"[:n])


def test_the_thresholds_at_their_edges():
    # six words that carry meaning are compared, five are not
    six = "**One.** %s.\n**Two.** %s.\n" % (numbered("kappa", 6), numbered("kappa", 6))
    five = "**One.** %s.\n**Two.** %s.\n" % (numbered("kappa", 5), numbered("kappa", 5))
    assert len(cme.repeated_sentences(six)) == 1 and cme.repeated_sentences(five) == []
    # exactly half of the shorter sentence's words, and at least five of them, is a repeat
    first = "**One.** %s %s.\n" % (numbered("kappa", 5), numbered("sigma", 5))
    half = first + "**Two.** %s %s.\n" % (numbered("kappa", 5), numbered("omega", 5))
    assert len(cme.repeated_sentences(half)) == 1
    # five shared of twelve in the shorter one: under half
    under = "**One.** %s %s.\n**Two.** %s %s.\n" % (
        numbered("kappa", 5),
        numbered("sigma", 7),
        numbered("kappa", 5),
        numbered("omega", 7),
    )
    assert cme.repeated_sentences(under) == []


def test_the_results_bank_is_not_read_for_repeats(tmp_path):
    bank = tmp_path / "stage2.md"
    bank.write_text(OLD_SHAPE + "- x \u2192 \u2468\n", encoding="utf-8")
    warnings = []
    cme._sent_text_warnings(None, None, str(bank), warnings)
    assert warnings == []


def test_a_repeat_names_the_earlier_part_it_shares_the_most_with():
    text = "**One.** %s %s.\n**Two.** %s %s.\n**Three.** %s %s.\n" % (
        numbered("kappa", 5),
        numbered("sigma", 5),
        numbered("kappa", 7),
        numbered("omega", 3),
        numbered("kappa", 7),
        numbered("theta", 3),
    )
    found = cme.repeated_sentences(text)
    assert [(r["part"], r["of"]) for r in found] == [(1, 0), (2, 1)]  # Three: seven with Two


def test_the_words_per_part_carry_the_words_an_earlier_part_said():
    words = cme.feedback_words(OLD_SHAPE)
    assert [w["part"] for w in words] == [h for h, _ in cme.feedback_parts(OLD_SHAPE)]
    assert words[0]["repeated"] == 0  # the first part repeats nothing
    assert sum(w["repeated"] for w in words) == sum(
        r["words"] for r in cme.repeated_sentences(OLD_SHAPE)
    )
    assert all(w["repeated"] <= w["words"] for w in words)
    assert all(w["repeated"] == 0 for w in cme.feedback_words(NEW_SHAPE))


def test_a_point_number_that_opens_no_line_is_unresolved():
    assert cme.unresolved_points("- \u2717 step \u2192 \u2461\n\n**\u2460 The rule.** text\n") == [
        "\u2461"
    ]
    assert (
        cme.unresolved_points(
            "- \u2717 a \u2192 \u2460\n- \u2717 b \u2192\u2460\n\u2460 The rule\n"
        )
        == []
    )
    assert cme.unresolved_points("cost the marks (\u2460)\n") == []  # named, no arrow: no reference
    assert cme.unresolved_points("- x \u2192 \u2462\n- y \u2192 \u2462\n- z \u2192 \u2463\n") == [
        "\u2462",
        "\u2463",
    ]


def test_a_step_s_point_is_looked_for_among_its_own_item_s_points():
    def item(kid, steps, points):
        return "**%s**\nThe result.\n%s\n%s\n\n%s\n%s\n" % (
            kid,
            cme.STEPS_TITLE["focused"],
            "\n".join("- \u2717 step \u2192 %s" % s for s in steps),
            cme.POINTS_TITLE,
            "\n".join("**%s A rule.** text" % s for s in points),
        )

    one, two = "\u2460", "\u2461"
    first = item("Q4", [one, two], [one, two])
    assert cme.unresolved_points(first + item("Q5", [one], [one])) == []
    # Q4 has a second point, Q5 has none: Q5's step leads nowhere
    assert cme.unresolved_points(first + item("Q5", [two], [one])) == [two]
    assert cme.unresolved_points(item("Q4", [two], [one]) + item("Q5", [two], [one, two])) == [two]
    # outside the steps a point of any item may be named: the round summary closes the last one's
    closing = "**Remember**\nThe order of the tests \u2192 %s\n" % two
    assert cme.unresolved_points(first + item("Q5", [one], [one]) + closing) == []


# ---------------------------------------------------------------- what `save` says and keeps


def sent(tmp_path, questions=None, final=None):
    paths = []
    for name, text in (("fbq.md", questions), ("fb.md", final)):
        if text is None:
            paths.append(None)
            continue
        (tmp_path / name).write_text(text, encoding="utf-8")
        paths.append(str(tmp_path / name))
    warnings = []
    cme._sent_text_warnings(paths[0], paths[1], None, warnings)
    return warnings


def test_save_warns_on_a_message_that_says_the_same_thing_in_more_than_one_part(tmp_path):
    warnings = sent(tmp_path, final=OLD_SHAPE)
    assert len(warnings) == 1
    n = len(cme.repeated_sentences(OLD_SHAPE))
    assert warnings[0].startswith(
        "the final feedback as sent says the same thing in more than one part: %d sentences, " % n
    )
    assert '\u2026" in Model answer after Rubric' in warnings[0]
    assert warnings[0].endswith(
        "each rule is explained once, in its point, and elsewhere named by the point's number "
        "(feedback_guide.md section 2)"
    )
    assert warnings[0].count("\u2026") == cme.REPEATS_SHOWN  # the first few, not all of them
    assert sent(tmp_path, final=NEW_SHAPE) == []
    assert (
        "questions' feedback as sent says the same thing" in sent(tmp_path, questions=OLD_SHAPE)[0]
    )


def test_fewer_repeats_than_the_threshold_are_recorded_and_not_warned(tmp_path):
    text = "**One.** %s.\n\n**Two.** %s.\n\n**Three.** %s.\n" % (RULE, RULE, RULE)
    assert len(cme.repeated_sentences(text)) == 2 < cme.REPEATS_WARNED
    assert sent(tmp_path, final=text) == []
    four = text + "\n**Four.** %s.\n\n**Five.** %s.\n" % (RULE, RULE)
    assert len(cme.repeated_sentences(four)) == 4
    assert len(sent(tmp_path, final=four)) == 1


def test_save_warns_on_a_step_that_sends_to_a_point_the_message_lacks(tmp_path):
    lost = NEW_SHAPE.replace("**\u2460 ", "**")
    assert sent(tmp_path, final=lost) == [
        "the final feedback as sent sends the learner to a point it does not hold (\u2460): a step's "
        "arrow names the number its point opens with (feedback_guide.md section 2)"
    ]


def test_no_word_target_any_more_a_long_feedback_alone_gets_no_warning(tmp_path):
    assert not hasattr(cme, "FEEDBACK_WORDS_TARGET")
    assert sent(tmp_path, final="## Case\n\n%s\n" % " ".join(["widget"] * 9000)) == []


def test_save_keeps_the_words_per_part_in_the_session_document_and_prints_the_counts(rnd):
    answered(rnd, "questions", "case", "final")
    kits(rnd)
    rnd.write("round.json", fill(form(rnd)))
    draft(rnd, "questions")
    draft(rnd, "case")
    rnd.write("feedback_questions.md", "**Q1** A made-up line of four.\n\nThe case follows.")
    rnd.write("stage2.md", "Stage 2")
    rnd.write("feedback.md", OLD_SHAPE)
    out = rnd.run_json("--today", "2026-11-01", "save", "--work", rnd.path)
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    kept = doc["feedback_words"]
    assert set(kept) == {"questions_feedback", "feedback"}
    assert kept["feedback"] == cme.feedback_words(OLD_SHAPE)
    assert kept["questions_feedback"] == [{"part": "Q1", "words": 9, "repeated": 0}]
    repeated = sum(p["repeated"] for p in kept["feedback"])
    assert repeated > 0 and out["feedback_words"] == {
        "questions_feedback": {"words": 9, "repeated": 0},
        "feedback": {"words": len(OLD_SHAPE.split()), "repeated": repeated},
    }
    assert any("says the same thing in more than one part" in w for w in out["warnings"])
    ledger = rnd.read_json("publish", "data", "state.json")
    assert "feedback_words" not in ledger["sessions"][-1]  # the log's, never the ledger's


# ---------------------------------------------------------------- the briefs say what the engine does


def doc(name):
    with open(os.path.join(SKILL, "references", name), encoding="utf-8") as fh:
        return " ".join(fh.read().split())


def test_rule_9_writes_the_step_as_the_engine_reads_it():
    with open(os.path.join(SKILL, "references", "standards.md"), encoding="utf-8") as fh:
        rule = fh.read().split("## Rule 9. Key headers")[1].split("## Rule 10.")[0]
    assert "After ` :: ` each element carries its **step**" in rule
    assert "at most %d words" % cme.RUBRIC_STEP_MAX_WORDS in " ".join(rule.split())
    assert "a step over %d words stops the round" % cme.RUBRIC_STEP_MAX_WORDS in " ".join(
        rule.split()
    )
    example = "<!-- rubric: Q4 -->" + rule.split("```\n<!-- rubric: Q4 -->")[1].split("```")[0]
    rubrics, problems = cme.parse_rubrics(example, "the rule's own example")
    assert problems == [] and len(rubrics["Q4"]) == 3 and all("step" in e for e in rubrics["Q4"])
    assert rubrics["Q4"][0] == {
        "element": "the decision: hold warfarin and give oral vitamin K",
        "step": "Hold warfarin, give oral vitamin K",
    }


def test_the_briefs_name_the_parts_the_draft_writes():
    guide, live, grading = doc("feedback_guide.md"), doc("feedback_live.md"), doc("grading.md")
    assert "**One home per point.**" in guide and "(`\u2192 \u2460`)" in guide
    for title in cme.STEPS_TITLE.values():  # "The answer, step by step", "The case, step by step"
        assert title in guide, title
    assert cme.POINTS_TITLE in guide  # "What to take from it"
    assert "Pearls" not in guide and "pearl" not in guide and "### D. Round summary" in live
    assert "three to five lines of at most 15 words each" in live
    assert "three to five lines of at most 15 words each" in cme.SUMMARY_LIVE
    assert "A slip's line sits on its step" in live and "No word target" in live
    assert "4,500" not in live and "4,500" not in guide  # #704's figure is retired
    assert "one of four tests" in grading and "`<!-- repeat: \u2026 -->`" in grading
    assert (
        "an earlier part of this message" in grading
        and "an earlier part of this message" in cme.DRAFT_HEAD
    )


def test_the_log_and_the_decision_record_describe_what_save_keeps():
    log = doc("session_log.md")
    words = {4: "four"}
    assert "`feedback_words`" in log and '{"part", "words", "repeated"}' in log
    assert "from %s such sentences" % words[cme.REPEATS_WARNED] in log
    adr = os.path.join(ROOT, "docs", "adr", "0040-one-home-per-point.md")
    with open(adr, encoding="utf-8") as fh:
        text = " ".join(fh.read().split())
    assert "at most %d words" % cme.RUBRIC_STEP_MAX_WORDS in text and "`feedback_words`" in text
    assert "share five such words, at least half of the shorter one's" in text
    assert (cme.REPEAT_MIN_SHARED, cme.REPEAT_SHARE, cme.STEM_CHARS) == (5, 0.5, 6)
    assert "over %d words" % cme.MODEL_ANSWER_WORDS in text
    with open(os.path.join(ROOT, "CONTEXT.md"), encoding="utf-8") as fh:
        context = fh.read()
    for term in ("**Step**:", "**Teaching point**:", "**Round summary**:"):
        assert term in context, term
