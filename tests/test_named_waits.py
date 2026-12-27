"""The waits of a round by name (issue #922). `timing.waits` says what `waiting` is made of: the
opening, the questions' feedback, Stage 2, the final feedback, the learner's own time between the
messages of one answer, and an unnamed rest; they add up to it. `timing.waits_outside` holds the save
and the close, which are no part of it. Made-up rounds, played with the commands, read from what they
print and publish."""

import json
import os

import pytest

from conftest import REFLECTION, ROUND, SEALED_CASE, SEALED_QUESTIONS
from examples import cme
from test_late_reflection import saved_unreflected
from test_resume import Round, learner_with, new_conversation
from test_store import Device, ledger
from test_timing import DAY, Timed
from test_turn import REFLECTION as SAID
from test_turn import fill_reflection


def at(clock):
    """08:00 or 08:00:07, on the day."""
    return "%sT%sZ" % (DAY, clock if clock.count(":") == 2 else clock + ":00")


CLOSED_LATE = (("sent:close", "08:45"), ("usage-note", None))


class Clock(Timed):
    """A round played command by command, each at the time given."""

    def go(self, *steps):
        """Play `steps`, (what, when) pairs; returns what the last save or close printed."""
        w, out = ("--work", self.path), None
        if not os.path.exists(self.store("data", "state.json")):
            self.init(today="2026-11-01")
        for what, when in steps:
            t = ("--at", at(when)) if when else ()
            kind, part = (what.split(":") + [None])[:2]
            if kind == "start":
                self.cmd("start", *w, "--store", self.store(), *t)
                self.write("sealed_questions.md", SEALED_QUESTIONS)
                self.write("sealed_case.md", SEALED_CASE)
                self.write(
                    "round.json", dict(ROUND, log_id=self.read_json("times.json")["session"])
                )
            elif kind == "present":
                self.run("present", *w, "--block", part, *t)
            elif kind == "sent":
                name = dict(cme.SENT_FILES).get(part)
                if name:
                    self.write(name, "one two")
                self.cmd("sent", *w, "--part", part, *t)
            elif kind == "answer":
                self.n = getattr(self, "n", 0) + 1
                self.cmd("answer", *w, "--part", part, "--text", "words %d" % self.n, *t)
            elif kind == "close":
                self.write("B.md", "### Discussion\n\nNone.")
                out = self.cmd("close", *w, "--reflection", json.dumps(REFLECTION), *t)
            elif kind == "usage-note":
                self.cmd("usage-note", *w, "--usage", '{"requests": 1}')
            else:
                out = self.cmd(kind, *w, *t)
        return out

    def entry(self):
        """The round in the ledger as it would be published."""
        return self.read_json("publish", "data", "state.json")["sessions"][-1]


@pytest.fixture
def c(tmp_path):
    return Clock(tmp_path)


WHOLE = (
    ("start", "08:00"),
    ("sent:questions", "08:01"),
    ("answer:questions", "08:09"),
    ("sent:questions_feedback", "08:11"),
    ("answer:case", "08:21"),
    ("sent:stage2", "08:22:30"),
    ("answer:final", "08:28"),
    ("sent:feedback", "08:31"),
    ("save", "08:32"),
    ("answer:reflection", "08:40"),
    ("close", "08:42"),
) + CLOSED_LATE


def moved(steps=WHOLE, **times):
    """`steps` with some of them at another time (None: not taken), named with _ for the colon."""
    new = {k.replace("_", ":", 1): v for k, v in times.items()}
    assert set(new) <= {w for w, _ in steps}
    return [(w, new.get(w, t)) for w, t in steps if new.get(w, t) or w == "usage-note"]


def minutes(waits):
    return {k: w["minutes"] for k, w in (waits or {}).items()}


def adds_up(timing):
    total = round(sum(w["minutes"] for w in timing.get("waits", {}).values()), 1)
    return total == timing["waiting"]


# ---- a whole round ------------------------------------------------------------------------------


