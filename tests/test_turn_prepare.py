"""Issue #143 (ADR 0020, its note of 2026-12-10): `cme.py turn --prepare`, the next round prepared
ahead with the same `next`-driven shape as a round. Each call reads where the preparation stands from
the job's `next/` folder and the publish set, takes the step it waits for (`prepare`,
`finish-prepare`, `finish-prepare --revised`, `tag-checks --results`) and prints one `next`: the
helpers to start (author, checkers, tag checkers), what to publish, and the call that comes after.
Here: prepare-only from a fixture ledger to a published, tag-checked prepared round; after the close
of a round played through `turn`; the one pass back; the review sweep; no helpers; and the old
commands, which write the same files; a call repeated, a work folder copied, a publish refused
and the store read again; the deck's summary asked for while a round that rewrites cards is not stashed."""

import json
import os
import shutil
import subprocess

import pytest

import examples
from conftest import Work, load_engine
from test_cards import card, verdicts
from test_deck import SUMMARY, URL, close, page_round
from test_deck_feedback import HEME
from test_deck_suggest import DAY2, suggested
from test_finish_prepare import edit, evidence
from test_guideline_tags import ALL_TAGS, Learner, lines
from test_turn import Turns, play

DAY = "2026-11-27"
CONTENT = ("Topic ", "Angle ", "Decision ", "SECRET", "SEALED", "Example stem", "stem_summary")


def turn(w, *extra, today=DAY, ok=True):
    r = w.run(
        *(("--today", today) if today else ()), "turn", "--work", w.path, "--prepare", *extra, ok=ok
    )
    return json.loads(r.stdout)


def roles(nxt):
    return [(h["role"], h.get("wait"), h.get("after")) for h in nxt.get("helpers") or []]


def take_aside(w, names):
    """What the helpers write, taken out of next/ so that the preparation is seen before they ran."""
    kept = {}
    for n in names:
        path = w.p("next", n)
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                kept[n] = fh.read()
            os.remove(path)
    return kept


def put_back(w, kept):
    for n, text in kept.items():
        w.write(os.path.join("next", n), text)


def assert_blind(outs):
    text = json.dumps(outs, ensure_ascii=False)
    for word in CONTENT:
        assert word not in text, word
    for tag in ALL_TAGS:
        assert '"%s"' % tag not in text and "[%s]" % tag not in text, tag


@pytest.fixture
def learner(tmp_path):
    return Learner(tmp_path / "w").setup(tmp_path)


# ---------------------------------------------------------------- prepare only, end to end


def test_prepare_only_runs_from_the_store_to_a_published_tag_checked_round(learner):
    outs = {"plan": turn(learner, "--store", learner.store())}
    o = outs["plan"]
    assert o["phase"] == "prepare_writing" and o["next"]["then"] == "turn --prepare"
    assert roles(o["next"]) == [("author", True, None)]
    brief = o["next"]["helpers"][0]["brief"]
    # questions and a case: the questions with their kit first (issue #387)
    assert "Parts: questions+kit" in brief and learner.p("next", "plan.json") in brief
    assert o["next"]["result"]["tag_checks"]["count"] > 0
    # the author writes the round; the checkers have not run yet
    listed = learner.listed()
    learner.draft(lines(listed))
    checked = take_aside(
        learner,
        ["evidence_questions.md", "evidence_case.md"]
        + [n for n in os.listdir(learner.p("next")) if n.startswith("tag_results_")],
    )
    outs["check"] = o = turn(learner)
    assert o["phase"] == "prepare_checking" and o["next"]["then"] == "turn --prepare"
    assert roles(o["next"]) == [
        ("checker", True, None),
        ("checker", True, None),
        ("tag checker", True, None),
    ]
    briefs = [h["brief"] for h in o["next"]["helpers"]]
    assert learner.p("next", "evidence_questions.md") in briefs[0]
    assert learner.p("next", "evidence_case.md") in briefs[1]
    assert learner.p("next", "tag_results_1.md") in briefs[2] and "tag_check.md" in briefs[2]
    # run again before they are done: the same helpers, nothing stashed
    assert roles(turn(learner)["next"]) == roles(o["next"])
    put_back(learner, checked)
    outs["finish"] = o = turn(learner)
    assert o["phase"] == "prepared" and o["next"]["then"] == "done"
    assert o["next"]["result"]["stashed"] is True
    assert o["next"]["result"]["tag_checks"]["filed"] == len(listed)
    pub = o["next"]["publish"]
    assert pub["store"] == "folder" and pub["run"].endswith("publish --work %s" % learner.path)
    assert [f["as"] for f in pub["files"]] == [
        "data/page.json",
        "data/guidelines.json",
        "data/prepared.json",
        "data/state.json",
    ]
    assert o["next"]["say"] == [{"line": "Next round prepared.", "as": "word for word"}]
    assert_blind(outs)
    # published, the next session starts with it, the tags checked
    learner.publish()
    learner.forget_job()
    assert learner.start("2026-11-28")["prepared"]["used"] is True
    doc = learner.read_json("store", "data", "guidelines.json")
    assert {r["tag"] for r in doc["records"]} == set(listed)


