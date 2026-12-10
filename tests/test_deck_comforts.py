"""The deck page's comforts (issue #107): Retire after 4 correct reviews in a row and an interval
of at least 21 days, with Bring back restoring the schedule; a tag filter; a tag's cram that
never writes review state; export to CSV (cards and review history) and to Anki (the engine's
file); settings (new cards a day, target retention) kept in `deck/settings` and used by the
scheduler. Run under node like the rest of the deck (tests/deck_harness.js)."""

import csv
import io
import json

import pytest

from examples import cme
from test_deck import core, page, round_card, stored_card

TODAY = "2026-11-28"


def reviewed(n, log, due="2027-01-20", tags=None, **extra):
    """A card as the deck stores it after the reviews in `log` ([date, rating, elapsed, interval])."""
    c = dict(
        stored_card(n),
        state="review",
        s=30.0,
        d=4.0,
        last=log[-1][0] if log else None,
        due=due,
        reps=len(log),
        lapses=0,
        log=log,
    )
    if tags is not None:
        c["tags"] = tags
    c.update(extra)
    return c


GOOD4 = [
    ["2026-08-01", 3, 0, 3],
    ["2026-08-04", 3, 3, 10],
    ["2026-08-14", 4, 10, 30],
    ["2026-09-13", 3, 30, 75],
]


def db_of(*cards, **docs):
    out = {"cards/" + c["id"]: c for c in cards}
    out.update(docs)
    return out


# ---- Retire and Bring back ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "log, extra, ok",
    [
        (GOOD4, {}, True),  # 4 Good/Easy, interval 75 days
        (GOOD4[:3], {}, False),  # 3 only
        (GOOD4[:3] + [["2026-09-13", 2, 30, 40]], {}, False),  # a Hard breaks the run
        ([["2026-07-01", 1, 0, 0]] + GOOD4, {}, True),  # an old Again before the run
        (
            GOOD4[:3] + [["2026-09-13", 1, 30, 0]] + GOOD4[:3],
            {},
            False,
        ),  # an Again within the last 4
        (GOOD4[:3] + [["2026-09-13", 3, 30, 20]], {}, False),  # interval 20 days: not yet
        (GOOD4[:3] + [["2026-09-13", 3, 30, 21]], {}, True),  # 21 days: offered
        (GOOD4, {"retired": True}, False),  # already retired
        ([], {"state": "new"}, False),
    ],
)
def test_the_retire_rule(tmp_path, log, extra, ok):
    card = reviewed(1, log, **extra)
    assert core(tmp_path, "DeckComforts.canRetire(%s)" % json.dumps(card)) is ok


def test_retire_keeps_the_schedule_and_bring_back_restores_it(tmp_path):
    card = reviewed(1, GOOD4, due="2026-11-27")
    out = core(
        tmp_path,
        """
      const c = %s, set = DeckCore.settings(null);
      const r = DeckComforts.retire(c, "2026-11-28"), b = DeckComforts.bringBack(r);
      const early = DeckComforts.retire(Object.assign({}, c, {log: c.log.slice(0, 3)}), "2026-11-28");
      [r, b, early, DeckCore.queue([r], "2026-11-28", set).length,
       DeckCore.queue([b], "2026-11-28", set).map(x => x.id),
       DeckCore.summary([r], "2026-11-28", set, []).due_cum[0]]"""
        % json.dumps(card),
    )
    retired, back, early, in_queue, back_queue, summary_due = out
    assert retired["retired"] is True and retired["retired_on"] == "2026-11-28"
    assert early is None and in_queue == 0 and summary_due == 0
    keep = ("state", "s", "d", "due", "last", "reps", "lapses", "log")
    assert {k: back[k] for k in keep} == {k: card[k] for k in keep}
    assert back["retired"] is False and back["retired_on"] is None and back_queue == [card["id"]]


