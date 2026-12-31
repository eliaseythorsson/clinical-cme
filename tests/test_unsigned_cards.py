# SPDX-License-Identifier: MIT
"""Issue #756 (the owner's decision of 2026-12-21; ADR 0033 as amended): with the owner's setting
`unsigned_cards` on, a card held back only for the signature of a dose or threshold goes into his
own deck marked UNSIGNED. The safety property comes first: with the setting off or absent no such
card is ever released, and no key ever rests on such a claim, whatever the setting. Widgets and
placeholders only, never guideline text."""

import csv
import io
import json
import re
from pathlib import Path

import pytest

from examples import cme
from second_reading import agreed_by_two, keep_forms, vouched
from test_cards import (
    C_CARDS,
    CHECKED_SOURCE,
    Q_CARDS,
    card,
    checked,
    closed,
    kit_c,
    kit_q,
    verdicts,
)
from test_cards import GRADES as CARD_GRADES
from test_cards_waiting import bank_of, entry, seed
from test_claims_checks import bank as plan_claim
from test_claims_checks import claim as new_claim
from test_claims_checks import compose_one_card
from test_claims_plan import DAY as PLAN_DAY
from test_claims_plan import bank_file, claim, claims
from test_claims_signing import SLUG, sig, signed_file
from test_deck import URL, close, core, page, page_round, round_card, round_files, stored_card
from test_deck_comforts import GOOD4, TODAY, db_of, reviewed
from test_deck_feedback import flagged, summary
from test_guideline_tags import Learner
from test_keys import CASE_KEY, Q_KEYS, play
from test_work_folder import Round

FACT = "ferritin/iron-deficiency/threshold"  # Q1's card
OTHER = "lumbar-puncture/thunderclap-headache/timing"  # Q2's card
CASE = "secretitis/excision/margin"
CLAIM = "rnd-0123456789abcdef@HEME-01a#2"
SOURCE = CHECKED_SOURCE + " — https://example.org/widgets"
ON = {"claims_signing": SLUG, "unsigned_cards": True}
OFF = [  # with `signed_only` on: without it such a card is released, its source line saying so (#840)
    {},
    {"claims_signing": SLUG},  # absent
    {"claims_signing": SLUG, "unsigned_cards": False},
    {"claims_signing": SLUG, "unsigned_cards": None},
    {"claims_signing": SLUG, "unsigned_cards": "yes"},
    {"claims_signing": SLUG, "unsigned_cards": 1},
    {"unsigned_cards": True},  # no signing page: another learner's deck, not the owner's
]
WHY = "a dose or threshold is keyed and carded only once a physician has signed it"
DAY = cme.parse_date("2026-12-22")


SIGNED_ON = "2026-12-20"  # the day the bank says a physician signed the claim


def waiting_line(fact, ok=True, claims_=CLAIM):
    line = "- %s | waiting | %s | 2021 | signature: %s" % (fact, SOURCE, claims_)
    return line + (" | %s" % cme.UNSIGNED_OK if ok else "") + "\n"


def written(rnd, line):
    """The round played, its first card waiting as `line` says, the other two verified."""
    play(rnd)
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    rest = verdicts(OTHER, CASE)
    rnd.write("evidence_questions.md", rest + line)
    rnd.write("evidence_case.md", rest)
    if line:
        vouched(rnd, FACT)
    return rnd


def ledger(rnd):
    return rnd.read_json("publish", "data", "state.json")


def cards_of(rnd):
    return rnd.read_json("publish", "data", "sessions", "S0001.json")["cards"]


# ---- the safety property --------------------------------------------------------------------------


@pytest.mark.parametrize("config", OFF, ids=[json.dumps(c) for c in OFF])
def test_with_the_setting_off_or_absent_an_unsigned_dose_is_never_carded(tmp_path, config):
    rnd = Round(tmp_path).setup()
    path = rnd.store("data", "state.json")
    seed(path, [dict(entry("widget/humming/interval"), unsigned_ok="2026-12-20")])
    with open(path, encoding="utf-8") as fh:
        st = json.load(fh)
    st["config"].update(config, signed_only=True)
    assert cme.unsigned_cards(st) is False
    if not isinstance(config.get("unsigned_cards", False), (bool, type(None))):
        return  # a value of another type is refused as the ledger is read (tests/test_eras.py)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    out = written(rnd, waiting_line(FACT)).save()
    assert (out["cards"]["released"], out["cards"]["waiting"]) == (2, 1)
    assert "unsigned" not in out["cards"]
    assert sorted(c["fact"] for c in cards_of(rnd)) == sorted([OTHER, CASE])
    st = ledger(rnd)
    assert "cards_unsigned" not in st and FACT not in st["card_facts"]
    assert {e["card"]["fact"]: e.get("released") for e in st["cards_waiting"]} == {
        FACT: None,
        "widget/humming/interval": None,
    }
    assert "unsigned_ok" not in [e for e in st["cards_waiting"] if e["card"]["fact"] == FACT][0]
    shut = closed(rnd)
    assert "cards_unsigned" not in shut and shut["cards_waiting"]["count"] == 2
    anki = Path(shut["cards"]["anki"]).read_text(encoding="utf-8")
    assert "UNSIGNED" not in anki and "unsigned" not in anki


@pytest.mark.parametrize("kind", ["dose", "threshold"])
@pytest.mark.parametrize("tier", [1, 2, 3])
def test_an_unsigned_dose_or_threshold_is_never_keyed_at_all(kind, tier):
    """For a learner who requires signatures (#840); `unsigned_cards` changes nothing in it."""
    twin = dict(kind=kind, tier=tier, fact="widget tuning interval")
    for standing in cme.CLAIM_STANDINGS:
        if standing == "signed":
            continue
        for more in ({}, {"signed": "2026-12-01"} if standing == "contested" else {}):
            bank = bank_of(
                claim("d1", "WID-01a", standing, **twin, **more),
                claim(
                    "d2",
                    "WID-01a",
                    "corroborated",
                    url="https://example.org/other",
                    source={"title": "Another text", "body": "A guild", "year": 2025},
                    **twin,
                ),
            )
            uses = cme.claim_uses(bank, "d1", "a" * 16, signed_only=True)
            assert uses["key"] is False and uses["card"] is False, (standing, uses)


def test_the_setting_changes_nothing_the_author_is_handed(tmp_path):
    """The plan's claims, and so what a key may rest on, are the same with the setting on."""
    got = []
    for name, on in (("off", False), ("on", True)):
        config = {"mcqs": 1, "claims_first": True, "claims_signing": SLUG, "unsigned_cards": on}
        config["signed_only"] = True
        w = Learner(tmp_path / name).setup(tmp_path / name, config=config)
        w.open(today=PLAN_DAY)
        w.run_json("--today", PLAN_DAY, "prepare", "--work", w.path)
        (first, *_) = [i for i in w.read_json("next", "plan.json")["items"]]
        sub = first["subtopic"]["id"] if isinstance(first.get("subtopic"), dict) else None
        claims(w)
        bank_file(w, sub, [claim("d1", sub, "corroborated", kind="dose")])
        claims(w, "--fetched")
        plan = w.read_json("next", "claims_plan.json")
        (c,) = [c for i in plan["items"] for c in i["claims"]][:1]
        assert c["uses"]["key"] is False and c["uses"]["card"] is False
        got.append((c["uses"], c.get("if_confirmed")))
    assert got[0] == got[1]


def test_a_key_on_an_unsigned_dose_stays_marked_whatever_its_card_does(tmp_path):
    dose = [new_claim("qc1", kind="dose")]
    text = compose_one_card(tmp_path / "a", dose, signed_only=True)
    assert cme.UNSIGNED_OK in text
    assert "expert opinion, not yet signed" in text
    text = compose_one_card(tmp_path / "b", dose)  # two readings agree: it decides (#840)
    assert cme.UNSIGNED_OK in text and "not yet signed" not in text


# ---- which card may go: the check's verdict line ---------------------------------------------------


def may_go(text):
    v = cme.card_verdict(text, "widget/tuning/0")
    return v["verdict"], bool(v.get("unsigned"))


