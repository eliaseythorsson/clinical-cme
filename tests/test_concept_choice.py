# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Which concept the Under the hood explanation is on (#931; rule 17, ADR 0017): none again within four calendar
months of the day it was given, by any of its names; the learner's misses as hints; and the history in a store file
of its own. The tests run the real commands on made-up data."""

import json
import os

import pytest

from conftest import CME
from examples import CONCEPT_NAMES, cme, concept_checked, concept_sentence, concept_text
from test_author_claims import decided
from test_claims_checks import bank, checks, cited_round, read, rechecked, write
from test_claims_out import POINT
from test_concept_explanation import FILE, ON, explain, given, learner, new_session, prepare
from test_finish_prepare import DAY, Next
from test_turn import DAY as TURN_DAY
from test_turn_labels import STOP, advance, finish

HISTORY = os.path.join("publish", "data", "concepts.json")


def row(sid, day, concept, *also):
    return {"session": sid, "date": day, "concept": concept, "also": list(also)}


def note(sid, day, title, **more):
    """An entry of the page's library; without `more`, a note of a round before the explanations."""
    return dict({"session": sid, "date": day, "kind": "under_the_hood", "topic": None, "title": title,
                 "text": "A note."}, **more)  # fmt: skip


def planned(tmp_path, history=None, notes=(), edit=None, gen=1, today=DAY, **config):
    """A round planned for a learner who has had `history` (the store's file) and `notes` (the page's)."""
    os.makedirs(str(tmp_path), exist_ok=True)
    nxt = Next(tmp_path)
    nxt.init(today=DAY, config=dict(ON, **config))
    st = nxt.read_ledger()
    if history is not None:
        doc = {"kind": "concepts_given", "v": 1, "gen": gen, "given": history}
        nxt.write(os.path.join("store", "data", "concepts.json"), doc)
        st["concepts_gen"] = gen
    if edit:
        edit(st)
    nxt.write_ledger(st)
    page = nxt.read_json("store", "data", "page.json")
    nxt.write(os.path.join("store", "data", "page.json"), dict(page, library=list(notes)))
    nxt.open(today=today)
    nxt.run("--today", today, "prepare", "--work", nxt.path)
    return nxt


def written(nxt, text=None):
    """The round written and read, with its explanation."""
    import examples

    plan = nxt.read_json("next", "plan.json")
    for name, body in examples.sealed_files(nxt.read_ledger(), plan).items():
        nxt.write(os.path.join("next", name), body)
    cited_round(nxt.p("next"))
    decided(nxt)
    explain(nxt.p("next"), text)
    return nxt


def concepts(nxt):
    return nxt.read_json("next", "plan.json")["concepts"]


def past(nxt):
    return cme.checks_lines(nxt.p("next", "concepts_past.jsonl"))


def lint(nxt, ok=False):
    folder = nxt.p("next")
    r = nxt.run("keys", folder, "--plan", nxt.p("next", "plan.json"), ok=ok)
    return [p for p in json.loads(r.stdout).get("problems") or [] if FILE in p]


def names(concept, also="none"):
    return concept_text("case").replace(
        CONCEPT_NAMES, "<!-- concept: %s | also: %s -->" % (concept, also)
    )


# ---------------------------------------------------------------- what the plan gives


def test_the_plan_gives_the_last_four_months_with_their_other_names_and_all_can_be_searched(
    tmp_path,
):
    history = [
        row("S0001", "2026-01-05", "Sundial", "gnomon"),
        row("S0002", "2026-10-02", "Hairspring", "balance spring"),
    ]
    nxt = planned(tmp_path, history)
    assert concepts(nxt)["recent"] == [
        {"concept": "Hairspring", "also": ["balance spring"], "given": "2026-10-02"}
    ]
    assert [(x["concept"], x.get("recent")) for x in past(nxt)] == [
        ("Hairspring", True),
        ("Sundial", None),
    ]
    assert "Hairspring" not in nxt.run("open", "--work", nxt.path, "--store", nxt.store()).stdout


