"""Issue #53: one numbered rulebook (references/standards.md) that the briefs cite, a key-header
table that cannot drift from cme.py, and a lint at `finish-prepare` with two categories:
definite problems block the stash, judgement calls go back to the author once and are then
accepted with a warning."""

import glob
import json
import os
import re
import shutil
from pathlib import Path

import pytest

from conftest import MAINTAIN, SKILL, engine_modules, engine_source, load_engine, run_script
from examples import cme, maintain
from test_finish_prepare import Next, edit

REFERENCES = os.path.join(SKILL, "references")
STANDARDS = os.path.join(REFERENCES, "standards.md")
BRIEFS = [
    "author.md",
    "case_design.md",
    "evidence_check.md",
    "feedback_guide.md",
    "grading.md",
    "preparing.md",
]
RULES = [
    "Blinding",
    "Guideline region",
    "Units and drug names",
    "Pitch",
    "Abbreviations",
    "One time anchor per case",
    "Crux tests are requested, not given",
    "What a kit contains",
    "Key headers",
    "Results the learner did not see",
    "Text for the learner speaks plainly",
    "The learner's position notes",
    "Cards",
    "Basis questions",
    "No pure-recall MCQs",
    "Topic cards: the author writes from the card, the checker confirms its rows",
    "The Under the hood explanation",
]


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def flat(text):
    return re.sub(r"\s+", " ", text)


@pytest.fixture
def nxt(tmp_path):
    return Next(tmp_path).setup().check()


# ---------------------------------------------------------------- the rulebook and the briefs


def test_the_rulebook_has_its_numbered_rules():
    found = re.findall(r"^## Rule (\d+)\. (.+)$", read(STANDARDS), re.M)
    assert found == [(str(i + 1), title) for i, title in enumerate(RULES)]


def test_every_rule_number_cited_anywhere_exists():
    numbers = {int(n) for n in re.findall(r"^## Rule (\d+)\.", read(STANDARDS), re.M)}
    paths = [os.path.join(SKILL, "SKILL.md"), cme.__file__] + engine_modules()
    paths += glob.glob(os.path.join(REFERENCES, "*.md"))
    for path in paths:
        for first, last in re.findall(r"\brules? (\d+)(?:\.\d+)?(?:[–-](\d+))?", flat(read(path))):
            for n in range(int(first), int(last or first) + 1):
                assert n in numbers, "%s cites rule %d" % (os.path.basename(path), n)


def test_every_brief_cites_the_rulebook():
    for name in BRIEFS + [os.path.join("..", "SKILL.md")]:
        text = flat(read(os.path.join(REFERENCES, name)))
        assert "standards.md" in text and re.search(r"\brules? \d", text), name


@pytest.mark.parametrize(
    "sentence, home",
    [
        # one sentence of each rule that used to be restated in the briefs, and the rulebook's file
        # that holds it (rule 2 and rule 8's Listening section in their own files for the checkers, #92)
        ("the major European and US societies (e.g.", "standards_region.md"),  # rule 2
        ("mmol/L, µmol/L, g/L", "standards.md"),  # rule 3
        ("anion gap, corrected calcium", "standards.md"),  # rule 3
        ("international non-proprietary name", "standards.md"),  # rule 3
        ("organ system or blueprint ID", "standards.md"),  # rule 1
        ("what a part-answer usually lacks", "standards_kits.md"),  # rule 8
        ("No episode is named in a kit", "standards_listening.md"),  # rule 8, Listening
        ("one `field: value` per line", "standards.md"),  # rule 9
        # issue #554's four rules, each written once
        ("where the source does not say, the text says so", "feedback_guide.md"),  # rule 11
        ('never by "above" or "earlier"', "feedback_guide.md"),  # rule 11: author and examiner
        ("a record, a letter or a form", "standards.md"),  # rule 4.1
        ("and judgement calls", "standards_cards.md"),  # rule 13
    ],
)
def test_rule_text_is_written_once(sentence, home):
    holders = [
        os.path.basename(p)
        for p in glob.glob(os.path.join(REFERENCES, "*.md")) + [os.path.join(SKILL, "SKILL.md")]
        if sentence.lower() in flat(read(p)).lower() and os.path.basename(p) != "onboarding.md"
    ]  # setup describes the settings a learner chooses
    assert holders == [home], (sentence, holders)


