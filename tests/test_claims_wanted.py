# SPDX-License-Identifier: MIT
"""Issue #805 (spec #793, decision 10): what a round looks for in the claims bank and does not find
becomes a list of subjects worth an article. The real commands run on a made-up round and bank; the
subjects are labels of the shipped list, since only those are kept."""

import json
import os

import pytest

from test_claims_checks import checks, cited_round, read
from test_claims_plan import claims, learner
from test_claims_search import OWN, bundle, in_a_repository, say, search
from test_claims_submit import new_session, save
from test_claims_used import session
from test_finish_prepare import Next

FAR = "RENAL-01a"


def ledger(w):
    """The ledger as the job left it, whether published or not."""
    path = w.p("publish", "data", "state.json")
    return w.read_json("publish", "data", "state.json") if os.path.isfile(path) else w.read_ledger()


def wanted(w, *extra, ok=True):
    with in_a_repository(w):
        return json.loads(w.run("claims-wanted", "--work", w.path, *extra, ok=ok).stdout)


def listed(out):
    return [(x["subject"], x["rounds"]) for x in out["subjects"]]


def counted(w):
    return {k: v["n"] for k, v in ledger(w).get("claims_wanted", {}).get("subjects", {}).items()}


@pytest.fixture
def rnd(tmp_path):
    """A prepared round whose case and first question each looked for something in vain."""
    nxt = Next(tmp_path).setup(config={"claims_first": True})
    claims(nxt)
    claims(nxt, "--fetched")
    bundle(nxt, [say("a1", "Potassium is counted at dawn.", point=FAR)])
    slots = [i["slot"] for i in nxt.read_json("next", "plan.json")["items"]]
    case = slots.index("case") + 1
    other = next(n for n, s in enumerate(slots, 1) if s != "case")
    # in capitals and with other words, as an author may write it
    search(nxt, "Apixaban for Ann Smith", "potassium", "xyzzy", item=case)
    search(nxt, "magnesium", item=other)
    cited_round(nxt.p("next"))
    checks(nxt.p("next"))
    assert nxt.finish()[1]["stashed"] is True
    return nxt


def start(nxt):
    new_session(nxt)
    bundle(nxt, [say("a1", "Potassium is counted at dawn.", point=FAR)])


def test_the_searches_in_vain_are_counted_by_subject_at_the_save_and_not_before(rnd):
    start(rnd)
    assert "claims_wanted" not in rnd.read_ledger()
    search(rnd, "warfarin", "potassium")  # the examiner's, while grading
    assert "claims_wanted" not in ledger(rnd)
    _, out = save(rnd)
    assert counted(rnd) == {"apixaban": 1, "magnesium": 1, "warfarin": 1}
    assert session(rnd, out)["claims_used"]["side_searches"]
    kept = json.dumps(ledger(rnd)["claims_wanted"])
    assert "Ann" not in kept and "smith" not in kept.lower() and "xyzzy" not in kept


def test_a_save_run_again_and_the_close_count_nothing_twice(rnd):
    start(rnd)
    search(rnd, "warfarin")
    save(rnd)
    save(rnd)
    search(rnd, "warfarin", "digoxin")  # for a dispute, after the save
    rnd.write("B.md", "## Reflection\n\nSolid.\n")
    argv = ["--today", "2026-11-03", "close", "--work", rnd.path, "--reflection"]
    rnd.run(*argv, '{"comfort": 4}', "--at", "2026-11-03T08:40:00Z")
    assert counted(rnd) == {"apixaban": 1, "magnesium": 1, "warfarin": 1, "digoxin": 1}


def test_a_case_set_aside_keeps_its_subjects_sealed(rnd):
    start(rnd)
    r, out = save(rnd, parts=("questions",))
    assert counted(rnd) == {"magnesium": 1}
    published = "".join(read(*os.path.split(f["path"])) for f in out["files"])
    assert "apixaban" not in (r.stdout + published).lower()


# ---------------------------------------------------------------- the list


def with_counts(tmp_path, dismissed=(), **counts):
    w = learner(tmp_path)
    path = w.p("store", "data", "state.json")
    st = w.read_ledger()
    st["claims_wanted"] = {
        "subjects": {k: {"n": n, "last": "S0001"} for k, n in counts.items()},
        "dismissed": list(dismissed),
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    w.open()
    return w


SEVEN = dict(potassium=9, apixaban=7, warfarin=6, magnesium=6, digoxin=4, calcium=3, sodium=1)


def test_the_five_most_frequent_still_empty_are_named(tmp_path):
    w = with_counts(tmp_path, **SEVEN)
    bundle(w, [say("a1", "Potassium is counted at dawn.", point=FAR)])
    out = wanted(w)
    assert listed(out) == [
        ("apixaban", 7),
        ("magnesium", 6),
        ("warfarin", 6),
        ("digoxin", 4),
        ("calcium", 3),
    ]
    assert out["asked"] is True and out["answered"] == 1


def test_a_subject_leaves_the_list_once_the_bank_has_a_claim_on_it(tmp_path):
    w = with_counts(tmp_path, apixaban=2)
    bundle(w, [say("a1", "Potassium is counted at dawn.", point=FAR)])
    assert listed(wanted(w)) == [("apixaban", 2)]
    bundle(w, [say("a2", "Apixaban is kept in a blue tin.", point=FAR)])
    out = wanted(w)
    assert listed(out) == [] and out["answered"] == 1


def test_without_the_bank_the_list_says_so_and_how_to_bring_it(tmp_path):
    w = with_counts(tmp_path, apixaban=2)
    out = wanted(w)
    assert out["asked"] is False and listed(out) == [("apixaban", 2)]
    assert OWN in out["run"] and "could not be asked" in out["say"]


def test_with_nothing_looked_for_in_vain_the_list_is_empty(tmp_path):
    assert wanted(learner(tmp_path)) == {"ok": True, "subjects": []}


def test_a_dismissed_subject_does_not_return(rnd):
    start(rnd)
    save(rnd)
    said = wanted(rnd, "--dismiss", "Apixaban")
    assert said["dismissed"] == ["apixaban"] and said["files"]
    assert listed(wanted(rnd)) == [("magnesium", 1)]
    search(rnd, "apixaban")  # looked for again, in vain, and the round saved again
    save(rnd)
    assert "apixaban" not in counted(rnd) and wanted(rnd)["dismissed"] == ["apixaban"]


def test_what_is_not_on_the_list_is_not_dismissed(tmp_path):
    w = with_counts(tmp_path, apixaban=2)
    assert "not on the list" in wanted(w, "--dismiss", "sodium", ok=False)["error"]


@pytest.mark.parametrize("held", [{"subjects": 3}, {"subjects": {"apixaban": {"n": "x"}}}, {}])
def test_a_damaged_record_stops_neither_the_list_nor_a_save(rnd, held):
    start(rnd)
    path = rnd.p("store", "data", "state.json")
    st = rnd.read_ledger()
    st["claims_wanted"] = held
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    assert wanted(rnd)["subjects"] == []
    save(rnd)
    assert counted(rnd)["apixaban"] == 1
