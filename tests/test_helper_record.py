# SPDX-License-Identifier: MIT
"""Issue #921: what each helper that prepared a round did (role, why it was started, minutes and
tokens), why the round was sent back, as counts per kind of finding, and how much page text the
helpers were given. Noted while the round is prepared, carried inside the prepared round, filed in
the usage of the round once it is played, and shown by `stats`. The tests run what the assistant runs
and read what is printed, written and published. All text and figures are made up."""

import datetime
import io
import json
import os
import re

import pytest

import examples
from examples import cme
from test_card_check import carded
from test_cards import verdicts
from test_claims_checks import (
    FAULTS,
    checks,
    claim,
    drafted,
    finding,
    jsonl,
    mended,
    rechecked,
)
from test_claims_reread import bank_claim, with_rereads
from test_fetch_source import HTML, Web, fs
from test_figures import FINDING, with_finding
from test_finish_prepare import edit, evidence
from test_guideline_tags import Learner, lines
from test_resume import Round
from test_round_cost import unpacked
from test_turn import DAY, Turns, play
from test_turn_prepare import roles, take_aside, turn

FIRST = {"role": "author", "reason": "first_writing"}
CHECKED = {"role": "checker", "reason": "first_check"}
STAMP = re.compile(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ")
NOON = DAY + "T12:00:00Z"  # what the clock says all through a test: never the machine's own time
STOPPED = """import datetime


class Stopped(datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromisoformat(%r).astimezone(tz).replace(tzinfo=tz)


datetime.datetime = Stopped
""" % NOON.replace("Z", "+00:00")


@pytest.fixture(autouse=True)
def stopped_clock(tmp_path_factory, monkeypatch):
    """The clock stands still, and time passes by `later` alone: the seconds the calls themselves
    take on a slow machine were counted too, and made 12.0 minutes 12.1. For an engine call in this
    process, and for one that is a process of its own (CME_TEST_SUBPROCESS=1), which runs
    `sitecustomize` as it starts."""
    folder = tmp_path_factory.mktemp("clock")
    (folder / "sitecustomize.py").write_text(STOPPED, encoding="utf-8")
    before = os.environ.get("PYTHONPATH")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(folder)] + ([before] if before else [])))
    monkeypatch.setattr(datetime, "datetime", datetime.datetime)  # put back after the test
    exec(STOPPED, {})


def later(w, minutes):
    """`minutes` pass: what the preparation noted so far was noted that much earlier."""
    path = w.p("next", cme.PREP_COST_FILE)
    with open(path, encoding="utf-8") as fh:
        text = fh.read()

    def earlier(m):
        t = cme.parse_stamp(m.group(0)) - cme.dt.timedelta(minutes=minutes)
        return t.isoformat().replace("+00:00", "Z")

    with open(path, "w", encoding="utf-8") as fh:
        fh.write(STAMP.sub(earlier, text))


def figures(*pairs):
    out = []
    for p in pairs:
        out += ["--helper-tokens", p]
    return out


def ids(out):
    return [h["id"] for h in out["next"].get("helpers") or []]


def cost(w):
    return unpacked(w)["plan"]["prepared"]["cost"]


def fetched(*reads):
    """`network.jsonl` as helpers write it: (who, the reader's first line)."""
    return "".join(json.dumps({"who": who, "line": line}) + "\n" for who, line in reads)


# ---- one entry a helper


@pytest.fixture
def learner(tmp_path):
    return Learner(tmp_path / "w").setup(tmp_path)


@pytest.mark.parametrize("process", [None, True])  # as the suite runs, and as a real process
def test_the_engine_reads_the_stopped_clock(learner, process):
    learner.process = process
    turn(learner, "--store", learner.store())
    noted = learner.read_json("next", cme.PREP_COST_FILE)
    assert [noted["began"]] + [e["at"] for e in noted["asked"].values()] == [NOON, NOON]
    assert cme.now_ts() == NOON


def written(w, tags=None):
    """The author's files and the checkers', the checkers' taken aside: (what they will write)."""
    w.draft(tags or lines(w.listed()))
    names = [n for n in os.listdir(w.p("next")) if n.startswith("tag_results_")]
    return take_aside(w, ["evidence_questions.md", "evidence_case.md"] + names)


def put(w, kept):
    for name, text in kept.items():
        w.write(os.path.join("next", name), text)


def test_an_overnight_preparation_keeps_one_entry_a_helper_beside_the_totals(learner):
    author = turn(learner, "--store", learner.store())
    kept = written(learner)
    later(learner, 12)
    out = turn(learner, *figures(ids(author)[0] + "=300000"))
    assert out["phase"] == "prepare_checking"
    first, second, tags = ids(out)
    later(learner, 7)
    put(learner, {n: t for n, t in kept.items() if n != "evidence_case.md"})
    # two checkers at once: one done, the other still at work, listed again under its own id
    again = turn(learner, *figures(first + "=90000", tags + "=20000,150000"))
    assert ids(again) == [second]
    later(learner, 3)
    put(learner, kept)
    # the last helper's tokens come with the very call that packs the round
    done = turn(learner, *figures(second + "=80000"))
    assert done["phase"] == "prepared"
    assert cost(learner) == {
        "minutes": 22,
        "helpers": 4,
        "tokens": 490000,
        "by_helper": [
            dict(FIRST, minutes=12.0, tokens=300000),
            dict(CHECKED, minutes=7.0, tokens=90000),
            dict(CHECKED, minutes=10.0, tokens=80000),
            # the app's own time, in milliseconds, in place of the calls'
            {"role": "tag_checker", "reason": "first_check", "minutes": 2.5, "tokens": 20000},
        ],
        "sent_back": {},
    }


