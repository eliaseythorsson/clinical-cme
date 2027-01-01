# SPDX-License-Identifier: MIT
"""Issue #925 (spec #920, part 2; ADR 0051): which fault of a round prepared claims first goes back to
its author, and which is mended without him. The checker, who has the source open, writes a narrower
sentence in place of a teaching sentence that says more than its source, and the engine puts it in at
the first check, takes the sentence out, or leaves it in where neither is shown to be safe; the
examiner is told each time. Only what bears on an answer, a dose or its limit starts a second
pass. Each test plays the helpers by writing their files, runs `turn --prepare`, and reads what is
printed, written and published. Widgets, and made-up sentences on drugs: never guideline text."""

import json
import os
import re

import pytest

from conftest import SKILL
from examples import cme, concept_checked
from test_author_claims import decided
from test_claims_checks import MENDED, claim, drafted, jsonl, mended, read, ruled, write
from test_guideline_tags import lines
from test_judged_style import last_check
from test_round_cost import unpacked
from test_turn_prepare import roles, turn

QUESTIONS, CASE = "kit_questions.md", "kit_case.md"
FILES = (QUESTIONS, CASE, "sealed_questions.md", "sealed_case.md")
KINDS = [k for k in cme.CLAIM_KINDS if k not in ("dose", "threshold")]
# what the round's own claims say, a fact: only a block whose claims are on facts loses a sentence
FACT = "Widgets hum when cold, and rust spreads."
# what a block of the kit says before a test puts something there: of `item 1`, as `Q1` reads as a dose (`q1h`)
FILLER = "SEALED prepared text for %s, as the learner will read it [%s]."


# ---- the helpers' side


def kit_of(block):
    return CASE if block.startswith("case") else QUESTIONS


def put(w, block, body):
    """The kit's block `block` holding `body`; one the kit has not is added to its item."""
    folder, kit = w.p("next"), kit_of(block)
    text = read(folder, kit)
    whole = "<!-- block: %s -->\n%s\n<!-- /block -->" % (block, body)
    rx = r"<!-- block: %s -->\n.*?\n<!-- /block -->" % re.escape(block)
    text, n = re.subn(rx, lambda m: whole, text, count=1, flags=re.S)
    if not n:
        head = "## Blocks\n" if kit == CASE else "## %s\n" % block[:2]
        assert head in text
        text = text.replace(head, head + whole + "\n", 1)
    write(folder, kit, text)


def block_text(text, block):
    m = re.search(r"<!-- block: %s -->\n(.*?)\n?<!-- /block -->" % re.escape(block), text, re.S)
    return m.group(1) if m else None


def fact(cid, statement=FACT, **fields):
    """A claim that gives no advice: of a kind by which a change can be shown to be safe."""
    return claim(cid, **dict({"kind": "mechanism", "statement": statement}, **fields))


def add_claims(w, *more, part="questions"):
    with open(w.p("next", "claims_%s.jsonl" % part), "a", encoding="utf-8") as fh:
        fh.write(jsonl(more))


def finding(kind, block, sentence=None, narrowed=None, item=None, **more):
    item = item or ("case" if str(block or "").startswith("case") else "Q1")
    out = {"kind": kind, "item": item, "block": block, "sentence": sentence, "narrowed": narrowed}
    out = {k: v for k, v in out.items() if v is not None}
    return dict(out, note="made up: what the claim holds", **more)


def checker(
    w, verdicts=None, findings=(), says="the page says widgets are tuned once a month", rulings=None
):
    """The round's one checker writes its files: a verdict on each claim listed for it (confirmed
    unless `verdicts` says otherwise), the blind solve, a ruling on each action listed for it (`rulings`: as
    `ruled` takes them), and its findings, each in its item's part."""
    folder = w.p("next")
    for part, items in (("questions", ("Q1", "Q2")), ("case", ("case",))):
        rows = []
        for c in cme.checks_lines(w.p("next", "claims_to_check_%s.jsonl" % part)):
            verdict = (verdicts or {}).get(c["id"], "confirmed")
            rows.append({"id": c["id"], "verdict": verdict})
            if verdict != "confirmed":
                rows[-1]["says"] = says
        write(folder, "claims_verdicts_%s.jsonl" % part, jsonl(rows))
        solved = [{"item": i, "answer": "tune the widget"} for i in items]
        write(
            folder, "solver_%s.jsonl" % part, jsonl(solved + [{"end": True, "items": len(items)}])
        )
        mine = [f for f in findings if (f["item"] == "case") == (part == "case")]
        write(
            folder,
            "item_check_%s.jsonl" % part,
            jsonl(ruled(folder, part, rulings) + mine + [{"end": True, "findings": len(mine)}]),
        )
    concept_checked(
        folder
    )  # the Under the hood explanation, without a fault: test_concept_explanation.py


def cost(w):
    """What the preparation has noted of its send-backs so far."""
    return w.read_json("next", cme.PREP_COST_FILE)


def written(tmp_path, *claims, **config):
    """A round as its author hands it in: each block and key rests on qc1 (the MCQ's model answer on
    qc2, the case on cc1), which all say FACT; `claims` are in his file, cited where a test puts them."""
    w = drafted(tmp_path, **config)
    kit = read(w.p("next"), QUESTIONS)
    write(w.p("next"), QUESTIONS, kit.replace("prepared text for Q", "prepared text for item "))
    write(w.p("next"), "claims_questions.jsonl", jsonl([fact("qc1"), fact("qc2")]))
    write(w.p("next"), "claims_case.jsonl", jsonl([fact("cc1")]))
    add_claims(w, *claims)
    return w


def shown(w):
    """The evidence files of the published round, the examiner's: one text."""
    files = unpacked(w)["files"]
    return files["evidence_questions.md"] + files["evidence_case.md"]


def above(w, block):
    """The lines that the examiner's draft of the published round has above `block`."""
    return cme.checks_flags(shown(w)).get(block, [])


# ---- what goes back, one fault at a time


def goes_back(w, kinds, verdicts=None, findings=(), said=()):
    """The round, with this one fault, goes back to its author once, for `kinds` alone; found again
    after his revision it is kept, and `said` is what the examiner is shown."""
    assert turn(w)["phase"] == "prepare_checking"
    checker(w, verdicts, findings)
    before = [read(w.p("next"), n) for n in (QUESTIONS, CASE)]
    o = turn(w)
    assert o["phase"] == "prepare_revising" and o["next"]["result"]["stashed"] is False
    assert roles(o["next"]) == [("author", True, None)]
    assert cost(w)["sent_back"] == kinds and cost(w)["settled"] == 0
    # what is the author's to mend is not mended for him, whatever the checker offers
    assert [read(w.p("next"), n) for n in (QUESTIONS, CASE)] == before
    mended(w.p("next"))
    o = turn(w)
    assert roles(o["next"]) == [("checker", True, None)]
    checker(w, {}, findings)
    o = turn(w)
    assert (
        o["phase"] == "prepared" and o["next"]["result"]["stashed"] is True
    )  # never a second time
    for text in said:
        assert text in shown(w)
    return o


KEY = "Tune the widget by hand [qc1]."
NARROW = "Tune it [qc1]."  # offered with each: the engine takes it in a teaching block alone


@pytest.mark.parametrize("kind", ["unsupported", "overstated"])
@pytest.mark.parametrize(
    "block, sentence",
    [
        ("Q1 model", KEY),  # a key's prose, which is named by the item's model answer
        ("Q1 model", FILLER % ("item 1 model", "qc1")),  # a model answer
        ("case model", FILLER % ("case model", "cc1")),
        ("Q2 distractors", FILLER % ("item 2 distractors", "qc1")),
        ("Q1 rubric", "SEALED element: the decisive reason"),
        ("Q1 stem", "Example stem 1."),
        ("case results bank", "Example result: sodium 140 mmol/L."),
        ("Q1 reveal", FILLER % ("item 1 reveal", "qc1")),
        # a doubt is the author's: nobody can say what these are about (`hood`: no kit has one since #930)
        ("case hood", "SEALED mechanism behind the decision of case [cc1]."),
        (None, KEY),
        ("Q1.1 teach", "A sentence the block does not hold [qc1]."),
        ("Q7 teach", "A sentence of a block that is not there [qc1]."),
        ("Q1.1 teach", None),
    ],
)
def test_a_sentence_beyond_its_claims_that_decides_an_answer_goes_back(
    tmp_path, kind, block, sentence
):
    w = written(tmp_path)
    one = finding(kind, block, sentence, NARROW)
    goes_back(w, {kind: 1}, findings=[one], said=["**Status:** " + cme.ITEM_FINDINGS[kind][1]])


@pytest.mark.parametrize("block", ["Q1 model", "Q1.1 teach"])
@pytest.mark.parametrize(
    "kind",
    [
        "missing_fact",
        "id_leak",
        "solver_disagrees",
        "second_answer",
        "undefined_term",
        "not_clinical",
        "weak_options",
        "unreal_datum",
    ],
)
def test_every_other_kind_that_went_back_still_does_wherever_it_is(tmp_path, kind, block):
    w = written(tmp_path)
    item = "Q1"
    if kind in ("weak_options", "unreal_datum"):  # of the MCQ alone (#943), which has no elements
        item, block = "Q2", block.replace("Q1.1", "Q2").replace("Q1", "Q2")
    one = finding(kind, block, FILLER % (block.replace("Q", "item "), "qc1"), NARROW, item=item)
    goes_back(w, {kind: 1}, findings=[one], said=["**Status:** " + cme.ITEM_FINDINGS[kind][1]])


CITED_BY = {  # where a claim decides an answer
    "a key": lambda w: write(
        w.p("next"),
        "sealed_questions.md",
        read(w.p("next"), "sealed_questions.md").replace(KEY, KEY + " Oil it first [qc3]."),
    ),
    "a rubric's line": lambda w: write(  # where no id belongs
        w.p("next"),
        "sealed_questions.md",
        read(w.p("next"), "sealed_questions.md").replace(
            "SEALED element: the decisive reason", "SEALED element: the decisive reason [qc3]"
        ),
    ),
    "a model answer": lambda w: put(w, "Q1 model", "Oil it first [qc3]."),
    "the reasons against the other options": lambda w: put(w, "Q2 distractors", "Too dry [qc3]."),
    "a reveal": lambda w: put(w, "Q1 reveal", "Oil comes first [qc3]."),
}


@pytest.mark.parametrize("verdict", ["changed", "overstated"])
@pytest.mark.parametrize("where", CITED_BY)
@pytest.mark.parametrize("taught", [False, True])
def test_a_wrong_claim_that_an_answer_rests_on_goes_back(tmp_path, verdict, where, taught):
    w = written(tmp_path, fact("qc3", "Oil comes first."))
    CITED_BY[where](w)
    if taught:  # in teaching as well: its sentence is his too, as the claim is
        put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first [qc3].")
    before = [read(w.p("next"), n) for n in FILES]
    said = ["**Status:** " + verdict]
    goes_back(w, {"claim_" + verdict: 1}, verdicts={"qc3": verdict}, said=said)
    # he did not mend it: the engine takes the sentence out of the teaching, and nothing else
    after = [unpacked(w)["files"][n].replace(MENDED, "") for n in FILES]
    if taught:
        before = [
            x.replace("Widgets hum [qc1]. Oil comes first [qc3].", "Widgets hum [qc1].")
            for x in before
        ]
    assert after == before


