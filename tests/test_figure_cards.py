# SPDX-License-Identifier: MIT
"""Issue #773: in a round not written claims first, a card on a dose, a threshold or another figure
is read by one helper only, the round's checker. It goes to the learner once the checker of a later
round, another helper, has read it alike in its source. The refusals come first. Placeholders only,
never guideline text."""

import json
from pathlib import Path

import pytest

from examples import cme
from test_cards import C_CARDS, CHECKED_SOURCE, Q_CARDS, card, closed, kit_c, kit_q, verdicts
from test_deck import SUMMARY, URL, close, page_round
from test_guideline_tags import Learner, lines
from test_keys import play
from test_requested_cards import ask
from test_turn import Turns
from test_turn import at as clock
from test_turn import play as play_turns
from test_turn_prepare import put_back, take_aside, turn
from test_unsigned_cards import CASE, OTHER, cards_of, ledger
from test_work_folder import Round

DAY = cme.parse_date("2026-12-22")
FACT = "ferritin/iron-deficiency/threshold"
CUT = "Stop widgetol in adults when the torque is above {{c1::5.5 mmol/L}}."
CONTEXT = "When a widget hums."
EARLIER = "widget/humming/torque"
AGREES = {
    "figures": [{"n": "5.5", "sign": ">", "unit": "mmol/L"}],
    "who": "adults",
}


def held(fact=EARLIER, rnd="S0000", **more):
    c = dict.fromkeys(cme.CARD_SHAPE)
    c.update(fact=fact, cloze=CUT, context=CONTEXT, source=CHECKED_SOURCE, date="2021", tags=["X"])
    c.update(status="verified", topic="HEME-01", session=rnd, update=False, item="Q1")
    return dict(
        {"card": c, "round": rnd, "since": "2026-12-20", "tries": 0, "form": AGREES}, **more
    )


def with_figure(rnd, **fields):
    """The round played, its first card on a figure, every card verified by its checker."""
    play(rnd)
    first = card("Q1", FACT, **dict({"cloze": CUT, "context": CONTEXT}, **fields))
    rnd.write("kit_questions.md", kit_q(first, Q_CARDS[1]))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    for name in ("evidence_questions.md", "evidence_case.md"):
        rnd.write(name, verdicts(FACT, OTHER, CASE))
    return rnd


def seeded(rnd, *entries, **config):
    path = Path(rnd.store("data", "state.json"))
    st = json.loads(path.read_text(encoding="utf-8"))
    st["cards_reread"] = list(entries)
    st["config"].update(config)
    path.write_text(json.dumps(st), encoding="utf-8")
    return rnd


def answered(rnd, **line):
    """What the round's checker wrote of the one earlier card it was handed."""
    st = json.loads(Path(rnd.store("data", "state.json")).read_text(encoding="utf-8"))
    assert cme.write_cards_to_read(rnd.path, st, "S0001")
    row = dict({"id": "card-S0000-widget-humming-torque"}, **line)
    rnd.write(cme.CARDS_READ, json.dumps(row) + "\n")
    return rnd


def facts(rnd):
    return [c["fact"] for c in cards_of(rnd)]


# ---- one reader is not enough ------------------------------------------------------------------------


def test_a_card_on_a_figure_its_own_checker_verified_is_kept_back(tmp_path):
    rnd = Round(tmp_path).setup()
    out = with_figure(rnd).save()
    assert out["cards"]["released"] == 2 and out["cards"]["second_reading"] == 1
    assert sorted(facts(rnd)) == sorted([OTHER, CASE])
    st = ledger(rnd)
    (e,) = st["cards_reread"]
    assert e["card"]["fact"] == FACT and e["round"] == "S0001" and "read" not in e
    assert FACT not in st["card_facts"]
    assert any("second helper" in w and CUT[:12] not in w for w in out["warnings"])
    assert rnd.save()["cards"] == out["cards"] and ledger(rnd)["cards_reread"] == [e]
    assert "torque" not in Path(closed(rnd)["cards"]["anki"]).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "said",
    [
        {"cloze": "Give widgetol {{c1::5 mg}} daily."},
        {"cloze": "Give {{c1::widgetol}} at 5 mg daily."},
        {"cloze": "Give {{c1::half a tablet}} of widgetol."},
        {"cloze": "Tune it when the share is {{c1::below 40%}}."},
        {"cloze": "Give {{c1::widgetol}} first.", "context": "The dose is 5 mg."},
    ],
)
def test_what_counts_as_a_figure(said):
    c = dict(held()["card"], **said)
    assert cme.card_has_figure(c)
    assert not cme.card_has_figure(dict(c, cloze="Give {{c1::widgetol}} first.", context="A hum."))


