"""Issue #138 (ADR 0020): `cme.py turn`, one engine call per step of a round. It reads the round's
phase from the work folder, files the learner's message under the label the assistant gave it or
the text the assistant just sent, runs the engine's commands as its internal steps and prints one
`next`. Here: a round of short questions only, start to close; rounds with a case are in
test_turn_case.py (#139)."""

import json
import os
import re
from pathlib import Path

import pytest

import examples
from conftest import SKILL, Work, engine_source
from examples import cme
from test_cards import Q_CARDS, kit_q, verdicts
from test_finish_prepare import evidence
from test_first_message import any_topic
from test_forms import fill
from test_keys import Q_KEYS

DAY = "2026-11-01"
NO_CASE = {"mcqs": 1, "focused": 1, "case": False}
ANSWERS = "Q1 B sure\nQ2: lumbar puncture, CT sensitivity falls after six hours"
PROMPT = "**Quick reflection** (about a minute)\n1. Comfort with each area, 1–5: _"
FEEDBACK = (
    "Abbreviations: LP, lumbar puncture.\n\n**Q1** — correct.\n\n**Q2** — LP after a late normal CT, well "
    "reasoned.\n\n%s\n" % PROMPT
)
PRINTED = "turn --sent --printed"  # `then` for a message that is `present`'s text alone (#714)
REFLECTION = "Comfort 4 and 4. Own rating 3. Solid: anaemia. Shaky: headache work-up."


def at(hhmm):
    return "%sT%s:00Z" % (DAY, hhmm)


class Turns(Work):
    """A learner with a questions-only mix, and the assistant's side of `turn`."""

    def setup(self, config=None):
        self.init(today=DAY, config=dict(NO_CASE, **(config or {})))
        return self

    def turn(self, *extra, input=None, ok=True, today=None):
        r = self.run(
            *(("--today", today) if today else ()),
            "turn",
            "--work",
            self.path,
            *extra,
            input=input,
            ok=ok,
        )
        return json.loads(r.stdout) if ok else r

    page = True  # the store a page (read with a version); False: a folder

    def begin(self, *extra):
        return self.turn(
            "--store", self.store(), *(("--version", "3") if self.page else ()), *extra, today=DAY
        )


@pytest.fixture
def t(tmp_path):
    return Turns(tmp_path).setup()


def sent_first(out_start, out_present):
    """The first message as the assistant sends it: the `say` lines, then `present`."""
    return "\n\n".join(
        [s["line"] for s in out_start["next"]["say"]] + [out_present["next"]["present"]]
    )


def fill_reflection(t):
    r = t.read_json("reflection.json")
    r["topic_comfort"] = {k: 4 for k in r["topic_comfort"]}
    r["performance"], r["solid"], r["gaps"] = 3, "anaemia", "headache work-up"
    t.write("reflection.json", r)
    t.write(
        "B.md",
        "### Discussion (verbatim)\n\nNone.\n\n### Grade changes\n\nNone.\n\n### Coded analysis\n\nTEST 2.\n",
    )


def play(t, until=None, cards=False, deck=None):
    """A round written now, through `turn` alone; returns every output by step name. `cards`: the
    author wrote cards and the checker verified them; `deck`: the close's `--deck` (a page store)."""
    outs = {"start": t.begin("--at", at("08:00"))}
    if until == "start":
        return outs
    t.write("sealed_questions.md", Q_KEYS)  # the author's work
    if cards:
        t.write("kit_questions.md", kit_q(*Q_CARDS))
        t.write(
            "evidence_questions.md", verdicts(*[c.split("\n")[1][len("fact: ") :] for c in Q_CARDS])
        )
    outs["present"] = t.turn("--at", at("08:01"))
    outs["sent_first"] = t.turn(
        "--sent", "--at", at("08:02"), input=sent_first(outs["start"], outs["present"])
    )
    if until == "asked":
        return outs
    outs["answer"] = t.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
    outs["unmarked"] = t.turn()
    t.write("round.json", fill(t.read_json("round.json")))
    outs["draft"] = t.turn()
    outs["sent_feedback"] = t.turn("--sent", "--at", at("08:14"), input=FEEDBACK)
    deck_args = ("--deck", json.dumps(deck)) if deck is not None else ()
    outs["save"] = t.turn(
        "--at", at("08:15"), *deck_args
    )  # a page store's save sends the cards (deck.md §2)
    outs["reflection"] = t.turn("--label", "reflection", "--at", at("08:20"), input=REFLECTION)
    fill_reflection(t)
    outs["close"] = t.turn("--at", at("08:21"))
    outs["sent_close"] = t.turn("--sent", input="Saved: S0001, score 5.")
    return outs


