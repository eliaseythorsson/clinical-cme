"""Issue #669: a round's usage, filed per round in the ledger so that rounds can be compared over
time and across the settings (references/state_usage.md §1.3). `turn` notes the engine's own
counts in times.json as the round goes; `close` files them on the session entry; `usage-note`
adds what the app reports (and the engine's counts again); `stats` shows the trend; a ledger
without the field loads and validates as ever. All figures here are made up."""

import json
import os

import pytest

from conftest import load_engine
from test_resume import Round, fill
from test_store import Device, ledger
from test_turn import DAY, Turns, load_turn, prepared_store

E = load_engine()

HOST = {
    "requests": 74,
    "input": 168,
    "cache_read": 19700000,
    "cache_write": 239000,
    "output": 74000,
    "model": "test-model",
    "phases": {"preparation": {"requests": 20, "output": 21000}},
    "helpers": {"count": 1, "tokens": 410000},
}


def played(tmp_path):
    """A learner whose first round was played through `turn` to its close and published."""
    t = Turns(str(tmp_path))
    t.setup()
    r = Round(t)
    r.play(r.begin())
    return t, r


def entry(t, sid="S0001"):
    st = t.read_ledger()
    return next(s for s in st["sessions"] + st["previous"] if s["id"] == sid)


def test_the_close_files_the_engine_counts_noted_by_turn(tmp_path):
    t, r = played(tmp_path)
    u = entry(t)["usage"]
    assert "host" not in u  # nothing the app reported was given
    eng = u["engine"]
    sent = [text for kind, text in r.log if kind == "sent"]
    # every message filed as sent before the close counts (the close message comes after it)
    assert sum(eng["words_sent"].values()) == sum(len(x.split()) for x in sent[:-1])
    assert eng["messages_sent"]["start"] == 1
    assert eng["reference_bytes"]["questions"] > 0 and eng["reference_bytes"]["close"] > 0
    assert set(eng["reference_bytes"]) <= set(E.USAGE_PHASES)
    assert u["settings"] == {"usage": "full", "claims_first": False, "helpers": True}
    assert E.usage_problems(u) == []


def test_usage_note_adds_the_app_figures_and_the_close_message(tmp_path):
    t, r = played(tmp_path)
    out = t.run_json("usage-note", "--work", t.path, "--usage", json.dumps(HOST))
    assert out["ok"] and out["session"] == "S0001"
    t.publish()
    u = entry(t)["usage"]
    assert u["host"] == HOST
    sent = [text for kind, text in r.log if kind == "sent"]
    assert sum(u["engine"]["words_sent"].values()) == sum(len(x.split()) for x in sent)
    # a second filing merges over the first, a phase or a helper figure at a time
    more = {
        "output": 80000,
        "phases": {"close": {"requests": 3}, "preparation": {"input": 7}},
        "helpers": {"tokens": 500000},
    }
    t.run_json("usage-note", "--work", t.path, "--usage", json.dumps(more))
    t.publish()
    host = entry(t)["usage"]["host"]
    assert host["output"] == 80000 and host["requests"] == 74
    assert host["phases"] == {  # within a phase too, count by count
        "preparation": dict(HOST["phases"]["preparation"], input=7),
        "close": {"requests": 3},
    }
    assert host["helpers"] == {"count": 1, "tokens": 500000}
    v = t.run_json("validate", t.ledger)
    assert v["ok"], v


def test_usage_note_refuses_a_figure_it_cannot_read(tmp_path):
    t, _ = played(tmp_path)
    for bad, word in (
        ({"output": -1}, "output"),
        ({"output": 1.5}, "output"),
        ({"tokens": 3}, "tokens"),
        ({"phases": {"lunch": {"output": 1}}}, "lunch"),
        ({"phases": {"case": {"words": 1}}}, "words"),
        ({"helpers": {"count": True}}, "count"),
        ({"model": ""}, "model"),
    ):
        r = t.run("usage-note", "--work", t.path, "--usage", json.dumps(bad), ok=False)
        assert r.returncode != 0 and word in json.loads(r.stdout)["error"], bad


