# SPDX-License-Identifier: MIT
"""Issue #795 (spec #793, decision 11 and the owner's decision of 2026-12-23): a review that a
physician chose for the library may decide an answer and go on a card once a reading that did not
write its claim agrees. Where it and a guideline disagree, the key holds both answers and a reasoned
answer for either is a hit. Doses, thresholds and figures follow their own rule. Widgets throughout."""

import json

import pytest

from conftest import SKILL
from examples import cme
from test_claims_checks import bank, claim, compose_one_card, folder_with, jsonl, read, write
from test_claims_format import claim as bank_claim
from test_forms import answered, fill, finish, form, item
from test_keys import Q_KEYS
from test_prepared_feedback import draft, kits, marked
from test_second_source import PAPER_A, PAPER_B
from test_work_folder import rnd  # noqa: F401  (the fixture)

# ---------------------------------------------------------------- what the claim may do


def may(standing, signed_only=False, **fields):
    c = cme.claim_record(bank_claim("c1", tier=3, standing=standing, **fields))
    u = cme.claim_uses(cme.new_bank([c]), "c1", signed_only=signed_only)
    marks = "".join(k[0].upper() if u[k] else "-" for k in ("key", "teach", "card"))
    return marks, u["why"], cme.claim_card_waits(cme.new_bank([c]), "c1")


FIGURES = [
    {"kind": "dose"},
    {"kind": "threshold"},
    {"kind": "recommendation", "statement": "Give widgets 5 mg daily."},
]


def test_an_endorsed_review_teaches_at_once_and_keys_after_a_separate_reading():
    assert may("checked", endorsed=True)[0] == "-T-"
    assert may("corroborated", endorsed=True) == ("KTC", [], False)
    assert may("signed", endorsed=True)[0] == "KTC"
    assert may("contested", endorsed=True)[0] == "---"


def test_a_review_found_on_the_web_keeps_its_rules():
    assert [may(s)[0] for s in ("checked", "corroborated", "signed")] == ["-T-", "-TC", "-TC"]
    assert [may(s, kind="dose")[0] for s in ("checked", "corroborated", "signed")] == ["---"] * 3


@pytest.mark.parametrize("fields", FIGURES)
def test_an_endorsed_figure_needs_its_own_rule_and_no_second_source(fields):
    marks, why, waits = may("checked", endorsed=True, **fields)
    assert marks == "---" and any("second, independent source" in w for w in why) and not waits
    # two readings that agree stand where a signature does (#840)
    assert may("corroborated", endorsed=True, **fields)[0] == "KTC"
    marks, why, waits = may("corroborated", signed_only=True, endorsed=True, **fields)
    assert marks == "---" and waits is True  # required: the signature is all it lacks
    assert not any("independent source" in w for w in why)
    assert may("signed", endorsed=True, **fields)[0] == "KTC"


def test_an_endorsed_guideline_claim_is_a_guideline_claim():
    for standing in ("checked", "corroborated", "signed"):
        one = cme.claim_record(bank_claim("c1", standing=standing, endorsed=True))
        two = cme.claim_record(bank_claim("c1", standing=standing))
        assert cme.claim_uses(cme.new_bank([one]), "c1") == cme.claim_uses(
            cme.new_bank([two]), "c1"
        )


def test_an_unsigned_figure_of_an_endorsed_review_waits_and_is_not_marked_unsigned(tmp_path):
    # the owner's setting for unsigned cards (#756) takes no figure that may not be taught
    b1 = bank("b1", "corroborated", kind="dose", tier=3, type="review", endorsed=True)
    pool = cme.new_bank([cme.claim_record({k: v for k, v in b1.items() if k != "uses"})])
    b1["uses"] = cme.claim_uses(pool, "b1", signed_only=True)
    text = compose_one_card(tmp_path / "a", [b1], plan_claims=[b1], signed_only=True)
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "waiting" and "unsigned" not in v
    # read once only, it is neither taught nor carded, whoever chose the review (#840)
    once = dict(b1, standing="checked")
    pool = cme.new_bank([cme.claim_record({k: v for k, v in once.items() if k != "uses"})])
    once["uses"] = cme.claim_uses(pool, "b1")
    assert not any(once["uses"][k] for k in ("key", "teach", "card"))
    assert cme.claim_card_unsigned(pool, "b1") is False
    text = compose_one_card(tmp_path / "b", [once], plan_claims=[once])
    assert "unsigned" not in cme.card_verdict(text, "widget/tuning/0")


