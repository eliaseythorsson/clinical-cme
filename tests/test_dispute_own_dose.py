# SPDX-License-Identifier: MIT
"""Issue #905: a dose that a round brought itself, and that the learner showed to be wrong at the end of
it, is never called agreed by a later round. The examiner names the claim by the author's id (`qc2`); the
bank knows it by another, so the dispute is filed under that one, wherever the bank lies: on the page, in a
folder, in a repository.

Two rounds run whole, by the real commands on a made-up blueprint and made-up claims (widgets): the first
brings the dose, read alike by two, and is closed with the dispute; the second is planned on the same
sub-topic, and its helpers find the dose good. Only what is printed, written and published is read."""

import json
import os
import re

import pytest

import examples
import test_signing_start
from examples import cme
from second_reading import verdict_line, with_form
from test_card_facts import card
from test_claims_checks import checks, cited_round, read, write
from test_claims_out import given, verdicts
from test_claims_submit import PLAYED_DAY, save, write_round
from test_deck_signing import SINCE
from test_finish_prepare import DAY
from test_live_findings import close, close_doc, played
from test_own_bank import Page, bring, hub, on_github, wid  # noqa: F401 - hub is a fixture
from test_signing_page import DOSE, dose_round, keyed
from test_signing_start import USE, close_page, new_learner, shown

DOSE_CLAIM = wid("qc2", kind="dose", statement=DOSE)
DOSE_ID = cme.checks_claim_id(DOSE_CLAIM)
SID = cme.claim_subtopic(DOSE_CLAIM["point"])
SECOND_DAY = "2026-11-25"
WIDGETS = {
    "RHEUM": {
        "name": "Widgets",
        "weight": 1.0,
        "topics": {
            "RHEUM-01": "Oil",
            "RHEUM-02": "Tuning",
            "RHEUM-03": "Falls",
            "RHEUM-04": "Paint",
        },
        "subtopics": {
            "RHEUM-01": {SID: {"label": "Widget oil", "points": ["Oiling", "Tuning", "Doses"]}}
        },
    }
}


class Folder:
    """A learner whose record is kept in a folder, with the steps of test_own_bank's Page."""

    def __init__(self, _, nxt):
        self.nxt = nxt

    def open(self, *more, day=DAY):
        self.nxt.forget_job()
        return self.nxt.run_json(
            *("--today", day, *(more or ("open",)), "--work", self.nxt.path),
            *("--store", self.nxt.store()),
        )

    def publish(self):
        self.nxt.publish()

    def json(self, rel):
        return self.nxt.read_json("store", *rel.split("/"))


class Rounds:
    """The two rounds of one learner, whose bank lies in `place`."""

    def __init__(self, tmp_path, monkeypatch, place, hub):
        path = tmp_path / "widgets.json"
        path.write_text(json.dumps(WIDGETS))
        monkeypatch.setattr(test_signing_start, "BLUEPRINT", str(path))
        keyed(monkeypatch)
        shorts = examples.round_for

        def round_for(st, plan):
            rnd = shorts(st, plan)
            for item in rnd["items"]:
                item.setdefault("key", "case")
            return rnd

        monkeypatch.setattr(examples, "round_for", round_for)
        self.place, self.hub, paged = place, hub, place != "folder"
        signed = ("--signing", SINCE) if paged else ()
        self.deck = ("--deck", '{"summary": null}') if paged else ()
        self.w, _ = new_learner(tmp_path, *signed, page=paged)
        self.at = (Page if paged else Folder)(tmp_path, self.w)
        if place == "repository":
            self.at.open()
            on_github(self.w, hub)
            self.at.publish()

    def state(self):
        return self.at.json("data/state.json")

    def published(self, out):
        """What a step wrote is published and, for a repository, sent on."""
        self.at.publish()
        if self.place == "repository" and "bank" in out:
            code, said, _ = self.hub.sh(out["bank"]["run"])
            assert code == 0 and said[0]["ok"] is True and said[0]["left"] == 0
        return out

    def prepare(self, day, write_it):
        """The next round, planned, written over the claims its plan was really given, and stashed."""
        w = self.w
        self.at.open(day=day)
        w.run("--today", day, "prepare", "--work", w.path)
        asked = w.run_json("claims", "--work", w.path)
        bring(self.at, asked["read"])
        if asked["run"]:
            assert self.hub.sh(asked["run"])[0] == 0
        assert w.run_json("claims", "--work", w.path, "--fetched")["bank"] in ("ok", "empty")
        plan = w.read_json("next", "plan.json")
        assert any(cme.claims_item_subtopic(it) == SID for it in plan["items"])
        for name, text in examples.sealed_files(w.read_ledger(), plan).items():
            text = re.sub(r"(?m)^(topic: RHEUM-01\n)", r"\1subtopic: %s\n" % SID, text)
            w.write(os.path.join("next", name), text)
        write_it(w)
        out = w.finish()[1]
        assert out["stashed"] is True
        self.at.publish()
        return out

    def play(self, day, *changes):
        """The prepared round played, saved and closed with `changes`: what the two steps printed."""
        assert self.at.open("start", day=day)["prepared"]["used"] is True
        saved = self.published(save(self.w)[1])
        return saved, self.published(close_page(self.w, *self.deck, changes=changes))

    def bank(self, rel):
        """The rows of one file of the bank, where it lies."""
        if self.place == "repository":
            return self.hub.rows(rel)
        name = cme.bank_part_path(cme.bank_rel_part(rel))
        return [json.loads(x) for x in self.at.json(name)["files"][rel].splitlines()]


