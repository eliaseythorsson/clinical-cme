# SPDX-License-Identifier: MIT
"""Issue #498 (with #556; #426, ADR 0033): the round's submission to the claims inbox is written
at the **save**, once the round's last answer is in, never when the round is prepared. A prepared
round carries its own claims and readings packed with it; `start` brings them into the work
folder with the round, and `save` writes `claims_submission.json` from them alone, with a checksum
the bank's merge verifies, and prints `submit`.

The rule these tests guard is blinding (rule 1). The submission must hold the round just played
and nothing else: not the round prepared after it, not a preparation of the same round id that
was never played, not the case of a round ended before its case. Every round here writes claims
that carry its own marker word (ALPHA: the round played; BRAVO: a round prepared later; ZULU: a
preparation set aside), so a leak is a marker found where it must not be. Claim text is
synthetic: widgets, never guideline text."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import examples
from examples import cme
from test_claims_checks import checks, cited_round, jsonl, read, write
from test_claims_out import given, verdicts, wid
from test_claims_reread import bank_claim
from test_finish_prepare import DAY, Next
from test_turn import ANSWERS as TURN_ANSWERS
from test_turn import FEEDBACK as TURN_FEEDBACK
from test_turn import Turns, at, fill, prepared_store
from test_turn_case import learner as case_learner
from test_turn_case import prepared as prepared_case
from test_turn_labels import STOP, advance, finish

INBOX = "bd302120-ead9-426f-a613-81c1eed0bf7d"
PLAYED_DAY = "2026-11-03"
ON = {"claims_first": True, "claims_inbox": INBOX}
MARKERS = ("ALPHA", "BRAVO", "ZULU")
BANK_Q, BANK_Q2, BANK_C = ("lib-1-%016x" % n for n in (1, 2, 3))


# ---------------------------------------------------------------- a round, written with a marker


def write_round(nxt, tag, n=0):
    """The round planned in next/, written claims first, every claim and reading carrying `tag`:
    two claims of the questions and one of the case, a bank claim the questions read again and
    agree with, one they disagree with, and one the case reads again. `n` moves the bank claims,
    so that two rounds read different ones."""
    folder = nxt.p("next")
    cited_round(folder)
    checks(folder)
    q, q2, c = ("lib-1-%016x" % (int(x[-16:], 16) + 10 * n) for x in (BANK_Q, BANK_Q2, BANK_C))
    plan = {
        "kind": "claims_plan",
        "items": [
            {"item": 1, "slot": "mcq", "claims": [bank_claim(q), bank_claim(q2)]},
            {"item": 4, "slot": "case", "claims": [bank_claim(c)]},
        ],
    }
    write(folder, "claims_plan.json", json.dumps(plan))
    given(
        folder,
        [
            wid("qc1", statement="%s widgets are tuned once a week." % tag),
            wid("qc2", statement="%s widgets are oiled monthly." % tag),
        ],
        [wid("cc1", statement="%s CASE widgets are retuned after a fall." % tag)],
    )
    verdicts(
        folder,
        "questions",
        [{"id": i, "verdict": "confirmed"} for i in ("qc1", "qc2", q)]
        + [{"id": q2, "verdict": "overstated", "says": "%s page says most widgets" % tag}],
    )
    verdicts(folder, "case", [{"id": i, "verdict": "confirmed"} for i in ("cc1", c)])
    return {"questions": [q, q2], "case": [c]}


def prepared(tmp_path, tag="ALPHA", **config):
    """A learner whose next round is prepared (stashed, not yet published) with `tag`'s claims."""
    nxt = Next(tmp_path).setup(config=dict(ON, **config))
    write_round(nxt, tag)
    _, out = nxt.finish()
    assert out["stashed"] is True, out
    assert out["claims_out"]["written"] == 3 and out["claims_out"]["readings"]["written"] == 3
    return nxt, out


def prepare_again(nxt, tag, n=1):
    """In the job as it stands: plan the next round again (what `turn --prepare --replace` runs)
    and write it with `tag`'s claims."""
    nxt.run("--today", DAY, "prepare", "--work", nxt.path)
    current = nxt.pub("data", "state.json")  # the job's ledger: the publish set's, else the store's
    st = nxt.read_json(current) if os.path.isfile(current) else nxt.read_ledger()
    plan = nxt.read_json("next", "plan.json")
    for name, text in examples.sealed_files(st, plan).items():
        nxt.write(os.path.join("next", name), text)
    write_round(nxt, tag, n)
    _, out = nxt.finish()
    assert out["stashed"] is True, out
    return out


def new_session(nxt, *extra):
    """The job's files reach the store; a new session starts the round on it."""
    nxt.publish()
    nxt.forget_job()
    return nxt.start(PLAYED_DAY, *extra)


def save(nxt, parts=("questions", "case"), ok=True, types=None):
    """The round as graded: the items of `parts` only (a case set aside is not in the record);
    `types`: of those, only the items of these types."""
    st, plan = nxt.read_ledger(), nxt.read_json("plan.json")
    rnd = examples.round_for(st, plan)
    kinds = {"questions": ("mcq", "focused"), "case": ("case",)}
    keep = [k for p in parts for k in kinds[p] if types is None or k in types]
    rnd["items"] = [it for it in rnd["items"] if it["type"] in keep]
    if types is not None:
        assert {it["type"] for it in rnd["items"]} == set(keep), "the plan lacks a type asked for"
    topics = {it["topic"] for it in rnd["items"]}
    rnd["gaps"] = [g for g in rnd["gaps"] if g["topic"] in topics]
    if "case" not in parts:
        rnd.pop("case", None)
    nxt.write("round.json", rnd)
    nxt.write("answers.md", "<!-- answers: questions -->\nQ1 B\n<!-- /answers -->\n")
    nxt.write("feedback.md", "Feedback text")
    r = nxt.run(
        "--today", PLAYED_DAY, "save", "--work", nxt.path, "--at", "2026-11-03T08:15:00Z", ok=ok
    )
    return r, (json.loads(r.stdout) if ok else None)


