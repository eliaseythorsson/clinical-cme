# SPDX-License-Identifier: MIT
# ruff: noqa: E501  (lines of the scripts, as they stand)
"""Folio's shell (issue #791): the page's files and what they may ask for, addresses and the way back, the
home view in every state, a failure told as a failure, the CME day, the runtime's limits, and the notice
line. Every test uses the page as the learner does (tests/folio.py)."""

import json
import os
import re
import subprocess

import pytest

import folio
from conftest import SKILL
from test_deck_edges import contrast
from test_plugin_layout import REVIEW_LIMIT

DAY = "2026-12-22"
URL = "https://claude.ai/artifact/00000000-0000-4000-8000-000000000001"
VIEWS = {
    "cards": "Cards",
    "progress": "Progress",
    "blueprint": "Blueprint",
    "library": "Library",
    "reviews": "Reviews",
    "preferences": "Settings",
}


def session(n, day="2026-12-20", **more):
    return dict({"id": "S%04d" % n, "date": day, "title": "Round %d" % n, "score": 3.2}, **more)


def page(**more):
    return dict(
        {
            "sessions": [session(1), session(2, "2026-12-21")],
            "reviews": [{"date": "2026-12-01", "title": "First review"}],
            "totals": {"sessions": 4, "mean_score": 3.5},
            "next_review": "2027-01-30",
            "deck": {"home": "page", "url": URL, "cards_due": 7, "as_of": DAY},
        },
        **more,
    )


def summary(**more):
    return dict(
        {"due_from": DAY, "due_cum": [24, 30, 41], "new": 9, "new_left": 0, "new_per_day": 5},
        **dict({"queue_ahead": {"from": DAY, "n": [24, 35, 46]}}, **more),
    )


def h1(out):
    assert len(out["h1"]) == 1, out["h1"]  # one a view
    return out["h1"][0]


# ---- the files


def files():
    out = []
    for root, _, names in os.walk(folio.FOLDER):
        out += [os.path.join(root, n) for n in names]
    return out


def test_no_file_is_held_for_review_and_every_script_names_its_licence():
    found = files()
    assert len(found) > 20
    for path in found:
        assert os.path.getsize(path) < REVIEW_LIMIT, path
        if path.endswith((".js", ".css", ".html")):
            with open(path, encoding="utf-8") as fh:
                assert "SPDX-License-Identifier: MIT" in fh.read(600), path


def test_the_page_loads_its_own_files_only_and_each_is_there():
    html = folio.text("index.html")
    asked = re.findall(r'<(?:script|link|img)[^>]*\b(?:src|href)="([^"]+)"', html)
    # (a small drawing written into the styles is asked of nobody)
    asked += re.findall(r'url\((?!"data:image/svg)([^)]+)\)', folio.text("folio.css"))
    assert len(asked) > 20
    for rel in asked:
        assert not re.match(r"[a-z]+:|//", rel), rel
        if not rel.startswith("icon"):  # drawn elsewhere, added when Folio is put together
            assert os.path.isfile(os.path.join(folio.FOLDER, *rel.split("/"))), rel
    here = sorted(n for n in os.listdir(os.path.join(folio.FOLDER, "js")))
    assert sorted(x[3:] for x in asked if x.startswith("js/")) == here
    assert asked.index("js/base.js") < asked.index("js/home.js")
    # home needs these alone: they come first, in this order, and the rest makes way for them
    tags = re.findall(
        r'<script defer( fetchpriority="low")? src="js/(\w[\w-]*)\.js"></script>', html
    )
    assert [n for low, n in tags if not low] == ["base", "home", "sessions", "boot"]
    assert [n for _, n in tags][:4] == ["base", "home", "sessions", "boot"]
    assert len(tags) == len(here) == html.count("<script defer") == html.count("<script") - 1
    assert "font-display:swap" in folio.text("folio.css") and html.count('rel="preload"') == 2


def test_the_fonts_come_with_their_licences():
    names = os.listdir(os.path.join(folio.FOLDER, "fonts"))
    assert sum(n.endswith(".woff2") for n in names) == 3
    for n in names:
        if n.endswith(".txt"):
            assert "SIL OPEN FONT LICENSE" in folio.text("fonts", n)
    assert {"OFL-newsreader.txt", "OFL-public-sans.txt"} <= set(names)


