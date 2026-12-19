"""Issue #176: a new conversation offers the last saved round's missing reflection before the next round.

The store's last round was saved (its final feedback out) and its reflection never came: the old
conversation stopped there. `turn --store` (a plain start, or `--resume`) then opens the work folder
on the store and sends one message, the offer, before anything of the next round is planned. The
reflection is filed as in a round (`turn --label reflection`) and closed by the late path (store.md
§6), then `turn` starts the round; a skip (`turn` with nothing given) starts it at once, and the
ledger is then what it was before the offer existed: the next save finalises the old round as
"reflection skipped"."""

import json
import os

import pytest

from test_resume import _T, ANSWER_Q, Round, lines, new_conversation, recorded
from test_turn import REFLECTION, Turns, at, fill_reflection


def saved_unreflected(tmp_path, page=False):
    """A learner whose first round was saved and whose conversation stopped before the reflection."""
    t = Turns(os.path.join(str(tmp_path), "old"))
    os.makedirs(t.path)
    t.page = page
    t.setup()
    r = Round(t)
    out = r.begin()
    while out["phase"] != "reflection":
        out = r.step(out)  # saved and published
    assert t.read_ledger()["unreflected"] == "S0001"
    return t


# the old round's topics, as the blueprint labels them (the reflection form's order)
AREAS = "Anemia workup (inpatient); Altered mental status / delirium"


def offer_line(n):
    return _T.LATE_OFFER % ("today", _T.LATE_AREAS % AREAS)


def play_round(n, out):
    """The round after the offer, played to its close as test_resume's Round plays one."""
    r = Round(n)
    r.say = [s["line"] for s in out["next"].get("say") or []]
    r.clock = 30
    return r.play(out)


def ledger_without_noise(n):
    """The ledger as published, without what differs between two runs of the same rounds."""
    st = n.read_ledger()
    for key in ("updated", "written", "sha", "applied_steps", "jobs", "writes"):
        st.pop(key, None)
    for key in [
        k for k in st["config"] if k.endswith("_set_at")
    ]:  # set at the learner's setup, by the clock
        st["config"].pop(key)
    for s in st["sessions"]:
        for key in ("minutes", "timing", "job", "usage"):  # usage: what `turn` noted (#669)
            s.pop(key, None)
    return st


# ---------------------------------------------------------------- the offer


@pytest.mark.parametrize("resume", [False, True])
def test_a_new_conversation_offers_the_missing_reflection_first_in_one_line(tmp_path, resume):
    n = new_conversation(saved_unreflected(tmp_path))
    out = n.begin(*(("--resume",) if resume else ()), "--at", at("10:00"))
    nxt = out["next"]
    assert out["phase"] == "late_reflection"
    assert nxt["say"] == [{"line": offer_line(n), "as": "word for word"}]
    assert nxt["then"] == "wait" and nxt["expect"] == ["reflection"] and "turn" in nxt["decline"]
    assert "present" not in nxt and not os.path.exists(n.p("plan.json")), (
        "nothing of the round before the offer"
    )
    assert n.read_json("work.json")["late_reflection"]["session"] == "S0001"


