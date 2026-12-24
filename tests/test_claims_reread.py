# SPDX-License-Identifier: MIT
"""Issue #422 (spec #420, ADR 0033): a round reads bank claims again. `claims` also fetches the
bank's readings files and builds the bank with them; per claim it draws whether this round reads
it again (seeded by the claim and the round's name; contested always) and, with the setting
`claims_reread` on (the default), adds three due claims; claims_plan.json says per claim whether it
is read again and what it may do now and once confirmed (a key included). The claims checker reads
them; `finish-prepare` writes each one read as a reading (agree, or disagree with what the checker
read) beside the round's claims, the round named by an HMAC of its id under a secret the ledger
keeps and never shows. With `claims_first` off nothing changes. Claim text here is synthetic:
widgets, never guideline text."""

import hashlib
import hmac
import json
import os
import subprocess
import sys

import pytest

import examples
from examples import cme
from test_claims_checks import checks, cited_round, read, rechecked, write
from test_claims_first import DAY as PLAYED_DAY
from test_claims_first import Played
from test_claims_out import DAY, POINT, given, verdicts, wid
from test_claims_plan import bank_file, claim, claims
from test_finish_prepare import Next
from test_guideline_tags import Learner

SECRET = "ab" * 32
RND = cme.claims_round(SECRET, "S0042")


def record_bank(rows, readings=()):
    return cme.bank_from_files(rows, readings)


# ---------------------------------------------------------------- the round's name


def test_the_round_is_named_by_an_hmac_of_its_id_under_the_secret():
    want = hmac.new(SECRET.encode(), b"S0042", hashlib.sha256).hexdigest()[:32]
    assert want == RND and cme.CLAIM_ROUND_RE.match(RND)
    assert cme.claims_round(SECRET, "S0043") != RND  # another round
    assert cme.claims_round("cd" * 32, "S0042") != RND  # another learner
    # a plain hash of the round id, which anyone could guess, is not it
    assert hashlib.sha256(b"S0042").hexdigest()[:32] != RND


def test_the_secret_is_the_ledgers_else_the_jobs_else_new():
    assert cme.claims_secret({"claims_secret": SECRET}, {}) == SECRET
    info = {}
    made = cme.claims_secret({}, info)
    assert len(made) == 64 and info["claims_secret"] == made
    assert cme.claims_secret({}, info) == made  # the job keeps it until the ledger does
    assert cme.claims_secret({}, {}) != made


# ---------------------------------------------------------------- the draw


def test_the_draw_is_seeded_by_claim_and_round_and_follows_the_rates():
    rows = [claim("k%03d" % i, POINT, "checked") for i in range(400)]
    rows += [claim("c%d" % i, POINT, "contested") for i in range(5)]
    bank = record_bank(rows)
    first = cme.claims_rereads(bank, RND, extra=False)
    assert first == cme.claims_rereads(bank, RND, extra=False)  # the same round, the same draw
    assert first != cme.claims_rereads(bank, cme.claims_round(SECRET, "S0043"), extra=False)
    drawn = {cid for cid, why in first.items() if why == "drawn"}
    assert drawn == {r["id"] for r in rows[:400] if cme.claim_reread(r, RND)}
    assert 0.09 < len(drawn) / 400.0 < 0.21  # checked: 15% (issue #452)
    assert {cid for cid, why in first.items() if why == "contested"} == {
        "c%d" % i for i in range(5)
    }  # contested: always
    # a claim this round has read already is not read again
    mine = {"claim": "c0", "point": POINT, "round": RND, "date": DAY, "verdict": "agree"}
    assert "c0" not in cme.claims_rereads(record_bank(rows, [mine]), RND, extra=False)
    # withdrawn and lapsed: never
    gone = record_bank([claim("w", POINT, "withdrawn"), claim("l", POINT, "lapsed")])
    assert cme.claims_rereads(gone, RND) == {}


