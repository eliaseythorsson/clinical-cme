"""Issue #140 (ADR 0020): `cme.py turn` takes every kind of learner message, and carries on rounds the
older commands began. The labels are `answer`, `notes`, `reflection`, `end-round` (the learner ends
the round), `dispute` (a grade or a teaching point disputed: disputes.md), `set-score` and `topic-stop`
(a score or gap the learner sets, their Stop of a topic: disputes.md §1, §2) and `card-request`
(requests.md §4); each is filed where the phase takes it and refused in one line
where it does not. A stop closes the round on what was answered, the case set aside; with
nothing answered nothing is recorded. The phase is read from the round's files alone, so a round
begun with `start`, `present`, `answer` … and finished with `turn` records what either way records."""

import json
import os
import shutil
from pathlib import Path

import pytest

from examples import cme
from test_cards import card, verdicts
from test_forms import fill
from test_keys import Q_KEYS
from test_requested_cards import ASKED
from test_turn import (
    ANSWERS,
    DAY,
    FEEDBACK,
    REFLECTION,
    Turns,
    at,
    fill_reflection,
    final_feedback,
    play,
    sent_first,
)
from test_turn_case import FEEDBACK_Q, FINAL, SHAPES, STAGE1, authored
from test_turn_case import learner as case_learner

LABELS = (
    "answer",
    "reflection",
    "notes",
    "end-round",
    "dispute",
    "set-score",
    "topic-stop",
    "card-request",
)
TEXT = {
    "answer": "Q1 B",
    "reflection": REFLECTION,
    "notes": "A note on the round.",
    "end-round": "Sorry, I have to stop here.",
    "dispute": "I think Q1 was right: the guideline says B.",
    "set-score": "Record Q1 as 4.",
    "topic-stop": "I know this one, stop bringing it back.",
    "card-request": "Can I get a card on the ferritin cut-off?",
}
STOP = TEXT["end-round"]


# ---------------------------------------------------------------- reaching a phase


def learner(tmp_path, shape):
    os.makedirs(str(tmp_path), exist_ok=True)
    return case_learner(tmp_path, shape)


def questions_only(tmp_path):
    os.makedirs(str(tmp_path), exist_ok=True)
    return Turns(tmp_path).setup()


def advance(t, out, files_, case_answer=STAGE1):
    """One step of the assistant's side, by phase (as test_turn_case.drive plays it)."""
    p, nxt = out["phase"], out["next"]
    if p == "writing":
        for name, text in files_.items():
            t.write(name, text)
        return t.turn()
    if nxt.get("then") == "turn --sent --printed":  # `present`'s text alone (#714)
        return t.turn("--sent", "--printed", input="")
    if str(nxt.get("then")).startswith("turn --sent"):  # in one message, a piece named or not
        if p == "questions_feedback":
            return t.turn("--sent", input=FEEDBACK_Q + "\n\n" + nxt["present"])
        if p == "closed":
            return t.turn("--sent", input="Saved.")
        if p == "feedback":
            return t.turn("--sent", input=final_feedback(t))
        return t.turn("--sent", input=nxt.get("present") or nxt.get("bank") or "sent")
    if p == "asked":
        return t.turn("--label", "answer", input=ANSWERS)
    if p in ("case", "final"):
        return t.turn("--label", "answer", input=case_answer if p == "case" else FINAL)
    if p == "marking":
        t.write("round.json", fill(t.read_json("round.json")))
        return t.turn()
    if p == "saving":
        return t.turn()
    if p == "reflection":
        return t.turn("--label", "reflection", input=REFLECTION)
    if p == "closing":
        fill_reflection(t)
        return t.turn()
    raise AssertionError(p)


def reach(t, phase, files_=None, nth=1, until=None):
    """Drive the round written now until `phase` is reached the `nth` time (or `until(out)` holds)."""
    out = t.begin()
    files_ = (
        files_
        if files_ is not None
        else (
            authored(t)
            if t.read_json("plan.json")["counts"].get("case")
            else {"sealed_questions.md": Q_KEYS}
        )
    )
    seen = 0
    for _ in range(40):
        if out["phase"] == phase and (until is None or until(out)):
            seen += 1
            if seen == nth:
                return out
        out = advance(t, out, files_)
    raise AssertionError("never reached %s" % phase)


def snapshot(src, dst):
    """A copy of the work folder (with its store) at `dst`, its own paths rewritten: one state, played
    from again for each label."""
    shutil.copytree(src, dst)
    for root, _, names in os.walk(dst):
        for name in names:
            path = os.path.join(root, name)
            if name.endswith((".json", ".md")):
                text = Path(path).read_text(encoding="utf-8")
                if str(src) in text:
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(text.replace(str(src), str(dst)))


