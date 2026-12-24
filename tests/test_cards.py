"""Cards from a round, end to end (issue #102, ADR 0017, rule 13): the author writes cloze cards
in the kits, sealed like the key; the lint checks their form, caps, fact keys and tags; `present`
never prints one; `save` releases only the cards of the items graded (a round stopped before its
case keeps the case's cards sealed); `close` writes them as an Anki-importable file."""

import csv
import io
import json
import os
from pathlib import Path

import pytest

from examples import cme
from test_keys import CASE_KEY, GRADES, Q_KEYS, play
from test_work_folder import Round, rnd  # noqa: F401  (the fixture)


def card(item="Q1", fact="ferritin/iron-deficiency/threshold", topic="HEME-01", **fields):
    lines = {
        "fact": fact,
        "cloze": "In a patient without inflammation, a ferritin below {{c1::CARD-SECRET-%s}} confirms iron "
        # letters for its digits: a card that states a figure waits for a second reader (#773)
        "deficiency." % fact.replace("/", "-").translate(str.maketrans("0123456789", "abcdefghij")),
        "context": "CARD-CONTEXT the first test in microcytic anaemia.",
        "tags": "%s, extra-tag" % topic,
        "source": "BSG guideline on iron deficiency anaemia",
        "date": "2021",
    }
    lines.update(fields)
    body = "\n".join("%s: %s" % (k, v) for k, v in lines.items() if v is not None)
    return "<!-- card: %s -->\n%s\n<!-- /card -->\n" % (item, body)


def kit_q(*cards):
    return "## Q1\n\n## Q2\n\n## Cards\n\n" + "\n".join(cards)


def kit_c(*cards):
    return "## Reveal\n\n## Cards\n\n" + "\n".join(cards)


Q_CARDS = [
    card("Q1", "ferritin/iron-deficiency/threshold"),
    card("Q2", "lumbar-puncture/thunderclap-headache/timing", topic="NEURO-04"),
]
C_CARDS = [card("case", "secretitis/excision/margin", topic="GEN-11")]


def problems(questions=Q_KEYS, case=CASE_KEY, kq=None, kc=None, caps=None):
    files = {"sealed_questions.md": questions, "sealed_case.md": case}
    if kq is not None:
        files["kit_questions.md"] = kq
    if kc is not None:
        files["kit_case.md"] = kc
    return cme.round_cards(files, caps=caps)


# ---- the form, checked by the lint ---------------------------------------------------------------


def test_well_formed_cards_pass_and_carry_their_items_header():
    cards, found = problems(kq=kit_q(*Q_CARDS), kc=kit_c(*C_CARDS))
    assert found == []
    assert [(c["item"], c["type"], c["topic"]) for c in cards] == [
        ("Q1", "mcq", "HEME-01"),
        ("Q2", "focused", "NEURO-04"),
        ("case", "case", "GEN-11"),
    ]


@pytest.mark.parametrize(
    "change, said",
    [
        ({"fact": "Ferritin threshold"}, "fact key"),
        ({"fact": "ferritin/iron-deficiency/threshold/adult"}, "fact key"),
        ({"fact": "gentamicin/endocarditis"}, "an older card's"),
        ({"cloze": "Ferritin below {{c1::30}} and above {{c1::15}}."}, "2 blanks: one fact"),
        ({"cloze": "Ferritin below {{c2::30}}."}, "needs one blank"),
        ({"cloze": "Ferritin below 30."}, "needs one blank"),
        ({"cloze": "Ferritin below {{c1:: }}."}, "not empty"),
        ({"cloze": "Ferritin below {{c1::30}} and above {{c2::15}}."}, "2 blanks: one fact"),
        ({"cloze": "Ferritin. Is low below {{c1::30}}. Always."}, "more than 2 sentences"),
        ({"context": "One. Two. Three. Four."}, "'context' has more than 3"),
        ({"context": "It is {{c1::low}}."}, "'context' holds a blank"),
        ({"context": None}, "'context' missing"),
        ({"source": None}, "'source' missing"),
        ({"date": "last year"}, "'date'"),
        ({"tags": "anaemia"}, "topic id"),
        ({"tags": None}, "'tags' missing"),
        ({"status": "approved"}, "'status'"),
        ({"colour": "red"}, "not one of the fields"),
    ],
)
def test_a_malformed_card_is_a_blocking_problem_that_names_no_content(change, said):
    _, found = problems(kq=kit_q(card("Q1", **change)))
    assert (
        len(found) == 1
        and said in found[0]
        and found[0].startswith("kit_questions.md, card 1 (Q1)")
    )
    assert "ferritin" not in found[0].lower() and "CARD-SECRET" not in found[0]


