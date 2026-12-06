"""Issue #50: podcast episodes at the end of a round, up to two per topic of 5 to 120 minutes
(issue #209). Three candidates per topic
are kept in the kits under "## Listening" (rule 8 of references/standards.md) and linted at
`finish-prepare`; the examiner's picks go from round.json into the session document as its
`listening` list; the learner's shows to prefer and to avoid live in `profile.podcast_sources`
and `config.listening` turns it all off. Both settings change what a kit holds, so changing
them sets the round prepared ahead aside."""

import json
import os

import pytest

import examples
from conftest import REFLECTION, ROUND, SKILL
from examples import cme, episode_link
from test_finish_prepare import DAY, Next
from test_prepared_kept import (  # noqa: F401 (fixtures)
    names,
    settings,
    stored_prepared,
    template,
    w,
)
from test_standards import edit, read, refused
from test_work_folder import Round

LINK = "https://open.spotify.com/episode/4rOoJ6Egrf8K2IrywzwOMk"
PICKS = [
    {
        "topic": "GEN-11",
        "link": LINK,
        "show": "Example Show",
        "title": "Episode one",
        "minutes": 42,
        "why": "covers the step you missed",
        "source": "kit",
    },
    {
        "topic": "PULM-04",
        "link": episode_link("Q1", 2) + "?si=abc",
        "show": "Other Show",
        "title": "Episode two",
        "minutes": "31",
        "why": "the threshold you were unsure of",
        "source": "search",
    },
]


@pytest.fixture
def nxt(tmp_path):
    return Next(tmp_path).setup()


@pytest.fixture
def rnd(tmp_path):
    return Round(tmp_path).setup()


def candidate(kid="Q1", n=1):
    return "- %s | SEALED Show %d | SEALED episode on %s | %d min |" % (
        episode_link(kid, n),
        n,
        kid,
        20 + 10 * n,
    )


# ---------------------------------------------------------------- the kit section: definite problems block


@pytest.mark.parametrize("kit", ["kit_questions.md", "kit_case.md"])
def test_a_kit_without_its_listening_section_blocks_the_stash(nxt, kit):
    edit(nxt, kit, "## Listening\n", "")
    error = refused(nxt)
    assert "%s: section 'Listening' missing (a heading for each: '## Listening')" % kit in error
    assert "rule 8 for kits" in error


def test_a_topic_without_its_line_in_the_listening_section_blocks_the_stash(nxt):
    edit(nxt, "kit_questions.md", "Q2 | points:", "Second | points:")
    assert "kit_questions.md: Listening has no line for Q2" in refused(nxt)
    edit(nxt, "kit_questions.md", "Second | points:", "Q2 | points:")
    edit(nxt, "kit_case.md", "case | points:", "The case, points:")
    assert "kit_case.md: Listening has no line for case" in refused(nxt)


def test_the_authors_check_wants_the_section_and_not_yet_the_candidates(nxt):
    # before the checker has run, the section holds its topic lines only
    text = (
        "\n".join(
            line
            for line in read(nxt.p("next", "kit_questions.md")).splitlines()
            if "spotify" not in line
        )
        + "\n"
    )
    nxt.write(os.path.join("next", "kit_questions.md"), text)
    r = nxt.run("keys", nxt.p("next"), "--plan", nxt.p("next", "plan.json"))
    out = json.loads(r.stdout)
    assert out["ok"] is True and out["review"] == []
    edit(nxt, "kit_questions.md", "## Listening\n", "")
    r = nxt.run("keys", nxt.p("next"), "--plan", nxt.p("next", "plan.json"), ok=False)
    assert (
        "kit_questions.md: section 'Listening' missing (a heading for each: '## Listening')"
        in json.loads(r.stdout)["problems"]
    )


def test_with_listening_off_the_plan_says_so_and_the_kits_need_no_section(tmp_path):
    nxt = Next(tmp_path).setup(config={"listening": False})
    plan = nxt.read_json("next", "plan.json")
    assert plan["listening"] is False
    assert "Listening" not in read(nxt.p("next", "kit_case.md"))  # the example author left it out
    _, out = nxt.check().finish()
    assert out["stashed"] is True and out["recheck"] == []


# ---------------------------------------------------------------- the candidates: one pass back to the checker


