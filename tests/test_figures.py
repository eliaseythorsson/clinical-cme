"""Issue #95 (ADR 0016): links to real figures of the visual findings the feedback teaches. The
author names each finding in the kits' "## Figures" section, the checker verifies a link for it,
the examiner gives it inline in the feedback and lists it in round.json as `figures`; `save`
writes the list into the session document and the page lists it under "Reading, listening &
figures". Links only, never an image in an item. `config.figures` is on by default; the usage
mode caps them (Full: 3 prepared, plus those found after the answers; Economy: 1 in all). The
lint of the Figures section only warns, and sends the checker back once."""

import copy
import json
import os

import pytest

from conftest import ROUND
from examples import cme
from test_finish_prepare import DAY, Next, edit, nxt  # noqa: F401  (the fixture)
from test_forms import answered, form
from test_library import library, session
from test_prepared_feedback import KIT_CASE, KIT_QUESTIONS, draft, marked, read
from test_work_folder import rnd  # noqa: F401  (the fixture)

FIG = {
    "topic": "GEN-11",
    "item": "case",
    "element": "case.2",
    "finding": "reversed halo sign",
    "link": "https://radiopaedia.org/articles/reversed-halo-sign",
    "source": "Radiopaedia",
    "look": "ground glass inside a complete ring of consolidation",
    "found": "kit",
}


def fig(n, **changes):
    return dict(
        dict(FIG, link="https://example.org/figure/%d" % n, finding="finding %d" % n), **changes
    )


def about_figures(saved):
    return [w for w in saved["warnings"] if w.startswith("figure") or "'figures'" in w]


# ---------------------------------------------------------------- the setting and its caps


def test_figures_are_on_by_default_and_a_null_reads_as_on():
    st = cme.new_state(cme.parse_date("2026-11-01"))
    assert st["config"]["figures"] is True and cme.figures_on(st) is True
    st["config"]["figures"] = None
    st = cme.make_current(st)
    assert st["config"]["figures"] is True
    old = copy.deepcopy(st)
    del old["config"]["figures"]  # a ledger from before: on
    assert cme.make_current(old)["config"]["figures"] is True


def test_the_caps_follow_the_usage_mode_and_the_learners_choice_wins():
    st = cme.make_current(cme.new_state(cme.parse_date("2026-11-01")))
    assert cme.figures_status(st) == {"on": True, "prepared": 3, "round": None}
    st["config"]["usage"] = "economy"  # Economy keeps them on, one in all
    assert cme.figures_status(st) == {"on": True, "prepared": 1, "round": 1}
    assert cme.usage_status(st)["figures"] is True
    st["config"].update(figures=False)
    cme.note_set_by_learner(st["config"], {"figures": False})
    assert st["config"]["set_by_learner"] == ["figures"] and cme.figures_on(st) is False
    assert cme.usage_status(st)["figures"] is False


def test_settings_turn_figures_off_record_it_and_refuse_anything_but_true_or_false(work):
    work.init()
    work.open(today="2026-11-02")
    out = work.run_json(
        "--today", "2026-11-02", "settings", "--work", work.path, "--config", '{"figures": false}'
    )
    assert out["figures"] == {"on": False, "prepared": 3, "round": None}
    assert "figures" in out["config"]["set_by_learner"] and out["prepared"]["kept"] is False
    with pytest.raises(cme.CmeError):
        cme.check_setting_changes({"figures": "off"})


def test_the_plan_and_start_carry_the_caps(tmp_path):
    nxt = Next(tmp_path).setup(config={"usage": "economy"})
    assert nxt.read_json("next", "plan.json")["figures"] == {"on": True, "prepared": 1, "round": 1}
    nxt.publish()
    assert nxt.start(DAY)["figures"] == {"on": True, "prepared": 1, "round": 1}


# ---------------------------------------------------------------- the grading form and save


def test_the_form_asks_for_figures_only_with_figures_on(rnd):
    answered(rnd, "questions")
    f = form(rnd)
    assert f["figures"] == [] and "figures" in f["_form"]["shapes"]
    assert "`found` kit or search" in " ".join(f["_form"]["how"])


def test_the_form_has_no_figures_with_figures_off(tmp_path):
    from test_work_folder import Round

    r = Round(tmp_path).setup(config={"figures": False})
    answered(r, "questions")
    assert "figures" not in form(r) and "figures" not in form(r)["_form"]["shapes"]