def test_only_a_figure_sound_but_for_its_signature_may_go(tmp_path):
    def composed(name, claims_, **more):
        return may_go(compose_one_card(tmp_path / name, claims_, **more))

    assert composed("dose", [new_claim("qc1", kind="dose")]) == ("waiting", True)
    assert composed("cut", [new_claim("qc1", kind="threshold")]) == ("waiting", True)
    figure = new_claim("qc1", kind="recommendation", statement="Give widgetol 40 mg once daily.")
    assert composed("figure", [figure]) == ("waiting", True)  # as a dose (#840)
    for verdict in ("changed", "overstated", "unreachable"):
        got = composed(verdict, [new_claim("qc1", kind="dose")], verdicts={"qc1": verdict})
        assert got == ("dropped", False), verdict

    def held(standing, why=(WHY,), **more):
        c = plan_claim("b1", standing, kind="dose", **more)
        c["uses"] = {"key": False, "teach": True, "card": False, "why": list(why)}
        return c

    sound = held("corroborated")
    assert composed("bank", [sound], plan_claims=[sound]) == ("waiting", False)  # no two forms
    sound["uses"] = {"key": True, "teach": True, "card": True, "why": []}  # as `claims` found it
    assert composed("agreed", [sound], plan_claims=[sound]) == ("waiting", True)
    demoted = held("contested", [cme.CLAIM_DEMOTED_WHY, WHY], signed="2026-12-01")
    # demoted: a signature would release it (#711), but it is contested: never unsigned
    assert composed("demoted", [demoted], plan_claims=[demoted], verdicts={"b1": "confirmed"}) in (
        ("waiting", False),
        ("dropped", False),
    )
    again = held("contested")
    again.update(reread=True, if_confirmed=dict(again["uses"]))
    got = composed("again", [again], plan_claims=[again], verdicts={"b1": "confirmed"})
    assert got == ("waiting", False)  # confirmed here, still contested in the bank


def test_every_claim_a_card_waits_for_must_have_two_readings_that_agree(tmp_path):
    figure = dict(kind="recommendation", statement="Give widgetol 40 mg once daily.")
    amount = dict(kind="dose")
    for name, first, second, ok in (
        ("two", amount, dict(kind="threshold"), True),
        ("figure-last", amount, figure, True),
        ("one-reading-last", amount, figure, False),
        ("one-reading-first", figure, amount, False),
    ):
        once = {"one-reading-last": "qc3", "one-reading-first": "qc1"}.get(name)
        readings = {once: {"reading": None}} if once else None
        folder = tmp_path / name
        text = compose_one_card(
            folder, [new_claim("qc1", **first), new_claim("qc3", **second)], readings=readings
        )
        kit = next(p for p in folder.rglob("kit_questions.md"))
        kit.write_text(
            re.sub(r"claims: qc1\b", "claims: qc1, qc3", kit.read_text(encoding="utf-8"), count=1),
            encoding="utf-8",
        )
        cme.checks_compose(str(kit.parent), {}, "2026-12-13")
        text = (kit.parent / "evidence_questions.md").read_text(encoding="utf-8")
        assert may_go(text) == ("waiting", ok), name


def test_the_mark_of_a_line_is_read_only_in_its_place():
    ok = cme.card_verdict("## Cards\n\n" + waiting_line(FACT), FACT)
    assert ok["verdict"] == "waiting" and ok["unsigned"] is True and ok["claims"] == [CLAIM]
    assert "unsigned" not in cme.card_verdict(waiting_line(FACT, ok=False), FACT)
    line = "- %s | verified | %s | 2021 | %s\n" % (FACT, SOURCE, cme.UNSIGNED_OK)
    assert "unsigned" not in cme.card_verdict(line, FACT)
    line = waiting_line(FACT).replace(cme.UNSIGNED_OK, "unsigned: maybe")
    assert cme.card_verdict(line, FACT)["problem"] == "out of form"


# ---- the setting on: the round's own card -----------------------------------------------------------


def test_with_the_setting_on_the_card_is_released_with_the_mark_and_its_source(tmp_path):
    rnd = Round(tmp_path).setup(config=ON)
    out = written(rnd, waiting_line(FACT)).save()
    assert out["cards"] == {
        "released": 3,
        "sealed": 0,
        "dropped": 0,
        "unchecked": 0,
        "unsigned": 1,
    }
    (card,) = [c for c in cards_of(rnd) if c["fact"] == FACT]
    assert card["unsigned"] is True and card["status"] == "unsigned"
    assert card["cloze"].startswith(cme.UNSIGNED_MARK) and "{{c1::" in card["cloze"]
    assert "https://example.org/widgets" in card["source"]
    assert all("unsigned" not in c for c in cards_of(rnd) if c["fact"] != FACT)
    st = ledger(rnd)
    (held,) = st["cards_unsigned"]
    assert (held["fact"], held["claims"], held["round"]) == (FACT, [CLAIM], "S0001")
    assert held["topic"] == card["topic"] and held["tags"] == card["tags"]
    assert st["card_facts"][FACT] == ["S0001"]  # the learner has it: no second card on the fact
    again = rnd.save()  # run again: the same card, noted once
    assert again["cards"] == out["cards"] and ledger(rnd)["cards_unsigned"] == [held]
    assert [c["fact"] for c in cards_of(rnd)].count(FACT) == 1
    shut = closed(rnd)
    assert "cards_waiting" not in shut
    said = shut["cards_unsigned"]
    assert (said["count"], said["new"]) == (1, 1)
    assert "UNSIGNED" in said["line"] and SLUG in said["line"]
    assert "\n" not in said["line"]
    rows = Path(shut["cards"]["anki"]).read_text(encoding="utf-8").splitlines()
    (row,) = [r for r in rows if "UNSIGNED" in r]
    text, back, tags, _ = row.split("\t")
    assert text.startswith(cme.UNSIGNED_MARK) and "https://example.org/widgets" in back
    assert "clinical-cme::unsigned" in tags.split()


def test_a_card_whose_line_does_not_say_so_keeps_waiting_with_the_setting_on(tmp_path):
    rnd = Round(tmp_path).setup(config=ON)
    out = written(rnd, waiting_line(FACT, ok=False)).save()
    assert out["cards"]["waiting"] == 1 and "unsigned" not in out["cards"]
    assert FACT not in [c["fact"] for c in cards_of(rnd)]
    assert "unsigned_ok" not in ledger(rnd)["cards_waiting"][0]


def test_flashcards_off_releases_none_with_the_setting_on(tmp_path):
    st = {"config": dict(ON, flashcards=False)}
    st["cards_waiting"] = [dict(entry("w/x/y"), unsigned_ok="2026-12-20")]
    assert cme.waiting_at_save(st, "S0002", DAY, None, [], None, True) is None
    assert "cards_unsigned" not in st


def test_a_fact_the_learner_has_or_deleted_is_not_released_unsigned():
    for more in (
        {"card_facts": {"w/x/y": ["S0001"]}},
        {"deck": {"deleted": ["w/x/y"]}},
    ):
        st = dict({"cards_waiting": [dict(entry("w/x/y"), unsigned_ok="2026-12-20")]}, **more)
        assert cme.release_unsigned_cards(st, "S0002", DAY) == []
        assert "cards_unsigned" not in st
    st = {"cards_waiting": [dict(entry("w/x/y"), unsigned_ok="2026-12-20")]}
    assert cme.release_unsigned_cards(st, "S0002", DAY, ["w/x/y"]) == []  # the round's own card
    st["cards_waiting"][0]["signed"] = "2026-12-21"  # signed since: released without the mark
    assert cme.release_unsigned_cards(st, "S0002", DAY) == []
    (card,) = cme.release_signed_cards(st, "S0002", DAY)
    assert "unsigned" not in card and not card["cloze"].startswith("[")
    # released by an earlier round's save: once only
    st = {
        "cards_waiting": [dict(entry("w/x/y"), unsigned_ok="2026-12-20", released="S0001")],
    }
    assert cme.release_unsigned_cards(st, "S0002", DAY) == []


# ---- the cards already waiting when the setting comes on --------------------------------------------