def test_rules_kept_in_their_own_files_keep_their_heading_in_the_rulebook():
    """Issue #92: rule 2 and rule 8's Listening section live in small files a checker reads
    alone; the rulebook keeps every rule's heading and points to them."""
    assert "`standards_region.md`" in rule(2) and len(rule(2).split()) < 80
    assert read(os.path.join(REFERENCES, "standards_region.md")).startswith(
        "# Rule 2. Guideline region"
    )
    assert "`standards_kits.md`" in rule(8) and "`standards_positions.md`" in rule(12)
    assert len(rule(8).split()) < 80 and len(rule(12).split()) < 80
    assert read(os.path.join(REFERENCES, "standards_kits.md")).startswith(
        "# Rule 8. What a kit contains"
    )
    assert read(os.path.join(REFERENCES, "standards_positions.md")).startswith(
        "# Rule 12. The learner's position notes"
    )
    # rule 14 in its own file, which the author reads only when the plan has a basis question
    assert "`standards_basis.md`" in rule(14) and len(rule(14).split()) < 80
    assert read(os.path.join(REFERENCES, "standards_basis.md")).startswith(
        "# Rule 14. Basis questions"
    )
    assert "`standards_listening.md`" in read(os.path.join(REFERENCES, "standards_kits.md"))
    assert "## Rule" not in read(os.path.join(REFERENCES, "standards_region.md")).split("\n", 1)[1]
    assert "## Rule" not in read(os.path.join(REFERENCES, "standards_listening.md"))
    # the lint's table and heuristics, read by the author only when `keys` finds something
    lint = read(os.path.join(REFERENCES, "standards_lint.md"))
    assert "| **Blocking** (definite) |" in lint and "| **Blocking** (definite) |" not in read(
        STANDARDS
    )
    assert "`standards_lint.md`" in read(STANDARDS).split("## The lint")[1]


def test_key_header_blocks_are_shown_only_in_the_rulebook_and_the_schema():
    """The header's form is an example in the rulebook; no brief carries a second copy."""
    for name in BRIEFS:
        assert "<!-- key: Q" not in read(os.path.join(REFERENCES, name)), name
    assert "<!-- key: Q1 -->" in read(STANDARDS)


def test_slots_for_the_issues_that_build_on_the_rulebook():
    text = read(STANDARDS)
    assert "slot: issue #45" not in text  # filled in: see the tests of issue #45 below
    assert "slot: issue #55" not in text  # filled in: tests/test_learner_settings.py
    # issue #50 filled its slot in rule 8: the "## Listening" section of the kits (rule 8's own file, #92)
    kits = read(os.path.join(REFERENCES, "standards_kits.md"))
    assert "slot: issue #50" not in text + kits and "**Listening** (`## Listening`" in kits


# ---------------------------------------------------------------- issue #45: rules 5–7 finished


def rule(n):
    return flat(read(STANDARDS).split("## Rule %d." % n)[1].split("## Rule %d." % (n + 1))[0])


def test_rule_7_says_what_a_crux_test_is_and_carries_its_example():
    text = rule(7)
    assert "What counts as a crux test" in text and "How to decide" in text
    assert "S0037" in text and "valproate" in text and "ammonia" in text
    assert "aspect `testing`" in text and "Add if not ordered" in text


def test_the_pre_flight_has_a_line_for_each_of_rules_5_to_7():
    design = read(os.path.join(REFERENCES, "case_design.md"))
    preflight = design.split("## 8. Pre-flight check")[1].split("\n## 9.")[0]
    assert re.findall(r"^(\d+)\. Rule (\d):", preflight, re.M) == [
        ("14", "5"),
        ("15", "6"),
        ("16", "7"),
    ]
    # both sealed files carry them, and the author's brief names the same line numbers
    assert "lines 6 and 10–16" in flat(preflight) and "lines 1–5, 7–9 and 14–16" in flat(preflight)
    author = flat(read(os.path.join(REFERENCES, "author.md")))
    assert "lines 6 and 10–16" in author and "lines 1–5, 7–9 and 14–16" in author
    # the rules are cited, not restated
    assert "acute kidney injury" not in preflight and "valproate" not in design


def test_the_glossary_line_opens_every_feedback_message():
    assert '"Abbreviations:"' in rule(5)
    assert "feedback_guide.md` §6.1" in rule(5)  # written once, in the examiner's brief (#77)
    brief = read(os.path.join(REFERENCES, "feedback_guide.md"))
    # the order of the messages moved to feedback_live.md, which the examiner reads beside it
    live = read(os.path.join(REFERENCES, "feedback_live.md"))
    guide = flat(live.split("## 2. Structure")[1].split("### D.")[0])
    assert "each opening with the glossary line (`feedback_guide.md` §6.1)" in guide
    assert guide.count("glossary line, A") == 2
    glossary = flat(brief.split("### 6.1 The glossary line (rule 5.3)")[1].split("### 6.2")[0])
    assert (
        'starts with the word "Abbreviations:"' in glossary
        and "comes before the reveal" in glossary
    )
    skill = flat(read(os.path.join(SKILL, "SKILL.md")))
    assert "glossary line → reveal" in skill and "glossary line → case reveal" in skill


# ---------------------------------------------------------------- the key-header table


def table_in_the_rulebook():
    text = read(STANDARDS)
    assert text.count(maintain.KEY_TABLE_OPEN) == 1 and text.count(maintain.KEY_TABLE_CLOSE) == 1
    return text.split(maintain.KEY_TABLE_OPEN)[1].split(maintain.KEY_TABLE_CLOSE)[0].strip()


def test_the_table_in_the_rulebook_is_the_one_cme_py_generates():
    assert table_in_the_rulebook() == maintain.key_header_table(), (
        "run `python3 maintain.py key-table` and paste its output into standards.md"
    )


