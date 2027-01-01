# SPDX-License-Identifier: MIT
"""Issue #906: a reading counts only for the words it was made on. It says which by the digest of the
claim as it was read (`digest`, or the whole-library run's mark); one without tells by its day. Every
place that counts readings asks claim_reading_counts. And the two forms of a locator: a publisher's
correction named, and a value that departs from print on purpose. Widgets only."""

import json
import os
import shutil
import subprocess
import sys

import pytest

from examples import cme
from test_claims_format import claim
from test_claims_readings import CLINICIANS, R1, R2, R3, act, bank_of, reading, rec, sign
from test_own_bank import REPO, SCRIPT, GitHub, out_doc

CHANGED = "2026-12-14"
OLD = dict(claim("c1"), statement="A widget has 3 teeth.", origin="library")
OLD.pop("anchor", None)


def reworded(before, at=CHANGED, **fields):
    was = dict({"at": at}, **{k: before[k] for k in cme.CLAIM_EDITABLE if k in before})
    return dict(before, history=list(before.get("history") or []) + [was], **fields)


NEW = reworded(OLD, statement="A widget has 4 teeth.")


def of(c, rnd=R1, verdict="agree", key="digest", **fields):
    return reading(c["id"], rnd, verdict, **dict({key: cme.claim_exact(c)}, **fields))


def counted(c, *readings):
    (record,) = cme.bank_from_files([c], readings)["claims"]
    assert len(record["readings"]) == len(readings)  # none is thrown away
    return record["corroborated_by"]


# ---- which readings are of the words the claim has now


@pytest.mark.parametrize("day", ["2026-12-01", CHANGED, "2026-12-15"])
def test_a_claim_never_changed_counts_every_reading_it_has(day):
    assert cme.claim_reading_counts(OLD, reading(date=day))
    assert cme.claim_reading_counts(OLD, of(OLD, date=day))


def test_without_a_digest_only_a_later_day_than_the_change_counts():
    got = [
        cme.claim_reading_counts(NEW, reading(date=d))
        for d in ("2026-12-13", CHANGED, "2026-12-15")
    ]
    assert got == [False, False, True]
    timed = reworded(OLD, at="2026-12-14T09:00:00Z", statement="A widget has 4 teeth.")
    assert not cme.claim_reading_counts(timed, reading(date=CHANGED))
    twice = reworded(NEW, at="2026-12-20", statement="A widget has 5 teeth.")
    assert not cme.claim_reading_counts(twice, reading(date="2026-12-15"))


@pytest.mark.parametrize("key", ["digest", "exact"])
@pytest.mark.parametrize("day", [CHANGED, "2026-12-30"])
def test_a_digest_tells_whatever_the_day(key, day):
    assert cme.claim_reading_counts(NEW, of(NEW, key=key, date=day))
    assert not cme.claim_reading_counts(NEW, of(OLD, key=key, date=day))


@pytest.mark.parametrize(
    "field", [{"locator": "p. 9"}, {"kind": "epidemiology"}, {"url": "https://example.org/b"}]
)
def test_the_words_are_all_that_a_signature_is_of(field):
    assert not cme.claim_reading_counts(dict(OLD, **field), of(OLD))


def test_words_that_were_taken_out_and_brought_back_are_read_anew():
    back = reworded(NEW, at="2026-12-20", statement=OLD["statement"])
    assert cme.claim_exact(back) == cme.claim_exact(OLD)
    assert not cme.claim_reading_counts(back, of(OLD, date="2026-12-10"))
    assert not cme.claim_reading_counts(back, of(back, date="2026-12-20"))
    assert cme.claim_reading_counts(back, of(back, date="2026-12-21"))


def test_a_damaged_history_stops_nothing():
    for bad in ({}, 5, "2026-12-14", [3, None]):
        assert cme.claim_reading_counts(dict(OLD, history=bad), reading())


# ---- the bank as read from its files


