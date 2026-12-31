"""Issue #139 (ADR 0020): `cme.py turn` for every round shape with a case: the short questions then a
one-step or an unfolding case (Stage 1, the results bank for Stage 2, the final answers), the case
alone, and `case_first`. The case stays sealed until its last answer: before then no `next` names
its sealed file, its kit or its evidence file (a helper's brief carries their paths, for that
helper only), and Stage 2's `next` gives the results bank and its "Add if not ordered" tests,
never a key."""

import json
import os
import re
from pathlib import Path

import pytest

import examples
from examples import cme
from test_finish_prepare import evidence
from test_first_message import any_topic
from test_forms import fill
from test_turn import (
    DAY,
    PRINTED,
    REFLECTION,
    Turns,
    at,
    files,
    fill_reflection,
    final_feedback,
)

ADD = "Add if not ordered: CT abdomen; with: serum lactate"
FEEDBACK_Q = "Abbreviations: none.\n\nQ1 — correct.\n\nQ2 — well reasoned.\n\nThe case follows."
STAGE1 = "Differential: three causes. I would order a full blood count and a CT abdomen."
FINAL = "Diagnosis: the leading one. Management: refer."
CASE_FILES = ("sealed_case.md", "kit_case.md", "evidence_case.md")

SHAPES = {
    "questions_unfolding": {
        "mcqs": 1,
        "focused": 1,
        "case_format": "unfolding",
        "item_order": "mcqs_first",
    },
    "questions_one_step": {
        "mcqs": 1,
        "focused": 1,
        "case_format": "discriminate",
        "item_order": "mcqs_first",
    },
    "case_only": {"mcqs": 0, "focused": 0, "case_format": "unfolding", "item_order": "mcqs_first"},
    "case_only_one_step": {
        "mcqs": 0,
        "focused": 0,
        "case_format": "discriminate",
        "item_order": "mcqs_first",
    },
    "case_first": {"mcqs": 1, "focused": 1, "case_format": "unfolding", "item_order": "case_first"},
    "case_first_one_step": {
        "mcqs": 1,
        "focused": 1,
        "case_format": "discriminate",
        "item_order": "case_first",
    },
}


def learner(tmp_path, shape):
    t = Turns(tmp_path)
    t.init(today=DAY, config=dict(SHAPES[shape], case=True, session_minutes=60))
    return t


def authored(t):
    """What the author writes for the round's plan: {file name: text}, with the bank's "Add if not
    ordered" line (author.md §3)."""
    st = t.read_ledger()
    out = examples.sealed_files(st, any_topic(st, t.read_json("plan.json")))
    if "sealed_case.md" in out:
        out["sealed_case.md"] = out["sealed_case.md"].replace(
            "Stage 2: what now?", ADD + "\nStage 2: what now?"
        )
    return out


def prepared(t):
    """The round prepared into the store at the last close, its evidence checked."""
    t.open(today=DAY)
    t.run("--today", DAY, "prepare", "--work", t.path)
    st = t.read_ledger()
    plan = any_topic(st, t.read_json("next", "plan.json"))
    written = examples.sealed_files(st, plan)
    written["sealed_case.md"] = written["sealed_case.md"].replace(
        "Stage 2: what now?", ADD + "\nStage 2: what now?"
    )
    for name, text in written.items():
        t.write(os.path.join("next", name), text)
    for sealed, name in cme.EVIDENCE_FOR.items():
        if sealed in written:
            t.write(os.path.join("next", name), evidence(0))
    assert t.run_json("finish-prepare", "--work", t.path)["stashed"] is True
    t.publish()
    t.forget_job()
    return written


