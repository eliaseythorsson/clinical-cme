"""Changed sources suspend their cards (issue #108, ADR 0017, rule 13): a card names the guideline
tag it rests on (required, with the plan, when its item's sub-topic cites one); `save` indexes what
each released card cites; a guideline check (the learner's own sweep, or the central records shipped
with the plugin) that finds that guideline superseded, or changed after the card was checked,
suspends every card citing it, in the ledger; the next close sends the suspensions to the deck as a
file the deck page applies (ADR 0018); the next round's plan hands the author the fact keys to write
again, and the rewritten card, released as an update, keeps its fact key and restarts as new."""

import json
import os
from pathlib import Path

from examples import cme
from test_cards import C_CARDS, Q_CARDS, card, checked, kit_c, kit_q, verdicts
from test_deck import URL, close, core, page, page_round, round_card, stored_card
from test_keys import CASE_KEY, GRADES, Q_KEYS
from test_work_folder import DAY

FERRITIN = "ferritin/iron-deficiency/threshold"
OLD, NEW = "Test Society IDA 2021", "Test Society IDA 2026"  # in no central record
HEADERS = {"Q1": {"type": "mcq", "topic": "HEME-01", "subtopic": "HEME-01a"}}
PLAN = {
    "items": [
        {
            "topic": "HEME-01",
            "subtopic": {
                "id": "HEME-01a",
                "points": [
                    "Ferritin first [%s]" % OLD,
                    "Treat orally [%s; WHO Anaemia 2024]" % OLD,
                ],
            },
        }
    ]
}


def lint(*cards, plan=PLAN):
    return cme.round_cards(
        {"kit_questions.md": kit_q(*cards)},
        headers=HEADERS,
        plan=plan,
        rewrite=(plan or {}).get("cards_rewrite"),
    )


# ---- a card is linked to the guideline it cites -----------------------------------------------------


def test_with_the_plan_a_card_names_one_of_its_sub_topics_tags_or_none():
    assert lint(card("Q1", guideline=OLD))[1] == []
    assert lint(card("Q1", guideline="WHO Anaemia 2024"))[1] == []
    assert lint(card("Q1", guideline="none"))[1] == []  # another source (a product text)
    _, found = lint(card("Q1"))
    assert len(found) == 1 and "'guideline' missing" in found[0] and OLD not in found[0]
    _, found = lint(card("Q1", guideline="ESC HF 2023"))
    assert len(found) == 1 and "not one of the tags its item's sub-topic cites" in found[0]
    assert "ESC" not in found[0]  # names no tag
    # without a plan (or a header without a sub-topic), only its form is checked
    assert lint(card("Q1"), plan=None)[1] == []
    assert "plain tag name" in lint(card("Q1", guideline="a | b"), plan=None)[1][0]
    assert (
        cme.card_guideline({"guideline": "None"}) is None
        and cme.card_guideline({"guideline": OLD}) == OLD
    )


# ---- what suspends a card ---------------------------------------------------------------------------


def ledger(**cites):
    st = cme.make_current(cme.new_state(cme.parse_date("2026-11-01")))
    st["cards"] = {
        "cites": {
            f: {
                "guideline": g,
                "checked": d,
                "session": "S0001",
                "topic": "HEME-01",
                "subtopic": None,
                "tags": ["HEME-01"],
            }
            for f, (g, d) in cites.items()
        },
    }
    return st


def sus(st):
    """The cards set aside for a changed source: `deck.rewrite` entries with reason source_changed (#106's list)."""
    return {
        e["fact"]: e
        for e in (st.get("deck") or {}).get("rewrite") or []
        if e.get("reason") == "source_changed"
    }


def rec(tag, status="current", by=None, since=None, checked="2026-11-20"):
    r = {
        "tag": tag,
        "last_checked": checked,
        "status": status,
        "superseded_by": by,
        "source": "https://x.org",
        "note": "n",
    }
    if since:
        r["since"] = since
    return r


def idx(*recs):
    return {r["tag"]: r for r in recs}