def test_the_issues_own_case_three_agree_and_one_is_of_the_new_words():
    old = [of(OLD, r, key="exact", date=CHANGED) for r in (R1, R2)]
    assert counted(NEW, *old, of(NEW, R3, date=CHANGED)) == [R3]
    assert counted(OLD, *old) == [R1, R2]


def test_how_often_a_claim_is_read_again_follows_the_readings_that_count():
    old = [of(OLD, r) for r in (R1, R2)]
    (was,) = cme.bank_from_files([dict(OLD, standing="corroborated")], old)["claims"]
    (now,) = cme.bank_from_files([dict(NEW, standing="corroborated")], old)["claims"]
    assert (cme.claim_reread_rate(was), cme.claim_reread_rate(now)) == (0.025, 0.10)
    assert cme.claims_last_read(was) == "2026-12-14"
    assert cme.claims_last_read(now) == now["checked"]


def test_readings_of_other_words_demote_no_signed_claim():
    signed = dict(NEW, standing="signed", signed="2026-12-15")
    late = [dict(verdict="disagree", date="2026-12-16", rnd=r) for r in (R1, R2, R3)]
    (now,) = cme.bank_from_files([signed], [of(NEW, **x) for x in late])["claims"]
    (was,) = cme.bank_from_files([signed], [of(OLD, **x) for x in late])["claims"]
    assert cme.claim_demote_due(now) and not cme.claim_demote_due(was)


# ---- a reading that comes in


def file(bank, r):
    return act(bank, {"type": "read", "reading": r})


def test_an_agreeing_reading_of_other_words_is_kept_and_corroborates_nothing():
    for r in (of(OLD), reading(date=CHANGED)):
        bank = file(bank_of(NEW), r)
        assert bank["changed"] == ["c1"] and "not counted" in bank["log"][0]["text"]
        assert rec(bank)["standing"] == "checked" and rec(bank)["corroborated_by"] == []
        assert cme.claim_uses(bank, "c1", R1) == cme.claim_uses(bank, "c1")  # nor for its own round
        assert file(bank, of(NEW))["changed"] == []  # a round reads a claim once
    bank = file(bank_of(NEW), of(NEW, date=CHANGED))
    assert rec(bank)["standing"] == "corroborated" and rec(bank)["corroborated_by"] == [R1]


def test_a_disagreeing_reading_of_other_words_still_holds_the_claim_back():
    """The change may have left what the reader found (#700): it is looked at before it is used."""
    bank = file(bank_of(dict(NEW, standing="corroborated")), of(OLD, verdict="disagree"))
    assert rec(bank)["standing"] == "contested"


def test_a_same_fact_judged_on_other_words_is_not_kept():
    other = dict(claim("c2"), statement="A widget has 4 teeth.")
    said = dict(of(OLD, date="2026-12-15"), same_as="c2@%s" % other["point"])
    bank = file(bank_of(NEW, other), said)
    assert "same_fact" not in rec(bank) and "same_fact" not in rec(bank, "c2")
    bank = file(bank_of(NEW, other), dict(said, digest=cme.claim_exact(NEW)))
    assert rec(bank)["same_fact"][0]["claim"] == "c2"


def edit(fields, at="2026-12-15T09:30:00Z", **more):
    return dict({"type": "edit", "who": "elias", "id": "c1", "fields": fields, "at": at}, **more)


@pytest.mark.parametrize(
    "verdict, standing", [("agree", "corroborated"), ("disagree", "contested")]
)
def test_a_round_that_read_the_physicians_edit_before_the_bank_had_it_counts_once_it_is_there(
    verdict, standing
):
    words = {"statement": "A widget has 4 teeth."}
    seen = dict(OLD, **words)
    start = bank_of(dict(OLD, standing="signed", signed="2026-12-01"))
    bank = act(start, {"type": "read", "reading": of(seen, R1, verdict, date="2026-12-16")})
    assert rec(bank)["corroborated_by"] == []
    bank = act(bank, edit(words))
    assert rec(bank)["standing"] == standing
    filed = {k: v for k, v in rec(bank).items() if k not in cme.CLAIM_PRIVATE}
    again = cme.bank_from_files([filed], [of(seen, R1, verdict, date="2026-12-16")])
    assert rec(again)["corroborated_by"] == rec(bank)["corroborated_by"]


