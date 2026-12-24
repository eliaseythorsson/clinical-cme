# SPDX-License-Identifier: MIT
"""Issue #711 (the owner's decision of 2026-12-21; ADR 0033 as amended): a card held back only
because a claim it rests on is not yet signed waits, and is released when the signature comes.
`finish-prepare` writes it `waiting` (tests/test_claims_checks.py); `save` keeps it in the ledger's
`cards_waiting`; `claims --fetched` reads its claims' bank files with the owner's signatures and
names it signed; `finish-prepare` marks it; the next `save` releases it with its round's cards;
the close says how many wait and where to sign. Widgets and placeholders only, never guideline
text."""

import json
import os

from examples import cme
from second_reading import agreed_by_two
from test_cards import C_CARDS, CHECKED_SOURCE, Q_CARDS, closed, kit_c, kit_q, verdicts
from test_claims_plan import DAY, bank_file, claim, claims
from test_claims_signing import SLUG, sig, signed_file
from test_guideline_tags import Learner
from test_keys import play
from test_work_folder import Round, rnd  # noqa: F401  (the fixture)

FACT = "ferritin/iron-deficiency/threshold"  # Q1's card
OTHER = "lumbar-puncture/thunderclap-headache/timing"  # Q2's card
CLAIM = "rnd-0123456789abcdef@HEME-01a#2"


def waiting_line(fact, claims_=CLAIM):
    return "- %s | waiting | %s | 2021 | signature: %s\n" % (fact, CHECKED_SOURCE, claims_)


def ledger(rnd):
    return rnd.read_json("publish", "data", "state.json")


def seed(path, entries):
    """The store's ledger with `entries` as its waiting cards, as an earlier save left them."""
    with open(path, encoding="utf-8") as fh:
        st = json.load(fh)
    st["cards_waiting"] = entries
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(st, fh)


def entry(fact, rnd_id="S0000", signed=None, **card):
    out = {
        "card": dict(
            {
                "fact": fact,
                "item": "Q1",
                "type": "mcq",
                "topic": "WID-01",
                "subtopic": "WID-01a",
                "tags": ["WID-01"],
                "context": "When a widget hums.",
                "cloze": "{{c1::Colchicine}} is cleared in part by CYP3A4.",
                "source": "Widget society, Widget handbook",
                "date": "2025",
                "guideline": None,
                "status": "waiting",
                "from_gap": False,
                "gap": None,
                "session": rnd_id,
                "released": None,
                "update": False,
                "requested": False,
            },
            **card,
        ),
        "claims": [CLAIM],
        "round": rnd_id,
        "since": "2026-12-01",
    }
    if signed:
        out["signed"] = signed
    return out


def with_waiting(rnd):
    play(rnd)
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    rest = verdicts(OTHER, "secretitis/excision/margin")
    rnd.write("evidence_questions.md", rest + waiting_line(FACT))
    rnd.write("evidence_case.md", rest)
    return rnd


# ---- the verdict ---------------------------------------------------------------------------------


def test_a_waiting_line_is_read_with_its_source_date_and_claims():
    text = "## Cards\n\n" + waiting_line(FACT, CLAIM + ", lib-widget-7@WID-01a")
    assert cme.card_verdict(text, FACT) == {
        "verdict": "waiting",
        "source": CHECKED_SOURCE,
        "date": "2021",
        "claims": [CLAIM, "lib-widget-7@WID-01a"],
        "all": [CLAIM, "lib-widget-7@WID-01a"],
    }
    # with every claim of the card the bank holds: all of them are gated again at release
    both = waiting_line(FACT).rstrip("\n") + " | claims: %s, p1@WID-01a\n" % CLAIM
    v = cme.card_verdict("## Cards\n\n" + both, FACT)
    assert v["claims"] == [CLAIM] and v["all"] == [CLAIM, "p1@WID-01a"]
    for bad in (
        "- %s | waiting | %s | 2021\n" % (FACT, CHECKED_SOURCE),  # no claims
        "- %s | waiting | %s | 2021 | signature: rnd-1\n" % (FACT, CHECKED_SOURCE),  # no point
        "- %s | waiting | %s | 2021 | signature: a b@WID-01a\n" % (FACT, CHECKED_SOURCE),
        "- %s | waiting | %s | soon | signature: %s\n" % (FACT, CHECKED_SOURCE, CLAIM),
        "- %s | waiting | %s | 2021 | signature: %s | x: y\n" % (FACT, CHECKED_SOURCE, CLAIM),
    ):
        assert cme.card_verdict(bad, FACT) == {"verdict": None, "problem": "out of form"}


