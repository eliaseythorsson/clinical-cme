# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Issue #926 (spec #920, part 2; ADR 0052): a round prepared claims first that goes back is mended, and
checked again, only where it is faulty. The author's brief names the items and their faults, and nothing printed
does; what he changes elsewhere is put back; the checker is given the items, claims and stems that are
another than what was checked, which the engine finds in the files. Each test plays the helpers by writing
their files, runs `turn --prepare`, and reads what is printed, written and published. Widgets throughout."""

import json
import os
import re

import pytest

import examples
from conftest import SKILL
from examples import cme
from test_claims_checks import checks, claim, jsonl, read, write
from test_guideline_tags import lines
from test_judged_style import in_question
from test_narrowed_sentence import (
    CASE,
    QUESTIONS,
    above,
    add_claims,
    block_text,
    checker,
    cost,
    fact,
    finding,
    put,
    shown,
    written,
)
from test_round_cost import unpacked
from test_turn import load_turn
from test_turn_prepare import roles, turn

TURN = load_turn()
BRIEFS = TURN.BRIEFS
FILES = ("sealed_questions.md", QUESTIONS, "sealed_case.md", CASE)
KEY = "Tune the widget by hand [qc1]."  # Q1's key prose


# ---- the helpers' side


def edit(w, name, old, new):
    text = read(w.p("next"), name)
    assert text.count(old) == 1, (name, old, text.count(old))
    write(w.p("next"), name, text.replace(old, new))


def key(w, kid, more):
    """The author writes a sentence more into an item's key."""
    name = "sealed_case.md" if kid == "case" else "sealed_questions.md"
    text, n = re.subn(
        r"(<!-- key: %s -->\n.*?<!-- /key -->\n)" % kid,
        lambda m: m.group(1) + more + "\n",
        read(w.p("next"), name),
        flags=re.S,
    )
    assert n == 1
    write(w.p("next"), name, text)


def sent_back(w, *findings, **verdicts):
    """The round up to the author's second start, for these faults: the call that sends it back."""
    assert turn(w)["phase"] == "prepare_checking"
    checker(w, verdicts, findings)
    o = turn(w)
    assert o["phase"] == "prepare_revising" and roles(o["next"]) == [("author", True, None)]
    return o


def brief_of(o):
    """The text of the brief a call's one helper is to read first."""
    (helper,) = o["next"]["helpers"]
    return read("", re.match(r"Follow (\S+\.md)", helper["brief"]).group(1))


def named(w):
    """The items the author is told to mend, as his own file says it."""
    said = re.search(r"\*\*To mend: (.*?)\.\*\*", read(w.p("next"), "send_back.md")).group(1)
    return said.split(", ")


def to_check(w, part="questions"):
    """The items the re-check is given of a part, by its file: none when it is given none."""
    path = w.p("next", "items_to_check_%s.md" % part)
    if not os.path.isfile(path):
        return []
    found = re.findall(r"^# (\S+(?:, \S+)*), in `", read(w.p("next"), os.path.basename(path)), re.M)
    return list(dict.fromkeys(kid for some in found for kid in some.split(", ")))


def listed(w, part="questions"):
    rows = cme.checks_lines(w.p("next", "claims_to_check_%s.jsonl" % part))
    return [c["id"] for c in rows]


def finished(w, findings=(), **verdicts):
    """The re-check's checker does his work, and the round is ready: what is printed."""
    checker(w, verdicts, findings)
    o = turn(w)
    assert o["phase"] == "prepared" and o["next"]["result"]["stashed"] is True
    return o


def second(item="Q1"):
    """A second right answer: always the author's."""
    return finding("second_answer", "%s model" % item, item=item)


# ---- the send-back names the items to the author, and nothing of them to the conversation


@pytest.mark.parametrize("item", ["Q1", "Q2"])
def test_the_authors_brief_names_the_item_and_its_fault(tmp_path, item):
    w = written(tmp_path)
    brief = brief_of(sent_back(w, second(item)))
    assert named(w) == [item]
    assert "**To mend: %s.**" % item in brief and "`%s model`" % item in brief
    assert "made up: what the claim holds" in brief  # the checker's note


def test_what_is_printed_is_the_same_whichever_question_came_back(tmp_path):
    """Neither the call that sends it back nor the one that starts the re-check gives the item away."""
    said = []
    for item in ("Q1", "Q2"):
        (tmp_path / item).mkdir()
        w = written(tmp_path / item)
        back = sent_back(w, second(item))
        key(w, item, "It is so.")
        again = turn(w)
        assert roles(again["next"]) == [("checker", True, None)] and to_check(w) == [item]
        text = json.dumps([back, again]).replace(str(tmp_path / item), "")
        said.append(re.sub(r"(author|checker):\w+", r"\1", text))  # an id is made from the paths
    assert said[0] == said[1]


def test_a_fault_shows_in_nothing_printed(tmp_path):
    w = written(tmp_path)
    one = finding("overstated", "Q1 model", KEY, item="Q1")
    o = sent_back(w, one)
    key(w, "Q1", "It is so.")
    for out in (o, turn(w)):
        text = json.dumps(out)
        assert "widget" not in text.lower() and not re.search(r"\bQ\d", text) and "qc1" not in text
    assert KEY in brief_of(o)


