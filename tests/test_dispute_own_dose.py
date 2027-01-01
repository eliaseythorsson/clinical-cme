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
from test_claims_plan import bank_file
from test_claims_submit import PLAYED_DAY, save, write_round
from test_deck_signing import SINCE
from test_finish_prepare import DAY
from test_live_findings import close, close_doc, finding, played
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
    """The two rounds of one learner, whose bank lies in `place` and holds `rows` already (a folder)."""

    def __init__(self, tmp_path, monkeypatch, place, hub=None, rows=()):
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
        if rows:
            bank_file(self.w, SID, rows)

    def state(self):
        return self.at.json("data/state.json")

    def published(self, out):
        """What a step wrote is published and, for a repository, sent on."""
        self.at.publish()
        if self.place == "repository" and "bank" in out:
            code, said, _ = self.hub.sh(out["bank"]["run"])
            assert code == 0 and said[0]["ok"] is True and said[0]["left"] == 0
        return out

    def fetch(self, day):
        """The next round planned, and the bank read for it."""
        w = self.w
        self.at.open(day=day)
        w.run("--today", day, "prepare", "--work", w.path)
        asked = w.run_json("claims", "--work", w.path)
        bring(self.at, asked["read"])
        if asked["run"]:
            assert self.hub.sh(asked["run"])[0] == 0
        assert w.run_json("claims", "--work", w.path, "--fetched")["bank"] in ("ok", "empty")

    def prepare(self, day, write_it):
        """The next round, planned, written over the claims its plan was really given, and stashed."""
        self.fetch(day)
        w = self.w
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

    def save(self, day):
        """The prepared round played and saved: what the save printed."""
        assert self.at.open("start", day=day)["prepared"]["used"] is True
        return self.published(save(self.w)[1])

    def close(self, *changes):
        return self.published(close_page(self.w, *self.deck, changes=changes))

    def play(self, day, *changes):
        """The prepared round played, saved and closed with `changes`: what the two steps printed."""
        return self.save(day), self.close(*changes)

    def later(self, sid):
        """Another conversation, which has read the store and the file of round `sid`."""
        self.at.open(day=PLAYED_DAY)
        rel = "data/sessions/%s.json" % sid
        if self.place != "folder":
            os.makedirs(self.w.store("data", "sessions"), exist_ok=True)
            self.at.read(rel, self.w.store("data", "sessions", sid + ".json"))
        assert not os.path.exists(self.w.p(cme.ROUND_CLAIMS_FILE))
        return self.at.json(rel)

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
        topic = sealed.split("topic: ", 1)[1].split()[0]
        often = card("case", "widgetol/adults/often", topic=topic, claims=cid, cloze=how)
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
        "fault": "claim",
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
    assert_the_next_round_leaves_it_alone(r, tmp_path, anew)


def assert_the_next_round_leaves_it_alone(r, tmp_path, anew=False):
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
    if r.place == "page":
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


# ---------------------------------------------------------------- a claim the bank does not offer


def crowd(n):
    """`n` claims of the sub-topic, the first three contested and nearer to its points than the dose."""
    rows = []
    for k in range(n):
        said = "Oiling, tuning and doses of widget %s." % chr(97 + k)
        rows.append(wid("lib-1-%016x" % (0x100 + k), statement=said, kind="mechanism"))
        rows[-1]["standing"] = "contested" if k < 3 else "checked"
    return rows


def test_a_disputed_dose_that_a_large_subtopic_leaves_out_of_the_offer_is_known_when_written_anew(
    tmp_path, monkeypatch
):
    r = Rounds(tmp_path, monkeypatch, "folder", rows=crowd(24))
    r.prepare(DAY, dose_brought)
    r.play(PLAYED_DAY, dispute())
    seen = {}

    def written(w):
        seen["offered"] = cme.checks_bank_claims(w.p("next"))
        dose_again(True)(w)

    out = r.prepare(SECOND_DAY, written)
    assert len(seen["offered"]) == 20 and DOSE_ID not in seen["offered"]
    assert out["checks"]["keys_not_signed"] == 1
    assert out["cards"]["evidence_case.md"]["verified"] == 0
    assert r.save(SECOND_DAY)["cards"].get("released", 0) == 0


@pytest.mark.parametrize("standing", ["withdrawn", "contested"])
def test_a_dose_the_bank_holds_in_doubt_or_rejected_is_no_new_claim_of_an_authors(
    tmp_path, monkeypatch, standing
):
    rows = [dict(DOSE_CLAIM, id=DOSE_ID, standing=standing)]
    r = Rounds(tmp_path, monkeypatch, "folder", rows=rows)

    def written(w):
        assert w.read_json("next", cme.CLAIMS_DOUBT_FILE) == {DOSE_ID: standing}
        dose_again(True)(w)

    out = r.prepare(DAY, written)
    told = out["cards"]["evidence_case.md"]
    # a contested dose waits for a signature; a rejected one is never used again, whatever is signed
    assert (told["verified"], told["waiting"]) == (0, int(standing == "contested"))
    assert out["checks"]["keys_not_signed"] + out["checks"]["findings"].get("teach_only_key", 0)