def test_a_claim_this_round_wrote_is_never_read_again_by_it():
    """A round prepared again finds its own claims in the bank (its `round`): never drawn or due,
    so it cannot corroborate them."""
    rows = [claim("own%d" % i, POINT, "checked", round=RND) for i in range(20)]
    rows += [claim("x", POINT, "contested", round=RND)]
    bank = record_bank(rows)
    assert cme.claims_rereads(bank, RND) == {}
    other = cme.claims_round(SECRET, "S0043")
    assert cme.claims_rereads(bank, other)  # another round reads them


def test_three_due_claims_unsigned_doses_first_then_least_recently_read():
    rows = [
        claim("a", POINT, "corroborated", checked="2026-01-01"),
        claim("b", POINT, "corroborated", checked="2025-06-01"),
        claim("c", POINT, "corroborated", checked="2026-03-01"),
        claim("d", POINT, "corroborated", kind="dose", checked="2026-11-01"),
        claim("t", POINT, "checked", kind="threshold", checked="2026-12-01"),
    ]
    # b was read lately: it is no longer the least recently read
    read_b = {"claim": "b", "point": POINT, "round": "f" * 32, "date": "2026-12-10"}
    bank = record_bank(rows, [dict(read_b, verdict="agree")])
    assert cme.claims_due(bank["claims"], RND, set()) == ["d", "t", "a"]
    assert cme.claims_due(bank["claims"], RND, {"d"}) == ["t", "a", "c"]
    assert cme.claims_due(bank["claims"], RND, set(), n=1) == ["d"]
    # signed claims: about one in ten, by their own draw
    signed = [
        claim("s%03d" % i, POINT, "signed", signed="2026-12-01", checked="2020-01-01")
        for i in range(300)
    ]
    due = cme.claims_due(record_bank(signed)["claims"], RND, set(), n=300)
    assert 15 < len(due) < 50
    assert due == cme.claims_due(record_bank(signed)["claims"], RND, set(), n=300)
    # with the setting off, none due
    assert "due" not in cme.claims_rereads(bank, RND, extra=False).values()
    assert list(cme.claims_rereads(bank, RND).values()).count("due") == 3


def test_an_unsigned_figure_under_another_kind_is_due_before_a_claim_that_needs_no_signature():
    """#558 item 2 (ADR 0033 amendment, #513): among the due claims, a figure filed as a
    recommendation and not signed is read again first, as a dose or threshold not signed is,
    however lately it was read; once signed it has no such place."""
    cut = "Sprocket therapy is avoided when the widget count is below 30."
    rows = [
        claim("a", POINT, "corroborated", checked="2025-01-01"),
        claim("b", POINT, "corroborated", checked="2025-02-01"),
        claim(
            "f", POINT, "corroborated", kind="recommendation", statement=cut, checked="2026-12-01"
        ),
        claim("s", POINT, "signed", signed="2026-12-01", checked="2020-01-01"),
    ]
    bank = record_bank(rows)
    assert cme.claims_due(bank["claims"], RND, {"s"}, n=1) == ["f"]
    assert cme.claims_due(bank["claims"], RND, {"s"}) == ["f", "a", "b"]
    # the same figure once signed: placed by its date alone, after the two read longer ago
    rows[2] = dict(rows[2], standing="signed", signed="2026-12-02")
    signed = record_bank(rows)["claims"]
    rnd = next(  # a round whose draw has the signed figure due (about one round in ten)
        r
        for r in (cme.claims_round(SECRET, "S%04d" % i) for i in range(200))
        if cme.claim_reread_draw("f", "due:" + r) < cme.CLAIMS_SIGNED_SAMPLE
    )
    assert cme.claims_due(signed, rnd, {"s"}) == ["a", "b", "f"]


