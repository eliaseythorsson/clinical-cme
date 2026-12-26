"""The flashcard deck (issue #104, ADR 0017, ADR 0018): a standalone page (templates/deck.html)
that schedules the round's cards with FSRS and keeps them and every review in its own page
database; `close` sends a page store's released cards to it as files, once per round; the main
page links to it with a due count as of the last close; `start` never reads it.

The deck page's scripts run under node (tests/deck_harness.js), as the main page's do
(tests/test_page.py): the FSRS arithmetic is checked against fixed intervals and against a
Python mirror of the same formulas."""

import json
import math
import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import SKILL
from examples import cme
from folio import node
from test_cards import C_CARDS, Q_CARDS, checked, kit_c, kit_q
from test_keys import CASE_KEY, GRADES, Q_KEYS
from test_work_folder import DAY, Round

DECK = os.path.join(SKILL, "templates", "deck.html")
HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deck_harness.js")


def published(tmp_path):
    """The deck page as the close publishes it (the template with the Anki header filled in, #137)."""
    f = tmp_path / "deck-page.html"
    if not f.exists():
        f.write_text(cme.deck_page(), encoding="utf-8")
    return str(f)


def core(tmp_path, snippet, deck=None):
    f = tmp_path / "snippet.js"
    f.write_text(snippet, encoding="utf-8")
    r = subprocess.run(
        [node(), HARNESS, deck or published(tmp_path), "core", str(f)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def page(tmp_path, db, files=None, today="2026-11-28", actions=(), deck=None, **more):
    spec = tmp_path / ("spec-%d.json" % len(list(tmp_path.glob("spec-*.json"))))
    spec.write_text(
        json.dumps(
            {
                "db": db,
                "files": str(files) if files else None,
                "today": today,
                "actions": list(actions),
                **more,
            }
        ),
        encoding="utf-8",
    )
    r = subprocess.run(
        [node(), HARNESS, deck or published(tmp_path), "page", str(spec)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# ---- FSRS: a Python mirror of the page's formulas (FSRS-5, default weights) ---------------------

W = [
    0.40255,
    1.18385,
    3.173,
    15.69105,
    7.1949,
    0.5345,
    1.4604,
    0.0046,
    1.54575,
    0.1192,
    1.01925,
    1.9395,
    0.11,
    0.29605,
    2.2698,
    0.2315,
    2.9898,
    0.51655,
    0.6621,
]
DECAY, FACTOR = -0.5, 19 / 81


def clamp_d(d):
    return min(10.0, max(1.0, d))


def init_d(g):
    return clamp_d(W[4] - math.exp(W[5] * (g - 1)) + 1)


def next_d(d, g):
    damped = d + (-W[6] * (g - 3)) * (10 - d) / 9
    return clamp_d(W[7] * init_d(4) + (1 - W[7]) * damped)


def retrievability(t, s):
    return (1 + FACTOR * t / s) ** DECAY


def recall_s(d, s, r, g):
    bonus = (W[15] if g == 2 else 1) * (W[16] if g == 4 else 1)
    return s * (
        1 + math.exp(W[8]) * (11 - d) * s ** -W[9] * (math.exp(W[10] * (1 - r)) - 1) * bonus
    )


def forget_s(d, s, r):
    f = W[11] * d ** -W[12] * ((s + 1) ** W[13] - 1) * math.exp(W[14] * (1 - r))
    return min(f, s / math.exp(W[17] * W[18]))


def interval(s, retention=0.9):
    ivl = s / FACTOR * (retention ** (1 / DECAY) - 1)
    return min(36500, max(1, int(math.floor(ivl + 0.5))))


def mirror(ratings, gaps):
    """A card reviewed with `ratings`, each after the days in `gaps` (the first gap is unused):
    the interval after each review (0 for Again: back in today's queue)."""
    s = d = None
    out = []

    def after(g, t):
        if s is None:
            return W[g - 1], init_d(g)
        if t == 0:
            s2 = s * math.exp(W[17] * (g - 3 + W[18]))
        else:
            r = retrievability(t, s)
            s2 = forget_s(d, s, r) if g == 1 else recall_s(d, s, r, g)
        return s2, next_d(d, g)

    for n, g in enumerate(ratings):
        t = gaps[n] if n else 0
        ivl = {1: 0}
        for h in (2, 3, 4):  # Hard < Good < Easy in days
            ivl[h] = interval(after(h, t)[0])
            if h > 2 and ivl[h] <= ivl[h - 1]:
                ivl[h] = ivl[h - 1] + 1
        s, d = after(g, t)
        out.append(ivl[g])
    return out


def page_intervals(tmp_path, ratings, gaps):
    return core(
        tmp_path,
        """
      let card = {state: "new"}, day = "2026-01-01", out = [];
      const ratings = %s, gaps = %s;
      ratings.forEach((g, n) => {
        if (n) day = FSRS.addDays(day, gaps[n]);
        const next = FSRS.schedule(card, g, day, 0.9);
        out.push(next.ivl);
        card = Object.assign({}, card, next);
      });
      out;"""
        % (json.dumps(ratings), json.dumps(gaps)),
    )


def test_a_new_card_gets_the_fsrs5_default_first_intervals(tmp_path):
    # FSRS-5 defaults at 90% retention: Hard 1 day, Good 3 days, Easy 16 days; Again stays today
    out = core(
        tmp_path,
        'const p = FSRS.preview({state: "new"}, "2026-11-28", 0.9); [1,2,3,4].map(g => p[g].ivl)',
    )
    assert out == [0, 1, 3, 16]
    assert [mirror([g], [0])[0] for g in (1, 2, 3, 4)] == [0, 1, 3, 16]


@pytest.mark.parametrize(
    "ratings, gaps, expected",
    [
        (
            [3, 3, 3, 3],
            [0, 3, 11, 35],
            [3, 11, 35, 101],
        ),  # Good on time, each time (3 and 11 worked by hand)
        ([3, 1, 3, 3], [0, 3, 0, 1], None),  # a lapse, seen again the same day
        ([4, 3, 2, 4], [0, 16, 40, 30], None),
        ([2, 2, 2], [0, 1, 2], None),
        ([3, 3, 1, 1, 3], [0, 3, 20, 0, 1], None),
    ],
)
def test_the_page_schedules_as_the_formulas_say(tmp_path, ratings, gaps, expected):
    got = page_intervals(tmp_path, ratings, gaps)
    assert got == mirror(ratings, gaps)
    if expected:
        assert got == expected


def test_retention_090_gives_an_interval_equal_to_stability_and_hard_good_easy_are_ordered(
    tmp_path,
):
    out = core(
        tmp_path,
        """
      const cards = [{state: "review", s: 0.6, d: 9.9, last: "2026-11-27", reps: 3},
                     {state: "review", s: 40, d: 2, last: "2026-10-01", reps: 5}];
      [FSRS.interval(10, 0.9), FSRS.interval(10, 0.8)].concat(
        cards.map(c => { const p = FSRS.preview(c, "2026-11-28", 0.9); return [p[2].ivl, p[3].ivl, p[4].ivl]; }))""",
    )
    assert out[0] == 10 and out[1] > 10
    for hard, good, easy in out[2:]:
        assert 1 <= hard < good < easy


# ---- the deck's own logic ---------------------------------------------------------------------------


def round_card(n, gap=False, session="S0001", fact=None):
    fact = fact or "drug-%d/setting/dose" % n
    return {
        "id": cme.deck_card_id(fact),
        "fact": fact,
        "item": "Q1",
        "type": "mcq",
        "topic": "HEME-01",
        "subtopic": None,
        "tags": ["HEME-01"],
        "context": "ctx %d" % n,
        "cloze": "Give {{c1::%d mg}}." % n,
        "source": "Guideline",
        "date": "2024",
        "guideline": None,
        "status": "verified",
        "from_gap": gap,
        "gap": None,
        "session": session,
        "released": "2026-11-20",
    }


def test_the_queue_puts_due_reviews_first_then_new_cards_from_gaps_up_to_15_a_day(tmp_path):
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      const fresh = %s.map((c, n) => DeckCore.fromRound(c, "2026-11-20", n));
      const due = DeckCore.review(DeckCore.fromRound(%s, "2026-11-01", 0), 3, "2026-11-01", set);
      const later = Object.assign({}, due, {id: "cme-later", due: "2026-12-30"});
      const retired = Object.assign({}, due, {id: "cme-retired", retired: true});
      const q = DeckCore.queue(fresh.concat([due, later, retired]), "2026-11-28", set);
      [set, q.map(c => c.id), q.length]"""
        % (
            json.dumps([round_card(n, gap=n in (17, 18)) for n in range(20)]),
            json.dumps(round_card(99)),
        ),
    )
    settings, ids, length = out
    assert settings == {"new_per_day": 15, "retention": 0.9}
    assert length == 16 and ids[0] == cme.deck_card_id("drug-99/setting/dose")
    assert ids[1:3] == [
        cme.deck_card_id("drug-17/setting/dose"),
        cme.deck_card_id("drug-18/setting/dose"),
    ]
    assert ids[3] == cme.deck_card_id("drug-0/setting/dose")
    assert "cme-later" not in ids and "cme-retired" not in ids


def test_new_cards_already_started_today_count_against_the_days_allowance(tmp_path):
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings({new_per_day: 3});
      let cards = %s.map((c, n) => DeckCore.fromRound(c, "2026-11-28", n));
      cards[0] = DeckCore.review(cards[0], 3, "2026-11-28", set);
      cards[1] = DeckCore.review(cards[1], 1, "2026-11-28", set);
      const q = DeckCore.queue(cards, "2026-11-28", set);
      [q.length, q.filter(DeckCore.isNew).length, q[q.length - 1].id === cards[1].id,
       cards[1].log, cards[1].state]"""
        % json.dumps([round_card(n) for n in range(6)]),
    )
    length, new, again_in_queue, log, state = out
    # 3 a day, 2 begun; the failed one comes back today, after the new one
    assert new == 1 and length == 2 and again_in_queue
    assert log == [["2026-11-28", 1, 0, 0]] and state == "learning"


def test_failed_cards_come_last_the_one_failed_longest_ago_first(tmp_path):
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null), day = "2026-11-28";
      const all = %s.map((c, n) => DeckCore.fromRound(c, "2026-11-20", n)).sort((a, b) => a.id < b.id ? -1 : 1);
      const failed = all.slice(0, 3).map(c => DeckCore.review(c, 1, day, set));
      const twice = [DeckCore.review(failed[0], 1, day, set), failed[1], failed[2]];
      const at = (cards, opts) => DeckCore.queue(cards.concat(all[3]), day, set, opts)
        .map(c => all.findIndex(x => x.id === c.id));
      [at(failed, {failed: [1, 2, 0].map(n => all[n].id)}), at(failed, {failed: [0, 1, 0].map(n => all[n].id)}),
       at(failed), at(twice)]"""
        % json.dumps([round_card(n) for n in range(4)]),
    )
    # in the order given in this sitting (before it: first); without one, the fewest looks today first
    assert out == [[3, 1, 2, 0], [3, 2, 1, 0], [3, 0, 1, 2], [3, 1, 2, 0]]


def test_the_summary_is_counts_only_and_merging_a_card_twice_adds_nothing(tmp_path):
    out = core(
        tmp_path,
        """
      const set = DeckCore.settings(null);
      const a = DeckCore.fromRound(%s, "2026-11-20", 0);
      const reviewed = DeckCore.review(a, 3, "2026-11-20", set);
      const b = DeckCore.fromRound(%s, "2026-11-20", 1);
      const sm = DeckCore.summary([reviewed, b], "2026-11-21", set, ["S0001"]);
      [sm, DeckCore.merge(reviewed, a, "2026-11-28", 0), DeckCore.fromRound({id: "../x", cloze: "y"}, "2026-11-28", 0)]
    """
        % (json.dumps(round_card(1)), json.dumps(round_card(2))),
    )
    sm, merged, bad = out
    assert merged is None and bad is None
    assert (
        sm["due_from"] == "2026-11-21"
        and sm["due_cum"][:3] == [0, 0, 1]
        and len(sm["due_cum"]) == 30
    )
    assert (sm["total"], sm["new"], sm["new_left"], sm["new_per_day"], sm["merged"]) == (
        2,
        1,
        15,
        15,
        ["S0001"],
    )
    assert "Give" not in json.dumps(sm) and "ctx" not in json.dumps(sm)


def test_card_text_is_escaped_and_only_web_links_are_links(tmp_path):
    out = core(
        tmp_path,
        """
      [DeckCore.clozeHTML('<img src=x onerror=alert(1)> dose {{c1::<b>4 mg</b>::mg}}', false),
       DeckCore.clozeHTML('<i>x</i> {{c1::"5" mg}}', true),
       DeckCore.sourceHTML('NICE https://www.nice.org.uk/g?a=1&b=<2> and javascript:alert(1) data:x http://plain.example/y')]""",
    )
    hidden, shown, source = out
    assert (
        "<img" not in hidden and "&lt;img" in hidden and "4 mg" not in hidden and "[mg]" in hidden
    )
    assert "<i>" not in shown and '<span class="answer">&quot;5&quot; mg</span>' in shown
    assert (
        source.count("<a ") == 1
        and 'href="https://www.nice.org.uk/g?a=1&amp;b=&lt;2&gt;"' not in source
    )
    assert (
        'href="https://www.nice.org.uk/g?a=1&amp;b="' in source and "javascript:alert(1)" in source
    )
    assert 'href="javascript' not in source and 'href="data' not in source
    assert (
        'href="http:' not in source and "http://plain.example/y" in source
    )  # https only, as the runtime asks


def test_the_deck_page_carries_everything_it_runs():
    text = Path(DECK).read_text(encoding="utf-8")
    assert not re.search(r"<script[^>]*\bsrc=", text, re.I)
    assert not re.search(r"<link[^>]*\bhref=\"https?:", text, re.I)
    assert 'name="viewport"' in text and "apple-mobile-web-app-capable" in text
    assert re.search(r'<meta name="cme-deck-version" content="\d+\.\d+\.\d+">', text)
    # every call to the runtime's database is in the one storage adapter
    ui = re.search(r'<script id="deck-ui">([\s\S]*?)</script>', text).group(1)
    adapter = re.search(r"const Store = \{[\s\S]*?\n  \};", ui).group(0)
    rest = re.sub(r"//[^\n]*", "", ui.replace(adapter, ""))
    assert "claude.use" in adapter and ".collection(" in adapter and "fetch(" in adapter
    assert not re.search(r"claude\.use|\.collection\(|\bdb\.doc\(|fetch\(", rest)


# ---- the deck page, whole -----------------------------------------------------------------------


def round_files(tmp_path, sessions):
    folder = tmp_path / "deck-files"
    (folder / "cards").mkdir(parents=True, exist_ok=True)
    (folder / "cards" / "index.json").write_text(
        json.dumps({"schema": 1, "sessions": list(sessions)})
    )
    for sid, cards in sessions.items():
        (folder / "cards" / ("%s.json" % sid)).write_text(
            json.dumps({"schema": 1, "session": sid, "cards": cards})
        )
    return folder


def test_an_empty_deck_says_so(tmp_path):
    out = page(tmp_path, db={})
    assert out["ids"]["empty-h"]["text"] == "No cards yet" and out["ids"]["face"]["hidden"]
    assert out["ids"]["n-total"]["text"] == "0"
    assert out["db"]["deck/summary"]["total"] == 0


def test_without_a_database_the_page_says_where_to_open_it(tmp_path):
    out = page(tmp_path, db=None)
    assert "could not be reached" in out["ids"]["empty-h"]["text"]


def test_the_page_adds_a_rounds_cards_once_and_keeps_their_reviews(tmp_path):
    files = round_files(tmp_path, {"S0001": [round_card(1), round_card(2, gap=True)]})
    first = page(tmp_path, db={}, files=files, actions=["show-answer", "rate-3"])
    cards = {k: v for k, v in first["db"].items() if k.startswith("cards/")}
    assert len(cards) == 2
    gap_id = "cards/" + cme.deck_card_id("drug-2/setting/dose")
    assert cards[gap_id]["log"] == [
        ["2026-11-28", 3, 0, 3]
    ]  # the gap's card came first, rated Good
    assert cards[gap_id]["due"] == "2026-12-01" and cards[gap_id]["state"] == "review"
    assert first["db"]["deck/summary"]["merged"] == ["S0001"]
    # opened again (another device, a close run again): nothing added twice, the review kept
    again = page(tmp_path, db=first["db"], files=files, today="2026-11-28")
    assert {k: v for k, v in again["db"].items() if k.startswith("cards/")} == cards
    assert not [w for w in again["writes"] if w.startswith("cards/")]
    assert "cards/S0001.json" not in again["fetched"]
    # a summary that lost the round (an older device): the cards' own session still says it was added
    db = dict(first["db"], **{"deck/summary": dict(first["db"]["deck/summary"], merged=[])})
    third = page(tmp_path, db=db, files=files)
    assert not [w for w in third["writes"] if w.startswith("cards/")]


def test_the_page_lists_a_deck_past_the_runtimes_1000_documents_a_query(tmp_path):
    db = {}
    for n in range(1203):
        c = stored_card(n)
        db["cards/" + c["id"]] = c
    out = page(tmp_path, db=db)
    assert out["ids"]["n-total"]["text"] == "1203" and out["db"]["deck/summary"]["total"] == 1203


def stored_card(n):
    """A card as the deck stores it, new."""
    return dict(
        round_card(n),
        state="new",
        due=None,
        s=None,
        d=None,
        last=None,
        reps=0,
        lapses=0,
        added="2026-11-20",
        log=[],
        flag=None,
        retired=False,
        suspended=False,
        n=0,
    )


def test_the_page_shows_the_card_then_the_answer_with_its_source(tmp_path):
    c = dict(
        round_card(1),
        cloze="Adrenaline IM {{c1::0.5 mg}} <script>x</script>",
        source="Resus Council https://www.resus.org.uk/x",
    )
    files = round_files(tmp_path, {"S0001": [c]})
    front = page(tmp_path, db={}, files=files)
    assert (
        "0.5 mg" not in front["ids"]["cloze"]["html"]
        and "<script>" not in front["ids"]["cloze"]["html"]
    )
    assert front["ids"]["back"]["hidden"] and not front["ids"]["bar-show"]["hidden"]
    back = page(tmp_path, db={}, files=files, actions=["show-answer"])
    assert "0.5 mg" in back["ids"]["cloze"]["html"] and not back["ids"]["back"]["hidden"]
    assert back["ids"]["context"]["text"] == "ctx 1"
    assert '<a href="https://www.resus.org.uk/x"' in back["ids"]["source"]["html"]
    assert [back["ids"]["ivl-%d" % g]["text"] for g in (1, 2, 3, 4)] == ["today", "1d", "3d", "16d"]


def test_done_for_the_day_says_what_comes_tomorrow(tmp_path):
    files = round_files(tmp_path, {"S0001": [round_card(1)]})
    out = page(tmp_path, db={}, files=files, actions=["show-answer", "rate-2"])
    assert (
        out["ids"]["empty-h"]["text"] == "All done for today"
        and "1 card tomorrow" in out["ids"]["empty-p"]["text"]
    )


# ---- the engine: the close sends the cards to the deck ------------------------------------------


def page_round(tmp_path, config=None, home="own", **in_ledger):
    """A round on a page store whose cards live on a deck page of their own (`home`: "own", what
    these tests were written for; None or "page": on the main page, ADR 0042)."""
    rnd = Round(tmp_path).setup(config=config)
    st = dict(rnd.read_ledger(), **in_ledger)
    if home:
        st["deck"] = dict({"home": home}, **(st.get("deck") or {}))
    rnd.write_ledger(st)
    rnd.start(DAY, "--version", "5")
    rnd.play_to_feedback(GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    checked(rnd)  # the source check verified every card (#103)
    return rnd


def close(rnd, deck=None):
    rnd.write("B.md", "Reflection verbatim")
    args = ["--today", DAY, "close", "--work", rnd.path, "--reflection", json.dumps({"comfort": 4})]
    if deck is not None:
        args += ["--deck", json.dumps(deck)]
    return rnd.run_json(*args)


SUMMARY = {
    "format": 1,
    "updated": DAY,
    "total": 40,
    "new": 4,
    "new_left": 15,
    "new_per_day": 15,
    "retention": 0.9,
    "due_from": DAY,
    "due_cum": [7, 9] + [12] * 28,
    "merged": ["S0000"],
}
URL = "https://claude.ai/public/artifacts/0b4e-deck"


def test_save_says_the_close_goes_to_the_deck_for_a_page_store(tmp_path):
    out = page_round(tmp_path).save()
    assert out["cards"] == {"released": 3, "sealed": 0, "dropped": 0, "unchecked": 0, "deck": True}


def test_close_writes_the_rounds_cards_for_the_deck_and_the_snapshot_for_the_page(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    out = close(rnd, {"url": URL, "summary": SUMMARY})
    deck = out["deck"]
    assert (deck["title"], deck["url"], deck["create"], deck["cards"]) == (
        "CME Flashcards",
        URL,
        False,
        3,
    )
    assert (deck["due"], deck["as_of"]) == (7 + 7, DAY)  # 7 reviews due, 4 + 3 new cards
    assert sorted(f["as"] for f in deck["files"]) == [
        "cards/S0001.json",
        "cards/index.json",
        "index.html",
    ]
    files = {f["as"]: f["path"] for f in deck["files"]}
    assert Path(files["index.html"]).read_text(encoding="utf-8") == cme.deck_page()
    assert json.loads(Path(files["cards/index.json"]).read_text()) == {
        "schema": 1,
        "sessions": ["S0001"],
    }
    sent = json.loads(Path(files["cards/S0001.json"]).read_text())
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert [c["id"] for c in sent["cards"]] == [cme.deck_card_id(c["fact"]) for c in doc["cards"]]
    assert [{k: v for k, v in c.items() if k != "id"} for c in sent["cards"]] == doc["cards"]
    # the Anki file is still written, and the deck files are not in the store's publish set
    assert os.path.isfile(out["cards"]["anki"]) and not [
        f for f in out["files"] if "deck" in f["as"]
    ]
    ledger = rnd.read_json("publish", "data", "state.json")
    assert {k: ledger["deck"][k] for k in ("url", "sessions", "owed", "due", "as_of")} == {
        "url": URL,
        "sessions": ["S0001"],
        "owed": [],
        "due": 14,
        "as_of": DAY,
    }
    assert rnd.read_json("publish", "data", "page.json")[
        "deck"
    ] == {  # #106: the reviews' snapshot beside it
        "home": "own",
        "url": URL,
        "cards_due": 14,
        "as_of": DAY,
        "struggling": 0,
        "recall": [],
        "recall_days": None,
    }
    assert (
        cme.deck_card_id("a/b/c")
        == cme.anki_text([{"fact": "a/b/c", "cloze": "{{c1::x}}"}]).split("\t")[-1].strip()
    )


def test_close_run_again_sends_the_round_once(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    first = close(rnd, {"url": URL, "summary": SUMMARY})
    texts = {f["as"]: Path(f["path"]).read_text(encoding="utf-8") for f in first["deck"]["files"]}
    again = close(rnd, {"url": URL, "summary": SUMMARY})
    assert {
        f["as"]: Path(f["path"]).read_text(encoding="utf-8") for f in again["deck"]["files"]
    } == texts
    assert rnd.read_json("publish", "data", "state.json")["deck"]["sessions"] == ["S0001"]
    assert again["deck"]["due"] == first["deck"]["due"]
    # the deck page, opened on those files, adds each card once
    folder = os.path.join(rnd.path, "deck")
    out = page(tmp_path, db={}, files=folder)
    assert len([k for k in out["db"] if k.startswith("cards/")]) == 3
    out = page(tmp_path, db=out["db"], files=folder)
    assert not [w for w in out["writes"] if w.startswith("cards/")]


def test_a_page_stores_close_puts_the_deck_first_with_the_anki_file_attached(tmp_path):
    # issue #132: the deck is primary; the Anki file goes with the close message all the same
    rnd = page_round(tmp_path)
    rnd.save()
    out = close(rnd, {"url": URL, "summary": SUMMARY})
    deliver = out["cards"]["deliver"]
    assert deliver["attach"] == out["cards"]["anki"] and deliver["deck"] is True
    assert deliver["to"] == "the close message"
    assert "deck" in deliver["step"] and out["cards"]["anki"] in deliver["step"]


def test_a_round_whose_close_never_ran_reaches_the_deck_with_a_later_close(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()  # S0001: cards released, the learner leaves before the reflection
    rnd.publish()
    rnd.forget_job()
    rnd.start("2026-11-03", "--version", "6")
    rnd.play_to_feedback(GRADES, start=False)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    # the same facts again: the learner has them (S0001 released them), so only as updates (#105)
    rnd.write(
        "kit_questions.md",
        kit_q(*[c.replace("<!-- /card -->", "update: yes\n<!-- /card -->") for c in Q_CARDS]),
    )
    rnd.write(
        "kit_case.md",
        kit_c(*[c.replace("<!-- /card -->", "update: yes\n<!-- /card -->") for c in C_CARDS]),
    )
    checked(rnd)  # the source check verified every card (#103)
    saved = rnd.run_json("--today", "2026-11-03", "save", "--work", rnd.path)
    assert saved["deck_owed"] == ["S0001"]  # finalised as skipped: its cards are still owed
    ledger = rnd.read_json("publish", "data", "state.json")
    assert ledger["deck"]["owed"] == ["S0001", "S0002"] and ledger["deck"]["url"] is None
    assert rnd.read_json("publish", "data", "page.json")["deck"] is None
    # the earlier round's session file not read: it stays owed, named in the output
    os.rename(rnd.store("data", "sessions", "S0001.json"), rnd.store("S0001.json.away"))
    rnd.write("B.md", "Reflection verbatim")
    args = [
        "--today",
        "2026-11-03",
        "close",
        "--work",
        rnd.path,
        "--reflection",
        json.dumps({"comfort": 4}),
        "--deck",
        json.dumps({"url": URL, "summary": None}),
    ]
    out = rnd.run_json(*args)
    assert out["deck"]["owed"] == ["S0001"] and "rounds" not in out["deck"]
    assert rnd.read_json("publish", "data", "state.json")["deck"]["owed"] == ["S0001"]
    # read into the store copy, the close run again sends both rounds, each once
    os.rename(rnd.store("S0001.json.away"), rnd.store("data", "sessions", "S0001.json"))
    out = rnd.run_json(*args)
    deck = out["deck"]
    assert deck["rounds"] == ["S0002", "S0001"] and "owed" not in deck and deck["cards"] == 6
    assert sorted(f["as"] for f in deck["files"]) == [
        "cards/S0001.json",
        "cards/S0002.json",
        "cards/index.json",
        "index.html",
    ]
    ledger = rnd.read_json("publish", "data", "state.json")["deck"]
    assert ledger["sessions"] == ["S0002", "S0001"] and ledger["owed"] == []
    # the deck page adds each fact once (the later round updates the same facts: read first, it adds
    # them; the earlier round's cards, not updates, add nothing)
    page_out = page(tmp_path, db={}, files=os.path.join(rnd.path, "deck"))
    assert len([k for k in page_out["db"] if k.startswith("cards/")]) == 3
    assert sorted(page_out["db"]["deck/summary"]["merged"]) == ["S0001", "S0002"]


def test_the_deck_page_finishes_a_round_whose_cards_were_only_partly_added(tmp_path):
    files = round_files(tmp_path, {"S0001": [round_card(1), round_card(2), round_card(3)]})
    first = page(tmp_path, db={}, files=files)
    db = {
        k: v
        for k, v in first["db"].items()
        if k != "cards/" + cme.deck_card_id("drug-3/setting/dose")
    }
    db["deck/summary"] = dict(db["deck/summary"], merged=[])  # the visit stopped before its summary
    again = page(tmp_path, db=db, files=files)
    assert [w for w in again["writes"] if w.startswith("cards/")] == [
        "cards/" + cme.deck_card_id("drug-3/setting/dose")
    ]


def test_the_first_close_with_cards_makes_the_deck(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    out = close(rnd)  # no --deck: the deck is not known
    assert (
        out["deck"]["create"] is True and out["deck"]["url"] is None and out["deck"]["due"] is None
    )
    assert rnd.read_json("publish", "data", "page.json")["deck"] is None
    out = close(rnd, {"url": URL, "summary": None})  # made now, never opened: the new cards alone
    assert (out["deck"]["create"], out["deck"]["due"]) == (False, 3)


# ---- deck guards (#137): shared defaults, one Anki header, the page republished only when newer ------


def test_the_engines_deck_fallbacks_are_the_deck_pages_defaults(tmp_path):
    got = core(
        tmp_path,
        "({defaults: DeckCore.DEFAULTS, summary: DeckCore.summary([], '2026-11-28', "
        "DeckCore.settings(null), [])})",
    )
    assert got["defaults"]["new_per_day"] == cme.DECK_NEW_PER_DAY
    assert got["summary"]["new_per_day"] == cme.DECK_NEW_PER_DAY
    # a deck never opened (no summary) and one whose summary gives no allowance are counted the same
    assert cme.deck_due(None, cme.parse_date(DAY), added=40) == cme.DECK_NEW_PER_DAY
    bare = {k: v for k, v in SUMMARY.items() if k != "new_per_day"}
    assert cme.deck_due(bare, cme.parse_date(DAY), "S0009", 40) == 7 + cme.DECK_NEW_PER_DAY


def test_the_deck_version_is_one_number_in_page_summary_and_engine(tmp_path):
    text = Path(DECK).read_text(encoding="utf-8")
    assert cme.DECK_VERSION_RE.search(text).group(1) == cme.DECK_VERSION
    got = core(
        tmp_path,
        "({v: DeckCore.VERSION, s: DeckCore.summary([], '2026-11-28', DeckCore.settings(null), [])})",
    )
    assert got["v"] == got["s"]["version"] == cme.DECK_VERSION
    notes = re.findall(
        r"deck (\d+\.\d+\.\d+)",
        Path(os.path.join(SKILL, "CHANGELOG.md")).read_text(encoding="utf-8"),
    )
    assert notes and notes[0] == cme.DECK_VERSION, (
        "the newest deck version in CHANGELOG.md is %s" % notes[:1]
    )


def test_the_anki_header_is_written_once_and_both_files_carry_it(tmp_path):
    # one definition: the engine's; the template only holds the place it is filled into
    text = Path(DECK).read_text(encoding="utf-8")
    assert (
        not [line for line in cme.ANKI_HEADER.splitlines() if line in text]
        and text.count(cme.ANKI_SLOT) == 1
    )
    rnd = page_round(tmp_path)
    rnd.save()
    out = close(rnd, {"url": URL, "summary": None})
    files = {f["as"]: f["path"] for f in out["deck"]["files"]}
    sent = json.loads(Path(files["cards/S0001.json"]).read_text(encoding="utf-8"))["cards"]
    # the deck page the close wrote, run under node, exports what the close's Anki file holds
    exported = core(tmp_path, "DeckComforts.anki(%s)" % json.dumps(sent), deck=files["index.html"])
    anki = Path(out["cards"]["anki"]).read_text(encoding="utf-8")
    head = cme.ANKI_HEADER.count("\n")
    assert exported.splitlines()[:head] == anki.splitlines()[:head] == cme.ANKI_HEADER.splitlines()
    assert exported == anki


@pytest.mark.parametrize(
    "summary, sent",
    [
        (None, True),  # a deck never opened: its page is not known
        (SUMMARY, True),  # a page before 1.1.0 reports no version
        (dict(SUMMARY, version="1.0.0"), True),  # older: republished
        (dict(SUMMARY, version="0.9"), True),
        (dict(SUMMARY, version=7), True),  # not a version: not known to be current
        (dict(SUMMARY, version=cme.DECK_VERSION), False),  # current: left alone
        (dict(SUMMARY, version="99.0.0"), False),  # newer (a later skill published it): left alone
    ],
)
def test_close_republishes_the_deck_page_only_when_the_skills_is_newer(tmp_path, summary, sent):
    rnd = page_round(tmp_path)
    rnd.save()
    out = close(rnd, {"url": URL, "summary": summary})
    names = sorted(f["as"] for f in out["deck"]["files"])
    assert names == ["cards/S0001.json", "cards/index.json"] + (["index.html"] if sent else [])
    assert out["deck"]["cards"] == 3
    # a deck already current that is opened on these files adds the round's cards all the same
    if not sent:
        got = page(tmp_path, db={}, files=os.path.join(rnd.path, "deck"))
        assert len([k for k in got["db"] if k.startswith("cards/")]) == 3


def test_the_page_the_close_writes_reports_its_version_so_the_next_close_leaves_it(tmp_path):
    rnd = page_round(tmp_path)
    rnd.save()
    first = close(rnd, {"url": URL, "summary": None})
    assert "index.html" in [f["as"] for f in first["deck"]["files"]]
    opened = page(
        tmp_path,
        db={},
        files=os.path.join(rnd.path, "deck"),
        deck=os.path.join(rnd.path, "deck", "index.html"),
    )
    summary = opened["db"]["deck/summary"]
    assert summary["version"] == cme.DECK_VERSION
    again = close(rnd, {"url": URL, "summary": summary})
    assert "index.html" not in [f["as"] for f in again["deck"]["files"]]


def test_the_template_published_at_creation_reports_no_version_so_a_failed_publish_heals(tmp_path):
    # the deck is made from the raw template; if the close's publish then fails and the learner
    # opens that template, its summary must not pass as current, or the Anki export stays hidden
    rnd = page_round(tmp_path)
    rnd.save()
    close(rnd, {"url": URL, "summary": None})
    raw = page(tmp_path, db={}, files=os.path.join(rnd.path, "deck"), deck=DECK)
    summary = raw["db"]["deck/summary"]
    assert summary["version"] is None
    again = close(rnd, {"url": URL, "summary": summary})
    assert "index.html" in [f["as"] for f in again["deck"]["files"]]


@pytest.mark.parametrize(
    "deck", [{"url": "http://claude.ai/x"}, {"url": "javascript:alert(1)"}, ["x"]]
)
def test_close_refuses_a_deck_link_that_is_not_https(tmp_path, deck):
    rnd = page_round(tmp_path)
    rnd.save()
    rnd.write("B.md", "Reflection verbatim")
    r = rnd.run(
        "--today",
        DAY,
        "close",
        "--work",
        rnd.path,
        "--reflection",
        "{}",
        "--deck",
        json.dumps(deck),
        ok=False,
    )
    assert r.returncode != 0 and "--deck" in r.stdout


def test_a_folder_store_keeps_the_anki_file_and_has_no_deck(tmp_path):
    rnd = Round(tmp_path).setup()
    rnd.play_to_feedback(GRADES)
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("sealed_case.md", CASE_KEY)
    rnd.write("kit_questions.md", kit_q(*Q_CARDS))
    rnd.write("kit_case.md", kit_c(*C_CARDS))
    checked(rnd)  # the source check verified every card (#103)
    assert "deck" not in rnd.save()["cards"]
    out = close(rnd)
    assert "deck" not in out and os.path.isfile(out["cards"]["anki"])
    assert not os.path.exists(os.path.join(rnd.path, "deck"))
    assert "deck" not in rnd.read_json("publish", "data", "state.json")


@pytest.mark.parametrize(
    "summary, today, sid, added, due",
    [
        (None, DAY, "S0001", 20, 15),  # a new deck: the day's new cards
        (SUMMARY, DAY, "S0000", 3, 7 + 4),  # the round already merged
        (SUMMARY, "2026-11-02", "S0001", 3, 9 + 7),  # the next day
        (SUMMARY, "2027-03-01", "S0001", 3, 12 + 7),  # past the summary's month: its last day
        (dict(SUMMARY, new=30), DAY, "S0001", 3, 7 + 15),  # new cards up to 15 a day
        (
            dict(SUMMARY, new_left=2),
            DAY,
            "S0001",
            3,
            7 + 2,
        ),  # most of today's new cards already begun
        (dict(SUMMARY, new_left=2), "2026-11-02", "S0001", 3, 9 + 7),  # a new day, a new allowance
        (
            {"due_cum": "x", "new": -3},
            DAY,
            "S0001",
            2,
            2,
        ),  # a damaged summary counts as little as it can
    ],
)
def test_the_due_snapshot(summary, today, sid, added, due):
    assert cme.deck_due(summary, cme.parse_date(today), sid, added) == due


@pytest.mark.parametrize(
    "ahead, today, added, due",
    [
        ([5, 6, 8], DAY, 0, 5),  # what the page will show, not the 7 + 4 that are due
        ([5, 6, 8], "2026-11-02", 0, 6),  # the next day
        ([5, 6, 8], DAY, 3, 5 + 3),  # and the round's cards, which it does not count yet
        ([5, 6, 8], DAY, 30, 5 + 11),  # up to the day's allowance: 4 of the 15 are counted
        ([5, 6, 8], "2026-11-04", 0, 12 + 4),  # past its days: as before
        ("x", DAY, 0, 7 + 4),
        ([-1], DAY, 0, 7 + 4),
    ],
)
def test_the_due_snapshot_goes_by_what_the_page_will_show(ahead, today, added, due):
    summary = dict(SUMMARY, queue_ahead={"from": DAY, "n": ahead})
    assert cme.deck_due(summary, cme.parse_date(today), "S0001", added) == due


# ---- start never reads the deck -------------------------------------------------------------------


def test_start_never_reads_the_deck(tmp_path, monkeypatch):
    rnd = page_round(tmp_path)
    rnd.save()
    close(rnd, {"url": URL, "summary": SUMMARY})
    deck_dir = os.path.realpath(os.path.join(rnd.path, "deck"))
    template = os.path.realpath(DECK)
    opened = []
    real_open = open

    def spy(file, *a, **k):
        opened.append(
            os.path.realpath(str(file)) if isinstance(file, (str, bytes, os.PathLike)) else file
        )
        return real_open(file, *a, **k)

    import builtins

    monkeypatch.setattr(builtins, "open", spy)
    out = rnd.run_json("--today", "2026-11-02", "start", "--work", rnd.path, "--utc-offset", "0")
    monkeypatch.undo()
    assert out.get("ok", True) is not False
    if os.environ.get("CME_TEST_SUBPROCESS") != "1":  # in-process: every file the start opened
        assert opened and not [
            p
            for p in opened
            if isinstance(p, str) and (p.startswith(deck_dir + os.sep) or p == template)
        ]
    # nothing of the deck in what start prints, and no deck step in the turn-1 reading list
    assert "deck" not in json.dumps(out).lower()
    skill = Path(os.path.join(SKILL, "SKILL.md")).read_text(encoding="utf-8")
    turn1 = skill[
        skill.index("### Starting a round") : skill.index("### Every message from the learner")
    ]
    assert "deck" not in turn1.lower() and "CME Flashcards" not in turn1


# ---- the main page's Review cards button ----------------------------------------------------------