# the states, how to reach them, and the labels each takes (the expected table, written out here)
STATES = {
    "writing": (
        "questions_only",
        "writing",
        1,
        None,
        ["notes", "end-round", "topic-stop", "card-request"],
    ),
    "asked": (
        "questions_only",
        "asked",
        2,
        None,
        ["answer", "notes", "end-round", "topic-stop", "card-request"],
    ),
    "marking": (
        "questions_only",
        "marking",
        1,
        None,
        ["answer", "notes", "topic-stop", "card-request"],
    ),
    "feedback": ("questions_only", "feedback", 1, None, ["notes", "topic-stop", "card-request"]),
    "saving": (
        "questions_only",
        "saving",
        1,
        None,
        ["notes", "dispute", "set-score", "topic-stop", "card-request"],
    ),
    "reflection": (
        "questions_only",
        "reflection",
        1,
        None,
        ["reflection", "notes", "dispute", "set-score", "topic-stop", "card-request"],
    ),
    "closing": (
        "questions_only",
        "closing",
        1,
        None,
        ["reflection", "notes", "dispute", "set-score", "topic-stop", "card-request"],
    ),
    "closed": ("questions_only", "closed", 2, None, []),
    "marking_questions": (
        "questions_unfolding",
        "marking",
        1,
        None,
        ["answer", "notes", "end-round", "topic-stop", "card-request"],
    ),
    "questions_feedback": (
        "questions_unfolding",
        "questions_feedback",
        1,
        None,
        ["notes", "end-round", "topic-stop", "card-request"],
    ),
    "case": (
        "questions_unfolding",
        "case",
        1,
        None,
        ["answer", "notes", "end-round", "dispute", "set-score", "topic-stop", "card-request"],
    ),
    "stage2": (
        "questions_unfolding",
        "stage2",
        1,
        None,
        ["notes", "end-round", "dispute", "set-score", "topic-stop", "card-request"],
    ),
    "final": (
        "questions_unfolding",
        "final",
        1,
        None,
        ["answer", "notes", "end-round", "dispute", "set-score", "topic-stop", "card-request"],
    ),
    "marking_case": (
        "questions_unfolding",
        "marking",
        2,
        None,
        ["answer", "notes", "dispute", "set-score", "topic-stop", "card-request"],
    ),
    "feedback_case": (
        "questions_unfolding",
        "feedback",
        1,
        None,
        ["notes", "dispute", "set-score", "topic-stop", "card-request"],
    ),
    "case_first_case": (
        "case_first",
        "case",
        2,
        None,
        ["answer", "notes", "end-round", "topic-stop", "card-request"],
    ),
    "case_first_questions": (
        "case_first",
        "questions",
        1,
        None,
        ["notes", "end-round", "topic-stop", "card-request"],
    ),
    "case_first_asked": (
        "case_first",
        "asked",
        1,
        None,
        ["answer", "notes", "end-round", "topic-stop", "card-request"],
    ),
}


@pytest.fixture(scope="module")
def states(tmp_path_factory):
    """Each state reached once, kept as a template; every test plays from a copy."""
    made = {}

    def get(name):
        if name not in made:
            shape, phase, nth, until, _ = STATES[name]
            base = tmp_path_factory.mktemp(name)
            t = questions_only(base) if shape == "questions_only" else learner(base, shape)
            reach(t, phase, nth=nth, until=until)
            made[name] = base
        return made[name]

    return get


def from_state(states, name, dst):
    snapshot(states(name), str(dst))
    return Turns(str(dst))


@pytest.mark.parametrize("state", sorted(STATES))
@pytest.mark.parametrize("label", LABELS)
def test_each_label_is_taken_where_the_phase_allows_it_and_refused_in_one_line_elsewhere(
    states, tmp_path, state, label
):
    t = from_state(states, state, tmp_path / "w")
    phase = STATES[state][1]
    allowed = STATES[state][4]
    before = {
        n: Path(t.p(n)).read_text(encoding="utf-8")
        for n in ("answers.md", "times.json")
        if os.path.exists(t.p(n))
    }
    if label in allowed:
        out = t.turn("--label", label, input=TEXT[label])
        assert out["filed"].startswith(label + ":")
        assert (
            Path(t.p("answers.md")).read_text(encoding="utf-8").count(TEXT[label].split(":")[0])
            >= 1
        )
    else:
        r = t.turn("--label", label, input=TEXT[label], ok=False)
        assert r.returncode == 2
        err = json.loads(r.stdout)["error"]
        assert "\n" not in err and ("labelled %s" % label) in err and ("phase %s" % phase) in err
        assert ("this phase takes: %s" % (", ".join(allowed) or "no message")) in err
        after = {n: Path(t.p(n)).read_text(encoding="utf-8") for n in before}
        assert after == before  # nothing filed, nothing stamped


@pytest.mark.parametrize("state", sorted(STATES))
def test_the_labels_a_waiting_phase_expects_are_the_ones_it_takes(states, tmp_path, state):
    t = from_state(states, state, tmp_path / "w")
    out = t.turn()
    if out["next"].get("then") == "wait" and out["phase"] == STATES[state][1]:
        assert out["next"]["expect"] == STATES[state][4]


def test_the_ended_phase_takes_no_message_and_lets_a_new_round_start(tmp_path):
    t = questions_only(tmp_path)
    reach(t, "asked", nth=2)
    t.turn("--label", "end-round", input=STOP)
    for label in LABELS:
        r = t.turn("--label", label, input=TEXT[label], ok=False)
        err = json.loads(r.stdout)["error"]
        assert (
            r.returncode == 2 and "phase ended" in err and "turn --store" in err and "\n" not in err
        )


# ---------------------------------------------------------------- end-round


def ledger(t):
    return t.read_json("store", "data", "state.json")