# ---- one fact, one blank (#664); a statement (#201) is an older card's ----------------------------

STATEMENT = (
    "In streptococcal endocarditis, gentamicin is given at {{c1::3 mg/kg IV}} {{c2::once daily}}, "
    "with a trough below {{c3::1 mg/L}}. It is given for the first {{c4::2 weeks}}, with levels "
    "{{c5::twice weekly}}."
)


@pytest.mark.parametrize(
    "fact, cloze",
    [
        ("gentamicin/endocarditis/dose", "In endocarditis, gentamicin is {{c1::3 mg/kg}} IV."),
        ("ferritin/iron-deficiency/threshold", "Ferritin below {{c1::30}} confirms it."),
        (
            "vancomycin/meningitis/trough",
            "In meningitis, vancomycin is dosed to a trough of {{c1::15-20::mg/L}} mg/L. "
            "Levels are checked before the fourth dose.",
        ),
    ],
)
def test_a_one_blank_card_passes_the_lint(fact, cloze):
    context = "When it matters. Why it holds. The caveat."
    cards, found = problems(kq=kit_q(card("Q1", fact, cloze=cloze, context=context)))
    assert found == [] and cards[0]["fact"] == fact and cards[0]["context"] == context


@pytest.mark.parametrize(
    "fact, cloze, said",
    [
        ("gentamicin/endocarditis", STATEMENT, "an older card's"),
        ("gentamicin/endocarditis/dose", STATEMENT, "5 blanks: one fact, one blank"),
        ("a/b/c", "One. Two. Three {{c1::x}}.", "more than 2 sentences"),
        ("a/b/c", "Given at {{c1::x}} and {{y.", "not closed"),
    ],
)
def test_a_statement_or_a_long_card_is_a_blocking_problem(fact, cloze, said):
    _, found = problems(kq=kit_q(card("Q1", fact, cloze=cloze)))
    assert len(found) == 1 and said in found[0], found
    assert "Given at" not in found[0] and "One. Two" not in found[0]


def test_a_cards_group_is_its_subject_and_setting():
    assert cme.card_group("gentamicin/endocarditis/dose") == "gentamicin/endocarditis"
    assert cme.card_group("gentamicin/endocarditis") == "gentamicin/endocarditis"  # an older one
    assert cme.card_group("Gentamicin") is None


def test_sentences_are_counted_with_the_blanks_filled_and_decimals_kept():
    assert cme.cloze_sentences(STATEMENT) == 2
    assert cme.cloze_sentences("Give {{c1::7.5 mg}} IV.") == 1
    assert cme.cloze_sentences("Give {{c1::x}}. Then {{c2::y}}! Then z? Done.") == 4


def test_a_statement_verdict_and_release_go_by_its_key():
    text = "## Cards\n- gentamicin/endocarditis | verified | ESC 2023 | 2023\n"
    assert cme.card_verdict(text, "gentamicin/endocarditis")["verdict"] == "verified"
    assert cme.card_verdict(text, "gentamicin/endocarditis/dose")["verdict"] is None
    st = {}
    cme.note_card_facts(st, "S0001", [{"fact": "gentamicin/endocarditis"}])
    assert cme.card_facts_for_author(st) == {"gentamicin": ["endocarditis"]}
    assert cme.plan_fact_keys({"card_facts": cme.card_facts_for_author(st)}) == {
        "gentamicin/endocarditis"
    }


def test_the_anki_file_makes_a_statement_one_cloze_note():
    rows = cme.anki_text([{"fact": "gentamicin/endocarditis", "cloze": STATEMENT}]).splitlines()
    text, _, _, guid = rows[-1].split("\t")
    assert text == STATEMENT and guid == cme.deck_card_id("gentamicin/endocarditis")


# ---- known facts (#202): a statement blanks no fact the learner already has a card for -------------


def known_plan(*keys):
    st = {}
    cme.note_card_facts(st, "S0001", [{"fact": k} for k in keys])
    return {"card_facts": cme.card_facts_for_author(st)}