def dose_brought(w):
    """The first round's author writes the dose; the checker's reading is the same."""
    dose_round(w, write_round(w, "ALPHA"), "widgetol/adults/dose", "5 mg", True)
    w.write("work.json", dict(w.read_json("work.json"), engine_files={}))  # a plan of its own


def dose_again(anew):
    """The second round: its case rests a key and a card on the dose, by the bank's id or (`anew`) as a
    claim that its author wrote himself, word for word. The checker confirms all that it is given."""

    def write_it(w):
        folder, cid = w.p("next"), "cc2" if anew else DOSE_ID
        cited_round(folder)
        checks(folder)
        case = [wid("cc1", statement="BRAVO widgets are blue.")]
        case += [with_form(dict(DOSE_CLAIM, id=cid))] if anew else []
        questions = [wid("qc1", statement="BRAVO widgets are flat.")]
        questions += [wid("qc2", statement="BRAVO widgets are round.")]
        given(folder, questions, case)
        sealed = read(folder, "sealed_case.md")
        assert "Retune it [cc1]." in sealed
        said = "%s [%s]." % (DOSE.rstrip("."), cid)
        write(folder, "sealed_case.md", sealed.replace("Retune it [cc1].", said))
        how = "Give widgetol 5 mg {{c1::once daily}} to adults."
        often = card("case", "widgetol/adults/often", topic="RHEUM-01", claims=cid, cloze=how)
        write(folder, "kit_case.md", read(folder, "kit_case.md").rstrip("\n") + "\n\n" + often)
        for part in ("questions", "case"):
            given_to_check = cme.checks_lines(w.p("next", "claims_to_check_%s.jsonl" % part))
            verdicts(folder, part, [verdict_line(c) for c in given_to_check])

    return write_it


def dispute(claim="qc2", outcome="learner_right"):
    return {
        "item": "Q2",
        "topic": "RHEUM-01",
        "from": 3,
        "to": 4,
        "claim": claim,
        "outcome": outcome,
    }


def in_use(st):
    return [c["id"] for c in cme.claims_in_use(st)]