def drive(t, prepared_round=False, printed=True):
    """A whole round through `turn` alone, the assistant's side played by phase: [(step, output)].
    `printed`: what the engine printed is never typed again (#714): `turn --sent --printed` for the
    first message and the short questions after Stage 1, the questions' feedback given without the
    case; else the form before, every message given whole."""
    outs, files_ = [], None
    out = t.begin("--at", at("08:00"))
    outs.append(("start", out))
    say = [s["line"] for s in out["next"].get("say") or []]
    written = set(n for n in os.listdir(t.path) if n.startswith(("sealed_", "kit_")))
    clock = [1]

    def tick():
        clock[0] += 1
        return at("08:%02d" % clock[0])

    def go(name, *extra, input=None):
        o = t.turn(*extra, "--at", tick(), input=input)
        outs.append((name, o))
        return o

    for _ in range(40):
        p, nxt = out["phase"], out["next"]
        if files_ is None and not prepared_round:
            files_ = authored(t)
        if p == "writing":  # the author writes the first part, as `writing` asked
            first = (
                "sealed_case.md"
                if "case is not written" in nxt["fix"][0]
                else "sealed_questions.md"
            )
            for name in (first, "kit_case.md") if first == "sealed_case.md" else (first,):
                t.write(name, files_[name])
                written.add(name)
            out = go("present")
        elif p in ("asked", "case") and nxt.get("then") == PRINTED:  # the first message
            if printed:
                out = go("sent_first", "--sent", "--printed", input="")
            else:
                out = go("sent_first", "--sent", input="\n\n".join(say + [nxt["present"]]))
            for name, text in (files_ or {}).items():  # behind the scenes: the authors' work
                if name not in written:
                    t.write(name, text)
                    written.add(name)
        elif p == "asked":
            out = go(
                "answer_questions", "--label", "answer", input="Q1 B sure\nQ2: lumbar puncture"
            )
        elif p == "case":
            out = go("answer_case", "--label", "answer", input=STAGE1)
        elif p == "final":
            out = go("answer_final", "--label", "answer", input=FINAL)
        elif p == "questions":
            assert nxt["then"] == PRINTED
            if printed:
                out = go("sent_questions", "--sent", "--printed", input="")
            else:
                out = go("sent_questions", "--sent", input=nxt["present"])
        elif p == "stage2":
            out = go("sent_stage2", "--sent", input="Stage 2.\n\n" + nxt["bank"])
        elif p == "marking":
            t.write("round.json", fill(t.read_json("round.json")))
            out = go("draft")
        elif p == "questions_feedback":
            out = go(
                "sent_questions_feedback",
                "--sent",
                input=FEEDBACK_Q if printed else FEEDBACK_Q + "\n\n" + nxt["present"],
            )
        elif p == "feedback":
            out = go("sent_feedback", "--sent", input=final_feedback(t))
        elif p == "saving":
            out = go("save")
        elif p == "reflection":
            out = go("reflection", "--label", "reflection", input=REFLECTION)
        elif p == "closing":
            fill_reflection(t)
            out = go("close")
        elif p == "closed":
            if out["next"]["then"] in ("done", "turn --prepare"):
                return outs
            out = go("sent_close", "--sent", input="Saved: S0001.")
        else:
            raise AssertionError("phase %s" % p)
    raise AssertionError("the round did not close: %s" % [(k, o["phase"]) for k, o in outs])


def phases(outs):
    return [(k, o["phase"]) for k, o in outs]


# ---------------------------------------------------------------- whole rounds


def recorded(t):
    st = t.read_json("publish", "data", "state.json")
    s = st["sessions"][-1]
    assert s["id"] == "S0001" and s["reflection"] and st["unreflected"] is None
    return s


