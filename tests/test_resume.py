"""Issue #159: a round that stops before its end (a usage limit, a closed chat, a work folder that is
gone) is finished or cleanly restarted in a new conversation, from the store alone.

Nothing of a round reaches the store before its save; the save's publish holds the answers, the
feedback and the record together. A round begun leaves no trace before then, so the store cannot
tell which round stopped, and `turn --store --resume` opens `say` with one line on what it holds:
the last round saved (in full, or without its reflection), then what became of a round after it
(the same prepared round again, the answers given there given again; or a new round, for one
written at its session). Each test drives a round with `turn` to a stopping point, drops the work
folder (a new conversation: only the store is left) and starts again on the same store."""

import json
import os
import shutil

import pytest

from test_forms import fill
from test_keys import Q_KEYS
from test_turn import (
    DAY,
    PRINTED,
    REFLECTION,
    Turns,
    at,
    fill_reflection,
    load_turn,
    prepared_store,
)
from test_turn_case import FEEDBACK_Q, FINAL, SHAPES, STAGE1
from test_turn_case import prepared as prepared_case

ANSWER_Q = "Q1 B sure\nQ2: lumbar puncture, CT sensitivity falls after six hours"
_T = load_turn()


class lines:
    """The one line `--resume` opens `say` with (turn.py): what the store holds of the last saved
    round, then what became of a round after it."""

    SAME = _T.RESUME_SAME % _T.RESUME_ONLY
    NEW = _T.RESUME_NEW % _T.RESUME_ONLY

    @staticmethod
    def after(last, then, when="today"):
        return "%s %s" % (last % when, then % _T.RESUME_AFTER)

    @classmethod
    def all(cls):
        firsts = (_T.RESUME_LAST_UNREFLECTED, _T.RESUME_LAST_FULL)
        return {cls.SAME, cls.NEW} | {
            cls.after(f, t, w)
            for f in firsts
            for t in (_T.RESUME_SAME, _T.RESUME_NEW)
            for w in ("today", DAY)
        }


FEEDBACK = "Abbreviations: LP, lumbar puncture.\n\nQ1 correct.\n\nQ2 well reasoned.\n"


class Round:
    """The assistant's side of a round played through `turn`, phase by phase, as a list of steps.
    Every message exchanged is logged as it happened: ("sent", text) for what the assistant sent,
    (label, text) for the learner's. `replay` takes the messages from an earlier log instead of
    writing them, as an assistant does that finds them in the conversation."""

    def __init__(self, t, replay=None):
        self.t, self.log, self.replay = t, [], list(replay or [])
        self.clock, self.say = 0, []

    def tick(self):
        self.clock += 1
        return at("08:%02d" % self.clock)

    def message(self, kind, text):
        if self.replay:
            got = self.replay.pop(0)
            assert got[0] == kind, (got, kind)
            text = got[1]
        self.log.append((kind, text))
        return text

    def send(self, text):
        return self.t.turn("--sent", "--at", self.tick(), input=self.message("sent", text))

    def learner(self, label, text):
        return self.t.turn("--label", label, "--at", self.tick(), input=self.message(label, text))

    def begin(self, *extra):
        out = self.t.begin("--at", self.tick(), *extra)
        self.say = [s["line"] for s in out["next"].get("say") or []]
        return out

    def step(self, out):
        """One step of the round from `out`, the last `turn`'s output; returns the next output, or None
        once the round is closed. A save or a close publishes into the folder store, as `next.publish`
        asks."""
        t, p, nxt = self.t, out["phase"], out["next"]
        if p == "writing":  # a round written now: the author writes its first part
            t.write("sealed_questions.md", Q_KEYS)
            return t.turn("--at", self.tick())
        if (
            p in ("asked", "case") and nxt.get("then") == "turn --sent --printed"
        ):  # the first message
            first = "\n\n".join([s for s in self.say if s not in lines.all()] + [nxt["present"]])
            return self.send(first)
        if p == "asked":
            return self.learner("answer", ANSWER_Q)
        if p == "case":
            return self.learner("answer", STAGE1)
        if p == "final":
            return self.learner("answer", FINAL)
        if p == "questions":
            return self.send(nxt["present"])
        if p == "stage2":
            return self.send("Stage 2.\n\n" + nxt["bank"])
        if p == "marking":
            t.write("round.json", fill(t.read_json("round.json")))
            return t.turn("--at", self.tick())
        if p == "questions_feedback":
            return self.send(FEEDBACK_Q + "\n\n" + nxt["present"])
        if p == "feedback":
            return self.send(FEEDBACK)
        if p in ("saving", "closing"):
            if p == "closing":
                fill_reflection(t)
            out = t.turn("--at", self.tick())
            t.publish()
            return out
        if p == "reflection":
            return self.learner("reflection", REFLECTION)
        if p == "closed" and nxt.get("then") == "turn --sent":
            return self.send("Saved: S0001.")
        if p == "closed":
            return None
        raise AssertionError("phase %s" % p)

    def play(self, out, steps=None):
        """Play on from `out`: `steps` steps, or to the close. Returns the last output."""
        n = 0
        while out is not None and (steps is None or n < steps):
            last, out, n = out, self.step(out), n + 1
        return out if out is not None else last