def test_an_edit_ends_every_other_reading_and_one_signed_at_once_stays_signed():
    bank = act(bank_of(OLD), {"type": "read", "reading": of(OLD)}, edit({"locator": "Table 3"}))
    assert rec(bank)["standing"] == "checked" and rec(bank)["corroborated_by"] == []
    bank = act(
        bank_of(OLD),
        {"type": "read", "reading": of(dict(OLD, locator="Table 3"), verdict="disagree")},
        edit({"locator": "Table 3"}, sign=True),
    )
    assert rec(bank)["standing"] == "signed"
    assert act(bank_of(OLD), sign())["changed"] and CLINICIANS


def test_a_reading_without_a_digest_that_came_before_the_edit_is_not_of_it_whatever_its_day():
    bank = act(
        bank_of(OLD),
        {"type": "read", "reading": reading(date="2026-12-20")},
        edit({"statement": "A widget has 4 teeth."}),
    )
    assert rec(bank)["standing"] == "checked" and rec(bank)["corroborated_by"] == []


def test_a_contested_claim_is_not_offered_for_its_own_rounds_agreement_with_other_words():
    doubted = dict(NEW, standing="contested")
    for said, offered in ((NEW, True), (OLD, False)):
        (c,) = cme.bank_from_files([doubted], [of(said)])["claims"]
        assert cme.claim_offered(c, R1, {}) is offered
    (c,) = cme.bank_from_files([NEW], [of(OLD)])["claims"]
    assert cme.claim_offered(c, R1, {})  # a checked one is, as any other
    (c,) = cme.bank_from_files([NEW], [of(OLD, verdict="disagree")])["claims"]
    assert not cme.claim_offered(c, R1, {})


# ---- a reading's form


def test_the_digest_is_a_field_of_a_reading_from_anywhere_and_never_free_text():
    good = of(OLD)
    assert cme.claim_reading_problems(good) == []
    assert cme.claim_reading_problems(of(OLD, verdict="disagree")) == []
    assert json.loads(cme.claim_reading_line(good)) == good
    for bad in ("", "a" * 31, "A" * 32, "a" * 32 + "\n", 5, None):
        found = cme.claim_reading_problems(dict(good, digest=bad))
        assert any("digest: 32 hex digits" in p for p in found), bad


def test_an_engine_from_before_the_digest_reads_the_line_as_it_did():
    """claim_reading_known of such an engine: the fields it knew, and an ordinary reading is left."""
    old = {k: v for k, v in of(OLD).items() if k != "digest"}
    assert old == reading() and cme.claim_reading_problems(old, claim=OLD) == []


# ---- a round's document, the bundle and the plan


def files_of(c, *readings):
    return {
        cme.bank_path(c["point"]): cme.claim_line(c) + "\n",
        cme.bank_readings_path(c["point"]): "".join(json.dumps(r) + "\n" for r in readings),
    }


def carried(*readings, **more):
    """A round's document with these readings: what each was made on beside the lines, never in one."""
    words = {r["claim"]: r["digest"] for r in readings if "digest" in r}
    lines = [{k: v for k, v in r.items() if k != "digest"} for r in readings]
    return out_doc(readings=lines, **dict({"read_words": words} if words else {}, **more))


def test_a_rounds_document_counts_as_the_bank_does():
    for r, standing in ((of(OLD), "checked"), (of(NEW), "corroborated")):
        files = files_of(NEW)
        texts, counts = cme.bank_merge(files, carried(r))
        assert counts["readings"] == 1 and counts["refused"] == 0
        assert json.loads(texts[cme.bank_readings_path("RHEUM-01b")]) == r  # together in the bank
        after = json.loads({**files, **texts}[cme.bank_path("RHEUM-01b")])
        assert after["standing"] == standing