def test_the_same_helper_twice_is_one_reading(tmp_path):
    """The round's own checker answers for the round's own card: never asked, never taken."""
    st = {"cards_reread": [held(rnd="S0001")], "config": {}}
    assert cme.cards_to_read(st, "S0001") == []
    assert cme.write_cards_to_read(str(tmp_path), st, "S0001") is None
    row = {"id": "card-S0001-widget-humming-torque", "verdict": "confirmed", "reading": AGREES}
    (tmp_path / cme.CARDS_READ).write_text(json.dumps(row), encoding="utf-8")
    cme.take_card_readings(str(tmp_path), st, "S0001", DAY)
    assert st["cards_reread"] == [held(rnd="S0001")]
    marked = {"cards_reread": [held(rnd="S0001", read="2026-12-22")], "config": {}}
    assert cme.release_reread(marked, "S0001", DAY, lambda e: False) == []


@pytest.mark.parametrize(
    "line, left",
    [
        ({"verdict": "changed", "says": "x"}, 0),
        ({"verdict": "overstated", "says": "x"}, 0),
        ({"verdict": "confirmed", "reading": dict(AGREES, who="children on widgetol")}, 0),
        (
            {
                "verdict": "confirmed",
                "reading": dict(AGREES, figures=[dict(AGREES["figures"][0], sign="<")]),
            },
            0,
        ),
        (
            {
                "verdict": "confirmed",
                "reading": dict(AGREES, figures=[dict(AGREES["figures"][0], unit="mg/dL")]),
            },
            0,
        ),
        ({"verdict": "confirmed"}, 1),  # no reading written: asked again
        # what the card does not say, or in no list of the form's: never agreed, and asked again
        ({"verdict": "confirmed", "reading": dict(AGREES, names=["about"])}, 1),
        ({"verdict": "confirmed", "reading": dict(AGREES, figures=[])}, 1),
        ({"verdict": "unreachable", "tried": "x"}, 1),
        ({"verdict": "yes"}, 1),
    ],
)
def test_a_second_reading_that_does_not_agree_releases_nothing(tmp_path, line, left):
    rnd = seeded(Round(tmp_path).setup(), held())
    answered(with_figure(rnd), **line).save()
    assert EARLIER not in facts(rnd)
    kept = [e for e in ledger(rnd)["cards_reread"] if e["round"] == "S0000"]
    assert len(kept) == left and all(e["tries"] == 1 and "read" not in e for e in kept)


def test_a_source_nobody_can_open_is_tried_three_times_and_the_card_dropped(tmp_path):
    st, seen = {"cards_reread": [held()], "config": {}}, []
    for n in range(1, 5):
        cme.write_cards_to_read(str(tmp_path), st, "S%04d" % n)
        (tmp_path / cme.CARDS_READ).write_text("", encoding="utf-8")
        cme.take_card_readings(str(tmp_path), st, "S%04d" % n, DAY)
        seen.append(len(st["cards_reread"]))
    assert seen == [1, 1, 0, 0]


def test_an_answer_counts_only_for_the_card_as_it_was_handed_out(tmp_path):
    st = {"cards_reread": [held()], "config": {}}
    row = {"id": "card-S0000-widget-humming-torque", "verdict": "confirmed", "reading": AGREES}
    for name, change in (("other text", "Start"), ("never handed", None)):
        folder = tmp_path / name
        folder.mkdir()
        if change:
            cme.write_cards_to_read(str(folder), st, "S0002")
            st["cards_reread"][0]["card"]["cloze"] = CUT.replace("Stop", change)
        (folder / cme.CARDS_READ).write_text(json.dumps(row), encoding="utf-8")
        cme.take_card_readings(str(folder), st, "S0002", DAY)
        (e,) = st["cards_reread"]
        assert "read" not in e and e["tries"] == 0, name