def judged(tmp_path, bank, st, **config):
    path = str(tmp_path / cme.CARDS_SIGNED_FILE)
    st = dict(st, config=dict(ON, **config))
    counts = cme.claims_cards_signed(bank, st, path)
    if counts is None:
        return None, None
    with open(path, encoding="utf-8") as fh:
        return counts, json.load(fh)


ONE = "rnd-00000000000000d1"


def one(fact="w/x/y", **more):
    return dict(entry(fact), claims=[ONE + "@WID-01a"], **more)


def dose(standing="checked", **more):
    return claim(ONE, "WID-01a", standing, **dict({"kind": "dose"}, **more))


def test_the_preparation_finds_which_waiting_cards_may_go_unsigned(tmp_path):
    st = {"cards_waiting": [one()]}
    # a round's own claim enters the bank as checked: it passed its source check
    assert judged(tmp_path, bank_of(dose("corroborated")), st)[1] == {"facts": []}  # no forms known
    st["figure_forms"] = agreed_by_two(dose())
    for standing in ("checked", "corroborated"):
        counts, doc = judged(tmp_path, bank_of(dose(standing)), st)
        assert counts == {"waiting": 1, "signed": 0, "unsigned": 1}
        assert doc == {"facts": [], "unsigned": ["w/x/y"]}
    for off in OFF[2:]:
        off = dict({"claims_signing": None}, **off, signed_only=True)
        counts, doc = judged(tmp_path, bank_of(dose()), st, **off)
        assert doc == {"facts": []} and "unsigned" not in counts
    for standing in ("contested", "withdrawn", "lapsed"):
        assert judged(tmp_path, bank_of(dose(standing)), st)[1] == {"facts": []}, standing
    demoted = bank_of(dose("contested", signed="2026-12-01"))
    assert judged(tmp_path, demoted, st)[1] == {"facts": []}
    disputed = bank_of(dose("corroborated"))
    disputed["claims"][0]["dispute"] = {"who": "S0003"}
    assert judged(tmp_path, disputed, st)[1] == {"facts": []}
    figure = bank_of(
        dose("corroborated", kind="recommendation", statement="Give widgetol 40 mg daily.")
    )
    st["figure_forms"] = agreed_by_two(*figure["claims"])
    assert judged(tmp_path, figure, st)[1] == {"facts": [], "unsigned": ["w/x/y"]}  # #840
    # its second reading did not agree: only two later forms that do, or a signature
    once = {"cards_waiting": [one(reread=True)]}
    assert judged(tmp_path, bank_of(dose("corroborated")), once)[1] == {"facts": []}
    st["figure_forms"] = once["figure_forms"] = agreed_by_two(dose())
    assert judged(tmp_path, bank_of(dose("corroborated")), once)[1]["unsigned"] == ["w/x/y"]
    assert judged(tmp_path, bank_of(dose("contested")), once)[1] == {"facts": []}
    assert judged(tmp_path, bank_of(dose("corroborated", tier=3)), st)[1] == {"facts": []}
    assert judged(tmp_path, bank_of(claim("p1", "WID-01a", "checked")), st)[1] == {
        "facts": []
    }  # not there
    # signed: the ordinary release, no mark
    signed = bank_of(dose("signed", signed="2026-12-20"))
    assert judged(tmp_path, signed, st)[1] == {"facts": ["w/x/y"], "on": {"w/x/y": SIGNED_ON}}
    # another claim of the card, not one it waited for, no longer stands
    two = {"cards_waiting": [one(all=[ONE + "@WID-01a", "p1@WID-01a"])]}
    two["figure_forms"] = st["figure_forms"]
    for standing, ok in (("corroborated", True), ("checked", False), ("contested", False)):
        both = bank_of(dose(), claim("p1", "WID-01a", standing))
        assert ("unsigned" in judged(tmp_path, both, two)[1]) is ok, standing


def edit(text="Widgets are tuned every 9 days.", at="2026-12-20T10:00:00Z", **more):
    """The bank after the physician edited the claim, `text` its statement now."""
    bank = bank_of(dose("corroborated"))
    action = {"type": "edit", "who": "owner", "id": ONE, "at": at}
    action.update(fields=dict({"statement": text} if text else {}, **more), sign=True)
    after = cme.claims_reduce(bank, action, clinicians=("owner",))
    assert after["changed"] == [ONE]
    return after


def test_a_card_whose_claim_was_edited_since_is_never_released_with_the_old_text(tmp_path):
    """Signed on the edit: the signature is on the new number, the card says the old one."""
    st = {"cards_waiting": [one(made="2026-12-19")]}
    counts, doc = judged(tmp_path, edit(), st)
    assert doc == {"facts": [], "edited": ["w/x/y"]} and counts["edited"] == 1
    assert cme.settle_unsigned_cards(st, doc, DAY) == 1 and st["cards_waiting"] == []
    # an entry from before `made` was kept: any edit counts
    assert "edited" in judged(tmp_path, edit(), {"cards_waiting": [one()]})[1]
    # the page it links changed, or its source's name: the card would link the old one
    source = {"title": "Another text", "body": "A guild", "year": 2025}
    for more in ({"url": "https://example.org/new"}, {"source": source}):
        st = {"cards_waiting": [one(made="2026-12-19")]}
        assert "edited" in judged(tmp_path, edit(None, **more), st)[1], more
    # written after the edit, or an edit of the locator alone: the card says what was signed
    late = {"cards_waiting": [one(made="2026-12-21")]}
    assert judged(tmp_path, edit(), late)[1] == {"facts": ["w/x/y"], "on": {"w/x/y": SIGNED_ON}}
    same = edit(None, locator="Section 9")
    assert judged(tmp_path, same, {"cards_waiting": [one()]})[1] == {
        "facts": ["w/x/y"],
        "on": {"w/x/y": SIGNED_ON},
    }


def test_finish_prepare_marks_them_and_judges_them_again_each_time():
    st = {"cards_waiting": [one(), one("w/x/z", signed="2026-12-10")]}
    assert cme.settle_unsigned_cards(st, {"facts": [], "unsigned": ["w/x/y", "w/x/z"]}, DAY) == 1
    assert [e.get("unsigned_ok") for e in st["cards_waiting"]] == ["2026-12-22", None]
    assert cme.settle_unsigned_cards(st, {"facts": [], "unsigned": ["w/x/y"]}, DAY) == 0
    assert (
        cme.settle_unsigned_cards(st, {"facts": []}, DAY) == 1
    )  # contested since, or switched off
    assert "unsigned_ok" not in st["cards_waiting"][0]
    assert cme.settle_unsigned_cards(st, {"unsigned": "w/x/y", "settled": []}, DAY) == 0


def test_a_card_waiting_since_before_the_setting_is_released_after_the_next_preparation(tmp_path):
    w = Learner(tmp_path / "w").setup(
        tmp_path, config=dict({"mcqs": 1, "claims_first": True}, **ON)
    )
    seed(
        w.store("data", "state.json"),
        [
            dict(entry("widget/humming/interval"), claims=["rnd-aaaaaaaaaaaaaaa1@ZZZ-09a#1"]),
            dict(entry("widget/humming/torque"), claims=["rnd-aaaaaaaaaaaaaaa2@ZZZ-09a"]),
        ],
    )
    rows = [
        claim("rnd-aaaaaaaaaaaaaaa1", "ZZZ-09a#1", "checked", kind="dose"),
        claim("rnd-aaaaaaaaaaaaaaa2", "ZZZ-09a", "checked", kind="threshold"),
    ]
    keep_forms(w.store("data", "state.json"), *rows)
    w.open(today=PLAN_DAY)
    w.run_json("--today", PLAN_DAY, "prepare", "--work", w.path)
    claims(w)
    bank_file(w, "ZZZ-09a", rows)
    signed_file(w, [sig("rnd-aaaaaaaaaaaaaaa2", "ZZZ-09a", "dispute", note="Another value.")])
    out = claims(w, "--fetched")
    assert out["cards_waiting"] == {"waiting": 2, "signed": 0, "unsigned": 1}
    doc = w.read_json("next", cme.CARDS_SIGNED_FILE)
    st = ledger_of(w)
    assert cme.settle_unsigned_cards(st, doc, DAY) == 1
    cards, counts = cme.waiting_at_save(st, "S0009", DAY, None, [], None, True)
    assert [c["fact"] for c in cards] == ["widget/humming/interval"]
    assert counts == {"released": 1, "sealed": 0, "dropped": 0, "unchecked": 0, "unsigned": 1}