def written(t):
    """[(name, text)]: the final feedback as an examiner writes it from the draft, piece by piece: the
    finished blocks as they stand, the live parts written, the comment lines out. [] for a draft
    that is not cut (#928)."""
    draft = Path(t.p("draft.md")).read_text(encoding="utf-8")
    rest = re.split(r"^<!-- piece: (.+) -->\n", draft, flags=re.M)[1:]
    out = []
    for name, text in zip(rest[::2], rest[1::2]):
        text = re.sub(r"<!-- notes: .*?<!-- /notes -->\n?", "", text, flags=re.S)
        text = re.sub(r"<!--.*?-->\n?", "", text, flags=re.S)
        text = text.replace("[live: the reflection prompt]", PROMPT)
        text = re.sub(r"\[live: point (\S+).*?\]\n", r"\1 A made-up rule.\n", text, flags=re.S)
        text = re.sub(r"\[live:.*?\]", "Written live for %s." % name, text, flags=re.S)
        out.append((name, (text if out else "Abbreviations: none.\n\n" + text).strip()))
    return out


def final_feedback(t):
    """The same as one message; a made-up one for a draft that is not cut."""
    return "\n\n".join(text for _, text in written(t)) or FEEDBACK


def files(nxt):
    return [os.path.basename(r["file"]) for r in nxt.get("read") or []]


# ---------------------------------------------------------------- the whole round


def test_a_questions_only_round_runs_start_to_close_through_turn_alone(t):
    o = play(t)
    phases = {k: v["phase"] for k, v in o.items()}
    assert phases == {
        "start": "writing",
        "present": "asked",
        "sent_first": "asked",
        "answer": "marking",
        "unmarked": "marking",
        "draft": "feedback",
        "sent_feedback": "saving",
        "save": "reflection",
        "reflection": "closing",
        "close": "closed",
        "sent_close": "closed",
    }
    assert (
        [
            o[k]["next"]["then"]
            for k in (
                "start",
                "present",
                "sent_first",
                "answer",
                "unmarked",
                "draft",
                "sent_feedback",
                "save",
                "reflection",
                "close",
                "sent_close",
            )
        ]
        == [
            "turn",
            "turn --sent --printed",
            "wait",
            "turn",
            "turn",
            "turn --sent --piece Q1",  # the feedback, item by item (#929); given whole here, as one message
            "turn",
            "wait",
            "turn",
            "turn --sent",
            "turn --prepare",
        ]
    )
    assert o["sent_first"]["next"]["expect"] == [
        "answer",
        "notes",
        "end-round",
        "topic-stop",
        "card-request",
    ]
    assert o["save"]["next"]["expect"] == [
        "reflection",
        "notes",
        "dispute",
        "set-score",
        "topic-stop",
        "card-request",
    ]
    # the marks come before the draft: the refusal is a `fix`, the form named
    assert "marks before text" in o["unmarked"]["next"]["fix"][0]
    assert o["unmarked"]["next"]["mark"]["form"] == t.p("round.json")
    assert o["draft"]["next"]["draft"] == t.p("draft.md")
    # recorded and closed as the commands would have
    st = t.read_json("publish", "data", "state.json")
    s = st["sessions"][-1]
    assert s["id"] == "S0001" and [i["type"] for i in s["items"]] == ["mcq", "focused"]
    assert s["self_performance"] == 3 and s["reflection"] and st["unreflected"] is None
    assert [f["as"] for f in o["save"]["next"]["publish"]["files"]][-1] == "data/state.json"
    assert o["save"]["next"]["publish"]["store"] == "page"
    assert o["save"]["next"]["end"] == "Saved so far; your reflection completes the record."
    assert (
        o["close"]["next"]["publish"]["files"]
        and o["close"]["next"]["result"]["session_id"] == "S0001"
    )
    assert files(o["sent_close"]["next"]) == ["preparing.md"]
    # the round's steps are the job's steps, as the commands run alone note them (a rebase replays them)
    assert [s["cmd"] for s in t.read_json("work.json")["steps"]] == ["save", "close"]