def test_a_document_is_merged_beside_a_reading_with_a_field_of_a_newer_version():
    newer = dict(reading("c1", R1), widget="blue")
    texts, counts = cme.bank_merge(files_of(OLD, newer), carried(of(OLD, R2)))
    lines = texts[cme.bank_readings_path("RHEUM-01b")].splitlines()
    assert counts["readings"] == 1 and json.loads(lines[0]) == newer  # its line as it was
    again = carried(of(OLD, R1))
    assert cme.bank_merge(files_of(OLD, newer), again)[1]["passed_over"] == 1
    broken = files_of(OLD, dict(reading(), round="anna"))
    with pytest.raises(cme.BankFileRefused):
        cme.bank_merge(broken, carried(of(OLD, R2)))


def test_the_words_are_under_the_documents_sum_and_in_form():
    doc = carried(of(OLD))
    assert cme.bank_out_problem(doc) is None and doc["read_words"] == {"c1": cme.claim_exact(OLD)}
    other = dict(doc, read_words={"c1": cme.claim_exact(NEW)})
    assert "changed since it was written" in cme.bank_out_problem(other)
    assert "changed since" in cme.bank_out_problem(
        {k: v for k, v in doc.items() if k != "read_words"}
    )
    for bad in ([], {"c1": "x"}, {"c1": None}, "a" * 32):
        worse = out_doc(readings=[reading()], read_words=bad)
        assert cme.bank_out_problem(worse) == "not in form"
    plain = out_doc(readings=[reading()])  # one of an engine from before them sums as it did
    assert "read_words" not in plain and cme.bank_out_problem(plain) is None


@pytest.mark.parametrize("words", [None, [], {}, {"c1": None}, {"c1": "x"}, {"c1": {}}])
def test_a_round_prepared_before_the_words_were_kept_is_saved_with_its_readings_as_they_are(
    tmp_path, words
):
    part = {"claims": [], "readings": [reading(verdict="disagree")]}
    if words is not None:
        part["held_words"] = words
    held = {"v": 1, "key": "k", "parts": {cme.SEALED_FILES[0]: part}}
    (tmp_path / cme.ROUND_CLAIMS_FILE).write_text(json.dumps(held))
    (tmp_path / cme.PLAN_FILE).write_text(json.dumps({"prepared": {"used": True, "claims": "k"}}))
    st = {"config": {"claims_first": True, "claims_bank": "page"}}
    rnd = {"items": [{"type": "mcq"}]}
    doc = cme.round_submission(str(tmp_path), st, rnd, "2026-11-03T08:15:00Z")
    assert doc["readings"] == part["readings"] and "read_words" not in doc
    assert cme.bank_out_problem(cme.bank_leave({}, doc)[1]) is None


# An engine from before #906, as far as it meets what a newer one wrote: this one's files with the three
# places put back that decide it (the document's fields, a reading's, and a readings file read whole).
# Run against main's own copy of the day too, by hand (the pull request says so).
BEFORE = {
    "bank_merge.py": [
        (
            "BANK_OUT_IF_HELD = (BANK_OUT_SIGNATURES, BANK_OUT_WORDS, BANK_OUT_LINKS)",
            "BANK_OUT_IF_HELD = (BANK_OUT_SIGNATURES,)",
        ),
        ("bank_text_known(read_text, claim_reading_known), point", "read_text, point"),
    ],
    "claims_format.py": [
        (
            'CLAIM_READING_OPTIONAL = ("says", "same_as", CLAIM_READING_DIGEST)',
            'CLAIM_READING_OPTIONAL = ("says", "same_as")',
        ),
    ],
}