def test_save_writes_the_figures_into_the_session_document_and_not_into_the_ledger(work):
    work.init()
    signin = fig(
        2,
        item="Q9",
        source="NEJM Images in Clinical Medicine (sign-in)",
        found="search",
        topic="PULM-04",
    )
    saved = work.save_round("2026-11-02", dict(ROUND, figures=[FIG, signin]))
    assert about_figures(saved) == [] and saved["figures"] == 2
    figs = session(work)["figures"]
    assert figs[0] == dict(FIG) and figs[1]["sign_in"] is True and figs[1]["item"] == "Q9"
    assert "radiopaedia" not in json.dumps(work.read_json("publish", "data", "state.json"))
    assert "figures" not in work.read_json("record.json")
    work.close_round("2026-11-03")
    assert len(session(work)["figures"]) == 2


def test_a_figure_that_is_not_complete_or_not_a_web_link_is_left_out_with_a_warning(work):
    work.init()
    figs = [
        fig(1, link="javascript:alert(1)"),
        fig(2, topic="CARD-99"),
        fig(3, look=" ", found="guessed"),
        "an ECG",
        FIG,
        dict(FIG),
    ]
    saved = work.save_round("2026-11-02", dict(ROUND, figures=figs))
    warnings = about_figures(saved)
    assert [f["link"] for f in session(work)["figures"]] == [FIG["link"]]
    assert warnings[0].startswith("figure 1: left out of the session document; correct link")
    assert "topic (one of this round's:" in warnings[1]
    assert warnings[2].endswith("correct look, found (kit or search)")
    assert warnings[3] == "figure 4: not an object; left out"
    assert warnings[4].endswith("correct link (given twice)")
    saved = work.save_round("2026-11-02", dict(ROUND, figures="an ECG"))
    assert "figures" not in saved and "round 'figures' must be a list" in about_figures(saved)[0]


def test_full_caps_the_prepared_figures_at_three_and_adds_those_found_after_the_answers(work):
    work.init()
    figs = [fig(n) for n in range(1, 5)] + [fig(5, found="search"), fig(6, found="search")]
    saved = work.save_round("2026-11-02", dict(ROUND, figures=figs))
    assert [f["finding"] for f in session(work)["figures"]] == [
        "finding 1",
        "finding 2",
        "finding 3",
        "finding 5",
        "finding 6",
    ]
    assert about_figures(saved) == [
        "figure 4: left out of the session document; a round has at most 3 prepared "
        "figures (those found after the answers come on top)"
    ]


def test_economy_keeps_one_figure_in_all_and_a_gap_found_after_the_answers_outranks_a_prepared_one(
    work,
):
    work.init(config={"usage": "economy"})
    saved = work.save_round(
        "2026-11-02", dict(ROUND, figures=[fig(1), fig(2, found="search"), fig(3)])
    )
    assert [f["finding"] for f in session(work)["figures"]] == ["finding 2"]
    assert about_figures(saved) == [
        "figure %d: left out of the session document; with this usage a round has at "
        "most 1 figure in all" % n
        for n in (1, 3)
    ]
    saved = work.save_round("2026-11-02", dict(ROUND, figures=[fig(1), fig(3)]))
    assert [f["finding"] for f in session(work)["figures"]] == ["finding 1"]


def test_with_figures_off_save_records_none_and_says_so(work):
    work.init(config={"figures": False})
    saved = work.save_round("2026-11-02", dict(ROUND, figures=[FIG]))
    assert "figures" not in session(work) and "figures" not in saved
    assert about_figures(saved) == [
        "round 'figures': figures are off in the settings; 1 left out of the session document"
    ]


# ---------------------------------------------------------------- the page


def test_the_page_file_lists_the_figures_of_the_saved_session(work):
    work.init()
    work.save_round("2026-11-02", dict(ROUND, figures=[FIG]))
    st = work.read_json("publish", "data", "state.json")
    assert library(work) == [
        {
            "session": "S0001",
            "date": "2026-11-02",
            "kind": "figures",
            "topic": "GEN-11",
            "label": st["topics"]["GEN-11"]["label"],
            "title": "reversed halo sign",
            "link": FIG["link"],
            "minutes": None,
            "source": "Radiopaedia",
            "look": FIG["look"],
        }
    ]


FIGURES = [
    {
        "session": "S0002",
        "date": "2020-03-05",
        "kind": "figures",
        "topic": "BBB-02",
        "label": "Beta topic",
        "title": "FIGURE-FINDING <i>",
        "link": "https://radiopaedia.org/cases/x?a=1&b=2",
        "minutes": None,
        "source": "SOURCE-NAME (sign-in)",
        "look": "LOOK-HERE",
    },
    {
        "session": "S0002",
        "date": "2020-03-05",
        "kind": "figures",
        "topic": "BBB-02",
        "label": "Beta topic",
        "title": "BAD-FIGURE",
        "link": "javascript:alert(1)",
        "minutes": None,
        "source": "s",
        "look": "l",
    },
]