def test_sent_text_is_the_logs_copy_and_times_the_round(t):
    o = play(t)
    with open(t.p("feedback.md"), encoding="utf-8") as fh:
        assert fh.read() == FEEDBACK
    doc = t.read_json("publish", "data", "sessions", "S0001.json")
    assert FEEDBACK.strip() in doc["transcript"]
    assert sent_first(o["start"], o["present"]).split("\n\n")[-1].strip() in doc["transcript"]
    stamps = {e["what"]: e["at"] for e in t.read_json("times.json")["stamps"]}
    assert stamps["sent:questions"] == at("08:02")  # when the first message went out, from --sent
    assert stamps["answer:questions"] == at("08:10")
    assert stamps["sent:feedback"] == at("08:14")
    assert stamps["answer:reflection"] == at("08:20")
    assert s_minutes(t) == 20  # 08:02 → 08:21 answering, waiting and reading
    assert (
        o["sent_feedback"]["filed"] == "sent:feedback"
        and o["sent_first"]["filed"] == "sent:questions"
    )


def s_minutes(t):
    return t.read_json("publish", "data", "state.json")["sessions"][-1]["minutes"]


def test_a_message_that_does_not_fit_the_phase_is_refused_in_one_line(t):
    play(t, until="asked")
    r = t.turn("--label", "reflection", input="Comfort 4", ok=False)
    assert r.returncode == 2
    err = json.loads(r.stdout)["error"]
    assert "\n" not in err and "phase asked" in err and "answer, notes" in err
    assert t.turn("--sent", input="anything", ok=False).returncode == 2
    assert t.turn("--label", "answer", input="", ok=False).returncode == 2
    assert not os.path.exists(t.p("round.json"))


def test_notes_are_filed_without_moving_the_round(t):
    play(t, until="asked")
    out = t.turn("--label", "notes", input="Can I change Q1 to C?")
    assert (
        out["phase"] == "asked" and out["filed"] == "notes:notes" and out["next"]["then"] == "wait"
    )
    assert "<!-- answers: notes -->\nCan I change Q1 to C?" in Path(t.p("answers.md")).read_text(
        encoding="utf-8"
    )


def test_the_first_message_not_holding_the_questions_as_presented_is_flagged(t):
    play(t, until="start")
    t.write("sealed_questions.md", Q_KEYS)
    t.turn()
    out = t.turn("--sent", input="Today's round: something else entirely.")
    assert "exactly as `present` printed" in out["next"]["fix"][0]


def test_a_running_round_is_not_started_again_and_no_round_is_not_carried_on(t):
    assert t.turn(ok=False).returncode == 2  # nothing open
    play(t, until="asked")
    r = t.turn("--store", t.store(), ok=False)
    assert r.returncode == 2 and "under way" in json.loads(r.stdout)["error"]


# ---------------------------------------------------------------- next.read


def test_next_read_lists_the_references_whose_triggers_hold(t):
    o = play(t)
    assert files(o["start"]["next"]) == ["unprepared.md"]
    # one brief, composed for the round, the coding and the episodes in it (ADR 0050): with the answer
    # only what it sets off; no checker ran here, so the part has no evidence file and its
    # verification list is the examiner's (#484)
    assert files(o["sent_first"]["next"]) == ["brief_examiner.md"]
    assert files(o["answer"]["next"]) == ["grading_verify.md"]
    assert files(o["reflection"]["next"]) == ["session_log.md"]
    for r in sum((v["next"].get("read") or [] for v in o.values()), []):
        assert os.path.isfile(r["file"])
        assert r["file"].startswith((os.path.join(SKILL, "references"), t.p("brief_")))
    # what only the learner's words set off is never in it
    named = set(sum((files(v["next"]) for v in o.values()), []))
    assert not named & {"disputes.md", "drills.md"}
    assert "evidence_depth.md" not in named  # every item at depth 1 on a fresh ledger


