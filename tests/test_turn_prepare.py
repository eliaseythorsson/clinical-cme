"""Issue #143 (ADR 0020, its note of 2026-12-10): `cme.py turn --prepare`, the next round prepared
ahead with the same `next`-driven shape as a round. Each call reads where the preparation stands from
the job's `next/` folder and the publish set, takes the step it waits for (`prepare`,
`finish-prepare`, `finish-prepare --revised`, `tag-checks --results`) and prints one `next`: the
helpers to start (author, checkers, tag checkers), what to publish, and the call that comes after.
Here: prepare-only from a fixture ledger to a published, tag-checked prepared round; after the close
of a round played through `turn`; the one pass back; the review sweep; no helpers; and the old
commands, which write the same files."""

import json
import os
import shutil

import pytest

import examples
from conftest import Work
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
    assert "Parts: all" in brief and learner.p("next", "plan.json") in brief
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
    turn(learner, "--store", learner.store())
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
                if n == "turn_prepare.json":
                    continue
                path = os.path.join(folder, n)
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
                if n.endswith(".json"):
                    doc = json.loads(text)
                    if isinstance(doc, dict):
                        doc.pop("applied_steps", None)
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
    sa, sb = snapshot(a), snapshot(b)
    assert sorted(sa) == sorted(sb)
    for name in sa:
        assert sa[name] == sb[name], name