def test_rebuild_page_reads_the_figures_from_the_session_files(work):
    work.init()
    work.save_round("2026-11-02", dict(ROUND, figures=[FIG]))
    work.close_round("2026-11-03")
    work.publish()
    wanted = work.read_json("store", "data", "page.json")
    os.remove(work.store("data", "page.json"))
    work.run_json("rebuild-page", work.store())
    assert (
        work.read_json("store", "data", "page.json") == wanted
        and wanted["library"][0]["kind"] == "figures"
    )


# ---------------------------------------------------------------- the kits' Figures section: warnings only

FINDING = "case.2 | must show: SEALED a CT slice with the sign\n"
FIGURE_LINE = "- https://radiopaedia.org/articles/sealed | Radiopaedia | look: SEALED the ring\n"
NONE = "none: SEALED no visual finding is a rubric element or a decisive datum here\n"


def with_finding(nxt, figure=FIGURE_LINE, finding=FINDING):
    edit(nxt, "kit_case.md", NONE, finding + figure)


def test_a_round_with_a_verified_figure_is_stashed_clean(nxt):
    with_finding(nxt)
    _, out = nxt.check().finish()
    assert (
        out["stashed"] is True
        and out["recheck"] == []
        and "warnings" not in out
        and "figures" not in out["lint"]
    )


def test_a_kit_without_its_figures_section_warns_and_never_blocks(nxt):
    edit(nxt, "kit_case.md", "## Figures\n" + NONE, "")
    _, out = nxt.check().finish()
    assert out["stashed"] is True and out["recheck"] == [] and out["revise"] is False
    assert out["lint"]["figures"] == 1
    assert out["warnings"] == [
        "figures: kit_case.md: 1 place in the Figures section out of form "
        "(references/standards_kits_figures.md, rule 8; a warning only)"
    ]
    assert "no '## Figures' section" in read(nxt, os.path.join("next", "lint.md"))


@pytest.mark.parametrize(
    "finding,says",
    [
        ("case.9 | must show: SEALED x\n", "element (its rubric has 3)"),
        (
            "case decisive | must show: SEALED x\n",
            "element (the case's figures go with a rubric element",
        ),
        ("Q7.1 | must show: SEALED x\n", "item (a key of this kit: case)"),
        ("case.2 | SEALED a CT\n", "fields ('<item>.<n> | must show: …')"),
    ],
)
def test_a_finding_line_out_of_form_warns_and_the_round_is_stashed(nxt, finding, says):
    with_finding(nxt, finding=finding)
    _, out = nxt.check().finish()
    assert out["stashed"] is True and out["recheck"] == [] and out["revise"] is False
    assert says in read(nxt, os.path.join("next", "lint.md"))
    assert any(w.startswith("figures: kit_case.md") for w in out["warnings"])


def test_more_findings_than_the_economy_cap_warns(tmp_path):
    nxt = Next(tmp_path).setup(config={"usage": "economy"})
    nxt_kit = read(nxt, os.path.join("next", "kit_case.md"))
    if NONE not in nxt_kit:
        pytest.skip("this Economy round has no case")
    with_finding(nxt, finding=FINDING + FIGURE_LINE + "case.3 | must show: SEALED another sign\n")
    _, out = nxt.check().finish()
    assert out["stashed"] is True
    assert "2 findings in the round, at most 1 with this usage" in read(
        nxt, os.path.join("next", "lint.md")
    )


@pytest.mark.parametrize(
    "figure,says",
    [
        ("", "no figure and no 'none found' line"),
        ("- javascript:alert(1) | Somewhere | look: SEALED x\n", "figure line malformed (link)"),
        ("- https://example.org/x | Somewhere\n", "figure line malformed (fields, look)"),
        (FIGURE_LINE + FIGURE_LINE, "2 figures, one wanted"),
    ],
)
def test_a_finding_without_one_figure_in_form_sends_the_checker_back_once(nxt, figure, says):
    with_finding(nxt, figure=figure)
    _, out = nxt.check().finish()
    assert (
        out["stashed"] is False
        and out["recheck"] == ["evidence_case.md"]
        and out["revise"] is False
    )
    assert (
        "author" not in out["next"]
        and "evidence_figures.md" in out["next"]
        and "warnings" not in out
    )
    assert says in read(nxt, os.path.join("next", "lint.md"))
    _, out = nxt.finish("--revised")  # one retry: then a warning, never a block
    assert out["stashed"] is True
    assert out["warnings"] == [
        "figures: kit_case.md: 1 place in the Figures section without one verified figure "
        "in form (references/standards_kits_figures.md, rule 8; a warning only)"
    ]