def test_a_successor_suspends_every_card_citing_the_guideline_and_a_change_after_the_check_does_too():
    st = ledger(
        **{
            "a/b/one": (OLD, "2026-11-01"),
            "a/b/two": (OLD, "2026-11-01"),
            "c/d/three": ("ESC X 2020", "2026-11-01"),
            "c/d/four": ("ESC X 2020", "2026-11-25"),
            "e/f/five": ("NICE Y", "2026-11-01"),
        }
    )
    records = idx(
        rec(OLD, "superseded", NEW, since="2026-11-20"),
        rec(NEW),
        rec("ESC X 2020", "changed", since="2026-11-20"),
        rec("NICE Y"),
    )
    out = cme.record_card_suspensions(st, records)
    assert out == {"suspended": 3, "new": 3, "lifted": 0}
    got = sus(st)
    assert sorted(got) == ["a/b/one", "a/b/two", "c/d/three"]  # four was checked after the change
    assert got["a/b/one"]["now"] == NEW and got["a/b/one"]["tags"] == ["HEME-01"]
    assert got["c/d/three"]["now"] == "ESC X 2020" and got["c/d/three"]["session"] == "S0001"
    # a superseded tag checked `current` lifts it; a flag (#106) stays whatever the records say
    st["deck"]["rewrite"].append({"fact": "e/f/five", "reason": "flagged", "tags": ["HEME-01"]})
    out = cme.record_card_suspensions(
        st, idx(rec(OLD), rec("ESC X 2020", "changed", since="2026-11-20"))
    )
    assert out == {"suspended": 1, "new": 0, "lifted": 2}
    assert [e["fact"] for e in st["deck"]["rewrite"]] == ["c/d/three", "e/f/five"]
    # without the learner's records (not read) nothing is lifted
    assert cme.record_card_suspensions(st, {}, complete=False)["lifted"] == 0
    assert cme.record_card_suspensions(ledger(), {}) is None  # no card cites a guideline


def test_a_later_current_does_not_bring_back_a_card_until_it_is_rewritten_or_the_finding_withdrawn():
    """`current` at the next check says nothing is newer since the last one: a card set aside for
    an amendment came back unrewritten. It stays until its rewrite or an explicit withdrawal."""
    st = ledger(**{"a/b/one": (OLD, "2026-10-01"), "a/b/two": (OLD, "2026-11-10")})
    doc = {"kind": cme.GUIDELINES_KIND, "records": []}

    def filed(day, status, note):
        line = {"status": status, "superseded_by": None, "source": "https://x.org", "note": note}
        cme.file_tag_results(st, doc, {OLD: line}, cme.parse_date(day))
        return cme.record_card_suspensions(st, cme.guideline_records(doc))

    assert filed("2026-11-01", "changed", "amended") == {"suspended": 1, "new": 1, "lifted": 0}
    was = sus(st)
    assert filed("2026-12-05", "current", "latest") == {"suspended": 1, "new": 0, "lifted": 0}
    assert sus(st) == was and was["a/b/one"]["status"] == "changed"
    assert was["a/b/one"]["since"] == "2026-11-01"
    kept = json.dumps([st, doc])
    # rewritten and checked against the guideline as it now is
    cme.note_card_sources(st, [{"fact": "a/b/one", "guideline": OLD}], None, cme.parse_date(DAY))
    st["cards"]["cites"]["a/b/one"]["checked"] = "2026-12-06"
    assert cme.record_card_suspensions(st, cme.guideline_records(doc))["suspended"] == 0
    # or the finding was made in error
    st, doc = json.loads(kept)
    out = filed("2026-12-07", "current", "finding withdrawn: another document")
    assert out == {"suspended": 0, "new": 0, "lifted": 1} and sus(st) == {}


