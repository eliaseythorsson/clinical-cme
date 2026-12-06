# SPDX-License-Identifier: MIT
"""Statement cards in the deck (issue #201, rule 13): a card with several blanks is one card in the
round's file and one Anki note; the deck page keeps one sibling per blank, each with its own FSRS
schedule, shows the whole statement with only the blank under review hidden, and buries the
siblings of a statement reviewed today. A card with one blank is kept exactly as before."""

import json

from examples import cme
from test_deck import core, page, round_card, round_files

STATEMENT = (
    "In endocarditis, gentamicin {{c1::3 mg/kg}} {{c2::once daily}}. "
    "Trough below {{c3::1 mg/L::level}}."
)
KEY = "gentamicin/endocarditis"
ID = cme.deck_card_id(KEY)


def statement(session="S0001", cloze=STATEMENT, **more):
    return dict(round_card(1, session=session, fact=KEY), cloze=cloze, **more)


def test_a_statement_becomes_one_sibling_per_blank_and_a_one_blank_card_stays_as_it_was(tmp_path):
    out = core(
        tmp_path,
        """
      const sibs = DeckCore.siblings(%s).map((c, n) => DeckCore.fromRound(c, "2026-11-28", 0));
      const one = DeckCore.fromRound(%s, "2026-11-28", 0);
      [sibs.map(c => [c.id, c.statement, c.blank, c.state]), DeckCore.siblings(%s).length, one]"""
        % (json.dumps(statement()), json.dumps(round_card(1)), json.dumps(round_card(1))),
    )
    sibs, n_one, one = out
    assert sibs == [[ID + ".c%d" % k, ID, k, "new"] for k in (1, 2, 3)]
    assert n_one == 1 and one["id"] == cme.deck_card_id("drug-1/setting/dose")
    assert "statement" not in one and "blank" not in one  # an old card's stored shape is unchanged


def test_only_the_reviewed_blank_is_hidden_and_the_rest_of_the_statement_shows(tmp_path):
    front, back, old = core(
        tmp_path,
        """[DeckCore.clozeHTML(%s, false, 2), DeckCore.clozeHTML(%s, true, 2),
            DeckCore.clozeHTML("a {{c1::x}} b {{c2::y}}", false)]"""
        % (json.dumps(STATEMENT), json.dumps(STATEMENT)),
    )
    assert "3 mg/kg" in front and "1 mg/L" in front and "once daily" not in front
    assert front.count('class="blank"') == 1 and "[…]" in front
    assert '<span class="answer">once daily</span>' in back and back.count("answer") == 1
    assert old.count('class="blank"') == 2  # no blank given: every blank hidden, as before