def submission(nxt):
    path = nxt.p(cme.CLAIMS_SUBMISSION_FILE)
    if not os.path.isfile(path):
        return None, ""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    return json.loads(text), text


def everything_written(nxt):
    """Every byte the job could hand the examiner outside the sealed and store files: the work
    folder's own top-level files a round's save writes or prints from."""
    out = ""
    for name in sorted(os.listdir(nxt.path)):
        full = nxt.p(name)
        if os.path.isfile(full) and name == cme.CLAIMS_SUBMISSION_FILE:
            with open(full, encoding="utf-8") as fh:
                out += fh.read()
    return out


def assert_holds_only(nxt, r, tag, claims, readings):
    """The submission holds `tag`'s lines and no other round's; so does what the save printed."""
    doc, text = submission(nxt)
    assert doc is not None, "no submission was written"
    for other in MARKERS:
        if other != tag:
            assert other not in text, "the submission holds a %s line: another round's" % other
            assert other not in r.stdout, "the save printed a %s line" % other
            assert other not in everything_written(nxt)
    assert tag not in r.stdout  # counts, ids and paths only, also of the round played
    assert len(doc["claims"]) == claims and len(doc["readings"]) == readings
    assert all(tag in c["statement"] for c in doc["claims"])
    assert all(tag in r_.get("says", tag) for r_ in doc["readings"])
    assert doc["checksum"] == cme.submission_checksum(doc)
    return doc


# ---------------------------------------------------------------- nothing at the preparation


def test_the_preparation_writes_no_submission_and_prints_no_submit(tmp_path):
    """#498, #556: at the preparation the round is sealed, so there is nothing for the examiner
    to post: no hint, and no submission file anywhere in the work folder."""
    nxt, out = prepared(tmp_path)
    assert "submit" not in out
    for folder, _, names in os.walk(nxt.path):
        assert cme.CLAIMS_SUBMISSION_FILE not in names, folder
    for word in MARKERS:
        assert word not in json.dumps(out)


def test_the_prepared_round_carries_its_own_claims_packed_with_it(tmp_path):
    nxt, _ = prepared(tmp_path)
    doc = nxt.read_json("publish", "data", "prepared.json")
    assert "ALPHA" not in json.dumps(doc)  # packed, as the round is
    own = cme.unpack(doc["payload"])["claims"]
    assert set(own) == {"v", "parts"} and set(own["parts"]) == set(cme.SEALED_FILES)
    q, c = (own["parts"][s] for s in cme.SEALED_FILES)
    assert [len(q["claims"]), len(q["readings"])] == [2, 2]
    assert [len(c["claims"]), len(c["readings"])] == [1, 1]
    assert all("CASE" in x["statement"] for x in c["claims"])
    assert not any("CASE" in x["statement"] for x in q["claims"])


def test_a_round_prepared_without_claims_first_carries_none(tmp_path):
    nxt = Next(tmp_path).setup(config={"claims_inbox": INBOX})
    _, out = nxt.check().finish()
    assert out["stashed"] is True and "submit" not in out
    assert "claims" not in nxt.payload()
    start = new_session(nxt)
    assert start["prepared"]["used"] is True
    assert not os.path.exists(nxt.p(cme.ROUND_CLAIMS_FILE))
    _, out = save(nxt)
    assert "submit" not in out and submission(nxt)[0] is None


# ---------------------------------------------------------------- start: the round's own claims


def test_start_brings_the_rounds_claims_with_the_round_and_prints_nothing_of_them(tmp_path):
    nxt, _ = prepared(tmp_path)
    nxt.publish()
    nxt.forget_job()
    r = nxt.run("--today", PLAYED_DAY, "start", "--work", nxt.path, "--store", nxt.store())
    start = json.loads(r.stdout)
    assert start["prepared"]["used"] is True
    for word in MARKERS + (cme.ROUND_CLAIMS_FILE, "submit"):
        assert word not in r.stdout, word  # before the answers: not even the file's name
    held = nxt.read_json(cme.ROUND_CLAIMS_FILE)
    assert set(held) == {"v", "key", "parts"}
    assert nxt.read_json("plan.json")["prepared"]["claims"] == held["key"]
    stored = nxt.read_json("store", "data", "prepared.json")["payload"]
    assert held["key"] == hashlib.sha256(stored.encode("ascii")).hexdigest()
    assert not os.path.exists(nxt.p(cme.CLAIMS_SUBMISSION_FILE))


# ---------------------------------------------------------------- the save: the round played