def test_a_round_already_prepared_is_one_line_and_done(learner):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    assert turn(learner)["phase"] == "prepared"
    learner.publish()
    learner.forget_job()
    o = turn(learner, "--store", learner.store())
    assert o["phase"] == "prepare" and o["next"]["then"] == "done"
    assert o["next"]["say"][0]["line"] == "A round is already prepared."
    assert o["next"]["result"] == {"prepare": False, "why": "a round is already prepared"}


def test_the_one_pass_back_then_revised_stashes(learner):
    first = turn(learner, "--store", learner.store())
    again = turn(learner)  # the author's call run again before it wrote: the same helper, one id
    assert again["next"]["helpers"] and [h["id"] for h in again["next"]["helpers"]] == [
        h["id"] for h in first["next"]["helpers"]
    ]
    assert not any(h["id"].endswith(":r") for h in first["next"]["helpers"])  # the first pass
    plan = learner.read_json("next", "plan.json")
    item = plan["tag_checks"]["items"][0]
    learner.draft(
        lines([item], "superseded", item + " NEW")
        + lines([t for t in learner.listed() if t != item])
    )
    learner.write(os.path.join("next", "evidence_case.md"), evidence(0, claims=3, not_verified=3))
    o = turn(learner)
    assert o["phase"] == "prepare_revising" and o["next"]["then"] == "turn --prepare"
    assert roles(o["next"]) == [
        ("checker", True, None),
        ("author", True, "the checkers above are done"),
    ]
    assert "Parts: revise" in o["next"]["helpers"][1]["brief"]
    assert learner.p("next", "evidence_case.md") in o["next"]["helpers"][0]["brief"]
    # #744 review: the re-check's checker has the first check's brief, not its id, so a revised
    # preparation files both checkers' tokens; the same call run again keeps its ids
    E = load_engine()
    retry = o["next"]["helpers"][0]
    first_id = E.helper_id("preparation", "checker", retry["brief"])
    assert retry["id"] == first_id + ":r"
    assert o["next"]["helpers"][1]["id"].endswith(":r")
    times = os.path.join(os.path.dirname(learner.path), "times")
    os.makedirs(times)
    E.save_json({"session": "S0009"}, os.path.join(times, E.TIMES_FILE))
    figures = [(first_id, 90000), (retry["id"], 80000)]
    E.note_turn_load(times, "preparation", None, helper_tokens=figures)
    E.note_turn_load(times, "preparation", None, helper_tokens=figures)
    got = E.usage_helpers(E.read_times(times), "S0009")
    assert (got["count"], got["tokens"]) == (2, 170000)
    assert o["next"]["result"]["stashed"] is False and "next" not in o["next"]["result"]
    assert not os.path.isfile(learner.pub("data", "prepared.json"))
    done = turn(learner)
    assert done["phase"] == "prepared" and done["next"]["result"]["revised"] is True
    assert any(w.startswith("accepted after one retry") for w in done["next"]["result"]["warnings"])
    assert_blind({"back": o, "done": done})


def test_a_key_header_problem_goes_back_to_the_author_with_the_problems(learner):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    edit(learner, "sealed_case.md", "setting: ward\n", "")
    o = turn(learner)
    assert o["phase"] == "prepare_finishing" and o["next"]["then"] == "turn --prepare"
    assert roles(o["next"]) == [("author", True, None)]
    brief = o["next"]["helpers"][0]["brief"]
    assert "Parts: headers" in brief and "'setting' is missing" in brief
    edit(learner, "sealed_case.md", "patient: ", "setting: ward\npatient: ")
    assert turn(learner)["phase"] == "prepared"


def test_an_evidence_file_without_its_lines_goes_back_to_its_checker(learner):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    learner.write(os.path.join("next", "evidence_questions.md"), "nothing checked\n")
    o = turn(learner)
    assert o["phase"] == "prepare_finishing" and roles(o["next"]) == [("checker", True, None)]
    assert learner.p("next", "evidence_questions.md") in o["next"]["helpers"][0]["brief"]


def test_the_review_sweep_is_filed_after_the_stash(learner):
    learner.open(today=DAY)
    learner.write("tags.md", lines(ALL_TAGS[:20]))
    learner.run_json("tag-checks", "--work", learner.path, "--results", learner.p("tags.md"))
    learner.publish()
    learner.forget_job()
    st = learner.read_ledger()
    st["review"]["next_due"] = "2027-03-10"
    st["sessions"] = [
        {"id": "S%04d" % i, "date": "2026-12-0%d" % i, "items": []} for i in range(1, 4)
    ]
    learner.write_ledger(st)
    day = "2027-03-05"
    turn(learner, "--store", learner.store(), today=day)
    learner.draft(lines(learner.listed()))
    kept = take_aside(learner, ["evidence_questions.md", "evidence_case.md"])
    for n in [n for n in os.listdir(learner.p("next")) if n.startswith("tag_results_")]:
        kept.update(take_aside(learner, [n]))
    o = turn(learner, today=day)
    assert ("tag checker", False, None) in roles(
        o["next"]
    )  # the review sweep runs on in the background
    put_back(learner, kept)
    o = turn(learner, today=day)
    assert o["phase"] == "prepare_sweep" and o["next"]["then"] == "turn --prepare"
    assert o["next"]["result"]["stashed"] is True and "say" not in o["next"]
    learner.write(os.path.join("next", "review_results_1.md"), lines(learner.listed("review")))
    o = turn(learner, today=day)
    assert o["phase"] == "prepared" and o["next"]["then"] == "done"
    assert o["next"]["result"]["filed"] == len(learner.listed("review"))
    assert o["next"]["say"][0]["line"] == "Next round prepared."
    g = learner.run_json("stats", "--work", learner.path)["guidelines"]
    assert g["tags"] == 25 and g["checked_within_30_days"] == 25
    learner.publish()
    assert learner.start("2027-03-06")["prepared"]["used"] is True