def test_the_key_table_command_prints_it():
    r = run_script(MAINTAIN, ["key-table"])
    assert r.returncode == 0 and r.stdout.strip() == "%s\n%s\n%s" % (
        maintain.KEY_TABLE_OPEN,
        maintain.key_header_table(),
        maintain.KEY_TABLE_CLOSE,
    )


def test_the_table_follows_the_key_definitions():
    rows = {}
    for line in maintain.key_header_table().splitlines()[2:]:
        cells = [c.strip() for c in line.strip("|").split("|")]
        rows[cells[0].strip("`")] = dict(zip(cme.KEY_TYPES, cells[1:4]))
    every = set(cme.KEY_COMMON) | set(cme.KEY_ANY)
    for typ in cme.KEY_TYPES:
        every |= set(cme.KEY_REQUIRED[typ]) | set(cme.KEY_OPTIONAL[typ])
    assert set(rows) == every == set(cme.KEY_FIELD_NOTES)
    assert every == set(cme.KEY_ITEM_FIELDS) | set(cme.KEY_CASE_FIELDS) | {"reason"}
    for field, by_type in rows.items():
        for typ, cell in by_type.items():
            required = field in cme.KEY_COMMON or field in cme.KEY_REQUIRED[typ]
            optional = field in cme.KEY_ANY or field in cme.KEY_OPTIONAL[typ]
            assert cell == ("required" if required else "optional" if optional else "–"), (
                field,
                typ,
            )


def test_a_changed_definition_changes_the_table(monkeypatch):
    engine = maintain.cme  # the engine the maintenance script prints the table from
    monkeypatch.setattr(engine, "KEY_OPTIONAL", {"mcq": (), "focused": (), "case": ()})
    monkeypatch.setattr(
        engine,
        "KEY_REQUIRED",
        dict(engine.KEY_REQUIRED, case=engine.KEY_REQUIRED["case"] + ("twist",)),
    )
    assert maintain.key_header_table() != table_in_the_rulebook()


def test_the_header_the_parser_accepts_is_the_one_in_the_rulebook():
    """The examples of rule 9 parse cleanly, so the rulebook shows what the engine reads."""
    examples = "\n".join(re.findall(r"^```\n(.*?)^```", read(STANDARDS), re.S | re.M))
    headers, problems = cme.parse_key_headers(examples, "standards.md")
    assert problems == [] and set(headers) == {"Q1", "Q4", "case"}


def test_the_kit_sections_of_the_rulebook_are_the_ones_the_lint_requires():
    rule = read(os.path.join(REFERENCES, "standards_kits.md"))  # rule 8, in its own file (#92)
    assert re.findall(r"^\| `## (.+?)` \|", rule, re.M) == list(cme.KIT_CASE_SECTIONS)
    # "Listening" is a section of both kits, required unless the plan has listening off (issue #50)
    assert "`## Q1`" in rule and "`## Listening`" in rule and cme.KIT_LISTENING == "Listening"
    assert "Listening" not in cme.KIT_CASE_SECTIONS and "slot: issue #50" not in rule
    # what is under the hood is in no kit since #930: an explanation in a file of its own (rule 17)
    assert cme.KIT_HOOD == "Under the hood" and cme.KIT_HOOD not in rule
    assert cme.KIT_HOOD not in cme.KIT_CASE_SECTIONS


def test_the_rule_of_the_explanation_says_what_the_lint_counts():
    rule = flat(read(os.path.join(REFERENCES, "standards_concept.md")))
    assert "`%s`" % cme.CONCEPT_FILE in rule and "`claims_concept.jsonl` (`hc1`, `hc2` …)" in rule
    least, most = (f"{n:,}" for n in (cme.CONCEPT_MIN_WORDS, cme.CONCEPT_MAX_WORDS))
    assert "**%s to %s words**" % (least, most) in rule and (least, most) == ("500", "1,000")
    assert cme.CONCEPT_OPENING_MAX == 2 and "a first paragraph of one or two sentences" in rule
    assert "`<!-- block: case %s -->`" % cme.BLOCK_CONCEPT in rule
    assert "`**%s: <what it explains>**`" % cme.KIT_HOOD in rule
    assert cme.CONCEPT_CLAIM_RE.match("hc12") and not cme.CONCEPT_CLAIM_RE.match("qc1")


# ---------------------------------------------------------------- the lint: definite problems block


def refused(nxt, *extra):
    r, out = nxt.finish(*extra, ok=False)
    assert r.returncode != 0 and out["ok"] is False and "stashed" not in out
    assert "Nothing was stashed" in out["error"] and not nxt.stashed()
    return out["error"]


def test_the_example_round_passes_the_lint(nxt):
    _, out = nxt.finish()
    assert out["stashed"] is True and out["revise"] is False and "warnings" not in out
    assert out["lint"] == {"abbreviations": 0, "time_anchors": 0}
    assert not os.path.exists(nxt.p("next", "lint.md"))


