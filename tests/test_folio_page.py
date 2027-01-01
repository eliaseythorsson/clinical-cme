# SPDX-License-Identifier: MIT
"""Folio's reading views show only the page file (issue #54), already blinded by the engine
(tests/test_page_file.py): no open gap, no coming topic, no due date. With what the views
say on a first day and how a session is read."""

import json
import os
import re
import shutil

import pytest

import folio
from conftest import CME, ROOT, load_engine, run_script
from test_page import HOSTILE, SECRETS, STATE, store_with

cme = load_engine()
VIEWS = ("home", "sessions", "progress", "library", "reviews", "settings")
FAR = "2031-05-06"


def opened(tmp_path, hash_="", actions=(), state=STATE, page=True, extra=None, **spec):
    """Folio on a store the engine wrote, at an address."""
    n = len(list(tmp_path.glob("eng-*")))
    store = store_with(tmp_path / ("eng-%d" % n), state, page, extra)
    return folio.run(tmp_path, actions, store=store, hash=hash_, **spec)


def scripts():
    """The reading views' own scripts, without comments."""
    text = "\n".join(folio.text("js", n + ".js") for n in VIEWS) + folio.text("js", "boot.js")
    return re.sub(
        r"/\*.*?\*/|^[ \t]*//[^\n]*$|(?<=[;{},)])[ \t]+//[^\n]*$", "", text, flags=re.S | re.M
    )


# ---- node in CI


def test_ci_installs_node_so_the_pages_tests_run():
    with open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8") as fh:
        assert "actions/setup-node" in fh.read()