def test_the_hints_are_the_open_gaps_and_the_errors_made_again(tmp_path):
    def missed(st):
        tid = next(t for d in st["blueprint"].values() for t in d["topics"])
        other = [t for d in st["blueprint"].values() for t in d["topics"]][-1]
        gap = {
            "id": "G0001",
            "topic": tid,
            "gap": "The oil thickens.",
            "opened": "2026-09-01",
            "date": "2026-10-01",
        }
        st["gaps"] = [
            gap,
            dict(gap, id="G0002", topic=other, gap="A worn pivot.", date="2026-09-01"),
        ]
        error = {"element": "the pivot", "category": "knowledge"}
        item = {"type": "focused", "topic": tid, "mastery": 2, "coding": {"errors": [error]}}
        once = dict(item, topic=other)
        st["sessions"] = [
            {"id": "S0001", "date": "2026-09-01", "items": [item, once]},
            {"id": "S0002", "date": "2026-10-01", "items": [item]},
        ]
        st["next_id"] = "S0003"

    nxt = planned(tmp_path, edit=missed)
    hints = concepts(nxt)["hints"]
    assert {g["gap"]: g.get("again") for g in hints["open_gaps"]} == {
        "The oil thickens.": True,
        "A worn pivot.": None,
    }
    (error,) = hints["repeated_errors"]  # the one missed once is none
    assert error["rounds"] == 2 and error["missed"] == ["the pivot"]


def test_with_the_setting_off_nothing_is_read_or_listed(tmp_path):
    nxt = planned(tmp_path, [row("S0001", "2026-10-02", "Hairspring")], under_the_hood=False)
    assert "concepts" not in nxt.read_json("next", "plan.json") and not past(nxt)


# ---------------------------------------------------------------- none again within four calendar months


@pytest.mark.parametrize(
    "given_on, today, rests",
    [
        ("2026-07-03", "2026-11-02", True),  # the day before
        ("2026-07-02", "2026-11-02", False),  # four months to the day
        ("2026-07-01", "2026-11-02", False),  # the day after
        ("2026-10-31", "2027-02-27", True),  # a month without such a day ends it on its last
        ("2026-10-31", "2027-02-28", False),
        ("2026-07-31", "2026-11-29", True),
    ],
)
def test_a_concept_is_refused_until_four_calendar_months_have_passed(
    tmp_path, given_on, today, rests
):
    nxt = written(planned(tmp_path, [row("S0001", given_on, "Escapement")], today=today))
    said = lint(nxt, ok=not rests)
    assert [("less than four calendar months ago" in line) for line in said] == [True] * rests
    assert "scapement" not in "".join(said)
    checks(nxt.p("next"))
    r = nxt.run("finish-prepare", "--work", nxt.path, ok=not rests)
    assert nxt.stashed() is not rests and "scapement" not in r.stdout


@pytest.mark.parametrize(
    "mine, also, refused",
    [
        ("anchor", "hair-springs", True),  # by another name of its own
        ("Spring, balance", "none", True),  # by another name of the other's
        ("the hairspring (HS)", "none", True),
        ("winding", "none", False),
    ],
)
def test_any_name_of_either_counts(tmp_path, mine, also, refused):
    history = [row("S0001", "2026-10-02", "Hairspring", "balance spring", "hair spring")]
    nxt = written(planned(tmp_path, history), names(mine, also))
    assert len(lint(nxt, ok=not refused)) == refused


def test_an_explanation_that_does_not_name_its_concept_is_refused(tmp_path):
    nxt = written(planned(tmp_path), concept_text("case").replace(CONCEPT_NAMES, ""))
    (line,) = lint(nxt)
    assert "nothing names its concept" in line
    write(nxt.p("next"), FILE, names("none", "none").replace("concept: none", "concept: "))
    assert "nothing names its concept" in lint(nxt)[0]


def test_a_recent_concept_under_another_name_goes_back_and_is_then_left_out(tmp_path):
    nxt = written(planned(tmp_path, [row("S0001", "2026-10-02", "Tick regulator")]))
    folder = nxt.p("next")
    found = {
        "kind": "repeated_concept",
        "item": "case",
        "block": "case concept",
        "note": "the tick regulator",
    }
    checks(folder, findings={"concept": [found]})
    r, out = nxt.finish()
    assert out["revise"] is True and not nxt.stashed() and "regulator" not in r.stdout
    assert "the tick regulator" in read(folder, cme.CONCEPT_EVIDENCE)
    rechecked(folder, findings={"concept": [found]})
    _, out = nxt.finish("--revised")
    assert out["stashed"] is True and given(nxt) is None


# ---------------------------------------------------------------- one that comes back


