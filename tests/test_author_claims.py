# SPDX-License-Identifier: MIT
"""Issue #402 (spec #394): the claims-first author. With `claims_first` on, a round prepared ahead
is written to `author_claims.md`; every factual sentence of a prepared block ends with its claim
ids (`[qc3, qc7]`), every card has a `claims:` line, and the lint blocks what lacks them; off, and
for a round written at the session, nothing changes. The draft takes the ids out."""

import json
import os
import re

import pytest

from examples import cme, concept_checked
from test_finish_prepare import Next
from test_guideline_tags import Learner
from test_turn_prepare import turn

# ---------------------------------------------------------------- the rule for a factual sentence


@pytest.mark.parametrize(
    "text, uncited",
    [
        ("Give 0.5 mg twice daily [qc1].", 0),
        ("Give 0.5 mg twice daily. [qc1]", 0),
        ("Give 0.5 mg twice daily.", 1),
        ("The guideline recommends a statin [qc2, RHEUM-01b.4].", 0),
        ("It is contraindicated in pregnancy.", 1),
        ("You named the drug but not why it matters here.", 0),  # no digit, no recommend word
        ("Start at 1 mg [qc1]. Raise to 2 mg after 4 weeks.", 1),
        ("Give it e.g. 2 mg [qc1].", 0),  # "e.g." does not split
        ("## Step 2\nSource: ESC 2023 guideline, section 4", 0),  # a heading and a source line
        ("See https://example.org/page2 for the figure", 0),  # a digit in a link only
        ("| Drug | 2 mg [qc1] |\n|---|---|", 0),  # a table row, its ids in the last cell
        ("Check it twice [12].", 1),  # an id holds a letter
        # clauses cited each: the last marker ends it (the prototype's keys, RENAL-02c)
        ("Acceptable: under 10 mmol/L a day [qc3]; up to 0.5 mmol/L an hour [qc10, qc14].", 0),
        ("1. Stop the drug [qc1].\n2. Give it again after 3 days [qc2].", 0),  # a list's number
        ("1. Stop the drug.", 0),  # no fact
        ("Give 2 mg, as [NICE](https://nice.org.uk/ng1) says.", 1),  # a link's text is no id
    ],
)
def test_the_factual_sentence_rule(text, uncited):
    assert cme.uncited_sentences(text) == uncited


def test_the_ids_are_read_and_taken_out():
    text = "Give 2 mg [qc1, cc2]. Then 4 mg [qc1]. See reference [12]."
    assert cme.citation_ids(text) == ["qc1", "cc2"]
    assert cme.strip_citations(text) == "Give 2 mg. Then 4 mg. See reference [12]."
    assert cme.strip_citations("Feedback [Q4.2 missed] and [live: x]") == (
        "Feedback [Q4.2 missed] and [live: x]"
    )
    # a link's text is never taken for an id
    link = "See [NICE](https://nice.org.uk/ng1) [qc1]."
    assert cme.strip_citations(link) == "See [NICE](https://nice.org.uk/ng1)."
    assert cme.citation_ids(link) == ["qc1"]


# ---------------------------------------------------------------- the lint of a round written so


def cite(text, cid="qc1"):
    """Every sentence of every prepared block (but a reveal) ends with `[cid]`, and every card
    gets a `claims:` line: a round as `author_claims.md` asks it."""

    def line(x):
        if not x.strip() or x.lstrip().startswith("#"):
            return x
        x = re.sub(r"([.!?])(?=\s|$)", r" [%s]\1" % cid, x.rstrip())
        return x if x.endswith(("].", "]!", "]?")) else x + " [%s]" % cid

    def block(m):
        if m.group(1).rstrip(" ->").endswith("reveal"):
            return m.group(0)
        return m.group(1) + "\n".join(line(x) for x in m.group(2).split("\n")) + m.group(3)

    text = re.sub(
        r"(<!--[ \t]*block:[^>]*-->\n)(.*?)(\n?[ \t]*<!--[ \t]*/block[ \t]*-->)",
        block,
        text,
        flags=re.S,
    )
    return re.sub(
        r"\n([ \t]*)<!--[ \t]*/card[ \t]*-->", r"\nclaims: %s\n\1<!-- /card -->" % cid, text
    )