@pytest.fixture
def two_versions(tmp_path):
    """`add(who, doc)`: what bank_repo.py `add` of the "old" or the "new" engine prints for the work
    folder with this document in it, and the ids it calls done; and the repository."""
    hub, work = GitHub(tmp_path), tmp_path / "w"
    (work / "claims_bank" / "out").mkdir(parents=True)
    old = tmp_path / "old"
    shutil.copytree(os.path.dirname(SCRIPT), str(old), ignore=shutil.ignore_patterns("__pycache__"))
    for name, changes in BEFORE.items():
        path = old / "cme_engine" / name
        text = path.read_text(encoding="utf-8")
        for now, then in changes:
            assert text.count(now) == 1, now
            text = text.replace(now, then)
        path.write_text(text, encoding="utf-8")

    def add(who, doc):
        (work / "claims_bank" / "out" / "d.json").write_text(json.dumps(doc))
        script = {"old": str(old / "bank_repo.py"), "new": SCRIPT}[who]
        done = subprocess.run(
            [sys.executable, script, "add", "--repo", REPO, "--work", str(work)],
            env=hub.env,
            capture_output=True,
            text=True,
        )
        assert "Traceback" not in done.stderr, done.stderr
        sent = json.loads((work / "claims_bank" / "sent.json").read_text())
        return json.loads(done.stdout), list(sent["done"])

    return hub, add


def test_an_older_install_leaves_a_disagreeing_reading_waiting_and_never_calls_it_done(
    two_versions,
):
    """The review of #949: with the digest in the line, an install one version behind left the line out,
    called the document done, and the claim stayed corroborated for good."""
    hub, add = two_versions
    file, readings = cme.bank_path("RHEUM-01b"), cme.bank_readings_path("RHEUM-01b")
    c = dict(OLD, standing="corroborated")
    hub.push({file: cme.claim_line(c) + "\n"})
    r = of(c, "0123456789abcdef", "disagree")
    inside = out_doc(readings=[r])  # what the stand-in is held to: it does lose such a line
    said, done = add("old", inside)
    assert (said["ok"], said["merged"], said["refused"], done) == (True, 1, 1, [inside["id"]])
    os.remove(str(hub.root / "w" / "claims_bank" / "sent.json"))

    doc = carried(r)
    said, done = add("old", doc)
    assert (said["ok"], said["merged"], said["left"], done) == (False, 0, 1, [])
    assert hub.rows(file)[0]["standing"] == "corroborated" and hub.rows(readings) == []
    said, done = add("new", doc)  # the plugin is updated: it was there all the time
    assert (said["ok"], said["merged"], said["readings"], done) == (True, 1, 1, [doc["id"]])
    assert hub.rows(file)[0]["standing"] == "contested" and hub.rows(readings) == [r]


def test_an_older_install_waits_too_where_the_banks_file_holds_a_digest(two_versions):
    hub, add = two_versions
    readings = cme.bank_readings_path("RHEUM-01b")
    c = dict(OLD, standing="corroborated")
    held = of(c, R2)
    hub.push(
        {cme.bank_path("RHEUM-01b"): cme.claim_line(c) + "\n", readings: json.dumps(held) + "\n"}
    )
    plain = reading(rnd="0123456789abcdef", verdict="disagree")  # as an older engine saves it
    doc = out_doc(readings=[plain])
    said, done = add("old", doc)
    assert (said["ok"], said["left"], done) == (False, 1, []) and hub.rows(readings) == [held]
    said, done = add("new", doc)
    assert said["ok"] and hub.rows(readings) == [held, plain]
    assert hub.rows(cme.bank_path("RHEUM-01b"))[0]["standing"] == "contested"