def test_the_page_offers_retire_only_when_the_rule_holds_and_brings_the_card_back(tmp_path):
    good = reviewed(1, GOOD4, due="2026-11-27")
    short = reviewed(2, GOOD4[:3], due="2026-11-28")
    # the due card the rule allows comes first (due earlier)
    out = page(tmp_path, db=db_of(good, short), actions=["show-answer"])
    assert not out["ids"]["retire-box"]["hidden"]
    out = page(tmp_path, db=db_of(short), actions=["show-answer"])
    assert out["ids"]["retire-box"]["hidden"]
    # retired: kept in the db, out of the queue, listed with Bring back
    out = page(tmp_path, db=db_of(good, short), actions=["show-answer", "retire"])
    kept = out["db"]["cards/" + good["id"]]
    assert kept["retired"] is True and kept["due"] == good["due"] and kept["log"] == good["log"]
    assert out["ids"]["n-due"]["text"] == "1" and out["ids"]["n-retired"]["text"] == "1"
    assert 'data-id="%s"' % good["id"] in out["ids"]["retired-list"]["html"]
    assert out["db"]["deck/summary"]["due_cum"][0] == 1
    # Bring back: the schedule as it was, due again
    back = page(tmp_path, db=out["db"], actions=[{"click": "retired-list", "data_id": good["id"]}])
    card = back["db"]["cards/" + good["id"]]
    assert card["retired"] is False and {k: card[k] for k in ("due", "s", "d", "log", "state")} == {
        k: good[k] for k in ("due", "s", "d", "log", "state")
    }
    assert back["ids"]["n-due"]["text"] == "2" and back["ids"]["n-retired"]["text"] == "0"


# ---- tag filter and cram ----------------------------------------------------------------------------


def tagged_deck():
    a = reviewed(1, GOOD4[:2], due="2026-11-28", tags=["HEME-01"])
    b = reviewed(2, GOOD4[:2], due="2026-11-28", tags=["CARD-02"])
    later = reviewed(
        3, GOOD4[:2], due="2027-02-01", tags=["HEME-01"]
    )  # not due: only a cram shows it
    fresh = dict(stored_card(4), tags=["HEME-01"])
    gone = dict(reviewed(5, GOOD4, due="2026-11-01", tags=["HEME-01"]), retired=True)
    return a, b, later, fresh, gone


def test_the_tag_filter_keeps_one_tags_cards(tmp_path):
    a, b, later, fresh, gone = tagged_deck()
    out = page(tmp_path, db=db_of(a, b, later, fresh, gone))
    assert (out["ids"]["n-due"]["text"], out["ids"]["n-new"]["text"]) == ("2", "1")
    assert (
        "CARD-02 (1)" in out["ids"]["tag-filter"]["html"]
        and "HEME-01 (3)" in out["ids"]["tag-filter"]["html"]
    )
    assert out["ids"]["cram"]["disabled"]
    out = page(
        tmp_path,
        db=db_of(a, b, later, fresh, gone),
        actions=[{"set": "tag-filter", "value": "CARD-02"}],
    )
    assert (out["ids"]["n-due"]["text"], out["ids"]["n-new"]["text"]) == ("1", "0")
    assert "CARD-02" in out["ids"]["tags"]["html"] and "HEME-01" not in out["ids"]["tags"]["html"]
    assert not out["ids"]["cram"]["disabled"]


