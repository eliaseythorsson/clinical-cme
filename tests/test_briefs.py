# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""ADR 0050: one brief per reader, composed from the references and cut to the round
(scripts/turn_briefs.py). What matters: a rule is left out only when the round cannot need it, a
doubt keeps it, and a brief that cannot be made sends the reader to the references as before."""

import glob
import json
import os
import re

import pytest

from conftest import SKILL
from examples import maintain
from test_turn import Turns, load_turn, play

REFERENCES = os.path.join(SKILL, "references")
TURN = load_turn()
BRIEFS = TURN.BRIEFS
# the conditions a mark may name: a misspelt one would count as met and keep its text for ever
KNOWN = set(
    [
        "apart",
        "author",
        "examiner",
        "checker",
        "claims",
        "write",
        "fix",
        "fast",
        "kit",
        "mcq",
        "focused",
        "case",
        "unfolding",
        "case_first",
        "listening",
        "figures",
        "one_figure",
        "basis",
        "hood",
        "cards",
        "rewrite",
        "library",
        "keys_only",
        "new",
        "subtopic",
        "retest",
        "point",
        "positions",
        "depth",
        "drill",
        "scope_full",
        "solve",
        "tags",
        "folder",
        "mend",
        "again",
    ]
) | set(maintain.cme.SENT_BACK_KINDS)  # a mend's: the rules a kind of fault calls for (#926)
USUAL, FULLEST = maintain.USUAL_PLAN, maintain.FULLEST_PLAN


def references():
    out = {}
    for path in sorted(glob.glob(os.path.join(REFERENCES, "*.md"))):
        with open(path, encoding="utf-8") as fh:
            out[os.path.basename(path)] = fh.read()
    return out


def flat(text):
    return re.sub(r"\s+", " ", text).strip()


def author(tmp_path, plan, parts="all", brief="author_claims.md", library=False):
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    if library:
        (tmp_path / "cards.jsonl").write_text("", encoding="utf-8")
    for old in tmp_path.glob("brief_*"):
        old.unlink()
    assert BRIEFS.author_brief_file(str(tmp_path), parts, brief)
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(tmp_path.glob("brief_*")))


def mending(tmp_path, faults):
    """The brief for mending a round that came back for `faults` (maintain.py), on a folder of its own."""
    folder = tmp_path / "mend"
    folder.mkdir()
    maintain._came_back(str(folder), faults)
    return author(folder, USUAL, "revise")


def held(text):
    return set(re.findall(r"^<!-- ([a-z_]+\.md) -->$", text, re.M))


# ---------------------------------------------------------------- the marks


def test_every_mark_is_closed_unnested_and_names_known_conditions():
    for name, text in references().items():
        left = BRIEFS.MARK.sub("", text)
        assert "<!--if" not in left and "<!--end-->" not in left, name
        for m in BRIEFS.MARK.finditer(text):
            assert "<!--if" not in m.group(2), (name, m.group(1))
            words = set(re.split(r"[ |]+", m.group(1).replace("!", "")))
            assert words <= KNOWN, (name, words - KNOWN)


def test_conditions():
    on = {"a": True, "b": False}
    assert BRIEFS.holds("a", on) and not BRIEFS.holds("b", on)
    assert BRIEFS.holds("!b", on) and not BRIEFS.holds("!a", on)
    assert not BRIEFS.holds("a b", on) and BRIEFS.holds("a|b", on) and BRIEFS.holds("a !b", on)
    # nobody said: met both ways, so the text stays
    assert BRIEFS.holds("unknown", on) and BRIEFS.holds("!unknown", on)


def test_with_nothing_known_nothing_is_left_out():
    for name, text in references().items():
        whole = re.sub(r"<!--(?:if [^>]*|end)-->", "", text)
        assert flat(BRIEFS.cut(text, {})) == flat(BRIEFS.PROVENANCE.sub("", whole)), name


def test_every_marked_part_reaches_the_reader_it_is_for(tmp_path):
    """No rule is lost: each marked part but `apart` is in some brief of the rounds below."""
    texts = []
    one_step = dict(USUAL, item_order="case_first", usage={"evidence": "keys"})
    for n, plan in enumerate((USUAL, FULLEST, one_step)):
        for parts in ("all", "questions", "revise", "headers"):
            for brief in ("author.md", "author_claims.md"):
                folder = tmp_path / ("a%d%s%s" % (n, parts, brief[:-3]))
                folder.mkdir()
                texts.append(author(folder, plan, parts, brief, library=True))
    texts.append(mending(tmp_path, maintain.EVERY_FAULT))
    c = tmp_path / "c"
    c.mkdir()
    for scope in ("full", "keys"):
        BRIEFS.evidence_check_file(str(c), "sealed_case.md", None, scope)
        texts += [p.read_text(encoding="utf-8") for p in c.glob("brief_*")]
    BRIEFS.round_check_files(str(c), {"solve", "claims", "item"}, {"list": "x"}, True)
    texts += [p.read_text(encoding="utf-8") for p in c.glob("brief_*")]
    BRIEFS.round_check_files(str(c), {"claims", "item"}, None, again=True)
    flags = dict(maintain.EXAMINER_FLAGS, spotify=True)
    BRIEFS.examiner_file(str(c), flags, maintain.ROUND_SHAPE, True)
    texts += [p.read_text(encoding="utf-8") for p in c.glob("brief_*")]
    every = flat("\n".join(texts))
    for name, text in references().items():
        for m in BRIEFS.MARK.finditer(text):
            words = m.group(1).split()
            if "apart" in words:
                continue
            if words == ["examiner"] and name.startswith("standards"):
                continue  # the examiner reads the rulebook only when it writes items itself, whole
            if words == ["checker"] and name == "standards_evidence.md":
                continue  # opened by the evidence checker itself, whole, when rows come back
            part = flat(BRIEFS.PROVENANCE.sub("", BRIEFS.OWN_FOLDER.sub(REFERENCES, m.group(2))))
            assert part in every, (name, m.group(1), part[:80])


# ---------------------------------------------------------------- the author's


def test_the_author_gets_each_optional_rule_only_when_the_plan_turns_it_on(tmp_path):
    usual, fullest = author(tmp_path, USUAL), author(tmp_path, FULLEST, library=True)
    optional = {
        "standards_positions.md",
        "standards_basis.md",
        "standards_evidence.md",
        "author_library.md",
        "standards_cards_rewrite.md",
        "evidence_depth.md",
        "drills.md",
    }
    assert not optional & held(usual) and optional <= held(fullest)
    for off, name in (
        ({"listening": False}, "standards_listening.md"),
        ({"figures": {"on": False}}, "standards_kits_figures.md"),
        ({"under_the_hood": False}, "standards_concept.md"),
        ({"cards_per_round": 0, "card_caps": {}}, "standards_cards_writing.md"),
    ):
        assert name in held(usual)
        (tmp_path / "cards.jsonl").unlink(missing_ok=True)
        assert name not in held(author(tmp_path, dict(USUAL, **off))), name
    # rule 15 (no pure-recall MCQs) is needed for an MCQ with flashcards off too
    assert "## Rule 15." in author(tmp_path, dict(USUAL, cards_per_round=0))


def test_the_claims_first_author_is_not_told_the_default_authors_rules(tmp_path):
    claims, default = author(tmp_path, USUAL), author(tmp_path, USUAL, brief="author.md")
    assert "Run no web searches" in default and "Run no web searches" not in claims
    assert "what a part-answer usually lacks" in default
    assert "what a part-answer usually lacks" not in claims and "teaching block" in claims
    assert "standards_kits_claims.md" not in held(default)
    # the explanation rests on claims its checker reads: a round without them has none (rule 17)
    assert "standards_concept.md" not in held(default) and "sealed_concept.md" not in default
    # what supports an action, for whoever may write or mend a rubric (#939)
    rule, older = "standards_rubric_claims.md", "serum and urine osmolality"
    assert rule not in held(default) and older in default and older not in claims
    for parts in ("all", "revise", "headers"):
        assert rule in held(author(tmp_path, USUAL, parts))
    assert rule in BRIEFS.mend_files({"cards": False})


def test_the_questions_written_while_the_learner_waits_bring_no_kit_rules(tmp_path):
    fast = author(tmp_path, USUAL, "questions", "author.md")
    assert not {"feedback_guide.md", "case_formats.md", "standards_cards_writing.md"} & held(fast)
    assert {"standards.md", "question_design.md", "case_design.md"} <= held(fast)
    # case first: the questions come with their kit, so its rules are there
    first = author(tmp_path, dict(USUAL, item_order="case_first"), "questions", "author.md")
    assert "feedback_guide.md" in held(first)


def test_one_brief_serves_both_parts_of_a_round_written_in_two(tmp_path):
    """The author that goes on with the case has read it already."""
    a = author(tmp_path, USUAL, "questions+kit", "author.md")
    assert a == author(tmp_path, USUAL, "case", "author.md")


def test_a_pass_back_brings_no_design_file_and_says_where_they_are(tmp_path):
    back = author(tmp_path, USUAL, "revise")
    assert "author_revise.md" in held(back) and "case_design.md" not in held(back)
    assert "read `case_design.md` first" in flat(back)
    assert "`Parts: headers`" in back and "`Parts: all`" not in back


def test_a_round_that_came_back_item_by_item_brings_only_what_its_faults_call_for(tmp_path):
    """#926: how to mend, how a claim is read and written, and the rules of those faults; the items first."""
    text = mending(tmp_path, maintain.USUAL_FAULTS)
    assert text.index("# What came back") < text.index("<!-- author_revise.md -->")
    assert {"author_claims.md", "figure_form.md", "standards_region.md"} <= held(text)
    for name in ("standards_kits.md", "standards_cards.md", "feedback_guide.md", "case_design.md"):
        assert name not in held(text) and "`%s`" % name in text  # left out, and named
    assert "`Parts: headers`:" not in text and "## Rule 1. Blinding" in text
    assert len(text) < len(author(tmp_path, USUAL, "revise")) / 2.9