def test_the_save_writes_the_submission_of_the_round_played_and_prints_submit(tmp_path):
    nxt, _ = prepared(tmp_path)
    new_session(nxt)
    r, out = save(nxt)
    doc = assert_holds_only(nxt, r, "ALPHA", claims=3, readings=3)
    submit = out["submit"]
    assert submit["inbox"] == INBOX and submit["claims"] == 3 and submit["readings"] == 3
    assert submit["file"] == nxt.p(cme.CLAIMS_SUBMISSION_FILE)  # the work folder, never next/
    assert submit["path"] == "inbox/<your id>/submissions/" + submit["id"]
    assert cme.CLAIM_ID_RE.match(submit["id"])
    assert submit["checksum"] == doc["checksum"]
    # #588: `created` printed, so the owner's write by path never opens the file
    assert submit["created"] == doc["created"]
    assert "db_write_files" in submit["how"] and "db_write" in submit["how"].replace(
        "db_write_files", ""
    )
    assert set(doc) == {"round", "created", "claims", "readings", "engine", "checksum"}
    assert doc["engine"] == cme.SKILL_VERSION and doc["created"] == "2026-11-03T08:15:00Z"
    # the round's anonymous name, never its id; every line names the same round
    assert cme.CLAIM_ROUND_RE.match(doc["round"]) and submit["id"].startswith(doc["round"][:16])
    assert {x["round"] for x in doc["claims"] + doc["readings"]} == {doc["round"]}
    assert all(c["standing"] == "checked" and c["origin"] == "round" for c in doc["claims"])
    verdict = sorted(x["verdict"] for x in doc["readings"])
    assert verdict == ["agree", "agree", "disagree"]
    # every line passes the entry check the bank runs on a submission
    points = cme.checks_bank_points()
    for c in doc["claims"]:
        assert cme.claim_problems(c, points=points, submission=True) == []
    for x in doc["readings"]:
        assert cme.claim_reading_problems(x, points=points) == []


def test_the_save_run_again_writes_the_same_submission(tmp_path):
    """One round, one submission document: the same id, time and checksum, so posting it again
    sets the same document on the inbox page."""
    nxt, _ = prepared(tmp_path)
    new_session(nxt)
    _, first = save(nxt)
    text = submission(nxt)[1]
    r = nxt.run("--today", PLAYED_DAY, "save", "--work", nxt.path, "--at", "2026-11-03T09:40:00Z")
    assert json.loads(r.stdout)["submit"] == first["submit"]
    assert submission(nxt)[1] == text


@pytest.mark.parametrize("config", [{"claims_inbox": None}, {"claims_inbox": None, "mcqs": 3}])
def test_without_an_inbox_nothing_is_written_or_printed(tmp_path, config):
    nxt, _ = prepared(tmp_path, **config)
    new_session(nxt)
    assert os.path.isfile(nxt.p(cme.ROUND_CLAIMS_FILE))  # the round still carries its claims
    _, out = save(nxt)
    assert "submit" not in out and submission(nxt)[0] is None


# ---------------------------------------------------------------- the save: nothing else


def test_a_round_prepared_in_the_same_job_before_the_save_is_not_in_the_submission(tmp_path):
    """The one thing that can still leak (#562 §5): the next round prepared before the save. Its
    claims are then in the publish set under the same round id (the ledger's next id moves on
    only with the save), beside the round played. None of them is submitted."""
    nxt, _ = prepared(tmp_path)
    new_session(nxt)
    prepare_again(nxt, "BRAVO")
    sid = nxt.read_json("work.json")["session_id"]
    with open(nxt.pub("data", "claims", "%s.jsonl" % sid), encoding="utf-8") as fh:
        both = fh.read()
    assert "ALPHA" in both and "BRAVO" in both  # the trap is set: one file, both rounds
    carried = cme.unpack(nxt.read_json("publish", "data", "prepared.json")["claims"])
    assert carried["round"] == sid and "BRAVO" in carried["claims"]
    r, out = save(nxt)
    assert_holds_only(nxt, r, "ALPHA", claims=3, readings=3)
    assert out["submit"]["claims"] == 3


def test_a_round_another_job_prepared_under_the_same_id_is_not_in_the_submission(tmp_path):
    """`--replace` from a prepare-only job while the round is being played: the store then holds
    another round under the played round's id, and the session's store copy after it reads the
    store again. The submission is still the round played."""
    nxt, _ = prepared(tmp_path)
    nxt.publish()
    nxt.forget_job()
    other = Next(str(tmp_path / "other"))
    shutil.copytree(nxt.store(), other.store())
    nxt.start(PLAYED_DAY)
    other.open(today=DAY)
    prepare_again(other, "BRAVO")
    other.publish()
    for folder, _, names in os.walk(other.store()):  # the store as the session reads it again
        for name in names:
            src = os.path.join(folder, name)
            rel = os.path.relpath(src, other.store())
            if rel.replace(os.sep, "/") in ("data/prepared.json",) or "claims" in rel:
                os.makedirs(os.path.dirname(nxt.store(rel)), exist_ok=True)
                shutil.copyfile(src, nxt.store(rel))
    with open(nxt.store("data", "prepared.json"), encoding="utf-8") as fh:
        assert "BRAVO" in cme.unpack(json.load(fh)["claims"])["claims"]
    r, _ = save(nxt)
    assert_holds_only(nxt, r, "ALPHA", claims=3, readings=3)


def test_a_preparation_replaced_before_it_was_played_is_not_in_the_submission(tmp_path):
    """`--replace` before the round is played (#522): the prepared round carries the earlier
    preparation's claims for the learner's store, but that preparation was never played and its
    topics come back, so only the preparation played is submitted."""
    nxt, _ = prepared(tmp_path, tag="ZULU")
    nxt.publish()
    nxt.forget_job()
    nxt.open(today=DAY)
    out = prepare_again(nxt, "ALPHA")
    assert out["claims_out"]["kept"] == 3 and out["claims_out"]["readings"]["kept"] == 3
    new_session(nxt)
    with open(nxt.store("data", "prepared.json"), encoding="utf-8") as fh:
        assert "ZULU" in cme.unpack(json.load(fh)["claims"])["claims"]
    r, _ = save(nxt)
    assert_holds_only(nxt, r, "ALPHA", claims=3, readings=3)