def test_usage_note_without_figures_needs_the_rounds_work_folder(work):
    work.init()
    work.save_round("2026-11-01")
    work.close_round("2026-11-01")  # no `turn`: nothing noted, so the close files nothing
    work.publish()
    assert "usage" not in work.read_ledger()["sessions"][0]
    r = work.run("usage-note", "--work", work.path, ok=False)
    assert "nothing to file" in json.loads(r.stdout)["error"]
    work.forget_job()
    work.open(today="2026-11-02")  # a later conversation: the app's figures alone
    late = ("--today", "2026-11-02", "usage-note", "--work", work.path, "--usage")
    r = work.run(*late, '{"requests": 9}', ok=False)  # not this job's round: named, or refused
    assert "--session" in json.loads(r.stdout)["error"]
    work.run_json(*late, '{"requests": 9}', "--session", "S0001")
    work.publish()
    u = work.read_ledger()["sessions"][0]["usage"]
    assert u["host"] == {"requests": 9} and "engine" not in u and u["filed"] == "2026-11-02"


def test_a_ledger_without_usage_validates_and_a_bad_one_does_not(work):
    work.init()
    work.save_round("2026-11-01")
    work.close_round("2026-11-01")
    work.publish()
    assert work.run_json("validate", work.ledger)["ok"]
    stats = work.run_json("stats", "--work", work.path)
    assert stats["usage"] is None
    st = work.read_ledger()
    st["sessions"][0]["usage"] = {"host": {"output": "a lot"}, "engine": {"words_sent": 5}}
    work.write_ledger(st)
    v = json.loads(work.run("validate", work.ledger, ok=False).stdout)
    assert not v["ok"]
    assert any("output" in p for p in v["problems"])
    assert any("words_sent" in p for p in v["problems"])


def test_the_usage_record_survives_the_move_to_previous():
    sess = {"id": "S0001", "date": "2026-11-01", "items": [], "usage": {"host": {"output": 5}}}
    assert E.to_previous(sess)["usage"] == {"host": {"output": 5}}
    assert "usage" not in E.to_previous({"id": "S0002", "items": []})


def test_stats_shows_the_trend_by_settings_with_its_note():
    def sess(i, settings, words, output=None):
        u = {"settings": settings, "engine": {"words_sent": {"start": words, "case": words}}}
        if output is not None:
            u["host"] = {"output": output, "requests": 10}
        return {"id": "S%04d" % i, "date": "2026-11-%02d" % i, "items": [{}], "usage": u}

    full = {"usage": "full", "claims_first": False, "helpers": True}
    eco = {"usage": "economy", "claims_first": False, "helpers": False}
    st = {
        "previous": [sess(1, full, 100, 50000)],
        "sessions": [sess(2, full, 200), sess(3, eco, 50, 20000), {"id": "S0004", "items": []}],
    }
    out = E.usage_stats(st)
    assert out["rounds"] == 3 and out["with_host_figures"] == 2
    assert [r["session"] for r in out["last"]] == ["S0001", "S0002", "S0003"]
    assert out["last"][0]["engine"] == {"words_sent": 200}
    assert out["last"][0]["host"] == {"output": 50000, "requests": 10}
    by = out["by_settings"]
    assert by["full, helpers"] == {
        "rounds": 2,
        "words_sent": 300.0,
        "host_requests": 10,
        "host_output": 50000,
    }
    assert by["economy, no helpers"]["words_sent"] == 100
    assert "never added together" in out["note"]
    assert E.usage_stats({"previous": [], "sessions": [{"id": "S0001"}]}) is None


def test_turn_notes_nothing_where_no_round_is_open(tmp_path):
    E.note_turn_load(str(tmp_path), "preparation", {"helpers": [{}]})
    assert not (tmp_path / "times.json").exists()


def test_a_filing_made_before_the_close_survives_it(tmp_path):
    """The close rebuilds the session entry from the round as recorded: what was filed stays."""
    t = Turns(str(tmp_path))
    t.setup()
    r = Round(t)
    out = r.begin()
    while out["phase"] != "closing":
        out = r.step(out)
    t.run_json("usage-note", "--work", t.path, "--usage", '{"requests": 12}')
    r.play(out)
    u = entry(t)["usage"]
    assert u["host"] == {"requests": 12} and u["engine"]["words_sent"]


