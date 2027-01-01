# SPDX-License-Identifier: MIT
"""Issue #404 (spec #394, ADR 0031): the three checks of a round prepared claims first. With the
plan's `claims_first`, `turn --prepare` starts, per written part, a claims checker (new claims
against their own pages), a solver (only the text to present) and an item checker (no web, after
the solver), in place of the evidence checker; `finish-prepare` writes the part's evidence file
from their files, sends a changed claim or a sentence beyond its claims (or a second defensible
answer) back to the author once, then keeps the round with the findings shown to the examiner in
the draft. Helper output here is synthetic: widgets, never guideline text."""

import json
import os
import re

import pytest

from conftest import SKILL
from examples import cme, concept_checked
from second_reading import forms_of, reading_of, verdict_line, with_form
from test_author_claims import cite
from test_finish_prepare import Next
from test_guideline_tags import Learner
from test_turn_prepare import roles, turn


def claim(cid, **fields):
    out = {
        "id": cid,
        "point": "WID-01a",
        "statement": "Widgets are tuned by hand.",
        "kind": "recommendation",
        "tier": 1,
        "source": {"title": "Widget handbook", "body": "Widget society", "year": 2025},
        "url": "https://example.org/" + cid,
        "locator": "Section 2",
        "anchor": "widgets are tuned weekly",
        "origin": "round",
    }
    out.update(fields)
    return out


def jsonl(rows):
    return "".join(json.dumps(r) + "\n" for r in rows)


def write(folder, name, text):
    with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
        fh.write(text)