def keys(nxt, ok):
    r = nxt.run("keys", nxt.p("next"), "--plan", nxt.p("next", "plan.json"), ok=ok)
    return json.loads(r.stdout)


def decided(w):
    """The rubric of each item says which line is its main decision, as `keys` asks of a round written claims
    first (#939)."""
    for part, line in (("questions", "the decision"), ("case", "the leading diagnosis")):
        name = os.path.join("next", "sealed_%s.md" % part)
        with open(w.p(name), encoding="utf-8") as fh:
            text = fh.read()
        assert "<!-- rubric: " not in text or "- SEALED element: %s\n" % line in text
        w.write(name, text.replace("- SEALED element: %s\n" % line, "- the decision: SEALED\n"))


def claims_file(nxt, ids=("qc1",)):
    nxt.write(
        os.path.join("next", "claims_questions.jsonl"),
        "\n".join(json.dumps({"id": i, "statement": "a fact", "point": "X-1"}) for i in ids) + "\n",
    )


@pytest.fixture
def on(tmp_path):
    return Next(tmp_path).setup(config={"claims_first": True})


def test_prepare_marks_the_plan_only_with_the_setting_on(tmp_path, on):
    assert on.read_json("next", "plan.json")["claims_first"] is True
    os.makedirs(str(tmp_path / "off"))
    off = Next(tmp_path / "off").setup()
    assert "claims_first" not in off.read_json("next", "plan.json")


def test_a_block_without_its_claim_ids_is_a_lint_problem_only_with_the_setting_on(tmp_path, on):
    out = keys(on, ok=False)
    assert any("without claim ids" in p for p in out["problems"])
    # the same round, with the setting off: as today
    os.makedirs(str(tmp_path / "off"))
    off = Next(tmp_path / "off").setup()
    assert keys(off, ok=True)["ok"] is True


def test_keys_lints_a_round_written_claims_first(on):
    for kit in ("kit_questions.md", "kit_case.md"):
        path = on.p("next", kit)
        with open(path, encoding="utf-8") as fh:
            on.write(os.path.join("next", kit), cite(fh.read()))
    claims_file(on)
    left = keys(on, ok=False)["problems"]
    assert left and all("no rubric element opens with 'the decision:'" in p for p in left)
    decided(on)
    out = keys(on, ok=True)
    assert out["ok"] is True and out["problems"] == []
    # finish-prepare runs the same check, and the round is stashed, its evidence written from the
    # three checks (issue #404)
    for part in ("questions", "case"):
        ids = ["qc1"] if part == "questions" else []
        on.write(
            os.path.join("next", "claims_verdicts_%s.jsonl" % part),
            "".join(json.dumps({"id": i, "verdict": "confirmed"}) + "\n" for i in ids),
        )
        for name in ("solver_%s.jsonl", "item_check_%s.jsonl"):
            on.write(os.path.join("next", name % part), '{"end": true}\n')
    concept_checked(on.p("next"))
    _, done = on.finish()
    assert done["stashed"] is True


def test_an_id_no_claims_file_holds_and_ids_in_the_text_to_present_are_problems(on):
    for kit in ("kit_questions.md", "kit_case.md"):
        with open(on.p("next", kit), encoding="utf-8") as fh:
            on.write(os.path.join("next", kit), cite(fh.read(), "qc9"))
    claims_file(on)
    out = keys(on, ok=False)
    assert any("no claims file in the folder holds" in p for p in out["problems"])
    with open(on.p("next", "sealed_questions.md"), encoding="utf-8") as fh:
        text = fh.read()
    on.write(
        os.path.join("next", "sealed_questions.md"),
        text.replace("<!-- /present -->", "A fact [qc1].\n<!-- /present -->", 1),
    )
    out = keys(on, ok=False)
    assert any("claim ids in the questions block" in p for p in out["problems"])