def test_a_stop_during_the_questions_before_any_answer_records_nothing(tmp_path):
    t = questions_only(tmp_path)
    reach(t, "asked", nth=2)
    at_start = ledger(t)
    out = t.turn("--label", "end-round", input=STOP)
    assert (
        out["phase"] == "ended"
        and out["filed"] == "end-round:notes"
        and out["next"]["then"] == "done"
    )
    assert "nothing is recorded" in out["next"]["say"][0]["line"]
    assert "sealed" not in out["next"]["say"][0]["line"]
    # the stop went in as notes, never as an answer, and nothing was saved
    assert cme.answer_blocks(t.p("answers.md")) == [("notes", STOP)]
    assert not os.path.exists(t.p("round.json")) and not os.path.exists(
        t.p("publish", "data", "state.json")
    )
    assert ledger(t) == at_start
    assert t.turn()["next"]["then"] == "done"
    # the next round starts in the same folder
    again = t.turn("--store", t.store(), "--version", "3", "--at", at("09:00"))
    assert again["phase"] == "writing"


def test_a_stop_before_the_first_part_is_out_records_nothing(tmp_path):
    t = questions_only(tmp_path)
    t.begin()
    out = t.turn("--label", "end-round", input=STOP)
    assert out["phase"] == "ended" and out["next"]["then"] == "done"


def finish(t, out, files_=None):
    """Play the round to its close from `out`; [(phase, output)]."""
    seen = [(out["phase"], out)]
    for _ in range(20):
        if out["phase"] == "closed" and out["next"]["then"] in ("done", "turn --prepare"):
            return seen
        out = advance(t, out, files_ or {})
        seen.append((out["phase"], out))
    raise AssertionError([p for p, _ in seen])


def case_topic(t):
    return [it for it in t.read_json("plan.json")["items"] if it["slot"] == "case"][0]["topic"]


CASE_WORDS = (
    "feedback notes for the case",
    "Example diagnosis",
    "episode on case",
    "SEALED KEY: Diagnosis",
)


SEEN = "The case is left ungraded, and its topic comes back in a later round."
UNSEEN = "The case is set aside unread and comes back in a later round."


def assert_closed_without_the_case(t, at_start, seen=True):
    st = t.read_json("publish", "data", "state.json")
    s = st["sessions"][-1]
    assert sorted(i["type"] for i in s["items"]) == ["focused", "mcq"] and s["reflection"]
    topic = case_topic(t)
    assert st["topics"].get(topic) == at_start["topics"].get(
        topic
    )  # the case's topic: as it was, still due
    assert not s.get("case")
    # nothing of the case reached the draft or the feedback; "unread" only when the learner never saw it (#141)
    draft = Path(t.p("draft.md")).read_text(encoding="utf-8")
    for word in CASE_WORDS:
        assert word not in draft
    assert (SEEN if seen else UNSEEN).rstrip(".") in draft
    assert ("set aside unread" in draft) is not seen
    return s


def test_a_stop_during_the_case_closes_the_round_on_the_questions_the_case_set_aside(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    out = reach(t, "case")
    at_start = ledger(t)
    out = t.turn("--label", "end-round", input=STOP)
    assert out["filed"] == "end-round:notes" and out["phase"] == "feedback"
    nxt = out["next"]
    assert (
        nxt["say"][0]["line"] == SEEN and SEEN in nxt["send"]
    )  # the learner has read the case (#141)
    assert nxt["result"]["case_set_aside"] is True and nxt["then"] == "turn --sent"
    assert "nothing of it again" in nxt["send"]  # the questions' feedback went out already
    draft = Path(t.p("draft.md")).read_text(encoding="utf-8")
    assert (
        "<!-- block: Q1" not in draft
        and "the round summary" in draft
        and "reflection prompt" in draft
    )
    seen = finish(t, out)
    assert [p for p, _ in seen] == [
        "feedback",
        "saving",
        "reflection",
        "closing",
        "closed",
        "closed",
    ]
    s = assert_closed_without_the_case(t, at_start)
    assert STOP in t.read_json("publish", "data", "sessions", "%s.json" % s["id"])["transcript"]


def test_a_stop_at_stage_2_closes_the_round_alike(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "final")
    at_start = ledger(t)
    out = t.turn("--label", "end-round", input=STOP)
    assert out["phase"] == "feedback"
    finish(t, out)
    assert_closed_without_the_case(t, at_start)


def test_a_stop_after_the_questions_answers_before_their_feedback_sends_them_in_the_final_feedback(
    tmp_path,
):
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "marking")
    at_start = ledger(t)
    out = t.turn("--label", "end-round", input=STOP)
    assert out["phase"] == "marking" and out["next"]["mark"]["form"] == t.p("round.json")
    assert out["next"]["say"][0]["line"] == UNSEEN  # the case never went out
    names = [os.path.basename(r["file"]) for r in out["next"]["read"]]
    # the coding and the episodes for the final feedback: in the brief read while they answered
    assert "coding.md" not in names and os.path.isfile(t.p("brief_examiner.md"))
    for o in [out]:
        text = json.dumps(o)
        for word in CASE_WORDS + ("sealed_case.md", "kit_case.md", "evidence_case.md"):
            assert word not in text
    t.write("round.json", fill(t.read_json("round.json")))
    out = t.turn()
    assert out["phase"] == "feedback" and "the questions' feedback, " in out["next"]["send"]
    draft = Path(t.p("draft.md")).read_text(encoding="utf-8")
    assert "<!-- block: Q1" in draft  # the questions' feedback goes out in the final one
    finish(t, out)
    assert_closed_without_the_case(t, at_start, seen=False)
    assert not os.path.exists(t.p("feedback_questions.md"))


