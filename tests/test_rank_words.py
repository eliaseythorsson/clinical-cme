# SPDX-License-Identifier: MIT
"""Issue #423 (spec #420): with the plan's `claims_first`, a word of rank or comparison ("main",
"only", "first-line", "best", "always" …) in a sentence whose cited claims' statements do not hold
it is a lint finding: blocking in a key's prose, a warning in a prepared block. Off: nothing.
Text here is synthetic: widgets, never guideline text."""

import os

from examples import cme
from test_claims_checks import checks, cited_round, read, write
from test_finish_prepare import Next

STATEMENTS = {
    "qc1": "Widgets are tuned once a week.",
    "qc2": "Spanners are the first-line tool for a stuck widget.",
    "qc3": "Oil is the only lubricant a widget takes.",
}
ON = {"claims_first": True}


def test_a_rank_word_no_cited_claim_holds_is_found():
    assert cme.rank_beyond("Widgets are always tuned once a week [qc1].", STATEMENTS) == ["always"]
    assert cme.rank_beyond("Spanners are the first line tool [qc2].", STATEMENTS) == []
    assert cme.rank_beyond("Oil is the only lubricant [qc3].", STATEMENTS) == []
    assert cme.rank_beyond("Oil is the best and only lubricant [qc1, qc3].", STATEMENTS) == ["best"]
    # a bound is no rank; a sentence that cites no known claim is the citation lint's
    assert cme.rank_beyond("Tune at least once a week [qc1].", STATEMENTS) == []
    assert cme.rank_beyond("Widgets are mainly tuned [qx9].", STATEMENTS) == []
    assert cme.rank_beyond("Widgets are mainly tuned.", STATEMENTS) == []


def files(key_prose, block):
    sealed = (
        "<!-- key: Q1 -->\ntype: focused\n<!-- /key -->\n%s\n"
        "<!-- present: questions -->\nQ1. A widget hums. What do you do?\n<!-- /present -->\n"
        % key_prose
    )
    kit = "## Q1\n<!-- block: Q1 decisive -->\n%s\n<!-- /block -->\n" % block
    return {"sealed_questions.md": sealed, "kit_questions.md": kit}


def test_blocking_in_a_key_a_warning_in_teaching_nothing_with_the_setting_off():
    round_ = files(
        "Always tune the widget weekly [qc1]. Spanners are first-line [qc2].",
        "Widgets hum. The best widgets are tuned weekly [qc1].\n- Oil is never optional [qc3].",
    )
    blocking, notes = cme.rank_problems(round_, ON, STATEMENTS)
    assert blocking == [
        "sealed_questions.md, key Q1: 1 sentence with a word of rank or comparison (always) that "
        "no claim it cites holds: say no more than the claims, or cite the claim that holds it "
        "(references/standards_lint.md, claims first)"
    ]
    assert len(notes) == 1 and "block Q1 decisive: 2 sentences" in notes[0]
    assert "(best, never)" in notes[0] and "widget" not in notes[0].lower()
    assert cme.rank_problems(round_, {}, STATEMENTS) == ([], [])
    assert cme.rank_problems(round_, ON, {"qc1", "qc2", "qc3"}) == ([], [])  # ids alone
    lint = cme.lint_round(round_, ON, kits_required=False, claims=STATEMENTS)
    assert any("rank or comparison" in b for b in lint["blocking"])
    assert any("rank or comparison" in n for n in lint["notes"])


def test_finish_prepare_stops_on_a_key_and_warns_on_teaching(tmp_path):
    nxt = Next(tmp_path).setup(config=ON)
    folder = nxt.p("next")
    cited_round(folder)
    checks(folder)
    kit = read(folder, "kit_questions.md")
    at = kit.index("<!-- block: Q1 missed -->\n") + len("<!-- block: Q1 missed -->\n")
    write(
        folder, "kit_questions.md", kit[:at] + "Widgets are best tuned weekly [qc1].\n" + kit[at:]
    )
    _, out = nxt.finish()
    assert out["stashed"] is True
    assert any("block Q1 missed: 1 sentence" in w and "(best)" in w for w in out["warnings"])
    # the key's prose: a stop, nothing stashed, the author corrects it
    (tmp_path / "b").mkdir()
    nxt2 = Next(tmp_path / "b").setup(config=ON)
    folder = nxt2.p("next")
    cited_round(folder)
    checks(folder)
    sealed = read(folder, "sealed_questions.md").replace(
        "Tune the widget weekly [qc1].", "Only tune the widget weekly [qc1]."
    )
    write(folder, "sealed_questions.md", sealed)
    _, out = nxt2.finish(ok=False)
    assert cme.STOP_KITS in out["error"] and "key Q1" in out["error"] and "(only)" in out["error"]
    assert not os.path.isfile(nxt2.pub("data", "prepared.json"))


def test_only_before_a_figure_is_no_rank():
    assert cme.rank_beyond("Only 38% of widgets hum [qc1].", STATEMENTS) == []
    assert cme.rank_beyond("Tune only the widget [qc1].", STATEMENTS) == ["only"]


def test_after_the_revision_a_key_rank_word_is_shown_to_the_examiner_never_a_stop(tmp_path):
    """One send-back at most: a key's rank word found at `finish-prepare --revised` is a note and
    a finding of the evidence file (a check line above the key's block), never a stop that would
    send the round back to the author a second time."""
    from test_claims_checks import FAULTS, rechecked

    nxt = Next(tmp_path).setup(config=ON)
    folder = nxt.p("next")
    cited_round(folder)
    checks(folder, **FAULTS)
    _, out = nxt.finish()
    assert out["revise"] is True and out["stashed"] is False  # sent back once
    sealed = read(folder, "sealed_questions.md").replace(
        "Tune the widget weekly [qc1].", "Only tune the widget weekly [qc1]."
    )
    write(folder, "sealed_questions.md", sealed)
    assert any(
        "(only)" in p
        for p in cme.lint_round(
            {"sealed_questions.md": sealed},
            ON,
            kits_required=False,
            claims=cme.folder_claim_statements(folder),
        )["blocking"]
    )
    rechecked(folder)
    _, out = nxt.finish("--revised")
    assert out["stashed"] is True and out["revise"] is False
    assert out["checks"]["findings"].get("overstated") == 1
    assert any("key Q1" in w and "shown to the examiner" in w for w in out["warnings"])
    flags = cme.checks_flags(read(folder, "evidence_questions.md"))
    assert any("Only tune the widget weekly" in f and "(only)" in f for f in flags["Q1 model"])