@pytest.mark.skipif(
    not os.path.exists(os.path.join(SKILL, "templates", "deck.html")), reason="the old deck is gone"
)
def test_the_decks_scripts_were_moved_unchanged_but_for_what_is_named_here():
    """The security review's two findings (a topic of any name, an address that looks like another place)
    are fixed in Folio alone. Taken back, line by line, the scripts are the old deck's."""
    named = {
        "deck-core": [
            ("  // an address with a user name or a backslash before its path can look like another place: \"\" then, and it stays text\n", ""),
            ("  const honest = (url) => /^https?:[\\/\\\\]*[^\\/?#]*[@\\\\]/i.test(url) ? \"\" : url;\n", ""),
            ("const link = honest(trimLink((String(c.source || \"\").match(/https:\\/\\/[^\\s<>\"']+/i) || [\"\"])[0]));", "const link = trimLink((String(c.source || \"\").match(/https:\\/\\/[^\\s<>\"']+/i) || [\"\"])[0]);"),
            ("recall = Object.create(null);      // a topic may have any name", "recall = {};"),
            (".test(fig.link) && honest(fig.link)", ".test(fig.link)"),
            ("      if (!honest(url)) return esc(part);\n", ""),
            ("esc, honest, clozeHTML", "esc, clozeHTML"),
        ],
        "deck-comforts": [
            ("      if (c.signed === false) back += \" — No physician has signed this fact.\";      // #840: as the source line says\n", ""),
            ("      else if (c.signed && c.signed.on) back += ` — Signed by a physician, ${text(c.signed.on)}.`;\n", ""),
        ],
        "deck-signing": [
            (" && DeckCore.honest(String(u)) ?", " ?"),
            # #800: the kind of document a claim comes from
            (',\n                ...(typeof c.type === "string" ? {type: flat(c.type)} : {})});   // the kind of document (#800); older cards have none\n', '});\n'),
            # #841: a claim can be rejected too, on a signing page of one's own
            ('  // an entry that holds a claim back: marked wrong, or rejected (on a signing page of one\'s own, #841)\n  const objects = (s) => !!s && (s.action === "dispute" || s.action === "withdraw");\n', ''),
            ('                          sign: action !== "dispute" && action !== "withdraw", at, seen: {statement: claim.statement, locator: claim.locator, url: claim.url, standing: claim.standing},\n', '                          sign: action !== "dispute", at, seen: {statement: claim.statement, locator: claim.locator, url: claim.url, standing: claim.standing},\n'),
            ('    if (!s || !(s.action === "edit" || objects(s))) return [];\n', '    if (!s || !["edit", "dispute"].includes(s.action)) return [];\n'),
            ('      const here = c.fact === s.fact && (objects(s) || !s.card_session || s.card_session === c.session);\n', '      const here = c.fact === s.fact && (s.action === "dispute" || !s.card_session || s.card_session === c.session);\n'),
            ('      if (objects(s)) {\n', '      if (s.action === "dispute") {\n'),
            ('        if (here) put(c, {suspended: "flagged", flag: c.flag || {on: today}, suggestion: c.suggestion || {text: (flat(s.note) || "Its claim was rejected").slice(0, DeckCore.SUGGEST_MAX), on: today}});\n', '        if (here) put(c, {suspended: "flagged", flag: c.flag || {on: today}, suggestion: c.suggestion || {text: flat(s.note).slice(0, DeckCore.SUGGEST_MAX), on: today}});\n'),
            ('    return !last ? [] : objects(last) ? [last] : m.filter(s => s.action === "edit");\n', '    return !last ? [] : last.action === "dispute" ? [last] : m.filter(s => s.action === "edit");\n'),
            ('        if (objects(s)) return s;\n', '        if (s.action === "dispute") return s;\n'),
            ('    return (card.rests_on || []).every(c => !c.id || !against(sigs, c.id, state).some(objects));\n', '    return (card.rests_on || []).every(c => !c.id || !against(sigs, c.id, state).some(s => s.action === "dispute"));\n'),
            ('  const allSigned = (card, sigs, state) => !!(card && card.rests_on) && card.rests_on.every(c => { const s = c.id && latest(sigs, c.id); return !!s && !objects(s) && !refusal(s, state); });\n', '  const allSigned = (card, sigs, state) => !!(card && card.rests_on) && card.rests_on.every(c => { const s = c.id && latest(sigs, c.id); return !!s && s.action !== "dispute" && !refusal(s, state); });\n'),
            ('  const ACT = {sign: "Signed", edit: "Edited and signed", dispute: "Marked wrong", withdraw: "Rejected"};\n', '  const ACT = {sign: "Signed", edit: "Edited and signed", dispute: "Marked wrong"};\n'),
            ('    if (objects(s) && at !== "new") return `${by}. ${at === "merged" ? "It is in the claims bank" : "It has been read"}: change it on your signing page.`;\n', '    if (s.action === "dispute" && at !== "new") return `${by}. ${at === "merged" ? "It is in the claims bank" : "It has been read"}: change it on your signing page.`;\n'),
            ('    return `${by}. ${state && state.own ? "It goes into your claims bank with the rounds you prepare next" : "It goes to the claims bank at the next weekly merge"}.`;\n', '    return `${by}. It goes to the claims bank at the next weekly merge.`;\n'),
            ('      const acts = !c.id ? "" : undo ? btn("undo", "Undo") : objects(s) && !refusal(s, state) ? "" : (doubted(c) ? "" : btn("sign", "Sign") + btn("edit", "Edit and sign")) + btn("dispute", "Wrong") + (state && state.own ? btn("withdraw", "Reject") : "");\n', '      const acts = !c.id ? "" : undo ? btn("undo", "Undo") : s && s.action === "dispute" && !refusal(s, state) ? "" : (doubted(c) ? "" : btn("sign", "Sign") + btn("edit", "Edit and sign")) + btn("dispute", "Wrong");\n'),
            ('  return {ASIDE, objects, edited, textProblems, urlProblems, claimsOf, claimOn, readEdit, cardProblems, bare, carry, entry, mine, latest, refusal, stateOf, apply, unapply, knew, outdated, enforce, moved, brought, doubted, setAside, mayReturn, allSigned, sayState, claimsHTML, ACT, when, NOTE_MAX};\n', '  return {ASIDE, textProblems, urlProblems, claimsOf, claimOn, readEdit, cardProblems, bare, carry, entry, mine, latest, refusal, stateOf, apply, unapply, knew, outdated, enforce, moved, brought, doubted, setAside, mayReturn, allSigned, sayState, claimsHTML, ACT, when, NOTE_MAX};\n'),
        ],
    }  # fmt: skip
    with open(os.path.join(SKILL, "templates", "deck.html"), encoding="utf-8") as fh:
        deck = fh.read()
    for name in ("fsrs", "deck-core", "deck-comforts", "deck-figures", "deck-signing"):
        body = re.search(r'<script id="%s">\n(.*?)</script>' % name, deck, flags=re.S).group(1)
        now = folio.text("js", name + ".js")
        for new, old in named.get(name, []):
            assert now.count(new) == 1, new
            now = now.replace(new, old)
        assert now.endswith(body), name