def test_a_case_first_stop_with_the_questions_answered_closes_on_them(tmp_path):
    t = learner(tmp_path, "case_first")
    reach(t, "stage2")
    assert "questions" in [n for n, _ in cme.answer_blocks(t.p("answers.md"))]
    at_start = ledger(t)
    out = t.turn("--label", "end-round", input=STOP)
    assert out["phase"] == "marking"
    t.write("round.json", fill(t.read_json("round.json")))
    out = t.turn()
    finish(t, out)
    assert_closed_without_the_case(t, at_start)


def test_a_case_first_stop_before_the_questions_are_answered_records_nothing(tmp_path):
    t = learner(tmp_path, "case_first")
    reach(t, "questions")
    out = t.turn("--label", "end-round", input=STOP)
    assert out["phase"] == "ended" and not os.path.exists(t.p("publish", "data", "state.json"))


def old_stop(tmp_path, final_text):
    """The same stop by today's protocol (SKILL.md turn 2): the stop as notes, the final feedback
    written and filed by hand, `save`, the reflection, `close`."""
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "case")
    w = ("--work", t.path)
    t.run("answer", *w, "--part", "notes", "--text", STOP)
    t.write("feedback.md", final_text)
    t.run("save", *w)
    t.run("answer", *w, "--part", "reflection", "--text", REFLECTION)
    fill_reflection(t)
    t.run("close", *w)
    return t


def test_a_stop_records_what_todays_protocol_records(tmp_path):
    a = learner(tmp_path / "turn", "questions_unfolding")
    reach(a, "case")
    out = a.turn("--label", "end-round", input=STOP)
    finish(a, out)
    b = old_stop(tmp_path / "old", FEEDBACK)
    assert normal_ledger(a) == normal_ledger(b)
    assert normal_doc(a) == normal_doc(b)


# ---------------------------------------------------------------- dispute


def test_a_dispute_in_the_case_is_filed_with_its_reply_and_the_case_goes_on(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "case")
    out = t.turn("--label", "dispute", input=TEXT["dispute"])
    nxt = out["next"]
    assert (
        out["phase"] == "case" and out["filed"] == "dispute:notes" and nxt["then"] == "turn --sent"
    )
    assert [os.path.basename(r["file"]) for r in nxt["read"]] == ["disputes.md"]
    assert "back to the case" in nxt["send"] and nxt["mark"]["form"] == t.p("round.json")
    # nothing of the case in it: the case stays sealed
    for word in CASE_WORDS + ("sealed_case.md", "kit_case.md", "evidence_case.md"):
        assert word not in json.dumps(out)
    reply = "You are right: the guideline accepts B. Q1 is now correct."
    out = t.turn("--sent", input=reply)
    assert (
        out["filed"] == "sent:dispute" and out["phase"] == "case" and out["next"]["then"] == "wait"
    )
    notes = [b for n, b in cme.answer_blocks(t.p("answers.md")) if n == "notes"]
    assert notes == [
        "Dispute, the learner's words:\n" + TEXT["dispute"],
        "Dispute, the reply as sent:\n" + reply,
    ]
    # the round goes on: the case's answer, and no second reply is taken
    assert t.turn("--sent", input="again", ok=False).returncode == 2
    assert t.turn("--label", "answer", input=STAGE1)["phase"] == "stage2"


def test_a_dispute_without_the_reflection_asks_for_it_and_the_round_closes_only_when_it_arrives(
    tmp_path,
):
    t = questions_only(tmp_path)
    reach(t, "reflection")
    out = t.turn("--label", "dispute", input=TEXT["dispute"])
    assert out["phase"] == "reflection" and "asking for the reflection" in out["next"]["send"]
    # a reflection that also disputes: the reply asks for nothing, the same message is filed again (#141)
    assert "If this message is the reflection too, ask for nothing" in out["next"]["send"]
    assert out["next"]["mark"]["form"] == t.p("reflection.json")
    out = t.turn("--sent", input="The grade stands: the guideline says C (source).")
    assert out["phase"] == "reflection" and out["next"]["expect"][0] == "reflection"
    out = t.turn("--label", "reflection", input=REFLECTION)
    assert out["phase"] == "closing"
    fill_reflection(t)
    assert t.turn()["phase"] == "closed"