def test_the_episodes_go_to_spotify_only_where_the_learner_asked(tmp_path):
    # issue #817: off unless turned on, and nothing without listening
    for n, (config, named) in enumerate(
        (({}, False), ({"spotify": True}, True), ({"spotify": True, "listening": False}, False))
    ):
        (tmp_path / str(n)).mkdir()
        t = Turns(tmp_path / str(n)).setup(config=config)
        play(t, until="asked")
        brief = Path(t.p("brief_examiner.md")).read_text(encoding="utf-8")
        assert ("<!-- spotify.md -->" in brief) is named, config
        assert ("<!-- listening.md -->" in brief) is (config.get("listening") is not False)


def test_listening_off_drops_its_reference(tmp_path):
    t = Turns(tmp_path).setup(config={"listening": False})
    play(t, until="asked")
    out = t.turn("--label", "answer", input=ANSWERS)
    assert files(out["next"]) == ["grading_verify.md"]
    brief = Path(t.p("brief_examiner.md")).read_text(encoding="utf-8")
    assert "<!-- coding.md -->" in brief and "<!-- listening.md -->" not in brief


def test_the_conditional_publishing_files_are_named_only_when_their_trigger_holds(tmp_path):
    """#484: a folder (or carried files) reads publishing_stores.md beside publishing.md, a page
    does not; the page's update is read only when index.html is in the publish set."""
    t = Turns(tmp_path)
    t.page = False
    t.setup()
    o = play(t, until="asked")
    assert files(o["sent_first"]["next"]) == ["brief_examiner.md"]
    brief = Path(t.p("brief_examiner.md")).read_text(encoding="utf-8")
    assert "<!-- publishing_stores.md -->" in brief
    turn = load_turn()
    assert turn.publishing_reads({"files": [{"as": "data/state.json"}]}) == []
    (update,) = turn.publishing_reads({"files": [{"as": "index.html"}]})
    assert os.path.basename(update["file"]) == "publishing_page_update.md"
    assert os.path.isfile(update["file"]) and "section" not in update


def test_answered_reads_depth_and_positions_from_what_answer_printed():
    turn = load_turn()
    E = engine_stub()
    out = {"depth": {"Q1": {"level": 2}}, "positions": {"Q2": [{"point": "x"}]}}
    nxt = turn.answered(E, "/nonexistent-work", out)
    names = [os.path.basename(r["file"]) for r in nxt["read"]]
    assert "evidence_depth.md" in names and "disputes.md" in names


# ---------------------------------------------------------------- blinding

SECRETS = ("SEALED", "SECRET", "KEY Q", "RUBRIC-", "Ferritin", "stem_summary", "Correct:")


def prepared_store(t):
    """A questions-only round prepared into the store, as the last close leaves it."""
    t.open(today=DAY)
    t.run("--today", DAY, "prepare", "--work", t.path)
    st = t.read_ledger()
    plan = any_topic(st, t.read_json("next", "plan.json"))
    for name, text in examples.sealed_files(st, plan).items():
        t.write(os.path.join("next", name), text)
    t.write(os.path.join("next", "evidence_questions.md"), evidence(0))
    assert t.run_json("finish-prepare", "--work", t.path)["stashed"] is True
    t.publish()
    t.forget_job()
    return plan


def topics_of(plan):
    return [it["topic"] for it in plan["items"] if it.get("topic")]


def assert_blind(outs, plan_topics, extra=()):
    for name, out in outs.items():
        text = json.dumps(out, ensure_ascii=False)
        for word in SECRETS + tuple(plan_topics) + tuple(extra):
            assert word not in text, (name, word)


def test_no_next_before_the_answers_carries_the_questions_content_prepared_round(tmp_path):
    t = Turns(tmp_path).setup()
    plan = prepared_store(t)
    start = t.begin()
    assert start["phase"] == "asked" and start["next"]["keep"]["prepared"]["used"] is True
    present = start["next"]["present"]
    assert "Example stem 1" in present
    sent = t.turn(
        "--sent", input="\n\n".join([s["line"] for s in start["next"]["say"]] + [present])
    )
    notes = t.turn("--label", "notes", input="Is Q1 about anaemia?")
    on = t.turn()
    outs = {"start": start, "sent": sent, "notes": notes, "on": on}
    # the presented text is allowed once, in `present`; nothing else of the part, anywhere
    start_rest = dict(start, next=dict(start["next"], present=None))
    assert_blind(dict(outs, start=start_rest), topics_of(plan))
    # the sealed files are named by path only, for helpers to read, never opened into `next`
    for h in sent["next"].get("helpers") or []:
        assert "sealed_questions.md" in h["brief"] or "author.md" in h["brief"]
    # once the answers are filed the seal lifts for this part: `next` may point into it
    answered = t.turn("--label", "answer", input="Q1 B")
    assert t.p("sealed_questions.md") in answered["next"]["open"]
    assert t.p("evidence_questions.md") in answered["next"]["open"]