def test_a_key_nesting_with_a_known_one_is_a_judgement_call_for_the_author(tmp_path):
    """The engine cannot see what a blank is about: it points at the cards whose key nests with a
    known one (a statement over known facts, a fact under a known statement), for the author to
    check once; it never blocks, and the lines it prints name no key."""
    plan = known_plan("gentamicin/endocarditis", "vancomycin/meningitis", "x/y/z")
    files = {
        "sealed_questions.md": Q_KEYS,
        "sealed_case.md": CASE_KEY,
        "kit_questions.md": kit_q(
            card("Q1", "gentamicin/endocarditis/trough"),  # under a known statement
            card("Q2", "vancomycin/meningitis/dose", topic="NEURO-04"),  # under a known statement
        ),
        "kit_case.md": kit_c(
            card("case", "gentamicin/pyelonephritis/dose", topic="GEN-11"),  # no known statement
            card("case", "secretitis/excision/margin", topic="GEN-11"),
        ),
    }
    lint = cme.lint_round(files, plan, kits_required=False)
    found = [r for r in lint["review"] if r["rule"] == 13]
    assert [(r["file"], r["where"]) for r in found] == [
        ("kit_questions.md", "card 1 (Q1)"),
        ("kit_questions.md", "card 2 (Q2)"),
    ]
    assert "gentamicin/endocarditis" in found[0]["detail"]
    assert "vancomycin/meningitis" in found[1]["detail"]
    assert not [p for p in lint["blocking"] if "card" in p]  # never a block
    lines = [line for line in cme.lint_lines(lint) if "rule 13" in line]
    assert lines == [
        "kit_questions.md: 2 cards on a subject and setting the learner already has cards for: "
        "blank no known fact (references/standards_cards_writing.md, rule 13)"
    ]
    assert "gentamicin" not in json.dumps(cme.lint_summary(lint))
    assert cme.lint_summary(lint)["known_facts"] == 2
    details = Path(cme.write_lint_details(str(tmp_path), lint)).read_text()
    assert "## Rule 13" in details and "gentamicin/endocarditis/trough" in details
    # without the plan's fact keys (no plan, or one before #105) nothing is found
    assert [
        r for r in cme.lint_round(files, None, kits_required=False)["review"] if r["rule"] == 13
    ] == []
    assert cme.known_fact_overlaps(files, {"card_facts": None}) == []


# Issue #554 item 4: a card carries a fact one can check (a drug, a figure, a criterion), never a
# judgement call. Made-up drug and disease; the blank is what the lint reads.
JUDGEMENT_BLANKS = [
    "once clinically reasonable",
    "when clinically appropriate",
    "if clinically indicated",
    "when appropriate",
    "at the clinician's discretion",
    "case by case",
    "on clinical judgement",
    "individualised",
    "consider",
]
FACT_BLANKS = [
    "3 mg/kg",
    "twice daily",
    "below 30",
    "examplomycin",
    "a widget count above 4",
    "as needed",
    "within 1 hour",
    "two of three criteria",
    # the review of #584 (N2): a figure, a comparison or a named trigger makes it a criterion
    "once clinically stable for 24 hours",
    "considered positive above 0.5",
    "as safe as warfarin",
    "when indicated by culture",
]


def judged(blank, fact="examplomycin/secretitis/restart"):
    cloze = "In secretitis, examplomycin is restarted {{c1::%s}}." % blank
    return {
        "sealed_questions.md": Q_KEYS,
        "kit_questions.md": kit_q(card("Q1", fact, cloze=cloze)),
    }


@pytest.mark.parametrize("blank", JUDGEMENT_BLANKS)
def test_a_blank_that_holds_a_judgement_is_a_judgement_call_for_the_author(tmp_path, blank):
    lint = cme.lint_round(judged(blank), None, kits_required=False)
    found = [r for r in lint["review"] if r.get("check") == "judgement"]
    assert [(r["rule"], r["file"], r["where"]) for r in found] == [
        (13, "kit_questions.md", "card 1 (Q1)")
    ]
    assert blank in found[0]["detail"]  # the details go to lint.md, for the author only
    assert not [p for p in lint["blocking"] if "card" in p]  # never a block
    lines = [line for line in cme.lint_lines(lint) if "rule 13" in line]  # never known facts
    assert lines == [
        "kit_questions.md: 1 card whose blank is a judgement, not a fact to check: blank a drug, "
        "a figure or a criterion (references/standards_cards.md, rule 13)"
    ]
    summary = cme.lint_summary(lint)
    assert summary["judgement_cards"] == 1 and "known_facts" not in summary
    assert "examplomycin" not in json.dumps(summary) and blank not in json.dumps(summary)
    details = Path(cme.write_lint_details(str(tmp_path), lint)).read_text()
    assert "## Rule 13: cards whose blank is a judgement" in details and blank in details
    assert "## Rule 13: cards whose key nests" not in details