def test_a_dispute_before_the_final_feedback_goes_out_files_its_reply_first(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    out = reach(t, "feedback")
    t.turn("--label", "dispute", input=TEXT["dispute"])
    out = t.turn("--sent", input="Upheld, with the source.")
    assert (
        out["filed"] == "sent:dispute"
        and out["phase"] == "feedback"
        and out["next"]["then"]
        == "turn --sent --piece case-steps"  # the first of its pieces (#928)
    )
    feedback = final_feedback(t)
    out = t.turn("--sent", input=feedback)
    assert out["filed"] == "sent:feedback"
    with open(t.p("feedback.md"), encoding="utf-8") as fh:
        assert fh.read() == feedback


# ---------------------------------------------------------------- card request

NOTED = "Noted: I'll make that card once the round is graded."


def test_a_card_asked_for_before_anything_is_graded_waits_with_the_same_reply(tmp_path):
    t = questions_only(tmp_path)
    reach(t, "asked", nth=2)
    out = t.turn("--label", "card-request", input=TEXT["card-request"])
    assert out["phase"] == "asked" and out["filed"] == "card-request:notes"
    assert (
        out["next"]["say"] == [{"line": NOTED, "as": "word for word"}]
        and out["next"]["then"] == "wait"
    )
    assert "write" not in out["next"]
    # another request, about anything: the same reply (never worded by what is sealed)
    other = t.turn("--label", "card-request", input="And one on thunderclap headache.")
    assert other["next"]["say"] == out["next"]["say"]
    # the round's last grading: now it is written
    out = t.turn("--label", "answer", input=ANSWERS)
    assert out["next"]["write"][-1]["file"] == t.p("requested_cards.md")
    assert "requests.md" in [os.path.basename(r["file"]) for r in out["next"]["read"]]


def with_helpers(tmp_path, helpers):
    os.makedirs(str(tmp_path), exist_ok=True)
    t = Turns(tmp_path)
    t.init(
        today=DAY,
        config=dict(SHAPES["questions_unfolding"], case=True, session_minutes=60, helpers=helpers),
    )
    return t


def q1_topic(t):
    return [it for it in t.read_json("plan.json")["items"] if it["slot"] != "case"][0]["topic"]


def test_a_card_asked_for_after_grading_is_written_checked_and_sent_to_its_checker(tmp_path):
    t = with_helpers(tmp_path, True)
    reach(t, "case")
    q1 = q1_topic(t)
    out = t.turn("--label", "card-request", input=TEXT["card-request"])
    nxt = out["next"]
    assert nxt["write"][0]["file"] == t.p("requested_cards.md") and nxt["then"] == "turn"
    assert [os.path.basename(r["file"]) for r in nxt["read"]] == [
        "requests.md",
        "standards_cards.md",
        "standards_cards_writing.md",
    ]
    assert [s["line"] for s in nxt["say"]] == [
        "I'll add that card to your deck at the close.",
        NOTED,
    ]
    # written: `turn` checks it as `request-card` does, and starts its checker
    t.write("requested_cards.md", card("Q1", ASKED, topic=q1))
    out = t.turn()
    assert out["phase"] == "case" and out["next"]["then"] == "wait" and "fix" not in out["next"]
    [h] = out["next"]["helpers"]
    assert (
        h["role"] == "checker"
        and t.p("requested_cards.md") in h["brief"]
        and "Scope: cards" in h["brief"]
    )
    assert t.p("evidence_requests.md") in h["brief"]
    # written badly: the problem, by card number
    t.write("requested_cards.md", card("Q1", "Not a key", topic=q1))
    out = t.turn()
    assert any(f.startswith("requested_cards.md, card 1 (Q1)") for f in out["next"]["fix"])
    # checked: nothing more to do
    t.write("requested_cards.md", card("Q1", ASKED, topic=q1))
    t.write("evidence_requests.md", verdicts(ASKED))
    out = t.turn()
    assert out["next"] == {"then": "wait", "expect": STATES["case"][4]}
    # released with the round's cards at the save
    out = t.turn("--label", "answer", input=STAGE1)
    while not (out["phase"] == "closed" and out["next"]["then"] in ("done", "turn --prepare")):
        out = advance(t, out, {})
    assert ASKED in [
        c.get("fact") for c in t.read_json("publish", "data", "sessions", "S0001.json")["cards"]
    ]


def test_without_helpers_the_requested_card_is_checked_by_the_examiner(tmp_path):
    t = with_helpers(tmp_path, False)
    reach(t, "case")
    t.turn("--label", "card-request", input=TEXT["card-request"])
    t.write("requested_cards.md", card("Q1", ASKED, topic=q1_topic(t)))
    out = t.turn()
    assert "helpers" not in out["next"] and "evidence_requests.md" in out["next"]["verify"]


def test_flashcards_off_a_card_request_says_so(tmp_path):
    t = Turns(tmp_path).setup(config={"flashcards": False})
    reach(t, "reflection")
    out = t.turn("--label", "card-request", input=TEXT["card-request"])
    assert "Flashcards are off" in out["next"]["say"][0]["line"] and "write" not in out["next"]


# ---------------------------------------------------------------- rounds the older commands began

VOLATILE = {"minutes", "timing", "at", "time_hint"}


def scrub(x):
    """A record without its times (each way of filing a message times it a little differently)."""
    if isinstance(x, dict):
        return {
            k: ([str(s).split(".", 1)[-1] for s in v] if k == "applied_steps" else scrub(v))
            for k, v in x.items()
            if k not in VOLATILE and not k.endswith("_at")
        }
    if isinstance(x, list):
        return [scrub(v) for v in x]
    return x


def normal_ledger(t):
    st = t.read_json("publish", "data", "state.json")
    for s in st["sessions"]:  # what `turn` noted of the round's usage (#669): only `turn` notes it
        s.pop("usage", None)
    return scrub(st)


def normal_doc(t):
    doc = scrub(t.read_json("publish", "data", "sessions", "S0001.json"))
    return doc


def old_round(t, upto=None):
    """A questions-only round by the older commands (SKILL.md's five turns); stops after step `upto`."""
    w = ("--work", t.path)
    t.run("--today", DAY, "start", *w, "--store", t.store(), "--version", "3", "--at", at("08:00"))
    t.write("sealed_questions.md", Q_KEYS)
    present = t.run("present", *w, "--block", "questions", "--at", at("08:02")).stdout
    if upto == "present":
        return present
    t.run("answer", *w, "--part", "questions", "--text", ANSWERS, "--at", at("08:10"))
    if upto == "answer":
        return present
    t.write("round.json", fill(t.read_json("round.json")))
    t.run("draft", *w, "--part", "questions")
    t.write("feedback.md", FEEDBACK)
    if upto == "feedback":
        return present
    t.run("save", *w, "--at", at("08:15"))
    t.run("answer", *w, "--part", "reflection", "--text", REFLECTION, "--at", at("08:20"))
    fill_reflection(t)
    t.run("close", *w, "--at", at("08:21"))
    return present


def wholly_turn(tmp_path):
    t = questions_only(tmp_path)
    play(t)
    return t


def test_a_round_run_wholly_by_the_older_commands_records_what_turn_records(tmp_path):
    a = wholly_turn(tmp_path / "turn")
    b = questions_only(tmp_path / "old")
    old_round(b)
    assert normal_ledger(a) == normal_ledger(b)
    assert normal_doc(a) == normal_doc(b)


@pytest.mark.parametrize("upto", ["present", "answer", "feedback"])
def test_a_round_begun_with_the_older_commands_and_finished_with_turn_records_the_same(
    tmp_path, upto
):
    a = wholly_turn(tmp_path / "turn")
    b = questions_only(tmp_path / "mixed")
    old_round(b, upto)
    out = b.turn()
    expected = {"present": "asked", "answer": "marking", "feedback": "reflection"}[upto]
    assert out["phase"] == expected
    if upto == "present":
        # printed by `present` and never said to be out: `turn` prints it again rather than lose it;
        # the learner's answer shows it went out, whatever started the round
        assert out["next"]["then"] == "turn --sent --printed"
        out = b.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
        assert out["phase"] == "marking"
        b.write("round.json", fill(b.read_json("round.json")))
        out = b.turn()
    if upto == "answer":
        b.write("round.json", fill(b.read_json("round.json")))
        out = b.turn()
    if upto in ("present", "answer"):
        out = b.turn("--sent", "--at", at("08:14"), input=FEEDBACK)
    while not (out["phase"] == "closed" and out["next"]["then"] in ("done", "turn --prepare")):
        out = advance(b, out, {})
    assert normal_ledger(a) == normal_ledger(b)
    assert normal_doc(a) == normal_doc(b)


def test_sent_run_by_hand_after_turn_still_reads_the_first_message_as_out(tmp_path):
    """Review of #146: `turn` once marked its own filing of the first message; `cme.py sent` run by
    hand replaced that stamp, and a later `turn --sent` was taken as the first message again. The
    phase now reads the stamp `sent` writes, whoever ran it."""
    t = questions_only(tmp_path)
    o = play(t, until="asked")
    t.run("sent", "--work", t.path, "--part", "questions", "--at", at("08:03"))
    r = t.turn("--sent", input=sent_first(o["start"], o["present"]), ok=False)
    assert r.returncode == 2 and "nothing is waiting to be sent" in json.loads(r.stdout)["error"]
    assert t.turn()["next"] == {
        "then": "wait",
        "expect": ["answer", "notes", "end-round", "topic-stop", "card-request"],
    }
    stamp = [e for e in t.read_json("times.json")["stamps"] if e["what"] == "sent:questions"]
    assert stamp == [{"what": "sent:questions", "at": at("08:03"), "by": "sent"}]


def test_a_first_message_said_out_by_hand_in_a_round_the_older_commands_began_is_not_asked_for_again(
    tmp_path,
):
    t = questions_only(tmp_path)
    old_round(t, "present")
    t.run("sent", "--work", t.path, "--part", "questions", "--at", at("08:02"))
    assert t.turn()["next"]["then"] == "wait"
    assert t.turn("--sent", input="x", ok=False).returncode == 2


def test_a_case_round_begun_with_the_older_commands_continues_under_turn(tmp_path):
    """Questions, their feedback and the case by the older commands; the case's answers on with `turn`."""
    a = learner(tmp_path / "turn", "questions_one_step")
    reach(a, "closed", nth=2)
    b = learner(tmp_path / "mixed", "questions_one_step")
    w = ("--work", b.path)
    b.run("--today", DAY, "start", *w, "--store", b.store(), "--version", "3")
    for name, text in authored(b).items():
        b.write(name, text)
    b.run("present", *w, "--block", "questions")
    b.run("answer", *w, "--part", "questions", "--text", ANSWERS)
    b.write("round.json", fill(b.read_json("round.json")))
    b.run("draft", *w, "--part", "questions")
    b.run("present", *w, "--block", "case")
    b.write("feedback_questions.md", FEEDBACK_Q)
    out = b.turn()
    assert out["phase"] == "case" and out["next"]["then"] == "wait"
    out = b.turn("--label", "answer", input=STAGE1)
    while not (out["phase"] == "closed" and out["next"]["then"] in ("done", "turn --prepare")):
        out = advance(b, out, {})
    assert normal_ledger(a) == normal_ledger(b)
    assert normal_doc(a) == normal_doc(b)


# ---------------------------------------------------------------- review of #150


def test_a_prepared_round_stopped_before_any_answer_comes_back_whole_at_the_next_start(tmp_path):
    from test_turn import prepared_store

    t = Turns(tmp_path).setup()
    prepared_store(t)
    start = t.begin()
    assert start["phase"] == "asked" and start["next"]["keep"]["prepared"]["used"] is True
    t.turn(
        "--sent",
        input="\n\n".join([s["line"] for s in start["next"]["say"]] + [start["next"]["present"]]),
    )
    assert t.turn("--label", "end-round", input=STOP)["phase"] == "ended"
    again = t.turn("--store", t.store(), "--version", "3", "--at", at("09:00"))
    assert again["phase"] == "asked" and again["next"]["keep"]["prepared"]["used"] is True
    assert again["next"]["present"] == start["next"]["present"]
    assert not os.path.exists(t.p("answers.md"))
    assert "end_round" not in [e["what"] for e in t.read_json("times.json")["stamps"]]
    # and the round runs as any other: the first message is filed as the first message
    out = t.turn(
        "--sent",
        input="\n\n".join([s["line"] for s in again["next"]["say"]] + [again["next"]["present"]]),
    )
    assert out["filed"] == "sent:questions"


def test_a_note_before_the_first_message_is_out_does_not_count_as_it_being_out(tmp_path):
    t = questions_only(tmp_path)
    out = t.begin()
    t.turn("--label", "notes", input="Only ten minutes today, please.")
    for name, text in {"sealed_questions.md": Q_KEYS}.items():
        t.write(name, text)
    out = t.turn()
    assert out["phase"] == "asked" and out["next"]["then"] == "turn --sent --printed"
    out = t.turn("--sent", "--printed", input="")
    assert out["filed"] == "sent:questions" and out["next"]["then"] == "wait"


def test_stop_bringing_it_back_is_a_topic_stop_never_the_end_of_the_round(tmp_path):
    """CONTEXT.md's Stop is the learner's of a topic: done without arguing, an entry in the reflection
    form's `learner_stops`, never a dispute outcome; the round goes on (the end of a round is `end-round`)."""
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "case")
    out = t.turn("--label", "topic-stop", input=TEXT["topic-stop"])
    nxt = out["next"]
    assert out["filed"] == "topic-stop:notes" and out["phase"] == "case" and nxt["then"] == "wait"
    assert [(os.path.basename(r["file"]), r.get("section")) for r in nxt["read"]] == [
        ("disputes.md", "§2")
    ]
    assert "without arguing" in nxt["send"] and "re-check" not in nxt["send"]
    assert (
        "`learner_stops`" in nxt["mark"]["what"]
        and "never a `grade_changes` outcome" in nxt["mark"]["what"]
    )
    assert "end_round" not in [e["what"] for e in t.read_json("times.json")["stamps"]]
    for word in CASE_WORDS + ("sealed_case.md", "kit_case.md", "evidence_case.md"):
        assert word not in json.dumps(out)
    # a score set waits for a grade, as a dispute does; after one it is taken alike (§1)
    out = t.turn("--label", "set-score", input=TEXT["set-score"])
    assert "`learner_scores`" in out["next"]["mark"]["what"]
    assert [r.get("section") for r in out["next"]["read"]] == ["§1"]
    # the reflection's turn reminds of both, with their lists
    while out["phase"] != "reflection":
        out = advance(t, out, {})
    out = t.turn("--label", "reflection", input=REFLECTION)
    what = out["next"]["mark"]["what"]
    assert (
        "`learner_stops`" in what
        and "`learner_scores`" in what
        and "`grade_changes`" not in what.split("from earlier")[1]
    )
    assert "disputes.md" in [os.path.basename(r["file"]) for r in out["next"]["read"]]