def test_a_base_style_put_round_the_page_moves_nothing():
    """The host puts one round a page that takes an older single-file page's place: its padding for a phone's
    edges would come twice."""
    root = re.search(r"^:root\{(.*?)^\}", folio.text("folio.css"), flags=re.S | re.M).group(1)
    assert (
        "padding:0;" in root and "scroll-padding-top:0;" in root and "color-scheme:light;" in root
    )


IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148"
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko)"


@pytest.mark.parametrize(
    "device, copies",
    [
        ({"userAgent": IPHONE}, True),
        ({"userAgent": MAC, "touch": 5}, True),
        ({"userAgent": MAC}, False),
        ({}, False),
    ],
)
def test_on_an_iphone_the_request_is_copied_for_a_new_chat(tmp_path, device, copies):
    """The Claude app there opens a chat's link in Safari: the button copies, the link stays beside it."""
    first = {"press": "Start in a chat"} if copies else {"press": "Copy the request"}
    out = folio.run(tmp_path, actions=[first, {"wait": 2100}, {"stop": True}], **device)
    text = out.seen("home-root")
    assert ("Open in the browser" in text) == copies == ("Copy the request" not in text)
    assert "https://claude.ai/new?q=" in out.html("home-root")
    assert ("Copied. Paste it into a new chat." in text) == copies  # still there after two seconds
    assert out["copied"]


def test_the_head_says_what_the_page_is_without_a_word_about_the_learner():
    html = folio.text("index.html")
    said = re.search(r'<meta name="claude:search" content="([^"]+)">', html).group(1)
    assert 2 <= len(re.findall(r"\.(?:\s|$)", said)) <= 4 and len(said) < 600
    assert '<meta name="cme-page-version" content="6.5.0">' in html
    assert "viewport-fit=cover" in html and 'rel="apple-touch-icon" href="icon-180.png"' in html
    assert len(re.findall('name="theme-color"', html)) == 2


# ---- views and addresses


def test_each_view_opens_from_the_header_is_marked_and_named(tmp_path):
    for hash_, name in VIEWS.items():
        out = folio.run(tmp_path, page=page(), actions=[{"press": name}])
        assert out["hash"] == "#" + hash_ and out["title"] == name + " | Clinical CME"
        assert out["focus_text"] == h1(out)  # the heading has the focus
        on = re.findall(r'data-nav="(\w+)"[^>]*aria-current="page"', out["text"])
        assert set(on) == {hash_}


def test_the_page_opens_at_the_view_its_address_names_and_takes_no_focus(tmp_path):
    out = folio.run(tmp_path, page=page(), hash="#cards")
    assert h1(out) and out["focus"] == "" and out["title"].startswith("Cards")


@pytest.mark.parametrize(
    "hash_", ["#nothing", "#settings", "#session", "#cards/2", "#Cards", "#a=b", "#session-"]
)
def test_an_address_nobody_knows_shows_home(tmp_path, hash_):
    out = folio.run(tmp_path, page=page(), hash=hash_)
    assert "rounds since your last review" in h1(out) and out["title"] == "Clinical CME"


def test_back_returns_to_the_same_place_in_the_list(tmp_path):
    for back in ({"back": True}, {"press": "All sessions"}):
        out = folio.run(tmp_path, page=page(), actions=[{"scroll": 640}, "s-row-S0001", back])
        assert (out["hash"], out["scroll"], out["focus"]) == ("", 640, "s-row-S0001"), back
    new = folio.run(tmp_path, page=page(), actions=[{"scroll": 640}, "s-row-S0001"])
    assert new["scroll"] == 0 and h1(new) == "Round 1"
    # a link of the page's own goes to the top of what it opens
    there = [{"scroll": 640}, "s-row-S0001", {"press": "Sessions"}]
    assert folio.run(tmp_path, page=page(), actions=there)["scroll"] == 0


def test_a_detail_marks_the_view_it_belongs_to(tmp_path):
    out = folio.run(tmp_path, page=page(), hash="#session-S0001")
    assert set(re.findall(r'data-nav="(\w+)"[^>]*aria-current', out["text"])) == {"home"}


def test_the_menu_takes_the_screen_on_a_phone_and_gives_it_back(tmp_path):
    phone = dict(page=page(), width=390)
    shut = folio.run(tmp_path, **phone)
    assert not shut.shown("views") and not shut.shown("menu")
    out = folio.run(tmp_path, actions=["menu-button"], **phone)
    assert out.shown("menu") and not out.shown("v-home") and h1(out) == "Menu"
    assert out.seen("menu-button") == "Close"
    assert out["ids"]["menu-button"]["attrs"]["aria-expanded"] == "true"
    for name in ("Sessions", *VIEWS.values()):
        assert name in out.seen("menu")
    out = folio.run(tmp_path, actions=["menu-button", {"press": "Library"}], **phone)
    assert out["title"].startswith("Library |") and out["focus_text"] == h1(out)
    assert not out.shown("menu")
    out = folio.run(tmp_path, actions=["menu-button", {"key": "Escape"}], **phone)
    assert out.shown("v-home") and out["focus"] == "menu-button"
    # the view it is on: back to it
    out = folio.run(tmp_path, actions=["menu-button", {"press": "Sessions"}], **phone)
    assert out.shown("v-home") and out["hash"] == ""
    # turned to a wide screen with the menu open: the page is not left empty
    out = folio.run(tmp_path, actions=["menu-button", {"width": 1280}], **phone)
    assert out.shown("v-home") and out.shown("views")