def test_a_round_written_at_the_session_submits_nothing_of_the_preparation_set_aside(tmp_path):
    """A prepared round set aside (emptied; its claims kept packed for the store, #522) and the
    round written at the session instead: the round played wrote no claims, and the set-aside
    preparation's are of items never answered."""
    nxt, _ = prepared(tmp_path, tag="ZULU")
    nxt.publish()
    nxt.forget_job()
    nxt.open(today=DAY)
    nxt.run("--today", DAY, "settings", "--work", nxt.path, "--config", '{"session_minutes": 25}')
    start = new_session(nxt)
    assert start["prepared"]["used"] is False
    emptied = nxt.read_json("store", "data", "prepared.json")
    assert emptied.get("empty") is True and "ZULU" in cme.unpack(emptied["claims"])["claims"]
    assert not os.path.exists(nxt.p(cme.ROUND_CLAIMS_FILE))
    for name, text in examples.sealed_files(nxt.read_ledger(), nxt.read_json("plan.json")).items():
        nxt.write(name, text)
    r, out = save(nxt)
    assert "submit" not in out and submission(nxt)[0] is None
    assert "ZULU" not in r.stdout


def test_a_round_started_again_without_the_prepared_round_drops_its_claims(tmp_path):
    """The prepared round taken, then the round started again and written now (`--no-prepared`):
    the first start's claims must not stay in the work folder for the second round's save."""
    nxt, _ = prepared(tmp_path)
    new_session(nxt)
    assert os.path.isfile(nxt.p(cme.ROUND_CLAIMS_FILE))
    again = nxt.run_json("--today", PLAYED_DAY, "start", "--work", nxt.path, "--no-prepared")
    assert again["prepared"]["used"] is False
    assert not os.path.exists(nxt.p(cme.ROUND_CLAIMS_FILE))
    for name, text in examples.sealed_files(nxt.read_ledger(), nxt.read_json("plan.json")).items():
        nxt.write(name, text)
    _, out = save(nxt)
    assert "submit" not in out and submission(nxt)[0] is None


def test_claims_that_are_not_the_plans_are_not_submitted(tmp_path):
    """The claims in the work folder are tied to the plan played by the prepared round's key: a
    file left by another round (another key) is not this round's."""
    nxt, _ = prepared(tmp_path)
    new_session(nxt)
    held = nxt.read_json(cme.ROUND_CLAIMS_FILE)
    nxt.write(cme.ROUND_CLAIMS_FILE, dict(held, key="0" * 64))
    _, out = save(nxt)
    assert "submit" not in out and submission(nxt)[0] is None


def test_a_case_set_aside_keeps_its_claims_and_readings_out(tmp_path):
    """The learner ended the round before the case (#140): the case comes back in a later round,
    so its claims, and the bank claims read again for it, stay sealed."""
    nxt, _ = prepared(tmp_path)
    new_session(nxt)
    r, out = save(nxt, parts=("questions",))
    doc = assert_holds_only(nxt, r, "ALPHA", claims=2, readings=2)
    assert "CASE" not in submission(nxt)[1]
    assert BANK_C not in [x["claim"] for x in doc["readings"]]
    assert out["submit"]["claims"] == 2 and out["submit"]["readings"] == 2


@pytest.mark.parametrize("writes", cme.SEALED_FILES)
def test_a_part_with_claims_and_no_readings_and_one_with_readings_and_no_claims_both_submit(
    tmp_path, writes
):
    """#610: a part is packed for the save if it holds claims **or** readings. One part (`writes`)
    wrote new claims and read no bank claim again (a learner's early rounds); the other wrote
    none and read a bank claim again. Prepared, started and saved, the submission holds both."""
    nxt = Next(tmp_path).setup(config=ON)
    folder = nxt.p("next")
    cited_round(folder)
    checks(folder)
    reads = next(s for s in cme.SEALED_FILES if s != writes)
    ids = {cme.SEALED_FILES[0]: ("qc1", "qc2"), cme.SEALED_FILES[1]: ("cc1",)}
    for name in ("kit_%s.md" % cme.checks_part(reads), reads):  # it cites the bank claim alone
        text = read(folder, name)
        for cid in ids[reads]:
            text = text.replace("[%s]" % cid, "[%s]" % BANK_Q)
        write(folder, name, text)
    item, kind = {cme.SEALED_FILES[0]: (1, "mcq"), cme.SEALED_FILES[1]: (4, "case")}[reads]
    claims = [bank_claim(BANK_Q)]
    plan = {"kind": "claims_plan", "items": [{"item": item, "slot": kind, "claims": claims}]}
    write(folder, "claims_plan.json", json.dumps(plan))
    new = [wid(cid, statement="ALPHA widgets are tuned %s." % cid) for cid in ids[writes]]
    given(folder, *([new, []] if writes == cme.SEALED_FILES[0] else [[], new]))
    confirmed = [{"id": cid, "verdict": "confirmed"} for cid in ids[writes]]
    verdicts(folder, cme.checks_part(writes), confirmed)
    verdicts(folder, cme.checks_part(reads), [{"id": BANK_Q, "verdict": "confirmed"}])
    _, out = nxt.finish()
    assert out["stashed"] is True, out
    own = cme.unpack(nxt.read_json("publish", "data", "prepared.json")["payload"])["claims"]
    assert set(own["parts"]) == set(cme.SEALED_FILES)
    n = len(ids[writes])
    lines = ("claims", "readings")
    assert [len(own["parts"][writes][k]) for k in lines] == [n, 0]
    assert [len(own["parts"][reads][k]) for k in lines] == [0, 1]
    # the bank claim the part cites, by id with its point, for the close (#713, #719)
    assert own["parts"][reads]["held"] == {BANK_Q: bank_claim(BANK_Q)["point"]}
    assert "held" not in own["parts"][writes]
    new_session(nxt)
    r, out = save(nxt)
    doc = assert_holds_only(nxt, r, "ALPHA", claims=n, readings=1)
    assert doc["readings"][0]["claim"] == BANK_Q and doc["readings"][0]["verdict"] == "agree"
    assert out["submit"]["claims"] == n and out["submit"]["readings"] == 1