def test_usage_note_keeps_a_prepared_round(tmp_path):
    t, _ = played(tmp_path)
    prepared_store(t)
    before = t.read_ledger()
    t.open(today=DAY)
    out = t.run_json(
        "--today",
        DAY,
        "usage-note",
        "--work",
        t.path,
        "--usage",
        '{"output": 9}',
        "--session",
        "S0001",
    )
    assert "data/prepared.json" not in [f["as"] for f in out["files"]]
    t.publish()
    after = t.read_ledger()
    assert after["gen"] == before["gen"] + 1
    assert E.content_gen(after) == E.content_gen(before)
    assert t.run_json("--today", DAY, "start", "--work", t.path, "--store", t.store())["prepared"][
        "used"
    ]


@pytest.mark.parametrize("as_file", [False, True])
def test_a_filing_refused_by_another_devices_save_is_applied_again(tmp_path, as_file):
    """Given as a file, `--usage` is kept with the step: the retry finds it gone from its place."""
    shared = tmp_path / "store"
    a = Device(tmp_path / "laptop", shared).setup()
    b = Device(tmp_path / "phone", shared)
    a.start(DAY, "--at", "2026-11-01T08:00:00Z")
    a.play_to_feedback(start=False).save()
    a.reflect()
    a.push()
    given = a.write("figures.json", '{"requests": 7}') if as_file else '{"requests": 7}'
    a.run_json("usage-note", "--work", a.path, "--usage", given)
    if as_file:
        os.remove(given)
    b.open(today=DAY)
    b.run_json("settings", "--work", b.path, "--config", '{"lab_units": "SI"}')
    b.push()
    out = a.push()  # refused: the phone saved first; the job's steps are applied again
    assert [s["cmd"] for s in out["rebased"]["steps"] if s["applied"] is True] == ["usage-note"]
    st = ledger(a)
    assert st["config"]["lab_units"] == "SI"
    assert st["sessions"][0]["usage"]["host"] == {"requests": 7}


def test_a_malformed_stored_record_is_refused_plainly(tmp_path):
    t, _ = played(tmp_path)
    t.forget_job()
    st = t.read_ledger()
    st["sessions"][0]["usage"]["host"] = {"phases": "many", "helpers": [1]}
    t.write_ledger(st)
    t.open(today=DAY)
    r = t.run(
        "--today",
        DAY,
        "usage-note",
        "--work",
        t.path,
        "--usage",
        '{"phases": {"case": {"output": 1}}, "helpers": {"count": 1}}',
        ok=False,
    )
    err = json.loads(r.stdout)["error"]
    assert "cannot be added to" in err and "phases" in err and "helpers" in err
    assert E.merge_host(
        {"phases": "many", "helpers": [1]}, {"phases": {"case": {"output": 1}}}
    ) == {
        "phases": {"case": {"output": 1}},
        "helpers": [1],
    }


def test_validate_names_unknown_fields_and_a_bad_date():
    rec = {"filed": "soon", "extra": 1, "settings": {"usage": "full", "colour": "red"}}
    problems = E.usage_problems(rec)
    assert any("extra" in p for p in problems)
    assert any("filed" in p for p in problems)
    assert any("colour" in p for p in problems)
    assert E.usage_problems({"filed": "2026-11-01", "settings": {"helpers": True}}) == []


def test_turn_files_the_helpers_tokens_per_phase_as_they_finish(tmp_path):
    """Issue #712: each finished helper's tokens, given to the next `turn` call, are filed with the
    round's usage under the phase of that call, summed, every round, with no figure from the app."""
    t = Turns(str(tmp_path))
    t.setup()
    r = Round(t)
    out = r.begin()
    while out["phase"] != "marking":
        out = r.step(out)
    part = "questions"  # the short questions are marked first, then the case
    t.write("round.json", fill(t.read_json("round.json")))
    out = t.turn(
        "--at",
        r.tick(),
        "--helper-tokens",
        "questions:marker:1=120000",
        "--helper-tokens",
        "questions:checker:2=30000",
    )
    r.play(out)
    host = entry(t)["usage"]["host"]
    assert host == {
        "helpers": {"count": 2, "tokens": 150000, "phases": {part: {"count": 2, "tokens": 150000}}}
    }
    t.turn("--prepare", "--helper-tokens", "preparation:author:a1=400000")
    t.turn(
        "--prepare", "--helper-tokens", "preparation:author:a1=400000"
    )  # its output lost: run again
    t.run_json("usage-note", "--work", t.path, "--usage", '{"requests": 30}')
    t.publish()
    u = entry(t)["usage"]
    assert u["host"]["requests"] == 30
    assert u["host"]["helpers"] == {
        "count": 3,
        "tokens": 550000,
        "phases": {
            part: {"count": 2, "tokens": 150000},
            "preparation": {"count": 1, "tokens": 400000},
        },
    }
    assert E.usage_problems(u) == []
    # filed again from the same notes: the same figures, never counted twice
    t.run_json("usage-note", "--work", t.path)
    t.publish()
    assert entry(t)["usage"]["host"]["helpers"]["tokens"] == 550000