def test_the_link_to_a_signing_page_is_there_for_its_owner_alone(tmp_path):
    out = folio.run(tmp_path, page=page(maintainer={"signing": URL, "inbox": URL}))
    assert "Signing" in out.seen("corner") and "Inbox" not in out["text"]  # an old page file
    assert URL in out.html("corner") and URL in out.html("menu-corner")
    for m in (None, {}, {"signing": "javascript:alert(1)"}):
        out = folio.run(tmp_path, page=page(maintainer=m))
        assert "Signing" not in out["text"] and "Inbox" not in out["text"], m


# ---- home: the sentence


def home(tmp_path, sum_=None, **more):
    db = None if sum_ is None else {"deck/summary": sum_}
    return folio.run(tmp_path, page=page(**more), db=db)


def test_home_says_how_many_cards_wait_by_the_decks_own_count(tmp_path):
    out = home(tmp_path, summary())
    assert h1(out) == "Twenty-four cards are due today. Four rounds since your last review."
    assert "Mean score 3.5 of 5. Next progress review 30 January." in out.seen("home-root")
    assert '<a class="go" href="#cards">Review cards</a>' in out.html("home-actions")
    # for the count and the small chain, once each, and nothing else is asked of the database
    assert sorted(out["reads"]) == ["deck/days", "deck/summary"]


@pytest.mark.parametrize(
    "cards, said",
    [
        ({"queue": {"day": DAY, "n": 19}}, "Nineteen cards are"),
        ({"queue": {"day": "2026-12-21", "n": 19}}, "Twenty-four cards are"),  # yesterday's: not it
        ({"queue_ahead": {"from": "2026-12-21", "n": [30, 73, 80]}}, "Seventy-three cards are"),
        ({"queue_ahead": {"from": DAY, "n": [1]}}, "One card is"),
        ({"queue_ahead": {"from": DAY, "n": [0, 4]}}, "No cards are"),
        ({"queue_ahead": {"from": DAY, "n": [140]}}, "140 cards are"),
        ({"queue_ahead": None, "due_cum": [0], "new": 0}, "No cards are"),
    ],
)
def test_the_count_is_that_of_today(tmp_path, cards, said):
    out = home(tmp_path, summary(**cards))
    assert h1(out).startswith(said + " due today.")
    assert ("Review cards" in out.seen("home-actions")) == (not said.startswith("No"))


@pytest.mark.parametrize(
    "cards",
    [
        {"queue_ahead": None},  # an older summary: what it counts is too much
        {"queue_ahead": {"from": "2026-12-01", "n": [3] * 14}},  # past its last day
        {"queue_ahead": {"from": "2026-12-23", "n": [3]}},
        {"queue_ahead": {"from": "x", "n": "y"}},
    ],
)
def test_without_a_sure_number_none_is_said(tmp_path, cards):
    out = home(tmp_path, summary(**cards))
    assert h1(out).startswith("You have cards to review. Four rounds")
    assert "Review cards" in out.seen("home-actions")


def test_no_number_is_shown_before_it_is_the_right_one(tmp_path):
    """What the page's file says of the cards may be yesterday's or another device's: while the database is
    asked home shows what this browser read last, else no number; then the deck's own."""
    db = {"deck/summary": summary(queue_ahead={"from": DAY, "n": [73]})}
    kept = json.dumps({"queue_ahead": {"from": DAY, "n": [71]}})
    out = folio.run(tmp_path, page=page(), db=db, storage={"cme-count": kept}, dbLate="never")
    assert h1(out).startswith("Seventy-one cards are")
    out = folio.run(tmp_path, page=page(), db=db)
    assert h1(out).startswith("Seventy-three cards are")
    assert json.loads(out["storage"]["cme-count"])["queue_ahead"]["n"] == [73]


@pytest.mark.parametrize(
    "more, said",
    [
        ({"deck": None}, "Four rounds since your last review."),
        ({"deck": {"cards_due": None, "home": "page"}}, "Four rounds since your last review."),
        (
            {"totals": {"sessions": 1}},
            "Seven cards are due today. One round since your last review.",
        ),
        (
            {"totals": {"sessions": 0}},
            "Seven cards are due today. No rounds since your last review.",
        ),
        ({"totals": {}}, "Seven cards are due today."),
        ({"reviews": []}, "Seven cards are due today. Four rounds so far."),
        ({"deck": None, "totals": {}}, "Your sessions."),
        (
            {"deck": {"home": "own", "cards_due": 7, "as_of": "2026-12-19"}},
            "About seven cards are due today. Four rounds since your last review.",
        ),
        (
            {"deck": {"home": "own", "cards_due": 0, "as_of": "2026-12-19"}},
            "Four rounds since your last review.",  # none then says nothing of today
        ),
    ],
)
def test_home_says_only_what_is_known(tmp_path, more, said):
    out = home(tmp_path, **more)
    assert h1(out) == said
    assert ("Review cards" in out.seen()) == bool(page(**more)["deck"])
    for word in ("undefined", "null", "NaN"):
        assert word not in out.seen("home-root")