def test_the_rewrite_is_told_of_the_amendment_not_of_the_check_after_it():
    """The author's entry gave the latest check's note ("latest edition") for a card set aside for
    an amendment found before it; a superseded tag's entry gives its own."""
    found = {"since": "2026-11-01", "source": "https://x.org/amended", "note": "amended 2026"}
    records = idx(
        dict(rec(OLD), note="latest edition", changed=found),
        dict(rec("ESC X 2020", "superseded", "ESC X 2026"), note="new edition", changed=found),
    )
    st = ledger(**{"a/b/one": (OLD, "2026-10-01"), "c/d/two": ("ESC X 2020", "2026-10-01")})
    moved = cme.changed_card_sources(st, records)
    one, two = (cme.source_rewrite(f, moved[f], {}, records) for f in ("a/b/one", "c/d/two"))
    assert (one["note"], one["record_source"]) == ("amended 2026", "https://x.org/amended")
    assert (two["note"], two["record_source"]) == ("new edition", "https://x.org")


def test_the_central_records_shipped_with_the_plugin_suspend_too(tmp_path, monkeypatch):
    central = {
        "kind": cme.CENTRAL_KIND,
        "updated": "2026-11-20",
        "sets": {
            "International": {
                "regions": ["International"],
                "updated": "2026-11-20",
                "records": [rec(OLD, "superseded", NEW, since="2026-11-20"), rec(NEW)],
            }
        },
    }
    path = tmp_path / "central.json"
    path.write_text(json.dumps(central))
    monkeypatch.setattr(cme, "GUIDELINE_SEED", str(path))
    st = ledger(**{FERRITIN: (OLD, "2026-11-01")})
    st["config"]["guideline_region"] = "International"
    out = cme.suspend_for_records(None, {}, st, doc={"kind": cme.GUIDELINES_KIND, "records": []})
    assert out == {"suspended": 1, "new": 1, "lifted": 0} and list(sus(st)) == [FERRITIN]


# ---- end to end: save indexes, a check suspends, the close tells the deck, a rewrite restarts it ----


def first_round(tmp_path):
    rnd = page_round(tmp_path)
    rnd.write("kit_questions.md", kit_q(card("Q1", guideline=OLD), Q_CARDS[1]))
    rnd.save()
    close(rnd, {"url": URL, "summary": None})
    return rnd