@pytest.mark.parametrize(
    "old,new,says",
    [
        ("https://open.spotify.com/episode/", "https://open.spotify.com/show/", "link"),
        ("https://open.spotify.com/episode/", "https://example.org/episode/", "link"),
        ("| 30 min |", "| 121 min |", "length"),
        ("| 30 min |", "| 4 min |", "length"),
        ("| 30 min |", "| long |", "length"),
        ("| covers: SEALED content | matches: SEALED point", "", "fields"),
    ],
)
def test_a_malformed_candidate_sends_the_checker_back_once_and_is_then_accepted(
    nxt, old, new, says
):
    text = read(nxt.p("next", "kit_case.md"))
    line = next(ln for ln in text.splitlines() if ln.startswith(candidate("case", 1)))
    nxt.write(os.path.join("next", "kit_case.md"), text.replace(line, line.replace(old, new)))
    _, out = nxt.check().finish()
    assert out["stashed"] is False and not nxt.stashed()
    assert (
        out["recheck"] == ["evidence_case.md"] and out["revise"] is False
    )  # the checker, not the author
    assert out["lint"]["listening"] == 1 and "author" not in out["next"]
    assert "evidence_check.md §3, §6, §7 and §8" in out["next"] and out["next"].endswith(
        "--revised"
    )
    details = read(nxt.p("next", "lint.md"))
    assert "kit_case.md, Listening, case: 1 of 3 candidates malformed (%s)" % says in details
    # one pass only: what is still found is accepted and listed
    _, out = nxt.finish("--revised")
    assert out["stashed"] is True and nxt.stashed()
    assert out["warnings"] == [
        "accepted after one revision: kit_case.md: the listening candidates of 1 topic are "
        "not three episodes in form (references/standards_listening.md, rule 8)"
    ]


def test_fewer_than_three_candidates_need_a_line_saying_so(nxt):
    edit(nxt, "kit_questions.md", candidate("Q1", 3), "- gone |")
    text = read(nxt.p("next", "kit_questions.md"))
    nxt.write(
        os.path.join("next", "kit_questions.md"),
        "\n".join(line for line in text.splitlines() if not line.startswith("- gone")) + "\n",
    )
    _, out = nxt.check().finish()
    assert out["recheck"] == ["evidence_questions.md"] and out["stashed"] is False
    assert "Listening, Q1: 2 usable candidates, 3 wanted" in read(nxt.p("next", "lint.md"))
    edit(
        nxt,
        "kit_questions.md",
        "| names: SEALED disease; SEALED synonym\n",
        "| names: SEALED disease; SEALED synonym\n- none: only two episodes of 5 to 120 minutes\n",
    )
    _, out = nxt.finish()
    assert out["stashed"] is True and out["recheck"] == [] and "warnings" not in out


def test_a_topic_with_no_episode_at_all_passes_when_the_kit_says_so(nxt):
    text = read(nxt.p("next", "kit_case.md"))
    text = (
        "\n".join(line for line in text.splitlines() if "spotify" not in line)
        + "\nnone: nothing of 5 to 120 minutes\n"
    )
    nxt.write(os.path.join("next", "kit_case.md"), text)
    _, out = nxt.check().finish()
    assert out["stashed"] is True and out["recheck"] == []


def test_a_show_the_learner_avoids_is_never_kept_as_a_candidate(tmp_path):
    nxt = Next(tmp_path)
    nxt.init(
        today=DAY,
        profile={"podcast_sources": {"trusted": ["Good Show"], "avoid": ["sealed show 2"]}},
    )
    nxt.open(today=DAY)
    nxt.run("--today", DAY, "prepare", "--work", nxt.path)
    plan = nxt.read_json("next", "plan.json")
    assert plan["podcast_sources"] == {"trusted": ["Good Show"], "avoid": ["sealed show 2"]}
    for name, text in examples.sealed_files(nxt.read_ledger(), plan).items():
        nxt.write(os.path.join("next", name), text)
    _, out = nxt.check().finish()
    assert (
        out["recheck"] == ["evidence_questions.md", "evidence_case.md"] and out["stashed"] is False
    )
    assert "1 of 3 candidates malformed (avoided show)" in read(nxt.p("next", "lint.md"))