def test_a_figure_the_app_does_not_give_is_blank_never_zero(learner):
    out = turn(learner, "--store", learner.store())
    kept = written(learner)
    later(learner, 5)
    turn(learner, *figures(ids(out)[0] + "=,90000"))  # its time alone
    put(learner, kept)
    later(learner, 5)
    assert turn(learner)["phase"] == "prepared"
    got = cost(learner)
    assert "tokens" not in got and "helpers" not in got  # the totals, as before
    assert got["by_helper"] == [
        dict(FIRST, minutes=1.5),
        CHECKED,
        CHECKED,
        {"role": "tag_checker", "reason": "first_check"},
    ]


def test_a_call_repeated_changes_nothing_and_a_figure_corrected_keeps_its_time(learner):
    out = turn(learner, "--store", learner.store())
    later(learner, 4)
    turn(learner)  # run again while the author writes: asked for once
    kept = written(learner)
    later(learner, 6)
    author = ids(out)[0]
    checking = turn(learner, *figures(author + "=300000"))
    later(learner, 9)
    assert ids(turn(learner, *figures(author + "=310000"))) == ids(checking)
    put(learner, kept)
    turn(learner)
    got = cost(learner)["by_helper"]
    assert len(got) == 4 and got[0] == dict(FIRST, minutes=10.0, tokens=310000)


def test_the_questions_checked_while_the_case_is_written_have_an_entry_each(learner):
    """The round written in two steps: the checker of the questions is listed on three calls, and
    reports after the author who was asked for with it."""
    author = ids(turn(learner, "--store", learner.store()))[0]
    kept = written(learner)
    case = take_aside(learner, ["sealed_case.md", "kit_case.md"])
    later(learner, 10)
    both = turn(learner, *figures(author + "=300000"))
    assert [h.get("go_on") for h in both["next"]["helpers"]] == [True, None]
    second, early = ids(both)
    later(learner, 5)
    put(learner, case)
    out = turn(learner, *figures(second + "=350000"))
    assert ids(out)[0] == early
    later(learner, 2)
    put(learner, kept)
    turn(learner, *figures(*("%s=%d000" % (i, n) for n, i in enumerate(ids(out), 50))))
    assert cost(learner)["by_helper"] == [
        dict(FIRST, minutes=10.0, tokens=300000),
        dict(FIRST, minutes=5.0, tokens=350000),
        dict(CHECKED, minutes=7.0, tokens=50000),
        dict(CHECKED, minutes=2.0, tokens=51000),
        {"role": "tag_checker", "reason": "first_check", "minutes": 2.0, "tokens": 52000},
    ]


def test_a_round_sent_back_names_the_revision_the_re_check_and_the_kinds_of_fault(learner):
    start = turn(learner, "--store", learner.store())
    item = learner.read_json("next", "plan.json")["tag_checks"]["items"][0]
    rest = [t for t in learner.listed() if t != item]
    learner.draft(lines([item], "superseded", item + " NEW") + lines(rest))
    learner.write(os.path.join("next", "evidence_case.md"), evidence(0, claims=3, not_verified=3))
    back = turn(learner, *figures(ids(start)[0] + "=300000"))
    assert roles(back["next"])[0][0] == "checker"
    checker, author = ids(back)
    later(learner, 8)
    done = turn(learner, *figures(checker + "=70000", author + "=200000"))  # both in one call
    assert done["phase"] == "prepared"
    got = cost(learner)
    assert got["by_helper"][1:] == [
        {"role": "checker", "reason": "recheck", "minutes": 8.0, "tokens": 70000},
        {"role": "author", "reason": "revision", "minutes": 8.0, "tokens": 200000},
    ]
    assert got["sent_back"] == {"claim_not_verified": 3, "guideline_tag": 1}
    assert "settled" not in got


def test_claims_first_counts_each_kind_and_what_was_settled_without_the_author(tmp_path):
    w = drafted(tmp_path)
    path = w.p("next", "kit_questions.md")
    with open(path, encoding="utf-8") as fh:
        kit = fh.read()
    head = "<!-- block: Q2 teach -->\n"
    assert head in kit
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(kit.replace(head, head + "A widget always hums [qc1].\n"))
    check = turn(w)
    checks(w.p("next"), **FAULTS)
    back = turn(w, *figures(ids(check)[0] + "=150000"))
    assert back["phase"] == "prepare_revising"
    mended(w.p("next"))
    again = turn(w, *figures(ids(back)[0] + "=250000"))
    rechecked(
        w.p("next"),
        findings={
            "questions": [
                dict(
                    finding("unsupported", "Q2 teach", "A widget always hums."),
                    item="Q2",
                    narrowed="A widget hums [qc1].",
                )
            ]
        },
    )
    assert turn(w, *figures(ids(again)[0] + "=60000"))["phase"] == "prepared"
    got = cost(w)
    assert [(e["role"], e["reason"]) for e in got["by_helper"]] == [
        ("author", "first_writing"),
        ("checker", "first_check"),
        ("author", "revision"),
        ("checker", "recheck"),
    ]
    assert got["sent_back"] == {"claim_changed": 1, "overstated": 1, "second_answer": 1}
    assert got["settled"] == 1  # the sentence the engine narrowed after the re-check