@pytest.mark.parametrize("day, again", [("2026-01-05", True), (None, False)])
def test_one_that_comes_back_has_every_bank_claim_read_against_its_page_again(tmp_path, day, again):
    nxt = planned(tmp_path, [row("S0001", day, "escapement")] if day else None)
    last = concept_sentence(7, 4)  # which nothing leans on, so that it can be taken out
    held = bank("b1", "checked", statement="A wheel has a rim.", kind="mechanism", point=POINT)
    held["uses"] = {"key": False, "teach": True, "card": False, "why": []}
    doc = {"kind": "claims_plan", "items": [{"item": 1, "slot": "mcq", "claims": [held]}]}
    written(nxt, concept_text("case").replace(last, last.replace("[hc1]", "[hc1, b1]")))
    folder = nxt.p("next")
    write(folder, "claims_plan.json", json.dumps(doc))
    cme.checks_inputs(folder, FILE)
    listed = [
        c["id"] for c in cme.checks_lines(os.path.join(folder, "claims_to_check_concept.jsonl"))
    ]
    assert listed == (["hc1", "b1"] if again else ["hc1"])
    checks(folder)
    if again:
        concept_checked(folder, verdicts={"b1": {"verdict": "changed", "says": "it has none"}})
        uses = cme.checks_uses({"b1": held}, [], {"b1": {"verdict": "confirmed"}}, DAY)
        assert (
            uses["b1"] == held["uses"]
        )  # read again for the explanation alone, it may do no more than before
        _, out = nxt.finish()
        assert out["stashed"] is True and out["claims_out"]["readings"]["disagree"] == 1
        assert given(nxt)["text"].count("turns evenly") == 27  # its sentence is taken out


# ---------------------------------------------------------------- the history


def test_it_starts_from_the_notes_kept_and_each_round_is_in_it_once(tmp_path):
    notes = [
        note(
            "S0009",
            "2026-10-20",
            "how a cam lifts",
            text="",
            minutes=3,
            concept="Cam",
            also=["eccentric"],
        ),
        note("S0002", "2026-03-01", "How a bell rings"),
    ]
    # a ledger with nothing else to write of its own
    nxt = written(planned(tmp_path, notes=notes, edit=lambda st: st.update(claims_secret="a" * 64)))
    assert [x["concept"] for x in concepts(nxt)["recent"]] == ["Cam"]
    checks(nxt.p("next"))
    nxt.finish()
    doc = nxt.read_json(HISTORY)
    assert doc["given"] == [
        row("S0002", "2026-03-01", "How a bell rings"),
        dict(row("S0009", "2026-10-20", "Cam", "eccentric"), minutes=3),
    ]
    assert nxt.read_json("publish", "data", "state.json")["concepts_gen"] == doc["gen"] == 1
    assert "scapement" not in json.dumps(doc)  # what is prepared is not given
    assert "concepts" not in nxt.payload()["plan"]
    os.remove(nxt.p(HISTORY))
    nxt.write(os.path.join("store", "data", "concepts.json"), doc)
    nxt.finish()  # nothing new: it is not written again
    assert not os.path.exists(nxt.p(HISTORY))


@pytest.mark.parametrize("state", ["absent", "older", "damaged"])
def test_a_history_that_was_not_read_is_never_written_over(tmp_path, state):
    nxt = planned(tmp_path, [row("S0001", "2026-02-01", "Sundial")], gen=2)
    store = nxt.store("data", "concepts.json")
    if state == "absent":
        os.remove(store)
    elif state == "older":
        nxt.write(store, dict(nxt.read_json("store", "data", "concepts.json"), gen=1))
    else:
        nxt.write(store, "{")
    nxt.forget_job()
    page = nxt.read_json("store", "data", "page.json")
    nxt.write(
        os.path.join("store", "data", "page.json"),
        dict(page, library=[note("S0005", "2026-10-20", "Cam")]),
    )
    nxt.open(today=DAY)
    nxt.run("--today", DAY, "prepare", "--work", nxt.path)
    assert [x["concept"] for x in concepts(nxt)["recent"]] == ["Cam"]  # the page's list is gone by
    written(nxt)
    checks(nxt.p("next"))
    _, out = nxt.finish()
    assert out["stashed"] is True and not os.path.exists(nxt.p(HISTORY))


def test_it_is_known_by_its_content_whatever_the_tool_named_it(tmp_path):
    nxt = planned(tmp_path, [row("S0001", "2026-10-02", "Sundial")])
    os.replace(nxt.store("data", "concepts.json"), nxt.store("file-7.json"))
    nxt.forget_job()
    nxt.open(today=DAY)
    nxt.run("--today", DAY, "prepare", "--work", nxt.path)
    assert [x["concept"] for x in concepts(nxt)["recent"]] == ["Sundial"]