@pytest.mark.parametrize("blank", FACT_BLANKS)
def test_a_blank_that_holds_a_fact_is_not_flagged(blank):
    lint = cme.lint_round(judged(blank), None, kits_required=False)
    assert [r for r in lint["review"] if r.get("check") == "judgement"] == []
    assert "judgement_cards" not in cme.lint_summary(lint)


def test_a_judgement_outside_the_blanks_is_the_setting_not_the_fact():
    cloze = "Once clinically reasonable, examplomycin is restarted at {{c1::half the dose}}."
    files = {"kit_questions.md": kit_q(card("Q1", "examplomycin/secretitis/restart", cloze=cloze))}
    assert cme.judgement_cards(files) == []


def test_a_key_the_learner_has_itself_stays_the_blocking_repeat():
    plan = known_plan("gentamicin/endocarditis/dose")
    files = {"kit_questions.md": kit_q(card("Q1", "gentamicin/endocarditis/dose"))}
    assert cme.known_fact_overlaps(files, plan) == []
    _, found = cme.round_cards(
        dict(files, **{"sealed_questions.md": Q_KEYS}), known=cme.plan_fact_keys(plan)
    )
    assert len(found) == 1 and "already has a card with this fact key" in found[0]


def test_a_fact_rewritten_under_a_known_statement_is_not_sent_back():
    """A rewrite of an old one-blank card (update: yes) whose statement the learner also has is a
    card the plan asks for, not a new card under the statement: the lint does not point at it."""
    plan = known_plan("gentamicin/endocarditis", "gentamicin/endocarditis/dose")
    files = {
        "kit_questions.md": kit_q(
            card("rewrite", "gentamicin/endocarditis/dose", update="yes"),
            card("Q1", "gentamicin/endocarditis/trough"),
        )
    }
    found = cme.known_fact_overlaps(files, plan)
    assert [r["where"] for r in found] == ["card 2 (Q1)"]


def test_caps_per_item_type_come_from_one_place():
    # issue #203: the per-item caps follow from the round's budget, each type's share of it over
    # the default mix (a focused question and the case), twice over, at most the budget
    assert cme.cards_per_round() == 40
    assert cme.card_caps() == {"mcq": 15, "focused": 30, "case": 40}
    four = [card("Q1", "drug/setting/fact-%d" % n) for n in range(4)]
    _, found = problems(kq=kit_q(*four), caps={"mcq": 3, "focused": 6, "case": 10})
    assert found == ["kit_questions.md, key Q1: 4 cards, at most 3 for an mcq (rule 13)"]
    assert problems(kq=kit_q(*four), caps={"mcq": 4})[1] == []
    eleven = [card("case", "drug/setting/fact-%d" % n, topic="GEN-11") for n in range(11)]
    assert "at most 10 for a case" in problems(kc=kit_c(*eleven), caps={"case": 10})[1][0]


def test_the_lint_holds_the_round_to_its_cards_per_round():
    # issue #203: the plan's budget counts the items' cards of every kit together
    files = {
        "sealed_questions.md": Q_KEYS,
        "sealed_case.md": CASE_KEY,
        "kit_questions.md": kit_q(*[card("Q1", "drug/setting/fact-%d" % n) for n in range(3)]),
        "kit_case.md": kit_c(
            *[card("case", "drug/case/fact-%d" % n, topic="GEN-11") for n in range(2)]
        ),
    }
    caps = cme.card_caps()
    assert cme.round_cards(files, caps=caps, plan={"cards_per_round": 5})[1] == []
    assert cme.round_cards(files, caps=caps, plan={"cards_per_round": 4})[1] == [
        "the kits hold 5 cards for the round's items, at most 4 (the plan's cards_per_round; "
        "one fact, one card): "
        "keep the gap items' cards first, then those a wrong answer would hurt most (rule 13)"
    ]