def test_missing_review_results_hold_nothing_up(learner):
    learner.open(today=DAY)
    learner.write("tags.md", lines(ALL_TAGS[:20]))
    learner.run_json("tag-checks", "--work", learner.path, "--results", learner.p("tags.md"))
    learner.publish()
    learner.forget_job()
    st = learner.read_ledger()
    st["review"]["next_due"] = "2027-03-10"
    st["sessions"] = [
        {"id": "S%04d" % i, "date": "2026-12-0%d" % i, "items": []} for i in range(1, 4)
    ]
    learner.write_ledger(st)
    turn(learner, "--store", learner.store(), today="2027-03-05")
    learner.draft(lines(learner.listed()))
    assert turn(learner, today="2027-03-05")["phase"] == "prepare_sweep"
    o = turn(learner, today="2027-03-05")
    assert o["phase"] == "prepared" and o["next"]["result"] == {"filed": 0}


# ---------------------------------------------------------------- after the close of a round


def test_after_the_close_turn_prepare_prepares_the_next_round_in_the_same_job(tmp_path):
    t = Turns(tmp_path).setup()
    o = play(t, until="asked")
    r = t.run("turn", "--work", t.path, "--prepare", ok=False)
    assert r.returncode == 2 and "under way" in json.loads(r.stdout)["error"]
    os.makedirs(str(tmp_path / "b"))
    t = Turns(tmp_path / "b").setup()
    o = play(t)
    assert o["sent_close"]["next"]["then"] == "turn --prepare"
    p = turn(t, today=None)
    assert p["phase"] == "prepare_writing" and roles(p["next"]) == [("author", True, None)]
    st = t.read_json("publish", "data", "state.json")
    plan = t.read_json("next", "plan.json")
    for name, text in examples.sealed_files(st, plan).items():
        t.write(os.path.join("next", name), text)
    c = turn(t, today=None)
    assert c["phase"] == "prepare_checking" and roles(c["next"]) == [("checker", True, None)]
    t.write(os.path.join("next", "evidence_questions.md"), evidence(0))
    d = turn(t, today=None)
    assert d["phase"] == "prepared" and d["next"]["then"] == "done" and "say" not in d["next"]
    assert d["next"]["publish"]["store"] == "page"
    assert "data/prepared.json" in [f["as"] for f in d["next"]["publish"]["files"]]


def test_the_close_not_yet_sent_is_sent_first(tmp_path):
    t = Turns(tmp_path).setup()
    play(t)
    times = t.read_json("times.json")
    times["stamps"] = [e for e in times["stamps"] if e.get("what") != "sent:close"]
    t.write("times.json", times)
    r = t.run("turn", "--work", t.path, "--prepare", ok=False)
    assert r.returncode == 2 and "close is not sent" in json.loads(r.stdout)["error"]


def test_prepare_ahead_off_ends_the_round_at_the_close(tmp_path):
    t = Turns(tmp_path).setup(config={"prepare_ahead": False})
    assert play(t)["sent_close"]["next"]["then"] == "done"


def test_no_job_and_no_store_is_refused(tmp_path):
    w = Work(tmp_path)
    r = w.run("turn", "--work", w.path, "--prepare", ok=False)
    assert r.returncode == 2 and "no job is open" in json.loads(r.stdout)["error"]


# ---------------------------------------------------------------- without helpers


def test_without_helpers_you_write_it_and_it_is_stashed_unchecked(tmp_path):
    learner = Learner(tmp_path / "w").setup(tmp_path, config={"helpers": False})
    o = turn(learner, "--store", learner.store())
    assert "helpers" not in o["next"]
    assert [os.path.basename(r["file"]) for r in o["next"]["read"]] == ["author.md"]
    learner.draft()
    take_aside(learner, ["evidence_questions.md", "evidence_case.md"])
    o = turn(learner)
    assert o["phase"] == "prepared" and o["next"]["result"]["evidence"] == "not checked"


def test_without_helpers_a_library_is_still_brought_in_before_the_round_is_written(tmp_path):
    """Issue #663: the author's brief joins the library's pointer instead of replacing it."""
    learner = Learner(tmp_path / "w").setup(tmp_path, config={"helpers": False})
    learner.open(today=DAY)
    library = tmp_path / "library"
    library.mkdir()
    learner.run(
        "settings", "--work", learner.path, "--profile", json.dumps({"library": str(library)})
    )
    learner.publish()
    learner.forget_job()
    o = turn(learner, "--store", learner.store())
    assert "helpers" not in o["next"]
    assert [os.path.basename(r["file"]) for r in o["next"]["read"]] == [
        "evidence_library.md",
        "author.md",
    ]