def test_without_a_checker_the_candidates_are_not_counted(nxt):
    for kit in ("kit_questions.md", "kit_case.md"):
        text = (
            "\n".join(
                line for line in read(nxt.p("next", kit)).splitlines() if "spotify" not in line
            )
            + "\n"
        )
        nxt.write(os.path.join("next", kit), text)
    _, out = nxt.finish("--no-evidence")
    assert out["stashed"] is True and "recheck" not in out and "listening" not in out["lint"]


def test_the_lint_prints_nothing_of_the_candidates(nxt):
    edit(nxt, "kit_case.md", "| 30 min |", "| 200 min |")
    r, out = nxt.check().finish()
    assert "SEALED" not in r.stdout and "spotify" not in r.stdout


def test_reading_the_listening_section():
    kit = (
        "## Q1\nnotes\n\n## Listening\nSources | trusted: A | avoid: B\n"
        "**Q1** | points: one; two | Names: mucormycosis; Mucorales; zygomycosis\n"
        "1. %s | Show | Title | 45 min | covers: x | matches: one\n"
        "- none: one only\n"
        "q2 | points: three\n"
        "## Reading\n- https://example.org | not a candidate\n" % LINK
    )
    topics = cme.listening_topics(kit)
    assert list(topics) == ["Q1", "Q2"]
    assert topics["Q1"]["none"] is True and topics["Q1"]["entries"] == [
        [LINK, "Show", "Title", "45 min", "covers: x", "matches: one"]
    ]
    assert topics["Q1"]["names"] == "mucormycosis; Mucorales; zygomycosis"
    assert topics["Q2"] == {"entries": [], "none": False, "names": None}
    assert cme.listening_topics("## Q1\nnotes\n") is None
    assert cme.listening_entry_flaws(topics["Q1"]["entries"][0]) == []
    assert cme.listening_entry_flaws(topics["Q1"]["entries"][0], avoid=["show"]) == ["avoided show"]
    assert cme.listening_entry_flaws([LINK + "?si=x", "Show", "Title", "4 min", "c", "m"]) == [
        "link",
        "length",
    ]


# ---------------------------------------------------------------- the names to search by (issue #210)

NAMES = "| names: SEALED disease; SEALED synonym"


def test_the_example_round_has_its_names_and_no_warning_about_them(nxt):
    assert NAMES in read(nxt.p("next", "kit_questions.md"))
    _, out = nxt.check().finish()
    assert out["stashed"] is True and "warnings" not in out


def test_a_kit_without_names_still_goes_through_with_a_warning(nxt):
    # a kit written before the field existed: the checker searches by the failure points' words
    text = read(nxt.p("next", "kit_questions.md")).replace(NAMES, "")
    nxt.write(os.path.join("next", "kit_questions.md"), text)
    r, out = nxt.check().finish()
    assert out["stashed"] is True and out["revise"] is False and out["recheck"] == []
    assert out["warnings"] == [
        "kit_questions.md: Listening, Q1, Q2, Q3: no 'names:' field, the names to search by "
        "(references/standards_listening.md, rule 8; a warning only)"
    ]
    assert "SEALED" not in r.stdout


def test_the_authors_check_warns_of_a_topic_line_without_names(nxt):
    text = read(nxt.p("next", "kit_case.md")).replace(NAMES, "")
    nxt.write(os.path.join("next", "kit_case.md"), text)
    r = nxt.run("keys", nxt.p("next"), "--plan", nxt.p("next", "plan.json"))
    out = json.loads(r.stdout)
    assert out["ok"] is True and out["problems"] == []
    assert out["warnings"] == [
        "kit_case.md: Listening, case: no 'names:' field, the names to search by "
        "(references/standards_listening.md, rule 8; a warning only)"
    ]


@pytest.mark.parametrize(
    "names,says",
    [
        ("| names:", "empty"),
        ("| names: ; ", "empty"),
        ("| names: https://open.spotify.com/show/abc", "not plain text"),
        ("| names: mucormycosis; www.example.org", "not plain text"),
        ("| names: [Mucorales](https://example.org)", "not plain text"),
        ("| names: **mucormycosis**; Mucorales", "not plain text"),
    ],
)
def test_a_names_field_that_is_empty_or_not_plain_text_blocks_the_stash(nxt, names, says):
    edit(nxt, "kit_case.md", NAMES, names)
    error = refused(nxt)
    assert "kit_case.md: Listening, case: the names field is %s" % says in error
    assert "SEALED" not in error