def test_the_old_default_budget_reads_as_the_new_one_unless_the_learner_set_it():
    # one fact, one blank (#664): a ledger that stored the old default (16) takes the new one
    assert cme.cards_per_round({"config": {"cards_per_round": 16}}) == 40
    assert cme.cards_per_round({"config": {"cards_per_round": 16, "usage": "economy"}}) == 20
    own = {"config": {"cards_per_round": 16, "set_by_learner": ["cards_per_round"]}}
    assert cme.cards_per_round(own) == 16


@pytest.mark.parametrize(
    "budget, mix, caps",
    [
        (16, {"mcqs": 3, "focused": 0, "case": True}, {"mcq": 6, "focused": 11, "case": 16}),
        (40, {"mcqs": 0, "focused": 1, "case": True}, {"mcq": 15, "focused": 30, "case": 40}),
        (2, {"mcqs": 3, "focused": 2, "case": True}, {"mcq": 1, "focused": 1, "case": 2}),
        (16, {"mcqs": 0, "focused": 0, "case": False}, {"mcq": 6, "focused": 11, "case": 16}),
    ],
)
def test_the_caps_per_item_are_spread_from_the_budget_over_the_mix(budget, mix, caps):
    st = {"config": dict(mix, cards_per_round=budget, set_by_learner=["cards_per_round"])}
    assert cme.cards_per_round(st) == budget and cme.card_caps(st) == caps


def test_one_fact_key_one_card():
    _, found = problems(kq=kit_q(card("Q1"), card("Q2", topic="NEURO-04")))
    assert found == [
        "one fact key on 2 cards (kit_questions.md card 1, kit_questions.md card 2): "
        "one fact key, one card (rule 13)"
    ]


def test_a_card_must_name_an_item_of_its_own_kit_and_never_sit_in_a_sealed_file():
    _, found = problems(kq=kit_q(card("case", topic="GEN-11")))
    assert "it names case, which is not an item of sealed_questions.md" in found[0]
    _, found = problems(kc=kit_c(card("Q1")))
    assert "it names Q1, which is not an item of sealed_case.md" in found[0]
    _, found = problems(questions=Q_KEYS + card("Q1"))
    assert found == [
        "sealed_questions.md holds a card: cards go in the kit (kit_questions.md), under "
        "'## Cards' (rule 13)"
    ]
    _, found = problems(kq=kit_q("<!-- card: Q1 -->\nfact: a/b/c\n"))
    assert "a card is not closed" in found[0]


def test_keys_blocks_a_bad_card_and_prints_no_content(rnd):
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("kit_questions.md", kit_q(card("Q1", fact="Ferritin")))
    r = rnd.run("keys", rnd.path, ok=False)
    assert r.returncode == 1
    out = json.loads(r.stdout)
    assert any("kit_questions.md, card 1 (Q1)" in p and "fact key" in p for p in out["problems"])
    assert (
        "CARD-SECRET" not in r.stdout
        and "CARD-CONTEXT" not in r.stdout
        and "erritin" not in r.stdout
    )


def test_the_plan_tells_the_author_the_caps(rnd):
    rnd.start()
    plan = rnd.read_json("plan.json")
    assert plan["cards_per_round"] == 40  # issue #203: the round's budget, then the caps per item
    assert plan["card_caps"] == {"mcq": 13, "focused": 26, "case": 40}


# ---- sealed until graded --------------------------------------------------------------------------


def secrets(text):
    return "CARD-SECRET" in text or "CARD-CONTEXT" in text or "card:" in text


def test_present_never_prints_a_card(rnd):
    rnd.start()
    # a card written by mistake inside the present block is not shown either
    rnd.write(
        "sealed_questions.md", Q_KEYS.replace("<!-- /present -->", card("Q1") + "<!-- /present -->")
    )
    rnd.write("sealed_case.md", CASE_KEY)
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    for block in ("questions", "case", "bank"):
        r = rnd.run("present", "--work", rnd.path, "--block", block)
        assert r.stdout.strip() and not secrets(r.stdout), block


def closed(rnd):
    rnd.write("B.md", "Reflection verbatim")
    return rnd.close()


CHECKED_SOURCE = "BSG guideline on iron deficiency anaemia, section 4"