def test_a_changed_claim_under_a_key_is_one_fault_and_nothing_is_said_of_settling(tmp_path):
    w = drafted(tmp_path)
    turn(w)
    checks(w.p("next"), verdicts={"qc1": "changed", "cc1": "overstated"})
    assert turn(w)["phase"] == "prepare_revising"
    turn(w)
    rechecked(w.p("next"))
    turn(w)
    assert cost(w)["sent_back"] == {"claim_changed": 1, "claim_overstated": 1}


def test_a_round_without_a_fault_did_not_go_back_and_had_nothing_to_settle(tmp_path):
    """Claims first, a fault is settled without the author at the first check too (#925), so the count
    is there, and nought, where that check found none; a round with no such check says nothing of it
    (above)."""
    w = drafted(tmp_path)
    turn(w)
    checks(w.p("next"))
    assert turn(w)["phase"] == "prepared"
    assert cost(w)["sent_back"] == {} and cost(w)["settled"] == 0


def no_guideline_named(w):
    """The kits mended: their cards say that they rest on no guideline."""
    for kit in ("kit_questions.md", "kit_case.md"):
        with open(w.p("next", kit), encoding="utf-8") as fh:
            text = fh.read()
        text = re.sub(r"^(fact: .*\n)", r"\1guideline: none\n", text, flags=re.M)
        w.write(os.path.join("next", kit), text)


def cards_without_a_verdict(w):
    """A card an item, the first of each part with no verdict of the checker."""
    carded(w, checked=lambda facts: verdicts(*facts[1:]))
    no_guideline_named(w)


def problems(out):
    """How many faults the call names to the author."""
    said = out["next"]["helpers"][0]["brief"].split("Problems: ")[1].split(". Nothing was")[0]
    return said.replace("; write ", " ").count("; ") + 1  # one fault's own semicolon


def test_faults_that_stop_twice_are_counted_each_time_and_a_call_repeated_is_not(learner):
    author = ids(turn(learner, "--store", learner.store()))[0]
    learner.draft(lines(learner.listed()))
    edit(learner, "sealed_case.md", "setting: ward\n", "")
    edit(learner, "sealed_case.md", "patient: ", "patent: ")
    one = turn(learner, *figures(author + "=1000"))
    assert ids(turn(learner)) == ids(one)
    edit(learner, "sealed_case.md", "patent: ", "patient: ")
    two = turn(learner, *figures(ids(one)[0] + "=2000"))
    turn(learner)
    assert problems(one) > problems(two) > 0
    edit(learner, "sealed_case.md", "patient: ", "setting: ward\npatient: ")
    assert turn(learner)["phase"] == "prepared"
    got = cost(learner)
    assert got["sent_back"] == {"key_header": problems(one) + problems(two)}
    assert [e["reason"] for e in got["by_helper"]] == ["first_writing", "revision", "revision"]


def test_the_same_faults_after_a_change_that_mended_nothing_count_again(learner):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    edit(learner, "sealed_case.md", "setting: ward\n", "")
    one = turn(learner)
    in_the_case(learner, "A line more.")
    turn(learner)
    edit(learner, "sealed_case.md", "patient: ", "setting: ward\npatient: ")
    turn(learner)
    assert cost(learner)["sent_back"] == {"key_header": 2 * problems(one)}


def test_only_the_claims_that_sent_the_round_back_are_counted(learner):
    """Three of twelve not verified is within what is accepted: the one given up untried is not."""
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    text = evidence(0, claims=12, not_verified=3)
    text = re.sub(r"\*\*Tried:.*\n", "", text, count=1)
    learner.write(os.path.join("next", "evidence_case.md"), text)
    assert turn(learner)["phase"] == "prepare_revising"
    turn(learner)
    assert cost(learner)["sent_back"] == {"claim_not_verified": 1}


def test_a_bank_claim_both_parts_cite_is_one_fault(tmp_path):
    w = drafted(tmp_path)
    turn(w)
    with_rereads(w.p("next"), [bank_claim("ab-1")])  # as if the bank had given it
    job = w.read_json("work.json")
    job[cme.ENGINE_FILES]["claims_plan.json"] = cme.file_sha(w.p("next", "claims_plan.json"))
    w.write("work.json", job)
    for kit in ("kit_questions.md", "kit_case.md"):
        with open(w.p("next", kit), encoding="utf-8") as fh:
            text = fh.read()
        w.write(os.path.join("next", kit), re.sub(r"\[(qc1|cc1)\]", r"[\1, ab-1]", text))
    checks(w.p("next"))
    for part in ("questions", "case"):
        with open(w.p("next", "claims_verdicts_%s.jsonl" % part), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"id": "ab-1", "verdict": "changed", "says": "otherwise"}) + "\n")
    assert turn(w)["phase"] == "prepare_revising"
    turn(w)
    rechecked(w.p("next"))
    turn(w)
    assert cost(w)["sent_back"] == {"claim_changed": 1}