def test_a_score_set_before_any_grade_is_refused_in_one_line(tmp_path):
    t = questions_only(tmp_path)
    reach(t, "asked", nth=2)
    r = t.turn("--label", "set-score", input=TEXT["set-score"], ok=False)
    err = json.loads(r.stdout)["error"]
    assert r.returncode == 2 and "no grade has gone out" in err and "\n" not in err


def test_no_step_is_taken_while_a_disputes_reply_is_not_filed(tmp_path):
    """The reply goes out alone: `turn` writes no draft (and so no feedback to send with it) until
    `turn --sent` filed the reply, so the reply is never filed in the final feedback's place."""
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "final")
    out = t.turn("--label", "answer", input=FINAL)
    assert out["phase"] == "marking"
    out = t.turn("--label", "dispute", input=TEXT["dispute"])
    assert "a message of its own" in out["next"]["send"]
    t.write("round.json", fill(t.read_json("round.json")))
    out = t.turn()
    assert (
        out["phase"] == "marking"
        and out["next"]["then"] == "turn --sent"
        and "not filed yet" in out["next"]["fix"][0]
    )
    assert not os.path.exists(t.p("draft.md"))
    out = t.turn("--sent", input="Upheld: the guideline says C (source).")
    assert out["filed"] == "sent:dispute"
    out = t.turn()
    assert out["phase"] == "feedback" and os.path.exists(t.p("draft.md"))