def test_an_author_cannot_endorse_a_claim_of_its_own(tmp_path):
    folder = folder_with(tmp_path, [claim("qc1", tier=3, type="review", endorsed=True)])
    write(folder, "claims_verdicts_questions.jsonl", jsonl([{"id": "qc1", "verdict": "confirmed"}]))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    assert cme.checks_compose(folder, {}, "2026-12-24")["keys_not_signed"] == 1


# ---------------------------------------------------------------- a key with two positions


def two_sided(
    tmp_path,
    one=None,
    two=None,
    model="b1, b2",
    teach="b1, b2",
    key="b1, b2",
    pair="b1, b2",
    revised=False,
    checker=(),
):
    """finish-prepare on Q1, whose rubric accepts the guideline's answer and the review's."""
    b1 = dict(bank("b1", "corroborated"), **(one or {}))
    b2 = dict(bank("b2", "corroborated", tier=3, type="review", endorsed=True), **(two or {}))
    folder = folder_with(tmp_path, [b1, b2], plan_claims=[b1, b2])
    write(
        folder,
        "sealed_questions.md",
        "<!-- key: Q1 -->\ntype: focused\n<!-- /key -->\n<!-- rubric: Q1 -->\n"
        "- either [%s]: tune it or leave it, with the reason :: Tune it, or say why not\n"
        "<!-- /rubric -->\nTune it, or leave it [%s].\n"
        "<!-- present: questions -->\nQ1. A widget hums. What do you do?\n<!-- /present -->\n"
        % (pair, key),
    )
    write(
        folder,
        "kit_questions.md",
        "## Q1\n<!-- block: Q1 model -->\nBoth are defended [%s].\n<!-- /block -->\n"
        "<!-- block: Q1.1 teach -->\nThey weigh noise differently [%s].\n<!-- /block -->\n"
        % (model, teach),
    )
    write(folder, "claims_verdicts_questions.jsonl", "")
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    if revised:  # the one revision is behind it, and the item was read again
        cme.checks_recheck(folder, "sealed_questions.md")
        for name in ("claims_verdicts", "solver", "item_check"):
            write(folder, name + "_questions.jsonl", jsonl([{"end": True}]))
    if checker:
        write(folder, "item_check_questions.jsonl", jsonl(list(checker) + [{"end": True}]))
    out = cme.checks_compose(folder, {}, "2026-12-24", revised=revised)
    return out, read(folder, "evidence_questions.md")


def test_a_key_may_hold_a_guidelines_answer_and_an_endorsed_reviews(tmp_path):
    out, text = two_sided(tmp_path)
    assert out["findings"] == {} and out["send_back"] is False
    assert set(cme.checks_experts(text)) == {"Q1 model", "Q1.1 teach"}  # and the mark is there


SIGNED = {"standing": "signed", "signed": "2026-12-20"}


@pytest.mark.parametrize(
    "change, why",
    [
        ({"two": {"endorsed": None}}, "endorsed review's"),
        ({"two": {"tier": 1, "type": "guideline"}}, "endorsed review's"),
        ({"one": {"tier": 2}}, "endorsed review's"),
        ({"pair": "b1, b9"}, "no claims file holds"),
        ({"key": "b1"}, "the key does not cite both"),
        ({"model": "b1"}, "the block Q1 model does not cite both"),
        ({"teach": "b2"}, "the block Q1.1 teach does not cite both"),
        (
            {"one": {"uses": {"key": False, "teach": True, "card": False, "why": []}}},
            "may not carry a key",
        ),
        ({"one": {"kind": "dose"}, "two": {"kind": "dose"}}, "key the item on another point"),
        ({"one": {"kind": "dose", **SIGNED}, "two": {"kind": "dose"}}, "the signed claim's (b1)"),
        ({"one": {"kind": "dose"}, "two": {"kind": "dose", **SIGNED}}, "the signed claim's (b2)"),
    ],
)
def test_two_positions_that_do_not_stand_go_back_once_and_are_shown(tmp_path, change, why):
    out, text = two_sided(tmp_path, **change)
    assert out["findings"]["either"] == 1 and out["send_back"] is True
    assert any("two positions" in f and why in f for f in cme.checks_flags(text)["Q1 model"])