def test_a_kind_of_fault_nobody_counted_keeps_its_rules(tmp_path):
    folder = tmp_path / "n"
    folder.mkdir()
    maintain._came_back(str(folder), maintain.USUAL_FAULTS)
    doc = json.loads((folder / "send_back.json").read_text(encoding="utf-8"))
    del doc["kinds"]["undefined_term"]
    (folder / "send_back.json").write_text(json.dumps(doc), encoding="utf-8")
    assert "### 6.3 Text for the learner" in author(folder, USUAL, "revise")


def test_a_command_in_a_brief_points_at_the_engine(tmp_path):
    text = author(tmp_path, FULLEST, library=True)
    assert "this file's folder" not in flat(text)
    paths = re.findall(r"python3 (/\S+?/scripts/cme\.py)", flat(text))
    assert len(paths) >= 3 and all(os.path.isfile(p) for p in paths)


def test_a_long_brief_goes_on_in_a_second_file_that_the_first_names(tmp_path):
    author(tmp_path, FULLEST, library=True)
    files = sorted(tmp_path.glob("brief_*"))
    assert [f.name for f in files] == ["brief_author_write.md", "brief_author_write_2.md"]
    assert str(files[1]) in files[0].read_text(encoding="utf-8")
    for f in files:
        assert len(f.read_text(encoding="utf-8")) < BRIEFS.READ_LIMIT + 2000