def test_a_cram_goes_through_every_card_of_the_tag_and_never_writes_review_state(tmp_path):
    a, b, later, fresh, gone = tagged_deck()
    db = db_of(a, b, later, fresh, gone)
    before = page(tmp_path, db=db)["db"]  # the summary of a first visit, written
    actions = [{"set": "tag-filter", "value": "HEME-01"}, "cram"]
    out = page(tmp_path, db=before, actions=actions)
    assert out["ids"]["cram-tag"]["text"] == "HEME-01" and out["ids"]["cram-left"]["text"] == "3"
    for g in (3, 1, 4, 2, 3):  # Again sends one to the end: 4 more to go
        actions += ["show-answer", "rate-%d" % g]
    out = page(tmp_path, db=before, actions=actions)
    assert out["ids"]["empty-h"]["text"] == "Cram of HEME-01 done"
    assert out["writes"] == [] and out["db"] == before  # not a card, not the summary
    assert all(out["ids"]["ivl-%d" % g]["text"] == "" for g in (1, 2, 3, 4))
    # the order: reviewed cards soonest due first, then new; Again at the end
    order = core(
        tmp_path,
        """
      const l = DeckComforts.cram(%s, "HEME-01");
      [l.map(c => c.id), DeckComforts.cramNext(l, 1).map(c => c.id), DeckComforts.cramNext(l, 3).map(c => c.id)]"""
        % json.dumps([fresh, later, a, b, gone]),
    )
    assert order[0] == [a["id"], later["id"], fresh["id"]]
    assert order[1] == [later["id"], fresh["id"], a["id"]] and order[2] == [
        later["id"],
        fresh["id"],
    ]
    # Stop: back to the day's queue, as it was
    out = page(
        tmp_path,
        db=before,
        actions=[
            {"set": "tag-filter", "value": "HEME-01"},
            "cram",
            "show-answer",
            "rate-3",
            "cram-stop",
        ],
    )
    assert (
        out["ids"]["cram-bar"]["hidden"]
        and out["ids"]["n-due"]["text"] == "1"
        and out["writes"] == []
    )


# ---- export ------------------------------------------------------------------------------------------


def tricky(n, **kw):
    c = dict(stored_card(n), **kw)
    return c


def test_the_csv_has_every_card_and_its_review_history_escaped(tmp_path):
    odd = tricky(
        1,
        cloze='Give {{c1::"0.5, mg"}}\nIM',
        context="line one,\r\nline two",
        source=" lead space",
        tags=["HEME-01", "PEDS-02"],
    )
    rev = reviewed(2, GOOD4, retired=True, retired_on="2026-11-20", suspended="flagged")
    text = core(tmp_path, "DeckComforts.csv(%s)" % json.dumps([rev, odd]))
    assert text.endswith("\r\n")
    rows = list(csv.DictReader(io.StringIO(text, newline="")))
    head = text.split("\r\n")[0].split(",")
    assert head[0] == "id" and head[-1] == "reviews" and len(rows) == 2
    by = {r["id"]: r for r in rows}
    assert by[odd["id"]]["cloze"] == odd["cloze"] and by[odd["id"]]["context"] == odd["context"]
    assert by[odd["id"]]["source"] == " lead space" and by[odd["id"]]["tags"] == "HEME-01 PEDS-02"
    assert by[odd["id"]]["reviews"] == "" and by[odd["id"]]["state"] == "new"
    r = by[rev["id"]]
    assert (
        r["reviews"] == "2026-08-01:3:0:3;2026-08-04:3:3:10;2026-08-14:4:10:30;2026-09-13:3:30:75"
    )
    assert (r["retired"], r["retired_on"], r["suspended"], r["reps"], r["due"]) == (
        "yes",
        "2026-11-20",
        "flagged",
        "4",
        rev["due"],
    )


def test_the_anki_export_is_the_engines_anki_file(tmp_path):
    cards = [
        round_card(1),
        round_card(2, gap=True),
        dict(
            round_card(3),
            cloze='#1 "quoted" {{c1::5 mg}}',
            context="two\nlines\tand tab",
            tags=["A B", " "],
        ),
        dict(round_card(4), cloze="", source=None, date=None),
        # #208: a figure goes on Back Extra in both files; one out of form in neither
        dict(
            round_card(5),
            figure={
                "link": "https://example.org/fig",
                "source": "Radiopaedia (sign-in)",
                "look": "the  ring",
                "sign_in": True,
            },
        ),
        dict(round_card(6), figure={"link": "ftp://x", "source": "S", "look": "L"}),
    ]
    stored = [dict(c, **{k: v for k, v in stored_card(0).items() if k not in c}) for c in cards]
    out = core(tmp_path, "DeckComforts.anki(%s)" % json.dumps(stored))
    assert out == cme.anki_text(cards)
    assert out.count(" — Figure: ") == 1 and "https://example.org/fig Look at the ring" in out
    # a retired card says so in its tags; nothing else changes
    gone = core(tmp_path, "DeckComforts.anki(%s)" % json.dumps([dict(stored[0], retired=True)]))
    assert gone == cme.anki_text(cards[:1]).replace("HEME-01\t", "HEME-01 clinical-cme::retired\t")