@pytest.mark.parametrize(
    "place, anew", [("page", False), ("folder", False), ("repository", False), ("page", True)]
)
def test_a_dose_shown_to_be_wrong_is_not_agreed_by_the_next_round(
    tmp_path, monkeypatch, hub, place, anew
):
    r = Rounds(tmp_path, monkeypatch, place, hub)
    r.prepare(DAY, dose_brought)
    saved, closed = r.play(PLAYED_DAY, dispute())
    assert saved["cards"]["released"] == 1  # two helpers agreed: it was in use
    assert closed["for_bank"]["disputed"] == 1 and "left_out" not in closed["for_bank"]
    assert "to_sign" not in closed and in_use(r.state()) == []

    out = r.prepare(SECOND_DAY, dose_again(anew))
    (row,) = [c for c in r.bank(cme.bank_path(SID)) if c["id"] == DOSE_ID]
    assert row["standing"] == "contested"
    (filed,) = r.bank(cme.BANK_DISPUTED)
    assert (filed["claim"], filed["point"]) == (DOSE_ID, DOSE_CLAIM["point"])
    assert filed["outcome"] == "learner_right" and filed["date"] == PLAYED_DAY
    # its helpers found it good all the same: neither the key nor the card may rest on it
    assert out["checks"]["keys_not_signed"] == 1
    told = out["cards"]["evidence_case.md"]
    assert (told["verified"], told["waiting"]) == (0, 1)
    assert "doubt" in r.state()["cards_unsigned"][0]  # and the first round's card is set aside

    saved, closed = r.play(SECOND_DAY)
    assert saved["cards"].get("released", 0) == 0 and saved["cards"]["waiting"] == 1
    st = r.state()
    assert in_use(st) == [] and DOSE_ID not in cme.signing_texts(st)
    assert "in_use" not in closed.get("to_sign", {}) or closed["to_sign"]["in_use"] == 0
    if place == "page":
        assert USE not in shown(tmp_path, r.at, SECOND_DAY)


@pytest.mark.parametrize("anew", [False, True])
def test_the_same_dose_with_the_grade_upheld_is_agreed_by_the_next_round(
    tmp_path, monkeypatch, hub, anew
):
    """What the test above would miss if its second round could not use the dose at all."""
    r = Rounds(tmp_path, monkeypatch, "page", hub)
    r.prepare(DAY, dose_brought)
    _, closed = r.play(PLAYED_DAY, dispute(outcome="upheld"))
    assert "for_bank" not in closed and in_use(r.state()) == [DOSE_ID]
    out = r.prepare(SECOND_DAY, dose_again(anew))
    assert out["checks"]["keys_not_signed"] == 0
    assert out["cards"]["evidence_case.md"]["verified"] == 1
    saved, closed = r.play(SECOND_DAY)
    assert saved["cards"]["released"] == 1 and closed["to_sign"]["in_use"] == 1
    assert in_use(r.state()) == [DOSE_ID]


# ---------------------------------------------------------------- what the close files


@pytest.mark.parametrize("outcome", ["learner_right", "both_defensible"])
@pytest.mark.parametrize("part, name", [("ALPHA widgets", "qc2"), ("ALPHA CASE", "cc1")])
def test_a_rounds_own_claim_is_filed_by_the_id_and_point_the_save_gave_it(
    tmp_path, part, name, outcome
):
    nxt = played(tmp_path)
    saved = nxt.read_json(cme.CLAIMS_SUBMISSION_FILE)
    mine = [c for c in saved["claims"] if c["statement"].startswith(part)][-1]
    out, _ = close(nxt, grade_changes=[dispute(name, outcome), dispute(mine["id"], outcome)])
    assert out["for_bank"] == {"readings": 0, "findings": 0, "disputed": 1}  # named twice: once
    doc, text = close_doc(nxt)
    (row,) = doc["disputed"]
    assert row == {
        "claim": mine["id"],
        "point": mine["point"],
        "round": saved["round"],
        "date": PLAYED_DAY,
        "outcome": outcome,
    }
    assert '"%s"' % name not in text and mine["statement"] not in text
    close(nxt, grade_changes=[dispute(name, outcome)])  # run again: the same document
    assert close_doc(nxt)[0] == doc


def test_an_upheld_grade_and_a_claim_the_round_does_not_know_file_nothing(tmp_path):
    nxt = played(tmp_path)
    out, _ = close(nxt, grade_changes=[dispute(outcome="upheld")])
    assert "for_bank" not in out and close_doc(nxt)[0] is None
    changes = [dispute("qc9"), dispute(["qc2"]), dispute("qc1")]
    out, _ = close(nxt, grade_changes=changes)
    assert (
        out["for_bank"]["disputed"] == 1
    )  # one that cannot be told is counted, and stops no other
    assert out["for_bank"]["left_out"] == {"not_this_rounds": 2}