def test_an_offer_on_many_areas_counts_them_instead_of_naming_them(tmp_path):
    """A round of up to 16 items: the offer stays one short line."""
    t = saved_unreflected(tmp_path)
    st = t.read_ledger()
    sess = st["sessions"][0]
    sess["items"] = [
        dict(sess["items"][0], topic="T%d" % i) for i in range(_T.LATE_AREAS_LISTED + 3)
    ]
    with open(t.store("data", "state.json"), "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    n = new_conversation(t)
    line = n.begin("--at", at("10:00"))["next"]["say"][0]["line"]
    assert line == _T.LATE_OFFER % ("today", _T.LATE_AREAS_MANY % (_T.LATE_AREAS_LISTED + 3))


def test_no_offer_without_a_missing_reflection(tmp_path):
    t = Turns(os.path.join(str(tmp_path), "old"))
    os.makedirs(t.path)
    t.page = False
    t.setup()
    out = t.begin("--at", at("08:00"))
    assert out["phase"] == "writing" and "late_reflection" not in t.read_json("work.json")


def test_while_the_offer_waits_only_the_reflection_is_filed_and_store_is_refused(tmp_path):
    n = new_conversation(saved_unreflected(tmp_path))
    n.begin("--at", at("10:00"))
    r = n.turn("--label", "notes", input="skip", ok=False)
    assert r.returncode and _T.LATE_WHY in r.stdout + r.stderr
    r = n.turn("--store", n.store(), ok=False)
    assert r.returncode and "turn --label reflection" in r.stdout + r.stderr
    assert not os.path.exists(n.p("answers.md")), "nothing filed"


def test_a_publish_refused_after_the_late_close_keeps_the_offer_on_the_reread(tmp_path):
    """`open --reread` (a refused publish) rebuilds work.json: the job goes on in its phase."""
    n = new_conversation(saved_unreflected(tmp_path))
    n.begin("--at", at("10:00"))
    n.turn("--label", "reflection", "--at", at("10:01"), input=REFLECTION)
    fill_reflection(n)
    assert n.turn("--at", at("10:02"))["phase"] == "late_closed"
    n.run_json("open", "--work", n.path, "--store", n.store(), "--reread")
    out = n.turn("--at", at("10:03"))
    assert out["phase"] == "writing" and out["next"]["say"][0]["line"] == _T.LATE_SAVED % "today"


# ---------------------------------------------------------------- the reflection given


@pytest.mark.parametrize("resume", [False, True])
def test_the_reflection_given_is_filed_and_closed_then_the_round_starts(tmp_path, resume):
    n = new_conversation(saved_unreflected(tmp_path))
    n.begin(*(("--resume",) if resume else ()), "--at", at("10:00"))
    out = n.turn("--label", "reflection", "--at", at("10:01"), input=REFLECTION)
    assert out["phase"] == "late_closing" and out["filed"] == "reflection:reflection"
    assert out["next"]["mark"]["form"].endswith("reflection.json") and out["next"]["then"] == "turn"
    assert "fix" not in out["next"], "the folder store holds the session document"
    fill_reflection(n)
    out = n.turn("--at", at("10:03"))
    nxt = out["next"]
    assert out["phase"] == "late_closed" and nxt["then"] == "turn" and nxt["publish"]["files"]
    assert "say" not in nxt and "present" not in nxt
    n.publish()
    st = n.read_ledger()
    assert st["unreflected"] is None and st["sessions"][0]["reflection"]
    assert not st["sessions"][0]["reflection"].get("skipped")
    doc = n.read_json("store", "data", "sessions", "S0001.json")
    assert doc["reflected"] is True and REFLECTION in doc["closing"]

    out = n.turn("--at", at("10:04"))
    nxt = out["next"]
    assert out["phase"] == "writing"
    say = [s["line"] for s in nxt["say"]]
    assert say[0] == _T.LATE_SAVED % "today"
    if resume:
        assert say[1] == lines.after(_T.RESUME_LAST_FULL, _T.RESUME_NEW)
    assert not set(say) & {
        offer_line(n),
        "The last round was saved without its reflection, and stays so.",
    }
    assert "late_reflection" not in n.read_json("work.json")
    play_round(n, out)
    sessions, docs, unreflected = recorded(n)
    assert [(s["id"], s["reflected"]) for s in sessions] == [("S0001", True), ("S0002", True)]
    assert unreflected is None and ANSWER_Q.splitlines()[0] in docs["S0002"]
    assert not n.read_ledger()["sessions"][0]["reflection"].get("skipped")


def test_a_session_document_not_read_is_asked_for_before_the_close(tmp_path):
    n = new_conversation(saved_unreflected(tmp_path, page=True))
    os.remove(n.store("data", "sessions", "S0001.json"))
    kept = os.path.join(os.path.dirname(n.path), "S0001.json")
    old = os.path.join(os.path.dirname(n.path), "old", "store", "data", "sessions", "S0001.json")
    n.begin("--at", at("10:00"))
    out = n.turn("--label", "reflection", "--at", at("10:01"), input=REFLECTION)
    assert any("data/sessions/S0001.json" in f for f in out["next"]["fix"])
    fill_reflection(n)
    out = n.turn("--at", at("10:02"))
    assert out["phase"] == "late_closing" and any(
        "session file of S0001" in f for f in out["next"]["fix"]
    )
    with open(old, encoding="utf-8") as fh, open(kept, "w", encoding="utf-8") as out_fh:
        out_fh.write(fh.read())
    os.replace(kept, n.store("data", "sessions", "S0001.json"))
    out = n.turn("--at", at("10:03"))
    assert out["phase"] == "late_closed" and out["next"]["publish"]["files"]


# ---------------------------------------------------------------- the reflection skipped


@pytest.mark.parametrize("resume", [False, True])
def test_a_skip_starts_the_round_and_records_what_a_start_without_the_offer_records(
    tmp_path, resume
):
    extra = ("--resume",) if resume else ()
    n = new_conversation(saved_unreflected(tmp_path / "a"))
    n.begin(*extra, "--at", at("10:00"))
    out = n.turn("--at", at("10:01"))  # the learner said skip: nothing filed
    nxt = out["next"]
    assert out["phase"] == "writing" and "late_reflection" not in n.read_json("work.json")
    say = [s["line"] for s in nxt["say"]]
    assert offer_line(n) not in say and _T.LATE_SAVED % "today" not in say
    assert "The last round was saved without its reflection, and stays so." not in say
    if resume:
        assert say[0] == lines.after(_T.RESUME_LAST_UNREFLECTED, _T.RESUME_NEW)
    assert not os.path.exists(n.p("answers.md"))
    play_round(n, out)

    # the same rounds without any offer: `start --store` as the older commands start a round
    c = new_conversation(saved_unreflected(tmp_path / "b"))
    c.run(
        "--today",
        "2026-11-01",
        "start",
        "--work",
        c.path,
        "--store",
        c.store(),
        "--at",
        at("10:01"),
    )
    play_round(c, {"phase": "writing", "next": {}})

    assert recorded(n) == recorded(c)
    a, b = ledger_without_noise(n), ledger_without_noise(c)
    assert a["sessions"][0]["reflection"] == {"skipped": True}
    assert a == b