def test_the_template_unfilled_offers_no_anki_export(tmp_path):
    # the Anki header is the engine's, filled in when the close writes the page (#137): the
    # template as it stands has none, so it hides the Anki export and saves nothing for it
    from test_deck import DECK

    db = db_of(reviewed(1, GOOD4))
    out = page_with_downloads(tmp_path, db, ["more-open", "export-anki", "export-csv"], deck=DECK)
    assert out["ids"]["export-anki"]["hidden"] and not out["ids"]["export-csv"]["hidden"]
    assert [f["filename"] for f in out["saved"]] == ["clinical-cme-deck-%s.csv" % TODAY]
    assert not page_with_downloads(tmp_path, db, ["more-open"])["ids"]["export-anki"]["hidden"]


def test_the_page_exports_through_the_runtimes_downloads(tmp_path):
    db = db_of(reviewed(1, GOOD4), stored_card(2))
    out = page(tmp_path, db=db)
    assert out["ids"]["export-box"]["hidden"]  # no downloads in this view: no export
    spec_db = dict(db)
    out = page_with_downloads(tmp_path, spec_db, ["more-open", "export-csv", "export-anki"])
    assert not out["ids"]["export-box"]["hidden"] and not out["ids"]["more"]["hidden"]
    (f1, f2) = out["saved"]
    assert f1["filename"] == "clinical-cme-deck-%s.csv" % TODAY and f1["data"].startswith(
        "﻿id,fact,"
    )
    assert f1["data"].count("\r\n") == 3 and "2026-09-13:3:30:75" in f1["data"]
    assert f2["filename"] == "clinical-cme-deck-%s-anki.txt" % TODAY and f2["data"].startswith(
        "#separator:tab\n"
    )
    assert not [w for w in out["writes"] if w.startswith("cards/")]