def test_each_wait_has_its_name_and_the_save_and_the_close_stand_outside(c):
    c.go(*WHOLE)
    s = c.entry()
    t = s["timing"]
    assert minutes(t["waits"]) == {
        "opening": 1.0,
        "questions_feedback": 2.0,
        "stage2": 1.5,
        "feedback": 3.0,
    }
    assert t["waiting"] == 7.5 and adds_up(t)
    assert t["waits_outside"] == {"close": {"minutes": 5.0}}  # 08:40 to 08:45, the close within
    # defined as before: the round ends at the reflection, 8 + 10 + 5.5 answering, 9 reading
    assert (s["minutes"], t["answering"], t["reading"], t["idle_cut"]) == (40, 23.5, 9.0, 0.0)
    assert s["ended_at"] == at("08:40")


def test_a_later_save_or_close_changes_no_older_figure(tmp_path):
    base, slow = Clock(tmp_path / "a"), Clock(tmp_path / "b")
    for w in (base, slow):
        os.makedirs(w.path, exist_ok=True)
    base.go(*WHOLE)
    slow.go(*moved(save="08:39", close="08:52", sent_close="08:54"))
    a, b = base.entry(), slow.entry()
    outside = [e["timing"].pop("waits_outside") for e in (a, b)]
    assert outside == [{"close": {"minutes": 5.0}}, {"close": {"minutes": 14.0}}]
    assert (a["minutes"], a["timing"]) == (b["minutes"], b["timing"])


def test_the_save_is_a_wait_only_where_the_reflection_arrived_before_it(c):
    c.go(*moved(save="08:41"))  # the app's copy times the arrival, 08:40
    t = c.entry()["timing"]
    assert t["waits_outside"] == {"save": {"minutes": 1.0}, "close": {"minutes": 5.0}}
    assert adds_up(t) and t["waiting"] == 7.5


def test_a_reflection_in_the_second_of_the_save_did_not_wait_for_it(c):
    c.go(*moved(save="08:40"))
    assert c.entry()["timing"]["waits_outside"] == {"close": {"minutes": 5.0}}


def test_another_session_named_gains_no_wait_from_this_rounds_clock(c):
    c.go(*WHOLE[:11])  # its closing message never filed: no close wait
    c.publish()
    c.forget_job()
    c.go(*WHOLE[:-1])
    c.cmd("usage-note", "--work", c.path, "--usage", '{"requests": 1}', "--session", "S0001")
    first, second = c.read_json("publish", "data", "state.json")["sessions"]
    assert (first["id"], second["id"]) == ("S0001", "S0002")
    assert first["usage"]["host"] == {"requests": 1} and "waits_outside" not in first["timing"]


def test_the_saves_wait_is_filed_by_the_close_itself(c):
    c.go(*moved(save="08:41")[:-2])
    assert c.entry()["timing"]["waits_outside"] == {"save": {"minutes": 1.0}}


def test_a_reflection_in_two_messages_is_waited_on_from_the_second(c):
    steps = list(WHOLE)
    steps.insert(steps.index(("close", "08:42")), ("answer:reflection", "08:41"))
    c.go(*steps)
    t = c.entry()["timing"]
    assert t["waits_outside"] == {"close": {"minutes": 4.0}} and t["waiting"] == 7.5


def test_a_reflection_given_to_close_alone_arrived_with_it(c):
    c.go(*moved(answer_reflection=None))
    assert c.entry()["timing"]["waits_outside"] == {"close": {"minutes": 3.0}}


# ---- the time between the messages of one answer ------------------------------------------------


def test_the_time_between_the_messages_of_one_answer_is_the_learners_own(c):
    steps = list(WHOLE)
    steps.insert(2, ("answer:questions", "08:02"))
    steps.insert(3, ("answer:notes", "08:04"))  # a question of his in between changes nothing
    steps.insert(7, ("answer:case", "08:20"))
    c.go(*steps)
    t = c.entry()["timing"]
    assert minutes(t["waits"])["split_answer"] == 8.0  # 7 on the questions, 1 on Stage 1
    assert minutes(t["waits"])["questions_feedback"] == 2.0 and minutes(t["waits"])["stage2"] == 1.5
    assert t["waiting"] == 15.5 and adds_up(t) and "unnamed" not in t["waits"]
    assert t["questions_feedback"]["complete"] == 2.0  # the older field as it was