def test_turn_refuses_a_helper_figure_it_cannot_read(tmp_path):
    t = Turns(str(tmp_path))
    t.setup()
    Round(t).begin()
    for bad in ("-5", "many", "author=-5", "author=many", "=5", "a b=5"):
        r = t.turn("--helper-tokens", bad, ok=False)
        assert r.returncode != 0


def test_a_helper_figure_needs_its_name():
    assert E.helper_figure(" checker = 30 ") == ("checker", 30, None)
    assert E.helper_figure("checker=30,1500") == ("checker", 30, 1500)
    assert E.helper_figure("checker=,1500") == ("checker", None, 1500)
    for bad in ("120000", "checker 30"):
        with pytest.raises(E.argparse.ArgumentTypeError, match="ID=N"):
            E.helper_figure(bad)


def test_the_helpers_phases_are_validated_and_merged():
    good = {"helpers": {"count": 1, "tokens": 9, "phases": {"case": {"count": 1, "tokens": 9}}}}
    assert E.usage_host_problems(good) == []
    for bad, word in (
        ({"helpers": {"phases": {"lunch": {"tokens": 1}}}}, "lunch"),
        ({"helpers": {"phases": {"case": {"output": 1}}}}, "output"),
        ({"helpers": {"phases": {"case": {"tokens": -1}}}}, "tokens"),
        ({"helpers": {"phases": "many"}}, "phases"),
    ):
        problems = E.usage_host_problems(bad)
        assert problems and any(word in p for p in problems), bad
    merged = E.merge_host(good, {"helpers": {"phases": {"preparation": {"tokens": 5}}}})
    assert merged["helpers"]["phases"] == {
        "case": {"count": 1, "tokens": 9},
        "preparation": {"tokens": 5},
    }


def test_the_helpers_are_read_from_this_rounds_notes_only():
    load = {
        "case": {"helpers_done": 0, "helper_tokens": 0},
        "preparation": {"helpers_done": 2, "helper_tokens": 70},
    }
    assert E.usage_helpers({"session": "S0002", "load": load}, "S0002") == {
        "count": 2,
        "tokens": 70,
        "phases": {"preparation": {"count": 2, "tokens": 70}},
    }
    assert E.usage_helpers({"session": "S0001", "load": load}, "S0002") is None
    assert E.usage_helpers({"session": "S0002", "load": {"case": {"words": 5}}}, "S0002") is None


def test_main_counts_found_only_by_the_fallback_are_refused(tmp_path):
    """Issue #730: in a job that is not the round's, the main conversation's counts would be filed
    on the ledger's last round, which may not be the one `explain-usage` measured: refused unless
    --session names it. The helpers' figures and a note need no round of this job's."""
    t, _ = played(tmp_path)
    t.forget_job()
    t.open(today=DAY)
    note = ("--today", DAY, "usage-note", "--work", t.path, "--usage")
    for given in ({"output": 9}, {"phases": {"close": {"requests": 1}}}):
        r = t.run(*note, json.dumps(given), ok=False)
        assert "--session" in json.loads(r.stdout)["error"], given
    out = t.run_json(*note, '{"note": "the chat held two rounds"}')
    assert out["usage"]["host"]["note"] == "the chat held two rounds"
    out = t.run_json(*note, '{"output": 9}', "--session", "S0001")
    assert out["usage"]["host"]["output"] == 9


def test_a_note_says_why_the_main_counts_are_blank():
    assert E.usage_host_problems({"note": "explain-usage not in this app"}) == []
    for bad in ("", "  ", 5, "x" * (E.USAGE_NOTE_MAX + 1), "two\nlines"):
        assert any("note" in p for p in E.usage_host_problems({"note": bad})), bad