@pytest.mark.parametrize(
    "value, neutral",
    [
        ('=HYPERLINK("https://x","y")', '\'=HYPERLINK("https://x","y")'),
        ("+1+cmd|' /C calc'!A0", "'+1+cmd|' /C calc'!A0"),
        ("-2+3", "'-2+3"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("  =1+1", "'  =1+1"),
        ("\t=1", "'\t=1"),
        ("\r=1", "'\r=1"),
        ("a = b", "a = b"),
        ("0.5 mg", "0.5 mg"),
        ("2026-08-01", "2026-08-01"),
    ],
)
def test_the_csv_neutralises_cells_a_spreadsheet_would_run(tmp_path, value, neutral):
    card = tricky(1, cloze=value, context=value, source=value, tags=[value.strip() or "x"])
    text = core(tmp_path, "DeckComforts.csv(%s)" % json.dumps([card]))
    row = next(csv.DictReader(io.StringIO(text, newline="")))
    assert row["cloze"] == row["context"] == row["source"] == neutral
    assert row["id"] == card["id"] and row["reviews"] == ""


@pytest.mark.parametrize(
    "code, hidden, said",
    [
        ("declined", False, ""),
        ("unavailable", True, "Export is not available here."),
        ("host_unavailable", False, "This app cannot save files"),
        ("rate_limited", False, "A save is already waiting"),
    ],
)
def test_a_refused_export_is_handled(tmp_path, code, hidden, said):
    db = db_of(reviewed(1, GOOD4))
    out = page_with_downloads(tmp_path, db, ["more-open", "export-csv"], downloads=code)
    assert out["saved"] == [] and out["ids"]["export-box"]["hidden"] is hidden
    assert out["ids"]["status"]["text"].startswith(said)


def page_with_downloads(tmp_path, db, actions, downloads=True, deck=None):
    import subprocess

    from test_deck import HARNESS, published
    from test_page import node

    spec = tmp_path / "spec-downloads.json"
    spec.write_text(
        json.dumps(
            {"db": db, "files": None, "today": TODAY, "actions": actions, "downloads": downloads}
        )
    )
    r = subprocess.run(
        [node(), HARNESS, deck or published(tmp_path), "page", str(spec)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# ---- settings ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "n, r, doc",
    [
        ("10", "85", {"new_per_day": 10, "retention": 0.85}),
        ("0", "70", {"new_per_day": 0, "retention": 0.7}),
        ("200", "99", {"new_per_day": 200, "retention": 0.99}),
        ("201", "90", None),
        ("-1", "90", None),
        ("2.5", "90", None),
        ("", "90", None),
        ("15", "69", None),
        ("15", "100", None),
        ("15", "", None),
        ("15", "0.9", None),
    ],
)
def test_the_settings_form_is_checked(tmp_path, n, r, doc):
    out = core(
        tmp_path, "DeckComforts.settingsDoc(%s, %s, '2026-11-28')" % (json.dumps(n), json.dumps(r))
    )
    assert (
        (out and {k: out[k] for k in ("new_per_day", "retention")}) == doc if doc else out is None
    )


def test_the_scheduler_uses_the_target_retention(tmp_path):
    out = core(
        tmp_path,
        """
      const c = DeckCore.review(DeckCore.fromRound(%s, "2026-11-01", 0), 3, "2026-11-01", DeckCore.settings(null));
      [0.9, 0.8, 0.95].map(r => DeckCore.review(c, 3, "2026-11-04", DeckCore.settings({retention: r})).log[1][3])"""
        % json.dumps(round_card(1)),
    )
    at90, at80, at95 = out
    assert at80 > at90 > at95


def test_settings_are_kept_in_the_deck_and_used_by_the_queue_and_summary(tmp_path):
    db = db_of(
        *[stored_card(n) for n in range(6)],
        **{"deck/settings": {"new_per_day": 2, "retention": 0.85}},
    )
    out = page(tmp_path, db=db)
    assert out["ids"]["n-new"]["text"] == "2"
    assert (out["ids"]["set-new"]["value"], out["ids"]["set-retention"]["value"]) == ("2", "85")
    assert (out["db"]["deck/summary"]["new_per_day"], out["db"]["deck/summary"]["retention"]) == (
        2,
        0.85,
    )
    # changed on the page: stored, the queue and the summary follow, and a review uses it
    out = page(
        tmp_path,
        db=db,
        actions=[
            {"set": "set-new", "value": "4"},
            {"set": "set-retention", "value": "80"},
            "settings-save",
            "show-answer",
            "rate-3",
        ],
    )
    assert {k: out["db"]["deck/settings"][k] for k in ("new_per_day", "retention")} == {
        "new_per_day": 4,
        "retention": 0.8,
    }
    sm = out["db"]["deck/summary"]
    assert (sm["new_per_day"], sm["retention"], sm["new_left"]) == (4, 0.8, 3)
    rated = [c for k, c in out["db"].items() if k.startswith("cards/") and c["log"]]
    assert len(rated) == 1 and rated[0]["log"][0][3] == core(
        tmp_path, 'FSRS.preview({state: "new"}, "2026-11-28", 0.8)[3].ivl'
    )
    # out of range: nothing stored
    bad = page(tmp_path, db=db, actions=[{"set": "set-new", "value": "500"}, "settings-save"])
    assert (
        bad["db"]["deck/settings"] == db["deck/settings"]
        and "0 to 200" in bad["ids"]["status"]["text"]
    )


def test_the_engine_counts_new_cards_with_the_decks_own_allowance():
    summary = {
        "format": 1,
        "updated": TODAY,
        "total": 40,
        "new": 20,
        "new_left": 5,
        "new_per_day": 5,
        "retention": 0.85,
        "due_from": TODAY,
        "due_cum": [7] * 30,
        "merged": [],
    }
    assert cme.deck_due(summary, cme.parse_date(TODAY), "S0001", 3) == 7 + 5
    assert cme.deck_due(summary, cme.parse_date("2026-11-29"), "S0001", 3) == 7 + 5