def both_read(folder):
    """The case's claims checker is given BANK_Q too, which the questions' checker reads."""
    questions, case = cme.SEALED_FILES
    bank = [c for c in cme.checks_to_read(folder, questions) if c["id"] == BANK_Q]
    assert bank and BANK_Q not in [c["id"] for c in cme.checks_to_read(folder, case)]
    cme.checks_inputs(folder, case, claims=cme.checks_to_read(folder, case) + bank)


def test_a_bank_claim_both_parts_read_is_listed_in_both_and_submitted_with_the_second_alone(
    tmp_path,
):
    """#610 (review): both parts' checkers read the same bank claim. Its reading is written once,
    under the part that read it first, and the other part lists it too, so it reaches the
    submission when only that part is answered. (The plan gives a bank claim to the first part
    that holds it, checks_rereads; the case's checker is given it on its own list here.)"""
    questions, case = cme.SEALED_FILES
    nxt = Next(tmp_path).setup(config=ON)
    folder = nxt.p("next")
    cited_round(folder)
    checks(folder)
    plan = {
        "kind": "claims_plan",
        "items": [
            {"item": 1, "slot": "mcq", "claims": [bank_claim(BANK_Q)]},
            {"item": 4, "slot": "case", "claims": [bank_claim(BANK_Q)]},
        ],
    }
    write(folder, "claims_plan.json", json.dumps(plan))
    given(
        folder,
        [wid(i, statement="ALPHA widgets are tuned %s." % i) for i in ("qc1", "qc2")],
        [wid("cc1", statement="ALPHA CASE widgets are retuned after a fall.")],
    )
    both_read(folder)
    for sealed, ids in ((questions, ("qc1", "qc2")), (case, ("cc1",))):
        rows = [{"id": i, "verdict": "confirmed"} for i in ids + (BANK_Q,)]
        verdicts(folder, cme.checks_part(sealed), rows)
    _, out = nxt.finish()
    assert out["stashed"] is True and out["claims_out"]["readings"]["written"] == 1, out
    own = cme.unpack(nxt.read_json("publish", "data", "prepared.json")["payload"])["claims"]
    for sealed in (questions, case):
        assert [x["claim"] for x in own["parts"][sealed]["readings"]] == [BANK_Q], sealed
    new_session(nxt)
    r, out = save(nxt, parts=("case",))
    doc = assert_holds_only(nxt, r, "ALPHA", claims=1, readings=1)
    assert doc["readings"][0]["claim"] == BANK_Q and "CASE" in doc["claims"][0]["statement"]


def test_checks_readings_lists_a_claim_once_in_a_part_that_already_lists_it(tmp_path):
    """The other half of the condition that adds a second part's id: a part whose list already
    holds the claim does not get it twice."""
    questions, case = cme.SEALED_FILES
    nxt = Next(tmp_path).setup(config=ON)
    folder = nxt.p("next")
    cited_round(folder)
    checks(folder)
    plan = {
        "kind": "claims_plan",
        "items": [
            {"item": 1, "slot": "mcq", "claims": [bank_claim(BANK_Q)]},
            {"item": 4, "slot": "case", "claims": [bank_claim(BANK_Q)]},
        ],
    }
    write(folder, "claims_plan.json", json.dumps(plan))
    given(folder, [wid("qc1"), wid("qc2")], [wid("cc1")])
    both_read(folder)
    for sealed in (questions, case):
        verdicts(folder, cme.checks_part(sealed), [{"id": BANK_Q, "verdict": "confirmed"}])
    parts = {case: [BANK_Q]}
    readings, _ = cme.checks_readings(folder, cme.parse_date(DAY), "ab" * 32, parts=parts)
    assert [x["claim"] for x in readings] == [BANK_Q]
    assert parts == {questions: [BANK_Q], case: [BANK_Q]}


@pytest.mark.parametrize("types", [("mcq",), ("focused",), ("mcq", "focused")])
def test_a_focused_item_is_of_the_questions_and_never_opens_the_case(tmp_path, types):
    """A focused question is answered with the MCQs, so it is graded from the questions' file
    (SUBMISSION_PARTS). Were it counted as the case, a round ended before its case would submit
    the case's claims, which stay sealed until the case comes back: whatever the questions'
    items are, the case set aside sends nothing."""
    nxt, _ = prepared(tmp_path, focused=1)
    new_session(nxt)
    r, out = save(nxt, parts=("questions",), types=types)
    assert sorted({it["type"] for it in nxt.read_json("record.json")["items"]}) == sorted(types)
    doc = assert_holds_only(nxt, r, "ALPHA", claims=2, readings=2)
    assert "CASE" not in submission(nxt)[1] and "CASE" not in r.stdout
    assert BANK_C not in [x["claim"] for x in doc["readings"]]
    assert out["submit"]["claims"] == 2 and out["submit"]["readings"] == 2


def test_a_submission_left_by_an_earlier_save_is_removed_when_nothing_is_submitted(tmp_path):
    nxt, _ = prepared(tmp_path)
    new_session(nxt)
    save(nxt)
    assert submission(nxt)[0] is not None
    held = nxt.read_json(cme.ROUND_CLAIMS_FILE)
    nxt.write(cme.ROUND_CLAIMS_FILE, dict(held, key="0" * 64))
    r = nxt.run("--today", PLAYED_DAY, "save", "--work", nxt.path)
    assert "submit" not in json.loads(r.stdout) and submission(nxt)[0] is None


