# SPDX-License-Identifier: MIT
"""Issue #466: D-dimer is given in FEU only, and no key turns on converting assay units (rule 3.4).
The lint blocks an assay-unit label the rule bars (DDU) in any file of the round, and sends a
D-dimer value without FEU back to the author once, as a judgement call."""

import json
import os

import pytest

from examples import cme
from test_finish_prepare import Next, edit

STANDARDS = os.path.join(os.path.dirname(cme.STANDARDS_FILE), "standards.md")


def lint(**files):
    return cme.lint_round(files, kits_required=False)


def present(text):
    return "KEY: Q1\n<!-- present: questions -->\n%s\n<!-- /present -->\n" % text


def test_the_rulebook_states_it_once_in_rule_3():
    with open(STANDARDS, encoding="utf-8") as fh:
        text = fh.read()
    rule3 = text.split("## Rule 3.")[1].split("## Rule 4.")[0]
    assert "4. D-dimer in FEU, never DDU" in rule3 and "converting assay units" in rule3
    assert text.count("never DDU") == 1
    assert "FEU" in cme.common_abbreviations()  # "µg/L FEU" needs no spelling out


@pytest.mark.parametrize(
    "name, text",
    [
        ("sealed_questions.md", present("D-dimer 1,100 ng/mL DDU. What next?")),
        ("sealed_questions.md", "Key: the DDU cut-off is half the FEU one\n"),
        ("kit_questions.md", "## Q1\nConvert D-dimer units before comparing.\n"),
        ("sealed_case.md", present("D-Dimer 0.6 µg/mL (DDUs)")),
    ],
)
def test_a_ddu_label_blocks_in_any_file(name, text):
    out = lint(**{name: text})
    found = [p for p in out["blocking"] if "rule 3.4" in p]
    assert found == [
        "%s: 1 assay-unit label rule 3.4 bars; give the value in the unit it names "
        "(references/standards.md)" % name
    ]
    assert "D-dimer" not in found[0] and "DDU" not in found[0]  # names no content


@pytest.mark.parametrize(
    "text, flagged",
    [
        ("D-dimer 0.9 mg/L FEU.", False),
        ("D-dimer (FEU) 0.9 mg/L.", False),
        ("D-dimer 900 µg/L (FEU).", False),
        ("D-dimer 900 µg/L.", True),
        ("D-dimer is raised at 0.9 mg/L; CT next.", True),
        ("D-dimer was not sent. Creatinine 90 µmol/L.", False),
        ("Age-adjusted cut-off: age × 10 µg/L FEU above 50.", False),
        ("No D-dimer. Troponin 40 ng/L.", False),
    ],
)
def test_what_counts_as_a_d_dimer_value_without_feu(text, flagged):
    out = lint(**{"sealed_questions.md": present(text)})
    assert [r["rule"] for r in out["review"] if r["rule"] == 3] == ([3] if flagged else [])
    assert not [p for p in out["blocking"] if "rule 3.4" in p]


def test_the_lint_lines_name_no_content():
    out = lint(**{"sealed_questions.md": present("D-dimer 900 µg/L.")})
    assert cme.lint_lines(out) == [
        "sealed_questions.md: 1 lab value without the unit label rule 3.4 asks for "
        "(references/standards.md)"
    ]
    assert cme.lint_summary(out)["units"] == 1


@pytest.fixture
def nxt(tmp_path):
    return Next(tmp_path).setup().check()


def test_finish_prepare_refuses_ddu_and_sends_a_value_without_feu_back(nxt):
    edit(
        nxt,
        "sealed_questions.md",
        "Q1. Example stem 1. A) one B) two C) three",
        "Q1. Example stem 1, D-dimer 900 µg/L. A) one B) two C) three",
    )
    _, out = nxt.finish()
    assert out["revise"] is True and out["stashed"] is False and out["lint"]["units"] == 1
    with open(nxt.p("next", "lint.md"), encoding="utf-8") as fh:
        assert "Rule 3.4" in fh.read()
    assert "D-dimer" not in json.dumps(out)

    edit(nxt, "sealed_questions.md", "D-dimer 900 µg/L", "D-dimer 450 µg/L DDU")
    r, out = nxt.finish("--revised", ok=False)
    assert r.returncode != 0 and out["ok"] is False and not nxt.stashed()
    assert "rule 3.4" in out["error"] and "DDU" not in out["error"]

    edit(nxt, "sealed_questions.md", "D-dimer 450 µg/L DDU", "D-dimer 900 µg/L FEU")
    _, out = nxt.finish("--revised")
    assert out["stashed"] is True and "units" not in out["lint"]