# ---- the cut at 15 minutes ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "steps, field, name, wait",
    [
        (moved(sent_questions="08:08", start="07:50"), "waits", "opening", (15.0, 3.0)),
        (
            moved(answer_questions="08:02", sent_questions_feedback="08:20"),
            "waits",
            "questions_feedback",
            (15.0, 3.0),
        ),
        (moved(answer_case="08:12", sent_stage2="08:27:30"), "waits", "stage2", (15.0, 0.5)),
        (moved(answer_final="08:23", sent_feedback="08:38:02"), "waits", "feedback", (15.0, 0.1)),
        (moved(save="08:56", close="08:57", sent_close="08:58"), "waits_outside", "save", (15, 1)),
        (moved(sent_close="09:00"), "waits_outside", "close", (17.0, 3.0)),  # 2 min, then 18
    ],
)
def test_a_stretch_cut_is_marked_at_its_own_wait_and_no_other(c, steps, field, name, wait):
    c.go(*sorted(steps, key=lambda s: s[1] or "09:59"))
    t = c.entry()["timing"]
    assert t[field][name] == {"minutes": wait[0], "cut": wait[1]}
    marked = [n for f in ("waits", "waits_outside") for n, w in t.get(f, {}).items() if "cut" in w]
    assert marked == ([name, "close"] if name == "save" else [name])  # the close holds the save
    assert adds_up(t)
    assert t["idle_cut"] == (round(wait[1], 1) if field == "waits" and wait[1] > 0.1 else 0.0)


def test_a_split_answer_over_fifteen_minutes_is_marked_as_the_learners(c):
    steps = [("start", "07:40"), ("sent:questions", "07:41"), ("answer:questions", "07:45")]
    c.go(*(steps + list(WHOLE[2:])))
    t = c.entry()["timing"]
    assert t["waits"]["split_answer"] == {"minutes": 15.0, "cut": 9.0} and adds_up(t)
    assert "cut" not in t["waits"]["questions_feedback"]


# ---- the sum on awkward numbers -----------------------------------------------------------------