def test_what_a_claim_may_do_once_confirmed():
    rows = [
        claim("k", POINT, "checked"),
        claim("x", POINT, "contested"),
        claim("d", POINT, "checked", kind="dose"),
    ]
    bank = record_bank(rows)
    assert cme.claim_uses(bank, "k", RND)["key"] is False
    assert cme.claims_if_confirmed(bank, "k", RND, cme.parse_date(DAY))["key"] is True
    assert cme.claims_if_confirmed(bank, "x", RND, cme.parse_date(DAY))["key"] is True
    dose = cme.claims_if_confirmed(bank, "d", RND, cme.parse_date(DAY))
    assert dose["key"] is True and dose["card"] is True  # a second reading that agrees (#840)
    dose = cme.claims_if_confirmed(bank, "d", RND, cme.parse_date(DAY), signed_only=True)
    assert dose["key"] is False and dose["teach"] is True  # signatures required: once signed
    rows[1]["kind"] = "dose"  # contested: only a physician settles a dose (#840)
    bank = record_bank(rows)
    assert cme.claims_if_confirmed(bank, "x", RND, cme.parse_date(DAY))["key"] is False


# ---------------------------------------------------------------- the command


def learner(tmp_path, **config):
    w = Learner(tmp_path / "w").setup(tmp_path, config=dict({"claims_first": True}, **config))
    st = w.read_ledger()
    st["claims_secret"] = SECRET
    w.write_ledger(st)
    w.open(today="2026-03-02")
    w.run_json("--today", "2026-03-02", "prepare", "--work", w.path)
    return w


def one_subtopic(w):
    plan = w.read_json("next", "plan.json")
    sid = next(cme.claims_item_subtopic(it) for it in plan["items"] if it.get("subtopic"))
    return sid, plan


ROWS = 12


def fetched(w, sid):
    rows = [claim("k%02d" % i, sid, "checked", checked="2026-01-%02d" % (i + 1)) for i in range(8)]
    rows += [claim("s%02d" % i, sid, "corroborated") for i in range(3)]
    rows += [claim("x00", sid, "contested")]
    bank_file(w, sid, rows)
    reading = {"claim": "s00", "point": sid, "round": "e" * 32, "date": "2026-02-01"}
    readings = [dict(reading, verdict="agree"), "not a reading"]
    path = cme.claims_readings_file(w.path, sid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in readings))
    return rows, [readings[0]]


@pytest.mark.parametrize("extra", [True, False])
def test_claims_plan_says_which_claims_are_read_again(tmp_path, extra):
    w = learner(tmp_path, claims_reread=extra)
    sid, _ = one_subtopic(w)
    rows, readings = fetched(w, sid)
    claims(w)
    out = claims(w, "--fetched")
    assert out["readings"] == 1 and out["readings_passed_over"] == 1
    assert out["claims_reread"] is extra
    rnd = cme.claims_round(SECRET, w.read_ledger()["next_id"])
    want = cme.claims_rereads(record_bank(rows, readings), rnd, extra=extra)
    doc = w.read_json("next", "claims_plan.json")
    got = {}
    for item in doc["items"]:
        for c in item["claims"]:
            got[c["id"]] = c.get("reread_why") if c["reread"] else None
            assert ("if_confirmed" in c) is c["reread"]
    assert {k: v for k, v in got.items() if v} == want
    assert want["x00"] == "contested"
    assert sum(v == "due" for v in want.values()) == (min(3, ROWS - len(want)) if extra else 0)
    assert out["reread"] == {
        "drawn": list(want.values()).count("drawn"),
        "contested": 1,
        "due": list(want.values()).count("due"),
    }
    assert "carry this round's key" in doc["note"]
    assert "lib-" in doc["note"] and "cite the bank claim" in doc["note"]
    # the secret is the ledger's; nothing printed names it
    assert SECRET not in json.dumps(out)


def test_the_job_keeps_a_new_secret_until_the_ledger_does(tmp_path):
    w = Learner(tmp_path / "w").setup(tmp_path, config={"claims_first": True})
    w.open(today="2026-03-02")
    w.run_json("--today", "2026-03-02", "prepare", "--work", w.path)
    sid, _ = one_subtopic(w)
    fetched(w, sid)
    claims(w)
    r = w.run("claims", "--work", w.path, "--plan", w.p("next", "plan.json"), "--fetched")
    info = w.read_json("work.json")
    assert len(info["claims_secret"]) == 64 and info["claims_secret"] not in r.stdout
    assert "claims_secret" not in w.read_ledger()