@pytest.mark.parametrize(
    "names,flaw",
    [
        ("mucormycosis; Mucorales; zygomycosis", None),
        ("neutropenic fever; febrile neutropenia; neutropenia", None),
        ("Staphylococcus aureus; S. aureus; MRSA", None),
        ("trimethoprim-sulfamethoxazole; co-trimoxazole; TMP-SMX", None),
        ("", "empty"),
        (" ; ;", "empty"),
        ("mucormycosis (Mucorales); zygomycosis", None),
        ("COVID-19; SARS-CoV-2", None),
        ("Crohn's disease; inflammatory bowel disease", None),
        ("[Mucorales](x)", "not plain text"),
        ("mucormycosis <Mucorales>", "not plain text"),
        ("see example.com", "not plain text"),
        ("`mucormycosis`", "not plain text"),
    ],
)
def test_what_counts_as_plain_names(names, flaw):
    assert cme.listening_names_flaw(names) == flaw


def test_the_rulebooks_example_has_names_in_form():
    text = read(os.path.join(SKILL, "references", "standards_listening.md"))
    start = text.index("```\n## Listening") + 4
    example = text[start : text.index("```", start)]
    topics = cme.listening_topics(example)
    assert topics["Q1"]["names"] and cme.listening_names_flaw(topics["Q1"]["names"]) is None
    # the motivating misses of #193: episodes titled by the broader term ("Moulds: Mucorales",
    # "Neutropenia: 5 Pearls"), so the rule asks for it in so many words
    rule = text[: text.index("```\n## Listening")]
    assert "broader term" in rule and "Mucorales" in rule and "neutropenia," in rule
    route = read(os.path.join(SKILL, "references", "evidence_check.md"))
    six = route[route.index("## 6. Listening") : route.index("## 7. Figures")]
    order = [
        six.index(s)
        for s in (
            "**The names**",
            "**Within the trusted shows**",
            "**The failure points' wording**",
            "**General web**",
        )
    ]
    # step 2 reads the feeds the engine wrote beside the plan (#211), through the matcher
    assert order == sorted(order) and "feeds.json" in six and "feed-match" in six


# ---------------------------------------------------------------- the picks: from round.json into the session document


def test_save_writes_the_picks_into_the_session_document_and_not_into_the_ledger(rnd):
    rnd.play_to_feedback(rnd=dict(ROUND, listening=PICKS))
    saved = rnd.save()
    assert saved["warnings"] == [] and saved["listening"] == 2
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert doc["listening"] == [
        {
            "topic": "GEN-11",
            "link": LINK,
            "show": "Example Show",
            "title": "Episode one",
            "minutes": 42,
            "why": "covers the step you missed",
            "source": "kit",
        },
        {
            "topic": "PULM-04",
            "link": episode_link("Q1", 2),
            "show": "Other Show",
            "title": "Episode two",
            "minutes": 31,
            "why": "the threshold you were unsure of",
            "source": "search",
        },
    ]
    assert "spotify" not in json.dumps(rnd.read_json("publish", "data", "state.json"))
    assert "listening" not in rnd.read_json("record.json")
    # the close keeps the list; saving again gives the same document
    again = rnd.save()
    assert again["listening"] == 2
    rnd.answer("reflection")
    rnd.write("B.md", "### Discussion (verbatim)\n\nNone.\n")
    rnd.close("2026-11-03")
    assert (
        rnd.read_json("publish", "data", "sessions", "S0001.json")["listening"] == doc["listening"]
    )


def test_a_pick_that_is_not_complete_is_left_out_with_a_warning(rnd):
    picks = [
        PICKS[0],
        dict(PICKS[1], link="https://open.spotify.com/show/abc"),
        {"topic": "CARD-99", "link": LINK, "show": "S", "title": "T", "minutes": 20, "why": "w"},
        dict(PICKS[0], title="again"),
        {"topic": "HEME-01", "link": LINK, "show": "S", "title": "", "minutes": 0, "why": "w"},
    ]
    rnd.play_to_feedback(rnd=dict(ROUND, listening=picks))
    saved = rnd.save()
    assert [
        p["topic"] for p in rnd.read_json("publish", "data", "sessions", "S0001.json")["listening"]
    ] == ["GEN-11"]
    assert saved["listening"] == 1 and len(saved["warnings"]) == 4
    assert saved["warnings"][0].startswith(
        "listening pick 2: left out of the session document; correct link"
    )
    assert "topic (one of this round's:" in saved["warnings"][1]
    assert "link (the same episode twice for one topic)" in saved["warnings"][2]
    assert saved["warnings"][3].endswith("correct title, minutes")