@pytest.mark.parametrize("section", cme.KIT_CASE_SECTIONS)
def test_a_missing_section_of_the_case_kit_blocks_the_stash(nxt, section):
    edit(nxt, "kit_case.md", "## %s\n" % section, "")
    error = refused(nxt)
    assert (
        "the kits are not complete" in error
        and "kit_case.md: section '%s' missing" % section in error
    )
    assert "standards.md, rule 9 for key headers, rule 8 for kits" in error


def test_a_question_without_its_kit_section_blocks_the_stash(nxt):
    edit(nxt, "kit_questions.md", "## Q2\n", "")
    assert "kit_questions.md: no section for Q2" in refused(nxt)


@pytest.mark.parametrize("kit", ["kit_questions.md", "kit_case.md"])
def test_a_missing_kit_blocks_the_stash(nxt, kit):
    os.remove(nxt.p("next", kit))
    assert "%s is missing" % kit in refused(nxt)


def test_a_round_without_a_case_keeps_its_reading_pointers_in_the_questions_kit(tmp_path):
    nxt = Next(tmp_path).setup(config={"case": False}).check(case=None)
    edit(nxt, "kit_questions.md", "## Reading\n", "")
    assert "kit_questions.md: section 'Reading' missing" in refused(nxt)


def test_blocking_problems_are_all_named_and_no_revision_gets_past_them(nxt):
    edit(nxt, "kit_case.md", "## Briefing\n", "")
    edit(nxt, "sealed_questions.md", "stem_summary: Example stem Q1\n", "")
    for extra in ((), ("--revised",), ("--no-evidence",)):
        error = refused(nxt, *extra)
        assert (
            "key Q1: 'stem_summary' is missing" in error and "section 'Briefing' missing" in error
        )
    # corrected, the same command stashes
    edit(nxt, "kit_case.md", "## Reading\n", "## Briefing\n## Reading\n")
    edit(nxt, "sealed_questions.md", "type: mcq\n", "type: mcq\nstem_summary: Example stem Q1\n")
    _, out = nxt.finish()
    assert out["stashed"] is True


def test_headings_may_be_of_any_level_and_longer_than_the_name(nxt):
    text = read(nxt.p("next", "kit_case.md"))
    text = text.replace("## Differential\n", "### Differential — Stage 1 and Stage 2\n").replace(
        "## Reading\n", "# Reading pointers:\n"
    )
    text = text.replace("## Briefing\n", "## Briefings\n").replace("## Reveal\n", "## **Reveal**\n")
    nxt.write(os.path.join("next", "kit_case.md"), text)
    _, out = nxt.finish()
    assert out["stashed"] is True


# ---------------------------------------------------------------- the lint: judgement calls, one revision

ABBREV = "Q1. A man on DOAC therapy with raised AKI has an ECG. A) one B) two C) three"
MIXED = (
    "A woman was admitted with fever. On day 3 she became confused; her last dose was 6 hours ago. "
    "What do you do first?"
)


def with_abbreviations(nxt):
    edit(nxt, "sealed_questions.md", "Q1. Example stem 1. A) one B) two C) three", ABBREV)
    return nxt


def with_mixed_anchors(nxt):
    edit(nxt, "sealed_case.md", "An example patient presents. What do you do first?", MIXED)
    return nxt


def test_an_undefined_abbreviation_goes_back_to_the_author_once(nxt):
    _, out = with_abbreviations(nxt).finish()
    assert out["ok"] and out["revise"] is True and out["stashed"] is False and not nxt.stashed()
    assert out["contradicted"] == 0
    assert (
        out["lint"]["abbreviations"] == 2 and out["lint"]["time_anchors"] == 0
    )  # DOAC and AKI, not ECG
    assert out["lint"]["where"] == [
        "sealed_questions.md: 2 abbreviations not spelled out at first use "
        "(references/standards.md, rule 5)"
    ]
    assert "revise" in out["next"] and "lint.md" in out["next"] and "--revised" in out["next"]
    # what was found is in the author's file, not in the output
    details = read(nxt.p("next", "lint.md"))
    assert out["lint"]["details"] == nxt.p("next", "lint.md")
    assert (
        "sealed_questions.md, questions block: DOAC" in details
        and ": AKI" in details
        and "ECG" not in details
    )
    assert "DOAC" not in json.dumps(out) and "AKI" not in json.dumps(out)


def test_the_author_corrects_it_and_the_round_is_stashed_clean(nxt):
    with_abbreviations(nxt).finish()
    edit(
        nxt,
        "sealed_questions.md",
        "on DOAC therapy with raised AKI",
        "on direct oral anticoagulant (DOAC) therapy with raised AKI (acute kidney injury); DOAC and AKI again",
    )
    _, out = nxt.finish("--revised")
    assert out["stashed"] is True and out["revised"] is True and out["revise"] is False
    assert out["lint"] == {"abbreviations": 0, "time_anchors": 0} and "warnings" not in out
    assert not os.path.exists(nxt.p("next", "lint.md"))


def test_what_the_lint_still_finds_after_the_revision_is_accepted_with_a_warning(nxt):
    with_abbreviations(nxt).finish()
    _, out = nxt.finish("--revised")  # the author left it: a false finding, or a miss
    assert out["stashed"] is True and nxt.stashed() and out["revise"] is False
    assert out["warnings"] == [
        "accepted after one revision: sealed_questions.md: 2 abbreviations not spelled "
        "out at first use (references/standards.md, rule 5)"
    ]
    assert out["lint"]["abbreviations"] == 2
    assert "lint.md" not in nxt.payload()["files"]  # the author's file is not part of the round