def test_a_helper_noted_again_by_name_is_not_added_twice(tmp_path):
    t = Turns(str(tmp_path))
    t.setup()
    Round(t).begin()
    sid = t.read_json("times.json")["session"]
    E.note_turn_load(t.path, "start", None, helper_tokens=[("a", 5), ("b", 7)])
    E.note_turn_load(t.path, "questions", None, helper_tokens=[("a", 5), ("c", 1)])
    E.note_turn_load(t.path, "questions", None, helper_tokens=[("c", 2)])  # corrected
    assert E.usage_helpers(t.read_json("times.json"), sid) == {
        "count": 3,
        "tokens": 14,
        "phases": {"start": {"count": 2, "tokens": 12}, "questions": {"count": 1, "tokens": 2}},
    }


def test_explicit_helpers_without_phases_drop_the_old_phases():
    old = {"helpers": {"count": 2, "tokens": 9, "phases": {"case": {"count": 2, "tokens": 9}}}}
    assert E.merge_host(old, {"helpers": {"count": 3, "tokens": 20}}) == {
        "helpers": {"count": 3, "tokens": 20}
    }
    assert E.merge_host(old, {"helpers": {"model": "m"}})["helpers"] == dict(  # totals unchanged
        old["helpers"], model="m"
    )


def test_helpers_sharing_a_role_are_all_counted(tmp_path):
    """Review of #744: helpers are keyed by the id `next.helpers` gives each, so two of one role,
    in different phases or in one, are each counted; an id given again is counted once."""
    t = Turns(str(tmp_path))
    t.setup()
    r = Round(t)
    out = r.begin()
    printed = []
    while out["phase"] != "closed":
        printed += out["next"].get("helpers") or []
        out = r.step(out)
    assert printed and all(E.helper_figure("%s=1" % h["id"]) for h in printed)
    sid = t.read_json("times.json")["session"]
    nxt = {
        "helpers": [
            {"role": "checker", "brief": "Follow x. List: a."},
            {"role": "checker", "brief": "Follow x. List: b."},
            {"role": "tag checker", "brief": "Follow y."},
        ]
    }
    T = load_turn()
    T.helper_ids(E, nxt, "preparation")
    ids = [h["id"] for h in nxt["helpers"]]
    assert len(set(ids)) == 3 and ids[2].startswith("preparation:tag-checker:")
    assert [E.helper_figure("%s=1" % i)[0] for i in ids] == ids  # each is a name turn takes
    again = {"helpers": [{k: v for k, v in h.items() if k != "id"} for h in nxt["helpers"]]}
    T.helper_ids(E, again, "preparation")
    assert [h["id"] for h in again["helpers"]] == ids  # the same call run again: the same ids
    start = {"helpers": [{"role": "author", "brief": "Parts: all."}]}
    T.helper_ids(E, start, "start")
    E.note_turn_load(t.path, "start", None, helper_tokens=[(start["helpers"][0]["id"], 300000)])
    E.note_turn_load(t.path, "questions", None, helper_tokens=[("questions:checker:q", 30000)])
    prep = {"helpers": [{"role": "author", "brief": "Parts: revise."}]}
    T.helper_ids(E, prep, "preparation")
    figures = [(prep["helpers"][0]["id"], 400000), (ids[0], 90000), (ids[1], 80000)]
    E.note_turn_load(t.path, "preparation", None, helper_tokens=figures)
    E.note_turn_load(t.path, "preparation", None, helper_tokens=figures[1:2])  # run again
    got = E.usage_helpers(t.read_json("times.json"), sid)
    assert (got["count"], got["tokens"]) == (5, 900000)
    assert got["phases"]["preparation"] == {"count": 3, "tokens": 570000}


def test_a_figure_replaced_elsewhere_writes_no_empty_phase(tmp_path):
    t = Turns(str(tmp_path))
    t.setup()
    Round(t).begin()
    E.note_turn_load(t.path, "start", None, helper_tokens=[("a", 5)])
    E.note_turn_load(t.path, "case", None, helper_tokens=[("a", 6)])
    load = t.read_json("times.json")["load"]
    assert "case" not in load and load["start"]["helper_figures"] == {"a": 6}