@pytest.mark.parametrize("plan", [None, "not json", "[]"])
def test_without_a_plan_or_a_place_to_write_the_references_are_named_as_before(tmp_path, plan):
    if plan is not None:
        (tmp_path / "plan.json").write_text(plan, encoding="utf-8")
    brief = TURN.author(str(tmp_path), "all", None, True)["brief"]
    assert brief.startswith("Follow %s. Plan:" % os.path.join(REFERENCES, "author.md"))
    assert not list(tmp_path.glob("brief_*"))
    assert BRIEFS.compose(str(tmp_path / "none"), "brief_x", ["solver.md"], {}) is None


# ---------------------------------------------------------------- the checkers' and the examiner's


def test_the_blind_solve_has_a_brief_of_its_own(tmp_path):
    parts = [{"part": "case", "steps": ["solve a -> b", "claims c -> d", "item (folder e) -> f"]}]
    (helper,) = TURN.round_checker(parts, {"checker": None}, folder=str(tmp_path))
    first = (tmp_path / "brief_checker.md").read_text(encoding="utf-8")
    after = (tmp_path / "brief_checker_after.md").read_text(encoding="utf-8")
    assert held(first) == {"round_check.md", "solver.md", "standards_region.md"}
    assert {"claims_check.md", "item_check.md", "standards_kits.md"} <= held(after)
    assert (
        "once every solver file is written and never before: %s"
        % (tmp_path / "brief_checker_after.md")
        in helper["brief"]
    )