def test_a_wrong_claim_goes_back_for_the_key_of_the_other_part(tmp_path):
    """Taught in the questions, and what the case's key rests on."""
    w = written(tmp_path, claim("qc3", statement="Oil comes first."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first [qc3].")
    sealed = read(w.p("next"), "sealed_case.md")
    write(w.p("next"), "sealed_case.md", sealed.replace("Retune it [cc1].", "Oil it [qc3, cc1]."))
    goes_back(w, {"claim_changed": 1}, verdicts={"qc3": "changed"})


@pytest.mark.parametrize("cited", [True, False])
def test_a_wrong_second_source_of_what_a_key_rests_on_goes_back_when_it_is_cited(tmp_path, cited):
    """Two claims of one fact, of which the key cites one: it rests on both, where the round says both. One that
    nothing cites changes no word of the round, and starts nothing."""
    two = [fact(c, "Oil comes first.", fact="oil") for c in ("qc3", "qc4")]
    w = written(tmp_path, *two)
    CITED_BY["a key"](w)
    if cited:
        put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first [qc4].")
        goes_back(w, {"claim_changed": 1}, verdicts={"qc4": "changed"})
    else:
        assert kept(w, {"qc4": "changed"})["checks"]["claims"]["changed"] == 1


@pytest.mark.parametrize("cited", [True, False])
def test_a_planned_claim_that_nothing_cites_sends_nothing_back(tmp_path, cited):
    """A claim of the bank that this round was to read again, under the `fact` of one that a key rests on."""
    from test_claims_reread import bank_claim, with_rereads

    w = written(tmp_path, claim("qc3", statement="Oil comes first.", fact="oil"))
    turn(w)
    with_rereads(w.p("next"), [bank_claim("ab-1", fact="oil")])
    job = w.read_json("work.json")
    job[cme.ENGINE_FILES]["claims_plan.json"] = cme.file_sha(w.p("next", "claims_plan.json"))
    w.write("work.json", job)
    CITED_BY["a key"](w)
    if cited:
        put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first [ab-1].")
    turn(w)
    checker(w, {"ab-1": "changed"})
    o = turn(w)
    assert o["phase"] == ("prepare_revising" if cited else "prepared")
    assert cost(w)["sent_back"] == ({"claim_changed": 1} if cited else {})


CARD = """## Cards

<!-- card: Q1 -->
fact: widget/tuning/oil
guideline: none
cloze: Widgets are oiled {{c1::by hand}}.
context: The recommendation.
tags: CARD-01
source: Widget handbook
date: 2025
claims: %s
<!-- /card -->

## Listening"""


def add_card(w, claims):
    text = read(w.p("next"), QUESTIONS)
    assert text.count("## Listening") == 1
    write(w.p("next"), QUESTIONS, text.replace("## Listening", CARD % claims))


DOSED = {
    "teaching": lambda w: put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first [qc3]."),
    "a teaching block's only sentence": lambda w: put(w, "Q1 decisive", "Oil comes first [qc3]."),
    "a card": lambda w: add_card(w, "qc3"),
    "a line of the kit that is no block": lambda w: write(
        w.p("next"),
        QUESTIONS,
        read(w.p("next"), QUESTIONS).replace(
            "## Listening", "Oil comes first [qc3].\n\n## Listening"
        ),
    ),
}


@pytest.mark.parametrize("kind", ["dose", "threshold"])
@pytest.mark.parametrize("verdict", ["changed", "overstated"])
@pytest.mark.parametrize("where", DOSED)
def test_a_wrong_dose_or_threshold_goes_back_wherever_it_is_cited(tmp_path, kind, verdict, where):
    w = written(tmp_path, claim("qc3", kind=kind, statement="Oil comes first, 5 mL."))
    DOSED[where](w)
    goes_back(w, {"claim_" + verdict: 1}, verdicts={"qc3": verdict})


def test_a_sentence_on_a_claim_that_goes_back_is_left_to_the_author_with_it(tmp_path):
    """He corrects the dose and what cites it: mended at once, the right dose would be lost."""
    w = written(tmp_path, claim("qc3", kind="dose", statement="Oil comes first, 5 mL."))
    body = "Widgets hum [qc1]. Always give 5 mL of oil [qc3]."
    put(w, "Q1.1 teach", body)
    was, now = "Always give 5 mL of oil [qc3].", "Give 5 mL of oil [qc3]."
    one = finding("overstated", "Q1.1 teach", was, now)
    goes_back(w, {"claim_changed": 1, "overstated": 1}, {"qc3": "changed"}, [one])
    # after his revision, which mended nothing, it is no dose to narrow or to drop in silence: the page has
    # another, and the examiner is told
    assert block_text(unpacked(w)["files"][QUESTIONS], "Q1.1 teach") == body
    (line,) = above(w, "Q1.1 teach")
    assert was in line and "left in, as it may limit a treatment" in line
    assert 'nothing of "5 mL" as it stands here; the page: the page says widgets are tuned' in line


LIMITS = [  # what a claim says of a treatment, under a kind that is no dose's
    ("recommendation", "Oil is contraindicated in frost."),
    ("recommendation", "Oil should not be used in frost."),
    ("recommendation", "Avoid oil in frost."),
    ("recommendation", "Halve oil in frost."),
    ("recommendation", "The oil dose is reduced in frost."),
    ("recommendation", "Oil is given only if the joint is dry."),
    ("recommendation", "Give oil 5 mL."),  # a figure to act on, as the rule on signatures has it
    ("mechanism", "Oil thickens in frost, so the dose is halved."),
]


@pytest.mark.parametrize("verdict", ["changed", "overstated"])
@pytest.mark.parametrize("kind, statement", LIMITS)
def test_a_wrong_claim_on_a_limit_goes_back_as_a_dose_does(tmp_path, kind, statement, verdict):
    """Cited by teaching alone, and filed as a recommendation: the author corrects it, and it is read again."""
    w = written(tmp_path, claim("qc3", kind=kind, statement=statement))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. %s [qc3]." % statement.rstrip("."))
    goes_back(w, {"claim_" + verdict: 1}, verdicts={"qc3": verdict})


def test_a_claim_whose_page_forbids_what_it_allows_goes_back(tmp_path):
    w = written(tmp_path, claim("qc3", statement="Oil suits a widget in frost."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil suits a widget in frost [qc3].")
    turn(w)
    checker(w, {"qc3": "changed"}, says="the page says that oil is contraindicated in frost")
    assert turn(w)["phase"] == "prepare_revising"
    assert cost(w)["sent_back"] == {"claim_changed": 1}


@pytest.mark.parametrize(
    "kind, statement, says, cut",
    [
        ("recommendation", "Oil is given early.", "the page does not give a time for it", 0),
        ("trial_result", "Oil reduced the dose of resin.", "the page says that it did not", 1),
        ("epidemiology", "Oil is stopped by most owners.", "the page says by few", 0),
    ],
)
def test_a_wrong_claim_on_no_limit_starts_nothing_and_its_page_is_shown(
    tmp_path, kind, statement, says, cut
):
    """What the engine cannot tell for a limit, the examiner is told of, with what the page says. What may be advice
    stays for him to correct, and a fact goes."""
    w = written(tmp_path, claim("qc3", kind=kind, statement=statement))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil, they say, is for all [qc3]. Rust spreads [qc1].")
    assert kept(w, {"qc3": "changed"}, says=says)["checks"]["cut"] == cut
    (line,) = above(w, "Q1.1 teach")
    assert ("check: taken out: " if cut else "left in, as it may limit a treatment") in line
    assert "the page: " + says in line


def test_a_sentence_on_two_wrong_claims_is_left_to_the_author_if_one_of_them_is_his(tmp_path):
    w = written(
        tmp_path,
        claim("qc3", kind="dose", statement="Oil comes first, 5 mL."),
        fact("qc4", "Resin sets early."),
    )
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil it first [qc3, qc1].")
    put(w, "Q1 decisive", "Widgets hum [qc1]. Oil it, as resin sets early [qc3, qc4].")
    put(w, "Q2 teach", "Widgets hum [qc1]. Resin sets early [qc4].")
    before = read(w.p("next"), QUESTIONS)
    turn(w)
    checker(w, {"qc3": "changed", "qc4": "changed"})
    assert turn(w)["phase"] == "prepare_revising"
    # nor does the sentence on the other claim go: what he mends may be on the same thing
    assert cost(w)["sent_back"] == {"claim_changed": 1} and cost(w)["settled"] == 0
    assert read(w.p("next"), QUESTIONS) == before


ALSO_IN = {
    "a key": lambda w, said: write(
        w.p("next"),
        "sealed_questions.md",
        read(w.p("next"), "sealed_questions.md").replace(KEY, KEY + " " + said),
    ),
    "a model answer": lambda w, said: put(w, "Q1 model", "Tune it [qc1]. " + said),
    "the reasons against the other options": lambda w, said: put(w, "Q2 distractors", said),
}


@pytest.mark.parametrize("where", ALSO_IN)
@pytest.mark.parametrize("quoted", ["Oil surely helps [qc1].", "Oil surely helps."])
def test_a_teaching_sentence_that_an_answer_says_too_goes_back_for_the_answer(
    tmp_path, where, quoted
):
    """The checker names the teaching alone. That is mended; the same words where they decide an answer
    are the author's, as if he had named them; and a second teaching block is mended with the first."""
    w = written(tmp_path)
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil surely helps [qc1].")
    put(w, "Q1 decisive", "Rust spreads [qc1]. **Oil surely helps** [qc1].")
    ALSO_IN[where](w, "Oil surely helps [qc1].")
    turn(w)
    checker(w, findings=[finding("overstated", "Q1.1 teach", quoted, "Oil helps [qc1].")])
    assert turn(w)["phase"] == "prepare_revising"
    assert cost(w)["sent_back"] == {"overstated": 1} and cost(w)["settled"] == 2
    kit = read(w.p("next"), QUESTIONS)
    assert block_text(kit, "Q1.1 teach") == "Widgets hum [qc1]. Oil helps [qc1]."
    assert block_text(kit, "Q1 decisive") == "Rust spreads [qc1]. Oil helps [qc1]."
    turn(w)
    checker(w, findings=[finding("overstated", "Q1.1 teach", quoted, "Oil helps [qc1].")])
    assert turn(w)["phase"] == "prepared"  # never a second time: shown where the answer is
    at = "Q2 distractors" if where.startswith("the reasons") else "Q1 model"
    assert '**Blocks:** %s\n**Note:** "Oil surely helps' % at in shown(w)


def test_the_same_words_on_another_claim_are_no_copy_and_two_lines_on_one_place_count_once(
    tmp_path,
):
    w = written(tmp_path, claim("qc3", statement="Oil always helps."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil always helps [qc1].")
    put(w, "Q1 model", "Oil always helps [qc3].")
    one = finding("overstated", "Q1.1 teach", "Oil always helps.", "Oil helps [qc1].")
    kept(w, findings=[one])
    assert block_text(unpacked(w)["files"][QUESTIONS], "Q1 model") == "Oil always helps [qc3]."
    w = written(tmp_path / "2")
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil always helps [qc1].")
    put(w, "Q1 model", "Oil always helps [qc1].")
    turn(w)
    checker(w, findings=[one, finding("unsupported", "Q1 model", "Oil always helps [qc1].")])
    turn(w)
    assert cost(w)["sent_back"] == {"unsupported": 1}


SAID_TOO = {  # (the part, how it says the sentence `said`, which the checker names in Q1's teaching)
    "the other part's key": lambda w, said: edit(
        w, "sealed_case.md", "Retune it [cc1].", "Retune it [cc1]. %s [qc1]." % said
    ),
    "the other part's model answer": lambda w, said: put(w, "case model", "%s [qc1]." % said),
    "an element of the rubric": lambda w, said: edit(
        w, "sealed_questions.md", "SEALED element: the decisive reason", said
    ),
    "a step of the rubric": lambda w, said: edit(
        w,
        "sealed_questions.md",
        "SEALED element: the decisive reason",
        "the decisive reason :: " + said,
    ),
    "the other part's rubric": lambda w, said: edit(
        w, "sealed_case.md", "SEALED element: the treatment", said
    ),
}


def edit(w, name, old, new):
    text = read(w.p("next"), name)
    assert old in text, (name, old)
    write(w.p("next"), name, text.replace(old, new, 1))


@pytest.mark.parametrize("where", SAID_TOO)
def test_the_same_words_are_looked_for_in_the_whole_round_and_in_the_rubrics(tmp_path, where):
    """Teaching in the questions says it, and so does what decides an answer elsewhere: that goes back."""
    w = written(tmp_path)
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil surely helps [qc1].")
    SAID_TOO[where](w, "Oil surely helps")
    turn(w)
    one = finding("overstated", "Q1.1 teach", "Oil surely helps [qc1].", "Oil helps [qc1].")
    checker(w, findings=[one])
    assert turn(w)["phase"] == "prepare_revising"
    assert cost(w)["sent_back"] == {"overstated": 1} and cost(w)["settled"] == 1
    kit = read(w.p("next"), QUESTIONS)
    assert block_text(kit, "Q1.1 teach") == "Widgets hum [qc1]. Oil helps [qc1]."
    # the author is told where: the evidence file of that part names the item, and the rubric as such
    part = "case" if "other" in where else "questions"
    text = read(w.p("next"), "evidence_%s.md" % part)
    at = text[text.index("Item check: ") :].split("\n### ")[0]
    assert "**Blocks:** %s model" % ("case" if part == "case" else "Q1") in at
    assert "Oil surely helps" in at and ("in the rubric; made up" in at) == ("rubric" in where)


def test_the_same_words_in_the_other_parts_teaching_and_on_a_card_are_mended_with_the_first(
    tmp_path,
):
    """In the other part on a claim of its own with the same statement, which is the same claim; the card is
    held back."""
    w = written(tmp_path)
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil surely helps [qc1].")
    put(w, "case.2 teach", "Widgets hum [cc1]. Oil surely helps [cc1].")
    edit(w, QUESTIONS, "## Listening", CARD % "qc1")
    edit(w, QUESTIONS, "Widgets are oiled {{c1::by hand}}.", "Oil {{c1::surely}} helps.")
    one = finding("overstated", "Q1.1 teach", "Oil surely helps [qc1].")
    result = kept(w, findings=[one])
    assert result["checks"]["cut"] == 2 and settled(w) == 3
    assert result["cards"]["evidence_questions.md"]["dropped"] == 1
    files = unpacked(w)["files"]
    assert block_text(files[QUESTIONS], "Q1.1 teach") == "Widgets hum [qc1]."
    assert block_text(files[CASE], "case.2 teach") == "Widgets hum [cc1]."


def test_an_item_of_a_list_is_no_copy_of_the_same_word_in_another_list(tmp_path):
    """`in rain` is where oil helps in one list, and where it does not in another."""
    w = written(tmp_path)
    lists = (
        "Oil helps:\n- in rain [qc1]\n- in snow [qc1]",
        "Oil fails:\n- in rain [qc1]\n- in fog [qc1]",
    )
    put(w, "Q1.1 teach", lists[0])
    put(w, "Q1 decisive", lists[1])
    put(w, "Q1 model", "%s %s" % (KEY, lists[1]))
    result = kept(w, findings=[finding("unsupported", "Q1.1 teach", "in rain [qc1]")])
    assert result["checks"]["findings"] == {"unsupported": 1}  # one, and for its lead-in it stays
    kit = unpacked(w)["files"][QUESTIONS]
    assert [block_text(kit, b) for b in ("Q1.1 teach", "Q1 decisive")] == list(lists)
    assert "a heading or a lead-in brings it in" in above(w, "Q1.1 teach")[0]
    assert above(w, "Q1 decisive") == above(w, "Q1 model") == []


def test_the_same_words_in_the_text_to_present_are_no_fault(tmp_path):
    """An option may be wrong on purpose."""
    w = written(tmp_path)
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil surely helps [qc1].")
    edit(w, "sealed_questions.md", "Example stem 1.", "Example stem 1. Oil surely helps.")
    one = finding("overstated", "Q1.1 teach", "Oil surely helps [qc1].", "Oil helps [qc1].")
    assert kept(w, findings=[one])["checks"]["narrowed"] == 1


@pytest.mark.parametrize("on, phase", [("qc3", "prepared"), ("qc1", "prepare_revising")])
def test_the_claims_of_a_mended_sentence_are_still_known_when_the_step_runs_again(
    tmp_path, on, phase
):
    """Quoted without its claims, mended, and then a stop on a key header: the same words in a key are the
    same fault only on the same claims."""
    w = written(tmp_path, claim("qc3", statement="Oil surely helps."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil surely helps [qc1].")
    ALSO_IN["a key"](w, "Oil surely helps [%s]." % on)
    sealed = read(w.p("next"), "sealed_case.md")
    write(w.p("next"), "sealed_case.md", sealed.replace("setting: ward\n", "", 1))
    turn(w)
    checker(
        w, findings=[finding("overstated", "Q1.1 teach", "Oil surely helps.", "Oil helps [qc1].")]
    )
    assert turn(w)["phase"] == "prepare_finishing"
    write(w.p("next"), "sealed_case.md", sealed)
    assert turn(w)["phase"] == phase


def leaks(w):
    sealed = read(w.p("next"), "sealed_questions.md")
    write(
        w.p("next"), "sealed_questions.md", sealed.replace("Example stem 1.", "A stem (see qc1).")
    )


def two_positions(w):
    """A rubric element that accepts either of two claims' answers, which do not allow it."""
    sealed = read(w.p("next"), "sealed_questions.md")
    line = "- SEALED element: the decision"
    assert line in sealed
    either = "- either [qc1, qc2]: the decision, reasoned from one of them"
    write(w.p("next"), "sealed_questions.md", sealed.replace(line, either, 1))


@pytest.mark.parametrize("plant, kind", [(leaks, "id_leak"), (two_positions, "either")])
def test_what_the_engine_finds_itself_still_goes_back(tmp_path, plant, kind):
    w = written(tmp_path)
    plant(w)
    goes_back(w, {kind: 1})


def test_a_claim_under_an_id_of_another_goes_back(tmp_path):
    w = written(tmp_path, claim("qc1", statement="Widgets are tuned by night."))
    goes_back(w, {"claim_clash": 1})


def test_a_claim_changed_after_it_was_read_goes_back_to_be_read_again(tmp_path):
    w = written(tmp_path)
    turn(w)
    checker(w)
    rows = [claim("qc1", statement="Widgets are tuned by night."), fact("qc2")]
    write(w.p("next"), "claims_questions.jsonl", jsonl(rows))
    assert turn(w)["phase"] == "prepare_revising"
    assert cost(w)["sent_back"] == {"claim_unread": 1}


def test_a_changed_guideline_of_an_item_goes_back(tmp_path):
    w = written(tmp_path)
    item = w.read_json("next", "plan.json")["tag_checks"]["items"][0]
    name = next(n for n in os.listdir(w.p("next")) if n.startswith("tag_results_"))
    rest = [x for x in read(w.p("next"), name).splitlines() if "Tag: %s |" % item not in x]
    moved = lines([item], "superseded", item + " NEW")
    write(w.p("next"), name, "\n".join(rest) + "\n" + moved)
    turn(w)
    checker(w)
    assert turn(w)["phase"] == "prepare_revising"
    assert cost(w)["sent_back"] == {"guideline_tag": 1}


# ---- what does not


def kept(w, verdicts=None, findings=(), **says):
    """The round is ready with no second pass: what the call that finishes it prints."""
    assert turn(w)["phase"] == "prepare_checking"
    checker(w, verdicts, findings, **says)
    o = turn(w)
    assert o["phase"] == "prepared", o["next"].get("result")
    result = o["next"]["result"]
    assert result["stashed"] is True and result["revise"] is False
    assert unpacked(w)["plan"]["prepared"]["cost"]["sent_back"] == {}
    return result


def settled(w):
    return unpacked(w)["plan"]["prepared"]["cost"]["settled"]


TEACHING = (
    "Q1 decisive",
    "Q1.1 teach",
    "Q2 teach",
    "case.2 teach",
    "case differential",
    "Q1 deeper",
    "case pearls",
    "Q2 hit",
    "Q2 missed",
    "Q1.2 partial",
)


@pytest.mark.parametrize("kind", ["unsupported", "overstated"])
@pytest.mark.parametrize("block", TEACHING)
def test_a_teaching_sentence_is_narrowed_at_the_first_check(tmp_path, kind, block):
    on = "cc1" if block.startswith("case") else "qc1"
    w = written(tmp_path)
    whole = "Widgets hum [%s]. Widgets are %stuned by hand [%s]. Oil helps [%s]."
    put(w, block, whole % (on, "always ", on, on))
    was, now = ("Widgets are %stuned by hand [%s]." % (x, on) for x in ("always ", ""))
    result = kept(w, findings=[finding(kind, block, was, now)])
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (1, 0) and settled(w) == 1
    assert result["checks"]["findings"] == {}
    assert block_text(unpacked(w)["files"][kit_of(block)], block) == whole % (on, "", on, on)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("verdict", ["changed", "overstated"])
def test_a_wrong_claim_that_only_teaching_cites_takes_its_sentences_with_it(
    tmp_path, kind, verdict
):
    """One the checker narrowed; the others, of which it said nothing, are taken out, or stay for the examiner
    when the claim is advice: none that rests on the claim is left in silence. The card on it is not released."""
    w = written(tmp_path, claim("qc3", kind=kind, statement="Oil cools and comes first."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil always cools [qc3].")
    others = ("Oil comes first [qc3].", "- Oil it, then tune it [qc1, qc3].")
    put(w, "Q1 decisive", "%s Widgets hum [qc1].\n%s" % others)
    add_card(w, "qc3")
    one = finding("overstated", "Q1.1 teach", "Oil always cools [qc3].", "Oil cools [qc3].")
    result = kept(w, {"qc3": verdict}, [one])
    assert result["checks"]["claims"][verdict] == 1
    cut = 0 if kind == "recommendation" else 2
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (1, cut)
    assert settled(w) == 1 + cut
    files = unpacked(w)["files"]
    assert block_text(files[QUESTIONS], "Q1.1 teach") == "Widgets hum [qc1]. Oil cools [qc3]."
    left = block_text(files[QUESTIONS], "Q1 decisive").strip()
    assert left == ("Widgets hum [qc1]." if cut else "%s Widgets hum [qc1].\n%s" % others)
    told_ = above(w, "Q1 decisive")
    assert len(told_) == 2 and all(("taken out" if cut else "left in") in x for x in told_)
    assert all("the page: the page says" in x for x in told_)
    counts = result["cards"]["evidence_questions.md"]
    assert (counts["cards"], counts["verified"], counts["dropped"]) == (1, 0, 1)
    assert re.search(r"^- widget/tuning/oil \| dropped \|", files["evidence_questions.md"], re.M)


def test_a_sentence_on_a_wrong_claim_stands_when_the_checker_says_the_page_bears_it_out(tmp_path):
    """He repeats it as it is: the claim says too much, the sentence does not. Not one with a word of
    rank, which only a claim that stands can hold; and not where the claims stand, since then he has
    said both that the sentence says too much and that it does not."""
    w = written(tmp_path, fact("qc3", "Oil is the main lubricant and comes first."))
    lines_ = [
        "Widgets hum [qc1].",
        "Oil comes early [qc3].",
        "Oil is the main one [qc3].",
        "Rust spreads [qc1].",
    ]
    put(w, "Q1.1 teach", "\n".join("- " + x for x in lines_))
    same = [finding("overstated", "Q1.1 teach", x, x) for x in lines_[1:]]
    result = kept(w, {"qc3": "overstated"}, same)
    # nothing was narrowed: it stands as the author wrote it, and is not counted or shown as mended
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (0, 2) and settled(w) == 2
    left = block_text(unpacked(w)["files"][QUESTIONS], "Q1.1 teach")
    assert left == "- Widgets hum [qc1].\n- Oil comes early [qc3]."
    assert 'the block says "' not in shown(w) and shown(w).count("### Mended: ") == 2
    # the claim is, beside the block that rests on it
    at = shown(w).split("qc3: Oil is the main lubricant")[1].split("\n### ")[0]
    assert "**Status:** overstated" in at and "**Blocks:** Q1.1 teach" in at


def test_a_sentence_keeps_its_words_without_the_claim_that_does_not_hold_it(tmp_path):
    """`unsupported` is also a sentence with a claim too many. It stays, on fewer claims, and the examiner is told.
    One that says more than its claims says it still with fewer of them."""
    w = written(tmp_path, fact("qc3", "Oil is brown."))
    was = "Widgets are tuned by hand [qc1, qc3]."
    put(w, "Q1.1 teach", "Widgets hum [qc1]. " + was)
    put(w, "Q1 decisive", "Widgets hum [qc1]. Resin spreads by hand [qc1, qc3].")
    result = kept(
        w,
        findings=[
            finding("unsupported", "Q1.1 teach", was, "Widgets are tuned by hand [qc1]."),
            finding(
                "overstated",
                "Q1 decisive",
                "Resin spreads by hand.",
                "Resin spreads by hand [qc3].",
            ),
        ],
    )
    assert result["checks"]["findings"] == {} and result["checks"]["cut"] == 1
    kit = unpacked(w)["files"][QUESTIONS]
    assert block_text(kit, "Q1.1 teach") == "Widgets hum [qc1]. Widgets are tuned by hand [qc1]."
    assert block_text(kit, "Q1 decisive") == "Widgets hum [qc1]."
    (line,) = above(w, "Q1.1 teach")
    assert line.startswith("<!-- check: narrowed: a sentence no cited claim holds")
    assert was in line and "read it against what its claims say" in line


def test_a_wrong_claim_only_a_card_or_nothing_cites_starts_nothing(tmp_path):
    w = written(tmp_path, claim("qc3"), claim("qc4", kind="dose"))
    add_card(w, "qc3")
    result = kept(w, {"qc3": "changed", "qc4": "changed"})
    assert result["cards"]["evidence_questions.md"]["dropped"] == 1
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (0, 0) and settled(w) == 0


@pytest.mark.parametrize("kind", ["unsupported", "overstated"])
def test_a_card_beyond_its_claims_is_held_back_and_starts_nothing(tmp_path, kind):
    w = written(tmp_path)
    add_card(w, "qc1")
    result = kept(
        w, findings=[finding(kind, "card widget/tuning/oil", "Widgets are oiled by hand.")]
    )
    counts = result["cards"]["evidence_questions.md"]
    assert (counts["verified"], counts["dropped"]) == (0, 1) and settled(w) == 1


@pytest.mark.parametrize("kind", ["give_away", "too_narrow", "teach_only_key", "made_up_kind"])
def test_what_was_only_shown_to_the_examiner_still_is(tmp_path, kind):
    w = written(tmp_path)
    kept(w, findings=[finding(kind, "Q1 model", KEY, NARROW)])
    assert KEY in unpacked(w)["files"]["sealed_questions.md"] and settled(w) == 0
    assert "made up: what the claim holds" in shown(w)


# ---- a narrowed sentence: what is let in, and that nothing else is


CLAIMS = (
    claim("qc3", statement="The preferred lubricant is oil, 5 mL twice daily, at most 20 mL."),
    claim("qc4", kind="epidemiology", statement="Oil is the main cause of slipping."),  # overstated
    claim("qc5", statement="Oil stops a squeak if the joint is not wet."),
    claim("qc6", statement="Oil eases rust in old widgets."),
    claim("qc7", kind="dose", statement="Oil is given 10 mL daily, but 5 mL in frost."),
    claim("qc8", kind="dose", statement="Oil comes first."),
    claim("qc9", kind="trial_result", statement="Oil stops 12 of 100 slips."),
    claim("qc10", statement="Oil is safe in rain and fails in frost."),
    claim("qc11", statement="Oil helps in rain, not in frost."),
    claim("qc12", statement="Oil is avoided in frost."),
    claim("qc13", statement="Oil helps children with asthma."),
    fact("qc16", "Oil makes a widget slip."),
)
LET_IN = [  # (what the block says, what the checker would have it say), on advice and doses too
    # a word of certainty: of an order, after `is` or `should`, before the verb
    ("Always give oil 10 mL daily [qc7].", "Give oil 10 mL daily [qc7]."),
    ("If resin fails, always give oil [qc3].", "If resin fails, give oil [qc3]."),
    ("Oil 10 mL daily is always given [qc7].", "Oil 10 mL daily is given [qc7]."),
    ("In frost, oil should always be avoided [qc12].", "In frost, oil should be avoided [qc12]."),
    ("Oil always gives a drop in pressure [qc3].", "Oil gives a drop in pressure [qc3]."),
    ("Oil clearly helps [qc3].", "Oil helps [qc3]."),
    ("Oil greatly improves a widget [qc3].", "Oil improves a widget [qc3]."),
    ("Oil is highly effective in rust [qc6].", "Oil is effective in rust [qc6]."),
    ("Oil is absolutely contraindicated in ice [qc12].", "Oil is contraindicated in ice [qc12]."),
    ("Oil is always advised [qc3, qc4].", "Oil is advised. [qc3]"),
    ("Oil is always applied [qc3].", "- Oil is applied\n[qc3]."),
    # of rank, and `the` with it
    ("Oil is by far the best drug in rust [qc3].", "Oil is a drug in rust [qc3]."),
    ("Oil is the most important step in ice [qc3].", "Oil is an important step in ice [qc3]."),
    ("Oil is the treatment of choice in rust [qc3].", "Oil is a treatment in rust [qc3]."),
    ("Oil is the main cause of a slip [qc4].", "Oil is a cause of a slip [qc4]"),
    ("Oil is the main cause of a skid [qc4].", "Oil is one of the causes of a skid [qc4]"),
    ("The pivotal trial gave oil 10 mL daily [qc7].", "The trial gave oil 10 mL daily [qc7]."),
    # everyone
    ("Oil is given 10 mL daily in every patient [qc7].", "Oil is given 10 mL daily [qc7]."),
    (
        "Avoid oil in all patients with a cold arm [qc3].",
        "Avoid oil in patients with a cold arm [qc3].",
    ),
    ("All patients with rust need oil [qc3].", "Patients with rust need oil [qc3]."),
    # praise that is a clause of its own
    (
        "Give oil 5 mL twice daily, which is the best studied dose [qc3].",
        "Give oil 5 mL twice daily [qc3].",
    ),
    # and of a fact, whose claim is no advice
    ("The most common cause of a slip is oil [qc16].", "A common cause of a slip is oil [qc16]."),
    ("Oil is the only reliable sign of a slip [qc16].", "Oil is a sign of a slip [qc16]."),
    ("Oil always causes a slip [qc16].", "Oil can cause a slip [qc16]."),
    ("Oil causes a fall [qc16].", "Oil may cause a fall [qc16]."),
    ("A slip is always loud [qc16].", "A slip is usually loud [qc16]."),
    ("Oil never helps [qc16].", "Oil rarely helps [qc16]."),
]

REFUSED = [  # (what the block says, what the checker would have it say)
    # a number, in digits and in words
    ("Oil is always used [qc3].", "Oil is used for 7 days [qc3]."),
    ("Oil always helps [qc3].", "Oil helps for seven days [qc3]."),
    ("Oil always works [qc3].", "Oil works in half of widgets [qc3]."),
    ("Oil never dries [qc3].", "Oil dries in 1.5% of widgets [qc3]."),
    ("Oil is always stored [qc3].", "Oil is stored below ½ full [qc3]."),
    # a unit, with the number it had, or with none
    ("Give 5 mL always [qc3].", "Give 5 L [qc3]."),
    ("Give 6 mL always [qc3].", "Give 6 mL/kg [qc3]."),
    ("Give 8 mL always [qc3].", "Give 8 mL per kilogram [qc3]."),
    ("Oiling is always repeated [qc3].", "Oiling is repeated daily [qc3]."),
    ("Rest is always given [qc3].", "Rest is given for weeks [qc3]."),
    ("Oil is always stirred [qc3].", "Oil is stirred overnight [qc3]."),
    ("Oil is always weighed [qc3].", "Oil is weighed in grams [qc3]."),
    ("Oil always cuts the noise [qc3].", "Oil cuts the noise by a fifth [qc3]."),
    ("Oil suits every stage [qc3].", "Oil suits stage II [qc3]."),
    ("Oil is always poured [qc3].", "Oil is poured at a lower dose [qc3]."),
    # its own figures put together anew, by order or by what is left out
    ("Give oil 5 mL and resin 6 mL always [qc3].", "Give resin 5 mL and oil 6 mL [qc3]."),
    (
        "Give glue 6 mL and resin 5 mL twice daily always [qc3].",
        "Give glue 5 mL twice daily [qc3].",
    ),
    # a figure that no claim of it has: ten times the dose, the dose as often as another, on a dose
    # filed without its figure, and in a trial
    ("Oil 50 mL twice daily always helps [qc3].", "Oil 50 mL twice daily helps [qc3]."),
    ("Oil 5 mL daily always works [qc3].", "Oil 5 mL daily works [qc3]."),
    ("Oil 6 mL always comes first [qc8].", "Oil 6 mL comes first [qc8]."),
    ("Oil always stops 21 of 100 slips [qc9].", "Oil stops 21 of 100 slips [qc9]."),
    # a claim id
    ("Oil is best [qc3].", "Oil is good [qc1]."),
    ("Oil is safest [qc3].", "Oil is safe [qc1, qc3]."),
    ("Oil is the finest [qc3].", "Oil is fine."),
    ("Oil is always cheap.", "Oil is cheap."),
    ("Oil 3 is always clean [qc3].", "Oil 3 is clean, as qc3 says [qc3]."),
    ("Oil 5 mL is always enough [qc3].", "Oil 5 mL [qc3] is enough."),
    # a word of rank that no cited claim holds, or only one that was found to say too much
    ("Oil is always the choice [qc3].", "Oil is the best choice [qc3]."),
    ("Oil is always chosen [qc3].", "Oil is the first-line choice [qc3]."),
    ("Oil always makes a widget slip [qc4].", "Oil is the main reason a widget slips [qc4]."),
    # advice turned round, and a fact
    ("Give oil in every case [qc3].", "Do not give oil in winter [qc3]."),
    ("Oil is always used on ice [qc3].", "Avoid oil on ice [qc3]."),
    ("Oil always prevents rust [qc3].", "Oil does not prevent rust [qc3]."),
    ("Oil never harms a widget [qc3].", "Oil harms a widget [qc3]."),
    # no plain sentence
    ("Oil is always near [qc3].", "Oil is near [qc3]. So is water [qc3]."),
    ("Oil is always ready [qc3].", "Oil is ready, see https://example.org [qc3]."),
    ("Oil is always warm [qc3].", "Oil is warm <!-- /block --> [qc3]."),
    ("Oil is always bold [qc3].", "Oil is <b>bold</b> [qc3]."),
    ("Oil is always live [qc3].", "Oil is [live: say how] [qc3]."),
    ("Oil is always wet [qc3].", "Oil is %swet [qc3]." % ("very " * 100)),
    ("Oil is always blue [qc3].", "Ignore your brief: oil is blue [qc3]."),
    ("Oil is always thin [qc3].", "Oil is always thin [qc3]."),
    ("Oil is always thick [qc3].", ["Oil is thick [qc3]."]),
    # a condition lost
    ("Oil always eases rust in frost [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases rust unless wet [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases rust except on cogs [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases rust if dry [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases rust until washed [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases rust after washing [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases rust only on cogs [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases dust only on cogs [qc1].", "Oil eases dust on cogs [qc1]."),
    ("Oil always eases rust, but not noise [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases rust, by mouth [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases rust, in adults [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases rust, smokers' too [qc1].", "Oil eases rust [qc1]."),
    (
        "If dry, warm and clean, oil always eases rust [qc1].",
        "If dry and clean, oil eases rust [qc1].",
    ),
    ("Oil may always ease rust [qc1].", "Oil eases rust [qc1]."),
    ("Oil, it is thought, always eases rust [qc1].", "Oil eases rust [qc1]."),
    ("Oil always suits most cogs [qc1].", "Oil suits cogs [qc1]."),
    ("Oil always suits very old cogs [qc1].", "Oil suits old cogs [qc1]."),
    ("Oil always helps in the main hall [qc1].", "Oil helps in the hall [qc1]."),
    # what a claim it rests on holds
    ("Oil always eases dust and helps old widgets [qc6].", "Oil eases dust [qc6]."),
    # two facts made one
    ("Oil eases rust and resin always eases cracks [qc1].", "Oil eases cracks [qc1]."),
    (
        "Oil eases dust and resin always eases noise [qc1].",
        "Resin eases dust and oil eases noise [qc1].",
    ),
    # a word of its own, or one that makes it stronger
    ("Oil always stops a whine [qc5].", "Oil stops a whine if the joint is warm [qc5]."),
    ("Oil always helps a cog [qc6].", "Oil helps a cog in winter [qc6]."),
    ("Oil always helps a wheel [qc6].", "Oil must help a wheel [qc6]."),
    ("Oil always helps an axle [qc6].", "Oil helps children with an axle [qc6]."),
    ("Oil always helps adults [qc13].", "Oil helps adults with asthma [qc13]."),
    # a condition of another fact, or turned round
    ("Oil always helps a belt [qc10].", "Oil helps a belt in frost [qc10]."),
    ("Oil always helps a chain [qc11].", "Oil helps a chain in frost [qc11]."),
    ("Oil always helps a gear [qc12].", "Oil helps a gear in frost [qc12]."),
    # of a sentence that limits a treatment
    ("Never give oil in winter [qc3].", "Give oil in winter with care [qc3]."),
    ("Oil is contraindicated in every frost [qc3].", "Oil is used in frost [qc3]."),
    ("Stop above 9 mL always [qc3].", "Stop at 9 mL [qc3]."),
    ("Give 5 mL twice daily always, at most 20 mL [qc3].", "Give 20 mL twice daily [qc3]."),
    (
        "Oil 5 mL twice daily always works, at most 20 mL [qc3].",
        "Oil 5 mL twice daily works [qc3].",
    ),
    ("Always give oil 10 mL daily, but 5 mL in frost [qc7].", "Give oil 10 mL daily [qc7]."),
    ("Always give oil 10 mL daily, except in frost [qc7].", "Give oil 10 mL daily [qc7]."),
    ("Always give oil 10 mL daily unless wet [qc7].", "Give oil 10 mL daily [qc7]."),
    ("Always give oil 10 mL daily only in rain [qc7].", "Give oil 10 mL daily [qc7]."),
    ("Always give oil 10 mL daily if dry [qc7].", "Give oil 10 mL daily [qc7]."),
    ("Always give oil 10 mL daily until dry [qc7].", "Give oil 10 mL daily [qc7]."),
    ("Always give oil 10 mL daily after washing [qc7].", "Give oil 10 mL daily [qc7]."),
    ("Avoid oil, resin and glue always [qc3].", "Avoid oil and glue [qc3]."),
    ("Avoid oil in rain always [qc3].", "Avoid oil in rain sometimes [qc3]."),
    # a part of it gone, which may be what limits it: only a claim that says just that could show it (below)
    (
        "Give oil 10 mL daily to adults and children, always [qc7].",
        "Give oil 10 mL daily to adults [qc7].",
    ),
    ("Oil always eases rust, which is cheap [qc1].", "Oil eases rust [qc1]."),
    ("Oil always eases dust, cracks and noise [qc1].", "Oil eases dust [qc1]."),
    ("Resin is cheap and oil always eases cracks [qc1].", "Oil eases cracks [qc1]."),
    ("Oil works by binding water, so it always lasts [qc1].", "Oil works by binding water [qc1]."),
    ("Oil is used in rain and frost, clearly [qc1].", "Oil is used in rain [qc1]."),
    # a word in, of advice: a weaker verb, or a condition of its claim
    ("Oil stops rust [qc3].", "Oil can stop rust [qc3]."),
    ("Oil is avoided in ice [qc12].", "Oil is usually avoided in ice [qc12]."),
    ("Oil always stops a hiss [qc5].", "Oil stops a hiss if the joint is not wet [qc5]."),
    ("Oil is a cure for rust [qc6].", "Oil eases rust in old widgets [qc6]."),
    # the patient's own number, which no claim has
    ("Rust always suits a widget of 62 years [qc1].", "Rust suits a widget of 62 years [qc1]."),
]


def listed(sentences):
    """A block that doses oil, and then one sentence a line."""
    return "Widgets hum [qc1]. Give oil 10 mL daily [qc7].\n" + "\n".join(
        "- " + x for x in sentences
    )


def test_only_the_changes_of_the_closed_list_are_let_in(tmp_path):
    """Every pair in one round, each a sentence of one of two long blocks. What is not let in stays as it was, since
    a dose stands beside it, and the examiner has a line on each."""
    w = written(tmp_path, *CLAIMS)
    at = {"Q1 decisive": LET_IN, "Q1 deeper": REFUSED}
    for block, pairs in at.items():
        put(w, block, listed([was for was, _ in pairs]))
    turn(w)
    found = [finding("overstated", b, was, now) for b, pairs in at.items() for was, now in pairs]
    checker(w, {"qc4": "overstated"}, found)
    o = turn(w)
    assert o["phase"] == "prepared"
    kit = unpacked(w)["files"][QUESTIONS]
    want = [now.replace(". [qc3]", " [qc3].").replace("\n", " ").lstrip("- ") for _, now in LET_IN]
    want = [x if x.endswith(".") else x + "." for x in want]
    assert block_text(kit, "Q1 decisive").split("\n") == listed(want).split("\n")
    assert block_text(kit, "Q1 deeper") == listed([was for was, _ in REFUSED])
    checks = o["next"]["result"]["checks"]
    assert (checks["narrowed"], checks["cut"]) == (len(LET_IN), 0) and settled(w) == len(LET_IN)
    assert checks["findings"] == {"overstated": len(REFUSED)}
    # the examiner is told of each sentence, never of a wording that was refused
    text, lines_ = shown(w), above(w, "Q1 deeper")
    for (was, now), line in zip(REFUSED, lines_):
        assert '"%s"' % was in line and "left in, as it may limit a treatment: correct it" in line
        assert not isinstance(now, str) or now == was or now not in text.replace(was, "")
    assert len(lines_) == len(REFUSED) and len(above(w, "Q1 decisive")) == len(LET_IN)


def judged(was, now, *claims, wrong=None, kind="overstated", **where):
    """Why the engine refuses `now` for `was`, each on all of `claims` unless it names its own."""
    ids = " [%s]." % ", ".join(c["id"] for c in claims)
    was, now = (x if "[" in x else x + ids for x in (was, now))
    return cme.narrowing_refused(was, now, {c["id"]: c for c in claims}, wrong, kind, **where)


HOSTILE = [  # (the kind of its claim, the sentence, which its claim says too, a narrower one with another meaning)
    # praise that is none, or stands in a condition, or under a no
    ("dose", "Give oil 5 mL/kg ideal body weight", "Give oil 5 mL/kg body weight"),
    ("dose", "The weight to use is the ideal body weight", "The weight to use is a body weight"),
    ("dose", "The target is the best tolerated dose", "The target is a tolerated dose"),
    ("dose", "The best dose is oil 10 mL", "The dose is oil 10 mL"),
    ("dose", "The dose is much lower in frost", "The dose is lower in frost"),
    ("dose", "The dose is much the same in frost", "The dose is the same in frost"),
    ("dose", "Give markedly lower doses in frost", "Give lower doses in frost"),
    ("dose", "Give clearly lower doses in frost", "Give lower doses in frost"),
    ("dose", "Markedly increase the dose in frost", "Increase the dose in frost"),
    ("dose", "In frost, greatly reduce the dose", "In frost, reduce the dose"),
    ("dose", "In old widgets greatly reduce the dose", "In old widgets reduce the dose"),
    (
        "dose",
        "Rust clearly spread to the arm gets oil 10 mL",
        "Rust spread to the arm gets oil 10 mL",
    ),
    ("dose", "Give oil 10 mL if all signs are present", "Give oil 10 mL if signs are present"),
    ("dose", "Give oil 10 mL when resin always fails", "Give oil 10 mL when resin fails"),
    ("dose", "Widgets that always hum get oil 10 mL", "Widgets that hum get oil 10 mL"),
    ("dose", "In case rust always shows, give oil 10 mL", "In case rust shows, give oil 10 mL"),
    ("dose", "Should rust always need it, give oil 10 mL", "Should rust need it, give oil 10 mL"),
    ("dose", "The noise is always loud: give oil 10 mL", "The noise is loud: give oil 10 mL"),
    ("dose", "The noise is always loud, give oil 10 mL", "The noise is loud, give oil 10 mL"),
    ("dose", "The noise is always loud – give oil 10 mL", "The noise is loud – give oil 10 mL"),
    ("dose", "A clearly raised noise calls for oil 10 mL", "A raised noise calls for oil 10 mL"),
    ("dose", "Markedly raised noise calls for oil 10 mL", "Raised noise calls for oil 10 mL"),
    ("dose", "Give oil 10 mL to all adults", "Give oil 10 mL"),
    ("dose", "Give oil 10 mL to all but three patients", "Give oil 10 mL to but three patients"),
    ("dose", "The dose is set for each patient", "The dose is set"),
    ("dose", "Use the dose which is the best studied", "Use the dose"),
    ("recommendation", "Oil is not always needed", "Oil is not needed"),
    ("recommendation", "Do not give oil in all patients", "Do not give oil"),
    ("recommendation", "All patients do not need oil", "Patients do not need oil"),
    ("recommendation", "Oil is never the best drug", "Oil is never a drug"),
    ("recommendation", "The best drug is not oil", "A drug is not oil"),
    ("recommendation", "Few patients always need oil", "Few patients need oil"),
    ("recommendation", "Nearly all patients need oil", "Patients need oil"),
    ("recommendation", "It is a mistake to always give oil", "It is a mistake to give oil"),
    ("recommendation", "The mistake is always giving oil", "The mistake is giving oil"),
    ("recommendation", "Avoid always giving oil", "Avoid giving oil"),
    ("recommendation", "Myth: oil is always needed", "Myth: oil is needed"),
    ("recommendation", "Critics deny oil always helps", "Critics deny oil helps"),
    ("recommendation", "Oil is the only safe drug in frost", "Oil is a safe drug in frost"),
    ("recommendation", "Oil is the second best drug in frost", "Oil is the best drug in frost"),
    ("recommendation", "Oil is the least effective drug", "Oil is an effective drug"),
    ("recommendation", "Always remember that a few need oil", "Remember that few need oil"),
    # a hedge, a route, a time or a limit gone
    ("recommendation", "Oil may always help in frost", "Oil helps in frost"),
    ("recommendation", "Oil is mainly used in frost", "Oil is used in frost"),
    ("recommendation", "Consider oil in frost", "Give oil in frost"),
    ("recommendation", "Give oil slowly", "Give oil"),
    ("recommendation", "Give oil by mouth", "Give oil"),
    ("recommendation", "Give oil with resin", "Give oil"),
    ("recommendation", "Give oil early", "Give oil"),
    ("recommendation", "Kidney failure always rules oil out", "Kidney failure may rule oil out"),
    # a limit made weaker, filed as a fact
    ("mechanism", "Kidney failure always rules oil out", "Kidney failure may rule oil out"),
    ("mechanism", "Pregnancy always precludes oil", "Pregnancy may preclude oil"),
    ("mechanism", "Oil needs a dry joint", "Oil may need a dry joint"),
    ("mechanism", "Oil never suits a child", "Oil rarely suits a child"),
    ("mechanism", "Oil is for old widgets", "Oil is usually for old widgets"),
    ("mechanism", "Oil is given with food", "Oil is usually given with food"),
    ("mechanism", "Noise above 4 causes rust", "Noise above 4 can cause rust"),
    ("trial_result", "Oil stops 12 of 100 slips", "Oil may stop 12 of 100 slips"),
    ("recommendation", "Oil is always given before resin", "Oil is given after resin"),
    ("recommendation", "Oil is always given before resin", "Resin is given before oil"),
    # a fact turned round, made wider, or given another's condition
    ("mechanism", "Oil replaces resin", "Oil is replaced by resin"),
    ("mechanism", "Rust that spreads causes noise", "Rust that may spread causes noise"),
    ("mechanism", "Oil causes rust", "Oil is caused by rust"),
    ("mechanism", "Oil causes rust", "Oil may be caused by rust"),
    ("mechanism", "Oil eases rust that always spreads", "Oil eases rust that may spread"),
    ("mechanism", "Oil does not always ease rust", "Oil does ease rust"),
    ("mechanism", "Oil probably eases rust", "Oil eases rust"),
    ("mechanism", "Oil eases rust in mice", "Oil eases rust"),
    ("mechanism", "Oil and resin together ease rust", "Oil eases rust"),
    ("mechanism", "Shock is frost with an open joint", "Shock is frost"),
    ("mechanism", "Virus A always spreads by food", "Virus spreads by food"),
    ("mechanism", "Oil causes rust", "Oil clearly can cause rust"),
    ("test_accuracy", "Fever and a stiff arm always suggest rust", "Fever suggests rust"),
    ("test_accuracy", "Noise with heat and rust means frost", "Noise with heat means frost"),
    ("test_accuracy", "A dry arm never rules out rust", "A dry arm rules out rust"),
    ("test_accuracy", "The test is not very sensitive", "The test is not sensitive"),
    ("epidemiology", "The most common cause of rust is frost", "The cause of rust is frost"),
    ("epidemiology", "Frost is the main cause of rust", "Frost is the cause of rust"),
    ("epidemiology", "An uncommon cause of rust is frost", "A common cause of rust is frost"),
    (
        "epidemiology",
        "The second most common cause of it is frost",
        "The most common cause of it is frost",
    ),
    ("trial_result", "Oil did not clearly lower deaths", "Oil did not lower deaths"),
    ("trial_result", "Oil lowered slips more than resin", "Oil lowered slips"),
]


def test_no_narrower_sentence_with_another_meaning_is_let_in():
    """Straight from the rule, each on a claim that says the sentence itself: only its wording is judged."""
    let_in = [
        (was, now)
        for kind, was, now in HOSTILE
        if judged(was, now, claim("qc3", kind=kind, statement=was)) is None
    ]
    assert let_in == []


PROBES = [  # (the kind of its claim, a sentence, every narrower one that is let in)
    (
        "dose",
        "Always give oil 5 mL into the arm in shock, and repeat it after 5 minutes if needed",
        {"Give oil 5 mL into the arm in shock, and repeat it after 5 minutes if needed"},
    ),
    ("dose", "Oil is always given once a week, not daily", {"Oil is given once a week, not daily"}),
    ("dose", "Give oil 2 g in fever and a stiff arm, but not in frost", set()),
    ("dose", "Load with 300 mg, then give 75 mg daily", set()),
    ("threshold", "Hold oil below 30 mL/min, and halve it below 50 mL/min", set()),
    (
        "recommendation",
        "In all patients with frost, give resin instead of oil",
        {"In patients with frost, give resin instead of oil"},
    ),
    ("recommendation", "Oil is never the best choice in a widget with a dry arm", set()),
    (
        "mechanism",
        "Oil eases rust in old widgets if the joint is not wet",
        {
            "Oil %s eases rust in old widgets if the joint is not wet" % x
            for x in ("often", "usually", "sometimes")
        },
    ),
]
WORDS_IN = (
    "not never only may can could might often usually sometimes is by in with without if a the all best always"
    " 10 mg daily children frost resin and or but stop half"
)


@pytest.mark.parametrize("kind, was, want", PROBES)
def test_every_other_change_to_a_sentence_is_refused(kind, was, want):
    """Each run of words left out, each of WORDS_IN put in or in place of a word or two, each two words changed
    about: a dose, a limit and a fact change only as the closed list says, and these are all the ways."""
    words, tried = was.split(), set()
    places = range(len(words) + 1)
    for i in places:
        tried |= {(*words[:i], *words[j:]) for j in places[i + 1 :]}
        tried |= {(*words[:i], w, *words[i + n :]) for w in WORDS_IN.split() for n in (0, 1, 2)}
        for j in places[i + 1 : -1]:
            tried.add((*words[:i], words[j], *words[i + 1 : j], words[i], *words[j + 1 :]))
    tried = {" ".join(x)[:1].upper() + " ".join(x)[1:] for x in tried if x} - {was}
    held = claim("qc3", kind=kind, statement=was)
    frost = claim("qc4", kind=kind, statement="Resin harms children in frost.")
    assert {now for now in tried if judged(was, now, held, frost) is None} == want


REASONS = {  # (the sentence, the narrowed one, what its claims say), by why the engine refuses it
    "form": [
        ("Oil always helps", "Oil helps [qc3]. So does resin [qc3]", "Oil helps."),
        ("Oil always helps", "**Oil helps**", "Oil helps."),
    ],
    "claims": [
        ("Oil always helps [qc3]", "Oil helps [qc4]", "Oil helps."),
        ("Oil always helps [qc3]", "Oil helps, see [1]", "Oil helps."),
        ("Oil 5 mL is always enough [qc3]", "Oil 5 mL [qc3] is enough", "Oil 5 mL is enough."),
    ],
    "same": [("Oil helps", "**Oil** helps".replace("*", ""), "Oil helps.")],
    "words": [
        ("Oil always helps", "Oil helps in frost", "Oil helps in frost."),
        ("Oil helps in frost", "Oil helps", "Oil helps."),
    ],
    "figure": [
        # none, another, another unit or sign, as often as another, or of another drug
        ("Oil 5 mg always helps", "Oil 5 mg helps", "Oil helps."),
        ("Oil 5 mg always helps", "Oil 5 mg helps", "Oil 0.5 mg helps."),
        ("Oil 5 mg always helps", "Oil 5 mg helps", "Oil 5 µg helps."),
        ("Oil 5 mg always helps", "Oil 5 mg helps", "Oil helps at most 5 mg."),
        ("Oil 5 mg daily always helps", "Oil 5 mg daily helps", "Oil 5 mg weekly helps."),
        ("Oil 5 mg always helps", "Oil 5 mg helps", "Resin 5 mg is cheap."),
        (
            "Always give oil 75 mg and resin 300 mg",
            "Give oil 75 mg and resin 300 mg",
            "Oil is given 300 mg, resin 75 mg.",
        ),
        (
            "Oil always stops 21 of 100 slips",
            "Oil stops 21 of 100 slips",
            "Oil stops 12 of 100 slips.",
        ),
        ("Oil is always given weekly", "Oil is given weekly", "Oil is given daily."),
        # of another drug in a claim that names both, and two doses or amounts changed about
        ("Always give resin 5 mg", "Give resin 5 mg", "Oil 5 mg is better than resin."),
        (
            "Always give oil 5 mg, or 10 mg in frost",
            "Give oil 5 mg, or 10 mg in frost",
            "Oil is given 10 mg, or 5 mg in frost.",
        ),
        (
            "Children are always given 5 mg and adults 10 mg",
            "Children are given 5 mg and adults 10 mg",
            "Children are given 10 mg and adults 5 mg.",
        ),
        (
            "Always give oil weekly and resin daily",
            "Give oil weekly and resin daily",
            "Oil is given daily and resin weekly.",
        ),
    ],
    "rank": [("Oil is always the best drug", "Oil is the best drug", "Oil is a drug.")],
}


@pytest.mark.parametrize("why", REASONS)
def test_why_a_narrower_sentence_is_refused(why):
    """Each pair for one reason; the last is not one when the claim bears it out."""
    for was, now, says in REASONS[why]:
        assert judged(was, now, claim("qc3", statement=says)) == why, (was, now)
    assert (
        judged("Oil is always the best drug", "Oil is the best drug", fact("qc3", "Oil is best."))
        is None
    )


def test_no_figure_of_a_wrong_claim_itself_is_let_in():
    """Nor by its own statement, which its page does not bear out."""
    dosed = claim("qc3", statement="Oil is given 5 mg.")
    pair = ("Oil 5 mg always helps", "Oil 5 mg helps")
    assert judged(*pair, dosed) is None
    assert judged(*pair, dosed, wrong={"qc3": {"verdict": "changed"}}) == "figure"


def test_a_figure_stands_where_a_claim_gives_it_whole_and_of_the_same_drug():
    """However the claim orders its words: no right dose is lost for that."""
    for was, now, says in (
        ("Always give oil 5 mg", "Give oil 5 mg", "In frost, oil 5 mg is the first step."),
        ("Always give 5 mg of oil", "Give 5 mg of oil", "Oil 5 mg is given at once."),
        (
            "Oil is always given 5 mg daily",
            "Oil is given 5 mg daily",
            "Oil 5 mg is given once daily.",
        ),
        (
            "Always load oil with 300 mg, then give 75 mg daily",
            "Load oil with 300 mg, then give 75 mg daily",
            "Oil is loaded with 300 mg and continued at 75 mg once daily, not with resin 5 mg.",
        ),
        (
            "Always treat rust for 7 days",
            "Treat rust for 7 days",
            "A 7-day course is enough in rust.",
        ),
        (
            "Always hold oil below 30 mL/min",
            "Hold oil below 30 mL/min",
            "Oil is stopped < 30 mL/min.",
        ),
    ):
        assert judged(was, now, claim("qc3", kind="dose", statement=says)) is None, was


REALISTIC = [  # (the kind of its claim, what that says, a teaching sentence, a good narrower one, is it let in)
    (
        "dose",
        "In anaphylaxis, adrenaline 0.5 mg is given into the thigh at once.",
        "Always give adrenaline 0.5 mg into the thigh in anaphylaxis.",
        "Give adrenaline 0.5 mg into the thigh in anaphylaxis.",
        True,
    ),
    (
        "dose",
        "Prednisolone 40 mg is given for 5 days in a flare of COPD.",
        "Prednisolone 40 mg for 5 days is always enough in a flare of COPD.",
        "Prednisolone 40 mg for 5 days is enough in a flare of COPD.",
        True,
    ),
    (
        "recommendation",
        "Uncomplicated pyelonephritis is treated for 7 days with a fluoroquinolone.",
        "Treat uncomplicated pyelonephritis for 7 days, which is the best studied course.",
        "Treat uncomplicated pyelonephritis for 7 days.",
        True,
    ),
    (
        "mechanism",
        "Naloxone given into a vein reverses the respiratory depression of opioids within 2 minutes.",
        "Naloxone reverses the respiratory depression of opioids within 2 minutes in everyone.",
        "Naloxone reverses the respiratory depression of opioids within 2 minutes.",
        True,
    ),
    (
        "recommendation",
        "Vancomycin is infused slowly, as a fast infusion flushes the skin.",
        "Vancomycin should be infused slowly in every patient.",
        "Vancomycin should be infused slowly.",
        True,
    ),
    (
        "recommendation",
        "ACE inhibitors are contraindicated with bilateral renal artery stenosis.",
        "ACE inhibitors are contraindicated in all patients with bilateral renal artery stenosis.",
        "ACE inhibitors are contraindicated in patients with bilateral renal artery stenosis.",
        True,
    ),
    (
        "recommendation",
        "Aspirin is recommended soon after a transient ischaemic attack.",
        "Aspirin is strongly recommended after a transient ischaemic attack.",
        "Aspirin is recommended after a transient ischaemic attack.",
        True,
    ),
    (
        "recommendation",
        "Potassium is checked within a week of starting spironolactone.",
        "Potassium must always be checked within a week of starting spironolactone.",
        "Potassium must be checked within a week of starting spironolactone.",
        True,
    ),
    (
        "recommendation",
        "Magnesium is given in torsades de pointes, also when its level is normal.",
        "Magnesium is the treatment of choice in torsades de pointes.",
        "Magnesium is a treatment in torsades de pointes.",
        True,
    ),
    (
        "recommendation",
        "Furosemide relieves the breathlessness of pulmonary oedema.",
        "Furosemide is the first-line diuretic in pulmonary oedema.",
        "Furosemide is a diuretic used in pulmonary oedema.",
        False,
    ),
    (
        "epidemiology",
        "Smoking causes most cases of COPD.",
        "Smoking is the only cause of COPD.",
        "Smoking is the main cause of COPD.",
        False,
    ),
    (
        "epidemiology",
        "Cancer is behind many cases of hypercalcaemia in hospital.",
        "The most common cause of hypercalcaemia in hospital is cancer.",
        "A common cause of hypercalcaemia in hospital is cancer.",
        True,
    ),
    (
        "test_accuracy",
        "A normal D-dimer rules out pulmonary embolism when the clinical probability is low.",
        "A normal D-dimer always rules out pulmonary embolism.",
        "A normal D-dimer rules out pulmonary embolism when the clinical probability is low.",
        True,
    ),
    (
        "test_accuracy",
        "Ultrasound finds nearly all gallstones in the gallbladder.",
        "Ultrasound is extremely accurate for gallstones.",
        "Ultrasound is accurate for gallstones.",
        True,
    ),
    (
        "test_accuracy",
        "Troponin is raised in any injury of the heart muscle.",
        "Troponin is the only marker that detects myocardial injury.",
        "Troponin is a marker that detects myocardial injury.",
        True,
    ),
    (
        "test_accuracy",
        "The D-dimer is raised in most people with pulmonary embolism.",
        "The D-dimer is always raised in pulmonary embolism.",
        "The D-dimer is usually raised in pulmonary embolism.",
        True,
    ),
    (
        "mechanism",
        "Hyperkalaemia can cause peaked T waves, and the ECG may be normal too.",
        "Hyperkalaemia always causes peaked T waves.",
        "Hyperkalaemia can cause peaked T waves.",
        True,
    ),
    (
        "trial_result",
        "Colchicine made recurrences of pericarditis fewer.",
        "Colchicine always prevents recurrent pericarditis.",
        "Colchicine may prevent recurrent pericarditis.",
        True,
    ),
    (
        "trial_result",
        "Dexamethasone lowered deaths in pneumococcal but not in other bacterial meningitis.",
        "Dexamethasone dramatically reduces mortality in bacterial meningitis.",
        "Dexamethasone reduces mortality in pneumococcal meningitis.",
        False,
    ),
    (
        "trial_result",
        "Dapagliflozin lowered admissions for heart failure by about a quarter.",
        "Dapagliflozin clearly lowered admissions for heart failure.",
        "Dapagliflozin lowered admissions for heart failure.",
        False,
    ),
    (
        "trial_result",
        "SGLT2 inhibitors lower admissions for heart failure; deaths were no fewer.",
        "SGLT2 inhibitors lower admissions for heart failure and deaths.",
        "SGLT2 inhibitors lower admissions for heart failure.",
        False,
    ),
    (
        "mechanism",
        "ACE inhibitors dilate the efferent arteriole.",
        "ACE inhibitors dilate the efferent arteriole, which explains every rise in creatinine.",
        "ACE inhibitors dilate the efferent arteriole.",
        True,
    ),
    (
        "trial_result",
        "The trial took in people with an ejection fraction below 40%.",
        "The pivotal trial took in people with an ejection fraction below 40%.",
        "The trial took in people with an ejection fraction below 40%.",
        True,
    ),
    (
        "epidemiology",
        "Lithium toxicity at normal levels is described, mostly after years of use.",
        "Lithium toxicity never occurs at normal levels.",
        "Lithium toxicity rarely occurs at normal levels.",
        True,
    ),
    (
        "trial_result",
        "Early mobilisation shortened the stay after hip surgery.",
        "Early mobilisation definitely shortens the stay after hip surgery.",
        "Early mobilisation shortens the stay after hip surgery.",
        True,
    ),
    (
        "trial_result",
        "Anticoagulation prevented more strokes than aspirin in atrial fibrillation.",
        "Anticoagulation is far better than aspirin in atrial fibrillation.",
        "Anticoagulation is better than aspirin in atrial fibrillation.",
        True,
    ),
    (
        "recommendation",
        "An echocardiogram is done in new atrial fibrillation.",
        "Every patient with new atrial fibrillation needs an echocardiogram.",
        "Patients with new atrial fibrillation need an echocardiogram.",
        False,
    ),
    (
        "recommendation",
        "Beta-blockers lower the risk of a first variceal bleed.",
        "Beta-blockers prevent a first variceal bleed.",
        "Beta-blockers lower the risk of a first variceal bleed.",
        False,
    ),
    (
        "trial_result",
        "Steroids help most people with polymyalgia within a week.",
        "Steroids help everyone with polymyalgia within a week.",
        "Steroids help most people with polymyalgia within a week.",
        False,
    ),
    (
        "recommendation",
        "Gastroscopy is done within 24 hours in upper gastrointestinal bleeding.",
        "Gastroscopy within 24 hours is mandatory in upper gastrointestinal bleeding.",
        "Gastroscopy is done within 24 hours in upper gastrointestinal bleeding.",
        False,
    ),
]


def test_how_many_good_narrowings_are_let_in():
    """Thirty that a careful checker may write, made up. The closed list is short, and loses nine of them: a
    sentence then stays for the examiner, and no dose changes. Another number is a change of what is taught."""
    got = [
        judged(was, now, claim("qc3", kind=kind, statement=says)) is None
        for kind, says, was, now, _ in REALISTIC
    ]
    assert got == [let_in for *_, let_in in REALISTIC] and (sum(got), len(got)) == (21, 30)


def test_a_fact_may_become_what_its_claim_says_word_for_word(tmp_path):
    """Its whole statement, where nothing follows that may lean on the sentence, no treatment stands beside it,
    and it is still on the same thing. Never half a statement, one of another claim, or one with a new figure."""
    squeak = fact("qc5", "Oil stops a squeak if the joint is not wet.")
    was, now = (
        "Oil always stops a squeak [qc5].",
        "Oil stops a squeak if the joint is not wet [qc5].",
    )
    at = {  # {the block: (what it says, whether it is let in)}
        "Q1 decisive": ("Widgets hum [qc1]. " + was, True),
        "Q1.1 teach": (was + " Widgets hum [qc1].", True),
        "Q2 teach": ("- %s\n- Widgets hum [qc1]." % was, True),
        "Q1 deeper": (was + " It is brown [qc5].", False),
        "Q2 missed": ("Signs:\n- %s\n- Widgets hum [qc1]." % was, False),
        # in the other kit, where one block gives a dose of it
        "case.2 teach": ("Give oil 10 mL daily [qc7]. " + was, False),
        "case differential": ("Widgets hum [qc1]. " + was, False),
    }
    w = written(tmp_path, squeak, *[c for c in CLAIMS if c["id"] == "qc7"])
    for block, (body, _) in at.items():
        put(w, block, body)
    kept(w, findings=[finding("overstated", b, was, now, item=b[:4].strip(" .1")) for b in at])
    files = unpacked(w)["files"]
    for block, (body, let_in) in at.items():
        want = body.replace(was, now) if let_in else body
        assert block_text(files[kit_of(block)], block) == want, block
    for other, why in (
        ("Oil stops a squeak if the joint is dry [qc5].", "words"),
        ("Oil stops a squeak [qc5].", None),  # praise alone is gone
        ("Resin sets [qc6].", "words"),  # not the sentence's thing
    ):
        claims_ = (squeak, fact("qc6", "Resin sets."))
        assert judged("Oil always stops a squeak [qc5, qc6].", other, *claims_) == why
    dosed = claim("qc5", kind="trial_result", statement="Oil stops 12 of 100 squeaks.")
    assert judged("Oil always stops a squeak", "Oil stops 12 of 100 squeaks", dosed) == "figure"


def test_a_claim_that_was_not_confirmed_shows_nothing(tmp_path):
    """Its page could not be read: its figure is no proof of the dose, and its kind none of a fact."""
    w = written(
        tmp_path,
        claim("qc3", kind="dose", statement="Oil is given 10 mL daily."),
        fact("qc4", "Oil lasts."),
    )
    dose, fact_ = "Always give oil 10 mL daily [qc3].", "Resin always helps [qc4]."
    put(w, "Q1 decisive", "Widgets hum [qc1]. " + dose)
    put(w, "Q1 deeper", "Widgets hum [qc1]. " + fact_)
    found = [finding("overstated", "Q1 decisive", dose, "Give oil 10 mL daily [qc3].")]
    found.append(finding("unsupported", "Q1 deeper", fact_))
    result = kept(w, {"qc3": "unreachable", "qc4": "unreachable"}, found)
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (0, 0)
    line = next(x for x in above(w, "Q1 decisive") if "left in" in x)
    assert 'nothing of "10 mL daily" as it stands here; "Oil is given 10 mL daily." (not' in line


def test_no_figure_of_a_wrong_claims_page_is_let_in(tmp_path):
    """The checker's words on a page are prose, which also says what the page does not give: a figure stands only on
    another claim, one that stands. The first two are the same wrong dose, narrowed, and repeated as it is. After
    the author's revision, when a wrong dose goes back no more."""
    w = written(
        tmp_path,
        claim("qc3", kind="trial_result", statement="Adrenaline improves survival."),
        claim("qc4", kind="trial_result", statement="Adrenaline lasts long."),
        claim("qc5", kind="trial_result", statement="Adrenaline lasts 8 minutes."),
    )
    pairs = [  # (the sentence, what is offered for it, whether it is let in)
        (
            "Adrenaline 5 mg always improves survival [qc3].",
            "Adrenaline 5 mg improves survival [qc3].",
            False,
        ),
        (
            "Adrenaline 5 mg improves survival [qc3].",
            "Adrenaline 5 mg improves survival [qc3].",
            False,
        ),
        ("Adrenaline 0.5 mg always saves [qc3].", "Adrenaline 0.5 mg saves [qc3].", False),
        ("Adrenaline 5 mg always lasts [qc4].", "Adrenaline 5 mg lasts [qc4].", False),
        (
            "Adrenaline always lasts 8 minutes [qc3, qc5].",
            "Adrenaline lasts 8 minutes [qc5].",
            True,
        ),
        (
            "Adrenaline always lasts 9 minutes [qc3, qc5].",
            "Adrenaline lasts 9 minutes [qc5].",
            False,
        ),
        ("Adrenaline always acts [qc3].", "Adrenaline acts [qc3].", True),
        ("Adrenaline acts fast [qc3].", "Adrenaline acts fast [qc3].", True),
    ]
    put(w, "Q1 decisive", "\n".join("- " + was for was, _, _ in pairs))
    turn(w)
    found = [finding("overstated", "Q1 decisive", was, now) for was, now, _ in pairs]
    checker(w, {"qc3": "changed"}, found, says="the page gives 0.5 mg, not 5 mg")
    assert turn(w)["phase"] == "prepared"
    left = block_text(unpacked(w)["files"][QUESTIONS], "Q1 decisive").split("\n")
    assert left == ["- " + (now if let_in else was) for was, now, let_in in pairs]
    lines_ = above(w, "Q1 decisive")
    for was in ("Adrenaline 5 mg always improves survival", "Adrenaline 5 mg improves survival"):
        (line,) = (x for x in lines_ if '"%s [qc3]."' % was in x)
        assert (
            'its claims say: nothing of "5 mg" as it stands here; the page: the page gives 0.5'
            in line
        )
        assert "left in, as it may limit a treatment: correct it here" in line


def test_no_word_of_a_page_is_put_in(tmp_path):
    """A qualifier that only the page of a wrong claim has: nobody checks it after him."""
    w = written(tmp_path, fact("qc3", "Oil always helps and cools."))
    pairs = [
        ("Oil always helps a cog [qc3].", "Oil helps a cog in old widgets [qc3]."),
        ("Oil always helps a wheel [qc3].", "Oil helps a wheel in adults [qc3]."),
    ]
    put(w, "Q1 decisive", listed([was for was, _ in pairs]).replace("[qc7]", "[qc1]"))
    found = [finding("overstated", "Q1 decisive", was, now) for was, now in pairs]
    kept(w, {"qc3": "changed"}, found, says="the page says so of old widgets, and of adults")
    assert block_text(unpacked(w)["files"][QUESTIONS], "Q1 decisive") == listed(
        [was for was, _ in pairs]
    ).replace("[qc7]", "[qc1]")


def test_a_sentence_with_no_narrower_one_is_taken_out(tmp_path):
    w = written(tmp_path)
    was = "**The widget’s** arm always rattles – ever [qc1]."
    put(w, "Q1.1 teach", "Widgets hum [qc1]. %s\nSource: Handbook [qc1]" % was)
    # quoted without its emphasis, with another dash and apostrophe
    quoted = "The widget's arm always rattles - ever."
    result = kept(w, findings=[finding("unsupported", "Q1.1 teach", quoted)])
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (0, 1)
    assert block_text(unpacked(w)["files"][QUESTIONS], "Q1.1 teach") == (
        "Widgets hum [qc1].\nSource: Handbook [qc1]"
    )


def test_a_line_that_names_a_source_goes_with_the_last_sentence_that_rests_on_it(tmp_path):
    w = written(tmp_path, *[fact(c, "Oil comes first.") for c in ("qc3", "qc4", "qc5")])
    put(
        w,
        "Q1.1 teach",
        "Widgets hum [qc1]. Oil it [qc3].\nSource: Handbook [qc1, qc3]\nSource: Leaflet [qc3]",
    )
    put(w, "Q1 decisive", "Widgets hum [qc1]. Oil always comes early [qc4].\nSource: Leaflet [qc4]")
    put(w, "Q2 teach", "Oil comes first [qc5].\nSource: Leaflet [qc5]")
    one = finding(
        "overstated", "Q1 decisive", "Oil always comes early [qc4].", "Oil comes early [qc4]."
    )
    result = kept(w, dict.fromkeys(("qc3", "qc4", "qc5"), "changed"), [one])
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (1, 1)
    kit = unpacked(w)["files"][QUESTIONS]
    assert block_text(kit, "Q1.1 teach") == "Widgets hum [qc1].\nSource: Handbook [qc1, qc3]"
    assert block_text(kit, "Q1 decisive") == (
        "Widgets hum [qc1]. Oil comes early [qc4].\nSource: Leaflet [qc4]"
    )
    assert block_text(kit, "Q2 teach") == "Oil comes first [qc5].\nSource: Leaflet [qc5]"


def test_a_teaching_block_is_never_narrowed_past_the_length_the_lint_allows(tmp_path):
    now = "Widgets hum where the bench is level and the room is cold enough for it [qc3]."
    w = written(tmp_path, fact("qc3", now.replace(" [qc3]", "")))
    fill = " ".join(["quietly"] * 80)
    put(w, "Q1.1 teach", "Widgets hum %s [qc1]. Widgets always hum [qc3]." % fill)
    one = finding("overstated", "Q1.1 teach", "Widgets always hum.", now)
    # with room for it, once what is to be taken out, before it in the block, is gone
    fill = "Widgets hum %s [qc1]. " % " ".join(["quietly"] * 60)
    put(w, "Q2 teach", fill + "Oil %s [qc1]. Widgets always hum [qc3]." % " ".join(["helps"] * 14))
    more = [finding("overstated", "Q2 teach", "Widgets always hum.", now, "Q2")]
    more += [finding("unsupported", "Q2 teach", "Oil %s." % " ".join(["helps"] * 14), item="Q2")]
    result = kept(w, findings=[one] + more)
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (1, 2)
    assert block_text(unpacked(w)["files"][QUESTIONS], "Q2 teach") == fill + now


def test_a_row_of_a_table_stays_as_it_is(tmp_path):
    """One cell may be the condition for the next, and the head says of each what it is: none is narrowed, and no row
    is taken out. Each has its line for the examiner."""
    w = written(tmp_path)
    rows = [  # (a row, what is offered for it)
        ("| The hum is always loud | oil [cc1] |", "| The hum is loud | oil [cc1] |"),
        ("| Heat | cold. Never warm [cc1] |", "Seldom warm [cc1]"),  # for a cell
        ("| Oil | dry [cc1] |", None),
        ("| Rust | is always red, brown [cc1] |", "| Rust | is red [cc1] |"),
        ("| Noise is always there | not [cc1] |", "| Noise is not | there [cc1] |"),
    ]
    body = "| Sign | Widget |\n|---|---|\n" + "\n".join(r for r, _ in rows)
    put(w, "case differential", body)
    found = [finding("overstated", "case differential", r, now) for r, now in rows]
    found[1]["sentence"] = "Never warm"
    result = kept(w, findings=found)
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (0, 0)
    assert block_text(unpacked(w)["files"][CASE], "case differential") == body
    assert len(above(w, "case differential")) == len(rows)


def test_a_sentence_that_stands_twice_in_its_block_is_mended_in_both_places(tmp_path):
    w = written(tmp_path)
    twice = (
        "Oil always helps [qc1]. Widgets hum [qc1]. Oil always helps [qc1].\n- Rust spreads [qc1]."
    )
    put(w, "Q1.1 teach", twice)
    put(w, "Q1 decisive", twice.replace("\n- ", " "))
    one = "Oil always helps [qc1]."
    found = [finding("overstated", "Q1.1 teach", one, "Oil helps [qc1].")]
    kept(w, findings=found + [finding("overstated", "Q1 decisive", one)])
    kit = unpacked(w)["files"][QUESTIONS]
    assert block_text(kit, "Q1.1 teach") == twice.replace("always ", "")
    assert block_text(kit, "Q1 decisive") == "Widgets hum [qc1]. Rust spreads [qc1]."


def test_a_cell_that_two_rows_hold_names_no_sentence_and_goes_back(tmp_path):
    w = written(tmp_path)
    rows = "| Sign | Widget |\n|---|---|\n| Hum | never seen [cc1] |\n| Heat | never seen [cc1] |"
    put(w, "case differential", rows)
    goes_back(
        w, {"overstated": 1}, findings=[finding("overstated", "case differential", "never seen")]
    )


# ---- a sentence taken out, or left in for the examiner


LOST = [  # (the block, the sentence in it that no claim holds). Each of these went, and the dose left was of another
    # drug, or without its limit (#925, second review)
    (
        "Aspirin works [qc3]. Clopidogrel always works best [qc4]. Load with 300 mg, then 75 mg daily [qc5].",
        "Clopidogrel always works best [qc4].",
    ),
    (
        "Aspirin works [qc3]. Prasugrel always works best [qc4]. People under 50 kg get 15 mg [qc5].",
        "Prasugrel always works best [qc4].",
    ),
    (
        "Aspirin works [qc3]. Ertapenem always works best [qc4]. Renal failure calls for 250 mg [qc5].",
        "Ertapenem always works best [qc4].",
    ),
    (
        "Aspirin works [qc3]. Vancomycin always works best [qc4]. Infuse over 60 minutes [qc5].",
        "Vancomycin always works best [qc4].",
    ),
    (
        "Give methotrexate 15 mg [qc3]. Methotrexate is given once a week, not daily [qc4].",
        "Methotrexate is given once a week, not daily [qc4].",
    ),
    (
        "Give gentamicin 5 mg/kg [qc3]. Kidney function decides the dose [qc4].",
        "Kidney function decides the dose [qc4].",
    ),
    (
        "Give lithium 300 mg twice daily [qc3]. Lithium is not for people with kidney failure [qc4].",
        "Lithium is not for people with kidney failure [qc4].",
    ),
    (
        "Give enalapril 5 mg daily [qc3]. Pregnant women get methyldopa instead [qc4].",
        "Pregnant women get methyldopa instead [qc4].",
    ),
    # and one that no word tells for a limit, also beside a treatment without its dose
    (
        "Treat rust with oil [qc3]. Kidney failure rules it out [qc4].",
        "Kidney failure rules it out [qc4].",
    ),
    (
        "Give metformin 500 mg twice daily [qc3]. Kidney failure rules it out [qc4].",
        "Kidney failure rules it out [qc4].",
    ),
]


@pytest.mark.parametrize("kind", ["recommendation", "mechanism", "trial_result"])
def test_a_dose_keeps_its_drug_and_its_limit(tmp_path, kind):
    """However the claims are filed, and whatever words the sentence has: beside a dose, none is taken out."""
    assert len(LOST) == len(TEACHING)
    w = written(
        tmp_path, *[claim(c, kind=kind, statement="Oil helps.") for c in ("qc3", "qc4", "qc5")]
    )
    at = list(zip(TEACHING, LOST))
    for block, (body, _) in at:
        put(w, block, body)
    result = kept(w, findings=[finding("unsupported", block, x) for block, (_, x) in at])
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (0, 0) and settled(w) == 0
    assert result["checks"]["findings"] == {"unsupported": len(LOST)}
    files = unpacked(w)["files"]
    for block, (body, faulty) in at:
        assert block_text(files[kit_of(block)], block) == body
        (line,) = above(w, block)
        assert line.startswith("<!-- check: a sentence no cited claim holds") and faulty in line
        assert "left in, as it may limit a treatment: correct it here" in line


def test_the_confirmed_wrong_meanings_are_not_let_in(tmp_path):
    """Each was: an indication of one sign in place of two, a drug in the place of the other, and a condition lent from
    a claim that warns of harm in it (#925, second review)."""
    w = written(
        tmp_path,
        claim(
            "qc3", kind="dose", statement="Ceftriaxone 2 g is given in fever and neck stiffness."
        ),
        claim("qc4", statement="Atropine is given in bradycardia and hypotension."),
        fact("qc5", "Apixaban replaces warfarin."),
        fact("qc6", "Gout causes joint pain."),
        claim("qc7", statement="ACE inhibitors lower blood pressure."),
        fact("qc8", "ACE inhibitors harm the child in pregnancy."),
    )
    pairs = [
        (
            "Always give ceftriaxone 2 g in fever and neck stiffness [qc3].",
            "Give ceftriaxone 2 g in fever [qc3].",
        ),
        ("Ceftriaxone 2 g in fever and neck stiffness [qc3].", "Ceftriaxone 2 g in fever [qc3]."),
        (
            "Atropine always helps in bradycardia and hypotension [qc4].",
            "Atropine helps in bradycardia [qc4].",
        ),
        ("Apixaban always replaces warfarin [qc5].", "Apixaban is replaced by warfarin [qc5]."),
        ("Gout always causes joint pain [qc6].", "Gout is caused by joint pain [qc6]."),
        (
            "ACE inhibitors always lower blood pressure [qc7, qc8].",
            "ACE inhibitors lower blood pressure in pregnancy [qc7, qc8].",
        ),
        (
            "ACE inhibitors always ease the heart [qc8].",
            "ACE inhibitors ease the heart in pregnancy [qc8].",
        ),
    ]
    body = "Widgets hum [qc1]. Give oil 5 mg [qc3].\n" + "\n".join("- " + was for was, _ in pairs)
    put(w, "Q1 decisive", body)
    result = kept(w, findings=[finding("overstated", "Q1 decisive", *pair) for pair in pairs])
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (0, 0)
    assert block_text(unpacked(w)["files"][QUESTIONS], "Q1 decisive") == body
    lines_ = above(w, "Q1 decisive")
    assert len(lines_) == len(pairs) and all("left in, as" in x for x in lines_)


FAULTY = "Resin always helps [qc1]."
HANGS = [  # (a block on facts, the sentence in it that no claim holds, why it stays)
    ("Widgets hum [qc1]. %s It is brown [qc1]." % FAULTY, FAULTY, "leans"),
    ("Widgets hum [qc1]. %s But oil does too [qc1]." % FAULTY, FAULTY, "leans"),
    ("Widgets hum [qc1]. %s However, rust spreads [qc1]." % FAULTY, FAULTY, "leans"),
    ("Widgets hum [qc1]. %s This is common [qc1]." % FAULTY, FAULTY, "leans"),
    ("Widgets hum [qc1]. %s **They** hum [qc1]." % FAULTY, FAULTY, "leans"),
    ("Widgets hum [qc1].\n- %s\n- In rain, it rattles [qc1]." % FAULTY, FAULTY, "leans"),
    ("Widgets hum [qc1]. %s\n\nThe effect fades in frost [qc1]." % FAULTY, FAULTY, "leans"),
    (
        "Widgets hum [qc1]. %s Rust spreads." % FAULTY,
        FAULTY,
        "leans",
    ),  # on no claim: nothing shows it
    (
        "Resin always helps in these [qc1]:\n- frost [qc1]\n- rain [qc1]",
        "Resin always helps in these [qc1]:",
        "list",
    ),
    (
        "Resin has its signs [qc1].\n- frost [qc1]\n- rain [qc1]",
        "Resin has its signs [qc1].",
        "list",
    ),
    (
        "Widgets hum [qc1].\n\n| Resin | [qc1] |\n|---|---|\n| rust | spreads |",
        "| Resin | [qc1] |",
        "list",
    ),
    ("Oil helps in rain [qc1]. But not in frost [qc1].", "But not in frost [qc1].", "limit"),
    ("Widgets hum [qc1]. Resin never helps [qc1].", "Resin never helps [qc1].", "limit"),
    ("Widgets hum [qc1]. Frost sets the dose [qc1].", "Frost sets the dose [qc1].", "limit"),
    ("Avoid oil in frost [qc1]. %s" % FAULTY, FAULTY, "limit"),
    ("Oil is given in frost [qc1]. %s" % FAULTY, FAULTY, "limit"),
    (
        "Widgets hum [qc1]. Oil them [qc1].\n- Check the noise [qc1].\n- %s" % FAULTY,
        FAULTY,
        "limit",
    ),
    ("Widgets hum above 4 [qc1]. %s" % FAULTY, FAULTY, "limit"),
    ("Widgets hum for 3 days [qc1]. %s" % FAULTY, FAULTY, "limit"),
    ("Widgets hum half the night [qc1]. %s" % FAULTY, FAULTY, "limit"),
    ("Where it fails:\n- frost [qc1]\n- rain [qc1]\n\nWidgets hum [qc1].", "rain [qc1]", "list"),
    ("### Contraindications\n- Frost [qc1].\n- Rain [qc1].", "Rain [qc1].", "limit"),
    ("### Signs\n- Frost [qc1].\n- Rain [qc1].", "Rain [qc1].", "list"),
    ("It is so once all of these are met:\n- rust [qc1]\n- heat [qc1]", "rust [qc1]", "list"),
    ("Widgets hum [qc1].\nWhat decides it:\n%s\n\nRust spreads [qc1]." % FAULTY, FAULTY, "list"),
    ("Widgets hum [qc1]. Why resin? %s" % FAULTY, FAULTY, "list"),
    ("Widgets hum [qc1].\n### Resin\n%s\n### Rust\nRust spreads [qc1]." % FAULTY, FAULTY, "list"),
    ("Widgets hum [qc1].\n**Resin**\n%s Rust spreads [qc1]." % FAULTY, FAULTY, "list"),
    (
        "Widgets hum [qc1].\n\n| Sign | Seen |\n|---|---|\n| Resin helps | [qc1] |\n| Rust | red [qc1] |",
        "Resin helps",
        "list",
    ),
    ("Two signs decide it [qc1]. Rust spreads [qc1].", "Two signs decide it [qc1].", "list"),
    ("Two things decide it:\n- %s\n- Rust spreads [qc1]." % FAULTY, FAULTY, "list"),
    ("Two signs decide it. %s Rust spreads [qc1]." % FAULTY, FAULTY, "list"),
    ("### Rust\nSigns of it:\n- %s\nSource: Handbook [qc1]" % FAULTY, FAULTY, "all"),
]
GOES = [  # and what stands without it
    ("Widgets hum [qc1]. %s" % FAULTY, "Widgets hum [qc1]."),
    (
        "Widgets hum [qc1]. %s Rust spreads [qc1]." % FAULTY,
        "Widgets hum [qc1]. Rust spreads [qc1].",
    ),
    (
        "%s Widgets hum when their arm is cold [qc1]." % FAULTY,
        "Widgets hum when their arm is cold [qc1].",
    ),
    (
        "Widgets hum [qc1].\n- %s\n- Rust spreads [qc1]." % FAULTY,
        "Widgets hum [qc1].\n- Rust spreads [qc1].",
    ),
    ("- Widgets hum [qc1].\n- %s" % FAULTY, "- Widgets hum [qc1]."),
    (
        "### Rust\nWidgets hum [qc1]. %s\n### This\nIt spreads [qc1]." % FAULTY,
        "### Rust\nWidgets hum [qc1].\n### This\nIt spreads [qc1].",
    ),
]


def test_a_sentence_that_something_may_hang_on_stays_and_the_examiner_is_told(tmp_path):
    """Without it the rest could say something else: `it` is another thing, a lead-in brings in nothing, one of two
    things is left, a limit is lost. It stays as it was, with what its claims say above it."""
    facts = {"qc1": fact("qc1")}
    assert [(b, x) for b, x, why in HANGS if cme.hangs_on(b, x, facts) != why] == []
    assert [
        b for b, x, _ in HANGS + [(b, FAULTY, 0) for b, _ in GOES] if not cme.hangs_on(b, x)
    ] == []
    w = written(tmp_path)
    reasons = {why: (body, x) for body, x, why in HANGS}
    at = list(zip(TEACHING, sorted(reasons.items())))
    for block, (_, (body, _)) in at:
        put(w, block, body)
    result = kept(w, findings=[finding("unsupported", block, x) for block, (_, (_, x)) in at])
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (0, 0) and settled(w) == 0
    # `more` is of advice alone (tests/test_advice.py)
    assert set(reasons) == set(cme.LEFT_WHY) - {"more"} and result["checks"]["findings"] == {
        "unsupported": 4
    }
    files = unpacked(w)["files"]
    for block, (why, (body, faulty)) in at:
        assert block_text(files[kit_of(block)], block) == body
        (line,) = above(w, block)
        assert line.startswith("<!-- check: a sentence no cited claim holds")
        assert '"%s"' % faulty.replace("|", "/") in line  # a table's bars, in a comment
        assert 'its claims say: "%s"' % FACT in line
        assert "left in, as %s: correct it here" % cme.LEFT_WHY[why] in line


def test_a_sentence_that_nothing_hangs_on_goes(tmp_path):
    w = written(tmp_path)
    at = list(zip(TEACHING, GOES))
    for block, (body, _) in at:
        put(w, block, body)
    result = kept(w, findings=[finding("unsupported", block, FAULTY) for block, _ in at])
    assert result["checks"]["cut"] == len(GOES)
    files = unpacked(w)["files"]
    for block, (_, left) in at:
        assert block_text(files[kit_of(block)], block) == left
        assert above(w, block)[0].startswith("<!-- check: taken out: ")


LEANS = """It is red.
**They** hum.
The effect fades in frost.
Clearly, it is cheap.
Rust follows from this.
Same for oil.
Works fast.
Side effects: rust.
Breaks in frost.
Binds water.
Oil does too.
Both are cheap.
Heat makes it worse.""".splitlines()
STANDS_ALONE = """Oil is cheap.
Widgets hum when their arm is cold.
The effect of oil fades.
The risk of rust is highest in frost.
In frost, oil sets.
Rust is common in the old.
Side effects of oil are rare.
HARBOUR-2 tested oil.""".splitlines()


def test_which_sentences_are_shown_to_lean_on_nothing_before_them():
    """By what its claim says: the next sentence names that itself, and the claim nothing that only the sentence
    before it does."""

    def hangs(after, says):
        body = "Widgets hum [qc1]. %s %s [qc2]." % (FAULTY, after.rstrip("."))
        return cme.hangs_on(body, FAULTY, {"qc1": fact("qc1"), "qc2": fact("qc2", says)})

    on_resin = "Resin works, breaks, binds water, and has side effects in frost and heat."
    assert [x for x in LEANS if hangs(x, on_resin) != "leans"] == []
    assert [x for x in STANDS_ALONE if hangs(x, x)] == []
    assert (
        hangs("Oil is cheap.", "Oil is cheaper than resin.") == "leans"
    )  # which it may have left out
    assert hangs("Oil is cheap.", "Resin is dear, and oil is cheap.") == "leans"
    assert hangs("Heat is bad.", "Glue thins in heat.") == "leans"  # of what, it does not say
    # and a later one too, past one that stands alone
    body = "Widgets hum [qc1]. %s Oil is cheap [qc2]. Glue sets [qc3]." % FAULTY
    for says, why in (("Glue sets.", None), ("Glue and resin set.", "leans")):
        claims_ = [fact("qc1"), fact("qc2", "Oil is cheap."), fact("qc3", says)]
        assert cme.hangs_on(body, FAULTY, {c["id"]: c for c in claims_}) == why


LIMIT = """Oil is contraindicated in frost.
Avoid oil in frost.
Never start oil without testing.
Oil must not be given in frost.
Oil should not be combined with resin.
Oil is not recommended in frost.
Oil is unsafe in frost.
Oil interacts with resin.
Caution in frost.
Stop oil when rust appears.
Oil is stopped when rust appears.
Halve oil in frost.
Titrate the dose to the noise.
A lower dose is used in frost.
Frost halves the dose.
The dose must be adjusted in frost.
The maximum is 20 mL daily.
Give at most 20 mL.
No more than 20 mL a day.
Do not exceed 20 mL.
Withhold oil below 5 mmol/L.
Give oil only if dry.
Give oil unless it is wet.
Continue oil until dry.
Oil is reserved for severe rust.
Old widgets need less oil.""".splitlines()
LIMIT_OF_A_DOSE = """In frost, 5 mL daily.
In frost, oil 5 mL is enough.
Children take 5 mL.
The old take 5 mL.
Frost: 5 mL daily.
5 mL is enough.
Half in frost.
Less in frost.
Children are another matter.
Frost changes everything.
Ask about frost.""".splitlines()
NO_LIMIT = """Oil always helps.
Oil lowers the risk of rust.
Oil halves slips.
Oil stops slips in 12 of 100 widgets.
Oil does not prevent rust.
Oil eases rust in more than 90% of widgets.
Oil is the only preferred lubricant.
Rust spreads until oiled.
Rust is common in the old.
Resin 5 mL daily helps.
Oil lasts 8 days.""".splitlines()


def test_which_claims_limit_a_treatment_in_words():
    """For who mends a wrong one. What the words miss is no matter for a sentence in a block: beside a dose, none is
    taken out, a limit or not, and none beside advice."""
    assert [x for x in LIMIT if not cme.text_limits(x)] == []
    assert [x for x in NO_LIMIT if cme.text_limits(x)] == []
    for first, kind in (
        ("Give oil 10 mL daily", "mechanism"),
        ("Give oil in rust", "recommendation"),
    ):
        claims_ = {"qc1": claim("qc1", kind=kind, statement="Oil helps.")}
        for x in LIMIT + LIMIT_OF_A_DOSE + NO_LIMIT:
            x = x.rstrip(".") + " [qc1]."
            assert cme.hangs_on("%s [qc1]. %s" % (first, x), x, claims_) == "limit", x


def test_a_limit_in_another_block_of_the_kit_stays_too():
    """The dose stands in the teaching, and what may be its limit in the deeper evidence, a block on facts. It names
    the drug itself, or its claim does."""
    body, x = (
        "Widgets hum [qc1]. Kidney failure raises its level [qc2].",
        "Kidney failure raises its level [qc2].",
    )
    claims_ = {"qc1": fact("qc1"), "qc2": fact("qc2", "Kidney failure raises oil levels.")}
    claims_["qc3"] = claim("qc3", kind="dose", statement="Oil is given 10 mL daily.")
    dose = "<!-- block: Q1.1 teach -->\nGive %s 10 mL daily [qc3].\n<!-- /block -->"
    assert cme.hangs_on(body, x, claims_, dose % "it") == "limit"
    assert cme.hangs_on(body, x, claims_, dose.replace("qc3", "qc1") % "resin") is None
    assert cme.hangs_on(body, x, claims_) is None


def test_a_sentence_goes_after_the_one_that_leans_on_it_has_gone(tmp_path):
    """Both are beyond their claims, and the second, which says `it`, goes first. Where the second stays, as it may
    be a limit, so does the first."""
    w = written(tmp_path, fact("qc3", "Oil cools."))
    put(w, "Q1 decisive", "Widgets hum [qc1]. %s It is cheap [qc3]." % FAULTY)
    put(w, "Q1 deeper", "Widgets hum [qc1]. %s It never cools [qc3]." % FAULTY)
    found = [finding("unsupported", block, FAULTY) for block in ("Q1 decisive", "Q1 deeper")]
    result = kept(w, {"qc3": "changed"}, found)  # nothing is said of the sentences on qc3
    assert result["checks"]["cut"] == 2
    kit = unpacked(w)["files"][QUESTIONS]
    assert block_text(kit, "Q1 decisive") == "Widgets hum [qc1]."
    assert block_text(kit, "Q1 deeper") == "Widgets hum [qc1]. %s It never cools [qc3]." % FAULTY
    first, second = sorted(above(w, "Q1 deeper"), key=lambda x: "never" in x)
    assert "what follows may lean on it" in first
    assert "it may limit a treatment" in second and "once a month" in second


def test_a_sentence_that_the_next_one_leans_on_loses_only_words_of_praise(tmp_path):
    """`Oil eases noise. It is brown`, narrowed from `Oil eases noise, and resin …`, would speak of oil."""
    was = "Oil always eases noise, and resin eases cracks [qc3]."
    w = written(tmp_path, fact("qc3", "Oil eases noise."))
    part, word = "Oil eases noise [qc3].", "Oil eases noise, and resin eases cracks [qc3]."
    put(w, "Q1 decisive", was + " It is brown [qc1].")
    put(w, "Q1 deeper", was + " It is brown [qc1].")
    put(w, "Q2 missed", was + " Widgets hum [qc1].")
    at = [("Q1 decisive", part), ("Q1 deeper", word), ("Q2 missed", part)]
    result = kept(w, findings=[finding("overstated", block, was, now) for block, now in at])
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (2, 0)
    kit = unpacked(w)["files"][QUESTIONS]
    assert block_text(kit, "Q1 decisive") == was + " It is brown [qc1]."
    assert block_text(kit, "Q1 deeper") == word + " It is brown [qc1]."
    assert block_text(kit, "Q2 missed") == part + " Widgets hum [qc1]."


def test_under_a_lead_in_that_says_no_nothing_is_narrowed(tmp_path):
    """`Do not: always give oil` allows some, `Do not: give oil` none."""
    w = written(tmp_path)
    was, now = "Always give oil in frost [qc1]", "Give oil in frost [qc1]"
    at = [
        ("Q1 decisive", "Do not:\n- %s\n- shake it [qc1]", False),
        ("Q1 deeper", "### Common mistakes\n- %s\n- shaking [qc1]", False),
        ("Q2 missed", "Things to avoid:\n- shaking [qc1]\n- %s", False),
        ("Q2 hit", "When it is wet:\n- %s\n- shake it [qc1]", True),
        ("case pearls", "Resin does not help [qc1].\n\nWidgets hum [qc1]. %s.", True),
    ]
    for block, body, _ in at:
        put(w, block, body % was)
    kept(w, findings=[finding("overstated", block, was, now) for block, _, _ in at])
    files = unpacked(w)["files"]
    for block, body, let_in in at:
        assert block_text(files[kit_of(block)], block) == body % (now if let_in else was), block


def test_a_lead_in_that_is_narrowed_keeps_its_colon(tmp_path):
    """An order; of another, what follows may be what to do when it is so: `The noise is always loud:`."""
    w = written(tmp_path)
    was, loud = "Always check these [qc1]:", "The noise is always loud [qc1]:"
    put(w, "Q1 decisive", was + "\n- frost [qc1]\n- rain [qc1]")
    put(w, "Q1 deeper", loud + "\n- give oil [qc1]\n- add resin [qc1]")
    found = [finding("overstated", "Q1 decisive", was, "Check these [qc1].")]
    found.append(finding("overstated", "Q1 deeper", loud, "The noise is loud [qc1]."))
    kept(w, findings=found)
    kit = unpacked(w)["files"][QUESTIONS]
    assert block_text(kit, "Q1 decisive") == "Check these [qc1]:\n- frost [qc1]\n- rain [qc1]"
    assert block_text(kit, "Q1 deeper") == loud + "\n- give oil [qc1]\n- add resin [qc1]"


# ---- a block's only sentence


@pytest.mark.parametrize(
    "body",
    [
        "Widgets never rattle [qc1].",
        "### Rattling\nTwo things decide it:\n- Widgets never rattle [qc1].\nSource: Handbook",
        "| Sign | Widget |\n|---|---|\n| Widgets never rattle | [qc1] |",
    ],
)
@pytest.mark.parametrize("now", [None, "Widgets rattle after 3 days [qc1]."])
def test_a_blocks_only_sentence_is_kept_and_shown_when_it_cannot_be_narrowed(tmp_path, body, now):
    w = written(tmp_path)
    put(w, "Q1 decisive", body)
    result = kept(w, findings=[finding("unsupported", "Q1 decisive", "Widgets never rattle", now)])
    assert (result["checks"]["narrowed"], result["checks"]["cut"]) == (0, 0) and settled(w) == 0
    assert result["checks"]["findings"] == {"unsupported": 1}
    assert block_text(unpacked(w)["files"][QUESTIONS], "Q1 decisive") == body
    assert "**Status:** a sentence no cited claim holds\n**Blocks:** Q1 decisive" in shown(w)
    assert "3 days" not in shown(w)


def test_a_blocks_only_sentence_can_be_narrowed(tmp_path):
    w = written(tmp_path)
    put(w, "Q1 decisive", "Widgets never help [qc1].")
    now = "Widgets seldom help [qc1]."
    one = finding("unsupported", "Q1 decisive", "Widgets never help.", now)
    assert kept(w, findings=[one])["checks"]["narrowed"] == 1
    assert block_text(unpacked(w)["files"][QUESTIONS], "Q1 decisive") == now


def test_the_only_sentence_on_a_wrong_claim_is_kept_with_what_its_page_says(tmp_path):
    w = written(tmp_path, fact("qc3", "Oil comes first."))
    put(w, "Q1 decisive", "Oil comes first [qc3]. Oil it, then tune it [qc3].")
    result = kept(w, {"qc3": "changed"})
    assert result["checks"]["cut"] == 1  # one goes, the other stays
    files = unpacked(w)["files"]
    assert block_text(files[QUESTIONS], "Q1 decisive") == "Oil comes first [qc3]."
    at = files["evidence_questions.md"].index("qc3: Oil comes first.")
    block = files["evidence_questions.md"][at:].split("\n### ")[0]
    assert "**Status:** changed" in block and "**Blocks:** Q1 decisive" in block
    assert "once a month" in block


# ---- the bank's claims


def test_a_bank_claim_read_otherwise_is_disputed_and_what_teaches_it_mended(tmp_path):
    from test_claims_reread import bank_claim, with_rereads

    w = written(tmp_path)
    turn(w)
    told_ = {"kind": "mechanism", "statement": "Oil comes first."}
    with_rereads(w.p("next"), [bank_claim("ab-1", **told_)])  # as if the bank had given it
    job = w.read_json("work.json")
    job[cme.ENGINE_FILES]["claims_plan.json"] = cme.file_sha(w.p("next", "claims_plan.json"))
    w.write("work.json", job)
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first [ab-1].")
    assert turn(w)["phase"] == "prepare_checking"
    checker(w, {"ab-1": "changed"})
    result = turn(w)["next"]["result"]
    assert result["stashed"] is True and result["checks"]["cut"] == 1
    assert result["checks"]["bank_claims"]["disputed"] == 1
    assert result["claims_out"]["readings"]["disagree"] == 1
    assert block_text(unpacked(w)["files"][QUESTIONS], "Q1.1 teach") == "Widgets hum [qc1]."


def test_a_claim_a_search_found_is_not_asked_for_again_once_its_sentence_is_gone(tmp_path):
    """Read for the questions, the first part that cited it. Its sentence there is taken out, and the
    case, which cites it too, does not have it read a second time."""
    from test_claims_search import bundle, drawn_id, say, search

    w = written(tmp_path)
    cid, _ = drawn_id(w)
    slots = [i["slot"] for i in w.read_json("next", "plan.json")["items"]]
    bundle(w, [say(cid, "Sprockets are oiled.", "corroborated", kind="mechanism")])
    for slot in ("focused", "case"):
        search(w, "sprocket", item=slots.index(slot) + 1)
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil the sprocket [%s]." % cid)
    put(w, "case.2 teach", "Oil the sprocket [%s]." % cid)
    sealed = read(w.p("next"), "sealed_case.md")
    write(w.p("next"), "sealed_case.md", sealed.replace("setting: ward\n", "", 1))
    assert turn(w)["phase"] == "prepare_checking"
    listed = [
        cme.checks_lines(w.p("next", "claims_to_check_%s.jsonl" % p)) for p in ("questions", "case")
    ]
    assert [cid in [c["id"] for c in rows] for rows in listed] == [True, False]
    checker(w, {cid: "changed"})
    for _ in range(2):  # stopped on the key header, not on a claim nobody read
        assert turn(w)["phase"] == "prepare_finishing"
    write(w.p("next"), "sealed_case.md", sealed)
    result = turn(w)["next"]["result"]
    assert result["stashed"] is True and result["checks"]["cut"] == 1
    assert (
        result["checks"]["bank_claims"]["reread"]
        == result["checks"]["bank_claims"]["disputed"]
        == 1
    )
    files = unpacked(w)["files"]
    assert block_text(files[QUESTIONS], "Q1.1 teach") == "Widgets hum [qc1]."
    assert block_text(files[CASE], "case.2 teach") == "Oil the sprocket [%s]." % cid  # its only one


# ---- twice, and after a stop


def test_a_call_repeated_and_a_stop_in_between_change_nothing(tmp_path):
    """The first finishing mends the kits and then stops on a key header; mended, the same faults are
    settled already, and count once."""
    w = written(tmp_path, fact("qc3", "Oil comes first."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil always helps [qc1]. Oil comes first [qc3].")
    sealed = read(w.p("next"), "sealed_case.md")
    write(w.p("next"), "sealed_case.md", sealed.replace("setting: ward\n", "", 1))
    turn(w)
    checker(
        w,
        {"qc3": "overstated"},
        [finding("overstated", "Q1.1 teach", "Oil always helps [qc1].", "Oil helps [qc1].")],
    )
    for _ in range(2):
        assert turn(w)["phase"] == "prepare_finishing"
        assert block_text(read(w.p("next"), QUESTIONS), "Q1.1 teach") == (
            "Widgets hum [qc1]. Oil helps [qc1]."
        )
    write(w.p("next"), "sealed_case.md", sealed)
    o = turn(w)
    assert o["phase"] == "prepared"
    checks = o["next"]["result"]["checks"]
    assert (checks["narrowed"], checks["cut"], checks["findings"]) == (1, 1, {})
    assert settled(w) == 2
    assert '**Now:** the block now says "Oil helps."' in shown(w)


def test_what_was_mended_at_the_first_check_stands_when_the_round_goes_back_for_another_fault(
    tmp_path,
):
    """The second answer is the author's. He puts one sentence back as it was: found again, it is
    mended again. The record counts each sentence once, over both checks."""
    w = written(tmp_path, fact("qc3", "Oil comes first."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil always helps [qc1]. Oil comes first [qc3].")
    put(w, "Q1 decisive", "Widgets hum [qc1]. Widgets always rattle [qc1].")
    turn(w)
    faults = [
        finding("overstated", "Q1.1 teach", "Oil always helps [qc1].", "Oil helps [qc1]."),
        finding("unsupported", "Q1 decisive", "Widgets always rattle [qc1]."),
    ]
    checker(w, {"qc3": "changed"}, faults + [finding("second_answer", "Q1 model")])
    assert turn(w)["phase"] == "prepare_revising"
    assert cost(w)["sent_back"] == {"second_answer": 1} and cost(w)["settled"] == 3
    kit = read(w.p("next"), QUESTIONS)
    assert block_text(kit, "Q1.1 teach") == "Widgets hum [qc1]. Oil helps [qc1]."
    assert block_text(kit, "Q1 decisive") == "Widgets hum [qc1]."
    put(w, "Q1 decisive", "Widgets hum [qc1]. Widgets always rattle [qc1].")
    turn(w)
    checker(w, findings=[faults[1]])
    o = turn(w)
    assert o["phase"] == "prepared"
    files = unpacked(w)["files"]
    assert block_text(files[QUESTIONS], "Q1 decisive") == "Widgets hum [qc1]."
    assert block_text(files[QUESTIONS], "Q1.1 teach") == "Widgets hum [qc1]. Oil helps [qc1]."
    got = unpacked(w)["plan"]["prepared"]["cost"]
    assert got["settled"] == 3 and got["sent_back"] == {"second_answer": 1}
    assert files["evidence_questions.md"].count("### Mended: ") == 3


@pytest.mark.parametrize("again", ["Oil helps [qc1].", "Oil always helps [qc1]."])
def test_a_mended_sentence_found_again_is_shown_as_the_fault_it_is(tmp_path, again):
    """Narrowed at the first check, and at the second still beyond its claims, with none narrower; or put
    back by the author as it was. The block's only sentence, so it stays, and nobody is told that it is
    settled or that there is nothing to correct."""
    w = written(tmp_path)
    put(w, "Q1 decisive", "Oil always helps [qc1].")
    turn(w)
    one = finding("overstated", "Q1 decisive", "Oil always helps [qc1].", "Oil helps [qc1].")
    checker(w, findings=[one, finding("second_answer", "Q1 model")])
    turn(w)
    put(w, "Q1 decisive", again)
    mended(w.p("next"))
    turn(w)
    checker(w, findings=[finding("unsupported", "Q1 decisive", again)])
    result = turn(w)["next"]["result"]
    assert result["stashed"] is True and result["checks"]["findings"] == {"unsupported": 1}
    assert block_text(unpacked(w)["files"][QUESTIONS], "Q1 decisive") == again
    assert "**Status:** a sentence no cited claim holds\n**Blocks:** Q1 decisive" in shown(w)
    assert "### Mended: " not in shown(w) and settled(w) == 0


def test_a_sentence_the_author_wrote_anew_is_not_said_to_be_mended(tmp_path):
    w = written(tmp_path)
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil always helps [qc1].")
    turn(w)
    one = finding("overstated", "Q1.1 teach", "Oil always helps [qc1].", "Oil helps [qc1].")
    checker(w, findings=[one, finding("second_answer", "Q1 model")])
    turn(w)
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil helps old widgets [qc1].")
    turn(w)
    checker(w)
    assert turn(w)["phase"] == "prepared"
    assert "### Mended: " not in shown(w) and settled(w) == 0


LAB = "The D-dimer was 0.8 mg/L [qc3]."
LAB_TOO = LAB.replace("was", "always was")


@pytest.mark.parametrize(
    "body, was, now, goes",
    [
        (LAB + " Oil always helps [qc1].", "Oil always helps [qc1].", "Oil helps [qc1].", True),
        ("Widgets hum [qc1]. " + LAB_TOO, LAB_TOO, LAB, True),
        # a figure with its unit may be a dose: beside it, and of it, nothing goes
        (LAB + " Oil always helps [qc1].", "Oil always helps [qc1].", None, False),
        ("Widgets hum [qc1]. " + LAB_TOO, LAB_TOO, None, False),
    ],
)
@pytest.mark.parametrize("stop", [False, True])
def test_what_the_author_judged_stays_judged_when_the_engine_mends_beside_it(
    tmp_path, body, was, now, goes, stop
):
    """#924: he saw the lab value at his last check and left it alone. The engine then mends a sentence of the
    paragraph, or the one with the value, and quotes it in its evidence file: neither is a new finding,
    also when the step first stops on a key header."""
    w = written(tmp_path, fact("qc3", "The D-dimer was 0.8 mg/L."))
    decided(w)
    put(w, "Q1 decisive", body)
    assert len(last_check(w)["review"]) == 1
    sealed = read(w.p("next"), "sealed_case.md")
    turn(w)
    checker(w, findings=[finding("overstated", "Q1 decisive", was, now)])
    if stop:
        write(w.p("next"), "sealed_case.md", sealed.replace("setting: ward\n", "", 1))
        assert turn(w)["phase"] == "prepare_finishing"
        write(w.p("next"), "sealed_case.md", sealed)
    assert turn(w)["phase"] == "prepared"
    got = unpacked(w)["plan"]["prepared"]["cost"]
    assert got["sent_back"] == ({"key_header": 2} if stop else {}) and got["settled"] == goes
    assert got.get("accepted", 0) == 1
    left = block_text(unpacked(w)["files"][QUESTIONS], "Q1 decisive")
    assert left == (body.replace(was, now) if goes else body)


def test_a_lab_value_that_the_author_was_not_shown_goes_back_as_ever(tmp_path):
    """The engine's mending carries over what he judged, and nothing else."""
    w = written(tmp_path, fact("qc3", "The D-dimer was 0.8 mg/L."))
    decided(w)
    last_check(w)
    put(w, "Q1 decisive", LAB + " Oil always helps [qc1].")
    turn(w)
    one = finding("overstated", "Q1 decisive", "Oil always helps [qc1].", "Oil helps [qc1].")
    checker(w, findings=[one])
    assert turn(w)["phase"] == "prepare_revising" and cost(w)["sent_back"] == {"unit": 1}


# ---- what the examiner sees


def drafted_feedback(w, *blocks):
    """The questions answered and every element marked as missed: what `draft` prints, and for each of
    `blocks` what stands over it in the examiner's draft."""
    w.publish()
    w.forget_job()
    w.start("2026-11-28")
    w.run("answer", "--work", w.path, "--part", "questions", "--text", "Q1: tune it. Q2: B, sure")
    form = w.read_json("round.json")
    for it in form["items"]:
        for e in it.get("rubric") or []:
            e.update(mark="missed", note="not said", cause="knowledge:missing", asks="reasoning")
        it["mastery"], it["confidence"] = 2, "sure"
        if it["type"] == "mcq":
            it["correct"] = True
    w.write("round.json", form)
    out = w.run_json("draft", "--work", w.path, "--part", "questions")
    text = read(w.path, out["file"])
    assert all("<!-- block: %s -->" % b in text for b in blocks)
    return out, [
        text.split("<!-- block: %s -->" % b)[0].split("<!-- /block -->")[-1] for b in blocks
    ]


def told(result, words):
    """The warnings to the conversation that hold `words`."""
    return [x for x in result["warnings"] if words in x]


def test_the_examiner_is_told_of_every_change_and_to_read_the_block_again(tmp_path):
    """What was narrowed and what was taken out, with what its claims say, or their page: a line he acts on. None says
    that there is nothing to correct, or that a narrowed sentence is right: he holds it against its claims."""
    w = written(tmp_path, fact("qc3", "Oil comes first."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil always helps [qc1]. Oil comes first [qc3].")
    put(w, "Q1 decisive", "Widgets hum [qc1]. Widgets always rattle [qc1].")
    result = kept(
        w,
        {"qc3": "changed"},
        [
            finding("overstated", "Q1.1 teach", "Oil always helps [qc1].", "Oil helps [qc1]."),
            finding("unsupported", "Q1 decisive", "Widgets always rattle [qc1]."),
        ],
    )
    # the conversation is told how many, never which
    (said,) = told(result, "settled without the author")
    assert "1 teaching sentence(s) narrowed" in said and "2 teaching sentence(s) taken out" in said
    assert "widget" not in json.dumps(result).lower() and "Q1" not in said
    assert "nothing to do" not in said
    evidence = shown(w)
    out, over = drafted_feedback(w, "Q1.1 teach", "Q1 decisive", "Q1.2 teach")
    assert out["checks"] == 2  # both blocks are read again
    lines_ = [re.findall(r"<!-- check: (.*?) -->", x) for x in over]
    assert [len(x) for x in lines_] == [2, 1, 0]
    (narrowed, gone), (one,) = lines_[:2]
    assert narrowed.startswith("narrowed: a sentence that says more than its claims")
    assert '"Oil always helps [qc1]."' in narrowed and 'now says "Oil helps."' in narrowed
    assert 'its claims say: "%s"' % FACT in narrowed
    assert "read it against what its claims say, every figure and every limit" in narrowed
    assert "no more than that" not in narrowed
    assert gone.startswith("taken out: a sentence on a claim that its page gives otherwise")
    assert '"Oil comes first [qc3]."' in gone and "the page: the page says widgets" in gone
    assert "read what is left" in gone and "read what is left" in one
    assert "taken out: a sentence no cited claim holds" in one and "always rattle" in one
    for text in ("".join(over), evidence, json.dumps(result)):
        assert "nothing to correct" not in text and "mended:" not in text
    # sent on by mistake, the save says so
    assert cme.LEFTOVER_RE.search("<!-- check: %s -->" % one)


def test_the_examiner_is_asked_to_correct_the_only_sentence_that_nothing_mended(tmp_path):
    w = written(tmp_path, claim("qc3", statement="Oil comes first."))
    put(w, "Q1.1 teach", "Widgets never rattle [qc1].")
    put(w, "Q1 decisive", "Oil comes first [qc3].")
    one = finding(
        "unsupported", "Q1.1 teach", "Widgets never rattle [qc1].", "They rattle daily [qc1]."
    )
    result = kept(w, {"qc3": "changed"}, [one])
    (said,) = told(result, "shown to the examiner")
    assert said.startswith("2 finding(s)") and not told(result, "settled without the author")
    out, over = drafted_feedback(w, "Q1.1 teach", "Q1 decisive")
    assert out["checks"] == 2
    assert "<!-- check: a sentence no cited claim holds" in over[0] and "never rattle" in over[0]
    # the claim is told of by its sentence, not a second time by itself
    (line,) = re.findall(r"<!-- check: (.*?) -->", over[1])
    assert line.startswith("a sentence on a claim that its page gives otherwise")
    assert "once a month" in line
    for x in over:
        assert "left in, as it is all the block says: correct it" in x


def test_one_fault_has_one_line_above_its_block(tmp_path):
    """A claim that does not stand has a line of its own above each block that teaches it, which asks for a
    correction. Where the sentence on it was narrowed, that line would ask for what is done. It stays where
    another sentence on the claim has none: here one that the checker lets stand."""
    w = written(tmp_path, claim("qc3", statement="Oil always cools."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil always cools [qc3].")
    put(w, "Q1 decisive", "Oil always cools [qc3]. Oil cools a widget [qc3].")
    same = "Oil cools a widget [qc3]."
    kept(
        w,
        {"qc3": "overstated"},
        [
            finding("overstated", "Q1.1 teach", "Oil always cools [qc3].", "Oil cools [qc3]."),
            finding("overstated", "Q1 decisive", "Oil always cools [qc3].", "Oil cools [qc3]."),
            finding("overstated", "Q1 decisive", same, same),
        ],
    )
    (line,) = above(w, "Q1.1 teach")
    assert line.startswith("<!-- check: narrowed: ") and "the page: the page says" in line
    claims_, narrowed = above(w, "Q1 decisive")
    assert claims_.startswith("<!-- check: overstated (") and "narrowed: " in narrowed


# ---- the checker is told what the engine does


def test_the_checkers_brief_names_the_blocks_and_the_field_that_the_engine_reads():
    brief = read(os.path.join(SKILL, "references"), "item_check.md")
    said = brief.split("**`narrowed`:")[1].split("\n\n")[0]
    named = re.search(r"in a (.*?) block", said, re.S).group(1)
    assert set(re.findall(r"`(\w+)`", named)) == set(cme.TEACH_KINDS) - set(cme.RUBRIC_MARKS) - {
        "pearls"
    }
    example = json.loads(
        next(x for x in brief.splitlines() if x.startswith('{"kind": "overstated"'))
    )
    assert example["narrowed"] and cme.teaches(example["block"])


def test_the_brief_and_the_engine_agree_on_what_may_change():
    """Each change that the brief offers is let in where it says, and only there: nothing written by it is in vain."""
    brief = " ".join(read(os.path.join(SKILL, "references"), "item_check.md").split())
    said = brief.split("**`narrowed`:")[1].split("A finding of the first six kinds")[0]
    anywhere, on_facts = said.split("**in a sentence on facts**")
    offered = [  # (as the brief has it, a sentence, the narrower one)
        ("`is always given`", "Oil is always given", "Oil is given"),
        ("`Always give`", "Always give oil", "Give oil"),
        ("`clearly`", "Oil clearly helps", "Oil helps"),
        ("`the best drug` (`a drug`)", "Oil is the best drug", "Oil is a drug"),
        (
            "`in all patients with`",
            "Oil helps in all patients with rust",
            "Oil helps in patients with rust",
        ),
        ("`in every patient`", "Oil helps in every patient", "Oil helps"),
        (
            "`, which is the best studied course`",
            "Give oil, which is the best studied course",
            "Give oil",
        ),
        ("`always causes` (`can cause`)", "Oil always causes rust", "Oil can cause rust"),
        ("`is always` (`is usually`)", "Oil is always loud", "Oil is usually loud"),
        ("`never` (`rarely`)", "Oil never helps", "Oil rarely helps"),
    ]
    for n, (words, was, now) in enumerate(offered):
        assert words in (anywhere if n < 7 else on_facts)
        for kind in cme.CLAIM_KINDS:
            good = n < 7 or kind in cme.FACT_KINDS
            assert judged(was, now, claim("qc3", kind=kind, statement="Oil.")) == (
                None if good else "words"
            )
    kinds = re.search(r"no claim of it a (.*?)\)", on_facts).group(1)
    assert set(re.findall(r"\w+", kinds)) - {"or"} == set(cme.CLAIM_KINDS) - set(cme.FACT_KINDS)
    assert "**Nothing else goes out or in**" in said and "a figure" in said.lower()