def new_conversation(t, name="new"):
    """A new conversation on the same learner: a new work folder, the store as it stands now."""
    n = Turns(os.path.join(os.path.dirname(t.path), name))
    n.page = t.page
    os.makedirs(n.path)
    shutil.copytree(t.store(), n.store())
    return n


def learner_with(tmp_path, shape):
    """A learner whose next round is prepared: questions only, or one of test_turn_case's shapes."""
    t = Turns(os.path.join(str(tmp_path), "old"))
    os.makedirs(t.path)
    t.page = False
    if shape == "questions":
        t.setup()
        prepared_store(t)
    else:
        t.init(today=DAY, config=dict(SHAPES[shape], case=True, session_minutes=60))
        prepared_case(t)
    return t


def recorded(t):
    """What the store holds of the learner's rounds: (the sessions as the ledger has them, without
    times and job ids, and each session document's transcript)."""
    st = t.read_ledger()
    sessions = [
        {
            "id": s["id"],
            "items": [(i["type"], i.get("topic"), i.get("score")) for i in s["items"]],
            "reflected": bool(s.get("reflection")),
        }
        for s in st["sessions"]
    ]
    docs = {}
    for s in st["sessions"]:
        doc = t.read_json("store", "data", "sessions", "%s.json" % s["id"])
        docs[s["id"]] = doc["transcript"]
    return sessions, docs, st.get("unreflected")


def full_round_steps(tmp_path, shape):
    """How many steps an uninterrupted round takes before its save, and what it records."""
    t = learner_with(tmp_path / "whole", shape)
    r = Round(t)
    out, n = r.begin(), 0
    while out["phase"] != "saving":
        out, n = r.step(out), n + 1
    r.play(out)
    return n, recorded(t), r.log


SHAPES_PREPARED = ["questions", "questions_unfolding", "case_first"]


# ---------------------------------------------------------------- not saved: the same prepared round again


@pytest.mark.parametrize("shape", SHAPES_PREPARED)
def test_a_prepared_round_stopped_before_its_save_comes_back_whole_and_the_answers_given_are_kept(
    tmp_path, shape
):
    steps, whole, _ = full_round_steps(tmp_path, shape)
    for stop in range(steps + 1):  # every step up to the feedback sent, the save not run
        base = tmp_path / ("stop%d" % stop)
        t = learner_with(base, shape)
        r = Round(t)
        first = r.begin()
        present = first["next"]["present"]
        r.play(first, steps=stop)
        before = recorded(t)
        assert before[0] == [], "nothing of the round reaches the store before its save"

        n = new_conversation(t)
        out = n.begin("--resume", "--at", at("10:00"))
        nxt = out["next"]
        assert nxt["keep"]["prepared"]["used"] is True
        assert out["phase"] == first["phase"] and nxt["present"] == present, (
            "the same round, from its start"
        )
        assert nxt["say"][0] == {"line": lines.SAME, "as": "word for word"}
        assert [s["line"] for s in nxt["say"]].count(lines.SAME) == 1
        assert not set(s["line"] for s in nxt["say"][1:]) & lines.all(), (
            "one line on the stopped round"
        )
        assert nxt["then"] == "turn --sent --printed"

        # the learner gives again what they gave there: the round records what the whole one did
        again = Round(n, replay=r.log)
        again.say = [s["line"] for s in nxt["say"]]
        again.play(out)
        assert recorded(n) == whole, "stopped after %d steps" % stop
        answers = [text for kind, text in r.log if kind == "answer"]
        transcript = recorded(n)[1]["S0001"]
        assert all(a.splitlines()[0] in transcript for a in answers)