def test_home_keeps_the_last_saves_count_when_the_database_does_not_answer(tmp_path):
    for broken in (
        {"dbLate": "never"},
        {"actions": [{"late": True}], "dbLate": "never"},
        {"early": [{"db": "down"}]},
        {"early": [{"cached": {"deck/summary": summary()}}], "online": False},  # an old copy
    ):
        out = folio.run(tmp_path, page=page(), db={"deck/summary": summary()}, **broken)
        assert h1(out).startswith("Seven cards are due today."), broken


def test_the_time_for_the_review_has_come(tmp_path):
    out = home(tmp_path, next_review=DAY)
    assert "Your progress review can be done now." in out.seen("home-root")
    assert "progress%20review" in out.html("home-review")
    assert "home-review" in out["ids"] and home(tmp_path).html("home-review") == ""


# ---- the first day


def test_before_setup_the_page_says_how_it_starts(tmp_path):
    out = folio.run(tmp_path, actions=[{"press": "Copy the request"}, {"stop": True}])
    assert h1(out) == "Welcome. It starts with a short talk in Claude."
    assert 'href="https://claude.ai/new?q=Set%20up%20clinical%20CME"' in out.html("home-root")
    assert out["copied"] == ["Set up clinical CME"] and "Copied" in out.seen("home-root")
    later = folio.run(tmp_path, actions=[{"press": "Copy the request"}, {"wait": 2100}])
    assert "Copy the request" in later.seen("home-root")
    for hash_ in VIEWS:  # every section can be looked at
        assert h1(folio.run(tmp_path, hash="#" + hash_))


def test_set_up_and_no_round_yet(tmp_path):
    round_ = {"mix": {"mcqs": 0, "focused": 3, "case": True}, "minutes": 55}
    out = folio.run(tmp_path, page=page(sessions=[], round=round_))
    assert h1(out) == "You are set up. Your first round is waiting."
    assert "Three focused questions and a case, about 55 minutes." in out.seen()
    assert "Play it in a chat" in out.seen() and '<a class="link" href="#blueprint">' in out["text"]
    other = dict(round_, other={"mcqs": 1, "focused": 2, "case": False}, next="other", minutes=None)
    out = folio.run(tmp_path, page=page(sessions=[], round=other))
    assert "One multiple-choice question and two focused questions." in out.seen()


def test_a_refused_copy_shows_the_request_selected(tmp_path):
    for clipboard in (False, "refuse"):
        out = folio.run(tmp_path, clipboard=clipboard, actions=[{"press": "Copy the request"}])
        assert out["selected"] == "Set up clinical CME" and "Copied" not in out.seen("home-root")


def test_a_store_from_before_the_page_file_keeps_its_sessions(tmp_path):
    old = {"data/index.json": {"sessions": [session(1)]}}
    out = folio.run(tmp_path, extra=old)
    assert "Round 1" in out.seen("home-root") and "has been updated" in out.seen("notice")


# ---- waiting and failing


@pytest.mark.parametrize(
    "broken",
    [{"down": "down"}, {"down": "error"}, {"damaged": "page.json"}, {"slow": {"page": 40000}}],
)
@pytest.mark.parametrize("hash_", ["", "#cards"])
def test_a_page_that_cannot_be_read_is_never_a_welcome(tmp_path, broken, hash_):
    acts = [{"wait": 61000 if "slow" in broken else 900}, {"stop": True}]
    out = folio.run(tmp_path, page=page(), hash=hash_, actions=acts, **broken)
    assert h1(out) == "Your page could not be read." and "Welcome" not in out["text"]
    assert "Try again" in out.seen()


def test_trying_again_opens_the_view(tmp_path):
    acts = [{"wait": 900}, {"files": "up"}, {"press": "Try again"}]
    out = folio.run(tmp_path, page=page(), down="down", hash="#library", actions=acts)
    assert out["title"].startswith("Library |") and out["fetched"] == ["data/page.json"] * 3


def test_a_failed_connection_is_tried_once_more_by_itself(tmp_path):
    acts = [{"wait": 100}, {"files": "up"}, {"wait": 900}]
    out = folio.run(tmp_path, page=page(), down="down", actions=acts)
    assert h1(out).startswith("Seven cards")


def test_a_long_wait_is_calm_then_says_so_and_what_comes_late_is_shown(tmp_path):
    def after(ms):
        acts = [{"wait": ms}, {"stop": True}]
        return folio.run(tmp_path, page=page(), slow={"page.json": 12000}, actions=acts)

    assert after(300).seen("main") == ""  # no flicker for a short one
    assert after(500).seen("main") == "Opening your page"
    late = after(10100)
    assert h1(late) == "This is taking longer than it should." and "Try again" in late.seen()
    assert h1(after(12100)).startswith("Seven cards")


def test_home_waits_for_no_other_views_script(tmp_path):
    out = folio.run(tmp_path, page=page(), rest=5000, during=[{"stop": True}], db={})
    assert out["errors"] == []
    # `during` ends what is run at the end, not the scripts: home was there before them
    seen = folio.run(tmp_path, page=page(), rest=5000, during=["s-row-S0001"], db={})
    assert seen["hash"] == "#session-S0001" and seen["h1"] == ["Round 1"]
    assert "Round 1" in out.seen("s-list")