def test_no_evidence_skips_the_checkers_in_a_session_that_runs_none(learner):
    turn(learner, "--store", learner.store())
    learner.draft()
    take_aside(learner, ["evidence_questions.md", "evidence_case.md"])
    assert turn(learner)["phase"] == "prepare_checking"
    o = turn(learner, "--no-evidence")
    assert o["phase"] == "prepared" and o["next"]["result"]["evidence"] == "not checked"


# ---------------------------------------------------------------- the old commands write the same files


def snapshot(w):
    """The publish set and next/ as files, with what differs from job to job taken out."""
    out = {}
    for top in ("publish", "next"):
        for folder, _, names in os.walk(w.p(top)):
            for n in names:
                if n in ("turn_prepare.json", "prep_cost.json"):  # `turn`'s own
                    continue
                path = os.path.join(folder, n)
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
                if n.endswith(".json"):
                    doc = json.loads(text)
                    if isinstance(doc, dict):
                        doc.pop("applied_steps", None)
                        if doc.get("payload"):  # what it cost only `turn` can note (#913)
                            doc["payload"] = load_engine().unpack(doc["payload"])
                            doc["payload"]["plan"]["prepared"].pop("cost", None)
                        doc = json.loads(json.dumps(doc).replace(w.path, "W"))
                    text = doc
                elif isinstance(text, str):
                    text = text.replace(w.path, "W")
                out[os.path.relpath(path, w.path)] = text
    return out


def test_the_old_commands_and_turn_write_the_same_files(tmp_path):
    a = Learner(tmp_path / "a").setup(tmp_path / "a")
    b = Work(tmp_path / "b")
    shutil.copytree(a.store(), b.store())
    # the recipe as before: open, prepare, the helpers, finish-prepare
    a.prepare()
    a.draft(lines(a.listed()))
    a.finish()
    # the same through `turn --prepare`
    b = Learner(tmp_path / "b")
    turn(b, "--store", b.store())
    b.draft(lines(b.listed()))
    turn(b)
    # (the helpers' composed briefs apart: ADR 0050, `turn`'s alone)
    sa, sb = (
        {k: v for k, v in snapshot(w).items() if "brief_" not in os.path.basename(k)}
        for w in (a, b)
    )
    assert sorted(sa) == sorted(sb)
    for name in sa:
        assert sa[name] == sb[name], name


# ---------------------------------------------------------------- repeated, interrupted, read again


def sent_back(learner):
    """A preparation whose round went back once (a tag the items rest on was superseded)."""
    turn(learner, "--store", learner.store())
    item = learner.read_json("next", "plan.json")["tag_checks"]["items"][0]
    learner.draft(
        lines([item], "superseded", item + " NEW")
        + lines([t for t in learner.listed() if t != item])
    )
    assert turn(learner)["phase"] == "prepare_revising"


def test_the_send_back_is_remembered_whatever_happens_to_the_plan_files_time(learner):
    sent_back(learner)
    # the work folder copied or restored: the plan file is the same, its time is not
    os.utime(learner.p("next", "plan.json"), (1, 1))
    o = turn(learner)
    assert o["phase"] == "prepared" and o["next"]["result"]["revised"] is True


def test_a_mark_for_another_plan_counts_for_nothing(learner):
    sent_back(learner)
    plan = learner.read_json("next", "plan.json")
    plan["estimated_minutes"] = (
        plan.get("estimated_minutes") or 0
    ) + 1  # another plan, same ledger
    learner.write(os.path.join("next", "plan.json"), plan)
    o = turn(learner)
    assert o["phase"] == "prepare_revising" and "revised" not in o["next"]["result"]


def test_a_call_repeated_once_all_is_done_gives_the_publish_set_again(learner):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    done = turn(learner)
    assert done["phase"] == "prepared"
    again = turn(learner)
    assert again["phase"] == "prepared" and again["next"]["then"] == "done"
    assert again["next"]["publish"] == done["next"]["publish"]
    assert "result" not in again["next"]  # nothing ran a second time
    assert again["next"]["say"] == done["next"]["say"]
    assert turn(learner) == again


def test_a_preparation_under_way_is_not_opened_again(learner):
    turn(learner, "--store", learner.store())
    r = learner.run(
        "turn", "--work", learner.path, "--prepare", "--store", learner.store(), ok=False
    )
    assert r.returncode == 2 and "is under way" in json.loads(r.stdout)["error"]
    assert turn(learner)["phase"] == "prepare_writing"  # carried on, the plan as it was


def test_options_that_do_not_go_with_prepare_are_refused(learner):
    for extra, word in (
        (("--prepare", "--sent"), "no message"),
        (("--prepare", "--label", "answer"), "no message"),
        (("--prepare", "--resume"), "--resume"),
        (("--no-evidence",), "--no-evidence goes with --prepare"),
    ):
        r = learner.run("turn", "--work", learner.path, *extra, ok=False, input="x")
        assert r.returncode == 2 and word in json.loads(r.stdout)["error"], extra


def other_device(w, tmp_path, config):
    """Another device saved first: the store as it left it, read again into the job's store copy."""
    other = Work(tmp_path / "other")
    os.makedirs(other.path, exist_ok=True)
    shutil.copytree(w.store(), other.store())
    other.open()
    other.run("settings", "--work", other.path, "--config", config)
    other.publish()
    shutil.rmtree(w.store())
    shutil.copytree(other.store(), w.store())