def test_in_the_same_conversation_the_messages_already_exchanged_are_filed_not_sent_again(tmp_path):
    """The work folder is gone but the conversation is not: the round starts again from the store and
    the assistant files what was exchanged (store.md §6), so nothing goes out twice and the round
    records what the uninterrupted one did."""
    steps, whole, log = full_round_steps(tmp_path, "questions_unfolding")
    t = learner_with(tmp_path / "cut", "questions_unfolding")
    r = Round(t)
    r.play(r.begin(), steps=steps)  # the final feedback is out; the save never ran
    assert recorded(t)[0] == []
    n = new_conversation(t)
    out = n.begin("--resume", "--at", at("10:00"))
    assert out["next"]["keep"]["prepared"]["used"] is True
    again = Round(n, replay=r.log)
    again.say = [s["line"] for s in out["next"]["say"]]
    again.play(out)
    assert again.log == log[: len(again.log)] and again.log[: len(r.log)] == r.log
    assert recorded(n) == whole


# ---------------------------------------------------------------- not saved: a round written at its session


def test_a_round_written_at_its_session_stopped_before_its_save_restarts_as_a_new_round_on_the_same_topics(
    tmp_path,
):
    for stop in range(0, 7):  # writing, presented, sent, answered, marked, feedback sent
        t = Turns(tmp_path / ("stop%d" % stop) / "old")
        os.makedirs(t.path)
        t.page = False
        t.setup()
        r = Round(t)
        first = r.begin()
        plan = t.read_json("plan.json")
        out = r.play(first, steps=stop)
        if out["phase"] in ("reflection", "closing", "closed"):
            break
        n = new_conversation(t)
        out = n.begin("--resume", "--at", at("10:00"))
        nxt = out["next"]
        assert out["phase"] == "writing" and nxt["keep"]["prepared"]["used"] is False
        assert nxt["say"][0] == {"line": lines.NEW, "as": "word for word"}
        assert recorded(n)[0] == [], "nothing of the stopped round was recorded"
        assert [i.get("topic") for i in n.read_json("plan.json")["items"]] == [
            i.get("topic") for i in plan["items"]
        ], "the same topics come back"


# ---------------------------------------------------------------- saved


def test_a_round_stopped_after_its_save_keeps_everything_but_the_reflection(tmp_path):
    t = Turns(tmp_path / "old")
    os.makedirs(t.path)
    t.page = False
    t.setup()
    r = Round(t)
    out = r.begin()
    while out["phase"] != "reflection":
        out = r.step(out)  # saved and published
    for stopped_at in ("reflection", "reflection_filed"):
        if stopped_at == "reflection_filed":  # the reflection filed, the close never ran
            out = r.step(out)
            assert out["phase"] == "closing"
        n = new_conversation(t, "new_" + stopped_at)
        sessions, docs, unreflected = recorded(n)
        assert [s["id"] for s in sessions] == ["S0001"] and unreflected == "S0001"
        assert (
            ANSWER_Q.splitlines()[0] in docs["S0001"] and FEEDBACK.splitlines()[-1] in docs["S0001"]
        )
        offered = n.begin("--resume", "--at", at("10:00"))
        assert offered["phase"] == "late_reflection"  # its reflection is offered first (#176)
        nxt = n.turn("--at", at("10:01"))["next"]  # skipped: test_late_reflection.py
        assert nxt["say"][0] == {
            "line": lines.after(_T.RESUME_LAST_UNREFLECTED, _T.RESUME_NEW),
            "as": "word for word",
        }
        assert "The last round was saved without its reflection, and stays so." not in [
            s["line"] for s in nxt["say"]
        ]


