"""The learner's page shows only the page file (issue #54). `cme.py` writes `data/page.json`,
already blinded (tests/test_page_file.py); the page renders that file and nothing else of the
store, so it cannot preview a coming round (issue #13): no open gaps, no due topics, no due
dates; history and progress stay. The page script is rendered against a stub DOM and a store
folder (tests/page_harness.js). That needs node: without it these tests are skipped on a
developer's machine and fail in CI."""

import copy
import json
import os
import re
import shutil
import subprocess

import pytest

from conftest import CME, ROOT, SKILL, load_engine, run_script

PAGE = os.path.join(SKILL, "templates", "page.html")
HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "page_harness.js")

STATE = {
    "schema": 4,
    "skill_version": "8.0.0",
    "gen": 3,
    "next_id": "S0004",
    "updated": "2020-03-05",
    "config": {
        "mcqs": 2,
        "focused": 1,
        "case": True,
        "session_minutes": 30,
        "round_set_at": "2020-01-01T10:00:00Z",
        "target_sessions_per_week": 3,
        "guideline_region": "UK",
        "lab_units": "SI",
        "blood_gas_units": "kPa",
    },
    "profile": {
        "display_name": "Dr Example",
        "specialty": "Geriatrics",
        "domain_self_ratings": {"AAA": {"rating": 2}},
    },
    "topics": {
        # overdue and weakest: a page ordered by urgency would list this first
        "AAA-01": {"label": "Alpha topic", "mastery": 2, "last": "2020-01-02", "due": "2020-01-09"},
        "BBB-02": {"label": "Beta topic", "mastery": 4, "last": "2020-03-04", "due": "2031-05-06"},
        "CCC-03": {"label": "Gamma topic", "mastery": 5, "last": "2020-02-03", "due": "2020-02-20"},
        # named by the learner as shaky, never tested: it has a gap and no result
        "DDD-04": {
            "label": "UNTESTED-GAP-TOPIC",
            "mastery": None,
            "last": None,
            "due": "2020-01-05",
        },
    },
    "gaps": [
        {
            "id": "G0001",
            "topic": "AAA-01",
            "gap": "SECRET-GAP-TEXT",
            "source": ["graded"],
            "opened": "2020-01-02",
        }
    ],
    "sessions": [
        {
            "id": "S0001",
            "date": "2020-03-04",
            "title": "PAST-SESSION-TITLE",
            "score": 3.5,
            "minutes": 31,
        },
        {"id": "S0002", "date": "2020-03-05", "title": "OTHER-PAST-SESSION", "score": 4.5},
    ],
    "review": {"next_due": "2031-01-01", "period_start": "2020-03-01"},
    "drills": [{"code": "bias:SECRET-DRILL"}],
    "blueprint": {
        "AAA": {
            "name": "Alphology",
            "weight": 1.0,
            "topics": {"AAA-01": "Alpha topic", "AAA-09": "UNTESTED-TOPIC"},
        }
    },
    "block": {
        "theme": "AAA",
        "round": 4,
        "length": 12,
        "started": "2020-01-02",
        "reason": "SECRET-REASON",
    },
}
SECRETS = (
    "SECRET-GAP-TEXT",
    "SECRET-DRILL",
    "SECRET-REASON",
    "UNTESTED-TOPIC",
    "UNTESTED-GAP-TOPIC",
    "DDD-04",
    "G0001",
)


def load_cme():
    return load_engine()


def page_text():
    with open(PAGE, encoding="utf-8") as fh:
        return fh.read()


def node():
    """The node binary. Without it the render tests are skipped, except in CI (GitHub Actions
    sets CI=true), where a missing node is a failure: the workflow installs it."""
    exe = shutil.which("node")
    if not exe:
        if os.environ.get("CI"):
            pytest.fail(
                "node is not installed, and CI must run the page render tests "
                "(.github/workflows/tests.yml installs it with actions/setup-node)"
            )
        pytest.skip("node is not installed")
    return exe