def test_mixed_time_anchors_go_back_to_the_author_once(nxt):
    _, out = with_mixed_anchors(nxt).finish()
    assert out["revise"] is True and out["stashed"] is False
    assert out["lint"] == {
        "abbreviations": 0,
        "time_anchors": 1,
        "details": nxt.p("next", "lint.md"),
        "where": [
            "sealed_case.md: time anchors look mixed in 1 place (references/standards.md, rule 6)"
        ],
    }
    details = read(nxt.p("next", "lint.md"))
    assert '"6 hours ago"' in details and '"day 3"' in details and "Rule 6" in details
    _, out = nxt.finish("--revised")
    assert out["stashed"] is True and out["warnings"][0].startswith(
        "accepted after one revision: sealed_case.md: time"
    )


def test_a_contradicted_key_and_a_judgement_call_share_the_one_revision(nxt):
    _, out = with_abbreviations(nxt.check(questions=1)).finish()
    assert out["revise"] is True and out["contradicted"] == 1 and out["lint"]["abbreviations"] == 2
    _, out = nxt.finish("--revised")
    assert out["stashed"] is True and out["contradicted"] == 1 and len(out["warnings"]) == 1


def test_the_lint_runs_without_a_checker_too(nxt):
    _, out = with_abbreviations(nxt).finish("--no-evidence")
    assert out["revise"] is True and out["stashed"] is False and out["evidence"] == "not checked"
    _, out = nxt.finish("--no-evidence", "--revised")
    assert out["stashed"] is True and out["warnings"]


def test_the_lint_prints_nothing_of_the_content(nxt):
    with_mixed_anchors(with_abbreviations(nxt))
    for extra in ((), ("--revised",)):
        r, _ = nxt.finish(*extra)
        shown = (r.stdout + r.stderr).replace(nxt.path, "")
        for word in ("DOAC", "AKI", "hours ago", "day 3", "SEALED", "Example"):
            assert word not in shown, word


def test_the_authors_check_runs_the_same_lint(nxt):
    with_abbreviations(nxt)
    edit(nxt, "kit_case.md", "## Briefing\n", "")
    r = nxt.run("keys", nxt.p("next"), "--plan", nxt.p("next", "plan.json"), ok=False)
    out = json.loads(r.stdout)
    assert r.returncode == 1 and out["ok"] is False
    assert out["problems"] == [
        "kit_case.md: section 'Briefing' missing (a heading for each: '## Briefing')"
    ]
    assert out["review"] == [
        "sealed_questions.md: 2 abbreviations not spelled out at first use "
        "(references/standards.md, rule 5)"
    ]
    assert out["details"] == nxt.p("next", "lint.md") and "DOAC" not in r.stdout
    # judgement calls alone do not fail the author's check, and a kit not written yet is no problem there
    edit(nxt, "kit_case.md", "## Reading\n", "## Briefing\n## Reading\n")
    os.remove(nxt.p("next", "kit_questions.md"))
    out = nxt.run_json("keys", nxt.p("next"), "--plan", nxt.p("next", "plan.json"))
    assert out["ok"] is True and out["problems"] == [] and len(out["review"]) == 1


# ---------------------------------------------------------------- the heuristics


def shown(questions=None, case=None, bank=None):
    files = {}
    if questions:
        files["sealed_questions.md"] = (
            "<!-- present: questions -->\n%s\n<!-- /present -->\n" % questions
        )
    if case:
        files["sealed_case.md"] = "<!-- present: case -->\n%s\n<!-- /present -->\n" % case
        if bank:
            files["sealed_case.md"] += "<!-- bank -->\n%s\n<!-- /bank -->\n" % bank
    return cme.presented_text(files)


def abbreviations(common=("ECG", "CT"), **blocks):
    return [
        (name, block, token)
        for name, block, token in cme.undefined_abbreviations(shown(**blocks), set(common))
    ]


@pytest.mark.parametrize(
    "text, found",
    [
        ("Raised AKI and MDT.", ["AKI", "MDT"]),
        ("Raised AKI (acute kidney injury).", []),  # expansion in brackets after it
        ("Raised acute kidney injury (AKI).", []),  # in brackets after its expansion
        ("Two ECGs and a CT were normal.", []),  # on the list; a plural s is allowed
        ("Two DOACs were stopped.", ["DOAC"]),
        ("NYHA class III, stage IV disease.", ["NYHA"]),  # Roman numerals are not abbreviations
        ("A 74F with HbA1c 60, pH 7.31, SpO2 91%, T2DM.", []),  # only runs of capitals count
        ("Seen in ED. ED staff gave fluids in ED.", ["ED"]),  # each abbreviation once
        ("An A, a B, an ABCDEFG.", []),  # two to six letters
        ("NT-proBNP was raised.", ["NT"]),
    ],
)
def test_what_counts_as_an_undefined_abbreviation(text, found):
    assert [t for _, _, t in abbreviations(questions=text)] == found