def test_siblings_are_scheduled_separately_and_buried_the_same_day(tmp_path):
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      let cards = DeckCore.siblings(%s).map((c, n) => DeckCore.fromRound(c, "2026-11-20", n))
        .concat([DeckCore.fromRound(%s, "2026-11-20", 5)]);
      const day1 = DeckCore.queue(cards, "2026-11-20", set).map(c => c.id);
      cards[0] = DeckCore.review(cards[0], 3, "2026-11-20", set);
      const after = DeckCore.queue(cards, "2026-11-20", set).map(c => c.id);
      const day2 = DeckCore.queue(cards, "2026-11-21", set).map(c => c.id);
      cards[1] = DeckCore.review(cards[1], 1, "2026-11-21", set);    // Again: back today, alone
      const again = DeckCore.queue(cards, "2026-11-21", set).map(c => c.id);
      [day1, after, day2, again, cards.map(c => [c.state, c.due, c.reps])]"""
        % (json.dumps(statement()), json.dumps(round_card(2))),
    )
    day1, after, day2, again, states = out
    other = cme.deck_card_id("drug-2/setting/dose")
    assert day1 == [ID + ".c1", other]  # one blank of the statement a day
    assert after == [other]  # the other blanks are buried once one is reviewed
    assert day2 == [ID + ".c2", other]
    assert again == [ID + ".c2", other] or again == [other, ID + ".c2"]
    assert states[0][0] == "review" and states[0][2] == 1 and states[1][0] == "learning"
    assert states[2] == ["new", None, 0]  # its own schedule, untouched by its siblings'


def test_the_page_stores_a_statement_as_siblings_and_reviews_one_blank(tmp_path):
    files = round_files(tmp_path, {"S0001": [statement(), round_card(2)]})
    out = page(tmp_path, db={}, files=files, actions=["show-answer", "rate-3"])
    ids = sorted(k for k in out["db"] if k.startswith("cards/"))
    assert ids == sorted(
        ["cards/" + ID + ".c%d" % k for k in (1, 2, 3)]
        + ["cards/" + cme.deck_card_id("drug-2/setting/dose")]
    )
    first = out["db"]["cards/" + ID + ".c1"]
    assert first["log"] and first["statement"] == ID and first["blank"] == 1
    assert not out["db"]["cards/" + ID + ".c2"]["log"]
    # the next card is the other one: the statement's other blanks are buried today
    assert out["ids"]["cloze"]["html"].startswith("Give")
    # opened again: nothing added twice
    again = page(tmp_path, db=out["db"], files=files)
    assert not [w for w in again["writes"] if w.startswith("cards/")]


def test_the_page_shows_the_whole_statement_with_the_reviewed_blank_hidden(tmp_path):
    files = round_files(tmp_path, {"S0001": [statement()]})
    front = page(tmp_path, db={}, files=files)
    html = front["ids"]["cloze"]["html"]
    assert "3 mg/kg" not in html and "once daily" in html and "1 mg/L" in html
    back = page(tmp_path, db={}, files=files, actions=["show-answer"])
    assert '<span class="answer">3 mg/kg</span>' in back["ids"]["cloze"]["html"]


def test_an_update_restarts_every_sibling_and_lays_a_dropped_blank_to_rest(tmp_path):
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      const have = new Map();
      for (const c of DeckCore.mergeAll(have, %s, "2026-11-20", 0)) have.set(c.id, c);
      have.set(%s, DeckCore.review(have.get(%s), 3, "2026-11-20", set));
      const twice = DeckCore.mergeAll(have, %s, "2026-11-21", 0);
      const upd = DeckCore.mergeAll(have, %s, "2026-11-28", 0);
      [twice.length, upd.map(c => [c.id, c.state, !!c.gone, c.reps])]"""
        % (
            json.dumps(statement()),
            json.dumps(ID + ".c1"),
            json.dumps(ID + ".c1"),
            json.dumps(statement()),
            json.dumps(
                statement(
                    session="S0002",
                    cloze="Gentamicin {{c1::3 mg/kg}} {{c2::once daily}}.",
                    update=True,
                    released="2026-11-27",
                )
            ),
        ),
    )
    twice, upd = out
    assert twice == 0
    assert upd == [
        [ID + ".c1", "new", False, 0],
        [ID + ".c2", "new", False, 0],
        [ID + ".c3", "new", True, 0],
    ]


def test_flags_suspensions_and_replies_act_on_the_whole_statement(tmp_path):
    out = core(
        tmp_path,
        """
      const cards = DeckCore.siblings(%s).map((c, n) => DeckCore.fromRound(c, "2026-11-20", n));
      const flagged = DeckCore.flagAll(cards, cards[1], "2026-11-21");
      const susp = DeckCore.applySuspensions(cards, [{id: %s, session: "S0001", reason: "source_changed"}]);
      const sugg = [DeckCore.suggest(cards[0], "add the peak", "2026-11-21")].concat(cards.slice(1));
      const replied = DeckCore.applyReplies(sugg, [{id: %s, text: "add the peak", reason: "No."}]);
      const fb = DeckCore.feedback(flagged.concat(cards.slice(3)), "2026-11-21");
      [flagged.map(c => c.suspended), susp.length, replied.map(c => c.id), fb.suspended.length]"""
        % (json.dumps(statement()), json.dumps(ID), json.dumps(ID)),
    )
    flagged, n_susp, replied, n_fb = out
    assert flagged == ["flagged"] * 3 and n_susp == 3
    assert replied == [ID + ".c1"] and n_fb == 1  # one entry per key for the engine