GUIDELINES = "the guideline's answer"
REVIEWS = "the review's answer"


@pytest.mark.parametrize(
    "change, whose",
    [
        ({"one": {"kind": "dose", **SIGNED}, "two": {"kind": "dose"}}, GUIDELINES),
        ({"one": {"kind": "dose"}, "two": {"kind": "dose", **SIGNED}}, REVIEWS),
        ({"one": {"kind": "dose", **SIGNED}, "two": {"kind": "dose", **SIGNED}}, None),
        ({"one": {"kind": "dose"}, "two": {"kind": "dose"}}, None),
        ({"two": {"endorsed": None}}, GUIDELINES),
        ({"one": {"uses": {"key": False, "teach": True, "card": False, "why": []}}}, REVIEWS),
        ({"key": "b1"}, None),
    ],
)
def test_two_positions_that_do_not_stand_after_the_revision_give_no_mark_for_either_side(
    rnd,  # noqa: F811
    tmp_path,
    change,
    whose,
):
    """From finish-prepare --revised to the form and the draft: the finding stands, one answer counts."""
    (tmp_path / "checks").mkdir()
    out, text = two_sided(tmp_path / "checks", revised=True, **change)
    assert out["findings"]["either"] == 1 and out["send_back"] is False
    counts = cme.checks_either(text)
    assert list(counts) == [("Q1", 1)]
    assert counts["Q1", 1] is None if whose is None else counts["Q1", 1].startswith(whose)
    # the same finding on this round's Q2, whose first element is an `either`
    rnd.write("evidence_questions.md", text.replace("Q1.1", "Q2.1").replace("Q1 model", "Q2 model"))
    answered(rnd, "questions", questions=EITHER)
    kits(rnd)
    q2 = item(form(rnd), "Q2")
    first = q2["rubric"][0]
    assert "either" not in first and "reason" not in first and "either" not in q2["given"]
    said = q2["given"]["one_answer"]
    assert ("Q2.1: only %s" % whose in said) if whose else ("Q2.1: neither is settled" in said)
    assert "b1" not in said and "b2" not in said
    marked(rnd)
    assert "both are defended" not in read(rnd.path, draft(rnd, "questions")["file"])


def test_a_checkers_line_of_the_engines_kind_never_takes_the_place_of_its_finding(tmp_path):
    line = {"kind": "either", "item": "Q1", "block": "Q1 model", "note": "Two answers are fine."}
    one, two = {"kind": "dose", **SIGNED}, {"kind": "dose"}
    for name in "ab":
        (tmp_path / name).mkdir()
    out, text = two_sided(tmp_path / "a", one=one, two=two, revised=True, checker=[line])
    assert out["findings"]["either"] == 1
    assert cme.checks_either(text)["Q1", 1].startswith(GUIDELINES)
    assert "Two answers are fine." in text  # what the checker saw is still shown
    # where the engine finds nothing, the checker's line refuses nothing
    out, text = two_sided(tmp_path / "b", checker=[line])
    assert "either" not in out["findings"] and out["send_back"] is False
    assert cme.checks_either(text) == {}


def test_an_authors_own_endorsement_gives_no_second_answer(tmp_path):
    """`endorsed` is the bank's to say; the author's own is not believed, whatever corroborates it."""
    own = claim("qc1", tier=3, type="review", endorsed=True, **PAPER_A)
    other = claim("qc2", tier=3, type="review", **PAPER_B)
    b1 = bank("b1", "corroborated")
    folder = folder_with(tmp_path, [own, other, b1], plan_claims=[b1])
    write(
        folder,
        "sealed_questions.md",
        "<!-- key: Q1 -->\ntype: focused\n<!-- /key -->\n<!-- rubric: Q1 -->\n"
        "- either [b1, qc1]: tune it or leave it :: Tune it\n<!-- /rubric -->\n"
        "Tune it, or leave it [b1, qc1].\n<!-- present: questions -->\nQ1. A widget hums.\n"
        "<!-- /present -->\n",
    )
    write(
        folder,
        "kit_questions.md",
        "## Q1\n<!-- block: Q1 model -->\nBoth are defended [b1, qc1].\n<!-- /block -->\n"
        "<!-- block: Q1.1 teach -->\nThey weigh noise differently [b1, qc1].\n<!-- /block -->\n",
    )
    verdicts = [{"id": "qc1", "verdict": "confirmed"}]
    verdicts.append({"id": "qc2", "verdict": "confirmed", "same_as": "qc1"})
    write(folder, "claims_verdicts_questions.jsonl", jsonl(verdicts))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    out = cme.checks_compose(folder, {}, "2026-12-24")
    assert out["findings"].get("either") == 1 and out["send_back"] is True
    counts = cme.checks_either(read(folder, "evidence_questions.md"))
    assert counts["Q1", 1].startswith(GUIDELINES)