def store_with(root, state=STATE, page=True, extra=None):
    """A store folder as the page is served it: the ledger (which the page must not read), the
    page file the engine writes for it, and any other files."""
    data = os.path.join(str(root), "data")
    os.makedirs(data, exist_ok=True)
    with open(os.path.join(data, "state.json"), "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    if page:
        cme = load_cme()
        doc = cme.page_doc(cme.make_current(copy.deepcopy(state))) if page is True else page
        with open(os.path.join(data, "page.json"), "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
    for rel, obj in (extra or {}).items():
        path = os.path.join(str(root), *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(obj, fh)
    return str(root)


def render(store, *options):
    proc = subprocess.run(
        [node(), HARNESS, PAGE, store, *options], capture_output=True, text=True, timeout=60
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    return render(store_with(tmp_path_factory.mktemp("page")))


# ---- node in CI ---------------------------------------------------------------------------------


def test_ci_installs_node_so_the_render_tests_run():
    with open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8") as fh:
        assert "actions/setup-node" in fh.read()
    if os.environ.get("CI"):
        assert shutil.which("node"), "CI has no node: the page render tests would not run"


def test_a_missing_node_fails_in_ci_and_skips_elsewhere(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.setenv("CI", "true")
    with pytest.raises(pytest.fail.Exception):
        node()
    monkeypatch.delenv("CI")
    with pytest.raises(pytest.skip.Exception):
        node()


# ---- the template itself ----------------------------------------------------------------------


def visible_template():
    """The template without its comments (HTML, CSS and JS block comments, JS comment lines)."""
    return re.sub(r"<!--.*?-->|/\*.*?\*/|^[ \t]*//[^\n]*$", "", page_text(), flags=re.S | re.M)


def test_template_has_no_gap_or_due_views():
    visible = visible_template()
    for phrase in (
        "Open gaps",
        "Gaps &amp; topics",
        "Due now",
        "Next review",
        "Sorted by next review",
        "most urgent first",
        "Overdue",
        "Due today",
        "ready for review",
        "Active drills",
    ):
        assert phrase not in visible, phrase
    assert not re.search(r"\.due\b|\.gaps\b|\.drills\b", visible)


def test_template_reads_the_page_file_and_knows_no_ledger_field():
    cme = load_cme()
    visible = visible_template()
    # the ledger is fetched in one place, the export; everything else comes from data/page.json
    assert visible.count("data/state.json") == 1 and "data/page.json" in visible
    assert visible.index("data/state.json") > visible.index("async function exportAll")
    ledger_names = {
        k
        for k in list(cme.DEFAULT_CONFIG)
        + list(cme.DEFAULT_PROFILE)
        + list(cme.new_state(cme.parse_date("2026-01-01")))
        if "_" in k
    }
    ledger_names |= {
        "next_due",
        "period_start",
        "blueprint",
        "unreflected",
        "previous",
        "resolved",
        "errata",
        "agg",
    }
    # settings the page file also names as its own fields (issue #113): the extras under settings,
    # each named once in the page's EXTRAS list, and `under_the_hood` as a library entry's kind.
    # Only those places; the test below keeps anything about a round's basis question off the page
    extras = re.findall(r"const EXTRAS = \[.*?\]\];", visible, flags=re.S)
    assert len(extras) == 1 and all(k in extras[0] for k in cme.EXTRAS)
    visible = visible.replace(extras[0], "").replace('x.kind === "under_the_hood"', "")
    # and the cards per round under settings.extras (issue #203), named once, in the page's CARDS
    cards = re.findall(r"const CARDS = \[.*?\]", visible)
    assert len(cards) == 1 and "cards_per_round" in cards[0]
    visible = visible.replace(cards[0], "")
    assert {
        "session_minutes",
        "round_set_at",
        "guideline_region",
        "domain_self_ratings",
        "next_id",
    } <= ledger_names
    for name in sorted(ledger_names):
        assert not re.search(r"\b%s\b" % re.escape(name), visible), name
    assert not re.search(r"\b(config|profile)\b", visible)


def test_the_page_says_basis_questions_only_as_the_setting():
    """Issue #113: the page has a switch named "Basis questions"; nothing else on it is about
    one (rule 14: a round's basis question is never announced, before or after)."""
    visible = visible_template()
    card = re.search(r'<section class="card" id="extras".*?</section>', visible, flags=re.S).group(
        0
    )
    script = re.sub(r"const EXTRAS = \[.*?\]\];", "", visible.replace(card, ""), flags=re.S)
    assert not re.search(r"basis[ _-]?q|basis_cand|\.basis\b", script, flags=re.I)


def test_template_keeps_no_limits_and_no_minutes_of_its_own():
    cme = load_cme()
    script = visible_template().split("<script>")[-1]
    assert "LIMITS" not in script
    # no "3 * m.mcqs", no "? 10 : 15": the minutes per item and the limits come with the file
    assert not re.search(r"\b\d+\s*\*\s*m\.(mcqs|focused)|m\.(mcqs|focused)\s*\*\s*\d", script)
    assert "minutes_per" in script and ".limits" in script
    for hi in (v[1] for v in cme.ROUND_LIMITS.values()):
        assert not re.search(r"\[\s*\d+\s*,\s*%d\s*\]" % hi, script)


def test_template_version_matches_cme():
    cme = load_cme()
    index = dict(cme.page_files())["index.html"]
    with open(index, encoding="utf-8") as fh:
        m = cme.PAGE_VERSION_RE.search(fh.read())
    assert m and m.group(1) == cme.PAGE_VERSION
    assert cme.version_tuple(cme.PAGE_VERSION) > cme.version_tuple(
        "5.0.0"
    )  # bumped with the page file


# ---- the one-time upgrade ---------------------------------------------------------------------


@pytest.mark.parametrize("old", ["4.2.1", "5.0.0"])
def test_older_page_is_upgraded_once(tmp_path, old):
    cme = load_cme()
    store = tmp_path / "store"
    store.mkdir()
    (store / "index.html").write_text(
        '<meta name="cme-page-version" content="%s">Open gaps' % old, encoding="utf-8"
    )
    work = tmp_path / "work"
    work.mkdir()
    info = {"store": str(store)}
    warnings = []
    assert cme.page_upgrade(str(work), info, warnings) == {"from": old, "to": cme.PAGE_VERSION}
    new = (work / "publish" / "index.html").read_text(encoding="utf-8")
    assert 'content="%s"' % cme.PAGE_VERSION in new
    assert {f["as"] for f in cme.publish_set(str(work), info)} == {
        rel for rel, _ in cme.page_files()
    }
    # the upgraded page is in the publish set and current, so the next save leaves it alone
    assert cme.page_upgrade(str(work), info, warnings) is None
    # and so does a later job, once it is in the store
    (store / "index.html").write_text(new, encoding="utf-8")
    later = tmp_path / "later"
    later.mkdir()
    assert cme.page_upgrade(str(later), info, warnings) is None
    assert not (later / "publish").exists()
    assert warnings == []


def test_a_page_that_read_the_ledger_is_replaced_together_with_its_first_page_file(work):
    """The upgrade path of this version: a store whose page still reads the ledger and the index
    gets the new page and the page file it needs in the same publish set."""
    work.init()
    os.remove(work.store("data", "page.json"))  # a store from before the page file
    work.write(
        os.path.join("store", "data", "index.json"), {"schema": 1, "sessions": [], "reviews": []}
    )
    work.write(
        os.path.join("store", "index.html"),
        '<meta name="cme-page-version" content="5.0.0">state.gaps',
    )
    saved = work.save_round("2026-11-02")
    names = [f["as"] for f in saved["files"]]
    assert saved["page_upgraded"] == {"from": "5.0.0", "to": load_cme().PAGE_VERSION}
    assert (
        names.index("data/page.json") < names.index("index.html") < names.index("data/state.json")
    )
    assert "data/index.json" not in names
    assert work.read_json("publish", "data", "page.json")["page_version"] == load_cme().PAGE_VERSION
    assert {rel for rel, _ in load_cme().page_files()} <= set(names)


# ---- what the page renders --------------------------------------------------------------------


def test_page_fetches_only_the_page_file(rendered):
    assert rendered["fetched"] == ["data/page.json"]


def test_rendered_page_names_no_gap_and_no_due_date(rendered):
    text = rendered["text"]
    for secret in SECRETS:
        assert secret not in text, secret
    assert not re.search(r"overdue|due today|next review|open gap", text, flags=re.I)
    # the topics' due dates appear in no form: not the year of the far one, not a "9 Jan"-style date
    assert "2031-05-06" not in text and "2020-01-09" not in text and "2020-02-20" not in text
    table = rendered["ids"]["topics"]
    assert (
        table.count("<tr>") == 4 and table.count('class="num"') == 3
    )  # one date per topic: last tested
    assert table.count("<th>") == 4 and "Last tested" in table and "Mastery" in table


def test_rendered_topics_are_ordered_by_last_tested_not_urgency(rendered):
    table = rendered["ids"]["topics"]
    order = sorted(("AAA-01", "BBB-02", "CCC-03"), key=table.index)
    assert order == [
        "BBB-02",
        "CCC-03",
        "AAA-01",
    ]  # most recently tested first; by due it was AAA, CCC, BBB


def test_rendered_page_keeps_history_scores_and_progress(rendered):
    ids, text = rendered["ids"], rendered["text"]
    assert "PAST-SESSION-TITLE" in text and "OTHER-PAST-SESSION" in text
    assert ids["t-sess"] == "2"
    assert ids["t-score"] == "4.0"
    assert ids["t-topics"] == "3"
    assert "3.7" in ids["t-topics-n"]
    for label in ("Alpha topic", "Beta topic", "Gamma topic"):
        assert label in ids["topics"]
    assert ids["t-review"] not in ("", "–")
    assert ids["who"] == "Dr Example · Geriatrics"


def test_rendered_settings_come_from_the_page_file(rendered):
    settings = rendered["ids"]["settings"]
    for shown in (
        "30 min",
        "2 MCQs + 1 focused question + 1 case",
        "3 sessions/week",
        "UK",
        "SI, gases in kPa",
        "Geriatrics",
        "AAA 2",
    ):
        assert shown in settings, shown
    assert "generation" not in settings and "S0004" not in settings  # no ledger internals


def test_rendered_page_lists_the_learners_positions_in_their_words(rendered, tmp_path):
    """Issue #75: the position notes in force, under the topics tested; none, no section."""
    assert rendered["hidden"]["pos-wrap"] is True and rendered["ids"]["positions"] == ""
    st = dict(
        STATE,
        positions=[
            {
                "id": "P0001",
                "topic": "BBB-02",
                "point": "THE-POINT",
                "text": "MY-OWN-WORDS",
                "set": "2020-03-04",
                "confirmed": "2020-03-04",
                "session": "S0001",
            }
        ],
    )
    out = render(store_with(tmp_path, st))
    assert out["hidden"]["pos-wrap"] is False
    table = out["ids"]["positions"]
    for shown in ("BBB-02", "Beta topic", "THE-POINT", "MY-OWN-WORDS"):
        assert shown in table, shown
    assert "S0001" not in table


def test_rendered_page_shows_the_theme_of_the_block_and_no_coming_topic(rendered):
    assert rendered["ids"]["block"] == "Block: Alphology · 4 of 12 rounds done"
    assert "UNTESTED-TOPIC" not in rendered["text"] and "SECRET-REASON" not in rendered["text"]
    assert rendered["styles"]["block-bar"] == {
        "width": "33%"
    }  # progress through the block (issue #17)


@pytest.mark.parametrize(
    "block, shown",
    [
        (
            {"theme": "AAA", "round": 0, "length": 12, "chosen": "learner"},
            "Block: Alphology · starts with your next round (12 rounds)",
        ),
        (
            {"theme": "AAA", "round": 12, "length": 12},
            "Block: Alphology · finished (12 rounds); the next block starts with your next round",
        ),
    ],
)
def test_rendered_page_shows_a_block_not_yet_begun_and_a_finished_one(block, shown, tmp_path):
    assert render(store_with(tmp_path, dict(STATE, block=block)))["ids"]["block"] == shown


# ---- the estimate is the engine's ---------------------------------------------------------------


def test_rendered_estimate_is_the_one_in_the_page_file(rendered, tmp_path):
    cme = load_cme()
    doc = cme.page_doc(cme.make_current(copy.deepcopy(STATE)))
    assert doc["round"]["minutes"] == 2 * 5 + 1 * 10 + 25
    assert (
        rendered["ids"]["mix-est"]
        == "About 45 minutes with feedback · your session length is 30 min."
    )
    # the page has no figure of its own: whatever the file says is what it shows
    doc["round"]["minutes"] = 77
    assert "About 77 minutes" in render(store_with(tmp_path, page=doc))["ids"]["mix-est"]


# ---- export: a full backup, with a warning ------------------------------------------------------

EXPORT_FILES = {
    "data/sessions/S0001.json": {"id": "S0001", "transcript": "TRANSCRIPT-ONE"},
    "data/sessions/S0002.json": {"id": "S0002", "transcript": "TRANSCRIPT-TWO"},
}


def test_export_warns_about_open_gaps_before_anything_is_read(tmp_path):
    store = store_with(tmp_path, extra=EXPORT_FILES)
    out = render(store, "--downloads")
    assert (
        out["hidden"]["export"] is False and "export-warn" not in out["hidden"]
    )  # hidden in the markup, untouched
    assert re.search(r'id="export-warn"[^>]*\shidden>', page_text())
    assert "open gaps" in page_text().split('id="export-note">')[1].split("</span>")[0]
    out = render(store, "--downloads", "--click", "export")
    assert out["hidden"]["export-warn"] is False
    assert out["saved"] == [] and out["fetched"] == [
        "data/page.json"
    ]  # nothing read, nothing saved yet


def test_export_is_a_full_backup_with_the_ledger(tmp_path):
    out = render(
        store_with(tmp_path, extra=EXPORT_FILES), "--downloads", "--click", "export,export-go"
    )
    assert out["fetched_on_load"] == ["data/page.json"] and "data/state.json" in out["fetched"]
    assert len(out["saved"]) == 1 and out["saved"][0]["filename"].startswith("clinical-cme-export-")
    backup = json.loads(out["saved"][0]["data"])
    assert backup["state"] == STATE  # the ledger, gaps and all
    assert sorted(s["id"] for s in backup["sessions"]) == ["S0001", "S0002"]
    assert {s["transcript"] for s in backup["sessions"]} == {"TRANSCRIPT-ONE", "TRANSCRIPT-TWO"}
    assert backup["reviews"] == []


def test_export_can_be_imported_again(tmp_path):
    out = render(
        store_with(tmp_path / "store", extra=EXPORT_FILES),
        "--downloads",
        "--click",
        "export,export-go",
    )
    export = tmp_path / "export.json"
    export.write_text(out["saved"][0]["data"], encoding="utf-8")
    cme = load_cme()
    proc = run_script(CME, ["import", str(export), "--out-dir", str(tmp_path / "back")])
    assert proc.returncode == 0, proc.stderr
    names = [f["as"] for f in json.loads(proc.stdout)["files"]]
    assert names == [
        "data/sessions/S0002.json",
        "data/sessions/S0001.json",
        "data/page.json",
        "data/state.json",
    ] or names == [
        "data/sessions/S0001.json",
        "data/sessions/S0002.json",
        "data/page.json",
        "data/state.json",
    ]
    with open(tmp_path / "back" / "data" / "page.json", encoding="utf-8") as fh:
        assert json.load(fh)["page_version"] == cme.PAGE_VERSION


# ---- a store from before the page file ----------------------------------------------------------


def test_a_store_with_only_the_old_index_still_lists_its_sessions_without_reading_the_ledger(
    tmp_path,
):
    index = {
        "schema": 1,
        "sessions": [
            {"id": "S0001", "date": "2020-03-04", "title": "PAST-SESSION-TITLE", "score": 3.5}
        ],
        "reviews": [{"date": "2020-02-01", "title": "OLD-REVIEW"}],
    }
    out = render(store_with(tmp_path, page=False, extra={"data/index.json": index}))
    assert out["fetched"] == ["data/page.json", "data/index.json"]  # never data/state.json
    assert "PAST-SESSION-TITLE" in out["text"] and "OLD-REVIEW" in out["text"]
    assert out["hidden"]["legacy"] is False  # says the rest comes with the next round
    for secret in SECRETS:
        assert secret not in out["text"], secret


def test_an_empty_store_says_how_to_set_up(tmp_path):
    os.makedirs(tmp_path / "data")
    out = render(str(tmp_path))
    assert "No ledger yet" in out["ids"]["s-list"]


HOSTILE = (
    '**Feedback** with a [guideline](https://www.escardio.org/x) and <img src=x onerror="alert(1)">\n\n'
    "<script>alert(2)</script>\n\n[read this](javascript:alert(3)) <javascript:alert(4)> "
    "![tracker](https://evil.example/pixel.png)\n"
)


def test_session_text_is_shown_as_markdown_never_as_live_html(tmp_path):
    """Transcripts are written from the learner's answers and from web sources: the page renders
    their Markdown with the library it carries itself, but raw HTML is shown as text, links go only
    to http(s), and no picture is fetched from elsewhere (security review 2026-11-28)."""
    text = page_text()
    assert "cdnjs" not in text and 'id="lib-marked"' in text and "marked v4.3.0" in text
    store = store_with(
        tmp_path,
        extra={
            "data/sessions/S0001.json": {
                "id": "S0001",
                "transcript": HOSTILE,
                "url": "javascript:alert(5)",
            }
        },
    )
    out = render(store, "--click", "s-row-S0001")
    shown = out["ids"]["s-detail"]
    assert "<strong>Feedback</strong>" in shown  # Markdown is rendered
    assert '<a href="https://www.escardio.org/x"' in shown and 'rel="noopener noreferrer"' in shown
    assert "<img" not in shown and "&lt;img" in shown  # raw HTML is shown as text
    assert "<script" not in shown and "&lt;script" in shown
    assert (
        'href="javascript' not in shown and "<a href" in shown
    )  # a javascript: link stays plain text
    assert shown.count("<a href") == 1
    assert "evil.example" not in shown and "tracker" in shown  # an image shows its alt text only


def test_a_sessions_document_link_opens_only_a_web_address(tmp_path):
    for url, linked in (
        ("javascript:alert(1)", False),
        ("https://docs.google.com/document/d/x", True),
    ):
        store = store_with(
            tmp_path / ("ok" if linked else "bad"),
            extra={"data/sessions/S0001.json": {"id": "S0001", "url": url}},
        )
        shown = render(store, "--click", "s-row-S0001")["ids"]["s-detail"]
        assert ("open the document" in shown) == linked and "javascript" not in shown


# ---- your tools (issue #439) ------------------------------------------------------------------


def test_the_tools_tab_is_hidden_for_a_learner_with_none_of_them(rendered):
    assert rendered["hidden"]["tab-tools"] is True and rendered["hidden"]["v-tools"] is True
    assert rendered["ids"].get("tl-pages", "") == ""


def test_the_tools_tab_shows_pages_repositories_tasks_and_phrases(tmp_path):
    slug = "0b4e1a2c-1111-2222-3333-444455556666"
    st = copy.deepcopy(STATE)
    st["config"].update(claims_first=True, claims_signing=slug)
    st["profile"].update(
        library="learner/cme-library",
        tools={
            "tasks": [{"name": "Overnight <b>prep</b>", "when": "daily 03:10", "needs_mac": True}]
        },
    )
    out = render(store_with(tmp_path, st))
    assert out["hidden"]["tab-tools"] is False
    pages, repos = out["ids"]["tl-pages"], out["ids"]["tl-repos"]
    assert 'href="https://claude.ai/artifact/%s"' % slug in pages and "This page" in pages
    assert 'href="https://github.com/learner/cme-library"' in repos
    assert 'href="https://github.com/eliaseythorsson/clinical-cme-claims"' in repos
    assert "Claims first</dt><dd>On" in out["ids"]["tl-settings"]
    tasks = out["ids"]["tl-tasks"]
    assert "Overnight &lt;b&gt;prep&lt;/b&gt;" in tasks and "<b>prep" not in tasks
    assert "daily 03:10" in tasks and "Needs your computer on" in tasks
    assert "quiz me" in out["ids"]["tl-say"] and "no re-reading" in out["ids"]["tl-say"]


def test_the_tools_tab_links_only_https(tmp_path):
    doc = load_cme().page_doc(load_cme().make_current(copy.deepcopy(STATE)))
    doc["tools"] = {
        "pages": [{"name": "Bad", "what": "x", "link": "javascript:alert(1)", "where": "w"}],
        "repos": [], "settings": [], "tasks": [], "say": [],
    }  # fmt: skip
    out = render(store_with(tmp_path, page=doc))
    assert out["hidden"]["tab-tools"] is False
    assert "javascript:" not in out["ids"]["tl-pages"] and "None noted" in out["ids"]["tl-tasks"]


# ---- websites to add (issue #733) -------------------------------------------------------------


def test_websites_to_add_are_hidden_when_there_are_none(rendered):
    assert rendered["hidden"]["sites-card"] is True and rendered["ids"].get("sites", "") == ""


def test_websites_to_add_list_each_site_alone_with_a_copy_button(tmp_path):
    doc = load_cme().page_doc(load_cme().make_current(copy.deepcopy(STATE)))
    doc["websites"] = ["www.alpha-society.org", "*.gamma-journal.com", "<img src=x>", 7]
    out = render(store_with(tmp_path, page=doc))
    assert out["hidden"]["sites-card"] is False
    sites = out["ids"]["sites"]
    assert sites.count('class="site-row"') == 2 and "<img" not in sites and "&lt;img" not in sites
    for i, site in enumerate(["www.alpha-society.org", "*.gamma-journal.com"]):
        assert '<code id="site-%d">%s</code>' % (i, site) in sites
        assert 'id="site-copy-%d" aria-label="Copy %s"' % (i, site) in sites
    assert "Allowed websites" in visible_template()
    # one site's own button copies that site alone (here no clipboard: it is selected instead)
    clicked = render(store_with(tmp_path, page=doc), "--click", "site-copy-1")
    assert clicked["ids"]["sites-status"] == "Selected *.gamma-journal.com: copy it from there."


def test_every_tab_listens_for_clicks_a_hidden_one_too():
    # the Your tools tab is hidden when the listeners are attached and shown once the page file
    # is read: listeners on the shown tabs alone left it deaf to a click (review of #441)
    with open(PAGE, encoding="utf-8") as fh:
        html = fh.read()
    assert "allTabs().forEach((b) => {" in html and "i = list.indexOf(b)" in html