def test_another_view_opens_when_its_script_has_come(tmp_path):
    late = dict(page=page(), rest=5000, during=[{"press": "Progress"}], db={})
    out = folio.run(tmp_path, **late)
    assert out["hash"] == "#progress" and out["h1"] == h1_of(tmp_path, "progress")
    out = folio.run(tmp_path, page=page(), rest=5000, hash="#library", db={})
    assert out["h1"] == h1_of(tmp_path, "library")
    gone = dict(late, during=[{"press": "Progress"}, {"press": "Sessions"}])
    assert h1(folio.run(tmp_path, **gone)).startswith("Seven cards")


def h1_of(tmp_path, view):
    return folio.run(tmp_path, page=page(), hash="#" + view, db={})["h1"]


def test_a_view_whose_script_could_not_be_had_says_so_and_a_new_try_reads_it(tmp_path):
    spec = dict(page=page(), hash="#progress", without="js/progress.js", db={}, errors=True)
    out = folio.run(tmp_path, **spec)
    assert h1(out) == "This view did not open." and "Try again" in out.seen()
    out = folio.run(tmp_path, actions=[{"press": "Try again"}], **spec)
    assert out["h1"] == h1_of(tmp_path, "progress")
    assert h1(folio.run(tmp_path, **dict(spec, hash=""))).startswith("Seven cards")


def test_the_page_file_is_asked_for_before_the_scripts_and_once(tmp_path):
    assert folio.run(tmp_path, page=page())["fetched"] == ["data/page.json"]


# ---- the CME day


@pytest.mark.parametrize(
    "today, time, tz, day",
    [
        ("2026-12-22", "03:59", "Europe/London", "2026-12-21"),
        ("2026-12-22", "04:00", "Europe/London", "2026-12-22"),
        ("2027-01-01", "01:00", "Atlantic/Reykjavik", "2026-12-31"),
        ("2026-12-22", "23:59", "America/Los_Angeles", "2026-12-22"),  # already the 23rd in UTC
        ("2026-12-22", "05:00", "Pacific/Auckland", "2026-12-22"),  # still the 21st in UTC
        ("2026-03-29", "04:30", "Europe/London", "2026-03-29"),  # the night of 23 hours: 3.5 h old
        ("2026-03-29", "03:30", "Europe/London", "2026-03-28"),
        ("2026-10-25", "03:30", "Europe/London", "2026-10-24"),  # and of 25: 4.5 h old
        ("2026-10-25", "04:00", "Europe/London", "2026-10-25"),
    ],
)
def test_the_day_ends_at_four_by_the_devices_clock(tmp_path, today, time, tz, day):
    sum_ = summary(queue={"day": day, "n": 13})
    out = folio.run(tmp_path, page=page(), db={"deck/summary": sum_}, today=today, time=time, tz=tz)
    assert h1(out).startswith("Thirteen cards")


def test_a_page_left_open_overnight_counts_the_new_day(tmp_path):
    db = {"deck/summary": summary()}
    night = [{"wait": 16 * 3600000 + 1000}]  # until 04:00:01
    out = folio.run(tmp_path, page=page(), db=db, actions=night)
    assert h1(out).startswith("Thirty-five cards")
    asleep = [{"visibility": "hidden"}, {"clock": 17 * 3600000}, {"visibility": "visible"}]
    assert h1(folio.run(tmp_path, page=page(), db=db, actions=asleep)).startswith("Thirty-five")


# ---- Folio's own functions, on the page


def ask(tmp_path, code, **spec):
    """The value of an expression on the open page, kept as an attribute of the page (await allowed)."""
    boot = folio.text("js", "boot.js")
    probe = boot + (
        ";(async()=>{let v;try{v=await(%s)}catch(e){v='threw '+(e.message||e)}"
        "Folio.$('say').setAttribute('data-v',JSON.stringify(v===undefined?null:v))})()" % code
    )
    spec.setdefault("page", page())
    fill = dict(folio.filled(), **{"js/boot.js": [[boot, probe]]})
    out = folio.run(tmp_path, replace=fill, **spec)
    return json.loads(out["ids"]["say"]["attrs"]["data-v"])


def test_days_and_numbers_in_words(tmp_path):
    got = ask(
        tmp_path,
        """[Folio.fmtDate("2026-12-05"), Folio.shortDate("2026-12-05"), Folio.shortDate("2025-12-05"),
        Folio.longDate("2026-12-21"), Folio.longDate("2025-01-02"), Folio.fmtDate(null), Folio.fmtDate("soon"),
        Folio.addDays("2026-12-31", 1), Folio.addDays("2026-03-28", 2), Folio.daysBetween("2026-10-24", "2026-10-26"),
        Folio.words(21), Folio.words(100), Folio.words(0), Folio.count(1, "card"), Folio.list(["a", "b", "c"]),
        Folio.fmtScore(3), Folio.fmtScore(null)]""",
    )
    assert got == [
        *("5 Dec 2026", "5 Dec", "5 Dec 2025", "21 December", "2 January 2025", "–", "soon"),
        *("2027-01-01", "2026-03-30", 2, "twenty-one", "100", "no", "one card", "a, b and c"),
        *("3.0", "–"),
    ]