def test_the_part_counts_its_waiting_cards_and_does_not_go_back_for_them():
    cards = [{"fact": FACT}, {"fact": OTHER}]
    text = "## Cards\n\n" + waiting_line(FACT) + verdicts(OTHER).split("\n\n", 1)[1]
    counts = cme.card_checks(cards, text)
    assert counts["waiting"] == 1 and counts["verified"] == 1 and counts["unreached"] == 0
    assert cme.cards_need_recheck(counts) is False
    assert "1 waiting for a physician's signature" in cme.cards_line("e.md", counts)


# ---- save: the card waits in the ledger ------------------------------------------------------


def test_save_keeps_a_waiting_card_in_the_ledger_and_the_close_names_it(rnd):
    out = with_waiting(rnd).save()
    assert out["cards"] == {
        "released": 2,
        "sealed": 0,
        "dropped": 0,
        "unchecked": 0,
        "waiting": 1,
    }
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert FACT not in [c["fact"] for c in doc["cards"]]
    (got,) = ledger(rnd)["cards_waiting"]
    assert got["claims"] == [CLAIM] and got["round"] == "S0001" and "signed" not in got
    assert got["card"]["fact"] == FACT and got["card"]["status"] == "waiting"
    assert got["card"]["source"] == CHECKED_SOURCE and got["card"]["released"] is None
    assert FACT not in ledger(rnd).get("card_facts", {})  # not released: not the learner's yet
    again = rnd.save()  # run again: the round's own entry is written once
    assert again["cards"] == out["cards"] and len(ledger(rnd)["cards_waiting"]) == 1
    shut = closed(rnd)
    said = shut["cards_waiting"]
    assert (said["count"], said["new"]) == (1, 1) and said["sign"] == {"bank": "the claims bank"}
    assert said["line"].startswith("1 card waits for a signature") and "claims bank" in said["line"]


def test_the_close_points_the_owner_to_his_signing_page(tmp_path):
    rnd = Round(tmp_path).setup(config={"claims_signing": SLUG})
    with_waiting(rnd).save()
    said = closed(rnd)["cards_waiting"]
    link = "https://claude.ai/artifact/%s" % SLUG
    assert said["sign"] == {"page": SLUG, "link": link} and link in said["line"]


def test_an_old_ledger_has_nothing_waiting(rnd):
    play(rnd)
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    rnd.write("evidence_questions.md", verdicts(FACT, OTHER))
    rnd.write("evidence_case.md", verdicts("secretitis/excision/margin"))
    out = rnd.save()
    assert "waiting" not in out["cards"] and "cards_waiting" not in ledger(rnd)
    assert "cards_waiting" not in closed(rnd)


# ---- save: a card signed since is released with the round ---------------------------------------


def test_a_card_signed_since_is_released_with_the_next_rounds_cards(tmp_path):
    rnd = Round(tmp_path).setup()
    seed(
        rnd.store("data", "state.json"),
        [
            entry("widget/humming/interval", signed="2026-12-10"),
            entry("widget/humming/torque"),  # not signed yet: keeps waiting
            entry(OTHER, signed="2026-12-10"),  # the round releases this fact itself
        ],
    )
    play(rnd)
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    rnd.write("evidence_questions.md", verdicts(FACT, OTHER))
    rnd.write("evidence_case.md", verdicts("secretitis/excision/margin"))
    out = rnd.save()
    assert out["cards"]["released"] == 4 and out["cards"]["signed"] == 1
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    (late,) = [c for c in doc["cards"] if c["fact"] == "widget/humming/interval"]
    assert (late["status"], late["session"]) == ("verified", "S0001")
    assert late["released"] is not None and late["cloze"].endswith("is cleared in part by CYP3A4.")
    assert [c["fact"] for c in doc["cards"]].count(OTHER) == 1
    st = ledger(rnd)
    assert st["card_facts"]["widget/humming/interval"] == ["S0001"]
    left = {e["card"]["fact"]: e for e in st["cards_waiting"]}
    assert set(left) == {"widget/humming/interval", "widget/humming/torque"}
    assert left["widget/humming/interval"]["released"] == "S0001"
    again = rnd.save()  # run again: released once, and again
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert [c["fact"] for c in doc["cards"]].count("widget/humming/interval") == 1
    assert again["cards"]["signed"] == 1
    shut = closed(rnd)
    assert shut["cards"]["count"] == 4 and shut["cards_waiting"]["count"] == 1
    with open(shut["cards"]["anki"], encoding="utf-8") as fh:
        anki = fh.read()
    assert "is cleared in part by CYP3A4." in anki


def test_a_later_save_drops_the_cards_released_before(rnd):
    st = {"cards_waiting": [dict(entry("widget/humming/interval"), released="S0001")]}
    cme.note_waiting_cards(st, "S0002", [], cme.parse_date("2026-12-21"))
    assert st["cards_waiting"] == []