def test_a_round_closed_in_full_is_said_so(tmp_path):
    t = Turns(tmp_path / "old")
    os.makedirs(t.path)
    t.page = False
    t.setup()
    r = Round(t)
    r.play(r.begin())
    assert recorded(t)[0][0]["reflected"]
    n = new_conversation(t)
    nxt = n.begin("--resume", "--at", at("10:00"))["next"]
    assert nxt["say"][0] == {
        "line": lines.after(_T.RESUME_LAST_FULL, _T.RESUME_NEW),
        "as": "word for word",
    }


def test_a_second_round_the_same_day_stopped_before_its_save_is_not_said_to_be_saved(tmp_path):
    """A round closed in full today, then a second one written at its session that stops before its
    save: the store holds the same as when the first was cut after its close, so the line says what
    the store holds (the last round kept in full) and that a round after it was not saved, never that
    the round that stopped was saved."""
    t = Turns(tmp_path / "first")
    os.makedirs(t.path)
    t.page = False
    t.setup()
    r = Round(t)
    r.play(r.begin())
    second = new_conversation(t, "second")
    r2 = Round(second)
    out = r2.begin()
    assert out["next"]["keep"]["prepared"]["used"] is False
    out = r2.play(out, steps=4)
    assert out["phase"] not in ("reflection", "closing", "closed")
    n = new_conversation(second, "third")
    nxt = n.begin("--resume", "--at", at("10:00"))["next"]
    line = lines.after(_T.RESUME_LAST_FULL, _T.RESUME_NEW)
    assert nxt["say"][0] == {"line": line, "as": "word for word"}
    assert "If a round stopped after that, it was not saved" in line
    assert [s["id"] for s in recorded(n)[0]] == ["S0001"], (
        "nothing of the second round was recorded"
    )


def test_the_work_folder_still_there_carries_the_round_on_and_publishes_the_save_again(tmp_path):
    """The same conversation, its work folder kept: `turn` with nothing given runs the waiting step
    again; a save that never reached the store is published then."""
    t = Turns(tmp_path / "old")
    os.makedirs(t.path)
    t.page = False
    t.setup()
    r = Round(t)
    out = r.begin()
    while out["phase"] != "saving":
        out = r.step(out)
    t.turn("--at", r.tick())  # saved, but the publish never happened
    assert recorded(t)[0] == []
    again = t.turn("--at", r.tick())
    assert again["phase"] == "reflection" and again["next"]["publish"]["files"]
    t.publish()
    assert [s["id"] for s in recorded(t)[0]] == ["S0001"]


# ---------------------------------------------------------------- the option itself


def test_resume_goes_with_store_and_the_no_round_error_points_to_it(tmp_path):
    t = Turns(tmp_path)
    t.setup()
    r = t.turn("--resume", ok=False)
    assert r.returncode and "--resume goes with --store" in r.stdout + r.stderr
    r = t.turn(ok=False)
    assert "--resume" in r.stdout + r.stderr and "store.md §6" in r.stdout + r.stderr


def test_without_resume_a_round_starts_as_before(tmp_path):
    t = learner_with(tmp_path, "questions")
    nxt = t.begin()["next"]
    assert not set(s["line"] for s in nxt["say"]) & lines.all()


# ---------------------------------------------------------------- the work folder kept, the conversation gone


def shaped(tmp_path, shape, phase):
    from test_turn_labels import learner, reach

    t = learner(tmp_path, shape)
    return t, reach(t, phase)


def named(nxt, key):
    return [os.path.basename(x["file"] if isinstance(x, dict) else x) for x in nxt.get(key) or []]


def coding_why(out):
    why = next(r["why"] for r in out["next"]["read"] if r["file"].endswith("coding.md"))
    return why.replace("unless this conversation has read it: ", "")


def test_marking_carried_on_after_the_learner_ended_the_round_is_its_last_grading(tmp_path):
    t, _ = shaped(tmp_path, "questions_unfolding", "marking")
    first = t.turn("--label", "end-round", input="I have to stop here.")
    assert "final feedback" in coding_why(first) and coding_why(t.turn()) == coding_why(first)