def test_a_rewrite_sent_by_a_preparation_is_that_rounds_own():
    st = {"cards_reread": [held(rnd="S0005-rw1a2b")], "config": {}}
    assert cme.cards_to_read(st, "S0005") == [] and len(cme.cards_to_read(st, "S0006")) == 1


def test_without_helpers_nobody_reads_a_card_a_second_time(tmp_path):
    off = {"cards_reread": [held()], "config": {"helpers": False}}
    assert cme.write_cards_to_read(str(tmp_path), off, "S0002") is None
    cme.write_cards_to_read(str(tmp_path), dict(off, config={}), "S0002")
    row = {"id": "card-S0000-widget-humming-torque", "verdict": "confirmed", "reading": AGREES}
    (tmp_path / cme.CARDS_READ).write_text(json.dumps(row), encoding="utf-8")
    cme.take_card_readings(str(tmp_path), off, "S0002", DAY)
    assert off["cards_reread"] == [held()]
    (tmp_path / "r").mkdir()
    rnd = Round(tmp_path / "r").setup(config={"helpers": False})
    out = with_figure(rnd).save()
    assert FACT not in facts(rnd) and any("helper agents are off" in w for w in out["warnings"])


def test_cards_from_past_rounds_are_kept_beside_each_other():
    st, cards = {"config": {}}, [held(fact="w/x/%s" % f)["card"] for f in "ab"]
    for c in cards:
        cme.hold_unread(st, "backfill", [c], lambda c: False, DAY, again=False)
    assert [e["card"]["fact"] for e in st["cards_reread"]] == ["w/x/a", "w/x/b"]


def test_a_learner_who_requires_signatures_gets_no_such_card(tmp_path):
    rnd = Round(tmp_path).setup(config={"signed_only": True})
    out = with_figure(rnd).save()
    assert sorted(facts(rnd)) == sorted([OTHER, CASE]) and not ledger(rnd).get("cards_reread")
    assert any("requires a physician's signature" in w for w in out["warnings"])
    st = {"cards_reread": [held(read="2026-12-22")], "config": {"signed_only": True}}
    assert cme.release_reread(st, "S0002", DAY, lambda e: False) == []


# ---- two helpers agree -------------------------------------------------------------------------------


def test_the_next_rounds_checker_releases_it_and_its_source_line_says_nobody_signed(tmp_path):
    rnd = seeded(Round(tmp_path).setup(), held())
    answered(with_figure(rnd), verdict="confirmed", reading=AGREES)
    out = rnd.save()
    assert out["cards"]["read_twice"] == 1 and out["cards"]["second_reading"] == 1
    (c,) = [c for c in cards_of(rnd) if c["fact"] == EARLIER]
    assert c["signed"] is False and c["session"] == "S0001" and c["released"]
    assert ledger(rnd)["card_facts"][EARLIER] == ["S0001"]
    again = rnd.save()  # a save run again gives the same cards
    assert again["cards"] == out["cards"] and facts(rnd).count(EARLIER) == 1
    anki = Path(closed(rnd)["cards"]["anki"]).read_text(encoding="utf-8")
    (row,) = [x for x in anki.splitlines() if "torque" in x]
    assert "No physician has signed this fact." in row


def test_a_fact_the_learner_has_or_deleted_meanwhile_is_not_released(tmp_path):
    st = {"cards_reread": [held(read="2026-12-22")], "config": {}}
    assert cme.release_reread(st, "S0002", DAY, lambda e: True) == [] == st["cards_reread"]


def test_a_card_read_twice_is_not_pushed_out_by_a_new_one_on_its_fact():
    st = {"cards_reread": [held(read="2026-12-22")], "config": {}}
    go, n = cme.hold_unread(st, "S0002", [held()["card"]], lambda c: False, DAY)
    assert (go, n) == ([], 1) and st["cards_reread"] == [held(read="2026-12-22")]