def damage(nxt, how):
    """The round's claims file in the work folder, damaged by `how(parts)` (#612)."""
    held = nxt.read_json(cme.ROUND_CLAIMS_FILE)
    how(held["parts"])
    nxt.write(cme.ROUND_CLAIMS_FILE, held)


def strip_keys(parts):
    questions = parts[cme.SEALED_FILES[0]]
    for c in questions["claims"]:
        c.pop("id")
    questions["claims"].append("x")  # a line that is not an object
    questions["readings"][0].pop("claim")


def not_a_part(parts):
    parts[cme.SEALED_FILES[0]] = ["not", "a", "part"]


@pytest.mark.parametrize(
    "how, readings, counts", [(strip_keys, 2, (0, 3, 1)), (not_a_part, 1, (1, 0, 0))]
)
def test_damaged_lines_are_left_out_and_the_rest_is_submitted(tmp_path, how, readings, counts):
    """#612: only a damaged file holds a claim without its id, a reading without its claim, or a
    part that is not an object. A claim without its id was appended, and the next line raised
    KeyError, failing the save. Such lines are left out; the round's other lines are
    submitted."""
    nxt, _ = prepared(tmp_path)
    new_session(nxt)
    damage(nxt, how)
    r, out = save(nxt)
    doc = assert_holds_only(nxt, r, "ALPHA", claims=1, readings=readings)
    assert all("CASE" in c["statement"] for c in doc["claims"])
    assert out["submit"]["claims"] == 1 and out["submit"]["readings"] == readings
    # the lines left out make a sound: their count, never their ids or text
    said = [w for w in out.get("warnings") or [] if "claims submission" in w]
    assert said == [
        "left out of the claims submission, from a damaged %s: %d part(s) not an object, "
        "%d claim line(s) without an id, %d reading line(s) without a claim"
        % ((cme.ROUND_CLAIMS_FILE,) + counts)
    ]


def test_a_fault_in_the_submission_never_stops_the_save(tmp_path):
    """#612: nothing else waits on the submission (claims_submit.md), so a fault in writing it
    (here its path is taken by a folder) ends as no `submit` and a warning, never as a failed
    save."""
    nxt, _ = prepared(tmp_path)
    new_session(nxt)
    os.mkdir(nxt.p(cme.CLAIMS_SUBMISSION_FILE))
    r, out = save(nxt)
    assert "submit" not in out
    assert any("claims submission" in w for w in out.get("warnings") or []), out.get("warnings")
    for word in MARKERS:
        assert word not in r.stdout


def test_a_submission_that_fails_halfway_is_removed_and_the_save_goes_on(tmp_path):
    """#612: an earlier save left a submission; this save's fails while the file is written (a
    lone surrogate cannot be written as UTF-8, after the file is opened). The partly written
    file is removed: no half document is left for the assistant to post."""
    nxt, _ = prepared(tmp_path)
    new_session(nxt)
    save(nxt)
    assert submission(nxt)[0] is not None
    held = nxt.read_json(cme.ROUND_CLAIMS_FILE)
    held["parts"][cme.SEALED_FILES[1]]["claims"][0]["statement"] += " \ud800"
    with open(nxt.p(cme.ROUND_CLAIMS_FILE), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(held))  # ASCII: the surrogate travels escaped
    r = nxt.run("--today", PLAYED_DAY, "save", "--work", nxt.path, "--at", "2026-11-03T09:40:00Z")
    out = json.loads(r.stdout)
    assert "submit" not in out
    assert not os.path.exists(nxt.p(cme.CLAIMS_SUBMISSION_FILE))
    assert any("UnicodeEncodeError" in w for w in out["warnings"]), out["warnings"]


# ---------------------------------------------------------------- the checksum


VECTOR = {
    "round": "ab" * 8,
    "created": "2026-12-16T08:00:00Z",
    "claims": [
        {
            "id": "rnd-0123456789abcdef",
            "point": "RHEUM-01b#1",
            "statement": "Widgets are tuned once a week — by hand.",
            "tier": 1,
            "source": {"title": "Widget handbook", "body": "Widget society", "year": 2025},
        }
    ],
    "readings": [{"claim": "lib-1-0000000000000001", "verdict": "agree"}],
    "engine": "8.13.0",
}
# the same vector and digest are in the bank's tests (clinical-cme-claims tests/test_tools.py):
# the two implementations are held to one answer without importing each other
VECTOR_SUM = "sha256:669b3f6425e3075d05c9741b3cfab6804a919a4d4fa96183001d0f4c7a00e279"


def test_the_checksum_of_the_shared_vector():
    assert cme.submission_checksum(VECTOR) == VECTOR_SUM


def test_the_checksum_moves_with_one_character_and_not_with_layout():
    base = cme.submission_checksum(VECTOR)
    changed = json.loads(json.dumps(VECTOR))
    changed["claims"][0]["statement"] = changed["claims"][0]["statement"].replace("week", "weak")
    assert cme.submission_checksum(changed) != base
    for field, value in (("round", "ab" * 7 + "ac"), ("created", "2026-12-16T08:00:01Z")):
        assert cme.submission_checksum(dict(VECTOR, **{field: value})) != base
    assert cme.submission_checksum(dict(VECTOR, readings=[])) != base
    # key order, spacing and the checksum field itself are not part of what is summed
    shuffled = json.loads(json.dumps(VECTOR, sort_keys=True, indent=3))
    assert cme.submission_checksum(dict(shuffled, checksum="sha256:" + "0" * 64)) == base
    # a field the page's database dropped for being null or empty reads as null or empty
    none = dict(VECTOR, round=None, readings=[])
    dropped = {k: v for k, v in none.items() if k not in ("round", "readings")}
    assert cme.submission_checksum(dropped) == cme.submission_checksum(none)