def test_a_missing_node_fails_in_ci_and_skips_elsewhere(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.setenv("CI", "true")
    with pytest.raises(pytest.fail.Exception):
        folio.node()
    monkeypatch.delenv("CI")
    with pytest.raises(pytest.skip.Exception):
        folio.node()


# ---- the scripts


def test_no_view_is_about_gaps_or_what_is_due():
    text = scripts() + folio.text("index.html")
    for phrase in (
        "Open gaps",
        "Due now",
        "Next review",
        "most urgent",
        "Overdue",
        "Due today",
        "ready for review",
        "Active drills",
    ):
        assert phrase not in text, phrase
    assert not re.search(r"\.due\b|\.gaps\b|\.drills\b", text)


def test_the_views_know_no_field_of_the_ledger():
    text = scripts()
    # the ledger is fetched in one place, the export
    assert text.count("data/state.json") == 1
    assert text.index("data/state.json") > text.index("async function backup")
    names = set(cme.DEFAULT_CONFIG) | set(cme.DEFAULT_PROFILE)
    names |= set(cme.new_state(cme.parse_date("2026-01-01")))
    names = {n for n in names if "_" in n}
    names |= {"next_due", "period_start", "unreflected", "previous", "resolved", "errata", "agg"}
    assert {"session_minutes", "round_set_at", "domain_self_ratings", "next_id"} <= names
    # the extras are the page file's fields too (issue #113): named once each, in the list of switches
    # and the number's own constant, and a library entry's kind
    extras = re.findall(r"const EXTRAS = \[.*?\]\];", text, flags=re.S)
    assert len(extras) == 1 and all('"%s"' % k in extras[0] for k in cme.EXTRAS)
    text = text.replace(extras[0], "").replace('const HOOD = "under_the_hood"', "")
    text = text.replace('const CARDS = "cards_per_round"', "")
    text = text.replace(r"/^errata\b/i", "")  # a heading of the session log
    for name in sorted(names):
        assert not re.search(r"\b%s\b" % re.escape(name), text), name
    assert not re.search(r"\.(config|profile)\b", text)


def test_basis_questions_are_named_only_as_the_setting():
    """Rule 14: a round's basis question is never announced, before or after."""
    text = re.sub(r"const EXTRAS = \[.*?\]\];", "", scripts(), flags=re.S)
    assert not re.search(r"basis[ _-]?q|basis_cand|\.basis\b", text, flags=re.I)


def test_no_limit_and_no_minutes_of_its_own():
    text = folio.text("js", "settings.js")
    assert not re.search(r"\b\d+\s*\*\s*m\.(mcqs|focused)|m\.(mcqs|focused)\s*\*\s*\d", text)
    assert "minutes_per" in text and ".limits" in text
    for hi in (v[1] for v in cme.ROUND_LIMITS.values()):
        assert not re.search(r"\[\s*\d+\s*,\s*%d\s*\]" % hi, text)


def test_the_page_carries_a_version_the_engine_can_read():
    m = cme.PAGE_VERSION_RE.search(folio.text("index.html"))
    assert m and cme.version_tuple(m.group(1)) >= cme.version_tuple(cme.PAGE_VERSION)


def test_what_a_browser_keeps_is_asked_for_in_one_guarded_place():
    text = scripts()
    assert "localStorage" not in text and "sessionStorage" not in text  # Folio.local alone
    assert '"cme/library-done"' in text


def test_no_date_goes_into_the_page_unescaped():
    bare = r"<[a-z][^>`]*>\$\{(?:[^}`]*\? )?(?:F\.)?(?:fmt|short|long)Date"
    assert not re.findall(bare, scripts())


# ---- blinding, on every view


@pytest.mark.parametrize(
    "view", ["", "progress", "library", "reviews", "preferences", "session-S0001"]
)
def test_no_view_names_a_gap_or_a_due_date(tmp_path, view):
    out = opened(tmp_path, view, db={}, actions=[{"wait": 50}])
    for secret in SECRETS:
        assert secret not in out["text"], secret
    assert not re.search(r"overdue|due today|open gap", out["seen"], flags=re.I)
    assert FAR not in out["text"] and "May 2031" not in out["text"]
    assert "9 Jan" not in out["text"] and "20 Feb" not in out["text"]


def test_a_view_reads_the_page_file_alone(tmp_path):
    for view in ("", "progress", "library", "reviews", "preferences"):
        assert opened(tmp_path, view, state=dict(STATE, profile={}))["fetched"] == [
            "data/page.json"
        ], view


# ---- progress


def test_topics_are_ordered_by_the_last_test_and_not_by_urgency(tmp_path):
    out = opened(tmp_path, "progress")
    assert out["h1"] == ["Three topics tested so far."]
    seen = out.seen("topics")
    order = sorted(("Alpha topic", "Beta topic", "Gamma topic"), key=seen.index)
    assert order == ["Beta topic", "Gamma topic", "Alpha topic"]  # by due it was Alpha first
    assert seen.count("Last tested") == 3 and "4.0" in seen
    whole = out.seen("progress-root")
    assert "average 3.7 of" in whole and "Two rounds since 1 March 2020, 4.0 of" in whole
    assert "Your target is three a week" in whole


def test_calibration_is_said_in_words(tmp_path):
    cal = ("aligned", "overconfident", "underconfident", "confident_error", "not_rated", None)
    page = {
        "sessions": [],
        "topics": [
            {
                "id": "AAA-0%d" % n,
                "label": "T%d" % n,
                "mastery": 3,
                "last": "2026-12-2%d" % n,
                "calibration": c,
            }
            for n, c in enumerate(cal)
        ],
    }
    seen = folio.run(tmp_path, page=page, hash="progress").seen("topics")
    said = re.findall(r"Last tested 2\d December(?:, ([a-z, ]+))?", seen)
    assert [x.strip() for x in said] == [
        "well calibrated",
        "overconfident",
        "underconfident",
        "sure, and wrong",
        "",
        "",
    ]


def test_a_topic_opens_to_the_sub_topics_already_tested(tmp_path):
    from test_two_level import DAY, fresh_two_level, it, record

    st = fresh_two_level()
    record(st, DAY, it("CARD-03", "CARD-03b", mastery=3))
    out = opened(tmp_path, "progress", state=st)
    sub = "Rate versus rhythm control and cardioversion"
    assert "One sub-topic" in out["seen"] and sub not in out["seen"] and sub in out["text"]
    assert "CARD-03a" not in out["text"]  # never one not yet tested
    out = opened(tmp_path, "progress", [{"click": "#topics summary"}], state=st)
    seen = out["seen"]
    assert seen.index("Atrial fibrillation") < seen.index(sub)


def test_many_topics_are_shown_a_dozen_at_first_and_whole_when_asked(tmp_path):
    topics = [{"id": "A-%d" % n, "label": "Topic %d." % n, "mastery": 3} for n in range(30)]
    page = {"sessions": [], "topics": topics}
    out = folio.run(tmp_path, page=page, hash="progress")
    assert "Topic 11." in out["seen"] and "Topic 12." not in out["seen"]
    out = folio.run(tmp_path, [{"press": "Show all 30 topics"}], page=page, hash="progress")
    assert "Topic 29." in out["seen"] and "Show all" not in out["seen"]
    assert out["focus_text"] == "" or "Topic 12." in out["focus_text"]


def test_positions_are_in_the_learners_words(tmp_path):
    note = {
        "id": "P0001",
        "topic": "BBB-02",
        "point": "THE-POINT",
        "text": "MY-OWN-WORDS",
        "set": "2020-03-04",
        "confirmed": "2020-03-04",
        "session": "S0001",
    }
    assert "Your positions" not in opened(tmp_path, "progress")["seen"]
    out = opened(tmp_path, "progress", state=dict(STATE, positions=[note]))
    for shown in ("Beta topic", "THE-POINT", "MY-OWN-WORDS", "Since 4 March 2020"):
        assert shown in out.seen("positions"), shown
    assert "S0001" not in out.html("positions")


def test_recall_by_topic_and_the_count_only_where_it_is_not_known_better(tmp_path):
    deck = {
        "url": "https://claude.ai/x",
        "cards_due": 7,
        "as_of": "2026-12-20",
        "struggling": 1,
        "recall": [{"topic": "GI-06", "label": "Liver", "reviews": 12, "recalled": 83}],
        "recall_days": 90,
    }
    page = {"sessions": [], "topics": [{"id": "GI-06", "label": "Liver", "mastery": 3}]}
    out = folio.run(tmp_path, page=dict(page, deck=dict(deck, home="page")), hash="progress")
    seen = out["seen"]
    assert "Recall, as of 20 December" in seen and "83%" in seen and "12 reviews" in seen
    assert "One card is struggling" in seen and "over the last 90 days" in seen
    assert "7 cards due" not in seen  # the page itself counts today's cards, on home
    out = folio.run(tmp_path, page=dict(page, deck=dict(deck, home="own")), hash="progress")
    assert "About 7 cards due." in out["seen"]


# ---- the first day


@pytest.mark.parametrize(
    "view, title",
    [
        ("progress", "Your results will gather here."),
        ("library", "What your rounds give you to read is kept here."),
        ("reviews", "A progress review comes after about six weeks."),
    ],
)
def test_an_empty_section_says_what_will_fill_it(tmp_path, view, title):
    empty = dict(sessions=[], reviews=[], topics=[], library=[], next_review="2027-02-01")
    out = folio.run(tmp_path, page=empty, hash=view)
    assert out["h1"] == [title]
    if view == "reviews":
        assert "Your first is on 1 February" in out["seen"]
    # before setup too, where there is no page file at all
    assert folio.run(tmp_path, extra={"data/x.json": {}}, hash=view)["h1"] == [title]


# ---- the list and its search

SESSIONS = {
    i: {"id": i, "date": "2020-0%d-01" % n, "title": "Round " + i, "transcript": "TEXT-" + i}
    for n, i in enumerate(("S0001", "S0002"), 1)
}
LISTED = {
    "sessions": [{k: v for k, v in d.items() if k != "transcript"} for d in SESSIONS.values()]
}


def listed(tmp_path, actions, page=LISTED, sessions=SESSIONS, **spec):
    return folio.run(tmp_path, actions, page=page, sessions=sessions, **spec)


def test_the_history_and_its_scores(tmp_path):
    out = opened(tmp_path)
    seen = out.seen("s-list")
    assert seen.index("OTHER-PAST-SESSION") < seen.rindex("PAST-SESSION-TITLE")
    assert "PAST-SESSION-TITLE" in seen and "4 Mar 2020" in seen and "3.5" in seen


def test_a_row_says_what_the_round_held_or_what_it_taught(tmp_path):
    s = [
        {
            "id": "S0004",
            "date": "2026-12-04",
            "title": "A",
            "mix": {"mcqs": 1, "focused": 3, "case": True},
            "summary": "SUM-A",
        },
        {"id": "S0003", "date": "2026-12-03", "title": "B", "summary": "SUM-B <i>"},
        {"id": "S0002", "date": "2026-12-02", "title": "C", "summary": "SUM-C", "reflected": False},
        {"id": "S0001", "date": "2026-12-01", "drill": "x"},
    ]
    seen = folio.run(tmp_path, page={"sessions": s}).seen("s-list")
    assert "One multiple-choice question, three focused questions and a case" in seen
    assert "SUM-A" not in seen and "SUM-B <i>" in seen
    assert "Reflection not yet written" in seen and "Session S0001" in seen and "Drill" in seen


def test_a_search_finds_titles_tags_topics_and_the_whole_text(tmp_path):
    page = {
        "sessions": [
            dict(LISTED["sessions"][0], tags=["anchoring"], topics=["RENAL-02"]),
            LISTED["sessions"][1],
        ],
        "topics": [{"id": "RENAL-02", "label": "Sodium"}],
    }
    sessions = dict(SESSIONS, S0002=dict(SESSIONS["S0002"], closing="CLOSE", addendum="ADDED"))
    one, two = "Round S0001", "Round S0002"
    for q, hits in (
        ("round", [one, two]),
        ("ANCHORING", [one]),
        ("renal-02", [one]),
        ("sodium", [one]),
        ("text-s0002", [two]),
        ("close added", [two]),
        ("1 february 2020", [two]),
        ("s0001 close", []),
    ):
        out = listed(tmp_path, [{"type": "q", "value": q, "wait": 50}], page, sessions)
        seen = out.seen("s-list")
        assert [t for t in (one, two) if t in seen] == hits, q
        said = {2: "Two sessions", 1: "One session", 0: "No session matches that search."}
        assert out.seen("s-status") == said[len(hits)], q
    assert len(listed(tmp_path, [])["fetched"]) == 1  # no text is read before a search


def test_a_search_says_when_it_could_not_read_everything(tmp_path):
    look = {"type": "q", "value": "text-s0001", "wait": 3000}
    out = listed(tmp_path, [{"files": "down"}, look])
    assert "some could not be read" in out.seen("s-status")
    assert len(out["fetched"]) < 20  # it does not ask again by itself
    out = listed(tmp_path, [{"files": "down"}, look, {"files": "up"}, look])
    assert "Round S0001" in out.seen("s-list") and "Round S0002" not in out.seen("s-list")


def test_without_a_connection_a_search_does_not_ask_for_every_session(tmp_path):
    many = {
        "sessions": [{"id": "S%04d" % n, "date": "2020-01-01", "title": "T"} for n in range(60)]
    }
    steps = [{"files": "down"}, {"type": "q", "value": "nowhere", "wait": 20000}]
    assert len(listed(tmp_path, steps, many)["fetched"]) < 20


def test_a_session_being_read_is_not_asked_for_twice(tmp_path):
    steps = [{"type": "q", "value": "round"}, {"click": "s-row-S0001", "wait": 300}]
    out = listed(tmp_path, steps, slow={"data/sessions": 100})
    assert out["fetched"].count("data/sessions/S0001.json") == 1
    assert "TEXT-S0001" in out.seen("s-detail")


def test_a_letter_alone_is_not_marked(tmp_path):
    sessions = {"S0001": dict(SESSIONS["S0001"], transcript="better later")}
    steps = [{"type": "q", "value": "t later", "wait": 50}, "s-row-S0001"]
    html = listed(tmp_path, steps, sessions=sessions).html("s-detail")
    assert "better <mark>later</mark>" in html


def test_a_search_goes_on_past_a_damaged_and_a_missing_session(tmp_path):
    page = {
        "sessions": LISTED["sessions"] + [{"id": "S0003", "date": "2020-01-01", "title": "Gone"}]
    }
    out = listed(
        tmp_path, [{"type": "q", "value": "text-s0002", "wait": 50}], page, damaged="S0001"
    )
    assert out.seen("s-status") == "One session" and "Round S0002" in out.seen("s-list")


def test_back_finds_the_search_the_row_and_the_place(tmp_path):
    go = [{"type": "q", "value": "round", "wait": 50}, {"scroll": 700}, "s-row-S0002"]
    out = listed(tmp_path, go)
    assert out["hash"] == "#session-S0002" and out["h1"] == ["Round S0002"]
    out = listed(tmp_path, go + ["back"])
    assert out["focus"] == "s-row-S0002" and out["scroll"] == 700
    assert out["ids"]["q"]["value"] == "round"


# ---- the block, on home


@pytest.mark.parametrize(
    "done, shown",
    [
        (4, "Alphology: 4 of 12 rounds in this block."),
        (0, "Alphology: a block of 12 rounds, which starts with your next round."),
        (
            12,
            "Alphology: this block of 12 rounds is finished. The next one starts with your next round.",
        ),
    ],
)
def test_home_says_where_the_block_stands(tmp_path, done, shown):
    block = {"theme": "AAA", "round": done, "length": 12, "reason": "SECRET-REASON"}
    out = opened(tmp_path, state=dict(STATE, block=block))
    assert out.seen("home-block") == shown and "SECRET-REASON" not in out["text"]


# ---- one session

LOG = """### Questions — as presented

**Q1.** QUESTION

### Your answers — questions (verbatim)

ANSWER-Q

### Feedback — questions (as sent)

### Rubric

FEEDBACK-Q

### Case — as presented (in two pieces)

CASE

### Your answers — case (verbatim)

ANSWER-C

### Stage 2 — as presented

STAGE

### Your final answers (verbatim)

FINAL

### Feedback (as sent)

## Case

FEEDBACK-C

## Round summary

**Remember**

- First *rule*.
- Second rule,
  on two lines.

**Scores:** sodium 2.5 · Q2 widgets 4 · potassium (case) 3.5/5. Round 3.3.
"""
CLOSING = "### Reflection (verbatim)\n\nMINE\n\n### Coded analysis\n\nCODES"


def one(tmp_path, actions=(), page=None, **doc):
    base = {
        "id": "S0001",
        "date": "2026-12-20",
        "title": "One",
        "score": 3.3,
        "minutes": 40,
        "summary": "SUMMARY",
    }
    return folio.run(
        tmp_path,
        actions,
        page=page or {"sessions": [base]},
        sessions={"S0001": dict(base, **doc)},
        hash="session-S0001",
    )


def names(out):
    return re.findall(r'<summary><h3 class="h3">(.*?)</h3>', out.html("s-detail"))


def test_a_record_is_a_list_of_parts_with_nothing_left_out(tmp_path):
    out = one(tmp_path, transcript=LOG, closing=CLOSING, addendum="## Addendum · 2026\n\nLATER")
    assert names(out) == [
        "The questions",
        "Your answers to the questions",
        "Feedback on the questions",
        "The case",
        "Your answers on the case",
        "The case, stage 2",
        "Your final answers",
        "Feedback on the case and the round",
        "Your reflection",
        "Coded analysis",
        "Added later",
    ]
    for text in (
        "QUESTION",
        "ANSWER-Q",
        "FEEDBACK-Q",
        "CASE",
        "ANSWER-C",
        "STAGE",
        "FINAL",
        "FEEDBACK-C",
        "MINE",
        "CODES",
        "LATER",
    ):
        assert text in out.html("s-detail") and text not in out["seen"], text
    assert "In two pieces" in out["seen"]  # what a heading adds of its own
    assert out.seen("s-meta").replace("\xa0", " ") == "20 December, 40 minutes, 3.3 of 5"


def test_a_part_opens_alone_all_open_at_once_and_stay_open_for_the_way_back(tmp_path):
    part = {"click": "#part-4 > summary"}
    out = one(tmp_path, [part], transcript=LOG)
    assert "ANSWER-C" in out["seen"] and "ANSWER-Q" not in out["seen"]
    out = one(tmp_path, [part, "back", {"back": True}], transcript=LOG)
    assert "ANSWER-C" in out["seen"]
    out = one(tmp_path, ["s-all"], transcript=LOG)
    assert "ANSWER-C" in out["seen"] and "FEEDBACK-Q" in out["seen"]
    assert out.seen("s-all") == "Close all parts"
    assert "ANSWER-C" not in one(tmp_path, ["s-all", "s-all"], transcript=LOG)["seen"]


def test_what_to_remember_and_the_scores_come_first(tmp_path):
    out = one(tmp_path, transcript=LOG)
    keep = out.seen("s-remember")
    assert "First rule." in keep and "Second rule, on two lines." in keep
    seen = " ".join(out.seen("s-scores").split())
    assert seen == "Scores Sodium 2.5 Widgets Question 2 4.0 Potassium Case 3.5"
    assert out["seen"].index("To remember") < out["seen"].index("Scores")
    assert out["seen"].index("Scores") < out["seen"].index("The full record")
    old = one(tmp_path, transcript=LOG.split("## Round summary")[0])
    assert "To remember" not in old["seen"] and "Scores" not in old["seen"]
    assert "SUMMARY" in old.seen("s-summary")


@pytest.mark.parametrize(
    "text, lines",
    [
        ("**Remember:** Act early; look twice", ["Act early", "look twice"]),
        ("- **Remember**: Keep below 1.5 mg. Then stop.", ["Keep below 1.5 mg.", "Then stop."]),
        ("### Remember\n\n1. One\n2. Two\n\nMore", ["One", "Two"]),
        ("The rule to remember: none", []),
        ("Remember to ask.", []),
    ],
)
def test_the_lines_to_remember_in_every_form(tmp_path, text, lines):
    out = one(tmp_path, transcript="Before\n\n" + text)
    got = re.findall(r"<li><p>(.*?)</p>\n?</li>", out["ids"].get("s-remember", {}).get("html", ""))
    assert got == lines


@pytest.mark.parametrize(
    "text, shown",
    [
        (
            "| Topic | Mastery | Note |\n|---|---|---|\n| Sodium | **3** | a |\n| Stones (case) | 2.5 | b |",
            ["Sodium", "Stones"],
        ),
        (
            "| Element | Score |\n|---|---|\n| Rise | 1 |\n| Plan | 0 |",
            None,
        ),  # a rubric is no list of items
        ("**Scores:** sodium 3 · stones not scored", None),  # doubtful: nothing is shown
        ("**Scores:** sodium 7 · stones 3", None),
        ("**Scores:** sodium 7 · stones 3 · widgets 2", None),
        (
            "| Topic | Score |\n|---|---|\n| Sodium | 3 |\n| Stones | 2 |\n| Rest | not scored |",
            None,
        ),
    ],
)
def test_scores_are_shown_only_when_the_record_is_plain_about_them(tmp_path, text, shown):
    out = one(tmp_path, transcript="Before\n\n" + text)
    assert ("s-scores" in out["ids"]) == (shown is not None)
    for name in shown or []:
        assert name in out.seen("s-scores")


def test_a_long_part_has_its_places_and_a_search_is_marked_in_it(tmp_path):
    long = (
        "## First place\n\n"
        + "word " * 900
        + "\n\n## Second <b> place\n\nsepsis & more <i>sepsis</i>"
    )
    log = LOG.replace("FEEDBACK-Q", long)
    go = [{"click": "#part-2 > summary"}]
    out = one(tmp_path, go + [{"press": "Second <b> place"}], transcript=log)
    assert out["focus"] == "part-2-p1"
    find = [{"type": "q", "value": "sepsis amp", "wait": 50}, "s-row-S0001", *go]
    page = {"sessions": [{"id": "S0001", "date": "2026-12-20", "title": "One", "summary": "amp"}]}
    out = one(tmp_path, ["back", *find], page=page, transcript=log)
    html = out.html("part-2")
    assert html.count("<mark>sepsis</mark>") == 2 and "&amp; more" in html
    assert "Has the words you searched for" in out.seen("part-2")
    assert "Has the words you searched for" not in out.html("part-0")


def test_a_session_found_by_a_search_opens_at_the_word(tmp_path):
    find = ["back", {"type": "q", "value": "stage feedback-c", "wait": 50}, "s-row-S0001"]
    out = one(tmp_path, find, transcript=LOG)
    assert "FEEDBACK-C" in out["seen"] or "STAGE" in out["seen"]
    assert re.search(r'<p tabindex="-1"><mark>', out.html("s-detail")) and out["focus_text"]
    assert out.seen("s-found") == "Go to “stage feedback-c” in this session"
    # opened otherwise, or on the way back, it stands as it was
    away = one(tmp_path, find[:2] + [{"go": "#reviews"}, {"go": "#session-S0001"}], transcript=LOG)
    assert "FEEDBACK-C" not in away["seen"] and away.shown("s-found")
    # found by its title alone: from the top, and nothing to go to
    title = one(
        tmp_path,
        ["back", {"type": "q", "value": "one", "wait": 50}, "s-row-S0001"],
        transcript="Free text",
    )
    assert "s-found" not in title["ids"] and title["focus_text"] == "One"


CUT = "recurrent fever, diarrhoea and right lower abdominal pain on day 13 of treatment for a wi…"


def test_a_title_starts_with_a_capital_and_ends_at_a_whole_word(tmp_path):
    assert len(CUT) == 90
    page = {
        "sessions": [
            {"id": "S0001", "date": "2026-12-20", "title": CUT},
            {"id": "S0002", "date": "2026-12-19", "title": "pH 7.1 and drowsy"},
        ],
        "library": [{"session": "S0001", "date": "2026-12-20", "kind": "reading", "title": "x"}],
    }
    shown = (
        "Recurrent fever, diarrhoea and right lower abdominal pain on day 13 of treatment for a…"
    )
    seen = folio.run(tmp_path, page=page).seen("s-list")
    assert shown in seen and "pH 7.1 and drowsy" in seen
    assert shown in folio.run(tmp_path, page=page, hash="library")["seen"]
    out = one(tmp_path, page=page, title=CUT, transcript="t")
    assert out["h1"] == [shown] and out["title"] == shown + " | Clinical CME"
    full = CUT[:-1] + "dget, and more"
    for doc in ({"title": full}, {"title": CUT, "summary": full + ". And then."}):
        out = one(tmp_path, page=page, transcript="t", **doc)
        want = "R" + full[1:] + ("." if "summary" in doc else "")
        assert (
            out["h1"] == [want]
            and out["title"].startswith("Recurrent")
            and "and more" in out["title"]
        )


def test_a_title_the_engine_cut_at_a_whole_word_loses_no_more(tmp_path):
    title = "Recurrent fever " + "and one more word " * 6 + "here…"
    page = {"sessions": [{"id": "S0001", "date": "2026-12-20", "title": title}]}
    assert title in folio.run(tmp_path, page=page).seen("s-list")


def test_only_a_session_opened_from_the_search_jumps(tmp_path):
    find = {"type": "q", "value": "feedback-c", "wait": 50}
    sessions = {"S0001": dict(SESSIONS["S0001"], transcript=LOG)}
    out = listed(tmp_path, [find, "s-row-S0001"], sessions=sessions)
    assert "FEEDBACK-C" in out["seen"]
    # from another view, with the search still written on home
    out = listed(tmp_path, [find, {"go": "#reviews"}, {"go": "#session-S0001"}], sessions=sessions)
    assert "FEEDBACK-C" not in out["seen"] and out.shown("s-found")
    # the way back finds it as it was left: that part closed
    shut = {"click": "#part-7 > summary"}
    out = listed(tmp_path, [find, "s-row-S0001", shut, "back", {"back": True}], sessions=sessions)
    assert "FEEDBACK-C" not in out["seen"]


def test_topics_are_named_and_never_coded(tmp_path):
    page = {
        "sessions": [
            {
                "id": "S0001",
                "date": "2026-12-20",
                "title": "One",
                "topics": ["RENAL-02", "OLD-01"],
                "tags": ["RENAL-02", "RENAL-02b", "slip"],
            }
        ],
        "topics": [{"id": "OLD-01", "mastery": 3}, {"id": "RENAL-02", "mastery": 3}],
    }
    names_ = {
        "areas": [{"id": "RENAL", "name": "N", "topics": [{"id": "RENAL-02", "label": "Sodium"}]}]
    }
    for view, known in (
        ("session-S0001", True),
        ("session-S0001", False),
        ("progress", True),
        ("progress", False),
    ):
        more = {"blueprint": names_} if known else {}
        seen = folio.run(
            tmp_path, page=page, hash=view, sessions={"S0001": {"id": "S0001"}}, **more
        )["seen"]
        assert "RENAL" not in seen and "OLD-01" not in seen, (view, known)
        assert ("Sodium" in seen) == known, (view, known)


def test_a_column_of_numbers_stands_to_the_right_and_a_wide_table_may_scroll(tmp_path):
    six = "| a | b | c | d | e | f |\n|" + "---|" * 6 + "\n| 1 | x | 2 | 3 | 4 | 5 |"
    out = one(
        tmp_path,
        transcript="| Element | Score |\n|---|---|\n| Rise ① | 0.5 |\n| Plan | – |\n\n" + six,
    )
    html = out.html("s-detail")
    assert (
        '<th class="num">Score</th>' in html
        and '<td class="num">0.5</td>' in html
        and "<th>Element</th>" in html
    )
    assert html.count('class="few"') == 1 and '<span class="circled">①</span>' in html


def test_a_record_without_the_logs_headings_is_shown_whole(tmp_path):
    out = one(tmp_path, transcript="## Free\n\nOLD-TEXT")
    assert "OLD-TEXT" in out["seen"] and names(out) == []
    out = one(tmp_path, transcript="LEADING\n\n" + LOG)
    assert names(out)[0] == "Before the questions" and "LEADING" in out.html("s-detail")


def test_session_text_is_shown_as_markdown_never_as_live_html(tmp_path):
    """Transcripts are written from the learner's answers and from web sources (security review
    2026-11-28)."""
    out = one(tmp_path, transcript=HOSTILE, url="javascript:alert(5)")
    shown = out.html("s-detail")
    assert "<strong>Feedback</strong>" in shown
    assert '<a href="https://www.escardio.org/x"' in shown and 'rel="noopener noreferrer"' in shown
    assert "<img" not in shown and "&lt;img" in shown
    assert "<script" not in shown and "&lt;script" in shown
    assert 'href="javascript' not in shown and shown.count("<a href") == 1
    assert "evil.example" not in shown and "tracker" in shown


def test_a_wide_table_scrolls_in_itself_and_no_text_brings_a_second_first_heading(tmp_path):
    out = one(tmp_path, transcript="# Round\n\n###### Deep\n\n| a | b |\n|---|---|\n| 1 | 2 |")
    html = out.html("s-detail")
    assert (
        '<h3 class="h1">Round</h3>' in html
        and '<h4 class="h6">Deep</h4>' in html
        and "<h1" not in html
        and out["h1"] == ["One"]
    )
    assert re.search(
        r'<div class="scroll" role="region" aria-label="Table" tabindex="0"><table class="few">',
        html,
    )


@pytest.mark.parametrize(
    "url, linked", [("javascript:alert(1)", False), ("https://docs.google.com/document/d/x", True)]
)
def test_a_sessions_document_link_opens_only_a_web_address(tmp_path, url, linked):
    shown = one(tmp_path, url=url).html("s-detail")
    assert ("open the document" in shown) == linked and "javascript" not in shown
    assert linked or "Only the summary of this session is stored." in shown


@pytest.mark.parametrize("how", ["down", "error"])
def test_a_session_that_could_not_be_read_is_asked_for_again(tmp_path, how):
    down = [{"files": how}, {"click": "s-row-S0002", "wait": 1000}]
    assert "could not be read" in listed(tmp_path, down).seen("s-detail")
    up = down + [{"files": "up"}]
    for again in ([{"press": "Try again"}], ["back", "s-row-S0002"]):
        assert "TEXT-S0002" in listed(tmp_path, up + again).seen("s-detail")


def test_a_damaged_a_missing_and_an_unknown_session_say_so(tmp_path):
    assert "damaged" in listed(tmp_path, ["s-row-S0001"], damaged="S0001").seen("s-detail")
    out = listed(tmp_path, ["s-row-S0001"], sessions={})
    assert "Only the summary" in out.seen("s-detail")
    assert "no session with this number" in listed(tmp_path, [], hash="session-S0009").seen(
        "s-detail"
    )


def test_the_session_opened_last_is_the_one_shown(tmp_path):
    steps = [
        {"slow": "S0001", "ms": 150},
        "s-row-S0001",
        "back",
        {"click": "s-row-S0002", "wait": 250},
    ]
    out = listed(tmp_path, steps)
    assert "TEXT-S0002" in out.seen("s-detail") and out["h1"] == ["Round S0002"]


BAD = "<img src=x onerror=alert(1)>"


@pytest.mark.parametrize("view", ["session-S0001", "progress", "", "library", "review-2026-12-01"])
def test_a_field_is_text_whatever_it_holds(tmp_path, view):
    page = {
        "sessions": [
            {
                "id": "S0001",
                "date": BAD,
                "title": BAD,
                "summary": BAD,
                "tags": [BAD],
                "topics": [BAD],
                "format": BAD,
                "drill": BAD,
            }
        ],
        "topics": [
            {
                "id": "AAA-01",
                "label": BAD,
                "last": BAD,
                "mastery": 2,
                "calibration": BAD,
                "subtopics": [{"id": "AAA-01a", "last": BAD, "mastery": 2}],
            }
        ],
        "positions": [{"topic": "AAA-01", "text": BAD, "set": BAD, "point": BAD}],
        "library": [
            {
                "session": "S0001",
                "date": BAD,
                "kind": "listening",
                "title": BAD,
                "show": BAD,
                "label": BAD,
                "link": "https://x.org/" + BAD,
            }
        ],
        "reviews": [{"date": "2026-12-01", "title": BAD, "headline": BAD}],
        "deck": {"recall": [{"topic": BAD, "reviews": BAD}], "as_of": BAD, "home": "page"},
    }
    out = folio.run(
        tmp_path, page=page, hash=view, sessions={"S0001": {"id": "S0001", "date": BAD}}
    )
    assert "<img" not in out["text"].split("</head>")[-1] and "&lt;img" in out["text"]


# ---- reviews

REVIEWS = [
    {"date": d, "title": "Review", "headline": "H-" + d} for d in ("2020-02-01", "2020-03-01")
]


def test_the_reviews_and_one_of_them(tmp_path):
    page = {"sessions": [], "reviews": REVIEWS, "next_review": "2027-01-30"}
    doc = {"2020-03-01": dict(REVIEWS[1], report="## What holds\n\nREPORT")}
    out = folio.run(tmp_path, page=page, reviews=doc, hash="reviews")
    assert out["h1"] == ["Your next progress review is on 30 January."]
    seen = out.seen("r-list")
    assert seen.index("H-2020-03-01") < seen.index("H-2020-02-01")
    go = ["r-row-2020-03-01"]
    out = folio.run(tmp_path, go, page=page, reviews=doc, hash="reviews")
    assert "REPORT" in out.seen("r-detail") and out["h1"] == ["Review"]
    out = folio.run(tmp_path, go + ["r-back"], page=page, reviews=doc, hash="reviews")
    assert out["focus"] == "r-row-2020-03-01"
    out = folio.run(tmp_path, ["r-row-2020-02-01"], page=page, hash="reviews")
    assert "H-2020-02-01" in out.seen("r-detail") and "Only the summary" in out["seen"]
    due = dict(page, next_review="2026-12-22")
    out = folio.run(tmp_path, page=due, hash="reviews")
    assert (
        out["h1"] == ["Your progress review can be done now."] and "Copy the request" in out["seen"]
    )


def test_the_review_opened_last_is_the_one_shown_and_a_failed_one_says_so(tmp_path):
    page = {"sessions": [], "reviews": REVIEWS}
    steps = [
        {"slow": "2020-03-01", "ms": 150},
        "r-row-2020-03-01",
        "r-back",
        {"click": "r-row-2020-02-01", "wait": 300},
    ]
    out = folio.run(tmp_path, steps, page=page, hash="reviews")
    assert "H-2020-02-01" in out.seen("r-detail") and "H-2020-03-01" not in out["seen"]
    steps = [{"files": "down"}, {"click": "r-row-2020-02-01", "wait": 1000}]
    out = folio.run(tmp_path, steps, page=page, hash="reviews")
    assert "This review could not be read." in out["seen"] and "Try again" in out["seen"]


# ---- the backup

EXPORT_FILES = {
    "data/sessions/S0001.json": {"id": "S0001", "transcript": "TRANSCRIPT-ONE"},
    "data/sessions/S0002.json": {"id": "S0002", "transcript": "TRANSCRIPT-TWO"},
}
YES = {"click": "dialog-yes", "wait": 2000}


def test_the_export_warns_of_what_it_gives_away_before_anything_is_read(tmp_path):
    kw = dict(extra=EXPORT_FILES, downloads=True)
    assert "export" in opened(tmp_path, "preferences", **kw)["seen"].lower()
    out = opened(tmp_path, "preferences", ["export"], **kw)
    assert "what your rounds will test again and when" in out.seen(
        "dialog"
    ) and "stay blind" in out.seen("dialog")
    assert out["saved"] == [] and "data/state.json" not in out["fetched"]
    out = opened(tmp_path, "preferences", ["export", "dialog-no"], **kw)
    assert out["saved"] == [] and "data/state.json" not in out["fetched"]
    assert not opened(tmp_path, "preferences").shown("export")  # a view that cannot save files


def test_the_export_is_a_full_backup_that_can_be_imported_again(tmp_path):
    out = opened(tmp_path, "preferences", ["export", YES], extra=EXPORT_FILES, downloads=True)
    assert "data/state.json" not in out["fetched_on_load"] and len(out["saved"]) == 1
    assert out["saved"][0]["filename"] == "clinical-cme-export-2026-12-22.json"
    backup = json.loads(out["saved"][0]["data"])
    assert backup["state"] == STATE and backup["reviews"] == []
    assert {s["transcript"] for s in backup["sessions"]} == {"TRANSCRIPT-ONE", "TRANSCRIPT-TWO"}
    assert out.seen("export-note") == "The backup is saved."
    export = tmp_path / "export.json"
    export.write_text(out["saved"][0]["data"], encoding="utf-8")
    proc = run_script(CME, ["import", str(export), "--out-dir", str(tmp_path / "back")])
    assert proc.returncode == 0, proc.stderr
    names_ = [f["as"] for f in json.loads(proc.stdout)["files"]]
    assert names_[-2:] == ["data/page.json", "data/state.json"]
    assert sorted(names_[:-2]) == sorted(EXPORT_FILES)


def backup(tmp_path, actions=(), page=LISTED, **spec):
    extra = {"data/state.json": {"schema": 4}}
    return folio.run(
        tmp_path,
        [*actions],
        page=page,
        sessions=SESSIONS,
        extra=extra,
        hash="preferences",
        downloads=True,
        **spec,
    )


def test_a_backup_that_lacks_a_session_is_not_saved(tmp_path):
    # the ledger is read, then the connection goes
    steps = [
        {"slow": "data/sessions/S0001", "ms": 60},
        "export",
        {"click": "dialog-yes", "wait": 30},
        {"files": "down", "wait": 3000},
    ]
    out = backup(tmp_path, steps)
    assert out["saved"] == [] and out.seen("export-note").startswith("No backup was saved")
    got = json.loads(backup(tmp_path, ["export", YES])["saved"][0]["data"])["sessions"]
    assert sorted(s["transcript"] for s in got) == ["TEXT-S0001", "TEXT-S0002"]


def test_a_damaged_session_and_a_missing_review_do_not_stop_the_backup(tmp_path):
    page = dict(LISTED, reviews=REVIEWS)
    out = backup(tmp_path, ["export", YES], page, damaged="S0001")
    got = json.loads(out["saved"][0]["data"])
    by = {s["id"]: s for s in got["sessions"]}
    assert by["S0002"]["transcript"] == "TEXT-S0002" and "transcript" not in by["S0001"]
    assert len(got["reviews"]) == 2
    assert "1 session or review file is damaged" in out.seen("export-note")
    out = backup(
        tmp_path,
        [
            {"slow": "data/reviews/", "ms": 80},
            "export",
            {"click": "dialog-yes", "wait": 60},
            {"files": "down", "wait": 3000},
        ],
        page,
    )
    assert out["saved"] == []


def test_a_search_and_a_backup_at_once_read_each_session_once(tmp_path):
    steps = [{"type": "q", "value": "text-s0001"}, {"go": "#preferences"}, "export", YES]
    extra = {"data/state.json": {}}
    out = folio.run(
        tmp_path,
        steps,
        page=LISTED,
        sessions=SESSIONS,
        extra=extra,
        downloads=True,
        slow={"data/sessions": 50},
    )
    assert len(json.loads(out["saved"][0]["data"])["sessions"]) == 2
    assert out["fetched"].count("data/sessions/S0001.json") == 1


# ---- a store from before the page file


def test_a_store_with_only_the_old_index_lists_its_sessions_and_reviews(tmp_path):
    index = {
        "sessions": [
            {"id": "S0001", "date": "2020-03-04", "title": "PAST-SESSION-TITLE", "score": 3.5}
        ],
        "reviews": [{"date": "2020-02-01", "title": "OLD-REVIEW"}],
    }
    extra = {"data/index.json": index}
    out = opened(tmp_path, page=False, extra=extra)
    assert out["fetched"] == ["data/page.json", "data/index.json"]  # never the ledger
    assert "PAST-SESSION-TITLE" in out["seen"] and "This page has been updated" in out["seen"]
    assert "OLD-REVIEW" in opened(tmp_path, "reviews", page=False, extra=extra)["seen"]
    for view in ("progress", "library", "preferences"):
        out = opened(tmp_path, view, page=False, extra=extra)
        assert len(out["h1"]) == 1 and not any(s in out["text"] for s in SECRETS)