def test_an_abbreviation_is_defined_once_per_session_in_the_order_presented():
    # defined in the questions: fine in the case and the bank
    assert (
        abbreviations(
            questions="Raised acute kidney injury (AKI).", case="AKI again.", bank="AKI 80."
        )
        == []
    )
    # defined only later: the first use is the one that counts
    assert abbreviations(questions="AKI raised.", case="acute kidney injury (AKI)") == [
        ("sealed_questions.md", "questions", "AKI")
    ]
    # the results bank is presented text too
    assert abbreviations(case="A man presents.", bank="INR 1.1; APTT 30 s") == [
        ("sealed_case.md", "bank", "INR"),
        ("sealed_case.md", "bank", "APTT"),
    ]


def test_keys_and_notes_outside_the_blocks_are_not_presented_text():
    files = {
        "sealed_questions.md": "KEY: DKA, treat with FRIII\n<!-- present: questions -->\nQ1. stem\n<!-- /present -->\n"
    }
    assert cme.lint_round(files, kits_required=False)["review"] == []


def anchors(**blocks):
    return [(name, where) for name, where, _, _ in cme.mixed_time_anchors(shown(**blocks))]


@pytest.mark.parametrize(
    "text, mixed",
    [
        (
            "Admitted with fever. On day 3 she became confused. Day 5: rash.",
            False,
        ),  # one anchor: admission
        (
            "Pain started 3 hours ago; he vomited twice since this morning.",
            False,
        ),  # one anchor: now
        ("On day 3 she became confused; her last dose was 6 hours ago.", True),
        ("On the third postoperative day he is breathless since this morning.", True),
        ("Hospital day 2. He felt well yesterday.", True),
        ("POD 2; drain removed two days ago.", True),
        (
            "On day 3 he is febrile. He stopped smoking 10 years ago and had surgery 6 months ago.",
            False,
        ),
        ("Symptoms began two days before admission; on day 2 of admission he worsened.", False),
        ("He takes one tablet a day and was seen a few weeks ago.", False),
    ],
)
def test_what_counts_as_mixed_time_anchors(text, mixed):
    assert bool(anchors(case=text)) is mixed


def test_time_anchors_are_judged_per_question_and_per_case():
    # two questions may each have their own anchor
    assert (
        anchors(
            questions="Question 1\nPain began 3 hours ago.\n\nQuestion 2\nOn day 3 of admission she is confused."
        )
        == []
    )
    assert anchors(
        questions="Q1. Fine.\nQ2. On day 3 the pain that began 2 hours ago returned."
    ) == [("sealed_questions.md", "question 2")]
    # the case and its results bank are one case
    assert anchors(
        case="Chest pain since this morning.", bank="Course: on day 2 he deteriorates."
    ) == [("sealed_case.md", "the case (present block and bank)")]


# ---------------------------------------------------------------- the editable list


def test_the_list_of_common_abbreviations_is_read_from_the_rulebook():
    common = cme.common_abbreviations()
    assert {
        "IV",
        "ECG",
        "CT",
        "MRI",
        "HIV",
        "BP",
        "HR",
        "CRP",
        "ICU",
        "PR",
        "QRS",
        "ST",
        "ESC",
    } <= common
    assert not {"DOAC", "AKI", "ARNI"} & common
    assert cme.STANDARDS_FILE == STANDARDS
    # the engine keeps no second copy of the list
    source = engine_source()
    assert '"ECG"' not in source and "'ECG'" not in source


def test_editing_the_list_in_the_rulebook_changes_what_the_lint_flags(tmp_path):
    rulebook = str(tmp_path / "standards.md")
    with open(rulebook, "w", encoding="utf-8") as fh:
        fh.write(read(STANDARDS).replace("ECG, EEG, CT,", "AKI, EEG, CT,"))
    edited = cme.common_abbreviations(rulebook)
    assert "AKI" in edited and "ECG" not in edited
    files = {
        "sealed_questions.md": "<!-- present: questions -->\nQ1. AKI raised; ECG normal.\n<!-- /present -->\n"
    }
    assert [r["detail"] for r in cme.lint_round(files, kits_required=False)["review"]] == ["AKI"]
    assert [
        r["detail"]
        for r in cme.lint_round(files, kits_required=False, standards=rulebook)["review"]
    ] == ["ECG"]