def test_no_next_before_the_answers_carries_the_questions_content_written_round(t):
    o = play(t, until="asked")
    plan = t.read_json("plan.json")
    o = dict(o, present=dict(o["present"], next=dict(o["present"]["next"], present=None)))
    assert_blind(
        o, topics_of(plan), extra=("Iron deficiency", "Thunderclap", "HEME-01", "NEURO-04")
    )


# ---------------------------------------------------------------- the module


def load_turn():
    path = os.path.join(SKILL, "scripts", "turn.py")
    module = {"__name__": "turn_under_test", "__file__": path}
    exec(compile(Path(path).read_text(encoding="utf-8"), path, "exec"), module)
    return type("Turn", (), module)


def engine_stub():
    class E:
        SEALED_FILES = cme.SEALED_FILES
        EVIDENCE_FOR = cme.EVIDENCE_FOR
        CmeError = cme.CmeError
        ANSWERS_FILE = cme.ANSWERS_FILE
        answer_blocks = staticmethod(cme.answer_blocks)

        @staticmethod
        def in_work(work, name):
            return None

        @staticmethod
        def work_info(work):
            return {}

        @staticmethod
        def current_ledger(work, info):
            raise cme.CmeError("none")

    return E


def test_the_round_logic_is_its_own_file_beside_the_engine_and_ships_with_the_skill():
    for name in (
        "turn.py",
        "turn_sent.py",
        "turn_copies.py",
        "turn_briefs.py",
    ):  # parts of it, loaded from beside it
        path = os.path.join(SKILL, "scripts", name)
        assert os.path.isfile(path)
        src = Path(path).read_text(encoding="utf-8")
        imports = set(re.findall(r"^import (\w+)|^from (\w+)", src, re.M))
        assert {a or b for a, b in imports} <= {"contextlib", "io", "json", "os", "re", "sys"}
    assert "cmd_turn" in engine_source()


SENT_NAMES = ("turn_sent", "pieces_open", "first_filed", "file_first_late", "first_late_next")


def test_the_filing_of_what_was_sent_is_a_part_of_turn_in_its_own_file():
    """#683: turn.py loads turn_sent.py from beside it and hands it its own names as `T`, read
    when used; the functions turn.py calls are the part's own, and no source of them is left."""
    turn = load_turn()
    part = turn.SENT
    assert (
        os.path.samefile(os.path.dirname(part.__file__), os.path.join(SKILL, "scripts"))
        and os.path.basename(part.__file__) == "turn_sent.py"
    )
    src = Path(os.path.join(SKILL, "scripts", "turn.py")).read_text(encoding="utf-8")
    for name in SENT_NAMES:
        assert getattr(turn, name) is getattr(part, name)
        assert getattr(part, name).__code__.co_filename == part.__file__
        assert "def %s(" % name not in src
    assert part.T.step is turn.step and part.T.QFEEDBACK == "questions_feedback"
    assert part.T.behind_the_scenes is turn.behind_the_scenes  # defined after the load


def test_turn_runs_as_a_real_process_too(tmp_path):
    t = Turns(tmp_path).setup()
    t.process = True
    out = t.begin()
    assert out["ok"] and out["phase"] == "writing"


# ---------------------------------------------------------------- run again (review of #146)