def test_the_bundle_leaves_out_with_the_history_the_agreement_it_would_hide(tmp_path):
    late = reading(rnd="c" * 16, date="2026-12-15")
    against = reading(rnd="d" * 16, verdict="disagree", date="2026-12-01")
    rows = [of(OLD, R1, key="exact"), reading(rnd=R2), of(NEW, R3), late, against]
    path = str(tmp_path / "b" / "claims.jsonl.gz")
    header = cme.write_claims_bundle(path, files_of(NEW, *rows), "page")
    _, claims, kept = cme.read_claims_bundle(path)
    assert "history" not in claims[0] and kept == [rows[2], late, against]
    assert header["readings"] == 3 and "left_out" not in header


# ---- a locator that names a correction, or a value that departs from print


GOOD = {
    "p. 2, with the publisher's correction, Widget J 2015;60:1448": {
        "place": "p. 2",
        "notice": "Widget J 2015;60:1448",
    },
    "Table 2, footnote a, with the publisher's correction, pmid:12345": {
        "place": "Table 2, footnote a",
        "notice": "pmid:12345",
    },
    "p. 2, with the publisher's correction, doi:10.1000/widget.55": {
        "place": "p. 2",
        "notice": "doi:10.1000/widget.55",
    },
    "p. 9, departs from print: prints 3 mL, taken as 30 mL": {
        "place": "p. 9",
        "prints": "3 mL",
        "taken": "30 mL",
    },
}
UNFINISHED = [
    "p. 2, with the publisher's correction",
    "p. 2, with the publisher's correction, of December 2015",
    "p. 2, with the publisher's correction, pmid:",
    "with the publisher's correction, pmid:12345",
    "p. 9, departs from print",
    "p. 9, departs from print: 30 mL",
    "p. 9, departs from print: prints 3 mL",
]


@pytest.mark.parametrize("locator", list(GOOD))
def test_the_two_forms_are_read_and_pass_every_check(locator):
    assert cme.claim_locator_parts(locator) == GOOD[locator]
    assert cme.claim_locator_problems(locator) == []
    c = claim("c1", locator=locator)
    assert cme.claim_problems(c) == [] and cme.claim_problems(c, submission=True) == []


@pytest.mark.parametrize("locator", UNFINISHED)
def test_an_unfinished_form_enters_no_bank_and_stops_no_round_that_reads_one(locator):
    assert cme.claim_locator_parts(locator) is None and cme.claim_locator_problems(locator)
    c = claim("c1", locator=locator)
    assert [p for p in cme.claim_problems(c, submission=True) if p.startswith("locator:")]
    assert cme.claim_problems(c) == []  # a file with one is still read, all of it
    bank = act(bank_of(OLD), edit({"locator": locator}))
    assert bank["changed"] == [] and "locator:" in bank["log"][0]["text"]


@pytest.mark.parametrize(
    "said",
    [
        "Give widgetol 30 mg once daily in adults with asthma. The label prints 3 mg, taken as a slip.",
        "In adults with asthma, widgetol 30 mg once daily (the correction of 2015; printed as 3 mg).",
    ],
)
def test_a_dose_that_departs_from_print_is_keyed_or_carded_only_when_signed(said):
    """The figure form (#840) refuses a statement with both figures, whether a reader gives the one
    that is meant or both; so no two forms are ever kept of it."""
    c = claim("c1", kind="dose", statement=said, locator=list(GOOD)[-1], standing="corroborated")
    meant = {"n": "30", "unit": "mg", "often": "once daily"}
    for figures in ([meant], [meant, {"n": "3", "unit": "mg"}]):
        form = {"figures": figures, "who": "adults with asthma"}
        assert cme.reading_problem(c, form, form) == "form"
    bank = cme.bank_from_files([c], [of(c), of(c, R2)])
    assert cme.waits_to_be_signed({"config": {"claims_first": True}}, bank["claims"][0])
    may = cme.claim_uses(bank, "c1", None, True)
    assert may["teach"] and not may["key"] and not may["card"]


def test_a_place_alone_is_no_form():
    for place in ("p. 2", "p. 1, with the correction on p. 55", "Table 3", None, 5):
        assert cme.claim_locator_parts(place) is None and cme.claim_locator_problems(place) == []