def next_round(rnd, day, version, kit):
    rnd.start(day, "--version", version)
    plan = rnd.read_json("plan.json")
    rnd.play_to_feedback(GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    rnd.write("kit_questions.md", kit)
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    checked(rnd)
    return plan


def test_a_tag_check_that_finds_a_successor_suspends_the_cards_and_the_next_round_rewrites_them(
    tmp_path,
):
    rnd = first_round(tmp_path)
    st = rnd.read_json("publish", "data", "state.json")
    assert st["cards"]["cites"] == {
        FERRITIN: {
            "guideline": OLD,
            "checked": DAY,
            "session": "S0001",
            "topic": "HEME-01",
            "subtopic": None,
            "tags": ["HEME-01", "extra-tag"],
        }
    }
    assert sus(st) == {}
    first = {f["as"] for f in close(rnd, {"url": URL, "summary": None})["deck"]["files"]}
    assert "cards/suspended.json" not in first  # nothing ever suspended: no file
    rnd.publish()
    rnd.forget_job()
    # the learner's own sweep finds a successor
    rnd.open(today="2026-11-03")
    rnd.write(
        "tags.md", "Tag: %s | superseded | %s | https://x.org | A new edition.\n" % (OLD, NEW)
    )
    out = rnd.run_json(
        "--today", "2026-11-03", "tag-checks", "--work", rnd.path, "--results", rnd.p("tags.md")
    )
    assert out["cards_suspended"] == {"suspended": 1, "new": 1, "lifted": 0}
    assert "ferritin" not in json.dumps(out)
    st = rnd.read_json("publish", "data", "state.json")
    assert list(sus(st)) == [FERRITIN] and set(st["cards"]) == {"cites"}
    rnd.publish()
    rnd.forget_job()
    # the next round, written without the rewrite: the save says the deck has a suspension to hear
    # of, and its close sends it as a file beside the round's
    plan = next_round(rnd, "2026-11-04", "6", kit_q(*Q_CARDS[1:]))
    assert [(e["fact"], e["guideline"], e["now"], e["topic"]) for e in plan["cards_rewrite"]] == [
        (FERRITIN, OLD, NEW, "HEME-01")
    ]
    saved = rnd.save("2026-11-04")
    assert saved["deck_suspend"] == 1 and "updated" not in saved["cards"]
    out = close(rnd, {"url": URL, "summary": None})
    files = {f["as"]: f["path"] for f in out["deck"]["files"]}
    assert json.loads(Path(files["cards/suspended.json"]).read_text()) == {
        "schema": 1,
        "cards": [
            {
                "id": cme.deck_card_id(FERRITIN),
                "fact": FERRITIN,
                "session": "S0001",
                "reason": "source_changed",
            }
        ],
    }
    assert out["deck"]["suspended"] == 1
    old = dict(
        stored_card(1),
        id=cme.deck_card_id(FERRITIN),
        fact=FERRITIN,
        session="S0001",
        released="2026-11-01",
        state="review",
        reps=4,
        log=[["2026-11-02", 3, 0, 3]],
        due="2026-11-05",
    )
    deck = page(
        tmp_path,
        db={"cards/" + old["id"]: old},
        files=os.path.join(rnd.path, "deck"),
        today="2026-11-05",
    )
    assert deck["db"]["cards/" + old["id"]]["suspended"] == "source_changed"
    assert "set aside" in deck["ids"]["status"]["text"]
    rnd.publish()
    rnd.forget_job()
    # the round after: the rewrite, released as an update, ends the suspension
    rewrite = card(
        "rewrite",
        guideline=NEW,
        update="yes",
        cloze="Ferritin below {{c1::CARD-SECRET-NEW}} confirms it.",
    )
    next_round(rnd, "2026-11-05", "7", kit_q(Q_CARDS[1], rewrite))
    saved = rnd.save("2026-11-05")
    # the rewrite is released as an update; the item cards repeat facts of earlier rounds (#105: left out)
    assert (saved["cards"]["updated"], saved["cards"]["released"]) == (1, 1) and saved["cards"][
        "repeated"
    ]
    assert saved["deck_suspend"] == 1  # a suspension to lift
    doc = rnd.read_json("publish", "data", "sessions", "S0003.json")
    new = next(c for c in doc["cards"] if c["fact"] == FERRITIN)
    assert (new["update"], new["guideline"], new["item"], new["session"]) == (
        True,
        NEW,
        "REWRITE",
        "S0003",
    )
    st = rnd.read_json("publish", "data", "state.json")
    assert sus(st) == {} and st["cards"]["cites"][FERRITIN]["guideline"] == NEW
    assert st["deck"]["suspended"] == ["%s@S0001" % cme.deck_card_id(FERRITIN)]  # as last sent
    # the close sends the rewrite with the round, and the (now empty) list of suspensions
    out = close(rnd, {"url": URL, "summary": None})
    files = {f["as"]: f["path"] for f in out["deck"]["files"]}
    doc = json.loads(Path(files["cards/suspended.json"]).read_text())
    assert doc["cards"] == [] and [r["session"] for r in doc["rewritten"]] == ["S0003"]
    assert "suspended" not in rnd.read_json("publish", "data", "state.json")["deck"]
    # the deck page, on the deck as it was left: the old card (suspended, reviewed) restarts as new
    # with the rewritten text, and is no longer set aside
    deck = page(tmp_path, db=deck["db"], files=os.path.join(rnd.path, "deck"), today="2026-11-06")
    got = deck["db"]["cards/" + old["id"]]
    assert (got["state"], got["reps"], got["log"], got["suspended"], got["session"]) == (
        "new",
        0,
        [],
        False,
        "S0003",
    )
    assert "CARD-SECRET-NEW" in got["cloze"] and got["update"] is True


def test_a_rewrite_must_be_listed_and_cite_the_tag_in_force():
    plan = dict(
        PLAN,
        cards_rewrite=[
            {
                "fact": FERRITIN,
                "reason": "source_changed",
                "now": NEW,
                "topic": "HEME-01",
                "subtopic": None,
                "tags": ["HEME-01"],
            }
        ],
    )
    cards, found = lint(card("rewrite", guideline=NEW, update="yes"), plan=plan)
    assert found == [] and cards[0]["topic"] == "HEME-01"
    assert lint(card("rewrite", guideline="none", update="yes"), plan=plan)[1] == []
    assert (
        "cards_rewrite"
        in lint(card("rewrite", fact="a/b/c", guideline=NEW, update="yes"), plan=plan)[1][0]
    )
    assert "cited now" in lint(card("rewrite", guideline=OLD, update="yes"), plan=plan)[1][0]
    assert "'guideline' missing" in lint(card("rewrite", update="yes"), plan=plan)[1][0]
    assert (
        "topic id"
        in lint(card("rewrite", guideline=NEW, tags="other", update="yes"), plan=plan)[1][0]
    )
    assert (
        "update: yes" in lint(card("rewrite", guideline=NEW), plan=plan)[1][0]
    )  # an update (#105)
    for found in (lint(card("rewrite", guideline=OLD, update="yes"), plan=plan)[1],):
        assert OLD not in found[0] and NEW not in found[0]  # names no tag


def test_finish_prepare_records_the_suspensions_of_the_sweep_it_files(tmp_path):
    """The engine records suspensions in finish-prepare from the records as filed (unit seam)."""
    st = ledger(**{FERRITIN: (OLD, "2026-11-01")})
    doc = {"kind": cme.GUIDELINES_KIND, "records": []}
    cme.file_tag_results(
        st,
        doc,
        {OLD: {"status": "superseded", "superseded_by": NEW, "source": None, "note": None}},
        cme.parse_date("2026-11-20"),
    )
    assert cme.suspend_for_records(None, {}, st, doc)["new"] == 1


# ---- the deck page applies the list ------------------------------------------------------------------


def test_the_deck_sets_aside_the_cards_listed_for_their_version_and_brings_back_the_others(
    tmp_path,
):
    cards = [dict(stored_card(n), session="S0001") for n in range(4)]
    cards[2]["suspended"] = "source_changed"  # no longer listed: comes back
    cards[3]["suspended"] = "flagged"  # #106's: left as it is
    listed = [
        {"id": cards[0]["id"], "session": "S0001", "reason": "source_changed"},
        {"id": cards[1]["id"], "session": "S0000", "reason": "source_changed"},  # an older version
        {"id": cards[3]["id"], "session": "S0001", "reason": "source_changed"},
    ]
    out = core(
        tmp_path,
        "DeckCore.applySuspensions(%s, %s).map(c => [c.id, c.suspended])"
        % (json.dumps(cards), json.dumps(listed)),
    )
    assert out == [[cards[0]["id"], "source_changed"], [cards[2]["id"], False]]
    # merging: an update from a later round restarts the card; the same round again changes nothing
    again = core(
        tmp_path,
        """
      const old = Object.assign(%s, {state: "review", reps: 3, retired: true, session: "S0001"});
      const upd = Object.assign(%s, {update: true, session: "S0002"});
      const m = DeckCore.merge(old, upd, "2026-11-28", 0);
      [m.state, m.reps, m.retired, m.session, DeckCore.merge(m, upd, "2026-11-28", 0),
       DeckCore.merge(old, Object.assign({}, upd, {update: false}), "2026-11-28", 0)]"""
        % (json.dumps(stored_card(1)), json.dumps(round_card(1))),
    )
    assert again == [
        "new",
        0,
        False,
        "S0002",
        None,
        None,
    ]  # #105: an update brings a retired card back


def test_the_page_applies_the_suspension_file_and_says_so(tmp_path):
    c = dict(stored_card(1), session="S0001")
    folder = tmp_path / "deck-files" / "cards"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text(json.dumps({"schema": 1, "sessions": []}))
    (folder / "suspended.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "cards": [
                    {
                        "id": c["id"],
                        "fact": c["fact"],
                        "session": "S0001",
                        "reason": "source_changed",
                    }
                ],
            }
        )
    )
    out = page(tmp_path, db={"cards/" + c["id"]: c}, files=tmp_path / "deck-files")
    assert out["db"]["cards/" + c["id"]]["suspended"] == "source_changed"
    assert (
        "set aside" in out["ids"]["status"]["text"]
        and out["ids"]["empty-h"]["text"] == "All done for today"
    )