def ledger_of(w):
    with open(w.store("data", "state.json"), encoding="utf-8") as fh:
        return json.load(fh)


# ---- what becomes of the mark ----------------------------------------------------------------------


def marked(fact="w/x/y", **more):
    out = {
        "fact": fact,
        "claims": [ONE + "@WID-01a"],
        "all": [ONE + "@WID-01a"],
        "made": "2026-12-19",
        "round": "S0001",
        "tags": ["WID-01", "WID-01a"],
        "topic": "WID-01",
        "subtopic": "WID-01a",
    }
    return dict(out, **more)


def test_a_released_cards_claims_are_read_at_every_preparation_and_settled(tmp_path):
    st = {"cards_unsigned": [marked()], "card_facts": {"w/x/y": ["S0001"]}}
    assert cme.waiting_subtopics(st) == ["WID-01a"]
    signed = bank_of(dose("signed", signed="2026-12-21"))
    disputed = bank_of(dose("corroborated"))
    disputed["claims"][0]["dispute"] = {"who": "S0003"}
    for bank, state in (
        (signed, "signed"),
        (bank_of(dose("corroborated")), "open"),
        (bank_of(dose("contested")), "doubt"),
        (bank_of(dose("withdrawn")), "doubt"),
        (bank_of(dose("lapsed")), "doubt"),
        (disputed, "doubt"),
        (edit(), "doubt"),
    ):
        for off in ({}, {"unsigned_cards": False}):  # settled whether or not the setting is on
            counts, doc = judged(tmp_path, bank, st, **off)
            assert doc["settled"] == {"w/x/y": state}
            assert counts.get("unsigned_%s" % state) == (None if state == "open" else 1)
    # not in the bank (the nightly merge has not run): nothing is said, the mark stays
    counts, doc = judged(tmp_path, bank_of(claim("p1", "WID-01a", "checked")), st)
    assert "settled" not in doc
    assert judged(tmp_path, signed, {}) == (None, None)
    # signed already: its claims are read no more
    assert cme.waiting_subtopics({"cards_unsigned": [marked(signed="2026-12-21")]}) == []


def test_the_ledger_follows_what_the_preparation_found():
    st = {"cards_unsigned": [marked(), marked("w/x/z")]}
    assert cme.settle_unsigned_cards(st, {"settled": {"w/x/y": "doubt", "w/x/z": "open"}}, DAY) == 1
    assert st["cards_unsigned"][0]["doubt"] == "2026-12-22"
    assert cme.settle_unsigned_cards(st, {"settled": {"w/x/y": "doubt"}}, DAY) == 0
    assert cme.settle_unsigned_cards(st, {"settled": {"w/x/y": "bad"}}, DAY) == 0
    assert cme.settle_unsigned_cards(st, {"settled": {"w/x/y": "open"}}, DAY) == 1
    assert "doubt" not in st["cards_unsigned"][0]
    cme.settle_unsigned_cards(st, {"settled": {"w/x/y": "doubt"}}, DAY)
    assert cme.settle_unsigned_cards(st, {"settled": {"w/x/y": "signed"}}, DAY) == 1
    got = st["cards_unsigned"][0]
    assert got["signed"] == "2026-12-22" and "doubt" not in got
    assert cme.settle_unsigned_cards(st, {"settled": {"w/x/y": "doubt"}}, DAY) == 0  # settled


def test_a_card_in_doubt_is_set_aside_and_rewritten_and_the_rewrite_ends_the_entry():
    st = {"cards_unsigned": [marked(doubt="2026-12-22"), marked("w/x/z")], "deck": {"url": URL}}
    (aside,) = cme.deck_suspensions(st)
    assert aside == {
        "id": cme.deck_card_id("w/x/y"),
        "fact": "w/x/y",
        "session": "S0001",
        "reason": "claim_doubt",
    }
    assert cme.deck_suspend_owed(st) == 1  # the close has it to send, with no card of its own
    (rewrite,) = cme.cards_rewrite(st)
    assert rewrite["fact"] == "w/x/y" and rewrite["reason"] == "claim_doubt"
    assert (rewrite["topic"], rewrite["subtopic"], rewrite["tags"]) == (
        "WID-01",
        "WID-01a",
        ["WID-01", "WID-01a"],
    )
    # the deck reports it set aside: never read as the learner's own flag
    fed = dict(suspended=[{"fact": "w/x/y", "reason": "claim_doubt", "tags": ["WID-01"]}])
    st.update(gaps=[], resolved=[], topics={}, config={}, blueprint={})
    st["deck"].update(rewrite=[])
    assert cme.deck_flagged_since(st["deck"], fed["suspended"], {}, "S0002") == 0
    cme.note_card_facts(st, "S0002", [{"fact": "w/x/z", "unsigned": True}])
    assert len(st["cards_unsigned"]) == 2
    cme.note_card_facts(st, "S0002", [{"fact": "w/x/y"}])
    assert [e["fact"] for e in st["cards_unsigned"]] == ["w/x/z"]
    assert cme.deck_suspensions(st) == [] and cme.cards_rewrite(st) == []