def test_a_claim_changed_after_it_was_read_is_counted_as_unread(tmp_path):
    w = drafted(tmp_path)
    turn(w)
    checks(w.p("next"))
    path = os.path.join("next", "claims_questions.jsonl")
    w.write(path, jsonl([claim("qc1", statement="Widgets are tuned by night."), claim("qc2")]))
    assert turn(w)["phase"] == "prepare_revising"
    turn(w)
    rechecked(w.p("next"))
    turn(w)
    assert cost(w)["sent_back"] == {"claim_unread": 1}


def test_kits_not_whole_are_counted(learner):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    carded(learner)
    assert turn(learner)["phase"] == "prepare_finishing"
    no_guideline_named(learner)
    assert turn(learner)["phase"] == "prepared"
    assert cost(learner)["sent_back"] == {"kit": 1}


def a_judgement_in_a_blank(w):
    """The case's one card asks for a judgement in its blank."""
    carded(w)
    no_guideline_named(w)
    with open(w.p("next", "kit_case.md"), encoding="utf-8") as fh:
        text = fh.read()
    text, n = re.subn(r"\{\{c1::.*?\}\}", "{{c1::when appropriate}}", text, count=1)
    assert n == 1
    w.write(os.path.join("next", "kit_case.md"), text)


def in_the_case(w, text):
    edit(w, "sealed_case.md", "<!-- present: case -->\n", "<!-- present: case -->\n%s\n" % text)


@pytest.mark.parametrize(
    "plant, kinds",
    [
        (cards_without_a_verdict, {"card": 2}),
        (a_judgement_in_a_blank, {"judgement_card": 1}),
        (lambda w: with_finding(w, figure="", finding=FINDING), {"figure": 1}),
        (lambda w: in_the_case(w, "D-dimer 0.8 mg/L."), {"unit": 1}),
        (lambda w: in_the_case(w, "The QXZ was high."), {"abbreviation": 1}),
        (
            lambda w: w.write(os.path.join("next", "evidence_case.md"), evidence(2)),
            {"key_contradicted": 2},
        ),
    ],
)
def test_each_kind_of_fault_is_counted_under_its_own_name(learner, plant, kinds):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    plant(learner)
    assert turn(learner)["phase"] == "prepare_revising"
    turn(learner)
    assert cost(learner)["sent_back"] == kinds


def test_a_repeated_claim_id_and_a_claim_not_read_are_counted_by_kind(tmp_path):
    w = drafted(tmp_path)
    turn(w)
    checks(w.p("next"))
    path = w.p("next", "claims_questions.jsonl")
    with open(path, encoding="utf-8") as fh:
        row = json.loads(fh.readline())
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(row, statement="Widgets are tuned by night.")) + "\n")
    assert turn(w)["phase"] == "prepare_revising"
    assert w.read_json("next", cme.PREP_COST_FILE)["sent_back"] == {"claim_clash": 1}


def test_key_headers_sent_back_are_a_revision_and_counted(learner):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    edit(learner, "sealed_case.md", "setting: ward\n", "")
    turn(learner)
    turn(
        learner
    )  # the call repeated: its two faults (another key lacks its sub-topic) counted once
    edit(learner, "sealed_case.md", "patient: ", "setting: ward\npatient: ")
    assert turn(learner)["phase"] == "prepared"
    got = cost(learner)
    assert got["sent_back"] == {"key_header": 2}
    assert got["by_helper"] == [FIRST, {"role": "author", "reason": "revision"}]


# ---- a helper started anew


def test_a_checker_started_once_more_is_a_retry_with_an_id_of_its_own(learner):
    turn(learner, "--store", learner.store())
    kept = written(learner)
    out = turn(learner)
    first = ids(out)[0]
    put(learner, dict(kept, **{"evidence_questions.md": "nothing checked\n"}))
    once = turn(learner, *figures(first + "=90000"))
    assert ids(once) == [first + ".2"]
    assert ids(turn(learner, *figures(first + "=90000"))) == [first + ".2"]  # the call repeated
    later(learner, 6)
    put(learner, kept)
    assert turn(learner, *figures(first + ".2=40000"))["phase"] == "prepared"
    got = cost(learner)
    assert (got["helpers"], got["tokens"]) == (2, 130000)
    assert got["by_helper"][-1] == {
        "role": "checker",
        "reason": "retry",
        "minutes": 6.0,
        "tokens": 40000,
    }
    assert [e["reason"] for e in got["by_helper"]].count("retry") == 1


def test_a_helper_started_anew_by_the_assistant_is_a_retry_and_its_unknown_start_stays_blank(
    learner,
):
    out = turn(learner, "--store", learner.store())
    author = ids(out)[0]
    kept = written(learner)
    later(learner, 9)
    turn(learner, *figures(author + ".2=50000"))  # started by itself: no call asked for it
    put(learner, kept)
    turn(learner)
    assert cost(learner)["by_helper"][0] == FIRST  # the one that stopped: no figure came
    assert cost(learner)["by_helper"][-1] == {
        "role": "author",
        "reason": "retry",
        "tokens": 50000,
    }