def test_marking_carried_on_says_again_what_to_open_and_read(tmp_path):
    """Only the mark form was named: a new conversation would have marked with the key unopened."""
    t, first = shaped(tmp_path, "questions_unfolding", "marking")
    again = t.turn()
    assert again["next"]["open"] == first["next"]["open"]
    assert again["next"]["verify"] == first["next"]["verify"]
    assert {"grading.md", "coding_cause.md"} | set(named(first["next"], "read")) == set(
        named(again["next"], "read")
    ) - {"feedback_guide.md", "feedback_live.md", "publishing.md", "publishing_stores.md"}
    assert all(r["why"].startswith("unless this conversation") for r in again["next"]["read"])
    assert "sealed_case.md" not in json.dumps(again)  # the case is still sealed
    assert coding_why(again) == coding_why(first)
    form = t.read_json("round.json")  # some marks in: the key and `verify` still, not the briefs
    for it in form["items"]:
        if it["type"] == "mcq":
            it["correct"] = False
            t.write("round.json", form)
        else:
            it["rubric"][0]["mark"] = "hit"
            t.write("round.json", dict(form, items=[dict(i, correct=None) for i in form["items"]]))
        nxt = t.turn()["next"]
        assert nxt["open"] == first["next"]["open"] and nxt["verify"] == first["next"]["verify"]
        assert "read" not in nxt and nxt["mark"] and nxt["fix"]
        t.write("round.json", form)


def test_marking_the_case_carried_on_opens_it_whatever_the_questions_marks(tmp_path):
    from test_turn_labels import advance, authored

    t, out = shaped(tmp_path, "questions_unfolding", "final")
    first = advance(t, out, authored(t))
    assert first["phase"] == "marking"
    again = t.turn()["next"]
    assert named(again, "open") == named(first["next"], "open") and "sealed_case.md" in named(
        again, "open"
    )


def test_the_first_message_is_printed_again_with_its_opening_lines(tmp_path):
    t = Turns(tmp_path).setup()
    begun = t.begin()
    t.write("sealed_questions.md", Q_KEYS)
    for _ in range(2):
        nxt = t.turn()["next"]
        assert nxt["say"] == begun["next"]["say"] and "in `say`" in nxt["send"]


def test_a_reflection_form_left_blank_is_not_closed_on(tmp_path):
    """`turn` with nothing given closed the round on the untouched form, the learner's shaky areas
    in the log's words only."""
    t, out = shaped(tmp_path, "questions_one_step", "closing")
    again = t.turn()
    assert again["phase"] == "closing" and "is not filled in" in again["next"]["fix"][0]
    assert again["next"]["write"] == out["next"]["write"]
    assert named(again["next"], "read") == named(out["next"], "read")
    assert "`solid` or `gaps`" in again["next"]["fix"][0]
    t.write(
        "B.md", "### Discussion (verbatim)\n\nNone.\n"
    )  # part B written: only the form is asked
    assert set(t.turn()["next"]) == {"mark", "fix", "then"}
    form = t.read_json("reflection.json")
    form["skipped"] = True
    t.write("reflection.json", form)
    assert t.turn()["phase"] == "closed"


def test_a_part_never_written_is_asked_for_when_it_is_to_go_out(tmp_path):
    from test_turn_labels import ANSWERS, authored, learner, reach

    t = learner(tmp_path / "q", "questions_one_step")
    out = reach(t, "asked", until=lambda o: o["next"]["then"] == "wait")
    os.remove(t.p("sealed_case.md"))
    t.turn("--label", "answer", input=ANSWERS)
    t.write("round.json", fill(t.read_json("round.json")))
    nxt = t.turn()["next"]
    assert "the case is not written yet" in nxt["fix"][0] and nxt["then"] == "turn"
    assert "send" not in nxt and nxt["draft"] and "sealed_case" not in json.dumps(nxt)
    t.write("sealed_case.md", authored(t)["sealed_case.md"])
    assert t.turn()["next"]["present"]

    t = learner(tmp_path / "c", "case_first")
    out = reach(t, "questions")
    assert out["next"]["present"]
    os.rename(t.p("sealed_questions.md"), t.p("kept.md"))
    nxt = t.turn()["next"]
    assert "the short questions are not written yet" in nxt["fix"][0] and nxt["then"] == "turn"


def test_a_form_that_is_no_json_is_said_and_the_turn_goes_on(tmp_path):
    t = Turns(tmp_path).setup()
    from test_turn_labels import reach

    reach(t, "marking")
    t.write("round.json", "{not json")
    nxt = t.turn()["next"]
    assert "invalid JSON" in nxt["fix"][0] and nxt["mark"]["form"] == t.p("round.json")