def verdicts(*facts):
    """The checker's card verdicts in an evidence file (evidence_check.md §8, issue #103): verified."""
    return "## Cards\n\n" + "".join(
        "- %s | verified | %s | 2021-05\n" % (f, CHECKED_SOURCE) for f in facts
    )


def checked(rnd, *facts):
    """Every card verified by the checker (all `facts` when none are named)."""
    facts = facts or (
        "ferritin/iron-deficiency/threshold",
        "lumbar-puncture/thunderclap-headache/timing",
        "secretitis/excision/margin",
    ) + tuple("drug/setting/fact-%d" % n for n in range(14))
    rnd.write("evidence_questions.md", verdicts(*facts))
    rnd.write("evidence_case.md", verdicts(*facts))
    return rnd


def with_cards(rnd, grades=GRADES):
    play(rnd, grades=grades)
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    return checked(rnd)


def test_save_releases_the_cards_of_the_items_graded_into_the_session_document(rnd):
    out = with_cards(rnd).save()
    assert out["cards"] == {"released": 3, "sealed": 0, "dropped": 0, "unchecked": 0}
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    cards = doc["cards"]
    assert [c["item"] for c in cards] == ["Q1", "case", "Q2"]  # the gaps' cards first
    assert all(tuple(c) == cme.CARD_SHAPE for c in cards)
    q1, case, q2 = cards
    assert (case["from_gap"], case["gap"]) == (True, None)  # a gap opened on its topic
    assert (q1["from_gap"], q1["gap"]) == (True, "G0001")  # the item retested a gap
    assert q2["from_gap"] is False
    assert q1["fact"] == "ferritin/iron-deficiency/threshold" and q1["tags"] == [
        "HEME-01",
        "extra-tag",
    ]
    # the source and date on the card's back are those the checker verified (issue #103)
    assert (q1["status"], q1["session"], q1["source"], q1["date"]) == (
        "verified",
        "S0001",
        CHECKED_SOURCE,
        "2021-05",
    )
    # the ledger and the page never hold them
    assert not secrets(json.dumps(rnd.read_json("publish", "data", "state.json")))
    assert not secrets(json.dumps(rnd.read_json("publish", "data", "page.json")))


def test_a_round_stopped_before_its_case_keeps_the_case_cards_sealed(rnd):
    stopped = dict(GRADES, items=GRADES["items"][:2], gaps=[])
    out = with_cards(rnd, grades=stopped).save()
    assert out["keys"]["not_graded"] == ["case"]
    assert out["cards"] == {"released": 2, "sealed": 1, "dropped": 0, "unchecked": 0}
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert [c["item"] for c in doc["cards"]] == ["Q1", "Q2"]
    assert "secretitis" not in json.dumps(doc["cards"])
    out = closed(rnd)
    assert out["cards"]["count"] == 2
    assert "secretitis" not in Path(out["cards"]["anki"]).read_text(encoding="utf-8")


def test_a_card_beyond_its_cap_or_malformed_is_left_out_at_save_with_a_warning(rnd):
    with_cards(rnd)
    rnd.write(
        "kit_questions.md",
        kit_q(
            *[card("Q1", "drug/setting/fact-%d" % n) for n in range(14)],
            card("Q2", "bad key", topic="NEURO-04"),
        ),
    )
    out = rnd.save()
    assert out["cards"] == {
        "released": 14,
        "sealed": 0,
        "dropped": 0,
        "unchecked": 0,
    }  # 13 for Q1 (its cap: 40 cards over three MCQs and the case), the case's one
    assert any("2 card(s) of the items graded were left out" in w for w in out["warnings"])


def test_save_releases_no_more_than_the_cards_per_round_gap_cards_first(tmp_path):
    # issue #203: a budget of 2 keeps the two gap cards (Q1 retests a gap, the case opened one)
    rnd = Round(tmp_path).setup(config={"cards_per_round": 2})
    out = with_cards(rnd).save()
    assert out["cards"]["released"] == 2
    assert any("1 card(s) of the items graded were left out" in w for w in out["warnings"])
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert [c["item"] for c in doc["cards"]] == ["Q1", "case"]


def test_a_round_without_cards_saves_as_before(rnd):
    out = play(rnd).save()
    assert "cards" not in out
    assert "cards" not in rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert "cards" not in closed(rnd)