def test_the_lint_names_no_content():
    files = {
        "kit_questions.md": "## Q1\n<!-- block: Q1 model -->\nGive SECRET 5 mg.\n<!-- /block -->\n"
    }
    out = cme.citation_problems(files, {"claims_first": True})
    assert out and "SECRET" not in " ".join(out)
    assert cme.citation_problems(files, {}) == []


CARD = """## Cards

<!-- card: Q1 -->
fact: gentamicin/endocarditis
cloze: Gentamicin is given at {{c1::3 mg/kg}} {{c2::once daily}}.
context: Synergy.
tags: CARD-04
source: ESC endocarditis guideline
date: 2023
%s<!-- /card -->
"""


def test_a_card_names_its_claims():
    plan = {"claims_first": True}
    out = cme.citation_problems({"kit_questions.md": CARD % ""}, plan)
    assert len(out) == 1 and "no 'claims:' line" in out[0]
    assert cme.citation_problems({"kit_questions.md": CARD % "claims: qc1, qc2\n"}, plan) == []
    # the ids are checked against the claims files, and never released with the card
    assert cme.citation_problems({"kit_questions.md": CARD % "claims: qc3\n"}, plan, {"qc1"})
    assert "claims" not in cme.CARD_SHAPE


# ---------------------------------------------------------------- the brief, at preparation only


def test_preparing_ahead_sends_the_author_to_the_claims_brief_only_with_the_setting_on(tmp_path):
    on = Learner(tmp_path / "on").setup(tmp_path / "on", config={"claims_first": True})
    turn(on, "--store", on.store())  # a bank in a folder store: nothing to bring first (ADR 0044)
    helper = turn(on)["next"]["helpers"][0]
    brief = helper["brief"]
    assert "author_claims.md" in brief and "author.md" not in brief.replace("author_claims", "")
    # issue #496: only the claims-first author is started as the type that can fetch
    assert helper["agent"] == "clinical-cme:cme-author-claims"
    off = Learner(tmp_path / "off").setup(tmp_path / "off")
    helper = turn(off, "--store", off.store())["next"]["helpers"][0]
    brief = helper["brief"]
    assert (
        "brief_author_write.md (author.md and what it reads" in brief
        and "author_claims.md" not in brief
    )
    assert helper["agent"] == "clinical-cme:cme-author"


def test_without_helpers_you_read_the_claims_brief(tmp_path):
    w = Learner(tmp_path / "w").setup(tmp_path, config={"helpers": False, "claims_first": True})
    turn(w, "--store", w.store())  # a bank in a folder store: nothing to bring first (ADR 0044)
    o = turn(w)
    assert [os.path.basename(r["file"]) for r in o["next"]["read"]] == ["author_claims.md"]


def test_the_draft_takes_the_ids_out():
    assert "[" not in cme.strip_citations("Give 2 mg [qc1]. Avoid it in pregnancy [qc2, cc4].")


def test_the_draft_offers_the_blocks_without_their_ids(tmp_path):
    kit = "## Q1\n<!-- block: Q1 model -->\nGive 2 mg [qc1]. Then 4 mg [qc2].\n<!-- /block -->\n"
    (tmp_path / "kit_questions.md").write_text(kit, encoding="utf-8")
    blocks = cme._draft_blocks(str(tmp_path), False, False, {"Q1"}, cited=True)[0]
    assert blocks["Q1 model"] == "Give 2 mg. Then 4 mg."
    # off: the blocks as written
    blocks = cme._draft_blocks(str(tmp_path), False, False, {"Q1"})[0]
    assert blocks["Q1 model"] == "Give 2 mg [qc1]. Then 4 mg [qc2]."