def test_a_reply_sent_with_the_final_feedback_can_be_filed_as_the_feedback_too(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "feedback")
    t.turn("--label", "dispute", input=TEXT["dispute"])
    both = "Upheld, with the source.\n\n" + final_feedback(t)
    out = t.turn("--sent", input=both)
    assert out["filed"] == "sent:dispute" and "final feedback" in out["next"]["fix"][0]
    out = t.turn("--sent", input=both)
    assert out["filed"] == "sent:feedback"
    with open(t.p("feedback.md"), encoding="utf-8") as fh:
        assert fh.read() == both


# ---------------------------------------------------------------- a dispute waits until it is answered

REPLY = "The grade stands: the 2024 guideline, re-read, says A."


def notes_of(t):
    return [x for name, x in cme.answer_blocks(t.p("answers.md")) if name == "notes"]


@pytest.mark.parametrize("label", ["notes", "set-score", "topic-stop", "card-request"])
def test_a_message_between_a_dispute_and_its_reply_does_not_hide_the_dispute(tmp_path, label):
    """The reply was filed as Stage 2, and the round went on without Stage 2 being sent."""
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "stage2")
    t.turn("--label", "dispute", input=TEXT["dispute"])
    out = t.turn("--label", label, input=TEXT[label])
    assert out["next"]["then"] == "turn --sent" and "dispute" in out["next"]["fix"][0]
    assert "dispute" in t.turn()["next"]["fix"][0]  # and no step is taken
    out = t.turn("--sent", input=REPLY)
    assert out["filed"] == "sent:dispute" and out["phase"] == "stage2"
    assert not os.path.exists(t.p("stage2.md"))
    assert notes_of(t)[-1] == "Dispute, the reply as sent:\n" + REPLY
    out = t.turn("--sent", input="Stage 2: the results.")
    assert out["filed"] == "sent:stage2" and out["phase"] == "final"