def test_a_requested_card_on_a_figure_waits_too(tmp_path):
    rnd = Round(tmp_path).setup()
    play(rnd)
    ask(rnd, card("Q1", "widget/asked/dose", cloze=CUT), checked=["widget/asked/dose"])
    rnd.save()
    assert facts(rnd) == []
    assert [e["card"]["fact"] for e in ledger(rnd)["cards_reread"]] == ["widget/asked/dose"]
    ask(  # asked for in the reflection turn, after the save
        rnd,
        card("Q1", "widget/asked/dose", cloze=CUT),
        card("Q1", "widget/asked/limit", cloze=CUT.replace("5.5", "6.5")),
        checked=["widget/asked/dose", "widget/asked/limit"],
    )
    closed(rnd)
    assert facts(rnd) == []
    kept = [e["card"]["fact"] for e in ledger(rnd)["cards_reread"]]
    assert kept == ["widget/asked/dose", "widget/asked/limit"]


@pytest.mark.parametrize("home", ["own", "page"])
def test_the_deck_is_told_and_an_older_deck_page_says_it_in_the_source(tmp_path, home):
    rnd = page_round(tmp_path, home=home, cards_reread=[held()])
    answered(rnd, verdict="confirmed", reading=AGREES).save()
    close(rnd, {"url": URL, "summary": SUMMARY} if home == "own" else None)
    folder = "deck" if home == "own" else "publish"
    sent = rnd.read_json(folder, "cards", "S0001.json")["cards"]
    (c,) = [c for c in sent if c["fact"] == EARLIER]
    assert c["signed"] is False
    assert ("No physician has signed this fact." in c["source"]) is (home == "own")


# ---- who is handed them ------------------------------------------------------------------------------


def test_the_first_checker_of_a_round_is_handed_the_list_and_no_other(tmp_path):
    t = Turns(tmp_path).setup()
    seeded(t, held())
    outs = play_turns(t, until="asked")
    checkers = [h for h in outs["sent_first"]["next"]["helpers"] if h["role"] == "checker"]
    assert "figure_readings.md" in checkers[0]["brief"] and cme.CARDS_READ in checkers[0]["brief"]
    assert not any(cme.CARDS_READ in h["brief"] for h in checkers[1:])
    assert "widget" not in checkers[0]["brief"]
    (row,) = [json.loads(x) for x in Path(t.p(cme.CARDS_TO_READ)).read_text().splitlines()]
    assert row["statement"] == "Stop widgetol in adults when the torque is above 5.5 mmol/L."


def test_a_key_on_a_figure_is_read_again_before_it_is_marked(tmp_path):
    t = Turns(tmp_path).setup()
    play_turns(t, until="asked")
    sealed = Path(t.p("sealed_questions.md"))
    text = sealed.read_text(encoding="utf-8")
    assert cme.keys_read_once(t.path, "sealed_questions.md") == []
    sealed.write_text(
        text.replace("Correct: B.", "Correct: B. Stop above 5.5 mmol/L.", 1), encoding="utf-8"
    )
    assert cme.keys_read_once(t.path, "sealed_questions.md") == ["Q1"]
    out = t.turn("--label", "answer", "--at", clock("08:10"), input="Q1 a, Q2 b, Q3 c")
    said = out["next"]["verify"]
    assert "The key of Q1 rests on a dose" in said
    assert "mark no answer down" in said  # no evidence file: the examiner is its first reader
    # a round checked claims first says so itself
    t.write("evidence_questions.md", cme.CHECKS_HEADER + "\n")
    assert cme.keys_read_once(t.path, "sealed_questions.md") == []


def test_the_checker_of_a_round_prepared_ahead_reads_them_and_its_save_releases(tmp_path):
    w = seeded(Learner(tmp_path / "w").setup(tmp_path), held())
    turn(w, "--store", w.store())
    listed = w.listed()
    w.draft(lines(listed))
    names = ["evidence_questions.md", "evidence_case.md"]
    kept = take_aside(w, names)
    briefs = [h["brief"] for h in turn(w)["next"]["helpers"]]
    assert [w.p("next", cme.CARDS_READ) in b for b in briefs] == [True] + [False] * (
        len(briefs) - 1
    )
    put_back(w, kept)
    row = {"id": "card-S0000-widget-humming-torque", "verdict": "confirmed", "reading": AGREES}
    w.write(str(Path("next") / cme.CARDS_READ), json.dumps(row) + "\n")
    assert turn(w)["phase"] == "prepared"
    (e,) = w.read_json("publish", "data", "state.json")["cards_reread"]
    assert e["read"] and "released" not in e
    st = {"cards_reread": [e], "config": {}}
    (c,) = cme.release_reread(st, "S0007", DAY, lambda e: False)
    assert c["session"] == "S0007" and c["signed"] is False