def test_a_refused_publish_read_again_keeps_the_round_when_the_ledger_still_fits(learner, tmp_path):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    assert turn(learner)["phase"] == "prepared"
    other_device(learner, tmp_path, '{"testing": true}')  # changes no round
    out = learner.run_json("open", "--work", learner.path, "--store", learner.store(), "--reread")
    assert out["rebased"]["steps"] == [{"cmd": "finish-prepare", "applied": True}]
    o = turn(learner)
    assert o["phase"] == "prepared" and o["next"]["then"] == "done"
    assert [f["as"] for f in o["next"]["publish"]["files"]] == [f["as"] for f in out["files"]]
    assert "data/prepared.json" in [f["as"] for f in out["files"]]
    assert o["next"]["say"][0]["line"] == "Next round prepared."
    learner.publish()
    learner.forget_job()
    assert learner.start("2026-11-28")["prepared"]["used"] is True


def test_a_refused_publish_read_again_plans_anew_when_the_round_was_dropped(tmp_path):
    os.makedirs(str(tmp_path / "w"))
    t = Turns(tmp_path / "w").setup()
    play(t)
    turn(t, today=None)
    st = t.read_json("publish", "data", "state.json")
    for name, text in examples.sealed_files(st, t.read_json("next", "plan.json")).items():
        t.write(os.path.join("next", name), text)
    t.write(os.path.join("next", "evidence_questions.md"), evidence(0))
    assert turn(t, today=None)["phase"] == "prepared"
    other_device(t, tmp_path, '{"session_minutes": 45}')
    out = t.run_json("open", "--work", t.path, "--store", t.store(), "--version", "9", "--reread")
    assert out["rebased"]["steps"][-1]["applied"].startswith("dropped")
    # the round was planned on the ledger as it was: planned again, and written for the new plan
    o = turn(t, today=None)
    assert o["phase"] == "prepare_writing" and roles(o["next"]) == [("author", True, None)]
    assert not os.path.exists(t.p("next", "sealed_questions.md"))
    assert not os.path.exists(t.p("next", "turn_prepare.json"))
    st = t.read_json("publish", "data", "state.json")
    for name, text in examples.sealed_files(st, t.read_json("next", "plan.json")).items():
        t.write(os.path.join("next", name), text)
    t.write(os.path.join("next", "evidence_questions.md"), evidence(0))
    o = turn(t, today=None)
    assert o["phase"] == "prepared" and o["next"]["result"]["stashed"] is True


def test_a_stop_that_is_neither_the_authors_nor_a_checkers_ends_the_preparation(learner):
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    learner.write(os.path.join("next", "sealed_questions.md"), "no block for the learner\n")
    o = turn(learner)
    assert o["phase"] == "prepare_finishing" and o["next"]["then"] == "done"
    assert "helpers" not in o["next"] and "is missing" in o["next"]["fix"][0]


def test_the_stops_turn_tells_apart_are_the_engines_own_words(learner):
    """`turn` routes a stop of `finish-prepare` by how it begins: the engine's names for them."""
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    edit(learner, "sealed_case.md", "setting: ward\n", "")
    r = learner.run("finish-prepare", "--work", learner.path, ok=False)
    assert examples.cme.STOP_HEADERS in json.loads(r.stdout)["error"]
    edit(learner, "sealed_case.md", "patient: ", "setting: ward\npatient: ")
    learner.write(os.path.join("next", "kit_case.md"), "## Nothing\n")
    r = learner.run("finish-prepare", "--work", learner.path, ok=False)
    assert examples.cme.STOP_KITS in json.loads(r.stdout)["error"]
    o = turn(learner)
    assert roles(o["next"]) == [("author", True, None)]
    assert "Parts: headers" in o["next"]["helpers"][0]["brief"]


def test_a_library_of_the_learners_own_is_brought_in_and_put_back(learner, tmp_path):
    learner.open(today=DAY)
    learner.run(
        "settings", "--work", learner.path, "--profile", json.dumps({"library": str(tmp_path)})
    )
    learner.publish()
    learner.forget_job()
    o = turn(learner, "--store", learner.store())
    assert [os.path.basename(r["file"]) for r in o["next"]["read"]] == ["evidence_library.md"]
    learner.draft(lines(learner.listed()))
    take_aside(learner, ["evidence_questions.md", "evidence_case.md"])
    o = turn(learner)
    assert o["phase"] == "prepare_checking"
    assert [(os.path.basename(r["file"]), r.get("section")) for r in o["next"]["read"]] == [
        ("evidence_library.md", "Confirmed rows")
    ]


# ---------------------------------------------------------------- the deck: rewrites sent when the round is stashed