# ---------------------------------------------------------------- the readings, written out


def bank_claim(cid, point=POINT, **fields):
    c = wid(cid, point=point, standing="checked", checked="2026-10-01")
    c["uses"] = {"key": False, "teach": True, "card": False, "why": []}
    c["reread"] = True
    c["reread_why"] = "drawn"
    c["if_confirmed"] = {"key": True, "teach": True, "card": True, "why": []}
    c.update(fields)
    return c


def real_bank_claims(n=3):
    """Bank claims of a checkout of the claims repository (CLINICAL_CME_CLAIMS), or None."""
    root = os.environ.get("CLINICAL_CME_CLAIMS")
    if not root:
        return None
    folder = os.path.join(root, "claims")
    out = []
    for dirpath, _, files in sorted(os.walk(folder)):
        for name in sorted(f for f in files if f.endswith(".jsonl")):
            with open(os.path.join(dirpath, name), encoding="utf-8") as fh:
                out += [json.loads(line) for line in fh if line.strip()]
            if len(out) >= n:
                return out[:n]
    return out[:n]


@pytest.fixture
def on(tmp_path):
    nxt = Next(tmp_path).setup(config={"claims_first": True})
    folder = nxt.p("next")
    cited_round(folder)
    checks(folder)
    return nxt


def with_rereads(folder, rows):
    plan = {
        "kind": "claims_plan",
        "items": [{"item": 1, "slot": "mcq", "claims": rows}],
    }
    write(folder, "claims_plan.json", json.dumps(plan))


def test_each_bank_claim_read_becomes_a_reading_the_bank_takes(on):
    folder = on.p("next")
    real = real_bank_claims()
    rows = (
        [dict(c, **{k: v for k, v in bank_claim(c["id"]).items() if k not in c}) for c in real]
        if real
        else [bank_claim("lib-1-%016x" % i) for i in range(3)]
    )
    for c in rows:
        c["reread"] = True
    rows += [bank_claim("rnd-%016x" % 9, reread=False)]  # not read again: no reading
    with_rereads(folder, rows)
    given(folder, [wid("qc1"), wid("qc2")], [wid("cc1")])
    listed = [
        c["id"] for c in cme.checks_lines(os.path.join(folder, "claims_to_check_questions.jsonl"))
    ]
    a, b, c3 = (r["id"] for r in rows[:3])
    assert listed == ["qc1", "qc2", a, b, c3]
    verdicts(
        folder,
        "questions",
        [
            {"id": "qc1", "verdict": "confirmed"},
            {"id": "qc2", "verdict": "confirmed"},
            {"id": a, "verdict": "confirmed"},
            {"id": b, "verdict": "overstated", "says": "the page says  so for\nmost widgets"},
            {"id": c3, "verdict": "unreachable", "tried": "the page and a copy"},
        ],
    )
    verdicts(folder, "case", [{"id": "cc1", "verdict": "confirmed"}])
    r, out = on.finish()
    assert out["stashed"] is True, out
    assert out["checks"]["bank_claims"] == {
        "cited": 0,
        "reread": 3,
        "confirmed": 1,
        "disputed": 1,
        "unreachable": 1,
        "extra": 0,
        "offered": 4,
        "usable": {"key": 0, "teach": 4, "card": 0},
    }
    sid = on.read_json("publish", "data", "state.json")["next_id"]
    rel = "data/claims/%s.readings.jsonl" % sid
    assert out["claims_out"]["readings"] == {
        "written": 2,
        "agree": 1,
        "disagree": 1,
        "unreachable": 1,
        "out_of_form": 0,
        "file": rel,
        "kept": 0,
    }
    assert rel in [f["as"] for f in out["files"]]
    ledger = on.read_json("publish", "data", "state.json")
    secret = ledger["claims_secret"]
    assert len(secret) == 64 and secret not in r.stdout
    rnd = cme.claims_round(secret, sid)
    path = on.p("publish", *rel.split("/"))
    lines = [
        json.loads(x) for x in read(os.path.dirname(path), os.path.basename(path)).splitlines()
    ]
    assert lines == [
        {"claim": a, "point": rows[0]["point"], "round": rnd, "date": DAY, "verdict": "agree"},
        {
            "claim": b,
            "point": rows[1]["point"],
            "round": rnd,
            "date": DAY,
            "verdict": "disagree",
            "says": "the page says so for most widgets",
        },
    ]
    assert secret not in read(os.path.dirname(path), os.path.basename(path))
    # the round's own claims carry its name, so the bank never counts its reading of them
    mine = on.p("publish", "data", "claims", "%s.jsonl" % sid)
    own = [json.loads(x) for x in read(os.path.dirname(mine), os.path.basename(mine)).splitlines()]
    assert own and {c["round"] for c in own} == {rnd}
    # the readings are in the bank's format
    text = read(os.path.dirname(path), os.path.basename(path))
    found, problems = cme.read_readings_file(
        text, points=cme.checks_bank_points(), claims={c["id"]: c for c in rows}
    )
    assert problems == [] and len(found) == 2
    root = os.environ.get("CLINICAL_CME_CLAIMS")  # a checkout of the claims repository
    if root and real:
        claims_file = on.p("publish", "data", "claims", "%s.jsonl" % sid)
        run = subprocess.run(
            [
                sys.executable,
                os.path.join(root, "check.py"),
                "--submission",
                claims_file,
                "--readings",
                path,
            ],
            capture_output=True,
            text=True,
        )
        assert run.returncode == 0, run.stdout + run.stderr
        assert "0 problems" in run.stdout