def test_a_checker_listed_again_before_any_figure_came_is_no_second_entry(learner):
    """Its file is half written: it may still be at work, or have stopped. No figure tells which."""
    turn(learner, "--store", learner.store())
    kept = written(learner)
    first = ids(turn(learner))[0]
    put(learner, dict(kept, **{"evidence_questions.md": "half of it\n"}))
    assert ids(turn(learner)) == [first]
    later(learner, 6)
    put(learner, kept)
    turn(learner, *figures(first + "=40000"))
    got = cost(learner)["by_helper"]
    assert [e["reason"] for e in got] == ["first_writing"] + ["first_check"] * 3
    assert got[1] == dict(CHECKED, minutes=6.0, tokens=40000)


def test_a_helper_listed_again_and_then_started_anew_is_timed_from_that_call(learner):
    author = ids(turn(learner, "--store", learner.store()))[0]
    later(learner, 30)
    assert ids(turn(learner)) == [author]  # it stopped: nothing written, no figure
    kept = written(learner)
    later(learner, 8)
    turn(learner, *figures(author + ".2=50000"))
    put(learner, kept)
    turn(learner)
    want = {"role": "author", "reason": "retry", "minutes": 8.0, "tokens": 50000}
    assert cost(learner)["by_helper"][-1] == want


@pytest.mark.parametrize("figure", ["1000", ",1000"])
def test_an_author_asked_for_again_after_it_reported_is_a_retry(learner, figure):
    author = ids(turn(learner, "--store", learner.store()))[0]
    again = turn(learner, *figures(author + "=" + figure))  # it reported and wrote nothing
    assert ids(again) == [author + ".2"]
    kept = written(learner)
    later(learner, 5)
    turn(learner, *figures(author + ".2=300000"))
    put(learner, kept)
    turn(learner)
    assert cost(learner)["by_helper"][1] == dict(FIRST, reason="retry", minutes=5.0, tokens=300000)


CHECKS_DONE = ("claims_verdicts_%s.jsonl", "item_check_%s.jsonl", "solver_%s.jsonl")


def half_checked(w):
    """The round's checker has written what it solved blind, and no more: (its first id, the rest)."""
    first = ids(turn(w))
    checks(w.p("next"))
    names = [n % p for n in CHECKS_DONE[:2] for p in ("questions", "case")]
    return first[0], take_aside(w, names)


@pytest.mark.parametrize("which", [0, 1, 2])
def test_a_round_checker_listed_again_while_it_works_stays_one_entry_under_any_id_printed(
    tmp_path, which
):
    w = drafted(tmp_path)
    first, rest = half_checked(w)
    printed = [first]
    later(w, 3)
    printed += ids(turn(w))  # called too early: fewer steps are left, another brief
    put(w, {n: t for n, t in rest.items() if n.startswith("claims_")})
    later(w, 4)
    printed += ids(turn(w))  # and once more
    put(w, rest)
    later(w, 5)
    assert turn(w, *figures(printed[which] + "=150000"))["phase"] == "prepared"
    got = cost(w)
    assert (got["helpers"], got["tokens"]) == (1, 150000)
    assert got["by_helper"] == [FIRST, dict(CHECKED, minutes=12.0, tokens=150000)]


@pytest.mark.parametrize("reported", [True, False])
def test_a_round_checker_started_anew_is_a_retry_with_its_own_figures(tmp_path, reported):
    w = drafted(tmp_path)
    first, rest = half_checked(w)
    later(w, 3)
    out = turn(w, *(figures(first + "=90000") if reported else ()))
    if reported:  # it had ended: what is listed now is another
        assert ids(out) == [first + ".2"]
        assert ids(turn(w)) == [first + ".2"]
    later(w, 6)
    put(w, rest)
    # one that stopped without a figure: the assistant says so by the id it gives the new one
    turn(w, *figures(first + ".2=60000"))
    one = dict(CHECKED, minutes=3.0, tokens=90000) if reported else CHECKED
    assert cost(w)["by_helper"] == [
        FIRST,
        one,
        dict(CHECKED, reason="retry", minutes=6.0, tokens=60000),
    ]


# ---- after a close, and into the session entry


def next_round(t, **evid):
    """The round written and checked in next/ of a job whose round was just closed."""
    st = t.read_json("publish", "data", "state.json")
    for name, text in examples.sealed_files(st, t.read_json("next", "plan.json")).items():
        t.write(os.path.join("next", name), text)
    return evidence(0)