def test_a_concept_given_twice_is_one_and_counts_from_the_last(tmp_path):
    nxt = planned(tmp_path, [
        row("S0001", "2026-01-05", "Cam", "eccentric"), row("S0007", "2026-10-02", "Eccentric wheel", "cams")
    ])  # fmt: skip
    (one,) = past(nxt)
    assert (one["last"], one["times"], one["recent"]) == ("2026-10-02", 2, True)
    assert set(one["also"]) == {"Cam", "eccentric", "cams"}


def test_the_ledger_does_not_grow_with_it(tmp_path):
    sizes = []
    for n in (1, 400):
        history = [row("S%04d" % k, "2020-01-01", "Wheel %d" % k) for k in range(1, n + 1)]
        nxt = written(planned(tmp_path / str(n), history, [note("S0900", "2026-10-20", "Cam")]))
        checks(nxt.p("next"))
        nxt.finish()
        assert len(nxt.read_json(HISTORY)["given"]) == n + 1
        st = nxt.read_json("publish", "data", "state.json")
        st.pop("claims_secret", None)
        sizes.append(len(json.dumps(st)))
    assert sizes[0] == sizes[1]


@pytest.mark.parametrize("stopped", [False, True])
def test_the_day_that_counts_is_the_day_it_was_given(tmp_path, stopped):
    """Prepared on one day and played on another; stopped before its item, it was never given."""
    played, t = "2026-11-20", learner(tmp_path)
    prepare(t)
    assert not os.path.exists(t.p(HISTORY))
    new_session(t)
    out = t.turn("--store", t.store(), today=played)
    while out["phase"] not in ("case", "reflection"):
        out = advance(t, out, {})
    if stopped:
        out = t.turn("--label", "end-round", input=STOP)
    finish(t, out)
    t.turn("--prepare")
    recent = concepts(t)["recent"]
    if stopped:
        assert recent == [] and not past(t)
        return
    assert recent == [
        {"concept": "escapement", "also": ["deadbeat", "clock release"], "given": played}
    ]
    assert played != TURN_DAY
    assert "escapement" not in json.dumps(t.read_json("publish", "data", "state.json"))


def test_the_checker_and_the_author_are_told_where_it_is():
    here = os.path.join(os.path.dirname(CME), os.pardir, "references")
    for name in ("item_check.md", "standards_concept.md"):
        assert "concepts_past.jsonl" in read(here, name)
    for name in ("preparing.md", "prepare_only.md", "publishing.md", "store.md"):
        assert "data/concepts.json" in read(here, name)


def test_what_an_older_install_strips_from_the_page_is_put_back_from_the_stores_file(tmp_path):
    """An engine before #931 writes the page file without an explanation's length and its concept's names. A later
    preparation of this one has the names in the store's file."""
    history = [dict(row("S0005", "2026-10-20", "feedback loops", "servo"), minutes=4)]
    history += [row("S0004", "2026-10-10", "Cam")]
    bare = {"text": "", "title": "How a clock keeps time"}
    notes = [
        note("S0005", "2026-10-20", bare["title"], text=""),
        note("S0004", "2026-10-10", "Cam"),
        note("S0003", "2026-10-01", "Pawl", text=""),
    ]
    nxt = written(planned(tmp_path, history, notes, prepare_ahead=True))
    st = nxt.read_ledger()
    info = cme.work_info(nxt.path)
    cme.publish_page(nxt.path, info, st)
    got = {e["session"]: e for e in nxt.read_json("publish", "data", "page.json")["library"]}
    five = got["S0005"]
    assert (five["minutes"], five["concept"], five["also"]) == (4, "feedback loops", ["servo"])
    assert five["title"] == bare["title"]
    # an older round's note has its text here and no names; and one that the file does not have stays as it is
    assert "concept" not in got["S0004"] and "concept" not in got["S0003"]


def test_the_length_of_an_explanation_goes_into_the_stores_file():
    e = note("S0005", "2026-10-20", "T", text="", minutes=5, concept="feedback loops")
    assert cme.concept_row(e)["minutes"] == 5
    assert "minutes" not in cme.concept_row(note("S0005", "2026-10-20", "T"))