def test_finish_prepare_suspends_the_cards_on_a_guideline_its_sweep_found_superseded(tmp_path):
    from test_guideline_tags import ALL_TAGS, Learner, lines

    learner = Learner(tmp_path / "w").setup(tmp_path)
    st = learner.read_ledger()
    st["cards"] = {
        "cites": {
            "drug/tag-%s/dose" % t.lower(): {
                "guideline": t,
                "checked": "2026-11-01",
                "session": "S0001",
                "topic": "CARD-01",
                "subtopic": None,
                "tags": ["CARD-01"],
            }
            for t in ALL_TAGS
        },
    }
    learner.write_ledger(st)
    learner.prepare()
    plan = learner.read_json("next", "plan.json")
    assert "cards_rewrite" not in plan  # nothing has moved on yet
    swept = [t for t in learner.listed() if t not in plan["tag_checks"]["items"]][0]
    learner.draft(
        lines([swept], "superseded", swept + " NEW")
        + lines([t for t in learner.listed() if t != swept])
    )
    out = learner.finish()
    assert out["stashed"] is True and out["cards_suspended"] == {
        "suspended": 1,
        "new": 1,
        "lifted": 0,
    }
    got = sus(learner.read_json("publish", "data", "state.json"))
    assert (
        list(got) == ["drug/tag-%s/dose" % swept.lower()]
        and got["drug/tag-%s/dose" % swept.lower()]["now"] == swept + " NEW"
    )
    # the next preparation hands the author that fact key
    learner.publish()
    learner.forget_job()
    learner.prepare("2026-11-29")
    rewrites = learner.read_json("next", "plan.json")["cards_rewrite"]
    assert [e["fact"] for e in rewrites] == ["drug/tag-%s/dose" % swept.lower()]