def test_turn_run_again_before_the_first_message_is_filed_prints_it_again(t):
    """`present` already noted the first part as out; a `turn` with nothing given before `--sent`
    must not lose the text (nor skip the `--sent` that starts the helpers)."""
    o = play(t, until="start")
    t.write("sealed_questions.md", Q_KEYS)
    first = t.turn("--at", at("08:01"))
    again = t.turn()
    assert again["phase"] == "asked" and again["next"]["present"] == first["next"]["present"]
    assert again["next"]["then"] == "turn --sent --printed"
    sent = t.turn("--sent", "--at", at("08:02"), input=sent_first(o["start"], first))
    assert "fix" not in sent["next"]
    assert t.turn()["next"] == {
        "then": "wait",
        "expect": ["answer", "notes", "end-round", "topic-stop", "card-request"],
    }
    assert t.turn("--sent", input="again", ok=False).returncode == 2  # never filed twice
    plan = t.read_json("plan.json")
    assert_blind(
        {"again": dict(again, next=dict(again["next"], present=None))},
        topics_of(plan),
        extra=("Iron deficiency", "Thunderclap", "HEME-01", "NEURO-04"),
    )


def test_turn_run_again_in_a_prepared_round_before_sent_prints_the_questions_again(tmp_path):
    t = Turns(tmp_path).setup()
    plan = prepared_store(t)
    start = t.begin()
    again = t.turn()
    assert (
        again["next"]["present"] == start["next"]["present"]
        and again["next"]["then"] == "turn --sent --printed"
    )
    assert_blind({"again": dict(again, next=dict(again["next"], present=None))}, topics_of(plan))


def test_the_close_run_again_after_it_was_sent_asks_for_no_second_close(t):
    play(t)
    stamps = len(t.read_json("times.json")["stamps"])
    out = t.turn()
    assert out["phase"] == "closed" and out["next"]["then"] == "done"
    assert "send" not in out["next"] and out["next"]["publish"]["files"]
    assert t.read_json("publish", "data", "state.json")["sessions"][-1]["id"] == "S0001"
    assert len(t.read_json("publish", "data", "state.json")["sessions"]) == 1
    assert len(t.read_json("times.json")["stamps"]) >= stamps


def test_the_feedback_and_the_close_are_filed_once(t):
    play(t, until="asked")
    t.turn("--label", "answer", input=ANSWERS)
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    t.turn("--sent", "--at", at("08:14"), input=FEEDBACK)
    r = t.turn("--sent", input="another feedback", ok=False)
    assert r.returncode == 2 and "phase (saving)" in json.loads(r.stdout)["error"]
    with open(t.p("feedback.md"), encoding="utf-8") as fh:
        assert fh.read() == FEEDBACK
    assert [
        e["at"] for e in t.read_json("times.json")["stamps"] if e["what"] == "sent:feedback"
    ] == [at("08:14")]
    t.turn()
    t.turn("--label", "reflection", input=REFLECTION)
    fill_reflection(t)
    t.turn()
    t.turn("--sent", "--at", at("08:30"), input="Saved.")
    assert t.turn("--sent", "--at", at("08:40"), input="Saved again.", ok=False).returncode == 2
    assert [e["at"] for e in t.read_json("times.json")["stamps"] if e["what"] == "sent:close"] == [
        at("08:30")
    ]


# ---------------------------------------------------------------- the Anki file at the close (#132)


def test_the_close_names_the_anki_file_to_attach_beside_the_deck_on_a_page_store(t):
    o = play(
        t, cards=True, deck={"url": "https://claude.ai/public/artifacts/0b4e-deck", "summary": None}
    )
    saved = o["save"]["next"]
    assert "deck" not in saved["publish"]  # with the store's files, not in a publish of their own
    assert "cards/S0001.json" in [f["as"] for f in saved["publish"]["files"]]
    assert any("deck" in s["line"] for s in saved["say"])  # sent at the save
    assert "deck" not in o["close"]["next"]["publish"]  # nothing left for the close to send
    nxt = o["close"]["next"]
    anki = nxt["result"]["cards"]["anki"]
    assert os.path.isfile(anki) and os.path.basename(anki) == "clinical-cme-cards-S0001.txt"
    assert nxt["attach"] == [anki]  # the file still goes with the close
    assert "attach" not in nxt["publish"]  # it goes with the message, not to the store
    assert "`attach`" in nxt["send"] and "attached" in nxt["send"]
    # the close sent: run again after a correction, nothing is attached a second time
    again = t.turn()["next"]
    assert "attach" not in again and "attach" not in again["publish"] and again["then"] == "done"