def test_a_topic_gets_up_to_two_picks_of_any_length_in_range(rnd):
    # issue #209: up to two picks per topic, with no split by length; a third is left out
    second = dict(PICKS[0], link=episode_link("Q1", 3), title="Episode two", minutes=6)
    third = dict(PICKS[0], link=episode_link("Q2", 1), title="Episode three", minutes=118)
    rnd.play_to_feedback(rnd=dict(ROUND, listening=[PICKS[0], second, third]))
    saved = rnd.save()
    kept = rnd.read_json("publish", "data", "sessions", "S0001.json")["listening"]
    assert [(p["topic"], p["minutes"]) for p in kept] == [("GEN-11", 42), ("GEN-11", 6)]
    assert saved["listening"] == 2 and len(saved["warnings"]) == 1
    assert saved["warnings"][0] == (
        "listening pick 3: left out of the session document; correct topic (at most %d picks "
        "per topic)" % cme.LISTEN_PICKS
    )


@pytest.mark.parametrize("minutes,ok", [(4, False), (5, True), (120, True), (121, False)])
def test_a_candidate_is_in_form_from_5_to_120_minutes(minutes, ok):
    fields = [episode_link("Q1", 1), "Show", "Title", "%d min" % minutes, "covers: x", "matches: y"]
    assert (cme.listening_entry_flaws(fields) == []) is ok


def test_a_round_without_listening_has_no_list_and_an_empty_list_is_kept(rnd):
    rnd.play_to_feedback()
    assert "listening" not in rnd.save()
    assert "listening" not in rnd.read_json("publish", "data", "sessions", "S0001.json")
    rnd.write("round.json", dict(ROUND, listening=[]))  # nothing suitable for any topic
    assert rnd.save()["listening"] == 0
    assert rnd.read_json("publish", "data", "sessions", "S0001.json")["listening"] == []


# ---------------------------------------------------------------- the sources: asked once


def test_start_says_whether_listening_is_on_and_that_the_sources_are_still_to_be_asked(rnd):
    out = rnd.start()
    assert out["listening"] == {"on": True, "trusted": [], "avoid": [], "ask_sources": True}


def test_the_answer_given_with_the_reflection_is_kept_and_not_asked_again(rnd):
    rnd.play_to_feedback(rnd=dict(ROUND, listening=PICKS))
    rnd.save()
    rnd.write("B.md", "### Discussion (verbatim)\n\nNone.\n")
    closed = rnd.close(
        "2026-11-03",
        dict(
            REFLECTION,
            podcast_sources={
                "trusted": [" The  Curbsiders ", "the curbsiders"],
                "avoid": "Example Show",
            },
        ),
    )
    assert closed["podcast_sources"] == {"trusted": ["The Curbsiders"], "avoid": ["Example Show"]}
    st = rnd.read_json("publish", "data", "state.json")
    assert st["profile"]["podcast_sources"] == closed["podcast_sources"]
    rnd.publish()
    rnd.forget_job()
    out = rnd.start("2026-11-06")
    assert out["listening"] == {
        "on": True,
        "trusted": ["The Curbsiders"],
        "avoid": ["Example Show"],
        "ask_sources": False,
    }


def test_no_answer_counts_as_none_named_once_listening_was_shown(rnd):
    rnd.play_to_feedback(rnd=dict(ROUND, listening=PICKS))
    rnd.save()
    rnd.write("B.md", "### Discussion (verbatim)\n\nNone.\n")
    rnd.close("2026-11-03", {"skipped": True})
    assert rnd.read_json("publish", "data", "state.json")["profile"]["podcast_sources"] == {
        "trusted": [],
        "avoid": [],
    }


def test_a_round_without_a_listening_section_leaves_the_question_for_later(rnd):
    rnd.play_to_feedback()
    rnd.save()
    rnd.write("B.md", "### Discussion (verbatim)\n\nNone.\n")
    rnd.close("2026-11-03")
    assert rnd.read_json("publish", "data", "state.json")["profile"]["podcast_sources"] is None