def test_with_flashcards_off_a_signed_card_keeps_waiting():
    st = {"cards_waiting": [entry("widget/humming/interval", signed="2026-12-10")]}
    st["config"] = {"flashcards": False}
    got = cme.waiting_at_save(st, "S0002", cme.parse_date("2026-12-21"), None, [])
    assert got is None and "released" not in st["cards_waiting"][0]


def test_the_list_is_capped_oldest_first():
    st = {"cards_waiting": [entry("w/x/%d" % n, rnd_id="S%04d" % n) for n in range(250)]}
    new = dict(entry("w/x/new")["card"], claims=[CLAIM])
    cme.note_waiting_cards(st, "S9999", [new], cme.parse_date("2026-12-21"))
    facts = [e["card"]["fact"] for e in st["cards_waiting"]]
    assert len(facts) == cme.CARDS_WAITING_MAX and facts[-1] == "w/x/new"
    assert "w/x/0" not in facts and "w/x/249" in facts


# ---- the preparation: the signatures are read and the cards marked ----------------------------


def test_the_fetch_reads_the_waiting_claims_subtopic_and_names_the_cards_signed(tmp_path):
    config = {"claims_first": True, "claims_signing": SLUG, "signed_only": True}
    w = Learner(tmp_path / "w").setup(tmp_path, config=dict({"mcqs": 1}, **config))
    seed(
        w.store("data", "state.json"),
        [
            dict(entry("widget/humming/interval"), claims=["d9@ZZZ-09a#1"]),
            dict(entry("widget/humming/torque"), claims=["d8@ZZZ-09a"]),
            # signed, but another claim of the card, not one it waited for, is disputed now
            dict(
                entry("widget/humming/pitch"),
                claims=["d9@ZZZ-09a#1"],
                all=["d9@ZZZ-09a#1", "p7@ZZZ-09a"],
            ),
        ],
    )
    w.open(today=DAY)
    w.run_json("--today", DAY, "prepare", "--work", w.path)
    out = claims(w)
    urls = [f["url"] for f in out["fetch"]]
    assert any(u.endswith("/claims/ZZZ/ZZZ-09a.jsonl") for u in urls)
    bank_file(
        w,
        "ZZZ-09a",
        [
            claim("d9", "ZZZ-09a#1", "corroborated", kind="dose"),
            claim("d8", "ZZZ-09a", "corroborated", kind="dose"),
            claim("p7", "ZZZ-09a", "corroborated"),
        ],
    )
    signed_file(
        w,
        [sig("d9", "ZZZ-09a#1", "sign"), sig("p7", "ZZZ-09a", "dispute", note="Another value.")],
    )
    out = claims(w, "--fetched")
    assert out["cards_waiting"] == {"waiting": 3, "signed": 1}
    got = w.read_json("next", cme.CARDS_SIGNED_FILE)
    assert got["facts"] == ["widget/humming/interval"] and set(got) == {
        "facts",
        "bank_read",
        "on",
    }
    claims(w)  # a new fetch: the earlier fetch's list is gone
    assert not os.path.exists(w.p("next", cme.CARDS_SIGNED_FILE))


def test_finish_prepare_marks_the_cards_found_signed():
    st = {"cards_waiting": [entry("widget/humming/interval"), entry("widget/humming/torque")]}
    day = cme.parse_date("2026-12-21")
    assert cme.mark_signed_cards(st, ["widget/humming/interval", "nope/x/y"], day) == 1
    assert st["cards_waiting"][0]["signed"] == "2026-12-21"
    assert "signed" not in st["cards_waiting"][1]
    assert cme.mark_signed_cards(st, ["widget/humming/interval"], day) == 0  # once


def test_a_save_run_again_that_no_longer_holds_a_card_back_drops_its_entry():
    st = {}
    day = cme.parse_date("2026-12-21")
    cme.note_waiting_cards(st, "S0002", [dict(entry("w/x/y")["card"], claims=[CLAIM])], day)
    assert len(st["cards_waiting"]) == 1
    cme.note_waiting_cards(st, "S0002", [], day)
    assert st["cards_waiting"] == []


def bank_of(*records):
    return cme.new_bank([cme.claim_record(r) for r in records])


def test_only_a_signature_lacking_makes_a_claim_wait():
    def dose(standing, **more):
        return claim("d1", "WID-01a", standing, kind="dose", **more)

    assert cme.claim_card_waits(bank_of(dose("corroborated")), "d1") is True
    # checked in one session only: a later round must read it again too
    assert cme.claim_card_waits(bank_of(dose("checked")), "d1") is False
    # contested and not read again: it may do nothing until read
    assert cme.claim_card_waits(bank_of(dose("contested")), "d1") is False
    # demoted (contested after a signature): signed again, it carries a card
    assert cme.claim_card_waits(bank_of(dose("contested", signed="2026-12-01")), "d1") is True
    assert cme.claim_card_waits(bank_of(dose("signed", signed="2026-12-01")), "d1") is False
    plain = claim("p1", "WID-01a", "corroborated", kind="mechanism")  # needs no signature
    assert cme.claim_card_waits(bank_of(plain), "p1") is False