def test_the_decks_anki_export_makes_a_statement_one_note(tmp_path):
    rows = core(
        tmp_path,
        "DeckComforts.anki(DeckCore.siblings(%s).map((c, n) => DeckCore.fromRound(c, '2026-11-20', n)))"
        % json.dumps(statement()),
    ).splitlines()
    notes = [r for r in rows if not r.startswith("#")]
    assert len(notes) == 1 and notes[0].split("\t")[-1] == ID


def test_the_engine_and_the_deck_agree_on_a_statement_card(tmp_path):
    """The engine releases a statement as one card under its key's id (deck_card), so the Anki
    GUID and the deck's statement id are one."""
    c = cme.deck_card(dict(statement(), fact=KEY))
    assert c["id"] == ID and c["cloze"] == STATEMENT


def test_a_statements_lapses_reach_the_summary_once_with_each_blank(tmp_path):
    fb = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      let cards = DeckCore.siblings(%s).map((c, n) => DeckCore.fromRound(c, "2026-11-20", n));
      cards = cards.map((c, n) => Object.assign({}, c, {state: "review", lapses: [5, 0, 2][n]}));
      DeckCore.feedback(cards, "2026-11-28")"""
        % json.dumps(statement()),
    )
    assert fb["lapsed"] == [
        {
            "fact": KEY,
            "topic": fb["lapsed"][0]["topic"],
            "subtopic": fb["lapsed"][0]["subtopic"],
            "lapses": 5,
            "blanks": [{"blank": 1, "lapses": 5}, {"blank": 3, "lapses": 2}],
        }
    ]
    got = cme.deck_struggling(fb)  # the engine reads it as one struggling card on its topic
    assert [(e["fact"], e["lapses"]) for e in got] == [(KEY, 5)]


def test_an_old_decks_reviewed_one_blank_card_is_left_byte_for_byte(tmp_path):
    """A deck made before statements: its card, with its review history, is neither rewritten
    nor reshaped when this page adds a statement beside it."""
    old = dict(
        round_card(2),
        state="review",
        due="2026-12-10",
        s=12.3,
        d=4.5,
        last="2026-11-25",
        reps=3,
        lapses=1,
        added="2026-11-01",
        log=[["2026-11-01", 3, 0, 3], ["2026-11-04", 1, 3, 0], ["2026-11-25", 3, 21, 15]],
        flag=None,
        retired=False,
        suspended=False,
        n=0,
    )
    key = "cards/" + old["id"]
    files = round_files(tmp_path, {"S0001": [round_card(2)], "S0002": [statement("S0002")]})
    out = page(tmp_path, db={key: old}, files=files, actions=["show-answer", "rate-3"])
    assert json.dumps(out["db"][key], sort_keys=True) == json.dumps(old, sort_keys=True)
    assert key not in out["writes"]
    assert sum(k.startswith("cards/" + ID + ".c") for k in out["db"]) == 3


# ---- #202: the exports and a changed source, statement by statement --------------------------------


def test_the_csv_has_one_row_per_statement_with_each_blanks_schedule(tmp_path):
    import csv
    import io

    text = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      let cards = DeckCore.siblings(%s).map((c, n) => DeckCore.fromRound(c, "2026-11-20", n))
        .concat([DeckCore.fromRound(%s, "2026-11-20", 5)]);
      cards[0] = DeckCore.review(cards[0], 3, "2026-11-20", set);
      cards[1] = DeckCore.review(cards[1], 1, "2026-11-21", set);
      cards[2] = Object.assign({}, cards[2], {gone: "2026-11-22"});
      DeckComforts.csv(cards)"""
        % (json.dumps(statement()), json.dumps(round_card(2))),
    )
    rows = list(csv.DictReader(io.StringIO(text, newline="")))
    head = text.split("\r\n")[0].split(",")
    assert head[-2:] == ["blanks", "reviews"]
    assert [r["id"] for r in rows] == [ID, cme.deck_card_id("drug-2/setting/dose")]
    st, one = rows
    assert st["cloze"] == STATEMENT and st["fact"] == KEY
    assert st["state"] == "mixed" and st["reps"] == "2" and st["stability"] == ""
    reviews = st["reviews"].split(";")
    assert len(reviews) == 2 and all(len(r.split(":")) == 5 for r in reviews)
    assert reviews[0].startswith("2026-11-20:3:") and reviews[0].endswith(":c1")
    assert reviews[1].startswith("2026-11-21:1:") and reviews[1].endswith(":c2")
    blanks = json.loads(st["blanks"])
    assert [(b["blank"], b["state"], b["gone"]) for b in blanks] == [
        (1, "review", None),
        (2, "learning", None),
        (3, "new", "2026-11-22"),
    ]
    assert st["due"] == min(b["due"] for b in blanks[:2])
    # a one-blank card is the row it always was
    assert one["blanks"] == "" and one["state"] == "new" and one["reviews"] == ""