def test_a_folder_store_has_no_deck_the_close_attaches_the_anki_file_alone(t):
    t.page = False
    o = play(t, cards=True)
    assert o["close"]["next"]["publish"]["store"] == "folder"
    nxt = o["close"]["next"]
    assert "deck" not in nxt["publish"] and nxt["attach"] == [nxt["result"]["cards"]["anki"]]
    assert "`attach`" in nxt["send"]


def test_a_close_without_cards_attaches_nothing(t):
    nxt = play(t)["close"]["next"]
    assert "attach" not in nxt and "attach" not in nxt["publish"] and "attach" not in nxt["send"]


def test_turn_store_takes_starts_one_off_options_for_this_round_only(t):
    """#141: SKILL.md starts every round with `turn --store`, so `start`'s one-off options (requests.md
    §3) go through it: here one MCQ and no focused question, the settings left as they were."""
    out = t.begin("--mcqs", "1", "--focused", "0", "--no-prepared")
    assert out["phase"] == "writing"
    counts = t.read_json("plan.json")["counts"]
    assert counts["mcqs"] == 1 and not counts.get("focused") and not counts.get("case")
    assert "1 MCQ" in out["next"]["say"][0]["line"]


def test_turn_store_takes_the_case_for_this_round_and_names_nothing_of_it(t):
    """#141: "I want the case today" (requests.md §3) is `turn --store … --case`: the round's case is
    planned and written now, and `next` names nothing of it (no topic, no sealed file)."""
    out = t.begin("--case", "--mcqs", "0", "--focused", "0")
    plan = t.read_json("plan.json")
    assert out["phase"] == "writing" and plan["counts"] == {"mcqs": 0, "focused": 0, "case": 1}
    text = json.dumps(out["next"])
    assert "sealed_case" not in text and "kit_case" not in text and "evidence_case" not in text
    case = next(it for it in plan["items"] if it["slot"] == "case")
    assert case["topic"] not in text and case["label"].split(" (")[0] not in text


def test_a_page_store_s_save_asks_for_the_deck_first_and_sends_the_cards_without_the_reflection(t):
    """The cards reach the deck at the save, so a round whose reflection never comes is not held
    back: `turn` asks for the deck's summary before saving, and the save sends the cards."""
    play(t, until="asked", cards=True)
    t.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    fed = t.turn("--sent", "--at", at("08:14"), input=FEEDBACK)["next"]
    assert fed["then"].startswith("turn --deck") and "deck.md" in files(fed) and fed["mark"]
    again = t.turn("--at", at("08:15"))  # run without it: asked again, nothing saved
    assert again["phase"] == "saving" and again["next"]["then"].startswith("turn --deck")
    out = t.turn(
        "--at",
        at("08:15"),
        "--deck",
        json.dumps({"summary": None}),
    )
    assert out["phase"] == "reflection"
    sent = out["next"]["result"]["deck"]
    assert sent["cards"] == len(Q_CARDS) and sent["home"] == "page" and sent["files"] == []
    assert "cards/S0001.json" in [f["as"] for f in out["next"]["publish"]["files"]]
    led = json.loads(Path(t.pub("data", "state.json")).read_text())["deck"]
    assert (
        led["owed"] == [] and "S0001" in led["sessions"]
    )  # not owed: no close needed for the deck
    assert "deck" not in out["next"]["result"].get("cards", {})


def test_the_save_tells_the_learner_their_card_suggestions_are_with_the_author(t):
    """A suggestion read at the save goes to the next preparation: the learner hears so, once,
    before the reflection, by count only."""
    play(t, until="asked", cards=True)
    t.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    t.turn("--sent", "--at", at("08:14"), input=FEEDBACK)
    fact = "ferritin/iron-deficiency/threshold"
    summary = {
        "format": 1,
        "updated": "2026-11-01",
        "merged": [],
        "suggested": [
            {"fact": fact, "topic": "HEME-01", "tags": ["HEME-01"], "text": "SECRET-SUGGESTION"}
        ],
    }
    out = t.turn(
        "--at",
        at("08:15"),
        "--deck",
        json.dumps({"url": "https://claude.ai/public/artifacts/0b4e-deck", "summary": summary}),
    )
    lines = [s["line"] for s in out["next"]["say"]]
    assert any("their card suggestion is with the author" in x for x in lines)
    assert "SECRET-SUGGESTION" not in json.dumps(out["next"]["say"])