# ---- the Anki file at the close -------------------------------------------------------------------


def test_close_writes_the_released_cards_as_an_anki_import_file(rnd):
    with_cards(rnd).save()
    out = closed(rnd)
    anki = out["cards"]["anki"]
    assert out["cards"]["count"] == 3 and out["cards"]["from_gap"] == 2
    assert anki == os.path.join(rnd.path, "anki", "clinical-cme-cards-S0001.txt")
    text = Path(anki).read_text(encoding="utf-8")
    head = [ln for ln in text.splitlines() if ln.startswith("#")]
    assert head == [
        "#separator:tab",
        "#html:false",
        "#notetype:Cloze",
        "#deck:Clinical CME",
        "#tags column:3",
        "#guid column:4",
    ]
    rows = list(
        csv.reader(
            io.StringIO("\n".join(ln for ln in text.splitlines() if not ln.startswith("#"))),
            delimiter="\t",
        )
    )
    assert len(rows) == 3 and all(len(r) == 4 for r in rows)
    q1 = rows[0]
    assert q1[0].count("{{c1::") == 1 and "CARD-SECRET" in q1[0]
    assert (
        q1[1]
        == "CARD-CONTEXT the first test in microcytic anaemia. — Source: %s (2021-05)"
        % CHECKED_SOURCE
    )
    assert q1[2].split() == ["clinical-cme", "HEME-01", "extra-tag", "clinical-cme::gap"]
    assert len({r[3] for r in rows}) == 3
    # the same fact key gives the same GUID, so importing it again updates the note
    assert (
        cme.anki_text([{"fact": "a/b/c", "cloze": "x {{c1::y}}"}]).splitlines()[-1].split("\t")[3]
        == cme.anki_text([{"fact": "a/b/c", "cloze": "changed {{c1::z}}"}])
        .splitlines()[-1]
        .split("\t")[3]
    )


def test_tabs_newlines_and_quotes_cannot_break_a_row():
    text = cme.anki_text(
        [
            {
                "fact": "a/b/c",
                "cloze": 'a "quoted"\tword\n{{c1::y}}',
                "context": "line\nbreak",
                "source": "s",
                "date": "2020",
                "tags": ["T 1"],
            }
        ]
    )
    rows = list(csv.reader(io.StringIO(text.split("#guid column:4\n", 1)[1]), delimiter="\t"))
    assert rows == [
        [
            'a "quoted" word {{c1::y}}',
            "line break — Source: s (2020)",
            "clinical-cme T_1",
            rows[0][3],
        ]
    ]


# ---- review fixes: no card in a draft, a broken card marker, re-runs, the preset seam, Anki comments -----


def test_present_refuses_a_block_with_a_card_marker_that_is_not_a_whole_card(rnd):
    rnd.start()
    broken = "<!-- card: Q1 -->\nfact: a/b/c\ncloze: CARD-SECRET {{c1::x}}\n"
    rnd.write(
        "sealed_questions.md", Q_KEYS.replace("<!-- /present -->", broken + "<!-- /present -->")
    )
    rnd.write("sealed_case.md", CASE_KEY)
    r = rnd.run("present", "--work", rnd.path, "--block", "questions", ok=False)
    assert r.returncode != 0 and "CARD-SECRET" not in r.stdout + r.stderr


def test_a_draft_never_copies_a_card(rnd):
    from test_forms import answered, fill, form
    from test_prepared_feedback import KIT_CASE, KIT_QUESTIONS, draft, marked, read

    def kits():
        # a card written by mistake inside a prepared block, and one after the Reading notes
        rnd.write(
            "kit_questions.md",
            KIT_QUESTIONS.replace("<!-- /block -->", card("Q1") + "<!-- /block -->", 1)
            + "\n## Cards\n"
            + Q_CARDS[1],
        )
        rnd.write(
            "kit_case.md", KIT_CASE + card("case", "secretitis/excision/margin", topic="GEN-11")
        )

    answered(rnd, "questions")
    kits()
    marked(rnd)
    draft(rnd, "questions")
    assert not secrets(read(rnd, "draft_questions.md"))
    answered(rnd, "questions", "case", "final")
    kits()
    rnd.write("round.json", fill(form(rnd)))
    draft(rnd, "case")
    text = read(rnd, "draft.md")
    assert (
        "READING-POINTER" in text and "Prepared text for case model" in text and not secrets(text)
    )