def test_the_anki_note_of_a_statement_is_retired_only_when_every_blank_is(tmp_path):
    out = core(
        tmp_path,
        """
      const cards = DeckCore.siblings(%s).map((c, n) => DeckCore.fromRound(c, "2026-11-20", n));
      const some = cards.map((c, n) => n ? c : Object.assign({}, c, {retired: true}));
      const all = cards.map(c => Object.assign({}, c, {retired: true}));
      [DeckComforts.anki(some), DeckComforts.anki(all)]"""
        % json.dumps(statement()),
    )
    notes = [[r for r in text.splitlines() if not r.startswith("#")] for text in out]
    assert [len(n) for n in notes] == [1, 1]
    assert "clinical-cme::retired" not in notes[0][0] and "clinical-cme::retired" in notes[1][0]


def test_a_changed_source_sets_the_whole_statement_aside_and_its_rewrite_restarts_every_blank(
    tmp_path,
):
    """#189: a changed source suspends every sibling together (the engine lists the statement's id
    in cards/suspended.json, as for any card), and the rewrite, an update of the statement,
    restarts them together; a blank the rewrite no longer has is laid to rest."""

    def files(sessions, suspended):
        folder = round_files(tmp_path / ("f%d" % len(sessions)), sessions)
        (folder / "cards" / "suspended.json").write_text(
            json.dumps({"schema": 1, "cards": suspended})
        )
        return folder

    first = {"S0001": [statement(released="2026-11-01")]}
    deck = page(
        tmp_path,
        db={},
        files=files(first, []),
        today="2026-11-02",
        actions=["show-answer", "rate-3"],
    )
    c1 = deck["db"]["cards/" + ID + ".c1"]
    assert c1["reps"] == 1 and not deck["db"]["cards/" + ID + ".c2"]["log"]
    listed = [{"id": ID, "fact": KEY, "session": "S0001", "reason": "source_changed"}]
    deck = page(tmp_path, db=deck["db"], files=files(first, listed), today="2026-11-05")
    sibs = {k: v for k, v in deck["db"].items() if k.startswith("cards/" + ID)}
    assert len(sibs) == 3 and {v["suspended"] for v in sibs.values()} == {"source_changed"}
    assert "set aside" in deck["ids"]["status"]["text"]
    # the rewrite, released as an update with two blanks; the engine's list is then empty
    rewrite = statement(
        session="S0002",
        released="2026-11-06",
        update=True,
        cloze="In endocarditis, gentamicin {{c1::2 mg/kg}} {{c2::once daily}}.",
    )
    deck = page(
        tmp_path,
        db=deck["db"],
        files=files(dict(first, S0002=[rewrite]), []),
        today="2026-11-07",
    )
    got = {k.split(".")[-1]: v for k, v in deck["db"].items() if k.startswith("cards/" + ID)}
    assert [
        (k, v["state"], v["reps"], v["suspended"], v.get("gone")) for k, v in sorted(got.items())
    ] == [
        ("c1", "new", 0, False, None),
        ("c2", "new", 0, False, None),
        ("c3", "new", 0, False, "2026-11-07"),
    ]
    assert "2 mg/kg" in got["c1"]["cloze"] and got["c1"]["session"] == "S0002"