@pytest.mark.parametrize(
    "state, kind, may",
    [
        ("contested", "dose", (False, True, False)),
        ("contested", "mechanism", (True, True, True)),  # read again in this round, and confirmed
        ("disputed", "mechanism", (False, True, False)),
        ("withdrawn", "mechanism", (False, False, False)),
        ("withdrawn", "dose", (False, False, False)),
        (None, "dose", (True, True, True)),
    ],
)
def test_what_a_claim_written_anew_may_do_by_what_the_bank_says_of_it(state, kind, may):
    said = DOSE if kind == "dose" else "Widgets are blue."  # no figure, so nothing to sign
    new = dict(DOSE_CLAIM, id="cc2", kind=kind, statement=said)
    said, waits = {"cc2": {"id": "cc2", "verdict": "confirmed"}}, {}
    doubt = {cme.checks_claim_id(new): state} if state else {}
    uses = cme.checks_uses({}, [new], said, DAY, waits, doubt=doubt)["cc2"]
    assert (uses["key"], uses["teach"], uses["card"]) == may
    assert waits["cc2"][1:] == (
        kind == "dose" and state != "withdrawn",
        (state, kind) == (None, "dose"),
    )


# ---------------------------------------------------------------- a reflection in a later conversation


@pytest.mark.parametrize(
    "place, name", [("page", "qc2"), ("folder", DOSE_ID), ("repository", "qc2")]
)
def test_a_dispute_in_a_later_conversation_is_filed_as_well(
    tmp_path, monkeypatch, hub, place, name
):
    r = Rounds(tmp_path, monkeypatch, place, hub)
    r.prepare(DAY, dose_brought)
    r.save(PLAYED_DAY)
    held = r.later("S0001")["claims_held"]
    assert held["qc2"]["claim"] == "%s@%s" % (DOSE_ID, DOSE_CLAIM["point"])
    assert "Q2" in held["qc2"]["items"] and held["qc2"]["cards"] == ["widgetol/adults/dose"]
    assert "widget" not in json.dumps([v["claim"] for v in held.values()])  # ids, never words
    r.w.write(cme.LIVE_FINDINGS_FILE, {"findings": [finding(1)]})  # another round's: not sent
    closed = r.close(dispute(name))
    assert closed["for_bank"] == {"readings": 0, "findings": 0, "disputed": 1}
    assert closed["cards_lost"]["count"] == 1
    assert not [x for x in closed["warnings"] if "claims bank" in x]
    assert_the_next_round_leaves_it_alone(r, tmp_path)


@pytest.mark.parametrize("change, says", [("no claim", "claims_held"), ("older", "still holds it")])
def test_a_later_dispute_that_reaches_no_bank_is_said(tmp_path, monkeypatch, change, says):
    r = Rounds(tmp_path, monkeypatch, "folder")
    r.prepare(DAY, dose_brought)
    r.save(PLAYED_DAY)
    doc = r.later("S0001")
    won = dispute()
    if change == "older":  # saved by an engine that kept no ids
        del doc["claims_held"]
        r.w.write(os.path.join("store", "data", "sessions", "S0001.json"), doc)
    else:
        del won["claim"]
    closed = r.close(won)
    assert "for_bank" not in closed
    (line,) = [x for x in closed["warnings"] if "not filed with the claims bank" in x]
    assert says in line and line.startswith("1 dispute")


def test_an_upheld_grade_in_a_later_conversation_says_and_files_nothing(tmp_path, monkeypatch):
    r = Rounds(tmp_path, monkeypatch, "folder")
    r.prepare(DAY, dose_brought)
    r.save(PLAYED_DAY)
    r.later("S0001")
    closed = r.close(dispute(outcome="upheld"))
    assert "for_bank" not in closed and "cards_lost" not in closed
    assert not [x for x in closed["warnings"] if "claims bank" in x]


def test_nothing_of_a_case_never_reached_is_named_in_the_session_document(tmp_path):
    nxt = played(tmp_path)
    held = nxt.read_json("publish", "data", "sessions", "S0001.json")["claims_held"]
    assert {"qc1", "qc2", "cc1"} <= set(held) and held["cc1"]["items"] == ["case"]
    save(nxt, parts=("questions",))  # the case set aside: it comes back
    held = nxt.read_json("publish", "data", "sessions", "S0001.json")["claims_held"]
    assert {"qc1", "qc2"} <= set(held) and "cc1" not in held
    assert all("case" not in v["items"] for v in held.values())