@pytest.mark.parametrize(
    "opening, first, stage2, feedback",
    [
        (4, 4, 4, 4),  # 16 s are 0.3; four times 4 s, each rounded alone, 0.4
        (2, 2, 2, 2),  # 8 s are 0.1; each alone 0.0
        (9, 9, 9, 9),
        (3, 3, 3, 0),
        (7, 61, 125, 301),
        (59, 59, 59, 59),
        (1, 899, 901, 5),
        (15, 15, 15, 15),
    ],
)
def test_what_is_filed_adds_up_exactly(c, opening, first, stage2, feedback):
    def after(clock, s):
        m = int(clock[:2]) * 3600 + int(clock[3:5]) * 60 + s
        return "%02d:%02d:%02d" % (m // 3600, m // 60 % 60, m % 60)

    waits = {
        "opening": opening,
        "questions_feedback": first,
        "stage2": stage2,
        "feedback": feedback,
    }
    c.go(
        ("start", "08:00"),
        ("sent:questions", after("08:00", opening)),
        ("answer:questions", "08:09"),
        ("sent:questions_feedback", after("08:09", first)),
        ("answer:case", "08:30"),
        ("sent:stage2", after("08:30", stage2)),
        ("answer:final", "08:50"),
        ("sent:feedback", after("08:50", feedback)),
        ("save", "08:58"),
    )
    t = c.entry()["timing"]
    assert t["waiting"] == round(sum(min(s, 900) for s in waits.values()) / 60.0, 1)
    assert adds_up(t)
    # a wait of no time is none; each filed one is within a tenth of what it was
    assert set(t["waits"]) == {n for n, s in waits.items() if s}
    for name, w in t["waits"].items():
        assert abs(w["minutes"] - min(waits[name], 900) / 60.0) < 0.1


def test_a_tenth_lost_in_rounding_goes_to_the_wait_that_lost_most(c):
    c.go(
        ("start", "08:00"),
        ("sent:questions", "08:00:09"),
        ("answer:questions", "08:09"),
        ("sent:feedback", "08:09:04"),
        ("save", "08:10"),
    )
    t = c.entry()["timing"]  # 9 and 4 s are 0.15 and 0.07 minutes, together 0.2
    assert t["waiting"] == 0.2 and minutes(t["waits"]) == {"opening": 0.1, "feedback": 0.1}


# ---- the rounds that lack a part ----------------------------------------------------------------


@pytest.mark.parametrize(
    "steps, waits, outside",
    [
        (  # no case: its one feedback is the final one
            moved(
                sent_questions_feedback=None, answer_case=None, sent_stage2=None, answer_final=None
            ),
            {"opening": 1.0, "feedback": 15.0},
            {"close": 5.0},
        ),
        (  # the case first: the short questions follow Stage 1, a wait without a name
            (
                ("start", "08:00"),
                ("sent:case", "08:01"),
                ("answer:case", "08:09"),
                ("sent:questions", "08:11"),
                ("answer:questions", "08:15"),
                ("sent:stage2", "08:16"),
                ("answer:final", "08:20"),
                ("sent:feedback", "08:23"),
                ("save", "08:24"),
                ("answer:reflection", "08:30"),
                ("close", "08:31"),
                ("sent:close", "08:32"),
                ("usage-note", None),
            ),
            {"opening": 1.0, "stage2": 1.0, "feedback": 3.0, "unnamed": 2.0},
            {"close": 2.0},
        ),
        # no reflection, and one whose closing message was never filed
        (
            WHOLE[:9],
            {"opening": 1.0, "questions_feedback": 2.0, "stage2": 1.5, "feedback": 3.0},
            {},
        ),
        (
            WHOLE[:11],
            {"opening": 1.0, "questions_feedback": 2.0, "stage2": 1.5, "feedback": 3.0},
            {},
        ),
        # stamps that never came: the time stays, without a name
        (
            moved(sent_stage2=None),
            {"opening": 1.0, "questions_feedback": 2.0, "feedback": 3.0, "unnamed": 7.0},
            {"close": 5.0},
        ),
        (
            moved(sent_questions=None),
            {"questions_feedback": 2.0, "stage2": 1.5, "feedback": 3.0, "unnamed": 9.0},
            {"close": 5.0},
        ),
        (  # the first message and the answers to it never filed: no one's wait
            moved(sent_questions=None, answer_questions=None),
            {"stage2": 1.5, "feedback": 3.0, "unnamed": 11.0},
            {"close": 5.0},
        ),
    ],
)
def test_a_round_has_only_the_waits_it_had(c, steps, waits, outside):
    c.go(*steps)
    t = c.entry()["timing"]
    assert minutes(t["waits"]) == waits and minutes(t.get("waits_outside")) == outside
    assert adds_up(t)


def test_without_an_answer_filed_there_is_no_timing_and_nothing_is_added_to_it(c):
    c.go(
        *[
            s
            for s in moved(answer_reflection=None)
            if not s[0].startswith("answer:") and s[0] != "usage-note"
        ]
    )
    assert "timing" not in c.entry()
    c.go(("answer:notes", "08:50"), ("usage-note", None))
    assert "timing" not in c.entry()


# ---- through `turn`, as a round is played -------------------------------------------------------


def turned(tmp_path, shape):
    t = learner_with(tmp_path, shape)
    r = Round(t)
    out = r.begin()
    return t, r, out


def published(t, sid):
    with open(t.store("data", "sessions", sid + ".json"), "rb") as fh:
        return fh.read()


def last(t):
    return t.read_ledger()["sessions"][-1]


@pytest.mark.parametrize(
    "shape, names",
    [
        ("questions_unfolding", {"opening", "questions_feedback", "stage2", "feedback"}),
        ("questions_one_step", {"opening", "questions_feedback", "feedback"}),
        ("case_first", {"opening", "stage2", "feedback", "unnamed"}),
        ("case_only", {"opening", "stage2", "feedback"}),
        ("questions", {"opening", "feedback"}),
    ],
)
def test_a_round_through_turn_files_its_waits_and_the_close_with_its_usage(tmp_path, shape, names):
    t, r, out = turned(tmp_path, shape)
    r.play(out)
    timing = last(t)["timing"]
    assert set(timing["waits"]) == names and adds_up(timing)
    assert "waits_outside" not in timing  # the closing message went out after the close was filed
    before, log = last(t), published(t, "S0001")
    out = t.run_json("--today", DAY, "usage-note", "--work", t.path)
    t.publish()
    after = last(t)
    assert set(after["timing"].pop("waits_outside")) == {"close"}
    for e in (before, after):
        e.pop("usage")
    assert after == before  # nothing else of an entry already published
    assert out["ok"] and published(t, "S0001") == log  # the log is not touched
    again = t.run_json("--today", DAY, "usage-note", "--work", t.path)
    t.publish()
    assert again["ok"] and set(last(t)["timing"]["waits_outside"]) == {"close"}
    assert t.run_json("--today", DAY, "open", "--work", t.path, "--store", t.store())["ok"]


@pytest.mark.parametrize(
    "phase, names",
    [
        ("marking", {"opening", "feedback"}),  # the short questions answered
        ("case", {"opening", "questions_feedback"}),
        ("final", {"opening", "questions_feedback", "stage2"}),
    ],
)
def test_a_round_ended_early_has_the_waits_up_to_there(tmp_path, phase, names):
    """Ended in the learner's own turn, what follows counts as his, as it always has: the final
    feedback is then no part of `waiting`."""
    t, r, out = turned(tmp_path, "questions_unfolding")
    while out["phase"] != phase:
        out = r.step(out)
    out = r.learner("end-round", "I have to stop here.")
    while out["phase"] != "reflection":
        out = r.step(out)
    timing = last(t)["timing"]
    assert set(timing["waits"]) == names and adds_up(timing) and "waits_outside" not in timing


def test_a_reflection_given_in_a_later_chat_leaves_the_rounds_waits_as_saved(tmp_path):
    t = saved_unreflected(tmp_path)
    before = last(t)["timing"]
    n = new_conversation(t)
    n.begin("--at", at("10:00"))
    n.turn("--label", "reflection", "--at", at("10:01"), input=SAID)
    fill_reflection(n)
    assert n.turn("--at", at("10:03"))["phase"] == "late_closed"
    n.run_json("--today", DAY, "usage-note", "--work", n.path, "--usage", '{"requests": 1}')
    n.publish()
    s = n.read_ledger()["sessions"][0]
    assert s["reflection"] and s["timing"] == before and "waits" in before


def test_the_close_filed_late_goes_onto_another_devices_save(tmp_path):
    """The publish refused because the phone saved first: the step is applied again on its ledger."""
    shared = tmp_path / "store"
    a = Device(tmp_path / "laptop", shared).setup()
    b = Device(tmp_path / "phone", shared)
    a.start(DAY, "--at", at("08:00"))
    a.play_to_feedback(start=False).save()
    a.reflect()
    a.push()
    first = ledger(a)["sessions"][0]["timing"]
    assert "close" not in first.get("waits_outside", {})
    stamps = a.read_json("times.json")
    stamps["stamps"] = [
        {"what": "start", "at": at("08:00")},
        {"what": "answer:reflection", "at": at("08:40")},
        {"what": "close", "at": at("08:41")},
    ]
    a.write("times.json", stamps)
    a.run_json("sent", "--work", a.path, "--part", "close", "--at", at("08:42"))
    a.run_json("usage-note", "--work", a.path, "--usage", '{"requests": 7}')
    b.open(today=DAY)
    b.run_json("settings", "--work", b.path, "--config", '{"lab_units": "SI"}')
    b.push()
    out = a.push()
    assert [s["cmd"] for s in out["rebased"]["steps"] if s["applied"] is True] == ["usage-note"]
    st = ledger(a)
    assert st["config"]["lab_units"] == "SI"
    timing = st["sessions"][0]["timing"]
    assert timing["waits_outside"] == {"close": {"minutes": 2.0}}
    assert dict(timing, waits_outside=None) == dict(first, waits_outside=None)


# ---- stats, and older entries -------------------------------------------------------------------


def with_rounds(work, *timings):
    work.init(today="2026-11-01")
    st = work.read_ledger()
    st["sessions"] = [
        {
            "id": "S%04d" % (i + 1),
            "date": DAY,
            "minutes": 40,
            "mcqs": 3,
            "format": "unfolding",
            "items": [],
            "topics": [],
            "timing": dict({"answering": 20.0, "reading": 10.0, "idle_cut": 0.0}, **t),
        }
        for i, t in enumerate(timings)
    ]
    st["next_id"] = "S%04d" % (len(timings) + 1)
    work.write_ledger(st)
    work.open(today=DAY)
    return work


def wait(minutes, **more):
    return dict({"minutes": minutes}, **more)


OLDER = {"waiting": 9.0, "feedback": {"whole": True, "complete": 2.0}}


def test_stats_shows_the_waits_by_round_and_as_medians_of_the_rounds_that_had_them(work):
    one = {"waits": {"stage2": wait(1.0), "unnamed": wait(3.0)}, "waiting": 4.0}
    two = {
        "waits": {"stage2": wait(15.0, cut=2.0)},
        "waits_outside": {"save": wait(0.5), "close": wait(1.5)},
        "waiting": 15.0,
    }
    with_rounds(work, OLDER, one, two)
    out = work.run_json("--today", DAY, "stats", "--work", work.path)["timing"]
    assert out["timed_rounds"] == 3 and out["median_waiting"] == 9.0
    assert out["waits"] == {
        "stage2": {"median_minutes": 8.0, "rounds": 2, "rounds_cut": 1},
        "unnamed": {"median_minutes": 3.0, "rounds": 1},
    }
    assert out["waits_outside"] == {
        "save": {"median_minutes": 0.5, "rounds": 1},
        "close": {"median_minutes": 1.5, "rounds": 1},
    }
    assert out["by_round"] == [
        {"session": "S0001", "date": DAY, "waiting": 9.0},
        dict({"session": "S0002", "date": DAY}, **one),
        dict({"session": "S0003", "date": DAY}, **two),
    ]
    assert "never add them" in out["waits_note"]


def test_an_older_entry_validates_and_a_malformed_wait_is_refused_by_name(work):
    good = {"waits": {"stage2": wait(1)}, "waits_outside": {"close": wait(0.0, cut=1.5)}}
    with_rounds(work, OLDER, dict(good, waiting=1.0))
    assert work.run_json("validate", work.store("data", "state.json"))["ok"]
    for bad, said in (
        ({"waits": []}, "S0001 timing.waits is not an object"),
        ({"waits_outside": 3}, "timing.waits_outside is not an object"),
        ({"waits": {"close": wait(1)}}, "timing.waits.close is not a wait"),
        ({"waits_outside": {"stage2": wait(1)}}, "waits_outside.stage2 is not a wait"),
        ({"waits": {"stage2": 4}}, "waits.stage2 is not an object with its minutes"),
        ({"waits": {"stage2": {"cut": 4}}}, "waits.stage2 is not an object with its minutes"),
        ({"waits": {"stage2": wait(-1)}}, "waits.stage2.minutes is not a number of 0 or more"),
        ({"waits": {"stage2": wait(True)}}, "waits.stage2.minutes is not a number"),
        ({"waits": {"stage2": wait(1, cut="x")}}, "waits.stage2.cut is not a number"),
        ({"waits": {"stage2": wait(1, why=1)}}, "waits.stage2.why is not minutes or cut"),
    ):
        st = work.read_ledger()
        st["sessions"][0]["timing"] = dict(OLDER, **bad)
        work.write_ledger(st)
        r = work.run("validate", work.store("data", "state.json"), ok=False)
        assert r.returncode and said in r.stdout, (bad, r.stdout)
        work.forget_job()
        work.open(today=DAY)
        shown = work.run_json("--today", DAY, "stats", "--work", work.path)["timing"]
        assert shown["timed_rounds"] == 2  # left out where it is no wait, never a crash