def test_a_claim_at_fault_names_every_item_that_rests_on_it_in_both_parts(tmp_path):
    """Its correction changes what each of them may say, so each is the author's to follow up."""
    w = written(tmp_path, claim("qc3", kind="dose", statement="Oil comes first, 5 mL."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first, 5 mL [qc3].")
    put(w, "case differential", "Widgets hum [cc1]. Oil comes first, 5 mL [qc3].")
    brief = brief_of(sent_back(w, qc3="changed"))
    assert named(w) == ["Q1", "case"]
    assert "Claim qc3: its page gives it otherwise" in brief
    assert "widgets are tuned once a month" in brief  # what the page says, as the checker read it
    assert "Cited in: Q1.1 teach, case differential" in brief
    assert brief.count("Claim qc3") == 1 and "settled without you" not in brief  # it is his


def test_a_claim_at_fault_names_what_rests_on_the_claim_it_shares_a_fact_with(tmp_path):
    two = [claim(c, statement="Oil comes first.", fact="oil") for c in ("qc3", "qc4")]
    w = written(tmp_path, *two)
    edit(w, "sealed_questions.md", KEY, KEY + " Oil it first [qc3].")
    put(w, "Q2 distractors", "Widgets hum [qc1]. Oil comes first [qc4].")
    sent_back(w, qc4="changed")
    assert named(w) == ["Q1", "Q2"]


@pytest.mark.parametrize(
    "plant, item",
    [
        (lambda w: in_question(w, 2, "The QXZ was high."), "Q2"),
        (lambda w: in_question(w, 1, "It began 6 hours ago, on day 3 of the stay."), "Q1"),
        (lambda w: in_question(w, 2, "It began 6 hours ago, on day 3 of the stay."), "Q2"),
        (lambda w: put(w, "Q2 distractors", "The D-dimer was 0.8 mg/L [qc1]."), "Q2"),
    ],
)
def test_a_finding_of_the_lint_names_the_item_it_stands_in(tmp_path, plant, item):
    w = written(tmp_path)
    plant(w)
    brief = brief_of(sent_back(w))
    assert named(w) == [item] and "## Rule " in brief


@pytest.mark.parametrize("cited", [False, True])
def test_a_guideline_no_longer_in_force_names_the_items_written_on_it(tmp_path, cited):
    """The case's sub-topic cites it. Q2 rests on a claim of it, and Q1 on the other source of that fact."""
    w = written(tmp_path)
    tag = w.read_json("next", "plan.json")["tag_checks"]["items"][0]
    if cited:
        source = {"title": tag, "body": "Widget society", "year": 2025}
        add_claims(w, claim("qc3", statement="Oil comes first.", source=source, fact="oil"))
        add_claims(w, claim("qc4", statement="Oil comes first.", fact="oil"))
        edit(w, "sealed_questions.md", KEY, KEY + " Oil it first [qc4].")
        put(w, "Q2 distractors", "Widgets hum [qc1]. Oil comes first [qc3].")
    moved_on(w, tag)
    brief = brief_of(sent_back(w))
    assert "%s: superseded by %s NEW" % (tag, tag) in brief and "# Rule 2." in brief
    assert named(w) == (["Q1", "Q2", "case"] if cited else ["case"])


def test_a_guideline_whose_item_cannot_be_told_names_them_all(tmp_path):
    """The case is written on another topic than the plan's; that question 2 cites a claim of it says too little."""
    w = written(tmp_path)
    tag = w.read_json("next", "plan.json")["tag_checks"]["items"][0]
    source = {"title": tag, "body": "Widget society", "year": 2025}
    add_claims(w, claim("qc3", statement="Oil comes first.", source=source))
    put(w, "Q2 distractors", "Widgets hum [qc1]. Oil comes first [qc3].")
    edit(w, "sealed_case.md", "type: case\ntopic: CARD-01\n", "type: case\ntopic: CARD-02\n")
    q1 = "type: focused\ntopic: CARD-01\n"
    edit(w, "sealed_questions.md", q1, q1 + "subtopic: CARD-01a\n")
    moved_on(w, tag)
    sent_back(w)
    assert named(w) == ["Q1", "Q2", "case"]


def moved_on(w, tag):
    """The tag checker finds that the guideline `tag` has a successor."""
    name = next(n for n in os.listdir(w.p("next")) if n.startswith("tag_results_"))
    rest = [x for x in read(w.p("next"), name).splitlines() if "Tag: %s |" % tag not in x]
    moved = lines([tag], "superseded", tag + " NEW")
    write(w.p("next"), name, "\n".join(rest) + "\n" + moved)


def test_a_claim_id_the_learner_would_see_names_the_question_it_is_in(tmp_path):
    w = written(tmp_path)
    in_question(w, 2, "See qc1.")
    sent_back(w)
    assert named(w) == ["Q2"]


@pytest.mark.parametrize("block", ["case concept", "concept"])
def test_a_fault_of_the_explanation_sends_back_the_explanation_alone(tmp_path, block):
    """It is an item of its own (#930), whatever its checker calls it: no other is mended or read again, what the
    author changes in one is put back, and his brief holds the explanation's rule."""
    w = written(tmp_path)
    folder = w.p("next")
    said = examples.concept_sentence(3, 2)
    fault = {"kind": "repeated_concept", "item": "case", "block": block, "note": "made up"}
    checks(folder, findings={"concept": [fault]})
    assert turn(w)["phase"] == "prepare_revising"
    assert cme.sent_back(folder)["items"] == ["concept"]
    assert named(w) == ["the Under the hood explanation (`sealed_concept.md`)"]
    assert "the explanation is on a concept" in read(folder, "send_back.md").lower()
    brief = read(folder, "brief_author_mend.md")
    assert "# Rule 17" in brief
    was = read(folder, CASE)
    write(folder, CASE, was.replace("[cc1]", "[cc1, hc1]", 1))
    edit(w, "sealed_concept.md", said, said.replace("evenly", "on evenly"))
    turn(w)
    assert read(folder, CASE) == was and to_check(w, "case") == [] and to_check(w) == []
    assert cme.checks_missing(folder, "sealed_concept.md", True) == ["item"]


def test_a_fault_of_an_item_leaves_the_explanation_as_it_was_read(tmp_path):
    w = written(tmp_path)
    folder = w.p("next")
    sent_back(w, {"kind": "missing_fact", "item": "Q1", "block": "Q1 model", "note": "made up"})
    assert named(w) == ["Q1"] and "# Rule 17" not in read(folder, "brief_author_mend.md")
    was = read(folder, "sealed_concept.md")
    said = examples.concept_sentence(3, 2)
    edit(w, "sealed_concept.md", said, said.replace("evenly", "on evenly"))
    key(w, "Q1", "It is so.")
    turn(w)
    assert read(folder, "sealed_concept.md") == was
    assert cme.checks_missing(folder, "sealed_concept.md", True) == []


def test_a_fault_nobody_can_place_names_every_item_of_its_part(tmp_path):
    w = written(tmp_path)
    nowhere = {"kind": "missing_fact", "item": "the last one", "note": "made up"}
    sent_back(w, nowhere)
    assert named(w) == ["Q1", "Q2"]
    key(w, "Q2", "It is so.")
    turn(w)
    assert to_check(w) == ["Q1", "Q2"]  # and it is settled only when all of them are read again


# ---- the brief


def test_the_brief_holds_the_rules_its_faults_call_for_and_says_what_it_leaves_out(tmp_path):
    w = written(tmp_path)
    brief = brief_of(sent_back(w, second("Q1")))
    assert len(brief) < 25000
    assert "make the key accept it" in brief and "**The rubric block.**" in brief
    for rule in ("## Rule 4. Pitch", "## Rule 5. Abb", "## Rule 7. Crux", "# Rule 13. Cards"):
        assert rule not in brief
    flat = " ".join(brief.split())
    assert "Mend those items and nothing else." in flat and "Left out of that brief" in flat
    assert "read `case_design.md` first" in flat  # before a stem is written anew


RULE_OF = {  # a fault, and a line of the rule that bears on it
    "not_clinical": "## Rule 4. Pitch",
    "undefined_term": "### 6.3 Text for the learner speaks plainly",
}


@pytest.mark.parametrize("kind", RULE_OF)
def test_a_rule_comes_with_the_fault_it_bears_on(tmp_path, kind):
    w = written(tmp_path)
    assert RULE_OF[kind] in brief_of(sent_back(w, finding(kind, "Q1 model")))
    (tmp_path / "other").mkdir()
    w = written(tmp_path / "other")
    assert RULE_OF[kind] not in brief_of(sent_back(w, second()))


def test_no_rule_is_reworded_for_the_brief(tmp_path):
    """Each reference stands in it as it is written, but for marked parts left out whole."""
    w = written(tmp_path)
    brief = brief_of(sent_back(w, second(), finding("not_clinical", "Q2 model", item="Q2")))
    folder = os.path.join(SKILL, "references")
    flat = lambda text: re.sub(r"\s+", "", BRIEFS.PROVENANCE.sub("", text))  # noqa: E731 (a local helper)
    parts = re.split(r"^<!-- ([a-z_]+\.md) -->$", brief, flags=re.M)[1:]
    assert len(parts) // 2 >= 6
    for name, part in zip(parts[::2], parts[1::2]):
        left = flat(part)
        text = BRIEFS.OWN_FOLDER.sub(folder, read(folder, name))
        for n, piece in enumerate(re.split(r"<!--if [^>]*-->|<!--end-->", text)):
            if left.startswith(flat(piece)):
                left = left[len(flat(piece)) :]
            else:
                assert n % 2, (name, piece[:80])  # only a marked part may be left out
        assert left == "", (name, left[:80])


@pytest.mark.parametrize("lost", ["send_back.json", "send_back.md", "plan.json"])
def test_without_the_short_brief_the_author_has_all_of_it_as_before(tmp_path, lost):
    w = written(tmp_path)
    sent_back(w, second())
    folder = w.p("next")
    text = read(folder, lost)
    os.remove(os.path.join(folder, lost))
    brief = helper_brief(folder)
    if lost == "plan.json":  # no plan to cut a brief by: the references themselves
        assert brief.startswith(
            "Follow %s. " % os.path.join(SKILL, "references", "author_claims.md")
        )
    else:
        whole = read("", re.match(r"Follow (\S+\.md)", brief).group(1))
        assert "## Rule 7. Crux" in whole and "# The feedback: what it says" in whole
    write(folder, lost, text)
    assert "brief_author_mend.md" in helper_brief(folder)


def helper_brief(folder):
    return TURN.author(folder, "revise", None, True, brief="author_claims.md")["brief"]


# ---- an item that is not named is as it was


CARD = """<!-- card: %s -->
fact: widget/tuning/%s
guideline: none
cloze: Widgets are oiled {{c1::by hand}}.
context: The recommendation.
tags: CARD-0%s
source: Widget handbook
date: 2025
claims: %s
<!-- /card -->
"""


def add_card(w, item, fact, claims="qc1"):
    text = read(w.p("next"), QUESTIONS)
    head = "" if "## Cards\n" in text else "## Cards\n\n"
    card = CARD % (item, fact, item[1:], claims)
    edit(w, QUESTIONS, "## Listening", head + card + "\n## Listening")


def drop(w, name, rx):
    text, n = re.subn(rx, "", read(w.p("next"), name), flags=re.S)
    assert n == 1
    write(w.p("next"), name, text)


ELSEWHERE = {  # what the author does to Q2, or to the case, when Q1 alone came back
    "its key": lambda w: key(w, "Q2", "Tune it twice."),
    "its stem": lambda w: in_question(w, 2, "It is cold."),
    "a block": lambda w: put(w, "Q2 distractors", "Widgets seldom hum [qc1]."),
    "a block added": lambda w: put(w, "Q2 pearls", "Widgets hum [qc1]."),
    "a block taken out": lambda w: drop(
        w, QUESTIONS, r"<!-- block: Q2 distractors -->.*?<!-- /block -->\n"
    ),
    "a card": lambda w: edit(w, QUESTIONS, "fact: widget/tuning/two", "fact: widget/tuning/three"),
    "a card added": lambda w: add_card(w, "Q2", "four"),
    "a card taken out": lambda w: drop(w, QUESTIONS, r"<!-- card: Q2 -->.*?<!-- /card -->\n"),
    "its episodes": lambda w: edit(w, QUESTIONS, "Q2 | points:", "Q2 | points: widgets;"),
    "its section": lambda w: edit(w, QUESTIONS, "## Q2\n", "## Q2\nA note.\n"),
    "the case's key": lambda w: key(w, "case", "Tune it twice."),
    "the case's results": lambda w: edit(w, "sealed_case.md", "sodium 140", "sodium 120"),
    "the case's table": lambda w: put(w, "case differential", "Widgets seldom hum [cc1]."),
}


@pytest.mark.parametrize("where", ELSEWHERE)
def test_an_item_that_did_not_come_back_is_as_it_was_after_the_revision(tmp_path, where):
    w = written(tmp_path)
    add_card(w, "Q1", "one")
    add_card(w, "Q2", "two")
    sent_back(w, second("Q1"))
    before = {n: read(w.p("next"), n) for n in FILES}
    key(w, "Q1", "Oil will do too.")
    ELSEWHERE[where](w)
    assert {n: read(w.p("next"), n) for n in FILES} != before
    turn(w)
    assert to_check(w) == ["Q1"] and to_check(w, "case") == []  # nothing else has changed
    o = finished(w)
    files = unpacked(w)["files"]
    added = "Oil will do too.\n"
    blank = re.compile(r"\n\s*\n")
    for n in FILES:
        assert blank.sub("\n", files[n].replace(added, "")) == blank.sub("\n", before[n])
    assert added in files["sealed_questions.md"]  # what was his to mend stands
    (said,) = [x for x in o["next"]["result"]["warnings"] if "put back" in x]
    assert said.startswith("1 item(s), claim(s)") and "Q2" not in said


def test_a_card_moved_to_the_item_that_came_back_is_the_others_again(tmp_path):
    w = written(tmp_path)
    add_card(w, "Q2", "two")
    sent_back(w, second("Q1"))
    edit(w, QUESTIONS, "<!-- card: Q2 -->", "<!-- card: Q1 -->")
    turn(w)
    kit = read(w.p("next"), QUESTIONS)
    assert kit.count("fact: widget/tuning/two") == 2 and "<!-- card: Q2 -->" in kit
    assert to_check(w) == ["Q1"]  # the lint then stops on the fact given twice


def test_a_line_that_names_a_question_is_no_line_on_a_claim(tmp_path):
    """A reading pointer that says whose it is leaves the file cut by item."""
    w = written(tmp_path)
    edit(w, QUESTIONS, "## Listening", "## Reading\nThe handbook, section 9 [Q2].\n\n## Listening")
    sent_back(w, second("Q1"))
    key(w, "Q1", "Oil will do too.")
    turn(w)
    assert to_check(w) == ["Q1"]


def test_nothing_is_put_back_in_the_item_that_came_back(tmp_path):
    w = written(tmp_path)
    add_card(w, "Q1", "one")
    add_card(w, "Q2", "two")
    sent_back(w, second("Q2"))
    for where in ("its key", "its stem", "a block", "a card", "a card added", "its episodes"):
        ELSEWHERE[where](w)
    mine = {n: read(w.p("next"), n) for n in FILES}
    turn(w)
    assert {n: read(w.p("next"), n) for n in FILES} == mine and to_check(w) == ["Q2"]
    o = finished(w)
    assert not [x for x in o["next"]["result"].get("warnings") or [] if "put back" in x]


def test_a_claim_that_a_sound_item_rests_on_too_is_not_changed_for_the_faulty_one(tmp_path):
    """Q1 and Q2 both rest on qc1, which is right. The author mends Q1 by saying qc1 otherwise: Q2 would then rest
    on a claim nobody read it against."""
    w = written(tmp_path)
    brief = brief_of(sent_back(w, finding("overstated", "Q1 model", KEY)))
    assert named(w) == ["Q1"]
    assert "## Claims that other items rest on too\n\nqc1. Leave their lines" in brief
    mine = dict(fact("qc1"), statement="Widgets are tuned by night.")
    new = claim("qc3", statement="Widgets are tuned by night.")
    write(w.p("next"), "claims_questions.jsonl", jsonl([mine, fact("qc2"), new]))
    edit(w, "sealed_questions.md", KEY, "Tune the widget by night [qc3].")
    turn(w)
    rows = cme.checks_lines(w.p("next", "claims_questions.jsonl"))
    assert rows == [fact("qc1"), fact("qc2"), new]  # his new claim stays, and is what is read
    assert listed(w) == ["qc3"] and to_check(w) == ["Q1"]
    o = finished(w)
    assert "1 item(s), claim(s) or file(s) were changed" in " ".join(
        o["next"]["result"]["warnings"]
    )


def test_a_shared_claim_taken_out_of_the_file_comes_back(tmp_path):
    w = written(tmp_path)
    sent_back(w, second("Q1"))
    write(w.p("next"), "claims_questions.jsonl", jsonl([fact("qc2")]))
    key(w, "Q1", "Oil will do too.")
    turn(w)
    rows = cme.checks_lines(w.p("next", "claims_questions.jsonl"))
    assert sorted(c["id"] for c in rows) == ["qc1", "qc2"] and listed(w) == []


def test_a_claim_that_shares_its_fact_with_a_sound_items_is_not_changed_either(tmp_path):
    """Q2 cites one of two sources of a fact, Q1 the other. Q2 rests on both, so the other stays too."""
    two = [claim(c, statement="Oil comes first.", fact="oil") for c in ("qc3", "qc4")]
    w = written(tmp_path, *two)
    put(w, "Q2 distractors", "Widgets hum [qc1]. Oil comes first [qc3].")
    edit(w, "sealed_questions.md", KEY, KEY + " Oil it first [qc4].")
    brief = brief_of(sent_back(w, second("Q1")))
    assert named(w) == ["Q1"] and "qc1, qc3, qc4. Leave their lines" in brief
    mine = claim("qc4", statement="Oil comes last.", fact="oil")
    rows = [fact("qc1"), fact("qc2"), two[0]]
    write(w.p("next"), "claims_questions.jsonl", jsonl(rows + [mine]))
    key(w, "Q1", "Oil will do too.")
    turn(w)
    assert cme.checks_lines(w.p("next", "claims_questions.jsonl")) == rows + [two[1]]
    assert listed(w) == [] and to_check(w) == ["Q1"]


# ---- a wrong claim that only teaching or a card cites is settled without the author, and he may correct it

WRONG = "Oil comes first."
RIGHT = "Oil comes last."


def settled(tmp_path, *others, kind="mechanism"):
    """Q1 is to be mended for a second answer. It taught what qc3 says, which its page gives otherwise, and the
    engine took that out, or left it in where the claim is advice; `others`: what else of the round cites qc3,
    each put there by a function."""
    w = written(tmp_path, claim("qc3", statement=WRONG, kind=kind))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first [qc3].")
    for other in others:
        other(w)
    brief = brief_of(sent_back(w, second("Q1"), qc3="changed"))
    assert named(w) == ["Q1"]
    gone = block_text(read(w.p("next"), QUESTIONS), "Q1.1 teach") == "Widgets hum [qc1]."
    assert gone is (kind == "mechanism")
    assert ("Narrowed or taken out in: Q1.1 teach." in brief) is gone
    return w, brief


def corrected(w, kind="mechanism"):
    """The author corrects qc3 from its page, teaches it again, and keys Q1 on it."""
    rows = [fact("qc1"), fact("qc2"), claim("qc3", statement=RIGHT, kind=kind)]
    write(w.p("next"), "claims_questions.jsonl", jsonl(rows))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes last [qc3].")
    edit(w, "sealed_questions.md", KEY, KEY + " Oil it last [qc3].")


CITES_IT_TOO = {
    "nobody": (),
    "another item's card": (lambda w: add_card(w, "Q2", "two", claims="qc3"),),
    "a limit left in another item": (
        lambda w: put(w, "Q2 teach", "Widgets hum [qc1]. Never oil first in frost [qc3]."),
    ),
    "the case's table": (
        lambda w: put(w, "case differential", "Widgets hum [cc1]. Never oil first in frost [qc3]."),
    ),
}


@pytest.mark.parametrize(
    "who, kind", [(who, "mechanism") for who in CITES_IT_TOO] + [("nobody", "recommendation")]
)
def test_a_wrong_claim_the_author_corrects_is_read_again_and_not_put_back(tmp_path, who, kind):
    w, brief = settled(tmp_path, *CITES_IT_TOO[who], kind=kind)
    assert "Claim qc3: its page gives it otherwise" in brief and WRONG in brief
    assert "widgets are tuned once a month" in brief  # what its page says, to correct it by
    assert "open its page again and correct" in " ".join(brief.split())
    shared = re.search(r"^(.*)\. Leave their lines", brief, re.M)
    assert shared and "qc3" not in shared.group(1)
    corrected(w, kind)
    turn(w)
    assert listed(w) == ["qc3"]  # his line stands, and is what is read
    (row,) = cme.checks_lines(w.p("next", "claims_to_check_questions.jsonl"))
    assert row["statement"] == RIGHT
    # whoever rests on it is checked against what it now says, its words the same
    questions = ["Q1", "Q2"] if "another" in who else ["Q1"]
    assert to_check(w) == questions
    assert to_check(w, "case") == (["case"] if "case" in who else [])
    o = finished(w)
    files = unpacked(w)["files"]
    assert "Oil comes last [qc3]." in block_text(files[QUESTIONS], "Q1.1 teach")
    assert o["next"]["result"]["checks"]["keys_not_signed"] == 0
    assert not [x for x in o["next"]["result"].get("warnings") or [] if "put back" in x]


@pytest.mark.parametrize("kind", ["mechanism", "recommendation"])
def test_a_wrong_claim_left_as_it_is_stays_settled(tmp_path, kind):
    """Taken out for good; or, as advice, still in the block with the examiner told of it."""
    w, _ = settled(tmp_path, kind=kind)
    key(w, "Q1", "Oil will do too.")
    turn(w)
    assert listed(w) == [] and to_check(w) == ["Q1"]
    finished(w)
    body = block_text(unpacked(w)["files"][QUESTIONS], "Q1.1 teach")
    assert (WRONG.rstrip(".") in body) is (kind == "recommendation")
    (line,) = above(w, "Q1.1 teach")
    assert ("left in" in line) is (kind == "recommendation") and "widgets are tuned once" in line


def test_a_wrong_claim_of_an_item_that_did_not_come_back_is_not_named_to_the_author(tmp_path):
    w = written(tmp_path, claim("qc3", statement=WRONG))
    put(w, "Q2 teach", "Widgets hum [qc1]. Oil comes first [qc3].")
    brief = brief_of(sent_back(w, second("Q1"), qc3="changed"))
    assert named(w) == ["Q1"] and "qc3" not in brief.split("<!-- author_revise.md -->")[0]


def test_a_line_of_the_authors_under_an_id_of_the_bank_is_still_taken_out(tmp_path):
    """A bank claim found wrong is no line of his to correct: another claim under its id is none of the bank's."""
    w = written(tmp_path)
    held = dict(claim("b1", statement=WRONG), standing="corroborated", reread=True)
    held["uses"] = held["if_confirmed"] = {"key": True, "teach": True, "card": True, "why": []}
    plan = w.read_json("next", "claims_plan.json")
    plan.setdefault("items", []).append({"item": 2, "slot": "mcq", "claims": [held]})
    write(w.p("next"), "claims_plan.json", json.dumps(plan))
    allow(w, "claims_plan.json")
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first [b1].")
    put(w, "Q2 teach", "Widgets hum [qc1]. Never oil first in frost [b1].")
    brief = brief_of(sent_back(w, second("Q1"), b1="changed"))
    assert "Claim b1: its page gives it otherwise" in brief
    mine = claim("b1", statement=RIGHT)
    write(w.p("next"), "claims_questions.jsonl", jsonl([fact("qc1"), fact("qc2"), mine]))
    key(w, "Q1", "Oil will do too.")
    turn(w)
    rows = cme.checks_lines(w.p("next", "claims_questions.jsonl"))
    assert rows == [fact("qc1"), fact("qc2")]


def allow(w, name):
    """The engine's note of the file that a test wrote itself is taken off."""
    info = w.read_json("work.json")
    info.get(cme.ENGINE_FILES, {}).pop(name, None)
    w.write("work.json", json.dumps(info))


# ---- what is nobody's stays too


NOBODYS = {
    "a reading pointer": ("The handbook, section 9.", "The leaflet, page 1."),
    "the podcasts": ("Sources | trusted: none", "Sources | trusted: A Show"),
}


@pytest.mark.parametrize("what", NOBODYS)
@pytest.mark.parametrize("stopped", [False, True])
def test_a_line_that_is_no_items_is_as_it_was(tmp_path, what, stopped):
    """No item check reads it, so the author's change to it would reach the learner unread; also after the lint."""
    w = written(tmp_path)
    edit(w, QUESTIONS, "## Listening", "## Reading\nThe handbook, section 9.\n\n## Listening")
    sent_back(w, second("Q1"))
    key(w, "Q1", "Oil will do too.")
    if stopped:
        put(w, "Q1 model", "Tune it 3 times a day.")
        turn(w)
        checker(w)
        assert "Parts: headers" in turn(w)["next"]["helpers"][0]["brief"]
        put(w, "Q1 model", "Tune it 3 times a day [qc1].")
    edit(w, QUESTIONS, *NOBODYS[what])
    turn(w)
    old, new = NOBODYS[what]
    kit = read(w.p("next"), QUESTIONS)
    assert kit.count(old) == 1 and new not in kit and to_check(w) == ["Q1"]
    said = finished(w)["next"]["result"]["warnings"]
    assert any("put back" in x for x in said)


def test_a_section_taken_out_comes_back_and_a_line_added_to_one_goes(tmp_path):
    w = written(tmp_path)
    edit(w, QUESTIONS, "## Listening", "## Reading\nThe handbook, section 9.\n\n## Listening")
    sent_back(w, second("Q1"))
    drop(w, QUESTIONS, r"## Reading\nThe handbook, section 9\.\n\n")
    edit(w, "sealed_questions.md", "<!-- /present -->", "<!-- /present -->\nA word more.")
    turn(w)
    kit = read(w.p("next"), QUESTIONS)
    assert kit.index("## Reading\nThe handbook, section 9.") < kit.index("## Listening")
    assert "A word more." not in read(w.p("next"), "sealed_questions.md")


def test_the_first_card_and_the_first_figure_of_an_item_bring_their_headings(tmp_path):
    """A heading says nothing, and `none:` only that there was no figure: the author's stand."""
    w = written(tmp_path)
    sent_back(w, second("Q1"))
    add_card(w, "Q1", "one")
    text, n = re.subn(
        r"## Figures\nnone: [^\n]*\n",
        "## Figures\nQ1 decisive | must show: a loose widget\n",
        read(w.p("next"), QUESTIONS),
    )
    assert n == 1
    write(w.p("next"), QUESTIONS, text)
    o = turn(w)
    assert read(w.p("next"), QUESTIONS) == text and to_check(w) == ["Q1"]
    assert roles(o["next"]) == [("checker", True, None)]


# ---- the re-check covers what changed, as the files have it


def test_only_the_item_that_changed_is_given_whole_and_no_other(tmp_path):
    w = written(tmp_path)
    sent_back(w, second("Q1"), finding("missing_fact", "case model"))
    key(w, "Q1", "Oil will do too.")
    o = turn(w)
    (helper,) = o["next"]["helpers"]
    assert "Part questions: item (folder %s; the items: " % w.p("next") in helper["brief"]
    assert "Part case" not in helper["brief"]  # named, and as it was: nothing of it to check
    assert "solve " not in helper["brief"] and "claims /" not in helper["brief"]
    given = read(w.p("next"), "items_to_check_questions.md")
    assert "Oil will do too." in given and "<!-- block: Q1 model -->" in given
    assert "Example stem 1" in given and "Q2" not in given
    flat = " ".join(brief_of(o).split())
    assert "Check those and no other" in flat and "Solve, blind" not in flat


def test_an_item_whose_claim_was_corrected_is_checked_again_though_its_words_are_the_same(tmp_path):
    """A claim at fault that Q1 teaches and the case too. The author corrects the claim and Q1, and says nothing
    of the case: its sentence now says what its claim does not."""
    w = written(tmp_path, claim("qc3", kind="dose", statement="Oil comes first, 5 mL."))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first, 5 mL [qc3].")
    put(w, "case differential", "Widgets hum [cc1]. Oil comes first, 5 mL [qc3].")
    sent_back(w, qc3="changed")
    right = claim("qc3", kind="dose", statement="Oil comes first, 9 mL.")
    write(w.p("next"), "claims_questions.jsonl", jsonl([fact("qc1"), fact("qc2"), right]))
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil comes first, 9 mL [qc3].")
    turn(w)
    assert listed(w) == ["qc3"] and to_check(w) == ["Q1"] and to_check(w, "case") == ["case"]
    left = finding("unsupported", "case differential", "Oil comes first, 5 mL [qc3].", item="case")
    finished(w, findings=[left])
    # a dose is never taken out (#925): it stays for the examiner, who is told that no claim of it gives 5 mL
    assert "5 mL" in block_text(unpacked(w)["files"][CASE], "case differential")
    (line,) = above(w, "case differential")
    assert "left in" in line and 'nothing of "5 mL"' in line and "9 mL" in line


def test_a_sentence_on_a_claim_that_changed_under_a_sound_item_never_goes_unread(tmp_path):
    """The same, where nothing tells the engine whose the claim is: the record of the send-back is gone, so
    nothing is put back. What changed is then read again, whatever the author says he did."""
    w = written(tmp_path)
    sent_back(w, finding("overstated", "Q1 model", KEY))
    os.remove(w.p("next", "send_back.json"))
    mine = dict(fact("qc1"), statement="Widgets are tuned by night.")
    write(w.p("next"), "claims_questions.jsonl", jsonl([mine, fact("qc2")]))
    turn(w)
    assert listed(w) == ["qc1"] and to_check(w) == ["Q1", "Q2"]


def test_only_the_stem_that_changed_is_solved_again(tmp_path):
    w = written(tmp_path)
    sent_back(w, second("Q1"), second("Q2"))
    in_question(w, 2, "It is cold.")
    key(w, "Q1", "Oil will do too.")
    o = turn(w)
    (helper,) = o["next"]["helpers"]
    assert "Part questions: solve %s" % w.p("next", "stems_questions.md") in helper["brief"]
    assert to_check(w) == ["Q1", "Q2"]
    stems = read(w.p("next"), "stems_questions.md")
    assert "It is cold." in stems and "Example stem 2" in stems and "Example stem 1" not in stems
    # what the solver said of the other question is kept for the item check
    kept = cme.checks_lines(w.p("next", "solver_questions.first.jsonl"))
    assert [x["item"] for x in kept] == ["Q1"]
    finished(w)


def test_the_case_solved_again_leaves_the_questions_solved(tmp_path):
    w = written(tmp_path)
    sent_back(w, second("case"))
    edit(w, "sealed_case.md", "An example patient presents.", "A cold patient presents.")
    (helper,) = turn(w)["next"]["helpers"]
    assert "Part case: solve " in helper["brief"] and "Part questions" not in helper["brief"]
    assert "A cold patient" in read(w.p("next"), "stems_case.md")


def test_what_was_found_in_an_item_that_is_as_it_was_still_stands(tmp_path):
    """Named, and left alone by the author: nobody reads it again, and the examiner is told."""
    w = written(tmp_path)
    sent_back(w, second("Q1"), finding("missing_fact", "Q2 model", item="Q2"))
    key(w, "Q1", "Oil will do too.")
    turn(w)
    assert to_check(w) == ["Q1"]
    o = finished(w)
    assert o["next"]["result"]["checks"]["findings"] == {"missing_fact": 1}
    (line,) = above(w, "Q2 model")
    assert "a fact the author logged as missing" in line and above(w, "Q1 model") == []


def test_a_card_beyond_its_claims_stays_held_back_when_another_item_is_checked_again(tmp_path):
    w = written(tmp_path)
    add_card(w, "Q2", "two")
    beyond = finding(
        "overstated", "card widget/tuning/two", "Widgets are oiled by hand.", item="Q2"
    )
    sent_back(w, second("Q1"), beyond)
    assert named(w) == ["Q1"]  # a card is held back, never the author's
    key(w, "Q1", "Oil will do too.")
    turn(w)
    finished(w)
    assert "- widget/tuning/two | dropped | the item check found it beyond its claims" in shown(w)


def test_a_revision_that_changed_nothing_starts_no_checker(tmp_path):
    w = written(tmp_path)
    sent_back(w, second("Q1"))
    o = turn(w)
    assert o["phase"] == "prepared"  # never sent back a second time
    assert o["next"]["result"]["checks"]["findings"] == {"second_answer": 1}
    assert above(w, "Q1 model")
    assert cost(w)["sent_back"] == {"second_answer": 1}


def test_what_the_engine_mended_itself_is_no_change_to_check_again(tmp_path):
    w = written(tmp_path)
    put(w, "Q2 distractors", "Widgets hum [qc1]. Oil always helps [qc1].")
    wide = finding("overstated", "Q2 distractors", "Oil always helps [qc1].", item="Q2")
    put(w, "Q1.1 teach", "Widgets hum [qc1]. Oil always helps [qc1].")
    taught = finding("overstated", "Q1.1 teach", "Oil always helps [qc1].", "Oil helps [qc1].")
    put(w, "case differential", "Widgets hum [cc1]. Oil always helps [cc1].")
    table = finding("overstated", "case differential", "Oil always helps [cc1].", item="case")
    sent_back(w, wide, taught, table)
    assert named(w) == ["Q2"]
    put(w, "Q2 distractors", "Widgets hum [qc1]. Oil helps [qc1].")
    turn(w)
    assert to_check(w) == ["Q2"] and to_check(w, "case") == []
    finished(w)
    files = unpacked(w)["files"]
    assert block_text(files[QUESTIONS], "Q1.1 teach") == "Widgets hum [qc1]. Oil helps [qc1]."
    assert block_text(files[CASE], "case differential") == "Widgets hum [cc1]."
    assert above(w, "Q1.1 teach") and above(w, "case differential")  # the examiner is still told


def test_an_item_changed_while_the_lint_was_answered_is_checked_again(tmp_path):
    """After the re-check the lint stops the round, and the author, who mends the kit, changes more: an item that was
    checked before the change, and one that had not come back."""
    w = written(tmp_path)
    sent_back(w, second("Q1"))
    key(w, "Q1", "Oil will do too.")
    whole = read(w.p("next"), QUESTIONS)
    put(w, "Q1 model", "Tune it 3 times a day.")  # a fact without its claim stops the round
    turn(w)
    checker(w, {}, [])
    o = turn(w)
    assert o["phase"] == "prepare_revising"
    assert "Parts: headers" in o["next"]["helpers"][0]["brief"]
    write(w.p("next"), QUESTIONS, whole)
    put(w, "Q1 model", "Tune it 3 times a day [qc1].")
    put(w, "Q2 distractors", "Widgets hum 3 times a day [qc1].")
    o = turn(w)
    assert roles(o["next"]) == [("checker", True, None)] and to_check(w) == ["Q1", "Q2"]
    late = finding("unsupported", "Q2 distractors", "Widgets hum 3 times a day [qc1].", item="Q2")
    o = finished(w, findings=[late])
    assert o["next"]["result"]["checks"]["findings"] == {"unsupported": 1}
    assert above(w, "Q2 distractors")


def test_what_changed_between_its_check_and_the_send_back_is_checked_again(tmp_path):
    """The lint stops the first finish, and the author changes question 2 too while he mends it. It is not named, so
    it stays as he left it; but nobody has read it so."""
    w = written(tmp_path)
    turn(w)
    checker(w, {}, [second("Q1")])
    whole = read(w.p("next"), QUESTIONS)
    put(w, "Q1 model", "Tune it 3 times a day.")
    assert "Parts: headers" in turn(w)["next"]["helpers"][0]["brief"]
    write(w.p("next"), QUESTIONS, whole)
    put(w, "Q2 distractors", "Widgets seldom hum [qc1].")
    assert turn(w)["phase"] == "prepare_revising" and named(w) == ["Q1"]
    turn(w)
    assert to_check(w) == ["Q2"]
    assert "seldom" in read(w.p("next"), QUESTIONS)


def test_an_item_changed_while_the_solver_was_still_at_work_is_checked_again(tmp_path):
    """The item check is whole and the blind solve is not, so the checker is started again for that alone: what the
    item check read is what it was given before, not what stands now."""
    w = written(tmp_path)
    turn(w)
    checker(w, {}, [second("Q1")])
    solved = read(w.p("next"), "solver_questions.jsonl")
    write(w.p("next"), "solver_questions.jsonl", "")
    put(w, "Q2 distractors", "Widgets seldom hum [qc1].")
    (helper,) = turn(w)["next"]["helpers"]
    assert "solve " in helper["brief"] and "item (" not in helper["brief"]
    write(w.p("next"), "solver_questions.jsonl", solved)
    assert turn(w)["phase"] == "prepare_revising" and named(w) == ["Q1"]
    turn(w)
    assert to_check(w) == ["Q2"]


def test_what_changed_before_the_item_check_was_made_is_what_it_read(tmp_path):
    """The checker had not got to the items when it stopped; the one started again reads them as they now stand."""
    w = written(tmp_path)
    turn(w)
    put(w, "Q2 distractors", "Widgets seldom hum [qc1].")
    sent_back(w, second("Q1"))
    key(w, "Q1", "Oil will do too.")
    turn(w)
    assert to_check(w) == ["Q1"]


def test_a_shared_claim_changed_while_the_lint_was_answered_is_read_again_with_all_on_it(tmp_path):
    """It is not put back any more, so it must not pass unread, nor may the sound item that rests on it."""
    w = written(tmp_path)
    sent_back(w, second("Q1"))
    key(w, "Q1", "Oil will do too.")
    put(w, "Q1 model", "Tune it 3 times a day.")
    turn(w)
    checker(w)
    assert "Parts: headers" in turn(w)["next"]["helpers"][0]["brief"]
    put(w, "Q1 model", "Tune it 3 times a day [qc1].")
    rows = [dict(fact("qc1"), statement="Widgets are tuned by night."), fact("qc2")]
    write(w.p("next"), "claims_questions.jsonl", jsonl(rows))
    turn(w)
    assert cme.checks_lines(w.p("next", "claims_questions.jsonl")) == rows
    assert listed(w) == ["qc1"] and to_check(w) == ["Q1", "Q2"]


def test_a_claim_changed_while_the_lint_was_answered_is_read_again(tmp_path):
    w = written(tmp_path, claim("qc3", statement="Oil comes first."))
    edit(w, "sealed_questions.md", KEY, KEY + " Oil it first [qc3].")
    sent_back(w, qc3="changed")
    one = [fact("qc1"), fact("qc2"), claim("qc3", statement="Oil comes last.")]
    write(w.p("next"), "claims_questions.jsonl", jsonl(one))
    put(w, "Q1 model", "Tune it 3 times a day.")
    turn(w)
    assert listed(w) == ["qc3"]
    checker(w)
    turn(w)
    one[2] = claim("qc3", statement="Oil comes never.")
    write(w.p("next"), "claims_questions.jsonl", jsonl(one))
    put(w, "Q1 model", "Tune it 3 times a day [qc1].")
    turn(w)
    rows = cme.checks_lines(w.p("next", "claims_to_check_questions.jsonl"))
    assert [c["statement"] for c in rows] == ["Oil comes never."]
    o = finished(w)
    assert (
        o["next"]["result"]["checks"]["keys_not_signed"] == 0
    )  # each key on a claim as it was read
    assert o["next"]["result"]["checks"]["claims"]["confirmed"] == 4


def test_a_part_that_cannot_be_cut_by_item_is_checked_whole(tmp_path):
    """The author's question 2 now carries another number: no one can say which text is whose."""
    w = written(tmp_path)
    sent_back(w, second("Q1"))
    edit(w, "sealed_questions.md", "\nQ2. Example stem 2", "\nQ7. Example stem 2")
    turn(w)
    assert to_check(w) == ["Q1", "Q2"]
    stems = read(w.p("next"), "stems_questions.md")
    assert "Example stem 1" in stems and "Example stem 2" in stems


def test_a_preparation_begun_before_this_is_checked_whole_again(tmp_path):
    """Nothing says what its items were when they were checked, nor which came back."""
    w = written(tmp_path)
    sent_back(w, second("Q1"))
    for name in ("items_given_questions.json", "items_given_case.json", "send_back.json"):
        os.remove(w.p("next", name))
    o = turn(w)
    assert to_check(w) == ["Q1", "Q2"] and to_check(w, "case") == ["case"]
    assert "solve" not in o["next"]["helpers"][0]["brief"]  # the stems are as they were
    finished(w)


# ---- a file cut by item loses nothing


def test_the_pieces_of_a_file_are_the_file(tmp_path):
    w = written(tmp_path)
    add_card(w, "Q1", "one")
    for name in FILES:
        text = read(w.p("next"), name)
        pieces = cme.file_pieces(name, text)
        assert "".join(t for _, _, t in pieces) == text
        assert len({n for _, n, _ in pieces}) == len(pieces)
        assert {owner for owner, _, _ in pieces} - {None} == (
            {"Q1", "Q2"} if "questions" in name else {"case"}
        )


def test_an_item_owns_what_names_it_wherever_it_stands():
    kit = (
        "## Q1\nnotes\n<!-- block: Q1 model -->\nA.\n<!-- /block -->\n\n## Q2\n"
        "<!-- block: Q2 model -->\nB.\n<!-- /block -->\nmore of 2\n## Cards\n\n"
        "<!-- card: Q1 -->\nfact: a/b/c\n<!-- /card -->\n<!-- card: rewrite -->\nfact: a/b/d\n"
        "<!-- /card -->\n<!-- suggestion: declined -->\nfact: a/b/e\nreason: no\n<!-- /suggestion -->\n"
        "## Figures\nQ2 decisive | must show: x\n- none found\n"
        "## Listening\nSources | trusted: none\nQ1 | points: p\nQ2 | points: q\n"
    )
    pieces = cme.file_pieces("kit_questions.md", kit)
    assert "".join(t for _, _, t in pieces) == kit
    mine = "".join(t for owner, _, t in pieces if owner == "Q2")
    for text in ("B.", "more of 2", "Q2 decisive", "none found", "Q2 | points"):
        assert text in mine
    assert "Q1" not in mine and "Sources" not in mine and "## Cards" not in mine
    assert [n for owner, n, _ in pieces if owner == "REWRITE"] == [
        "card a/b/d",
        "suggestion declined",
    ]
    nobody = "".join(t for owner, _, t in pieces if owner is None)
    assert "Sources" in nobody and "fact" not in nobody
    # the note under the hood sits in the case's kit, and is the question's it serves
    case = "## Blocks\n<!-- block: Q2 hood -->\nC.\n<!-- /block -->\n## Reading\nx\n"
    assert [(o, n) for o, n, _ in cme.file_pieces("kit_case.md", case)] == [
        ("case", "text case"),
        ("Q2", "Q2 hood"),
        ("case", "text case#2"),
    ]
    # nobody can say whose a line on a claim is there, or where an open block ends
    assert cme.file_pieces("kit_questions.md", kit + "A line on a claim [qc1].\n") is None
    assert cme.file_pieces("kit_questions.md", kit + "<!-- block: Q2 teach -->\nopen") is None


def test_a_part_that_cannot_be_cut_by_item_is_given_once():
    """Each of its items then owns the whole of it; the checker reads it once, under all their names."""
    sealed = "sealed_questions.md"
    whole = [(sealed, cme.WHOLE, "the whole part")]
    got = cme._items_text({"Q1": whole, "Q2": list(whole), "Q3": [(sealed, "x", "another")]})
    assert got.count("the whole part") == 1 and "# Q1, Q2, in `%s`" % sealed in got
    assert "# Q3, in `%s`" % sealed in got and "another" in got