def test_an_installed_skill_with_an_edited_list_lints_with_it(tmp_path):
    """End to end: the copy of the skill that runs reads the list from its own rulebook."""
    skill = str(tmp_path / "skill")
    shutil.copytree(SKILL, skill, ignore=shutil.ignore_patterns("__pycache__"))
    path = os.path.join(skill, "references", "standards.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(read(STANDARDS).replace("ECG, EEG, CT,", "ECG, EEG, CT, DOAC, AKI,"))
    os.mkdir(str(tmp_path / "work"))
    nxt = with_abbreviations(Next(tmp_path / "work").setup().check())
    assert nxt.finish()[1]["lint"]["abbreviations"] == 2
    r = run_script(os.path.join(skill, "scripts", "cme.py"), ["finish-prepare", "--work", nxt.path])
    out = json.loads(r.stdout)
    assert out["stashed"] is True and out["lint"] == {"abbreviations": 0, "time_anchors": 0}


def test_a_rulebook_without_its_list_is_reported_not_guessed(tmp_path):
    rulebook = str(tmp_path / "standards.md")
    with open(rulebook, "w", encoding="utf-8") as fh:
        fh.write("# no list here\n")
    assert (
        cme.common_abbreviations(rulebook) is None
        and cme.common_abbreviations(str(tmp_path / "none.md")) is None
    )
    files = {
        "sealed_questions.md": "<!-- present: questions -->\nQ1. AKI raised.\n<!-- /present -->\n"
    }
    lint = cme.lint_round(files, kits_required=False, standards=rulebook)
    assert lint["review"] == [] and "could not be read" in lint["notes"][0]


def test_rules_10_and_11_in_rulebook():
    text = Path(os.path.join(SKILL, "references", "standards.md")).read_text(encoding="utf-8")
    assert "## Rule 10. Results the learner did not see" in text
    assert "## Rule 11. Text for the learner speaks plainly" in text
    assert (
        text.index("## Rule 9.")
        < text.index("## Rule 10.")
        < text.index("## Rule 11.")
        < text.index("## The lint")
    )


def test_rule_15_no_pure_recall_mcqs_is_written_once_and_the_checker_flags_it():
    """Issue #204: an MCQ that only recalls a fact is not written; the rule lives beside rule 13
    (the fact becomes a card), where the checker reads it, and the checker's flag rides on the
    `Keys contradicted` count that already sends the author back."""
    text = rule(15).split("## The lint")[0]
    assert "`standards_cards.md`" in text and len(text.split()) < 80
    cards = read(os.path.join(REFERENCES, "standards_cards.md"))
    home = flat(cards.split("## Rule 15. No pure-recall MCQs")[1])
    assert "How to decide" in home and "vignette deleted" in home and "The example" in home
    check = flat(read(os.path.join(REFERENCES, "evidence_check.md")))
    assert "### 1.2 Pure-recall MCQs" in read(os.path.join(REFERENCES, "evidence_check.md"))
    assert "**Note:** Pure recall (rule 15), Q2:" in check
    assert "MCQs flagged pure recall (§1.2)" in check
    revise = flat(read(os.path.join(REFERENCES, "author_revise.md")))
    assert '"Pure recall (rule 15)"' in revise
    assert "rule 15" in flat(read(os.path.join(REFERENCES, "question_design.md")))


def test_ecg_terms_and_societies_need_no_spelling_out():
    cme = load_engine()
    common = cme.common_abbreviations()
    for token in ("PR", "QRS", "ST", "QT", "ESC", "NICE", "INR", "ALT", "MCQ", "IV", "ECG"):
        assert token in common
    for token in ("DOAC", "ARNI"):
        assert token not in common


def test_internal_terms_found_and_clinical_text_passes():
    cme = load_engine()
    assert cme.internal_terms("As rule 7 says, see standards.md and the kit.") == [
        "rule 7",
        "standards.md",
        "kit",
    ]
    assert (
        cme.internal_terms(
            "The authors of ADVOR found less congestion; follow ESC 2021 section 11."
        )
        == []
    )


# Issue #554 item 2: the feedback restates what decides the answer where it uses it, and never
# points the learner back to another place in the message. Made-up text.
POINTERS = [
    ("Switch once the four conditions above are met.", "the four conditions above"),
    ("Both apply here: see above.", "see above"),
    ("As noted earlier, the widget count decides.", "As noted earlier"),
    ("Use the criteria listed above for the switch.", "the criteria listed above"),
    ("The 3 rules below settle it.", "The 3 rules below"),
    ("Treat as above.", "as above"),
    ("The steps given earlier still hold.", "The steps given earlier"),
    # misses the review of #584 found (N2), each now caught
    ("Use the above criteria for the switch.", "the above criteria"),
    ("The aforementioned conditions apply.", "The aforementioned conditions"),
    ("As discussed in the previous section, it decides.", "in the previous section"),
    ("Switch once the four conditions I gave above are met.", "the four conditions I gave above"),
    ("As noted before, the widget count decides.", "As noted before"),
    ("As discussed earlier in this message, it decides.", "As discussed earlier"),
]
CLINICAL = [
    "Treat when the temperature is above 38.5 °C.",
    "A widget count above 4 settles it.",
    "Grade 3 or above needs a second look.",
    "The rash spread above the knee.",
    "The two readings above the threshold came first.",
    "Examplomycin given earlier that day did not help.",
    "Keep the level below 30 and the dose below the maximum.",
    "The pain started two days earlier.",
    "The dermatome above was spared.",
    "Risk factors such as earlier widget failure count.",  # #554: found on the claims bank
    # clinical uses the review of #584 found flagged (N2), and the forms it named as misses that
    # are clinical more often than not: "continue as before" is the same regimen, "refer back to"
    # sends the patient, not the reader
    "The three readings above target came first.",
    "These factors above all decide the dose.",
    "Use the criteria given earlier in pregnancy.",
    "Those features earlier in the course were missed.",
    "Planned as above-knee amputation.",
    "Continue examplomycin as before.",
    "The widget count from before the fall was normal.",
    "Refer back to the referring team.",
    # a figure after the pointer word is a value, whatever comes before it (#584 review, N1)
    "Doses as given above 2 g are rare.",
    "The criteria listed above 38.5 °C apply to adults.",
    # a count before "above" is a pointer only when the sentence or clause ends after it
    "The two readings above ninety came first.",
]


def test_each_pointer_is_named_once():
    assert cme.pointers_back("See above. Then see above. See above.") == ["See above", "see above"]


def test_the_results_bank_is_no_feedback_and_is_not_warned_on(tmp_path):
    bank = tmp_path / "stage2.md"
    bank.write_text("Results as above.\n", encoding="utf-8")
    warnings = []
    cme._sent_text_warnings(None, None, str(bank), warnings)
    assert warnings == []


@pytest.mark.parametrize("text, found", POINTERS)
def test_a_pointer_back_in_the_feedback_is_found(text, found):
    assert cme.pointers_back(text) == [found]


@pytest.mark.parametrize("text", CLINICAL)
def test_clinical_above_below_and_earlier_are_not_pointers(text):
    assert cme.pointers_back(text) == []


def test_save_warns_on_a_pointer_back_in_the_feedback_as_sent(tmp_path):
    sent = tmp_path / "feedback.md"
    sent.write_text("Switch to oral once the four conditions above are met.\n", encoding="utf-8")
    clean = tmp_path / "feedback_questions.md"
    clean.write_text("Switch when the widget count is above 4.\n", encoding="utf-8")
    warnings = []
    cme._sent_text_warnings(str(clean), str(sent), None, warnings)
    assert warnings == [
        "the final feedback as sent points back instead of naming the point (the four conditions "
        "above): feedback_guide.md section 6.3 (rule 11)"
    ]


# ---------------------------------------------------------------- #92: each role can reach the rules it is sent to

# Where each rule's text lives: in the rulebook itself, or in a file of its own that a checker
# reads alone (rules 10 and 11 are written in feedback_guide.md, which binds the feedback).
RULE_HOMES = {
    2: "standards_region.md",
    8: "standards_kits.md",
    10: "feedback_guide.md",
    11: "feedback_guide.md",
    12: "standards_positions.md",
    13: "standards_cards.md",
    14: "standards_basis.md",
    15: "standards_cards.md",
    16: "standards_evidence.md",
}
# What each role reads, as its brief tells it (asserted below), besides the brief itself.
ROLE_READS = {
    "author.md": [
        "standards.md",
        "standards_region.md",
        "standards_kits.md",
        "standards_listening.md",
        "standards_positions.md",
        "standards_basis.md",
        "standards_cards.md",
        "standards_cards_writing.md",
        "standards_evidence.md",
        "case_design.md",
        "question_design.md",
        "case_formats.md",
        "feedback_guide.md",
    ],
    "evidence_check.md": [
        "checker_rules.md",
        "standards_region.md",
        "standards_kits.md",
        "standards_positions.md",
        "standards_cards.md",
        "standards_evidence.md",
        "evidence_rows.md",
    ],
    "tag_check.md": ["checker_rules.md", "standards_region.md"],
    "author_backfill.md": [
        "standards.md",
        "standards_region.md",
        "standards_cards.md",
        "standards_cards_writing.md",
    ],
    "author_claims.md": [
        "author.md",
        "standards.md",
        "standards_kits.md",
        "standards_kits_claims.md",
        "standards_rubric_claims.md",
        "standards_cards.md",
        "standards_lint_claims.md",
        "case_design.md",
    ],
    # claims first (issue #404): the three checks in place of the checker
    "claims_check.md": ["standards_region.md"],
    "solver.md": ["standards_region.md"],
    "item_check.md": ["standards_kits.md", "standards_kits_claims.md", "standards_lint_claims.md"],
}


@pytest.mark.parametrize("brief", sorted(ROLE_READS))
def test_every_rule_a_brief_cites_is_in_a_file_its_role_reads(brief):
    """Issue #92: a brief that sends its role to "rule N" must also send it to the file that holds
    rule N (rule 8.5 and its Listening section in `standards_listening.md` count as rule 8's)."""
    text = flat(read(os.path.join(REFERENCES, brief)))
    reads = ROLE_READS[brief]
    for name in reads:
        assert "`%s`" % name in text, "%s does not send its reader to %s" % (brief, name)
    cited = {int(n) for n in re.findall(r"\brules? (\d+)", text)}
    cited |= {int(last) for last in re.findall(r"\brules? \d+(?:\.\d+)?[–-](\d+)", text)}
    assert cited, brief
    for n in sorted(cited):
        home = RULE_HOMES.get(n, "standards.md")
        assert home in reads, "%s cites rule %d, held in %s, which its reader is not sent to" % (
            brief,
            n,
            home,
        )