def test_the_banks_merge_takes_the_submission_and_refuses_it_with_one_character_changed(
    tmp_path,
):
    """End to end against a checkout of the claims repository (CLINICAL_CME_CLAIMS; skipped
    without one): the document `save` wrote passes the bank's merge, checksum and entry checks,
    and the same document with one character changed is refused whole."""
    root = os.environ.get("CLINICAL_CME_CLAIMS")
    merge = os.path.join(root or "", "tools", "merge_inbox.py")
    if not root or "checksum" not in Path(merge).read_text(encoding="utf-8"):
        pytest.skip("CLINICAL_CME_CLAIMS is not a claims checkout whose merge reads a checksum")
    (tmp_path / "w").mkdir()
    nxt, _ = prepared(tmp_path / "w")
    new_session(nxt)
    save(nxt)
    doc, _ = submission(nxt)
    slipped = json.loads(json.dumps(doc))
    slipped["claims"][0]["statement"] = slipped["claims"][0]["statement"].replace("week", "weak")
    summaries = []
    for n, data in enumerate((doc, slipped)):
        bank = tmp_path / ("bank%d" % n)
        (bank / "claims").mkdir(parents=True)
        dump = tmp_path / ("dump%d.json" % n)
        path = "inbox/u_test/submissions/%s" % nxt.read_json("record.json")["log_id"]
        dump.write_text(json.dumps({"submissions": [{"path": path, "data": data}]}))
        refusals = tmp_path / ("refusals%d.json" % n)
        run = subprocess.run(
            [sys.executable, merge, str(dump), "--root", str(bank), "--no-resolve"]
            + ["--refusals", str(refusals)],
            capture_output=True,
            text=True,
        )
        assert run.returncode == 0, run.stdout + run.stderr
        summaries.append((json.loads(run.stdout), json.loads(refusals.read_text())))
    (took, took_refusals), (refused, why) = summaries
    assert took["claims"] == 3 and took["unchecked"] == 0
    assert not any("checksum" in r["reason"] for r in took_refusals)
    # the three readings are of bank claims this empty bank does not hold: refused one by one
    assert len(took_refusals) == 3 and all("not in the bank" in r["reason"] for r in took_refusals)
    assert refused["claims"] == 0 and refused["written"] == []
    assert len(why) == 1 and "refused whole: checksum" in why[0]["reason"]


# ---------------------------------------------------------------- through `turn`


def with_claims(t, tag="ALPHA", case=False):
    """The store's prepared round, repacked with claims of its own, as a claims-first
    preparation packs them: one of the questions and, with `case`, one of the case. The setting is
    then on, as a claims-first preparation leaves it: with it off nothing is submitted."""
    doc = t.read_json("store", "data", "prepared.json")
    inner = cme.unpack(doc["payload"])
    rnd = "cd" * 8

    def line(key, text):
        new = dict(wid(key, statement=text), standing="checked", round=rnd)
        return json.loads(cme.claim_line(dict(new, id=cme.checks_claim_id(new), checked=DAY)))

    parts = {cme.SEALED_FILES[0]: {"claims": [line("x1", "%s widgets hum." % tag)], "readings": []}}
    if case:
        parts[cme.SEALED_FILES[1]] = {
            "claims": [line("x2", "%s CASE widgets buzz." % tag)],
            "readings": [],
        }
    inner["claims"] = {"v": 1, "parts": parts}
    doc["payload"] = cme.pack(inner)
    t.write(os.path.join("store", "data", "prepared.json"), doc)
    st = t.read_json("store", "data", "state.json")
    st["config"]["claims_first"] = True
    t.write(os.path.join("store", "data", "state.json"), st)


def test_turn_names_the_submission_at_the_save_and_never_before(tmp_path):
    t = Turns(tmp_path).setup(config={"claims_inbox": INBOX})
    prepared_store(t)
    with_claims(t)
    outs = {"start": t.begin("--at", at("08:00"))}
    assert outs["start"]["next"]["keep"]["prepared"]["used"] is True
    first = "\n\n".join(
        [s["line"] for s in outs["start"]["next"]["say"]] + [outs["start"]["next"]["present"]]
    )
    outs["sent_first"] = t.turn("--sent", "--at", at("08:02"), input=first)
    outs["answer"] = t.turn("--label", "answer", "--at", at("08:10"), input=TURN_ANSWERS)
    outs["unmarked"] = t.turn()
    t.write("round.json", fill(t.read_json("round.json")))
    outs["draft"] = t.turn()
    outs["sent_feedback"] = t.turn("--sent", "--at", at("08:14"), input=TURN_FEEDBACK)
    for name, out in outs.items():
        text = json.dumps(out)
        for word in ("submit", cme.ROUND_CLAIMS_FILE, cme.CLAIMS_SUBMISSION_FILE, "ALPHA"):
            assert word not in text, (name, word)
    assert not os.path.exists(t.p(cme.CLAIMS_SUBMISSION_FILE))
    saved = t.turn("--at", at("08:15"), "--deck", "{}")
    nxt = saved["next"]
    assert nxt["submit"]["inbox"] == INBOX and nxt["submit"]["claims"] == 1
    assert "submit" not in nxt["result"] and "ALPHA" not in json.dumps(saved)
    assert "claims_submit.md" in [os.path.basename(x["file"]) for x in nxt["read"]]
    assert nxt["submit"]["file"] == t.p(cme.CLAIMS_SUBMISSION_FILE)
    doc, text = submission(t)
    assert "ALPHA" in text and doc["checksum"] == nxt["submit"]["checksum"]