def test_questions_and_an_unfolding_case_run_start_to_close_through_turn_alone(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    o = drive(t)
    assert phases(o) == [
        ("start", "writing"),
        ("present", "asked"),
        ("sent_first", "asked"),
        ("answer_questions", "marking"),
        ("draft", "questions_feedback"),
        ("sent_questions_feedback", "case"),
        ("answer_case", "stage2"),
        ("sent_stage2", "final"),
        ("answer_final", "marking"),
        ("draft", "feedback"),
        ("sent_feedback", "saving"),
        ("save", "reflection"),
        ("reflection", "closing"),
        ("close", "closed"),
        ("sent_close", "closed"),
    ]
    s = recorded(t)
    assert sorted(i["type"] for i in s["items"]) == ["case", "focused", "mcq"]
    # the questions' feedback is filed without the case; Stage 2 as sent; the log has both
    with open(t.p("feedback_questions.md"), encoding="utf-8") as fh:
        assert fh.read().strip() == FEEDBACK_Q
    with open(t.p("stage2.md"), encoding="utf-8") as fh:
        assert fh.read().startswith("Stage 2.")
    doc = t.read_json("publish", "data", "sessions", "S0001.json")
    assert (
        FEEDBACK_Q.splitlines()[-1] in doc["transcript"]
        and "An example patient presents" in doc["transcript"]
    )
    stamps = [e["what"] for e in t.read_json("times.json")["stamps"]]
    for what in (
        "sent:questions",
        "sent:questions_feedback",
        "answer:case",
        "sent:stage2",
        "answer:final",
        "sent:feedback",
    ):
        assert what in stamps
    d = dict(o)
    assert [x[1]["next"]["then"] for x in o if x[0] == "sent_stage2"] == ["wait"]
    assert d["answer_case"]["next"]["then"] == "turn --sent"
    assert d["sent_questions_feedback"]["next"]["expect"] == [
        "answer",
        "notes",
        "end-round",
        "dispute",
        "set-score",
        "topic-stop",
        "card-request",
    ]


@pytest.mark.parametrize("shape", ["questions_unfolding", "case_first_one_step"])
def test_what_the_engine_printed_is_never_typed_again_and_the_round_is_recorded_alike(
    tmp_path, shape
):
    """#714: the first message and the short questions after Stage 1 filed with `--printed`, the
    questions' feedback given up to "The case follows.": the log, the clock and the questions' feedback
    file are what the form before (every message given whole) gives, and the words sent the same but
    the opening's `say` lines, which `--printed` does not count."""
    rounds = {}
    for printed in (False, True):
        (tmp_path / str(printed)).mkdir()
        t = learner(tmp_path / str(printed), shape)
        o = drive(t, printed=printed)
        assert all("fix" not in x["next"] for k, x in o if k.startswith("sent_")), o
        state = t.read_json("publish", "data", "state.json")
        rounds[printed] = (
            t,
            o,
            state["sessions"][-1],
            t.read_json("publish", "data", "sessions", "S0001.json"),
            t.read_json("times.json")["stamps"],
        )
    (old, o_old, s_old, doc_old, st_old), (new, o_new, s_new, doc_new, st_new) = (
        rounds[False],
        rounds[True],
    )
    assert phases(o_old) == phases(o_new)
    assert os.path.exists(old.p("A.md"))
    for name in ("A.md", "feedback_questions.md", "feedback.md"):
        if os.path.exists(old.p(name)):
            assert Path(old.p(name)).read_bytes() == Path(new.p(name)).read_bytes(), name
    assert doc_old["transcript"] == doc_new["transcript"]
    assert st_old == st_new and s_old.get("timing") == s_new.get("timing")
    words_old, words_new = (dict(s["usage"]["engine"]["words_sent"]) for s in (s_old, s_new))
    say = sum(len(x["line"].split()) for x in dict(o_old)["start"]["next"].get("say") or [])
    assert words_old.pop("start") - say == words_new.pop("start") and words_old == words_new


def test_questions_and_a_one_step_case(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    o = drive(t)
    assert [p for _, p in phases(o)] == [
        "writing",
        "asked",
        "asked",
        "marking",
        "questions_feedback",
        "case",
        "marking",
        "feedback",
        "saving",
        "reflection",
        "closing",
        "closed",
        "closed",
    ]
    assert sorted(i["type"] for i in recorded(t)["items"]) == ["case", "focused", "mcq"]
    assert not os.path.exists(t.p("stage2.md"))
    assert dict(o)["answer_case"]["filed"] == "answer:case"


@pytest.mark.parametrize(
    "shape,expected",
    [
        ("case_only", ["writing", "case", "case", "stage2", "final", "marking"]),
        ("case_only_one_step", ["writing", "case", "case", "marking"]),
    ],
)
def test_a_case_only_round(tmp_path, shape, expected):
    t = learner(tmp_path, shape)
    o = drive(t)
    assert [p for _, p in phases(o)][: len(expected)] == expected
    assert [i["type"] for i in recorded(t)["items"]] == ["case"]
    assert not os.path.exists(t.p("feedback_questions.md"))
    # the coding for the final feedback is in the brief read while they answered (ADR 0050)
    last = [x for k, x in o if k in ("answer_case", "answer_final")][-1]
    assert "coding.md" not in files(last["next"]) and os.path.isfile(t.p("brief_examiner.md"))


@pytest.mark.parametrize(
    "shape,expected",
    [
        (
            "case_first",
            [
                "writing",
                "case",
                "case",
                "questions",
                "asked",
                "stage2",
                "final",
                "marking",
                "feedback",
            ],
        ),
        (
            "case_first_one_step",
            ["writing", "case", "case", "questions", "asked", "marking", "feedback"],
        ),
    ],
)
def test_a_case_first_round(tmp_path, shape, expected):
    t = learner(tmp_path, shape)
    o = drive(t)
    assert [p for _, p in phases(o)][: len(expected)] == expected
    assert sorted(i["type"] for i in recorded(t)["items"]) == ["case", "focused", "mcq"]
    # one feedback message for the whole round, from `draft --part all`
    assert not os.path.exists(t.p("feedback_questions.md")) and not os.path.exists(
        t.p("draft_questions.md")
    )
    assert dict(o)["draft"]["next"]["result"]["part"] == "all"
    assert not os.path.exists(t.p("draft_items"))  # case_first: no draft per item (#717)
    graded = [x for k, x in o if k in ("answer_questions", "answer_final")][-1]
    assert (
        t.p("sealed_questions.md") in graded["next"]["open"]
        and t.p("sealed_case.md") in graded["next"]["open"]
    )
    assert "coding.md" not in files(graded["next"]) and os.path.isfile(t.p("brief_examiner.md"))


def test_a_prepared_case_first_round_starts_with_the_case(tmp_path):
    t = learner(tmp_path, "case_first")
    prepared(t)
    start = t.begin()
    assert start["phase"] == "case" and "An example patient presents" in start["next"]["present"]
    assert t.read_json("times.json")["first_block"] == "case"


# ---------------------------------------------------------------- the questions' marking and draft


def test_the_questions_answers_with_a_case_to_follow_open_nothing_of_the_case(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    outs = drive(t)
    o = dict(outs)
    nxt = o["answer_questions"]["next"]
    assert nxt["open"] == [t.p("sealed_questions.md")]
    # the coding is in the brief read while they answered (ADR 0050); no checker ran, so no evidence
    # file (#484)
    assert files(nxt) == ["grading_verify.md"]
    # ... but the coding itself waits until the questions' feedback is out: a case follows
    assert "behind the scenes" in nxt["mark"]["coding"]
    assert "questions" in nxt["verify"] and "case" not in nxt["verify"]
    # the questions' draft: their feedback, then the case exactly as printed, in one message
    d = next(x for k, x in outs if k == "draft")["next"]
    assert d["draft"] == t.p("draft_questions.md") and "The case follows." in d["send"]
    assert d["present"].startswith("An example patient presents")
    # the final feedback's marking opens the case now, and only then
    final = o["answer_final"]["next"]
    assert final["open"] == [t.p("sealed_case.md")] and "the case" in final["verify"]
    assert "coding.md" not in files(final)  # read with the questions


def test_the_questions_draft_counts_nothing_of_the_case_evidence(tmp_path):
    """With a case to follow, the questions' draft takes nothing from the case's kit or evidence file:
    not even the number of its keys contradicted."""
    t = learner(tmp_path, "questions_unfolding")
    t.begin()
    for name, text in authored(t).items():
        t.write(name, text)
    t.write("evidence_case.md", evidence(contradicted=1))
    t.turn()
    t.turn("--sent", input="x")
    t.turn("--label", "answer", input="Q1 B")
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    with open(t.p("draft_questions.md"), encoding="utf-8") as fh:
        assert "contradicted" not in fh.read()


def test_the_case_not_as_printed_in_the_questions_feedback_message_is_flagged(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    t.begin()
    for name, text in authored(t).items():
        t.write(name, text)
    t.turn()
    t.turn("--sent", input="x")
    t.turn("--label", "answer", input="Q1 B")
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    out = t.turn("--sent", input="Feedback only, and no case.")
    assert out["phase"] == "case" and "exactly as `present` printed" in out["next"]["fix"][0]
    with open(t.p("feedback_questions.md"), encoding="utf-8") as fh:
        assert fh.read() == "Feedback only, and no case.\n"


# ---------------------------------------------------------------- Stage 2


def test_stage2_next_gives_the_bank_and_the_add_if_not_ordered_tests_never_a_key(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    o = dict(drive(t))
    nxt = o["answer_case"]["next"]
    assert o["answer_case"]["phase"] == "stage2"
    assert nxt["bank"].startswith("Example result: sodium 140") and ADD in nxt["bank"]
    assert nxt["add_if_not_ordered"] == ["CT abdomen; with: serum lactate"]
    assert "Results also available (ordered by the admitting team)" in nxt["send"]
    assert set(nxt) == {"bank", "add_if_not_ordered", "send", "then"}
    text = json.dumps(nxt)
    for word in ("SEALED", "KEY", "Diagnosis", "Example diagnosis", "rubric") + CASE_FILES:
        assert word not in text


def test_stage2_is_printed_again_by_turn_with_nothing_given_and_notes_do_not_move_it(tmp_path):
    t = learner(tmp_path, "case_only")
    _, o = drive_until(t, "stage2")[-1]  # the output at stage 2
    again = t.turn()
    assert again["phase"] == "stage2" and again["next"]["bank"] == o["next"]["bank"]
    notes = t.turn("--label", "notes", input="Can I also get a lactate?")
    assert notes["phase"] == "stage2" and notes["next"]["then"] == "turn --sent"
    r = t.turn("--label", "answer", input="more", ok=False)
    assert r.returncode == 2 and "phase stage2" in json.loads(r.stdout)["error"]


def test_printed_is_refused_while_a_dispute_waits_for_its_reply(tmp_path):
    """#714: `--printed` never files `present`'s text as the reply to a dispute; nothing is filed."""
    t = learner(tmp_path, "questions_unfolding")
    _, o = drive_until(t, "asked")[-1]
    assert o["next"]["then"] == PRINTED
    with open(t.p("answers.md"), "a", encoding="utf-8") as fh:
        fh.write(
            "<!-- answers: notes -->\nDispute, the learner's words: Q1 is B.\n<!-- /answers -->\n"
        )
    stamps = t.read_json("times.json")["stamps"] if os.path.exists(t.p("times.json")) else []
    r = t.turn("--sent", "--printed", input="", ok=False)
    assert r.returncode == 2 and "dispute" in json.loads(r.stdout)["error"]
    after = t.read_json("times.json")["stamps"] if os.path.exists(t.p("times.json")) else []
    assert after == stamps


def drive_until(t, phase):
    """The round driven until `phase` is reached (written now)."""
    out = t.begin()
    steps = [("start", out)]
    files_ = authored(t)
    for name, text in files_.items():
        t.write(name, text)
    while out["phase"] != phase:
        p, nxt = out["phase"], out["next"]
        if p == "writing":
            out = t.turn()
        elif nxt.get("then") == PRINTED:
            out = t.turn("--sent", "--printed", input="")
        elif nxt.get("then") == "turn --sent":
            out = t.turn("--sent", input=nxt.get("present") or nxt.get("bank") or "sent")
        elif p == "asked":
            out = t.turn("--label", "answer", input="Q1 B")
        elif p in ("case", "final"):
            out = t.turn("--label", "answer", input=STAGE1)
        elif p == "marking":
            t.write("round.json", fill(t.read_json("round.json")))
            out = t.turn()
        else:
            raise AssertionError(p)
        steps.append((p, out))
    return steps


# ---------------------------------------------------------------- blinding


def case_secrets(t):
    plan = t.read_json("plan.json")
    case = [it for it in plan["items"] if it["slot"] == "case"][0]
    st = t.read_ledger()
    label = (cme.bp_topics(st).get(case.get("topic")) or {}).get("label")
    return ("SEALED", "Example diagnosis", "RUBRIC", "Correct:") + tuple(
        x for x in (case.get("topic"), label) if x
    )


def outside_helpers(out):
    """The output with what is allowed to carry the case: the text presented (`present`), the bank
    (Stage 2), and the helpers' briefs (paths for that helper) taken out."""
    nxt = dict(out["next"])
    for k in ("present", "bank", "add_if_not_ordered"):
        nxt.pop(k, None)
    nxt["helpers"] = [dict(h, brief=None) for h in nxt.get("helpers") or []]
    return dict(out, next=nxt)


@pytest.mark.parametrize("shape", sorted(SHAPES))
@pytest.mark.parametrize("prep", [False, True], ids=["written_now", "prepared"])
def test_before_the_final_answers_no_next_names_or_points_at_the_sealed_case(tmp_path, shape, prep):
    t = learner(tmp_path, shape)
    if prep:
        prepared(t)
    outs = drive(t, prepared_round=prep)
    secrets = case_secrets(t)
    last = max(
        i
        for i, (k, _) in enumerate(outs)
        if k == ("answer_final" if SHAPES[shape]["case_format"] == "unfolding" else "answer_case")
    )
    if (
        SHAPES[shape]["item_order"] == "case_first"
        and SHAPES[shape]["case_format"] == "discriminate"
    ):
        last = max(i for i, (k, _) in enumerate(outs) if k == "answer_questions")
    before = outs[:last]
    assert before and len(before) < len(outs)
    for name, out in before:
        text = json.dumps(outside_helpers(out), ensure_ascii=False)
        for word in secrets + CASE_FILES:
            assert word not in text, (name, word)
        # the bank and the text presented hold no key either
        for k in ("present", "bank"):
            for word in secrets:
                assert word not in (out["next"].get(k) or ""), (name, k, word)
        # a helper's brief names the case's files by path only, for that helper
        for h in out["next"].get("helpers") or []:
            for word in secrets:
                assert word not in h["brief"], (name, word)
    # once the case's last answer is in, the seal lifts: `next` opens it
    assert t.p("sealed_case.md") in outs[last][1]["next"]["open"]


def test_the_written_now_case_first_round_asks_for_the_case_without_naming_its_file(tmp_path):
    t = learner(tmp_path, "case_first")
    out = t.begin()
    assert out["phase"] == "writing" and "case is not written" in out["next"]["fix"][0]
    assert "sealed_case" not in json.dumps(out)
    assert "Parts: case" in out["next"]["helpers"][0]["brief"]
    assert "with the case" in out["next"]["send"]


def test_helpers_after_the_first_message_write_what_is_missing_in_order(tmp_path):
    """A round written now: after the questions, an author writes the case and both kits (waited for),
    then its checker starts; case_first: the questions are written after the case."""
    t = learner(tmp_path, "questions_unfolding")
    t.begin()
    t.write("sealed_questions.md", authored(t)["sealed_questions.md"])
    t.turn()
    h = t.turn("--sent", input="x")["next"]["helpers"]
    assert [(x["role"], x.get("after") is not None) for x in h] == [
        ("checker", False),
        ("author", False),
        ("checker", True),
    ]
    assert "Parts: case" in h[1]["brief"] and h[1]["wait"] is True
    assert "sealed_case.md" in h[2]["brief"]
    (tmp_path / "cf").mkdir()
    t2 = learner(tmp_path / "cf", "case_first")
    t2.begin()
    t2.write("sealed_case.md", authored(t2)["sealed_case.md"])
    t2.turn()
    h2 = t2.turn("--sent", input="x")["next"]["helpers"]
    assert [x["role"] for x in h2] == ["checker", "author", "checker"]
    assert "Parts: questions" in h2[1]["brief"] and "sealed_questions.md" in h2[2]["brief"]


def test_a_message_that_does_not_fit_a_case_phase_is_refused(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    drive_until(t, "case")
    assert t.turn("--label", "reflection", input="x", ok=False).returncode == 2
    assert t.turn("--sent", input="x", ok=False).returncode == 2
    out = t.turn("--label", "notes", input="a note")
    assert out["phase"] == "case" and out["next"] == {
        "then": "wait",
        "expect": [
            "answer",
            "notes",
            "end-round",
            "dispute",
            "set-score",
            "topic-stop",
            "card-request",
        ],
    }


def test_answering_in_marking_adds_to_the_part_last_answered(tmp_path):
    t = learner(tmp_path, "case_only_one_step")
    drive_until(t, "marking")
    out = t.turn("--label", "answer", input="And I would also refer.")
    assert out["filed"] == "answer:case"
    assert re.findall(
        r"<!-- answers: (\w+) -->", Path(t.p("answers.md")).read_text(encoding="utf-8")
    ) == ["case", "case"]


# ---------------------------------------------------------------- review: the engine fixes for the old commands


def test_start_alone_with_a_prepared_case_first_round_presents_the_case(tmp_path):
    """The `take_prepared` fix holds for SKILL.md's `start` too, not only through `turn`."""
    t = learner(tmp_path, "case_first")
    prepared(t)
    out = t.start(DAY)
    assert out["prepared"]["used"] is True and out["prepared"]["present_block"] == "case"
    assert "An example patient presents" in out["present"]
    assert "Q1" not in out["present"].split("\n", 1)[0]
    # the prepared mcqs_first round still starts with the questions
    (tmp_path / "mf").mkdir()
    t2 = learner(tmp_path / "mf", "questions_unfolding")
    prepared(t2)
    assert t2.start(DAY)["prepared"]["present_block"] == "questions"


def test_draft_questions_alone_ignores_the_case_evidence_and_the_final_draft_reads_it(tmp_path):
    """`draft --part questions` as SKILL.md's turn 2 runs it: nothing of the case's evidence file;
    `draft --part case` later still flags the case's contradicted key."""
    t = learner(tmp_path, "questions_one_step")
    t.begin()
    for name, text in authored(t).items():
        t.write(name, text)
    t.write("evidence_case.md", evidence(contradicted=1))
    t.run("answer", "--work", t.path, "--part", "questions", "--text", "Q1 B")
    t.write("round.json", fill(t.read_json("round.json")))
    assert t.run_json("draft", "--work", t.path, "--part", "questions")["final"] is False
    with open(t.p("draft_questions.md"), encoding="utf-8") as fh:
        assert "contradicted" not in fh.read()
    t.run("answer", "--work", t.path, "--part", "case", "--text", FINAL)
    t.write("round.json", fill(t.read_json("round.json")))
    t.run_json("draft", "--work", t.path, "--part", "case")
    with open(t.p("draft.md"), encoding="utf-8") as fh:
        assert "1 key(s) contradicted" in fh.read()


def test_a_part_graded_without_its_kit_is_named_in_fix(tmp_path):
    """Case first, written now, the questions' author not done: the examiner is told at marking."""
    t = learner(tmp_path, "case_first_one_step")
    t.begin()
    files_ = authored(t)
    t.write("sealed_case.md", files_["sealed_case.md"])
    t.write("kit_case.md", files_["kit_case.md"])
    t.turn()
    t.turn("--sent", input="x")
    t.write("sealed_questions.md", files_["sealed_questions.md"])  # the kit never came
    t.turn("--label", "answer", input=STAGE1)
    t.turn("--sent", input=t.turn()["next"]["present"])
    out = t.turn("--label", "answer", input="Q1 B")
    assert out["phase"] == "marking"
    assert any(
        "no kit" in f and "kit_questions.md" in f and "kit_case.md" not in f
        for f in out["next"]["fix"]
    )


@pytest.mark.parametrize(
    "shape,phase",
    [
        ("questions_unfolding", "asked"),
        ("questions_unfolding", "questions_feedback"),
        ("questions_unfolding", "case"),
        ("questions_unfolding", "stage2"),
        ("questions_unfolding", "final"),
        ("case_first", "questions"),
        ("case_first", "asked"),
        ("case_first", "stage2"),
    ],
)
def test_turn_run_again_in_a_phase_files_nothing_twice(tmp_path, shape, phase):
    t = learner(tmp_path, shape)
    drive_until(t, phase)
    before = (
        Path(t.p("answers.md")).read_text(encoding="utf-8")
        if os.path.exists(t.p("answers.md"))
        else "",
        [e["what"] for e in t.read_json("times.json")["stamps"]],
        sorted(os.listdir(t.path)),
    )
    for _ in range(2):
        assert t.turn()["phase"] == phase
    after = (
        Path(t.p("answers.md")).read_text(encoding="utf-8")
        if os.path.exists(t.p("answers.md"))
        else "",
        [e["what"] for e in t.read_json("times.json")["stamps"]],
        sorted(os.listdir(t.path)),
    )
    assert after == before


# ---------------------------------------------------------------- what was sent against what was printed


@pytest.mark.parametrize("sent, flagged", [(None, False), ("Q1. Another stem.", True)])
def test_the_short_questions_after_stage_1_are_compared_with_what_was_printed(
    tmp_path, sent, flagged
):
    t = learner(tmp_path, "case_first")
    drive_until(t, "questions")
    out = t.turn("--sent", input=sent or "Now:\n\n" + t.turn()["next"]["present"])
    assert out["phase"] == "asked"
    assert ("does not hold the short questions exactly" in str(out["next"].get("fix"))) is flagged


@pytest.mark.parametrize(
    "shape, what", [("case_first", "hold the case exactly"), ("questions_one_step", "questions")]
)
def test_a_first_message_not_as_printed_is_flagged_by_its_part(tmp_path, shape, what):
    for sent in (None, "Something else."):
        folder = tmp_path / str(bool(sent))
        folder.mkdir()
        t = learner(folder, shape)
        t.begin()
        for name, text in authored(t).items():
            t.write(name, text)
        printed = t.turn()["next"]["present"]
        nxt = t.turn("--sent", input=sent or "Hello.\n\n" + printed)["next"]
        assert what in nxt["fix"][0] if sent else "fix" not in nxt


@pytest.mark.parametrize("tail", ["", "\n\nThe case follows."])
def test_the_feedback_is_logged_whole_when_the_case_cannot_be_printed(tmp_path, tail):
    """The case's file gone between its print and the filing: there is no case to cut the message at,
    and an empty one would be found at its start."""
    t = learner(tmp_path, "questions_one_step")
    drive_until(t, "questions_feedback")
    os.remove(t.p("sealed_case.md"))
    t.turn("--sent", input="**Q1** right." + tail)
    log = Path(t.p("feedback_questions.md")).read_text(encoding="utf-8")
    assert log == "**Q1** right." + tail + "\n"