# ---- one model with #105 and #106 ---------------------------------------------------------------------


def test_save_checks_a_card_s_guideline_for_its_form_only_and_releases_one_written_without(
    tmp_path,
):
    """The lint holds the author to `guideline` (with the plan); `save` never drops a verified card for
    it: a round prepared before the rule, or written at the session, still releases its cards."""
    sealed = "## Keys\n\n<!-- key: Q1 -->\ntype: mcq\ntopic: HEME-01\nsubtopic: HEME-01a\nlabel: x\n<!-- /key -->\n"
    for name, text in (
        ("sealed_questions.md", sealed),
        ("kit_questions.md", kit_q(card("Q1"))),
        ("evidence_questions.md", verdicts(FERRITIN)),
        ("plan.json", json.dumps(PLAN)),
    ):
        (tmp_path / name).write_text(text)
    files = {"sealed_questions.md": sealed, "kit_questions.md": kit_q(card("Q1"))}
    assert any("'guideline' missing" in p for p in cme.round_cards(files, plan=PLAN)[1])
    st = cme.make_current(cme.new_state(cme.parse_date("2026-11-01")))
    warnings = []
    released, counts = cme.release_cards(
        str(tmp_path), {"items": []}, {"Q1"}, "S0001", cme.parse_date("2026-11-02"), warnings, st
    )
    assert counts["released"] == 1 and released[0]["guideline"] is None and warnings == []