def read(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8") as fh:
        return fh.read()


def cited_round(folder):
    """The drafted round, written claims first: every block of the questions' kit cites qc1 (the
    Q2 model qc2), the case's cc1; Q1's key prose rests on qc1, the case's on cc1."""
    for kit, cid in (("kit_questions.md", "qc1"), ("kit_case.md", "cc1")):
        write(folder, kit, cite(read(folder, kit), cid))
    text = read(folder, "kit_questions.md")
    text = re.sub(
        r"(<!-- block: Q2 model -->\n)(.*?)(<!-- /block -->)",
        lambda m: m.group(1) + m.group(2).replace("[qc1]", "[qc2]") + m.group(3),
        text,
        flags=re.S,
    )
    write(folder, "kit_questions.md", text)
    sealed = read(folder, "sealed_questions.md")
    sealed = sealed.replace("SEALED KEY Q1:", "Tune the widget by hand [qc1]. SEALED KEY Q1:", 1)
    write(folder, "sealed_questions.md", sealed)
    sealed = read(folder, "sealed_case.md")
    write(
        folder, "sealed_case.md", sealed.replace("SEALED KEY:", "Retune it [cc1]. SEALED KEY:", 1)
    )
    write(folder, "claims_questions.jsonl", jsonl([claim("qc1"), claim("qc2")]))
    write(folder, "claims_case.jsonl", jsonl([claim("cc1")]))
    for name in ("evidence_questions.md", "evidence_case.md"):
        if os.path.exists(os.path.join(folder, name)):
            os.remove(os.path.join(folder, name))


def ruled(folder, part, said=None):
    """The checker's rulings on what he was given of a part to rule on (#940), as his brief asks: each stands, but
    for `said`, {its id: another ruling, the whole line, or None: he leaves it out}. None where no list is."""
    out = []
    for row in cme.checks_lines(os.path.join(folder, "demands_to_check_%s.jsonl" % part)):
        ruling = (said or {}).get(row.get("id"), "stands")
        if "id" in row and ruling is not None:
            line = {"ruling": ruling, "item": row["id"], "note": "made up: why it is so"}
            out.append(ruling if isinstance(ruling, dict) else line)
    return out


def checks(folder, verdicts=None, findings=None, solver=None, rulings=None):
    """The three helpers' files, as their briefs ask: every claim confirmed, no finding, the
    solver answering each item; `verdicts`, `findings` and `solver` (per part) change that, and `rulings`
    (`ruled`) what is said of the actions, where `turn` has listed them."""
    verdicts = dict(
        {"qc1": "confirmed", "qc2": "confirmed", "cc1": "confirmed"}, **(verdicts or {})
    )
    findings, solver = findings or {}, solver or {}
    for sealed in cme.SEALED_FILES:  # the list and the stems, as `turn --prepare` writes them
        if os.path.isfile(os.path.join(folder, sealed)):
            cme.checks_inputs(folder, sealed)
    for part, ids, items in (
        ("questions", ("qc1", "qc2"), ("Q1", "Q2", "Q3")),
        ("case", ("cc1",), ("case",)),
    ):
        rows = [{"id": i, "verdict": verdicts[i]} for i in ids]
        for r in rows:
            if r["verdict"] != "confirmed":
                r["says"] = "the page says widgets are tuned once a month"
        write(folder, "claims_verdicts_%s.jsonl" % part, jsonl(rows))
        answers = solver.get(part) or [{"item": i, "answer": "tune the widget"} for i in items]
        write(
            folder,
            "solver_%s.jsonl" % part,
            jsonl(answers + [{"end": True, "items": len(answers)}]),
        )
        found = findings.get(part) or []
        write(
            folder,
            "item_check_%s.jsonl" % part,
            jsonl(ruled(folder, part, rulings) + found + [{"end": True, "findings": len(found)}]),
        )
    concept_checked(folder, findings.get("concept") or ())


def came_back(folder):
    """The items the engine sent back to the author (#926); none of a round that did not go back."""
    return cme.sent_back(folder).get("items") or []


MENDED = "Looked at again.\n"  # a line of `mended`'s


def mended(folder, *items):
    """The author mends each item that came back (or `items`): its key says something else, so that it is
    another item than the one checked. One that is as it was is not checked again (#926)."""
    for kid in items or came_back(folder):
        if kid == "concept":  # the explanation: a test that mends it writes it
            continue
        name = "sealed_case.md" if kid == "case" else "sealed_questions.md"
        text, n = re.subn(
            r"(<!-- key: %s -->\n.*?<!-- /key -->\n)" % kid,
            r"\1" + MENDED,
            read(folder, name),
            count=1,
            flags=re.S,
        )
        assert n == 1
        write(folder, name, text)


def rechecked(folder, findings=None, verdicts=None, solver=None, rulings=None):
    """After the author's revision (`mended`): the re-check begun for every part (issue #423), and its
    helpers' files written as their briefs ask: a verdict for each claim to read again (confirmed
    unless `verdicts` says otherwise), the solver's file when the stems changed, the item check
    with `findings` (per part) and `rulings` (`ruled`). Returns {part: what checks_recheck said runs again}."""
    findings, verdicts, solver = findings or {}, verdicts or {}, solver or {}
    ran = {}
    if not any(cme.checks_rechecking(folder, s) for s in cme.SEALED_FILES):
        mended(folder)
    for sealed in cme.SEALED_FILES:
        if not os.path.isfile(os.path.join(folder, sealed)):
            continue
        part = cme.checks_part(sealed)
        ran[part] = cme.checks_recheck(folder, sealed)
        if cme.checks_asked(folder, sealed) is not None:  # `turn` listed what the round asks for
            cme.demands_to_check(folder, sealed)
        listed = cme.checks_lines(os.path.join(folder, "claims_to_check_%s.jsonl" % part))
        rows = [{"id": c["id"], "verdict": verdicts.get(c["id"], "confirmed")} for c in listed]
        for r in rows:
            if r["verdict"] != "confirmed":
                r["says"] = "the page says widgets are tuned once a year"
        write(folder, "claims_verdicts_%s.jsonl" % part, jsonl(rows))
        if ran[part]["solver"]:
            answers = solver.get(part) or [{"item": "Q1", "answer": "tune the widget"}]
            write(
                folder,
                "solver_%s.jsonl" % part,
                jsonl(answers + [{"end": True, "items": len(answers)}]),
            )
        found = findings.get(part) or []
        write(
            folder,
            "item_check_%s.jsonl" % part,
            jsonl(ruled(folder, part, rulings) + found + [{"end": True, "findings": len(found)}]),
        )
    concept_checked(folder, findings.get("concept") or (), again=True)
    return ran


@pytest.fixture
def on(tmp_path):
    nxt = Next(tmp_path).setup(config={"claims_first": True})
    cited_round(nxt.p("next"))
    return nxt


FAULTS = {
    "verdicts": {"qc2": "changed"},  # one changed claim
    "findings": {
        "questions": [  # one sentence beyond its claim
            {
                "kind": "overstated",
                "item": "Q1",
                "block": "Q1 teach",
                "sentence": "Widgets are always tuned weekly.",
                "claims": ["qc1"],
                "note": "'always' is in no claim",
            }
        ],
        "case": [  # one stem with two defensible answers, as the item checker reads the solver
            {
                "kind": "second_answer",
                "item": "case",
                "block": "case model",
                "note": "replacing the widget is defensible too; the key accepts only retuning",
            }
        ],
    },
    "solver": {
        "case": [{"item": "case", "answer": "tune it", "other_answers": ["replace the widget"]}]
    },
}


# ---------------------------------------------------------------- finish-prepare


def test_a_round_without_faults_publishes_with_its_evidence_written_from_the_checks(on):
    checks(on.p("next"))
    r, out = on.finish()
    assert out["stashed"] is True and out["revise"] is False and out["recheck"] == []
    assert out["checks"]["claims"] == {
        "confirmed": 3,
        "changed": 0,
        "overstated": 0,
        "not verified": 0,
    }
    assert out["checks"]["findings"] == {} and out["contradicted"] == 0
    assert "unknown_kinds" not in out["checks"]
    assert "Widget" not in r.stdout and "widget" not in r.stdout  # counts only
    evidence = on.payload()["files"]["evidence_questions.md"]
    assert (
        "### 1. qc1:" in evidence and "Checked: " in evidence and "Keys contradicted: 0" in evidence
    )
    assert cme.checks_flags(evidence) == {}
    # the record of the cards on signed figures travels in the stashed plan (#756)
    assert on.payload()["plan"][cme.CARDS_GATED_KEY] == {}


def appended(folder):
    """The author corrects qc1 by adding a line under its id instead of replacing its line."""
    again = claim("qc1", statement="Widgets are tuned by a machine.")
    write(folder, "claims_questions.jsonl", jsonl([claim("qc1"), claim("qc2"), again]))


def test_a_correction_added_under_the_same_id_is_refused_by_the_authors_lint(on):
    folder = on.p("next")
    lint = ("keys", folder, "--plan", os.path.join(folder, "plan.json"))
    said = "1 claim id given to two claims"
    assert said not in on.run(*lint, ok=False).stdout
    appended(folder)
    r = on.run(*lint, ok=False)
    (line,) = [p for p in json.loads(r.stdout)["problems"] if said in p]
    assert "replace the line" in line and "qc1" not in line and "machine" not in line
    off = json.loads(read(folder, "plan.json"))
    write(folder, "plan.json", json.dumps(dict(off, claims_first=False)))
    assert said not in on.run(*lint, ok=False).stdout  # a round not written claims first


@pytest.mark.parametrize("text", ["Widgets are tuned by a machine.", "Widgets are tuned by me."])
def test_a_line_replaced_for_a_repeated_id_is_read_before_it_carries_a_key(on, text):
    """`finish-prepare` never stops for it: the claims were read already, so a line changed then would
    pass with a verdict that is not its own. The round goes back once, and the line is read."""
    folder = on.p("next")
    appended(folder)
    checks(folder)
    _, out = on.finish()
    assert out["stashed"] is False and out["revise"] is True
    evidence = read(folder, "evidence_questions.md")
    assert "Claim qc1: one id names two claims" in evidence and "claims_questions.jsonl" in evidence
    # the author keeps one line, the added one or a third text: neither has a verdict of its own
    write(folder, "claims_questions.jsonl", jsonl([claim("qc1", statement=text), claim("qc2")]))
    ran = rechecked(folder)
    assert ran["questions"]["claims"] == 1
    (row,) = cme.checks_lines(os.path.join(folder, "claims_to_check_questions.jsonl"))
    assert (row["id"], row["statement"]) == ("qc1", text)
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["checks"]["keys_not_signed"] == 0
    assert not any("two claims" in w for w in out.get("warnings") or [])


def test_a_replaced_line_the_re_check_does_not_confirm_carries_no_key(on):
    folder = on.p("next")
    appended(folder)
    checks(folder)
    on.finish()
    write(folder, "claims_questions.jsonl", jsonl([claim("qc1", statement="By me."), claim("qc2")]))
    cme.checks_recheck(folder, "sealed_questions.md")
    r = on.run("finish-prepare", "--work", on.path, "--revised", ok=False)
    assert r.returncode and "not whole" in r.stdout + r.stderr  # the old verdict is not taken
    rechecked(folder, verdicts={"qc1": "changed"})
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["contradicted"] == 1


@pytest.mark.parametrize("when", ["from the start", "in the revision"])
def test_an_author_who_never_mends_it_still_ends_in_a_round(on, when):
    """`turn --prepare` to the end, overnight with nobody there, in a bounded number of calls."""
    folder = on.p("next")
    if when == "from the start":
        appended(folder)
    checks(folder, verdicts={} if when == "from the start" else {"qc1": "changed"})
    phases = []
    for _ in range(4):
        o = turn(on)
        phases.append(o["phase"])
        if o["phase"] == "prepared":
            break
        briefs = " ".join(h["brief"] for h in o["next"].get("helpers", []))
        assert "Parts: headers" not in briefs
        if "Parts: revise" in briefs:
            appended(folder)  # still, or only now
        else:
            rechecked(folder)
    assert phases == ["prepare_revising", "prepare_revising", "prepared"]
    result = o["next"]["result"]
    assert result["stashed"] is True and result["checks"]["keys_not_signed"] == 1
    assert any("1 claim id given to two claims" in w for w in result["warnings"])
    evidence = on.payload()["files"]["evidence_questions.md"]
    assert "sent back once" not in evidence  # the draft shows the key as not signed
    assert "expert opinion, not yet signed" in evidence and "one id names two claims" in evidence


# ---- a verdict is of a text, not of an id (reviews of #776) ------------------------------------------


OTHER = claim("qc1", statement="Widgets are tuned by the patient.")


def to_the_end(on, revise=None, headers=None, calls=6):
    """`turn --prepare` until the round is stashed: [(phase, what the re-check was given to read)] and
    the last output; `revise` and `headers`: what the author does when it is started so."""
    folder, seen = on.p("next"), []
    for _ in range(calls):
        o = turn(on)
        given = []
        if o["phase"] != "prepared":
            briefs = " ".join(h["brief"] for h in o["next"].get("helpers", []))
            if "Parts: headers" in briefs:
                headers()
            elif "Parts: revise" in briefs:
                if revise:
                    revise()
            else:
                rechecked(folder)
                given = [
                    c["statement"]
                    for part in ("questions", "case")
                    for c in cme.checks_lines(os.path.join(folder, cme.CHECKS_LIST % part))
                ]
        seen.append((o["phase"], given))
        if o["phase"] == "prepared":
            return seen, o["next"]["result"]
    raise AssertionError("no round after %d calls: %s" % (calls, seen))


def test_a_third_text_after_a_repeated_id_is_the_one_read(on):
    folder = on.p("next")
    appended(folder)
    checks(folder)
    kept = jsonl([OTHER, claim("qc2")])
    seen, result = to_the_end(on, lambda: write(folder, "claims_questions.jsonl", kept))
    assert [p for p, _ in seen] == ["prepare_revising", "prepare_revising", "prepared"]
    assert seen[1][1] == [OTHER["statement"]] and result["checks"]["keys_not_signed"] == 0


def test_a_claim_changed_while_another_stop_is_mended_is_read_before_it_carries_a_key(on):
    """The older hole: an incomplete key header stops the first `finish-prepare` after the claims
    were read, and the author changes a claim too while it mends the header."""
    folder = on.p("next")
    checks(folder)
    whole = read(folder, "sealed_case.md")
    broken = whole.replace("setting: ward\n", "", 1)
    assert broken != whole
    write(folder, "sealed_case.md", broken)

    def mend():
        write(folder, "sealed_case.md", whole)
        write(folder, "claims_questions.jsonl", jsonl([OTHER, claim("qc2")]))

    seen, result = to_the_end(on, headers=mend)
    assert [t for _, t in seen if t] == [[OTHER["statement"]]]  # read once, itself alone
    assert result["checks"]["keys_not_signed"] == 0 and result["checks"]["findings"] == {}
    evidence = on.payload()["files"]["evidence_questions.md"]
    assert OTHER["statement"] in evidence and "sent back once" not in evidence


def test_a_verdict_of_the_other_part_is_not_taken_for_this_ones_claim(on):
    """The questions' qc1 was found changed; the case gave qc1 to another claim, confirmed, and the
    author takes that one back: the first is still changed."""
    folder = on.p("next")
    hum = claim("qc1", statement="Widgets hum when loose.")
    write(folder, "claims_case.jsonl", jsonl([claim("cc1"), hum]))
    checks(folder, verdicts={"qc1": "changed"})
    rows = [{"id": i, "verdict": "confirmed"} for i in ("cc1", "qc1")]
    write(folder, "claims_verdicts_case.jsonl", jsonl(rows))
    assert on.finish()[1]["revise"] is True
    write(folder, "claims_case.jsonl", jsonl([claim("cc1"), dict(hum, id="cc2")]))
    rechecked(folder)
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["contradicted"] == 1
    assert "**Status:** changed" in on.payload()["files"]["evidence_questions.md"]


@pytest.mark.parametrize("borrowed", [False, True])
def test_a_bank_claim_takes_no_verdict_of_a_text_the_author_gave_its_id(on, borrowed):
    folder = on.p("next")
    held = bank("b1", "checked", statement="Widgets are tuned at dawn.")
    doc = {"kind": "claims_plan", "items": [{"item": 1, "claims": [held]}]}
    write(folder, "claims_plan.json", json.dumps(doc))
    sealed = read(folder, "sealed_questions.md")
    assert "[qc1]" in sealed
    write(folder, "sealed_questions.md", sealed.replace("[qc1]", "[b1]"))
    own = [claim("qc1"), claim("qc2")]
    mine = claim("b1", statement="Widgets are tuned by a machine.")
    write(folder, "claims_questions.jsonl", jsonl(own + ([mine] if borrowed else [])))
    checks(folder)
    if borrowed:
        rows = [{"id": i, "verdict": "confirmed"} for i in ("qc1", "qc2", "b1")]
        write(folder, "claims_verdicts_questions.jsonl", jsonl(rows))
        assert on.finish()[1]["revise"] is True
        write(folder, "claims_questions.jsonl", jsonl(own))
        rechecked(folder)
    _, out = on.finish(*(["--revised"] if borrowed else []))
    # a checked bank claim nobody read again in this round carries no key, borrowed once or never
    assert out["stashed"] is True and out["checks"]["keys_not_signed"] == 1
    readings = out["claims_out"]["readings"]
    assert out["checks"]["bank"] == 1
    assert [readings[k] for k in ("agree", "disagree", "out_of_form")] == [0, 0, 0]


def test_an_ordinary_send_back_loses_nothing_and_reads_only_what_changed(on):
    folder = on.p("next")
    checks(folder, verdicts={"qc2": "changed"})
    mended = claim("qc2", statement="Widgets are oiled by hand.")
    rows = jsonl([claim("qc1"), mended])
    seen, result = to_the_end(on, lambda: write(folder, "claims_questions.jsonl", rows))
    assert [p for p, _ in seen] == ["prepare_revising", "prepare_revising", "prepared"]
    assert seen[1][1] == [mended["statement"]]
    assert result["checks"]["claims"] == {
        "confirmed": 3,
        "changed": 0,
        "overstated": 0,
        "not verified": 0,
    }
    assert result["checks"]["keys_not_signed"] == 0
    assert result["claims_out"]["not_confirmed"] == 0


def test_a_claim_changed_after_the_re_check_ends_in_a_round_with_its_key_marked(on):
    folder = on.p("next")
    checks(folder, verdicts={"qc1": "changed"})
    on.finish()
    fixed = claim("qc1", statement="Widgets are tuned by a machine.")
    write(folder, "claims_questions.jsonl", jsonl([fixed, claim("qc2")]))
    rechecked(folder)
    late = [OTHER, claim("qc2"), claim("qc3")]  # changed again, and one more nobody was given
    write(folder, "claims_questions.jsonl", jsonl(late))
    assert cme.checks_missing(folder, "sealed_questions.md", revised=True) == []
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["checks"]["keys_not_signed"] == 1
    evidence = on.payload()["files"]["evidence_questions.md"]
    assert cme.UNREAD_WHY in evidence and "expert opinion, not yet signed" in evidence
    # put back as it was read, its verdict counts again
    write(folder, "claims_questions.jsonl", jsonl([fixed, claim("qc2")]))
    assert on.finish("--revised")[1]["checks"]["keys_not_signed"] == 0


def test_a_folder_without_the_lists_goes_on_as_before(on):
    folder = on.p("next")
    checks(folder)
    for part in ("questions", "case"):
        os.remove(os.path.join(folder, cme.CHECKS_LIST % part))
    write(folder, "claims_questions.jsonl", jsonl([OTHER, claim("qc2")]))
    _, out = on.finish()
    assert out["stashed"] is True and out["checks"]["keys_not_signed"] == 0


def test_the_list_keeps_what_the_checker_was_given_and_takes_new_ids(on):
    folder = on.p("next")
    sealed = "sealed_questions.md"
    assert cme.checks_inputs(folder, sealed) == 2
    write(folder, "claims_questions.jsonl", jsonl([OTHER, claim("qc2"), claim("qc3")]))
    assert cme.checks_inputs(folder, sealed) == 3
    rows = cme.checks_lines(os.path.join(folder, cme.CHECKS_LIST % "questions"))
    assert [r["id"] for r in rows] == ["qc1", "qc2", "qc3"]
    assert rows[0]["statement"] == claim("qc1")["statement"]


@pytest.mark.parametrize(
    "field", ["statement", "kind", "tier", "source", "url", "locator", "anchor"]
)
def test_every_field_the_checker_reads_a_claim_by_is_compared(on, field):
    folder = on.p("next")
    sealed = "sealed_questions.md"
    checks(folder)
    assert set(cme.checks_read(folder, sealed, cme.checks_used(folder))) == {"qc1", "qc2"}
    other = {"tier": 2, "kind": "mechanism", "source": {"title": "T", "body": "B", "year": 2020}}
    changed = claim("qc1", **{field: other.get(field, "https://example.org/other")})
    write(folder, "claims_questions.jsonl", jsonl([changed, claim("qc2")]))
    assert set(cme.checks_read(folder, sealed, cme.checks_used(folder))) == {"qc2"}
    write(
        folder, "claims_questions.jsonl", jsonl([dict(claim("qc1"), fact="tuning"), claim("qc2")])
    )
    assert set(cme.checks_read(folder, sealed, cme.checks_used(folder))) == {"qc1", "qc2"}


def test_a_new_plan_clears_the_checks_of_the_round_before(on):
    """Its claims would have the same ids, and its solver's and item check's files look whole."""
    folder = on.p("next")
    checks(folder, verdicts={"qc1": "changed"})
    on.finish()
    rechecked(folder)
    write(folder, "claims_log_questions.md", "none")
    write(folder, "claims_found.json", "{}")  # what a search found for that round (#801)
    keep = {n for n in os.listdir(folder) if n.startswith(("plan", "sealed", "kit", "evidence"))}
    cme.checks_clear(folder)
    assert set(os.listdir(folder)) == keep
    cme.checks_clear(str(on.p("nowhere")))
    # `turn --prepare` does it when it plans anew
    checks(folder)
    os.remove(os.path.join(folder, "plan.json"))
    turn(on)
    assert os.path.isfile(os.path.join(folder, "plan.json"))
    left = [n for n in os.listdir(folder) if n.endswith(".jsonl")]
    assert left == [cme.CONCEPTS_PAST]  # the new plan's own (#931)


def test_which_repeats_are_two_claims(tmp_path):
    def ids(*rows, case=(), plan=()):
        write(str(tmp_path), "claims_questions.jsonl", jsonl(rows))
        write(str(tmp_path), "claims_case.jsonl", jsonl(case))
        doc = {"items": [{"item": 1, "claims": list(plan)}]}
        write(str(tmp_path), "claims_plan.json", json.dumps(doc))
        return cme.repeated_claim_ids(str(tmp_path))

    one, held = claim("qc1"), dict(claim("b1"), standing="signed", checked="2026-12-01")
    assert ids(one, claim("qc2"), plan=[held]) == set()
    assert ids(one, one) == ids(one, case=[one]) == set()  # the same claim written twice
    assert ids(one, dict(one, locator="Section 9")) == {"qc1"}
    assert ids(one, case=[dict(one, kind="dose")]) == {"qc1"}
    assert ids(claim("b1"), plan=[held]) == set()  # the bank's own claim, copied
    assert ids(dict(claim("b1"), statement="Another."), plan=[held]) == {"b1"}
    assert ids(plan=[held, held]) == set()  # offered to two items
    assert cme.repeated_claim_ids(str(tmp_path / "none")) == set()


def test_planted_faults_are_each_reported_sent_back_once_then_kept_for_the_examiner(on):
    checks(on.p("next"), **FAULTS)
    r, out = on.finish()
    assert out["stashed"] is False and out["revise"] is True and out["recheck"] == []
    assert out["checks"]["claims"]["changed"] == 1
    assert out["checks"]["findings"] == {"overstated": 1, "second_answer": 1}
    assert out["contradicted"] == 0  # qc2 is cited by a block, not by a key's prose
    assert "Parts `revise`" in out["next"] and "Widget" not in r.stdout
    questions = read(on.p("next"), "evidence_questions.md")
    assert "**Status:** changed" in questions and "**Blocks:** Q2 model" in questions
    flags = cme.checks_flags(questions)
    assert "once a month" in flags["Q2 model"][0] and flags["Q2 model"][0].startswith("<!-- check:")
    assert "Widgets are always tuned weekly." in flags["Q1 teach"][0]
    assert (
        "replacing the widget"
        in cme.checks_flags(read(on.p("next"), "evidence_case.md"))["case model"][0]
    )
    # the author revised: the re-check finds the Q1 sentence gone, the case's second answer still
    # there; only that is shown, never the first pass's findings (issue #423)
    rechecked(on.p("next"), findings={"case": FAULTS["findings"]["case"]})
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["revised"] is True and out["revise"] is False
    assert out["checks"]["findings"] == {"second_answer": 1}
    assert any(w.startswith("accepted after one revision") for w in out["warnings"])
    files = on.payload()["files"]
    assert "sent back once" not in files["evidence_questions.md"]
    assert "always tuned" not in files["evidence_questions.md"]
    assert "**Status:** changed" in files["evidence_questions.md"]  # qc2, as the page said
    # the draft offers the flags above the blocks, without the claim ids in the blocks
    nxt = on.p("next")
    blocks, flags, _ = cme._draft_blocks(nxt, True, False, {"Q1", "Q2", "Q3", "case"}, cited=True)
    assert "[qc" not in blocks["Q2 model"] and any("once a month" in f for f in flags["Q2 model"])
    assert any("replacing the widget" in f for f in flags["case model"])


def test_a_changed_claim_a_key_rests_on_is_a_key_contradicted(on):
    checks(on.p("next"), verdicts={"qc1": "changed"})
    _, out = on.finish()
    assert out["contradicted"] == 1 and out["revise"] is True
    assert "Keys contradicted: 1" in read(on.p("next"), "evidence_questions.md")


@pytest.mark.parametrize(
    "kind, label",
    [
        # #554 item 1: a term the learner acts on, its content named nowhere (rule 11)
        ("undefined_term", "a term the learner would act on, its content not named"),
        # #554 item 3: a decision on how a document is written, not a clinical choice (rule 4.1)
        ("not_clinical", "the decision is how a document is written, not a clinical choice"),
    ],
)
def test_the_item_checks_rulebook_findings_send_back_once_then_reach_the_examiner(on, kind, label):
    """Issue #554: two kinds the item check finds against the rulebook. Each sends the round back to
    the author once; still found at the re-check, it is shown to the examiner beside its block,
    never taken out of the kit (only a sentence beyond its claims is)."""
    found = {
        "kind": kind,
        "item": "Q2",
        "block": "Q2 model",
        "sentence": "Check the widget panel before tuning.",
        "note": "made-up finding: what the panel holds is named nowhere",
    }
    checks(on.p("next"), findings={"questions": [found]})
    _, out = on.finish()
    assert out["revise"] is True and out["checks"]["findings"] == {kind: 1}
    rechecked(on.p("next"), findings={"questions": [found]})
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["checks"]["findings"] == {kind: 1}
    evidence = on.payload()["files"]["evidence_questions.md"]
    assert "**Status:** %s" % label in evidence
    assert "widget panel" in cme.checks_flags(evidence)["Q2 model"][0]


def item_check_brief():
    with open(os.path.join(SKILL, "references", "item_check.md"), encoding="utf-8") as fh:
        brief = fh.read()
    return brief.split("## What to look for", 1)[1].split("\n## ", 1)[0], brief


def test_the_item_check_brief_names_every_kind_the_engine_reads():
    """The brief and ITEM_FINDINGS list the same kinds (#554): the kinds of its bullets, and those
    it reads from the solver's file, in their own line."""
    section, _ = item_check_brief()
    bullets = re.findall(r"^- `(\w+)`:", section, re.M)
    solver = re.search(r"^- from the solver's file.*?(?=^- |\Z)", section, re.M | re.S).group(0)
    listed = bullets + re.findall(r"`(\w+)` \(|`(\w+)`(?: and|,)", solver)
    listed = {k for x in listed for k in ((x,) if isinstance(x, str) else x) if k}
    assert listed == set(cme.ITEM_FINDINGS) and len(bullets) == len(set(bullets))


def test_the_brief_says_which_kinds_send_the_round_back_as_the_engine_does():
    """The brief counts the kinds that send back ("the first six kinds"): the count must follow
    ITEM_SEND_BACK (#554 review, N4)."""
    section, brief = item_check_brief()
    bullets = re.findall(r"^- `(\w+)`:", section, re.M)
    words = dict(
        zip(["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"], range(1, 10))
    )
    m = re.search(r"the first (\w+) kinds, `(\w+)` or `(\w+)` sends", " ".join(brief.split()))
    named = set(bullets[: words[m.group(1)]]) | {m.group(2), m.group(3)}
    # and the one kind of the Under the hood explanation alone (#930), which says so itself
    (own,) = re.findall(r"^- `(\w+)`:[^-]*it\s+goes back\.", section, re.M)
    assert named | {own} == set(cme.ITEM_SEND_BACK) and own == "repeated_concept"


def test_a_finding_of_a_kind_the_engine_does_not_know_is_kept_and_named(on):
    """Review of #584, M2: a kind the item checker misspells or makes up is never dropped without a
    word. It is counted by its name, shown to the examiner beside its block, never sends the round
    back, and `finish-prepare` warns, naming the kind only."""
    odd = {
        "kind": "undefined-term",
        "item": "Q2",
        "block": "Q2 model",
        "sentence": "Check the widget panel before tuning.",
        "note": "made-up finding of a misspelt kind",
    }
    checks(on.p("next"), findings={"questions": [odd]})
    r, out = on.finish()
    assert out["revise"] is False and out["stashed"] is True
    assert out["checks"]["findings"] == {}
    assert out["checks"]["unknown_kinds"] == {"undefined-term": 1}
    said = [w for w in out["warnings"] if "does not know" in w]
    assert said == [
        "the item check wrote 1 finding(s) of a kind the engine does not know (undefined-term): "
        "shown to the examiner, never sent back; item_check.md lists the kinds"
    ]
    assert "widget" not in r.stdout
    evidence = on.payload()["files"]["evidence_questions.md"]
    assert "**Status:** a finding of a kind the engine does not know" in evidence
    assert "widget panel" in cme.checks_flags(evidence)["Q2 model"][0]


@pytest.mark.parametrize("kind", ["Not clinical: <b>see the widget</b>", 7, None, "x" * 41])
def test_a_kind_that_is_not_a_name_is_counted_without_its_text(on, kind):
    """A kind is printed only when it looks like one (lower-case words joined by _ or -, at most
    40 characters): anything else may carry content, so it is counted as "(not a name)"."""
    odd = {"kind": kind, "item": "Q1", "note": "made up"}
    checks(on.p("next"), findings={"questions": [odd]})
    r, out = on.finish()
    assert out["checks"]["unknown_kinds"] == {"(not a name)": 1}
    assert "widget" not in r.stdout


@pytest.mark.parametrize("field", ["sentence", "note", "item", "block"])
@pytest.mark.parametrize("kind", ["weird", "give_away"])
@pytest.mark.parametrize("value", [["a widget", "b"], {"widget": 1}, 7, True])
def test_a_field_that_is_not_text_is_dropped_the_finding_kept(on, field, kind, value):
    """Issue #611: a finding's sentence, note, item or block that is not text (a list, an object,
    a number) is dropped, as `block` already was; the finding itself is kept and counted, the
    composition never stops with a TypeError, and the value is never shown."""
    odd = {"kind": kind, "item": "Q2", "block": "Q2 model", "sentence": "Tune it.", "note": "n"}
    odd[field] = value
    checks(on.p("next"), findings={"questions": [odd]})
    r, out = on.finish()
    assert out["stashed"] is True
    counted = out["checks"]["unknown_kinds"] if kind == "weird" else out["checks"]["findings"]
    assert counted == {kind: 1}
    evidence = on.payload()["files"]["evidence_questions.md"]
    shown = evidence.lower()
    assert "widget" not in r.stdout and "'widget'" not in shown and "'a widget'" not in shown
    assert "**Note:** " in evidence
    if field == "item":
        assert re.search(r"^### \d+\. Item check: the part$", evidence, re.M)


@pytest.mark.parametrize("value", [["Widgets never rattle."], {"s": "Widgets never rattle."}, 7])
def test_a_sentence_to_take_out_that_is_not_text_takes_nothing_out(on, value):
    """Issue #611: at the re-check, an `unsupported` finding on a teaching block whose sentence is
    not text cuts nothing and stops nothing: the finding is kept and shown, without the value."""
    folder = on.p("next")
    taught(folder)
    checks(folder, findings={"questions": [finding("overstated", "Q1 teach", "x")]})
    on.finish()
    rechecked(folder, findings={"questions": [finding("unsupported", "Q1 teach", value)]})
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["checks"]["cut"] == 0
    assert out["checks"]["findings"] == {"unsupported": 1}
    kit = on.payload()["files"]["kit_questions.md"]
    assert "Widgets never rattle [qc1]." in kit


def test_an_item_that_is_not_text_still_settles_the_sentence_it_cut(on):
    """Issue #611, review of #622: at the re-check, an `unsupported` finding whose item is not text
    (["Q1"]) has its sentence taken out and is settled: the cut's key and the shown finding's key
    both drop the item, so a sentence no longer in the kit is neither shown nor counted."""
    folder = on.p("next")
    taught(folder, "Widgets hum when cold [qc1]. Widgets always rattle [qc1].")
    on_facts(folder)
    checks(folder, findings={"questions": [finding("overstated", "Q1 teach", "x")]})
    on.finish()
    odd = dict(finding("unsupported", "Q1 teach", "Widgets always rattle."), item=["Q1"])
    rechecked(folder, findings={"questions": [odd]})
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["checks"]["cut"] == 1
    assert out["checks"]["findings"] == {}
    assert "rattle" not in on.payload()["files"]["kit_questions.md"]


def test_a_line_without_a_kind_is_still_a_finding(on):
    """Issue #611: a line of the item check without `end` is a finding even without a kind (a
    solver-shaped line written to the wrong file): never a silent drop. It is counted as "(not a
    name)", shown to the examiner and never sends the round back."""
    checks(on.p("next"), findings={"questions": [{"item": "Q1", "answer": "B"}]})
    _, out = on.finish()
    assert out["revise"] is False and out["stashed"] is True
    assert out["checks"]["unknown_kinds"] == {"(not a name)": 1}
    evidence = on.payload()["files"]["evidence_questions.md"]
    assert re.search(r"^### \d+\. Item check: Q1$", evidence, re.M)


def test_a_check_not_whole_stops_and_names_only_the_file(on):
    checks(on.p("next"))
    os.remove(on.p("next", "solver_case.jsonl"))
    r, out = on.finish(ok=False)
    assert cme.STOP_CHECKS in out["error"] and "solver_case.jsonl" in out["error"]
    assert not on.stashed()


def test_claims_added_or_changed_in_the_revision_are_read_at_the_re_check(on):
    folder = on.p("next")
    checks(folder, **FAULTS)
    on.finish()
    changed = claim("qc2", statement="Widgets are tuned once a month.")
    write(folder, "claims_questions.jsonl", jsonl([claim("qc1"), changed, claim("qc3")]))
    kit = read(folder, "kit_questions.md")
    write(folder, "kit_questions.md", kit.replace("[qc1]", "[qc1, qc3]", 1))
    _, out = on.finish("--revised", ok=False)  # the re-check not begun: nothing kept unchecked
    assert cme.STOP_CHECKS in out["error"] and "not checked again" in out["error"]
    assert not on.stashed()
    sealed = "sealed_questions.md"
    assert cme.checks_recheck(folder, sealed) == {"claims": 2, "solver": False, "item": True}
    listed = cme.checks_lines(os.path.join(folder, "claims_to_check_questions.jsonl"))
    assert [c["id"] for c in listed] == ["qc2", "qc3"]
    assert cme.checks_missing(folder, sealed, revised=True) == ["claims", "item"]
    assert cme.checks_recheck(folder, sealed)["claims"] == 2  # called again: nothing moves
    rechecked(folder)
    assert cme.checks_missing(folder, sealed, revised=True) == []
    _, out = on.finish("--revised")
    assert out["stashed"] is True
    assert out["checks"]["claims"] == {
        "confirmed": 4,  # qc1 from the first pass; qc2 and qc3 read again; cc1
        "changed": 0,
        "overstated": 0,
        "not verified": 0,
    }
    assert "written in the revision" not in read(folder, "evidence_questions.md")
    # the first pass's files are kept beside the re-check's, never read as its findings
    assert os.path.isfile(os.path.join(folder, "item_check_questions.first.jsonl"))
    assert os.path.isfile(os.path.join(folder, "claims_verdicts_questions.first.jsonl"))


def test_the_solver_runs_again_only_on_stems_the_revision_changed(on):
    folder = on.p("next")
    checks(folder, **FAULTS)  # with the stems the solver read at the first pass
    on.finish()
    text = read(folder, "sealed_case.md")
    at = re.search(r"<!-- present:[^>]*-->\n", text).end()
    write(folder, "sealed_case.md", text[:at] + "A widget rattles.\n" + text[at:])
    mended(folder, "Q1")
    assert cme.checks_recheck(folder, "sealed_questions.md")["solver"] is False
    assert cme.checks_recheck(folder, "sealed_case.md")["solver"] is True
    assert cme.checks_missing(folder, "sealed_questions.md", revised=True) == ["item"]
    assert cme.checks_missing(folder, "sealed_case.md", revised=True) == ["solver", "item"]
    assert os.path.isfile(os.path.join(folder, "solver_questions.jsonl"))


# ---------------------------------------------------------------- what is still found (issue #423)


TEACHING = (
    "Widgets hum when cold [qc1]. Widgets are always tuned on Mondays [qc1]. "
    "A tuned widget is quiet [qc1].\n- Widgets never rattle [qc1]."
)


def taught(folder, body=TEACHING, kind="teach"):
    """The kit's Q1 `<kind>` block holding `body`."""
    text = read(folder, "kit_questions.md")
    text, n = re.subn(
        r"(<!-- block: Q1 %s -->\n)(.*?)(\n?<!-- /block -->)" % kind,
        lambda m: m.group(1) + body + m.group(3),
        text,
        count=1,
        flags=re.S,
    )
    assert n == 1
    write(folder, "kit_questions.md", text)


def on_facts(folder):
    """The questions' claims give no advice, and no `Q1` stands in their kit, which reads as a dose (`q1h`): only
    then may a sentence be taken out (ADR 0051). Returns the claims by id."""
    claims = [claim(c, kind="mechanism") for c in ("qc1", "qc2")]
    write(folder, "claims_questions.jsonl", jsonl(claims))
    kit = read(folder, "kit_questions.md")
    write(folder, "kit_questions.md", kit.replace("prepared text for Q", "prepared text for item "))
    return {c["id"]: c for c in claims}


def finding(kind, block, sentence):
    return {
        "kind": kind,
        "item": "Q1",
        "block": block,
        "sentence": sentence,
        "claims": ["qc1"],
        "note": "no claim holds it",
    }


def test_a_teaching_sentence_still_beyond_its_claims_is_taken_out_a_key_is_shown(on):
    folder = on.p("next")
    taught(
        folder,
        "A tuned widget is quiet [qc1]. Widgets are always tuned in frost [qc1]. "
        "Widgets hum when cold [qc1]. Widgets always rattle [qc1].",
    )
    on_facts(folder)
    checks(folder, findings={"questions": [finding("overstated", "Q1 teach", "x")]})
    on.finish()
    rechecked(
        folder,
        findings={
            "questions": [
                # as written, ids and all; the other quoted without its ids: both are taken out
                finding("overstated", "Q1 teach", "Widgets are always tuned in frost [qc1]."),
                finding("unsupported", "Q1 teach", "Widgets always rattle."),
                finding("unsupported", "Q1 teach", "A sentence the block does not hold."),
                finding("overstated", "Q1 model", "Tune the widget by hand [qc1]."),
            ]
        },
    )
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["checks"]["cut"] == 2
    assert out["checks"]["findings"] == {"unsupported": 1, "overstated": 1}
    assert any("2 teaching sentence(s)" in w for w in out["warnings"])
    kit = on.payload()["files"]["kit_questions.md"]
    block = re.search(r"<!-- block: Q1 teach -->\n(.*?)<!-- /block -->", kit, re.S).group(1)
    assert "always" not in block and "rattle" not in block
    assert "Widgets hum when cold [qc1]." in block and "A tuned widget is quiet [qc1]." in block
    # the key's sentence stays, shown to the examiner; so does the one the block does not hold
    sealed = on.payload()["files"]["sealed_questions.md"]
    assert "Tune the widget by hand [qc1]." in sealed
    flags = cme.checks_flags(read(folder, "evidence_questions.md"))
    assert any("Tune the widget by hand" in f for f in flags["Q1 model"])
    # and he is told of the two that went, to read what is left (#925)
    stays, *gone = flags["Q1 teach"]
    assert "does not hold" in stays and len(gone) == 2
    assert all(f.startswith("<!-- check: taken out: ") for f in gone)


def test_the_only_sentence_of_a_block_is_kept_and_shown(on):
    folder = on.p("next")
    taught(folder, "Widgets are always tuned on Mondays [qc1].")
    checks(folder, verdicts={"qc2": "changed"})
    on.finish()
    only = finding("overstated", "Q1 teach", "Widgets are always tuned on Mondays.")
    rechecked(folder, findings={"questions": [only]})
    _, out = on.finish("--revised")
    assert out["checks"]["cut"] == 0 and out["checks"]["findings"] == {"overstated": 1}
    assert "always tuned" in read(folder, "kit_questions.md")
    assert cme.checks_flags(read(folder, "evidence_questions.md"))["Q1 teach"]


# ---------------------------------------------------------------- the claims, the keys and the cards


CARD = """
## Cards

<!-- card: Q1 -->
fact: widget/tuning/%s
cloze: Widgets are tuned {{c1::by hand}}.
context: The recommendation.
tags: WID-01
source: Widget handbook
date: 2025
claims: %s
<!-- /card -->
"""


def folder_with(tmp_path, claims, plan_claims=(), card_claims=()):
    """A next/ folder with a questions part only: Q1's key and its model block cite `claims`."""
    folder = str(tmp_path)
    ids = ", ".join(c["id"] for c in claims) or "qc1"
    write(
        folder,
        "sealed_questions.md",
        (
            "<!-- key: Q1 -->\ntype: focused\n<!-- /key -->\nTune it [%s].\n"
            "<!-- present: questions -->\nQ1. A widget hums. What do you do?\n<!-- /present -->\n"
            % ids
        ),
    )
    kit = "## Q1\n<!-- block: Q1 model -->\nTune it weekly [%s].\n<!-- /block -->\n" % ids
    kit += "".join(CARD % (n, c) for n, c in enumerate(card_claims))
    write(folder, "kit_questions.md", kit)
    new = [c for c in claims if c["id"].startswith("qc")]
    write(folder, "claims_questions.jsonl", jsonl(new))
    plan = {"kind": "claims_plan", "items": [{"item": 1, "claims": list(plan_claims)}]}
    write(folder, "claims_plan.json", json.dumps(plan))
    return folder


def bank(cid, standing, **fields):
    c = claim(cid, standing=standing, checked="2026-12-01", **fields)
    c["uses"] = {
        "key": standing != "checked",
        "teach": True,
        "card": standing != "checked",
        "why": [],
    }
    return c


def test_only_the_bank_claims_drawn_to_be_read_again_are_read(tmp_path):
    """Issue #422: the claims checker reads the bank claims claims_plan.json marks `reread`, cited
    or not; the others, a checked one cited included, are taken as the bank holds them."""
    again = dict(bank("b4", "checked"), reread=True, reread_why="due")
    again["if_confirmed"] = {"key": True, "teach": True, "card": True, "why": []}
    plan = [bank("b1", "corroborated"), bank("b2", "signed"), bank("b3", "checked"), again]
    cited = [c for c in plan if c["id"] != "b4"]
    folder = folder_with(tmp_path, [claim("qc1")] + cited, plan_claims=plan)
    assert [c["id"] for c in cme.checks_to_read(folder, "sealed_questions.md")] == ["qc1", "b4"]
    assert cme.checks_inputs(folder, "sealed_questions.md") == 2
    listed = cme.checks_lines(os.path.join(folder, "claims_to_check_questions.jsonl"))
    assert [c["id"] for c in listed] == ["qc1", "b4"] and "standing" not in listed[1]
    assert "reread" not in listed[1] and "if_confirmed" not in listed[1]  # the claim's fields
    # the stems hold the text to present only, never the key
    stems = read(folder, "stems_questions.md")
    assert "A widget hums" in stems and "Tune it" not in stems and "qc1" not in stems
    write(folder, "claims_verdicts_questions.jsonl", jsonl([{"id": "qc1", "verdict": "confirmed"}]))
    assert cme.checks_missing(folder, "sealed_questions.md") == ["claims", "solver", "item"]
    write(
        folder,
        "claims_verdicts_questions.jsonl",
        jsonl([{"id": i, "verdict": "confirmed"} for i in ("qc1", "b4")]),
    )
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    assert cme.checks_missing(folder, "sealed_questions.md") == []
    out = cme.checks_compose(folder, {}, "2026-12-13")
    assert out["bank"] == 3 and out["claims"]["confirmed"] == 4 and out["send_back"] is False
    assert out["bank_claims"] == {
        "cited": 3,
        "reread": 1,
        "confirmed": 1,
        "disputed": 0,
        "unreachable": 0,
        "extra": 1,
        "offered": 4,  # issue #523: the claims offered, by use (`uses` in claims_plan.json)
        "usable": {"key": 2, "teach": 4, "card": 2},
    }
    assert "**Settled by:** bank" in read(folder, "evidence_questions.md")
    # the checked claim not read again teaches only: a key on it is marked for the examiner
    assert out["keys_not_signed"] == 1


def test_a_bank_claim_read_again_and_confirmed_may_carry_the_key(tmp_path):
    """Issue #422: a checked bank claim this round reads again and confirms is a later session's
    agreeing reading: the key rests on it with nothing marked; read differently, it is sent back."""
    again = dict(bank("b1", "checked"), reread=True, reread_why="drawn")
    again["if_confirmed"] = {"key": True, "teach": True, "card": True, "why": []}
    folder = folder_with(tmp_path, [again], plan_claims=[again])
    os.remove(os.path.join(folder, "claims_questions.jsonl"))
    assert cme.checks_inputs(folder, "sealed_questions.md") == 1
    write(folder, "claims_verdicts_questions.jsonl", jsonl([{"id": "b1", "verdict": "confirmed"}]))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    out = cme.checks_compose(folder, {}, "2026-12-13")
    assert out["keys_not_signed"] == 0 and out["findings"] == {} and out["send_back"] is False
    assert out["bank_claims"]["confirmed"] == 1 and out["bank_claims"]["reread"] == 1
    write(
        folder,
        "claims_verdicts_questions.jsonl",
        jsonl([{"id": "b1", "verdict": "changed", "says": "monthly"}]),
    )
    out = cme.checks_compose(folder, {}, "2026-12-13")
    assert out["send_back"] is True and out["bank_claims"]["disputed"] == 1


@pytest.mark.parametrize("standing", ["checked", "contested", "corroborated"])
def test_a_key_on_a_bank_claim_whose_page_could_not_be_read_again_is_marked(tmp_path, standing):
    """The author wrote the key on the claim for what `if_confirmed` allowed; its page cannot be
    reached, so nothing was confirmed and the claim may do what the bank says: checked or
    contested, no key. The draft said only that the claim was not verified. A corroborated claim
    carries a key without this round's reading."""
    again = dict(bank("b1", standing), reread=True, reread_why="drawn")
    again["if_confirmed"] = {"key": True, "teach": True, "card": True, "why": []}
    folder = folder_with(tmp_path, [again], plan_claims=[again], card_claims=("b1",))
    write(
        folder,
        "claims_verdicts_questions.jsonl",
        jsonl([{"id": "b1", "verdict": "unreachable", "tried": "the page; a DOI"}]),
    )
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    out = cme.checks_compose(folder, {}, "2026-12-13")
    marked = standing != "corroborated"
    assert out["keys_not_signed"] == int(marked)
    assert out["findings"] == ({"teach_only_key": 1} if marked else {})
    assert out["send_back"] is False and out["bank_claims"]["unreachable"] == 1
    text = read(folder, "evidence_questions.md")
    flags = " ".join(cme.checks_flags(text)["Q1 model"])
    assert "not verified" in flags
    assert ("expert opinion, not yet signed" in flags) is marked
    assert (cme.UNREACHED_WHY in flags) is marked
    assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "dropped"


def test_nothing_to_read_writes_the_empty_verdict_file_and_starts_no_claims_checker(tmp_path):
    plan = [bank("b1", "corroborated")]
    folder = folder_with(tmp_path, plan, plan_claims=plan)
    os.remove(os.path.join(folder, "claims_questions.jsonl"))
    assert cme.checks_inputs(folder, "sealed_questions.md") == 0
    assert cme.checks_missing(folder, "sealed_questions.md") == ["solver", "item"]
    assert os.path.isfile(os.path.join(folder, "claims_verdicts_questions.jsonl"))


def test_a_key_on_a_dose_not_signed_is_marked_and_its_card_not_released(tmp_path):
    dose = claim("qc1", kind="dose")
    folder = folder_with(tmp_path, [dose, claim("qc2")], card_claims=("qc1", "qc2"))
    write(
        folder,
        "claims_verdicts_questions.jsonl",
        jsonl([{"id": i, "verdict": "confirmed"} for i in ("qc1", "qc2")]),
    )
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    out = cme.checks_compose(folder, {}, "2026-12-13")
    assert out["keys_not_signed"] == 1 and out["findings"] == {"teach_only_key": 1}
    assert out["send_back"] is False  # kept, marked for the examiner
    text = read(folder, "evidence_questions.md")
    flags = cme.checks_flags(text)
    assert "expert opinion, not yet signed" in flags["Q1 model"][0]
    # #711: held back for the signature alone, the card waits, under the id the bank will hold
    # the round's claim by, with its point (the sub-topic its signature is read from)
    waiting = cme.card_verdict(text, "widget/tuning/0")
    assert waiting["verdict"] == "waiting" and "Widget society" in waiting["source"]
    assert waiting["claims"] == ["%s@WID-01a" % cme.checks_claim_id(dose)]
    # every claim of the card the bank will hold (this card cites qc1 alone), gated again when
    # the card is released
    assert waiting["all"] == waiting["claims"]
    assert waiting["date"] == "2025"
    verified = cme.card_verdict(text, "widget/tuning/1")
    assert verified["verdict"] == "verified" and "Widget society" in verified["source"]
    assert verified["date"] == "2025"


def alike(*pair):
    """Two bank claims that a reader judged to state one fact, from documents shown to be
    independent (#796): what each then says of its document, and of the other."""
    for one, two, author in ((pair[0], pair[1], "Berg A"), (pair[1], pair[0], "Dahl C")):
        judged = {"round": "ab" * 8, "date": "2026-12-20", "counts": True}
        one.update(
            source=dict(one["source"], title="Widgets, by " + author),
            authors=[author],
            ids=["doi:10.1000/" + one["id"]],
            rests_on=[],
            same_fact=[dict(judged, claim=two["id"], point=two["point"])],
        )
    return list(pair)


def compose_one_card(tmp_path, claims, verdicts=None, plan_claims=(), readings=None, **how):
    """A part whose first card rests on the first of `claims` (qc2, a plain one, carries the
    second card), every claim confirmed unless `verdicts` says otherwise, by a second reading that
    agrees unless `readings` ({id: fields of its verdict line}) says otherwise: the evidence text."""
    tmp_path.mkdir()
    how.setdefault("forms", forms_of(plan_claims))  # an earlier round has read the bank's alike
    how.setdefault("kept", {c["id"]: reading_of(c) for c in plan_claims})
    folder = folder_with(
        tmp_path,
        [with_form(c) if c["id"].startswith("qc") else c for c in claims] + [claim("qc2")],
        card_claims=(claims[0]["id"], "qc2"),
        plan_claims=plan_claims,
    )
    if cme.claim_needs_signature(claims[0]):  # a card on a figure says its claim's, no other (#840)
        kit = read(folder, "kit_questions.md")
        said = "cloze: " + re.sub(r"^(\S+)", r"{{c1::\1}}", claims[0]["statement"])
        kit = kit.replace("cloze: Widgets are tuned {{c1::by hand}}.", said, 1)
        write(folder, "kit_questions.md", kit)
    new = [c for c in claims + [claim("qc2")] if c["id"].startswith("qc")]
    verdicts = dict({c["id"]: "confirmed" for c in new}, **(verdicts or {}))
    by_id = {c["id"]: c for c in new + list(claims) + list(plan_claims)}
    rows = [
        dict(verdict_line(by_id[i], v), **(readings or {}).get(i, {})) for i, v in verdicts.items()
    ]
    for r in rows:
        if r["verdict"] != "confirmed":
            r["says"] = "the page says widgets are tuned once a month"
    write(folder, "claims_verdicts_questions.jsonl", jsonl(rows))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    cme.checks_compose(folder, {}, "2026-12-13", **how)
    return read(folder, "evidence_questions.md")


def test_a_card_waits_only_for_a_signature_never_for_more(tmp_path):
    """#711: a card waits only when signing its claim alone would release it. A tier 3 dose with
    no second source is dropped, named by the card's own reason (not the key's tier 3 rule); a
    library claim, which the bank never holds, is dropped; a bank dose corroborated waits under
    its bank id; a bank dose under an open dispute is dropped."""
    text = compose_one_card(tmp_path / "a", [claim("qc1", kind="dose", tier=3)])
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "dropped" and "second, independent source" in v["reason"]
    own = [claim("qc1", kind="dose", origin="library")]
    text = compose_one_card(tmp_path / "b", own, signed_only=True)
    assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "dropped"
    text = compose_one_card(tmp_path / "b2", own)  # no signature required, two readings (#840)
    assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "verified"
    text = compose_one_card(tmp_path / "b3", own, readings={"qc1": {"reading": None}})
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "dropped" and "second reading" in v["reason"]
    unsigned = "a dose or threshold is keyed and carded only once a physician has signed it"
    b1 = bank("b1", "corroborated", kind="dose")
    b1["uses"] = {"key": False, "teach": True, "card": False, "why": [unsigned]}
    text = compose_one_card(tmp_path / "c", [b1], plan_claims=[b1])
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "waiting" and v["claims"] == ["b1@WID-01a"]
    # an open dispute reaches the round only in the claim's `uses`: the card does not wait
    disputed = dict(b1, uses=dict(b1["uses"], why=[unsigned, "open dispute"]))
    text = compose_one_card(tmp_path / "d", [disputed], plan_claims=[disputed])
    assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "dropped"
    text = compose_one_card(tmp_path / "e", [b1], verdicts={"b1": "changed"}, plan_claims=[b1])
    assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "dropped"
    # a tier 3 bank dose whose only second source is this round's own new claim: the bank (and
    # so the owner's signature) does not count that twin, so the card does not wait (#729 review)
    lone = "a dose from a review article needs a second, independent source"
    t3 = bank("b1", "corroborated", kind="dose", tier=3, fact="widget tuning interval")
    t3["uses"] = {
        "key": False,
        "teach": False,
        "card": False,
        "why": [lone, unsigned, cme.CLAIM_KEY_ONLY_WHY],
    }
    twin = claim(
        "qc3",
        kind="dose",
        fact="widget tuning interval",
        url="https://example.org/other",
        source={"title": "Another widget text", "body": "Widget guild", "year": 2025},
    )
    text = compose_one_card(tmp_path / "f", [t3, twin], plan_claims=[t3])
    assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "dropped"
    # the same bank dose with a twin in the bank: the plan says only the signature lacks
    t3["uses"] = dict(t3["uses"], teach=True, why=[unsigned, cme.CLAIM_KEY_ONLY_WHY])
    t3["statement"] = "Widgets are tuned 5 times."
    b9 = bank("b9", "corroborated", kind="dose", tier=3, statement=t3["statement"])
    plan = alike(t3, b9)
    text = compose_one_card(tmp_path / "g", [t3, twin], plan_claims=plan)
    assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "waiting"
    # the twin is not at hand (#796): nobody can say here how it stands, so the card does not wait
    text = compose_one_card(tmp_path / "h", [t3, twin], plan_claims=[t3])
    assert cme.card_verdict(text, "widget/tuning/0")["verdict"] == "dropped"


def test_a_tier_3_key_without_a_second_source_is_marked(tmp_path):
    folder = folder_with(tmp_path, [claim("qc1", tier=3)])
    write(folder, "claims_verdicts_questions.jsonl", jsonl([{"id": "qc1", "verdict": "confirmed"}]))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    assert cme.checks_compose(folder, {}, "2026-12-13")["keys_not_signed"] == 1


def test_a_claim_id_where_the_learner_reads_is_found_by_the_engine(tmp_path):
    folder = folder_with(tmp_path, [claim("qc1")])
    text = read(folder, "sealed_questions.md").replace("A widget hums.", "A widget hums (qc1).")
    write(folder, "sealed_questions.md", text)
    write(folder, "claims_verdicts_questions.jsonl", jsonl([{"id": "qc1", "verdict": "confirmed"}]))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    out = cme.checks_compose(folder, {}, "2026-12-13")
    assert out["findings"] == {"id_leak": 1} and out["send_back"] is True


def test_a_helpers_text_never_closes_the_examiners_comment(tmp_path):
    folder = folder_with(tmp_path, [claim("qc1")])
    write(folder, "claims_verdicts_questions.jsonl", jsonl([{"id": "qc1", "verdict": "confirmed"}]))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    bad = {
        "kind": "unsupported",
        "item": "Q1",
        "block": "Q1 model",
        "sentence": "x --> <!-- y",
        "note": "a | b",
    }
    write(folder, "item_check_questions.jsonl", jsonl([bad, {"end": True}]))
    cme.checks_compose(folder, {}, "2026-12-13")
    line = cme.checks_flags(read(folder, "evidence_questions.md"))["Q1 model"][0]
    assert line.count("-->") == 1 and line.count("<!--") == 1


# ---------------------------------------------------------------- turn --prepare


def drafted(tmp_path, **config):
    w = Learner(tmp_path / "w").setup(tmp_path, config=dict({"claims_first": True}, **config))
    turn(w, "--store", w.store())  # a bank in a folder store: nothing to bring first (ADR 0044)
    o = turn(w)  # no bank file came: the author, Parts all (no split with claims first)
    assert (
        roles(o["next"]) == [("author", True, None)]
        and "Parts: all" in o["next"]["helpers"][0]["brief"]
    )
    w.draft()
    cited_round(w.p("next"))
    for name in os.listdir(w.p("next")):
        if name.startswith("tag_checks_"):  # the round's tags: current
            tags = [
                x[2:].split(" — ")[0]
                for x in read(w.p("next"), name).splitlines()
                if x.startswith("- ")
            ]
            write(
                w.p("next"),
                name.replace("_checks_", "_results_"),
                "".join(
                    "Tag: %s | current | - | https://example.org | checked\n" % t for t in tags
                ),
            )
    return w


def test_turn_prepare_starts_one_checker_for_the_whole_round(tmp_path):
    """Issue #452: one checker (blind solve first, then the claims of all parts in one batch, then
    the items) in place of a claims checker, a solver and an item checker a part."""
    w = drafted(tmp_path)
    o = turn(w)
    assert o["phase"] == "prepare_checking"
    assert roles(o["next"]) == [("checker", True, None)]
    brief = o["next"]["helpers"][0]["brief"]
    assert "round_check.md" in brief
    for part in ("questions", "case"):
        assert "Part %s: solve %s" % (part, w.p("next", "stems_%s.md" % part)) in brief
        assert "claims %s" % w.p("next", "claims_to_check_%s.jsonl" % part) in brief
        assert "item (folder %s)" % w.p("next") in brief
    # the blind solve is listed before the claims and the items of its part
    q = brief.index("Part questions")
    assert brief.index("solve", q) < brief.index("claims", q) < brief.index("item", q)
    assert "SEALED" not in json.dumps(o) and "widget" not in json.dumps(o).lower()


def test_turn_prepare_sends_back_once_then_publishes_with_the_findings(tmp_path):
    w = drafted(tmp_path)
    turn(w)
    checks(w.p("next"), **FAULTS)
    o = turn(w)  # finish-prepare: sent back to the author, claims-first brief
    assert o["phase"] == "prepare_revising"
    assert roles(o["next"]) == [("author", True, None)]
    assert "author_claims.md" in o["next"]["helpers"][0]["brief"]
    assert "Parts: revise" in o["next"]["helpers"][0]["brief"]
    # issue #496: the claims-first author fetches its pages, so it starts as the type that can
    assert o["next"]["helpers"][0]["agent"] == "clinical-cme:cme-author-claims"
    mended(w.p("next"))
    o = turn(w)  # the author is done: the round is checked again, never sent back again
    assert o["phase"] == "prepare_revising"
    assert roles(o["next"]) == [("checker", True, None)]  # no new claim, same stems: items only
    brief = o["next"]["helpers"][0]["brief"]
    # the questions, the case and the Under the hood explanation
    assert "solve" not in brief and "claims " not in brief and brief.count("item (folder") == 2
    assert "not sent back again" in o["next"]["fix"][0]
    assert turn(w)["phase"] == "prepare_revising"  # not done yet: the same helpers again
    rechecked(w.p("next"))
    o = turn(w)
    assert o["phase"] == "prepared" and o["next"]["result"]["stashed"] is True
    assert o["next"]["result"]["checks"]["findings"] == {}  # the first pass's are not shown
    assert "widget" not in json.dumps(o).lower()


def test_a_check_not_whole_at_finishing_starts_its_helper_again(tmp_path):
    w = drafted(tmp_path)
    turn(w)
    checks(w.p("next"))
    write(w.p("next"), "item_check_case.jsonl", "")  # stopped before its end line
    o = turn(w)
    assert o["phase"] == "prepare_checking"
    assert roles(o["next"]) == [("checker", True, None)]
    brief = o["next"]["helpers"][0]["brief"]
    assert "Part case: item" in brief and "Part questions" not in brief


def test_a_claim_added_in_the_revision_does_not_lose_the_checks_at_turn(tmp_path):
    w = drafted(tmp_path)
    turn(w)
    checks(w.p("next"), **FAULTS)
    assert turn(w)["phase"] == "prepare_revising"
    write(w.p("next"), "claims_questions.jsonl", jsonl([claim("qc1"), claim("qc2"), claim("qc3")]))
    mended(w.p("next"))
    o = turn(w)  # the re-check, one checker: the claims of the questions (qc3), both items
    assert roles(o["next"]) == [("checker", True, None)]
    brief = o["next"]["helpers"][0]["brief"]
    assert "Part questions: claims" in brief and brief.count("item (folder") == 2
    rechecked(w.p("next"))
    o = turn(w)  # finish-prepare --revised, with the three checks' files (never --no-evidence)
    result = o["next"]["result"]
    assert o["phase"] == "prepared" and result["stashed"] is True
    assert result["evidence"] != "not checked"
    assert result["checks"]["claims"]["not verified"] == 0


def test_the_draft_reads_an_evidence_file_the_checker_wrote_at_the_session_in_its_shape(on):
    # claims first, but no checks ahead (no helpers): the evidence checker wrote the file later
    checker = (
        "### 1. Widgets are tuned weekly.\n**Status:** contradicted\n**Blocks:** Q2 model\n\n"
        "Checked: 2026-12-13, 1 claims, 0 not verified\nKeys contradicted: 0\n"
    )
    write(on.p("next"), "evidence_questions.md", checker)
    _, flags, _ = cme._draft_blocks(on.p("next"), True, False, {"Q1", "Q2", "Q3"}, cited=True)
    assert flags["Q2 model"] == [("1", "contradicted")]


def test_the_case_stems_hold_the_results_bank_without_naming_the_decisive_test(on):
    folder = on.p("next")
    sealed = read(folder, "sealed_case.md")
    sealed += "<!-- bank -->\nWidget hum: loud.\nAdd if not ordered: spectrum test; with: dial\n<!-- /bank -->\n"
    write(folder, "sealed_case.md", sealed)
    cme.checks_inputs(folder, "sealed_case.md")
    stems = read(folder, "stems_case.md")
    assert "Widget hum: loud." in stems and "spectrum test" not in stems
    assert "SEALED KEY" not in stems and "cc1" not in stems


def test_an_overstated_claim_sends_the_round_back_once(on):
    checks(on.p("next"), verdicts={"qc2": "overstated"})
    _, out = on.finish()
    assert out["revise"] is True and out["checks"]["claims"]["overstated"] == 1
    rechecked(on.p("next"))
    _, out = on.finish("--revised")
    assert out["stashed"] is True


def test_a_cut_leaves_no_empty_list_mark_and_counts_once_when_run_again(on):
    folder = on.p("next")
    taught(
        folder,
        "Widgets hum when cold [qc1].\n- Widgets always rattle [qc1].\n1. Oil is best [qc1].",
    )
    claims = on_facts(folder)
    checks(folder, verdicts={"qc2": "changed"})
    on.finish()
    rechecked(
        folder,
        findings={
            "questions": [
                finding("unsupported", "Q1 teach", "Widgets always rattle [qc1]."),
                finding("overstated", "Q1 teach", "Oil is best."),
            ]
        },
    )
    sealed = "sealed_questions.md"
    cut, kept = cme.checks_cut(folder, sealed, claims)
    assert len(cut) == 2 and kept == 0
    block = re.search(
        r"<!-- block: Q1 teach -->\n(.*?)<!-- /block -->", read(folder, "kit_questions.md"), re.S
    ).group(1)
    assert block.strip() == "Widgets hum when cold [qc1]."  # no "-" or "1." left behind
    # a second run (a `finish-prepare --revised` stopped after the cut): the same two, still cut
    assert cme.checks_cut(folder, sealed, claims) == (cut, 0)
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["checks"]["cut"] == 2
    assert out["checks"]["findings"] == {}


def test_every_helper_names_the_plugin_s_own_agent_type(tmp_path):
    """Issue #452: a helper is started as the plugin's own agent type, which carries only the tools
    its job needs (a general-purpose helper's start-up is mostly the session's whole tool list)."""
    w = drafted(tmp_path)
    o = turn(w)
    assert {h["agent"] for h in o["next"]["helpers"]} == {"clinical-cme:cme-checker"}
    here = os.path.dirname(os.path.abspath(__file__))
    agents = os.path.join(here, "..", "plugins", "clinical-cme", "agents")
    for name, tools in (
        ("cme-author", "Read, Write, Edit, Bash"),
        ("cme-author-claims", "Read, Write, Edit, Bash, WebSearch"),  # #601: no WebFetch
        ("cme-checker", "Read, Write, Edit, Bash, WebSearch"),
    ):
        with open(os.path.join(agents, name + ".md"), encoding="utf-8") as fh:
            head = fh.read().split("---")[1]
        assert "name: %s\n" % name in head and "tools: %s\n" % tools in head


def test_a_key_on_the_rounds_own_claim_whose_page_could_not_be_read_is_marked(tmp_path):
    """Nobody but its author has read the page, so the key rests on what no check confirmed; the
    round went on without a mark on it, as only a bank claim's got one."""
    folder = folder_with(tmp_path, [claim("qc1")])
    row = {"id": "qc1", "verdict": "unreachable", "tried": "the page; a DOI"}
    write(folder, "claims_verdicts_questions.jsonl", jsonl([row]))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    out = cme.checks_compose(folder, {}, "2026-12-13")
    assert out["keys_not_signed"] == 1 and out["findings"] == {"teach_only_key": 1}
    assert out["send_back"] is False
    flags = " ".join(cme.checks_flags(read(folder, "evidence_questions.md"))["Q1 model"])
    assert flags.count(cme.UNREACHED_WHY) == 1