def test_an_answer_that_comes_before_the_reply_goes_on_once_the_reply_is_filed(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "case")
    t.turn("--label", "dispute", input=TEXT["dispute"])
    out = t.turn("--label", "answer", input=STAGE1)
    assert out["phase"] == "stage2" and out["next"]["bank"]
    assert "reply" in out["next"]["fix"][0] and out["next"]["then"] == "turn --sent"
    assert t.turn("--sent", input=REPLY)["filed"] == "sent:dispute"
    assert t.turn()["next"]["bank"]
    assert t.turn("--sent", input="Stage 2: the results.")["filed"] == "sent:stage2"


def test_a_reflection_before_the_reply_keeps_the_reply_in_the_log(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    reach(t, "reflection")
    t.turn("--label", "dispute", input=TEXT["dispute"])
    out = t.turn("--label", "reflection", input=REFLECTION)
    assert out["phase"] == "closing" and out["next"]["then"] == "turn --sent"
    assert "mark" in out["next"]  # what the reflection asks for is still said
    out = t.turn("--sent", input=REPLY)
    assert out["filed"] == "sent:dispute" and out["next"]["then"] == "turn"
    fill_reflection(t)
    assert t.turn()["phase"] == "closed"


def test_one_reply_settles_the_disputes_before_it(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "stage2")
    out = t.turn("--label", "dispute", input="Q1 was right.")
    assert "fix" not in out["next"]  # its own `next` says how the reply goes out
    t.turn("--label", "dispute", input="And so was Q2.")
    assert t.turn("--sent", input=REPLY)["filed"] == "sent:dispute"
    assert "bank" in t.turn()["next"]


def test_a_dispute_and_a_reply_in_the_same_words_as_earlier_ones_are_filed_again(tmp_path):
    """The same note was added once in the whole round: a second dispute in the same words was not
    seen, and a second reply in the same words left its dispute waiting for ever."""
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "stage2")
    for _ in range(2):
        t.turn("--label", "dispute", input="I disagree.")
        t.turn("--label", "dispute", input="I disagree.")  # the same command run again: once
        assert t.turn("--sent", input="The grade stands.")["filed"] == "sent:dispute"
    assert len(notes_of(t)) == 4
    assert "bank" in t.turn()["next"]


def test_an_answer_given_twice_is_still_added_once_whatever_came_between(tmp_path):
    t = questions_only(tmp_path)
    reach(t, "marking")
    t.turn("--label", "notes", input="A note.")
    t.turn("--label", "answer", input=ANSWERS)
    assert [n for n, _ in cme.answer_blocks(t.p("answers.md"))] == ["questions", "notes"]


@pytest.mark.parametrize("phase,name", [("stage2", "stage2.md"), ("feedback", "feedback.md")])
def test_a_bad_time_files_nothing_and_the_message_can_be_given_again(tmp_path, phase, name):
    t = learner(tmp_path, "questions_unfolding")
    reach(t, phase)
    message = final_feedback(t) if phase == "feedback" else "The message."
    r = t.turn("--sent", "--at", "8 o'clock", input=message, ok=False)
    assert r.returncode == 2 and "--at" in json.loads(r.stdout)["error"]
    assert not os.path.exists(t.p(name))
    assert t.turn("--sent", input=message)["filed"] == "sent:" + phase


def test_only_a_dispute_labelled_so_waits_for_a_reply(tmp_path):
    t = learner(tmp_path, "questions_unfolding")
    reach(t, "case")
    out = t.turn("--label", "answer", input="Dispute, the learner's words: none.")
    assert "fix" not in out["next"] and "bank" in t.turn()["next"]