# ---- the two forms -----------------------------------------------------------------------------------


READS = "\n  reading: %s"


def test_the_rounds_own_checker_fills_in_the_first_form(tmp_path):
    """Under its verdict line; one that is not what the card says is none."""
    for name, reading, kept in (
        ("sound", AGREES, True),
        ("other", dict(AGREES, who="children"), False),
        ("none", None, False),
    ):
        (tmp_path / name).mkdir()
        rnd = with_figure(Round(tmp_path / name).setup())
        path = Path(rnd.p("evidence_questions.md"))
        text = path.read_text(encoding="utf-8")
        (line,) = [x for x in text.splitlines() if x.startswith("- %s |" % FACT)]
        said = line + (READS % json.dumps(reading) if reading else "")
        path.write_text(text.replace(line, said), encoding="utf-8")
        out = rnd.save()
        (e,) = ledger(rnd)["cards_reread"]
        assert (e.get("form") == AGREES) is kept and FACT not in facts(rnd), name
        assert out["cards"]["released"] == 2, name


def answer(folder, st, sid, reading):
    folder.mkdir(exist_ok=True)
    assert cme.write_cards_to_read(str(folder), st, sid)
    (row,) = [json.loads(x) for x in (folder / cme.CARDS_TO_READ).read_text().splitlines()]
    assert "form" not in row and "reading" not in row  # the reader is blind to the first
    line = {"id": row["id"], "verdict": "confirmed", "reading": reading}
    (folder / cme.CARDS_READ).write_text(json.dumps(line), encoding="utf-8")
    return cme.take_card_readings(str(folder), st, sid, DAY)


def test_a_card_nobodys_form_is_kept_of_needs_two_later_readers(tmp_path):
    e = held()
    del e["form"]
    st = {"cards_reread": [e], "config": {}}
    assert answer(tmp_path, st, "S0002", AGREES) == {"agreed": 0, "dropped": 0, "again": 1}
    assert cme.release_reread(st, "S0002", DAY, lambda e: False) == []
    assert cme.cards_to_read(st, "S0002") == []  # not by the same reader again
    assert answer(tmp_path, st, "S0003", AGREES)["agreed"] == 1
    assert len(cme.release_reread(st, "S0003", DAY, lambda e: False)) == 1


@pytest.mark.parametrize("first", ["his own", "the same", "none"])
def test_no_wrong_pair_of_the_reviews_releases_an_earlier_card(tmp_path, first):
    from test_two_readings import THROUGH_TO_THE_CARD, form

    for n, (said, right, wrong, who) in enumerate(THROUGH_TO_THE_CARD):
        people = "children" if "children" in said else "adults on widgetol"
        wrong = form(wrong, who or people)
        e = held(form={"his own": form(right, people), "the same": wrong, "none": None}[first])
        e["card"].update(cloze=said.replace("ive", "{{c1::ive}}", 1), context="")
        st = {"cards_reread": [e], "config": {}}
        for sid in ("S0002", "S0003", "S0004"):
            if cme.cards_to_read(st, sid):
                assert answer(tmp_path / str(n), st, sid, wrong)["agreed"] == 0, said
        assert cme.release_reread(st, "S0005", DAY, lambda e: False) == [], said


@pytest.mark.parametrize(
    "said",
    [
        "biweekly",
        "t.d.s.",
        "Q3W",
        "quarterly",
        "weekly, never daily",
        "twice as much",
        "bd",
        "nightly",
    ],
)
def test_how_often_alone_is_a_figure(said):
    for limit in (
        "aged sixty or over",
        "at least three times",
        "more than two",
        "at a pH below seven",
    ):
        assert cme.card_has_figure({"cloze": "Give {{c1::widgetol}} %s." % limit})
    assert cme.card_has_figure({"cloze": "Give {{c1::widgetol}} %s." % said})
    assert cme.card_has_figure({"cloze": "Start {{c1::widgetol}} at a score of four or more."})
    assert not cme.card_has_figure({"cloze": "{{c1::Widgetol}} binds IL-6, e.g. in covid-19."})