def test_the_file_that_goes_with_the_first_message_is_named_each_time_it_is_printed(tmp_path):
    t = Turns(tmp_path).setup()
    t.begin()
    t.write("sealed_questions.md", Q_KEYS)
    assert "attach" not in t.turn()["next"]
    info = t.read_json("work.json")
    info["first_message"]["attach"] = ["/w/cards.txt"]
    t.write("work.json", info)
    nxt = t.turn()["next"]
    assert nxt["attach"] == ["/w/cards.txt"] and "attached to the message" in nxt["send"]


# ---------------------------------------------------------------- another device saves in between


def play_to(t, out, files_, stop):
    from test_turn_labels import advance

    for _ in range(40):
        if stop(out):
            return out
        out = advance(t, out, files_)
    raise AssertionError(out["phase"])


@pytest.mark.parametrize("when", ["saved", "closed", "asked"])
def test_a_round_goes_on_after_another_device_saved_and_the_job_was_read_again(tmp_path, when):
    """Two devices, their closes crossed: applied again on the fresh read, the job named the
    ledger's next round as its own, so `turn` said no round was open."""
    from test_turn_labels import learner

    here, there = tmp_path / "a", tmp_path / "b"
    a, b = learner(here, "questions_one_step"), learner(there, "questions_one_step")
    a.page = b.page = False
    b.store()
    shutil.rmtree(b.p("store"))
    shutil.copytree(a.store(), b.p("store"))
    shared = a.p("store")
    out_a, out_b = a.begin(), b.begin()
    from test_turn_case import authored

    written = authored(a)
    waits = {"asked": "asked", "saved": "reflection", "closed": "closed"}[when]
    out_a = play_to(
        a, out_a, written, lambda o: o["phase"] == waits and o["next"]["then"] != PRINTED
    )
    if when != "asked":
        a.run("publish", "--work", a.path)
    # the other device plays its round whole, and the shared folder holds it
    if when == "asked":
        play_to(b, out_b, written, lambda o: o["phase"] == "closed")
        b.run("publish", "--work", b.path, "--to", shared)
        a.run("settings", "--work", a.path, "--config", '{"session_minutes": 45}')
    else:
        shutil.rmtree(b.p("store"))
        shutil.copytree(shared, b.p("store"))
        play_to(b, out_b, written, lambda o: o["phase"] == "closed")
        b.run("publish", "--work", b.path, "--to", shared)
    if when == "saved":
        out_a = play_to(a, out_a, written, lambda o: o["phase"] == "closed")
    r = json.loads(a.run("open", "--work", a.path, "--store", shared, "--reread").stdout)
    assert r["ok"]
    if when == "asked":
        assert a.turn("--label", "answer", input="Q1 B")["phase"] == "marking"
        out_a = play_to(a, a.turn(), written, lambda o: o["phase"] == "closed")
    sent = a.turn("--sent", input="Saved.")
    assert sent["phase"] == "closed" and sent["next"]["then"] == "turn --prepare"
    a.run("publish", "--work", a.path)
    st = a.read_json("store", "data", "state.json")
    assert [s["id"] for s in st["sessions"]] == ["S0001", "S0002"]
    assert all(s["reflection"] for s in st["sessions"])


@pytest.mark.parametrize("shape", ["questions_one_step", "case_only"])
def test_a_second_round_in_the_same_work_folder_starts_afresh(tmp_path, shape):
    """The first round's drafts stayed, so the second stood at its feedback with nothing out."""
    from examples import cme
    from test_turn_case import authored
    from test_turn_labels import learner

    assert set(cme.DRAFT_FILES.values()) <= set(cme.ROUND_FILES)
    t = learner(tmp_path, shape)
    for sid in ("S0001", "S0002"):
        out = t.begin()
        assert out["phase"] == "writing" and not os.path.exists(t.p("draft.md"))
        play_to(t, out, authored(t), lambda o: o["phase"] == "closed")
        t.turn("--sent", input="Saved.")
        t.publish()
        assert t.read_ledger()["sessions"][-1]["id"] == sid