def checker_models(t):
    """The checkers `turn` asks for once the author has written the questions."""
    outs = play(t, until="asked")
    start = outs["start"]
    models = [
        h["model"]
        for o in outs.values()
        for h in o["next"].get("helpers") or []
        if h["role"] == "checker"
    ]
    authors = [h["model"] for h in start["next"].get("helpers") or [] if h["role"] == "author"]
    return start["next"]["keep"]["usage"]["min_model"], models, authors


def test_the_checker_runs_on_the_usage_preset_s_model_and_the_author_on_opus(t):
    """ADR 0023, issue #452: with Full the author is Opus (Full's floor; a conversation on a higher
    tier no longer makes it the most costly helper); the checker is Opus with either preset (ADR
    0035); `next.keep.usage.min_model` is the lowest model (tier and version) the preset is meant for, and the
    examiner warns before a round started below it."""
    floor, checkers, authors = checker_models(t)
    assert (
        floor == "Claude Opus 5.5"
        and checkers
        and set(checkers) == {"opus"}
        and set(authors) <= {"opus"}
    )


def test_economy_runs_every_helper_on_opus_and_is_meant_for_opus_or_above(tmp_path):
    """ADR 0035 (issue #468): nothing below Opus, in either preset."""
    floor, checkers, authors = checker_models(Turns(tmp_path).setup(config={"usage": "economy"}))
    assert (
        floor == "Claude Opus 5.5"
        and checkers
        and set(checkers) == {"opus"}
        and set(authors) <= {"opus"}
    )


def test_no_preset_names_a_model_below_opus():
    """ADR 0035: every preset's author and checker is Opus, and its floor an Opus model."""
    for name, work in cme.USAGE_WORK.items():
        assert work["author"] == "opus" and work["checker"] == "opus", name
        assert work["min_model"].startswith("Claude Opus"), name


def test_a_learner_who_keeps_a_library_is_sent_to_bring_in_its_small_files(t):
    """Issue #273: the check ladder starts with the library's small files, before the round is
    written; a learner without one never sees the setting or the reference."""
    out = t.begin()
    assert "library" not in out["next"]["keep"] and "evidence_library.md" not in files(out["next"])
    other = Path(t.path) / "other"
    other.mkdir()
    t2 = Turns(other).setup()
    store = t2.store()
    path = os.path.join(store, "data", "state.json")
    with open(path, encoding="utf-8") as f:
        st = json.load(f)
    st["profile"]["library"] = "someone/their-library"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(st, f)
    out = t2.begin()
    assert out["next"]["keep"]["library"] == "someone/their-library"
    assert files(out["next"]) == ["unprepared.md", "evidence_library.md"]


def test_nothing_is_fetched_while_the_learner_answers_but_a_repository(tmp_path):
    """#839: the public bank's bundle was, for a search while grading (#801). A bank on the page, or
    none, has nothing to bring; a repository's is below (#844)."""
    for name, on in (("on", True), ("off", False)):
        (tmp_path / name).mkdir()
        t = Turns(tmp_path / name).setup(config={"claims_first": on})
        nxt = play(t, until="asked")["sent_first"]["next"]
        assert "fetch" not in nxt and nxt["then"] == "wait"


@pytest.mark.parametrize("bank, want", [("ann/widget-bank", "ann/widget-bank"), ("page", None)])
def test_a_bank_in_a_repository_is_brought_while_the_learner_answers(tmp_path, bank, want):
    """#844: after the first message the learner's repository is brought again. A bank on the page is
    searched as it is here: nothing to fetch."""
    t = Turns(tmp_path).setup(config={"claims_first": True})
    path = os.path.join(t.store(), "data", "state.json")
    st = json.loads(Path(path).read_text(encoding="utf-8"))
    st["config"]["claims_bank"] = bank  # as `settings` leaves it once the bank was asked about
    Path(path).write_text(json.dumps(st), encoding="utf-8")
    nxt = play(t, until="asked")["sent_first"]["next"]
    assert nxt["then"] == "wait"
    if want is None:
        assert "fetch" not in nxt
    else:
        assert want in nxt["fetch"]["run"] and "curl" not in nxt["fetch"]["run"]