def test_a_new_waiting_card_never_replaces_one_signed_and_not_yet_released():
    st = {"cards_waiting": [entry("w/x/y", signed="2026-12-10")]}
    day = cme.parse_date("2026-12-21")
    cme.note_waiting_cards(st, "S0002", [dict(entry("w/x/y")["card"], claims=[CLAIM])], day)
    (kept,) = st["cards_waiting"]
    assert kept["round"] == "S0000" and kept["signed"] == "2026-12-10"
    # one not signed yet is replaced by the newer card
    st = {"cards_waiting": [entry("w/x/y")]}
    cme.note_waiting_cards(st, "S0002", [dict(entry("w/x/y")["card"], claims=[CLAIM])], day)
    (kept,) = st["cards_waiting"]
    assert kept["round"] == "S0002"


def test_a_fact_the_learner_has_meanwhile_waits_no_more():
    st = {
        "cards_waiting": [entry("w/x/y"), entry("w/x/z")],
        "card_facts": {"w/x/y": ["S0001"]},
    }
    assert [e["card"]["fact"] for e in cme.cards_still_waiting(st)] == ["w/x/z"]
    cme.note_waiting_cards(st, "S0002", [], cme.parse_date("2026-12-21"))
    assert [e["card"]["fact"] for e in st["cards_waiting"]] == ["w/x/z"]


def test_a_card_on_a_dose_and_another_round_claim_is_released_when_the_dose_is_signed(tmp_path):
    """The reviewer's case (#729): the card rests on the round's dose (waiting) and on another of
    the round's own claims, corroborated within the round but entered in the bank as checked."""
    dose, plain = "rnd-00000000000000d1", "rnd-00000000000000p1"
    e = dict(
        entry("widget/humming/interval"),
        claims=[dose + "@WID-01a"],
        all=[dose + "@WID-01a", plain + "@WID-01a"],
    )
    path = str(tmp_path / cme.CARDS_SIGNED_FILE)

    def bank(standing="checked"):
        return bank_of(
            claim(dose, "WID-01a", "signed", kind="dose", signed="2026-12-20"),
            claim(plain, "WID-01a", standing, kind="recommendation"),
        )

    st = {"cards_waiting": [e]}
    assert cme.claims_cards_signed(bank(), st, path) == {"waiting": 1, "signed": 1}
    # the dose not signed yet: it keeps waiting where signatures are required (#840)
    strict = dict(st, config={"signed_only": True})
    unsigned = bank_of(
        claim(dose, "WID-01a", "corroborated", kind="dose"),
        claim(plain, "WID-01a", "checked", kind="recommendation"),
    )
    assert cme.claims_cards_signed(unsigned, strict, path) == {"waiting": 1, "signed": 0}
    st["figure_forms"] = agreed_by_two(unsigned["claims"][0])
    assert cme.claims_cards_signed(unsigned, st, path) == {"waiting": 1, "signed": 0, "unsigned": 1}
    # the other claim withdrawn, lapsed, contested, disputed or missing: it is not released
    for standing in ("withdrawn", "lapsed", "contested"):
        assert cme.claims_cards_signed(bank(standing), st, path)["signed"] == 0, standing
    disputed = bank()
    disputed["claims"][1]["dispute"] = {"who": "S0003"}
    assert cme.claims_cards_signed(disputed, st, path)["signed"] == 0
    # the other claim has since become a dose (an edit, a new kind): the full gate, unsigned
    redosed = bank_of(
        claim(dose, "WID-01a", "signed", kind="dose", signed="2026-12-20"),
        claim(plain, "WID-01a", "checked", kind="dose"),
    )
    assert cme.claims_cards_signed(redosed, st, path) == {"waiting": 1, "signed": 0}
    alone = bank_of(claim(dose, "WID-01a", "signed", kind="dose", signed="2026-12-20"))
    assert cme.claims_cards_signed(alone, st, path)["signed"] == 0
    # a claim held in the bank before the round (not `rnd-`) still needs the full gate
    held = dict(e, all=[dose + "@WID-01a", "p7@WID-01a"])
    other = bank_of(
        claim(dose, "WID-01a", "signed", kind="dose", signed="2026-12-20"),
        claim("p7", "WID-01a", "checked", kind="recommendation"),
    )
    assert cme.claims_cards_signed(other, {"cards_waiting": [held]}, path)["signed"] == 0