def test_markdown_is_never_live_html(tmp_path):
    text = (
        "# T\\n<img src=x onerror=alert(1)> [a](javascript:alert(1)) [b](https://b.example) "
        "![alt](https://x.example/p.png)\\n\\n|a|b|\\n|-|-|\\n|1|<b>2</b>|"
    )
    here = (
        'new Promise(r => document.addEventListener("DOMContentLoaded", () => r(Folio.md("%s"))))'
    )
    got = ask(tmp_path, here % text)
    assert "<img" not in got and "javascript:" not in got and "<b>" not in got and "alt" in got
    assert '<h2 class="h1">T</h2>' in got
    assert '<a href="https://b.example" target="_blank" rel="noopener noreferrer">b</a>' in got
    assert (
        '<div class="scroll" role="region" aria-label="Table" tabindex="0"><table class="few">'
        in got
    )


def test_a_change_is_made_on_what_the_database_holds_and_never_on_a_copy(tmp_path):
    add = 'Folio.db.change("cme/prefs", (d) => Object.assign({}, d, {mine: 1}))'
    db = {"cme/prefs": {"theirs": 1}}
    old = {"early": [{"cached": {"cme/prefs": {"old": 1}}}]}
    assert ask(tmp_path, add, db=db) == {"theirs": 1, "mine": 1}
    assert ask(tmp_path, add, db=db, online=False, **old) == "threw offline"
    # online, and answered from the copy a second time: then this view answers so
    assert ask(tmp_path, add, db=db, **old) == {"old": 1, "mine": 1}
    assert ask(tmp_path, add) == "threw no database"
    nothing = 'Folio.db.change("cme/prefs", () => undefined)'
    out = folio.run(
        tmp_path,
        page=page(deck=None),
        db=db,
        replace={"js/boot.js": [["F.router.start();", "F.router.start(); F." + nothing[6:]]]},
    )
    assert out["writes"] == [] and out["reads"] == ["cme/prefs"]


def test_a_copy_is_asked_once_more_and_the_databases_own_answer_wins(tmp_path):
    add = 'Folio.db.change("cme/prefs", (d) => Object.assign({}, d, {mine: 1}))'
    acts = [{"wait": 1000}, {"cached": None}, {"wait": 1000}]
    early = [{"cached": {"cme/prefs": {"old": 1}}}]
    db = {"cme/prefs": {"theirs": 1}}
    assert ask(tmp_path, add, db=db, early=early, actions=acts) == {"theirs": 1, "mine": 1}


def test_a_runtime_that_first_has_no_database_is_asked_again(tmp_path):
    use = """(async () => { const real = claude.use; let n = 0;
      claude.use = (name) => n++ ? real(name) : Promise.resolve(null);
      return [!!(await Folio.db.ready()), !!(await Folio.db.ready())]; })()"""
    assert ask(tmp_path, use, page=page(deck=None), db={}) == [False, True]


def test_two_changes_at_once_both_stay_and_a_failed_one_holds_up_nothing(tmp_path):
    two = """(async () => { const add = (k) => Folio.db.change("cme/x", (d) => Object.assign({}, d, {[k]: 1}));
      await Promise.allSettled([add("a"), add("b"), add("c")]); return Folio.db.get("cme/x"); })()"""
    assert ask(tmp_path, two, db={}, latency=30) == {"a": 1, "b": 1, "c": 1}
    assert ask(tmp_path, two, db={}, fail={"cme/x": 1}) == {"b": 1, "c": 1}


def test_no_call_is_waited_for_longer_than_ten_seconds(tmp_path):
    never = 'Folio.db.set("cme/x", {a: 1})'
    assert (
        ask(tmp_path, never, db={}, hangs=["cme/x"], actions=[{"wait": 10001}]) == "threw no answer"
    )
    # a database that comes late is there at the next asking
    late = "(async () => [await Folio.db.ready(), !!(await Folio.db.ready())])()"
    waits = [{"wait": 13000}]
    assert ask(tmp_path, late, db={}, dbLate=12000, actions=waits) == [None, True]


def test_a_list_is_read_whole_in_pages(tmp_path):
    db = {"cards/c%04d" % n: {"id": "c%04d" % n} for n in range(1203)}
    ids = ask(tmp_path, 'Folio.db.list("cards").then((l) => [l.length, l[1202].id, l.copy])', db=db)
    assert ids == [1203, "c1202", False]


def test_this_browsers_storage_may_refuse(tmp_path):
    use = '[Folio.local.set("a", {b: 1}), Folio.local.get("a"), Folio.theme.get()]'
    assert ask(tmp_path, use) == [True, {"b": 1}, "device"]
    assert ask(tmp_path, use, storage=False) == [False, None, "device"]


def test_the_look_chosen_stays_and_wins_over_the_device(tmp_path):
    seen = '(Folio.theme.set("night"), [Folio.theme.night(), document.documentElement.getAttribute("data-look")])'
    assert ask(tmp_path, seen) == [True, "night"]
    out = folio.run(tmp_path, page=page(), storage={"cme-look": '"day"'}, dark=True)
    assert re.search(r'<html[^>]* data-look="day"', out["text"])
    assert len(re.findall('name="theme-color" content="#ffffff"', out["text"])) == 2