@pytest.mark.parametrize(
    "shape,stop,case_sent",
    [
        ("questions_unfolding", "case", False),  # ended at Stage 1 of the case
        ("case_first", "stage2", False),  # the case first, ended at its Stage 2
        ("questions_unfolding", None, True),  # played whole: the case's claims go too
    ],
)
def test_a_round_with_a_focused_item_ended_before_its_case_submits_no_claim_of_the_case(
    tmp_path, shape, stop, case_sent
):
    """Through `turn`, a prepared round of an MCQ, a focused question and a case that carries
    claims of both parts. Ended before the case is answered, its record holds the MCQ and the
    focused item, and the submission the questions' claims alone: the focused item is of the
    questions (were it mapped to the case, the case's claims would go out while the case is
    still to come). Nothing before the save names a submission or shows a claim."""
    t = case_learner(tmp_path, shape)
    prepared_case(t)
    st = t.read_json("store", "data", "state.json")
    st["config"]["claims_inbox"] = INBOX
    t.write(os.path.join("store", "data", "state.json"), st)
    with_claims(t, case=True)
    out = t.begin()
    assert out["next"]["keep"]["prepared"]["used"] is True
    stopped = False
    for _ in range(60):
        if "submit" in out["next"]:
            break
        text = json.dumps(out)
        for word in ("submit", cme.ROUND_CLAIMS_FILE, cme.CLAIMS_SUBMISSION_FILE, "ALPHA"):
            assert word not in text, (out["phase"], word)
        assert not os.path.exists(t.p(cme.CLAIMS_SUBMISSION_FILE)), out["phase"]
        if out["phase"] == stop and not stopped:
            stopped, out = True, t.turn("--label", "end-round", input=STOP)
        else:
            out = advance(t, out, {})
    else:
        raise AssertionError("the round was never saved")
    assert stopped is (stop is not None)
    types = sorted(it["type"] for it in t.read_json("record.json")["items"])
    assert types == (["case", "focused", "mcq"] if case_sent else ["focused", "mcq"])
    doc, text = submission(t)
    assert "ALPHA widgets hum." in text
    assert ("CASE" in text) is case_sent
    assert out["next"]["submit"]["claims"] == len(doc["claims"]) == (2 if case_sent else 1)
    assert doc["checksum"] == cme.submission_checksum(doc)
    for _, later in finish(t, out):  # to the close: counts and ids only, never a line
        assert "ALPHA" not in json.dumps(later)


def test_the_references_say_who_posts_the_submission_and_when():
    """#556: the step's instructions name the actor and the moment, and no file of the next
    round's folder."""
    refs = os.path.join(os.path.dirname(cme.__file__), "..", "references")
    with open(os.path.join(refs, "claims_submit.md"), encoding="utf-8") as fh:
        text = " ".join(fh.read().split())
    for phrase in ("after the publish of the save", "checksum", "exactly as it is", "db_write"):
        assert phrase in text, phrase
    with open(os.path.join(refs, "preparing.md"), encoding="utf-8") as fh:
        preparing = fh.read()
    assert "**`submit`**" not in preparing and "db_write" not in preparing


def test_the_reference_posts_by_path_where_it_can_and_falls_back_to_db_write():
    """#588: the owner's own page takes the submission by its file's path (`db_write_files`),
    the bytes not through the model; any refusal, or no such tool, falls back to `db_write`;
    the `last` merge goes first so the nightly job finds the submitter."""
    refs = os.path.join(os.path.dirname(cme.__file__), "..", "references")
    with open(os.path.join(refs, "claims_submit.md"), encoding="utf-8") as fh:
        text = " ".join(fh.read().split())
    for phrase in ("`db_write_files`", "`submit.file`", "submit.created", "falls back"):
        assert phrase in text, phrase
    assert text.index('{"last"') < text.index("`db_write_files`")
    # the submission never goes under an inbox/<id> the refused merge did not create
    assert "Only once step 3 has succeeded (a refusal of it ends the post)" in text


# ---------------------------------------------------------------- the setting


@pytest.mark.parametrize("value", ["not a slug", "http://claude.ai/x", 3, True])
def test_settings_refuses_an_inbox_that_is_not_a_slug_or_link(value):
    with pytest.raises(cme.CmeError):
        cme.check_setting_changes({"claims_inbox": value})


@pytest.mark.parametrize(
    "value", [INBOX, "https://claude.ai/artifact/QMyu6uru3EurfeL3FnUYBN", None]
)
def test_settings_takes_a_slug_a_link_or_null(value):
    cme.check_setting_changes({"claims_inbox": value})


def test_the_helpers_of_this_file_write_what_they_say(tmp_path):
    """The markers are where the tests look for them: in the stored claims of each round."""
    nxt, _ = prepared(tmp_path, tag="BRAVO")
    sid = nxt.read_ledger()["next_id"]
    with open(nxt.pub("data", "claims", "%s.jsonl" % sid), encoding="utf-8") as fh:
        assert fh.read().count("BRAVO") == 3
    with open(nxt.pub("data", "claims", "%s.readings.jsonl" % sid), encoding="utf-8") as fh:
        text = fh.read()
    assert text.count("BRAVO") == 1 and text.count("\n") == 3
    assert jsonl([{"a": 1}]) == '{"a": 1}\n'