def test_none_found_is_an_honest_answer(nxt):
    with_finding(nxt, figure="- none found\n")
    _, out = nxt.check().finish()
    assert out["stashed"] is True and out["recheck"] == [] and "warnings" not in out


def test_the_authors_check_looks_at_the_finding_lines_only_and_never_fails(nxt):
    with_finding(nxt, figure="")  # before the checker: no figure yet
    r = nxt.run("keys", nxt.p("next"), "--plan", nxt.p("next", "plan.json"))
    out = json.loads(r.stdout)
    assert out["ok"] is True and out["review"] == []
    edit(nxt, "kit_case.md", FINDING, "case.9 | must show: SEALED x\n")
    out = json.loads(nxt.run("keys", nxt.p("next"), "--plan", nxt.p("next", "plan.json")).stdout)
    assert out["ok"] is True and out["review"] == [
        "kit_case.md: 1 place in the Figures section out of form "
        "(references/standards_kits_figures.md, rule 8; a warning only)"
    ]


def test_with_figures_off_the_kits_need_no_section(tmp_path):
    nxt = Next(tmp_path).setup(config={"figures": False})
    assert nxt.read_json("next", "plan.json")["figures"]["on"] is False
    assert "## Figures" not in read(nxt, os.path.join("next", "kit_case.md"))
    _, out = nxt.check().finish()
    assert out["stashed"] is True and "warnings" not in out


def test_the_figures_section_is_read_finding_by_finding():
    assert cme.figure_section("## Reveal\n") is None
    sec = cme.figure_section(
        "## Figures\n" + FINDING + FIGURE_LINE + "Q1 decisive | must show: SEALED\n- none found\n"
    )
    assert [(f["item"], f["element"], len(f["figures"]), f["none"]) for f in sec["findings"]] == [
        ("case", 2, 1, False),
        ("Q1", "decisive", 0, True),
    ]
    assert cme.figure_section("## Figures\n" + NONE)["none"] is True


# ---------------------------------------------------------------- the draft


def test_the_draft_carries_each_items_figures_beside_it(rnd):
    answered(rnd, "questions")
    rnd.write(
        "kit_questions.md",
        KIT_QUESTIONS + "\n## Figures\nQ2.1 | must show: FIG-SHOWS\n"
        "- https://example.org/fig | FIG-SOURCE | look: FIG-LOOK\n",
    )
    rnd.write(
        "kit_case.md", KIT_CASE + "\n## Figures\ncase.1 | must show: CASE-FIG\n- none found\n"
    )
    marked(rnd)
    draft(rnd, "questions")
    text = read(rnd, "draft_questions.md")
    assert (
        "<!-- notes: Figures, Q2 -->" in text
        and "https://example.org/fig | FIG-SOURCE | look: FIG-LOOK" in text
    )
    assert (
        text.index("**Q2 (focused)**")
        < text.index("<!-- notes: Figures, Q2 -->")
        < text.index("The case follows")
    )
    assert (
        "CASE-FIG" not in text and "Figures, Q1" not in text
    )  # the case stays sealed; Q1 has none
    assert "[live: figures for Q2:" in text


# ---- Radiopaedia and LITFL: a link shown, never a page read (ADR 0016, owner 2026-12-24) ------------

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugins", "clinical-cme")
REFERENCES = os.path.join(PLUGIN, "skills", "clinical-cme", "references")
LINK_ONLY = ("radiopaedia.org", "litfl.com")


def reference(name):
    path = os.path.join(REFERENCES, name)
    with open(path, encoding="utf-8") as f:
        return " ".join(f.read().split())


def test_the_link_only_sites_stay_off_the_lists_of_what_is_read():
    """They are linked, not fetched: condition 2 of the gate's list (no wiki, no blog platform)
    stands without an exception, and a learner has no website to allow for them."""
    for name in ("fetch_hosts.txt", "allowed_websites.txt"):
        with open(os.path.join(PLUGIN, "hooks", name), encoding="utf-8") as f:
            entries = [line.split("#")[0].strip().lstrip(".") for line in f]
        assert len([e for e in entries if e]) > 20, name
        for host in LINK_ONLY:
            assert not [e for e in entries if e == host or e.endswith("." + host)], (name, host)


def test_the_figures_brief_links_them_from_a_search_and_lets_them_settle_nothing():
    brief = reference("evidence_figures.md")
    for host in LINK_ONLY:
        assert "`%s`" % host in brief
    for words in (
        "never fetched",
        "a web search listed it",
        "its title there names the finding",
        "never the source of an answer, a dose, a threshold or a tier",
    ):
        assert words in brief, words
    # the examiner's own search keeps the same rule, not a second one of its own
    assert "`evidence_figures.md` step 3" in reference("feedback_live.md")