def test_the_close_sends_the_marks_to_take_off_until_the_deck_has_done_it(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    path = rnd.p("publish", "data", "state.json")
    with open(path, encoding="utf-8") as fh:
        st = json.load(fh)
    st["cards_unsigned"] = [
        marked(signed="2026-12-22", round="S0000"),
        marked("w/x/z", doubt="2026-12-22", round="S0000"),
        marked("w/x/open", round="S0000"),
    ]
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    out = close(rnd, {"url": URL, "summary": summary(merged=[], unsigned=["w/x/y"])})
    files = {f["as"]: f["path"] for f in out["deck"]["files"]}
    sent = json.loads(Path(files["cards/signed.json"]).read_text(encoding="utf-8"))
    assert sent == {
        "schema": 1,
        "cards": [{"id": cme.deck_card_id("w/x/y"), "session": "S0000", "signed": "2026-12-22"}],
    }
    aside = json.loads(Path(files["cards/suspended.json"]).read_text(encoding="utf-8"))["cards"]
    assert [x["reason"] for x in aside] == ["claim_doubt"]
    assert "index.html" in files  # the page that knows the mark goes with it
    assert out["cards_unsigned"]["count"] == 1  # neither signed nor in doubt
    st = ledger(rnd)
    assert cme.deck_suspend_owed(st) == 0 and len(st["cards_unsigned"]) == 3
    assert [e["fact"] for e in st["deck"]["rewrite"]] == []
    # the deck says the card is set aside: the engine's own doing, never the learner's flag
    said = summary(merged=[], unsigned=["w/x/y"])
    said["suspended"] = [{"fact": "w/x/z", "reason": "claim_doubt", "tags": ["WID-01"]}]
    cme.deck_feedback(st, said, DAY, "S0002")
    assert [e["fact"] for e in st["deck"]["rewrite"]] == []
    # the deck has taken the mark off (its summary no longer names the card): the entry goes
    for s, left in (
        (summary(merged=["S0000"], unsigned=["w/x/y"]), 3),
        (summary(merged=[], unsigned=[]), 3),
        (summary(merged=["S0000"]), 3),  # a deck page from before the mark says nothing of it
        (summary(merged=["S0000"], unsigned=["w/x/z"]), 2),
    ):
        cme.note_deck_signed(st, s)
        assert len(st["cards_unsigned"]) == left
    assert cme.deck_suspend_owed(st) == 0


def test_a_mark_to_take_off_is_sent_though_the_round_has_no_card(tmp_path):
    st = {"cards_unsigned": [marked(signed="2026-12-22")], "deck": {"url": URL, "sessions": []}}
    assert cme.deck_suspend_owed(st) == 1
    deck = {"url": URL, "summary": summary()}
    out = cme.write_deck(str(tmp_path), {}, st, "S0002", [], deck, DAY)
    assert "cards/signed.json" in [f["as"] for f in out["files"]] and out["signed"] == 1
    assert cme.deck_suspend_owed(st) == 0
    # with no summary read there is no deck step to make, but the mark is still owed: sent
    st["deck"].pop("signed_sent")
    assert cme.write_deck(str(tmp_path), {}, st, "S0003", [], None, DAY)["signed"] == 1
    assert cme.write_deck(str(tmp_path), {}, st, "S0004", [], None, DAY) is None  # sent once


# ---- only the claims gate or a signature ends the mark (review of #771) -----------------------------


ASPIRIN = "aspirin/acs/loading-dose"


def live_round(tmp_path, how):
    """A round not prepared ahead, on a deck that holds ASPIRIN marked UNSIGNED: (rnd, its plan)."""
    rnd = page_round(tmp_path)
    rnd.save()
    fed = summary(unsigned=[ASPIRIN])
    if how == "flagged":
        fed["suspended"] = flagged(ASPIRIN)
    if how == "suggested":
        fed["suggested"] = [{"fact": ASPIRIN, "text": "Say when.", "tags": ["HEME-01"]}]
    close(rnd, {"url": URL, "summary": fed})
    path = rnd.p("publish", "data", "state.json")
    with open(path, encoding="utf-8") as fh:
        st = json.load(fh)
    st["config"].update(ON, claims_first=True)
    st["card_facts"][ASPIRIN] = ["S0001"]
    place = dict(tags=["HEME-01"], topic="HEME-01", subtopic=None)
    doubt = {"doubt": "2026-11-04"} if how == "claim_doubt" else {}
    st["cards_unsigned"] = [marked(ASPIRIN, **place, **doubt)]
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    rnd.publish()
    rnd.forget_job()
    rnd.start("2026-11-05", "--version", "6")
    (plan,) = [json.loads(p.read_text(encoding="utf-8")) for p in Path(rnd.path).glob("plan.json")]
    rnd.play_to_feedback(CARD_GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    rnd.write("kit_case.md", kit_c())
    return rnd, plan


def saved(rnd):
    out = rnd.run_json("--today", "2026-11-05", "save", "--work", rnd.path)
    cards = rnd.read_json("publish", "data", "sessions", "S0002.json").get("cards") or []
    return out, [c for c in cards if c["fact"] == ASPIRIN]


@pytest.mark.parametrize("how", ["claim_doubt", "flagged", "suggested", "update", "requested"])
def test_a_live_rounds_card_never_takes_the_place_of_a_marked_one(tmp_path, how):
    """Its checker read a page and called the card verified: no signature, and the physician may
    have rejected the claim. The card is held back; the mark and its entry stay."""
    rnd, plan = live_round(tmp_path, how)
    assert ASPIRIN not in [e["fact"] for e in plan.get("cards_rewrite") or []]  # not asked for
    if how in ("claim_doubt", "flagged", "suggested"):  # the author wrote one all the same
        plan["cards_rewrite"] = [{"fact": ASPIRIN, "reason": how, "tags": ["HEME-01"]}]
        rnd.write("plan.json", json.dumps(plan))
        kit = kit_q(card("rewrite", ASPIRIN, topic="HEME-01", update="yes"))
    elif how == "update":
        kit = kit_q(card("Q1", ASPIRIN, topic="HEME-01", update="yes"))
    else:
        kit = kit_q()
        rnd.write(cme.REQUEST_FILE, card("Q1", ASPIRIN, topic="HEME-01", update="yes"))
        rnd.write(cme.REQUEST_EVIDENCE, verdicts(ASPIRIN))
    rnd.write("kit_questions.md", kit)
    checked(rnd, ASPIRIN)
    out, got = saved(rnd)
    assert got == []
    assert any("marked UNSIGNED" in w for w in out["warnings"])
    (held,) = ledger(rnd)["cards_unsigned"]
    assert held["fact"] == ASPIRIN and "signed" not in held


FORGED = " | gate: claims\n"  # a part an evidence file once could carry; anyone can type it


@pytest.mark.parametrize("prepared", [False, True])
def test_no_line_typed_in_an_evidence_file_takes_the_mark_off(tmp_path, prepared):
    """In a live round, or later into the files of one prepared ahead: only the plan's record counts."""
    rnd, plan = live_round(tmp_path, "update")
    if prepared:
        plan.update(prepared={"made": "2026-11-04"}, cards_gated={"0" * 16: ["b1"]})
        rnd.write("plan.json", json.dumps(plan))
    rnd.write("kit_questions.md", kit_q(card("Q1", ASPIRIN, topic="HEME-01", update="yes")))
    rnd.write("evidence_questions.md", verdicts(ASPIRIN).rstrip("\n") + FORGED)
    rnd.write("evidence_case.md", "")
    out, got = saved(rnd)
    assert got == [] and any("marked UNSIGNED" in w for w in out["warnings"])
    assert len(ledger(rnd)["cards_unsigned"]) == 1


@pytest.mark.parametrize("item", ["Q1", "rewrite"])
def test_the_card_the_plan_records_takes_its_place_word_for_word(tmp_path, item):
    block = card(item, ASPIRIN, topic="HEME-01", update="yes")
    (c,) = cme.parse_cards(kit_q(block))[0]
    for n, (made, text, taken) in enumerate(
        (
            ({"made": "2026-11-04"}, block, True),
            ({"made": "2026-11-04"}, block.replace("below", "above"), False),  # changed since
            (None, block, False),  # no plan of a round prepared ahead
        )
    ):
        folder = tmp_path / str(n)
        folder.mkdir()
        rnd, plan = live_round(folder, "update")
        plan.update(prepared=made, cards_gated={cme.card_digest(c): ["b1"]})
        plan["cards_rewrite"] = [{"fact": ASPIRIN, "reason": "flagged", "tags": ["HEME-01"]}]
        rnd.write("plan.json", json.dumps(plan))
        rnd.write("kit_questions.md", kit_q(text))
        checked(rnd, ASPIRIN)
        _, got = saved(rnd)
        assert (len(got), len(ledger(rnd)["cards_unsigned"])) == ((1, 0) if taken else (0, 1)), n
        assert all("unsigned" not in x for x in got)


def test_a_card_split_from_a_marked_statement_is_held_back_too():
    old = {"gentamicin/endocarditis"}
    split = {"fact": "gentamicin/endocarditis/dose", "_replaces": "gentamicin/endocarditis"}
    assert cme.keeps_mark(split, old, set())
    assert not cme.keeps_mark(split, old, {cme.card_digest(split)})
    assert not cme.keeps_mark({"fact": "w/x/y"}, old, set())
    st = {"cards_unsigned": [marked("gentamicin/endocarditis"), marked()]}
    cme.forget_unsigned_cards(st, [{"fact": split["fact"], "replaces": split["_replaces"]}])
    assert [e["fact"] for e in st["cards_unsigned"]] == ["w/x/y"]
    assert cme.marked_unsigned({"cards_unsigned": [marked(signed="2026-12-22")]}) == set()


def recorded(folder, claims_, cloze=None, verdicts=None):
    """The claims the plan's record gives the first card of a part on `claims_`, None when it is not
    recorded; whatever the plan held of it before is not trusted."""
    held = [c for c in claims_ if c["id"][0] == "b"]
    compose_one_card(folder, claims_, plan_claims=held, verdicts=verdicts)
    (kit,) = folder.rglob("kit_questions.md")
    text = kit.read_text(encoding="utf-8")
    if cloze:
        text = re.sub(r"(?m)^cloze: .*$", "cloze: " + cloze, text, count=1)
    cited = "claims: " + ", ".join(c["id"] for c in claims_)
    text = re.sub(r"(?m)^claims: .*$", cited, text, count=1)
    kit.write_text(text, encoding="utf-8")
    plan = {"cards_gated": {"f" * 16: ["typed"]}}
    cme.checks_compose(str(kit.parent), plan, "2026-12-13")
    assert "f" * 16 not in plan["cards_gated"]
    (first, *_) = cme.parse_cards(text)[0]
    return plan["cards_gated"].get(cme.card_digest(first))


def test_only_a_card_on_signed_figures_is_recorded(tmp_path):
    ok = {"key": True, "teach": True, "card": True, "why": []}
    amount = "Give widgetol 40 mg once daily."
    blank = "Give widgetol {{c1::40 mg}} once daily."
    plain = "Tune the widget {{c1::gently}}."

    def held(standing, **more):
        return dict(plan_claim("b1", standing, statement=amount, **more), uses=ok)

    signed = held("signed", kind="dose", signed="2026-12-01")
    assert recorded(tmp_path / "signed", [signed], blank) == ["b1"]
    # its page read again and found to say otherwise: no verified line, no record
    assert recorded(tmp_path / "changed", [signed], blank, {"b1": "changed"}) is None
    # a trial result that states a dose needs no signature of its own, and is no signature
    trial = held("corroborated", kind="trial_result")
    assert recorded(tmp_path / "trial", [trial], blank) is None
    own = new_claim("qc1", kind="trial_result", statement=amount)
    assert recorded(tmp_path / "own", [own], blank) is None
    both = [signed, dict(trial, id="b2")]  # one signature does not cover the other's figure
    assert recorded(tmp_path / "both", both, blank) is None
    # waiting for its signature: no verified line, no record
    assert recorded(tmp_path / "dose", [new_claim("qc1", kind="dose", statement=amount)]) is None
    # no figure in the claim nor the card: nothing there needs a signature
    word = new_claim("qc1", kind="mechanism", statement="Widgets hum when they are loose.")
    assert recorded(tmp_path / "word", [word], plain) == ["qc1"]
    # a figure the claim does not state, in the card alone
    assert recorded(tmp_path / "beyond", [word], blank) is None
    assert recorded(tmp_path / "spelled", [word], "Give {{c1::two}} tablets of it.") is None


def held_by_bank(cid, standing, statement="Give widgetol 40 mg once daily.", **more):
    uses = {"key": True, "teach": True, "card": True, "why": []}
    return dict(plan_claim(cid, standing, statement=statement, **more), uses=uses)


BLANK = "Give widgetol {{c1::40 mg}} once daily."


def test_a_signature_is_read_from_the_banks_own_entry_never_from_the_authors_file(tmp_path):
    amount = dict(statement="Give widgetol 40 mg once daily.")
    typed = dict(standing="signed", signed="2026-12-01")
    for kind in ("trial_result", "dose", "threshold", "recommendation"):
        own = new_claim("qc1", kind=kind, **amount, **typed)
        assert recorded(tmp_path / kind, [own], BLANK) is None, kind
    # a signed claim of the bank's that states no figure covers none of the card's
    word = held_by_bank("b1", "signed", "Widgets hum when loose.", kind="mechanism")
    assert recorded(tmp_path / "word", [word], BLANK) is None
    # the control: the bank's own signed dose
    assert recorded(tmp_path / "ok", [held_by_bank("b1", "signed", kind="dose")], BLANK) == ["b1"]


@pytest.mark.parametrize("same", [False, True])
def test_a_new_claim_under_a_bank_id_borrows_no_signature(tmp_path, same):
    """The key and the card would take the bank's signature and the author's figure."""
    signed = held_by_bank("b1", "signed", "Give widgetol 20 mg once daily.", kind="dose")
    folder = tmp_path / "x"
    compose_one_card(folder, [signed], plan_claims=[signed])
    (kit,) = folder.rglob("kit_questions.md")
    assert "[b1, qc2]" in (kit.parent / "sealed_questions.md").read_text()  # the key rests on it
    own = dict(signed, statement=signed["statement"] if same else "Give widgetol 40 mg once daily.")
    rows = [json.loads(x) for x in (kit.parent / "claims_questions.jsonl").read_text().splitlines()]
    (kit.parent / "claims_questions.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows + [own]), encoding="utf-8"
    )
    said = kit.parent / "claims_verdicts_questions.jsonl"
    said.write_text(said.read_text() + json.dumps({"id": "b1", "verdict": "confirmed"}) + "\n")
    plan = {}
    out = cme.checks_compose(str(kit.parent), plan, "2026-12-13")
    (first, *_) = cme.parse_cards(kit.read_text(encoding="utf-8"))[0]
    assert cme.card_digest(first) not in plan["cards_gated"]  # a copy of the bank's line neither
    line = cme.card_verdict((kit.parent / "evidence_questions.md").read_text(), first["fact"])
    if same:
        assert out["keys_not_signed"] == 0 and line["verdict"] == "verified"
    else:
        assert out["keys_not_signed"] == 1  # the key is marked, and the card dropped
        assert line["verdict"] == "dropped" and "two claims" in line["reason"]


def test_a_card_under_a_borrowed_id_does_not_wait_for_that_ids_signature(tmp_path):
    """It would be released with the author's figure once the bank's other one is signed."""
    b1 = held_by_bank("b1", "corroborated", "Give widgetol 20 mg once daily.", kind="dose")
    b1["if_confirmed"] = b1["uses"]
    folder = tmp_path / "x"
    text = compose_one_card(folder, [b1], plan_claims=[b1])
    assert may_go(text) == ("waiting", True)  # the control
    (path,) = folder.rglob("claims_questions.jsonl")
    own = dict(b1, statement="Give widgetol 40 mg once daily.")
    path.write_text(path.read_text() + json.dumps(own) + "\n", encoding="utf-8")
    said = path.parent / "claims_verdicts_questions.jsonl"
    said.write_text(said.read_text() + json.dumps({"id": "b1", "verdict": "confirmed"}) + "\n")
    cme.checks_compose(str(path.parent), {}, "2026-12-13")
    assert may_go((path.parent / "evidence_questions.md").read_text()) == ("dropped", False)


def test_one_id_for_two_of_the_authors_claims_carries_nothing():
    dose = new_claim("qc1", kind="dose")
    assert cme._claim_clashes({}, [dose, new_claim("qc1", kind="mechanism")]) == {"qc1"}
    assert cme._claim_clashes({}, [dose, dict(dose, locator="Section 9")]) == set()
    assert cme._claim_clashes({"b1": dict(dose, id="b1")}, [dose]) == set()


def test_the_banks_judgement_in_the_authors_folder_is_known_by_its_digest(tmp_path):
    """`claims_plan.json` and `cards_signed.json` lie where the author writes."""
    folder = tmp_path / "next"
    folder.mkdir()
    path = folder / cme.CARDS_SIGNED_FILE
    path.write_text(json.dumps({"facts": ["w/x/y"]}), encoding="utf-8")
    info = {"engine_files": {cme.CARDS_SIGNED_FILE: cme.file_digest(str(path))}}

    def signed(info):
        st = {"cards_waiting": [one()]}
        got = cme._cards_signed(str(tmp_path), info, st, DAY)
        return got, st["cards_waiting"][0].get("signed")

    assert signed(info) == ((1, 0), "2026-12-22")
    assert signed({}) == ((0, 0), None)  # this job wrote none
    path.write_text(json.dumps({"facts": ["w/x/y", "w/x/z"]}), encoding="utf-8")
    assert signed(info) == ((0, 0), None)
    assert cme.engine_file_changed(info, str(folder), cme.CARDS_SIGNED_FILE)
    path.unlink()
    assert cme.engine_file_changed(info, str(folder), cme.CARDS_SIGNED_FILE)
    assert not cme.engine_file_changed({}, str(folder), cme.CARDS_SIGNED_FILE)


@pytest.mark.parametrize("name", ["claims_plan.json", "claims_doubt.json"])
def test_claims_keeps_the_digests_and_finish_prepare_refuses_a_changed_file(tmp_path, name):
    w = Learner(tmp_path / "w").setup(
        tmp_path, config=dict({"mcqs": 1, "claims_first": True}, **ON)
    )
    seed(w.store("data", "state.json"), [entry("widget/humming/interval")])
    w.open(today=PLAN_DAY)
    w.run_json("--today", PLAN_DAY, "prepare", "--work", w.path)
    claims(w)
    claims(w, "--fetched")
    info = w.read_json("work.json")
    ours = {"claims_plan.json", "claims_doubt.json", cme.CARDS_SIGNED_FILE}
    assert set(info["engine_files"]) == ours
    path = Path(w.p("next", name))
    path.write_text(path.read_text(encoding="utf-8").replace("{", "{ ", 1), encoding="utf-8")
    r = w.run("--today", PLAN_DAY, "finish-prepare", "--work", w.path, ok=False)
    assert name + " in" in r.stdout + r.stderr
    assert "not as the engine wrote it" in r.stdout + r.stderr


def test_a_reread_of_the_store_keeps_what_the_job_knows_of_its_files(tmp_path):
    """`open --reread` (a publish refused) is the same job, and its files under next/ stay: without
    their digests a signature or a doubt found would wait for the next preparation."""
    w = Learner(tmp_path / "w").setup(
        tmp_path, config=dict({"mcqs": 1, "claims_first": True}, **ON)
    )
    seed(w.store("data", "state.json"), [entry("widget/humming/interval")])
    w.open(today=PLAN_DAY)
    w.run_json("--today", PLAN_DAY, "prepare", "--work", w.path)
    claims(w)
    claims(w, "--fetched")
    before = w.read_json("work.json")["engine_files"]
    job = ("open", "--store", w.store(), "--work", w.path)
    w.run("--today", PLAN_DAY, *job, "--reread")
    assert w.read_json("work.json")["engine_files"] == before
    w.run("--today", PLAN_DAY, *job)  # a new job knows none of them
    assert "engine_files" not in w.read_json("work.json")


def test_a_later_save_of_the_round_keeps_the_card_it_released(tmp_path):
    """The age of the judgement holds back a first release only: the card may be in the deck."""
    rnd = Round(tmp_path).setup(config=ON)
    early = "widget/humming/interval"
    seed(rnd.store("data", "state.json"), [dict(entry(early), unsigned_ok="2026-10-30")])
    written(rnd, waiting_line(FACT))
    rnd.write("plan.json", dict(rnd.read_json("plan.json"), prepared={"made": "2026-10-28"}))
    for day in ("2026-11-01", "2026-11-20"):
        out = rnd.run_json("--today", day, "save", "--work", rnd.path)
        assert (out["cards"]["released"], out["cards"]["unsigned"]) == (4, 2), day
        assert {FACT, early} <= {c["fact"] for c in cards_of(rnd)}
        assert sorted(e["fact"] for e in ledger(rnd)["cards_unsigned"]) == sorted([FACT, early])
    # never released before: the same day is too late for it
    (tmp_path / "late").mkdir()
    other = Round(tmp_path / "late").setup(config=ON)
    written(other, waiting_line(FACT))
    other.write("plan.json", dict(other.read_json("plan.json"), prepared={"made": "2026-10-28"}))
    out = other.run_json("--today", "2026-11-20", "save", "--work", other.path)
    assert "unsigned" not in out["cards"] and out["cards"]["waiting"] == 1


def test_a_card_another_round_released_is_not_taken_for_this_rounds_own():
    st = {"cards_unsigned": [marked(round="S0001")]}
    own = dict(entry("w/x/y")["card"], claims=[CLAIM], may_go_unsigned=True)
    cme.note_waiting_cards(st, "S0002", [own], DAY, None, True)
    assert "released" not in st["cards_waiting"][0]


def test_a_plan_prepared_claims_first_asks_for_the_rewrite_and_no_other_does():
    st = {"cards_unsigned": [marked(doubt="2026-12-22")]}
    st["deck"] = {"url": URL, "rewrite": [{"fact": "a/b/c", "reason": "flagged", "tags": ["A-01"]}]}
    st["deck"]["suggested"] = {"w/x/y": {"text": "Say when.", "tags": ["WID-01"]}}
    assert [e["fact"] for e in cme.cards_rewrite(st)] == ["w/x/y", "a/b/c"]
    assert [e["fact"] for e in cme.cards_rewrite(st, gated=False)] == ["a/b/c"]


@pytest.mark.parametrize("first", [True, False])
def test_prepare_asks_for_it_only_when_the_round_is_written_claims_first(tmp_path, first):
    w = Learner(tmp_path / "w").setup(tmp_path, config={"mcqs": 1, "claims_first": first})
    path = w.store("data", "state.json")
    st = ledger_of(w)
    st["cards_unsigned"] = [marked(doubt="2026-12-22")]
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    w.open(today=PLAN_DAY)
    w.run_json("--today", PLAN_DAY, "prepare", "--work", w.path)
    asked = w.read_json("next", "plan.json").get("cards_rewrite") or []
    assert [e["fact"] for e in asked] == (["w/x/y"] if first else [])


def test_the_source_is_that_of_the_claim_the_card_waits_for(tmp_path):
    """A card on [a mechanism, a dose] links the page of the dose, not the mechanism's."""
    page_of = dict(url="https://example.org/dose")
    page_of["source"] = {"title": "Dose text", "body": "Widget guild", "year": 2019}
    folder = tmp_path / "x"
    claims_ = [new_claim("qc1"), new_claim("qc3", kind="dose", **page_of)]
    compose_one_card(folder, claims_ + [new_claim("qc4", kind="threshold")])
    kit = next(folder.rglob("kit_questions.md"))
    text = kit.read_text(encoding="utf-8")
    kit.write_text(
        re.sub(r"claims: qc1\b", "claims: qc1, qc3, qc4", text, count=1), encoding="utf-8"
    )
    cme.checks_compose(str(kit.parent), {}, "2026-12-13")
    text = (kit.parent / "evidence_questions.md").read_text(encoding="utf-8")
    v = cme.card_verdict(text, "widget/tuning/0")
    assert v["verdict"] == "waiting" and v["unsigned"] is True
    assert "https://example.org/dose" in v["source"] and "Dose text" in v["source"]
    assert v["date"] == "2019"


def test_switched_off_and_saved_again_the_card_waits_as_if_never_released():
    before = [dict(one("w/x/early"), unsigned_ok="2026-12-22"), one("w/x/other")]
    st = {"config": {}, "cards_waiting": json.loads(json.dumps(before))}
    own = dict(entry("w/x/y")["card"], claims=[ONE + "@WID-01a"], may_go_unsigned=True)
    cards, _ = cme.waiting_at_save(st, "S0002", DAY, None, [own], None, True)
    assert sorted(c["fact"] for c in cards) == ["w/x/early", "w/x/y"]
    sent = dict(json.loads(json.dumps(st)), deck={"sessions": ["S0002"]})
    assert cme.waiting_at_save(st, "S0002", DAY, None, [own], None, False) is None
    assert st["cards_unsigned"] == []
    assert {e["card"]["fact"]: e.get("released") for e in st["cards_waiting"]} == {
        "w/x/early": None,
        "w/x/other": None,
        "w/x/y": None,
    }
    # in the deck already (`save --deck`): the entries stay, to settle the mark there
    cme.waiting_at_save(sent, "S0002", DAY, None, [own], None, False)
    assert sorted(e["fact"] for e in sent["cards_unsigned"]) == ["w/x/early", "w/x/y"]


def test_a_judgement_older_than_a_week_waits_for_the_next_preparation():
    for ok, n in (("2026-12-22", 1), ("2026-12-15", 1), ("2026-12-14", 0), ("2027-01-02", 0)):
        st = {"cards_waiting": [dict(entry("w/x/y"), unsigned_ok=ok)]}
        assert len(cme.release_unsigned_cards(st, "S0002", DAY)) == n, ok
    # judged again, it gets the new day; a round's own card counts from the day it was prepared
    st = {"config": {}, "cards_waiting": [dict(entry("w/x/y"), unsigned_ok="2026-12-01")]}
    assert cme.settle_unsigned_cards(st, {"unsigned": ["w/x/y"]}, DAY) == 1
    assert st["cards_waiting"][0]["unsigned_ok"] == "2026-12-22"
    own = dict(entry("w/x/z")["card"], claims=[CLAIM], may_go_unsigned=True)
    made = cme.parse_date("2026-12-10")
    assert cme.waiting_at_save(st, "S0002", DAY, None, [own], made, True)[1]["unsigned"] == 1
    assert st["cards_waiting"][-1]["unsigned_ok"] == "2026-12-10"


def test_the_close_does_not_count_a_deleted_card():
    st = {"cards_unsigned": [marked(), marked("w/x/z")], "deck": {"deleted": ["w/x/y"]}}
    assert cme.cards_unsigned_at_close(st, "S0001")["count"] == 1
    st["deck"]["deleted"].append("w/x/z")
    assert cme.cards_unsigned_at_close(st, "S0001") is None


# ---- the setting ------------------------------------------------------------------------------------


def test_the_setting_is_off_by_default_and_true_or_false_only():
    assert cme.DEFAULT_CONFIG["unsigned_cards"] is False
    assert "unsigned_cards" in cme.CONTENT_NEUTRAL_CONFIG
    cme.check_setting_changes({"unsigned_cards": True})
    for bad in (None, "on", 1):
        with pytest.raises(cme.CmeError):
            cme.check_setting_changes({"unsigned_cards": bad})
    assert cme.unsigned_cards({"config": dict(ON)}) is True


# ---- the deck page ----------------------------------------------------------------------------------


MARK = cme.UNSIGNED_MARK


def unsigned_card(n, **more):
    c = round_card(n)
    out = dict(c, cloze=MARK + c["cloze"], unsigned=True, status="unsigned")
    out["source"] = "Widget society, Widget handbook, section 5 mg — https://example.org/widgets"
    return dict(out, **more)


def stored(n, log=None, **more):
    c = dict(reviewed(n, log, due="2026-11-20") if log else stored_card(n), **unsigned_card(n))
    return dict(c, **more)


def deck_of(out):
    return {k[6:]: v for k, v in out["db"].items() if k.startswith("cards/")}


def test_the_mark_is_one_text_in_the_page_and_the_engine(tmp_path):
    assert core(tmp_path, "DeckCore.UNSIGNED_MARK") == MARK


def test_the_notice_stands_above_the_card_before_and_after_the_answer(tmp_path):
    files = round_files(tmp_path, {"S0001": [unsigned_card(1)]})
    front = page(tmp_path, db={}, files=files)
    back = page(tmp_path, db={}, files=files, actions=["show-answer"])
    for out in (front, back):
        bar = out["ids"]["unsigned"]
        assert not bar["hidden"] and "<b>UNSIGNED</b>" in bar["html"]
        assert "No physician has signed" in bar["html"]
        assert 'href="https://example.org/widgets"' in bar["html"]
        assert "unsigned-mark" in out["ids"]["cloze"]["html"]
        assert MARK not in out["ids"]["cloze"]["html"]  # shown as the mark, not twice
    # before the answer the source's own words are not shown: they may give it away
    assert "5 mg" not in front["ids"]["unsigned"]["html"]
    (c,) = deck_of(back).values()
    assert c["unsigned"] is True and c["cloze"].startswith(MARK)
    plain = page(tmp_path, db=db_of(stored_card(1)), actions=["show-answer"])
    assert plain["ids"]["unsigned"]["hidden"] and "UNSIGNED" not in plain["ids"]["cloze"]["html"]


def test_the_notice_goes_when_the_next_card_is_a_signed_one(tmp_path):
    db = db_of(stored(1, GOOD4[:1]), stored_card(2))
    out = page(tmp_path, db=db, actions=["show-answer", "rate-3"])
    assert out["ids"]["unsigned"]["hidden"] and "UNSIGNED" not in out["ids"]["cloze"]["html"]


def test_either_sign_of_the_mark_is_enough(tmp_path):
    """The field lost (an older page stored the card), or the text without it: still marked."""
    for c in (stored(1, unsigned=None), stored(1, cloze=round_card(1)["cloze"])):
        out = page(tmp_path, db=db_of(c))
        assert not out["ids"]["unsigned"]["hidden"]
    got = core(
        tmp_path,
        "DeckCore.fromRound(%s, '2026-11-28', 0)"
        % json.dumps(unsigned_card(1, cloze=round_card(1)["cloze"])),
    )
    assert got["cloze"].startswith(MARK)


def test_successful_reviews_never_take_the_mark_off(tmp_path):
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      let c = %s;
      for (const d of ["2026-11-28", "2026-12-05", "2027-01-05", "2027-04-05", "2027-10-05"])
        c = DeckCore.review(c, 4, d, set);
      c = DeckComforts.bringBack(DeckComforts.retire(c, "2027-10-05"));
      [DeckCore.isUnsigned(c), c.cloze, c.reps]
    """
        % json.dumps(stored(1)),
    )
    assert out == [True, stored(1)["cloze"], 5]


def test_the_cram_and_every_list_show_the_mark(tmp_path):
    c = stored(1, GOOD4, tags=["WID"], due="2027-01-20")  # not due: only a cram shows it
    out = page(tmp_path, db=db_of(c), actions=[{"set": "tag-filter", "value": "WID"}, "cram"])
    assert not out["ids"]["cram-bar"]["hidden"]
    assert not out["ids"]["unsigned"]["hidden"]
    gone = dict(c, gone=TODAY, deleted={"on": TODAY, "old": False})
    retired = dict(stored(2, GOOD4), retired=True, retired_on="2026-11-01")
    out = page(tmp_path, db=db_of(gone, retired))
    for where in ("deleted-list", "retired-list"):
        assert "unsigned-mark" in out["ids"][where]["html"]


def test_a_signature_takes_the_mark_off_and_nothing_else(tmp_path):
    c, other = stored(1, GOOD4), stored(2, GOOD4)
    files = round_files(tmp_path, {})
    (files / "cards" / "signed.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "cards": [
                    {"id": c["id"], "session": c["session"], "signed": "2026-11-27"},
                    {"id": other["id"], "session": "S0009", "signed": "2026-11-27"},
                ],
            }
        ),
        encoding="utf-8",
    )
    out = page(tmp_path, db=db_of(c, other), files=files)
    got = deck_of(out)
    assert got[c["id"]] == dict(
        c, unsigned=False, signed="2026-11-27", cloze=round_card(1)["cloze"]
    )
    assert got[other["id"]] == other  # another version of the card was signed, not this one
    assert "no longer marked unsigned" in out["ids"]["status"]["text"]
    assert out["db"]["deck/summary"]["unsigned"] == [other["fact"]]
    again = page(tmp_path, db=out["db"], files=files)
    assert deck_of(again) == got


def test_a_card_in_doubt_leaves_review_and_comes_back_when_it_is_settled(tmp_path):
    c = stored(1, GOOD4)
    files = round_files(tmp_path, {})
    path = files / "cards" / "suspended.json"
    x = {"id": c["id"], "fact": c["fact"], "session": c["session"], "reason": "claim_doubt"}
    path.write_text(json.dumps({"schema": 1, "cards": [x]}), encoding="utf-8")
    out = page(tmp_path, db=db_of(c), files=files)
    assert deck_of(out)[c["id"]]["suspended"] == "claim_doubt"
    assert out["ids"]["n-due"]["text"] == "0"
    assert "in doubt" in out["ids"]["status"]["text"]
    assert "guideline" not in out["ids"]["status"]["text"]
    assert out["db"]["deck/summary"]["suspended"][0]["reason"] == "claim_doubt"
    path.write_text(json.dumps({"schema": 1, "cards": []}), encoding="utf-8")
    back = page(tmp_path, db=out["db"], files=files)
    assert deck_of(back)[c["id"]] == c


def test_the_summary_names_the_unsigned_cards_a_deleted_one_too(tmp_path):
    gone = stored(1, gone=TODAY, deleted={"on": TODAY, "old": False})
    laid = stored(3, gone=TODAY)  # replaced: it never comes back
    out = page(tmp_path, db=db_of(gone, stored(2), laid, stored_card(4)))
    want = sorted([stored(1)["fact"], stored(2)["fact"]])
    assert out["db"]["deck/summary"]["unsigned"] == want


def test_the_exports_carry_the_mark(tmp_path):
    cards = [stored(1), stored_card(2)]
    text = core(tmp_path, "DeckComforts.csv(%s)" % json.dumps(cards))
    rows = list(csv.DictReader(io.StringIO(text)))
    assert [r["unsigned"] for r in rows] == ["yes", ""]
    assert rows[0]["cloze"].startswith(MARK) and "https://example.org/widgets" in rows[0]["source"]
    anki = core(tmp_path, "DeckComforts.anki(%s)" % json.dumps(cards))
    assert anki == cme.anki_text(cards)  # the close's file and the deck's are one
    (row,) = [r for r in anki.splitlines() if "UNSIGNED" in r]
    assert row.startswith(MARK) and "clinical-cme::unsigned" in row