def test_the_same_round_prepared_again_keeps_its_readings_and_its_secret(on):
    folder = on.p("next")
    first = bank_claim("lib-1-%016x" % 1)
    with_rereads(folder, [first])
    given(folder, [wid("qc1"), wid("qc2")], [wid("cc1")])
    verdicts(
        folder,
        "questions",
        [{"id": i, "verdict": "confirmed"} for i in ("qc1", "qc2", first["id"])],
    )
    verdicts(folder, "case", [{"id": "cc1", "verdict": "changed", "says": "monthly"}])
    _, out = on.finish()
    assert out["stashed"] is False  # sent back once: nothing written yet
    assert "claims_secret" not in on.read_ledger()
    rechecked(folder)  # the re-check after the revision (#423): nothing new to read
    _, out = on.finish("--revised")
    assert out["claims_out"]["readings"]["written"] == 1
    secret = on.read_json("publish", "data", "state.json")["claims_secret"]
    # the job's secret went into the ledger: the same name as `claims` drew with
    assert on.read_json("work.json").get("claims_secret") in (None, secret)


def test_a_disagreement_with_a_link_is_left_out_and_counted(on):
    folder = on.p("next")
    b = bank_claim("lib-1-%016x" % 2)
    with_rereads(folder, [b])
    given(folder, [wid("qc1"), wid("qc2")], [wid("cc1")])
    verdicts(
        folder,
        "questions",
        [{"id": "qc1", "verdict": "confirmed"}, {"id": "qc2", "verdict": "confirmed"}]
        + [{"id": b["id"], "verdict": "changed", "says": "see www.example.com for it"}],
    )
    verdicts(folder, "case", [{"id": "cc1", "verdict": "confirmed"}])
    _, out = on.finish()  # a changed claim sends the round back once
    rechecked(folder)
    _, out = on.finish("--revised")
    read_out = out["claims_out"]["readings"]
    assert read_out["out_of_form"] == 1 and read_out["written"] == 0 and read_out["file"] is None


# ---------------------------------------------------------------- off, and the setting


def test_with_claims_first_off_nothing_changes(tmp_path):
    nxt = Next(tmp_path).setup()
    _, out = nxt.check().finish()
    assert out["stashed"] is True and "claims_out" not in out
    assert [f["as"] for f in out["files"]] == ["data/prepared.json", "data/state.json"]
    assert "claims_secret" not in nxt.read_json("publish", "data", "state.json")
    assert "claims_secret" not in nxt.read_json("work.json")