def test_one_list_to_rewrite_a_changed_source_first_then_the_flags_each_fact_once():
    st = ledger(**{"a/b/one": (OLD, "2026-11-01"), "c/d/two": (OLD, "2026-11-01")})
    st["deck"] = {
        "url": "u",
        "rewrite": [
            {"fact": "x/y/flag", "reason": "flagged", "tags": ["NEURO-04"]},
            {
                "fact": "c/d/two",
                "reason": "source_changed",
                "session": "S0001",
                "guideline": OLD,
                "now": NEW,
                "status": "superseded",
                "topic": "HEME-01",
                "tags": ["HEME-01"],
            },
            {"fact": "c/d/two", "reason": "flagged", "tags": ["HEME-01"]},
        ],
        "rewrite_sent": {},
    }
    got = cme.cards_rewrite(st)
    assert [(e["fact"], e["reason"]) for e in got] == [
        ("c/d/two", "source_changed"),
        ("x/y/flag", "flagged"),
    ]
    assert got[0]["now"] == NEW and got[0]["topic"] == "HEME-01"
    # what the records read at `prepare` say moved on since comes in too, with what the record says
    moved = cme.changed_card_sources(
        st, idx(rec(OLD, "superseded", NEW, since="2026-11-20"), rec(NEW))
    )
    got = cme.cards_rewrite(st, moved, idx(rec(OLD, "superseded", NEW, since="2026-11-20")))
    assert [e["fact"] for e in got] == ["a/b/one", "c/d/two", "x/y/flag"] and got[0]["note"] == "n"
    assert len(cme.cards_rewrite(st, cap=1)) == 1
    # a flag sent as a rewrite is not asked for again while the deck has not merged it
    st["deck"]["rewrite_sent"] = {"x/y/flag": "S0002"}
    assert [e["fact"] for e in cme.cards_rewrite(st)] == ["c/d/two"]


def test_the_deck_applies_only_source_changed_and_leaves_a_flagged_card_alone(tmp_path):
    cards = [dict(stored_card(n), session="S0001") for n in range(3)]
    cards[1].update(suspended="flagged", flag={"on": "2026-11-20"})
    listed = [
        {"id": cards[0]["id"], "session": "S0001", "reason": "flagged"},  # never from the engine
        {"id": cards[1]["id"], "session": "S0001", "reason": "source_changed"},
    ]
    assert (
        core(
            tmp_path,
            "DeckCore.applySuspensions(%s, %s).length" % (json.dumps(cards), json.dumps(listed)),
        )
        == 0
    )
    # a flagged card is not brought back by a list that does not name it
    assert core(tmp_path, "DeckCore.applySuspensions(%s, []).length" % json.dumps(cards)) == 0


def test_a_close_reading_the_deck_s_summary_keeps_the_changed_sources_on_the_list():
    """One list to rewrite (`deck.rewrite`): the summary refreshes the flags; a changed source stays as
    the check records put it, whatever the deck reports of it."""
    st = ledger(**{FERRITIN: (OLD, "2026-11-01")})
    st["deck"] = {"url": "u"}
    cme.record_card_suspensions(st, idx(rec(OLD, "superseded", NEW, since="2026-11-20")))
    summary = {
        "suspended": [
            {"fact": "x/y/flag", "reason": "flagged", "tags": ["NEURO-04"]},
            {"fact": FERRITIN, "reason": "source_changed", "tags": ["HEME-01"]},
        ]
    }
    out = cme.deck_feedback(st, summary, cme.parse_date("2026-11-21"))
    assert out["to_rewrite"] == 2
    assert [(e["fact"], e["reason"]) for e in st["deck"]["rewrite"]] == [
        (FERRITIN, "source_changed"),
        ("x/y/flag", "flagged"),
    ]
    assert st["deck"]["rewrite"][0]["now"] == NEW
    # a later check takes it back: off the list, the flag stays
    cme.record_card_suspensions(st, idx(rec(OLD)))
    assert [e["fact"] for e in st["deck"]["rewrite"]] == ["x/y/flag"]
    # a folder store (no deck page) keeps the list all the same
    folder = ledger(**{FERRITIN: (OLD, "2026-11-01")})
    cme.record_card_suspensions(folder, idx(rec(OLD, "superseded", NEW, since="2026-11-20")))
    assert list(folder["deck"]) == ["rewrite"] and cme.page_deck(folder) is None
    assert [e["fact"] for e in cme.cards_rewrite(folder)] == [FERRITIN]