@pytest.mark.parametrize("late", ["77000", "77000,60000", ",60000"])
def test_after_a_close_the_new_rounds_record_holds_its_own_helpers_alone_and_is_filed_when_played(
    tmp_path, late
):
    t = Turns(tmp_path / "w")
    os.makedirs(t.path)
    t.page = False
    t.setup()
    play(t)
    t.publish()
    t.write("network.jsonl", fetched(("checker", "read: www.who.int text/html 9999")))
    author = turn(t, today=None)
    ev = next_round(t)
    later(t, 11)
    # the played round's own checker reports late, in the same call as the new round's author
    late = "case:checker:0a1b2c3d=" + late
    check = turn(t, *figures(late, ids(author)[0] + "=200000"), today=None)
    t.write(os.path.join("next", "evidence_questions.md"), ev)
    t.write(
        os.path.join("next", "network.jsonl"),
        fetched(("checker", "read: www.who.int text/html 5000 (cut at 2000)")),
    )
    later(t, 4)
    out = turn(t, *figures(ids(check)[0] + "=60000"), today=None)
    assert out["phase"] == "prepared"
    want = {
        "minutes": 15,
        "helpers": 2,
        "tokens": 260000,
        "by_helper": [
            dict(FIRST, minutes=11.0, tokens=200000),
            dict(CHECKED, minutes=4.0, tokens=60000),
        ],
        "sent_back": {},
        "page_text": {"reads": 1, "held": 5000, "printed": 2000},
    }
    assert cost(t) == want
    # the round just played does not take them: it was written at the session
    t.run_json("usage-note", "--work", t.path)
    t.publish()
    st = t.read_ledger()
    assert "prepared" not in st["sessions"][-1]["usage"]
    t.forget_job()
    r = Round(t)
    began = r.begin()
    assert began["next"]["keep"]["prepared"]["used"] is True
    outs, out = [began], began
    while out is not None:
        out = r.step(out)
        outs.append(out)
    # nothing of it is said in the conversation while the round is played
    for word in ("by_helper", "sent_back", "page_text", "first_writing", "260000"):
        assert word not in json.dumps(outs)
    t.publish()
    sess = t.read_ledger()["sessions"][-1]
    assert sess["id"] == "S0002" and sess["usage"]["prepared"] == want
    assert t.run_json("validate", t.store("data", "state.json"))["ok"] is True


# ---- blind


def test_the_record_and_all_that_is_printed_name_nothing_of_the_round(tmp_path):
    w = drafted(tmp_path)
    outs = [turn(w)]
    checks(w.p("next"), **FAULTS)
    w.write(
        os.path.join("next", "network.jsonl"),
        fetched(("checker", "read: www.who.int text/html 5000")),
    )
    outs.append(turn(w, *figures(ids(outs[-1])[0] + "=150000")))
    outs.append(turn(w, *figures(ids(outs[-1])[0] + "=,60000")))
    rechecked(w.p("next"))
    outs.append(turn(w))
    got = cost(w)
    plan = unpacked(w)["plan"]
    words = [str(v) for it in plan["items"] for v in it.values() if isinstance(v, str)]
    words = [v for v in words if len(v) > 3 and v not in ("case", "focused")]
    text = json.dumps(got)
    for word in words + ["Q1", "qc1", "idget", "who.int", ".md", "/", "preparation:", "claims_"]:
        assert word not in text, word
    names = set(cme.HELPER_ROLES + cme.HELPER_REASONS + cme.SENT_BACK_KINDS)
    names |= set(["minutes", "helpers", "tokens", "by_helper", "sent_back", "settled", "page_text"])
    names |= set(["role", "reason", "reads", "held", "printed", "not_counted"])
    names |= {"demands", *cme.PREP_DEMANDS}  # what became of what the round asks for (#940)
    assert set(re.findall(r'"([^"]*)"', text)) <= names
    # the conversation is shown no more than before: no record, no count of page text
    for word in ("by_helper", "sent_back", "page_text", "first_writing", "150000"):
        assert word not in json.dumps(outs), word


# ---- how much page text


def test_the_page_text_counts_what_helpers_were_given_and_says_what_is_not_known(learner):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    learner.write(
        os.path.join("next", "network.jsonl"),
        fetched(
            ("author", "read: www.who.int text/html 6000 pmid 123"),
            ("checker", "read: www.who.int application/pdf 9000 (12 pages) (cut at 4000)"),
            ("checker", "read: www.who.int application/pdf 8000 (12 pages) (to a file)"),
            ("examiner", "read: www.who.int text/html 700"),  # no helper
            ("checker", "not reached: www.who.int status 404"),
        )
        + json.dumps(
            {"who": "checker", "tool": "web_fetch", "host": "www.who.int", "outcome": "ok"}
        )
        + "\n",
    )
    assert turn(learner)["phase"] == "prepared"
    assert cost(learner)["page_text"] == {
        "reads": 4,
        "held": 15000,
        "printed": 10000,
        "not_counted": 2,
    }
    # the network log, with the two figures beside each other, the same page read twice in one row
    log = learner.read_json("publish", "data", "state.json")["network"]["log"]
    chars = sorted(r[7:] for r in log if len(r) == 11 and r[3] != "examiner")
    assert chars == [["ok", 1, 6000, 6000], ["ok", 1, 8000, None], ["ok", 1, 9000, 4000]]
    assert sum(1 for r in log if len(r) == 9) == 2  # no figure: as such a row always was


def test_a_plan_made_anew_leaves_the_pages_read_for_the_one_before(learner):
    turn(learner, "--store", learner.store())
    path = os.path.join("next", "network.jsonl")
    learner.write(path, fetched(("author", "read: www.who.int text/html 5000")))
    learner.run_json(
        "--today", "2026-11-27", "settings", "--work", learner.path, "--config", '{"mcqs": 2}'
    )
    assert turn(learner)["next"]["result"]["mcqs"] == 2  # planned anew
    learner.draft(lines(learner.listed()))
    with open(learner.p(path), "a", encoding="utf-8") as fh:
        fh.write(fetched(("author", "read: www.who.int text/html 40 (to a file)")))
    turn(learner)
    # the one page went to a file: what of it was read is not known, so no sum is given
    assert cost(learner)["page_text"] == {"reads": 1, "not_counted": 1}