def test_a_mark_raised_after_the_draft_needs_its_reason_too(rnd):  # noqa: F811
    answered(rnd, "questions", "case", questions=EITHER)
    f = fill(form(rnd))
    r = finish(rnd, f)
    assert r.returncode != 0 and "side taken on Q2.1" in r.stdout


def test_an_either_line_out_of_form_stops_the_lint():
    def said(line):
        text = "<!-- rubric: Q1 -->\n- %s\n<!-- /rubric -->\n" % line
        rubrics, problems = cme.parse_rubrics(text)
        return rubrics["Q1"][0], problems

    e, problems = said("either [lib-1, pas-2]: tune it :: Tune it")
    assert (
        e == {"element": "tune it", "step": "Tune it", "either": ["lib-1", "pas-2"]}
        and not problems
    )
    for bad in (
        "either [lib-1]: tune it",
        "either [a1, a1]: tune it",
        "either [a1, a2]:",
        "either [a1, a2] x",
    ):
        assert "either [" in said(bad)[1][0], bad
    assert said("either tune it or leave it")[1] == []  # plain words


EITHER = Q_KEYS.replace("- RUBRIC-DECISION:", "- either [lib-1, pas-2]: RUBRIC-DECISION:", 1)


def test_a_side_without_a_reason_is_no_full_mark(rnd):  # noqa: F811
    assert EITHER != Q_KEYS
    answered(rnd, "questions", questions=EITHER)
    kits(rnd)
    q2 = item(form(rnd), "Q2")
    first, second = q2["rubric"]
    assert first["either"] is True and first["reason"] == "" and "either" not in second
    assert "lib-1" not in json.dumps(q2) and "Either is a hit" in q2["given"]["either"]
    assert "either" not in (item(form(rnd), "Q1").get("given") or {})
    f = marked(rnd)  # Q2.1 a hit, no reason given
    assert "`reason` for the side taken on Q2.1" in draft(rnd, "questions", ok=False)["error"]
    item(f, "Q2")["rubric"][0]["reason"] = "because the scan was late"
    rnd.write("round.json", f)
    text = read(rnd.path, draft(rnd, "questions")["file"])
    assert "both are defended" in text and "lib-1" not in text
    # or the mark is partial, with its cause, and needs no reason
    item(f, "Q2")["rubric"][0].update(
        mark="partial", reason="", cause="synthesis", note="named it", asks="reasoning"
    )
    rnd.write("round.json", f)
    draft(rnd, "questions")


def test_an_item_with_one_answer_says_nothing_of_two(rnd):  # noqa: F811
    answered(rnd, "questions")
    kits(rnd)
    marked(rnd)
    assert "both are defended" not in read(rnd.path, draft(rnd, "questions")["file"])


def test_a_dispute_of_such_an_answer_is_recorded_like_any_other(rnd):  # noqa: F811
    answered(rnd, "questions", "case", questions=EITHER)
    f = fill(form(rnd))
    q2 = item(f, "Q2")
    q2["rubric"][0]["reason"] = "because the scan was late"
    q2["mastery"] = 4
    f["grade_changes"] = [
        {
            "item": "Q2",
            "topic": q2["topic"],
            "from": 3,
            "to": 4,
            "outcome": "both_defensible",
            "fault": "neither",
        }
    ]
    r = finish(rnd, f)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_authors_brief_gives_the_form_the_engine_reads():
    with open(SKILL + "/references/author_claims.md", encoding="utf-8") as fh:
        text = " ".join(fh.read().split())
    line = text[text.index("`- either [") + 1 :].split("`", 1)[0]
    rubrics, problems = cme.parse_rubrics("<!-- rubric: Q1 -->\n%s\n<!-- /rubric -->\n" % line)
    assert problems == [] and len(rubrics["Q1"][0]["either"]) == 2