def test_save_and_close_run_again_release_each_card_once(rnd):
    with_cards(rnd).save()
    out = rnd.save()
    assert out["cards"] == {"released": 3, "sealed": 0, "dropped": 0, "unchecked": 0}
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert sorted(c["fact"] for c in doc["cards"]) == sorted({c["fact"] for c in doc["cards"]})
    first = closed(rnd)
    text = Path(first["cards"]["anki"]).read_text(encoding="utf-8")
    again = rnd.close()
    assert again["cards"] == first["cards"]
    assert Path(again["cards"]["anki"]).read_text(encoding="utf-8") == text
    assert os.listdir(os.path.dirname(again["cards"]["anki"])) == ["clinical-cme-cards-S0001.txt"]


def test_close_names_the_anki_files_delivery_a_folder_store_attaches_it(rnd):
    # issue #132: the file is in the work folder, which the learner cannot open: close says to attach it
    with_cards(rnd).save()
    out = closed(rnd)
    deliver = out["cards"]["deliver"]
    assert deliver["attach"] == out["cards"]["anki"] and os.path.isfile(deliver["attach"])
    assert deliver["to"] == "the close message" and deliver["deck"] is False
    assert "attach" in deliver["step"] and out["cards"]["anki"] in deliver["step"]
    assert "work folder" in deliver["step"]


def test_save_takes_the_caps_from_the_ledger(rnd, monkeypatch):
    # the seam for issue #113: the caps `save` applies come from card_caps(ledger)
    with_cards(rnd)
    rnd.write(
        "kit_questions.md", kit_q(*[card("Q1", "drug/setting/fact-%d" % n) for n in range(3)])
    )
    seen = []
    monkeypatch.setattr(
        cme, "card_caps", lambda st=None: seen.append(st) or {"mcq": 1, "focused": 6, "case": 10}
    )
    monkeypatch.setattr(cme, "cards_per_round", lambda st=None: 16)
    rnd_items = {"items": [{"key": "Q1", "topic": "HEME-01"}, {"key": "case", "topic": "GEN-11"}]}
    ledger = {"profile": {}}
    released, counts = cme.release_cards(
        rnd.path, rnd_items, {"Q1", "case"}, "S0001", cme.dt.date(2026, 11, 28), [], ledger
    )
    assert [c["item"] for c in released] == ["Q1", "case"] and counts[
        "sealed"
    ] == 0  # one for Q1: its cap
    assert seen == [ledger]


def test_a_cloze_starting_with_a_hash_is_not_read_as_a_comment_by_anki():
    text = cme.anki_text(
        [
            {
                "fact": "a/b/c",
                "cloze": "#1 cause is {{c1::y}}",
                "context": "c",
                "source": "s",
                "date": "2020",
                "tags": [],
            }
        ]
    )
    body = text.split("#guid column:4\n", 1)[1]
    assert not body.startswith("#")
    assert list(csv.reader(io.StringIO(body), delimiter="\t"))[0][0] == "#1 cause is {{c1::y}}"


def test_save_releases_one_card_per_fact_key_within_the_round(rnd):
    # a round written live reaches `save` without the lint: two cards on one fact key (here Q2's and
    # the case's under Q1's) are released once, the first kept, the rest counted in `repeated`
    with_cards(rnd)
    fact = "ferritin/iron-deficiency/threshold"
    rnd.write("kit_questions.md", kit_q(card("Q1", fact), card("Q2", fact, topic="NEURO-04")))
    rnd.write("kit_case.md", kit_c(card("case", fact, topic="GEN-11")))
    out = rnd.save()
    assert out["cards"] == {"released": 1, "sealed": 0, "dropped": 0, "unchecked": 0, "repeated": 2}
    assert any(
        "2 card(s) were not released: their fact key is on a card released earlier in this round"
        in w
        for w in out["warnings"]
    )
    assert not any("already has a card" in w for w in out["warnings"])
    assert [
        (c["item"], c["fact"])
        for c in rnd.read_json("publish", "data", "sessions", "S0001.json")["cards"]
    ] == [("Q1", fact)]
    assert "CARD-SECRET" not in json.dumps(out) and fact not in json.dumps(out)
    # run again, the same
    assert rnd.save()["cards"]["repeated"] == 2