def test_the_readers_line_gives_both_figures_and_says_when_nothing_was_printed(tmp_path):
    url = "https://www.who.int/x"
    page = Web({url: (200, HTML, b"<p>" + b"word " * 100 + b"</p>")})

    def first(*argv):
        out = io.StringIO()
        assert fs.main([url] + list(argv), out, {}, page) == fs.EXIT_READ
        return out.getvalue().split("\n", 1)

    line, text = first("--find", "word")
    assert cme.fetch_chars({"line": line}) == (499, len(text) - 1), line
    for argv, printed in (((), 499), (("--max-chars", "20"), 20), (("--out", None), None)):
        argv = [a or str(tmp_path / "page.txt") for a in argv]
        line, text = first(*argv)
        row = cme.fetch_chars({"who": "checker", "line": line})
        assert row == (499, printed), line
        if printed is not None:
            assert len(text) == printed + 1  # what it printed, and the line's end


def test_a_page_read_by_section_counts_what_was_printed_of_it_and_a_kept_look_is_no_fetch(learner):
    """#927: the characters printed against the characters of the page; a further look at the
    reader's own copy asks no website, so it adds what it printed and no page."""
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    learner.write(
        os.path.join("next", "network.jsonl"),
        fetched(
            ("author", "read: www.who.int text/html 90000 (printed 7000)"),
            ("author", "read: www.who.int text/html 90000 (kept) (printed 3000)"),
            ("checker", "read: www.who.int application/pdf 50000 (12 pages) (printed 9000)"),
            ("checker", "read: www.who.int application/pdf 50000 (12 pages) (kept) (to a file)"),
            (
                "checker",
                "read: www.cdc.gov text/html 800 (kept) (printed 100)",
            ),  # its fetch: before
        ),
    )
    assert turn(learner)["phase"] == "prepared"
    assert cost(learner)["page_text"] == {"reads": 2, "held": 140000, "printed": 19100}
    log = learner.read_json("publish", "data", "state.json")["network"]["log"]
    rows = sorted(r[6:] for r in log if r[3] != "examiner")
    assert rows == [
        ["www.who.int", "ok", 1, 50000, 9000],
        ["www.who.int", "ok", 1, 90000, 10000],
    ]


def test_an_older_network_log_loads_and_goes_on_beside_new_rows(tmp_path):
    w = Learner(tmp_path / "w").setup(tmp_path)
    st = w.read_ledger()
    old = ["j.1", DAY, None, "checker", "prepare", "shell", "www.who.int", "ok", 2]
    odd = old[:6] + ["www.cdc.gov", "ok", 1, "many", 5]
    st["network"] = {"log": [old, odd], "declined": []}
    w.write_ledger(st)
    w.open(today=DAY)
    w.write(
        "network.jsonl", fetched(*[("checker", "read: www.who.int text/html 5000 (cut at 50)")] * 2)
    )
    w.run_json("--today", DAY, "network", "--work", w.path, "--add")
    log = w.read_json("publish", "data", "state.json")["network"]["log"]
    assert log[0] == old and log[1][7:] == ["ok", 2, 10000, 100] and len(log) == 2
    sites = w.run_json("network", "--work", w.path)["sites"]
    assert sum(s["ok"] for s in sites.values()) == 4


# ---- rounds as they were


def test_a_preparation_without_helpers_has_no_entries(tmp_path):
    w = Learner(tmp_path / "w").setup(tmp_path, config={"helpers": False})
    turn(w, "--store", w.store())
    w.draft(lines(w.listed()))
    assert turn(w)["phase"] == "prepared"
    assert set(cost(w)) == {"minutes", "sent_back"}


def test_a_preparation_begun_by_the_version_before_ends_as_it_did(learner):
    turn(learner, "--store", learner.store())
    learner.write(
        os.path.join("next", cme.PREP_COST_FILE),
        json.dumps({"began": cme.now_ts(), "helpers": {"preparation:author:a1": 5}}),
    )
    learner.draft(lines(learner.listed()))
    assert turn(learner)["phase"] == "prepared"
    got = cost(learner)
    assert (got["helpers"], got["tokens"]) == (1, 5)
    assert got["by_helper"] == [{"role": "author", "tokens": 5}]  # why it was started: not known
    assert "sent_back" not in got


def ledger_with(tmp_path, *prepared):
    w = Learner(tmp_path / "w").setup(tmp_path)
    st = w.read_ledger()
    st["sessions"] = [
        {"id": "S%04d" % i, "date": "2026-11-%02d" % i, "items": [], "usage": {"prepared": p}}
        for i, p in enumerate(prepared, 1)
    ]
    st["next_id"] = "S%04d" % (len(prepared) + 1)
    w.write_ledger(st)
    w.open(today=DAY)
    return w


OLD = {"minutes": 32, "helpers": 3, "tokens": 700000}


def test_an_older_record_validates_and_the_new_fields_are_accepted(tmp_path):
    new = dict(
        OLD,
        by_helper=[dict(FIRST, minutes=12.5, tokens=5), {"role": "checker"}, {}],
        sent_back={"overstated": 2},
        settled=0,
        page_text={"reads": 2, "held": 10, "printed": 5, "not_counted": 1},
    )
    w = ledger_with(tmp_path, OLD, new, {"minutes": 1})
    assert w.run_json("validate", w.store("data", "state.json"))["ok"] is True