# ---------------------------------------------------------------- the cards of the same close


@pytest.mark.parametrize("place", ["page", "folder"])
@pytest.mark.parametrize("claim, lost", [("qc2", "dose"), ("cc1", "fall")])
def test_a_card_on_what_was_just_lost_is_not_handed_over(tmp_path, monkeypatch, place, claim, lost):
    """One card on the dose, one on a claim without a figure: only the one disputed is held back."""

    def two_cards(w):
        dose_brought(w)
        said = card("case", "widget/adults/fall", topic="RHEUM-03", claims="cc1", cloze=FALL)
        kit = os.path.join("next", "kit_case.md")
        w.write(kit, read(w.p("next"), "kit_case.md").rstrip("\n") + "\n\n" + said)

    r = Rounds(tmp_path, monkeypatch, place)
    r.prepare(DAY, two_cards)
    saved, closed = r.play(PLAYED_DAY, dispute(claim))
    assert saved["cards"]["released"] == 2
    assert closed["cards_lost"] == {
        "count": 1,
        "line": "1 card from this round is held back: what it says is in doubt after what we settled.",
    }
    assert cme.cards_lost_say(2)["line"].startswith(
        "2 cards from this round are held back: what they"
    )
    assert closed["cards"]["count"] == 1
    with open(closed["cards"]["anki"], encoding="utf-8") as fh:
        text = fh.read()
    assert ("widgetol" in text) == (lost == "fall") and ("tuned by hand" in text) == (
        lost == "dose"
    )
    facts = {"dose": "widgetol/adults/dose", "fall": "widget/adults/fall"}
    held = [e["fact"] for e in r.state()["cards_unsigned"] if e.get("doubt")]
    assert held == [facts[lost]]
    if place == "page":
        (row,) = r.at.json("cards/suspended.json")["cards"]
        assert (row["fact"], row["reason"]) == (facts[lost], "claim_doubt")
        assert len(r.at.json("cards/S0001.json")["cards"]) == 2


FALL = "After a fall, a widget is {{c1::tuned by hand}}."


def test_an_earlier_signature_goes_with_the_dispute_and_other_cards_are_left_alone():
    st = {
        "cards_unsigned": [
            {"fact": "w/a/b", "claims": [DOSE_ID + "@" + SID], "round": "S0001", "signed": DAY},
            {"fact": "w/c/d", "claims": ["lib-9@" + SID], "round": "S0002", "plain": True},
        ]
    }
    assert cme.cards_lost(st, "S0002", {}, {DOSE_ID}, cme.parse_date(PLAYED_DAY)) == set()
    first, other = st["cards_unsigned"]
    assert first["doubt"] == PLAYED_DAY and "signed" not in first and "doubt" not in other


# ---------------------------------------------------------------- a dispute won before all this


def test_a_dispute_won_before_the_close_filed_it_counts_and_is_filed_once(tmp_path, monkeypatch):
    """The ledger of a learner who signs on their page holds enough to know it by."""
    r = Rounds(tmp_path, monkeypatch, "page")
    r.prepare(DAY, dose_brought)
    r.play(PLAYED_DAY, dispute())
    st = r.state()  # as the engine before left it: no document of the dispute, no card set aside
    st["claims_out"] = [x for x in st["claims_out"] if x["id"] == st["claims_out"][0]["id"]]
    for e in st["cards_unsigned"]:
        del e["doubt"]
    (r.at.folder / "data" / "state.json").write_text(json.dumps(st))

    out = r.prepare(SECOND_DAY, dose_again(False))
    assert out["checks"]["keys_not_signed"] == 1
    assert out["cards"]["evidence_case.md"]["verified"] == 0
    st = r.state()
    assert in_use(st) == [] and "doubt" in st["cards_unsigned"][0]
    (row,) = st["claims_out"]
    assert row["id"].startswith("dispute-")
    r.play(SECOND_DAY)
    r.fetch("2026-12-20")  # merged by the preparation after it, and found nowhere anew
    merged = cme.bank_part_path(cme.bank_rel_part(cme.BANK_DISPUTED)).rsplit("/", 1)[-1]
    text = r.w.read_json("claims_bank", "merged", merged)["files"][cme.BANK_DISPUTED]
    (filed,) = [json.loads(x) for x in text.splitlines()]
    assert (filed["claim"], filed["date"]) == (DOSE_ID, PLAYED_DAY)
    assert r.w.read_json("next", cme.CLAIMS_DOUBT_FILE)[DOSE_ID] == "contested"
    assert r.w.read_json("work.json")[cme.DISPUTES_JOB] == []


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