def test_sources_given_at_setup_are_kept_in_their_one_form(tmp_path):
    r = Round(tmp_path)
    r.init(today=DAY, profile={"podcast_sources": {"trusted": ["A", "a ", ""], "avoid": None}})
    assert r.read_ledger()["profile"]["podcast_sources"] == {"trusted": ["A"], "avoid": []}
    assert r.start()["listening"]["ask_sources"] is False


# ---------------------------------------------------------------- the settings, and the prepared round


@pytest.mark.parametrize(
    "flag,change,named",
    [
        ("--config", {"listening": False}, "listening"),
        (
            "--profile",
            {"podcast_sources": {"trusted": ["Example Show"]}},
            "profile.podcast_sources",
        ),
        ("--profile", {"podcast_sources": {"avoid": ["Example Show"]}}, "profile.podcast_sources"),
    ],
)
def test_listening_settings_change_the_kits_so_the_prepared_round_is_set_aside(
    w, flag, change, named
):
    out = settings(w, flag, json.dumps(change))
    assert out["prepared"]["kept"] is False and out["prepared"]["changed"] == [named]
    assert "data/prepared.json" in names(out)
    assert out["listening"]["on"] is (flag != "--config")


@pytest.mark.parametrize(
    "flag,change",
    [
        ("--config", {"listening": True}),  # it is on already
        (
            "--profile",
            {"podcast_sources": {"trusted": [], "avoid": []}},
        ),  # "none": what the round was written with
    ],
)
def test_saying_what_already_holds_keeps_the_prepared_round(w, flag, change):
    packed = stored_prepared(w)
    out = settings(w, flag, json.dumps(change))
    assert out["prepared"]["kept"] is True and "data/prepared.json" not in names(out)
    assert stored_prepared(w) == packed


def test_a_ledger_older_than_the_setting_has_listening_on(w):
    st = w.read_ledger()
    st["config"].pop("listening")
    st["profile"].pop("podcast_sources")
    w.write_ledger(st)
    out = settings(w, "--config", json.dumps({"listening": True}))
    assert (
        out["prepared"]["kept"] is True
        and out["listening"]["on"] is True
        and out["listening"]["ask_sources"] is True
    )


def test_sources_are_stored_in_one_form_and_a_mistyped_setting_is_refused(w):
    out = settings(
        w, "--profile", json.dumps({"podcast_sources": {"trusted": ["A", "B"], "avoid": ["C"]}})
    )
    assert out["listening"] == {
        "on": True,
        "trusted": ["A", "B"],
        "avoid": ["C"],
        "ask_sources": False,
    }
    out = settings(
        w, "--profile", json.dumps({"podcast_sources": {"avoid": []}})
    )  # one list changed, the other kept
    assert out["listening"]["trusted"] == ["A", "B"] and out["listening"]["avoid"] == []
    for flag, bad in (
        ("--profile", {"podcast_sources": ["A"]}),
        ("--profile", {"podcast_sources": {"liked": ["A"]}}),
        ("--profile", {"podcast_sources": {"trusted": [1]}}),
        ("--config", {"listening": "no"}),
    ):
        r = w.run("--today", DAY, "settings", "--work", w.path, flag, json.dumps(bad), ok=False)
        assert r.returncode != 0 and json.loads(r.stdout)["ok"] is False


def test_the_references_give_the_length_range_and_the_picks_of_the_constants():
    # issue #209: constants, rule 8's Listening section, the examiner's and the checker's
    # references and the lint's description agree on 5 to 120 minutes and up to two picks
    def flat(name):
        return " ".join(read(os.path.join(SKILL, "references", name)).split())

    span = "%d to %d minutes" % cme.LISTEN_MINUTES
    assert cme.LISTEN_MINUTES == (5, 120) and cme.LISTEN_PICKS == 2
    for name in (
        "standards_listening.md",
        "listening.md",
        "evidence_check.md",
        "standards_lint.md",
    ):
        assert span in flat(name), name
        assert "15 to 90" not in flat(name), name
    assert "up to two picks in the final feedback" in flat("standards_listening.md")
    assert "Up to two podcast episodes per topic" in flat("listening.md")