@pytest.mark.parametrize(
    "bad, said",
    [
        ({"by_helper": {}}, "by_helper is not a list"),
        ({"by_helper": ["author"]}, "by_helper[0] is not an object"),
        ({"by_helper": [{"role": "poet"}]}, "by_helper[0].role is not"),
        ({"by_helper": [{"reason": "the potassium was wrong"}]}, "by_helper[0].reason is not"),
        ({"by_helper": [{"minutes": -1}]}, "by_helper[0].minutes is not"),
        ({"by_helper": [{"minutes": "3"}]}, "by_helper[0].minutes is not"),
        ({"by_helper": [{"tokens": 1.5}]}, "by_helper[0].tokens is not"),
        ({"by_helper": [{"item": "Q1"}]}, "by_helper[0].item is not"),
        ({"sent_back": 3}, "sent_back is not an object"),
        ({"sent_back": {"Q1": 1}}, "sent_back.Q1 is not a kind of finding"),
        ({"sent_back": {"overstated": "2"}}, "sent_back.overstated is not"),
        ({"settled": True}, "settled is not"),
        ({"page_text": []}, "page_text is not an object"),
        ({"page_text": {"url": 1}}, "page_text.url is not"),
        ({"page_text": {"reads": -2}}, "page_text.reads is not"),
    ],
)
def test_a_malformed_record_is_refused_by_name(tmp_path, bad, said):
    w = ledger_with(tmp_path, dict(OLD, **bad))
    r = w.run("validate", w.store("data", "state.json"), ok=False)
    assert r.returncode != 0 and said in r.stdout + r.stderr


@pytest.mark.parametrize("bad", ["a=5,", "a=5,-1", "a=5,soon", "a=,", "a=", "a=5,6,7"])
def test_a_time_that_cannot_be_read_is_refused(learner, bad):
    turn(learner, "--store", learner.store())
    r = learner.run("turn", "--work", learner.path, "--prepare", "--helper-tokens", bad, ok=False)
    assert r.returncode != 0


# ---- stats


def test_stats_shows_the_record_by_round_and_as_medians(tmp_path):
    def round_(first, revision=None, blank=False, checked=300, **more):
        each = [dict(FIRST, minutes=first / 10000.0, tokens=first)]
        each += [dict(CHECKED, minutes=4.0, tokens=100), dict(CHECKED, minutes=6.0, tokens=checked)]
        if blank:
            each[1:1] = [dict(CHECKED, minutes=0.0)]  # no tokens given
        if revision:
            each.append({"role": "author", "reason": "revision", "tokens": revision})
        return dict(OLD, by_helper=each, **more)

    w = ledger_with(
        tmp_path,
        OLD,
        round_(100000, sent_back={}, page_text={"reads": 4, "held": 90, "printed": 90}),
        round_(
            200000, 5000, checked=400, sent_back={"overstated": 2, "abbreviation": 1}, settled=1
        ),
        round_(
            600000,
            blank=True,
            sent_back={"overstated": 1},
            page_text={"reads": 2, "held": 80, "printed": 30},
        ),
    )
    got = w.run_json("stats", "--work", w.path)["usage"]
    assert "by_helper" not in got["last"][0]["prepared"]
    assert got["last"][2]["prepared"]["by_helper"][3] == {
        "role": "author",
        "reason": "revision",
        "tokens": 5000,
    }
    assert got["last"][2]["prepared"]["sent_back"] == {"overstated": 2, "abbreviation": 1}
    med = next(iter(got["by_settings"].values()))
    assert med["prepared_by_reason"] == {
        "first_writing": {"rounds": 3, "helpers": 1, "minutes": 20.0, "tokens": 200000},
        # the round with a figure missing is in no median of that figure
        "first_check": {"rounds": 3, "helpers": 2, "minutes": 10.0, "tokens": 450},
        "revision": {"rounds": 1, "helpers": 1, "tokens": 5000},
    }
    assert med["prepared_sent_back"] == {
        "rounds": "2 of 3",
        "findings": 1,
        "kinds": {"overstated": 3, "abbreviation": 1},
        "settled": 1,
    }
    assert med["prepared_page_text"] == {"rounds": 2, "held": 85, "printed": 60}
    assert med["prepared_tokens"] == 700000


# ---- outside the learner's wait


def test_nothing_is_recorded_while_a_learner_waits(tmp_path):
    """The record is made by `turn --prepare` alone, which is refused until the close is sent; a
    figure handed in during a round makes no file of it and no line more to read."""
    a, b = Turns(tmp_path / "a"), Turns(tmp_path / "b")
    outs = []
    for t, extra in ((a, ()), (b, figures("case:checker:1=5,60000"))):
        os.makedirs(t.path)
        play(t.setup(), until="asked")
        out = t.turn("--label", "notes", *extra, input="A thought.")
        outs.append(json.dumps(out).replace(t.path, "W"))
        assert not os.path.exists(t.p("next"))
        r = t.run("turn", "--work", t.path, "--prepare", ok=False)
        assert "under way" in r.stdout
    assert outs[0] == outs[1]