def test_a_round_that_rewrites_cards_asks_for_the_decks_summary_until_it_is_stashed(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    deck = {"url": URL, "summary": dict(SUMMARY, suggested=[suggested(HEME, "Add the max dose")])}
    close(rnd, deck)
    rnd.run("sent", "--work", rnd.path, "--part", "close")
    asks = "turn --prepare --deck '<json>'"
    o = turn(rnd, today=DAY2)
    assert o["phase"] == "prepare_writing" and o["next"]["then"] == "turn --prepare"
    assert o["next"]["result"]["cards_rewrite"]["count"] == 1
    st = rnd.read_json("publish", "data", "state.json")
    plan = rnd.read_json("next", "plan.json")
    for name, text in examples.sealed_files(st, plan).items():
        if name == "kit_questions.md":
            rewrite = card(
                "rewrite", HEME, update="yes", cloze="Ferritin below {{c1::CARD-SECRET}}."
            )
            text = text.rstrip("\n") + "\n\n## Cards\n\n" + rewrite
        rnd.write(os.path.join("next", name), text)
    o = turn(rnd, today=DAY2)
    assert o["phase"] == "prepare_checking" and o["next"]["then"] == asks
    assert ("deck_own.md", "§2") in [
        (os.path.basename(r["file"]), r.get("section")) for r in o["next"]["read"]
    ]
    # the checkers' first pass gives up a claim: the round goes back, and the call after it still
    # asks for the deck's summary
    rnd.write(os.path.join("next", "evidence_questions.md"), evidence() + "\n" + verdicts(HEME))
    rnd.write(os.path.join("next", "evidence_case.md"), evidence(0, claims=3, not_verified=3))
    o = turn(rnd, "--deck", json.dumps(deck), today=DAY2)
    assert o["phase"] == "prepare_revising" and o["next"]["then"] == asks
    assert "publish" not in o["next"]
    o = turn(rnd, "--deck", json.dumps(deck), today=DAY2)
    assert o["phase"] == "prepared" and o["next"]["then"] == "done"
    assert o["next"]["result"]["deck"]["rewrites"] == 1
    sent = [f["as"] for f in o["next"]["publish"]["deck"]]
    assert "cards/S0002-rw.json" in sent and "CARD-SECRET" not in json.dumps(o)
    assert ("deck_own.md", "§2 step 4") in [
        (os.path.basename(r["file"]), r.get("section")) for r in o["next"]["read"]
    ]


# ---------------------------------------------------------------- the questions checked while the case is written


def test_the_questions_are_checked_while_the_case_is_written(learner):
    """Issue #387: with helpers, a round of short questions and a case is written Parts
    questions+kit first; then the same author goes on with Parts case while the questions'
    checker starts in the background, and the case's checker starts as soon as the case is
    written. The early checker is listed again (`go_on`) until its file is whole, and never
    started a second time; a file without its end lines is not taken as checked."""
    outs = {"plan": turn(learner, "--store", learner.store())}
    learner.draft(lines(learner.listed()))
    later = take_aside(
        learner,
        ["sealed_case.md", "kit_case.md", "evidence_questions.md", "evidence_case.md"]
        + [n for n in os.listdir(learner.p("next")) if n.startswith("tag_results_")],
    )
    case_files = {k: later.pop(k) for k in ("sealed_case.md", "kit_case.md")}
    outs["case"] = o = turn(learner)
    assert o["phase"] == "prepare_writing" and o["next"]["then"] == "turn --prepare"
    assert roles(o["next"]) == [("author", True, None), ("checker", False, None)]
    writer, check = o["next"]["helpers"]
    assert "Parts: case" in writer["brief"] and writer["go_on"] is True
    assert check["background"] is True and "go_on" not in check
    assert learner.p("next", "evidence_questions.md") in check["brief"]
    # called again before the author is done: the checker listed as already at work
    again = turn(learner)
    assert roles(again["next"]) == [("author", True, None), ("checker", False, None)]
    assert again["next"]["helpers"][1]["go_on"] is True
    # the case written: the early checker waited for (go_on), the case's and the tags' started
    put_back(learner, case_files)
    outs["check"] = o = turn(learner)
    assert o["phase"] == "prepare_checking"
    assert roles(o["next"]) == [
        ("checker", True, None),
        ("checker", True, None),
        ("tag checker", True, None),
    ]
    first, second = o["next"]["helpers"][:2]
    assert first["go_on"] is True and learner.p("next", "evidence_questions.md") in first["brief"]
    assert "go_on" not in second and learner.p("next", "evidence_case.md") in second["brief"]
    assert "go_on" in o["next"]["fix"][0] and "sealed_questions.md" in o["next"]["fix"][0]
    # a repeated call: the same list, the early checker still `go_on`, never a fresh one
    assert turn(learner)["next"]["helpers"] == o["next"]["helpers"]
    # the others done, the questions' file half written (no end lines): still waited for
    put_back(learner, {k: v for k, v in later.items() if k != "evidence_questions.md"})
    half = "\n".join(
        line
        for line in later["evidence_questions.md"].splitlines()
        if not line.startswith(("Checked:", "Keys contradicted:"))
    )
    learner.write(os.path.join("next", "evidence_questions.md"), half)
    o = turn(learner)
    assert o["phase"] == "prepare_checking"
    assert roles(o["next"]) == [("checker", True, None)]
    assert o["next"]["helpers"][0]["go_on"] is True
    put_back(learner, later)
    outs["finish"] = o = turn(learner)
    assert o["phase"] == "prepared" and o["next"]["result"]["stashed"] is True
    assert_blind(outs)


def test_the_split_without_a_checker_or_with_everything_written_at_once(learner):
    """Issue #387: `--no-evidence` hands out no checker while the case is written; an author who
    wrote all four files in the first step goes straight to both checkers, waited for; a
    questions part without its kit gets no early checker (it needs the kit's cards)."""
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    evidence = take_aside(
        learner,
        ["evidence_questions.md", "evidence_case.md"]
        + [n for n in os.listdir(learner.p("next")) if n.startswith("tag_results_")],
    )
    o = turn(learner)  # all written at once
    assert o["phase"] == "prepare_checking"
    assert [h.get("go_on") for h in o["next"]["helpers"][:2]] == [None, None]
    assert roles(o["next"])[:2] == [("checker", True, None), ("checker", True, None)]
    case = take_aside(learner, ["sealed_case.md", "kit_case.md"])
    o = turn(learner, "--no-evidence")
    assert o["phase"] == "prepare_writing" and roles(o["next"]) == [("author", True, None)]
    kit = take_aside(learner, ["kit_questions.md"])
    o = turn(learner)
    assert roles(o["next"]) == [("author", True, None)]  # no kit: no early checker
    put_back(learner, dict(case, **kit))
    o = turn(learner)
    assert o["phase"] == "prepare_checking"
    assert [h.get("go_on") for h in o["next"]["helpers"][:2]] == [None, None]
    put_back(learner, evidence)
    assert turn(learner)["phase"] == "prepared"


def test_a_round_without_both_parts_is_written_whole(tmp_path):
    """Issue #387: no case, or the case first, and the author writes the round in one pass."""
    for name, config in (
        ("no_case", {"case": False}),
        ("case_first", {"item_order": "case_first"}),
    ):
        w = Learner(tmp_path / name).setup(tmp_path, config)
        o = turn(w, "--store", w.store())
        assert roles(o["next"]) == [("author", True, None)]
        assert "Parts: all" in o["next"]["helpers"][0]["brief"], config


def test_replace_sets_the_prepared_round_aside(learner):
    """Issue #390: in a prepare-only job, `--replace` plans a new round although one is
    prepared; the old one stays in the store until the new one is stashed over it."""
    turn(learner, "--store", learner.store())
    learner.draft(lines(learner.listed()))
    assert turn(learner)["phase"] == "prepared"
    learner.publish()
    before = learner.read_json("store", "data", "prepared.json")
    learner.forget_job()
    r = learner.run(
        "turn", "--work", learner.path, "--prepare", "--replace", ok=False
    )  # no store: refused
    assert "--replace" in r.stderr + r.stdout
    o = turn(learner, "--store", learner.store(), "--replace")
    assert o["phase"] == "prepare_writing" and o["next"]["result"]["session_id"]
    assert learner.read_json("store", "data", "prepared.json") == before
    learner.draft(lines(learner.listed()))
    o = turn(learner)
    assert o["phase"] == "prepared" and o["next"]["result"]["stashed"] is True


# ---------------------------------------------------------------- a library repository (issue #497)


def library_env(tmp_path, cards=None, confirmed=None):
    """A shell where gh fails and git reaches a bare repository standing in for GitHub's
    `someone/their-library` (with `cards` on its `index` branch and `confirmed` on its default
    branch, when given); with neither, the repository does not exist."""
    github = tmp_path / "github"
    origin = github / "someone" / "their-library"
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    if cards is not None or confirmed is not None:
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
        subprocess.run(
            ["git", "-C", str(origin), "config", "uploadpack.allowFilter", "true"], check=True
        )
        for branch, name, text in (
            ("main", "confirmed.jsonl", confirmed),
            ("index", "cards.jsonl", cards),
        ):
            seed = tmp_path / ("seed-" + branch)
            subprocess.run(["git", "init", "-q", "-b", branch, str(seed)], check=True)
            if text is not None:
                (seed / name).write_text(text)
            (seed / "README").write_text(branch)
            subprocess.run(git + ["-C", str(seed), "add", "."], check=True)
            subprocess.run(git + ["-C", str(seed), "commit", "-q", "-m", branch], check=True)
            subprocess.run(["git", "-C", str(seed), "push", "-q", str(origin), branch], check=True)
    stub = tmp_path / "bin"
    stub.mkdir()
    (stub / "gh").write_text("#!/bin/sh\necho 'HTTP 403' >&2\nexit 1\n")
    (stub / "gh").chmod(0o755)
    return dict(
        os.environ,
        PATH="%s%s%s" % (stub, os.pathsep, os.environ.get("PATH", "")),
        GIT_CONFIG_COUNT="1",
        GIT_CONFIG_KEY_0="url.%s/.insteadOf" % github.as_uri(),
        GIT_CONFIG_VALUE_0="https://github.com/",
        GIT_ALLOW_PROTOCOL="file",
    )


def with_a_library(learner):
    """A prepare-only learner whose library is a repository, nothing prepared yet."""
    learner.open(today=DAY)
    learner.run(
        "settings",
        "--work",
        learner.path,
        "--profile",
        json.dumps({"library": "someone/their-library"}),
    )
    learner.publish()
    learner.forget_job()


def prepare_with_library(learner, env, late=None):
    """Prepare-only for a learner whose library is a repository, the fetch run in `env` (None: the
    session did not run it when first asked; `late`: it ran it in this one when asked once more),
    to the end: the last `next`."""
    with_a_library(learner)
    outs = [turn(learner, "--store", learner.store())]
    o = outs[0]
    assert o["phase"] == "prepare_writing" and "helpers" not in o["next"]
    assert o["next"]["fetch"]["files"] == 2 and "read" not in o["next"]
    assert "add someone/their-library for reading" in o["next"]["fix"][0]
    if env is not None:
        subprocess.run(["sh", "-c", o["next"]["fetch"]["run"]], env=env, check=True)
    else:  # asked once more, the same line, and never a third time (#761)
        outs.append(turn(learner))
        again = outs[-1]["next"]
        assert outs[-1]["phase"] == "prepare_writing" and "helpers" not in again
        assert again["fetch"] == o["next"]["fetch"] and again["then"] == o["next"]["then"]
        assert "was not run" in again["fix"][0] and "was not run" not in o["next"]["fix"][0]
    if late is not None:
        subprocess.run(["sh", "-c", o["next"]["fetch"]["run"]], env=late, check=True)
    outs.append(turn(learner))
    assert roles(outs[-1]["next"]) == [("author", True, None)]  # the fetch is not asked again
    learner.draft(lines(learner.listed()))
    outs.append(turn(learner))
    assert outs[-1]["phase"] == "prepared"
    assert_blind(outs)
    return outs[-1]["next"]


@pytest.mark.skipif(not shutil.which("git"), reason="no git")
def test_a_library_repository_out_of_reach_is_named_in_the_one_line(learner, tmp_path):
    """The overnight prep of 2026-12-15 could not read the library (403) and said nothing: the
    one line now says the round was prepared without it."""
    nxt = prepare_with_library(learner, library_env(tmp_path))
    assert nxt["say"][0]["line"] == (
        "Next round prepared, without your library: it could not be reached."
    )
    assert not os.path.exists(learner.p("next", "cards.jsonl"))
    assert not [n for n in os.listdir(learner.p("next")) if n.endswith(".part")]


@pytest.mark.skipif(not shutil.which("git"), reason="no git")
def test_a_library_repository_reached_brings_its_small_files(learner, tmp_path):
    env = library_env(tmp_path, cards="CARDS\n", confirmed="CONFIRMED\n")
    nxt = prepare_with_library(learner, env)
    assert nxt["say"][0]["line"] == "Next round prepared."
    with open(learner.p("next", "cards.jsonl")) as fh:
        assert fh.read() == "CARDS\n"
    with open(learner.p("next", "confirmed.jsonl")) as fh:
        assert fh.read() == "CONFIRMED\n"
    assert not [n for n in os.listdir(learner.p("next")) if n.startswith(".library")]


@pytest.mark.skipif(not shutil.which("git"), reason="no git")
def test_a_library_repository_without_cards_yet_is_no_error(learner, tmp_path):
    nxt = prepare_with_library(learner, library_env(tmp_path, confirmed="CONFIRMED\n"))
    assert nxt["say"][0]["line"] == "Next round prepared."
    assert not os.path.exists(learner.p("next", "cards.jsonl"))


def test_a_fetch_never_run_is_named_in_the_one_line(learner):
    nxt = prepare_with_library(learner, None)
    assert nxt["say"][0]["line"] == (
        "Next round prepared, without your library: its files were not brought in."
    )


@pytest.mark.skipif(not shutil.which("git"), reason="no git")
@pytest.mark.parametrize("there", [False, True])
def test_a_fetch_run_only_when_asked_again_gives_the_true_reason(learner, tmp_path, there):
    """The overnight prep of 2026-12-22 (#761) called `turn --prepare` before it ran the fetch, and
    the line said "not brought in" of a repository that could not be reached."""
    env = library_env(tmp_path, cards="CARDS\n" if there else None)
    nxt = prepare_with_library(learner, None, late=env)
    assert nxt["say"][0]["line"] == (
        "Next round prepared."
        if there
        else "Next round prepared, without your library: it could not be reached."
    )
    assert os.path.exists(learner.p("next", "cards.jsonl")) is there


@pytest.mark.skipif(not shutil.which("git"), reason="no git")
@pytest.mark.parametrize("asked", [1, 2])
@pytest.mark.parametrize("ran", [None, "unreachable", "reached"])
def test_a_round_written_while_the_fetch_was_still_asked_for_says_so(learner, tmp_path, asked, ran):
    """Review of #765: the fetch skipped each time it was asked for, then the drafts written without
    the call between, left nothing noted, and the line was plain "Next round prepared."."""
    with_a_library(learner)
    outs = [turn(learner, "--store", learner.store())]
    outs += [turn(learner) for _ in range(asked - 1)]
    assert all("fetch" in o["next"] for o in outs)
    if ran:
        env = library_env(tmp_path, cards="CARDS\n" if ran == "reached" else None)
        subprocess.run(["sh", "-c", outs[0]["next"]["fetch"]["run"]], env=env, check=True)
    learner.draft(lines(learner.listed()))
    o = turn(learner)
    assert o["phase"] == "prepared"
    assert (
        o["next"]["say"][0]["line"]
        == {
            None: "Next round prepared, without your library: its files were not brought in.",
            "unreachable": "Next round prepared, without your library: it could not be reached.",
            "reached": "Next round prepared.",
        }[ran]
    )