def test_what_is_typed_outlives_a_new_version_of_the_page(tmp_path):
    keep = """document.addEventListener("DOMContentLoaded", () => F.view("library", {title: "Library", show(a, r){
      r.innerHTML = '<h1>Library</h1><input id="box" aria-label="Box">';
      F.hot.keep("box", () => F.$("box").value, (v) => { F.$("box").value = v; }); }})); F.router.start();"""
    out = folio.run(
        tmp_path,
        page=page(),
        hash="#library",
        hot=True,
        replace={"js/boot.js": [["F.router.start();", keep]]},
        actions=[{"type": "box", "value": "half a thought"}, {"scroll": 90}, {"hot": True}],
    )
    assert out["ids"]["box"]["value"] == "half a thought" and out["scroll"] == 90


# ---- the notice line, and coming back


def test_offline_is_said_once_and_taken_back(tmp_path):
    off = folio.run(tmp_path, page=page(), actions=[{"online": False}])
    assert off.seen("notice").startswith("You are offline.")
    cards = folio.run(tmp_path, page=page(), online=False, hash="#cards")
    assert "Go on with the cards already open." in cards.seen("notice")
    back = folio.run(tmp_path, page=page(), actions=[{"online": False}, {"online": True}])
    assert back.seen("notice") == ""


def test_an_error_goes_before_information_and_each_has_its_own_key(tmp_path):
    said = """(() => { const line = () => [Folio.$("notice").textContent, Folio.$("notice-error").textContent];
      const action = {label: "Try now", run(){}};
      Folio.notice("One", {key: "a"}); Folio.notice("Bad", {kind: "error", key: "b", action});
      const both = line(); Folio.notice.clear("b");
      const one = line(); Folio.notice.clear("a"); return [both, one, line()]; })()"""
    assert ask(tmp_path, said) == [["", "BadTry now"], ["One", ""], ["", ""]]


def test_a_newer_page_file_is_taken_over_when_the_learner_comes_back(tmp_path):
    newer = page(sessions=[session(3, DAY)], totals={"sessions": 5})
    away = [
        {"publish": "data/page.json", "data": newer},
        {"visibility": "hidden"},
        {"clock": 60000},
        {"visibility": "visible"},
    ]
    out = folio.run(tmp_path, page=page(), actions=away)
    assert "Five rounds" in h1(out) and "Round 3" in out.seen("home-root")
    # setup done meanwhile: the open view starts again
    out = folio.run(tmp_path, extra={"data/x.json": {}}, actions=away)
    assert "Round 3" in out.seen("home-root")
    out = folio.run(tmp_path, extra={"data/x.json": {}}, actions=away, hash="#session-S0003")
    assert h1(out) == "Round 3"
    # a connection lost meanwhile takes nothing away
    out = folio.run(tmp_path, page=page(), actions=[{"files": "down"}, *away[1:]])
    assert "Round 1" in out.seen("home-root")


def test_a_question_inside_the_page_answers_and_gives_the_focus_back(tmp_path):
    start = """F.router.start(); F.ui.confirm({title: "Delete it?", yes: "Delete"})
      .then((v) => { document.title = String(v); });"""
    fill = {"js/boot.js": [["F.router.start();", start]]}
    for act, said in (("dialog-yes", "true"), ("dialog-no", "false"), ({"key": "Escape"}, "false")):
        out = folio.run(tmp_path, page=page(), replace=fill, actions=[act])
        assert out["title"] == said and not out.shown("dialog")
    out = folio.run(tmp_path, page=page(), replace=fill)
    assert out["focus"] == "dialog-no"  # the harmless answer is at hand
    with pytest.raises(
        AssertionError, match="not on the screen"
    ):  # what is behind cannot be tapped
        folio.run(tmp_path, page=page(), replace=fill, actions=[{"press": "Cards"}])


# ---- the harness itself: it must notice what is wrong


def test_the_harness_fails_a_page_with_an_error_and_a_tap_on_nothing(tmp_path):
    broken = {"js/home.js": [["render(root); askSummary(); },", "throw new Error('no'); },"]]}
    with pytest.raises(AssertionError, match="no"):
        folio.run(tmp_path, page=page(), replace=broken)
    out = folio.run(tmp_path, page=page(), replace=broken, errors=True)
    assert h1(out) == "This view did not open."
    with pytest.raises(AssertionError, match="not on the screen"):
        folio.run(tmp_path, page=page(), actions=["menu"])
    assert folio.run(tmp_path, page=page(), actions=["menu"], strict=False)["missed"] == ["menu"]


def test_every_script_parses():
    for name in os.listdir(os.path.join(folio.FOLDER, "js")):
        path = os.path.join(folio.FOLDER, "js", name)
        r = subprocess.run([folio.node(), "--check", path], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def tokens(css):
    """[{name: hex}]: the day's colours, then the night's as the device asks for it and as it is chosen."""
    return [
        dict(re.findall(r"--([a-z]+):(#[0-9a-f]{6})", b))
        for b in re.findall(r"\{\s*(--bg:[^}]*)\}", css)
    ]


def test_every_colour_used_for_text_can_be_read():
    """WCAG 2.2 AA: 4.5:1 for words, 3:1 for the outline of a control. The browser check
    (tests/folio_browser/shots.py) measures what is drawn."""
    day, device, chosen = tokens(folio.text("folio.css"))
    assert device == chosen and set(day) == set(chosen)
    for p in (day, chosen):
        for name, on, least in (
            ("ink", "bg", 4.5),
            ("mut", "bg", 4.5),
            ("acc", "bg", 4.5),
            ("err", "bg", 4.5),
            ("on", "acc", 4.5),
        ):
            assert contrast(p[name], p[on]) >= least, (name, on)