def test_the_checker_is_told_of_the_explanation_only_where_it_is_a_part(tmp_path):
    for part, there in (("case", False), ("concept", True)):
        parts = [{"part": part, "steps": ["item (folder e) -> f"]}]
        TURN.round_checker(parts, {"checker": None}, folder=str(tmp_path))
        text = (tmp_path / "brief_checker.md").read_text(encoding="utf-8")
        assert ("The part `concept`" in text) is there and ("sealed_concept.md" in text) is there


def test_a_recheck_without_a_solve_is_one_brief(tmp_path):
    parts = [{"part": "case", "steps": ["item (folder e) -> f"]}]
    (helper,) = TURN.round_checker(parts, {"checker": None}, folder=str(tmp_path))
    assert [p.name for p in tmp_path.glob("brief_*")] == ["brief_checker.md"]
    text = (tmp_path / "brief_checker.md").read_text(encoding="utf-8")
    assert "item_check.md" in held(text) and "claims_check.md" not in held(text)
    assert "Solve, blind" not in text and "solver file is written" not in helper["brief"]


def test_the_evidence_checkers_brief_follows_the_kit_beside_its_list(tmp_path):
    def brief(kit):
        if kit is not None:
            (tmp_path / "kit_case.md").write_text(kit, encoding="utf-8")
        path = BRIEFS.evidence_check_file(str(tmp_path), "sealed_case.md", "kit_case.md", "full")
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    cards = "## 8. Cards: every card source-checked"
    assert cards in brief(None)  # no kit yet: its author is still writing it
    assert cards not in brief("## Reveal\n")
    text = brief("<!-- card: case -->\n<!-- /card -->\n## Figures\ncase.1 | must show: x\n")
    assert cards in text and "evidence_figures.md" in held(text)


def test_the_examiners_brief_holds_nothing_of_the_items(tmp_path):
    """It is read before the answers: two rounds of one shape and one ledger give one text."""
    texts = []
    for n in range(2):
        t = Turns(tmp_path / str(n)) if (tmp_path / str(n)).mkdir() is None else None
        t.setup()
        o = play(t, until="asked")
        (read,) = [r for r in o["sent_first"]["next"]["read"] if "brief_examiner" in r["file"]]
        with open(read["file"], encoding="utf-8") as fh:
            texts.append(fh.read())
        plan = t.read_json("plan.json")
        for it in plan["items"]:
            for word in (it.get("topic"), (it.get("subtopic") or {}).get("id")):
                assert not word or word not in texts[-1]
    assert texts[0] == texts[1]


def test_coding_and_episodes_are_read_while_the_learner_answers(tmp_path):
    t = Turns(tmp_path).setup()
    o = play(t, until="asked")
    (read,) = o["sent_first"]["next"]["read"]
    with open(read["file"], encoding="utf-8") as fh:
        assert {"grading.md", "coding.md", "listening.md", "publishing.md"} <= held(fh.read())
    os.remove(read["file"])  # a round begun before there was such a brief
    late = t.turn("--label", "answer", input="Q1 B\nQ2 because")["next"]
    names = [os.path.basename(r["file"]) for r in late["read"]]
    assert "coding.md" in names and "listening.md" in names