def test_the_setting_is_on_by_default_and_read_through_one_accessor():
    st = examples.load_ledger("mid_curriculum", raw=True)
    assert "claims_reread" not in st["config"]
    st = cme.make_current(st)
    assert st["config"]["claims_reread"] is True and cme.claims_reread(st) is True
    assert cme.DEFAULT_CONFIG["claims_reread"] is True
    for value, on in ((None, True), (True, True), (False, False)):
        raw = examples.load_ledger("mid_curriculum", raw=True)
        raw["config"]["claims_reread"] = value
        assert cme.claims_reread(cme.make_current(raw)) is on


def test_validate_refuses_a_value_that_is_not_true_or_false(tmp_path, capsys):
    st = examples.load_ledger("mid_curriculum", raw=True)
    st["config"]["claims_reread"] = "yes"
    path = tmp_path / "state.json"
    path.write_text(json.dumps(st), encoding="utf-8")
    assert cme.main(["validate", str(path)]) != 0
    assert "config.claims_reread" in capsys.readouterr().out
    st["claims_secret"] = 5  # the secret is a string
    path.write_text(json.dumps(dict(st, config=dict(st["config"], claims_reread=False))))
    assert cme.main(["validate", str(path)]) != 0
    assert "claims_secret" in capsys.readouterr().out


def test_settings_turns_it_off_and_the_prepared_round_stands(tmp_path):
    w = Played(tmp_path).setup()
    w.check().finish()
    w.publish()
    w.forget_job()
    w.open(today=PLAYED_DAY)
    out = w.run_json(
        "--today", PLAYED_DAY, "settings", "--work", w.path, "--config", '{"claims_reread": false}'
    )
    assert out["config"]["claims_reread"] is False and out["prepared"]["kept"] is True
    assert w.read_json("publish", "data", "state.json")["config"]["claims_reread"] is False
    r = w.run("settings", "--work", w.path, "--config", '{"claims_reread": "no"}', ok=False)
    assert "config.claims_reread must be true or false" in r.stdout


# ---------------------------------------------------------------- the round prepared again (#522)


def _prepare_again(on, rows, questions, settings=None):
    """The round published, then prepared again under the same id in a new job that, like every
    session, reads the store's prepared round and never data/claims/ (issue #522). `settings`: a
    change in a job between them that sets the prepared round aside (emptied)."""
    on.publish()
    claims_dir = on.store("data", "claims")
    assert sorted(os.listdir(claims_dir))  # the first preparation wrote its files
    for name in os.listdir(claims_dir):  # the session does not read them
        os.remove(os.path.join(claims_dir, name))
    if settings:
        on.forget_job()
        on.open(today=DAY)
        on.run("--today", DAY, "settings", "--work", on.path, "--config", json.dumps(settings))
        on.publish()
        for name in os.listdir(claims_dir):
            os.remove(os.path.join(claims_dir, name))
    on.forget_job()
    on.open(today=DAY)
    on.run("--today", DAY, "prepare", "--work", on.path)
    folder = on.p("next")
    st, plan = on.read_ledger(), on.read_json("next", "plan.json")
    for name, text in examples.sealed_files(st, plan).items():
        on.write(os.path.join("next", name), text)
    cited_round(folder)
    checks(folder)
    with_rereads(folder, rows)
    given(folder, questions, [wid("cc1")])
    return folder


def _first_preparation(on):
    folder = on.p("next")
    rows = [bank_claim("lib-1-%016x" % i) for i in range(3)]
    with_rereads(folder, rows)
    given(folder, [wid("qc1"), wid("qc2")], [wid("cc1")])
    a, b, c3 = (r["id"] for r in rows)
    verdicts(
        folder,
        "questions",
        [
            {"id": "qc1", "verdict": "confirmed"},
            {"id": "qc2", "verdict": "confirmed"},
            {"id": a, "verdict": "confirmed"},
            {"id": b, "verdict": "overstated", "says": "most widgets"},
            {"id": c3, "verdict": "unreachable", "tried": "the page"},
        ],
    )
    verdicts(on.p("next"), "case", [{"id": "cc1", "verdict": "confirmed"}])
    _, out = on.finish()
    assert out["stashed"] is True and out["claims_out"]["readings"]["written"] == 2
    return rows


def _second_preparation(on, rows, folder):
    a, b = rows[0]["id"], rows[1]["id"]
    verdicts(
        folder,
        "questions",
        [
            {"id": "qc1", "verdict": "confirmed"},
            {"id": "qc2", "verdict": "confirmed"},
            {"id": b, "verdict": "confirmed"},  # read again: the new reading replaces the first
            {"id": rows[3]["id"], "verdict": "confirmed"},
        ],
    )
    verdicts(folder, "case", [{"id": "cc1", "verdict": "confirmed"}])
    _, out = on.finish()
    assert out["stashed"] is True, out
    sid = on.read_json("publish", "data", "state.json")["next_id"]
    lines = {}
    for kind in ("jsonl", "readings.jsonl"):
        path = on.p("publish", "data", "claims", "%s.%s" % (sid, kind))
        lines[kind] = [
            json.loads(x) for x in read(os.path.dirname(path), "%s.%s" % (sid, kind)).splitlines()
        ]
    readings = {r["claim"]: r["verdict"] for r in lines["readings.jsonl"]}
    assert readings == {a: "agree", b: "agree", rows[3]["id"]: "agree"}
    assert out["claims_out"]["readings"]["kept"] == 1  # a; b written anew
    assert out["claims_out"]["kept"] == 1  # qc2's claim, which this preparation did not write
    assert len(lines["jsonl"]) == 4  # qc1 (once), the first qc2 kept, the new qc2, cc1
    return out


def test_a_round_prepared_again_keeps_the_earlier_claims_and_readings(on):
    """`--replace` (issue #522): the session reads data/prepared.json and never data/claims/; the
    prepared round carries the claims and readings packed, so the new preparation keeps those it
    does not write anew."""
    rows = _first_preparation(on)
    doc = on.read_json("publish", "data", "prepared.json")
    carry = cme.unpack(doc["claims"])
    assert carry["round"] == on.read_ledger()["next_id"] and carry["readings"].count("\n") == 2
    assert "agree" not in json.dumps(doc)  # packed, as the round is: not readable at a glance
    rows.append(bank_claim("lib-1-%016x" % 7))
    folder = _prepare_again(
        on, [rows[1], rows[3]], [wid("qc1"), wid("qc2", statement="Widgets are kept in pairs.")]
    )
    _second_preparation(on, rows, folder)


def test_a_prepared_round_set_aside_keeps_its_claims_for_the_next_preparation(on):
    """A setting that sets the prepared round aside empties it; the empty one keeps the packed
    claims, so the round prepared anew under the same id still keeps them (issue #522)."""
    rows = _first_preparation(on)
    rows.append(bank_claim("lib-1-%016x" % 7))
    folder = _prepare_again(
        on,
        [rows[1], rows[3]],
        [wid("qc1"), wid("qc2", statement="Widgets are kept in pairs.")],
        settings={"session_minutes": 25},
    )
    _second_preparation(on, rows, folder)


def test_claims_carried_for_another_round_are_not_kept(tmp_path):
    doc = {
        "v": 1,
        "empty": True,
        "claims": cme.pack({"round": "S0007", "claims": "x", "readings": "y"}),
    }
    path = tmp_path / "prepared.json"
    path.write_text(json.dumps(doc))
    info = {"found": {cme.PREPARED_PATH: str(path)}}
    assert cme.carried_claims(str(tmp_path), info, "S0008") == {"claims": "", "readings": ""}
    assert cme.carried_claims(str(tmp_path), info, "S0007") == {"claims": "x", "readings": "y"}
    path.write_text('{"v": 1, "empty": true, "claims": "not packed"}')
    assert cme.carried_claims(str(tmp_path), info, "S0007") == {"claims": "", "readings": ""}
